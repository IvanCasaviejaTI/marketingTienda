"""Los precios, iguales a los que muestra la web (Ivan, 09/12/2026: «lo más importante es que los
precios correspondan realmente a los precios que se muestran en la web… que no caigamos en lo mismo que
teníamos hace unos días, de que había diferencias entre los precios del scrapeo y los de las webs»).

Lo que encontró el control de esa noche (15 productos al azar de cada cadena del scrapeo total,
consultados con el código del chequeo diario), cada cosa con su arreglo y con respuestas reales de cada
sitio, recortadas (tests/data):

- San Roque: su buscador muestra los medicamentos con el precio con receta (532 «Ginplus 500mg 10
  Comprimidos»); la ficha y el listado del catálogo, el de todos (709).
- Pigalle: la búsqueda no traía el SKU del scrapeo (32887); ahora usa el GraphQL, como el scrapeo.
- CoverCompany: la búsqueda daba el número del producto (9090466087125); el scrapeo, el SKU de cada
  variante (23485). Ahora los dos, el de la variante.
- Electrohogar: sin SKU en el sitio, el scrapeo guarda el id (395955) y la búsqueda nada.
- LOi no estaba en el chequeo diario.
- Un ítem con un código viejo se arregla solo con el del mismo nombre.
- El control de los lunes (verificar_precios.py) y lo que dice el veredicto.

Sin internet: cada sitio es de mentira.
"""
import asyncio
import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import watchlist_service as ws
from app.services.scraper import cotizaciones
from app.services.scraper import live_search as ls
from app.services.scraper import por_codigo as pc
from app.services.scraper.adapters import ProductRecord

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scrapeo_total as st  # noqa: E402
import verificar_precios as vp  # noqa: E402
import veredicto_scrapeo as vs  # noqa: E402

DATOS = Path(__file__).resolve().parent / "data"
GINPLUS = "https://www.sanroque.com.uy/catalogo/ginplus-500mg-10-comprimidos_50900_50900"


def _texto(nombre: str) -> str:
    return (DATOS / nombre).read_text(encoding="utf-8")


def _json(nombre: str):
    return json.loads(_texto(nombre))


class _Resp:
    def __init__(self, datos=None, status=200, text=""):
        self._datos, self.status_code, self.text, self.headers = datos, status, text, {}

    def json(self):
        return self._datos

    def raise_for_status(self):
        if self.status_code >= 400:
            raise ls._requests.exceptions.HTTPError(f"HTTP {self.status_code}", response=self)


def _con_cotizacion(monkeypatch, sitio: str, valor: float) -> None:
    monkeypatch.setitem(cotizaciones.LECTORES, sitio, lambda: valor)
    cotizaciones.olvidar()


# ── San Roque: el precio de la ficha, no el de la compra con receta ──────────

def test_la_ficha_de_san_roque_tiene_el_precio_para_todos():
    """En la ficha, «precio venta» es 709; 532 es el de Itaú (al lado) y también el de la compra con
    receta (data-pricePriv). Los productos relacionados de abajo tienen su propio «precio venta»."""
    pagina = _texto("fenicio_ficha_sanroque.html")
    assert 'data-pricePriv="532"' in pagina and "Itaú 25%" in pagina and "Fortilac" in pagina
    p = ls.fenicio_ficha(pagina, "SanRoque", GINPLUS)
    assert (p["sku"], p["nombre"], p["precio"], p["precio_lista"], p["moneda"]) == \
        ("5090050900", "Ginplus 500mg 10 Comprimidos", 709.0, None, "UYU")
    assert p["url"] == GINPLUS and p["marca"] == "Baliarda"
    assert ls.fenicio_ficha("<html>la portada, sin ficha</html>", "SanRoque") is None


def _san_roque(monkeypatch, ficha=None, pedidos=None):
    """El autocompletar de San Roque (el de verdad: 532) y la ficha del producto (709)."""
    def get(url, params=None, **kw):
        if pedidos is not None:
            pedidos.append(url)
        if url == f"{ls.SANROQUE_BASE}/ajax":
            return _Resp(_json("fenicio_sugerencias_sanroque.json"))
        assert url == GINPLUS and params == {"js": 1}
        return ficha() if ficha else _Resp(text=_texto("fenicio_ficha_sanroque.html"))
    monkeypatch.setattr(ls._requests, "get", get)


def test_la_busqueda_de_san_roque_da_el_precio_de_la_ficha(monkeypatch):
    sugerencia = _json("fenicio_sugerencias_sanroque.json")["datos"][0]
    assert '<span class="monto">532</span>' in sugerencia["prV"]   # lo que da su autocompletar
    _san_roque(monkeypatch)
    [rec] = ls.buscar_sanroque("Ginplus 500mg 10 Comprimidos")
    assert (rec.sku, rec.precio, rec.precio_lista, rec.moneda, rec.url) == ("5090050900", 709.0, None, "UYU", GINPLUS)


