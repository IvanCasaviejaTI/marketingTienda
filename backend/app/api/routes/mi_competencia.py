"""Mi competencia: la página de cada comercial (Ivan, 15/12/2026). Ver
app/services/mi_competencia.py.

  GET  /mi-competencia                     — lo suyo: su perfil y las campañas del día que le importan
                                             (?ejemplo=true: el comercial de ejemplo)
  GET  /mi-competencia/opciones            — las secciones y subsecciones de Tienda y las cadenas
  PUT  /mi-competencia/perfil              — quién es y qué sigue (secciones, cadenas, marcas)
  POST /mi-competencia/perfil/sugerir      — lo que contó, vuelto secciones, cadenas y marcas (no guarda)
  POST /mi-competencia/planificacion       — su planificación, vuelta focos (y se guarda)
  POST /mi-competencia/planificacion/archivo — el texto de un Excel, CSV o TXT con la planificación
  PUT  /mi-competencia/foco                — los focos, corregidos
  PUT  /mi-competencia/reaccion            — «más de esto» o «no me interesa» en una campaña
  GET  /mi-competencia/banner/{huella}     — el banner de una campaña del día
  GET  /mi-competencia/perfiles            — los perfiles de los comerciales, para el Escuadrón
  POST /mi-competencia/valentina/hablar    — Valentina contesta sobre las campañas que ve cada uno
  GET  /mi-competencia/precios             — los precios de una sección, por cadena, semana a semana
                                             (?seccion=…; sin ella, la primera suya; ?ejemplo=true)
  GET  /mi-competencia/precios/productos   — los productos de una sección en una cadena, con sus precios
  POST /mi-competencia/precios/al-dia      — poner al día una sección de una cadena (en segundo plano)
  GET  /mi-competencia/precios/al-dia      — cómo va la puesta al día
  (el catálogo de la competencia y los precios: app/services/catalogo_competencia.py)
"""
import csv
import io
import logging
import re
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_any_permission, require_permission
from app.core.rate_limit import limiter
from app.models.calendario import CalendarioBarra
from app.models.perfil_comercial import PerfilComercial
from app.models.user import User
from app.services import campanas_competencia as cc
from app.services import catalogo_competencia as cat
from app.services import mi_competencia as mc
from app.services import secciones_ti as st

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mi-competencia", tags=["mi-competencia"])

puede_entrar = require_permission(mc.PERMISO)
_HUELLA = re.compile(r"^[0-9a-f]{40}$")
_FECHA = r"^\d{4}-\d{2}-\d{2}$"
TOPE_ARCHIVO = 2 * 1024 * 1024


class Perfil(BaseModel):
    quien_soy: str = Field("", max_length=mc.MAX_QUIEN_SOY)
    secciones: list[str] = Field(default_factory=list, max_length=60)
    cadenas: list[str] = Field(default_factory=list, max_length=60)
    marcas: list[str] = Field(default_factory=list, max_length=60)


class QuienSoy(BaseModel):
    quien_soy: str = Field(..., min_length=3, max_length=mc.MAX_QUIEN_SOY)


class Planificacion(BaseModel):
    texto: str = Field(..., min_length=3, max_length=mc.MAX_PLANIFICACION)


class Foco(BaseModel):
    foco: list[dict] = Field(default_factory=list, max_length=20)


class Reaccion(BaseModel):
    clave: str = Field(..., pattern=r"^[0-9A-Za-z_-]{1,64}$")
    reaccion: Literal["mas", "no"] | None = None


def _hoy() -> date:
    return date.fromisoformat(cc.hoy_uy())


async def _subsecciones() -> list[str]:
    from app.services import productos_ti  # noqa: PLC0415

    catalogo = productos_ti.catalogo_si_esta()
    if catalogo is None:
        try:
            catalogo = await productos_ti.catalogo()
        except Exception:  # noqa: BLE001
            return []
    return st.subsecciones_del_catalogo(catalogo)


async def _fila(db: AsyncSession, user_id: int) -> PerfilComercial | None:
    return await db.get(PerfilComercial, user_id)


def _mundos(usuario: User) -> list[str]:
    return list(getattr(usuario, "mundos", None) or []) or ["tienda_inglesa"]


