"""Chequeo diario de precios de las listas de monitoreo — mismo patrón
estructural que auto_sync.py (loop asyncio perpetuo, lock + "último run" en
Redis, arrancado desde el lifespan de main.py). No hay APScheduler/Celery ni
un servicio de cron separado en Render: un solo proceso, un loop en background.
"""
import asyncio
import html
import logging
import math
from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import case, delete, func, inspect, literal, or_, select, update

from app.core import aparte
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.redis_client import get_redis
from app.models.watchlist import Watchlist
from app.models.watchlist_item import WatchlistItem
from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
from app.models.watchlist_share import WatchlistShare
from app.models.notificacion import Notificacion
from app.services import avisos_de_listas
from app.services.scraper.live_search import (
    buscar_tata, buscar_eldorado, buscar_gdu,
    buscar_farmashop, buscar_botiga, buscar_pigalle,
    buscar_electrohogar, buscar_covercompany,
    buscar_dimm, buscar_stienda, buscar_fama,
    buscar_zonatecno, buscar_amv, buscar_estacionhogar,
    buscar_farmacity, buscar_sanroque, buscar_elclon, buscar_mosca, buscar_divino,
    buscar_loi, leer_link, POR_LINK,
)
from app.services.scraper.live_search import SODIMAC, SUPERENCASA, buscar_sodimac, buscar_superencasa
from app.services.scraper.live_search import DESDE_LA_OFICINA
from app.services.scraper.adapters import ProductRecord

logger = logging.getLogger(__name__)

# Mismo dispatch por cadena que ya arma buscar_todas en live_search.py — acá se
# usa para re-invocar SOLO el adapter de la cadena de un item puntual, en vez
# de correr todas las cadenas por cada producto seguido. LOi, desde el
# 09/12/2026: el control de precios de esa noche encontró sus ítems con
# «cadena desconocida» (nunca se ponían al día).
_BUSCAR_POR_CADENA = {
    "Ta-Ta": buscar_tata,
    "ElDorado": buscar_eldorado,
    "Disco": buscar_gdu, "Devoto": buscar_gdu, "Geant": buscar_gdu,
    "FarmaShop": buscar_farmashop,
    "Botiga": buscar_botiga,
    "Pigalle": buscar_pigalle,
    "Electrohogar": buscar_electrohogar,
    "CoverCompany": buscar_covercompany,
    "DIMM": buscar_dimm,
    "Stienda": buscar_stienda,
    "Fama": buscar_fama,
    "Zona Tecno": buscar_zonatecno,
    "AMV": buscar_amv,
    "Estación Hogar": buscar_estacionhogar,
    "Farmacity": buscar_farmacity,
    "SanRoque": buscar_sanroque,
    "ElClon": buscar_elclon,
    "Mosca": buscar_mosca,
    "Divino": buscar_divino,
    "LOi": buscar_loi,
    # 09/12/2026. Las dos se leen primero por el link del producto (POR_LINK), y Super en Casa
    # va además en lote, local por local (por_codigo.py).
    SUPERENCASA: buscar_superencasa,
    SODIMAC: buscar_sodimac,
}

_REDIS_LAST_RUN = "watchlist_check:last_run"
_REDIS_LOCK = "watchlist_check:lock"
_REDIS_LOCK_TTL = 1_800  # 30 min — evita locks pegados si el proceso muere
# El chequeo va por tandas (14/12/2026): con los ~39.000 productos de las listas
# cargados juntos, más el scrapeo de las campañas de las 7:30, el servidor se
# quedaba sin memoria y se reiniciaba (13 y 14/12). Cada tanda trae una parte de
# cada cadena (así las cadenas siguen consultándose a la vez) y se suelta al
# terminar. Un lote de las consultas por código es de 100 como mucho: una cadena
# con pocos ítems va entera en la primera tanda.
# Cada tanda corre en un proceso aparte que, al terminar, le devuelve al sistema
# toda la memoria que usó (app/core/aparte.py; Ivan, 14/12/2026: «se usa la
# memoria, se hace la tarea, se termina la tarea, se libera la memoria»): la API
# solo reparte las tandas y espera. De a 2.000, unas 20 por día: cada proceso
# tarda unos segundos en arrancar.
TANDA = 2_000
_MINIMO_POR_TANDA = 100
EN_PROCESO_APARTE = True   # las pruebas con base lo apagan: corren la tanda acá mismo
TRABAJO = "app.jobs.chequeo_de_precios"
_TOPE_TANDA_S = 30 * 60
_GDU = ("Disco", "Devoto", "Geant")
# Las cadenas que muestran en dólares pasando sus pesos con la cotización de su
# sitio (scraper/cotizaciones.py; GDU con la suya, gdu_rest.tasas_gdu): sin esa
# cotización, lo que venden en dólares llega en pesos. El nombre del ítem y el
# de la cotización.
_COTIZACION_DEL_SITIO = {"Ta-Ta": "Ta-Ta", "El Dorado": "ElDorado", "ElDorado": "ElDorado",
                         "CoverCompany": "CoverCompany"}
# Un cambio de moneda que vale lo mismo (Ivan, 15/12/2026): de U$S 3 a $ 121
# con el dólar a 40,4 no es un cambio de precio. Hasta 3 % de diferencia en
# pesos es el mismo precio (el redondeo de cada sitio): se guarda sin aviso.
TOLERANCIA_MONEDA = 0.03
# Los avisos de precio de la campanita se borran a los 30 días (Ivan,
# 15/12/2026): eran 54.000 renglones, casi todos sin leer. El historial de
# precios de cada producto no se toca.
DIAS_DE_LOS_AVISOS = 30
# Entre tanda y tanda, si está corriendo el scrapeo de las campañas o el de los
# precios de los lunes, el chequeo espera (las dos cosas juntas no entran en la
# memoria del servidor); el mail del resumen espera con él.
_PAUSA_SI_HAY_OTRA = 30
_UY = ZoneInfo("America/Montevideo")


