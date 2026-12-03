"""La voz y el oído de Clara en el servidor, con Azure Speech (03/12/2026).

Ivan: «la voz debe ser lo más real» y, de Firefox, «dice Te escucho pero no
escucha nada: tiene que andar como ChatGPT, transcribiendo en el servidor».

- La voz: POST /clara/voz {texto} → el audio (MP3) de esa frase, con una voz
  neuronal de Azure (es-UY-ValentinaNeural por defecto, la de Uruguay). La
  página pide frase por frase, a medida que llega la respuesta.
- El oído: POST /clara/escuchar con el audio de un turno (OGG/Opus, lo que
  graba Firefox, o WAV PCM de 16 kHz) → el texto. Solo lo usan los
  navegadores sin reconocimiento de voz propio (o donde no anda).

Las dos cosas usan la API REST de Azure (sin el SDK, que es pesado): con
httpx, el mismo cliente que el resto del backend. La clave (AZURE_SPEECH_KEY)
la carga Ivan en Render; sin ella, las dos rutas contestan 503 y la página
sigue con la voz y el oído del navegador, como antes.

Nada se guarda: ni el audio de la persona ni el de Clara. En el log no va lo
que se dijo; en ai_usage_logs queda cuánto se usó (caracteres de voz,
segundos de audio), para los topes por día y para ver el gasto.

Lo de acá es puro donde se puede (el SSML, reconocer y medir el audio); las
pruebas cambian el transporte de httpx (`_transporte`) por uno simulado.
"""
from __future__ import annotations

import logging
import re
from xml.sax.saxutils import escape, quoteattr

import httpx

from app.core.config import settings
from app.services import ai_usage_service
from app.services.ai_usage_service import log_ai_usage
from app.services.revision_ia import inicio_del_dia

logger = logging.getLogger(__name__)

# En ai_usage_logs (Administración → Uso de IA). En la entrada van los
# caracteres dichos y los segundos escuchados.
FEATURE_VOZ = "clara_voz"
FEATURE_OIDO = "clara_oido"
PROVEEDOR = "azure"
MODELO_OIDO = "stt-corto"

# Una frase por pedido: la página corta las respuestas en frases de hasta
# 180 caracteres (lib/clara/frases.ts); esto deja margen.
MAX_TEXTO = 400

# El audio de un turno. La API de audio corto de Azure acepta hasta 60 s; la
# página corta el turno a los 30 s de voz. Un WAV de 16 kHz y 16 bits mono
# son 32 KB por segundo: 40 s, 1,28 MB.
MAX_AUDIO_SEGUNDOS = 40.0
MIN_AUDIO_SEGUNDOS = 0.3
MAX_AUDIO_BYTES = 1_400_000

# Lo que se pide a Azure: MP3 mono de 24 kHz, que todos los navegadores
# decodifican y pesa poco (6 KB por segundo).
FORMATO_DE_SALIDA = "audio-24khz-48kbitrate-mono-mp3"
# El idioma de lo que se escucha: castellano de Uruguay.
IDIOMA_DEL_OIDO = "es-UY"
VOZ_POR_DEFECTO = "es-UY-ValentinaNeural"
REGION_POR_DEFECTO = "eastus"

# Cuánto se espera a Azure (una frase tarda menos de un segundo).
TIEMPO_S = 15.0
TIEMPO_CONEXION_S = 5.0

# Un nombre de voz de Azure: «es-UY-ValentinaNeural», «es-ES-Ximena:DragonHDLatestNeural».
_VOZ = re.compile(r"^[a-z]{2,3}-[A-Z]{2}-[A-Za-z0-9]+(?::[A-Za-z0-9]+)?$")
# Una región de Azure: «eastus», «brazilsouth». Va en el nombre del servidor.
_REGION = re.compile(r"^[a-z0-9]{3,30}$")

# Las pruebas ponen acá un httpx.MockTransport: sin red.
_transporte: httpx.AsyncBaseTransport | None = None


class ErrorDeAzure(Exception):
    """Azure no contestó bien (o no se le pudo llegar). `estado`: el código
    HTTP de Azure, None si no hubo respuesta."""

    def __init__(self, mensaje: str, estado: int | None = None):
        super().__init__(mensaje)
        self.estado = estado


