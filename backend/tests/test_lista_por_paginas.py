"""Una lista relacionada se mira por páginas (Ivan, 09/12/2026: abrir una de
32.740 productos entera tiró la API). Ver app/services/lista_por_paginas.py.

El contrato es frontend/lib/precios/paginas.contrato.json: una lista chica y
lo que la pantalla mostraba con ella entera (relacionesALaVista: la búsqueda,
las cadenas, los rangos y el orden por coincidencia y, con el link de los
cambios, primero lo que cambió y se avisó). paginas.test.ts comprueba que la
pantalla sigue haciendo eso; acá, que el servidor muestra lo mismo por
páginas, con los mismos productos, y que la lista entera tiene tope.
"""
import asyncio
import json
import math
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.services import lista_por_paginas as lp

CONTRATO = json.loads(
    (Path(__file__).resolve().parents[2] / "frontend" / "lib" / "precios" / "paginas.contrato.json").read_text("utf-8")
)

# ── Lo puro ──────────────────────────────────────────────────────────────────


def test_la_vista_como_la_manda_la_pantalla():
    v = lp.leer_vista(q="café", rangos="alta, baja,alta", orden="baja_primero", cadenas="Disco,Ta-Ta,Disco")
    assert v == lp.Vista(q="café", rangos=("baja", "alta"), orden="baja_primero", cadenas=("Disco", "Ta-Ta"))
    assert lp.leer_vista() == lp.Vista()
    assert len(lp.leer_vista(q="x" * 500).q) == 200
    for malo in ({"rangos": "nada"}, {"orden": "al_azar"}, {"cadenas": ",".join(str(i) for i in range(50))},
                 {"cadenas": "x" * 60}):
        with pytest.raises(ValueError):
            lp.leer_vista(**malo)


def test_las_paginas():
    assert [lp.paginas_de(n, 50) for n in (0, 1, 50, 51, 11_722)] == [1, 1, 1, 2, 235]


def test_la_ruta_de_la_pagina_no_choca_con_las_otras():
    from app.api.routes.watchlist import router

    rutas = [(r.path, sorted(r.methods)) for r in router.routes]
    assert ("/watchlist/{watchlist_id}/pagina", ["GET"]) in rutas
    una = [p for p, _ in rutas].index("/watchlist/{watchlist_id}")
    for nueva in ("buscar", "cambios", "seguidos"):
        assert [p for p, _ in rutas].index(f"/watchlist/{nueva}") < una, nueva


def test_el_contrato_tiene_de_todo():
    casos = CONTRATO["casos"]
    assert len(casos) > 100
    assert any(not c["ids"] for c in casos) and any(len(c["ids"]) == len(CONTRATO["relaciones"]) for c in casos)
    assert {c["orden"] for c in casos} == set(lp.ORDENES)
    assert {c["cambios"] for c in casos} >= {None, "2026-12-07"} and {c["avisos"] for c in casos} == {True, False}
    assert any(c["q"].startswith("{") for c in casos)


# ── Con una base de verdad ───────────────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    import httpx
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.preferencia_de_aviso import PreferenciaDeAviso
    from app.models.relacion import Relacion
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from app.models.watchlist_share import WatchlistShare

API = "/api/v1"
_UTC = timezone.utc
HACE_TIEMPO = datetime(2026, 11, 20, 12, 0, tzinfo=_UTC)
SUCURSAL = {"Ta-Ta": "tatauymontevideo", "Disco": "101", "Devoto": "3001", "Geant": "1501", "ElDorado": "eldoradouy2099"}


class Datos:
    pass


class Cliente:
    def __init__(self, http, usuario):
        self.http = http
        self.headers = {"Authorization": f"Bearer {create_access_token(usuario.id)}"}

    async def get(self, ruta, **kw):
        return await self.http.get(API + ruta, headers=self.headers, **kw)

    async def put(self, ruta, **kw):
        return await self.http.put(API + ruta, headers=self.headers, **kw)


