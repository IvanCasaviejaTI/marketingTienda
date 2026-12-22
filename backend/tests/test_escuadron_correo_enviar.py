"""El «buzón de salida» del Escuadrón (21/12/2026): POST /escuadron/correo/enviar y email_service.enviar_mail.

Venció el dominio de envío del Escuadrón y Resend rechaza todo lo que sale de él; la nube de las rutinas no llega a
smtp.gmail.com, pero sí a la API. Las rutinas le pasan el mail ya armado y la plataforma lo manda con su proveedor
(SMTP de Gmail). Se fija:

- que sale SIEMPRE de la dirección de la plataforma (de la rutina, solo el nombre que se ve), con Reply-To, el hilo
  (In-Reply-To y References, solo esas), la copia y los adjuntos, y que el servidor SMTP lo recibe así (se usa la
  lógica de verdad de smtplib.send_message, con un servidor falso que no se conecta);
- que el hilo viaja tal cual aunque los ids sean largos (los de Outlook y los de Resend/SES): mirando los bytes que
  recibe el servidor, sin palabras codificadas (revisión del 21/12/2026);
- lo que no se acepta (direcciones raras, más de 15 destinatarios, otras cabeceras, otros adjuntos, el tope);
- que la ruta es solo de la cuenta de agente de las rutinas (ni personas admin, ni el superadmin, ni externas);
- 503 sin servicio de mail, 502 si el proveedor no lo acepta, y el AuditLog sin direcciones;
- el tope del día (429), sumado del AuditLog de las últimas 24 horas, para no agotar el cupo de Gmail;
- que el mail de la contraseña sigue igual.

Sin red ni base (la prueba del tope contra Postgres, solo con TEST_DATABASE_URL). Las direcciones son inventadas.
"""
import asyncio
import base64
import email
import email.policy
import os
import smtplib
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.services import decision_por_correo as dpc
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
    {"para": [f"p{i}@ejemplo.test" for i in range(10)], "cc": [f"c{i}@ejemplo.test" for i in range(6)]},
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


def test_quince_destinatarios_si_y_dieciseis_no(gmail):
    # Lo que de verdad usan las rutinas (revisión del 21/12/2026): un hilo con 39 en copia no sale.
    assert email_service.MAX_DESTINATARIOS == 15
    _mandar(para=[f"p{i}@ejemplo.test" for i in range(10)], cc=[f"c{i}@ejemplo.test" for i in range(5)])
    assert len(gmail.ultimo.a) == 15
    gmail.ultimo = None
    with pytest.raises(MailInvalido, match="el tope es 15"):
        _mandar(para=[f"p{i}@ejemplo.test" for i in range(10)], cc=[f"c{i}@ejemplo.test" for i in range(6)])
    assert gmail.ultimo is None


# Message-ID de verdad, largos (inventados con la forma de cada uno): Outlook/M365 (unos 80 caracteres), los que dejó
# Resend/SES en los hilos viejos y Gmail (73).
OUTLOOK = "<CP4P284MB2153A1B2C3D4E5F60718293A4B5C6D7E8F90@CP4P284MB2153.BRAP284.PROD.OUTLOOK.COM>"
SES = "<0100019b2f3e4d5c-6a7b8c9d-1e2f-3a4b-5c6d-7e8f9a0b1c2d-000000@email.amazonses.com>"
GMAIL_ID = "<CAF1x2y3z4A5b6C7d8E9f0G1h2I3j4K5l6M7n8O9p0Qr1St2@mail.gmail.com>"


def _cabecera_cruda(crudo: bytes, nombre: bytes) -> bytes:
    """La cabecera tal como viaja por SMTP, con sus renglones de continuación (sin desplegar ni decodificar)."""
    renglones = crudo.split(b"\r\n\r\n", 1)[0].split(b"\r\n")
    for i, renglon in enumerate(renglones):
        if renglon.lower().startswith(nombre.lower() + b":"):
            j = i + 1
            while j < len(renglones) and renglones[j][:1] in (b" ", b"\t"):
                j += 1
            return b"\r\n".join(renglones[i:j])
    return b""


