"""La oficina del Escuadrón Lechuza (14/12/2026; antes Clara, en /clara):

- GET /escuadron: los ocho, con qué está haciendo cada uno, lo que entregó
  hoy y su cartel si algo se trabó; si es la hora del almuerzo; cuántas cosas
  hay en la biblioteca, y si se les puede hablar (el tope del día y cuántas
  van). La oficina lo pide al entrar y cada minuto.
- PUT /escuadron/estado/{agente}: un agente avisa desde la nube qué está
  haciendo y por cuántos minutos (permiso escuadron.contar, de las cuentas de
  agente), y si quiere, lo que entregó (con un enlace a una pantalla de la
  plataforma) o un cartel. Pasado ese rato, vuelve a lo de siempre; la
  entrega se ve hasta que termina el día y el cartel, tres días.
- POST /escuadron/alerta/{agente}/leida: «Ya lo leí» del cartel (29/12/2026; un admin o la cuenta de
  agente). Lo saca sin tocar el estado, y el mismo texto no vuelve a prenderse ese día.
- GET /escuadron/archivo y /escuadron/archivo/item: la biblioteca (el
  archivo del Escuadrón: sus PR, sus cambios, sus mails y, desde el 30/12/2026,
  lo que estudió cada uno, con su fuente; los mails, solo el equipo de Tienda
  Inglesa). Con `agente`, lo de uno solo (su biblioteca). Lo que estudió cada
  uno vive en el Drive de las lechuzas (31/12/2026): si no contesta, la lista
  lo dice en `aviso` y una lección abierta da 503. Ver
  app/services/escuadron_archivo.py y app/services/biblioteca.py.
- GET /escuadron/pizarra (con `vista=abierta`, la de la pantalla: sin lo
  terminado) y /escuadron/pizarra/terminados (lo terminado, en la biblioteca).
  Ver app/services/escuadron_pizarra.py.
- GET /escuadron/pueden-pedir: quiénes le pueden pedir cambios al Escuadrón
  (0119; los nombres, solo el equipo de Tienda Inglesa). Ver
  app/services/escuadron_pizarra.py.
- POST /escuadron/{agente}/hablar: se le escribe a uno.
- POST /escuadron/correo/enviar: el «buzón de salida» del Escuadrón (21/12/2026). Las rutinas (solo la
  cuenta de agente) le pasan un mail ya armado y sale con el proveedor de la plataforma
  (app/services/email_service.py, enviar_mail): su dominio de envío venció y su nube no llega a un SMTP. Desde el
  31/12/2026 las imágenes del HTML que son del repo o de la plataforma van adentro del mail, para que Outlook de
  escritorio las muestre (app/services/imagenes_del_correo.py).
- POST /escuadron/correo/copia (31/12/2026): la copia de un mail ya mandado para la biblioteca (sin direcciones,
  nunca Clientes VIP), al Drive del Escuadrón. Antes correo.py la subía al Storage con su clave. Solo la cuenta de
  agente.
- GET /escuadron/correo/recibidos, POST /escuadron/correo/recibidos/leer y GET /escuadron/correo/recibidos/{id}:
  el «buzón de entrada» (22/12/2026: «¿no podemos hacer todo por Gmail?»). Las rutinas (solo la cuenta de agente)
  leen por acá la casilla de Gmail del Escuadrón, que la plataforma lee por IMAP
  (app/services/correo_gmail.py): la lista desde una fecha, sin texto, y los mails enteros por su id («gm-…»).
- POST /escuadron/pizarra/decision-por-mail: la palabra clave de Ivan por mail (22/12/2026), que vale lo
  mismo que el botón de la tarjeta. La pasa la rutina del correo (solo la cuenta de agente); el servidor
  verifica el mail en la casilla de Gmail. Ver app/services/decision_por_correo.py.
- GET /escuadron/uso y /escuadron/uso/contactos: lo que la gente hace en la plataforma, por área y sin nombres, y
  a quién de Tienda le puede escribir el dueño de un área (22/12/2026: la cuenta de agente o un admin). Ver
  app/services/escuadron_uso.py.

Quiénes son, qué está haciendo cada uno y cómo se arma cada conversación está
en app/services/escuadron.py; la oficina, en
frontend/app/(dashboard)/escuadron/page.tsx.

La respuesta llega con streaming (SSE, como el debate de analytics.py): la
pantalla la muestra a medida que llega. Cada evento es una línea
`data: {json}` y una en blanco:

    data: {"tipo": "texto", "texto": "¡Hola, Ivan! "}
    data: {"tipo": "fin", "motivo": "end_turn", "cortada": false, "uso": {...}, "fuentes": [...]}

o, si algo falla con el stream ya abierto:

    data: {"tipo": "error", "detalle": "Se cortó la comunicación con la IA."}

`fuentes` está solo si buscó en internet y citó páginas ({"titulo", "url"}).

Lo que falla antes de abrirlo (apagado, sin clave, el tope del día, sin
permiso) es un error HTTP común, con el detalle en castellano.

En el log nunca va lo que dijo la persona ni lo que contestó el integrante:
solo quién y qué tipo de error.
"""
import asyncio
import base64
import binascii
import contextlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Literal

