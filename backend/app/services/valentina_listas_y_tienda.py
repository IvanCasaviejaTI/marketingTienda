"""Valentina en Listas de monitoreo y en Productos Tienda Inglesa (Ivan, 15/12/2026: «te dije que revises
todas las herramientas, el asistente de cada uno debe ser el que tiene la tarea»).

El chat de abajo a la derecha de esas dos pantallas de Precios. Es la Valentina de Precios (agentes.TAREAS,
ámbito «precios», con su memoria): acá contesta al instante sobre las listas de quien le escribe y sobre el
catálogo de Tienda Inglesa, con lo que ya hace en Precios: lee el precio de hoy y el de antes de cada
producto, los gemelos de las otras cadenas, la ficha de cada SKU y, si hace falta, busca en vivo en las
cadenas (precios_ia.buscar_precios_para_chat, la misma búsqueda de Buscar precios). Solo lee: agregar, sacar,
compartir o relacionar lo hace la persona con los botones. Quien puede pedirle cambios al Escuadrón (un admin o
escuadron.pedir, 0119) se los pide acá (agentes.HERRAMIENTA_PEDIR_CAMBIO).

Cómo sabe dónde está y qué tiene a la vista: la pantalla manda `pantalla` («listas» o «productos_ti») y lo
que se ve (`contexto`): en las listas, la pestaña, las listas abiertas, lo buscado en Relacionadas y el día
del link de los cambios; en el catálogo, lo buscado y los SKUs que se ven. Los nombres y los precios los lee
ella de la base y del catálogo, no de lo que manda la pantalla. Lo demás lo busca con las herramientas, que
dependen de los permisos de quien escribe: las listas con `precios.listas`, el catálogo con
`precios.productos_ti` (lo de Tienda es secreto: models/role.LO_DE_TIENDA) y la ficha con cualquiera de los
dos, como en routes/fichas.py.

La Valentina de Buscar precios y del gráfico sigue siendo precios_ia.responder_consulta: esa trabaja sobre la
búsqueda de la pantalla, la filtra y guarda la conversación. Esta no guarda nada más que lo que gasta.
"""
from __future__ import annotations

import heapq
import json
import logging
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

import anthropic
from sqlalchemy import Integer, and_, bindparam, exists, func, select
from sqlalchemy.dialects.postgresql import ARRAY

from app.core.alcance import hoy_en_uruguay
from app.core.config import settings
from app.core.externos import puede_tener
from app.models.user import User
from app.models.watchlist import Watchlist
from app.models.watchlist_item import WatchlistItem
from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
from app.models.watchlist_share import WatchlistShare
from app.services import agentes
from app.services.ai_usage_service import log_ai_usage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Pantalla:
    clave: str
    nombre: str    # como la dice Valentina
    ruta: str      # la de la pantalla (los pedidos de cambios dicen de dónde vienen)
    permiso: str   # el de la pantalla: sin él no se le habla ahí
    feature: str   # en ai_usage_logs: lo que gasta y el tope por día de cada una


PANTALLAS: dict[str, Pantalla] = {
    "listas": Pantalla("listas", "Listas de monitoreo", "/precios/listas", "precios.listas",
                       "precios_valentina_listas"),
    "productos_ti": Pantalla("productos_ti", "Productos Tienda Inglesa", "/precios/tienda-inglesa",
                             "precios.productos_ti", "precios_valentina_productos_ti"),
}
# El de la Valentina de Precios (Buscar precios, el gráfico, los gemelos): el mismo criterio acá.
PERMISO_IA = "ai.precios"

MAX_VUELTAS = 4
MAX_RESPUESTA_TOKENS = 900
MAX_LISTAS = 40          # las listas que lee de entrada
MAX_PRODUCTOS = 60       # de una lista de monitoreo
MAX_RELACIONES = 10      # productos de Tienda de una relacionada, cada uno con sus gemelos
MAX_GEMELOS = 6          # gemelos por producto de Tienda
MAX_CAMBIOS = 30
MAX_CATALOGO = 15        # productos del catálogo por búsqueda
MAX_A_LA_VISTA = 15      # productos del catálogo que se ven en la pantalla, de entrada
DIAS_DE_CAMBIOS = 7      # «¿qué cambió?» sin decir desde cuándo
TOPE_EN_VIVO = 40.0      # segundos de la búsqueda en vivo (la pantalla espera hasta 2 minutos)

