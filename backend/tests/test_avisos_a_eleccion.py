"""Los avisos a elección (Ivan, 08/12/2026: «no quiero que me llegue siempre
que se cambia, quiero poder marcar cuál quiero notificación y de cuál no
quiero»). Ver app/services/avisos_de_listas.py.

Primero sin base: la regla (lo del producto manda sobre lo de la lista; sin
elegir nada, avisa como siempre) y el chequeo, con una base de mentira: a
quien lo apagó no le llega, y si no le llega a nadie ni se arma el aviso,
pero el precio se guarda igual.

Después, con una base Postgres (TEST_DATABASE_URL; sin eso se saltea), de
punta a punta: las campanitas por la API (de cada persona, también en una
lista compartida), el chequeo y el mail del resumen sin los apagados.
"""
import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.models.notificacion import Notificacion as NotificacionModelo
from app.models.watchlist_precio_historial import WatchlistPrecioHistorial as Historial
from app.services import avisos_de_listas as adl
from app.services import watchlist_service as ws
from app.services.scraper.adapters import ProductRecord


# ── La regla ─────────────────────────────────────────────────────────────────

def test_sin_elegir_nada_avisa_como_siempre():
    assert adl.quiere(None, None) is True


def test_lo_del_producto_manda_sobre_lo_de_la_lista():
    assert adl.quiere(False, None) is False      # apagó la lista
    assert adl.quiere(False, True) is True       # apagó la lista, pero este producto sí
    assert adl.quiere(True, False) is False      # la lista sí, este producto no
    assert adl.quiere(None, False) is False


def test_como_lo_lee_la_pantalla():
    listas, relaciones = {1: False}, {1: {7: True, 8: False}}
    assert adl.como_json(1, listas, relaciones) == {"avisos": False, "avisos_relaciones": {"7": True, "8": False}}
    assert adl.como_json(2, listas, relaciones) == {"avisos": True, "avisos_relaciones": {}}


# ── El chequeo, con una base de mentira ──────────────────────────────────────

class _Resultado:
    def __init__(self, filas):
        self.filas = list(filas)

    def scalar_one_or_none(self):
        return self.filas[0] if self.filas else None

    def scalars(self):
        return self

    def all(self):
        return list(self.filas)


class _BaseDeMentira:
    """Contesta lo que pregunta aplicar_chequeo: la lista, con quiénes está
    compartida y lo que eligió cada uno (user_id, relacion_id, avisos)."""

    def __init__(self, dueño, compartida_con, preferencias):
        self.lista = SimpleNamespace(id=1, user_id=dueño)
        self.compartida_con = compartida_con
        self.preferencias = preferencias
        self.agregados = []

    def add(self, obj):
        self.agregados.append(obj)

    async def execute(self, sentencia):
        sql = str(sentencia)
        if "FROM preferencias_de_avisos" in sql:
            relacion = sentencia.compile().params.get("relacion_id_1")
            return _Resultado((u, r, a) for u, r, a in self.preferencias if r is None or r == relacion)
        if "FROM watchlist_shares" in sql:
            return _Resultado(self.compartida_con)
        if "FROM watchlists" in sql:
            return _Resultado([self.lista])
        raise AssertionError(f"consulta inesperada: {sql}")

    def avisados(self):
        return sorted(a.user_id for a in self.agregados if isinstance(a, NotificacionModelo))


@pytest.fixture
def frases(monkeypatch):
    """Los avisos que se armaron (el nombre del producto: una frase por cambio,
    la misma para todos los que lo reciben). Es una frase fija: si algo le
    pidiera a la IA, la prueba falla (Ivan, 15/12/2026)."""
    from app.services import dona_tina_precios

    armadas = []
    original = dona_tina_precios.aviso_sin_ia

    def aviso(nombre, *args, **kwargs):
        armadas.append(nombre)
        return original(nombre, *args, **kwargs)

    async def sin_ia(*a, **kw):
        raise AssertionError("el aviso de un cambio de precio no usa la IA")

    monkeypatch.setattr(dona_tina_precios, "aviso_sin_ia", aviso)
    monkeypatch.setattr(dona_tina_precios, "_ask_claude", sin_ia)
    return armadas


