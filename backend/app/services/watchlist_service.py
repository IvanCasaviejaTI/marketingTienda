"""Chequeo diario de precios de las listas de monitoreo — mismo patrón
estructural que auto_sync.py (loop asyncio perpetuo, lock + "último run" en
Redis, arrancado desde el lifespan de main.py). No hay APScheduler/Celery ni
un servicio de cron separado en Render: un solo proceso, un loop en background.
"""
import asyncio
import html
import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, inspect, select, update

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


async def chequear_item(item: WatchlistItem) -> ProductRecord | str | None:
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
    si no aparece en ninguna, None, como "producto no encontrado"."""
    buscar_fn = _BUSCAR_POR_CADENA.get(item.tienda)
    if not buscar_fn:
        logger.warning("watchlist: cadena desconocida '%s' para item %s", item.tienda, item.id)
        return None

    link = getattr(item, "url", None)
    if item.sku and link and item.tienda in POR_LINK:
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


async def chequear_por_lotes(items: list[WatchlistItem]) -> dict[int, ProductRecord | str | None]:
    """Lo mismo que `chequear_item`, para muchos ítems juntos: por cadena y
    con el código que ya tiene guardado cada uno, en la sucursal de cada uno
    (scraper/por_codigo.py): GDU de a 100, Ta-Ta y El Dorado de a 100 por
    sucursal, FarmaShop, Botiga, Mosca y Pigalle de a 10, Farmacity de a 50,
    Electrohogar de a 100 (por su id), Super en Casa de a 50 por local. Las
    cadenas van en paralelo; cada una, lote por lote.

    Devuelve {item.id: lo que habría devuelto chequear_item}: el ProductRecord,
    NO_CARGADO (la cadena lo tiene, pero no en la sucursal del ítem) o None
    (no está en ninguna). Los que no están en el dict van uno por uno: cadena
    sin consulta en lote, ítem sin código o sin sucursal, o un lote que falló."""
    from app.services.scraper import por_codigo
    from app.services.scraper.live_search import _DATA_DIR

    por_sitio: dict[str, list[tuple[str, str | None]]] = {}
    sitio_de: dict[int, str] = {}
    for it in items:
        sitio = por_codigo.sitio_para(it.tienda, it.sku, it.sucursal_id)
        if sitio:
            sitio_de[it.id] = sitio
            por_sitio.setdefault(sitio, []).append((it.sku, it.sucursal_id))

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
        clave = (sitio_de.get(it.id), it.sku, it.sucursal_id)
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

    if precio_anterior is None or corregir:
        # Volvió a estar cargado en su sucursal (no hay con qué compararlo) o
        # es la corrección de arriba: el precio y su historial, sin aviso.
        item.precio_actual = encontrado.precio
        item.moneda = encontrado.moneda
        db.add(WatchlistPrecioHistorial(watchlist_item_id=item.id, precio=encontrado.precio, moneda=encontrado.moneda,
                                        sucursal_id=item.sucursal_id))
        return

    if encontrado.moneda == moneda_anterior:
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

    # user_id vive en Watchlist, no en WatchlistItem — se resuelve antes de
    # pedirle la explicación a la IA para poder loguear el uso a nombre del dueño.
    wl_result = await db.execute(select(Watchlist).where(Watchlist.id == item.watchlist_id))
    wl = wl_result.scalar_one_or_none()
    if not wl:
        return

    # Notifica al dueño y a todos los usuarios con los que la lista está
    # compartida — mismo patrón de fan-out que campaign_alerts_service.py,
    # cada colaborador recibe "como si fuera suya" (mismo watchlist_item_id).
    # Menos a quien apagó los avisos de la lista o de ese producto (Ivan,
    # 08/12/2026, ver avisos_de_listas): sin aviso no hay renglón en el mail
    # del resumen. Si no le llega a nadie, ni se le pide la frase a la IA.
    shares_result = await db.execute(select(WatchlistShare.user_id).where(WatchlistShare.watchlist_id == wl.id))
    destinatarios = await avisos_de_listas.quienes_quieren(
        db, wl.id, getattr(item, "relacion_id", None), {wl.user_id, *shares_result.scalars().all()},
    )
    if not destinatarios:
        return

    # Cada precio con su moneda: si pasó de pesos a dólares, sin «subió» ni
    # «bajó» ni porcentaje (ver dona_tina_precios.explicar_cambio_precio).
    from app.services import dona_tina_precios
    try:
        mensaje = await dona_tina_precios.explicar_cambio_precio(
            item.tienda, item.nombre, precio_anterior, encontrado.precio, encontrado.moneda,
            db=db, user_id=wl.user_id, moneda_anterior=moneda_anterior,
        )
    except Exception as exc:
        logger.warning("watchlist: fallo generando explicación IA para item %s — %s", item.id, exc)
        mensaje = dona_tina_precios.aviso_sin_ia(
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
    por día, a la hora de la mañana de Uruguay (ver cuando_chequear)."""
    await asyncio.sleep(60)  # que el servidor termine de arrancar
    corrido: datetime | None = None  # el turno que ya corrió en este proceso
    while True:
        try:
            ahora = datetime.now(timezone.utc)
            turno = turno_de(ahora, _hora())
            hecho = corrido == turno or (ahora >= turno and await _ya_se_chequeo_desde(turno))
            cuando = cuando_chequear(ahora, _hora(), hecho)
            espera = (cuando - ahora).total_seconds()
            if espera > 0:
                logger.info("watchlist_check: próximo chequeo el %s (en %.1f h)",
                            cuando.astimezone(_UY).strftime("%d/%m %H:%M"), espera / 3600)
                await asyncio.sleep(espera)
                continue
            corrido = turno
            await _execute_check()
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