# Lo que se lee de cada producto: nunca la fila entera. Un producto de una lista tiene 22 columnas (la url, el
# término de búsqueda, la foto, el código de barras…) y acá se usan pocas. Con la «Piloto relacionados» (32.740
# productos), «¿qué bajó esta semana?» los leía todos con select(WatchlistItem): ~32 mil objetos, unos 60 MB y
# 1,5 s de CPU en una PC de la oficina; en Render (512 MB, CPU chica) el servidor dejaba de contestar unos 15 s.
# Ahora, como listas_livianas.cambios_desde, se piden solo las columnas que se usan.
DE_UN_PRODUCTO = (WatchlistItem.id, WatchlistItem.relacion_id, WatchlistItem.tienda, WatchlistItem.nombre,
                  WatchlistItem.sucursal_nombre, WatchlistItem.precio_actual, WatchlistItem.moneda,
                  WatchlistItem.ultimo_chequeo, WatchlistItem.coincidencia, WatchlistItem.como)   # item_resumido
SI_CAMBIO = (WatchlistItem.id, WatchlistItem.precio_actual, WatchlistItem.moneda)               # cambio_desde
DE_UN_CAMBIO = (WatchlistItem.id, WatchlistItem.watchlist_id, WatchlistItem.tienda, WatchlistItem.nombre,
                WatchlistItem.sucursal_nombre, WatchlistItem.precio_actual, WatchlistItem.moneda)   # un_cambio

PESTANAS = {"mias": "Mis listas", "compartidas": "Compartidas conmigo", "relacionadas": "Relacionadas",
            "finalizadas": "Finalizadas"}
# Cómo se decidió que un producto de otra cadena es el mismo que el de Tienda (lib/precios/relacionados.ts).
COMO_DEL_PAR = {"codigo": "por código", "ia": "vos, con las fotos", "parecido": "por parecido", "a_mano": "a mano",
                "revisar": "para revisar", "foto": "mismo código y misma foto", "ficha": "por la ficha"}

COMO_SON_LAS_LISTAS = (
    "CÓMO SON LAS LISTAS DE MONITOREO (lo que ve la persona, para explicarlo):\n"
    "- Son los productos de la competencia que se siguen. Se suman con la estrellita de Buscar precios (o con "
    "«Buscar gemelos») y se chequean solos una vez por día, a las 7 de la mañana. Si cambia un precio, avisa en la "
    "campanita y en un mail con el resumen; cada uno lo elige con la campanita de la lista o de cada producto de "
    "Tienda.\n"
    "- Pestañas: Mis listas, Compartidas conmigo (de otra persona: se ven, no se cambian), Relacionadas y "
    "Finalizadas (ya no se chequean: se baja el historial en Excel y la propia se puede reactivar).\n"
    "- Cada lista arranca cerrada y se abre tocando su nombre. Cada producto muestra la cadena, la sucursal, el "
    "último chequeo y el precio; sin precio, no está cargado en esa sucursal.\n"
    "- Relacionadas: cada producto de Tienda Inglesa (con su código R-000123) con el mismo producto en las otras "
    "cadenas (los gemelos), el porcentaje de coincidencia y cómo se decidió. Coincidencia baja: menos de 70 %; "
    "media: de 70 a 89 %; alta: 90 % o más. «Buscar gemelos» suma cadenas y «Relacionar con Tienda» busca el de "
    "Tienda de cada producto de una lista propia.\n"
    "- «¿Dónde conviene comprar esta lista?» suma cantidad por precio en cada lugar (en Tienda, la oferta si hay; "
    "en cada cadena, su producto más barato) y dice dónde sale menos el surtido entero.\n"
    "- Desde el chat no agregás, sacás, compartís, finalizás ni borrás nada: eso lo hace la persona con los "
    "botones de cada lista."
)

COMO_ES_EL_CATALOGO = (
    "CÓMO ES PRODUCTOS TIENDA INGLESA (lo que ve la persona, para explicarlo):\n"
    "- El catálogo del e-commerce de Tienda Inglesa (unos 53.000 productos) con su precio, su oferta y su foto. "
    "Se actualiza solo cada 6 horas. Se busca por nombre, por SKU o pegando una columna de SKUs de un Excel, y "
    "se ven de a 15.\n"
    "- Al tocar un producto: la foto grande («Bajar foto»), «Buscar gemelos» (con Listas de monitoreo) y «En "
    "otras cadenas»: la ficha, el número de ese producto en cada cadena (GDU es uno solo para Disco, Devoto y "
    "Géant) y cómo se confirmó.\n"
    "- «Bajar fotos» arma un ZIP (hasta 200) y «Bajar la ficha (Excel)» baja la ficha entera."
)

