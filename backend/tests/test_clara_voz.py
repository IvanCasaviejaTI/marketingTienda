"""La voz y el oído de Clara en el servidor (Azure Speech, 03/12/2026).

Ivan: «la voz debe ser lo más real» y, de Firefox, «dice Te escucho pero no
escucha nada». Lo que se fija acá, sin red (Azure simulado con
httpx.MockTransport) y sin base:

- Sin la clave, las dos rutas contestan 503 y la página sigue con lo del
  navegador; el estado lo dice.
- Con la clave: el pedido a Azure (la región, la voz, el SSML escapado, el
  formato del audio), lo que vuelve y el uso registrado.
- Los frenos: permiso, apagada, largo del texto, tope por día, tamaño y
  duración del audio, formatos que Azure no acepta.
- Reconocer y medir el audio (WAV de 16 kHz y OGG/Opus) sin Azure.
"""
import asyncio
import io
import json
import wave
from types import SimpleNamespace

import httpx
import pytest

from app.services import clara_voz

CLAVE = "clave-de-azure-simulada"


def _usuario(*permisos, uid=7, nombre="Ana Tienda", super_=False):
    return SimpleNamespace(
        id=uid, full_name=nombre, permissions=list(permisos), is_superuser=super_, es_externo=False,
        empresa=None, mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True,
    )


ANA = _usuario("ai.clara")
SIN_CLARA = _usuario("ai.don_tino", uid=8)


def _wav(segundos: float, frecuencia: int = 16_000, canales: int = 1) -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(canales)
        w.setsampwidth(2)
        w.setframerate(frecuencia)
        w.writeframes(b"\x00\x01" * int(segundos * frecuencia) * canales)
    return b.getvalue()


def _pagina_ogg(posicion: int, datos: bytes) -> bytes:
    # «OggS», versión, tipo, posición (8), serie (4), secuencia (4), CRC (4), segmentos.
    return (b"OggS" + b"\x00\x02" + posicion.to_bytes(8, "little", signed=True) + b"\x01\x00\x00\x00"
            + b"\x00\x00\x00\x00" + b"\x00\x00\x00\x00" + bytes([1, len(datos)]) + datos)


def _ogg(segundos: float, pre_skip: int = 312) -> bytes:
    cabeza = b"OpusHead" + b"\x01\x01" + pre_skip.to_bytes(2, "little") + (48_000).to_bytes(4, "little") + b"\x00\x00\x00"
    return (_pagina_ogg(0, cabeza) + _pagina_ogg(0, b"OpusTags" + b"\x00" * 8)
            + _pagina_ogg(int(segundos * 48_000) + pre_skip, b"\xfc" * 40))


# ---------------------------------------------------------------------------
# Lo puro
# ---------------------------------------------------------------------------

def test_el_ssml_escapa_el_texto_y_usa_la_voz():
    s = clara_voz.ssml('Tom & Jerry <3 "hola"', "es-UY-ValentinaNeural")
    assert s.startswith("<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang=\"es-UY\">")
    assert '<voice name="es-UY-ValentinaNeural">Tom &amp; Jerry &lt;3 "hola"</voice></speak>' in s


def test_el_texto_para_decir_sin_espacios_de_mas_ni_caracteres_de_control():
    assert clara_voz.texto_para_decir("  Hola,\x00\x07  soy\n\tClara.  ") == "Hola, soy Clara."
    assert clara_voz.texto_para_decir("\x01\x02") == ""


def test_la_voz_la_region_y_el_modelo(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "CLARA_VOZ", "es-UY-ValentinaNeural")
    assert clara_voz.voz() == "es-UY-ValentinaNeural" and clara_voz.modelo_de_voz() == "tts-neural"
    monkeypatch.setattr(settings, "CLARA_VOZ", "es-ES-Ximena:DragonHDLatestNeural")
    assert clara_voz.voz() == "es-ES-Ximena:DragonHDLatestNeural" and clara_voz.modelo_de_voz() == "tts-neural-hd"
    assert clara_voz.idioma_de(clara_voz.voz()) == "es-ES"
    monkeypatch.setattr(settings, "CLARA_VOZ", "<voice name='x'>")
    assert clara_voz.voz() == clara_voz.VOZ_POR_DEFECTO
    monkeypatch.setattr(settings, "AZURE_SPEECH_KEY", CLAVE)
    monkeypatch.setattr(settings, "AZURE_SPEECH_REGION", " BrazilSouth ")
    assert clara_voz.region() == "brazilsouth" and clara_voz.configurada()
    monkeypatch.setattr(settings, "AZURE_SPEECH_REGION", "")
    assert clara_voz.region() == "eastus"
    # La región va en el nombre del servidor: nada raro.
    monkeypatch.setattr(settings, "AZURE_SPEECH_REGION", "evil.com/")
    assert clara_voz.region() is None and not clara_voz.configurada()
    monkeypatch.setattr(settings, "AZURE_SPEECH_REGION", "eastus")
    monkeypatch.setattr(settings, "AZURE_SPEECH_KEY", "   ")
    assert not clara_voz.configurada()


