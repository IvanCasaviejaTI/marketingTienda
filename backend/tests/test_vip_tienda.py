"""Clientes VIP, etapa 6, parte 2 (tarjeta #15): el peso de los VIP en la venta de la tienda, quiénes serían VIP hoy y el
control de la caída. Con casos armados donde el resultado se sabe de antemano y una población INVENTADA con nivel y
ruido (cada cliente tiene un nivel propio y cada trimestre un ruido): ahí se sabe cuánto es la regresión a la media, y
el placebo la tiene que recuperar dentro de su rango. Sin base.
"""
from __future__ import annotations

import numpy as np
import pytest

from app.services import clientes_vip_tienda as ti
from app.services.vip_etapa6 import seleccion as se


# ---------------------------------------------------------------------------
# El peso
# ---------------------------------------------------------------------------

def _tienda(con_iva=False):
    filas = []
    for mes, total, alm, beb in (("2025-11", 1_000_000, 600_000, 400_000), ("2026-11", 1_100_000, 700_000, 400_000)):
        filas += [(mes, "", "", total, con_iva), (mes, "ALMACEN", "", alm, con_iva), (mes, "Bebidas", "", beb, con_iva),
                  (mes, "", "Carrasco", total // 2, con_iva), (mes, "", "Centro", total // 2, con_iva)]
    filas.append(("2026-11", "Juguetería", "", 5_000, con_iva))   # solo en la tienda
    return filas


VIP_MES = {"2025-11": 100_000, "2026-11": 121_000}
VIP_DIM = {("2025-11", "categoria"): {"Almacén": 60_000, "Bebidas": 40_000},
           ("2026-11", "categoria"): {"Almacén": 70_000, "BEBIDAS": 41_000, "Perfumería": 10_000},
           ("2026-11", "sucursal"): {"CARRASCO": 80_000, "Centro": 41_000}}


def test_el_peso_es_la_venta_vip_sobre_la_de_la_tienda():
    r = ti.calcular_peso(VIP_MES, VIP_DIM, _tienda())
    nov = next(x for x in r["meses"] if x["mes"] == "2026-11")
    assert nov["pct"] == 11.0 and nov["rango"] is None and not r["es_estimacion"]
    # 10% → 11%: +1 punto. La tienda creció 10% y los VIP 21%: +11 puntos es lo propio del grupo.
    assert nov["variacion_puntos"] == {"valor": 1.0, "rango": None}
    assert nov["tienda_var_pct"] == 10.0 and nov["vip_var_pct"] == 21.0
    assert "creció 10,0%" in nov["frase"] and "crecieron 21,0%" in nov["frase"] and "+11,0 puntos" in nov["frase"]
    # Por categoría: los nombres cruzan sin tildes ni mayúsculas; lo que no cruza se lista con lo que pesa.
    cat = r["detalle"]["2026-11"]["categoria"]
    assert {f["valor"]: f["pct"] for f in cat["filas"]} == {"ALMACEN": 10.0, "Bebidas": 10.25}
    assert [x["valor"] for x in cat["no_cruzan"]["vip"]] == ["Perfumería"]
    assert [x["valor"] for x in cat["no_cruzan"]["tienda"]] == ["Juguetería"]
    suc = r["detalle"]["2026-11"]["sucursal"]
    assert {f["valor"]: f["pct"] for f in suc["filas"]} == {"Carrasco": 14.55, "Centro": 7.45}
    assert r["detalle"]["2025-11"]["sucursal"] is not None


def test_con_iva_el_peso_es_un_rango_y_es_estimacion():
    r = ti.calcular_peso(VIP_MES, VIP_DIM, _tienda(con_iva=True))
    nov = next(x for x in r["meses"] if x["mes"] == "2026-11")
    # Entre la venta VIP × 1,00 (la venta exenta de IVA: frutas y verduras frescas, leche…) y × 1,22.
    assert nov["rango"] == [11.0, 13.42] and r["es_estimacion"] and "Estimación" in r["regla"]
    assert "exenta" in r["regla"]
    # La variación: la resta de los dos rangos, sin suponer la misma mezcla de IVA (de 11,0 − 12,2 a 13,42 − 10,0).
    assert nov["variacion_puntos"]["rango"] == [-1.2, 3.42]
    assert ti.peso_de(100, 0, False) == {"pct": None, "rango": None}


def test_una_categoria_exenta_de_iva_queda_adentro_del_rango():
    # «Frutas y verduras» es toda exenta: con la tienda con IVA, el peso real es VIP/T. Antes el piso era VIP × 1,10 / T
    # y el valor real quedaba afuera del rango.
    filas = [("2026-11", "", "", 1_000_000, True), ("2026-11", "Frutas y verduras", "", 200_000, True)]
    r = ti.calcular_peso({"2026-11": 100_000}, {("2026-11", "categoria"): {"Frutas y Verduras": 50_000}}, filas)
    fila = r["detalle"]["2026-11"]["categoria"]["filas"][0]
    assert fila["rango"][0] <= 25.0 <= fila["rango"][1]


def test_la_variacion_en_puntos_va_en_orden_y_no_compara_meses_con_y_sin_iva():
    # Cuando el peso baja, el rango iba al revés: [−2,2 ; −2,44].
    filas = [("2025-01", "", "", 100, True), ("2026-01", "", "", 100, True)]
    r = ti.calcular_peso({"2025-01": 10, "2026-01": 8}, {}, filas)
    rango = next(x for x in r["meses"] if x["mes"] == "2026-01")["variacion_puntos"]["rango"]
    assert rango[0] <= rango[1]
    # La misma venta, un año sin IVA y el otro con IVA: la tienda no «creció 16%» (antes la frase decía eso).
    filas = [("2025-01", "", "", 100, False), ("2026-01", "", "", 116, True)]
    ene = next(x for x in ti.calcular_peso({"2025-01": 10, "2026-01": 10}, {}, filas)["meses"] if x["mes"] == "2026-01")
    assert ene["tienda_var_pct"] is None and ene["frase"] is None and "IVA" in ene["aviso"]
    # Tampoco el peso en puntos (la prueba de la pantalla: «−1,8 puntos (entre −3,9 y +0,3)» y, abajo, «No se
    # compara…»). El aviso va en lugar de la variación, para los dos lados (con IVA ahora o el año anterior).
    assert ene["variacion_puntos"] is None
    filas = [("2025-01", "", "", 116, True), ("2026-01", "", "", 100, False)]
    ene = next(x for x in ti.calcular_peso({"2025-01": 10, "2026-01": 10}, {}, filas)["meses"] if x["mes"] == "2026-01")
    assert ene["variacion_puntos"] is None and ene["rango"] is None and "IVA" in ene["aviso"]


def test_sin_la_fila_del_total_suma_las_categorias():
    filas = [("2026-11", "ALMACEN", "", 300, False), ("2026-11", "BEBIDAS", "", 700, False)]
    r = ti.calcular_peso({"2026-11": 100}, {}, filas)
    assert r["meses"][0]["venta_tienda"] == 1000 and r["meses"][0]["pct"] == 10.0


def test_la_regla_de_fidelidad_se_valida():
    assert ti.validar_regla({"desde": "2025-01", "hasta": "2025-12", "criterio": "top", "n": 10_000, "meses_min": 6}) == {
        "desde": "2025-01", "hasta": "2025-12", "criterio": "top", "n": 10_000, "meses_min": 6}
    assert ti.validar_regla({"desde": "2025-01", "hasta": "2025-06", "criterio": "monto", "monto_min": 500_000})[
        "monto_min"] == 500_000.0
    for malo in ({"desde": "2025-13", "hasta": "2025-12", "criterio": "top"},
                 {"desde": "2025-06", "hasta": "2025-01", "criterio": "top"},
                 {"desde": "2024-01", "hasta": "2025-12", "criterio": "top"},
                 {"desde": "2025-01", "hasta": "2025-12", "criterio": "otro"},
                 {"desde": "2025-01", "hasta": "2025-12", "criterio": "monto"},
                 {"desde": "2025-01", "hasta": "2025-12", "criterio": "top", "n": -1},
                 {"desde": "2025-01", "hasta": "2025-12", "criterio": "top", "meses_min": 40}):
        with pytest.raises(ValueError):
            ti.validar_regla(malo)


# ---------------------------------------------------------------------------
# Quiénes serían VIP hoy y la caída: casos chicos armados a mano
# ---------------------------------------------------------------------------

def _trimestres(Q, desde=2023):
    return [{"t": f"{desde + q // 4}-T{q % 4 + 1}", "meses": [], "completo": True} for q in range(Q)]


def _todos(V, ids=None, M=None, totales=None, tope=50_000):
    V = np.asarray(V, np.float64)
    n, Q = V.shape
    ids = np.arange(1, n + 1) if ids is None else np.asarray(ids)
    M = np.full((n, Q), 3) if M is None else np.asarray(M)
    totales = totales or [{"venta": float(V[:, q].sum())} for q in range(Q)]
    return se.Todos(ids=ids, V=V, M=M, trimestres=_trimestres(Q), totales=totales, tope=tope)


def test_quienes_serian_vip_hoy_con_la_regla_deducida():
    # 6 clientes, 8 trimestres: los VIP son 1, 2 y 3 (los 3 que más compraron en los trimestres 0 a 3).
    V = [[90] * 4 + [10] * 4,    # 1: era VIP, hoy no
         [80] * 4 + [80] * 4,    # 2: sigue
         [70] * 4 + [60] * 4,    # 3: sigue
         [10] * 4 + [70] * 4,    # 4: entraría
         [5] * 8, [1] * 8]
    t = _todos(V)
    r, entran, salen = se.calcular(t, [1, 2, 3])
    assert r["regla"]["origen"] == "deducida" and r["regla"]["ventana"] == "2023-T1 a 2023-T4"
    assert r["regla"]["coincidencia"] == 1.0
    hoy = r["hoy"]
    assert (hoy["seguirian"]["clientes"], hoy["saldrian"]["clientes"], hoy["entrarian"]["clientes"]) == (2, 1, 1)
    assert list(entran) == [4] and list(salen) == [1]
    assert hoy["umbral_entonces"] == 280 and hoy["umbral_hoy"] == 240
    assert hoy["entrarian"]["venta_hoy"] == 280 and hoy["saldrian"]["venta_entonces"] == 360


def test_la_regla_cargada_con_monto_minimo_y_meses():
    V = [[100] * 4, [100] * 4, [30] * 4, [50] * 4]
    M = [[3] * 4, [1] * 4, [3] * 4, [3] * 4]
    t = _todos(V, M=M)
    regla = {"desde": "2023-01", "hasta": "2023-12", "criterio": "monto", "monto_min": 150, "meses_min": 6}
    r, _e, _s = se.calcular(t, [1, 4], regla)
    assert r["regla"]["origen"] == "cargada" and r["regla"]["W"] == 4
    # 2 compró 400 pero solo 4 meses: no cumple; 3 compró 120: no llega.
    assert r["hoy"]["seguirian"]["clientes"] == 2 and r["hoy"]["entrarian"]["clientes"] == 0
    # Una ventana que no está en el archivo: «Acá va».
    r2, _e, _s = se.calcular(t, [1, 4], {**regla, "desde": "2020-01", "hasta": "2020-12"})
    assert "Acá va" in r2["aca_va"]


def test_si_el_numero_de_cliente_no_cruza_no_se_calcula():
    t = _todos([[10] * 4] * 10)
    r, entran, salen = se.calcular(t, list(range(1000, 1010)))
    assert "no cruza" in r["aca_va"] and "regla" not in r and len(entran) == len(salen) == 0
    assert r["calidad"]["pct"] == 0.0
    # Con coma, como el resto de la pantalla (antes «solo 0.0%», al lado de un «(0,0%)»).
    assert "solo 0,0% de los VIP" in r["aca_va"] and "0.0" not in r["aca_va"]


def test_si_ninguna_ventana_coincide_dice_aca_va():
    rng = np.random.default_rng(3)
    t = _todos(rng.integers(1, 100, (200, 8)).astype(float))
    r, _e, _s = se.calcular(t, list(range(150, 200)) + list(range(1, 11)))   # una lista que no sale de la venta
    assert r["regla"]["coincidencia"] < 0.6 and "la pasa Fidelidad" in r["aca_va"] and "hoy" not in r


def test_el_tope_del_resumen_se_avisa():
    V = [[100 - k] * 4 for k in range(20)]
    t = _todos(V, tope=10)
    r, _e, _s = se.calcular(t, list(range(1, 13)))
    assert "tope" in (r["hoy"]["aviso_tope"] or "")


def test_sin_el_anio_antes_de_la_eleccion_la_tendencia_va_sola():
    V = [[90] * 4 + [50] * 4, [80] * 8, [5] * 8]
    t = _todos(V)
    r, _e, _s = se.calcular(t, [1, 2])
    c = r["caida"]
    assert c["B"] is None and c["C"] is None and "4 trimestres antes de la elección" in c["aca_va"]
    assert c["A"]["valor"] + c["BC"]["valor"] == c["D"]


def test_la_regla_cargada_dice_si_elige_de_mas_y_si_la_ventana_no_es_de_trimestres():
    # 30 clientes; los VIP son los 10 que más compraron. Una regla por monto que elige a los 30: los 10 VIP están entre
    # los elegidos, pero la regla elige el triple. Antes decía «coincide en 100%».
    V = [[100 - k] * 4 for k in range(30)]
    t = _todos(V)
    regla = {"desde": "2023-01", "hasta": "2023-03", "criterio": "monto", "monto_min": 1, "meses_min": 0}
    r = se.calcular(t, list(range(1, 11)), regla)[0]["regla"]
    assert r["elegidos"] == 30 and r["vip_que_elige_pct"] == 100.0 and r["elegidos_que_son_vip_pct"] == 33.3
    assert r["coincidencia"] == round(10 / 30, 4)
    # El texto es la regla, en meses (ni «2023-T1» ni los porcentajes, que la pantalla ya muestra una vez con un
    # decimal: antes decía «82%» tres veces y abajo «81,9%»).
    assert r["texto"] == "Los que compraron $ 1 o más de enero a marzo 2023."
    assert "%" not in r["texto"] and "aviso_ventana" not in r
    # Una ventana que no empieza ni termina con un trimestre: se calcula con los trimestres que la cubren, y se dice.
    r2 = se.calcular(t, list(range(1, 11)), {**regla, "desde": "2023-02", "hasta": "2023-04"})[0]["regla"]
    assert r2["ventana"] == "2023-T1 a 2023-T2"
    assert "de febrero 2023 a abril 2023" in r2["aviso_ventana"] and "de enero 2023 a junio 2023" in r2["aviso_ventana"]
    assert "2023-0" not in r2["aviso_ventana"]


def test_una_regla_que_no_elige_a_nadie_dice_aca_va_y_no_arma_listas():
    # Antes: «Elige 0 clientes», «saldrían» los 10 VIP y la lista de los que saldrían eran todos, lista para Salesforce.
    t = _todos([[100 - k] * 4 for k in range(30)])
    regla = {"desde": "2023-01", "hasta": "2023-03", "criterio": "monto", "monto_min": 10**9, "meses_min": 0}
    r, entran, salen = se.calcular(t, list(range(1, 11)), regla)
    assert r["regla"]["elegidos"] == 0 and "no elige a ningún cliente" in r["aca_va"] and "Fidelidad" in r["aca_va"]
    assert "hoy" not in r and len(entran) == len(salen) == 0


def test_validar_regla_no_deja_una_ventana_de_mas_de_4_trimestres_ni_meses_minimos_imposibles():
    base = {"criterio": "top", "n": 100}
    # Los últimos 12 meses que no empiezan con un trimestre tocan 5: antes se guardaba y, minutos después, toda
    # Selección pasaba a «Acá va: la ventana de la regla tiene que ser de 1 a 4 trimestres».
    for desde, hasta in (("2024-12", "2025-11"), ("2024-11", "2025-10"), ("2024-03", "2025-01")):
        with pytest.raises(ValueError, match="toca 5 trimestres"):
            ti.validar_regla({**base, "desde": desde, "hasta": hasta})
    assert ti.validar_regla({**base, "desde": "2024-10", "hasta": "2025-09"})["desde"] == "2024-10"
    assert ti.trimestres_de_la_ventana("2024-10", "2025-09") == 4
    assert ti.trimestres_de_la_ventana("2025-02", "2025-04") == 2
    # Tres meses (un trimestre) con 6 meses mínimos con compra: nadie calificaría.
    with pytest.raises(ValueError, match="nadie calificaría"):
        ti.validar_regla({**base, "desde": "2025-07", "hasta": "2025-09", "meses_min": 6})
    assert ti.validar_regla({**base, "desde": "2025-07", "hasta": "2025-09", "meses_min": 3})["meses_min"] == 3
    # Febrero a abril se calcula con dos trimestres (6 meses): 6 meses mínimos entran.
    assert ti.validar_regla({**base, "desde": "2025-02", "hasta": "2025-04", "meses_min": 6})["meses_min"] == 6


def test_los_meses_y_los_trimestres_se_dicen_en_palabras():
    from app.services.clientes_vip_reglas import desde_hasta, mes_en_palabras, trimestres_en_palabras

    assert mes_en_palabras("2026-11") == "noviembre 2026" and mes_en_palabras("raro") == "raro"
    assert desde_hasta("2026-01", "2026-11") == "de enero 2026 a noviembre 2026"
    assert desde_hasta("2026-11", "2026-11") == "de noviembre 2026"
    assert trimestres_en_palabras("2024-T4 a 2025-T3") == "octubre 2024 a septiembre 2025"
    assert trimestres_en_palabras("2024-T1 a 2024-T4") == "enero a diciembre 2024"
    assert trimestres_en_palabras("2024-T4") == "octubre a diciembre 2024"
    assert trimestres_en_palabras("otra cosa") == "otra cosa"


# ---------------------------------------------------------------------------
# La prueba del método: una población con nivel y ruido
# ---------------------------------------------------------------------------

def _poblacion(perdida=0.0, semilla=7, n=40_000, N=2_000, tope=12_000, s_vip=4):
    """n clientes, 12 trimestres (3 años). Cada uno con su nivel (lognormal) y, cada trimestre, un ruido lognormal de
    media 1; la tienda crece 6% por año. Los VIP son los N que más compraron en los trimestres s_vip..s_vip+3. Con
    `perdida`, los VIP compran esa parte menos en el último año (la pérdida real, que se sabe). El navegador guarda los
    que estuvieron en el top `tope` de alguna ventana y los totales de todos."""
    rng = np.random.default_rng(semilla)
    Q, sigma = 12, 0.55
    nivel = rng.lognormal(9.0, 1.0, n)
    tendencia = 1.06 ** (np.arange(Q) / 4)
    ruido = np.exp(sigma * rng.standard_normal((n, Q)) - sigma ** 2 / 2)
    V = nivel[:, None] * tendencia[None, :] * ruido
    ids = np.arange(5_000_000, 5_000_000 + n)
    suma_S = V[:, s_vip:s_vip + 4].sum(1)
    vip = np.argsort(-suma_S, kind="stable")[:N]
    sin_perdida_L = V[vip][:, 8:12].sum()
    if perdida:
        V[vip, 8:12] *= (1 - perdida)
    totales = [{"venta": float(V[:, q].sum())} for q in range(Q)]
    guardados = np.zeros(n, bool)
    for s in range(Q - 3):
        guardados[np.argsort(-V[:, s:s + 4].sum(1), kind="stable")[:tope]] = True
    t = se.Todos(ids=ids[guardados], V=V[guardados], M=np.full((int(guardados.sum()), Q), 3),
                 trimestres=_trimestres(Q), totales=totales, tope=tope, clientes_total=n)
    # Lo que se sabe de antemano: lo que los VIP habrían comprado en el último año sin la pérdida, en promedio (su
    # nivel por la tendencia: el ruido tiene media 1).
    esperado_L = float(nivel[vip].sum() * tendencia[8:12].sum())
    return t, ids[vip], {"sin_perdida_L": float(sin_perdida_L), "esperado_L": esperado_L}


def test_la_regla_deducida_da_la_ventana_correcta():
    t, vip, _ = _poblacion()
    r, _e, _s = se.calcular(t, vip)
    assert r["regla"]["ventana"] == "2024-T1 a 2024-T4" and r["regla"]["coincidencia"] == 1.0
    assert max(x["coincidencia"] for x in r["regla"]["coincidencias"] if x["desde"] != 4) < 0.9


def test_el_placebo_recupera_la_regresion_a_la_media_y_las_tres_partes_cierran():
    t, vip, sabido = _poblacion()
    r, _e, _s = se.calcular(t, vip)
    c = r["caida"]
    assert c["ventanas"] == {"S": "2024-T1 a 2024-T4", "L": "2025-T1 a 2025-T4", "P": "2023-T1 a 2023-T4"}
    # A + B + C = D, exacto (con el redondeo de cada parte).
    assert c["cierra"] and abs(c["A"]["valor"] + c["B"]["valor"] + c["C"]["valor"] - c["D"]) <= 2
    # La regresión a la media que se sabe: lo esperado del último año sobre la venta de la elección, sin la tendencia
    # (la de la población, que se sabe: 6% por año).
    p_sabido = sabido["esperado_L"] / (c["V_S"] * 1.06)
    assert c["p_rango"][0] - 0.01 <= p_sabido <= c["p_rango"][1] + 0.01, (p_sabido, c["p_rango"])
    assert c["p"] < 0.95                       # elegirlos en su mejor año explica una caída de verdad
    # Sin pérdida real, la pérdida real C es chica: su rango está cerca de 0.
    assert c["C"]["rango"][0] - 0.02 * c["V_S"] <= 0 <= c["C"]["rango"][1] + 0.02 * c["V_S"], c["C"]
    assert c["B"]["valor"] > 0 and abs(c["C"]["valor"]) < 0.25 * c["B"]["valor"]
    assert c["es_estimacion"] and "Supuesto" in c["supuesto"] and "Estimación" in c["regla"]


def test_una_perdida_real_conocida_aparece_en_c():
    t0, vip0, _ = _poblacion()
    sin = se.calcular(t0, vip0)[0]["caida"]
    t, vip, sabido = _poblacion(perdida=0.15)
    c = se.calcular(t, vip)[0]["caida"]
    perdida = 0.15 * sabido["sin_perdida_L"]
    # El placebo y la tendencia (sin el grupo) no cambian: lo que se perdió va entero a C.
    assert c["p"] == sin["p"] and c["B"] == sin["B"] and c["g"] == sin["g"] and c["A"] == sin["A"]
    assert abs((c["C"]["valor"] - sin["C"]["valor"]) - perdida) <= 2
    assert c["C"]["rango"][0] <= sin["C"]["valor"] + perdida <= c["C"]["rango"][1] + 2
    assert c["dejaron"] == 0 and c["siguen_menos"] > 0.5 * len(vip)


def test_el_bootstrap_tiene_semilla_fija():
    t, vip, _ = _poblacion(n=10_000, N=500, tope=4_000)
    a = se.calcular(t, vip)[0]["caida"]
    b = se.calcular(t, vip)[0]["caida"]
    assert a["p_rango"] == b["p_rango"] and a["C"] == b["C"]


def _poblacion_con_memoria(s_vip, rho=0.8, n=20_000, N=2_000, Q=12, sigma=0.5, baja=0.03, semilla=11):
    """Una población INVENTADA donde la regresión a la media depende de cuánto tiempo pasa: el ruido de cada cliente
    tiene memoria (lo de un trimestre arrastra al siguiente) y todos bajan 3% por trimestre. Los VIP son los N que más
    compraron en un trimestre (s_vip), con la regla cargada de un trimestre. El grupo no tiene ninguna pérdida propia."""
    rng = np.random.default_rng(semilla)
    nivel = rng.lognormal(9.0, 1.0, n)
    e = np.empty((n, Q))
    e[:, 0] = sigma * rng.standard_normal(n)
    for q in range(1, Q):
        e[:, q] = rho * e[:, q - 1] + np.sqrt(1 - rho ** 2) * sigma * rng.standard_normal(n)
    V = nivel[:, None] * ((1 - baja) ** np.arange(Q))[None, :] * np.exp(e - sigma ** 2 / 2)
    ids = np.arange(7_000_000, 7_000_000 + n)
    vip = ids[np.argsort(-V[:, s_vip], kind="stable")[:N]]
    t = se.Todos(ids=ids, V=V, M=np.full((n, Q), 3), trimestres=_trimestres(Q),
                 totales=[{"venta": float(V[:, q].sum())} for q in range(Q)])
    a, m = 2023 + s_vip // 4, 3 * (s_vip % 4) + 1
    regla = {"desde": f"{a}-{m:02d}", "hasta": f"{a}-{m + 2:02d}", "criterio": "top", "n": N, "meses_min": 0}
    return t, vip, regla


def test_el_placebo_se_mide_a_la_misma_distancia_que_la_caida():
    # Elegidos en 2024-T3 (s = 6) y la última ventana en 2025-T4 (L = 11): 5 trimestres. El placebo va de 2023-T2 a
    # 2024-T3 (los mismos 5). Con el placebo siempre a 4 trimestres, la regresión a la media del quinto trimestre
    # terminaba en C, la «pérdida real», con un rango que no incluía el cero.
    t, vip, regla = _poblacion_con_memoria(6)
    c = se.calcular(t, vip, regla)[0]["caida"]
    assert c["horizonte_trimestres"] == 5 and c["ventanas"] == {"S": "2024-T3", "L": "2025-T4", "P": "2023-T2"}
    assert c["C"]["rango"][0] <= 0 <= c["C"]["rango"][1], c["C"]
    assert c["cierra"]
    # Elegidos en 2024-T1 (s = 4) con la última en 2025-T4: 7 trimestres, y el archivo no llega 7 trimestres antes de la
    # elección. Antes medía el placebo a 4 trimestres y daba un C lejos de cero; ahora, el «Acá va».
    t, vip, regla = _poblacion_con_memoria(4)
    c = se.calcular(t, vip, regla)[0]["caida"]
    assert c["B"] is None and c["C"] is None and c["horizonte_trimestres"] == 7
    assert "7 trimestres antes de la elección" in c["aca_va"] and "octubre a diciembre 2025" in c["aca_va"]
    assert "-T" not in c["aca_va"]
    assert c["A"]["valor"] + c["BC"]["valor"] == c["D"]


def test_los_trimestres_de_todos_los_clientes_van_seguidos():
    # Sin 2024-T2, una «ventana de 4 trimestres» abarcaría 5 de calendario y el placebo dejaría de estar a la distancia
    # que dice. El navegador manda el que falta como incompleto; el servidor no acepta un salto.
    from app.services import clientes_vip_otras_cargas as otras

    todos = otras.TIPOS_DE_ARCHIVO["todos"]
    with pytest.raises(otras.CargaInvalida, match="seguidos"):
        todos.validar_opciones({"trimestres": [{"t": "2024-T1"}, {"t": "2024-T3"}]})
    ok = todos.validar_opciones({"trimestres": [{"t": "2024-T4"}, {"t": "2025-T1", "completo": False}]})
    assert [x["completo"] for x in ok["trimestres"]] == [True, False]