# Lo que devuelve chequear_item cuando el producto sigue en la cadena (aparece
# en otras sucursales) pero no en la que sigue el ítem (Ivan, 03/12/2026: falta
# de stock, no lo venden ahí o no llegó). No es un error ni se borra: el ítem
# queda sin precio y la pantalla dice «No está cargado en esta sucursal».
NO_CARGADO = "no_cargado_en_la_sucursal"
# Lo que devuelve chequear_item cuando la cadena no contestó (09/12/2026): no
# es «no aparece», no dice nada del producto. Para la lista es lo mismo (se
# deja el último precio); el control de precios de los lunes
# (scripts/verificar_precios.py) los cuenta aparte.
SIN_RESPUESTA = "la_cadena_no_contesto"


def _nombre_comparable(nombre: str | None) -> str:
    """El nombre para comparar: sin entidades de HTML («&#8211;», como lo guarda
    el scrapeo de WooCommerce), sin espacios de más y en minúsculas."""
    return " ".join(html.unescape(nombre or "").split()).lower()


def _el_del_mismo_nombre(registros: list[ProductRecord], nombre: str | None) -> ProductRecord | None:
    """El registro que se llama igual (_nombre_comparable), si es uno solo:
    dos productos con el mismo nombre (El Clon tiene dos «Canasto de plastico
    Haixing») no dicen cuál es."""
    clave = _nombre_comparable(nombre)
    mismos = [r for r in registros if clave and _nombre_comparable(r.nombre) == clave]
    return mismos[0] if mismos and len({r.sku for r in mismos}) == 1 else None


def _el_del_link(registros: list[ProductRecord], item: WatchlistItem) -> ProductRecord | None:
    """De lo que muestra el link del ítem (live_search.leer_link), el suyo: el
    de su código; si no está, el del mismo nombre; y si no, como el link es el
    del producto, cualquiera de los suyos siempre que todos tengan el mismo
    precio (las variantes de un producto de CoverCompany: un ítem guardado con
    el número del producto entero, el de la búsqueda de antes del 09/12/2026)."""
    for r in registros:
        if r.sku == item.sku:
            return r
    mismo = _el_del_mismo_nombre(registros, item.nombre)
    if mismo is not None:
        return mismo
    if registros and len({(r.precio, r.moneda) for r in registros}) == 1:
        return registros[0]
    return None


async def chequear_item(item: WatchlistItem, sin_link: bool = False) -> ProductRecord | str | None:
    """Re-busca el producto de un item guardado invocando el adapter de su
    propia cadena con el término de búsqueda original. Match por sku si el
    item lo tiene; si no (los ítems de DIMM, Stienda, Zona Tecno y AMV
    guardados antes del 07/12/2026: su backend, Fenicio, no se leía con código
    — ver _buscar_dimm_stienda en live_search.py), por nombre exacto
    (case-insensitive). None si ya no aparece (descontinuado o renombrado);
    SIN_RESPUESTA si la cadena no contestó.

    En las cadenas que se leen por el link del producto (las de Fenicio y
    CoverCompany: live_search.POR_LINK), primero el link: es la página que ve
    la gente, y el autocompletar de Fenicio trae 3 productos como mucho (los
    que no entraban ahí no aparecían nunca). Si el link no lo trae, la
    búsqueda, como en las demás.

    Si el código guardado ya no está (Ivan, 09/12/2026: el de Pigalle y el de
    CoverCompany eran otros números que los del scrapeo de los lunes, y esos
    ítems quedaban «no aparece» para siempre), el que se llama igual en la
    misma sucursal, si es uno solo: aplicar_chequeo le pone su código al ítem.

    Ta-Ta/ElDorado/GDU devuelven una fila por (producto × sucursal) — el mismo
    sku puede aparecer ~15-17 veces con precios distintos. Si el item tiene
    sucursal_id guardado (chains multi-sucursal), se filtra primero por esa
    sucursal exacta antes de matchear por sku/nombre — de lo contrario el
    chequeo terminaría comparando sucursales distintas entre corridas y
    generando falsos "cambios de precio". Nunca se cae a otra sucursal: si
    el producto aparece en otras pero no en la seguida, devuelve NO_CARGADO;
    si no aparece en ninguna, None, como "producto no encontrado".

    Los de las cadenas que no dejan entrar al servidor (live_search.DESDE_LA_OFICINA)
    no llegan acá: el chequeo diario no los elige (_activos) y «Actualizar ahora»
    de una relación los saltea. La búsqueda queda para el día que dejen entrar.

    `sin_link`: el link del ítem ya se leyó (o la base viva sabe que no anda:
    chequear_con_la_base) y no se vuelve a pedir; directo a la búsqueda."""
    buscar_fn = _BUSCAR_POR_CADENA.get(item.tienda)
    if not buscar_fn:
        logger.warning("watchlist: cadena desconocida '%s' para item %s", item.tienda, item.id)
        return None

    link = getattr(item, "url", None)
    if item.sku and link and item.tienda in POR_LINK and not sin_link:
        try:
            del_link = await asyncio.to_thread(leer_link, item.tienda, link)
        except Exception as exc:
            logger.warning("watchlist: no se pudo leer el link del item %s (%s), va por la búsqueda — %s",
                           item.id, item.tienda, exc)
            del_link = None
        encontrado = _el_del_link(del_link, item) if del_link else None
        if encontrado is not None:
            return encontrado

    try:
        resultados = await asyncio.to_thread(buscar_fn, item.termino_busqueda)
    except Exception as exc:
        logger.warning("watchlist: error re-buscando item %s (%s) — %s", item.id, item.tienda, exc)
        return SIN_RESPUESTA

    candidatos = resultados
    if item.sucursal_id:
        candidatos = [r for r in resultados if r.sucursal_id == item.sucursal_id]

    if item.sku:
        for r in candidatos:
            if r.sku == item.sku:
                return r
        if item.sucursal_id and any(r.sku == item.sku for r in resultados):
            return NO_CARGADO
        return _el_del_mismo_nombre(candidatos, item.nombre)

    nombre_lower = item.nombre.strip().lower()
    for r in candidatos:
        if (r.nombre or "").strip().lower() == nombre_lower:
            return r
    return None


