"""Lo que la API sirve de la etapa 2 de Clientes VIP: lo que dejó guardado el trabajo (vip_resumen). Solo la
biblioteca estándar (gzip, json, array): la API no importa numpy y no calcula.

- El informe del mes se sirve tal cual se guardó (ya en gzip).
- Bajar a artículo (`articulos`) y «Dónde compraron» por producto (`donde`) se arman a pedido con los cortes de
  cada mes: de cada corte se leen solo las ranuras (subcategorías) pedidas. Milisegundos.
- La explicación de un grupo del filtro general (etapa 3, `explicacion_filtrada`) suma las celdas del cubo del mes
  que cumplen el filtro: las mismas cuentas de calculo.py, en Python puro. Milisegundos, sin leer el detalle.

El corte de un mes (int32, little-endian, en gzip): [FORMATO=1, ranuras, n, banderas], [comienzos: ranuras+1] y
después n de cada uno: [diferencia del código], [venta], [compras], [unidades × 100] y, si el bit 0 de las
banderas lo dice, [clientes] (−1 = sin dato). La ranura de cada artículo es su subcategoría de ESE mes (la del
diccionario; la última es «sin catálogo»). Dentro de cada ranura los códigos van ordenados y se guarda la
diferencia con el anterior (el primero de cada ranura va entero).
"""
from __future__ import annotations

import calendar
import gzip
import json
import sys
from array import array
from datetime import date
from itertools import accumulate

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.clientes_vip_reglas import lmdi, nombre_mes, sumar_meses
from app.services.vip_resumenes import perfil as pf
from app.services.vip_resumenes import reglas

TOP = reglas.TOP_ARTICULOS


class NoEsta(Exception):
    """La clave pedida (categoría o subcategoría) no existe: 404."""


