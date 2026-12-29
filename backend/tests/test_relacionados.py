"""Productos relacionados (Ivan, 03/12/2026, pedido de Santiago de pricing):
un producto de Tienda Inglesa con el mismo producto en las otras cadenas.

Primero el código que compara (sin base ni internet): el tamaño, la
variante, las palabras que distinguen al producto, el porcentaje, qué se
busca en las cadenas y cómo se sugiere con y sin Valentina. Los casos son
los de verdad del 03/12/2026 (la Coca-Cola de 2 L y las Bridge, SKU 34888).

Después la API con una base Postgres (TEST_DATABASE_URL; sin eso se
saltea): guardar una relación (con su código R-000123), relacionar una lista
entera, «Actualizar ahora» con su tope, revisar fotos, borrar, los permisos
y el chequeo diario del precio de Tienda. Las cadenas y la IA se reemplazan:
nada sale a internet.
"""
import asyncio
import io
import json
import os
import uuid
from collections import Counter
from datetime import datetime, timezone

import pytest

from app.services import productos_ti as ti
from app.services import relacionados as r

FOTO = "https://prod-resize.tiendainglesa.com.uy/images/large"
FEED = (
    "id;title;price;sale_price;image_link;gtin;brand\r\n"
    f'306915;"COCA-COLA Original Retornable 2 L";"UYU 142";;"{FOTO}/P306915-1.jpg?1";7730197001377;"Coca-Cola"\r\n'
    f'453094;"COCA-COLA Zero Retornable 2 L";"UYU 141";;"{FOTO}/P453094-1.jpg?1";7730197002428;"Coca-Cola"\r\n'
    f'110364;"COCA-COLA Original 2.25 L";"UYU 197";"UYU 180";"{FOTO}/P110364-1.jpg?1";7730197112967;"Coca-Cola"\r\n'
    f'34888;"Galletas Obleas Bridge Rellenas de Chocolate EL TRIGAL 140 g";"UYU 138";;"{FOTO}/P034888-1.jpg?1";7730116460131;"El Trigal"\r\n'
    f'34899;"Galleta EL TRIGAL Salvaje Chica 140 g";"UYU 131";;"{FOTO}/P034899-1.jpg?1";7730116460117;"El Trigal"\r\n'
    f'620576;"Galletas EL TRIGAL Bañaditas Chocolate 90 g";"UYU 99";;;7730116551000;"El Trigal"\r\n'
)


# En cuántos productos del catálogo de verdad aparece cada palabra (medido el
# 03/12/2026 con el feed de 52.994 productos): en un catálogo de prueba de
# seis productos todas serían «raras».
FREC = Counter({
    "azucar": 359, "banaditas": 1, "bridge": 30, "chica": 74, "chocolate": 1270, "coca": 56, "cola": 77,
    "envase": 4, "galleta": 324, "galletas": 299, "incluye": 47, "oblea": 39, "obleas": 11, "original": 214,
    "refresco": 147, "rellenas": 81, "retornable": 25, "salvaje": 9, "trigal": 58, "zero": 80,
})


@pytest.fixture(autouse=True)
def frecuencias_de_verdad(monkeypatch):
    monkeypatch.setattr(r, "frecuencias", lambda cat: FREC)


def _catalogo(feed: str = FEED) -> ti.Catalogo:
    return ti.leer_catalogo(io.StringIO(feed, newline=""), datetime(2026, 12, 3, tzinfo=timezone.utc))


# ── El tamaño y la variante ──────────────────────────────────────────────────

def test_tamanos():
    assert r.tamanos("Coca Cola 2.25 l") == {"ml": 2250}
    assert r.tamanos("Refresco Coca Cola Retornable 2Lt .") == {"ml": 2000}
    assert r.tamanos("Galleta El Trigal Bridge Chocolate Oblea 140gr") == {"g": 140}
    assert r.tamanos("Galleta El Trigal Bridge Chocolate Oblea Pack X6") == {"pack": 6}
    assert r.tamanos("Cerveza 6 x 330 ml") == {"ml": 330, "pack": 6}
    assert r.tamanos('Televisor LG 50UT7300 50"') == {}


def test_mismo_tamano():
    assert r.mismo_tamano("COCA-COLA Original Retornable 2 L", "Coca Cola 2.25 l") is False
    assert r.mismo_tamano("Galletas Obleas Bridge 140 g", "Galleta Bridge Oblea 140gr") is True
    assert r.mismo_tamano("Galletas Obleas Bridge 140 g", "Galleta Bridge Oblea Pack X6") is False
    assert r.mismo_tamano("Galletas Obleas Bridge 140 g", "Obleas chocolate bridge EL TRIGAL") is None
    assert r.mismo_tamano("Agua 1 kg", "Agua 1000 g") is True


def test_variantes():
    assert r.variantes("COCA-COLA Original Retornable 2 L") == {"retornable"}
    assert r.variantes("Cola Coca No Retornable 2 L") == set()  # la común, no la retornable
    assert r.variantes("Coca Cola Zero Azúcar Retornable 2 L") == {"zero", "retornable"}
    assert r.variantes("COCA-COLA sin Azúcar 2.25 L") == {"zero"}


def test_el_color_es_variante():
    """El mate Stanley «Rosa» de Tienda y el «Limestone» de Disco tienen el
    mismo código de barras y son otro producto (piloto del 03/12/2026)."""
    assert r.mismo_color("Mate STANLEY Rosa 236 ml", "Mate acero inoxidable Limestone STANLEY") is False
    assert r.mismo_color("Termo STANLEY Classic Color Verde 940 ml", "Termo Stanley Classic con Asa Green 940 ml") is True
    assert r.mismo_color("Termo STANLEY Classic Verde 940 ml", "Termo STANLEY Classic 940 ml") is None  # lo decide la foto
    # La marca no es un color.
    assert r.mismo_color("Grappamiel con Café ROSA NEGRA 750 ml", "Licor café 750 cc Blanco",
                         ("Rosa Negra", None)) is None
    assert r.mismo_color("Plancha BLACK+DECKER Blanca", "Plancha Black and Decker",
                         ("Black+Decker", None)) is None

    ti = {"nombre": "Mate STANLEY Rosa 236 ml", "marca": "Stanley", "barcode": "7898400000002", "precio": 1690}
    disco = {"tienda": "Disco", "nombre": "Mate acero inoxidable Limestone STANLEY 236 ml", "marca": "Stanley",
             "barcode": "7898400000002", "precio": 1690}
    p = r.puntaje(ti, disco)
    assert p["detalle"]["codigo"] is True and p["detalle"]["color"] is False
    assert p["total"] <= r.TOPE_SI_VARIANTE_DISTINTA


def test_distintivas_y_faltan():
    cat = _catalogo()
    frec = r.frecuencias(cat)
    bridge = cat.por_sku["34888"]
    assert r.distintivas(bridge.nombre, bridge.marca, frec) == ["obleas", "bridge"]
    coca = cat.por_sku["306915"]
    assert r.distintivas(coca.nombre, coca.marca, frec) == ["retornable"]
    assert r.faltan_en(["bridge", "obleas"], "Galleta El Trigal Bridge Chocolate Oblea 140gr") == []  # «oblea» vale
    assert r.faltan_en(["bridge", "obleas"], "Obleas Salvaje El Trigal 140 G") == ["bridge"]


# ── El porcentaje ────────────────────────────────────────────────────────────

def _ti(cat, sku):
    d = r.ti_como_dict(cat.por_sku[sku])
    d["distintivas"] = r.distintivas(d["nombre"], d["marca"], r.frecuencias(cat))
    return d


def test_puntaje_coca_cola_retornable():
    cat = _catalogo()
    coca = _ti(cat, "306915")
    # Ta-Ta la trae buscando el código de barras de Tienda: es esa.
    tata = r.puntaje(coca, {"tienda": "Ta-Ta", "nombre": "Coca Cola Retornable 2 L - Incluye Envase",
                            "marca": "Coca-Cola", "barcode": "1000049915", "precio": 165, "por_codigo": True})
    assert tata["total"] >= 85 and tata["detalle"]["codigo"] is True
    # El Dorado le pone un código de balanza (7771): no cuenta, ni a favor ni en contra.
    dorado = r.puntaje(coca, {"tienda": "ElDorado", "nombre": "Refresco Coca Cola Retornable 2Lt .",
                              "marca": "COCA COLA", "barcode": "7771", "precio": 165})
    assert dorado["detalle"]["codigo"] is None and dorado["total"] >= 80
    # La Zero no es la Original, aunque todo lo demás coincida.
    zero = r.puntaje(coca, {"tienda": "ElDorado", "nombre": "Refresco Coca Cola Zero Retornable 2Lt",
                            "marca": "COCA COLA", "barcode": "7730197010942", "precio": 165})
    assert zero["total"] <= r.TOPE_SI_VARIANTE_DISTINTA
    # La de plástico de Ta-Ta («No Retornable») tampoco.
    plastico = r.puntaje(coca, {"tienda": "Ta-Ta", "nombre": "Cola Coca No Retornable 2 L", "marca": "Coca-Cola",
                                "precio": 120})
    assert plastico["total"] <= r.TOPE_SI_VARIANTE_DISTINTA
    # Ni la de 2,25 L de FarmaShop.
    farma = r.puntaje(coca, {"tienda": "FarmaShop", "nombre": "Coca Cola 2.25 l", "precio": 216})
    assert farma["total"] <= r.TOPE_SI_TAMANO_DISTINTO and farma["detalle"]["tamano"] is False


