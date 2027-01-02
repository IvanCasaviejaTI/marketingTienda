"""Productos relacionados alimentados por la base viva (app/services/relacionadas_de_la_base.py, 31/12/2026).

Ivan: «ya de paso tenés de dónde alimentar las listas relacionadas, porque quiero una plataforma viva e
interconectada». Primero, con la base de mentira (tests/base_viva_falsa.py) y sin base de datos: qué se propone en
cada relación (lo que la base dio por el mismo producto que el SKU de Tienda, sin lo que ya tiene ni lo que una
persona dijo que no), lo que se aprende de lo que hace la persona (confirmar, sacar, «No es») y que nada de eso
rompa ni demore Relacionadas si la base no contesta. Con lo que tarda, medido.

Después la API con una base Postgres (TEST_DATABASE_URL; sin eso se saltean), con lo mismo que usa
tests/test_relacionados.py: guardar un par lo deja en la base viva, las sugerencias de una página, «No es» y sacar
un par de Valentina.
"""
from __future__ import annotations

import asyncio
import time
from datetime import date, datetime, timedelta, timezone

import pytest

from app.services import base_viva as bv
from app.services import relacionadas_de_la_base as rdb
from app.services.base_viva import ProductoBase, Veredicto
from base_viva_falsa import BaseVivaFalsa

SKU = "306915"
TI_NOMBRE = "COCA-COLA Original Retornable 2 L"
CLASE = bv.clase_de(TI_NOMBRE)
LUNES = datetime(2026, 12, 28, 3, 0, tzinfo=timezone.utc)
AYER = datetime(2026, 12, 30, 15, 0, tzinfo=timezone.utc)
HOY = datetime(2026, 12, 31, 15, 0, tzinfo=timezone.utc)


def _p(cadena: str, codigo: str, nombre: str = "Coca Cola Retornable 2 L", **kw) -> ProductoBase:
    kw.setdefault("link", f"https://{cadena.lower()}.com.uy/p/{codigo}")
    kw.setdefault("precio", 165.0)
    kw.setdefault("visto_en", LUNES)
    return ProductoBase(id=bv.id_de(cadena, codigo), cadena=cadena, codigo=codigo, nombre=nombre, **kw)


def _v(p: ProductoBase, sirve: bool = True, *, clase: str = "coca cola 2 l", quien: str = bv.IA,
       fecha: datetime = AYER, sku: str | None = SKU, por_que: str = "") -> Veredicto:
    return Veredicto(p.id, clase, sirve, por_que, fecha, quien, sku)


@pytest.fixture
def falsa():
    base = bv.usar(BaseVivaFalsa())
    yield base
    bv.usar(None)


def _rel(pares=(), rid: int = 1, sku: str = SKU, nombre: str = TI_NOMBRE) -> dict:
    return {"id": rid, "ti_sku": sku, "ti_nombre": nombre, "pares": list(pares)}


def _sugeridas(relaciones) -> dict[int, list[dict]]:
    return asyncio.run(rdb.sugerencias(relaciones))


# ── Lo puro ──────────────────────────────────────────────────────────────────

def test_id_de_publicacion_como_la_base():
    assert rdb.id_de_publicacion("Ta-Ta", "6087", "https://x/p") == "Ta-Ta:6087"
    sin_numero = rdb.id_de_publicacion("DIMM", None, "https://dimm.com.uy/x")
    assert sin_numero == bv.id_de("DIMM", bv.codigo_de_link("https://dimm.com.uy/x"))
    assert rdb.id_de_publicacion("", "1", "u") is None and rdb.id_de_publicacion("DIMM", None, None) is None


def test_ya_esta_por_numero_o_por_link_sin_sucursal():
    p = _p("Ta-Ta", "6087", link="https://www.tata.com.uy/coca-6087/p?sc=1")
    assert rdb.ya_esta(p, [{"tienda": "Ta-Ta", "sku": "6087", "url": "https://otra"}])
    assert rdb.ya_esta(p, [{"tienda": "Ta-Ta", "sku": None, "url": "https://www.tata.com.uy/coca-6087/p"}])
    assert not rdb.ya_esta(p, [{"tienda": "ElDorado", "sku": "6087", "url": None}])


