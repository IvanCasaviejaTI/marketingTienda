"""Lo que cada bajada del scrapeo de los lunes deja en resumen.json: cuánto dice
publicar el sitio, cuánto se vio (con y sin precio, también por sucursal), lo que
no salió ni reintentando y cómo terminó.

Hasta el 02/12/2026 una cadena incompleta podía pasar por completa: una categoría
de LOi que fallaba cortaba en silencio, una página de WooCommerce que fallaba
cortaba todo lo que seguía, una sucursal que no se podía medir quedaba en 0 y
salteaba el control del 99 %, y una cadena que se cortaba no dejaba nada en el
resumen. Todo sin red: sitios falsos, como en test_scrapeo_magento.py, que
entran por la puerta de siempre (bajar_<cadena>(salida, …)).
"""
import json
import sys
import urllib.parse
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scrapeo_total as st  # noqa: E402


@pytest.fixture(autouse=True)
def _sin_esperas(monkeypatch):
    monkeypatch.setattr(st.time, "sleep", lambda s: None)


def _resumen(tmp_path: Path, cadena: str, bajar) -> dict:
    """Baja con un sitio falso y devuelve lo que quedó en resumen.json para esa cadena."""
    salida = st.Salida(tmp_path, cadena)
    bajar(salida)
    salida.cerrar()
    st._actualizar_resumen(tmp_path, cadena, salida, segundos=1)
    return json.loads((tmp_path / "resumen.json").read_text(encoding="utf-8"))[cadena]


def _filas(tmp_path: Path, cadena: str) -> list[dict]:
    ruta = tmp_path / f"{cadena}.jsonl"
    return [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines()] if ruta.exists() else []


# ── Ta-Ta ────────────────────────────────────────────────────────────────

class TataFalso:
    """El GraphQL de Ta-Ta: por región, cuántos productos tiene cada categoría.

    Corta en 2.500 posiciones por consulta, como el de verdad. Una categoría en
    `no_contesta` no contesta nunca; una región en `sin_total` no contesta la
    búsqueda vacía (la de cuánto publica)."""

    def __init__(self, regiones: dict, no_contesta=(), sin_total=(), sin_precio=10):
        self.regiones = regiones
        self.no_contesta, self.sin_total, self.sin_precio = set(no_contesta), set(sin_total), sin_precio

    def url(self, cats, first=50, after="0", region_id=""):
        return {"cats": tuple(cats), "first": first, "after": int(after), "region": region_id}

    def fetch(self, pedido, timeout=8, **_):
        cats, region = pedido["cats"], pedido["region"]
        if not cats:
            if region in self.sin_total:
                return None
            total = sum(self.regiones[region].values())
            return {"data": {"search": {"products": {"pageInfo": {"totalCount": total}, "edges": []}}}}
        slug = "/".join(cats)
        if (region, slug) in self.no_contesta:
            return None
        total = self.regiones[region][slug]
        desde = pedido["after"]
        hasta = min(desde + pedido["first"], total, st._TATA_VENTANA)
        edges = []
        for i in range(desde, hasta):
            precio = None if i < self.sin_precio else 100.0 + i
            edges.append({"node": {"name": f"Producto {slug} {i}", "sku": f"{slug}-{i}", "slug": f"p-{i}",
                                   "offers": {"offers": [{"price": precio, "listPrice": precio}]}}})
        return {"data": {"search": {"products": {"pageInfo": {"totalCount": total}, "edges": edges}}}}


class SesionCaida:
    """La sesión con la que se repite una consulta que falló, para ver por qué."""

    def __init__(self):
        self.pedidos = 0

    def get(self, url, timeout=None):
        self.pedidos += 1
        raise requests.ConnectionError("HTTPSConnectionPool(host='www.tata.com.uy', port=443): Read timed out.")


def _tata(monkeypatch, sitio: TataFalso, sucursales: list[str]) -> SesionCaida:
    arbol = sorted({slug for r in sitio.regiones.values() for slug in r})
    sesion = SesionCaida()
    monkeypatch.setattr(st.tata, "categorias", lambda: [{"slug": s, "hijos": []} for s in arbol])
    monkeypatch.setattr(st.tata, "SUCURSALES", [{"seller_id": s, "nombre": s, "region_id": s} for s in sucursales])
    monkeypatch.setattr(st.tata, "_build_url", sitio.url)
    monkeypatch.setattr(st.tata, "_fetch", sitio.fetch)
    monkeypatch.setattr(st.tata, "_SESSION", sesion)
    return sesion


