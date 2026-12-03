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
from dataclasses import asdict
from datetime import datetime, timezone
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
    assert pc.sitio_para("Pigalle", "123", None) is None         # sin consulta en lote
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
                    ("241015", "3005"): None}
        if sitio == "Ta-Ta":
            # La simulación no trae nombre ni link: se completan con los del ítem.
            return {("9335", "tatauyrivera"): ProductRecord(tienda="Ta-Ta", url="", precio=25.0, precio_lista=35.0,
                                                            sku="9335", sucursal_id="tatauyrivera")}
        raise RuntimeError("El Dorado no contestó")

    monkeypatch.setattr(pc, "consultar", consultar)
    items = [
        _item(1, "Disco", "160399", "101"),
        _item(2, "Devoto", "241015", "3005"),
        _item(3, "Ta-Ta", "9335", "tatauyrivera"),
        _item(4, "ElDorado", "105551", "eldoradouy470"),   # su consulta falla: uno por uno
        _item(5, "Pigalle", "777"),                       # sin consulta en lote
        _item(6, "Disco", "160399", None),                # sin sucursal
    ]
    salida = asyncio.run(ws.chequear_por_lotes(items))
    assert pedidos == {"GDU": [("160399", "101"), ("241015", "3005")], "Ta-Ta": [("9335", "tatauyrivera")],
                       "ElDorado": [("105551", "eldoradouy470")]}
    assert set(salida) == {1, 2, 3}
    assert salida[1].precio == 90.0
    assert salida[2] is None   # no está cargado en esa sucursal
    assert (salida[3].precio, salida[3].nombre, salida[3].url) == (25.0, "Producto 3", "https://ejemplo.test/3")


# ── Un lote con faltantes, uno que falla y uno vacío ─────────────────────────

def test_un_lote_que_falla_o_vuelve_vacio_va_uno_por_uno(monkeypatch):
    def pedir(lote, sesion, cache_dir):
        sucursal = lote[0][1]
        if sucursal == "tatauysalto":
            raise RuntimeError("HTTP 503")
        if sucursal == "tatauyrocha":
            return {par: None for par in lote}   # vacío entero: sospechoso
        # Rivera: vuelve el primero; el segundo no está cargado ahí.
        return {lote[0]: ProductRecord(tienda="Ta-Ta", url="", precio=158.0, sku=lote[0][0]), lote[1]: None}

    monkeypatch.setitem(pc.SITIOS, "Ta-Ta", pc._Sitio(100, "sucursal", pedir))
    pares = [("2770", "tatauyrivera"), ("8451", "tatauyrivera"), ("2770", "tatauysalto"), ("2770", "tatauyrocha")]
    salida = pc.consultar("Ta-Ta", pares, DIR)
    assert salida[("2770", "tatauyrivera")].precio == 158.0
    assert salida[("8451", "tatauyrivera")] is None
    assert ("2770", "tatauysalto") not in salida and ("2770", "tatauyrocha") not in salida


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


def _lo_que_usa_aplicar_chequeo(rec):
    return (rec.precio, rec.precio_lista, rec.moneda)


