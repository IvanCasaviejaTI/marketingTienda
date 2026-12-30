"""Las 22 cadenas de Buscar precios en el scrapeo total de los lunes (09/12/2026).

Ivan (09/12/2026): «es importante que todo esto esté andando en la plataforma, para que el día de
mañana yo diga "hoy quiero hacer un scrapeo total" y lo haga por mi cuenta… todos los lunes se va a
hacer solo». Y de Botiga: «por más que compartan el mismo mundo, son dos e-commerce distintos…
FarmaShop no vende televisores, Botiga vende televisores».

Lo que se suma: DIMM, Stienda, Zona Tecno y AMV por el listado de Fenicio; Fama y Estación Hogar
por las páginas de producto de su sitemap; Botiga por su propio árbol, separada de FarmaShop; el
Excel por sucursal de todas; y Ta-Ta y El Dorado con todas sus sucursales para relacionar.

Sin internet: los lectores con respuestas guardadas de cada sitio (tests/data, recortadas) y las
bajadas contra sitios de mentira con las mismas reglas que los de verdad.
"""
import json
import re
import sys
from pathlib import Path

import pytest

from app.services.scraper import live_search as ls

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import precios_en_la_plataforma as pe  # noqa: E402
import relacionar_todo as rt  # noqa: E402
import scrapeo_excel as se  # noqa: E402
import scrapeo_liviano  # noqa: E402
import scrapeo_por_sucursal as sps  # noqa: E402
import scrapeo_total as st  # noqa: E402
import veredicto_scrapeo as vs  # noqa: E402

DATOS = Path(__file__).resolve().parent / "data"
NUEVAS = ["Botiga", "DIMM", "Stienda", "ZonaTecno", "AMV", "Fama", "EstacionHogar"]


def _texto(nombre: str) -> str:
    return (DATOS / nombre).read_text(encoding="utf-8")


def _filas(salida: st.Salida) -> list[dict]:
    return [json.loads(linea) for linea in salida.ruta.read_text(encoding="utf-8").splitlines()]


class _Resp:
    def __init__(self, status=200, text="", datos=None, headers=None):
        self.status_code, self.text, self._datos, self.headers = status, text, datos, headers or {}

    def json(self):
        return self._datos

    def raise_for_status(self):
        if self.status_code >= 400:
            raise st.requests.HTTPError(f"HTTP {self.status_code}", response=self)


# ── Fama y Estación Hogar: la página de un producto ──────────────────────────

@pytest.mark.parametrize("archivo, sku, nombre, precio, moneda", [
    # El número va antes que «path» en el link: esperándolo después se perdía el 18 % de Estación Hogar.
    ("php_producto_eh_scott.html", "8852", "SCOTT BICICLETA  ASPECT 940 L R 29", 1090.0, "USD"),  # «1.090»: miles
    ("php_producto_eh_gama.html", "10464", "GA.MA Afeitadora GSH 1527 SPORT WD HF", 2685.0, "UYU"),  # «$U»
    ("php_producto_eh_karcher.html", "13178", "KARCHER Detergente para limpiadora de ventanas 4*20ml RM503",
     7.70, "USD"),  # «7.70»: decimales con punto
    ("php_producto_eh_tramontina.html", "14889", "TRAMONTINA 62655/240 Olla alta c/asas y tapa 7.5lts Allegra",
     2689.0, "UYU"),
])
def test_pagina_de_producto_de_estacion_hogar(archivo, sku, nombre, precio, moneda):
    """Los casos que comprobó el coordinador contra live_search.buscar_estacionhogar (el buscador da el
    mismo número y el mismo precio): el número en cualquier orden del link, los miles con punto, los
    decimales con punto y «$U» como pesos (el bajador de esa noche dejaba «UYUU»)."""
    p = ls.producto_php(_texto(archivo))
    assert (p["sku"], p["nombre"], p["precio"], p["moneda"]) == (sku, nombre, precio, moneda)
    assert p["precio_lista"] is None  # el tachado está oculto (display:none)


def test_pagina_de_producto_de_fama_con_el_tachado_y_las_migas():
    p = ls.producto_php(_texto("php_producto_fama_oferta.html"))
    assert p == {"sku": "22511", "nombre": "XION Cafetera Espresso Multi Capsulas XI-CM24", "marca": "Xion",
                 "categoria": "Zona Outlet > Pequeños Electrodomésticos", "precio": 99.0, "precio_lista": 125.0,
                 "moneda": "USD", "disponible": "si", "disponible_detalle": None}  # itemprop availability InStock


