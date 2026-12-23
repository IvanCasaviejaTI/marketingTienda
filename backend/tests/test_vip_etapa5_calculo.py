"""Clientes VIP, etapa 5: las cuentas del trabajo aparte (vip_resumenes/etapa5.py y su enganche en calculo.py), contra
cuentas a mano o a fuerza bruta: las transiciones de estado, el margen por artículo (cierra al peso), los vecinos, lo
que compran de menos, el techo, las primeras compras, los puentes y las ofertas. Y una corrida entera con datos
INVENTADOS (números de cliente que no existen y un puente plantado: quien compra vino tinto empieza con quesos), en la
que ningún bloque agregado trae un número de cliente."""
from __future__ import annotations

import asyncio
import gzip
import json
import random
from datetime import date

import numpy as np
import pytest

import vip_detalle_inventado as vi
from app.services.vip_resumenes import calculo, etapa5 as e5
from app.services.vip_resumenes import oportunidad as op
from app.services.vip_resumenes import plan as pl
from app.services.vip_resumenes import reglas


# ---------------------------------------------------------------------------
# Estados mes a mes
# ---------------------------------------------------------------------------

def test_la_matriz_de_transicion_a_mano():
    ids_a = np.array([1, 2, 3, 4], np.int64)
    est_a = np.array([0, 0, 4, 5], np.uint8)          # Creciendo, Creciendo, En riesgo, Perdido
    ids_b = np.array([1, 3, 4, 9], np.int64)
    est_b = np.array([1, 0, 6, 2], np.uint8)          # Estable, Creciendo, Sin datos (fuera), Nuevo
    m = e5.matriz(ids_a, est_a, ids_b, est_b)
    esperada = np.zeros((7, 7), np.int64)
    esperada[0, 1] = 1        # el 1: Creciendo → Estable
    esperada[0, 6] = 1        # el 2: salió de la lista
    esperada[4, 0] = 1        # el 3: En riesgo → Creciendo
    esperada[5, 6] = 1        # el 4: queda «Sin datos»: salió
    esperada[6, 2] = 1        # el 9: entró como Nuevo
    assert (m == esperada).all()


def _estados_inventados(meses: int, n: int = 400, semilla: int = 3) -> dict[int, tuple]:
    rnd = np.random.default_rng(semilla)
    por_mes = {}
    ids_todos = np.arange(5_000_000, 5_000_000 + 13 * (n + 200), 13, dtype=np.int64)
    for m in range(meses):
        en = rnd.random(len(ids_todos)) < 0.7
        ids = ids_todos[en]
        por_mes[100 + m] = (ids, rnd.integers(0, 6, len(ids)).astype(np.uint8),
                            rnd.integers(1_000, 90_000, len(ids)).astype(np.int64))
    return por_mes


def test_los_estados_contra_la_fuerza_bruta():
    por_mes = _estados_inventados(20)
    T = 119

    def a_mano(a, b) -> np.ndarray:
        m = np.zeros((7, 7), np.int64)
        da = dict(zip(por_mes[a][0].tolist(), por_mes[a][1].tolist()))
        db = dict(zip(por_mes[b][0].tolist(), por_mes[b][1].tolist()))
        for i, e in da.items():
            m[e, db.get(i, 6)] += 1
        for i, e in db.items():
            if i not in da:
                m[6, e] += 1
        return m
    matrices = {m: a_mano(m - 1, m) for m in range(T - 11, T + 1)}
    junta = sum(matrices.values())
    P = junta[:6] / junta[:6].sum(1, keepdims=True)
    entradas = np.mean([x[6, :6] for x in matrices.values()], axis=0)
    n_T = np.bincount(por_mes[T][1], minlength=6)
    esperado = n_T @ P
    esperado[:6] += entradas
    b = e5.bloque_estados(T, por_mes)
    assert b["disponible"] and b["P"]["matrices"] == 12
    assert b["matriz"]["clientes"] == a_mano(T - 1, T).tolist()
    assert [[round(x, 1) for x in fila] for fila in (100 * P).tolist()] == b["P"]["proporciones"]
    assert [e["clientes"] for e in b["esperado"]["estados"]] == [round(x) for x in esperado.tolist()]
    for e in b["esperado"]["estados"]:
        assert e["desde"] <= e["clientes"] <= e["hasta"]
    assert len(b["prueba_hacia_atras"]["meses"]) == 6 and len(b["prueba_hacia_atras"]["errores"]) == 6
    # La venta en juego: gasto mensual de cada estado × la probabilidad de pasar a En riesgo o Perdido.
    est, v12 = por_mes[T][1], por_mes[T][2]
    creciendo = next(x for x in b["en_juego"]["filas"] if x["estado"] == "Creciendo")
    assert creciendo["venta_en_juego"] == round(v12[est == 0].sum() / 12 * (P[0, 4] + P[0, 5]))
    assert {x["estado"] for x in b["en_juego"]["filas"]} == {"Creciendo", "Estable", "Nuevo", "Bajando"}
    # El Δventa de cada celda, con la venta de cada cliente en los dos meses.
    vt = {i: 100.0 for i in range(10**7)}

    def venta(a, ids):
        return np.full(len(ids), 100.0 if a == T else 40.0)
    b = e5.bloque_estados(T, por_mes, venta)
    m_T = np.array(b["matriz"]["clientes"])
    assert b["matriz"]["delta_venta"] == (m_T * 60).tolist()
    del vt


def test_los_meses_sin_historia_no_entran_en_P_y_con_pocas_matrices_no_hay_rango():
    # Revisión: con 1 matriz el rango P10–P90 tenía ancho cero, y las transiciones de los primeros meses (sin los 6 meses
    # que necesita el estado) entraban en P.
    por_mes = _estados_inventados(20)
    b = e5.bloque_estados(101, por_mes)                 # 2 meses: una sola matriz
    assert b["P"]["matrices"] == 1
    assert all(e["desde"] is None and e["hasta"] is None for e in b["esperado"]["estados"])
    assert "Sin rango" in b["esperado"]["aviso"]
    # Con `desde` (el primer mes cargado + 6), las de antes no entran; la del mes se muestra igual, con su aviso.
    b = e5.bloque_estados(110, por_mes, desde=106)
    assert b["P"]["desde"] == "0008-11" and b["P"]["matrices"] == 5 and b["matriz"]["aviso"] is None
    assert b["esperado"]["estados"][0]["desde"] is not None
    assert all(p["mes"] >= "0008-11" for p in b["prueba_hacia_atras"]["meses"])
    corta = e5.bloque_estados(103, por_mes, desde=106)
    assert corta["P"] is None and corta["esperado"] is None and corta["en_juego"] is None
    assert corta["matriz"]["aviso"].startswith("Con menos de 6 meses") and corta["matriz"]["clientes"]
    assert "6 de historia" in corta["motivo"]


