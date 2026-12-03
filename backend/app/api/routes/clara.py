"""Clara, la cara del Escuadrón Lechuza: POST /clara/hablar, GET /clara/estado
y, desde el 03/12/2026, su voz y su oído del servidor: POST /clara/voz y POST
/clara/escuchar.

Lo que sabe Clara y cómo se arma cada pedido está en app/services/clara.py; la
voz y el oído (Azure Speech), en app/services/clara_voz.py; la página, en
frontend/app/(dashboard)/clara/page.tsx.

La respuesta llega con streaming (SSE, como el debate de analytics.py): la
página empieza a decir la primera frase en voz alta mientras llega el resto.
Cada evento es una línea `data: {json}` y una en blanco:

    data: {"tipo": "texto", "texto": "¡Hola, Ivan! "}
    data: {"tipo": "fin", "motivo": "end_turn", "cortada": false, "uso": {...}, "fuentes": [...]}

o, si algo falla con el stream ya abierto:

    data: {"tipo": "error", "detalle": "Se cortó la comunicación con la IA."}

`fuentes` está solo si Clara buscó en internet y citó páginas
({"titulo", "url"}).

Lo que falla antes de abrirlo (apagada, sin clave, el tope del día, sin
permiso) es un error HTTP común, con el detalle en castellano.

En el log nunca va lo que dijo la persona ni lo que contestó Clara: solo
quién y qué tipo de error. El audio no se guarda en ningún lado.
"""
import asyncio
import contextlib
import json
import logging
import math
from datetime import datetime
from typing import Literal

import anthropic
import anyio
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import externos
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import require_permission
from app.core.rate_limit import limiter
from app.models.user import User
from app.services import clara, clara_voz, guia, ia_cliente
from app.services.calendario_consultas import URUGUAY

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/clara", tags=["clara"])

APAGADA = "Clara está descansando: la apagaron por un rato."
SIN_IA = "La IA no está configurada en este servidor"
NO_TE_ESCUCHE = "No te escuché bien: decímelo de nuevo."
TOPE_DEL_DIA = "Por hoy ya hablamos un montón. Mañana seguimos."
SE_CORTO = "Se cortó la comunicación con la IA."
ALGO_SALIO_MAL = "Algo salió mal."
VOZ_NO_CONFIGURADA = "La voz no está configurada en este servidor"
OIDO_NO_CONFIGURADO = "El oído del servidor no está configurado"
TOPE_DE_VOZ = "Por hoy ya hablé un montón con esta voz: sigo con la del navegador."
TOPE_DE_OIDO = "Por hoy ya te escuché un montón: escribime y te contesto."
LA_VOZ_NO_ANDUVO = "La voz del servidor no anduvo."
EL_OIDO_NO_ANDUVO = "No te pude escuchar: el servicio de voz no anduvo."
AUDIO_MUY_LARGO = "Fue muy largo para escucharlo de una: decímelo en partes."
AUDIO_RARO = "Ese audio no lo entiendo."

# Errores de la API al abrir el pedido que pueden ser por la búsqueda web (la
# organización no la tiene habilitada): se repite sin la herramienta. Solo si
# así anda era la búsqueda y se la apaga; si no, el problema es otro (un
# historial que la API no acepta, MODELO_IA mal escrito, una clave sin
# permiso) y la búsqueda queda como estaba.
_RECHAZOS_DE_LA_HERRAMIENTA = (anthropic.BadRequestError, anthropic.PermissionDeniedError, anthropic.NotFoundError)


class Turno(BaseModel):
    # Nada de "system": en los modelos que aceptan mensajes de sistema en el
    # medio de la conversación sería una puerta para meter instrucciones con
    # autoridad de sistema.
    rol: Literal["user", "assistant"]
    texto: str = Field(..., max_length=clara.MAX_MENSAJE)


class PedidoClara(BaseModel):
    mensaje: str = Field(..., min_length=1, max_length=clara.MAX_MENSAJE)
    # Se usan los últimos clara.MAX_HISTORIAL.
    historial: list[Turno] = Field(default_factory=list, max_length=clara.MAX_TURNOS)
    # Si lo dijo con la voz (llega dictado, con posibles errores) o lo escribió.
    por_voz: bool = False