def test_tata_lo_que_no_salio_queda_en_su_sucursal_y_la_otra_sale_completa(tmp_path, monkeypatch):
    sitio = TataFalso(
        regiones={"Salto": {"almacen": 150, "bebidas": 50, "limpieza": 2600},
                  "Rocha": {"almacen": 150, "bebidas": 50, "limpieza": 120}},
        no_contesta={("Salto", "bebidas")},
    )
    sesion = _tata(monkeypatch, sitio, ["Salto", "Rocha"])
    r = _resumen(tmp_path, "Ta-Ta", st.bajar_tata)
    assert sesion.pedidos == 1   # lo que falló se repite una sola vez, para dejar el motivo en el log

    salto, rocha = r["sucursales"]["Salto"], r["sucursales"]["Rocha"]
    assert salto["publica"] == 2800
    assert salto["vistos"] == 150 + 2500          # bebidas no contestó; limpieza, cortada en 2.500
    assert salto["con_precio"] == 140 + 2490      # los 10 primeros de cada categoría no tienen precio
    assert salto["filas"] == salto["con_precio"]
    assert salto["fallidos"] == ["categoría bebidas",
                                 "categoría limpieza: declara 2.600 y no tiene hijas, se bajan 2.500"]
    assert rocha == {"publica": 320, "vistos": 320, "con_precio": 290, "filas": 290, "fallidos": []}
    # A nivel cadena: la que más publica, y los pedidos fallidos con su sucursal.
    assert r["cobertura"]["publica"] == 2800 and r["total_reportado"] == 2800
    assert r["cobertura"]["sucursales_esperadas"] == ["Salto", "Rocha"]
    assert r["fallidos_total"] == 2 and r["fallidos"][0] == "categoría bebidas (Salto)"
    assert r["estado"] == "terminó" and r["error"] is None


def test_tata_si_no_contesta_cuanto_publica_queda_en_null_no_en_cero(tmp_path, monkeypatch):
    sitio = TataFalso(regiones={"Salto": {"almacen": 120}, "Rocha": {"almacen": 120}}, sin_total={"Rocha"})
    _tata(monkeypatch, sitio, ["Salto", "Rocha"])
    r = _resumen(tmp_path, "Ta-Ta", st.bajar_tata)
    assert r["sucursales"]["Rocha"]["publica"] is None
    assert r["sucursales"]["Rocha"]["vistos"] == 120
    assert r["sucursales"]["Salto"]["publica"] == 120
    assert r["cobertura"]["publica"] == 120  # la cadena, con la que sí contestó


# ── El Dorado ────────────────────────────────────────────────────────────

def _producto_eldorado(pid: int, skus: int = 1, con_precio: bool = True) -> dict:
    return {"productId": str(pid), "linkText": f"p-{pid}", "productName": f"Producto {pid}",
            "categories": ["/Depto/"],
            "items": [{"itemId": f"{pid}-{k}", "nameComplete": f"Producto {pid} {k}",
                       "sellers": [{"commertialOffer": {"Price": 50.0 + pid if con_precio else 0,
                                                        "ListPrice": 50.0 + pid}}]}
                      for k in range(skus)]}


