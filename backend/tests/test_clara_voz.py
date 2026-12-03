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
import math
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


def _pagina_ogg(paquetes: list[bytes], posicion: int, tipo: int = 0, serie: int = 1) -> bytes:
    # «OggS», versión, tipo, posición (8), serie (4), secuencia (4), CRC (4),
    # cuántos segmentos y sus largos (uno de 255 dice que el paquete sigue).
    tabla = b"".join(bytes([255] * (len(p) // 255) + [len(p) % 255]) for p in paquetes)
    return (b"OggS" + bytes([0, tipo]) + posicion.to_bytes(8, "little", signed=True) + serie.to_bytes(4, "little")
            + b"\x00\x00\x00\x00" + b"\x00\x00\x00\x00" + bytes([len(tabla)]) + tabla + b"".join(paquetes))


# Un paquete de Opus de 20 ms: TOC 0xfc (CELT de banda completa, cuadros de 20 ms, uno solo).
PAQUETE_20_MS = b"\xfc" + b"\x07" * 39


def _ogg(segundos: float, pre_skip: int = 312, *, posicion_final: int | None = None) -> bytes:
    """Un OGG/Opus como el que graba Firefox: el encabezado, los comentarios y
    páginas de 50 paquetes de 20 ms (un segundo cada una). `posicion_final`
    cambia lo que dice la última página (para mentir)."""
    cabeza = b"OpusHead" + b"\x01\x01" + pre_skip.to_bytes(2, "little") + (48_000).to_bytes(4, "little") + b"\x00\x00\x00"
    paginas = [_pagina_ogg([cabeza], 0, 2), _pagina_ogg([b"OpusTags" + b"\x00" * 8], 0)]
    cuantos = math.ceil(round(segundos * 50, 6))
    for desde in range(0, cuantos, 50):
        n = min(50, cuantos - desde)
        ultima = desde + n == cuantos
        posicion = posicion_final if ultima and posicion_final is not None else (desde + n) * 960
        paginas.append(_pagina_ogg([PAQUETE_20_MS] * n, posicion, 4 if ultima else 0))
    return b"".join(paginas)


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
    assert clara_voz.tipo_de_audio(_ogg(2.24)) == "ogg"
    assert clara_voz.duracion(_ogg(2.24), "ogg") == pytest.approx(2.24)
    # Lo que la API de audio corto de Azure no acepta.
    assert clara_voz.tipo_de_audio(_wav(1, frecuencia=44_100)) is None
    assert clara_voz.tipo_de_audio(_wav(1, canales=2)) is None
    assert clara_voz.tipo_de_audio(b"\x1aE\xdf\xa3" + b"\x00" * 100) is None  # WebM (Chrome)
    assert clara_voz.tipo_de_audio(b"OggS" + b"\x00" * 60 + b"vorbis") is None  # OGG sin Opus
    assert clara_voz.tipo_de_audio(b"") is None
    assert clara_voz.duracion_ogg(b"OggS") is None


def test_el_ogg_se_mide_por_lo_que_dura_cada_paquete_y_no_por_la_ultima_pagina():
    """La posición de la última página la escribe quien manda el audio: si
    dice medio segundo y adentro hay 58, son 58 (lo que decodifica Azure)."""
    assert clara_voz.duracion_ogg(_ogg(58, posicion_final=24_000)) == pytest.approx(58.0)
    assert clara_voz.duracion_ogg(_ogg(2, posicion_final=-1)) == pytest.approx(2.0)


def test_un_ogg_con_bytes_de_mas_o_de_menos_no_se_mide():
    """Revisión del 03/12/2026: 27 bytes de basura al final que empiezan con
    «OggS» y una posición chica hacían medir 0,5 s un audio de 58."""
    falsa = b"OggS" + bytes([0, 4]) + (24_000).to_bytes(8, "little") + b"\x01\x00\x00\x00" + b"\x00" * 9
    assert len(falsa) == 27
    # Es una página vacía: se recorre y no cambia nada; los 58 s siguen siendo 58.
    assert clara_voz.duracion_ogg(_ogg(58) + falsa) == pytest.approx(58.0)
    # Si dice que trae segmentos que no están, no es una página: no se mide.
    assert clara_voz.duracion_ogg(_ogg(58) + falsa[:26] + b"\x05") is None
    assert clara_voz.duracion_ogg(_ogg(2) + b"\x00") is None
    assert clara_voz.duracion_ogg(_ogg(2) + b"OggS") is None
    assert clara_voz.duracion_ogg(_ogg(2)[:-5]) is None  # la última página, cortada
    # Dos flujos (otra serie a mitad del archivo): no es lo que graba un navegador.
    otra = _pagina_ogg([PAQUETE_20_MS] * 10, 9_600, serie=2)
    assert clara_voz.duracion_ogg(_ogg(2) + otra) is None


@pytest.mark.parametrize("paquete, muestras", [
    (b"\xfc\x00", 960),          # CELT de 20 ms, un cuadro
    (b"\x08\x00", 960),          # SILK de 20 ms
    (b"\x19\x00\x00", 5_760),    # SILK de 60 ms, dos cuadros: 120 ms, lo máximo
    (b"\xe3\x05", 600),          # CELT de 2,5 ms, código 3 con cinco cuadros
    (b"\x1b\x02\x00", 5_760),    # SILK de 60 ms, código 3 con dos cuadros
    (b"\x1b\x03\x00", None),     # tres de 60 ms: más de 120 ms, no es Opus
    (b"\xfb\x00", None),         # código 3 sin cuadros
    (b"\xfb", None),             # código 3 sin el byte de la cuenta
    (b"", None),                 # vacío
])
def test_lo_que_dura_un_paquete_de_opus(paquete, muestras):
    assert clara_voz._muestras_del_paquete(paquete) == muestras


def test_un_paquete_que_sigue_en_la_pagina_siguiente_cuenta_una_vez():
    cabeza = b"OpusHead" + b"\x01\x01" + (312).to_bytes(2, "little") + (48_000).to_bytes(4, "little") + b"\x00\x00\x00"
    grande = b"\xfc" + b"\x01" * 299  # 300 bytes: un segmento de 255 y otro de 45
    entero = _pagina_ogg([grande], 960)
    # El mismo paquete, partido en dos páginas: la primera termina en el segmento de 255.
    primera = (b"OggS" + bytes([0, 0]) + (-1).to_bytes(8, "little", signed=True) + b"\x01\x00\x00\x00" + b"\x00" * 8
               + bytes([1, 255]) + grande[:255])
    segunda = (b"OggS" + bytes([0, 1]) + (960).to_bytes(8, "little") + b"\x01\x00\x00\x00" + b"\x00" * 8
               + bytes([1, 45]) + grande[255:])
    comienzo = _pagina_ogg([cabeza], 0, 2) + _pagina_ogg([b"OpusTags"], 0)
    assert clara_voz.duracion_ogg(comienzo + entero) == pytest.approx(0.02)
    assert clara_voz.duracion_ogg(comienzo + primera + segunda) == pytest.approx(0.02)
    # Sin los comentarios de Opus no es un OGG/Opus.
    assert clara_voz.duracion_ogg(_pagina_ogg([cabeza], 0, 2) + entero) is None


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


def test_la_mitad_suelta_de_un_emoji_no_rompe_la_voz(monkeypatch):
    """Revisión del 03/12/2026: un texto con un «surrogate» suelto (JSON
    válido, sale de partir un emoji) daba un 500 con UnicodeEncodeError:
    Pydantic no lo acepta como texto y el 422 reventaba al repetirlo en el
    error (y, si pasaba, al armar el SSML). Ahora esa mitad se saca antes y
    la frase se dice igual."""
    assert clara_voz.texto_para_decir("Listo \ud83d") == "Listo"
    assert clara_voz.texto_para_decir("\ude00 y sigo ￾￿") == "y sigo"
    assert clara_voz.texto_para_decir("Bien 😀") == "Bien 😀"  # el emoji entero, sí
    app = _app(ANA, monkeypatch)
    cuerpo = '{"texto": "Te mando un saludo \\ud83d"}'
    r = app.cliente.post("/clara/voz", content=cuerpo, headers={"content-type": "application/json"})
    assert r.status_code == 200, r.text
    assert "<voice name=\"es-UY-ValentinaNeural\">Te mando un saludo</voice>" in app.azure.pedidos[0].content.decode("utf-8")
    assert app.registrados == [(7, "clara_voz", "tts-neural", len("Te mando un saludo"))]
    # Si no queda nada: 422, como con los caracteres de control.
    r = app.cliente.post("/clara/voz", content='{"texto": "\\udc00"}', headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_la_voz_tiene_tope_de_caracteres_por_dia(monkeypatch):
    app = _app(ANA, monkeypatch, usado=19_990)
    r = app.cliente.post("/clara/voz", json={"texto": "Una frase de más de diez."})
    assert r.status_code == 429
    assert r.json() == {"detail": "Por hoy ya hablé un montón con esta voz: sigo con la del navegador.", "tope": "del_dia"}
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
    assert r.status_code == 429
    assert r.json() == {"detail": "Por hoy ya te escuché un montón: escribime y te contesto.", "tope": "del_dia"}
    assert app.azure.pedidos == []


def test_el_limite_por_minuto_no_se_confunde_con_el_tope_del_dia(monkeypatch):
    """Revisión del 03/12/2026: la página tomaba cualquier 429 como el tope
    del día (en la voz, la apagaba por toda la visita). El del límite por
    minuto (slowapi) no trae `tope`; el del día, sí."""
    app = _app(ANA, monkeypatch)
    for _ in range(30):
        assert _escuchar(app, b"hola").status_code == 415
    r = _escuchar(app, b"hola")
    assert r.status_code == 429 and "tope" not in r.json()


def test_un_ogg_que_miente_su_duracion_no_pasa_el_tope_ni_va_a_azure(monkeypatch):
    """Con 1 s libre en el día, 58 s de audio con la última página diciendo
    0,5 s, o con 27 bytes falsos al final: antes pasaba, se registraba 1 s y
    Azure recibía el audio entero."""
    falsa = b"OggS" + bytes([0, 4]) + (24_000).to_bytes(8, "little") + b"\x01\x00\x00\x00" + b"\x00" * 9
    app = _app(ANA, monkeypatch, usado=1_199)
    r = _escuchar(app, _ogg(58) + falsa)
    assert r.status_code == 413 and r.json()["detail"] == "Fue muy largo para escucharlo de una: decímelo en partes."
    r = _escuchar(app, _ogg(58, posicion_final=24_000))
    assert r.status_code == 413
    r = _escuchar(app, _ogg(30, posicion_final=24_000))
    assert r.status_code == 429
    # Bytes que no son una página: no se mide ni se manda.
    r = _escuchar(app, _ogg(30) + falsa[:26] + b"\x05")
    assert r.status_code == 415 and r.json()["detail"] == "Ese audio no lo entiendo."
    assert app.azure.pedidos == [] and app.registrados == []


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


def test_uso_de_ia_no_cuenta_caracteres_segundos_ni_busquedas_como_tokens():
    """Revisión del 03/12/2026: las filas de la voz (caracteres), el oído
    (segundos) y las búsquedas (cuántas) guardan eso en input_tokens, y el
    resumen de Administración → Uso de IA lo sumaba como «Tokens de
    entrada». El costo sí suma; los tokens, solo los de verdad. Con una base
    SQLite en memoria y la consulta de la ruta, tal cual."""
    from datetime import date, datetime, timezone
    from decimal import Decimal

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    import app.models.user  # noqa: F401  (la tabla de la clave foránea)
    from app.api.routes import admin
    from app.models.ai_usage_log import AIUsageLog

    motor = create_engine("sqlite://")
    AIUsageLog.__table__.create(motor)
    dia = datetime(2026, 12, 3, 15, tzinfo=timezone.utc)
    with Session(motor) as s:
        s.add_all([
            AIUsageLog(feature="clara", provider="anthropic", model="claude-sonnet-5", input_tokens=1_000,
                       output_tokens=200, estimated_cost_usd=Decimal("0.004"), created_at=dia),
            AIUsageLog(feature="clara_voz", provider="azure", model="tts-neural", input_tokens=20_000,
                       output_tokens=0, estimated_cost_usd=Decimal("0.3"), created_at=dia),
            AIUsageLog(feature="clara_oido", provider="azure", model="stt-corto", input_tokens=1_200,
                       output_tokens=0, estimated_cost_usd=Decimal("0.333"), created_at=dia),
            AIUsageLog(feature="clara_busqueda", provider="anthropic", model="web_search", input_tokens=2,
                       output_tokens=0, estimated_cost_usd=Decimal("0.02"), created_at=dia),
        ])
        s.commit()

        class SesionAsincrona:
            async def execute(self, consulta):
                return s.execute(consulta)

        resumen = asyncio.run(admin.ai_usage_summary(
            date_from=date(2026, 12, 1), date_to=date(2026, 12, 31), user_id=None, _=None, db=SesionAsincrona()))
    assert (resumen["total_input_tokens"], resumen["total_output_tokens"]) == (1_000, 200)
    assert resumen["total_cost_usd"] == pytest.approx(0.657)
    assert {f["feature"] for f in resumen["by_feature"]} == {"clara", "clara_voz", "clara_oido", "clara_busqueda"}