def test_si_la_ficha_no_se_lee_el_producto_no_va_y_si_no_se_lee_ninguna_la_cadena_fallo(monkeypatch):
    """Un precio que no es el de la web es peor que uno que falta."""
    _san_roque(monkeypatch, ficha=lambda: _Resp({}, 503))
    with pytest.raises(ls.FallaDeCadena):
        ls.buscar_sanroque("Ginplus 500mg 10 Comprimidos")
    _san_roque(monkeypatch, ficha=lambda: _Resp(text="<html>no es una ficha</html>"))
    assert ls.buscar_sanroque("Ginplus 500mg 10 Comprimidos") == []


def test_las_otras_fenicio_no_leen_la_ficha_al_buscar(monkeypatch):
    """Su autocompletar tiene el precio de la ficha (15 de 15 en el control): un pedido por búsqueda."""
    pedidos = []
    datos = {"datos": [{"t": "a", "nom": "Canasto Haixing", "url": f"{ls.ELCLON_BASE}/catalogo/canasto_1_2",
                        "prV": '<span class="sim">$</span> <span class="monto">179</span>', "codVar": "12"}]}
    monkeypatch.setattr(ls._requests, "get", lambda url, **kw: pedidos.append(url) or _Resp(datos))
    [rec] = ls.buscar_elclon("canasto haixing")
    assert rec.precio == 179.0 and pedidos == [f"{ls.ELCLON_BASE}/ajax"]


# ── El chequeo diario, por el link del producto ──────────────────────────────

def _item(tienda, sku, nombre="Producto", url="", **kw):
    datos = dict(id=1, watchlist_id=1, tienda=tienda, sku=sku, sucursal_id=None, nombre=nombre, url=url,
                 termino_busqueda=nombre, precio_actual=100.0, precio_lista=None, moneda="UYU", ultimo_chequeo=None)
    return SimpleNamespace(**{**datos, **kw})


def test_el_chequeo_de_san_roque_lee_la_ficha_del_link(monkeypatch):
    """Un pedido por producto, a la página que ve la gente; sin el autocompletar (trae 3 como mucho, y
    los que no entraban en esos 3 no aparecían nunca: 2 de 15 de San Roque en el control)."""
    pedidos = []
    _san_roque(monkeypatch, pedidos=pedidos)
    rec = asyncio.run(ws.chequear_item(_item("SanRoque", "5090050900", "Ginplus 500mg 10 Comprimidos", GINPLUS)))
    assert (rec.sku, rec.precio) == ("5090050900", 709.0)
    assert pedidos == [GINPLUS]


def test_si_el_link_no_trae_el_producto_va_por_la_busqueda(monkeypatch):
    llamadas = []
    monkeypatch.setitem(ls.POR_LINK, "SanRoque", lambda url, tienda: [])
    rec = ProductRecord(tienda="SanRoque", url=GINPLUS, nombre="Ginplus", precio=709.0, sku="5090050900")
    monkeypatch.setitem(ws._BUSCAR_POR_CADENA, "SanRoque", lambda termino: llamadas.append(termino) or [rec])
    assert asyncio.run(ws.chequear_item(_item("SanRoque", "5090050900", "Ginplus", GINPLUS))) is rec
    assert llamadas == ["Ginplus"]
    # Un link de otro sitio no se lee.
    assert ls.leer_link("SanRoque", "https://otro.sitio/catalogo/x") is None
    assert ls.leer_link("Ta-Ta", "https://www.tata.com.uy/x/p") is None


# ── Pigalle: el mismo SKU que el scrapeo ─────────────────────────────────────

def _magento_de_mentira(monkeypatch, datos: dict, pedidos: list | None = None):
    """El GraphQL de una búsqueda: la página 1 con los productos y las demás vacías, como el sitio."""
    def post(url, json, headers, timeout):
        if pedidos is not None:
            pedidos.append((url, json["variables"]["search"]))
        if json["variables"]["currentPage"] == 1:
            return _Resp(datos)
        return _Resp({"data": {"products": {"total_count": 3, "items": []}}})
    monkeypatch.setattr(ls._requests, "post", post)