def test_puntaje_bridge_y_el_codigo_que_no_alcanza():
    cat = _catalogo()
    bridge = _ti(cat, "34888")
    dorado = r.puntaje(bridge, {"tienda": "ElDorado", "nombre": "Galleta El Trigal Bridge Chocolate Oblea 140gr",
                                "marca": "EL TRIGAL", "barcode": "7730116460131", "precio": 143})
    assert dorado["total"] >= 90
    salvaje = r.puntaje(bridge, {"tienda": "Ta-Ta", "nombre": "Obleas Salvaje El Trigal 140 G", "marca": "El Trigal",
                                 "precio": 123})
    assert salvaje["total"] <= r.TOPE_SI_FALTA_PALABRA and salvaje["detalle"]["faltan"] == ["bridge"]
    # El mismo código de barras con otro tamaño: un código genérico no alcanza.
    generico = r.puntaje(bridge, {"tienda": "ElDorado", "nombre": "Galleta El Trigal Bridge Pack X6",
                                  "marca": "EL TRIGAL", "barcode": "7730116460131", "precio": 779})
    assert generico["detalle"]["codigo"] is True and generico["total"] <= r.TOPE_SI_TAMANO_DISTINTO
    # El código propio de Ta-Ta no se compara.
    assert r._codigo_comparable({"tienda": "Ta-Ta", "barcode": "7730116460131"}) is None


def test_consultas():
    cat = _catalogo()
    frec = r.frecuencias(cat)
    bridge = cat.por_sku["34888"]
    consultas = r.consultas_para(bridge.nombre, bridge.marca, frec)
    assert "el trigal bridge" in consultas
    assert all(c.startswith("el trigal") or c.startswith("galletas") for c in consultas)
    coca = cat.por_sku["306915"]
    assert r.consultas_para(coca.nombre, coca.marca, frec)[0] == "coca cola retornable"
    # Un electrodoméstico se busca por su modelo.
    assert r.consultas_para("Televisor LG Smart 50UT7300PSA UHD", "LG") == ["50UT7300PSA", "LG 50UT7300PSA"]


def test_una_marca_propia_se_busca_por_lo_que_es():
    """La auditoría del 14/12/2026: buscar «tienda inglesa obleas» en otra cadena queda en sus
    informes y dice quién busca. Una marca propia se busca sin la marca (y sin su código, que es de
    Tienda en GS1)."""
    for nombre, marca in [("Obleas Rellenas Tienda Inglesa Chocolate 100 g", "TIENDA INGLESA"),
                          ("Selected Tienda Inglesa Aceite de Oliva 500 ml", "Selected Tienda Inglesa"),
                          ("Servilletas Tienda Casa 100 u", "TIENDA CASA"),
                          ("Televisor Tienda Inglesa 32HD100", "Tienda Inglesa")]:
        consultas = r.consultas_para(nombre, marca)
        assert consultas, nombre
        for c in consultas:
            assert "tienda" not in c.lower() and "inglesa" not in c.lower(), (nombre, c)
    assert r.es_marca_propia("Selected Tienda Inglesa") and not r.es_marca_propia("El Trigal")
    assert r.sin_lo_nuestro("galletas tienda inglesa obleas") == "galletas obleas"


def test_agrupar_sigue_la_sucursal_de_referencia_y_gdu_por_su_numero():
    """Ivan, 03/12/2026: UNA sucursal de referencia fija de Montevideo por
    cadena (la lista la puede cambiar). Si no está cargado ahí, sin precio,
    nunca el de otra sucursal. Las cadenas sin sucursales, como siempre."""
    def disco(precio, suc):
        return ("bridge", {"tienda": "Disco", "nombre": "Obleas bridge", "sku": "744131", "precio": precio,
                           "sucursal_id": suc, "url": f"https://www.disco.com.uy/product/p/744131?sc={suc}"})

    filas = [
        disco(150, "109"), disco(143, "107"), disco(143, "102"), disco(145, "101"),
        ("bridge", {"tienda": "Devoto", "nombre": "Obleas bridge", "sku": "744131", "precio": 149,
                    "sucursal_id": "3009", "url": "https://www.devoto.com.uy/product/p/744131?sc=3009"}),
        ("bridge", {"tienda": "Ta-Ta", "nombre": "Galletas Bridge", "sku": "751", "precio": 115,
                    "sucursal_id": "tatauymontevideo"}),
        ("bridge", {"tienda": "FarmaShop", "nombre": "Bridge", "sku": "9", "precio": 120}),
    ]
    grupos = r.agrupar(filas)
    d = grupos[("Disco", "744131")]
    assert d["precio"] == 145 and d["sucursal_id"] == "101" and d["sucursales"] == 4
    assert d["termino"] == "744131"  # el chequeo diario lo pide directo por su número
    devoto = grupos[("Devoto", "744131")]
    assert devoto["precio"] is None and devoto["sucursal_id"] == "3001"
    assert devoto["sucursal_nombre"] == "Devoto Fresh Market Malvín" and devoto["url"].endswith("?sc=3001")
    assert grupos[("Ta-Ta", "751")]["termino"] == "bridge" and grupos[("Ta-Ta", "751")]["precio"] == 115
    assert grupos[("FarmaShop", "9")]["precio"] == 120
    # La lista eligió otra sucursal para Disco: esa.
    otra = r.agrupar(filas, {"Disco": "107"})[("Disco", "744131")]
    assert (otra["precio"], otra["sucursal_id"]) == (143, "107")


def test_el_selector_de_gdu_muestra_solo_donde_esta_cargado(monkeypatch):
    """El select de la tarjeta (mirar otra sucursal, sin guardar): solo las
    sucursales donde está cargado, con su precio; en GDU, un solo pedido."""
    from app.services import precio_por_sucursal as pps

    pps._cache.clear()
    pedidos = []

    def gdu(tienda, sku, nombre, en_dolares):
        pedidos.append(sku)
        for suc in pps.sucursales_de(tienda):
            esta = suc["id"] in ("101", "109")
            pps._guardar((tienda, sku, suc["id"]), {"precio": 139.0, "precio_lista": None, "moneda": "UYU",
                                                   "sucursal_id": suc["id"], "sucursal_nombre": suc["nombre"]}
                         if esta else None)

    monkeypatch.setattr(pps, "_gdu", gdu)
    lista = pps.disponibles(tienda="Disco", sku="744131", nombre="Obleas bridge", termino="744131")
    assert sorted(x["id"] for x in lista) == ["101", "109"] and pedidos == ["744131"]
    assert {x["precio"] for x in lista} == {139.0} and lista[0]["nombre"]
    pps._cache.clear()


# ── Buscar gemelos (cadenas e IA de mentira) ─────────────────────────────────

TATA_COCA = {"tienda": "Ta-Ta", "nombre": "Coca Cola Retornable 2 L - Incluye Envase", "precio": 165,
             "precio_lista": None, "sku": "6087", "barcode": "1000049915", "marca": "Coca-Cola", "moneda": "UYU",
             "url": "https://www.tata.com.uy/coca-cola-retornable-2-l-incluye-envase-1000049915-6087/p",
             "sucursal_id": "tatauymontevideo", "sucursal_nombre": "Montevideo", "tienda_real": None}
TATA_ZERO = {**TATA_COCA, "nombre": "Coca Cola Zero Azúcar Retornable 2 L - Incluye Envase", "sku": "6086",
             "url": "https://www.tata.com.uy/coca-cola-zero-6086/p"}
DORADO_COCA = {"tienda": "ElDorado", "nombre": "Refresco Coca Cola Retornable 2Lt .", "precio": 165,
               "precio_lista": 170, "sku": "27540", "barcode": "7771", "marca": "COCA COLA", "moneda": "UYU",
               "url": "https://www.eldorado.com.uy/refresco-coca-cola-retornable-2lt/p",
               "sucursal_id": "eldoradouy2099", "sucursal_nombre": "Montevideo", "tienda_real": None}


def _buscador(por_termino: dict, lento: set = frozenset(), llamadas: list | None = None):
    async def buscar(termino, cadena):
        if llamadas is not None:
            llamadas.append((termino, cadena))
        if cadena in lento:
            await asyncio.sleep(5)
        return [dict(x) for x in por_termino.get((termino, cadena), [])]
    return buscar


@pytest.fixture
def sin_internet(monkeypatch):
    """Las fotos y Valentina, de mentira."""
    preguntas = []

    async def foto(url, sku=None, nombre=None):
        return f"https://fotos.prueba/{sku}.jpg"

    async def miniatura(url, agente=None):
        return b"jpeg" if url else None

    monkeypatch.setattr(r, "foto_de_publicacion", foto)
    monkeypatch.setattr(r, "miniatura_de", miniatura)
    monkeypatch.setattr(r, "_cache_miniaturas", r.OrderedDict())
    monkeypatch.setattr(r, "_cache_pantalla", r.OrderedDict())
    monkeypatch.setattr(r, "_achicar_para_pantalla", lambda jpeg: b"chica:" + jpeg)
    return preguntas


def _valentina(monkeypatch, preguntas, respuesta):
    async def preguntar(bloques, max_tokens):
        preguntas.append(bloques)
        texto = respuesta(bloques) if callable(respuesta) else respuesta
        return texto, 1000, 200
    monkeypatch.setattr(r, "_preguntar_a_valentina", preguntar)


