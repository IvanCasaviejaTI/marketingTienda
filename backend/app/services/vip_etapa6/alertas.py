"""Las alertas de cada cliente VIP (30/12/2026), con numpy: lo importa solo el trabajo aparte (app/jobs/vip_etapa6.py) y
las pruebas. Las reglas y las frases, en app/services/clientes_vip_alertas_reglas.py.

Entra lo que hay por mes: de cada cliente, la venta y los días con compra; por categoría, la venta; y de cada
subcategoría, en qué meses la compró. Sale, para cada mes cerrado que tiene un año antes, qué clientes estaban en alerta y
por qué, con la misma regla: así «quedó guardado» cómo estaba cada mes, y si un mes se vuelve a cargar corregido, su
historia también se corrige.

- Solo se miran meses CERRADOS (los de antes de este). Si el mes de hoy ya tiene compras (cuando los datos lleguen por
  hora), esas compras sirven para SALIR de la alerta, nunca para entrar: un mes a medias siempre parece una caída.
- Un mes que no se cargó no es un mes sin compras: se calcula solo si están ese y los 12 anteriores.
- La prueba hacia atrás: de los que estuvieron en cada alerta, qué parte siguió comprando menos de la mitad de lo suyo en
  los 3 meses siguientes, contra esa misma parte de todos los clientes.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.services import clientes_vip_alertas_reglas as r
from app.services.vip_resumenes import perfil as pf

BIT = r.BIT
# Las columnas de cada mes, de todos los clientes (los números de una alerta van en 0 para quien no la tiene).
COLUMNAS = (("ids", "q"), ("estado", "B"), ("tipos", "B"), ("plata", "i"), ("desde", "i"), ("pausa", "B"),
            ("pausa_antes", "B"), ("promedio", "i"), ("ahora", "i"), ("anio_antes", "i"), ("dias_ahora", "h"),
            ("dias_antes", "h"), ("cat", "h"), ("cat_antes", "i"), ("cat_ahora", "i"), ("hoy", "i"))


@dataclass
class Entrada:
    """Lo leído. `base`: el primer mes (año*12 + mes − 1); `hay`: si cada mes está cargado; V y D: venta y días (n × M);
    C: venta por categoría (n × K × M); `cerrados`: cuántos de los M meses son cerrados (el que sigue es el de hoy)."""
    ids: np.ndarray
    base: int
    hay: np.ndarray
    V: np.ndarray
    D: np.ndarray
    C: np.ndarray
    categorias: list[str]
    cerrados: int
    sucursal: np.ndarray | None = None
    sucursales: list[str] | None = None
    # Las subcategorías: (cliente, subcategoría, bits de los meses, venta por mes comprado), y el nombre de cada una.
    sub_cli: np.ndarray | None = None
    sub_id: np.ndarray | None = None
    sub_bits: np.ndarray | None = None
    sub_venta: np.ndarray | None = None
    subcategorias: list[tuple[str, int]] | None = None      # (nombre, posición de su categoría)


def _mes(e: Entrada, t: int) -> str:
    return r.mes_de_abs(e.base + t)


def meses_que_se_pueden(e: Entrada) -> list[int]:
    """Los meses cerrados con ese y los 12 anteriores cargados."""
    return [t for t in range(r.MESES_ANTES, e.cerrados) if e.hay[t - r.MESES_ANTES:t + 1].all()]


def pausas(e: Entrada) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(la pausa que lleva, la más larga de antes, si ya compró alguna vez), por cliente y mes. Un hueco de meses sin
    cargar corta la cuenta: no se sabe si compró."""
    n, M = e.V.shape
    lleva, antes = np.zeros((n, M), np.int16), np.zeros((n, M), np.int16)
    vista = np.zeros((n, M), bool)
    g, mx, ya = np.zeros(n, np.int16), np.zeros(n, np.int16), np.zeros(n, bool)
    for t in range(M):
        if not e.hay[t]:
            g[:], ya[:] = 0, False
        else:
            c = e.V[:, t] > 0
            mx = np.where(c & ya, np.maximum(mx, g), mx)
            g = np.where(c, 0, np.where(ya, g + 1, 0)).astype(np.int16)
            ya = ya | c
        lleva[:, t], antes[:, t], vista[:, t] = g, mx, ya
    return lleva, antes, vista


