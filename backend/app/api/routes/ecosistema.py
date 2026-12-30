"""El ecosistema conectado (Ivan, 28/12/2026): la plataforma junta lo que pasa en todas sus partes. Ver
app/services/ecosistema_mes.py.

  GET /ecosistema/mes?mes=AAAA-MM   — lo que pasó en el mes: las acciones del Calendario, las campañas de la
                                      competencia, los cambios de precio y las acciones de Clientes VIP, cada fuente
                                      solo si la persona la puede ver (etapa 1, «El mes», en Clientes VIP)

Se entra con el permiso de alguna de las fuentes; cada una se mira después con lo suyo (lo de Clientes VIP, que es
confidencial, solo con clientes_vip.view). Las cuentas externas no llegan (no es una de sus rutas: app/core/deps.py).
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_any_permission
from app.models.user import User
from app.services import ecosistema_mes as em

router = APIRouter(prefix="/ecosistema", tags=["ecosistema"])


@router.get("/mes")
async def el_mes(
    mes: str = Query(..., max_length=7, description="El mes, como AAAA-MM"),
    usuario: User = Depends(require_any_permission(*em.PERMISOS)),
    db: AsyncSession = Depends(get_db),
):
    """Los eventos del mes, ordenados por fecha, y de cada fuente que la persona ve cuántos hay y si se pudo leer.
    Sin ninguna fuente que pueda ver (por ejemplo, solo el Calendario con el alcance en «No lo ve»), 403."""
    try:
        cual = em.leer_mes(mes)
    except em.MesInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not em.fuentes_que_ve(usuario):
        raise HTTPException(status_code=403, detail="No tenés acceso a ninguna de las partes que arman el mes.")
    return await em.el_mes(db, usuario, cual)
