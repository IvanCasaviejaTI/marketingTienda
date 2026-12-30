"""Las cinco cadenas del 07/12/2026: Farmacity (VTEX), San Roque, El Clon y
Divino (Fenicio) y Mosca (Magento).

Sin internet: los parsers con respuestas guardadas de cada sitio
(tests/data, recortadas a dos o tres productos) y las bajadas de los lunes
contra sitios de mentira con las mismas reglas que los de verdad (los topes
de cada API, páginas que fallan).
"""
import json
import sys
from pathlib import Path

import pytest

from app.services.scraper import live_search as ls
from app.services.scraper import por_codigo as pc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scrapeo_total as st  # noqa: E402

DATOS = Path(__file__).resolve().parent / "data"


def _texto(nombre: str) -> str:
    return (DATOS / nombre).read_text(encoding="utf-8")


def _json(nombre: str):
    return json.loads(_texto(nombre))


class _Resp:
    def __init__(self, datos=None, status=200, headers=None, text=""):
        self._datos, self.status_code, self.headers, self.text = datos, status, headers or {}, text

    def json(self):
        return self._datos

    def raise_for_status(self):
        if self.status_code >= 400:
            raise ls._requests.exceptions.HTTPError(f"HTTP {self.status_code}", response=self)


def _filas(salida: st.Salida) -> list[dict]:
    return [json.loads(linea) for linea in salida.ruta.read_text(encoding="utf-8").splitlines()]


# ── Fenicio: el listado del catálogo (San Roque, El Clon, Divino) ─────────────

def test_listado_de_divino_cada_producto_en_su_moneda():
    """Divino muestra unos productos en pesos y otros en dólares: cada fila
    lleva la suya (la de sus datos, `moneda.cod`)."""
    en_pagina, total, productos = ls.fenicio_listado(_texto("fenicio_listado_divino.html"), "Divino")
    assert (en_pagina, total) == (16, 4397)
    assert productos == [
        {"tienda": "Divino", "sku": "281900-a2p004", "nombre": "COLCHÓN - 2 PLAZAS ESPUMA BLANCO PLATINUM",
         "marca": "Divino", "categoria": "Colchones",
         "url": "https://www.divino.com.uy/catalogo/colchon-2-plazas-espuma-blanco-platinum_281900_-a2p004",
         "precio": 18891.0, "precio_lista": 20990.0, "moneda": "UYU", "disponible": "si", "disponible_detalle": None},
        {"tienda": "Divino", "sku": "279763001",
         "nombre": "SOFA - 4 CUERPOS CUERO-100-NATURAL NATURAL-BEIGE IRON MARFIL",
         "marca": "Divino", "categoria": "Sillones y Sofás > Sillones",
         "url": "https://www.divino.com.uy/catalogo/sofa-4-cuerpos-cuero-100-natural-natural-beige-iron-marfil_279763_001",
         "precio": 2601.0, "precio_lista": 2890.0, "moneda": "USD", "disponible": "si", "disponible_detalle": None},
    ]


def test_listado_de_san_roque_el_tachado_si_el_descuento_de_tarjeta_no():
    """El precio es el que se ve y el de lista el tachado. El «Itaú 25 %» de
    descuentosMDP no es el precio para todos: no cuenta."""
    pagina = _texto("fenicio_listado_sanroque.html")
    assert "descuentosMDP" in pagina and "Itaú 25%" in pagina
    en_pagina, total, productos = ls.fenicio_listado(pagina, "SanRoque")
    assert (en_pagina, total) == (12, 7680)
    pack, perfume = productos
    assert (pack["sku"], pack["precio"], pack["precio_lista"], pack["moneda"]) == ("140101140101", 3925.0, 6047.0, "UYU")
    assert pack["nombre"] == "Pack L'Oréal Revitalift Laser Rutina Sérum, Día y Noche"
    assert pack["categoria"] == "Cuidado de la Piel > Cuidado Facial > Cremas"
    assert (perfume["precio"], perfume["precio_lista"], perfume["marca"]) == (7340.0, None, "Carolina Herrera")


