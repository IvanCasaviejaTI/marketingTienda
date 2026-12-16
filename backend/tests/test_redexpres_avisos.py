"""Al local le llega un aviso cuando marketing abre el pedido del mes (H-099).

Ivan, 01/12/2026: el encargado no se enteraba de que ya podía pedir. Ahora,
al abrir el mes (POST /redexpres/meses), a cada login activo de un local de
Redexpres le llega uno a la campanita (y por mail) que lo lleva a «Mi pedido».

Las primeras pruebas son puras. Las de la API necesitan TEST_DATABASE_URL y
corren en una transacción que se deshace al final.
"""
import os
from types import SimpleNamespace

import pytest

from app.services import avisos_por_mail as apm
from app.services import redexpres_avisos as ra


def test_el_mensaje_dice_que_mes_y_donde_cargarlo():
    assert ra.mensaje(2026, 12) == "Ya podés hacer el pedido de materiales de Diciembre 2026. Cargalo en «Mi pedido»."
    assert ra.mensaje(2027, 1).startswith("Ya podés hacer el pedido de materiales de Enero 2027.")


def test_la_referencia_es_el_mes():
    assert ra.referencia(2026, 12) == "2026-12"
    assert ra.referencia(2027, 3) == "2027-03"


def test_el_mail_y_la_campanita_llevan_a_mi_pedido_en_ese_mes():
    aviso = SimpleNamespace(origen_tipo=ra.ORIGEN, origen_ref="2026-12", watchlist_item_id=None)
    assert apm.destino(aviso) == "/redexpres/mi-pedido?mes=2026-12"
    reabierto = SimpleNamespace(origen_tipo=ra.ORIGEN_REABIERTO, origen_ref="2026-11:Nativo Florida", watchlist_item_id=None)
    assert apm.destino(reabierto) == "/redexpres/mi-pedido?mes=2026-11"
    assert ra.destino(None) == "/redexpres/mi-pedido"
    # Salen por mail, como los demás avisos (no son del tablero).
    assert apm.va_por_mail(ra.ORIGEN, "2026-12")
    assert apm.va_por_mail(ra.ORIGEN_REABIERTO, "2026-12:Nativo Florida")


def test_el_aviso_de_reabierto_dice_que_lo_confirme_de_nuevo():
    assert ra.mensaje_reabierto(2026, 12) == (
        "Marketing volvió a abrir tu pedido de materiales de Diciembre 2026: ya lo podés cambiar. "
        "Cuando termines, confirmalo de nuevo.")


def test_avisar_manda_uno_a_cada_uno_aunque_se_repita():
    class _Db:
        def __init__(s):
            s.agregados = []

        def add(s, x):
            s.agregados.append(x)

    db = _Db()
    assert ra.avisar(db, [7, 8, 7], 2026, 12) == 2
    assert [n.user_id for n in db.agregados] == [7, 8]
    n = db.agregados[0]
    assert (n.tipo, n.origen_tipo, n.origen_ref) == (ra.ORIGEN, ra.ORIGEN, "2026-12")
    assert n.mensaje == ra.mensaje(2026, 12)
    assert ra.avisar(_Db(), [], 2026, 12) == 0


# ── Con la API y una base de verdad ───────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")

if URL:
    from sqlalchemy import select

    from app.api.routes.redexpres import LOCALES
    from app.models.local_asignacion import LocalAsignacion
    from app.models.notificacion import Notificacion
    from app.models.planilla_pedido import PlanillaPedido
    from test_tablero_agencia_api import Cliente, _persona, correr


async def _local(d, nombre, locales, *, tipo="redex", activo=True):
    u = await _persona(d, nombre, permisos=())
    async with d.Sesion() as s:
        if not activo:
            (await s.get(type(u), u.id)).is_active = False
        for loc in locales:
            s.add(LocalAsignacion(user_id=u.id, local_nombre=loc, tipo=tipo))
        await s.commit()
    return u


async def _campanita(d, usuario):
    """Lo que el local ve en la campanita: la lista y el número (H-161)."""
    c = Cliente(d.http, usuario)
    r = await c.get("/notificaciones")
    assert r.status_code == 200, r.text
    n = await c.get("/notificaciones/no-leidas/count")
    assert n.status_code == 200, n.text
    return r.json(), n.json()["count"]


async def _avisos_del_mes(d, usuario, ref):
    async with d.Sesion() as s:
        return (await s.execute(
            select(Notificacion).where(
                Notificacion.user_id == usuario.id,
                Notificacion.origen_tipo == ra.ORIGEN,
                Notificacion.origen_ref == ref,
            )
        )).scalars().all()