def test_sin_el_mes_anterior_no_hay_estados():
    por_mes = _estados_inventados(3)
    b = e5.bloque_estados(100, por_mes)
    assert not b["disponible"] and "Falta cómo estaban" in b["motivo"]
    b = e5.bloque_estados(102, por_mes)
    assert b["disponible"] and b["P"]["matrices"] == 2 and "Con 2 meses" in b["P"]["aviso"]


# ---------------------------------------------------------------------------
# Margen por artículo
# ---------------------------------------------------------------------------

def _descomponer(v1, q1, m1, v0, q0, m0, ok1=None, ok0=None, cat=None):
    n = len(v1)
    ok1 = np.ones(n, bool) if ok1 is None else np.asarray(ok1)
    ok0 = np.ones(n, bool) if ok0 is None else np.asarray(ok0)
    cat = np.zeros(n, np.int64) if cat is None else np.asarray(cat)
    return e5.descomponer_margen(np.array(v1, float), np.array(q1, float), np.array(m1, float), ok1,
                                 np.array(v0, float), np.array(q0, float), np.array(m0, float), ok0, cat,
                                 ["ALMACEN", "BEBIDAS"], [f"S{i}" for i in range(n)], [f"P{i}" for i in range(n)])


def test_el_margen_a_mano():
    # A: subió el precio de 10 a 12 con el mismo costo 8; se vendieron 10 (antes 10). B: bajó el costo de 5 a 4, vende
    # 20 (antes 10) a 6. C: nuevo. D: dejado.
    r = _descomponer(v1=[120, 120, 50, 0], q1=[10, 20, 5, 0], m1=[40, 40, 20, 0],
                     v0=[100, 60, 0, 30], q0=[10, 10, 0, 3], m0=[20, 10, 0, 9])
    ef = {e["efecto"]: e["pesos"] for e in r["efectos"]}
    # Precio = Σ q1 (p1 − p0) = 10 × 2 + 20 × 0 = 20. Costo = −Σ q1 (c1 − c0) = −(10 × 0 + 20 × (4 − 5)) = 20.
    assert ef["precio"] == 20 and ef["costo"] == 20
    # L = Σ q1 p0 / Σ q0 p0 = (10 × 10 + 20 × 6) / (100 + 60) = 220/160; volumen = (L − 1) × M0 = 0,375 × 30.
    assert ef["volumen"] == round(0.375 * 30)
    # Mezcla = Σ (q1 − q0) u0 − volumen = (0 × 2 + 10 × 1) − 11,25.
    assert ef["mezcla"] == round(10 - 11.25)
    assert ef["nuevos"] == 20 and ef["dejados"] == -9 and ef["sin_unidades"] == 0
    assert r["total"] == (40 + 40 + 20) - (20 + 10 + 9) == sum(ef.values())
    assert r["articulos"] == {"emparejados": 2, "nuevos": 1, "dejados": 1, "sin_unidades": 0, "sin_margen": 0}
    assert r["indice_cantidades"]["laspeyres"] == round(220 / 160, 4)


def test_el_margen_cierra_al_peso_y_es_el_de_python_puro():
    rnd = random.Random(7)
    n = 300
    v1, q1, m1, v0, q0, m0, cat = [], [], [], [], [], [], []
    for i in range(n):
        q0_, q1_ = rnd.choice([0, 0, 1, 2, 5, 10.5]), rnd.choice([0, 1, 3, 4, 7.25])
        p0, p1 = rnd.uniform(10, 500), rnd.uniform(10, 500)
        q0.append(q0_), q1.append(q1_)
        v0.append(round(q0_ * p0)), v1.append(round(q1_ * p1))
        m0.append(round(v0[-1] * rnd.uniform(-0.1, 0.4))), m1.append(round(v1[-1] * rnd.uniform(-0.1, 0.4)))
        cat.append(i % 2)
    v1[3], q1[3] = -50, 1          # una devolución
    r = _descomponer(v1, q1, m1, v0, q0, m0, cat=cat)
    total = round(sum(m1)) - round(sum(m0))
    assert r["total"] == total and sum(e["pesos"] for e in r["efectos"]) == total
    # Lo mismo a mano, con un for.
    precio = costo = a = b = mez = 0.0
    M0 = 0.0
    for i in range(n):
        if q1[i] > 0 and v1[i] > 0 and q0[i] > 0 and v0[i] > 0:
            p1, p0 = v1[i] / q1[i], v0[i] / q0[i]
            c1, c0 = (v1[i] - m1[i]) / q1[i], (v0[i] - m0[i]) / q0[i]
            precio += q1[i] * (p1 - p0)
            costo -= q1[i] * (c1 - c0)
            a += q1[i] * p0
            b += q0[i] * p0
            M0 += m0[i]
            mez += (q1[i] - q0[i]) * m0[i] / q0[i]
    vol = (a / b - 1) * M0
    ef = {e["efecto"]: e["pesos"] for e in r["efectos"]}
    # Redondeado a pesos, lo que se pierde va al efecto más grande (son 7: a lo sumo 4 pesos).
    for nombre, a_mano in (("precio", precio), ("costo", costo), ("volumen", vol), ("mezcla", mez - vol)):
        assert abs(ef[nombre] - a_mano) <= 4, nombre
    # Por categoría, la suma de los totales da el total.
    assert sum(c["total"] for c in r["categorias"]) == total
    for c in r["categorias"]:
        assert sum(c[k] for k in ("precio", "costo", "volumen", "mezcla", "nuevos", "dejados", "sin_unidades")) == c["total"]
    # El rango va de Laspeyres a Paasche: contiene lo de Laspeyres (redondeado).
    for e in r["efectos"]:
        if e["rango"]:
            assert e["rango"][0] - 4 <= e["pesos"] <= e["rango"][1] + 4, e["efecto"]