@pytest.mark.parametrize("texto, precio", [
    ("1.090", 1090.0), ("2.685", 2685.0), ("14.490", 14490.0), ("1.234.567", 1234567.0), ("2.685,50", 2685.5),
    ("7.70", 7.7), ("26.19", 26.19), ("39863", 39863.0), ("62", 62.0), ("0", None), ("", None), ("consultar", None),
])
def test_precio_del_itemprop(texto, precio):
    """_parse_precio_uy no sirve acá: «7.70» le da 770."""
    assert ls.precio_php(texto) == precio


def test_sin_el_link_del_producto_vale_el_boton_de_favoritos_y_sin_nada_no_es_un_producto():
    pagina = _texto("php_producto_eh_scott.html")
    sin_link = "\n".join(x for x in pagina.splitlines() if "productos_masinfo.php" not in x)
    assert ls.producto_php(sin_link)["sku"] == "8852"  # send_to_fav(8852,5)
    sin_numero = "\n".join(x for x in sin_link.splitlines() if "send_to_fav" not in x)
    assert ls.producto_php(sin_numero) is None
    assert ls.producto_php("<html>una categoría</html>") is None


def test_sin_moneda_no_hay_precio():
    """Un precio en dólares que sale como pesos es peor que uno que falta."""
    pagina = re.sub(r'<span class="moneda">.*?</span>', "", _texto("php_producto_eh_scott.html"))
    p = ls.producto_php(pagina)
    assert p["sku"] == "8852" and p["precio"] is None and p["moneda"] is None


# ── Fama y Estación Hogar: la bajada por el sitemap ──────────────────────────

_EH = "https://www.estacionhogar.test"


def _pagina_de(url: str) -> str | None:
    """Qué página real (tests/data) devuelve cada link del sitemap recortado de Estación Hogar: los dos
    links de la bicicleta y los dos de la olla son el mismo producto, como en el sitio (09/12/2026)."""
    for clave, archivo in (("scott", "php_producto_eh_scott.html"), ("gama", "php_producto_eh_gama.html"),
                           ("karcher", "php_producto_eh_karcher.html"),
                           ("tramontina", "php_producto_eh_tramontina.html")):
        if clave in url:
            return _texto(archivo)
    return None


class _SitioPHP:
    """Estación Hogar de mentira: el sitemap recortado de verdad y sus páginas de verdad. `estados`
    pisa lo que contesta un link: un código fijo, o una lista que se va consumiendo (500, 500, 200)."""

    def __init__(self, sitemap: str | None = None, estados: dict | None = None, extra: dict | None = None):
        texto = sitemap if sitemap is not None else _texto("sitemap_estacionhogar.xml")
        self.sitemap = texto.replace("https://www.estacionhogar.uy", _EH)
        self.estados = {k: (list(v) if isinstance(v, list) else v) for k, v in (estados or {}).items()}
        self.extra = extra or {}
        self.pedidos: list[str] = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        assert "User-Agent" in (headers or {}) and timeout
        self.pedidos.append(url)
        for clave, estado in self.estados.items():
            if clave in url:
                codigo = estado.pop(0) if isinstance(estado, list) and estado else estado
                if isinstance(codigo, int) and codigo != 200:
                    return _Resp(codigo, "")
        if url == f"{_EH}/sitemap.xml":
            return _Resp(200, self.sitemap)
        if url in self.extra:
            return _Resp(200, self.extra[url])
        texto = _pagina_de(url)
        return _Resp(200, texto) if texto else _Resp(404, "")


def _bajar_sitemap(tmp_path, monkeypatch, sitio, limite=None):
    monkeypatch.setattr(st.requests, "get", sitio)
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, "EstacionHogar")
    st.bajar_sitemap(salida, "Estación Hogar", _EH, limite)
    salida.cerrar()
    return _filas(salida), salida


def test_las_paginas_de_producto_del_sitemap():
    urls = st.paginas_del_sitemap(_texto("sitemap_estacionhogar.xml"))
    assert len(urls) == 6 and urls == sorted(urls)
    assert all("/catalogo/" in u for u in urls)  # ni la portada, ni ofertas, ni nuevos productos


def test_estacion_hogar_una_fila_por_producto_aunque_tenga_dos_links(tmp_path, monkeypatch):
    filas, salida = _bajar_sitemap(tmp_path, monkeypatch, _SitioPHP())
    assert {f["sku"]: (f["precio"], f["moneda"]) for f in filas} == {
        "8852": (1090.0, "USD"), "10464": (2685.0, "UYU"), "13178": (7.7, "USD"), "14889": (2689.0, "UYU")}
    assert len(filas) == 4
    olla = next(f for f in filas if f["sku"] == "14889")
    assert olla["cadena"] == "Estación Hogar" and olla["marca"] == "TRAMONTINA"
    assert olla["categoria"] == "Hogar > Bazar > Otros" and olla["url"].startswith(f"{_EH}/catalogo/hogar/")
    # Se mide en páginas: seis páginas del sitemap, las seis leídas, cuatro productos.
    assert salida.cobertura == {"unidad": "páginas de producto",
                                "referencia": "las páginas /catalogo/ de su sitemap.xml que existen",
                                "publica": 6, "vistos": 6, "con_precio": 6}
    assert salida.extra == {"paginas_sitemap": 6, "sin_pagina": 0, "no_es_producto": 0, "productos": 4}
    assert salida.fallidos == [] and salida.fin == "natural"


