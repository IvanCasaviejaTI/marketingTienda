"""Clientes VIP, etapa 6, parte 1 (tarjeta #14): el sexo y la edad. Lo puro (leer el sexo y el año, los tramos, la
edad del año del mes), el perfil de cada mes y la tajada por persona del cubo (los grupos suman el total), un perfil de
antes de la etapa 6 (se está rearmando) y la huella. Datos INVENTADOS (tests/vip_detalle_inventado.py). Sin base.
"""
from __future__ import annotations

import asyncio
import gzip
import json

import numpy as np
import pytest

import vip_detalle_inventado as vi
from app.services import clientes_vip_filtro as fv
from app.services import clientes_vip_persona as per
from app.services.vip_resumenes import calculo, lectura
from app.services.vip_resumenes import perfil as pf
from app.services.vip_resumenes import plan as pl


# ---------------------------------------------------------------------------
# Lo puro
# ---------------------------------------------------------------------------

def test_el_sexo_como_viene_en_el_archivo():
    for texto, cod in (("F", 1), ("f", 1), ("Femenino", 1), ("MUJER", 1), ("M", 2), ("Masculino", 2), ("hombre", 2),
                       ("Varón", 2), ("X", 3), ("Otro", 3), ("no binario", 3)):
        assert per.leer_sexo(texto) == (cod, True), texto
    assert per.leer_sexo("") == (None, True) and per.leer_sexo(None) == (None, True)     # sin dato: no es un error
    for raro in ("Z", "Femeninx?", "3x", "Sr."):
        assert per.leer_sexo(raro) == (None, False), raro                               # se cuenta


def test_de_la_fecha_queda_solo_el_anio():
    for valor, anio in ((1980, 1980), ("1980", 1980), ("1980-05-03", 1980), ("1980-05-03T00:00:00", 1980),
                        ("03/05/1980", 1980), ("3-5-1980", 1980), ("1980/12/31", 1980), (1980.0, 1980)):
        assert per.leer_anio(valor) == (anio, True), valor
    assert per.leer_anio("") == (None, True) and per.leer_anio(None) == (None, True)
    for malo in ("mayo 1980", "80", "1899-01-01", "3000", 1980.5, True, "31/31"):
        assert per.leer_anio(malo) == (None, False), malo


def test_los_tramos_con_la_edad_del_anio_del_mes():
    # La edad es la que cumple en el año del mes: quien nació en 1990 tiene 34 en 2024 y 35 en 2025.
    assert per.NOMBRES_TRAMO[per.tramo(1990, 2024)] == "25 a 34"
    assert per.NOMBRES_TRAMO[per.tramo(1990, 2025)] == "35 a 44"
    # Los bordes: 16 y 17 van en «18 a 24» (va al pie); menos de 16 o más de 105, sin dato (fecha rara).
    assert per.tramo(2009, 2025) == per.TRAMO_SLUG["18_24"] and per.tramo(2001, 2025) == per.TRAMO_SLUG["18_24"]
    assert per.tramo(2010, 2025) == 0 and per.es_rara(2010, 2025)
    assert per.tramo(1919, 2025) == 0 and per.es_rara(1919, 2025)          # 106
    assert per.tramo(1920, 2025) == per.TRAMO_SLUG["75_o_mas"]             # 105: todavía vale
    assert per.tramo(1950, 2025) == per.TRAMO_SLUG["75_o_mas"] and per.tramo(None, 2025) == 0
    assert not per.es_rara(None, 2025)
    # Cada edad de 16 a 105 cae en un tramo, y uno solo.
    for e in range(16, 106):
        codigos = [i + 1 for i, t in enumerate(per.TRAMOS) if t[2] <= e <= t[3]]
        assert len(codigos) == 1 and per.tramo(2025 - e, 2025) == codigos[0], e


def test_la_edad_de_la_ficha_es_un_rango_y_nunca_la_fecha():
    e = per.edad_aproximada(1980, 2026)
    assert e == {"desde": 45, "hasta": 46, "texto": "45 o 46 años", "tramo": "45 a 54"}
    assert per.edad_aproximada(None, 2026) is None and per.edad_aproximada(2020, 2026) is None
    assert per.con_dato(1234, 10000) == "con dato 1.234 de 10.000"