def _categorias(e: Entrada, t: int, promedio: np.ndarray) -> dict:
    """De cada cliente y categoría en el mes t: lo que compraba por mes (el año antes de los últimos 3 meses), lo de los
    últimos 3 y lo de los mismos 3 del año anterior, sin los meses en que esa categoría no vino en el archivo."""
    ult = np.arange(t - r.MESES_CORTOS + 1, t + 1)
    ven = np.arange(max(0, t - r.MESES_CORTOS - r.MESES_ANTES + 1), t - r.MESES_CORTOS + 1)
    ven = ven[e.hay[ven]]
    tot = e.C.sum(0, dtype=np.float64)                                   # K × M
    normal = tot[:, ven].mean(1)
    vino = tot >= r.CATEGORIA_VINO * np.maximum(normal[:, None], 1)
    antes = e.C[:, :, ven].mean(2, dtype=np.float64)
    meses = (e.C[:, :, ven] > 0).sum(2)

    def media(cuales):
        w = (vino[:, cuales] & e.hay[cuales]).astype(np.float64)          # K × m
        n = w.sum(1)
        x = np.einsum("nkm,km->nk", e.C[:, :, cuales].astype(np.float64), w)
        return x / np.maximum(n, 1), n > 0
    ahora, se_sabe = media(ult)
    mismos = ult - 12
    mismos = mismos[mismos >= 0]
    anio, hay_anio = media(mismos) if len(mismos) else (np.zeros_like(ahora), np.zeros(len(normal), bool))
    es = ((meses >= r.HABITUAL * len(ven)) & (antes >= r.PESO_CATEGORIA * promedio[:, None]) & (antes > 0)
          & (ahora <= r.CAIDA * antes) & se_sabe[None, :])
    es &= np.where(hay_anio[None, :], ahora <= r.CAIDA * anio, True)
    return {"antes": antes, "ahora": ahora, "anio": anio, "hay_anio": hay_anio, "se_sabe": se_sabe, "meses": meses,
            "de": len(ven), "es": es}


