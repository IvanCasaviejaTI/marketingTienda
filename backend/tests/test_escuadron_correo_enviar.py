"""El «buzón de salida» del Escuadrón (21/12/2026): POST /escuadron/correo/enviar y email_service.enviar_mail.

Venció el dominio de envío del Escuadrón y Resend rechaza todo lo que sale de él; la nube de las rutinas no llega a
smtp.gmail.com, pero sí a la API. Las rutinas le pasan el mail ya armado y la plataforma lo manda con su proveedor
(SMTP de Gmail). Se fija:

- que sale SIEMPRE de la dirección de la plataforma (de la rutina, solo el nombre que se ve), con Reply-To, el hilo
  (In-Reply-To y References, solo esas), la copia y los adjuntos, y que el servidor SMTP lo recibe así (se usa la
  lógica de verdad de smtplib.send_message, con un servidor falso que no se conecta);
- lo que no se acepta (direcciones raras, demasiados destinatarios, otras cabeceras, otros adjuntos, el tope);
- que la ruta es solo de la cuenta de agente de las rutinas (ni personas admin, ni el superadmin, ni externas);
- 503 sin servicio de mail, 502 si el proveedor no lo acepta, y el AuditLog sin direcciones;
- que el mail de la contraseña sigue igual.

Sin red ni base. Las direcciones son inventadas.
"""
import asyncio
import base64
import email
import email.policy
import smtplib
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.services import email_service
from app.services.email_service import Adjunto, AdjuntosMuyPesados, MailInvalido, enviar_mail

PLATAFORMA = "escuadron.prueba@gmail.test"
RESPUESTAS = "respuestas@buzon.test"


# --- Un Gmail falso ----------------------------------------------------------------

class _GmailFalso(smtplib.SMTP):
    """Hace de smtp.gmail.com sin conectarse: corre el send_message de verdad (de dónde sale, a quiénes va, cómo
    se arma el mensaje) y anota lo que se le manda."""
    ultimo: "_GmailFalso | None" = None
    falla: Exception | None = None

    def __init__(self, host, port, timeout=None, context=None):
        super().__init__()  # sin host: no se conecta
        self.servidor, self.puerto, self.espera, self.pasos = host, port, timeout, []
        self.de = self.a = self.crudo = None
        _GmailFalso.ultimo = self

    def __exit__(self, *exc):
        self.pasos.append("quit")

    def ehlo_or_helo_if_needed(self):
        pass

    def starttls(self, context=None):
        self.pasos.append("starttls")

    def login(self, usuario, clave, **_k):
        self.pasos.append(("login", usuario, clave))
        if _GmailFalso.falla:
            raise _GmailFalso.falla

    def sendmail(self, from_addr, to_addrs, msg, mail_options=(), rcpt_options=()):
        self.de, self.a, self.crudo = from_addr, list(to_addrs), msg
        self.pasos.append("send")
        return {}

    @property
    def mensaje(self):
        return email.message_from_bytes(self.crudo, policy=email.policy.default)


@pytest.fixture
def gmail(monkeypatch):
    for clave, valor in {
        "EMAIL_PROVIDER": "smtp", "SMTP_HOST": "smtp.gmail.test", "SMTP_PORT": 587, "SMTP_USER": PLATAFORMA,
        "SMTP_PASSWORD": "clave-de-aplicacion", "SMTP_SEGURIDAD": "starttls", "SENDGRID_API_KEY": "",
        "RESEND_API_KEY": "", "EMAIL_FROM": "Core Tienda <onboarding@example.com>",  # sin configurar: la de SMTP_USER
    }.items():
        monkeypatch.setattr(settings, clave, valor)
    monkeypatch.setattr(email_service.smtplib, "SMTP", _GmailFalso)
    _GmailFalso.ultimo, _GmailFalso.falla = None, None
    return _GmailFalso


