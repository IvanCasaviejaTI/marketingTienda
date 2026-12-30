"""El Escuadrón que aprende (Ivan lo aprobó el 30/12/2026): la hora de estudio, la biblioteca de lo aprendido y la
memoria de cada uno.

- **La hora de estudio:** una vez por semana, cada integrante estudia algo de su oficio con material público (los
  centros de ayuda de Google, documentación oficial, guías y estudios), sin inscribirse en ningún curso con una
  cuenta. La hace una rutina con la cuenta de Claude de Ivan (no usa la clave de la API): el paso a paso está en
  .claude/skills/hora-de-estudio/SKILL.md.
- **La biblioteca:** cada lección queda en el archivo del Escuadrón (tabla escuadron_archivo, tipo «leccion», la
  que se ve en la oficina), con su fuente, un resumen y cómo se aplica en Tienda Inglesa, y una copia en el Drive de
  las lechuzas («Biblioteca del Escuadrón/<Nombre>/», con el mismo permiso que los Excel de precios:
  backend/scripts/drive_escuadron.py). Lo que se busca cuando no se sabe algo en el trabajo de todos los días también
  entra, como «investigación».
- **La memoria:** lo que aprende cada uno de las correcciones de Ivan y de lo que pasa en la plataforma, en
  agente_memoria con el ámbito «oficio» (para los ocho), y lo que dejó para estudiar («para_estudiar»). Las rutinas
  de la mañana, el día y la noche lo leen antes de trabajar (GET /agentes/{agente}/lo-que-sabe).

Una lección en escuadron_archivo:

    clave    «leccion:<agente>:<AAAA-MM-DD>:<tema_id o el tema en minúsculas>» (la misma el mismo día: se pisa)
    titulo   el tema
    texto    el resumen, «Cómo se aplica en Tienda Inglesa», «Por qué lo estudié» y «Fuentes» (en markdown)
    url      la primera fuente
    autores  la clave del integrante
    estado   «estudio» (la hora de estudio) o «investigacion» (lo buscó porque no lo sabía)

Nada de Clientes VIP ni datos de clientes: es material público y la biblioteca la ve toda la oficina.

Lo de armar y leer cada cosa es puro, para probarlo sin base ni red.
"""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import logging
import re
import sys
import tempfile
import unicodedata
from datetime import date, datetime, time as hora_del_dia, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from app.services import escuadron
from app.services.calendario_consultas import URUGUAY

logger = logging.getLogger(__name__)

TIPO = "leccion"
ORIGENES = ("estudio", "investigacion")
AMBITO_OFICIO = "oficio"
AMBITO_PARA_ESTUDIAR = "para_estudiar"
# Los ámbitos de la memoria que tienen los ocho (los de las tareas con la API siguen en agentes.py).
AMBITOS_DE_TODOS = (AMBITO_OFICIO, AMBITO_PARA_ESTUDIAR)

MAX_FUENTES = 8
MAX_TITULO = 200
MAX_URL = 500
MAX_TEXTO = 20_000
# Lo que lee cada uno antes de trabajar: corto a propósito (va en el prompt de cada subagente).
MAX_NOTAS = 30
MAX_NOTAS_DE_TAREAS = 15
LECCIONES_EN_LO_QUE_SABE = 8
MAX_LO_QUE_SABE = 6_000

RAIZ_DRIVE = "Biblioteca del Escuadrón"
MARKDOWN = "text/markdown"
# Cuánto espera quien guarda una lección a que se copie al Drive (después sigue de fondo).
PLAZO_DRIVE_S = 25.0
# Cuántas lecciones sube por vez como mucho (las que faltan se suben la próxima).
TOPE_DRIVE = 10

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"

NO_ES_DEL_ESCUADRON = "Ese integrante no está en el Escuadrón."
ES_CONFIDENCIAL = "Lo de Clientes VIP no va a la biblioteca: es confidencial."
FUENTE_MALA = "La fuente «{}» no es un link https público: cada lección tiene que decir de dónde salió."

ORIGEN_DICHO = {"estudio": "Hora de estudio", "investigacion": "Investigación"}
POR_QUE_DICHO = {"estudio": "Por qué lo estudié", "investigacion": "Por qué lo busqué"}


# ---------------------------------------------------------------------------
# Lo puro
# ---------------------------------------------------------------------------