HERRAMIENTA_VER_LISTA = {
    "name": "ver_lista",
    "description": (
        "Los productos de una lista de quien te escribe (por su número), con el precio de hoy, el de antes del "
        "último cambio y el último chequeo. En una relacionada, cada producto de Tienda Inglesa (con su precio y "
        "su oferta) con sus gemelos de las otras cadenas. Con «buscar», solo los que tienen esas palabras (en una "
        "relacionada también un código R-000123 o un SKU)."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "lista_id": {"type": "integer", "description": "El número de la lista"},
            "buscar": {"type": "string", "description": "Palabras del producto o de la cadena (opcional)"},
        },
        "required": ["lista_id"],
    },
}
HERRAMIENTA_CAMBIOS = {
    "name": "cambios_de_precio",
    "description": (
        "Los productos de las listas activas de quien te escribe que cambiaron de precio desde un día (si no lo "
        f"dice, los últimos {DIAS_DE_CAMBIOS} días): de cuánto a cuánto, cuándo, en qué cadena y en qué lista, lo "
        "más nuevo primero. Se puede pedir de una sola lista."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "desde": {"type": "string", "description": "AAAA-MM-DD (opcional)"},
            "lista_id": {"type": "integer", "description": "Solo esa lista (opcional)"},
        },
    },
}
HERRAMIENTA_CATALOGO = {
    "name": "buscar_en_tienda",
    "description": (
        "Busca en el catálogo de Tienda Inglesa (el de Productos Tienda Inglesa) por nombre, por SKU o por varios "
        f"SKUs separados por espacios: cuántos hay y los primeros {MAX_CATALOGO}, con su precio, su oferta y su "
        "marca."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"texto": {"type": "string", "description": "Nombre, SKU o SKUs"}},
        "required": ["texto"],
    },
}
HERRAMIENTA_FICHA = {
    "name": "ficha_de_cadenas",
    "description": (
        "La ficha de un producto de Tienda Inglesa (por su SKU): su número y su nombre en cada cadena y cómo se "
        "confirmó. Sin precios: los de hoy están en las listas o en la búsqueda en vivo."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"sku": {"type": "string", "description": "El SKU de Tienda Inglesa"}},
        "required": ["sku"],
    },
}
HERRAMIENTA_EN_VIVO = {
    "name": "buscar_precios",
    "description": (
        "Busca en vivo un producto en las cadenas de la competencia, como Buscar precios: los primeros resultados "
        "con su precio, y qué cadenas no contestaron. Tarda (hasta un minuto): usala solo si lo que te preguntan "
        "no está en las listas ni en el catálogo, o si piden el precio de hoy en una cadena que no está."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"termino": {"type": "string", "description": "Qué buscar, por ejemplo «leche conaprole 1 l»"}},
        "required": ["termino"],
    },
}


# ── Lo que lee, en pocas palabras (puras) ─────────────────────────────────────

def _dia(valor) -> str | None:
    """«2026-12-14» de una fecha o de un texto ISO. Pura."""
    if not valor:
        return None
    return (valor.isoformat() if hasattr(valor, "isoformat") else str(valor))[:10]


def _fecha_valida(valor) -> str | None:
    """El día, si es una fecha de verdad (el del link de los cambios puede venir roto). Pura."""
    try:
        return date.fromisoformat(_dia(valor) or "").isoformat()
    except ValueError:
        return None


def _corto(texto, largo: int = 100) -> str:
    t = " ".join(str(texto or "").split())
    return t if len(t) <= largo else t[:largo - 1].rstrip() + "…"


def item_resumido(item, antes: dict | None = None) -> dict:
    """Un producto de una lista como lo lee Valentina: la cadena, el nombre, la sucursal, el precio de hoy (sin
    precio: no está en esa sucursal), el de antes del último cambio y el último chequeo; en una relacionada,
    también qué tan parecido es al de Tienda y cómo se decidió. Pura."""
    d: dict = {"cadena": item.tienda, "nombre": _corto(item.nombre, 140), "precio": item.precio_actual,
               "moneda": item.moneda}
    if item.precio_actual is None:
        d["sin_precio"] = "no está cargado en esa sucursal"
    if getattr(item, "sucursal_nombre", None):
        d["sucursal"] = item.sucursal_nombre
    if antes:
        d["antes"] = {"precio": antes.get("precio"), "moneda": antes.get("moneda"), "cambio_el": _dia(antes.get("desde"))}
    d["ultimo_chequeo"] = _dia(getattr(item, "ultimo_chequeo", None))
    if getattr(item, "coincidencia", None) is not None:
        d["coincidencia"] = item.coincidencia
    if getattr(item, "como", None):
        d["como"] = COMO_DEL_PAR.get(item.como, item.como)
    return d


