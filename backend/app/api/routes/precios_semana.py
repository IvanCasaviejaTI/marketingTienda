"""
precios_semana.py — los precios de la competencia de la semana que corre el servidor
(app/services/precios_semana.py), para el mail de los lunes a pricing.

  GET  /precios-semana/estado?fecha=     — cómo está la corrida (Valentina o un admin)
  POST /precios-semana/correr            — correrla ya (admin)
  GET  /precios-semana/resumen?fecha=    — resumen_semana.json: productos y alcance por cadena
  GET  /precios-semana/veredicto?fecha=  — el veredicto por cadena (veredicto_scrapeo.py --json)
  GET  /precios-semana/links?fecha=      — los links de los Excel por cadena (excel/links.json)
  GET  /precios-semana/archivos?fecha=   — el bloque «📥 Los archivos» del mail, tal cual
  GET  /precios-semana/liviano?fecha=    — el Excel liviano, el adjunto del mail

Solo lectura, con `precios_semana.leer` (la cuenta de Valentina; ningún rol lo trae), salvo correr
(platform.admin) y el estado (cualquiera de los dos). Ninguna ruta recibe direcciones ni rutas de
archivo: solo una fecha AAAA-MM-DD (por defecto, hoy en Montevideo). Todo sale del Storage, no de
la base.
"""
import asyncio
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response

from app.core.deps import require_any_permission, require_permission
from app.models.user import User
from app.services import precios_semana as ps

router = APIRouter(prefix="/precios-semana", tags=["precios-semana"])

_FECHA = r"^\d{4}-\d{2}-\d{2}$"
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

puede_leer = require_permission(ps.PERMISO)


def _fecha(fecha: str | None) -> str:
    fecha = fecha or ps.hoy_uy()
    try:
        date.fromisoformat(fecha)
    except ValueError:
        raise HTTPException(status_code=400, detail="La fecha va como AAAA-MM-DD")
    return fecha


async def _leer(fecha: str | None, que: str, falta: str) -> tuple[str, bytes]:
    fecha = _fecha(fecha)
    clave = ps.almacen_modulo().clave(fecha, que)
    datos = await asyncio.to_thread(lambda: ps.almacen().leer(clave))
    if datos is None:
        raise HTTPException(status_code=404, detail=falta)
    return fecha, datos


# --------------------------------------------------------------------------- la corrida

@router.get("/estado")
async def estado(fecha: str | None = Query(None, pattern=_FECHA),
                 _: User = Depends(require_any_permission(ps.PERMISO, "platform.admin"))):
    return await asyncio.to_thread(ps.estado, _fecha(fecha))


@router.post("/correr", status_code=202)
async def correr(usuario: User = Depends(require_permission("platform.admin"))):
    fecha = ps.hoy_uy()
    try:
        ps.iniciar(fecha, f"a pedido de {usuario.email}")
    except ps.YaHayUnaCorrida as e:
        raise HTTPException(status_code=409, detail=f"Ya hay una corrida en curso ({e}): esperá a que termine")
    return {"fecha": fecha, "estado": "corriendo"}


# --------------------------------------------------------------------------- lo que deja

@router.get("/resumen")
async def resumen(fecha: str | None = Query(None, pattern=_FECHA), _: User = Depends(puede_leer)):
    _, datos = await _leer(fecha, "resumen", "No hay resumen de esa fecha")
    return Response(content=datos, media_type="application/json")


@router.get("/veredicto")
async def veredicto(fecha: str | None = Query(None, pattern=_FECHA), _: User = Depends(puede_leer)):
    _, datos = await _leer(fecha, "veredicto", "No hay veredicto de esa fecha")
    return Response(content=datos, media_type="application/json")


@router.get("/links")
async def links(fecha: str | None = Query(None, pattern=_FECHA), _: User = Depends(puede_leer)):
    _, datos = await _leer(fecha, "links", "No hay links de esa fecha (la subida no se hizo o falló)")
    return Response(content=datos, media_type="application/json")


@router.get("/archivos")
async def archivos(fecha: str | None = Query(None, pattern=_FECHA), _: User = Depends(puede_leer)):
    _, datos = await _leer(fecha, "archivos", "No hay bloque de archivos de esa fecha (la subida no se hizo o falló)")
    return PlainTextResponse(datos.decode("utf-8", "replace"), media_type="text/markdown; charset=utf-8")


@router.get("/liviano")
async def liviano(fecha: str | None = Query(None, pattern=_FECHA), _: User = Depends(puede_leer)):
    fecha, datos = await _leer(fecha, "liviano", "No hay Excel liviano de esa fecha")
    nombre = f"Precios competencia {fecha} (resumen).xlsx"
    return Response(content=datos, media_type=_XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})