async def chequear_por_lotes(items: list[WatchlistItem],
                             codigos: dict[int, str] | None = None) -> dict[int, ProductRecord | str | None]:
    """Lo mismo que `chequear_item`, para muchos ítems juntos: por cadena y
    con el código que ya tiene guardado cada uno, en la sucursal de cada uno
    (scraper/por_codigo.py): GDU de a 100, Ta-Ta y El Dorado de a 100 por
    sucursal, FarmaShop, Botiga, Mosca y Pigalle de a 10, Farmacity de a 50,
    Electrohogar de a 100 (por su id), Super en Casa de a 50 por local. Las
    cadenas van en paralelo; cada una, lote por lote.

    `codigos`: {item.id: código} para los ítems sin código que la base viva
    conoce (listas_con_la_base, pista CODIGO): van en lote con ese.

    Devuelve {item.id: lo que habría devuelto chequear_item}: el ProductRecord,
    NO_CARGADO (la cadena lo tiene, pero no en la sucursal del ítem) o None
    (no está en ninguna). Los que no están en el dict van uno por uno: cadena
    sin consulta en lote, ítem sin código o sin sucursal, o un lote que falló."""
    from app.services.scraper import por_codigo
    from app.services.scraper.live_search import _DATA_DIR

    por_sitio: dict[str, list[tuple[str, str | None]]] = {}
    sitio_de: dict[int, str] = {}
    codigo_de: dict[int, str | None] = {}
    for it in items:
        codigo_de[it.id] = it.sku or (codigos or {}).get(it.id)
        sitio = por_codigo.sitio_para(it.tienda, codigo_de[it.id], it.sucursal_id)
        if sitio:
            sitio_de[it.id] = sitio
            por_sitio.setdefault(sitio, []).append((codigo_de[it.id], it.sucursal_id))

    respuestas = await asyncio.gather(
        *(asyncio.to_thread(por_codigo.consultar, sitio, pares, _DATA_DIR) for sitio, pares in por_sitio.items()),
        return_exceptions=True,
    )
    juntas: dict[tuple, ProductRecord | str | None] = {}
    for sitio, respuesta in zip(por_sitio, respuestas):
        if isinstance(respuesta, BaseException):
            logger.warning("watchlist: la consulta en lote de %s falló entera, va uno por uno — %s", sitio, respuesta)
            continue
        juntas.update({(sitio, *par): rec for par, rec in respuesta.items()})

    salida: dict[int, ProductRecord | str | None] = {}
    for it in items:
        clave = (sitio_de.get(it.id), codigo_de[it.id], it.sucursal_id)
        if clave not in juntas:
            continue
        rec = juntas[clave]
        if rec == por_codigo.EN_OTRA_SUCURSAL:
            salida[it.id] = NO_CARGADO
        elif isinstance(rec, ProductRecord):
            # Ta-Ta y El Dorado no mandan nombre ni link en el lote: los del ítem.
            salida[it.id] = replace(rec, nombre=rec.nombre or it.nombre, url=rec.url or it.url)
        else:
            salida[it.id] = None
    return salida


async def leer_con_la_base(items: list[WatchlistItem], pistas: dict, cortesia=None) -> dict[int, object]:
    """Va directo a los productos que la base viva conoce (las pistas LINK y
    PAGINA de listas_con_la_base.pistas_de), sin buscarlos: las cadenas a la
    vez (de a listas_con_la_base.A_LA_VEZ) y cada una de a un pedido, con la
    cortesía (`cortesia`: una por chequeo). Devuelve {item.id: el
    ProductRecord, listas_con_la_base.MUERTO (el link ya no lleva al
    producto) o listas_con_la_base.FALLO (el sitio no contestó)}; los que no
    se leyeron así no están. Nunca tira."""
    from app.services import listas_con_la_base as lcb

    por_cadena: dict[str, list] = defaultdict(list)
    for it in items:
        pista = pistas.get(it.id)
        if pista is not None and pista.como in (lcb.LINK, lcb.PAGINA):
            por_cadena[it.tienda].append((it, pista))
    if not por_cadena:
        return {}
    cortesia = cortesia or lcb.Cortesia()
    a_la_vez = asyncio.Semaphore(lcb.A_LA_VEZ)
    salida: dict[int, object] = {}

    async def una_cadena(tienda: str, pares: list) -> None:
        async with a_la_vez:
            for it, pista in pares:
                if not cortesia.puede(tienda):
                    return   # no contesta: los que quedan, como siempre
                try:
                    async with cortesia.turno(tienda):
                        valor = await asyncio.to_thread(lcb.leer_directo, it, pista)
                    cortesia.anduvo(tienda)
                except Exception as exc:  # noqa: BLE001
                    cortesia.fallo(tienda)
                    logger.info("watchlist: el producto de la base del item %s (%s) no contestó — %s",
                                it.id, tienda, type(exc).__name__)
                    valor = lcb.FALLO
                if valor is not None:
                    salida[it.id] = valor

    await asyncio.gather(*(una_cadena(t, ps) for t, ps in por_cadena.items()), return_exceptions=True)
    return salida