def test_el_margen_por_categoria_es_el_de_cada_categoria_sola():
    rnd = np.random.default_rng(11)
    n = 400
    q0, q1 = rnd.integers(1, 9, n).astype(float), rnd.integers(1, 9, n).astype(float)
    v0, v1 = np.rint(q0 * rnd.uniform(10, 90, n)), np.rint(q1 * rnd.uniform(10, 90, n))
    m0, m1 = np.rint(v0 * rnd.uniform(0, 0.4, n)), np.rint(v1 * rnd.uniform(0, 0.4, n))
    cat = rnd.integers(0, 2, n)
    r = _descomponer(v1, q1, m1, v0, q0, m0, cat=cat)
    for c in r["categorias"]:
        k = ["ALMACEN", "BEBIDAS"].index(c["categoria"])
        en = cat == k
        a_mano = e5._efectos(v1[en], q1[en], m1[en], v0[en], q0[en], m0[en])
        for nombre in ("precio", "costo", "volumen", "mezcla"):
            assert abs(c[nombre] - a_mano[nombre]) <= 4, (c["categoria"], nombre)
        assert c["total"] == round(m1[en].sum()) - round(m0[en].sum())


def test_las_tasas_de_los_puentes_a_fuerza_bruta():
    B, _act = _bits_inventados(NC=120, K=4, M=24, semilla=4)
    rnd = np.random.default_rng(8)
    cli_de, sub_de, bits_de = [], [], []
    for c in range(120):
        for s in range(5):
            b = sum(1 << m for m in range(24) if rnd.random() < 0.4)
            if b:
                cli_de.append(c), sub_de.append(s), bits_de.append(b)
    pares = (np.array(cli_de, np.uint16), np.array(sub_de, np.int32), np.array(bits_de, np.uint32))
    puentes = [[(1, 0, 0, 0, 0, 0, 0), (3, 0, 0, 0, 0, 0, 0)], [], [(1, 0, 0, 0, 0, 0, 0)], [(4, 0, 0, 0, 0, 0, 0)]]
    T, hay = 23, np.ones(24, bool)
    r = e5.tasas_de_puente(puentes, B, pares, T, hay)
    for (s, k), (n_pop, n_ent) in r.items():
        pob = ent = 0
        for m in range(max(T - 14, 11), T - 3 + 1):
            for c, s_, b in zip(cli_de, sub_de, bits_de):
                if s_ != s or not (b >> m) & 1:
                    continue
                compro = [bool(int(B[c, k]) >> x & 1) for x in range(24)]
                if not any(compro[m - 11:m + 1]):
                    pob += 1
                    ent += any(compro[m + 1:m + 4])
        assert (n_pop, n_ent) == (pob, ent), (s, k)
    assert set(r) == {(1, 0), (3, 0), (1, 2), (4, 3)}


def test_las_tasas_de_los_dos_cortes_en_una_pasada_dan_lo_mismo_que_de_a_uno():
    """El trabajo aparte cuenta las tasas de ahora y las de la prueba hacia atrás juntas (23/12/2026, para bajar la CPU
    de la carga del mes): con puentes distintos en cada corte, una subcategoría sin pares y un mes sin cargar, da lo
    mismo que contar cada corte solo, y lo mismo que a fuerza bruta."""
    B, _act = _bits_inventados(NC=150, K=5, M=30, semilla=9)
    rnd = np.random.default_rng(12)
    cli_de, sub_de, bits_de = [], [], []
    for c in range(150):
        for s in range(6):
            b = sum(1 << m for m in range(30) if rnd.random() < 0.35)
            if b:
                cli_de.append(c), sub_de.append(s), bits_de.append(b)
    pares = (np.array(cli_de, np.uint16), np.array(sub_de, np.int32), np.array(bits_de, np.uint32))
    hay = np.ones(30, bool)
    hay[4] = False                                       # un hueco: los meses que lo necesitan no cuentan
    sin_pares = 9                                        # una subcategoría puente sin ningún par
    ahora = [[(1, 0, 0, 0, 0, 0, 0), (sin_pares, 0, 0, 0, 0, 0, 0)], [(2, 0, 0, 0, 0, 0, 0)], [],
             [(5, 0, 0, 0, 0, 0, 0)], []]
    atras = [[(1, 0, 0, 0, 0, 0, 0)], [], [(3, 0, 0, 0, 0, 0, 0), (4, 0, 0, 0, 0, 0, 0)], [(5, 0, 0, 0, 0, 0, 0)], []]
    T, Tb = 29, 29 - reglas.MESES_PRUEBA_ATRAS
    juntas = e5.tasas_de_puentes([(T, ahora), (Tb, atras)], B, pares, hay)
    assert juntas == [e5.tasas_de_puente(ahora, B, pares, T, hay), e5.tasas_de_puente(atras, B, pares, Tb, hay)]
    assert juntas[0][(sin_pares, 0)] == (0, 0)
    for corte, (Tc, puentes) in zip(juntas, ((T, ahora), (Tb, atras))):
        assert set(corte) == {(s, k) for k, filas in enumerate(puentes) for s, *_ in filas}
        for (s, k), (n_pop, n_ent) in corte.items():
            pob = ent = 0
            for m in range(max(Tc - 14, 11), Tc - 3 + 1):
                if not hay[m - 11:m + 4].all():
                    continue
                for c, s_, b in zip(cli_de, sub_de, bits_de):
                    if s_ != s or not (b >> m) & 1:
                        continue
                    compro = [bool(int(B[c, k]) >> x & 1) for x in range(30)]
                    if not any(compro[m - 11:m + 1]):
                        pob += 1
                        ent += any(compro[m + 1:m + 4])
            assert (n_pop, n_ent) == (pob, ent), (Tc, s, k)
    assert e5.tasas_de_puentes([(T, [[], []])], B, pares, hay) == [{}]


