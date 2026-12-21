"""La estrellita de Buscar precios y el Excel de una lista finalizada, de a
partes (09/12/2026). Con una relacionada de 32.740 productos, armadas enteras,
subían el servidor 26 MB (la estrellita, cada vez que se abre Buscar precios)
y 72 MB y 4,3 s (el Excel); Render daba 512 MB. Ahora se leen de la base de a
listas_livianas.POR_PARTE filas, la base arma el JSON de cada parte y cada
una se manda apenas está (routes/watchlist._json_por_partes).

Lo que cuidan estas pruebas: que a la pantalla le llegue lo mismo que antes,
en el mismo orden, con cualquier tamaño de parte, con o sin gzip y con
nombres con comillas, barras, saltos de línea o emojis.
"""
import asyncio
import gzip
import json
import os
import uuid
from datetime import datetime, timezone

import pytest
from starlette.requests import Request

from app.api.routes.watchlist import _json_por_partes
from app.services import listas_livianas as ll

# ── El armado de la lista, sin base ──────────────────────────────────────────


def _pedido(acepta: str) -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [(b"accept-encoding", acepta.encode())]})


async def _cuerpo(respuesta) -> bytes:
    return b"".join([pedazo async for pedazo in respuesta.body_iterator])


def test_la_lista_se_arma_de_a_partes_con_o_sin_gzip():
    async def partes(*cuales):
        for p in cuales:
            await asyncio.sleep(0)
            yield p

    async def prueba():
        for acepta in ("gzip, deflate, br", "identity", ""):
            r = await _json_por_partes(_pedido(acepta), partes('{"a":1}', "", '{"b":"ñ 🍷"},{"c":null}'))
            pedazos = [p async for p in r.body_iterator]
            assert all(pedazos), "nunca un pedazo vacío"
            cuerpo = b"".join(pedazos)
            if "gzip" in acepta:
                assert r.headers["content-encoding"] == "gzip"
                cuerpo = gzip.decompress(cuerpo)
            else:
                assert "content-encoding" not in r.headers
            assert r.headers["content-type"] == "application/json"
            assert cuerpo.decode() == '[{"a":1},{"b":"ñ 🍷"},{"c":null}]'
            vacia = await _cuerpo(await _json_por_partes(_pedido(acepta), partes()))
            assert (gzip.decompress(vacia) if "gzip" in acepta else vacia) == b"[]"

    asyncio.run(prueba())


# ── Con una base de verdad ───────────────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    import httpx
    from sqlalchemy import insert, select, text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from app.models.watchlist_share import WatchlistShare

API = "/api/v1"
_UTC = timezone.utc

# Nombres que el JSON tiene que escapar bien (la base lo arma ahora, no Python).
RAROS = ['Café "Especial" 500 g', "Barra \\ invertida", "Con\ttab y\nsalto", "Control \x01 raro",
         "Vino 🍷 Tannat", "Separador \u2028 de línea", "Ñandú ÁÉÍÓÚ ü", "Comilla 'simple'", "</script>", ""]


class Datos:
    pass


class Cliente:
    def __init__(self, http, usuario):
        self.http = http
        self.headers = {"Authorization": f"Bearer {create_access_token(usuario.id)}"}

    async def get(self, ruta, headers=None, **kw):
        return await self.http.get(API + ruta, headers={**self.headers, **(headers or {})}, **kw)


def _cuando(dia, hora, micro=0):
    return datetime(2026, 12, dia, hora, 0, 0, micro, tzinfo=_UTC)