def test_eldorado_cuenta_productos_no_skus_y_anota_el_departamento_que_no_salio(tmp_path, monkeypatch):
    deptos = {"almacen": [_producto_eldorado(1, skus=2), _producto_eldorado(2), _producto_eldorado(3, con_precio=False)],
              "bebidas": [_producto_eldorado(10)]}
    pedidos = []

    def buscar(ruta, region, desde, hasta, orden="name:asc"):
        pedidos.append(ruta)
        if ruta == "":
            return {"recordsFiltered": 4, "products": []}
        depto = ruta.rsplit("/", 1)[-1]
        if depto == "bebidas":
            raise RuntimeError("ElDorado: fallo definitivo tras 3 intentos")
        productos = deptos[depto]
        return {"recordsFiltered": len(productos), "products": productos[desde:hasta + 1]}

    monkeypatch.setattr(st.eldorado, "departamentos", lambda: list(deptos))
    monkeypatch.setattr(st.eldorado, "SUCURSALES", [{"id": "ed1", "nombre": "Rocha", "region_id": "R1"}])
    monkeypatch.setattr(st.eldorado, "buscar", buscar)
    monkeypatch.setattr(st.eldorado, "subcategorias", lambda ruta, region: [])
    r = _resumen(tmp_path, "ElDorado", st.bajar_eldorado)

    rocha = r["sucursales"]["Rocha"]
    assert rocha["vistos"] == 3          # el producto con dos SKU cuenta una vez
    assert rocha["con_precio"] == 2      # el 3 no tiene precio
    assert rocha["filas"] == 3           # pero son tres filas: una por SKU
    assert rocha["publica"] == 4
    assert rocha["fallidos"] == ["departamento bebidas"]   # falló dos veces
    assert pedidos.count("category-1/bebidas") == 2
    assert r["fallidos"] == ["departamento bebidas (Rocha)"]
    assert len(_filas(tmp_path, "ElDorado")) == 3


def test_eldorado_escribe_cada_pagina_apenas_llega(tmp_path, monkeypatch):
    """Juntar el JSON de un departamento entero (hasta 5.000 productos, 8 a la vez) llegaba a 470 MB
    en la corrida del 14/12/2026, y el servidor de la plataforma tenía 512: cada página se escribe
    cuando llega. Si una página falla, lo de antes ya quedó escrito y el reintento no lo repite."""
    productos = [_producto_eldorado(i) for i in range(1, 251)]   # 3 páginas de 100
    salida = st.Salida(tmp_path, "ElDorado")
    filas, pedidas, fallo = [], [], {"una_vez": True}
    original = salida.fila
    monkeypatch.setattr(salida, "fila", lambda **f: (filas.append(f["sku"]), original(**f)))

    def buscar(ruta, region, desde, hasta, orden="name:asc"):
        if ruta == "":
            return {"recordsFiltered": 250, "products": []}
        pedidas.append((desde, len(filas)))
        if desde == 200 and fallo["una_vez"]:
            fallo["una_vez"] = False
            raise RuntimeError("se cortó la red")
        return {"recordsFiltered": 250, "products": productos[desde:hasta + 1]}

    monkeypatch.setattr(st.eldorado, "departamentos", lambda: ["almacen"])
    monkeypatch.setattr(st.eldorado, "SUCURSALES", [{"id": "ed1", "nombre": "Rocha", "region_id": "R1"}])
    monkeypatch.setattr(st.eldorado, "subcategorias", lambda ruta, region: [])
    monkeypatch.setattr(st.eldorado, "buscar", buscar)
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    st.bajar_eldorado(salida)
    salida.cerrar()
    # Al pedir la página 2 ya estaba escrita la 1, y al pedir la 3, la 2.
    assert (100, 100) in pedidas and (200, 200) in pedidas
    # La 3 falló una vez: el reintento vuelve a pedir el departamento y no repite filas.
    assert len(filas) == len(set(filas)) == 250


# ── GDU ──────────────────────────────────────────────────────────────────

class Respuesta:
    def __init__(self, datos, headers=None, status=200):
        self._datos, self.headers, self.status_code = datos, headers or {}, status
        self.text = datos if isinstance(datos, str) else ""

    def json(self):
        return self._datos

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Server Error")


