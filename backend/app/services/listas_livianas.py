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
- GET /watchlist/seguidos — lo que compara la estrellita de Buscar precios.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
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


# ── La estrellita de Buscar precios ──────────────────────────────────────────

async def seguidos(db: AsyncSession, user_id: int) -> list[dict]:
    """Los productos de las listas propias y activas de la persona, con lo
    único que compara la estrellita para saber si ya lo sigue (coincide de
    frontend/components/precios/WatchlistsContext.tsx): la cadena, la
    sucursal, el código y el nombre."""
    filas = await db.execute(
        select(WatchlistItem.watchlist_id, WatchlistItem.tienda, WatchlistItem.sku, WatchlistItem.nombre,
               WatchlistItem.sucursal_id)
        .join(Watchlist, Watchlist.id == WatchlistItem.watchlist_id)
        .where(Watchlist.user_id == user_id, Watchlist.estado == "activa")
        .order_by(WatchlistItem.id)
    )
    return [
        {"watchlist_id": wid, "tienda": tienda, "sku": sku, "nombre": nombre, "sucursal_id": sucursal_id}
        for wid, tienda, sku, nombre, sucursal_id in filas
    ]