async def _sembrar(s) -> Datos:
    """Santiago sigue «Surtido» (relacionada) y «Gaseosas» (de monitoreo),
    con los productos intercalados (los números de uno y otro se mezclan), y
    tiene «Navidad» finalizada (compartida con Lucía): la del Excel. La de
    Lucía no es de él."""
    d = Datos()
    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(_UTC)
    clave = hash_password("Clave-de-prueba-1")

    def persona(nombre, permisos=("precios.listas",)):
        u = User(email=f"{nombre}.{sufijo}@prueba-por-partes.test", full_name=nombre.capitalize(),
                 hashed_password=clave, permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True,
                 is_superuser=False, must_change_password=False, password_changed_at=ahora)
        s.add(u)
        return u

    d.santi, d.lucia, d.tomas = persona("santiago"), persona("lucia"), persona("tomas")
    d.sin_listas = persona("sinlistas", ("precios.search",))
    await s.flush()

    def lista(dueño, nombre, tipo="monitoreo", estado="activa"):
        l = Watchlist(user_id=dueño.id, nombre=nombre, fecha_inicio=ahora.date(), tipo=tipo, estado=estado)
        s.add(l)
        return l

    d.surtido = lista(d.santi, "Surtido", tipo="relacionada")
    d.gaseosas = lista(d.santi, "Gaseosas")
    d.navidad = lista(d.santi, "Navidad", estado="finalizada")
    d.de_lucia = lista(d.lucia, "De Lucía")
    await s.flush()
    s.add(WatchlistShare(watchlist_id=d.navidad.id, user_id=d.lucia.id))

    async def item(l, tienda, nombre, sku="auto", sucursal=None):
        it = WatchlistItem(watchlist_id=l.id, tienda=tienda, sku=uuid.uuid4().hex[:6] if sku == "auto" else sku,
                           nombre=nombre, termino_busqueda=nombre.lower()[:60] or "x", url="https://x.com.uy/p",
                           precio_actual=10.0, moneda="UYU", sucursal_id=sucursal)
        s.add(it)
        await s.flush()  # uno por uno: los números quedan en este orden
        return it

    for i, raro in enumerate(RAROS):
        await item(d.surtido if i % 2 else d.gaseosas, ["Ta-Ta", "Disco", "Devoto"][i % 3], raro,
                   sku=None if i % 4 == 0 else "auto", sucursal="tatauymontevideo" if i % 3 == 0 else None)
        await item(d.de_lucia, "Disco", f"De Lucía {i}")
        await item(d.navidad, "Geant", f"Finalizada {i}")

    # El historial de «Navidad»: dos productos que se llaman igual en dos
    # cadenas (van intercalados por fecha), uno con una fecha sin guardar,
    # fechas con y sin microsegundos, precios con y sin decimales.
    leche_disco = await item(d.navidad, "Disco", "Leche Conaprole 1 L")
    leche_tata = await item(d.navidad, "Ta-Ta", "Leche Conaprole 1 L")
    agua = await item(d.navidad, "Geant", "Agua Salus 2 L")
    raro = await item(d.navidad, "Devoto", 'Vino "Tannat" 🍷\n750 ml')
    await item(d.navidad, "Kinko", "Zanahoria (sin precios guardados)")
    filas = [
        (leche_disco, 49.0, _cuando(1, 10)), (leche_tata, 51.5, _cuando(2, 10)),
        (leche_disco, 52.0, _cuando(3, 10, 123456)), (leche_tata, 53.25, _cuando(4, 10)),
        (leche_disco, 54.0, _cuando(5, 10, 500000)),
        (agua, 40.0, None), (agua, 45.5, _cuando(2, 9)), (agua, 46.0, _cuando(6, 9)),
        (raro, 489.0, _cuando(1, 3)), (raro, 0.5, _cuando(8, 3, 1)), (raro, 1234567.25, _cuando(9, 3)),
    ]
    await s.execute(insert(WatchlistPrecioHistorial.__table__), [
        dict(watchlist_item_id=it.id, precio=precio, moneda="UYU", checked_at=cuando) for it, precio, cuando in filas
    ])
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
        d.Sesion, d.conn = Sesion, conn
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            d.http = http
            await prueba(d)
    finally:
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


