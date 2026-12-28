"""Las cuentas de la etapa 2 de Clientes VIP (app/services/vip_resumenes/calculo.py) contra un oráculo.

Datos INVENTADOS y chicos (30 clientes, ene 2025 a mar 2026, con trampas: una carga vieja que sigue «lista», un
febrero incompleto que pisa otra carga, «Almacén» con tilde, el pollo que pasa a rotisería y una carga cortada).
Lo esperado sale de las líneas de ticket con pandas, nunca del código del trabajo. Sin base.
"""
from __future__ import annotations

import asyncio
import calendar
import gzip
import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

import vip_detalle_inventado as vi
from app.services.clientes_vip_reglas import clave, perfil
from app.services.vip_resumenes import calculo, lectura, reglas
from app.services.vip_resumenes import perfil as pf
from app.services.vip_resumenes import plan as pl

CALCULADO = "2026-12-21T10:00:00-03:00"


def _correr(cargas, guardadas=None, forzar=False, sin_dato_mp=(4,), sin_canal=False, con_personas=False):
    f = vi.FuenteEnMemoria(cargas, sin_dato_mp=sin_dato_mp)
    f.sin_canal = sin_canal
    f.con_personas = con_personas
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), guardadas or {}, forzar=forzar)
    r = asyncio.run(calculo.calcular(p, f, corrida=1, calculado=CALCULADO))
    salida = {"plan": p, "fuente": f, "informes": {}, "cortes": {}, "catalogo": {}, "huellas": p["huellas"],
              "cubos": {}, "perfiles": {m.strftime("%Y-%m"): pf.leer_perfil(d) for m, d, _h, _n in r["perfiles"]}}
    for c, _m, bloque, datos, _h in r["filas"]:
        if bloque == "cubo":
            salida["cubos"][c.split(":")[1]] = pf.leer_cubo(datos)
        if bloque == "informe":
            salida["informes"][c.split(":")[1]] = json.loads(gzip.decompress(datos))
        elif bloque == "articulos":
            salida["cortes"][c.split(":")[1]] = datos
        elif bloque == "catalogo":
            salida["catalogo"][c.split(":", 1)[1]] = json.loads(gzip.decompress(datos))
        elif bloque == "diccionario":
            salida["diccionario"] = json.loads(gzip.decompress(datos))
        elif bloque == "calidad":
            salida["calidad"] = json.loads(gzip.decompress(datos))
    return salida


def _lineas_que_valen(cargas) -> pd.DataFrame:
    """Cada mes, las líneas de la carga «lista» más nueva que lo trae."""
    duena = {}
    for cid in sorted(c for c in cargas if cargas[c][2] == "lista"):
        for m in cargas[cid][1]:
            duena[m] = cid
    L = pd.DataFrame([dict(ln, carga=cid) for cid in sorted(cargas) for ln in cargas[cid][3]
                      if cargas[cid][2] == "lista" and duena.get(ln["fecha"][:7]) == cid])
    L["mes"] = L["fecha"].str[:7]
    L["cat"] = L["categoria"].map(lambda c: clave((c.strip() or "Sin categoría").replace("=", "-")))
    L["sub"] = L["subcategoria"].map(lambda s: clave((s.strip() or "Sin subcategoría")[:120]) or "SIN SUBCATEGORIA")
    L["compra"] = L["ticket"] + "|" + L["fecha"]
    return L


def _catalogo_de_la_carga(cargas, cid) -> dict[str, tuple[str, str]]:
    """sku → (categoría, subcategoría) del catálogo de una carga: la primera línea de cada sku en el archivo."""
    cat = {}
    for ln in cargas[cid][3]:
        if ln["sku"] and ln["sku"] not in cat:
            cat[ln["sku"]] = (clave(ln["categoria"]), clave((ln["subcategoria"] or "Sin subcategoría")[:120]))
    return cat


@pytest.fixture(scope="module")
def corrida():
    por_mes = vi.verdad()
    cargas = vi.cargas_de_prueba(por_mes)
    r = _correr(cargas)
    r["cargas"] = cargas
    r["L"] = _lineas_que_valen(cargas)
    r["cm"] = vi.cliente_mes(cargas)
    return r


def dias(m: str) -> int:
    return calendar.monthrange(int(m[:4]), int(m[5:]))[1]


def _vt(r, m) -> int:
    return sum(v for v, _t in r["cm"][m].values())


def _cat(inf, i) -> str:
    return inf["categorias"][i][0]


def _sub(inf, i) -> tuple[str, str]:
    c, s, _n = inf["subcategorias"][i]
    return inf["categorias"][c][0], s


def _filas(bloque) -> list[dict]:
    return [dict(zip(bloque["columnas"], f)) for f in bloque["filas"]]


# ---------------------------------------------------------------------------
# Qué se lee
# ---------------------------------------------------------------------------

def test_cada_mes_sale_de_la_carga_que_manda(corrida):
    d = corrida["calidad"]["duenos"]
    assert d["cliente_mes_categoria"]["2025-06"] == 2           # la 1 (vieja) no se usa
    assert d["cliente_mes_categoria"]["2026-01"] == 3
    assert d["cliente_mes_categoria"]["2026-02"] == 4           # la 4 pisa el febrero incompleto de la 3
    assert d["cliente_mes_categoria"]["2026-03"] == 4           # la 5 («cargando») no manda
    assert corrida["informes"]["2026-02"]["fuentes"]["producto_mes"]["2026-02"] == 4
    assert corrida["plan"]["usadas"]["cliente_mes_categoria"] == [2, 3, 4]


def test_si_una_parte_desaparece_mientras_lee_son_datos_que_cambiaron():
    cargas = vi.cargas_de_prueba(vi.verdad())
    f = vi.FuenteEnMemoria(cargas)
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    f.borradas = {max(i for i, x in f.detalle.items() if x[0] == 4 and x[1] == "producto_mes")}
    with pytest.raises(calculo.CambiaronLosDatos):
        asyncio.run(calculo.calcular(p, f))


def test_si_otra_carga_cambio_las_partes_despues_del_plan_son_datos_que_cambiaron():
    """terminar_carga de otra carga borró el detalle tapado entre el plan y la lectura: no se arma un mes sin esa
    tabla, se vuelve a revisar."""
    cargas = vi.cargas_de_prueba(vi.verdad())
    f = vi.FuenteEnMemoria(cargas)
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    for i in [i for i, x in f.detalle.items() if x[0] == 3 and x[1] == "cliente_subcategoria"]:
        del f.detalle[i]
    with pytest.raises(calculo.CambiaronLosDatos):
        asyncio.run(calculo.calcular(p, f))


# ---------------------------------------------------------------------------
# La cascada y el LMDI por categoría
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("T,nombre,C", [("2026-02", "mes_anterior", "2026-01"), ("2026-02", "anio_anterior", "2025-02"),
                                        ("2025-07", "mes_anterior", "2025-06")])