def test_estacion_hogar_lo_que_no_esta_lo_que_falla_y_lo_que_no_es_un_producto(tmp_path, monkeypatch):
    """La página que ya no está (404) no cuenta como publicada; la que falla dos veces sale al tercer
    intento; la que nunca contesta queda en los fallidos (después de otra vuelta al final); la que
    contesta algo que no es un producto cuenta como publicada y no vista: así el veredicto lo ve."""
    sitio = _SitioPHP(estados={"gama": 404, "karcher": [500, 500, 200], "scott-aspect-940": 503},
                      extra={f"{_EH}/catalogo/hogar/bazar/otros/tramontina-62655/240-olla-alta-c/asas-y-tapa-75lts-"
                             "allegra-eh0077753/": "<html>mantenimiento</html>"})
    filas, salida = _bajar_sitemap(tmp_path, monkeypatch, sitio)
    assert sorted(f["sku"] for f in filas) == ["13178", "14889", "8852"]
    assert salida.cobertura["publica"] == 5 and salida.cobertura["vistos"] == 3
    assert salida.extra == {"paginas_sitemap": 6, "sin_pagina": 1, "no_es_producto": 1, "productos": 3}
    assert salida.fallidos == ["página bicicletas/scott/scott-aspect-940-l-eh001054 (HTTP 503)"]
    # La que nunca contesta: tres intentos en la vuelta y tres más en la del final.
    assert sum("scott-aspect-940" in u for u in sitio.pedidos) == 6


def test_estacion_hogar_con_limite_solo_las_primeras_paginas(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "_SITEMAP_POR_LIMITE", 2)
    filas, salida = _bajar_sitemap(tmp_path, monkeypatch, _SitioPHP(), limite=1)
    assert salida.extra["paginas_sitemap"] == 2 and salida.fin == "limite"


@pytest.mark.parametrize("sitemap, error", [
    ("<urlset><url><loc>https://www.estacionhogar.test/</loc></url></urlset>", "no trae páginas de producto"),
    (None, "el sitemap no contestó"),
])
def test_estacion_hogar_sin_sitemap_se_corta(tmp_path, monkeypatch, sitemap, error):
    sitio = _SitioPHP(sitemap=sitemap or "")
    if sitemap is None:
        sitio.estados["sitemap.xml"] = 500
    with pytest.raises(RuntimeError, match=error):
        _bajar_sitemap(tmp_path, monkeypatch, sitio)


# ── Botiga y FarmaShop: dos tiendas del mismo Magento ────────────────────────

def _magento_real() -> dict:
    """Las respuestas de verdad (09/12/2026, recortadas): el storeConfig de cada tienda y, vistos
    desde cada una, un televisor de Botiga, una melatonina de FarmaShop y un camión de juguete de
    Botiga que en FarmaShop tiene página (url_rewrites) pero no categorías: su página da 404 en
    FarmaShop y abre en Botiga."""
    return json.loads(_texto("magento_botiga.json"))


def test_el_televisor_tiene_pagina_solo_en_botiga_y_la_melatonina_solo_en_farmashop():
    """La evidencia: el mismo producto desde cada tienda. En la que no es la suya, sin página
    (url_rewrites vacío) o sin categorías: el camión tiene página en FarmaShop pero no categorías, y
    ahí da 404. Por eso hacen falta las dos."""
    real = _magento_real()
    tv, mel, camion = ({t: real[t][p]["data"]["products"]["items"][0] for t in ("default", "botiga_view")}
                       for p in ("televisor", "melatonina", "camion"))
    assert tv["default"]["url_rewrites"] == [] and tv["default"]["categories"] == []
    assert tv["botiga_view"]["url_rewrites"] == [{"url": "lg-tv-smart-uhd-4k-50.html"}]
    assert mel["botiga_view"]["url_rewrites"] == [] and mel["default"]["url_rewrites"]
    assert camion["default"]["url_rewrites"] and camion["default"]["categories"] == []
    assert camion["botiga_view"]["url_rewrites"] and camion["botiga_view"]["categories"]
    assert real["botiga_view"]["storeConfig"]["data"]["storeConfig"] == {"store_code": "botiga_view",
                                                                         "root_category_id": 48001}


