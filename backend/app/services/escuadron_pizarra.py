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
_ORDEN_ESTADO = case((PizarraEscuadron.estado == "en_curso", 0), (PizarraEscuadron.estado == "anotado", 1), else_=2)


def como_json(fila: PizarraEscuadron, ve_nombres: bool) -> dict:
    return {
        "id": fila.id, "lado": fila.lado, "titulo": fila.titulo, "detalle": fila.detalle or "",
        "estado": fila.estado, "quien": (fila.quien or None) if ve_nombres else None,
        "creado": fila.creado_at.isoformat() if fila.creado_at else None,
        "actualizado": fila.actualizado_at.isoformat() if fila.actualizado_at else None,
    }


async def leer(db, ve_nombres: bool) -> dict:
    filas = (await db.execute(
        select(PizarraEscuadron).order_by(_ORDEN_ESTADO, PizarraEscuadron.orden, PizarraEscuadron.id)
    )).scalars().all()
    return {lado: [como_json(f, ve_nombres) for f in filas if f.lado == lado] for lado in LADOS}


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
    if campos.get("estado") is not None:
        if campos["estado"] not in ESTADOS:
            raise ValueError("estado es anotado, en_curso o hecho")
        fila.estado = campos["estado"]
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
    return fila
