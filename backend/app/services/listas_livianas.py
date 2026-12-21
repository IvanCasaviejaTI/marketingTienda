"""Las listas se bajan livianas y los productos de cada una, al abrirla.

Ivan (09/12/2026): se va a cargar una lista relacionada con más de 10.000
productos de Tienda Inglesa y unos 25.000 de otras cadenas, y lo primero es
la velocidad («velocidad primero»). Hasta acá la pantalla de las listas (y
la estrellita de Buscar precios) bajaba TODAS las listas de la persona con
TODOS sus productos, sus relaciones y el precio de antes de cada uno: con esa
lista, unos 22 MB (2,3 MB comprimidos) y más de 6 segundos cada vez que se
abría la pantalla. Desde el PR #162 las listas arrancan cerradas, así que no
hace falta bajar los productos de una lista que nadie abrió.

Lo que lee la pantalla (routes/watchlist.py):

- GET /watchlist?livianas=true — cada lista sin sus productos, con lo que pide
  su encabezado (`resumen`).
- GET /watchlist/{id} — la lista con sus productos, al abrirla (una relacionada,
  por páginas: GET /watchlist/{id}/pagina, lista_por_paginas.py).
- GET /watchlist/buscar?q= — en qué listas relacionadas está lo que se busca,
  con el mismo criterio que la pantalla (`coincide_busqueda`, que es
  coincideBusqueda de frontend/lib/precios/relacionados.ts).
- GET /watchlist/cambios?desde= — cuántos productos de cada lista cambiaron
  de precio desde el día del link del mail y se avisaron (cambioAvisado de
  frontend/lib/precios/avisos.ts).
- GET /watchlist/seguidos — lo que compara la estrellita de Buscar precios,
  de a partes (`seguidos_por_partes`).
- GET /watchlist/{id}/historial — el Excel de una lista finalizada, de a
  partes (`historial_por_partes`).
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.relacion import Relacion
from app.models.watchlist import Watchlist
from app.models.watchlist_item import WatchlistItem
from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
from app.services import avisos_de_listas, relacionados

ZONA = ZoneInfo("America/Montevideo")
TOPE_PALABRAS = 12     # palabras de una búsqueda que se miran en la base (una de verdad tiene dos o tres)
TOPE_BUSQUEDA = 200    # caracteres de una búsqueda (lo que sobra no se mira)

# Los mismos de numeroDeCodigo y coincideBusqueda (frontend/lib/precios/relacionados.ts).
_CODIGO = re.compile(r"^\s*(?:r\s*-?\s*)?([0-9]{1,9})\s*$", re.IGNORECASE)
_PIDE_CODIGO = re.compile(r"^\s*r\s*-?\s*[0-9]+\s*$", re.IGNORECASE)


# ── El encabezado de cada lista ──────────────────────────────────────────────

async def resumen(db: AsyncSession, watchlist_ids: list[int]) -> dict[int, dict]:
    """Lo que el encabezado de una lista cerrada muestra o necesita sin sus
    productos: cuántos tiene («12 productos»), cuántos productos de Tienda
    (relaciones: el botón del Excel) y cuántos sin producto de Tienda (el
    botón «Relacionar con Tienda»). Dos consultas, sin leer los productos."""
    salida = {i: {"cantidad_items": 0, "cantidad_relaciones": 0, "items_sin_relacion": 0} for i in watchlist_ids}
    if not watchlist_ids:
        return salida
    filas = await db.execute(
        select(WatchlistItem.watchlist_id, func.count(), func.count().filter(WatchlistItem.relacion_id.is_(None)))
        .where(WatchlistItem.watchlist_id.in_(watchlist_ids))
        .group_by(WatchlistItem.watchlist_id)
    )
    for wid, cantidad, sueltos in filas:
        salida[wid]["cantidad_items"] = cantidad
        salida[wid]["items_sin_relacion"] = sueltos
    filas = await db.execute(
        select(Relacion.watchlist_id, func.count()).where(Relacion.watchlist_id.in_(watchlist_ids))
        .group_by(Relacion.watchlist_id)
    )
    for wid, cantidad in filas:
        salida[wid]["cantidad_relaciones"] = cantidad
    return salida


# ── El buscador de la pestaña Relacionadas ───────────────────────────────────

def normalizar(texto: str | None) -> str:
    """Sin tildes ni mayúsculas, como `normalizar` de la pantalla (NFD y sin
    las marcas U+0300-U+036F). En la base lo hace la columna `busqueda`
    (app/models/watchlist_item.sin_tildes_sql)."""
    descompuesto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in descompuesto if not "\u0300" <= c <= "\u036f").lower().strip()


def numero_de_codigo(q: str) -> int | None:
    """«R-000123», «r123», «123» o «R-123» → 123; None si no es un código."""
    m = _CODIGO.match(q or "")
    return int(m.group(1)) if m else None


def pide_codigo(q: str) -> bool:
    """Si se pidió un código («R-123»): entonces no se busca por nombre."""
    return bool(_PIDE_CODIGO.match(q or ""))


def coincide_busqueda(q: str, relacion: dict, items: list[dict]) -> bool:
    """Si la relación sale en la búsqueda: por su código (R-000123, con o sin
    ceros), por el SKU de Tienda o por el nombre de Tienda o de alguno de sus
    productos de las otras cadenas (todas las palabras). Pura: es la regla que
    `buscar` hace en la base, la misma que coincideBusqueda de la pantalla."""
    texto = normalizar(q)
    if not texto:
        return True
    numero = numero_de_codigo(q)
    if numero is not None and (numero == relacion["id"] or str(numero) == relacion["ti_sku"].lstrip("0")):
        return True
    if pide_codigo(q):
        return False
    palabras = texto.split()

    def en(t: str) -> bool:
        return all(p in normalizar(t) for p in palabras)

    return en(relacion["ti_nombre"]) or any(
        it.get("relacion_id") == relacion["id"] and en(f"{it['nombre']} {it['tienda']}") for it in items
    )


async def buscar(db: AsyncSession, watchlist_ids: list[int], q: str) -> list[dict]:
    """En qué listas (de `watchlist_ids`) está lo buscado: los productos de
    Tienda (relaciones) que salen con `coincide_busqueda` y los productos de
    otras cadenas cuyo nombre coincide. Sin bajar las listas: con 10.000
    relaciones y 25.000 productos, unos 30 ms (columnas `busqueda`, 0110)."""
    q = (q or "")[:TOPE_BUSQUEDA]
    texto = normalizar(q)
    if not texto or not watchlist_ids:
        return []
    numero = numero_de_codigo(q)
    por_codigo = []
    if numero is not None:
        por_codigo = [Relacion.id == numero, func.ltrim(Relacion.ti_sku, "0") == str(numero)]
    por_lista: dict[int, dict[str, set[int]]] = {}

    def de(wid: int) -> dict[str, set[int]]:
        return por_lista.setdefault(wid, {"relaciones": set(), "items": set()})

    # De a una fila por lista (con los números juntos): una búsqueda corta
    # («a») encuentra casi todo, y traerlo de a una fila tardaba ~300 ms.
    condiciones = list(por_codigo)
    if not pide_codigo(q):
        palabras = texto.split()[:TOPE_PALABRAS]

        def en(columna):
            return and_(*[func.strpos(columna, p) > 0 for p in palabras])

        condiciones.append(en(Relacion.busqueda))
        items = await db.execute(
            select(WatchlistItem.watchlist_id, func.array_agg(WatchlistItem.id),
                   func.array_agg(WatchlistItem.relacion_id.distinct()))
            .where(WatchlistItem.watchlist_id.in_(watchlist_ids), WatchlistItem.relacion_id.is_not(None),
                   en(WatchlistItem.busqueda))
            .group_by(WatchlistItem.watchlist_id)
        )
        for wid, item_ids, relacion_ids in items:
            de(wid)["items"].update(item_ids)
            de(wid)["relaciones"].update(relacion_ids)
    if condiciones:
        relaciones = await db.execute(
            select(Relacion.watchlist_id, func.array_agg(Relacion.id))
            .where(Relacion.watchlist_id.in_(watchlist_ids), or_(*condiciones))
            .group_by(Relacion.watchlist_id)
        )
        for wid, relacion_ids in relaciones:
            de(wid)["relaciones"].update(relacion_ids)
    return [
        {"id": wid, "relaciones": sorted(v["relaciones"]), "items": sorted(v["items"])}
        for wid, v in sorted(por_lista.items())
    ]


# ── Lo que cambió desde el día del link del mail ─────────────────────────────

def inicio_del_dia(dia: date) -> datetime:
    """Las 0 de ese día en Uruguay: el día del link es el de Montevideo."""
    return datetime.combine(dia, time.min, tzinfo=ZONA)


def cambio_desde(precio_actual: float | None, moneda: str | None, anterior: tuple | None, desde: datetime) -> bool:
    """Si el precio cambió desde ese momento: lo mismo que cambioDesde de
    frontend/lib/precios/cambios.ts. `anterior`: (precio y moneda de antes,
    desde cuándo rige el de ahora), de relacionados.ultimos_dos_precios."""
    if anterior is None or precio_actual is None:
        return False
    precio_antes, moneda_antes, rige_desde = anterior
    if rige_desde is None:
        return False
    if precio_antes == precio_actual and moneda_antes == moneda:
        return False
    return rige_desde >= desde


async def cambios_desde(db: AsyncSession, listas: list[Watchlist], user_id: int, dia: date) -> dict[int, int]:
    """Cuántos productos de cada lista activa cambiaron de precio desde ese
    día y se le avisaron a la persona (su campanita de la lista o del producto:
    avisos_de_listas.quiere), para el link del mail del resumen
    (/precios/listas?cambios=<día>). Solo se miran los productos con algún
    precio guardado desde ese día: los demás no pueden haber cambiado."""
    activas = [l.id for l in listas if l.estado == "activa"]
    if not activas:
        return {}
    desde = inicio_del_dia(dia)
    recientes = (
        select(WatchlistPrecioHistorial.watchlist_item_id)
        .join(WatchlistItem, WatchlistItem.id == WatchlistPrecioHistorial.watchlist_item_id)
        .where(WatchlistItem.watchlist_id.in_(activas), WatchlistPrecioHistorial.checked_at >= desde)
    )
    anteriores = await relacionados.ultimos_dos_precios(db, WatchlistItem.id.in_(recientes))
    if not anteriores:
        return {}
    items = await db.execute(
        select(WatchlistItem.id, WatchlistItem.watchlist_id, WatchlistItem.relacion_id, WatchlistItem.precio_actual,
               WatchlistItem.moneda).where(WatchlistItem.id.in_(recientes))
    )
    de_la_lista, de_cada_producto = await avisos_de_listas.de_la_persona(db, user_id, activas)
    cuenta: dict[int, int] = {}
    for item_id, wid, relacion_id, precio, moneda in items:
        if not cambio_desde(precio, moneda, anteriores.get(item_id), desde):
            continue
        del_producto = (de_cada_producto.get(wid) or {}).get(relacion_id) if relacion_id is not None else None
        if avisos_de_listas.quiere(de_la_lista.get(wid), del_producto):
            cuenta[wid] = cuenta.get(wid, 0) + 1
    return cuenta


# ── Lo que se baja entero, de a partes ───────────────────────────────────────
#
# La estrellita y el Excel de una lista finalizada bajan todo lo de la lista
# (09/12/2026, con una relacionada de 32.740 productos: la estrellita subía el
# servidor 26 MB por pedido y el Excel, 72 MB y 4,3 s; Render daba 512 MB y 0,1
# de CPU; desde el 14/12/2026, 2 GB y 1 CPU). Se leen de la base de a POR_PARTE filas y cada parte se manda apenas
# está (routes/watchlist._json_por_partes): el servidor nunca las tiene todas
# juntas. Y cada parte la arma la base, ya en JSON (row_to_json), como un solo
# texto «{...},{...}»: en Python, convertir cada fila en un objeto era lo que
# más tardaba (~250 ms la estrellita, en una PC de la oficina). Lo que llega a
# la pantalla es lo mismo, en el mismo orden: las mismas claves, en el mismo
# orden y sin espacios, como el json.dumps de antes.

POR_PARTE = 5_000

# row_to_json de una fila con solo las columnas que se mandan, con su nombre.
_SEGUIDOS = text("""
    SELECT string_agg(row_to_json((SELECT r FROM (SELECT t.watchlist_id, t.tienda, t.sku, t.nombre,
                                                         t.sucursal_id) r))::text, ',' ORDER BY t.id),
           max(t.id), count(*)
    FROM (SELECT i.id, i.watchlist_id, i.tienda, i.sku, i.nombre, i.sucursal_id
          FROM watchlist_items i JOIN watchlists w ON w.id = i.watchlist_id
          WHERE w.user_id = :user_id AND w.estado = 'activa' AND i.id > :ultimo
          ORDER BY i.id LIMIT :por_parte) t
