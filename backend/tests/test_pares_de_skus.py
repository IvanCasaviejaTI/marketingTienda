"""«Buscar pares de una lista de SKUs» (Ivan, 09/12/2026): una lista de SKUs
de Tienda Inglesa y, con un botón, una lista relacionada con sus pares en las
otras cadenas (app/services/pares_de_skus.py y POST /relacionados/pares).

Primero lo que decide sin base ni internet: qué se confirma solo (mismo
código, tamaño, variante y marca, y 85 % o más), qué queda «para revisar»
(los umbrales de la corrida masiva) y qué no. Después la API con una base
Postgres (TEST_DATABASE_URL; sin eso se saltean): copiar lo que ya se sabe
(la ficha y las otras relacionadas de la persona) sin buscar, buscar en vivo
lo demás con las cadenas de mentira (nada sale a internet), el SKU que no
está, los pedidos de a uno con «Retomar» y que Valentina no se llame nunca.
"""
import asyncio
import io
import os
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.services import pares_de_skus as pares
from app.services import productos_ti as ti
from app.services import relacionados as r

FOTO = "https://prod-resize.tiendainglesa.com.uy/images/large"
FEED = (
    "id;title;price;sale_price;image_link;gtin;brand\r\n"
    f'306915;"COCA-COLA Original Retornable 2 L";"UYU 142";;"{FOTO}/P306915-1.jpg?1";7730197001377;"Coca-Cola"\r\n'
    f'453094;"COCA-COLA Zero Retornable 2 L";"UYU 141";;"{FOTO}/P453094-1.jpg?1";7730197002428;"Coca-Cola"\r\n'
    f'34888;"Galletas Obleas Bridge Rellenas de Chocolate EL TRIGAL 140 g";"UYU 138";;"{FOTO}/P034888-1.jpg?1";7730116460131;"El Trigal"\r\n'
    f'34899;"Galleta EL TRIGAL Salvaje Chica 140 g";"UYU 131";;"{FOTO}/P034899-1.jpg?1";7730116460117;"El Trigal"\r\n'
    f'620576;"Galletas EL TRIGAL Bañaditas Chocolate 90 g";"UYU 99";;;7730116551000;"El Trigal"\r\n'
    # Un combo con el mismo código de barras que la yerba sola.
    f'5101;"Yerba Mate CANARIAS 1 Kg";"UYU 310";;;7730114003330;"Canarias"\r\n'
    f'5102;"Yerba Mate CANARIAS 1 Kg + Mate de regalo";"UYU 390";;;7730114003330;"Canarias"\r\n'
    f'11247;"Detergente NEVEX Hurra Limón 750 ml";"UYU 127";;;7730165009411;"Nevex"\r\n'
)

# En cuántos productos del catálogo de verdad aparece cada palabra (como en
# tests/test_relacionados.py): en un catálogo de ocho productos todas serían raras.
FREC = Counter({
    "azucar": 359, "banaditas": 1, "bridge": 30, "chica": 74, "chocolate": 1270, "coca": 56, "cola": 77,
    "envase": 4, "galleta": 324, "galletas": 299, "incluye": 47, "oblea": 39, "obleas": 11, "original": 214,
    "refresco": 147, "rellenas": 81, "retornable": 25, "salvaje": 9, "trigal": 58, "zero": 80, "yerba": 120,
    "mate": 140, "canarias": 20, "regalo": 30, "detergente": 310, "hurra": 6, "limon": 420, "nevex": 40,
})


@pytest.fixture(autouse=True)
def frecuencias_de_verdad(monkeypatch):
    monkeypatch.setattr(r, "frecuencias", lambda cat: FREC)


def _catalogo() -> ti.Catalogo:
    return ti.leer_catalogo(io.StringIO(FEED, newline=""), datetime(2026, 12, 9, tzinfo=timezone.utc))


def _pub(tienda, sku, nombre, precio, sucursal_id=None, **kw) -> dict:
    """Una publicación como la trae la búsqueda en vivo (relacionados._a_dict)."""
    base = {"tienda": tienda, "nombre": nombre, "precio": precio, "precio_lista": None, "sku": sku, "barcode": None,
            "marca": None, "moneda": "UYU", "url": f"https://{tienda.lower()}.prueba/p/{sku}",
            "sucursal_id": sucursal_id, "sucursal_nombre": None, "tienda_real": None}
    return {**base, **kw}


TATA_COCA = _pub("Ta-Ta", "6087", "Coca Cola Retornable 2 L - Incluye Envase", 165, "tatauymontevideo",
                 barcode="1000049915", marca="Coca-Cola")
TATA_ZERO = _pub("Ta-Ta", "6086", "Coca Cola Zero Azúcar Retornable 2 L - Incluye Envase", 165, "tatauymontevideo",
                 barcode="1000049916", marca="Coca-Cola")