async def _sembrar(s) -> Datos:
    """La lista del contrato, de Santiago y compartida con Lucía; Tomás no la
    ve y quien no tiene la casilla de las listas, tampoco. Los precios de
    antes, como historial (el de antes y el de ahora, en su sucursal)."""
    d = Datos()
    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(_UTC)
    clave = hash_password("Clave-de-prueba-1")

    def persona(nombre, permisos=("precios.listas",)):
        u = User(email=f"{nombre}.{sufijo}@prueba-paginas.test", full_name=nombre.capitalize(), hashed_password=clave,
                 permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                 must_change_password=False, password_changed_at=ahora)
        s.add(u)
        return u

    d.santi, d.lucia, d.tomas = persona("santiago"), persona("lucia"), persona("tomas")
    d.sin_listas = persona("sinlistas", ("precios.search",))
    await s.flush()
    d.lista = Watchlist(user_id=d.santi.id, nombre="Lista chica", fecha_inicio=ahora.date(), tipo="relacionada")
    s.add(d.lista)
    await s.flush()
    s.add(WatchlistShare(watchlist_id=d.lista.id, user_id=d.lucia.id))

    d.rel = {}  # número del contrato → número en la base
    for r in CONTRATO["relaciones"]:
        rel = Relacion(watchlist_id=d.lista.id, ti_sku=r["ti_sku"], ti_nombre=r["ti_nombre"], ti_moneda="UYU",
                       ti_precio=100.0)
        s.add(rel)
        await s.flush()
        d.rel[r["id"]] = rel.id
    d.item = {}
    for it in CONTRATO["items"]:
        suc = SUCURSAL.get(it["tienda"])
        fila = WatchlistItem(
            watchlist_id=d.lista.id, tienda=it["tienda"], sku=f"s{it['id']}", nombre=it["nombre"],
            termino_busqueda=it["nombre"].lower(), url=f"https://cadena.uy/p/{it['id']}", precio_actual=it["precio_actual"],
            moneda=it["moneda"], sucursal_id=suc, sucursal_nombre=suc and f"Sucursal {suc}",
            relacion_id=d.rel[it["relacion_id"]] if it["relacion_id"] else None, coincidencia=it["coincidencia"],
            como="codigo" if it["relacion_id"] else None,
        )
        s.add(fila)
        await s.flush()
        d.item[it["id"]] = fila.id
        antes = it["antes"]
        if antes:
            s.add(WatchlistPrecioHistorial(watchlist_item_id=fila.id, precio=antes["precio"], moneda=antes["moneda"],
                                           sucursal_id=suc, checked_at=HACE_TIEMPO))
            s.add(WatchlistPrecioHistorial(
                watchlist_item_id=fila.id, precio=it["precio_actual"] if it["precio_actual"] is not None else antes["precio"] + 5,
                moneda=it["moneda"], sucursal_id=suc, checked_at=datetime.fromisoformat(antes["desde"])))
        else:
            s.add(WatchlistPrecioHistorial(watchlist_item_id=fila.id, precio=it["precio_actual"] or 1.0, moneda=it["moneda"],
                                           sucursal_id=suc, checked_at=HACE_TIEMPO))
    for rid, avisos in CONTRATO["lista"]["avisos_relaciones"].items():
        s.add(PreferenciaDeAviso(user_id=d.santi.id, watchlist_id=d.lista.id, relacion_id=d.rel[int(rid)], avisos=avisos))
    await s.flush()
    d.del_contrato = {v: k for k, v in d.rel.items()}
    d.item_del_contrato = {v: k for k, v in d.item.items()}
    return d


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
    limite_antes = limiter.enabled
    limiter.enabled = False
    try:
        async with Sesion() as s:
            d = await _sembrar(s)
            await s.commit()
        d.Sesion = Sesion
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            d.http = http
            await prueba(d)
    finally:
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


def _con_codigos(q: str, d) -> str:
    """«{codigo:6}» y «{r:6}» del contrato, con el número que tiene en la base."""
    q = re.sub(r"\{codigo:(\d+)\}", lambda m: f"R-{d.rel[int(m.group(1))]:06d}", q)
    return re.sub(r"\{r:(\d+)\}", lambda m: f"r {d.rel[int(m.group(1))]}", q)


def _params(caso, d, **mas):
    params = {"q": _con_codigos(caso["q"], d), "rangos": ",".join(caso["rangos"]), "orden": caso["orden"],
              "cadenas": ",".join(caso["cadenas"]), **mas}
    if caso["cambios"]:
        params["cambios"] = caso["cambios"]
    return params


def _items_de(ids_del_contrato):
    """Los productos de las cadenas de esas relaciones, como en la lista entera (por número)."""
    ids = set(ids_del_contrato)
    return [it["id"] for it in CONTRATO["items"] if it["relacion_id"] in ids]


