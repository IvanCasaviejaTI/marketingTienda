"""El filtro general de Clientes VIP (etapa 3): los parámetros, la clave canónica, elegir los clientes del perfil
del mes, el blob ida y vuelta, el perfil del grupo y el cubo (sin filtro da exacto el informe; con filtro, cada
bloque está filtrado o dice que no se puede). Datos INVENTADOS (tests/vip_detalle_inventado.py). Sin base.
"""
from __future__ import annotations

import asyncio
import gzip
import json

import numpy as np
import pytest

import vip_detalle_inventado as vi
from app.services import clientes_vip_filtro as fv
from app.services.vip_resumenes import calculo, lectura, reglas
from app.services.vip_resumenes import perfil as pf
from app.services.vip_resumenes import plan as pl


@pytest.fixture(scope="module")
def armado():
    cargas = vi.cargas_de_prueba(vi.verdad())
    f = vi.FuenteEnMemoria(cargas)
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    r = asyncio.run(calculo.calcular(p, f, corrida=1, calculado="2026-12-21T10:00:00-03:00"))
    informes = {c.split(":")[1]: json.loads(gzip.decompress(d)) for c, _m, b, d, _h in r["filas"] if b == "informe"}
    cubos = {c.split(":")[1]: d for c, _m, b, d, _h in r["filas"] if b == "cubo"}
    perfiles = {m.strftime("%Y-%m"): pf.leer_perfil(d) for m, d, _h, _n in r["perfiles"]}
    return {"informes": informes, "cubos": cubos, "perfiles": perfiles, "r": r, "fuente": f}


# 21 meses, de 2024-07 a 2026-03 (más que los 15 con los que se mira el estado de cada cliente).
MESES_21 = [f"2024-{m:02d}" for m in range(7, 13)] + vi.MESES


@pytest.fixture(scope="module")
def se_fueron():
    """21 meses inventados con dos que dejaron de comprar (revisión de los números del 22/12/2026): 1026 compra
    hasta 2025-03 (el mismo mes del año anterior de 2026-03) y no vuelve; 1027 solo compró en 2024-08 (19 meses
    antes de 2026-03: fuera de los 15 meses del estado, pero dentro de los 24 del informe). Desde el 28/12/2026 los
    dos siguen en la lista de clientes y en el perfil (Ivan: «no los dejes fuera, dejalos adentro»)."""
    por_mes = vi.verdad(meses=MESES_21)
    for m in MESES_21:
        por_mes[m] = [ln for ln in por_mes[m] if not (ln["cliente"] == 1026 and m > "2025-03")
                      and not (ln["cliente"] == 1027 and m != "2024-08")]
    cargas = {1: ("21 meses", MESES_21, "lista", [ln for m in MESES_21 for ln in por_mes[m]])}
    f = vi.FuenteEnMemoria(cargas)
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    r = asyncio.run(calculo.calcular(p, f, corrida=1, calculado="2026-12-22T10:00:00-03:00"))
    informes = {c.split(":")[1]: json.loads(gzip.decompress(d)) for c, _m, b, d, _h in r["filas"] if b == "informe"}
    cubos = {c.split(":")[1]: d for c, _m, b, d, _h in r["filas"] if b == "cubo"}
    perfiles = {m.strftime("%Y-%m"): pf.leer_perfil(d) for m, d, _h, _n in r["perfiles"]}
    return {"informes": informes, "cubos": cubos, "perfiles": perfiles, "fuente": f, "cargas": cargas, "r": r}


# ---------------------------------------------------------------------------
# Los parámetros y la clave
# ---------------------------------------------------------------------------