def test_listado_que_cambio_de_forma_no_inventa_nada():
    assert ls.fenicio_listado("", "ElClon") == (None, None, [])
    assert ls.fenicio_listado("<html>mantenimiento</html>", "ElClon") == (None, None, [])
    # Un producto sin código no es una fila; sin precio visible, el de sus datos.
    pagina = ("<div data-tot='12' data-totAbs='30'>"
              "<div class='it grp1'><a class=\"tit\" href=\"/x\">sin código</a></div>"
              "<div class='it grp1' data-codProd='77'><input type=\"hidden\" class=\"json\" "
              "value=\"{&quot;precioMonto&quot;:150,&quot;moneda&quot;:{&quot;cod&quot;:&quot;UYU&quot;}}\"></div>")
    _, _, productos = ls.fenicio_listado(pagina, "ElClon")
    assert [(p["sku"], p["precio"], p["moneda"]) for p in productos] == [("77", 150.0, "UYU")]


def test_precio_fenicio():
    assert ls.precio_fenicio('<span class="sim">$</span> <span class="monto">1.414</span>',
                             '<span class="sim">$</span> <span class="monto">2.357</span>') == (1414.0, 2357.0, "UYU")
    assert ls.precio_fenicio('<span class="sim">USD</span> <span class="monto">669</span>') == (669.0, None, "USD")
    # El de lista igual al de venta no es un tachado.
    assert ls.precio_fenicio('<span class="sim">$</span> <span class="monto">115</span>',
                             '<span class="sim">$</span> <span class="monto">115</span>') == (115.0, None, "UYU")
    assert ls.precio_fenicio("") is None


# ── Fenicio: la búsqueda en vivo (el autocompletar) ──────────────────────────

def test_busqueda_de_divino_con_su_codigo_y_su_moneda(monkeypatch):
    """El SKU es el codVar (el mismo codigoCompleto del listado de los lunes):
    así el chequeo diario encuentra lo que se relacionó con el catálogo."""
    pedidos = []

    def get(url, params, headers, timeout):
        pedidos.append((url, params))
        return _Resp(_json("fenicio_sugerencias_divino.json"))

    monkeypatch.setattr(ls._requests, "get", get)
    recs = ls.buscar_divino("colchon")
    assert pedidos == [("https://www.divino.com.uy/ajax", {"service": "buscador-sugerencias", "q": "colchon"})]
    assert [(r.tienda, r.sku, r.precio, r.precio_lista, r.moneda) for r in recs] == [
        ("Divino", "280474-a2p003", 1530.0, 1700.0, "USD"),
        ("Divino", "247365-c1p001", 16641.0, 18490.0, "UYU"),
        ("Divino", "235630-c1p005", 7371.0, 8190.0, "UYU"),
    ]
    assert recs[0].url.endswith("_280474_-a2p003")


@pytest.mark.parametrize("buscar,base,tienda", [
    (ls.buscar_sanroque, "https://www.sanroque.com.uy", "SanRoque"),
    (ls.buscar_elclon, "https://www.elclon.com.uy", "ElClon"),
])
def test_san_roque_y_el_clon_usan_el_mismo_autocompletar(monkeypatch, buscar, base, tienda):
    datos = {"datos": [{"t": "a", "nom": "Detergente Cif 300 ml", "url": f"{base}/catalogo/cif_1_2",
                        "prV": '<span class="sim">$</span> <span class="monto">115</span>', "codVar": "12"}]}
    # San Roque, con el precio de la ficha de cada producto (09/12/2026: su buscador muestra los
    # medicamentos con el precio con receta; tests/test_precios_iguales_a_la_web.py).
    ficha = ('<div class="preciosWrapper"> <div class="precios"> <strong class="precio venta"><span class="sim">$'
             '</span> <span class="monto">115</span></strong> </div></div> <div style="display: none;" '
             'id="_jsonDataFicha_"> {"variante": {"codigoCompleto": "12"}, "precioMonto": 115, '
             '"moneda": {"cod": "UYU"}} </div>')
    monkeypatch.setattr(ls._requests, "get", lambda url, **kw: _Resp(datos) if url == f"{base}/ajax"
                        else _Resp(text=ficha) if url == f"{base}/catalogo/cif_1_2" else None)
    [rec] = buscar("detergente cif")
    assert (rec.tienda, rec.sku, rec.precio, rec.moneda) == (tienda, "12", 115.0, "UYU")


