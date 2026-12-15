"""El chequeo diario de las listas de monitoreo, por lotes (Ivan, 03/12/2026:
las listas van a tener miles de productos relacionados y de a uno no entra en
un día).

Primero sin base ni internet: a qué consulta va cada ítem y cómo se arman los
lotes; un lote con faltantes (no está cargado en esa sucursal: None, como
cuando la búsqueda de a uno no lo encuentra); un lote que falla o vuelve
vacío (ese grupo va uno por uno); y que, con las mismas respuestas de la
cadena, el lote le pasa a aplicar_chequeo lo mismo que la búsqueda de a uno.

Después, con una base Postgres (TEST_DATABASE_URL; sin eso se saltea), el
chequeo entero: lo que vuelve en el lote, lo que falta y lo que va uno por
uno terminan igual que antes (precio, historial y avisos).
"""
import asyncio
import os
import uuid
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import watchlist_service as ws
from app.services.scraper import eldorado_rest as eldorado
from app.services.scraper import gdu_rest as gdu
from app.services.scraper import live_search as ls
from app.services.scraper import por_codigo as pc
from app.services.scraper.adapters import ProductRecord

DIR = Path("/tmp/scraper-prueba")


@pytest.fixture(autouse=True)
def sin_pausas(monkeypatch):
    monkeypatch.setattr(pc, "PAUSA_ENTRE_LOTES", 0)
    monkeypatch.setattr(pc.time, "sleep", lambda s: None)
    # El catálogo de Ta-Ta (qué va en dólares) sin internet: todo en pesos,
    # salvo que la prueba diga otra cosa. El de El Dorado sale de su _get.
    monkeypatch.setattr(pc, "_EN_DOLARES", {})
    monkeypatch.setattr(pc, "_dolares_de", lambda sesion, cadena, skus: pc._EN_DOLARES.update(
        {(cadena, s): False for s in skus if (cadena, s) not in pc._EN_DOLARES}))


def _item(id, tienda, sku, sucursal_id=None, **kw):
    datos = dict(id=id, tienda=tienda, sku=sku, sucursal_id=sucursal_id, nombre=f"Producto {id}",
                 url=f"https://ejemplo.test/{id}", termino_busqueda="coca cola", precio_actual=100.0, moneda="UYU")
    return SimpleNamespace(**{**datos, **kw})


# ── El agrupado ──────────────────────────────────────────────────────────────

def test_a_que_consulta_va_cada_item():
    assert pc.sitio_para("Disco", "160399", "101") == "GDU"
    assert pc.sitio_para("Geant", "160399", "1501") == "GDU"
    assert pc.sitio_para("Devoto", "160399", None) is None       # sin la sucursal que sigue
    assert pc.sitio_para("Disco", "abc", "101") is None          # GDU usa su número
    assert pc.sitio_para("Ta-Ta", "9335", "tatauyrivera") == "Ta-Ta"
    assert pc.sitio_para("Ta-Ta", "9335", "otra") is None
    assert pc.sitio_para("ElDorado", "105551", "eldoradouy470") == "ElDorado"
    assert pc.sitio_para("FarmaShop", "19762", None) == "FarmaShop"
    assert pc.sitio_para("Botiga", "19762", None) == "Botiga"
    assert pc.sitio_para("FarmaShop", None, None) is None        # sin código
    assert pc.sitio_para("Pigalle", "123", None) == "Pigalle"    # como FarmaShop, desde el 09/12/2026
    assert pc.sitio_para("SanRoque", "5090050900", None) is None  # sin consulta en lote
    assert pc.sitio_para("DIMM", None, None) is None


def test_lotes_por_cadena_y_por_sucursal():
    # GDU: 100 productos distintos por lote; un producto en dos sucursales va
    # en el mismo lote (un pedido trae todas las sucursales). Sin repetidos.
    pares = [(str(n), "101") for n in range(150)] + [("5", "3005"), ("149", "3005"), ("7", "101")]
    lotes = pc.lotes_de("GDU", pares)
    assert [len({c for c, _ in lote}) for lote in lotes] == [100, 50]
    assert ("5", "3005") in lotes[0] and ("149", "3005") in lotes[1]
    assert sum(len(lote) for lote in lotes) == 152

    # Ta-Ta: de a 100, cada lote de una sola sucursal.
    pares = [(str(n), "tatauyrivera") for n in range(130)] + [(str(n), "tatauysalto") for n in range(20)]
    lotes = pc.lotes_de("Ta-Ta", pares)
    assert sorted(len(lote) for lote in lotes) == [20, 30, 100]
    assert all(len({s for _, s in lote}) == 1 for lote in lotes)

    # FarmaShop: de a 10 (el tope de alias de su GraphQL).
    assert [len(lote) for lote in pc.lotes_de("FarmaShop", [(str(n), None) for n in range(23)])] == [10, 10, 3]