def test_pigalle_busca_en_el_graphql_con_el_sku_del_scrapeo(monkeypatch):
    pedidos = []
    _magento_de_mentira(monkeypatch, _json("magento_pigalle.json"), pedidos)
    recs = ls.buscar_pigalle("ELITE PAÑUELOS FACIAL CUBO PREMIUM TRIPLE HOJA 60 uni.")
    elite = next(r for r in recs if r.sku == "32887")
    assert (elite.nombre, elite.precio, elite.precio_lista, elite.moneda) == \
        ("ELITE PAÑUELOS FACIAL CUBO PREMIUM TRIPLE HOJA 60 uni.", 145, 172, "UYU")
    # El link, como lo arma el scrapeo (sin «.html» en Pigalle).
    assert elite.url == f"{ls._PIGALLE_BASE}/elite-panuelos-facial-cubo-premium-triple-hoja-60-uni"
    assert set(pedidos) == {(f"{ls._PIGALLE_BASE}/graphql", "ELITE PAÑUELOS FACIAL CUBO PREMIUM TRIPLE HOJA 60 uni.")}


def test_pigalle_con_un_numero_trae_el_de_ese_sku(monkeypatch):
    """«Buscar gemelos» busca el número de la ficha de cada cadena."""
    _magento_de_mentira(monkeypatch, _json("magento_pigalle.json"))
    [rec] = ls.buscar_pigalle("32887")
    assert (rec.sku, rec.relevancia) == ("32887", 100.0)


def test_pigalle_pide_una_sola_pagina(monkeypatch):
    """2 a 3 s por página: los 50 más parecidos alcanzan (con «shampoo», 507, serían 6 páginas)."""
    datos = _json("magento_pigalle.json")
    datos["data"]["products"]["total_count"] = 507
    pedidos = []
    _magento_de_mentira(monkeypatch, datos, pedidos)
    assert ls.buscar_pigalle("ELITE PAÑUELOS") and len(pedidos) == 1


def test_si_el_graphql_de_pigalle_falla_queda_su_autocompletar(monkeypatch):
    """Como contestaba antes («Internal server error», con 200): no es que no tiene nada."""
    monkeypatch.setattr(ls._requests, "post", lambda *a, **kw: _Resp(
        {"errors": [{"message": "Internal server error"}], "data": {"products": None}}))
    monkeypatch.setattr(ls._requests, "get", lambda url, **kw: _Resp(_json("magento_pigalle_sugerencias.json")))
    recs = ls.buscar_pigalle("ELITE PAÑUELOS FACIAL")
    elite = next(r for r in recs if r.nombre.startswith("ELITE PAÑUELOS FACIAL CUBO"))
    assert (elite.precio, elite.precio_lista, elite.sku) == (145.0, 172.0, None)
    # Y en Mosca, que no tiene otro camino, es una falla de la cadena.
    with pytest.raises(ls.FallaDeCadena):
        ls.buscar_mosca("cuaderno")


def test_pigalle_va_en_el_chequeo_en_lote_como_farmashop(monkeypatch):
    assert pc.sitio_para("Pigalle", "32887", None) == "Pigalle"
    producto = _json("magento_pigalle.json")["data"]["products"]["items"][0]

    def post(sesion, url, **kw):
        assert url == f"{ls._PIGALLE_BASE}/graphql" and 'p0: products(search: "32887"' in kw["json"]["query"]
        return _Resp({"data": {"p0": {"items": [producto]}, "p1": {"items": []}}})

    monkeypatch.setattr(pc, "_post", post)
    salida = pc._lote_magento("Pigalle", [("32887", None), ("17850", None)], None, None)
    rec = salida[("32887", None)]
    assert (rec.sku, rec.precio, rec.precio_lista) == ("32887", 145, 172)
    assert rec.url == f"{ls._PIGALLE_BASE}/elite-panuelos-facial-cubo-premium-triple-hoja-60-uni"
    assert salida[("17850", None)] is None


# ── CoverCompany: el SKU de cada variante, en la búsqueda y en el scrapeo ────

def test_un_producto_de_shopify_es_un_registro_por_variante(monkeypatch):
    _con_cotizacion(monkeypatch, "CoverCompany", 41.0)
    recs = ls.registros_shopify(_json("shopify_covercompany_producto.json")["product"], "CoverCompany",
                                ls.COVERCOMPANY_BASE)
    assert len(recs) == 6
    crema = next(r for r in recs if r.sku == "23485")
    assert (crema.nombre, crema.precio, crema.precio_lista, crema.moneda) == \
        ("Case Silicona Wave Para Iphone 13 Pro - CREMA", 9.99, None, "USD")
    assert crema.url == f"{ls.COVERCOMPANY_BASE}/products/case-silicona-wave-para-iphone-13-pro"
    assert crema.marca == "Compatible con Apple" and crema.categoria == "Cases Para Celulares"


