"""«Buscar gemelos» y «Buscar pares» con la base viva, y «Es el mismo» en un par «para revisar» (02/01/2027).

Lo que faltaba de #337 (Relacionadas con la base viva): antes de ir a las cadenas, «Buscar gemelos» ofrece lo que la
base ya conoce de ese producto de Tienda (GET /relacionados/de-la-base: primero lo de una persona, con de dónde salió,
la foto, el precio, si está disponible y desde cuándo no cambia) y «Buscar pares» trae, al lado de lo que encontró,
lo que la base conoce y la relación no tiene (`de_la_base`). Nada entra solo a una lista. Y un par «para revisar»
se confirma con «Es el mismo» (POST /relacionados/items/{id}/es-el-mismo): en la lista, la ficha y la base viva.

Primero con la base de mentira (tests/base_viva_falsa.py) y sin base de datos (las rutas se llaman directo, con una
base de datos de mentira); con lo que tarda, medido. Después la API con Postgres (TEST_DATABASE_URL; sin eso se
saltea), como tests/test_relacionadas_de_la_base.py.
"""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks, HTTPException

from app.api.routes import relacionados as rutas
from app.services import base_viva as bv
from app.services import fichas
from app.services import relacionadas_de_la_base as rdb
from app.services import relacionados as rel_svc
from app.services.base_viva import Veredicto
from base_viva_falsa import BaseVivaFalsa
from test_relacionadas_de_la_base import AYER, CLASE, HOY, LUNES, SKU, TI_NOMBRE, _Lenta, _p, _Rota, _v

TI = SimpleNamespace(sku=SKU, nombre=TI_NOMBRE)
PERSONA = SimpleNamespace(id=7, is_superuser=False, permissions=["precios.listas"])


@pytest.fixture
def falsa():
    base = bv.usar(BaseVivaFalsa())
    yield base
    bv.usar(None)


def _sembrar_coca(falsa):
    """Ta-Ta: una que dio Valentina y otra que confirmó una persona; Disco, de Valentina y más nueva; El Dorado, que
    una persona dijo que no es; Géant, con el link muerto."""
    tata_ia, tata_persona = _p("Ta-Ta", "1"), _p("Ta-Ta", "6087", foto_url="https://img/6087.jpg", disponible=bv.SI)
    disco, dorado, geant = _p("Disco", "744", disponible=bv.NO), _p("ElDorado", "27540"), _p("Geant", "9",
                                                                                              link_muerto=True)
    falsa.sembrar([tata_ia, tata_persona, disco, dorado, geant])
    falsa.vs.update({v.clave: v for v in [
        _v(tata_ia, fecha=HOY), _v(tata_persona, quien=bv.PERSONA, fecha=LUNES), _v(disco, fecha=HOY),
        _v(dorado), _v(dorado, False, clase=CLASE, quien=bv.PERSONA, fecha=HOY), _v(geant),
    ]})


def _escribio(falsa) -> bool:
    return any(nombre in ("agregar_o_actualizar", "guardar_veredictos", "marcar_link_muerto")
               for nombre, _ in falsa.llamadas)


# ── Lo que la base conoce de un producto de Tienda ───────────────────────────

def test_para_un_sku_primero_lo_de_una_persona_sin_lo_que_no_es_y_sin_escribir(falsa):
    _sembrar_coca(falsa)
    ofrecidos = asyncio.run(rdb.para_un_sku(SKU, TI_NOMBRE))
    # Uno por cadena: en Ta-Ta la de la persona (aunque la de Valentina sea más nueva); El Dorado no (una persona
    # dijo que no es) ni Géant (link muerto).
    assert [x["id"] for x in ofrecidos] == ["Ta-Ta:6087", "Disco:744"]
    tata, disco = ofrecidos
    assert tata["quien"] == "persona" and tata["como"] == "a_mano" and tata["disponible"] == "si"
    assert tata["imagen"] == "https://img/6087.jpg" and tata["fecha"] == LUNES.isoformat()
    assert disco["quien"] == "ia" and disco["como"] == "ia" and disco["disponible"] == "no"
    # Con los pares que ya tiene la relación: sin esa cadena.
    assert [x["id"] for x in asyncio.run(rdb.para_un_sku(SKU, TI_NOMBRE, [{"tienda": "Disco", "sku": "1",
                                                                           "url": None}]))] == ["Ta-Ta:6087"]
    assert asyncio.run(rdb.para_un_sku("  ", TI_NOMBRE)) == []
    assert not _escribio(falsa)


