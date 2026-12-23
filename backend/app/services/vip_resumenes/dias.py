"""Clientes VIP, etapa 5: la venta por día de la semana, por día del mes y por canal (el bloque «dias:AAAA-MM»).

Lo arma el trabajo aparte (calculo.py) con lo que ya guarda la carga: la venta de cada día (vip_dia, desde la 0121), la
de cada día y canal (vip_dia_canal, desde la 0130) y la del mes por canal (vip_mes_dimension). Todo es sin clientes:
no se puede filtrar por grupo (la respuesta lo dice). Los eventos del Calendario los pone la API al leer (con la base
de cada día sin los días de evento: clientes_vip_etapa5.dias), porque el trabajo no lee el Calendario.

- Día de la semana: la venta promedio por día de cada día de la semana, en el mes y en los 12 meses hasta el mes, con
  el índice (100 = el día promedio), las compras, los clientes y el gasto por compra, con el rango del 95% de la media
  (t de Student sobre los días) y contra el mismo período del año anterior.
- Día del mes: cada día dividido por el promedio de su mismo día de la semana en su mes (así se saca el efecto del día
  de la semana y del mes), promediado por día 1..31 y por tramos sobre los 12 meses, con el rango entre meses.
- Canal: la venta y el peso de cada canal en el mes contra el año anterior (vip_mes_dimension) y, con la venta por día
  y canal, el índice por día de la semana de cada canal. Los meses sin ese dato, «Acá va».
- La venta de cada día del mes, para la API (la base de cada día la arma ella, sin los días de evento).

Puro: sin base, sin numpy (lo usa el trabajo y lo prueban las pruebas con cuentas a mano).
"""
from __future__ import annotations

import math
from datetime import date

from app.services.vip_resumenes import reglas

DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
CANALES = ("Tienda Inglesa", "E-commerce", "Smart", "Sin clasificar")
# El camino real en la pantalla: Clientes VIP › Datos › Cargar archivo › El archivo del mes (23/12/2026).
COMO_DIAS = ("Volver a cargar el archivo del mes en Clientes VIP › Datos › Cargar archivo › El archivo del mes, con la "
             "fecha de cada compra (con el día): la carga guarda la venta de cada día desde el 21/12/2026.")
COMO_CANAL = ("Volver a cargar el archivo del mes en Clientes VIP › Datos › Cargar archivo › El archivo del mes, con la "
              "fecha y el canal de cada compra: la carga guarda la venta de cada día por canal desde la etapa 5.")
SIN_FILTRAR = ("La venta por día viene sin clientes (solo los totales de cada día): estos cuadros son de todos los "
               "clientes VIP, no del grupo del filtro.")
REGLAS = {
    "semana": ("La venta promedio por día de cada día de la semana. El índice es 100 × ese promedio ÷ el promedio de "
               "todos los días del período: 120 es un 20% más que un día promedio. El rango es el del 95% de la media "
               "(t de Student sobre los días). «Contra el año anterior» compara con los mismos meses un año antes: en los "
               "12 meses, solo los meses que tienen los días de los dos años."),
    "dia_del_mes": ("Cada día se divide por el promedio de su mismo día de la semana en su mes: así no pesa si cae en "
                    "sábado ni si el mes vendió más. Después se promedia por día del mes (y por tramos) sobre los 12 "
                    "meses: 110 es que ese día se vende un 10% más que lo normal para su día de la semana. El rango es "
                    "el del 95% entre los meses."),
    "canal": "La venta del mes por canal y su peso, contra el mismo mes del año anterior (los totales del mes).",
    "diaria": ("La base de cada día es el promedio de los días de su mismo día de la semana del mes sin una acción del "
               "Calendario ni un Mega evento; la diferencia contra la base es una estimación, no lo que hizo la acción "
               "sola."),
}

# t de Student al 97,5% (dos colas, 95%) por grados de libertad; más de 30, la normal con una corrección chica.
_T975 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
         2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)


def t975(gl: int) -> float:
    """El cuantil 97,5% de la t de Student con `gl` grados de libertad. Pura."""
    if gl < 1:
        return float("nan")
    if gl <= len(_T975):
        return _T975[gl - 1]
    return 1.96 + 2.4 / gl  # 40: 2,02 (2,021); 60: 2,0 (2,000); 120: 1,98 (1,980)