class _GraphQLDosTiendas:
    """El GraphQL de FarmaShop y Botiga de mentira, con sus reglas de verdad: la tienda sale del
    header «Store» (sin él, FarmaShop), el filtro por categoría no separa las tiendas (la raíz de
    FarmaShop y su «Hogar» traen también lo de Botiga) y cada producto tiene página (url_rewrites) y
    categorías en la tienda que lo vende. El televisor, la melatonina y el camión son las respuestas
    de verdad."""

    def __init__(self):
        real = _magento_real()
        self.productos = {
            "tv": {t: real[t]["televisor"]["data"]["products"]["items"][0] for t in ("default", "botiga_view")},
            "melatonina": {t: real[t]["melatonina"]["data"]["products"]["items"][0]
                           for t in ("default", "botiga_view")},
            "camion": {t: real[t]["camion"]["data"]["products"]["items"][0] for t in ("default", "botiga_view")},
            "anafe": self._producto("1022279", "Anafe Vitrocerámico James", 15990, {"botiga_view"}),
            "shampoo": self._producto("86127", "Shampoo", 450, {"default"}),
            "vaso": self._producto("1042589", "Vaso Térmico Discovery", 790, {"default", "botiga_view"}),  # las dos
            "mate": self._producto("620011", "Mate de Calabaza", 390, {"default"}),  # solo en la raíz de FarmaShop
        }
        self.categorias = {
            "2": ["tv", "melatonina", "anafe", "shampoo", "vaso", "camion", "mate"],  # la raíz de FarmaShop: todo
            "4939": ["melatonina", "shampoo"],                                # Salud
            "4940": ["tv", "anafe", "vaso", "camion"],                        # Hogar de FarmaShop: trae lo de Botiga
            "48001": ["tv", "anafe", "vaso", "camion"],                       # Botiga_Base
            "48019": ["tv", "anafe", "vaso", "camion"],                       # Electrónica de Botiga
        }
        self.hijas = {"2": ["4939", "4940"], "48001": ["48019"]}
        self.tiendas: list[str] = []
        self.raiz_con_categorias = False  # si alguna página de la raíz pidió las categorías

    @staticmethod
    def _producto(sku, nombre, precio, tiendas):
        precios = {"minimum_price": {"final_price": {"value": precio, "currency": "UYU"},
                                     "regular_price": {"value": precio}}}
        clave = nombre.lower().replace(" ", "-")
        return {t: {"name": nombre, "sku": sku, "url_key": clave, "price_range": precios,
                    "url_rewrites": [{"url": f"{clave}.html"}] if t in tiendas else [],
                    "categories": [{"id": 7}] if t in tiendas else []}
                for t in ("default", "botiga_view")}

    def __call__(self, url, json=None, headers=None, timeout=None):
        tienda = (headers or {}).get("Store") or "default"
        self.tiendas.append(tienda)
        consulta, variables = json["query"], json["variables"]
        if "storeConfig" in consulta:
            raiz = 48001 if tienda == "botiga_view" else 2
            return _Resp(datos={"data": {"storeConfig": {"store_code": tienda, "root_category_id": raiz}}})
        if "categoryList" in consulta:
            hijas = self.hijas.get(variables["id"], [])
            return _Resp(datos={"data": {"categoryList": [{"children": [{"id": h, "name": h} for h in hijas]}]}})
        assert "url_rewrites" in consulta  # su página, siempre
        con_categorias = "categories" in consulta
        n, p = variables["pageSize"], variables["currentPage"]
        if variables["cat"] in ("2", "48001") and n > 1 and con_categorias:
            self.raiz_con_categorias = True  # las páginas hondas de la raíz cortan a los 30 s con ellas
        items = [self.productos[x][tienda] for x in self.categorias[variables["cat"]]]
        if not con_categorias:  # el GraphQL no devuelve lo que no se pidió
            items = [{k: v for k, v in it.items() if k != "categories"} for it in items]
        return _Resp(datos={"data": {"products": {"total_count": len(items), "items": items[(p - 1) * n:p * n]}}})


def _bajar_magento(tmp_path, monkeypatch, sitio, cadena, base):
    monkeypatch.setattr(st.requests, "post", sitio)
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, cadena)
    st.bajar_magento(salida, cadena, base)
    salida.cerrar()
    return {f["sku"]: f for f in _filas(salida)}, salida


def test_botiga_se_baja_con_su_tienda_y_su_arbol(tmp_path, monkeypatch):
    sitio = _GraphQLDosTiendas()
    filas, salida = _bajar_magento(tmp_path, monkeypatch, sitio, "Botiga", "https://botiga.test")
    assert set(sitio.tiendas) == {"botiga_view"}  # todas las consultas, con su tienda en el header
    assert sorted(filas) == ["1022279", "1042589", "755511", "931806"]
    tv = filas["931806"]
    assert (tv["cadena"], tv["precio"], tv["moneda"]) == ("Botiga", 22781.0, "UYU")
    assert tv["url"] == "https://botiga.test/lg-tv-smart-uhd-4k-50.html"  # su página: abre en Botiga
    assert salida.cobertura["publica"] == salida.cobertura["vistos"] == 4