def test_los_parametros_van_con_listas_cerradas():
    f = fv.leer_filtro({"canal": "Ecommerce", "quintil": "Q5", "estado": "En riesgo", "tipo": "Almacén y limpieza",
                        "sucursal": "  ATLÁNTICO "})
    assert (f.canal, f.quintil, f.estado, f.tipo, f.sucursal) == ("ecommerce", 5, "en_riesgo", "almacen_y_limpieza",
                                                                  "atlantico")
    assert fv.leer_filtro({}).vacio() and fv.leer_filtro({"canal": " ", "quintil": ""}).vacio()
    for malo in ({"canal": "telefono"}, {"quintil": "6"}, {"quintil": "cinco"}, {"estado": "Feliz"}, {"tipo": "Ropa"},
                 {"sucursal": "x" * 81}, {"estado": "sin_datos"}):
        with pytest.raises(fv.FiltroInvalido):
            fv.leer_filtro(malo)
    # «²» y «④» pasan isdigit() pero int() no los lee: tienen que dar 400 (FiltroInvalido), no un 500.
    for raro in ("²", "Q³", "④", "٣٣"):
        with pytest.raises(fv.FiltroInvalido):
            fv.leer_filtro({"quintil": raro})
    # El 0: los que no compraron en 12 meses, también se elige (si no, quedaban fuera de todo grupo de quintil).
    cero = fv.leer_filtro({"quintil": "0"})
    assert cero.quintil == 0 and not cero.vacio() and cero.clave() == "quintil=0"
    assert fv.texto(cero) == "Sin compras en 12 meses" and fv.leer_filtro(cero.parametros()) == cero
    # Sexo y edad (etapa 6): listas cerradas; el sexo, también como viene en el archivo (F, Mujer).
    assert fv.leer_filtro({"sexo": "F"}).sexo == fv.leer_filtro({"sexo": "Mujer"}).sexo == "femenino"
    assert fv.leer_filtro({"edad": "35_44", "sexo": "masculino"}).clave() == "edad=35_44;sexo=masculino"
    for malo in ({"sexo": "Z"}, {"edad": "F"}, {"edad": "30_40"}, {"sexo": "x" * 200}):
        with pytest.raises(fv.FiltroInvalido):
            fv.leer_filtro(malo)
    # Sin el dato cargado, el «Acá va» con quién lo pasa (al elegir, con el perfil del mes).
    for nombre, valor in (("sexo", "F"), ("edad", "45_54")):
        with pytest.raises(fv.FiltroInvalido, match="Acá va: falta el sexo y la fecha de nacimiento.*Fidelidad"):
            fv.elegir(_perfil_chico(), fv.leer_filtro({nombre: valor}))
    # El grupo B de «Comparar» va con vs_ adelante.
    b = fv.leer_filtro({"canal": "ecommerce", "vs_canal": "salon"}, "vs_")
    assert b.canal == "salon" and b.clave() == "canal=salon"


def test_la_clave_es_canonica_y_el_link_no_lleva_ids():
    a = fv.leer_filtro({"tipo": "frescos", "canal": "ecommerce", "sucursal": "Carrasco", "quintil": "5"})
    b = fv.leer_filtro({"quintil": "Q5", "sucursal": "CARRASCO", "canal": "Ecommerce", "tipo": "Frescos"})
    assert a.clave() == b.clave() == "canal=ecommerce;quintil=5;sucursal=carrasco;tipo=frescos"
    assert a.parametros() == {"sucursal": "carrasco", "canal": "ecommerce", "quintil": "5", "tipo": "frescos"}
    assert fv.leer_filtro(a.parametros()) == a                    # ida y vuelta por la URL
    assert a.parametros("vs_") == {f"vs_{k}": v for k, v in a.parametros().items()}
    assert fv.leer_filtro({}).clave() == ""
    assert len(fv.leer_filtro({"sucursal": "s" * 80, "canal": "salon", "estado": "en_riesgo", "quintil": 1,
                               "tipo": "electro_y_no_alimentos"}).clave()) <= 200   # entra en vip_gestion_filtrada
    assert a.sucursal_y_otro() and not a.solo_sucursal()
    assert fv.leer_filtro({"sucursal": "Carrasco"}).solo_sucursal()


def test_los_textos_dicen_sobre_cuantos():
    from datetime import date

    assert fv.sobre_cuantos(358, 10_000, date(2026, 11, 1)) == \
        "Sobre 358 de 10.000 clientes VIP (3,6%), como estaban en noviembre 2026"
    assert fv.sobre_cuantos(10_000, 10_000, date(2026, 11, 1), filtrado=False) == "Sobre los 10.000 clientes VIP"
    f = fv.leer_filtro({"canal": "ecommerce", "quintil": 5, "estado": "en_riesgo", "sucursal": "atlantico"})
    assert fv.texto(f, ["Atlántico"]) == "Ecommerce · Q5 (el 20% que más gasta) · En riesgo · Atlántico"
    assert fv.texto(fv.Filtro()) == "Todos los clientes VIP"


# ---------------------------------------------------------------------------
# El blob y elegir
# ---------------------------------------------------------------------------