""")

# La fecha como la escribía Python (datetime.isoformat, en UTC): sin los
# microsegundos cuando son cero, y siempre con «+00:00», sea cual sea la zona
# de la conexión. El precio sale como número («489» y no «489.0»: para la
# pantalla, el mismo).
_FECHA = """CASE WHEN h.checked_at IS NULL THEN NULL ELSE
    to_char(h.checked_at AT TIME ZONE 'UTC',
            CASE WHEN extract(microseconds FROM h.checked_at AT TIME ZONE 'UTC')::bigint % 1000000 = 0
                 THEN 'YYYY-MM-DD"T"HH24:MI:SS' ELSE 'YYYY-MM-DD"T"HH24:MI:SS.US' END) || '+00:00' END"""
_TRAMO_DEL_HISTORIAL = """
    SELECT string_agg(row_to_json((SELECT r FROM (SELECT i.nombre AS producto, i.tienda, h.precio, h.moneda,
                                                         {fecha} AS checked_at) r))::text, ','
                      ORDER BY i.nombre, h.checked_at, h.id)
    FROM watchlist_precio_historial h JOIN watchlist_items i ON i.id = h.watchlist_item_id
    WHERE {condiciones}
"""


async def seguidos_por_partes(db: AsyncSession, user_id: int, por_parte: int | None = None):
    """La estrellita de Buscar precios: los productos de las listas propias y
    activas de la persona, con lo único que compara para saber si ya lo sigue
    (listasQueLoSiguen de frontend/lib/precios/livianas.ts): la cadena, la
    sucursal, el código y el nombre. En el orden en que se agregaron, de a
    `por_parte` (desde el último número de producto de la parte anterior).
    Cada parte, el pedazo de adentro de la lista JSON."""
    por_parte = por_parte or POR_PARTE
    ultimo = 0
    while True:
        parte, maximo, cuantos = (await db.execute(
            _SEGUIDOS, {"user_id": user_id, "ultimo": ultimo, "por_parte": por_parte})).one()
        if cuantos:
            yield parte
        if cuantos < por_parte:
            return
        ultimo = maximo


async def historial_por_partes(db: AsyncSession, watchlist_id: int, por_parte: int | None = None):
    """«Descargar Excel» de una lista finalizada: todos los precios que se
    guardaron de sus productos, ordenados por el nombre del producto y la
    fecha (como siempre). Para partir sin cambiar ese orden, cada parte son
    nombres enteros: primero se buscan los nombres donde se corta (el de la
    fila POR_PARTE, el de la 2 × POR_PARTE...) y después se pide cada tramo
    de nombres. Así los productos que se llaman igual en dos cadenas siguen
    intercalados por fecha, como antes. Cada parte, el pedazo de adentro de
    la lista JSON."""
    por_parte = por_parte or POR_PARTE
    numeradas = (
        select(WatchlistItem.nombre, func.row_number().over(order_by=WatchlistItem.nombre).label("n"))
        .select_from(WatchlistPrecioHistorial)
        .join(WatchlistItem, WatchlistItem.id == WatchlistPrecioHistorial.watchlist_item_id)
        .where(WatchlistItem.watchlist_id == watchlist_id)
        .subquery()
    )
    cortes: list[str] = []
    for (nombre,) in await db.execute(
        select(numeradas.c.nombre).where(numeradas.c.n % por_parte == 0).order_by(numeradas.c.n)
    ):
        if not cortes or nombre != cortes[-1]:
            cortes.append(nombre)
    limites = [None, *cortes, None]
    for desde, hasta in zip(limites, limites[1:]):
        condiciones, valores = ["i.watchlist_id = :watchlist_id"], {"watchlist_id": watchlist_id}
        if desde is not None:
            condiciones.append("i.nombre > :desde")
            valores["desde"] = desde
        if hasta is not None:
            condiciones.append("i.nombre <= :hasta")
            valores["hasta"] = hasta
        consulta = text(_TRAMO_DEL_HISTORIAL.format(fecha=_FECHA, condiciones=" AND ".join(condiciones)))
        parte = (await db.execute(consulta, valores)).scalar()
        if parte:
            yield parte
