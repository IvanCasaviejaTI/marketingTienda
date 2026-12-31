"""El archivo del Escuadrón Lechuza: la biblioteca de la oficina (14/12/2026).

Ivan: «La biblioteca me gustaría que fuese como una sección como de archivo…
ahí se guardan los PR que hizo el escuadrón lechuza, se guarda todo lo que ha
hecho… se guardan los correos, se guardan los cambios, los cambios comiteados
y las cosas que se resolvieron en los commits y en los PR».

Lo que guarda (tabla escuadron_archivo, una fila por cosa; la base tiene 500 MB
para todo, así que cada texto tiene tope):

- «pr»: cada PR del Escuadrón (el título empieza con 🌙, 🔧 o «[Nocturno]», o
  la rama con nocturno/ o soporte/), de la API pública de GitHub, con su
  descripción y su estado: abierto (esperando a Ivan), publicado (mergeado) o
  cerrado.
- «commit»: cada cambio de esos PR (lo que se resolvió), con el estado de su PR.
- «correo»: cada mail que mandó el Escuadrón. El asunto y la fecha salen del
  índice público del cuaderno (correo/informes.tsv); el cuerpo, de la copia
  privada que deja correo.py (escuadron/correos/: desde el 31/12/2026 por
  POST /escuadron/correo/copia en el Drive del Escuadrón; antes en el Storage,
  bucket precios-plataforma). Los de Clientes VIP nunca se guardan (correo.py
  no los sube, la ruta no los acepta y acá tampoco se importan).
- «leccion» (30/12/2026, «El Escuadrón que aprende»): lo que estudió cada uno
  en su hora de estudio o buscó porque no lo sabía, con su fuente. Desde el
  31/12/2026 no está en esta tabla: vive solo en el Drive de las lechuzas
  (app/services/biblioteca.py; Ivan: «No utilices Supabase, porque Supabase va
  a desaparecer»). La lista las suma a lo de la base, por fecha (mezclar), y
  si el Drive no contesta lo dice en `aviso` y muestra lo demás. Las filas
  viejas de tipo «leccion» que hayan quedado en la base no se miran (se pasan
  al Drive con backend/scripts/lecciones_al_drive.py).

Los mails los ve solo el equipo de Tienda Inglesa: ni las agencias ni los
locales (ve_correos).

Se pone al día solo, cuando alguien abre la biblioteca y pasaron más de
CADA_S: uno a la vez (un candado), con un tope de tiempo (PLAZO_S) y sin
tener tomada una conexión de la base mientras espera a GitHub. Si GitHub
corta por el tope de pedidos, sigue la próxima vez desde donde quedó.

Lo de armar cada cosa es puro (es_del_escuadron, autores_de, resumen_de,
item_de_*, mezclar), para probarlo sin red.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from datetime import date, datetime, time as hora_del_dia, timezone
from typing import Any

from app.core.config import settings
from app.core.mundos import es_de_afuera, es_del_equipo_de_tienda_inglesa
from app.services import escuadron
from app.services.calendario_consultas import URUGUAY

logger = logging.getLogger(__name__)

REPO = "IvanCasaviejaTI/marketingTienda"
API_GITHUB = "https://api.github.com"
INFORMES = f"{escuadron.CUADERNO_CRUDO}/correo/informes.tsv"
PREFIJO_COPIAS = "escuadron/correos/"

TIPOS = ("pr", "commit", "correo", "leccion")
# Lo que está en la tabla (las lecciones, en el Drive desde el 31/12/2026).
TIPOS_DE_LA_BASE = ("pr", "commit", "correo")
LECCION = "leccion"
POR_PAGINA = 20
LARGO_RESUMEN = 280
MAX_TITULO = 300
MAX_TEXTO = 20_000      # un PR o un mail largo entra entero; nada más grande
MAX_URL = 500

CADA_S = 30 * 60        # se pone al día como mucho cada media hora
PLAZO_S = 15.0          # y cada vez, como mucho 15 segundos
SEGUIR_EN_S = 60        # si se cortó por el tiempo (la primera vez, con todo), sigue al minuto
PLAZO_PEDIDO_S = 6.0
MAX_PEDIDOS_GITHUB = 45  # sin clave, GitHub deja 60 por hora
MAX_PAGINAS = 10
MAX_COPIAS = 40          # mails del Storage por vuelta

# Lo que dice que un PR es del Escuadrón.
# ☀️: un pedido de cambio construido de día (la rutina de los pedidos, 15/12/2026).
PREFIJOS = ("🌙", "☀️", "🔧", "[Nocturno]")
RAMAS = ("nocturno/", "dia/", "soporte/")
# Y que lo abrió alguien del repo: el repo es público y cualquiera puede abrir
# un PR que empiece con 🌙 (con sus links e imágenes); ese no entra al archivo.
DEL_REPO = ("OWNER", "MEMBER", "COLLABORATOR")

# Los nombres, con o sin tilde y con mayúscula («Lucía», «Tomas»): así se
# nombran en los PR y los mails.
_NOMBRES = re.compile(r"\b(Sof[ií]a|Martina|Luc[ií]a|Tom[aá]s|Bruno|Ramiro|Clara|Valentina)\b")
_SIN_TILDE = str.maketrans("íá", "ia")
_ID_DE_MAIL = re.compile(r"^[A-Za-z0-9-]{1,80}$")
_COPIA = re.compile(r"^escuadron/correos/\d{4}-\d{2}-\d{2}/([A-Za-z0-9-]{1,80})\.json$")


# ---------------------------------------------------------------------------
# Lo puro: qué es del Escuadrón, de quién es y cómo se resume
# ---------------------------------------------------------------------------

def es_del_escuadron(pr: dict) -> bool:
    """Si un PR (como lo da GitHub) es del Escuadrón: lo abrió alguien del repo
    (no un desconocido) y el título empieza con 🌙, ☀️, 🔧 o «[Nocturno]» (los
    de antes), o la rama con nocturno/, dia/ o soporte/."""
    if pr.get("author_association") not in DEL_REPO:
        return False
    titulo = (pr.get("title") or "").strip()
    rama = ((pr.get("head") or {}).get("ref") or "").strip()
    return titulo.startswith(PREFIJOS) or rama.startswith(RAMAS)


def estado_del_pr(pr: dict) -> str:
    """«publicado» (mergeado: está en producción), «cerrado» (descartado) o
    «abierto» (esperando la palabra de Ivan)."""
    if pr.get("merged_at"):
        return "publicado"
    return "cerrado" if pr.get("state") == "closed" else "abierto"


def autores_de(*textos: str | None, si_no: str = "") -> list[str]:
    """Las claves del Escuadrón que se nombran en esos textos, en el orden del
    equipo. Si no se nombra a nadie: según el asunto o el título, 🔧 es de
    Bruno (el soporte) y lo demás del Escuadrón (🌙, ☀️, 🦉, [Nocturno]) de Clara
    (la que escribe el informe); `si_no` lo cambia."""
    vistos = {n.lower().translate(_SIN_TILDE) for t in textos for n in _NOMBRES.findall(t or "")}
    claves = [i.clave for i in escuadron.INTEGRANTES if i.clave in vistos]
    if claves:
        return claves
    if si_no:
        return [si_no]
    titulo = (textos[0] or "").strip() if textos else ""
    if titulo.startswith("🔧"):
        return ["bruno"]
    if titulo.startswith(("🌙", "☀️", "🦉", "[Nocturno]")):
        return ["clara"]
    return []


_FENCE = re.compile(r"```.*?(```|$)", re.S)
_IMAGEN = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_HTML = re.compile(r"<[^>]+>")
_URL = re.compile(r"https?://\S+")
_MARCAS = re.compile(r"(^|\s)(#{1,6}|>|[-*+]|\d+\.)\s+", re.M)
_ADORNOS = re.compile(r"[*_`~|]+")


def resumen_de(texto: str | None, tope: int = LARGO_RESUMEN) -> str:
    """Las primeras ~280 letras de un texto en markdown, en texto plano: sin
    imágenes, código, links ni marcas. Corta en una palabra, con «…». Pura."""
    t = _FENCE.sub(" ", texto or "")
    t = _IMAGEN.sub(" ", t)
    t = _LINK.sub(r"\1", t)
    t = _HTML.sub(" ", t)
    t = _URL.sub(" ", t)
    t = _MARCAS.sub(r"\1", t)
    t = _ADORNOS.sub("", t)
    t = " ".join(t.split())
    if len(t) <= tope:
        return t
    corte = t[:tope].rsplit(" ", 1)[0] or t[:tope]
    return corte.rstrip(" ,.;:-") + "…"


def _cuando(valor: str | None) -> datetime | None:
    """Una fecha ISO de GitHub («2026-12-14T05:12:00Z»)."""
    if not valor:
        return None
    try:
        momento = datetime.fromisoformat(str(valor).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return momento if momento.tzinfo else momento.replace(tzinfo=timezone.utc)


def _corto(texto: str | None, tope: int) -> str:
    return (texto or "").strip()[:tope]


def item_de_pr(pr: dict) -> dict | None:
    """La fila de un PR del Escuadrón (como lo da GitHub), o None si no sirve."""
    numero = pr.get("number")
    creado = _cuando(pr.get("created_at"))
    if not isinstance(numero, int) or creado is None:
        return None
    titulo = " ".join((pr.get("title") or "").split())
    texto = pr.get("body") or ""
    return {
        "clave": f"pr:{numero}", "tipo": "pr", "titulo": titulo[:MAX_TITULO], "texto": texto[:MAX_TEXTO],
        "url": _corto(pr.get("html_url"), MAX_URL),
        "autores": ",".join(autores_de(titulo, texto)),
        "estado": estado_del_pr(pr), "pr": numero, "fecha": creado,
        "actualizado": _cuando(pr.get("updated_at")) or creado,
    }


def item_de_commit(commit: dict, pr: dict) -> dict | None:
    """La fila de un cambio (como lo da GitHub en /pulls/N/commits) de ese PR.
    Los merge (dos padres) no cuentan: no resuelven nada."""
    sha = commit.get("sha") or ""
    datos = commit.get("commit") or {}
    mensaje = (datos.get("message") or "").strip()
    fecha = _cuando((datos.get("author") or {}).get("date")) or _cuando((datos.get("committer") or {}).get("date"))
    if not re.fullmatch(r"[0-9a-f]{7,40}", sha) or not mensaje or fecha is None or len(commit.get("parents") or []) > 1:
        return None
    titulo, _, resto = mensaje.partition("\n")
    # El pie de los commits (Co-Authored-By…) no es lo que se resolvió.
    resto = "\n".join(l for l in resto.splitlines() if not l.lower().startswith(("co-authored-by:", "signed-off-by:")))
    return {
        "clave": f"commit:{sha}", "tipo": "commit", "titulo": titulo.strip()[:MAX_TITULO],
        "texto": resto.strip()[:MAX_TEXTO], "url": _corto(commit.get("html_url"), MAX_URL),
        # Los cambios los programa Bruno, salvo que el mensaje diga otro nombre.
        "autores": ",".join(autores_de(mensaje, si_no="bruno")),
        "estado": estado_del_pr(pr), "pr": pr.get("number"), "fecha": fecha, "actualizado": fecha,
    }


def _es_vip(asunto: str | None, texto: str | None = "") -> bool:
    """Lo de Clientes VIP es confidencial: un mail con «VIP» en el asunto, o
    que nombra «Clientes VIP», nunca entra al archivo (lo mismo que correo.py)."""
    return "vip" in (asunto or "").lower() or "clientes vip" in " ".join((texto or "").lower().split())


def item_de_informe(linea: str) -> dict | None:
    """Una línea de correo/informes.tsv del cuaderno (fecha, id del mail, PR o
    «-», rama, asunto), o None si no se entiende o es de Clientes VIP. Del
    mail se sabe el asunto y el día: el cuerpo llega con la copia del Storage."""
    partes = linea.rstrip("\r\n").split("\t")
    if len(partes) < 5:
        return None
    fecha_txt, id_, pr_txt, _rama, asunto = (p.strip() for p in (*partes[:4], "\t".join(partes[4:])))
    try:
        dia = date.fromisoformat(fecha_txt)
    except ValueError:
        return None
    if not _ID_DE_MAIL.match(id_) or not asunto or _es_vip(asunto):
        return None
    asunto = " ".join(asunto.split())
    return {
        "clave": f"correo:{id_}", "tipo": "correo", "titulo": asunto[:MAX_TITULO], "texto": "", "url": "",
        "autores": ",".join(autores_de(asunto)), "estado": "",
        "pr": int(pr_txt) if pr_txt.isdigit() else None,
        # Sin la hora: el día, a las 0 de Montevideo (la copia trae la hora justa).
        "fecha": datetime.combine(dia, hora_del_dia(0), tzinfo=URUGUAY),
        "actualizado": datetime.combine(dia, hora_del_dia(0), tzinfo=URUGUAY),
    }


_UNA_DIRECCION = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


def copia_para_guardar(id_: str, asunto: str, texto: str, firma: str | None, pr: int | None,
                       ahora: datetime) -> tuple[str, bytes]:
    """La copia de un mail que manda una rutina por POST /escuadron/correo/copia (31/12/2026: antes la subía
    correo.py directo al Storage): la clave (escuadron/correos/<día de Montevideo>/<id>.json) y el JSON que lee
    item_de_copia, sin ninguna dirección. ValueError si el id no sirve o es de Clientes VIP. Pura."""
    if not _ID_DE_MAIL.match(id_ or ""):
        raise ValueError("El id del mail va con letras, números y guiones.")
    if _es_vip(asunto, texto):
        raise ValueError("Lo de Clientes VIP no va al archivo del Escuadrón.")
    if not " ".join((asunto or "").split()):
        raise ValueError("Falta el asunto.")
    copia = {
        "id": id_, "fecha": ahora.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "firma": _UNA_DIRECCION.sub("[dirección]", firma or "").strip(),
        "asunto": _UNA_DIRECCION.sub("[dirección]", asunto).strip(),
        "texto": _UNA_DIRECCION.sub("[dirección]", texto or ""),
        "pr": pr if isinstance(pr, int) and pr > 0 else None,
    }
    dia = ahora.astimezone(URUGUAY).date().isoformat()
    return f"{PREFIJO_COPIAS}{dia}/{id_}.json", json.dumps(copia, ensure_ascii=False, indent=1).encode("utf-8")


def item_de_copia(datos: Any, id_esperado: str | None = None) -> dict | None:
    """La copia de un mail que dejó correo.py en el Storage ({id, fecha, firma,
    asunto, texto, pr}), o None si no se entiende o es de Clientes VIP."""
    if not isinstance(datos, dict):
        return None
    id_ = str(datos.get("id") or "")
    asunto = " ".join(str(datos.get("asunto") or "").split())
    fecha = _cuando(datos.get("fecha"))
    if not _ID_DE_MAIL.match(id_) or (id_esperado and id_ != id_esperado) or not asunto or fecha is None:
        return None
    if _es_vip(asunto, str(datos.get("texto") or "")):
        return None
    pr = datos.get("pr")
    firma = str(datos.get("firma") or "")
    return {
        "clave": f"correo:{id_}", "tipo": "correo", "titulo": asunto[:MAX_TITULO],
        "texto": str(datos.get("texto") or "")[:MAX_TEXTO], "url": "",
        "autores": ",".join(autores_de(firma) or autores_de(asunto)), "estado": "",
        "pr": pr if isinstance(pr, int) and pr > 0 else None, "fecha": fecha, "actualizado": fecha,
    }


def ve_correos(usuario) -> bool:
    """Los mails del Escuadrón los ve el equipo de Tienda Inglesa: ni las
    agencias (externos) ni los locales de Redexpres."""
    if es_de_afuera(usuario):
        return False
    return bool(getattr(usuario, "is_superuser", False)) or es_del_equipo_de_tienda_inglesa(
        getattr(usuario, "permissions", None))


def como_json(fila: Any, con_texto: bool = False) -> dict:
    """Una cosa del archivo para la pantalla."""
    texto = getattr(fila, "texto", "") or ""
    out = {
        "clave": fila.clave, "tipo": fila.tipo, "titulo": fila.titulo,
        "fecha": fila.fecha.isoformat() if fila.fecha else None,
        "url": fila.url or "", "autores": [a for a in (fila.autores or "").split(",") if a],
        "estado": fila.estado or "", "pr": fila.pr, "resumen": resumen_de(texto),
    }
    if con_texto:
        out["texto"] = texto
    return out


def item_de_leccion(entrada: dict, con_texto: bool = False) -> dict:
    """Una lección del Drive (una entrada del índice de la biblioteca) como una cosa del archivo, igual que las de
    la base. Pura."""
    texto = entrada.get("texto") or ""
    out = {
        "clave": entrada.get("clave") or "", "tipo": LECCION, "titulo": entrada.get("titulo") or "",
        "fecha": entrada.get("fecha"), "url": entrada.get("url") or "",
        "autores": [a for a in (entrada.get("autores") or "").split(",") if a],
        "estado": entrada.get("estado") or "", "pr": None, "resumen": resumen_de(texto[:2_000]),
    }
    if con_texto:
        out["texto"] = texto
    return out


def mezclar(de_la_base: list[tuple[int, datetime | None]], lecciones: list[dict], pagina: int,
            por_pagina: int = POR_PAGINA) -> list[tuple[str, Any]]:
    """Una página de lo de la base y las lecciones del Drive juntos, de lo más nuevo a lo más viejo (como ordena la
    base: sin fecha primero; la misma fecha, el id más alto primero). `de_la_base`: (id, fecha) de los
    `pagina * por_pagina` más nuevos de la base, que alcanzan para cualquier mezcla de esa página. Devuelve
    [("base", id) | ("leccion", entrada)]. Pura."""
    from app.services.biblioteca import momento

    def cuando(fecha) -> float:
        m = momento(fecha)
        return m.timestamp() if m else math.inf

    junto = [(cuando(f), 1, i, "base", i) for i, f in de_la_base]
    junto += [(cuando(e.get("fecha")), 0, e.get("clave") or "", LECCION, e) for e in lecciones]
    junto.sort(key=lambda x: x[:3], reverse=True)
    desde = (max(1, pagina) - 1) * por_pagina
    return [(x[3], x[4]) for x in junto[desde:desde + por_pagina]]


# ---------------------------------------------------------------------------
# Leer
# ---------------------------------------------------------------------------

def _visibles(Archivo, ve: bool) -> list:
    """Lo que esa persona puede ver de la base (las lecciones viejas que hayan quedado ahí, nadie: están en el
    Drive)."""
    return [Archivo.tipo != LECCION] + ([] if ve else [Archivo.tipo != "correo"])


# El escape de la búsqueda: «!» y no la barra (que depende de cómo esté configurada la base).
_ESCAPE = "!"


def _escapar(q: str) -> str:
    """Lo que se busca, con «%» y «_» como letras (no comodines)."""
    return q.replace(_ESCAPE, _ESCAPE * 2).replace("%", _ESCAPE + "%").replace("_", _ESCAPE + "_")


async def total(db, ve: bool) -> int:
    """Cuántas cosas hay en la base del archivo que esa persona puede ver (sin las lecciones, que están en el
    Drive: biblioteca.cuantas_ahora)."""
    from sqlalchemy import func, select

    from app.models.escuadron_archivo import EscuadronArchivo as A

    return int(await db.scalar(select(func.count(A.id)).where(*_visibles(A, ve))) or 0)


async def listar(db, *, tipo: str = "todo", q: str = "", pagina: int = 1, ve: bool = True, agente: str = "") -> dict:
    """Una página del archivo, de lo más nuevo a lo más viejo, con el resumen
    de cuántos hay de cada cosa. Con `agente`, solo lo suyo (la biblioteca de
    cada uno: sus lecciones). Las lecciones vienen del Drive (de memoria casi
    siempre): en «Todo» y «Lecciones» se espera al Drive si hace falta, y si no
    contesta, `aviso` lo dice y se muestra lo demás; en lo demás, solo se cuenta
    lo que haya en memoria (para los números de los filtros)."""
    from sqlalchemy import func, or_, select

    from app.models.escuadron_archivo import EscuadronArchivo as A
    from app.services import biblioteca

    q = " ".join((q or "").split())
    agente = agente if agente in escuadron.POR_CLAVE else ""
    pagina = max(1, int(pagina))
    con_lecciones = tipo in ("todo", LECCION)
    aviso = None
    try:
        todas = await biblioteca.lecciones_del_drive(esperar=con_lecciones) or []
    except biblioteca.SinBiblioteca:
        todas, aviso = [], biblioteca.NO_CONTESTA
    sus = biblioteca.filtrar(todas, agente=agente, q=q) if con_lecciones else []

    filtros = _visibles(A, ve)
    if tipo in TIPOS_DE_LA_BASE:
        filtros.append(A.tipo == tipo)
    if agente:
        # «clara,bruno»: entre comas, para que «sofia» no encuentre otra cosa.
        filtros.append(func.concat(",", A.autores, ",").like(f"%,{agente},%"))
    if q:
        patron = f"%{_escapar(q)}%"
        filtros.append(or_(A.titulo.ilike(patron, escape=_ESCAPE), A.texto.ilike(patron, escape=_ESCAPE)))
    # Del texto, solo el principio: alcanza para el resumen y no se trae todo.
    principio = func.substr(A.texto, 1, 2_000).label("principio")
    columnas = (A.id, A.clave, A.tipo, A.titulo, A.fecha, A.url, A.autores, A.estado, A.pr, principio)
    desde = (pagina - 1) * POR_PAGINA
    if tipo == LECCION:
        cuantos = 0
        items = [item_de_leccion(e) for e in sus[desde:desde + POR_PAGINA]]
    else:
        cuantos = int(await db.scalar(select(func.count(A.id)).where(*filtros)) or 0)
        orden = (A.fecha.desc(), A.id.desc())
        if not sus:
            filas = (await db.execute(
                select(*columnas).where(*filtros).order_by(*orden).offset(desde).limit(POR_PAGINA))).all()
            items = [como_json(_Fila(f, f.principio)) for f in filas]
        else:
            # Con lecciones: primero solo (id, fecha) de lo más nuevo de la base, se mezcla con las lecciones y se
            # trae entero solo lo de la base que cae en esta página.
            claves = (await db.execute(
                select(A.id, A.fecha).where(*filtros).order_by(*orden).limit(desde + POR_PAGINA))).all()
            esta = mezclar([(c.id, c.fecha) for c in claves], sus, pagina)
            ids = [x for cual, x in esta if cual == "base"]
            de_la_base = {f.id: f for f in (await db.execute(
                select(*columnas).where(A.id.in_(ids)))).all()} if ids else {}
            items = [item_de_leccion(x) if cual == LECCION else como_json(_Fila(de_la_base[x], de_la_base[x].principio))
                     for cual, x in esta if cual == LECCION or x in de_la_base]
    por_tipo = (await db.execute(
        select(A.tipo, A.estado, func.count(A.id)).where(*_visibles(A, ve)).group_by(A.tipo, A.estado)
    )).all()
    conteo = {(t, e): n for t, e, n in por_tipo}
    de_cada_uno: dict[str, int] = {}
    for e in todas:
        de_cada_uno[e.get("autores") or ""] = de_cada_uno.get(e.get("autores") or "", 0) + 1
    return {
        "items": items,
        "total": cuantos + len(sus), "pagina": pagina, "por_pagina": POR_PAGINA, "al_dia": al_dia(),
        # Si el Drive no contestó: «La biblioteca del Drive no contesta ahora» (la pantalla lo muestra arriba).
        "aviso": aviso,
        "resumen": {
            "prs": sum(n for (t, _e), n in conteo.items() if t == "pr"),
            "publicados": conteo.get(("pr", "publicado"), 0),
            "correos": sum(n for (t, _e), n in conteo.items() if t == "correo"),
            "cambios": sum(n for (t, _e), n in conteo.items() if t == "commit"),
            "lecciones": len(todas),
            # La biblioteca de cada uno, en el orden del equipo (también los que todavía no estudiaron).
            "lecciones_por_agente": [{"clave": i.clave, "nombre": i.nombre, "n": de_cada_uno.get(i.clave, 0)}
                                     for i in escuadron.INTEGRANTES],
        },
    }


class _Fila:
    """Una fila de la consulta liviana, con el principio del texto."""

    def __init__(self, fila, texto: str | None):
        self._fila = fila
        self.texto = texto or ""

    def __getattr__(self, nombre):
        return getattr(self._fila, nombre)


async def item(db, clave: str, ve: bool) -> dict | None:
    """Una cosa del archivo, con su texto entero. De un PR, además, sus
    cambios y sus mails. None si no está o esa persona no lo puede ver. Una
    lección («leccion:…»), del Drive: biblioteca.SinBiblioteca si no contesta."""
    from sqlalchemy import select

    from app.models.escuadron_archivo import EscuadronArchivo as A

    if clave.startswith(f"{LECCION}:"):
        from app.services import biblioteca

        entrada = next((e for e in await biblioteca.lecciones_del_drive() or [] if e.get("clave") == clave), None)
        return item_de_leccion(entrada, con_texto=True) if entrada else None
    fila = (await db.execute(select(A).where(A.clave == clave))).scalars().first()
    if fila is None or fila.tipo == LECCION or (fila.tipo == "correo" and not ve):
        return None
    out = como_json(fila, con_texto=True)
    if fila.tipo == "pr" and fila.pr is not None:
        tipos = ["commit", "correo"] if ve else ["commit"]
        hijos = (await db.execute(
            select(A).where(A.pr == fila.pr, A.tipo.in_(tipos)).order_by(A.fecha.asc(), A.id.asc())
        )).scalars().all()
        out["commits"] = [como_json(h) for h in hijos if h.tipo == "commit"]
        out["correos"] = [como_json(h) for h in hijos if h.tipo == "correo"]
    return out


# ---------------------------------------------------------------------------
# Ponerse al día
# ---------------------------------------------------------------------------

_candado = asyncio.Lock()
_estado: dict = {"ultima": -math.inf, "al_dia": None}
_tareas: set = set()


def al_dia() -> str | None:
    """Cuándo se puso al día del todo por última vez (ISO), o None."""
    return _estado["al_dia"]


def toca_ponerse_al_dia() -> bool:
    return not _candado.locked() and time.monotonic() - _estado["ultima"] >= CADA_S


def ponerse_al_dia_de_fondo() -> None:
    """Lo pone al día sin hacer esperar a quien abrió la biblioteca."""
    if not toca_ponerse_al_dia():
        return
    tarea = asyncio.create_task(ponerse_al_dia())
    _tareas.add(tarea)
    tarea.add_done_callback(_tareas.discard)


def _abrir_sesion():
    from app.core.database import AsyncSessionLocal

    return AsyncSessionLocal()


class _SinPedidos(Exception):
    """Se cortó por el tope de pedidos de GitHub o por el tiempo: se sigue la
    próxima vez, desde donde quedó. `por_tiempo`: si fue por el tiempo (se
    sigue enseguida) o por el tope de pedidos (se espera la media hora)."""

    def __init__(self, por_tiempo: bool):
        super().__init__()
        self.por_tiempo = por_tiempo


class _Github:
    """Los pedidos a la API pública de GitHub, con tope de pedidos y de tiempo."""

    def __init__(self, cliente, limite: float):
        self.cliente = cliente
        self.limite = limite
        self.pedidos = 0

    def queda(self) -> float:
        return self.limite - time.monotonic()

    async def get(self, ruta: str, **params) -> Any:
        if self.pedidos >= MAX_PEDIDOS_GITHUB or self.queda() <= 0.5:
            raise _SinPedidos(por_tiempo=self.queda() <= 0.5)
        self.pedidos += 1
        cabeceras = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                     "User-Agent": "core-tienda-oficina"}
        if settings.ESCUADRON_GITHUB_TOKEN:
            cabeceras["Authorization"] = f"Bearer {settings.ESCUADRON_GITHUB_TOKEN}"
        r = await self.cliente.get(f"{API_GITHUB}{ruta}", params=params, headers=cabeceras,
                                   timeout=min(PLAZO_PEDIDO_S, self.queda()))
        if r.status_code == 429 or (r.status_code == 403 and r.headers.get("x-ratelimit-remaining") == "0"):
            raise _SinPedidos(por_tiempo=False)
        r.raise_for_status()
        return r.json()


async def _prs_nuevos(gh: _Github, desde: datetime | None) -> list[dict]:
    """Los PR del Escuadrón que cambiaron después de `desde`, del más viejo al
    más nuevo (si se corta a la mitad, la próxima sigue desde ahí)."""
    out: list[dict] = []
    for pagina in range(1, MAX_PAGINAS + 1):
        lote = await gh.get(f"/repos/{REPO}/pulls", state="all", sort="updated", direction="desc",
                            per_page=100, page=pagina)
        if not isinstance(lote, list):
            break
        for pr in lote:
            cambio = _cuando(pr.get("updated_at"))
            if desde is not None and cambio is not None and cambio <= desde:
                return sorted(out, key=lambda p: p.get("updated_at") or "")
            if es_del_escuadron(pr):
                out.append(pr)
        if len(lote) < 100:
            break
    return sorted(out, key=lambda p: p.get("updated_at") or "")


async def _leer_lo_que_hay() -> tuple[datetime | None, dict[int, str], set[int], set[str]]:
    """Lo que ya está guardado: hasta cuándo están los PR, el estado de cada
    PR, qué PR ya tienen sus cambios y qué mails ya tienen su texto. Una
    consulta corta, y se suelta la conexión."""
    from sqlalchemy import func, select

    from app.models.escuadron_archivo import EscuadronArchivo as A

    async with _abrir_sesion() as db:
        desde = await db.scalar(select(func.max(A.actualizado)).where(A.tipo == "pr"))
        estados = dict((await db.execute(select(A.pr, A.estado).where(A.tipo == "pr"))).all())
        con_cambios = set((await db.execute(select(A.pr).where(A.tipo == "commit").distinct())).scalars().all())
        con_texto = set((await db.execute(
            select(A.clave).where(A.tipo == "correo", A.texto != ""))).scalars().all())
    return desde, estados, con_cambios, con_texto


async def _bajar_github(gh: _Github, desde, estados: dict[int, str], con_cambios: set[int]) -> tuple[list[dict], str]:
    """Los PR que cambiaron y, de los que hace falta, sus cambios. Devuelve las
    filas (lo que llegó, aunque se corte) y cómo terminó: «completo»,
    «tiempo» (sigue enseguida) o «cortado» (sigue en la media hora)."""
    filas: list[dict] = []
    try:
        prs = await _prs_nuevos(gh, desde)
        for pr in prs:
            fila = item_de_pr(pr)
            if fila is None:
                continue
            numero = fila["pr"]
            # Los cambios se bajan si todavía no están, si el PR está abierto
            # (pueden sumarse) o si recién se cerró o se publicó.
            if numero not in con_cambios or fila["estado"] == "abierto" or estados.get(numero) != fila["estado"]:
                commits = await gh.get(f"/repos/{REPO}/pulls/{numero}/commits", per_page=100)
                filas += [c for c in (item_de_commit(x, pr) for x in (commits or [])) if c]
            filas.append(fila)   # el PR después de sus cambios: si se corta, se vuelve a bajar
    except _SinPedidos as corte:
        logger.info("escuadron_archivo: se cortó por %s; sigue la próxima",
                    "el tiempo" if corte.por_tiempo else "el tope de pedidos de GitHub")
        return filas, "tiempo" if corte.por_tiempo else "cortado"
    except Exception as exc:  # noqa: BLE001  (se guarda lo que llegó)
        logger.info("escuadron_archivo: GitHub no contestó bien (%s); sigue la próxima", type(exc).__name__)
        return filas, "cortado"
    return filas, "completo"


async def _bajar_informes(cliente, limite: float) -> list[dict]:
    """Las líneas de correo/informes.tsv del cuaderno (público, sin la API)."""
    if limite - time.monotonic() <= 0.5:
        return []
    r = await cliente.get(INFORMES, headers={"User-Agent": "core-tienda-oficina"},
                          timeout=min(PLAZO_PEDIDO_S, limite - time.monotonic()))
    if r.status_code == 404:
        return []
    r.raise_for_status()
    return [f for f in (item_de_informe(l) for l in r.text.splitlines()) if f]


def _bajar_copias(ya: set[str]) -> list[dict]:
    """Las copias de los mails que todavía no están (las más nuevas primero,
    hasta MAX_COPIAS): desde el 31/12/2026, del Drive del Escuadrón (las deja
    POST /escuadron/correo/copia) y, lo de antes que todavía no se copió, del
    Storage. Sin ninguno de los dos, ninguna."""
    from app.services import precios_semana

    almacen = precios_semana.almacen()
    if not almacen.hay_storage:
        return []
    nuevas = []
    for clave in sorted(almacen.listar(PREFIJO_COPIAS), reverse=True):
        m = _COPIA.match(clave)
        if m and f"correo:{m.group(1)}" not in ya:
            nuevas.append((clave, m.group(1)))
    filas = []
    for clave, id_ in nuevas[:MAX_COPIAS]:
        try:
            datos = json.loads((almacen.leer(clave) or b"").decode("utf-8"))
        except ValueError:
            continue
        fila = item_de_copia(datos, id_)
        if fila:
            filas.append(fila)
    return filas


async def guardar(db, filas: list[dict]) -> int:
    """Guarda las filas (nuevas o al día). Un mail que ya tiene su texto no lo
    pierde con la línea del índice, que no lo trae; los cambios de un PR siguen
    su estado. Devuelve cuántas tocó. No hace commit."""
    from sqlalchemy import select, update

    from app.models.escuadron_archivo import EscuadronArchivo as A

    if not filas:
        return 0
    por_clave: dict[str, dict] = {}
    for f in filas:
        previa = por_clave.get(f["clave"])
        # Si la misma cosa viene dos veces (el índice y la copia), gana la que trae texto.
        if previa is None or (f["texto"] and not previa["texto"]):
            por_clave[f["clave"]] = f
    existentes = {a.clave: a for a in (await db.execute(
        select(A).where(A.clave.in_(list(por_clave))))).scalars().all()}
    for clave, f in por_clave.items():
        fila = existentes.get(clave)
        if fila is None:
            db.add(A(**f))
            continue
        for campo, valor in f.items():
            if campo == "texto" and not valor and fila.texto:
                continue   # la línea del índice no le borra el cuerpo al mail
            if campo in ("fecha", "actualizado") and f["tipo"] == "correo" and not f["texto"] and fila.texto:
                continue   # ni la hora justa que trajo la copia
            if campo == "pr" and valor is None:
                continue
            if campo == "autores" and not valor:
                continue
            setattr(fila, campo, valor)
    for f in por_clave.values():
        if f["tipo"] == "pr":
            await db.execute(update(A).where(A.tipo == "commit", A.pr == f["pr"]).values(estado=f["estado"]))
    return len(por_clave)


async def ponerse_al_dia(forzar: bool = False) -> bool:
    """Trae lo nuevo de GitHub, del índice de informes y del Storage, y lo
    guarda. Como mucho una vez cada CADA_S (salvo `forzar`), una a la vez y
    en PLAZO_S. Nunca tira: devuelve si quedó al día del todo."""
    if _candado.locked() or (not forzar and time.monotonic() - _estado["ultima"] < CADA_S):
        return False
    async with _candado:
        _estado["ultima"] = time.monotonic()
        limite = time.monotonic() + PLAZO_S
        completo = True
        filas: list[dict] = []
        try:
            import httpx

            desde, estados, con_cambios, con_texto = await _leer_lo_que_hay()
            async with httpx.AsyncClient(follow_redirects=False) as cliente:
                de_github, como = await _bajar_github(_Github(cliente, limite), desde, estados, con_cambios)
                filas += de_github
                completo = como == "completo"
                if como == "tiempo":
                    _estado["ultima"] = time.monotonic() - CADA_S + SEGUIR_EN_S
                try:
                    filas += await _bajar_informes(cliente, limite)
                except Exception as exc:  # noqa: BLE001
                    completo = False
                    logger.info("escuadron_archivo: no se pudo leer el índice de informes (%s)", type(exc).__name__)
            try:
                filas += await asyncio.wait_for(asyncio.to_thread(_bajar_copias, con_texto),
                                                timeout=max(1.0, limite - time.monotonic()))
            except Exception as exc:  # noqa: BLE001  (el texto de un error del Storage puede traer su dirección)
                completo = False
                logger.info("escuadron_archivo: no se pudieron leer las copias de los mails (%s)", type(exc).__name__)
            async with _abrir_sesion() as db:
                await guardar(db, filas)
                await db.commit()
        except Exception as exc:  # noqa: BLE001
            logger.warning("escuadron_archivo: no se pudo poner al día (%s)", type(exc).__name__)
            return False
        if completo:
            _estado["al_dia"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return completo