def _perfil_chico(hay_canal=True) -> pf.Perfil:
    return pf.leer_perfil(pf.armar_perfil("2026-11", ["Atlántico", "Carrasco"], hay_canal, {
        "ids": [11, 12, 13, 14, 15], "sucursal": [0, 1, -1, 0, 1], "canal": [1, 0, 1, 2, 0],
        "estado": [4, 0, 4, 5, 6], "quintil": [5, 4, 5, 0, 1], "tipo": [0, 2, 2, 5, 3],
        "online": [80, 10, 70, 255, 0], "venta_12m": [900, 500, 800, 0, 50]}))


def test_el_blob_va_y_vuelve():
    datos = np.array([3, -1, 2**40], np.int64)
    blob = pf.empaquetar({"tipo": "x", "ñandú": "sí"}, [("a", "q", datos.astype("<i8").tobytes()), ("b", "h", [-1, 7]),
                                                     ("c", "B", [0, 255]), ("d", "i", [])])
    meta, cols = pf.desempaquetar(blob)
    assert meta == {"tipo": "x", "ñandú": "sí"}
    assert (list(cols["a"]), list(cols["b"]), list(cols["c"]), list(cols["d"])) == ([3, -1, 2**40], [-1, 7], [0, 255], [])
    with pytest.raises(pf.FormatoDesconocido):
        pf.desempaquetar(gzip.compress(b"otra cosa"))
    with pytest.raises(pf.FormatoDesconocido):
        pf.leer_cubo(blob)
    p = _perfil_chico()
    assert len(p) == 5 and p.mes == "2026-11" and p.posicion(13) == 2 and p.posicion(99) is None
    assert p.de(11) == {"mes": "2026-11", "hay_canal": True, "sucursal": "Atlántico", "canal": "Ecommerce",
                        "online_pct": 80, "estado": "En riesgo", "quintil": 5, "tipo": "Frescos", "venta_12m": 900,
                        "sexo": None, "edad": None}       # sin sexo ni edad cargados (etapa 6)
    assert p.de(14)["canal"] is None and p.de(14)["quintil"] is None and p.de(14)["online_pct"] is None
    # Si el archivo no trae el canal, nadie tiene canal (no «todos de Salón»).
    assert _perfil_chico(hay_canal=False).de(12)["canal"] is None
    with pytest.raises(ValueError):
        pf.armar_perfil("2026-11", [], True, {**{n: [1, 2] for n, _t in pf.COLUMNAS_PERFIL}, "tipo": [1]})


def test_elegir_los_clientes_del_grupo():
    p = _perfil_chico()
    assert fv.elegir(p, fv.Filtro()) == [11, 12, 13, 14, 15]
    assert fv.elegir(p, fv.leer_filtro({"canal": "ecommerce"})) == [11, 13]
    assert fv.elegir(p, fv.leer_filtro({"canal": "ecommerce", "quintil": 5, "estado": "en_riesgo"})) == [11, 13]
    assert fv.elegir(p, fv.leer_filtro({"sucursal": "ATLANTICO", "tipo": "frescos"})) == [11]
    assert fv.elegir(p, fv.leer_filtro({"canal": "salon", "quintil": 1})) == [15]
    assert fv.elegir(p, fv.leer_filtro({"estado": "nuevo"})) == []
    with pytest.raises(fv.FiltroInvalido, match="no es la principal"):
        fv.elegir(p, fv.leer_filtro({"sucursal": "Punta Carretas"}))
    with pytest.raises(fv.FiltroInvalido, match="Acá va"):
        fv.elegir(_perfil_chico(hay_canal=False), fv.leer_filtro({"canal": "salon"}))


