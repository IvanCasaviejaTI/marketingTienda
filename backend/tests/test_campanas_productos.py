"""Campañas de la competencia: los productos de cada promo (la hoja «Productos en promo»). Salen de la
colección a la que lleva el banner, sin un scrapeo aparte: la página de la colección de GDU que ya se
abría, el pedido al catálogo de El Dorado que ya se hacía (con 50 filas) y un pedido al buscador de
Ta-Ta por colección. Sin red: el HTML y los JSON son recortes de lo que contestaron los sitios el
14/12/2026 (backend/scripts/campanas/campanas_del_dia.py)."""
import datetime as dt
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "campanas"))
import campanas_del_dia as cd  # noqa: E402

HOY = dt.date(2026, 12, 14)

# Recortes de dos .product-item de una landing GR_COL de GDU (Disco y Géant, 14/12/2026).
ITEM_COCA = """
<div class="product-item"><div class="prod-item-box"><div class="top-content">
<div class="cucarda-icon vin-l"><img alt="Refrescos 2x$299 (1 al 31/12/2026)" data-image-src="https://admincms.blob.core.windows.net/strapi-uploads-gdu/assets/cuca.png" src="data:image/gif;base64,R0lGOD"/></div>
<figure><a class="w-100" href="/product/refresco-coca-cola-2-5-l/591229" role="button"><img alt="Refresco COCA COLA 2.5 L" class="prod-img-ppal" src="https://gdu-multimedia.azurewebsites.net/api/gdu/multimedia/x/content"/></a></figure>
</div>
<div class="prod-desc"><div class="desc-top"><h3><a href="/product/refresco-coca-cola-2-5-l/591229" role="button">Refresco COCA COLA 2.5 L</a></h3></div>
<div class="desc-middle"><div class="prod-cats"><a href="/products/brand/1958" role="button">COCA COLA</a></div></div>
<div class="desc-prices"><div class="product-prices" data-nosnippet=""><div class="price"><div class="text"><span class="mon">$</span>
<span class="val">200</span></div></div></div><div class="product-prices prices-bank" data-nosnippet=""><div class="price dcto santander"><div class="text"><span class="mon">$</span>
<span class="val">160</span></div>
<div class="lbl-dcto"><img alt="Hiper Más" src="img/hiper-mas.png"/><div class="lbl-text">20%OFF</div></div></div></div></div></div></div></div>
"""
ITEM_CAFE = """
<div class="product-item"><div class="prod-item-box"><div class="top-content">
<figure><a class="w-100" href="/product/cafe-aguila-1-kg/640458" role="button"><img alt="Café ÁGUILA 1 kg" class="prod-img-ppal"/></a></figure>
</div>
<div class="prod-desc"><div class="desc-top"><h3><a href="/product/cafe-aguila-1-kg/640458" role="button">Café ÁGUILA 1 kg</a></h3></div>
<div class="desc-middle"><div class="prod-cats"><a href="/products/brand/1085" role="button">AGUILA</a></div></div>
<div class="desc-prices"><div class="product-prices" data-nosnippet=""><div class="price"><div class="before" style="margin-right: 3px"><span class="mon">$</span>
<span class="val">1124</span></div><div class="text"><span class="mon">$</span>
<span class="val">949</span></div></div></div><div class="product-prices prices-bank" data-nosnippet=""><div class="price dcto santander"><div class="text"><span class="mon">$</span>
<span class="val">759</span></div>
<div class="lbl-dcto"><img alt="Hiper Más" src="img/hiper-mas.png"/><div class="lbl-text">20%OFF 3x2 con Hipermas Santander</div></div></div></div></div></div></div></div>
"""


def landing(titulo: str, *items: str) -> str:
    return f"<html><head><title>Resultados de {titulo} </title></head><body>{''.join(items)}</body></html>"


# Lo que contesta el catálogo de El Dorado por la colección 788 (recortado).
CATALOGO_788 = [
    {"productName": "Cerveza Patricia Lata 473Cc", "brand": "Patricia", "link": "https://www.eldorado.com.uy/cerveza-patricia/p",
     "productClusters": {"788": "Especial Cerveza"},
     "items": [{"itemId": "8114", "ean": "7730452003740", "sellers": [{"commertialOffer": {
         "Price": 95.0, "ListPrice": 95.0,
         "Teasers": [{"<Name>k__BackingField": "6x4", "<Conditions>k__BackingField": {"<MinimumQuantity>k__BackingField": 6}}]}}]}]},
    {"productName": "Cerveza Estrella Galicia Lager Lata 473ml", "brand": "Estrella Galicia", "linkText": "cerveza-estrella",
     "items": [{"itemId": "45881", "ean": "7898953990157", "sellers": [{"commertialOffer": {
         "Price": 79.0, "ListPrice": 127.0, "Teasers": []}}]}]},
    {"productName": "Sin precio", "items": [{"itemId": "1", "sellers": [{"commertialOffer": {"Price": 0}}]}]},
]


