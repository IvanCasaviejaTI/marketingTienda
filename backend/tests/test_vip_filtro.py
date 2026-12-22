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
                 {"sucursal": "x" * 81}):
        with pytest.raises(fv.FiltroInvalido):
            fv.leer_filtro(malo)
    # Sexo y edad no están en el archivo: «Acá va», con quién los pasa.
    for nombre in ("sexo", "edad"):
        with pytest.raises(fv.FiltroInvalido, match="Acá va: falta el sexo y la fecha de nacimiento.*Fidelidad"):
            fv.leer_filtro({nombre: "F"})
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
                               "tipo": "electro_y_no_alimentos"}).clave()) <= 200   # entra en vip_gestion_guardada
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
    assert p.de(11) == {"mes": "2026-11", "sucursal": "Atlántico", "canal": "Ecommerce", "online_pct": 80,
                        "estado": "En riesgo", "quintil": 5, "tipo": "Frescos", "venta_12m": 900}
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
    assert [x["valor"] for x in r["quintil"]["valores"]] == ["Q5", "Q4", "Q1"] and r["quintil"]["con_dato"] == 4
    assert r["canal"]["con_dato"] == 4 and {x["valor"] for x in r["canal"]["valores"]} == {"Salón", "Ecommerce"}
    assert r["estado"]["sin_dato"]["clientes"] == 1                 # «Sin datos» va aparte
    assert sum(x["pct"] for x in r["tipo"]["valores"]) == pytest.approx(100, abs=0.2)
    assert "Acá va" in r["sexo"]["aca_va"] and "#14" in r["edad"]["aca_va"]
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


def test_los_grupos_que_se_reparten_suman_el_todo(armado):
    """Salón + Ecommerce + sin canal = todos; y cada quintil, igual: la venta de cada categoría y los clientes."""
    mes = "2026-02"
    meta, c = pf.leer_cubo(armado["cubos"][mes])
    todo = lectura.sumar_cubo(meta, c, {})
    for dim, valores in (("canal", (0, 1, 2)), ("quintil", range(6)), ("estado", range(len(reglas.ESTADOS))),
                         ("tipo", range(len(reglas.TIPOS)))):
        partes = [lectura.sumar_cubo(meta, c, {dim: v}) for v in valores]
        assert sum(s.clientes for s in partes) == todo.clientes, dim
        for k, x in todo.cat.items():
            assert sum(s.cat.get(k, [0] * 13)[0] for s in partes) == x[0], (dim, k)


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