import anthropic
import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import externos
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, require_any_permission, require_permission
from app.core.rate_limit import ip_de_quien_pide, limiter
from app.models.audit_log import AuditLog
from app.models.user import User
from app.services import (
    agentes, biblioteca, correo_gmail, decision_por_correo, email_service, escuadron, escuadron_archivo,
    escuadron_mundo, escuadron_pizarra, escuadron_uso, guia, ia_cliente, imagenes_del_correo,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/escuadron", tags=["escuadron"])

PUEDE_ENTRAR = require_permission("escuadron.oficina")
# La pizarra la escriben los agentes (Valentina anota lo que le piden) y los admins.
ESCRIBE_EN_LA_PIZARRA = require_any_permission("escuadron.contar", "platform.admin")
# Y la leen quienes entran a la oficina y quienes la escriben: la cuenta de agente de las rutinas
# (escuadron.contar, sin la oficina) no podía leer los pedidos de cambios que tiene que seguir (la
# prueba de la rutina de los pedidos de día, 15/12/2026: «Permiso requerido: escuadron.oficina»).
PERMISOS_DE_TODA_LA_PIZARRA = ("escuadron.oficina", "escuadron.contar", "platform.admin")
LEE_LA_PIZARRA = require_any_permission(*PERMISOS_DE_TODA_LA_PIZARRA)
SIN_LA_PIZARRA = "Permiso requerido: escuadron.oficina o escuadron.pedir"


def lee_toda_la_pizarra(usuario) -> bool:
    """Si ve la pizarra entera: quien entra a la oficina, la cuenta de agente de las rutinas o un admin. Pura."""
    return externos.puede_alguno(usuario, PERMISOS_DE_TODA_LA_PIZARRA)


async def la_pizarra_o_sus_pedidos(current_user: User = Depends(get_current_user)) -> User:
    """Quien ve la pizarra entera o quien puede pedirle cambios al Escuadrón (Ivan, 21/12/2026: el permiso alcanza
    solo): sin la oficina, ve y responde solo sus pedidos («Tus pedidos»)."""
    if lee_toda_la_pizarra(current_user) or escuadron_pizarra.puede_pedir_cambios(current_user):
        return current_user
    raise HTTPException(status_code=403, detail=SIN_LA_PIZARRA)


SIN_LA_OFICINA = "Permiso requerido: escuadron.oficina"
SOLO_A_QUIEN_TOMA_LOS_PEDIDOS = "Sin entrar a la oficina, tu pedido se lo contás a Clara, en «Tus pedidos»."


async def la_oficina_o_quien_pide(current_user: User = Depends(get_current_user)) -> User:
    """Quien entra a la oficina o quien puede pedirle cambios al Escuadrón sin entrar: ese le habla a Clara desde
    «Tus pedidos» (escuadron.puede_hablarle; la revisión del 21/12/2026: con el permiso solo y sin un ayudante en
    sus pantallas, no tenía dónde pedir y terminaba mandado al mail)."""
    if escuadron.entra_a_la_oficina(current_user) or escuadron_pizarra.puede_pedir_cambios(current_user):
        return current_user
    raise HTTPException(status_code=403, detail=SIN_LA_OFICINA)


# Lo que llega por mail lo anota solo la cuenta de agente de las rutinas: son ellas las que leen el correo y
# miran que el mail venga verificado, y estas rutas actúan a nombre de quien escribió. Una persona pide en el
# chat o en la pizarra. escuadron.contar solo no alcanza (lo tienen también personas admin y lo tiene
# cualquier superadmin): hace falta la cuenta de agente (escuadron_pizarra.es_cuenta_de_agente).
_CUENTA_QUE_CUENTA = require_permission("escuadron.contar")
SOLO_CUENTAS_DE_AGENTE = "Esto lo hace la cuenta de agente de las rutinas, que lee el mail."


async def solo_las_rutinas(current_user: User = Depends(_CUENTA_QUE_CUENTA)) -> User:
    if not escuadron_pizarra.es_cuenta_de_agente(current_user):
        raise HTTPException(status_code=403, detail=SOLO_CUENTAS_DE_AGENTE)
    return current_user

APAGADO = "Ahora no están atendiendo: apagaron las conversaciones por un rato."
SIN_IA = "La IA no está configurada en este servidor"
NO_SE_ENTIENDE = "No te entendí bien: escribímelo de nuevo."
TOPE_DEL_DIA = "Por hoy ya hablamos un montón. Mañana seguimos."
NO_ESTA = "Ese integrante no está en el Escuadrón."
NO_ESTA_EN_EL_ARCHIVO = "Eso no está en la biblioteca."
SE_CORTO = "Se cortó la comunicación con la IA."
ALGO_SALIO_MAL = "Algo salió mal."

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
    texto: str = Field(..., max_length=escuadron.MAX_MENSAJE)


class PedidoAlIntegrante(BaseModel):
    mensaje: str = Field(..., min_length=1, max_length=escuadron.MAX_MENSAJE)
    # Se usan los últimos escuadron.MAX_HISTORIAL.
    historial: list[Turno] = Field(default_factory=list, max_length=escuadron.MAX_TURNOS)


class EnLaPizarra(BaseModel):
    lado: Literal["pedido", "plan"]
    titulo: str = Field(..., min_length=2, max_length=escuadron_pizarra.MAX_TITULO)
    detalle: str = Field("", max_length=escuadron_pizarra.MAX_DETALLE)
    quien: str | None = Field(None, max_length=escuadron_pizarra.MAX_QUIEN)
    estado: Literal["anotado", "en_curso", "hecho"] = "anotado"


class CambioEnLaPizarra(BaseModel):
    titulo: str | None = Field(None, min_length=2, max_length=escuadron_pizarra.MAX_TITULO)
    detalle: str | None = Field(None, max_length=escuadron_pizarra.MAX_DETALLE)
    quien: str | None = Field(None, max_length=escuadron_pizarra.MAX_QUIEN)
    estado: Literal["anotado", "plan_listo", "aprobado", "en_curso", "para_ivan", "hecho", "descartado"] | None = None
    # Los pedidos de cambios (0116): el plan que arma el Escuadrón y el PR cuando está hecho.
    plan: str | None = Field(None, max_length=escuadron_pizarra.MAX_PLAN)
    pr: str | None = Field(None, max_length=300)
    # Qué pasó con la decisión de Ivan (0117): la cuenta el Escuadrón al hacerla.
    decision_resultado: Literal["hecha", "no_se_pudo"] | None = None
    decision_nota: str | None = Field(None, max_length=escuadron_pizarra.MAX_NOTA)
    # La decisión que hizo (el `decision_at` que leyó en la pizarra): si ya no es la vigente, 409 y no se marca.
    decision_at: datetime | None = None


class RespuestaAlPlan(BaseModel):
    ok: bool
    comentario: str = Field("", max_length=escuadron_pizarra.MAX_RESPUESTA)


class PedidoPorCorreo(BaseModel):
    """Lo que anota la rutina del agente que recibió un pedido de cambio por mail (0118)."""
    agente: str = Field(..., min_length=2, max_length=20)
    de: str = Field(..., min_length=3, max_length=255)  # quien escribió (el mail verificado)
    titulo: str = Field(..., min_length=2, max_length=escuadron_pizarra.MAX_TITULO)
    que_pide: str = Field(..., min_length=2, max_length=escuadron_pizarra.MAX_DETALLE)
    por_que: str = Field("", max_length=1000)
    pantalla: str | None = Field(None, max_length=120)
    correo_id: str = Field(..., min_length=1, max_length=escuadron_pizarra.MAX_CORREO_ID,
                           pattern=escuadron_pizarra.PATRON_CORREO_ID)
    casilla: str = Field(..., min_length=3, max_length=escuadron_pizarra.MAX_CASILLA,
                         pattern=escuadron_pizarra.PATRON_CASILLA)


class VincularCorreo(BaseModel):
    """Un pedido que ya estaba y después llegó también por mail (0118): quién escribió, el mail y su casilla."""
    de: str = Field(..., min_length=3, max_length=255)
    correo_id: str = Field(..., min_length=1, max_length=escuadron_pizarra.MAX_CORREO_ID,
                           pattern=escuadron_pizarra.PATRON_CORREO_ID)
    casilla: str = Field(..., min_length=3, max_length=escuadron_pizarra.MAX_CASILLA,
                         pattern=escuadron_pizarra.PATRON_CASILLA)


class RespuestaPorCorreo(BaseModel):
    """Quien pidió el cambio contestó el mail del plan (0118)."""
    de: str = Field(..., min_length=3, max_length=255)
    ok: bool
    comentario: str = Field("", max_length=escuadron_pizarra.MAX_RESPUESTA)


class AdjuntoDelCorreo(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=email_service.MAX_NOMBRE_ADJUNTO)
    # El archivo en base64: el tope de todos juntos (TOPE_ADJUNTOS_BYTES) en base64, con aire.
    contenido: str = Field(..., min_length=1, max_length=(email_service.TOPE_ADJUNTOS_BYTES * 4) // 3 + 1_000)


class CorreoDelEscuadron(BaseModel):
    """Un mail del Escuadrón, ya armado (21/12/2026). La dirección del remitente no viene: es la de la
    plataforma; `nombre` es solo el nombre que se ve («Clara · Escuadrón Lechuza»)."""
    nombre: str | None = Field(None, max_length=email_service.MAX_NOMBRE)
    para: list[str] = Field(..., min_length=1, max_length=email_service.MAX_DESTINATARIOS)
    cc: list[str] = Field(default_factory=list, max_length=email_service.MAX_DESTINATARIOS)
    asunto: str = Field(..., min_length=1, max_length=email_service.MAX_ASUNTO)
    texto: str = Field(..., min_length=1, max_length=email_service.MAX_TEXTO_BYTES)
    html: str | None = Field(None, max_length=email_service.MAX_HTML_BYTES)
    reply_to: list[str] = Field(default_factory=list, max_length=email_service.MAX_RESPONDER_A)
    # Solo In-Reply-To y References (las del hilo): cualquier otra, 422.
    cabeceras: dict[str, str] = Field(default_factory=dict, max_length=2)
    adjuntos: list[AdjuntoDelCorreo] = Field(default_factory=list, max_length=10)
    # «Salir a preguntar» (22/12/2026, EQUIPO.md «Hablar con la gente»): el dueño de un área (su clave) le escribe a
    # alguien que la usa. El servidor mira que sea una sola persona de Tienda a quien se le puede escribir, sin
    # adjuntos, un mail nuevo, y que ni a esa persona ni a ese dueño les haya tocado ya su pregunta de la semana.
    pregunta_de: str | None = Field(None, min_length=2, max_length=20)


class DecisionDeIvan(BaseModel):
    decision: Literal["a_pruebas", "a_produccion", "no"]


class DecisionPorMail(BaseModel):
    """La palabra clave de Ivan en un mail (22/12/2026): qué mail (el id de la casilla de Gmail, «gm-…», el de
    `correo.py leer`), qué decisión y de qué PR; con `pedido_id`, la tarjeta de la pizarra. Lo demás lo mira el
    servidor en el mail."""
    correo_id: str = Field(..., min_length=1, max_length=escuadron_pizarra.MAX_CORREO_ID,
                           pattern=escuadron_pizarra.PATRON_CORREO_ID)
    decision: Literal["a_pruebas", "a_produccion", "no"]
    pr: int = Field(..., ge=1, le=10_000_000)
    pedido_id: int | None = Field(None, ge=1, le=escuadron_pizarra.MAX_ID)


class Aviso(BaseModel):
    estado: Literal["trabajando", "buscando", "atento", "descansando"]
    que_hace: str = Field("", max_length=escuadron.MAX_QUE_HACE)
    minutos: int = Field(60, ge=1, le=escuadron.MAX_MINUTOS)
    # Lo que entregó (queda en su escritorio hasta que termina el día; «» lo
    # saca) y a qué pantalla lleva. Sin entrega, no se toca la de antes.
    entrega: str | None = Field(None, max_length=escuadron.MAX_ENTREGA)
    enlace: str | None = Field(None, max_length=escuadron.MAX_ENLACE)
    # El cartel de algo que se trabó («» lo saca). Una entrega nueva lo saca
    # solo, salvo que venga en el mismo aviso.
    alerta: str | None = Field(None, max_length=escuadron.MAX_ALERTA)
    # Solo si ahora está haciendo esto («Pensando el pedido #12»); si no, 409 y
    # no se toca nada (escuadron.sigue_haciendo). Lo usa `pedidos.py plan` para
    # que dejen de pensar ese pedido sin pisarles otro.
    si_hace: str | None = Field(None, min_length=1, max_length=escuadron.MAX_QUE_HACE)


NO_HACE_ESO = "Ahora no está haciendo eso: no se cambió nada."


def _evento(datos: dict) -> str:
    return f"data: {json.dumps(datos, ensure_ascii=False)}\n\n"


def _integrante_o_404(agente: str) -> escuadron.Integrante:
    integrante = escuadron.POR_CLAVE.get(agente)
    if integrante is None:
        raise HTTPException(status_code=404, detail=NO_ESTA)
    return integrante


def _hora(momento: datetime | None) -> str | None:
    return momento.isoformat() if momento is not None else None


def _como_json(integrante: escuadron.Integrante, estado: escuadron.Estado) -> dict:
    return {
        "clave": integrante.clave, "nombre": integrante.nombre, "oficio": integrante.oficio,
        "que_hace_en_el_equipo": integrante.que_hace,
        "estado": estado.estado, "que_hace": estado.que_hace,
        "desde": _hora(estado.desde), "hasta": _hora(estado.hasta), "avisado": estado.avisado,
        "entrega": estado.entrega, "alerta": estado.alerta,
    }


@router.get("")
async def oficina(
    current_user: User = Depends(PUEDE_ENTRAR),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Los ocho y qué está haciendo cada uno, y si se les puede hablar."""
    ahora = escuadron.hora_de_ahora()
    estados = await escuadron.leer_estados(db, ahora)
    # Lo que decide cada uno cuando no trabaja (dónde está, qué hace y lo que viene): lo dibuja el navegador.
    mundo = escuadron_mundo.mundo_de_ahora(estados, ahora)
    return {
        "integrantes": [{**_como_json(i, estados[i.clave]), "mundo": mundo.get(i.clave)}
                        for i in escuadron.INTEGRANTES],
        "ahora": ahora.isoformat(),
        "almuerzo": escuadron.es_almuerzo(ahora),
        # Lo de la base y las lecciones del Drive (de memoria: la oficina pregunta cada minuto y nunca espera al Drive).
        "archivo_total": (await escuadron_archivo.total(db, escuadron_archivo.ve_correos(current_user))
                          + await biblioteca.cuantas_ahora()),
        "chat": await _el_chat(db, current_user),
    }


async def _el_chat(db: AsyncSession, usuario: User) -> dict:
    """Si se les puede hablar ahora: el chat prendido, el tope del día y lo que ya usó esa persona."""
    tope = max(0, settings.ESCUADRON_POR_DIA_Y_PERSONA)
    usados = await escuadron.usos_de_hoy(db, usuario.id) if tope else 0
    return {
        "activo": escuadron.disponible(), "tope_por_dia": tope, "usados_hoy": usados,
        "busqueda_web": escuadron.disponible() and escuadron.con_busqueda(),
    }


@router.get("/para-pedir")
async def para_pedir(
    current_user: User = Depends(la_oficina_o_quien_pide),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Con quién habla quien pide un cambio desde «Tus pedidos» (Clara, escuadron.QUIEN_TOMA_LOS_PEDIDOS) y si se
    le puede hablar ahora. Sin lo que dejó hoy ni su cartel: eso es de la oficina."""
    integrante = escuadron.POR_CLAVE[escuadron.QUIEN_TOMA_LOS_PEDIDOS]
    estados = await escuadron.leer_estados(db, escuadron.hora_de_ahora())
    return {
        "integrante": {**_como_json(integrante, estados[integrante.clave]), "entrega": None, "alerta": None},
        "chat": await _el_chat(db, current_user),
    }


@router.put("/estado/{agente}")
@limiter.limit("60/minute")
async def avisar(
    request: Request,
    agente: str,
    body: Aviso,
    current_user: User = Depends(require_permission("escuadron.contar")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Un agente avisa qué está haciendo, por cuántos minutos (y, si quiere, lo
    que entregó o un cartel). Con `si_hace`, solo si ahora está haciendo eso:
    si no, 409 y queda como estaba."""
    integrante = _integrante_o_404(agente)
    try:
        # El enlace se mira antes de tocar nada: si es un link de afuera, 422 con el porqué.
        estado = await escuadron.avisar(db, integrante, body.estado, body.que_hace, body.minutos,
                                        escuadron.hora_de_ahora(), current_user.id,
                                        entrega=body.entrega, enlace=body.enlace, alerta=body.alerta,
                                        si_hace=body.si_hace)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if estado is None:
        raise HTTPException(status_code=409, detail=NO_HACE_ESO)
    return _como_json(integrante, estado)


# «Ya lo leí» del cartel rojo (Ivan, 29/12/2026: «ya entendí, una vez lo leo, basta»): quien administra
# el Escuadrón (un admin, o la cuenta de agente, que ya lo podía sacar con el PUT de arriba).
SACA_LA_ALERTA = require_any_permission("platform.admin", "escuadron.contar")
NO_HAY_ALERTA = "No tiene ningún cartel para sacar."


@router.post("/alerta/{agente}/leida")
@limiter.limit("30/minute")
async def alerta_leida(
    request: Request,
    agente: str,
    current_user: User = Depends(SACA_LA_ALERTA),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Saca el cartel de su escritorio y lo anota como leído: si el agente lo repite con el mismo texto
    el mismo día, no vuelve a prenderse (escuadron.alerta_ya_leida). No le cambia el estado, lo que está
    haciendo ni lo que entregó. 404 si no tiene cartel."""
    integrante = _integrante_o_404(agente)
    ahora = escuadron.hora_de_ahora()
    if not await escuadron.leer_alerta(db, integrante, ahora):
        raise HTTPException(status_code=404, detail=NO_HAY_ALERTA)
    estados = await escuadron.leer_estados(db, ahora)
    return _como_json(integrante, estados[integrante.clave])


@router.get("/pizarra")
async def pizarra(
    vista: Literal["todo", "abierta"] = "todo",
    mios: bool = False,
    current_user: User = Depends(la_pizarra_o_sus_pedidos),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """La pizarra de la oficina: lo que nos pidieron y el plan. Sin `vista`, todo (lo terminado también), como la
    leen las rutinas (pedidos.py) y el publicador. Con `vista=abierta`, la de la pantalla: solo lo abierto, y
    cuántas cosas terminadas hay en la biblioteca (Ivan, 21/12/2026: lo terminado «ocupa espacio al pedo»).
    Quien no entra a la oficina y puede pedir cambios (Ivan, 21/12/2026: el permiso alcanza solo) ve solo sus
    pedidos, con su plan, cómo van y los botones para aprobarlo («Tus pedidos»), con `vista` o sin ella; con `mios`,
    cualquiera ve solo los suyos."""
    ve_nombres = escuadron_archivo.ve_correos(current_user)
    solo_de = current_user.id if mios or not lee_toda_la_pizarra(current_user) else None
    if vista == "abierta":
        return await escuadron_pizarra.leer_abierta(db, ve_nombres, current_user, solo_de=solo_de)
    return await escuadron_pizarra.leer(db, ve_nombres, current_user, solo_de=solo_de)


@router.get("/pizarra/terminados")
async def pizarra_terminados(
    pagina: int = Query(1, ge=1, le=1_000),
    q: str = Query("", max_length=100),
    resaltar: int | None = Query(None, ge=1),
    current_user: User = Depends(LEE_LA_PIZARRA),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Lo terminado de la pizarra (hecho o descartado), para la biblioteca: «Pedidos terminados», del más reciente
    al más viejo. Con `resaltar`, ese pedido aparte: el aviso de la campanita (/escuadron?pedido=N) de un pedido
    que ya terminó abre la biblioteca en él. Es de la oficina: en «Tus pedidos», lo terminado de quien pidió viene
    con sus pedidos (GET /escuadron/pizarra?mios=true)."""
    return await escuadron_pizarra.terminados(db, escuadron_archivo.ve_correos(current_user), current_user,
                                              pagina=pagina, q=q, resaltar=resaltar)


@router.get("/pueden-pedir")
async def pueden_pedir(
    current_user: User = Depends(LEE_LA_PIZARRA),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Quiénes le pueden pedir cambios al Escuadrón (0119; Ivan, 20/12/2026: «agregar el listado de personas
    habilitadas»): {total, nombres, puede_pedir, puede_sumar}. Los nombres los ve solo el equipo de Tienda, como
    quién pidió cada cosa en la pizarra; a los demás les llega `nombres: null` y cuántos son."""
    return await escuadron_pizarra.quienes_pueden_pedir(db, escuadron_archivo.ve_correos(current_user), current_user)


@router.post("/pizarra", status_code=201)
@limiter.limit("30/minute")
async def anotar_en_la_pizarra(
    request: Request,
    body: EnLaPizarra,
    current_user: User = Depends(ESCRIBE_EN_LA_PIZARRA),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        fila = await escuadron_pizarra.anotar(db, body.lado, body.titulo, body.detalle, body.quien, body.estado)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    await db.commit()
    return escuadron_pizarra.como_json(fila, escuadron_archivo.ve_correos(current_user))


@router.patch("/pizarra/{fila_id}")
@limiter.limit("30/minute")
async def cambiar_en_la_pizarra(
    request: Request,
    fila_id: int,
    body: CambioEnLaPizarra,
    current_user: User = Depends(ESCRIBE_EN_LA_PIZARRA),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        fila = await escuadron_pizarra.cambiar(db, fila_id, **body.model_dump(exclude_unset=True))
    except escuadron_pizarra.DecisionCambiada as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except escuadron_pizarra.SoloIvan as exc:
        # Lo que el Escuadrón le propone a Ivan lo aprueba solo él (la revisión del 22/12/2026).
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if fila is None:
        raise HTTPException(status_code=404, detail="Eso no está en la pizarra.")
    await db.commit()
    return escuadron_pizarra.como_json(fila, escuadron_archivo.ve_correos(current_user), current_user)


@router.post("/pizarra/{fila_id}/respuesta")
@limiter.limit("30/minute")
async def responder_el_plan(
    request: Request,
    fila_id: int,
    body: RespuestaAlPlan,
    current_user: User = Depends(la_pizarra_o_sus_pedidos),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Quien pidió el cambio (o un admin) aprueba el plan del Escuadrón o pide cambiarle algo
    (Ivan, 15/12/2026: «ahí Emi dice che, me parece ok…»). Quien no entra a la oficina responde solo los suyos (un
    pedido de otro, 404). Lo que se publica lo sigue decidiendo Ivan."""
    try:
        fila = await escuadron_pizarra.responder_plan(db, fila_id, current_user, body.ok, body.comentario,
                                                      solo_suyos=not lee_toda_la_pizarra(current_user))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    if fila is None:
        raise HTTPException(status_code=404, detail="Eso no está en la pizarra.")
    await db.commit()
    return escuadron_pizarra.como_json(fila, escuadron_archivo.ve_correos(current_user), current_user)


@router.post("/pizarra/{fila_id}/decision")
@limiter.limit("30/minute")
async def decidir(
    request: Request,
    fila_id: int,
    body: DecisionDeIvan,
    current_user: User = Depends(PUEDE_ENTRAR),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Ivan decide un pedido hecho: A PRUEBAS, A PRODUCCIÓN o NO (Ivan, 15/12/2026: «tendría que haber
    un lugar para que yo dé el ok o no»). Solo él (settings.QUIEN_PUBLICA_ID). Lo hace el Escuadrón."""
    try:
        fila = await escuadron_pizarra.decidir(db, fila_id, current_user, body.decision)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    if fila is None:
        raise HTTPException(status_code=404, detail="Eso no está en la pizarra.")
    await db.commit()
    return escuadron_pizarra.como_json(fila, escuadron_archivo.ve_correos(current_user), current_user)


@router.post("/pizarra/decision-por-mail")
@limiter.limit("30/minute")
async def decidir_por_mail(
    request: Request,
    body: DecisionPorMail,
    current_user: User = Depends(solo_las_rutinas),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """La palabra clave de Ivan por mail, como si hubiera tocado el botón (Ivan, 22/12/2026: «NO ENTIENDO POR QUÉ no
    pueden publicar desde el mail, me parece cualquiera»): la pasa la rutina del correo (solo la cuenta de agente) y
    la hace el publicador en unos minutos, como la del botón. El servidor lee el mail en la casilla de Gmail del
    Escuadrón (por IMAP) y mira él mismo que sea de Ivan (el sello de Google), reciente, no un reenvío, con esa
    palabra clave sola en la primera línea, sobre ese PR y sin otra palabra suya más nueva
    (app/services/decision_por_correo.py). Si el PR no tiene tarjeta (los de la noche), se arma, solo si el
    Escuadrón lo mandó por mail.

    Devuelve la tarjeta, con `nueva` (false: ese mail ya se había aplicado y no se volvió a poner) y
    `tarjeta_nueva`. 422 si el mail no decide eso (el detalle dice por qué; queda en el AuditLog), también si el id
    es de Resend (un mail viejo: que Ivan conteste el mail nuevo) o si el mail no está en la casilla; 503 si falta
    configurar algo en Render (SMTP_USER y SMTP_PASSWORD, QUIEN_PUBLICA_CORREOS) o Gmail no deja entrar por IMAP; 502
    si Gmail no contestó."""
    # Antes de cualquier rollback (que vence la cuenta): para anotar lo que no se aplicó.
    agente = SimpleNamespace(id=current_user.id)
    try:
        hecho = await decision_por_correo.aplicar(db, current_user, body.correo_id, body.decision, body.pr,
                                                  body.pedido_id)
    except decision_por_correo.NoSeAplica as exc:
        with contextlib.suppress(Exception):
            await db.rollback()
        await decision_por_correo.anotar_rechazo(db, agente, body.correo_id, body.decision, body.pr, exc)
        raise HTTPException(status_code=exc.codigo, detail=exc.motivo) from None
    await db.commit()
    logger.info("decision por mail: aplicada (correo=%s pr=%s decision=%s tarjeta=%s nueva=%s)", body.correo_id,
                body.pr, body.decision, getattr(hecho.fila, "id", None), hecho.nueva)
    return {**escuadron_pizarra.como_json(hecho.fila, escuadron_archivo.ve_correos(current_user), current_user),
            "nueva": hecho.nueva, "tarjeta_nueva": hecho.tarjeta_nueva}


@router.post("/pizarra/pedidos-por-correo", status_code=201)
@limiter.limit("30/minute")
async def anotar_pedido_por_correo(
    request: Request,
    body: PedidoPorCorreo,
    current_user: User = Depends(solo_las_rutinas),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Un pedido de cambio que le llegó por mail a un agente (Ivan, 20/12/2026: «lo sumen al tablero»): queda
    en la pizarra a nombre de quien escribió, como los del chat. Si es el mismo mail, devuelve el que ya estaba
    («nuevo»: false). 403 si quien escribió no tiene cuenta o no puede pedir cambios (ni admin ni el permiso
    escuadron.pedir, 0119; el detalle dice qué hacer)."""
    if body.agente not in escuadron.POR_CLAVE:
        raise HTTPException(status_code=422, detail=NO_ESTA)
    try:
        fila, nuevo = await escuadron_pizarra.pedir_cambio_por_correo(
            db, body.agente, body.de, body.titulo, body.que_pide, body.por_que, body.pantalla,
            body.correo_id, body.casilla)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    await db.commit()
    return {**escuadron_pizarra.como_json(fila, escuadron_archivo.ve_correos(current_user), current_user),
            "nuevo": nuevo}


@router.post("/pizarra/{fila_id}/vincular-correo")
@limiter.limit("30/minute")
async def vincular_el_correo(
    request: Request,
    fila_id: int,
    body: VincularCorreo,
    current_user: User = Depends(solo_las_rutinas),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Un pedido que ya estaba en la pizarra y después llegó también por mail: se le engancha ese mail (el hilo
    decide a quién le llega el plan), solo si lo escribió quien pidió el pedido o un admin (0118)."""
    try:
        fila = await escuadron_pizarra.vincular_correo(db, fila_id, body.de, body.correo_id, body.casilla)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if fila is None:
        raise HTTPException(status_code=404, detail="Eso no está en la pizarra.")
    await db.commit()
    return escuadron_pizarra.como_json(fila, escuadron_archivo.ve_correos(current_user), current_user)


@router.post("/pizarra/{fila_id}/respuesta-por-correo")
@limiter.limit("30/minute")
async def responder_el_plan_por_correo(
    request: Request,
    fila_id: int,
    body: RespuestaPorCorreo,
    current_user: User = Depends(solo_las_rutinas),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Quien pidió el cambio (o un admin) contestó por mail el plan: lo aprueba o pide cambiarle algo, igual
    que con los botones de la pizarra (Ivan, 20/12/2026: «una vez que la persona le da el ok al plan…»)."""
    try:
        fila = await escuadron_pizarra.responder_plan_por_correo(db, fila_id, body.de, body.ok, body.comentario)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    if fila is None:
        raise HTTPException(status_code=404, detail="Eso no está en la pizarra.")
    await db.commit()
    return escuadron_pizarra.como_json(fila, escuadron_archivo.ve_correos(current_user), current_user)


SIN_SERVICIO_DE_MAIL = ("La plataforma no tiene un servicio de mail configurado (EMAIL_PROVIDER y los datos de "
                        "SMTP en Render): no se mandó.")
_UNA_DIRECCION = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
# Lo que pesan los adjuntos en base64 como mucho (el tope, un tercio más, con aire): se mira antes de decodificarlos.
_TOPE_BASE64 = (email_service.TOPE_ADJUNTOS_BYTES * 4) // 3 + 10_000


def _sin_direcciones(texto: str) -> str:
    return _UNA_DIRECCION.sub("[dirección]", texto or "")


CORREO_ENVIADO = decision_por_correo.CORREO_ENVIADO
NO_SE_PUDO_MIRAR_EL_TOPE = ("No se pudo mirar cuántos mails del Escuadrón salieron en las últimas 24 horas (la base "
                            "no contestó). No se mandó: probá de nuevo en un rato.")


def _cuantos(details) -> int:
    """Los destinatarios de una fila del AuditLog; 0 si no se entiende. Pura."""
    try:
        return max(0, int((details or {}).get("destinatarios") or 0))
    except (AttributeError, TypeError, ValueError):
        return 0


async def destinatarios_en_24_horas(db: AsyncSession, ahora: datetime | None = None) -> int:
    """Cuántos destinatarios tuvieron los mails del Escuadrón de las últimas 24 horas, según el AuditLog: los de
    todas las cuentas de agente, porque el cupo de Gmail es uno solo, el de la casilla de la plataforma."""
    desde = (ahora or datetime.now(timezone.utc)) - timedelta(hours=24)
    filas = (await db.execute(
        select(AuditLog.details).where(AuditLog.action == CORREO_ENVIADO, AuditLog.created_at >= desde)
    )).scalars().all()
    return sum(_cuantos(d) for d in filas)


@router.post("/correo/enviar")
@limiter.limit("120/hour")
async def enviar_correo(
    request: Request,
    body: CorreoDelEscuadron,
    current_user: User = Depends(solo_las_rutinas),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """El «buzón de salida» del Escuadrón (21/12/2026): una rutina pasa el mail ya armado (para, cc, asunto, texto,
    HTML, responder a, las cabeceras del hilo y los adjuntos en base64) y sale con el proveedor de la plataforma.
    Sale de la dirección de la plataforma: de la rutina, solo el nombre que se ve. Solo la cuenta de agente.

    Devuelve {"id", "message_id", "proveedor"}: `id` es el que va al archivo del Escuadrón (letras, números y
    guiones); `message_id`, el Message-ID que se le puso (por SMTP). 503 sin servicio de mail; 422 si el mail no
    sirve así; 413 si los adjuntos pesan de más; 429 si con este mail se pasa el tope del día; 502 si el proveedor
    no lo aceptó. En el AuditLog queda cuántos destinatarios y el asunto recortado, sin direcciones.

    El tope del día (revisión del 21/12/2026): Gmail cuenta los destinatarios en una ventana de 24 horas y, si se
    pasa, deja la casilla sin mandar hasta un día, y de esa casilla salen también la contraseña olvidada y los
    avisos. El freno por hora vive en memoria y vuelve a cero con cada deploy; este se suma del AuditLog (los
    destinatarios de las últimas 24 horas) y deja aire para lo demás: ESCUADRON_CORREO_TOPE_DIARIO.

    Las imágenes (31/12/2026; Ivan: «a través de la computadora, no se pueden ver las fotos»): las del HTML que son
    de este repo en GitHub o de la plataforma se bajan y van adentro del mail (imagenes_del_correo.incrustar), con la
    conexión a la base ya suelta. La que no se puede bajar queda con su dirección y un link: el mail sale igual."""
    if not email_service.email_configurado():
        raise HTTPException(status_code=503, detail=SIN_SERVICIO_DE_MAIL)
    if sum(len(a.contenido) for a in body.adjuntos) > _TOPE_BASE64:
        raise HTTPException(status_code=413, detail=(
            f"Los adjuntos pesan más de {email_service.TOPE_ADJUNTOS_BYTES // 1_000_000} MB entre todos "
            "(Gmail corta en 25): no se mandó."))
    adjuntos = []
    for a in body.adjuntos:
        try:
            contenido = base64.b64decode(a.contenido, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=422, detail=f"El adjunto «{a.nombre[:80]}» no viene en base64.") from None
        adjuntos.append(email_service.Adjunto(a.nombre, contenido))
    destinatarios = len({d.strip().lower() for d in body.para + body.cc})
    if body.pregunta_de is not None:
        # «Salir a preguntar»: los frenos van acá, no solo en el texto de las rutinas (la revisión del 22/12/2026).
        if body.pregunta_de not in escuadron.POR_CLAVE:
            raise HTTPException(status_code=422, detail=NO_ESTA)
        problema = escuadron_uso.problema_de_la_pregunta(body.para, body.cc, len(body.adjuntos), body.cabeceras)
        if problema:
            raise HTTPException(status_code=422, detail=f"{problema} No se mandó.")
        no = await escuadron_uso.por_que_no_se_puede_preguntar(db, body.para[0], body.pregunta_de)
        if no is not None:
            codigo, motivo = no
            raise HTTPException(status_code=codigo, detail=f"{motivo} No se mandó.")
    try:
        ya_salieron = await destinatarios_en_24_horas(db)
        # Se suelta la conexión mientras se manda (con adjuntos, Gmail tarda). Commit y no rollback: el rollback
        # vencería a current_user, que se usa después para el AuditLog.
        await db.commit()
    except Exception as exc:  # noqa: BLE001  (sin poder contar, mejor no mandar que agotar el cupo de Gmail)
        logger.warning("escuadron: no se pudo mirar el tope del día del correo (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail=NO_SE_PUDO_MIRAR_EL_TOPE) from None
    tope = settings.ESCUADRON_CORREO_TOPE_DIARIO
    if ya_salieron + destinatarios > tope:
        raise HTTPException(status_code=429, detail=(
            f"En las últimas 24 horas los mails del Escuadrón ya fueron a {ya_salieron} destinatarios y este va a "
            f"{destinatarios}: el tope es {tope} por día (ESCUADRON_CORREO_TOPE_DIARIO), para que Gmail no deje a la "
            "plataforma sin la contraseña olvidada ni los avisos. No se mandó: se libera a medida que pasan las 24 "
            "horas de los anteriores."))
    try:
        imagenes = await imagenes_del_correo.incrustar(body.html)
    except Exception as exc:  # noqa: BLE001  (las imágenes nunca frenan un mail: sale como venía)
        logger.warning("escuadron: no se pudieron meter las imágenes en el mail (%s)", type(exc).__name__)
        imagenes = imagenes_del_correo.Resultado(body.html, [], 0)
    try:
        id_ = await email_service.enviar_mail(
            body.para, body.asunto, body.texto, imagenes.html, nombre=body.nombre, cc=body.cc,
            reply_to=body.reply_to, cabeceras=body.cabeceras, adjuntos=adjuntos, imagenes=imagenes.imagenes)
    except email_service.AdjuntosMuyPesados as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from None
    except email_service.MailInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except Exception as exc:  # noqa: BLE001  (SMTP o SendGrid: cualquiera es «no salió»)
        if str(exc) == email_service.SIN_PROVEEDOR:
            raise HTTPException(status_code=503, detail=SIN_SERVICIO_DE_MAIL) from None
        logger.warning("escuadron: el mail del Escuadrón no salió (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail=(
            f"El servicio de mail no lo aceptó ({type(exc).__name__}): "
            f"{_sin_direcciones(str(exc))[:300]}. No se mandó.")) from None
    cual = email_service.proveedor()
    id_archivo = email_service.id_para_el_archivo(id_)
    detalles = {"destinatarios": destinatarios, "asunto": _sin_direcciones(body.asunto)[:80],
                "adjuntos": len(adjuntos), "proveedor": cual}
    if imagenes.imagenes or imagenes.como_link:
        detalles["imagenes"] = imagenes.resumen
    # La huella del Message-ID entero y el PR del pie del informe («Ver el detalle (PR #N)»): cuando Ivan contesta este
    # mail con una palabra clave, su In-Reply-To dice a qué informe contesta (decision_por_correo.hilo_del_mail). El
    # PR, solo si el texto y el HTML (lo que lee Ivan) dicen el mismo (decision_por_correo.pr_del_mail_que_sale).
    if id_.startswith("<") and "@" in id_:
        detalles["mid"] = decision_por_correo.huella(id_)
    if (pr := decision_por_correo.pr_del_mail_que_sale(body.texto, body.html)) is not None:
        detalles["pr"] = pr
    # El mail ya salió: si el registro falla, se avisa en el log y se contesta igual (si no, la rutina lo
    # mandaría de nuevo).
    try:
        db.add(AuditLog(
            user_id=current_user.id, action=CORREO_ENVIADO, resource="correo",
            resource_id=id_archivo[:255] or None, ip_address=(ip_de_quien_pide(request) or "")[:45] or None,
            details=detalles,
        ))
        if body.pregunta_de is not None:
            # A quién se le preguntó, sin la dirección (su huella), y qué dueño: el freno de una por semana.
            db.add(AuditLog(
                user_id=current_user.id, action=escuadron_uso.PREGUNTA, resource="correo",
                resource_id=id_archivo[:255] or None,
                details={"persona": escuadron_uso.huella_de_persona(body.para[0]), "dueno": body.pregunta_de},
            ))
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("escuadron: el mail salió, pero no quedó en el AuditLog (%s)", type(exc).__name__)
        with contextlib.suppress(Exception):
            await db.rollback()
    return {"id": id_archivo, "message_id": id_ if id_.startswith("<") else None, "proveedor": cual}


class CopiaDelCorreo(BaseModel):
    """La copia de un mail ya mandado, para el archivo del Escuadrón (31/12/2026): sin direcciones."""
    id: str = Field(..., min_length=1, max_length=80)
    asunto: str = Field(..., min_length=1, max_length=email_service.MAX_ASUNTO)
    texto: str = Field(..., max_length=email_service.MAX_TEXTO_BYTES)
    firma: str | None = Field(None, max_length=email_service.MAX_NOMBRE)
    pr: int | None = Field(None, ge=1)


@router.post("/correo/copia", status_code=201)
@limiter.limit("120/hour")
async def guardar_copia_del_correo(
    request: Request,
    body: CopiaDelCorreo,
    current_user: User = Depends(solo_las_rutinas),
) -> dict:
    """La copia de un mail que ya salió, para la biblioteca de la oficina (escuadron_archivo la importa). Hasta el
    31/12/2026 correo.py la subía directo al Storage con su clave (PRECIOS_S3_*); ahora la manda acá y queda en el
    Drive del Escuadrón (scripts/almacen_drive.py), así las rutinas ya no necesitan la clave del Storage. Nunca lo de
    Clientes VIP (422). Solo la cuenta de agente. 503 si el servidor no tiene dónde guardarla."""
    from app.services import precios_semana  # noqa: PLC0415

    try:
        clave, datos = escuadron_archivo.copia_para_guardar(body.id, body.asunto, body.texto, body.firma, body.pr,
                                                            datetime.now(timezone.utc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"{exc} No se guardó.") from None
    almacen = precios_semana.almacen()
    if not almacen.hay_storage:
        raise HTTPException(status_code=503, detail="El servidor no tiene dónde guardar la copia (ni el Drive del "
                                                    "Escuadrón ni el Storage). No se guardó.")
    try:
        await asyncio.to_thread(almacen.guardar, clave, datos)
    except Exception as exc:  # noqa: BLE001  (el texto de un error puede traer una dirección: solo el tipo)
        logger.warning("escuadron: la copia del mail no se guardó (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="La copia no se pudo guardar. No se guardó.") from None
    return {"clave": clave, "guardada": True}


# ---------------------------------------------------------------------------
# El buzón de entrada: la casilla de Gmail del Escuadrón, leída por IMAP (22/12/2026)
# ---------------------------------------------------------------------------
# Ivan (22/12/2026): «¿no podemos hacer todo por Gmail? Prescindir de Resend». La nube de las rutinas no llega a
# imap.gmail.com (solo sale HTTPS): leen por acá, con la cuenta de agente, como mandan por /correo/enviar. Lo que
# hace cada ruta, lo que nunca devuelve y por qué, en app/services/correo_gmail.py.

# Hasta cuántos días para atrás se puede pedir la lista.
MAX_DIAS_RECIBIDOS = 400
DESDE_DEL_FUTURO = "«desde» no puede ser del futuro."
DESDE_MUY_VIEJO = f"«desde» puede ser de hasta {MAX_DIAS_RECIBIDOS} días atrás."


class LeerRecibidos(BaseModel):
    """Los mails que se abren (hasta correo_gmail.TOPE_ABRIR, con un solo login) y si van también los propios (los
    que mandó el Escuadrón por /correo/enviar)."""
    ids: list[str] = Field(..., min_length=1, max_length=correo_gmail.TOPE_ABRIR)
    propios: bool = False


def _ids_de_gmail(ids: list[str]) -> list[str]:
    """Los ids sin repetir; 422 si alguno no es de Gmail («gm-…»), con el texto de Resend si es un UUID."""
    salida: list[str] = []
    for i in ids:
        try:
            correo_gmail.validar_id(i)
        except correo_gmail.ErrorDeLaCasilla as exc:
            raise HTTPException(status_code=exc.codigo, detail=exc.motivo) from None
        if i.strip() not in salida:
            salida.append(i.strip())
    return salida


async def _solo_lo_que_salio(db: AsyncSession, mails: list[dict]) -> list[dict]:
    """De lo propio (tipo «mandado»), solo lo que salió por /escuadron/correo/enviar (su Message-ID en el AuditLog):
    nunca un «Recuperá tu contraseña» ni un aviso de la campanita, que salen de la misma casilla."""
    mandados = [str(m.get("message_id") or "") for m in mails if m.get("tipo") == "mandado"]
    if not mandados:
        return mails
    salieron = await _salieron(db, mandados)
    return [m for m in mails
            if m.get("tipo") != "mandado" or str(m.get("message_id") or "").strip().lower() in salieron]


# De a cuántos Message-ID se pregunta al AuditLog (un IN de la base).
_TANDA_DE_IDS = 1000
# De References se miran los últimos (los más cercanos al mail): con eso alcanza para saber si es un hilo del Escuadrón.
_REFERENCIAS_QUE_SE_MIRAN = 10


async def _salieron(db: AsyncSession, message_ids: list[str]) -> set[str]:
    ids = list(dict.fromkeys(message_ids))
    salida: set[str] = set()
    for i in range(0, len(ids), _TANDA_DE_IDS):
        salida |= await decision_por_correo.salieron_por_la_plataforma(db, ids[i:i + _TANDA_DE_IDS])
    return salida


def _ids_del_hilo(m: dict) -> list[str]:
    """Los Message-ID a los que contesta un mail: el de In-Reply-To y los últimos de References. Pura."""
    return (decision_por_correo.ids_de_cabecera(str(m.get("en_respuesta_a") or ""), tope=1)
            + decision_por_correo.ids_de_cabecera(str(m.get("referencias") or ""))[-_REFERENCIAS_QUE_SE_MIRAN:])


async def _con_el_hilo(db: AsyncSession, mails: list[dict]) -> list[dict]:
    """A cada mail le suma `responde_al_escuadron`: si contesta (In-Reply-To o References) un mail que el Escuadrón
    mandó por /escuadron/correo/enviar (el AuditLog). Desde el 22/12/2026 le llega a la casilla también lo que se
    contesta a los avisos de la campanita, al resumen de precios y a «Recuperá tu contraseña», que salen de la misma
    casilla: con esto, y con `automatico`, la rutina sabe qué es para el Escuadrón (la revisión del 22/12/2026)."""
    por_mail = [_ids_del_hilo(m) for m in mails]
    salieron = await _salieron(db, [i for ids in por_mail for i in ids]) if any(por_mail) else set()
    for m, ids in zip(mails, por_mail):
        m["responde_al_escuadron"] = any(i in salieron for i in ids)
    return mails


async def _lo_que_salio_desde(db: AsyncSession, desde: datetime) -> set[str]:
    """Las huellas de los Message-ID de lo que salió por /escuadron/correo/enviar desde `desde` (con un día de aire):
    con eso la casilla filtra lo propio antes del tope de la lista."""
    filas = (await db.execute(
        select(AuditLog.details).where(AuditLog.action == CORREO_ENVIADO,
                                       AuditLog.created_at >= desde - timedelta(days=1))
    )).scalars().all()
    return {str(d.get("mid")) for d in filas if isinstance(d, dict) and d.get("mid")}


def _salio_de(huellas: set[str]):
    """Message-ID → si está entre esas huellas (lo que salió por /escuadron/correo/enviar). Pura."""
    return lambda message_id: bool(message_id) and decision_por_correo.huella(message_id) in huellas


@router.get("/correo/recibidos")
@limiter.limit("30/minute")
async def correo_recibidos(
    request: Request,
    desde: datetime = Query(..., description="Desde cuándo (ISO, con zona; sin zona es UTC)"),
    propios: bool = False,
    limite: int = Query(200, ge=1, le=correo_gmail.TOPE_LISTA),
    current_user: User = Depends(solo_las_rutinas),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Lo que llegó a la casilla de Gmail del Escuadrón desde `desde` (por la fecha en que lo recibió Gmail), los más
    nuevos primero, hasta `limite`: {casilla, desde, hay_mas, spam_de_confianza, mails}, cada uno sin texto (id
    «gm-…», de, para, cc, asunto, fecha, message_id, en_respuesta_a, referencias, verificado, de_confianza,
    automatico, responde_al_escuadron…). Con `propios`, también lo que mandó el Escuadrón por /correo/enviar (tipo
    «mandado», hasta otros `limite`: se filtra antes del tope). Solo la cuenta de agente. 503 si falta configurar
    algo (SMTP_USER y SMTP_PASSWORD, «Todos» en la casilla) o la casilla está ocupada; 502 si Gmail no contesta."""
    ahora = datetime.now(timezone.utc)
    if desde.tzinfo is None:
        desde = desde.replace(tzinfo=timezone.utc)
    if desde > ahora + timedelta(minutes=10):
        raise HTTPException(status_code=422, detail=DESDE_DEL_FUTURO)
    if desde < ahora - timedelta(days=MAX_DIAS_RECIBIDOS):
        raise HTTPException(status_code=422, detail=DESDE_MUY_VIEJO)
    es_del_escuadron = _salio_de(await _lo_que_salio_desde(db, desde)) if propios else None
    # Se suelta la conexión con la base mientras se lee Gmail (commit: el rollback vencería la cuenta).
    await db.commit()
    try:
        lista = await correo_gmail.listar(desde, propios=propios, limite=limite, es_del_escuadron=es_del_escuadron)
    except correo_gmail.ErrorDeLaCasilla as exc:
        raise HTTPException(status_code=exc.codigo, detail=exc.motivo) from None
    if propios:
        lista["mails"] = await _solo_lo_que_salio(db, lista["mails"])
    lista["mails"] = await _con_el_hilo(db, lista["mails"])
    return lista


async def _abrir_recibidos(db: AsyncSession, ids: list[str], propios: bool) -> tuple[list[dict], list[str]]:
    await db.commit()
    try:
        mails, no_estan = await correo_gmail.abrir(ids, propios=propios)
    except correo_gmail.ErrorDeLaCasilla as exc:
        raise HTTPException(status_code=exc.codigo, detail=exc.motivo) from None
    if propios:
        visibles = await _solo_lo_que_salio(db, mails)
        ids_visibles = {m["id"] for m in visibles}
        no_estan = no_estan + [m["id"] for m in mails if m["id"] not in ids_visibles]
        mails = visibles
    return await _con_el_hilo(db, mails), no_estan


@router.post("/correo/recibidos/leer")
@limiter.limit("60/minute")
async def correo_recibidos_leer(
    request: Request,
    body: LeerRecibidos,
    current_user: User = Depends(solo_las_rutinas),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Los mails enteros de esos ids (hasta 10, con un solo login): {mails, no_estan}. Cada uno con lo de la lista más
    texto, html (solo si no hay texto), adjuntos (los nombres), recortado, retenido y autenticacion. El texto va solo
    si es de confianza (verificado por el sello de Google y de ESCUADRON_CORREO_DOMINIOS o de Ivan); si no,
    `retenido`. Un id de Resend da 422 («contestá el mail nuevo»)."""
    mails, no_estan = await _abrir_recibidos(db, _ids_de_gmail(body.ids), body.propios)
    return {"mails": mails, "no_estan": no_estan}


@router.get("/correo/recibidos/{correo_id}")
@limiter.limit("60/minute")
async def correo_recibido(
    request: Request,
    correo_id: str,
    propios: bool = False,
    current_user: User = Depends(solo_las_rutinas),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Un mail entero por su id («gm-…»), como en /correo/recibidos/leer. 404 si no está en la casilla o no se puede
    mostrar (un propio que no salió por /correo/enviar, un borrador); 422 si el id es de Resend o no se entiende."""
    mails, _ = await _abrir_recibidos(db, _ids_de_gmail([correo_id]), propios)
    if not mails:
        raise HTTPException(status_code=404, detail=correo_gmail.NO_ESTA)
    return mails[0]


@router.get("/archivo")
async def archivo(
    tipo: Literal["todo", "pr", "correo", "commit", "leccion"] = "todo",
    q: str = Query("", max_length=100),
    pagina: int = Query(1, ge=1, le=1_000),
    agente: str = Query("", max_length=20),
    current_user: User = Depends(PUEDE_ENTRAR),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """La biblioteca: una página del archivo del Escuadrón, de lo más nuevo a
    lo más viejo (`q` busca en el título y el texto; `agente`, solo lo de uno:
    con tipo=leccion, su biblioteca). Si pasó la media hora, se pone al día de
    fondo; la primera vez (vacía), se espera."""
    if agente and agente not in escuadron.POR_CLAVE:
        raise HTTPException(status_code=422, detail=NO_ESTA)
    ve = escuadron_archivo.ve_correos(current_user)
    if escuadron_archivo.toca_ponerse_al_dia():
        if await escuadron_archivo.total(db, True) == 0:
            # Se suelta la conexión del pedido mientras espera a GitHub.
            await db.commit()
            await escuadron_archivo.ponerse_al_dia()
        else:
            escuadron_archivo.ponerse_al_dia_de_fondo()
    return await escuadron_archivo.listar(db, tipo=tipo, q=q, pagina=pagina, ve=ve, agente=agente)


@router.get("/archivo/item")
async def archivo_item(
    clave: str = Query(..., min_length=3, max_length=120),
    current_user: User = Depends(PUEDE_ENTRAR),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Una cosa de la biblioteca con su texto entero (de un PR, con sus
    cambios y sus mails). Una lección, del Drive: si no contesta, 503."""
    try:
        encontrado = await escuadron_archivo.item(db, clave, escuadron_archivo.ve_correos(current_user))
    except biblioteca.SinBiblioteca:
        raise HTTPException(status_code=503, detail=biblioteca.NO_CONTESTA) from None
    if encontrado is None:
        raise HTTPException(status_code=404, detail=NO_ESTA_EN_EL_ARCHIVO)
    return encontrado


@router.get("/uso")
@limiter.limit("30/minute")
async def uso_de_la_plataforma(
    request: Request,
    dias: int = Query(7, ge=1, le=escuadron_uso.MAX_DIAS),
    current_user: User = Depends(ESCRIBE_EN_LA_PIZARRA),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Lo que la gente hizo en la plataforma en los últimos días, por área y sin nombres, y lo que gastó la IA (la
    del propio Escuadrón, aparte). Para la reunión del día del Escuadrón (EQUIPO.md)."""
    return await escuadron_uso.resumen(db, dias)


@router.get("/uso/contactos")
@limiter.limit("30/minute")
async def contactos_de_un_area(
    request: Request,
    area: str = Query(..., min_length=2, max_length=40),
    dias: int = Query(30, ge=1, le=escuadron_uso.MAX_DIAS),
    current_user: User = Depends(ESCRIBE_EN_LA_PIZARRA),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Hasta 3 personas de Tienda Inglesa que más usaron un área, para que su dueño les escriba una pregunta (con
    Ivan en copia). La rutina lo lee y no lo anota en ningún lado."""
    try:
        return await escuadron_uso.contactos(db, area, dias)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.post("/{agente}/hablar")
# Lo mismo que Don Tino: nadie habla más de 15 veces por minuto. Lo que de
# verdad frena el gasto es el tope por día (ESCUADRON_POR_DIA_Y_PERSONA).
@limiter.limit("15/minute")
async def hablar(
    request: Request,
    agente: str,
    body: PedidoAlIntegrante,
    current_user: User = Depends(la_oficina_o_quien_pide),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    integrante = _integrante_o_404(agente)
    # Sin la oficina, solo a quien toma los pedidos («Tus pedidos»).
    if not escuadron.puede_hablarle(integrante, current_user):
        raise HTTPException(status_code=403, detail=SOLO_A_QUIEN_TOMA_LOS_PEDIDOS)
    if not settings.ESCUADRON_CHAT_ACTIVO:
        raise HTTPException(status_code=503, detail=APAGADO)
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=503, detail=SIN_IA)
    texto = body.mensaje.strip()
    if len(texto) < 2:
        raise HTTPException(status_code=422, detail=NO_SE_ENTIENDE)
    # Un freno blando: dos pedidos a la vez pueden pasarse por uno, y no hace
    # falta candado.
    tope = settings.ESCUADRON_POR_DIA_Y_PERSONA
    if tope > 0 and await escuadron.usos_de_hoy(db, current_user.id) >= tope:
        raise HTTPException(status_code=429, detail=TOPE_DEL_DIA)

    # Qué partes de la guía puede usar quien habla. Es una ayuda: si no se
    # pudiera saber, contesta igual.
    try:
        secciones = [s.titulo for s in guia.secciones_para(current_user, await guia.tiene_local(db, current_user))]
    except Exception:
        secciones = None
    # La búsqueda web, con lo que le queda hoy a esta persona (ESCUADRON_BUSQUEDAS_POR_DIA).
    restantes = None
    tope_de_busquedas = settings.ESCUADRON_BUSQUEDAS_POR_DIA
    if tope_de_busquedas > 0 and escuadron.con_busqueda():
        restantes = tope_de_busquedas - await escuadron.busquedas_de_hoy(db, current_user.id)
    busqueda = escuadron.herramientas(restantes)
    # Y a quien puede pedirle cambios al Escuadrón, la herramienta para anotarlo en la pizarra (Ivan, 21/12/2026:
    # «cualquier agente, una Clara, lo que sea»; antes la oficina mandaba a la gente al mail).
    herramientas = busqueda + escuadron.herramientas_de_cambios(current_user)
    ahora = escuadron.hora_de_ahora()
    estados = await escuadron.leer_estados(db, ahora)
    system = escuadron.system(
        integrante, current_user, ahora, secciones,
        tiene_don_tino=externos.puede_tener(current_user, "ai.don_tino"), estados=estados,
        busca=bool(busqueda),
    )
    mensajes = escuadron.mensajes([t.model_dump() for t in body.historial], texto)
    # La sesión del pedido (Depends(get_db)) vive hasta que se termina de
    # mandar la respuesta: FastAPI cierra las dependencias con `yield`
    # después del stream. Sin este commit, la conexión quedaba tomada («idle
    # in transaction») mientras contesta, hasta 40 s por turno. Así vuelve al
    # pool; `current_user` se sigue pudiendo usar (expire_on_commit=False) y
    # el uso se registra con una sesión propia (escuadron.registrar_uso).
    await db.commit()

    async def al_pedir(entrada: dict) -> str:
        return await escuadron.anotar_pedido(integrante, current_user, entrada)

    return StreamingResponse(
        _respuesta(system, mensajes, current_user.id, herramientas, al_pedir=al_pedir),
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


def _es_la_busqueda(herramienta: dict) -> bool:
    return herramienta.get("name") == escuadron.BUSQUEDA_WEB["name"]


async def _usar_herramientas(contenido, al_pedir, ya_anoto: bool) -> tuple[list[dict], bool]:
    """Lo que pidió usar en una vuelta que terminó en tool_use: anotar el pedido en la pizarra (al_pedir). Un
    pedido por respuesta: si vuelve a pedirlo, se le dice que ya está. Devuelve los tool_result y si ya anotó."""
    resultados = []
    for bloque in contenido or []:
        if getattr(bloque, "type", None) != "tool_use":
            continue
        if bloque.name != agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]:
            texto = f"Esa herramienta no está: {bloque.name}."
        elif ya_anoto:
            texto = escuadron.YA_ANOTADO
        else:
            texto = await al_pedir(dict(bloque.input or {}))
            ya_anoto = texto.startswith(agentes.ANOTADO)
        resultados.append({"type": "tool_result", "tool_use_id": bloque.id, "content": texto})
    return resultados, ya_anoto


async def _respuesta(system: list[dict], mensajes: list[dict], user_id: int, herramientas: list[dict] | None = None,
                     *, al_pedir=None):
    """El stream de Claude, pasado a nuestros eventos.

    - Reintentos: los hace el SDK (max_retries=1) si el pedido falla antes de
      empezar (conexión, 429, 5xx). A mitad del stream no: se repetiría lo que
      ya se dijo.
    - La búsqueda web: si la API rechaza el pedido al abrirlo y llevaba la
      herramienta, se repite una vez sin ella; si así anda, por una hora no
      se ofrece (si tampoco anda, era otra cosa y la búsqueda sigue).
      Si la API pausa el turno (pause_turn, una búsqueda larga), se le
      devuelve lo que llegó para que siga, hasta escuadron.MAX_VUELTAS.
    - Anotar un pedido en la pizarra (pedir_cambio_al_escuadron, a quien puede
      pedir cambios, 21/12/2026): si la vuelta termina en tool_use, `al_pedir`
      lo anota y la respuesta sigue con lo que pasó, hasta
      escuadron.MAX_VUELTAS_CON_PEDIDO veces (un pedido por respuesta).
    - El tiempo máximo (escuadron.TIEMPO_MAXIMO_S) se pone en la espera de cada
      evento y nunca alrededor de un `yield`: así corre también mientras el
      modelo razona o busca, cuando no llega nada (el razonamiento viene
      omitido y el SDK se traga los `ping` de la API, que además evitan que
      salte el plazo de lectura).
    - Si la persona se va o cierra la conversación, la pantalla corta el pedido: se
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
    pausas = vueltas_con_pedido = 0
    ya_anoto = separar = False
    try:
        cliente = ia_cliente.cliente_anthropic().with_options(
            timeout=anthropic.Timeout(escuadron.TIEMPO_POR_LECTURA_S, connect=5.0), max_retries=1,
        )
        reloj = asyncio.get_running_loop()
        limite = reloj.time() + escuadron.TIEMPO_MAXIMO_S
        pedido = {
            "model": settings.MODELO_IA,
            "max_tokens": escuadron.MAX_RESPUESTA_TOKENS,
            "system": system,
            "messages": mensajes,
            "output_config": {"effort": escuadron.ESFUERZO},
        }
        if herramientas:
            pedido["tools"] = herramientas
        # Cada vuelta que sigue suma a un contador con tope (las pausas o los pedidos): siempre termina.
        while True:
            final = None
            async with contextlib.AsyncExitStack() as pila:
                try:
                    stream = await pila.enter_async_context(cliente.messages.stream(**pedido))
                except _RECHAZOS_DE_LA_HERRAMIENTA as exc:
                    if not any(_es_la_busqueda(h) for h in pedido.get("tools") or []) or dijo_algo:
                        raise
                    logger.warning("escuadron: la API rechazó el pedido con la búsqueda web (%s); pruebo sin ella",
                                   type(exc).__name__)
                    # Sin la búsqueda; la de anotar el pedido, si estaba, queda.
                    resto = [h for h in pedido["tools"] if not _es_la_busqueda(h)]
                    pedido = {k: v for k, v in pedido.items() if k != "tools"}
                    if resto:
                        pedido["tools"] = resto
                    pedido["system"] = _sin_la_busqueda(pedido["system"])
                    # Si sin la herramienta también falla, el problema es otro:
                    # el error sigue de largo y la búsqueda no se toca.
                    stream = await pila.enter_async_context(cliente.messages.stream(**pedido))
                    escuadron.apagar_busqueda()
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
                        texto = evento.delta.text
                        if separar:
                            # Lo que dice después de anotar el pedido va en otro párrafo.
                            texto, separar = "\n\n" + texto.lstrip(), False
                        dijo_algo = True
                        yield _evento({"tipo": "texto", "texto": texto})
                if not cortada:
                    final = await stream.get_final_message()
            # La vuelta terminó: su uso ya se sabe (entero o lo que llegó).
            uso_de_la_vuelta = final.usage if final is not None else escuadron.uso_parcial(stream)
            usos.append(uso_de_la_vuelta)
            busquedas += escuadron.busquedas_de(uso_de_la_vuelta)
            stream = None
            if final is not None:
                fuentes += [f for f in escuadron.fuentes_de(final.content) if f["url"] not in {x["url"] for x in fuentes}]
            if cortada or final is None:
                break
            if final.stop_reason == "pause_turn" and pausas + 1 < escuadron.MAX_VUELTAS:
                # La API pausó el turno (una búsqueda larga): se le devuelve lo que
                # llegó, tal cual, y sigue donde quedó.
                pausas += 1
                pedido = {**pedido, "messages": [*pedido["messages"], {"role": "assistant", "content": final.content}]}
                continue
            if (final.stop_reason == "tool_use" and al_pedir is not None
                    and vueltas_con_pedido < escuadron.MAX_VUELTAS_CON_PEDIDO):
                # Pidió anotar el pedido en la pizarra: se anota y sigue con lo que pasó.
                resultados, ya_anoto = await _usar_herramientas(final.content, al_pedir, ya_anoto)
                if resultados:
                    vueltas_con_pedido += 1
                    separar = dijo_algo
                    pedido = {**pedido, "messages": [*pedido["messages"],
                                                     {"role": "assistant", "content": final.content},
                                                     {"role": "user", "content": resultados}]}
                    continue
            break

        if final is not None and final.stop_reason == "refusal" and not dijo_algo:
            yield _evento({"tipo": "texto", "texto": escuadron.SI_SE_NIEGA})
        motivo = final.stop_reason if final is not None else "tiempo"
        fin = {
            "tipo": "fin", "motivo": motivo,
            "cortada": cortada or motivo in ("max_tokens", "pause_turn", "tool_use"),
            "uso": escuadron.resumen_de_uso(escuadron.uso_sumado(usos)),
        }
        if fuentes:
            fin["fuentes"] = fuentes[:escuadron.MAX_FUENTES]
        yield _evento(fin)
    except anthropic.APIError as exc:
        # Incluye el "overloaded" a mitad del stream (llega como APIStatusError).
        logger.warning("escuadron: la IA falló para el usuario %s (%s)", user_id, type(exc).__name__)
        yield _evento({"tipo": "error", "detalle": SE_CORTO})
    except Exception:
        logger.exception("escuadron: error inesperado para el usuario %s", user_id)
        yield _evento({"tipo": "error", "detalle": ALGO_SALIO_MAL})
    finally:
        # La vuelta que quedó a medias (la persona cortó, o falló la IA).
        if stream is not None:
            usos.append(final.usage if final is not None else escuadron.uso_parcial(stream))
        uso = escuadron.uso_sumado(usos)
        if uso is not None or busquedas:
            # Aunque la persona haya cortado: lo que se generó se pagó.
            with anyio.CancelScope(shield=True):
                if uso is not None:
                    await escuadron.registrar_uso(user_id, uso)
                await escuadron.registrar_busquedas(user_id, busquedas)
