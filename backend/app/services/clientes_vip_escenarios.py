"""Clientes VIP, etapa 5: el cierre del año con y sin las acciones (Carolina Andreani y Emilia Perdomo, tarjeta #19).

Puro: sin base y sin numpy. La API le pasa la venta VIP de cada mes, la predicción de Valentina del mes siguiente (si
la publicó) y las acciones con su resultado (etapa 4, clientes_vip_acciones.listar), y guarda lo que sale por versión.

- El año es el del mes siguiente al último cargado: lo real de los meses cargados de ese año más la proyección del
  resto.
- Sin acciones: cada mes que falta, el mismo mes del año anterior × la tendencia (los últimos 3 meses contra los mismos
  del año anterior, como `clientes_vip._por_anio_anterior` para el mes siguiente). La tendencia va SIN las acciones:
  lo que rindieron las acciones que empezaron en esos 3 meses (y en los mismos 3 del año anterior) se saca de la venta
  antes de comparar; si no, «sin acciones» ya traería su alza y «con acciones» la sumaría dos veces. Sin acciones
  medidas no se puede sacar: se avisa si hubo acciones en esos meses. El mes siguiente lleva la misma predicción que la
  tarjeta Predicción de Qué hacer, con su rango: la de Valentina si la publicó y, si no, el cálculo rápido de la
  plataforma (clientes_vip.prediccion_global). Antes usaba solo «año anterior × tendencia» y la misma tarjeta mostraba
  dos números distintos para el mismo mes.
- El rango de cada mes sale del error de ese método probado en los meses ya cargados A LA MISMA DISTANCIA: un mes que
  se proyecta 9 meses adelante con la tendencia de hoy se prueba proyectando 9 meses adelante (no con el error a un
  mes). Donde no hay con qué probarlo (pocos meses cargados), se estira el de la distancia más lejana medida con la raíz
  de la distancia y se dice. Sumado mes a mes como si los errores fueran todos en el mismo sentido (el rango
  conservador).
- Con acciones: más, mes a mes, lo que rinde una acción por cliente y por mes (lo que rindieron todas juntas,
  DerSimonian-Laird, con su rango) × cuántos clientes reciben por mes (el promedio de las acciones de los últimos 6
  meses, o el que se elige). Supone que el efecto dura solo el mes de la acción: lo de las acciones pasadas ya está
  en lo real. También por tipo de grupo.
- Sin acciones medidas, lo dice: «Todavía no hay acciones medidas: el escenario con acciones sale cuando se mida la
  primera».
"""
from __future__ import annotations

import math
from datetime import date

from app.services.clientes_vip_reglas import nombre_mes, sumar_meses

MESES_ALCANCE = 6
ERROR_POR_DEFECTO = 0.10
ERROR_MIN, ERROR_MAX = 0.03, 0.30
# Lo más ancho que se deja el error estirado a muchos meses (más allá no dice nada nuevo).
ERROR_MAX_LEJOS = 0.50
# Con menos de esto meses probados a una distancia, se estira el de la distancia anterior.
PROBADOS_MINIMO = 2
SIN_ACCIONES = "Todavía no hay acciones medidas: el escenario con acciones sale cuando se mida la primera."
REGLAS = {
    "sin_acciones": (
        "Estimación. Lo real de los meses ya cargados del año más, para cada mes que falta, la venta VIP del mismo mes "
        "del año anterior × la tendencia (los últimos 3 meses cargados contra los mismos 3 del año anterior). La "
        "tendencia va sin las acciones: lo que rindieron las acciones que empezaron en esos meses (efecto medido × "
        "clientes que las recibieron) se saca de la venta antes de comparar. El mes siguiente al último cargado lleva la "
        "misma predicción que la tarjeta Predicción, con su rango (la de Valentina si la publicó; si no, el cálculo "
        "rápido de la plataforma). El rango de cada mes es el error de ese método en los meses ya cargados, "
        "probado a la misma distancia (un mes que se proyecta 9 meses adelante, con lo que erró proyectando 9 meses "
        "adelante; donde no hay con qué probarlo, el de la distancia más lejana probada × la raíz de la distancia), "
        "sumado mes a mes como si todos los errores fueran en el mismo sentido."),
    "con_acciones": (
        "Estimación. Lo de sin acciones más, en cada mes que falta, lo que rindieron las acciones medidas (la "
        "diferencia de venta por cliente y por mes contra su grupo de control, todas juntas) × los clientes que reciben "
        "una acción por mes (el promedio de los últimos 6 meses, o el que se elige). Supone que el efecto dura solo el "
        "mes de la acción y que se sigue con el mismo ritmo; lo de las acciones pasadas ya está en lo real. Con 1 o 2 "
        "acciones medidas el rango es ancho."),
}