def relacion_resumida(rel: dict, gemelos: list[dict], total_gemelos: int | None = None) -> dict:
    """Un producto de Tienda Inglesa de una relacionada (relacionados.relacion_como_json) con sus gemelos ya
    resumidos (item_resumido). Pura."""
    d = {"codigo": rel["codigo"], "sku": rel["ti_sku"], "nombre": _corto(rel["ti_nombre"], 140),
         "marca": rel.get("ti_marca"), "precio_tienda": rel.get("ti_precio"), "oferta_tienda": rel.get("ti_oferta"),
         "moneda": rel.get("ti_moneda"), "gemelos": gemelos[:MAX_GEMELOS]}
    total = len(gemelos) if total_gemelos is None else total_gemelos
    if total > MAX_GEMELOS:
        d["gemelos_que_no_se_muestran"] = total - MAX_GEMELOS
    return d


def lista_resumida(lista, dueno: str | None, es_propia: bool, resumen: dict) -> dict:
    """Una lista sin sus productos: lo de su encabezado. `resumen`: listas_livianas.resumen. Pura."""
    return {"id": lista.id, "nombre": _corto(lista.nombre, 120), "tipo": lista.tipo or "monitoreo",
            "estado": lista.estado, "propia": es_propia, "compartida_por": None if es_propia else dueno,
            "hasta": _dia(lista.fecha_fin), "productos": resumen.get("cantidad_items", 0),
            "de_tienda": resumen.get("cantidad_relaciones", 0)}


def linea_de_lista(l: dict) -> str:
    """«- #12 «Lácteos» (de monitoreo, activa, compartida por Ana, hasta 2026-12-31): 14 productos». Pura."""
    tipo = "relacionada" if l["tipo"] == "relacionada" else "de monitoreo"
    datos = [tipo, l["estado"], "tuya" if l["propia"] else f"compartida por {l['compartida_por'] or 'otra persona'}"]
    if l.get("hasta"):
        datos.append(f"hasta {l['hasta']}")
    cuantos = (f"{l['de_tienda']} productos de Tienda con {l['productos']} de las cadenas"
               if l["tipo"] == "relacionada" else f"{l['productos']} productos")
    return f"- #{l['id']} «{l['nombre']}» ({', '.join(datos)}): {cuantos}"


def producto_resumido(p) -> dict:
    """Un producto del catálogo de Tienda (productos_ti.Producto). Pura."""
    d = {"sku": p.sku, "nombre": _corto(p.nombre, 140), "precio": p.precio, "oferta": p.oferta, "moneda": p.moneda}
    if getattr(p, "marca", None):
        d["marca"] = p.marca
    if getattr(p, "seccion", None):
        d["seccion"] = p.seccion
    return d


def a_la_vista_en_listas(contexto: dict, listas: list[dict]) -> str:
    """Lo que tiene a la vista en Listas de monitoreo, en una línea. Las abiertas se nombran solo si son de quien
    escribe (`listas`: lista_resumida). Pura."""
    partes = []
    pestana = PESTANAS.get(contexto.get("pestana") or "")
    if pestana:
        partes.append(f"la pestaña «{pestana}»")
    por_id = {l["id"]: l for l in listas}
    abiertas = [por_id[i] for i in dict.fromkeys(contexto.get("abiertas") or []) if i in por_id]
    if abiertas:
        partes.append("abiertas: " + ", ".join(f"#{l['id']} «{l['nombre']}»" for l in abiertas[:10]))
    elif pestana:
        partes.append("ninguna lista abierta")
    buscando = _corto(contexto.get("buscando"), 100)
    if buscando:
        partes.append(f"buscando «{buscando}» en las relacionadas")
    if (desde := _fecha_valida(contexto.get("cambios_desde"))):
        partes.append(f"llegó con el link de los cambios de precio desde el {desde}: lo que cambió va primero y marcado")
    return ("LO QUE TIENE A LA VISTA AHORA: " + "; ".join(partes) + ".") if partes else ""


def a_la_vista_en_el_catalogo(buscado: str, productos: list[dict], sin_catalogo: bool = False) -> str:
    """Lo buscado en Productos Tienda Inglesa y los productos que se ven (producto_resumido). Pura."""
    buscado = _corto(buscado, 120)
    if not buscado and not productos:
        return "LO QUE TIENE A LA VISTA AHORA: todavía no buscó nada."
    lineas = [f"LO QUE TIENE A LA VISTA AHORA: buscó «{buscado}»" + ("." if productos else " (no se ve ningún producto).")]
    if sin_catalogo:
        lineas.append("(No pude leer el catálogo ahora para ver sus precios.)")
    for p in productos[:MAX_A_LA_VISTA]:
        oferta = f", oferta {p['oferta']}" if p.get("oferta") is not None else ""
        lineas.append(f"- SKU {p['sku']} «{p['nombre']}»: {p['moneda']} {p['precio']}{oferta}")
    return "\n".join(lineas)