def test_si_el_autocompletar_no_contesta_es_una_falla_de_la_cadena(monkeypatch):
    monkeypatch.setattr(ls._requests, "get", lambda *a, **kw: _Resp({}, 503))
    with pytest.raises(ls.FallaDeCadena):
        ls.buscar_elclon("vaso")


# ── Farmacity (VTEX sin sucursales) ──────────────────────────────────────────

def test_un_producto_de_farmacity_como_registro():
    [rec] = ls.registros_farmacity(_json("vtex_farmacity.json")[0])
    assert (rec.tienda, rec.sku, rec.barcode, rec.precio, rec.precio_lista, rec.moneda) == \
        ("Farmacity", "10782", "7500435114905", 620.0, 729.0, "UYU")
    assert rec.url == "https://www.farmacity.com.uy/shampoo-pantene-hidratacion-extrema-x-700-ml/p"
    assert rec.marca == "Pantene" and rec.sucursal_id is None


def test_un_producto_sin_stock_no_es_un_registro():
    raw = _json("vtex_farmacity.json")[0]
    oferta = raw["items"][0]["sellers"][0]["commertialOffer"]
    oferta.update(Price=0, AvailableQuantity=0, IsAvailable=False)
    assert ls.registros_farmacity(raw) == []


def test_busqueda_de_farmacity(monkeypatch):
    pedidos = []

    def get(url, params, headers, timeout):
        pedidos.append((url, params))
        return _Resp({"products": _json("vtex_farmacity.json")})

    monkeypatch.setattr(ls._requests, "get", get)
    [rec] = ls.buscar_farmacity("shampoo pantene")
    assert pedidos[0][0] == "https://www.farmacity.com.uy/_v/api/intelligent-search/product_search/"
    assert pedidos[0][1]["query"] == "shampoo pantene" and pedidos[0][1]["locale"] == "es-UY"
    assert (rec.sku, rec.precio, rec.moneda) == ("10782", 620.0, "UYU") and 0 < rec.relevancia <= 100
    # Por código de barras: lo que devuelve es ese producto.
    assert ls.buscar_farmacity("7500435114905")[0].relevancia == 100.0
    # Lo que no se parece a lo buscado no entra.
    assert ls.buscar_farmacity("protector solar") == []
    # Con un número, si alguno es justo ese, solo esos (como El Dorado: su
    # buscador trae también los que tienen el número adentro del suyo).
    otro = json.loads(json.dumps(_json("vtex_farmacity.json")[0]))
    otro["items"][0].update(itemId="107820", ean="7790000000001")
    otro["linkText"] = "otro"
    monkeypatch.setattr(ls._requests, "get", lambda *a, **kw: _Resp({"products": [_json("vtex_farmacity.json")[0], otro]}))
    assert [r.sku for r in ls.buscar_farmacity("10782")] == ["10782"]

    monkeypatch.setattr(ls._requests, "get", lambda *a, **kw: _Resp({}, 403))
    with pytest.raises(ls.FallaDeCadena):
        ls.buscar_farmacity("shampoo")


def test_chequeo_diario_de_farmacity_por_lote(monkeypatch):
    """Hasta 50 SKU por pedido al catálogo (`fq=skuId:` repetido vale como
    «o»); lo que no vuelve no está."""
    pedidos = []

    class Sesion:
        def get(self, url, params, timeout, headers):
            pedidos.append((url, params))
            return _Resp(_json("vtex_farmacity.json"), 206)

    resp = pc._lote_vtex_catalogo("Farmacity", [("10782", None), ("999", None)], Sesion(), Path("."))
    url, params = pedidos[0]
    assert url == "https://www.farmacity.com.uy/api/catalog_system/pub/products/search"
    assert ("fq", "skuId:10782") in params and ("fq", "skuId:999") in params
    rec = resp[("10782", None)]
    assert (rec.precio, rec.precio_lista, rec.moneda, rec.relevancia) == (620.0, 729.0, "UYU", 100.0)
    assert resp[("999", None)] is None

    class Caida:
        def get(self, *a, **kw):
            return _Resp([], 500)

    with pytest.raises(RuntimeError):
        pc._lote_vtex_catalogo("Farmacity", [("10782", None)], Caida(), Path("."))