def test_elegir_uno_por_cadena_primero_la_persona_y_lo_mas_nuevo():
    tata_vieja, tata_nueva, tata_persona = _p("Ta-Ta", "1"), _p("Ta-Ta", "2"), _p("Ta-Ta", "3")
    disco = _p("Disco", "9")
    elegidos = rdb.elegir([
        (tata_vieja, _v(tata_vieja, fecha=LUNES)), (tata_nueva, _v(tata_nueva, fecha=HOY)),
        (tata_persona, _v(tata_persona, quien=bv.PERSONA, fecha=LUNES)), (disco, _v(disco, fecha=HOY)),
    ], [])
    assert [p.id for p, _ in elegidos] == ["Ta-Ta:3", "Disco:9"]


def test_sigue_rechazado_salvo_que_una_persona_lo_vuelva_a_confirmar():
    p = _p("Ta-Ta", "1")
    no = _v(p, False, clase=CLASE, quien=bv.PERSONA, fecha=AYER)
    assert rdb.sigue_rechazado(_v(p, quien=bv.IA, fecha=HOY), no)            # la IA no le gana a la persona
    assert rdb.sigue_rechazado(_v(p, quien=bv.PERSONA, fecha=LUNES), no)     # una persona, pero antes
    assert not rdb.sigue_rechazado(_v(p, quien=bv.PERSONA, fecha=HOY), no)   # una persona, después
    assert not rdb.sigue_rechazado(_v(p), None)


def test_sugerencia_como_json_trae_lo_que_se_guarda_y_lo_que_se_muestra():
    p = _p("Ta-Ta", "6087", foto_url="https://img/6087.jpg", disponible=bv.SI, barcode="77",
           precio_sin_cambios_desde=date(2026, 12, 20), marca="Coca-Cola")
    s = rdb.sugerencia_como_json(p, _v(p, por_que="mismo código y tamaño"))
    assert s["id"] == "Ta-Ta:6087" and s["tienda"] == "Ta-Ta" and s["sku"] == "6087" and s["url"] == p.link
    assert s["imagen"] == "https://img/6087.jpg" and s["disponible"] == "si" and s["barcode"] == "77"
    assert s["precio_sin_cambios_desde"] == "2026-12-20" and s["fecha"] == AYER.isoformat()
    assert s["quien"] == "ia" and s["como"] == "ia" and s["por_que"] == "mismo código y tamaño"
    # El de una persona entra «a mano»; uno sin número de la cadena, sin sku (el «u:…» es nuestro).
    sin = _p("DIMM", bv.codigo_de_link("https://dimm/x"), link="https://dimm/x")
    s = rdb.sugerencia_como_json(sin, _v(sin, quien=bv.PERSONA))
    assert s["sku"] is None and s["como"] == "a_mano"


def test_veredictos_de_persona_tapan_las_otras_clases():
    vs = rdb.veredictos_de_persona(SKU, TI_NOMBRE, si=["Ta-Ta:1"], no=["Disco:2", "Ta-Ta:1"],
                                   clases_previas={"Disco:2": {"coca cola 2 l"}, "Ta-Ta:1": {"coca retornable"}},
                                   cuando=HOY)
    claves = {(v.producto_id, v.clase, v.sku_ti, v.sirve) for v in vs}
    assert claves == {
        ("Ta-Ta:1", CLASE, SKU, True), ("Ta-Ta:1", "coca retornable", SKU, True), ("Ta-Ta:1", CLASE, None, True),
        ("Disco:2", CLASE, SKU, False), ("Disco:2", "coca cola 2 l", SKU, False),
    }
    assert all(v.quien == bv.PERSONA and v.fecha == HOY for v in vs)


# ── De la base a Relacionadas ────────────────────────────────────────────────