def slug(texto: str | None, tope: int = 60) -> str:
    """«Elasticidad precio: ¿qué es?» → «elasticidad-precio-que-es». Pura."""
    t = unicodedata.normalize("NFD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:tope].rstrip("-") or "leccion"


def clave_de(agente: str, dia: date, tema_id: str) -> str:
    """La clave de una lección: el mismo agente, el mismo día y el mismo tema son la misma lección. Pura."""
    return f"leccion:{agente}:{dia.isoformat()}:{slug(tema_id)}"[:120]


_CLAVE = re.compile(r"^leccion:([a-z]+):(\d{4}-\d{2}-\d{2}):([a-z0-9-]+)$")


def partes_de_la_clave(clave: str | None) -> tuple[str, str, str] | None:
    """(agente, «AAAA-MM-DD», tema_id) de una clave de lección, o None. Pura."""
    m = _CLAVE.match(clave or "")
    return (m.group(1), m.group(2), m.group(3)) if m else None


def fuente_valida(url: str | None) -> bool:
    """Un link https a una página pública: con un nombre de sitio (no una IP ni «localhost»), sin usuario ni clave
    adentro y sin espacios. Pura."""
    url = (url or "").strip()
    if not url or len(url) > MAX_URL or any(c.isspace() for c in url):
        return False
    try:
        partes = urlsplit(url)
    except ValueError:
        return False
    host = (partes.hostname or "").lower()
    if partes.scheme != "https" or not host or partes.username or partes.password:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return "." in host and not host.endswith((".local", ".internal", ".localhost")) and host != "localhost"


def sitio_de(url: str | None) -> str:
    """«https://support.google.com/google-ads/answer/1» → «support.google.com». Pura."""
    try:
        host = (urlsplit((url or "").strip()).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def es_confidencial(*textos: str | None) -> bool:
    """Lo de Clientes VIP no entra (la misma regla que los mails del archivo). Pura."""
    junto = " ".join(" ".join((t or "").lower().split()) for t in textos)
    return "clientes vip" in junto or bool(re.search(r"\bvip\b", junto))


def _una_linea(texto: str | None) -> str:
    return " ".join((texto or "").split())


def _parrafos(texto: str | None) -> str:
    """El texto con sus párrafos (sin espacios de más ni títulos de markdown, que son los de la lección)."""
    lineas = [l.rstrip() for l in (texto or "").strip().splitlines()]
    limpio = "\n".join(re.sub(r"^#{1,6}\s+", "", l) for l in lineas)
    return re.sub(r"\n{3,}", "\n\n", limpio).strip()


def _link(titulo: str, url: str) -> str:
    titulo = _una_linea(titulo).replace("[", "(").replace("]", ")")
    url = url.strip().replace("(", "%28").replace(")", "%29")
    return f"- [{titulo}]({url})"


def texto_de_leccion(resumen: str, como_se_aplica: str, fuentes: list[dict], motivo: str = "",
                     origen: str = "estudio") -> str:
    """El texto de la lección, en markdown: el resumen, cómo se aplica en Tienda Inglesa, por qué (si se dijo) y las
    fuentes con su link. Pura."""
    partes = [_parrafos(resumen), "### Cómo se aplica en Tienda Inglesa", _parrafos(como_se_aplica)]
    if _una_linea(motivo):
        partes += [f"### {POR_QUE_DICHO.get(origen, POR_QUE_DICHO['estudio'])}", _parrafos(motivo)]
    partes += ["### Fuentes", "\n".join(_link(f["titulo"], f["url"]) for f in fuentes)]
    return "\n\n".join(partes)[:MAX_TEXTO]


_FUENTE = re.compile(r"^- \[(.*)\]\((\S+)\)$")


def partes_de_leccion(texto: str | None) -> dict:
    """Lo contrario de texto_de_leccion: {resumen, como_se_aplica, motivo, fuentes}. Pura."""
    secciones: dict[str, list[str]] = {"": []}
    actual = ""
    for linea in (texto or "").splitlines():
        if linea.startswith("### "):
            actual = linea[4:].strip()
            secciones.setdefault(actual, [])
            continue
        secciones[actual].append(linea)

    def junto(nombre: str) -> str:
        return "\n".join(secciones.get(nombre, [])).strip()

    fuentes = []
    for linea in secciones.get("Fuentes", []):
        m = _FUENTE.match(linea.strip())
        if m:
            fuentes.append({"titulo": m.group(1), "url": m.group(2).replace("%28", "(").replace("%29", ")")})
    motivo = junto(POR_QUE_DICHO["estudio"]) or junto(POR_QUE_DICHO["investigacion"])
    return {"resumen": junto(""), "como_se_aplica": junto("Cómo se aplica en Tienda Inglesa"), "motivo": motivo,
            "fuentes": fuentes}


def validar(cuerpo: dict) -> list[dict]:
    """Las fuentes limpias, o ValueError con el porqué (en castellano, para la rutina). Pura."""
    fuentes = []
    for f in cuerpo.get("fuentes") or []:
        url = str(f.get("url") or "").strip()
        titulo = _una_linea(str(f.get("titulo") or "")) or sitio_de(url)
        if not fuente_valida(url):
            raise ValueError(FUENTE_MALA.format(titulo or url[:80]))
        fuentes.append({"titulo": titulo[:MAX_TITULO], "url": url})
    if not fuentes:
        raise ValueError(FUENTE_MALA.format("(ninguna)"))
    if cuerpo.get("origen", "estudio") not in ORIGENES:
        raise ValueError("El origen es «estudio» o «investigacion».")
    if es_confidencial(cuerpo.get("tema"), cuerpo.get("resumen"), cuerpo.get("como_se_aplica"), cuerpo.get("motivo")):
        raise ValueError(ES_CONFIDENCIAL)
    return fuentes[:MAX_FUENTES]


def hoy_en_montevideo(ahora: datetime | None = None) -> date:
    return (ahora or datetime.now(timezone.utc)).astimezone(URUGUAY).date()


def lunes_de(dia: date) -> date:
    return dia - timedelta(days=dia.weekday())


def fila_de_leccion(agente: str, cuerpo: dict, ahora: datetime | None = None) -> dict:
    """La fila del archivo de una lección nueva (para escuadron_archivo.guardar). ValueError si algo no sirve.
    Pura."""
    if agente not in escuadron.POR_CLAVE:
        raise ValueError(NO_ES_DEL_ESCUADRON)
    fuentes = validar(cuerpo)
    ahora = ahora or datetime.now(timezone.utc)
    origen = cuerpo.get("origen") or "estudio"
    tema = _una_linea(cuerpo.get("tema"))[:MAX_TITULO]
    return {
        "clave": clave_de(agente, hoy_en_montevideo(ahora), cuerpo.get("tema_id") or tema),
        "tipo": TIPO, "titulo": tema,
        "texto": texto_de_leccion(cuerpo.get("resumen") or "", cuerpo.get("como_se_aplica") or "", fuentes,
                                  cuerpo.get("motivo") or "", origen),
        "url": fuentes[0]["url"], "autores": agente, "estado": origen, "pr": None,
        "fecha": ahora, "actualizado": ahora,
    }


def _valor(fila: Any, campo: str):
    return fila.get(campo) if isinstance(fila, dict) else getattr(fila, campo, None)


def como_leccion(fila: Any) -> dict:
    """Una lección para las rutinas (de una fila de la base o de fila_de_leccion). Pura."""
    clave = _valor(fila, "clave") or ""
    partes = partes_de_la_clave(clave)
    texto = partes_de_leccion(_valor(fila, "texto"))
    fecha = _valor(fila, "fecha")
    return {
        "clave": clave, "agente": _valor(fila, "autores") or (partes[0] if partes else ""),
        "tema": _valor(fila, "titulo") or "", "tema_id": partes[2] if partes else "",
        "fecha": partes[1] if partes else (fecha.astimezone(URUGUAY).date().isoformat() if fecha else None),
        "origen": _valor(fila, "estado") or "estudio",
        "fuente": _valor(fila, "url") or "", "sitio": sitio_de(_valor(fila, "url")), **texto,
    }


def _nota_corta(n: Any) -> str:
    fuente = _una_linea(_valor(n, "fuente"))
    linea = f"- {_una_linea(_valor(n, 'tema'))}: {_una_linea(_valor(n, 'texto'))}"
    return linea + (f" ({fuente})" if fuente else "")


def _fecha_corta(iso: str | None) -> str:
    try:
        d = date.fromisoformat(iso or "")
    except ValueError:
        return ""
    return f"{d.day:02d}/{d.month:02d}"


def texto_lo_que_sabe(nombre: str, notas: list, notas_de_tareas: list, lecciones: list[dict], para_estudiar: int,
                      hoy: date) -> str:
    """Lo que lee cada integrante antes de trabajar: su memoria del oficio, lo que aprendió en sus tareas con la API
    y lo último que estudió, con la fuente. Corto (MAX_LO_QUE_SABE): lo que no entra, no se lee. Pura."""
    lineas = [f"LO QUE SABE {nombre.upper()} (su memoria y su biblioteca, al {hoy.day:02d}/{hoy.month:02d}/{hoy.year}). "
              "Usalo, pero si un dato de ahora lo contradice, manda el dato."]
    if notas:
        lineas += ["", "Lo que tiene presente (de las correcciones de Ivan, de lo que pasó en la plataforma y de lo que "
                   "estudió):"]
        lineas += [_nota_corta(n) for n in notas[:MAX_NOTAS]]
    if notas_de_tareas:
        lineas += ["", "Lo que aprendió de lo que la gente le corrigió en la plataforma:"]
        lineas += [_nota_corta(n) for n in notas_de_tareas[:MAX_NOTAS_DE_TAREAS]]
    if lecciones:
        lineas += ["", "Lo último que estudió (la biblioteca, en la oficina):"]
        for l in lecciones[:LECCIONES_EN_LO_QUE_SABE]:
            aplica = _una_linea(l.get("como_se_aplica"))
            aplica = aplica[:240].rsplit(" ", 1)[0] + "…" if len(aplica) > 240 else aplica
            lineas.append(f"- {_fecha_corta(l.get('fecha'))} · {l.get('tema')}: {aplica} (fuente: {l.get('sitio') or l.get('fuente')})")
    if not (notas or notas_de_tareas or lecciones):
        lineas += ["", "Todavía no tiene nada anotado: lo que aprenda hoy, anotalo (skill hora-de-estudio)."]
    if para_estudiar:
        lineas += ["", f"Tiene {para_estudiar} tema(s) anotados para su próxima hora de estudio."]
    texto = ""
    for linea in lineas:
        if len(texto) + len(linea) + 1 > MAX_LO_QUE_SABE:
            break
        texto += linea + "\n"
    return texto.rstrip()


# Valentina (precios y economía del consumo), Ramiro (calidad y accesibilidad) y Lucía (marketing y redes) primero:
# son las áreas que nombró Ivan. Después, el resto.
ORDEN = ("valentina", "ramiro", "lucia", "sofia", "tomas", "bruno", "clara", "martina")


def turnos(agentes: list[dict]) -> list[dict]:
    """De la semana de cada uno, quiénes todavía no estudiaron, en el orden en que les toca (el de ORDEN). Pura."""
    por_clave = {a["agente"]: a for a in agentes}
    return [por_clave[c] for c in ORDEN if c in por_clave and not por_clave[c].get("estudios_semana")]


# ---------------------------------------------------------------------------
# La base
# ---------------------------------------------------------------------------

async def guardar_leccion(db, agente: str, cuerpo: dict, ahora: datetime | None = None) -> dict:
    """Guarda la lección (o la pisa, si es la misma del mismo día). ValueError si algo no sirve. No hace commit."""
    from app.services import escuadron_archivo

    fila = fila_de_leccion(agente, cuerpo, ahora)
    await escuadron_archivo.guardar(db, [fila])
    return fila


async def lecciones(db, agente: str | None = None, limite: int = 50) -> list:
    """Las lecciones (de uno o de todos), de la más nueva a la más vieja."""
    from sqlalchemy import select

    from app.models.escuadron_archivo import EscuadronArchivo as A

    q = select(A).where(A.tipo == TIPO)
    if agente:
        q = q.where(A.autores == agente)
    return list((await db.execute(q.order_by(A.fecha.desc(), A.id.desc()).limit(limite))).scalars().all())


async def _notas(db, agente: str, ambitos: tuple[str, ...], limite: int) -> list:
    from sqlalchemy import select

    from app.models.agente_memoria import AgenteMemoria as M

    if not ambitos:
        return []
    return list((await db.execute(
        select(M).where(M.agente == agente, M.ambito.in_(ambitos), M.activo.is_(True))
        .order_by(M.updated_at.desc().nullslast(), M.id.desc()).limit(limite)
    )).scalars().all())


def ambitos_de_tareas(agente: str) -> tuple[str, ...]:
    """Los ámbitos de lo que hace con la API (Valentina: precios, finanzas, campañas; Lucía: cenefas; Ramiro: rrss).
    Clientes VIP no: es confidencial y no se lee en las rutinas de todos."""
    from app.services import agentes

    return tuple(dict.fromkeys(t.ambito for t in (*agentes.TAREAS, *agentes.TAREAS_PROPIAS) if t.agente == agente))


async def lo_que_sabe(db, agente: str, hoy: date | None = None) -> dict:
    """Lo que lee un integrante antes de trabajar: su memoria del oficio, lo de sus tareas con la API y lo último
    que estudió."""
    from sqlalchemy import func, select

    from app.models.agente_memoria import AgenteMemoria as M

    integrante = escuadron.POR_CLAVE[agente]
    notas = await _notas(db, agente, (AMBITO_OFICIO,), MAX_NOTAS)
    de_tareas = await _notas(db, agente, ambitos_de_tareas(agente), MAX_NOTAS_DE_TAREAS)
    sus = [como_leccion(f) for f in await lecciones(db, agente, LECCIONES_EN_LO_QUE_SABE)]
    pendientes = int(await db.scalar(select(func.count(M.id)).where(
        M.agente == agente, M.ambito == AMBITO_PARA_ESTUDIAR, M.activo.is_(True))) or 0)
    activas = int(await db.scalar(select(func.count(M.id)).where(
        M.agente == agente, M.ambito == AMBITO_OFICIO, M.activo.is_(True))) or 0)

    def nota(n) -> dict:
        return {"id": n.id, "ambito": n.ambito, "tema": n.tema, "texto": n.texto, "fuente": n.fuente}

    return {
        "agente": agente, "nombre": integrante.nombre,
        "notas": [nota(n) for n in notas], "notas_activas": activas,
        "notas_de_tareas": [nota(n) for n in de_tareas],
        "lecciones": sus, "para_estudiar": pendientes,
        "texto": texto_lo_que_sabe(integrante.nombre, notas, de_tareas, sus, pendientes, hoy or hoy_en_montevideo()),
    }


async def semana(db, desde: date) -> list[dict]:
    """De cada uno de los ocho: cuántas lecciones tiene, cuántas horas de estudio hizo desde `desde` (el lunes),
    cuándo fue la última, qué temas ya estudió y qué dejó para estudiar."""
    from sqlalchemy import select

    from app.models.agente_memoria import AgenteMemoria as M
    from app.models.escuadron_archivo import EscuadronArchivo as A

    desde_dt = datetime.combine(desde, hora_del_dia(0), tzinfo=URUGUAY)
    filas = (await db.execute(select(A.clave, A.autores, A.estado, A.fecha).where(A.tipo == TIPO))).all()
    pendientes = (await db.execute(
        select(M).where(M.ambito == AMBITO_PARA_ESTUDIAR, M.activo.is_(True)).order_by(M.id)
    )).scalars().all()
    out = []
    for i in escuadron.INTEGRANTES:
        sus = [f for f in filas if f.autores == i.clave]
        fechas = [f.fecha for f in sus if f.fecha is not None]
        out.append({
            "agente": i.clave, "nombre": i.nombre, "lecciones": len(sus),
            "estudios_semana": sum(1 for f in sus if f.estado == "estudio" and f.fecha and f.fecha >= desde_dt),
            "ultima": max(fechas).astimezone(URUGUAY).date().isoformat() if fechas else None,
            "temas": sorted({p[2] for p in (partes_de_la_clave(f.clave) for f in sus) if p}),
            "para_estudiar": [{"id": n.id, "tema": n.tema, "texto": n.texto, "fuente": n.fuente}
                              for n in pendientes if n.agente == i.clave],
        })
    return out


# ---------------------------------------------------------------------------
# La copia en el Drive de las lechuzas (backend/scripts/drive_escuadron.py)
# ---------------------------------------------------------------------------

def drive_modulo():
    """scripts/drive_escuadron.py (va en la imagen del servidor: el Dockerfile copia todo backend/). Se importa con
    la biblioteca estándar sola; requests, recién al conectarse."""
    if str(SCRIPTS) not in sys.path:
        sys.path.append(str(SCRIPTS))
    import drive_escuadron  # noqa: PLC0415

    return drive_escuadron


_NO_VA_EN_UN_NOMBRE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def nombre_en_drive(leccion: dict) -> str:
    """«2026-12-30 · Elasticidad precio.md». Si el tema suena a clientes (lo que nunca va al Drive con su nombre,
    drive_escuadron.NOMBRE_PROHIBIDO), va sin el tema. Pura."""
    partes = partes_de_la_clave(leccion.get("clave"))
    dia = partes[1] if partes else "sin-fecha"
    tema = _una_linea(_NO_VA_EN_UN_NOMBRE.sub(" ", leccion.get("titulo") or leccion.get("tema") or ""))[:100].strip()
    if not tema or drive_modulo().NOMBRE_PROHIBIDO.search(tema):
        tema = "lección " + hashlib.sha1((leccion.get("clave") or "").encode()).hexdigest()[:8]
    return f"{dia} · {tema}.md"


def contenido_en_drive(leccion: dict) -> str:
    """El archivo de la lección en el Drive: el tema, de quién y de cuándo, y el texto entero. Pura."""
    agente = leccion.get("autores") or ""
    nombre = escuadron.POR_CLAVE[agente].nombre if agente in escuadron.POR_CLAVE else agente
    partes = partes_de_la_clave(leccion.get("clave"))
    origen = ORIGEN_DICHO.get(leccion.get("estado") or "estudio", ORIGEN_DICHO["estudio"])
    cuando = "/".join(reversed(partes[1].split("-"))) if partes else ""
    return f"# {leccion.get('titulo') or ''}\n\n{nombre} · {origen} · {cuando}\n\n{leccion.get('texto') or ''}\n"


def al_drive(drive, lecciones_: list[dict], tope: int = TOPE_DRIVE) -> dict:
    """Sube al Drive las lecciones que todavía no están («Biblioteca del Escuadrón/<Nombre>/<nombre_en_drive>»).
    Mira lo que ya hay en cada carpeta, así que se puede correr cuantas veces haga falta: lo que falló una vez se sube
    la próxima. `drive` es un drive_escuadron.Drive."""
    de = drive_modulo()
    raiz, _ = drive.carpeta(RAIZ_DRIVE)
    por_agente: dict[str, list[dict]] = {}
    for l in lecciones_:
        por_agente.setdefault(l.get("autores") or "otros", []).append(l)
    subidas = ya = faltan = 0
    for agente, sus in por_agente.items():
        nombre = escuadron.POR_CLAVE[agente].nombre if agente in escuadron.POR_CLAVE else agente
        carpeta, _ = drive.carpeta(nombre, raiz)
        hay = {f.get("name") for f in drive.listar(de.consulta(padre=carpeta, carpeta=False))}
        for l in sus:
            archivo = nombre_en_drive(l)
            if archivo in hay:
                ya += 1
                continue
            if subidas >= tope:
                faltan += 1
                continue
            with tempfile.TemporaryDirectory() as carpeta_local:
                ruta = Path(carpeta_local) / "leccion.md"
                ruta.write_bytes(contenido_en_drive(l).encode("utf-8"))   # tal cual, en cualquier sistema
                drive.subir(ruta, carpeta, archivo, tipo=MARKDOWN)
            hay.add(archivo)
            subidas += 1
    return {"estado": "faltan" if faltan else "al_dia", "subidas": subidas, "ya_estaban": ya, "faltan": faltan,
            "carpeta": de.link_carpeta(raiz)}


def como_para_el_drive(fila: Any) -> dict:
    """Lo que necesita al_drive de una fila del archivo, sin la sesión de la base. Pura."""
    return {c: _valor(fila, c) for c in ("clave", "titulo", "texto", "autores", "estado")}


async def copiar_al_drive(lecciones_: list[dict], plazo: float = PLAZO_DRIVE_S) -> dict:
    """Copia al Drive lo que falta de esas lecciones. Nunca tira: sin el permiso del Drive, «sin_drive»; si tarda
    más que `plazo`, «sigue» (la copia termina de fondo); si falla, «fallo» con el motivo, sin secretos."""
    de = drive_modulo()
    if not de.hay_drive():
        return {"estado": "sin_drive",
                "detalle": "El servidor no tiene el permiso del Drive del Escuadrón: la lección quedó en la oficina."}
    if not lecciones_:
        return {"estado": "al_dia", "subidas": 0, "ya_estaban": 0, "faltan": 0}

    def trabajo() -> dict:
        return al_drive(de.Drive.conectar(), lecciones_)

    try:
        return await asyncio.wait_for(asyncio.to_thread(trabajo), timeout=plazo)
    except asyncio.TimeoutError:
        return {"estado": "sigue", "detalle": "El Drive tardó más de lo normal: la copia sigue de fondo."}
    except Exception as exc:  # noqa: BLE001  (la lección ya quedó guardada en la oficina)
        motivo = de.error_sin_secretos(exc)
        logger.warning("biblioteca: no se pudo copiar al Drive (%s)", motivo)
        return {"estado": "fallo", "detalle": motivo}
