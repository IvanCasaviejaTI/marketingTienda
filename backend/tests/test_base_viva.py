"""La base viva de productos de la competencia (app/services/base_viva.py, 31/12/2026).

Ivan: «Todos los productos que Valentina va encontrando, que los vaya alojando […] podés darte el lujo de tenerlo
guardado para siempre». Lo puro (clase_de, buscar por texto, fusionar, quién gana un veredicto) y la base de mentira
que usan Buscar precios y Productos relacionados en sus pruebas (base_viva_falsa.BaseVivaFalsa).
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services import base_viva as bv
from app.services.base_viva import ProductoBase, Veredicto
from base_viva_falsa import BaseVivaFalsa

LUNES = datetime(2026, 12, 28, 3, 0, tzinfo=timezone.utc)   # 28/12 a la medianoche de Montevideo
HOY = datetime(2026, 12, 31, 15, 0, tzinfo=timezone.utc)


def _p(cadena="Ta-Ta", codigo="1", nombre="Aceite Girasol Optimo 900 ml", **kw) -> ProductoBase:
    return ProductoBase(id=bv.id_de(cadena, codigo), cadena=cadena, codigo=codigo, nombre=nombre, **kw)


@pytest.fixture
def falsa():
    base = bv.usar(BaseVivaFalsa())
    yield base
    bv.usar(None)


@pytest.mark.parametrize("consulta, clase", [
    ("Aceite de Girasol!", "aceite de girasol"),
    ("  aceite   DE girasol ", "aceite de girasol"),
    ("Yerba 1kg", "yerba 1 kg"),
    ("yerba 1 Kilo", "yerba 1 kg"),
    ("Televisor 50\"", "televisor 50"),
    ("Leche la Serenísima 1 Lt", "leche serenisima 1 l"),
    ("Coca-Cola 1,5 L", "coca cola 1.5 l"),
    ("el café", "cafe"),
])
def test_clase_de(consulta, clase):
    assert bv.clase_de(consulta) == clase


def test_palabras_de_busqueda_sin_relleno_y_sin_plural():
    assert bv.palabras_de_busqueda("aceite de girasol") == ["aceite", "girasol"]
    assert bv.palabras_de_busqueda("Televisores 50") == ["televisor", "50"]
    assert bv.palabras_de_busqueda("yerba 1 kg") == ["yerba", "1", "kg"]


def test_coincide_por_comienzo_y_numeros_enteros():
    texto = bv.clase_de("Smart TV Televisores Samsung 50\" 4K").split()
    assert bv.coincide(["televisor", "50"], texto)
    assert not bv.coincide(["televisor", "5"], texto)     # 5 no es 50
    assert not bv.coincide([], texto)


def test_desde_record_con_codigo_y_sin():
    r = SimpleNamespace(tienda="Ta-Ta", nombre="Yerba Canarias 1 Kg", sku="123", url="https://tata.com.uy/p/1",
                        precio=250.0, precio_lista=None, moneda="UYU", marca="Canarias", barcode=None, raw={},
                        disponible="si", precio_desde="2026-12-20")
    p = bv.desde_record(r, visto_en=HOY)
    assert p.id == "Ta-Ta:123" and p.disponible == bv.SI and p.precio_sin_cambios_desde == date(2026, 12, 20)
    sin = bv.desde_record(SimpleNamespace(tienda="DIMM", nombre="X", sku=None, url="https://dimm.com.uy/x"))
    assert sin.codigo.startswith("u:") and sin.id == f"DIMM:{sin.codigo}"
    assert bv.desde_record(SimpleNamespace(tienda="DIMM", nombre="", sku="1", url="u")) is None


def test_fusionar_lleva_la_historia_del_precio():
    lunes = _p(precio=100.0, visto_en=LUNES, link="https://a", marca="Optimo")
    hoy_igual = _p(precio=100.0, visto_en=HOY)
    f = bv.fusionar(lunes, hoy_igual)
    assert f.precio_sin_cambios_desde == date(2026, 12, 28)   # el día de Montevideo en que se vio el de antes
    assert f.link == "https://a" and f.marca == "Optimo" and f.visto_en == HOY
    cambio = bv.fusionar(f, _p(precio=120.0, visto_en=HOY + timedelta(hours=1)))
    assert cambio.precio == 120.0 and cambio.precio_sin_cambios_desde == date(2026, 12, 31)


def test_fusionar_lo_mas_viejo_no_pisa_el_precio():
    hoy = _p(precio=120.0, visto_en=HOY, disponible=bv.SI)
    f = bv.fusionar(hoy, _p(precio=100.0, visto_en=LUNES, disponible=bv.NO, seccion_ti="Almacén"))
    assert f.precio == 120.0 and f.disponible == bv.SI and f.seccion_ti == "Almacén"


def test_fusionar_revive_un_link_muerto():
    muerto = _p(precio=100.0, visto_en=LUNES, link_muerto=True)
    assert bv.fusionar(muerto, _p(precio=100.0, visto_en=HOY)).link_muerto is False
    assert bv.fusionar(muerto, _p(precio=100.0, visto_en=LUNES - timedelta(days=7))).link_muerto is True


def test_la_persona_le_gana_a_la_ia():
    persona = Veredicto("Ta-Ta:1", "aceite de girasol", False, "es de soja", quien=bv.PERSONA)
    ia = Veredicto("Ta-Ta:1", "aceite de girasol", True, quien=bv.IA)
    assert bv.le_gana(ia, None) and bv.le_gana(persona, ia) and not bv.le_gana(ia, persona)


def test_la_falsa_hace_lo_mismo_que_la_interfaz(falsa):
    falsa.sembrar([
        _p("Ta-Ta", "1", "Aceite Girasol Optimo 900 ml", visto_en=LUNES, precio=99.0),
        _p("Disco", "2", "Aceite de Soja Condesa 900 ml", visto_en=LUNES, precio=90.0),
        _p("Geant", "3", "Aceite de Girasol Uruguay 1,5 L", visto_en=HOY, precio=150.0),
    ])
    hay = asyncio.run(bv.buscar("aceite de girasol"))
    assert [p.id for p in hay] == ["Ta-Ta:1", "Geant:3"]          # el nombre más corto primero
    assert [p.id for p in asyncio.run(bv.buscar("aceite", cadenas=["GDU"]))] == ["Disco:2", "Geant:3"]

    clase = bv.clase_de("Aceite de girasol")
    asyncio.run(bv.guardar_veredictos([Veredicto("Ta-Ta:1", clase, True), Veredicto("Disco:2", clase, False, "soja"),
                                       Veredicto("Geant:3", clase, True)]))
    assert set(asyncio.run(bv.veredictos(clase))) == {"Ta-Ta:1", "Disco:2", "Geant:3"}
    assert set(asyncio.run(bv.veredictos(clase, ["Disco:2", "Otro:9"]))) == {"Disco:2"}
    assert [p.id for p, _ in asyncio.run(bv.conocidos(clase))] == ["Geant:3", "Ta-Ta:1"]   # lo más reciente primero

    assert asyncio.run(bv.marcar_link_muerto("Geant:3")) is True
    assert asyncio.run(bv.marcar_link_muerto("Nada:0")) is False
    assert [p.id for p, _ in asyncio.run(bv.conocidos(clase))] == ["Ta-Ta:1"]
    assert "Geant:3" not in {p.id for p in asyncio.run(bv.buscar("aceite"))}

    asyncio.run(bv.guardar_veredictos([Veredicto("Ta-Ta:1", clase, True, sku_ti="12345", quien=bv.PERSONA)]))
    assert [p.id for p, _ in asyncio.run(bv.confirmados_para("12345"))] == ["Ta-Ta:1"]
    assert asyncio.run(bv.veredictos(clase, sku_ti="12345"))["Ta-Ta:1"].quien == bv.PERSONA
    assert asyncio.run(bv.estado())["productos"] == 3


# --------------------------------------------------------------------------- el interruptor (BASE_VIVA=0)

def test_el_interruptor_base_viva():
    assert bv.encendida({}) and bv.encendida({"BASE_VIVA": "1"}) and bv.encendida({"BASE_VIVA": ""})
    for apagada in ("0", "false", "No", " off "):
        assert not bv.encendida({"BASE_VIVA": apagada})


def test_con_base_viva_0_no_se_carga_ni_ocupa_memoria_y_todo_contesta_vacio(monkeypatch):
    """BASE_VIVA=0: el servidor no la precalienta (no se crea la base del Drive), las funciones contestan vacío y no
    se guarda nada. Lo que se puso con usar (las pruebas) sigue mandando."""
    from app.services import base_viva_drive as bvd

    bv.usar(None)
    bvd.olvidar()
    monkeypatch.setenv("BASE_VIVA", "0")
    try:
        bvd.precalentar()
        assert bvd._la is None                                   # ni se creó: nada en memoria ni pedidos al Drive
        assert asyncio.run(bv.agregar_o_actualizar([_p()])) == 0
        assert asyncio.run(bv.guardar_veredictos([Veredicto("Ta-Ta:1", "aceite de girasol", True)])) == 0
        assert asyncio.run(bv.buscar("aceite girasol")) == []
        assert asyncio.run(bv.obtener(["Ta-Ta:1"])) == {}
        assert asyncio.run(bv.conocidos("aceite de girasol")) == []
        assert asyncio.run(bv.veredictos("aceite de girasol")) == {}
        assert asyncio.run(bv.confirmados_para("12345")) == []
        assert asyncio.run(bv.marcar_link_muerto("Ta-Ta:1")) is False
        assert asyncio.run(bv.estado())["apagada"] is True
        assert bvd._la is None
        asyncio.run(bvd.guardar_al_apagar())                     # al apagar, tampoco
        falsa = bv.usar(BaseVivaFalsa())
        asyncio.run(bv.agregar_o_actualizar([_p()]))
        assert list(falsa.productos) == ["Ta-Ta:1"]
    finally:
        bv.usar(None)
        bvd.olvidar()
