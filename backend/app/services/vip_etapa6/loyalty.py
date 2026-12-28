"""Clientes VIP, etapa 6, parte 3 (tarjeta #16): Loyalty (puntos y canjes). numpy: lo importa solo el trabajo aparte
(app/jobs/vip_etapa6.py) y las pruebas.

Lo que llega: los puntos ganados y canjeados y los canjes de cada cliente VIP por mes (la carga de Fidelidad, solo los
VIP) y la venta de cada cliente VIP por mes (vip_cliente_mes).

- Totales por mes: puntos ganados y canjeados, canjes, socios con canje y qué parte de los VIP activos (los que
  compraron ese mes) canjeó.
- Canje y permanencia («asociación, no efecto»): de los VIP que compraron en T−11..T−6, se comparan los que canjearon en
  esa ventana con los que no: qué parte siguió comprando en T−2..T y cómo cambió su venta por mes. Por quintil de su
  gasto en T−11..T−6 (así no se compara a los que más gastan con los que menos) y ponderada con el reparto de los que
  canjearon, con su intervalo del 95%: por quintil, Wilson para cada parte y Newcombe para la diferencia; la ponderada
  combina los intervalos de cada quintil (Newcombe ponderado, el método MOVER de Zou y Donner), que con pocos o con una
  proporción en 0% o 100% no se achica de más (la aproximación normal sí: daba rangos angostos con dos personas). Con
  menos de 10 de un lado en un quintil, ese quintil va sin montos y no hay ponderada.
- Solo con Loyalty de toda la ventana de base: si a Loyalty le falta un mes de T−11..T−6, el «Acá va» (si no, todos
  quedarían como «no canjearon»).
- Los blobs (vip_por_cliente, en el formato de la etapa 3): «loyalty:AAAA-MM» (hasta 12 meses: de cada cliente,
  ganados, canjeados y canjes) y «loyalty:clientes» (esos meses juntos y el último mes con canje), para la ficha y para
  sumar un grupo del filtro. «desde» es el primer mes que de verdad tiene Loyalty (no T−11 si Loyalty empieza después).
- Si el archivo no trae la cantidad de canjes, cada mes con puntos canjeados cuenta como 1 canje: el resumen lo dice
  («canjes_aproximados»).
"""
from __future__ import annotations

import math

import numpy as np

from app.services.clientes_vip_reglas import desde_hasta, mes_en_palabras

Z = 1.959964
MINIMO_POR_LADO = 10
MESES_BLOBS = 12
QUINTILES = 5
# Sin jerga (la lee Fidelidad): ni «T−11», ni los nombres de los métodos (Wilson y Newcombe, en el docstring de arriba).
REGLA = ("Asociación, no efecto: los que canjean ya eran distintos antes de canjear (por eso se comparan dentro de cada "
         "quintil de gasto). De los VIP que compraron en los 6 meses de base, se compara a los que canjearon en esos "
         "meses con los que no: qué parte siguió comprando en los últimos 3 meses y cuánto cambió su venta por mes. Lo "
         "de «entre … y …» es el rango donde está el número con 95% de confianza (depende de cuántos clientes hay de "
         "cada lado); el total combina los de cada quintil. Con menos de 10 clientes de un lado en un quintil, ese "
         "quintil dice solo cuántos son y no hay total.")
SIN_COMPRAS_EN_LA_BASE = "Acá va: ningún VIP compró en la ventana de base."
SIN_VIP_EN_LA_CARGA = "Acá va: la carga de Loyalty no trajo ningún cliente VIP; la pasa Fidelidad."
CANJES_APROXIMADOS = ("El archivo de Loyalty no trae la cantidad de canjes (o la trae vacía): cada mes con puntos "
                      "canjeados cuenta como 1 canje.")


def mes_abs(t: str) -> int:
    return int(t[:4]) * 12 + int(t[5:7]) - 1


def mes_txt(a: int) -> str:
    return f"{a // 12:04d}-{a % 12 + 1:02d}"


def wilson(x: int, n: int) -> tuple[float, float]:
    """El intervalo de Wilson (95%) de una proporción x/n."""
    if n <= 0:
        return 0.0, 1.0
    p = x / n
    d = 1 + Z * Z / n
    centro = (p + Z * Z / (2 * n)) / d
    medio = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return max(0.0, centro - medio), min(1.0, centro + medio)