def _cambia(db, relacion_id=None, precio=90.0):
    item = SimpleNamespace(id=7, watchlist_id=1, relacion_id=relacion_id, tienda="Ta-Ta", nombre="Coca-Cola 2 L",
                           sucursal_id="tatauyrivera", precio_actual=100.0, precio_lista=None, moneda="UYU",
                           ultimo_chequeo=None, corregir_sin_aviso=False)
    nuevo = ProductRecord(tienda="Ta-Ta", url="https://www.tata.com.uy/coca/p", nombre="Coca-Cola 2 L", precio=precio)
    asyncio.run(ws.aplicar_chequeo(db, item, nuevo))
    return item


def test_sin_elegir_nada_le_llega_al_dueño_y_a_los_compartidos(frases):
    db = _BaseDeMentira(dueño=10, compartida_con=[20, 30], preferencias=[])
    _cambia(db)
    assert db.avisados() == [10, 20, 30]
    assert frases == ["Coca-Cola 2 L"]  # una sola frase para todos


def test_quien_apaga_la_lista_no_recibe_y_los_demas_si(frases):
    db = _BaseDeMentira(dueño=10, compartida_con=[20], preferencias=[(10, None, False)])
    _cambia(db)
    assert db.avisados() == [20]


def test_el_producto_manda_sobre_la_lista(frases):
    # El dueño apagó la lista pero dejó prendido este producto; la colega
    # dejó la lista prendida y apagó este producto. Lo de otro producto no cuenta.
    preferencias = [(10, None, False), (10, 5, True), (20, 5, False), (20, 6, False), (30, 6, False)]
    db = _BaseDeMentira(dueño=10, compartida_con=[20, 30], preferencias=preferencias)
    _cambia(db, relacion_id=5)
    assert db.avisados() == [10, 30]


def test_si_no_le_llega_a_nadie_no_se_arma_el_aviso_pero_el_precio_se_guarda(frases):
    db = _BaseDeMentira(dueño=10, compartida_con=[20], preferencias=[(10, None, False), (20, 5, False)])
    item = _cambia(db, relacion_id=5, precio=80.0)
    assert db.avisados() == []
    assert frases == []
    assert item.precio_actual == 80.0 and item.ultimo_chequeo is not None
    assert [type(a) for a in db.agregados] == [Historial] and db.agregados[0].precio == 80.0


# ── De punta a punta, con una base de verdad ─────────────────────────────────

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
    from app.models.notificacion import Notificacion
    from app.models.preferencia_de_aviso import PreferenciaDeAviso
    from app.models.relacion import Relacion
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_share import WatchlistShare
    from app.services import avisos_por_mail as apm

API = "/api/v1"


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

    async def delete(self, ruta, **kw):
        return await self.http.delete(API + ruta, headers=self.headers, **kw)