def herramientas_de(usuario) -> list[dict]:
    """Las herramientas que puede usar con quien le escribe: lo de Tienda, solo con su permiso (las listas con
    `precios.listas`, el catálogo con `precios.productos_ti`, la ficha con cualquiera de los dos, como
    routes/fichas.PUEDE_VER). La búsqueda en vivo es la de Valentina en Precios. Pura."""
    listas = puede_tener(usuario, "precios.listas")
    catalogo = puede_tener(usuario, "precios.productos_ti")
    out: list[dict] = []
    if listas:
        out += [HERRAMIENTA_VER_LISTA, HERRAMIENTA_CAMBIOS]
    if catalogo:
        out.append(HERRAMIENTA_CATALOGO)
    if listas or catalogo:
        out.append(HERRAMIENTA_FICHA)
    out.append(HERRAMIENTA_EN_VIVO)
    if agentes.puede_pedir_cambios(usuario):
        out.append(agentes.HERRAMIENTA_PEDIR_CAMBIO)
    return out


def sistema(pantalla: str, memoria: str, usuario, listas: list[dict], a_la_vista: str) -> str:
    """Quién es y lo que sabe de entrada: la Valentina de Precios, cómo es la pantalla, las listas de quien
    escribe, lo que tiene a la vista y qué hacer si le piden un cambio. Pura."""
    p = PANTALLAS[pantalla]
    que = ("las listas de monitoreo de quien te escribe y sus productos" if pantalla == "listas"
           else "los productos de Tienda Inglesa que busca quien te escribe")
    partes = [
        agentes.persona("precios", memoria, soporte=True),
        f"Ahora estás en {p.nombre}: contestás sobre {que}, con lo que hacés en Precios (los precios de hoy y de "
        "antes, los gemelos de las otras cadenas, la ficha, la búsqueda en vivo). Para datos puntuales usá las "
        "herramientas: nunca inventes un precio, un producto ni un cambio; si no lo encontrás, decilo. Cada precio "
        "con su moneda (UYU son pesos, USD son dólares) y nunca compares pesos con dólares como si fueran lo mismo. "
        "Decí de qué día es cada precio cuando importe. Contestá corto, en castellano rioplatense.",
        COMO_SON_LAS_LISTAS if pantalla == "listas" else COMO_ES_EL_CATALOGO,
    ]
    if listas:
        lineas = [linea_de_lista(l) for l in listas[:MAX_LISTAS]]
        if len(listas) > MAX_LISTAS:
            lineas.append(f"- … y {len(listas) - MAX_LISTAS} más.")
        partes.append("LAS LISTAS DE QUIEN TE ESCRIBE (propias y compartidas con él o ella):\n" + "\n".join(lineas))
    elif pantalla == "listas":
        partes.append("Quien te escribe todavía no tiene listas: se arman con la estrellita de Buscar precios.")
    if a_la_vista:
        partes.append(a_la_vista)
    partes.append(agentes.instruccion_de_cambios(usuario))
    return "\n\n".join(x for x in partes if x)


# ── Lo que lee de la base y del catálogo ──────────────────────────────────────

def _accesibles(user_id: int):
    """Las listas de la persona: propias o compartidas con ella (como routes/watchlist._listas_de)."""
    compartida = exists().where(WatchlistShare.watchlist_id == Watchlist.id, WatchlistShare.user_id == user_id)
    return (Watchlist.user_id == user_id) | compartida


async def _listas(db, user_id: int) -> list[dict]:
    """Las listas de la persona, sin sus productos, las más viejas primero (como la pantalla). Solo lo de su
    encabezado: no la fila entera (las sucursales de referencia de cada una no se usan acá)."""
    from app.services import listas_livianas

    filas = (await db.execute(
        select(Watchlist.id, Watchlist.user_id, Watchlist.nombre, Watchlist.tipo, Watchlist.estado,
               Watchlist.fecha_fin, User.full_name)
        .join(User, User.id == Watchlist.user_id).where(_accesibles(user_id)).order_by(Watchlist.created_at)
    )).all()
    resumen = await listas_livianas.resumen(db, [f.id for f in filas])
    return [lista_resumida(f, f.full_name, f.user_id == user_id, resumen.get(f.id, {})) for f in filas]


async def _activas(db, user_id: int, lista_id: int | None = None) -> dict[int, str]:
    """Las listas activas de la persona (propias o compartidas) con su nombre, las más viejas primero: lo único
    que hace falta para contar los cambios (sin los conteos de cada una que arma _listas)."""
    condiciones = [_accesibles(user_id), Watchlist.estado == "activa"]
    if lista_id is not None:
        condiciones.append(Watchlist.id == lista_id)
    filas = (await db.execute(
        select(Watchlist.id, Watchlist.nombre).where(*condiciones).order_by(Watchlist.created_at)
    )).all()
    return {i: _corto(nombre, 120) for i, nombre in filas}