def test_chequear_por_lotes_agrupa_y_deja_el_resto_para_uno_por_uno(monkeypatch):
    pedidos = {}

    def consultar(sitio, pares, cache_dir):
        pedidos[sitio] = sorted(pares, key=str)
        if sitio == "GDU":
            return {("160399", "101"): ProductRecord(tienda="Disco", url="https://www.disco.com.uy/product/p/160399",
                                                     nombre="Coca 1 L", precio=90.0, sku="160399", sucursal_id="101"),
                    ("241015", "3005"): pc.EN_OTRA_SUCURSAL}
        if sitio == "Ta-Ta":
            # La simulación no trae nombre ni link: se completan con los del ítem.
            return {("9335", "tatauyrivera"): ProductRecord(tienda="Ta-Ta", url="", precio=25.0, precio_lista=35.0,
                                                            sku="9335", sucursal_id="tatauyrivera"),
                    ("9335", "tatauysalto"): None}
        raise RuntimeError("El Dorado no contestó")

    monkeypatch.setattr(pc, "consultar", consultar)
    items = [
        _item(1, "Disco", "160399", "101"),
        _item(2, "Devoto", "241015", "3005"),
        _item(3, "Ta-Ta", "9335", "tatauyrivera"),
        _item(4, "Ta-Ta", "9335", "tatauysalto"),          # otra sucursal (la de su lista)
        _item(5, "ElDorado", "105551", "eldoradouy470"),   # su consulta falla: uno por uno
        _item(6, "LOi", "777"),                           # sin consulta en lote
        _item(7, "Disco", "160399", None),                # sin sucursal
    ]
    salida = asyncio.run(ws.chequear_por_lotes(items))
    assert pedidos == {"GDU": [("160399", "101"), ("241015", "3005")],
                       "Ta-Ta": [("9335", "tatauyrivera"), ("9335", "tatauysalto")],
                       "ElDorado": [("105551", "eldoradouy470")]}
    assert set(salida) == {1, 2, 3, 4}
    assert salida[1].precio == 90.0
    assert salida[2] == ws.NO_CARGADO   # la cadena lo tiene, pero no en esa sucursal
    assert (salida[3].precio, salida[3].nombre, salida[3].url) == (25.0, "Producto 3", "https://ejemplo.test/3")
    assert salida[4] is None            # no está en ninguna


# ── Un lote con faltantes, uno que falla y uno vacío ─────────────────────────

def test_un_lote_que_falla_o_vuelve_vacio_va_uno_por_uno(monkeypatch):
    def pedir(lote, sesion, cache_dir):
        sucursal = lote[0][1]
        if sucursal == "tatauysalto":
            raise RuntimeError("HTTP 503")
        if sucursal == "tatauyrocha":
            return {par: None for par in lote}   # vacío entero: sospechoso
        # Rivera: vuelve el primero; el segundo está en otra sucursal; el tercero, en ninguna.
        return {lote[0]: ProductRecord(tienda="Ta-Ta", url="", precio=158.0, sku=lote[0][0]),
                lote[1]: pc.EN_OTRA_SUCURSAL, lote[2]: None}

    monkeypatch.setitem(pc.SITIOS, "Ta-Ta", pc._Sitio(100, "sucursal", pedir))
    pares = [("2770", "tatauyrivera"), ("8451", "tatauyrivera"), ("1", "tatauyrivera"),
             ("2770", "tatauysalto"), ("2770", "tatauyrocha")]
    salida = pc.consultar("Ta-Ta", pares, DIR)
    assert salida[("2770", "tatauyrivera")].precio == 158.0
    assert salida[("8451", "tatauyrivera")] == pc.EN_OTRA_SUCURSAL
    assert salida[("1", "tatauyrivera")] is None
    assert ("2770", "tatauysalto") not in salida and ("2770", "tatauyrocha") not in salida


def test_si_el_sitio_no_contesta_no_se_prueban_todos_los_lotes(monkeypatch):
    pedidos = []

    def pedir(lote, sesion, cache_dir):
        pedidos.append(lote)
        raise RuntimeError("no contestó")

    monkeypatch.setitem(pc.SITIOS, "FarmaShop", pc._Sitio(1, "", pedir))
    pares = [(str(i), None) for i in range(10)]
    assert pc.consultar("FarmaShop", pares, DIR) == {}   # los 10, uno por uno
    assert len(pedidos) == pc._FALLAS_SEGUIDAS


def test_si_el_catalogo_de_gdu_no_filtra_el_lote_falla(monkeypatch):
    def llamar(session, method, url, **kw):
        return _Resp({"items": [], "totalItemCount": 87610})

    monkeypatch.setattr(gdu, "_llamar", llamar)
    monkeypatch.setattr(gdu, "_get_jwt", lambda d: "jwt")
    assert pc.consultar("GDU", [("160399", "101")], DIR) == {}


def test_reintenta_ante_un_429(monkeypatch):
    respuestas = [_Resp({}, 429, {"Retry-After": "5"}), _Resp({"items": []})]
    esperas = []
    monkeypatch.setattr(pc.time, "sleep", esperas.append)

    class Sesion:
        def post(self, url, **kw):
            return respuestas.pop(0)

    assert pc._post(Sesion(), "https://ejemplo.test").json() == {"items": []}
    assert esperas == [5]


# ── Lo mismo que la búsqueda de a uno ────────────────────────────────────────

class _Resp:
    def __init__(self, datos, status=200, headers=None):
        self._datos, self.status_code, self.headers = datos, status, headers or {}

    def json(self):
        return self._datos

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _lo_que_ve_aplicar_chequeo(rec):
    """Lo que usa aplicar_chequeo: el precio, el de lista y la moneda (o la marca)."""
    return (rec.precio, rec.precio_lista, rec.moneda) if isinstance(rec, ProductRecord) else rec


def _iguales(de_a_uno, por_lote, campos=("tienda", "nombre", "url", "sku", "sucursal_id", "sucursal_nombre")):
    assert _lo_que_ve_aplicar_chequeo(por_lote) == _lo_que_ve_aplicar_chequeo(de_a_uno)
    if isinstance(de_a_uno, ProductRecord):
        for campo in campos:
            assert getattr(por_lote, campo) == getattr(de_a_uno, campo), campo


