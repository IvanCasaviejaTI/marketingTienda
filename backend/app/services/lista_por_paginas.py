"""Una lista relacionada se mira por páginas (Ivan, 09/12/2026).

Al abrir «Piloto relacionados» (11.722 productos de Tienda y 32.740 de las
cadenas) se cayó la API entera: GET /watchlist/{id} la armaba entera en
memoria (25 MB de JSON y, con los objetos de Python, unos 125 MB de más en el
proceso, medido en una PC rápida) y Render tenía 512 MB y 0,1 de CPU para
todo (desde el 14/12/2026, 2 GB y 1 CPU). Desde acá la pantalla la pide de a páginas: lo que filtraba y ordenaba
el navegador con la lista entera (relacionesALaVista de
frontend/lib/precios/relacionados.ts) lo hace la base, y a Python llega solo
la página. Lo que usa un pedido ya no depende del tamaño de la lista.

Lo que lee la pantalla (GET /watchlist/{id}/pagina, routes/watchlist.py):

- Los productos de Tienda (relaciones) de la página, en el orden de la
  pantalla, con sus productos de las cadenas, y cuántos se ven en total
  («1–10 de 11722»).
- Para la pantalla (no para el Excel, `para=excel`): las cadenas de la
  lista con cuántos productos de Tienda tienen par en cada una (los botones
  de «Cadenas») y cuántos productos tiene en cada una (la sucursal de
  referencia), los productos sin producto de Tienda (hasta TOPE_SUELTOS) y
  lo que cuenta el encabezado.

Los filtros y el orden, los mismos de la pantalla:

- El buscador: como `listas_livianas.buscar` (código R-000123, SKU de
  Tienda, o todas las palabras en el nombre de Tienda o de alguno de sus
  productos de las cadenas, con la cadena).
- Las cadenas tildadas: los que tienen algún par en alguna de ellas.
- La coincidencia de cada producto de Tienda es la de su par más dudoso (la
  menor; los pares sin porcentaje no cuentan): baja, menos de 70 %; media,
  de 70 a 89 %; alta, 90 % o más. Uno sin porcentaje no entra en ningún
  rango y, al ordenar, va al final. A igual coincidencia, como estaban (por
  número).
- Con el link del mail de los cambios (?cambios=<día>), primero los que
  tienen algún par que cambió de precio desde ese día y se le avisó a quien
  mira (cambioAvisado de frontend/lib/precios/avisos.ts).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from sqlalchemy import and_, case, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.preferencia_de_aviso import PreferenciaDeAviso
from app.models.relacion import Relacion
from app.models.watchlist_item import WatchlistItem
from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
from app.services import avisos_de_listas
from app.services.listas_livianas import (
    TOPE_BUSQUEDA, TOPE_PALABRAS, inicio_del_dia, normalizar, numero_de_codigo, pide_codigo,
)

POR_PAGINA = 50          # productos de Tienda por pedido de la pantalla (muestra de a 10: cinco páginas)
TOPE_POR_PAGINA = 500    # «Bajar relaciones (Excel)» pide de a 500
TOPE_SUELTOS = 200       # productos sin producto de Tienda que se mandan (la pantalla los lista todos)
TOPE_CADENAS = 40        # cadenas tildadas que se miran (hay 22)
# Una lista entera (GET /watchlist/{id}, «Mi surtido» para «¿Dónde conviene
# comprar?», las de monitoreo y una pestaña abierta antes de este cambio)
# solo hasta acá: con 5.000 productos son ~20 MB de más en el proceso. Más
# grande, se mira por páginas.
TOPE_LISTA_ENTERA = 5_000

RANGOS = ("baja", "media", "alta")
ORDENES = ("como_siempre", "baja_primero", "alta_primero")


@dataclass(frozen=True)
class Vista:
    """Cómo se mira la lista: lo buscado, los rangos de coincidencia tildados
    (ninguno: todos), el orden, las cadenas tildadas (ninguna: todas) y el
    día del link de los cambios."""
    q: str = ""
    rangos: tuple[str, ...] = ()
    orden: str = "como_siempre"
    cadenas: tuple[str, ...] = ()
    cambios: date | None = None


def _separadas(texto: str | None) -> list[str]:
    return [p.strip() for p in (texto or "").split(",") if p.strip()]


def leer_vista(q: str = "", rangos: str = "", orden: str = "como_siempre", cadenas: str = "",
               cambios: date | None = None) -> Vista:
    """La vista de lo que mandó la pantalla (los rangos y las cadenas, separados
    por comas). ValueError si algo no es de los que hay."""
    los_rangos = _separadas(rangos)
    if any(r not in RANGOS for r in los_rangos):
        raise ValueError(f"Los rangos de coincidencia son {', '.join(RANGOS)}.")
    if orden not in ORDENES:
        raise ValueError(f"El orden es uno de {', '.join(ORDENES)}.")
    las_cadenas = _separadas(cadenas)
    if len(las_cadenas) > TOPE_CADENAS or any(len(c) > 50 for c in las_cadenas):
        raise ValueError("Demasiadas cadenas.")
    return Vista(
        q=(q or "")[:TOPE_BUSQUEDA],
        # En el orden de siempre (baja, media, alta) y sin repetir.
        rangos=tuple(r for r in RANGOS if r in los_rangos),
        orden=orden,
        cadenas=tuple(dict.fromkeys(las_cadenas)),
        cambios=cambios,
    )


# ── Las condiciones, en la base ──────────────────────────────────────────────

def _de_la_lista(lista_id: int, *condiciones):
    """Los productos de las cadenas de la lista que tienen producto de Tienda."""
    return select(WatchlistItem.relacion_id).where(
        WatchlistItem.watchlist_id == lista_id, WatchlistItem.relacion_id.is_not(None), *condiciones,
    )


def _busqueda(lista_id: int, q: str):
    """coincide_busqueda (listas_livianas), en la base. None: no se busca nada."""
    texto = normalizar(q)
    if not texto:
        return None
    condiciones = []
    numero = numero_de_codigo(q)
    if numero is not None:
        condiciones += [Relacion.id == numero, func.ltrim(Relacion.ti_sku, "0") == str(numero)]
    if not pide_codigo(q):
        palabras = texto.split()[:TOPE_PALABRAS]

        def en(columna):
            return and_(*[func.strpos(columna, p) > 0 for p in palabras])

        condiciones.append(en(Relacion.busqueda))
        condiciones.append(Relacion.id.in_(_de_la_lista(lista_id, en(WatchlistItem.busqueda))))
    return or_(*condiciones) if condiciones else false()


def _con_cambios(lista_id: int, user_id: int, dia: date, avisa_la_lista: bool):
    """Los productos de Tienda con algún par que cambió de precio desde ese día
    (de Uruguay) y se le avisó a la persona: cambio_desde de listas_livianas
    con el precio de antes de relacionados.ultimos_dos_precios (los dos últimos
    de la sucursal que sigue hoy), y la campanita del producto o, si no eligió
    nada para él, la de la lista. Solo se miran los productos con algún precio
    guardado desde ese día: los demás no pueden haber cambiado."""
    H, I, Pref = WatchlistPrecioHistorial, WatchlistItem, PreferenciaDeAviso
    desde = inicio_del_dia(dia)
    # Primero esos productos (por la fecha del precio, con lo que hace falta de
    # cada uno) y después solo su historial: sin MATERIALIZED, la base cruzaba
    # el historial entero con todos los productos de la lista (con 32.740
    # productos y 4.300 cambios, de ~220 a ~70 ms).
    recientes = (
        select(I.id.label("item"), I.relacion_id, I.sucursal_id, I.precio_actual, I.moneda)
        .join(H, H.watchlist_item_id == I.id)
        .where(I.watchlist_id == lista_id, I.relacion_id.is_not(None), I.precio_actual.is_not(None),
               H.checked_at >= desde)
        .distinct().cte("recientes").prefix_with("MATERIALIZED")
    )
    orden = func.row_number().over(partition_by=recientes.c.item, order_by=(H.checked_at.desc(), H.id.desc()))
    ultimos = (
        select(recientes.c.item, recientes.c.relacion_id, recientes.c.precio_actual, recientes.c.moneda.label("ahora"),
               H.precio, H.moneda, H.checked_at, orden.label("n"))
        .select_from(recientes.join(H, and_(H.watchlist_item_id == recientes.c.item,
                                            H.sucursal_id.is_not_distinct_from(recientes.c.sucursal_id))))
        .subquery("ultimos")
    )
    u = ultimos.c
    dos = (
        select(
            u.relacion_id, u.precio_actual, u.ahora,
            func.max(u.precio).filter(u.n == 2).label("precio_antes"),
            func.max(u.moneda).filter(u.n == 2).label("moneda_antes"),
            func.max(u.checked_at).filter(u.n == 1).label("rige_desde"),
        )
        .where(u.n <= 2).group_by(u.item, u.relacion_id, u.precio_actual, u.ahora).having(func.count() == 2)
        .subquery("dos")
    )
    # La campanita del producto manda; si no eligió nada, la de la lista.
    distintos = select(Pref.relacion_id).where(
        Pref.user_id == user_id, Pref.watchlist_id == lista_id, Pref.relacion_id.is_not(None),
        Pref.avisos.is_(not avisa_la_lista),
    )
    return select(dos.c.relacion_id).where(
        dos.c.rige_desde >= desde,
        or_(dos.c.precio_antes.is_distinct_from(dos.c.precio_actual), dos.c.moneda_antes.is_distinct_from(dos.c.ahora)),
        dos.c.relacion_id.not_in(distintos) if avisa_la_lista else dos.c.relacion_id.in_(distintos),
    )


def _consulta(lista_id: int, user_id: int, vista: Vista, avisa_la_lista: bool):
    """Los números de los productos de Tienda que se ven, en el orden de la
    pantalla, con cuántos son en total (en cada fila)."""
    condiciones = [Relacion.watchlist_id == lista_id]
    buscada = _busqueda(lista_id, vista.q)
    if buscada is not None:
        condiciones.append(buscada)
    if vista.cadenas:
        condiciones.append(Relacion.id.in_(_de_la_lista(lista_id, WatchlistItem.tienda.in_(vista.cadenas))))
    desde_donde = Relacion.__table__
    menor = None
    if vista.rangos or vista.orden != "como_siempre":
        # La coincidencia de cada uno: la de su par más dudoso.
        pares = (
            select(WatchlistItem.relacion_id.label("rid"), func.min(WatchlistItem.coincidencia).label("menor"))
            .where(WatchlistItem.watchlist_id == lista_id, WatchlistItem.relacion_id.is_not(None))
            .group_by(WatchlistItem.relacion_id)
            .subquery("pares")
        )
        menor = pares.c.menor
        desde_donde = desde_donde.outerjoin(pares, pares.c.rid == Relacion.id)
        if vista.rangos:
            rango = case((menor >= 90, "alta"), (menor >= 70, "media"), (menor.is_not(None), "baja"))
            condiciones.append(rango.in_(vista.rangos))
    orden = []
    if vista.cambios is not None:
        cambiadas = _con_cambios(lista_id, user_id, vista.cambios, avisa_la_lista)
        orden.append(case((Relacion.id.in_(cambiadas), 0), else_=1))
    if vista.orden == "baja_primero":
        orden.append(menor.asc().nulls_last())
    elif vista.orden == "alta_primero":
        orden.append(menor.desc().nulls_last())
    orden.append(Relacion.id)
    return (
        select(Relacion.id, func.count().over().label("total"))
        .select_from(desde_donde)
        .where(*condiciones)
        .order_by(*orden)
    )


async def avisa_la_lista(db: AsyncSession, user_id: int, lista_id: int) -> bool:
    """La campanita de la lista de quien la mira (sin elegir nada, prendida)."""
    de_la_lista, _ = await avisos_de_listas.de_la_persona(db, user_id, [lista_id])
    return avisos_de_listas.quiere(de_la_lista.get(lista_id), None)


async def ids_de_la_pagina(
    db: AsyncSession, lista_id: int, user_id: int, vista: Vista, pagina: int, por_pagina: int,
) -> tuple[list[int], int, int]:
    """(los números de los productos de Tienda de esa página, en orden; cuántos
    se ven en total; la página). Si la página ya no existe (se borraron
    productos mientras tanto), la última."""
    avisa = await avisa_la_lista(db, user_id, lista_id) if vista.cambios is not None else True
    consulta = _consulta(lista_id, user_id, vista, avisa)
    filas = (await db.execute(consulta.limit(por_pagina).offset((pagina - 1) * por_pagina))).all()
    if filas:
        return [rid for rid, _ in filas], filas[0][1], pagina
    if pagina == 1:
        return [], 0, 1
    total = (await db.execute(select(func.count()).select_from(consulta.subquery()))).scalar_one()
    ultima = max(1, math.ceil(total / por_pagina))
    if ultima >= pagina:
        return [], total, pagina
    filas = (await db.execute(consulta.limit(por_pagina).offset((ultima - 1) * por_pagina))).all()
    return [rid for rid, _ in filas], total, ultima


def paginas_de(total: int, por_pagina: int) -> int:
    """Cuántas páginas son (al menos una, aunque no se vea nada)."""
    return max(1, math.ceil(total / por_pagina))


async def relaciones_por_id(db: AsyncSession, ids: list[int]) -> list[dict]:
    """Esas relaciones como las lee la pantalla (relacion_como_json), en ese orden."""
    from app.services import relacionados
    from app.services.productos_ti import catalogo_si_esta

    if not ids:
        return []
    cat = catalogo_si_esta()
    filas = (await db.execute(
        select(*[Relacion.__table__.c[nombre] for nombre in relacionados._COLUMNAS_RELACION]).where(Relacion.id.in_(ids))
    )).tuples().all()
    por_id = {fila.id: fila for fila in map(relacionados._FilaRelacion._make, filas)}
    return [relacionados.relacion_como_json(por_id[i], cat) for i in ids if i in por_id]


async def cadenas_de_la_lista(db: AsyncSession, lista_id: int) -> list[dict]:
    """Las cadenas de la lista: cuántos productos de Tienda tienen par en cada
    una (`productos`, los botones de «Cadenas»: cadenasDeLaLista de la
    pantalla) y cuántos productos tiene en cada una (`items`, con los que no
    tienen producto de Tienda: lo que mueve cambiar su sucursal de referencia).
    Primero de a cadena y producto de Tienda: con count(distinct) la base
    ordenaba los 32.740 productos (~45 ms; así, ~25 ms)."""
    por_par = (
        select(WatchlistItem.tienda, WatchlistItem.relacion_id, func.count().label("n"))
        .where(WatchlistItem.watchlist_id == lista_id)
        .group_by(WatchlistItem.tienda, WatchlistItem.relacion_id)
        .subquery("por_par")
    )
    filas = await db.execute(
        select(por_par.c.tienda, func.count(por_par.c.relacion_id), func.sum(por_par.c.n))
        .group_by(por_par.c.tienda)
        .order_by(por_par.c.tienda)
    )
    return [{"tienda": tienda, "productos": productos, "items": int(items)} for tienda, productos, items in filas]
