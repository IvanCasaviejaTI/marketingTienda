"""
productos_ti.py — el catálogo de productos de Tienda Inglesa (precio y foto).

  POST /productos-ti/buscar      — de a 15: por nombre, por SKU o una lista de SKUs pegada
  POST /productos-ti/fotos       — ZIP con las fotos grandes de lo buscado (hasta 200)
  GET  /productos-ti/foto/{sku}  — la foto grande de un producto, para bajarla

Con el mismo permiso que Buscar precios (precios.search): es la misma gente,
la de pricing. Nada de esto toca la base: ver app/services/productos_ti.py.

Si no hay catálogo (ni el feed ni su copia en el Drive) y lo buscado son SKUs,
las tres contestan con la web de Tienda: nombre, link y foto, sin precio
(app/services/productos_ti_web.py). Por nombre, el 503 de siempre.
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
from app.services import productos_ti_web as web

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/productos-ti", tags=["productos-ti"])

_PERMISO = "precios.productos_ti"


class Busqueda(BaseModel):
    q: str = Field(..., min_length=1, max_length=20_000)
    pagina: int = Field(1, ge=1, le=10_000)


class BusquedaDeFotos(BaseModel):
    q: str = Field(..., min_length=1, max_length=20_000)


async def _catalogo_o_la_web(q: str) -> tuple[ti.Catalogo | None, web.Resultado | None]:
    """El catálogo (el feed o su copia) o, si no hay y lo buscado son SKUs, lo
    que dice de ellos la web de Tienda. Por nombre sin catálogo, el 503 de siempre."""
    try:
        return await ti.catalogo(), None
    except ti.ErrorDeCatalogo as exc:
        skus = ti.skus_de(q)
        if skus is None:
            raise HTTPException(status_code=503, detail=ti.aviso_sin_catalogo(exc))
        try:
            return None, await web.buscar_skus(skus)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except web.ErrorDeWeb as e:
            raise HTTPException(status_code=503, detail=web.aviso_sin_nada(exc, e))


@router.post("/buscar")
@limiter.limit("60/minute")
async def buscar(
    request: Request,
    cuerpo: Busqueda,
    current_user: User = Depends(require_permission(_PERMISO)),
):
    cat, de_la_web = await _catalogo_o_la_web(cuerpo.q)
    if cat is None:
        return web.como_busqueda(de_la_web, cuerpo.pagina)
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
    cat, de_la_web = await _catalogo_o_la_web(cuerpo.q)
    try:
        hallados = de_la_web.productos if cat is None else ti.resultados(cat, cuerpo.q)[0]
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
    sku = ti.normalizar_sku(sku)
    cat, de_la_web = await _catalogo_o_la_web(sku)
    p = cat.por_sku.get(sku) if cat is not None else next(iter(de_la_web.productos), None)
    url =ti.url_de_foto(p.foto, ti.FOTO_GRANDE) if p else None
    if not url:
        raise HTTPException(status_code=404, detail="Ese producto no tiene foto.")
    datos = await asyncio.to_thread(ti.bajar_foto, url)
    if not datos:
        raise HTTPException(status_code=502, detail="El servidor de fotos de Tienda Inglesa no la devolvió.")
    nombre = ti.nombre_de_archivo(p)
    tipo = "image/png" if nombre.endswith(".png") else "image/webp" if nombre.endswith(".webp") else "image/jpeg"
    return Response(content=datos, media_type=tipo,
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})