def test_sin_margen_de_un_articulo_no_entra_y_se_cuenta():
    r = _descomponer(v1=[100, 50], q1=[10, 5], m1=[30, 0], v0=[90, 40], q0=[10, 5], m0=[20, 0],
                     ok1=[True, False], ok0=[True, True])
    assert r["articulos"]["sin_margen"] == 1 and r["total"] == 10 and r["venta_con_margen"] == 100


# ---------------------------------------------------------------------------
# Vecinos, compra de menos y techo
# ---------------------------------------------------------------------------

def test_los_vecinos_son_los_de_la_fuerza_bruta():
    rnd = np.random.default_rng(5)
    V = rnd.gamma(1.0, 1000, (300, 8)).astype(np.float32) * (rnd.random((300, 8)) < 0.7)
    X = e5.perfil_de_compra(V)
    estrato = np.where(np.arange(300) < 150, 0, 3)
    NB = e5.vecinos(X, estrato, k=10, bloque=64)
    for i in rnd.choice(300, 25, replace=False).tolist():
        mismos = np.flatnonzero(estrato == estrato[i])
        d = [(0.5 * ((X[i] - X[j]) ** 2).sum(), j) for j in mismos if j != i]   # Hellinger²
        cerca = {j for _d, j in sorted(d)[:10]}
        assert set(NB[i].tolist()) == cerca
        assert all(estrato[j] == estrato[i] for j in NB[i])


def test_un_estrato_chico_se_junta_con_su_quintil_y_despues_con_todos():
    quintil = np.array([5] * 5 + [5] * 40 + [1] * 3)
    canal = np.array([1] * 5 + [0] * 40 + [0] * 3)
    est = e5.estratos(quintil, canal, np.ones(48, bool), k=30)
    assert set(est[:5].tolist()) == {105} and set(est[5:45].tolist()) == {15}   # Q5 × Ecommerce (5): busca en su quintil
    assert set(est[45:].tolist()) == {1000}                                   # Q1 (3): su quintil es chico, busca en todos
    X = e5.perfil_de_compra(np.random.default_rng(1).gamma(1.0, 100, (48, 4)))
    NB = e5.vecinos(X, est, k=30, quintil=quintil)
    assert all(quintil[j] == 5 for j in NB[0]) and 0 not in NB[0] and (NB[0] >= 0).all()
    assert set(NB[5].tolist()) <= set(range(5, 45)) and (NB[46] >= 0).sum() == 30


def test_compra_de_menos_a_mano():
    # 4 clientes, 2 categorías. El 0 tiene de parecidos a 1, 2 y 3: dos compran la categoría 1 (3.600 y 7.200 al año).
    V = np.array([[1200, 0], [1200, 3600], [1200, 7200], [1200, 0]], np.float32)
    NB = np.array([[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]], np.int32)
    p, med = e5.contra_parecidos(V, NB)
    assert p[0, 1] == pytest.approx(2 / 3) and med[0, 1] == pytest.approx((300 + 600) / 2)
    pos, cat, brecha, pc, medc, suyo = e5.compra_de_menos(V, p, med)
    pares = dict(zip(zip(pos.tolist(), cat.tolist()), brecha.tolist()))
    assert pares[(0, 1)] == pytest.approx(450 * 2 / 3)        # (mediana − 0) × parte de los parecidos
    assert (3, 1) in pares and (1, 1) not in pares            # el 1 compra 300 por mes: no es menos de un cuarto de 450
    assert (0, 0) not in pares


def test_un_cliente_nuevo_se_compara_por_mes_de_los_meses_que_lleva():
    # Revisión: un cliente que entró hace 2 meses y gasta $1.500 por mes en una categoría figuraba con $250 (÷ 12) y
    # «compraba de menos» que sus parecidos, que gastan $1.500 por mes durante 12 meses.
    V = np.array([[3000, 0], [18000, 600], [18000, 0], [18000, 600]], np.float32)
    NB = np.array([[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]], np.int32)
    meses = np.array([2, 12, 12, 12])
    p, med = e5.contra_parecidos(V, NB, meses=meses)
    assert med[0, 0] == pytest.approx(1500)
    pos, cat, *_r = e5.compra_de_menos(V, p, med, meses=meses)
    assert (0, 0) not in set(zip(pos.tolist(), cat.tolist()))
    p12, med12 = e5.contra_parecidos(V, NB)
    pos, cat, *_r = e5.compra_de_menos(V, p12, med12)
    assert (0, 0) in set(zip(pos.tolist(), cat.tolist()))       # ÷ 12: 250 por mes, menos de un cuarto de 1.500


def test_el_techo_a_mano():
    gasto = np.arange(1, 101, dtype=float)                    # 100 clientes, de 1 a 100
    tipo = np.array([0] * 60 + [1] * 40)
    p75, p90, nivel = e5.techo(gasto, [tipo * 10 + (np.arange(100) % 2), tipo], np.ones(100, bool))
    assert p75[0] == np.percentile(gasto[(tipo == 0) & (np.arange(100) % 2 == 0)], 75) and nivel[0] == 0
    # Con 30 por celda como mínimo, el tipo 1 (40 clientes, 20 por celda) sube a su tipo.
    assert nivel[70] == 1 and p90[70] == np.percentile(gasto[60:], 90)


# ---------------------------------------------------------------------------
# Primeras compras y puentes, a fuerza bruta
# ---------------------------------------------------------------------------

def _bits_inventados(NC=200, K=5, M=24, semilla=9):
    rnd = np.random.default_rng(semilla)
    B = np.zeros((NC, K), np.uint32)
    for c in range(NC):
        for k in range(K):
            desde = rnd.integers(0, M)
            for m in range(desde, M):
                if rnd.random() < (0.9 if k == 0 else 0.35):
                    B[c, k] |= np.uint32(1 << m)
    activos = np.zeros((NC, M), bool)
    for m in range(M):
        activos[:, m] = ((B >> np.uint32(m)) & np.uint32(1)).any(1)
    return B, activos