async def _con_el_calendario(db: AsyncSession, perfil: dict) -> dict:
    """Los focos que van con una acción del calendario, con las fechas de hoy de esa acción."""
    ids = [f["accion_id"] for f in perfil.get("foco") or [] if f.get("accion_id")]
    if not ids:
        return perfil
    filas = (await db.execute(
        select(CalendarioBarra.id, CalendarioBarra.desde, CalendarioBarra.hasta, CalendarioBarra.nombre)
        .where(CalendarioBarra.id.in_(ids))
    )).all()
    acciones = {i: {"desde": d.isoformat(), "hasta": h.isoformat(), "nombre": n} for i, d, h, n in filas}
    return {**perfil, "foco": mc.alinear_con_calendario(perfil["foco"], acciones)}


async def _fila_o_nueva(db: AsyncSession, user_id: int) -> PerfilComercial:
    fila = await _fila(db, user_id)
    if fila is None:
        fila = PerfilComercial(user_id=user_id, quien_soy="", secciones=[], cadenas=[], marcas=[], planificacion="",
                               foco=[], reacciones={})
        db.add(fila)
    return fila


@router.get("")
async def ver(
    ejemplo: bool = False,
    fecha: str | None = Query(None, pattern=_FECHA),
    current_user: User = Depends(puede_entrar),
    db: AsyncSession = Depends(get_db),
) -> dict:
    hoy = _hoy()
    if ejemplo:
        perfil = mc.ejemplo(hoy)
        nombre = perfil.pop("nombre")
    else:
        perfil = await _con_el_calendario(db, mc.perfil_de(await _fila(db, current_user.id)))
        nombre = current_user.full_name
    # Se suelta la conexión mientras se lee el Storage.
    await db.commit()
    vista = await mc.ver(perfil, fecha, hoy)
    return {"nombre": nombre, "es_ejemplo": ejemplo, "es_comercial": bool(getattr(current_user, "es_comercial", False)),
            "perfil": perfil, **vista}


@router.get("/opciones")
async def opciones(_: User = Depends(puede_entrar)) -> dict:
    return {"secciones": list(st.SECCIONES), "subsecciones": await _subsecciones(), "cadenas": list(mc.CADENAS)}