def _covercompany(monkeypatch):
    producto = _json("shopify_covercompany_producto.json")

    def get(url, params=None, **kw):
        if url.endswith("/search/suggest.json"):
            return _Resp(_json("shopify_covercompany_sugerencias.json"))
        if url.endswith("/products/case-silicona-wave-para-iphone-13-pro.json"):
            return _Resp(producto)
        return _Resp({}, 404)   # el otro producto de la sugerencia ya no está
    monkeypatch.setattr(ls._requests, "get", get)
    _con_cotizacion(monkeypatch, "CoverCompany", 41.0)


def test_la_busqueda_de_covercompany_da_lo_mismo_que_el_scrapeo(monkeypatch, tmp_path):
    """Antes: un registro por producto con el número del producto (9090466087125), que no es ninguno de
    los del scrapeo, y el chequeo diario no encontraba nada de lo que se cargó del scrapeo."""
    _covercompany(monkeypatch)
    sugerencia = _json("shopify_covercompany_sugerencias.json")["resources"]["results"]["products"][0]
    assert sugerencia["id"] == 9090466087125 and sugerencia["variants"] == []
    en_vivo = ls.buscar_covercompany("Case Silicona Wave Para Iphone 13 Pro")

    paginas = iter([_json("shopify_covercompany_producto.json")["product"]])
    monkeypatch.setattr(st, "_pedir_pagina", lambda cadena, p, url, params, leer: [next(paginas)] if p == 1 else [])
    salida = st.Salida(tmp_path, "CoverCompany")
    st.bajar_shopify(salida, "CoverCompany", ls.COVERCOMPANY_BASE)
    salida.cerrar()
    filas = [json.loads(x) for x in salida.ruta.read_text(encoding="utf-8").splitlines()]

    def clave(sku, nombre, precio, moneda, url):
        return (sku, nombre, precio, moneda, url)
    assert {clave(r.sku, r.nombre, r.precio, r.moneda, r.url) for r in en_vivo} == \
        {clave(f["sku"], f["nombre"], f["precio"], f["moneda"], f["url"]) for f in filas}
    assert ("23485", "Case Silicona Wave Para Iphone 13 Pro - CREMA", 9.99, "USD",
            f"{ls.COVERCOMPANY_BASE}/products/case-silicona-wave-para-iphone-13-pro") in \
        {clave(r.sku, r.nombre, r.precio, r.moneda, r.url) for r in en_vivo}


def test_el_chequeo_de_covercompany_lee_el_producto_del_link(monkeypatch):
    _covercompany(monkeypatch)
    url = f"{ls.COVERCOMPANY_BASE}/products/case-silicona-wave-para-iphone-13-pro"
    rec = asyncio.run(ws.chequear_item(_item("CoverCompany", "23485", "x", url)))
    assert (rec.sku, rec.precio, rec.moneda) == ("23485", 9.99, "USD")
    # Un ítem guardado con el número del producto (la búsqueda de antes): todos sus colores cuestan lo
    # mismo, así que es ese precio, y desde ahora queda con el código de una variante.
    viejo = _item("CoverCompany", "9090466087125", "Case Silicona Wave Para Iphone 13 Pro", url, precio_actual=9.99,
                  moneda="USD")
    rec = asyncio.run(ws.chequear_item(viejo))
    assert rec.precio == 9.99 and rec.sku == "23386"
    asyncio.run(ws.aplicar_chequeo(SimpleNamespace(add=lambda x: None), viejo, rec))
    assert viejo.sku == "23386" and viejo.precio_actual == 9.99


# ── Electrohogar y LOi ───────────────────────────────────────────────────────

def test_electrohogar_sin_sku_va_el_id_como_en_el_scrapeo(monkeypatch):
    productos = _json("woocommerce_electrohogar.json")
    assert productos[0]["sku"] == ""
    monkeypatch.setattr(ls._requests, "get", lambda *a, **kw: _Resp(productos))
    [rec] = ls.buscar_electrohogar("SANDWICHERA 3 EN 1 UFESA")
    assert (rec.sku, rec.precio, rec.precio_lista, rec.moneda) == ("395955", 69.0, 78.0, "USD")


def test_electrohogar_va_en_el_chequeo_en_lote_por_su_id(monkeypatch):
    """Su búsqueda no encuentra algunos productos por el nombre entero (4 de 15 en el control en vivo,
    y hay dos «HORNO DE EMPOTRAR – SMARTLIFE»); por el id, sí, de a 100."""
    assert pc.sitio_para("Electrohogar", "395955", None) == "Electrohogar"
    assert pc.sitio_para("Electrohogar", "ABC-1", None) is None   # un SKU de verdad va de a uno
    pedidos = []

    def get(url, params=None, **kw):
        assert "headers" not in kw   # sin cabeceras propias: Wordfence le contesta 403 a un GET «JSON»
        pedidos.append((url, params))
        return _Resp(_json("woocommerce_electrohogar.json"))

    monkeypatch.setattr(pc.requests, "get", get)
    salida = pc._lote_woocommerce("Electrohogar", [("395955", None), ("390176", None)], None, None)
    rec = salida[("395955", None)]
    assert (rec.sku, rec.nombre, rec.precio, rec.precio_lista, rec.moneda) == \
        ("395955", "SANDWICHERA 3 EN 1 UFESA", 69.0, 78.0, "USD")
    assert salida[("390176", None)] is None
    assert pedidos == [("https://electrohogar.uy/wp-json/wc/store/v1/products",
                        {"include": "395955,390176", "per_page": 2})]