def test_cascada_por_categoria_cierra_con_las_tarjetas(corrida, T, nombre, C):
    inf = corrida["informes"][T]
    comp = inf["comparaciones"][nombre]
    assert comp["disponible"] and comp["mes"] == C
    f = dias(T) / dias(C)
    assert comp["factor_dias"] == pytest.approx(f, abs=1e-4)
    L = corrida["L"]
    por = L.groupby(["mes", "cliente", "cat"]).agg(v=("venta", "sum"), tk=("compra", "nunique")).reset_index()
    por["v"] = por["v"].round()
    t, c = por[por.mes == T], por[por.mes == C]
    vt, vc = t.groupby("cat")["v"].sum(), c.groupby("cat")["v"].sum()
    filas = {_cat(inf, x["cat"]): x for x in _filas(comp["categorias"])}
    solas = {_cat(inf, x["cat"]): x for x in _filas(comp["no_vino"])}
    assert set(filas) | set(solas) == set(vt.index) | set(vc.index) and not set(filas) & set(solas)
    # Las que vinieron en un solo archivo, pesando 0,5% o más del mes en que vinieron, van aparte (como en la etapa 1).
    esperadas = {k: T for k in vc.index if vc[k] > 0 and vt.get(k, 0) <= 0 and vc[k] >= 0.005 * _vt(corrida, C)}
    esperadas |= {k: C for k in vt.index if vt[k] > 0 and vc.get(k, 0) <= 0 and vt[k] >= 0.005 * _vt(corrida, T)}
    assert {k: x["falta_en"] for k, x in solas.items()} == esperadas
    base = round(f * _vt(corrida, C))
    assert comp["total"]["base"] == base and comp["total"]["venta"] == _vt(corrida, T)
    for k, x in solas.items():
        assert x["venta"] == round(vt.get(k, 0)) and x["venta_comp_por_dia"] == round(f * vc.get(k, 0))
        assert x["aporte"] == x["venta"] - x["venta_comp_por_dia"]
    for k, x in filas.items():
        assert x["venta"] == round(vt.get(k, 0)) and x["venta_comp"] == round(vc.get(k, 0))
        assert x["venta_comp_por_dia"] == round(f * vc.get(k, 0))
        assert x["aporte"] == x["venta"] - x["venta_comp_por_dia"]
        assert x["puntos"] == round(100 * x["aporte"] / base, 2)
        assert x["clientes"] == int((t[t.cat == k].v > 0).sum()) and x["clientes_comp"] == int((c[c.cat == k].v > 0).sum())
        assert x["compras"] == int(t[t.cat == k].tk.sum())
        if x["ef_clientes"] is not None:   # LMDI: los tres efectos suman el aporte, al peso
            assert x["ef_clientes"] + x["ef_compras_por_cliente"] + x["ef_gasto_por_compra"] == x["aporte"]
    # La cascada cierra exacto: base + aportes + lo que vino en un solo archivo + diferencia = la venta del mes (la de
    # las tarjetas de la etapa 1).
    total = comp["total"]
    assert total["no_vino"] == sum(x["aporte"] for x in solas.values())
    assert base + sum(x["aporte"] for x in filas.values()) + total["no_vino"] + total["diferencia_con_el_total"] \
        == total["venta"]
    assert total["diferencia_con_el_total"] == 0        # sin cargas cortadas en estos meses, cierra al peso
    assert sum(x["puntos"] for x in [*filas.values(), *solas.values()]) == pytest.approx(total["variacion_pct"], abs=0.1)
    # De la que más restó a la que más sumó.
    aportes = [x["aporte"] for x in _filas(comp["categorias"])]
    assert aportes == sorted(aportes)


def _ln(cliente, fecha, ticket, sku, cat, sub, venta) -> dict:
    """Una línea de ticket inventada."""
    return {"cliente": cliente, "fecha": fecha, "ticket": ticket, "sku": sku, "producto": f"PRODUCTO {sku}" if sku else "",
            "categoria": cat, "subcategoria": sub, "marca": "M", "mp": "no", "venta": float(venta), "unidades": 1.0}


def test_una_categoria_que_vino_en_un_solo_archivo_va_aparte_como_en_la_etapa_1():
    """Noviembre 2025: ALMACEN 8.000 y PERFUMERIA 2.000. El archivo de noviembre 2026 la llama «PERFUMERIA Y
    LIMPIEZA» (2.100) y escribe «Almacén» en una parte (5.200 + 3.100). En «¿Cómo nos fue?» (etapa 1) PERFUMERIA no
    vino este mes y PERFUMERIA Y LIMPIEZA no vino el año anterior: no son venta perdida ni ganada. La cascada tiene
    que dar los mismos aportes: no puede decir que lo que más restó fue PERFUMERIA."""
    from app.services import clientes_vip_gestion as g1

    l25 = [_ln(1, "2025-11-03", "A1", "100", "ALMACEN", "ARROZ", 5000),
           _ln(1, "2025-11-03", "A1", "400", "PERFUMERIA", "JABONES", 2000),
           _ln(2, "2025-11-04", "B1", "100", "ALMACEN", "ARROZ", 3000)]
    l26 = [_ln(1, "2026-11-03", "A2", "100", "ALMACEN", "ARROZ", 5200),
           _ln(1, "2026-11-03", "A2", "400", "PERFUMERIA Y LIMPIEZA", "JABONES", 2100),
           _ln(2, "2026-11-04", "B2", "100", "Almacén", "ARROZ", 3100)]
    r = _correr({1: ("2025-11", ["2025-11"], "lista", l25), 2: ("2026-11", ["2026-11"], "lista", l26)}, sin_dato_mp=())
    inf = r["informes"]["2026-11"]
    comp = inf["comparaciones"]["anio_anterior"]
    filas = {_cat(inf, x["cat"]): x for x in _filas(comp["categorias"])}
    solas = {_cat(inf, x["cat"]): x for x in _filas(comp["no_vino"])}
    assert {k: (x["aporte"], x["puntos"]) for k, x in filas.items()} == {"ALMACEN": (300, 3.0)}
    assert {k: (x["falta_en"], x["aporte"]) for k, x in solas.items()} == {
        "PERFUMERIA": ("2026-11", -2000), "PERFUMERIA Y LIMPIEZA": ("2025-11", 2100)}
    total = comp["total"]
    assert total["no_vino"] == 100
    assert total["base"] + 300 + total["no_vino"] + total["diferencia_con_el_total"] == total["venta"] == 10_400
    assert any("vinieron en un solo archivo" in a and "PERFUMERIA" in a for a in inf["avisos"])

    # Lo mismo que la etapa 1 con los mismos datos, por su camino: unir_nombres, faltantes, sin_comparar y aportes.
    mes, anterior = date(2026, 11, 1), date(2025, 11, 1)
    f = r["fuente"]
    por_valor: dict = {}
    for m, dim in ((mes, f.dim["2026-11"]), (anterior, f.dim["2025-11"])):
        for valor, venta in dim.items():
            por_valor.setdefault(valor, {})[m] = g1.Dim(venta, 0, 1, 1)
    dims = g1.unir_nombres(por_valor)
    ventas = {m: {v: x[m].venta for v, x in dims.items() if m in x} for m in (mes, anterior)}
    totales = {m: sum(v for v, _t in f.cm[f"{m:%Y-%m}"].values()) for m in (mes, anterior)}
    afuera = set(g1.faltantes(ventas, mes, [anterior], totales)) | set(
        g1.sin_comparar("categoria", ventas, mes, anterior, totales[mes]))
    quedan = {v: (x[mes].venta if mes in x else 0, x[anterior].venta if anterior in x else 0, 1)
              for v, x in dims.items() if v not in afuera}
    etapa1 = {clave(x["valor"]): (x["diferencia"], x["puntos"]) for x in g1.aportes(quedan, totales[anterior])}
    assert {k: (x["aporte"], x["puntos"]) for k, x in filas.items()} == etapa1
    assert {clave(v) for v in afuera} == set(solas)