def del_mes(e: Entrada, t: int, p: tuple) -> dict:
    """Todo lo de los clientes en el mes cerrado t."""
    lleva, antes, vista = p
    V, D = e.V, e.D
    ven = np.arange(t - r.MESES_ANTES, t)
    ya = vista[:, t]
    # Desde su primera compra: a uno que empezó hace 5 meses no se le cuentan 7 en cero.
    primera = np.where((V[:, :t + 1] > 0).any(1), (V[:, :t + 1] > 0).argmax(1), t + 1)
    n_meses = np.clip(t - np.maximum(primera, t - r.MESES_ANTES), 0, r.MESES_ANTES)
    promedio = V[:, ven].sum(1) / np.maximum(n_meses, 1)
    ahora, anio = V[:, t].astype(np.float64), V[:, t - 12].astype(np.float64)
    ult3 = V[:, t - r.MESES_CORTOS + 1:t + 1].mean(1)
    con_historia = ya & (n_meses >= r.MESES_DE_NUEVO) & (promedio > 0)

    # Las compras del mes de hoy (si ya hay) sirven para salir de la alerta.
    hoy = np.zeros(len(V))
    if t == e.cerrados - 1 and V.shape[1] > e.cerrados and e.hay[e.cerrados]:
        hoy = V[:, e.cerrados].astype(np.float64)

    g, mx = lleva[:, t], antes[:, t]
    a_pausa = con_historia & (g >= 1) & (g > mx) & (hoy <= 0)
    a_mes = (con_historia & (anio >= promedio) & (anio > 0) & (ahora < r.CAIDA * anio) & (ahora < r.CAIDA * promedio)
             & (hoy < r.CAIDA * promedio))
    vd = ven[:r.MESES_ANTES - r.MESES_CORTOS + 1]                         # el año, sin los 2 últimos meses de los 3 cortos
    con = V[:, vd] > 0
    d_antes = np.where(con, D[:, vd], 0).sum(1) / np.maximum(con.sum(1), 1)
    d_ahora = D[:, t - r.MESES_CORTOS + 1:t + 1].mean(1)
    a_dias = con_historia & (ahora > 0) & (d_ahora <= r.CAIDA * d_antes) & (d_antes - d_ahora >= r.MENOS_DIAS)

    c = _categorias(e, t, promedio)
    es = c["es"] & (con_historia & ~a_pausa & (V[:, t - r.MESES_CORTOS + 1:t + 1].sum(1) > 0))[:, None]
    falta = np.where(es, c["antes"] - c["ahora"], 0.0)
    a_cat = es.any(1)
    peor = falta.argmax(1)
    filas = np.arange(len(V))

    plata = np.zeros(len(V))
    plata = np.maximum(plata, np.where(a_pausa, promedio, 0))
    plata = np.maximum(plata, np.where(a_mes, promedio - ahora, 0))
    plata = np.maximum(plata, np.where(a_dias, promedio - ult3, 0))
    plata = np.maximum(plata, falta.sum(1))
    tipos = (a_pausa * BIT["pausa"] + a_mes * BIT["mes"] + a_dias * BIT["dias"] + a_cat * BIT["categoria"]).astype(np.uint8)

    razon = ult3 / np.maximum(promedio, 1)
    estado = np.select(
        [tipos > 0, ~ya, ya & (V[:, max(0, t - r.MESES_ANTES + 1):t + 1].sum(1) <= 0), ~con_historia, (g >= 1) & (hoy <= 0),
         razon > r.SUBE, razon < r.BAJA],
        [r.ESTADO["alerta"], r.ESTADO["sin_compras"], r.ESTADO["sin_compras"], r.ESTADO["nuevo"], r.ESTADO["su_pausa"],
         r.ESTADO["crece"], r.ESTADO["baja"]], r.ESTADO["estable"]).astype(np.uint8)
    # En pesos enteros, como se guardan: así los totales de acá y los que suma la API de cada cliente son los mismos.
    plata, promedio, hoy = np.round(plata), np.round(promedio), np.round(hoy)
    return {"t": t, "tipos": tipos, "estado": estado, "plata": plata, "promedio": promedio, "ahora": ahora, "anio": anio,
            "pausa": g, "pausa_antes": mx, "dias_ahora": d_ahora, "dias_antes": d_antes, "cat": np.where(a_cat, peor, -1),
            "cat_antes": np.where(a_cat, c["antes"][filas, peor], 0), "cat_ahora": np.where(a_cat, c["ahora"][filas, peor], 0),
            "con_historia": con_historia, "categorias": c, "es": es, "falta": falta, "ult3": ult3, "hoy": hoy,
            "existe": ya}


def _i4(x) -> bytes:
    return np.clip(np.round(x), -2_147_483_647, 2_147_483_647).astype("<i4").tobytes()


def blob_del_mes(e: Entrada, x: dict, desde: np.ndarray) -> bytes:
    si = x["tipos"] > 0

    def solo(v, bit=None):
        return np.where(si if bit is None else (x["tipos"] & bit) > 0, v, 0)
    datos = {
        "ids": e.ids.astype("<i8").tobytes(), "estado": x["estado"].tobytes(), "tipos": x["tipos"].tobytes(),
        "plata": _i4(x["plata"]), "desde": _i4(np.where(si, e.base + desde, 0)),
        "pausa": np.minimum(x["pausa"], 255).astype(np.uint8).tobytes(),
        "pausa_antes": np.minimum(x["pausa_antes"], 255).astype(np.uint8).tobytes(),
        "promedio": _i4(x["promedio"]), "ahora": _i4(x["ahora"]), "anio_antes": _i4(solo(x["anio"], BIT["mes"])),
        "dias_ahora": np.round(10 * x["dias_ahora"]).astype("<i2").tobytes(),
        "dias_antes": np.round(10 * x["dias_antes"]).astype("<i2").tobytes(),
        "cat": x["cat"].astype("<i2").tobytes(), "cat_antes": _i4(x["cat_antes"]), "cat_ahora": _i4(x["cat_ahora"]),
        "hoy": _i4(x["hoy"]),       # lo que lleva comprado en el mes abierto (0 si no hay)
    }
    return pf.empaquetar({"tipo": "alertas", "v": r.VERSION, "mes": _mes(e, x["t"]), "clientes": len(e.ids),
                          "categorias": e.categorias}, [(k, t, datos[k]) for k, t in COLUMNAS])


