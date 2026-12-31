"""Cada fila del scrapeo dice si el producto se puede comprar hoy (30/12/2026).

Santiago, de pricing: «¿hay alguna forma de saber si lo que te trae son artículos de venta activa?…
si tomo de referencia algo que hace tiempo ya no se vende y su precio quedó congelado, me guío mal».
Ivan: «fijate si podés extraer esto de todas las cadenas».

«disponible» es «si», «no» (sin stock o sin botón de compra: la fila queda, marcada) o «sin dato»
(la cadena no lo dice en lo que ya se baja: GDU, Super en Casa, Sodimac). Sin internet: los lectores
con respuestas guardadas de cada sitio (tests/data, recortadas) y las bajadas de los lunes contra
sitios de mentira.
"""
import copy
import json
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.services.scraper import eldorado_rest as ed
from app.services.scraper import live_search as ls
from app.services.scraper import tata_graphql as tata
from app.services.scraper.adapters import NO, SI, SIN_DATO, disponible_schema

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scrapeo_liviano as sl  # noqa: E402
import scrapeo_por_sucursal as sps  # noqa: E402
import scrapeo_total as st  # noqa: E402

DATOS = Path(__file__).resolve().parent / "data"


def _texto(nombre: str) -> str:
    return (DATOS / nombre).read_text(encoding="utf-8")


def _json(nombre: str):
    return json.loads(_texto(nombre))


def _filas(salida: st.Salida) -> list[dict]:
    return [json.loads(linea) for linea in salida.ruta.read_text(encoding="utf-8").splitlines()]


class _Resp:
    def __init__(self, datos=None, status=200, headers=None, text=""):
        self._datos, self.status_code, self.headers, self.text = datos, status, headers or {}, text

    def json(self):
        return self._datos

    def raise_for_status(self):
        if self.status_code >= 400:
            raise ls._requests.exceptions.HTTPError(f"HTTP {self.status_code}", response=self)


# ── schema.org (Ta-Ta, Fama, Estación Hogar) ─────────────────────────────────

@pytest.mark.parametrize("valor, esperado", [
    ("https://schema.org/InStock", (SI, None)),
    ("http://schema.org/InStock", (SI, None)),
    ("https://schema.org/OutOfStock", (NO, None)),
    ("https://schema.org/Discontinued", (NO, "Discontinued")),
    ("https://schema.org/PreOrder", (SI, "PreOrder")),        # se compra por encargo
    ("https://schema.org/BackOrder", (SI, "BackOrder")),
    (None, (SIN_DATO, None)), ("", (SIN_DATO, None)), ("https://schema.org/Algo", (SIN_DATO, None)),
])
def test_disponible_de_schema_org(valor, esperado):
    assert disponible_schema(valor) == esperado


# ── Ta-Ta: el availability de la oferta ──────────────────────────────────────

def test_ta_ta_dice_si_con_instock_y_no_con_outofstock():
    nodo = _json("tata_nodo.json")
    d = tata._parse_node(nodo, tata.SUCURSALES[0])
    assert (d["sku"], d["precio"], d["disponible"], d["disponible_detalle"]) == ("8413", 49, SI, None)
    agotado = copy.deepcopy(nodo)
    agotado["offers"]["offers"][0]["availability"] = "https://schema.org/OutOfStock"
    assert tata._parse_node(agotado)["disponible"] == NO
    sin_oferta = {**nodo, "offers": {"lowPrice": 49, "offers": []}}
    assert tata._parse_node(sin_oferta)["disponible"] == SIN_DATO