def test_la_parte_de_la_variacion_no_se_muestra_si_la_variacion_es_casi_cero(corrida):
    comp = corrida["informes"]["2026-02"]["comparaciones"]["mes_anterior"]
    assert comp["total"]["parte_disponible"]
    fila = _filas(comp["categorias"])[0]
    assert fila["parte"] == round(100 * fila["aporte"] / comp["total"]["variacion"], 1)


def test_sin_el_mes_de_comparacion_dice_por_que(corrida):
    inf = corrida["informes"]["2025-01"]
    for nombre in ("mes_anterior", "anio_anterior"):
        comp = inf["comparaciones"][nombre]
        assert comp["disponible"] is False and "No hay datos de" in comp["motivo"]
    assert corrida["informes"]["2025-07"]["comparaciones"]["anio_anterior"]["disponible"] is False


def test_una_carga_cortada_que_piso_el_mes_aparece_como_diferencia_y_aviso(corrida):
    inf = corrida["informes"]["2026-03"]
    assert inf["calidad"]["cargas_cortadas"] == [5]
    comp = inf["comparaciones"]["mes_anterior"]
    assert comp["total"]["diferencia_con_el_total"] != 0
    assert any("carga cortada" in a for a in inf["avisos"])


# ---------------------------------------------------------------------------
# Subcategorías
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("T,C", [("2026-03", "2026-02"), ("2026-02", "2026-01")])
def test_subcategorias_con_el_catalogo_de_cada_mes(corrida, T, C):
    inf = corrida["informes"][T]
    comp = inf["comparaciones"]["mes_anterior"]
    sc = comp["subcategorias"]
    assert sc["disponible"] and sc["fuente"] == "estimada"
    f = dias(T) / dias(C)
    cargas, L = corrida["cargas"], corrida["L"]
    duena = corrida["plan"]["duenos"]["producto_mes"]
    cat_T = _catalogo_de_la_carga(cargas, duena[pl.mes_abs(T)])
    cat_C = _catalogo_de_la_carga(cargas, duena[pl.mes_abs(C)])
    con_sku = L[L.sku != ""]
    v_t = con_sku[con_sku.mes == T].groupby("sku")["venta"].sum()
    v_c = con_sku[con_sku.mes == C].groupby("sku")["venta"].sum()
    esperado_t: dict = {}
    esperado_c: dict = {}
    for sku, v in v_t.items():
        esperado_t[cat_T[sku]] = esperado_t.get(cat_T[sku], 0) + v
    for sku, v in v_c.items():
        esperado_c[cat_C[sku]] = esperado_c.get(cat_C[sku], 0) + round(f * v)
    clientes = L[L.mes == T].groupby(["cat", "sub"])["cliente"].nunique()
    filas = {_sub(inf, x["sub"]): x for x in _filas(sc)}
    for k, x in filas.items():
        assert x["venta"] == round(esperado_t.get(k, 0)) and x["venta_comp_por_dia"] == esperado_c.get(k, 0)
        assert x["aporte"] == x["venta"] - x["venta_comp_por_dia"]
        assert x["clientes"] == clientes.get(k, 0)
        if x["ef_clientes"] is not None:
            assert x["ef_clientes"] + x["ef_venta_por_cliente"] == x["aporte"]
    # Las subcategorías más «Sin asignar» dan la categoría.
    por_cat = {_cat(inf, x["cat"]): x["aporte"] for x in _filas(comp["categorias"])}
    sin = {_cat(inf, x[0]): x[3] for x in sc["sin_asignar"]["filas"]}
    for k, ap in por_cat.items():
        assert sum(x["aporte"] for (c, _s), x in filas.items() if c == k) + sin.get(k, 0) == ap
    # El pollo: en la carga 4 pasó a rotisería; la subcategoría se mueve igual que la categoría.
    assert abs(sin.get("ROTISERIA", 0)) <= 2   # solo el redondeo de llevar cada artículo a los días
    if T == "2026-02":
        assert ("ROTISERIA", "POLLO ASADO") in filas and filas[("CARNICERIA", "AVES")]["venta"] == 0
        pollo = next(a for a in comp["articulos"]["restan"] + comp["articulos"]["suman"] if a[0] == "556")
        assert pollo[-1] is True   # reclasificado


def test_con_dos_cargas_de_un_mes_la_subcategoria_es_exacta():
    por_mes = vi.verdad()
    cargas = vi.cargas_de_prueba(por_mes)
    cargas = {2: cargas[2], 6: ("ene", ["2026-01"], "lista", [dict(x) for x in por_mes["2026-01"]]),
              7: ("feb", ["2026-02"], "lista", [dict(x) for x in por_mes["2026-02"]])}
    r = _correr(cargas, sin_dato_mp=())
    inf = r["informes"]["2026-02"]
    sc = inf["comparaciones"]["mes_anterior"]["subcategorias"]
    assert sc["fuente"] == "exacta"
    assert inf["comparaciones"]["anio_anterior"]["subcategorias"]["fuente"] == "estimada"
    L = _lineas_que_valen(cargas)
    f = 28 / 31
    por = L.groupby(["mes", "cat", "sub", "cliente"])["venta"].sum().reset_index()
    vt = por[por.mes == "2026-02"].groupby(["cat", "sub"])["venta"].sum()
    vc = por[por.mes == "2026-01"].groupby(["cat", "sub"])["venta"].sum()
    n = por[(por.mes == "2026-02") & (por.venta > 0)].groupby(["cat", "sub"])["cliente"].nunique()
    for x in _filas(sc):
        k = _sub(inf, x["sub"])
        assert x["venta"] == round(vt.get(k, 0)) and x["venta_comp_por_dia"] == round(f * vc.get(k, 0))
        assert x["clientes"] == n.get(k, 0)