def test_gdu_por_lote_da_lo_mismo_que_de_a_uno(monkeypatch):
    catalogo = {
        "160399": {"id": "160399", "description": {"name": "Refresco COCA COLA 1 L Retornable"},
                   "barcodes": [{"barcode": "7730197001001"}],
                   "dynamicFields": [{"fieldName": "FILTER|Categoría", "fieldValue": "Refrescos"}]},
        "500001": {"id": "500001", "description": {"name": "Microondas"}, "barcodes": [],
                   "dynamicFields": [{"fieldName": "FRONT_BACKEND|precioDolar", "fieldValue": "true"}]},
        "600001": {"id": "600001", "description": {"name": "Sin precio en ninguna"}, "barcodes": []},
    }
    precios = [
        {"priceListId": "101", "productId": "160399", "price": {"currentPrice": 90.0, "normalPrice": 100.0}},
        {"priceListId": "101_YA", "productId": "160399", "price": {"currentPrice": 80.0, "normalPrice": 100.0}},
        {"priceListId": "3005", "productId": "160399", "price": {"currentPrice": 0, "normalPrice": 104.0}},
        {"priceListId": "101", "productId": "500001", "price": {"currentPrice": 0, "normalPrice": 6600.0}},
    ]

    def llamar(session, method, url, params=None, **kw):
        if "products-prices" in url:
            ids = {v for k, v in params if k == "ProductsIds"}
            return _Resp([p for p in precios if p["productId"] in ids])
        if url.endswith("/products"):
            ids = [v for k, v in params if k == "Ids"]
            return _Resp({"items": [catalogo[i] for i in ids if i in catalogo], "totalItemCount": len(ids)})
        return _Resp(catalogo[url.rsplit("/", 1)[-1]])

    monkeypatch.setattr(gdu, "_llamar", llamar)
    monkeypatch.setattr(gdu, "_get_jwt", lambda d: "jwt")
    monkeypatch.setattr(gdu, "tasas_gdu", lambda d: gdu.TasasGdu({"101": 40.0}, {"Disco": 40.0, "Devoto": 40.0}))

    items = [_item(1, "Disco", "160399", "101", termino_busqueda="160399"),
             _item(2, "Devoto", "160399", "3005", termino_busqueda="160399"),
             _item(3, "Disco", "500001", "101", termino_busqueda="500001", moneda="USD"),
             _item(4, "Devoto", "500001", "3005", termino_busqueda="500001", moneda="USD"),  # solo en otra
             _item(5, "Disco", "600001", "101", termino_busqueda="600001")]                  # en ninguna
    por_lote = asyncio.run(ws.chequear_por_lotes(items))
    for it in items:
        de_a_uno = asyncio.run(ws.chequear_item(it))
        if isinstance(de_a_uno, ProductRecord):
            assert asdict(por_lote[it.id]) == asdict(de_a_uno)
        else:
            assert por_lote[it.id] == de_a_uno
    assert _lo_que_ve_aplicar_chequeo(por_lote[1]) == (90.0, 100.0, "UYU")
    assert _lo_que_ve_aplicar_chequeo(por_lote[2]) == (104.0, None, "UYU")
    assert _lo_que_ve_aplicar_chequeo(por_lote[3]) == (165.0, None, "USD")
    assert por_lote[4] == ws.NO_CARGADO and por_lote[5] is None


def _vtex_de_mentira(monkeypatch, cadena, en_cada_sucursal):
    """La simulación del carrito: `en_cada_sucursal` = {seller: {skuId: ítem}};
    devuelve los pedidos (seller, skus) que se le hicieron."""
    pedidos = []

    def post(sesion, url, **kw):
        assert url.startswith(pc._VTEX[cadena].base) and kw["params"] == {"sc": pc._VTEX[cadena].canal}
        seller = kw["json"]["items"][0]["seller"]
        skus = [i["id"] for i in kw["json"]["items"]]
        pedidos.append((seller, skus))
        tiene = en_cada_sucursal.get(seller, {})
        return _Resp({"items": [{"id": s, "seller": seller, **tiene[s]} for s in skus if s in tiene]})

    monkeypatch.setattr(pc, "_post", post)
    return pedidos


def test_ta_ta_por_lote_da_lo_mismo_que_de_a_uno(monkeypatch):
    import urllib.parse

    from app.services.scraper import tata_graphql as tata

    def nodo(sku, nombre, precio, lista):
        return {"node": {"name": nombre, "sku": sku, "gtin": None, "brand": {"name": "Coca-Cola"},
                         "slug": f"coca-{sku}", "offers": {"lowPrice": precio,
                                                           "offers": [{"price": precio, "listPrice": lista}]}}}

    salto = next(s for s in tata.SUCURSALES if s["seller_id"] == "tatauysalto")["region_id"]

    def tata_get(url):   # el buscador, región por región
        edges = [nodo("9335", "Coca-Cola Zero 250 ml", 25, 35)]
        if salto in urllib.parse.unquote(url):
            edges.append(nodo("2770", "Coca-Cola Original 3 L", 158, 158))
        return {"data": {"search": {"products": {"edges": edges}}}}

    monkeypatch.setattr(ls, "_tata_get", tata_get)
    disponible = {"availability": "available", "price": 2500, "listPrice": 3500, "sellingPrice": 2500,
                  "unitMultiplier": 1.0, "measurementUnit": "un"}
    pedidos = _vtex_de_mentira(monkeypatch, "Ta-Ta", {
        **{s["seller_id"]: {"9335": disponible} for s in tata.SUCURSALES},
        "tatauysalto": {"9335": disponible, "2770": {**disponible, "price": 15800, "listPrice": 15800}},
    })
    items = [_item(1, "Ta-Ta", "9335", "tatauyrivera", termino_busqueda="coca cola", nombre="Coca-Cola Zero 250 ml",
                   url="https://www.tata.com.uy/coca-9335/p"),
             _item(2, "Ta-Ta", "2770", "tatauyrivera"),    # está en Salto, no en Rivera
             _item(3, "Ta-Ta", "8451", "tatauyrivera")]    # en ninguna
    por_lote = asyncio.run(ws.chequear_por_lotes(items))
    for it in items:
        _iguales(asyncio.run(ws.chequear_item(it)), por_lote[it.id])
    assert _lo_que_ve_aplicar_chequeo(por_lote[1]) == (25.0, 35.0, "UYU")
    assert por_lote[2] == ws.NO_CARGADO and por_lote[3] is None
    # Primero su sucursal; los que faltan, en las otras hasta encontrarlos.
    assert pedidos[0] == ("tatauyrivera", ["9335", "2770", "8451"])
    assert ("tatauysalto", ["2770", "8451"]) in pedidos and pedidos[-1][1] == ["8451"]
    assert all(seller != "tatauyrivera" for seller, _ in pedidos[1:])


