"""
campanas.py — las campañas de la competencia que corre el servidor (app/services/campanas_competencia.py).

  GET  /campanas/estado?fecha=           — cómo está la corrida del día (Valentina o un admin)
  POST /campanas/correr                  — correr la de hoy ya (admin)
  GET  /campanas/dias                    — los días guardados
  GET  /campanas/dia?fecha=              — el día en JSON (filas, cadenas, «Nuevas hoy»)
  PUT  /campanas/dia?fecha=              — el día enriquecido por Valentina (y su resumen); el Excel se rehace acá
  GET  /campanas/resumen?fecha=          — lo que usa para el mail
  GET  /campanas/excel?fecha=            — el Excel del día
  GET  /campanas/secciones?fecha=        — la sección de Tienda de cada campaña (la de Mi competencia), por clave:
                                           la usa la presentación de GDU de los lunes
  GET  /campanas/banners?fecha=          — los banners del día, con sus filas y si ya los leyó
  GET  /campanas/banners/{huella}        — la imagen de un banner (achicada; 7 días, o mientras siga en la portada)
  GET  /campanas/lecturas                — lo que leyó en cada banner, por huella
  PUT  /campanas/lecturas                — sumar lecturas nuevas
  GET  /campanas/archivos/{nombre}       — aprendizajes.md o procesados.txt
  PUT  /campanas/archivos/{nombre}       — guardarlos

Todo con `campanas_competencia.leer` (la cuenta de Valentina; ningún rol lo trae), salvo correr
(platform.admin) y el estado (cualquiera de los dos). Nada de direcciones de afuera: solo fechas,
huellas de 40 caracteres y los dos nombres de archivo de la lista. Los archivos van al Storage, no
a la base.
"""
import asyncio
import json
import re
import tempfile
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, Response

from app.core.deps import require_any_permission, require_permission
from app.models.user import User
from app.services import campanas_competencia as cc

router = APIRouter(prefix="/campanas", tags=["campanas"])

_FECHA = r"^\d{4}-\d{2}-\d{2}$"
_HUELLA = re.compile(r"^[0-9a-f]{40}$")
TOPE_DIA = 10 * 1024 * 1024
TOPE_LECTURAS = 2 * 1024 * 1024
TOPE_ARCHIVO = 2 * 1024 * 1024
MAX_LECTURAS_POR_VEZ = 500
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

puede_leer = require_permission(cc.PERMISO)


def _fecha(fecha: str | None) -> str:
    fecha = fecha or cc.hoy_uy()
    try:
        date.fromisoformat(fecha)
    except ValueError:
        raise HTTPException(status_code=400, detail="La fecha va como AAAA-MM-DD")
    return fecha


async def _leer(clave: str) -> bytes | None:
    return await asyncio.to_thread(lambda: cc.almacen().leer(clave))


async def _guardar(clave: str, datos: bytes) -> None:
    await asyncio.to_thread(lambda: cc.almacen().guardar(clave, datos))


async def _cuerpo(request: Request, tope: int) -> bytes:
    datos = await request.body()
    if len(datos) > tope:
        raise HTTPException(status_code=413, detail=f"Es demasiado grande (más de {tope // (1024 * 1024)} MB)")
    return datos


def _json(datos: bytes):
    try:
        return json.loads(datos.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="No es un JSON válido")


# --------------------------------------------------------------------------- la corrida

@router.get("/estado")
async def estado(fecha: str | None = Query(None, pattern=_FECHA),
                 _: User = Depends(require_any_permission(cc.PERMISO, "platform.admin"))):
    return await asyncio.to_thread(cc.estado, _fecha(fecha))


@router.post("/correr", status_code=202)
async def correr(usuario: User = Depends(require_permission("platform.admin"))):
    fecha = cc.hoy_uy()
    try:
        cc.iniciar(fecha, f"a pedido de {usuario.email}")
    except cc.YaHayUnaCorrida:
        raise HTTPException(status_code=409, detail="Ya hay una corrida en curso: esperá a que termine")
    return {"fecha": fecha, "estado": "corriendo"}


# --------------------------------------------------------------------------- el día

@router.get("/dias")
async def dias(_: User = Depends(puede_leer)):
    alm, _, _ = cc.modulos()
    return await asyncio.to_thread(lambda: alm.dias_guardados(cc.almacen()))