def test_las_primeras_compras_a_fuerza_bruta():
    B, activos = _bits_inventados()
    T, hay = 23, np.ones(24, bool)
    ev = e5.primeras_compras(B, activos, T, hay)
    a_mano = set()
    for c in range(B.shape[0]):
        for k in range(B.shape[1]):
            for m in range(12, T + 1):
                compro = [bool(int(B[c, k]) >> x & 1) for x in range(24)]
                if compro[m] and not any(compro[m - 12:m]) and activos[c, m - 12:m].sum() >= 6:
                    a_mano.add((c, k, m))
    assert set(zip(ev["cli"].tolist(), ev["cat"].tolist(), ev["mes"].tolist())) == a_mano
    gasto = np.ones(len(ev["cli"]))
    bloque = e5.bloque_primeras(ev, B, gasto, T, B.shape[1], [f"C{k}" for k in range(B.shape[1])])
    for x in bloque:
        k = int(x["categoria"][1:])
        evk = [(c, m) for c, kk, m in a_mano if kk == k]
        medibles = [(c, m) for c, m in evk if m + 3 <= T]
        volvieron = sum(1 for c, m in medibles if any(int(B[c, k]) >> x_ & 1 for x_ in range(m + 1, m + 4)))
        assert x["entradas"] == len(evk) and x["vuelven"]["medidos"] == len(medibles)
        assert x["vuelven"]["vuelven"] == volvieron


def test_las_entradas_por_mes_son_de_los_meses_que_se_midieron():
    # Revisión: los meses sin sus 12 anteriores no se miden, pero contaban como 0 en el promedio (÷ 12).
    B, activos = _bits_inventados(M=24)
    T, hay = 20, np.ones(24, bool)                    # de T−11 = 9 a 20: solo se miden de 12 a 20 (9 meses)
    ev = e5.primeras_compras(B, activos, T, hay)
    assert ev["medidos"] == list(range(12, 21))
    bloque = e5.bloque_primeras(ev, B, np.ones(len(ev["cli"])), T, B.shape[1], [f"C{k}" for k in range(B.shape[1])])
    for x in bloque:
        k = int(x["categoria"][1:])
        por_mes = [int(((ev["mes"] == m) & (ev["cat"] == k)).sum()) for m in range(12, 21)]
        assert x["por_mes"]["meses"] == 9 and x["por_mes"]["promedio"] == round(sum(por_mes) / 9, 1)
        assert x["por_mes"]["minimo"] == min(por_mes)
    # Un mes sin cargar adentro de la ventana tampoco cuenta.
    hay[15] = False
    ev = e5.primeras_compras(B, activos, 23, hay)
    assert ev["medidos"] == [12, 13, 14]                # de 15 a 23, el 15 está en sus 12 anteriores


def test_los_puentes_de_la_prueba_hacia_atras_son_los_que_se_sabian_entonces():
    # Revisión: la prueba hacia atrás de los puentes usaba los puentes y las tasas armados con los meses que después
    # medía. Ahora, en la misma pasada, se cuentan aparte los de Tb−11..Tb: son los mismos que contar con T = Tb.
    B, activos = _bits_inventados(NC=150, K=4, M=24)
    hay = np.ones(24, bool)
    rnd = np.random.default_rng(2)
    sub_cat = np.array([0, 0, 1, 1, 2, 3])
    cli_de, sub_de, bits_de = [], [], []
    for c in range(150):
        for s in range(6):
            b = sum(1 << m for m in range(24) if rnd.random() < 0.3)
            if b:
                cli_de.append(c), sub_de.append(s), bits_de.append(b)
    pares = (np.array(cli_de, np.int32), np.array(sub_de, np.int32), np.array(bits_de, np.uint32))
    T, Tb = 23, 20
    ev = e5.primeras_compras(B, activos, T, hay, desde=Tb - 11)
    cp = e5.contar_puentes(ev, B, activos, pares, 6, 4, T, hay, sub_cat, atras=Tb)
    solo_b = e5.contar_puentes(e5.primeras_compras(B, activos, Tb, hay), B, activos, pares, 6, 4, Tb, hay, sub_cat)
    for k in ("ent", "base", "n_ent", "n_base"):
        assert (cp["atras"][k] == solo_b[k]).all(), k
    solo = e5.contar_puentes(e5.primeras_compras(B, activos, T, hay), B, activos, pares, 6, 4, T, hay, sub_cat)
    for k in ("ent", "base", "n_ent", "n_base"):
        assert (cp[k] == solo[k]).all(), k


def test_los_puentes_a_fuerza_bruta():
    B, activos = _bits_inventados(NC=150, K=4, M=24)
    T, hay = 23, np.ones(24, bool)
    rnd = np.random.default_rng(2)
    S = 6
    sub_cat = np.array([0, 0, 1, 1, 2, 3])
    cli_de, sub_de, bits_de = [], [], []
    for c in range(150):
        for s in range(S):
            b = 0
            for m in range(24):
                if rnd.random() < 0.3:
                    b |= 1 << m
            if b:
                cli_de.append(c), sub_de.append(s), bits_de.append(b)
    pares = (np.array(cli_de, np.int32), np.array(sub_de, np.int32), np.array(bits_de, np.uint32))
    ev = e5.primeras_compras(B, activos, T, hay)
    cp = e5.contar_puentes(ev, B, activos, pares, S, 4, T, hay, sub_cat)
    ent = np.zeros((4, S), np.int64)
    base = np.zeros((4, S), np.int64)
    subs_de = {}
    for c, s, b in zip(*pares):
        subs_de.setdefault(int(c), []).append((int(s), int(b)))
    eventos = set(zip(ev["cli"].tolist(), ev["cat"].tolist(), ev["mes"].tolist()))
    for m in range(12, T + 1):
        for c in range(150):
            establecido = activos[c, m - 12:m].sum() >= 6
            for k in range(4):
                compro_k = any(int(B[c, k]) >> x & 1 for x in range(m - 12, m + 1))
                en_base = establecido and not compro_k
                entro = (c, k, m) in eventos
                for s, b in subs_de.get(c, []):
                    if b >> (m - 1) & 1:
                        if entro and sub_cat[s] != k:
                            ent[k, s] += 1
                        if en_base:
                            base[k, s] += 1
    assert (cp["ent"] == ent).all() and (cp["base"] == base).all()
    assert cp["n_ent"].sum() == len(eventos)