# ---------------------------------------------------------------------------
# Artículos
# ---------------------------------------------------------------------------

def test_los_15_que_suman_y_los_15_que_restan(corrida):
    T, C = "2026-02", "2026-01"
    comp = corrida["informes"][T]["comparaciones"]["mes_anterior"]
    L = corrida["L"]
    f = dias(T) / dias(C)
    vt = L[(L.mes == T) & (L.sku != "")].groupby("sku")["venta"].sum()
    vc = L[(L.mes == C) & (L.sku != "")].groupby("sku")["venta"].sum()
    ap = {s: round(vt.get(s, 0)) - round(f * vc.get(s, 0)) for s in set(vt.index) | set(vc.index)}
    art = comp["articulos"]
    col = art["columnas"]
    suman = {x[0]: x[col.index("aporte")] for x in art["suman"]}
    restan = {x[0]: x[col.index("aporte")] for x in art["restan"]}
    assert suman == {s: a for s, a in ap.items() if a > 0}
    assert restan == {s: a for s, a in ap.items() if a < 0}
    assert "000123" in suman or "000123" in restan     # el cero de adelante queda
    assert art["cobertura_pct"] == round(100 * vt.sum() / _vt(corrida, T), 1)


def test_la_marca_propia_sin_dato_se_toma_de_la_carga_anterior(corrida):
    """La carga 4 dice «Sin dato» en todo (como la de noviembre 2026): se usa la de la carga anterior."""
    comp = corrida["informes"]["2026-03"]["comparaciones"]["mes_anterior"]
    col = comp["articulos"]["columnas"]
    filas = {x[0]: x[col.index("marca_propia")] for x in comp["articulos"]["suman"] + comp["articulos"]["restan"]}
    assert filas.get("000123", "Marca propia") == "Marca propia"
    assert filas.get("901", "Marca propia") == "Marca propia"


def test_nuevos_y_dejados():
    por_mes = vi.verdad()
    cargas = vi.cargas_de_prueba(por_mes)
    # Un artículo nuevo en marzo 2026 (no se vendió en todo el año anterior) y otro que se deja en marzo.
    for ln in por_mes["2026-03"][:3]:
        ln2 = dict(ln, sku="999", producto="YERBA NUEVA 1KG", categoria="ALMACEN", subcategoria="YERBA", venta=500.0)
        cargas[4][3].append(ln2)
    cargas[4] = (cargas[4][0], cargas[4][1], cargas[4][2], [ln for ln in cargas[4][3]
                                                            if not (ln["sku"] == "900" and ln["fecha"] >= "2026-03")])
    r = _correr(cargas)
    comp = r["informes"]["2026-03"]["comparaciones"]["mes_anterior"]
    nuevos = {x[0]: dict(zip(comp["nuevos"]["columnas"], x)) for x in comp["nuevos"]["lista"]}
    dejados = {x[0]: dict(zip(comp["dejados"]["columnas"], x)) for x in comp["dejados"]["lista"]}
    assert "999" in nuevos and nuevos["999"]["venta"] == 1500 and nuevos["999"]["sin_venta_12m_antes"] is True
    assert "900" in dejados and comp["dejados"]["cantidad"] == len(dejados)
    assert comp["nuevos"]["venta"] == sum(x["venta"] for x in nuevos.values())


# ---------------------------------------------------------------------------
# Tipo de cliente y estado
# ---------------------------------------------------------------------------

def _tipos_oraculo(L, T: str) -> dict[int, str]:
    desde = pl.mes_txt(pl.mes_abs(T) - 11)
    ventana = L[L.mes.between(desde, T)]
    g = ventana.assign(g=ventana.cat.map(reglas.grupo_de)).groupby(["cliente", "g"])["venta"].sum().unstack(fill_value=0)
    g = g.clip(lower=0)
    total = g.sum(1)
    tipos = {}
    for cli in g.index:
        if total[cli] <= 0:
            tipos[cli] = reglas.SIN_COMPRAS
            continue
        partes = [(g.loc[cli].get(gr, 0) / total[cli], -i, gr) for i, gr in enumerate(reglas.GRUPOS)]
        mejor = max(partes)
        tipos[cli] = mejor[2] if mejor[0] >= reglas.UMBRAL_TIPO else reglas.MIXTO
    return tipos


def test_tipo_de_cliente_por_lo_que_compra(corrida):
    T = "2026-03"
    inf = corrida["informes"][T]
    tipos = _tipos_oraculo(corrida["L"], T)
    filas = {x["tipo"]: x for x in _filas(inf["tipos"])}
    for t in reglas.TIPOS:
        assert filas[t]["clientes"] == sum(1 for x in tipos.values() if x == t)
    # La venta de cada tipo sale de vip_cliente_mes: los tipos suman la venta del mes.
    assert sum(x["venta"] for x in filas.values()) == _vt(corrida, T)
    assert inf["tipos"]["meses_de_la_ventana"] == 12
    # La migración cuenta a todos los clientes del panel.
    mig = inf["comparaciones"]["mes_anterior"]["tipos"]["migracion"]
    assert sum(map(sum, mig)) == inf["panel"]["clientes"] == 30


def test_el_estado_de_cada_cliente_es_el_de_perfil(corrida):
    T = "2026-02"
    cm = corrida["cm"]
    ultimo = date(2026, 2, 1)
    primero = date(2025, 1, 1)
    esperado = {}
    for cli in range(1000, 1030):
        hist = {}
        for k in range(15):
            m = pl.mes_txt(pl.mes_abs(T) - k)
            if m in cm and cli in cm[m]:
                hist[date(int(m[:4]), int(m[5:]), 1)] = cm[m][cli]
        esperado[cli] = perfil(hist, ultimo, primero)["segmento"] if hist else reglas.SIN_DATOS
    inf = corrida["informes"][T]
    por_estado = np.array(inf["tipos"]["por_estado"]["clientes"]).sum(0)
    tipos = _tipos_oraculo(corrida["L"], T)
    for j, e in enumerate(reglas.ESTADOS):
        assert por_estado[j] == sum(1 for c, x in esperado.items() if x == e and tipos.get(c) != reglas.SIN_COMPRAS)


# ---------------------------------------------------------------------------
# Dejadas, descubiertas y alerta
# ---------------------------------------------------------------------------

def _con_compra(L) -> pd.DataFrame:
    x = L.groupby(["cliente", "cat", "mes"])["venta"].sum()
    return x[x > 0].reset_index()


