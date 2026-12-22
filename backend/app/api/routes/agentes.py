"""Lo que el Escuadrón aprende de la plataforma (Ivan, 15/12/2026: «quiero conexión, aprendizaje»).

Valentina, Lucía y Ramiro trabajan con la API en Precios, Finanzas, Cenefas y
Redes Sociales (app/services/agentes.py). Lo que la gente corrige de eso queda
como señal; en sus rutinas (con la cuenta de Claude de Ivan) las revisan y lo
que enseña algo lo anotan en su memoria, que usan la próxima vez acá. Estas
rutas son las de las rutinas (las cuentas de agente, con `escuadron.contar`)
y las de un admin que quiera mirar. Clientes VIP tiene las suyas (es
confidencial): routes/clientes_vip.py.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_any_permission
from app.models.agente_memoria import AgenteMemoria
from app.models.agente_senal import AgenteSenal
from app.models.user import User
from app.services import agentes

router = APIRouter(prefix="/agentes", tags=["agentes"])

DEL_ESCUADRON = require_any_permission("escuadron.contar", "platform.admin")
MAX_SENALES = 500


def _ambito_de(agente: str, ambito: str) -> str:
    """El ámbito, si es de ese agente (Clientes VIP no: tiene sus rutas). Si no, 404."""
    propio = ambito in agentes.POR_AMBITO and agentes.POR_AMBITO[ambito].agente == agente
    if not (propio or (agente == "valentina" and ambito == "campanas")):
        raise HTTPException(status_code=404, detail="Ese agente no tiene ese ámbito.")
    return ambito


def _nota(n: AgenteMemoria) -> dict:
    return {"id": n.id, "agente": n.agente, "ambito": n.ambito, "tema": n.tema, "texto": n.texto,
            "fuente": n.fuente, "activo": n.activo,
            "creada": n.created_at.isoformat() if n.created_at else None}


@router.get("")
async def que_hace_cada_uno(_: User = Depends(DEL_ESCUADRON)) -> list[dict]:
    """Las tareas con la API de cada uno y de quién las heredó."""
    return [{"agente": t.agente, "ambito": t.ambito, "donde": t.donde, "que": t.que, "heredada_de": t.heredada_de}
            for t in agentes.TAREAS]


@router.get("/{agente}/memoria")
async def memoria(agente: str, ambito: str = Query(...), todas: bool = False,
                  _: User = Depends(DEL_ESCUADRON), db: AsyncSession = Depends(get_db)) -> list[dict]:
    ambito = _ambito_de(agente, ambito)
    q = select(AgenteMemoria).where(AgenteMemoria.agente == agente, AgenteMemoria.ambito == ambito)
    if not todas:
        q = q.where(AgenteMemoria.activo.is_(True))
    filas = (await db.execute(q.order_by(AgenteMemoria.tema, AgenteMemoria.id))).scalars().all()
    return [_nota(n) for n in filas]


class NotaNueva(BaseModel):
    ambito: str = Field(min_length=1, max_length=40)
    tema: str = Field(min_length=1, max_length=120)
    texto: str = Field(min_length=1, max_length=2000)
    fuente: str = Field(default="", max_length=240)


@router.post("/{agente}/memoria", status_code=201)
async def anotar(agente: str, body: NotaNueva, _: User = Depends(DEL_ESCUADRON),
                 db: AsyncSession = Depends(get_db)) -> dict:
    ambito = _ambito_de(agente, body.ambito)
    n = AgenteMemoria(agente=agente, ambito=ambito, tema=" ".join(body.tema.split()),
                      texto=body.texto.strip(), fuente=" ".join(body.fuente.split()))
    db.add(n)
    await db.commit()
    await db.refresh(n)
    agentes.olvidar()
    return _nota(n)


@router.post("/{agente}/memoria/{nota_id}/retirar")
async def retirar(agente: str, nota_id: int, _: User = Depends(DEL_ESCUADRON),
                  db: AsyncSession = Depends(get_db)) -> dict:
    n = await db.get(AgenteMemoria, nota_id)
    if n is None or n.agente != agente or n.ambito == "clientes_vip":
        raise HTTPException(status_code=404, detail="No encontré esa nota.")
    n.activo = False
    await db.commit()
    agentes.olvidar()
    return _nota(n)


@router.get("/{agente}/senales")
async def senales(agente: str, ambito: str | None = None, pendientes: bool = True,
                  limite: int = Query(200, ge=1, le=MAX_SENALES),
                  _: User = Depends(DEL_ESCUADRON), db: AsyncSession = Depends(get_db)) -> list[dict]:
    """Lo que la gente corrigió de lo que hizo el agente (sin nombres: solo si fue la misma persona)."""
    q = select(AgenteSenal).where(AgenteSenal.agente == agente)
    if ambito:
        q = q.where(AgenteSenal.ambito == _ambito_de(agente, ambito))
    if pendientes:
        q = q.where(AgenteSenal.revisada.is_(False))
    filas = (await db.execute(q.order_by(AgenteSenal.id).limit(limite))).scalars().all()
    return [{"id": s.id, "ambito": s.ambito, "tipo": s.tipo, "detalle": s.detalle, "persona": s.user_id,
             "cuando": s.created_at.isoformat() if s.created_at else None} for s in filas]


class Revisadas(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=MAX_SENALES)


@router.post("/{agente}/senales/revisadas")
async def marcar_revisadas(agente: str, body: Revisadas, _: User = Depends(DEL_ESCUADRON),
                           db: AsyncSession = Depends(get_db)) -> dict:
    """Las da por revisadas. `ya_no_estan`: las que no encontró. Una señal que la persona puede cambiar
    (la marca de una placa de RRSS) no se edita: se borra y se anota otra. Si eso pasó entre que la
    rutina las bajó y las marca, la vieja ya no está y la nueva sigue pendiente para la próxima vuelta;
    lo que se haya sacado de la vieja hay que revisarlo (skill aprender-de-la-plataforma)."""
    r = await db.execute(update(AgenteSenal).where(AgenteSenal.agente == agente, AgenteSenal.id.in_(body.ids))
                         .values(revisada=True).returning(AgenteSenal.id))
    marcadas = set(r.scalars().all())
    await db.commit()
    return {"revisadas": len(marcadas), "ya_no_estan": sorted(set(body.ids) - marcadas)}
