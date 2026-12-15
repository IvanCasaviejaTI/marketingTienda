"""La pizarra de la oficina del Escuadrón (Ivan, 15/12/2026): lo que nos
pidieron y el plan grande. Ver app/models/pizarra_escuadron.py.

La escriben los agentes (Valentina anota lo que le piden por mail) y los
admins; la ve todo el que entra a la oficina. Quién pidió cada cosa, solo el
equipo de Tienda (escuadron_archivo.ve_correos).
"""
from __future__ import annotations

from sqlalchemy import case, select

from app.models.pizarra_escuadron import ESTADOS, LADOS, PizarraEscuadron

MAX_TITULO = 200
MAX_DETALLE = 2000
MAX_QUIEN = 120
# Primero lo que está en curso, después lo anotado y al final lo hecho.
_ORDEN_ESTADO = case((PizarraEscuadron.estado.in_(("plan_listo", "aprobado", "en_curso", "para_ivan")), 0),
                     (PizarraEscuadron.estado == "anotado", 1), else_=2)


def es_admin(usuario) -> bool:
    """Quien puede pedir cambios y aprobar planes: un admin (Ivan: «esto solo puede pedirlo un
    administrador»). Pura."""
    return bool(getattr(usuario, "is_superuser", False)) or "platform.admin" in (getattr(usuario, "permissions", None) or [])


def puede_responder(fila: PizarraEscuadron, usuario) -> bool:
    """Si esa persona puede aprobar (o pedir cambios a) el plan: quien lo pidió o un admin, y solo
    con el plan listo. Pura."""
    if fila.estado != "plan_listo" or usuario is None:
        return False
    return fila.pedido_por_id == getattr(usuario, "id", None) or es_admin(usuario)


def como_json(fila: PizarraEscuadron, ve_nombres: bool, usuario=None) -> dict:
    return {
        "id": fila.id, "lado": fila.lado, "titulo": fila.titulo, "detalle": fila.detalle or "",
        "estado": fila.estado, "quien": (fila.quien or None) if ve_nombres else None,
        "creado": fila.creado_at.isoformat() if fila.creado_at else None,
        "actualizado": fila.actualizado_at.isoformat() if fila.actualizado_at else None,
        # Los pedidos de cambios (0116).
        "agente": getattr(fila, "agente", None), "pantalla": getattr(fila, "pantalla", None),
        "plan": getattr(fila, "plan", "") or "", "pr": getattr(fila, "pr", "") or "",
        "respuesta": getattr(fila, "respuesta", "") or "",
        "es_pedido_de_cambio": getattr(fila, "pedido_por_id", None) is not None,
        "puede_responder": puede_responder(fila, usuario),
    }


async def leer(db, ve_nombres: bool, usuario=None) -> dict:
    filas = (await db.execute(
        select(PizarraEscuadron).order_by(_ORDEN_ESTADO, PizarraEscuadron.orden, PizarraEscuadron.id)
    )).scalars().all()
    return {lado: [como_json(f, ve_nombres, usuario) for f in filas if f.lado == lado] for lado in LADOS}


def _texto(valor: str | None, tope: int) -> str:
    return " ".join(str(valor or "").split())[:tope] if tope <= MAX_TITULO else str(valor or "").strip()[:tope]


async def anotar(db, lado: str, titulo: str, detalle: str = "", quien: str | None = None,
                 estado: str = "anotado") -> PizarraEscuadron:
    if lado not in LADOS or estado not in ESTADOS:
        raise ValueError("lado es pedido o plan; estado, anotado, en_curso o hecho")
    titulo = _texto(titulo, MAX_TITULO)
    if not titulo:
        raise ValueError("falta el título")
    ultimo = (await db.execute(select(PizarraEscuadron.orden).where(PizarraEscuadron.lado == lado)
                               .order_by(PizarraEscuadron.orden.desc()).limit(1))).scalar()
    fila = PizarraEscuadron(lado=lado, titulo=titulo, detalle=_texto(detalle, MAX_DETALLE),
                            quien=_texto(quien, MAX_QUIEN) or None, estado=estado, orden=(ultimo or 0) + 1)
    db.add(fila)
    await db.flush()
    await db.refresh(fila)
    return fila


async def cambiar(db, fila_id: int, **campos) -> PizarraEscuadron | None:
    fila = await db.get(PizarraEscuadron, fila_id)
    if fila is None:
        return None
    antes = fila.estado
    if campos.get("estado") is not None:
        if campos["estado"] not in ESTADOS:
            raise ValueError("ese estado no existe en la pizarra")
        fila.estado = campos["estado"]
    if campos.get("plan") is not None:
        fila.plan = str(campos["plan"]).strip()[:MAX_PLAN]
    if campos.get("pr") is not None:
        pr = str(campos["pr"]).strip()
        if pr and not pr.startswith("https://github.com/"):
            raise ValueError("el PR es un link de GitHub")
        fila.pr = pr[:300]
    if campos.get("titulo") is not None:
        titulo = _texto(campos["titulo"], MAX_TITULO)
        if not titulo:
            raise ValueError("falta el título")
        fila.titulo = titulo
    if campos.get("detalle") is not None:
        fila.detalle = _texto(campos["detalle"], MAX_DETALLE)
    if campos.get("quien") is not None:
        fila.quien = _texto(campos["quien"], MAX_QUIEN) or None
    await db.flush()
    await db.refresh(fila)
    if fila.estado != antes and fila.pedido_por_id:
        await _avisar_a_quien_pidio(db, fila)
    return fila