# ---------------------------------------------------------------------------
# La configuración
# ---------------------------------------------------------------------------

def region() -> str | None:
    """La región de Azure, en minúscula; None si no es un nombre válido."""
    valor = (settings.AZURE_SPEECH_REGION or "").strip().lower() or REGION_POR_DEFECTO
    return valor if _REGION.match(valor) else None


def voz() -> str:
    """La voz de Clara (CLARA_VOZ); si no tiene forma de voz de Azure, la de siempre."""
    valor = (settings.CLARA_VOZ or "").strip()
    if _VOZ.match(valor):
        return valor
    if valor:
        logger.warning("clara_voz: CLARA_VOZ no parece una voz de Azure; uso %s", VOZ_POR_DEFECTO)
    return VOZ_POR_DEFECTO


def modelo_de_voz(nombre: str | None = None) -> str:
    """Cómo se registra el uso: las voces HD de Azure («…:DragonHDLatestNeural») cuestan más."""
    nombre = nombre or voz()
    return "tts-neural-hd" if ":" in nombre and "hd" in nombre.split(":")[-1].lower() else "tts-neural"


def configurada() -> bool:
    """Si hay voz y oído del servidor: con la clave y una región válida."""
    return bool((settings.AZURE_SPEECH_KEY or "").strip()) and region() is not None


def _clave() -> str:
    return (settings.AZURE_SPEECH_KEY or "").strip()


# ---------------------------------------------------------------------------
# La voz
# ---------------------------------------------------------------------------

def _vale_en_xml(c: str) -> bool:
    """Si el carácter puede ir en el XML del SSML (XML 1.0): ni caracteres de
    control, ni mitades sueltas de un emoji («surrogates», que no se pueden
    pasar a UTF-8), ni U+FFFE ni U+FFFF."""
    o = ord(c)
    return o in (0x09, 0x0A, 0x0D) or 0x20 <= o <= 0xD7FF or 0xE000 <= o <= 0xFFFD or o >= 0x10000


def texto_para_decir(texto: str) -> str:
    """El texto de una frase, sin espacios de más ni lo que no va en el XML
    del SSML. Una mitad suelta de un emoji (JSON válido: "\\ud83d") llegaba
    hasta el encode a UTF-8 y daba un 500 (revisión del 03/12/2026)."""
    limpio = "".join(c if _vale_en_xml(c) else " " for c in texto or "")
    return " ".join(limpio.split())


def idioma_de(nombre_de_voz: str) -> str:
    """«es-UY-ValentinaNeural» → «es-UY»."""
    return "-".join(nombre_de_voz.split("-")[:2])


def ssml(texto: str, nombre_de_voz: str | None = None) -> str:
    """El pedido a Azure: la frase, escapada, en la voz de Clara. Puro."""
    nombre = nombre_de_voz or voz()
    return (
        f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang={quoteattr(idioma_de(nombre))}>"
        f"<voice name={quoteattr(nombre)}>{escape(texto)}</voice></speak>"
    )


def _cliente() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=_transporte,
        timeout=httpx.Timeout(TIEMPO_S, connect=TIEMPO_CONEXION_S),
        follow_redirects=False,
    )


async def sintetizar(texto: str) -> bytes:
    """El MP3 de una frase. Tira ErrorDeAzure si Azure no lo devuelve."""
    url = f"https://{region()}.tts.speech.microsoft.com/cognitiveservices/v1"
    encabezados = {
        "Ocp-Apim-Subscription-Key": _clave(),
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": FORMATO_DE_SALIDA,
        "User-Agent": "core-tienda-clara",
    }
    try:
        async with _cliente() as http:
            r = await http.post(url, content=ssml(texto).encode("utf-8"), headers=encabezados)
    except httpx.HTTPError as exc:
        raise ErrorDeAzure(f"sin respuesta ({type(exc).__name__})") from exc
    if r.status_code != 200 or not r.content:
        raise ErrorDeAzure(f"la voz contestó {r.status_code}", r.status_code)
    return r.content


# ---------------------------------------------------------------------------
# El oído
# ---------------------------------------------------------------------------