def test_ta_ta_lo_escribe_en_cada_fila(tmp_path, monkeypatch):
    nodo = _json("tata_nodo.json")
    agotado = copy.deepcopy(nodo)
    agotado.update(sku="9999", name="Agotado")
    agotado["offers"]["offers"][0]["availability"] = "https://schema.org/OutOfStock"
    monkeypatch.setattr(st.tata, "categorias", lambda: [{"slug": "almacen", "hijos": []}])
    monkeypatch.setattr(st.tata, "SUCURSALES", [tata.SUCURSALES[0]])
    monkeypatch.setattr(st.tata, "_fetch", lambda url, timeout=8: {"data": {"search": {"products": {
        "pageInfo": {"totalCount": 2}, "edges": [{"node": nodo}, {"node": agotado}]}}}})
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, "Ta-Ta")
    st.bajar_tata(salida)
    salida.cerrar()
    assert {f["sku"]: f["disponible"] for f in _filas(salida)} == {"8413": SI, "9999": NO}


# ── El Dorado y Farmacity (VTEX): lo agotado viene con su último precio ──────

def test_el_dorado_sin_stock_es_una_fila_que_dice_no():
    """El buscador nuevo no trae IsAvailable: vale AvailableQuantity (10.000 o 0)."""
    suc = ed.SUCURSALES[-2]
    con, sin = (ed.parse_items(p, suc) for p in _json("vtex_eldorado_stock.json"))
    assert [(r.sku, r.precio, r.disponible) for r in con] == [("1630533", 278.0, SI)]
    assert [(r.sku, r.precio, r.disponible) for r in sin] == [("1640059", 156.0, NO)]  # la fila queda


def test_farmacity_usa_isavailable():
    raw = _json("vtex_farmacity.json")[0]
    [rec] = ls.registros_farmacity(raw)
    assert rec.disponible == SI
    agotado = copy.deepcopy(raw)
    oferta = agotado["items"][0]["sellers"][0]["commertialOffer"]
    oferta.update(IsAvailable=False, AvailableQuantity=0)
    [rec] = ls.registros_farmacity(agotado)
    assert (rec.precio is not None, rec.disponible) == (True, NO)


@pytest.mark.parametrize("oferta, esperado", [
    ({"IsAvailable": True, "AvailableQuantity": 0}, SI),    # IsAvailable manda si viene
    ({"IsAvailable": False, "AvailableQuantity": 10}, NO),
    ({"AvailableQuantity": 10000}, SI), ({"AvailableQuantity": 0}, NO),
    ({}, SIN_DATO), ({"AvailableQuantity": "x"}, SIN_DATO),
])
def test_disponible_vtex(oferta, esperado):
    assert ed.disponible_vtex(oferta) == esperado


# ── Cover Company (Shopify): available de cada variante ──────────────────────

def test_cover_company_una_variante_agotada():
    """El listado (/products.json, el del scrapeo) trae `available` en cada variante; la ficha de un
    producto (/products/<handle>.json, la guardada, la del chequeo diario) no lo trae: «sin dato»."""
    prod = copy.deepcopy(_json("shopify_covercompany_producto.json")["product"])
    assert all("available" not in v for v in prod["variants"])
    assert {r.disponible for r in ls.registros_shopify(prod, "CoverCompany", ls.COVERCOMPANY_BASE)} == {SIN_DATO}
    prod["variants"] = prod["variants"][:2]
    prod["variants"][0]["available"], prod["variants"][1]["available"] = True, False  # como en /products.json
    recs = ls.registros_shopify(prod, "CoverCompany", ls.COVERCOMPANY_BASE)
    assert [(r.sku, r.disponible) for r in recs] == [("23386", SI), ("23488", NO)]


# ── Electrohogar (WooCommerce) ────────────────────────────────────────────────

def test_electrohogar_en_stock_para_reserva_sin_existencias_y_sin_boton():
    en_stock, reserva, agotado, sin_boton = _json("woocommerce_electrohogar_stock.json")
    assert ls.disponible_woocommerce(en_stock) == (SI, None)
    assert ls.disponible_woocommerce(reserva) == (SI, "Disponible para reserva")  # por encargo: se compra
    assert ls.disponible_woocommerce(agotado) == (NO, "Sin existencias")
    assert ls.disponible_woocommerce(sin_boton) == (NO, "no se puede comprar en la web")  # «Leer más»
    assert ls.disponible_woocommerce({"id": 1}) == (SIN_DATO, None)