def test_el_tramo_con_numpy_es_el_mismo():
    anios = np.arange(1890, 2031, dtype=np.int16)
    anios[0] = 0                                       # sin dato
    for anio in (2020, 2025, 2026):
        a = anio * 12 + 5
        esperado = [per.tramo(int(x) or None, anio) for x in anios]
        assert calculo.tramo_del_mes(anios, a).tolist() == esperado, anio


# ---------------------------------------------------------------------------
# El perfil y el cubo con sexo y edad
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def con_personas():
    cargas = vi.cargas_de_prueba(vi.verdad())
    f = vi.FuenteEnMemoria(cargas)
    f.con_personas = True
    n, h = 1, "huella-inventada"
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {}, extra=[["persona", h]])
    r = asyncio.run(calculo.calcular(p, f, corrida=1, calculado="2026-12-22T10:00:00-03:00"))
    del n
    informes = {c.split(":")[1]: json.loads(gzip.decompress(d)) for c, _m, b, d, _h in r["filas"] if b == "informe"}
    cubos = {c.split(":")[1]: d for c, _m, b, d, _h in r["filas"] if b == "cubo"}
    perfiles = {m.strftime("%Y-%m"): pf.leer_perfil(d) for m, d, _h, _n in r["perfiles"]}
    calidad = next(json.loads(gzip.decompress(d)) for c, _m, b, d, _h in r["filas"] if b == "calidad")
    return {"informes": informes, "cubos": cubos, "perfiles": perfiles, "fuente": f, "calidad": calidad, "plan": p}


def test_el_perfil_trae_el_sexo_y_el_tramo_de_ese_mes(con_personas):
    for mes in ("2025-06", "2026-03"):
        p = con_personas["perfiles"][mes]
        assert p.tiene_persona and p.hay_persona and p.meta["sexos"] == per.SEXOS
        anio = int(mes[:4])
        for cli in p.ids:
            sexo, nac = vi.persona_inventada(cli)
            x = p.de(cli)
            assert x["sexo"] == (per.SEXOS[sexo] if sexo else None), (mes, cli)
            t = per.tramo(nac, anio)
            assert x["edad"] == (per.NOMBRES_TRAMO[t] if t else None), (mes, cli)
    # 1011 nació en 1990: «25 a 34» en 2024 no hay datos; en 2025, 35: «35 a 44».
    assert con_personas["perfiles"]["2025-06"].de(1011)["edad"] == "35 a 44"
    assert con_personas["perfiles"]["2026-03"].de(1008)["edad"] is None          # la fecha rara: sin dato
    # La calidad dice sobre cuántos hay dato y cuántas fechas raras (del último mes).
    q = con_personas["calidad"]["persona"]
    p = con_personas["perfiles"]["2026-03"]
    assert q["hay_persona"] and q["de"] == len(p) and q["fechas_raras"] == 1
    assert q["con_sexo"] == sum(1 for c in p.ids if vi.persona_inventada(c)[0])
    assert q["con_edad"] == sum(1 for i in range(len(p)) if p.edad[i])


def test_la_tajada_por_persona_suma_el_total(con_personas):
    """Sexo (con «sin dato»), edad (con «sin dato») y las 32 combinaciones suman el todo: clientes, la venta del mes, del
    anterior y del año anterior, y la de cada categoría. Y cada grupo tiene los mismos clientes que el perfil."""
    for mes in ("2025-12", "2026-03"):
        meta, c = pf.leer_cubo(con_personas["cubos"][mes])
        assert meta["hay_persona"]
        todo = lectura.sumar_cubo(meta, c, {})
        p = con_personas["perfiles"][mes]
        for cortes in ([{"sexo": s} for s in range(4)], [{"edad": e} for e in range(8)],
                       [{"sexo": s, "edad": e} for s in range(4) for e in range(8)]):
            partes = [lectura.sumar_cubo(meta, c, x) for x in cortes]
            assert sum(s.clientes for s in partes) == todo.clientes == len(p), (mes, cortes[0])
            for j in range(3):
                assert sum(s.v[j] for s in partes) == todo.v[j], (mes, j)
            for k, x in todo.cat.items():
                for j in range(13):
                    assert sum(s.cat.get(k, [0] * 13)[j] for s in partes) == x[j], (mes, k, j)
            for que in ("dt", "de", "et", "ee"):
                for k, x in todo.dd[que].items():
                    assert [sum(s.dd[que].get(k, [0] * len(x))[i] for s in partes) for i in range(len(x))] == x
        # Cada grupo que se puede elegir: los mismos clientes en el cubo y en el perfil.
        for slug in fv.SEXOS:
            f = fv.leer_filtro({"sexo": slug})
            cod = fv.codigos(f, p.sucursales, p.hay_canal, p.hay_persona)
            assert lectura.sumar_cubo(meta, c, cod).clientes == len(fv.elegir(p, f)), slug
        for slug in fv.EDADES:
            f = fv.leer_filtro({"edad": slug, "sexo": "femenino"})
            cod = fv.codigos(f, p.sucursales, p.hay_canal, p.hay_persona)
            assert lectura.sumar_cubo(meta, c, cod).clientes == len(fv.elegir(p, f)), slug