def _mira_como_valentina(bloques):
    """Dice que es el mismo todo lo que no es Zero; la foto de El Dorado es otra."""
    salida = []
    for t in (b["text"] for b in bloques if b["type"] == "text"):
        if t[:3].rstrip(". ").isdigit():
            n = int(t.split(".")[0])
            salida.append({"n": n, "mismo": "Zero" not in t,
                           "foto": "distinta" if "ElDorado" in t else "igual", "por_que": None})
    return json.dumps({"resultados": salida})


def test_gemelos_con_valentina(monkeypatch, sin_internet):
    cat = _catalogo()
    coca = cat.por_sku["306915"]
    buscar = _buscador({
        ("7730197001377", "Ta-Ta"): [TATA_COCA],
        ("coca cola retornable", "Ta-Ta"): [TATA_COCA, TATA_ZERO],
        ("coca cola retornable", "ElDorado"): [DORADO_COCA],
    })
    _valentina(monkeypatch, sin_internet, _mira_como_valentina)
    res = asyncio.run(r.buscar_gemelos(coca, ["Ta-Ta", "ElDorado", "GDU"], usar_ia=True, cat=cat, buscar=buscar))
    assert res["ia"] == "usada" and len(sin_internet) == 1
    sugeridos = {c["tienda"]: c for c in res["candidatos"] if c["sugerido"]}
    assert set(sugeridos) == {"Ta-Ta", "ElDorado"}
    assert sugeridos["Ta-Ta"]["sku"] == "6087" and sugeridos["Ta-Ta"]["como"] == "codigo"
    assert sugeridos["ElDorado"]["foto"] == "distinta" and sugeridos["ElDorado"]["imagen"]
    assert res["sin_encontrar"] == ["GDU"]
    zero = next(c for c in res["candidatos"] if c["sku"] == "6086")
    assert zero["ia"] is False and not zero["sugerido"]


def test_gemelos_sin_valentina_y_una_cadena_que_no_contesta(monkeypatch, sin_internet):
    cat = _catalogo()
    coca = cat.por_sku["306915"]
    buscar = _buscador({("coca cola retornable", "Ta-Ta"): [TATA_COCA, TATA_ZERO],
                        ("7730197001377", "Ta-Ta"): [TATA_COCA]}, lento={"FarmaShop"})
    _valentina(monkeypatch, sin_internet, "no se llama")
    res = asyncio.run(r.buscar_gemelos(coca, ["Ta-Ta", "FarmaShop"], usar_ia=False, cat=cat, buscar=buscar,
                                       tope_segundos=0.2))
    assert res["ia"] == "sin_permiso" and sin_internet == []
    assert res["sin_tiempo"] == ["FarmaShop"]
    sugeridos = [c for c in res["candidatos"] if c["sugerido"]]
    assert [c["sku"] for c in sugeridos] == ["6087"]  # el de más puntaje, y la Zero no



def test_una_cadena_caida_no_es_que_no_lo_tenga(monkeypatch, sin_internet):
    """Si la cadena da error (caída, bloqueo), va con las que no contestaron,
    no con las que «no lo tienen»."""
    from app.services.scraper.live_search import FallaDeCadena

    cat = _catalogo()
    coca = cat.por_sku["306915"]

    async def buscar(termino, cadena):
        if cadena == "GDU":
            raise FallaDeCadena("bloqueo", "403")
        return [TATA_COCA] if cadena == "Ta-Ta" else []

    _valentina(monkeypatch, sin_internet, "no se llama")
    res = asyncio.run(r.buscar_gemelos(coca, ["Ta-Ta", "GDU", "ElDorado"], usar_ia=False, cat=cat, buscar=buscar))
    assert res["sin_tiempo"] == ["GDU"]
    assert res["sin_encontrar"] == ["ElDorado"]
    # Ivan, 29/12/2026: con su porqué, para que la pantalla diga «no deja entrar al servidor» y no
    # «no contestaron».
    assert [(c["cadena"], c["tipo"]) for c in res["no_respondieron"]] == [("GDU", "bloqueo")]
    assert res["no_respondieron"][0]["frase"] == "Disco, Devoto y Géant no deja entrar al servidor de la plataforma"

def test_un_codigo_generico_no_se_cree(monkeypatch, sin_internet):
    """Si buscando el código de barras una cadena trae dos productos
    distintos, el código ahí es genérico: ninguno queda «por código»."""
    cat = _catalogo()
    coca = cat.por_sku["306915"]
    buscar = _buscador({("7730197001377", "Ta-Ta"): [TATA_COCA, TATA_ZERO]})
    res = asyncio.run(r.buscar_gemelos(coca, ["Ta-Ta"], usar_ia=False, cat=cat, buscar=buscar))
    assert all(c["detalle"]["codigo"] is None for c in res["candidatos"])


def test_si_valentina_contesta_mal_queda_el_porcentaje(monkeypatch, sin_internet):
    cat = _catalogo()
    buscar = _buscador({("coca cola retornable", "Ta-Ta"): [TATA_COCA]})
    _valentina(monkeypatch, sin_internet, "esto no es JSON")
    res = asyncio.run(r.buscar_gemelos(cat.por_sku["306915"], ["Ta-Ta"], usar_ia=True, cat=cat, buscar=buscar))
    assert res["ia"] == "fallo"
    assert [c["sku"] for c in res["candidatos"] if c["sugerido"]] == ["6087"]


def test_incluir_el_de_la_competencia_aunque_la_busqueda_no_lo_traiga(sin_internet):
    cat = _catalogo()
    res = asyncio.run(r.buscar_gemelos(cat.por_sku["306915"], ["Ta-Ta"], usar_ia=False, cat=cat,
                                       buscar=_buscador({}), incluir={**DORADO_COCA, "termino": "coca cola"}))
    assert [c["tienda"] for c in res["candidatos"]] == ["ElDorado"]


# ── El de Tienda para uno de otra cadena ─────────────────────────────────────

def test_opciones_ti_y_eleccion_sin_ia():
    cat = _catalogo()
    dorado_bridge = {"tienda": "ElDorado", "nombre": "Galleta El Trigal Bridge Chocolate Oblea 140gr",
                     "marca": "EL TRIGAL", "barcode": "7730116460131", "precio": 143}
    opciones = r.opciones_ti(cat, dorado_bridge)
    assert opciones[0][0].sku == "34888"
    assert r._seguro_sin_ia(opciones)  # mismo código, tamaño y marca
    assert r.elegir_ti_sin_ia(opciones).sku == "34888"
    # La Salvaje (otra galleta de la marca, mismo tamaño) queda atrás: la
    # tiene que descartar Valentina, o la persona.
    salvaje = next(pt for p, pt in opciones if p.sku == "34899")
    assert salvaje["total"] < opciones[0][1]["total"] - 8


def test_elegir_ti_con_valentina(monkeypatch, sin_internet):
    cat = _catalogo()
    _valentina(monkeypatch, sin_internet, '{"elegidos": {"1": 1, "2": null}}')
    p1 = {"tienda": "Ta-Ta", "nombre": "Coca Cola Retornable 2 L", "precio": 165}
    p2 = {"tienda": "Ta-Ta", "nombre": "Algo que no está", "precio": 10}
    skus, usage = asyncio.run(r.elegir_ti_con_valentina(
        [p1, p2], [[cat.por_sku["306915"], cat.por_sku["453094"]], [cat.por_sku["34888"]]],
    ))
    assert skus == ["306915", None] and usage[0]["input_tokens"] == 1000


# ── La API, con una base de verdad ───────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    import httpx
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.audit_log import AuditLog
    from app.models.ficha_cadena import FichaCadena
    from app.models.notificacion import Notificacion
    from app.models.relacion import Relacion
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from app.models.watchlist_share import WatchlistShare
    from app.services import watchlist_service
    from app.services.scraper.adapters import ProductRecord

API = "/api/v1"


class Datos:
    pass


class Cliente:
    def __init__(self, http, usuario):
        self.http = http
        self.headers = {"Authorization": f"Bearer {create_access_token(usuario.id)}"}

    async def get(self, ruta, **kw):
        return await self.http.get(API + ruta, headers=self.headers, **kw)

    async def post(self, ruta, **kw):
        return await self.http.post(API + ruta, headers=self.headers, **kw)

    async def delete(self, ruta, **kw):
        return await self.http.delete(API + ruta, headers=self.headers, **kw)

    async def put(self, ruta, **kw):
        return await self.http.put(API + ruta, headers=self.headers, **kw)


async def _sembrar(s) -> Datos:
    d = Datos()
    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(timezone.utc)
    clave = hash_password("Clave-de-prueba-1")

    def persona(nombre, permisos):
        u = User(email=f"{nombre}.{sufijo}@prueba-relacionados.test", full_name=nombre, hashed_password=clave,
                 permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                 must_change_password=False, password_changed_at=ahora)
        s.add(u)
        return u

    d.santi = persona("santiago", ["precios.listas", "precios.search", "ai.precios"])
    d.sin_ia = persona("sinia", ["precios.listas"])
    d.sin_listas = persona("sinlistas", ["precios.search", "ai.precios"])
    d.admin = persona("admin", ["platform.admin", "precios.listas"])
    # Lo de Tienda (14/12/2026): el catálogo y la ficha entera, con su permiso aparte.
    d.de_tienda = persona("detienda", ["precios.listas", "precios.productos_ti"])
    await s.flush()
    # Una lista de monitoreo de Santiago con productos de otras cadenas.
    d.monitoreo = Watchlist(user_id=d.santi.id, nombre="Gaseosas", fecha_inicio=ahora.date())
    s.add(d.monitoreo)
    await s.flush()
    for p in (TATA_COCA, DORADO_COCA, {**TATA_COCA, "nombre": "Galletas Bridge Oblea El Trigal 140 G",
                                        "sku": "999", "barcode": None, "precio": 140,
                                        "url": "https://www.tata.com.uy/bridge-999/p"}):
        s.add(WatchlistItem(watchlist_id=d.monitoreo.id, tienda=p["tienda"], sku=p["sku"], nombre=p["nombre"],
                            termino_busqueda="coca cola", url=p["url"], precio_actual=p["precio"], moneda="UYU",
                            sucursal_id=p["sucursal_id"], barcode=p["barcode"]))
    await s.flush()
    return d