async def _seguidos_como_antes(d, user_id) -> bytes:
    """Lo que mandaba el servidor antes, entero de una vez (json.dumps de
    _json_grande): el contrato de la estrellita."""
    async with d.Sesion() as s:
        filas = await s.execute(
            select(WatchlistItem.watchlist_id, WatchlistItem.tienda, WatchlistItem.sku, WatchlistItem.nombre,
                   WatchlistItem.sucursal_id)
            .join(Watchlist, Watchlist.id == WatchlistItem.watchlist_id)
            .where(Watchlist.user_id == user_id, Watchlist.estado == "activa")
            .order_by(WatchlistItem.id)
        )
        contenido = [{"watchlist_id": w, "tienda": t, "sku": k, "nombre": n, "sucursal_id": su}
                     for w, t, k, n, su in filas]
    return json.dumps(contenido, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


async def _historial_como_antes(d, watchlist_id) -> list[dict]:
    """Lo que mandaba antes el Excel de una finalizada (por el nombre y la
    fecha; las fechas sin guardar al final de su producto, como en Postgres)."""
    async with d.Sesion() as s:
        filas = await s.execute(
            select(WatchlistPrecioHistorial, WatchlistItem.nombre, WatchlistItem.tienda)
            .join(WatchlistItem, WatchlistItem.id == WatchlistPrecioHistorial.watchlist_item_id)
            .where(WatchlistItem.watchlist_id == watchlist_id)
            .order_by(WatchlistItem.nombre, WatchlistPrecioHistorial.checked_at, WatchlistPrecioHistorial.id)
        )
        return [{"producto": n, "tienda": t, "precio": h.precio, "moneda": h.moneda,
                 "checked_at": h.checked_at.isoformat() if h.checked_at else None} for h, n, t in filas.all()]


@con_base
def test_la_estrellita_de_a_partes_manda_lo_mismo_que_entera(monkeypatch):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        esperado = await _seguidos_como_antes(d, d.santi.id)
        assert len(json.loads(esperado)) == len(RAROS)
        for por_parte in (1, 2, 3, 7, 5_000):
            monkeypatch.setattr(ll, "POR_PARTE", por_parte)
            res = await santi.get("/watchlist/seguidos", headers={"Accept-Encoding": "gzip"})
            assert res.status_code == 200, res.text
            assert res.headers["content-encoding"] == "gzip"
            assert res.content == esperado, por_parte  # byte a byte
            res = await santi.get("/watchlist/seguidos", headers={"Accept-Encoding": "identity"})
            assert "content-encoding" not in res.headers and res.content == esperado, por_parte
        # Quien no tiene listas propias y activas: una lista vacía.
        assert (await Cliente(d.http, d.tomas).get("/watchlist/seguidos")).json() == []
        assert (await Cliente(d.http, d.sin_listas).get("/watchlist/seguidos")).status_code == 403
    correr(prueba)


@con_base
def test_el_excel_de_una_finalizada_de_a_partes_manda_lo_mismo(monkeypatch):
    async def prueba(d):
        esperado = await _historial_como_antes(d, d.navidad.id)
        assert len(esperado) == 11 and esperado[0]["producto"] == "Agua Salus 2 L"
        # Las fechas sin guardar, al final de su producto; las dos leches, intercaladas por fecha.
        assert [h["checked_at"] for h in esperado[:3]][-1] is None
        assert [h["tienda"] for h in esperado if h["producto"].startswith("Leche")] == [
            "Disco", "Ta-Ta", "Disco", "Ta-Ta", "Disco"]
        for quien in (d.santi, d.lucia):  # el dueño y con quien la compartió
            for por_parte in (1, 2, 3, 4, 5_000):
                monkeypatch.setattr(ll, "POR_PARTE", por_parte)
                res = await Cliente(d.http, quien).get(f"/watchlist/{d.navidad.id}/historial")
                assert res.status_code == 200, res.text
                # Lo mismo: el precio, como número («489» o «489.0», para la pantalla es igual).
                assert res.json() == esperado, por_parte
                fechas = [h["checked_at"] for h in res.json()]
                assert fechas == [h["checked_at"] for h in esperado]  # el mismo texto
        assert "2026-12-03T10:00:00.123456+00:00" in fechas and "2026-12-01T10:00:00+00:00" in fechas
        # Aunque la conexión esté en hora de Uruguay (-3), las fechas salen en UTC como antes.
        await d.conn.execute(text("SET TIME ZONE -3"))
        res = await Cliente(d.http, d.santi).get(f"/watchlist/{d.navidad.id}/historial")
        assert res.json() == esperado
        # Una lista sin precios guardados, una ajena y sin la casilla.
        assert (await Cliente(d.http, d.santi).get(f"/watchlist/{d.surtido.id}/historial")).json() == []
        assert (await Cliente(d.http, d.tomas).get(f"/watchlist/{d.navidad.id}/historial")).status_code == 404
        assert (await Cliente(d.http, d.sin_listas).get(f"/watchlist/{d.navidad.id}/historial")).status_code == 403
    correr(prueba)


@con_base
def test_el_excel_parte_por_nombres_enteros():
    """Cada parte tiene productos enteros: un nombre no queda partido entre
    dos (si no, las dos leches dejarían de ir intercaladas por fecha)."""
    async def prueba(d):
        esperado = await _historial_como_antes(d, d.navidad.id)
        async with d.Sesion() as s:
            partes = [json.loads(f"[{p}]") async for p in ll.historial_por_partes(s, d.navidad.id, por_parte=2)]
        assert len(partes) >= 3
        assert [h for p in partes for h in p] == esperado
        nombres = [{h["producto"] for h in p} for p in partes]
        for i, uno in enumerate(nombres):
            for otro in nombres[i + 1:]:
                assert not uno & otro
        # La estrellita, de a una fila: tantas partes como productos.
        async with d.Sesion() as s:
            partes = [p async for p in ll.seguidos_por_partes(s, d.santi.id, por_parte=1)]
        assert len(partes) == len(RAROS)
    correr(prueba)
