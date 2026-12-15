"""Precios en dólares: que nunca se mezclen con pesos (07/12/2026).

Desde el PR #149 cada cadena pasa a dólares con la cotización de su sitio, y
si no se puede leer el precio queda en pesos. Quedaban lugares donde un
precio en pesos y otro en dólares se trataban como el mismo número:

- el aviso de un cambio de moneda ponía el símbolo nuevo al precio viejo y
  sacaba un porcentaje («U$S22099 → U$S539, -97,6 %»);
- pasar un producto a la sucursal de referencia de la lista guardaba el
  precio nuevo con la moneda vieja;
- FarmaShop, Botiga y Pigalle (Magento) salían siempre en «UYU», sin mirar
  la moneda que devuelve el sitio.

Desde el 15/12/2026 el aviso es una frase fija (sin IA), y un cambio de
moneda que con la cotización del sitio es el mismo precio no avisa.
"""
import asyncio
from types import SimpleNamespace

import pytest

from app.services import precios_ia as pia
from app.services import relacionados
from app.services import watchlist_service as ws
from app.services.scraper import live_search as ls
from app.services.scraper import por_codigo as pc
from app.services.scraper.adapters import ProductRecord


# ── El aviso ────────────────────────────────────────────────────────────────

def test_cada_precio_con_su_moneda():
    assert pia.precio_con_moneda(22099, "UYU") == "$22099.00"
    assert pia.precio_con_moneda(539, "USD") == "U$S539.00"
    assert pia.precio_con_moneda(10, None) == "$10.00"
    assert pia.cambio_de_moneda("UYU", "USD") and not pia.cambio_de_moneda(None, "UYU")


def test_el_aviso_sin_ia_no_le_pone_el_simbolo_nuevo_al_precio_viejo():
    msg = pia.aviso_sin_ia("Monitor", "Ta-Ta", 22099.0, "UYU", 539.0, "USD")
    assert msg == "Monitor (Ta-Ta) cambió de moneda: estaba a $22099.00 y ahora está a U$S539.00 (en dólares)."
    assert "U$S22099" not in msg and "%" not in msg
    # En la misma moneda, como siempre.
    assert pia.aviso_sin_ia("Coca", "Disco", 100.0, "UYU", 90.0, "UYU") == "Coca (Disco) cambió de $100.00 a $90.00."


class _Base:
    """Lo mínimo de la sesión para aplicar_chequeo: la lista, sin compartir y
    sin nadie que haya apagado sus avisos (avisos_de_listas)."""

    def __init__(self):
        self.agregados = []

    def add(self, obj):
        self.agregados.append(obj)

    async def execute(self, *a, **kw):
        lista = SimpleNamespace(id=7, user_id=3)
        return SimpleNamespace(scalar_one_or_none=lambda: lista, scalars=lambda: SimpleNamespace(all=lambda: []),
                               all=lambda: [])


def _seguido(precio, moneda):
    return SimpleNamespace(id=1, watchlist_id=7, tienda="Ta-Ta", nombre="Monitor", precio_actual=precio, moneda=moneda,
                           precio_lista=None, sucursal_id="tatauyrivera", ultimo_chequeo=None,
                           corregir_sin_aviso=False)


def _encontrado(precio, moneda):
    return ProductRecord(tienda="Ta-Ta", nombre="Monitor", precio=precio, moneda=moneda, sku="173147", url="u",
                         sucursal_id="tatauyrivera")


def _avisos(base):
    return [(o.tipo, o.mensaje) for o in base.agregados if type(o).__name__ == "Notificacion"]


@pytest.fixture
def sin_ia(monkeypatch):
    async def ask(*a, **kw):
        raise AssertionError("el aviso de un cambio de precio no usa la IA")

    monkeypatch.setattr(pia, "_ask_claude", ask)


def test_el_aviso_de_un_cambio_de_moneda_es_la_frase_fija(monkeypatch, sin_ia):
    # Con el dólar del sitio a 30, U$S 539 son $ 16.170, no $ 22.099: cambió
    # de verdad y avisa, cada precio con su moneda.
    monkeypatch.setattr(ws, "_tasa_del_sitio", lambda tienda: 30.0)
    base = _Base()
    item = _seguido(22099.0, "UYU")
    asyncio.run(ws.aplicar_chequeo(base, item, _encontrado(539.0, "USD")))
    assert _avisos(base) == [
        ("precio_cambio", "Monitor (Ta-Ta) cambió de moneda: estaba a $22099.00 y ahora está a U$S539.00 (en dólares)."),
    ]
    assert (item.precio_actual, item.moneda) == (539.0, "USD")