async def _sembrar(s) -> Datos:
    """Santiago tiene una lista relacionada (dos productos de Tienda, cada uno
    con su par en Ta-Ta) compartida con Lucía, y una de monitoreo suya. Tomás
    no ve ninguna."""
    d = Datos()
    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(timezone.utc)
    clave = hash_password("Clave-de-prueba-1")

    def persona(nombre):
        u = User(email=f"{nombre}.{sufijo}@prueba-avisos.test", full_name=nombre.capitalize(), hashed_password=clave,
                 permissions=["precios.listas"], mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                 must_change_password=False, password_changed_at=ahora)
        s.add(u)
        return u

    d.santi, d.lucia, d.tomas = persona("santiago"), persona("lucia"), persona("tomas")
    await s.flush()
    d.relacionada = Watchlist(user_id=d.santi.id, nombre="Gaseosas relacionadas", fecha_inicio=ahora.date(),
                              tipo="relacionada")
    d.monitoreo = Watchlist(user_id=d.santi.id, nombre="Galletitas", fecha_inicio=ahora.date())
    s.add_all([d.relacionada, d.monitoreo])
    await s.flush()
    s.add(WatchlistShare(watchlist_id=d.relacionada.id, user_id=d.lucia.id))
    d.coca = Relacion(watchlist_id=d.relacionada.id, ti_sku="306915", ti_nombre="Coca-Cola 2 L", ti_moneda="UYU",
                      ti_precio=150)
    d.pepsi = Relacion(watchlist_id=d.relacionada.id, ti_sku="306916", ti_nombre="Pepsi 2 L", ti_moneda="UYU",
                       ti_precio=120)
    s.add_all([d.coca, d.pepsi])
    await s.flush()

    def item(lista, nombre, relacion=None):
        it = WatchlistItem(watchlist_id=lista.id, tienda="Ta-Ta", sku=uuid.uuid4().hex[:6], nombre=nombre,
                           termino_busqueda=nombre.lower(), url="https://www.tata.com.uy/x/p", precio_actual=100.0,
                           moneda="UYU", sucursal_id="tatauyrivera", relacion_id=relacion.id if relacion else None)
        s.add(it)
        return it

    d.item_coca = item(d.relacionada, "Coca-Cola 2 L Ta-Ta", d.coca)
    d.item_pepsi = item(d.relacionada, "Pepsi 2 L Ta-Ta", d.pepsi)
    d.item_galletitas = item(d.monitoreo, "Galletitas Maria")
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


def _de(listas, lista):
    return next(l for l in listas if l["id"] == lista.id)