def test_farmashop_sin_lo_de_botiga_aunque_su_filtro_lo_traiga(tmp_path, monkeypatch):
    """El «Hogar» de FarmaShop y su raíz traen el televisor y el anafe de Botiga, sin página en
    FarmaShop, y el camión, con página pero sin categorías (404): no son filas (así se colaban, con
    un link que daba 404). El vaso se vende en las dos: está en las dos, una vez en cada una. Lo que
    publica es lo de su raíz menos lo de la otra tienda."""
    sitio = _GraphQLDosTiendas()
    filas, salida = _bajar_magento(tmp_path, monkeypatch, sitio, "FarmaShop", "https://farma.test")
    assert set(sitio.tiendas) == {"default"}
    # El mate cuelga solo de la raíz: sale en el barrido, que pide la página y no las categorías.
    assert sorted(filas) == ["1042589", "620011", "753807", "86127"] and not sitio.raiz_con_categorias
    assert filas["753807"]["url"] == "https://farma.test/melatonina-3mg-60-comprimidos.html"
    assert salida.cobertura == {
        "unidad": "productos", "publica": 4, "vistos": 4, "con_precio": 4,
        "referencia": "total_count de la raíz (category_id 2), sin lo que es de la otra tienda (sin página o "
                      "sin categorías en esta)"}
    assert salida.extra == {"de_la_otra_tienda": 3}
    assert vs.cobertura_completa("FarmaShop", {"cobertura": salida.cobertura, "sucursales": {}})


def test_botiga_si_el_graphql_no_contesta_como_su_tienda_se_corta(monkeypatch):
    """Bajaría lo de FarmaShop con el nombre de Botiga."""
    default = _magento_real()["default"]["storeConfig"]["data"]
    monkeypatch.setattr(st, "_magento", lambda cadena, base, query, variables, intentos=3: default)
    with pytest.raises(RuntimeError, match="no contestó como su tienda"):
        st._raiz_magento("Botiga", "https://botiga.test")
    assert st._raiz_magento("FarmaShop", "https://farma.test") == "2"  # FarmaShop ni pregunta


# ── Los nombres, como se ven en la página ────────────────────────────────────

def test_electrohogar_sin_entidades_html(tmp_path, monkeypatch):
    """La Store API de WooCommerce manda «CARGA FRONTAL &#8211; SAMSUNG»: el Excel lo mostraba así (82
    filas de Electrohogar el 09/12/2026). La búsqueda en vivo ya lo desescapaba: ahora, el mismo nombre."""
    producto = {"id": 7, "sku": "WF-1", "name": "SECARROPAS CON IA CARGA FRONTAL &#8211; SAMSUNG",
                "permalink": "https://electrohogar.test/producto/secarropas/",
                "prices": {"price": "4990000", "regular_price": "5490000", "currency_minor_unit": 2,
                           "currency_code": "UYU"},
                "brands": [{"name": "Samsung"}], "categories": [{"name": "Lavado &amp; Secado"}]}

    class Pagina:
        headers = {"X-WP-Total": "1", "X-WP-TotalPages": "1"}

        def json(self):
            return [producto]

    monkeypatch.setattr(st, "_pedir_pagina", lambda cadena, p, url, params, leer: leer(Pagina()))
    salida = st.Salida(tmp_path, "Electrohogar")
    st.bajar_woocommerce(salida, "Electrohogar", "https://electrohogar.test")
    salida.cerrar()
    fila = _filas(salida)[0]
    assert fila["nombre"] == "SECARROPAS CON IA CARGA FRONTAL – SAMSUNG"
    assert (fila["categoria"], fila["precio"], fila["precio_lista"]) == ("Lavado & Secado", 49900.0, 54900.0)


def test_magento_sin_entidades_html(tmp_path, monkeypatch):
    """Mosca y Pigalle mandan «15,6&quot;» y «&quot;Cielo&quot;» (57 y 1 filas el 09/12/2026)."""
    item = {"sku": "P1", "name": "Body Touch &quot;Cielo&quot; Body mist con aloe vera 200ml", "url_key": "body-touch",
            "price_range": {"minimum_price": {"final_price": {"value": 390.0, "currency": "UYU"},
                                              "regular_price": {"value": 390.0}}}}

    def magento(cadena, base, query, variables, intentos=3):
        if "categoryList" in query:
            return {"categoryList": [{"children": []}]}
        return {"products": {"total_count": 1, "items": [item]}}

    monkeypatch.setattr(st, "_magento", magento)
    salida = st.Salida(tmp_path, "Pigalle")
    st.bajar_magento(salida, "Pigalle", "https://www.pigalle.test")
    salida.cerrar()
    assert _filas(salida)[0]["nombre"] == 'Body Touch "Cielo" Body mist con aloe vera 200ml'