def test_el_aviso_en_la_misma_moneda_es_la_frase_fija(sin_ia):
    base = _Base()
    asyncio.run(ws.aplicar_chequeo(base, _seguido(100.0, "UYU"), _encontrado(90.0, "UYU")))
    assert _avisos(base) == [("precio_baja", "Monitor (Ta-Ta) cambió de $100.00 a $90.00.")]


def test_la_ida_y_vuelta_de_moneda_que_vale_lo_mismo_no_avisa(monkeypatch, sin_ia):
    # Con el dólar de Ta-Ta a 41: U$S 539 son $ 22.099. Se guarda, sin aviso.
    monkeypatch.setattr(ws, "_tasa_del_sitio", lambda tienda: 41.0)
    for antes, ahora in (((22099.0, "UYU"), (539.0, "USD")), ((539.0, "USD"), (22099.0, "UYU")),
                         ((539.0, "USD"), (22500.0, "UYU"))):   # +1,8 %: el redondeo del sitio
        base, item = _Base(), _seguido(*antes)
        asyncio.run(ws.aplicar_chequeo(base, item, _encontrado(*ahora)))
        assert _avisos(base) == []
        assert (item.precio_actual, item.moneda) == ahora
        assert [type(o).__name__ for o in base.agregados] == ["WatchlistPrecioHistorial"]


def test_un_cambio_de_moneda_que_no_vale_lo_mismo_avisa(monkeypatch, sin_ia):
    monkeypatch.setattr(ws, "_tasa_del_sitio", lambda tienda: 41.0)
    base = _Base()
    asyncio.run(ws.aplicar_chequeo(base, _seguido(22099.0, "UYU"), _encontrado(400.0, "USD")))
    assert [t for t, _ in _avisos(base)] == ["precio_cambio"]


def test_sin_cotizacion_lo_que_estaba_en_dolares_no_pasa_a_pesos(monkeypatch, sin_ia):
    # Ta-Ta sin su cotización da en pesos lo que vende en dólares: queda el
    # último precio, sin aviso (como GDU desde el 12/12/2026).
    monkeypatch.setattr(ws, "_tasa_del_sitio", lambda tienda: None)
    base, item = _Base(), _seguido(539.0, "USD")
    asyncio.run(ws.aplicar_chequeo(base, item, _encontrado(22099.0, "UYU")))
    assert base.agregados == [] and (item.precio_actual, item.moneda) == (539.0, "USD")


def test_sin_cotizacion_lo_que_estaba_en_pesos_no_pasa_a_dolares(monkeypatch, sin_ia):
    # La otra dirección (el 13/12/2026 volvieron a dólares, con otro aviso
    # falso): sin la cotización no se sabe si vale lo mismo, queda como estaba.
    monkeypatch.setattr(ws, "_tasa_del_sitio", lambda tienda: None)
    base, item = _Base(), _seguido(22099.0, "UYU")
    asyncio.run(ws.aplicar_chequeo(base, item, _encontrado(539.0, "USD")))
    assert base.agregados == [] and (item.precio_actual, item.moneda) == (22099.0, "UYU")


@pytest.mark.parametrize("a,b,tasa,igual", [
    ((539.0, "USD"), (22099.0, "UYU"), 41.0, True),
    ((3.0, "USD"), (121.2, "UYU"), 40.0, True),       # +1 %
    ((3.0, "USD"), (123.6, "UYU"), 40.0, True),       # +3 %: el tope
    ((3.0, "USD"), (130.0, "UYU"), 40.0, False),      # +8 %: otro precio
    ((3.0, "USD"), (121.2, "UYU"), None, False),      # sin cotización no se sabe
    ((None, "USD"), (121.2, "UYU"), 40.0, False),
])
def test_vale_lo_mismo(a, b, tasa, igual):
    assert ws.vale_lo_mismo(*a, *b, tasa) is igual
    assert ws.vale_lo_mismo(*b, *a, tasa) is igual


def test_la_cotizacion_de_cada_sitio(monkeypatch):
    from app.services.scraper import cotizaciones
    from app.services.scraper import gdu_rest

    monkeypatch.setattr(cotizaciones, "LECTORES", {**cotizaciones.LECTORES, "ElDorado": lambda: 40.5})
    assert ws._tasa_del_sitio("El Dorado") == 40.5
    assert ws._tasa_del_sitio("Ta-Ta") is None          # no contestó (sin internet en las pruebas)
    assert ws._tasa_del_sitio("Fama") is None           # no pasa a dólares con una cotización
    monkeypatch.setattr(gdu_rest, "tasas_gdu", lambda d: gdu_rest.TasasGdu({"101": 40.0}, {"Disco": 40.0, "*": 41.0}))
    assert ws._tasa_del_sitio("Disco") == 40.0
    assert ws._tasa_del_sitio("Geant") == 41.0          # sin la suya, la de todas
    monkeypatch.setattr(gdu_rest, "tasas_gdu", lambda d: None)
    assert ws._tasa_del_sitio("Devoto") is None