DORADO_COCA = _pub("ElDorado", "27540", "Refresco Coca Cola Retornable 2Lt .", 165, "eldoradouy2099",
                   barcode="7771", marca="COCA COLA")
DISCO_COCA = _pub("Disco", "100", "Refresco COCA COLA Retornable 2 L", 158, "101", barcode="7730197001377")
DEVOTO_225 = _pub("Devoto", "101", "Refresco COCA COLA Retornable 2.25 L", 190, "3001", barcode="7730197001377")
TATA_SALVAJE = _pub("Ta-Ta", "7777", "Galleta Salvaje El Trigal Chica 140 g", 130, "tatauymontevideo",
                    marca="El Trigal")
GEANT_YERBA = _pub("Geant", "300", "Yerba Mate Canarias 1 Kg", 305, "1501", barcode="7730114003330")

# Lo que contesta cada cadena (término, cadena); lo demás, nada.
CADENAS = {
    ("7730197001377", "Ta-Ta"): [TATA_COCA],
    ("coca cola retornable", "Ta-Ta"): [TATA_COCA, TATA_ZERO],
    ("coca cola retornable", "ElDorado"): [DORADO_COCA],
    ("7730197001377", "GDU"): [DISCO_COCA, DEVOTO_225],
    ("7777", "Ta-Ta"): [TATA_SALVAJE],
    ("7730114003330", "GDU"): [GEANT_YERBA],
}


# Si cada búsqueda de mentira se hizo como tanda (r._busqueda_de_tanda).
_DE_TANDA: list = []


def _buscador(llamadas: list, de_tanda: list | None = None):
    async def buscar(termino, cadena):
        llamadas.append((termino, cadena))
        if de_tanda is not None:
            de_tanda.append(r._busqueda_de_tanda.get())
        return [dict(x) for x in CADENAS.get((termino, cadena), [])]
    return buscar


def _candidato(cat, sku: str, otro: dict) -> dict:
    """Un candidato como lo deja «Buscar gemelos»: con su puntaje y detalle."""
    d = r.ti_como_dict(cat.por_sku[sku])
    d["distintivas"] = r.distintivas(d["nombre"], d["marca"], FREC)
    p = r.puntaje(d, otro)
    return {**otro, "coincidencia": p["total"], "detalle": p["detalle"], "ficha": None, "imagen": None}


# ── Qué se confirma, qué se revisa y qué no ──────────────────────────────────

def test_los_umbrales_son_los_de_la_corrida_masiva():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import cruce_masivo as cm

    assert (pares.DUDOSO_DESDE, pares.DUDOSO_CON_CODIGO_DESDE, pares.NOMBRE_MINIMO) == (
        cm.DUDOSO_DESDE, cm.DUDOSO_CON_CODIGO_DESDE, cm.NOMBRE_MINIMO)
    assert pares.CONFIRMADO_DESDE == r.SUGERIDO_SIN_IA == 85