def test_reconoce_y_mide_el_audio():
    assert clara_voz.tipo_de_audio(_wav(1.5)) == "wav"
    assert clara_voz.duracion(_wav(1.5), "wav") == pytest.approx(1.5)
    assert clara_voz.tipo_de_audio(_ogg(2.25)) == "ogg"
    assert clara_voz.duracion(_ogg(2.25), "ogg") == pytest.approx(2.25)
    # Lo que la API de audio corto de Azure no acepta.
    assert clara_voz.tipo_de_audio(_wav(1, frecuencia=44_100)) is None
    assert clara_voz.tipo_de_audio(_wav(1, canales=2)) is None
    assert clara_voz.tipo_de_audio(b"\x1aE\xdf\xa3" + b"\x00" * 100) is None  # WebM (Chrome)
    assert clara_voz.tipo_de_audio(b"OggS" + b"\x00" * 60 + b"vorbis") is None  # OGG sin Opus
    assert clara_voz.tipo_de_audio(b"") is None
    assert clara_voz.duracion_ogg(b"OggS") is None


# ---------------------------------------------------------------------------
# Las rutas, con Azure simulado
# ---------------------------------------------------------------------------

class Azure:
    """Azure simulado: guarda los pedidos y contesta lo que se le cargó."""

    def __init__(self, voz=(200, b"ID3-audio-mp3"), oido=(200, {"RecognitionStatus": "Success", "DisplayText": "Hola Clara."})):
        self.voz = voz
        self.oido = oido
        self.pedidos: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.pedidos.append(request)
        if request.url.host.endswith(".tts.speech.microsoft.com"):
            estado, cuerpo = self.voz
            return httpx.Response(estado, content=cuerpo, headers={"content-type": "audio/mpeg"})
        if request.url.host.endswith(".stt.speech.microsoft.com"):
            estado, cuerpo = self.oido
            if isinstance(cuerpo, Exception):
                raise cuerpo
            return httpx.Response(estado, json=cuerpo)
        raise AssertionError(f"pedido inesperado a {request.url}")


def _app(usuario, monkeypatch, *, clave=CLAVE, azure=None, usado=0):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    from app.api.routes import clara as rutas
    from app.core.config import settings
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    registrados: list = []
    orden: list = []
    azure = azure or Azure()

    class SesionFalsa:
        async def scalar(self, *_a, **_k):
            return usado

        async def commit(self):
            orden.append("commit")

    async def db_falsa():
        yield SesionFalsa()

    async def usuario_actual():
        return usuario

    async def registrar(user_id, feature, modelo, cantidad):
        registrados.append((user_id, feature, modelo, cantidad))

    def manejar(request):
        orden.append("azure")
        return azure(request)

    monkeypatch.setattr(settings, "CLARA_ACTIVA", True)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-simulada")
    monkeypatch.setattr(settings, "AZURE_SPEECH_KEY", clave)
    monkeypatch.setattr(settings, "AZURE_SPEECH_REGION", "eastus")
    monkeypatch.setattr(settings, "CLARA_VOZ", "es-UY-ValentinaNeural")
    monkeypatch.setattr(settings, "CLARA_VOZ_CARACTERES_POR_DIA", 20_000)
    monkeypatch.setattr(settings, "CLARA_OIDO_SEGUNDOS_POR_DIA", 1_200)
    monkeypatch.setattr(settings, "CLARA_POR_DIA_Y_PERSONA", 150)
    monkeypatch.setattr(clara_voz, "_transporte", httpx.MockTransport(manejar))
    monkeypatch.setattr(clara_voz, "registrar_uso", registrar)
    limiter.reset()
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = db_falsa
    app.dependency_overrides[get_current_user] = usuario_actual
    return SimpleNamespace(cliente=TestClient(app), azure=azure, registrados=registrados, orden=orden)


