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

Las filas de más de 14 días se van al Drive del Escuadrón (app/services/historia.py,
31/12/2026): la campanita muestra lo de la base. La lista de un aviso más viejo (un
link guardado, una pestaña abierta) la arma `productos` con el Drive y, si el
Drive no contesta, con lo que quedó en la base y el aviso «lo anterior no está
disponible ahora».
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from types import SimpleNamespace

from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notificacion import Notificacion
from app.services import almacen, historia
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
_PRECIOS = """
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
"""
_PAGINA = text(f"""
    WITH pagina AS (
        SELECT * FROM ({_DEL_AVISO}) x ORDER BY nombre, tienda, item_id LIMIT :limite OFFSET :salteo
    )
    SELECT p.*, nuevo.precio AS precio_nuevo, nuevo.moneda AS moneda_nueva,
           antes.precio AS precio_antes, antes.moneda AS moneda_antes
    FROM pagina p
    {_PRECIOS}
    ORDER BY p.nombre, p.tienda, p.item_id
""")

# Lo mismo con el Drive (`_con_el_drive`): las filas del aviso que quedan en la
# base, los productos que la persona ve y los precios de una página.
_EN_LA_BASE = text("""
    SELECT n.id, n.watchlist_item_id, n.tipo, n.created_at FROM notificaciones n
    WHERE n.user_id = :user_id AND n.tipo = ANY(:tipos) AND n.id BETWEEN :de AND :hasta
""")
_PRIMERA_EN_LA_BASE = text("""
    SELECT min(id) FROM notificaciones WHERE user_id = :user_id AND tipo = ANY(:tipos)
""")
_QUE_VE = text(f"""
    SELECT i.id AS item_id, i.nombre, i.tienda, i.sucursal_nombre, i.url, i.precio_actual, i.moneda, w.nombre AS lista
    FROM watchlist_items i JOIN watchlists w ON w.id = i.watchlist_id
    WHERE i.id = ANY(CAST(:items AS integer[])) AND {_LA_VE}
""")
_PRECIOS_DE = text(f"""
    SELECT p.item_id, nuevo.precio AS precio_nuevo, nuevo.moneda AS moneda_nueva,
           antes.precio AS precio_antes, antes.moneda AS moneda_antes
    FROM unnest(CAST(:items AS integer[]), CAST(:cuandos AS timestamptz[])) AS p(item_id, created_at)
    {_PRECIOS}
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


def _como_json(f) -> dict:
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


def _respuesta(total: int, suben: int, bajan: int, desde_at, ultimo_at, pagina: int, filas, aviso: str | None) -> dict:
    paginas = max(1, -(-total // POR_PAGINA))
    desde, ultimo = _dia(desde_at), _dia(ultimo_at)
    return {
        "total": total,
        "suben": suben,
        "bajan": bajan,
        "otros": total - suben - bajan,
        "desde": desde.isoformat() if desde else None,
        "ultimo": ultimo.isoformat() if ultimo else None,
        "pagina": pagina,
        "paginas": paginas,
        "por_pagina": POR_PAGINA,
        "productos": [_como_json(f) for f in filas],
        # Si parte del aviso está en el Drive y el Drive no contestó (si no, null).
        "aviso_historia": aviso,
    }


async def productos(db: AsyncSession, user_id: int, de: int, hasta: int, pagina: int) -> dict:
    """La lista de un aviso, de a POR_PAGINA: cada producto que cambió, de
    cuánto a cuánto y, si después volvió a cambiar, cuánto sale hoy. Si el aviso
    empieza antes de lo que hay en la base, con el Drive (`_con_el_drive`)."""
    valores = {"user_id": user_id, "tipos": _TIPOS, "de": de, "hasta": hasta}
    if almacen.almacen() is not None:
        primera = (await db.execute(_PRIMERA_EN_LA_BASE, valores)).scalar()
        if primera is None or de < primera:
            return await _con_el_drive(db, user_id, de, hasta, pagina)
    cuenta = (await db.execute(_CUENTA, valores)).one()
    paginas = max(1, -(-cuenta.total // POR_PAGINA))
    pagina = min(pagina, paginas)
    filas = (await db.execute(
        _PAGINA, {**valores, "limite": POR_PAGINA, "salteo": (pagina - 1) * POR_PAGINA})).all() if cuenta.total else []
    return _respuesta(cuenta.total, cuenta.suben, cuenta.bajan, cuenta.desde, cuenta.ultimo, pagina, filas, None)


def _fila_del_drive(f: dict) -> tuple:
    return (f["id"], f.get("watchlist_item_id"), f.get("tipo"), historia._fecha(f.get("created_at")))


def juntar_filas(del_drive: list[tuple], de_la_base: list[tuple], de: int, hasta: int) -> dict[int, tuple]:
    """Las filas del aviso (número → (número, producto, tipo, cuándo)) de los dos lados: lo de la base pisa lo del
    Drive (una fila queda en los dos si una mudanza se cortó antes de borrar). Pura."""
    todas = {f[0]: tuple(f) for f in del_drive if de <= f[0] <= hasta}
    todas.update({f[0]: tuple(f) for f in de_la_base})
    return todas


def ultima_de_cada_producto(filas: dict[int, tuple]) -> dict[int, tuple]:
    """Producto → (tipo, cuándo) de su última fila (la de número más alto), como el DISTINCT ON de la base. Pura."""
    out: dict[int, tuple] = {}
    for id_ in sorted(filas):
        _, item, tipo, cuando = filas[id_]
        if item is not None:
            out[item] = (tipo, cuando)
    return out


async def _con_el_drive(db: AsyncSession, user_id: int, de: int, hasta: int, pagina: int) -> dict:
    """`productos` cuando parte del aviso puede estar en el Drive (historia.py): las filas de los dos lados, juntas
    en Python, y lo demás como siempre (los productos que la persona ve y sus precios, de la base)."""
    lectura = await historia.leer(
        "notificaciones", ids=(de, hasta), clave=f"avisos-de-precio:{user_id}",
        filtro=f'"user_id":{int(user_id)},'.encode(),
        elegir=lambda f: f.get("user_id") == user_id and f.get("tipo") in TIPOS_PRECIOS,
        convertir=_fila_del_drive,
    )
    valores = {"user_id": user_id, "tipos": _TIPOS, "de": de, "hasta": hasta}
    filas = juntar_filas(lectura.filas, (await db.execute(_EN_LA_BASE, valores)).all(), de, hasta)
    ultimas = ultima_de_cada_producto(filas)
    ve = {f.item_id: f for f in (await db.execute(
        _QUE_VE, {"user_id": user_id, "items": list(ultimas)})).all()} if ultimas else {}
    orden = sorted(ve, key=lambda i: (ve[i].nombre or "", ve[i].tienda or "", i))
    total = len(orden)
    suben = sum(1 for i in orden if ultimas[i][0] == "precio_sube")
    bajan = sum(1 for i in orden if ultimas[i][0] == "precio_baja")
    desde = min((f[3] for f in filas.values() if f[3] is not None), default=None)
    ultimo = max((ultimas[i][1] for i in orden if ultimas[i][1] is not None), default=None)
    pagina = min(pagina, max(1, -(-total // POR_PAGINA)))
    en_la_pagina = orden[(pagina - 1) * POR_PAGINA: pagina * POR_PAGINA]
    precios = {}
    if en_la_pagina:
        precios = {f.item_id: f for f in (await db.execute(_PRECIOS_DE, {
            "items": en_la_pagina, "cuandos": [ultimas[i][1] for i in en_la_pagina]})).all()}
    salida = []
    for i in en_la_pagina:
        p = precios.get(i)
        salida.append(SimpleNamespace(
            **ve[i]._mapping, created_at=ultimas[i][1],
            precio_nuevo=p.precio_nuevo if p else None, moneda_nueva=p.moneda_nueva if p else None,
            precio_antes=p.precio_antes if p else None, moneda_antes=p.moneda_antes if p else None))
    return _respuesta(total, suben, bajan, desde, ultimo, pagina, salida, lectura.aviso)