async def _lista(db, lista_id: int, user_id: int):
    return (await db.execute(
        select(Watchlist).where(Watchlist.id == lista_id, _accesibles(user_id))
    )).scalar_one_or_none()


def _entero(valor) -> int | None:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


async def ver_lista(db, user_id: int, lista_id, buscar: str = "") -> dict:
    from app.services import lista_por_paginas, listas_livianas, relacionados

    lista = await _lista(db, _entero(lista_id) or 0, user_id)
    if lista is None:
        return {"error": "Esa lista no está entre las de quien te escribe (ni entre las compartidas con él o ella)."}
    texto = _corto(buscar, 100)
    encabezado = {"id": lista.id, "nombre": lista.nombre, "tipo": lista.tipo or "monitoreo", "estado": lista.estado,
                  "buscando": texto or None}
    if (lista.tipo or "monitoreo") == "relacionada":
        vista = lista_por_paginas.leer_vista(q=texto)
        ids, total, _ = await lista_por_paginas.ids_de_la_pagina(db, lista.id, user_id, vista, 1, MAX_RELACIONES)
        relaciones = await lista_por_paginas.relaciones_por_id(db, ids)
        items = (await db.execute(
            select(*DE_UN_PRODUCTO).where(WatchlistItem.watchlist_id == lista.id, WatchlistItem.relacion_id.in_(ids))
            .order_by(WatchlistItem.id)
        )).all() if ids else []
        antes = await relacionados.precios_anteriores(db, [it.id for it in items])
        por_relacion: dict[int, list[dict]] = defaultdict(list)
        for it in items:
            por_relacion[it.relacion_id].append(item_resumido(it, antes.get(it.id)))
        return {**encabezado, "productos_de_tienda": total, "se_muestran": len(relaciones),
                "productos": [relacion_resumida(r, por_relacion.get(r["id"], [])) for r in relaciones]}
    condiciones = [WatchlistItem.watchlist_id == lista.id]
    palabras = listas_livianas.normalizar(texto).split()[:listas_livianas.TOPE_PALABRAS]
    if palabras:
        condiciones.append(and_(*[func.strpos(WatchlistItem.busqueda, p) > 0 for p in palabras]))
    total = await db.scalar(select(func.count()).select_from(WatchlistItem).where(*condiciones))
    items = (await db.execute(
        select(*DE_UN_PRODUCTO).where(*condiciones).order_by(WatchlistItem.id).limit(MAX_PRODUCTOS)
    )).all()
    antes = await relacionados.precios_anteriores(db, [it.id for it in items])
    return {**encabezado, "productos_total": int(total or 0), "se_muestran": len(items),
            "productos": [item_resumido(it, antes.get(it.id)) for it in items]}


def desde_cuando(texto, hoy: date) -> date:
    """El día desde el que se cuentan los cambios: el que pidió (AAAA-MM-DD, nunca después de hoy) o, si no
    dijo o no se entiende, los últimos DIAS_DE_CAMBIOS días. Pura."""
    try:
        return min(date.fromisoformat(str(texto or "")[:10]), hoy)
    except ValueError:
        return hoy - timedelta(days=DIAS_DE_CAMBIOS)


def sentido(precio_actual: float, moneda: str | None, anterior: tuple) -> str:
    """«bajó», «subió» o «cambió de moneda» (ahí no se comparan los números). `anterior`: (precio y moneda de
    antes, desde cuándo rige el de ahora), de relacionados.ultimos_dos_precios. Pura."""
    precio_antes, moneda_antes, _ = anterior
    if moneda_antes != moneda:
        return "cambió de moneda"
    return "bajó" if precio_actual < precio_antes else "subió"


def un_cambio(item, anterior: tuple, lista: str | None) -> dict:
    """Un cambio de precio de un producto (`item`: lo de DE_UN_CAMBIO). Pura."""
    precio_antes, moneda_antes, rige = anterior
    d = {"lista": lista, "cadena": item.tienda, "nombre": _corto(item.nombre, 140), "antes": precio_antes,
         "moneda_antes": moneda_antes, "ahora": item.precio_actual, "moneda": item.moneda, "el": _dia(rige),
         "sentido": sentido(item.precio_actual, item.moneda, anterior)}
    if getattr(item, "sucursal_nombre", None):
        d["sucursal"] = item.sucursal_nombre
    return d


def _entre(columna, ids):
    """`columna IN (SELECT unnest(ids))`: miles de números en un solo parámetro (como
    carga_de_relaciones._entre; uno por número pasaría el tope de 32.767 de Postgres)."""
    return columna.in_(select(func.unnest(bindparam(None, list(ids), type_=ARRAY(Integer)))))