def test_a_que_consulta_van_las_cadenas_nuevas():
    assert pc.sitio_para("Farmacity", "10782", None) == "Farmacity"
    assert pc.sitio_para("Mosca", "4897480", None) == "Mosca"
    assert pc.sitio_para("Farmacity", None, None) is None
    # Las Fenicio van una por una (por su autocompletar).
    for tienda in ("SanRoque", "ElClon", "Divino"):
        assert pc.sitio_para(tienda, "140101140101", None) is None
    assert [len(lote) for lote in pc.lotes_de("Farmacity", [(str(n), None) for n in range(120)])] == [50, 50, 20]
    assert [len(lote) for lote in pc.lotes_de("Mosca", [(str(n), None) for n in range(12)])] == [10, 2]


def test_chequeo_diario_de_mosca_por_lote(monkeypatch):
    cuaderno = _json("magento_mosca.json")["data"]["products"]["items"][0]
    auricular = _json("magento_mosca_dolares.json")["data"]["products"]["items"][0]

    def post(sesion, url, **kw):
        consulta = kw["json"]["query"]
        assert url == "https://www.mosca.com.uy/graphql" and 'search: "4897480"' in consulta
        assert "custom_attributesV2" in consulta  # la moneda de cada producto
        return _Resp({"data": {"p0": {"items": [cuaderno]}, "p1": {"items": [auricular]}, "p2": {"items": []}}})

    monkeypatch.setattr(pc, "_post", post)
    resp = pc._lote_magento("Mosca", [("4897480", None), ("4894675", None), ("1", None)], None, Path("."))
    rec = resp[("4897480", None)]
    assert (rec.precio, rec.precio_lista, rec.moneda) == (690, None, "UYU")
    assert rec.url == "https://www.mosca.com.uy/4897480-cuaderno-espiral-hortensias"  # sin «.html»
    assert (resp[("4894675", None)].precio, resp[("4894675", None)].moneda) == (159, "USD")
    assert resp[("1", None)] is None


# ── Mosca (Magento) ──────────────────────────────────────────────────────────

class _MoscaEnVivo:
    """El GraphQL de Mosca para la búsqueda en vivo: la búsqueda devuelve la
    respuesta guardada (sin la moneda: su «currency» dice UYU en todos) y la
    consulta por código, la moneda de cada producto según su atributo."""

    def __init__(self, guardada: str, caidas: int = 0):
        self.respuesta = _json(guardada)
        self.atributos = {it["sku"]: it.pop("custom_attributesV2") for it in self.respuesta["data"]["products"]["items"]}
        self.caidas = caidas
        self.pedidos: list[tuple] = []

    def __call__(self, url, json, headers, timeout):
        self.pedidos.append((url, json["variables"]))
        if "skus" in json["variables"]:
            assert "custom_attributesV2" in json["query"]
            if self.caidas:
                self.caidas -= 1
                return _Resp({}, 503)
            return _Resp({"data": {"products": {"items": [
                {"sku": sku, "custom_attributesV2": self.atributos[sku]}
                for sku in json["variables"]["skus"] if sku in self.atributos]}}})
        assert "custom_attributesV2" not in json["query"]  # la búsqueda va liviana
        return _Resp(self.respuesta)


def test_busqueda_de_mosca_sin_html_y_sin_verificar_el_link(monkeypatch):
    """Un solo dominio: el link sale del url_key, sin «.html» (con él da 404)
    y sin un HEAD por producto."""
    sitio = _MoscaEnVivo("magento_mosca.json")

    def head(*a, **kw):
        raise AssertionError("Mosca no verifica links")

    monkeypatch.setattr(ls._requests, "post", sitio)
    monkeypatch.setattr(ls._requests, "head", head)
    recs = ls.buscar_mosca("cuaderno espiral")
    assert sitio.pedidos[0][0] == "https://www.mosca.com.uy/graphql"
    assert sitio.pedidos[0][1]["search"] == "cuaderno espiral"
    assert [(r.tienda, r.sku, r.precio, r.moneda) for r in recs][0] == ("Mosca", "4897480", 690, "UYU")
    assert {r.url for r in recs} >= {"https://www.mosca.com.uy/4897480-cuaderno-espiral-hortensias"}
    assert all(r.tienda_real is None and not r.url.endswith(".html") for r in recs)