def test_el_hilo_con_ids_largos_viaja_tal_cual(gmail):
    # Revisión del 21/12/2026: con la política por defecto, un id de más de 77 caracteres salía como
    # =?utf-8?q?=3C...=3E?= y Gmail, Outlook y Apple Mail abrían una conversación aparte.
    assert len(OUTLOOK) >= 80 and len(SES) >= 80
    referencias = f"{SES} {GMAIL_ID} {OUTLOOK}"
    _mandar(cabeceras={"In-Reply-To": OUTLOOK, "References": referencias})
    crudo = gmail.ultimo.crudo
    en_respuesta, refs = _cabecera_cruda(crudo, b"In-Reply-To"), _cabecera_cruda(crudo, b"References")
    assert en_respuesta == b"In-Reply-To: " + OUTLOOK.encode()
    assert refs.startswith(b"References: <")
    assert b"=?" not in en_respuesta and b"=?" not in refs
    # Se dobla solo entre un id y otro: cada id entero, en su renglón, y ninguno pasa del tope de SMTP.
    renglones = refs.split(b"\r\n")
    assert len(renglones) == 3 and all(r.startswith(b" ") for r in renglones[1:])
    assert [r.split()[-1] for r in renglones] == [SES.encode(), GMAIL_ID.encode(), OUTLOOK.encode()]
    assert all(len(r) <= 998 for r in renglones)
    # Y se leen idénticas.
    m = gmail.ultimo.mensaje
    assert m["In-Reply-To"] == OUTLOOK and m["References"] == referencias
    # Lo demás sale como antes: el asunto con emoji, codificado como corresponde.
    assert m["Subject"] == "🌙 Informe · 21/12"


def test_los_ids_cortos_van_en_un_solo_renglon(gmail):
    _mandar(cabeceras={"In-Reply-To": "<m1@x.test>", "References": "<m0@x.test> <m1@x.test>"})
    assert _cabecera_cruda(gmail.ultimo.crudo, b"References") == b"References: <m0@x.test> <m1@x.test>"


def test_las_cabeceras_del_hilo_son_ascii(gmail):
    # Un Message-ID es ASCII (RFC 5322): lo demás no se dobla bien, mejor no mandarlo. Y ninguno pasa de un renglón.
    for malo in ({"In-Reply-To": "<ñandú@x.test>"}, {"References": "<a@x.test> <b@x.​test>"},
                 {"References": "<" + "a" * 990 + "@x.test>"}):
        with pytest.raises(MailInvalido):
            _mandar(cabeceras=malo)
    assert gmail.ultimo is None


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
    """La base: anota lo que se agrega y contesta la consulta del tope del día con los `details` de los mails del
    Escuadrón que ya salieron (`previas`, de antes de la prueba, y los que agregó la ruta). La ventana de 24 horas
    la fija test_el_tope_mira_las_ultimas_24_horas_del_auditlog."""

    def __init__(self):
        self.agregados, self.commits, self.falla = [], 0, False
        self.previas: list[dict] = []
        self.consultas: list = []
        self.falla_la_consulta = False

    async def execute(self, consulta):
        self.consultas.append(consulta)
        if self.falla_la_consulta:
            raise RuntimeError("la base no contesta")
        filas = self.previas + [f.details for f in self.agregados if f.action == "escuadron.correo.enviado"]
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: list(filas)))

    def add(self, x):
        self.agregados.append(x)

    async def commit(self):
        # `falla`: no se puede guardar el registro (el commit que suelta la conexión después de leer el tope, sin
        # nada que guardar, anda).
        if self.falla and self.agregados:
            raise RuntimeError("la base no contesta")
        self.commits += 1

    async def rollback(self):
        # Un rollback vence a la cuenta (current_user) y el AuditLog la usa después: en el camino feliz, nunca.
        self.rollbacks = getattr(self, "rollbacks", 0) + 1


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
    # Dos commits: el que suelta la conexión después de mirar el tope del día y el del registro.
    assert s.commits == 2 and len(s.agregados) == 1 and getattr(s, "rollbacks", 0) == 0
    fila = s.agregados[0]
    assert (fila.action, fila.resource, fila.user_id, fila.resource_id) == (
        "escuadron.correo.enviado", "correo", AGENTE.id, j["id"])
    # La huella del Message-ID entero (decision_por_correo.huella): sin «@», como todo el registro.
    assert fila.details == {"destinatarios": 2, "asunto": "🌙 Informe de [dirección] · 21/12", "adjuntos": 1,
                            "proveedor": "smtp", "mid": dpc.huella(j["message_id"])}
    assert "@" not in str(fila.details)