def test_confirmado_revisar_y_nada():
    cat = _catalogo()
    coca = cat.por_sku["306915"]
    # Ta-Ta la trae buscando el código de barras de Tienda, mismo tamaño, marca y variante: confirmada.
    tata = _candidato(cat, "306915", {**TATA_COCA, "por_codigo": True})
    assert pares.es_seguro(tata, coca.nombre)
    # El mismo código pero otro tamaño (2,25 L): no se confirma; queda para revisar (el código dice que puede ser).
    devoto = _candidato(cat, "306915", DEVOTO_225)
    assert devoto["detalle"]["codigo"] is True and devoto["detalle"]["tamano"] is False
    assert not pares.es_seguro(devoto, coca.nombre) and pares.es_dudoso(devoto)
    # Sin código (El Dorado manda uno de balanza), muy parecida: para revisar.
    dorado = _candidato(cat, "306915", DORADO_COCA)
    assert dorado["detalle"]["codigo"] is None and not pares.es_seguro(dorado, coca.nombre)
    assert pares.es_dudoso(dorado)
    # La Zero no es la Original: ni confirmada ni para revisar.
    zero = _candidato(cat, "306915", TATA_ZERO)
    assert not pares.es_seguro(zero, coca.nombre) and not pares.es_dudoso(zero)
    # El mismo código y todo igual, pero el nombre de la cadena no dice el tamaño: no es seguro.
    sin_tamano = _candidato(cat, "306915", {**DISCO_COCA, "nombre": "Refresco COCA COLA Retornable"})
    assert sin_tamano["detalle"]["tamano"] is None and not pares.es_seguro(sin_tamano, coca.nombre)
    # Lo que trajeron las cadenas de verdad el 09/12/2026. Otra marca de yerba que no dice cuál es (ni
    # la marca de Tienda en el nombre): no se propone.
    botica = _candidato(cat, "5101", _pub("Pigalle", "9", "BOTICA YERBA MATE CLASICA [1 kg]", 229))
    assert botica["detalle"]["marca"] is None and botica["coincidencia"] >= pares.DUDOSO_DESDE
    assert not pares.es_dudoso(botica)
    # El detergente de Disco no escribe «Hurra», la palabra que lo distingue en Tienda: para revisar
    # igual (es el mismo; a veces no lo es, como unas Salvaje para las Bridge, y se saca con el tachito).
    nevex = _candidato(cat, "11247", _pub("Disco", "7", "Detergente cristalino NEVEX limón 750 ml", 116))
    assert nevex["detalle"]["faltan"] == ["hurra"] and nevex["detalle"]["marca"] is True
    assert not pares.es_seguro(nevex, "Detergente NEVEX Hurra Limón 750 ml") and pares.es_dudoso(nevex)

    elegidos = {p["tienda"]: p for p in pares.elegir([tata, zero, dorado, devoto], coca.nombre)}
    assert {t: p["como"] for t, p in elegidos.items()} == {"Ta-Ta": "codigo", "ElDorado": "revisar",
                                                           "Devoto": "revisar"}
    assert elegidos["Ta-Ta"]["sku"] == "6087"   # la Zero, de la misma cadena, no
    assert pares.contar([p["como"] for p in elegidos.values()]) == {"confirmados": 1, "revisar": 2, "sin_par": False}
    assert pares.contar([]) == {"confirmados": 0, "revisar": 0, "sin_par": True}
    # Si el código de barras de Tienda lo comparten dos productos de Tienda, el código no confirma.
    assert {p["como"] for p in pares.elegir([tata], coca.nombre, codigo_unico=False)} == {"revisar"}
    # Lo que dice la ficha manda, aunque el puntaje no llegue.
    de_la_ficha = {**dorado, "ficha": "persona"}
    assert [p["como"] for p in pares.elegir([de_la_ficha], coca.nombre)] == ["ficha"]
    assert pares.elegir([zero], coca.nombre) == []


def test_el_codigo_repetido_en_tienda_y_los_skus():
    cat = _catalogo()
    assert pares.veces_del_codigo(cat, "7730114003330") == 2
    assert pares.veces_del_codigo(cat, "7730197001377") == 1
    assert pares.veces_del_codigo(cat, None) == 0
    assert pares.ordenar_skus(["034888", " 306915 ", "34888", "", "306915", "5101"]) == ["34888", "306915", "5101"]


# ── La API, con una base ─────────────────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    import httpx
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.audit_log import AuditLog
    from app.models.ficha_cadena import FichaCadena
    from app.models.relacion import Relacion
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.services import fichas

API = "/api/v1/relacionados"


class Datos:
    pass