def test_categorias_dejadas_y_descubiertas(corrida):
    L = corrida["L"]
    inf = corrida["informes"]["2025-12"]
    pm_ = _con_compra(L)
    antes = set(map(tuple, pm_[pm_.mes.between("2025-01", "2025-09")][["cliente", "cat"]].values))
    ahora = set(map(tuple, pm_[pm_.mes.between("2025-10", "2025-12")][["cliente", "cat"]].values))
    esperado = pd.Series([c for (_, c) in antes - ahora]).value_counts().to_dict()
    dej = {_cat(inf, x["cat"]): x for x in _filas(inf["dejadas"])}
    assert {k: v["clientes"] for k, v in dej.items()} == esperado
    assert "ROTISERIA" in dej                                    # el 1015
    # Venta trimestral en juego: lo de esos clientes en la categoría de T−11 a T−3, × 3 / 9.
    quienes = {(cl, c) for cl, c in antes - ahora}
    v = L[L.mes.between("2025-01", "2025-09")].groupby(["cliente", "cat"])["venta"].sum()
    plata = {}
    for (cl, c), x in v.items():
        if (cl, c) in quienes:
            plata[c] = plata.get(c, 0) + x
    for k, x in dej.items():
        assert x["venta_trimestral"] == round(plata[k] * 3 / 9)
        assert sum(x["por_tipo"]) == x["clientes"] == sum(x["por_estado"]) and x["accion"]
    assert inf["descubiertas"]["disponible"] is False                  # sin 13 meses no hay
    inf = corrida["informes"]["2026-02"]
    desc = {_cat(inf, x["cat"]): x for x in _filas(inf["descubiertas"])}
    ahora = set(map(tuple, pm_[pm_.mes == "2026-02"][["cliente", "cat"]].values))
    antes = set(map(tuple, pm_[pm_.mes.between("2025-02", "2026-01")][["cliente", "cat"]].values))
    assert {k: v["clientes"] for k, v in desc.items()} == pd.Series([c for (_, c) in ahora - antes]).value_counts().to_dict()
    assert (1020, "ELECTRO") in ahora - antes
    assert corrida["informes"]["2025-11"]["dejadas"]["disponible"] is False


def test_alerta_temprana(corrida):
    T = "2026-03"
    inf = corrida["informes"][T]
    L = corrida["L"]
    al = inf["alerta"]
    ventana = L[L.mes.between("2025-04", T)]
    meses = ventana.groupby(["cat", "sub", "cliente"])["mes"].nunique()
    regulares = (meses >= reglas.MESES_REGULAR).groupby(level=["cat", "sub"]).sum()
    base = _con_compra(L)
    base = base[base.mes.between("2025-04", T)].cliente.nunique()
    assert al["base_clientes"] == base
    filas = {_sub(inf, x["sub"]): x for x in _filas(al["subcategorias"])}
    esperado = {k: v for k, v in regulares.items() if v / base >= reglas.UMBRAL_ALERTA}
    assert {k: x["regulares"] for k, x in filas.items()} == esperado and ("ALMACEN", "ARROZ") in filas
    arroz = filas[("ALMACEN", "ARROZ")]
    compradores = L[L["sub"] == "ARROZ"].groupby("mes")["cliente"].nunique()
    assert arroz["compradores"] == compradores[T] and arroz["compradores_anio_anterior"] == compradores["2025-03"]
    assert len(arroz["serie"]) == 24 and arroz["serie"][:9] == [None] * 9 and arroz["serie"][-1] == compradores[T]
    assert corrida["informes"]["2025-11"]["alerta"]["disponible"] is False     # faltan meses de la ventana


def test_la_alerta_no_marca_una_caida_si_la_subcategoria_no_vino_en_el_archivo():
    """10 clientes compran ARROZ y FIDEOS todos los meses de diciembre 2025 a noviembre 2026. El archivo de
    diciembre 2026 trae el arroz en «ALMACEN SECO» (otro nombre): no es una caída de 100% de compradores, no vino
    con ese nombre. Los fideos los compran 5 de los 10: esa caída sí es de verdad y se marca."""
    meses = ["2025-12"] + [f"2026-{m:02d}" for m in range(1, 13)]
    anio, dic = [], []
    for i, m in enumerate(meses):
        for c in range(1, 11):
            lineas = [_ln(c, f"{m}-05", f"t{c}-{i}", "20", "ALMACEN SECO" if m == "2026-12" else "ALMACEN", "ARROZ", 500)]
            if m != "2026-12" or c <= 5:
                lineas.append(_ln(c, f"{m}-05", f"t{c}-{i}", "21", "ALMACEN", "FIDEOS", 300))
            (dic if m == "2026-12" else anio).extend(lineas)
    r = _correr({1: ("dic 2025 a nov 2026", meses[:-1], "lista", anio), 2: ("dic 2026", ["2026-12"], "lista", dic)},
                sin_dato_mp=())
    inf = r["informes"]["2026-12"]
    al = {_sub(inf, x["sub"]): x for x in _filas(inf["alerta"]["subcategorias"])}
    arroz = al[("ALMACEN", "ARROZ")]
    assert (arroz["regulares"], arroz["compradores"], arroz["compradores_anio_anterior"]) == (10, 0, 10)
    assert arroz["no_vino"] is True and arroz["alerta"] is False and arroz["variacion_pct"] is None
    fideos = al[("ALMACEN", "FIDEOS")]
    assert fideos["no_vino"] is False and fideos["variacion_pct"] == -50.0 and fideos["alerta"] is True
    assert inf["calidad"]["alerta_no_vinieron"] == ["ALMACEN › ARROZ"]
    assert any(a.startswith("No vinieron en el archivo de diciembre 2026") and "ARROZ" in a for a in inf["avisos"])


# ---------------------------------------------------------------------------
# Dónde compraron y los cortes
# ---------------------------------------------------------------------------