# Textos fijos que la pantalla traduce con su código (vip_textos.py, pedido #43).
AVISO_ACCIONES_SIN_MEDIR = "Hubo acciones en esos meses pero ninguna medida todavía: la tendencia puede traer algo de su efecto."
AVISO_POCAS_ACCIONES = "Con pocas acciones medidas el rango es ancho."


def _r(x, d: int = 0):
    return None if x is None else round(x, d) if d else round(x)


def por_anio_anterior(serie: dict[date, int], objetivo: date, distancia: int = 1) -> float | None:
    """La venta del mismo mes del año anterior con la tendencia de los 3 meses que terminan `distancia` meses antes del
    objetivo (1: los 3 anteriores, el método de clientes_vip._por_anio_anterior). Pura."""
    anterior = serie.get(sumar_meses(objetivo, -12))
    ahora = [serie.get(sumar_meses(objetivo, -distancia - k)) for k in (0, 1, 2)]
    antes = [serie.get(sumar_meses(objetivo, -12 - distancia - k)) for k in (0, 1, 2)]
    if not anterior or any(not x for x in ahora + antes):
        return None
    return anterior * sum(ahora) / sum(antes)


def _errores(serie: dict[date, int], ultimo: date, distancia: int) -> list[float]:
    errores = []
    for mes, real in sorted(serie.items()):
        if mes > ultimo or real <= 0:
            continue
        e = por_anio_anterior(serie, mes, distancia)
        if e:
            errores.append(abs(e - real) / real)
    return errores


def error_medio(serie: dict[date, int], ultimo: date, distancia: int = 1) -> tuple[float, int]:
    """El error medio (relativo) del método en los meses ya cargados, proyectando a `distancia` meses, y en cuántos se
    probó."""
    errores = _errores(serie, ultimo, distancia)
    if len(errores) < PROBADOS_MINIMO:
        return ERROR_POR_DEFECTO, len(errores)
    return max(ERROR_MIN, min(ERROR_MAX, sum(errores) / len(errores))), len(errores)


def errores_por_distancia(serie: dict[date, int], ultimo: date, hasta: int = 12) -> list[dict]:
    """El error de proyectar a 1, 2… `hasta` meses: el medido en los meses cargados (con 2 o más probados) o, si no, el
    de la distancia más lejana medida × √(distancia ÷ esa distancia). Nunca baja al alejarse. Pura."""
    salida = []
    base, base_d = None, None
    previo = 0.0
    for h in range(1, hasta + 1):
        errores = _errores(serie, ultimo, h)
        if len(errores) >= PROBADOS_MINIMO:
            e = max(ERROR_MIN, min(ERROR_MAX_LEJOS, sum(errores) / len(errores)))
            base, base_d, medido = e, h, True
        else:
            b, bd = (base, base_d) if base is not None else (ERROR_POR_DEFECTO, 1)
            e = min(ERROR_MAX_LEJOS, b * math.sqrt(h / bd))
            medido = False
        e = max(e, previo)
        previo = e
        salida.append({"meses": h, "error": e, "medido": medido, "probados": len(errores)})
    return salida


def alcance_por_mes(acciones: list[dict], ultimo: date, tipo: str | None = None) -> float:
    """Clientes que recibieron una acción por mes, en promedio, en las acciones no anuladas que empezaron en los
    últimos 6 meses (hasta el último cargado). Pura."""
    return recibieron_entre(acciones, sumar_meses(ultimo, -(MESES_ALCANCE - 1)), ultimo, tipo) / MESES_ALCANCE


