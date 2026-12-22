"""Clientes VIP, etapa 4: la cuenta de cuánto rindió una acción (app/services/clientes_vip_efecto.py). Puras, con
datos INVENTADOS: casos armados donde el efecto se sabe de antemano.

Las ventanas (también cruzando el año), CUPED con Welch desde las sumas contra la cuenta directa, que recupera un
efecto inventado, que en 2.000 pruebas A/A el rango cubre el 0 cerca del 95%, el efecto mínimo con 75 y con 1.000 por
lado, «grupo chico» y «muy chico para medir», las proporciones, DerSimonian-Laird y los textos.
"""
from __future__ import annotations

import math
import random
import statistics
from datetime import date

import pytest

from app.services import clientes_vip_efecto as ef

# Un gasto mensual inventado con CV cerca de 1 y correlación cerca de 0,7 entre un período y el otro (como el de los
# VIP): x = e^(a + b·z + c·e1), y = e^(a + b·z + c·e2), con b² = ln 1,7 y b² + c² = ln 2.
_B, _C = math.sqrt(math.log(1.7)), math.sqrt(math.log(2) - math.log(1.7))
_A = math.log(10_000) - math.log(2) / 2   # promedio 10.000 por mes


def _cliente(rnd: random.Random, efecto: float = 0.0) -> tuple[float, float]:
    z = rnd.gauss(0, 1)
    x = math.exp(_A + _B * z + _C * rnd.gauss(0, 1))
    y = math.exp(_A + _B * z + _C * rnd.gauss(0, 1)) + efecto
    return y, x


def _grupos(semilla: int, nr: int, nc: int, efecto: float = 0.0):
    rnd = random.Random(semilla)
    return [_cliente(rnd, efecto) for _ in range(nr)], [_cliente(rnd) for _ in range(nc)]


def _como_la_base(r, c, ajustar=True) -> dict:
    """Como lo hace la consulta: topes en el percentil 99 de los de la acción, sumas por grupo y la cuenta."""
    todos = r + c
    ty, tx = ef.percentil([y for y, _ in todos]), ef.percentil([x for _, x in todos])
    return ef.comparar(ef.sumas_de(r, ty, tx), ef.sumas_de(c, ty, tx), ajustar=ajustar)


# ---------------------------------------------------------------------------
# Las ventanas
# ---------------------------------------------------------------------------

def test_las_ventanas_de_una_accion_de_marzo():
    v = ef.ventanas(date(2027, 3, 10), date(2027, 3, 20))
    assert v.despues == (date(2027, 3, 1), date(2027, 4, 1)) and v.k == 2
    assert v.antes == (date(2027, 1, 1), date(2027, 2, 1))
    assert v.cierre == date(2027, 4, 1) and v.termina == date(2027, 5, 1) and v.mes_antes == date(2027, 2, 1)


def test_las_ventanas_cruzan_el_anio():
    v = ef.ventanas(date(2026, 12, 20), date(2027, 1, 5))
    assert v.despues == (date(2026, 12, 1), date(2027, 1, 1), date(2027, 2, 1)) and v.k == 3
    assert v.antes == (date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1))
    assert v.cierre == date(2027, 2, 1) and v.mes_antes == date(2026, 11, 1)


def test_fechas_que_no_van():
    with pytest.raises(ValueError, match="anterior"):
        ef.ventanas(date(2027, 3, 20), date(2027, 3, 10))
    with pytest.raises(ValueError, match="92"):
        ef.ventanas(date(2027, 1, 1), date(2027, 4, 4))                  # 93 días
    assert ef.ventanas(date(2027, 1, 1), date(2027, 4, 3)).k == 5       # 92 días: de enero a abril, y mayo
    assert ef.ventanas(date(2027, 3, 31), date(2027, 3, 31)).k == 2     # un día cuenta su mes entero y el siguiente


def test_se_mide_cuando_termino_el_mes_siguiente_y_esta_cargado():
    v = ef.ventanas(date(2027, 3, 10), date(2027, 3, 20))
    marzo, abril = date(2027, 3, 1), date(2027, 4, 1)
    assert ef.lo_que_falta(v, {marzo, abril}, date(2027, 4, 30)) == (False, [])   # abril todavía no terminó
    assert not ef.se_puede_medir(v, {marzo, abril}, date(2027, 4, 30))
    assert ef.se_puede_medir(v, {marzo, abril}, date(2027, 5, 1))
    assert ef.lo_que_falta(v, {abril}, date(2027, 5, 2)) == (True, [marzo])
    assert ef.texto_de_espera(v, [], False) == "Esperando abril 2027: se mide sola cuando termine y se cargue."
    assert ef.texto_de_espera(v, [marzo], True) == "Falta cargar marzo 2027."


