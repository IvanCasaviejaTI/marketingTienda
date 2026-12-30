"""El ecosistema conectado (Ivan, 28/12/2026): la plataforma junta lo que pasa en todas sus partes. Ver
app/services/ecosistema_mes.py y app/services/ecosistema_cruce.py.

  GET /ecosistema/mes?mes=AAAA-MM     — lo que pasó en el mes: las acciones del Calendario, las campañas de la
                                        competencia, los cambios de precio y las acciones de Clientes VIP, cada fuente
                                        solo si la persona la puede ver (etapa 1, «El mes», en Clientes VIP)
  GET /ecosistema/cruce?mes=AAAA-MM   — esas acciones cruzadas con lo que compraron los VIP: cuáles movieron la venta
                                        de sus categorías (o de sus productos) y cuáles no, con el número y de dónde
                                        sale (etapa 2, en «El mes»), y las frases que lo dicen (etapa 3, en «¿Qué lo
                                        explica?» y para Valentina). Solo con clientes_vip.view.

/mes se entra con el permiso de alguna de las fuentes; cada una se mira después con lo suyo (lo de Clientes VIP, que es
confidencial, solo con clientes_vip.view). /cruce muestra la venta VIP: solo con clientes_vip.view, y cruza solo las
fuentes que la persona ve. Las cuentas externas no llegan (no es una de sus rutas: app/core/deps.py).
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_any_permission, require_permission
from app.models.user import User
from app.services import ecosistema_cruce as ec
from app.services import ecosistema_frases as ef
from app.services import ecosistema_mes as em

router = APIRouter(prefix="/ecosistema", tags=["ecosistema"])


def _mes(mes: str):
    try:
        return em.leer_mes(mes)
    except em.MesInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/mes")
async def el_mes(
    mes: str = Query(..., max_length=7, description="El mes, como AAAA-MM"),
    usuario: User = Depends(require_any_permission(*em.PERMISOS)),
    db: AsyncSession = Depends(get_db),
):
    """Los eventos del mes, ordenados por fecha, y de cada fuente que la persona ve cuántos hay y si se pudo leer.
    Sin ninguna fuente que pueda ver (por ejemplo, solo el Calendario con el alcance en «No lo ve»), 403."""
    cual = _mes(mes)
    if not em.fuentes_que_ve(usuario):
        raise HTTPException(status_code=403, detail="No tenés acceso a ninguna de las partes que arman el mes.")
    return await em.el_mes(db, usuario, cual)


@router.get("/cruce")
async def el_cruce(
    mes: str = Query(..., max_length=7, description="El mes, como AAAA-MM"),
    usuario: User = Depends(require_permission(ec.PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """Qué acciones del mes movieron la compra de los VIP y cuáles no: cada acción con sus categorías contra las que no
    tuvieron acción y contra el mismo mes del año anterior (o contra su grupo de control), los productos con cambios de
    precio de la competencia y de dónde sale cada número. `disponible: false` con el motivo si falta la venta VIP de
    alguno de los dos meses. `frases` (etapa 3): lo mismo en frases, cada una con su número y de dónde sale
    (app/services/ecosistema_frases.py)."""
    return await ef.cruce_con_frases(db, usuario, _mes(mes))