def test_el_perfil_del_grupo_dice_sobre_cuantos_hay_dato():
    p = _perfil_chico()
    r = fv.perfil_del_grupo(p, fv.posiciones(p, fv.Filtro()))
    assert r["clientes"] == 5
    assert r["sucursal"]["con_dato"] == 4 and r["sucursal"]["sin_dato"]["clientes"] == 1
    assert {x["valor"]: (x["clientes"], x["venta_12m"]) for x in r["sucursal"]["valores"]} == {
        "Atlántico": (2, 900), "Carrasco": (2, 550)}
    # «Sin compras en 12 meses» es un valor más (se puede elegir), al final: el quintil cubre a todos.
    assert [x["valor"] for x in r["quintil"]["valores"]] == ["Q5", "Q4", "Q1", "Sin compras en 12 meses"]
    assert r["quintil"]["con_dato"] == 5 and r["quintil"]["sin_dato"]["clientes"] == 0
    assert r["canal"]["con_dato"] == 4 and {x["valor"] for x in r["canal"]["valores"]} == {"Salón", "Ecommerce"}
    assert r["estado"]["sin_dato"]["clientes"] == 1                 # «Sin datos» va aparte
    assert sum(x["pct"] for x in r["tipo"]["valores"]) == pytest.approx(100, abs=0.2)
    assert "Acá va" in r["sexo"]["aca_va"] and "Fidelidad" in r["edad"]["aca_va"]   # el perfil no trae sexo ni edad
    assert "#14" not in r["edad"]["aca_va"]                       # sin números de tarjeta: quien mira no los conoce
    assert "aca_va" in fv.perfil_del_grupo(_perfil_chico(False), [0, 1])["canal"]
    # Nunca un id en el perfil de un grupo.
    assert "11" not in json.dumps(fv.perfil_del_grupo(p, [0])).replace("2026-11", "")


# ---------------------------------------------------------------------------
# El cubo
# ---------------------------------------------------------------------------

def _iguales(a: dict, b: dict) -> None:
    for n in ("mes_anterior", "anio_anterior"):
        ca, cb = a["comparaciones"][n], b["comparaciones"][n]
        assert ca.get("disponible") == cb.get("disponible")
        if ca.get("disponible"):
            for k in ("total", "categorias", "no_vino", "tipos"):
                assert ca[k] == cb[k], (a["mes"], n, k)
    assert a["tipos"] == b["tipos"]
    for k in ("dejadas", "descubiertas"):
        assert a[k].get("disponible") == b[k].get("disponible")
        if a[k].get("disponible"):
            assert sorted(a[k]["filas"], key=lambda x: (-x[1], x[0])) == sorted(b[k]["filas"], key=lambda x: (-x[1], x[0]))
    assert a["categorias"] == b["categorias"]


def test_el_cubo_sin_filtro_da_exacto_el_informe(armado):
    """Todas las celdas juntas: las categorías, la cascada (contra el mes y el año anterior), los tipos, la
    migración y las dejadas y descubiertas, exacto, en todos los meses."""
    for mes, inf in armado["informes"].items():
        _iguales(inf, lectura.explicacion_filtrada(inf, armado["cubos"][mes], {}, {}))


def test_las_sucursales_juntas_tambien_dan_el_informe(armado):
    """La tabla por sucursal: sumando todas (y «sin sucursal»), lo mismo que sin filtro."""
    mes = "2026-03"
    inf = armado["informes"][mes]
    meta, c = pf.leer_cubo(armado["cubos"][mes])
    sumas = [lectura.sumar_cubo(meta, c, {"sucursal": s}) for s in [*range(len(meta["sucursales"])), -1]]
    todo = lectura.sumar_cubo(meta, c, {})
    assert sum(s.clientes for s in sumas) == todo.clientes == inf["panel"]["clientes"]
    for j in range(3):
        assert sum(s.v[j] for s in sumas) == todo.v[j]
    for k, x in todo.cat.items():
        assert [sum(s.cat.get(k, [0] * 13)[i] for s in sumas) for i in range(13)] == x
    for que in ("dt", "de", "et", "ee"):
        for k, x in todo.dd[que].items():
            assert [sum(s.dd[que].get(k, [0] * len(x))[i] for s in sumas) for i in range(len(x))] == x
    with pytest.raises(ValueError):
        lectura.sumar_cubo(meta, c, {"sucursal": 0, "canal": 1})