def test_loi_esta_en_el_chequeo_diario_con_el_codigo_del_scrapeo():
    assert ws._BUSCAR_POR_CADENA["LOi"] is ls.buscar_loi
    assert ls.sku_loi({"product_sku": "017257", "product_id": 17694, "objectID": "17694"}) == "017257"
    assert ls.sku_loi({"product_id": 17694, "objectID": "17694"}) == "17694"
    assert ls.sku_loi({}) is None


# ── Un código viejo se arregla solo ──────────────────────────────────────────

def test_un_codigo_viejo_se_arregla_con_el_del_mismo_nombre(monkeypatch):
    """Ivan, 09/12/2026: que no quede «no aparece» para siempre. El del mismo nombre (sin entidades de
    HTML ni espacios de más), si es uno solo, y desde ahí el ítem queda con su código."""
    rec = ProductRecord(tienda="Pigalle", url="u", nombre="ELITE PAÑUELOS  FACIAL CUBO", precio=145.0, sku="32887")
    monkeypatch.setitem(ws._BUSCAR_POR_CADENA, "Pigalle", lambda termino: [rec])
    item = _item("Pigalle", "viejo", "elite pañuelos facial cubo", precio_actual=145.0)
    assert asyncio.run(ws.chequear_item(item)) is rec
    asyncio.run(ws.aplicar_chequeo(SimpleNamespace(add=lambda x: None), item, rec))
    assert item.sku == "32887"
    # El nombre tal cual lo guarda el scrapeo de WooCommerce («&#8211;»).
    rec2 = ProductRecord(tienda="Electrohogar", url="u", nombre="SECARROPAS – SAMSUNG", precio=749.0, sku="396067")
    monkeypatch.setitem(ws._BUSCAR_POR_CADENA, "Electrohogar", lambda termino: [rec2])
    assert asyncio.run(ws.chequear_item(_item("Electrohogar", "x", "SECARROPAS &#8211; SAMSUNG"))) is rec2


def test_dos_con_el_mismo_nombre_no_se_adivina_y_otra_sucursal_sigue_siendo_no_cargado(monkeypatch):
    uno = ProductRecord(tienda="ElClon", url="u", nombre="Canasto de plastico Haixing", precio=99.0, sku="8128840")
    otro = ProductRecord(tienda="ElClon", url="u", nombre="Canasto de plastico Haixing", precio=129.0, sku="8128880")
    monkeypatch.setitem(ws._BUSCAR_POR_CADENA, "ElClon", lambda termino: [uno, otro])
    assert asyncio.run(ws.chequear_item(_item("ElClon", "viejo", "Canasto de plastico Haixing"))) is None
    en_otra = ProductRecord(tienda="Disco", url="u", nombre="Queso", precio=500.0, sku="9", sucursal_id="102")
    monkeypatch.setitem(ws._BUSCAR_POR_CADENA, "Disco", lambda termino: [en_otra])
    assert asyncio.run(ws.chequear_item(_item("Disco", "9", "Queso", sucursal_id="101"))) == ws.NO_CARGADO
    # El mismo nombre en otra sucursal no es el de la suya.
    assert asyncio.run(ws.chequear_item(_item("Disco", "viejo", "Queso", sucursal_id="101"))) is None


def test_si_la_cadena_no_contesta_no_es_que_no_aparece_y_queda_el_precio(monkeypatch):
    def caida(termino):
        raise ls.FallaDeCadena("tiempo", "no contestó")
    monkeypatch.setitem(ws._BUSCAR_POR_CADENA, "Pigalle", caida)
    item = _item("Pigalle", "32887", precio_actual=145.0)
    assert asyncio.run(ws.chequear_item(item)) == ws.SIN_RESPUESTA
    asyncio.run(ws.aplicar_chequeo(SimpleNamespace(add=lambda x: None), item, ws.SIN_RESPUESTA))
    assert item.precio_actual == 145.0 and item.sku == "32887" and item.ultimo_chequeo is not None