def test_gdu_por_lote_da_el_mismo_registro_que_de_a_uno(monkeypatch):
    catalogo = {
        "160399": {"id": "160399", "description": {"name": "Refresco COCA COLA 1 L Retornable"},
                   "barcodes": [{"barcode": "7730197001001"}],
                   "dynamicFields": [{"fieldName": "FILTER|Categoría", "fieldValue": "Refrescos"}]},
        "500001": {"id": "500001", "description": {"name": "Microondas"}, "barcodes": [],
                   "dynamicFields": [{"fieldName": "FRONT_BACKEND|precioDolar", "fieldValue": "true"}]},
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
    monkeypatch.setattr(gdu, "_get_cotizacion_compra", lambda d: 40.0)

    items = [_item(1, "Disco", "160399", "101", termino_busqueda="160399"),
             _item(2, "Devoto", "160399", "3005", termino_busqueda="160399"),
             _item(3, "Disco", "500001", "101", termino_busqueda="500001", moneda="USD")]
    por_lote = asyncio.run(ws.chequear_por_lotes(items))
    for it in items:
        de_a_uno = asyncio.run(ws.chequear_item(it))
        assert asdict(por_lote[it.id]) == asdict(de_a_uno)
    assert _lo_que_usa_aplicar_chequeo(por_lote[1]) == (90.0, 100.0, "UYU")
    assert _lo_que_usa_aplicar_chequeo(por_lote[3]) == (165.0, None, "USD")


def test_ta_ta_por_lote_da_lo_mismo_que_de_a_uno(monkeypatch):
    nodo = {"name": "Coca-Cola Zero Azúcar 250 ml", "sku": "9335", "gtin": "7730197002000",
            "brand": {"name": "Coca-Cola"}, "slug": "coca-cola-zero-azucar-250-ml-1000049919-9335",
            "offers": {"lowPrice": 25, "offers": [{"price": 25, "listPrice": 35}]}}
    monkeypatch.setattr(ls, "_tata_get", lambda url: {"data": {"search": {"products": {"edges": [{"node": nodo}]}}}})

    def post(sesion, url, **kw):
        assert "tatauy.vtexcommercestable.com.br" in url and kw["params"] == {"sc": "4"}
        assert kw["json"]["items"] == [{"id": "9335", "quantity": 1, "seller": "tatauyrivera"}]
        return _Resp({"items": [{"id": "9335", "seller": "tatauyrivera", "availability": "available",
                                 "price": 2500, "listPrice": 3500, "sellingPrice": 2500}]})

    monkeypatch.setattr(pc, "_post", post)
    item = _item(1, "Ta-Ta", "9335", "tatauyrivera", termino_busqueda="coca cola zero",
                 nombre=nodo["name"], url=f"https://www.tata.com.uy/{nodo['slug']}/p")
    de_a_uno = asyncio.run(ws.chequear_item(item))
    por_lote = asyncio.run(ws.chequear_por_lotes([item]))[1]
    assert _lo_que_usa_aplicar_chequeo(por_lote) == _lo_que_usa_aplicar_chequeo(de_a_uno) == (25.0, 35.0, "UYU")
    for campo in ("tienda", "nombre", "url", "sku", "sucursal_id", "sucursal_nombre"):
        assert getattr(por_lote, campo) == getattr(de_a_uno, campo), campo


def test_ta_ta_toma_el_precio_y_no_el_del_carrito(monkeypatch):
    # Por kilo: sellingPrice es el precio × 1,4 kg; el buscador muestra `price`.
    monkeypatch.setattr(pc, "_post", lambda s, url, **kw: _Resp({"items": [
        {"id": "13220", "seller": "tatauymontevideo", "availability": "available", "price": 19900,
         "listPrice": 22900, "sellingPrice": 27860, "unitMultiplier": 1.4},
        {"id": "6187", "seller": "tatauymontevideo", "availability": "withoutStock", "price": 2200, "listPrice": 2200},
    ]}))
    salida = pc.consultar("Ta-Ta", [("13220", "tatauymontevideo"), ("6187", "tatauymontevideo")], DIR)
    assert _lo_que_usa_aplicar_chequeo(salida[("13220", "tatauymontevideo")]) == (199.0, 229.0, "UYU")
    assert salida[("6187", "tatauymontevideo")] is None   # sin stock: no está cargado ahí


def test_el_dorado_por_lote_da_lo_mismo_que_de_a_uno(monkeypatch):
    producto_is = {"linkText": "refresco-coca-cola-zero-250cc", "productName": "Refresco Coca Cola Zero 250Cc",
                   "brand": "Coca Cola", "categories": ["/Bebidas/Refrescos/"],
                   "items": [{"itemId": "3886", "referenceId": [{"Key": "RefId", "Value": "1583512"}], "ean": "7730197",
                              "sellers": [{"commertialOffer": {"Price": 25.0, "ListPrice": 35.0, "AvailableQuantity": 10}}]}]}
    pedidos_catalogo = []

    def get(url, params, timeout=8, fast_fail=False):
        if "catalog_system" in url:
            pedidos_catalogo.append(params)
            return _Resp([{"items": [{"itemId": "3886", "referenceId": [{"Key": "RefId", "Value": "1583512"}]}]}])
        return _Resp({"products": [producto_is]})

    monkeypatch.setattr(eldorado, "_get", get)
    monkeypatch.setattr(pc, "_SKU_DE_REFID", {})

    vendedores = []

    def post(sesion, url, **kw):
        assert url.startswith("https://www.eldorado.com.uy/")
        [pedido] = kw["json"]["items"]
        assert pedido["id"] == "3886"   # el skuId, no el RefId
        vendedores.append(pedido["seller"])
        return _Resp({"items": [{"id": "3886", "seller": pedido["seller"], "availability": "available",
                                 "price": 2500, "listPrice": 3500}]})

    monkeypatch.setattr(pc, "_post", post)
    item = _item(1, "ElDorado", "1583512", "eldoradouy470", termino_busqueda="coca cola zero",
                 nombre=producto_is["productName"], url="https://www.eldorado.com.uy/refresco-coca-cola-zero-250cc/p")
    de_a_uno = asyncio.run(ws.chequear_item(item))
    por_lote = asyncio.run(ws.chequear_por_lotes([item]))[1]
    assert _lo_que_usa_aplicar_chequeo(por_lote) == _lo_que_usa_aplicar_chequeo(de_a_uno) == (25.0, 35.0, "UYU")
    for campo in ("tienda", "nombre", "url", "sku", "sucursal_id", "sucursal_nombre"):
        assert getattr(por_lote, campo) == getattr(de_a_uno, campo), campo
    # El RefId → skuId queda sabido: otra sucursal no lo vuelve a preguntar.
    asyncio.run(ws.chequear_por_lotes([_item(2, "ElDorado", "1583512", "eldoradouy2610")]))
    assert len(pedidos_catalogo) == 1 and vendedores == ["eldoradouy470", "eldoradouy2610"]


def test_el_dorado_un_refid_que_el_catalogo_no_conoce_va_uno_por_uno(monkeypatch):
    monkeypatch.setattr(eldorado, "_get", lambda url, params, **kw: _Resp([]))
    monkeypatch.setattr(pc, "_SKU_DE_REFID", {"1583512": "3886"})
    monkeypatch.setattr(pc, "_post", lambda s, url, **kw: _Resp({"items": [
        {"id": "3886", "seller": "eldoradouy470", "availability": "available", "price": 2500, "listPrice": 2500}]}))
    salida = pc.consultar("ElDorado", [("1583512", "eldoradouy470"), ("noexiste", "eldoradouy470")], DIR)
    assert salida[("1583512", "eldoradouy470")].precio == 25.0
    assert ("noexiste", "eldoradouy470") not in salida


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
    de_a_uno = asyncio.run(ws.chequear_item(item))
    salida = asyncio.run(ws.chequear_por_lotes([item, _item(2, "FarmaShop", "999")]))
    assert _lo_que_usa_aplicar_chequeo(salida[1]) == _lo_que_usa_aplicar_chequeo(de_a_uno) == (150, 172, "UYU")
    for campo in ("tienda", "nombre", "url", "sku"):
        assert getattr(salida[1], campo) == getattr(de_a_uno, campo), campo
    assert salida[2] is None   # no está cargado


# ── El chequeo entero, con una base de verdad ────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


_ITEMS_DE_LA_LISTA = {"gdu": ("Disco", "160399", "101"), "tata": ("Ta-Ta", "9335", "tatauyrivera"),
                      "dorado": ("ElDorado", "105551", "eldoradouy470"), "pigalle": ("Pigalle", "777", None)}


def _consultar_de_mentira(sitio, pares, cache_dir):
    if sitio == "GDU":
        return {("160399", "101"): ProductRecord(tienda="Disco", url="u", nombre="Coca", precio=90.0,
                                                 precio_lista=100.0, sku="160399", sucursal_id="101")}
    if sitio == "Ta-Ta":
        return {("9335", "tatauyrivera"): None}   # no está cargado en Rivera
    raise RuntimeError("El Dorado no contestó")


def _chequeo_entero(monkeypatch, aplicar=None):
    """Siembra una lista con _ITEMS_DE_LA_LISTA (todos a $100), corre el
    chequeo diario y devuelve, por ítem, (precio, precio de lista, último
    chequeo, cuántos en el historial, cuántos avisos), y los SKU que se
    buscaron de a uno."""
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.security import hash_password
    from app.models.notificacion import Notificacion
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from app.services import dona_tina_precios, relacionados

    de_a_uno = []

    async def chequear_item(item):
        de_a_uno.append(item.sku)
        if item.tienda == "ElDorado":
            return ProductRecord(tienda="ElDorado", url="u", precio=180.0, sku=item.sku)
        return None   # Pigalle: no lo encontró

    async def explicar(*a, **kw):
        return "cambió el precio"

    async def poner_al_dia_ti(db):
        return 0

    def sin_redis():
        raise RuntimeError("sin Redis")

    monkeypatch.setattr(pc, "consultar", _consultar_de_mentira)
    monkeypatch.setattr(ws, "chequear_item", chequear_item)
    monkeypatch.setattr(ws, "get_redis", sin_redis)
    monkeypatch.setattr(dona_tina_precios, "explicar_cambio_precio", explicar)
    monkeypatch.setattr(relacionados, "poner_al_dia_ti", poner_al_dia_ti)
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
                                       moneda="UYU")
                    s.add(it)
                    await s.flush()
                    ids[clave] = it.id
                await s.commit()

            await ws._execute_check()

            async with Sesion() as s:
                async def cuantos(modelo, item_id):
                    return (await s.execute(select(func.count()).select_from(modelo)
                                            .where(modelo.watchlist_item_id == item_id))).scalar()

                estado = {}
                for clave, item_id in ids.items():
                    it = await s.get(WatchlistItem, item_id)
                    estado[clave] = (it.precio_actual, it.precio_lista, it.ultimo_chequeo is not None,
                                     await cuantos(WatchlistPrecioHistorial, item_id),
                                     await cuantos(Notificacion, item_id))
                return estado
        finally:
            await trans.rollback()
            await conn.close()
            await engine.dispose()

    return asyncio.run(prueba()), sorted(de_a_uno)