def test_el_dorado_por_lote_da_lo_mismo_que_de_a_uno(monkeypatch):
    def producto(ref, item_id, nombre, precio, lista):
        return {"linkText": f"prod-{ref}", "productName": nombre, "brand": "Coca Cola",
                "categories": ["/Bebidas/Refrescos/"],
                "items": [{"itemId": item_id, "referenceId": [{"Key": "RefId", "Value": ref}], "ean": None,
                           "sellers": [{"commertialOffer": {"Price": precio, "ListPrice": lista,
                                                            "AvailableQuantity": 10}}]}]}

    region_salto = next(s for s in eldorado.SUCURSALES if s["id"] == "eldoradouy2610")["region_id"]
    pedidos_catalogo = []
    refs = {"1621162": "15032", "90839": "1977", "555": "999"}

    def get(url, params, timeout=8, fast_fail=False):
        if "catalog_system" in url:   # RefId → skuId
            pedidos_catalogo.append(params)
            buscados = {v.split(":")[1] for k, v in params if k == "fq"}
            return _Resp([{"items": [{"itemId": refs[r], "referenceId": [{"Key": "RefId", "Value": r}]}]}
                          for r in buscados if r in refs])
        # El buscador, en la región: con su descuento del 20 % (Price 264, de lista 329).
        productos = [producto("1621162", "15032", "Refresco Coca Cola 2L", 264.0, 329.0)]
        if params["regionId"] == region_salto:
            productos.append(producto("90839", "1977", "Refresco Coca Cola Descartable 1.5 L", 140.0, 140.0))
        return _Resp({"products": productos})

    monkeypatch.setattr(eldorado, "_get", get)
    monkeypatch.setattr(pc, "_SKU_DE_REFID", {})
    con_descuento = {"availability": "available", "price": 32900, "listPrice": 32900, "sellingPrice": 26400,
                     "unitMultiplier": 1.0}
    pedidos = _vtex_de_mentira(monkeypatch, "ElDorado", {
        **{s["id"]: {"15032": con_descuento} for s in eldorado.SUCURSALES},
        "eldoradouy2610": {"15032": con_descuento, "1977": {**con_descuento, "price": 14000, "listPrice": 14000,
                                                           "sellingPrice": 14000}},
    })
    items = [_item(1, "ElDorado", "1621162", "eldoradouy470", termino_busqueda="coca cola",
                   nombre="Refresco Coca Cola 2L", url="https://www.eldorado.com.uy/prod-1621162/p"),
             _item(2, "ElDorado", "90839", "eldoradouy470"),   # está en Salto, no en Colonia
             _item(3, "ElDorado", "555", "eldoradouy470")]     # en ninguna
    por_lote = asyncio.run(ws.chequear_por_lotes(items))
    for it in items:
        _iguales(asyncio.run(ws.chequear_item(it)), por_lote[it.id])
    assert _lo_que_ve_aplicar_chequeo(por_lote[1]) == (264.0, 329.0, "UYU")
    assert por_lote[2] == ws.NO_CARGADO and por_lote[3] is None
    assert pedidos[0] == ("eldoradouy470", ["15032", "1977", "999"])   # skuId, no RefId
    # El RefId → skuId queda sabido: otra sucursal no lo vuelve a preguntar.
    asyncio.run(ws.chequear_por_lotes([_item(4, "ElDorado", "1621162", "eldoradouy2610")]))
    assert len(pedidos_catalogo) == 1 and pedidos[-1] == ("eldoradouy2610", ["15032"])


def test_el_dorado_un_refid_que_el_catalogo_no_conoce_va_uno_por_uno(monkeypatch):
    monkeypatch.setattr(eldorado, "_get", lambda url, params, **kw: _Resp([]))
    monkeypatch.setattr(pc, "_SKU_DE_REFID", {"1583512": "3886"})
    _vtex_de_mentira(monkeypatch, "ElDorado", {"eldoradouy470": {"3886": {
        "availability": "available", "price": 2500, "listPrice": 2500, "sellingPrice": 2500}}})
    salida = pc.consultar("ElDorado", [("1583512", "eldoradouy470"), ("noexiste", "eldoradouy470")], DIR)
    assert salida[("1583512", "eldoradouy470")].precio == 25.0
    assert ("noexiste", "eldoradouy470") not in salida


def test_si_no_se_puede_ver_otra_sucursal_esos_van_uno_por_uno(monkeypatch):
    def post(sesion, url, **kw):
        seller = kw["json"]["items"][0]["seller"]
        if seller != "tatauyrivera":
            raise RuntimeError("HTTP 503")
        return _Resp({"items": [{"id": "9335", "seller": seller, "availability": "available",
                                 "price": 2500, "listPrice": 3500, "sellingPrice": 2500}]})

    monkeypatch.setattr(pc, "_post", post)
    salida = pc.consultar("Ta-Ta", [("9335", "tatauyrivera"), ("2770", "tatauyrivera")], DIR)
    assert salida[("9335", "tatauyrivera")].precio == 25.0
    assert ("2770", "tatauyrivera") not in salida   # ¿en otra o en ninguna? no se supo: uno por uno