def _escuchar(app, audio: bytes, tipo: str = "audio/ogg"):
    return app.cliente.post("/clara/escuchar", content=audio, headers={"content-type": tipo})


def test_sin_la_clave_contesta_503_y_el_estado_lo_dice(monkeypatch):
    app = _app(ANA, monkeypatch, clave="")
    r = app.cliente.post("/clara/voz", json={"texto": "Hola, soy Clara."})
    assert r.status_code == 503 and r.json()["detail"] == "La voz no está configurada en este servidor"
    r = _escuchar(app, _ogg(1.5))
    assert r.status_code == 503 and r.json()["detail"] == "El oído del servidor no está configurado"
    assert app.azure.pedidos == [] and app.registrados == []
    estado = app.cliente.get("/clara/estado").json()
    assert estado["voz_del_servidor"] is False and estado["oido_del_servidor"] is False
    # Clara sigue andando (con la voz y el oído del navegador).
    assert estado["activa"] is True


def test_con_la_clave_el_estado_lo_dice(monkeypatch):
    estado = _app(ANA, monkeypatch).cliente.get("/clara/estado").json()
    assert estado["voz_del_servidor"] is True and estado["oido_del_servidor"] is True


def test_apagada_no_habla_ni_escucha_por_el_servidor(monkeypatch):
    from app.core.config import settings

    app = _app(ANA, monkeypatch)
    monkeypatch.setattr(settings, "CLARA_ACTIVA", False)
    assert app.cliente.post("/clara/voz", json={"texto": "Hola."}).status_code == 503
    assert _escuchar(app, _ogg(1.5)).status_code == 503
    assert app.cliente.get("/clara/estado").json()["voz_del_servidor"] is False
    assert app.azure.pedidos == []


def test_sin_el_permiso_nada(monkeypatch):
    app = _app(SIN_CLARA, monkeypatch)
    assert app.cliente.post("/clara/voz", json={"texto": "Hola."}).status_code == 403
    assert _escuchar(app, _ogg(1.5)).status_code == 403
    assert app.azure.pedidos == []


def test_la_voz_de_punta_a_punta(monkeypatch):
    app = _app(ANA, monkeypatch)
    r = app.cliente.post("/clara/voz", json={"texto": "  ¡Hola,   Ana! Soy Clara & compañía.  "})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "audio/mpeg"
    assert r.headers["cache-control"] == "no-store"
    assert r.content == b"ID3-audio-mp3"
    (pedido,) = app.azure.pedidos
    assert str(pedido.url) == "https://eastus.tts.speech.microsoft.com/cognitiveservices/v1"
    assert pedido.headers["ocp-apim-subscription-key"] == CLAVE
    assert pedido.headers["content-type"] == "application/ssml+xml"
    assert pedido.headers["x-microsoft-outputformat"] == "audio-24khz-48kbitrate-mono-mp3"
    cuerpo = pedido.content.decode("utf-8")
    assert '<voice name="es-UY-ValentinaNeural">¡Hola, Ana! Soy Clara &amp; compañía.</voice>' in cuerpo
    texto = "¡Hola, Ana! Soy Clara & compañía."
    assert app.registrados == [(7, "clara_voz", "tts-neural", len(texto))]
    # La conexión a la base se suelta antes de esperar a Azure.
    assert app.orden == ["commit", "azure"]


@pytest.mark.parametrize("cuerpo", [{"texto": ""}, {"texto": "x" * 401}, {}])
def test_la_voz_valida_el_texto(monkeypatch, cuerpo):
    app = _app(ANA, monkeypatch)
    assert app.cliente.post("/clara/voz", json=cuerpo).status_code == 422
    assert app.azure.pedidos == []


def test_la_voz_con_solo_caracteres_de_control_no_va_a_azure(monkeypatch):
    app = _app(ANA, monkeypatch)
    assert app.cliente.post("/clara/voz", json={"texto": "\x01\x02 \x03"}).status_code == 422
    assert app.azure.pedidos == []