async def cambios_de_precio(db, user_id: int, desde: date, lista_id: int | None = None) -> dict:
    """Lo que cambió de precio desde ese día (de Uruguay) en las listas activas de la persona, como lo cuenta
    listas_livianas.cambios_desde (sin mirar sus campanitas: acá se pregunta por todo lo que cambió), lo más
    nuevo primero.

    Liviano aunque la lista sea enorme (la «Piloto relacionados», 32.740 productos): de cada producto que
    pudo cambiar se leen solo el precio y la moneda de hoy (SI_CAMBIO), y el nombre, la cadena y la sucursal
    solo de los MAX_CAMBIOS que se muestran (DE_UN_CAMBIO). Nunca la fila entera."""
    from app.services import listas_livianas, relacionados

    activas = await _activas(db, user_id, lista_id)
    if lista_id is not None and not activas:
        return {"error": "Esa lista no está entre las activas de quien te escribe."}
    nada = {"desde": desde.isoformat(), "total": 0, "bajaron": 0, "subieron": 0, "cambios": []}
    if not activas:
        return nada
    inicio = listas_livianas.inicio_del_dia(desde)
    H = WatchlistPrecioHistorial
    recientes = (select(H.watchlist_item_id).join(WatchlistItem, WatchlistItem.id == H.watchlist_item_id)
                 .where(WatchlistItem.watchlist_id.in_(list(activas)), H.checked_at >= inicio))
    anteriores = await relacionados.ultimos_dos_precios(db, WatchlistItem.id.in_(recientes))
    # Solo pudo cambiar desde ese día lo que tiene un precio de antes y uno que rige desde entonces: lo demás ni se
    # lee (en una lista recién relacionada, casi todo tiene un solo precio).
    pudieron = [i for i, (_p, _m, rige) in anteriores.items() if rige is not None and rige >= inicio]
    if not pudieron:
        return nada
    filas = (await db.execute(select(*SI_CAMBIO).where(_entre(WatchlistItem.id, pudieron)))).all()
    cambiaron = [(i, precio, moneda) for i, precio, moneda in filas
                 if listas_livianas.cambio_desde(precio, moneda, anteriores[i], inicio)]
    cuantos = Counter(sentido(precio, moneda, anteriores[i]) for i, precio, moneda in cambiaron)
    # Lo más nuevo primero: desde cuándo rige el precio de hoy (y, si es el mismo momento, el producto más nuevo).
    primeros = heapq.nlargest(MAX_CAMBIOS, (i for i, _p, _m in cambiaron), key=lambda i: (anteriores[i][2], i))
    detalle = {f.id: f for f in (await db.execute(
        select(*DE_UN_CAMBIO).where(WatchlistItem.id.in_(primeros))
    )).all()} if primeros else {}
    return {"desde": desde.isoformat(), "total": len(cambiaron), "bajaron": cuantos["bajó"],
            "subieron": cuantos["subió"],
            "cambios": [un_cambio(detalle[i], anteriores[i], activas.get(detalle[i].watchlist_id))
                        for i in primeros if i in detalle]}


async def buscar_en_tienda(texto: str) -> dict:
    from app.services import productos_ti

    try:
        cat = await productos_ti.catalogo()
    except productos_ti.ErrorDeCatalogo:
        return {"error": "No pude traer el catálogo de Tienda Inglesa ahora (el e-commerce no respondió). Probá en "
                         "unos minutos o buscalo en la pantalla."}
    try:
        hallados, no_estan = productos_ti.resultados(cat, str(texto or "")[:2000])
    except ValueError as exc:
        return {"error": str(exc)}
    return {"total": len(hallados), "productos": [producto_resumido(p) for p in hallados[:MAX_CATALOGO]],
            "skus_que_no_estan": no_estan[:20], "catalogo_del": _dia(cat.actualizado)}


async def ficha_de_cadenas(db, sku) -> dict:
    from app.services import fichas, productos_ti

    sku = productos_ti.normalizar_sku(str(sku or ""))
    if not sku.isdigit():
        return {"error": "Pasame el SKU de Tienda Inglesa (solo números)."}
    filas = (await fichas.de_skus(db, [sku])).get(sku, [])
    cat = productos_ti.catalogo_si_esta()
    p = cat.por_sku.get(sku) if cat else None
    return {"sku": sku, "producto": producto_resumido(p) if p else None,
            "cadenas": [{"cadena": fichas.TITULO_GRUPO.get(f.grupo, f.grupo), "codigo": f.codigo,
                         "nombre": _corto(f.nombre, 140), "como": fichas.COMO_SE_CONFIRMO.get(f.como, f.como),
                         "confirmada": fichas.RANGO.get(f.como, 0) >= fichas.CONFIRMADA_DESDE} for f in filas],
            **({} if filas else {"nota": "Todavía no está relacionado con ninguna cadena."})}


