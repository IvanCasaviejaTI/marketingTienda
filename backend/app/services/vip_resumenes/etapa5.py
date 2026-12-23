"""Clientes VIP, etapa 5: las cuentas que necesitan numpy (solo las importa el trabajo aparte, calculo.py).

Carolina Andreani y Emilia Perdomo (Fidelidad, tarjeta #19). Sin promociones en ninguna parte: lo que se le ofrece a un
cliente es qué categoría o producto, no un descuento.

1. Estados mes a mes (`bloque_estados`): de qué estado a qué estado pasan los clientes (Creciendo, Estable, Nuevo,
   Bajando, En riesgo, Perdido, más «Entró a la lista» y «Salió de la lista»), la matriz P (las 12 matrices mensuales
   juntas, normalizadas por fila), lo que se espera del mes siguiente con su rango (P10–P90 de proyectar con cada una
   de las 12), la prueba hacia atrás de 6 meses y la venta en juego.
2. Margen por artículo (`descomponer_margen`): cuánto de la variación del margen es precio, costo, volumen y mezcla
   (Laspeyres, con Paasche como sensibilidad), más los nuevos, los dejados y los sin unidades. Cierra al peso.
3. Oportunidades (`oportunidades`): vecinos por perfil de compra (Hellinger, por estrato de quintil × canal, en bloques
   de 256), lo que compran de menos contra sus parecidos, el techo (P75–P90 de los clientes como él), la primera compra
   en una categoría, los puentes y la próxima mejor oferta de cada cliente con su confianza calibrada hacia atrás.

Todo lo agregado sale sin ningún id; lo de cada cliente va en el blob de oportunidad.py (su propia tabla).
"""
from __future__ import annotations

import math

import numpy as np

from app.services.clientes_vip_reglas import _cerrar_al_peso
from app.services.vip_resumenes import oportunidad as op
from app.services.vip_resumenes import reglas

ESTADOS = list(reglas.ESTADOS[:6])        # los 6 de la etapa 1 (sin «Sin datos»)
ENTRO, SALIO = 6, 6                         # la fila «Entró a la lista» y la columna «Salió de la lista»
NOMBRES_FILA = ESTADOS + ["Entró a la lista"]
NOMBRES_COLUMNA = ESTADOS + ["Salió de la lista"]
MALOS = [ESTADOS.index("En riesgo"), ESTADOS.index("Perdido")]


def _r(x, d: int = 1):
    if x is None:
        return None
    x = float(x)
    return None if not math.isfinite(x) else round(x, d)


def _pct(x, base, d: int = 1):
    return None if not base else _r(100 * float(x) / float(base), d)


# ---------------------------------------------------------------------------
# 1. Estados mes a mes
# ---------------------------------------------------------------------------

def matriz(ids_a: np.ndarray, est_a: np.ndarray, ids_b: np.ndarray, est_b: np.ndarray) -> np.ndarray:
    """La matriz de transición de a (mes anterior) a b (mes): 7 × 7, filas 6 estados + «Entró a la lista», columnas 6
    estados + «Salió de la lista». Los ids van ordenados; «Sin datos» cuenta como fuera de la lista."""
    a_en = est_a < 6
    b_en = est_b < 6
    ia, ea = ids_a[a_en], est_a[a_en].astype(np.int64)
    ib, eb = ids_b[b_en], est_b[b_en].astype(np.int64)
    m = np.zeros((7, 7), np.int64)
    pos = np.searchsorted(ib, ia)
    esta = (pos < len(ib)) & (ib[np.minimum(pos, max(len(ib) - 1, 0))] == ia) if len(ib) else np.zeros(len(ia), bool)
    dest = np.where(esta, eb[np.minimum(pos, max(len(ib) - 1, 0))] if len(ib) else 0, SALIO)
    np.add.at(m, (ea, dest), 1)
    pos_b = np.searchsorted(ia, ib)
    vino = (pos_b < len(ia)) & (ia[np.minimum(pos_b, max(len(ia) - 1, 0))] == ib) if len(ia) else np.zeros(len(ib), bool)
    np.add.at(m, (np.full(int((~vino).sum()), ENTRO), eb[~vino]), 1)
    return m


def celdas(ids_a, est_a, ids_b, est_b) -> tuple[np.ndarray, np.ndarray]:
    """(ids de todos los de a o b, celda fila × 7 + columna de cada uno), para sumar la venta por celda."""
    a_en, b_en = est_a < 6, est_b < 6
    ia, ea = ids_a[a_en], est_a[a_en].astype(np.int64)
    ib, eb = ids_b[b_en], est_b[b_en].astype(np.int64)
    todos = np.union1d(ia, ib)
    fila = np.full(len(todos), ENTRO, np.int64)
    col = np.full(len(todos), SALIO, np.int64)
    fila[np.searchsorted(todos, ia)] = ea
    col[np.searchsorted(todos, ib)] = eb
    return todos, fila * 7 + col


