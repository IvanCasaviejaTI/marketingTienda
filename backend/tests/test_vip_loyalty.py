"""Loyalty de Clientes VIP (app/services/vip_etapa6/loyalty.py): los intervalos (Wilson y Newcombe, contra los
ejemplos publicados), los totales por mes, canje y permanencia (con un caso armado donde la diferencia se sabe de
antemano) y los blobs de cada mes y de cada cliente. Datos INVENTADOS. Sin base.
"""
from __future__ import annotations

import numpy as np
import pytest

from app.services.vip_etapa6 import loyalty as lo


def test_wilson_y_newcombe_dan_los_ejemplos_publicados():
    # Newcombe (1998), método 10: 56/70 contra 48/80 → diferencia 0,20 con intervalo 0,0524 a 0,3339.
    d, a, b = lo.newcombe(56, 70, 48, 80)
    assert d == pytest.approx(0.2) and a == pytest.approx(0.0524, abs=5e-4) and b == pytest.approx(0.3339, abs=5e-4)
    # Wilson de 81/263 (Newcombe 1998, ejemplo de una proporción): 0,2553 a 0,3662.
    w = lo.wilson(81, 263)
    assert w[0] == pytest.approx(0.2553, abs=5e-4) and w[1] == pytest.approx(0.3662, abs=5e-4)
    assert lo.wilson(0, 10)[0] == 0.0 and lo.wilson(10, 10)[1] == pytest.approx(1.0)