def test_mosca_cada_producto_en_su_moneda(monkeypatch):
    """El GraphQL de Mosca dice «UYU» en todos; la página muestra «U$S 159»
    en los auriculares: la moneda es la del atributo «currency» de cada
    producto, que se pide aparte (con la búsqueda, tarda el doble)."""
    sitio = _MoscaEnVivo("magento_mosca_dolares.json")
    assert {it["price_range"]["minimum_price"]["final_price"]["currency"]
            for it in sitio.respuesta["data"]["products"]["items"]} == {"UYU"}
    monkeypatch.setattr(ls._requests, "post", sitio)
    recs = ls.buscar_mosca("auricular razer")
    assert [(r.sku, r.precio, r.moneda) for r in recs] == [("4894675", 159, "USD"), ("4894676", 159, "USD")]
    assert sitio.pedidos[1][1] == {"skus": ["4894675", "4894676"], "pageSize": 2}


def test_mosca_sin_saber_la_moneda_no_hay_resultado(monkeypatch):
    """Si la consulta de las monedas no contesta, Mosca no respondió: nunca un
    precio en dólares como si fueran pesos."""
    monkeypatch.setattr(ls._requests, "post", _MoscaEnVivo("magento_mosca_dolares.json", caidas=1))
    with pytest.raises(ls.FallaDeCadena):
        ls.buscar_mosca("auricular razer")


def test_la_moneda_del_atributo_solo_en_mosca():
    item = _json("magento_mosca_dolares.json")["data"]["products"]["items"][0]
    assert ls.moneda_magento_item(item, "Mosca") == "USD"
    # FarmaShop no tiene ese atributo: la del precio.
    assert ls.moneda_magento_item(item, "FarmaShop") == "UYU"
    assert ls.campos_moneda_magento("FarmaShop") == "" and "custom_attributesV2" not in ls._MAGENTO_QUERY
    # Sin el atributo, la del precio.
    sin = {**item, "custom_attributesV2": {"items": []}}
    assert ls.moneda_del_atributo(sin, "Mosca") is None and ls.moneda_magento_item(sin, "Mosca") == "UYU"


def _items_magento(desde: int, hasta: int) -> list[dict]:
    return [{"sku": f"M{i:05d}", "name": f"Cuaderno {i}", "url_key": f"m-{i}",
             "price_range": {"minimum_price": {"final_price": {"value": 50.0 + i, "currency": "UYU"},
                                               "regular_price": {"value": 50.0 + i}}}}
            for i in range(desde, hasta)]


class _MoscaFalsa:
    """El GraphQL de Mosca: con más de 500 por consulta contesta 0, sin error;
    la moneda de cada producto, solo en su atributo (los múltiplos de 10 en
    dólares; `sin_atributo`, ninguno). Los lotes de monedas que empiezan por
    un SKU de `monedas_caidas` no contestan nunca."""

    def __init__(self, categorias: dict, hijas: dict, sin_atributo=(), monedas_caidas=()):
        self.categorias, self.hijas = categorias, hijas
        self.sin_atributo, self.monedas_caidas = set(sin_atributo), set(monedas_caidas)
        self.pedidos: list[tuple] = []
        self.lotes_de_monedas: list[int] = []

    def __call__(self, cadena, base, query, variables, intentos=3):
        if "categoryList" in query:
            return {"categoryList": [{"children": [{"id": h, "name": h} for h in self.hijas.get(variables["id"], [])]}]}
        if "skus" in variables:
            assert "custom_attributesV2" in query and variables["pageSize"] == len(variables["skus"]) <= 200
            self.lotes_de_monedas.append(len(variables["skus"]))
            if variables["skus"][0] in self.monedas_caidas:
                return None
            return {"products": {"items": [
                {"sku": sku, "custom_attributesV2": {"items": [] if sku in self.sin_atributo else [
                    {"code": "currency", "selected_options": [{"value": "USD" if int(sku[1:]) % 10 == 0 else "UYU"}]}]}}
                for sku in variables["skus"]]}}
        cat, n, p = variables["cat"], variables["pageSize"], variables["currentPage"]
        self.pedidos.append((cat, n, p))
        if n > 500:
            return {"products": {"total_count": 0, "items": []}}
        todos = self.categorias[cat]
        return {"products": {"total_count": len(todos), "items": todos[(p - 1) * n:p * n]}}