def test_el_precio_de_lo_que_se_pesa_como_lo_muestra_cada_buscador():
    # Productos reales del 03/12/2026: lo que dio el buscador de cada cadena y
    # lo que dio la simulación del carrito.
    def sim(precio, lista, venta, multiplicador):
        return {"price": precio, "listPrice": lista, "sellingPrice": venta, "unitMultiplier": multiplicador,
                "measurementUnit": "kg", "availability": "available"}
    # Ta-Ta: pieza de 211 g a $650 el kilo → $137,15; bandeja de 2,3 kg → por kilo.
    assert pc._precio_tata(sim(65000, 65000, 13715, 0.211)) == (137.15, 650.0)
    assert pc._precio_tata(sim(16500, 20900, 37950, 2.3)) == (165.0, 209.0)
    # El Dorado: siempre por kilo, con el descuento.
    assert pc._precio_eldorado(sim(12900, 12900, 6450, 0.5)) == (129.0, None)
    assert pc._precio_eldorado(sim(18900, 18900, 28350, 1.5)) == (189.0, None)


def test_lo_que_no_tiene_stock_va_uno_por_uno(monkeypatch):
    sin_stock = {"availability": "withoutStock", "price": 2500, "listPrice": 2500, "sellingPrice": 2500}
    disponible = {**sin_stock, "availability": "available"}
    _vtex_de_mentira(monkeypatch, "Ta-Ta", {
        "tatauyrivera": {"9335": sin_stock, "1": disponible},
        "tatauysalto": {"2770": sin_stock, "3": disponible},   # en otra, pero sin stock
    })
    pares = [("9335", "tatauyrivera"), ("1", "tatauyrivera"), ("2770", "tatauyrivera"), ("3", "tatauyrivera")]
    salida = pc.consultar("Ta-Ta", pares, DIR)
    assert salida[("1", "tatauyrivera")].precio == 25.0
    assert salida[("3", "tatauyrivera")] == pc.EN_OTRA_SUCURSAL
    # Los buscadores no son parejos con lo que no tiene stock: van uno por uno.
    assert ("9335", "tatauyrivera") not in salida and ("2770", "tatauyrivera") not in salida


def test_el_dorado_una_promo_que_solo_da_el_carrito_va_uno_por_uno(monkeypatch):
    def con(promo, venta):
        return {"availability": "available", "price": 7990, "listPrice": 7990, "sellingPrice": venta,
                "unitMultiplier": 1.0, "priceTags": [{"name": f"discount@price-{promo}#x", "value": venta - 7990}]}

    monkeypatch.setattr(pc, "_SKU_DE_REFID", {"1602595": "8112", "1602594": "8113", "1622749": "2830",
                                              "1": "11", "2": "22"})
    pedidos = []

    def post(sesion, url, **kw):
        skus = [i["id"] for i in kw["json"]["items"]]
        pedidos.append(skus)
        # «2x$129» se da con dos del grupo en el carrito; «15% Off», siempre.
        dos = sum(s in ("8112", "8113") for s in skus) >= 2
        items = {"8112": con("2x129", 6450) if dos else con("", 7990) | {"priceTags": []},
                 "8113": con("2x129", 6450) if dos else con("", 7990) | {"priceTags": []},
                 "2830": con("15off", 6792), "11": con("15off", 6792), "22": con("", 7990) | {"priceTags": []}}
        return _Resp({"items": [{"id": s, "seller": "eldoradouy1410", **items[s]} for s in skus]})

    monkeypatch.setattr(pc, "_post", post)
    pares = [(c, "eldoradouy1410") for c in ("1602595", "1602594", "1622749", "1", "2")]
    salida = pc.consultar("ElDorado", pares, DIR)
    assert ("1602595", "eldoradouy1410") not in salida and ("1602594", "eldoradouy1410") not in salida
    assert salida[("1622749", "eldoradouy1410")].precio == 67.92 and salida[("1", "eldoradouy1410")].precio == 67.92
    assert salida[("2", "eldoradouy1410")].precio == 79.9
    # Un producto solo por promoción, una vez: el lote y dos pedidos más.
    assert pedidos == [["8112", "8113", "2830", "11", "22"], ["8112"], ["2830"]]


def test_farmashop_por_lote_da_lo_mismo_que_de_a_uno(monkeypatch):
    producto = {"name": "Coca Cola 1.5 l", "sku": "19762", "url_key": "coca-cola-1-5-lt",
                "price_range": {"minimum_price": {"final_price": {"value": 150}, "regular_price": {"value": 172}}}}
    otro = {**producto, "sku": "197620", "name": "Otra cosa"}

    def post_de_a_uno(url, json, headers, timeout):
        return _Resp({"data": {"products": {"total_count": 1, "items": [producto]}}})

    monkeypatch.setattr(ls._requests, "post", post_de_a_uno)
    monkeypatch.setattr(ls._requests, "head", lambda *a, **kw: _Resp({}, 200))

    def post(sesion, url, **kw):
        assert url == "https://tienda.farmashop.com.uy/graphql" and 'search: "19762"' in kw["json"]["query"]
        return _Resp({"data": {"p0": {"items": [otro, producto]}, "p1": {"items": []}}})

    monkeypatch.setattr(pc, "_post", post)
    item = _item(1, "FarmaShop", "19762", termino_busqueda="coca cola", nombre="Coca Cola 1.5 l",
                 url="https://tienda.farmashop.com.uy/coca-cola-1-5-lt.html")
    salida = asyncio.run(ws.chequear_por_lotes([item, _item(2, "FarmaShop", "999")]))
    _iguales(asyncio.run(ws.chequear_item(item)), salida[1], ("tienda", "nombre", "url", "sku"))
    assert _lo_que_ve_aplicar_chequeo(salida[1]) == (150, 172, "UYU")
    assert salida[2] is None   # un solo precio para todo el país: no está


# ── Las tandas del chequeo diario (14/12/2026) ───────────────────────────────

