"""Los precios en dólares, como los muestra cada sitio (Ivan, 07/12/2026: «es
necesario al 100 % que eso funcione bien. Si no, el scrapper no es un
scrapper, es una mentira»).

Ta-Ta, El Dorado, CoverCompany y GDU dan en pesos lo que su página muestra en
dólares, y la página lo divide por SU cotización. Los números son reales, del
07/12/2026, comparados con la página de cada producto. Sin red ni base: las
cotizaciones se ponen a mano (conftest corta internet).
"""
import asyncio
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.services import watchlist_service as ws
from app.services.scraper import cotizaciones
from app.services.scraper import eldorado_rest as eldorado
from app.services.scraper import gdu_rest as gdu
from app.services.scraper import live_search as ls
from app.services.scraper import por_codigo as pc
from app.services.scraper import tata_graphql as tata


def _con_cotizacion(monkeypatch, **por_sitio):
    pedidos = []

    def lector(sitio, valor):
        def leer():
            pedidos.append(sitio)
            if isinstance(valor, Exception):
                raise valor
            return valor
        return leer

    lectores = dict(cotizaciones.LECTORES)
    lectores.update({s.replace("_", "-") if s == "Ta_Ta" else s: lector(s, v) for s, v in por_sitio.items()})
    monkeypatch.setattr(cotizaciones, "LECTORES", lectores)
    cotizaciones.olvidar()
    return pedidos


# ── La cotización de cada sitio ──────────────────────────────────────────────

def test_la_cotizacion_se_pide_una_vez_y_queda_guardada(monkeypatch):
    pedidos = _con_cotizacion(monkeypatch, Ta_Ta=41.0)
    assert cotizaciones.tasa("Ta-Ta") == 41.0
    assert cotizaciones.tasa("Ta-Ta") == 41.0
    assert pedidos == ["Ta_Ta"]
    # Si después el sitio no contesta (otro proceso, sin memoria): la última que dio.
    _con_cotizacion(monkeypatch, Ta_Ta=RuntimeError("caído"))
    assert cotizaciones.tasa("Ta-Ta") == 41.0


def test_sin_cotizacion_nunca_se_inventa_una(monkeypatch):
    _con_cotizacion(monkeypatch, ElDorado=RuntimeError("caído"))
    assert cotizaciones.tasa("ElDorado") is None
    _con_cotizacion(monkeypatch, ElDorado=4123.0)   # leída mal (centésimos sin dividir)
    assert cotizaciones.tasa("ElDorado") is None


def test_los_lectores_de_cada_sitio(monkeypatch):
    """Lo que publica cada página: Ta-Ta su servicio, El Dorado el archivo del
    tema (en centésimos) y CoverCompany la configuración del tema."""
    respuestas = {
        "https://www.tata.com.uy/api/getUsdRates": {"value": "41"},
        "https://www.eldorado.com.uy/files/productPriceCustomCurrencyConfig-master.json":
            {"master": {"promotionsConfig": [], "dollarQuote": 4123}},
        "https://covercompany.com.uy/": "<script>window.FoxTheme.settings = {\n    usdExchangeRate: 41.0,\n}</script>",
    }

    class Resp:
        def __init__(self, datos):
            self.datos = datos
            self.text = datos if isinstance(datos, str) else json.dumps(datos)

        def raise_for_status(self):
            pass

        def json(self):
            return self.datos

    monkeypatch.setattr(cotizaciones.requests, "get", lambda url, **kw: Resp(respuestas[url]))
    assert cotizaciones._leer_tata() == 41.0
    assert cotizaciones._leer_eldorado() == 41.23
    assert cotizaciones._leer_covercompany() == 41.0


# ── Ta-Ta ───────────────────────────────────────────────────────────────────

def _nodo_tata(precio, lista, multimoneda):
    return {"name": "Heladera Midea Inverter Frío Seco 281 L Negro", "sku": "173147", "slug": "heladera-173147",
            "hasMulticurrencyPrice": multimoneda,
            "offers": {"lowPrice": precio, "offers": [{"price": precio, "listPrice": lista}]}}


def test_ta_ta_muestra_en_dolares_lo_que_tiene_multimoneda(monkeypatch):
    _con_cotizacion(monkeypatch, Ta_Ta=41.0)
    d = tata._parse_node(_nodo_tata(22099, 24559, True))
    assert (d["precio"], d["precio_lista"], d["moneda"]) == (539.0, 599.0, "USD")   # la página: USD 539, antes 599
    d = tata._parse_node(_nodo_tata(111, 111, False))                               # una yerba, en pesos
    assert (d["precio"], d["moneda"]) == (111, "UYU")