# ── El control de precios de los lunes (verificar_precios.py) ────────────────

REFS = {"Disco": "101", "Devoto": "3001", "Geant": "1501", "Ta-Ta": "tatauymontevideo", "ElDorado": "eldoradouy2099"}


def _fila(cadena, sku, precio, sucursal_id=None, moneda="UYU"):
    return {"cadena": cadena, "sucursal_id": sucursal_id, "sucursal": sucursal_id, "sku": sku, "barcode": None,
            "nombre": f"Producto {sku}", "marca": None, "categoria": None, "precio": precio, "precio_lista": None,
            "moneda": moneda, "url": f"https://x/{sku}", "bajado": "2026-12-14T01:00:00"}


def test_la_muestra_es_de_la_sucursal_de_referencia_y_de_a_15():
    m = vp.Muestra(15, REFS, random.Random(1))
    for i in range(100):
        m.ofrecer(_fila("Ta-Ta", str(i), 10.0 + i, "tatauymontevideo" if i % 2 else "tatauysalto"))
        m.ofrecer(_fila("SanRoque", str(i), 10.0 + i))
    m.ofrecer(_fila("SanRoque", "sin", None))
    assert m.vistas == {"Ta-Ta": 50, "SanRoque": 100}
    assert len(m.filas["Ta-Ta"]) == 15 and all(f["sucursal_id"] == "tatauymontevideo" for f in m.filas["Ta-Ta"])
    assert len({f["sku"] for f in m.filas["SanRoque"]}) == 15


def test_el_scrapeo_deja_la_muestra_al_lado_del_jsonl(tmp_path):
    """Así el control no vuelve a leer el JSONL (GDU son ~5 millones de filas)."""
    salida = st.Salida(tmp_path, "GDU")
    # La referencia de GDU es una de las del adjunto (lo de pricing): Disco 105 y Devoto 3009, de Maldonado
    # (veredicto_scrapeo.REFERENCIA_GDU_DEL_LUNES). Desde el 29/12/2026 el lunes trae todas: las demás no van.
    for i in range(40):
        for cadena, suc in (("Disco", "105"), ("Disco", "108"), ("Devoto", "3009")):
            salida.fila(**_fila(cadena, str(i), 100.0 + i, suc))
    salida.cerrar()
    guardada = json.loads(vp.archivo_de_muestra(tmp_path, "GDU").read_text(encoding="utf-8"))
    assert guardada["vistas"] == {"Disco": 40, "Devoto": 40}
    assert {f["sucursal_id"] for f in guardada["filas"]["Disco"]} == {"105"} and len(guardada["filas"]["Devoto"]) == 15
    # Una corrida cortada no deja muestra (queda la del JSONL anterior).
    otra = st.Salida(tmp_path, "Pigalle")
    otra.fila(**_fila("Pigalle", "1", 10.0))
    otra.cerrar(exito=False)
    assert not vp.archivo_de_muestra(tmp_path, "Pigalle").exists()


def test_sin_la_muestra_se_toma_del_jsonl(tmp_path):
    filas = [_fila(c, str(i), 50.0, s) for i in range(30) for c, s in (("Disco", "101"), ("Geant", "1502"))]
    (tmp_path / "GDU.jsonl").write_text("\n".join(json.dumps(f) for f in filas) + "\n", encoding="utf-8")
    muestra = vp.tomar_muestra(tmp_path, "GDU", 15, REFS, random.Random(2))
    assert set(muestra) == {"Disco"} and len(muestra["Disco"]) == 15   # Géant, ninguna de su sucursal (1501)
    assert vp.tomar_muestra(tmp_path, "LOi", 15, REFS, random.Random(2)) == {}


def test_como_se_compara_cada_producto():
    fila = _fila("SanRoque", "5090050900", 709.0)

    def vivo(precio, moneda="UYU"):
        return ProductRecord(tienda="SanRoque", url="u", precio=precio, moneda=moneda, sku="5090050900")
    assert vp.comparar(fila, vivo(709.0), "x", "y")["estado"] == "igual"
    assert vp.comparar(fila, vivo(709.4), "x", "y")["estado"] == "igual"           # redondeo
    r = vp.comparar(fila, vivo(532.0), "x", "y")
    assert (r["estado"], r["scrapeo"], r["web"]) == ("distinto", 709.0, 532.0)
    assert vp.comparar(fila, vivo(709.0, "USD"), "x", "y")["estado"] == "distinto"  # otra moneda
    assert vp.comparar(_fila("CoverCompany", "1", 9.99, moneda="USD"),
                       ProductRecord(tienda="CoverCompany", url="u", precio=9.49, moneda="USD"), "x", "y")["estado"] \
        == "distinto"   # en dólares, un centavo
    assert [vp.comparar(fila, v, "x", "y")["estado"] for v in (None, "x", "y")] == \
        ["no_aparece", "no_cargado", "sin_respuesta"]