def test_propone_lo_confirmado_sin_lo_que_ya_tiene(falsa):
    tata, dorado, disco, muerto, sin_link = (_p("Ta-Ta", "6087"), _p("ElDorado", "27540"), _p("Disco", "744"),
                                              _p("Geant", "744", link_muerto=True), _p("Devoto", "744", link=None))
    otro_sku = _p("FarmaShop", "1")
    falsa.sembrar([tata, dorado, disco, muerto, sin_link, otro_sku])
    falsa.vs.update({v.clave: v for v in [
        _v(tata), _v(dorado, fecha=HOY), _v(disco, False), _v(muerto), _v(sin_link), _v(otro_sku, sku="999"),
    ]})
    # La relación ya tiene El Dorado (otro producto): esa cadena no se propone.
    s = _sugeridas([_rel([{"tienda": "ElDorado", "sku": "1", "url": "https://x"}])])
    assert [x["id"] for x in s[1]] == ["Ta-Ta:6087"]
    # Ya tiene la de Ta-Ta: queda El Dorado. Sin nada que proponer, la relación no aparece.
    s = _sugeridas([_rel([{"tienda": "Ta-Ta", "sku": "6087", "url": None}]), _rel(rid=2, sku="nada")])
    assert {rid: [x["id"] for x in lista] for rid, lista in s.items()} == {1: ["ElDorado:27540"]}


def test_lo_que_una_persona_dijo_que_no_no_se_propone(falsa):
    tata, disco = _p("Ta-Ta", "6087"), _p("Disco", "744")
    falsa.sembrar([tata, disco])
    falsa.vs.update({v.clave: v for v in [
        _v(tata), _v(disco), _v(tata, False, clase=CLASE, quien=bv.PERSONA, fecha=AYER),
    ]})
    assert [x["id"] for x in _sugeridas([_rel()])[1]] == ["Disco:744"]
    # Valentina lo vuelve a dar por bueno buscándolo con otras palabras: sigue sin proponerse.
    falsa.vs[("Ta-Ta:6087", "coca 2 litros", SKU)] = _v(tata, clase="coca 2 litros", fecha=HOY)
    assert [x["id"] for x in _sugeridas([_rel()])[1]] == ["Disco:744"]
    # Una persona lo confirma después (en Buscar precios): vuelve.
    falsa.vs[("Ta-Ta:6087", "coca 2 litros", SKU)] = _v(tata, clase="coca 2 litros", quien=bv.PERSONA, fecha=HOY)
    assert {x["id"] for x in _sugeridas([_rel()])[1]} == {"Disco:744", "Ta-Ta:6087"}


class _Lenta(BaseVivaFalsa):
    async def confirmados_para(self, sku_ti):
        await asyncio.sleep(5)
        return []


class _Rota(BaseVivaFalsa):
    async def confirmados_para(self, sku_ti):
        raise RuntimeError("el Drive no contesta")

    async def obtener(self, ids):
        raise RuntimeError("el Drive no contesta")


def test_si_la_base_no_contesta_relacionadas_sigue_sin_sugerencias():
    bv.usar(_Lenta())
    try:
        inicio = time.perf_counter()
        assert asyncio.run(rdb.sugerencias([_rel()], espera=0.2)) == {}
        assert time.perf_counter() - inicio < 1
        bv.usar(_Rota())
        assert asyncio.run(rdb.sugerencias([_rel()])) == {}
        assert asyncio.run(rdb.aprender_de_lo_guardado(SKU, TI_NOMBRE, [{"tienda": "Ta-Ta", "sku": "1",
                                                                          "url": "https://x", "nombre": "x"}])) == 0
        with pytest.raises(RuntimeError):   # «No es» sí avisa: la persona tiene que saber que no quedó
            asyncio.run(rdb.no_es(SKU, TI_NOMBRE, "Ta-Ta:1"))
    finally:
        bv.usar(None)


# ── De Relacionadas a la base ────────────────────────────────────────────────