def tipo_de_audio(audio: bytes) -> str | None:
    """«ogg» (OGG con Opus adentro) o «wav» (PCM de 16 kHz, 16 bits, mono):
    lo único que acepta la API de audio corto de Azure. None para lo demás."""
    if audio[:4] == b"OggS" and b"OpusHead" in audio[:200]:
        return "ogg"
    if audio[:4] == b"RIFF" and audio[8:12] == b"WAVE":
        fmt = _fmt_del_wav(audio)
        if fmt == (1, 1, 16_000, 16):
            return "wav"
    return None


def _trozos_del_wav(audio: bytes):
    """Los trozos (id, desde, largo) de un WAV, después del encabezado RIFF."""
    i = 12
    while i + 8 <= len(audio):
        ident = audio[i:i + 4]
        largo = int.from_bytes(audio[i + 4:i + 8], "little")
        yield ident, i + 8, largo
        i += 8 + largo + (largo & 1)


def _fmt_del_wav(audio: bytes) -> tuple[int, int, int, int] | None:
    """(formato, canales, muestras por segundo, bits) del trozo «fmt »."""
    for ident, desde, largo in _trozos_del_wav(audio):
        if ident == b"fmt " and largo >= 16 and desde + 16 <= len(audio):
            d = audio[desde:desde + 16]
            return (int.from_bytes(d[0:2], "little"), int.from_bytes(d[2:4], "little"),
                    int.from_bytes(d[4:8], "little"), int.from_bytes(d[14:16], "little"))
    return None


def duracion_wav(audio: bytes) -> float | None:
    """Los segundos de un WAV de 16 kHz, 16 bits y mono, por el tamaño de sus datos."""
    for ident, desde, largo in _trozos_del_wav(audio):
        if ident == b"data":
            datos = min(largo, max(0, len(audio) - desde))
            return datos / (16_000 * 2)
    return None


# Lo que dura un cuadro de Opus según su configuración (los 5 bits altos del
# primer byte del paquete, el «TOC»; RFC 6716, §3.1), en muestras a 48 kHz:
# SILK (0 a 11) de 10, 20, 40 y 60 ms; híbrido (12 a 15) de 10 y 20 ms; CELT
# (16 a 31) de 2,5, 5, 10 y 20 ms.
_MUESTRAS_POR_CUADRO = (480, 960, 1920, 2880) * 3 + (480, 960) * 2 + (120, 240, 480, 960) * 4
# Un paquete de Opus dura como mucho 120 ms.
_MAX_MUESTRAS_POR_PAQUETE = 5_760
_ENCABEZADO_OGG = 27


def _paquetes_ogg(audio: bytes) -> list[bytes] | None:
    """Los paquetes de un OGG de un solo flujo, recorriendo las páginas desde
    el principio: cada una empieza donde termina la anterior y la última
    llega justo al final del archivo. None si sobran o faltan bytes, si algo
    no es una página o si hay más de un flujo."""
    paquetes: list[bytes] = []
    actual = bytearray()  # un paquete que sigue en la página siguiente
    serie = None
    i = 0
    while i < len(audio):
        if i + _ENCABEZADO_OGG > len(audio) or audio[i:i + 4] != b"OggS" or audio[i + 4] != 0:
            return None
        if serie is None:
            serie = audio[i + 14:i + 18]
        elif audio[i + 14:i + 18] != serie:
            return None
        cuantos = audio[i + 26]
        tabla = audio[i + _ENCABEZADO_OGG:i + _ENCABEZADO_OGG + cuantos]
        desde = i + _ENCABEZADO_OGG + cuantos
        hasta = desde + sum(tabla)
        if len(tabla) < cuantos or hasta > len(audio):
            return None
        # Un segmento de 255 bytes dice que el paquete sigue; uno más corto, que termina.
        for largo in tabla:
            actual += audio[desde:desde + largo]
            desde += largo
            if largo < 255:
                paquetes.append(bytes(actual))
                actual = bytearray()
        i = hasta
    if actual:
        paquetes.append(bytes(actual))
    return paquetes


def _muestras_del_paquete(paquete: bytes) -> int | None:
    """Lo que dura un paquete de Opus (muestras a 48 kHz), por su TOC: la
    duración del cuadro por cuántos cuadros trae (RFC 6716, §3.2). None si
    no es un paquete válido."""
    if not paquete:
        return None
    toc = paquete[0]
    codigo = toc & 0x03
    if codigo == 0:
        cuadros = 1
    elif codigo in (1, 2):
        cuadros = 2
    else:
        if len(paquete) < 2:
            return None
        cuadros = paquete[1] & 0x3F
    muestras = _MUESTRAS_POR_CUADRO[toc >> 3] * cuadros
    return muestras if 0 < muestras <= _MAX_MUESTRAS_POR_PAQUETE else None