def nodo_tata(nombre, sku, precio, lista, dolares=False):
    return {"node": {"name": nombre, "sku": sku, "gtin": f"1000{sku}", "slug": f"{nombre.lower().replace(' ', '-')}-{sku}",
                     "brand": {"name": "Pampers"}, "hasMulticurrencyPrice": dolares,
                     "offers": {"lowPrice": precio, "offers": [{"price": precio, "listPrice": lista}]}}}


BUSCADOR_8852 = {"data": {"search": {"products": {"pageInfo": {"totalCount": 5}, "edges": [
    nodo_tata("Pañales Pampers Confort Sec Talle P 72 U", "12849", 990, 1539),
    nodo_tata("Pañales Pampers Confort Sec Talle M 70 U", "8638", 990, 1539)]}}}}


class _Resp:
    def __init__(self, cuerpo, headers=None):
        self.cuerpo, self.headers = cuerpo, headers or {}
        self.text = cuerpo if isinstance(cuerpo, str) else json.dumps(cuerpo)

    def json(self):
        return json.loads(self.text)


class _Web:
    """Contesta por URL (sin la parte de después de «?» si no está la URL entera) y anota lo pedido."""

    def __init__(self, respuestas: dict):
        self.respuestas, self.pedidas = respuestas, []

    def pedir(self, metodo, url, **_):
        self.pedidas.append((metodo, url))
        if metodo == "POST":  # el CMS de bases de GDU
            return _Resp([])
        r = self.respuestas.get(url) or self.respuestas.get(url.split("?")[0])
        return None if r is None else (r if isinstance(r, _Resp) else _Resp(r))

    def get(self, url, **kw):
        return self.pedir("GET", url, **kw)


def test_un_numero_como_lo_escriben_las_cadenas():
    assert cd.numero("1124") == 1124 and cd.numero("1.124") == 1124 and cd.numero("$ 1.299,50") == 1299.5
    assert cd.numero("99,90") == 99.9 and cd.numero(144.9) == 144.9 and cd.numero("") is None


def test_gdu_los_productos_de_la_pagina_de_la_coleccion():
    prods = cd.productos_gdu(landing("Ahorrá y disfrutá", ITEM_COCA, ITEM_CAFE, ITEM_CAFE), "https://www.disco.com.uy/")
    assert len(prods) == 2  # el café repetido va una vez
    coca, cafe = prods
    assert coca == {"nombre": "Refresco COCA COLA 2.5 L", "marca": "COCA COLA", "moneda": "$", "precio": 200,
                    "precio_antes": None, "precio_con": 160, "condicion": "Refrescos 2x$299 (1 al 31/12/2026) · 20%OFF Hiper Más",
                    "link": "https://www.disco.com.uy/product/refresco-coca-cola-2-5-l/591229", "codigo": "591229"}
    assert (cafe["precio"], cafe["precio_antes"], cafe["precio_con"]) == (949, 1124, 759)
    assert cafe["condicion"] == "20%OFF 3x2 con Hipermas Santander"  # «Hiper Más» ya está: no se repite
    assert cd.productos_gdu("<html><title>x</title></html>", "https://www.disco.com.uy/") == []


def test_gdu_en_dolares_y_el_precio_por_kilo():
    """El lavarropas sale en dólares, como en la página. La pavita: $209 el kilo y, con Hiper Más,
    $586 la pieza entera (14/12/2026): son otra unidad y no se ponen lado a lado."""
    lavarropas = (ITEM_CAFE.replace('<span class="mon">$</span>', '<span class="mon">U$S</span>')
                  .replace(">1124<", ">999<").replace(">949<", ">899<").replace(">759<", ">719<"))
    pavita = ITEM_CAFE.replace(">1124<", ">249<").replace(">949<", ">209<").replace(">759<", ">586<")
    (lav,) = cd.productos_gdu(landing("Samsung", lavarropas), "https://www.disco.com.uy/")
    assert (lav["moneda"], lav["precio"], lav["precio_antes"], lav["precio_con"]) == ("U$S", 899, 999, 719)
    assert "U$S" not in lav["condicion"] and "719" not in lav["condicion"]
    (pav,) = cd.productos_gdu(landing("Comidas", pavita), "https://www.disco.com.uy/")
    assert (pav["moneda"], pav["precio"], pav["precio_antes"], pav["precio_con"]) == ("$", 209, 249, None)


def test_sin_marca_queda_en_blanco():
    """GDU pone «-» en la marca de lo que no tiene (los juguetes de la corrida del 14/12/2026)."""
    assert cd.producto("Squishy Pato", "https://x/p", 899, marca="-")["marca"] == ""
    assert cd.producto("Squishy Pato", "https://x/p", 899, marca=" — ")["marca"] == ""
    assert cd.producto("Coca-Cola 2,5 L", "https://x/p", 200, marca="COCA-COLA")["marca"] == "COCA-COLA"