def media_con_rango(valores: list[float]) -> tuple[float, float | None, float | None]:
    """(media, desde, hasta) del rango del 95% de la media (t de Student). Con un solo valor, sin rango. Pura."""
    n = len(valores)
    if not n:
        return 0.0, None, None
    m = sum(valores) / n
    if n < 2:
        return m, None, None
    var = sum((x - m) ** 2 for x in valores) / (n - 1)
    e = t975(n - 1) * math.sqrt(var / n)
    return m, m - e, m + e


def _r(x: float | None, d: int = 1) -> float | None:
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(x, d)


def mes_abs(d: date) -> int:
    return d.year * 12 + d.month - 1


def mes_txt(a: int) -> str:
    return f"{a // 12:04d}-{a % 12 + 1:02d}"


def nombre_mes(a: int) -> str:
    from app.services.clientes_vip_reglas import MESES_ES  # noqa: PLC0415

    return f"{MESES_ES[a % 12]} {a // 12}"


def variacion(ahora: float | None, antes: float | None) -> float | None:
    if ahora is None or antes is None or antes <= 0:
        return None
    return round(100 * (ahora / antes - 1), 1)


# ---------------------------------------------------------------------------
# Día de la semana
# ---------------------------------------------------------------------------

def por_dia_de_semana(dias: list[tuple]) -> dict | None:
    """Los días (fecha, venta, margen, compras, clientes) agrupados por día de la semana: venta promedio por día con su
    rango, el índice, las compras y los clientes promedio y el gasto por compra. None sin días. Pura."""
    if not dias:
        return None
    total = sum(d[1] for d in dias) / len(dias)
    filas = []
    for w in range(7):
        del_dia = [d for d in dias if d[0].weekday() == w]
        if not del_dia:
            filas.append({"dia": w, "nombre": DIAS_SEMANA[w], "dias": 0, "venta": None, "desde": None, "hasta": None,
                          "indice": None, "indice_desde": None, "indice_hasta": None, "compras": None, "clientes": None,
                          "gasto_por_compra": None})
            continue
        m, lo, hi = media_con_rango([float(d[1]) for d in del_dia])
        compras = sum(d[3] for d in del_dia)
        filas.append({
            "dia": w, "nombre": DIAS_SEMANA[w], "dias": len(del_dia), "venta": round(m),
            "desde": None if lo is None else round(lo), "hasta": None if hi is None else round(hi),
            "indice": _r(100 * m / total) if total > 0 else None,
            "indice_desde": _r(100 * lo / total) if total > 0 and lo is not None else None,
            "indice_hasta": _r(100 * hi / total) if total > 0 and hi is not None else None,
            "compras": _r(compras / len(del_dia)), "clientes": _r(sum(d[4] for d in del_dia) / len(del_dia)),
            "gasto_por_compra": round(sum(d[1] for d in del_dia) / compras) if compras else None,
        })
    return {"dias": len(dias), "venta_por_dia": round(total), "filas": filas}


def _contra(ahora: dict | None, antes: dict | None, pareja: dict | None = None) -> None:
    """Le pone a cada día de la semana de `ahora` la variación contra el mismo día de `antes`. `pareja`: lo de ahora
    solo en los meses que tienen su mismo mes del año anterior (la variación se mide entre esos meses); sin `pareja`,
    los meses de `ahora` son todos pareja."""
    if not ahora:
        return
    previo = {f["dia"]: f for f in (antes or {}).get("filas", [])}
    par = {f["dia"]: f for f in (pareja or ahora).get("filas", [])}
    for f in ahora["filas"]:
        p = previo.get(f["dia"])
        q = par.get(f["dia"]) or {}
        f["venta_anio_anterior"] = p["venta"] if p else None
        f["variacion"] = variacion(q.get("venta"), p["venta"] if p else None)
        f["indice_anio_anterior"] = p["indice"] if p else None


# ---------------------------------------------------------------------------
# Día del mes
# ---------------------------------------------------------------------------