def newcombe(x1: int, n1: int, x0: int, n0: int) -> tuple[float, float, float]:
    """La diferencia p1 − p0 y su intervalo del 95% (Newcombe, con los de Wilson de cada parte)."""
    p1, p0 = x1 / n1, x0 / n0
    l1, u1 = wilson(x1, n1)
    l0, u0 = wilson(x0, n0)
    d = p1 - p0
    return d, d - math.sqrt((p1 - l1) ** 2 + (u0 - p0) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p0 - l0) ** 2)


def _r(x, n=4):
    return None if x is None else round(float(x), n)


def arreglos(filas_loyalty) -> tuple[np.ndarray, ...]:
    """De las filas de una parte ([id, mes, ganados, canjeados, canjes]) a cinco arreglos. Sin el dato de canjes, NaN
    (Datos lo cuenta y pone un canje por mes con puntos canjeados)."""
    n = len(filas_loyalty)
    return (np.fromiter((int(f[0]) for f in filas_loyalty), np.int64, n),
            np.fromiter((mes_abs(f[1]) for f in filas_loyalty), np.int64, n),
            np.fromiter((float(f[2] or 0) for f in filas_loyalty), np.float64, n),
            np.fromiter((float(f[3] or 0) for f in filas_loyalty), np.float64, n),
            np.fromiter(((float(f[4]) if len(f) > 4 and f[4] is not None else np.nan) for f in filas_loyalty),
                        np.float64, n))


def de_esos_meses(trozo: tuple[np.ndarray, ...], meses: set[int]) -> tuple[np.ndarray, ...]:
    """Solo las filas de esos meses (absolutos): lo de una carga vieja que una más nueva no reemplazó."""
    sel = np.isin(trozo[1], np.fromiter(meses, np.int64, len(meses)))
    return tuple(x[sel] for x in trozo)


class Datos:
    """Loyalty y la venta, en arreglos: (ids, mes absoluto, ganados, canjeados, canjes) y (ids, mes, venta)."""

    def __init__(self, filas_loyalty, ids_v, mes_v, venta_v):
        self._poner(arreglos(filas_loyalty), ids_v, mes_v, venta_v)

    @classmethod
    def de_arreglos(cls, trozos: list[tuple[np.ndarray, ...]], ids_v, mes_v, venta_v) -> "Datos":
        """Con los arreglos de cada parte (así el trabajo lee de a una parte por vez)."""
        d = cls.__new__(cls)
        juntos = (tuple(np.concatenate([t[k] for t in trozos]) for k in range(5)) if trozos
                  else tuple(np.zeros(0, x) for x in (np.int64, np.int64, np.float64, np.float64, np.float64)))
        d._poner(juntos, ids_v, mes_v, venta_v)
        return d

    def _poner(self, l_, ids_v, mes_v, venta_v) -> None:
        self.l_id, self.l_mes, self.l_g, self.l_c, self.l_k = l_
        sin_canjes = np.isnan(self.l_k)
        # Sin el dato de canjes: un canje por cada mes con puntos canjeados (y se dice cuántas filas fueron así).
        self.canjes_aproximados = int(sin_canjes.sum())
        if self.canjes_aproximados:
            self.l_k = np.where(sin_canjes, (self.l_c > 0).astype(np.float64), self.l_k)
        self.v_id = np.asarray(ids_v, np.int64)
        self.v_mes = np.asarray(mes_v, np.int64)
        self.v_venta = np.asarray(venta_v, np.float64)


def totales_por_mes(d: Datos) -> list[dict]:
    salida = []
    meses = sorted(set(d.l_mes.tolist()))
    for m in meses[-24:]:
        sel = d.l_mes == m
        canjeo = sel & ((d.l_k > 0) | (d.l_c > 0))
        socios = np.unique(d.l_id[canjeo])
        activos = np.unique(d.v_id[(d.v_mes == m) & (d.v_venta > 0)])
        con = int(np.isin(socios, activos).sum())
        salida.append({"mes": mes_txt(m), "puntos_ganados": round(float(d.l_g[sel].sum())),
                       "puntos_canjeados": round(float(d.l_c[sel].sum())), "canjes": round(float(d.l_k[sel].sum())),
                       "socios_con_canje": int(len(socios)), "vip_activos": int(len(activos)) if len(activos) else None,
                       "pct_activos_que_canjearon": _r(100 * con / len(activos), 1) if len(activos) else None})
    return salida