@pytest.mark.parametrize("cual", ["armado", "se_fueron"])
def test_los_grupos_que_se_reparten_suman_el_todo(cual, request):
    """Solo con los valores que se pueden elegir en el filtro: Salón + Ecommerce = todos; Q0 a Q5, los 6 estados,
    los tipos y las sucursales, igual. La venta del mes, la del mes anterior y la del año anterior (la de los que
    dejaron de comprar también), los clientes y la venta de cada categoría en los tres meses."""
    datos = request.getfixturevalue(cual)
    for mes in ("2026-02", "2026-03"):
        meta, c = pf.leer_cubo(datos["cubos"][mes])
        todo = lectura.sumar_cubo(meta, c, {})
        # Sin filtro, el cubo tiene la venta de todos los que compraron (de vip_cliente_mes), también hace un año.
        cm = datos["fuente"].cm
        for j, m in enumerate((mes, pl.mes_txt(pl.mes_abs(mes) - 1), pl.mes_txt(pl.mes_abs(mes) - 12))):
            assert todo.v[j] == sum(v for v, _t in cm.get(m, {}).values()), (cual, mes, m)
        p = datos["perfiles"][mes]
        sucursales = [fv.leer_filtro({"sucursal": n}) for n in p.sucursales]
        for dim, filtros in (("canal", [fv.leer_filtro({"canal": x}) for x in fv.CANALES]),
                             ("quintil", [fv.leer_filtro({"quintil": q}) for q in fv.QUINTILES]),
                             ("estado", [fv.leer_filtro({"estado": e}) for e in fv.ESTADOS]),
                             ("tipo", [fv.leer_filtro({"tipo": t}) for t in fv.TIPOS]),
                             ("sucursal", sucursales)):
            partes = [lectura.sumar_cubo(meta, c, fv.codigos(f, meta["sucursales"], meta["hay_canal"])) for f in filtros]
            if dim == "sucursal":   # quien nunca vino con sucursal no se puede elegir: tiene que no haber nadie así
                assert sum(s.clientes for s in partes) == todo.clientes - sum(
                    1 for i in range(len(p)) if p.sucursal[i] < 0), (cual, mes)
                continue
            assert sum(s.clientes for s in partes) == todo.clientes, (cual, mes, dim)
            assert sum(len(fv.elegir(p, f)) for f in filtros) == len(p), (cual, mes, dim)
            for j in range(3):
                assert sum(s.v[j] for s in partes) == todo.v[j], (cual, mes, dim, j)
            for k, x in todo.cat.items():
                for j in range(3):  # la venta de la categoría en el mes, el anterior y el año anterior
                    assert sum(s.cat.get(k, [0] * 13)[j] for s in partes) == x[j], (cual, mes, dim, k, j)


def test_quien_dejo_de_comprar_cae_en_un_grupo_de_cada_corte(se_fueron):
    """1026 no compró en los 12 meses hasta 2026-03 pero sí hace un año: tiene canal y sucursal (de los 24 meses del
    informe) y su quintil es el 0, así su venta de hace un año está en algún grupo de cada corte. Antes quedaba sin
    canal, sin quintil y sin sucursal, ningún valor del filtro lo elegía y cada grupo se comparaba sin él. 1027 (solo
    compró hace 19 meses) también está, con el canal de lo que compró: los dos van en el quintil 0."""
    p = se_fueron["perfiles"]["2026-03"]
    cm = se_fueron["fuente"].cm
    x = p.de(1026)
    assert x["venta_12m"] == 0 and x["estado"] == "Perdido" and x["quintil"] is None
    assert x["canal"] in ("Salón", "Ecommerce") and x["sucursal"] is not None and x["online_pct"] is not None
    antes = cm["2025-03"][1026][0]
    assert antes > 0
    total = sum(v for v, _t in cm["2025-03"].values())
    # «Sin sucursal» queda solo para quien nunca vino con una en los 24 meses (un dato que falta en el archivo: en
    # los datos inventados, cli % 5 == 2, como 1027), no para quien dejó de comprar.
    sin_sucursal = [p.ids[i] for i in range(len(p)) if p.sucursal[i] < 0]
    assert sin_sucursal and all(c % 5 == 2 for c in sin_sucursal)
    for dim, valores, falta in (("canal", list(fv.CANALES), []), ("quintil", list(fv.QUINTILES), []),
                                ("sucursal", list(p.sucursales), sin_sucursal)):
        grupos = [fv.elegir(p, fv.leer_filtro({dim: v})) for v in valores]
        assert sum(cm["2025-03"].get(i, (0, 0))[0] for g in grupos for i in g) == total - sum(
            cm["2025-03"].get(i, (0, 0))[0] for i in falta), dim
        assert sum(1026 in g for g in grupos) == 1, dim
    assert fv.elegir(p, fv.leer_filtro({"quintil": 0})) == [1026, 1027]
    # 1027 compró solo en 2024-08, dentro de los 24 meses del informe: tiene el canal de eso (nunca vino con sucursal).
    y = p.de(1027)
    assert y["venta_12m"] == 0 and y["estado"] == "Perdido" and y["quintil"] is None and y["tipo"] == "Sin compras"
    assert y["canal"] in ("Salón", "Ecommerce") and y["online_pct"] is not None and y["sucursal"] is None
    assert sum(1027 in fv.elegir(p, fv.leer_filtro({"canal": c})) for c in fv.CANALES) == 1


