"""Los pedidos de cambios (Ivan, 15/12/2026): alguien habilitado (un admin o, desde la 0119, quien tiene
escuadron.pedir: desde el 21/12/2026 alcanza solo) le pide algo a un agente en cualquiera de sus chats, el Escuadrón arma el plan, quien lo pidió lo aprueba, lo
construyen (de día o a la noche) e Ivan decide en la pizarra (0116, 0117). El permiso, la lista de la oficina y
la 0119, en test_permiso_pedir.py.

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


def test_pide_cambios_un_admin_o_quien_tiene_el_permiso():
    assert ep.es_admin(EMI) and ep.es_admin(_usuario(1, super_=True)) and not ep.es_admin(COMUN)
    assert agentes.puede_pedir_cambios(EMI) and not agentes.puede_pedir_cambios(COMUN)
    assert not agentes.puede_pedir_cambios(None)
    carolina = _usuario(10, "calendario.view", "escuadron.oficina", "escuadron.pedir", nombre="Carolina")
    assert agentes.puede_pedir_cambios(carolina) and not ep.es_admin(carolina)
    # El permiso alcanza solo, sin la oficina (21/12/2026).
    sole = _usuario(11, "calendario.view", "escuadron.pedir", nombre="Sole")
    assert agentes.puede_pedir_cambios(sole) and agentes.instruccion_de_cambios(sole) == agentes.INSTRUCCION_PUEDE_PEDIR
    assert agentes.instruccion_de_cambios(EMI) == agentes.INSTRUCCION_PUEDE_PEDIR
    assert agentes.instruccion_de_cambios(carolina) == agentes.INSTRUCCION_PUEDE_PEDIR
    assert agentes.instruccion_de_cambios(COMUN) == agentes.INSTRUCCION_NO_PUEDE_PEDIR
    # Al que no puede, ni se le ofrece la herramienta: y si igual llegara, no anota nada y dice qué hace falta.
    r = asyncio.run(agentes.pedir_cambio(None, "valentina", COMUN, {"titulo": "Algo", "que_pide": "Algo más"}))
    assert r == ep.NO_PUEDE_PEDIR and "lo da un admin en Administración" in r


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
    # Si lo pidió quien mira (22/12/2026): el otro admin lo puede aprobar, pero no es suyo (espera a quien lo pidió).
    assert j["es_tuyo"]
    del_otro = ep.como_json(_fila(), True, OTRO_ADMIN)
    assert del_otro["puede_responder"] and not del_otro["es_tuyo"]
    assert not ep.como_json(_fila(), True, None)["es_tuyo"]
    assert not ep.como_json(_fila(pedido_por_id=None), True, _usuario(None))["es_tuyo"]   # lo del plan grande: de nadie


def test_el_agente_va_con_su_nombre_de_verdad(monkeypatch):
    """La revisión del 21/12/2026: el aviso a Ivan decía «le pidió un cambio a Tomas» y la tarjeta «Se lo pidieron a
    Tomas» (capitalize() de la clave). Va el nombre de escuadron.POR_CLAVE, con su tilde, en el aviso y en el JSON
    (agente_nombre, el que muestra la tarjeta)."""
    nombres = {"sofia": "Sofía", "lucia": "Lucía", "tomas": "Tomás", "martina": "Martina", "valentina": "Valentina",
               "ramiro": "Ramiro", "bruno": "Bruno", "clara": "Clara"}
    for clave, nombre in nombres.items():
        assert ep.nombre_del_agente(clave) == nombre, clave
        fila = SimpleNamespace(**{**vars(_fila()), "agente": clave})
        j = ep.como_json(fila, False, COMUN)
        assert j["agente"] == clave and j["agente_nombre"] == nombre, clave
    # Una clave que no es de los ocho, con mayúscula; sin agente (lo anotado a mano), nada.
    assert ep.nombre_del_agente("otro") == "Otro"
    assert ep.nombre_del_agente(None) is None and ep.nombre_del_agente("") is None
    assert ep.como_json(SimpleNamespace(**{**vars(_fila()), "agente": None}), True, EMI)["agente_nombre"] is None

    anotados, avisos = [], []

    async def anotar(db, lado, titulo, detalle="", quien=None, estado="anotado"):
        fila = SimpleNamespace(id=41, lado=lado, titulo=titulo, detalle=detalle, quien=quien, estado=estado)
        anotados.append(fila)
        return fila

    async def avisar(_db, mensaje, fila_id, salvo=None):
        avisos.append(mensaje)

    class _Base:
        async def flush(self):
            pass

    monkeypatch.setattr(ep, "anotar", anotar)
    monkeypatch.setattr(ep, "_avisar_a_los_superadmin", avisar)
    for clave in ("tomas", "sofia"):
        asyncio.run(ep.pedir_cambio(_Base(), clave, EMI, "Un filtro por marca", "Filtrar por marca"))
    assert avisos == ["Emi Admin le pidió un cambio a Tomás: «Un filtro por marca». El Escuadrón arma el plan.",
                      "Emi Admin le pidió un cambio a Sofía: «Un filtro por marca». El Escuadrón arma el plan."]
    assert [f.agente for f in anotados] == ["tomas", "sofia"]


def test_la_herramienta_pide_titulo_y_que():
    r = asyncio.run(agentes.pedir_cambio(None, "valentina", EMI, {"titulo": "", "que_pide": "x"}))
    assert r.startswith("Falta el título")
    assert agentes.HERRAMIENTA_PEDIR_CAMBIO["input_schema"]["required"] == ["titulo", "que_pide"]


def test_cada_paso_le_avisa_a_quien_lo_pidio():
    assert set(ep._PASOS) == {"plan_listo", "en_curso", "para_ivan", "hecho", "descartado"}
    assert "aprobarlo" not in ep._PASOS["plan_listo"] and "decí si te parece bien" in ep._PASOS["plan_listo"]
    assert "Ivan lo revisa" in ep._PASOS["para_ivan"]


# ---------------------------------------------------------------------------
# La decisión de Ivan (0117): «tendría que haber un lugar para que yo dé el ok o no»
# ---------------------------------------------------------------------------

IVAN = _usuario(1, super_=True, nombre="Ivan Casavieja")
AGENTE_SUPER = _usuario(120, super_=True, nombre="Agente Claude")


def _hecho(estado="para_ivan", pr="https://github.com/IvanCasaviejaTI/marketingTienda/pull/207", **mas):
    f = _fila(estado)
    f.pr = pr
    f.decision = mas.get("decision")
    f.decision_por_id = mas.get("decision_por_id")
    f.decision_at = None
    f.decision_hecha_at = mas.get("decision_hecha_at")
    f.decision_nota = mas.get("decision_nota", "")
    return f


def test_solo_ivan_decide_y_solo_con_el_cambio_hecho(monkeypatch):
    monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", 1)
    assert ep.es_quien_publica(IVAN)
    # Los agentes también son superadmin: por eso va por id.
    assert not ep.es_quien_publica(AGENTE_SUPER) and not ep.es_quien_publica(EMI)
    assert not ep.es_quien_publica(_usuario(1, nombre="Ivan sin super"))
    assert ep.puede_decidir(_hecho(), IVAN) and not ep.puede_decidir(_hecho(), AGENTE_SUPER)
    assert not ep.puede_decidir(_hecho(pr=""), IVAN)                 # sin el PR no hay qué decidir
    for estado in ("anotado", "plan_listo", "aprobado", "en_curso", "hecho", "descartado"):
        assert not ep.puede_decidir(_hecho(estado), IVAN), estado
    j = ep.como_json(_hecho(decision="a_produccion", decision_por_id=1), True, IVAN)
    assert j["puede_decidir"] and j["decision"] == "a_produccion" and j["decision_pendiente"]
    j = ep.como_json(_hecho(decision="a_pruebas", decision_hecha_at=1, decision_nota="Está en pruebas"), True, EMI)
    assert not j["puede_decidir"] and not j["decision_pendiente"] and j["decision_nota"] == "Está en pruebas"


class _Base:
    """Lo justo de una sesión para decidir y contar qué pasó, sin Postgres."""

    def __init__(self, fila):
        self.fila, self.avisos = fila, []

    async def get(self, modelo, _id, **_opciones):
        # La tarjeta se pide trabada (with_for_update, populate_existing): acá da igual.
        return self.fila if modelo.__name__ == "PizarraEscuadron" else SimpleNamespace(id=_id)

    def add(self, x):
        if hasattr(x, "mensaje"):  # los avisos; el AuditLog de un PR que se reemplaza no
            self.avisos.append((x.user_id, x.mensaje))

    async def flush(self):
        pass

    async def refresh(self, _x):
        pass


def test_ivan_decide_y_el_escuadron_cuenta_que_paso(monkeypatch):
    monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", 1)
    db = _Base(_hecho())
    with pytest.raises(PermissionError):
        asyncio.run(ep.decidir(db, 1, AGENTE_SUPER, "a_produccion"))
    with pytest.raises(ValueError):
        asyncio.run(ep.decidir(db, 1, IVAN, "publicar"))
    f = asyncio.run(ep.decidir(db, 1, IVAN, "a_pruebas"))
    assert f.decision == "a_pruebas" and f.decision_por_id == 1 and f.decision_hecha_at is None
    assert db.avisos == [(7, "Ivan decidió «A pruebas» para tu pedido «Un filtro por sucursal».")]
    # La sube a pruebas: queda «para_ivan» (después decide A producción o No) y a Ivan le llega la nota.
    db.avisos.clear()
    asyncio.run(ep.cambiar(db, 1, decision_resultado="hecha",
                           decision_nota="Está en pruebas: https://core-tienda-pruebas.vercel.app"))
    assert f.decision_hecha_at is not None and f.estado == "para_ivan" and ep.puede_decidir(f, IVAN)
    assert db.avisos == [(1, "«Un filtro por sucursal»: Está en pruebas: https://core-tienda-pruebas.vercel.app")]
    # A producción, pero las pruebas están en rojo: no se pudo, la decisión se borra y los botones vuelven.
    asyncio.run(ep.decidir(db, 1, IVAN, "a_produccion"))
    db.avisos.clear()
    asyncio.run(ep.cambiar(db, 1, decision_resultado="no_se_pudo", decision_nota="No se publicó: hay pruebas en rojo."))
    assert f.decision is None and f.decision_nota == "No se publicó: hay pruebas en rojo." and ep.puede_decidir(f, IVAN)
    assert db.avisos == [(1, "«Un filtro por sucursal»: No se publicó: hay pruebas en rojo.")]
    # A producción y sale: a Ivan la nota; a quien lo pidió, que está publicado.
    asyncio.run(ep.decidir(db, 1, IVAN, "a_produccion"))
    db.avisos.clear()
    asyncio.run(ep.cambiar(db, 1, decision_resultado="hecha", estado="hecho",
                           decision_nota="Publicado: ya está en la plataforma."))
    assert f.estado == "hecho" and not ep.puede_decidir(f, IVAN)
    assert sorted(db.avisos) == [(1, "«Un filtro por sucursal»: Publicado: ya está en la plataforma."),
                                 (7, "Tu pedido «Un filtro por sucursal» ya está publicado.")]
    # Sin una decisión, no hay resultado que contar.
    with pytest.raises(ValueError):
        asyncio.run(ep.cambiar(_Base(_hecho()), 1, decision_resultado="hecha"))


def test_cuando_esta_hecho_a_ivan_le_llega_para_decidir(monkeypatch):
    monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", 1)
    db = _Base(_hecho("en_curso"))
    asyncio.run(ep.cambiar(db, 1, estado="para_ivan"))
    assert sorted(db.avisos) == [
        (1, "«Un filtro por sucursal» está hecho y espera tu decisión: en la pizarra de la oficina, A pruebas, "
            "A producción o No."),
        (7, "Tu pedido «Un filtro por sucursal» está hecho: ahora Ivan lo revisa y decide si va a pruebas o a "
            "producción."),
    ]
    # Si lo pidió Ivan, le llega una sola vez.
    f = _hecho("en_curso")
    f.pedido_por_id = 1
    db = _Base(f)
    asyncio.run(ep.cambiar(db, 1, estado="para_ivan"))
    assert [u for u, _ in db.avisos] == [1]


def _decidido(decision="a_produccion", **mas):
    from datetime import datetime, timezone
    f = _hecho(decision=decision, decision_por_id=1, **mas)
    f.decision_at = datetime(2026, 12, 21, 15, 58, 0, 123456, tzinfo=timezone.utc)
    return f


def test_lo_que_cuenta_el_escuadron_es_de_la_decision_vigente(monkeypatch):
    """La revisión del 21/12/2026: Ivan pasa de «A pruebas» a «A producción» mientras el publicador arma pruebas, y
    el publicador marcaba la nueva como hecha (con la nota de pruebas) sin publicar. Ahora manda el decision_at de
    la que hizo: si ya no es la vigente (o ya estaba contada), no se marca nada."""
    from datetime import datetime, timezone
    monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", 1)
    f = _decidido()
    db = _Base(f)
    vieja = datetime(2026, 12, 21, 15, 50, tzinfo=timezone.utc)
    for resultado in ("hecha", "no_se_pudo"):
        with pytest.raises(ep.DecisionCambiada):
            asyncio.run(ep.cambiar(db, 1, decision_resultado=resultado, decision_nota="Está en pruebas", decision_at=vieja))
        assert f.decision == "a_produccion" and f.decision_hecha_at is None and f.decision_nota == "" and db.avisos == []
    # La vigente, como la trae la pizarra (texto ISO) o ya leída (fecha): se marca.
    asyncio.run(ep.cambiar(db, 1, decision_resultado="hecha", estado="hecho", decision_nota="Publicado.",
                           decision_at="2026-12-21T15:58:00.123456+00:00"))
    assert f.decision_hecha_at is not None and f.estado == "hecho"
    # Ya contada: otra vuelta (o la corrida a mano) no la vuelve a marcar.
    with pytest.raises(ep.DecisionCambiada):
        asyncio.run(ep.cambiar(db, 1, decision_resultado="hecha", decision_nota="Ya estaba publicado.",
                               decision_at=f.decision_at))
    assert f.decision_nota == "Publicado."
    # Borrada por «no se pudo»: tampoco.
    f2 = _decidido()
    asyncio.run(ep.cambiar(_Base(f2), 1, decision_resultado="no_se_pudo", decision_nota="Rojo.", decision_at=f2.decision_at))
    with pytest.raises(ep.DecisionCambiada):
        asyncio.run(ep.cambiar(_Base(f2), 1, decision_resultado="no_se_pudo", decision_nota="Rojo.",
                               decision_at="2026-12-21T15:58:00.123456Z"))
    # Sin decision_at (como antes, a mano), igual que siempre.
    f3 = _decidido()
    asyncio.run(ep.cambiar(_Base(f3), 1, decision_resultado="hecha", decision_nota="Listo."))
    assert f3.decision_hecha_at is not None


def test_la_decision_pendiente_queda_sin_efecto_si_cambia_el_pr_o_vuelve_a_construirse(monkeypatch):
    """La revisión del 21/12/2026: la tarjeta pasaba a otro PR (pedidos.py estado N para_ivan --pr …/pull/99) con la
    decisión pendiente, y el publicador publicaba el 99, que Ivan nunca decidió."""
    monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", 1)
    # El mismo PR (la rutina lo vuelve a poner): la decisión sigue.
    f = _decidido()
    db = _Base(f)
    asyncio.run(ep.cambiar(db, 1, estado="para_ivan", pr=f.pr))
    assert f.decision == "a_produccion" and f.decision_at is not None and db.avisos == []
    # Otro PR: queda sin efecto, vuelven los botones con el porqué y a Ivan le llega a la campanita.
    asyncio.run(ep.cambiar(db, 1, estado="para_ivan", pr="https://github.com/IvanCasaviejaTI/marketingTienda/pull/99"))
    assert f.decision is None and f.decision_at is None and f.pr.endswith("/pull/99")
    assert f.decision_nota.startswith("Tu decisión «A producción» quedó sin efecto")
    assert ep.puede_decidir(f, IVAN) and not ep.como_json(f, True, IVAN)["decision_pendiente"]
    assert db.avisos == [(1, f"«Un filtro por sucursal»: {f.decision_nota}")]
    # Sale de «para_ivan» (vuelve a construirse): también.
    f = _decidido("a_pruebas")
    asyncio.run(ep.cambiar(_Base(f), 1, estado="en_curso"))
    assert f.decision is None and f.estado == "en_curso" and "«A pruebas» quedó sin efecto" in f.decision_nota
    # Una decisión ya hecha (está en pruebas) no se toca; y la que el Escuadrón cuenta al hacerla, tampoco.
    from datetime import datetime, timezone
    f = _decidido("a_pruebas", decision_hecha_at=datetime.now(timezone.utc), decision_nota="Está en pruebas")
    asyncio.run(ep.cambiar(_Base(f), 1, pr="https://github.com/IvanCasaviejaTI/marketingTienda/pull/98"))
    assert f.decision == "a_pruebas" and f.decision_nota == "Está en pruebas"
    f = _decidido()
    asyncio.run(ep.cambiar(_Base(f), 1, decision_resultado="hecha", estado="hecho", decision_nota="Publicado.",
                           decision_at=f.decision_at))
    assert f.decision == "a_produccion" and f.decision_nota == "Publicado." and f.estado == "hecho"


def test_la_ruta_responde_409_si_la_decision_cambio(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user

    monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", 1)
    f = _decidido()

    class Base(_Base):
        async def commit(self):
            pass

    async def base():
        yield Base(f)

    monkeypatch.setattr(rutas.escuadron_archivo, "ve_correos", lambda _u: False)
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=165, full_name="Agente", permissions=["escuadron.contar"], is_superuser=False, es_externo=False,
        mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True, clave_fija=True)
    c = TestClient(app)
    url = f"{rutas.router.prefix}/pizarra/1"
    r = c.patch(url, json={"decision_resultado": "hecha", "decision_nota": "Está en pruebas",
                           "decision_at": "2026-12-21T15:50:00+00:00"})
    assert r.status_code == 409 and "cambió la decisión" in r.json()["detail"]
    assert f.decision_hecha_at is None
    r = c.patch(url, json={"decision_resultado": "hecha", "estado": "hecho", "decision_nota": "Publicado.",
                           "decision_at": f.decision_at.isoformat()})
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "hecho" and not r.json()["decision_pendiente"]


if URL:
    from app.models.notificacion import Notificacion
    from app.models.pizarra_escuadron import PizarraEscuadron
    from app.models.user import User
    from sqlalchemy import select
    from test_tablero_agencia_api import Cliente, _persona, correr


@_con_base
def test_el_circuito_de_un_pedido_de_cambio(monkeypatch):
    async def prueba(d):
        # Ivan: el que decide qué se publica (por id: los agentes también son superadmin).
        ivan_u = await _persona(d, "Ivan Decide", permisos=("escuadron.oficina",))
        agente_super_u = await _persona(d, "Agente Super", permisos=("escuadron.oficina",))
        async with d.Sesion() as s:
            for uid in (ivan_u.id, agente_super_u.id):
                (await s.get(User, uid)).is_superuser = True
            await s.commit()
        monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", ivan_u.id)
        ivan = Cliente(d.http, ivan_u)
        super_agente = Cliente(d.http, agente_super_u)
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
        # Hecho: a Ivan le llega para decidir, y decide él solo (0117).
        async with d.Sesion() as s:
            para_ivan = (await s.execute(select(Notificacion).where(
                Notificacion.user_id == ivan_u.id, Notificacion.origen_ref == str(pedido)))).scalars().all()
            assert any("espera tu decisión" in a.mensaje for a in para_ivan)
        url = f"/escuadron/pizarra/{pedido}/decision"
        assert (await emi.post(url, json={"decision": "a_produccion"})).status_code == 403
        assert (await super_agente.post(url, json={"decision": "a_produccion"})).status_code == 403
        assert (await ivan.post(url, json={"decision": "publicar"})).status_code == 422
        r = await ivan.post(url, json={"decision": "a_produccion"})
        assert r.status_code == 200, r.text
        assert r.json()["decision"] == "a_produccion" and r.json()["decision_pendiente"] and r.json()["puede_decidir"]
        # El Escuadrón lo publica y cuenta qué pasó.
        r = await agente.patch(f"/escuadron/pizarra/{pedido}", json={
            "decision_resultado": "hecha", "estado": "hecho", "decision_nota": "Publicado: ya está en la plataforma."})
        assert r.status_code == 200, r.text
        assert r.json()["estado"] == "hecho" and not r.json()["decision_pendiente"]
        assert (await ivan.post(url, json={"decision": "no"})).status_code == 403
        async with d.Sesion() as s:
            f = await s.get(PizarraEscuadron, pedido)
            assert f.decision_por_id == ivan_u.id and f.decision_hecha_at is not None
            mensajes = (await s.execute(select(Notificacion.mensaje).where(
                Notificacion.user_id == ivan_u.id, Notificacion.origen_ref == str(pedido)))).scalars().all()
            assert any("Publicado: ya está en la plataforma." in m for m in mensajes)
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


def test_la_cuenta_de_agente_lee_la_pizarra_que_escribe(monkeypatch):
    """La rutina de los pedidos entra con la cuenta de agente (escuadron.contar, sin la oficina): la
    pizarra la tiene que poder leer, no solo escribir (15/12/2026: «Permiso requerido: escuadron.oficina»)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user

    estado = {"usuario": None}

    async def base():
        yield SimpleNamespace()

    async def leer(_db, _ve, _usuario, solo_de=None):
        return {"pedido": [], "plan": []}

    monkeypatch.setattr(rutas.escuadron_pizarra, "leer", leer)
    monkeypatch.setattr(rutas.escuadron_archivo, "ve_correos", lambda _u: False)
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    c = TestClient(app)

    def usuario(*permisos):
        return SimpleNamespace(id=165, full_name="Valentina", permissions=list(permisos), is_superuser=False,
                               es_externo=False, mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True)

    for permisos, codigo in ((("escuadron.contar", "clientes_vip.view"), 200), (("escuadron.oficina",), 200),
                             (("calendario.view",), 403)):
        estado["usuario"] = usuario(*permisos)
        assert c.get(f"{rutas.router.prefix}/pizarra").status_code == codigo, permisos
