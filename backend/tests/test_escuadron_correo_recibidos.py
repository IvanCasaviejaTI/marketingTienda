"""El «buzón de entrada» del Escuadrón (22/12/2026): GET /escuadron/correo/recibidos, POST
/escuadron/correo/recibidos/leer y GET /escuadron/correo/recibidos/{id}.

Ivan: «¿no podemos hacer todo por Gmail? Prescindir de Resend». Las rutinas leen la casilla de Gmail del Escuadrón por
estas rutas (la plataforma la lee por IMAP: app/services/correo_gmail.py). Se fija:

- que son solo de la cuenta de agente de las rutinas (sin sesión 401; una persona con escuadron.contar, un admin o el
  superadmin, 403), la misma regla que /escuadron/correo/enviar;
- las validaciones (un id de Resend da 422 con «contestá el mail nuevo», un id raro 422, `desde` del futuro o de hace
  más de 400 días, el límite, hasta 10 ids) y los 404, 502 y 503;
- con la base (TEST_DATABASE_URL) y el Gmail de mentira: de lo propio vuelve solo lo que salió por
  /escuadron/correo/enviar (su Message-ID en el AuditLog), nunca un «Recuperá tu contraseña».

Las direcciones son inventadas.
"""
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services import correo_gmail as cg
from app.services import decision_por_correo as dpc

from imap_de_mentira import CASILLA, CLAVE, Gmail, mail_de_gmail

URL = os.environ.get("TEST_DATABASE_URL")
RAIZ_RUTA = "/escuadron/correo/recibidos"
AHORA = datetime.now(timezone.utc)


def _cuenta(*permisos, clave_fija=False, super_=False, uid=165):
    return SimpleNamespace(id=uid, full_name="Cuenta", permissions=list(permisos), is_superuser=super_,
                           clave_fija=clave_fija, es_externo=False, mundos=["tienda_inglesa"],
                           calendario_alcance="todo", is_active=True)


AGENTE = _cuenta("escuadron.contar", "clientes_vip.view", clave_fija=True)


class _Resultado:
    def scalars(self):
        return self

    def all(self):
        return []


class _Sesion(SimpleNamespace):
    """Una base de mentira: el AuditLog está vacío (nada salió por /correo/enviar)."""

    async def commit(self):
        pass

    async def rollback(self):
        pass

    async def execute(self, *_a, **_k):
        return _Resultado()