def blob_de_categorias(e: Entrada, x: dict, historia: list[tuple[str, np.ndarray]]) -> bytes:
    """De cada cliente, sus categorías en el último mes (para la ficha): lo que compraba por mes, lo de ahora y lo de los
    mismos meses del año anterior, en cuántos meses la compró, si es una de las que están en alerta, y las subcategorías
    que dejó. Y las alertas que tuvo en cada mes (`historia`: mes → tipos de todos los clientes), todo junto para que la
    ficha no baje un archivo por mes."""
    c = x["categorias"]
    tiene = (c["antes"] >= 1) | (c["ahora"] >= 1)
    tiene &= c["se_sabe"][None, :]
    cli, k = np.nonzero(tiene)
    corte = np.concatenate([[0], np.cumsum(tiene.sum(1))]).astype("<i4")
    s_cli, s_id, s_meses, s_venta, s_ult = subcategorias_que_dejo(e, x["t"])
    s_corte = np.searchsorted(s_cli, np.arange(len(e.ids) + 1)).astype("<i4")
    return pf.empaquetar(
        {"tipo": "alertas_categorias", "v": r.VERSION, "mes": _mes(e, x["t"]), "clientes": len(e.ids),
         "categorias": e.categorias, "hay_anio": [bool(b) for b in c["hay_anio"]], "meses_de_antes": int(c["de"]),
         "no_vinieron": [n for n, s in zip(e.categorias, c["se_sabe"]) if not s],
         "subcategorias": [list(s) for s in (e.subcategorias or [])], "historia": [m for m, _ in historia]},
        [("ids", "q", e.ids.astype("<i8").tobytes()), ("corte", "i", corte.tobytes()),
         ("cat", "B", k.astype(np.uint8).tobytes()), ("antes", "i", _i4(c["antes"][cli, k])),
         ("ahora", "i", _i4(c["ahora"][cli, k])), ("anio", "i", _i4(c["anio"][cli, k])),
         ("meses", "B", c["meses"][cli, k].astype(np.uint8).tobytes()),
         ("es", "B", x["es"][cli, k].astype(np.uint8).tobytes()),
         *[(f"h{i}", "B", t.astype(np.uint8).tobytes()) for i, (_, t) in enumerate(historia)],
         ("s_corte", "i", s_corte.tobytes()), ("s_id", "i", s_id.astype("<i4").tobytes()),
         ("s_meses", "B", s_meses.astype(np.uint8).tobytes()), ("s_venta", "i", _i4(s_venta)),
         ("s_ultimo", "i", (e.base + s_ult).astype("<i4").tobytes())])


def subcategorias_que_dejo(e: Entrada, t: int):
    """(cliente, subcategoría, meses que la compró en el año de antes, venta por mes, último mes) de lo que compraba
    seguido y en los últimos 3 meses no, ordenado por cliente y por plata. Un mes en que nadie compró esa subcategoría no
    cuenta (el archivo no la trajo)."""
    vacio = tuple(np.zeros(0, np.int64) for _ in range(5))
    if e.sub_cli is None or not len(e.sub_cli):
        return vacio
    ult = np.arange(t - r.MESES_CORTOS + 1, t + 1)
    ven = np.arange(max(0, t - r.MESES_CORTOS - r.MESES_ANTES + 1), t - r.MESES_CORTOS + 1)
    S = len(e.subcategorias or [])
    uno = np.uint64(1)

    def compro(m):
        return ((e.sub_bits >> np.uint64(m)) & uno).astype(bool)
    veces, ultimo = np.zeros(len(e.sub_cli), np.int32), np.zeros(len(e.sub_cli), np.int32)
    normal = np.zeros(S)
    for m in ven:
        b = compro(m)
        veces += b
        ultimo[b] = m
        normal += np.bincount(e.sub_id[b], minlength=S)
    normal /= max(len(ven), 1)
    compro_ahora, se_sabe = np.zeros(len(e.sub_cli), bool), np.zeros(S, np.int32)
    for m in ult:
        b = compro(m)
        vino = np.bincount(e.sub_id[b], minlength=S) >= r.CATEGORIA_VINO * np.maximum(normal, 1)
        se_sabe += vino
        compro_ahora |= b
    es = (~compro_ahora) & (veces >= r.SUBCATEGORIA_HABITUAL * len(ven)) & (se_sabe[e.sub_id] >= 2)
    i = np.flatnonzero(es)
    i = i[np.lexsort((-e.sub_venta[i], e.sub_cli[i]))]
    cli = e.sub_cli[i]
    # Las primeras de cada cliente.
    puesto = np.arange(len(i)) - np.searchsorted(cli, cli)
    i = i[puesto < r.SUBCATEGORIAS_POR_CLIENTE]
    return e.sub_cli[i], e.sub_id[i], veces[i], e.sub_venta[i], ultimo[i]