def test_para_un_sku_si_la_base_no_contesta_no_hay_nada():
    bv.usar(_Lenta())
    try:
        inicio = time.perf_counter()
        assert asyncio.run(rdb.para_un_sku(SKU, TI_NOMBRE, espera=0.2)) == []
        assert time.perf_counter() - inicio < 1
        bv.usar(_Rota())
        assert asyncio.run(rdb.para_un_sku(SKU, TI_NOMBRE)) == []
    finally:
        bv.usar(None)


# ── Las rutas, llamadas directo (sin Postgres) ───────────────────────────────

class _Resultado:
    def __init__(self, valor):
        self.valor = valor

    def scalar_one_or_none(self):
        return self.valor

    def all(self):
        return self.valor

    def first(self):
        return self.valor


class _BaseDeDatos:
    """Contesta en orden lo que se le pide; después de soltarla (close), no se puede leer."""

    def __init__(self, *resultados):
        self.resultados = list(resultados)
        self.leidas = 0
        self.cerrada = False
        self.commits = 0

    async def execute(self, _stmt):
        assert not self.cerrada, "ya había soltado la conexión"
        self.leidas += 1
        return _Resultado(self.resultados.pop(0))

    async def close(self):
        self.cerrada = True

    async def commit(self):
        self.commits += 1

    async def refresh(self, _objeto):
        pass

    def add(self, _objeto):
        pass


@pytest.fixture
def rutas_sin_base(monkeypatch):
    async def catalogo():
        return None

    async def lista_propia(db, watchlist_id, user_id):
        if watchlist_id != 3:
            raise HTTPException(status_code=404, detail="Lista no encontrada")
        return SimpleNamespace(id=3, estado="activa", nombre="Gaseosas")

    async def respuesta(db, rel):
        return {"relacion": {"id": rel.id, "codigo": rel.codigo}, "items": []}

    auditado = []
    monkeypatch.setattr(rutas, "_catalogo", catalogo)
    monkeypatch.setattr(rutas, "_producto_ti", lambda cat, sku: TI)
    monkeypatch.setattr(rutas, "_lista_propia", lista_propia)
    monkeypatch.setattr(rutas, "_auditar", lambda db, request, user, detalles: auditado.append(detalles))
    monkeypatch.setattr(rutas, "_respuesta", respuesta)
    return auditado


de_la_base_para = rutas.de_la_base_para.__wrapped__   # sin el límite de pedidos (pide un Request)
es_el_mismo = rutas.es_el_mismo.__wrapped__


def test_gemelos_de_la_base_sin_lista_y_desde_una_lista(falsa, rutas_sin_base):
    _sembrar_coca(falsa)
    # Sin lista: no lee la base de datos.
    db = _BaseDeDatos()
    r = asyncio.run(de_la_base_para(request=None, ti_sku=SKU, watchlist_id=None, current_user=PERSONA, db=db))
    assert r["ti_sku"] == SKU and [x["id"] for x in r["productos"]] == ["Ta-Ta:6087", "Disco:744"]
    assert db.leidas == 0
    # Desde una lista cuya relación ya tiene la de Ta-Ta: queda Disco. Suelta la conexión antes de esperar a la base.
    db = _BaseDeDatos(5, [("Ta-Ta", "6087", "https://www.tata.com.uy/coca-6087/p")])

    class MiraLaConexion(BaseVivaFalsa):
        async def confirmados_para(self, sku_ti):
            assert db.cerrada, "esperó a la base viva con la conexión tomada"
            return await super().confirmados_para(sku_ti)

    mira = MiraLaConexion()
    mira.productos, mira.vs = falsa.productos, falsa.vs
    bv.usar(mira)
    r = asyncio.run(de_la_base_para(request=None, ti_sku=SKU, watchlist_id=3, current_user=PERSONA, db=db))
    assert [x["id"] for x in r["productos"]] == ["Disco:744"] and db.cerrada and db.leidas == 2
    # La lista sin ese producto: lo ofrece todo, con una sola lectura. La lista de otro: 404.
    db = _BaseDeDatos(None)
    r = asyncio.run(de_la_base_para(request=None, ti_sku=SKU, watchlist_id=3, current_user=PERSONA, db=db))
    assert len(r["productos"]) == 2 and db.leidas == 1
    with pytest.raises(HTTPException) as e:
        asyncio.run(de_la_base_para(request=None, ti_sku=SKU, watchlist_id=4, current_user=PERSONA, db=_BaseDeDatos()))
    assert e.value.status_code == 404