def test_sexo_o_edad_con_otro_corte_no_se_puede_en_las_categorias(con_personas):
    meta, c = pf.leer_cubo(con_personas["cubos"]["2026-03"])
    with pytest.raises(ValueError):
        lectura.sumar_cubo(meta, c, {"sexo": 1, "canal": 1})
    f = fv.leer_filtro({"sexo": "femenino", "canal": "ecommerce"})
    assert f.persona_y_otro() and f.motivo_sin_categorias() == fv.PERSONA_Y_OTRO
    assert fv.leer_filtro({"sexo": "F", "sucursal": "Carrasco"}).motivo_sin_categorias() == fv.SUCURSAL_Y_OTRO
    assert fv.leer_filtro({"sexo": "F", "edad": "35_44"}).motivo_sin_categorias() is None
    # El resto del grupo sí se filtra: los clientes del perfil.
    p = con_personas["perfiles"]["2026-03"]
    assert all(p.de(x)["sexo"] == "Femenino" and p.de(x)["canal"] == "Ecommerce" for x in fv.elegir(p, f))


def test_la_explicacion_de_un_grupo_por_sexo_esta_filtrada(con_personas):
    mes = "2026-03"
    inf = con_personas["informes"][mes]
    p = con_personas["perfiles"][mes]
    f = fv.leer_filtro({"sexo": "masculino"})
    cod = fv.codigos(f, p.sucursales, p.hay_canal, p.hay_persona)
    salida = lectura.explicacion_filtrada(inf, con_personas["cubos"][mes], cod, {})
    assert salida["panel"]["clientes"] == len(fv.elegir(p, f)) < inf["panel"]["clientes"]


def test_el_perfil_del_grupo_trae_el_reparto_real(con_personas):
    p = con_personas["perfiles"]["2026-03"]
    r = fv.perfil_del_grupo(p, fv.posiciones(p, fv.Filtro()))
    sexos = {x["valor"]: x["clientes"] for x in r["sexo"]["valores"]}
    assert set(sexos) <= {"Femenino", "Masculino", "Otro"}
    assert r["sexo"]["con_dato"] + r["sexo"]["sin_dato"]["clientes"] == len(p)
    assert r["sexo"]["sin_dato"]["clientes"] == sum(1 for c in p.ids if not vi.persona_inventada(c)[0])
    assert sum(x["pct"] for x in r["edad"]["valores"]) == pytest.approx(100, abs=0.3)
    assert "un año" in r["edad"]["regla"] or "1 año" in r["edad"]["regla"]
    # «Nunca un id».
    assert not any(str(c) in json.dumps(r) for c in p.ids)


def test_sin_datos_de_persona_el_cubo_queda_como_antes_y_el_filtro_dice_aca_va():
    cargas = vi.cargas_de_prueba(vi.verdad())
    f = vi.FuenteEnMemoria(cargas)
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    r = asyncio.run(calculo.calcular(p, f, corrida=1, calculado="2026-12-22T10:00:00-03:00"))
    cubo = next(d for c, _m, b, d, _h in r["filas"] if c == "cubo:2026-03")
    meta, c = pf.leer_cubo(cubo)
    assert not meta["hay_persona"] and "p_per" not in c
    perfil = pf.leer_perfil(next(d for m, d, _h, _n in r["perfiles"] if m.strftime("%Y-%m") == "2026-03"))
    assert perfil.tiene_persona and not perfil.hay_persona and perfil.de(perfil.ids[0])["sexo"] is None
    with pytest.raises(fv.FiltroInvalido, match="Acá va"):
        fv.elegir(perfil, fv.leer_filtro({"sexo": "femenino"}))
    with pytest.raises(lectura.SinTajadaPersona):
        lectura.sumar_cubo(meta, c, {"sexo": 1})