def test_el_tipo_de_cada_grupo():
    assert [ef.tipo_de_grupo(c) for c in ("riesgo", "frecuencia", "dejaron:ALMACEN", "descubrieron:BEBIDAS",
                                          "segmento", "segmento:canal=ecommerce")] == [
        "riesgo", "frecuencia", "dejaron", "descubrieron", "segmento", "segmento"]


# ---------------------------------------------------------------------------
# CUPED con Welch
# ---------------------------------------------------------------------------

def _directo(r, c) -> tuple[float, float, float]:
    """La cuenta a mano, cliente por cliente: θ con los dos juntos, y′ = y − θ·(x − x̄), Welch."""
    todos = r + c
    mx, my = statistics.fmean(x for _, x in todos), statistics.fmean(y for y, _ in todos)
    th = (sum((x - mx) * (y - my) for y, x in todos) / (len(todos) - 1)) / statistics.variance([x for _, x in todos])
    ar = [y - th * (x - mx) for y, x in r]
    ac = [y - th * (x - mx) for y, x in c]
    dif = statistics.fmean(ar) - statistics.fmean(ac)
    ee = math.sqrt(statistics.variance(ar) / len(ar) + statistics.variance(ac) / len(ac))
    return th, dif, ee


def test_desde_las_sumas_da_lo_mismo_que_la_cuenta_directa():
    r, c = _grupos(7, 300, 280, efecto=500)
    th, dif, ee = _directo(r, c)
    m = ef.comparar(ef.sumas_de(r), ef.sumas_de(c))
    assert m["theta"] == pytest.approx(th, rel=1e-3)
    assert m["diferencia"] == pytest.approx(dif, rel=1e-6, abs=1e-2)
    assert m["ee"] == pytest.approx(ee, rel=1e-6)
    assert m["desde"] == pytest.approx(dif - 1.96 * ee, abs=1e-2) and m["minimo"] == pytest.approx(2.8 * ee, abs=1e-2)
    # El ajuste achica el error: sin lo de antes, el EE es más grande.
    sin = ef.comparar(ef.sumas_de(r), ef.sumas_de(c), ajustar=False)
    assert sin["theta"] == 0 and sin["ee"] > 1.3 * m["ee"] and sin["antes_r"] is None and not sin["ajuste"]


def test_recupera_un_efecto_inventado_de_1000_por_cliente():
    r, c = _grupos(11, 3_000, 3_000, efecto=1_000)
    m = _como_la_base(r, c)
    assert m["desde"] < 1_000 < m["hasta"], m
    assert m["veredicto"] == "rindio" and m["desde"] > 0
    assert abs(m["diferencia"] - 1_000) < 2.5 * m["ee"]
    assert not m["chico"] and not m["dispar"]
    assert ef.total(m, 3_000, 2) == {"total": round(m["diferencia"] * 6_000), "desde": round(m["desde"] * 6_000),
                                     "hasta": round(m["hasta"] * 6_000)}
    # Al revés (los que recibieron compraron menos): «menos».
    r2, c2 = _grupos(12, 3_000, 3_000, efecto=-1_500)
    assert _como_la_base(r2, c2)["veredicto"] == "menos"


def test_en_2000_pruebas_aa_el_rango_cubre_el_cero_cerca_del_95():
    rnd = random.Random(2026)
    cubre = 0
    for _ in range(2_000):
        r = [_cliente(rnd) for _ in range(100)]
        c = [_cliente(rnd) for _ in range(100)]
        m = _como_la_base(r, c)
        cubre += m["desde"] <= 0 <= m["hasta"]
    assert 0.935 <= cubre / 2_000 <= 0.965, cubre


def test_el_efecto_minimo_con_75_y_con_1000_por_lado():
    # Lo que advirtió Valentina: con unos 75 de control solo se ve un efecto grande (cerca de ±33%); con 1.000, ±9%.
    assert ef.minimo_teorico(75, 75) == pytest.approx(0.33, abs=0.01)
    assert ef.minimo_teorico(1_000, 1_000) == pytest.approx(0.09, abs=0.005)
    chicos = [_como_la_base(*_grupos(s, 75, 75)) for s in range(40)]
    grandes = [_como_la_base(*_grupos(100 + s, 1_000, 1_000)) for s in range(10)]
    # Con los topes y la muestra, el mínimo de cada prueba anda alrededor del teórico.
    assert 22 <= statistics.median(m["minimo_pct"] for m in chicos) <= 40
    assert 6 <= statistics.median(m["minimo_pct"] for m in grandes) <= 11
    assert sum(m["chico"] for m in chicos) >= 38 and not any(m["chico"] for m in grandes)


