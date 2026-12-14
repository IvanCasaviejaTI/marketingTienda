"""
productos_ti.py — el catálogo de productos de Tienda Inglesa (precio y foto).

  POST /productos-ti/buscar      — de a 15: por nombre, por SKU o una lista de SKUs pegada
  POST /productos-ti/fotos       — ZIP con las fotos grandes de lo buscado (hasta 200)
  GET  /productos-ti/foto/{sku}  — la foto grande de un producto, para bajarla

Con el mismo permiso que Buscar precios (precios.search): es la misma gente,
la de pricing. Nada de esto toca la base: ver app/services/productos_ti.py.
"""

import asyncio
import logging
import os
import tempfile

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response
from starlette.background import BackgroundTask
from pydantic import BaseModel, Field

from app.core.deps import require_permission
from app.core.rate_limit import limiter
from app.models.user import User
from app.services import productos_ti as ti

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/productos-ti", tags=["productos-ti"])

_PERMISO = "precios.productos_ti"
_SIN_CATALOGO = ("No se pudo traer el catálogo de Tienda Inglesa (el link del e-commerce "
                 "no respondió). Probá de nuevo en unos minutos.")


class Busqueda(BaseModel):
    q: str = Field(..., min_length=1, max_length=20_000)
    pagina: int = Field(1, ge=1, le=10_000)


class BusquedaDeFotos(BaseModel):
    q: str = Field(..., min_length=1, max_length=20_000)


async def _catalogo() -> ti.Catalogo:
    try:
        return await ti.catalogo()
    except ti.ErrorDeCatalogo:
        raise HTTPException(status_code=503, detail=_SIN_CATALOGO)


@router.post("/buscar")
@limiter.limit("60/minute")
async def buscar(
    request: Request,
    cuerpo: Busqueda,
    current_user: User = Depends(require_permission(_PERMISO)),
):
    cat = await _catalogo()
    try:
        return ti.buscar(cat, cuerpo.q, cuerpo.pagina)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/fotos")
@limiter.limit("6/minute")
async def bajar_fotos(
    request: Request,
    cuerpo: BusquedaDeFotos,
    current_user: User = Depends(require_permission(_PERMISO)),
):
    cat = await _catalogo()
    try:
        hallados, _ = ti.resultados(cat, cuerpo.q)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not hallados:
        raise HTTPException(status_code=404, detail="La búsqueda no trajo productos.")
    # En un archivo temporal, foto por foto, y desde ahí al navegador: en la
    # memoria nunca están todas las fotos juntas. Se borra al terminar de mandarlo.
    fd, ruta = tempfile.mkstemp(prefix="fotos-ti-", suffix=".zip")
    os.close(fd)
    try:
        await asyncio.to_thread(ti.escribir_zip, hallados, ruta)
    except BaseException:
        os.unlink(ruta)
        raise
    return FileResponse(ruta, media_type="application/zip", filename="fotos-tienda-inglesa.zip",
                        background=BackgroundTask(os.unlink, ruta))


@router.get("/foto/{sku}")
@limiter.limit("60/minute")
async def bajar_foto(
    request: Request,
    sku: str,
    current_user: User = Depends(require_permission(_PERMISO)),
):
    cat = await _catalogo()
    p = cat.por_sku.get(ti.normalizar_sku(sku))
    url = ti.url_de_foto(p.foto, ti.FOTO_GRANDE) if p else None
    if not url:
        raise HTTPException(status_code=404, detail="Ese producto no tiene foto.")
    datos = await asyncio.to_thread(ti.bajar_foto, url)
    if not datos:
        raise HTTPException(status_code=502, detail="El servidor de fotos de Tienda Inglesa no la devolvió.")
    nombre = ti.nombre_de_archivo(p)
    tipo = "image/png" if nombre.endswith(".png") else "image/webp" if nombre.endswith(".webp") else "image/jpeg"
    return Response(content=datos, media_type=tipo,
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})
