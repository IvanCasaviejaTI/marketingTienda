"""
watchlist.py — listas de monitoreo de precios + notificaciones.

  GET    /watchlist                        — listas propias + compartidas conmigo, con sus items
  GET    /watchlist?livianas=true           — las mismas, sin sus items: lo que pide cada encabezado
  POST   /watchlist                         — crear lista
  GET    /watchlist/buscar?q=               — en qué listas relacionadas está lo buscado (sin bajarlas)
  GET    /watchlist/cambios?desde=          — cuántos productos de cada lista cambiaron desde ese día
  GET    /watchlist/seguidos                — lo que compara la estrellita de Buscar precios
  GET    /watchlist/{id}                    — detalle con sus items (dueño o colaborador), hasta TOPE_LISTA_ENTERA
  GET    /watchlist/{id}/pagina             — una página de una relacionada, filtrada y ordenada en la base: al abrirla
  PATCH  /watchlist/{id}                    — editar fecha_fin/estado (solo dueño)
  PUT    /watchlist/{id}/avisos             — prender o apagar mis avisos de la lista (dueño o colaborador)
  DELETE /watchlist/{id}                    — eliminar lista (cascade a items + historial, solo dueño)
  POST   /watchlist/{id}/items              — agregar producto a una lista (solo dueño)
  DELETE /watchlist/items/{item_id}         — sacar un producto de una lista (solo dueño)
  GET    /watchlist/{id}/historial          — historial de precios acumulado (dueño o colaborador)
  GET    /watchlist/{id}/compartidos        — usuarios con los que está compartida (solo dueño)
  POST   /watchlist/{id}/compartir          — compartir con un usuario (solo dueño)
  DELETE /watchlist/{id}/compartir/{uid}    — revocar (dueño, o el propio colaborador)
  GET    /watchlist/usuarios-compartibles   — usuarios activos disponibles para compartir
  GET    /watchlist/cambios/productos       — los productos de un aviso de precios de la campanita
  GET    /notificaciones                    — recientes del usuario (los cambios de precio, juntos en un aviso)
  GET    /notificaciones/no-leidas/count    — para el badge del bell
  POST   /notificaciones/{id}/marcar-leida
  POST   /notificaciones/marcar-todas-leidas
"""
import asyncio
import gzip
import json
import logging
import re
import zlib
from urllib.parse import quote
from collections import namedtuple
from collections.abc import AsyncIterator
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update, exists
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import alcance, externos
from app.core.database import get_db
from app.core.deps import client_ip as _client_ip, get_current_user, require_permission
from app.core.mundos import mundos_de
from app.services import agencias, aviso_de_precios, avisos_de_listas, lista_por_paginas, listas_livianas
from app.services import historia_lectores
from app.models.audit_log import AuditLog
from app.models.calendario import CalendarioBarra, CalendarioTarea
from app.models.local_asignacion import LocalAsignacion
from app.models.user import User
from app.services import entregas as entregas_reglas
from app.services.avisos_por_mail import TIPOS_PRECIOS
from app.services.colocacion import ORIGEN_COMPLETA, ORIGENES_DEL_LOCAL
from app.services.redexpres_avisos import ORIGENES as ORIGENES_DE_MI_PEDIDO
from app.services.sugerencias import ORIGEN as ORIGEN_SUGERENCIA
from app.services.sugerencias import ORIGEN_NUEVA as ORIGEN_SUGERENCIA_NUEVA, PERMISO as PERMISO_SUGERENCIAS
from app.services.packaging_comentarios import ORIGEN as ORIGEN_PACKAGING_COMENTARIO
from app.models.watchlist import Watchlist
from app.models.watchlist_item import WatchlistItem
from app.models.watchlist_share import WatchlistShare
from app.models.notificacion import Notificacion
from app.models.role import PERMISOS_DEL_NUCLEO

logger = logging.getLogger(__name__)
router = APIRouter(tags=["watchlist"])


# ── Listas de monitoreo ───────────────────────────────────────────────────────

class CrearWatchlistRequest(BaseModel):
    nombre: str
    fecha_fin: Optional[date] = None


class ActualizarWatchlistRequest(BaseModel):
    fecha_fin: Optional[date] = None
    estado: Optional[str] = None


class CompartirRequest(BaseModel):
    user_id: int


class AvisosRequest(BaseModel):
    avisos: bool


class AgregarItemRequest(BaseModel):
    tienda: str
    sku: Optional[str] = None
    nombre: str
    termino_busqueda: str
    url: str
    precio: float
    moneda: str
    # Ta-Ta/ElDorado/GDU tienen precio distinto por sucursal — sin esto el
    # chequeo diario no puede saber cuál sucursal seguir (ver watchlist_service.py).
    sucursal_id: Optional[str] = None
    sucursal_nombre: Optional[str] = None
    # El precio sin oferta y el código de barras que mandó la cadena (para
    # ver si está de oferta y para relacionarlo con Tienda Inglesa).
    precio_lista: Optional[float] = None
    barcode: Optional[str] = Field(None, max_length=40)

    # Solo links web: un "javascript:..." en una lista compartida se
    # ejecutaba al tocarlo y podía robar la sesión (auditoría 15/11/2026).
    @field_validator("url")
    @classmethod
    def _solo_links_web(cls, v: str) -> str:
        v = (v or "").strip()
        if v and not v.lower().startswith(("http://", "https://")):
            raise ValueError("El link tiene que empezar con http:// o https://")
        return v


def _item_to_dict(item: WatchlistItem, antes: dict | None = None) -> dict:
    """`antes`: el precio de antes del último cambio (de su historial), si se sabe.
    `item` puede ser el WatchlistItem o un _FilaDelItem."""
    return {
        "id": item.id,
        "watchlist_id": item.watchlist_id,
        "tienda": item.tienda,
        "sku": item.sku,
        "nombre": item.nombre,
        "termino_busqueda": item.termino_busqueda,
        "url": item.url,
        "precio_actual": item.precio_actual,
        "moneda": item.moneda,
        "sucursal_id": item.sucursal_id,
        "sucursal_nombre": item.sucursal_nombre,
        "ultimo_chequeo": item.ultimo_chequeo.isoformat() if item.ultimo_chequeo else None,
        "created_at": item.created_at.isoformat() if item.created_at else None,
        # Productos relacionados (ver app/services/relacionados.py).
        "precio_lista": item.precio_lista,
        "barcode": item.barcode,
        "relacion_id": item.relacion_id,
        "coincidencia": item.coincidencia,
        "como": item.como,
        "imagen": item.imagen,
        "foto_distinta": item.foto_distinta,
        "antes": antes,
    }