def test_electrohogar_lo_escribe_en_cada_fila(tmp_path, monkeypatch):
    items = _json("woocommerce_electrohogar_stock.json")
    monkeypatch.setattr(st.requests, "get", lambda url, params=None, headers=None, timeout=None: _Resp(
        items, headers={"X-WP-Total": str(len(items)), "X-WP-TotalPages": "1"}))
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, "Electrohogar")
    st.bajar_woocommerce(salida, "Electrohogar", "https://electrohogar.test")
    salida.cerrar()
    filas = {f["nombre"]: (f["disponible"], f["disponible_detalle"]) for f in _filas(salida)}
    assert filas["SECARROPAS CON IA CARGA FRONTAL – SAMSUNG"] == (SI, "Disponible para reserva")
    assert filas["PURIFICADOR Y ENFRIADOR DE AGUA  ELECTROLUX"] == (NO, "Sin existencias")
    assert filas["SANDWICHERA 3 EN 1 UFESA"] == (SI, None)


# ── Fenicio: el data-disp del ítem ────────────────────────────────────────────

def test_fenicio_data_disp():
    pagina = _texto("fenicio_listado_sanroque.html")
    assert pagina.count("data-disp='1'") == 2
    _, _, productos = ls.fenicio_listado(pagina, "SanRoque")
    assert [p["disponible"] for p in productos] == [SI, SI]
    _, _, productos = ls.fenicio_listado(pagina.replace("data-disp='1'", "data-disp='0'", 1), "SanRoque")
    assert [p["disponible"] for p in productos] == [NO, SI]
    _, _, productos = ls.fenicio_listado(pagina.replace("data-disp='1'", ""), "SanRoque")
    assert [p["disponible"] for p in productos] == [SIN_DATO, SIN_DATO]


# ── Fama y Estación Hogar: la página del producto ─────────────────────────────

def test_estacion_hogar_sin_stock_tiene_precio_y_dice_no():
    """Lo agotado no trae el itemprop availability y abre el aviso «Producto sin stock.»: hoy salía
    como una fila más, con su precio (14 de 40 páginas de Estación Hogar el 30/12/2026)."""
    p = ls.producto_php(_texto("php_producto_eh_sin_stock.html"))
    assert (p["sku"], p["precio"], p["precio_lista"], p["moneda"]) == ("10205", 408.0, 439.0, "USD")
    assert (p["disponible"], p["disponible_detalle"]) == (NO, "la página dice «Producto sin stock»")


def test_estacion_hogar_con_stock_y_sin_ningun_dato():
    pagina = _texto("php_producto_eh_karcher.html")
    assert ls.producto_php(pagina)["disponible"] == SI  # <link itemprop="availability" …InStock>
    sin_nada = "\n".join(x for x in pagina.splitlines() if "availability" not in x)
    assert ls.producto_php(sin_nada)["disponible"] == SIN_DATO
    # El aviso vacío, que traen todas las páginas, no es «sin stock».
    assert ls.disponible_php('DHTMLALERT("");') == (SIN_DATO, None)


def test_estacion_hogar_lo_escribe_en_cada_fila(tmp_path, monkeypatch):
    base = "https://www.estacionhogar.test"
    paginas = {f"{base}/catalogo/insumos/karcher/": _texto("php_producto_eh_karcher.html"),
               f"{base}/catalogo/exterior/tromen/": _texto("php_producto_eh_sin_stock.html")}
    sitemap = "".join(f"<url><loc>{u}</loc></url>" for u in paginas)

    def get(url, params=None, headers=None, timeout=None):
        return _Resp(text=sitemap) if url.endswith("/sitemap.xml") else _Resp(text=paginas[url])
    monkeypatch.setattr(st.requests, "get", get)
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, "EstacionHogar")
    st.bajar_sitemap(salida, "Estación Hogar", base)
    salida.cerrar()
    assert {f["sku"]: f["disponible"] for f in _filas(salida)} == {"13178": SI, "10205": NO}


