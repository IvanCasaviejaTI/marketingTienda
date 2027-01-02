"""El Escuadrón que aprende (Ivan lo aprobó el 30/12/2026): la hora de estudio, la biblioteca de lo aprendido y la
memoria de cada uno.

- **La hora de estudio:** una vez por semana, cada integrante estudia algo de su oficio con material público (los
  centros de ayuda de Google, documentación oficial, guías y estudios), sin inscribirse en ningún curso con una
  cuenta. La hace una rutina con la cuenta de Claude de Ivan (no usa la clave de la API): el paso a paso está en
  .claude/skills/hora-de-estudio/SKILL.md.
- **La biblioteca:** cada lección, con su fuente, un resumen y cómo se aplica en Tienda Inglesa, vive en el Drive de
  las lechuzas (la casilla de Gmail del Escuadrón, con el mismo permiso que los Excel de precios:
  backend/scripts/drive_escuadron.py) y se ve en la oficina (El archivo → Lecciones). Lo que se busca cuando no se
  sabe algo en el trabajo de todos los días también entra, como «investigación».
- **La memoria:** lo que aprende cada uno de las correcciones de Ivan y de lo que pasa en la plataforma, con el
  ámbito «oficio» (para los ocho), y lo que dejó para estudiar («para_estudiar»). Desde el 01/01/2027 también vive en
  el Drive de las lechuzas (app/services/memoria_agentes.py; la de Clientes VIP no: sigue en la base). Las rutinas de
  la mañana, el día y la noche lo leen antes de trabajar (GET /agentes/{agente}/lo-que-sabe).

La biblioteca, solo en el Drive (Ivan, 31/12/2026: «guardala directamente en el drive y utilizá la del drive. No
utilices Supabase, porque Supabase va a desaparecer»). Hasta ese día cada lección era una fila de escuadron_archivo
con una copia en el Drive; desde entonces la base no guarda ni lee ninguna (las filas viejas se pasan con
backend/scripts/lecciones_al_drive.py). En el Drive queda así:

    Biblioteca del Escuadrón/                  privada: la ve solo la casilla del Escuadrón
        indice.json                            todas las lecciones juntas, para listarlas con un solo pedido
        Ramiro/
            2026-12-30 · WCAG 2.2 el foco….md  una lección: el tema, de quién, de cuándo y el texto entero
        Valentina/
        ...

- **Cada lección es un archivo** en la carpeta de quien la estudió (nombre_en_drive, contenido_en_drive), con su
  clave, su origen y su fecha en las propiedades del archivo (appProperties: no se ven al abrirlo). Los archivos
  mandan: si el índice se rompe o se borra, se vuelve a armar con ellos (POST /agentes/biblioteca/reindexar).
- **El índice** (indice.json) tiene cada lección entera y el id de su archivo: con él se lista la oficina, la semana
  y lo que sabe cada uno. Guardar escribe primero el archivo de la lección y después el índice, de a una escritura
  por vez (un candado: el servidor corre en un solo proceso).
- **En memoria,** el índice que se leyó: por CACHE_S se usa sin preguntarle al Drive; después se sigue mostrando
  mientras se lee de nuevo de fondo (hasta VIEJO_S). Sin nada en memoria, se espera al Drive como mucho
  PLAZO_LECTURA_S. Si no contesta, SinBiblioteca: quien pregunta dice «La biblioteca del Drive no contesta ahora»
  (NO_CONTESTA), nunca un 500; y por RESPIRO_S no se lo vuelve a esperar (se dice al toque y se prueba de fondo).

Una lección (en el índice y en lo que devuelven las rutas):

    clave    «leccion:<agente>:<AAAA-MM-DD>:<tema_id o el tema en minúsculas>» (la misma el mismo día: se pisa)
    titulo   el tema
    texto    el resumen, «Cómo se aplica en Tienda Inglesa», «Por qué lo estudié» y «Fuentes» (en markdown)
    url      la primera fuente
    autores  la clave del integrante
    estado   «estudio» (la hora de estudio) o «investigacion» (lo buscó porque no lo sabía)
    fecha    cuándo se guardó (ISO); `actualizado`, la última vez
    archivo  el id del archivo en el Drive; `nombre`, su nombre

Nada de Clientes VIP ni datos de clientes: es material público y la biblioteca la ve toda la oficina.

Lo de armar y leer cada cosa es puro, para probarlo sin base ni red (y lo del Drive, con su API falsa:
tests/drive_falso.py).
"""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import logging
import math
import re
import sys
import threading
import time
import unicodedata
from datetime import date, datetime, time as hora_del_dia, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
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
INDICE = "indice.json"
VERSION_INDICE = 1
MARKDOWN = "text/markdown"
JSON = "application/json"
# Lo que se pide de cada archivo de una lección al volver a armar el índice.
CAMPOS_DE_ARCHIVO = "id,name,mimeType,createdTime,modifiedTime,appProperties"
# El índice en memoria: CACHE_S sin preguntar; hasta VIEJO_S se muestra mientras se lee de nuevo de fondo.
CACHE_S = 60.0
VIEJO_S = 30 * 60.0
# Cuánto se espera al Drive cuando no hay nada en memoria, y cuánto a que guarde una lección.
PLAZO_LECTURA_S = 8.0
PLAZO_ESCRITURA_S = 45.0
# Si el Drive no contestó (y no hay nada en memoria), por cuánto se dice al toque en vez de volver a esperarlo.
RESPIRO_S = 30.0

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"

