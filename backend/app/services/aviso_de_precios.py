"""El aviso único de los cambios de precio (Ivan, 28/12/2026).

«Si hay 900 productos que cambiaron de precio, la campanita lo que hace es
mostrarme una notificación por cada uno (…) Tenés que armar una notificación
única que yo al cliquear me lleva a una lista de productos formada por esa
notificación.»

El chequeo diario sigue guardando una fila por producto y por persona en
`notificaciones` (de ahí sale el mail del resumen, avisos_por_mail.py): esas
filas son la lista. Lo que cambia es cómo se leen:

- **Sin leer:** todas las filas de precio sin leer de la persona son UN aviso.
  En el número de la campanita cuenta 1. Al abrirlo se marcan leídas todas
  (la lista se vacía) y lo que cambie después arma uno nuevo.
- **Leídos:** un aviso por día (de Uruguay), para volver a mirarlo.
- **Su lista** (`productos`): cada producto una sola vez, con el precio que se
  avisó y el de antes. El aviso la identifica con el primer y el último número
  de sus filas (`de` y `hasta`), así el link sigue mostrando lo mismo después
  de leerlo.

Se junta al leer y no al guardar: así también quedan en uno solo los miles que
ya estaban guardados y los que repita otro servidor, sin tocar la base. Y todo
lo cuenta la base: antes el contador bajaba enteras todas las filas sin leer,
cada minuto (casi 15 millones de filas entre el 15/11 y el 28/12/2026, lo que
más salía de Supabase).
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notificacion import Notificacion
from app.services.avisos_por_mail import TIPOS_PRECIOS, dia_uy

TIPO = "precios_cambiaron"
POR_PAGINA = 100

_TIPOS = sorted(TIPOS_PRECIOS)
# Solo productos que siguen en una lista que la persona ve: el que se sacó de
# la lista (la fila queda sin producto) o el de una lista que le dejaron de
# compartir no se cuenta ni se muestra.
_LA_VE = """(w.user_id = :user_id OR EXISTS (
        SELECT 1 FROM watchlist_shares s WHERE s.watchlist_id = w.id AND s.user_id = :user_id))"""

_HAY_SIN_LEER = text(f"""
    SELECT EXISTS (
        SELECT 1 FROM notificaciones n
        JOIN watchlist_items i ON i.id = n.watchlist_item_id
        JOIN watchlists w ON w.id = i.watchlist_id
        WHERE n.user_id = :user_id AND n.leida IS FALSE AND n.tipo = ANY(:tipos) AND {_LA_VE})
""")

# Cada producto una vez por aviso, con lo último que le pasó.
_AVISOS = text(f"""
    SELECT leida, sum(filas)::int AS filas, count(*) AS productos,
           count(*) FILTER (WHERE tipo = 'precio_sube') AS suben,
           count(*) FILTER (WHERE tipo = 'precio_baja') AS bajan,
           min(de) AS de, max(hasta) AS hasta, min(desde) AS desde, max(ultimo) AS ultimo
    FROM (
        SELECT n.leida, CASE WHEN n.leida THEN (n.created_at AT TIME ZONE 'America/Montevideo')::date END AS dia,
               n.watchlist_item_id, count(*) AS filas, (array_agg(n.tipo ORDER BY n.id DESC))[1] AS tipo,
               min(n.id) AS de, max(n.id) AS hasta, min(n.created_at) AS desde, max(n.created_at) AS ultimo
        FROM notificaciones n
        JOIN watchlist_items i ON i.id = n.watchlist_item_id
        JOIN watchlists w ON w.id = i.watchlist_id
        WHERE n.user_id = :user_id AND n.tipo = ANY(:tipos) AND {_LA_VE}
        GROUP BY 1, 2, 3
    ) x
    GROUP BY leida, dia
    ORDER BY max(ultimo) DESC
