"""Clientes VIP en inglés y portugués: los textos fijos del servidor llevan su código (pedido #43, 23/12/2026).

Sin base: cada código está en los tres locales, es.json dice lo mismo que el servidor y con_claves agrega el código
donde va. Con base (TEST_DATABASE_URL): una ruta de verdad, con datos inventados, devuelve `aca_va_clave` y
`regla_clave`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from app.services import clientes_vip_tienda as tienda
from app.services.clientes_vip_reglas import mes_en_palabras
from app.services.vip_etapa6 import loyalty
from app.services import vip_textos
from app.services.vip_textos import CLAVES, PREFIJO, con_claves

LOCALES = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "locales"


def _locale(idioma: str) -> dict:
    return json.loads((LOCALES / f"{idioma}.json").read_text(encoding="utf-8"))


def _buscar(arbol: dict, codigo: str):
    x = arbol
    for parte in codigo.split("."):
        if not isinstance(x, dict) or parte not in x:
            return None
        x = x[parte]
    return x


def test_cada_codigo_esta_en_los_tres_idiomas():
    for idioma in ("es", "en", "pt"):
        arbol = _locale(idioma)
        faltan = [c for c in CLAVES.values() if not isinstance(_buscar(arbol, c), str) or not _buscar(arbol, c).strip()]
        assert not faltan, (idioma, faltan)
        # Y nada de sobra: lo que hay en clientesVip.servidor es lo que el servidor puede mandar.
        def hojas(d, pre):
            for k, v in d.items():
                yield from hojas(v, f"{pre}{k}.") if isinstance(v, dict) else [f"{pre}{k}"]
        assert set(hojas(arbol["clientesVip"]["servidor"], PREFIJO)) == set(CLAVES.values()) | CON_PARAMETROS, idioma


# Los textos con meses: el servicio manda el código y los meses (`aca_va_clave`, `aca_va_params`) y la pantalla los
# arma con {{lista}}, {{desde}} y {{hasta}}. No están en CLAVES (no son un texto fijo): su castellano se compara abajo,
# con meses de ejemplo.
CON_PARAMETROS = {loyalty.CLAVE_FALTAN_MESES_VIP, loyalty.CLAVE_FALTAN_MESES_LOYALTY}


def _como_la_pantalla_en_castellano(plantilla: str, params: dict) -> str:
    """Lo que hace textoServidor (frontend/lib/clientes-vip/textos.ts) con es.json: los meses en palabras, «, » y «…»."""
    lista = ", ".join(mes_en_palabras(m) for m in params["meses"]) + ("…" if params.get("mas") else "")
    valores = {"lista": lista, **{k: mes_en_palabras(params[k]) for k in ("desde", "hasta") if k in params}}
    for k, v in valores.items():
        plantilla = plantilla.replace("{{" + k + "}}", v)
    return plantilla


@pytest.mark.parametrize("falta", [["2026-03"], ["2026-01", "2026-02", "2026-03", "2026-05"],
                                   ["2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-07"]])
def test_los_textos_con_meses_dicen_en_es_json_lo_mismo_que_el_servidor(falta):
    es = _locale("es")
    for r in (loyalty.aca_va_faltan_meses_vip(falta), loyalty.aca_va_faltan_meses_loyalty(falta, "2025-05", "2025-10")):
        assert r["aca_va_clave"] in CON_PARAMETROS and r["aca_va_clave"].startswith(PREFIJO)
        assert r["aca_va_params"]["meses"] == falta[:4] and r["aca_va_params"]["mas"] == (len(falta) > 4)
        assert _como_la_pantalla_en_castellano(_buscar(es, r["aca_va_clave"]), r["aca_va_params"]) == r["aca_va"]
        assert r["aca_va"] not in CLAVES and con_claves(r) == r          # con_claves no le pisa el código
    # Y en inglés y portugués, la plantilla está traducida y lleva los mismos huecos.
    for idioma in ("en", "pt"):
        for c in CON_PARAMETROS:
            x, original = _buscar(_locale(idioma), c), _buscar(es, c)
            assert x != original and all((h in x) == (h in original) for h in ("{{lista}}", "{{desde}}", "{{hasta}}"))


def test_es_json_dice_lo_mismo_que_el_servidor():
    es = _locale("es")
    distintos = [c for texto, c in CLAVES.items() if _buscar(es, c) != texto]
    assert not distintos, distintos
    # Ni en inglés ni en portugués queda el castellano sin traducir.
    for idioma in ("en", "pt"):
        arbol = _locale(idioma)
        iguales = [c for texto, c in CLAVES.items() if _buscar(arbol, c) == texto]
        assert not iguales, (idioma, iguales)


def test_cada_texto_tiene_un_solo_codigo_y_entran_los_de_la_lista():
    assert len(set(CLAVES.values())) == len(CLAVES) == len(vip_textos._TEXTOS)
    # La regla del peso con IVA va junta, como la arma tienda.peso().
    assert CLAVES[tienda.REGLA_PESO + " " + tienda.REGLA_IVA] == PREFIJO + "reglaPesoConIva"
    assert CLAVES[tienda.ACA_VA_TIENDA] == PREFIJO + "acaVa.tienda"
    assert sum(c.startswith(PREFIJO + "acaVa.pieza.") for c in CLAVES.values()) == 7   # Salesforce va con sinSalesforce


def test_con_claves_agrega_el_codigo_en_listas_y_dicts_anidados():
    original = {
        "aca_va": tienda.ACA_VA_TIENDA,
        "regla": "una regla que no está",
        "otro": tienda.ACA_VA_TIENDA,                               # un campo que no es regla, aca_va ni aviso
        "piezas": [{"clave": "tienda", "aca_va": tienda.ACA_VA_TIENDA}, {"aca_va": None}, "texto suelto"],
        "tienda": {"peso": {"regla": tienda.REGLA_PESO, "regla_valor": tienda.REGLA_PESO, "aviso": tienda.REGLA_PESO}},
        "numeros": [1, 2.5, None, True],
    }
    copia = json.loads(json.dumps(original))
    r = con_claves(original)
    assert original == copia                                         # no cambia lo que vino (puede estar en un caché)
    assert r["aca_va_clave"] == PREFIJO + "acaVa.tienda"
    assert "regla_clave" not in r and "otro_clave" not in r
    assert r["piezas"][0]["aca_va_clave"] == PREFIJO + "acaVa.tienda"
    assert "aca_va_clave" not in r["piezas"][1] and r["piezas"][2] == "texto suelto"
    peso = r["tienda"]["peso"]
    assert peso["regla_clave"] == peso["regla_valor_clave"] == peso["aviso_clave"] == PREFIJO + "reglaPeso"
    assert r["numeros"] == [1, 2.5, None, True]
    # El castellano queda igual: lo siguen leyendo Valentina, el trabajo aparte y los mails.
    assert r["aca_va"] == tienda.ACA_VA_TIENDA
    for raro in (None, 3, "texto", [], {}):
        assert con_claves(raro) == raro


# Los textos fijos que se dejan afuera a propósito, con el porqué. Cualquier otra regla, «Acá va» o supuesto fijo
# de los servicios de Clientes VIP que no tenga código hace fallar la prueba de abajo.
SIN_CODIGO_A_PROPOSITO = {
    "clientes_vip_tienda.REGLA_IVA",            # nunca va sola: va pegada a REGLA_PESO (reglaPesoConIva)
    "vip_etapa6.seleccion.ACA_VA_P",            # plantilla con {h} y {ventana}: los textos con números, a la noche
    "clientes_vip.REGLAS_DE_SEGMENTO",          # lista de reglas de segmento: queda para la noche (pedido #43)
    "clientes_vip_acciones.AVISO_SUPERPUESTA",  # la pantalla no lo muestra: usa clientesVip.acciones.aviso.superpuesta
    "clientes_vip_filtro.AVISO_DE_ESTADO",      # se arma «Ojo: » + texto en una lista de avisos: va a la noche
}


def _textos_fijos_de_los_servicios():
    """Cada constante REGLA*, REGLAS*, SUPUESTO*, ACA_VA* y AVISO* de los servicios de Clientes VIP: (nombre, texto)."""
    import importlib
    import re

    base = Path(__file__).resolve().parents[1] / "app" / "services"
    archivos = [*base.glob("clientes_vip*.py"), *(base / "vip_resumenes").glob("*.py"), *(base / "vip_etapa6").glob("*.py")]
    for archivo in sorted(archivos):
        modulo = ".".join(archivo.relative_to(base.parent.parent).with_suffix("").parts)
        corto = modulo.removeprefix("app.services.")
        for nombre, valor in vars(importlib.import_module(modulo)).items():
            if not re.match(r"^(REGLA|REGLAS|SUPUESTO|ACA_VA|AVISO)", nombre):
                continue
            if f"{corto}.{nombre}" in SIN_CODIGO_A_PROPOSITO:
                continue
            if isinstance(valor, str):
                yield f"{corto}.{nombre}", valor
            elif isinstance(valor, dict):
                for k, x in valor.items():
                    assert isinstance(x, str), (corto, nombre, k)
                    yield f"{corto}.{nombre}[{k}]", x
            else:
                raise AssertionError(f"{corto}.{nombre}: no es texto ni dict de textos; sumalo a SIN_CODIGO_A_PROPOSITO")


def test_ningun_texto_fijo_de_clientes_vip_queda_sin_codigo():
    faltan = [nombre for nombre, texto in _textos_fijos_de_los_servicios() if texto not in CLAVES]
    assert not faltan, f"Sin código en vip_textos.CLAVES (ni traducción): {faltan}"


def test_con_claves_suma_el_codigo_de_cada_regla_de_un_dict_reglas_y_del_supuesto():
    from app.services.vip_etapa6 import seleccion
    from app.services.vip_resumenes import dias

    r = con_claves({"reglas": {**dias.REGLAS, "otra": "no está", "nada": None}, "supuesto": seleccion.SUPUESTO})
    assert r["reglas_clave"] == {"semana": PREFIJO + "dias.semana", "dia_del_mes": PREFIJO + "dias.diaDelMes",
                                 "canal": PREFIJO + "dias.canal", "diaria": PREFIJO + "dias.diaria"}
    assert r["supuesto_clave"] == PREFIJO + "supuestoCaida" and r["reglas"]["semana"] == dias.REGLAS["semana"]
    assert "reglas_clave" not in con_claves({"reglas": {"x": "no está"}}) and con_claves({"reglas": None}) == {"reglas": None}
    # Los `aviso_*` también (aviso_pocos, en Oportunidades y Estados).
    from app.services import clientes_vip_etapa5 as e5
    assert con_claves({"x": {"aviso_pocos": e5.POCOS_TEXTO}})["x"]["aviso_pocos_clave"] == PREFIJO + "aviso.pocos"


# Los textos escritos en línea (no constantes) en `regla*`, `aca_va`, `aviso*` o `supuesto` que siguen en castellano,
# con su porqué. Lo fijo va en una constante con su código; esto es lo que queda para la noche, escrito acá. La clave
# es «archivo:campo:el principio del código» (sin el número de línea, que se corre solo).
EN_LINEA_A_PROPOSITO = {
    "clientes_vip_escenarios.py:aviso:None if not faltan else 'Falta con qué p": 'lleva meses: va a la noche',
    "clientes_vip_etapa5.py:aviso:f'{mas_de_100} clientes dan más de 100%:": 'lleva números: va a la noche',
    "clientes_vip_filtro.py:aviso_comparten:f'Los dos grupos comparten {_miles(compa": 'lleva números: va a la noche',
    'clientes_vip_otras_cargas.py:aviso:f"El archivo era la lista entera de {\' y': 'lleva nombres de datos: va a la noche',
    'clientes_vip_otras_cargas.py:regla:f"{desde_hasta(str(meta.get(\'desde\')), s': 'lleva meses: va a la noche',
    "clientes_vip_tienda.py:regla:REGLA_PESO + (' ' + REGLA_IVA if alguno_": 'ya tiene código: reglaPeso / reglaPesoConIva',
    "vip_etapa6/alertas.py:aca_va:f'Acá va: para comparar a cada cliente c": 'lleva cuántos meses hay: va a la noche',
    "vip_etapa6/loyalty.py:aca_va:f'Acá va: faltan meses de la venta VIP p": 'lleva meses: va con su código y sus params (CON_PARAMETROS)',
    "vip_etapa6/loyalty.py:aca_va:f'Acá va: faltan meses de Loyalty en los": 'lleva meses: va con su código y sus params (CON_PARAMETROS)',
    'vip_etapa6/seleccion.py:aca_va:f"{ACA_VA_REGLA} Ninguna ventana de 4 tr': 'lleva un porcentaje: va a la noche',
    'vip_etapa6/seleccion.py:aviso_ventana:f"La regla va de {mes_en_palabras(regla[': 'lleva meses: va a la noche',
    'vip_etapa6/seleccion.py:aca_va:f"Acá va: los meses de la regla (de {mes': 'lleva meses: va a la noche',
    'vip_etapa6/seleccion.py:aca_va:ACA_VA_P.format(h=h, ventana=trimestres_': 'lleva trimestres: va a la noche',
    'vip_resumenes/dias.py:aviso:None if not faltan else f"Los 12 meses s': 'lleva meses: va a la noche',
    'vip_resumenes/etapa5.py:aviso:None if len(usadas) >= reglas.MATRICES e': 'lleva números: va a la noche',
    "vip_resumenes/etapa5.py:aviso:None if con_rango else 'Sin rango: ' + (": 'lleva números: va a la noche',
}


def _literales_en_linea():
    """(clave, línea) de cada texto escrito en línea (str, f-string, o suma o condicional que los lleva) asignado a un
    campo `regla*`, `aca_va`, `aviso*` o `supuesto` de los servicios de Clientes VIP: en un dict, en `x["campo"] = …`
    o en un argumento con nombre."""
    import ast
    import re

    campo = re.compile(r"^(regla\w*|aca_va|aviso\w*|supuesto)$")

    def es_literal(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) or isinstance(n, ast.JoinedStr):
            return True
        if isinstance(n, ast.BinOp):
            return es_literal(n.left) or es_literal(n.right)
        return isinstance(n, ast.IfExp) and (es_literal(n.body) or es_literal(n.orelse))

    base = Path(__file__).resolve().parents[1] / "app" / "services"
    archivos = [*base.glob("clientes_vip*.py"), *(base / "vip_resumenes").glob("*.py"), *(base / "vip_etapa6").glob("*.py")]
    for archivo in sorted(archivos):
        for n in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
            pares = []
            if isinstance(n, ast.Dict):
                pares = [(k.value, v) for k, v in zip(n.keys, n.values) if isinstance(k, ast.Constant) and isinstance(k.value, str)]
            elif isinstance(n, ast.Assign):
                pares = [(t.slice.value, n.value) for t in n.targets if isinstance(t, ast.Subscript)
                         and isinstance(t.slice, ast.Constant) and isinstance(t.slice.value, str)]
            elif isinstance(n, ast.Call):
                pares = [(k.arg, k.value) for k in n.keywords if k.arg]
            for k, v in pares:
                if campo.match(k) and es_literal(v):
                    yield f"{archivo.relative_to(base).as_posix()}:{k}:{ast.unparse(v)[:40]}", f"{archivo.name}:{v.lineno}"


def test_ningun_texto_en_linea_queda_sin_codigo_salvo_lo_que_va_a_la_noche():
    vistos = dict(_literales_en_linea())
    sueltos = {k: linea for k, linea in vistos.items() if k not in EN_LINEA_A_PROPOSITO}
    assert not sueltos, ("Texto escrito en línea sin código: si es fijo, pasalo a una constante y sumalo a "
                         f"vip_textos.CLAVES; si lleva números o meses, a EN_LINEA_A_PROPOSITO con su porqué: {sueltos}")
    # Y la lista no guarda lo que ya no está (se arregló o cambió el código).
    assert not set(EN_LINEA_A_PROPOSITO) - set(vistos), set(EN_LINEA_A_PROPOSITO) - set(vistos)


# ---------------------------------------------------------------------------
# Con la base: una ruta de verdad, con datos inventados
# ---------------------------------------------------------------------------

URL = os.environ.get("TEST_DATABASE_URL")


@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_las_rutas_mandan_el_codigo_de_la_regla_y_del_aca_va(monkeypatch):
    from test_tablero_agencia_api import Cliente, _persona, correr
    from test_vip_etapa6_rutas import _cargar_vip, _otra_carga, _tienda_inventada

    from app.api.routes import clientes_vip as rutas
    from app.services import clientes_vip as vip
    from app.services import clientes_vip_otras_cargas as otras

    monkeypatch.setattr(rutas, "compactar_en_segundo_plano", lambda tablas, xid=None: None)
    monkeypatch.setattr(otras, "_HAY_TABLA", {"vista": False})

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Textos", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        # Sin la venta de la tienda: el «Acá va», en castellano y con su código.
        p = (await emi.get("/clientes-vip/tienda/peso")).json()
        assert p["aca_va"] == tienda.ACA_VA_TIENDA and p["aca_va_clave"] == PREFIJO + "acaVa.tienda"
        # «Qué falta»: cada pieza que falta con el código de su «Acá va».
        piezas = {x["clave"]: x for x in (await emi.get("/clientes-vip/etapa6/estado")).json()["piezas"]}
        assert piezas["tienda"]["aca_va_clave"] == PREFIJO + "acaVa.pieza.tienda"
        assert piezas["salesforce"]["aca_va_clave"] == PREFIJO + "acaVa.sinSalesforce"
        # Con la venta de la tienda con IVA: la regla del peso y la del IVA juntas, con su propio código.
        await _otra_carga(emi, "tienda", _tienda_inventada(), opciones={"con_iva": True})
        p = (await emi.get("/clientes-vip/tienda/peso")).json()
        assert p["regla"] == tienda.REGLA_PESO + " " + tienda.REGLA_IVA
        assert p["regla_clave"] == PREFIJO + "reglaPesoConIva" and "aca_va_clave" not in p
    correr(prueba)