def test_cada_tanda_lleva_un_pedazo_de_cada_cadena():
    """Así las cadenas se siguen consultando a la vez; una chica va entera."""
    gdu_ = [(i, ("GDU", "")) for i in range(1, 601)]
    tata = [(i, ("Ta-Ta", "tatauymontevideo")) for i in range(1001, 1301)]
    chica = [(i, ("Ta-Ta", "tatauyrocha")) for i in range(2001, 2008)]
    tandas = ws.repartir_en_tandas(gdu_ + tata + chica, tanda=300, minimo=100)
    assert len(tandas) == 4
    assert [len(t) for t in tandas] == [150 + 100 + 7, 150 + 100, 150 + 100, 150]
    assert sorted(i for t in tandas for i in t) == sorted(i for i, _ in gdu_ + tata + chica)
    assert tandas[0][:2] == [1, 2] and set(range(2001, 2008)) <= set(tandas[0])   # en orden, la chica entera
    assert ws.repartir_en_tandas([]) == []


def test_gdu_en_pesos_sin_la_cotizacion_no_es_un_cambio(monkeypatch):
    """El 12/12/2026, sin la cotización del sitio, ~1.700 productos de GDU en
    dólares pasaron a pesos (U$S 3 → $ 121) y al otro día volvieron: avisos
    falsos las dos veces. Sin cotización, queda el último precio en dólares;
    con ella, si vale lo mismo, se guarda sin aviso (15/12/2026)."""
    from app.models.watchlist_item import WatchlistItem

    def item():
        return WatchlistItem(id=1, watchlist_id=1, tienda="Geant", sku="123", sucursal_id="1501", nombre="TV",
                             termino_busqueda="tv", url="u", precio_actual=3.0, moneda="USD")
    en_pesos = ProductRecord(tienda="Geant", url="u", nombre="TV", precio=121.2, moneda="UYU", sku="123",
                             sucursal_id="1501")
    monkeypatch.setattr(ws, "_tasa_del_sitio", lambda tienda: None)
    it = item()
    asyncio.run(ws.aplicar_chequeo(None, it, en_pesos))
    assert (it.precio_actual, it.moneda) == (3.0, "USD") and it.ultimo_chequeo is not None
    # Con la cotización, U$S 3 son $ 120 (a 40): $ 121,20 es el mismo precio y
    # se guarda sin aviso; un cambio de moneda de verdad, con aviso.
    monkeypatch.setattr(ws, "_tasa_del_sitio", lambda tienda: 40.0)
    base = _BaseQueAnota()
    it = item()
    asyncio.run(ws.aplicar_chequeo(base, it, en_pesos))
    assert (it.precio_actual, it.moneda) == (121.2, "UYU")
    assert [type(o).__name__ for o in base.agregados] == ["WatchlistPrecioHistorial"]
    base = _BaseQueAnota()
    asyncio.run(ws.aplicar_chequeo(base, item(), replace(en_pesos, precio=250.0)))
    avisos = [o for o in base.agregados if type(o).__name__ == "Notificacion"]
    assert [a.tipo for a in avisos] == ["precio_cambio"]
    assert avisos[0].mensaje == "TV (Geant) cambió de moneda: estaba a U$S3.00 y ahora está a $250.00 (en pesos)."


class _BaseQueAnota:
    """Lo mínimo de la sesión para aplicar_chequeo: anota lo que se agrega; la
    lista es del usuario 3, sin compartir y sin avisos apagados."""

    def __init__(self):
        self.agregados = []

    def add(self, obj):
        self.agregados.append(obj)

    async def execute(self, *a, **kw):
        lista = SimpleNamespace(id=1, user_id=3)
        return SimpleNamespace(scalar_one_or_none=lambda: lista, scalars=lambda: SimpleNamespace(all=lambda: []),
                               all=lambda: [])


# ── El chequeo entero, con una base de verdad ────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


_ITEMS_DE_LA_LISTA = {
    "gdu": ("Disco", "160399", "101"),                 # lote: precio nuevo
    "devoto": ("Devoto", "241015", "3001"),            # lote: no está en ninguna sucursal
    "tata": ("Ta-Ta", "9335", "tatauymontevideo"),     # lote: está en otra sucursal, no en la suya
    "dorado": ("ElDorado", "105551", "eldoradouy2099"),  # su consulta falla → de a uno: precio nuevo
    "dorado2": ("ElDorado", "90839", "eldoradouy2099"),  # de a uno: está en otra sucursal
    "loi": ("LOi", "777", None),                       # sin lote → de a uno: no lo encontró
}


def _consultar_de_mentira(sitio, pares, cache_dir):
    if sitio == "GDU":
        return {("160399", "101"): ProductRecord(tienda="Disco", url="u", nombre="Coca", precio=90.0,
                                                 precio_lista=100.0, sku="160399", sucursal_id="101"),
                ("241015", "3001"): None}
    if sitio == "Ta-Ta":
        return {("9335", "tatauymontevideo"): pc.EN_OTRA_SUCURSAL}
    raise RuntimeError("El Dorado no contestó")