def correr(prueba):
    asyncio.run(_correr(prueba))


async def _correr(prueba):
    engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    conn = await engine.connect()
    trans = await conn.begin()
    Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")

    async def get_db_de_prueba():
        async with Sesion() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    app.dependency_overrides[get_db] = get_db_de_prueba
    limite_antes = limiter.enabled
    limiter.enabled = False
    catalogo_antes = ti._catalogo
    ti._catalogo = _catalogo()
    ti._catalogo.cargado_en = ti._reloj()
    try:
        async with Sesion() as s:
            d = await _sembrar(s)
            await s.commit()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            d.http = http
            d.Sesion = Sesion
            await prueba(d)
    finally:
        ti._catalogo = catalogo_antes
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


@pytest.fixture
def cadenas_de_mentira(monkeypatch, sin_internet):
    llamadas = []
    monkeypatch.setattr(r, "buscar_en_una", _buscador({
        ("7730197001377", "Ta-Ta"): [TATA_COCA],
        ("coca cola retornable", "Ta-Ta"): [TATA_COCA, TATA_ZERO],
        ("coca cola retornable", "ElDorado"): [DORADO_COCA],
    }, llamadas=llamadas))
    _valentina(monkeypatch, sin_internet, _mira_como_valentina)
    return llamadas


@con_base
def test_buscar_y_guardar_una_relacion(cadenas_de_mentira, sin_internet):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        res = await santi.post("/relacionados/gemelos", json={"ti_sku": "306915", "cadenas": ["Ta-Ta", "ElDorado"]})
        assert res.status_code == 200, res.text
        datos = res.json()
        assert datos["ti"]["sku"] == "306915" and datos["ia"] == "usada"
        elegidos = [c for c in datos["candidatos"] if c["sugerido"]]
        assert {c["tienda"] for c in elegidos} == {"Ta-Ta", "ElDorado"}

        res = await santi.post("/relacionados", json={"ti_sku": "306915", "nueva_lista": "Productos relacionados",
                                                      "productos": elegidos})
        assert res.status_code == 201, res.text
        guardado = res.json()
        codigo = guardado["relacion"]["codigo"]
        assert codigo == f"R-{guardado['relacion']['id']:06d}"
        assert len(guardado["items"]) == 2 and all(it["relacion_id"] for it in guardado["items"])
        dorado = next(it for it in guardado["items"] if it["tienda"] == "ElDorado")
        assert dorado["precio_lista"] == 170 and dorado["coincidencia"] >= 80

        # Guardarlo de nuevo no duplica nada.
        res = await santi.post("/relacionados", json={"ti_sku": "306915", "watchlist_id": guardado["watchlist_id"],
                                                      "productos": elegidos})
        assert res.status_code == 201 and res.json()["relacion"]["codigo"] == codigo
        assert len(res.json()["items"]) == 2

        listas = (await santi.get("/watchlist")).json()
        relacionada = next(l for l in listas if l["id"] == guardado["watchlist_id"])
        assert relacionada["tipo"] == "relacionada"
        assert [x["codigo"] for x in relacionada["relaciones"]] == [codigo]
        assert relacionada["relaciones"][0]["ti_precio"] == 142
        assert next(l for l in listas if l["id"] == d.monitoreo.id)["tipo"] == "monitoreo"

        async with d.Sesion() as s:
            historial = (await s.execute(
                select(func.count()).select_from(WatchlistPrecioHistorial)
                .join(WatchlistItem, WatchlistItem.id == WatchlistPrecioHistorial.watchlist_item_id)
                .where(WatchlistItem.watchlist_id == guardado["watchlist_id"])
            )).scalar()
        assert historial == 2  # el precio del día en que se relacionó
    correr(prueba)


@con_base
def test_sin_valentina_no_se_le_pregunta(cadenas_de_mentira, sin_internet):
    async def prueba(d):
        res = await Cliente(d.http, d.sin_ia).post("/relacionados/gemelos", json={"ti_sku": "306915",
                                                                                  "cadenas": ["Ta-Ta"]})
        assert res.status_code == 200 and res.json()["ia"] == "sin_permiso"
        assert sin_internet == []
        res = await Cliente(d.http, d.sin_ia).post("/relacionados/1/fotos")
        assert res.status_code == 403
    correr(prueba)


@con_base
def test_permisos_y_links(cadenas_de_mentira):
    async def prueba(d):
        res = await Cliente(d.http, d.sin_listas).post("/relacionados/gemelos", json={"ti_sku": "306915"})
        assert res.status_code == 403
        santi = Cliente(d.http, d.santi)
        malo = {**TATA_COCA, "url": "javascript:alert(1)"}
        res = await santi.post("/relacionados", json={"ti_sku": "306915", "nueva_lista": "X", "productos": [malo]})
        assert res.status_code == 422
        res = await santi.post("/relacionados/gemelos", json={"ti_sku": "no-existe"})
        assert res.status_code == 404
        # La lista de otro no se toca.
        res = await Cliente(d.http, d.sin_ia).post("/relacionados", json={
            "ti_sku": "306915", "watchlist_id": d.monitoreo.id, "productos": [TATA_COCA]})
        assert res.status_code == 404
    correr(prueba)


def test_propuestas_por_producto():
    """El archivo de la corrida masiva (propuestas.jsonl), como los productos
    que guarda el botón: las líneas que no se pueden leer se cuentan."""
    texto = "\n".join([
        json.dumps({"ti_sku": "306915", "cadena": "Ta-Ta", "id_cadena": 6087, "nombre": "Coca", "precio": 165,
                    "url": "https://x/p", "sucursal_id": "1", "como": "revisar", "foto": "sin_foto"}),
        json.dumps({"ti_sku": "306915", "cadena": "Disco", "id_cadena": "1", "nombre": "Coca", "precio": 160,
                    "url": "https://y/p"}),
        "no es json", json.dumps({"cadena": "Disco"}), json.dumps(["lista"]), "",
    ])
    por_sku, malas = r.propuestas_por_producto(texto)
    assert malas == 3
    assert [(x["tienda"], x["sku"], x["como"], x["moneda"]) for x in por_sku["306915"]] == [
        ("Ta-Ta", "6087", "revisar", "UYU"), ("Disco", "1", None, "UYU")]


def test_pares_a_quitar():
    """Las líneas «quitar» (08/12/2026): los pares que una revisión con las
    fotos dijo que están mal. No son propuestas ni líneas malas."""
    texto = "\n".join([
        json.dumps({"ti_sku": "590175", "cadena": "Disco", "id_cadena": 235723, "quitar": True}),
        json.dumps({"ti_sku": "590175", "cadena": "Geant", "id_cadena": "235723", "quitar": True}),
        json.dumps({"ti_sku": " 34888 ", "cadena": "Ta-Ta", "id_cadena": "9", "quitar": True}),
        json.dumps({"ti_sku": "34888", "cadena": "Ta-Ta", "id_cadena": "10", "quitar": "si"}),   # no es true: propuesta
        json.dumps({"ti_sku": "1", "cadena": "Ta-Ta", "quitar": True}),                          # sin número: nada
        "no es json", "",
    ])
    assert r.pares_a_quitar(texto) == {"590175": {("Disco", "235723"), ("Geant", "235723")}, "34888": {("Ta-Ta", "9")}}
    por_sku, malas = r.propuestas_por_producto(texto)
    assert malas == 1 and [x["sku"] for x in por_sku["34888"]] == ["10"] and "590175" not in por_sku


def test_la_cantidad_del_surtido_en_el_archivo():
    """La cantidad de cada producto de Tienda en el surtido de la lista
    (08/12/2026): un número mayor que 0 y hasta 1000, con punto o con coma.
    Si viene en varias líneas del mismo SKU, vale la primera válida."""
    assert [r.cantidad_valida(v) for v in (2, 1.5, "3", " 1,5 ", 1000)] == [2, 1.5, 3, 1.5, 1000]
    malas = (None, 0, -1, 1001, "dos", "", True, float("nan"), float("inf"), [2])
    assert [r.cantidad_valida(v) for v in malas] == [None] * len(malas)
    texto = "\n".join(json.dumps(x) for x in [
        {"ti_sku": "306915", "cadena": "Ta-Ta", "id_cadena": 1, "nombre": "Coca", "url": "https://x/p", "cantidad": 0},
        {"ti_sku": "306915", "cadena": "Disco", "id_cadena": 2, "nombre": "Coca", "url": "https://y/p", "cantidad": "3"},
        {"ti_sku": "306915", "cadena": "ElDorado", "id_cadena": 3, "nombre": "Coca", "url": "https://z/p", "cantidad": 5},
        {"ti_sku": "34888", "cadena": "Ta-Ta", "id_cadena": 4, "nombre": "Bridge", "url": "https://x/b"},
    ])
    por_sku, malas_lineas = r.propuestas_por_producto(texto)
    assert malas_lineas == 0
    assert [x["cantidad"] for x in por_sku["306915"]] == [None, 3, 5]
    assert r.cantidad_de(por_sku["306915"]) == 3 and r.cantidad_de(por_sku["34888"]) is None