TATA = {"tienda": "Ta-Ta", "nombre": "Coca Cola Retornable 2 L - Incluye Envase", "precio": 165, "sku": "6087",
        "url": "https://www.tata.com.uy/coca-6087/p", "imagen": "https://img/6087.jpg", "marca": "Coca-Cola",
        "moneda": "UYU", "como": "ia"}
DORADO = {"tienda": "ElDorado", "nombre": "Refresco Coca Cola Retornable 2Lt .", "sku": "27540", "por_que": None}


def test_lo_guardado_queda_en_la_base_como_de_persona(falsa):
    viejo = _p("ElDorado", "27540", precio=150.0, visto_en=HOY)
    falsa.sembrar([viejo])
    falsa.vs[("ElDorado:27540", "coca cola 2 l", SKU)] = _v(viejo)   # lo que había dicho Valentina
    assert asyncio.run(rdb.aprender_de_lo_guardado(SKU, TI_NOMBRE, [TATA], [DORADO])) > 0
    # El que no estaba se suma con lo que trae; el que estaba no se pisa (su precio lo pone al día Buscar precios).
    assert falsa.productos["Ta-Ta:6087"].foto_url == "https://img/6087.jpg"
    assert falsa.productos["ElDorado:27540"].precio == 150.0
    vs = falsa.vs
    assert vs[("Ta-Ta:6087", CLASE, SKU)].sirve and vs[("Ta-Ta:6087", CLASE, SKU)].quien == bv.PERSONA
    assert vs[("Ta-Ta:6087", CLASE, "")].sirve                         # y es de esa clase, para Buscar precios
    assert not vs[("ElDorado:27540", CLASE, SKU)].sirve
    assert not vs[("ElDorado:27540", "coca cola 2 l", SKU)].sirve       # tapa lo que había dicho Valentina
    assert [p.id for p, _ in asyncio.run(bv.confirmados_para(SKU))] == ["Ta-Ta:6087"]
    # Una de la IA después no le gana a la persona.
    asyncio.run(bv.guardar_veredictos([_v(viejo, clase=CLASE, fecha=HOY + timedelta(hours=1))]))
    assert not vs[("ElDorado:27540", CLASE, SKU)].sirve


def test_sacar_un_par_de_valentina_es_un_no(falsa):
    tata = _p("Ta-Ta", "6087")
    falsa.sembrar([tata])
    falsa.vs[tata.id, "coca 2 l", SKU] = _v(tata, clase="coca 2 l")
    assert [x["id"] for x in _sugeridas([_rel()])[1]] == ["Ta-Ta:6087"]
    asyncio.run(rdb.aprender_de_lo_sacado(SKU, TI_NOMBRE, {"tienda": "Ta-Ta", "sku": "6087", "url": tata.link,
                                                           "nombre": tata.nombre}))
    assert _sugeridas([_rel()]) == {}
    assert asyncio.run(bv.confirmados_para(SKU)) == []


def test_no_es_devuelve_lo_que_lo_proponia(falsa):
    tata = _p("Ta-Ta", "6087")
    falsa.sembrar([tata, _p("Disco", "1")])
    falsa.vs[tata.id, "coca 2 l", SKU] = _v(tata, clase="coca 2 l", por_que="mismo código")
    p, v = asyncio.run(rdb.no_es(SKU, TI_NOMBRE, "Ta-Ta:6087"))
    assert p.id == "Ta-Ta:6087" and v.quien == bv.IA and v.por_que == "mismo código"
    assert _sugeridas([_rel()]) == {}
    assert asyncio.run(rdb.no_es(SKU, TI_NOMBRE, "Disco:1")) == (falsa.productos["Disco:1"], None)
    assert asyncio.run(rdb.no_es(SKU, TI_NOMBRE, "Nada:0")) is None


# ── Lo que tarda (Ivan: «velocidad primero») ─────────────────────────────────

