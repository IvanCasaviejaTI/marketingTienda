"""Las listas se bajan livianas y los productos de cada una, al abrirla (Ivan,
09/12/2026: una lista relacionada de más de 10.000 productos de Tienda y unos
25.000 de otras cadenas; «velocidad primero»). Ver app/services/listas_livianas.py.

- Lo puro: el buscador del servidor usa el mismo criterio que la pantalla
  (coincideBusqueda de frontend/lib/precios/relacionados.ts) y «cambió desde
  ese día» es el mismo que cambioDesde (frontend/lib/precios/cambios.ts).
- Con una base de verdad: la lista liviana trae lo de su encabezado y nada de
  sus productos; al abrirla vienen como venían; el buscador, los cambios del
  link del mail y la estrellita de Buscar precios ven lo mismo que vería la
  pantalla con todas las listas enteras.
"""
import asyncio
import importlib.util
import os
import pathlib
import uuid
from datetime import date, datetime, timezone

import pytest

from app.models.watchlist_item import sin_tildes_sql
from app.services import listas_livianas as ll

# ── Lo puro ──────────────────────────────────────────────────────────────────


def test_normalizar_como_la_pantalla():
    assert ll.normalizar("  Café BRACAFÉ ") == "cafe bracafe"
    assert ll.normalizar("ÑANDÚ Azúcar Jabón Ç") == "nandu azucar jabon c"
    assert ll.normalizar(None) == ""


def test_los_codigos_como_la_pantalla():
    # Los mismos casos que frontend/lib/precios/relacionados.test.ts.
    assert [ll.numero_de_codigo(q) for q in ["R-000123", "r123", "123", " R - 7 ", "bridge"]] == [123, 123, 123, 7, None]
    assert ll.numero_de_codigo("1234567890") is None  # más de 9 cifras
    assert ll.numero_de_codigo("١٢٣") is None  # solo 0-9, como el \d de JavaScript
    assert [ll.pide_codigo(q) for q in ["R-123", "r 5", "123", "bridge"]] == [True, True, False, False]


_REL = {"id": 123, "ti_sku": "34888", "ti_nombre": "Galletas Obleas Bridge Rellenas EL TRIGAL 140 g"}
_ITEMS = [
    {"relacion_id": 123, "nombre": "Obleas chocolate bridge EL TRIGAL", "tienda": "Disco"},
    {"relacion_id": 9, "nombre": "Coca Cola", "tienda": "Ta-Ta"},
]


@pytest.mark.parametrize("q,esperado", [
    # Los de frontend/lib/precios/relacionados.test.ts…
    ("R-000123", True), ("R-000124", False), ("34888", True), ("BRIDGE trígal", True), ("disco", True),
    ("coca", False), ("  ", True),
    # …y algunos más: el SKU con ceros o con la R, un número que está en el
    # nombre y un código que no es este (no se busca por nombre).
    ("034888", True), ("R-34888", True), ("140", True), ("R-140", False), ("trigal leche", False),
])
def test_coincide_busqueda_como_la_pantalla(q, esperado):
    assert ll.coincide_busqueda(q, _REL, _ITEMS) is esperado


_HOY = ll.inicio_del_dia(date(2026, 12, 7))


def _antes(precio=100.0, moneda="UYU", desde="2026-12-07T10:05:00+00:00"):
    return precio, moneda, datetime.fromisoformat(desde)


def test_el_dia_del_link_es_el_de_uruguay():
    assert _HOY == datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("precio,moneda,anterior,desde,esperado", [
    # Los mismos casos que frontend/lib/precios/cambios.test.ts (cambioDesde).
    (90.0, "UYU", _antes(), _HOY, True),                                              # bajó hoy
    (90.0, "UYU", _antes(desde="2026-12-06T21:00:00+00:00"), _HOY, False),             # ayer
    (90.0, "UYU", _antes(desde="2026-12-07T02:59:00+00:00"), _HOY, False),             # el 6, de noche en Uruguay
    (90.0, "UYU", _antes(), ll.inicio_del_dia(date(2026, 12, 6)), True),                # el link de ayer lo incluye
    (90.0, "UYU", None, _HOY, False),                                                  # sin precio anterior
    (None, "UYU", _antes(), _HOY, False),                                              # ya no está cargado
    (100.0, "USD", _antes(desde="2026-12-07T10:00:00+00:00"), _HOY, True),             # otra moneda
    (100.0, "UYU", _antes(), _HOY, False),                                             # el mismo
])
def test_cambio_desde_como_la_pantalla(precio, moneda, anterior, desde, esperado):
    assert ll.cambio_desde(precio, moneda, anterior, desde) is esperado