# Los «Acá va» con meses (pedido #43, cuarta vuelta): el castellano de siempre en `aca_va` y, para la pantalla en otro
# idioma, su código y los meses en AAAA-MM (`aca_va_clave` y `aca_va_params`); la pantalla nombra los meses en su
# idioma (frontend/lib/clientes-vip/textos.ts). El código se escribe entero acá porque vip_textos importa este módulo.
CLAVE_FALTAN_MESES_VIP = "clientesVip.servidor.acaVa.faltanMesesVip"
CLAVE_FALTAN_MESES_LOYALTY = "clientesVip.servidor.acaVa.faltanMesesLoyalty"
_HASTA_CUATRO = 4


def _lista_de_meses(meses: list[str]) -> str:
    """Hasta cuatro meses en palabras, separados por coma, con «…» si hay más."""
    return ", ".join(mes_en_palabras(m) for m in meses[:_HASTA_CUATRO]) + ("…" if len(meses) > _HASTA_CUATRO else "")


def aca_va_faltan_meses_vip(falta: list[str]) -> dict:
    """Faltan meses de la venta VIP en los 12 de la comparación. Pura."""
    return {"aca_va": (f"Acá va: faltan meses de la venta VIP para comparar ({_lista_de_meses(falta)}); los pasa "
                       "Fidelidad con el archivo VIP."),
            "aca_va_clave": CLAVE_FALTAN_MESES_VIP,
            "aca_va_params": {"meses": falta[:_HASTA_CUATRO], "mas": len(falta) > _HASTA_CUATRO}}


def aca_va_faltan_meses_loyalty(falta: list[str], desde: str, hasta: str) -> dict:
    """Faltan meses de Loyalty en los 6 de base (de `desde` a `hasta`, AAAA-MM). Pura."""
    return {"aca_va": (f"Acá va: faltan meses de Loyalty en los 6 meses de base ({_lista_de_meses(falta)}; la base va "
                       f"{desde_hasta(desde, hasta)}); los pasa Fidelidad."),
            "aca_va_clave": CLAVE_FALTAN_MESES_LOYALTY,
            "aca_va_params": {"meses": falta[:_HASTA_CUATRO], "mas": len(falta) > _HASTA_CUATRO, "desde": desde,
                              "hasta": hasta}}