def _bajar_mosca(tmp_path, monkeypatch, sitio):
    monkeypatch.setattr(st, "_magento", sitio)
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, "Mosca")
    st.bajar_magento(salida, "Mosca", "https://www.mosca.test")
    salida.cerrar()
    return _filas(salida), salida


def test_mosca_se_baja_de_a_500_y_cada_producto_en_su_moneda(tmp_path, monkeypatch):
    """Con más de 500 por consulta Mosca contesta total_count 0 y ninguno, sin
    error (07/12/2026): con el tope de 1.000 de FarmaShop, cada categoría
    habría «venido entera» vacía. Y su GraphQL dice «UYU» en todos: la moneda
    sale del atributo de cada producto, de a 200 códigos por consulta."""
    sitio = _MoscaFalsa({"2": _items_magento(0, 1300), "A": _items_magento(0, 700),
                         "B": _items_magento(700, 1300)}, {"2": ["A", "B"]})
    filas, salida = _bajar_mosca(tmp_path, monkeypatch, sitio)
    assert len({f["sku"] for f in filas}) == len(filas) == 1300
    assert all(n <= 500 for _, n, _ in sitio.pedidos)
    assert sorted(sitio.lotes_de_monedas) == [100] + [200] * 6
    monedas = {f["sku"]: f["moneda"] for f in filas}
    assert (monedas["M00010"], monedas["M00007"]) == ("USD", "UYU")
    assert sum(m == "USD" for m in monedas.values()) == 130
    assert next(f["url"] for f in filas if f["sku"] == "M00007") == "https://www.mosca.test/m-7"  # sin «.html»
    assert salida.cobertura["publica"] == 1300 and salida.cobertura["vistos"] == salida.cobertura["con_precio"] == 1300
    assert salida.fallidos == []


def test_mosca_sin_saber_la_moneda_no_hay_fila(tmp_path, monkeypatch):
    """Un precio en dólares que sale como pesos es peor que uno que falta: el
    lote de monedas que no contesta y el producto sin el atributo quedan
    afuera, y se dice."""
    sitio = _MoscaFalsa({"2": _items_magento(0, 450), "A": _items_magento(0, 450)}, {"2": ["A"]},
                        sin_atributo={"M00005"}, monedas_caidas={"M00200"})
    filas, salida = _bajar_mosca(tmp_path, monkeypatch, sitio)
    assert len(filas) == 450 - 200 - 1 and "M00005" not in {f["sku"] for f in filas}
    assert salida.fallidos == ["la moneda de 200 productos (no contestó)", "la moneda de 1 productos (no vino el atributo)"]
    assert salida.cobertura["vistos"] == 450 and salida.cobertura["con_precio"] == 249


# ── Las bajadas de los lunes ─────────────────────────────────────────────────

def _pagina_fenicio(productos: list[int], en_pagina: int, total: int) -> str:
    items = "".join(
        f"<div class='it grp' data-codProd='{n}'>"
        f"<a class=\"tit\" href=\"https://www.elclon.test/catalogo/p_{n}\">Producto {n}</a>"
        f"<strong class=\"precio venta\"><span class=\"sim\">$</span> <span class=\"monto\">{100 + n}</span></strong>"
        "</div>" for n in productos)
    return f"<div class='lst' data-tot='{en_pagina}' data-totAbs='{total}'>{items}</div>"


