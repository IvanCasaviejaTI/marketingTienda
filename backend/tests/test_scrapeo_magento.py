"""FarmaShop (Magento) se baja por categoría, cada una en UNA sola consulta.

El 02/12/2026, paginando el catálogo entero, salieron 3.970 productos
distintos de 18.134: entre una página y la siguiente el catálogo se
reordenaba (empates en el orden, réplicas distintas del buscador). Lo que
viene en una sola respuesta no depende del orden.
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scrapeo_total as st  # noqa: E402


def _items(desde: int, hasta: int) -> list[dict]:
    # Con su página y sus categorías en la tienda: desde el 09/12/2026 FarmaShop deja afuera lo que no
    # las tiene, que es de Botiga (tests/test_las_22_cadenas.py).
    return [{"sku": f"P{i:04d}", "name": f"Producto {i}", "url_key": f"p-{i}", "url_rewrites": [{"url": f"p-{i}.html"}],
             "categories": [{"id": 1}],
             "price_range": {"minimum_price": {"final_price": {"value": 100.0 + i},
                                               "regular_price": {"value": 100.0 + i}}}}
            for i in range(desde, hasta)]


class SitioFalso:
    """Un Magento que, como FarmaShop, devuelve cada consulta en otro orden."""

    def __init__(self, categorias: dict, hijas: dict, reordena: bool = True, falla_una_vez=(),
                 falla_siempre=(), paginas_que_fallan=()):
        self.categorias, self.hijas, self.reordena = categorias, hijas, reordena
        self.falla_una_vez = set(falla_una_vez)
        self.falla_siempre, self.paginas_que_fallan = set(falla_siempre), set(paginas_que_fallan)
        self.pedidos: list[tuple] = []

    def __call__(self, cadena, base, query, variables, intentos=3):
        if "categoryList" in query:
            return {"categoryList": [{"children": [{"id": h, "name": f"cat {h}"}
                                                   for h in self.hijas.get(variables["id"], [])]}]}
        cat, n, p = variables["cat"], variables["pageSize"], variables["currentPage"]
        self.pedidos.append((cat, n, p))
        if cat in self.falla_una_vez:
            self.falla_una_vez.discard(cat)
            return None
        if cat in self.falla_siempre or (cat, p) in self.paginas_que_fallan:
            return None
        todos = list(self.categorias[cat])
        if self.reordena:
            random.Random(len(self.pedidos)).shuffle(todos)
        return {"products": {"total_count": len(todos), "items": todos[(p - 1) * n:p * n]}}


def _bajar(tmp_path, sitio, monkeypatch) -> tuple[list[dict], st.Salida]:
    monkeypatch.setattr(st, "_magento", sitio)
    monkeypatch.setattr(st.time, "sleep", lambda s: None)
    salida = st.Salida(tmp_path, "FarmaShop")
    st.bajar_magento(salida, "FarmaShop", "https://farma.test")
    salida.cerrar()
    filas = [json.loads(linea) for linea in salida.ruta.read_text(encoding="utf-8").splitlines()]
    return filas, salida


def test_cada_categoria_en_una_sola_consulta_aunque_el_sitio_reordene(tmp_path, monkeypatch):
    # B tiene más de 1.000: va por sus hijas. A y B comparten productos (600-699).
    # B1 no contesta la primera vez: se reintenta al final.
    sitio = SitioFalso(
        categorias={"2": _items(0, 1900), "A": _items(0, 700), "B": _items(600, 1900),
                    "B1": _items(600, 1200), "B2": _items(1200, 1900)},
        hijas={"2": ["A", "B"], "B": ["B1", "B2"]},
        falla_una_vez={"B1"},
    )
    filas, salida = _bajar(tmp_path, sitio, monkeypatch)
    skus = [f["sku"] for f in filas]
    assert len(skus) == len(set(skus)) == 1900  # todos, y cada uno una vez
    assert salida.total_reportado == 1900
    # nunca hizo falta una segunda página: nada dependió del orden
    assert all(p == 1 for _, _, p in sitio.pedidos)
    assert filas[0]["url"].startswith("https://farma.test/p-") and filas[0]["moneda"] == "UYU"
    # Lo que va a resumen.json: B1 falló una vez y salió en el reintento, así que no queda fallido.
    assert salida.cobertura == {"unidad": "productos",
                                "referencia": "total_count de la raíz (category_id 2), sin lo que es de la otra "
                                              "tienda (sin página o sin categorías en esta)",
                                "publica": 1900, "vistos": 1900, "con_precio": 1900}
    assert salida.fallidos == [] and salida.fallidos_total == 0


def test_pigalle_sin_html_en_el_link(tmp_path, monkeypatch):
    """Pigalle publica sus productos sin «.html»: con él, el link da 404."""
    sitio = SitioFalso(categorias={"2": _items(0, 3)}, hijas={})
    monkeypatch.setattr(st, "_magento", sitio)
    salida = st.Salida(tmp_path, "Pigalle")
    st.bajar_magento(salida, "Pigalle", "https://www.pigalle.test")
    salida.cerrar()
    filas = [json.loads(linea) for linea in salida.ruta.read_text(encoding="utf-8").splitlines()]
    assert sorted(f["url"] for f in filas) == [f"https://www.pigalle.test/p-{i}" for i in range(3)]


def test_lo_que_no_sale_ni_reintentando_queda_en_los_fallidos(tmp_path, monkeypatch):
    # C no contesta nunca. B pasa de 1.000 sin hijas: va por páginas, y su página 2
    # no contesta en ninguna vuelta. El barrido de la raíz encuentra igual sus
    # productos, pero lo que no salió se dice (antes solo iba al log).
    sitio = SitioFalso(
        categorias={"2": _items(0, 1700), "A": _items(0, 500), "B": _items(500, 1600), "C": _items(1600, 1700)},
        hijas={"2": ["A", "B", "C"]}, reordena=False,
        falla_siempre={"C"}, paginas_que_fallan={("B", 2)},
    )
    filas, salida = _bajar(tmp_path, sitio, monkeypatch)
    assert salida.fallidos == ["página 2 de la categoría B (por páginas)", "categoría cat C (C)"]
    assert salida.fallidos_total == 2
    assert salida.cobertura["publica"] == 1700 and salida.cobertura["vistos"] == len(filas) == 1700


def test_lo_que_cuelga_solo_de_la_raiz_sale_barriendo_la_raiz(tmp_path, monkeypatch):
    # 50 productos están en la raíz y en ninguna categoría.
    sitio = SitioFalso(categorias={"2": _items(0, 1050), "A": _items(0, 1000)},
                       hijas={"2": ["A"]}, reordena=False)
    filas, _ = _bajar(tmp_path, sitio, monkeypatch)
    assert len({f["sku"] for f in filas}) == 1050
    barrido = [p for cat, n, p in sitio.pedidos if cat == "2" and n == st._MAGENTO_PAGINA]
    assert barrido == [1, 2, 1, 2]  # la segunda vuelta no trajo nada nuevo y paró


def test_paginar_el_catalogo_entero_pierde_productos():
    """Por qué no se pagina: con el orden cambiando entre páginas se pierden."""
    sitio = SitioFalso(categorias={"2": _items(0, 1900)}, hijas={})
    vistos = set()
    for p in (1, 2):
        vistos |= {it["sku"] for it in sitio("F", "b", "q", {"cat": "2", "pageSize": 1000,
                                                              "currentPage": p})["products"]["items"]}
    assert len(vistos) < 1900


def test_la_moneda_es_la_que_dice_magento(tmp_path, monkeypatch):
    """Antes era «UYU» fijo para FarmaShop, Botiga y Pigalle. Ahora la que
    devuelve el GraphQL (`final_price { currency }`); sin el dato, pesos."""
    en_dolares = _items(0, 1)[0]
    en_dolares["price_range"]["minimum_price"]["final_price"]["currency"] = "USD"
    en_pesos = _items(1, 2)[0]
    en_pesos["price_range"]["minimum_price"]["final_price"]["currency"] = "UYU"
    sin_dato = _items(2, 3)[0]
    sitio = SitioFalso(categorias={"2": [en_dolares, en_pesos, sin_dato]}, hijas={}, reordena=False)
    filas, _ = _bajar(tmp_path, sitio, monkeypatch)
    assert {f["sku"]: f["moneda"] for f in filas} == {"P0000": "USD", "P0001": "UYU", "P0002": "UYU"}
    assert "currency" in st._MAGENTO_CATALOGO