def test_el_dorado_los_productos_del_mismo_pedido_al_catalogo():
    prods = cd.productos_vtex_catalogo(CATALOGO_788, "https://www.eldorado.com.uy")
    assert [p["nombre"] for p in prods] == ["Cerveza Patricia Lata 473Cc", "Cerveza Estrella Galicia Lager Lata 473ml"]
    patricia, estrella = prods
    assert (patricia["precio"], patricia["precio_antes"], patricia["condicion"], patricia["codigo"]) == (95, None, "6x4", "7730452003740")
    assert (estrella["precio"], estrella["precio_antes"]) == (79, 127)
    assert estrella["link"] == "https://www.eldorado.com.uy/cerveza-estrella/p"
    assert cd.total_vtex(_Resp([], {"resources": "0-49/11"})) == 11 and cd.total_vtex(None) is None
    assert cd.productos_vtex_catalogo({"error": "x"}, "https://www.eldorado.com.uy") == []


def test_tata_el_buscador_filtrado_por_la_coleccion():
    url = cd.url_tata_coleccion("8852")
    variables = json.loads(unquote(parse_qs(urlparse(url).query, keep_blank_values=True)["variables"][0]))
    assert {"key": "productClusterIds", "value": "8852"} in variables["selectedFacets"]
    assert variables["first"] == cd.MAX_PRODUCTOS
    prods, total = cd.productos_tata(BUSCADOR_8852)
    assert total == 5 and [p["precio"] for p in prods] == [990, 990] and prods[0]["precio_antes"] == 1539
    assert prods[0]["link"] == "https://www.tata.com.uy/pañales-pampers-confort-sec-talle-p-72-u-12849/p"
    en_dolares, _ = cd.productos_tata({"data": {"search": {"products": {"edges": [nodo_tata("Tele", "9", 30000, 30000, True)]}}}})
    assert en_dolares[0]["condicion"] == "precio en pesos: la página lo muestra en dólares"
    assert cd.productos_tata({}) == ([], None)


def _web_tata():
    home = {"result": {"data": {"cmsHome": {"sections": [
        {"name": "Carousel", "data": {"allItems": [
            {"alt": "Pampers", "href": "/coleccion/8852?utm_campaign=pampers",
             "sources": [{"media": "(min-width: 1024px)", "srcSet": "https://tata.test/pampers.jpg"}]}]}},
        {"name": "PromotionalBanner", "data": {"allItems": [
            {"sources": [{"media": "(min-width: 1024px)", "srcSet": "https://tata.test/pampers2.jpg", "alt": "Pampers",
                          "href": "/coleccion/8852?utm_medium=bpp"}]},
            {"sources": [{"media": "(min-width: 1024px)", "srcSet": "https://tata.test/carnes.jpg", "alt": "Carnes",
                          "href": "/carnes?utm_campaign=carnes"}]}]}}]}}}}
    return _Web({"https://www.tata.com.uy/page-data/beneficios-y-promociones/page-data.json":
                  {"result": {"data": {"allCmsInstitutionalPage": {"edges": []}}}},
                  "https://www.tata.com.uy/page-data/index/page-data.json": home,
                  cd.url_tata_coleccion("8852"): BUSCADOR_8852})


def test_tata_un_pedido_por_coleccion_aunque_dos_banners_lleven_a_la_misma():
    web = _web_tata()
    items = cd.recolectar_tata(web, HOY)
    pampers = [i for i in items if i["link"].startswith("https://www.tata.com.uy/coleccion/8852")]
    assert len(pampers) == 2 and all(len(i["productos"]) == 2 and i["productos_total"] == 5 for i in pampers)
    assert pampers[0]["productos_de"] == "https://www.tata.com.uy/coleccion/8852"
    assert sum(1 for _, u in web.pedidas if "graphql" in u) == 1
    carnes = next(i for i in items if "carnes" in i["link"])
    assert "productos" not in carnes