def test_pares_de_la_base_sin_lo_que_la_busqueda_ya_sumo(falsa):
    _sembrar_coca(falsa)
    db = _BaseDeDatos([("Disco", "744", "https://disco.com.uy/p/744")])
    ofrecidos = asyncio.run(rutas._de_la_base_para_la_relacion(db, 5, TI))
    assert [x["id"] for x in ofrecidos] == ["Ta-Ta:6087"] and db.cerrada
    # Sin relación (el SKU no está en el catálogo, por ejemplo): nada, sin leer.
    db = _BaseDeDatos()
    assert asyncio.run(rutas._de_la_base_para_la_relacion(db, None, TI)) == [] and db.leidas == 0
    assert not _escribio(falsa)


def _par(como="revisar", **kw):
    datos = dict(id=11, relacion_id=5, como=como, tienda="Ta-Ta", sku="6087", nombre="Coca Cola Retornable 2 L",
                 url="https://www.tata.com.uy/coca-6087/p", precio_actual=165.0, precio_lista=None, moneda="UYU",
                 barcode="7730197001377", imagen="https://img/6087.jpg", sucursal_id=None, termino_busqueda="coca",
                 coincidencia=72)
    return SimpleNamespace(**{**datos, **kw})


REL = SimpleNamespace(id=5, codigo="R-000005", ti_sku=SKU, ti_nombre=TI_NOMBRE)
ACTIVA = SimpleNamespace(id=3, estado="activa", nombre="Pares 02/01")


@pytest.fixture
def ficha(monkeypatch):
    anotadas = []

    async def anotar(db, filas):
        anotadas.extend(filas)
        return len(filas)

    monkeypatch.setattr(fichas, "anotar", anotar)
    return anotadas


def test_es_el_mismo_confirma_el_par_para_revisar(falsa, rutas_sin_base, ficha):
    item = _par()
    de_fondo = BackgroundTasks()
    db = _BaseDeDatos((item, REL, ACTIVA))
    r = asyncio.run(es_el_mismo(request=None, item_id=11, background=de_fondo, current_user=PERSONA, db=db))
    assert r["watchlist_id"] == 3 and r["relacion"]["id"] == 5 and db.commits == 1
    # En la lista, «a mano» (lo confirmó una persona); en la ficha, «persona».
    assert item.como == "a_mano"
    assert [(f["ti_sku"], f["grupo"], f["codigo"], f["como"]) for f in ficha] == [(SKU, "Ta-Ta", "6087", "persona")]
    assert rutas_sin_base == [{"es_el_mismo": 11, "relacion": "R-000005", "lista": 3}]
    # Y en la base viva, después de contestar: veredicto de persona con el SKU.
    assert len(de_fondo.tasks) == 1 and falsa.llamadas == []
    asyncio.run(de_fondo())
    v = falsa.vs[("Ta-Ta:6087", CLASE, SKU)]
    assert v.sirve and v.quien == bv.PERSONA
    assert falsa.productos["Ta-Ta:6087"].foto_url == "https://img/6087.jpg"


