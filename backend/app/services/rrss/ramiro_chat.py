"""Ramiro en la Validación de RRSS (Ivan, 15/12/2026: «en validación de RRSS sigue estando Tinín en lugar
del nuevo agente… el asistente de cada uno debe ser el que tiene la tarea»).

El chat de la pantalla. Ramiro es el que valida las placas (heredó lo de CatTi, ver agentes.TAREAS): acá
contesta al instante sobre cómo valida (los legales, los combos, el mailing o la planilla) y sobre lo que
encontró en las validaciones de hoy, con su memoria de RRSS. Solo lee: no valida de nuevo ni cambia nada.
Quien puede pedirle cambios al Escuadrón (un admin o escuadron.pedir, 0119) se los pide acá (pedidos de cambios).
"""
from __future__ import annotations

import json
import logging

import anthropic
from sqlalchemy import func, select

from app.core.config import settings
from app.models.rrss_validacion import RrssValidacion, RrssValidacionImagen
from app.models.user import User
from app.services import agentes
from app.services.ai_usage_service import log_ai_usage
from app.services.rrss import reglas

logger = logging.getLogger(__name__)

FEATURE = "rrss_ramiro"
MAX_VUELTAS = 4
MAX_RESPUESTA_TOKENS = 900
MAX_VALIDACIONES = 15
MAX_PLACAS = 40
MAX_FILAS_POR_PLACA = 8

COMO_VALIDA = (
    "CÓMO VALIDÁS (lo que hace la pantalla, para explicarlo):\n"
    "- Se cargan las placas (JPG, PNG o WebP, o una carpeta entera) y UNA fuente: el mailing (PDF, JPG o PNG) o "
    "la planilla de la campaña (XLSX, XLSM o CSV). Si se carga otra, reemplaza a la anterior.\n"
    "- Leés cada placa tal cual está, sin corregirla ni completarla, la emparejás con su producto del mailing o "
    "de la planilla y comparás letra por letra: descripción, precio, precio tachado, condiciones y fecha.\n"
    "- Los legales se exigen siempre, con mailing o con planilla: las bases y condiciones, y la leyenda de "
    "alcohol en toda placa de bebida alcohólica. Si en la pantalla se borra un campo, se exige el texto de "
    "siempre.\n"
    "- En los combos (2x$75, Comprando 2) el precio regular no va tachado y lleva «unidad».\n"
    "- La fecha se valida como va escrita en la placa; con planilla y sin fecha en la pantalla, no se valida.\n"
    "- Cada placa sale Bien, Con diferencias, Con avisos, Sin pareja (no encontraste su producto) o Error. Las "
    "validaciones se borran solas a las pocas horas: no es un historial.\n"
    "- Quien la hizo puede marcar cada placa «Está bien» o «Está mal» y, si está mal, qué estaba mal. Cuando no "
    "coincide con lo que dijiste vos, o cuando dice qué estaba mal, te queda para aprender: lo revisás en tu rutina "
    "y, si enseña algo, lo anotás en tu memoria. Se puede cambiar la marca cuando quiera."
)


def sistema(memoria: str, usuario=None) -> str:
    """Quién es y lo que sabe de entrada: la persona de Ramiro (la misma del Escuadrón), cómo valida, los
    legales de siempre y su memoria de RRSS. Pura."""
    partes = [
        agentes.persona("rrss", memoria, soporte=True),
        "Acá, en la Validación de RRSS, contestás sobre cómo validás y sobre lo que encontraste en las "
        "validaciones de hoy. Para datos puntuales usá las herramientas: nunca inventes un resultado. Si no "
        "encontrás algo, decilo. Contestá corto, en castellano rioplatense.",
        COMO_VALIDA,
        f"LOS LEGALES DE SIEMPRE:\n- Bases y condiciones: «{reglas.LEGAL_BASES}»\n- Leyenda de alcohol: "
        f"«{reglas.LEGAL_ALCOHOL}»",
        agentes.instruccion_de_cambios(usuario),
    ]
    return "\n\n".join(p for p in partes if p)


HERRAMIENTAS = [
    {
        "name": "validaciones_de_hoy",
        "description": (
            "Las validaciones de hoy, de la más nueva a la más vieja: el número, el mailing o la planilla, quién la "
            "hizo, cuántas placas y cuántas salieron bien, con diferencias, sin pareja o con error."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "ver_validacion",
        "description": (
            "Lo que encontraste en una validación: cada placa con cómo salió y, si no coincide, qué dice la placa y "
            "qué dice el mailing o la planilla."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"id": {"type": "integer", "description": "El número de la validación"}},
            "required": ["id"],
        },
    },
]


