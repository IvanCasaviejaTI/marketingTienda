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


def test_el_mail_y_la_campanita_llevan_a_mi_pedido():
    aviso = SimpleNamespace(origen_tipo=ra.ORIGEN, origen_ref="2026-12", watchlist_item_id=None)
    assert apm.destino(aviso) == "/redexpres/mi-pedido"
    # Sale por mail, como los demás avisos (no es del tablero).
    assert apm.va_por_mail(ra.ORIGEN, "2026-12")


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
def test_sin_permiso_de_gestion_no_se_abre_ni_se_avisa():
    async def prueba(d):
        florida = await _local(d, "Encargado Florida", [LOCALES[0]])
        r = await Cliente(d.http, florida).post("/redexpres/meses", json={"year": 2099, "month": 4})
        assert r.status_code == 403
        assert await _avisos_del_mes(d, florida, "2099-04") == []
    correr(prueba)