def test_el_perfil_es_de_los_mismos_clientes_que_la_lista(se_fueron):
    """«Sobre N de M clientes VIP»: M es el total de la lista de clientes, que desde el 28/12/2026 son todos los
    clientes cargados hasta el mes (Ivan: «no los dejes fuera, dejalos adentro»), también quien compró por última vez
    hace más de 15 meses. 1027 (solo compró hace 19 meses) está, como «Perdido»; nadie queda en «Sin datos» (un estado
    que el filtro no puede elegir) y el cubo dice el mismo total."""
    from app.services import clientes_vip as vip

    # El estado se mira con la misma ventana que la foto de la lista (`recalcular`): si no, darían estados distintos.
    assert reglas.VENTANA_ESTADO == vip.VENTANA_MESES
    cm = se_fueron["fuente"].cm
    for mes in ("2026-02", "2026-03"):
        p = se_fueron["perfiles"][mes]
        # La regla de `recalcular` con `mes` de último mes: todos los que tienen alguna fila hasta ese mes.
        de_la_lista = sorted({c for m, filas in cm.items() if m <= mes for c in filas})
        assert list(p.ids) == de_la_lista and len(p) == 30, mes
        assert reglas.ESTADOS.index(reglas.SIN_DATOS) not in set(p.estado)
        assert p.de(1027)["estado"] == p.de(1026)["estado"] == "Perdido", mes
        meta, _c = pf.leer_cubo(se_fueron["cubos"][mes])
        assert meta["clientes"] == len(p)
    # Con 21 meses cargados, el panel del informe (los que tienen datos en sus 24 meses) son los mismos.
    assert se_fueron["informes"]["2026-03"]["panel"]["clientes"] == len(se_fueron["perfiles"]["2026-03"])
    # Antes de que alguien cargue su primera compra no está: el perfil de un mes es de los cargados hasta ese mes.
    cargas = {1: ("21 meses", MESES_21, "lista", [ln for ln in se_fueron["cargas"][1][3]
                                                   if not (ln["cliente"] == 1029 and ln["fecha"][:7] < "2026-03")])}
    f = vi.FuenteEnMemoria(cargas)
    r = asyncio.run(calculo.calcular(pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {}), f, corrida=1,
                                     calculado="2026-12-28T10:00:00-03:00"))
    nuevos = {m.strftime("%Y-%m"): pf.leer_perfil(d) for m, d, _h, _n in r["perfiles"]}
    assert 1029 not in nuevos["2026-02"].ids and len(nuevos["2026-02"]) == 29
    assert 1029 in nuevos["2026-03"].ids and len(nuevos["2026-03"]) == 30


def test_un_grupo_por_estado_avisa_lo_que_ya_dice_su_definicion():
    """«Perdido» vende 0 en el mes por definición; «En riesgo» casi no compra; «Nuevo» no compraba hace un año. Se
    dice al lado de «sobre cuántos» y en las definiciones (antes solo se avisaba de «Creciendo»)."""
    from datetime import date

    from app.services import clientes_vip_gestion as g

    p = _perfil_chico()
    for estado, palabra in (("perdido", "«Perdido»"), ("en_riesgo", "«En riesgo»"), ("nuevo", "«Nuevo»"),
                            ("creciendo", "«Creciendo»")):
        f = fv.leer_filtro({"estado": estado})
        d = fv.describir(f, p, len(fv.elegir(p, f)), date(2026, 11, 1), date(2026, 11, 1))
        assert d["aviso"] and palabra in d["aviso"], estado
    d = fv.describir(fv.leer_filtro({"canal": "salon"}), p, 2, date(2026, 11, 1), date(2026, 11, 1))
    assert d["aviso"] is None
    viejo = fv.describir(fv.leer_filtro({"estado": "perdido"}), p, 1, date(2026, 6, 1), date(2026, 11, 1))
    assert "«Perdido»" in viejo["aviso"] and "junio 2026" in viejo["aviso"] and viejo["mes_viejo"]
    for palabra in ("«Perdido»", "«En riesgo»", "«Nuevo»"):
        assert palabra in g.DEFINICIONES_DEL_FILTRO["estado"]
    assert "no da esa predicción" in g.DEFINICIONES_DEL_FILTRO["esperada"]