@con_base
def test_el_chequeo_diario_por_lotes_y_uno_por_uno_terminan_igual(monkeypatch):
    estado, de_a_uno = _chequeo_entero(monkeypatch)
    # Solo El Dorado (su consulta falló) y Pigalle (sin lote) se buscaron de a uno.
    assert de_a_uno == ["105551", "777"]
    # Lo que volvió en el lote y lo de a uno: precio nuevo, historial y aviso.
    assert estado["gdu"] == (90.0, 100.0, True, 1, 1)
    assert estado["dorado"] == (180.0, None, True, 1, 1)
    # El que no está cargado en esa sucursal (lote) y el que no se encontró
    # (de a uno) quedan igual: chequeado, con su último precio, sin aviso.
    assert estado["tata"] == estado["pigalle"] == (100.0, None, True, 0, 0)


@con_base
def test_un_item_que_falla_no_corta_el_chequeo_de_los_demas(monkeypatch):
    original = ws.aplicar_chequeo

    async def aplicar(db, item, encontrado):
        if item.nombre == "gdu":
            raise RuntimeError("falla a propósito")
        await original(db, item, encontrado)

    estado, de_a_uno = _chequeo_entero(monkeypatch, aplicar)
    assert estado["gdu"] == (100.0, None, False, 0, 0)   # el que falló queda como estaba
    assert de_a_uno == ["105551", "777"]
    assert estado["dorado"] == (180.0, None, True, 1, 1)
    assert estado["tata"] == estado["pigalle"] == (100.0, None, True, 0, 0)
