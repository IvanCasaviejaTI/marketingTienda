"""Rutas /facturacion — dashboard de presupuesto/canjes y el flujo de subir
una factura (PDF o foto), dejar que Valentina la lea, y revisar/confirmar antes
de que se guarde (ver app/services/facturacion/). Desde el 30/12/2026 también:
cargar un gasto sin factura y anular un movimiento (o deshacer la anulación)."""
import logging
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import client_ip, require_permission
from app.core.rate_limit import limiter
from app.core.uploads import read_limited
from app.models.audit_log import AuditLog
from app.models.facturacion_cuenta import FacturacionCuenta
from app.models.facturacion_documento import FacturacionDocumento
from app.models.facturacion_movimiento import FacturacionMovimiento
from app.models.user import User
from app.services import agentes, almacen
from app.services.ai_usage_service import resumir_usage
from app.services.facturacion import cuentas as cuentas_service
from app.services.facturacion import documentos as documentos_service
from app.services.facturacion import chat_finanzas

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/facturacion", tags=["facturacion"])


# Los ids son integer de Postgres: uno más grande ni se puede buscar (la base contestaba 500, H-190).
_ID_MAXIMO = 2_147_483_647


def _id_valido(valor: int) -> bool:
    return 1 <= valor <= _ID_MAXIMO


async def _get_documento_or_404(db: AsyncSession, documento_id: int) -> FacturacionDocumento:
    documento = await db.get(FacturacionDocumento, documento_id) if _id_valido(documento_id) else None
    if documento is None:
        raise HTTPException(status_code=404, detail="No se encontró ese documento")
    return documento


async def _get_cuenta_or_404(db: AsyncSession, cuenta_id: int) -> FacturacionCuenta:
    cuenta = await db.get(FacturacionCuenta, cuenta_id) if _id_valido(cuenta_id) else None
    if cuenta is None:
        raise HTTPException(status_code=404, detail="No se encontró esa cuenta")
    return cuenta


async def _get_movimiento_para_cambiar(db: AsyncSession, movimiento_id: int) -> FacturacionMovimiento:
    """El movimiento, trabado hasta el commit (FOR UPDATE): si dos personas lo anulan a la vez, la segunda ve
    que ya está anulado en vez de pisar el motivo de la primera."""
    movimiento = (await db.get(FacturacionMovimiento, movimiento_id, with_for_update=True)
                  if _id_valido(movimiento_id) else None)
    if movimiento is None:
        raise HTTPException(status_code=404, detail="No se encontró ese movimiento")
    return movimiento


async def _cuenta_activa_o_422(db: AsyncSession, cuenta_id: int) -> FacturacionCuenta:
    # Se valida acá y no con un field_validator: el 422 de pydantic llega como
    # lista y el modal lo muestra ilegible; este llega como una frase. Si algún
    # día hay una ruta para editar un movimiento o un canje, validar solo si la
    # cuenta o la moneda cambiaron: lo que ya está guardado no se revalida
    # (regla de la reunión del 23/12/2026, H-187).
    cuenta = await _get_cuenta_or_404(db, cuenta_id)  # 404 claro en vez de un IntegrityError de la FK
    if not cuenta.activa:
        raise HTTPException(status_code=422, detail="Esa cuenta está desactivada: elegí una cuenta activa")
    return cuenta


def _moneda_o_422(moneda: str | None) -> str:
    try:
        return documentos_service.moneda_valida(moneda)
    except ValueError:
        raise HTTPException(status_code=422, detail="La moneda tiene que ser UYU (pesos) o USD (dólares)")


@router.get("/cuentas")
async def listar_cuentas(
    incluir_inactivas: bool = Query(False),
    _: User = Depends(require_permission("facturacion.view")),
    db: AsyncSession = Depends(get_db),
):
    cuentas = await cuentas_service.listar_cuentas(db, incluir_inactivas)
    return [cuentas_service.cuenta_to_dict(c) for c in cuentas]


class CrearCuentaRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)


