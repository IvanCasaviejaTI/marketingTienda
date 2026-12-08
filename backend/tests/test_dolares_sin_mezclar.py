"""Precios en dólares: que nunca se mezclen con pesos (07/12/2026).

Desde el PR #149 cada cadena pasa a dólares con la cotización de su sitio, y
si no se puede leer el precio queda en pesos. Quedaban lugares donde un
precio en pesos y otro en dólares se trataban como el mismo número:

- el aviso de un cambio de moneda ponía el símbolo nuevo al precio viejo y
  sacaba un porcentaje («U$S22099 → U$S539, -97,6 %»), también en lo que se
  le pide a la IA;
- pasar un producto a la sucursal de referencia de la lista guardaba el
  precio nuevo con la moneda vieja;
- FarmaShop, Botiga y Pigalle (Magento) salían siempre en «UYU», sin mirar
  la moneda que devuelve el sitio.
"""
import asyncio
from types import SimpleNamespace

import pytest

from app.services import dona_tina_precios as dt
from app.services import relacionados
from app.services import watchlist_service as ws
from app.services.scraper import live_search as ls
from app.services.scraper import por_codigo as pc
from app.services.scraper.adapters import ProductRecord


# ── El aviso ────────────────────────────────────────────────────────────────

def test_cada_precio_con_su_moneda():
    assert dt.precio_con_moneda(22099, "UYU") == "$22099.00"
    assert dt.precio_con_moneda(539, "USD") == "U$S539.00"
    assert dt.precio_con_moneda(10, None) == "$10.00"
    assert dt.cambio_de_moneda("UYU", "USD") and not dt.cambio_de_moneda(None, "UYU")


def test_el_aviso_sin_ia_no_le_pone_el_simbolo_nuevo_al_precio_viejo():
    msg = dt.aviso_sin_ia("Monitor", "Ta-Ta", 22099.0, "UYU", 539.0, "USD")
    assert msg == "Monitor (Ta-Ta) cambió de moneda: estaba a $22099.00 y ahora está a U$S539.00 (en dólares)."
    assert "U$S22099" not in msg and "%" not in msg
    # En la misma moneda, como siempre.
    assert dt.aviso_sin_ia("Coca", "Disco", 100.0, "UYU", 90.0, "UYU") == "Coca (Disco) cambió de $100.00 a $90.00."


def _pedido_a_la_ia(monkeypatch) -> list[str]:
    pedidos = []

    async def ask(system, prompt, max_tokens):
        pedidos.append(prompt)
        return "listo", 1, 1

    monkeypatch.setattr(dt, "_ask_claude", ask)
    return pedidos


def test_a_la_ia_no_se_le_pasa_un_porcentaje_entre_monedas(monkeypatch):
    pedidos = _pedido_a_la_ia(monkeypatch)
    asyncio.run(dt.explicar_cambio_precio("Ta-Ta", "Monitor", 22099.0, 539.0, "USD", moneda_anterior="UYU"))
    prompt = pedidos[0]
    assert "Precio anterior: $22099.00 (en pesos)" in prompt
    assert "Precio nuevo: U$S539.00 (en dólares)" in prompt
    assert "%)" not in prompt and "-97" not in prompt and "U$S22099" not in prompt
    assert "Cambió de moneda" in prompt


def test_a_la_ia_en_la_misma_moneda_sigue_con_el_porcentaje(monkeypatch):
    pedidos = _pedido_a_la_ia(monkeypatch)
    asyncio.run(dt.explicar_cambio_precio("Fama", "TV", 500.0, 450.0, "USD", moneda_anterior="USD"))
    asyncio.run(dt.explicar_cambio_precio("Disco", "Coca", 100.0, 90.0, "UYU"))  # sin moneda_anterior: la misma
    assert "Precio anterior: U$S500.00\nPrecio nuevo: U$S450.00 (-10.0%)" in pedidos[0]
    assert "Precio anterior: $100.00\nPrecio nuevo: $90.00 (-10.0%)" in pedidos[1]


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


def test_el_chequeo_le_pasa_a_la_ia_la_moneda_de_antes(monkeypatch):
    vistos = {}

    async def explicar(*a, **kw):
        vistos.update(kw)
        return "cambió de moneda"

    monkeypatch.setattr(dt, "explicar_cambio_precio", explicar)
    base = _Base()
    asyncio.run(ws.aplicar_chequeo(base, _seguido(22099.0, "UYU"), _encontrado(539.0, "USD")))
    assert vistos["moneda_anterior"] == "UYU"
    aviso = [o for o in base.agregados if type(o).__name__ == "Notificacion"]
    assert [(a.tipo, a.mensaje) for a in aviso] == [("precio_cambio", "cambió de moneda")]


def test_si_la_ia_falla_el_aviso_dice_cada_precio_con_su_moneda(monkeypatch):
    async def explicar(*a, **kw):
        raise RuntimeError("sin IA")

    monkeypatch.setattr(dt, "explicar_cambio_precio", explicar)
    base = _Base()
    asyncio.run(ws.aplicar_chequeo(base, _seguido(22099.0, "UYU"), _encontrado(539.0, "USD")))
    aviso = next(o for o in base.agregados if type(o).__name__ == "Notificacion")
    assert aviso.mensaje == "Monitor (Ta-Ta) cambió de moneda: estaba a $22099.00 y ahora está a U$S539.00 (en dólares)."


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
