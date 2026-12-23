"""Clientes VIP, etapa 5: lo puro, con casos armados donde el resultado se sabe de antemano. Los días
(vip_resumenes/dias.py), los escenarios del cierre del año (clientes_vip_escenarios.py), el blob de oportunidades
(vip_resumenes/oportunidad.py), lo que la API arma con eso (clientes_vip_etapa5.py), los textos de «Acá va» y la
validación de las cargas externas (clientes_vip_externos.py). Todos los datos son INVENTADOS."""
from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from app.services import clientes_vip_escenarios as esc
from app.services import clientes_vip_etapa5 as e5
from app.services import clientes_vip_externos as ext
from app.services.clientes_vip_reglas import sumar_meses
from app.services.vip_resumenes import dias as dias_
from app.services.vip_resumenes import oportunidad as op
from app.services.vip_resumenes import perfil as pf
from app.services.vip_resumenes import reglas


# ---------------------------------------------------------------------------
# Días
# ---------------------------------------------------------------------------

def test_la_t_de_student_y_el_rango_de_la_media():
    assert dias_.t975(1) == 12.706 and dias_.t975(10) == 2.228 and dias_.t975(30) == 2.042
    assert dias_.t975(60) == pytest.approx(2.0, abs=0.01) and dias_.t975(120) == pytest.approx(1.98, abs=0.01)
    # 2, 4, 6: media 4, desvío 2, error estándar 2/√3; t(2) = 4,303.
    m, lo, hi = dias_.media_con_rango([2.0, 4.0, 6.0])
    e = 4.303 * 2 / math.sqrt(3)
    assert m == 4 and lo == pytest.approx(4 - e) and hi == pytest.approx(4 + e)
    assert dias_.media_con_rango([5.0]) == (5.0, None, None) and dias_.media_con_rango([]) == (0.0, None, None)