async def _sembrar(s) -> "Datos":
    """Santiago (con el permiso de Valentina, que igual no se tiene que usar),
    otra persona con su piloto, alguien sin Listas de monitoreo, y la ficha."""
    d = Datos()
    sufijo = uuid.uuid4().hex[:8]
    clave = hash_password("Clave-de-prueba-1")
    ahora = datetime.now(timezone.utc)

    def persona(nombre, permisos):
        u = User(email=f"{nombre}.{sufijo}@prueba-pares.test", full_name=nombre, hashed_password=clave,
                 permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                 must_change_password=False, password_changed_at=ahora)
        s.add(u)
        return u

    d.santi = persona("santiago", ["precios.listas", "ai.precios"])
    d.otra = persona("otra", ["precios.listas"])
    d.sin_listas = persona("sinlistas", ["precios.search"])
    await s.flush()

    def lista(dueno, nombre, estado="activa"):
        w = Watchlist(user_id=dueno.id, nombre=nombre, fecha_inicio=ahora.date(), tipo="relacionada", estado=estado)
        s.add(w)
        return w

    def item(w, rel, p: dict, como=None, **kw):
        return WatchlistItem(watchlist_id=w.id, relacion_id=rel.id if rel else None, tienda=p["tienda"], sku=p["sku"],
                             nombre=p["nombre"], termino_busqueda=p.get("termino") or p["nombre"], url=p["url"],
                             precio_actual=p["precio"], moneda="UYU", sucursal_id=p.get("sucursal_id"), como=como, **kw)

    # El piloto de otra persona: el par de las Bridge en El Dorado (la ficha
    # dice que es ese) con su precio de hoy y su foto. El de Ta-Ta está en
    # otra sucursal que la de referencia: ese no se copia.
    d.piloto = lista(d.otra, "Piloto relacionados")
    d.mia = lista(d.santi, "Mis gaseosas")
    d.finalizada = lista(d.santi, "Vieja", estado="finalizada")
    await s.flush()
    rel_bridge = Relacion(watchlist_id=d.piloto.id, ti_sku="34888", ti_nombre="Bridge")
    rel_zero = Relacion(watchlist_id=d.mia.id, ti_sku="453094", ti_nombre="Zero")
    s.add_all([rel_bridge, rel_zero])
    await s.flush()
    d.dorado_bridge = _pub("ElDorado", "1234", "Galleta El Trigal Bridge Chocolate Oblea 140gr", 143, "eldoradouy2099")
    s.add_all([
        item(d.piloto, rel_bridge, d.dorado_bridge, como="ia", imagen="https://fotos.prueba/dorado-bridge.jpg",
             ultimo_chequeo=ahora),
        item(d.piloto, rel_bridge, _pub("Ta-Ta", "751", "Galletas Bridge El Trigal 140 G", 115, "tatauyotra"),
             como="codigo"),
        # Lo de Santiago con la Zero: la de Ta-Ta la confirmó Valentina (se
        # copia); la de El Dorado está para revisar y la de FarmaShop es un
        # parecido de «Mi surtido» (a mano): esas no.
        item(d.mia, rel_zero, TATA_ZERO, como="ia"),
        item(d.mia, rel_zero, _pub("ElDorado", "27541", "Coca Cola Zero Retornable 2Lt", 160, "eldoradouy2099"),
             como="revisar"),
        item(d.mia, rel_zero, _pub("FarmaShop", "F9", "Pepsi Black 2 L", 150), como="a_mano"),
    ])
    await fichas.anotar(s, [
        fichas.fila_de("34888", d.dorado_bridge, "ia"),
        fichas.fila_de("34888", _pub("Ta-Ta", "751", "Galletas Bridge El Trigal 140 G", 115), "codigo"),
        # Confirmada por una persona, pero ninguna lista tiene esa publicación: se busca en vivo, primero por su número.
        fichas.fila_de("34899", TATA_SALVAJE, "persona"),
    ])
    await s.flush()
    return d


class Cliente:
    def __init__(self, http, usuario):
        self.http = http
        self.headers = {"Authorization": f"Bearer {create_access_token(usuario.id)}"}

    async def post(self, ruta, **kw):
        return await self.http.post(API + ruta, headers=self.headers, **kw)


def correr(prueba):
    asyncio.run(_correr(prueba))


async def _correr(prueba):
    engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    conn = await engine.connect()
    trans = await conn.begin()
    Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")

    async def get_db_de_prueba():
        async with Sesion() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    app.dependency_overrides[get_db] = get_db_de_prueba
    limite_antes, catalogo_antes = limiter.enabled, ti._catalogo
    limiter.enabled = False
    ti._catalogo = _catalogo()
    ti._catalogo.cargado_en = ti._reloj()
    try:
        async with Sesion() as s:
            d = await _sembrar(s)
            await s.commit()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            d.http, d.Sesion = http, Sesion
            await prueba(d)
    finally:
        ti._catalogo = catalogo_antes
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


@pytest.fixture
def cadenas_de_mentira(monkeypatch):
    """Las cadenas, las fotos y Valentina, de mentira: si alguien la llama,
    queda anotado (y la prueba falla)."""
    llamadas, valentina = [], []
    _DE_TANDA.clear()

    async def foto(url, sku=None, nombre=None):
        return f"https://fotos.prueba/{sku}.jpg"

    async def preguntar(*a, **kw):
        valentina.append("preguntar")
        raise AssertionError("Valentina no se tiene que llamar")

    async def mirar(*a, **kw):
        valentina.append("mirar")
        raise AssertionError("Valentina no se tiene que llamar")

    monkeypatch.setattr(r, "buscar_en_una", _buscador(llamadas, _DE_TANDA))
    monkeypatch.setattr(r, "foto_de_publicacion", foto)
    monkeypatch.setattr(r, "_preguntar_a_valentina", preguntar)
    monkeypatch.setattr(r, "mirar_con_valentina", mirar)
    monkeypatch.setattr(r, "elegir_ti_con_valentina", mirar)
    return llamadas, valentina


async def _pares_de(d, lista_id: int, ti_sku: str) -> dict[str, dict]:
    async with d.Sesion() as s:
        filas = (await s.execute(
            select(WatchlistItem).join(Relacion, Relacion.id == WatchlistItem.relacion_id)
            .where(Relacion.watchlist_id == lista_id, Relacion.ti_sku == ti_sku)
        )).scalars().all()
    return {it.tienda: {"sku": it.sku, "como": it.como, "precio": it.precio_actual, "imagen": it.imagen,
                        "sucursal_id": it.sucursal_id} for it in filas}