def test_donde_por_producto_sin_variacion_si_los_3_meses_de_antes_no_dan_positivo(monkeypatch):
    """Junio a noviembre 2026 (inventado). YERBA: el 30 vende 1.000 todos los meses; el 31 vende 200 en junio,
    devuelve 600 en julio y vende 300 de septiembre a noviembre (los 3 de antes dan −400). AZUCAR, solo el 40 (los 3
    de antes dan −300). Con base negativa no hay porcentaje (como la subcategoría en el informe y la etapa 1): antes
    salía −327,5% y −352,7%, y el signo decía «cayó» cuando la venta pasó de negativa a positiva."""
    meses = [f"2026-{m:02d}" for m in range(6, 12)]
    L = [_ln(1, f"{m}-05", f"y30-{i}", "30", "ALMACEN", "YERBA", 1000) for i, m in enumerate(meses)]
    L += [_ln(2, "2026-06-10", "y31-jun", "31", "ALMACEN", "YERBA", 200),
          _ln(2, "2026-07-10", "y31-jul", "31", "ALMACEN", "YERBA", -600)]
    L += [_ln(2, f"{m}-10", f"y31-{i}", "31", "ALMACEN", "YERBA", 300) for i, m in enumerate(meses[3:])]
    L += [_ln(3, "2026-06-12", "a40-jun", "40", "ALMACEN", "AZUCAR", 100),
          _ln(3, "2026-07-12", "a40-jul", "40", "ALMACEN", "AZUCAR", -400)]
    L += [_ln(3, f"{m}-12", f"a40-{i}", "40", "ALMACEN", "AZUCAR", 250) for i, m in enumerate(meses[3:])]
    f = vi.FuenteEnMemoria({1: ("jun a nov 2026", meses, "lista", L)})
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    guardado = {c: datos for c, _m, _b, datos, _h in asyncio.run(calculo.calcular(p, f, calculado=CALCULADO))["filas"]}

    async def traer(_db, claves):
        return {c: guardado[c] for c in claves if c in guardado}
    monkeypatch.setattr(lectura, "_traer", traer)

    def productos(sub):
        x = asyncio.run(lectura.donde(None, date(2026, 11, 1), "ALMACEN", sub))
        assert x["ventanas"] == {"3m": True, "3m_antes": True}
        return {y["sku"]: y for y in _filas(x)}
    yerba, azucar = productos("YERBA"), productos("AZUCAR")
    assert (yerba["31"]["venta_3m"], yerba["31"]["venta_3m_antes"], yerba["31"]["contra_3m_antes"]) == (900, -400, None)
    assert (azucar["40"]["venta_3m"], azucar["40"]["venta_3m_antes"], azucar["40"]["contra_3m_antes"]) == (750, -300, None)
    assert yerba["30"]["contra_3m_antes"] == round(100 * ((3000 / 91) / (3000 / 92) - 1), 1)   # con base positiva, sí
    # El informe, por subcategoría, ya lo hacía así: AZUCAR (un solo artículo) da lo mismo arriba y abajo.
    inf = json.loads(gzip.decompress(guardado["informe:2026-11"]))
    sub = {_sub(inf, x["sub"])[1]: x for x in _filas(inf["donde"])}
    assert sub["AZUCAR"]["venta_3m_antes"] == -300 and sub["AZUCAR"]["contra_3m_antes"] is None

def test_donde_compraron_no_suma_ventanas_a_medias(corrida):
    temprano = corrida["informes"]["2025-02"]["donde"]
    assert temprano["ventanas"] == {"3m": False, "3m_antes": False} and temprano["motivo_ventanas"]
    assert all(x["venta_3m"] is None and x["venta_3m_antes"] is None for x in _filas(temprano))
    inf = corrida["informes"]["2026-03"]
    d = inf["donde"]
    assert d["ventanas"] == {"3m": True, "3m_antes": True}
    # Las subcategorías más «Sin subcategoría ni artículo» dan la categoría.
    filas = _filas(d)
    for k, venta, sin in d["categorias"]["filas"]:
        assert sum(x["venta_mes"] for x in filas if inf["subcategorias"][x["sub"]][0] == k) + sin == venta


def test_los_cortes_decodificados_dan_producto_mes(corrida):
    T = "2026-02"
    filas = lectura.leer_corte(corrida["cortes"][T])
    codigos = {c: sku for cat in corrida["catalogo"].values() for c, sku, *_ in cat}
    L = corrida["L"]
    esperado = L[(L.mes == T) & (L.sku != "")].groupby("sku")["venta"].sum()
    assert {codigos[c]: x[0] for c, x in filas.items()} == {k: round(v) for k, v in esperado.items()}
    dic = corrida["diccionario"]
    assert dic["meses"][T]["venta_total"] == _vt(corrida, T) and dic["meses"][T]["dias"] == 28


# ---------------------------------------------------------------------------
# Incremental = completo
# ---------------------------------------------------------------------------

MESES_27 = [f"2024-{m:02d}" for m in range(1, 13)] + vi.MESES


def _verdad_con_los_que_dejaron() -> dict[str, list[dict]]:
    """27 meses inventados (2024-01 a 2026-03) con dos que dejaron de comprar hace mucho: 1027 solo compró en 2024-01
    (26 meses antes de 2026-03: antes de los 24 meses del informe y de lo que lee una corrida de ese mes) y 1026 compró
    hasta 2024-06 (dentro de los 24 meses de 2026-03, fuera de los 15 del estado)."""
    por_mes = vi.verdad(semilla=5, meses=MESES_27)
    for m in MESES_27:
        por_mes[m] = [ln for ln in por_mes[m] if not (ln["cliente"] == 1027 and m != "2024-01")
                      and not (ln["cliente"] == 1026 and m > "2024-06")]
    return por_mes


@pytest.mark.parametrize("dejaron", [False, True])
def test_lo_incremental_da_lo_mismo_que_rearmar_todo(dejaron):
    meses = MESES_27
    por_mes = _verdad_con_los_que_dejaron() if dejaron else vi.verdad(semilla=5, meses=meses)
    base = vi.cargas_de_prueba(por_mes)
    cargas = {1: ("2024", meses[:12], "lista", [dict(x) for m in meses[:12] for x in por_mes[m]]),
              2: base[2], 3: base[3]}
    primera = _correr(cargas)
    guardadas = dict(primera["huellas"])
    cargas[4] = base[4]
    incremental = _correr(cargas, guardadas=guardadas)
    assert sorted(incremental["informes"]) == ["2026-02", "2026-03"]
    assert incremental["plan"]["rangos"]["cliente_mes_categoria"][0] > pl.mes_abs("2024-01")  # leyó menos meses
    completa = _correr(cargas, forzar=True)
    for mes in ("2026-02", "2026-03"):
        a, b = incremental["informes"][mes], completa["informes"][mes]
        assert a == b
        # Etapa 3: el perfil de cada cliente y el cubo del mes, también iguales (no dependen de qué meses se leyeron).
        pa, pb = incremental["perfiles"][mes], completa["perfiles"][mes]
        assert pa.meta == pb.meta
        assert all(list(getattr(pa, n)) == list(getattr(pb, n)) for n, _t in pf.COLUMNAS_PERFIL)
        (ma, ca), (mb, cb) = incremental["cubos"][mes], completa["cubos"][mes]
        assert ma == mb and {k: list(v) for k, v in ca.items()} == {k: list(v) for k, v in cb.items()}
        # Quien compró solo antes de lo que leyó la corrida incremental (1027, en 2024-01) está igual en el perfil: la
        # lista de un mes es de todos los clientes cargados hasta ese mes, no de los meses que se leyeron.
        assert len(pa) == 30 and ma["clientes"] == 30
        if dejaron:
            assert pa.de(1027)["estado"] == pa.de(1026)["estado"] == "Perdido"


# ---------------------------------------------------------------------------
# Etapa 3: el perfil de cada cliente en cada mes
# ---------------------------------------------------------------------------