# ── Las 22, en todos lados ───────────────────────────────────────────────────

def test_las_22_estan_en_la_corrida_de_los_lunes(tmp_path):
    disponibles = st.cadenas_disponibles(tmp_path, None)
    assert list(disponibles) == vs.CADENAS
    # Los lunes, desde el 29/12/2026, el scrapeo total: todas menos las que no dejan entrar al
    # servidor, Super en Casa (servidores de fuera de Uruguay) y Electrohogar (su verificación
    # anti-robots). El adjunto del mail sigue siendo lo que usa pricing.
    afuera = {"SuperEnCasa", "Electrohogar"}
    assert vs.DEL_LUNES == [c for c in vs.CADENAS if c not in afuera] and set(vs.NO_DESDE_EL_SERVIDOR) == afuera
    assert scrapeo_liviano.ESPERADAS == vs.DEL_ADJUNTO == ["GDU", "Ta-Ta", "ElDorado"]
    for cadena in vs.CADENAS:
        assert vs.DOMINIOS[cadena] and cadena in pe.TOPES_MIN, cadena
    for cadena in NUEVAS:
        assert cadena in pe.EN_PARALELO  # esperan al sitio: en la segunda fila
    assert vs.NOMBRES["ZonaTecno"] == "Zona Tecno" and vs.NOMBRES["EstacionHogar"] == "Estación Hogar"
    # El Excel por sucursal arma todas: un JSONL de cada una.
    assert {archivo for _, archivo, _ in sps.CADENAS} == {f"{c}.jsonl" for c in vs.CADENAS}
    # Ninguna queda afuera de la Cobertura por «no se puede».
    assert se.SIN_CATALOGO == []


def test_cada_cadena_nueva_con_su_sitio_y_el_nombre_de_buscar_precios(tmp_path, monkeypatch):
    """La clave va sin espacios (el .sh separa por espacios); las filas, con el nombre de Buscar
    precios, que es el que espera el Excel por sucursal."""
    llamadas = {}
    monkeypatch.setattr(st, "bajar_fenicio", lambda s, cadena, base, limite=None: llamadas.update({cadena: base}))
    monkeypatch.setattr(st, "bajar_sitemap", lambda s, cadena, base, limite=None: llamadas.update({cadena: base}))
    disponibles = st.cadenas_disponibles(tmp_path, None)
    for clave in ("DIMM", "Stienda", "ZonaTecno", "AMV", "Fama", "EstacionHogar"):
        disponibles[clave](None)
    assert llamadas == {**{c: ls.FENICIO[c] for c in ("DIMM", "Stienda", "Zona Tecno", "AMV")},
                        "Fama": ls.FAMA_BASE, "Estación Hogar": ls.ESTACIONHOGAR_BASE}
    en_el_excel = {valor for _, _, valor in sps.CADENAS}
    assert set(llamadas) <= en_el_excel and "Botiga" in en_el_excel
    # Y son las mismas que usa Buscar precios para esas cadenas.
    assert set(llamadas) <= set(ls._CADENAS_TODAS)


def test_sin_cadenas_corre_todas_tambien_botiga(tmp_path, monkeypatch):
    """Antes Botiga quedaba afuera si no se la pedía por nombre (contaba todo dos veces)."""
    corridas = []

    def falsa(nombre):
        def bajar(salida):
            corridas.append(nombre)
            salida.fila(cadena=nombre, sku="1", nombre="Producto", precio=10.0, moneda="UYU", url="https://x")
            salida.medir(1, 1, 1, "productos", "prueba")
        return bajar

    monkeypatch.setattr(st, "cadenas_disponibles", lambda cache, limite, *_: {c: falsa(c) for c in vs.CADENAS})
    assert st.main(["--dir", str(tmp_path), "--sin-excel"]) == 0
    assert corridas == vs.CADENAS
    assert set(json.loads((tmp_path / "resumen.json").read_text(encoding="utf-8"))) == set(vs.CADENAS)


def _jsonl(carpeta: Path, archivo: str, filas: list[dict]) -> None:
    (carpeta / archivo).write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in filas),
                                   encoding="utf-8")


def _fila(cadena: str, sku: str, precio: float, moneda: str = "USD") -> dict:
    return {"cadena": cadena, "sucursal_id": None, "sucursal": None, "sku": sku, "barcode": None,
            "nombre": f"Producto {sku}", "marca": "M", "categoria": "C", "precio": precio, "precio_lista": None,
            "moneda": moneda, "url": f"https://x/{sku}", "bajado": "2026-12-14T00:10:00"}