def _chequeo_entero(monkeypatch, aplicar=None, desde=None, mirados=(), correr_aparte=None):
    """Siembra una lista con _ITEMS_DE_LA_LISTA (todos a $100), corre el
    chequeo diario y devuelve, por ítem, (precio, precio de lista, último
    chequeo, las sucursales de su historial, cuántos avisos), y los SKU que se
    buscaron de a uno. Con `desde`, el chequeo sigue donde quedó: los de
    `mirados` ya se miraron después (como si el servidor se hubiera reiniciado
    en el medio). Cada tanda corre acá mismo (la transacción de la prueba no se
    ve desde otro proceso); con `correr_aparte`, ese reemplaza a aparte.correr."""
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.security import hash_password
    from app.models.notificacion import Notificacion
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from app.services import relacionados

    de_a_uno = []

    async def chequear_item(item):
        de_a_uno.append(item.sku)
        if item.sku == "105551":
            return ProductRecord(tienda="ElDorado", url="u", precio=180.0, sku=item.sku)
        if item.sku == "90839":
            return ws.NO_CARGADO
        return None   # LOi: no lo encontró

    async def poner_al_dia_ti(db):
        return 0

    def sin_redis():
        raise RuntimeError("sin Redis")

    monkeypatch.setattr(pc, "consultar", _consultar_de_mentira)
    monkeypatch.setattr(ws, "chequear_item", chequear_item)
    monkeypatch.setattr(ws, "get_redis", sin_redis)
    monkeypatch.setattr(relacionados, "poner_al_dia_ti", poner_al_dia_ti)
    if correr_aparte:
        monkeypatch.setattr(ws.aparte, "correr", correr_aparte)
    else:
        monkeypatch.setattr(ws, "EN_PROCESO_APARTE", False)
    if aplicar:
        monkeypatch.setattr(ws, "aplicar_chequeo", aplicar)

    async def prueba():
        engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
        conn = await engine.connect()
        trans = await conn.begin()
        Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
        monkeypatch.setattr(ws, "AsyncSessionLocal", Sesion)
        try:
            async with Sesion() as s:
                u = User(email=f"lotes.{uuid.uuid4().hex[:8]}@prueba.test", full_name="Lotes",
                         hashed_password=hash_password("Clave-de-prueba-1"), permissions=["precios.listas"],
                         mundos=["tienda_inglesa"], is_active=True, is_superuser=False, must_change_password=False,
                         password_changed_at=datetime.now(timezone.utc))
                s.add(u)
                await s.flush()
                lista = Watchlist(user_id=u.id, nombre="Por lotes")
                s.add(lista)
                await s.flush()
                ids = {}
                for clave, (tienda, sku, suc) in _ITEMS_DE_LA_LISTA.items():
                    it = WatchlistItem(watchlist_id=lista.id, tienda=tienda, sku=sku, sucursal_id=suc, nombre=clave,
                                       termino_busqueda="x", url="https://ejemplo.test", precio_actual=100.0,
                                       moneda="UYU",
                                       ultimo_chequeo=datetime.now(timezone.utc) if clave in mirados else None)
                    s.add(it)
                    await s.flush()
                    ids[clave] = it.id
                # Avisos de antes: el de precio de hace 31 días se borra; el
                # de hace 5 y lo que no es de precio, quedan.
                hace = lambda dias: datetime.now(timezone.utc) - timedelta(days=dias)  # noqa: E731
                for tipo, dias in (("precio_baja", 31), ("precio_cambio", 40), ("precio_sube", 5),
                                   ("campaign_alert", 60)):
                    s.add(Notificacion(user_id=u.id, tipo=tipo, mensaje="antes", created_at=hace(dias)))
                await s.commit()

            assert await ws._execute_check(desde=desde) is True

            async with Sesion() as s:
                async def cuantos(modelo, item_id):
                    return (await s.execute(select(func.count()).select_from(modelo)
                                            .where(modelo.watchlist_item_id == item_id))).scalar()

                estado = {}
                for clave, item_id in ids.items():
                    it = await s.get(WatchlistItem, item_id)
                    historial = (await s.execute(select(WatchlistPrecioHistorial.sucursal_id).where(
                        WatchlistPrecioHistorial.watchlist_item_id == item_id))).scalars().all()
                    estado[clave] = (it.precio_actual, it.precio_lista, it.ultimo_chequeo is not None,
                                     tuple(historial), await cuantos(Notificacion, item_id))
                estado["avisos de antes"] = sorted((await s.execute(
                    select(Notificacion.tipo).where(Notificacion.user_id == u.id, Notificacion.mensaje == "antes")
                )).scalars())
                return estado
        finally:
            await trans.rollback()
            await conn.close()
            await engine.dispose()

    return asyncio.run(prueba()), sorted(de_a_uno)


@con_base
def test_el_chequeo_diario_por_lotes_y_uno_por_uno_terminan_igual(monkeypatch):
    estado, de_a_uno = _chequeo_entero(monkeypatch)
    # Solo El Dorado (su consulta falló) y LOi (sin lote) se buscaron de a uno.
    assert de_a_uno == ["105551", "777", "90839"]
    # Lo que volvió en el lote y lo de a uno: precio nuevo, historial (con su
    # sucursal) y aviso.
    assert estado["gdu"] == (90.0, 100.0, True, ("101",), 1)
    assert estado["dorado"] == (180.0, None, True, ("eldoradouy2099",), 1)
    # «No está cargado en esta sucursal», por lote y de a uno: sin precio, sin aviso.
    assert estado["tata"] == estado["dorado2"] == (None, None, True, (), 0)
    # No está en ninguna, por lote y de a uno: chequeado, con su último precio.
    assert estado["devoto"] == estado["loi"] == (100.0, None, True, (), 0)
    # Los avisos de precio de más de 30 días se borraron; lo demás quedó.
    assert estado["avisos de antes"] == ["campaign_alert", "precio_sube"]


@con_base
def test_un_item_que_falla_no_corta_el_chequeo_de_los_demas(monkeypatch):
    original = ws.aplicar_chequeo

    async def aplicar(db, item, encontrado):
        if item.nombre == "gdu":
            raise RuntimeError("falla a propósito")
        await original(db, item, encontrado)

    estado, de_a_uno = _chequeo_entero(monkeypatch, aplicar)
    assert estado["gdu"] == (100.0, None, False, (), 0)   # el que falló queda como estaba
    assert de_a_uno == ["105551", "777", "90839"]
    assert estado["dorado"] == (180.0, None, True, ("eldoradouy2099",), 1)
    assert estado["tata"] == estado["dorado2"] == (None, None, True, (), 0)
    assert estado["devoto"] == estado["loi"] == (100.0, None, True, (), 0)