def _referencias(l: Watchlist) -> dict | None:
    from app.services import precio_por_sucursal as pps

    return pps.referencias_de(l.sucursales_referencia) if l.tipo == "relacionada" else None


def _encabezado(l: Watchlist, *, es_propia: bool, compartida_por: str | None, avisos: dict | None = None) -> dict:
    """Lo de la lista sin sus productos. `avisos`: lo que eligió la persona
    que la mira (avisos_de_listas.como_json)."""
    return {
        "id": l.id,
        "nombre": l.nombre,
        "created_at": l.created_at.isoformat() if l.created_at else None,
        "fecha_inicio": l.fecha_inicio.isoformat() if l.fecha_inicio else None,
        "fecha_fin": l.fecha_fin.isoformat() if l.fecha_fin else None,
        "estado": l.estado,
        "es_propia": es_propia,
        "compartida_por": compartida_por,
        "tipo": l.tipo or "monitoreo",
        # La sucursal de referencia de cada cadena con sucursales (la que
        # eligió la lista o la de Montevideo por defecto).
        "sucursales_referencia": _referencias(l),
        # Las campanitas de quien la mira (Ivan, 08/12/2026): la de la lista
        # y la de cada producto de Tienda que eligió distinto.
        **(avisos or {"avisos": True, "avisos_relaciones": {}}),
    }


def _watchlist_to_dict(
    l: Watchlist, *, es_propia: bool, compartida_por: str | None, items: list,
    relaciones: list[dict] | None = None, antes: dict[int, dict] | None = None, avisos: dict | None = None,
) -> dict:
    """`relaciones`: las de una lista «relacionada» (cada producto de Tienda
    Inglesa con su código R-000123); `antes`: el precio anterior de cada ítem;
    `avisos`: lo que eligió la persona que la mira (avisos_de_listas.como_json)."""
    antes = antes or {}
    return {
        **_encabezado(l, es_propia=es_propia, compartida_por=compartida_por, avisos=avisos),
        "relaciones": relaciones or [],
        "items": [_item_to_dict(it, antes.get(it.id)) for it in items],
    }


def _liviana(l: Watchlist, *, es_propia: bool, compartida_por: str | None, resumen: dict, avisos: dict) -> dict:
    """La lista sin sus productos, con lo que pide su encabezado cerrado
    (listas_livianas.resumen). Ivan, 09/12/2026: «velocidad primero»."""
    return {
        **_encabezado(l, es_propia=es_propia, compartida_por=compartida_por, avisos=avisos),
        **resumen,
        # Como en la lista entera: solo una relacionada tiene relaciones.
        "cantidad_relaciones": resumen["cantidad_relaciones"] if l.tipo == "relacionada" else 0,
    }


# Lo que lee _item_to_dict, como columnas y no como objetos, y cada fila como
# una tupla con nombre: con 25.000 productos, leerlos como objetos tardaba
# ~850 ms y leer cada campo de la fila de SQLAlchemy por su nombre, ~700 ms
# más (Ivan, 09/12/2026: «velocidad primero»).
_NOMBRES_DEL_ITEM = (
    "id", "watchlist_id", "tienda", "sku", "nombre", "termino_busqueda", "url", "precio_actual", "moneda",
    "sucursal_id", "sucursal_nombre", "ultimo_chequeo", "created_at", "precio_lista", "barcode", "relacion_id",
    "coincidencia", "como", "imagen", "foto_distinta",
)
_COLUMNAS_DEL_ITEM = [WatchlistItem.__table__.c[nombre] for nombre in _NOMBRES_DEL_ITEM]
_FilaDelItem = namedtuple("_FilaDelItem", _NOMBRES_DEL_ITEM)


async def _items_de_listas(db: AsyncSession, watchlist_ids: list[int]) -> dict[int, list]:
    """Los productos de esas listas, cada lista en el orden en que se agregaron."""
    filas = (await db.execute(
        select(*_COLUMNAS_DEL_ITEM).where(WatchlistItem.watchlist_id.in_(watchlist_ids)).order_by(WatchlistItem.id)
    )).tuples().all() if watchlist_ids else []
    por_lista: dict[int, list] = {}
    for fila in map(_FilaDelItem._make, filas):
        por_lista.setdefault(fila.watchlist_id, []).append(fila)
    return por_lista


async def _de_las_relacionadas(db: AsyncSession, listas: list[Watchlist]):
    """Las relaciones de las listas relacionadas y el precio anterior de cada
    ítem de todas las listas activas: con él, el link del mail de los cambios
    de precio (avisos_por_mail.destino_de_precios) pone primero y marca lo
    que cambió, en cualquier lista."""
    from app.services import relacionados

    ids = [l.id for l in listas if l.tipo == "relacionada"]
    activas = [l.id for l in listas if l.estado == "activa"]
    relaciones = await relacionados.relaciones_de(db, ids) if ids else {}
    antes = await relacionados.precios_anteriores_de_listas(db, activas)
    return relaciones, antes


async def _completas(db: AsyncSession, filas: list[tuple[Watchlist, str | None]], user_id: int) -> list[dict]:
    """Las listas (con el nombre de su dueño) con todos sus productos, sus
    relaciones y el precio de antes de cada uno, como las mira quien pregunta."""
    listas = [l for l, _ in filas]
    ids = [l.id for l in listas]
    items = await _items_de_listas(db, ids)
    relaciones, antes = await _de_las_relacionadas(db, listas)
    avisos = await avisos_de_listas.de_la_persona(db, user_id, ids)
    return [
        _watchlist_to_dict(
            l,
            es_propia=(l.user_id == user_id),
            compartida_por=None if l.user_id == user_id else dueño_nombre,
            items=items.get(l.id, []),
            relaciones=relaciones.get(l.id),
            antes=antes,
            avisos=avisos_de_listas.como_json(l.id, *avisos),
        )
        for l, dueño_nombre in filas
    ]


_COMPRIMIR_DESDE = 1024  # bytes, como el GZipMiddleware de app/main.py