def test_el_excel_por_sucursal_arma_tambien_las_nuevas(tmp_path):
    _jsonl(tmp_path, "Fama.jsonl", [_fila("Fama", "2312", 62.0), _fila("Fama", "13045", 5590.0, "UYU")])
    _jsonl(tmp_path, "ZonaTecno.jsonl", [_fila("Zona Tecno", "109208109208", 659.0)])
    indice = sps.armar(tmp_path, tmp_path / "excel", "2026-12-14")
    assert sorted(a["archivo"] for a in indice["archivos"]) == [
        "Precios Fama 2026-12-14.xlsx", "Precios Zona Tecno 2026-12-14.xlsx"]
    assert indice["cadenas"]["Fama"] == {"sucursales": 1, "filas": 2}
    # «Faltan» son las de los lunes que no vinieron: desde el 29/12/2026, el total (Super en Casa y
    # Electrohogar no se bajan desde el servidor: no faltan).
    afuera = ("Fama", "Zona Tecno", "Super en Casa", "Electrohogar")
    assert indice["faltan"] == [n for n, _, _ in sps.CADENAS if n not in afuera]
    assert len(indice["faltan"]) == 20 and "Electrohogar" not in indice["faltan"]
    from openpyxl import load_workbook
    hoja = load_workbook(tmp_path / "excel" / "Precios Fama 2026-12-14.xlsx")["Precios"]
    assert {hoja.cell(row=i, column=1).value for i in (2, 3)} == {sps.SIN_SUCURSAL}


def test_la_cobertura_explica_las_22(tmp_path):
    """Las que vinieron, con su alcance (Fama y Estación Hogar en páginas); las que no vinieron esta
    semana, con su nombre y «NO SE BAJÓ ESTA SEMANA»; y que no falta ninguna por «no se puede»."""
    _jsonl(tmp_path, "EstacionHogar.jsonl", [_fila("Estación Hogar", str(n), 100.0 + n) for n in range(4)])
    _jsonl(tmp_path, "Botiga.jsonl", [_fila("Botiga", "931806", 22781.0, "UYU")])
    resumen = {
        "EstacionHogar": {"cobertura": {"unidad": "páginas de producto", "referencia": "sitemap", "publica": 6,
                                        "vistos": 6, "con_precio": 6}, "sucursales": {}, "fallidos_total": 0},
        "Botiga": {"cobertura": {"unidad": "productos", "referencia": "raíz", "publica": 1, "vistos": 1,
                                 "con_precio": 1}, "sucursales": {}, "fallidos_total": 0},
    }
    (tmp_path / "resumen.json").write_text(json.dumps(resumen), encoding="utf-8")
    # Todo lo bajado (el adjunto del mail lleva solo lo de pricing: test_scrapeo_liviano.py).
    resultado = scrapeo_liviano.armar(tmp_path, tmp_path / "liviano.xlsx", recorte=None)
    assert set(resultado["fallaron"]) == set(vs.DEL_ADJUNTO)
    from openpyxl import load_workbook
    filas = [[c for c in fila] for fila in load_workbook(tmp_path / "liviano.xlsx")["Cobertura"].iter_rows(values_only=True)]
    por_cadena = {f[0]: f for f in filas if f and f[0]}
    assert por_cadena["Estación Hogar"][1] == "Catálogo completo: 6 de 6 páginas de producto (4 productos con precio)"
    assert por_cadena["Estación Hogar"][2] == se.NOTAS["Estación Hogar"]
    assert por_cadena["Botiga"][1].startswith("Catálogo completo") and "árbol" in por_cadena["Botiga"][2]
    for clave in vs.DEL_ADJUNTO:
        assert por_cadena[se.nombre_en_la_cobertura(clave)][1] == se.NO_SE_BAJO, clave
    assert por_cadena["Disco, Devoto y Géant"][1] == se.NO_SE_BAJO
    # Una que no es del adjunto y no vino no figura como «no se bajó» (el veredicto la juzga).
    assert "Zona Tecno" not in por_cadena
    assert any(f and f[2] == se.TODAS_ESTAN for f in filas)


def test_el_veredicto_juzga_las_paginas_y_reconoce_los_nombres_nuevos(tmp_path):
    entrada = {"filas": 4345, "estado": "terminó", "limitada": False, "fallidos": [], "fallidos_total": 0,
               "cobertura": {"unidad": "páginas de producto", "referencia": "sitemap", "publica": 4740,
                             "vistos": 4740, "con_precio": 4696}, "sucursales": {}, "fin": "natural", "extra": {}}
    (tmp_path / "resumen.json").write_text(json.dumps({"EstacionHogar": entrada}), encoding="utf-8")
    (tmp_path / "cadenas.tsv").write_text("EstacionHogar\t0\t1\t2\n", encoding="utf-8")
    r = vs.juzgar("EstacionHogar", vs.Corrida(tmp_path), con_calidad=False)
    assert r["resultado"] == vs.COMPLETA and r["linea"] == "4.740 de 4.740 páginas de producto (100 %)"
    assert vs._normalizar("Zona Tecno: la página 3 no contestó") == vs._normalizar("Estación Hogar: la página 9 no contestó")