@con_base
def test_busca_en_vivo_confirma_lo_seguro_y_deja_lo_dudoso_para_revisar(cadenas_de_mentira):
    llamadas, valentina = cadenas_de_mentira

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        res = await santi.post("/pares", json={"sku": "306915", "lista": "Pares 09/12"})
        assert res.status_code == 200, res.text
        coca = res.json()
        assert coca["estado"] == "buscado" and coca["lista_nombre"] == "Pares 09/12" and coca["watchlist_id"]
        assert (coca["confirmados"], coca["revisar"], coca["sin_par"]) == (2, 2, False)
        pares_coca = await _pares_de(d, coca["watchlist_id"], "306915")
        assert {t: p["como"] for t, p in pares_coca.items()} == {
            "Ta-Ta": "codigo", "Disco": "codigo", "ElDorado": "revisar", "Devoto": "revisar"}
        assert pares_coca["Ta-Ta"]["sku"] == "6087" and pares_coca["Ta-Ta"]["imagen"] == "https://fotos.prueba/6087.jpg"
        # Se buscó como «Buscar gemelos»: el código en las cadenas que buscan por código y el nombre en todas.
        assert ("7730197001377", "GDU") in llamadas and ("coca cola retornable", "Mosca") in llamadas

        async with d.Sesion() as s:
            lista = await s.get(Watchlist, coca["watchlist_id"])
            assert (lista.user_id, lista.tipo) == (d.santi.id, "relacionada")
            # Lo confirmado queda en la ficha como confirmado; lo dudoso, para revisar.
            filas = {f.grupo: f.como for f in (await s.execute(
                select(FichaCadena).where(FichaCadena.ti_sku == "306915"))).scalars().all()}
            assert filas == {"Ta-Ta": "codigo", "GDU": "codigo", "ElDorado": "revisar"}

        # Sin par: queda en la lista igual, para buscarlo a mano.
        res = await santi.post("/pares", json={"sku": "620576", "watchlist_id": coca["watchlist_id"]})
        assert res.json()["estado"] == "buscado" and res.json()["sin_par"] is True and res.json()["relacion_id"]
        assert await _pares_de(d, coca["watchlist_id"], "620576") == {}

        # El código de la yerba lo comparte un combo de Tienda: no confirma, queda para revisar.
        res = await santi.post("/pares", json={"sku": "5101", "watchlist_id": coca["watchlist_id"]})
        assert (res.json()["confirmados"], res.json()["revisar"]) == (0, 1)

        # Confirmado por una persona en la ficha, sin ninguna lista que lo tenga: se busca por su número.
        res = await santi.post("/pares", json={"sku": "34899", "watchlist_id": coca["watchlist_id"]})
        assert res.json()["estado"] == "buscado" and res.json()["confirmados"] == 1
        assert ("7777", "Ta-Ta") in llamadas
        assert (await _pares_de(d, coca["watchlist_id"], "34899"))["Ta-Ta"]["como"] == "ficha"
        assert valentina == []
        # Todo lo que buscó «Buscar pares» fue como tanda (con sus turnos).
        assert _DE_TANDA and all(_DE_TANDA)
    correr(prueba)


@con_base
def test_copia_lo_que_ya_se_sabe_sin_buscar(cadenas_de_mentira):
    llamadas, valentina = cadenas_de_mentira

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        # La ficha dice cuál es en El Dorado y el piloto de otra persona tiene esa publicación:
        # se copia con su precio y su foto. La de Ta-Ta está en otra sucursal: no.
        res = await santi.post("/pares", json={"sku": "034888", "lista": "Pares 09/12"})
        assert res.status_code == 200, res.text
        bridge = res.json()
        assert bridge["sku"] == "34888" and bridge["estado"] == "copiado"
        assert (bridge["confirmados"], bridge["revisar"]) == (1, 0)
        copiado = (await _pares_de(d, bridge["watchlist_id"], "34888"))["ElDorado"]
        assert copiado == {"sku": "1234", "como": "ficha", "precio": 143,
                           "imagen": "https://fotos.prueba/dorado-bridge.jpg", "sucursal_id": "eldoradouy2099"}
        # Lo que Santiago confirmó en otra de sus relacionadas (Valentina en Ta-Ta), sí; lo que
        # quedó para revisar o fue un parecido a mano, no.
        res = await santi.post("/pares", json={"sku": "453094", "watchlist_id": bridge["watchlist_id"]})
        assert res.json()["estado"] == "copiado"
        assert await _pares_de(d, bridge["watchlist_id"], "453094") == {
            "Ta-Ta": {"sku": "6086", "como": "ia", "precio": 165, "imagen": None, "sucursal_id": "tatauymontevideo"}}
        assert llamadas == [] and valentina == []   # no se buscó nada en las cadenas

        # El piloto de la otra persona no cambió.
        assert set(await _pares_de(d, d.piloto.id, "34888")) == {"ElDorado", "Ta-Ta"}
    correr(prueba)