def test_un_perfil_de_antes_de_la_etapa_6_se_lee_y_dice_que_se_esta_rearmando():
    """Un perfil v3 (sin las columnas de sexo y edad) se lee igual: el filtro por sexo o edad dice «se está
    rearmando» (409), no un 500, y lo demás anda."""
    cols = [(n, t, [11, 12] if n == "ids" else [0, 0]) for n, t in pf.COLUMNAS_PERFIL if n not in pf.COLUMNAS_PERSONA]
    viejo = pf.empaquetar({"tipo": "perfil", "v": 1, "mes": "2026-11", "clientes": 2, "sucursales": ["Sucursal"],
                           "hay_canal": True}, cols)
    p = pf.leer_perfil(viejo)
    assert not p.tiene_persona and not p.hay_persona and p.de(11)["sexo"] is None
    assert fv.elegir(p, fv.leer_filtro({"canal": "salon"})) == [11, 12]
    with pytest.raises(fv.SinPerfil) as e:
        fv.elegir(p, fv.leer_filtro({"edad": "35_44"}))
    assert e.value.estado == "rearmando" and "rearmando" in e.value.mensaje
    r = fv.perfil_del_grupo(p, [0, 1])
    assert "rearmando" in r["sexo"]["aca_va"]


def test_la_huella_de_los_meses_cambia_con_los_datos_de_persona():
    cargas = vi.cargas_de_prueba(vi.verdad())
    f = vi.FuenteEnMemoria(cargas)
    args = (pl.cargas_de(f.filas_cargas()), f.indice(), {})
    sin = pl.armar_plan(*args)
    igual = pl.armar_plan(*args, extra=[])
    con = pl.armar_plan(*args, extra=[["persona", "a"]])
    otra = pl.armar_plan(*args, extra=[["persona", "b"]])
    assert sin["huellas"] == igual["huellas"]                 # sin datos: la huella queda como antes
    assert all(con["huellas"][m] != sin["huellas"][m] != otra["huellas"][m] for m in sin["huellas"])
    assert con["huellas"] == pl.armar_plan(*args, extra=[["persona", "a"]])["huellas"]
    # La huella propia de las oportunidades (etapa 5) no cambia: subir sexo y edad (o el catálogo de marca propia)
    # rearma los meses pero no borra las oportunidades de los meses anteriores al último.
    marca = pl.armar_plan(*args, extra=[["persona", "a"], ["marca_propia", "m"]])
    assert sin["propias"] == con["propias"] == otra["propias"] == marca["propias"]


def test_la_carga_de_sexo_y_edad_acepta_la_edad_en_anios():
    # 28/12/2026: el archivo de Fidelidad trae «Edad», no la fecha. El navegador la pasa a año de nacimiento y manda
    # «edad» en las columnas: el servidor tiene que tomar ese año (si no, lo ignoraba) y aceptar un archivo con solo la
    # edad (antes lo rechazaba por no traer sexo ni fecha).
    from app.services import clientes_vip_otras_cargas as otras

    persona = otras.TIPOS_DE_ARCHIVO["persona"]
    o = persona.validar_opciones({"columnas": ["id_cliente", "sexo", "edad", "cedula"]})
    assert o["trae_sexo"] and o["trae_anio"]
    solo_edad = persona.validar_opciones({"columnas": ["id_cliente", "edad"]})
    assert solo_edad["trae_anio"] and not solo_edad["trae_sexo"]
    with pytest.raises(otras.CargaInvalida, match="la edad"):
        persona.validar_opciones({"columnas": ["id_cliente", "cedula"]})
    # Lo de antes, igual.
    assert persona.validar_opciones({"columnas": ["id_cliente", "nacimiento"]})["trae_anio"]