async def chequear_con_la_base(item: WatchlistItem, pista=None, leido=None,
                               lectura=None) -> ProductRecord | str | None:
    """`chequear_item` con lo que sabe la base viva: `pista`, la de
    listas_con_la_base.pistas_de, y `leido`, lo que trajo ir directo a su
    producto (leer_con_la_base). Si lo trajo, eso, sin buscar. Si el link ya
    no lleva al producto (queda en `lectura` para marcarlo en la base), el
    sitio no contestó o no se leyó, como siempre: el link del ítem (si es
    otro) y la búsqueda. Sin pista, exactamente chequear_item."""
    from app.services import listas_con_la_base as lcb

    if pista is None or pista.como == lcb.CODIGO:
        return await chequear_item(item)
    if isinstance(leido, ProductRecord):
        if lectura is not None:
            lectura.directos += 1
        return leido
    sin_link = pista.como == lcb.MUERTO_EN_LA_BASE
    if leido == lcb.MUERTO and lectura is not None:
        lectura.muerto(pista.id_base, pista.link)
    if leido in (lcb.MUERTO, lcb.FALLO):
        # Ese link ya se pidió: si es el del ítem, no se vuelve a pedir.
        sin_link = lcb.mismo_link(getattr(item, "url", None), pista.link)
    return await (chequear_item(item, sin_link=True) if sin_link else chequear_item(item))


def _tasa_del_sitio(tienda: str) -> float | None:
    """La cotización con la que `tienda` pasa a dólares sus precios en pesos
    (la del día o la última que se calculó), o None: si no la tiene o si la
    cadena no pasa a dólares con una cotización. Bloqueante: la primera vez
    puede leer el sitio."""
    from app.services.scraper import cotizaciones

    try:
        if tienda in _GDU:
            from app.services.scraper import gdu_rest
            from app.services.scraper.live_search import _DATA_DIR

            tasas = gdu_rest.tasas_gdu(_DATA_DIR)
            valor = tasas and (tasas.por_cadena.get(tienda) or tasas.por_cadena.get("*"))
        elif tienda in _COTIZACION_DEL_SITIO:
            valor = cotizaciones.tasa(_COTIZACION_DEL_SITIO[tienda])
        else:
            return None
    except Exception as exc:  # noqa: BLE001
        logger.warning("watchlist: no se pudo ver la cotización de %s — %s", tienda, exc)
        return None
    return float(valor) if cotizaciones.es_valida(valor) else None


def vale_lo_mismo(precio_a: float, moneda_a: str | None, precio_b: float, moneda_b: str | None,
                  tasa: float | None) -> bool:
    """Si dos precios en monedas distintas son el mismo precio con la
    cotización del sitio (hasta TOLERANCIA_MONEDA de diferencia en pesos).
    Sin cotización, no se sabe: False. Pura."""
    if not tasa or not precio_a or not precio_b:
        return False

    def en_pesos(precio: float, moneda: str | None) -> float:
        return precio * tasa if moneda == "USD" else precio

    a, b = en_pesos(precio_a, moneda_a), en_pesos(precio_b, moneda_b)
    return abs(a - b) <= TOLERANCIA_MONEDA * max(a, b)


async def _procesar_item(db, item: WatchlistItem) -> None:
    encontrado = await chequear_item(item)
    await aplicar_chequeo(db, item, encontrado)


async def aplicar_chequeo(db, item: WatchlistItem, encontrado: ProductRecord | str | None) -> None:
    """Lo que encontró `chequear_item`: el precio nuevo, su historial y, si
    cambió, el aviso a la campanita de quien lo quiere (avisos_de_listas: el
    precio se guarda igual aunque nadie lo quiera). Separado de la búsqueda para que
    «Actualizar ahora» de una relación (routes/relacionados.py) busque todo
    junto y guarde de a uno."""
    item.ultimo_chequeo = datetime.now(timezone.utc)

    if encontrado == NO_CARGADO:
        # Sigue en la cadena, pero no en su sucursal: sin precio y sin aviso.
        item.precio_actual = None
        item.precio_lista = None
        return
    if encontrado is None or isinstance(encontrado, str) or encontrado.precio is None:
        # No se encontró más, o la cadena no contestó (SIN_RESPUESTA): no se
        # notifica, se deja el último precio conocido.
        return

    codigo = getattr(item, "sku", None)
    if encontrado.sku and encontrado.sku != codigo:
        # El código que tenía ya no estaba (o no tenía): lo encontró el link o
        # el mismo nombre (chequear_item). Desde ahora, el de la cadena.
        logger.info("watchlist: item %s (%s) pasa del código %r al %r", getattr(item, "id", None), item.tienda,
                    codigo, encontrado.sku)
        item.sku = str(encontrado.sku)[:120]

    # El precio sin oferta, para ver si está de oferta (productos relacionados).
    item.precio_lista = (
        encontrado.precio_lista if encontrado.precio_lista and encontrado.precio_lista > encontrado.precio else None
    )

    precio_anterior = item.precio_actual
    moneda_anterior = item.moneda
    # Los precios en dólares que se guardaron antes de pasarlos con la
    # cotización de cada sitio (migración 0104): el primer cambio es nuestro,
    # no de la cadena. En GDU ya estaban en dólares (con la del BROU); en Ta-Ta,
    # El Dorado y CoverCompany estaban en pesos: ahí solo el cambio de moneda.
    corregir = bool(getattr(item, "corregir_sin_aviso", False)) and (
        item.tienda in ("Disco", "Devoto", "Geant") or encontrado.moneda != moneda_anterior)
    item.corregir_sin_aviso = False

    if encontrado.precio == precio_anterior and encontrado.moneda == moneda_anterior:
        return  # sin cambios

    from app.services import precios_ia

    cambio_de_moneda = precios_ia.cambio_de_moneda(moneda_anterior, encontrado.moneda)
    tasa = None
    if cambio_de_moneda and (item.tienda in _GDU or item.tienda in _COTIZACION_DEL_SITIO):
        tasa = await asyncio.to_thread(_tasa_del_sitio, item.tienda)
        if tasa is None and (moneda_anterior == "USD" or not corregir):
            # Sin la cotización del sitio (no contestó, y después de un
            # reinicio no queda la guardada) no se sabe si es el mismo precio
            # en la otra moneda. El 12 y el 13/12/2026 eso dio 26.650 avisos
            # falsos (~1.700 productos de GDU de U$S 3 a $ 121 y de vuelta) y
            # Ivan no quiere que se repitan: se deja el último precio, sin
            # aviso, en las dos direcciones; la próxima vuelta con la
            # cotización decide. (La corrección de la migración 0104, de pesos
            # a dólares, sigue: ese precio en pesos era nuestro.)
            logger.info("watchlist: item %s (%s) cambió de moneda sin la cotización del sitio: queda como estaba",
                        getattr(item, "id", None), item.tienda)
            return
        if precio_anterior is not None and vale_lo_mismo(precio_anterior, moneda_anterior, encontrado.precio,
                                                         encontrado.moneda, tasa):
            # La ida y vuelta de pesos a dólares que es el mismo precio: se
            # guarda (precio, moneda e historial) sin aviso.
            corregir = True

    if precio_anterior is None or corregir:
        # Volvió a estar cargado en su sucursal (no hay con qué compararlo) o
        # es la corrección de arriba: el precio y su historial, sin aviso.
        item.precio_actual = encontrado.precio
        item.moneda = encontrado.moneda
        db.add(WatchlistPrecioHistorial(watchlist_item_id=item.id, precio=encontrado.precio, moneda=encontrado.moneda,
                                        sucursal_id=item.sucursal_id))
        return

    if not cambio_de_moneda:
        tipo = "precio_sube" if encontrado.precio > precio_anterior else "precio_baja"
    else:
        tipo = "precio_cambio"  # cambió la moneda — no comparable numéricamente

    db.add(WatchlistPrecioHistorial(
        watchlist_item_id=item.id,
        precio=encontrado.precio,
        moneda=encontrado.moneda,
        sucursal_id=item.sucursal_id,
    ))

    item.precio_actual = encontrado.precio
    item.moneda = encontrado.moneda

    # user_id vive en Watchlist, no en WatchlistItem.
    wl_result = await db.execute(select(Watchlist).where(Watchlist.id == item.watchlist_id))
    wl = wl_result.scalar_one_or_none()
    if not wl:
        return

    # Notifica al dueño y a todos los usuarios con los que la lista está
    # compartida — mismo patrón de fan-out que campaign_alerts_service.py,
    # cada colaborador recibe "como si fuera suya" (mismo watchlist_item_id).
    # Menos a quien apagó los avisos de la lista o de ese producto (Ivan,
    # 08/12/2026, ver avisos_de_listas): sin aviso no hay renglón en el mail
    # del resumen.
    shares_result = await db.execute(select(WatchlistShare.user_id).where(WatchlistShare.watchlist_id == wl.id))
    destinatarios = await avisos_de_listas.quienes_quieren(
        db, wl.id, getattr(item, "relacion_id", None), {wl.user_id, *shares_result.scalars().all()},
    )
    if not destinatarios:
        return

    # Una frase fija, sin IA (Ivan, 15/12/2026: eran ~US$ 15 por mes en
    # frases con IA). Cada precio con su moneda: si pasó de pesos a
    # dólares, sin «subió» ni «bajó» ni porcentaje.
    mensaje = precios_ia.aviso_sin_ia(
        item.nombre, item.tienda, precio_anterior, moneda_anterior, encontrado.precio, encontrado.moneda,
    )

    for user_id in sorted(destinatarios):
        db.add(Notificacion(
            user_id=user_id,
            tipo=tipo,
            mensaje=mensaje,
            watchlist_item_id=item.id,
        ))