def test_ta_ta_sin_cotizacion_queda_en_pesos(monkeypatch):
    d = tata._parse_node(_nodo_tata(22099, 24559, True))
    assert (d["precio"], d["moneda"]) == (22099, "UYU")


# ── El Dorado ───────────────────────────────────────────────────────────────

def _producto_eldorado(precio, lista, en_dolares=True):
    propiedades = [{"name": "precioDolar", "values": ["true"]}] if en_dolares else []
    return {"linkText": "frigobar-grenno", "productName": "Frigobar Grenno FR-KH91B", "properties": propiedades,
            "items": [{"itemId": "1", "referenceId": [{"Key": "RefId", "Value": "R1"}],
                       "sellers": [{"commertialOffer": {"Price": precio, "ListPrice": lista, "AvailableQuantity": 3}}]}]}


def test_el_dorado_muestra_en_dolares_lo_que_tiene_precio_dolar(monkeypatch):
    _con_cotizacion(monkeypatch, ElDorado=41.23)
    sucursal = eldorado.SUCURSALES[0]
    rec = eldorado._parse_product_is(_producto_eldorado(8039.85, 8039.85), sucursal)
    assert (rec.precio, rec.precio_lista, rec.moneda) == (195.0, None, "USD")         # la página: US$ 195,00
    rec = eldorado._parse_product_is(_producto_eldorado(13152.37, 16450.77), sucursal)
    assert (rec.precio, rec.precio_lista, rec.moneda) == (319.0, 399.0, "USD")        # US$ 319, antes 399
    [fila] = eldorado.parse_items(_producto_eldorado(13152.37, 16450.77), sucursal)    # el scrapeo de los lunes
    assert (fila.precio, fila.precio_lista, fila.moneda) == (319.0, 399.0, "USD")
    rec = eldorado._parse_product_is(_producto_eldorado(224.9, 224.9, en_dolares=False), sucursal)
    assert (rec.precio, rec.moneda) == (224.9, "UYU")
    # El catálogo viejo (el del chequeo por código) lo dice de otra forma.
    assert eldorado.en_dolares({"precioDolar": ["true"]}) and not eldorado.en_dolares({})


# ── CoverCompany ────────────────────────────────────────────────────────────

def test_covercompany_muestra_todo_en_dolares(monkeypatch):
    _con_cotizacion(monkeypatch, CoverCompany=41.0)
    assert ls.como_muestra_covercompany(1189.0, None) == (29.0, None, "USD")           # USD 29,00
    assert ls.como_muestra_covercompany(16359.0, 20538.0) == (399.0, 500.93, "USD")    # USD 399, antes 500,93
    cotizaciones.LECTORES["CoverCompany"] = lambda: (_ for _ in ()).throw(RuntimeError("429"))
    cotizaciones.olvidar()
    monkeypatch.setattr(cotizaciones, "leer_guardadas", lambda: {})
    assert ls.como_muestra_covercompany(1189.0, None) == (1189.0, None, "UYU")


# ── LOi ─────────────────────────────────────────────────────────────────────

_LAVARROPAS_JVC = {"product_price_int": 539, "market_price_int": 679, "currency": "USD",
                   "datosHotSale": {"precio_final": 449, "inicio": "2026-08-31 21:12:00", "final": "2026-12-08 03:27:00"}}


def test_loi_toma_la_oferta_por_tiempo_mientras_dura():
    uy = ls._UY
    assert ls.precio_loi(_LAVARROPAS_JVC, datetime(2026, 12, 7, 12, 50, tzinfo=uy)) == (449.0, 679.0)
    assert ls.precio_loi(_LAVARROPAS_JVC, datetime(2026, 12, 8, 3, 27, tzinfo=uy)) == (539.0, 679.0)   # terminó
    assert ls.precio_loi(_LAVARROPAS_JVC, datetime(2026, 8, 31, 21, 0, tzinfo=uy)) == (539.0, 679.0)   # no empezó
    sin_regular = {**_LAVARROPAS_JVC, "market_price_int": None}
    assert ls.precio_loi(sin_regular, datetime(2026, 12, 7, 12, 50, tzinfo=uy)) == (449.0, 539.0)
    assert ls.precio_loi({"product_price_int": 369, "market_price_int": 459}) == (369.0, 459.0)
    assert ls.precio_loi({"product_price_int": None}) is None
    assert [ls.moneda_loi({"currency": c}) for c in ("USD", "$", None)] == ["USD", "UYU", "UYU"]