def canje_y_permanencia(d: Datos, T: int) -> dict:
    """De los VIP que compraron en T−11..T−6: los que canjearon contra los que no, por quintil y ponderada."""
    vip_meses = set(d.v_mes.tolist())
    falta = [mes_txt(m) for m in range(T - 11, T + 1) if m not in vip_meses]
    if falta:
        return {**aca_va_faltan_meses_vip(falta), "regla": REGLA}
    # Sin Loyalty de un mes de la ventana de base, los que canjearon ese mes quedarían como «no canjearon».
    falta_l = [mes_txt(m) for m in range(T - 11, T - 5) if m not in meses_de_loyalty(d)]
    if falta_l:
        return {**aca_va_faltan_meses_loyalty(falta_l, mes_txt(T - 11), mes_txt(T - 6)), "regla": REGLA,
                "base": f"{mes_txt(T - 11)} a {mes_txt(T - 6)}"}
    en_base = (d.v_mes >= T - 11) & (d.v_mes <= T - 6)
    en_salida = (d.v_mes >= T - 2) & (d.v_mes <= T)
    ids = np.unique(d.v_id[en_base & (d.v_venta > 0)])
    if not len(ids):
        return {"aca_va": SIN_COMPRAS_EN_LA_BASE, "regla": REGLA}
    pos_b = np.searchsorted(ids, d.v_id[en_base])
    ok_b = (pos_b < len(ids)) & (ids[np.minimum(pos_b, len(ids) - 1)] == d.v_id[en_base])
    base = np.bincount(pos_b[ok_b], weights=d.v_venta[en_base][ok_b], minlength=len(ids))
    pos_s = np.searchsorted(ids, d.v_id[en_salida])
    ok_s = (pos_s < len(ids)) & (ids[np.minimum(pos_s, len(ids) - 1)] == d.v_id[en_salida])
    salida_v = np.bincount(pos_s[ok_s], weights=d.v_venta[en_salida][ok_s], minlength=len(ids))
    siguio = np.bincount(pos_s[ok_s], weights=(d.v_venta[en_salida][ok_s] > 0).astype(float), minlength=len(ids)) > 0
    cambio = salida_v / 3 - base / 6
    canje_b = (d.l_mes >= T - 11) & (d.l_mes <= T - 6) & ((d.l_k > 0) | (d.l_c > 0))
    canjeo = np.isin(ids, d.l_id[canje_b])
    orden = np.lexsort((ids, base))
    q = np.empty(len(ids), np.int64)
    q[orden] = 1 + (np.arange(len(ids)) * QUINTILES) // len(ids)
    filas = []
    N1 = int(canjeo.sum())
    # La ponderada: la diferencia y, para su intervalo (MOVER), lo que se aleja cada parte hacia abajo y hacia arriba.
    pond = {"diff": 0.0, "abajo": 0.0, "arriba": 0.0, "monto": 0.0, "var_monto": 0.0, "con_montos": True,
            "con_prop": True}
    for k in range(1, QUINTILES + 1):
        a, b = (q == k) & canjeo, (q == k) & ~canjeo
        n1, n0 = int(a.sum()), int(b.sum())
        x1, x0 = int(siguio[a].sum()), int(siguio[b].sum())
        fila = {"quintil": k, "canjearon": n1, "no_canjearon": n0}
        if n1 and n0 and (n1 < MINIMO_POR_LADO or n0 < MINIMO_POR_LADO):
            fila["pocos"] = f"Menos de {MINIMO_POR_LADO} de un lado: solo cuántos son."
        elif n1 and n0:
            d_, lo, hi = newcombe(x1, n1, x0, n0)
            fila.update({"siguieron_canje_pct": _r(100 * x1 / n1, 1), "siguieron_sin_canje_pct": _r(100 * x0 / n0, 1),
                         "diferencia_puntos": _r(100 * d_, 1), "rango_puntos": [_r(100 * lo, 1), _r(100 * hi, 1)]})
            w = n1 / N1 if N1 else 0
            p1, p0 = x1 / n1, x0 / n0
            l1, u1 = wilson(x1, n1)
            l0, u0 = wilson(x0, n0)
            pond["diff"] += w * d_
            pond["abajo"] += w * w * ((p1 - l1) ** 2 + (u0 - p0) ** 2)
            pond["arriba"] += w * w * ((u1 - p1) ** 2 + (p0 - l0) ** 2)
        if n1 and (n1 < MINIMO_POR_LADO or n0 < MINIMO_POR_LADO):
            # Con pocos de un lado, ese quintil se ve con su rango (ancho), pero no entra en una ponderada.
            pond["con_prop"] = False
        if n1 >= MINIMO_POR_LADO and n0 >= MINIMO_POR_LADO:
            m1, m0 = float(cambio[a].mean()), float(cambio[b].mean())
            v1, v0 = float(cambio[a].var(ddof=1)), float(cambio[b].var(ddof=1))
            ee = math.sqrt(v1 / n1 + v0 / n0)
            fila.update({"cambio_venta_canje": round(m1), "cambio_venta_sin_canje": round(m0),
                         "diferencia_venta": round(m1 - m0), "rango_venta": [round(m1 - m0 - Z * ee), round(m1 - m0 + Z * ee)]})
            w = n1 / N1 if N1 else 0
            pond["monto"] += w * (m1 - m0)
            pond["var_monto"] += w * w * ee * ee
        elif n1:
            pond["con_montos"] = False
            fila["sin_montos"] = f"Menos de {MINIMO_POR_LADO} de un lado: sin montos."
        filas.append(fila)
    ponderada, sin_ponderada = None, None
    if N1 and pond["con_prop"]:
        # Newcombe ponderado (MOVER, Zou y Donner): los rangos de Wilson de cada parte, combinados con sus pesos.
        ponderada = {"diferencia_puntos": _r(100 * pond["diff"], 1),
                     "rango_puntos": [_r(100 * (pond["diff"] - math.sqrt(pond["abajo"])), 1),
                                      _r(100 * (pond["diff"] + math.sqrt(pond["arriba"])), 1)]}
        if pond["con_montos"]:
            ee_m = math.sqrt(pond["var_monto"])
            ponderada.update({"diferencia_venta": round(pond["monto"]),
                              "rango_venta": [round(pond["monto"] - Z * ee_m), round(pond["monto"] + Z * ee_m)]})
    elif N1:
        sin_ponderada = (f"En algún quintil hay menos de {MINIMO_POR_LADO} de un lado: no hay total (cada quintil va "
                         "por separado).")
    return {"mes": mes_txt(T), "base": f"{mes_txt(T - 11)} a {mes_txt(T - 6)}", "despues": f"{mes_txt(T - 2)} a {mes_txt(T)}",
            "clientes": int(len(ids)), "canjearon": N1, "por_quintil": filas, "ponderada": ponderada,
            "sin_ponderada": sin_ponderada, "es_estimacion": True, "regla": REGLA}


