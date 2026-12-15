"""Los pedidos de cambios (Ivan, 15/12/2026): un admin le pide algo a un agente en su chat, el
Escuadrón arma el plan, el admin lo aprueba, lo construyen (de día o a la noche) e Ivan decide (0116).

Las reglas van sin base; el circuito entero, con una base Postgres (TEST_DATABASE_URL).
"""
import asyncio
import os
from types import SimpleNamespace

import pytest

from app.services import agentes, escuadron_pizarra as ep

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


def _usuario(uid=7, *permisos, super_=False, nombre="Emi Admin"):
    return SimpleNamespace(id=uid, full_name=nombre, permissions=list(permisos), is_superuser=super_)


EMI = _usuario(7, "platform.admin")
OTRO_ADMIN = _usuario(8, "platform.admin", nombre="Otro")
COMUN = _usuario(9, "calendario.view", nombre="Común")


def _fila(estado="plan_listo", pedido_por_id=7):
    return SimpleNamespace(id=1, lado="pedido", titulo="Un filtro por sucursal", detalle="", estado=estado,
                           quien="Emi Admin", creado_at=None, actualizado_at=None, pedido_por_id=pedido_por_id,
                           agente="valentina", pantalla="/clientes-vip", plan="1. …", pr="", respuesta="")


def test_solo_un_admin_pide_cambios():
    assert ep.es_admin(EMI) and ep.es_admin(_usuario(1, super_=True)) and not ep.es_admin(COMUN)
    assert agentes.puede_pedir_cambios(EMI) and not agentes.puede_pedir_cambios(COMUN)
    assert not agentes.puede_pedir_cambios(None)
    assert agentes.instruccion_de_cambios(EMI) == agentes.INSTRUCCION_ADMIN
    assert agentes.instruccion_de_cambios(COMUN) == agentes.INSTRUCCION_NO_ADMIN
    # Al que no es admin, ni se le ofrece la herramienta: y si igual llegara, no anota nada.
    r = asyncio.run(agentes.pedir_cambio(None, "valentina", COMUN, {"titulo": "Algo", "que_pide": "Algo más"}))
    assert "Solo un admin" in r


def test_el_plan_lo_responde_quien_lo_pidio_o_un_admin_y_solo_con_el_plan_listo():
    assert ep.puede_responder(_fila(), EMI) and ep.puede_responder(_fila(), OTRO_ADMIN)
    assert not ep.puede_responder(_fila(), COMUN)
    comun_que_pidio = _usuario(9, "calendario.view")
    assert ep.puede_responder(_fila(pedido_por_id=9), comun_que_pidio)   # el que lo pidió, aunque ya no sea admin
    for estado in ("anotado", "aprobado", "en_curso", "para_ivan", "hecho"):
        assert not ep.puede_responder(_fila(estado), EMI), estado
    j = ep.como_json(_fila(), True, EMI)
    assert j["es_pedido_de_cambio"] and j["puede_responder"] and j["plan"] == "1. …" and j["agente"] == "valentina"
    assert ep.como_json(_fila(), False, COMUN)["quien"] is None


def test_la_herramienta_pide_titulo_y_que():
    r = asyncio.run(agentes.pedir_cambio(None, "valentina", EMI, {"titulo": "", "que_pide": "x"}))
    assert r.startswith("Falta el título")
    assert agentes.HERRAMIENTA_PEDIR_CAMBIO["input_schema"]["required"] == ["titulo", "que_pide"]


def test_cada_paso_le_avisa_a_quien_lo_pidio():
    assert set(ep._PASOS) == {"plan_listo", "en_curso", "para_ivan", "hecho", "descartado"}
    assert "aprobarlo" not in ep._PASOS["plan_listo"] and "decí si te parece bien" in ep._PASOS["plan_listo"]
    assert "Ivan lo revisa" in ep._PASOS["para_ivan"]


if URL:
    from app.models.notificacion import Notificacion
    from app.models.pizarra_escuadron import PizarraEscuadron
    from app.models.user import User
    from sqlalchemy import select
    from test_tablero_agencia_api import Cliente, _persona, correr