@pytest.fixture
def api(monkeypatch):
    """La ruta de verdad, con la lectura de la casilla simulada (lo que devolvería correo_gmail)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    monkeypatch.setattr(limiter, "enabled", False)
    estado = SimpleNamespace(usuario=AGENTE, llamadas=[], error=None)

    async def listar(desde, propios=False, limite=200, es_del_escuadron=None):
        estado.llamadas.append(("listar", desde, propios, limite))
        estado.filtro = es_del_escuadron
        if estado.error:
            raise estado.error
        return {"casilla": CASILLA, "desde": desde.isoformat(), "hay_mas": False, "spam_de_confianza": 0,
                "mails": [{"id": "gm-1", "tipo": "recibido", "message_id": "<a@x.test>"}]}

    async def abrir(ids, propios=False):
        estado.llamadas.append(("abrir", ids, propios))
        if estado.error:
            raise estado.error
        return [{"id": i, "tipo": "recibido", "texto": "hola"} for i in ids if i != "gm-404"], \
            [i for i in ids if i == "gm-404"]

    monkeypatch.setattr(rutas.correo_gmail, "listar", listar)
    monkeypatch.setattr(rutas.correo_gmail, "abrir", abrir)

    async def base():
        yield _Sesion()

    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado.usuario
    estado.c = TestClient(app)
    estado.app = app
    estado.get_current_user = get_current_user
    return estado


def _las_tres(c):
    desde = (AHORA - timedelta(days=1)).isoformat()
    return [c.get(RAIZ_RUTA, params={"desde": desde}), c.post(f"{RAIZ_RUTA}/leer", json={"ids": ["gm-1"]}),
            c.get(f"{RAIZ_RUTA}/gm-1")]


def test_solo_la_cuenta_de_agente_lee_la_casilla(api):
    for u in (_cuenta("escuadron.oficina"), _cuenta("platform.admin", "escuadron.oficina", "escuadron.contar"),
              _cuenta("escuadron.contar"), _cuenta("platform.admin", "escuadron.contar", clave_fija=True),
              _cuenta("escuadron.contar", "escuadron.oficina", super_=True, clave_fija=True)):
        api.usuario = u
        assert [r.status_code for r in _las_tres(api.c)] == [403, 403, 403], u.permissions
    assert api.llamadas == []
    api.usuario = AGENTE
    r_lista, r_leer, r_uno = _las_tres(api.c)
    assert r_lista.status_code == 200 and r_lista.json()["casilla"] == CASILLA
    assert r_leer.status_code == 200 and r_leer.json() == {
        "mails": [{"id": "gm-1", "tipo": "recibido", "texto": "hola", "responde_al_escuadron": False}], "no_estan": []}
    assert r_uno.status_code == 200 and r_uno.json()["id"] == "gm-1"
    # Sin sesión: 401 (sin el atajo de la cuenta).
    api.app.dependency_overrides.pop(api.get_current_user)
    assert [r.status_code for r in _las_tres(api.c)] == [401, 401, 401]


def test_las_validaciones(api):
    c = api.c
    uuid = "4ef2a1c0-9b7d-4c1e-8a2b-1234567890ab"
    r = c.get(f"{RAIZ_RUTA}/{uuid}")
    assert r.status_code == 422 and "Resend" in r.json()["detail"] and "mail nuevo" in r.json()["detail"]
    r = c.post(f"{RAIZ_RUTA}/leer", json={"ids": ["gm-1", uuid]})
    assert r.status_code == 422 and "Resend" in r.json()["detail"]
    for malo in ("m-1", "gm-1a", "gm-1%20OR%20ALL", "gm-" + "1" * 25):
        assert c.get(f"{RAIZ_RUTA}/{malo}").status_code == 422, malo
    assert c.post(f"{RAIZ_RUTA}/leer", json={"ids": [f"gm-{i}" for i in range(11)]}).status_code == 422
    assert c.post(f"{RAIZ_RUTA}/leer", json={"ids": []}).status_code == 422
    futuro = (AHORA + timedelta(hours=1)).isoformat()
    viejo = (AHORA - timedelta(days=401)).isoformat()
    assert "futuro" in c.get(RAIZ_RUTA, params={"desde": futuro}).json()["detail"]
    assert "400 días" in c.get(RAIZ_RUTA, params={"desde": viejo}).json()["detail"]
    assert c.get(RAIZ_RUTA, params={"desde": "ayer"}).status_code == 422
    assert c.get(RAIZ_RUTA).status_code == 422
    for limite in (0, 501):
        assert c.get(RAIZ_RUTA, params={"desde": AHORA.isoformat(), "limite": limite}).status_code == 422
    assert api.llamadas == []
    # Un desde sin zona es UTC; los ids repetidos se abren una vez.
    assert c.get(RAIZ_RUTA, params={"desde": "2026-12-21T10:00:00", "limite": 5}).status_code == 200
    assert api.llamadas[-1][1] == datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc) and api.llamadas[-1][3] == 5
    c.post(f"{RAIZ_RUTA}/leer", json={"ids": ["gm-1", "gm-1", "gm-2"], "propios": False})
    assert api.llamadas[-1] == ("abrir", ["gm-1", "gm-2"], False)


def test_con_propios_la_casilla_filtra_lo_propio_antes_del_tope(api):
    """La revisión del 22/12/2026: el filtro de lo que salió por /correo/enviar iba después del tope de 500, y los
    avisos de la campanita llenaban la lista. Ahora la ruta le pasa a la casilla con qué filtrar."""
    desde = (AHORA - timedelta(days=1)).isoformat()
    assert api.c.get(RAIZ_RUTA, params={"desde": desde}).status_code == 200
    assert api.filtro is None
    r = api.c.get(RAIZ_RUTA, params={"desde": desde, "propios": "true"})
    assert r.status_code == 200 and callable(api.filtro)
    # La base de mentira no tiene nada en el AuditLog: nada de lo propio salió por la plataforma.
    assert api.filtro("<informe@gmail.test>") is False and api.filtro("") is False
    assert r.json()["mails"][0]["responde_al_escuadron"] is False and r.json()["spam_de_confianza"] == 0


def test_los_404_502_y_503(api):
    c = api.c
    r = c.get(f"{RAIZ_RUTA}/gm-404")
    assert r.status_code == 404 and r.json()["detail"] == cg.NO_ESTA
    assert c.post(f"{RAIZ_RUTA}/leer", json={"ids": ["gm-404", "gm-5"]}).json()["no_estan"] == ["gm-404"]
    for codigo, motivo in ((503, cg.SIN_CONFIGURAR), (503, cg.OCUPADA), (502, cg.NO_CONTESTA.format("TimeoutError"))):
        api.error = cg.ErrorDeLaCasilla(motivo, codigo)
        for r in _las_tres(c):
            assert r.status_code == codigo and r.json()["detail"] == motivo


# ---------------------------------------------------------------------------
# Con la base y el Gmail de mentira: de lo propio, solo lo que salió por /correo/enviar
# ---------------------------------------------------------------------------

_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")

if URL:
    from app.models.audit_log import AuditLog
    from app.models.user import User
    from test_tablero_agencia_api import Cliente, _persona, correr


@_con_base
def test_de_lo_propio_vuelve_solo_lo_que_salio_por_la_plataforma(monkeypatch):
    g = Gmail()
    monkeypatch.setattr(cg, "_fabrica", g.fabrica)
    monkeypatch.setattr(cg, "_carpeta_conocida", None)
    for clave, valor in {"SMTP_USER": CASILLA, "SMTP_PASSWORD": CLAVE, "EMAIL_FROM": "Core Tienda <onboarding@example.com>",
                         "ESCUADRON_CORREO_DOMINIOS": "ejemplo.test", "QUIEN_PUBLICA_CORREOS": ""}.items():
        monkeypatch.setattr(cg.settings, clave, valor)
    ahora = datetime.now(timezone.utc)
    g.agregar(mail_de_gmail(asunto="Re: 🌙 Informe", message_id="<r1@ejemplo.test>",
                            texto="Gracias\n\n> https://core.test/reset-password?token=OTRO999\n"), msgid=11,
              llego=ahora - timedelta(hours=1))
    g.agregar(mail_de_gmail(de=f"Clara · Escuadrón Lechuza <{CASILLA}>", para="emi@ejemplo.test",
                            asunto="🌙 Informe", message_id="<f81d4fae-7dec-11d0-a765-00a0c91e6bf6@gmail.test>"),
              msgid=12, llego=ahora - timedelta(hours=2), etiquetas=["\\Sent"])
    g.agregar(mail_de_gmail(de=f"Core Tienda <{CASILLA}>", para="emi@ejemplo.test",
                            asunto="Recuperá tu contraseña de Core Tienda",
                            texto="https://core.test/reset-password?token=SECRETO123\n",
                            message_id="<reset-1@gmail.test>"), msgid=13, llego=ahora - timedelta(hours=3),
              etiquetas=["\\Sent"])

    async def prueba(d):
        agente_u = await _persona(d, "Valentina Agente", permisos=("escuadron.contar",))
        async with d.Sesion() as s:
            (await s.get(User, agente_u.id)).clave_fija = True
            mid = "<f81d4fae-7dec-11d0-a765-00a0c91e6bf6@gmail.test>"
            s.add(AuditLog(user_id=agente_u.id, action=dpc.CORREO_ENVIADO, resource="correo",
                           resource_id="f81d4fae-7dec-11d0-a765-00a0c91e6bf6",
                           details={"destinatarios": 1, "asunto": "🌙 Informe", "mid": dpc.huella(mid)}))
            await s.commit()
        agente = Cliente(d.http, agente_u)
        desde = (ahora - timedelta(days=1)).isoformat()
        r = await agente.get(RAIZ_RUTA, params={"desde": desde})
        assert r.status_code == 200, r.text
        assert [m["id"] for m in r.json()["mails"]] == ["gm-11"]
        r = await agente.get(RAIZ_RUTA, params={"desde": desde, "propios": "true"})
        assert [(m["id"], m["tipo"]) for m in r.json()["mails"]] == [("gm-11", "recibido"), ("gm-12", "mandado")]
        r = await agente.post(f"{RAIZ_RUTA}/leer", json={"ids": ["gm-11", "gm-12", "gm-13"], "propios": True})
        j = r.json()
        assert [m["id"] for m in j["mails"]] == ["gm-11", "gm-12"] and j["no_estan"] == ["gm-13"]
        assert "SECRETO123" not in r.text and "OTRO999" not in r.text and "[token oculto]" in r.text
        # El «Recuperá tu contraseña» por su id: como si no estuviera, con o sin propios.
        assert (await agente.get(f"{RAIZ_RUTA}/gm-13", params={"propios": "true"})).status_code == 404
        assert (await agente.get(f"{RAIZ_RUTA}/gm-13")).status_code == 404
        r = await agente.get(f"{RAIZ_RUTA}/gm-12", params={"propios": "true"})
        assert r.status_code == 200 and r.json()["tipo"] == "mandado" and r.json()["texto"]
        assert (await agente.get(f"{RAIZ_RUTA}/gm-12")).status_code == 404

    try:
        correr(prueba)
    finally:
        g.cerrar()


@_con_base
def test_responde_al_escuadron_y_las_respuestas_automaticas(monkeypatch):
    """Desde que se lee la casilla de Gmail, les llega a las rutinas también lo que se contesta a los avisos de la
    campanita y a «Recuperá tu contraseña», y el «Fuera de la oficina»: cada mail dice si contesta un mail del
    Escuadrón (el AuditLog de /correo/enviar) y si es automático (la revisión del 22/12/2026)."""
    g = Gmail()
    monkeypatch.setattr(cg, "_fabrica", g.fabrica)
    monkeypatch.setattr(cg, "_carpeta_conocida", None)
    monkeypatch.setattr(cg, "_carpeta_spam", None, raising=False)
    for clave, valor in {"SMTP_USER": CASILLA, "SMTP_PASSWORD": CLAVE, "EMAIL_FROM": "Core Tienda <onboarding@example.com>",
                         "ESCUADRON_CORREO_DOMINIOS": "ejemplo.test", "QUIEN_PUBLICA_CORREOS": ""}.items():
        monkeypatch.setattr(cg.settings, clave, valor)
    ahora = datetime.now(timezone.utc)
    informe = "<0c1d2e3f-7dec-11d0-a765-00a0c91e6bf6@gmail.test>"
    g.agregar(mail_de_gmail(de="Emi <emi@ejemplo.test>", asunto="Re: 🌙 Informe", message_id="<r1@ejemplo.test>",
                            en_respuesta_a=informe, referencias=informe), msgid=31, llego=ahora - timedelta(hours=1))
    g.agregar(mail_de_gmail(de="Emi <emi@ejemplo.test>", asunto="RE: Recuperá tu contraseña",
                            message_id="<r2@ejemplo.test>", en_respuesta_a="<reset-9@gmail.test>"), msgid=32,
              llego=ahora - timedelta(hours=2))
    g.agregar(mail_de_gmail(de="Emi <emi@ejemplo.test>", asunto="Respuesta automática: Cambios de precio",
                            message_id="<r3@ejemplo.test>", en_respuesta_a="<aviso-3@gmail.test>",
                            abajo=[("Auto-Submitted", "auto-replied")]), msgid=33, llego=ahora - timedelta(hours=3))

    async def prueba(d):
        agente_u = await _persona(d, "Valentina Agente", permisos=("escuadron.contar",))
        async with d.Sesion() as s:
            (await s.get(User, agente_u.id)).clave_fija = True
            s.add(AuditLog(user_id=agente_u.id, action=dpc.CORREO_ENVIADO, resource="correo",
                           resource_id="0c1d2e3f-7dec-11d0-a765-00a0c91e6bf6",
                           details={"destinatarios": 1, "asunto": "🌙 Informe", "mid": dpc.huella(informe)}))
            await s.commit()
        agente = Cliente(d.http, agente_u)
        r = await agente.get(RAIZ_RUTA, params={"desde": (ahora - timedelta(days=1)).isoformat()})
        assert r.status_code == 200, r.text
        por_id = {m["id"]: m for m in r.json()["mails"]}
        assert por_id["gm-31"]["responde_al_escuadron"] is True and por_id["gm-31"]["automatico"] is False
        assert por_id["gm-32"]["responde_al_escuadron"] is False and por_id["gm-32"]["automatico"] is False
        assert por_id["gm-33"]["responde_al_escuadron"] is False and por_id["gm-33"]["automatico"] is True
        r = await agente.post(f"{RAIZ_RUTA}/leer", json={"ids": ["gm-31", "gm-33"]})
        abiertos = {m["id"]: m for m in r.json()["mails"]}
        assert abiertos["gm-31"]["responde_al_escuadron"] is True and abiertos["gm-33"]["automatico"] is True

    try:
        correr(prueba)
    finally:
        g.cerrar()