def _mandar(**campos):
    base = {"para": ["ana@ejemplo.test"], "asunto": "🌙 Informe · 21/12", "texto": "Hola"}
    base.update(campos)
    return asyncio.run(enviar_mail(base.pop("para"), base.pop("asunto"), base.pop("texto"), **base))


# --- enviar_mail por SMTP ----------------------------------------------------------

def test_sale_de_la_direccion_de_la_plataforma_con_el_nombre_de_quien_escribe(gmail):
    id_ = _mandar(nombre="Clara · Escuadrón Lechuza", html="<p>Hola</p>")
    g = gmail.ultimo
    assert (g.servidor, g.puerto) == ("smtp.gmail.test", 587)
    assert g.pasos == ["starttls", ("login", PLATAFORMA, "clave-de-aplicacion"), "send", "quit"]
    m = g.mensaje
    assert g.de == PLATAFORMA
    assert m["From"].addresses[0].addr_spec == PLATAFORMA
    assert m["From"].addresses[0].display_name == "Clara · Escuadrón Lechuza"
    assert m["Subject"] == "🌙 Informe · 21/12"
    assert m["Date"]
    # El id es el Message-ID que se le puso, del dominio del remitente.
    assert m["Message-ID"] == id_ and id_.startswith("<") and id_.endswith("@gmail.test>")
    assert [p.get_content_type() for p in m.walk()] == ["multipart/alternative", "text/plain", "text/html"]


def test_lleva_copia_responder_a_el_hilo_y_los_adjuntos(gmail):
    excel = b"PK\x03\x04 un excel"
    _mandar(para=["ana@ejemplo.test", "beto@ejemplo.test"], cc=["ivan@ejemplo.test", "ANA@ejemplo.test"],
            reply_to=[RESPUESTAS], nombre="Valentina · Escuadrón Lechuza",
            cabeceras={"In-Reply-To": "<m1@mail.ejemplo.test>", "references": "<m0@x.test>\r\n <m1@mail.ejemplo.test>"},
            adjuntos=[Adjunto("precios.xlsx", excel), Adjunto("campañas gdu.pptx", b"pptx"), Adjunto("a.csv", b"a,b\n")])
    g = gmail.ultimo
    m = g.mensaje
    assert m["To"] == "ana@ejemplo.test, beto@ejemplo.test"
    assert m["Cc"] == "ivan@ejemplo.test"  # Ana ya iba en «para»: no se repite
    assert g.a == ["ana@ejemplo.test", "beto@ejemplo.test", "ivan@ejemplo.test"]
    assert m["Reply-To"] == RESPUESTAS
    assert m["In-Reply-To"] == "<m1@mail.ejemplo.test>"
    assert m["References"] == "<m0@x.test> <m1@mail.ejemplo.test>"
    adjuntos = {a.get_filename(): (a.get_content_type(), a.get_content()) for a in m.iter_attachments()}
    assert adjuntos["precios.xlsx"] == ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", excel)
    assert adjuntos["campañas gdu.pptx"][1] == b"pptx"
    assert adjuntos["a.csv"][0] == "text/csv"