async def _ya_se_chequeo_desde(turno: datetime) -> bool:
    """Si el chequeo del día ya pasó por la mayoría de los productos de las
    listas activas (se apoya en la base y no en la memoria: sobrevive a un
    reinicio). Uno por uno se miran pocos («Actualizar ahora» de una
    relación): eso no cuenta como el chequeo del día."""
    async with AsyncSessionLocal() as db:
        total, mirados = (await db.execute(
            select(func.count(), func.count().filter(WatchlistItem.ultimo_chequeo >= turno))
            .select_from(WatchlistItem)
            .join(Watchlist, Watchlist.id == WatchlistItem.watchlist_id)
            .where(Watchlist.estado == "activa")
        )).one()
    return total == 0 or mirados * 2 >= total


async def _execute_check() -> None:
    redis_ok = False
    try:
        redis = get_redis()
        acquired = await redis.set(_REDIS_LOCK, "1", nx=True, ex=_REDIS_LOCK_TTL)
        if not acquired:
            logger.info("watchlist_check: otro worker ya está corriendo, saltando")
            return
        redis_ok = True
    except Exception:
        pass

    # Mientras corre, el mail de los cambios de precio espera: sale uno solo
    # con todo lo del día cuando termina (avisos_por_mail).
    from app.services import avisos_por_mail
    avisos_por_mail.chequeo_de_precios(True)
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

            # Listas finalizadas dejan de scrapear/notificar — ver el estado
            # como un pausar, no un borrar (el historial de precios sigue
            # intacto para el Excel de la sección "Finalizadas").
            result = await db.execute(
                select(WatchlistItem)
                .join(Watchlist, Watchlist.id == WatchlistItem.watchlist_id)
                .where(Watchlist.estado == "activa")
            )
            items = result.scalars().all()

            # Primero, todo lo que se puede pedir junto por código; el resto
            # (y lo de un lote que falló), uno por uno como siempre. Los dos
            # caminos terminan en la misma aplicar_chequeo.
            try:
                por_lote = await chequear_por_lotes(items)
            except Exception as exc:
                por_lote = {}
                logger.warning("watchlist_check: la consulta en lote falló, todo va uno por uno — %s", exc)

            chequeados = cambios = errores = 0
            ids = [item.id for item in items]
            for item_id, item in zip(ids, items):
                try:
                    # Un error anterior deshizo la transacción y dejó vencidos
                    # todos los ítems: leerlos sin pedirlos de nuevo cortaba el
                    # chequeo entero (MissingGreenlet) y el resto quedaba sin ver.
                    if inspect(item).expired:
                        await db.refresh(item)
                    antes = item.precio_actual
                    if item_id in por_lote:
                        await aplicar_chequeo(db, item, por_lote[item_id])
                    else:
                        await _procesar_item(db, item)
                    await db.commit()
                    chequeados += 1
                    if item.precio_actual != antes:
                        cambios += 1
                except Exception as exc:
                    errores += 1
                    await db.rollback()
                    logger.warning("watchlist_check: error procesando item %s — %s", item_id, exc)

            logger.info(
                "watchlist_check completado — chequeados=%d (por lote=%d, uno por uno=%d) cambios=%d errores=%d",
                chequeados, len(por_lote), len(items) - len(por_lote), cambios, errores,
            )

            # Productos relacionados: el precio de Tienda Inglesa del día, del
            # catálogo del feed (no se scrapea nada).
            try:
                from app.services.relacionados import poner_al_dia_ti
                relaciones = await poner_al_dia_ti(db)
                if relaciones:
                    logger.info("watchlist_check: %d relación(es) con el precio de Tienda al día", relaciones)
            except Exception as exc:
                await db.rollback()
                logger.warning("watchlist_check: no se pudo poner al día Tienda Inglesa — %s", exc)

        if redis_ok:
            try:
                await redis.set(_REDIS_LAST_RUN, datetime.now(timezone.utc).isoformat())
            except Exception:
                pass
    finally:
        avisos_por_mail.chequeo_de_precios(False)
        if redis_ok:
            try:
                await redis.delete(_REDIS_LOCK)
            except Exception:
                pass