@con_base
def test_cargar_relaciones_desde_archivo(sin_internet):
    """«Cargar relaciones (archivo)»: las propuestas de la corrida masiva a
    la lista «Piloto relacionados», con la función del botón. Solo admin."""
    def linea(**kw):
        base = {"ti_sku": "306915", "ti_nombre": "COCA-COLA Original Retornable 2 L", "grupo": "Ta-Ta",
                "cadena": "Ta-Ta", "id_cadena": TATA_COCA["sku"], "url": TATA_COCA["url"],
                "nombre": TATA_COCA["nombre"], "marca": TATA_COCA["marca"], "barcode": None, "precio": 150,
                "precio_lista": None, "moneda": "UYU", "sucursal_id": "tatauymontevideo",
                "sucursal_nombre": "Montevideo", "coincidencia": 92, "mismo_codigo": False, "como": "ia",
                "foto": "igual", "imagen": "https://tatauy.vtexassets.com/arquivos/ids/1/coca.jpg", "por_que": None}
        return json.dumps({**base, **kw}, ensure_ascii=False)

    archivo = "\n".join([
        linea(),
        linea(cadena="ElDorado", grupo="ElDorado", id_cadena="27540", url=DORADO_COCA["url"],
              nombre=DORADO_COCA["nombre"], precio=165, como="revisar", foto="sin_foto", imagen=None),
        linea(ti_sku="34888", ti_nombre="Galletas Obleas Bridge", cadena="Disco", grupo="GDU", id_cadena="100",
              url="https://www.disco.com.uy/product/p/100?sc=101", marca="EL TRIGAL", precio=None,
              sucursal_id="101", sucursal_nombre="Disco Fresh Market Scoseria",
              nombre="Galleta El Trigal Bridge Chocolate Oblea 140gr"),
        linea(ti_sku="no-existe"),
        linea(cadena="Pigalle", url="javascript:alert(1)"),
        "esto no es json",
    ]) + "\n"
    archivos = {"archivo": ("propuestas.jsonl", archivo.encode("utf-8"), "application/json")}

    async def prueba(d):
        res = await Cliente(d.http, d.santi).post("/relacionados/cargar-archivo", files=archivos)
        assert res.status_code == 403
        admin = Cliente(d.http, d.admin)
        res = await admin.post("/relacionados/cargar-archivo", files=archivos)
        assert res.status_code == 201, res.text
        cargado = res.json()
        assert cargado["lista_nombre"] == "Piloto relacionados"
        assert (cargado["relaciones"], cargado["productos"], cargado["para_revisar"]) == (2, 3, 1)
        assert cargado["no_estan"] == ["no-existe"] and cargado["invalidas"] == 2
        # Cargarlo de nuevo no duplica nada.
        res = await admin.post("/relacionados/cargar-archivo", files=archivos)
        assert res.status_code == 201 and res.json()["watchlist_id"] == cargado["watchlist_id"]
        async with d.Sesion() as s:
            items = (await s.execute(
                select(WatchlistItem).where(WatchlistItem.watchlist_id == cargado["watchlist_id"]))).scalars().all()
            relaciones = (await s.execute(
                select(Relacion).where(Relacion.watchlist_id == cargado["watchlist_id"]))).scalars().all()
            lista = await s.get(Watchlist, cargado["watchlist_id"])
        assert len(relaciones) == 2 and lista.tipo == "relacionada"
        assert sorted((it.tienda, it.como) for it in items) == [("Disco", "ia"), ("ElDorado", "revisar"), ("Ta-Ta", "ia")]
        assert all(it.relacion_id for it in items)
        # No está cargado en la sucursal de referencia de Disco: la relación
        # queda, sin precio y sin historial todavía.
        disco = next(it for it in items if it.tienda == "Disco")
        assert disco.precio_actual is None and disco.sucursal_nombre == "Disco Fresh Market Scoseria"
        async with d.Sesion() as s:
            historial = (await s.execute(select(WatchlistPrecioHistorial.watchlist_item_id).where(
                WatchlistPrecioHistorial.watchlist_item_id.in_([it.id for it in items])))).scalars().all()
        assert disco.id not in historial and len(set(historial)) == 2
        # A quien cargó le llega a la campanita cuántas quedaron para revisar y en qué lista.
        async with d.Sesion() as s:
            avisos = (await s.execute(select(Notificacion).where(
                Notificacion.user_id == d.admin.id, Notificacion.origen_tipo == r.ORIGEN_PARA_REVISAR))).scalars().all()
        assert len(avisos) == 2 and avisos[0].origen_ref == str(cargado["watchlist_id"])
        assert "«Piloto relacionados»: 1 relación quedó para revisar" in avisos[0].mensaje
        res = await admin.post("/relacionados/cargar-archivo", files={"archivo": ("x.jsonl", b"hola\n", "text/plain")})
        assert res.status_code == 400

        # Las líneas «quitar» (08/12/2026): una revisión con las fotos dijo que
        # esos pares están mal. Salen de la lista y de la ficha; si el producto
        # de Tienda se queda sin pares, su relación se borra.
        async with d.Sesion() as s:
            ficha = {(f.ti_sku, f.grupo) for f in (await s.execute(select(FichaCadena))).scalars().all()}
        assert {("306915", "Ta-Ta"), ("34888", "GDU")} <= ficha
        quitar = "\n".join(json.dumps(x) for x in [
            {"ti_sku": "306915", "cadena": "Ta-Ta", "id_cadena": TATA_COCA["sku"], "quitar": True},
            {"ti_sku": "34888", "cadena": "Disco", "id_cadena": 100, "quitar": True},
            {"ti_sku": "306915", "cadena": "Ta-Ta", "id_cadena": "otro", "quitar": True},   # no está: nada
        ]) + "\n"
        res = await admin.post("/relacionados/cargar-archivo",
                               files={"archivo": ("quitar.jsonl", quitar.encode("utf-8"), "application/json")})
        assert res.status_code == 201, res.text
        assert (res.json()["quitados"], res.json()["relaciones"], res.json()["invalidas"]) == (2, 0, 0)
        async with d.Sesion() as s:
            items = (await s.execute(
                select(WatchlistItem).where(WatchlistItem.watchlist_id == cargado["watchlist_id"]))).scalars().all()
            relaciones = (await s.execute(
                select(Relacion).where(Relacion.watchlist_id == cargado["watchlist_id"]))).scalars().all()
            ficha = {(f.ti_sku, f.grupo) for f in (await s.execute(select(FichaCadena))).scalars().all()}
        assert [(it.tienda, it.como) for it in items] == [("ElDorado", "revisar")]
        assert [rel.ti_sku for rel in relaciones] == ["306915"]   # la de las galletas se quedó sin pares
        assert ("306915", "Ta-Ta") not in ficha and ("34888", "GDU") not in ficha
        # Volver a cargar las propuestas y las líneas «quitar» juntas: el «quitar» manda.
        res = await admin.post("/relacionados/cargar-archivo", files={"archivo": (
            "todo.jsonl", (archivo + quitar).encode("utf-8"), "application/json")})
        assert res.status_code == 201 and res.json()["quitados"] == 2
        async with d.Sesion() as s:
            items = (await s.execute(
                select(WatchlistItem).where(WatchlistItem.watchlist_id == cargado["watchlist_id"]))).scalars().all()
        assert [it.tienda for it in items] == ["ElDorado"]
    correr(prueba)


@con_base
def test_el_archivo_trae_la_cantidad_del_surtido(sin_internet):
    """«Cargar relaciones (archivo)» con la cantidad de cada producto de Tienda
    en el surtido (Ivan, 08/12/2026): la primera válida de las líneas que se
    cargan de ese SKU. Sin cantidad, la relación nueva va con 1 y la que ya
    estaba queda como estaba. Un SKU con todas sus líneas malas no deja una
    relación vacía."""
    def linea(**kw):
        base = {"ti_sku": "306915", "cadena": "Ta-Ta", "id_cadena": TATA_COCA["sku"], "url": TATA_COCA["url"],
                "nombre": TATA_COCA["nombre"], "precio": 150, "moneda": "UYU", "sucursal_id": "tatauymontevideo",
                "sucursal_nombre": "Montevideo", "como": "ia"}
        return json.dumps({**base, **kw}, ensure_ascii=False)

    def archivo(*lineas):
        return {"archivo": ("propuestas.jsonl", ("\n".join(lineas) + "\n").encode("utf-8"), "application/json")}

    dorado = {"cadena": "ElDorado", "id_cadena": "27540", "url": DORADO_COCA["url"], "nombre": DORADO_COCA["nombre"],
              "sucursal_id": "eldoradouy2099"}
    bridge = {"ti_sku": "34888", "id_cadena": "999", "url": "https://www.tata.com.uy/bridge-999/p",
              "nombre": "Galletas Bridge Oblea El Trigal 140 G"}

    async def prueba(d):
        admin = Cliente(d.http, d.admin)
        res = await admin.post("/relacionados/cargar-archivo", files=archivo(
            linea(cantidad=0),                                  # no sirve: vale la que sigue
            linea(**dorado, cantidad="1,5"),
            linea(cadena="Pigalle", url="javascript:alert(1)", cantidad=9),   # línea mala: no cuenta
            linea(**bridge),
            linea(ti_sku="34899", url="javascript:alert(1)", cantidad=2),     # todas malas: nada
        ))
        assert res.status_code == 201, res.text
        cargado = res.json()
        assert (cargado["relaciones"], cargado["invalidas"]) == (2, 2)

        async def cantidades():
            async with d.Sesion() as s:
                return {rel.ti_sku: rel.cantidad for rel in (await s.execute(
                    select(Relacion).where(Relacion.watchlist_id == cargado["watchlist_id"]))).scalars().all()}

        assert await cantidades() == {"306915": 1.5, "34888": 1}
        listas = (await admin.get("/watchlist")).json()
        relaciones = next(l for l in listas if l["id"] == cargado["watchlist_id"])["relaciones"]
        assert {x["ti_sku"]: x["cantidad"] for x in relaciones} == {"306915": 1.5, "34888": 1}
        # Otra carga: la que trae cantidad la cambia; la que no, la deja.
        res = await admin.post("/relacionados/cargar-archivo", files=archivo(linea(**bridge, cantidad=4), linea()))
        assert res.status_code == 201, res.text
        assert await cantidades() == {"306915": 1.5, "34888": 4}
    correr(prueba)