class _SitioFenicio:
    """Un listado de Fenicio de `total` productos, de a 12 por página. Las
    páginas de `caidas` contestan 500 las primeras `veces` (None: siempre)."""

    def __init__(self, total: int, caidas: dict[int, int | None] | None = None):
        self.total, self.caidas = total, dict(caidas or {})
        self.pedidos: list[int] = []
        self.headers: dict = {}

    def get(self, url, params, timeout):
        assert url == "https://www.elclon.test/catalogo" and params["js"] == 1
        p = params["pag"]
        self.pedidos.append(p)
        if p in self.caidas:
            if self.caidas[p] is None:
                return _Resp(status=500)
            if self.caidas[p] > 0:
                self.caidas[p] -= 1
                return _Resp(status=500)
        numeros = list(range((p - 1) * 12, min(p * 12, self.total)))
        return _Resp(status=200, text=_pagina_fenicio(numeros, 12, self.total))


def _bajar_fenicio(tmp_path, monkeypatch, sitio, limite=None):
    monkeypatch.setattr(st.requests, "Session", lambda: sitio)
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, "ElClon")
    st.bajar_fenicio(salida, "ElClon", "https://www.elclon.test", limite)
    salida.cerrar()
    return _filas(salida), salida


def test_fenicio_baja_el_listado_entero(tmp_path, monkeypatch):
    # La página 3 no contesta sus tres intentos: sale en el reintento del final.
    sitio = _SitioFenicio(40, caidas={3: 3})
    filas, salida = _bajar_fenicio(tmp_path, monkeypatch, sitio)
    assert sorted(int(f["sku"]) for f in filas) == list(range(40))
    f = next(f for f in filas if f["sku"] == "5")
    assert (f["cadena"], f["precio"], f["moneda"], f["url"]) == ("ElClon", 105.0, "UYU",
                                                                 "https://www.elclon.test/catalogo/p_5")
    assert salida.cobertura == {"unidad": "productos", "referencia": "data-totAbs del listado (página 1)",
                                "publica": 40, "vistos": 40, "con_precio": 40}
    assert salida.fallidos == [] and salida.fin == "natural"
    assert sorted(set(sitio.pedidos)) == [1, 2, 3, 4]


def test_fenicio_la_pagina_que_nunca_contesta_queda_en_los_fallidos(tmp_path, monkeypatch):
    sitio = _SitioFenicio(40, caidas={2: None})
    filas, salida = _bajar_fenicio(tmp_path, monkeypatch, sitio)
    assert len(filas) == 28
    assert salida.fallidos == ["página 2"]
    assert salida.cobertura["publica"] == 40 and salida.cobertura["vistos"] == 28
    # Quedó debajo del 99 %: hubo otra vuelta, que no trajo nada nuevo y cortó.
    assert sitio.pedidos.count(4) == 2


def test_fenicio_con_limite_baja_solo_esas_paginas(tmp_path, monkeypatch):
    sitio = _SitioFenicio(400)
    filas, salida = _bajar_fenicio(tmp_path, monkeypatch, sitio, limite=2)
    assert len(filas) == 24 and salida.fin == "limite" and salida.cobertura["publica"] == 400
    assert sorted(set(sitio.pedidos)) == [1, 2]


def test_fenicio_si_el_listado_no_dice_cuantos_tiene_se_corta(tmp_path, monkeypatch):
    class Cambiado(_SitioFenicio):
        def get(self, url, params, timeout):
            return _Resp(status=200, text="<html>otra cosa</html>")

    with pytest.raises(RuntimeError, match="no dice cuántos"):
        _bajar_fenicio(tmp_path, monkeypatch, Cambiado(0))


def _producto_vtex(n: int) -> dict:
    return {"productId": str(n), "productName": f"Producto {n}", "brand": "Marca", "linkText": f"p-{n}",
            "link": f"https://www.farmacity.test/p-{n}/p", "categories": ["/Cuidado/"],
            "items": [{"itemId": str(n), "name": f"Producto {n}", "ean": f"77{n:08d}",
                       "referenceId": [{"Key": "RefId", "Value": f"R{n}"}],
                       "sellers": [{"commertialOffer": {"Price": 100.0 + n, "ListPrice": 120.0 + n,
                                                        "AvailableQuantity": 5, "IsAvailable": True}}]}]}