def _suma(m: np.ndarray, plata: np.ndarray) -> dict:
    return {"clientes": int(m.sum()), "plata": int(round(float(plata[m].sum())))}


def _macro(e: Entrada, x: dict, antes: dict | None) -> dict:
    """Los totales de un mes: salen de sumar las fichas."""
    en, plata = x["tipos"] > 0, x["plata"]
    salida = {"mes": _mes(e, x["t"]), "clientes": int((x["existe"] & (x["estado"] != r.ESTADO["sin_compras"])).sum()), "alerta": _suma(en, plata),
              "tipos": {t: _suma((x["tipos"] & b) > 0, plata) for t, b in BIT.items()},
              "principal": {t: _suma(np.isin(x["tipos"], [v for v in range(1, 16) if r.tipos_de(v)[0] == t]), plata)
                            for t in r.TIPOS},
              "estados": {n: int((x["estado"] == i)[x["existe"]].sum()) for i, n in enumerate(r.ESTADOS)}}
    if antes is not None:
        era = antes["tipos"] > 0
        sale = era & ~en
        volvio = sale & (np.maximum(x["ahora"], x["hoy"]) >= r.BAJA * np.round(antes["promedio"]))
        salida["movimiento"] = {"entraron": _suma(en & ~era, plata), "siguen": _suma(en & era, plata),
                                "salieron": _suma(sale, antes["plata"]), "recuperados": _suma(volvio, antes["plata"])}
    return salida


def prueba(e: Entrada, xs: list[dict]) -> dict | None:
    """La prueba hacia atrás: cuántos de cada alerta (y de todos) compraron menos de la mitad de lo suyo en los 3 meses
    siguientes. Solo los meses que ya tienen esos 3."""
    con = [x for x in xs if x["t"] + 3 < e.cerrados and e.hay[x["t"]:x["t"] + 4].all()]
    if not con:
        return None
    grupos = {"todos": lambda x: x["con_historia"], "alerta": lambda x: x["tipos"] > 0,
              "su_pausa": lambda x: x["estado"] == r.ESTADO["su_pausa"],
              **{t: (lambda x, b=b: (x["tipos"] & b) > 0) for t, b in BIT.items()}}
    salida = {}
    for nombre, cuales in grupos.items():
        n = cayeron = 0
        for x in con:
            m = cuales(x)
            fut = e.V[:, x["t"] + 1:x["t"] + 4].sum(1)
            n += int(m.sum())
            cayeron += int((m & (fut < r.CAIDA * 3 * x["promedio"])).sum())
        salida[nombre] = {"casos": n, "siguieron_menos": cayeron, "pct": round(100 * cayeron / n) if n else None}
    return {"desde": _mes(e, con[0]["t"]), "hasta": _mes(e, con[-1]["t"]), "meses": len(con), "grupos": salida}