@con_base
def test_cada_caso_del_contrato_se_ve_igual_que_con_la_lista_entera():
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        avisos = True
        for caso in CONTRATO["casos"]:
            if caso["avisos"] != avisos:
                avisos = caso["avisos"]
                assert (await santi.put(f"/watchlist/{d.lista.id}/avisos", json={"avisos": avisos})).status_code == 200
            res = await santi.get(f"/watchlist/{d.lista.id}/pagina", params=_params(caso, d, por_pagina=500))
            assert res.status_code == 200, (caso, res.text)
            datos = res.json()
            assert [d.del_contrato[r["id"]] for r in datos["relaciones"]] == caso["ids"], caso
            assert (datos["total"], datos["pagina"], datos["paginas"]) == (len(caso["ids"]), 1, 1), caso
            assert [d.item_del_contrato[it["id"]] for it in datos["items"]] == _items_de(caso["ids"]), caso
    correr(prueba)


@con_base
def test_de_a_pocos_por_pagina_sale_la_misma_lista_en_orden():
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        casos = [c for c in CONTRATO["casos"] if c["avisos"] and len(c["ids"]) > 8][:12]
        assert len(casos) == 12
        for caso in casos:
            juntas, pagina, paginas = [], 1, None
            while paginas is None or pagina <= paginas:
                datos = (await santi.get(f"/watchlist/{d.lista.id}/pagina", params=_params(caso, d, pagina=pagina, por_pagina=4))).json()
                assert datos["pagina"] == pagina and datos["por_pagina"] == 4, caso
                assert datos["paginas"] == math.ceil(len(caso["ids"]) / 4) and datos["total"] == len(caso["ids"]), caso
                ids = [d.del_contrato[r["id"]] for r in datos["relaciones"]]
                assert [d.item_del_contrato[it["id"]] for it in datos["items"]] == _items_de(ids), caso
                juntas += ids
                paginas = datos["paginas"]
                pagina += 1
            assert juntas == caso["ids"], caso
            # Una página que ya no existe (se borraron productos mientras tanto): la última.
            datos = (await santi.get(f"/watchlist/{d.lista.id}/pagina", params=_params(caso, d, pagina=99, por_pagina=4))).json()
            assert datos["pagina"] == datos["paginas"] == paginas
            assert [d.del_contrato[r["id"]] for r in datos["relaciones"]] == caso["ids"][(paginas - 1) * 4:]
        # Sin ninguno que se vea: la página 1, vacía.
        datos = (await santi.get(f"/watchlist/{d.lista.id}/pagina", params={"q": "zzz", "pagina": 3})).json()
        assert (datos["pagina"], datos["paginas"], datos["total"], datos["relaciones"]) == (1, 1, 0, [])
    correr(prueba)


@con_base
def test_una_lista_chica_se_ve_igual_que_entera():
    """Lo que trae la página es lo mismo que traía la lista entera: las
    relaciones, sus productos (con el precio de antes) y los sueltos."""
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        entera = (await santi.get(f"/watchlist/{d.lista.id}")).json()
        res = await santi.get(f"/watchlist/{d.lista.id}/pagina", params={"por_pagina": 500})
        assert res.status_code == 200, res.text
        assert res.headers.get("content-encoding") == "gzip"
        pagina = res.json()
        assert pagina["relaciones"] == entera["relaciones"]
        assert pagina["items"] == [it for it in entera["items"] if it["relacion_id"]]
        assert pagina["sueltos"] == [it for it in entera["items"] if not it["relacion_id"]]
        # El precio de antes, el del contrato (de su historial, en su sucursal).
        for it in pagina["items"] + pagina["sueltos"]:
            assert it["antes"] == CONTRATO["items"][d.item_del_contrato[it["id"]] - 1]["antes"], it["nombre"]
        # De a 50 (lo que pide la pantalla), la primera página es la misma.
        assert (await santi.get(f"/watchlist/{d.lista.id}/pagina")).json() == pagina | {"por_pagina": 50}

        # Lo que cuenta la pantalla: las cadenas (botones y sucursales), los sueltos y el encabezado.
        assert {c["tienda"]: c["productos"] for c in pagina["cadenas"] if c["productos"]} == {
            c["tienda"]: c["productos"] for c in CONTRATO["cadenas"]}
        assert {c["tienda"]: c["items"] for c in pagina["cadenas"]} == CONTRATO["items_por_cadena"]
        assert [d.item_del_contrato[it["id"]] for it in pagina["sueltos"]] == CONTRATO["sueltos"]
        liviana = next(l for l in (await santi.get("/watchlist", params={"livianas": "true"})).json() if l["id"] == d.lista.id)
        for clave in ("cantidad_items", "cantidad_relaciones", "items_sin_relacion"):
            assert pagina[clave] == liviana[clave], clave
        assert (pagina["cantidad_items"], pagina["cantidad_relaciones"], pagina["items_sin_relacion"]) == (38, 24, 3)
    correr(prueba)


