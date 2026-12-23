"""El correo del Escuadrón sale por la plataforma (CORREO_ENVIO=plataforma, 21/12/2026).

Venció el dominio de envío del Escuadrón y Resend rechaza todo lo que sale de él; la nube de las rutinas no llega a
smtp.gmail.com, pero sí a la API de Core Tienda. Con CORREO_ENVIO=plataforma, `enviar` y `responder`
(.claude/skills/correo-del-equipo/scripts/correo.py) entran con la cuenta de agente (VIP_API, VIP_EMAIL y
VIP_CLAVE) y le pasan el mail ya armado a POST /escuadron/correo/enviar, que lo manda con su proveedor.

Se prueba de punta a punta sin red: el script habla con la ruta de verdad (una plataforma falsa que solo hace de
red y del login) y la ruta, con un Gmail falso. Se fija lo que llega a la ruta, lo que sale por Gmail, que lo demás
(la copia a Ivan, el pie, a quiénes, el archivo) sigue igual, y que sin las VIP_ no se manda nada. Las direcciones
son inventadas.
"""
import base64
import importlib
import io
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.services import email_service

from test_escuadron_correo_enviar import AGENTE, PLATAFORMA, _GmailFalso, _Sesion

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts"))

API = "https://plataforma.test/api/v1"
RESPUESTAS = "respuestas@buzon.test"
STORAGE = {"PRECIOS_S3_ENDPOINT": "https://proyecto.storage.test/storage/v1/s3", "PRECIOS_S3_REGION": "us-east-1",
           "PRECIOS_S3_KEY_ID": "id-de-prueba", "PRECIOS_S3_SECRET": "secreto-de-prueba"}