""")

_DEL_AVISO = f"""
    SELECT DISTINCT ON (n.watchlist_item_id) n.watchlist_item_id AS item_id, n.tipo, n.created_at,
           i.nombre, i.tienda, i.sucursal_nombre, i.url, i.precio_actual, i.moneda, w.nombre AS lista
    FROM notificaciones n
    JOIN watchlist_items i ON i.id = n.watchlist_item_id
    JOIN watchlists w ON w.id = i.watchlist_id
    WHERE n.user_id = :user_id AND n.tipo = ANY(:tipos) AND n.id BETWEEN :de AND :hasta AND {_LA_VE}
    ORDER BY n.watchlist_item_id, n.id DESC
"""
_CUENTA = text(f"""
    SELECT count(*) AS total, count(*) FILTER (WHERE tipo = 'precio_sube') AS suben,
           count(*) FILTER (WHERE tipo = 'precio_baja') AS bajan,
           (SELECT min(created_at) FROM notificaciones WHERE user_id = :user_id AND tipo = ANY(:tipos)
              AND id BETWEEN :de AND :hasta) AS desde, max(created_at) AS ultimo
    FROM ({_DEL_AVISO}) x
""")
# El precio avisado es el del historial del mismo momento (el chequeo guarda
# los dos en la misma transacción) y el de antes, el último distinto en esa
# sucursal: si otro servidor guardó el mismo cambio dos veces, no lo tapa.
_PAGINA = text(f"""
    WITH pagina AS (
        SELECT * FROM ({_DEL_AVISO}) x ORDER BY nombre, tienda, item_id LIMIT :limite OFFSET :salteo
    )
    SELECT p.*, nuevo.precio AS precio_nuevo, nuevo.moneda AS moneda_nueva,
           antes.precio AS precio_antes, antes.moneda AS moneda_antes
    FROM pagina p
    LEFT JOIN LATERAL (
        SELECT h.precio, h.moneda, h.sucursal_id FROM watchlist_precio_historial h
        WHERE h.watchlist_item_id = p.item_id AND h.checked_at = p.created_at ORDER BY h.id DESC LIMIT 1
    ) nuevo ON true
    LEFT JOIN LATERAL (
        SELECT h.precio, h.moneda FROM watchlist_precio_historial h
        WHERE h.watchlist_item_id = p.item_id AND h.checked_at < p.created_at
          AND h.sucursal_id IS NOT DISTINCT FROM nuevo.sucursal_id
          AND (h.precio, h.moneda) IS DISTINCT FROM (nuevo.precio, nuevo.moneda)
        ORDER BY h.checked_at DESC, h.id DESC LIMIT 1
    ) antes ON true
    ORDER BY p.nombre, p.tienda, p.item_id