def meses_de_loyalty(d: Datos) -> set[int]:
    """Los meses (absolutos) que trajo Loyalty: los que dijeron las cargas (`meses_cargados`, los pone el trabajo) o, si
    no, los que tienen alguna fila."""
    cargados = getattr(d, "meses_cargados", None)
    return set(cargados) if cargados else set(d.l_mes.tolist())


def blobs(d: Datos, T: int) -> tuple[list[tuple[str, np.ndarray, dict]], dict]:
    """Los blobs por cliente: [(clave, ids, columnas)] de hasta los últimos 12 meses y el de esos meses juntos de cada
    cliente. «desde» es el primer mes con Loyalty de esos 12 (no T−11 si Loyalty empieza después)."""
    salida = []
    con_dato = [m for m in meses_de_loyalty(d) if T - MESES_BLOBS + 1 <= m <= T]
    desde = min(con_dato) if con_dato else T
    for m in range(desde, T + 1):
        sel = d.l_mes == m
        if not sel.any():
            continue
        ids, inv = np.unique(d.l_id[sel], return_inverse=True)
        cols = {k: np.bincount(inv, weights=x[sel], minlength=len(ids)) for k, x in
                (("ganados", d.l_g), ("canjeados", d.l_c), ("canjes", d.l_k))}
        salida.append((f"loyalty:{mes_txt(m)}", ids, cols))
    sel = (d.l_mes >= desde) & (d.l_mes <= T)
    ids, inv = np.unique(d.l_id[sel], return_inverse=True)
    cols = {k: np.bincount(inv, weights=x[sel], minlength=len(ids)) for k, x in
            (("ganados", d.l_g), ("canjeados", d.l_c), ("canjes", d.l_k))}
    ultimo = np.zeros(len(ids), np.int64)
    con = (d.l_k[sel] > 0) | (d.l_c[sel] > 0)
    if con.any():
        meses = d.l_mes[sel][con]
        np.maximum.at(ultimo, inv[con], (meses // 12) * 100 + meses % 12 + 1)
    cols["ultimo_canje"] = ultimo
    return salida, {"clave": "loyalty:clientes", "ids": ids, "cols": cols, "desde": mes_txt(desde), "hasta": mes_txt(T)}


def calcular(d: Datos) -> dict:
    """El resumen (sin ids): totales por mes, canje y permanencia y la cobertura."""
    meses_l = sorted(set(d.l_mes.tolist()))
    meses_v = sorted(set(d.v_mes.tolist()))
    if not meses_l:
        return {"aca_va": SIN_VIP_EN_LA_CARGA}
    comunes = [m for m in meses_l if m in set(meses_v)]
    T = comunes[-1] if comunes else meses_l[-1]
    socios = np.unique(d.l_id)
    vip = np.unique(d.v_id)
    cargados = sorted(meses_de_loyalty(d))
    huecos = [mes_txt(m) for m in range(cargados[0], cargados[-1] + 1) if m not in set(cargados)]
    salida = {"meses": totales_por_mes(d), "T": mes_txt(T),
              "canje_y_permanencia": canje_y_permanencia(d, T),
              "cobertura": {"socios_vip": int(len(socios)), "vip": int(len(vip)),
                            "pct": _r(100 * np.isin(vip, socios).mean(), 1) if len(vip) else None,
                            "desde": mes_txt(cargados[0]), "hasta": mes_txt(cargados[-1]),
                            "meses": len(cargados), "faltan": huecos}}
    if getattr(d, "canjes_aproximados", 0):
        salida["canjes_aproximados"] = {"filas": d.canjes_aproximados, "aviso": CANJES_APROXIMADOS}
    return salida