def test_elegir_dos_ofertas_en_categorias_distintas():
    c = np.array([0, 0, 0, 1, 1, 2])
    k = np.array([5, 5, 7, 3, 4, 9])
    puntaje = np.array([10.0, 30.0, 20.0, 1.0, 2.0, 5.0])
    e = e5.elegir_dos(c, k, puntaje)
    # Cliente 0: la categoría 5 vale 30 (la mejor de las dos) y después la 7 (20). Cliente 1: 4 y 3. Cliente 2: solo 9.
    assert sorted(e[1].tolist()) == [1, 4, 5] and sorted(e[2].tolist()) == [2, 3]


def test_calibrar_usa_la_tasa_del_tipo_en_una_banda_chica():
    bandas = np.array([0] * 100 + [1] * 10)
    hits = np.array([True] * 40 + [False] * 60 + [True] * 10)
    cal = e5.calibrar({op.COMPRA_DE_MENOS: (bandas, hits)}, False)["compra_de_menos"]
    assert cal["n"] == 110 and cal["compraron"] == 50
    assert cal["bandas"][0]["tasa"] == 0.4 and not cal["bandas"][0]["usa_tipo"]
    assert cal["bandas"][1]["usa_tipo"] and cal["bandas"][1]["tasa"] == round(50 / 110, 4)
    assert cal["bandas"][1]["n"] == 10


# ---------------------------------------------------------------------------
# Una corrida entera con datos inventados
# ---------------------------------------------------------------------------

IDS = [7_301_337 + 13 * k for k in range(400)]          # números de cliente que no existen
MESES = [f"2025-{m:02d}" for m in range(1, 13)] + [f"2026-{m:02d}" for m in range(1, 11)]
CATEGORIAS = {"ALMACEN": ["ARROZ", "FIDEOS"], "BEBIDAS": ["AGUAS", "GASEOSAS"], "VINOS": ["TINTOS", "BLANCOS"],
              "QUESOS": ["DUROS", "BLANDOS"], "FIAMBRERIA": ["JAMON", "SALAMES"], "LIMPIEZA": ["JABONES", "LAVANDINA"]}


NUEVOS = [8_401_337 + 13 * k for k in range(12)]       # clientes inventados que empiezan en septiembre 2026


def lineas_con_un_puente(semilla: int = 21, puente_desde: int = 0, nuevos: tuple = ()) -> list[dict]:
    """22 meses de 400 clientes inventados. Plantado: quien compró vino tinto un mes y no compraba quesos empieza con
    quesos al mes siguiente el 35% de las veces (la base, 1%; con `puente_desde`, solo desde ese mes); los regulares de
    fiambrería dejan de venir en el último trimestre uno de cada tres. `nuevos`: clientes que empiezan a comprar 2 meses
    antes del último (gastan como los demás, pero solo esos 2 meses)."""
    rnd = random.Random(semilla)
    lineas = []
    todos = list(IDS) + list(nuevos)
    quesos = {i: rnd.random() < 0.3 for i in todos}
    tinto_antes = {i: False for i in todos}
    for im, mes in enumerate(MESES):
        for n, i in enumerate(todos):
            if i in nuevos and im < len(MESES) - 2:
                continue
            cats = ["ALMACEN"]
            if rnd.random() < 0.8:
                cats.append("BEBIDAS")
            if rnd.random() < 0.35:
                cats.append("VINOS")
            if not quesos[i] and (rnd.random() < (0.35 if tinto_antes[i] and im >= puente_desde else 0.01)):
                quesos[i] = True
            if quesos[i] and rnd.random() < 0.8:
                cats.append("QUESOS")
            if n % 3 == 0 and not (n % 9 == 0 and im >= len(MESES) - 3):
                cats.append("FIAMBRERIA")
            if rnd.random() < 0.4:
                cats.append("LIMPIEZA")
            tinto_antes[i] = False
            dia = 1 + (n * 7 + im) % 27
            for cat in cats:
                sub = CATEGORIAS[cat][0] if cat != "VINOS" or rnd.random() < 0.6 else CATEGORIAS[cat][1]
                if sub == "TINTOS":
                    tinto_antes[i] = True
                venta = float(rnd.randint(300, 3000) * (3 if n < 24 else 1))
                lineas.append({"cliente": i, "fecha": f"{mes}-{dia:02d}", "ticket": f"T{i}{im}", "sku": f"{cat[:3]}{sub[:3]}",
                               "producto": f"{sub.title()} de la casa", "categoria": cat, "subcategoria": sub,
                               "marca": "M", "mp": "no", "venta": venta, "unidades": float(rnd.randint(1, 4))})
    return lineas


@pytest.fixture(scope="module")
def corrida():
    lineas = lineas_con_un_puente()
    cargas = {1: ("inventada", MESES, "lista", lineas)}
    f = vi.FuenteEnMemoria(cargas, por_parte=5000, con_margen=(1,), dias=True)
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    r = asyncio.run(calculo.calcular(p, f, corrida=1, calculado="2026-12-22T10:00:00-03:00"))
    bloques = {clave: json.loads(gzip.decompress(datos)) for clave, _m, b, datos, _h in r["filas"]
               if b in ("estados", "dias", "margen", "oportunidades")}
    return r, bloques, lineas


@pytest.fixture(scope="module")
def corrida_revision():
    """Los mismos clientes inventados con lo que encontró la revisión: el puente de tinto a quesos solo en los últimos 3
    meses (después del mes de la prueba hacia atrás), 12 clientes que empiezan en septiembre 2026 y un artículo de
    octubre con alguna línea sin costo (margen_sabe = 0)."""
    lineas = lineas_con_un_puente(puente_desde=len(MESES) - 3, nuevos=tuple(NUEVOS))
    cargas = {1: ("inventada", MESES, "lista", lineas)}
    f = vi.FuenteEnMemoria(cargas, por_parte=5000, con_margen=(1,), dias=True,
                           sin_costo=frozenset({("QUEDUR", "2026-10")}))
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    r = asyncio.run(calculo.calcular(p, f, corrida=1, calculado="2026-12-22T10:00:00-03:00"))
    bloques = {clave: json.loads(gzip.decompress(datos)) for clave, _m, b, datos, _h in r["filas"]
               if b in ("margen", "oportunidades")}
    return r, bloques, lineas


