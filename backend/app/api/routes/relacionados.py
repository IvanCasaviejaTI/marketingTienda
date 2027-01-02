"""
relacionados.py — productos relacionados (Ivan, 03/12/2026, pedido de
Santiago de pricing): un producto de Tienda Inglesa con el mismo producto en
las otras cadenas, guardado en una lista de monitoreo «relacionada» (ver
app/services/relacionados.py y app/models/relacion.py).

Todo es parte de Listas de monitoreo (permiso precios.listas). Valentina
mira solo si la persona tiene ai.precios; si no, queda el porcentaje.

  POST   /relacionados/gemelos            — «Buscar gemelos»: el de Tienda en las otras cadenas (o, con
                                            `modo` «equivalente», uno de otra marca que sirve igual)
  POST   /relacionados/ti-para            — el de Tienda para un producto de otra cadena
  GET    /relacionados/ti-buscar?q=       — buscar a mano en el catálogo de Tienda
  GET    /relacionados/foto?url=          — la foto de una publicación de otra cadena, achicada
  POST   /relacionados                    — guardar la relación en una lista (o en una nueva)
  POST   /relacionados/lista/{id}         — «Relacionar la lista con Tienda» (Valentina, la lista entera)
  POST   /relacionados/{id}/actualizar    — «Actualizar ahora» (con tope)
  POST   /relacionados/{id}/fotos         — «Revisar fotos» (Valentina)
  PUT    /relacionados/{id}/avisos        — prender o apagar mis avisos de ese producto
  PUT    /relacionados/{id}/cantidad      — cuántas unidades lleva el surtido de la lista (solo el dueño)
  POST   /relacionados/{id}/parecidos     — «Buscar parecido» en una cadena (Mi surtido; se guarda con
                                            POST /relacionados y `parecido`: sin ficha)
  DELETE /relacionados/{id}               — borrar la relación y sus productos de las otras cadenas
  GET    /relacionados/sucursales?tienda= — las sucursales de una cadena (para el selector)
  GET    /relacionados/items/{id}/sucursal/{suc} — el precio en esa sucursal, en vivo (con caché)
  GET    /relacionados/lista/{id}/zona/{zona} — «Mi surtido» en una zona: Disco, Devoto y Géant en
                                            su sucursal cercana (todo el surtido en un pedido)
  POST   /relacionados/cargar-archivo     — «Cargar relaciones (archivo)»: las propuestas de la
                                            corrida masiva a una lista (solo platform.admin; los
                                            archivos grandes llegan en partes)
  POST   /relacionados/pares/productos    — «Buscar pares de una lista de SKUs»: los productos de
                                            Tienda de los SKU pegados y los que no están
  POST   /relacionados/pares              — «Buscar pares»: UN SKU por pedido a una lista relacionada
                                            (lo que ya se sabe se copia; lo demás, en vivo sin
                                            Valentina: app/services/pares_de_skus.py). Trae
                                            `de_la_base`: lo que la base viva conoce y la relación no
                                            tiene, para confirmarlo en la pantalla (nunca entra solo)
  GET    /relacionados/lista/{id}/sugerencias?relaciones= — lo que la base viva propone como par de
                                            esas relaciones (las de la página que se ve; solo el dueño):
                                            app/services/relacionadas_de_la_base.py
  POST   /relacionados/{id}/no-es         — «No es» en una sugerencia de la base viva: queda en la base
                                            como veredicto de persona (Buscar precios lo aprende)
  GET    /relacionados/de-la-base?ti_sku= — «Buscar gemelos», antes de ir a las cadenas: lo que la base
                                            viva ya dio por el mismo producto que ese SKU
  POST   /relacionados/items/{id}/es-el-mismo — «Es el mismo» en un par «para revisar»: queda
                                            confirmado por la persona (en la lista, la ficha y la base viva)

Lo que una persona confirma (POST /relacionados, «Es el mismo») o rechaza (los «descartados», «No es», sacar un
par que Valentina había dado por el mismo) va también a la base viva de productos, después de contestarle.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import memoria
from app.core.database import get_db
from app.core.deps import client_ip as _client_ip, require_permission
from app.core.externos import puede_tener
from app.core.rate_limit import limiter
from app.models.audit_log import AuditLog
from app.models.notificacion import Notificacion
from app.models.relacion import Relacion
from app.models.user import User
from app.models.watchlist import Watchlist
from app.models.watchlist_item import WatchlistItem
from app.models.watchlist_share import WatchlistShare
from app.services import agentes, avisos_de_listas, base_viva, carga_de_relaciones, fichas, productos_ti
from app.services import pares_de_skus as pares
from app.services import relacionadas_de_la_base as de_la_base
from app.services import relacionados as rel_svc
from app.services.ai_usage_service import resumir_usage

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/relacionados", tags=["relacionados"])

PERMISO = "precios.listas"
TOPE_PRODUCTOS = 40           # productos de otras cadenas por relación que se guardan de una vez
TOPE_ACTUALIZAR = 20          # productos que se vuelven a buscar con «Actualizar ahora»
ESPERA_ACTUALIZAR = timedelta(minutes=5)  # si se chequearon hace menos, no se vuelve a buscar
LISTA_DEL_ARCHIVO = "Piloto relacionados"
TOPE_ARCHIVO_BYTES = 15 * 1024 * 1024    # el piloto de 500 productos pesa ~0,5 MB
TOPE_ARCHIVO_RELACIONES = 20_000         # productos de Tienda por archivo
TOPE_PARTES = 1000                       # partes en que la pantalla manda un archivo


def _solo_web(v: Optional[str]) -> Optional[str]:
    v = (v or "").strip()
    if v and not v.lower().startswith(("http://", "https://")):
        raise ValueError("El link tiene que empezar con http:// o https://")
    return v or None


class Publicacion(BaseModel):
    """Un producto de otra cadena, como lo trae Buscar precios. Sin precio
    si no está cargado en la sucursal de referencia (Ivan, 03/12/2026)."""
    tienda: str = Field(min_length=1, max_length=50)
    nombre: str = Field(min_length=1, max_length=300)
    precio: Optional[float] = Field(None, gt=0)
    precio_lista: Optional[float] = None
    moneda: str = Field("UYU", max_length=10)
    sku: Optional[str] = Field(None, max_length=120)
    barcode: Optional[str] = Field(None, max_length=40)
    marca: Optional[str] = Field(None, max_length=120)
    url: str = Field(min_length=1, max_length=500)
    sucursal_id: Optional[str] = Field(None, max_length=50)
    sucursal_nombre: Optional[str] = Field(None, max_length=200)
    termino: Optional[str] = Field(None, max_length=200)

    # Solo links web: un «javascript:» en una lista compartida se ejecutaría al tocarlo.
    @field_validator("url")
    @classmethod
    def _url_web(cls, v: str) -> str:
        return _solo_web(v) or ""


class Elegido(Publicacion):
    """Uno de los gemelos que la persona tildó para guardar."""
    como: Optional[str] = Field(None, max_length=20)
    imagen: Optional[str] = Field(None, max_length=500)
    foto: Optional[str] = Field(None, max_length=20)
    # Lo que había dicho Valentina de este (None: no lo miró), para que aprenda
    # si la persona lo guarda igual (rel_svc.senales_al_guardar).
    ia: Optional[bool] = None
    por_que: Optional[str] = Field(None, max_length=500)

    @field_validator("imagen")
    @classmethod
    def _imagen_web(cls, v: Optional[str]) -> Optional[str]:
        return _solo_web(v)


class Descartado(BaseModel):
    """Uno que Valentina había propuesto y la persona destildó antes de guardar."""
    tienda: str = Field(min_length=1, max_length=50)
    nombre: str = Field(min_length=1, max_length=300)
    sku: Optional[str] = Field(None, max_length=120)
    por_que: Optional[str] = Field(None, max_length=500)


class AvisosRequest(BaseModel):
    avisos: bool


class CantidadRequest(BaseModel):
    cantidad: float = Field(gt=0, le=rel_svc.TOPE_CANTIDAD, allow_inf_nan=False)


class SucursalReferenciaRequest(BaseModel):
    tienda: str = Field(min_length=1, max_length=50)
    sucursal_id: str = Field(min_length=1, max_length=50)


class GemelosRequest(BaseModel):
    ti_sku: str = Field(min_length=1, max_length=40)
    incluir: Optional[Publicacion] = None
    cadenas: list[str] = Field(default_factory=list, max_length=30)
    # «Equivalente de otra marca» (non food, Ivan 09/12/2026): no el mismo
    # producto sino uno que sirve igual, con lo que la persona le dice a
    # Valentina que tenga en cuenta (rel_svc.buscar_equivalentes).
    modo: Literal["mismo", "equivalente"] = "mismo"
    indicaciones: Optional[str] = Field(None, max_length=rel_svc.TOPE_INDICACIONES)


class TiParaRequest(BaseModel):
    producto: Publicacion


class GuardarRequest(BaseModel):
    ti_sku: str = Field(min_length=1, max_length=40)
    watchlist_id: Optional[int] = None
    nueva_lista: Optional[str] = Field(None, max_length=120)
    productos: list[Elegido] = Field(default_factory=list, max_length=TOPE_PRODUCTOS)
    item_ids: list[int] = Field(default_factory=list, max_length=TOPE_PRODUCTOS)
    # «Buscar parecido» (09/12/2026): un equivalente para «Mi surtido», no el
    # mismo producto. Entra a la lista «a mano», pero NO a la ficha de cadenas.
    # Igual los «Equivalente de otra marca» de «Buscar gemelos».
    parecido: bool = False
    # Los que propuso Valentina y la persona no quiso (para que aprenda).
    descartados: list[Descartado] = Field(default_factory=list, max_length=TOPE_PRODUCTOS)


class ParecidosRequest(BaseModel):
    tienda: str = Field(min_length=1, max_length=50)


class NoEsRequest(BaseModel):
    """«No es» en una sugerencia de la base viva: el id del producto en la base («<cadena>:<código>»)."""
    producto_id: str = Field(min_length=3, max_length=300)


class ParesProductosRequest(BaseModel):
    skus: list[str] = Field(min_length=1, max_length=pares.TOPE_SKUS)

    @field_validator("skus")
    @classmethod
    def _skus_cortos(cls, v: list[str]) -> list[str]:
        if any(len(s) > 40 for s in v):
            raise ValueError("Un SKU tiene hasta 40 caracteres.")
        return v


class ParesRequest(BaseModel):
    """«Buscar pares»: UN SKU de Tienda por pedido, a la lista `watchlist_id`
    o a la de nombre `lista` (si no existe, se crea con el primero que se
    guarda)."""
    sku: str = Field(min_length=1, max_length=40)
    watchlist_id: Optional[int] = None
    lista: Optional[str] = Field(None, max_length=120)


async def _catalogo() -> productos_ti.Catalogo:
    try:
        return await productos_ti.catalogo()
    except productos_ti.ErrorDeCatalogo as exc:
        raise HTTPException(status_code=503, detail=productos_ti.aviso_sin_catalogo(exc))


def _producto_ti(cat: productos_ti.Catalogo, sku: str) -> productos_ti.Producto:
    p = cat.por_sku.get(productos_ti.normalizar_sku(sku))
    if not p:
        raise HTTPException(status_code=404, detail=f"El SKU {sku} no está en el catálogo de Tienda Inglesa.")
    return p


async def _lista_propia(db: AsyncSession, watchlist_id: int, user_id: int) -> Watchlist:
    lista = (await db.execute(
        select(Watchlist).where(Watchlist.id == watchlist_id, Watchlist.user_id == user_id)
    )).scalar_one_or_none()
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")
    return lista


async def _lista_que_ve(db: AsyncSession, watchlist_id: int, user_id: int) -> Watchlist:
    """La lista, si es del usuario o está compartida con él."""
    lista = (await db.execute(
        select(Watchlist).where(
            Watchlist.id == watchlist_id,
            (Watchlist.user_id == user_id)
            | exists().where(WatchlistShare.watchlist_id == Watchlist.id, WatchlistShare.user_id == user_id),
        )
    )).scalar_one_or_none()
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")
    return lista


async def _relacion(db: AsyncSession, relacion_id: int, user_id: int, *, solo_dueno: bool) -> tuple[Relacion, Watchlist]:
    """La relación y su lista, si es del usuario (o, para mirar y actualizar,
    si la lista está compartida con él)."""
    acceso = Watchlist.user_id == user_id
    if not solo_dueno:
        acceso = acceso | exists().where(WatchlistShare.watchlist_id == Watchlist.id, WatchlistShare.user_id == user_id)
    fila = (await db.execute(
        select(Relacion, Watchlist).join(Watchlist, Watchlist.id == Relacion.watchlist_id)
        .where(Relacion.id == relacion_id, acceso)
    )).first()
    if not fila:
        raise HTTPException(status_code=404, detail="Relación no encontrada")
    return fila[0], fila[1]


async def _items_de(db: AsyncSession, relacion_id: int) -> list[WatchlistItem]:
    return list((await db.execute(
        select(WatchlistItem).where(WatchlistItem.relacion_id == relacion_id).order_by(WatchlistItem.id)
    )).scalars().all())


async def _respuesta(db: AsyncSession, rel: Relacion) -> dict:
    """La relación con sus productos, como la muestra la pestaña."""
    from app.api.routes.watchlist import _item_to_dict

    items = await _items_de(db, rel.id)
    antes = await rel_svc.precios_anteriores(db, [it.id for it in items])
    return {
        "relacion": rel_svc.relacion_como_json(rel, productos_ti.catalogo_si_esta()),
        "items": [_item_to_dict(it, antes.get(it.id)) for it in items],
    }


def _auditar(db: AsyncSession, request: Request, user: User, detalles: dict) -> None:
    db.add(AuditLog(user_id=user.id, action="precios.relacionados", details=detalles, ip_address=_client_ip(request)))


# ── Buscar ───────────────────────────────────────────────────────────────────

@router.post("/gemelos")
@limiter.limit("6/minute")
async def buscar_gemelos(
    request: Request,
    payload: GemelosRequest,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    from app.services.scraper.live_search import _CADENAS_DEFAULT, _CADENAS_TODAS

    cat = await _catalogo()
    p = _producto_ti(cat, payload.ti_sku)
    pedidas = set(payload.cadenas)
    cadenas = [c for c in _CADENAS_TODAS if c in pedidas] or list(_CADENAS_DEFAULT)
    equivalente = payload.modo == "equivalente"
    _auditar(db, request, current_user, {"gemelos": p.sku, "cadenas": cadenas,
                                          **({"modo": payload.modo, "indicaciones": payload.indicaciones}
                                             if equivalente else {})})
    try:
        if equivalente:
            resultado = await rel_svc.buscar_equivalentes(
                p, cadenas, indicaciones=payload.indicaciones, usar_ia=puede_tener(current_user, "ai.precios"),
                db=db, user_id=current_user.id,
            )
        else:
            ficha = [{"grupo": f.grupo, "codigo": f.codigo, "como": f.como}
                     for f in (await fichas.de_skus(db, [p.sku])).get(p.sku, [])]
            resultado = await rel_svc.buscar_gemelos(
                p, cadenas, usar_ia=puede_tener(current_user, "ai.precios"), cat=cat,
                incluir=payload.incluir.model_dump() if payload.incluir else None,
                db=db, user_id=current_user.id, ficha=ficha,
            )
    except Exception as exc:
        logger.error("relacionados: error buscando gemelos de %s — %s", p.sku, exc, exc_info=True)
        raise HTTPException(status_code=502, detail="No pude buscarlo en las cadenas en este momento.")
    finally:
        # Un pedido pesado: lo que liberó vuelve al sistema (app/core/memoria.py).
        await memoria.devolver()
    await db.commit()  # el registro y lo que gastó la IA
    resultado["usage"] = resumir_usage(resultado.pop("usage_items"))
    resultado["ti"] = productos_ti.como_json(p)
    return resultado


async def _pares_de(db: AsyncSession, relacion_id: int) -> list[dict]:
    """Los pares de una relación como los compara la base viva (cadena, número y link): una lectura."""
    return [{"tienda": tienda, "sku": sku, "url": url} for tienda, sku, url in (await db.execute(
        select(WatchlistItem.tienda, WatchlistItem.sku, WatchlistItem.url).where(WatchlistItem.relacion_id == relacion_id)
    )).all()]


@router.get("/de-la-base")
@limiter.limit("60/minute")
async def de_la_base_para(
    request: Request,
    ti_sku: str = Query(..., min_length=1, max_length=40),
    watchlist_id: Optional[int] = Query(None),
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """«Buscar gemelos», antes de ir a las cadenas (02/01/2027): lo que la base viva de productos ya dio por el
    mismo producto que ese SKU de Tienda (una persona, o una búsqueda de Valentina atada a ese SKU), con de dónde
    salió, la foto, el precio, si está disponible y desde cuándo no cambia. Uno por cadena, primero lo de una
    persona, sin lo que una persona dijo que no es. Con `watchlist_id` (una lista propia), sin lo que esa relación
    ya tiene. Nunca escribe: entra a la lista solo si la persona lo tilda y guarda (POST /relacionados). Con
    BASE_VIVA=0, o si la base no contesta a tiempo, vacío (la búsqueda en las cadenas sigue igual)."""
    if not base_viva.encendida():
        return {"ti_sku": ti_sku, "productos": []}
    p = _producto_ti(await _catalogo(), ti_sku)
    ya_tiene: list[dict] = []
    if watchlist_id is not None:
        lista = await _lista_propia(db, watchlist_id, current_user.id)
        rel_id = (await db.execute(
            select(Relacion.id).where(Relacion.watchlist_id == lista.id, Relacion.ti_sku == p.sku)
        )).scalar_one_or_none()
        if rel_id is not None:
            ya_tiene = await _pares_de(db, rel_id)
        # De la base de datos no hace falta nada más: se suelta la conexión antes de esperar a la base viva.
        await db.close()
    return {"ti_sku": p.sku, "productos": await de_la_base.para_un_sku(p.sku, p.nombre, ya_tiene)}


@router.post("/ti-para")
@limiter.limit("15/minute")
async def ti_para(
    request: Request,
    payload: TiParaRequest,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """El producto de Tienda Inglesa que es `producto` (de otra cadena): el
    que dice la ficha (su número en la cadena ya está relacionado); si no, el
    del mismo código si todo coincide; si no, el que elige Valentina entre
    los más parecidos (o, sin ella, el primero si está claro). Siempre con
    las opciones, para elegir otro."""
    cat = await _catalogo()
    producto = payload.producto.model_dump()
    opciones = await asyncio.to_thread(rel_svc.opciones_ti, cat, producto)
    usar_ia = puede_tener(current_user, "ai.precios")
    elegido, como, ia, usage = None, None, "sin_permiso" if not usar_ia else "no_hizo_falta", []
    de_ficha = await fichas.sku_de(db, producto["tienda"], producto.get("sku"))
    if de_ficha and de_ficha.ti_sku in cat.por_sku:
        elegido, como = cat.por_sku[de_ficha.ti_sku], "ficha"
        if all(p.sku != elegido.sku for p, _ in opciones):
            opciones = [(elegido, rel_svc.puntaje(rel_svc.ti_como_dict(elegido), producto))] + opciones
    elif rel_svc._seguro_sin_ia(opciones):
        elegido, como = opciones[0][0], "codigo"
    elif opciones and usar_ia:
        skus, usage = await rel_svc.elegir_ti_con_valentina(
            [producto], [[p for p, _ in opciones]], db=db, user_id=current_user.id,
        )
        ia = "fallo" if skus is None else "usada"
        if skus and skus[0]:
            elegido, como = cat.por_sku[skus[0]], "ia"
    if elegido is None and ia != "usada":
        elegido = rel_svc.elegir_ti_sin_ia(opciones)
        como = "parecido" if elegido else None
    await db.commit()  # lo que gastó la IA, si se usó
    return {
        "elegido": productos_ti.como_json(elegido) if elegido else None,
        "como": como,
        "opciones": [{**productos_ti.como_json(p), "coincidencia": pt["total"], "detalle": pt["detalle"]}
                     for p, pt in opciones],
        "ia": ia,
        "usage": resumir_usage(usage),
    }


@router.get("/ti-buscar")
async def ti_buscar(
    q: str = Query(min_length=1, max_length=200),
    current_user: User = Depends(require_permission(PERMISO)),
):
    """Para elegir a mano el producto de Tienda (por nombre o SKU)."""
    cat = await _catalogo()
    try:
        return {"items": productos_ti.buscar(cat, q, 1)["items"]}
    except ValueError as exc:  # «Escribí al menos 2 letras…»: antes salía un 500
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/foto")
@limiter.limit("120/minute")
async def foto(
    request: Request,
    url: str = Query(min_length=8, max_length=500),
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """La foto de una publicación de otra cadena para verla al lado de la de
    Tienda, chiquita (ver relacionados.foto_para_pantalla). Queda guardada
    para siempre en la base y el navegador la guarda una semana: la foto de un
    producto casi nunca cambia, y así no se baja de nuevo."""
    if not url.lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="El link tiene que empezar con http:// o https://")
    jpeg = await rel_svc.foto_para_pantalla(url, db)
    if not jpeg:
        raise HTTPException(status_code=404, detail="No se pudo traer esa foto.")
    return Response(content=jpeg, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=604800"})


# ── Guardar ──────────────────────────────────────────────────────────────────

@router.post("", status_code=201)
async def guardar(
    request: Request,
    payload: GuardarRequest,
    # La pone FastAPI; None si se llama directo (las pruebas): ahí no se le enseña nada a la base viva.
    background: BackgroundTasks = None,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    if not payload.productos and not payload.item_ids:
        raise HTTPException(status_code=400, detail="Elegí al menos un producto de otra cadena.")
    # Un parecido puede ir a una lista nueva (09/12/2026): los equivalentes de
    # «Buscar gemelos» se guardan así, y ahí se elige la lista o se crea una.
    cat = await _catalogo()
    p = _producto_ti(cat, payload.ti_sku)
    if payload.watchlist_id is not None:
        lista = await _lista_propia(db, payload.watchlist_id, current_user.id)
        if lista.estado != "activa":
            raise HTTPException(status_code=400, detail="La lista está finalizada.")
    else:
        nombre = (payload.nueva_lista or "").strip()
        if not nombre:
            raise HTTPException(status_code=400, detail="Elegí una lista o poné el nombre de una nueva.")
        lista = Watchlist(user_id=current_user.id, nombre=nombre, fecha_inicio=datetime.now().date(), tipo="relacionada")
        db.add(lista)
        await db.flush()
    elegidos = [e.model_dump() | ({"como": "a_mano"} if payload.parecido else {}) for e in payload.productos]
    try:
        productos = await rel_svc.ajustar_a_referencia(elegidos, lista.sucursales_referencia)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.warning("relacionados: precio en la sucursal de la lista %s — %s", lista.id, exc)
        raise HTTPException(status_code=502, detail="La cadena no contestó. Probá de nuevo en un rato.")
    # Lo eligió una persona: en la ficha queda como confirmado por ella. Un
    # parecido de «Mi surtido» no es el mismo producto: a la ficha no va.
    rel = await rel_svc.guardar_relacion(
        db, lista, p, productos=productos, item_ids=payload.item_ids, user_id=current_user.id, por_persona=True,
        a_la_ficha=not payload.parecido,
    )
    _auditar(db, request, current_user, {"relacion": rel.codigo, "ti_sku": p.sku, "lista": lista.id,
                                          "productos": len(payload.productos) + len(payload.item_ids),
                                          **({"parecido": True} if payload.parecido else {})})
    await db.commit()
    await db.refresh(rel)
    # Lo que la persona confirmó o corrigió de lo que dijo Valentina, para que
    # lo revise en su rutina. Un parecido no: ahí no se juzga si es el mismo.
    if not payload.parecido:
        for tipo, detalle in rel_svc.senales_al_guardar(
            p.nombre, [e.model_dump() for e in payload.productos], [d.model_dump() for d in payload.descartados],
        ):
            await agentes.senal("precios", tipo, detalle, current_user.id)
    respuesta = await _respuesta(db, rel)
    # Y a la base viva de productos, para que Buscar precios lo sepa: lo que guardó es el mismo producto (también lo
    # que ya estaba en la lista y sumó a la relación) y lo que destildó, no. Después de contestarle: nunca la demora.
    # Con BASE_VIVA=0 (el interruptor de la base viva), nada.
    if not payload.parecido and background is not None and base_viva.encendida():
        pedidos = set(payload.item_ids)
        de_la_lista = [{**it, "precio": it["precio_actual"]} for it in respuesta["items"] if it["id"] in pedidos]
        background.add_task(de_la_base.aprender_de_lo_guardado, p.sku, p.nombre, [*productos, *de_la_lista],
                            [d.model_dump() for d in payload.descartados])
    return {"watchlist_id": lista.id, "lista_nombre": lista.nombre, **respuesta}


@router.post("/cargar-archivo", status_code=201)
@limiter.limit("30/minute")   # un archivo grande llega en partes, una detrás de otra
async def cargar_archivo(
    request: Request,
    archivo: UploadFile = File(...),
    lista: str = Form(LISTA_DEL_ARCHIVO, max_length=120),
    parte: int = Form(1, ge=1, le=TOPE_PARTES),
    partes: int = Form(1, ge=1, le=TOPE_PARTES),
    para_revisar_antes: int = Form(0, ge=0, le=TOPE_ARCHIVO_RELACIONES * TOPE_PRODUCTOS),
    current_user: User = Depends(require_permission("platform.admin")),
    db: AsyncSession = Depends(get_db),
):
    """«Cargar relaciones (archivo)»: las relaciones que propuso la corrida
    masiva (scripts/relacionar_todo.py, propuestas.jsonl) entran a una lista
    del administrador con las mismas reglas que guarda el botón, así que
    cargar dos veces el mismo archivo no duplica nada. Las «para revisar»
    (Valentina dijo que sí sin ver las dos fotos) quedan marcadas así. Las
    líneas «quitar» sacan de la lista (y de la ficha) los pares que una
    revisión con las fotos dijo que están mal (rel_svc.pares_a_quitar). Si
    una línea trae `cantidad`, son las unidades de ese producto de Tienda en
    el surtido (la primera válida de sus líneas; sin ella, no se toca).

    Se guarda en lote (app/services/carga_de_relaciones.py). Un archivo
    grande la pantalla lo manda en `partes` (cada producto de Tienda entero en
    una; las líneas «quitar», en la última): cada parte es su propia
    transacción y el aviso de las «para revisar» sale una sola vez, en la
    última, con las de las partes anteriores (`para_revisar_antes`)."""
    if parte > partes:
        raise HTTPException(status_code=400, detail="La parte no puede ser mayor que la cantidad de partes.")
    datos = await archivo.read(TOPE_ARCHIVO_BYTES + 1)
    if len(datos) > TOPE_ARCHIVO_BYTES:
        raise HTTPException(status_code=413, detail="El archivo es demasiado grande (máximo 15 MB).")
    try:
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="El archivo no es de texto (tiene que ser el propuestas.jsonl).")
    por_sku, invalidas = rel_svc.propuestas_por_producto(texto)
    a_quitar = rel_svc.pares_a_quitar(texto)
    validos: dict[str, list[dict]] = {}
    for sku, filas in por_sku.items():
        for fila in filas:
            try:
                elegido = Elegido(**fila).model_dump()
            except ValidationError:
                invalidas += 1
                continue
            # La cantidad es del producto de Tienda, no de este: Elegido no la conoce.
            validos.setdefault(sku, []).append({**elegido, "cantidad": fila.get("cantidad")})
    if not validos and not a_quitar and partes == 1:
        # En un archivo en partes, una puede traer solo líneas malas: se cuentan y se sigue.
        raise HTTPException(status_code=400, detail="El archivo no trae relaciones que se puedan cargar.")
    if len(validos) > TOPE_ARCHIVO_RELACIONES:
        raise HTTPException(status_code=400, detail=f"Son más de {TOPE_ARCHIVO_RELACIONES:,} productos: partilo en varios archivos.")
    nombre = lista.strip() or LISTA_DEL_ARCHIVO
    lista_db = (await db.execute(
        select(Watchlist).where(Watchlist.user_id == current_user.id, Watchlist.nombre == nombre)
        .order_by(Watchlist.id.desc()).limit(1)
    )).scalar_one_or_none()
    if lista_db is not None and lista_db.estado != "activa":
        raise HTTPException(status_code=400, detail=f"La lista «{nombre}» está finalizada.")
    cat = await _catalogo()
    if lista_db is None:
        lista_db = Watchlist(user_id=current_user.id, nombre=nombre, fecha_inicio=datetime.now().date(), tipo="relacionada")
        db.add(lista_db)
        await db.flush()
    if lista_db.sucursales_referencia:
        # La lista eligió otras sucursales: los productos nuevos van a esas.
        try:
            for sku in list(validos):
                validos[sku] = await rel_svc.ajustar_a_referencia(validos[sku], lista_db.sucursales_referencia)
        except Exception as exc:
            logger.warning("relacionados: carga en la sucursal de la lista %s — %s", lista_db.id, exc)
            raise HTTPException(status_code=502, detail="Una cadena no contestó. Probá de nuevo en un rato.")
    # Las propuestas SKU por SKU y, al final, las líneas «quitar»: si una
    # revisión dijo que un par está mal, eso manda.
    plan = await carga_de_relaciones.cargar(db, lista_db, validos, a_quitar, cat, user_id=current_user.id,
                                            tope_por_relacion=TOPE_PRODUCTOS)
    para_revisar = para_revisar_antes + plan.para_revisar
    if para_revisar and parte == partes:
        # A quien cargó, en la campanita: cuántas y en qué lista.
        db.add(Notificacion(
            user_id=current_user.id, tipo=rel_svc.ORIGEN_PARA_REVISAR, origen_tipo=rel_svc.ORIGEN_PARA_REVISAR,
            origen_ref=str(lista_db.id),
            mensaje=(f"«{lista_db.nombre}»: {para_revisar} "
                     + ("relación quedó" if para_revisar == 1 else "relaciones quedaron")
                     + " para revisar: Valentina no pudo ver las dos fotos. Están marcadas «para revisar» "
                       "en Listas de monitoreo › Relacionadas."),
        ))
    _auditar(db, request, current_user, {"cargar_archivo": lista_db.id, "relaciones": plan.relaciones,
                                          "productos": plan.productos, "no_estan": len(plan.no_estan),
                                          "invalidas": invalidas, "quitados": plan.quitados,
                                          **({"parte": parte, "partes": partes} if partes > 1 else {})})
    await db.commit()
    return {
        "watchlist_id": lista_db.id, "lista_nombre": lista_db.nombre, "relaciones": plan.relaciones,
        "productos": plan.productos, "para_revisar": plan.para_revisar, "invalidas": invalidas,
        "no_estan": plan.no_estan[:50], "cantidad_no_estan": len(plan.no_estan), "quitados": plan.quitados,
    }


@router.post("/lista/{watchlist_id}")
@limiter.limit("3/minute")
async def relacionar_lista(
    request: Request,
    watchlist_id: int,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    lista = await _lista_propia(db, watchlist_id, current_user.id)
    if lista.estado != "activa":
        raise HTTPException(status_code=400, detail="La lista está finalizada.")
    cat = await _catalogo()
    try:
        resultado = await rel_svc.relacionar_lista(
            db, lista, cat, usar_ia=puede_tener(current_user, "ai.precios"), user_id=current_user.id,
        )
    except Exception as exc:
        logger.error("relacionados: error relacionando la lista %s — %s", lista.id, exc, exc_info=True)
        await db.rollback()
        raise HTTPException(status_code=502, detail="No pude relacionar la lista en este momento.")
    _auditar(db, request, current_user, {"relacionar_lista": lista.id, "relaciones": len(resultado["relaciones"])})
    await db.commit()
    resultado["usage"] = resumir_usage(resultado.pop("usage_items"))
    return resultado


# ── Buscar pares de una lista de SKUs ────────────────────────────────────────

@router.post("/pares/productos")
@limiter.limit("30/minute")
async def pares_productos(
    request: Request,
    payload: ParesProductosRequest,
    current_user: User = Depends(require_permission(PERMISO)),
):
    """«Buscar pares de una lista de SKUs» (Ivan, 09/12/2026): los productos
    de Tienda de los SKU pegados, con foto, nombre y precio, en el orden en
    que vinieron, y los que no están en el catálogo."""
    cat = await _catalogo()
    skus = pares.ordenar_skus(payload.skus)
    return {"items": [productos_ti.como_json(cat.por_sku[s]) for s in skus if s in cat.por_sku],
            "no_estan": [s for s in skus if s not in cat.por_sku]}


async def _lista_de_pares(db: AsyncSession, user_id: int, payload: ParesRequest) -> Optional[Watchlist]:
    """La lista de «Buscar pares»: la de `watchlist_id` o la propia con ese
    nombre (la última, como «Cargar relaciones (archivo)»). None si todavía
    no hay ninguna con ese nombre: se crea al guardar el primer producto."""
    if payload.watchlist_id is not None:
        lista = await _lista_propia(db, payload.watchlist_id, user_id)
    else:
        nombre = (payload.lista or "").strip()
        if not nombre:
            raise HTTPException(status_code=400, detail="Poné el nombre de la lista.")
        lista = (await db.execute(
            select(Watchlist).where(Watchlist.user_id == user_id, Watchlist.nombre == nombre)
            .order_by(Watchlist.id.desc()).limit(1)
        )).scalar_one_or_none()
    if lista is not None and lista.estado != "activa":
        raise HTTPException(status_code=400, detail=f"La lista «{lista.nombre}» está finalizada.")
    return lista


async def _de_la_base_para_la_relacion(db: AsyncSession, relacion_id: Optional[int], p) -> list[dict]:
    """«Buscar pares» (02/01/2027): lo que la base viva conoce de ese producto de Tienda y su relación no tiene (ni
    en esa cadena), para que la persona lo confirme en la pantalla; nunca entra solo. Va después de guardar: así
    no repite lo que la búsqueda ya sumó, y confirmar uno no deja al SKU «ya estaba» sin buscar en las demás
    cadenas. Lee los pares una vez y suelta la conexión antes de preguntarle a la base (el pedido ya terminó con la
    base de datos). Con BASE_VIVA=0, nada."""
    if relacion_id is None or not base_viva.encendida():
        return []
    ya_tiene = await _pares_de(db, relacion_id)
    await db.close()
    return await de_la_base.para_un_sku(p.sku, p.nombre, ya_tiene)


@router.post("/pares")
@limiter.limit("120/minute")   # la pantalla manda un SKU detrás de otro; los que ya se saben son al instante
async def buscar_pares(
    request: Request,
    payload: ParesRequest,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """«Buscar pares» de UN producto de Tienda a una lista relacionada (ver
    app/services/pares_de_skus.py). `estado`: «copiado» (ya se sabían sus
    pares), «buscado» (en vivo, sin Valentina), «ya_estaba» (la lista ya lo
    tiene con pares: no se toca) o «no_esta» (no está en el catálogo). Cada
    pedido es su propia transacción: si uno falla, lo de antes queda.
    `de_la_base`: lo que la base viva conoce de ese producto y la relación no
    tiene (_de_la_base_para_la_relacion), para confirmarlo en la pantalla."""
    from app.services.scraper.live_search import _CADENAS_DEFAULT

    # El reloj de la tanda: mientras busca una persona, la tanda está a un lado y no corre.
    reloj = rel_svc.reloj_de_tanda
    inicio = reloj()
    limite = inicio + pares.TOPE_PEDIDO_SEG   # el pedido entero, con su tope de respaldo
    cat = await _catalogo()
    lista = await _lista_de_pares(db, current_user.id, payload)
    sku = productos_ti.normalizar_sku(payload.sku)
    salida = {"sku": sku, "watchlist_id": lista.id if lista else None,
              "lista_nombre": lista.nombre if lista else (payload.lista or "").strip(),
              "estado": "no_esta", "relacion_id": None, "confirmados": 0, "revisar": 0, "sin_par": False,
              "sin_tiempo": [], "de_la_base": []}
    p = cat.por_sku.get(sku)
    if p is None:
        return salida
    if lista is not None:
        ya = await pares.lo_que_ya_tiene(db, lista.id, p.sku)
        if ya and ya[1]:
            return {**salida, "estado": "ya_estaba", "relacion_id": ya[0], **pares.contar(ya[1]),
                    "de_la_base": await _de_la_base_para_la_relacion(db, ya[0], p)}
    # Primero lo que ya se sabe: se copia sin buscar.
    ficha = await pares.ficha_de(db, p.sku)
    elegidos = await pares.pares_conocidos(
        db, user_id=current_user.id, ti_sku=p.sku, lista_id=lista.id if lista else None,
        referencias=lista.sucursales_referencia if lista else None, ficha=ficha,
    )
    estado = "copiado" if elegidos else "buscado"
    if not elegidos:
        lista_id = lista.id if lista else None
        # Mientras se busca en las cadenas la base queda libre.
        await db.commit()
        try:
            try:
                # Como tanda: con sus turnos (live_search.TANDA_A_LA_VEZ), sin sacárselos a las
                # personas, y con su tiempo: lo que no empezó a tiempo queda como «no contestó».
                with rel_svc.como_tanda(segundos=inicio + pares.TOPE_BUSQUEDA_SEG - reloj()):
                    tarea = asyncio.ensure_future(rel_svc.buscar_gemelos(
                        p, list(_CADENAS_DEFAULT), usar_ia=False, cat=cat,
                        ficha=[{"grupo": f.grupo, "codigo": f.codigo, "como": f.como} for f in ficha],
                    ))
                try:
                    resultado = await rel_svc.a_tiempo(tarea, limite, reloj)
                finally:
                    if not tarea.done():
                        tarea.cancel()
            except asyncio.TimeoutError:
                logger.warning("relacionados: los pares de %s tardaron más de %s s", p.sku, pares.TOPE_PEDIDO_SEG)
                raise HTTPException(status_code=504,
                                    detail="Las cadenas tardaron demasiado con este producto. Probá de nuevo.")
            except Exception as exc:
                logger.error("relacionados: error buscando los pares de %s — %s", p.sku, exc, exc_info=True)
                raise HTTPException(status_code=502, detail="No pude buscarlo en las cadenas en este momento.")
            unico = await asyncio.to_thread(pares.veces_del_codigo, cat, p.gtin) <= 1
            elegidos = pares.elegir(resultado["candidatos"], p.nombre, codigo_unico=unico)
            salida["sin_tiempo"] = resultado["sin_tiempo"]
            del resultado
        finally:
            # Un pedido pesado, como «Buscar gemelos»: lo que liberó vuelve al sistema (app/core/memoria.py).
            await memoria.devolver()
        if lista_id is not None:   # pudo cambiar mientras se buscaba
            lista = await _lista_propia(db, lista_id, current_user.id)
            if lista.estado != "activa":
                raise HTTPException(status_code=400, detail=f"La lista «{lista.nombre}» está finalizada.")
    if lista is None:
        lista = Watchlist(user_id=current_user.id, nombre=salida["lista_nombre"], fecha_inicio=datetime.now().date(),
                          tipo="relacionada")
        db.add(lista)
        await db.flush()
    # Con las mismas reglas que un archivo de relaciones (solo links web y cada dato con su largo).
    validos = []
    for e in elegidos:
        try:
            validos.append(Elegido(**e).model_dump())
        except ValidationError:
            continue
    if estado == "buscado" and validos and lista.sucursales_referencia:
        # La lista eligió otras sucursales: lo que se encontró va a esas.
        try:
            validos = await asyncio.wait_for(rel_svc.ajustar_a_referencia(validos, lista.sucursales_referencia),
                                             timeout=max(1.0, limite - reloj()))
        except Exception as exc:
            logger.warning("relacionados: pares en la sucursal de la lista %s — %r", lista.id, exc)
            raise HTTPException(status_code=502, detail="Una cadena no contestó. Probá de nuevo en un rato.")
    await carga_de_relaciones.cargar(db, lista, {p.sku: validos}, {}, cat, user_id=current_user.id,
                                     tope_por_relacion=TOPE_PRODUCTOS)
    conteo = pares.contar([e["como"] for e in validos])
    _auditar(db, request, current_user, {"buscar_pares": lista.id, "ti_sku": p.sku, "estado": estado,
                                          "confirmados": conteo["confirmados"], "revisar": conteo["revisar"]})
    await db.commit()
    relacion_id = (await db.execute(
        select(Relacion.id).where(Relacion.watchlist_id == lista.id, Relacion.ti_sku == p.sku)
    )).scalar_one_or_none()
    return {**salida, **conteo, "estado": estado, "watchlist_id": lista.id, "lista_nombre": lista.nombre,
            "relacion_id": relacion_id, "de_la_base": await _de_la_base_para_la_relacion(db, relacion_id, p)}


# ── Una relación ─────────────────────────────────────────────────────────────

@router.post("/{relacion_id}/actualizar")
@limiter.limit("10/minute")
async def actualizar(
    request: Request,
    relacion_id: int,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """«Actualizar ahora»: vuelve a buscar ya los productos de la relación en
    sus cadenas (como el chequeo diario, con sus avisos) y pone al día el de
    Tienda. Con tope: hasta TOPE_ACTUALIZAR productos, y si se buscaron hace
    menos de ESPERA_ACTUALIZAR, no se vuelve a buscar.

    Con la base viva de productos (app/services/listas_con_la_base.py): va
    directo a lo que la base ya conoce en vez de buscarlo, y lo que lee la pone
    al día. Con BASE_VIVA=0, como antes."""
    from app.services import base_viva
    from app.services import listas_con_la_base as lcb
    from app.services.scraper.live_search import DESDE_LA_OFICINA
    from app.services.watchlist_service import aplicar_chequeo, chequear_con_la_base, leer_con_la_base

    rel, lista = await _relacion(db, relacion_id, current_user.id, solo_dueno=False)
    # Los de las cadenas que no dejan entrar al servidor (Super en Casa, Electrohogar) no se
    # buscan: quedan con su último precio y su fecha (la pantalla avisa por qué).
    items = [it for it in await _items_de(db, rel.id) if it.tienda not in DESDE_LA_OFICINA][:TOPE_ACTUALIZAR]
    ahora = datetime.now(timezone.utc)
    recientes = [it for it in items if it.ultimo_chequeo and ahora - it.ultimo_chequeo < ESPERA_ACTUALIZAR]
    al_dia = bool(items) and len(recientes) == len(items)
    lectura = None
    if not al_dia and lista.estado == "activa":
        pistas, leidos = {}, {}
        if base_viva.encendida():
            pistas = await lcb.pistas_de([lcb.fila_de(it, rel.ti_sku) for it in items])
            lectura, leidos = lcb.Lectura(), await leer_con_la_base(items, pistas)
        encontrados = await asyncio.gather(
            *(chequear_con_la_base(it, pistas.get(it.id), leidos.get(it.id), lectura) for it in items))
        for it, encontrado in zip(items, encontrados):
            await aplicar_chequeo(db, it, encontrado)
            if lectura is not None:
                lectura.leido(it, encontrado, en_la_cadena=True)
    cat = productos_ti.catalogo_si_esta() or await _catalogo()
    p = cat.por_sku.get(rel.ti_sku)
    if p:
        rel_svc._ti_a_relacion(rel, p)
    rel.ultimo_chequeo = ahora
    await db.commit()
    if lectura is not None:
        await lcb.alimentar(lectura.a_dict())   # en memoria: unos milisegundos, con tope
    return {"al_dia": al_dia, **(await _respuesta(db, rel))}


@router.post("/{relacion_id}/fotos")
@limiter.limit("10/minute")
async def revisar_fotos(
    request: Request,
    relacion_id: int,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    if not puede_tener(current_user, "ai.precios"):
        raise HTTPException(status_code=403, detail="Revisar las fotos lo hace Valentina: pedí el permiso de Valentina en Precios.")
    rel, _ = await _relacion(db, relacion_id, current_user.id, solo_dueno=True)
    items = await _items_de(db, rel.id)
    if not items:
        raise HTTPException(status_code=400, detail="La relación no tiene productos de otras cadenas.")
    resultados, ia, usage = await rel_svc.revisar_fotos(db, rel, items, user_id=current_user.id)
    await db.commit()
    return {"resultados": resultados, "ia": ia, "usage": resumir_usage(usage), **(await _respuesta(db, rel))}


@router.put("/{relacion_id}/avisos")
async def elegir_avisos(
    relacion_id: int,
    payload: AvisosRequest,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """La campanita de un producto de Tienda en una lista relacionada (Ivan,
    08/12/2026): si a esta persona le avisamos cuando cambia el precio de ese
    producto en alguna cadena. Manda sobre la campanita de la lista. Es de
    cada uno: también la toca con quien está compartida la lista."""
    rel, lista = await _relacion(db, relacion_id, current_user.id, solo_dueno=False)
    await avisos_de_listas.elegir_relacion(db, current_user.id, lista.id, rel.id, payload.avisos)
    await db.commit()
    avisos = await avisos_de_listas.de_la_persona(db, current_user.id, [lista.id])
    return {"watchlist_id": lista.id, "relacion_id": rel.id, **avisos_de_listas.como_json(lista.id, *avisos)}


@router.put("/{relacion_id}/cantidad")
@limiter.limit("60/minute")
async def cambiar_cantidad(
    request: Request,
    relacion_id: int,
    payload: CantidadRequest,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """Cuántas unidades de ese producto de Tienda lleva el surtido de la lista
    (Ivan, 08/12/2026): con eso la pestaña suma cuánto sale la lista entera en
    Tienda Inglesa y en cada cadena, y dice dónde conviene comprarla
    (frontend/lib/precios/canasta.ts). Solo quien es dueño de la lista, y con
    la lista activa (como en la pantalla)."""
    rel, lista = await _relacion(db, relacion_id, current_user.id, solo_dueno=True)
    if lista.estado != "activa":
        raise HTTPException(status_code=400, detail="La lista está finalizada.")
    antes = rel.cantidad
    rel.cantidad = payload.cantidad
    _auditar(db, request, current_user, {"cantidad_relacion": rel.codigo, "lista": lista.id,
                                          "antes": antes, "cantidad": payload.cantidad})
    await db.commit()
    return {"watchlist_id": lista.id, "relacion_id": rel.id, "cantidad": rel.cantidad}


@router.post("/{relacion_id}/parecidos")
@limiter.limit("10/minute")
async def buscar_parecidos(
    request: Request,
    relacion_id: int,
    payload: ParecidosRequest,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """«Buscar parecido» (Ivan, 09/12/2026): en «Mi surtido», cuando a una
    cadena le falta un producto, hasta 6 de esa cadena que sirven igual (otra
    marca u otro envase), con el precio de la sucursal de referencia de la
    lista y su foto (ver app/services/parecidos.py). El elegido se guarda con
    POST /relacionados y `parecido`. Solo quien es dueño de la lista (es
    quien lo elige), con la lista activa."""
    from app.services import parecidos
    from app.services.mismo_producto import cadena_de
    from app.services.scraper.live_search import _CADENAS_TODAS

    rel, lista = await _relacion(db, relacion_id, current_user.id, solo_dueno=True)
    if lista.estado != "activa":
        raise HTTPException(status_code=400, detail="La lista está finalizada.")
    if cadena_de(payload.tienda) not in _CADENAS_TODAS:
        raise HTTPException(status_code=400, detail=f"No se puede buscar en {payload.tienda}.")
    ya_estan = {str(it.sku) for it in await _items_de(db, rel.id) if it.tienda == payload.tienda and it.sku}
    try:
        resultado = await parecidos.buscar_parecidos(
            ti_nombre=rel.ti_nombre, ti_marca=rel.ti_marca, tienda=payload.tienda,
            referencias=lista.sucursales_referencia, ya_estan=ya_estan,
        )
    except Exception as exc:
        logger.warning("relacionados: parecidos de %s en %s — %s", rel.codigo, payload.tienda, exc)
        raise HTTPException(status_code=502, detail="La cadena no contestó. Probá de nuevo en un rato.")
    _auditar(db, request, current_user, {"parecidos": rel.codigo, "tienda": payload.tienda, "termino": resultado["termino"]})
    await db.commit()
    return {"relacion_id": rel.id, "tienda": payload.tienda, **resultado}


# ── Lo que propone la base viva (app/services/relacionadas_de_la_base.py) ────

@router.get("/lista/{watchlist_id}/sugerencias")
@limiter.limit("60/minute")
async def sugerencias_de_la_base(
    request: Request,
    watchlist_id: int,
    relaciones: str = Query("", max_length=2000),
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """Lo que la base viva de productos dio por el mismo producto que el de Tienda de cada una de esas
    `relaciones` (ids separados por comas: las de la página que se ve), para que la persona lo confirme («Es el
    mismo»: POST /relacionados) o no («No es»). Sin lo que la relación ya tiene ni lo que una persona dijo que no
    es. Solo el dueño y con la lista activa (es quien lo puede sumar). Lee la base de datos una vez (las relaciones
    y sus pares) y nunca escribe; si la base viva no contesta a tiempo, sin sugerencias."""
    lista = await _lista_propia(db, watchlist_id, current_user.id)
    if not base_viva.encendida():   # BASE_VIVA=0: la base viva está apagada, no hay nada que proponer
        return {"sugerencias": {}}
    try:
        ids = list(dict.fromkeys(int(x) for x in relaciones.split(",") if x.strip()))[:de_la_base.TOPE_RELACIONES]
    except ValueError:
        raise HTTPException(status_code=422, detail="relaciones: los números de las relaciones, separados por comas.")
    if not ids or lista.estado != "activa":
        return {"sugerencias": {}}
    rels = (await db.execute(
        select(Relacion.id, Relacion.ti_sku, Relacion.ti_nombre)
        .where(Relacion.watchlist_id == lista.id, Relacion.id.in_(ids))
    )).all()
    if not rels:
        return {"sugerencias": {}}
    pares: dict[int, list[dict]] = {}
    for rid, tienda, sku, url in (await db.execute(
        select(WatchlistItem.relacion_id, WatchlistItem.tienda, WatchlistItem.sku, WatchlistItem.url)
        .where(WatchlistItem.relacion_id.in_([r.id for r in rels]))
    )).all():
        pares.setdefault(rid, []).append({"tienda": tienda, "sku": sku, "url": url})
    # De la base de datos no hace falta nada más: se suelta la conexión antes de esperar a la base viva (se pide
    # con cada página que se ve).
    await db.close()
    sugeridas = await de_la_base.sugerencias([
        {"id": r.id, "ti_sku": r.ti_sku, "ti_nombre": r.ti_nombre, "pares": pares.get(r.id, [])} for r in rels
    ])
    return {"sugerencias": {str(rid): lista_ for rid, lista_ in sugeridas.items()}}


@router.post("/{relacion_id}/no-es")
@limiter.limit("60/minute")
async def no_es_el_mismo(
    request: Request,
    relacion_id: int,
    payload: NoEsRequest,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """«No es» en una sugerencia de la base viva: queda en la base como veredicto de persona (no es el mismo que
    el de Tienda de esa relación), así no se vuelve a proponer y Buscar precios lo sabe. Si lo había dado por bueno
    Valentina, se lo dice (agentes.senal), como al sacar un par suyo. Solo el dueño, con la lista activa."""
    rel, lista = await _relacion(db, relacion_id, current_user.id, solo_dueno=True)
    if lista.estado != "activa":
        raise HTTPException(status_code=400, detail="La lista está finalizada.")
    try:
        propuesto = await de_la_base.no_es(rel.ti_sku, rel.ti_nombre, payload.producto_id)
    except Exception as exc:
        logger.warning("relacionados: «No es» de %s en %s — %s", payload.producto_id, rel.codigo, type(exc).__name__)
        raise HTTPException(status_code=502, detail="La base de productos no contestó. Probá de nuevo en un rato.")
    if propuesto is None:
        raise HTTPException(status_code=404, detail="Ese producto ya no está en la base de productos.")
    producto, veredicto = propuesto
    _auditar(db, request, current_user, {"no_es": producto.id, "relacion": rel.codigo, "lista": lista.id})
    await db.commit()
    if veredicto is not None and veredicto.quien == "ia":
        await agentes.senal("precios", "no_es_el_mismo", {
            "ti": rel.ti_nombre, "tienda": producto.cadena, "producto": producto.nombre,
            "valentina_dijo": rel_svc._lo_que_dijo(True, veredicto.por_que or None),
            "accion": "dijo «No es» a lo que propuso la base de productos",
        }, current_user.id)
    return {"relacion_id": rel.id, "producto_id": producto.id}


@router.post("/items/{item_id}/es-el-mismo")
@limiter.limit("60/minute")
async def es_el_mismo(
    request: Request,
    item_id: int,
    # La pone FastAPI; None si se llama directo (las pruebas): ahí no se le enseña nada a la base viva.
    background: BackgroundTasks = None,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """«Es el mismo» en un par «para revisar» de una relación (02/01/2027), al lado del tachito: queda confirmado
    por la persona en la lista («a mano») y en la ficha (rel_svc.confirmar_par), y en la base viva como veredicto
    de persona con el SKU (después de contestarle, como al guardar: Buscar precios lo aprende). Solo el dueño, con
    la lista activa, y solo en uno «para revisar». Devuelve la relación con sus productos, como POST /relacionados."""
    fila = (await db.execute(
        select(WatchlistItem, Relacion, Watchlist)
        .join(Relacion, Relacion.id == WatchlistItem.relacion_id)
        .join(Watchlist, Watchlist.id == Relacion.watchlist_id)
        .where(WatchlistItem.id == item_id, Watchlist.user_id == current_user.id)
    )).first()
    if not fila:
        raise HTTPException(status_code=404, detail="Ese producto no está en tus relaciones.")
    item, rel, lista = fila
    if lista.estado != "activa":
        raise HTTPException(status_code=400, detail="La lista está finalizada.")
    if not rel_svc.se_puede_confirmar(item):
        raise HTTPException(status_code=400, detail="Ese producto ya no está para revisar.")
    await rel_svc.confirmar_par(db, rel.ti_sku, item)
    confirmado = {"tienda": item.tienda, "sku": item.sku, "url": item.url, "nombre": item.nombre,
                  "precio": item.precio_actual, "precio_lista": item.precio_lista, "moneda": item.moneda,
                  "barcode": item.barcode, "imagen": item.imagen}
    _auditar(db, request, current_user, {"es_el_mismo": item.id, "relacion": rel.codigo, "lista": lista.id})
    await db.commit()
    respuesta = await _respuesta(db, rel)
    # Con BASE_VIVA=0 (el interruptor de la base viva), nada.
    if background is not None and base_viva.encendida():
        background.add_task(de_la_base.aprender_de_lo_guardado, rel.ti_sku, rel.ti_nombre, [confirmado])
    return {"watchlist_id": lista.id, "lista_nombre": lista.nombre, **respuesta}


@router.delete("/{relacion_id}", status_code=204)
async def borrar(
    request: Request,
    relacion_id: int,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """Borra la relación y sus productos de las otras cadenas (con su
    historial)."""
    rel, lista = await _relacion(db, relacion_id, current_user.id, solo_dueno=True)
    for it in await _items_de(db, rel.id):
        await db.delete(it)
    codigo = rel.codigo
    await db.delete(rel)
    _auditar(db, request, current_user, {"borrar_relacion": codigo, "lista": lista.id})
    await db.commit()


# ── El precio en otra sucursal (en vivo) ─────────────────────────────────────

@router.get("/sucursales")
async def sucursales(
    tienda: str = Query(min_length=1, max_length=50),
    current_user: User = Depends(require_permission(PERMISO)),
):
    """Las sucursales de una cadena para el selector (vacío si la cadena
    tiene un solo precio para todo el país)."""
    from app.services import precio_por_sucursal as pps

    return {"tienda": tienda, "sucursales": await asyncio.to_thread(pps.sucursales_de, tienda)}


@router.put("/lista/{watchlist_id}/sucursal-referencia")
@limiter.limit("6/minute")
async def cambiar_sucursal_referencia(
    request: Request,
    watchlist_id: int,
    payload: SucursalReferenciaRequest,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """La sucursal de referencia de una cadena en esta lista (Ivan,
    03/12/2026: la fija de Montevideo se puede cambiar). Todos los productos
    de esa cadena pasan a la nueva con su precio, sin aviso ni «antes»; el
    que no está cargado ahí queda sin precio. Solo quien es dueño de la lista."""
    from app.services import precio_por_sucursal as pps

    lista = await _lista_propia(db, watchlist_id, current_user.id)
    if lista.estado != "activa":
        raise HTTPException(status_code=400, detail="La lista está finalizada.")
    if payload.sucursal_id not in {s["id"] for s in pps.sucursales_de(payload.tienda)}:
        raise HTTPException(status_code=400, detail=f"{payload.sucursal_id} no es una sucursal de {payload.tienda}.")
    lista_id = lista.id  # después del rollback, la lista ya no se puede leer
    try:
        cambio = await rel_svc.cambiar_sucursal_referencia(db, lista, payload.tienda, payload.sucursal_id)
    except Exception as exc:
        await db.rollback()
        logger.warning("relacionados: cambiar la sucursal de %s en la lista %s — %s", payload.tienda, lista_id, exc)
        raise HTTPException(status_code=502, detail="La cadena no contestó y no cambié nada. Probá de nuevo en un rato.")
    _auditar(db, request, current_user, {"sucursal_referencia": lista.id, "tienda": payload.tienda,
                                          "sucursal": payload.sucursal_id, "movidos": cambio["movidos"]})
    await db.commit()
    return {**cambio, "watchlist_id": lista.id, "sucursales_referencia": pps.referencias_de(lista.sucursales_referencia)}


@router.get("/items/{item_id}/sucursales")
@limiter.limit("20/minute")
async def sucursales_del_producto(
    request: Request,
    item_id: int,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """Las sucursales donde está cargado ese producto relacionado, con su
    precio, para el selector de la tarjeta (mirar, sin guardar)."""
    from app.services import precio_por_sucursal as pps

    it = await db.get(WatchlistItem, item_id)
    if it is None or it.relacion_id is None:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    await _relacion(db, it.relacion_id, current_user.id, solo_dueno=False)
    try:
        sucursales = await asyncio.wait_for(asyncio.to_thread(
            pps.disponibles, tienda=it.tienda, sku=str(it.sku or ""), nombre=it.nombre,
            termino=it.termino_busqueda or it.nombre, moneda=it.moneda or "UYU",
        ), timeout=40)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.warning("relacionados: sucursales de %s — %s", it.id, exc)
        raise HTTPException(status_code=502, detail="La cadena no contestó. Probá de nuevo en un rato.")
    return {"item_id": it.id, "referencia": it.sucursal_id, "sucursales": sucursales}


@router.get("/items/{item_id}/sucursal/{sucursal_id}")
@limiter.limit("30/minute")
async def precio_en_sucursal(
    request: Request,
    item_id: int,
    sucursal_id: str,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """El precio de un producto relacionado en la sucursal elegida, pedido
    en vivo a la cadena (con 10 minutos de caché; no se guarda en la base).
    `esta: false` si en esa sucursal no lo venden."""
    from app.services import precio_por_sucursal as pps

    it = await db.get(WatchlistItem, item_id)
    if it is None or it.relacion_id is None:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    await _relacion(db, it.relacion_id, current_user.id, solo_dueno=False)
    try:
        valor = await asyncio.wait_for(asyncio.to_thread(
            pps.precio_en_sucursal, tienda=it.tienda, sku=str(it.sku or ""), nombre=it.nombre,
            termino=it.termino_busqueda or it.nombre, sucursal_id=sucursal_id[:50], moneda=it.moneda or "UYU",
        ), timeout=25)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.warning("relacionados: precio de %s en %s — %s", it.id, sucursal_id, exc)
        raise HTTPException(status_code=502, detail="La cadena no contestó. Probá de nuevo en un rato.")
    nombre = next((s["nombre"] for s in pps.sucursales_de(it.tienda) if s["id"] == sucursal_id), sucursal_id)
    return {"item_id": it.id, "sucursal_id": sucursal_id, "sucursal_nombre": nombre, "esta": valor is not None,
            **({k: valor[k] for k in ("precio", "precio_lista", "moneda")} if valor else {})}


# ── «Mi surtido» en una zona ─────────────────────────────────────────────────

@router.get("/lista/{watchlist_id}/zona/{zona}")
@limiter.limit("12/minute")
async def surtido_en_zona(
    request: Request,
    watchlist_id: int,
    zona: str,
    current_user: User = Depends(require_permission(PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """Los productos de Disco, Devoto y Géant de la lista en su sucursal
    cercana a la zona (Ivan, 09/12/2026: «Centro» o «Carrasco» en «¿Dónde
    conviene comprar esta lista?»), con el precio de cada uno ahí. Todo el
    surtido sale en un pedido a GDU (ver app/services/surtido_por_zona.py);
    no se guarda nada. La suma y el orden los hace el panel."""
    from app.services import surtido_por_zona as spz

    if zona not in spz.ZONAS:
        raise HTTPException(status_code=404, detail="Esa zona no existe.")
    lista = await _lista_que_ve(db, watchlist_id, current_user.id)
    filas = (await db.execute(
        select(WatchlistItem.id, WatchlistItem.relacion_id, WatchlistItem.tienda, WatchlistItem.sku, WatchlistItem.moneda)
        .where(WatchlistItem.watchlist_id == lista.id, WatchlistItem.relacion_id.is_not(None),
               WatchlistItem.tienda.in_(spz.MIEMBROS_DE_GDU))
    )).all()
    items = [{"id": f.id, "relacion_id": f.relacion_id, "tienda": f.tienda, "sku": f.sku, "moneda": f.moneda}
             for f in filas]
    if len({str(it["sku"] or "").strip() for it in items}) > spz.TOPE_PRODUCTOS:
        raise HTTPException(status_code=400, detail=(
            f"La lista tiene más de {spz.TOPE_PRODUCTOS} productos de Disco, Devoto y Géant: "
            "es muy grande para calcularla por zona."))
    try:
        resultado = await asyncio.wait_for(asyncio.to_thread(spz.surtido_en_zona, zona, items), timeout=40)
    except Exception as exc:
        logger.warning("relacionados: la lista %s en la zona %s — %s", lista.id, zona, exc)
        raise HTTPException(status_code=502, detail="Disco, Devoto y Géant no contestaron. Probá de nuevo en un rato.")
    return {"watchlist_id": lista.id, **resultado}