# ── La sucursal de referencia ────────────────────────────────────────────────

@pytest.mark.parametrize("antes,en_la_de_la_lista,esperado", [
    # Se encontró en pesos en otra sucursal; en la de la lista está en dólares.
    ((22099.0, "UYU"), {"precio": 539.0, "precio_lista": 599.0, "moneda": "USD"}, (539.0, "USD")),
    ((539.0, "USD"), {"precio": 22099.0, "precio_lista": None, "moneda": "UYU"}, (22099.0, "UYU")),
    # No está cargado en la de la lista: sin precio (la moneda, la que tenía).
    ((539.0, "USD"), None, (None, "USD")),
])
def test_al_pasar_a_la_sucursal_de_la_lista_la_moneda_viaja_con_el_precio(monkeypatch, antes, en_la_de_la_lista,
                                                                           esperado):
    async def precio_en(*a):
        return en_la_de_la_lista

    monkeypatch.setattr(relacionados, "_precio_en", precio_en)
    from app.services import precio_por_sucursal as pps
    monkeypatch.setattr(pps, "nombre_de_sucursal", lambda tienda, suc: f"Sucursal {suc}")
    producto = {"tienda": "Ta-Ta", "nombre": "Monitor", "sku": "173147", "sucursal_id": "otra",
                "precio": antes[0], "moneda": antes[1], "url": "u"}
    [salida] = asyncio.run(relacionados.ajustar_a_referencia([producto], {"Ta-Ta": "tatauyrivera"}))
    assert salida["sucursal_id"] == "tatauyrivera"
    assert (salida["precio"], salida["moneda"]) == esperado


# ── Magento: la moneda que dice el sitio ─────────────────────────────────────

def _con_moneda(moneda):
    final = {"value": 520.0}
    if moneda is not None:
        final["currency"] = moneda
    return {"final_price": final, "regular_price": {"value": 520.0}}


def test_moneda_magento():
    assert ls.moneda_magento(_con_moneda("USD")["final_price"]) == "USD"
    assert ls.moneda_magento(_con_moneda("UYU")["final_price"]) == "UYU"
    assert ls.moneda_magento(_con_moneda(None)["final_price"]) == "UYU"
    assert ls.moneda_magento(None) == "UYU"


class _Respuesta:
    def __init__(self, datos):
        self.datos = datos

    def json(self):
        return self.datos

    def raise_for_status(self):
        return None


def test_la_busqueda_en_vivo_de_farmashop_lleva_la_moneda_del_sitio(monkeypatch):
    items = [{"name": "Shampoo Dove 400 ml", "sku": "1", "url_key": "a", "price_range": {"minimum_price": _con_moneda("USD")}},
             {"name": "Shampoo Sedal 400 ml", "sku": "2", "url_key": "b", "price_range": {"minimum_price": _con_moneda(None)}}]
    pedidos = []

    def post(url, json, **kw):
        pedidos.append(json["query"])
        return _Respuesta({"data": {"products": {"total_count": 2, "items": items}}})

    monkeypatch.setattr(ls._requests, "post", post)
    monkeypatch.setattr(ls, "_resolver_url_magento", lambda uk, base, tienda, *a: (f"{base}/{uk}.html", tienda))
    recs = ls._buscar_magento("shampoo", ls._FARMASHOP_BASE, "FarmaShop", ls._BOTIGA_BASE, "Botiga")
    assert {r.sku: r.moneda for r in recs} == {"1": "USD", "2": "UYU"}
    assert "currency" in pedidos[0]


def test_el_chequeo_por_lotes_de_farmashop_lleva_la_moneda_del_sitio(monkeypatch):
    def post(sesion, url, **kw):
        assert "currency" in kw["json"]["query"]
        return _Respuesta({"data": {
            "p0": {"items": [{"name": "Crema", "sku": "10", "url_key": "c", "price_range": {"minimum_price": _con_moneda("USD")}}]},
            "p1": {"items": [{"name": "Jabón", "sku": "11", "url_key": "j", "price_range": {"minimum_price": _con_moneda(None)}}]},
        }})

    monkeypatch.setattr(pc, "_post", post)
    salida = pc._lote_magento("FarmaShop", [("10", None), ("11", None)], None, None)
    assert (salida[("10", None)].moneda, salida[("11", None)].moneda) == ("USD", "UYU")