def test_gdu_la_coleccion_se_abre_en_cada_cadena_con_su_precio():
    banner = ('<a href="/productos/landing/GR_COL_12666?utmi_pc=3x2_s3">'
              '<img src="https://admincms.blob.core.windows.net/strapi-uploads-gdu/3x2.png" alt="3x2"></a>')
    home = f"<html><body>{banner}</body></html>"
    cafe_geant = ITEM_CAFE.replace(">949<", ">999<")
    web = _Web({"https://www.disco.com.uy/": home, "https://www.devoto.com.uy/": "<html></html>",
                "https://www.geant.com.uy/": home,
                "https://www.disco.com.uy/productos/landing/GR_COL_12666": landing("3x2 Hipermas", ITEM_CAFE),
                "https://www.geant.com.uy/productos/landing/GR_COL_12666": landing("3x2 Hipermas", cafe_geant)})
    items = cd.recolectar_gdu(web, HOY, {})
    por_cadena = {i["cadena"]: i for i in items if i["tipo"] == "banner"}
    assert set(por_cadena) == {"Disco", "Géant"}
    assert por_cadena["Disco"]["coleccion"] == "3x2 Hipermas"
    assert por_cadena["Disco"]["productos"][0]["precio"] == 949 and por_cadena["Géant"]["productos"][0]["precio"] == 999
    assert por_cadena["Géant"]["productos_de"] == "https://www.geant.com.uy/productos/landing/GR_COL_12666"


def test_la_fila_lleva_los_productos_tambien_del_banner_que_se_unio_a_las_bases():
    prods = cd.productos_vtex_catalogo(CATALOGO_788, "https://www.eldorado.com.uy")
    bases = cd.item("El Dorado", "bases", "Especial Cerveza 6x4", texto="Llevá 6 y pagá 4 en cervezas seleccionadas.",
                    resumen="Especial Cerveza: 6x4 en cervezas", fuente="https://www.eldorado.com.uy/promos")
    banner = cd.item("El Dorado", "banner", "Especial Cerveza", descriptor="cerve Especial Cerveza",
                     link="https://www.eldorado.com.uy/788?map=productClusterIds", posicion="Banner de portada 1",
                     orden=101, fuente="https://www.eldorado.com.uy/", coleccion="Especial Cerveza", productos=prods,
                     productos_total=11, productos_de="https://www.eldorado.com.uy/788?map=productClusterIds",
                     ocr="ESPECIAL CERVEZA 6x4")
    sin = cd.item("El Dorado", "banner", "Regalos", link="https://www.eldorado.com.uy/regalos", orden=102,
                  posicion="Banner de portada 2", fuente="https://www.eldorado.com.uy/")
    filas = cd.unir([bases, banner, sin], HOY)
    assert len(filas) == 2
    cerveza = next(f for f in filas if "Cerveza" in f["promo"])
    assert cerveza["origen"] == "Bases y condiciones + banner"  # el banner se unió a las bases
    assert [p["nombre"] for p in cerveza["productos"]] == [p["nombre"] for p in prods]
    assert cerveza["productos_total"] == 11
    assert cerveza["productos_de"] == ["https://www.eldorado.com.uy/788?map=productClusterIds"]
    regalos = next(f for f in filas if "Regalos" in f["promo"])
    assert regalos["productos"] == [] and regalos["productos_total"] is None
    json.dumps(filas)  # va al JSON del día tal cual


def test_el_excel_tiene_la_hoja_de_productos(tmp_path):
    prods = cd.productos_vtex_catalogo(CATALOGO_788, "https://www.eldorado.com.uy")
    fila = {"cadena": "El Dorado", "promo": "[Banner] Especial Cerveza", "clave": "a", "productos": prods,
            "productos_total": 11, "productos_de": ["https://www.eldorado.com.uy/788?map=productClusterIds"]}
    ruta = tmp_path / "campanas.xlsx"
    cd.escribir_excel(ruta, [fila, {"cadena": "Disco", "promo": "Lunes Santander", "clave": "b"}], [], ["x"], {})
    wb = load_workbook(ruta)
    assert wb.sheetnames == ["Promos de hoy", "Nuevas hoy", cd.HOJA_PRODUCTOS, "Cómo se armó"]
    ws = wb[cd.HOJA_PRODUCTOS]
    assert [c.value for c in ws[1]] == [c[0] for c in cd.COLUMNAS_PRODUCTOS]
    filas = [[c.value for c in r] for r in ws.iter_rows(min_row=2)]
    assert [r[2] for r in filas] == ["Cerveza Patricia Lata 473Cc", "Cerveza Estrella Galicia Lager Lata 473ml",
                                     "… y 9 más: están en la colección (link de la derecha)"]
    assert filas[1][4:8] == ["$", 79, 127, None] and filas[0][8] == "6x4"
    assert ws.cell(row=2, column=10).hyperlink.target == "https://www.eldorado.com.uy/cerveza-patricia/p"
    assert ws.cell(row=2, column=11).hyperlink.target == "https://www.eldorado.com.uy/788?map=productClusterIds"


def test_sin_productos_la_hoja_lo_dice(tmp_path):
    ruta = tmp_path / "campanas.xlsx"
    cd.escribir_excel(ruta, [{"cadena": "Disco", "promo": "Lunes Santander", "clave": "b"}], [], ["x"], {})
    ws = load_workbook(ruta)[cd.HOJA_PRODUCTOS]
    assert ws.cell(row=2, column=2).value.startswith("Hoy ningún banner")