async def run_watchlist_check_loop() -> None:
    """Loop perpetuo. Arranca con FastAPI y corre en background: un chequeo
    por día, a la hora de la mañana de Uruguay (ver cuando_chequear).

    Si el servidor se reinició en el medio del chequeo, sigue con los que no
    se miraron (no vuelve a empezar). Hasta saber si hay uno pendiente, el
    resumen de precios por mail espera (main.py lo frena al arrancar): así un
    reinicio no parte el mail del día en dos (14/12/2026)."""
    from app.services import avisos_por_mail

    await asyncio.sleep(60)  # que el servidor termine de arrancar
    corrido: datetime | None = None  # el turno que ya corrió en este proceso
    while True:
        try:
            ahora = datetime.now(timezone.utc)
            turno = turno_de(ahora, _hora())
            hecho = corrido == turno or (ahora >= turno and await _pendientes_desde(turno) == 0)
            cuando = cuando_chequear(ahora, _hora(), hecho)
            espera = (cuando - ahora).total_seconds()
            if espera > 0:
                avisos_por_mail.chequeo_de_precios(False)
                logger.info("watchlist_check: próximo chequeo el %s (en %.1f h)",
                            cuando.astimezone(_UY).strftime("%d/%m %H:%M"), espera / 3600)
                await asyncio.sleep(espera)
                continue
            if await _execute_check(desde=turno):
                corrido = turno
            else:
                await asyncio.sleep(300)  # otro lo tiene (el candado de Redis): se vuelve a mirar
        except Exception as exc:
            logger.error("watchlist_check: error inesperado en el loop: %s", exc, exc_info=True)
            await asyncio.sleep(300)


def _hora() -> int:
    hora = settings.WATCHLIST_CHECK_HORA
    return hora if 0 <= hora <= 23 else 7


def turno_de(ahora: datetime, hora: int) -> datetime:
    """El turno del chequeo del día de `ahora` (en Uruguay): ese día a `hora`."""
    return ahora.astimezone(_UY).replace(hour=hora, minute=0, second=0, microsecond=0)


def cuando_chequear(ahora: datetime, hora: int, hecho_hoy: bool) -> datetime:
    """Cuándo toca el próximo chequeo. Pura.

    Uno por día, a `hora` de Uruguay (Ivan, 07/12/2026: los avisos le
    llegaban a las 6 de la tarde porque antes corría cada 24 h contadas desde
    el último, y la hora se iba corriendo). Si el de hoy no corrió (el
    servidor estaba caído o se reinició a esa hora), corre apenas se pueda."""
    turno = turno_de(ahora, hora)
    if ahora < turno:
        return turno
    if not hecho_hoy:
        return ahora
    return turno + timedelta(days=1)