def razones_del_mes(dias: list[tuple]) -> dict[date, float]:
    """Cada día de UN mes dividido por el promedio de su mismo día de la semana en ese mes. Pura."""
    por_w: dict[int, list[float]] = {}
    for d in dias:
        por_w.setdefault(d[0].weekday(), []).append(float(d[1]))
    medias = {w: sum(v) / len(v) for w, v in por_w.items()}
    return {d[0]: d[1] / medias[d[0].weekday()] for d in dias if medias[d[0].weekday()] > 0}


def por_dia_del_mes(dias_por_mes: dict[int, list[tuple]]) -> dict | None:
    """El índice de cada día del mes (1..31) y de cada tramo, promediado sobre los meses, con el rango entre meses.
    `dias_por_mes`: mes → sus días. None sin días. Pura."""
    if not dias_por_mes:
        return None
    por_dia: dict[int, list[float]] = {}
    por_tramo: dict[int, list[float]] = {}
    for _m, dias in sorted(dias_por_mes.items()):
        razon = razones_del_mes(dias)
        tramo_mes: dict[int, list[float]] = {}
        for f, x in razon.items():
            por_dia.setdefault(f.day, []).append(x)
            for k, (a, b) in enumerate(reglas.TRAMOS):
                if a <= f.day <= b:
                    tramo_mes.setdefault(k, []).append(x)
        for k, xs in tramo_mes.items():
            por_tramo.setdefault(k, []).append(sum(xs) / len(xs))

    def fila(xs: list[float]) -> dict:
        m, lo, hi = media_con_rango(xs)
        return {"indice": _r(100 * m), "desde": _r(100 * lo) if lo is not None else None,
                "hasta": _r(100 * hi) if hi is not None else None, "meses": len(xs)}
    return {"meses": len(dias_por_mes),
            "dias": [{"dia": d, **fila(xs)} for d, xs in sorted(por_dia.items())],
            "tramos": [{"dia_desde": a, "dia_hasta": b, "nombre": f"{a} al {b}" if b < 31 else f"{a} a fin de mes",
                        **fila(por_tramo.get(k, []))} for k, (a, b) in enumerate(reglas.TRAMOS)]}


# ---------------------------------------------------------------------------
# El bloque del mes
# ---------------------------------------------------------------------------

def _del_mes(dias: list[tuple]) -> dict[int, list[tuple]]:
    salida: dict[int, list[tuple]] = {}
    for d in dias:
        salida.setdefault(mes_abs(d[0]), []).append(d)
    return salida


def _canal_del_mes(canal_mes: dict[int, dict[str, tuple]], T: int) -> dict:
    ahora, antes = canal_mes.get(T) or {}, canal_mes.get(T - 12) or {}
    if not ahora:
        return reglas.aca_va(f"Acá va: la venta por canal de {nombre_mes(T)}.", "la venta por canal del mes",
                             COMO_CANAL)
    tot, tot_a = sum(x[0] for x in ahora.values()), sum(x[0] for x in antes.values())
    filas = []
    # Los 4 de siempre y, después, los que no son ninguno de ellos (cada canal una vez).
    for c in [*CANALES, *sorted((set(ahora) | set(antes)) - set(CANALES))]:
        if c not in ahora and c not in antes:
            continue
        v, va = (ahora.get(c) or (0,))[0], (antes.get(c) or (0,))[0]
        filas.append({"canal": c, "venta": v, "peso": _r(100 * v / tot) if tot > 0 else None,
                      "venta_anio_anterior": va if antes else None,
                      "peso_anio_anterior": _r(100 * va / tot_a) if antes and tot_a > 0 else None,
                      "variacion": variacion(v, va) if antes else None,
                      "clientes": (ahora.get(c) or (0, 0, 0, 0))[3]})
    return {"disponible": True, "venta": tot, "venta_anio_anterior": tot_a if antes else None,
            "anio_anterior": mes_txt(T - 12), "filas": filas}