def _cuerpo_json(contenido, comprimir: bool) -> tuple[bytes, bool]:
    cuerpo = json.dumps(contenido, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if comprimir and len(cuerpo) >= _COMPRIMIR_DESDE:
        return gzip.compress(cuerpo, compresslevel=6), True
    return cuerpo, False


async def _json_grande(request: Request, contenido) -> Response:
    """Una respuesta que puede pesar decenas de MB (una lista de 25.000
    productos son ~20 MB de JSON): se pasa a JSON y se comprime en otro hilo,
    así no frena a los demás pedidos mientras tanto. Sin el paso de FastAPI
    por cada valor (jsonable_encoder: más de 1,5 s con esa lista) y con el
    nivel 6 de gzip, no el 9 del GZipMiddleware: ~0,4 s contra ~1 s, y apenas
    un 6 % más grande. El GZipMiddleware la deja pasar como está."""
    acepta = "gzip" in request.headers.get("accept-encoding", "").lower()
    cuerpo, comprimido = await asyncio.to_thread(_cuerpo_json, contenido, acepta)
    encabezados = {"Vary": "Accept-Encoding"}
    if comprimido:
        encabezados["Content-Encoding"] = "gzip"
    return Response(cuerpo, media_type="application/json", headers=encabezados)


def _pedazo(parte: str, coma: bool, gz) -> bytes:
    """Una parte («{...},{...}», como la arma la base) con la coma de adelante
    si no es la primera, y comprimida si el navegador acepta gzip."""
    pedazo = (b"," if coma else b"") + parte.encode("utf-8")
    return gz.compress(pedazo) if gz else pedazo


async def _json_por_partes(request: Request, partes: AsyncIterator[str]) -> StreamingResponse:
    """Una lista JSON grande que se manda a medida que se lee de la base, de
    a partes (listas_livianas.seguidos_por_partes, historial_por_partes): el
    servidor tiene una parte a la vez y no la lista entera (09/12/2026, ver
    app/core/memoria.py). Al navegador le llega lo mismo que con
    _json_grande. Cada parte se comprime en otro hilo, con gzip 6 como
    _json_grande, así no frena a los demás pedidos; el GZipMiddleware la deja
    pasar como está."""
    gz = zlib.compressobj(6, zlib.DEFLATED, 16 + zlib.MAX_WBITS) if (
        "gzip" in request.headers.get("accept-encoding", "").lower()) else None

    async def cuerpo():
        # Nunca un pedazo vacío: gzip guarda lo chico hasta tener bastante.
        pendiente = gz.compress(b"[") if gz else b"["
        coma = False
        async for parte in partes:
            if not parte:
                continue
            pedazo = pendiente + await asyncio.to_thread(_pedazo, parte, coma, gz)
            pendiente, coma = b"", True
            if pedazo:
                yield pedazo
        yield pendiente + (gz.compress(b"]") + gz.flush() if gz else b"]")

    encabezados = {"Vary": "Accept-Encoding"}
    if gz:
        encabezados["Content-Encoding"] = "gzip"
    return StreamingResponse(cuerpo(), media_type="application/json", headers=encabezados)


def _si_es_muy_grande(cantidad: int) -> None:
    """Una lista (o todas juntas) se baja entera solo hasta TOPE_LISTA_ENTERA
    productos: abrir una de 32.740 la armaba entera en memoria y tiró la API
    (Ivan, 09/12/2026). Más grande, la pantalla la pide por páginas
    (GET /watchlist/{id}/pagina); esto queda para una pestaña abierta antes."""
    if cantidad > lista_por_paginas.TOPE_LISTA_ENTERA:
        miles = f"{cantidad:,}".replace(",", ".")
        raise HTTPException(status_code=413, detail=(
            f"La lista tiene {miles} productos: es muy grande para bajarla entera. "
            "Recargá la página para verla por páginas."))


async def _listas_de(db: AsyncSession, user_id: int) -> list[tuple[Watchlist, str | None]]:
    """Las listas propias y las compartidas con la persona, con el nombre del dueño."""
    result = await db.execute(
        select(Watchlist, User.full_name)
        .join(User, User.id == Watchlist.user_id)
        .where((Watchlist.user_id == user_id) | _shared_with_me(user_id))
        .order_by(Watchlist.created_at)
    )
    return [(l, dueño_nombre) for l, dueño_nombre in result.all()]


def _shared_with_me(user_id: int):
    """EXISTS correlacionado — a diferencia de un JOIN, no multiplica filas de
    Watchlist cuando una lista tiene más de un colaborador."""
    return exists().where(WatchlistShare.watchlist_id == Watchlist.id, WatchlistShare.user_id == user_id)


async def _get_watchlist_accesible(db: AsyncSession, watchlist_id: int, user_id: int) -> Watchlist | None:
    """Dueño o colaborador — para endpoints de solo lectura (detalle, historial)."""
    result = await db.execute(
        select(Watchlist).where(
            Watchlist.id == watchlist_id,
            (Watchlist.user_id == user_id) | _shared_with_me(user_id),
        )
    )
    return result.scalar_one_or_none()


@router.get("/watchlist")
async def listar_watchlists(
    request: Request,
    livianas: bool = False,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """Las listas propias y las compartidas con la persona.

    Con `livianas=true`, cada una sin sus productos: lo que pide su encabezado
    (cuántos productos, cuántos de Tienda, cuántos sin producto de Tienda).
    Así la piden la pantalla de las listas y la estrellita de Buscar precios
    desde el 09/12/2026 (Ivan: una relacionada de 25.000 productos, «velocidad
    primero»); los productos de una lista se piden al abrirla
    (GET /watchlist/{id}). Sin `livianas`, como siempre: todas con todos sus
    productos (para una pestaña abierta antes de que se actualizara la
    pantalla)."""
    filas = await _listas_de(db, current_user.id)
    if not filas:
        return []
    if livianas:
        ids = [l.id for l, _ in filas]
        resumen = await listas_livianas.resumen(db, ids)
        avisos = await avisos_de_listas.de_la_persona(db, current_user.id, ids)
        return [
            _liviana(
                l,
                es_propia=(l.user_id == current_user.id),
                compartida_por=None if l.user_id == current_user.id else dueño_nombre,
                resumen=resumen[l.id],
                avisos=avisos_de_listas.como_json(l.id, *avisos),
            )
            for l, dueño_nombre in filas
        ]
    resumen = await listas_livianas.resumen(db, [l.id for l, _ in filas])
    _si_es_muy_grande(sum(r["cantidad_items"] for r in resumen.values()))
    return await _json_grande(request, await _completas(db, filas, current_user.id))


@router.post("/watchlist", status_code=201)
async def crear_watchlist(
    payload: CrearWatchlistRequest,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    nombre = payload.nombre.strip()
    if not nombre:
        raise HTTPException(status_code=400, detail="El nombre de la lista no puede estar vacío")

    lista = Watchlist(
        user_id=current_user.id,
        nombre=nombre,
        fecha_inicio=datetime.now().date(),
        fecha_fin=payload.fecha_fin,
    )
    db.add(lista)
    await db.commit()
    await db.refresh(lista)
    return _watchlist_to_dict(lista, es_propia=True, compartida_por=None, items=[])


@router.get("/watchlist/usuarios-compartibles")
async def usuarios_compartibles(
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """Usuarios activos disponibles para compartir una lista — proyección
    mínima (sin permisos/rol), a diferencia de GET /admin/users que exige
    permiso de panel de administrador y no todo usuario que comparte listas
    lo tiene."""
    result = await db.execute(
        select(User.id, User.email, User.full_name)
        .where(User.is_active == True, User.id != current_user.id)
        .order_by(User.full_name)
    )
    return [{"id": uid, "email": email, "full_name": full_name} for uid, email, full_name in result.all()]


@router.get("/watchlist/buscar")
async def buscar_en_las_listas(
    q: str = "",
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """El buscador de la pestaña Relacionadas, en el servidor (Ivan,
    09/12/2026): en qué listas relacionadas de la persona está lo buscado
    (código R-000123, SKU de Tienda, nombre de Tienda o del producto de la
    cadena), con las relaciones y los productos que coinciden. La pantalla
    abre esas listas y baja solo esas (listas_livianas.buscar)."""
    ids = list((await db.execute(
        select(Watchlist.id).where(
            (Watchlist.user_id == current_user.id) | _shared_with_me(current_user.id),
            Watchlist.tipo == "relacionada",
        )
    )).scalars())
    return {"q": q, "listas": await listas_livianas.buscar(db, ids, q)}


@router.get("/watchlist/cambios")
async def cambios_desde_el_dia(
    desde: date,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """Para el link del mail de los cambios (?cambios=<día>), sin bajar los
    productos: cuántos de cada lista cambiaron de precio desde ese día (de
    Uruguay) y se le avisaron a quien pregunta. La pantalla abre esas listas."""
    listas = [l for l, _ in await _listas_de(db, current_user.id)]
    cuenta = await listas_livianas.cambios_desde(db, listas, current_user.id, desde)
    return {"desde": desde.isoformat(), "listas": {str(wid): n for wid, n in cuenta.items()}}


@router.get("/watchlist/cambios/productos")
async def productos_del_aviso(
    de: int = Query(ge=1, le=2_147_483_647),
    hasta: int = Query(ge=1, le=2_147_483_647),
    pagina: int = Query(1, ge=1, le=1_000_000),
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """La lista que abre el aviso único de los cambios de precio (Ivan,
    28/12/2026): solo los productos de ese aviso de la persona, por páginas
    (ver app/services/aviso_de_precios.py)."""
    return await aviso_de_precios.productos(db, current_user.id, de, hasta, pagina)


@router.get("/watchlist/seguidos")
async def productos_seguidos(
    request: Request,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """La estrellita de Buscar precios («ya seguís este producto»): los
    productos de las listas propias y activas, con lo único que compara.
    Antes bajaba todas las listas enteras (GET /watchlist). Desde el
    09/12/2026, de a partes: armada entera subía el servidor 26 MB con una
    lista de 32.740 productos."""
    return await _json_por_partes(request, listas_livianas.seguidos_por_partes(db, current_user.id))


@router.get("/watchlist/{watchlist_id}")
async def obtener_watchlist(
    request: Request,
    watchlist_id: int,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """La lista con todos sus productos, hasta TOPE_LISTA_ENTERA: la pide la
    pantalla al abrir una de monitoreo y «Mi surtido» para «¿Dónde conviene
    comprar?» (y la guarda mientras dure la página). Una relacionada se mira
    por páginas (GET /watchlist/{id}/pagina)."""
    lista = await _get_watchlist_accesible(db, watchlist_id, current_user.id)
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")
    _si_es_muy_grande((await listas_livianas.resumen(db, [lista.id]))[lista.id]["cantidad_items"])

    dueño_result = await db.execute(select(User.full_name).where(User.id == lista.user_id))
    dueño_nombre = dueño_result.scalar_one_or_none()
    (completa,) = await _completas(db, [(lista, dueño_nombre)], current_user.id)
    return await _json_grande(request, completa)


@router.get("/watchlist/{watchlist_id}/pagina")
async def pagina_de_la_lista(
    request: Request,
    watchlist_id: int,
    pagina: int = Query(1, ge=1, le=1_000_000),
    por_pagina: int = Query(lista_por_paginas.POR_PAGINA, ge=1, le=lista_por_paginas.TOPE_POR_PAGINA),
    q: str = "",
    rangos: str = "",
    orden: str = "como_siempre",
    cadenas: str = "",
    cambios: Optional[date] = None,
    para: Literal["pantalla", "excel"] = "pantalla",
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """Una página de una lista relacionada (Ivan, 09/12/2026: abrir una de
    32.740 productos entera tiró la API). Los productos de Tienda que se ven
    con la búsqueda (`q`), los rangos de coincidencia y las cadenas tildadas
    (separados por comas), en el `orden` elegido y, con el día del link de
    los cambios (`cambios`), primero los que cambiaron: todo en la base (ver
    app/services/lista_por_paginas.py). Con cada uno, sus productos de las
    cadenas con el precio de antes.

    Para la pantalla trae además lo que cuenta: las cadenas de la lista, los
    productos sin producto de Tienda y lo del encabezado. «Bajar relaciones
    (Excel)» la pide de a TOPE_POR_PAGINA con `para=excel`, sin eso ni el
    precio de antes."""
    from app.services import relacionados

    lista = await _get_watchlist_accesible(db, watchlist_id, current_user.id)
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")
    if para == "excel" and pagina == 1:
        # Bajar la lista entera (los productos de Tienda con sus pares) queda anotado:
        # quién, cuál y desde dónde (Ivan, 14/12/2026: «secreto total»).
        db.add(AuditLog(user_id=current_user.id, action="listas.excel", resource="watchlist",
                        resource_id=str(lista.id), ip_address=_client_ip(request),
                        user_agent=(request.headers.get("user-agent") or "")[:300]))
    try:
        vista = lista_por_paginas.leer_vista(q=q, rangos=rangos, orden=orden, cadenas=cadenas, cambios=cambios)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    ids, total, pagina = await lista_por_paginas.ids_de_la_pagina(
        db, lista.id, current_user.id, vista, pagina, por_pagina,
    )
    items = list(map(_FilaDelItem._make, (await db.execute(
        select(*_COLUMNAS_DEL_ITEM)
        .where(WatchlistItem.watchlist_id == lista.id, WatchlistItem.relacion_id.in_(ids))
        .order_by(WatchlistItem.id)
    )).tuples().all())) if ids else []
    excel = para == "excel"
    sueltos = [] if excel else list(map(_FilaDelItem._make, (await db.execute(
        select(*_COLUMNAS_DEL_ITEM)
        .where(WatchlistItem.watchlist_id == lista.id, WatchlistItem.relacion_id.is_(None))
        .order_by(WatchlistItem.id).limit(lista_por_paginas.TOPE_SUELTOS)
    )).tuples().all()))
    antes = {} if excel else await relacionados.precios_anteriores(db, [it.id for it in items + sueltos])
    salida = {
        "watchlist_id": lista.id,
        "pagina": pagina,
        "por_pagina": por_pagina,
        "paginas": lista_por_paginas.paginas_de(total, por_pagina),
        "total": total,
        "relaciones": await lista_por_paginas.relaciones_por_id(db, ids),
        "items": [_item_to_dict(it, antes.get(it.id)) for it in items],
    }
    if not excel:
        salida.update(
            cadenas=await lista_por_paginas.cadenas_de_la_lista(db, lista.id),
            sueltos=[_item_to_dict(it, antes.get(it.id)) for it in sueltos],
            **(await listas_livianas.resumen(db, [lista.id]))[lista.id],
        )
    return await _json_grande(request, salida)


@router.patch("/watchlist/{watchlist_id}")
async def actualizar_watchlist(
    watchlist_id: int,
    payload: ActualizarWatchlistRequest,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Watchlist).where(Watchlist.id == watchlist_id, Watchlist.user_id == current_user.id)
    )
    lista = result.scalar_one_or_none()
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")

    if payload.estado is not None:
        if payload.estado not in ("activa", "finalizada"):
            raise HTTPException(status_code=400, detail="Estado inválido")
        lista.estado = payload.estado
    if "fecha_fin" in payload.model_fields_set:
        lista.fecha_fin = payload.fecha_fin

    await db.commit()
    await db.refresh(lista)

    # Sin sus productos (09/12/2026): la pantalla lee solo el estado y la
    # fecha, y finalizar una lista de 25.000 productos no tiene por qué
    # bajarlos todos.
    resumen = await listas_livianas.resumen(db, [lista.id])
    avisos = await avisos_de_listas.de_la_persona(db, current_user.id, [lista.id])
    return _liviana(
        lista, es_propia=True, compartida_por=None, resumen=resumen[lista.id],
        avisos=avisos_de_listas.como_json(lista.id, *avisos),
    )


@router.put("/watchlist/{watchlist_id}/avisos")
async def elegir_avisos_de_la_lista(
    watchlist_id: int,
    payload: AvisosRequest,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """La campanita de la lista (Ivan, 08/12/2026: «quiero poder marcar cuál
    quiero notificación y de cuál no quiero»): si a esta persona le avisamos
    cuando cambia un precio de la lista. Es de cada uno: la puede tocar el
    dueño y también con quien está compartida, sin cambiársela a los demás.
    Lo que eligió para cada producto de una relacionada queda como estaba."""
    lista = await _get_watchlist_accesible(db, watchlist_id, current_user.id)
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")
    await avisos_de_listas.elegir_lista(db, current_user.id, lista.id, payload.avisos)
    await db.commit()
    avisos = await avisos_de_listas.de_la_persona(db, current_user.id, [lista.id])
    return {"watchlist_id": lista.id, **avisos_de_listas.como_json(lista.id, *avisos)}


@router.delete("/watchlist/{watchlist_id}", status_code=204)
async def eliminar_watchlist(
    watchlist_id: int,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Watchlist).where(Watchlist.id == watchlist_id, Watchlist.user_id == current_user.id)
    )
    lista = result.scalar_one_or_none()
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")

    await db.delete(lista)
    await db.commit()


@router.post("/watchlist/{watchlist_id}/items", status_code=201)
async def agregar_item(
    watchlist_id: int,
    payload: AgregarItemRequest,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Watchlist).where(Watchlist.id == watchlist_id, Watchlist.user_id == current_user.id)
    )
    lista = result.scalar_one_or_none()
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")

    item = WatchlistItem(
        watchlist_id=watchlist_id,
        tienda=payload.tienda,
        sku=payload.sku,
        nombre=payload.nombre,
        termino_busqueda=payload.termino_busqueda,
        url=payload.url,
        precio_actual=payload.precio,
        moneda=payload.moneda,
        sucursal_id=payload.sucursal_id,
        sucursal_nombre=payload.sucursal_nombre,
        precio_lista=payload.precio_lista if payload.precio_lista and payload.precio_lista > payload.precio else None,
        barcode=(payload.barcode or "").strip() or None,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return _item_to_dict(item)


@router.delete("/watchlist/items/{item_id}", status_code=204)
async def eliminar_item(
    item_id: int,
    # La pone FastAPI; None si se llama directo (las pruebas): ahí no se le enseña nada a la base viva.
    background: BackgroundTasks = None,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(WatchlistItem)
        .join(Watchlist, Watchlist.id == WatchlistItem.watchlist_id)
        .where(WatchlistItem.id == item_id, Watchlist.user_id == current_user.id)
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Producto no encontrado en tus listas")

    # Sacar de una relación un gemelo que Valentina había dado por el mismo:
    # se lo dice, para que lo revise en su rutina (agentes.senal), y queda en
    # la base viva de productos que no es el mismo (Buscar precios lo aprende y
    # Relacionadas no lo vuelve a proponer), después de contestar.
    senal = None
    if item.relacion_id and item.como in ("ia", "revisar"):
        from app.models.relacion import Relacion
        from app.services import base_viva, relacionadas_de_la_base
        from app.services import relacionados as rel_svc

        rel = await db.get(Relacion, item.relacion_id)
        senal = rel_svc.senal_al_sacar(rel.ti_nombre if rel else None, item)
        if rel is not None and background is not None and base_viva.encendida():   # BASE_VIVA=0: nada
            background.add_task(relacionadas_de_la_base.aprender_de_lo_sacado, rel.ti_sku, rel.ti_nombre,
                                {"tienda": item.tienda, "sku": item.sku, "url": item.url, "nombre": item.nombre})

    await db.delete(item)
    await db.commit()
    if senal:
        from app.services import agentes

        await agentes.senal("precios", senal[0], senal[1], current_user.id)


@router.get("/watchlist/{watchlist_id}/historial")
async def historial_watchlist(
    request: Request,
    watchlist_id: int,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """Historial de precios acumulado de todos los productos de la lista —
    fuente de datos para el Excel de una lista finalizada. Dueño o colaborador.
    Desde el 09/12/2026, de a partes y sin los objetos de la base: armado
    entero, con una lista de 32.740 productos, subía el servidor 72 MB y
    tardaba 4,3 s (ver listas_livianas.historial_por_partes).

    Una lista de antes de las 12 semanas suma lo que se fue al Drive
    (historia.py, 31/12/2026); si el Drive no contesta, va lo de la base y el
    encabezado X-Historia-Aviso lo dice."""
    lista = await _get_watchlist_accesible(db, watchlist_id, current_user.id)
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")
    partes, aviso = await historia_lectores.historial_con_el_drive(db, lista)
    respuesta = await _json_por_partes(request, partes or listas_livianas.historial_por_partes(db, lista.id))
    if aviso:
        respuesta.headers["X-Historia-Aviso"] = quote(aviso)
    return respuesta


@router.get("/watchlist/{watchlist_id}/compartidos")
async def listar_compartidos(
    watchlist_id: int,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    lista_result = await db.execute(
        select(Watchlist).where(Watchlist.id == watchlist_id, Watchlist.user_id == current_user.id)
    )
    if not lista_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Lista no encontrada")

    result = await db.execute(
        select(User.id, User.email, User.full_name)
        .join(WatchlistShare, WatchlistShare.user_id == User.id)
        .where(WatchlistShare.watchlist_id == watchlist_id)
        .order_by(User.full_name)
    )
    return [{"id": uid, "email": email, "full_name": full_name} for uid, email, full_name in result.all()]


@router.post("/watchlist/{watchlist_id}/compartir", status_code=201)
async def compartir_watchlist(
    watchlist_id: int,
    payload: CompartirRequest,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    lista_result = await db.execute(
        select(Watchlist).where(Watchlist.id == watchlist_id, Watchlist.user_id == current_user.id)
    )
    if not lista_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Lista no encontrada")

    if payload.user_id == current_user.id:
        raise HTTPException(status_code=400, detail="No podés compartir la lista con vos mismo")

    usuario_result = await db.execute(select(User).where(User.id == payload.user_id, User.is_active == True))
    if not usuario_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    ya_compartida = await db.execute(
        select(WatchlistShare).where(
            WatchlistShare.watchlist_id == watchlist_id, WatchlistShare.user_id == payload.user_id
        )
    )
    if ya_compartida.scalar_one_or_none():
        return {"ok": True}

    db.add(WatchlistShare(watchlist_id=watchlist_id, user_id=payload.user_id))
    await db.commit()
    return {"ok": True}


@router.delete("/watchlist/{watchlist_id}/compartir/{user_id}", status_code=204)
async def dejar_de_compartir(
    watchlist_id: int,
    user_id: int,
    current_user: User = Depends(require_permission("precios.listas")),
    db: AsyncSession = Depends(get_db),
):
    """El dueño puede revocarle el acceso a cualquiera; un colaborador solo
    puede sacarse a sí mismo (dejar de ver una lista que le compartieron)."""
    lista_result = await db.execute(select(Watchlist).where(Watchlist.id == watchlist_id))
    lista = lista_result.scalar_one_or_none()
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")

    es_dueño = lista.user_id == current_user.id
    if not es_dueño and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="No tenés permiso para modificar este acceso")

    result = await db.execute(
        select(WatchlistShare).where(WatchlistShare.watchlist_id == watchlist_id, WatchlistShare.user_id == user_id)
    )
    share = result.scalar_one_or_none()
    if not share:
        raise HTTPException(status_code=404, detail="No estaba compartida con ese usuario")

    await db.delete(share)
    # Sus campanitas de esta lista se van con el acceso.
    await avisos_de_listas.olvidar(db, user_id, watchlist_id)
    await db.commit()


# ── Notificaciones ────────────────────────────────────────────────────────────

# Los avisos que llegan por tener un local asignado: las fotos de colocación
# y los de Mi pedido. Aparte de ORIGENES_DEL_LOCAL porque esa tupla también
# se usa para borrar los avisos de fotos (colocacion.py, calendario.py).
ORIGENES_DE_SUCURSAL = ORIGENES_DEL_LOCAL + ORIGENES_DE_MI_PEDIDO


def _notif_visible(user: User, n: Notificacion, es_sucursal: bool = False) -> bool:
    """Re-chequea el permiso al leer, no solo al crear — si a un usuario le
    sacan analytics.view después de que ya se le generaron alertas de
    campañas (campaign_alerts_service.py), esas notificaciones viejas no
    deberían seguir apareciendo solo porque ya existen en la tabla. Las de
    listas de monitoreo (watchlist_service.py, sin origen_tipo) están
    gateadas por precios.listas en su lugar (era precios.search hasta la
    0097, cuando las Listas tuvieron su casilla)."""
    if user.is_superuser:
        return True
    perms = user.permissions or []
    if n.origen_tipo == "campaign_alert":
        return "analytics.view" in perms or "analytics.campanas.view" in perms
    # Todo lo del calendario, incluidos los recordatorios configurados a mano
    # (calendario_aviso, desde el 28/09/2026). Sin "calendario_aviso" acá caían
    # en la regla de abajo y solo los veía quien además tenía precios.search.
    # Lo mismo las tareas asignadas (calendario_tarea, desde el 12/11/2026) y
    # las entregas por fases (calendario_entrega, desde el 15/11/2026). Desde
    # la 0097 lo de las tarjetas (tareas y entregas) llega con una de las tres
    # pantallas que las abren: a quien le dieron solo Mis tareas le tiene que
    # llegar lo que le asignan. Lo de las acciones, con el calendario.
    if n.origen_tipo in ("calendario_tarea", "calendario_entrega"):
        return any(p in perms for p in PERMISOS_DEL_NUCLEO)
    if n.origen_tipo in ("calendario_accion", "calendario_header", "calendario_aviso"):
        return "calendario.view" in perms
    # La foto de colocación (15/11/2026). Al local le llega por tener un local
    # asignado: un login de sucursal no tiene ningún permiso que mirar (solo
    # Don Tino), y sin esta regla caía en la de precios y no veía que le
    # pidieron una foto. Si le sacan el local, deja de verlos.
    # Lo mismo «abrieron el pedido del mes» y «volvieron a abrir tu pedido»
    # (H-161, 16/12/2026): redexpres_avisos.destinatarios los manda solo a
    # logins de locales, y caían en la regla de las Listas: el local no los
    # veía nunca. Sin local asignado deja de verlos, como las fotos.
    if n.origen_tipo in ORIGENES_DE_SUCURSAL:
        return es_sucursal
    # A quien pidió las fotos: el tablero pide poder editar el calendario.
    if n.origen_tipo == ORIGEN_COMPLETA:
        return "calendario.edit" in perms
    # «Bruno, del Escuadrón, arregló FarmaShop: volvé a tu consulta» (app/services/soporte_cadenas.py):
    # lleva a Buscar precios, así que llega con esa pantalla (sin la regla caía
    # en la de las Listas, que es otra casilla).
    if n.origen_tipo == "cadena_arreglada":
        return "precios.search" in perms
    # «Tu sugerencia pasó a En evaluación» (0137): es de su propia sugerencia, que
    # deja cualquiera sin permiso. Sin esta regla caía en la de las Listas.
    if n.origen_tipo == ORIGEN_SUGERENCIA:
        return True
    # «Entró una sugerencia nueva» (0137): a quien las administra. Si le sacan el
    # permiso, deja de verlos.
    if n.origen_tipo == ORIGEN_SUGERENCIA_NUEVA:
        return PERMISO_SUGERENCIAS in perms
    # «Fulano comentó en el pedido…» de Packaging (31/12/2026): abre la ficha en
    # el tablero, así que llega con el tablero. Sin esta regla caía en la de las
    # Listas y a Packaging no le llegaba.
    if n.origen_tipo == ORIGEN_PACKAGING_COMENTARIO:
        return "packaging.tablero.view" in perms
    return "precios.listas" in perms


# Lo único que le llega a la campanita de una cuenta externa (la agencia): las
# tareas que le asignan y lo de sus entregas. Los avisos configurados, los del
# header, las fotos de colocación, las alertas de medios y de precios son del
# equipo.
ORIGENES_PARA_EXTERNOS = ("calendario_tarea", "calendario_entrega")
# Lo que le llega a cualquiera, también a una agencia sin tablero: lo de sus
# sugerencias (0137), que deja sin permiso.
ORIGENES_DE_CUALQUIERA = (ORIGEN_SUGERENCIA,)
# Los avisos que hablan de una acción del calendario: se recortan al alcance
# de cada uno (0070). La referencia empieza por la acción (los automáticos de
# antes del 28/09/2026, "2026-09:br-xxx:...", la llevan segunda).
ORIGENES_DEL_CALENDARIO = (
    "calendario_accion", "calendario_aviso", "calendario_tarea", "calendario_entrega", "calendario_header",
    ORIGEN_COMPLETA,
)
_MES = re.compile(r"^\d{4}-\d{2}$")


def _accion_de(ref: str) -> str | None:
    partes = (ref or "").split(":")
    if not partes or not partes[0]:
        return None
    if _MES.match(partes[0]):
        return partes[1] if len(partes) > 1 and partes[1] else None
    return partes[0]


def _tarea_de(ref: str) -> str | None:
    partes = (ref or "").split(":")
    return partes[1] if len(partes) > 1 and partes[1] else None


async def _recortar_al_alcance(db: AsyncSession, user: User, notifs, *, externo: bool) -> list:
    """Los avisos del calendario que la persona puede ver: los de acciones que
    tocan su alcance (0070) y, siempre, los de sus tarjetas (la tarjeta se ve
    aunque la campaña quede fuera de lo que ve del calendario). Los que no son
    del calendario pasan como están (ya los filtró el permiso).

    A una cuenta externa además le llegan solo ORIGENES_PARA_EXTERNOS: una
    tarea que le asignan en una acción fuera de lo que ve le genera el aviso
    igual, pero no lo ve hasta que la acción entra en su alcance: el aviso dice
    el nombre de la acción. Con una excepción: "te pidieron una tarjeta" sí,
    que es su trabajo. Y lo de sus sugerencias (ORIGENES_DE_CUALQUIERA), siempre."""
    if externo:
        con_tablero = externos.puede_alguno(user, PERMISOS_DEL_NUCLEO)
        notifs = [n for n in notifs if n.origen_tipo in ORIGENES_DE_CUALQUIERA
                  or (con_tablero and n.origen_tipo in ORIGENES_PARA_EXTERNOS)]
    v = alcance.ventana_de(user)
    if v is None and not externo:
        return list(notifs)
    del_calendario = [n for n in notifs if n.origen_tipo in ORIGENES_DEL_CALENDARIO]
    if not del_calendario:
        return list(notifs)
    acciones = {a for n in del_calendario if (a := _accion_de(n.origen_ref or ""))}
    en_alcance: set[str] = set()
    if acciones:
        # Una cuenta externa no tiene mundos propios (25/11/2026): los de su
        # calendario son los mundos donde su agencia tiene trabajo.
        mundos = await agencias.mundos_con_trabajo(db, user) if externo else mundos_de(user)
        en_alcance = set((await db.execute(
            select(CalendarioBarra.id).where(
                CalendarioBarra.id.in_(acciones),
                CalendarioBarra.mundo.in_(mundos),
                alcance.condicion(CalendarioBarra, v),
            )
        )).scalars())
    tarjetas = await entregas_reglas.tarjetas_propias(
        db, user, [_tarea_de(n.origen_ref or "") for n in del_calendario if n.origen_tipo == "calendario_entrega"],
    )
    # A alguien del equipo, el aviso de una tarea SUYA le llega aunque la
    # acción quede fuera de lo que ve: es su trabajo (lo mismo que Mis tareas).
    tareas_propias: set[str] = set()
    if not externo:
        ids = {
            tid for n in del_calendario
            if n.origen_tipo == "calendario_tarea" and (tid := _tarea_de(n.origen_ref or ""))
        }
        if ids:
            tareas_propias = set((await db.execute(
                select(CalendarioTarea.id).where(
                    CalendarioTarea.id.in_(ids), CalendarioTarea.asignado_a_id == user.id,
                )
            )).scalars())
    meses = alcance.meses_de(v)

    def visible(n) -> bool:
        if n.origen_tipo not in ORIGENES_DEL_CALENDARIO:
            return True
        ref = n.origen_ref or ""
        if n.origen_tipo == "calendario_entrega" and _tarea_de(ref) in tarjetas:
            return True
        if n.origen_tipo == "calendario_tarea" and _tarea_de(ref) in tareas_propias:
            return True
        if n.origen_tipo == "calendario_header":
            return meses is None or ref.split(":")[0] in meses
        return _accion_de(ref) in en_alcance

    return [n for n in notifs if visible(n)]


async def _es_sucursal_si_hace_falta(db: AsyncSession, user: User, notifs) -> bool:
    """Si la persona tiene un local asignado, preguntado solo si entre sus
    avisos hay alguno del local: la campanita se cuenta cada minuto y casi
    nadie los tiene."""
    if user.is_superuser or not any(n.origen_tipo in ORIGENES_DE_SUCURSAL for n in notifs):
        return False
    return (await db.execute(
        select(LocalAsignacion.id).where(LocalAsignacion.user_id == user.id).limit(1)
    )).first() is not None


def _ve_los_precios(user: User) -> bool:
    """Si le llegan los avisos de las listas de monitoreo: la misma regla que
    `_notif_visible` (y a una cuenta externa, nunca)."""
    return not externos.es_externo(user) and (user.is_superuser or "precios.listas" in (user.permissions or []))


@router.get("/notificaciones")
async def listar_notificaciones(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Notificacion)
        .where(Notificacion.user_id == current_user.id, Notificacion.tipo.not_in(TIPOS_PRECIOS))
        .order_by(Notificacion.created_at.desc())
        .limit(50)
    )
    todas = result.scalars().all()
    if externos.es_externo(current_user):
        notifs = await _recortar_al_alcance(db, current_user, todas, externo=True)
    else:
        es_sucursal = await _es_sucursal_si_hace_falta(db, current_user, todas)
        notifs = await _recortar_al_alcance(
            db, current_user, [n for n in todas if _notif_visible(current_user, n, es_sucursal)], externo=False,
        )
    # Los cambios de precio van juntos (Ivan, 28/12/2026): un aviso con todo lo
    # que no leyó, y no uno por producto.
    de_precios = await aviso_de_precios.avisos(db, current_user.id) if _ve_los_precios(current_user) else []
    salida = de_precios + [
        {
            "id": n.id,
            "tipo": n.tipo,
            "mensaje": n.mensaje,
            "leida": n.leida,
            "watchlist_item_id": n.watchlist_item_id,
            "origen_tipo": n.origen_tipo,
            "origen_ref": n.origen_ref,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in notifs
    ]
    return sorted(salida, key=lambda n: n["created_at"] or "", reverse=True)[:50]


async def no_leidas_de(db: AsyncSession, usuario: User) -> int:
    """El número de la campanita: las no leídas que la persona puede ver. Lo
    usan el contador y quien marca avisos como leídos y devuelve el número al
    día (ver entregas.avisos_leidos), así los dos cuentan igual.

    Se pregunta cada minuto por cada pestaña abierta: de los cambios de precio
    (miles por persona) la base solo contesta si hay (cuentan 1, son un solo
    aviso) y de los demás baja lo justo para saber si los puede ver."""
    todas = (await db.execute(
        select(Notificacion.origen_tipo, Notificacion.origen_ref)
        .where(Notificacion.user_id == usuario.id, Notificacion.leida == False,  # noqa: E712
               Notificacion.tipo.not_in(TIPOS_PRECIOS))
    )).all()
    if externos.es_externo(usuario):
        return len(await _recortar_al_alcance(db, usuario, todas, externo=True))
    es_sucursal = await _es_sucursal_si_hace_falta(db, usuario, todas)
    visibles = [n for n in todas if _notif_visible(usuario, n, es_sucursal)]
    otros = len(await _recortar_al_alcance(db, usuario, visibles, externo=False))
    return otros + int(_ve_los_precios(usuario) and await aviso_de_precios.hay_sin_leer(db, usuario.id))


@router.get("/notificaciones/no-leidas/count")
async def contar_no_leidas(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return {"count": await no_leidas_de(db, current_user)}


@router.post("/notificaciones/{notif_id}/marcar-leida")
async def marcar_leida(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Notificacion).where(Notificacion.id == notif_id, Notificacion.user_id == current_user.id)
    )
    notif = result.scalar_one_or_none()
    if not notif:
        raise HTTPException(status_code=404, detail="Notificación no encontrada")

    if notif.tipo in TIPOS_PRECIOS:
        # Un aviso junta muchos productos: se leen todos, hasta el último que tenía.
        await aviso_de_precios.marcar_leido(db, current_user.id, notif.id)
    else:
        notif.leida = True
    await db.commit()
    return {"ok": True}


@router.post("/notificaciones/marcar-todas-leidas")
async def marcar_todas_leidas(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        update(Notificacion)
        .where(Notificacion.user_id == current_user.id, Notificacion.leida == False)
        .values(leida=True)
    )
    await db.commit()
    return {"ok": True}