NO_CONTESTA = "La biblioteca del Drive no contesta ahora. Probá de nuevo en un rato."
NO_SE_GUARDO = ("La lección puede no haber quedado: volvé a mandarla (la misma del mismo día se pisa, no se "
                "duplica).")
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
    """Una lección nueva (lo que va a su archivo y al índice del Drive). ValueError si algo no sirve. Pura."""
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


def momento(valor: Any) -> datetime | None:
    """Una fecha del índice (ISO) o de Python, siempre con zona (sin zona, UTC). None si no se entiende. Pura."""
    if isinstance(valor, datetime):
        return valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
    try:
        m = datetime.fromisoformat(str(valor or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return m if m.tzinfo else m.replace(tzinfo=timezone.utc)


def _iso(valor: Any) -> str | None:
    m = momento(valor)
    return m.astimezone(timezone.utc).isoformat(timespec="seconds") if m else None


def como_leccion(fila: Any) -> dict:
    """Una lección para las rutinas (de una entrada del índice del Drive o de fila_de_leccion). Pura."""
    clave = _valor(fila, "clave") or ""
    partes = partes_de_la_clave(clave)
    texto = partes_de_leccion(_valor(fila, "texto"))
    fecha = momento(_valor(fila, "fecha"))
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
                      hoy: date, sin_biblioteca: bool = False, sin_memoria: bool = False) -> str:
    """Lo que lee cada integrante antes de trabajar: su memoria del oficio, lo que aprendió en sus tareas con la API
    y lo último que estudió, con la fuente. Corto (MAX_LO_QUE_SABE): lo que no entra, no se lee. Con
    `sin_biblioteca` o `sin_memoria` (el Drive no contestó), lo dice en vez de lo que falta. Pura."""
    lineas = [f"LO QUE SABE {nombre.upper()} (su memoria y su biblioteca, al {hoy.day:02d}/{hoy.month:02d}/{hoy.year}). "
              "Usalo, pero si un dato de ahora lo contradice, manda el dato."]
    if sin_memoria:
        lineas += ["", "(La memoria del Drive no contesta ahora: hoy va sin lo que tenía anotado.)"]
    if notas:
        lineas += ["", "Lo que tiene presente (de las correcciones de Ivan, de lo que pasó en la plataforma y de lo que "
                   "estudió):"]
        lineas += [_nota_corta(n) for n in notas[:MAX_NOTAS]]
    if notas_de_tareas:
        lineas += ["", "Lo que aprendió de lo que la gente le corrigió en la plataforma:"]
        lineas += [_nota_corta(n) for n in notas_de_tareas[:MAX_NOTAS_DE_TAREAS]]
    if lecciones:
        lineas += ["", "Lo último que estudió (su biblioteca, en el Drive del Escuadrón):"]
        for l in lecciones[:LECCIONES_EN_LO_QUE_SABE]:
            aplica = _una_linea(l.get("como_se_aplica"))
            aplica = aplica[:240].rsplit(" ", 1)[0] + "…" if len(aplica) > 240 else aplica
            lineas.append(f"- {_fecha_corta(l.get('fecha'))} · {l.get('tema')}: {aplica} (fuente: {l.get('sitio') or l.get('fuente')})")
    elif sin_biblioteca:
        lineas += ["", "(La biblioteca del Drive no contesta ahora: hoy va sin lo último que estudió.)"]
    if not (notas or notas_de_tareas or lecciones or sin_biblioteca or sin_memoria):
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


def semana_de(lecciones_: list[dict], pendientes: list, desde: date) -> list[dict]:
    """De cada uno de los ocho: cuántas lecciones tiene, cuántas horas de estudio hizo desde `desde` (el lunes),
    cuándo fue la última, qué temas ya estudió y qué dejó para estudiar. `lecciones_`, las del índice del Drive;
    `pendientes`, las notas «para_estudiar» de la memoria. Pura."""
    desde_dt = datetime.combine(desde, hora_del_dia(0), tzinfo=URUGUAY)
    out = []
    for i in escuadron.INTEGRANTES:
        sus = [l for l in lecciones_ if l.get("autores") == i.clave]
        fechas = [m for m in (momento(l.get("fecha")) for l in sus) if m is not None]
        out.append({
            "agente": i.clave, "nombre": i.nombre, "lecciones": len(sus),
            "estudios_semana": sum(1 for l in sus if l.get("estado") == "estudio"
                                   and (momento(l.get("fecha")) or desde_dt - timedelta(days=1)) >= desde_dt),
            "ultima": max(fechas).astimezone(URUGUAY).date().isoformat() if fechas else None,
            "temas": sorted({p[2] for p in (partes_de_la_clave(l.get("clave")) for l in sus) if p}),
            "para_estudiar": [{c: _valor(n, c) for c in ("id", "tema", "texto", "fuente")}
                              for n in pendientes if _valor(n, "agente") == i.clave],
        })
    return out


# ---------------------------------------------------------------------------
# El estante: la biblioteca en el Drive de las lechuzas (lo puro)
# ---------------------------------------------------------------------------

_NO_VA_EN_UN_NOMBRE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def drive_modulo():
    """scripts/drive_escuadron.py (va en la imagen del servidor: el Dockerfile copia todo backend/). Se importa con
    la biblioteca estándar sola; requests, recién al conectarse."""
    if str(SCRIPTS) not in sys.path:
        sys.path.append(str(SCRIPTS))
    import drive_escuadron  # noqa: PLC0415

    return drive_escuadron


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


def partes_del_contenido(contenido: str) -> tuple[str, str]:
    """Lo contrario de contenido_en_drive: (el tema, el texto). Pura."""
    lineas = (contenido or "").replace("\r\n", "\n").split("\n")
    if not lineas or not lineas[0].startswith("# "):
        return "", (contenido or "").strip()
    return lineas[0][2:].strip(), "\n".join(lineas[4:]).strip()


def propiedades_de(leccion: dict) -> dict:
    """Lo que va en las propiedades del archivo de la lección (appProperties: hasta 124 bytes cada una, y la clave
    tiene como mucho 120 letras). Así el índice se puede volver a armar con los archivos solos. Pura."""
    return {"biblioteca": TIPO, "clave": (leccion.get("clave") or "")[:110],
            "estado": leccion.get("estado") or "estudio", "fecha": _iso(leccion.get("fecha")) or ""}


_CAMPOS = ("clave", "titulo", "texto", "url", "autores", "estado")


def entrada_de(fila: Any, archivo: str = "", nombre: str = "") -> dict:
    """Una lección como va en el índice: lo de fila_de_leccion (o de una fila vieja de la base), con las fechas en
    ISO, el id de su archivo y su nombre. Pura."""
    e = {c: str(_valor(fila, c) or "") for c in _CAMPOS}
    e["estado"] = e["estado"] or "estudio"
    e["fecha"] = _iso(_valor(fila, "fecha"))
    e["actualizado"] = _iso(_valor(fila, "actualizado")) or e["fecha"]
    e["archivo"] = archivo
    e["nombre"] = nombre
    return e


def entrada_de_archivo(archivo: dict, contenido: bytes) -> dict | None:
    """La lección de un archivo del Drive, para volver a armar el índice: la clave, el origen y la fecha salen de sus
    propiedades; el tema y el texto, de lo que tiene adentro. None si no es una lección de la biblioteca. Pura."""
    props = archivo.get("appProperties") or {}
    partes = partes_de_la_clave(props.get("clave"))
    if props.get("biblioteca") != TIPO or not partes:
        return None
    titulo, texto = partes_del_contenido(contenido.decode("utf-8", "replace"))
    fuentes = partes_de_leccion(texto)["fuentes"]
    fila = {"clave": props["clave"], "titulo": titulo, "texto": texto, "url": fuentes[0]["url"] if fuentes else "",
            "autores": partes[0], "estado": props.get("estado") or "estudio",
            "fecha": props.get("fecha") or archivo.get("createdTime"),
            "actualizado": archivo.get("modifiedTime") or props.get("fecha")}
    return entrada_de(fila, archivo.get("id") or "", archivo.get("name") or "")


def indice_vacio() -> dict:
    return {"version": VERSION_INDICE, "actualizado": None, "lecciones": []}


def _orden(e: dict) -> tuple:
    m = momento(e.get("fecha"))
    return (m.timestamp() if m else 0.0, e.get("clave") or "")


def ordenadas(lecciones_: Any) -> list[dict]:
    """De la más nueva a la más vieja (y, el mismo momento, por la clave). Pura."""
    return sorted(lecciones_, key=_orden, reverse=True)


def leer_indice(datos: bytes | str | None) -> dict:
    """El índice, de lo que tiene indice.json (vacío si no tiene nada). Lo que no es una lección se deja afuera.
    ValueError si no se entiende: el índice está roto. Pura."""
    if not datos:
        return indice_vacio()
    d = json.loads(datos)
    if not isinstance(d, dict) or not isinstance(d.get("lecciones"), list):
        raise ValueError("indice.json no es el índice de la biblioteca")
    lecciones_ = [l for l in d["lecciones"] if isinstance(l, dict) and partes_de_la_clave(l.get("clave"))]
    return {"version": d.get("version") or VERSION_INDICE, "actualizado": d.get("actualizado"),
            "lecciones": ordenadas(lecciones_)}


def indice_en_bytes(indice: dict) -> bytes:
    return json.dumps(indice, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def con_lecciones(indice: dict, entradas: list[dict], ahora: datetime | None = None) -> dict:
    """El índice con esas lecciones sumadas (la misma clave se pisa). Pura."""
    por_clave = {e["clave"]: e for e in indice.get("lecciones", [])}
    for e in entradas:
        por_clave[e["clave"]] = e
    return {"version": VERSION_INDICE, "actualizado": _iso(ahora or datetime.now(timezone.utc)),
            "lecciones": ordenadas(por_clave.values())}


def filtrar(lecciones_: list[dict], agente: str = "", q: str = "") -> list[dict]:
    """Las de un integrante y las que dicen `q` en el tema o en el texto (sin mirar mayúsculas, como la búsqueda del
    archivo). Pura."""
    q = " ".join((q or "").split()).casefold()
    out = []
    for e in lecciones_:
        if agente and agente not in (e.get("autores") or "").split(","):
            continue
        if q and q not in f"{e.get('titulo') or ''}\n{e.get('texto') or ''}".casefold():
            continue
        out.append(e)
    return out


# ---------------------------------------------------------------------------
# El estante: leer y escribir en el Drive (con la API de drive_escuadron.py)
# ---------------------------------------------------------------------------

class SinBiblioteca(Exception):
    """El Drive no contestó, tardó de más o el servidor no tiene su permiso. `motivo`, sin secretos
    (drive_escuadron.error_sin_secretos)."""

    def __init__(self, motivo: str = ""):
        self.motivo = motivo
        super().__init__(NO_CONTESTA + (f" ({motivo})" if motivo else ""))


# Lo que se sabe del Drive: el índice en memoria (y cuándo se leyó), los ids de las carpetas y del índice, la
# conexión (guarda el permiso de una hora) y la lectura en curso. `gen` cambia con cada escritura: una lectura que
# empezó antes no pisa lo que dejó la escritura.
_estante: dict = {}
_escribiendo = threading.Lock()
_memoria = threading.Lock()


def olvidar_estante() -> None:
    """Para las pruebas: se olvida el índice, los ids y la conexión."""
    _estante.clear()
    _estante.update(indice=None, leido=-math.inf, raiz=None, archivo=None, carpetas={}, drive=None, tarea=None,
                    gen=0, fallo=-math.inf)


olvidar_estante()


def _conexion():
    de = drive_modulo()
    if not de.hay_drive():
        raise SinBiblioteca("el servidor no tiene el permiso del Drive del Escuadrón")
    if _estante["drive"] is None:
        _estante["drive"] = de.Drive.conectar()
    return _estante["drive"]


def _ubicar(drive, crear: bool) -> tuple[str | None, str | None]:
    """(la carpeta «Biblioteca del Escuadrón», el archivo del índice), de memoria o buscándolos. Sin `crear`, si no
    existen, None (leer no crea nada)."""
    de = drive_modulo()
    raiz = _estante["raiz"]
    if not raiz:
        if crear:
            raiz, _ = drive.carpeta(RAIZ_DRIVE)
        else:
            hay = drive.listar(de.consulta(RAIZ_DRIVE, "root", carpeta=True))
            raiz = hay[0]["id"] if hay else None
        if not raiz:
            return None, None
        _estante["raiz"] = raiz
    archivo = _estante["archivo"]
    if not archivo:
        hay = drive.listar(de.consulta(INDICE, raiz, carpeta=False))
        archivo = hay[0]["id"] if hay else None
        _estante["archivo"] = archivo
    return raiz, archivo


def _olvidar_ids() -> None:
    _estante.update(raiz=None, archivo=None, carpetas={})


def _bajar(drive, crear: bool = False) -> tuple[str | None, str | None, bytes | None]:
    """(raíz, archivo del índice, lo que tiene). Si el índice que se tenía anotado ya no está (lo borraron), se busca
    de nuevo una vez."""
    de = drive_modulo()
    for vuelta in range(2):
        raiz, archivo = _ubicar(drive, crear)
        if not archivo:
            return raiz, None, None
        try:
            return raiz, archivo, drive.leer(archivo)
        except de.ErrorDeDrive as e:
            if e.estado != 404 or vuelta:
                raise
            _olvidar_ids()
    return None, None, None


def _leer_del_drive() -> dict:
    """Lee el índice del Drive y lo deja en memoria (si nadie escribió mientras tanto). Corre en un hilo."""
    gen = _estante["gen"]
    t0 = time.monotonic()
    try:
        _, _, datos = _bajar(_conexion())
        indice = leer_indice(datos)
    except SinBiblioteca:
        _estante["fallo"] = time.monotonic()
        raise
    except ValueError as exc:
        _estante["fallo"] = time.monotonic()
        logger.error("biblioteca: el índice del Drive está roto (%s); POST /agentes/biblioteca/reindexar lo arma "
                     "de nuevo", type(exc).__name__)
        raise SinBiblioteca("el índice está roto") from None
    except Exception as exc:  # noqa: BLE001  (requests, Google: nunca el texto, que puede traer secretos)
        _estante["fallo"] = time.monotonic()
        motivo = drive_modulo().error_sin_secretos(exc)
        logger.warning("biblioteca: el Drive no contestó al leer el índice (%s)", motivo)
        raise SinBiblioteca(motivo) from None
    with _memoria:
        if _estante["gen"] == gen:
            _estante.update(indice=indice, leido=time.monotonic(), fallo=-math.inf)
    logger.info("biblioteca: índice del Drive leído en %d ms (%d lecciones)", (time.monotonic() - t0) * 1000,
                len(indice["lecciones"]))
    return indice


def _lectura() -> asyncio.Task:
    """La lectura del índice en curso, o una nueva: si llegan diez pedidos juntos, el Drive se lee una vez."""
    bucle = asyncio.get_running_loop()
    tarea = _estante["tarea"]
    if tarea is None or tarea.done() or tarea.get_loop() is not bucle:
        tarea = bucle.create_task(asyncio.to_thread(_leer_del_drive))
        # Si nadie la espera (la de fondo), que su error no quede suelto en el log.
        tarea.add_done_callback(lambda t: t.cancelled() or t.exception())
        _estante["tarea"] = tarea
    return tarea


def _leer_de_fondo() -> None:
    if drive_modulo().hay_drive():
        _lectura()


async def lecciones_del_drive(esperar: bool = True) -> list[dict] | None:
    """Todas las lecciones del índice, de la más nueva a la más vieja. De memoria si se leyeron hace menos de
    CACHE_S; hasta VIEJO_S, también de memoria, y se leen de nuevo de fondo. Si no hay nada que sirva: con
    `esperar`, se espera al Drive (como mucho PLAZO_LECTURA_S) y SinBiblioteca si no contesta; sin `esperar` (para
    contar, sin hacer esperar a nadie), lo que haya en memoria o None, y se lee de fondo."""
    indice = _estante["indice"]
    edad = time.monotonic() - _estante["leido"]
    if indice is not None and edad < CACHE_S:
        return indice["lecciones"]
    if indice is not None and edad < VIEJO_S:
        _leer_de_fondo()
        return indice["lecciones"]
    if not esperar:
        _leer_de_fondo()
        return indice["lecciones"] if indice is not None else None
    if not drive_modulo().hay_drive():
        raise SinBiblioteca("el servidor no tiene el permiso del Drive del Escuadrón")
    if indice is None and time.monotonic() - _estante["fallo"] < RESPIRO_S:
        # Acaba de no contestar: no se hace esperar a nadie otra vez; se dice al toque y se prueba de fondo.
        _leer_de_fondo()
        raise SinBiblioteca("no contestó hace un rato")
    try:
        return (await asyncio.wait_for(asyncio.shield(_lectura()), timeout=PLAZO_LECTURA_S))["lecciones"]
    except (SinBiblioteca, asyncio.TimeoutError) as exc:
        _estante["fallo"] = time.monotonic()
        if indice is not None:   # algo viejo es mejor que nada
            logger.warning("biblioteca: se muestra el índice de hace %d min (el Drive no contestó)", edad // 60)
            return indice["lecciones"]
        if isinstance(exc, SinBiblioteca):
            raise
        raise SinBiblioteca("el Drive tardó más de lo normal") from None


async def cuantas_ahora() -> int:
    """Cuántas lecciones hay, de memoria (para la oficina, que pregunta cada minuto: nunca espera al Drive)."""
    return len(await lecciones_del_drive(esperar=False) or [])


def _carpeta_de(drive, raiz: str, agente: str) -> str:
    nombre = escuadron.POR_CLAVE[agente].nombre if agente in escuadron.POR_CLAVE else agente
    if nombre not in _estante["carpetas"]:
        _estante["carpetas"][nombre], _ = drive.carpeta(nombre, raiz)
    return _estante["carpetas"][nombre]


def _guardar_archivo(drive, raiz: str, fila: dict, previa: dict | None) -> dict:
    """Escribe el archivo de la lección (el de antes, si ya estaba: el link sigue siendo el mismo) y devuelve su
    entrada para el índice."""
    de = drive_modulo()
    nombre = nombre_en_drive(fila)
    datos = contenido_en_drive(fila).encode("utf-8")   # tal cual, en cualquier sistema
    props = propiedades_de(fila)
    id_ = (previa or {}).get("archivo")
    if id_:
        try:
            drive.reescribir(id_, datos, MARKDOWN, nombre=nombre, propiedades=props)
            return entrada_de(fila, id_, nombre)
        except de.ErrorDeDrive as e:
            if e.estado != 404:
                raise
    carpeta = _carpeta_de(drive, raiz, fila.get("autores") or "")
    # Si ya hay uno con ese nombre (la copia de antes del 31/12, sin propiedades, o esta misma lección), se usa ese:
    # así no queda repetida. Uno con el mismo nombre que es otra lección no se toca.
    for a in drive.listar(de.consulta(nombre, carpeta, carpeta=False), campos=CAMPOS_DE_ARCHIVO):
        suya = (a.get("appProperties") or {}).get("clave")
        if suya in (None, "", fila["clave"]):
            drive.reescribir(a["id"], datos, MARKDOWN, nombre=nombre, propiedades=props)
            return entrada_de(fila, a["id"], nombre)
    return entrada_de(fila, drive.crear_archivo(nombre, carpeta, datos, MARKDOWN, props), nombre)


def _reconstruir(drive, raiz: str) -> dict:
    """El índice armado de nuevo con los archivos de las lecciones (las que tienen sus propiedades)."""
    de = drive_modulo()
    entradas = []
    for carpeta in drive.listar(de.consulta(padre=raiz, carpeta=True)):
        for a in drive.listar(de.consulta(padre=carpeta["id"], carpeta=False), campos=CAMPOS_DE_ARCHIVO):
            if (a.get("appProperties") or {}).get("biblioteca") != TIPO:
                continue
            e = entrada_de_archivo(a, drive.leer(a["id"]))
            if e:
                entradas.append(e)
    return con_lecciones(indice_vacio(), entradas)


def _escribir_indice(drive, raiz: str, archivo: str | None, indice: dict) -> None:
    datos = indice_en_bytes(indice)
    if archivo:
        drive.reescribir(archivo, datos, JSON)
    else:
        _estante["archivo"] = drive.crear_archivo(INDICE, raiz, datos, JSON)
    # Junto con el índice nuevo, otra marca: una lectura que empezó durante la escritura ya no lo pisa.
    with _memoria:
        _estante.update(indice=indice, leido=time.monotonic(), gen=_estante["gen"] + 1, fallo=-math.inf)


def _marcar_escritura() -> None:
    with _memoria:
        _estante["gen"] += 1


def guardar_en(drive, filas: list[dict], ahora: datetime | None = None) -> dict:
    """Guarda esas lecciones en el Drive: el archivo de cada una y después el índice (leído recién del Drive, no el
    de memoria, para no pisar lo que haya hecho otro). Una escritura por vez. Si el índice no está o está roto, se
    arma de nuevo con los archivos antes de sumarle nada. Lo usan el servidor y lecciones_al_drive.py."""
    de = drive_modulo()
    with _escribiendo:
        _marcar_escritura()
        try:
            raiz, archivo, datos = _bajar(drive, crear=True)
            try:
                indice = leer_indice(datos) if archivo else _reconstruir(drive, raiz)
            except ValueError:
                logger.warning("biblioteca: el índice del Drive estaba roto; se arma de nuevo con los archivos")
                indice = _reconstruir(drive, raiz)
            por_clave = {e["clave"]: e for e in indice["lecciones"]}
            nuevas = [_guardar_archivo(drive, raiz, f, por_clave.get(f["clave"])) for f in filas]
            _escribir_indice(drive, raiz, archivo, con_lecciones(indice, nuevas, ahora))
        except de.ErrorDeDrive as e:
            if e.estado == 404:   # una carpeta anotada ya no está: la próxima vez se busca de nuevo
                _olvidar_ids()
            raise
        finally:
            _marcar_escritura()
    return {"estado": "guardada", "guardadas": len(nuevas), "archivos": [e["nombre"] for e in nuevas],
            "carpeta": de.link_carpeta(raiz)}


def reindexar_en(drive) -> dict:
    """Arma el índice de nuevo con los archivos de las lecciones y lo guarda. Busca todo de nuevo (las carpetas y el
    índice): si lo borraron, el id que se tenía anotado ya no sirve."""
    de = drive_modulo()
    with _escribiendo:
        _marcar_escritura()
        try:
            _olvidar_ids()
            raiz, archivo = _ubicar(drive, crear=True)
            indice = _reconstruir(drive, raiz)
            _escribir_indice(drive, raiz, archivo, indice)
        finally:
            _marcar_escritura()
    return {"estado": "reindexada", "lecciones": len(indice["lecciones"]), "carpeta": de.link_carpeta(raiz)}


async def _en_el_drive(trabajo: Callable[[], dict], plazo: float) -> dict:
    """Corre `trabajo` (con el Drive) en un hilo, con un tope de tiempo. Todo lo que salga mal es SinBiblioteca, con
    el motivo sin secretos."""
    try:
        return await asyncio.wait_for(asyncio.to_thread(trabajo), timeout=plazo)
    except SinBiblioteca:
        raise
    except asyncio.TimeoutError:
        raise SinBiblioteca("el Drive tardó más de lo normal") from None
    except Exception as exc:  # noqa: BLE001
        motivo = drive_modulo().error_sin_secretos(exc)
        logger.warning("biblioteca: el Drive no contestó al escribir (%s)", motivo)
        raise SinBiblioteca(motivo) from None


# ---------------------------------------------------------------------------
# Lo que usan las rutas
# ---------------------------------------------------------------------------

async def guardar_leccion(agente: str, cuerpo: dict, ahora: datetime | None = None) -> tuple[dict, dict]:
    """Guarda la lección en el Drive (o la pisa, si es la misma del mismo día). Devuelve la lección y cómo quedó en
    el Drive. ValueError si algo no sirve; SinBiblioteca si el Drive no contesta (no queda en ningún otro lado)."""
    fila = fila_de_leccion(agente, cuerpo, ahora)
    t0 = time.monotonic()
    drive = await _en_el_drive(lambda: guardar_en(_conexion(), [fila], ahora), PLAZO_ESCRITURA_S)
    logger.info("biblioteca: lección guardada en el Drive en %d ms", (time.monotonic() - t0) * 1000)
    return fila, drive


async def reindexar() -> dict:
    """Arma el índice del Drive de nuevo con los archivos (si se rompió o lo borraron). SinBiblioteca si no
    contesta."""
    return await _en_el_drive(lambda: reindexar_en(_conexion()), PLAZO_ESCRITURA_S)


async def lecciones(agente: str | None = None, limite: int | None = 50) -> list[dict]:
    """Las lecciones (de uno o de todos), de la más nueva a la más vieja, del índice del Drive. SinBiblioteca si no
    contesta."""
    sus = filtrar(await lecciones_del_drive() or [], agente=agente or "")
    return sus[:limite] if limite else sus


SIN_MEMORIA_NI_BIBLIOTECA = ("El Drive del Escuadrón no contesta ahora: hoy va sin su memoria y sin lo último que "
                             "estudió. Probá de nuevo en un rato.")


async def _memoria_y_lecciones(agente: str | None, limite: int | None) -> tuple[Any, Any]:
    """La memoria (memoria_agentes.leer) y las lecciones, las dos del Drive y a la vez (en frío, una espera en vez de
    dos). Cada una es la lista o el SinMemoria / SinBiblioteca que tiró; cualquier otro error sigue de largo."""
    from app.services import memoria_agentes

    notas, sus = await asyncio.gather(memoria_agentes.leer(), lecciones(agente, limite), return_exceptions=True)
    for r in (notas, sus):
        if isinstance(r, BaseException) and not isinstance(r, (memoria_agentes.SinMemoria, SinBiblioteca)):
            raise r
    return notas, sus


def ambitos_de_tareas(agente: str) -> tuple[str, ...]:
    """Los ámbitos de lo que hace con la API (Valentina: precios, finanzas, campañas; Lucía: cenefas; Ramiro: rrss).
    Clientes VIP no: es confidencial y no se lee en las rutinas de todos."""
    from app.services import agentes

    return tuple(dict.fromkeys(t.ambito for t in (*agentes.TAREAS, *agentes.TAREAS_PROPIAS) if t.agente == agente))


async def lo_que_sabe(agente: str, hoy: date | None = None) -> dict:
    """Lo que lee un integrante antes de trabajar: su memoria del oficio, lo de sus tareas con la API (sin Clientes
    VIP) y lo último que estudió, todo del Drive. Nunca frena a la rutina: si el Drive no contesta, va sin lo que
    falte y lo dice (`aviso` y una línea en `texto`)."""
    from app.services import memoria_agentes as mem

    integrante = escuadron.POR_CLAVE[agente]
    todas, sus = await _memoria_y_lecciones(agente, LECCIONES_EN_LO_QUE_SABE)
    sin_memoria, sin_biblioteca = isinstance(todas, BaseException), isinstance(sus, BaseException)
    todas = [] if sin_memoria else todas
    sus = [] if sin_biblioteca else [como_leccion(e) for e in sus]
    notas = mem.recientes(todas, agente, (AMBITO_OFICIO,), MAX_NOTAS)
    de_tareas = mem.recientes(todas, agente, ambitos_de_tareas(agente), MAX_NOTAS_DE_TAREAS)
    pendientes = mem.cuantas(todas, agente, AMBITO_PARA_ESTUDIAR)
    aviso = (SIN_MEMORIA_NI_BIBLIOTECA if sin_memoria and sin_biblioteca else mem.NO_CONTESTA if sin_memoria
             else NO_CONTESTA if sin_biblioteca else None)

    def nota(n: dict) -> dict:
        return {c: n.get(c) for c in ("id", "ambito", "tema", "texto", "fuente")}

    return {
        "agente": agente, "nombre": integrante.nombre,
        "notas": [nota(n) for n in notas], "notas_activas": mem.cuantas(todas, agente, AMBITO_OFICIO),
        "notas_de_tareas": [nota(n) for n in de_tareas],
        "lecciones": sus, "para_estudiar": pendientes, "aviso": aviso,
        "texto": texto_lo_que_sabe(integrante.nombre, notas, de_tareas, sus, pendientes, hoy or hoy_en_montevideo(),
                                   sin_biblioteca=sin_biblioteca, sin_memoria=sin_memoria),
    }


async def semana(desde: date) -> list[dict]:
    """La semana de cada uno de los ocho (semana_de): las lecciones y lo que dejó para estudiar, del Drive.
    SinBiblioteca o memoria_agentes.SinMemoria si no contesta (sin eso no se sabe a quién le toca ni qué estudia)."""
    from app.services import memoria_agentes as mem

    notas, todas = await _memoria_y_lecciones(None, None)
    for r in (todas, notas):
        if isinstance(r, BaseException):
            raise r
    return semana_de(todas, mem.de_todos(notas, AMBITO_PARA_ESTUDIAR), desde)
