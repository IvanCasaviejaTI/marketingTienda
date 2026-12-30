"""Mini Fer, el asistente personal (Ivan, 30/12/2026): la página /mini-fer, la rutina que contesta y quién lo tiene.

Sin clave API: acá nada llama a una IA. La página guarda lo que ella escribe y muestra lo que deja la rutina de la
nube (skill `mini-fer-correo`), que entra con la cuenta de agente. Ver app/services/mini_fer.py.

Ella (su dueña) o un admin, para probar, cada uno con lo suyo:
    GET    /mini-fer/bandeja                 — la conversación, los resúmenes y los borradores
    POST   /mini-fer/mensajes                — le escribe a Mini Fer
    PATCH  /mini-fer/bandeja/{id}            — «Cambiar» un borrador
    POST   /mini-fer/bandeja/{id}/decidir    — «Mandar», dejarlo en sus Borradores de Outlook o descartarlo
    POST   /mini-fer/bandeja/{id}/visto      — un resumen, ya leído
    DELETE /mini-fer/conversacion            — borra la conversación (no lo que se está mandando)
    GET/POST/PATCH/DELETE /mini-fer/memoria  — «Qué recuerdo de vos»

La rutina (la cuenta de agente, y solo ella):
    GET  /mini-fer/agente/pendiente              — si hay algo que hacer (cada pocos minutos)
    GET  /mini-fer/agente/{user_id}/trabajo      — lo pendiente, la conversación, lo aprobado y la memoria
    GET  /mini-fer/agente/{user_id}/contexto     — la guía de la plataforma (la de Don Tino) y lo que puede usar
    POST /mini-fer/agente/{user_id}/consultar    — una consulta de Don Tino (solo lectura) con los permisos de ella
    POST /mini-fer/agente/{user_id}/items        — una respuesta, un resumen o un borrador
    POST /mini-fer/agente/items/{id}/resultado   — cómo terminó un borrador aprobado (mandado, en Borradores, falló)
    POST/PATCH/DELETE /mini-fer/agente/.../memoria — lo que aprendió

El superadmin, quién tiene Mini Fer (sin ver nada de su bandeja ni de su memoria):
    GET /mini-fer/duenas · PUT y DELETE /mini-fer/duenas/{user_id}
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.core.rate_limit import limiter
from app.models.audit_log import AuditLog
from app.models.mini_fer import MiniFerBandeja, MiniFerDuena, MiniFerRecuerdo
from app.models.user import User
from app.services import escuadron_pizarra, guia
from app.services import mini_fer as mf
from app.services.calendario_consultas import URUGUAY

router = APIRouter(prefix="/mini-fer", tags=["mini-fer"])

SIN_ACCESO = "Mini Fer es el asistente personal de otra persona: no tenés acceso."
SOLO_LA_RUTINA = "Esto lo hace la cuenta de agente de la rutina de Mini Fer."
NO_ESTA = "No encontré eso en tu bandeja."
SOLO_CON_CORREO = "El correo es solo de quien tiene Mini Fer con su Outlook (no de una cuenta de prueba)."
CONFIRMA = "Para mandarlo, confirmalo en la pantalla."


# ---------------------------------------------------------------------------
# Quién entra
# ---------------------------------------------------------------------------

async def quien_entra(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> User:
    """Su dueña, o un admin para probar. Cada uno ve solo lo suyo (todo se filtra por su id)."""
    if not await mf.puede_entrar(db, current_user):
        raise HTTPException(status_code=403, detail=SIN_ACCESO)
    return current_user


_CUENTA_QUE_CUENTA = require_permission("escuadron.contar")


async def la_rutina(current_user: User = Depends(_CUENTA_QUE_CUENTA)) -> User:
    """La cuenta de agente de las rutinas (clave fija, escuadron.contar, ni admin ni superadmin): ni un admin ni el
    superadmin leen así la bandeja de otra persona."""
    if not escuadron_pizarra.es_cuenta_de_agente(current_user):
        raise HTTPException(status_code=403, detail=SOLO_LA_RUTINA)
    return current_user


async def solo_superadmin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Esto lo hace el superadmin.")
    return current_user


async def _de_ella(db: AsyncSession, usuario: User, item_id: int) -> MiniFerBandeja:
    fila = await db.get(MiniFerBandeja, item_id)
    if fila is None or fila.user_id != usuario.id:
        raise HTTPException(status_code=404, detail=NO_ESTA)
    return fila


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Ella: la página /mini-fer
# ---------------------------------------------------------------------------

@router.get("/bandeja")
async def bandeja(usuario: User = Depends(quien_entra), db: AsyncSession = Depends(get_db)) -> dict:
    """Lo que ve en su página: la conversación con los resúmenes y los borradores, en orden de llegada. La página lo
    pide cada 30 a 60 segundos: es una sola consulta liviana (lo viejo se limpia al escribir y en cada vuelta de la
    rutina, no acá)."""
    filas = await mf.items_de(db, usuario.id)
    vuelta = await mf.ultima_vuelta(db)
    return {
        "nombre": mf.NOMBRE,
        "conCorreo": await mf.es_duena(db, usuario),
        "rutinaVista": vuelta.isoformat() if vuelta else None,
        "items": [mf.item(f) for f in filas],
    }


class MensajeNuevo(BaseModel):
    texto: str = Field(..., min_length=1, max_length=mf.MAX_MENSAJE)


@router.post("/mensajes", status_code=201)
@limiter.limit("12/minute")
async def escribir(request: Request, body: MensajeNuevo, usuario: User = Depends(quien_entra),
                   db: AsyncSession = Depends(get_db)) -> dict:
    """Lo que le escribe: queda pendiente hasta que la rutina lo contesta (cada pocos minutos, de 8 a 18)."""
    texto = mf.texto_limpio(body.texto, mf.MAX_MENSAJE)
    if not texto:
        raise HTTPException(status_code=422, detail="El mensaje está vacío.")
    await mf.limpiar(db, usuario.id)
    fila = MiniFerBandeja(user_id=usuario.id, tipo=mf.MENSAJE, estado=mf.PENDIENTE, texto=texto)
    db.add(fila)
    await db.commit()
    await db.refresh(fila)
    return mf.item(fila)


class CambioDeBorrador(BaseModel):
    para: list[str] | None = Field(default=None, max_length=mf.MAX_DESTINATARIOS)
    cc: list[str] | None = Field(default=None, max_length=mf.MAX_DESTINATARIOS)
    asunto: str | None = Field(default=None, max_length=300)
    texto: str | None = Field(default=None, max_length=mf.MAX_CUERPO)


@router.patch("/bandeja/{item_id}")
async def cambiar_borrador(item_id: int, body: CambioDeBorrador, usuario: User = Depends(quien_entra),
                           db: AsyncSession = Depends(get_db)) -> dict:
    """«Cambiar»: ella corrige el borrador antes de mandarlo (a quién, el asunto, el texto)."""
    fila = await _de_ella(db, usuario, item_id)
    if fila.tipo != mf.BORRADOR or fila.estado not in mf.SE_DECIDE:
        raise HTTPException(status_code=409, detail="Ese borrador ya no se puede cambiar.")
    try:
        if body.para is not None:
            fila.para = mf.correos(body.para)
        if body.cc is not None:
            fila.cc = mf.correos(body.cc)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if body.asunto is not None:
        fila.asunto = mf.una_linea(body.asunto, 300)
    if body.texto is not None:
        texto = mf.texto_limpio(body.texto, mf.MAX_CUERPO)
        if not texto:
            raise HTTPException(status_code=422, detail="El borrador quedó vacío.")
        fila.texto = texto
    if not fila.para and not fila.correo_id:
        raise HTTPException(status_code=422, detail="Falta a quién mandarlo.")
    await db.commit()
    await db.refresh(fila)
    return mf.item(fila)


class Decision(BaseModel):
    decision: Literal["mandar", "borrador", "descartar"]
    # «Mandar» exige que lo confirme en la pantalla (el botón «Sí, mandar»).
    confirmo: bool = False


@router.post("/bandeja/{item_id}/decidir")
async def decidir(item_id: int, body: Decision, request: Request, usuario: User = Depends(quien_entra),
                  db: AsyncSession = Depends(get_db)) -> dict:
    """Lo que ella decide de un borrador. Mandarlo o dejarlo en sus Borradores de Outlook lo hace la rutina en su
    próxima vuelta (queda «aprobado»); descartarlo lo saca y borra el texto. Solo de quien tiene Mini Fer con su
    correo: lo de una cuenta de prueba no va a ningún Outlook."""
    fila = await _de_ella(db, usuario, item_id)
    if fila.tipo != mf.BORRADOR or fila.estado not in mf.SE_DECIDE:
        raise HTTPException(status_code=409, detail="Ese borrador ya se decidió.")
    if body.decision == mf.DESCARTAR:
        fila.estado, fila.texto, fila.decidido_at, fila.resuelto_at = mf.DESCARTADO, "", _ahora(), _ahora()
        await db.commit()
        await db.refresh(fila)
        return mf.item(fila)
    if not await mf.es_duena(db, usuario):
        raise HTTPException(status_code=409, detail=SOLO_CON_CORREO)
    if body.decision == mf.MANDAR and not body.confirmo:
        raise HTTPException(status_code=422, detail=CONFIRMA)
    if not fila.texto.strip() or (not fila.para and not fila.correo_id):
        raise HTTPException(status_code=422, detail="Al borrador le falta el texto o a quién mandarlo.")
    fila.estado = mf.APROBADO
    fila.como = "enviar" if body.decision == mf.MANDAR else "borrador"
    fila.decidido_at, fila.resuelto_at, fila.nota = _ahora(), None, ""
    # La auditoría: que lo aprobó ella, cómo y a cuántos, sin el texto ni las direcciones.
    db.add(AuditLog(user_id=usuario.id, action="mini_fer.correo_aprobado", resource="mini_fer_bandeja",
                    resource_id=str(fila.id), ip_address=request.client.host if request.client else None,
                    details={"como": fila.como, "destinatarios": len(fila.para or []) + len(fila.cc or [])}))
    await db.commit()
    await db.refresh(fila)
    return mf.item(fila)


@router.post("/bandeja/{item_id}/visto")
async def visto(item_id: int, usuario: User = Depends(quien_entra), db: AsyncSession = Depends(get_db)) -> dict:
    fila = await _de_ella(db, usuario, item_id)
    if fila.tipo != mf.RESUMEN:
        raise HTTPException(status_code=409, detail="Eso no es un resumen de un correo.")
    fila.estado = mf.VISTO
    await db.commit()
    await db.refresh(fila)
    return mf.item(fila)


@router.delete("/conversacion")
async def borrar_conversacion(usuario: User = Depends(quien_entra), db: AsyncSession = Depends(get_db)) -> dict:
    """Borra su conversación con Mini Fer, los resúmenes y los borradores, salvo lo que ya aprobó y la rutina todavía
    no mandó (eso se termina de mandar). La memoria no: esa se borra en «Qué recuerdo de vos»."""
    r = await db.execute(delete(MiniFerBandeja).where(
        MiniFerBandeja.user_id == usuario.id, MiniFerBandeja.estado != mf.APROBADO), execution_options=mf.SIN_SINCRONIZAR)
    await db.commit()
    return {"borrados": r.rowcount or 0}


# --- La memoria: «Qué recuerdo de vos» -----------------------------------------

class RecuerdoNuevo(BaseModel):
    tipo: str = Field(default="dato", max_length=20)
    texto: str = Field(..., min_length=1, max_length=mf.MAX_RECUERDO)


class CambioDeRecuerdo(BaseModel):
    tipo: str | None = Field(default=None, max_length=20)
    texto: str | None = Field(default=None, min_length=1, max_length=mf.MAX_RECUERDO)


@router.get("/memoria")
async def memoria(usuario: User = Depends(quien_entra), db: AsyncSession = Depends(get_db)) -> dict:
    return {"tipos": list(mf.TIPOS_DE_RECUERDO), "recuerdos": [mf.recuerdo(r) for r in await mf.recuerdos_de(db, usuario.id)]}


@router.post("/memoria", status_code=201)
async def contarle(body: RecuerdoNuevo, usuario: User = Depends(quien_entra), db: AsyncSession = Depends(get_db)) -> dict:
    """Algo que ella le cuenta a mano para que lo tenga en cuenta."""
    try:
        r = await mf.recordar(db, usuario.id, body.tipo, body.texto, "usuaria")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    await db.commit()
    await db.refresh(r)
    return mf.recuerdo(r)


async def _recuerdo_de(db: AsyncSession, user_id: int, recuerdo_id: int) -> MiniFerRecuerdo:
    r = await db.get(MiniFerRecuerdo, recuerdo_id)
    if r is None or r.user_id != user_id:
        raise HTTPException(status_code=404, detail="No encontré ese recuerdo.")
    return r


def _cambiar(r: MiniFerRecuerdo, body: CambioDeRecuerdo) -> None:
    if body.texto is not None:
        texto = mf.una_linea(body.texto, mf.MAX_RECUERDO)
        if not texto:
            raise HTTPException(status_code=422, detail="El recuerdo está vacío.")
        r.texto = texto
    if body.tipo is not None:
        r.tipo = mf.tipo_de_recuerdo(body.tipo)
    r.updated_at = _ahora()


@router.patch("/memoria/{recuerdo_id}")
async def corregir_recuerdo(recuerdo_id: int, body: CambioDeRecuerdo, usuario: User = Depends(quien_entra),
                            db: AsyncSession = Depends(get_db)) -> dict:
    r = await _recuerdo_de(db, usuario.id, recuerdo_id)
    _cambiar(r, body)
    r.origen = "usuaria"
    await db.commit()
    await db.refresh(r)
    return mf.recuerdo(r)


@router.delete("/memoria/{recuerdo_id}")
async def olvidar(recuerdo_id: int, usuario: User = Depends(quien_entra), db: AsyncSession = Depends(get_db)) -> dict:
    r = await _recuerdo_de(db, usuario.id, recuerdo_id)
    await db.delete(r)
    await db.commit()
    return {"ok": True}


@router.delete("/memoria")
async def olvidar_todo(usuario: User = Depends(quien_entra), db: AsyncSession = Depends(get_db)) -> dict:
    r = await db.execute(delete(MiniFerRecuerdo).where(MiniFerRecuerdo.user_id == usuario.id),
                         execution_options=mf.SIN_SINCRONIZAR)
    await db.commit()
    return {"borrados": r.rowcount or 0}


# ---------------------------------------------------------------------------
# La rutina (la cuenta de agente)
# ---------------------------------------------------------------------------

async def _persona(db: AsyncSession, user_id: int) -> User:
    """Para quién trabaja la rutina: alguien que puede entrar a /mini-fer (su dueña o un admin que la prueba)."""
    persona = await db.get(User, user_id)
    if persona is None or not persona.is_active or not await mf.puede_entrar(db, persona):
        raise HTTPException(status_code=404, detail="Esa persona no tiene Mini Fer.")
    return persona


@router.get("/agente/pendiente")
async def pendiente(_: User = Depends(la_rutina), db: AsyncSession = Depends(get_db)) -> dict:
    """Lo que mira la rutina cada pocos minutos: para quién hay algo que hacer. Siempre vienen las dueñas (su correo
    se revisa en cada vuelta) y, además, quien esté probando con un mensaje sin contestar. Anota la vuelta (la página
    la cuenta) y limpia lo viejo."""
    ahora = _ahora()
    await mf.limpiar(db, None, ahora)
    await db.execute(update(MiniFerDuena).values(rutina_vista_at=ahora), execution_options=mf.SIN_SINCRONIZAR)
    duenas = set((await db.execute(select(MiniFerDuena.user_id))).scalars().all())
    conteos = (await db.execute(
        select(MiniFerBandeja.user_id, MiniFerBandeja.tipo, MiniFerBandeja.estado, func.count())
        .where(((MiniFerBandeja.tipo == mf.MENSAJE) & (MiniFerBandeja.estado == mf.PENDIENTE))
               | ((MiniFerBandeja.tipo == mf.BORRADOR) & (MiniFerBandeja.estado == mf.APROBADO)))
        .group_by(MiniFerBandeja.user_id, MiniFerBandeja.tipo, MiniFerBandeja.estado)
    )).all()
    por_persona: dict[int, dict] = {uid: {"mensajes": 0, "aprobados": 0} for uid in duenas}
    for uid, tipo, _estado, n in conteos:
        c = por_persona.setdefault(uid, {"mensajes": 0, "aprobados": 0})
        c["mensajes" if tipo == mf.MENSAJE else "aprobados"] += int(n)
    personas = []
    if por_persona:
        usuarios = {u.id: u for u in (await db.execute(select(User).where(User.id.in_(list(por_persona))))).scalars().all()}
        for uid, c in sorted(por_persona.items()):
            u = usuarios.get(uid)
            if u is None or not u.is_active or not await mf.puede_entrar(db, u):
                continue
            # Lo aprobado de alguien sin correo no se manda nunca (decidir ya no lo deja aprobar).
            personas.append({"id": uid, "nombre": u.full_name, "conCorreo": uid in duenas,
                             "mensajesPendientes": c["mensajes"], "aprobados": c["aprobados"] if uid in duenas else 0})
    await db.commit()
    return {
        "enHorario": mf.en_horario(ahora.astimezone(URUGUAY)),
        "hayTrabajo": any(p["mensajesPendientes"] or p["aprobados"] for p in personas),
        "personas": personas,
    }


@router.get("/agente/{user_id}/trabajo")
async def trabajo(user_id: int, _: User = Depends(la_rutina), db: AsyncSession = Depends(get_db)) -> dict:
    """Todo lo que necesita la rutina para una persona: lo que le escribió sin contestar, lo último de la
    conversación (para el contexto), los borradores aprobados para mandar, los propuestos (para no repetirlos), los
    correos que ya resumió (para no repetirlos) y la memoria."""
    persona = await _persona(db, user_id)
    con_correo = await mf.es_duena(db, persona)
    filas = await mf.items_de(db, persona.id)
    conversacion = [f for f in filas if f.tipo in (mf.MENSAJE, mf.RESPUESTA)][-mf.MAX_CONTEXTO:]
    hoy = datetime.now(URUGUAY)
    return {
        "persona": {"id": persona.id, "nombre": persona.full_name, "conCorreo": con_correo},
        "ahora": hoy.isoformat(),
        "pendientes": [mf.item(f) for f in filas if f.tipo == mf.MENSAJE and f.estado == mf.PENDIENTE],
        "conversacion": [mf.item(f) for f in conversacion],
        "aprobados": [mf.item(f) for f in filas if f.tipo == mf.BORRADOR and f.estado == mf.APROBADO] if con_correo else [],
        "propuestos": [mf.item(f) for f in filas if f.tipo == mf.BORRADOR and f.estado in mf.SE_DECIDE],
        "resumenesRecientes": [{"id": f.id, "correoId": f.correo_id, "asunto": f.asunto, "estado": f.estado}
                               for f in filas if f.tipo == mf.RESUMEN],
        "memoria": [mf.recuerdo(r) for r in await mf.recuerdos_de(db, persona.id)],
    }


@router.get("/agente/{user_id}/contexto")
async def contexto(user_id: int, _: User = Depends(la_rutina), db: AsyncSession = Depends(get_db)) -> dict:
    """Lo que sabe de la plataforma, de la misma fuente que Don Tino: la guía de uso (app/services/guia.py, la de la
    pantalla /ayuda, que se actualiza sola con cada cambio), qué partes puede usar ella, qué ve del calendario y las
    consultas de solo lectura de Don Tino que puede hacer con sus permisos (POST .../consultar)."""
    from app.api.routes import chat

    persona = await _persona(db, user_id)
    secciones = guia.secciones_para(persona, await guia.tiene_local(db, persona))
    return {
        "persona": {"id": persona.id, "nombre": persona.full_name},
        "hoy": chat._contexto_del_dia(persona, secciones=[s.titulo for s in secciones]),
        "guia": guia.como_texto(base_url=settings.FRONTEND_URL),
        "consultas": [{"nombre": t["name"], "descripcion": t["description"], "entrada": t["input_schema"]}
                      for t in chat._tools_para(persona)],
    }


class Consulta(BaseModel):
    herramienta: str = Field(..., min_length=1, max_length=60)
    entrada: dict = Field(default_factory=dict)


@router.post("/agente/{user_id}/consultar")
async def consultar(user_id: int, body: Consulta, _: User = Depends(la_rutina), db: AsyncSession = Depends(get_db)) -> dict:
    """Una consulta de Don Tino (el calendario, sus tareas, el tablero, los pedidos de Redexpres, un precio, una
    cenefa), con los permisos de ella: lo que no puede ver, tampoco se lo cuenta Mini Fer. Todas son de solo lectura."""
    from app.api.routes import chat

    persona = await _persona(db, user_id)
    salida = await chat._ejecutar_tool(body.herramienta, body.entrada or {}, persona, db)
    try:
        return {"resultado": json.loads(salida)}
    except (TypeError, ValueError):
        return {"resultado": salida}


class Fuente(BaseModel):
    titulo: str = Field(default="", max_length=300)
    url: str = Field(..., max_length=500)


class ItemNuevo(BaseModel):
    tipo: Literal["respuesta", "resumen", "borrador"]
    texto: str = Field(default="", max_length=mf.MAX_RESPUESTA)
    # respuesta: a qué mensajes contesta (si no viene, a todos los pendientes). borrador: a qué resumen.
    respondeA: list[int] = Field(default_factory=list, max_length=50)
    fuentes: list[Fuente] = Field(default_factory=list, max_length=20)
    correoId: str = Field(default="", max_length=512)
    de: str = Field(default="", max_length=320)
    asunto: str = Field(default="", max_length=300)
    importancia: str = Field(default="", max_length=8)
    recibido: datetime | None = None
    para: list[str] = Field(default_factory=list, max_length=mf.MAX_DESTINATARIOS)
    cc: list[str] = Field(default_factory=list, max_length=mf.MAX_DESTINATARIOS)
    aTodos: bool = False
    adjuntos: str = Field(default="", max_length=300)


@router.post("/agente/{user_id}/items", status_code=201)
async def dejar(user_id: int, body: ItemNuevo, _: User = Depends(la_rutina), db: AsyncSession = Depends(get_db)) -> dict:
    """Lo que deja la rutina en la bandeja de una persona.

    - respuesta: lo que contesta Mini Fer; los mensajes que contesta pasan a «contestado».
    - resumen: un correo nuevo importante (uno por correo: si ya estaba, se actualiza).
    - borrador: una respuesta o un correo nuevo para que ella lo apruebe (si ya había uno sin decidir para el mismo
      correo, se reemplaza). El correo es solo de su dueña: a una cuenta de prueba no se le deja ninguno."""
    persona = await _persona(db, user_id)
    if body.tipo == mf.RESPUESTA:
        return await _responder(db, persona, body)
    if not await mf.es_duena(db, persona):
        raise HTTPException(status_code=409, detail=SOLO_CON_CORREO)
    if body.tipo == mf.RESUMEN:
        return await _resumir(db, persona, body)
    return await _proponer(db, persona, body)


async def _responder(db: AsyncSession, persona: User, body: ItemNuevo) -> dict:
    texto = mf.texto_limpio(body.texto, mf.MAX_RESPUESTA)
    if not texto:
        raise HTTPException(status_code=422, detail="La respuesta está vacía.")
    pendientes = (await db.execute(select(MiniFerBandeja).where(
        MiniFerBandeja.user_id == persona.id, MiniFerBandeja.tipo == mf.MENSAJE,
        MiniFerBandeja.estado == mf.PENDIENTE))).scalars().all()
    contesta = [m for m in pendientes if not body.respondeA or m.id in body.respondeA]
    for m in contesta:
        m.estado = mf.CONTESTADO
    fila = MiniFerBandeja(
        user_id=persona.id, tipo=mf.RESPUESTA, estado=mf.LISTA, texto=texto,
        responde_a_id=max((m.id for m in contesta), default=None),
        fuentes=mf.fuentes([f.model_dump() for f in body.fuentes]),
    )
    db.add(fila)
    await db.commit()
    await db.refresh(fila)
    return mf.item(fila)


async def _resumir(db: AsyncSession, persona: User, body: ItemNuevo) -> dict:
    correo_id = body.correoId.strip()
    texto = mf.texto_limpio(body.texto, mf.MAX_RESUMEN)
    if not correo_id or not texto:
        raise HTTPException(status_code=422, detail="El resumen necesita el id del correo y el resumen.")
    fila = (await db.execute(select(MiniFerBandeja).where(
        MiniFerBandeja.user_id == persona.id, MiniFerBandeja.tipo == mf.RESUMEN,
        MiniFerBandeja.correo_id == correo_id))).scalars().first()
    nuevo = fila is None
    if nuevo:
        fila = MiniFerBandeja(user_id=persona.id, tipo=mf.RESUMEN, estado=mf.NUEVO, correo_id=correo_id)
        db.add(fila)
    fila.texto = texto
    fila.de = mf.una_linea(body.de, 320)
    fila.asunto = mf.una_linea(body.asunto, 300)
    fila.importancia = body.importancia if body.importancia in mf.IMPORTANCIAS else "media"
    fila.recibido_at = body.recibido
    await db.commit()
    await db.refresh(fila)
    return {**mf.item(fila), "yaEstaba": not nuevo}


async def _proponer(db: AsyncSession, persona: User, body: ItemNuevo) -> dict:
    texto = mf.texto_limpio(body.texto, mf.MAX_CUERPO)
    try:
        para, cc = mf.correos(body.para), mf.correos(body.cc)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    resumen = None
    if body.respondeA:
        resumen = await db.get(MiniFerBandeja, body.respondeA[0])
        if resumen is None or resumen.user_id != persona.id or resumen.tipo != mf.RESUMEN:
            raise HTTPException(status_code=422, detail="Ese resumen no es de esta persona.")
    correo_id = body.correoId.strip() or (resumen.correo_id if resumen else "")
    if not texto or (not para and not correo_id):
        raise HTTPException(status_code=422, detail="El borrador necesita el texto y a quién va (o a qué correo responde).")
    fila = None
    if correo_id:
        fila = (await db.execute(select(MiniFerBandeja).where(
            MiniFerBandeja.user_id == persona.id, MiniFerBandeja.tipo == mf.BORRADOR,
            MiniFerBandeja.correo_id == correo_id, MiniFerBandeja.estado.in_(mf.SE_DECIDE)))).scalars().first()
    if fila is None:
        fila = MiniFerBandeja(user_id=persona.id, tipo=mf.BORRADOR, para=[], cc=[])
        db.add(fila)
    fila.estado, fila.texto, fila.correo_id = mf.PROPUESTO, texto, correo_id
    fila.responde_a_id = resumen.id if resumen else None
    # Al reemplazar uno sin decidir, lo que no se manda de nuevo queda como estaba.
    fila.para, fila.cc, fila.a_todos = para or list(fila.para or []), cc or list(fila.cc or []), bool(body.aTodos)
    fila.asunto = mf.una_linea(body.asunto, 300) or (f"RE: {resumen.asunto}" if resumen and resumen.asunto else "")
    fila.de = resumen.de if resumen else ""
    fila.adjuntos = mf.una_linea(body.adjuntos, 300)
    fila.nota = ""
    await db.commit()
    await db.refresh(fila)
    return mf.item(fila)


class Resultado(BaseModel):
    resultado: Literal["enviado", "en_borradores", "fallo"]
    nota: str = Field(default="", max_length=300)


@router.post("/agente/items/{item_id}/resultado")
async def resultado(item_id: int, body: Resultado, agente: User = Depends(la_rutina),
                    db: AsyncSession = Depends(get_db)) -> dict:
    """Cómo terminó un borrador que ella aprobó. Mandado o dejado en sus Borradores: el texto se borra de la
    plataforma (queda en su Outlook). Si falló, el texto se queda para que lo copie o lo vuelva a mandar. Queda en la
    auditoría, sin el texto ni las direcciones."""
    fila = await db.get(MiniFerBandeja, item_id)
    if fila is None or fila.tipo != mf.BORRADOR:
        raise HTTPException(status_code=404, detail=NO_ESTA)
    if fila.estado != mf.APROBADO:
        raise HTTPException(status_code=409, detail="Ese borrador no está aprobado para mandar.")
    fila.estado, fila.resuelto_at, fila.nota = body.resultado, _ahora(), mf.una_linea(body.nota, 300)
    if body.resultado in (mf.ENVIADO, mf.EN_BORRADORES):
        fila.texto = ""
    db.add(AuditLog(user_id=fila.user_id, action=f"mini_fer.correo_{body.resultado}", resource="mini_fer_bandeja",
                    resource_id=str(fila.id),
                    details={"por": "rutina", "agente": agente.id, "como": fila.como,
                             "destinatarios": len(fila.para or []) + len(fila.cc or [])}))
    await db.commit()
    await db.refresh(fila)
    return mf.item(fila)


class RecuerdoDeLaRutina(BaseModel):
    tipo: str = Field(default="dato", max_length=20)
    texto: str = Field(..., min_length=1, max_length=mf.MAX_RECUERDO)


@router.post("/agente/{user_id}/memoria", status_code=201)
async def aprender(user_id: int, body: RecuerdoDeLaRutina, _: User = Depends(la_rutina),
                   db: AsyncSession = Depends(get_db)) -> dict:
    """Lo que aprendió de ella (si ya lo sabía, lo actualiza en vez de repetirlo)."""
    persona = await _persona(db, user_id)
    try:
        r = await mf.recordar(db, persona.id, body.tipo, body.texto, "mini_fer")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    await db.commit()
    await db.refresh(r)
    return mf.recuerdo(r)


@router.patch("/agente/{user_id}/memoria/{recuerdo_id}")
async def corregir_lo_aprendido(user_id: int, recuerdo_id: int, body: CambioDeRecuerdo, _: User = Depends(la_rutina),
                                db: AsyncSession = Depends(get_db)) -> dict:
    persona = await _persona(db, user_id)
    r = await _recuerdo_de(db, persona.id, recuerdo_id)
    _cambiar(r, body)
    await db.commit()
    await db.refresh(r)
    return mf.recuerdo(r)


@router.delete("/agente/{user_id}/memoria/{recuerdo_id}")
async def olvidar_lo_aprendido(user_id: int, recuerdo_id: int, _: User = Depends(la_rutina),
                               db: AsyncSession = Depends(get_db)) -> dict:
    persona = await _persona(db, user_id)
    r = await _recuerdo_de(db, persona.id, recuerdo_id)
    await db.delete(r)
    await db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# El superadmin: quién tiene Mini Fer
# ---------------------------------------------------------------------------

@router.get("/duenas")
async def duenas(_: User = Depends(solo_superadmin), db: AsyncSession = Depends(get_db)) -> list[dict]:
    filas = (await db.execute(
        select(MiniFerDuena, User).join(User, User.id == MiniFerDuena.user_id).order_by(User.full_name)
    )).all()
    return [{"id": u.id, "nombre": u.full_name, "email": u.email, "asignada": d.asignada_at.isoformat() if d.asignada_at else None}
            for d, u in filas]


@router.put("/duenas/{user_id}")
async def asignar(user_id: int, request: Request, admin: User = Depends(solo_superadmin),
                  db: AsyncSession = Depends(get_db)) -> dict:
    """Le da Mini Fer a una persona del equipo (en lugar de Don Tino). No le cambia ningún permiso."""
    u = await db.get(User, user_id)
    if u is None or not u.is_active:
        raise HTTPException(status_code=404, detail="No encontré esa cuenta.")
    if u.es_externo or u.clave_fija:
        raise HTTPException(status_code=422, detail="Mini Fer es para una persona del equipo, no para una cuenta "
                                                    "externa ni de agente.")
    if await db.get(MiniFerDuena, user_id) is None:
        db.add(MiniFerDuena(user_id=user_id, asignada_por_id=admin.id))
        db.add(AuditLog(user_id=admin.id, action="mini_fer.asignado", resource="user", resource_id=str(user_id),
                        ip_address=request.client.host if request.client else None))
        await db.commit()
    return {"id": u.id, "nombre": u.full_name, "email": u.email}


@router.delete("/duenas/{user_id}")
async def sacar(user_id: int, request: Request, admin: User = Depends(solo_superadmin),
                db: AsyncSession = Depends(get_db)) -> dict:
    """Le saca Mini Fer (vuelve Don Tino). Su conversación y su memoria quedan guardadas para ella (si se lo vuelven
    a dar, siguen ahí); los borradores sin mandar se descartan, para que la rutina no mande nada."""
    d = await db.get(MiniFerDuena, user_id)
    if d is None:
        raise HTTPException(status_code=404, detail="Esa persona no tiene Mini Fer.")
    await db.delete(d)
    await db.execute(update(MiniFerBandeja).where(
        MiniFerBandeja.user_id == user_id, MiniFerBandeja.tipo == mf.BORRADOR,
        MiniFerBandeja.estado.in_((mf.PROPUESTO, mf.APROBADO, mf.FALLO))
    ).values(estado=mf.DESCARTADO, texto="", resuelto_at=_ahora()), execution_options=mf.SIN_SINCRONIZAR)
    db.add(AuditLog(user_id=admin.id, action="mini_fer.sacado", resource="user", resource_id=str(user_id),
                    ip_address=request.client.host if request.client else None))
    await db.commit()
    return {"ok": True}