def test_la_prueba_hacia_atras_de_los_puentes_no_ve_el_futuro(corrida_revision):
    # Revisión: los puentes y sus tasas de la prueba hacia atrás salían de los mismos meses que después se medían. Con
    # un puente que aparece recién después del mes de la prueba, la prueba no tiene ningún puente con qué medir.
    _r, bloques, _l = corrida_revision
    o = bloques["oportunidades:2026-10"]
    quesos = next(x for x in o["puentes"] if x["clave"] == "QUESOS")
    assert any(p["clave"] == "TINTOS" for p in quesos["puentes"])          # el puente de hoy está
    assert o["ofertas"]["calibracion"]["puente"]["n"] == 0                 # pero en Tb no se sabía


def test_un_cliente_nuevo_no_se_compara_con_12_meses_que_no_tuvo(corrida_revision):
    r, bloques, lineas = corrida_revision
    o = op.leer(r["oportunidades"][0][1])
    b = bloques["oportunidades:2026-10"]
    for i in NUEVOS:
        venta = sum(ln["venta"] for ln in lineas if ln["cliente"] == i)
        assert abs(o.gasto[o.posicion(i)] - venta / 2) <= 1                # su gasto mensual, de 2 meses (no ÷ 12)
    nuevos = {o.posicion(i) for i in NUEVOS} - {None}
    assert len(nuevos) == len(NUEVOS) and not nuevos & set(o.m_pos)        # ninguno «compra de menos»
    assert b["compran_de_menos"]["nuevos_sin_comparar"] == len(NUEVOS)


def test_un_articulo_con_una_linea_sin_costo_queda_sin_margen(corrida_revision):
    _r, bloques, _l = corrida_revision
    c = bloques["margen:2026-10"]["comparaciones"]["mes_anterior"]
    assert c["disponible"] and c["articulos"]["sin_margen"] >= 1
    assert all(a[0] != "QUEDUR" for a in c["por_precio"] + c["por_costo"])
    assert sum(e["pesos"] for e in c["efectos"]) == c["total"]


def test_la_corrida_arma_los_bloques_de_cada_mes(corrida):
    r, bloques, _l = corrida
    for mes in MESES:
        for b in ("estados", "dias", "margen"):
            assert f"{b}:{mes}" in bloques, (b, mes)
    # Las oportunidades, solo del último mes (y su blob, con ids, aparte).
    assert [k for k in bloques if k.startswith("oportunidades:")] == ["oportunidades:2026-10"]
    assert len(r["oportunidades"]) == 1 and r["oportunidades"][0][0] == date(2026, 10, 1)
    assert r["resumen"]["bytes_oportunidades"] == len(r["oportunidades"][0][1])


def test_ningun_bloque_agregado_trae_un_numero_de_cliente(corrida):
    _r, bloques, _l = corrida
    texto = json.dumps(bloques)
    for i in IDS:
        assert str(i) not in texto


def test_el_puente_plantado_aparece(corrida):
    _r, bloques, _l = corrida
    o = bloques["oportunidades:2026-10"]
    quesos = next(x for x in o["puentes"] if x["clave"] == "QUESOS")
    tintos = next(p for p in quesos["puentes"] if p["clave"] == "TINTOS")
    assert tintos["lift"] >= reglas.PUENTE_LIFT and tintos["lift_desde"] > 1 and tintos["entraron_con"] >= 20
    assert tintos["producto"]["representativo"] and tintos["producto"]["nombre"] == "Tintos de la casa"
    assert tintos["categoria_de_la_subcategoria"] == "VINOS"
    primera = next(x for x in o["primera_compra"] if x["clave"] == "QUESOS")
    assert primera["entradas"] > 0 and primera["vuelven"]["medidos"] > 0


def test_las_ofertas_con_su_prueba_hacia_atras(corrida):
    r, bloques, _l = corrida
    of = bloques["oportunidades:2026-10"]["ofertas"]
    assert not of["sin_prueba"] and of["clientes_con_oferta"] > 0
    cal = of["calibracion"]
    assert cal["volver"]["n"] > 0 and cal["puente"]["n"] > 0
    # La confianza de cada banda está entre 0 y 1 y su rango la contiene.
    for t in cal.values():
        for b in t["bandas"]:
            if b["tasa"] is not None:
                assert b["desde_ic"] <= b["tasa"] <= b["hasta_ic"]
    o = op.leer(r["oportunidades"][0][1])
    assert list(o.ids) == sorted(o.ids) and set(o.ids) <= set(IDS)
    con = [i for i in range(len(o)) if o.ofertas(i)]
    assert con
    for i in con:
        ofs = o.ofertas(i)
        assert len({x["cat"] for x in ofs}) == len(ofs) <= 2
        for x in ofs:
            assert 0 <= x["confianza"]["tasa"] <= 1 and x["valor"] > 0 and x["tipo"] in op.TIPOS
            if x["tipo"] == "puente":
                assert x["puente_sub"] >= 0
            else:
                assert x["puente_sub"] == -1
    # Los que dejaron fiambrería en el último trimestre (uno de cada 9) tienen «volver» a fiambrería.
    dejaron = [IDS[n] for n in range(0, len(IDS), 9)]
    vuelven = [o.posicion(i) for i in dejaron if o.posicion(i) is not None]
    assert any(x["tipo"] == "volver" and x["categoria"]["clave"] == "FIAMBRERIA" for i in vuelven for x in o.ofertas(i))


def test_el_margen_de_la_corrida_cierra_y_dice_su_fuente(corrida):
    _r, bloques, _l = corrida
    b = bloques["margen:2026-10"]
    assert b["sin_filtrar"] and b["fuente_del_mes"] == "archivo"
    for nombre in ("anio_anterior", "mes_anterior"):
        c = b["comparaciones"][nombre]
        assert c["disponible"] and sum(e["pesos"] for e in c["efectos"]) == c["total"]
        assert c["cobertura_pct"] is not None and c["fuente"] == {"mes": "archivo", "comparacion": "archivo"}