def test_el_control_de_precios_tambien_mira_las_nuevas(tmp_path):
    """El control de precios de los lunes (verificar_precios.py, #168) sortea filas de cada cadena por la
    clave de los lunes; las de Zona Tecno y Estación Hogar dicen el nombre de Buscar precios, que es con el
    que las busca el chequeo diario. Sin esto quedaban «sin muestra»."""
    import verificar_precios as vp

    for clave, nombre in (("ZonaTecno", "Zona Tecno"), ("EstacionHogar", "Estación Hogar"), ("Fama", "Fama")):
        salida = st.Salida(tmp_path, clave)
        for n in range(3):
            salida.fila(cadena=nombre, sku=str(n), nombre=f"Producto {n}", precio=10.0 + n, moneda="USD", url="https://x")
        salida.cerrar()
        muestra = vp.tomar_muestra(tmp_path, clave, 15, vp.referencias(), __import__("random").Random(1))
        assert list(muestra) == [nombre] and len(muestra[nombre]) == 3, clave
        assert vp.grupo_de(nombre) == clave
    productos = [{"cadena": "Estación Hogar", "estado": "igual"}, {"cadena": "Zona Tecno", "estado": "distinto"}]
    conteo = vp.resumir(productos, ["EstacionHogar", "ZonaTecno"])
    assert (conteo["EstacionHogar"]["igual"], conteo["ZonaTecno"]["distinto"]) == (1, 1)


# ── Ta-Ta y El Dorado con todas sus sucursales, para relacionar ──────────────

def test_ta_ta_y_el_dorado_con_todas_sus_sucursales(tmp_path):
    """El precio de la sucursal de referencia (Montevideo) si el producto está ahí, aunque no sea el más
    repetido; si no está, el más repetido, con la sucursal de donde salió (al cargarlo en una lista, la
    plataforma lo pide en la de la lista). Antes lo que no estaba en Montevideo no existía."""
    salida = rt._salida_de_referencia()(tmp_path, "Ta-Ta")
    for suc, precio in (("tatauymontevideo", 100), ("tatauysalto", 90), ("tatauyrocha", 90)):
        salida.fila(cadena="Ta-Ta", sku="7", nombre="Galletas", precio=precio, sucursal_id=suc, sucursal=suc)
    for suc, precio in (("tatauysalto", 55), ("tatauyrocha", 50), ("tatauycolonia", 50)):
        salida.fila(cadena="Ta-Ta", sku="8", nombre="Yerba", precio=precio, sucursal_id=suc, sucursal=suc)
    salida.fila(cadena="ElDorado", sku="R1", nombre="Arroz", precio=70, sucursal_id="eldoradouy770")
    salida.cerrar()
    filas = {f["sku"]: f for f in (json.loads(x) for x in (tmp_path / "Ta-Ta.jsonl").read_text(
        encoding="utf-8").splitlines())}
    assert (filas["7"]["precio"], filas["7"]["sucursal_id"], filas["7"]["sucursales"]) == (100, "tatauymontevideo", 3)
    assert (filas["8"]["precio"], filas["8"]["sucursal_id"], filas["8"]["sucursales"]) == (50, "tatauycolonia", 3)
    assert (filas["R1"]["precio"], filas["R1"]["sucursal_id"]) == (70, "eldoradouy770")
    assert rt.REFERENCIA_SUCURSAL == {"Ta-Ta": "tatauymontevideo", "ElDorado": "eldoradouy2099"}


def test_bajar_para_relacionar_no_deja_ta_ta_ni_el_dorado_en_una_sola_sucursal(tmp_path, monkeypatch):
    from app.services.scraper import eldorado_rest as eldorado
    from app.services.scraper import tata_graphql as tata

    vistas = {}

    def disponibles(cache, limite):
        def bajar(salida):
            vistas["Ta-Ta"], vistas["ElDorado"] = len(tata.SUCURSALES), len(eldorado.SUCURSALES)
            salida.fila(cadena="Ta-Ta", sku="7", nombre="Galletas", precio=100, sucursal_id="tatauymontevideo")
        return {"Ta-Ta": bajar, "ElDorado": bajar}

    monkeypatch.setattr(st, "cadenas_disponibles", disponibles)
    monkeypatch.setattr(rt, "codigos_de_tata", lambda carpeta: 0)
    assert rt.bajar(tmp_path, ["Ta-Ta", "ElDorado"]) == 0
    assert vistas == {"Ta-Ta": 15, "ElDorado": 17}
    assert "Botiga" in rt.CADENAS and "Botiga" in rt.COLUMNAS_FICHA