def test_la_direccion_del_remitente_es_la_configurada_aunque_el_nombre_quiera_otra(gmail, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_FROM", f"Core Tienda <{PLATAFORMA}>")
    for malo in ("Ivan <ivan@ejemplo.test>", "ivan@ejemplo.test", 'a"b', "Clara\r\nBcc: x@y.test", "x" * 121):
        with pytest.raises(MailInvalido):
            _mandar(nombre=malo)
    assert gmail.ultimo is None
    # Sin nombre, el de la plataforma.
    _mandar()
    assert str(gmail.ultimo.mensaje["From"]) == f"Core Tienda <{PLATAFORMA}>"


def test_solo_las_cabeceras_del_hilo(gmail):
    for otra in ({"Bcc": "x@y.test"}, {"From": "ivan@ejemplo.test"}, {"X-Lo-Que-Sea": "1"}, {"Sender": "a@b.test"}):
        with pytest.raises(MailInvalido, match="In-Reply-To y References"):
            _mandar(cabeceras=otra)
    with pytest.raises(MailInvalido):
        _mandar(cabeceras={"In-Reply-To": "<a@b>\x00"})
    assert gmail.ultimo is None


@pytest.mark.parametrize("campos", [
    {"para": []},
    {"para": ["sin-arroba"]},
    {"para": ["Ana <ana@ejemplo.test>"]},
    {"para": ["a@b@c.test"]},
    {"para": ["ana@ejemplo.test,beto@ejemplo.test"]},
    {"cc": ["no es una dirección"]},
    {"reply_to": ["<r@x.test>"]},
    {"reply_to": [f"r{i}@x.test" for i in range(6)]},
    {"para": [f"p{i}@ejemplo.test" for i in range(30)], "cc": [f"c{i}@ejemplo.test" for i in range(11)]},
    {"asunto": ""},
    {"asunto": "x" * 301},
    {"asunto": "Hola\nBcc: x@y.test"},
    {"texto": "  "},
    {"texto": "x" * (200 * 1024 + 1)},
    {"adjuntos": [Adjunto("programa.exe", b"x")]},
    {"adjuntos": [Adjunto("macro.pptm", b"x")]},
    {"adjuntos": [Adjunto("../../etc/precios.xlsx", b"x")]},
    {"adjuntos": [Adjunto("sin_extension", b"x")]},
])
def test_lo_que_no_se_acepta(gmail, campos):
    with pytest.raises(MailInvalido):
        _mandar(**campos)
    assert gmail.ultimo is None


def test_cuarenta_destinatarios_si(gmail):
    _mandar(para=[f"p{i}@ejemplo.test" for i in range(30)], cc=[f"c{i}@ejemplo.test" for i in range(10)])
    assert len(gmail.ultimo.a) == 40


def test_entre_todos_los_adjuntos_no_pasan_el_tope(gmail, monkeypatch):
    # Gmail corta en 25 MB: 24 entre todos, unos 33 en base64.
    assert email_service.TOPE_ADJUNTOS_BYTES == 24_000_000
    monkeypatch.setattr(email_service, "TOPE_ADJUNTOS_BYTES", 1000)
    _mandar(adjuntos=[Adjunto("a.xlsx", b"x" * 600)])
    with pytest.raises(AdjuntosMuyPesados, match="entre todos"):
        _mandar(adjuntos=[Adjunto("a.xlsx", b"x" * 600), Adjunto("b.pdf", b"x" * 600)])


def test_con_adjuntos_grandes_espera_mas_al_servidor(gmail):
    _mandar()
    chico = gmail.ultimo.espera
    _mandar(adjuntos=[Adjunto("a.pptx", b"x" * 5_000_000)])
    assert chico >= 15 and gmail.ultimo.espera > chico + 15


def test_sin_servicio_de_mail_no_hace_como_que_salio(gmail, monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    with pytest.raises(RuntimeError, match=email_service.SIN_PROVEEDOR):
        _mandar()


def test_el_id_para_el_archivo():
    assert email_service.id_para_el_archivo("4ef2a1c0-9b7d-4c1e-8f00-1a2b3c4d5e6f") == "4ef2a1c0-9b7d-4c1e-8f00-1a2b3c4d5e6f"
    assert email_service.id_para_el_archivo("<4ef2a1c0-9b7d@gmail.test>") == "4ef2a1c0-9b7d"
    otro = email_service.id_para_el_archivo("<CAF=x+y@mail.gmail.com>")
    assert len(otro) == 40 and otro.isalnum()
    assert email_service.id_para_el_archivo("") == ""


# --- Por Resend y por SendGrid -----------------------------------------------------

class _ClienteFalso:
    ultimo = None
    responde = (200, '{"id": "4ef2a1c0-9b7d"}', {})

    def __init__(self, timeout=None):
        _ClienteFalso.ultimo = self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None, headers=None):
        self.url, self.json, self.headers = url, json, headers
        codigo, texto, cabeceras = _ClienteFalso.responde
        return SimpleNamespace(status_code=codigo, text=texto, headers=cabeceras)


def test_por_resend_va_el_mismo_mail(gmail, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "resend")
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_x")
    monkeypatch.setattr(settings, "EMAIL_FROM", f"Core Tienda <{PLATAFORMA}>")
    monkeypatch.setattr(email_service.httpx, "AsyncClient", _ClienteFalso)
    _ClienteFalso.responde = (200, '{"id": "4ef2a1c0-9b7d"}', {})
    id_ = _mandar(nombre="Clara · Escuadrón Lechuza", cc=["ivan@ejemplo.test"], reply_to=[RESPUESTAS],
                  cabeceras={"In-Reply-To": "<m1@x>"}, adjuntos=[Adjunto("a.xlsx", b"excel")], html="<p>Hola</p>")
    j = _ClienteFalso.ultimo.json
    assert id_ == "4ef2a1c0-9b7d"
    assert j["from"] == f"Clara · Escuadrón Lechuza <{PLATAFORMA}>"
    assert (j["to"], j["cc"], j["reply_to"]) == (["ana@ejemplo.test"], ["ivan@ejemplo.test"], [RESPUESTAS])
    assert j["headers"] == {"In-Reply-To": "<m1@x>"} and j["html"] == "<p>Hola</p>" and j["text"] == "Hola"
    assert j["attachments"] == [{"filename": "a.xlsx", "content": base64.b64encode(b"excel").decode()}]
    _ClienteFalso.responde = (403, '{"message": "domain is not verified"}', {})
    with pytest.raises(RuntimeError, match="Resend error 403"):
        _mandar()


def test_por_sendgrid_va_el_mismo_mail(gmail, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "sendgrid")
    monkeypatch.setattr(settings, "SENDGRID_API_KEY", "SG.x")
    monkeypatch.setattr(email_service.httpx, "AsyncClient", _ClienteFalso)
    _ClienteFalso.responde = (202, "", {"X-Message-Id": "sg-1"})
    id_ = _mandar(nombre="Clara · Escuadrón Lechuza", cc=["ivan@ejemplo.test"], reply_to=[RESPUESTAS],
                  cabeceras={"References": "<m0@x> <m1@x>"}, adjuntos=[Adjunto("a.pdf", b"%PDF")])
    j = _ClienteFalso.ultimo.json
    assert id_ == "sg-1"
    assert j["from"] == {"email": PLATAFORMA, "name": "Clara · Escuadrón Lechuza"}
    assert j["personalizations"] == [{"to": [{"email": "ana@ejemplo.test"}], "cc": [{"email": "ivan@ejemplo.test"}]}]
    assert j["reply_to_list"] == [{"email": RESPUESTAS}] and j["headers"] == {"References": "<m0@x> <m1@x>"}
    assert j["attachments"][0]["type"] == "application/pdf" and j["attachments"][0]["filename"] == "a.pdf"


# --- El mail de la contraseña sigue igual -------------------------------------------

def test_el_mail_de_la_contrasena_sigue_igual(gmail, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_FROM", f"Core Tienda <{PLATAFORMA}>")
    html, texto = email_service.build_reset_email("https://core.example/reset?token=abc", "Ana")
    asyncio.run(email_service.send_email("ana@ejemplo.test", email_service.ASUNTO_RECUPERACION, html, texto))
    g = gmail.ultimo
    m = g.mensaje
    assert g.pasos == ["starttls", ("login", PLATAFORMA, "clave-de-aplicacion"), "send", "quit"]
    assert g.espera == 15
    assert str(m["From"]) == f"Core Tienda <{PLATAFORMA}>" and m["To"] == "ana@ejemplo.test"
    assert m["Subject"] == email_service.ASUNTO_RECUPERACION
    assert m["Reply-To"] is None and m["Cc"] is None
    assert [p.get_content_type() for p in m.iter_parts()] == ["text/plain", "text/html"]


# --- La ruta ------------------------------------------------------------------------

def _cuenta(*permisos, clave_fija=False, super_=False, externo=False, uid=165):
    return SimpleNamespace(id=uid, full_name="Cuenta", permissions=list(permisos), is_superuser=super_,
                           clave_fija=clave_fija, es_externo=externo, mundos=["tienda_inglesa"],
                           calendario_alcance="todo", is_active=True)


AGENTE = _cuenta("escuadron.contar", "clientes_vip.view", clave_fija=True)
OTRAS = [
    _cuenta("escuadron.oficina"),
    _cuenta("platform.admin", "escuadron.oficina"),
    _cuenta("platform.admin", "escuadron.oficina", "escuadron.contar"),  # persona admin con contar
    _cuenta("platform.admin", "escuadron.contar", clave_fija=True),      # otra herramienta, admin
    _cuenta("escuadron.oficina", super_=True),                           # superadmin: pasa permisos
    _cuenta("escuadron.contar", clave_fija=True, externo=True),          # una externa, aunque se lo tildaran
    _cuenta("escuadron.contar"),                                         # una persona con contar, sin clave fija
]


class _Sesion:
    def __init__(self):
        self.agregados, self.commits, self.falla = [], 0, False

    def add(self, x):
        self.agregados.append(x)

    async def commit(self):
        if self.falla:
            raise RuntimeError("la base no contesta")
        self.commits += 1

    async def rollback(self):
        pass


@pytest.fixture
def ruta(gmail, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    monkeypatch.setattr(limiter, "enabled", False)
    estado = {"usuario": AGENTE, "sesion": _Sesion()}

    async def base():
        yield estado["sesion"]

    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    return SimpleNamespace(c=TestClient(app), url=f"{rutas.router.prefix}/correo/enviar", estado=estado, gmail=gmail)


def _b64(datos: bytes) -> str:
    return base64.b64encode(datos).decode()


MAIL = {
    "nombre": "Clara · Escuadrón Lechuza", "para": ["ana@ejemplo.test"], "cc": ["ivan@ejemplo.test"],
    "asunto": "🌙 Informe de ana@ejemplo.test · 21/12", "texto": "Hola", "html": "<p>Hola</p>",
    "reply_to": [RESPUESTAS], "cabeceras": {"In-Reply-To": "<m1@x.test>", "References": "<m1@x.test>"},
    "adjuntos": [{"nombre": "precios.xlsx", "contenido": _b64(b"excel")}],
}


def test_la_cuenta_de_agente_manda_y_queda_en_el_auditlog_sin_direcciones(ruta):
    r = ruta.c.post(ruta.url, json=MAIL)
    assert r.status_code == 200, r.text
    j = r.json()
    m = ruta.gmail.ultimo.mensaje
    assert j["proveedor"] == "smtp" and j["message_id"] == m["Message-ID"]
    assert j["message_id"] == f"<{j['id']}@gmail.test>"  # el id es el que acepta el archivo del Escuadrón
    assert m["From"].addresses[0].addr_spec == PLATAFORMA
    assert m["Reply-To"] == RESPUESTAS and m["In-Reply-To"] == "<m1@x.test>" and m["Cc"] == "ivan@ejemplo.test"
    assert [a.get_filename() for a in m.iter_attachments()] == ["precios.xlsx"]
    s = ruta.estado["sesion"]
    assert s.commits == 1 and len(s.agregados) == 1
    fila = s.agregados[0]
    assert (fila.action, fila.resource, fila.user_id, fila.resource_id) == (
        "escuadron.correo.enviado", "correo", AGENTE.id, j["id"])
    assert fila.details == {"destinatarios": 2, "asunto": "🌙 Informe de [dirección] · 21/12", "adjuntos": 1,
                            "proveedor": "smtp"}
    assert "@" not in str(fila.details)


def test_nadie_mas_la_puede_usar(ruta):
    for u in OTRAS:
        ruta.estado["usuario"] = u
        r = ruta.c.post(ruta.url, json=MAIL)
        assert r.status_code == 403, (u.permissions, u.is_superuser, u.es_externo)
    assert ruta.gmail.ultimo is None
    assert ruta.estado["sesion"].agregados == []


def test_no_se_puede_elegir_la_direccion_del_remitente(ruta):
    # Un campo «de» o «from» no existe: se ignora, y sale de la de la plataforma.
    r = ruta.c.post(ruta.url, json={**MAIL, "de": "ivan@ejemplo.test", "from": "ivan@ejemplo.test"})
    assert r.status_code == 200
    assert ruta.gmail.ultimo.de == PLATAFORMA
    assert ruta.c.post(ruta.url, json={**MAIL, "nombre": "Ivan <ivan@ejemplo.test>"}).status_code == 422


@pytest.mark.parametrize("cambio", [
    {"para": []},
    {"para": ["no es una dirección"]},
    {"cc": ["Ivan <ivan@ejemplo.test>"]},
    {"para": [f"p{i}@ejemplo.test" for i in range(41)]},
    {"para": [f"p{i}@ejemplo.test" for i in range(21)], "cc": [f"c{i}@ejemplo.test" for i in range(20)]},
    {"asunto": "x" * 301},
    {"asunto": "Hola\r\nBcc: x@y.test"},
    {"texto": ""},
    {"texto": "ñ" * (110 * 1024)},  # 220 KB en UTF-8
    {"cabeceras": {"Bcc": "x@y.test"}},
    {"cabeceras": {"In-Reply-To": "<a>", "References": "<b>", "X-Otra": "1"}},
    {"adjuntos": [{"nombre": "programa.exe", "contenido": _b64(b"x")}]},
    {"adjuntos": [{"nombre": "precios.xlsx", "contenido": "esto no es base64!"}]},
    {"reply_to": [f"r{i}@x.test" for i in range(6)]},
])
def test_validaciones(ruta, cambio):
    r = ruta.c.post(ruta.url, json={**MAIL, **cambio})
    assert r.status_code == 422, r.text
    assert ruta.gmail.ultimo is None and ruta.estado["sesion"].agregados == []


def test_adjuntos_que_pesan_de_mas(ruta, monkeypatch):
    monkeypatch.setattr(email_service, "TOPE_ADJUNTOS_BYTES", 1000)
    r = ruta.c.post(ruta.url, json={**MAIL, "adjuntos": [{"nombre": "a.xlsx", "contenido": _b64(b"x" * 600)},
                                                         {"nombre": "b.pptx", "contenido": _b64(b"x" * 600)}]})
    assert r.status_code == 413 and "entre todos" in r.json()["detail"]
    assert ruta.gmail.ultimo is None


def test_sin_servicio_de_mail_503(ruta, monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    r = ruta.c.post(ruta.url, json=MAIL)
    assert r.status_code == 503 and "servicio de mail" in r.json()["detail"]
    assert ruta.estado["sesion"].agregados == []


def test_si_gmail_no_lo_acepta_502_sin_auditlog(ruta):
    ruta.gmail.falla = smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")
    r = ruta.c.post(ruta.url, json=MAIL)
    assert r.status_code == 502
    assert "SMTPAuthenticationError" in r.json()["detail"] and "clave-de-aplicacion" not in r.json()["detail"]
    assert ruta.estado["sesion"].agregados == []


def test_si_el_auditlog_falla_el_mail_ya_salio_y_se_contesta_igual(ruta):
    ruta.estado["sesion"].falla = True
    r = ruta.c.post(ruta.url, json=MAIL)
    assert r.status_code == 200 and r.json()["id"]  # si no, la rutina lo mandaría de nuevo
    assert ruta.gmail.ultimo is not None


def test_tiene_su_limite_por_hora():
    from app.api.routes import escuadron as rutas
    from app.core.rate_limit import limiter

    limites = limiter._route_limits[f"{rutas.enviar_correo.__module__}.{rutas.enviar_correo.__name__}"]
    assert [str(lim.limit) for lim in limites] == ["120 per 1 hour"]