@con_base
def test_de_a_uno_con_retomar_el_que_falla(cadenas_de_mentira, monkeypatch):
    llamadas, valentina = cadenas_de_mentira
    original = r.buscar_gemelos
    falla = {"620576"}

    async def buscar_gemelos(p, *a, **kw):
        if p.sku in falla:
            raise RuntimeError("se cayó la red")
        return await original(p, *a, **kw)

    monkeypatch.setattr(r, "buscar_gemelos", buscar_gemelos)

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        hechos = []
        for sku in ["306915", "999999", "620576"]:
            res = await santi.post("/pares", json={"sku": sku, "lista": "Pares 09/12",
                                                   **({"watchlist_id": hechos[0]["watchlist_id"]} if hechos else {})})
            if res.status_code != 200:
                break
            hechos.append(res.json())
        # El que no está en el catálogo se dice y no se guarda nada; el que falla corta acá.
        assert [h["estado"] for h in hechos] == ["buscado", "no_esta"] and res.status_code == 502
        lista_id = hechos[0]["watchlist_id"]
        assert hechos[1]["watchlist_id"] == lista_id
        # Lo de antes quedó guardado (cada pedido es su propia transacción).
        assert len(await _pares_de(d, lista_id, "306915")) == 4

        # Retomar desde el que falló (ahora la red anda); por nombre llega a la misma lista.
        falla.clear()
        res = await santi.post("/pares", json={"sku": "620576", "lista": "Pares 09/12"})
        assert res.status_code == 200 and res.json()["watchlist_id"] == lista_id and res.json()["sin_par"] is True
        # Volver a mandar uno que ya tiene pares no busca de nuevo ni duplica nada.
        antes = len(llamadas)
        res = await santi.post("/pares", json={"sku": "306915", "watchlist_id": lista_id})
        assert res.json()["estado"] == "ya_estaba" and (res.json()["confirmados"], res.json()["revisar"]) == (2, 2)
        assert len(llamadas) == antes and len(await _pares_de(d, lista_id, "306915")) == 4
        async with d.Sesion() as s:
            relaciones = (await s.execute(select(func.count()).select_from(Relacion).where(
                Relacion.watchlist_id == lista_id))).scalar()
            registros = (await s.execute(select(func.count()).select_from(AuditLog).where(
                AuditLog.user_id == d.santi.id, AuditLog.action == "precios.relacionados"))).scalar()
        assert relaciones == 2 and registros == 2
        assert valentina == []
    correr(prueba)


@con_base
def test_los_productos_de_los_skus_y_los_permisos(cadenas_de_mentira):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        res = await santi.post("/pares/productos", json={"skus": ["034888", "999999", "306915", "34888"]})
        assert res.status_code == 200, res.text
        datos = res.json()
        assert [p["sku"] for p in datos["items"]] == ["34888", "306915"] and datos["no_estan"] == ["999999"]
        assert datos["items"][1]["foto_chica"].endswith("P306915-1.jpg?1") and datos["items"][1]["precio"] == 142
        res = await santi.post("/pares/productos", json={"skus": [str(n) for n in range(pares.TOPE_SKUS + 1)]})
        assert res.status_code == 422

        # Sin Listas de monitoreo, nada.
        res = await Cliente(d.http, d.sin_listas).post("/pares", json={"sku": "306915", "lista": "X"})
        assert res.status_code == 403
        # La lista de otra persona, no; una finalizada, tampoco; sin nombre de lista, tampoco.
        res = await santi.post("/pares", json={"sku": "306915", "watchlist_id": d.piloto.id})
        assert res.status_code == 404
        res = await santi.post("/pares", json={"sku": "306915", "watchlist_id": d.finalizada.id})
        assert res.status_code == 400
        res = await santi.post("/pares", json={"sku": "306915", "lista": "  "})
        assert res.status_code == 400
        # El nombre de una lista que ya existe suma a esa.
        res = await santi.post("/pares", json={"sku": "34899", "lista": "Mis gaseosas"})
        assert res.status_code == 200 and res.json()["watchlist_id"] == d.mia.id
    correr(prueba)


@con_base
def test_un_pedido_tiene_tope(cadenas_de_mentira, monkeypatch):
    """Si las cadenas tardan más que el tope del pedido, corta (504) sin
    guardar nada; la pantalla lo vuelve a probar una vez."""
    async def lento(*a, **kw):
        await asyncio.sleep(5)

    monkeypatch.setattr(r, "buscar_gemelos", lento)
    monkeypatch.setattr(pares, "TOPE_PEDIDO_SEG", 0.3)

    async def prueba(d):
        res = await Cliente(d.http, d.santi).post("/pares", json={"sku": "306915", "lista": "Pares 09/12"})
        assert res.status_code == 504 and "tardaron" in res.json()["detail"]
        async with d.Sesion() as s:
            creada = (await s.execute(select(Watchlist.id).where(
                Watchlist.user_id == d.santi.id, Watchlist.nombre == "Pares 09/12"))).first()
        assert creada is None
    correr(prueba)