async def _nombre_de_cuenta(db: AsyncSession, nombre: str, excepto_id: int | None = None) -> str:
    """El nombre limpio, o la frase de por qué no sirve: en blanco o con un carácter que la base no guarda (422),
    o igual a otra cuenta salvo mayúsculas y tildes (400, como el de la base). H-188 y H-190."""
    try:
        limpio = cuentas_service.limpiar_nombre(nombre)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    igual = await cuentas_service.cuenta_con_el_mismo_nombre(db, limpio, excepto_id)
    if igual is not None:
        raise HTTPException(status_code=400, detail=cuentas_service.ya_existe(igual))
    return limpio


@router.post("/cuentas")
async def crear_cuenta(
    payload: CrearCuentaRequest,
    _: User = Depends(require_permission("facturacion.manage")),
    db: AsyncSession = Depends(get_db),
):
    nombre = await _nombre_de_cuenta(db, payload.nombre)
    try:
        cuenta = await cuentas_service.crear_cuenta(db, nombre)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Ya existe una cuenta con ese nombre")
    return cuentas_service.cuenta_to_dict(cuenta)


class EditarCuentaRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    # false = "eliminar" (soft-delete, ver FacturacionCuenta) -- nunca se
    # borra la fila, los movimientos/canjes ya cargados conservan su cuenta.
    activa: bool | None = None


@router.patch("/cuentas/{cuenta_id}")
async def editar_cuenta(
    cuenta_id: int,
    payload: EditarCuentaRequest,
    _: User = Depends(require_permission("facturacion.manage")),
    db: AsyncSession = Depends(get_db),
):
    cuenta = await _get_cuenta_or_404(db, cuenta_id)
    nombre = None if payload.nombre is None else await _nombre_de_cuenta(db, payload.nombre, excepto_id=cuenta.id)
    try:
        cuentas_service.editar_cuenta(cuenta, nombre, payload.activa)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Ya existe una cuenta con ese nombre")
    await db.refresh(cuenta)
    return cuentas_service.cuenta_to_dict(cuenta)


_MAX_ARCHIVOS_POR_CARGA = 10  # tope conservador -- todo el lote corre dentro
# de una sola request HTTP (sin cola de jobs, ver docstring del router), y
# aunque las llamadas a Claude van en paralelo, un tope evita que alguien
# mande 30 PDFs (o fotos) de una y la request se cuelgue esperando o pegue timeout.


@router.post("/documentos/upload")
@limiter.limit("5/minute")
async def upload_documentos(
    request: Request,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(require_permission("facturacion.upload")),
    db: AsyncSession = Depends(get_db),
):
    if not files:
        raise HTTPException(status_code=400, detail="No se recibió ningún archivo")
    if len(files) > _MAX_ARCHIVOS_POR_CARGA:
        raise HTTPException(status_code=400, detail=f"Máximo {_MAX_ARCHIVOS_POR_CARGA} archivos por carga")

    archivos: list[tuple[str, str, bytes]] = []
    for file in files:
        file_bytes = await read_limited(file, "La factura")
        # Un PDF o una foto (JPG, PNG o WEBP, 30/12/2026). Se mira la extensión
        # y el contenido, y no lo que dice el navegador: un «PDF» que en
        # realidad es una página web se abría como tal desde la API (revisión
        # de seguridad, 03/12/2026). Uno que no sirve frena la carga entera,
        # antes de gastar una lectura de Valentina.
        try:
            filename, content_type = documentos_service.archivo_de_factura(file.filename, file_bytes)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        archivos.append((filename, content_type, file_bytes))

    documentos = await documentos_service.crear_documentos_y_extraer(db, archivos, current_user.id)
    await db.commit()
    for documento in documentos:
        await db.refresh(documento)
    return [documentos_service.documento_to_dict(d) for d in documentos]


@router.get("/documentos/{documento_id}")
async def get_documento(
    documento_id: int,
    _: User = Depends(require_permission("facturacion.upload")),
    db: AsyncSession = Depends(get_db),
):
    documento = await _get_documento_or_404(db, documento_id)
    return documentos_service.documento_to_dict(documento)