def test_la_0110_calcula_la_busqueda_como_el_modelo():
    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0110_listas_livianas.py"
    spec = importlib.util.spec_from_file_location("m0110", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert (m.revision, m.down_revision) == ("0110", "0109")
    assert m._sin_tildes("ti_nombre") == sin_tildes_sql("ti_nombre")
    # El escape de las marcas, no los caracteres invisibles.
    assert r"[\u0300-\u036f]" in sin_tildes_sql("x")


def test_las_rutas_nuevas_van_antes_que_la_de_una_lista():
    """/watchlist/buscar no puede caer en /watchlist/{watchlist_id} (y
    devolver un 422 porque «buscar» no es un número)."""
    from app.api.routes.watchlist import router

    rutas = [r.path for r in router.routes]
    una = rutas.index("/watchlist/{watchlist_id}")
    for nueva in ("buscar", "cambios", "seguidos"):
        assert rutas.index(f"/watchlist/{nueva}") < una, nueva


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
DIA = date(2026, 12, 7)                     # el día del link del mail
_UTC = timezone.utc


class Datos:
    pass


class Cliente:
    def __init__(self, http, usuario):
        self.http = http
        self.headers = {"Authorization": f"Bearer {create_access_token(usuario.id)}"}

    async def get(self, ruta, headers=None, **kw):
        return await self.http.get(API + ruta, headers={**self.headers, **(headers or {})}, **kw)

    async def patch(self, ruta, **kw):
        return await self.http.patch(API + ruta, headers=self.headers, **kw)


async def _sembrar(s) -> Datos:
    """Santiago tiene «Surtido» (relacionada: café con dos pares, yerba con
    uno y los avisos apagados, fideos sin pares y un atún sin producto de
    Tienda), «Gaseosas» (de monitoreo) y «Vieja» (relacionada, finalizada).
    Lucía le compartió la suya; la de Tomás no la ve."""
    d = Datos()
    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(_UTC)
    clave = hash_password("Clave-de-prueba-1")
    hace_dias = datetime(2026, 12, 2, 15, 0, tzinfo=_UTC)

    def persona(nombre, permisos=("precios.listas",)):
        u = User(email=f"{nombre}.{sufijo}@prueba-livianas.test", full_name=nombre.capitalize(), hashed_password=clave,
                 permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                 must_change_password=False, password_changed_at=ahora)
        s.add(u)
        return u

    d.santi, d.lucia, d.tomas = persona("santiago"), persona("lucia"), persona("tomas")
    d.sin_listas = persona("sinlistas", ("precios.search",))
    await s.flush()

    def lista(dueño, nombre, tipo="relacionada", estado="activa"):
        l = Watchlist(user_id=dueño.id, nombre=nombre, fecha_inicio=ahora.date(), tipo=tipo, estado=estado)
        s.add(l)
        return l

    d.surtido = lista(d.santi, "Surtido")
    d.gaseosas = lista(d.santi, "Gaseosas", tipo="monitoreo")
    d.vieja = lista(d.santi, "Vieja", estado="finalizada")
    d.de_lucia = lista(d.lucia, "De Lucía")
    d.de_tomas = lista(d.tomas, "De Tomás")
    await s.flush()
    s.add(WatchlistShare(watchlist_id=d.de_lucia.id, user_id=d.santi.id))

    def relacion(l, sku, nombre):
        r = Relacion(watchlist_id=l.id, ti_sku=sku, ti_nombre=nombre, ti_moneda="UYU", ti_precio=100.0)
        s.add(r)
        return r

    d.cafe = relacion(d.surtido, "034888", "Café Bracafé Molido 250 g")
    d.yerba = relacion(d.surtido, "306915", "Yerba Canarias 1 Kg")
    d.fideos = relacion(d.surtido, "453094", "Fideos Adria 500 g")
    d.cafe_viejo = relacion(d.vieja, "111", "Café La Vieja 1 Kg")
    d.cafe_lucia = relacion(d.de_lucia, "222", "Café Puritas 500 g")
    d.cafe_tomas = relacion(d.de_tomas, "333", "Café Tomás 500 g")
    await s.flush()

    historiales = []

    def item(l, tienda, nombre, precio, historial=(), rel=None, sucursal=None):
        """`historial`: (precio, cuándo[, sucursal]) de cada precio guardado."""
        it = WatchlistItem(watchlist_id=l.id, tienda=tienda, sku=uuid.uuid4().hex[:6], nombre=nombre,
                           termino_busqueda=nombre.lower(), url=f"https://www.{tienda.lower()}.com.uy/x/p",
                           precio_actual=precio, moneda="UYU", sucursal_id=sucursal,
                           relacion_id=rel.id if rel else None)
        s.add(it)
        historiales.append((it, historial))
        return it

    def uy(dia, hora, minuto=0):
        return datetime(2026, 12, dia, hora, minuto, tzinfo=ll.ZONA)

    d.cafe_tata = item(d.surtido, "Ta-Ta", "Cafe Bracafe Molido 250g", 90.0, [(100.0, hace_dias), (90.0, uy(7, 7))],
                       rel=d.cafe)
    # Cambió el 6 a la noche en Uruguay (el 7 a las 2:30 en UTC): no es «desde el 7».
    d.cafe_disco = item(d.surtido, "Disco", "Café molido BRACAFÉ 250 G", 210.0,
                        [(200.0, hace_dias), (210.0, uy(6, 23, 30))], rel=d.cafe)
    # Cambió el 7 a las 0:30, pero apagó los avisos de la yerba.
    d.yerba_dorado = item(d.surtido, "ElDorado", "Yerba Mate Canarias 1kg", 160.0,
                          [(150.0, hace_dias), (160.0, uy(7, 0, 30))], rel=d.yerba)
    d.atun = item(d.surtido, "Ta-Ta", "Atún Gomes da Costa", 80.0, [(80.0, hace_dias)])
    d.coca = item(d.gaseosas, "Ta-Ta", "Coca Cola 2 L", 55.0, [(50.0, hace_dias), (55.0, uy(7, 9))])
    d.pepsi = item(d.gaseosas, "Disco", "Pepsi 2 L", 60.0, [(60.0, uy(7, 9))])
    # El precio de antes es de otra sucursal: no es un cambio (la lista cambió de sucursal).
    d.agua = item(d.gaseosas, "Ta-Ta", "Agua Salus 2 L", 45.0,
                  [(40.0, hace_dias, "tatauymontevideo"), (45.0, uy(7, 9), "tatauyrivera")], sucursal="tatauyrivera")
    d.viejo_tata = item(d.vieja, "Ta-Ta", "Cafe La Vieja 1kg", 12.0, [(10.0, hace_dias), (12.0, uy(7, 9))],
                        rel=d.cafe_viejo)
    d.lucia_disco = item(d.de_lucia, "Disco", "Café Puritas 500g", 75.0, [(70.0, hace_dias), (75.0, uy(7, 9))],
                         rel=d.cafe_lucia)
    d.tomas_tata = item(d.de_tomas, "Ta-Ta", "Cafe Tomas 500g", 30.0, [(20.0, hace_dias), (30.0, uy(7, 9))],
                        rel=d.cafe_tomas)
    await s.flush()
    for it, historial in historiales:
        for precio, cuando, *sucursal in historial:
            s.add(WatchlistPrecioHistorial(watchlist_item_id=it.id, precio=precio, moneda="UYU", checked_at=cuando,
                                           sucursal_id=sucursal[0] if sucursal else it.sucursal_id))
    s.add(PreferenciaDeAviso(user_id=d.santi.id, watchlist_id=d.surtido.id, relacion_id=d.yerba.id, avisos=False))
    await s.flush()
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
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            d.http = http
            d.Sesion = Sesion
            await prueba(d)
    finally:
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


def _por_nombre(listas):
    return {l["nombre"]: l for l in listas}


@con_base
def test_la_lista_liviana_trae_su_encabezado_y_no_sus_productos():
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        enteras = _por_nombre((await santi.get("/watchlist")).json())
        res = await santi.get("/watchlist", params={"livianas": "true"})
        assert res.status_code == 200, res.text
        livianas = _por_nombre(res.json())
        assert set(livianas) == set(enteras) == {"Surtido", "Gaseosas", "Vieja", "De Lucía"}
        for nombre, liviana in livianas.items():
            assert "items" not in liviana and "relaciones" not in liviana
            entera = enteras[nombre]
            # Lo del encabezado, igual que en la lista entera.
            for clave, valor in entera.items():
                if clave not in ("items", "relaciones"):
                    assert liviana[clave] == valor, (nombre, clave)
            # Y lo que contaba la pantalla con los productos, contado en la base.
            assert liviana["cantidad_items"] == len(entera["items"]), nombre
            assert liviana["cantidad_relaciones"] == len(entera["relaciones"]), nombre
            assert liviana["items_sin_relacion"] == sum(1 for it in entera["items"] if not it["relacion_id"]), nombre
        surtido = livianas["Surtido"]
        assert (surtido["cantidad_items"], surtido["cantidad_relaciones"], surtido["items_sin_relacion"]) == (4, 3, 1)
        assert surtido["avisos_relaciones"] == {str(d.yerba.id): False}
        assert livianas["De Lucía"]["compartida_por"] == "Lucia" and not livianas["De Lucía"]["es_propia"]
        assert livianas["Gaseosas"]["sucursales_referencia"] is None
        assert livianas["Surtido"]["sucursales_referencia"]["Ta-Ta"] == "tatauymontevideo"
    correr(prueba)


@con_base
def test_al_abrir_una_lista_vienen_sus_productos_como_antes():
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        enteras = _por_nombre((await santi.get("/watchlist")).json())
        res = await santi.get(f"/watchlist/{d.surtido.id}")
        assert res.status_code == 200, res.text
        assert res.headers.get("content-encoding") == "gzip"  # httpx pide gzip y la descomprime sola
        surtido = res.json()
        assert surtido == enteras["Surtido"]
        assert [x["codigo"] for x in surtido["relaciones"]] == [f"R-{r.id:06d}" for r in (d.cafe, d.yerba, d.fideos)]
        tata = next(it for it in surtido["items"] if it["id"] == d.cafe_tata.id)
        assert tata["antes"]["precio"] == 100.0 and tata["precio_actual"] == 90.0
        assert next(it for it in surtido["items"] if it["id"] == d.atun.id)["antes"] is None
        assert next(it for it in (await santi.get(f"/watchlist/{d.gaseosas.id}")).json()["items"]
                    if it["id"] == d.agua.id)["antes"] is None  # el de antes es de otra sucursal

        # Sin gzip, igual.
        plano = await santi.get(f"/watchlist/{d.de_lucia.id}", headers={"Accept-Encoding": "identity"})
        assert plano.status_code == 200 and "content-encoding" not in plano.headers
        assert plano.json() == enteras["De Lucía"]
        # La de Tomás no es suya ni se la compartieron.
        assert (await santi.get(f"/watchlist/{d.de_tomas.id}")).status_code == 404

        # Finalizar devuelve la lista liviana: no hace falta bajar sus productos.
        res = await santi.patch(f"/watchlist/{d.gaseosas.id}", json={"estado": "finalizada"})
        assert res.status_code == 200, res.text
        assert res.json()["estado"] == "finalizada" and "items" not in res.json()
        assert res.json()["cantidad_items"] == 3
    correr(prueba)


def _coincidencias_de_la_pantalla(q, listas):
    """Lo que la pantalla encuentra con todas las listas enteras: las
    relaciones de cada relacionada que salen con coincide_busqueda (sin
    buscar nada, ninguna: coincideLaLista)."""
    salida = {}
    if not ll.normalizar(q):
        return salida
    for l in listas:
        if l["tipo"] != "relacionada":
            continue
        rels = [r["id"] for r in l["relaciones"] if ll.coincide_busqueda(q, r, l["items"])]
        if rels:
            salida[l["id"]] = rels
    return salida


@con_base
def test_el_buscador_del_servidor_encuentra_lo_mismo_que_la_pantalla():
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        enteras = (await santi.get("/watchlist")).json()
        for q in ["cafe", "CAFÉ bracafe", "bracafe ta-ta", "disco", "puritas", f"R-{d.yerba.id:06d}", f"r{d.cafe.id}",
                  str(d.fideos.id), "34888", "R-34888", "250", "R-999999", "tomas", "  ", "zzz", "molido 250 g disco"]:
            res = await santi.get("/watchlist/buscar", params={"q": q})
            assert res.status_code == 200, (q, res.text)
            del_servidor = {x["id"]: x["relaciones"] for x in res.json()["listas"]}
            assert del_servidor == _coincidencias_de_la_pantalla(q, enteras), q
        # Los productos de otras cadenas que coinciden, con su lista; la de Tomás no aparece.
        listas = {x["id"]: x for x in (await santi.get("/watchlist/buscar", params={"q": "café"})).json()["listas"]}
        assert set(listas) == {d.surtido.id, d.vieja.id, d.de_lucia.id}
        assert listas[d.surtido.id]["items"] == sorted([d.cafe_tata.id, d.cafe_disco.id])
        assert listas[d.surtido.id]["relaciones"] == [d.cafe.id]

        # El nombre se vuelve a calcular al cambiarlo.
        async with d.Sesion() as s:
            (await s.get(WatchlistItem, d.atun.id)).nombre = "Té Verde Hornimans"
            (await s.get(WatchlistItem, d.cafe_tata.id)).nombre = "Té Negro Hornimans"
            await s.commit()
        res = await santi.get("/watchlist/buscar", params={"q": "TE hornimans"})
        assert res.json()["listas"] == [{"id": d.surtido.id, "relaciones": [d.cafe.id], "items": [d.cafe_tata.id]}]
    correr(prueba)


def _cambios_de_la_pantalla(listas, dia):
    """Lo que la pantalla cuenta con todas las listas enteras: los productos
    de las activas que cambiaron desde ese día y se avisaron (cambioAvisado)."""
    desde = ll.inicio_del_dia(dia)
    salida = {}
    for l in listas:
        if l["estado"] != "activa":
            continue
        for it in l["items"]:
            a = it["antes"]
            anterior = (a["precio"], a["moneda"], datetime.fromisoformat(a["desde"])) if a else None
            rid = it["relacion_id"]
            avisa = l["avisos_relaciones"].get(str(rid), l["avisos"]) if rid else l["avisos"]
            if avisa and ll.cambio_desde(it["precio_actual"], it["moneda"], anterior, desde):
                salida[str(l["id"])] = salida.get(str(l["id"]), 0) + 1
    return salida


@con_base
def test_los_cambios_del_link_del_mail_sin_bajar_los_productos():
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        enteras = (await santi.get("/watchlist")).json()
        res = await santi.get("/watchlist/cambios", params={"desde": DIA.isoformat()})
        assert res.status_code == 200, res.text
        # El café de Ta-Ta (el de Disco cambió el 6 a la noche y la yerba tiene
        # los avisos apagados), la Coca (el agua cambió de sucursal, la Pepsi
        # tiene un solo precio) y la de Lucía; la finalizada no cuenta.
        esperado = {str(d.surtido.id): 1, str(d.gaseosas.id): 1, str(d.de_lucia.id): 1}
        assert res.json() == {"desde": "2026-12-07", "listas": esperado}
        assert esperado == _cambios_de_la_pantalla(enteras, DIA)
        # Desde el 6, también el de Disco.
        res = await santi.get("/watchlist/cambios", params={"desde": "2026-12-06"})
        assert res.json()["listas"][str(d.surtido.id)] == 2 == _cambios_de_la_pantalla(enteras, date(2026, 12, 6))[
            str(d.surtido.id)]
        # A Lucía, la suya, con su campanita.
        lucia = Cliente(d.http, d.lucia)
        assert (await lucia.get("/watchlist/cambios", params={"desde": "2026-12-07"})).json()["listas"] == {
            str(d.de_lucia.id): 1}
        assert (await santi.get("/watchlist/cambios", params={"desde": "ayer"})).status_code == 422
    correr(prueba)


@con_base
def test_la_estrellita_de_buscar_precios_ve_solo_las_propias_y_activas():
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        res = await santi.get("/watchlist/seguidos")
        assert res.status_code == 200, res.text
        seguidos = res.json()
        assert {x["watchlist_id"] for x in seguidos} == {d.surtido.id, d.gaseosas.id}
        assert len(seguidos) == 7
        coca = next(x for x in seguidos if x["nombre"] == "Coca Cola 2 L")
        assert coca == {"watchlist_id": d.gaseosas.id, "tienda": "Ta-Ta", "sku": d.coca.sku, "nombre": "Coca Cola 2 L",
                        "sucursal_id": None}
    correr(prueba)


@con_base
def test_sin_la_casilla_de_las_listas_nada():
    async def prueba(d):
        otro = Cliente(d.http, d.sin_listas)
        for ruta, params in (("/watchlist", {"livianas": "true"}), ("/watchlist/buscar", {"q": "cafe"}),
                             ("/watchlist/cambios", {"desde": "2026-12-07"}), ("/watchlist/seguidos", None),
                             (f"/watchlist/{d.surtido.id}", None)):
            assert (await otro.get(ruta, params=params)).status_code == 403, ruta
        # Y quien no tiene listas relacionadas no encuentra nada.
        tomas_sin = Cliente(d.http, d.tomas)
        async with d.Sesion() as s:
            (await s.get(Watchlist, d.de_tomas.id)).tipo = "monitoreo"
            await s.commit()
        assert (await tomas_sin.get("/watchlist/buscar", params={"q": "cafe"})).json()["listas"] == []
    correr(prueba)