class PedidoDeVoz(BaseModel):
    # Una frase: la página corta la respuesta en frases y pide de a una.
    texto: str = Field(..., min_length=1, max_length=clara_voz.MAX_TEXTO)

    @field_validator("texto", mode="before")
    @classmethod
    def _solo_lo_que_se_puede_decir(cls, valor):
        # Antes de validarlo: una mitad suelta de un emoji ("\ud83d", JSON
        # válido) Pydantic no la acepta como texto, y el 422 reventaba con un
        # 500 al devolverla en el error (revisión del 03/12/2026). Se saca acá.
        return clara_voz.texto_para_decir(valor) if isinstance(valor, str) else valor


def _evento(datos: dict) -> str:
    return f"data: {json.dumps(datos, ensure_ascii=False)}\n\n"


@router.get("/estado")
async def estado(
    current_user: User = Depends(require_permission("ai.clara")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Si se le puede hablar, antes de prender el micrófono, y si tiene la voz
    y el oído del servidor. La página lo pide una vez al entrar."""
    tope = max(0, settings.CLARA_POR_DIA_Y_PERSONA)
    usados = await clara.usos_de_hoy(db, current_user.id) if tope else 0
    del_servidor = bool(settings.CLARA_ACTIVA) and clara_voz.configurada()
    return {
        "activa": clara.disponible(), "tope_por_dia": tope, "usados_hoy": usados,
        "voz_del_servidor": del_servidor, "oido_del_servidor": del_servidor,
        # Si puede buscar en internet (lo dice «¿Qué pasa con lo que digo?»).
        "busqueda_web": clara.disponible() and clara.con_busqueda(),
    }


@router.post("/hablar")
# Lo mismo que Don Tino: nadie habla más de 15 veces por minuto. Lo que de
# verdad frena el gasto es el tope por día (CLARA_POR_DIA_Y_PERSONA).
@limiter.limit("15/minute")
async def hablar(
    request: Request,
    body: PedidoClara,
    current_user: User = Depends(require_permission("ai.clara")),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    if not settings.CLARA_ACTIVA:
        raise HTTPException(status_code=503, detail=APAGADA)
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=503, detail=SIN_IA)
    texto = body.mensaje.strip()
    if len(texto) < 2:
        raise HTTPException(status_code=422, detail=NO_TE_ESCUCHE)
    # Un freno blando: dos pedidos a la vez pueden pasarse por uno, y no hace
    # falta candado.
    tope = settings.CLARA_POR_DIA_Y_PERSONA
    if tope > 0 and await clara.usos_de_hoy(db, current_user.id) >= tope:
        raise HTTPException(status_code=429, detail=TOPE_DEL_DIA)

    # Qué partes de la guía puede usar quien habla. Es una ayuda: si no se
    # pudiera saber, Clara contesta igual.
    try:
        secciones = [s.titulo for s in guia.secciones_para(current_user, await guia.tiene_local(db, current_user))]
    except Exception:
        secciones = None
    # La búsqueda web, con lo que le queda hoy a esta persona (CLARA_BUSQUEDAS_POR_DIA).
    restantes = None
    tope_de_busquedas = settings.CLARA_BUSQUEDAS_POR_DIA
    if tope_de_busquedas > 0 and clara.con_busqueda():
        restantes = tope_de_busquedas - await clara.busquedas_de_hoy(db, current_user.id)
    herramientas = clara.herramientas(restantes)
    system = clara.system(
        current_user, datetime.now(URUGUAY), secciones,
        tiene_don_tino=externos.puede_tener(current_user, "ai.don_tino"), por_voz=body.por_voz,
        busca=bool(herramientas),
    )
    mensajes = clara.mensajes([t.model_dump() for t in body.historial], texto)
    # La sesión del pedido (Depends(get_db)) vive hasta que se termina de
    # mandar la respuesta: FastAPI cierra las dependencias con `yield`
    # después del stream. Sin este commit, la conexión quedaba tomada («idle
    # in transaction») mientras Clara habla, hasta 40 s por turno. Así vuelve
    # al pool; `current_user` se sigue pudiendo usar (expire_on_commit=False)
    # y el uso se registra con una sesión propia (clara.registrar_uso).
    await db.commit()
    return StreamingResponse(
        _respuesta(system, mensajes, current_user.id, herramientas),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sin_la_busqueda(system: list[dict]) -> list[dict]:
    """El sistema de una respuesta que se repite sin la herramienta: el bloque
    de la conversación dice que no puede buscar."""
    viejo = system[-1]["text"]
    nuevo = viejo.split("\nPodés buscar en internet")[0] + (
        "\nAhora no podés buscar en internet: si te piden algo muy actual, decí que no lo podés buscar.")
    return [*system[:-1], {**system[-1], "text": nuevo}]


async def _respuesta(system: list[dict], mensajes: list[dict], user_id: int, herramientas: list[dict] | None = None):
    """El stream de Claude, pasado a nuestros eventos.

    - Reintentos: los hace el SDK (max_retries=1) si el pedido falla antes de
      empezar (conexión, 429, 5xx). A mitad del stream no: se repetiría lo que
      ya se dijo.
    - La búsqueda web: si la API rechaza el pedido al abrirlo y llevaba la
      herramienta, se repite una vez sin ella; si así anda, por una hora no
      se ofrece (si tampoco anda, era otra cosa y la búsqueda sigue).
      Si la API pausa el turno (pause_turn, una búsqueda larga), se le
      devuelve lo que llegó para que siga, hasta clara.MAX_VUELTAS.
    - El tiempo máximo (clara.TIEMPO_MAXIMO_S) se pone en la espera de cada
      evento y nunca alrededor de un `yield`: así corre también mientras el
      modelo razona o busca, cuando no llega nada (el razonamiento viene
      omitido y el SDK se traga los `ping` de la API, que además evitan que
      salte el plazo de lectura).
    - Si la persona se va o toca «Callar», la página corta el pedido: se
      cancela este generador, el `async with` cierra la conexión con
      Anthropic (deja de generar y de cobrar) y el `finally` registra lo que se
      sabe del uso, blindado contra esa cancelación.
    - Siempre se mira el stop_reason antes de dar algo por bueno.
    """
    stream = None
    final = None
    usos: list = []
    busquedas = 0
    fuentes: list[dict] = []
    dijo_algo = False
    cortada = False
    try:
        cliente = ia_cliente.cliente_anthropic().with_options(
            timeout=anthropic.Timeout(clara.TIEMPO_POR_LECTURA_S, connect=5.0), max_retries=1,
        )
        reloj = asyncio.get_running_loop()
        limite = reloj.time() + clara.TIEMPO_MAXIMO_S
        pedido = {
            "model": settings.MODELO_IA,
            "max_tokens": clara.MAX_RESPUESTA_TOKENS,
            "system": system,
            "messages": mensajes,
            "output_config": {"effort": clara.ESFUERZO},
        }
        if herramientas:
            pedido["tools"] = herramientas
        for _vuelta in range(clara.MAX_VUELTAS):
            final = None
            async with contextlib.AsyncExitStack() as pila:
                try:
                    stream = await pila.enter_async_context(cliente.messages.stream(**pedido))
                except _RECHAZOS_DE_LA_HERRAMIENTA as exc:
                    if "tools" not in pedido or dijo_algo:
                        raise
                    logger.warning("clara: la API rechazó el pedido con la búsqueda web (%s); pruebo sin ella",
                                   type(exc).__name__)
                    pedido = {k: v for k, v in pedido.items() if k != "tools"}
                    pedido["system"] = _sin_la_busqueda(pedido["system"])
                    # Si sin la herramienta también falla, el problema es otro:
                    # el error sigue de largo y la búsqueda no se toca.
                    stream = await pila.enter_async_context(cliente.messages.stream(**pedido))
                    clara.apagar_busqueda()
                while True:
                    restante = limite - reloj.time()
                    if restante <= 0:
                        cortada = True
                        break
                    try:
                        # Solo la espera del próximo evento, sin ningún `yield` adentro.
                        async with asyncio.timeout(restante) as plazo:
                            evento = await anext(stream)
                    except StopAsyncIteration:
                        break
                    except TimeoutError:
                        if not plazo.expired():
                            raise
                        cortada = True
                        break
                    if evento.type == "content_block_delta" and evento.delta.type == "text_delta" and evento.delta.text:
                        dijo_algo = True
                        yield _evento({"tipo": "texto", "texto": evento.delta.text})
                if not cortada:
                    final = await stream.get_final_message()
            # La vuelta terminó: su uso ya se sabe (entero o lo que llegó).
            uso_de_la_vuelta = final.usage if final is not None else clara.uso_parcial(stream)
            usos.append(uso_de_la_vuelta)
            busquedas += clara.busquedas_de(uso_de_la_vuelta)
            stream = None
            if final is not None:
                fuentes += [f for f in clara.fuentes_de(final.content) if f["url"] not in {x["url"] for x in fuentes}]
            if cortada or final is None or final.stop_reason != "pause_turn":
                break
            # La API pausó el turno (una búsqueda larga): se le devuelve lo que
            # llegó, tal cual, y sigue donde quedó.
            pedido = {**pedido, "messages": [*pedido["messages"], {"role": "assistant", "content": final.content}]}

        if final is not None and final.stop_reason == "refusal" and not dijo_algo:
            yield _evento({"tipo": "texto", "texto": clara.SI_SE_NIEGA})
        motivo = final.stop_reason if final is not None else "tiempo"
        fin = {
            "tipo": "fin", "motivo": motivo,
            "cortada": cortada or motivo in ("max_tokens", "pause_turn"),
            "uso": clara.resumen_de_uso(clara.uso_sumado(usos)),
        }
        if fuentes:
            fin["fuentes"] = fuentes[:clara.MAX_FUENTES]
        yield _evento(fin)
    except anthropic.APIError as exc:
        # Incluye el "overloaded" a mitad del stream (llega como APIStatusError).
        logger.warning("clara: la IA falló para el usuario %s (%s)", user_id, type(exc).__name__)
        yield _evento({"tipo": "error", "detalle": SE_CORTO})
    except Exception:
        logger.exception("clara: error inesperado para el usuario %s", user_id)
        yield _evento({"tipo": "error", "detalle": ALGO_SALIO_MAL})
    finally:
        # La vuelta que quedó a medias (la persona cortó, o falló la IA).
        if stream is not None:
            usos.append(final.usage if final is not None else clara.uso_parcial(stream))
        uso = clara.uso_sumado(usos)
        if uso is not None or busquedas:
            # Aunque la persona haya cortado: lo que se generó se pagó.
            with anyio.CancelScope(shield=True):
                if uso is not None:
                    await clara.registrar_uso(user_id, uso)
                await clara.registrar_busquedas(user_id, busquedas)


# ---------------------------------------------------------------------------
# La voz y el oído del servidor (Azure Speech)
# ---------------------------------------------------------------------------

def _tope_del_dia(detalle: str) -> JSONResponse:
    """El 429 del tope del día de la voz o del oído. Dice que es el del día
    (`tope`): el límite por minuto también es un 429 (el de slowapi, sin ese
    campo), y la página no tiene que tomar un apuro como el tope del día
    (apagaba la voz realista por toda la visita; revisión del 03/12/2026)."""
    return JSONResponse(status_code=429, content={"detail": detalle, "tope": "del_dia"})


def _del_servidor_o_503(no_configurado: str) -> None:
    if not settings.CLARA_ACTIVA:
        raise HTTPException(status_code=503, detail=APAGADA)
    if not clara_voz.configurada():
        raise HTTPException(status_code=503, detail=no_configurado)


@router.post("/voz")
# Una respuesta son de 1 a 8 frases, y la página pide la siguiente mientras
# suena la anterior. Lo que frena el gasto es el tope de caracteres por día.
@limiter.limit("60/minute")
async def voz(
    request: Request,
    body: PedidoDeVoz,
    despues: BackgroundTasks,
    current_user: User = Depends(require_permission("ai.clara")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """El audio (MP3) de una frase, con la voz neuronal de Clara. No se
    guarda: va directo a la página. El uso se registra después de mandarlo
    (la frase sale antes)."""
    _del_servidor_o_503(VOZ_NO_CONFIGURADA)
    texto = clara_voz.texto_para_decir(body.texto)
    if not texto:
        raise HTTPException(status_code=422, detail=NO_TE_ESCUCHE)
    tope = settings.CLARA_VOZ_CARACTERES_POR_DIA
    if tope > 0 and await clara_voz.usado_hoy(db, current_user.id, clara_voz.FEATURE_VOZ) + len(texto) > tope:
        return _tope_del_dia(TOPE_DE_VOZ)
    # Como en /hablar: la conexión a la base vuelve al pool antes de esperar a Azure.
    await db.commit()
    nombre = clara_voz.voz()
    try:
        audio = await clara_voz.sintetizar(texto)
    except clara_voz.ErrorDeAzure as exc:
        logger.warning("clara: la voz de Azure falló para el usuario %s (%s)", current_user.id, exc)
        raise HTTPException(status_code=502, detail=LA_VOZ_NO_ANDUVO) from None
    despues.add_task(clara_voz.registrar_uso, current_user.id, clara_voz.FEATURE_VOZ, clara_voz.modelo_de_voz(nombre), len(texto))
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


async def _leer_con_tope(request: Request, tope: int) -> bytes:
    """El cuerpo del pedido, sin aceptar más de `tope` bytes (413): se corta
    apenas se pasa, sin leer el resto."""
    declarado = request.headers.get("content-length")
    if declarado and declarado.isdigit() and int(declarado) > tope:
        raise HTTPException(status_code=413, detail=AUDIO_MUY_LARGO)
    partes: list[bytes] = []
    total = 0
    async for parte in request.stream():
        total += len(parte)
        if total > tope:
            raise HTTPException(status_code=413, detail=AUDIO_MUY_LARGO)
        partes.append(parte)
    return b"".join(partes)


@router.post("/escuchar")
# Un turno por pedido: nadie habla más de 30 veces por minuto.
@limiter.limit("30/minute")
async def escuchar(
    request: Request,
    current_user: User = Depends(require_permission("ai.clara")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """El texto de un turno dicho (el cuerpo es el audio: OGG/Opus o WAV PCM
    de 16 kHz). Para los navegadores sin reconocimiento de voz propio, como
    Firefox. El audio no se guarda: se pasa a Azure y se suelta."""
    _del_servidor_o_503(OIDO_NO_CONFIGURADO)
    audio = await _leer_con_tope(request, clara_voz.MAX_AUDIO_BYTES)
    tipo = clara_voz.tipo_de_audio(audio)
    segundos = clara_voz.duracion(audio, tipo) if tipo else None
    if tipo is None or segundos is None:
        raise HTTPException(status_code=415, detail=AUDIO_RARO)
    if segundos > clara_voz.MAX_AUDIO_SEGUNDOS:
        raise HTTPException(status_code=413, detail=AUDIO_MUY_LARGO)
    if segundos < clara_voz.MIN_AUDIO_SEGUNDOS:
        return {"texto": ""}
    cobrados = max(1, math.ceil(segundos))
    tope = settings.CLARA_OIDO_SEGUNDOS_POR_DIA
    if tope > 0 and await clara_voz.usado_hoy(db, current_user.id, clara_voz.FEATURE_OIDO) + cobrados > tope:
        return _tope_del_dia(TOPE_DE_OIDO)
    await db.commit()
    try:
        texto = await clara_voz.transcribir(audio, tipo)
    except clara_voz.ErrorDeAzure as exc:
        logger.warning("clara: el oído de Azure falló para el usuario %s (%s)", current_user.id, exc)
        raise HTTPException(status_code=502, detail=EL_OIDO_NO_ANDUVO) from None
    finally:
        del audio
    await clara_voz.registrar_uso(current_user.id, clara_voz.FEATURE_OIDO, clara_voz.MODELO_OIDO, cobrados)
    return {"texto": texto[:clara.MAX_MENSAJE]}
