"""Clientes VIP, etapa 6, parte 2 (tarjeta #15): quiénes serían VIP hoy y el control de la caída. numpy: lo importa solo
el trabajo aparte (app/jobs/vip_etapa6.py) y las pruebas.

Lo que llega: la venta de todos los clientes ya resumida por el navegador (frontend/lib/clientes-vip/otras-cargas.ts):
por trimestre (hasta 12), de los clientes que estuvieron entre los que más compraron (el tope, 50.000 por defecto) en
alguna ventana de 4 trimestres, más los totales de TODOS los clientes por trimestre.

1. La regla de selección. Si Fidelidad la cargó (ventana, top N o monto mínimo, y meses mínimos con compra), esa. Si no,
   se deduce: para cada ventana de 4 trimestres, el top N (N = los VIP de hoy) y cuánto coincide con la lista real
   (|top N ∩ VIP| / N). Gana la mejor («regla deducida: coincide en X%»); si ninguna pasa de 60%, «Acá va» y no se
   calcula nada que dependa de ella. La coincidencia de una regla cargada es |elegidos ∩ VIP| / max(elegidos, VIP):
   una regla que elige de más (o de menos) no coincide en 100% aunque todos los VIP estén entre sus elegidos.
2. Quiénes serían VIP hoy (no es estimación: es aplicar la regla a la última ventana completa): seguirían, saldrían y
   entrarían, con cuántos son y su venta, y el umbral de entonces contra el de hoy.
3. El control de la caída («Estimación»). S es la ventana de la elección, L la última y P la que está a la misma
   distancia antes de S que L después: h = L − S trimestres y P = S − h. El placebo se mide en el mismo horizonte que
   la caída (si no, la baja normal de los trimestres de más terminaría en la «pérdida real»).
   - g, la tendencia de la tienda: el total de todos los clientes en L sobre el total en S, SIN el grupo (si no, la caída
     propia del grupo se metería en la tendencia: con los VIP pesando una parte grande de la venta, una pérdida real
     del grupo se leería como «la tienda bajó»).
   - El placebo: la misma regla aplicada en P. p = [venta en S de los elegidos en P / su venta en P] / g(P→S), con
     g(P→S) también sin ese grupo: cuánto cae, en h trimestres, un grupo solo por haberlo elegido en su mejor momento
     (la regresión a la media).
   - La caída en plata, D = V_S − V_L, en tres partes que suman exacto: la tendencia de la tienda A = V_S·(1−g), haberlos
     elegido en su mejor momento B = V_S·g·(1−p) y la pérdida real del grupo C = V_S·g·p − V_L.
   - El rango: 500 remuestreos (con semilla fija) de los elegidos del placebo, el 90% de p y, con eso, de B y C. El
     supuesto va al pie: a los VIP les pasa lo mismo que les habría pasado a los elegidos h trimestres antes (el
     remuestreo no cubre el error de ese supuesto).
   - Sin P (el archivo no llega h trimestres antes de S) o si S y L se pisan: A sola, B y C juntas, y el «Acá va».
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from app.services.clientes_vip_reglas import mes_en_palabras, trimestres_en_palabras

COINCIDENCIA_MINIMA = 0.60
PRESENCIA_MINIMA = 0.90
REMUESTREOS = 500
SEMILLA = 20261222
VENTANA = 4               # trimestres de la regla deducida
TOPE_POR_DEFECTO = 50_000

SUPUESTO = ("Supuesto: a los VIP les pasa lo mismo que les habría pasado a los elegidos con la misma regla la misma "
            "cantidad de trimestres antes (el placebo). El rango (90%) es el de remuestrear a esos elegidos: no cubre el "
            "error de ese supuesto.")
REGLA_CAIDA = ("Estimación. La caída de la venta de los VIP entre los meses en que se los eligió y los últimos se "
               "reparte en tres partes que suman exacto: la tendencia de la tienda (cuánto cambió la venta de todos los "
               "demás clientes en esos mismos meses), haberlos elegido en su mejor momento (lo que cae un grupo elegido "
               "igual, con la misma regla, el mismo tiempo antes) y lo que queda, la pérdida real del grupo.")
ACA_VA_REGLA = "Acá va: falta la regla con que se eligió a los VIP (ventana, top N o monto mínimo); la pasa Fidelidad."
SIN_VIP = "Acá va: todavía no hay clientes VIP cargados."
ACA_VA_P = ("Acá va: para separar «haberlos elegido en su mejor momento» de la pérdida real hace falta la venta de "
            "todos los clientes de los {h} trimestres antes de la elección (el mismo tiempo que hay de la elección a "
            "los últimos meses, {ventana}); la pasa inteligencia comercial. Mientras tanto, la tendencia de la tienda "
            "va sola y lo demás junto.")
NO_CRUZA = ("El número de cliente no cruza: solo {pct} de los VIP de hoy están en el archivo de todos los clientes "
            "(hace falta 90% o más). Puede ser otro número de cliente o un archivo de otros clientes: no se calcula "
            "nada hasta que cruce.")


# Textos fijos que la pantalla traduce con su código (vip_textos.py, pedido #43).
ACA_VA_SIN_CUATRO_TRIMESTRES = ("Acá va: el archivo de todos los clientes no tiene 4 trimestres completos seguidos; lo pasa "
                                "inteligencia comercial.")
ACA_VA_MAS_DE_CUATRO_TRIMESTRES = ("Acá va: los meses de la regla tocan más de 4 trimestres y se calcula con 4 como máximo; la cambia "
                                   "Fidelidad en Selección › La regla.")
ACA_VA_TRIMESTRE_INCOMPLETO = ("Acá va: algún trimestre de la ventana de la regla está incompleto en el archivo de todos los "
                               "clientes; lo pasa inteligencia comercial.")
ACA_VA_NO_ELIGE_A_NADIE = ("Acá va: con la venta del archivo, la regla no elige a ningún cliente (revisá el monto mínimo o los "
                           "meses mínimos con compra); la cambia Fidelidad en Selección › La regla.")
ACA_VA_SIN_VENTA_EN_LA_ELECCION = "Acá va: no hay venta en la ventana de la elección para comparar."
ACA_VA_SIN_VENTA_EN_EL_PLACEBO = ("Acá va: en la ventana del placebo no hay venta para comparar; la pasa inteligencia comercial. "
                                  "Mientras tanto, la tendencia de la tienda va sola y lo demás junto.")
REGLA_HOY = ("Aplicar la misma regla a la última ventana completa: no es una estimación. «Saldrían» son VIP que "
             "hoy no calificarían; «entrarían», clientes que no son VIP y hoy sí.")


def pct_es(x: float | None) -> str:
    """«0,0%» con coma, como el resto de la pantalla."""
    return "—" if x is None else f"{x:.1f}%".replace(".", ",")


@dataclass
class Todos:
    """La venta de todos los clientes, ya resumida: ids ordenados, venta (n × Q) y meses con compra (n × Q, 0 a 3) por
    trimestre, la descripción de cada trimestre y los totales de TODOS los clientes por trimestre."""
    ids: np.ndarray
    V: np.ndarray
    M: np.ndarray
    trimestres: list[dict]
    totales: list[dict]
    tope: int = TOPE_POR_DEFECTO
    clientes_total: int | None = None
    completos: list[bool] = field(default_factory=list)

    def __post_init__(self):
        o = np.argsort(self.ids, kind="stable")
        self.ids, self.V, self.M = self.ids[o].astype(np.int64), self.V[o].astype(np.float64), self.M[o].astype(np.int8)
        if not self.completos:
            self.completos = [bool(t.get("completo", True)) for t in self.trimestres]

    @property
    def Q(self) -> int:
        return len(self.trimestres)

    def etiqueta(self, s: int, W: int) -> str:
        a, b = self.trimestres[s]["t"], self.trimestres[s + W - 1]["t"]
        return a if W == 1 else f"{a} a {b}"

    def total(self, s: int, W: int) -> float:
        return float(sum(float(self.totales[q].get("venta") or 0) for q in range(s, s + W)))


def trimestre_de(mes: str) -> str:
    """«2025-05» → «2025-T2»."""
    return f"{mes[:4]}-T{(int(mes[5:7]) - 1) // 3 + 1}"


def ventanas(completos: list[bool], W: int) -> list[int]:
    """Los comienzos de las ventanas de W trimestres seguidos y completos."""
    return [s for s in range(len(completos) - W + 1) if all(completos[s:s + W])]


def elegir(t: Todos, s: int, W: int, regla: dict) -> np.ndarray:
    """Los elegidos por la regla en la ventana s..s+W−1 (máscara sobre t.ids): top N (empates por número de cliente,
    el menor primero) o monto mínimo; con meses mínimos con compra, solo los que los cumplen. Nadie sin compras."""
    suma = t.V[:, s:s + W].sum(1)
    cand = suma > 0
    if regla.get("meses_min"):
        cand &= t.M[:, s:s + W].sum(1, dtype=np.int64) >= int(regla["meses_min"])
    sel = np.zeros(len(t.ids), bool)
    if regla.get("criterio") == "monto":
        return cand & (suma >= float(regla["monto_min"]))
    idx = np.flatnonzero(cand)
    orden = idx[np.lexsort((t.ids[idx], -suma[idx]))]
    sel[orden[:int(regla["n"])]] = True
    return sel


def _umbral(t: Todos, sel: np.ndarray, s: int, W: int) -> float | None:
    """La venta del último que entró (la menor de los elegidos)."""
    if not sel.any():
        return None
    return float(t.V[sel][:, s:s + W].sum(1).min())


def deducir(t: Todos, vip: np.ndarray, n: int) -> dict:
    """La ventana de 4 trimestres cuyo top N coincide más con la lista de hoy. {"coincidencias": [...], ...}."""
    filas = []
    for s in ventanas(t.completos, VENTANA):
        sel = elegir(t, s, VENTANA, {"criterio": "top", "n": n})
        filas.append({"desde": s, "ventana": t.etiqueta(s, VENTANA), "coincidencia": round(float((sel & vip).sum()) / n, 4)})
    if not filas:
        return {"aca_va": ACA_VA_SIN_CUATRO_TRIMESTRES, "coincidencias": []}
    # Si dos ventanas coinciden igual, la más vieja (con datos reales casi no pasa).
    mejor = max(filas, key=lambda x: (x["coincidencia"], -x["desde"]))
    salida = {"origen": "deducida", "criterio": "top", "n": n, "meses_min": 0, "W": VENTANA, "desde_t": mejor["desde"],
              "ventana": mejor["ventana"], "coincidencia": mejor["coincidencia"], "coincidencias": filas,
              "texto": f"Los {n:,} que más compraron de {trimestres_en_palabras(mejor['ventana'])}.".replace(",", ".")}
    if mejor["coincidencia"] < COINCIDENCIA_MINIMA:
        salida["aca_va"] = (f"{ACA_VA_REGLA} Ninguna ventana de 4 trimestres coincide en 60% o más con la lista de hoy "
                            f"(la mejor, {trimestres_en_palabras(t.etiqueta(mejor['desde'], VENTANA))}, en "
                            f"{100 * mejor['coincidencia']:.0f}%).")
    return salida


def de_la_cargada(t: Todos, regla: dict, vip: np.ndarray, n_vip: int) -> dict:
    """La regla que cargó Fidelidad, llevada a los trimestres del archivo."""
    etiquetas = [x["t"] for x in t.trimestres]
    desde, hasta = trimestre_de(regla["desde"]), trimestre_de(regla["hasta"])
    if desde not in etiquetas or hasta not in etiquetas:
        return {"aca_va": (f"Acá va: los meses de la regla (de {mes_en_palabras(regla['desde'])} a "
                           f"{mes_en_palabras(regla['hasta'])}) no están en el archivo de todos los clientes; lo pasa "
                           "inteligencia comercial."), "origen": "cargada"}
    s, e = etiquetas.index(desde), etiquetas.index(hasta)
    W = e - s + 1
    if W < 1 or W > VENTANA:
        # La ventana ya no lo deja guardar (validar_regla); queda por una regla guardada antes.
        return {"aca_va": ACA_VA_MAS_DE_CUATRO_TRIMESTRES, "origen": "cargada"}
    if not all(t.completos[s:e + 1]):
        return {"aca_va": ACA_VA_TRIMESTRE_INCOMPLETO, "origen": "cargada"}
    salida = {"origen": "cargada", "criterio": regla.get("criterio", "top"), "W": W, "desde_t": s,
              "n": int(regla.get("n") or n_vip), "monto_min": regla.get("monto_min"),
              "meses_min": int(regla.get("meses_min") or 0), "ventana": t.etiqueta(s, W)}
    sel = elegir(t, s, W, salida)
    elegidos, en_comun = int(sel.sum()), int((sel & vip).sum())
    # La coincidencia mira los dos lados: cuántos VIP elige la regla y cuántos de los que elige son VIP (una regla que
    # elige el triple no coincide en 100% aunque todos los VIP estén entre sus elegidos).
    salida["coincidencia"] = round(en_comun / max(elegidos, n_vip, 1), 4)
    salida["elegidos"] = elegidos
    salida["vip_que_elige_pct"] = round(100 * en_comun / max(n_vip, 1), 1)
    salida["elegidos_que_son_vip_pct"] = round(100 * en_comun / elegidos, 1) if elegidos else None
    que = (f"Los {salida['n']:,} que más compraron" if salida["criterio"] == "top"
           else f"Los que compraron $ {float(salida['monto_min']):,.0f} o más").replace(",", ".")
    meses = f", con compra en {salida['meses_min']} meses o más" if salida["meses_min"] else ""
    # El texto es la regla; cuántos elige y cuánto coincide van aparte (la pantalla los muestra una vez, con un decimal).
    salida["texto"] = f"{que} de {trimestres_en_palabras(salida['ventana'])}{meses}."
    if not elegidos:
        # Una regla que no elige a nadie (un monto que nadie alcanza, más meses mínimos que los de la ventana): «Hoy»
        # diría que salen todos los VIP y la lista de los que saldrían serían todos.
        salida["aca_va"] = ACA_VA_NO_ELIGE_A_NADIE
        return salida
    # El archivo de todos los clientes viene por trimestre: una ventana que no empieza o no termina con un trimestre
    # se calcula con los trimestres enteros que la cubren, y se dice.
    primero = f"{regla['desde'][:4]}-{3 * ((int(regla['desde'][5:7]) - 1) // 3) + 1:02d}"
    ultimo = f"{regla['hasta'][:4]}-{3 * ((int(regla['hasta'][5:7]) - 1) // 3) + 3:02d}"
    if primero != regla["desde"] or ultimo != regla["hasta"]:
        salida["aviso_ventana"] = (f"La regla va de {mes_en_palabras(regla['desde'])} a {mes_en_palabras(regla['hasta'])}, "
                                   f"pero la venta de todos los clientes viene por trimestre: se calcula de "
                                   f"{mes_en_palabras(primero)} a {mes_en_palabras(ultimo)} ({3 * W} meses).")
    return salida


def _bootstrap(num: np.ndarray, den: np.ndarray, factor: float, semilla: int = SEMILLA) -> tuple[float, float]:
    """El 90% de p = (Σ num / Σ den) / factor remuestreando a los elegidos (con reposición), con semilla fija."""
    rng = np.random.default_rng(semilla)
    k = len(num)
    ps = np.empty(REMUESTREOS)
    for b in range(REMUESTREOS):
        i = rng.integers(0, k, k)
        d = den[i].sum()
        ps[b] = (num[i].sum() / d) / factor if d > 0 else np.nan
    ps = ps[np.isfinite(ps)]
    return float(np.percentile(ps, 5)), float(np.percentile(ps, 95))


def caida(t: Todos, vip: np.ndarray, regla: dict) -> dict:
    """El control de la caída (ver el docstring). Todo en la plata del archivo de todos los clientes."""
    s, W = regla["desde_t"], regla["W"]
    finales = ventanas(t.completos, W)
    L = finales[-1]
    VS = float(t.V[vip][:, s:s + W].sum())
    VL = float(t.V[vip][:, L:L + W].sum())
    # La tendencia de los demás clientes (el total sin el grupo).
    TS, TL = t.total(s, W) - VS, t.total(L, W) - VL
    g = TL / TS if TS > 0 and TL > 0 else None
    base = {"es_estimacion": True, "regla": REGLA_CAIDA, "supuesto": SUPUESTO,
            "ventanas": {"S": t.etiqueta(s, W), "L": t.etiqueta(L, W)},
            "V_S": round(VS), "V_L": round(VL), "D": round(VS - VL), "g": round(g, 4) if g is not None else None}
    if g is None or VS <= 0:
        return {**base, "aca_va": ACA_VA_SIN_VENTA_EN_LA_ELECCION}
    suma_S = t.V[vip][:, s:s + W].sum(1)
    suma_L = t.V[vip][:, L:L + W].sum(1)
    base["dejaron"] = int(((suma_S > 0) & (suma_L <= 0)).sum())
    base["siguen_menos"] = int(((suma_L > 0) & (suma_L < suma_S)).sum())
    A = VS * (1 - g)
    # El placebo, en el mismo horizonte que la caída: h trimestres de S a L y h trimestres de P a S.
    h = L - s
    P = s - h
    base["horizonte_trimestres"] = h
    se_pisan = L <= s + W - 1
    if P < 0 or not all(t.completos[P:P + W]) or se_pisan:
        return {**base, "A": {"valor": round(A)}, "BC": {"valor": round(VS * g - VL)}, "B": None, "C": None,
                "aca_va": (ACA_VA_P.format(h=h, ventana=trimestres_en_palabras(t.etiqueta(L, W))) if not se_pisan else
                           "Acá va: la ventana de la elección y la última se pisan: hace falta la venta de un año más "
                           "para separar la caída.")}
    elegidos_P = elegir(t, P, W, regla)
    den = t.V[elegidos_P][:, P:P + W].sum(1)
    num = t.V[elegidos_P][:, s:s + W].sum(1)
    TP_resto = t.total(P, W) - float(den.sum())
    TS_resto = t.total(s, W) - float(num.sum())
    gPS = TS_resto / TP_resto if TP_resto > 0 and TS_resto > 0 else None
    if gPS is None or den.sum() <= 0:
        return {**base, "A": {"valor": round(A)}, "BC": {"valor": round(VS * g - VL)}, "B": None, "C": None,
                "aca_va": ACA_VA_SIN_VENTA_EN_EL_PLACEBO}
    p = float(num.sum() / den.sum()) / gPS
    p_lo, p_hi = _bootstrap(num, den, gPS)
    B = VS * g * (1 - p)
    C = VS * g * p - VL
    base["ventanas"]["P"] = t.etiqueta(P, W)
    return {**base, "A": {"valor": round(A)},
            "B": {"valor": round(B), "rango": [round(VS * g * (1 - p_hi)), round(VS * g * (1 - p_lo))]},
            "C": {"valor": round(C), "rango": [round(VS * g * p_lo - VL), round(VS * g * p_hi - VL)]},
            "p": round(p, 4), "p_rango": [round(p_lo, 4), round(p_hi, 4)], "elegidos_placebo": int(elegidos_P.sum()),
            "g_placebo": round(gPS, 4), "cierra": abs((A + B + C) - (VS - VL)) < 1e-6 * max(1.0, VS)}


def calcular(t: Todos, vip_ids, regla_cargada: dict | None = None) -> tuple[dict, np.ndarray, np.ndarray]:
    """Todo lo de la parte 2 que depende de la venta de todos los clientes. Devuelve (el resumen, sin ids; los que
    entrarían; los que saldrían)."""
    vip_ids = np.unique(np.asarray(list(vip_ids), np.int64))
    N = len(vip_ids)
    vip = np.isin(t.ids, vip_ids)
    presentes = int(vip.sum())
    vacio = np.zeros(0, np.int64)
    calidad = {"vip": N, "vip_en_el_archivo": presentes, "pct": round(100 * presentes / N, 1) if N else None,
               "clientes_en_el_resumen": int(len(t.ids)), "clientes_total": t.clientes_total, "tope": t.tope,
               "trimestres": [x["t"] for x in t.trimestres], "completos": t.completos, "aviso": None}
    salida = {"calidad": calidad}
    if not N:
        salida["aca_va"] = SIN_VIP
        return salida, vacio, vacio
    if presentes < PRESENCIA_MINIMA * N:
        calidad["aviso"] = NO_CRUZA.format(pct=pct_es(calidad["pct"]))
        salida["aca_va"] = calidad["aviso"]
        return salida, vacio, vacio
    if presentes < N:
        calidad["aviso"] = (f"{N - presentes:,} de los {N:,} VIP no están en el resumen del archivo (no estuvieron entre "
                            f"los {t.tope:,} que más compraron en ninguna ventana): cuentan con venta 0.").replace(",", ".")
    regla = de_la_cargada(t, regla_cargada, vip, N) if regla_cargada else deducir(t, vip, N)
    salida["regla"] = regla
    if regla.get("aca_va"):
        salida["aca_va"] = regla["aca_va"]
        return salida, vacio, vacio
    s, W = regla["desde_t"], regla["W"]
    L = ventanas(t.completos, W)[-1]
    sel_S = elegir(t, s, W, regla)
    sel_L = elegir(t, L, W, regla)
    seguirian, saldrian, entrarian = vip & sel_L, vip & ~sel_L, sel_L & ~vip

    def lado(m: np.ndarray) -> dict:
        return {"clientes": int(m.sum()), "venta_hoy": round(float(t.V[m][:, L:L + W].sum())),
                "venta_entonces": round(float(t.V[m][:, s:s + W].sum()))}
    aviso_tope = None
    if regla["criterio"] == "top" and regla["n"] > t.tope:
        aviso_tope = (f"La regla elige {regla['n']:,} clientes y el resumen del archivo guarda los {t.tope:,} que más "
                      "compraron: los del final pueden faltar (se puede subir el tope al cargar).").replace(",", ".")
    elif regla["criterio"] == "monto" and int(sel_L.sum()) >= 0.98 * t.tope:
        aviso_tope = (f"Con un monto mínimo entran {int(sel_L.sum()):,} clientes, casi el tope del resumen "
                      f"({t.tope:,}): puede haber más que no están (se puede subir el tope al cargar).").replace(",", ".")
    salida["hoy"] = {"ventana_entonces": t.etiqueta(s, W), "ventana_hoy": t.etiqueta(L, W),
                     "seguirian": lado(seguirian), "saldrian": lado(saldrian), "entrarian": lado(entrarian),
                     "umbral_entonces": _umbral(t, sel_S, s, W), "umbral_hoy": _umbral(t, sel_L, L, W),
                     "aviso_tope": aviso_tope,
                     "regla": REGLA_HOY}
    salida["caida"] = caida(t, vip, regla)
    no_estan = np.setdiff1d(vip_ids, t.ids)            # VIP que ni están en el resumen: tampoco calificarían
    salen = np.union1d(t.ids[saldrian], no_estan)
    salida["hoy"]["saldrian"]["clientes"] = int(len(salen))
    return salida, np.sort(t.ids[entrarian]), salen