# ── La tanda no les saca los turnos a las personas ───────────────────────────

def test_la_tanda_usa_dos_turnos_y_se_corre_cuando_busca_una_persona(monkeypatch):
    """De los 4 turnos de búsqueda del servidor, una tanda de «Buscar pares»
    usa como mucho 2. Cuando busca una persona, entra enseguida en los otros,
    el próximo que se libera es de ella y la tanda no empieza nada nuevo hasta
    un rato después de que la persona termina (la gracia): así la persona
    tiene los cuatro. Mientras tanto el reloj de la tanda está parado."""
    import threading
    import time

    from app.services.scraper import live_search as ls

    turnos = ls._Turnos(ls.BUSQUEDAS_A_LA_VEZ, ls.TANDA_A_LA_VEZ, gracia=0.3)
    monkeypatch.setattr(ls, "_turnos", turnos)
    assert (ls.BUSQUEDAS_A_LA_VEZ, ls.TANDA_A_LA_VEZ) == (4, 2)
    adentro, lock = [], threading.Lock()

    def busqueda(quien, soltar):
        with lock:
            adentro.append((quien, soltar))
        soltar.wait(5)
        return []

    def lanzar(quien, tanda):
        soltar = threading.Event()
        h = threading.Thread(target=ls._con_turno, args=(busqueda, (quien, soltar), False, tanda))
        h.start()
        return h, soltar

    def esperar(condicion):
        hasta = time.monotonic() + 3
        while not condicion() and time.monotonic() < hasta:
            time.sleep(0.01)
        assert condicion()

    hilos = [lanzar(f"tanda{n}", True) for n in range(4)]
    esperar(lambda: len(adentro) == 2)
    time.sleep(0.1)
    assert len(adentro) == 2 and turnos.en_uso_tanda == 2        # las otras dos de la tanda esperan
    assert turnos.parada() == 0
    hilos += [lanzar(f"persona{n}", False) for n in range(2)]
    esperar(lambda: len(adentro) == 4)                            # las personas entran enseguida
    assert sorted(q for q, _ in adentro[2:]) == ["persona0", "persona1"]
    hilos.append(lanzar("persona2", False))
    esperar(lambda: turnos.personas_esperando == 1)               # los 4 ocupados: espera
    adentro[0][1].set()                                           # termina una de la tanda...
    esperar(lambda: len(adentro) == 5)
    assert adentro[4][0] == "persona2"                            # ...y el turno es de la persona
    adentro[1][1].set()                                           # termina la otra: queda un turno libre,
    esperar(lambda: turnos.en_uso_tanda == 0)
    time.sleep(0.1)
    assert len(adentro) == 5                                      # pero la tanda no empieza nada
    for _, soltar in adentro[2:]:                                 # terminan las personas
        soltar.set()
    esperar(lambda: turnos.personas == 0)
    assert turnos.parada() > 0.1                                  # el reloj de la tanda estuvo parado
    time.sleep(0.05)
    assert len(adentro) == 5                                      # todavía la gracia
    esperar(lambda: len(adentro) == 7)                            # y después la tanda sigue
    assert {q for q, _ in adentro[5:]} == {"tanda2", "tanda3"}
    parada = turnos.parada()
    time.sleep(0.1)
    assert turnos.parada() == parada                              # su reloj vuelve a correr
    for _, soltar in hilos:
        soltar.set()
    for h, _ in hilos:
        h.join(5)
    assert (turnos.en_uso, turnos.en_uso_tanda, turnos.personas, turnos.personas_esperando) == (0, 0, 0, 0)