def test_es_el_mismo_solo_en_uno_para_revisar_de_una_lista_activa_propia(falsa, rutas_sin_base, ficha):
    def pedir(fila):
        with pytest.raises(HTTPException) as e:
            asyncio.run(es_el_mismo(request=None, item_id=11, background=BackgroundTasks(), current_user=PERSONA,
                                    db=_BaseDeDatos(fila)))
        return e.value.status_code

    assert pedir(None) == 404                                            # de otro, o no está en una relación
    assert pedir((_par(como="codigo"), REL, ACTIVA)) == 400              # ya estaba confirmado
    assert pedir((_par(), REL, SimpleNamespace(id=3, estado="finalizada", nombre="X"))) == 400
    assert ficha == [] and falsa.llamadas == []
    assert rel_svc.se_puede_confirmar(_par()) and not rel_svc.se_puede_confirmar(_par(relacion_id=None))


def test_con_base_viva_0_no_ofrece_ni_aprende(falsa, rutas_sin_base, ficha, monkeypatch):
    """BASE_VIVA=0: «Buscar gemelos» y «Buscar pares» no le preguntan nada a la base viva (ni leen la base de datos
    para eso), y «Es el mismo» confirma el par en la lista y la ficha, sin tarea de fondo para la base."""
    _sembrar_coca(falsa)
    monkeypatch.setenv("BASE_VIVA", "0")

    async def sin_catalogo():
        raise AssertionError("con la base viva apagada no hace falta el catálogo")

    monkeypatch.setattr(rutas, "_catalogo", sin_catalogo)
    db = _BaseDeDatos()
    r = asyncio.run(de_la_base_para(request=None, ti_sku=SKU, watchlist_id=3, current_user=PERSONA, db=db))
    assert r == {"ti_sku": SKU, "productos": []}
    assert asyncio.run(rutas._de_la_base_para_la_relacion(db, 5, TI)) == [] and db.leidas == 0
    item, de_fondo = _par(), BackgroundTasks()
    asyncio.run(es_el_mismo(request=None, item_id=11, background=de_fondo, current_user=PERSONA,
                            db=_BaseDeDatos((item, REL, ACTIVA))))
    assert item.como == "a_mano" and len(ficha) == 1 and de_fondo.tasks == []
    assert falsa.llamadas == []


# ── Lo que tarda (Ivan: «velocidad primero») ─────────────────────────────────

