"""Los pedidos de cambios que llegan por mail (0118). Ivan (20/12/2026): «si a Valentina le llega algo así,
o a quien le llegue algo así, lo sumen al tablero… que evalúen, recomienden, planifiquen y esperen el ok de
la persona… yo puedo aprobarlos por ambos medios».

Las reglas van sin base; el circuito entero, con una base Postgres (TEST_DATABASE_URL). Las direcciones y los
nombres son inventados.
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

# Lo que una consola interpretaría (revisión del 20/12/2026: estos valores terminan en el comando del plan).
INYECCIONES = ["a;b", "$(touch x)", "x'$(y)'", "{touch,y}", "`id`", "a|sh", "a b", "a\nb", "a&b", "a>b"]


def _fila(**mas):
    f = SimpleNamespace(id=3, lado="pedido", titulo="Rearmar una pantalla", detalle="", estado="anotado",
                        quien="Ana Admin", creado_at=None, actualizado_at=None, pedido_por_id=7,
                        agente="valentina", pantalla="/clientes-vip", plan="", pr="", respuesta="",
                        correo_id="abc-123", correo_casilla="valentina@buzon.test")
    for k, v in mas.items():
        setattr(f, k, v)
    return f


def _cuenta(*permisos, clave_fija=False, super_=False, uid=165):
    return SimpleNamespace(id=uid, full_name="Cuenta", permissions=list(permisos), is_superuser=super_,
                           clave_fija=clave_fija, es_externo=False, mundos=["tienda_inglesa"],
                           calendario_alcance="todo", is_active=True)


AGENTE = _cuenta("escuadron.contar", "clientes_vip.view", clave_fija=True)


def test_solo_la_cuenta_de_agente_es_cuenta_de_agente():
    assert ep.es_cuenta_de_agente(AGENTE)
    # escuadron.contar solo no alcanza: personas admin también lo tienen, y el superadmin pasa cualquier permiso.
    assert not ep.es_cuenta_de_agente(_cuenta("escuadron.contar", "platform.admin"))
    assert not ep.es_cuenta_de_agente(_cuenta("escuadron.contar", "platform.admin", clave_fija=True))  # otra herramienta, admin
    assert not ep.es_cuenta_de_agente(_cuenta(clave_fija=True, super_=True))
    assert not ep.es_cuenta_de_agente(_cuenta("clientes_vip.view", clave_fija=True))  # sin escuadron.contar
    assert not ep.es_cuenta_de_agente(None)


def test_la_tarjeta_dice_si_llego_por_mail_y_el_hilo_lo_ven_el_equipo_y_la_cuenta_de_agente():
    j = ep.como_json(_fila(), True)
    assert j["llego_por_correo"] and j["correo_id"] == "abc-123" and j["correo_casilla"] == "valentina@buzon.test"
    # Quien no es del equipo (un local con la oficina) no ve las casillas de recepción.
    j = ep.como_json(_fila(), False, _cuenta("escuadron.oficina"))
    assert j["llego_por_correo"] and j["correo_id"] is None and j["correo_casilla"] is None and j["quien"] is None
    # La cuenta de agente sí, aunque no cuente como equipo: la necesita para mandar el plan en el hilo.
    j = ep.como_json(_fila(), False, AGENTE)
    assert j["correo_id"] == "abc-123" and j["correo_casilla"] == "valentina@buzon.test"
    # Los del chat (sin mail) siguen igual.
    j = ep.como_json(_fila(correo_id=None, correo_casilla=None), True)
    assert not j["llego_por_correo"] and j["correo_id"] is None and j["quien"] == "Ana Admin"


def test_el_mail_se_compara_sin_mayusculas_ni_espacios():
    assert ep._correo("  Ana.Prueba@Ejemplo.Test ") == "ana.prueba@ejemplo.test"
    assert ep._correo(None) == ""
    # Lo que no es un mail ni se busca.
    assert asyncio.run(ep.usuario_por_correo(None, "sin arroba")) is None
    assert asyncio.run(ep.usuario_por_correo(None, "a@b@c")) is None


def test_el_id_del_mail_y_la_casilla_no_dejan_pasar_nada_que_una_consola_interprete():
    assert ep.validar_correo_id(" 4ef2a1c0-9b7d-4c1e-8f00-1a2b3c4d5e6f ") == "4ef2a1c0-9b7d-4c1e-8f00-1a2b3c4d5e6f"
    assert ep.validar_casilla(" Valentina@Buzon.Ejemplo.Test ") == "valentina@buzon.ejemplo.test"
    assert ep.validar_casilla("equipo+vip@sub.ejemplo.test") == "equipo+vip@sub.ejemplo.test"
    for malo in INYECCIONES + ["", "x" * 101]:
        with pytest.raises(ValueError):
            ep.validar_correo_id(malo)
    for malo in [f"v@x.test{i}" for i in INYECCIONES] + ["", "sin-arroba", "a@b", "a@@b.test", "<a@b.test>",
                                                       "v@x.test$(id)", "v@x.test|sh"]:
        with pytest.raises(ValueError):
            ep.validar_casilla(malo)


def test_sin_el_id_del_mail_no_se_anota():
    with pytest.raises(ValueError, match="falta el id del mail"):
        asyncio.run(ep.pedir_cambio_por_correo(None, "valentina", "ana@ejemplo.test", "Algo", "Algo más",
                                               correo_id="  ", casilla="v@buzon.test"))
    with pytest.raises(ValueError):
        asyncio.run(ep.pedir_cambio_por_correo(None, "valentina", "ana@ejemplo.test", "Algo", "Algo más",
                                               correo_id="a;b", casilla="v@buzon.test"))


def test_la_0118_engancha_despues_de_la_0117_y_no_deja_dos_pedidos_del_mismo_mail():
    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0118_pedidos_por_mail.py"
    spec = importlib.util.spec_from_file_location("m0118", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert (m.revision, m.down_revision) == ("0118", "0117")
    texto = ruta.read_text(encoding="utf-8")
    assert "unique=True" in texto and "correo_id IS NOT NULL" in texto
    # El modelo declara el mismo índice (así un autogenerate no lo quiere borrar).
    from app.models.pizarra_escuadron import PizarraEscuadron
    indices = {i.name: i for i in PizarraEscuadron.__table__.indexes}
    assert indices["ix_pizarra_correo_id"].unique


def test_solo_la_cuenta_de_agente_anota_y_responde_por_mail(monkeypatch):
    """Lo que llega por mail lo anota la cuenta de agente, que es la que lee el correo y mira que venga
    verificado, y actúa a nombre de quien escribió. Ni una persona admin con escuadron.contar, ni el
    superadmin, ni otra herramienta admin con clave fija pueden anotar o aprobar a nombre de otra persona."""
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
        if de == "comun@ejemplo.test":
            raise PermissionError(ep.NO_PUEDE_PEDIR_POR_CORREO)
        return _fila(correo_id=correo_id, correo_casilla=casilla), True

    async def responder(_db, fila_id, de, ok, comentario):
        llamadas.append(("responder", fila_id, de, ok, comentario))
        return _fila(estado="aprobado" if ok else "anotado")

    async def cambiar(_db, fila_id, **campos):
        llamadas.append(("cambiar", fila_id, tuple(sorted(campos))))
        return _fila()

    async def vincular(_db, fila_id, de, correo_id, casilla):
        llamadas.append(("vincular", fila_id, de, correo_id, casilla))
        if de == "otra@ejemplo.test":
            raise PermissionError(ep.NO_ES_DE_QUIEN_PIDIO)
        return _fila(correo_id=correo_id, correo_casilla=casilla)

    monkeypatch.setattr(rutas.escuadron_pizarra, "pedir_cambio_por_correo", anotar)
    monkeypatch.setattr(rutas.escuadron_pizarra, "responder_plan_por_correo", responder)
    monkeypatch.setattr(rutas.escuadron_pizarra, "cambiar", cambiar)
    monkeypatch.setattr(rutas.escuadron_pizarra, "vincular_correo", vincular)
    monkeypatch.setattr(rutas.escuadron_archivo, "ve_correos", lambda _u: False)
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    c = TestClient(app)
    pre = rutas.router.prefix

    pedido = {"agente": "valentina", "de": "ana@ejemplo.test", "titulo": "Rearmar una pantalla",
              "que_pide": "Tres preguntas y un detalle", "correo_id": "abc-123", "casilla": "valentina@buzon.test"}
    respuesta = {"de": "ana@ejemplo.test", "ok": True}
    vincular = {"de": "ana@ejemplo.test", "correo_id": "abc-123", "casilla": "valentina@buzon.test"}
    otras = [
        _cuenta("escuadron.oficina"),
        _cuenta("platform.admin", "escuadron.oficina"),
        _cuenta("platform.admin", "escuadron.oficina", "escuadron.contar"),          # persona admin con contar
        _cuenta("platform.admin", "escuadron.contar", clave_fija=True),              # otra herramienta, admin
        _cuenta("escuadron.oficina", super_=True),                                   # superadmin: pasa permisos
    ]
    for u in otras:
        estado["usuario"] = u
        assert c.post(f"{pre}/pizarra/pedidos-por-correo", json=pedido).status_code == 403, u.permissions
        assert c.post(f"{pre}/pizarra/3/respuesta-por-correo", json=respuesta).status_code == 403, u.permissions
        assert c.post(f"{pre}/pizarra/3/vincular-correo", json=vincular).status_code == 403, u.permissions
    assert not [x for x in llamadas if isinstance(x, tuple)]
    # El PATCH de la pizarra ya no engancha mails: lo que mande de eso se ignora.
    estado["usuario"] = _cuenta("platform.admin", "escuadron.oficina")
    r = c.patch(f"{pre}/pizarra/3", json={"titulo": "Otro", "correo_id": "abc-123", "correo_casilla": "v@x.test"})
    assert r.status_code == 200 and ("cambiar", 3, ("titulo",)) in llamadas

    estado["usuario"] = AGENTE
    r = c.post(f"{pre}/pizarra/pedidos-por-correo", json=pedido)
    assert r.status_code == 201, r.text
    assert r.json()["nuevo"] is True and r.json()["correo_id"] == "abc-123"
    assert ("anotar", "valentina", "ana@ejemplo.test", "abc-123", "valentina@buzon.test") in llamadas
    # Nada que una consola interprete: 422 antes de llegar al servicio.
    antes = len(llamadas)
    for malo in INYECCIONES:
        assert c.post(f"{pre}/pizarra/pedidos-por-correo", json={**pedido, "correo_id": malo}).status_code == 422, malo
        assert c.post(f"{pre}/pizarra/pedidos-por-correo",
                      json={**pedido, "casilla": f"v@x.test{malo}"}).status_code == 422, malo
        assert c.post(f"{pre}/pizarra/3/vincular-correo", json={**vincular, "correo_id": malo}).status_code == 422
        assert c.post(f"{pre}/pizarra/3/vincular-correo",
                      json={**vincular, "casilla": f"v@x.test{malo}"}).status_code == 422, malo
    assert len(llamadas) == antes
    # Enganchar el mail: solo si lo escribió quien pidió el pedido o un admin (lo mira el servicio).
    r = c.post(f"{pre}/pizarra/3/vincular-correo", json=vincular)
    assert r.status_code == 200 and ("vincular", 3, "ana@ejemplo.test", "abc-123", "valentina@buzon.test") in llamadas
    r = c.post(f"{pre}/pizarra/3/vincular-correo", json={**vincular, "de": "otra@ejemplo.test"})
    assert r.status_code == 403 and "quien pidió" in r.json()["detail"]
    # Un agente que no existe, 422; quien no puede pedir cambios, 403 con qué hacer.
    assert c.post(f"{pre}/pizarra/pedidos-por-correo", json={**pedido, "agente": "don_tino"}).status_code == 422
    r = c.post(f"{pre}/pizarra/pedidos-por-correo", json={**pedido, "de": "comun@ejemplo.test"})
    assert r.status_code == 403 and "no tiene el permiso" in r.json()["detail"]
    r = c.post(f"{pre}/pizarra/3/respuesta-por-correo", json={**respuesta, "ok": False, "comentario": "Más corto"})
    assert r.status_code == 200 and r.json()["estado"] == "anotado"
    assert ("responder", 3, "ana@ejemplo.test", False, "Más corto") in llamadas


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
        agente_u = await _persona(d, "Valentina Agente", permisos=("escuadron.contar",))
        async with d.Sesion() as s:
            (await s.get(User, ivan_u.id)).is_superuser = True
            (await s.get(User, agente_u.id)).clave_fija = True  # la cuenta de agente de las rutinas
            await s.commit()
        monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", ivan_u.id)
        emi_u = await _persona(d, "Ana Admin", permisos=("escuadron.oficina", "platform.admin"))
        comun_u = await _persona(d, "Pepe Comun", permisos=("escuadron.oficina",))
        agente = Cliente(d.http, agente_u)
        emi = Cliente(d.http, emi_u)
        casilla = "valentina@buzon.test"
        pedido = {"agente": "valentina", "de": "  " + emi_u.email.upper(), "titulo": "Rearmar una pantalla",
                  "que_pide": "Ordenarla en tres preguntas", "por_que": "Para el gerente", "pantalla": "/clientes-vip",
                  "correo_id": "mail-1", "casilla": casilla}
        # La rutina lo anota: queda a nombre de quien escribió (el mail sin mayúsculas ni espacios).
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
        # Quien no es admin ni tiene el permiso, o no tiene cuenta, no pide cambios por mail.
        r = await agente.post("/escuadron/pizarra/pedidos-por-correo", json={**pedido, "de": comun_u.email,
                                                                               "correo_id": "mail-2"})
        assert r.status_code == 403 and "no tiene el permiso" in r.json()["detail"]
        assert "lo da un admin en Administración" in r.json()["detail"]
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
        # Un pedido del chat: su plan no se aprueba por mail (se aprueba en la pizarra).
        async with d.Sesion() as s:
            otro = await ep.pedir_cambio(s, "valentina", await s.get(User, emi_u.id), "Un filtro", "Por sucursal")
            await s.commit()
            otro_id = otro.id
        await agente.patch(f"/escuadron/pizarra/{otro_id}", json={"plan": "1. Un filtro", "estado": "plan_listo"})
        r = await agente.post(f"/escuadron/pizarra/{otro_id}/respuesta-por-correo", json={"de": emi_u.email, "ok": True})
        assert r.status_code == 403 and "no llegó por mail" in r.json()["detail"]
        # Si después llega también por mail, se le engancha el hilo: solo la cuenta de agente, y solo si el mail
        # es de quien lo pidió o de un admin; un mail, un pedido; y un hilo enganchado no se pisa con otro.
        url_v = f"/escuadron/pizarra/{otro_id}/vincular-correo"
        vincular = {"de": emi_u.email, "correo_id": "mail-9", "casilla": casilla}
        assert (await emi.post(url_v, json=vincular)).status_code == 403
        r = await agente.post(url_v, json={**vincular, "de": comun_u.email})
        assert r.status_code == 403 and "quien pidió" in r.json()["detail"]
        r = await agente.post(url_v, json={**vincular, "correo_id": "mail-1"})
        assert r.status_code == 422 and f"#{n}" in r.json()["detail"]  # ese mail ya es otro pedido
        r = await agente.post(url_v, json=vincular)
        assert r.status_code == 200 and r.json()["correo_id"] == "mail-9"
        r = await agente.post(url_v, json={**vincular, "correo_id": "mail-8"})
        assert r.status_code == 422 and "otro mail" in r.json()["detail"]
        r = await agente.post(url_v, json=vincular)  # el mismo, otra vez: no pasa nada
        assert r.status_code == 200
        # El PATCH ya no engancha mails (se ignora).
        await agente.patch(f"/escuadron/pizarra/{otro_id}", json={"correo_id": "mail-7", "correo_casilla": casilla})
        async with d.Sesion() as s:
            assert (await s.get(PizarraEscuadron, otro_id)).correo_id == "mail-9"
        # La oficina ve que llegó por mail, pero las casillas solo el equipo y la cuenta de agente.
        lista = (await agente.get("/escuadron/pizarra")).json()["pedido"]
        suyo = next(x for x in lista if x["id"] == n)
        assert suyo["llego_por_correo"] and suyo["correo_casilla"] == casilla
    correr(prueba)
