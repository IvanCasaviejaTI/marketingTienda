"""Lo que lee el Escuadrón Lechuza para atender a la plataforma.

    GET /soporte/cadenas — las cadenas de la búsqueda en vivo que no contestan
                           (y las que se arreglaron hace poco)

Sin sesión, a propósito: la lee el workflow «Pedidos de la plataforma»
(.github/workflows/pedidos-de-la-plataforma.yml), que no tiene clave de la
plataforma ni hace falta darle una. Por eso trae solo lo técnico: la cadena,
cómo falla, desde cuándo y cuántas veces. Nada de personas, búsquedas ni
productos (ver soporte_cadenas.estado_publico).
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.services import soporte_cadenas

router = APIRouter(prefix="/soporte", tags=["soporte"])


@router.get("/cadenas")
@limiter.limit("30/minute")
async def cadenas(request: Request, db: AsyncSession = Depends(get_db)):
    return await soporte_cadenas.estado_publico(db)
