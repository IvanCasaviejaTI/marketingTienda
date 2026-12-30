"""calendario_productos.py — la lista de productos de una acción (0134, 30/12/2026).

  GET    /calendario/barras/{id}/productos  — la lista, con quién la subió y cuándo
  PUT    /calendario/barras/{id}/productos  — subir el Excel (multipart: `archivo`); reemplaza la que había
  DELETE /calendario/barras/{id}/productos  — sacarla

La ve quien ve la acción y es del equipo (una cuenta externa, no: son precios). La sube y la saca quien edita el
calendario. Qué se acepta y cómo se lee: app/services/calendario_productos.py."""
import asyncio

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.api.routes.calendario import _barra_o_404
from app.core import externos
from app.core.database import get_db
from app.core.deps import client_ip, require_permission
from app.core.rate_limit import limiter
from app.models.audit_log import AuditLog
from app.models.calendario import CalendarioBarra
from app.models.calendario_productos import CalendarioProductos
from app.models.user import User
from app.services import calendario_productos as reglas
from app.services.adjuntos import nombre_limpio

router = APIRouter(prefix="/calendario", tags=["calendario-productos"])


async def _accion(db: AsyncSession, barra_id: str, usuario: User, *, bloquear: bool = False) -> CalendarioBarra:
    if externos.es_externo(usuario):
        raise HTTPException(status_code=403, detail="La lista de productos es del equipo")
    barra = await _barra_o_404(db, barra_id, usuario, bloquear=bloquear)
    if barra.seccion != "comercial":
        raise HTTPException(status_code=422, detail="La lista de productos va en las acciones comerciales")
    return barra


async def _lista(db: AsyncSession, barra_id: str) -> dict | None:
    fila = (await db.execute(
        select(CalendarioProductos, User.full_name).outerjoin(User, User.id == CalendarioProductos.subido_por_id)
        .options(undefer(CalendarioProductos.productos)).where(CalendarioProductos.barra_id == barra_id)
        .execution_options(populate_existing=True)
    )).first()
    if fila is None:
        return None
    x, quien = fila
    return {"archivo": x.archivo, "cantidad": x.cantidad, "subidoPor": quien, "subidoAt": x.subido_at.isoformat(),
            "productos": [{"sku": p[0], "descripcion": p[1], "oferta": p[2], "regular": p[3]} for p in x.productos]}


@router.get("/barras/{barra_id}/productos")
async def ver_productos(barra_id: str, current_user: User = Depends(require_permission("calendario.view")),
                        db: AsyncSession = Depends(get_db)):
    await _accion(db, barra_id, current_user)
    return {"lista": await _lista(db, barra_id)}


@router.put("/barras/{barra_id}/productos")
@limiter.limit("20/minute")
async def subir_productos(request: Request, barra_id: str, archivo: UploadFile = File(...),
                          current_user: User = Depends(require_permission("calendario.edit")), db: AsyncSession = Depends(get_db)):
    """Lee el Excel y deja sus productos como la lista de la acción. Si no se puede leer, no cambia nada."""
    await _accion(db, barra_id, current_user)
    datos = await archivo.read(reglas.MAX_BYTES + 1)
    try:
        productos, avisos = await asyncio.to_thread(reglas.leer_excel, datos)
    except reglas.ExcelInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    barra = await _accion(db, barra_id, current_user, bloquear=True)
    nombre = nombre_limpio(archivo.filename)
    habia = await db.scalar(select(CalendarioProductos.cantidad).where(CalendarioProductos.barra_id == barra_id))
    await db.execute(delete(CalendarioProductos).where(CalendarioProductos.barra_id == barra_id))
    db.add(CalendarioProductos(barra_id=barra_id, archivo=nombre, cantidad=len(productos), productos=productos,
                               subido_por_id=current_user.id))
    db.add(AuditLog(user_id=current_user.id, action="calendario.productos.subir", resource="calendario_barra", resource_id=barra_id,
                    ip_address=client_ip(request),
                    details={"accion": barra.nombre, "archivo": nombre, "productos": len(productos), "habia": habia}))
    await db.flush()
    lista = await _lista(db, barra_id)
    await db.commit()
    return {"lista": lista, "avisos": avisos}


@router.delete("/barras/{barra_id}/productos")
async def sacar_productos(request: Request, barra_id: str, current_user: User = Depends(require_permission("calendario.edit")),
                          db: AsyncSession = Depends(get_db)):
    barra = await _accion(db, barra_id, current_user, bloquear=True)
    habia = await db.scalar(select(CalendarioProductos.cantidad).where(CalendarioProductos.barra_id == barra_id))
    if habia is not None:
        await db.execute(delete(CalendarioProductos).where(CalendarioProductos.barra_id == barra_id))
        db.add(AuditLog(user_id=current_user.id, action="calendario.productos.sacar", resource="calendario_barra",
                        resource_id=barra_id, ip_address=client_ip(request),
                        details={"accion": barra.nombre, "productos": habia}))
        await db.commit()
    return {"lista": None}