def placa_resumida(imagen) -> dict:
    """Una placa como la lee Ramiro en el chat: su archivo, cómo salió y lo que no coincide. Pura."""
    resultado = imagen.resultado or {}
    filas = [f for f in (resultado.get("filas") or []) if f.get("estado") != "ok"][:MAX_FILAS_POR_PLACA]
    marca = resultado.get("marca")
    return {
        "placa": imagen.nombre_archivo, "estado": imagen.estado,
        "no_coincide": [
            {"que": f.get("etiqueta") or f.get("campo"), "dice_la_placa": f.get("placa"),
             "dice_la_fuente": f.get("mailing"), "nota": f.get("nota") or None}
            for f in filas
        ],
        "error": resultado.get("error"),
        "sin_pareja": resultado.get("sin_pareja"),
        # Lo que marcó la persona, si la marcó (ver rrss/marcas.py).
        **({"la_persona_dijo": "está bien" if marca.get("correcta") else "está mal",
            "que_estaba_mal": marca.get("que_estaba_mal") or None} if marca else {}),
    }


async def _herramienta(db, nombre: str, entrada: dict, usuario=None) -> str:
    if nombre == agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]:
        return await agentes.pedir_cambio(db, "ramiro", usuario, entrada, "/redes-sociales/validacion")
    if nombre == "validaciones_de_hoy":
        i = RrssValidacionImagen
        filas = (await db.execute(
            select(RrssValidacion.id, RrssValidacion.nombre_mailing, RrssValidacion.estado, RrssValidacion.created_at,
                   User.full_name, func.count(i.id), func.count(i.id).filter(i.estado == "ok"),
                   func.count(i.id).filter(i.estado.in_(("diferencias", "avisos"))),
                   func.count(i.id).filter(i.estado == "sin_match"), func.count(i.id).filter(i.estado == "error"))
            .outerjoin(i, i.validacion_id == RrssValidacion.id)
            .outerjoin(User, User.id == RrssValidacion.creado_por_id)
            .group_by(RrssValidacion.id, User.full_name)
            .order_by(RrssValidacion.created_at.desc())
            .limit(MAX_VALIDACIONES)
        )).all()
        return json.dumps([
            {"id": f[0], "fuente": f[1], "estado": f[2], "cuando": f[3].isoformat() if f[3] else None, "quien": f[4],
             "placas": f[5], "bien": f[6], "con_diferencias": f[7], "sin_pareja": f[8], "con_error": f[9]}
            for f in filas
        ], ensure_ascii=False, default=str)
    if nombre == "ver_validacion":
        try:
            vid = int(entrada.get("id") or 0)
        except (TypeError, ValueError):
            vid = 0
        v = await db.get(RrssValidacion, vid)
        if v is None:
            return json.dumps({"error": "Esa validación no está (se borran solas a las pocas horas)."},
                              ensure_ascii=False)
        imagenes = (await db.execute(
            select(RrssValidacionImagen).where(RrssValidacionImagen.validacion_id == vid)
            .order_by(RrssValidacionImagen.orden, RrssValidacionImagen.id).limit(MAX_PLACAS)
        )).scalars().all()
        return json.dumps({"id": v.id, "fuente": v.nombre_mailing, "estado": v.estado, "resumen": v.resumen,
                           "placas": [placa_resumida(x) for x in imagenes]}, ensure_ascii=False, default=str)
    return json.dumps({"error": f"Herramienta desconocida: {nombre}"})


async def hablar(mensaje: str, historial: list[dict], db, user_id: int, usuario=None) -> dict:
    """{"respuesta", "usage_items"}. No commitea: el caller es dueño de la transacción."""
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY no configurado")
    system = sistema(await agentes.memoria(db, "rrss"), usuario)
    herramientas = HERRAMIENTAS + ([agentes.HERRAMIENTA_PEDIR_CAMBIO] if agentes.puede_pedir_cambios(usuario) else [])
    cliente = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    mensajes = [{"role": m["role"], "content": m["content"]} for m in historial][-20:]
    mensajes.append({"role": "user", "content": mensaje})
    usos: list[dict] = []
    for _ in range(MAX_VUELTAS):
        r = await cliente.messages.create(model=settings.MODELO_IA, max_tokens=MAX_RESPUESTA_TOKENS,
                                          system=system, tools=herramientas, messages=mensajes)
        usos.append({"provider": "anthropic", "model": settings.MODELO_IA,
                     "input_tokens": r.usage.input_tokens, "output_tokens": r.usage.output_tokens})
        await log_ai_usage(db, user_id, FEATURE, "anthropic", settings.MODELO_IA,
                           r.usage.input_tokens, r.usage.output_tokens)
        mensajes.append({"role": "assistant", "content": r.content})
        if r.stop_reason != "tool_use":
            texto = next((b.text for b in r.content if b.type == "text"), "")
            return {"respuesta": texto, "usage_items": usos}
        resultados = []
        for bloque in r.content:
            if bloque.type == "tool_use":
                resultados.append({"type": "tool_result", "tool_use_id": bloque.id,
                                   "content": await _herramienta(db, bloque.name, bloque.input, usuario)})
        mensajes.append({"role": "user", "content": resultados})
    return {"respuesta": "Se me complicó terminar de responder: probá con una pregunta más puntual.",
            "usage_items": usos}