def duracion_ogg(audio: bytes) -> float | None:
    """Los segundos de un OGG/Opus como los decodifica Azure: la suma de lo
    que dura cada paquete de audio (por su TOC), con el «pre-skip» del
    principio incluido (también se decodifica). No se usa la posición de la
    última página: la escribe quien manda el audio, y unos bytes de más al
    final con una posición chica hacían medir casi nada lo que Azure recibía
    entero (revisión del 03/12/2026). None (el pedido da 415) si el archivo
    no es un OGG de punta a punta o algún paquete no es de Opus."""
    paquetes = _paquetes_ogg(audio)
    if not paquetes or len(paquetes) < 2:
        return None
    if not paquetes[0].startswith(b"OpusHead") or not paquetes[1].startswith(b"OpusTags"):
        return None
    total = 0
    for paquete in paquetes[2:]:
        muestras = _muestras_del_paquete(paquete)
        if muestras is None:
            return None
        total += muestras
    return total / 48_000


def duracion(audio: bytes, tipo: str) -> float | None:
    return duracion_ogg(audio) if tipo == "ogg" else duracion_wav(audio)


_TIPOS_PARA_AZURE = {
    "ogg": "audio/ogg; codecs=opus",
    "wav": "audio/wav; codecs=audio/pcm; samplerate=16000",
}


async def transcribir(audio: bytes, tipo: str) -> str:
    """El texto de un turno ("" si no se entendió nada). Tira ErrorDeAzure si
    Azure no contesta bien."""
    url = f"https://{region()}.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1"
    encabezados = {
        "Ocp-Apim-Subscription-Key": _clave(),
        "Content-Type": _TIPOS_PARA_AZURE[tipo],
        "Accept": "application/json",
        "User-Agent": "core-tienda-clara",
    }
    try:
        async with _cliente() as http:
            r = await http.post(url, params={"language": IDIOMA_DEL_OIDO, "format": "simple"},
                                content=audio, headers=encabezados)
    except httpx.HTTPError as exc:
        raise ErrorDeAzure(f"sin respuesta ({type(exc).__name__})") from exc
    if r.status_code != 200:
        raise ErrorDeAzure(f"el oído contestó {r.status_code}", r.status_code)
    try:
        datos = r.json()
    except ValueError as exc:
        raise ErrorDeAzure("el oído contestó algo que no es JSON", r.status_code) from exc
    estado = datos.get("RecognitionStatus")
    if estado == "Success":
        return " ".join(str(datos.get("DisplayText") or "").split())
    # Silencio, ruido o nada que se entienda: no es un error, no dijo nada.
    if estado in ("NoMatch", "InitialSilenceTimeout", "BabbleTimeout"):
        return ""
    raise ErrorDeAzure(f"el oído no pudo ({estado})", r.status_code)


# ---------------------------------------------------------------------------
# El uso
# ---------------------------------------------------------------------------

async def usado_hoy(db, user_id: int, feature: str) -> int:
    """Los caracteres (voz) o segundos (oído) de hoy, desde las 0 h de Uruguay."""
    return await ai_usage_service.suma_de_hoy(db, user_id, feature, inicio_del_dia())


def _abrir_sesion():
    # Una sesión propia, como clara.registrar_uso: la del pedido se suelta
    # antes de hablar con Azure.
    from app.core.database import AsyncSessionLocal

    return AsyncSessionLocal()


async def registrar_uso(user_id: int | None, feature: str, modelo: str, cantidad: int) -> None:
    """Una fila en ai_usage_logs con la cantidad en la entrada. Nunca tira."""
    try:
        async with _abrir_sesion() as db:
            await log_ai_usage(db, user_id, feature, PROVEEDOR, modelo, int(cantidad), 0)
            await db.commit()
    except Exception as exc:
        logger.warning("clara_voz: no se pudo registrar el uso del usuario %s (%s)", user_id, type(exc).__name__)