def test_gdu_lote_que_falla_sucursal_desconocida_y_la_cotizacion(tmp_path, monkeypatch):
    productos = [{"id": str(i), "description": {"name": f"Producto {i}"}} for i in range(150)]
    lotes = []

    def llamar(session, metodo, url, params=None, **_):
        p = params["Page"]
        return Respuesta({"totalPageCount": 2, "totalItemCount": 150, "items": productos[(p - 1) * 100:p * 100]})

    def precios(session, ids):
        lotes.append(ids[0])
        if ids[0] == "100":  # el segundo lote no sale nunca
            raise RuntimeError("GDU REST: fallo definitivo tras 3 intentos")
        crudos = []
        for pid in ids:
            for lista in ("101", "3001", "131", "4444", "101_YA"):
                crudos.append({"priceListId": lista, "productId": pid,
                               "price": {"currentPrice": 0, "normalPrice": 120.0}})
        return crudos

    monkeypatch.setattr(st.gdu, "_get_jwt", lambda cache: "jwt")
    monkeypatch.setattr(st.gdu, "_build_session", lambda jwt: object())
    monkeypatch.setattr(st.gdu, "descargar_sucursales", lambda: [
        {"id": "101", "nombre": "Disco Centro", "cadena": "Disco"},
        {"id": "3001", "nombre": "Express Rivera", "cadena": "Devoto"},
        {"id": "3002", "nombre": "Devoto Sin Precios", "cadena": "Devoto"}])
    monkeypatch.setattr(st.gdu, "_llamar", llamar)
    monkeypatch.setattr(st.gdu, "_get_prices_batch", precios)
    monkeypatch.setattr(st.gdu, "tasas_gdu_y_fuente", lambda cache: (None, "sin cotización"))
    r = _resumen(tmp_path, "GDU", lambda s: st.bajar_gdu(s, tmp_path / "cache"))

    assert lotes == ["0", "100", "100"]                       # el que falló se reintentó una vez
    assert r["fallidos"] == ["lote de precios 2 (50 productos)"]
    assert r["cobertura"]["publica"] == 150 and r["cobertura"]["vistos"] == 150
    assert r["cobertura"]["con_precio"] == 100
    # 4444 tiene precio y no es ninguna sucursal; 131 es una lista conocida sin sucursal.
    assert r["extra"]["sucursales_desconocidas"] == {"4444": 100}
    assert r["extra"]["cotizacion"] == "sin cotización" and r["extra"]["sucursales_fuente"] == "en vivo"
    assert r["extra"]["sucursales_sin_filas"] == ["Devoto Sin Precios"]
    assert r["sucursales"]["Disco Centro"] == {"publica": None, "vistos": None, "con_precio": None,
                                               "filas": 100, "fallidos": []}
    assert r["filas"] == 200


def test_gdu_con_sucursales_pedidas_guarda_solo_esas_y_mide_igual(tmp_path, monkeypatch):
    """Con --sucursales-gdu (una corrida a mano; del 14/12 al 28/12/2026, los lunes), solo las filas de
    esas sucursales. Los pedidos son los mismos (cada lote de precios trae todas las sucursales) y lo que
    se mide para el veredicto también: con precio es «en alguna sucursal»."""
    productos = [{"id": str(i), "description": {"name": f"Producto {i}"}} for i in range(3)]
    monkeypatch.setattr(st.gdu, "_get_jwt", lambda cache: "jwt")
    monkeypatch.setattr(st.gdu, "_build_session", lambda jwt: object())
    monkeypatch.setattr(st.gdu, "descargar_sucursales", lambda: [
        {"id": "101", "nombre": "Disco Centro", "cadena": "Disco"},
        {"id": "3031", "nombre": "Géant Maldonado", "cadena": "Devoto"},
        {"id": "3009", "nombre": "Devoto Fresh Market Punta del Este", "cadena": "Devoto"}])
    monkeypatch.setattr(st.gdu, "_llamar", lambda session, metodo, url, params=None, **_: Respuesta(
        {"totalPageCount": 1, "totalItemCount": 3, "items": productos}))

    def precios(session, ids):   # el producto 2 solo está en Montevideo
        return [{"priceListId": lista, "productId": pid, "price": {"currentPrice": 0, "normalPrice": 50.0}}
                for pid in ids for lista in (("101",) if pid == "2" else ("101", "3031", "3009"))]
    monkeypatch.setattr(st.gdu, "_get_prices_batch", precios)
    monkeypatch.setattr(st.gdu, "tasas_gdu_y_fuente", lambda cache: (None, "sin cotización"))

    r = _resumen(tmp_path, "GDU", lambda s: st.bajar_gdu(s, tmp_path / "cache", sucursales={"3031", "3009"}))
    filas = _filas(tmp_path, "GDU")
    assert {f["sucursal_id"] for f in filas} == {"3031", "3009"} and r["filas"] == len(filas) == 4
    assert r["cobertura"]["vistos"] == 3 and r["cobertura"]["con_precio"] == 3
    assert sorted(r["sucursales"]) == ["Devoto Fresh Market Punta del Este", "Géant Maldonado"]
    assert r["extra"]["sucursales_desconocidas"] == {}   # la de Montevideo no es «desconocida»