""")


def _miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def mensaje(productos: int, suben: int, bajan: int, desde: datetime, ultimo: datetime) -> str:
    """«420 productos de tus listas cambiaron de precio: 232 subieron y 188
    bajaron.» Si junta más de un día, dice desde cuándo. Pura."""
    otros = productos - suben - bajan
    quienes = "1 producto de tus listas" if productos == 1 else f"{_miles(productos)} productos de tus listas"
    dia, hoy = dia_uy(desde), dia_uy(ultimo)
    cuando = "" if dia == hoy else f" desde el {dia[8:10]}/{dia[5:7]}"
    if productos in (suben, bajan, otros):  # a todos les pasó lo mismo
        una, muchas, de_que = (("subió", "subieron", "precio") if suben else ("bajó", "bajaron", "precio") if bajan
                               else ("cambió", "cambiaron", "moneda"))
        return f"{quienes} {una if productos == 1 else muchas} de {de_que}{cuando}."
    partes = [f"{_miles(n)} {una if n == 1 else muchas}" for n, una, muchas in (
        (suben, "subió", "subieron"), (bajan, "bajó", "bajaron"),
        (otros, "cambió de moneda", "cambiaron de moneda")) if n]
    return f"{quienes} cambiaron de precio{cuando}: {', '.join(partes[:-1])} y {partes[-1]}."


async def hay_sin_leer(db: AsyncSession, user_id: int) -> bool:
    """Si hay un aviso de precios sin leer (en el número cuenta 1). La base
    contesta sí o no: no baja ninguna fila."""
    return bool((await db.execute(_HAY_SIN_LEER, {"user_id": user_id, "tipos": _TIPOS})).scalar())


async def avisos(db: AsyncSession, user_id: int) -> list[dict]:
    """Los avisos de precios de la persona, como los lee la campanita: uno
    con todo lo sin leer y, de lo leído, uno por día. El `id` es el de su
    última fila: marcarlo leído marca todo hasta ahí (`marcar_leido`)."""
    filas = (await db.execute(_AVISOS, {"user_id": user_id, "tipos": _TIPOS})).all()
    return [
        {
            "id": f.hasta,
            "tipo": TIPO,
            "mensaje": mensaje(f.productos, f.suben, f.bajan, f.desde, f.ultimo),
            "leida": f.leida,
            "watchlist_item_id": None,
            "origen_tipo": TIPO,
            "origen_ref": f"{f.de}-{f.hasta}",
            "created_at": f.ultimo.isoformat(),
        }
        for f in filas
    ]


async def marcar_leido(db: AsyncSession, user_id: int, hasta: int) -> None:
    """Marca leídas todas las filas de precio hasta la del aviso. Lo que llegó
    después de que la persona lo vio queda sin leer."""
    await db.execute(
        update(Notificacion)
        .where(Notificacion.user_id == user_id, Notificacion.leida.is_(False),
               Notificacion.tipo.in_(_TIPOS), Notificacion.id <= hasta)
        .values(leida=True)
    )


def _dia(momento: datetime | None) -> date | None:
    return date.fromisoformat(dia_uy(momento)) if momento else None


async def productos(db: AsyncSession, user_id: int, de: int, hasta: int, pagina: int) -> dict:
    """La lista de un aviso, de a POR_PAGINA: cada producto que cambió, de
    cuánto a cuánto y, si después volvió a cambiar, cuánto sale hoy."""
    valores = {"user_id": user_id, "tipos": _TIPOS, "de": de, "hasta": hasta}
    cuenta = (await db.execute(_CUENTA, valores)).one()
    paginas = max(1, -(-cuenta.total // POR_PAGINA))
    pagina = min(pagina, paginas)
    filas = (await db.execute(
        _PAGINA, {**valores, "limite": POR_PAGINA, "salteo": (pagina - 1) * POR_PAGINA})).all() if cuenta.total else []

    def como_json(f) -> dict:
        precio, moneda = (f.precio_nuevo, f.moneda_nueva) if f.precio_nuevo is not None else (f.precio_actual, f.moneda)
        return {
            "id": f.item_id,
            "nombre": f.nombre,
            "tienda": f.tienda,
            "sucursal_nombre": f.sucursal_nombre,
            "url": f.url,
            "lista": f.lista,
            "precio": precio,
            "moneda": moneda,
            "antes": {"precio": f.precio_antes, "moneda": f.moneda_antes} if f.precio_antes is not None else None,
            "cambio_el": f.created_at.astimezone(timezone.utc).isoformat(),
            # Volvió a cambiar después de este aviso: null si no, o si ya no está cargado en su sucursal.
            "precio_hoy": f.precio_actual if (f.precio_actual, f.moneda) != (precio, moneda) else None,
            "moneda_hoy": f.moneda,
        }

    desde, ultimo = _dia(cuenta.desde), _dia(cuenta.ultimo)
    return {
        "total": cuenta.total,
        "suben": cuenta.suben,
        "bajan": cuenta.bajan,
        "otros": cuenta.total - cuenta.suben - cuenta.bajan,
        "desde": desde.isoformat() if desde else None,
        "ultimo": ultimo.isoformat() if ultimo else None,
        "pagina": pagina,
        "paginas": paginas,
        "por_pagina": POR_PAGINA,
        "productos": [como_json(f) for f in filas],
    }