def test_con_menos_de_30_de_un_lado_es_muy_chico_para_medir():
    r, c = _grupos(5, 200, 20, efecto=3_000)
    m = _como_la_base(r, c)
    assert m["muy_chico"] and m["veredicto"] == "muy_chico" and m["desde"] is None and m["ee"] is None
    assert m["r"] > 0 and m["c"] > 0       # los promedios sí
    assert ef.total(m, 200, 2) is None
    assert ef.texto_del_veredicto(m).startswith("Muy chico para medir: hace falta al menos 30 clientes de cada lado.")
    vacio = ef.comparar(ef.Sumas(), ef.Sumas(10, 1, 1, 1, 1, 1))
    assert vacio["veredicto"] == "muy_chico" and vacio["r"] is None


def test_avisa_si_los_grupos_no_arrancaron_parejos():
    rnd = random.Random(3)
    r = [_cliente(rnd) for _ in range(400)]
    # El control compraba la mitad antes (y después): no es el mismo sorteo.
    c = [(y / 2, x / 2) for y, x in (_cliente(rnd) for _ in range(400))]
    assert ef.comparar(ef.sumas_de(r), ef.sumas_de(c))["dispar"]


def test_cuantos_harian_falta_por_grupo():
    assert ef.cuantos_por_grupo(1.0, 0.05) == math.ceil(2 * 2.8 ** 2 / 0.05 ** 2) == 6272
    assert ef.cuantos_por_grupo(0, 0.05) is None and ef.cuantos_por_grupo(1, 0) is None
    r, c = _grupos(9, 400, 400)
    var = ef.varianza_residual(ef.sumas_de(r), ef.sumas_de(c))
    n = ef.cuantos_por_grupo(var, 0.05 * statistics.fmean(y for y, _ in c))
    # Con ese n por lado, el mínimo esperado es 5% de lo que compran.
    assert 0.045 <= 2.8 * math.sqrt(2 * var / n) / statistics.fmean(y for y, _ in c) <= 0.0501


def test_el_percentil_es_el_de_postgres():
    assert ef.percentil(range(1, 101), 0.99) == pytest.approx(99.01)
    assert ef.percentil([5], 0.99) == 5 and ef.percentil([], 0.99) == 0
    # El tope: un cliente fuera de lo común no mueve todo.
    r = [(10_000.0, 10_000.0)] * 99 + [(5_000_000.0, 10_000.0)]
    assert ef.sumas_de(r, tope_y=ef.percentil([y for y, _ in r])).sy < 1.1e6


# ---------------------------------------------------------------------------
# Proporciones, DerSimonian-Laird y textos
# ---------------------------------------------------------------------------

def test_la_diferencia_de_proporciones():
    p = ef.proporciones(60, 100, 50, 100)
    # El EE con la corrección de Agresti y Caffo (un sí y un no más de cada lado): casi el de Wald.
    ar, ac = 61 / 102, 51 / 102
    ee = math.sqrt(ar * (1 - ar) / 102 + ac * (1 - ac) / 102)
    assert abs(ee - math.sqrt(0.6 * 0.4 / 100 + 0.5 * 0.5 / 100)) < 0.001
    assert (p["r"], p["c"], p["diferencia"]) == (60.0, 50.0, 10.0)
    assert p["ee"] == pytest.approx(100 * ee, abs=0.01)
    assert p["desde"] == pytest.approx(10 - 196 * ee, abs=0.01) and p["hasta"] == pytest.approx(10 + 196 * ee, abs=0.01)
    assert ef.proporciones(3, 10, 4, 12)["muy_chico"] and ef.proporciones(3, 10, 4, 12)["desde"] is None
    assert ef.proporciones(0, 0, 1, 2)["r"] is None


def test_con_los_dos_lados_en_100_o_en_0_el_rango_no_es_de_cero_a_cero():
    # «Muestra de bazar»: compraron todos de los dos lados. No es una certeza: el rango tiene que tener ancho.
    for kr, nr, kc, nc in ((45, 45, 40, 40), (0, 45, 0, 40), (1_200, 1_200, 300, 300)):
        p = ef.proporciones(kr, nr, kc, nc)
        assert p["diferencia"] == 0 and p["ee"] > 0 and p["desde"] < 0 < p["hasta"], p
    assert ef.proporciones(45, 45, 40, 40)["hasta"] > 1