def _oraculo_perfil(cm: dict, T: str) -> dict[int, dict]:
    """Lo que tiene que dar el perfil de T, con las reglas dichas en palabras (sin el código del trabajo)."""
    from app.services.clientes_vip_reglas import clave_de_nombre

    def de(meses, cli):
        filas = [(m, cm[m][cli][0]) for m in meses if m in cm and cli in cm[m]]
        v = sum(x for _m, x in filas)
        e = sum(vi.ecommerce_inventado(cli, x) for _m, x in filas)
        por_suc: dict[str, int] = {}
        for m, x in filas:
            s_ = vi.sucursal_inventada(cli, m)
            if s_:
                por_suc[clave_de_nombre(s_)] = por_suc.get(clave_de_nombre(s_), 0) + x
        # La de más venta; si empatan, la de clave menor.
        return filas, v, e, (min(por_suc, key=lambda k: (-por_suc[k], k)) if por_suc else None)

    doce = [pl.mes_txt(pl.mes_abs(T) - k) for k in range(12)]
    quince = [pl.mes_txt(pl.mes_abs(T) - k) for k in range(reglas.VENTANA_ESTADO)]       # los 15 del estado
    del_informe = [pl.mes_txt(pl.mes_abs(T) - k) for k in range(reglas.VENTANA_MESES)]   # los 24 que lee el informe
    salida = {}
    for cli in range(1000, 1030):
        if not any(cli in filas for m, filas in cm.items() if m <= T):
            continue                     # sin ninguna fila hasta T todavía no está cargado: ni en el perfil ni en la lista
        _filas, v12, e12, suc = de(doce, cli)
        _filas, v15, e15, suc15 = de(quince, cli)
        _filas, v24, e24, suc24 = de(del_informe, cli)
        # Quien no compró en los 12 meses: el canal y la sucursal, de lo que compró en los 15; y si tampoco compró ahí,
        # de lo que compró en los 24 (si tampoco, sin dato).
        v, e = next(((a, b) for a, b in ((v12, e12), (v15, e15), (v24, e24)) if a > 0), (0, 0))
        salida[cli] = {"v12": v12, "canal": None if v <= 0 else ("Ecommerce" if e > 0.5 * v else "Salón"),
                       "sucursal": next((s_ for s_ in (suc, suc15, suc24) if s_ is not None), None)}
    compraron = sorted((x["v12"], c) for c, x in salida.items() if x["v12"] > 0)
    for rango, (_v, c) in enumerate(compraron):
        salida[c]["quintil"] = 1 + rango * 5 // len(compraron)
    return salida


@pytest.mark.parametrize("T", ["2025-06", "2026-02", "2026-03"])
def test_el_perfil_de_cada_cliente_sigue_las_reglas(corrida, T):
    """Canal (más de la mitad online: Ecommerce; justo la mitad: Salón), quintil (por la venta de 12 meses, entre los
    que compraron; empates por número), sucursal principal (los nombres escritos distinto, juntos) y la venta."""
    from app.services.clientes_vip_reglas import clave_de_nombre

    p = corrida["perfiles"][T]
    esperado = _oraculo_perfil(corrida["cm"], T)
    assert list(p.ids) == sorted(p.ids) and set(p.ids) == set(esperado)
    for cli in p.ids:
        x, e = p.de(cli), esperado[cli]
        assert x["venta_12m"] == e["v12"], cli
        assert x["canal"] == e["canal"], cli
        assert x["quintil"] == e.get("quintil"), cli
        assert (clave_de_nombre(x["sucursal"]) if x["sucursal"] else None) == e["sucursal"], cli
    assert p.de(1001)["online_pct"] == 50 and p.de(1001)["canal"] == "Salón"   # justo la mitad: no pasa
    # Cada quintil, el 20% (30 clientes que compraron: 6 por quintil).
    assert sorted(sum(1 for c in p.ids if p.de(c)["quintil"] == q) for q in range(1, 6)) == [6] * 5
    # «ATLANTICO» (2025) y «Atlántico» (2026) son una sola, con el nombre del mes más nuevo de los 12.
    nombres = p.sucursales
    assert sum(1 for n in nombres if clave_de_nombre(n) == "atlantico") == 1
    assert ("Atlántico" if T >= "2026-01" else "ATLANTICO") in nombres


def _fotos(cm: dict, T: str) -> dict[int, dict]:
    """La foto de cada cliente como la arma `clientes_vip.recalcular` con T de último mes: de los que tienen filas en
    los 15 meses hasta T, con esas filas; de los que compraron solo antes, con toda su historia (28/12/2026)."""
    from datetime import date as d_

    from app.services import clientes_vip as vip

    def fila(m, cli):
        v, t = cm[m][cli]
        return (d_(int(m[:4]), int(m[5:]), 1), v, 0, t, vi.ecommerce_inventado(cli, v), vi.sucursal_inventada(cli, m),
                None)

    ventana = {pl.mes_txt(pl.mes_abs(T) - k) for k in range(vip.VENTANA_MESES)}
    primero = min(cm)
    salida = {}
    for cli in sorted({c for m, f in cm.items() if m <= T for c in f}):
        suyos = sorted(m for m, f in cm.items() if m <= T and cli in f)
        en_ventana = [m for m in suyos if m in ventana]
        filas = [fila(m, cli) for m in (en_ventana or suyos)]
        salida[cli] = vip.ficha(cli, filas, d_(int(T[:4]), int(T[5:]), 1), d_(int(primero[:4]), int(primero[5:]), 1), 1.0)
    return salida


def test_el_estado_del_perfil_del_ultimo_mes_es_el_de_la_foto(corrida):
    """El estado del perfil del último mes es el segmento de vip_clientes (la foto que arma `recalcular`)."""
    T = "2026-03"
    p = corrida["perfiles"][T]
    fotos = _fotos(corrida["cm"], T)
    assert list(p.ids) == sorted(fotos) and len(fotos) == 30
    for cli, foto in fotos.items():
        assert p.de(cli)["estado"] == foto["segmento"], cli


# ---------------------------------------------------------------------------
# Ivan (28/12/2026): los que compraron solo hace mucho siguen en la lista («no los dejes fuera, dejalos adentro»)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def dejaron():
    por_mes = _verdad_con_los_que_dejaron()
    cargas = {1: ("2024", MESES_27[:12], "lista", [dict(x) for m in MESES_27[:12] for x in por_mes[m]]),
              2: ("2025 a marzo 2026", MESES_27[12:], "lista", [dict(x) for m in MESES_27[12:] for x in por_mes[m]])}
    r = _correr(cargas, sin_dato_mp=(), con_personas=True)
    r["cm"] = vi.cliente_mes(cargas)
    return r