def test_gemelos_de_la_tanda_de_a_dos_y_la_persona_no_espera(monkeypatch):
    """Lo mismo en «Buscar gemelos»: con como_tanda espera con su propio
    semáforo (2 a la vez) y una persona que busca en el medio no queda detrás."""
    cat = _catalogo()
    a_la_vez = {"tanda": 0, "maximo": 0}

    async def buscar(termino, cadena):
        if r._busqueda_de_tanda.get():
            a_la_vez["tanda"] += 1
            a_la_vez["maximo"] = max(a_la_vez["maximo"], a_la_vez["tanda"])
            await asyncio.sleep(0.05)
            a_la_vez["tanda"] -= 1
        else:
            await asyncio.sleep(0.01)
        return []

    monkeypatch.setattr(r, "buscar_en_una", buscar)
    cadenas = ["Ta-Ta", "ElDorado", "GDU", "FarmaShop", "Mosca", "DIMM", "Fama", "AMV"]

    async def prueba():
        loop = asyncio.get_running_loop()

        async def tanda():
            with r.como_tanda():
                return await r.buscar_gemelos(cat.por_sku["306915"], cadenas, usar_ia=False, cat=cat)

        inicio = loop.time()
        en_curso = asyncio.create_task(tanda())
        await asyncio.sleep(0.02)
        persona = loop.time()
        await r.buscar_gemelos(cat.por_sku["34888"], cadenas, usar_ia=False, cat=cat)
        persona = loop.time() - persona
        await en_curso
        return persona, loop.time() - inicio

    persona, tanda = asyncio.run(prueba())
    assert a_la_vez["maximo"] == 2
    # Si esperara a la tanda tardaría casi lo mismo que ella; con un tercio, en
    # Windows (el reloj salta de a ~15 ms) fallaba a veces por milésimas.
    assert persona < tanda / 2     # no esperó a que terminara la tanda


def test_la_tanda_con_tiempo_guarda_lo_que_contesto(monkeypatch):
    """Con tiempo (como_tanda(segundos)), la búsqueda que no empezó a tiempo
    no empieza y su cadena queda como «no contestó»; vuelve lo que sí
    contestó, en vez de cortar todo el pedido (el 504 de un producto con
    «refresco», 09/12/2026)."""
    import time

    cat = _catalogo()
    empezadas = []

    async def buscar(termino, cadena):
        empezadas.append((termino, cadena))
        await asyncio.sleep(0.3)
        return []

    monkeypatch.setattr(r, "buscar_en_una", buscar)
    cadenas = ["Ta-Ta", "ElDorado", "GDU", "FarmaShop", "Mosca", "DIMM", "Fama", "AMV"]

    async def gemelos(segundos):
        with r.como_tanda(segundos=segundos):
            return await r.buscar_gemelos(cat.por_sku["306915"], cadenas, usar_ia=False, cat=cat)

    completa = asyncio.run(gemelos(None))
    todas = len(empezadas)
    assert completa["sin_tiempo"] == [] and todas > 8
    empezadas.clear()
    t0 = time.monotonic()
    res = asyncio.run(gemelos(0.45))
    assert time.monotonic() - t0 < 2.0
    # De a dos: dos al empezar y dos a los 0,3 s; a los 0,6 s ya no hay tiempo.
    assert len(empezadas) == 4
    assert res["sin_tiempo"] and set(res["sin_tiempo"]) | set(res["sin_encontrar"]) == set(cadenas)
    assert not set(res["sin_tiempo"]) & set(res["sin_encontrar"])

    # Mientras una persona busca (un turno durante 1 s), el reloj de la tanda
    # se para: con el mismo tiempo empieza bastante más que esas 4.
    import threading

    from app.services.scraper import live_search as ls

    monkeypatch.setattr(ls, "_turnos", ls._Turnos(ls.BUSQUEDAS_A_LA_VEZ, ls.TANDA_A_LA_VEZ, gracia=0.1))
    persona = threading.Thread(target=ls._con_turno, args=(threading.Event().wait, (1.0,)))
    persona.start()
    empezadas.clear()
    res = asyncio.run(gemelos(0.45))
    persona.join(5)
    assert len(empezadas) >= 8

def test_la_foto_de_la_pagina_primero_en_la_cabeza():
    """La foto de una página se lee en un hilo y el og:image se busca primero
    en <head> (sobre una página entera de 2 MB tardaba ~80 ms); si no está,
    la de los datos del producto (JSON-LD) y, si tampoco, el og:image de más
    abajo, como antes."""
    relleno = "<div>" + "x" * 50_000 + "</div>"
    cabeza = '<html><head><meta property="og:image" content="https://f.uy/1.jpg?a=1&amp;b=2"></head>'
    assert r._foto_de_la_pagina((cabeza + relleno).encode(), None) == "https://f.uy/1.jpg?a=1&b=2"
    gdu = ('<html><head><meta property="og:image" content=""></head><body>' + relleno
           + '<script type="application/ld&#x2B;json">{"@type": "Product", "sku": "7", "image": "https://g.uy/7.jpg"}'
           "</script></body></html>")
    assert r._foto_de_la_pagina(gdu.encode(), "7") == "https://g.uy/7.jpg"
    abajo = "<HTML><HEAD></HEAD><body>" + relleno + '<meta content="https://f.uy/2.jpg" property="og:image"></body>'
    assert r._foto_de_la_pagina(abajo.encode(), None) == "https://f.uy/2.jpg"
    assert r._foto_de_la_pagina(b"<html>nada</html>", None) is None