# El archivo de la factura, PDF o foto, con el tipo con que se guardó (ver tipo_para_servir). «/pdf» es el nombre
# de antes: lo sigue usando el front publicado hasta que salga este cambio.
@router.get("/documentos/{documento_id}/archivo")
@router.get("/documentos/{documento_id}/pdf")
async def get_documento_archivo(
    documento_id: int,
    _: User = Depends(require_permission("facturacion.upload")),
    db: AsyncSession = Depends(get_db),
):
    documento = await _get_documento_or_404(db, documento_id)
    # «nosniff» lo pone para toda respuesta security_headers (app/main.py): el navegador no adivina otro tipo.
    # El archivo está en el Drive (la columna guarda la referencia) o, si es de antes, en la base: almacen.leer.
    contenido = await almacen.leer_para_servir(documento.file_bytes)
    return Response(content=contenido, media_type=documentos_service.tipo_para_servir(documento))


class ConfirmarDocumentoRequest(BaseModel):
    tipo: str = Field(description="movimiento | canje")
    tipo_movimiento: str = Field(default="salida", description="entrada | salida — solo aplica si tipo=movimiento")
    monto: float
    moneda: str = "UYU"
    concepto: str = Field(min_length=1, max_length=300)
    proveedor_marca: str | None = None
    numero_factura: str | None = None
    fecha: date
    cuenta_id: int
    estado: str | None = Field(default=None, description="pendiente | activo | cerrado — solo canje")
    vigencia_desde: date | None = None
    vigencia_hasta: date | None = None

    @field_validator("tipo")
    @classmethod
    def _validar_tipo(cls, v: str) -> str:
        if v not in ("movimiento", "canje"):
            raise ValueError("tipo debe ser 'movimiento' o 'canje'")
        return v

    @field_validator("tipo_movimiento")
    @classmethod
    def _validar_tipo_movimiento(cls, v: str) -> str:
        if v not in ("entrada", "salida"):
            raise ValueError("tipo_movimiento debe ser 'entrada' o 'salida'")
        return v


