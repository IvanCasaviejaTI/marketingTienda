"""«Volver a bajar las de antes»: las cenefas que generé en las últimas 24 horas (H-201).

El archivo de cada corrida se guarda CENEFAS_RETENCION_HORAS horas (24) y se
puede volver a bajar (jobs/{id}/download, lotes/{id}/download), pero si se
cerraba la pestaña no había forma de encontrarlo: el listado de /jobs es de
todos y no sirve para eso. Esta lista es solo de quien pregunta, también para
el superusuario: son sus cenefas, no un panel de control.

Nunca lee los archivos (pesan MB cada uno) ni manda nada del Excel: solo lo
que hace falta para reconocer la corrida y bajarla.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.cenefas_v2 import _SIN_ARCHIVOS
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import require_permission
from app.models.cenefa_job import CenefaJob
from app.models.user import User

router = APIRouter(prefix="/tools/cenefas/v2", tags=["cenefas-v2"])

# Tope de filas, solo contra un caso raro: un lote solo ya puede tener 100
# cenefas (20 Excel × 5 plantillas). Con 50, un lote grande se comía la lista,
# las sueltas no aparecían y «Bajar todas (n)» contaba de menos (Ramiro,
# 29/12/2026). Cada fila es chica (sin archivos ni datos del Excel).
_MAXIMO = 500


@router.get("/mias")
async def listar_mias(
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Mis cenefas listas de las últimas CENEFAS_RETENCION_HORAS horas, con el archivo todavía guardado."""
    horas = settings.CENEFAS_RETENCION_HORAS
    terminada = func.coalesce(CenefaJob.completed_at, CenefaJob.created_at)
    corte = datetime.now(timezone.utc) - timedelta(hours=horas)
    result = await db.execute(
        select(CenefaJob)
        .options(*_SIN_ARCHIVOS)
        .where(
            CenefaJob.created_by == current_user.id,
            CenefaJob.status == "done",
            # La purga deja el status en "done" y borra el archivo: se pregunta
            # en SQL, sin traer los bytes.
            CenefaJob.result_bytes.isnot(None),
            terminada >= corte,
        )
        .order_by(terminada.desc())
        .limit(_MAXIMO)
    )
    salida = []
    for j in result.scalars().all():
        cuando = j.completed_at or j.created_at
        salida.append({
            "job_id": str(j.id),
            "lote_id": str(j.lote_id) if j.lote_id else None,
            "plantilla": j.template_nombre,
            "excel": j.excel_nombre,
            "formato": j.format,
            "completed_at": cuando.isoformat() if cuando else None,
            "vence_at": (cuando + timedelta(hours=horas)).isoformat() if cuando else None,
        })
    return salida
