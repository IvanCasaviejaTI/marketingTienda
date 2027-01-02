"""La base viva en las otras búsquedas en vivo (app/services/buscar_con_la_base.py, sección 5: 02/01/2027).

Lo mismo que #341 hizo con Buscar precios, en el chat de Valentina (y los otros chats que usan su búsqueda: Don Tino,
Listas de monitoreo y Productos Tienda Inglesa), en lo que completa Valentina en el chat, en GET /precios/buscar-vivo
y en «Solo este producto»: lo conocido primero, su precio puesto al día yendo directo a cada producto, la IA solo con
lo que nunca se juzgó y lo nuevo guardado. Todo contra la base de mentira (base_viva_falsa); con BASE_VIVA=0, como
antes.
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services import base_viva as bv
from app.services import buscar_con_la_base as bcb
from app.services import precios_ia
from app.services.base_viva import ProductoBase, Veredicto
from app.services.scraper import live_search as ls
from app.services.scraper.adapters import ProductRecord
from base_viva_falsa import BaseVivaFalsa

LUNES = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
CLASE = "aceite de girasol"
TERMINO = "Aceite de girasol"
DIMM_LINK = "https://www.dimm.com.uy/aceite-girasol-optimo-900-ml"
DIMM = bv.id_de("DIMM", bv.codigo_de_link(DIMM_LINK))
MOSCA_LINK = "https://www.mosca.com.uy/aceite-girasol-natura"
MOSCA = bv.id_de("Mosca", bv.codigo_de_link(MOSCA_LINK))
DORADO_LINK = "https://www.eldorado.com.uy/aceite-girasol-uruguay-1l/p"

TATA = [
    ProductRecord(tienda="Ta-Ta", url="https://tata.test/1", nombre="Aceite Girasol Optimo 900 ml", precio=105.0,
                  sku="1", sucursal_id="tatauymontevideo", sucursal_nombre="Montevideo", disponible="si",
                  relevancia=70.0),
    ProductRecord(tienda="Ta-Ta", url="https://tata.test/2", nombre="Aceite de Soja Optimo 900 ml", precio=70.0,
                  sku="2", relevancia=95.0),
    ProductRecord(tienda="Ta-Ta", url="https://tata.test/3", nombre="Aceite Girasol Condesa 900 ml", precio=90.0,
                  sku="3", relevancia=90.0),
]


def _p(cadena, codigo, nombre, precio=100.0, **kw) -> ProductoBase:
    return ProductoBase(id=bv.id_de(cadena, codigo), cadena=cadena, codigo=codigo, nombre=nombre, precio=precio,
                        visto_en=kw.pop("visto_en", LUNES), **kw)


def _sembrar(falsa):
    """Lo confirmado: el Optimo de Ta-Ta (vuelve en vivo), el de DIMM (no vuelve: se pone al día por su link) y el de
    Mosca (no vuelve y no se puede poner al día: queda con el precio del lunes). La soja de Ta-Ta ya se juzgó: no
    sirve. El de El Dorado tiene las palabras y nunca se juzgó; su link ya no anda."""
    falsa.sembrar([
        _p("Ta-Ta", "1", "Aceite Girasol Optimo 900 ml", 100.0, marca="Optimo"),
        _p("Ta-Ta", "2", "Aceite de Soja Optimo 900 ml", 70.0),
        _p("DIMM", bv.codigo_de_link(DIMM_LINK), "Aceite Girasol Optimo 900 ml", 120.0, link=DIMM_LINK),
        _p("Mosca", bv.codigo_de_link(MOSCA_LINK), "Aceite Girasol Natura 900 ml", 95.0, link=MOSCA_LINK),
        _p("ElDorado", "7", "Aceite Girasol Uruguay 1 l", 110.0, link=DORADO_LINK),
    ])
    falsa.vs.update({v.clave: v for v in [
        Veredicto("Ta-Ta:1", CLASE, True), Veredicto(DIMM, CLASE, True), Veredicto(MOSCA, CLASE, True),
        Veredicto("Ta-Ta:2", CLASE, False)]})


def _leer_al_dia(productos, hasta):
    """La puesta al día directa, de mentira: DIMM contesta con el precio de ahora, el link de El Dorado ya no anda
    y Mosca no contesta."""
    salida = {}
    for p in productos:
        if p.cadena == "DIMM":
            salida[p.id] = ProductRecord(tienda="DIMM", url=p.link, nombre=p.nombre, precio=118.0, disponible="si")
        elif p.cadena == "ElDorado":
            salida[p.id] = bcb.MUERTO
    return salida


@pytest.fixture
def falsa():
    base = bv.usar(BaseVivaFalsa())
    yield base
    bv.usar(None)


@pytest.fixture
def cadenas(monkeypatch):
    """Ta-Ta contesta con TATA (después de `demora` segundos); FarmaShop, sin nada. Sin IA de verdad: cada
    llamada al filtro de Valentina queda en `llamadas_ia`."""
    estado = SimpleNamespace(demora=0.0, llamadas_ia=[])

    def cadena(registros):
        def buscar(*_):
            time.sleep(estado.demora)
            return registros
        return buscar

    monkeypatch.setattr(ls, "_tareas_disponibles", lambda term, cache_dir: {
        "Ta-Ta": (cadena(TATA), (term,)), "FarmaShop": (cadena([]), (term,))})
    monkeypatch.setattr(bcb, "poner_al_dia_bloqueante", _leer_al_dia)

    async def filtro(termino, items, db=None, user_id=None, *, decisiones=None):
        estado.llamadas_ia.append([it["nombre"] for it in items])
        sirve = lambda n: "soja" not in n.lower()  # noqa: E731
        for it in items if decisiones is not None else ():
            decisiones[(it["tienda"], it["nombre"])] = {"mantener": sirve(it["nombre"]), "marca": "Natura"}
        return {"indices_mantener": [i for i, it in enumerate(items) if sirve(it["nombre"])],
                "conteo_por_marca": {}, "fallo_parcial": False}

    monkeypatch.setattr(precios_ia, "filtrar_relevancia_automatica", filtro)
    ls._cache.clear()
    yield estado
    ls._cache.clear()


def correr(corutina):
    return asyncio.run(corutina)


# --------------------------------------------------------------------------- lo puro

def test_para_el_chat_lo_confirmado_primero_y_sin_lo_que_no_sirve():
    ahora = datetime(2027, 1, 2, 14, 0, tzinfo=timezone.utc)
    hace_rato = (ahora - timedelta(days=5)).isoformat()
    items = [
        {"tienda": "Ta-Ta", "nombre": "Soja", "precio": 70.0, "relevancia": 99.0, "sirve": False,
         "precio_visto": ahora.isoformat()},
        {"tienda": "Ta-Ta", "nombre": "Condesa", "precio": 90.0, "relevancia": 90.0, "sirve": None,
         "precio_visto": ahora.isoformat(), "sucursal_nombre": "Centro"},
        {"tienda": "Mosca", "nombre": "Natura", "precio": 95.0, "relevancia": 80.0, "sirve": True,
         "precio_visto": hace_rato},
        {"tienda": "DIMM", "nombre": "Optimo", "precio": 118.0, "relevancia": 60.0, "sirve": True,
         "precio_visto": (ahora - timedelta(minutes=3)).isoformat()},
        {"tienda": "Fama", "nombre": "Sin precio", "precio": None, "sirve": True},
    ]
    filas = bcb.para_el_chat(items, ahora)
    assert [f["nombre"] for f in filas] == ["Optimo", "Natura", "Condesa"]   # la soja no; lo confirmado primero
    assert filas[0]["confirmado"] and "precio_del" not in filas[0]          # de recién: de ahora
    assert filas[1]["precio_del"] == "28/12/2026"                            # el día de Montevideo
    assert "confirmado" not in filas[2] and filas[2]["sucursal"] == "Centro"
    assert set(filas[2]) == {"tienda", "nombre", "precio", "moneda", "marca", "sucursal", "relevancia"}
    assert len(bcb.para_el_chat(items * 10, ahora, tope=12)) == 12


def test_el_dia_del_precio_es_el_de_montevideo():
    ahora = datetime(2027, 1, 2, 14, 0, tzinfo=timezone.utc)
    # El 31/12 a la 1:00 UTC todavía es el 30 en Montevideo.
    assert bcb.precio_de_otro_momento({"precio_visto": "2026-12-31T01:00:00+00:00"}, ahora) == "30/12/2026"
    assert bcb.precio_de_otro_momento({"precio_visto": "2027-01-02T13:50:00+00:00"}, ahora) is None
    assert bcb.precio_de_otro_momento({"precio_visto": "no es fecha"}, ahora) is None
    assert bcb.precio_de_otro_momento({}, ahora) is None


# --------------------------------------------------------------------------- el chat (buscar_precios_para_chat)

def test_el_chat_lo_conocido_primero_al_dia_y_sin_preguntarle_a_la_ia(falsa, cadenas):
    _sembrar(falsa)
    salida = json.loads(correr(precios_ia.buscar_precios_para_chat(TERMINO)))
    filas = salida["resultados"]
    por_nombre = {(f["tienda"], f["nombre"]): f for f in filas}

    # Lo confirmado va primero: el Optimo de Ta-Ta (vino en vivo), DIMM (con el precio de ahora) y Mosca (el del lunes).
    assert [f.get("confirmado", False) for f in filas] == [True, True, True, False]
    assert por_nombre[("DIMM", "Aceite Girasol Optimo 900 ml")]["precio"] == 118.0
    assert "precio_del" not in por_nombre[("DIMM", "Aceite Girasol Optimo 900 ml")]
    assert por_nombre[("Mosca", "Aceite Girasol Natura 900 ml")]["precio_del"] == "28/12/2026"
    assert filas[-1]["nombre"] == "Aceite Girasol Condesa 900 ml" and "confirmado" not in filas[-1]
    # Lo que ya se juzgó que no sirve no le llega al modelo (aunque en vivo tenga más relevancia), ni el link muerto.
    assert ("Ta-Ta", "Aceite de Soja Optimo 900 ml") not in por_nombre
    assert ("ElDorado", "Aceite Girasol Uruguay 1 l") not in por_nombre
    assert "confirmado" in salida["nota"] and salida["contestaron_sin_productos"] == ["FarmaShop"]
    # Ninguna llamada de más a la IA (el chat nunca filtró con ella).
    assert cadenas.llamadas_ia == []

    # Lo que quedó en la base: lo nuevo, el precio de ahora, el link muerto; veredictos, ninguno nuevo.
    assert falsa.productos["Ta-Ta:3"].nombre == "Aceite Girasol Condesa 900 ml"
    assert falsa.productos["Ta-Ta:1"].precio == 105.0 and falsa.productos[DIMM].precio == 118.0
    assert falsa.productos["ElDorado:7"].link_muerto
    assert not any(nombre == "guardar_veredictos" for nombre, _ in falsa.llamadas)


def test_si_la_busqueda_en_vivo_no_termina_el_chat_igual_tiene_lo_confirmado(falsa, cadenas):
    _sembrar(falsa)
    cadenas.demora = 1.0
    salida = json.loads(correr(precios_ia.buscar_precios_para_chat(TERMINO, tope=0.2)))
    assert "no terminó a tiempo" in salida["error"]
    assert {f["tienda"] for f in salida["resultados"]} == {"Ta-Ta", "DIMM", "Mosca"}
    assert all(f["confirmado"] for f in salida["resultados"])
    assert "no una búsqueda completa" in salida["nota"]


def test_el_chat_con_base_viva_0_es_el_de_antes(falsa, cadenas, monkeypatch):
    _sembrar(falsa)
    monkeypatch.setenv("BASE_VIVA", "0")
    salida = json.loads(correr(precios_ia.buscar_precios_para_chat(TERMINO)))
    assert falsa.llamadas == []                                          # la base ni se tocó
    assert [f["nombre"] for f in salida["resultados"]] == [              # por relevancia, con la soja, como antes
        "Aceite de Soja Optimo 900 ml", "Aceite Girasol Condesa 900 ml", "Aceite Girasol Optimo 900 ml"]
    assert "nota" not in salida
    assert not any("confirmado" in f or "precio_del" in f for f in salida["resultados"])


# --------------------------------------------------------------------------- lo que completa Valentina en el chat

def _completar(monkeypatch, pendientes=("Ta-Ta",)):
    """_completar_lo_pendiente (la ruta de /precios/ia/consultar) con una conversación de mentira y sin soporte."""
    from app.api.routes import precios as rutas
    from app.services import soporte_cadenas

    async def abiertas(_db, _cadenas):
        return {}

    async def registrar_fallas(*_a, **_k):
        return None

    monkeypatch.setattr(soporte_cadenas, "abiertas", abiertas)
    monkeypatch.setattr(soporte_cadenas, "registrar_fallas", registrar_fallas)
    conv = SimpleNamespace(id=1, termino=TERMINO, pendientes=list(pendientes))
    return correr(rutas._completar_lo_pendiente(None, conv, 7))


def test_lo_que_completa_valentina_la_ia_solo_con_lo_nuevo(falsa, cadenas, monkeypatch):
    _sembrar(falsa)
    texto, items, completadas = _completar(monkeypatch)
    assert completadas == ["Ta-Ta"] and texto
    # Valentina miró solo lo que nunca juzgó: el Condesa (el Optimo sirve y la soja no, ya se sabía).
    assert cadenas.llamadas_ia == [["Aceite Girasol Condesa 900 ml"]]
    por_nombre = {it["nombre"]: it for it in items}
    assert set(por_nombre) == {"Aceite Girasol Optimo 900 ml", "Aceite Girasol Condesa 900 ml"}
    # Cada uno con su id_base (la pantalla cambia lo guardado por lo de ahora) y «base» lo ya confirmado.
    assert por_nombre["Aceite Girasol Optimo 900 ml"]["origen"] == "base"
    assert por_nombre["Aceite Girasol Optimo 900 ml"]["id_base"] == "Ta-Ta:1"
    assert por_nombre["Aceite Girasol Condesa 900 ml"]["origen"] == "nuevo"
    # Su veredicto y lo nuevo, guardados (con la marca que dijo Valentina).
    assert falsa.vs[("Ta-Ta:3", CLASE, "")].sirve is True
    assert falsa.productos["Ta-Ta:3"].marca == "Natura"

    # La segunda vez, ya nada va a la IA.
    cadenas.llamadas_ia.clear()
    ls._cache.clear()
    _texto, otra, _ = _completar(monkeypatch)
    assert cadenas.llamadas_ia == [] and {it["origen"] for it in otra} == {"base"}


def test_lo_que_completa_valentina_con_base_viva_0_es_lo_de_antes(falsa, cadenas, monkeypatch):
    _sembrar(falsa)
    monkeypatch.setenv("BASE_VIVA", "0")
    _texto, items, _ = _completar(monkeypatch)
    assert falsa.llamadas == []
    assert cadenas.llamadas_ia == [[r.nombre for r in TATA]]             # la IA revisó todo, como antes
    assert not any("id_base" in it or "origen" in it for it in items)


# --------------------------------------------------------------------------- GET /precios/buscar-vivo

def _cliente():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    from app.api.routes import precios
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    class SesionFalsa:
        def add(self, _fila):
            pass

        async def commit(self):
            pass

        async def rollback(self):
            pass

        async def execute(self, *_a, **_k):
            raise RuntimeError("sin base en esta prueba")

    async def db_falsa():
        yield SesionFalsa()

    async def usuario():
        return SimpleNamespace(id=7, is_superuser=False, is_active=True, permissions=["precios.search"], mundos=[])

    limiter.reset()
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(precios.router)
    app.dependency_overrides[get_db] = db_falsa
    app.dependency_overrides[get_current_user] = usuario
    return TestClient(app)


def test_buscar_vivo_lo_que_sirve_primero_sin_sacar_nada(falsa, cadenas):
    _sembrar(falsa)
    r = _cliente().get("/precios/buscar-vivo", params={"q": TERMINO})
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    items = cuerpo["items"]
    # Lo que sirve primero (Ta-Ta en vivo, DIMM al día, Mosca con lo guardado), lo no juzgado y lo que no sirve al
    # final: nada se saca (sin filtro, como siempre), salvo el link muerto.
    assert [it["sirve"] for it in items] == [True, True, True, None, False]
    assert [it["id_base"] for it in items][:3] == ["Ta-Ta:1", DIMM, MOSCA]
    assert items[-1]["nombre"] == "Aceite de Soja Optimo 900 ml"
    assert "ElDorado:7" not in {it["id_base"] for it in items}
    assert items[1]["precio"] == 118.0 and items[2]["precio_visto"].startswith("2026-12-28")
    assert cuerpo["total"] == 5 and cuerpo["base"]["conocidos"] == 3 and cuerpo["base"]["a_la_ia"] == 0
    assert cuerpo["base"]["guardado"] and falsa.productos["Ta-Ta:3"].precio == 90.0
    assert cadenas.llamadas_ia == []


def test_buscar_vivo_con_base_viva_0_es_la_de_antes(falsa, cadenas, monkeypatch):
    _sembrar(falsa)
    monkeypatch.setenv("BASE_VIVA", "0")
    cuerpo = _cliente().get("/precios/buscar-vivo", params={"q": TERMINO}).json()
    assert falsa.llamadas == [] and cuerpo["base"] is None
    assert [it["nombre"] for it in cuerpo["items"]] == [r.nombre for r in TATA]
    assert not any("sirve" in it or "id_base" in it for it in cuerpo["items"])


# --------------------------------------------------------------------------- «Solo este producto»

def test_solo_este_producto_suma_lo_que_encuentra(falsa, cadenas, monkeypatch):
    from app.api.routes import precios as rutas

    items = correr(rutas._buscar_en_cadenas(TERMINO, ["Ta-Ta", "FarmaShop"]))
    assert len(items) == 3
    assert {"Ta-Ta:1", "Ta-Ta:2", "Ta-Ta:3"} <= set(falsa.productos)
    assert falsa.productos["Ta-Ta:1"].disponible == "si"

    otra = bv.usar(BaseVivaFalsa())
    monkeypatch.setenv("BASE_VIVA", "0")
    ls._cache.clear()
    correr(rutas._buscar_en_cadenas(TERMINO, ["Ta-Ta"]))
    assert otra.llamadas == []