# ── Magento: stock_status ─────────────────────────────────────────────────────

def test_botiga_lista_lo_agotado_y_queda_marcado(tmp_path, monkeypatch):
    """FarmaShop, Pigalle y Mosca esconden lo agotado; Botiga lo lista (14 de 207, el 30/12/2026)."""
    respuesta = _json("magento_botiga_stock.json")["data"]

    def sitio(cadena, base, query, variables, intentos=3):
        assert "stock_status" in query or "storeConfig" in query or "categoryList" in query
        if "storeConfig" in query:
            return {"storeConfig": {"store_code": ls.BOTIGA_STORE, "root_category_id": 48001}}
        if "categoryList" in query:
            return {"categoryList": [{"children": [{"id": 48004, "name": "Electrobelleza"}]}
                                     if variables["id"] == "48001" else []]}
        return respuesta
    monkeypatch.setattr(st, "_magento", sitio)
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, "Botiga")
    st.bajar_magento(salida, "Botiga", "https://www.botiga.test")
    salida.cerrar()
    assert {f["sku"]: f["disponible"] for f in _filas(salida)} == {"690381": SI, "813979": NO}


def test_el_catalogo_de_magento_pide_stock_status():
    for consulta in (st._MAGENTO_CATALOGO, st._MAGENTO_CATALOGO_SOLO_PAGINA, st._MAGENTO_CATALOGO_CON_PAGINA):
        assert "stock_status" in consulta


# ── Super en Casa y Sodimac: «sin dato» ───────────────────────────────────────

def test_super_en_casa_sin_stock_online_es_sin_dato():
    art = _json("superencasa_busqueda.json")["content"][0]
    local = {"empresa": 2049, "local": 1, "id": "2049-1", "nombre": "Super Liro 1 (Montevideo)"}
    assert art["stockOnline"] is None
    assert ls.registro_superencasa(art, local).disponible == SIN_DATO
    assert ls.disponible_superencasa({**art, "stockOnline": 5}) == (SI, "stock en línea: 5")
    assert ls.disponible_superencasa({**art, "stockOnline": 0}) == (NO, "stock en línea: 0")


def test_sodimac_es_sin_dato():
    rec = ls.registro_sodimac(_json("sodimac_busqueda.json")["data"]["results"][1])
    assert rec.disponible == SIN_DATO


# ── El JSONL: toda fila tiene el dato ─────────────────────────────────────────

def test_toda_fila_dice_disponible(tmp_path):
    """La que no lo trae (GDU, o un parser que no lo mira) dice «sin dato»; «cadena» y «sucursal_id» siguen
    primero (scrapeo_liviano las lee del principio de la línea)."""
    salida = st.Salida(tmp_path, "GDU")
    salida.fila(cadena="Disco", sucursal_id="105", sku="1", precio=10)
    salida.fila(cadena="Disco", sucursal_id="105", sku="2", precio=10, disponible="otra cosa")
    salida.fila(cadena="LOi", sku="3", precio=10, disponible=SI)
    salida.cerrar()
    lineas = salida.ruta.read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["disponible"] for x in lineas] == [SIN_DATO, SIN_DATO, SI]
    assert lineas[0].startswith('{"cadena": "Disco", "sucursal_id": "105", ')
    assert "disponible_detalle" in json.loads(lineas[0])


# ── Los Excel ─────────────────────────────────────────────────────────────────

def _fila(cadena, suc, sku, disponible=None):
    f = {"cadena": cadena, "sucursal_id": suc, "sucursal": suc, "sku": sku, "barcode": None, "nombre": f"P {sku}",
         "marca": None, "categoria": None, "precio": 100, "precio_lista": None, "moneda": "UYU",
         "url": f"https://x/{sku}"}
    if disponible is not None:
        f["disponible"] = disponible
    return f


