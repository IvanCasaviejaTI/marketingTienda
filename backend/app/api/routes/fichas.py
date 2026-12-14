"""
fichas.py — la ficha: el número propio de cada cadena para cada SKU de Tienda
Inglesa (Ivan, 07/12/2026; ver app/services/fichas.py).

  GET  /fichas?skus=1,2       — la ficha de esos SKU (hasta 100)
  GET  /fichas/resumen        — cuántos SKU tienen ficha y cuántos por cadena
  GET  /fichas/excel          — la ficha entera en Excel, como la planilla de pricing
  POST /fichas/cargar         — el ficha.jsonl de la corrida masiva a la ficha, sin
                                crear listas (solo platform.admin)

Se ve desde Productos Tienda Inglesa y Listas de monitoreo (cualquiera de los dos permisos).
"""
import logging
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import client_ip as _client_ip, require_any_permission, require_permission
from app.core.rate_limit import limiter
from app.models.audit_log import AuditLog
from app.models.user import User
from app.services import fichas, productos_ti
from app.services import relacionados as rel_svc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/fichas", tags=["fichas"])

# La ven los de Productos Tienda Inglesa y los de Listas de monitoreo (Relacionadas).
PUEDE_VER = require_any_permission("precios.productos_ti", "precios.listas")
TOPE_SKUS = 100
TOPE_ARCHIVO_BYTES = 30 * 1024 * 1024   # el ficha.jsonl de la corrida entera pesa ~15 MB
_TIPO_EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("")
async def de_skus(
    skus: str = Query(min_length=1, max_length=4000),
    current_user: User = Depends(PUEDE_VER),
    db: AsyncSession = Depends(get_db),
):
    pedidos = [productos_ti.normalizar_sku(s) for s in skus.split(",") if s.strip()][:TOPE_SKUS]
    por_sku = await fichas.de_skus(db, pedidos)
    return {"fichas": {sku: [fichas.como_json(f) for f in filas] for sku, filas in por_sku.items()}}


@router.get("/resumen")
async def resumen(
    current_user: User = Depends(PUEDE_VER),
    db: AsyncSession = Depends(get_db),
):
    return await fichas.resumen(db)


@router.get("/excel")
@limiter.limit("6/minute")
async def excel(
    request: Request,
    # La ficha entera (cada producto de Tienda con sus pares): solo con el permiso de los
    # productos de Tienda, y queda anotado quién la bajó (Ivan, 14/12/2026: «secreto total»).
    current_user: User = Depends(require_permission("precios.productos_ti")),
    db: AsyncSession = Depends(get_db),
):
    db.add(AuditLog(user_id=current_user.id, action="fichas.excel", resource="ficha",
                    ip_address=_client_ip(request), user_agent=(request.headers.get("user-agent") or "")[:300]))
    cat = productos_ti.catalogo_si_esta()
    if cat is None:
        try:
            cat = await productos_ti.catalogo()
        except productos_ti.ErrorDeCatalogo:
            cat = None  # sin el nombre de Tienda, pero con los números
    nombres = {sku: (p.nombre, p.gtin) for sku, p in cat.por_sku.items()} if cat else {}
    datos = await fichas.excel(db, nombres)
    return Response(content=datos, media_type=_TIPO_EXCEL, headers={
        "Content-Disposition": f'attachment; filename="ficha-de-cadenas-{date.today().isoformat()}.xlsx"',
    })


@router.post("/cargar", status_code=201)
@limiter.limit("5/minute")
async def cargar(
    request: Request,
    archivo: UploadFile = File(...),
    current_user: User = Depends(require_permission("platform.admin")),
    db: AsyncSession = Depends(get_db),
):
    """Las relaciones que propuso la corrida masiva (scripts/relacionar_todo.py
    ficha, el ficha.jsonl; también sirve el propuestas.jsonl) van a la ficha,
    sin listas ni chequeo diario. Cargar dos veces el mismo archivo no duplica
    nada; lo que confirmó una persona no se pisa."""
    datos = await archivo.read(TOPE_ARCHIVO_BYTES + 1)
    if len(datos) > TOPE_ARCHIVO_BYTES:
        raise HTTPException(status_code=413, detail="El archivo es demasiado grande (máximo 30 MB).")
    try:
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="El archivo no es de texto (tiene que ser el ficha.jsonl).")
    por_sku, invalidas = rel_svc.propuestas_por_producto(texto)
    filas = fichas.filas_de_propuestas(por_sku)
    if not filas:
        raise HTTPException(status_code=400, detail="El archivo no trae relaciones que se puedan cargar.")
    cargadas = await fichas.anotar(db, filas)
    db.add(AuditLog(user_id=current_user.id, action="precios.fichas", ip_address=_client_ip(request),
                    details={"cargar": cargadas, "invalidas": invalidas}))
    await db.commit()
    return {"cargadas": cargadas, "invalidas": invalidas, **(await fichas.resumen(db))}