def normalizar(m: np.ndarray) -> np.ndarray:
    """Las filas de estados (0..5) de una o más matrices sumadas, como proporciones (filas sin nadie: ceros)."""
    filas = m[:6].astype(np.float64)
    tot = filas.sum(1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(tot > 0, filas / tot, 0.0)


def proyectar(n: np.ndarray, P: np.ndarray, entradas: np.ndarray) -> np.ndarray:
    """Lo esperado del mes siguiente: n·P (los 6 estados y la columna «Salió») más las entradas a cada estado."""
    salida = n.astype(np.float64) @ P
    salida[:6] += entradas
    return salida


# Con menos matrices que esto, lo esperado del mes siguiente va sin rango (el P10–P90 de 1 o 2 matrices no dice nada).
MATRICES_PARA_RANGO = 3
# El estado de un cliente compara sus últimos 3 meses con los 3 de antes: hacen falta 6 meses de historia.
MESES_PARA_EL_ESTADO = 6
HISTORIA_CORTA = ("Con menos de 6 meses cargados antes, el estado de cada cliente no se puede medir bien (sus últimos 3 "
                  "meses contra los 3 de antes: sin esos, casi todos salen «Creciendo»). La matriz de {mes} es "
                  "orientativa y no entra en P ni en la prueba hacia atrás.")


def bloque_estados(T: int, por_mes: dict[int, tuple], venta=None, guardadas: dict | None = None,
                   desde: int | None = None) -> dict:
    """El bloque «estados:AAAA-MM». `por_mes`: mes absoluto → (ids ordenados, estado, venta de 12 meses) de los
    clientes de la lista ese mes (el perfil de la etapa 3). `venta(mes, ids)`: la venta de esos clientes ese mes (para
    el Δventa de cada celda), o None. `guardadas`: las matrices de cada mes ya calculadas (se reusan entre meses).
    `desde`: el primer mes cuyas transiciones sirven (el primer mes cargado + 6: el estado del mes anterior ya tiene
    su historia); las de antes no entran en P, en el rango ni en la prueba hacia atrás. Sin ids en la salida."""
    from app.services.vip_resumenes.dias import mes_txt  # noqa: PLC0415

    if T not in por_mes or T - 1 not in por_mes:
        falta = T - 1 if T in por_mes else T
        return {"disponible": False, "mes": mes_txt(T),
                "motivo": f"Falta cómo estaban los clientes en {mes_txt(falta)}: hace falta el mes anterior cargado."}
    guardadas = {} if guardadas is None else guardadas
    matrices: dict[int, np.ndarray] = {}
    for m in range(T - reglas.MATRICES - reglas.PRUEBA_ESTADOS, T + 1):
        if m in por_mes and m - 1 in por_mes:
            if m not in guardadas:
                a, b = por_mes[m - 1], por_mes[m]
                guardadas[m] = matriz(a[0], a[1], b[0], b[1])
            if desde is None or m >= desde or m == T:
                matrices[m] = guardadas[m]
    mT = matrices[T]
    # La de T se muestra siempre; para P, el rango y la prueba, solo las que tienen historia.
    corta = desde is not None and T < desde
    if corta:
        matrices.pop(T)
    # Δventa de cada celda en el mes (los clientes de esa celda, su venta del mes menos la del anterior).
    delta = None
    if venta is not None:
        a, b = por_mes[T - 1], por_mes[T]
        todos, celda = celdas(a[0], a[1], b[0], b[1])
        vT, vA = venta(T, todos), venta(T - 1, todos)
        if vT is not None and vA is not None:
            delta = np.bincount(celda, weights=(vT - vA).astype(np.float64), minlength=49).reshape(7, 7)

    def armar_P(hasta: int) -> tuple[np.ndarray | None, np.ndarray | None, list[int]]:
        usadas = [m for m in range(hasta - reglas.MATRICES + 1, hasta + 1) if m in matrices]
        if not usadas:
            return None, None, []
        junta = sum(matrices[m] for m in usadas)
        P = normalizar(junta)
        entradas = np.mean([matrices[m][ENTRO, :6] for m in usadas], axis=0)
        return P, entradas, usadas

    P, entradas, usadas = armar_P(T)
    ids_T, est_T, v12_T = por_mes[T]
    en = est_T < 6
    n_T = np.bincount(est_T[en].astype(np.int64), minlength=6)[:6]
    matriz_ = {"clientes": mT.tolist(), "delta_venta": None if delta is None else np.rint(delta).astype(int).tolist(),
               "en_el_mes": n_T.tolist(), "en_el_anterior": np.bincount(
                   por_mes[T - 1][1][por_mes[T - 1][1] < 6].astype(np.int64), minlength=6)[:6].tolist(),
               "aviso": HISTORIA_CORTA.format(mes=mes_txt(T)) if corta else None}
    if P is None:
        return {"disponible": True, "v": 1, "mes": mes_txt(T), "anterior": mes_txt(T - 1), "filas": NOMBRES_FILA,
                "columnas": NOMBRES_COLUMNA, "matriz": matriz_, "P": None, "esperado": None,
                "prueba_hacia_atras": {"meses": [], "errores": []}, "en_juego": None, "estimacion": True,
                "motivo": ("Todavía no hay meses con 6 de historia para armar la matriz P: lo esperado del mes "
                           "siguiente y la venta en juego salen cuando los haya."),
                "regla": REGLA_ESTADOS}
    esperado = proyectar(n_T, P, entradas)
    # El rango: proyectar con cada matriz mensual (su P y sus entradas).
    proyecciones = []
    for m in usadas:
        Pm = normalizar(matrices[m])
        sin = Pm.sum(1) == 0
        Pm[sin] = P[sin]
        proyecciones.append(proyectar(n_T, Pm, matrices[m][ENTRO, :6].astype(np.float64)))
    proy = np.array(proyecciones)
    con_rango = len(usadas) >= MATRICES_PARA_RANGO
    p10, p90 = np.percentile(proy, 10, axis=0), np.percentile(proy, 90, axis=0)
    # La prueba hacia atrás: para cada uno de los 6 meses anteriores, lo que se habría proyectado con lo que se sabía.
    prueba = []
    for m in range(T - reglas.PRUEBA_ESTADOS + 1, T + 1):
        if m not in matrices or m - 1 not in por_mes:
            continue
        Pm, em, us = armar_P(m - 1)
        if Pm is None:
            continue
        ea = por_mes[m - 1][1]
        n_a = np.bincount(ea[ea < 6].astype(np.int64), minlength=6)[:6]
        proy_m = proyectar(n_a, Pm, em)[:6]
        eb = por_mes[m][1]
        real = np.bincount(eb[eb < 6].astype(np.int64), minlength=6)[:6]
        prueba.append({"mes": mes_txt(m), "matrices": len(us), "proyectado": [round(x) for x in proy_m.tolist()],
                       "real": real.tolist()})
    errores = []
    for e in range(6):
        abs_ = [abs(p["proyectado"][e] - p["real"][e]) for p in prueba]
        pct = [abs(p["proyectado"][e] - p["real"][e]) / p["real"][e] for p in prueba if p["real"][e] > 0]
        errores.append({"estado": ESTADOS[e], "error_medio": _r(np.mean(abs_)) if abs_ else None,
                        "error_pct": _r(100 * np.mean(pct)) if pct else None})
    # La venta en juego: los que se espera que pasen a En riesgo o Perdido (de los otros estados), por su gasto mensual.
    gasto = np.bincount(est_T[en].astype(np.int64), weights=v12_T[en].astype(np.float64) / 12, minlength=6)[:6]
    a_malos = P[:, MALOS].sum(1)
    en_juego = [{"estado": ESTADOS[i], "clientes": int(n_T[i]), "gasto_mensual": round(gasto[i]),
                 "probabilidad": _r(100 * a_malos[i]), "clientes_esperados": _r(n_T[i] * a_malos[i]),
                 "venta_en_juego": round(gasto[i] * a_malos[i])}
                for i in range(6) if i not in MALOS]
    return {
        "disponible": True, "v": 1, "mes": mes_txt(T), "anterior": mes_txt(T - 1), "filas": NOMBRES_FILA,
        "columnas": NOMBRES_COLUMNA, "matriz": matriz_,
        "P": {"matrices": len(usadas), "desde": mes_txt(usadas[0]), "hasta": mes_txt(usadas[-1]),
              "proporciones": [[_r(100 * x, 1) for x in fila] for fila in P.tolist()],
              "entradas_promedio": [_r(x) for x in entradas.tolist()],
              "aviso": (None if len(usadas) >= reglas.MATRICES else
                        f"Con {len(usadas)} meses de historia (de {reglas.MATRICES}): la matriz es menos estable.")},
        "esperado": {"mes": mes_txt(T + 1), "estados": [
            {"estado": NOMBRES_COLUMNA[j], "clientes": round(esperado[j]),
             "desde": round(min(p10[j], esperado[j])) if con_rango else None,
             "hasta": round(max(p90[j], esperado[j])) if con_rango else None,
             "hoy": int(n_T[j]) if j < 6 else None} for j in range(7)],
            "entradas": round(float(entradas.sum())),
            "aviso": (None if con_rango else
                      "Sin rango: " + ("con 1 matriz mensual" if len(usadas) == 1 else
                                       f"con {len(usadas)} matrices mensuales")
                      + f" el P10–P90 no dice nada (hacen falta {MATRICES_PARA_RANGO}).")},
        "prueba_hacia_atras": {"meses": prueba, "errores": errores},
        "en_juego": {"filas": en_juego, "total": sum(x["venta_en_juego"] for x in en_juego)},
        "estimacion": True,
        "regla": REGLA_ESTADOS,
    }


REGLA_ESTADOS = (
    "Estimación. P junta las transiciones de los últimos 12 meses (cuántos pasaron de cada estado a cada estado, como "
    "proporción de cada fila), sin los meses con menos de 6 meses cargados antes (el estado compara los últimos 3 meses "
    "con los 3 de antes). Lo esperado del mes siguiente es cuántos hay hoy en cada estado por P, más las entradas "
    "promedio a la lista. El rango es el P10–P90 de proyectar con cada una de las matrices mensuales (con menos de 3, "
    "sin rango). Supone que el paso de un mes al siguiente depende solo del estado de hoy y no ve la estacionalidad: "
    "por eso se muestra cuánto le erró en los 6 meses anteriores. La venta en juego es el gasto mensual de cada estado "
    "por la probabilidad de pasar a En riesgo o Perdido.")


# ---------------------------------------------------------------------------
# 2. Margen por artículo
# ---------------------------------------------------------------------------

def _efectos(v1, q1, m1, v0, q0, m0) -> dict[str, float]:
    """Precio, costo, volumen y mezcla de los artículos emparejados (Laspeyres) y lo mismo con precios de ahora
    (Paasche). Los arrays ya son de los emparejados (unidades y venta positivas en los dos meses)."""
    if not len(v1):
        z = {k: 0.0 for k in ("precio", "costo", "volumen", "mezcla")}
        return {**z, **{k + "_p": 0.0 for k in z}, "L": None, "L_p": None}
    p1, p0 = v1 / q1, v0 / q0
    c1, c0 = (v1 - m1) / q1, (v0 - m0) / q0
    u1, u0 = m1 / q1, m0 / q0
    precio = float((q1 * (p1 - p0)).sum())
    costo = float(-(q1 * (c1 - c0)).sum())
    base = float((q0 * p0).sum())
    L = float((q1 * p0).sum()) / base if base > 0 else 1.0
    M0 = float(m0.sum())
    volumen = (L - 1) * M0
    mezcla = float(((q1 - q0) * u0).sum()) - volumen
    # Paasche: lo mismo con precios y márgenes de ahora.
    precio_p = float((q0 * (p1 - p0)).sum())
    costo_p = float(-(q0 * (c1 - c0)).sum())
    base_p = float((q0 * p1).sum())
    L_p = float((q1 * p1).sum()) / base_p if base_p > 0 else 1.0
    M1 = float(m1.sum())
    volumen_p = (1 - 1 / L_p) * M1 if L_p > 0 else 0.0
    mezcla_p = float(((q1 - q0) * u1).sum()) - volumen_p
    return {"precio": precio, "costo": costo, "volumen": volumen, "mezcla": mezcla, "precio_p": precio_p,
            "costo_p": costo_p, "volumen_p": volumen_p, "mezcla_p": mezcla_p, "L": L, "L_p": L_p}


def _efectos_por_grupo(g: np.ndarray, G: int, v1, q1, m1, v0, q0, m0) -> dict[str, np.ndarray]:
    """Lo mismo que `_efectos` (Laspeyres) para cada grupo `g` de los emparejados, con sumas por grupo (bincount)."""
    def b(x):
        return np.bincount(g, weights=x, minlength=G)
    if not len(v1):
        z = np.zeros(G)
        return {"precio": z, "costo": z, "volumen": z, "mezcla": z}
    p1, p0 = v1 / q1, v0 / q0
    c1, c0 = (v1 - m1) / q1, (v0 - m0) / q0
    base, M0 = b(q0 * p0), b(m0)
    with np.errstate(invalid="ignore", divide="ignore"):
        L = np.where(base > 0, b(q1 * p0) / base, 1.0)
    volumen = (L - 1) * M0
    return {"precio": b(q1 * (p1 - p0)), "costo": -b(q1 * (c1 - c0)), "volumen": volumen,
            "mezcla": b((q1 - q0) * (m0 / q0)) - volumen}


def _cerrar(ef: dict[str, float], extra: dict[str, float], total: int) -> dict[str, int]:
    juntos = {"precio": ef["precio"], "costo": ef["costo"], "volumen": ef["volumen"], "mezcla": ef["mezcla"], **extra}
    return _cerrar_al_peso(juntos, total)


def descomponer_margen(v1, q1, m1, ok1, v0, q0, m0, ok0, cat: np.ndarray, nombres_cat: list[str],
                       skus: list[str], nombres: list[str]) -> dict:
    """La variación del margen de un mes contra otro, por artículo. Los arrays van por artículo (el mismo orden); lo de
    antes ya llevado a los días de ahora (venta, unidades y margen por el factor de días). `ok1`/`ok0`: si el margen
    de ese artículo se sabe ese mes (el archivo lo trae o hay costo); sin venta ni unidades, el margen es 0 y se sabe.
    `cat`: la categoría de cada artículo (índice en `nombres_cat`, −1 sin catálogo)."""
    v1, q1, m1 = (np.asarray(x, np.float64) for x in (v1, q1, m1))
    v0, q0, m0 = (np.asarray(x, np.float64) for x in (v0, q0, m0))
    nada1 = (v1 == 0) & (q1 == 0)
    nada0 = (v0 == 0) & (q0 == 0)
    sabe1 = ok1 | nada1
    sabe0 = ok0 | nada0
    incl = sabe1 & sabe0 & ~(nada1 & nada0)
    emp = incl & (q1 > 0) & (v1 > 0) & (q0 > 0) & (v0 > 0)
    nuevos = incl & ~emp & nada0
    dejados = incl & ~emp & nada1
    otros = incl & ~emp & ~nuevos & ~dejados
    M1, M0 = float(m1[incl].sum()), float(m0[incl].sum())
    total = round(M1) - round(M0)
    ef = _efectos(v1[emp], q1[emp], m1[emp], v0[emp], q0[emp], m0[emp])
    extra = {"nuevos": float(m1[nuevos].sum()), "dejados": float(-m0[dejados].sum()),
             "sin_unidades": float((m1[otros] - m0[otros]).sum())}
    cerrado = _cerrar(ef, extra, total)
    rango = {}
    for k in ("precio", "costo", "volumen", "mezcla"):
        a, b = ef[k], ef[k + "_p"]
        rango[k] = [round(min(a, b)), round(max(a, b))]
    # Por categoría (adentro de cada una: el volumen y la mezcla son los de sus artículos), en una pasada.
    por_cat = []
    G = len(nombres_cat) + 1                      # la última: sin catálogo
    g = np.where(cat >= 0, cat, G - 1).astype(np.int64)
    e = _efectos_por_grupo(g[emp], G, v1[emp], q1[emp], m1[emp], v0[emp], q0[emp], m0[emp])

    def suma(mask, x):
        return np.bincount(g[mask], weights=x[mask], minlength=G)
    nuevos_g, dejados_g = suma(nuevos, m1), -suma(dejados, m0)
    otros_g = suma(otros, m1) - suma(otros, m0)
    v1_g, m1_g, v0_g, m0_g = suma(incl, v1), suma(incl, m1), suma(incl, v0), suma(incl, m0)
    for k in np.flatnonzero(np.bincount(g[incl], minlength=G)).tolist():
        t_k = round(float(m1_g[k])) - round(float(m0_g[k]))
        c_k = _cerrar({x: float(e[x][k]) for x in ("precio", "costo", "volumen", "mezcla")},
                      {"nuevos": float(nuevos_g[k]), "dejados": float(dejados_g[k]), "sin_unidades": float(otros_g[k])},
                      t_k)
        por_cat.append({"categoria": nombres_cat[k] if k < G - 1 else "Sin catálogo", "total": t_k, **c_k,
                        "margen": round(float(m1_g[k])), "margen_antes": round(float(m0_g[k])),
                        "margen_pct": _pct(m1_g[k], v1_g[k]), "margen_pct_antes": _pct(m0_g[k], v0_g[k])})
    por_cat.sort(key=lambda x: (-abs(x["total"]), x["categoria"]))
    # Los artículos que más pesaron por precio y por costo.
    idx = np.flatnonzero(emp)
    p1, p0 = v1[idx] / q1[idx], v0[idx] / q0[idx]
    c1, c0 = (v1[idx] - m1[idx]) / q1[idx], (v0[idx] - m0[idx]) / q0[idx]
    e_precio = q1[idx] * (p1 - p0)
    e_costo = -q1[idx] * (c1 - c0)

    def top(e: np.ndarray) -> list[list]:
        orden = np.argsort(-np.abs(e), kind="stable")[:reglas.TOP_MARGEN]
        return [[skus[idx[j]], nombres[idx[j]], nombres_cat[cat[idx[j]]] if cat[idx[j]] >= 0 else None,
                 round(float(e[j])), _r(p0[j], 2), _r(p1[j], 2), _r(c0[j], 2), _r(c1[j], 2), _r(q0[idx[j]], 2),
                 _r(q1[idx[j]], 2)] for j in orden.tolist() if e[j] != 0]
    salto = np.abs(p1 / p0 - 1) > reglas.SALTO_DE_PRECIO if len(idx) else np.zeros(0, bool)
    orden_s = np.argsort(-v1[idx][salto], kind="stable")[:10] if salto.any() else []
    saltos = [[skus[idx[np.flatnonzero(salto)[j]]], nombres[idx[np.flatnonzero(salto)[j]]],
               _r(p0[np.flatnonzero(salto)[j]], 2), _r(p1[np.flatnonzero(salto)[j]], 2)] for j in list(orden_s)]
    return {
        "disponible": True, "total": total, "margen": round(M1), "margen_antes": round(M0),
        "efectos": [{"efecto": k, "pesos": cerrado[k], "rango": rango.get(k)}
                    for k in ("precio", "costo", "volumen", "mezcla", "nuevos", "dejados", "sin_unidades")],
        "indice_cantidades": {"laspeyres": _r(ef["L"], 4), "paasche": _r(ef["L_p"], 4)},
        "articulos": {"emparejados": int(emp.sum()), "nuevos": int(nuevos.sum()), "dejados": int(dejados.sum()),
                      "sin_unidades": int(otros.sum()), "sin_margen": int((~incl & ~(nada1 & nada0)).sum())},
        "venta_con_margen": round(float(v1[incl].sum())),
        "categorias": por_cat,
        "columnas_articulos": ["sku", "producto", "categoria", "efecto", "precio_antes", "precio", "costo_antes", "costo",
                               "unidades_antes", "unidades"],
        "por_precio": top(e_precio), "por_costo": top(e_costo),
        "saltos_de_precio": {"cantidad": int(salto.sum()), "venta": round(float(v1[idx][salto].sum())) if len(idx) else 0,
                             "lista": saltos},
    }


# ---------------------------------------------------------------------------
# 3. Oportunidades
# ---------------------------------------------------------------------------

def estratos(quintil: np.ndarray, canal: np.ndarray, activos: np.ndarray, k: int = reglas.VECINOS) -> np.ndarray:
    """El estrato de cada cliente para buscar sus parecidos: quintil × canal (−1 si no es activo). Un estrato con k o
    menos clientes busca entre todos los de su quintil (código 100 + quintil) y, si ese quintil también tiene k o
    menos, entre todos (1000). Ver `vecinos`."""
    est = np.where(activos, quintil.astype(np.int64) * 3 + canal.astype(np.int64), -1)
    for e in np.unique(est[est >= 0]).tolist():
        if (est == e).sum() <= k:
            est[est == e] = 100 + e // 3
    for e in np.unique(est[est >= 100]).tolist():
        if ((quintil == e - 100) & (est >= 0)).sum() <= k:
            est[est == e] = 1000
    return est


def _candidatos(e: int, estrato: np.ndarray, quintil: np.ndarray | None) -> np.ndarray:
    """Entre quiénes se buscan los parecidos de un estrato: los de su estrato; los de su quintil si era chico (100 +
    quintil); todos los activos (1000)."""
    if e >= 1000:
        return np.flatnonzero(estrato >= 0)
    if e >= 100 and quintil is not None:
        return np.flatnonzero((estrato >= 0) & (quintil == e - 100))
    return np.flatnonzero(estrato == e)


def vecinos(X: np.ndarray, estrato: np.ndarray, k: int = reglas.VECINOS, bloque: int = reglas.BLOQUE_VECINOS,
            quintil: np.ndarray | None = None) -> np.ndarray:
    """Los k más cercanos de cada cliente entre los candidatos de su estrato (`_candidatos`), por la distancia de
    Hellinger entre sus perfiles de compra. `X`: la raíz de la parte de cada categoría en su compra (filas de norma 1).
    −1 donde no hay (inactivos). En bloques de 256: la matriz de distancias nunca pasa de 256 × los candidatos."""
    n = len(X)
    NB = np.full((n, k), -1, np.int32)
    for e in np.unique(estrato[estrato >= 0]).tolist():
        miembros = np.flatnonzero(estrato == e)
        cand = _candidatos(e, estrato, quintil)
        if len(cand) <= 1:
            continue
        kk = min(k, len(cand) - 1)
        Y = X[cand]
        yo = np.searchsorted(cand, miembros)        # dónde está cada uno entre los candidatos (para no elegirse)
        for i0 in range(0, len(miembros), bloque):
            blk = X[miembros[i0:i0 + bloque]]
            d = 2.0 - 2.0 * (blk @ Y.T)
            d[np.arange(len(blk)), yo[i0:i0 + len(blk)]] = np.inf
            cerca = np.argpartition(d, kk - 1, axis=1)[:, :kk]
            NB[miembros[i0:i0 + len(blk)], :kk] = cand[cerca]
    return NB


def perfil_de_compra(V: np.ndarray) -> np.ndarray:
    """La raíz de la parte de cada categoría en la compra de cada cliente (lo de Hellinger). Sin compra: ceros."""
    W = np.maximum(V, 0).astype(np.float64)
    tot = W.sum(1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.sqrt(np.where(tot > 0, W / tot, 0.0)).astype(np.float32)


def contra_parecidos(V: np.ndarray, NB: np.ndarray, bloque: int = reglas.BLOQUE_VECINOS,
                     meses: np.ndarray | None = None):
    """De cada cliente y categoría: la parte de sus parecidos que la compró (p) y la mediana mensual de lo que gastan
    los que la compran (med, en $ por mes: lo de 12 meses ÷ los meses que lleva comprando cada parecido, `meses`; sin
    `meses`, ÷ 12). NaN si el cliente no tiene parecidos."""
    n, K = V.shape
    p = np.full((n, K), np.nan, np.float32)
    med = np.full((n, K), np.nan, np.float32)
    div = np.full(n, 12.0, np.float32) if meses is None else np.asarray(meses, np.float32)
    con = np.flatnonzero((NB >= 0).any(1))
    for i0 in range(0, len(con), bloque):
        filas = con[i0:i0 + bloque]
        nb = NB[filas]
        valido = nb >= 0
        X = V[np.maximum(nb, 0)].astype(np.float32)          # b × k × K
        compra = (X > 0) & valido[:, :, None]
        cuantos = valido.sum(1, keepdims=True)
        c = compra.sum(1)
        p[filas] = c / np.maximum(cuantos, 1)
        # La mediana de los que la compran: ordenados (los que no, al final) y el del medio (o el promedio de los dos).
        Xs = np.where(compra, X / div[np.maximum(nb, 0)][:, :, None], np.inf)
        Xs.sort(axis=1)
        a = np.take_along_axis(Xs, np.maximum((c - 1) // 2, 0)[:, None, :], axis=1)[:, 0, :]
        b = np.take_along_axis(Xs, (c // 2)[:, None, :], axis=1)[:, 0, :]
        with np.errstate(invalid="ignore"):
            med[filas] = np.where(c > 0, (a + b) / 2, np.nan)
    return p, med


def compra_de_menos(V: np.ndarray, p: np.ndarray, med: np.ndarray, meses: np.ndarray | None = None):
    """Los candidatos «compra de menos»: categorías que compra al menos la mitad de sus parecidos y el cliente no compró
    (o compró menos de un cuarto de la mediana de los que la compran). Devuelve (posición, categoría, brecha $/mes,
    p, mediana $/mes, lo suyo $/mes). Lo suyo es por mes de los meses que lleva comprando (`meses`; sin él, ÷ 12)."""
    # En float32, como V: con los meses de cada cliente no se duplica la matriz cliente × categoría.
    propio = V / (np.float32(12.0) if meses is None else np.asarray(meses, np.float32)[:, None])
    with np.errstate(invalid="ignore"):
        cand = (p >= reglas.PARTE_PARECIDOS) & ((propio <= 0) | (propio < reglas.PARTE_DE_LA_MEDIANA * med)) & (med > 0)
    pos, cat = np.nonzero(np.nan_to_num(cand, nan=0).astype(bool))
    suyo = np.maximum(propio[pos, cat], 0)
    brecha = (med[pos, cat] - suyo) * p[pos, cat]
    return pos, cat, brecha, p[pos, cat], med[pos, cat], suyo


def techo(gasto: np.ndarray, celdas_: list[np.ndarray], activos: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """El P75 y el P90 del gasto mensual de los clientes parecidos por cómo y dónde compran (Estimación: el método de
    cuantil alto de los parecidos). `celdas_`: los códigos de celda del más fino al más grueso (tipo × canal × sucursal,
    tipo × canal, tipo); si una celda tiene menos de reglas.TECHO_MINIMO_CELDA activos, se usa la siguiente. Devuelve
    (p75, p90, nivel usado: 0 la más fina, len(celdas_) todos)."""
    n = len(gasto)
    p75 = np.full(n, np.nan)
    p90 = np.full(n, np.nan)
    nivel = np.full(n, len(celdas_), np.int8)
    falta = np.ones(n, bool)
    for lv, cod in enumerate(celdas_):
        for c in np.unique(cod[falta]).tolist():
            en = cod == c
            vals = gasto[en & activos]
            if len(vals) < reglas.TECHO_MINIMO_CELDA:
                continue
            q75, q90 = np.percentile(vals, reglas.TECHO_PERCENTILES)
            sel = en & falta
            p75[sel], p90[sel], nivel[sel] = q75, q90, lv
            falta &= ~en
    if falta.any() and activos.any():
        q75, q90 = np.percentile(gasto[activos], reglas.TECHO_PERCENTILES)
        p75[falta], p90[falta] = q75, q90
    return p75, p90, nivel


def _bits(desde: int, hasta: int) -> int:
    desde = max(desde, 0)
    return 0 if hasta < desde else ((1 << (hasta + 1)) - 1) ^ ((1 << desde) - 1)


def compro(B: np.ndarray, desde: int, hasta: int) -> np.ndarray:
    """Si compró cada categoría en algún mes de desde..hasta (índices desde la base), con los bits de cada celda."""
    return (B & B.dtype.type(_bits(desde, hasta))) != 0


def cuenta_meses(B: np.ndarray, desde: int, hasta: int) -> np.ndarray:
    x = B & B.dtype.type(_bits(desde, hasta))
    if hasattr(np, "bitwise_count"):
        return np.bitwise_count(x)
    tabla = np.array([bin(i).count("1") for i in range(256)], np.uint8)
    return tabla[x.view(np.uint8)].reshape(*x.shape, x.itemsize).sum(-1)


def primeras_compras(B: np.ndarray, activos_meses: np.ndarray, T: int, hay: np.ndarray,
                     desde: int | None = None) -> dict:
    """Los eventos de primera compra en una categoría de T−11 (o de `desde`, para la prueba hacia atrás de los
    puentes) a T: compró la categoría en m, no la compró en m−12..m−1 y ya compraba (cualquier cosa) en al menos
    reglas.MESES_ESTABLECIDO de esos 12 meses. `activos_meses`: cliente × mes, si compró algo. Devuelve los eventos
    (cliente, categoría, mes) y los meses que se pudieron medir («medidos»: los que tienen sus 12 anteriores cargados)."""
    clis, cats, meses, medidos = [], [], [], []
    for m in range(max(T - 11 if desde is None else min(desde, T - 11), 12), T + 1):
        if not hay[m - 12:m + 1].all():
            continue
        medidos.append(m)
        establecido = activos_meses[:, m - 12:m].sum(1) >= reglas.MESES_ESTABLECIDO
        nuevo = compro(B, m, m) & ~compro(B, m - 12, m - 1) & establecido[:, None]
        c, k = np.nonzero(nuevo)
        clis.append(c.astype(np.int32))
        cats.append(k.astype(np.int16))
        meses.append(np.full(len(c), m, np.int16))
    if not clis:
        return {"cli": np.zeros(0, np.int32), "cat": np.zeros(0, np.int16), "mes": np.zeros(0, np.int16),
                "medidos": medidos}
    return {"cli": np.concatenate(clis), "cat": np.concatenate(cats), "mes": np.concatenate(meses), "medidos": medidos}


def bloque_primeras(ev: dict, B: np.ndarray, gasto_ev: np.ndarray, T: int, K: int, nombres_cat: list[str]) -> list[dict]:
    """Por categoría: entradas por mes (promedio, mínimo y máximo, sobre los meses que se pudieron medir: los de T−11
    a T con sus 12 anteriores cargados), la mediana del gasto del primer mes y cuántos la vuelven a comprar en los 3
    meses siguientes (solo eventos con esos 3 meses ya cargados), con el rango de Wilson."""
    salida = []
    meses = [m for m in ev.get("medidos", range(T - 11, T + 1)) if T - 11 <= m <= T]
    if not meses:
        return salida
    del_anio = ev["mes"] >= T - 11
    for k in range(K):
        en = (ev["cat"] == k) & del_anio
        if not en.any():
            continue
        por_mes = [int(((ev["mes"] == m) & en).sum()) for m in meses]
        con_meses = en & (ev["mes"] + reglas.MESES_RETENCION <= T)
        cli, mm = ev["cli"][con_meses], ev["mes"][con_meses].astype(np.uint64)
        tres = np.uint64((1 << reglas.MESES_RETENCION) - 1)
        volvio = ((B[cli, k].astype(np.uint64) >> (mm + np.uint64(1))) & tres) != 0
        p, lo, hi = op.wilson(int(volvio.sum()), len(volvio))
        salida.append({"categoria": nombres_cat[k], "entradas": int(en.sum()),
                       "por_mes": {"promedio": _r(np.mean(por_mes)), "minimo": min(por_mes), "maximo": max(por_mes),
                                   "meses": len(meses)},
                       "gasto_primer_mes": round(float(np.median(gasto_ev[en]))),
                       "vuelven": {"medidos": int(len(volvio)), "vuelven": int(volvio.sum()), "tasa": _r(100 * p) if p is not None else None,
                                   "desde": _r(100 * lo) if lo is not None else None,
                                   "hasta": _r(100 * hi) if hi is not None else None}})
    salida.sort(key=lambda x: (-x["entradas"], x["categoria"]))
    return salida


# Las filas que se suman de una vez (por subcategoría): sumar con dtype int64 convierte a int64 todo lo que entra, así que
# de a trozos (16.384 pares × 64 categorías × 8 bytes = 8 MB como mucho, y no ~100 MB con todos los pares del mes).
TROZO_PARES = 65_536


def sumar_por_grupo(M: np.ndarray, filas: np.ndarray, cortes: np.ndarray) -> np.ndarray:
    """Las filas `filas` de M (cliente × categoría, en bytes), sumadas por grupo (cada grupo empieza en `cortes`, sobre
    `filas`), de a trozos. Cada suma es de un grupo (los clientes de una subcategoría en un mes): si los grupos tienen
    menos de 65.536 filas, se suma en uint16 (4 veces menos memoria que en int64). Devuelve grupos × columnas (int64)."""
    n = len(filas)
    salida = np.empty((len(cortes), M.shape[1]), np.int64)
    fines = np.r_[cortes[1:], n]
    tipo = np.uint16 if len(cortes) and int((fines - cortes).max()) < 65_536 else np.int64
    i = 0
    while i < len(cortes):
        desde = int(cortes[i])
        j = max(int(np.searchsorted(cortes, desde + TROZO_PARES, side="right")), i + 1)
        hasta = int(fines[j - 1])
        salida[i:j] = np.add.reduceat(M[filas[desde:hasta]], cortes[i:j] - desde, axis=0, dtype=tipo)
        i = j
    return salida


def _cuentas_de_puentes(K: int, S: int) -> dict:
    # En int32 (los clientes de 12 meses entran de sobra): con las de la prueba hacia atrás son dos juegos, y así ocupan
    # lo mismo que uno solo en int64.
    return {"ent": np.zeros((K, S), np.int32), "base": np.zeros((K, S), np.int32), "n_ent": np.zeros(K, np.int64),
            "n_base": np.zeros(K, np.int64)}


def contar_puentes(ev: dict, B: np.ndarray, activos_meses: np.ndarray, pares: tuple, S: int, K: int, T: int,
                   hay: np.ndarray, sub_cat: np.ndarray, atras: int | None = None) -> dict:
    """Para cada categoría k y subcategoría s de otra categoría: cuántos de los que entraron a k en m compraron s en
    m−1 (ent) y cuántos de la base (clientes establecidos que no compraban k en m−12..m ni entraron) compraron s en
    m−1 (base), juntando los meses de T−11 a T. `pares`: (cliente, subcategoría, bits de meses) de cliente_subcategoria.
    Con `atras` (la prueba hacia atrás), también lo mismo con los meses de atras−11 a atras, en «atras»: lo que se sabía
    entonces (en una sola pasada: cada mes se cuenta una vez y va a las sumas que le tocan)."""
    cli_de, sub_de, bits_de = pares
    ahora = _cuentas_de_puentes(K, S)
    antes = _cuentas_de_puentes(K, S) if atras is not None else None
    NC = B.shape[0]
    desde = T - 11 if atras is None else min(T - 11, atras - 11)
    for m in range(max(desde, 12), T + 1):
        if not hay[m - 12:m + 1].all():
            continue
        destinos = ([ahora] if m >= T - 11 else []) + ([antes] if antes is not None and atras - 11 <= m <= atras else [])
        if not destinos:
            continue
        sel = (bits_de & bits_de.dtype.type(1 << (m - 1))) != 0
        c_m, s_m = cli_de[sel], sub_de[sel]
        if not len(c_m):
            continue
        orden = np.argsort(s_m, kind="stable")
        c_m, s_m = c_m[orden], s_m[orden]
        cortes = np.flatnonzero(np.r_[True, s_m[1:] != s_m[:-1]])
        subs = s_m[cortes]
        E = np.zeros((NC, K), bool)
        en = ev["mes"] == m
        E[ev["cli"][en], ev["cat"][en]] = True
        establecido = activos_meses[:, m - 12:m].sum(1) >= reglas.MESES_ESTABLECIDO
        Bs = establecido[:, None] & ~compro(B, m - 12, m)
        n_e, n_b = E.sum(0), Bs.sum(0)
        # La base: todos los pares del mes (subs × K, de a trozos; el bool ya es un byte).
        base_m = sumar_por_grupo(Bs.view(np.uint8), c_m, cortes).T
        # Las entradas: solo los pares de los clientes que entraron a alguna categoría ese mes (son pocos).
        con = E.any(1)[c_m]
        ent_m = s_ent = None
        if con.any():
            c_e, s_e = c_m[con], s_m[con]
            cortes_e = np.flatnonzero(np.r_[True, s_e[1:] != s_e[:-1]])
            ent_m, s_ent = sumar_por_grupo(E.view(np.uint8), c_e, cortes_e).T, s_e[cortes_e]
        for x in destinos:
            x["n_ent"] += n_e
            x["n_base"] += n_b
            x["base"][:, subs] += base_m
            if ent_m is not None:
                x["ent"][:, s_ent] += ent_m
        del base_m, ent_m
    # Las de la misma categoría no son puentes.
    misma = sub_cat[None, :S] == np.arange(K)[:, None]
    for x in [ahora] + ([antes] if antes is not None else []):
        x["ent"][misma] = 0
    return {**ahora, "atras": antes}


def elegir_puentes(cp: dict, K: int) -> list[list[tuple]]:
    """Los 5 mejores puentes de cada categoría: lift = parte entre los que entraron ÷ parte en la base, con la cota
    inferior de Wilson; mínimo reglas.PUENTE_MINIMO que entraron con esa subcategoría y lift ≥ reglas.PUENTE_LIFT.
    Devuelve, por categoría, [(subcategoría, ent, n_ent, p_ent, p_base, lift, lift_desde)]."""
    salida = []
    for k in range(K):
        n_e, n_b = int(cp["n_ent"][k]), int(cp["n_base"][k])
        filas = []
        if n_e and n_b:
            for s in np.flatnonzero(cp["ent"][k] >= reglas.PUENTE_MINIMO).tolist():
                e, b = int(cp["ent"][k, s]), int(cp["base"][k, s])
                p_e, lo, _hi = op.wilson(e, n_e)
                p_b = b / n_b if b else 0.5 / n_b
                lift = p_e / p_b
                if lift < reglas.PUENTE_LIFT:
                    continue
                filas.append((s, e, n_e, p_e, p_b, lift, lo / p_b))
        filas.sort(key=lambda x: (-x[6], x[0]))
        salida.append(filas[:reglas.TOP_PUENTES])
    return salida


def tasas_de_puente(puentes: list[list[tuple]], B: np.ndarray, pares: tuple, T: int, hay: np.ndarray) -> dict:
    """De cada puente (s → k): la tasa histórica de entrar a k en los 3 meses siguientes a comprar s, entre los que no
    compraban k en los 12 meses hasta ese mes (juntando los meses con esos 3 meses cargados, todos hasta T). Para la
    prueba hacia atrás va con T = el mes de la prueba: así no usa nada de después."""
    return tasas_de_puentes([(T, puentes)], B, pares, hay)[0]


def _meses_de_la_tasa(T: int, hay: np.ndarray) -> list[int]:
    """Los meses que juntan las tasas de los puentes hasta T: los que tienen sus 12 anteriores y sus 3 siguientes."""
    return [m for m in range(max(T - 14, 11), T - reglas.MESES_RETENCION + 1)
            if hay[m - 11:m + reglas.MESES_RETENCION + 1].all()]


def tasas_de_puentes(cortes: list[tuple[int, list[list[tuple]]]], B: np.ndarray, pares: tuple,
                     hay: np.ndarray) -> list[dict]:
    """tasas_de_puente de varios meses de corte a la vez (el de ahora y el de la prueba hacia atrás), en una sola
    pasada (23/12/2026: eran 2,6 de los 5,9 s de CPU de la etapa 5 en el trabajo aparte). Cada subcategoría puente
    junta sus pares una vez y lee de B solo sus categorías puente, una vez (antes, una vez por mes y por corte, y con
    todas las categorías); cada mes se cuenta una vez aunque entre en los dos cortes. Da lo mismo que llamar a
    tasas_de_puente con cada corte (lo prueba test_vip_etapa5_calculo.py)."""
    cli_de, sub_de, bits_de = pares
    por_corte = [(_meses_de_la_tasa(T, hay), {(s, k) for k, filas in enumerate(puentes) for s, *_ in filas})
                 for T, puentes in cortes]
    pedidos = set().union(*(p for _m, p in por_corte)) if por_corte else set()
    if not pedidos:
        return [{} for _ in cortes]
    meses = sorted(set().union(*(set(m) for m, _p in por_corte)))
    ks_de: dict[int, list[int]] = {}
    for s, k in sorted(pedidos):
        ks_de.setdefault(s, []).append(int(k))
    # Solo los pares de las subcategorías puente, ordenados por subcategoría (ordenar los ~3 millones de pares de todas
    # era la mitad de la cuenta).
    quiero = np.zeros(max(ks_de) + 1, bool)
    quiero[list(ks_de)] = True
    dentro = np.flatnonzero(sub_de < len(quiero))
    sel = dentro[quiero[sub_de[dentro]]]
    orden = sel[np.argsort(sub_de[sel], kind="stable")]
    sub_ord = sub_de[orden]
    # De cada subcategoría, por mes y por categoría puente: cuántos no la compraban (n_pop) y cuántos entraron (n_ent).
    cuentas: dict[int, tuple[dict[int, int], np.ndarray, np.ndarray]] = {}
    for s, lista in ks_de.items():
        ks = np.asarray(lista, np.int64)
        n_pop = np.zeros((len(meses), len(ks)), np.int64)
        n_ent = np.zeros((len(meses), len(ks)), np.int64)
        a, b = np.searchsorted(sub_ord, s, "left"), np.searchsorted(sub_ord, s, "right")
        if b > a:
            c_s, b_s = cli_de[orden[a:b]], bits_de[orden[a:b]]
            G = B[c_s.astype(np.int64)[:, None], ks[None, :]]   # los que compraron s alguna vez × sus categorías puente
            for i, m in enumerate(meses):
                en_m = (b_s & b_s.dtype.type(1 << m)) != 0
                if not en_m.any():
                    continue
                Gm = G[en_m]
                no_k = ~compro(Gm, m - 11, m)
                n_pop[i] = no_k.sum(0)
                n_ent[i] = (compro(Gm, m + 1, m + reglas.MESES_RETENCION) & no_k).sum(0)
        cuentas[s] = ({k: j for j, k in enumerate(lista)}, n_pop, n_ent)
    donde = {m: i for i, m in enumerate(meses)}
    salida = []
    for meses_T, pedidos_T in por_corte:
        filas = [donde[m] for m in meses_T]
        d = {}
        for s, k in sorted(pedidos_T):
            j_de, n_pop, n_ent = cuentas[s]
            j = j_de[int(k)]
            d[(s, int(k))] = (int(n_pop[filas, j].sum()), int(n_ent[filas, j].sum()))
        salida.append(d)
    return salida


BANDAS = {
    op.COMPRA_DE_MENOS: [0.5, 0.6, 0.7, 0.8, 0.9],      # la parte de los parecidos que la compra
    op.PUENTE: [0.0, 0.1, 0.2, 0.3, 0.4],               # la tasa histórica del puente
    op.VOLVER: [3, 4, 6, 8, 9],                          # los meses que la compró (de 9)
}
NOMBRES_BANDA = {
    op.COMPRA_DE_MENOS: ["50 a 60% de sus parecidos", "60 a 70%", "70 a 80%", "80 a 90%", "90% o más"],
    op.PUENTE: ["tasa del puente < 10%", "10 a 20%", "20 a 30%", "30 a 40%", "40% o más"],
    op.VOLVER: ["la compró 3 de 9 meses", "4 o 5 meses", "6 o 7 meses", "8 meses", "los 9 meses"],
}


def banda(tipo: int, x: np.ndarray) -> np.ndarray:
    return (np.searchsorted(np.asarray(BANDAS[tipo], np.float64), np.asarray(x, np.float64), side="right") - 1).clip(0, 4)


def calibrar(pruebas: dict[int, tuple[np.ndarray, np.ndarray]], sin_prueba: bool) -> dict:
    """La confianza de cada tipo y banda: la tasa con la que se compró en la prueba hacia atrás (cuántos la compraron
    en los 3 meses siguientes, sin oferta), con Wilson. Una banda con menos de reglas.MINIMO_BANDA casos usa la tasa
    de su tipo (y se marca)."""
    salida = {}
    for tipo in (op.COMPRA_DE_MENOS, op.PUENTE, op.VOLVER):
        b, hit = pruebas.get(tipo, (np.zeros(0, np.int64), np.zeros(0, bool)))
        n_t, k_t = len(b), int(hit.sum())
        p_t, lo_t, hi_t = op.wilson(k_t, n_t)
        bandas = []
        for j in range(5):
            en = b == j
            n, k = int(en.sum()), int(hit[en].sum())
            p, lo, hi = op.wilson(k, n)
            usa = n < reglas.MINIMO_BANDA
            if usa:
                p, lo, hi = p_t, lo_t, hi_t
            bandas.append({"banda": NOMBRES_BANDA[tipo][j], "n": n, "compraron": k,
                           "tasa": _r(p, 4) if p is not None else None, "desde_ic": _r(lo, 4) if lo is not None else None,
                           "hasta_ic": _r(hi, 4) if hi is not None else None, "usa_tipo": usa})
        salida[op.TIPOS[tipo]] = {"n": n_t, "compraron": k_t, "tasa": _r(p_t, 4) if p_t is not None else None,
                                  "desde_ic": _r(lo_t, 4) if lo_t is not None else None,
                                  "hasta_ic": _r(hi_t, 4) if hi_t is not None else None, "bandas": bandas,
                                  "sin_prueba": sin_prueba}
    return salida


# ---------------------------------------------------------------------------
# La próxima mejor oferta de cada cliente y el bloque del mes
# ---------------------------------------------------------------------------

REGLAS_OPORTUNIDAD = {
    "compra_de_menos": (
        "Los parecidos de cada cliente son los 30 más cercanos por cómo reparte su compra de 12 meses entre las "
        "categorías (distancia de Hellinger), dentro de su mismo quintil de gasto y canal. Compra de menos una "
        "categoría si la compra al menos la mitad de sus parecidos y él no la compró, o compró menos de un cuarto de "
        "la mediana de los parecidos que la compran. Todo va en $ por mes de los meses que lleva comprando cada uno (de "
        "los 12). Los clientes que empezaron a comprar dentro de esos 12 meses no entran: no tienen un año para "
        "compararlos con sus parecidos (se cuentan aparte, como «nuevos sin comparar»). La brecha es (esa mediana − lo "
        "suyo) × la parte de los parecidos que la compra, en $ por mes; el rango sale del de Wilson de esa parte (con "
        "30 parecidos)."),
    "techo": (
        "Estimación. El techo es el P75 (y el P90) del gasto mensual VIP de los clientes como él: mismo tipo, canal y "
        "sucursal principal (si son menos de 30, mismo tipo y canal, y si no, mismo tipo). El gasto mensual es lo de "
        "12 meses ÷ los meses que lleva comprando (hasta 12): un cliente que entró hace 2 meses no se divide por 12. "
        "No es lo que gasta afuera: es cuánto gastan en Tienda Inglesa los que más gastan entre los parecidos (el "
        "método de cuantil alto). Lo que podrían sumar es el techo menos lo suyo (si es positivo)."),
    "primera_compra": (
        "Una primera compra en una categoría es comprarla en un mes sin haberla comprado en los 12 anteriores, "
        "siendo un cliente que ya compraba (algo en al menos 6 de esos 12 meses). Las entradas por mes se promedian "
        "sobre los meses que se pudieron medir (los que tienen sus 12 anteriores cargados). «Vuelven» es la parte que "
        "la vuelve a comprar en los 3 meses siguientes (solo con esos 3 meses ya cargados), con el rango de Wilson."),
    "puentes": (
        "Para los que entraron a una categoría, las subcategorías de otras categorías que compraron el mes anterior, "
        "contra clientes establecidos que no compraban esa categoría y no entraron. Lift = la parte entre los que "
        "entraron ÷ la parte en la base (con la cota inferior de Wilson). Mínimo 20 que entraron con esa subcategoría "
        "y lift de 1,3. «Justo antes» es el mes anterior (la subcategoría de cada cliente viene por mes). El producto "
        "es el representativo: el más comprado de esa subcategoría por los VIP, no el de cada cliente (no hay cliente "
        "× artículo para seguir la secuencia)."),
    "ofertas": (
        "Qué ofrecerle a cada cliente, no una promoción. Tres tipos: (1) una categoría que compra de menos que sus "
        "parecidos; (2) una categoría nueva por un puente: compró el puente el mes pasado y no compró la categoría en "
        "12 meses; (3) volver: la compró en al menos 3 meses de los 9 que terminan hace 3 meses y nada en los últimos "
        "3. La confianza es la probabilidad de que la compre en los 3 meses siguientes SIN ofrecérsela, medida en la "
        "prueba hacia atrás: lo mismo armado 3 meses antes con lo que se sabía entonces (también los puentes y sus "
        "tasas), mirando si la compraron después; por tipo y banda, con el rango de Wilson, y una banda con menos de "
        "30 casos usa la tasa de su tipo. Sin esa prueba (hacen falta 18 meses seguidos con detalle) la confianza no "
        "está medida: la oferta va «Sin medir», sin nivel. No es el efecto de ofrecerla: eso lo mide la sección "
        "Acciones con su grupo de control. El valor es lo que sumaría por mes si la compra: en «compra de menos», la "
        "mediana mensual de los parecidos que la compran menos lo suyo; en un puente, esa mediana; en «volver», lo "
        "que gastaba por mes. «Sin oferta» es la confianza × el valor: lo que se espera que compren aunque no se les "
        "ofrezca nada, NO lo que suma ofrecerla. Se eligen las 2 de más confianza × valor (sin la confianza medida, "
        "para ordenar se usa la parte de los parecidos, la tasa del puente o los meses que la compró ÷ 9), en "
        "categorías distintas. Alta: 40% o más; Media: 20 a 40%; Baja: menos de 20%."),
}


def _desempacar(Bp: np.ndarray, S: int, filas=None) -> np.ndarray:
    x = Bp if filas is None else Bp[filas]
    return np.unpackbits(x, axis=-1, count=S).astype(bool)


def _candidatos_puente(SB: np.ndarray, V: np.ndarray, activos: np.ndarray, puentes: list[list[tuple]],
                       tasas: dict) -> tuple[np.ndarray, np.ndarray]:
    """La mejor tasa de puente de cada cliente y categoría (NaN sin puente) y la subcategoría puente."""
    n, K = V.shape
    R = np.full((n, K), np.nan, np.float32)
    PS = np.full((n, K), -1, np.int16)
    for k, filas in enumerate(puentes):
        for s, *_ in filas:
            n_pop, n_ent = tasas.get((s, k), (0, 0))
            if not n_pop or s >= SB.shape[1]:
                continue
            r = n_ent / n_pop
            c = np.flatnonzero(SB[:, s] & (V[:, k] <= 0) & activos)
            mejor = np.isnan(R[c, k]) | (R[c, k] < r)
            R[c[mejor], k] = r
            PS[c[mejor], k] = s
    return R, PS


def _volver(B: np.ndarray, T: int) -> tuple[np.ndarray, np.ndarray]:
    meses = cuenta_meses(B, T - 11, T - 3)
    return (meses >= reglas.MESES_PARA_VOLVER) & ~compro(B, T - 2, T), meses


def elegir_dos(c: np.ndarray, k: np.ndarray, puntaje: np.ndarray) -> dict[int, np.ndarray]:
    """Las 2 mejores de cada cliente (por puntaje) en categorías distintas: {1: índices de la primera, 2: de la
    segunda}. Si una categoría viene dos veces para un cliente (dos tipos), cuenta la de más puntaje."""
    if not len(c):
        return {1: np.zeros(0, np.int64), 2: np.zeros(0, np.int64)}
    orden = np.lexsort((-puntaje, k, c))
    primera_ck = np.r_[True, (np.diff(c[orden]) != 0) | (np.diff(k[orden]) != 0)]
    u = orden[primera_ck]
    u = u[np.lexsort((k[u], -puntaje[u], c[u]))]
    inicio = np.r_[True, np.diff(c[u]) != 0]
    lugar = np.arange(len(u)) - np.maximum.accumulate(np.where(inicio, np.arange(len(u)), 0))
    return {1: u[lugar == 0], 2: u[lugar == 1]}


def _meses(o: dict, clave: str, n: int, tope: int = 12) -> np.ndarray:
    """Los meses que lleva comprando cada cliente en la ventana (de 1 a `tope`; sin el dato, la ventana entera)."""
    x = o.get(clave)
    return np.full(n, float(tope)) if x is None else np.clip(np.asarray(x, np.float64), 1, tope)


def agregar_ofertas_bloque(cand: dict, elegidas: dict, tasa: dict, cat_nombre: list[str], cat_clave: list[str]) -> dict:
    """Las ofertas elegidas, por categoría: cuántos la tienen primera y segunda, por tipo, el valor (lo que sumarían
    por mes si la compran) y «sin oferta» (confianza medida × valor: lo que se espera que pase sin hacer nada), con su
    rango; las ofertas sin confianza medida no entran en «sin oferta» y se cuentan. Sin ids."""
    por_cat: dict[int, dict] = {}
    for lugar_, sel in elegidas.items():
        for j in sel.tolist():
            k, t, b = int(cand["k"][j]), int(cand["tipo"][j]), int(cand["banda"][j])
            x = por_cat.setdefault(k, {"primera": 0, "segunda": 0, "por_tipo": [0, 0, 0], "valor": 0.0, "sin": 0.0,
                                       "desde": 0.0, "hasta": 0.0, "conf": 0.0, "medidas": 0})
            x["primera" if lugar_ == 1 else "segunda"] += 1
            x["por_tipo"][t] += 1
            v = float(cand["valor"][j])
            x["valor"] += v
            c_ = float(cand["conf"][j])
            if np.isfinite(c_):
                lo_, hi_ = tasa[(t, "lo")][b], tasa[(t, "hi")][b]
                x["sin"] += c_ * v
                x["desde"] += (lo_ if np.isfinite(lo_) else c_) * v
                x["hasta"] += (hi_ if np.isfinite(hi_) else c_) * v
                x["conf"] += c_
                x["medidas"] += 1
    filas = []
    for k, x in por_cat.items():
        n = x["primera"] + x["segunda"]
        m = x["medidas"]
        media = x["conf"] / m if m else None
        filas.append({"categoria": cat_nombre[k], "clave": cat_clave[k], "como_primera": x["primera"],
                      "como_segunda": x["segunda"], "clientes": n, "por_tipo": dict(zip(op.TIPOS, x["por_tipo"])),
                      "valor_mensual": round(x["valor"]),
                      "sin_oferta": round(x["sin"]) if m else None, "sin_oferta_desde": round(x["desde"]) if m else None,
                      "sin_oferta_hasta": round(x["hasta"]) if m else None,
                      "confianza_media": _r(100 * media) if media is not None else None, "nivel": op.nivel(media),
                      "sin_medir": n - m})
    filas.sort(key=lambda x: (-x["valor_mensual"], x["categoria"]))
    medidas = [f for f in filas if f["sin_oferta"] is not None]
    return {"filas": filas, "valor_mensual": sum(f["valor_mensual"] for f in filas),
            "sin_oferta": sum(f["sin_oferta"] for f in medidas) if medidas else None,
            "sin_oferta_desde": sum(f["sin_oferta_desde"] for f in medidas) if medidas else None,
            "sin_oferta_hasta": sum(f["sin_oferta_hasta"] for f in medidas) if medidas else None,
            "sin_medir": sum(f["sin_medir"] for f in filas)}


def oportunidades(o: dict) -> tuple[bytes, dict, int]:
    """El blob de oportunidad.py y el bloque «oportunidades:AAAA-MM» del último mes. `o` lo arma calculo.py: ids,
    panel (los de la lista), V12, V9, V12b (cliente × categoría), B (bits de meses), T (índice), hay, quintil, canal,
    sucursal, tipo, quintil_b, canal_b, gasto (mensual, sobre los meses que lleva comprando), meses_cli, nuevo,
    meses_cli_b, nuevo_b, meses_v9 (los meses que lleva comprando de cada ventana), SB12p, SBTp, SBbp (cliente ×
    subcategoría, empacados), S2, sub_cat, puentes, tasas, puentes_b, tasas_b (los de la prueba hacia atrás, con lo que
    se sabía entonces), primeras, puentes_bloque, cat_clave, cat_nombre, sub_clave, sub_nombre, producto_de_sub, mes,
    huella. Devuelve (blob, bloque, clientes)."""
    ids, panel = o["ids"], o["panel"]
    V, V9, Vb, B, T = o["V12"], o["V9"], o["V12b"], o["B"], o["T"]
    n, K = V.shape
    S2 = o["S2"]
    sub_cat = np.asarray(o["sub_cat"], np.int64)
    activos = panel & (V.sum(1) > 0)
    # Los meses que lleva comprando cada uno: todo va por mes de esos meses, y los nuevos no se comparan con 12 meses.
    meses_c = _meses(o, "meses_cli", n)
    nuevo = np.asarray(o["nuevo"], bool) if o.get("nuevo") is not None else np.zeros(n, bool)
    # 1. Los parecidos y lo que compran de menos.
    est = estratos(o["quintil"], o["canal"], activos)
    NB = vecinos(perfil_de_compra(V), est, quintil=np.asarray(o["quintil"], np.int64))
    p, med = contra_parecidos(V, NB, meses=meses_c)
    pos1, cat1, brecha1, pc1, med1, suyo1 = compra_de_menos(V, p, med, meses=meses_c)
    ok1 = activos[pos1] & ~nuevo[pos1]
    pos1, cat1, brecha1, pc1, med1, suyo1 = (x[ok1] for x in (pos1, cat1, brecha1, pc1, med1, suyo1))
    # La mediana de los que compran cada categoría en cada estrato (el valor de un puente si ningún parecido la compra).
    med_estrato: dict[tuple[int, int], float] = {}
    for e in np.unique(est[est >= 0]).tolist():
        en = est == e
        for k in range(K):
            x = V[en, k] / meses_c[en]
            x = x[x > 0]
            if len(x):
                med_estrato[(e, k)] = float(np.median(x))
    # 2. Puentes y 3. volver, en el mes.
    SBT = _desempacar(o["SBTp"], S2)
    R2, PS2 = _candidatos_puente(SBT, V, activos, o["puentes"], o["tasas"])
    del SBT
    vuelve, meses_v = _volver(B, T)
    vuelve &= activos[:, None]
    # 4. La prueba hacia atrás, armando lo mismo 3 meses antes con lo que se sabía entonces.
    Tb = T - reglas.MESES_PRUEBA_ATRAS
    hay = o["hay"]
    sin_prueba = Tb - 14 < 0 or not hay[max(Tb - 14, 0):T + 1].all()
    pruebas: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    if not sin_prueba:
        despues = compro(B, Tb + 1, T)
        meses_b = _meses(o, "meses_cli_b", n)
        nuevo_b = np.asarray(o["nuevo_b"], bool) if o.get("nuevo_b") is not None else np.zeros(n, bool)
        act_b = panel & (Vb.sum(1) > 0)
        est_b = estratos(o["quintil_b"], o["canal_b"], act_b)
        NB_b = vecinos(perfil_de_compra(Vb), est_b, quintil=np.asarray(o["quintil_b"], np.int64))
        p_b, med_b = contra_parecidos(Vb, NB_b, meses=meses_b)
        del NB_b
        pb, cb, _br, pcb, _m, _s = compra_de_menos(Vb, p_b, med_b, meses=meses_b)
        okb = act_b[pb] & ~nuevo_b[pb]
        pruebas[op.COMPRA_DE_MENOS] = (banda(op.COMPRA_DE_MENOS, pcb[okb]), despues[pb[okb], cb[okb]])
        del p_b, med_b
        SBb = _desempacar(o["SBbp"], S2)
        Rb, _ps = _candidatos_puente(SBb, Vb, act_b, o.get("puentes_b") or [], o.get("tasas_b") or {})
        del SBb
        c2b, k2b = np.nonzero(~np.isnan(Rb))
        pruebas[op.PUENTE] = (banda(op.PUENTE, Rb[c2b, k2b]), despues[c2b, k2b])
        vb, mb = _volver(B, Tb)
        vb &= act_b[:, None]
        c3b, k3b = np.nonzero(vb)
        pruebas[op.VOLVER] = (banda(op.VOLVER, mb[c3b, k3b]), despues[c3b, k3b])
        del despues
    cal = calibrar(pruebas, sin_prueba)
    tasa = {}
    for tipo in (op.COMPRA_DE_MENOS, op.PUENTE, op.VOLVER):
        bs = cal[op.TIPOS[tipo]]["bandas"]
        tasa[tipo] = np.array([b["tasa"] if b["tasa"] is not None and not sin_prueba else np.nan for b in bs], np.float64)
        tasa[(tipo, "lo")] = np.array([b["desde_ic"] if b["desde_ic"] is not None else np.nan for b in bs])
        tasa[(tipo, "hi")] = np.array([b["hasta_ic"] if b["hasta_ic"] is not None else np.nan for b in bs])
    # 5. Todos los candidatos del mes, con su confianza medida (NaN sin medir), su valor y su puntaje.
    c2, k2 = np.nonzero(~np.isnan(R2))
    c3, k3 = np.nonzero(vuelve)
    b1 = banda(op.COMPRA_DE_MENOS, pc1)
    b2 = banda(op.PUENTE, R2[c2, k2])
    b3 = banda(op.VOLVER, meses_v[c3, k3])
    valor2 = med[c2, k2].astype(np.float64)
    falta = ~np.isfinite(valor2) | (valor2 <= 0)
    if falta.any():
        valor2[falta] = [med_estrato.get((int(est[c]), int(k)), 0.0) for c, k in zip(c2[falta].tolist(), k2[falta].tolist())]
    valor3 = V9[c3, k3].astype(np.float64) / _meses(o, "meses_v9", n, 9)[c3]
    conf = np.concatenate([tasa[op.COMPRA_DE_MENOS][b1], tasa[op.PUENTE][b2], tasa[op.VOLVER][b3]]).astype(np.float64)
    # Sin la confianza medida, para ordenar: la parte de los parecidos, la tasa del puente o los meses ÷ 9.
    crudo = np.concatenate([pc1, R2[c2, k2], meses_v[c3, k3] / 9]).astype(np.float64)
    cand = {
        "c": np.concatenate([pos1, c2, c3]).astype(np.int64),
        "k": np.concatenate([cat1, k2, k3]).astype(np.int64),
        "tipo": np.concatenate([np.full(len(pos1), op.COMPRA_DE_MENOS), np.full(len(c2), op.PUENTE),
                                np.full(len(c3), op.VOLVER)]).astype(np.uint8),
        "banda": np.concatenate([b1, b2, b3]).astype(np.uint8),
        "conf": conf,
        # El valor: lo que sumaría por mes si la compra (en «compra de menos», la mediana de los parecidos menos lo suyo).
        "valor": np.concatenate([(med1 - suyo1).astype(np.float64), valor2, valor3]),
        "puente": np.concatenate([np.full(len(pos1), -1), PS2[c2, k2], np.full(len(c3), -1)]).astype(np.int64),
    }
    cand["valor"] = np.nan_to_num(np.maximum(cand["valor"], 0))
    cand["puntaje"] = np.nan_to_num(np.where(np.isnan(conf), crudo, conf)) * cand["valor"]
    vale = cand["valor"] > 0
    for x in list(cand):
        cand[x] = cand[x][vale]
    elegidas = elegir_dos(cand["c"], cand["k"], cand["puntaje"])
    # 6. La subcategoría de cada oferta: la más comprada en 12 meses dentro de la categoría por sus parecidos.
    SB12_tot = np.zeros(S2, np.int64)
    for i0 in range(0, n, 2048):
        SB12_tot += _desempacar(o["SB12p"], S2, slice(i0, i0 + 2048)).sum(0)
    top_de_cat = {}
    for k in range(K):
        subs_k = np.flatnonzero(sub_cat[:S2] == k)
        top_de_cat[k] = int(subs_k[np.argmax(SB12_tot[subs_k])]) if len(subs_k) and SB12_tot[subs_k].max() > 0 else -1
    sub_elegida = {lugar_: np.full(len(sel), -1, np.int64) for lugar_, sel in elegidas.items()}
    # De qué oferta es cada cliente (para contar las subcategorías de sus parecidos una sola vez).
    con_oferta = cand["c"][elegidas[1]]
    lugar2 = {int(c): j for j, c in enumerate(cand["c"][elegidas[2]].tolist())}
    for i0 in range(0, len(con_oferta), reglas.BLOQUE_VECINOS):
        cc = con_oferta[i0:i0 + reglas.BLOQUE_VECINOS]
        nb = NB[cc]
        valido = nb >= 0
        X = _desempacar(o["SB12p"], S2, np.maximum(nb, 0).ravel()).reshape(len(cc), nb.shape[1], S2)
        cuenta_todo = (X & valido[:, :, None]).sum(1)
        del X
        filas_2 = [(f, lugar2[int(c)]) for f, c in enumerate(cc.tolist()) if int(c) in lugar2]
        for lugar_, filas_b, pos in ((1, np.arange(len(cc)), np.arange(i0, i0 + len(cc))),
                                     (2, np.array([f for f, _j in filas_2], np.int64),
                                      np.array([j for _f, j in filas_2], np.int64))):
            if not len(filas_b):
                continue
            kk = cand["k"][elegidas[lugar_][pos]]
            cuenta = np.where(sub_cat[None, :S2] == kk[:, None], cuenta_todo[filas_b], -1)
            mejor = cuenta.argmax(1) if S2 else np.zeros(len(filas_b), np.int64)
            hay_sub = cuenta[np.arange(len(filas_b)), mejor] > 0 if S2 else np.zeros(len(filas_b), bool)
            sub_elegida[lugar_][pos] = np.where(hay_sub, mejor, [top_de_cat.get(int(k), -1) for k in kk.tolist()])
    # 7. El techo y la brecha de cada cliente (el gasto, por mes de los meses que lleva comprando).
    gasto = np.asarray(o["gasto"], np.float64)
    tipo, canal, suc = (np.asarray(o[x], np.int64) for x in ("tipo", "canal", "sucursal"))
    act_t = activos & (gasto > 0)
    t75, t90, nivel_techo = techo(gasto, [(tipo * 3 + canal) * 10_000 + (suc + 1), tipo * 3 + canal, tipo], act_t)
    brecha_cli = np.bincount(pos1, weights=brecha1, minlength=n)
    # 8. El blob: los de la lista, por número de cliente.
    sel_p = np.flatnonzero(panel)
    orden_p = sel_p[np.argsort(ids[sel_p], kind="stable")]
    pos_blob = np.full(n, -1, np.int64)
    pos_blob[orden_p] = np.arange(len(orden_p))
    cols = {"ids": ids[orden_p].astype("<i8").tobytes()}

    def entero(x):
        return np.rint(np.nan_to_num(np.asarray(x, np.float64))).clip(-2**31, 2**31 - 1).astype("<i4").tobytes()
    for lugar_ in (1, 2):
        sel = elegidas[lugar_]

        def col(valores, vacio, dtype):
            x = np.full(n, vacio, dtype)
            x[cand["c"][sel]] = valores
            return x[orden_p]
        pre = f"o{lugar_}_"
        cf = cand["conf"][sel]
        cols[pre + "cat"] = col(cand["k"][sel], -1, np.int16).astype("<i2").tobytes()
        cols[pre + "sub"] = col(sub_elegida[lugar_], -1, np.int16).astype("<i2").tobytes()
        cols[pre + "tipo"] = col(cand["tipo"][sel], op.SIN, np.uint8).tobytes()
        cols[pre + "banda"] = col(cand["banda"][sel], op.SIN, np.uint8).tobytes()
        # La confianza en %, o SIN_MEDIR (255) si no está medida.
        cols[pre + "conf"] = col(np.where(np.isnan(cf), op.SIN_MEDIR, np.rint(100 * np.nan_to_num(cf)).clip(0, 100)),
                                 0, np.uint8).tobytes()
        cols[pre + "valor"] = entero(col(np.rint(cand["valor"][sel]), 0, np.float64))
        # El puente de esta oferta (cada una el suyo: antes había uno por cliente y, si las dos eran puentes, la segunda
        # se explicaba con el de la primera).
        es = cand["tipo"][sel] == op.PUENTE
        cols[pre + "puente"] = col(np.where(es, cand["puente"][sel], -1), -1, np.int16).astype("<i2").tobytes()
    cols["brecha"] = entero(brecha_cli[orden_p])
    cols["techo75"] = entero(np.where(act_t, t75, 0)[orden_p])
    cols["techo90"] = entero(np.where(act_t, t90, 0)[orden_p])
    cols["gasto"] = entero(gasto[orden_p])
    m_pos = pos_blob[pos1]
    o_m = np.argsort(m_pos, kind="stable")
    menos = {"m_pos": m_pos[o_m].astype("<i4").tobytes(), "m_cat": cat1[o_m].astype("<i2").tobytes(),
             "m_brecha": entero(brecha1[o_m]),
             "m_pc": np.rint(100 * pc1[o_m]).clip(0, 100).astype(np.uint8).tobytes()}
    cat_nombre, sub_nombre = o["cat_nombre"], o["sub_nombre"]
    meta = {"mes": o["mes"], "huella": o["huella"],
            "categorias": [[o["cat_clave"][k], cat_nombre[k], reglas.grupo_de(o["cat_clave"][k])] for k in range(K)],
            "subcategorias": [[int(sub_cat[s]), o["sub_clave"][s], sub_nombre[s]] for s in range(S2)],
            "productos": [o["producto_de_sub"].get(s) for s in range(S2)],
            "calibracion": cal, "bandas": {op.TIPOS[t]: NOMBRES_BANDA[t] for t in NOMBRES_BANDA},
            "sin_prueba": sin_prueba,
            "tasas_puente": [[int(s), int(k), round(ne / npop, 4)] for (s, k), (npop, ne) in sorted(o["tasas"].items())
                               if npop]}
    blob = op.armar(meta, cols, menos)
    # 9. El bloque del mes (agregado, sin ids).
    bloque = {"v": 1, "version": reglas.VERSION, "mes": o["mes"], "estimacion": True, "reglas": REGLAS_OPORTUNIDAD,
              "clientes": int(panel.sum()), "activos": int(activos.sum())}
    filas = []
    tabla_wilson = (np.array([op.wilson(x, reglas.VECINOS)[1] for x in range(reglas.VECINOS + 1)]),
                    np.array([op.wilson(x, reglas.VECINOS)[2] for x in range(reglas.VECINOS + 1)]))
    for k in range(K):
        en = cat1 == k
        if not en.any():
            continue
        cuantos = np.rint(pc1[en] * reglas.VECINOS).astype(np.int64).clip(0, reglas.VECINOS)
        lo, hi = tabla_wilson[0][cuantos], tabla_wilson[1][cuantos]
        dif = med1[en] - suyo1[en]
        filas.append({"categoria": cat_nombre[k], "clave": o["cat_clave"][k], "clientes": int(en.sum()),
                      "brecha": round(float(brecha1[en].sum())), "desde": round(float((dif * lo).sum())),
                      "hasta": round(float((dif * hi).sum())), "no_la_compran": int((suyo1[en] <= 0).sum())})
    filas.sort(key=lambda x: (-x["brecha"], x["categoria"]))
    bloque["compran_de_menos"] = {"filas": filas, "total": sum(x["brecha"] for x in filas),
                                  "desde": sum(x["desde"] for x in filas), "hasta": sum(x["hasta"] for x in filas),
                                  "clientes": int(len(np.unique(pos1))),
                                  "nuevos_sin_comparar": int((activos & nuevo).sum())}
    pod75 = np.maximum(np.where(act_t, t75, 0) - gasto, 0)
    pod90 = np.maximum(np.where(act_t, t90, 0) - gasto, 0)
    por_q = []
    for q in range(1, reglas.QUINTILES + 1):
        en = act_t & (np.asarray(o["quintil"]) == q)
        if en.any():
            por_q.append({"quintil": q, "clientes": int(en.sum()), "gasto": round(float(gasto[en].sum())),
                          "techo75": round(float(t75[en].sum())), "podrian_75": round(float(pod75[en].sum())),
                          "podrian_90": round(float(pod90[en].sum()))})
    bloque["techo"] = {"estimacion": True, "clientes": int(act_t.sum()), "gasto": round(float(gasto[act_t].sum())),
                       "podrian_75": round(float(pod75[act_t].sum())), "podrian_90": round(float(pod90[act_t].sum())),
                       "por_quintil": por_q,
                       "celdas": {"fina": int((nivel_techo[act_t] == 0).sum()),
                                  "tipo_canal": int((nivel_techo[act_t] == 1).sum()),
                                  "tipo": int((nivel_techo[act_t] == 2).sum()),
                                  "todos": int((nivel_techo[act_t] == 3).sum())}}
    bloque["primera_compra"] = o["primeras"]
    bloque["puentes"] = o["puentes_bloque"]
    of = agregar_ofertas_bloque(cand, elegidas, tasa, cat_nombre, o["cat_clave"])
    bloque["ofertas"] = {**of, "clientes_con_oferta": int(len(np.unique(cand["c"][elegidas[1]]))),
                         "calibracion": cal, "sin_prueba": sin_prueba,
                         "bandas": {op.TIPOS[t]: NOMBRES_BANDA[t] for t in NOMBRES_BANDA}}
    return blob, bloque, int(len(orden_p))