def test_el_excel_por_sucursal_tiene_la_columna_disponible_con_filtro(tmp_path):
    filas = [_fila("ElDorado", "Florida", "1", SI), _fila("ElDorado", "Florida", "2", NO),
             _fila("ElDorado", "Florida", "3", SIN_DATO), _fila("ElDorado", "Rocha", "1")]  # un JSONL de antes
    (tmp_path / "ElDorado.jsonl").write_text("".join(json.dumps(f) + "\n" for f in filas), encoding="utf-8")
    indice = sps.armar(tmp_path, tmp_path / "excel", fecha="2026-12-30")
    [archivo] = [a["archivo"] for a in indice["archivos"] if a["cadena"] == "El Dorado"]
    wb = load_workbook(tmp_path / "excel" / archivo)
    hoja = wb["Precios"]
    encabezado = [c.value for c in hoja[1]]
    assert encabezado[8:12] == ["Precio sin descuento", "Disponible", "Precio sin cambios desde", "Link"]
    assert hoja.auto_filter.ref == "A1:L5"  # el filtro llega a las columnas nuevas
    valores = {(r[0], r[1]): r[9] for r in hoja.iter_rows(min_row=2, values_only=True)}
    assert valores == {("Florida", "1"): "Sí", ("Florida", "2"): "No", ("Florida", "3"): "Sin dato",
                       ("Rocha", "1"): "Sin dato"}
    notas = [c.value for c in wb["Sucursales"]["A"] if c.value]
    assert sps.NOTA_DISPONIBLE in notas


def test_las_cadenas_sin_el_dato_lo_explican_en_su_hoja(tmp_path):
    (tmp_path / "GDU.jsonl").write_text(json.dumps(_fila("Disco", "Disco Centro", "1")) + "\n", encoding="utf-8")
    indice = sps.armar(tmp_path, tmp_path / "excel", fecha="2026-12-30")
    [archivo] = [a["archivo"] for a in indice["archivos"] if a["cadena"] == "Disco"]
    notas = [c.value for c in load_workbook(tmp_path / "excel" / archivo)["Sucursales"]["A"] if c.value]
    assert any(n.startswith("Disco: GDU no publica el stock") for n in notas)


def test_el_liviano_cuenta_en_cuantas_sucursales_esta_disponible_y_sin_stock():
    regs = [{**_fila("Ta-Ta", s, "1", d), "sucursal": s}
            for s, d in (("Montevideo", SI), ("Salto", SI), ("Rocha", NO), ("Melo", SIN_DATO))]
    [p] = sl.agrupar(regs).values()
    fila = sl.fila(p)
    columnas = [c for c, _ in sl.COLUMNAS]
    assert columnas[11:14] == ["Sucursales", "Disponible en", "Sin stock en"]
    assert (fila[11], fila[12], fila[13]) == (4, 2, 1)
    # Sin el dato en ninguna (GDU): vacías, no 0.
    [p] = sl.agrupar([_fila("Disco", "Disco Centro", "1")]).values()
    assert sl.fila(p)[12:14] == [None, None]


def test_el_liviano_lleva_las_columnas_nuevas(tmp_path):
    filas = [_fila("ElDorado", "Florida", "1", SI), _fila("ElDorado", "Rocha", "1", NO)]
    (tmp_path / "ElDorado.jsonl").write_text("".join(json.dumps(f) + "\n" for f in filas), encoding="utf-8")
    sl.armar(tmp_path, tmp_path / "liviano.xlsx", recorte=None)
    wb = load_workbook(tmp_path / "liviano.xlsx", read_only=True)
    [encabezado, fila] = list(wb["Productos"].iter_rows(values_only=True))
    assert encabezado[12:14] == ("Disponible en", "Sin stock en")
    assert fila[11:14] == (2, 1, 1)
    assert sl.NOTA_DISPONIBLE in [r[0] for r in wb["Resumen"].iter_rows(values_only=True) if r]