def _activos():
    """Los productos que mira el chequeo: los de las listas activas, menos los de las cadenas que
    no dejan entrar al servidor (live_search.DESDE_LA_OFICINA: Super en Casa y, desde el
    29/12/2026, Electrohogar). Esos quedan en la lista con su último precio y la pantalla avisa
    que el chequeo no los mira (Ivan, 29/12/2026); antes se pedían igual cada día y todos daban
    «error re-buscando item … bloqueo»."""
    return (select(WatchlistItem.id).join(Watchlist, Watchlist.id == WatchlistItem.watchlist_id)
            .where(Watchlist.estado == "activa", WatchlistItem.tienda.not_in(list(DESDE_LA_OFICINA))))


def _sin_mirar_desde(consulta, desde: datetime | None):
    if desde is None:
        return consulta
    return consulta.where(or_(WatchlistItem.ultimo_chequeo.is_(None), WatchlistItem.ultimo_chequeo < desde))


async def _pendientes_desde(turno: datetime) -> int:
    """Cuántos productos de las listas activas no se miraron desde el turno de
    hoy (se apoya en la base y no en la memoria: sobrevive a un reinicio)."""
    async with AsyncSessionLocal() as db:
        sub = _sin_mirar_desde(_activos(), turno).subquery()
        return (await db.execute(select(func.count()).select_from(sub))).scalar() or 0


def repartir_en_tandas(filas: list[tuple], tanda: int = TANDA,
                       minimo: int = _MINIMO_POR_TANDA) -> list[list[int]]:
    """Las tandas del chequeo, con los ids de `filas` ((id, grupo), ya en orden:
    el grupo es la cadena y, en Ta-Ta y El Dorado, la sucursal). Cada tanda lleva
    un pedazo de cada grupo, así las cadenas se consultan a la vez como antes;
    un grupo chico (menos que `minimo` por tanda) va entero, sin partir sus
    lotes. Pura."""
    if not filas:
        return []
    grupos: dict[object, list[int]] = defaultdict(list)
    for item_id, grupo in filas:
        grupos[grupo].append(item_id)
    cuantas = max(1, math.ceil(len(filas) / tanda))
    tandas: list[list[int]] = [[] for _ in range(cuantas)]
    for ids in grupos.values():
        paso = max(minimo, math.ceil(len(ids) / cuantas))
        for n, i in enumerate(range(0, len(ids), paso)):
            tandas[n].extend(ids[i:i + paso])
    return [t for t in tandas if t]


async def chequear_tanda(ids: list[int], desde: datetime | None = None, pistas: dict | None = None) -> dict:
    """Una tanda del chequeo diario: busca cada producto y guarda lo que
    encontró, con su propia sesión. Corre en un proceso aparte
    (app/jobs/chequeo_de_precios.py) o, en las pruebas, acá mismo. Con `desde`,
    solo los que no se miraron desde entonces (si la tanda se cortó y se
    repite, no se vuelve a buscar lo que ya estaba).

    `pistas`: lo que la base viva sabe de los productos de la tanda
    ({item.id: listas_con_la_base.Pista}; {} si no sabe nada): con eso va
    directo a cada producto en vez de buscarlo, y devuelve además lo que leyó
    para la base (listas_con_la_base.Lectura.a_dict: la API lo guarda). None
    (BASE_VIVA=0): como antes, sin la base."""
    from app.services import listas_con_la_base as lcb

    con_la_base = pistas is not None
    pistas = pistas or {}
    lectura = lcb.Lectura()
    chequeados = cambios = errores = 0
    async with AsyncSessionLocal() as db:
        consulta = _sin_mirar_desde(select(WatchlistItem).where(WatchlistItem.id.in_(ids)), desde)
        por_id = {it.id: it for it in (await db.execute(consulta)).scalars().all()}
        items = [por_id[i] for i in ids if i in por_id]

        # Primero, todo lo que se puede pedir junto por código (con el de la
        # base, si el ítem no tiene) y, a la vez, lo que la base sabe dónde
        # está (directo a su link o su página); el resto (y lo de un lote que
        # falló), uno por uno como siempre. Todos los caminos terminan en la
        # misma aplicar_chequeo.
        codigos = {i: p.codigo for i, p in pistas.items() if p.como == lcb.CODIGO}

        async def en_lote() -> dict:
            try:
                return await (chequear_por_lotes(items, codigos) if codigos else chequear_por_lotes(items))
            except Exception as exc:
                logger.warning("watchlist_check: la consulta en lote falló, todo va uno por uno — %s", exc)
                return {}

        if pistas:
            por_lote, leidos = await asyncio.gather(en_lote(), leer_con_la_base(items, pistas))
        else:
            por_lote, leidos = await en_lote(), {}

        for item_id, item in zip([item.id for item in items], items):
            try:
                # Un error anterior deshizo la transacción y dejó vencidos
                # todos los ítems: leerlos sin pedirlos de nuevo cortaba el
                # chequeo entero (MissingGreenlet) y el resto quedaba sin ver.
                if inspect(item).expired:
                    await db.refresh(item)
                antes = item.precio_actual
                de_a_lote = item_id in por_lote
                if de_a_lote:
                    encontrado = por_lote[item_id]
                else:
                    encontrado = await chequear_con_la_base(item, pistas.get(item_id), leidos.get(item_id), lectura)
                if con_la_base:
                    # Antes de aplicar_chequeo, que le pone al ítem el código nuevo.
                    codigo_antes = item.sku or codigos.get(item_id)
                    if encontrado is None and de_a_lote:
                        lectura.no_esta(item, codigo_antes)   # la cadena ya no tiene ese código
                    elif de_a_lote and item_id in codigos:
                        lectura.directos += 1
                await aplicar_chequeo(db, item, encontrado)
                await db.commit()
                if con_la_base:
                    lectura.leido(item, encontrado, en_la_cadena=not de_a_lote)
                chequeados += 1
                if item.precio_actual != antes:
                    cambios += 1
            except Exception as exc:
                errores += 1
                await db.rollback()
                logger.warning("watchlist_check: error procesando item %s — %s", item_id, exc)
    salida = {"chequeados": chequeados, "cambios": cambios, "errores": errores, "de_a_lote": len(por_lote)}
    return {**salida, **lectura.a_dict()} if con_la_base else salida