def test_el_chequeo_marca_lo_que_no_esta_cargado_en_su_sucursal(monkeypatch):
    """Ivan, 03/12/2026: si un día el producto no aparece en su sucursal de
    referencia pero sigue en la cadena, queda sin precio («No está cargado en
    esta sucursal»): no es un error, no se borra, no se avisa y nunca se cae
    a otra sucursal. Cuando vuelve, vuelve su precio, sin aviso."""
    from types import SimpleNamespace

    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial as Historial
    from app.services import watchlist_service as ws
    from app.services.scraper.adapters import ProductRecord

    def fila(sucursal, precio, sku="9"):
        return ProductRecord(tienda="Disco", url="https://www.disco.com.uy/q/p", nombre="Queso Old Amsterdam",
                             precio=precio, sku=sku, sucursal_id=sucursal)

    filas = [fila("102", 500), fila("3001", 510)]
    monkeypatch.setitem(ws._BUSCAR_POR_CADENA, "Disco", lambda termino: filas)
    item = SimpleNamespace(id=7, watchlist_id=1, tienda="Disco", termino_busqueda="queso old amsterdam",
                           sucursal_id="101", sku="9", nombre="Queso Old Amsterdam", precio_actual=480.0,
                           precio_lista=470.0, moneda="UYU", ultimo_chequeo=None)
    assert asyncio.run(ws.chequear_item(item)) == ws.NO_CARGADO
    # Si no aparece en ninguna sucursal, es «no se encontró»: se deja el último precio.
    assert asyncio.run(ws.chequear_item(SimpleNamespace(**{**vars(item), "sku": "10"}))) is None

    agregados = []
    db = SimpleNamespace(add=agregados.append)
    asyncio.run(ws.aplicar_chequeo(db, item, ws.NO_CARGADO))
    assert item.precio_actual is None and item.precio_lista is None and item.ultimo_chequeo
    assert agregados == []  # ni historial ni aviso

    filas.append(fila("101", 490))
    vuelve = asyncio.run(ws.chequear_item(item))
    assert vuelve.sucursal_id == "101" and vuelve.precio == 490
    asyncio.run(ws.aplicar_chequeo(db, item, vuelve))
    assert item.precio_actual == 490
    assert [type(a) for a in agregados] == [Historial] and agregados[0].precio == 490


@con_base
def test_cambiar_la_sucursal_de_referencia_de_una_lista(cadenas_de_mentira, sin_internet, monkeypatch):
    """Ivan, 03/12/2026: la sucursal fija de Montevideo se puede cambiar por
    lista. Todos los productos de esa cadena pasan a la nueva con su precio;
    no es un cambio de precio (sin aviso, sin «antes»); el que no está
    cargado ahí queda sin precio; los nuevos toman la de la lista."""
    from app.services import precio_por_sucursal as pps

    cargados = {("6087", "tatauycanelones"): 158, ("6087", "tatauymontevideo"): 160,
                ("6090", "tatauycanelones"): 199}
    pedidos = []

    def precio_en(*, tienda, sku, nombre, termino, sucursal_id, moneda="UYU"):
        pedidos.append((tienda, sku, sucursal_id))
        if tienda == "ElDorado":
            raise RuntimeError("El Dorado no contesta")
        precio = cargados.get((sku, sucursal_id))
        return {"precio": precio, "precio_lista": 170, "moneda": "UYU"} if precio else None

    monkeypatch.setattr(pps, "precio_en_sucursal", precio_en)

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        coca = (await santi.post("/relacionados", json={
            "ti_sku": "306915", "nueva_lista": "Relacionados", "productos": [TATA_COCA, DORADO_COCA]})).json()
        lid = coca["watchlist_id"]
        zero = await santi.post("/relacionados", json={"ti_sku": "453094", "watchlist_id": lid, "productos": [TATA_ZERO]})
        assert zero.status_code == 201 and pedidos == []  # ya estaban en la de Montevideo

        res = await santi.put(f"/relacionados/lista/{lid}/sucursal-referencia",
                              json={"tienda": "Ta-Ta", "sucursal_id": "tatauycanelones"})
        assert res.status_code == 200, res.text
        cambio = res.json()
        assert (cambio["movidos"], cambio["sin_cargar"], cambio["sucursal_nombre"]) == (2, 1, "Canelones")
        assert cambio["sucursales_referencia"]["Ta-Ta"] == "tatauycanelones"
        assert cambio["sucursales_referencia"]["Disco"] == "101"

        listas = (await santi.get("/watchlist")).json()
        lista = next(x for x in listas if x["id"] == lid)
        assert lista["sucursales_referencia"]["Ta-Ta"] == "tatauycanelones"
        items = {it["sku"]: it for it in lista["items"]}
        assert (items["6087"]["sucursal_id"], items["6087"]["precio_actual"]) == ("tatauycanelones", 158)
        assert items["6087"]["antes"] is None  # 165 era de otra sucursal: no es una baja
        assert items["6086"]["precio_actual"] is None  # «No está cargado en esta sucursal»
        assert items["27540"]["sucursal_id"] == "eldoradouy2099"  # las otras cadenas, igual
        async with d.Sesion() as s:
            avisos = (await s.execute(select(func.count()).select_from(Notificacion)
                                      .where(Notificacion.user_id == d.santi.id))).scalar()
            historial = (await s.execute(select(WatchlistPrecioHistorial.precio, WatchlistPrecioHistorial.sucursal_id)
                                         .where(WatchlistPrecioHistorial.watchlist_item_id == items["6087"]["id"])
                                         .order_by(WatchlistPrecioHistorial.id))).all()
        assert avisos == 0
        assert [tuple(h) for h in historial] == [(165, "tatauymontevideo"), (158, "tatauycanelones")]

        # Un producto nuevo de esa lista toma la sucursal de la lista.
        nuevo = {**TATA_COCA, "nombre": "Coca Cola 2.25 L", "sku": "6090", "url": "https://www.tata.com.uy/coca-6090/p"}
        res = await santi.post("/relacionados", json={"ti_sku": "110364", "watchlist_id": lid, "productos": [nuevo]})
        assert res.status_code == 201, res.text
        it = res.json()["items"][0]
        assert (it["sucursal_id"], it["sucursal_nombre"], it["precio_actual"]) == ("tatauycanelones", "Canelones", 199)

        # El select de la tarjeta: solo donde está cargado, con su precio.
        res = await santi.get(f"/relacionados/items/{items['6087']['id']}/sucursales")
        assert res.status_code == 200, res.text
        assert sorted((x["id"], x["precio"]) for x in res.json()["sucursales"]) == [
            ("tatauycanelones", 158), ("tatauymontevideo", 160)]

        # Si la cadena no contesta, no cambia nada.
        res = await santi.put(f"/relacionados/lista/{lid}/sucursal-referencia",
                              json={"tienda": "ElDorado", "sucursal_id": "eldoradouy770"})
        assert res.status_code == 502
        async with d.Sesion() as s:
            dorado = await s.get(WatchlistItem, items["27540"]["id"])
            l = await s.get(Watchlist, lid)
        assert dorado.sucursal_id == "eldoradouy2099" and "ElDorado" not in (l.sucursales_referencia or {})
        # Una sucursal que no es de la cadena, o una lista ajena: no.
        res = await santi.put(f"/relacionados/lista/{lid}/sucursal-referencia",
                              json={"tienda": "Ta-Ta", "sucursal_id": "101"})
        assert res.status_code == 400
        res = await Cliente(d.http, d.sin_ia).put(f"/relacionados/lista/{lid}/sucursal-referencia",
                                                  json={"tienda": "Ta-Ta", "sucursal_id": "tatauymontevideo"})
        assert res.status_code == 404
    correr(prueba)