def test_las_sucursales_de_gdu_del_adjunto_y_el_lunes_las_baja_todas():
    from app.services.scraper.gdu_rest import clasificar_sucursal
    from veredicto_scrapeo import REFERENCIA_GDU_DEL_LUNES, SUCURSALES_GDU_DEL_ADJUNTO

    assert len(SUCURSALES_GDU_DEL_ADJUNTO) == 18 and "3031" in SUCURSALES_GDU_DEL_ADJUNTO   # Géant Maldonado
    assert {"1501", "5201"} <= set(SUCURSALES_GDU_DEL_ADJUNTO)   # los dos Géant (grandes superficies)
    assert set(REFERENCIA_GDU_DEL_LUNES.values()) <= set(SUCURSALES_GDU_DEL_ADJUNTO)
    # Las cadenas del adjunto son las de esas sucursales para GDU: Géant Maldonado es de Devoto
    # (la corrida del 14/12/2026 decía «falta Géant» y el control de Géant daba 0 de 0).
    por_cadena = {clasificar_sucursal(i, n) for i, n in SUCURSALES_GDU_DEL_ADJUNTO.items()}
    assert clasificar_sucursal("3031", "Géant Maldonado") == "Devoto"
    assert por_cadena == set(REFERENCIA_GDU_DEL_LUNES) == {"Disco", "Devoto", "Geant"}
    assert all(clasificar_sucursal(s, "") == c for c, s in REFERENCIA_GDU_DEL_LUNES.items())
    # Desde el 29/12/2026, el lunes es el scrapeo total: por defecto, todas las sucursales de GDU.
    assert st.sucursales_gdu(None) is None and st.sucursales_gdu([]) is None
    assert st.sucursales_gdu(["todas"]) is None
    assert st.sucursales_gdu(["adjunto"]) == set(SUCURSALES_GDU_DEL_ADJUNTO)
    assert st.sucursales_gdu(["101", " 3031 "]) == {"101", "3031"}


def test_gdu_cotizacion_y_fuente(tmp_path, monkeypatch):
    """De dónde salió la cotización del sitio: recién calculada, guardada,
    vieja (el sitio no contestó) o ninguna (los dólares quedan en pesos)."""
    tasas = st.gdu.TasasGdu({"101": 39.95, "1501": 41.73}, {"Disco": 39.95, "Geant": 41.73})
    monkeypatch.setattr(st.gdu, "_tasas_memoria", {})
    monkeypatch.setattr(st.gdu, "_leer_tasas_del_sitio", lambda cache: tasas)
    assert st.gdu.tasas_gdu_y_fuente(tmp_path) == (tasas, "sitio")
    assert st.gdu.tasas_gdu_y_fuente(tmp_path) == (tasas, "cache")
    monkeypatch.setattr(st.gdu, "_tasas_memoria", {})          # otro proceso: la del archivo
    assert st.gdu.tasas_gdu_y_fuente(tmp_path) == (tasas, "cache")

    def caido(cache):
        raise requests.ConnectionError("Failed to resolve 'www.disco.com.uy'")

    monkeypatch.setattr(st.gdu, "_leer_tasas_del_sitio", caido)
    monkeypatch.setattr(st.gdu, "_tasas_memoria", {})
    vieja = json.loads((tmp_path / "gdu_tasas_cache.json").read_text(encoding="utf-8"))
    vieja["expires_at"] = 0
    (tmp_path / "gdu_tasas_cache.json").write_text(json.dumps(vieja), encoding="utf-8")
    assert st.gdu.tasas_gdu_y_fuente(tmp_path) == (tasas, "cache vencida")
    assert st.gdu.tasas_gdu_y_fuente(tmp_path) == (tasas, "cache vencida")   # no se reintenta enseguida
    (tmp_path / "gdu_tasas_cache.json").unlink()
    monkeypatch.setattr(st.gdu, "_tasas_memoria", {})
    assert st.gdu.tasas_gdu_y_fuente(tmp_path) == (None, "sin cotización")