def test_el_pr_del_pie_del_informe_queda_en_el_auditlog(ruta):
    """Cuando Ivan contesta el informe con una palabra clave (22/12/2026), su In-Reply-To dice a qué mail contesta:
    el AuditLog guarda el PR del pie de ese mail (decision_por_correo.hilo_del_mail). Nombrar un PR no es el pie."""
    pie = ("Hola\n\n---\n**¿Qué hacemos?** Respondé **A PRODUCCIÓN** para publicarlo. "
           "[Ver el detalle (PR #301)](https://github.com/IvanCasaviejaTI/marketingTienda/pull/301)")
    r = ruta.c.post(ruta.url, json={**MAIL, "texto": pie, "html": None})
    assert r.status_code == 200, r.text
    assert ruta.estado["sesion"].agregados[0].details["pr"] == 301
    r = ruta.c.post(ruta.url, json={**MAIL, "texto": "Listo: el PR #301 ya está publicado.", "html": None})
    assert r.status_code == 200 and "pr" not in ruta.estado["sesion"].agregados[1].details
    # Con el HTML (lo que lee Ivan) diciendo el mismo PR, también.
    html = ('<p>Hola</p><p><a href="https://github.com/IvanCasaviejaTI/marketingTienda/pull/301">Ver el detalle '
            "(PR #301)</a></p>")
    r = ruta.c.post(ruta.url, json={**MAIL, "texto": pie, "html": html})
    assert r.status_code == 200 and ruta.estado["sesion"].agregados[2].details["pr"] == 301
    # La revisión del 22/12/2026: el texto dice un PR y el HTML otro (Ivan lee el HTML). No se guarda ninguno: su
    # «A PRODUCCIÓN» no puede publicar uno que no vio.
    r = ruta.c.post(ruta.url, json={**MAIL, "texto": pie.replace("301", "666"), "html": html})
    assert r.status_code == 200 and "pr" not in ruta.estado["sesion"].agregados[3].details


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
    {"para": [f"p{i}@ejemplo.test" for i in range(16)]},
    {"para": [f"p{i}@ejemplo.test" for i in range(8)], "cc": [f"c{i}@ejemplo.test" for i in range(8)]},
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


# --- El tope del día (revisión del 21/12/2026) ----------------------------------------
# Gmail cuenta los destinatarios en una ventana de 24 horas y, si se pasa, deja la cuenta sin mandar hasta un día:
# ni la contraseña olvidada ni los avisos, que salen de la misma casilla. El tope sale del AuditLog (sobrevive a los
# deploys de Render, al revés del contador por hora, que vive en memoria).

def test_el_tope_del_dia_es_250_destinatarios():
    assert settings.ESCUADRON_CORREO_TOPE_DIARIO == 250


def test_el_mail_que_pasa_el_tope_del_dia_no_sale(ruta, monkeypatch):
    monkeypatch.setattr(settings, "ESCUADRON_CORREO_TOPE_DIARIO", 5)
    s = ruta.estado["sesion"]
    s.previas = [{"destinatarios": 2, "asunto": "a"}, {"destinatarios": 2, "asunto": "b"}]
    r = ruta.c.post(ruta.url, json=MAIL)  # 2 más (Ana e Ivan): 6, el tope es 5
    assert r.status_code == 429, r.text
    detalle = r.json()["detail"]
    assert "24 horas" in detalle and "5" in detalle and "No se mandó" in detalle
    assert ruta.gmail.ultimo is None and s.agregados == []


def test_justo_en_el_tope_sale_y_el_siguiente_no(ruta, monkeypatch):
    monkeypatch.setattr(settings, "ESCUADRON_CORREO_TOPE_DIARIO", 6)
    s = ruta.estado["sesion"]
    s.previas = [{"destinatarios": 2}]
    assert ruta.c.post(ruta.url, json=MAIL).status_code == 200   # 4
    assert ruta.c.post(ruta.url, json=MAIL).status_code == 200   # 6: justo el tope
    ruta.gmail.ultimo = None
    assert ruta.c.post(ruta.url, json=MAIL).status_code == 429   # 8
    assert ruta.gmail.ultimo is None and len(s.agregados) == 2


