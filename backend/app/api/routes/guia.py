"""La guía de uso (/ayuda), con lo que la persona puede usar.

    GET /guia  — las secciones de la guía que ve quien pregunta

El contenido vive en app/services/guia.py, que es también lo que sabe Don
Tino (25/11/2026): se cambia en un solo lugar. Lo ve cualquier persona
logueada, también una agencia (solo sus secciones: su tablero, la tarjeta y
lo básico) y un local de Redexpres (Mi pedido y sus fotos).
"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.services import guia

router = APIRouter(prefix="/guia", tags=["guia"])


@router.get("")
async def ver_guia(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.services import mini_fer

    local = await guia.tiene_local(db, current_user)
    secciones = guia.secciones_para(current_user, local)
    # Quien tiene Mini Fer lee de Mini Fer donde los demás leen de Don Tino (Ivan, 30/12/2026).
    if await mini_fer.es_duena(db, current_user):
        secciones = guia.con_mini_fer(secciones)
    return {"secciones": guia.como_json(secciones)}