async def poner_al_dia_tienda() -> int:
    """El precio de Tienda Inglesa de los productos relacionados (relacionados.poner_al_dia_ti)."""
    from app.services.relacionados import poner_al_dia_ti

    async with AsyncSessionLocal() as db:
        try:
            return await poner_al_dia_ti(db)
        except Exception as exc:
            await db.rollback()
            logger.warning("watchlist_check: no se pudo poner al día Tienda Inglesa — %s", exc)
            return 0


async def _pistas_de_la_tanda(tanda: list[int]) -> dict | None:
    """Lo que la base viva sabe de los productos de la tanda (listas_con_la_base.pistas_de), con lo que hace falta
    de cada ítem (una consulta liviana: la API solo tiene los ids). None con BASE_VIVA=0: la tanda va sin la base,
    como antes. Nunca frena el chequeo: si algo falla, {} (sin pistas, pero lo leído igual va a la base)."""
    from app.models.relacion import Relacion
    from app.services import base_viva, listas_con_la_base as lcb

    if not base_viva.encendida():
        return None
    try:
        async with AsyncSessionLocal() as db:
            filas = (await db.execute(
                select(WatchlistItem.id, WatchlistItem.tienda, WatchlistItem.sku, WatchlistItem.url,
                       WatchlistItem.nombre, WatchlistItem.sucursal_id, Relacion.ti_sku)
                .outerjoin(Relacion, Relacion.id == WatchlistItem.relacion_id)
                .where(WatchlistItem.id.in_(tanda))
            )).all()
        return await lcb.pistas_de([
            {"id": f[0], "tienda": f[1], "sku": f[2], "url": f[3], "nombre": f[4], "sucursal_id": f[5],
             "ti_sku": f[6]} for f in filas
        ])
    except Exception as exc:  # noqa: BLE001
        logger.warning("watchlist_check: sin las pistas de la base viva para esta tanda — %s", type(exc).__name__)
        return {}


async def _una_tanda(tanda: list[int], desde: datetime | None, n: int, total: int,
                     pistas: dict | None = None) -> dict | None:
    """La tanda en un proceso aparte (si se corta o falla, una vez más, con lo
    que le faltó). None si no se pudo hacer. `pistas`, las de la base viva
    (_pistas_de_la_tanda): van en la entrada, y lo que la tanda leyó para la
    base vuelve en su resultado."""
    if not EN_PROCESO_APARTE:
        return await chequear_tanda(tanda, desde, pistas)
    from app.services import listas_con_la_base as lcb

    inicio = datetime.now(timezone.utc)
    entrada = {"tanda": tanda, "desde": desde.isoformat() if desde else None}
    if pistas is not None:
        entrada["base"] = {"pistas": lcb.pistas_a_json(pistas)}
    for intento in (1, 2):
        nombre = f"el chequeo de precios (tanda {n} de {total}{', otra vez' if intento == 2 else ''})"
        hecho = await aparte.correr(nombre, TRABAJO, entrada, tope_s=_TOPE_TANDA_S)
        if hecho["ok"]:
            return hecho["resultado"]
        # La segunda vez, solo lo que no se miró: lo que ya guardó no se vuelve a buscar.
        entrada = {**entrada, "desde": entrada["desde"] or inicio.isoformat()}
    return None


async def _poner_al_dia_tienda() -> int:
    if not EN_PROCESO_APARTE:
        return await poner_al_dia_tienda()
    hecho = await aparte.correr("el precio de Tienda Inglesa de los relacionados", TRABAJO,
                                {"tienda_inglesa": True}, tope_s=_TOPE_TANDA_S)
    return int((hecho["resultado"] or {}).get("relaciones") or 0)


async def _hay_otra_corrida_pesada() -> str | None:
    """El scrapeo de las campañas o el de los precios de los lunes, si está
    corriendo en este proceso."""
    try:
        from app.services import campanas_competencia, precios_semana
    except Exception:  # noqa: BLE001
        return None
    if campanas_competencia.corriendo():
        return "las campañas de la competencia"
    if precios_semana.corriendo():
        return "los precios de la semana"
    return None


async def _en_la_oficina(trabajando: bool, chequeados: int = 0, cambios: int = 0) -> None:
    """El chequeo de las listas (con sus gemelos y el filtro) es de Valentina desde el 15/12/2026
    (lo heredó con Precios): mientras corre, en la oficina del Escuadrón se la ve trabajando; al
    terminar, deja en su escritorio cuántos miró. Nunca frena ni rompe el chequeo."""
    try:
        from app.services import escuadron  # noqa: PLC0415

        if trabajando:
            await escuadron.contar_desde_el_servidor(
                "valentina", "trabajando", "Revisando los precios y los gemelos de las listas de monitoreo", 180)
        else:
            cuanto = f": {chequeados} productos, {cambios} con cambio de precio" if chequeados else ""
            await escuadron.contar_desde_el_servidor(
                "valentina", "descansando", "", 1,
                entrega=f"Revisé los precios de las listas de monitoreo{cuanto}", enlace="/precios/listas")
    except Exception as exc:  # noqa: BLE001
        logger.info("watchlist_check: no se pudo contar en la oficina (%s)", type(exc).__name__)