def test_el_tope_aguanta_filas_raras(ruta, monkeypatch):
    # Un registro viejo sin el número (o con basura) no rompe el envío: cuenta 0.
    monkeypatch.setattr(settings, "ESCUADRON_CORREO_TOPE_DIARIO", 5)
    ruta.estado["sesion"].previas = [None, {}, {"destinatarios": "x"}, {"destinatarios": -9}, "texto",
                                     {"destinatarios": 3}]
    assert ruta.c.post(ruta.url, json=MAIL).status_code == 200   # 3 + 2


def test_si_no_se_puede_mirar_el_tope_no_sale(ruta):
    ruta.estado["sesion"].falla_la_consulta = True
    r = ruta.c.post(ruta.url, json=MAIL)
    assert r.status_code == 503 and "No se mandó" in r.json()["detail"]
    assert ruta.gmail.ultimo is None


def test_el_tope_mira_las_ultimas_24_horas_del_auditlog(ruta):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy.dialects import postgresql

    antes = datetime.now(timezone.utc)
    assert ruta.c.post(ruta.url, json=MAIL).status_code == 200
    (consulta,) = ruta.estado["sesion"].consultas
    compilada = consulta.compile(dialect=postgresql.dialect())
    sql = str(compilada)
    assert "audit_logs.details" in sql and "FROM audit_logs" in sql
    assert "audit_logs.action = " in sql and "audit_logs.created_at >= " in sql
    valores = list(compilada.params.values())
    assert "escuadron.correo.enviado" in valores
    (desde,) = [v for v in valores if isinstance(v, datetime)]
    assert abs((antes - timedelta(hours=24)) - desde) < timedelta(minutes=1)


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="Sin TEST_DATABASE_URL: necesita una base Postgres")
def test_el_tope_contra_la_base_de_verdad():
    """La consulta del tope contra Postgres: suma los destinatarios de los mails del Escuadrón de las últimas 24
    horas, de cualquier cuenta de agente, y nada más. Todo adentro de una transacción que se deshace."""
    from datetime import datetime, timedelta, timezone

    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from app.api.routes.escuadron import CORREO_ENVIADO, destinatarios_en_24_horas
    from app.models.audit_log import AuditLog

    async def prueba():
        motor = create_async_engine(os.environ["TEST_DATABASE_URL"], connect_args={"statement_cache_size": 0})
        ahora = datetime.now(timezone.utc)
        try:
            async with motor.connect() as conexion:
                transaccion = await conexion.begin()
                db = AsyncSession(bind=conexion)
                try:
                    antes = await destinatarios_en_24_horas(db, ahora)
                    for accion, cuantos, hace in [
                        (CORREO_ENVIADO, 7, timedelta(hours=1)),
                        (CORREO_ENVIADO, 5, timedelta(hours=23, minutes=50)),
                        (CORREO_ENVIADO, 40, timedelta(hours=25)),    # ya salió de la ventana
                        ("user.login", 100, timedelta(minutes=5)),    # otra cosa
                    ]:
                        db.add(AuditLog(user_id=None, action=accion, resource="correo", created_at=ahora - hace,
                                        details={"destinatarios": cuantos}))
                    db.add(AuditLog(user_id=None, action=CORREO_ENVIADO, created_at=ahora, details=None))
                    await db.flush()
                    assert await destinatarios_en_24_horas(db, ahora) - antes == 12
                finally:
                    await db.close()
                    await transaccion.rollback()
        finally:
            await motor.dispose()

    asyncio.run(prueba())


def test_tiene_su_limite_por_hora():
    from app.api.routes import escuadron as rutas
    from app.core.rate_limit import limiter

    limites = limiter._route_limits[f"{rutas.enviar_correo.__module__}.{rutas.enviar_correo.__name__}"]
    assert [str(lim.limit) for lim in limites] == ["120 per 1 hour"]