def test_grupo_chico_es_una_regla_fija_que_no_depende_de_los_datos():
    # Lo que advirtió Valentina: con 75 de control solo se ve un efecto grande. Con 106 por lado también (27%); con
    # 1.000, no. No depende de los datos: la previa y el resultado dicen lo mismo.
    assert ef.chico_por_regla(75, 75) and ef.chico_por_regla(106, 106) and ef.chico_por_regla(150, 150)
    assert not ef.chico_por_regla(250, 250) and not ef.chico_por_regla(1_000, 1_000)
    assert not ef.chico_por_regla(0, 75)
    # Datos con mucha correlación con lo de antes (el mínimo con datos da cerca de 10%): igual es chico.
    rnd = random.Random(5)
    r, c = [], []
    for lado, n in ((r, 106), (c, 106)):
        for _ in range(n):
            base = rnd.uniform(8_000, 12_000)
            lado.append((base * rnd.uniform(0.95, 1.05), base))
    m = ef.comparar(ef.sumas_de(r), ef.sumas_de(c))
    assert m["minimo_pct"] < 20 and m["chico"]
    grandes = _como_la_base(*_grupos(100, 1_000, 1_000))
    assert not grandes["chico"]


def test_avisa_si_los_lados_quedaron_desparejos():
    # Con un sorteo mitad y mitad, 254 y 333 casi nunca pasa (z = 3,3): pasó porque la acción anterior al mismo grupo
    # sacó del riesgo a los que la recibieron.
    assert ef.desparejos(254, 333) and ef.desparejos(0, 4) is False
    assert not ef.desparejos(313, 287) and not ef.desparejos(200, 200) and not ef.desparejos(0, 0)
    assert ef.desparejos(0, 40)


def test_derSimonian_laird_con_una_y_con_tres_acciones():
    una = ef.combinar([(800.0, 300.0)])
    assert (una["efecto"], una["ee"], una["acciones"], una["tau2"]) == (800.0, 300.0, 1, 0.0)
    # Tres que rindieron parecido: τ² = 0 y es el promedio pesado por 1/EE².
    w = [1 / 100 ** 2, 1 / 200 ** 2, 1 / 400 ** 2]
    parecidas = ef.combinar([(500.0, 100.0), (520.0, 200.0), (480.0, 400.0)])
    assert parecidas["tau2"] == 0 and not parecidas["distintas"]
    assert parecidas["efecto"] == pytest.approx((500 * w[0] + 520 * w[1] + 480 * w[2]) / sum(w), abs=1e-3)
    assert parecidas["ee"] == pytest.approx(math.sqrt(1 / sum(w)), abs=1e-3)
    # Tres que rindieron muy distinto: el rango se agranda (τ² > 0).
    distintas = ef.combinar([(2_000.0, 100.0), (0.0, 100.0), (-1_000.0, 100.0)])
    assert distintas["distintas"] and distintas["tau2"] > 0
    assert distintas["ee"] > math.sqrt(1 / (3 / 100 ** 2)) * 5
    # A mano: Q = Σw(θ−θ̄)², τ² = (Q − 2) / (Σw − Σw²/Σw).
    q = sum((e - 1_000 / 3) ** 2 / 100 ** 2 for e in (2_000, 0, -1_000))
    tau2 = (q - 2) / (3 / 100 ** 2 - 3 / 100 ** 4 / (3 / 100 ** 2))
    assert distintas["tau2"] == pytest.approx(tau2, rel=1e-6)
    # Las que no tienen rango (muy chicas) no entran.
    assert ef.combinar([(100.0, None), (5.0, 0.0)]) is None


def test_los_textos_del_veredicto():
    rindio = {"veredicto": "rindio", "diferencia": 1_234.4, "desde": 300.0, "hasta": 2_168.8}
    assert ef.texto_del_veredicto(rindio) == ("Rindió: los que recibieron compraron $ 1.234 más por cliente por mes "
                                              "(entre $ 300 y $ 2.169).")
    menos = {"veredicto": "menos", "diferencia": -900.0, "desde": -1_500.0, "hasta": -300.0}
    assert ef.texto_del_veredicto(menos) == ("Los que recibieron compraron menos que el control: $ 900 menos por "
                                             "cliente por mes (entre $ 300 y $ 1.500).")
    nada = {"veredicto": "sin_efecto", "diferencia": 100.0, "desde": -2_000.0, "hasta": 2_200.0, "minimo": 3_000.0,
            "minimo_pct": 33.2}
    assert ef.texto_del_veredicto(nada) == ("No se ve un efecto. Con estos grupos solo se vería uno de ±$ 3.000 "
                                            "(±33% de lo que compran) o más.")


def test_el_aviso_de_la_previa_con_un_control_chico():
    previa = {"recibirian": 80, "control": 75, "para_5": 3_600,
              "venta": {"chico": True, "muy_chico": False, "minimo_pct": 33.4}}
    assert ef.aviso_de_grupo_chico(previa) == ("Con 75 de control solo se va a ver un efecto de ±33% o más; para ver "
                                               "uno de 5% harían falta unos 3.600 por grupo.")
    assert ef.aviso_de_grupo_chico({**previa, "venta": {"chico": False, "muy_chico": False}}) is None
    assert "no se puede medir" in ef.aviso_de_grupo_chico({**previa, "control": 12, "venta": {"muy_chico": True}})
