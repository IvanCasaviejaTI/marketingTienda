"""El precio de un producto relacionado en otra sucursal (pedido en vivo,
con caché corto y sin guardar nada en la base)."""
import pytest

from app.services import precio_por_sucursal as pps


def test_las_sucursales_salen_de_lo_que_ya_usa_la_busqueda():
    devoto = pps.sucursales_de("Devoto")
    assert len(devoto) > 20 and all(s["id"] and s["nombre"] for s in devoto)
    assert {s["id"] for s in pps.sucursales_de("Ta-Ta")} >= {"tatauymontevideo", "tatauycanelones"}
    assert len(pps.sucursales_de("ElDorado")) >= 10
    assert pps.sucursales_de("FarmaShop") == []  # un solo precio para todo el país


def test_cadena_sin_sucursales_o_sucursal_ajena():
    with pytest.raises(ValueError):
        pps.precio_en_sucursal(tienda="FarmaShop", sku="1", nombre="x", termino="x", sucursal_id="1")
    with pytest.raises(ValueError):
        pps.precio_en_sucursal(tienda="Ta-Ta", sku="1", nombre="x", termino="x", sucursal_id="no-existe")


def test_gdu_un_pedido_llena_todas_las_sucursales(monkeypatch):
    pedidos = []
    devoto = pps.sucursales_de("Devoto")

    def gdu(tienda, sku, nombre, en_dolares):
        pedidos.append(sku)
        for s in devoto:
            pps._guardar((tienda, sku, s["id"]), {"precio": 140.0, "precio_lista": None, "moneda": "UYU"}
                         if s["id"] != devoto[1]["id"] else None)

    monkeypatch.setattr(pps, "_gdu", gdu)
    monkeypatch.setattr(pps, "_cache", pps.OrderedDict())
    a = pps.precio_en_sucursal(tienda="Devoto", sku="590990", nombre="Coca", termino="590990", sucursal_id=devoto[0]["id"])
    b = pps.precio_en_sucursal(tienda="Devoto", sku="590990", nombre="Coca", termino="590990", sucursal_id=devoto[1]["id"])
    assert a["precio"] == 140.0 and b is None  # en esa no lo venden
    assert pedidos == ["590990"]  # la segunda salió del caché


def test_ta_ta_pide_esa_region_y_recuerda(monkeypatch):
    pedidos = []

    def tata(sku, termino, sucursal):
        pedidos.append(sucursal["region_id"])
        return {"precio": 165, "precio_lista": None, "moneda": "UYU"}

    monkeypatch.setattr(pps, "_tata", tata)
    monkeypatch.setattr(pps, "_cache", pps.OrderedDict())
    for _ in range(2):
        v = pps.precio_en_sucursal(tienda="Ta-Ta", sku="6087", nombre="Coca", termino="7730197001377",
                                   sucursal_id="tatauycanelones")
    assert v["precio"] == 165 and pedidos == ["U1cjdGF0YXV5Y2FuZWxvbmVz"]