def test_la_voz_tiene_tope_de_caracteres_por_dia(monkeypatch):
    app = _app(ANA, monkeypatch, usado=19_990)
    r = app.cliente.post("/clara/voz", json={"texto": "Una frase de más de diez."})
    assert r.status_code == 429
    assert r.json()["detail"] == "Por hoy ya hablé un montón con esta voz: sigo con la del navegador."
    assert app.azure.pedidos == []
    # Lo que entra justo, entra.
    app = _app(ANA, monkeypatch, usado=19_990)
    assert app.cliente.post("/clara/voz", json={"texto": "Diez letra"}).status_code == 200


def test_si_azure_falla_la_voz_contesta_502_sin_registrar(monkeypatch):
    for azure in (Azure(voz=(401, b"")), Azure(voz=(200, b"")), Azure(voz=(500, b"error"))):
        app = _app(ANA, monkeypatch, azure=azure)
        r = app.cliente.post("/clara/voz", json={"texto": "Hola."})
        assert r.status_code == 502 and r.json()["detail"] == "La voz del servidor no anduvo."
        assert app.registrados == []


def test_si_no_se_llega_a_azure_tambien_502(monkeypatch):
    app = _app(ANA, monkeypatch, azure=Azure(oido=(200, httpx.ConnectError("sin red"))))
    r = _escuchar(app, _ogg(1.5))
    assert r.status_code == 502 and r.json()["detail"] == "No te pude escuchar: el servicio de voz no anduvo."
    assert app.registrados == []


def test_el_oido_de_punta_a_punta_con_ogg(monkeypatch):
    app = _app(ANA, monkeypatch)
    r = _escuchar(app, _ogg(2.4))
    assert r.status_code == 200, r.text
    assert r.json() == {"texto": "Hola Clara."}
    (pedido,) = app.azure.pedidos
    assert pedido.url.host == "eastus.stt.speech.microsoft.com"
    assert pedido.url.path == "/speech/recognition/conversation/cognitiveservices/v1"
    assert dict(pedido.url.params) == {"language": "es-UY", "format": "simple"}
    assert pedido.headers["content-type"] == "audio/ogg; codecs=opus"
    assert pedido.headers["ocp-apim-subscription-key"] == CLAVE
    assert pedido.content == _ogg(2.4)
    # Se cobra por segundo, redondeando para arriba.
    assert app.registrados == [(7, "clara_oido", "stt-corto", 3)]
    assert app.orden == ["commit", "azure"]


def test_el_oido_con_wav(monkeypatch):
    app = _app(ANA, monkeypatch)
    r = _escuchar(app, _wav(1.5), "audio/wav")
    assert r.status_code == 200 and r.json() == {"texto": "Hola Clara."}
    assert app.azure.pedidos[0].headers["content-type"] == "audio/wav; codecs=audio/pcm; samplerate=16000"
    assert app.registrados == [(7, "clara_oido", "stt-corto", 2)]


@pytest.mark.parametrize("estado", ["NoMatch", "InitialSilenceTimeout", "BabbleTimeout"])
def test_si_no_se_entendio_nada_devuelve_vacio(monkeypatch, estado):
    app = _app(ANA, monkeypatch, azure=Azure(oido=(200, {"RecognitionStatus": estado})))
    r = _escuchar(app, _ogg(2))
    assert r.status_code == 200 and r.json() == {"texto": ""}
    assert len(app.registrados) == 1  # Azure lo cobra igual


def test_si_azure_dice_error_el_oido_contesta_502(monkeypatch):
    app = _app(ANA, monkeypatch, azure=Azure(oido=(200, {"RecognitionStatus": "Error"})))
    assert _escuchar(app, _ogg(2)).status_code == 502
    app = _app(ANA, monkeypatch, azure=Azure(oido=(401, {"error": "clave"})))
    assert _escuchar(app, _ogg(2)).status_code == 502
    assert app.registrados == []


def test_el_audio_que_no_es_ogg_opus_ni_wav_de_16k_no_va_a_azure(monkeypatch):
    app = _app(ANA, monkeypatch)
    for audio in (b"\x1aE\xdf\xa3" + b"\x00" * 200, _wav(1, frecuencia=48_000), b"hola"):
        r = _escuchar(app, audio)
        assert r.status_code == 415 and r.json()["detail"] == "Ese audio no lo entiendo."
    assert app.azure.pedidos == []