def recibieron_entre(acciones: list[dict], desde: date, hasta: date, tipo: str | None = None) -> int:
    """Los clientes que recibieron las acciones no anuladas que empezaron entre esos meses (los dos incluidos). Pura."""
    total = 0
    fin = sumar_meses(hasta, 1)
    for a in acciones:
        if a.get("estado") == "anulada":
            continue
        inicio = date.fromisoformat(str(a["desde"])[:10]).replace(day=1)
        if desde <= inicio < fin and (tipo is None or (a.get("grupo") or {}).get("tipo") == tipo):
            total += int(a.get("recibieron") or 0)
    return total


def escenarios(serie: dict[date, int], ultimo: date, prediccion: dict | None, rendimiento: dict | None,
               acciones: list[dict], alcance: int | None = None) -> dict:
    """El cierre del año del mes siguiente al último cargado, sin y con acciones, mes a mes y con rango. `prediccion`:
    la del mes siguiente ({"mes", "venta", y si los trae "desde", "hasta" y "fuente"}): la de Valentina o el cálculo
    rápido de la plataforma, la misma de la tarjeta Predicción; o None. `rendimiento`: el de
    clientes_vip_acciones.rendimiento. `alcance`: los clientes por mes que se eligen (None: el de los últimos 6
    meses). Pura."""
    siguiente = sumar_meses(ultimo, 1)
    anio = siguiente.year
    meses = [date(anio, m, 1) for m in range(1, 13)]
    todas = (rendimiento or {}).get("todas")
    ahora = [serie.get(sumar_meses(ultimo, -k)) for k in range(3)]
    antes = [serie.get(sumar_meses(ultimo, -12 - k)) for k in range(3)]
    # Lo que rindieron las acciones de esos meses (y de los mismos del año anterior): sale antes de comparar.
    n_ahora = recibieron_entre(acciones, sumar_meses(ultimo, -2), ultimo)
    n_antes = recibieron_entre(acciones, sumar_meses(ultimo, -14), sumar_meses(ultimo, -12))
    efecto = float(todas["efecto"]) if todas else 0.0
    quitar_ahora, quitar_antes = efecto * n_ahora, efecto * n_antes
    tendencia = tendencia_bruta = None
    if all(ahora + antes) and sum(antes) > 0:
        tendencia_bruta = sum(ahora) / sum(antes)
        tendencia = tendencia_bruta
        if todas and (n_ahora or n_antes) and sum(antes) - quitar_antes > 0 and sum(ahora) - quitar_ahora > 0:
            tendencia = (sum(ahora) - quitar_ahora) / (sum(antes) - quitar_antes)
    distancias = errores_por_distancia(serie, ultimo, 12)
    error = distancias[0]["error"]
    _e1, probados = error_medio(serie, ultimo, 1)
    filas, faltan = [], []
    real_total = proy_total = margen_total = 0.0
    for m in meses:
        if m <= ultimo:
            v = serie.get(m)
            filas.append({"mes": m.strftime("%Y-%m"), "real": v, "sin_acciones": v, "fuente": "real" if v is not None
                          else "sin datos"})
            real_total += v or 0
            if v is None:
                faltan.append(m)
            continue
        h = (m.year - ultimo.year) * 12 + m.month - ultimo.month
        e_h = distancias[min(h, len(distancias)) - 1]["error"]
        base = serie.get(sumar_meses(m, -12))
        fuente = "año anterior × tendencia"
        valor = base * tendencia if base and tendencia else None
        if m == siguiente and prediccion and prediccion.get("mes") == m.strftime("%Y-%m") and prediccion.get("venta"):
            valor, fuente = float(prediccion["venta"]), prediccion.get("fuente") or "Valentina"
            # Con su rango, el mismo que muestra la tarjeta (si lo trae).
            lo, hi = prediccion.get("desde"), prediccion.get("hasta")
            if lo is not None and hi is not None and valor > 0 and float(lo) <= valor <= float(hi):
                e_h = (float(hi) - float(lo)) / (2 * valor)
        if valor is None:
            faltan.append(m)
        filas.append({"mes": m.strftime("%Y-%m"), "real": None, "sin_acciones": _r(valor), "fuente": fuente,
                      "distancia": h, "error_pct": round(100 * e_h, 1),
                      "desde": _r(valor * (1 - e_h)) if valor is not None else None,
                      "hasta": _r(valor * (1 + e_h)) if valor is not None else None})
        proy_total += valor or 0
        margen_total += (valor or 0) * e_h
    proyectados = [f for f in filas if f["real"] is None and f["mes"] > ultimo.strftime("%Y-%m")]
    sin_medir = (not todas) and (n_ahora > 0 or n_antes > 0)
    salida = {
        "anio": anio, "ultimo_mes": ultimo.strftime("%Y-%m"), "estimacion": True, "reglas": REGLAS,
        "tendencia": round(tendencia, 4) if tendencia else None,
        "tendencia_con_acciones": round(tendencia_bruta, 4) if tendencia_bruta else None,
        "acciones_en_la_tendencia": {"clientes": n_ahora, "clientes_anio_anterior": n_antes,
                                     "venta_sacada": _r(quitar_ahora) if todas else None,
                                     "venta_sacada_anio_anterior": _r(quitar_antes) if todas else None,
                                     "aviso": (AVISO_ACCIONES_SIN_MEDIR if sin_medir else None)},
        "error_medio_pct": round(100 * error, 1), "meses_probados": probados,
        "error_por_distancia": [{"meses": x["meses"], "error_pct": round(100 * x["error"], 1), "medido": x["medido"],
                                 "probados": x["probados"]} for x in distancias],
        "meses": filas,
        "faltan": [m.strftime("%Y-%m") for m in faltan],
        "aviso": (None if not faltan else "Falta con qué proyectar " + ", ".join(nombre_mes(m) for m in faltan[:4])
                  + (" y otros" if len(faltan) > 4 else "") + ": el cierre no se puede sumar entero."),
    }
    if faltan:
        salida["sin_acciones"] = None
    else:
        total = real_total + proy_total
        salida["sin_acciones"] = {"total": _r(total), "desde": _r(total - margen_total), "hasta": _r(total + margen_total),
                                  "real": _r(real_total), "proyectado": _r(proy_total),
                                  "meses_reales": 12 - len(proyectados), "meses_proyectados": len(proyectados)}
    if not todas:
        salida["con_acciones"] = None
        salida["acciones"] = {"medidas": (rendimiento or {}).get("medidas", 0), "aviso": SIN_ACCIONES}
        return salida
    elegido = alcance is not None
    clientes = float(alcance) if elegido else alcance_por_mes(acciones, ultimo)
    n = len(proyectados)
    extra = todas["efecto"] * clientes * n
    extra_lo, extra_hi = todas["desde"] * clientes * n, todas["hasta"] * clientes * n
    por_tipo = []
    for tipo, x in sorted(((rendimiento or {}).get("por_tipo") or {}).items()):
        c_t = alcance_por_mes(acciones, ultimo, tipo)
        por_tipo.append({"tipo": tipo, "efecto": x["efecto"], "desde": x["desde"], "hasta": x["hasta"],
                         "acciones": x["acciones"], "clientes_por_mes": round(c_t),
                         "suma": _r(x["efecto"] * c_t * n), "suma_desde": _r(x["desde"] * c_t * n),
                         "suma_hasta": _r(x["hasta"] * c_t * n)})
    for f in proyectados:
        if f["sin_acciones"] is not None:
            f["con_acciones"] = _r(f["sin_acciones"] + todas["efecto"] * clientes)
    salida["acciones"] = {"medidas": todas["acciones"], "efecto_por_cliente_mes": todas["efecto"],
                          "desde": todas["desde"], "hasta": todas["hasta"], "distintas": todas.get("distintas"),
                          "clientes_por_mes": round(clientes), "alcance_elegido": elegido,
                          "alcance_de": "elegido" if elegido else f"promedio de los últimos {MESES_ALCANCE} meses",
                          "meses": n, "suma": _r(extra), "suma_desde": _r(extra_lo), "suma_hasta": _r(extra_hi),
                          "por_tipo": por_tipo,
                          "aviso": (AVISO_POCAS_ACCIONES if todas["acciones"] < 3 else None)}
    if salida["sin_acciones"] is None:
        salida["con_acciones"] = None
    else:
        s = salida["sin_acciones"]
        salida["con_acciones"] = {"total": _r(s["total"] + extra), "desde": _r(s["desde"] + extra_lo),
                                  "hasta": _r(s["hasta"] + extra_hi), "diferencia": _r(extra)}
    return salida