def test_dias_y_estados_de_la_corrida(corrida):
    _r, bloques, _l = corrida
    d = bloques["dias:2026-10"]
    assert d["semana"]["disponible"] and d["semana"]["meses_en_doce"] == 12 and d["diaria"]["disponible"]
    assert d["canal"]["semana"]["disponible"] and d["canal"]["mes"]["disponible"]
    e = bloques["estados:2026-10"]
    assert e["disponible"] and e["P"]["matrices"] == 12
    for fila in e["P"]["proporciones"]:
        assert sum(fila) == pytest.approx(100, abs=0.5) or sum(fila) == 0


def test_sin_la_columna_del_margen_va_el_costo_y_si_no_aca_va():
    lineas = lineas_con_un_puente()
    cargas = {1: ("inventada", MESES, "lista", lineas)}
    f = vi.FuenteEnMemoria(cargas, por_parte=5000)          # sin la columna «margen»
    costos = vi.costos_de(lineas)
    # El costo del último mes y del mismo mes del año anterior (una carga de costos inventada, la 9).
    for mes in ("2026-10", "2025-10"):
        lin = "\n".join(f"{s};{c}" for s, c in sorted(costos[mes].items())) + "\n"
        f.costos_guardados[(vi.mes_abs(mes), 9)] = gzip.compress(lin.encode())
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {},
                      costos={vi.mes_abs("2026-10"): 9, vi.mes_abs("2025-10"): 9})
    assert p["costos"] == {vi.mes_abs("2026-10"): 9, vi.mes_abs("2025-10"): 9}
    r = asyncio.run(calculo.calcular(p, f, corrida=1, calculado="x"))
    b = {c: json.loads(gzip.decompress(d)) for c, _m, bl, d, _h in r["filas"] if bl == "margen"}
    oct26 = b["margen:2026-10"]
    assert oct26["fuente_del_mes"] == "costos"
    anio = oct26["comparaciones"]["anio_anterior"]
    assert anio["disponible"] and anio["fuente"] == {"mes": "costos", "comparacion": "costos"}
    # El margen del mes entero sale de los costos (el que usa el informe del mes cuando el archivo no lo trae), el
    # mismo que el de la comparación.
    assert oct26["del_mes"]["fuente"] == "costos" and oct26["del_mes"]["margen"] == anio["margen_articulos"]
    assert 0 < oct26["del_mes"]["cobertura_pct"] <= 100
    # Septiembre no trae margen ni costo: no tiene margen del mes.
    assert "del_mes" not in b["margen:2026-09"]
    assert sum(e["pesos"] for e in anio["efectos"]) == anio["total"]
    mes_ant = oct26["comparaciones"]["mes_anterior"]
    assert not mes_ant["disponible"] and mes_ant["quien"] == "Fidelidad" and mes_ant["sin_margen"] == ["2026-09"]
    assert b["margen:2026-09"]["comparaciones"]["anio_anterior"]["aca_va"].startswith("Acá va")
    # Revisión: el archivo de septiembre traía el margen (está en el de cada categoría): no falta ningún dato, hay que
    # volver a cargar el mismo archivo.
    assert mes_ant["volver_a_cargar"] == ["2026-09"] and mes_ant["como"] == calculo.COMO_RECARGAR
    assert "volver a cargar el mismo archivo" in mes_ant["aca_va"]
    # Revisión: un mes que nunca se cargó no «se cargó sin código de artículo».
    jun = b["margen:2025-06"]["comparaciones"]["anio_anterior"]
    assert jun["motivo"] == "no disponible: no hay datos de junio 2024 (el primer mes cargado es enero 2025)"
    assert "sin código" not in b["margen:2025-01"]["comparaciones"]["mes_anterior"]["motivo"]


def test_la_huella_cambia_con_los_costos_del_mes_el_siguiente_y_el_del_anio_siguiente():
    # Revisión: una carga de costos rearmaba los 24 meses de la ventana; el costo de un mes solo entra en su margen y en
    # el de los meses que se comparan con él (el siguiente y el mismo del año siguiente).
    cargas = [pl.Carga(1, tuple(MESES), "lista")]
    indice = {(1, t): (1, 1) for t in (pl.CMC, pl.CS, pl.PM, pl.PRODUCTOS)}
    p_sin = pl.armar_plan(cargas, indice, {})
    p_con = pl.armar_plan(cargas, indice, {}, costos={vi.mes_abs("2025-06"): 4})
    sin, con = p_sin["huellas"], p_con["huellas"]
    cambiaron = sorted(m for m in sin if sin[m] != con[m])
    m = vi.mes_abs("2025-06")
    assert cambiaron == [m, m + 1, m + 12]
    assert pl.armar_plan(cargas, indice, {}, costos={})["huellas"] == sin
    # La huella propia de cada mes (la de sus oportunidades) no cambia con los costos.
    assert p_sin["propias"] == p_con["propias"] and len(set(p_sin["propias"].values())) == len(MESES)


def test_los_costos_de_un_mes_de_a_tandas():
    # Revisión: el margen de los costos se armaba línea por línea con un np.clip por artículo. Ahora va de una vez; si
    # un sku viene dos veces vale el último, y los que no son un número o no son de ningún artículo no entran.
    d_sku = {b"A1": 0, b"B2": 1, b"C3": 2}
    t1 = gzip.compress(b"A1;10.5\nB2;3\nZZ;9\n")
    t2 = gzip.compress(b"A1;11\nC3;nan\nB2;x\n")
    ks, cs = calculo.costos_del_mes([t1, t2], d_sku)
    assert dict(zip(ks.tolist(), cs.tolist())) == {0: 11.0}
    ks, cs = calculo.costos_del_mes([gzip.compress(b"B2;3\nA1;2.25\n")], d_sku)
    assert dict(zip(ks.tolist(), cs.tolist())) == {0: 2.25, 1: 3.0}