@router.get("/dia")
async def dia(fecha: str | None = Query(None, pattern=_FECHA), _: User = Depends(puede_leer)):
    alm, _, _ = cc.modulos()
    datos = await _leer(alm.clave_dia(_fecha(fecha)))
    if datos is None:
        raise HTTPException(status_code=404, detail="No hay corrida guardada de ese día")
    return Response(content=datos, media_type="application/json")


def _validar_dia(cuerpo, fecha: str) -> tuple[dict, dict | None]:
    if not isinstance(cuerpo, dict) or not isinstance(cuerpo.get("dia"), dict):
        raise HTTPException(status_code=400, detail="Va {\"dia\": {...}, \"resumen\": {...}}")
    datos, resumen = cuerpo["dia"], cuerpo.get("resumen")
    if datos.get("fecha") != fecha:
        raise HTTPException(status_code=400, detail="La fecha del día no es la de la dirección")
    promos = datos.get("promos")
    if not isinstance(promos, list) or not all(isinstance(f, dict) and f.get("cadena") and f.get("clave") for f in promos):
        raise HTTPException(status_code=400, detail="Cada fila necesita su cadena y su clave")
    if not isinstance(datos.get("cadenas"), dict):
        raise HTTPException(status_code=400, detail="Falta el estado de cada cadena")
    if resumen is not None and not isinstance(resumen, dict):
        raise HTTPException(status_code=400, detail="El resumen va como objeto")
    return datos, resumen


def _excel(datos: dict) -> bytes:
    _, cd, _ = cc.modulos()
    with tempfile.TemporaryDirectory(prefix="campanas-excel-") as tmp:
        ruta = Path(tmp) / "dia.xlsx"
        cd.excel_desde_datos(datos, ruta)
        return ruta.read_bytes()


@router.put("/dia")
async def guardar_dia(request: Request, fecha: str = Query(..., pattern=_FECHA), _: User = Depends(puede_leer)):
    fecha = _fecha(fecha)
    datos, resumen = _validar_dia(_json(await _cuerpo(request, TOPE_DIA)), fecha)
    alm, _, _ = cc.modulos()
    excel = await asyncio.to_thread(_excel, datos)
    await _guardar(alm.clave_dia(fecha), json.dumps(datos, ensure_ascii=False, indent=1).encode("utf-8"))
    await _guardar(alm.clave_dia(fecha, "excel"), excel)
    if resumen is not None:
        await _guardar(alm.clave_dia(fecha, "resumen"), json.dumps(resumen, ensure_ascii=False, indent=1).encode("utf-8"))
    return {"fecha": fecha, "filas": len(datos["promos"]), "resumen": resumen is not None}


@router.get("/resumen")
async def resumen(fecha: str | None = Query(None, pattern=_FECHA), _: User = Depends(puede_leer)):
    alm, _, _ = cc.modulos()
    datos = await _leer(alm.clave_dia(_fecha(fecha), "resumen"))
    if datos is None:
        raise HTTPException(status_code=404, detail="No hay resumen de ese día")
    return Response(content=datos, media_type="application/json")


@router.get("/excel")
async def excel(fecha: str | None = Query(None, pattern=_FECHA), _: User = Depends(puede_leer)):
    alm, _, _ = cc.modulos()
    fecha = _fecha(fecha)
    datos = await _leer(alm.clave_dia(fecha, "excel"))
    if datos is None:
        raise HTTPException(status_code=404, detail="No hay Excel de ese día")
    return Response(content=datos, media_type=_XLSX,
                    headers={"Content-Disposition": f'attachment; filename="campanas_{fecha}.xlsx"'})


@router.get("/secciones")
async def secciones(fecha: str | None = Query(None, pattern=_FECHA), _: User = Depends(puede_leer)):
    """Las secciones de las campañas del día, como las guardó Mi competencia después de la corrida (con el
    catálogo de Tienda): {clave: {secciones, subsecciones, fuente}}. Valentina las usa en la presentación
    de GDU de los lunes, para que cada lámina diga la misma sección que la plataforma."""
    alm, _, _ = cc.modulos()
    datos = await _leer(alm.clave_dia(_fecha(fecha), "secciones"))
    if datos is None:
        raise HTTPException(status_code=404, detail="Todavía no hay secciones de ese día")
    return Response(content=datos, media_type="application/json")


