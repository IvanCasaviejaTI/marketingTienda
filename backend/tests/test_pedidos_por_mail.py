"""Los pedidos de cambios que llegan por mail (0118). Ivan (20/12/2026): «si a Valentina le llega algo así,
o a quien le llegue algo así, lo sumen al tablero… que evalúen, recomienden, planifiquen y esperen el ok de
la persona… yo puedo aprobarlos por ambos medios».

Las reglas van sin base; el circuito entero, con una base Postgres (TEST_DATABASE_URL).
"""
import asyncio
import importlib.util
import os
import pathlib
from types import SimpleNamespace

import pytest

from app.services import escuadron_pizarra as ep

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


def _fila(**mas):
    f = SimpleNamespace(id=3, lado="pedido", titulo="Rearmar Clientes VIP", detalle="", estado="anotado",
                        quien="Emi Admin", creado_at=None, actualizado_at=None, pedido_por_id=7,
                        agente="valentina", pantalla="/clientes-vip", plan="", pr="", respuesta="",
                        correo_id="abc-123", correo_casilla="valentina@buzon.test")
    for k, v in mas.items():
        setattr(f, k, v)
    return f


def test_la_tarjeta_dice_de_que_mail_salio_y_a_que_casilla_llego():
    j = ep.como_json(_fila(), False)
    assert j["correo_id"] == "abc-123" and j["correo_casilla"] == "valentina@buzon.test"
    assert j["quien"] is None  # quién escribió lo sigue viendo solo el equipo
    # Los del chat (sin mail) siguen igual.
    j = ep.como_json(_fila(correo_id=None, correo_casilla=None), True)
    assert j["correo_id"] is None and j["quien"] == "Emi Admin"


def test_el_mail_se_compara_sin_mayusculas_ni_espacios():
    assert ep._correo("  Emi.Perdomo@Tienda.Test ") == "emi.perdomo@tienda.test"
    assert ep._correo(None) == ""
    # Lo que no es un mail ni se busca.
    assert asyncio.run(ep.usuario_por_correo(None, "sin arroba")) is None
    assert asyncio.run(ep.usuario_por_correo(None, "a@b@c")) is None


def test_sin_el_id_del_mail_no_se_anota():
    with pytest.raises(ValueError, match="falta el id del mail"):
        asyncio.run(ep.pedir_cambio_por_correo(None, "valentina", "emi@tienda.test", "Algo", "Algo más",
                                               correo_id="  "))