def test_el_perfil_de_cada_mes_es_de_todos_los_clientes_cargados_hasta_ese_mes(dejaron):
    """El perfil y el cubo de cada mes tienen a todos los clientes con alguna fila hasta ese mes (la regla de la lista
    de clientes), también a quien compró por última vez antes de los 15 meses del estado (1026) o de los 24 del informe
    (1027). Nadie queda «Sin datos» y nadie sale de la lista por dejar de comprar."""
    cm = dejaron["cm"]
    assert sorted(dejaron["perfiles"]) == MESES_27[3:]                 # los últimos 24 meses
    antes = None
    for T in MESES_27[3:]:
        p = dejaron["perfiles"][T]
        cargados = sorted({c for m, f in cm.items() if m <= T for c in f})
        assert list(p.ids) == cargados, T
        assert reglas.ESTADOS.index(reglas.SIN_DATOS) not in set(p.estado), T
        meta, _c = dejaron["cubos"][T]
        assert meta["clientes"] == len(p) == 30, T
        assert antes is None or set(antes) <= set(p.ids), T          # nadie sale de la lista
        antes = p.ids


@pytest.mark.parametrize("T", ["2025-06", "2026-02", "2026-03"])
def test_quien_dejo_de_comprar_esta_perdido_con_lo_ultimo_que_compro(dejaron, T):
    """Quien compró solo antes está «Perdido» (como en la foto de la lista), sin compras en 12 meses (quintil 0, tipo
    «Sin compras») y con el canal, la parte online y la sucursal de lo último que compró (de los 15 meses; si no, de
    los 24 del informe); si tampoco compró ahí (1027 en 2026), sin canal ni sucursal. Su sexo y su edad cuentan."""
    from app.services import clientes_vip_filtro as fv
    from app.services import clientes_vip_persona as per
    from app.services.clientes_vip_reglas import clave_de_nombre

    cm = dejaron["cm"]
    p = dejaron["perfiles"][T]
    esperado = _oraculo_perfil(cm, T)
    fotos = _fotos(cm, T)
    assert set(p.ids) == set(esperado) == set(fotos)
    for cli in p.ids:
        x, e = p.de(cli), esperado[cli]
        assert x["venta_12m"] == e["v12"], cli
        assert x["canal"] == e["canal"], cli
        assert x["quintil"] == e.get("quintil"), cli
        assert (clave_de_nombre(x["sucursal"]) if x["sucursal"] else None) == e["sucursal"], cli
        assert x["estado"] == fotos[cli]["segmento"], cli
    for cli in (1026, 1027):
        x = p.de(cli)
        assert x["estado"] == "Perdido" and x["venta_12m"] == 0 and x["quintil"] is None, (T, cli)
        assert x["tipo"] == reglas.SIN_COMPRAS, (T, cli)
        sexo, nac = vi.persona_inventada(cli)
        assert x["sexo"] == per.SEXOS[sexo] and x["edad"] == per.NOMBRES_TRAMO[per.tramo(nac, int(T[:4]))], (T, cli)
    # 1026 compró hasta 2024-06: dentro de los 24 meses de los tres cortes. Tiene canal, parte online y sucursal.
    x = p.de(1026)
    assert x["canal"] in ("Salón", "Ecommerce") and x["online_pct"] is not None and x["sucursal"] is not None
    # 1027 compró solo en 2024-01: dentro de los 24 meses de 2025-06, fuera de los de 2026.
    x = p.de(1027)
    if T == "2025-06":
        assert x["canal"] in ("Salón", "Ecommerce") and x["online_pct"] is not None
    else:
        assert x["canal"] is None and x["online_pct"] is None and x["sucursal"] is None
    # Los cortes que cubren a todos (quintil con el 0, estado y tipo) suman el total, con ellos adentro.
    for dim, valores in (("quintil", fv.QUINTILES), ("estado", fv.ESTADOS), ("tipo", fv.TIPOS)):
        assert sum(len(fv.elegir(p, fv.leer_filtro({dim: v}))) for v in valores) == len(p), (T, dim)
    assert {1026, 1027} <= set(fv.elegir(p, fv.leer_filtro({"quintil": 0, "estado": "perdido", "tipo": "sin_compras"})))
    # La calidad (del último mes) cuenta el sexo y la edad sobre todos los de la lista.
    q = dejaron["calidad"]["persona"]
    assert q["hay_persona"] and q["de"] == 30


def test_a_quien_ya_estaba_en_el_perfil_no_se_le_mueve_la_sucursal(dejaron):
    """El respaldo va por escalones (12 meses; si no, 15; si no, 24): a quien no compró en los 12 pero sí en los meses
    13 a 15 le queda la sucursal de esos 15, como antes de sumar a los que dejaron de comprar hace más, aunque en los
    meses 16 a 24 haya comprado más en otra. Con los 24 para todos, la venta de hace un año de esos clientes pasaba de
    una sucursal a otra en meses ya publicados (el «contra el año anterior» por sucursal).

    1026 compró de 2024-01 a 2024-06: en junio en «Punta Carretas» y los otros cinco meses en «Carrasco»."""
    cm = dejaron["cm"]
    assert sorted(m for m, f in cm.items() if 1026 in f) == MESES_27[:6]
    assert vi.sucursal_inventada(1026, "2024-06") == "Punta Carretas"
    assert {vi.sucursal_inventada(1026, m) for m in MESES_27[:5]} == {"Carrasco"}
    assert sum(cm[m][1026][0] for m in MESES_27[:5]) > cm["2024-06"][1026][0] > 0   # compró más en Carrasco
    # 2025-07 y 2025-08: junio de 2024 es el mes 14 y el 15. Sin compras en 12 meses, la sucursal es la de los 15.
    for T in ("2025-07", "2025-08"):
        x = dejaron["perfiles"][T].de(1026)
        assert x["venta_12m"] == 0 and x["sucursal"] == "Punta Carretas", T
        assert x["canal"] == "Salón" and x["online_pct"] == 10, T                # el canal, también de ese mes solo
    # 2025-09: junio de 2024 quedó fuera de los 15; recién ahí la sucursal sale de lo que compró en los 24.
    x = dejaron["perfiles"]["2025-09"].de(1026)
    assert x["venta_12m"] == 0 and x["sucursal"] == "Carrasco" and x["canal"] == "Salón"
    # Y en el filtro: el grupo de cada sucursal lo tiene donde corresponde.
    from app.services import clientes_vip_filtro as fv
    from app.services.clientes_vip_reglas import clave_de_nombre

    for T, clave_suc in (("2025-08", "punta carretas"), ("2025-09", "carrasco")):
        p = dejaron["perfiles"][T]
        nombre = next(n for n in p.sucursales if clave_de_nombre(n) == clave_suc)
        assert 1026 in set(fv.elegir(p, fv.leer_filtro({"sucursal": nombre}))), T


def test_sin_venta_online_en_el_archivo_el_canal_queda_en_aca_va():
    """Si el archivo no trae e-commerce de nadie en esos 12 meses, no se dice que son todos de Salón."""
    r = _correr(vi.cargas_de_prueba(vi.verdad()), sin_canal=True)
    p = r["perfiles"]["2026-03"]
    assert not p.hay_canal and all(p.de(c)["canal"] is None for c in p.ids)
    meta, _c = r["cubos"]["2026-03"]
    assert meta["hay_canal"] is False