class _SitioVtex:
    """El catálogo viejo de VTEX: de a 50, el total en la cabecera
    «resources», y no deja pasar de `tope`."""

    def __init__(self, deptos: dict[str, list[int]], arbol: list[dict], tope: int,
                 caidas: dict[tuple, int | None] | None = None):
        self.deptos, self.arbol, self.tope, self.caidas = deptos, arbol, tope, dict(caidas or {})
        self.pedidos: list[tuple] = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        if url.endswith("/category/tree/3"):
            return _Resp(self.arbol)
        desde, hasta, fq = params["_from"], params["_to"], params.get("fq")
        self.pedidos.append((fq, desde))
        veces = self.caidas.get((fq, desde), 0)
        if veces is None or veces > 0:
            if veces:
                self.caidas[(fq, desde)] -= 1
            return _Resp(status=503)
        if desde > self.tope:
            return _Resp(status=400)
        todos = sorted({n for d in self.deptos.values() for n in d}) if fq is None else self.deptos[fq]
        return _Resp([_producto_vtex(n) for n in todos[desde:hasta + 1]], 206,
                     {"resources": f"{desde}-{hasta}/{len(todos)}"})


def test_vtex_por_departamento_y_el_grande_por_sus_hijas(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "_VTEX_TOPE", 100)
    deptos = {"C:/1/": list(range(0, 60)), "C:/2/": list(range(60, 210)),
              "C:/2/21/": list(range(60, 140)), "C:/2/22/": list(range(140, 210))}
    arbol = [{"id": 1, "name": "Cuidado", "children": []},
             {"id": 2, "name": "Medicamentos", "children": [{"id": 21, "name": "A"}, {"id": 22, "name": "B"}]}]
    # Una página de una hija no contesta sus tres intentos: sale en el reintento del final.
    sitio = _SitioVtex(deptos, arbol, tope=100, caidas={("C:/2/21/", 50): 3})
    monkeypatch.setattr(st.requests, "get", sitio)
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, "Farmacity")
    st.bajar_vtex(salida, "Farmacity", "https://www.farmacity.test", ls.registros_farmacity)
    salida.cerrar()
    filas = _filas(salida)
    assert sorted(int(f["sku"]) for f in filas) == list(range(210))
    f = next(f for f in filas if f["sku"] == "7")
    assert (f["precio"], f["precio_lista"], f["moneda"], f["barcode"]) == (107.0, 127.0, "UYU", "7700000007")
    # Medicamentos pasa del tope: solo su primera página, el resto por sus hijas.
    assert [d for fq, d in sitio.pedidos if fq == "C:/2/"] == [0]
    assert salida.cobertura == {"unidad": "productos", "referencia": "cabecera resources del catálogo (sin filtro)",
                                "publica": 210, "vistos": 210, "con_precio": 210}
    assert salida.fallidos == []


def test_vtex_lo_que_no_sale_queda_en_los_fallidos(tmp_path, monkeypatch):
    deptos = {"C:/1/": list(range(0, 120))}
    sitio = _SitioVtex(deptos, [{"id": 1, "name": "Cuidado", "children": []}], tope=2500,
                       caidas={("C:/1/", 50): None})
    monkeypatch.setattr(st.requests, "get", sitio)
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, "Farmacity")
    st.bajar_vtex(salida, "Farmacity", "https://www.farmacity.test", ls.registros_farmacity)
    salida.cerrar()
    assert len(_filas(salida)) == 70
    assert salida.fallidos == ["Cuidado, desde el 50"]
    assert salida.cobertura["publica"] == 120 and salida.cobertura["vistos"] == 70


# ── Dónde está cada una ──────────────────────────────────────────────────────

def test_las_cinco_estan_en_la_corrida_de_los_lunes_y_en_la_busqueda(tmp_path):
    import veredicto_scrapeo as vs

    nuevas = ["Farmacity", "SanRoque", "ElClon", "Mosca", "Divino"]
    disponibles = st.cadenas_disponibles(tmp_path, None)
    for cadena in nuevas:
        assert cadena in disponibles and cadena in vs.CADENAS and vs.DOMINIOS[cadena]
        assert cadena in ls.TERMINO_DE_PRUEBA
    assert vs.NOMBRES["SanRoque"] == "San Roque" and vs.NOMBRES["ElClon"] == "El Clon"