def test_de_un_grupo_chico_valentina_solo_sabe_cuantos_son(monkeypatch):
    """Con menos de 10 clientes, cualquier número del grupo (la variación, la frecuencia, el riesgo, la probabilidad
    de Valentina, el reparto al 100%) es el de esos clientes: como_viene devuelve solo cuántos son, y ni consulta."""
    from datetime import date

    p = _perfil_chico()

    async def grupo(_db, mes, f, puede_cargar=False, filtrado=None):
        return date(2026, 11, 1), date(2026, 11, 1), p, fv.posiciones(p, f)

    async def no(*_a, **_k):
        raise AssertionError("con un grupo chico no se consulta nada más")

    monkeypatch.setattr(fv, "grupo", grupo)
    monkeypatch.setattr(fv, "perfiles", no)
    monkeypatch.setattr(fv, "medir_grupos", no)
    r = asyncio.run(fv.como_viene(None, None, fv.leer_filtro({"canal": "salon", "quintil": 1})))
    assert r["grupo_chico"] and r["clientes_del_grupo"] == 1 and "menos de 10" in r["aviso"]
    for k in ("venta", "frecuencia", "ticket", "riesgo", "clientes_que_compraron", "perfil",
              "venta_esperada_del_mes_que_viene"):
        assert k not in r, k
    assert set(r) == {"grupo", "mes", "anterior", "sobre", "clientes_del_grupo", "avisos", "grupo_chico", "aviso"}


def test_el_grupo_coincide_con_el_perfil_del_mes(armado):
    """Los clientes de cada celda del cubo son los del perfil del mes con esos valores."""
    for mes in ("2026-02", "2026-03"):
        p = armado["perfiles"][mes]
        meta, c = pf.leer_cubo(armado["cubos"][mes])
        for params in ({"canal": "ecommerce"}, {"quintil": 5}, {"estado": "en_riesgo"}, {"tipo": "almacen_y_limpieza"},
                       {"canal": "salon", "quintil": 4}, {"sucursal": "atlantico"}):
            f = fv.leer_filtro(params)
            n = len(fv.elegir(p, f))
            assert lectura.sumar_cubo(meta, c, fv.codigos(f, meta["sucursales"], meta["hay_canal"])).clientes == n, params


def test_cada_bloque_de_la_explicacion_filtrada_esta_filtrado_o_lo_dice(armado):
    """Ningún bloque queda sin filtrar sin avisar: o se calculó para el grupo, o tiene disponible: false con el
    motivo (y está en no_se_puede)."""
    mes = "2026-03"
    inf = armado["informes"][mes]
    p = armado["perfiles"][mes]
    f = fv.leer_filtro({"canal": "ecommerce"})
    meta, _c = pf.leer_cubo(armado["cubos"][mes])
    x = lectura.explicacion_filtrada(inf, armado["cubos"][mes], fv.codigos(f, meta["sucursales"], meta["hay_canal"]),
                                     {"clave": f.clave()})
    assert x["panel"]["clientes"] == len(fv.elegir(p, f)) < inf["panel"]["clientes"]
    filtrados = {"panel", "categorias", "comparaciones", "tipos", "dejadas", "descubiertas", "filtro", "no_se_puede"}
    del_archivo = {"v", "version", "mes", "dias", "huella", "calculado", "corrida", "fuentes", "reglas",
                   "subcategorias", "avisos", "calidad"}
    for k in x:
        if k in filtrados or k in del_archivo:
            continue
        assert x[k].get("disponible") is False and x[k]["motivo"] and k in x["no_se_puede"], k
    for n in ("mes_anterior", "anio_anterior"):
        comp = x["comparaciones"][n]
        for k in ("subcategorias", "articulos", "nuevos", "dejados"):
            assert comp[k]["disponible"] is False and "No se puede filtrar" in comp[k]["motivo"]
        assert comp["posibles_cambios_de_codigo"] == []
        # La cascada del grupo cierra: base + aportes + vino en un solo archivo + diferencia = la venta del mes.
        t = comp["total"]
        aportes = sum(r[4] for r in comp["categorias"]["filas"])
        assert t["base"] + aportes + t["no_vino"] + t["diferencia_con_el_total"] == t["venta"]
    assert x["dejadas"]["subcategorias"]["disponible"] is False
    assert "calidad" in x["no_se_puede"]