@con_base
def test_el_de_tienda_para_uno_de_otra_cadena(sin_internet, monkeypatch):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        # Mismo código, tamaño y marca: sin preguntarle a nadie.
        res = await santi.post("/relacionados/ti-para", json={"producto": {
            "tienda": "ElDorado", "nombre": "Galleta El Trigal Bridge Chocolate Oblea 140gr", "marca": "EL TRIGAL",
            "barcode": "7730116460131", "precio": 143, "url": "https://www.eldorado.com.uy/bridge/p"}})
        assert res.status_code == 200, res.text
        assert res.json()["elegido"]["sku"] == "34888" and res.json()["como"] == "codigo"
        assert sin_internet == []
        # Sin código: elige Valentina.
        _valentina(monkeypatch, sin_internet, '{"elegidos": {"1": 1}}')
        res = await santi.post("/relacionados/ti-para", json={"producto": DORADO_COCA})
        assert res.json()["ia"] == "usada" and res.json()["elegido"]["sku"] == res.json()["opciones"][0]["sku"]
        res = await santi.get("/relacionados/ti-buscar", params={"q": "bridge"})
        assert [p["sku"] for p in res.json()["items"]] == ["34888"]
    correr(prueba)


@con_base
def test_relacionar_la_lista_entera(sin_internet, monkeypatch):
    def respuesta(bloques):
        texto = bloques[0]["text"]
        # Producto 1 y 2 (las Coca-Cola): la opción 1; el 3 (Bridge): la opción 1.
        numeros = [ln.split(":")[0].split()[-1] for ln in texto.splitlines() if ln.startswith("Producto ")]
        return json.dumps({"elegidos": {n: 1 for n in numeros}})

    _valentina(monkeypatch, sin_internet, respuesta)

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        res = await santi.post(f"/relacionados/lista/{d.monitoreo.id}")
        assert res.status_code == 200, res.text
        datos = res.json()
        assert datos["relacionados"] == 3 and datos["cantidad_sin_par"] == 0
        lista = (await santi.get(f"/watchlist/{d.monitoreo.id}")).json()
        assert lista["tipo"] == "relacionada"
        skus = {x["ti_sku"] for x in lista["relaciones"]}
        assert "34888" in skus and len(lista["relaciones"]) == len(datos["relaciones"])
        assert all(it["relacion_id"] for it in lista["items"])
        # Una segunda vez no hay nada suelto: no se le pregunta a Valentina.
        antes = len(sin_internet)
        res = await santi.post(f"/relacionados/lista/{d.monitoreo.id}")
        assert res.json()["relacionados"] == 0 and len(sin_internet) == antes
        # Otro no puede relacionar la lista de Santiago.
        assert (await Cliente(d.http, d.sin_ia).post(f"/relacionados/lista/{d.monitoreo.id}")).status_code == 404
    correr(prueba)


@con_base
def test_actualizar_ahora_con_tope_fotos_compartir_y_borrar(cadenas_de_mentira, sin_internet, monkeypatch):
    chequeos = []

    async def chequear(item):
        chequeos.append(item.id)
        return ProductRecord(tienda=item.tienda, url=item.url, nombre=item.nombre, precio=item.precio_actual - 10,
                             precio_lista=item.precio_actual, sku=item.sku, sucursal_id=item.sucursal_id)

    monkeypatch.setattr(watchlist_service, "chequear_item", chequear)

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        guardado = (await santi.post("/relacionados", json={
            "ti_sku": "306915", "nueva_lista": "Relacionados", "productos": [TATA_COCA, DORADO_COCA]})).json()
        rid = guardado["relacion"]["id"]

        res = await santi.post(f"/relacionados/{rid}/actualizar")
        assert res.status_code == 200, res.text
        datos = res.json()
        assert datos["al_dia"] is False and len(chequeos) == 2
        tata = next(it for it in datos["items"] if it["tienda"] == "Ta-Ta")
        assert tata["precio_actual"] == 155 and tata["precio_lista"] == 165
        assert tata["antes"]["precio"] == 165  # de cuánto a cuánto
        async with d.Sesion() as s:
            avisos = (await s.execute(select(func.count()).select_from(Notificacion)
                                      .where(Notificacion.user_id == d.santi.id))).scalar()
        assert avisos == 2

        # Con tope: recién chequeados, no se vuelve a buscar.
        res = await santi.post(f"/relacionados/{rid}/actualizar")
        assert res.json()["al_dia"] is True and len(chequeos) == 2

        # Las fotos: Valentina marca la que es otra.
        _valentina(monkeypatch, sin_internet, '{"resultados": [{"n": 1, "mismo": true, "foto": "distinta", '
                                              '"por_que": "envase viejo"}, {"n": 2, "mismo": true, "foto": "igual"}]}')
        res = await santi.post(f"/relacionados/{rid}/fotos")
        assert res.status_code == 200, res.text
        fotos = {it["tienda"]: it["foto_distinta"] for it in res.json()["items"]}
        assert fotos == {"Ta-Ta": True, "ElDorado": False}

        # Compartida: el colaborador la ve y la actualiza, pero no la borra ni revisa fotos.
        async with d.Sesion() as s:
            s.add(WatchlistShare(watchlist_id=guardado["watchlist_id"], user_id=d.sin_ia.id))
            await s.commit()
        colaborador = Cliente(d.http, d.sin_ia)
        assert (await colaborador.post(f"/relacionados/{rid}/actualizar")).status_code == 200
        assert (await colaborador.delete(f"/relacionados/{rid}")).status_code == 404

        assert (await santi.delete(f"/relacionados/{rid}")).status_code == 204
        async with d.Sesion() as s:
            assert (await s.get(Relacion, rid)) is None
            quedan = (await s.execute(select(func.count()).select_from(WatchlistItem)
                                      .where(WatchlistItem.watchlist_id == guardado["watchlist_id"]))).scalar()
        assert quedan == 0
    correr(prueba)


@con_base
def test_la_cantidad_de_cada_producto_en_el_surtido(sin_internet):
    """«¿Dónde conviene comprar esta lista?» (Ivan, 08/12/2026): cada producto
    de Tienda lleva cuántas unidades van en el surtido (1 si nadie la
    cambió). La cambia solo quien es dueño, con la lista activa, y queda en el
    registro; con quien está compartida la ve."""
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        guardado = (await santi.post("/relacionados", json={
            "ti_sku": "306915", "nueva_lista": "Surtido", "productos": [TATA_COCA, DORADO_COCA]})).json()
        rid, lista_id, codigo = guardado["relacion"]["id"], guardado["watchlist_id"], guardado["relacion"]["codigo"]
        assert guardado["relacion"]["cantidad"] == 1

        res = await santi.put(f"/relacionados/{rid}/cantidad", json={"cantidad": 2.5})
        assert res.status_code == 200, res.text
        assert res.json() == {"watchlist_id": lista_id, "relacion_id": rid, "cantidad": 2.5}
        listas = (await santi.get("/watchlist")).json()
        assert next(l for l in listas if l["id"] == lista_id)["relaciones"][0]["cantidad"] == 2.5
        # Volver a guardar la relación (sumar cadenas) no la toca.
        res = await santi.post("/relacionados", json={"ti_sku": "306915", "watchlist_id": lista_id,
                                                      "productos": [TATA_COCA]})
        assert res.status_code == 201 and res.json()["relacion"]["cantidad"] == 2.5
        for mala in ({"cantidad": 0}, {"cantidad": -1}, {"cantidad": 1001}, {"cantidad": "dos"}, {}):
            assert (await santi.put(f"/relacionados/{rid}/cantidad", json=mala)).status_code == 422, mala
        async with d.Sesion() as s:
            registro = (await s.execute(select(AuditLog).where(
                AuditLog.user_id == d.santi.id, AuditLog.action == "precios.relacionados"))).scalars().all()
        assert any((a.details or {}).get("cantidad_relacion") == codigo and a.details["cantidad"] == 2.5
                   and a.details["antes"] == 1 for a in registro)

        # Compartida: el colaborador la ve, pero no la cambia; otro, ni eso.
        async with d.Sesion() as s:
            s.add(WatchlistShare(watchlist_id=lista_id, user_id=d.sin_ia.id))
            await s.commit()
        colaborador = Cliente(d.http, d.sin_ia)
        assert (await colaborador.put(f"/relacionados/{rid}/cantidad", json={"cantidad": 3})).status_code == 404
        compartida = next(l for l in (await colaborador.get("/watchlist")).json() if l["id"] == lista_id)
        assert compartida["relaciones"][0]["cantidad"] == 2.5
        assert (await Cliente(d.http, d.admin).put(f"/relacionados/{rid}/cantidad", json={"cantidad": 3})).status_code == 404

        # Finalizada, ya no se cambia.
        async with d.Sesion() as s:
            (await s.get(Watchlist, lista_id)).estado = "finalizada"
            await s.commit()
        assert (await santi.put(f"/relacionados/{rid}/cantidad", json={"cantidad": 3})).status_code == 400
    correr(prueba)


@con_base
def test_la_foto_de_otra_cadena_pasa_achicada(sin_internet):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        res = await santi.get("/relacionados/foto", params={"url": "https://fotos.prueba/1.jpg"})
        # La de la pantalla: la chiquita, y el navegador la guarda una semana.
        assert res.status_code == 200 and res.headers["content-type"] == "image/jpeg" and res.content == b"chica:jpeg"
        assert res.headers["cache-control"] == "private, max-age=604800"
        assert (await santi.get("/relacionados/foto", params={"url": "javascript:alert(1)//x"})).status_code == 400
        assert (await Cliente(d.http, d.sin_listas).get(
            "/relacionados/foto", params={"url": "https://fotos.prueba/1.jpg"})).status_code == 403
    correr(prueba)