@con_base
def test_por_tandas_termina_igual(monkeypatch):
    """Por tandas chicas (14/12/2026: con los ~39.000 juntos el servidor se
    quedaba sin memoria), lo mismo que de una."""
    monkeypatch.setattr(ws, "TANDA", 2)
    monkeypatch.setattr(ws, "_MINIMO_POR_TANDA", 1)
    estado, de_a_uno = _chequeo_entero(monkeypatch)
    assert de_a_uno == ["105551", "777", "90839"]
    assert estado["gdu"] == (90.0, 100.0, True, ("101",), 1)
    assert estado["dorado"] == (180.0, None, True, ("eldoradouy2099",), 1)
    assert estado["tata"] == estado["dorado2"] == (None, None, True, (), 0)
    assert estado["devoto"] == estado["loi"] == (100.0, None, True, (), 0)


@con_base
def test_entre_tandas_espera_a_las_campanas(monkeypatch):
    """Si está corriendo el scrapeo de las campañas (o el de los lunes), el
    chequeo espera entre tanda y tanda: los dos juntos no entran en la memoria."""
    monkeypatch.setattr(ws, "TANDA", 2)
    monkeypatch.setattr(ws, "_MINIMO_POR_TANDA", 1)
    monkeypatch.setattr(ws, "_PAUSA_SI_HAY_OTRA", 0)
    respuestas = iter(["las campañas de la competencia", "las campañas de la competencia"])
    preguntas = []

    async def otra():
        preguntas.append(1)
        return next(respuestas, None)
    monkeypatch.setattr(ws, "_hay_otra_corrida_pesada", otra)
    estado, _ = _chequeo_entero(monkeypatch)
    assert estado["gdu"] == (90.0, 100.0, True, ("101",), 1)
    assert estado["dorado"] == (180.0, None, True, ("eldoradouy2099",), 1)
    # Los 6 de la lista van en 2 tandas: una pregunta por tanda y dos más mientras esperaba.
    assert len(preguntas) == 2 + 2 and next(respuestas, None) is None


@con_base
def test_despues_de_un_reinicio_sigue_donde_quedo(monkeypatch):
    """Con el turno de hoy, solo lo que no se miró desde entonces: ni se vuelve
    a buscar ni se vuelve a avisar lo que ya estaba."""
    desde = datetime(2020, 1, 1, tzinfo=timezone.utc)
    estado, de_a_uno = _chequeo_entero(monkeypatch, desde=desde, mirados=("gdu", "dorado"))
    assert de_a_uno == ["777", "90839"]
    assert estado["gdu"] == (100.0, None, True, (), 0)
    assert estado["dorado"] == (100.0, None, True, (), 0)
    assert estado["tata"] == estado["dorado2"] == (None, None, True, (), 0)


@con_base
def test_cada_tanda_va_aparte_en_su_turno_y_si_falla_se_repite(monkeypatch):
    """Cada tanda, en un proceso aparte (app.jobs.chequeo_de_precios) y de a un
    trabajo pesado por vez. Si una se corta, se repite una vez solo con lo que no
    se miró; el resultado es el mismo que de una."""
    from app.core import aparte

    monkeypatch.setattr(ws, "TANDA", 3)
    monkeypatch.setattr(ws, "_MINIMO_POR_TANDA", 1)
    pedidos = []

    async def correr(nombre, modulo, entrada=None, tope_s=0):
        pedidos.append((nombre, modulo, aparte.ocupado(), dict(entrada)))
        if "tienda_inglesa" in entrada:
            return {"ok": True, "codigo": 0, "resultado": {"ok": True, "relaciones": 0}, "segundos": 0}
        if len(pedidos) == 1:   # la primera se corta sin hacer nada
            return {"ok": False, "codigo": -9, "resultado": None, "segundos": 0}
        desde = datetime.fromisoformat(entrada["desde"]) if entrada["desde"] else None
        hecho = await ws.chequear_tanda(entrada["tanda"], desde)
        return {"ok": True, "codigo": 0, "resultado": {"ok": True, **hecho}, "segundos": 0}

    estado, de_a_uno = _chequeo_entero(monkeypatch, correr_aparte=correr)
    assert estado["gdu"] == (90.0, 100.0, True, ("101",), 1)
    assert estado["dorado"] == (180.0, None, True, ("eldoradouy2099",), 1)
    assert estado["tata"] == estado["dorado2"] == (None, None, True, (), 0)
    assert estado["devoto"] == estado["loi"] == (100.0, None, True, (), 0)
    assert de_a_uno == ["105551", "777", "90839"]
    tandas = [p for p in pedidos if "tanda" in p[3]]
    assert all(m == ws.TRABAJO for _, m, _, _ in pedidos)
    # 6 productos de a 3: 2 tandas, la primera dos veces (la segunda vez, solo lo que no se miró).
    assert [n for n, *_ in tandas] == ["el chequeo de precios (tanda 1 de 2)",
                                       "el chequeo de precios (tanda 1 de 2, otra vez)",
                                       "el chequeo de precios (tanda 2 de 2)"]
    assert tandas[0][3]["desde"] is None and tandas[1][3]["desde"] is not None
    assert tandas[0][3]["tanda"] == tandas[1][3]["tanda"]
    # Cada una con el turno tomado (nada pesado corre a la vez).
    assert [o for _, _, o, _ in tandas] == ["el chequeo de precios (tanda 1 de 2)"] * 2 + [
        "el chequeo de precios (tanda 2 de 2)"]
    assert pedidos[-1][2] == "el precio de Tienda Inglesa de los relacionados"
    assert aparte.ocupado() is None