@router.get("/acciones-del-calendario")
async def acciones_del_calendario(
    current_user: User = Depends(puede_entrar),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Las acciones del calendario comercial de ahora y de los próximos 120 días (de los mundos de
    quien mira), para sumarlas como suyas (Ivan, 15/12/2026: «las acciones de los comerciales se
    deberían de poder relacionar directamente con las acciones de los calendarios»)."""
    from datetime import timedelta  # noqa: PLC0415

    hoy = _hoy()
    b = CalendarioBarra
    filas = (await db.execute(
        select(b.id, b.nombre, b.banda, b.desde, b.hasta)
        .where(b.seccion == "comercial", b.mundo.in_(_mundos(current_user)), b.hasta >= hoy,
               b.desde <= hoy + timedelta(days=120))
        .order_by(b.desde, b.nombre).limit(80)
    )).all()
    return [{"id": i, "nombre": " ".join((n or "").split())[:160], "tipo": t, "desde": d.isoformat(), "hasta": h.isoformat()}
            for i, n, t, d, h in filas]


@router.put("/perfil")
@limiter.limit("30/minute")
async def guardar_perfil(
    request: Request,
    body: Perfil,
    current_user: User = Depends(puede_entrar),
    db: AsyncSession = Depends(get_db),
) -> dict:
    validas = set(await _subsecciones())
    fila = await _fila_o_nueva(db, current_user.id)
    fila.quien_soy = body.quien_soy.strip()
    fila.secciones = mc.limpiar_lista(body.secciones, lambda s: mc.es_seccion(s, validas))
    fila.cadenas = mc.limpiar_lista(body.cadenas, lambda c: c in mc.CADENAS)
    fila.marcas = mc.limpiar_lista(body.marcas)
    await db.commit()
    return mc.perfil_de(fila)


@router.post("/perfil/sugerir")
@limiter.limit("10/minute")
async def sugerir(
    request: Request,
    body: QuienSoy,
    current_user: User = Depends(puede_entrar),
    db: AsyncSession = Depends(get_db),
) -> dict:
    sugerido = await mc.sugerir(body.quien_soy, await _subsecciones(), db, current_user.id)
    await db.commit()
    return sugerido


@router.post("/planificacion")
@limiter.limit("10/minute")
async def planificacion(
    request: Request,
    body: Planificacion,
    current_user: User = Depends(puede_entrar),
    db: AsyncSession = Depends(get_db),
) -> dict:
    leida = await mc.leer_planificacion(body.texto, await _subsecciones(), _hoy(), db, current_user.id)
    fila = await _fila_o_nueva(db, current_user.id)
    fila.planificacion = body.texto.strip()
    fila.foco = leida["foco"]
    await db.commit()
    return {**mc.perfil_de(fila), "con_ia": leida["con_ia"]}


def _texto_del_archivo(nombre: str, datos: bytes) -> str:
    """El texto de una planificación en Excel, CSV o TXT (las primeras 200 filas)."""
    nombre = (nombre or "").lower()
    if nombre.endswith(".xlsx"):
        from openpyxl import load_workbook  # noqa: PLC0415

        libro = load_workbook(io.BytesIO(datos), read_only=True, data_only=True)
        lineas = []
        for hoja in libro.worksheets:
            for fila in hoja.iter_rows(max_row=200, values_only=True):
                celdas = [str(c).strip() for c in fila if c not in (None, "")]
                if celdas:
                    lineas.append(" · ".join(celdas))
        return "\n".join(lineas)
    texto = datos.decode("utf-8", errors="replace")
    if nombre.endswith(".csv"):
        filas = list(csv.reader(io.StringIO(texto), delimiter=";" if texto.count(";") > texto.count(",") else ","))
        return "\n".join(" · ".join(c.strip() for c in f if c.strip()) for f in filas[:200])
    return texto


@router.post("/planificacion/archivo")
@limiter.limit("10/minute")
async def planificacion_archivo(
    request: Request,
    archivo: UploadFile = File(...),
    _: User = Depends(puede_entrar),
) -> dict:
    nombre = archivo.filename or ""
    if not nombre.lower().endswith((".xlsx", ".csv", ".txt")):
        raise HTTPException(status_code=415, detail="La planificación va en Excel (.xlsx), CSV o texto (.txt)")
    datos = await archivo.read(TOPE_ARCHIVO + 1)
    if len(datos) > TOPE_ARCHIVO:
        raise HTTPException(status_code=413, detail="El archivo es demasiado grande (más de 2 MB)")
    try:
        texto = _texto_del_archivo(nombre, datos)
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=422, detail="No se pudo leer el archivo") from None
    return {"texto": texto.strip()[:mc.MAX_PLANIFICACION]}


@router.put("/foco")
@limiter.limit("30/minute")
async def guardar_foco(
    request: Request,
    body: Foco,
    current_user: User = Depends(puede_entrar),
    db: AsyncSession = Depends(get_db),
) -> dict:
    fila = await _fila_o_nueva(db, current_user.id)
    perfil = await _con_el_calendario(db, {"foco": mc.limpiar_foco(body.foco, set(await _subsecciones()))})
    fila.foco = perfil["foco"]
    await db.commit()
    return mc.perfil_de(fila)


@router.put("/reaccion")
@limiter.limit("60/minute")
async def reaccion(
    request: Request,
    body: Reaccion,
    current_user: User = Depends(puede_entrar),
    db: AsyncSession = Depends(get_db),
) -> dict:
    fila = await _fila_o_nueva(db, current_user.id)
    reacciones = {k: v for k, v in dict(fila.reacciones or {}).items() if k != body.clave}
    if body.reaccion:
        reacciones[body.clave] = body.reaccion
    # Las más viejas se van (las claves de campañas que ya no están).
    fila.reacciones = dict(list(reacciones.items())[-mc.MAX_REACCIONES:])
    await db.commit()
    return {"clave": body.clave, "reaccion": body.reaccion}


@router.get("/banner/{huella}")
async def banner(huella: str, _: User = Depends(puede_entrar)) -> Response:
    if not _HUELLA.match(huella):
        raise HTTPException(status_code=404, detail="No hay ese banner")
    datos = await mc.banner_del_dia(huella)
    if datos is None:
        raise HTTPException(status_code=404, detail="No hay ese banner")
    return Response(datos, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/perfiles")
async def perfiles(
    _: User = Depends(require_any_permission("escuadron.contar", "platform.admin")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Lo que cada comercial le contó al Escuadrón y lo que sigue, para que los
    agentes trabajen con eso."""
    filas = (await db.execute(
        select(User, PerfilComercial).join(PerfilComercial, PerfilComercial.user_id == User.id)
        .where(User.is_active.is_(True)).order_by(User.full_name)
    )).all()
    return [{"user_id": u.id, "nombre": u.full_name, "es_comercial": bool(u.es_comercial),
             **{k: v for k, v in mc.perfil_de(p).items() if k != "reacciones"},
             "actualizado": p.actualizado_at.isoformat() if p.actualizado_at else None}
            for u, p in filas]


# ---------------------------------------------------------------------------
# Valentina en la página (Ivan, 15/12/2026: «el asistente de cada uno debe ser el que tiene la tarea»): las
# campañas de la competencia las sigue ella. Ver app/services/valentina_competencia.py.
# ---------------------------------------------------------------------------

# El permiso es el de la página y no uno de IA: los comerciales entran con una cuenta que trae solo
# mi_competencia.view (routes/admin.PERMISOS_DE_COMERCIAL) y Valentina es la que les cuenta las campañas (como
# Ramiro en RRSS con rrss.view y Valentina en Clientes VIP con clientes_vip.view, que tampoco piden uno de IA).
# Como la página la abren todos los comerciales, el tope por persona y por día es más bajo que el de los otros
# ayudantes: 30 pedidos a la IA (una pregunta usa de 1 a vc.MAX_VUELTAS, 4), contra 80 en los demás ayudantes que tienen tope.
VALENTINA_POR_DIA = 30


class TurnoConValentina(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=4000)


class LoQueVe(BaseModel):
    """Lo que tiene a la vista (lo manda la página con cada pregunta)."""
    cadena: str | None = Field(None, max_length=60)
    filtro: Literal["todas", "nuevas", "fuertes", "pronto"] = "todas"
    orden: Literal["importancia", "fuerza", "vencen"] = "importancia"


class PedidoAValentina(BaseModel):
    mensaje: str = Field(..., min_length=2, max_length=2000)
    historial: list[TurnoConValentina] = Field(default_factory=list, max_length=20)
    # Mirando «El ejemplo»: contesta sobre el comercial de ejemplo, como lo ve la página.
    ejemplo: bool = False
    pantalla: LoQueVe = Field(default_factory=LoQueVe)


@router.post("/valentina/hablar")
@limiter.limit("10/minute")
async def hablar_con_valentina(
    request: Request,
    body: PedidoAValentina,
    current_user: User = Depends(puede_entrar),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Valentina contesta sobre las campañas que ve quien escribe: por qué le aparece una, qué hace una cadena."""
    from datetime import datetime, time as hora  # noqa: PLC0415

    from app.core.alcance import URUGUAY, hoy_en_uruguay  # noqa: PLC0415
    from app.core.config import settings  # noqa: PLC0415
    from app.services import valentina_competencia as vc  # noqa: PLC0415
    from app.services.ai_usage_service import resumir_usage, usos_de_hoy  # noqa: PLC0415

    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=503, detail="Valentina no está disponible ahora (falta la configuración de la IA).")
    desde = datetime.combine(hoy_en_uruguay(), hora.min, tzinfo=URUGUAY)
    if await usos_de_hoy(db, current_user.id, vc.FEATURE, desde) >= VALENTINA_POR_DIA:
        raise HTTPException(status_code=429, detail="Por hoy ya hablamos un montón. Mañana seguimos.")
    hoy = _hoy()
    if body.ejemplo:
        perfil = mc.ejemplo(hoy)
        nombre = perfil.pop("nombre")
    else:
        # El mismo perfil que arma la página (GET /mi-competencia), con las fechas del calendario.
        perfil = await _con_el_calendario(db, mc.perfil_de(await _fila(db, current_user.id)))
        nombre = current_user.full_name
    # Como en GET /mi-competencia: se suelta la conexión mientras se lee el Storage y contesta la IA (lo que
    # gasta se anota en la sesión y se guarda al final).
    await db.commit()
    try:
        r = await vc.hablar(body.mensaje.strip(), [t.model_dump() for t in body.historial], db, current_user.id,
                            usuario=current_user, perfil=perfil, nombre=nombre or "", ejemplo=body.ejemplo,
                            pantalla=body.pantalla.model_dump(), hoy=hoy)
    except Exception as exc:  # noqa: BLE001
        logger.warning("mi_competencia: Valentina no pudo contestar (%s)", type(exc).__name__)
        await db.rollback()
        raise HTTPException(status_code=502, detail="Valentina no pudo contestar ahora. Probá de nuevo en un rato.") from exc
    await db.commit()
    return {"respuesta": r["respuesta"], "usage": resumir_usage(r["usage_items"])}


# ---------------------------------------------------------------------------
# Los precios de tu sección, por cadena, cada semana (pizarra del Escuadrón, tarjetas 3 y 4): del catálogo
# de la competencia que arma la corrida de los lunes. Ver app/services/catalogo_competencia.py.
# ---------------------------------------------------------------------------

class PedidoAlDia(BaseModel):
    seccion: str = Field(..., min_length=2, max_length=120)
    cadena: str = Field(..., min_length=2, max_length=60)


def _seccion_por_defecto(perfil: dict) -> str:
    """La primera sección (o subsección) que sigue la persona; si no sigue ninguna, Almacén."""
    return next((s for s in perfil.get("secciones") or [] if cat.es_seccion(s)), st.SECCIONES[0])


def _seccion_valida(seccion: str) -> str:
    seccion = " ".join((seccion or "").split())
    if not cat.es_seccion(seccion):
        raise HTTPException(status_code=422, detail="No conozco esa sección.")
    return seccion


@router.get("/precios")
async def precios_de_tu_seccion(
    seccion: str | None = Query(None, max_length=120),
    ejemplo: bool = False,
    current_user: User = Depends(puede_entrar),
    db: AsyncSession = Depends(get_db),
) -> dict:
    perfil = mc.ejemplo(_hoy()) if ejemplo else mc.perfil_de(await _fila(db, current_user.id))
    # Se suelta la conexión mientras se lee el Storage.
    await db.commit()
    elegida = _seccion_valida(seccion or _seccion_por_defecto(perfil))
    vista = await cat.vista(elegida, perfil.get("cadenas") or [])
    return {**vista, "tuyas": [s for s in perfil.get("secciones") or [] if cat.es_seccion(s)],
            "puede_poner_al_dia": not ejemplo}


@router.get("/precios/productos")
async def productos_de_tu_seccion(
    seccion: str = Query(..., max_length=120),
    cadena: str = Query(..., min_length=2, max_length=60),
    q: str = Query("", max_length=cat.MAX_BUSQUEDA),
    orden: Literal["cambio", "nombre", "precio"] = "cambio",
    pagina: int = Query(1, ge=1, le=10_000),
    _: User = Depends(puede_entrar),
) -> dict:
    r = await cat.productos(_seccion_valida(seccion), cadena, q, orden, pagina)
    if r is None:
        raise HTTPException(status_code=404, detail=f"{cadena} no tiene productos de esa sección esta semana.")
    return r


@router.post("/precios/al-dia", status_code=202)
@limiter.limit("10/hour")
async def poner_al_dia(
    request: Request,
    body: PedidoAlDia,
    current_user: User = Depends(puede_entrar),
) -> dict:
    """Pone al día una sección de una cadena con lo que guardó el lunes (en segundo plano, liviano)."""
    try:
        en_curso = await cat.pedir_al_dia(_seccion_valida(body.seccion), body.cadena.strip(),
                                          f"a pedido de la cuenta {current_user.id}")
    except cat.NoSePuede as e:
        raise HTTPException(status_code=e.codigo, detail=e.motivo) from None
    return {"en_curso": en_curso}


@router.get("/precios/al-dia")
async def como_va_la_puesta_al_dia(_: User = Depends(puede_entrar)) -> dict:
    return {"en_curso": cat.corriendo(), "ultimo": cat.ultimo()}