def test_el_control_entero_con_el_chequeo_de_mentira(monkeypatch, tmp_path, capsys):
    """El mismo código del chequeo diario: primero lo que va en lote, después de a uno."""
    for cadena, filas in (("SanRoque", [_fila("SanRoque", str(i), 700.0 + i) for i in range(3)]),
                          ("Pigalle", [_fila("Pigalle", str(i), 100.0 + i) for i in range(3)])):
        m = vp.Muestra(15, REFS)
        for f in filas:
            m.ofrecer(f)
        m.guardar(vp.archivo_de_muestra(tmp_path, cadena))

    async def por_lotes(items):
        return {it.id: ProductRecord(tienda="Pigalle", url="u", precio=it.precio_actual, sku=it.sku)
                for it in items if it.tienda == "Pigalle"}

    async def de_a_uno(it):
        if it.sku == "0":
            return ProductRecord(tienda="SanRoque", url="u", precio=532.0, sku="0")   # otro precio
        if it.sku == "1":
            return ws.SIN_RESPUESTA
        return ProductRecord(tienda="SanRoque", url="u", precio=it.precio_actual, sku=it.sku)

    monkeypatch.setattr(ws, "chequear_por_lotes", por_lotes)
    monkeypatch.setattr(ws, "chequear_item", de_a_uno)
    assert vp.main(["--dir", str(tmp_path), "--cadenas", "SanRoque", "Pigalle", "GDU"]) == 0
    resultado = json.loads((tmp_path / vp.ARCHIVO).read_text(encoding="utf-8"))
    assert resultado["cadenas"]["SanRoque"] == {"muestra": 3, "igual": 1, "distinto": 1, "no_aparece": 0,
                                                "no_cargado": 0, "sin_respuesta": 1}
    assert resultado["cadenas"]["Pigalle"]["igual"] == 3
    assert resultado["cadenas"]["GDU"]["muestra"] == 0 and set(resultado["cadenas"]["GDU"]["partes"]) == \
        {"Disco", "Devoto", "Geant"}
    distinto = next(p for p in resultado["productos"] if p["estado"] == "distinto")
    assert (distinto["scrapeo"], distinto["web"], distinto["url"]) == (700.0, 532.0, "https://x/0")
    assert "SanRoque: 1 de 3 iguales a la web, 1 con otro precio, 1 sin respuesta" in capsys.readouterr().out


# ── Lo que dice el veredicto ─────────────────────────────────────────────────

def _conteo(muestra=15, igual=None, distinto=0, no_aparece=0, no_cargado=0, sin_respuesta=0, **extra):
    igual = muestra - distinto - no_aparece - no_cargado - sin_respuesta if igual is None else igual
    return {"muestra": muestra, "igual": igual, "distinto": distinto, "no_aparece": no_aparece,
            "no_cargado": no_cargado, "sin_respuesta": sin_respuesta, **extra}


def _corrida_con_control(tmp_path, control: dict | None, cadena="SanRoque") -> Path:
    carpeta = tmp_path / "corrida"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "cadenas.tsv").write_text(f"{cadena}\t0\t1000\t1060\n", encoding="utf-8")
    (carpeta / "corrida.log").write_text(f"=== {cadena} 04:00:00 (tope 30m)\n=== Control de precios 05:00:00\n"
                                         "=== Listo 05:10:00\n", encoding="utf-8")
    entrada = {"filas": 7680, "total_reportado": 7681, "estado": "terminó", "error": None, "segundos": 60,
               "limitada": False, "fallidos": [], "fallidos_total": 0, "fin": "natural", "extra": {},
               "sucursales": {}, "cobertura": {"unidad": "productos", "referencia": "data-totAbs", "publica": 7681,
                                               "vistos": 7680, "con_precio": 7680}}
    (carpeta / "resumen.json").write_text(json.dumps({cadena: entrada}), encoding="utf-8")
    if control is not None:
        productos = [{"cadena": cadena, "sku": "5090050900", "nombre": "Ginplus 500mg 10 Comprimidos",
                      "scrapeo": 709.0, "web": 532.0, "estado": "distinto", "url": GINPLUS}]
        (carpeta / vs.CONTROL_DE_PRECIOS).write_text(json.dumps({"cadenas": control, "productos": productos}),
                                                     encoding="utf-8")
    return carpeta