async def _execute_check(desde: datetime | None = None) -> bool:
    """El chequeo de las listas activas; con `desde`, solo lo que no se miró
    desde entonces (el turno de hoy: si el servidor se reinició en el medio,
    sigue donde quedó). False si no corrió (otro tiene el candado)."""
    redis_ok = False
    try:
        redis = get_redis()
        acquired = await redis.set(_REDIS_LOCK, "1", nx=True, ex=_REDIS_LOCK_TTL)
        if not acquired:
            logger.info("watchlist_check: otro worker ya está corriendo, saltando")
            return False
        redis_ok = True
    except Exception:
        pass

    # Mientras corre, el mail de los cambios de precio espera: sale uno solo
    # con todo lo del día cuando termina (avisos_por_mail).
    from app.services import avisos_por_mail
    avisos_por_mail.chequeo_de_precios(True)
    await _en_la_oficina(True)
    termino = False
    try:
        async with AsyncSessionLocal() as db:
            hoy = datetime.now(timezone.utc).date()
            finalizadas = await db.execute(
                update(Watchlist)
                .where(Watchlist.estado == "activa", Watchlist.fecha_fin.is_not(None), Watchlist.fecha_fin < hoy)
                .values(estado="finalizada")
            )
            await db.commit()
            if finalizadas.rowcount:
                logger.info("watchlist_check: %d lista(s) pasaron a finalizada por vencimiento", finalizadas.rowcount)

            # Los avisos de precio de la campanita, a los 30 días se borran
            # (el historial de precios queda).
            viejos = await db.execute(
                delete(Notificacion)
                .where(Notificacion.tipo.in_(avisos_por_mail.TIPOS_PRECIOS),
                       Notificacion.created_at < datetime.now(timezone.utc) - timedelta(days=DIAS_DE_LOS_AVISOS))
            )
            await db.commit()
            if viejos.rowcount:
                logger.info("watchlist_check: %d aviso(s) de precio de más de %d días borrados",
                            viejos.rowcount, DIAS_DE_LOS_AVISOS)

            # Listas finalizadas dejan de scrapear/notificar — ver el estado
            # como un pausar, no un borrar (el historial de precios sigue
            # intacto para el Excel de la sección "Finalizadas").
            # Solo los ids, en el orden de las consultas por código: GDU por
            # producto (Disco, Devoto y Géant del mismo producto, juntos), Ta-Ta
            # y El Dorado por sucursal.
            grupo = case((WatchlistItem.tienda.in_(_GDU), literal("GDU")), else_=WatchlistItem.tienda)
            sucursal = case((WatchlistItem.tienda.in_(_GDU), literal("")),
                            else_=func.coalesce(WatchlistItem.sucursal_id, ""))
            filas = (await db.execute(
                _sin_mirar_desde(_activos().add_columns(grupo, sucursal), desde)
                .order_by(grupo, sucursal, WatchlistItem.sku, WatchlistItem.id)
            )).all()
            await db.commit()
        # La API se queda solo con los ids de cada tanda (y sin una conexión
        # tomada la hora que dura el chequeo).
        tandas = repartir_en_tandas([(f[0], (f[1], f[2])) for f in filas], TANDA, _MINIMO_POR_TANDA)
        total = len(filas)
        del filas
        logger.info("watchlist_check: %d producto(s) en %d tanda(s)%s", total, len(tandas),
                    " (sigue donde quedó)" if desde is not None and total else "")
        totales = {"chequeados": 0, "cambios": 0, "errores": 0, "de_a_lote": 0, "por_la_base": 0}
        a_la_base = {"a_la_base": 0, "muertos": 0}
        sin_hacer = 0
        from app.services import listas_con_la_base as lcb
        for n, tanda in enumerate(tandas, start=1):
            while (otra := await _hay_otra_corrida_pesada()):
                logger.info("watchlist_check: espera a que termine %s (tanda %d de %d)", otra, n, len(tandas))
                await asyncio.sleep(_PAUSA_SI_HAY_OTRA)
            # La base viva vive en la memoria de la API (la tanda va aparte, sin ella): las pistas van con la
            # tanda y lo que leyó se guarda acá.
            pistas = await _pistas_de_la_tanda(tanda)
            async with aparte.turno(f"el chequeo de precios (tanda {n} de {len(tandas)})"):
                hecho = await _una_tanda(tanda, desde, n, len(tandas), pistas)
            if hecho is None:
                sin_hacer += len(tanda)
                continue
            for clave in totales:
                totales[clave] += int(hecho.get(clave) or 0)
            if pistas is not None:
                guardado = await lcb.alimentar(hecho)
                for clave in a_la_base:
                    a_la_base[clave] += guardado[clave]
        chequeados, cambios, errores, de_a_lote = (totales[k] for k in ("chequeados", "cambios", "errores", "de_a_lote"))
        if sin_hacer:
            logger.warning("watchlist_check: %d producto(s) quedaron sin mirar (su tanda no se pudo hacer): "
                           "van en el próximo chequeo", sin_hacer)

        logger.info(
            "watchlist_check completado — chequeados=%d (por lote=%d, uno por uno=%d, directo con la base viva=%d) "
            "cambios=%d errores=%d; a la base viva: %d producto(s) al día, %d link(s) muerto(s)",
            chequeados, de_a_lote, total - de_a_lote, totales["por_la_base"], cambios, errores,
            a_la_base["a_la_base"], a_la_base["muertos"],
        )

        # Productos relacionados: el precio de Tienda Inglesa del día, del
        # catálogo del feed (no se scrapea nada). También aparte: el catálogo
        # entero (~40 MB del feed) no se queda en la memoria de la API.
        async with aparte.turno("el precio de Tienda Inglesa de los relacionados"):
            relaciones = await _poner_al_dia_tienda()
        if relaciones:
            logger.info("watchlist_check: %d relación(es) con el precio de Tienda al día", relaciones)

        if redis_ok:
            try:
                await redis.set(_REDIS_LAST_RUN, datetime.now(timezone.utc).isoformat())
            except Exception:
                pass
        termino = True
        await _en_la_oficina(False, chequeados, cambios)
        return True
    finally:
        avisos_por_mail.chequeo_de_precios(False)
        if not termino:
            # Se cortó en el medio: que no quede «trabajando» las tres horas.
            await _en_la_oficina(False)
        if redis_ok:
            try:
                await redis.delete(_REDIS_LOCK)
            except Exception:
                pass