@con_base
def test_el_excel_se_pide_por_partes_sin_lo_de_la_pantalla():
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        caso = next(c for c in CONTRATO["casos"] if c["orden"] == "baja_primero" and c["cambios"] and not c["q"]
                    and not c["rangos"] and not c["cadenas"] and c["avisos"])
        juntas, items, pagina = [], [], 1
        while True:
            datos = (await santi.get(f"/watchlist/{d.lista.id}/pagina",
                                     params=_params(caso, d, pagina=pagina, por_pagina=10, para="excel"))).json()
            assert "cadenas" not in datos and "sueltos" not in datos and "cantidad_items" not in datos
            assert all(it["antes"] is None for it in datos["items"])
            juntas += [d.del_contrato[r["id"]] for r in datos["relaciones"]]
            items += [d.item_del_contrato[it["id"]] for it in datos["items"]]
            if pagina == datos["paginas"]:
                break
            pagina += 1
        assert pagina == 3 and juntas == caso["ids"]
        assert sorted(items) == sorted(_items_de(caso["ids"]))
        # Bajar la lista entera queda anotado una vez (la primera parte), con cuál
        # lista; la pantalla no anota nada (Ivan, 14/12/2026: «secreto total»).
        from sqlalchemy import select
        from app.models.audit_log import AuditLog
        async with d.Sesion() as s:
            bajadas = (await s.execute(select(AuditLog.user_id, AuditLog.resource_id)
                                       .where(AuditLog.action == "listas.excel"))).all()
        assert [tuple(b) for b in bajadas if b[0] == d.santi.id] == [(d.santi.id, str(d.lista.id))]
    correr(prueba)


@con_base
def test_quien_la_ve_y_lo_que_no_se_puede_pedir():
    async def prueba(d):
        ruta = f"/watchlist/{d.lista.id}/pagina"
        lucia = Cliente(d.http, d.lucia)
        res = await lucia.get(ruta, params={"por_pagina": 500})
        assert res.status_code == 200
        assert [d.del_contrato[r["id"]] for r in res.json()["relaciones"]] == CONTRATO["casos"][0]["ids"]
        # Con la campanita de Lucía (la de Santiago no es suya): con los cambios, la yerba también va primero.
        res = await lucia.get(ruta, params={"cambios": "2026-12-07"})
        assert [d.del_contrato[r["id"]] for r in res.json()["relaciones"]][:5] == [1, 2, 10, 17, 24]
        assert (await Cliente(d.http, d.tomas).get(ruta)).status_code == 404
        assert (await Cliente(d.http, d.sin_listas).get(ruta)).status_code == 403
        santi = Cliente(d.http, d.santi)
        for malo in ({"rangos": "nada"}, {"orden": "al_azar"}, {"por_pagina": 501}, {"pagina": 0}, {"para": "pdf"},
                     {"cambios": "ayer"}):
            assert (await santi.get(ruta, params=malo)).status_code == 422, malo
    correr(prueba)


@con_base
def test_la_lista_entera_tiene_tope(monkeypatch):
    """Más grande que TOPE_LISTA_ENTERA no se arma entera (ni sola ni con las
    demás): se mira por páginas."""
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        assert (await santi.get(f"/watchlist/{d.lista.id}")).status_code == 200
        monkeypatch.setattr(lp, "TOPE_LISTA_ENTERA", 30)
        res = await santi.get(f"/watchlist/{d.lista.id}")
        assert res.status_code == 413 and "38 productos" in res.json()["detail"]
        assert (await santi.get("/watchlist")).status_code == 413
        assert (await santi.get("/watchlist", params={"livianas": "true"})).status_code == 200
        assert (await santi.get(f"/watchlist/{d.lista.id}/pagina")).status_code == 200
    correr(prueba)