def test_otro_precio_que_la_web_es_hay_que_arreglar_sin_nombrar_productos_ni_precios(tmp_path):
    carpeta = _corrida_con_control(tmp_path, {"SanRoque": _conteo(distinto=2)})
    r = vs.juzgar("SanRoque", vs.Corrida(carpeta), con_calidad=False)
    assert r["resultado"] == vs.HAY_QUE_ARREGLAR
    assert r["linea"] == "el control de precios: 2 de 15 productos con otro precio en la web que en el scrapeo"
    assert "verificar_precios.py --dir /tmp/soporte/repro --cadenas SanRoque" in r["reproducir"]
    # El pedido técnico (público): conteos, nunca el producto ni sus precios.
    vs.escribir_pedidos(tmp_path / "soporte", [r], None, vs.date(2026, 12, 14))
    pedido = (tmp_path / "soporte" / "2026-12-14-sanroque.md").read_text(encoding="utf-8")
    assert "2 de 15 productos con otro precio" in pedido
    assert not any(x in pedido for x in ("Ginplus", "709", "532", "5090050900", "ginplus"))


def test_completa_dice_que_los_precios_son_los_de_la_web(tmp_path):
    r = vs.juzgar("SanRoque", vs.Corrida(_corrida_con_control(tmp_path, {"SanRoque": _conteo()})), con_calidad=False)
    assert r["resultado"] == vs.COMPLETA
    assert r["linea"] == "7.680 de 7.681 productos (99,9 %); precios iguales a la web: 15 de 15"


def test_pocos_que_no_aparecen_o_sin_respuesta_no_son_motivo_y_muchos_que_no_aparecen_si(tmp_path):
    carpeta = _corrida_con_control(tmp_path, {"SanRoque": _conteo(no_aparece=2, sin_respuesta=1)})
    r = vs.juzgar("SanRoque", vs.Corrida(carpeta), con_calidad=False)
    assert r["resultado"] == vs.COMPLETA
    assert r["linea"].endswith("; precios iguales a la web: 12 de 15 (2 no aparecen, 1 sin respuesta)")
    carpeta = _corrida_con_control(tmp_path, {"SanRoque": _conteo(sin_respuesta=15)})
    assert vs.juzgar("SanRoque", vs.Corrida(carpeta), con_calidad=False)["resultado"] == vs.COMPLETA
    # Hasta un tercio puede ser lo que se quedó sin stock (Pigalle: 4 de 40 el 09/12/2026); más, no.
    for no_aparece, resultado in ((5, vs.COMPLETA), (6, vs.HAY_QUE_ARREGLAR)):
        carpeta = _corrida_con_control(tmp_path, {"SanRoque": _conteo(no_aparece=no_aparece)})
        assert vs.juzgar("SanRoque", vs.Corrida(carpeta), con_calidad=False)["resultado"] == resultado
    carpeta = _corrida_con_control(tmp_path, {"SanRoque": _conteo(no_aparece=15)})
    r = vs.juzgar("SanRoque", vs.Corrida(carpeta), con_calidad=False)
    assert r["resultado"] == vs.HAY_QUE_ARREGLAR
    assert r["linea"] == ("el control de precios: el chequeo diario no encuentra 15 de 15 productos del scrapeo "
                          "(¿los busca con otro código?)")


def test_en_gdu_dice_en_cual_de_las_tres(tmp_path):
    control = {"GDU": _conteo(45, distinto=1, partes={"Disco": _conteo(), "Devoto": _conteo(),
                                                     "Geant": _conteo(distinto=1)})}
    [motivo] = vs.motivos_del_control(control["GDU"])
    assert motivo["texto"] == "el control de precios: 1 de 45 productos con otro precio en la web que en el scrapeo"
    assert motivo["detalle"][1:] == ["Géant: 1 de 15 con otro precio"]


def test_la_entrega_dice_si_se_hizo_el_control(tmp_path):
    corrida = vs.Corrida(_corrida_con_control(tmp_path, {"SanRoque": _conteo(), "LOi": _conteo(0)}))
    assert vs.entrega(corrida)["control_de_precios"] == {"estado": "ok", "cadenas": 1}
    assert "control de precios: ok (1 cadena)" in vs._linea_entrega(vs.entrega(corrida))
    carpeta = _corrida_con_control(tmp_path / "otra", None)
    assert vs.entrega(vs.Corrida(carpeta))["control_de_precios"] == {"estado": "no corrió"}
    with (carpeta / "corrida.log").open("a", encoding="utf-8") as f:
        f.write("!!! no se pudo hacer el control de precios (ver control_de_precios.log)\n")
    assert vs.entrega(vs.Corrida(carpeta))["control_de_precios"] == {"estado": "falló"}
    # Sin el control, la línea de una completa es la de siempre.
    assert "precios" not in vs.juzgar("SanRoque", vs.Corrida(carpeta), con_calidad=False)["linea"]
