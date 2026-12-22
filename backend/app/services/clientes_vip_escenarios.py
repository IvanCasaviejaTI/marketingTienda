"""Clientes VIP, etapa 5: el cierre del año con y sin las acciones (Carolina Andreani y Emilia Perdomo, tarjeta #19).

Puro: sin base y sin numpy. La API le pasa la venta VIP de cada mes, la predicción de Valentina del mes siguiente (si
la publicó) y las acciones con su resultado (etapa 4, clientes_vip_acciones.listar), y guarda lo que sale por versión.

- El año es el del mes siguiente al último cargado: lo real de los meses cargados de ese año más la proyección del
  resto.
- Sin acciones: cada mes que falta, el mismo mes del año anterior × la tendencia (los últimos 3 meses contra los mismos
  del año anterior, como `clientes_vip._por_anio_anterior` para el mes siguiente). El mes siguiente lleva la predicción
  de Valentina si la publicó. El rango sale del error medio de ese método probado en los meses ya cargados, sumado mes
  a mes como si los errores fueran todos en el mismo sentido (el rango conservador).
- Con acciones: más, mes a mes, lo que rinde una acción por cliente y por mes (lo que rindieron todas juntas,
  DerSimonian-Laird, con su rango) × cuántos clientes reciben por mes (el promedio de las acciones de los últimos 6
  meses, o el que se elige). Supone que el efecto dura solo los meses de la acción: lo de las acciones pasadas ya está
  en lo real. También por tipo de grupo.
- Sin acciones medidas, lo dice: «Todavía no hay acciones medidas: el escenario con acciones sale cuando se mida la
  primera».
"""
from __future__ import annotations

from datetime import date

from app.services.clientes_vip_reglas import nombre_mes, sumar_meses

MESES_ALCANCE = 6
ERROR_POR_DEFECTO = 0.10
ERROR_MIN, ERROR_MAX = 0.03, 0.30
SIN_ACCIONES = "Todavía no hay acciones medidas: el escenario con acciones sale cuando se mida la primera."
REGLAS = {
    "sin_acciones": (
        "Estimación. Lo real de los meses ya cargados del año más, para cada mes que falta, la venta VIP del mismo mes "
        "del año anterior × la tendencia (los últimos 3 meses cargados contra los mismos 3 del año anterior). El mes "
        "siguiente al último cargado lleva la predicción de Valentina si la publicó. El rango es el error medio de ese "
        "método en los meses ya cargados, sumado mes a mes como si todos los errores fueran en el mismo sentido."),
    "con_acciones": (
        "Estimación. Lo de sin acciones más, en cada mes que falta, lo que rindieron las acciones medidas (la "
        "diferencia de venta por cliente y por mes contra su grupo de control, todas juntas) × los clientes que reciben "
        "una acción por mes (el promedio de los últimos 6 meses, o el que se elige). Supone que el efecto dura solo el "
        "mes de la acción y que se sigue con el mismo ritmo; lo de las acciones pasadas ya está en lo real. Con 1 o 2 "
        "acciones medidas el rango es ancho."),
}


def _r(x, d: int = 0):
    return None if x is None else round(x, d) if d else round(x)


def por_anio_anterior(serie: dict[date, int], objetivo: date) -> float | None:
    """La venta del mismo mes del año anterior con la tendencia de los 3 meses anteriores (el método de
    clientes_vip._por_anio_anterior). Pura."""
    anterior = serie.get(sumar_meses(objetivo, -12))
    ahora = [serie.get(sumar_meses(objetivo, -k)) for k in (1, 2, 3)]
    antes = [serie.get(sumar_meses(objetivo, -12 - k)) for k in (1, 2, 3)]
    if not anterior or any(not x for x in ahora + antes):
        return None
    return anterior * sum(ahora) / sum(antes)