@_con_base
def test_el_circuito_de_un_pedido_de_cambio():
    async def prueba(d):
        emi_u = await _persona(d, "Emi Admin", permisos=("escuadron.oficina", "platform.admin"))
        emi = Cliente(d.http, emi_u)
        comun = Cliente(d.http, await _persona(d, "Pepe Comun", permisos=("escuadron.oficina",)))
        agente = Cliente(d.http, await _persona(d, "Valentina Agente", permisos=("escuadron.oficina", "escuadron.contar")))
        # Emi le pide a Valentina, en su chat (la herramienta): queda en la pizarra y avisa a los superadmin.
        async with d.Sesion() as s:
            u = await s.get(User, emi_u.id)
            fila = await ep.pedir_cambio(s, "valentina", u, "Filtrar por sucursal en VIP", "Un filtro de sucursal",
                                         "Para ver Carrasco", "/clientes-vip")
            await s.commit()
            pedido = fila.id
            supers = (await s.execute(select(User.id).where(User.is_superuser.is_(True)))).scalars().all()
            avisos = (await s.execute(select(Notificacion).where(Notificacion.origen_ref == str(pedido)))).scalars().all()
            assert {a.user_id for a in avisos} == set(supers) - {emi_u.id}
            assert fila.estado == "anotado" and fila.pedido_por_id == emi_u.id and fila.agente == "valentina"
        # El Escuadrón arma el plan (la rutina, con su cuenta): a Emi le llega a la campanita.
        r = await agente.patch(f"/escuadron/pizarra/{pedido}", json={"plan": "1. Un filtro…", "estado": "plan_listo"})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            aviso = (await s.execute(select(Notificacion).where(
                Notificacion.user_id == emi_u.id, Notificacion.origen_ref == str(pedido)))).scalars().all()
            assert len(aviso) == 1 and aviso[0].origen_tipo == "pedido_escuadron" and "plan" in aviso[0].mensaje
        # Emi ve el plan y puede responder; quien no lo pidió y no es admin, no.
        lista = (await emi.get("/escuadron/pizarra")).json()["pedido"]
        suyo = next(x for x in lista if x["id"] == pedido)
        assert suyo["puede_responder"] and suyo["plan"] == "1. Un filtro…"
        assert (await comun.post(f"/escuadron/pizarra/{pedido}/respuesta", json={"ok": True})).status_code == 403
        # Pide cambiar algo: vuelve a anotado con lo que dijo.
        r = await emi.post(f"/escuadron/pizarra/{pedido}/respuesta", json={"ok": False, "comentario": "También por categoría"})
        assert r.status_code == 200 and r.json()["estado"] == "anotado" and r.json()["respuesta"] == "También por categoría"
        # Nuevo plan y lo aprueba.
        await agente.patch(f"/escuadron/pizarra/{pedido}", json={"plan": "1. Sucursal y categoría", "estado": "plan_listo"})
        r = await emi.post(f"/escuadron/pizarra/{pedido}/respuesta", json={"ok": True})
        assert r.status_code == 200 and r.json()["estado"] == "aprobado"
        async with d.Sesion() as s:
            f = await s.get(PizarraEscuadron, pedido)
            assert f.aprobado_por_id == emi_u.id and f.aprobado_at is not None
        # Ya aprobado, no se responde de nuevo; el PR tiene que ser de GitHub.
        assert (await emi.post(f"/escuadron/pizarra/{pedido}/respuesta", json={"ok": True})).status_code == 403
        assert (await agente.patch(f"/escuadron/pizarra/{pedido}", json={"pr": "https://otro.sitio/x"})).status_code == 422
        r = await agente.patch(f"/escuadron/pizarra/{pedido}", json={
            "pr": "https://github.com/IvanCasaviejaTI/marketingTienda/pull/999", "estado": "para_ivan"})
        assert r.status_code == 200 and r.json()["pr"].endswith("/pull/999")
    correr(prueba)


def test_la_0116_cambia_la_regla_de_la_base_con_todos_los_estados():
    """La 0114 dejó una regla en la base (ck_pizarra_estado) con solo los tres de antes: sin
    cambiarla, el primer plan daba error (lo encontraron las pruebas con base)."""
    import importlib.util
    import pathlib

    from app.models.pizarra_escuadron import ESTADOS

    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0116_pedidos_de_cambios.py"
    spec = importlib.util.spec_from_file_location("m0116", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.ESTADOS == ESTADOS
    assert m._regla(m.ESTADOS) == ("estado IN ('anotado', 'plan_listo', 'aprobado', 'en_curso', 'para_ivan', "
                                   "'hecho', 'descartado')")
    assert "ck_pizarra_estado" in ruta.read_text(encoding="utf-8")