def _dia(f: date, venta: int, compras: int = 10, clientes: int = 8) -> tuple:
    return (f, venta, venta // 5, compras, clientes)


def test_el_dia_de_la_semana_a_mano():
    # Dos semanas de noviembre 2026 (el 2 es lunes): los sábados venden el doble.
    dias = []
    for k in range(14):
        f = date(2026, 11, 2) + timedelta(days=k)
        dias.append(_dia(f, 2000 if f.weekday() == 5 else 1000 + 100 * (k // 7)))
    r = dias_.por_dia_de_semana(dias)
    total = sum(d[1] for d in dias) / 14
    sab = r["filas"][5]
    assert sab["dias"] == 2 and sab["venta"] == 2000 and sab["indice"] == round(100 * 2000 / total, 1)
    lun = r["filas"][0]
    # Lunes: 1000 y 1100, media 1050, desvío 70,71, error 50 × t(1) = 12,706 × 50.
    assert lun["venta"] == 1050 and lun["desde"] == round(1050 - 12.706 * 50) and lun["hasta"] == round(1050 + 12.706 * 50)
    assert lun["gasto_por_compra"] == round(2100 / 20) and lun["compras"] == 10.0 and lun["clientes"] == 8.0


def test_el_dia_del_mes_saca_el_dia_de_la_semana():
    # Un mes donde todos los días valen lo mismo para su día de la semana, salvo el 1 y el 2, que venden 50% más.
    mes = date(2026, 10, 1)
    dias = []
    for k in range(31):
        f = mes + timedelta(days=k)
        base = 3000 if f.weekday() >= 5 else 1000
        dias.append(_dia(f, int(base * (1.5 if f.day in (1, 2) else 1))))
    r = dias_.por_dia_del_mes({mes.year * 12 + mes.month - 1: dias})
    d1 = next(x for x in r["dias"] if x["dia"] == 1)
    d8 = next(x for x in r["dias"] if x["dia"] == 8)
    d10 = next(x for x in r["dias"] if x["dia"] == 10)
    # El 1 es jueves: los jueves del mes son el 1 (1500) y 8, 15, 22, 29 (1000): media 1100 → 1500/1100.
    assert d1["indice"] == round(100 * 1500 / 1100, 1)
    assert d8["indice"] == round(100 * 1000 / 1100, 1)
    assert d10["indice"] == 100.0                                  # el 10 es sábado: como todos los sábados
    tramo1 = r["tramos"][0]
    assert tramo1["nombre"] == "1 al 5" and tramo1["meses"] == 1 and r["tramos"][-1]["nombre"] == "26 a fin de mes"
    assert (tramo1["dia_desde"], tramo1["dia_hasta"]) == (1, 5) and tramo1["desde"] is None   # un mes: sin rango


def test_el_bloque_sin_venta_por_dia_dice_aca_va():
    T = 2026 * 12 + 10
    b = dias_.bloque(T, [], [], {})
    assert b["sin_filtrar"] and b["aviso"] == dias_.SIN_FILTRAR
    for clave in ("semana", "dia_del_mes", "diaria"):
        assert b[clave]["disponible"] is False
        assert b[clave]["quien"] == "Fidelidad" and b[clave]["aca_va"].startswith("Acá va")
        assert set(b[clave]) >= {"aca_va", "falta", "quien", "como"}
    assert b["canal"]["mes"]["quien"] == "Fidelidad" and b["canal"]["semana"]["disponible"] is False
    assert len(b["meses_sin_dias"]) == 12


def test_el_bloque_con_dias_y_canal():
    T = 2026 * 12 + 10   # noviembre 2026
    dias, canal = [], []
    for k in range(30):
        f = date(2026, 11, 1) + timedelta(days=k)
        dias.append(_dia(f, 1000 + k))
        canal.append((f, "Tienda Inglesa", 700 + k, 140, 7))
        canal.append((f, "E-commerce", 300, 60, 3))
    canal_mes = {T: {"Tienda Inglesa": (21_435, 4_000, 210, 20), "E-commerce": (9_000, 1_800, 90, 9)},
                 T - 12: {"Tienda Inglesa": (20_000, 3_900, 200, 19), "E-commerce": (6_000, 1_200, 60, 6)}}
    b = dias_.bloque(T, dias, canal, canal_mes)
    assert b["semana"]["disponible"] and b["semana"]["mes"]["dias"] == 30
    assert b["diaria"]["filas"][0] == ["2026-11-01", 6, 1000, 10, 8, 200]
    m = b["canal"]["mes"]
    assert m["venta"] == 30_435 and m["filas"][1]["canal"] == "E-commerce" and m["filas"][1]["variacion"] == 50.0
    assert m["filas"][0]["peso"] == round(100 * 21_435 / 30_435, 1)
    assert set(b["canal"]["semana"]["canales"]) == {"Tienda Inglesa", "E-commerce"}
    assert b["semana"]["aviso"].startswith("Los 12 meses son 1")


def test_el_canal_del_mes_va_una_vez_por_canal():
    # Revisión: `set(ahora) | set(antes) - set(CANALES)` repetía los canales del mes (el peso sumaba 200%).
    T = 2026 * 12 + 10
    canal_mes = {T: {"Tienda Inglesa": (21_435, 4_000, 210, 20), "E-commerce": (9_000, 1_800, 90, 9),
                     "Otro canal": (100, 10, 1, 1)},
                 T - 12: {"Tienda Inglesa": (20_000, 3_900, 200, 19), "E-commerce": (6_000, 1_200, 60, 6)}}
    m = dias_._canal_del_mes(canal_mes, T)
    nombres = [f["canal"] for f in m["filas"]]
    assert nombres == ["Tienda Inglesa", "E-commerce", "Otro canal"]
    assert sum(f["peso"] for f in m["filas"]) == pytest.approx(100, abs=0.2)


def test_el_dia_de_la_semana_de_12_meses_compara_los_mismos_meses():
    # Revisión: ahora solo noviembre 2026 tiene días (a $1.000 por día); el año anterior, noviembre 2025 a $1.000 y
    # junio 2025 a $500 (alguien lo recargó). Noviembre contra noviembre: 0%, no +38,5%.
    T = 2026 * 12 + 10
    dias = [_dia(date(2026, 11, 1) + timedelta(days=k), 1000) for k in range(30)]
    dias += [_dia(date(2025, 11, 1) + timedelta(days=k), 1000) for k in range(30)]
    dias += [_dia(date(2025, 6, 1) + timedelta(days=k), 500) for k in range(30)]
    b = dias_.bloque(T, dias, [], {})
    doce = b["semana"]["doce_meses"]
    for f in doce["filas"]:
        assert f["variacion"] == 0.0 and f["venta_anio_anterior"] == 1000
    assert b["semana"]["anio_anterior"]["doce_meses"] == 1
    assert b["semana"]["anio_anterior"]["meses_comparados"] == ["2026-11"]
    # Con un mes de ahora sin su pareja (octubre 2026 sin octubre 2025), la variación es solo de noviembre.
    dias += [_dia(date(2026, 10, 1) + timedelta(days=k), 3000) for k in range(31)]
    b = dias_.bloque(T, dias, [], {})
    for f in b["semana"]["doce_meses"]["filas"]:
        assert f["variacion"] == 0.0


# ---------------------------------------------------------------------------
# Escenarios
# ---------------------------------------------------------------------------

def _serie(desde: date, meses: int, base: float = 1_000_000, crece: float = 0.10) -> dict[date, int]:
    """Una serie inventada: cada mes = base × (1 + crece) por año, con una estacionalidad fija."""
    salida = {}
    for k in range(meses):
        m = sumar_meses(desde, k)
        salida[m] = round(base * (1 + crece) ** (k / 12) * (1 + 0.1 * math.sin(m.month)))
    return salida


def test_el_cierre_sin_acciones_a_mano():
    serie = _serie(date(2025, 1, 1), 22)            # enero 2025 a octubre 2026
    ultimo = date(2026, 10, 1)
    r = esc.escenarios(serie, ultimo, None, None, [])
    assert r["anio"] == 2026 and r["ultimo_mes"] == "2026-10"
    tend = sum(serie[sumar_meses(ultimo, -k)] for k in range(3)) / sum(serie[sumar_meses(ultimo, -12 - k)] for k in range(3))
    assert r["tendencia"] == round(tend, 4)
    nov, dic = r["meses"][10], r["meses"][11]
    assert nov["fuente"] == "año anterior × tendencia" and nov["sin_acciones"] == round(serie[date(2025, 11, 1)] * tend)
    assert dic["sin_acciones"] == round(serie[date(2025, 12, 1)] * tend)
    real = sum(serie[date(2026, m, 1)] for m in range(1, 11))
    s = r["sin_acciones"]
    assert s["real"] == real and s["meses_reales"] == 10 and s["meses_proyectados"] == 2
    e1, _n = esc.error_medio(serie, ultimo, 1)
    distancias = esc.errores_por_distancia(serie, ultimo, 12)
    e2 = distancias[1]["error"]
    proy = serie[date(2025, 11, 1)] * tend + serie[date(2025, 12, 1)] * tend
    margen = serie[date(2025, 11, 1)] * tend * distancias[0]["error"] + serie[date(2025, 12, 1)] * tend * e2
    assert s["total"] == round(real + proy) and s["desde"] == round(real + proy - margen)
    assert r["error_medio_pct"] == round(100 * distancias[0]["error"], 1) and e2 >= distancias[0]["error"]
    # Sin acciones medidas, lo dice.
    assert r["con_acciones"] is None and r["acciones"]["aviso"] == esc.SIN_ACCIONES


def test_la_prediccion_de_valentina_manda_en_el_mes_siguiente():
    serie = _serie(date(2025, 1, 1), 22)
    r = esc.escenarios(serie, date(2026, 10, 1), {"mes": "2026-11", "venta": 1_234_567}, None, [])
    assert r["meses"][10]["fuente"] == "Valentina" and r["meses"][10]["sin_acciones"] == 1_234_567
    # Una predicción de otro mes no cuenta.
    r = esc.escenarios(serie, date(2026, 10, 1), {"mes": "2026-09", "venta": 1}, None, [])
    assert r["meses"][10]["fuente"] == "año anterior × tendencia"


def test_el_cierre_usa_la_prediccion_de_la_tarjeta_con_su_rango():
    # La prueba de Fidelidad (23/12/2026): la tarjeta Predicción decía diciembre $ 38,6 M (37,5 a 39,8) y el cierre, en
    # la misma tarjeta, usaba $ 38,5 M (37,3 a 39,6). Ahora el mes siguiente es el de la tarjeta, con su rango.
    serie = _serie(date(2025, 1, 1), 22)
    ultimo = date(2026, 10, 1)
    pred = {"mes": "2026-11", "venta": 1_000_000, "desde": 950_000, "hasta": 1_050_000,
            "fuente": "cálculo rápido de la plataforma"}
    r = esc.escenarios(serie, ultimo, pred, None, [])
    nov = r["meses"][10]
    assert nov["sin_acciones"] == 1_000_000 and (nov["desde"], nov["hasta"]) == (950_000, 1_050_000)
    assert nov["fuente"] == "cálculo rápido de la plataforma" and nov["error_pct"] == 5.0


def test_el_cierre_con_acciones_es_efecto_por_alcance_por_mes():
    serie = _serie(date(2025, 1, 1), 22)
    ultimo = date(2026, 10, 1)
    acciones = [{"estado": "medida", "desde": "2026-09-03", "recibieron": 600, "grupo": {"tipo": "riesgo"}},
                {"estado": "esperando", "desde": "2026-06-01", "recibieron": 600, "grupo": {"tipo": "frecuencia"}},
                {"estado": "anulada", "desde": "2026-10-01", "recibieron": 9_999, "grupo": {"tipo": "riesgo"}},
                {"estado": "medida", "desde": "2025-12-01", "recibieron": 9_999, "grupo": {"tipo": "riesgo"}}]
    rend = {"todas": {"efecto": 500.0, "desde": 100.0, "hasta": 900.0, "acciones": 2},
            "por_tipo": {"riesgo": {"efecto": 600.0, "desde": 200.0, "hasta": 1000.0, "acciones": 1}}, "medidas": 2}
    r = esc.escenarios(serie, ultimo, None, rend, acciones)
    # 1.200 clientes en los últimos 6 meses (la anulada y la de hace más de 6 meses no cuentan) ÷ 6 = 200 por mes.
    assert r["acciones"]["clientes_por_mes"] == 200 and r["acciones"]["meses"] == 2
    assert r["acciones"]["suma"] == 500 * 200 * 2 and r["acciones"]["suma_desde"] == 100 * 200 * 2
    assert r["con_acciones"]["total"] == r["sin_acciones"]["total"] + 200_000
    assert r["meses"][10]["con_acciones"] == r["meses"][10]["sin_acciones"] + 100_000
    riesgo = r["acciones"]["por_tipo"][0]
    assert riesgo["tipo"] == "riesgo" and riesgo["clientes_por_mes"] == 100 and riesgo["suma"] == 600 * 100 * 2
    # Con el alcance elegido.
    r = esc.escenarios(serie, ultimo, None, rend, acciones, alcance=1_000)
    assert r["acciones"]["alcance_elegido"] and r["acciones"]["suma"] == 500 * 1_000 * 2


def _serie_con_ruido(desde: date, meses: int, semilla: int = 4) -> dict[date, int]:
    import random
    rnd = random.Random(semilla)
    salida, nivel = {}, 1_000_000.0
    for k in range(meses):
        m = sumar_meses(desde, k)
        nivel *= 1 + rnd.uniform(-0.04, 0.06)          # una tendencia que cambia mes a mes
        salida[m] = round(nivel * (1 + 0.1 * math.sin(m.month)))
    return salida


def test_el_rango_crece_con_la_distancia():
    # Revisión: todo 2027 se proyectaba con la tendencia de oct-dic 2026 y la banda era el error a 1 mes también para
    # diciembre 2027. Ahora cada mes lleva el error de proyectar a su distancia (y nunca baja al alejarse).
    serie = _serie_con_ruido(date(2025, 1, 1), 24)
    r = esc.escenarios(serie, date(2026, 12, 1), None, None, [])
    anchos = [(f["hasta"] - f["sin_acciones"]) / f["sin_acciones"] for f in r["meses"]]
    assert all(b >= a - 1e-3 for a, b in zip(anchos, anchos[1:]))
    assert anchos[11] > anchos[0] * 1.1
    d = r["error_por_distancia"]
    assert [x["meses"] for x in d] == list(range(1, 13)) and d[0]["medido"] and not d[11]["medido"]
    assert r["meses"][11]["distancia"] == 12 and r["meses"][0]["distancia"] == 1
    # A mano: el error a 3 meses es el promedio de |proyectado − real| ÷ real proyectando a 3 meses.
    errores = []
    for mes, real in serie.items():
        p = esc.por_anio_anterior(serie, mes, 3)
        if p:
            errores.append(abs(p - real) / real)
    assert d[2]["probados"] == len(errores)
    assert d[2]["error_pct"] == round(100 * max(esc.ERROR_MIN, sum(errores) / len(errores), d[1]["error_pct"] / 100), 1)


def test_sin_acciones_no_trae_las_acciones_de_la_tendencia():
    # Revisión: la tendencia de los últimos 3 meses ya traía el efecto de las acciones de esos meses y «con acciones»
    # lo sumaba otra vez. Ahora sale de la venta antes de comparar.
    serie = _serie(date(2025, 1, 1), 22)
    ultimo = date(2026, 10, 1)
    acciones = [{"estado": "medida", "desde": "2026-09-03", "recibieron": 600, "grupo": {"tipo": "riesgo"}},
                {"estado": "medida", "desde": "2026-10-05", "recibieron": 400, "grupo": {"tipo": "riesgo"}}]
    rend = {"todas": {"efecto": 500.0, "desde": 100.0, "hasta": 900.0, "acciones": 2}, "por_tipo": {}, "medidas": 2}
    r = esc.escenarios(serie, ultimo, None, rend, acciones)
    ahora = sum(serie[sumar_meses(ultimo, -k)] for k in range(3))
    antes = sum(serie[sumar_meses(ultimo, -12 - k)] for k in range(3))
    assert r["tendencia_con_acciones"] == round(ahora / antes, 4)
    assert r["tendencia"] == round((ahora - 500 * 1000) / antes, 4)
    assert r["acciones_en_la_tendencia"]["clientes"] == 1000 and r["acciones_en_la_tendencia"]["venta_sacada"] == 500_000
    nov = r["meses"][10]
    assert nov["sin_acciones"] == round(serie[date(2025, 11, 1)] * (ahora - 500_000) / antes)
    # «Con acciones» suma el efecto una sola vez: sin acciones + efecto × clientes por mes.
    assert nov["con_acciones"] == nov["sin_acciones"] + round(500 * 1000 / 6)
    # Sin acciones medidas no se puede sacar: se avisa.
    r = esc.escenarios(serie, ultimo, None, None, acciones)
    assert r["tendencia"] == round(ahora / antes, 4) and "ninguna medida" in r["acciones_en_la_tendencia"]["aviso"]


def test_un_año_nuevo_es_todo_proyectado_y_sin_datos_no_se_suma():
    serie = _serie(date(2025, 1, 1), 24)            # hasta diciembre 2026: el año es 2027
    r = esc.escenarios(serie, date(2026, 12, 1), None, None, [])
    assert r["anio"] == 2027 and r["sin_acciones"]["meses_reales"] == 0 and r["sin_acciones"]["meses_proyectados"] == 12
    corta = {m: v for m, v in serie.items() if m >= date(2026, 3, 1)}
    r = esc.escenarios(corta, date(2026, 12, 1), None, None, [])
    assert r["sin_acciones"] is None and r["aviso"].startswith("Falta con qué proyectar")


# ---------------------------------------------------------------------------
# El blob de oportunidades y lo que la API arma con él
# ---------------------------------------------------------------------------

def _blob(ids=(11, 22, 33, 44), conf=(60, 0, 30, 10), sin_prueba: bool = False) -> bytes:
    cal = {t: {"n": 100, "compraron": 30, "tasa": 0.3, "desde_ic": 0.22, "hasta_ic": 0.4, "sin_prueba": False,
               "bandas": [{"banda": f"b{j}", "n": 50, "compraron": 15, "tasa": 0.3, "desde_ic": 0.2, "hasta_ic": 0.43,
                           "usa_tipo": False} for j in range(5)]} for t in op.TIPOS}
    meta = {"mes": "2026-11", "huella": "inventada", "categorias": [["VINOS", "Vinos", "x"], ["QUESOS", "Quesos", "x"]],
            "subcategorias": [[0, "TINTOS", "Tintos"], [1, "DUROS", "Duros"]],
            "productos": [["111", "Tinto de la casa"], None], "calibracion": cal, "sin_prueba": sin_prueba,
            "bandas": {"volver": ["3 de 9", "4 o 5", "6 o 7", "8", "9"]}, "tasas_puente": [[0, 1, 0.25]]}
    cols = {"ids": list(ids), "o1_cat": [1, -1, 1, 1], "o1_sub": [1, -1, 1, -1], "o1_tipo": [0, op.SIN, 1, 2],
            "o1_banda": [2, op.SIN, 0, 1], "o1_conf": list(conf), "o1_valor": [1000, 0, 500, 300],
            "o1_puente": [-1, -1, 0, -1],
            "o2_cat": [0, -1, -1, -1], "o2_sub": [0, -1, -1, -1], "o2_tipo": [2, op.SIN, op.SIN, op.SIN],
            "o2_banda": [0, op.SIN, op.SIN, op.SIN], "o2_conf": [20, 0, 0, 0], "o2_valor": [200, 0, 0, 0],
            "o2_puente": [-1, -1, -1, -1], "brecha": [700, 0, 0, 0], "techo75": [5000, 0, 3000, 2000],
            "techo90": [8000, 0, 4000, 2500], "gasto": [4000, 100, 3500, 1000]}
    menos = {"m_pos": [0, 0], "m_cat": [1, 0], "m_brecha": [600, 100], "m_pc": [70, 50]}
    return op.armar(meta, cols, menos)


def test_el_blob_va_y_vuelve():
    o = op.leer(_blob())
    assert len(o) == 4 and o.mes == "2026-11" and o.posicion(33) == 2 and o.posicion(34) is None
    ofs = o.ofertas(0)
    assert [x["tipo"] for x in ofs] == ["compra_de_menos", "volver"]
    assert ofs[0]["confianza"]["tasa"] == 0.6 and ofs[0]["confianza"]["desde"] == 0.2
    assert ofs[0]["subcategoria"] == {"clave": "DUROS", "nombre": "Duros", "producto": None}
    assert o.ofertas(1) == [] and o.subcategoria(0)["producto"] == {"sku": "111", "nombre": "Tinto de la casa"}
    assert o.menos_de([0]) == [(1, 600, 70), (0, 100, 50)] and o.menos_de([1, 2]) == []
    with pytest.raises(pf.FormatoDesconocido):
        op.leer(pf.empaquetar({"tipo": "perfil"}, [("ids", "q", [1])]))
    with pytest.raises(ValueError):
        op.armar({}, {**{k: [0] for k, _t in op.COLUMNAS}, "ids": [1, 2]}, {k: [] for k, _t in op.COLUMNAS_MENOS})


def test_wilson_y_los_niveles_de_confianza():
    p, lo, hi = op.wilson(5, 10)
    assert p == 0.5 and lo == pytest.approx(0.2366, abs=1e-4) and hi == pytest.approx(0.7634, abs=1e-4)
    assert op.wilson(0, 0) == (None, None, None)
    assert op.nivel(0.4) == "Alta" and op.nivel(0.39) == "Media" and op.nivel(0.2) == "Media" and op.nivel(0.1) == "Baja"
    assert op.nivel(None) is None


def test_las_ofertas_de_un_grupo_y_el_porque():
    o = op.leer(_blob())
    a = e5.agregar_ofertas(o, [0, 1, 2, 3])
    assert a["clientes"] == 4 and a["con_oferta"] == 3 and a["por_tipo"] == {"compra_de_menos": 1, "puente": 1, "volver": 2}
    quesos = next(c for c in a["categorias"] if c["clave"] == "QUESOS")
    # Quesos: el 11 (0,6 × 1.000), el 33 (0,3 × 500, por el puente) y el 44 (0,1 × 300). El valor es lo que sumarían
    # por mes si la compran; «sin oferta», lo que se espera que pase sin ofrecer nada (confianza × valor).
    assert quesos["valor_mensual"] == 1000 + 500 + 300
    assert quesos["sin_oferta"] == round(0.6 * 1000 + 0.3 * 500 + 0.1 * 300)
    assert quesos["sin_oferta_desde"] == round(0.2 * 1000 + 0.2 * 500 + 0.2 * 300)
    assert quesos["como_primera"] == 3 and quesos["confianza_media"] == 33.3 and quesos["nivel"] == "Media"
    assert quesos["clientes"] == 3 and quesos["sin_medir"] == 0 and "esperado" not in quesos
    assert a["sin_oferta"] == sum(c["sin_oferta"] for c in a["categorias"]) and "NO lo que suma" in a["regla_valor"]
    assert e5.por_que(o.ofertas(2)[0], o, 2) == ("Compró Tintos el mes pasado: de los que la compran, el 25.0% empieza "
                                                  "con Quesos en los 3 meses siguientes (sus parecidos gastan $ 500 por "
                                                  "mes en Quesos).")
    assert e5.por_que(o.ofertas(0)[0], o, 0).startswith("Compra Quesos el 70% de sus parecidos")
    assert "le faltan unos $ 1.000 por mes" in e5.por_que(o.ofertas(0)[0], o, 0)
    assert "(4 o 5)" in e5.por_que(o.ofertas(3)[0], o, 3)


def _blob_dos_puentes() -> bytes:
    """Un cliente con sus dos ofertas del tipo «puente», cada una con su puente (Tintos → Quesos y Duros → Vinos), y
    otro con dos ofertas «volver»."""
    cal = {t: {"n": 100, "compraron": 30, "tasa": 0.3, "desde_ic": 0.22, "hasta_ic": 0.4, "sin_prueba": False,
               "bandas": [{"banda": f"b{j}", "n": 50, "compraron": 15, "tasa": 0.3, "desde_ic": 0.2, "hasta_ic": 0.43,
                           "usa_tipo": False} for j in range(5)]} for t in op.TIPOS}
    meta = {"mes": "2026-11", "huella": "inventada", "categorias": [["VINOS", "Vinos", "x"], ["QUESOS", "Quesos", "x"]],
            "subcategorias": [[0, "TINTOS", "Tintos"], [1, "DUROS", "Duros"]], "productos": [None, None],
            "calibracion": cal, "sin_prueba": False, "bandas": {"volver": ["3 de 9", "4 o 5", "6 o 7", "8", "9"]},
            "tasas_puente": [[0, 1, 0.25], [1, 0, 0.4]]}
    cols = {"ids": [11, 22], "o1_cat": [1, 1], "o1_sub": [-1, -1], "o1_tipo": [1, 2], "o1_banda": [0, 0],
            "o1_conf": [30, 30], "o1_valor": [500, 400], "o1_puente": [0, -1],
            "o2_cat": [0, 0], "o2_sub": [-1, -1], "o2_tipo": [1, 2], "o2_banda": [0, 0], "o2_conf": [30, 30],
            "o2_valor": [300, 200], "o2_puente": [1, -1], "brecha": [0, 0], "techo75": [0, 0], "techo90": [0, 0],
            "gasto": [1000, 1000]}
    return op.armar(meta, cols, {"m_pos": [], "m_cat": [], "m_brecha": [], "m_pc": []})


def test_dos_ofertas_puente_cada_una_con_su_puente():
    # La prueba de Fidelidad (23/12/2026): con las dos ofertas «puente», la segunda se explicaba con el puente de la
    # primera («Compró AGUAS…, que suele venir antes de empezar con TEXTIL»).
    o = op.leer(_blob_dos_puentes())
    a, b = o.ofertas(0)
    assert (a["puente_sub"], b["puente_sub"]) == (0, 1)
    assert e5.por_que(a, o, 0).startswith("Compró Tintos el mes pasado") and "con Quesos" in e5.por_que(a, o, 0)
    assert e5.por_que(b, o, 0).startswith("Compró Duros el mes pasado") and "el 40.0% empieza con Vinos" in e5.por_que(b, o, 0)
    assert all(x["puente_sub"] == -1 for x in o.ofertas(1))


def test_un_blob_de_antes_con_un_solo_puente_se_sigue_leyendo():
    # Hasta que el trabajo lo rearma, el blob v1 (una columna «puente» por cliente) se lee como antes.
    meta, cols = pf.desempaquetar(_blob_dos_puentes())
    viejo = [(n, t_) for n, t_ in op.COLUMNAS if n not in ("o1_puente", "o2_puente")]
    salida = [(n, t_, pf._bytes(list(cols[n] if n != "puente" else cols["o1_puente"]), t_)[0]) for n, t_ in
              viejo[:13] + [("puente", "h")] + viejo[13:]]
    salida += [(n, t_, pf._bytes(list(cols[n]), t_)[0]) for n, t_ in op.COLUMNAS_MENOS]
    o = op.leer(pf.empaquetar({**meta, "v": 1}, salida))
    assert [x["puente_sub"] for x in o.ofertas(0)] == [0, 0]


def test_por_tipo_se_cuentan_clientes_no_ofertas():
    # La prueba de Fidelidad: «2.055 clientes» y abajo «Volver 2.210». Un cliente con sus dos ofertas del mismo tipo
    # cuenta una vez en ese tipo; ningún tipo pasa el total.
    o = op.leer(_blob_dos_puentes())
    a = e5.agregar_ofertas(o, [0, 1])
    assert a["con_oferta"] == 2 and a["por_tipo"] == {"compra_de_menos": 0, "puente": 1, "volver": 1}
    assert all(n <= a["con_oferta"] for n in a["por_tipo"].values())


def test_sin_la_prueba_hacia_atras_la_confianza_no_esta_medida():
    # Revisión: sin la prueba hacia atrás, la «confianza» era el número crudo (la parte de los parecidos, ≥ 50% por
    # construcción) y salía «Alta». Ahora no hay probabilidad medida: tasa None, sin nivel y fuera de «sin oferta».
    o = op.leer(_blob(sin_prueba=True))
    for i in range(len(o)):
        for of in o.ofertas(i):
            assert of["confianza"]["tasa"] is None and not of["confianza"]["medida"] and of["confianza"]["sin_prueba"]
            assert op.nivel(of["confianza"]["tasa"]) is None
    a = e5.agregar_ofertas(o, [0, 1, 2, 3])
    assert a["sin_oferta"] is None and a["sin_medir"] == 4 and a["valor_mensual"] == 2000
    assert all(c["nivel"] is None and c["confianza_media"] is None for c in a["categorias"])
    # Con la prueba, una oferta de un tipo que no tuvo casos tampoco está medida (SIN_MEDIR en el blob).
    o = op.leer(_blob(conf=(op.SIN_MEDIR, 0, 30, 10)))
    assert o.ofertas(0)[0]["confianza"]["tasa"] is None and o.ofertas(2)[0]["confianza"]["tasa"] == 0.3


def test_las_celdas_de_menos_de_10_clientes_van_sin_montos():
    filas = [{"categoria": "A", "clientes": 30, "brecha": 900, "desde": 800, "hasta": 1000},
             {"categoria": "B", "clientes": 4, "brecha": 50, "desde": 40, "hasta": 60}]
    x = e5.tapar_compran_de_menos({"filas": filas, "total": 950, "desde": 840, "hasta": 1060, "clientes": 34})
    assert x["filas"][1] == {"categoria": "B", "clientes": 4, "brecha": None, "desde": None, "hasta": None,
                             "pocos_clientes": True}
    # El total, de las que se ven (si no, la que falta sale restando).
    assert x["total"] == 900 and x["desde"] == 800 and x["aviso_pocos"] and filas[1]["brecha"] == 50
    j = e5.tapar_en_juego({"filas": [{"estado": "Estable", "clientes": 4, "gasto_mensual": 55_294, "venta_en_juego": 900},
                                     {"estado": "Creciendo", "clientes": 40, "gasto_mensual": 9, "venta_en_juego": 100}],
                           "total": 1000})
    assert j["filas"][0]["gasto_mensual"] is None and j["filas"][0]["venta_en_juego"] is None and j["total"] == 100
    of = e5.tapar_ofertas({"categorias": [{"categoria": "Q", "como_primera": 1, "como_segunda": 0, "clientes": 1,
                                           "valor_mensual": 974, "sin_oferta": 397, "sin_oferta_desde": 1,
                                           "sin_oferta_hasta": 2}],
                           "subcategorias": [{"subcategoria": "D", "clientes": 1, "valor_mensual": 974}],
                           "valor_mensual": 974, "sin_oferta": 397})
    assert of["categorias"][0]["sin_oferta"] is None and of["subcategorias"][0]["valor_mensual"] is None
    assert of["valor_mensual"] is None and of["sin_oferta"] is None
    m = e5.tapar_matriz({"clientes": [[3, 40], [0, 12]], "delta_venta": [[-900, 5000], [0, 70]]})
    assert m["delta_venta"] == [[None, 5000], [0, 70]]
    p = e5.tapar_primeras([{"categoria": "A", "entradas": 3, "gasto_primer_mes": 1200},
                           {"categoria": "B", "entradas": 30, "gasto_primer_mes": 900}])
    assert p[0]["gasto_primer_mes"] is None and p[1]["gasto_primer_mes"] == 900


def _perfil_de(n: int, semilla: int = 3) -> pf.Perfil:
    import random
    rnd = random.Random(semilla)
    ids = sorted(rnd.sample(range(5_000_000, 6_000_000), n))
    return pf.leer_perfil(pf.armar_perfil("2026-11", ["Carrasco", "Pocitos", "Centro"], True, {
        "ids": ids, "sucursal": [rnd.choice([-1, 0, 1, 2]) for _ in ids], "canal": [rnd.choice([0, 1, 2]) for _ in ids],
        "estado": [rnd.randrange(7) for _ in ids], "quintil": [rnd.randrange(6) for _ in ids],
        "tipo": [rnd.randrange(len(reglas.TIPOS)) for _ in ids], "online": [0] * n,
        "venta_12m": [rnd.randrange(10_000, 900_000) for _ in ids]}))


def test_los_segmentos_de_la_billetera_son_los_de_comparar_cliente_por_cliente():
    # Revisión: cada fila del archivo recorría todos los clientes con dos _slug por par (1,5 s con 46 segmentos y
    # 10.000 clientes). Ahora se agrupa una vez por código; da lo mismo que comparar uno por uno.
    perfil = _perfil_de(500)
    sel = list(range(0, 500, 2))
    gasto = lambda i: perfil.venta_12m[i] / 12  # noqa: E731
    g = e5.grupos_por_segmento(perfil, sel, gasto)
    segmentos = [("quintil", "q5"), ("quintil", "Q1"), ("canal", "ECOMMERCE"), ("canal", "Salón"), ("tipo", reglas.TIPOS[0]),
                 ("estado", "En riesgo"), ("sucursal", "pocitos"), ("todos", "Todos"), ("quintil", "Sin compras en 12 meses")]
    for d, v in segmentos:
        a_mano = [i for i in sel if d == "todos" or e5._coincide(d, v, e5._valor_de(perfil, i, d))]
        x = (g.get(d) or {}).get(e5._clave_segmento(d, v)) or [0, 0.0]
        assert x[0] == len(a_mano), (d, v)
        assert x[1] == pytest.approx(sum(gasto(i) for i in a_mano)), (d, v)


def test_el_margen_de_una_categoria_es_su_cascada():
    # Revisión: con &categoria=, los efectos y el total eran los del mes entero.
    comp = {"disponible": True, "mes": "2025-11", "total": 1000, "efectos": [{"efecto": "precio", "pesos": 700}],
            "indice_cantidades": {"laspeyres": 1.1}, "cobertura_pct": 99.0, "saltos_de_precio": {"cantidad": 3},
            "por_precio": [["1", "a", "VINOS", 5], ["2", "b", "QUESOS", 9]], "por_costo": [],
            "categorias": [{"categoria": "VINOS", "total": 120, "precio": 100, "costo": -30, "volumen": 40, "mezcla": 5,
                            "nuevos": 10, "dejados": -5, "sin_unidades": 0, "margen": 600, "margen_antes": 480}]}
    c = e5.margen_de_una_categoria(comp, comp["categorias"][0])
    assert c["total"] == 120 and sum(e["pesos"] for e in c["efectos"]) == 120
    assert [e["efecto"] for e in c["efectos"]] == list(e5.EFECTOS) and c["por_precio"] == [["1", "a", "VINOS", 5]]
    assert "indice_cantidades" not in c and "saltos_de_precio" not in c and "cobertura_pct" not in c


def test_compran_de_menos_y_techo_de_un_grupo():
    o = op.leer(_blob())
    m = e5.compran_de_menos_del_grupo(o, [0, 2])
    assert [f["clave"] for f in m["filas"]] == ["QUESOS", "VINOS"] and m["total"] == 700
    _p, lo, hi = op.wilson(21, 30)
    assert m["filas"][0]["desde"] == round(600 / 0.7 * lo) and m["filas"][0]["hasta"] == round(600 / 0.7 * hi)
    t = e5.techo_del_grupo(o, [0, 1, 2])
    assert t == {"estimacion": True, "clientes": 2, "gasto": 7600, "podrian_75": 1000 + 0, "podrian_90": 4000 + 500}


def test_las_posiciones_del_grupo_en_el_blob():
    o = op.leer(_blob())
    perfil = pf.leer_perfil(pf.armar_perfil("2026-11", ["S"], True, {
        "ids": [11, 22, 33, 44], "sucursal": [0] * 4, "canal": [0] * 4, "estado": [0] * 4, "quintil": [1] * 4,
        "tipo": [0] * 4, "online": [0] * 4, "venta_12m": [0] * 4}))
    assert e5.posiciones_en_el_blob(o, perfil, [1, 3]) == [1, 3]
    otro = pf.leer_perfil(pf.armar_perfil("2026-11", ["S"], True, {
        "ids": [5, 22, 44], "sucursal": [0] * 3, "canal": [0] * 3, "estado": [0] * 3, "quintil": [1] * 3,
        "tipo": [0] * 3, "online": [0] * 3, "venta_12m": [0] * 3}))
    assert e5.posiciones_en_el_blob(o, otro, [0, 1, 2]) == [1, 3]


def test_los_eventos_sobre_la_venta_diaria():
    mes = date(2026, 11, 1)
    filas = [[(mes + timedelta(days=k)).isoformat(), (mes + timedelta(days=k)).weekday(), 1000, 10, 9, 200]
             for k in range(30)]
    filas[9][2] = 1500    # el 10 (martes) con evento vende más
    b = {"diaria": {"disponible": True, "columnas": ["fecha", "dia_semana", "venta", "compras", "clientes", "margen"],
                    "filas": filas}}
    barras = [("ACTIVIDADES TACTICAS", "FyV 30%", date(2026, 11, 10), date(2026, 11, 10))]
    r = e5.eventos_sobre_la_venta(b, barras, mes)
    dia10 = r["diaria"]["filas"][9]
    assert dia10[6] == 1000 and dia10[7] == 50.0 and dia10[8] == ["FyV 30%"]
    assert r["diaria"]["filas"][0][8] == [] and r["diaria"]["dias_sin_evento"] == 29
    ev_ = r["eventos"]["grupos"][0]["eventos"][0]
    assert ev_["medicion"]["variacion"] == 50.0 and "_dias" not in ev_ and r["eventos"]["estimacion"]


def test_lo_que_lee_valentina_no_lleva_listas_de_articulos():
    datos = {"mes": "2026-11", "contra": "anio_anterior", "comparacion": {
        "disponible": True, "total": 5, "por_precio": [["sku"]], "por_costo": [], "saltos_de_precio": {}}}
    r = e5.resumen_de("margen", datos)
    assert r["total"] == 5 and "por_precio" not in r and "por_costo" not in r
    assert e5.resumen_de("ofertas", {"grupo_chico": True, "clientes": 3}) == {"grupo_chico": True, "clientes": 3}
    assert e5.resumen_de("dias", {"no_esta": "se está armando"}) == {"no_esta": "se está armando"}


def test_aca_va_dice_que_falta_quien_y_como():
    x = reglas.aca_va("Acá va: algo.", "el dato", "dónde se sube")
    assert x == {"aca_va": "Acá va: algo.", "falta": "el dato", "quien": "Fidelidad", "como": "dónde se sube"}
    assert reglas.VERSION >= 4 and reglas.huella_de_la_etapa5()


# ---------------------------------------------------------------------------
# Las cargas externas, validadas
# ---------------------------------------------------------------------------

def test_las_filas_de_costos_y_de_billetera():
    meses = {"2026-10", "2026-11"}
    assert ext.fila_de_costo(["  123 ", "2026-11-15", "45.5"], meses) == ("123", "2026-11", 45.5)
    for malo, motivo in ((["1", "2026-09", 1], "no es de esta carga"), (["1", "2026-11", -1], "negativo"),
                         (["a;b", "2026-11", 1], "no sirve"), (["1", "nov", 1], "no es AAAA-MM"),
                         (["1", "2026-11", "x"], "no es un número"), (["1", "2026-11"], "3 datos")):
        with pytest.raises(ext.NoSePuede, match=motivo):
            ext.fila_de_costo(malo, meses)
    assert ext.fila_de_billetera_cliente([77, 1500.4], {"2026-11"}) == (77, "2026-11", 1500)
    with pytest.raises(ext.NoSePuede, match="cada fila lleva el suyo"):
        ext.fila_de_billetera_cliente([77, 1500], meses)
    with pytest.raises(ext.NoSePuede, match="cliente no es válido"):
        ext.fila_de_billetera_cliente([0, 1500], {"2026-11"})
    assert ext.fila_de_billetera_segmento(["Quintil", "Q5", 9000, 40], {"2026-11"}) == ("quintil", "Q5", "2026-11", 9000, 40)
    assert ext.fila_de_billetera_segmento(["todos", "", 100], {"2026-11"})[1] == "Todos"
    with pytest.raises(ext.NoSePuede, match="la dimensión va"):
        ext.fila_de_billetera_segmento(["edad", "40", 100], {"2026-11"})
    # Revisión: lo que no entra en la columna de la base se frena en la tanda (antes pasaba y terminar daba 500).
    with pytest.raises(ext.NoSePuede, match="cliente no es válido"):
        ext.fila_de_billetera_cliente([2**63, 1500], {"2026-11"})
    assert ext.fila_de_billetera_cliente([2**63 - 1, 1500], {"2026-11"})[0] == 2**63 - 1
    with pytest.raises(ext.NoSePuede, match="demasiados"):
        ext.fila_de_billetera_segmento(["todos", "Todos", 100, 3_000_000_000], {"2026-11"})


def test_empezar_una_carga_pide_fuente_y_meses_que_ya_pasaron():
    hoy = date(2026, 12, 22)
    assert ext.validar_inicio("costos", "articulo", "Sistema de costos", ["2026-11", "2026-10"], hoy) == ["2026-10", "2026-11"]
    for args, motivo in ((("costos", "cliente", "x" * 5, ["2026-11"]), "por artículo"),
                         (("billetera", "cliente", " ", ["2026-11"]), "Falta la fuente"),
                         (("billetera", "segmento", "encuesta", ["2027-01"]), "todavía no llegó"),
                         (("otra", "cliente", "encuesta", ["2026-11"]), "El tipo va")):
        with pytest.raises(ext.NoSePuede, match=motivo):
            ext.validar_inicio(*args, hoy)


def test_la_huella_se_lleva_tanda_por_tanda():
    # Terminar ya no relee la carga: la huella se arma con cada tanda (la de antes con la de la tanda).
    t1 = [("quintil", "Q5; alto", "2026-11", 9000, None)]
    t2 = [("todos", "Todos", "2026-11", 100, 30)]
    h = ext.seguir_huella(ext.seguir_huella(None, t1), t2)
    assert h == ext.seguir_huella(ext.seguir_huella(None, t1), t2) and len(h) == 64
    assert h != ext.seguir_huella(ext.seguir_huella(None, t2), t1) and len(ext.huella(t1)) == 16
    blob = ext.blob_de_costos({"B": 2.0, "A": 1.123456})
    import gzip
    assert gzip.decompress(blob).decode() == "A;1.1235\nB;2\n"


def test_los_como_llevan_al_boton_que_existe_en_la_pantalla():
    """Cada «Acá va» dice dónde cargar el dato que falta. Antes decía «Clientes VIP › Cargar costos» o «› Cargar
    billetera», botones que no existen: ahora el camino real, «Clientes VIP › Datos › Cargar archivo › <la opción>», con
    el nombre de la opción tal cual lo dice la pantalla (clientesVip.carga.que en frontend/lib/locales/es.json)."""
    import json
    from pathlib import Path

    from app.services.vip_resumenes import calculo

    es = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "locales" / "es.json"
    if not es.exists():
        pytest.skip("sin el frontend al lado")
    que = json.loads(es.read_text(encoding="utf-8"))["clientesVip"]["carga"]["que"]
    camino = "Clientes VIP › Datos › Cargar archivo › "
    for texto, opcion in ((e5.COMO_BILLETERA, "billetera"), (calculo.COMO_MARGEN, "costos"), (calculo.COMO_RECARGAR, "mes"),
                          (dias_.COMO_DIAS, "mes"), (dias_.COMO_CANAL, "mes")):
        assert camino + que[opcion]["nombre"] in texto, texto
        assert "Cargar costos" not in texto and "Cargar billetera" not in texto