def _mes(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _dias(d: date) -> int:
    return calendar.monthrange(d.year, d.month)[1]


def leer_corte(blob: bytes, ranuras: list[int] | None = None) -> dict[int, tuple[int, int, float, int]]:
    """código de artículo → (venta, compras, unidades, ranura) de un mes, de las `ranuras` pedidas (todas si
    None)."""
    a = array("i")
    a.frombytes(gzip.decompress(blob))
    if sys.byteorder != "little":  # pragma: no cover
        a.byteswap()
    formato, n_ranuras, n, banderas = a[0], a[1], a[2], a[3]
    if formato != 1:
        raise ValueError(f"formato de corte desconocido: {formato}")
    comienzos = a[4:4 + n_ranuras + 1]
    base = 4 + n_ranuras + 1
    salida = {}
    for s in (range(n_ranuras) if ranuras is None else ranuras):
        if s < 0 or s >= n_ranuras:
            continue
        i0, i1 = comienzos[s], comienzos[s + 1]
        if i0 == i1:
            continue
        cods = accumulate(a[base + i0:base + i1])
        ven = a[base + n + i0:base + n + i1]
        com = a[base + 2 * n + i0:base + 2 * n + i1]
        uni = a[base + 3 * n + i0:base + 3 * n + i1]
        for c, v, t, u in zip(cods, ven, com, uni):
            salida[c] = (v, t, u / 100, s)
    del banderas
    return salida


async def informe_guardado(db: AsyncSession, mes: date):
    """(datos gzip, huella, versión) del informe del mes, o None."""
    fila = (await db.execute(text("SELECT datos, huella, version FROM vip_resumen WHERE clave = :c"),
                             {"c": f"informe:{_mes(mes)}"})).first()
    return None if fila is None else (bytes(fila[0]), fila[1], int(fila[2]))


async def _traer(db: AsyncSession, claves: list[str]) -> dict[str, bytes]:
    """Varias filas en UNA consulta: así se ve todo de la misma corrida."""
    filas = (await db.execute(text("SELECT clave, datos FROM vip_resumen WHERE clave = ANY(:c)"), {"c": claves})).all()
    return {c: bytes(d) for c, d in filas}


def _json(blob: bytes | None):
    return None if blob is None else json.loads(gzip.decompress(blob))


def _claves(dic: dict, categoria: str, subcategoria: str | None) -> tuple[int, dict, list[int], dict | None]:
    cats = {c[0]: i for i, c in enumerate(dic["categorias"])}
    if categoria not in cats:
        raise NoEsta("Esa categoría no está en los datos")
    k = cats[categoria]
    subs = [i for i, s in enumerate(dic["subcategorias"]) if s[0] == k]
    sub = None
    if subcategoria is not None:
        elegida = [i for i in subs if dic["subcategorias"][i][1] == subcategoria]
        if not elegida:
            raise NoEsta("Esa subcategoría no está en los datos")
        subs = elegida
        s = dic["subcategorias"][elegida[0]]
        sub = {"clave": s[1], "nombre": s[2]}
    cat = {"clave": categoria, "nombre": dic["categorias"][k][1]}
    return k, cat, subs, sub


async def articulos(db: AsyncSession, mes: date, contra: str, categoria: str, subcategoria: str | None,
                    cuantos: int = TOP) -> dict:
    """Los artículos de una subcategoría (o de toda una categoría) que más sumaron y más restaron contra el mes
    anterior o el mismo mes del año anterior, y el resto junto. La suma da exacto el aporte de la subcategoría
    del informe (la «estimada»: la venta de producto_mes, de todos los VIP del archivo)."""
    comp = sumar_meses(mes, -1 if contra == "mes_anterior" else -12)
    datos = await _traer(db, ["diccionario", f"articulos:{_mes(mes)}", f"articulos:{_mes(comp)}",
                              f"catalogo:{categoria}"])
    dic = _json(datos.get("diccionario"))
    if dic is None:
        return {"disponible": False, "motivo": "Los productos todavía se están armando."}
    k, cat, subs, sub = _claves(dic, categoria, subcategoria)
    t, c = datos.get(f"articulos:{_mes(mes)}"), datos.get(f"articulos:{_mes(comp)}")
    if not t or not c:
        falta = mes if not t else comp
        return {"disponible": False, "motivo": f"No hay artículos de {nombre_mes(falta)}: ese mes se cargó sin código "
                                               f"de artículo o es de hace más de {reglas.RETENCION_CORTES} meses."}
    catalogo = {f[0]: f for f in (_json(datos.get(f"catalogo:{categoria}")) or [])}
    # Los cortes enteros (unos milisegundos): para saber si un artículo estaba en otra subcategoría el otro mes.
    todo_t, todo_c = leer_corte(t), leer_corte(c)
    pedidas = set(subs)
    vt = {cod: x for cod, x in todo_t.items() if x[3] in pedidas}
    vc = {cod: x for cod, x in todo_c.items() if x[3] in pedidas}
    f = _dias(mes) / _dias(comp)
    meses = dic.get("meses", {})
    vt_total = (meses.get(_mes(comp)) or {}).get("venta_total")
    base = round(f * vt_total) if vt_total else None
    nombre_sub = {i: dic["subcategorias"][i][2] for i in subs}
    filas = []
    for cod in set(vt) | set(vc):
        a, b = vt.get(cod, (0, 0, 0.0, None)), vc.get(cod, (0, 0, 0.0, None))
        b_aj = round(f * b[0])
        aporte = a[0] - b_aj
        x = catalogo.get(cod) or [cod, "", "", "", "Sin dato"]
        s_t = todo_t[cod][3] if cod in todo_t else None
        s_c = todo_c[cod][3] if cod in todo_c else None
        filas.append([x[1], x[2], x[3], x[4], nombre_sub.get(a[3] if a[3] is not None else b[3], ""), a[0], b[0],
                      b_aj, aporte, round(100 * aporte / base, 3) if base else None, a[1], b[1],
                      bool(s_t is not None and s_c is not None and s_t != s_c)])
    filas.sort(key=lambda r: (r[8], r[0]))
    restan = [r for r in filas[:cuantos] if r[8] < 0]
    suman = [r for r in sorted(filas, key=lambda r: (-r[8], r[0]))[:cuantos] if r[8] > 0]
    usados = {r[0] for r in suman + restan}
    resto = [r for r in filas if r[0] not in usados]

    def total(rs):
        return {"articulos": len(rs), "venta": sum(r[5] for r in rs), "venta_comp_por_dia": sum(r[7] for r in rs),
                "aporte": sum(r[8] for r in rs)}
    return {"disponible": True, "mes": _mes(mes), "comparacion": _mes(comp), "factor_dias": round(f, 4),
            "fuente": "Todos los VIP del archivo (por artículo no hay cliente).",
            "categoria": cat, "subcategoria": sub, "base_puntos": base,
            "columnas": ["sku", "producto", "marca", "marca_propia", "subcategoria", "venta", "venta_comp",
                         "venta_comp_por_dia", "aporte", "puntos", "compras", "compras_comp", "reclasificado"],
            "suman": suman, "restan": restan, "resto": total(resto), "total": total(filas)}


async def donde(db: AsyncSession, mes: date, categoria: str, subcategoria: str) -> dict:
    """«Dónde compraron» por producto: los artículos de una subcategoría con la venta del mes, su parte en la
    subcategoría, las compras y las unidades del mes, la venta de los 3 meses hasta este y la de los 3 de antes
    (solo con las ventanas enteras) y la variación por día."""
    meses = [sumar_meses(mes, -j) for j in range(6)]
    datos = await _traer(db, ["diccionario", f"catalogo:{categoria}"] + [f"articulos:{_mes(m)}" for m in meses])
    dic = _json(datos.get("diccionario"))
    if dic is None:
        return {"disponible": False, "motivo": "Los productos todavía se están armando."}
    _k, cat, subs, sub = _claves(dic, categoria, subcategoria)
    t = datos.get(f"articulos:{_mes(mes)}")
    if not t:
        return {"disponible": False, "motivo": f"No hay artículos de {nombre_mes(mes)}."}
    cortes = {m: leer_corte(datos[f"articulos:{_mes(m)}"], subs) if f"articulos:{_mes(m)}" in datos else None
              for m in meses}
    hay3 = all(cortes[m] is not None for m in meses[:3])
    hay3a = all(cortes[m] is not None for m in meses[3:])
    dias3 = sum(_dias(m) for m in meses[:3])
    dias3a = sum(_dias(m) for m in meses[3:])
    catalogo = {f[0]: f for f in (_json(datos.get(f"catalogo:{categoria}")) or [])}
    cods = set(cortes[mes])
    if hay3:
        cods |= {c for m in meses[:3] for c in cortes[m]}
    venta_sub = sum(x[0] for x in cortes[mes].values())
    filas = []
    for cod in cods:
        v, tk, u, _s = cortes[mes].get(cod, (0, 0, 0.0, None))
        v3 = sum(cortes[m].get(cod, (0,))[0] for m in meses[:3]) if hay3 else None
        v3a = sum(cortes[m].get(cod, (0,))[0] for m in meses[3:]) if hay3a else None
        # Solo con base positiva (como la subcategoría en el informe y la etapa 1, `variacion_por_dia`): con las
        # devoluciones, los 3 meses de antes pueden dar 0 o menos, y ahí un porcentaje no dice nada.
        contra = round(100 * ((v3 / dias3) / (v3a / dias3a) - 1), 1) if v3 is not None and v3a is not None and v3a > 0 \
            else None
        x = catalogo.get(cod) or [cod, "", "", "", "Sin dato"]
        filas.append([x[1], x[2], x[3], x[4], v, round(100 * v / venta_sub, 1) if venta_sub > 0 else None, tk,
                      round(u, 2), v3, v3a, contra])
    filas.sort(key=lambda r: (-r[4], -(r[8] or 0), r[0]))
    resto = filas[reglas.TOP_DONDE:]
    motivo = None
    if not (hay3 and hay3a):
        motivo = "Sin los 3 meses enteros con código de artículo, la ventana no se suma (no se muestra una ventana a medias)."
    return {"disponible": True, "mes": _mes(mes), "categoria": cat, "subcategoria": sub,
            "ventanas": {"3m": hay3, "3m_antes": hay3a}, "motivo_ventanas": motivo,
            "columnas": ["sku", "producto", "marca", "marca_propia", "venta_mes", "parte", "compras_mes", "unidades_mes",
                         "venta_3m", "venta_3m_antes", "contra_3m_antes"],
            "filas": filas[:reglas.TOP_DONDE],
            "resto": {"articulos": len(resto), "venta_mes": sum(r[4] for r in resto)}}


# ---------------------------------------------------------------------------
# La etapa 3: la explicación de un grupo, con el cubo del mes (ver perfil.py)
# ---------------------------------------------------------------------------
# Lo que no se puede filtrar lo dice en su lugar (disponible: false y el motivo); nunca se muestra sin filtrar como
# si estuviera filtrado. Las cuentas son las mismas de calculo.py (comparacion, tipos_del_mes y
# dejadas_descubiertas), en Python puro, sobre las celdas del cubo que cumplen el filtro.

NO_SE_PUEDE = {
    "subcategorias": "No se puede filtrar: la venta por subcategoría de cada cliente viene solo en los archivos de un "
                     "mes, y por artículo no hay cliente.",
    "articulos": "No se puede filtrar: la venta por artículo (producto × mes) viene sin cliente.",
    "nuevos": "No se puede filtrar: la venta por artículo (producto × mes) viene sin cliente.",
    "dejados": "No se puede filtrar: la venta por artículo (producto × mes) viene sin cliente.",
    "alerta": "No se puede filtrar: la alerta temprana mira subcategorías y artículos, que vienen sin cliente.",
    "donde": "No se puede filtrar: «Dónde compraron» por producto sale de la venta por artículo, que viene sin "
             "cliente.",
    "subcategorias_dejadas": "No se puede filtrar: las subcategorías dejadas y descubiertas no están por grupo.",
    "calidad": "La calidad de los datos es del archivo entero: no cambia con el filtro.",
}
NT, NE = len(reglas.TIPOS), len(reglas.ESTADOS)


class Suma:
    """Lo de las celdas del cubo que cumplen un filtro, sumado."""

    def __init__(self, claves: list[str] | None = None):
        self.claves = claves or []
        self.clientes = 0
        self.v = [0, 0, 0]
        self.te_cli = [[0] * NE for _ in range(NT)]
        self.te_v0 = [[0] * NE for _ in range(NT)]
        self.t_v = {1: [0] * NT, 2: [0] * NT}
        self.mig = {1: [[0] * NT for _ in range(NT)], 2: [[0] * NT for _ in range(NT)]}
        self.cat: dict[int, list[int]] = {}
        self.dd: dict[str, dict[int, list[int]]] = {"dt": {}, "de": {}, "et": {}, "ee": {}}

    def celda(self, t: int, e: int, clientes: int, v0: int, v1: int, v2: int, mig1, mig2) -> None:
        self.clientes += clientes
        self.v[0] += v0
        self.v[1] += v1
        self.v[2] += v2
        self.te_cli[t][e] += clientes
        self.te_v0[t][e] += v0
        self.t_v[1][t] += v1
        self.t_v[2][t] += v2
        for tc in range(NT):
            self.mig[1][tc][t] += mig1[tc]
            self.mig[2][tc][t] += mig2[tc]

    def fila(self, k: int, valores) -> None:
        acc = self.cat.get(k)
        if acc is None:
            self.cat[k] = list(valores)
        else:
            for j, x in enumerate(valores):
                acc[j] += x

    def desglose(self, que: str, k: int, valores) -> None:
        acc = self.dd[que].setdefault(k, [0] * len(valores))
        for j, x in enumerate(valores):
            acc[j] += x


PERSONA = ("sexo", "edad")


class SinTajadaPersona(ValueError):
    """El cubo es de antes de la etapa 6 o no hay datos de persona: no tiene la tajada por sexo y edad."""


def _sumar_tajada(s: Suma, c: dict, pre: str, col: str, cumple) -> Suma:
    """Las celdas, las filas y los desgloses de una tajada (la de sucursal, «s», o la de persona, «p») cuyo valor
    cumple `cumple`."""
    for i, x in enumerate(c[pre + "_" + col]):
        if cumple(x):
            s.celda(c[pre + "_tipo"][i], c[pre + "_estado"][i], c[pre + "_clientes"][i], c[pre + "_v0"][i],
                    c[pre + "_v1"][i], c[pre + "_v2"][i], c[pre + "_mig1"][i * NT:(i + 1) * NT],
                    c[pre + "_mig2"][i * NT:(i + 1) * NT])
    F = [c[pre + "f_" + k] for k in pf.FILA]
    for r, x in enumerate(c[pre + "f_" + col]):
        if cumple(x):
            s.fila(c[pre + "f_cat"][r], [v[r] for v in F])
    for r, x in enumerate(c[pre + "d_" + col]):
        if cumple(x):
            k = c[pre + "d_cat"][r]
            for que, n in (("dt", NT), ("de", NE), ("et", NT), ("ee", NE)):
                s.desglose(que, k, c[pre + "d_" + que][r * n:(r + 1) * n])
    return s


def sumar_cubo(meta: dict, c: dict, cod: dict) -> Suma:
    """Las celdas del cubo que cumplen el filtro (`cod`: los códigos de clientes_vip_filtro.codigos), sumadas. Con
    la sucursal sola, la tabla por sucursal; con la sucursal y otro corte, no se puede (ValueError). Etapa 6: con el
    sexo o la edad solos (o los dos), la tajada por persona; con otro corte a la vez, no se puede (ValueError); con un
    cubo de antes o sin datos de persona, SinTajadaPersona."""
    s = Suma(meta.get("categorias"))
    FI = [c["f_" + k] for k in pf.FILA]
    if "sucursal" in cod:
        if len(cod) > 1:
            raise ValueError("sucursal y otro corte")
        suc = cod["sucursal"]
        return _sumar_tajada(s, c, "s", "suc", lambda x: x == suc)
    if any(d in cod for d in PERSONA):
        if any(d not in PERSONA for d in cod):
            raise ValueError("persona y otro corte")
        if "p_per" not in c:
            raise SinTajadaPersona("el cubo no tiene la tajada por persona")
        sexo, edad = cod.get("sexo"), cod.get("edad")
        n_tramos = (meta.get("persona") or {}).get("tramos") or pf.N_TRAMOS
        return _sumar_tajada(s, c, "p", "per", lambda x: (sexo is None or x // n_tramos == sexo)
                             and (edad is None or x % n_tramos == edad))
    dims = [(c["c_" + d], v) for d, v in cod.items()]
    ini = c["c_ini"]
    for i in range(len(c["c_clientes"])):
        if any(col[i] != v for col, v in dims):
            continue
        t, e = c["c_tipo"][i], c["c_estado"][i]
        s.celda(t, e, c["c_clientes"][i], c["c_v0"][i], c["c_v1"][i], c["c_v2"][i],
                c["c_mig1"][i * NT:(i + 1) * NT], c["c_mig2"][i * NT:(i + 1) * NT])
        for r in range(ini[i], ini[i + 1]):
            k = c["f_cat"][r]
            s.fila(k, [col[r] for col in FI])
            dn, en = c["f_dn"][r], c["f_en"][r]
            if dn:
                s.desglose("dt", k, [dn if x == t else 0 for x in range(NT)])
                s.desglose("de", k, [dn if x == e else 0 for x in range(NE)])
            if en:
                s.desglose("et", k, [en if x == t else 0 for x in range(NT)])
                s.desglose("ee", k, [en if x == e else 0 for x in range(NE)])
    return s


def _pct(x, base, decimales: int = 1):
    if x is None or not base:
        return None
    return round(100 * float(x) / float(base), decimales)


def _variacion_pct(ahora, antes):
    if ahora is None or antes is None or antes <= 0:
        return None
    return round(100 * (float(ahora) / float(antes) - 1), 1)


def _no(motivo: str) -> dict:
    return {"disponible": False, "motivo": motivo, "no_se_filtra": True}


def _comparacion(comp: dict, dias_mes: int, j: int, s: Suma, idx: dict[str, int], claves: list[str]) -> dict:
    """Una comparación de la explicación (contra el mes anterior, j=1, o el año anterior, j=2) para el grupo: las
    mismas cuentas que calculo.comparacion. «Vino en un solo archivo» se toma del informe sin filtro (que un grupo
    no haya comprado una categoría no quiere decir que no vino en el archivo)."""
    if not comp.get("disponible"):
        return comp
    f = dias_mes / comp["dias"]
    vt_tot, vc_tot = s.v[0], s.v[j]
    base = round(f * vc_tot)
    llegada = round(vt_tot)
    delta = llegada - base
    parte_ok = base > 0 and abs(delta) >= reglas.PARTE_MINIMA_DE_LA_VARIACION * base and delta != 0

    def puntos(x):
        return round(100 * x / base, 2) if base > 0 else None

    def parte(x):
        return round(100 * x / delta, 1) if parte_ok else None
    solo_uno = {claves[f_[0]]: f_[1] for f_ in comp["no_vino"]["filas"]}
    filas_cat, no_vino = [], []
    aporte_total = 0
    for k, x in s.cat.items():
        vt, vc, nt, nc, kt, kc = x[0], x[j], x[3], x[3 + j], x[6], x[6 + j]
        if not (vt or vc or nt or nc or kt or kc):
            continue
        clave_k = s.claves[k]
        vc_aj = round(f * vc)
        ap = round(vt) - vc_aj
        aporte_total += ap
        i = idx[clave_k]
        if clave_k in solo_uno:
            no_vino.append([i, solo_uno[clave_k], round(vt), round(vc), vc_aj, ap, puntos(ap)])
            continue
        efectos = lmdi((nt, kt, vt), (nc, f * kc, f * vc))
        ef = {y["factor"]: y["efecto"] for y in efectos["factores"]} if efectos else None
        filas_cat.append([
            i, round(vt), round(vc), vc_aj, ap, puntos(ap), parte(ap), int(nt), int(nc), int(round(kt)), round(f * kc),
            ef["clientes"] if ef else None, ef["compras_por_cliente"] if ef else None,
            ef["gasto_por_compra"] if ef else None,
            round(kt / nt, 2) if nt else None, round(f * kc / nc, 2) if nc else None,
            round(vt / kt) if kt else None, round(vc / kc) if kc else None,
        ])
    filas_cat.sort(key=lambda r: (r[4], claves[r[0]]))
    no_vino.sort(key=lambda r: (-abs(r[5]), claves[r[0]]))
    filas_tipo = []
    for t, nombre_t in enumerate(reglas.TIPOS):
        cli, v_t, v_c = sum(s.te_cli[t]), sum(s.te_v0[t]), s.t_v[j][t]
        v_c_aj = round(f * v_c)
        filas_tipo.append([nombre_t, cli, v_t, v_c_aj, v_t - v_c_aj, _variacion_pct(v_t, f * v_c), puntos(v_t - v_c_aj)])
    return {
        **{k: v for k, v in comp.items() if k not in ("total", "categorias", "no_vino", "tipos")},
        "total": {"venta": llegada, "venta_comp": round(vc_tot), "base": base, "variacion": delta,
                  "variacion_pct": _variacion_pct(vt_tot, f * vc_tot),
                  "diferencia_con_el_total": int(llegada - base - aporte_total),
                  "no_vino": int(sum(x[5] for x in no_vino)), "parte_disponible": parte_ok},
        "categorias": {**comp["categorias"], "filas": filas_cat},
        "no_vino": {**comp["no_vino"], "filas": no_vino},
        "subcategorias": _no(NO_SE_PUEDE["subcategorias"]),
        "articulos": _no(NO_SE_PUEDE["articulos"]), "nuevos": _no(NO_SE_PUEDE["nuevos"]),
        "dejados": _no(NO_SE_PUEDE["dejados"]), "posibles_cambios_de_codigo": [],
        "tipos": {**comp["tipos"], "filas": filas_tipo, "migracion": [list(x) for x in s.mig[j]]},
    }


def _dejadas(bloque: dict, que: str, s: Suma, idx: dict[str, int], nombre: dict[str, str]) -> dict:
    """Las dejadas (que="d") o descubiertas (que="e") del grupo, con la plata de calculo.dejadas_descubiertas."""
    if not bloque.get("disponible"):
        return bloque
    filas = []
    for k, x in s.cat.items():
        n = x[9] if que == "d" else x[11]
        if not n:
            continue
        suma = x[10] if que == "d" else x[12]
        plata = suma * 3 / 9 if que == "d" else suma * 3
        clave_k = s.claves[k]
        filas.append((clave_k, [idx[clave_k], int(n), round(float(plata)), s.dd[que + "t"].get(k, [0] * NT),
                                s.dd[que + "e"].get(k, [0] * NE),
                                reglas.accion_de(clave_k, nombre.get(clave_k, clave_k))]))
    filas.sort(key=lambda x: (-x[1][1], x[0]))
    return {**bloque, "filas": [x[1] for x in filas], "subcategorias": _no(NO_SE_PUEDE["subcategorias_dejadas"])}


def explicacion_filtrada(informe: dict, cubo_blob, cod: dict, filtro: dict) -> dict:
    """La explicación del mes (la etapa 2) para un grupo: con la misma forma que el informe guardado, las
    categorías, la cascada (contra el mes y el año anterior, con LMDI), el tipo y las dejadas y descubiertas
    filtradas, y lo que no se puede filtrar con disponible: false y el motivo. `filtro`: lo que se muestra arriba
    («sobre cuántos»)."""
    meta, c = cubo_blob if isinstance(cubo_blob, tuple) else pf.leer_cubo(cubo_blob)
    s = sumar_cubo(meta, c, cod)
    cats = [list(x) for x in informe.get("categorias") or []]
    idx = {x[0]: i for i, x in enumerate(cats)}
    for k in meta["categorias"]:
        if k not in idx:  # una categoría del cubo que el informe no nombra (no debería pasar): con su clave
            idx[k] = len(cats)
            cats.append([k, k, reglas.grupo_de(k)])
    claves = [x[0] for x in cats]
    nombre = {x[0]: x[1] for x in cats}
    comparaciones = {}
    for n, j in (("mes_anterior", 1), ("anio_anterior", 2)):
        comp = (informe.get("comparaciones") or {}).get(n) or {"disponible": False}
        comparaciones[n] = _comparacion(comp, informe["dias"], j, s, idx, claves)
    tipos = informe.get("tipos") or {}
    if tipos.get("disponible"):
        total_cli, VT = s.clientes, s.v[0]
        filas = [[t, sum(s.te_cli[i]), _pct(sum(s.te_cli[i]), total_cli), sum(s.te_v0[i]), _pct(sum(s.te_v0[i]), VT)]
                 for i, t in enumerate(reglas.TIPOS)]
        nt = NT - 1
        tipos = {**tipos, "filas": filas,
                 "por_estado": {"clientes": [list(s.te_cli[i]) for i in range(nt)],
                                "venta": [list(s.te_v0[i]) for i in range(nt)]}}
    no_se_puede = {k: NO_SE_PUEDE[k] for k in ("subcategorias", "articulos", "nuevos", "dejados", "alerta", "donde",
                                                "subcategorias_dejadas", "calidad")}
    return {
        **{k: v for k, v in informe.items() if k not in ("categorias", "comparaciones", "tipos", "dejadas",
                                                         "descubiertas", "alerta", "donde", "panel")},
        "panel": {**(informe.get("panel") or {}), "clientes": s.clientes},
        "categorias": cats,
        "comparaciones": comparaciones,
        "tipos": tipos,
        "dejadas": _dejadas(informe.get("dejadas") or {"disponible": False}, "d", s, idx, nombre),
        "descubiertas": _dejadas(informe.get("descubiertas") or {"disponible": False}, "e", s, idx, nombre),
        "alerta": _no(NO_SE_PUEDE["alerta"]),
        "donde": _no(NO_SE_PUEDE["donde"]),
        "filtro": filtro,
        "no_se_puede": no_se_puede,
    }


def categorias_del_grupo(cubo_blob: bytes, cod: dict) -> tuple[dict[str, list[int]], int, int]:
    """Para «Por categoría» de la etapa 1 con filtro: clave de la categoría → las 13 cuentas del cubo (venta,
    clientes y compras del mes, del anterior y del año anterior...), y la venta del grupo del mes y del año
    anterior (de vip_cliente_mes)."""
    meta, c = pf.leer_cubo(cubo_blob)
    s = sumar_cubo(meta, c, cod)
    return {meta["categorias"][k]: x for k, x in s.cat.items()}, s.v[0], s.v[2]