# ── LOi ──────────────────────────────────────────────────────────────────

def test_loi_reintenta_la_categoria_que_falla_y_anota_la_que_no_sale(tmp_path, monkeypatch):
    categorias = {"A": 3, "B": 2, "C": 2}
    fallas = {"B": 1, "C": 99}
    pedidos = []

    def consulta(params, query=""):
        qs = urllib.parse.parse_qs(params)
        filtro = json.loads(qs["facetFilters"][0])
        if len(filtro) == 1:  # la cabecera
            return {"nbHits": 7, "facets": {"category": dict(categorias)}, "hits": []}
        cat = filtro[1][0].split(":", 1)[1]
        pedidos.append(cat)
        if fallas.get(cat):
            fallas[cat] -= 1
            raise requests.HTTPError("500 Server Error")
        hits = [{"product_sku": f"{cat}{i}", "product_name": f"Producto {cat}{i}",
                 "product_price_int": 10 + i if i else None} for i in range(categorias[cat])]
        return {"nbHits": len(hits), "nbPages": 1, "hits": hits}

    monkeypatch.setattr(st, "_loi_consulta", consulta)
    r = _resumen(tmp_path, "LOi", st.bajar_loi)
    assert pedidos == ["A", "B", "C", "B", "C"]       # B salió en el reintento; C no
    assert r["fallidos"] == ["categoría C"]
    assert r["cobertura"] == {"unidad": "productos", "referencia": "nbHits con product_enabled:1",
                              "publica": 7, "vistos": 5, "con_precio": 3}


# ── WooCommerce y Shopify ────────────────────────────────────────────────

def test_woocommerce_lee_el_total_y_sigue_despues_de_una_pagina_que_falla(tmp_path, monkeypatch):
    pedidos = []

    def get(url, params=None, headers=None, timeout=None):
        p = params["page"]
        pedidos.append(p)
        if p == 2:
            return Respuesta(None, status=500)
        cuantos = 100 if p == 1 else 50
        items = [{"id": p * 1000 + i, "sku": f"S{p}-{i}", "name": f"Producto {p}-{i}",
                  "prices": {"price": "12345", "regular_price": "12345", "currency_minor_unit": 2,
                             "currency_code": "UYU"}} for i in range(cuantos)]
        return Respuesta(items, headers={"X-WP-Total": "250", "X-WP-TotalPages": "3"})

    monkeypatch.setattr(st.requests, "get", get)
    r = _resumen(tmp_path, "Electrohogar", lambda s: st.bajar_woocommerce(s, "Electrohogar", "https://woo.test"))
    assert pedidos == [1, 2, 2, 3]            # la 2 se pidió dos veces y se siguió con la 3
    assert r["fallidos"] == ["página 2"]
    assert r["fin"] == "natural"
    assert r["cobertura"]["publica"] == 250 and r["total_reportado"] == 250
    assert r["cobertura"]["vistos"] == 150 and r["filas"] == 150
    assert _filas(tmp_path, "Electrohogar")[0]["precio"] == 123.45


def _shopify(paginas: dict):
    def get(url, params=None, headers=None, timeout=None):
        p = params["page"]
        datos = paginas.get(p, [])
        if datos == "falla":
            return Respuesta(None, status=503)
        return Respuesta({"products": datos})
    return get


def _productos_shopify(desde: int, hasta: int) -> list[dict]:
    return [{"id": i, "title": f"Producto {i}", "handle": f"p-{i}",
             "variants": [{"id": i * 10 + k, "sku": f"V{i}-{k}", "price": "99.0" if i % 5 else None,
                           "title": f"Talle {k}"} for k in range(2)]} for i in range(desde, hasta)]