# ── GDU ─────────────────────────────────────────────────────────────────────

_META = {"101": {"cadena": "Disco", "nombre": "Disco Scoseria"}, "102": {"cadena": "Disco", "nombre": "Disco Agraciada"},
         "1501": {"cadena": "Geant", "nombre": "Géant Nuevocentro"},
         "3103": {"cadena": "Devoto", "nombre": "Express 18 de Julio 1"},
         "3001": {"cadena": "Devoto", "nombre": "Devoto Malvín"}}


def _p(pid, lista, actual, normal=None):
    return {"productId": pid, "priceListId": lista, "price": {"currentPrice": actual, "normalPrice": normal or actual}}


# Precios reales del 07/12/2026 (3103 con los de enero, que no dan el de la página).
_PRECIOS = [
    _p("910809", "101", 29123.55), _p("910809", "102", 29123.55), _p("910809", "1501", 30421.17),
    _p("910809", "3103", 26422.2),
    _p("917906", "101", 3555.55), _p("917906", "102", 3555.55), _p("917906", "1501", 3713.97),
    _p("917906", "3103", 3364.2),
    _p("339658", "101", 23930.05), _p("339658", "102", 19535.55), _p("339658", "1501", 20405.97, 24996.27),
    _p("307860", "101", 71870.05), _p("307860", "102", 71870.05), _p("307860", "1501", 75072.27),
    _p("307860", "3103", 56662.2),
]
# Lo que muestra la página de Disco (sin sucursal elegida).
_DOLARES = {"910809": {729.0}, "917906": {89.0}, "339658": {489.0}, "307860": {1799.0}}


def test_gdu_lee_los_dolares_de_la_pagina():
    html = ('<div class="price"><div class="text" style=""><span class="mon">U$S</span> <span class="val">729</span>'
            '</div></div><span class="mon">U$S</span><span class="val">1.799</span><span class="mon">$</span>'
            '<span class="val">2.000</span>')
    assert gdu._dolares_de_la_pagina(html) == {729.0, 1799.0}


def test_gdu_calcula_la_cotizacion_de_cada_lista():
    t = gdu.calcular_tasas(_PRECIOS, _DOLARES, _META)
    assert t.por_lista == {"101": 39.95, "102": 39.95, "1501": 41.73}
    assert t.dudosas == {"3103"}
    assert t.por_cadena["Disco"] == 39.95 and t.por_cadena["Geant"] == 41.73
    assert t.de("3103", "Devoto") is None            # precios viejos: no se muestran
    assert t.de("3001", "Devoto") == 39.95           # sin muestra: la que más se repite
    assert gdu.TasasGdu.de_dict(json.loads(json.dumps(t.como_dict()))) == t


def test_gdu_muestra_el_precio_de_la_pagina_en_cada_sucursal():
    """El monitor 910809: U$S 729 en Disco, Devoto y Géant (con la del BROU
    salía U$S 759,29). En una lista con precios viejos no se muestra."""
    tasas = gdu.calcular_tasas(_PRECIOS, _DOLARES, _META)
    salida = []
    gdu._parse_prices(_PRECIOS, {"910809": "Monitor"}, {}, {}, _META, salida, precio_dolar_ids=set(_DOLARES),
                      tasas=tasas)
    por = {(r.sku, r.sucursal_id): (r.precio, r.precio_lista, r.moneda) for r in salida}
    assert por[("910809", "101")] == por[("910809", "1501")] == (729.0, None, "USD")
    assert por[("917906", "102")] == por[("917906", "1501")] == (89.0, None, "USD")
    assert por[("339658", "1501")] == (489.0, 599.0, "USD")    # Géant: de oferta, antes 599
    assert por[("339658", "101")] == (599.0, None, "USD")      # otra sucursal, otro precio
    assert not any(suc == "3103" for _, suc in por)
    # Sin ninguna cotización del sitio, en pesos, como los da la API.
    salida = []
    gdu._parse_prices(_PRECIOS[:1], {}, {}, {}, _META, salida, precio_dolar_ids={"910809"}, tasas=None)
    assert (salida[0].precio, salida[0].moneda) == (29123.55, "UYU")