async def _a_la_vista(db, pantalla: str, contexto: dict, listas: list[dict]) -> str:
    if pantalla == "listas":
        return a_la_vista_en_listas(contexto, listas)
    from app.services import productos_ti

    skus = [productos_ti.normalizar_sku(str(s)) for s in contexto.get("skus") or []]
    skus = [s for s in dict.fromkeys(skus) if s.isdigit() and len(s) <= 15][:MAX_A_LA_VISTA]
    productos, sin_catalogo = [], False
    if skus:
        try:
            cat = await productos_ti.catalogo()
            productos = [producto_resumido(cat.por_sku[s]) for s in skus if s in cat.por_sku]
        except productos_ti.ErrorDeCatalogo:
            sin_catalogo = True
    return a_la_vista_en_el_catalogo(contexto.get("buscado") or "", productos, sin_catalogo)


async def _herramienta(db, nombre: str, entrada: dict, usuario, pantalla: str, permitidas: set[str]) -> str:
    if nombre not in permitidas:
        return json.dumps({"error": f"Herramienta desconocida: {nombre}"})
    if nombre == agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]:
        return await agentes.pedir_cambio(db, "valentina", usuario, entrada, PANTALLAS[pantalla].ruta)
    if nombre == "ver_lista":
        r = await ver_lista(db, usuario.id, entrada.get("lista_id"), entrada.get("buscar") or "")
    elif nombre == "cambios_de_precio":
        r = await cambios_de_precio(db, usuario.id, desde_cuando(entrada.get("desde"), hoy_en_uruguay()),
                                    _entero(entrada.get("lista_id")))
    elif nombre == "buscar_en_tienda":
        r = await buscar_en_tienda(entrada.get("texto") or "")
    elif nombre == "ficha_de_cadenas":
        r = await ficha_de_cadenas(db, entrada.get("sku"))
    elif nombre == "buscar_precios":
        from app.services.precios_ia import buscar_precios_para_chat

        return await buscar_precios_para_chat(entrada.get("termino") or "", db, usuario.id, tope=TOPE_EN_VIVO)
    else:
        return json.dumps({"error": f"Herramienta desconocida: {nombre}"})
    return json.dumps(r, ensure_ascii=False, default=str)


async def hablar(pantalla: str, mensaje: str, historial: list[dict], db, usuario, contexto: dict | None = None) -> dict:
    """{"respuesta", "usage_items"}. `usuario` es quien escribe (con sus permisos: la ruta ya miró el de la
    pantalla y el de IA). No commitea: el caller es dueño de la transacción."""
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY no configurado")
    p = PANTALLAS[pantalla]
    contexto = contexto or {}
    listas = await _listas(db, usuario.id) if puede_tener(usuario, "precios.listas") else []
    system = sistema(pantalla, await agentes.memoria(db, "precios"), usuario, listas,
                     await _a_la_vista(db, pantalla, contexto, listas))
    herramientas = herramientas_de(usuario)
    permitidas = {h["name"] for h in herramientas}
    cliente = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    mensajes = [{"role": m["role"], "content": m["content"]} for m in historial][-20:]
    mensajes.append({"role": "user", "content": mensaje})
    usos: list[dict] = []
    for _ in range(MAX_VUELTAS):
        r = await cliente.messages.create(model=settings.MODELO_IA, max_tokens=MAX_RESPUESTA_TOKENS,
                                          system=system, tools=herramientas, messages=mensajes)
        usos.append({"provider": "anthropic", "model": settings.MODELO_IA,
                     "input_tokens": r.usage.input_tokens, "output_tokens": r.usage.output_tokens})
        await log_ai_usage(db, usuario.id, p.feature, "anthropic", settings.MODELO_IA,
                           r.usage.input_tokens, r.usage.output_tokens)
        mensajes.append({"role": "assistant", "content": r.content})
        if r.stop_reason != "tool_use":
            texto = next((b.text for b in r.content if b.type == "text"), "")
            return {"respuesta": texto, "usage_items": usos}
        resultados = []
        for bloque in r.content:
            if bloque.type == "tool_use":
                resultados.append({"type": "tool_result", "tool_use_id": bloque.id,
                                   "content": await _herramienta(db, bloque.name, bloque.input, usuario, pantalla,
                                                                 permitidas)})
        mensajes.append({"role": "user", "content": resultados})
    return {"respuesta": "Se me complicó terminar de responder: probá con una pregunta más puntual.",
            "usage_items": usos}