class _Respuesta:
    def __init__(self, cuerpo: bytes):
        self._cuerpo = cuerpo

    def read(self):
        return self._cuerpo

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def plataforma(monkeypatch):
    """La plataforma: la ruta de verdad con un Gmail falso, detrás de una red falsa que también hace el login."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    for clave, valor in {
        "EMAIL_PROVIDER": "smtp", "SMTP_HOST": "smtp.gmail.test", "SMTP_PORT": 587, "SMTP_USER": PLATAFORMA,
        "SMTP_PASSWORD": "clave-de-aplicacion", "SMTP_SEGURIDAD": "starttls", "RESEND_API_KEY": "",
        "SENDGRID_API_KEY": "", "EMAIL_FROM": "Core Tienda <onboarding@example.com>",
    }.items():
        monkeypatch.setattr(settings, clave, valor)
    monkeypatch.setattr(email_service.smtplib, "SMTP", _GmailFalso)
    monkeypatch.setattr(limiter, "enabled", False)
    _GmailFalso.ultimo, _GmailFalso.falla = None, None
    sesion = _Sesion()

    async def base():
        yield sesion

    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: AGENTE
    cliente = TestClient(app)
    pedidos = []

    def abrir(req, datos=None, timeout=None):
        url = req.full_url
        assert url.startswith(API), f"salió a otro lado: {url}"
        ruta = url[len(API):]
        cuerpo = req.data if req.data is not None else datos
        pedidos.append(SimpleNamespace(metodo=req.get_method(), ruta=ruta, auth=req.get_header("Authorization"),
                                       json=json.loads(cuerpo) if cuerpo else None, timeout=timeout))
        if ruta == "/auth/login":
            ok = json.loads(cuerpo) == {"email": "agente@ejemplo.test", "password": "clave-del-agente"}
            if not ok:
                raise urllib.error.HTTPError(url, 401, "x", {}, io.BytesIO(b'{"detail": "Credenciales"}'))
            return _Respuesta(b'{"access_token": "tok-1", "token_type": "bearer"}')
        if req.get_header("Authorization") != "Bearer tok-1":
            raise urllib.error.HTTPError(url, 401, "x", {}, io.BytesIO(b'{"detail": "Sin sesion"}'))
        r = cliente.request(req.get_method(), ruta, content=cuerpo, headers={"Content-Type": "application/json"})
        if r.status_code >= 400:
            raise urllib.error.HTTPError(url, r.status_code, "x", {}, io.BytesIO(r.content))
        return _Respuesta(r.content)

    monkeypatch.setattr(urllib.request, "urlopen", abrir)
    return SimpleNamespace(pedidos=pedidos, gmail=_GmailFalso, sesion=sesion)


@pytest.fixture
def correo(monkeypatch):
    for k, v in {"CORREO_RESPONDER_A": RESPUESTAS, "CORREO_DOMINIOS": "ejemplo.test",
                 "CORREO_COPIA_SIEMPRE": "ivan@ejemplo.test", "CORREO_CASILLA": PLATAFORMA,
                 "CORREO_ENVIO": "plataforma", "VIP_API": API, "VIP_EMAIL": "agente@ejemplo.test",
                 "VIP_CLAVE": "clave-del-agente"}.items():
        monkeypatch.setenv(k, v)
    for v in STORAGE:
        monkeypatch.delenv(v, raising=False)
    import correo as modulo
    modulo = importlib.reload(modulo)

    def resend(*_a, **_k):
        raise AssertionError("con CORREO_ENVIO=plataforma no se va a Resend a mandar")

    monkeypatch.setattr(modulo, "pedir", resend)
    yield modulo
    # Las demás pruebas cargan el módulo de nuevo, pero por las dudas queda como sin la variable.
    monkeypatch.delenv("CORREO_ENVIO", raising=False)
    importlib.reload(modulo)


def _el_envio(plataforma):
    envios = [p for p in plataforma.pedidos if p.ruta == "/escuadron/correo/enviar"]
    assert len(envios) == 1
    return envios[0]


def test_enviar_le_pasa_a_la_plataforma_el_mismo_mail(correo, plataforma, tmp_path):
    excel = tmp_path / "precios.xlsx"
    excel.write_bytes(b"PK excel")
    id_ = correo.enviar(["santiago@ejemplo.test"], ["emilia@ejemplo.test"], "🏷️ Campañas · 21/12", "### Hoy\n\nHola",
                        nombre="Valentina", adjuntos=[str(excel)])
    # Entra con la cuenta de agente y manda con su sesión.
    assert [(p.metodo, p.ruta) for p in plataforma.pedidos] == [("POST", "/auth/login"),
                                                                ("POST", "/escuadron/correo/enviar")]
    envio = _el_envio(plataforma)
    assert envio.auth == "Bearer tok-1"
    j = envio.json
    assert set(j) == {"nombre", "para", "cc", "asunto", "texto", "html", "reply_to", "cabeceras", "adjuntos"}
    assert j["nombre"] == "Valentina · Escuadrón Lechuza"  # sin la dirección: esa la pone la plataforma
    assert j["para"] == ["santiago@ejemplo.test"]
    assert j["cc"] == ["emilia@ejemplo.test", "ivan@ejemplo.test"]  # Ivan, siempre
    assert j["asunto"] == "🏷️ Campañas · 21/12"
    assert j["texto"].startswith("### Hoy\n\nHola") and "copia siempre a Ivan" in j["texto"]
    assert j["html"] == correo.a_html(j["texto"])
    assert j["reply_to"] == [RESPUESTAS] and j["cabeceras"] == {}
    assert j["adjuntos"] == [{"nombre": "precios.xlsx", "contenido": base64.b64encode(b"PK excel").decode()}]
    # Y sale por Gmail así, con el id que acepta el archivo.
    m = plataforma.gmail.ultimo.mensaje
    assert m["From"].addresses[0].addr_spec == PLATAFORMA
    assert m["From"].addresses[0].display_name == "Valentina · Escuadrón Lechuza"
    assert m["Reply-To"] == RESPUESTAS and m["Cc"] == "emilia@ejemplo.test, ivan@ejemplo.test"
    assert [a.get_filename() for a in m.iter_attachments()] == ["precios.xlsx"]
    assert m["Message-ID"] == f"<{id_}@gmail.test>" and correo._ID_DE_MAIL.match(id_)


def test_responder_va_en_el_hilo_y_no_se_contesta_a_si_mismo(correo, plataforma, monkeypatch):
    # En el hilo está la dirección de la plataforma (CORREO_CASILLA) y la casilla vieja: ninguna va en la respuesta.
    monkeypatch.setattr(correo, "detalle", lambda _id: {
        "de": "fernanda@ejemplo.test", "para": [RESPUESTAS, PLATAFORMA],
        "cc": ["beto@ejemplo.test", "agentes.tienda@tenovastudio.com"], "recibido_en": [RESPUESTAS],
        "asunto": "Un pedido", "message_id": "<m2@mail.ejemplo.test>", "references": "<m1@mail.ejemplo.test>"})
    correo.responder("abc", "Lo anotamos.", nombre="Clara")
    j = _el_envio(plataforma).json
    assert j["nombre"] == "Clara · Escuadrón Lechuza"
    assert (j["para"], j["cc"]) == (["fernanda@ejemplo.test"], ["beto@ejemplo.test", "ivan@ejemplo.test"])
    assert j["asunto"] == "Re: Un pedido"
    assert j["cabeceras"] == {"In-Reply-To": "<m2@mail.ejemplo.test>",
                              "References": "<m1@mail.ejemplo.test> <m2@mail.ejemplo.test>"}
    m = plataforma.gmail.ultimo.mensaje
    assert m["In-Reply-To"] == "<m2@mail.ejemplo.test>"
    assert m["References"] == "<m1@mail.ejemplo.test> <m2@mail.ejemplo.test>"
    assert PLATAFORMA not in plataforma.gmail.ultimo.a


def test_responder_a_alguien_de_outlook_queda_en_el_hilo(correo, plataforma, monkeypatch):
    # Revisión del 21/12/2026: los Message-ID de Outlook/M365 y los de Resend/SES pasan de 77 caracteres y salían
    # como =?utf-8?q?=3C...=3E?=: Gmail y Outlook abrían una conversación aparte.
    from test_escuadron_correo_enviar import OUTLOOK, SES, _cabecera_cruda

    monkeypatch.setattr(correo, "detalle", lambda _id: {
        "de": "fernanda@ejemplo.test", "para": [RESPUESTAS], "cc": [], "recibido_en": [RESPUESTAS],
        "asunto": "Re: Informe", "message_id": OUTLOOK, "references": SES})
    correo.responder("abc", "Lo anotamos.", nombre="Clara")
    crudo = plataforma.gmail.ultimo.crudo
    en_respuesta, refs = _cabecera_cruda(crudo, b"In-Reply-To"), _cabecera_cruda(crudo, b"References")
    assert en_respuesta == b"In-Reply-To: " + OUTLOOK.encode()
    assert refs == b"References: " + SES.encode() + b"\r\n " + OUTLOOK.encode()
    assert b"=?" not in en_respuesta + refs


def test_si_se_llego_al_tope_del_dia_lo_dice_y_no_sale(correo, plataforma, monkeypatch):
    monkeypatch.setattr(settings, "ESCUADRON_CORREO_TOPE_DIARIO", 10)
    plataforma.sesion.previas = [{"destinatarios": 9}]
    with pytest.raises(SystemExit) as e:
        correo.enviar(["ana@ejemplo.test"], [], "🌙 Informe · 21/12", "Hola", nombre="Clara")
    assert "429" in str(e.value) and "No se mandó" in str(e.value) and "24 horas" in str(e.value)
    assert plataforma.gmail.ultimo is None


def test_lo_mandado_queda_en_el_archivo_con_el_id_de_la_plataforma(correo, plataforma, monkeypatch):
    for k, v in STORAGE.items():
        monkeypatch.setenv(k, v)
    copias = []
    monkeypatch.setattr(correo, "subir_al_storage", lambda clave, datos, **_k: copias.append((clave, json.loads(datos))))
    id_ = correo.enviar(["ana@ejemplo.test"], [], "🌙 Informe · 21/12", "Hola", nombre="Clara", archivar=True)
    assert len(copias) == 1
    clave, copia = copias[0]
    assert copia["id"] == id_ and clave.endswith(f"/{id_}.json") and copia["firma"] == "Clara"


@pytest.mark.parametrize("falta", ["VIP_API", "VIP_EMAIL", "VIP_CLAVE"])
def test_sin_la_cuenta_de_agente_no_manda_nada(correo, plataforma, monkeypatch, falta):
    monkeypatch.delenv(falta)
    with pytest.raises(SystemExit) as e:
        correo.enviar(["ana@ejemplo.test"], [], "Asunto", "Hola")
    assert falta in str(e.value) and "No se mandó" in str(e.value)
    assert plataforma.pedidos == [] and plataforma.gmail.ultimo is None


def test_con_la_clave_mal_corta_sin_mandar(correo, plataforma, monkeypatch):
    monkeypatch.setenv("VIP_CLAVE", "otra")
    with pytest.raises(SystemExit, match="401"):
        correo.enviar(["ana@ejemplo.test"], [], "Asunto", "Hola")
    assert plataforma.gmail.ultimo is None


def test_si_la_plataforma_no_lo_acepta_lo_dice(correo, plataforma):
    with pytest.raises(SystemExit) as e:
        correo.enviar(["ana@ejemplo.test"], [], "Asunto", "Hola", nombre="Clara <x@y.test>")
    assert "422" in str(e.value) and "No se mandó" in str(e.value)
    assert plataforma.gmail.ultimo is None


def test_los_adjuntos_tienen_el_tope_de_gmail(correo, plataforma, monkeypatch, tmp_path):
    assert correo.ADJUNTOS_TOPE_TOTAL_MB_PLATAFORMA * 1_000_000 == email_service.TOPE_ADJUNTOS_BYTES
    a, b = tmp_path / "a.xlsx", tmp_path / "b.pptx"
    a.write_bytes(b"x" * 600)
    b.write_bytes(b"x" * 600)
    monkeypatch.setattr(correo, "ADJUNTOS_TOPE_TOTAL_MB_PLATAFORMA", 0.001)  # 1000 bytes: cada uno entra, los dos no
    with pytest.raises(SystemExit, match="entre todos"):
        correo.enviar(["ana@ejemplo.test"], [], "Asunto", "Hola", adjuntos=[str(a), str(b)])
    assert plataforma.pedidos == []


def test_un_valor_raro_de_correo_envio_no_manda(correo, plataforma, monkeypatch):
    monkeypatch.setattr(correo, "ENVIO", "gmail")
    with pytest.raises(SystemExit, match="CORREO_ENVIO"):
        correo.enviar(["ana@ejemplo.test"], [], "Asunto", "Hola")
    assert plataforma.pedidos == []


def test_sin_la_variable_sigue_por_resend(monkeypatch):
    for k, v in {"CORREO_RESPONDER_A": RESPUESTAS, "CORREO_DOMINIOS": "ejemplo.test",
                 "CORREO_COPIA_SIEMPRE": "ivan@ejemplo.test", "CORREO_CASILLA": PLATAFORMA}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("CORREO_ENVIO", raising=False)
    import correo as modulo
    modulo = importlib.reload(modulo)
    mandados = []
    monkeypatch.setattr(modulo, "pedir", lambda metodo, ruta, cuerpo=None: mandados.append((ruta, cuerpo)) or {"id": "r-1"})
    monkeypatch.setattr(modulo, "enviar_por_la_plataforma", lambda *_a: pytest.fail("sin la variable, Resend"))
    assert modulo.enviar(["ana@ejemplo.test"], [], "Asunto", "Hola", nombre="Clara") == "r-1"
    assert mandados[0][0] == "/emails"
    assert mandados[0][1]["from"] == f"Clara · Escuadrón Lechuza <{PLATAFORMA}>"
    assert PLATAFORMA in modulo.PROPIAS and "agentes.tienda@tenovastudio.com" in modulo.PROPIAS


def test_sin_responder_a_la_respuesta_vuelve_a_la_casilla_de_gmail(correo, plataforma, monkeypatch):
    """Todo por Gmail (22/12/2026): sin CORREO_RESPONDER_A, el mail sale sin Reply-To y la respuesta vuelve al From,
    la casilla de Gmail que la plataforma lee. El script arranca igual (antes frenaba al importarse)."""
    monkeypatch.delenv("CORREO_RESPONDER_A")
    modulo = importlib.reload(correo)
    monkeypatch.setattr(modulo, "pedir", lambda *_a, **_k: pytest.fail("ni se lee ni se manda por Resend"))
    assert modulo.AGENTES_RESPONDER_A == "" and not modulo.resend_prendido()
    modulo.enviar(["santiago@ejemplo.test"], [], "🌙 Informe", "Hola", nombre="Clara")
    assert _el_envio(plataforma).json["reply_to"] == []
    m = plataforma.gmail.ultimo.mensaje
    assert m["Reply-To"] is None and m["From"].addresses[0].addr_spec == PLATAFORMA
