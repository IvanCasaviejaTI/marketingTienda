"""Clara, la cara del Escuadrón Lechuza: POST /clara/hablar y GET /clara/estado.

Lo que sabe Clara y cómo se arma cada pedido está en app/services/clara.py; la
página, en frontend/app/(dashboard)/clara/page.tsx.

La respuesta llega con streaming (SSE, como el debate de analytics.py): la
página empieza a decir la primera frase en voz alta mientras llega el resto.
Cada evento es una línea `data: {json}` y una en blanco:

    data: {"tipo": "texto", "texto": "¡Hola, Ivan! "}
    data: {"tipo": "fin", "motivo": "end_turn", "cortada": false, "uso": {...}}

o, si algo falla con el stream ya abierto:

    data: {"tipo": "error", "detalle": "Se cortó la comunicación con la IA."}

Lo que falla antes de abrirlo (apagada, sin clave, el tope del día, sin
permiso) es un error HTTP común, con el detalle en castellano.

En el log nunca va lo que dijo la persona ni lo que contestó Clara: solo
quién y qué tipo de error.
"""
import asyncio
import json
import logging
from datetime import datetime
from typing import Literal

import anthropic
import anyio
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import externos
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import require_permission
from app.core.rate_limit import limiter
from app.models.user import User
from app.services import clara, guia, ia_cliente
from app.services.calendario_consultas import URUGUAY

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/clara", tags=["clara"])

APAGADA = "Clara está descansando: la apagaron por un rato."
SIN_IA = "La IA no está configurada en este servidor"
NO_TE_ESCUCHE = "No te escuché bien: decímelo de nuevo."
TOPE_DEL_DIA = "Por hoy ya hablamos un montón. Mañana seguimos."
SE_CORTO = "Se cortó la comunicación con la IA."
ALGO_SALIO_MAL = "Algo salió mal."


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


def _evento(datos: dict) -> str:
    return f"data: {json.dumps(datos, ensure_ascii=False)}\n\n"


@router.get("/estado")
async def estado(
    current_user: User = Depends(require_permission("ai.clara")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Si se le puede hablar, antes de prender el micrófono. La página lo pide
    una vez al entrar."""
    tope = max(0, settings.CLARA_POR_DIA_Y_PERSONA)
    usados = await clara.usos_de_hoy(db, current_user.id) if tope else 0
    return {"activa": clara.disponible(), "tope_por_dia": tope, "usados_hoy": usados}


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
    system = clara.system(
        current_user, datetime.now(URUGUAY), secciones,
        tiene_don_tino=externos.puede_tener(current_user, "ai.don_tino"), por_voz=body.por_voz,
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
        _respuesta(system, mensajes, current_user.id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _respuesta(system: list[dict], mensajes: list[dict], user_id: int):
    """El stream de Claude, pasado a nuestros eventos.

    - Reintentos: los hace el SDK (max_retries=1) si el pedido falla antes de
      empezar (conexión, 429, 5xx). A mitad del stream no: se repetiría lo que
      ya se dijo.
    - El tiempo máximo (clara.TIEMPO_MAXIMO_S) se pone en la espera de cada
      evento y nunca alrededor de un `yield`: así corre también mientras el
      modelo razona, cuando no llega nada (el razonamiento viene omitido y el
      SDK se traga los `ping` de la API, que además evitan que salte el plazo
      de lectura).
    - Si la persona se va o toca «Callar», la página corta el pedido: se
      cancela este generador, el `async with` cierra la conexión con
      Anthropic (deja de generar y de cobrar) y el `finally` registra lo que se
      sabe del uso, blindado contra esa cancelación.
    - Siempre se mira el stop_reason antes de dar algo por bueno.
    """
    stream = None
    final = None
    dijo_algo = False
    cortada = False
    try:
        cliente = ia_cliente.cliente_anthropic().with_options(
            timeout=anthropic.Timeout(clara.TIEMPO_POR_LECTURA_S, connect=5.0), max_retries=1,
        )
        reloj = asyncio.get_running_loop()
        limite = reloj.time() + clara.TIEMPO_MAXIMO_S
        async with cliente.messages.stream(
            model=settings.MODELO_IA,
            max_tokens=clara.MAX_RESPUESTA_TOKENS,
            system=system,
            messages=mensajes,
            output_config={"effort": clara.ESFUERZO},
        ) as stream:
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

        if final is not None and final.stop_reason == "refusal" and not dijo_algo:
            yield _evento({"tipo": "texto", "texto": clara.SI_SE_NIEGA})
        motivo = final.stop_reason if final is not None else "tiempo"
        uso = final.usage if final is not None else clara.uso_parcial(stream)
        yield _evento({
            "tipo": "fin", "motivo": motivo, "cortada": cortada or motivo == "max_tokens",
            "uso": clara.resumen_de_uso(uso),
        })
    except anthropic.APIError as exc:
        # Incluye el "overloaded" a mitad del stream (llega como APIStatusError).
        logger.warning("clara: la IA falló para el usuario %s (%s)", user_id, type(exc).__name__)
        yield _evento({"tipo": "error", "detalle": SE_CORTO})
    except Exception:
        logger.exception("clara: error inesperado para el usuario %s", user_id)
        yield _evento({"tipo": "error", "detalle": ALGO_SALIO_MAL})
    finally:
        uso = final.usage if final is not None else clara.uso_parcial(stream)
        if uso is not None:
            # Aunque la persona haya cortado: lo que se generó se pagó.
            with anyio.CancelScope(shield=True):
                await clara.registrar_uso(user_id, uso)