# ---------------------------------------------------------------------------
# Los pedidos de cambios (0116): un admin le pide algo a un agente en su chat
# ---------------------------------------------------------------------------

MAX_PLAN = 6000
MAX_RESPUESTA = 1000
AVISO = "pedido_escuadron"

# Lo que le llega a quien lo pidió (la campanita, y el mail si lo tiene prendido) en cada paso.
_PASOS = {
    "plan_listo": "El Escuadrón armó el plan de tu pedido «{t}». Miralo en la pizarra de la oficina y decí si te parece bien.",
    "en_curso": "El Escuadrón está construyendo tu pedido «{t}».",
    "para_ivan": "Tu pedido «{t}» está hecho: ahora Ivan lo revisa y decide si va a pruebas o a producción.",
    "hecho": "Tu pedido «{t}» ya está publicado.",
    "descartado": "Tu pedido «{t}» quedó descartado. Si querés, hablalo con Ivan.",
}


def _aviso(user_id: int, mensaje: str, fila_id: int):
    from app.models.notificacion import Notificacion
    return Notificacion(user_id=user_id, tipo=AVISO, mensaje=mensaje[:1000], origen_tipo=AVISO, origen_ref=str(fila_id))


async def _avisar_a_quien_pidio(db, fila: PizarraEscuadron) -> None:
    texto = _PASOS.get(fila.estado)
    if texto and fila.pedido_por_id:
        db.add(_aviso(fila.pedido_por_id, texto.format(t=fila.titulo), fila.id))
        await db.flush()


async def _avisar_a_los_superadmin(db, mensaje: str, fila_id: int, salvo: int | None = None) -> None:
    from app.models.user import User
    ids = (await db.execute(select(User.id).where(User.is_superuser.is_(True), User.is_active.is_(True)))).scalars().all()
    for uid in ids:
        if uid != salvo:
            db.add(_aviso(uid, mensaje, fila_id))
    await db.flush()


async def pedir_cambio(db, agente: str, usuario, titulo: str, que_pide: str, por_que: str = "",
                       pantalla: str | None = None) -> PizarraEscuadron:
    """Lo anota en la pizarra como pedido de cambio (solo un admin). Avisa a Ivan (los superadmin)."""
    if not es_admin(usuario):
        raise PermissionError("Solo un admin puede pedir cambios en la plataforma.")
    detalle = que_pide.strip() + (f"\n\nPor qué: {por_que.strip()}" if por_que.strip() else "")
    fila = await anotar(db, "pedido", titulo, detalle, getattr(usuario, "full_name", None), "anotado")
    fila.pedido_por_id = usuario.id
    fila.agente = agente
    fila.pantalla = (pantalla or "")[:120] or None
    await db.flush()
    nombre = getattr(usuario, "full_name", None) or "Un admin"
    await _avisar_a_los_superadmin(db, f"{nombre} le pidió un cambio a {agente.capitalize()}: «{fila.titulo}». "
                                       "El Escuadrón arma el plan.", fila.id, salvo=usuario.id)
    return fila


async def responder_plan(db, fila_id: int, usuario, ok: bool, comentario: str = "") -> PizarraEscuadron | None:
    """Quien lo pidió (o un admin) aprueba el plan, o pide cambiarle algo (vuelve a anotado con lo que
    dijo, y el Escuadrón lo rehace)."""
    fila = await db.get(PizarraEscuadron, fila_id)
    if fila is None:
        return None
    if not puede_responder(fila, usuario):
        raise PermissionError("Ese plan no espera tu respuesta.")
    from datetime import datetime, timezone
    nombre = getattr(usuario, "full_name", None) or "Un admin"
    if ok:
        fila.estado = "aprobado"
        fila.aprobado_por_id = usuario.id
        fila.aprobado_at = datetime.now(timezone.utc)
        fila.respuesta = ""
        aviso = f"{nombre} aprobó el plan de «{fila.titulo}»: el Escuadrón lo construye y te llega para decidir."
    else:
        fila.estado = "anotado"
        fila.respuesta = (comentario or "").strip()[:MAX_RESPUESTA]
        aviso = f"{nombre} quiere cambiarle algo al plan de «{fila.titulo}»: el Escuadrón lo rehace."
    await db.flush()
    await db.refresh(fila)
    await _avisar_a_los_superadmin(db, aviso, fila.id, salvo=usuario.id)
    return fila