@router.post("/documentos/{documento_id}/confirmar")
async def confirmar_documento(
    documento_id: int,
    payload: ConfirmarDocumentoRequest,
    current_user: User = Depends(require_permission("facturacion.upload")),
    db: AsyncSession = Depends(get_db),
):
    documento = await _get_documento_or_404(db, documento_id)
    await _cuenta_activa_o_422(db, payload.cuenta_id)
    datos = payload.model_dump()
    datos["moneda"] = _moneda_o_422(payload.moneda)
    # Un monto negativo o en cero, un texto más largo que su columna, un estado inventado: H-187 y H-190.
    problema = documentos_service.problema_para_confirmar(payload.tipo, datos)
    if problema:
        raise HTTPException(status_code=422, detail=problema)
    try:
        registro = documentos_service.confirmar_documento(
            db, documento, payload.tipo, datos, current_user.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    # Lo que la persona corrigió de lo que leyó Valentina, para que lo revise en su rutina.
    corregidos = documentos_service.campos_corregidos(documento.extraction_raw, datos)
    confianza = (documento.extraction_raw or {}).get("confianza")
    await db.commit()
    if corregidos:
        await agentes.senal("finanzas", "factura_corregida",
                            {"documento_id": documento_id, "confianza": confianza, "campos": corregidos},
                            current_user.id)
    return {"tipo": payload.tipo, "id": registro.id}


@router.post("/documentos/{documento_id}/descartar")
async def descartar_documento(
    documento_id: int,
    _: User = Depends(require_permission("facturacion.upload")),
    db: AsyncSession = Depends(get_db),
):
    documento = await _get_documento_or_404(db, documento_id)
    try:
        documentos_service.descartar_documento(documento)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    return {"status": documento.status}


class GastoSinFacturaRequest(BaseModel):
    """«Cargar un gasto sin factura» (Ivan, 30/12/2026): lo mismo que se revisa al confirmar una factura, sin
    archivo. Siempre una salida (es un gasto); queda marcado «sin comprobante»."""
    cuenta_id: int
    monto: float
    moneda: str = "UYU"
    fecha: date
    proveedor_marca: str | None = None
    concepto: str = Field(min_length=1, max_length=300)


@router.post("/movimientos")
@limiter.limit("30/minute")
async def cargar_gasto_sin_factura(
    request: Request,
    payload: GastoSinFacturaRequest,
    current_user: User = Depends(require_permission("facturacion.upload")),
    db: AsyncSession = Depends(get_db),
):
    # Las mismas validaciones que al confirmar una factura (H-187 y H-190), con las mismas frases.
    await _cuenta_activa_o_422(db, payload.cuenta_id)
    datos = payload.model_dump()
    datos["moneda"] = _moneda_o_422(payload.moneda)
    problema = documentos_service.problema_para_confirmar("movimiento", datos)
    if problema:
        raise HTTPException(status_code=422, detail=problema)
    gasto = documentos_service.crear_gasto_sin_factura(db, datos, current_user.id)
    await db.flush()
    # Sin factura no hay papel que lo respalde: queda anotado quién lo cargó (como un movimiento anulado).
    db.add(AuditLog(
        user_id=current_user.id, action="facturacion.gasto_sin_factura", resource="facturacion_movimiento",
        resource_id=str(gasto.id), ip_address=client_ip(request),
        details={"monto": float(gasto.monto), "moneda": gasto.moneda, "cuenta_id": gasto.cuenta_id,
                 "fecha": gasto.fecha.isoformat(), "proveedor": gasto.proveedor_marca, "concepto": gasto.concepto},
    ))
    await db.commit()
    await db.refresh(gasto)
    return documentos_service.movimiento_a_dict(gasto)


class AnularMovimientoRequest(BaseModel):
    # Sin largo en pydantic: el que sobra lo dice motivo_valido en una frase (el 422 de pydantic llega como lista).
    motivo: str | None = None


def _quien(usuario: User) -> str:
    return usuario.full_name or usuario.email


# Anular un movimiento confirmado (Ivan, 30/12/2026): quien administra Finanzas (facturacion.manage, el permiso
# de Cuentas). No se borra: sigue en la lista, tachado, con quién, cuándo y por qué; deja de sumar al presupuesto;
# y queda en audit_logs. Se puede deshacer. Notas de crédito, no en esta etapa.
@router.post("/movimientos/{movimiento_id}/anular")
async def anular_movimiento(
    request: Request,
    movimiento_id: int,
    payload: AnularMovimientoRequest,
    current_user: User = Depends(require_permission("facturacion.manage")),
    db: AsyncSession = Depends(get_db),
):
    try:
        motivo = documentos_service.motivo_valido(payload.motivo)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    movimiento = await _get_movimiento_para_cambiar(db, movimiento_id)
    try:
        documentos_service.anular_movimiento(movimiento, motivo, current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    db.add(AuditLog(
        user_id=current_user.id, action="facturacion.anular", resource="facturacion_movimiento",
        resource_id=str(movimiento.id), ip_address=client_ip(request),
        details={"motivo": motivo, "tipo": movimiento.tipo, "monto": float(movimiento.monto),
                 "moneda": movimiento.moneda, "cuenta_id": movimiento.cuenta_id, "concepto": movimiento.concepto,
                 "proveedor": movimiento.proveedor_marca, "fecha": movimiento.fecha.isoformat(),
                 "documento_id": movimiento.documento_id},
    ))
    await db.commit()
    return documentos_service.movimiento_a_dict(movimiento, {current_user.id: _quien(current_user)})


@router.post("/movimientos/{movimiento_id}/deshacer-anulacion")
async def deshacer_anulacion(
    request: Request,
    movimiento_id: int,
    current_user: User = Depends(require_permission("facturacion.manage")),
    db: AsyncSession = Depends(get_db),
):
    movimiento = await _get_movimiento_para_cambiar(db, movimiento_id)
    try:
        antes = documentos_service.deshacer_anulacion(movimiento)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    db.add(AuditLog(
        user_id=current_user.id, action="facturacion.deshacer_anulacion", resource="facturacion_movimiento",
        resource_id=str(movimiento.id), ip_address=client_ip(request),
        details={**antes, "tipo": movimiento.tipo, "monto": float(movimiento.monto), "moneda": movimiento.moneda,
                 "cuenta_id": movimiento.cuenta_id, "concepto": movimiento.concepto},
    ))
    await db.commit()
    return documentos_service.movimiento_a_dict(movimiento)


@router.get("/dashboard")
async def dashboard(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=_ID_MAXIMO),
    presupuesto_cuenta_id: int | None = Query(None, ge=1, le=_ID_MAXIMO),
    canjes_cuenta_id: int | None = Query(None, ge=1, le=_ID_MAXIMO),
    _: User = Depends(require_permission("facturacion.view")),
    db: AsyncSession = Depends(get_db),
):
    return await documentos_service.obtener_dashboard(
        db, limit, offset, presupuesto_cuenta_id, canjes_cuenta_id,
    )


class HistorialDelChatItem(BaseModel):
    role: str
    content: str


class ChatFinanzasRequest(BaseModel):
    mensaje: str = Field(min_length=1, max_length=2000)
    contexto: str | None = None
    historial: list[HistorialDelChatItem] = []


# Lo que puede hablar cada persona por día con Valentina en Cuentas (su clave propia,
# chat_finanzas.FEATURES), como Ramiro en RRSS y Valentina en Clientes VIP: cuenta
# los pedidos a la IA (una pregunta usa de 1 a 4). El dashboard sigue como estaba.
VALENTINA_EN_CUENTAS_POR_DIA = 80


# El chat de Valentina en Finanzas (el alias viejo «/dogti/consultar» se borró
# el 22/12/2026: el front publicado usa este desde el 21/12). Está en el dashboard y en Cuentas (contexto «cuentas», 15/12/2026): ahí no
# hace falta el resumen del dashboard, lee las cuentas (ver chat_finanzas.py),
# y además de ai.finanzas pide poder ver las cuentas (PERMISOS_CUENTAS).
@router.post("/chat/consultar")
@limiter.limit("15/minute")
async def chat_consultar(
    request: Request,
    payload: ChatFinanzasRequest,
    current_user: User = Depends(require_permission("ai.finanzas")),
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, time as hora  # noqa: PLC0415

    from app.core.alcance import URUGUAY, hoy_en_uruguay  # noqa: PLC0415
    from app.services.ai_usage_service import usos_de_hoy  # noqa: PLC0415

    if payload.contexto == "cuentas":
        if not chat_finanzas.puede_ver_cuentas(current_user):
            raise HTTPException(status_code=403,
                                detail=f"Permiso requerido: {' o '.join(chat_finanzas.PERMISOS_CUENTAS)}")
        desde = datetime.combine(hoy_en_uruguay(), hora.min, tzinfo=URUGUAY)
        if await usos_de_hoy(db, current_user.id, chat_finanzas.feature("cuentas"), desde) >= VALENTINA_EN_CUENTAS_POR_DIA:
            raise HTTPException(status_code=429, detail="Por hoy ya hablamos un montón. Mañana seguimos.")
    try:
        resumen = (None if payload.contexto == "cuentas"
                   else await documentos_service.obtener_dashboard(db, limit=1, offset=0))
        result = await chat_finanzas.consultar(
            payload.mensaje,
            [h.model_dump() for h in payload.historial],
            payload.contexto,
            db,
            current_user.id,
            resumen_dashboard=resumen,
            usuario=current_user,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        logger.error("chat_consultar: error — %s", exc, exc_info=True)
        raise HTTPException(status_code=502, detail="No pude procesar tu consulta en este momento")

    await db.commit()
    return {"respuesta": result["respuesta"], "usage": resumir_usage(result["usage_items"])}