def test_la_0118_engancha_despues_de_la_0117_y_no_deja_dos_pedidos_del_mismo_mail():
    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0118_pedidos_por_mail.py"
    spec = importlib.util.spec_from_file_location("m0118", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert (m.revision, m.down_revision) == ("0118", "0117")
    texto = ruta.read_text(encoding="utf-8")
    assert "unique=True" in texto and "correo_id IS NOT NULL" in texto


def test_solo_las_rutinas_anotan_y_responden_por_mail(monkeypatch):
    """Lo que llega por mail lo anota la cuenta de agente (escuadron.contar), que es la que lee el correo y
    mira que venga verificado. Una persona de la oficina no puede anotar «por mail» a nombre de otra."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user

    estado = {"usuario": None}
    llamadas = []

    class _Sesion(SimpleNamespace):
        async def commit(self):
            llamadas.append("commit")

    async def base():
        yield _Sesion()

    async def anotar(_db, agente, de, titulo, que, por_que, pantalla, correo_id, casilla):
        llamadas.append(("anotar", agente, de, correo_id, casilla))
        if de == "comun@tienda.test":
            raise PermissionError(ep.NO_ES_ADMIN)
        return _fila(correo_id=correo_id, correo_casilla=casilla), True

    async def responder(_db, fila_id, de, ok, comentario):
        llamadas.append(("responder", fila_id, de, ok, comentario))
        return _fila(estado="aprobado" if ok else "anotado")

    monkeypatch.setattr(rutas.escuadron_pizarra, "pedir_cambio_por_correo", anotar)
    monkeypatch.setattr(rutas.escuadron_pizarra, "responder_plan_por_correo", responder)
    monkeypatch.setattr(rutas.escuadron_archivo, "ve_correos", lambda _u: False)
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    c = TestClient(app)
    pre = rutas.router.prefix

    def usuario(*permisos):
        return SimpleNamespace(id=165, full_name="Valentina", permissions=list(permisos), is_superuser=False,
                               es_externo=False, mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True)

    pedido = {"agente": "valentina", "de": "emi@tienda.test", "titulo": "Rearmar Clientes VIP",
              "que_pide": "Tres preguntas y un detalle", "correo_id": "abc-123", "casilla": "valentina@buzon.test"}
    respuesta = {"de": "emi@tienda.test", "ok": True}
    # La oficina o un admin no: solo la cuenta de agente de las rutinas.
    for permisos in (("escuadron.oficina",), ("platform.admin", "escuadron.oficina")):
        estado["usuario"] = usuario(*permisos)
        assert c.post(f"{pre}/pizarra/pedidos-por-correo", json=pedido).status_code == 403, permisos
        assert c.post(f"{pre}/pizarra/3/respuesta-por-correo", json=respuesta).status_code == 403, permisos
    assert not [x for x in llamadas if isinstance(x, tuple)]
    estado["usuario"] = usuario("escuadron.contar")
    r = c.post(f"{pre}/pizarra/pedidos-por-correo", json=pedido)
    assert r.status_code == 201, r.text
    assert r.json()["nuevo"] is True and r.json()["correo_id"] == "abc-123"
    assert ("anotar", "valentina", "emi@tienda.test", "abc-123", "valentina@buzon.test") in llamadas
    # Un agente que no existe, 422; quien no es admin, 403 con qué hacer.
    assert c.post(f"{pre}/pizarra/pedidos-por-correo", json={**pedido, "agente": "don_tino"}).status_code == 422
    r = c.post(f"{pre}/pizarra/pedidos-por-correo", json={**pedido, "de": "comun@tienda.test"})
    assert r.status_code == 403 and "no es admin" in r.json()["detail"]
    r = c.post(f"{pre}/pizarra/3/respuesta-por-correo", json={**respuesta, "ok": False, "comentario": "Más corto"})
    assert r.status_code == 200 and r.json()["estado"] == "anotado"
    assert ("responder", 3, "emi@tienda.test", False, "Más corto") in llamadas


if URL:
    from app.models.notificacion import Notificacion
    from app.models.pizarra_escuadron import PizarraEscuadron
    from app.models.user import User
    from sqlalchemy import select
    from test_tablero_agencia_api import Cliente, _persona, correr


@_con_base
def test_el_circuito_de_un_pedido_que_llega_por_mail(monkeypatch):
    async def prueba(d):
        ivan_u = await _persona(d, "Ivan Decide", permisos=("escuadron.oficina",))
        async with d.Sesion() as s:
            (await s.get(User, ivan_u.id)).is_superuser = True
            await s.commit()
        monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", ivan_u.id)
        emi_u = await _persona(d, "Emi Admin", permisos=("escuadron.oficina", "platform.admin"))
        comun_u = await _persona(d, "Pepe Comun", permisos=("escuadron.oficina",))
        agente = Cliente(d.http, await _persona(d, "Valentina Agente", permisos=("escuadron.contar",)))
        casilla = "valentina@buzon.test"
        pedido = {"agente": "valentina", "de": "  " + emi_u.email.upper(), "titulo": "Rearmar Clientes VIP",
                  "que_pide": "Ordenarlo en tres preguntas", "por_que": "Para el gerente", "pantalla": "/clientes-vip",
                  "correo_id": "mail-1", "casilla": casilla}
        # La rutina de Valentina lo anota: queda a nombre de Emi (el mail sin mayúsculas ni espacios).
        r = await agente.post("/escuadron/pizarra/pedidos-por-correo", json=pedido)
        assert r.status_code == 201, r.text
        assert r.json()["nuevo"] is True and r.json()["estado"] == "anotado"
        n = r.json()["id"]
        async with d.Sesion() as s:
            f = await s.get(PizarraEscuadron, n)
            assert f.pedido_por_id == emi_u.id and f.agente == "valentina" and f.pantalla == "/clientes-vip"
            assert f.correo_id == "mail-1" and f.correo_casilla == casilla
            avisos = (await s.execute(select(Notificacion.user_id).where(Notificacion.origen_ref == str(n)))).scalars().all()
            assert ivan_u.id in avisos  # a Ivan le llega a la campanita, como los del chat
        # La vuelta siguiente lee el mismo mail: no se anota dos veces.
        r = await agente.post("/escuadron/pizarra/pedidos-por-correo", json=pedido)
        assert r.status_code == 201 and r.json()["nuevo"] is False and r.json()["id"] == n
        # Quien no es admin, o no tiene cuenta, no pide cambios por mail.
        r = await agente.post("/escuadron/pizarra/pedidos-por-correo", json={**pedido, "de": comun_u.email,
                                                                               "correo_id": "mail-2"})
        assert r.status_code == 403 and "no es admin" in r.json()["detail"]
        r = await agente.post("/escuadron/pizarra/pedidos-por-correo", json={**pedido, "de": "nadie@afuera.test",
                                                                               "correo_id": "mail-3"})
        assert r.status_code == 403 and "cuenta activa" in r.json()["detail"]
        # El plan: se responde por mail recién con el plan listo, y solo quien lo pidió o un admin.
        url = f"/escuadron/pizarra/{n}/respuesta-por-correo"
        assert (await agente.post(url, json={"de": emi_u.email, "ok": True})).status_code == 403
        await agente.patch(f"/escuadron/pizarra/{n}", json={"plan": "1. Tres preguntas", "estado": "plan_listo"})
        assert (await agente.post(url, json={"de": comun_u.email, "ok": True})).status_code == 403
        r = await agente.post(url, json={"de": emi_u.email, "ok": False, "comentario": "Sumale el glosario"})
        assert r.status_code == 200 and r.json()["estado"] == "anotado" and r.json()["respuesta"] == "Sumale el glosario"
        await agente.patch(f"/escuadron/pizarra/{n}", json={"plan": "1. Tres preguntas y glosario",
                                                            "estado": "plan_listo"})
        r = await agente.post(url, json={"de": emi_u.email, "ok": True})
        assert r.status_code == 200 and r.json()["estado"] == "aprobado"
        async with d.Sesion() as s:
            assert (await s.get(PizarraEscuadron, n)).aprobado_por_id == emi_u.id
        # Un pedido del chat que después llegó también por mail: se le engancha el hilo; un mail, un pedido.
        async with d.Sesion() as s:
            otro = await ep.pedir_cambio(s, "valentina", await s.get(User, emi_u.id), "Un filtro", "Por sucursal")
            await s.commit()
            otro_id = otro.id
        r = await agente.patch(f"/escuadron/pizarra/{otro_id}", json={"correo_id": "mail-9", "correo_casilla": casilla})
        assert r.status_code == 200 and r.json()["correo_id"] == "mail-9"
        r = await agente.patch(f"/escuadron/pizarra/{otro_id}", json={"correo_id": "mail-1"})
        assert r.status_code == 422 and f"#{n}" in r.json()["detail"]
    correr(prueba)