def _base_grande():
    productos = [_p(("Ta-Ta", "Disco", "ElDorado", "FarmaShop", "Geant")[(i // 2000) % 5], str(i), f"Producto {i}")
                 for i in range(55_000)]
    veredictos = [Veredicto(productos[i].id, "x", True, "", AYER, bv.IA, f"sku{i % 2000}") for i in range(10_000)]
    return productos, veredictos


def _medir(veces: int = 20) -> float:
    """Lo que tarda, en ms, lo que la base conoce de un producto (lo que pide «Buscar gemelos» al abrirse y «Buscar
    pares» por cada SKU), el peor de `veces` SKU distintos."""
    peor = 0.0
    for n in range(veces):
        inicio = time.perf_counter()
        ofrecidos = asyncio.run(rdb.para_un_sku(f"sku{n}", f"Producto de Tienda {n}"))
        peor = max(peor, (time.perf_counter() - inicio) * 1000)
        assert len(ofrecidos) == 5
    return peor


def test_lo_que_tarda_con_una_base_grande(falsa):
    productos, veredictos = _base_grande()
    falsa.sembrar(productos)
    falsa.vs.update({v.clave: v for v in veredictos})
    ms = _medir()
    print(f"\nlo que la base conoce de un producto (la falsa, 55.000 productos): {ms:.1f} ms el peor")
    # La falsa recorre todos los veredictos en cada pedido: la de verdad lleva un índice por SKU.
    assert ms < 500


def test_lo_que_tarda_con_la_base_de_verdad():
    from app.services import base_viva_drive as bvd

    bv.usar(bvd.BaseEnDrive(bvd.FijosEnMemoria(), guardar_cada_s=None, cargar_en_hilo=False))
    try:
        productos, veredictos = _base_grande()
        asyncio.run(bv.agregar_o_actualizar(productos))
        asyncio.run(bv.guardar_veredictos(veredictos))
        ms = _medir()
        print(f"\nlo que la base conoce de un producto (la de verdad, 55.000 productos): {ms:.1f} ms el peor")
        assert ms < 100
    finally:
        bv.usar(None)


# ── La API, con una base de verdad ───────────────────────────────────────────

from test_relacionados import URL, Cliente, TATA_COCA, con_base, correr   # noqa: E402

if URL:
    from sqlalchemy import select

    from app.models.ficha_cadena import FichaCadena
    from app.models.watchlist_item import WatchlistItem


@con_base
def test_api_gemelos_y_pares_de_la_base_y_es_el_mismo(falsa):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        dorado, disco = _p("ElDorado", "27540"), _p("Disco", "744", disponible=bv.SI)
        falsa.sembrar([dorado, disco])
        falsa.vs.update({v.clave: v for v in [_v(dorado), _v(disco, quien=bv.PERSONA)]})

        # «Buscar gemelos», antes de ir a las cadenas: lo de la base, primero lo de una persona. Nada se guardó.
        res = await santi.get("/relacionados/de-la-base", params={"ti_sku": SKU})
        assert res.status_code == 200, res.text
        assert [x["id"] for x in res.json()["productos"]] == ["Disco:744", "ElDorado:27540"]
        assert not _escribio(falsa)
        res = await santi.get("/relacionados/de-la-base", params={"ti_sku": "999999999"})
        assert res.status_code == 404

        # Una relación con la Coca de Ta-Ta (sin pedirle nada a la cadena).
        res = await santi.post("/relacionados", json={"ti_sku": SKU, "nueva_lista": "Pares de la base",
                                                      "productos": [{**TATA_COCA, "como": "codigo"}]})
        assert res.status_code == 201, res.text
        lista_id, rel_id = res.json()["watchlist_id"], res.json()["relacion"]["id"]
        res = await santi.get("/relacionados/de-la-base", params={"ti_sku": SKU, "watchlist_id": lista_id})
        assert [x["id"] for x in res.json()["productos"]] == ["Disco:744", "ElDorado:27540"]
        res = await Cliente(d.http, d.sin_ia).get("/relacionados/de-la-base",
                                                  params={"ti_sku": SKU, "watchlist_id": lista_id})
        assert res.status_code == 404

        # «Buscar pares» del mismo SKU a esa lista: ya estaba, y trae lo de la base que la relación no tiene.
        res = await santi.post("/relacionados/pares", json={"sku": SKU, "watchlist_id": lista_id})
        assert res.status_code == 200, res.text
        assert res.json()["estado"] == "ya_estaba" and res.json()["relacion_id"] == rel_id
        assert [x["id"] for x in res.json()["de_la_base"]] == ["Disco:744", "ElDorado:27540"]

        # «Es el mismo» en el par, puesto «para revisar»: queda «a mano», en la ficha y en la base como de persona.
        async with d.Sesion() as s:
            it = (await s.execute(select(WatchlistItem).where(WatchlistItem.relacion_id == rel_id))).scalar_one()
            it.como = "revisar"
            await s.commit()
            item_id = it.id
        falsa.vs[("Ta-Ta:6087", CLASE, SKU)] = _v(_p("Ta-Ta", "6087"), False, clase=CLASE, fecha=AYER)
        res = await Cliente(d.http, d.sin_ia).post(f"/relacionados/items/{item_id}/es-el-mismo")
        assert res.status_code == 404
        res = await santi.post(f"/relacionados/items/{item_id}/es-el-mismo")
        assert res.status_code == 200, res.text
        assert [it["como"] for it in res.json()["items"] if it["id"] == item_id] == ["a_mano"]
        async with d.Sesion() as s:
            f = (await s.execute(select(FichaCadena).where(FichaCadena.ti_sku == SKU,
                                                           FichaCadena.grupo == "Ta-Ta"))).scalar_one()
            assert f.como == "persona" and f.codigo == "6087"
        v = falsa.vs[("Ta-Ta:6087", CLASE, SKU)]
        assert v.sirve and v.quien == bv.PERSONA
        res = await santi.post(f"/relacionados/items/{item_id}/es-el-mismo")
        assert res.status_code == 400
    correr(prueba)