# ── El chequeo diario por código (Ta-Ta y El Dorado por la simulación) ───────

def test_por_codigo_ta_ta_en_dolares_como_el_buscador(monkeypatch):
    _con_cotizacion(monkeypatch, Ta_Ta=41.0)
    monkeypatch.setattr(pc, "PAUSA_ENTRE_LOTES", 0)
    monkeypatch.setattr(pc, "_EN_DOLARES", {("Ta-Ta", "173147"): True, ("Ta-Ta", "271"): False})
    monkeypatch.setattr(pc, "_dolares_de", lambda sesion, cadena, skus: None)

    class R:
        def __init__(self, datos):
            self.datos = datos

        def json(self):
            return self.datos

    def post(sesion, url, **kw):
        return R({"items": [
            {"id": "173147", "seller": "tatauyrivera", "availability": "available", "price": 2209900,
             "listPrice": 2455900, "sellingPrice": 2209900, "unitMultiplier": 1},
            {"id": "271", "seller": "tatauyrivera", "availability": "available", "price": 11100,
             "listPrice": 11100, "sellingPrice": 11100, "unitMultiplier": 1},
            {"id": "999", "seller": "tatauyrivera", "availability": "available", "price": 100,
             "listPrice": 100, "sellingPrice": 100, "unitMultiplier": 1}]})

    monkeypatch.setattr(pc, "_post", post)
    salida = pc.consultar("Ta-Ta", [("173147", "tatauyrivera"), ("271", "tatauyrivera"), ("999", "tatauyrivera")],
                          pc.Path("/tmp/scraper-prueba"))
    h = salida[("173147", "tatauyrivera")]
    assert (h.precio, h.precio_lista, h.moneda) == (539.0, 599.0, "USD")
    y = salida[("271", "tatauyrivera")]
    assert (y.precio, y.moneda) == (111.0, "UYU")
    # Si el catálogo no dijo la moneda, no se adivina: va uno por uno.
    assert ("999", "tatauyrivera") not in salida


# ── El seguimiento: la corrección no es un cambio de precio ──────────────────

class _Base:
    def __init__(self):
        self.agregados, self.consultas = [], 0

    def add(self, obj):
        self.agregados.append(obj)

    async def execute(self, *a, **kw):
        self.consultas += 1
        return SimpleNamespace(scalar_one_or_none=lambda: None, scalars=lambda: SimpleNamespace(all=lambda: []))


def _seguido(tienda, precio, moneda, corregir=True):
    return SimpleNamespace(id=1, watchlist_id=1, tienda=tienda, nombre="Monitor", precio_actual=precio, moneda=moneda,
                           precio_lista=None, sucursal_id="101", ultimo_chequeo=None, corregir_sin_aviso=corregir)


def _encontrado(precio, moneda):
    return ls.ProductRecord(tienda="Disco", nombre="Monitor", precio=precio, precio_lista=None, moneda=moneda,
                            sku="910809", url="https://www.disco.com.uy/product/p/910809")


@pytest.mark.parametrize("tienda,antes,ahora", [
    ("Disco", (759.29, "USD"), (729.0, "USD")),          # GDU: de la del BROU a la del sitio
    ("Ta-Ta", (22099.0, "UYU"), (539.0, "USD")),         # Ta-Ta: de pesos a dólares
    ("CoverCompany", (1189.0, "UYU"), (29.0, "USD")),
])
def test_la_correccion_se_guarda_sin_aviso_una_sola_vez(tienda, antes, ahora):
    item, base = _seguido(tienda, *antes), _Base()
    asyncio.run(ws.aplicar_chequeo(base, item, _encontrado(*ahora)))
    assert (item.precio_actual, item.moneda, item.corregir_sin_aviso) == (*ahora, False)
    assert len(base.agregados) == 1 and base.consultas == 0      # el historial, sin aviso
    # El cambio siguiente sí es de la cadena: avisa.
    asyncio.run(ws.aplicar_chequeo(base, item, _encontrado(ahora[0] - 10, ahora[1])))
    assert base.consultas == 1


def test_en_ta_ta_un_cambio_en_pesos_de_verdad_avisa_aunque_este_marcado():
    item, base = _seguido("Ta-Ta", 111.0, "UYU"), _Base()
    asyncio.run(ws.aplicar_chequeo(base, item, _encontrado(115.0, "UYU")))
    assert base.consultas == 1 and item.corregir_sin_aviso is False