def bloque(T: int, dias: list[tuple], dias_canal: list[tuple], canal_mes: dict[int, dict[str, tuple]]) -> dict:
    """El bloque «dias:AAAA-MM» del mes T (mes absoluto). `dias`: (fecha, venta, margen, compras, clientes) de los
    24 meses hasta T; `dias_canal`: (fecha, canal, venta, margen, compras), de los mismos meses; `canal_mes`: mes →
    canal → (venta, margen, compras, clientes) de T y T−12. Pura."""
    por_mes = _del_mes(dias)
    doce = [m for m in range(T - 11, T + 1)]
    con_dias = [m for m in doce if por_mes.get(m)]
    # Contra el año anterior, los mismos meses: cada mes con días que tiene su mismo mes del año anterior con días.
    pares = [m for m in con_dias if por_mes.get(m - 12)]
    faltan = [mes_txt(m) for m in doce if not por_mes.get(m)]
    salida: dict = {"v": 1, "version": reglas.VERSION, "mes": mes_txt(T), "sin_filtrar": True, "aviso": SIN_FILTRAR,
                    "reglas": REGLAS, "meses_con_dias": [mes_txt(m) for m in con_dias], "meses_sin_dias": faltan}
    # Día de la semana.
    if por_mes.get(T):
        mes = por_dia_de_semana(por_mes[T])
        _contra(mes, por_dia_de_semana(por_mes.get(T - 12, [])))
        doce_m = por_dia_de_semana([d for m in con_dias for d in por_mes[m]])
        antes_m = por_dia_de_semana([d for m in pares for d in por_mes[m - 12]])
        _contra(doce_m, antes_m, None if len(pares) == len(con_dias) else
                por_dia_de_semana([d for m in pares for d in por_mes[m]]))
        salida["semana"] = {
            "disponible": True, "mes": mes, "doce_meses": doce_m, "meses_en_doce": len(con_dias),
            "anio_anterior": {"mes": bool(por_mes.get(T - 12)), "doce_meses": len(pares),
                              "meses_comparados": [mes_txt(m) for m in pares]},
            "aviso": (None if not faltan else f"Los 12 meses son {len(con_dias)}: faltan los días de "
                      f"{', '.join(nombre_mes(m) for m in doce if not por_mes.get(m))[:300]}."),
        }
    else:
        salida["semana"] = {"disponible": False, **reglas.aca_va(
            f"Acá va: la venta de cada día de {nombre_mes(T)} (el archivo del mes no traía el día de cada compra).",
            f"la venta por día de {nombre_mes(T)}", COMO_DIAS)}
    # Día del mes.
    dm = por_dia_del_mes({m: por_mes[m] for m in con_dias})
    salida["dia_del_mes"] = ({"disponible": True, **dm} if dm else
                             {"disponible": False, **reglas.aca_va("Acá va: el día del mes (hace falta la venta de cada "
                                                                   "día de por lo menos un mes).",
                                                                   "la venta por día", COMO_DIAS)})
    # Canal.
    canal = {"mes": _canal_del_mes(canal_mes, T)}
    por_canal: dict[str, list[tuple]] = {}
    meses_canal = set()
    for f, c, v, mg, k in dias_canal:
        a = mes_abs(f)
        if T - 11 <= a <= T:
            por_canal.setdefault(c, []).append((f, v, mg, k, 0))
            meses_canal.add(a)
    if por_canal:
        canal["semana"] = {"disponible": True, "meses": len(meses_canal),
                           "canales": {c: (por_dia_de_semana(x) or {}).get("filas") for c, x in sorted(por_canal.items())},
                           "faltan": [mes_txt(m) for m in doce if m not in meses_canal and por_mes.get(m)]}
    else:
        canal["semana"] = {"disponible": False, **reglas.aca_va(
            "Acá va: el día de la semana de cada canal (los archivos cargados no traían la venta por día y canal).",
            "la venta por día y canal", COMO_CANAL)}
    salida["canal"] = canal
    # La venta de cada día del mes (la base y los eventos, en la API).
    if por_mes.get(T):
        salida["diaria"] = {"disponible": True,
                            "columnas": ["fecha", "dia_semana", "venta", "compras", "clientes", "margen"],
                            "filas": [[d[0].isoformat(), d[0].weekday(), d[1], d[3], d[4], d[2]]
                                      for d in sorted(por_mes[T], key=lambda x: x[0])]}
    else:
        salida["diaria"] = {"disponible": False, **reglas.aca_va(
            f"Acá va: la venta de cada día de {nombre_mes(T)}.", f"la venta por día de {nombre_mes(T)}", COMO_DIAS)}
    return salida