# --------------------------------------------------------------------------- banners y lecturas

def _banners_del_dia(fecha: str) -> list[dict] | None:
    alm, _, _ = cc.modulos()
    a = cc.almacen()
    datos = a.leer_json(alm.clave_dia(fecha))
    if datos is None:
        return None
    lecturas = a.leer_json(alm.LECTURAS, {}) or {}
    guardados = {k for k, _ in a.listar(alm.PREFIJO + "banners/")}
    por_huella: dict[str, dict] = {}
    for f in datos.get("promos") or []:
        h = f.get("imagen_hash") or ""
        if not _HUELLA.match(h):
            continue
        x = por_huella.setdefault(h, {"huella": h, "cadena": f.get("cadena"), "posicion": f.get("posicion") or "",
                                      "orden": f.get("orden", 999), "filas": [], "promo": f.get("promo") or "",
                                      "leida": h in lecturas, "guardada": alm.clave_banner(h) in guardados})
        x["filas"].append(f.get("clave"))
        x["orden"] = min(x["orden"], f.get("orden", 999))
    return sorted(por_huella.values(), key=lambda x: (x["orden"], x["cadena"] or ""))


@router.get("/banners")
async def banners(fecha: str | None = Query(None, pattern=_FECHA), _: User = Depends(puede_leer)):
    lista = await asyncio.to_thread(_banners_del_dia, _fecha(fecha))
    if lista is None:
        raise HTTPException(status_code=404, detail="No hay corrida guardada de ese día")
    return lista


@router.get("/banners/{huella}")
async def banner(huella: str, _: User = Depends(puede_leer)):
    if not _HUELLA.match(huella):
        raise HTTPException(status_code=400, detail="La huella son 40 letras y números en minúscula")
    alm, _, _ = cc.modulos()
    datos = await _leer(alm.clave_banner(huella))
    if datos is None:
        raise HTTPException(status_code=404, detail="Ese banner no está guardado (se guardan 7 días)")
    return Response(content=datos, media_type="image/jpeg")


@router.get("/lecturas")
async def lecturas(_: User = Depends(puede_leer)):
    alm, _, _ = cc.modulos()
    return await asyncio.to_thread(lambda: cc.almacen().leer_json(alm.LECTURAS, {}) or {})


def _sumar_lecturas(nuevas: dict) -> int:
    alm, _, lv = cc.modulos()
    a = cc.almacen()
    cache = a.leer_json(alm.LECTURAS, {}) or {}
    a.guardar_json(alm.LECTURAS, lv.sumar(cache, nuevas, cc.hoy_uy()))
    return len(nuevas)


@router.put("/lecturas")
async def guardar_lecturas(request: Request, _: User = Depends(puede_leer)):
    _, _, lv = cc.modulos()
    cuerpo = _json(await _cuerpo(request, TOPE_LECTURAS))
    if isinstance(cuerpo, dict) and len(cuerpo) > MAX_LECTURAS_POR_VEZ:
        raise HTTPException(status_code=400, detail=f"Hasta {MAX_LECTURAS_POR_VEZ} lecturas por vez")
    try:
        nuevas = lv.validar(cuerpo)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:500])
    return {"guardadas": await asyncio.to_thread(_sumar_lecturas, nuevas)}


# --------------------------------------------------------------------------- aprendizajes y procesados

def _clave_archivo(nombre: str) -> str:
    alm, _, _ = cc.modulos()
    try:
        return alm.clave_suelto(nombre)
    except ValueError:
        raise HTTPException(status_code=404, detail="Solo aprendizajes.md y procesados.txt")


@router.get("/archivos/{nombre}")
async def archivo(nombre: str, _: User = Depends(puede_leer)):
    datos = await _leer(_clave_archivo(nombre))
    if datos is None:
        raise HTTPException(status_code=404, detail=f"Todavía no hay {nombre}")
    return PlainTextResponse(datos.decode("utf-8", "replace"))


@router.put("/archivos/{nombre}")
async def guardar_archivo(nombre: str, request: Request, _: User = Depends(puede_leer)):
    clave = _clave_archivo(nombre)
    datos = await _cuerpo(request, TOPE_ARCHIVO)
    try:
        datos.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="Va como texto (UTF-8)")
    await _guardar(clave, datos)
    return {"guardado": nombre, "bytes": len(datos)}