def parecidos(e: Entrada, x: dict) -> dict:
    """Cómo compra el que gasta parecido: por quinto de gasto de 12 meses, la mediana de días por mes, de gasto por mes y
    de categorías por mes. Y desde qué gasto empieza cada quinto (la ficha ubica al cliente)."""
    t = x["t"]
    v12 = e.V[:, t - 11:t + 1].sum(1).astype(np.float64)
    act = v12 > 0
    if act.sum() < 50:
        return {}
    cortes = np.percentile(v12[act], [20, 40, 60, 80])
    q = np.searchsorted(cortes, v12, side="right")
    dias = e.D[:, t - 11:t + 1].mean(1)
    cats = (e.C[:, :, t - 11:t + 1] > 0).sum(1).mean(1)
    return {"cortes": [int(c) for c in cortes],
            "quintos": [{"clientes": int(m.sum()), "dias": round(float(np.median(dias[m])), 1),
                         "gasto": int(np.median(v12[m]) / 12), "categorias": round(float(np.median(cats[m])), 1)}
                        for m in (act & (q == i) for i in range(5))]}


def calcular(e: Entrada) -> tuple[dict, list[tuple[str, bytes, int]]]:
    """(los totales, sin ids; [(clave, blob, clientes)])."""
    pueden = meses_que_se_pueden(e)
    if not pueden:
        cargados = [_mes(e, m) for m in range(e.cerrados) if e.hay[m]]
        return {"version": r.VERSION, "aca_va": (
            "Acá va: para comparar a cada cliente con lo suyo hacen falta 13 meses cerrados seguidos (el que se mira y los 12 "
            f"de antes) y hay {len(cargados)} cargados."), "meses_cargados": cargados}, []
    p = pausas(e)
    xs, blobs, meses = [], [], []
    desde = np.zeros(len(e.ids), np.int64)
    previo = None
    for t in pueden:
        x = del_mes(e, t, p)
        xs.append(x)
        en = x["tipos"] > 0
        seguido = previo is not None and previo["t"] == x["t"] - 1
        # Desde cuándo está en alerta sin cortes; en una pausa, desde el primer mes sin compras.
        desde = np.where(en & seguido & (previo["tipos"] > 0 if previo is not None else False), desde, x["t"])
        desde = np.where((x["tipos"] & BIT["pausa"]) > 0, np.minimum(desde, x["t"] - x["pausa"] + 1), desde)
        meses.append(_macro(e, x, previo if seguido else None))
        blobs.append((f"alertas:{_mes(e, x['t'])}", blob_del_mes(e, x, desde), len(e.ids)))
        if t != pueden[-1]:
            # Lo de cada categoría pesa (clientes × categorías): se queda solo lo del último mes.
            for k in ("categorias", "es", "falta"):
                x.pop(k)
        previo = x
    u = xs[-1]
    blobs.append(("alertas:categorias", blob_de_categorias(e, u, [(_mes(e, x["t"]), x["tipos"]) for x in xs]), len(e.ids)))
    por_cat = [{"nombre": n, **_suma(u["es"][:, k], u["falta"][:, k])} for k, n in enumerate(e.categorias)]
    por_cat = sorted((c for c in por_cat if c["clientes"]), key=lambda c: (-c["plata"], c["nombre"]))
    por_suc = []
    if e.sucursal is not None and e.sucursales:
        en = u["tipos"] > 0
        for s, n in enumerate(e.sucursales):
            de = e.sucursal == s
            if (de & en).any():
                por_suc.append({"nombre": n, **_suma(de & en, u["plata"]), "de": int((de & u["existe"]).sum())})
        por_suc.sort(key=lambda c: (-c["plata"], c["nombre"]))
    abierto = e.V.shape[1] > e.cerrados and bool(e.hay[e.cerrados])
    return {
        "version": r.VERSION, "mes": _mes(e, u["t"]), "mes_abierto": _mes(e, e.cerrados) if abierto else None,
        "primer_mes": _mes(e, int(np.flatnonzero(e.hay)[0])), "meses": meses, "categorias": por_cat, "sucursales": por_suc,
        "no_vinieron": [n for n, s in zip(e.categorias, u["categorias"]["se_sabe"]) if not s],
        "prueba": prueba(e, xs), "parecidos": parecidos(e, u),
    }, blobs