def test_shopify_termina_natural_con_una_pagina_vacia(tmp_path, monkeypatch):
    monkeypatch.setattr(st.requests, "get", _shopify({1: _productos_shopify(0, 250), 2: _productos_shopify(250, 300)}))
    r = _resumen(tmp_path, "CoverCompany", lambda s: st.bajar_shopify(s, "CoverCompany", "https://shop.test"))
    assert r["fin"] == "natural" and r["fallidos"] == []
    assert r["cobertura"]["publica"] is None
    assert r["cobertura"]["vistos"] == 300 and r["cobertura"]["con_precio"] == 240
    assert r["filas"] == 480   # una fila por variante con precio


def test_shopify_que_se_corta_termina_en_error(tmp_path, monkeypatch):
    monkeypatch.setattr(st.requests, "get", _shopify({1: _productos_shopify(0, 250), 2: "falla", 3: "falla",
                                                      4: "falla", 5: _productos_shopify(250, 260)}))
    r = _resumen(tmp_path, "CoverCompany", lambda s: st.bajar_shopify(s, "CoverCompany", "https://shop.test"))
    assert r["fin"] == "error"
    assert r["fallidos"] == ["página 2", "página 3", "página 4"]


def test_un_429_espera_lo_que_pide_el_sitio(tmp_path, monkeypatch):
    """El 02/12/2026 CoverCompany contestó 429 con «retry-after: 60» a la primera
    página: se espera lo que pide (hasta 2 minutos), no 10 segundos."""
    esperas, pedidos = [], []
    monkeypatch.setattr(st.time, "sleep", esperas.append)

    def get(url, params=None, headers=None, timeout=None):
        pedidos.append(params["page"])
        if len(pedidos) == 1:
            return Respuesta(None, headers={"Retry-After": "60"}, status=429)
        return Respuesta({"products": _productos_shopify(0, 10) if params["page"] == 1 else []})

    monkeypatch.setattr(st.requests, "get", get)
    r = _resumen(tmp_path, "CoverCompany", lambda s: st.bajar_shopify(s, "CoverCompany", "https://shop.test"))
    assert esperas[0] == 60 and pedidos[:2] == [1, 1]
    assert r["fin"] == "natural" and r["fallidos"] == [] and r["cobertura"]["vistos"] == 10

    # Si sigue con 429: dos esperas (con tope de 2 minutos), un reintento más y se corta.
    esperas.clear()
    pedidos.clear()

    def siempre_429(url, params=None, headers=None, timeout=None):
        pedidos.append(params["page"])
        return Respuesta(None, headers={"Retry-After": "600"}, status=429)

    monkeypatch.setattr(st.requests, "get", siempre_429)
    salida = st.Salida(tmp_path, "Otra")
    try:
        with pytest.raises(RuntimeError, match="no contestó la primera página"):
            st.bajar_shopify(salida, "Otra", "https://shop.test")
    finally:
        salida.cerrar(False)
    assert esperas == [120, 120, st._PAUSA_PAGINA] and len(pedidos) == 4


# ── main ─────────────────────────────────────────────────────────────────

def test_una_cadena_que_se_corta_queda_en_el_resumen_y_el_script_sale_con_1(tmp_path, monkeypatch):
    def rota(salida):
        salida.fila(cadena="Rota", sku="1", precio=1.0)
        raise RuntimeError("el sitio cambió algo")

    def sana(salida):
        salida.fila(cadena="Sana", sku="1", precio=1.0)
        salida.medir(1, 1, 1, "productos", "prueba")

    monkeypatch.setattr(st, "cadenas_disponibles", lambda cache, limite, *_: {"Rota": rota, "Sana": sana})
    assert st.main(["--dir", str(tmp_path), "--cadenas", "Rota", "Sana", "--sin-excel"]) == 1
    resumen = json.loads((tmp_path / "resumen.json").read_text(encoding="utf-8"))
    assert resumen["Rota"]["estado"] == "error"
    assert resumen["Rota"]["error"] == "RuntimeError: el sitio cambió algo"
    assert resumen["Sana"]["estado"] == "terminó" and resumen["Sana"]["limitada"] is False
    assert not (tmp_path / "Rota.jsonl").exists()   # lo de una corrida cortada no queda como bueno
    assert st.main(["--dir", str(tmp_path), "--cadenas", "Sana", "--sin-excel", "--limite-paginas", "1"]) == 0
    assert json.loads((tmp_path / "resumen.json").read_text(encoding="utf-8"))["Sana"]["limitada"] is True