@con_base
def test_cada_uno_elige_sus_avisos_y_el_chequeo_y_el_mail_le_hacen_caso(frases, monkeypatch):
    monkeypatch.setattr(apm, "_PAUSA_ENTRE_MAILS", 0)
    apm.chequeo_de_precios(False)

    async def prueba(d):
        santi, lucia, tomas = Cliente(d.http, d.santi), Cliente(d.http, d.lucia), Cliente(d.http, d.tomas)

        # Sin elegir nada, todo avisa (como hasta hoy).
        listas = (await santi.get("/watchlist")).json()
        assert _de(listas, d.relacionada)["avisos"] is True
        assert _de(listas, d.relacionada)["avisos_relaciones"] == {}

        # Santiago apaga la lista entera y deja prendida solo la Pepsi.
        res = await santi.put(f"/watchlist/{d.relacionada.id}/avisos", json={"avisos": False})
        assert res.status_code == 200, res.text
        assert res.json() == {"watchlist_id": d.relacionada.id, "avisos": False, "avisos_relaciones": {}}
        res = await santi.put(f"/relacionados/{d.pepsi.id}/avisos", json={"avisos": True})
        assert res.status_code == 200, res.text
        assert res.json()["avisos_relaciones"] == {str(d.pepsi.id): True}
        # Lucía (se la compartieron) apaga la Coca: es suya, a Santiago no le cambia nada.
        res = await lucia.put(f"/relacionados/{d.coca.id}/avisos", json={"avisos": False})
        assert res.status_code == 200, res.text
        assert res.json() == {"watchlist_id": d.relacionada.id, "relacion_id": d.coca.id, "avisos": True,
                              "avisos_relaciones": {str(d.coca.id): False}}
        # Tomás no ve la lista: ni la toca.
        assert (await tomas.put(f"/watchlist/{d.relacionada.id}/avisos", json={"avisos": False})).status_code == 404
        assert (await tomas.put(f"/relacionados/{d.coca.id}/avisos", json={"avisos": False})).status_code == 404

        # Cada uno ve lo suyo.
        listas = (await santi.get("/watchlist")).json()
        assert _de(listas, d.relacionada)["avisos"] is False
        assert _de(listas, d.relacionada)["avisos_relaciones"] == {str(d.pepsi.id): True}
        assert _de(listas, d.monitoreo)["avisos"] is True
        sola = (await lucia.get(f"/watchlist/{d.relacionada.id}")).json()
        assert sola["avisos"] is True and sola["avisos_relaciones"] == {str(d.coca.id): False}

        # El chequeo de la mañana: cambian los tres precios.
        async with d.Sesion() as s:
            for item_id, precio in ((d.item_coca.id, 90.0), (d.item_pepsi.id, 110.0), (d.item_galletitas.id, 95.0)):
                it = await s.get(WatchlistItem, item_id)
                await ws.aplicar_chequeo(s, it, ProductRecord(tienda="Ta-Ta", url=it.url, nombre=it.nombre,
                                                              precio=precio, sku=it.sku, sucursal_id=it.sucursal_id))
            await s.commit()
        async with d.Sesion() as s:
            avisos = (await s.execute(
                select(Notificacion.watchlist_item_id, Notificacion.user_id)
                .where(Notificacion.watchlist_item_id.in_([d.item_coca.id, d.item_pepsi.id, d.item_galletitas.id]))
            )).all()
            coca = await s.get(WatchlistItem, d.item_coca.id)
        assert sorted(avisos) == sorted([
            (d.item_pepsi.id, d.santi.id), (d.item_pepsi.id, d.lucia.id),  # Santiago la dejó prendida
            (d.item_galletitas.id, d.santi.id),                             # la otra lista, como siempre
        ])
        assert coca.precio_actual == 90.0       # la Coca no avisa a nadie, pero el precio se guardó
        assert "Coca-Cola 2 L" not in frases

        # El mail del resumen: un renglón por aviso, sin los apagados.
        enviados = {}

        async def enviar(to, subject, html, plain):
            enviados[to] = (subject, plain)

        async with d.Sesion() as s:
            await apm.mandar_resumenes_de_precios(s, datetime.now(timezone.utc) + timedelta(hours=1), True, enviar)
        assert enviados[d.santi.email][0] == "Cambiaron 2 precios en tus listas"
        assert "Gaseosas relacionadas: 1" in enviados[d.santi.email][1]
        assert enviados[d.lucia.email][0] == "Cambió 1 precio en tus listas"
        assert d.tomas.email not in enviados

        # Volver a prender: la lista sin fila, y la Pepsi, igual que la lista, también.
        assert (await santi.put(f"/watchlist/{d.relacionada.id}/avisos", json={"avisos": True})).json()["avisos"] is True
        res = await santi.put(f"/relacionados/{d.pepsi.id}/avisos", json={"avisos": True})
        assert res.json()["avisos_relaciones"] == {}
        # Si le sacan la lista a Lucía, lo que eligió se va con el acceso.
        assert (await santi.delete(f"/watchlist/{d.relacionada.id}/compartir/{d.lucia.id}")).status_code == 204
        async with d.Sesion() as s:
            quedan = (await s.execute(select(func.count()).select_from(PreferenciaDeAviso).where(
                PreferenciaDeAviso.user_id.in_([d.santi.id, d.lucia.id])))).scalar_one()
        assert quedan == 0

    correr(prueba)


@con_base
def test_borrar_la_relacion_o_la_lista_se_lleva_lo_que_eligieron():
    async def prueba(d):
        santi, lucia = Cliente(d.http, d.santi), Cliente(d.http, d.lucia)
        assert (await santi.put(f"/relacionados/{d.coca.id}/avisos", json={"avisos": False})).status_code == 200
        assert (await lucia.put(f"/watchlist/{d.relacionada.id}/avisos", json={"avisos": False})).status_code == 200
        assert (await santi.delete(f"/relacionados/{d.coca.id}")).status_code == 204
        async with d.Sesion() as s:
            de_santi = (await s.execute(select(func.count()).select_from(PreferenciaDeAviso).where(
                PreferenciaDeAviso.user_id == d.santi.id))).scalar_one()
        assert de_santi == 0
        assert (await santi.delete(f"/watchlist/{d.relacionada.id}")).status_code == 204
        async with d.Sesion() as s:
            de_lucia = (await s.execute(select(func.count()).select_from(PreferenciaDeAviso).where(
                PreferenciaDeAviso.user_id == d.lucia.id))).scalar_one()
        assert de_lucia == 0

    correr(prueba)
