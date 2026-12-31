"""Las pantallas que leen la historia vieja del Drive (etapa 2a, app/services/historia.py, 31/12/2026).

Cada una mira primero si lo que le pidieron puede estar en el Drive (¿empieza antes de la ventana de la tabla?) y, si
no, hace lo de siempre con la base, sin un solo pedido al Drive. Si sí, junta los dos lados (lo de la base pisa lo del
Drive: una fila puede quedar en los dos si una mudanza se cortó antes de borrar) y, si el Drive no contesta, devuelve
lo de la base con el aviso para la pantalla (historia.aviso). Sin Drive en el proceso (una PC, las pruebas), lo de
siempre: la base sola, sin aviso.

- **Uso de IA** (Administración → Uso de IA): un período que empieza antes de los 100 días suma lo del Drive.
- **Auditoría** (Administración → Auditoría): al pasar de página más allá de lo que hay en la base, sigue con el
  Drive en el mismo orden (lo más nuevo primero).
- **«El mes»** (ecosistema_mes y su cruce): un mes de antes de las 12 semanas arma los cambios de precio con el Drive
  (ese mes y el anterior, para saber el precio de antes).
- **El Excel de una lista finalizada**: si la lista es de antes de las 12 semanas, suma su historial del Drive.

La lista de un aviso de precios viejo está en aviso_de_precios (`_con_el_drive`).
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import AsyncIterator, NamedTuple

from sqlalchemy import desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.services import almacen, historia


def _hay_drive() -> bool:
    return almacen.almacen() is not None


def _utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


# --------------------------------------------------------------------------- uso de IA

class Uso(NamedTuple):
    id: int
    user_id: int | None
    feature: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    costo: float
    created_at: datetime


def uso_de(f: dict) -> Uso:
    return Uso(int(f["id"]), f.get("user_id"), f.get("feature") or "", f.get("provider") or "", f.get("model") or "",
               int(f.get("input_tokens") or 0), int(f.get("output_tokens") or 0),
               float(f.get("estimated_cost_usd") or 0), historia._fecha(f.get("created_at")))


def uso_necesita_drive(date_from: date, ahora: datetime | None = None) -> bool:
    """Si el período puede tener filas en el Drive: empieza el día del corte o antes (el día va en UTC, como
    func.date en la base). Pura."""
    c = historia.corte(historia.POR_NOMBRE["uso_de_ia"], ahora)
    return c is not None and date_from <= c.astimezone(timezone.utc).date()


def no_son_tokens(provider: str, model: str) -> bool:
    """La voz de Azure y las búsquedas web: su costo suma, sus «tokens» no (admin._NO_SON_TOKENS). Pura."""
    return provider == "azure" or model == "web_search"


def sumar_uso(filas: list[Uso]) -> dict:
    """Lo del Drive, sumado como el resumen de la base: total, por proveedor, por función, por persona y por día (en
    UTC). Pura."""
    out = {"costo": 0.0, "entrada": 0, "salida": 0, "proveedor": defaultdict(float), "funcion": defaultdict(float),
           "persona": defaultdict(float), "dia": defaultdict(float)}
    for u in filas:
        out["costo"] += u.costo
        if not no_son_tokens(u.provider, u.model):
            out["entrada"] += u.input_tokens
            out["salida"] += u.output_tokens
        out["proveedor"][u.provider] += u.costo
        out["funcion"][u.feature] += u.costo
        out["persona"][u.user_id] += u.costo
        out["dia"][u.created_at.astimezone(timezone.utc).date().isoformat()] += u.costo
    return out


async def uso_del_drive(db: AsyncSession, date_from: date, date_to: date, user_id: int | None) -> tuple[dict | None, str | None]:
    """Lo que suma el Drive al resumen de Uso de IA de ese período (None si no hace falta) y el aviso si el Drive no
    contestó. Las filas que siguen en la base no se cuentan dos veces."""
    if not _hay_drive() or not uso_necesita_drive(date_from):
        return None, None
    desde, hasta = _utc(date_from), _utc(date_to) + timedelta(days=1)
    lectura = await historia.leer("uso_de_ia", desde=desde - timedelta(days=1), hasta=hasta + timedelta(days=1),
                                  convertir=uso_de, aviso_desde=historia.corte(historia.POR_NOMBRE["uso_de_ia"]))
    filas = [u for u in lectura.filas if u.created_at is not None and desde <= u.created_at < hasta
             and (user_id is None or u.user_id == user_id)]
    if filas:
        from app.models.ai_usage_log import AIUsageLog  # noqa: PLC0415

        en_la_base = set((await db.execute(
            select(AIUsageLog.id).where(AIUsageLog.id.in_([u.id for u in filas]))
        )).scalars())
        filas = [u for u in filas if u.id not in en_la_base]
    return sumar_uso(filas), lectura.aviso


def mezclar_uso(base: dict, drive: dict | None) -> dict:
    """El resumen de la base (los nombres de la respuesta de /admin/ai-usage/summary, con by_user entero) más lo del
    Drive. Deja by_user en los 10 que más gastaron. Pura."""
    if drive:
        base["total_cost_usd"] += drive["costo"]
        base["total_input_tokens"] += drive["entrada"]
        base["total_output_tokens"] += drive["salida"]
        for clave, lista, campo in (("proveedor", "by_provider", "provider"), ("funcion", "by_feature", "feature"),
                                    ("persona", "by_user", "user_id"), ("dia", "daily", "date")):
            por = {x[campo]: x for x in base[lista]}
            for k, costo in drive[clave].items():
                if k in por:
                    por[k]["cost_usd"] += costo
                else:
                    por[k] = {campo: k, "cost_usd": costo}
            base[lista] = list(por.values())
        base["daily"].sort(key=lambda x: x["date"])
    base["by_user"] = sorted(base["by_user"], key=lambda x: -x["cost_usd"])[:10]
    return base


# --------------------------------------------------------------------------- auditoría

def auditoria_de(f: dict) -> dict:
    return {"id": int(f["id"]), "user_id": f.get("user_id"), "action": f.get("action"), "resource": f.get("resource"),
            "resource_id": f.get("resource_id"), "details": f.get("details"), "ip_address": f.get("ip_address"),
            "created_at": historia._fecha(f.get("created_at"))}


def _de_la_base(e: AuditLog) -> dict:
    return {"id": e.id, "user_id": e.user_id, "action": e.action, "resource": e.resource,
            "resource_id": e.resource_id, "details": e.details, "ip_address": e.ip_address, "created_at": e.created_at}


def pagina_mezclada(recientes: list[dict], viejas_de_la_base: list[dict], del_drive: list[dict], cuantas_recientes: int,
                    offset: int, limit: int) -> list[dict]:
    """La página [offset, offset+limit) de: lo reciente de la base (lo posterior a todo lo del Drive, ya recortado a
    la página) y después lo viejo de los dos lados juntos, lo más nuevo primero (lo de la base pisa lo del Drive).
    Pura."""
    faltan = limit - len(recientes)
    if faltan <= 0:
        return recientes[:limit]
    salteo = max(0, offset - cuantas_recientes)
    ids = {e["id"] for e in viejas_de_la_base}
    viejas = viejas_de_la_base + [e for e in del_drive if e["id"] not in ids]
    viejas.sort(key=lambda e: (e["created_at"] or datetime.min.replace(tzinfo=timezone.utc), e["id"]), reverse=True)
    return recientes + viejas[salteo:salteo + faltan]


async def auditoria(db: AsyncSession, limit: int, offset: int, user_id: int | None) -> tuple[list[dict], str | None]:
    """La página de Administración → Auditoría: de la base mientras alcance; más allá, sigue con el Drive."""
    filtro = [AuditLog.user_id == user_id] if user_id is not None else []

    async def de_la_base(*cond, desde: int = 0, cuantas: int | None = None) -> list[dict]:
        q = select(AuditLog).where(*filtro, *cond).order_by(desc(AuditLog.created_at)).offset(desde)
        if cuantas is not None:
            q = q.limit(cuantas)
        return [_de_la_base(e) for e in (await db.execute(q)).scalars().all()]

    if _hay_drive():
        total = (await db.execute(select(func.count()).select_from(AuditLog).where(*filtro))).scalar_one()
        if offset + limit > total:
            ind = await historia.indice("auditoria")
            if ind is None:
                return await de_la_base(desde=offset, cuantas=limit), historia.aviso()
            hastas = [a.hasta for a in ind.values() if a.hasta is not None]
            if hastas:
                borde = max(hastas)
                cuantas_recientes = (await db.execute(
                    select(func.count()).select_from(AuditLog).where(*filtro, AuditLog.created_at > borde)
                )).scalar_one()
                recientes = (await de_la_base(AuditLog.created_at > borde, desde=offset,
                                              cuantas=min(limit, cuantas_recientes - offset))
                             if offset < cuantas_recientes else [])
                viejas = await de_la_base(AuditLog.created_at <= borde)
                lectura = await historia.leer(
                    "auditoria", convertir=auditoria_de,
                    elegir=(lambda f: f.get("user_id") == user_id) if user_id is not None else None,
                    clave=f"persona:{user_id}" if user_id is not None else "todo",
                    aviso_desde=min((a.desde for a in ind.values() if a.desde), default=None))
                return pagina_mezclada(recientes, viejas, lectura.filas, cuantas_recientes, offset, limit), lectura.aviso
    return await de_la_base(desde=offset, cuantas=limit), None


# --------------------------------------------------------------------------- «El mes»: los cambios de precio

class Precio(NamedTuple):
    id: int
    item: int
    precio: float
    moneda: str
    sucursal: str | None
    cuando: datetime


def precio_de(f: dict) -> Precio:
    return Precio(int(f["id"]), int(f["watchlist_item_id"]), float(f["precio"]), f.get("moneda") or "",
                  f.get("sucursal_id"), historia._fecha(f.get("checked_at")))


class Cambio(NamedTuple):
    item: int
    cuando: datetime
    precio: float
    antes: float


def _inicio_mes(mes: date) -> datetime:
    return historia.inicio_del_dia(mes)


def _fin_mes(mes: date) -> datetime:
    sig = date(mes.year + (mes.month == 12), mes.month % 12 + 1, 1)
    return historia.inicio_del_dia(sig)


def precios_necesita_drive(mes: date, ahora: datetime | None = None) -> bool:
    """Si el mes puede tener precios en el Drive: empieza antes del corte (los dos últimos precios anteriores al corte
    de cada producto quedan en la base: un mes entero después del corte se arma igual con la base). Pura."""
    c = historia.corte(historia.POR_NOMBRE["precios"], ahora)
    return c is not None and _inicio_mes(mes) < c


def cambios_del_mes(filas: list[Precio], mes: date) -> list[Cambio]:
    """Los cambios de precio del mes: contra el precio anterior del mismo producto y sucursal (aunque sea del mes
    anterior), en la misma moneda, como ecosistema_mes.consulta_de_cambios. Pura."""
    inicio, fin = _inicio_mes(mes), _fin_mes(mes)
    series: dict[tuple, list[Precio]] = defaultdict(list)
    for p in {p.id: p for p in filas}.values():
        if p.cuando is not None and p.cuando < fin:
            series[(p.item, p.sucursal)].append(p)
    out = []
    for serie in series.values():
        serie.sort(key=lambda p: (p.cuando, p.id))
        for antes, p in zip(serie, serie[1:]):
            if p.cuando >= inicio and p.moneda == antes.moneda and p.precio != antes.precio:
                out.append(Cambio(p.item, p.cuando, p.precio, antes.precio))
    return out


async def _precios_con_el_drive(db: AsyncSession, listas: list[int], mes: date) -> tuple[list[Cambio], dict, str | None]:
    """Los cambios del mes con lo del Drive (ese mes y el anterior) y lo de la base; y de cada producto, su lista,
    cadena, SKU de Tienda y nombre."""
    inicio, fin = _inicio_mes(mes), _fin_mes(mes)
    anterior = date(mes.year - (mes.month == 1), (mes.month - 2) % 12 + 1, 1)
    lectura = await historia.leer("precios", meses=[f"{anterior:%Y-%m}", f"{mes:%Y-%m}"], convertir=precio_de,
                                  aviso_desde=historia.corte(historia.POR_NOMBRE["precios"]))
    del_drive = [p for p in lectura.filas if p.cuando is not None and p.cuando < fin]
    items_del_mes = {p.item for p in del_drive if p.cuando >= inicio}
    items_del_mes |= set((await db.execute(text(
        "SELECT DISTINCT watchlist_item_id FROM watchlist_precio_historial WHERE checked_at >= :a AND checked_at < :b"
    ), {"a": inicio, "b": fin})).scalars())
    if not items_del_mes:
        return [], {}, lectura.aviso
    info = {f.item: f for f in (await db.execute(text("""
        SELECT i.id AS item, i.watchlist_id, i.tienda, r.ti_sku, coalesce(r.ti_nombre, i.nombre) AS nombre,
               r.id IS NOT NULL AS con_relacion
        FROM watchlist_items i LEFT JOIN relaciones r ON r.id = i.relacion_id
        WHERE i.id = ANY(CAST(:items AS integer[])) AND i.watchlist_id = ANY(CAST(:listas AS integer[]))
    """), {"items": list(items_del_mes), "listas": list(listas)})).all()}
    if not info:
        return [], {}, lectura.aviso
    de_la_base = [Precio(*f) for f in (await db.execute(text("""
        SELECT id, watchlist_item_id, precio, moneda, sucursal_id, checked_at FROM watchlist_precio_historial
        WHERE watchlist_item_id = ANY(CAST(:items AS integer[])) AND checked_at < :b
    """), {"items": list(info), "b": fin})).all()]
    filas = [p for p in del_drive if p.item in info] + de_la_base   # lo de la base, último: pisa lo del Drive
    return cambios_del_mes(filas, mes), info, lectura.aviso


def por_dia(cambios: list[Cambio], info: dict) -> list[tuple]:
    """Como las filas de ecosistema_mes.consulta_de_cambios: (día, lista, cadena, SKU, nombre, suben, bajan, la que más
    sube, la que más baja). Pura."""
    grupos: dict[tuple, list] = {}
    for c in cambios:
        i = info[c.item]
        clave = (c.cuando.astimezone(historia.URUGUAY).date(), i.watchlist_id, i.tienda, i.ti_sku, i.nombre)
        g = grupos.setdefault(clave, [0, 0, None, None])
        variacion = c.precio / c.antes - 1 if c.antes else None
        g[0 if c.precio > c.antes else 1] += 1
        if variacion is not None:
            g[2] = variacion if g[2] is None else max(g[2], variacion)
            g[3] = variacion if g[3] is None else min(g[3], variacion)
    return [(*k, *v) for k, v in grupos.items()]


def por_sku(cambios: list[Cambio], info: dict) -> list[tuple]:
    """Como las de ecosistema_cruce.consulta_de_cambios_por_sku: (SKU, suben, bajan), solo productos relacionados con
    SKU. Pura."""
    grupos: dict[str, list[int]] = {}
    for c in cambios:
        i = info[c.item]
        if not i.con_relacion or i.ti_sku is None:
            continue
        g = grupos.setdefault(i.ti_sku, [0, 0])
        g[0 if c.precio > c.antes else 1] += 1
    return [(k, *v) for k, v in grupos.items()]


async def cambios_de_precio(db: AsyncSession, listas: list[int], mes: date, como: str) -> tuple[list[tuple] | None, str | None]:
    """Las filas de los cambios del mes con el Drive («dia» o «sku», ver por_dia y por_sku), o None si el mes no lo
    necesita (lo de siempre, con la base)."""
    if not _hay_drive() or not precios_necesita_drive(mes):
        return None, None
    cambios, info, aviso = await _precios_con_el_drive(db, listas, mes)
    return (por_dia if como == "dia" else por_sku)(cambios, info), aviso


# --------------------------------------------------------------------------- el Excel de una lista finalizada

def fecha_como_la_base(momento: datetime) -> str:
    """La fecha como la escribe listas_livianas._FECHA: en UTC, sin los microsegundos si son cero, con «+00:00».
    Pura."""
    return momento.astimezone(timezone.utc).isoformat()


def numero_como_la_base(x) -> float | int:
    """El precio como lo escribe row_to_json: «489» y no «489.0». Pura."""
    x = float(x) if isinstance(x, Decimal) else x
    return int(x) if isinstance(x, float) and x.is_integer() and abs(x) < 1e15 else x


def fila_del_excel(nombre: str, tienda: str | None, precio, moneda: str, cuando: datetime) -> str:
    return json.dumps({"producto": nombre, "tienda": tienda, "precio": numero_como_la_base(precio), "moneda": moneda,
                       "checked_at": fecha_como_la_base(cuando)}, ensure_ascii=False, separators=(",", ":"))


def ordenar_historial(filas: list[tuple]) -> list[tuple]:
    """(nombre, tienda, precio, moneda, cuándo, número): por nombre, fecha y número, como el Excel de siempre. Pura."""
    return sorted(filas, key=lambda f: (f[0] or "", f[4], f[5]))


async def historial_con_el_drive(db: AsyncSession, lista) -> tuple[AsyncIterator[str] | None, str | None]:
    """El historial entero de una lista con lo del Drive, de a partes como listas_livianas.historial_por_partes; None
    si la lista no tiene nada en el Drive (lo de siempre, que lee la base de a partes). El aviso, si el Drive no
    contestó."""
    from app.services.listas_livianas import POR_PARTE  # noqa: PLC0415

    c = historia.corte(historia.POR_NOMBRE["precios"])
    creada = getattr(lista, "created_at", None)
    if not _hay_drive() or c is None or (creada is not None and creada >= c):
        return None, None
    items = {i: (n, t) for i, n, t in (await db.execute(text(
        "SELECT id, nombre, tienda FROM watchlist_items WHERE watchlist_id = :w"), {"w": lista.id})).all()}
    if not items:
        return None, None
    lectura = await historia.leer("precios", desde=creada - timedelta(days=1) if creada else None, hasta=c,
                                  convertir=precio_de, clave=f"lista:{lista.id}",
                                  elegir=lambda f: f.get("watchlist_item_id") in items, aviso_desde=c)
    if not lectura.filas:
        return None, lectura.aviso
    de_la_base = {f[5]: tuple(f) for f in (await db.execute(text("""
        SELECT i.nombre, i.tienda, h.precio, h.moneda, h.checked_at, h.id
        FROM watchlist_precio_historial h JOIN watchlist_items i ON i.id = h.watchlist_item_id
        WHERE i.watchlist_id = :w
    """), {"w": lista.id})).all()}
    todas = {p.id: (*items[p.item], p.precio, p.moneda, p.cuando, p.id) for p in lectura.filas if p.item in items}
    todas.update(de_la_base)
    ordenadas = ordenar_historial(list(todas.values()))

    async def partes():
        for i in range(0, len(ordenadas), POR_PARTE):
            yield ",".join(fila_del_excel(*f[:5]) for f in ordenadas[i:i + POR_PARTE])

    return partes(), None