def error_medio(serie: dict[date, int], ultimo: date) -> tuple[float, int]:
    """El error medio (relativo) del método en los meses ya cargados, y en cuántos se probó."""
    errores = []
    for mes, real in sorted(serie.items()):
        if mes > ultimo or real <= 0:
            continue
        e = por_anio_anterior(serie, mes)
        if e:
            errores.append(abs(e - real) / real)
    if len(errores) < 2:
        return ERROR_POR_DEFECTO, len(errores)
    return max(ERROR_MIN, min(ERROR_MAX, sum(errores) / len(errores))), len(errores)


def alcance_por_mes(acciones: list[dict], ultimo: date, tipo: str | None = None) -> float:
    """Clientes que recibieron una acción por mes, en promedio, en las acciones no anuladas que empezaron en los
    últimos 6 meses (hasta el último cargado). Pura."""
    desde = sumar_meses(ultimo, -(MESES_ALCANCE - 1))
    hasta = sumar_meses(ultimo, 1)
    total = 0
    for a in acciones:
        if a.get("estado") == "anulada":
            continue
        inicio = date.fromisoformat(str(a["desde"])[:10]).replace(day=1)
        if desde <= inicio < hasta and (tipo is None or (a.get("grupo") or {}).get("tipo") == tipo):
            total += int(a.get("recibieron") or 0)
    return total / MESES_ALCANCE


def escenarios(serie: dict[date, int], ultimo: date, prediccion: dict | None, rendimiento: dict | None,
               acciones: list[dict], alcance: int | None = None) -> dict:
    """El cierre del año del mes siguiente al último cargado, sin y con acciones, mes a mes y con rango. `prediccion`:
    la de Valentina del mes siguiente ({"mes", "venta", ...}) o None. `rendimiento`: el de
    clientes_vip_acciones.rendimiento. `alcance`: los clientes por mes que se eligen (None: el de los últimos 6
    meses). Pura."""
    siguiente = sumar_meses(ultimo, 1)
    anio = siguiente.year
    meses = [date(anio, m, 1) for m in range(1, 13)]
    ahora = [serie.get(sumar_meses(ultimo, -k)) for k in range(3)]
    antes = [serie.get(sumar_meses(ultimo, -12 - k)) for k in range(3)]
    tendencia = (sum(ahora) / sum(antes)) if all(ahora + antes) and sum(antes) > 0 else None
    error, probados = error_medio(serie, ultimo)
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
        base = serie.get(sumar_meses(m, -12))
        fuente = "año anterior × tendencia"
        valor = base * tendencia if base and tendencia else None
        if m == siguiente and prediccion and prediccion.get("mes") == m.strftime("%Y-%m") and prediccion.get("venta"):
            valor, fuente = float(prediccion["venta"]), "Valentina"
        if valor is None:
            faltan.append(m)
        filas.append({"mes": m.strftime("%Y-%m"), "real": None, "sin_acciones": _r(valor), "fuente": fuente,
                      "desde": _r(valor * (1 - error)) if valor is not None else None,
                      "hasta": _r(valor * (1 + error)) if valor is not None else None})
        proy_total += valor or 0
        margen_total += (valor or 0) * error
    proyectados = [f for f in filas if f["real"] is None and f["mes"] > ultimo.strftime("%Y-%m")]
    salida = {
        "anio": anio, "ultimo_mes": ultimo.strftime("%Y-%m"), "estimacion": True, "reglas": REGLAS,
        "tendencia": round(tendencia, 4) if tendencia else None, "error_medio_pct": round(100 * error, 1),
        "meses_probados": probados, "meses": filas,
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
    todas = (rendimiento or {}).get("todas")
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
                          "aviso": ("Con pocas acciones medidas el rango es ancho." if todas["acciones"] < 3 else None)}
    if salida["sin_acciones"] is None:
        salida["con_acciones"] = None
    else:
        s = salida["sin_acciones"]
        salida["con_acciones"] = {"total": _r(s["total"] + extra), "desde": _r(s["desde"] + extra_lo),
                                  "hasta": _r(s["hasta"] + extra_hi), "diferencia": _r(extra)}
    return salida