def test_lo_que_tarda_con_una_base_grande(falsa):
    """Una base del tamaño de la de verdad (55.000 productos, 2.000 SKU con veredictos): las sugerencias de una
    página (10 relaciones) y lo que se aprende al guardar. La de verdad tiene que ser al menos así de rápida."""
    # Cada SKU con un producto confirmado en cinco cadenas (i, i+2000, i+4000…).
    productos = [_p(("Ta-Ta", "Disco", "ElDorado", "FarmaShop", "Geant")[(i // 2000) % 5], str(i), f"Producto {i}")
                 for i in range(55_000)]
    falsa.sembrar(productos)
    for i in range(0, 10_000):
        p = productos[i]
        falsa.vs[p.id, "x", f"sku{i % 2000}"] = Veredicto(p.id, "x", True, "", AYER, bv.IA, f"sku{i % 2000}")
    pagina = [_rel(rid=n, sku=f"sku{n}", nombre=f"Producto de Tienda {n}") for n in range(10)]
    inicio = time.perf_counter()
    s = _sugeridas(pagina)
    ms_sugerencias = (time.perf_counter() - inicio) * 1000
    assert len(s) == 10 and all(len(x) == 5 for x in s.values())
    inicio = time.perf_counter()
    asyncio.run(rdb.aprender_de_lo_guardado("sku1", "Producto de Tienda 1", [TATA], [DORADO]))
    ms_aprender = (time.perf_counter() - inicio) * 1000
    print(f"\nsugerencias de una página: {ms_sugerencias:.0f} ms; aprender al guardar: {ms_aprender:.0f} ms")
    # La falsa recorre todos los veredictos por SKU (10.000 × 10): la de verdad lleva un índice por SKU.
    assert ms_sugerencias < 1000 and ms_aprender < 500


# ── Con la base de verdad de la parte 1 (en memoria, sin Drive) ──────────────

@pytest.fixture
def de_verdad():
    from app.services import base_viva_drive as bvd

    base = bv.usar(bvd.BaseEnDrive(bvd.FijosEnMemoria(), guardar_cada_s=None, cargar_en_hilo=False))
    yield base
    bv.usar(None)


def test_con_la_base_de_verdad_propone_aprende_y_no_vuelve_a_proponer(de_verdad):
    """Lo mismo que con la falsa, con BaseEnDrive (la de producción, con sus archivos en memoria)."""
    tata, dorado, disco = _p("Ta-Ta", "6087"), _p("ElDorado", "27540"), _p("Disco", "744", disponible=bv.SI)
    asyncio.run(bv.agregar_o_actualizar([tata, dorado, disco]))
    asyncio.run(bv.guardar_veredictos([_v(tata), _v(dorado, fecha=HOY), _v(disco, quien=bv.PERSONA, fecha=LUNES)]))
    s = _sugeridas([_rel([{"tienda": "Ta-Ta", "sku": "6087", "url": None}])])
    assert [x["id"] for x in s[1]] == ["Disco:744", "ElDorado:27540"]
    assert s[1][0]["disponible"] == "si" and s[1][0]["como"] == "a_mano"
    # «No es» en El Dorado y lo guardado en Disco: El Dorado no vuelve; Disco ya está en la relación.
    p, v = asyncio.run(rdb.no_es(SKU, TI_NOMBRE, "ElDorado:27540"))
    assert p.id == "ElDorado:27540" and v.quien == bv.IA
    asyncio.run(rdb.aprender_de_lo_guardado(SKU, TI_NOMBRE, [{"tienda": "Disco", "sku": "744", "url": disco.link,
                                                              "nombre": disco.nombre}]))
    pares = [{"tienda": "Ta-Ta", "sku": "6087", "url": None}, {"tienda": "Disco", "sku": "744", "url": disco.link}]
    assert _sugeridas([_rel(pares)]) == {}
    assert _sugeridas([_rel()]).get(1, [])[0]["id"] in {"Ta-Ta:6087", "Disco:744"}
    ids = {p.id for p, _ in asyncio.run(bv.confirmados_para(SKU))}
    assert "ElDorado:27540" not in ids and {"Ta-Ta:6087", "Disco:744"} <= ids
    # Un producto que la base no tenía entra con lo que trae.
    asyncio.run(rdb.aprender_de_lo_guardado(SKU, TI_NOMBRE, [TATA | {"tienda": "Devoto", "sku": "1"}]))
    assert "Devoto:1" in asyncio.run(bv.obtener(["Devoto:1"]))


def test_lo_que_tarda_con_la_base_de_verdad(de_verdad):
    productos = [_p(("Ta-Ta", "Disco", "ElDorado", "FarmaShop", "Geant")[(i // 2000) % 5], str(i), f"Producto {i}")
                 for i in range(55_000)]
    asyncio.run(bv.agregar_o_actualizar(productos))
    asyncio.run(bv.guardar_veredictos([Veredicto(productos[i].id, "x", True, "", AYER, bv.IA, f"sku{i % 2000}")
                                       for i in range(10_000)]))
    pagina = [_rel(rid=n, sku=f"sku{n}", nombre=f"Producto de Tienda {n}") for n in range(10)]
    inicio = time.perf_counter()
    s = _sugeridas(pagina)
    ms_sugerencias = (time.perf_counter() - inicio) * 1000
    assert len(s) == 10 and all(len(x) == 5 for x in s.values())
    inicio = time.perf_counter()
    asyncio.run(rdb.aprender_de_lo_guardado("sku1", "Producto de Tienda 1", [TATA], [DORADO]))
    ms_aprender = (time.perf_counter() - inicio) * 1000
    print(f"\ncon la base de verdad: sugerencias de una página {ms_sugerencias:.0f} ms; aprender {ms_aprender:.0f} ms")
    assert ms_sugerencias < 1000 and ms_aprender < 500


# ── El interruptor (BASE_VIVA=0) ─────────────────────────────────────────────

from test_valentina_aprende_de_las_correcciones import guardar, senales   # noqa: E402,F401  (los fixtures)


def test_con_base_viva_0_relacionadas_no_propone_ni_aprende(falsa, monkeypatch, guardar, senales):
    """BASE_VIVA=0 (base_viva.encendida): las sugerencias vuelven vacías sin leer las relaciones ni preguntarle a la
    base viva, y guardar pares o sacar uno de Valentina no deja tareas de fondo para la base."""
    from types import SimpleNamespace

    from fastapi import BackgroundTasks

    from app.api.routes import relacionados as rutas
    from app.api.routes import watchlist as rutas_watchlist
    from test_valentina_aprende_de_las_correcciones import PERSONA, TATA, TI, BaseDeMentira

    monkeypatch.setenv("BASE_VIVA", "0")

    class SinLeer:
        async def execute(self, *_a, **_k):
            raise AssertionError("con la base viva apagada no hace falta leer nada")

    async def lista_propia(db, watchlist_id, user_id):
        return SimpleNamespace(id=watchlist_id, estado="activa", sucursales_referencia=None, nombre="Gaseosas")

    monkeypatch.setattr(rutas, "_lista_propia", lista_propia)
    sugerencias = rutas.sugerencias_de_la_base.__wrapped__   # sin el límite de pedidos (pide un Request)
    r = asyncio.run(sugerencias(request=None, watchlist_id=3, relaciones="1,2", current_user=PERSONA, db=SinLeer()))
    assert r == {"sugerencias": {}} and falsa.llamadas == []

    de_fondo = BackgroundTasks()
    payload = rutas.GuardarRequest(ti_sku=TI.sku, watchlist_id=3, productos=[TATA])
    asyncio.run(rutas.guardar(request=None, payload=payload, background=de_fondo, current_user=PERSONA,
                              db=BaseDeMentira()))
    item = SimpleNamespace(id=11, relacion_id=5, como="ia", tienda="Ta-Ta", sku="123", url=TATA["url"],
                           nombre=TATA["nombre"])
    db = BaseDeMentira(item=item, relacion=SimpleNamespace(id=5, ti_sku=TI.sku, ti_nombre=TI.nombre))
    asyncio.run(rutas_watchlist.eliminar_item(item_id=11, background=de_fondo, current_user=PERSONA, db=db))
    assert db.borrados == [item] and de_fondo.tasks == [] and falsa.llamadas == []

    monkeypatch.setenv("BASE_VIVA", "1")   # prendida: las dos dejan su tarea de fondo
    asyncio.run(rutas.guardar(request=None, payload=payload, background=de_fondo, current_user=PERSONA,
                              db=BaseDeMentira()))
    asyncio.run(rutas_watchlist.eliminar_item(item_id=11, background=de_fondo, current_user=PERSONA, db=db))
    assert len(de_fondo.tasks) == 2


# ── La API, con una base de verdad ───────────────────────────────────────────

from test_relacionados import URL, Cliente, TATA_COCA, con_base, correr   # noqa: E402

if URL:
    from sqlalchemy import select

    from app.models.watchlist_item import WatchlistItem


@con_base
def test_api_guardar_sugerir_no_es_y_sacar(falsa):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        # Guardar un par (la Coca de Ta-Ta, en su sucursal de referencia: sin pedirle nada a la cadena).
        res = await santi.post("/relacionados", json={"ti_sku": SKU, "nueva_lista": "Con la base",
                                                      "productos": [{**TATA_COCA, "como": "codigo"}]})
        assert res.status_code == 201, res.text
        guardado = res.json()
        rel_id, lista_id = guardado["relacion"]["id"], guardado["watchlist_id"]
        assert falsa.vs[("Ta-Ta:6087", CLASE, SKU)].quien == bv.PERSONA       # quedó en la base viva

        # Lo que la base dio por el mismo en otras cadenas se propone; Ta-Ta (ya está) no.
        dorado, disco = _p("ElDorado", "27540"), _p("Disco", "744", disponible=bv.NO)
        falsa.sembrar([dorado, disco])
        falsa.vs.update({v.clave: v for v in [_v(dorado), _v(disco, quien=bv.PERSONA)]})
        res = await santi.get(f"/relacionados/lista/{lista_id}/sugerencias", params={"relaciones": f"{rel_id},999"})
        assert res.status_code == 200, res.text
        assert [x["id"] for x in res.json()["sugerencias"][str(rel_id)]] == ["Disco:744", "ElDorado:27540"]
        # La de otro no: ni ver sus sugerencias.
        res = await Cliente(d.http, d.sin_ia).get(f"/relacionados/lista/{lista_id}/sugerencias",
                                                  params={"relaciones": str(rel_id)})
        assert res.status_code == 404
        res = await santi.get(f"/relacionados/lista/{lista_id}/sugerencias", params={"relaciones": "a,b"})
        assert res.status_code == 422

        # «No es» en El Dorado: ya no se propone, y la base lo sabe.
        res = await santi.post(f"/relacionados/{rel_id}/no-es", json={"producto_id": "ElDorado:27540"})
        assert res.status_code == 200, res.text
        assert not falsa.vs[("ElDorado:27540", CLASE, SKU)].sirve
        res = await santi.get(f"/relacionados/lista/{lista_id}/sugerencias", params={"relaciones": str(rel_id)})
        assert [x["id"] for x in res.json()["sugerencias"][str(rel_id)]] == ["Disco:744"]
        res = await santi.post(f"/relacionados/{rel_id}/no-es", json={"producto_id": "Nada:0"})
        assert res.status_code == 404

        # Sacar un par que Valentina había dado por el mismo: no es (y no se vuelve a proponer).
        async with d.Sesion() as s:
            it = (await s.execute(select(WatchlistItem).where(WatchlistItem.relacion_id == rel_id))).scalar_one()
            it.como = "ia"
            await s.commit()
            item_id = it.id
        res = await santi.delete(f"/watchlist/items/{item_id}")
        assert res.status_code == 204
        assert not falsa.vs[("Ta-Ta:6087", CLASE, SKU)].sirve
        res = await santi.get(f"/relacionados/lista/{lista_id}/sugerencias", params={"relaciones": str(rel_id)})
        assert "Ta-Ta:6087" not in [x["id"] for x in res.json()["sugerencias"][str(rel_id)]]
    correr(prueba)