def _datos(n=1000, semilla=5):
    """n VIP, 12 meses (2026-01 a 2026-12). Los pares canjean en la base (2026-01 a 2026-06); siguen comprando en
    2026-10 a 2026-12 el 90% de los que canjearon y el 60% de los que no, en cada quintil (lo que se sabe)."""
    rng = np.random.default_rng(semilla)
    meses = [f"2026-{m:02d}" for m in range(1, 13)]
    ids_v, mes_v, venta_v, filas_l = [], [], [], []
    for k in range(n):
        i = 7_000_000 + k
        nivel = 1000 * (1 + k % 50)
        canjea = k % 2 == 0
        sigue = rng.random() < (0.9 if canjea else 0.6)
        for j, m in enumerate(meses):
            compra = j < 9 or sigue
            if compra:
                ids_v.append(i)
                mes_v.append(lo.mes_abs(m))
                venta_v.append(nivel)
            filas_l.append([i, m, nivel // 10, 500 if (canjea and j == 2) else 0, 1 if (canjea and j == 2) else 0])
    return lo.Datos(filas_l, ids_v, mes_v, venta_v), n


def test_los_totales_de_cada_mes():
    d, n = _datos()
    t = {x["mes"]: x for x in lo.totales_por_mes(d)}
    mar = t["2026-03"]
    assert mar["canjes"] == n // 2 and mar["socios_con_canje"] == n // 2 and mar["puntos_canjeados"] == 500 * (n // 2)
    assert mar["vip_activos"] == n and mar["pct_activos_que_canjearon"] == 50.0
    assert t["2026-04"]["socios_con_canje"] == 0 and t["2026-04"]["pct_activos_que_canjearon"] == 0.0
    assert mar["puntos_ganados"] == sum(1000 * (1 + k % 50) // 10 for k in range(n))


def test_canje_y_permanencia_contra_un_oraculo_y_la_diferencia_que_se_sabe():
    d, n = _datos(n=4000)
    r = lo.canje_y_permanencia(d, lo.mes_abs("2026-12"))
    assert r["base"] == "2026-01 a 2026-06" and r["despues"] == "2026-10 a 2026-12" and r["es_estimacion"]
    assert "Asociación, no efecto" in r["regla"]
    # El oráculo, a mano y sin numpy: el quintil por el gasto de la base (empates por número), quién canjeó y quién
    # siguió comprando.
    base, sigue = {}, {}
    for i, m, v in zip(d.v_id.tolist(), d.v_mes.tolist(), d.v_venta.tolist()):
        if lo.mes_abs("2026-01") <= m <= lo.mes_abs("2026-06"):
            base[i] = base.get(i, 0) + v
        if m >= lo.mes_abs("2026-10") and v > 0:
            sigue[i] = True
    canjeo = {i for i, m, c in zip(d.l_id.tolist(), d.l_mes.tolist(), d.l_k.tolist()) if c > 0 and m <= lo.mes_abs("2026-06")}
    orden = sorted(base, key=lambda i: (base[i], i))
    q = {i: 1 + (k * 5) // len(orden) for k, i in enumerate(orden)}
    total_canje = len(canjeo)
    ponderada = 0.0
    for f in r["por_quintil"]:
        a = [i for i in orden if q[i] == f["quintil"] and i in canjeo]
        b = [i for i in orden if q[i] == f["quintil"] and i not in canjeo]
        p1, p0 = sum(i in sigue for i in a) / len(a), sum(i in sigue for i in b) / len(b)
        assert (f["canjearon"], f["no_canjearon"]) == (len(a), len(b))
        assert f["diferencia_puntos"] == round(100 * (p1 - p0), 1)
        assert f["rango_puntos"][0] <= f["diferencia_puntos"] <= f["rango_puntos"][1]
        ponderada += len(a) / total_canje * (p1 - p0)
    assert r["ponderada"]["diferencia_puntos"] == round(100 * ponderada, 1)
    # Los que siguieron compran lo mismo y los otros dejan: la venta por mes cae más sin canje.
    assert r["ponderada"]["diferencia_venta"] > 0
    # Con muchos clientes, la diferencia que se armó (90% contra 60%: 30 puntos) cae en el intervalo.
    grande, _n = _datos(n=40_000, semilla=8)
    p = lo.canje_y_permanencia(grande, lo.mes_abs("2026-12"))["ponderada"]
    assert p["rango_puntos"][0] - 1 <= 30 <= p["rango_puntos"][1] + 1 and abs(p["diferencia_puntos"] - 30) < 2


def test_con_pocos_de_un_lado_no_hay_montos_y_sin_meses_dice_aca_va():
    d, _n = _datos(n=60)
    r = lo.canje_y_permanencia(d, lo.mes_abs("2026-12"))
    assert all("sin_montos" in f for f in r["por_quintil"] if f["canjearon"] < 10 or f["no_canjearon"] < 10)
    # La regla de «menos de 10» de la etapa: ese quintil dice solo cuántos son (antes daba «2 canjearon: 50,0% siguió»
    # y su diferencia en puntos).
    pocos = [f for f in r["por_quintil"] if f["canjearon"] and (f["canjearon"] < 10 or f["no_canjearon"] < 10)]
    assert pocos and all("pocos" in f and "diferencia_puntos" not in f and "siguieron_canje_pct" not in f for f in pocos)
    # Sin jerga para Fidelidad: ni «T−11» ni los nombres de los métodos.
    assert "T−" not in r["regla"] and "Wilson" not in r["regla"] and "Newcombe" not in r["regla"]
    # Con menos de 10 de un lado en un quintil, no hay ponderada (cada quintil va con su rango).
    assert r["ponderada"] is None and "menos de 10" in r["sin_ponderada"]
    r = lo.canje_y_permanencia(d, lo.mes_abs("2027-03"))
    assert "Acá va" in r["aca_va"]


def _canjes_por_quintil(canjean_por_quintil: int, no_siguen_sin_canje: int, n=1000):
    """n VIP con el gasto de la base distinto (5 quintiles de n/5). En cada quintil canjean `canjean_por_quintil` (en
    2026-02) y todos siguen comprando; de los que no canjean, `no_siguen_sin_canje` dejan de comprar en 2026-10."""
    meses = [f"2026-{m:02d}" for m in range(1, 13)]
    ids_v, mes_v, venta_v, filas_l = [], [], [], []
    por_q = n // 5
    for k in range(n):
        i, j = 7_100_000 + k, k % por_q
        canjea = j < canjean_por_quintil
        sigue = canjea or j >= canjean_por_quintil + no_siguen_sin_canje
        for x, m in enumerate(meses):
            if x < 9 or sigue:
                ids_v.append(i)
                mes_v.append(lo.mes_abs(m))
                venta_v.append(1000 + k)
            filas_l.append([i, m, 10, 100 if (canjea and m == "2026-02") else 0, 1 if (canjea and m == "2026-02") else 0])
    return lo.Datos(filas_l, ids_v, mes_v, venta_v)


def test_la_ponderada_combina_los_intervalos_de_cada_quintil():
    # 2 que canjearon por quintil (todos siguieron) y 5% de baja sin canje: no hay ponderada y cada quintil dice solo
    # cuántos son (la regla de «menos de 10» de la etapa). Antes, la aproximación normal daba +5,1 con rango
    # [3,7 ; 6,4]: «significativo» con 10 personas; después, cada quintil iba con «2 canjearon: 100% siguió».
    r = lo.canje_y_permanencia(_canjes_por_quintil(2, 10), lo.mes_abs("2026-12"))
    assert r["canjearon"] == 10 and r["ponderada"] is None and r["sin_ponderada"]
    assert all("pocos" in f and "rango_puntos" not in f for f in r["por_quintil"])
    # 10 que canjearon por quintil (10 de 10 siguieron) contra 190 (180 siguieron): con Wilson, 10 de 10 va de 72% a
    # 100%, así que la diferencia honesta incluye el cero. La normal daba un rango de ±1,4 puntos.
    r = lo.canje_y_permanencia(_canjes_por_quintil(10, 10), lo.mes_abs("2026-12"))
    p = r["ponderada"]
    d = 1 - 180 / 190
    l1, _u1 = lo.wilson(10, 10)
    l0, u0 = lo.wilson(180, 190)
    abajo = (5 * 0.2 ** 2 * ((1 - l1) ** 2 + (u0 - 180 / 190) ** 2)) ** 0.5
    arriba = (5 * 0.2 ** 2 * (180 / 190 - l0) ** 2) ** 0.5
    assert p["diferencia_puntos"] == round(100 * d, 1)
    assert p["rango_puntos"] == [round(100 * (d - abajo), 1), round(100 * (d + arriba), 1)]
    assert p["rango_puntos"][0] < 0 < p["rango_puntos"][1]


def test_sin_loyalty_de_la_ventana_de_base_dice_aca_va_y_los_blobs_dicen_desde_cuando():
    # 500 VIP con venta de 2025-01 a 2025-12 y Loyalty solo de 2025-10 a 2025-12 (canjea la mitad). Antes: base
    # 2025-01 a 2025-06, «canjearon 0» y ningún «Acá va».
    meses = [f"2025-{m:02d}" for m in range(1, 13)]
    ids_v, mes_v, venta_v, filas_l = [], [], [], []
    for k in range(500):
        i = 7_200_000 + k
        for m in meses:
            ids_v.append(i)
            mes_v.append(lo.mes_abs(m))
            venta_v.append(500 + k)
            if m >= "2025-10":
                filas_l.append([i, m, 10, 100 if k % 2 else 0, None])     # sin la cantidad de canjes
    d = lo.Datos(filas_l, ids_v, mes_v, venta_v)
    r = lo.calcular(d)
    c = r["canje_y_permanencia"]
    assert "Acá va" in c["aca_va"] and "enero 2025" in c["aca_va"] and "Fidelidad" in c["aca_va"]
    assert "2025-0" not in c["aca_va"]          # los meses en palabras, como el resto de la plataforma
    assert "por_quintil" not in c
    meses_blob, cli = lo.blobs(d, lo.mes_abs(r["T"]))
    assert (cli["desde"], cli["hasta"]) == ("2025-10", "2025-12")
    assert [x[0] for x in meses_blob] == ["loyalty:2025-10", "loyalty:2025-11", "loyalty:2025-12"]
    # Sin la columna de canjes, se cuenta un canje por mes con puntos canjeados, y el resumen lo dice.
    assert r["canjes_aproximados"]["filas"] == len(filas_l) and "1 canje" in r["canjes_aproximados"]["aviso"]
    assert r["cobertura"]["desde"] == "2025-10" and r["cobertura"]["meses"] == 3
    assert sum(x["canjes"] for x in r["meses"]) == 3 * 250


def test_los_blobs_de_cada_mes_y_de_cada_cliente():
    d, n = _datos(n=100)
    meses, cli = lo.blobs(d, lo.mes_abs("2026-12"))
    assert [c for c, _i, _x in meses] == [f"loyalty:2026-{m:02d}" for m in range(1, 13)]
    clave, ids, cols = meses[2]
    assert list(ids) == sorted(ids) and cols["canjes"].sum() == n // 2
    assert cli["clave"] == "loyalty:clientes" and len(cli["ids"]) == n
    k = list(cli["ids"]).index(7_000_000)                        # canjeó en marzo
    assert cli["cols"]["canjeados"][k] == 500 and cli["cols"]["ultimo_canje"][k] == 202603
    assert cli["cols"]["ultimo_canje"][list(cli["ids"]).index(7_000_001)] == 0


def test_el_resumen_no_trae_ids():
    d, _n = _datos(n=200)
    r = lo.calcular(d)
    assert r["T"] == "2026-12" and r["cobertura"]["socios_vip"] == 200 and r["cobertura"]["pct"] == 100.0
    assert "7000001" not in str(r)
    assert "Acá va" in lo.calcular(lo.Datos([], [1], [lo.mes_abs("2026-01")], [10]))["aca_va"]
