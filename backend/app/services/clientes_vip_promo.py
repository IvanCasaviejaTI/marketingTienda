"""Clientes VIP: si cada cliente compró con promoción y cuánto descuento usó (Ecosistema, etapa 4, tarjeta #60).

La pizarra (29/12/2026): «cuando llegue la promoción por línea del ticket (en el Excel de noviembre que manda Fidelidad y
después en Marketing Cloud, pedido a Max), medir cliente por cliente si compró con la promo y cuánto descuento usó». El
dato todavía no llegó: la carga del mes ya lo acepta (las columnas «Promoción», «Descuento», «Monto descuento» o
«% descuento», en frontend/lib/clientes-vip/columnas.ts) y guarda por cliente y mes la venta de las líneas con promoción
y su descuento (vip_cliente_mes.venta_promo y .descuento, 0140). Mientras ningún mes los traiga, la ficha y el resumen
dicen «Acá va», sin números inventados.

Emilia (Fidelidad) pidió el 21/12/2026 dejar de lado por ahora el análisis de promociones de los VIP: esto es solo la
entrada del dato y la medida por cliente (y su total del mes), sin pantallas grandes.

- `medida_del_cliente`: de sus últimos 12 meses, los que vinieron con el dato: si compró con promoción (en cuántos
  meses), cuánto descuento usó y qué parte de su compra fue con promoción.
- `resumen_del_mes`: de todos los VIP de un mes, cuántos compraron con promoción, qué parte de la venta fue con
  promoción y cuánto descuento usaron. Con menos de 10 clientes con promoción, solo cuántos son.

Las dos columnas son de la 0140: mientras la migración corre al publicar, las consultas van en un punto de guardado y,
si todavía no están, vuelve el «Acá va» (lo de antes sigue andando).
"""
from __future__ import annotations

import logging
from datetime import date

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.clientes_vip_reglas import sumar_meses

logger = logging.getLogger(__name__)

MESES_DE_LA_FICHA = 12
GRUPO_CHICO = 10

ACA_VA = ("Acá va: si cada cliente compró con promoción y cuánto descuento usó. Falta la promoción y el descuento de "
          "cada línea del ticket: los pasa Fidelidad en el archivo de compras (y más adelante Max, desde Marketing "
          "Cloud).")
REGLA = ("Una línea del ticket es «con promoción» si dice qué promoción tiene (no vacía ni «no») o si tiene descuento. "
         "La parte con promoción es la venta sin IVA de esas líneas sobre toda la venta; el descuento es la suma de la "
         "columna del descuento del archivo. Solo cuentan los meses que se cargaron con esas columnas.")
AVISO_GRUPO_CHICO = (f"Menos de {GRUPO_CHICO} clientes compraron con promoción en el mes: solo cuántos son, sin "
                     "montos.")


def _pct(parte: float, total: float) -> float | None:
    return round(100 * parte / total, 1) if total > 0 else None


def medida_del_cliente(filas: list[tuple], ultimo: date | None) -> dict:
    """La medida de un cliente. `filas`: (mes, venta, venta_promo, descuento) de sus meses; `ultimo`: el último mes
    cargado (la ventana son los 12 meses hasta ahí; sin él, hasta su último mes). Un mes con venta_promo en None no
    trajo el dato y no cuenta. Pura."""
    if ultimo is None:
        ultimo = max((f[0] for f in filas), default=None)
    desde = sumar_meses(ultimo, -(MESES_DE_LA_FICHA - 1)) if ultimo else None
    con_dato = sorted((f for f in filas if ultimo and desde <= f[0] <= ultimo and f[2] is not None), key=lambda f: f[0])
    if not con_dato:
        return {"hay": False, "aca_va": ACA_VA}
    venta = sum(int(f[1] or 0) for f in con_dato)
    venta_promo = sum(int(f[2] or 0) for f in con_dato)
    con_descuento = [f for f in con_dato if f[3] is not None]
    meses_con_promo = sum(1 for f in con_dato if (f[2] or 0) > 0)
    return {
        "hay": True,
        "desde": con_dato[0][0].strftime("%Y-%m"), "hasta": con_dato[-1][0].strftime("%Y-%m"),
        "meses_con_dato": len(con_dato), "meses_con_promo": meses_con_promo, "compro_con_promo": meses_con_promo > 0,
        "venta": venta, "venta_con_promo": venta_promo, "parte_con_promo": _pct(venta_promo, venta),
        # Sin la columna del monto en ningún mes (solo cuál es la promoción, o el %): None, no 0.
        "descuento": sum(int(f[3]) for f in con_descuento) if con_descuento else None,
        "meses_con_descuento": len(con_descuento),
        "regla": REGLA,
    }


def resumen_del_mes(mes: date, fila: tuple | None) -> dict:
    """El total de un mes. `fila`: (clientes con el dato que compraron, clientes con promoción, venta de esos clientes,
    venta con promoción, descuento, clientes con el monto del descuento, clientes con el dato), de la consulta
    _DEL_MES. Pura."""
    m = mes.strftime("%Y-%m")
    if not fila or not fila[6]:
        return {"mes": m, "hay": False, "aca_va": ACA_VA}
    compraron, con_promo, venta, venta_promo, descuento, con_descuento, _ = (int(x or 0) for x in fila)
    salida = {"mes": m, "hay": True, "clientes": compraron, "con_promo": con_promo,
              "pct_clientes": _pct(con_promo, compraron), "regla": REGLA}
    if con_promo < GRUPO_CHICO:
        # Sería la compra de una o dos personas: solo cuántos son.
        return {**salida, "aviso": AVISO_GRUPO_CHICO}
    return {**salida, "venta": venta, "venta_con_promo": venta_promo, "parte_con_promo": _pct(venta_promo, venta),
            "descuento": descuento if con_descuento else None}


# Los del mes, con el dato: los que compraron, los que compraron con promoción, la venta, la venta con promoción, el
# descuento (solo de los que traen el monto) y a cuántos les vino el monto. Por el índice del mes.
_DEL_MES = text("""
SELECT count(*) FILTER (WHERE venta > 0), count(*) FILTER (WHERE venta_promo > 0),
       COALESCE(sum(venta), 0), COALESCE(sum(venta_promo), 0), COALESCE(sum(descuento), 0), count(descuento), count(*)
FROM vip_cliente_mes WHERE mes = :mes AND venta_promo IS NOT NULL
""")
_DEL_CLIENTE = text("SELECT mes, venta, venta_promo, descuento FROM vip_cliente_mes WHERE id_cliente = :id ORDER BY mes")


async def _leer(db: AsyncSession, consulta, params: dict) -> list[tuple] | None:
    """La consulta en un punto de guardado: None si las columnas de la 0140 todavía no están (la migración corre al
    publicar, con el servidor atendiendo)."""
    try:
        async with db.begin_nested():
            return [tuple(f) for f in (await db.execute(consulta, params)).all()]
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: todavía no está la promoción por cliente (%s)", type(exc).__name__)
        return None


async def del_cliente(db: AsyncSession, id_cliente: int, ultimo: date | None) -> dict:
    filas = await _leer(db, _DEL_CLIENTE, {"id": id_cliente})
    return medida_del_cliente(filas or [], ultimo)


async def del_mes(db: AsyncSession, mes: date) -> dict:
    filas = await _leer(db, _DEL_MES, {"mes": mes})
    return resumen_del_mes(mes, filas[0] if filas else None)