def test_miniatura_de_verdad():
    """Pillow: una foto cualquiera sale JPEG de LADO_MINIATURA; lo que no es
    una imagen, no sale."""
    from PIL import Image

    original = io.BytesIO()
    Image.new("RGBA", (1200, 600), (200, 30, 30, 255)).save(original, format="PNG")
    jpeg = r._miniatura(original.getvalue())
    assert jpeg[:3] == b"\xff\xd8\xff"
    assert Image.open(io.BytesIO(jpeg)).size == (r.LADO_MINIATURA, r.LADO_MINIATURA // 2)
    assert r._miniatura(b"<html>no soy una foto</html>") is None


@con_base
def test_la_foto_queda_guardada_para_siempre(sin_internet, monkeypatch):
    """Ivan, 03/12/2026: «guardalas, que queden ahí siempre, no las borres».
    La primera vez se baja y se guarda; después sale de la base aunque el
    servidor se haya reiniciado (memoria vacía), sin volver a bajarla."""
    from app.models.foto_de_cadena import FotoDeCadena

    bajadas = []

    async def miniatura(url, agente=None):
        bajadas.append(url)
        return b"jpeg"

    monkeypatch.setattr(r, "miniatura_de", miniatura)
    url = "https://fotos.prueba/guardada.jpg"

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        async with d.Sesion() as s:  # es la foto de un producto de la lista
            item = (await s.execute(select(WatchlistItem).where(WatchlistItem.watchlist_id == d.monitoreo.id))).scalars().first()
            item.imagen = url
            await s.commit()
        assert (await santi.get("/relacionados/foto", params={"url": url})).content == b"chica:jpeg"
        async with d.Sesion() as s:
            fila = await s.get(FotoDeCadena, r.clave_de_foto(url))
            assert (fila.url, fila.jpeg, fila.tamano) == (url, b"chica:jpeg", len(b"chica:jpeg"))
        r._cache_pantalla.clear()
        r._cache_miniaturas.clear()
        assert (await santi.get("/relacionados/foto", params={"url": url})).content == b"chica:jpeg"
        assert bajadas == [url]
    correr(prueba)


@con_base
def test_la_foto_de_un_link_que_no_esta_en_ninguna_lista_se_ve_pero_no_se_guarda(sin_internet, monkeypatch):
    """Revisión de seguridad, 03/12/2026: si no, cualquiera con acceso a las
    listas podía llenar la base mandando links inventados."""
    from app.models.foto_de_cadena import FotoDeCadena

    async def miniatura(url, agente=None):
        return b"jpeg"

    monkeypatch.setattr(r, "miniatura_de", miniatura)
    url = "https://fotos.prueba/inventada-" + uuid.uuid4().hex + ".jpg"

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        assert (await santi.get("/relacionados/foto", params={"url": url})).content == b"chica:jpeg"
        async with d.Sesion() as s:
            assert await s.get(FotoDeCadena, r.clave_de_foto(url)) is None
    correr(prueba)


def test_una_foto_gigante_no_se_abre():
    """Un PNG chico que declara 13.000 × 13.000 píxeles tiraba el servidor al
    convertirlo (revisión de seguridad, 03/12/2026)."""
    from PIL import Image

    salida = io.BytesIO()
    Image.new("1", (5_000, 5_000)).save(salida, format="PNG")  # 25 Mpx, pocos KB
    assert len(salida.getvalue()) < 200_000
    assert r._miniatura(salida.getvalue()) is None
    normal = io.BytesIO()
    Image.new("RGB", (800, 800), "red").save(normal, format="PNG")
    assert r._miniatura(normal.getvalue()) is not None


@con_base
def test_si_la_base_esta_llena_la_foto_se_ve_igual_y_no_se_guarda(sin_internet, monkeypatch):
    from app.models.foto_de_cadena import FotoDeCadena
    from app.services import espacio

    async def sin_lugar(db, bytes_nuevos):
        return False

    monkeypatch.setattr(espacio, "hay_lugar", sin_lugar)
    url = "https://fotos.prueba/sin-lugar.jpg"

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        assert (await santi.get("/relacionados/foto", params={"url": url})).content == b"chica:jpeg"
        async with d.Sesion() as s:
            assert await s.get(FotoDeCadena, r.clave_de_foto(url)) is None
    correr(prueba)


def test_la_foto_de_gdu_sale_de_los_datos_del_producto():
    """GDU deja el og:image vacío y pone la foto en el JSON-LD, con el «+»
    escrito «&#x2B;» (página real de Disco, 03/12/2026, recortada)."""
    pagina = (
        '<meta property="og:image" /><div>...</div>'
        '<script type="application/ld&#x2B;json">{"@context":"https://schema.org","@type":"Product",'
        '"name":"Protector diario KOTEX protecci\u00F3n 60 un.","image":'
        '"https://gdu-multimedia.azurewebsites.net/api/gdu/multimedia/87e2430f/content?type=foto.jpg",'
        '"sku":"621523","gtin":"07794626011412","brand":"KOTEX"}</script>'
    )
    assert r._OG_IMAGE.search(pagina) is None
    assert r._foto_de_jsonld(pagina, "621523") == "https://gdu-multimedia.azurewebsites.net/api/gdu/multimedia/87e2430f/content?type=foto.jpg"
    assert r._foto_de_jsonld(pagina) is not None
    assert r._foto_de_jsonld(pagina, "999999") is None  # otro producto: no sirve
    con_lista = '<script type="application/ld+json">[{"@type":"Product","image":["https://x.prueba/a.jpg"]}]</script>'
    assert r._foto_de_jsonld(con_lista) == "https://x.prueba/a.jpg"
    assert r._foto_de_jsonld('<script type="application/ld+json">{roto</script>') is None


def test_la_foto_de_la_pantalla_pesa_poco():
    """Ivan, 03/12/2026: «que las fotos no pesen nada». De la de 384 px (la de
    Valentina) sale una de 128 px que pesa unos pocos KB."""
    from PIL import Image

    original = io.BytesIO()
    Image.effect_noise((1200, 600), 60).convert("RGB").save(original, format="PNG")
    grande = r._miniatura(original.getvalue())
    chica = r._achicar_para_pantalla(grande)
    assert chica[:3] == b"\xff\xd8\xff"
    assert Image.open(io.BytesIO(chica)).size == (r.LADO_PANTALLA, r.LADO_PANTALLA // 2)
    assert len(chica) < len(grande) / 3 and len(chica) < 8_000
    assert r._achicar_para_pantalla(b"no soy una foto") is None


@con_base
def test_el_chequeo_diario_pone_al_dia_el_precio_de_tienda(cadenas_de_mentira):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        guardado = (await santi.post("/relacionados", json={
            "ti_sku": "306915", "nueva_lista": "Relacionados", "productos": [TATA_COCA]})).json()
        # Mañana el feed trae otro precio.
        ti._catalogo = _catalogo(FEED.replace('"UYU 142";;', '"UYU 150";"UYU 129";'))
        ti._catalogo.cargado_en = ti._reloj()
        async with d.Sesion() as s:
            assert await r.poner_al_dia_ti(s) >= 1
            rel = await s.get(Relacion, guardado["relacion"]["id"])
            assert (rel.ti_precio, rel.ti_oferta) == (150, 129) and rel.ultimo_chequeo is not None
    correr(prueba)


def test_cuanto_esperar_despues_de_un_429():
    assert r._espera_429("3") == 3
    assert r._espera_429("120") == 8
    assert r._espera_429("0") == 1
    assert r._espera_429(None) == 5
    assert r._espera_429("Wed, 21 Oct 2026 07:28:00 GMT") == 5


def test_si_cambian_los_octogonos_la_foto_es_otra(monkeypatch, sin_internet):
    """Valentina dice «igual» pero cuenta octógonos distintos: una de las dos
    fotos es vieja (la de Tienda, sin el rotulado)."""
    respuesta = json.dumps({"octogonos_tienda": 0, "resultados": [
        {"n": 1, "mismo": True, "foto": "igual", "octogonos": 2},
        {"n": 2, "mismo": True, "foto": "igual", "octogonos": 0},
        {"n": 3, "mismo": True, "foto": "igual", "octogonos": 3},
    ]})
    _valentina(monkeypatch, sin_internet, respuesta)
    ti = {"nombre": "Bridge 140 g", "marca": "El Trigal", "precio": 138}
    candidatos = [{"tienda": t, "nombre": "Bridge 140 g", "precio": 143} for t in ("Disco", "ElDorado", "Ta-Ta")]
    veredictos, _ = asyncio.run(r.mirar_con_valentina(ti, b"ti", candidatos, [b"gdu", b"ed", None]))
    assert veredictos[0]["foto"] == "distinta" and "octógonos" in veredictos[0]["por_que"]
    assert veredictos[1]["foto"] == "igual"
    assert veredictos[2]["foto"] == "igual"  # sin foto, lo que contó no vale


def test_las_dos_fotos_van_en_una():
    from PIL import Image

    def jpeg(ancho, alto, color):
        salida = io.BytesIO()
        Image.new("RGB", (ancho, alto), color).save(salida, format="JPEG")
        return salida.getvalue()

    junta = r._lado_a_lado(jpeg(384, 256, "red"), jpeg(200, 384, "blue"))
    img = Image.open(io.BytesIO(junta))
    assert img.size == (384 + 8 + 200, 384)
    assert img.getpixel((10, 192))[0] > 200 and img.getpixel((500, 192))[2] > 200
    assert r._lado_a_lado(b"no es foto", jpeg(10, 10, "red")) is None