def test_el_audio_muy_largo_o_muy_pesado_no_va_a_azure(monkeypatch):
    app = _app(ANA, monkeypatch)
    r = _escuchar(app, _wav(41), "audio/wav")  # 1,31 MB: entra en el tamaño, no en los segundos
    assert r.status_code == 413
    r = _escuchar(app, _ogg(60))
    assert r.status_code == 413
    r = _escuchar(app, b"OggS" + b"\x00" * (clara_voz.MAX_AUDIO_BYTES + 1))
    assert r.status_code == 413 and r.json()["detail"] == "Fue muy largo para escucharlo de una: decímelo en partes."
    assert app.azure.pedidos == []


def test_el_audio_cortito_no_va_a_azure(monkeypatch):
    app = _app(ANA, monkeypatch)
    r = _escuchar(app, _ogg(0.1))
    assert r.status_code == 200 and r.json() == {"texto": ""}
    assert app.azure.pedidos == [] and app.registrados == []


def test_el_oido_tiene_tope_de_segundos_por_dia(monkeypatch):
    app = _app(ANA, monkeypatch, usado=1_199)
    r = _escuchar(app, _ogg(2.5))
    assert r.status_code == 429 and r.json()["detail"] == "Por hoy ya te escuché un montón: escribime y te contesto."
    assert app.azure.pedidos == []


def test_las_rutas_estan_registradas_y_con_su_limite():
    from app.api.routes import clara as rutas
    from app.core.rate_limit import limiter

    for ruta in ("voz", "escuchar"):
        assert f"app.api.routes.clara.{ruta}" in limiter._route_limits
    assert {"/clara/voz", "/clara/escuchar"} <= {r.path for r in rutas.router.routes}


def test_el_uso_queda_en_una_fila_con_su_costo(monkeypatch):
    filas = []

    class Sesion:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

        def add(self, fila):
            filas.append(fila)

        async def commit(self):
            pass

    monkeypatch.setattr(clara_voz, "_abrir_sesion", Sesion)
    asyncio.run(clara_voz.registrar_uso(7, "clara_voz", "tts-neural", 1_000))
    asyncio.run(clara_voz.registrar_uso(7, "clara_oido", "stt-corto", 3_600))
    assert [(f.feature, f.provider, f.model, f.input_tokens) for f in filas] == [
        ("clara_voz", "azure", "tts-neural", 1_000), ("clara_oido", "azure", "stt-corto", 3_600)]
    # US$15 el millón de caracteres y US$1 la hora.
    assert float(filas[0].estimated_cost_usd) == pytest.approx(0.015)
    assert float(filas[1].estimated_cost_usd) == pytest.approx(1.0, abs=0.001)

    def rota():
        raise RuntimeError("sin base")

    monkeypatch.setattr(clara_voz, "_abrir_sesion", rota)
    asyncio.run(clara_voz.registrar_uso(7, "clara_voz", "tts-neural", 10))  # no tira


def test_la_suma_de_hoy_cuenta_la_entrada_de_esa_funcion_desde_las_0_h():
    from app.services import ai_usage_service

    consultas = []

    class Sesion:
        async def scalar(self, consulta):
            consultas.append(consulta)
            return 321

    from datetime import datetime, timezone

    assert asyncio.run(ai_usage_service.suma_de_hoy(Sesion(), 7, "clara_voz", datetime(2026, 12, 3, tzinfo=timezone.utc))) == 321
    sql = str(consultas[0])
    assert "sum(ai_usage_logs.input_tokens)" in sql and "ai_usage_logs.feature" in sql
    assert "ai_usage_logs.created_at >=" in sql


def test_lo_del_entorno_de_pruebas_sigue_sin_clave_de_azure():
    """El entorno de pruebas (IA simulada) no tiene la clave: Clara habla con
    la voz del navegador. Nada en el repo la trae."""
    from app.core.config import Settings

    assert Settings.model_fields["AZURE_SPEECH_KEY"].default == ""
    assert Settings.model_fields["AZURE_SPEECH_REGION"].default == "eastus"
    assert Settings.model_fields["CLARA_VOZ"].default == "es-UY-ValentinaNeural"
    assert json.dumps(clara_voz.FORMATO_DE_SALIDA) == '"audio-24khz-48kbitrate-mono-mp3"'