@con_base
def test_abrir_el_mes_le_avisa_a_cada_local_una_vez():
    async def prueba(d):
        gestora = await _persona(d, "Gestora Redex", permisos=("redexpres.view", "redexpres.manage"))
        florida = await _local(d, "Encargado Florida", [LOCALES[0]])
        dos = await _local(d, "Encargada Dos Locales", [LOCALES[1], LOCALES[2]])
        baja = await _local(d, "Encargado De Baja", [LOCALES[3]], activo=False)
        tienda = await _local(d, "Encargado Tienda", ["Sucursal de Tienda"], tipo="tienda")

        # Un año que no usa nadie, para no chocar con meses de verdad.
        r = await Cliente(d.http, gestora).post("/redexpres/meses", json={"year": 2099, "month": 3})
        assert r.status_code == 200, r.text
        assert r.json()["locales_created"] == len(LOCALES)
        assert r.json()["avisados"] >= 2

        for quien in (florida, dos):
            avisos = await _avisos_del_mes(d, quien, "2099-03")
            assert len(avisos) == 1, quien.full_name
            assert avisos[0].mensaje == ra.mensaje(2099, 3)
            assert avisos[0].mail_pendiente
            # Y lo ve en la campanita, con número (H-161). Estos locales solo
            # tienen avisos de Mi pedido, ninguna foto de colocación.
            lista, cuantos = await _campanita(d, quien)
            assert [(a["origen_tipo"], a["origen_ref"]) for a in lista] == [(ra.ORIGEN, "2099-03")], quien.full_name
            assert cuantos >= 1, quien.full_name
        assert await _campanita(d, gestora) == ([], 0)
        # Ni al que está de baja, ni a un local que no es de Redexpres, ni a quien abrió el mes.
        for quien in (baja, tienda, gestora):
            assert await _avisos_del_mes(d, quien, "2099-03") == [], quien.full_name

        # Abrir dos veces el mismo mes no se puede, y no vuelve a avisar.
        r = await Cliente(d.http, gestora).post("/redexpres/meses", json={"year": 2099, "month": 3})
        assert r.status_code == 409
        assert len(await _avisos_del_mes(d, florida, "2099-03")) == 1

        async with d.Sesion() as s:
            filas = (await s.execute(
                select(PlanillaPedido).where(PlanillaPedido.year == 2099, PlanillaPedido.month == 3)
            )).scalars().all()
            assert len(filas) == len(LOCALES)
    correr(prueba)


@con_base
def test_volver_a_abrir_un_pedido_confirmado_le_avisa_a_ese_local():
    async def prueba(d):
        gestora = await _persona(d, "Gestora Redex", permisos=("redexpres.view", "redexpres.manage"))
        florida = await _local(d, "Encargado Florida", [LOCALES[0]])
        otro = await _local(d, "Encargado Otro", [LOCALES[1]])
        g = Cliente(d.http, gestora)
        assert (await g.post("/redexpres/meses", json={"year": 2099, "month": 5})).status_code == 200
        local = LOCALES[0]
        r = await Cliente(d.http, florida).post(f"/redexpres/planilla/2099/5/{local}/confirmar")
        assert r.status_code == 200, r.text

        r = await g.post(f"/redexpres/planilla/2099/5/{local}/desconfirmar")
        assert r.status_code == 200, r.text
        ref = f"2099-05:{local}"
        async with d.Sesion() as s:
            def de(u):
                return select(Notificacion).where(Notificacion.user_id == u.id, Notificacion.origen_tipo == ra.ORIGEN_REABIERTO)
            avisos = (await s.execute(de(florida))).scalars().all()
            assert [(a.origen_ref, a.mensaje) for a in avisos] == [(ref, ra.mensaje_reabierto(2099, 5))]
            # Al de otro local, no.
            assert (await s.execute(de(otro))).scalars().all() == []

        # El local lo ve en la campanita (H-161), junto con el de mes abierto.
        lista, cuantos = await _campanita(d, florida)
        assert (ra.ORIGEN_REABIERTO, ref) in [(a["origen_tipo"], a["origen_ref"]) for a in lista]
        assert cuantos == 2
        assert await _campanita(d, gestora) == ([], 0)

        # Desconfirmar lo que ya está abierto no vuelve a avisar.
        assert (await g.post(f"/redexpres/planilla/2099/5/{local}/desconfirmar")).status_code == 200
        async with d.Sesion() as s:
            assert len((await s.execute(de(florida))).scalars().all()) == 1
    correr(prueba)


@con_base
def test_sin_permiso_de_gestion_no_se_abre_ni_se_avisa():
    async def prueba(d):
        florida = await _local(d, "Encargado Florida", [LOCALES[0]])
        r = await Cliente(d.http, florida).post("/redexpres/meses", json={"year": 2099, "month": 4})
        assert r.status_code == 403
        assert await _avisos_del_mes(d, florida, "2099-04") == []
    correr(prueba)
