"""packaging.py — los pedidos de Packaging (0103) y, desde la 0132 (29/12/2026), sus archivos y las entregas de
cada área.

  GET    /packaging/solicitudes                    — el tablero (packaging.tablero.view)
  GET    /packaging/usuarios                       — a quién se puede asignar (packaging.tablero.manage)
  POST   /packaging/solicitudes                    — pedir (packaging.pedido.create)
  PATCH  /packaging/solicitudes/{id}               — mover, asignar y editar (packaging.tablero.manage)
  DELETE /packaging/solicitudes/{id}               — borrar el pedido con sus entregas y archivos (packaging.tablero.manage)
  GET    /packaging/solicitudes/{id}/ficha         — los archivos del pedido y las entregas que ve quien mira
  POST   /packaging/solicitudes/{id}/archivos      — adjuntar al troquel o a los legales (multipart)
  DELETE /packaging/archivos/{id}                  — sacar un archivo del pedido
  GET    /packaging/archivos/{id}/enlace           — el link firmado para bajarlo (dura 10 minutos)
  GET    /packaging/descarga?t=                    — bajar con ese link, si el archivo está en el Drive (31/12/2026)
  POST   /packaging/solicitudes/{id}/entregas      — un área entrega (o quien coordina comenta): texto y/o archivos (multipart)
  POST   /packaging/entregas/{id}/revision         — quien coordina aprueba o rechaza la entrega de un área, con un motivo
  GET    /packaging/manuales                       — qué manuales de marca hay cargados (todo Packaging)
  GET    /packaging/manuales/{tipo}/enlace         — el link firmado para abrir uno (todo Packaging, 10 minutos)
  PUT    /packaging/manuales/{tipo}                — subirlo o reemplazarlo, en PDF (packaging.tablero.manage)

Pedido de quien coordina Packaging (29/12/2026, reenviado por Ivan):

- La marca va aparte del producto, en texto libre («TI», «VDS»…), y el manual premium es solo de Tienda Inglesa.
- «Ajustar legales» arranca en Legales, no en Diseño (ETAPA_INICIAL en app/services/packaging_archivos.py). Los
  pedidos que ya estaban no se mueven solos.
- Se pueden adjuntar archivos al troquel y a la información legal, sin que sean obligatorios. Los ve todo el que
  entra al tablero.
- Cada área sube sus entregas (archivos y comentarios) en la ficha del pedido. Hasta que quien coordina
  (packaging.tablero.manage) la aprueba, la ven solo quien la subió y quien coordina; aprobada, todos los que
  entran al tablero.

Ivan (31/12/2026): «en vez de entregar sería comentar» y «si yo en el comentario pido cambios, ¿por qué me aparece
como aprobado?». Lo que manda quien coordina es un comentario, no una entrega: no se aprueba ni aprueba nada, lo ven
todos los del tablero y les avisa a los del pedido en la campanita (app/services/packaging_comentarios.py).

Los archivos van al Drive del Escuadrón desde el 31/12/2026 (antes, al Storage de Supabase), no a la base: ver
app/services/packaging_archivos.py.
"""
import asyncio
from datetime import datetime, timezone
from typing import Literal, get_args
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.database import get_db
from app.core.deps import client_ip, require_any_permission, require_permission
from app.core.externos import puede_tener
from app.core.rate_limit import limiter
from app.models.audit_log import AuditLog
from app.models.notificacion import Notificacion
from app.models.packaging import PackagingArchivo, PackagingEntrega, PackagingSolicitud
from app.models.user import User
from app.services import packaging_archivos as archivos_svc
from app.services import packaging_comentarios as comentarios

router = APIRouter(prefix="/packaging", tags=["packaging"])

PERMISO_VER_PEDIDO = "packaging.pedido.view"
PERMISO_VER_TABLERO = "packaging.tablero.view"
PERMISO_CREAR = "packaging.pedido.create"
PERMISO_GESTIONAR = "packaging.tablero.manage"
# Quien entra a cualquier pantalla de Packaging (Pedido o Tablero): ve y abre los manuales de marca.
PERMISOS_DE_PACKAGING = (PERMISO_VER_PEDIDO, PERMISO_VER_TABLERO, PERMISO_CREAR, PERMISO_GESTIONAR)

PackagingEstado = Literal[
    "diseno", "legales", "mia", "pendiente_validacion", "a_proveedor", "ings", "finalizados"
]
TipoTrabajo = Literal["ajustar_legales", "ajustar_diseno", "hacer_de_cero", "otros"]
TipoManual = Literal["basico", "premium"]
ESTADOS = set(get_args(PackagingEstado))

_PREMIUM_SOLO_TI = "El manual premium es solo de Tienda Inglesa (TI). Elegí el manual básico."


class SolicitudNueva(BaseModel):
    model_config = ConfigDict(extra="forbid")

    marca: str = Field(min_length=1, max_length=80)
    producto: str = Field(min_length=1, max_length=180)
    tipo_trabajo: TipoTrabajo
    detalle_trabajo: str | None = Field(default=None, max_length=3000)
    troquel: str | None = Field(default=None, max_length=3000)
    legales: str | None = Field(default=None, max_length=5000)
    tiene_octogonos: bool = False
    cantidad_octogonos: int | None = Field(default=None, ge=1)
    codigo_ean: str | None = Field(default=None, max_length=32)
    referencias: str | None = Field(default=None, max_length=5000)
    manual: TipoManual

    @field_validator("marca", mode="before")
    @classmethod
    def marca_no_vacia(cls, value):
        # Los pedidos de antes de la 0132 no tienen marca: al editarlos se pide.
        limpio = value.strip() if isinstance(value, str) else ""
        if not limpio:
            raise ValueError("Escribí la marca (por ejemplo, TI o VDS).")
        return limpio

    @field_validator("producto")
    @classmethod
    def producto_no_vacio(cls, value: str) -> str:
        limpio = value.strip()
        if not limpio:
            raise ValueError("Escribí el producto.")
        return limpio

    @model_validator(mode="after")
    def validar_octogonos(self):
        if self.tiene_octogonos and self.cantidad_octogonos is None:
            raise ValueError("Indicá cuántos octógonos tiene el producto.")
        if not self.tiene_octogonos and self.cantidad_octogonos is not None:
            raise ValueError("No indiques octógonos si el producto no tiene.")
        if self.tipo_trabajo == "otros" and not (self.detalle_trabajo or "").strip():
            raise ValueError("Describí el otro tipo de trabajo.")
        if self.manual == "premium" and not archivos_svc.es_tienda_inglesa(self.marca):
            raise ValueError(_PREMIUM_SOLO_TI)
        return self


class ActualizarSolicitud(BaseModel):
    model_config = ConfigDict(extra="forbid")

    marca: str | None = Field(default=None, max_length=80)
    producto: str | None = Field(default=None, max_length=180)
    tipo_trabajo: TipoTrabajo | None = None
    detalle_trabajo: str | None = Field(default=None, max_length=3000)
    troquel: str | None = Field(default=None, max_length=3000)
    legales: str | None = Field(default=None, max_length=5000)
    tiene_octogonos: bool | None = None
    cantidad_octogonos: int | None = Field(default=None, ge=1)
    codigo_ean: str | None = Field(default=None, max_length=32)
    referencias: str | None = Field(default=None, max_length=5000)
    manual: TipoManual | None = None
    estado: PackagingEstado | None = None
    asignado_a_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def requiere_un_cambio(self):
        if not self.model_fields_set:
            raise ValueError("Indicá qué dato querés actualizar.")
        if "estado" in self.model_fields_set and self.estado is None:
            raise ValueError("El estado no puede quedar vacío.")
        return self


class RevisionDeEntrega(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estado: Literal["aprobada", "rechazada"]
    motivo: str | None = Field(default=None, max_length=3000)

    @model_validator(mode="after")
    def rechazo_con_motivo(self):
        self.motivo = (self.motivo or "").strip() or None
        if self.estado == "rechazada" and not self.motivo:
            raise ValueError("Contá por qué la rechazás: se lo vamos a mostrar a quien la subió.")
        if self.estado == "aprobada":
            self.motivo = None
        return self


def _mensaje_de(exc: ValidationError) -> str:
    """Lo que está mal, dicho para la persona («Escribí la marca…»). Antes iba la lista de errores de pydantic tal
    cual: traía el ValueError adentro, no se podía pasar a JSON y salía un 500 en vez del 422."""
    mensajes: list[str] = []
    for error in exc.errors():
        mensaje = str(error.get("msg") or "").removeprefix("Value error, ").strip()
        if mensaje and mensaje not in mensajes:
            mensajes.append(mensaje)
    return " ".join(mensajes) or "Revisá los datos del pedido."


def _iso(fecha: datetime | None) -> str | None:
    return fecha.isoformat() if fecha else None


def _fila(solicitud: PackagingSolicitud, creador: str | None, asignado: str | None, pendientes: int = 0) -> dict:
    return {
        "id": solicitud.id,
        "marca": solicitud.marca,
        "producto": solicitud.producto,
        "tipo_trabajo": solicitud.tipo_trabajo,
        "detalle_trabajo": solicitud.detalle_trabajo,
        "troquel": solicitud.troquel,
        "legales": solicitud.legales,
        "tiene_octogonos": solicitud.tiene_octogonos,
        "cantidad_octogonos": solicitud.cantidad_octogonos,
        "codigo_ean": solicitud.codigo_ean,
        "referencias": solicitud.referencias,
        "manual": solicitud.manual,
        "estado": solicitud.estado,
        "asignado_a_id": solicitud.asignado_a_id,
        "asignado_a": asignado,
        "creado_por_id": solicitud.creado_por_id,
        "creado_por": creador,
        # Las entregas que esperan que quien coordina las apruebe (solo se cuentan para quien coordina).
        "entregas_pendientes": pendientes,
        "created_at": _iso(solicitud.created_at),
        "updated_at": _iso(solicitud.updated_at),
    }


async def _pendientes(db: AsyncSession, solicitud_id: int | None = None) -> dict[int, int]:
    """Cuántas entregas esperan aprobación, por pedido."""
    consulta = (
        select(PackagingEntrega.solicitud_id, func.count())
        .where(PackagingEntrega.estado == "pendiente")
        .group_by(PackagingEntrega.solicitud_id)
    )
    if solicitud_id is not None:
        consulta = consulta.where(PackagingEntrega.solicitud_id == solicitud_id)
    return {sid: n for sid, n in (await db.execute(consulta)).all()}


async def _con_nombres(db: AsyncSession, solicitud: PackagingSolicitud, *, coordina: bool = False) -> dict:
    creador = await db.get(User, solicitud.creado_por_id) if solicitud.creado_por_id else None
    asignado = await db.get(User, solicitud.asignado_a_id) if solicitud.asignado_a_id else None
    pendientes = (await _pendientes(db, solicitud.id)).get(solicitud.id, 0) if coordina else 0
    return _fila(
        solicitud,
        creador.full_name if creador else None,
        asignado.full_name if asignado else None,
        pendientes,
    )


async def _solicitud_o_404(db: AsyncSession, solicitud_id: int) -> PackagingSolicitud:
    solicitud = await db.get(PackagingSolicitud, solicitud_id)
    if solicitud is None:
        raise HTTPException(status_code=404, detail="No encontramos ese pedido de Packaging.")
    return solicitud


@router.get("/solicitudes")
async def solicitudes(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission(PERMISO_VER_TABLERO)),
):
    Creador = aliased(User)
    Asignado = aliased(User)
    filas = await db.execute(
        select(PackagingSolicitud, Creador.full_name, Asignado.full_name)
        .outerjoin(Creador, PackagingSolicitud.creado_por_id == Creador.id)
        .outerjoin(Asignado, PackagingSolicitud.asignado_a_id == Asignado.id)
        .order_by(PackagingSolicitud.created_at.desc(), PackagingSolicitud.id.desc())
    )
    pendientes = await _pendientes(db) if puede_tener(user, PERMISO_GESTIONAR) else {}
    return [
        _fila(solicitud, creador, asignado, pendientes.get(solicitud.id, 0))
        for solicitud, creador, asignado in filas
    ]


@router.get("/usuarios")
async def usuarios_asignables(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_permission(PERMISO_GESTIONAR)),
):
    filas = await db.execute(
        select(User.id, User.full_name)
        .where(User.is_active.is_(True), User.es_externo.is_(False))
        .order_by(User.full_name, User.id)
    )
    return [{"id": user_id, "nombre": nombre} for user_id, nombre in filas]


@router.post("/solicitudes", status_code=201)
async def crear_solicitud(
    payload: SolicitudNueva,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission(PERMISO_CREAR)),
):
    solicitud = PackagingSolicitud(
        **payload.model_dump(),
        # «Ajustar legales» arranca en Legales; lo demás, en Diseño.
        estado=archivos_svc.etapa_inicial(payload.tipo_trabajo),
        creado_por_id=user.id,
    )
    db.add(solicitud)
    await db.commit()
    await db.refresh(solicitud)
    return await _con_nombres(db, solicitud)


@router.patch("/solicitudes/{solicitud_id}")
async def actualizar_solicitud(
    solicitud_id: int,
    payload: ActualizarSolicitud,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission(PERMISO_GESTIONAR)),
):
    solicitud = await _solicitud_o_404(db, solicitud_id)

    cambios = payload.model_dump(exclude_unset=True)
    campos_del_pedido = set(SolicitudNueva.model_fields)
    datos_actualizados = campos_del_pedido.intersection(cambios)
    if datos_actualizados:
        datos = {campo: getattr(solicitud, campo) for campo in campos_del_pedido}
        datos.update({campo: cambios[campo] for campo in datos_actualizados})
        try:
            normalizada = SolicitudNueva.model_validate(datos)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=_mensaje_de(exc)) from exc
        for campo, valor in normalizada.model_dump().items():
            setattr(solicitud, campo, valor)

    if "asignado_a_id" in cambios and cambios["asignado_a_id"] is not None:
        persona = await db.get(User, cambios["asignado_a_id"])
        if not persona or not persona.is_active or persona.es_externo:
            raise HTTPException(status_code=400, detail="Elegí una persona activa del equipo.")
    cambios_operativos = {campo: valor for campo, valor in cambios.items() if campo not in campos_del_pedido}
    for campo, valor in cambios_operativos.items():
        setattr(solicitud, campo, valor)

    await db.commit()
    await db.refresh(solicitud)
    return await _con_nombres(db, solicitud, coordina=True)


_SIN_STORAGE_PARA_BORRAR = (
    "No se puede borrar el pedido: tiene archivos y el servidor no tiene la clave del Storage para sacarlos. "
    "No se borró nada. Avisale a quien administra Core Tienda."
)
_STORAGE_FALLO_AL_BORRAR = (
    "No se pudieron sacar los archivos del pedido del Storage, así que el pedido no se borró. Probá de nuevo en un rato."
)


@router.delete("/solicitudes/{solicitud_id}")
@limiter.limit("30/minute")
async def borrar_solicitud(
    request: Request,
    solicitud_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission(PERMISO_GESTIONAR)),
):
    """Borra el pedido con sus entregas y sus archivos, también los del Storage (Ivan, 29/12/2026: «no tenemos opción
    de borrar»). Solo quien coordina; queda en audit_logs quién lo borró y qué era.

    El orden cuida que no quede nada a medias:

    1. Se traba el pedido (FOR UPDATE). Un archivo que se esté subiendo justo ahora espera; cuando sigue, el pedido ya
       no está, su fila no entra y se saca solo del Storage (ver adjuntar_al_pedido y entregar).
    2. Se sacan sus archivos del Storage. Si el Storage falla, o el servidor no tiene su clave, no se toca la base: el
       pedido sigue entero en el tablero y se dice que se pruebe de nuevo. Borrar en el Storage algo que ya no está no
       da error, así que el segundo intento termina lo que haya quedado.
    3. Recién ahí, en una sola transacción, el registro en audit_logs y se borran de la base sus archivos, sus
       entregas (los comentarios de las áreas) y el pedido.

    Al revés (la base primero), con el Storage caído quedarían archivos huérfanos para siempre en el bucket (1 GB para
    toda la plataforma) que nadie ve ni cuenta en el tope de Packaging."""
    solicitud = await db.get(PackagingSolicitud, solicitud_id, with_for_update=True)
    if solicitud is None:
        raise HTTPException(status_code=404, detail="No encontramos ese pedido de Packaging.")
    archivos = (await db.execute(
        select(PackagingArchivo.clave, PackagingArchivo.tamano).where(PackagingArchivo.solicitud_id == solicitud.id)
    )).all()
    entregas = (await db.execute(
        select(func.count()).select_from(PackagingEntrega).where(PackagingEntrega.solicitud_id == solicitud.id)
    )).scalar_one()
    claves = [clave for clave, _ in archivos]
    if claves:
        alm = archivos_svc.almacen()
        if alm is None:
            raise HTTPException(status_code=503, detail=_SIN_STORAGE_PARA_BORRAR)
        try:
            await archivos_svc.borrar_todos_del_storage(alm, claves)
        except Exception as exc:  # noqa: BLE001  (el error del Storage puede traer su dirección: no se muestra)
            raise HTTPException(status_code=502, detail=_STORAGE_FALLO_AL_BORRAR) from exc

    db.add(AuditLog(
        user_id=user.id, action="packaging.borrar", resource="packaging_solicitud", resource_id=str(solicitud.id),
        ip_address=client_ip(request),
        details={
            "marca": solicitud.marca, "producto": solicitud.producto, "tipo_trabajo": solicitud.tipo_trabajo,
            "estado": solicitud.estado, "creado_por_id": solicitud.creado_por_id, "asignado_a_id": solicitud.asignado_a_id,
            "archivos": len(claves), "bytes": sum(tamano for _, tamano in archivos), "entregas": entregas,
        },
    ))
    await db.execute(delete(PackagingArchivo).where(PackagingArchivo.solicitud_id == solicitud.id))
    await db.execute(delete(PackagingEntrega).where(PackagingEntrega.solicitud_id == solicitud.id))
    await db.delete(solicitud)
    await db.commit()
    return {"id": solicitud_id, "borrado": True, "archivos": len(claves), "entregas": entregas}


# --------------------------------------------------------------------------- los archivos y las entregas

def _archivo(fila: PackagingArchivo, subio: str | None, *, puedo_sacar: bool = False) -> dict:
    return {
        "id": fila.id,
        "campo": fila.campo,
        "nombre": fila.nombre,
        "tipo": fila.tipo_mime,
        "tamano": fila.tamano,
        "subido_por": subio,
        "fecha": _iso(fila.created_at),
        "puedo_sacar": puedo_sacar,
    }


def _puede_adjuntar(user: User, solicitud: PackagingSolicitud) -> bool:
    return archivos_svc.puede_adjuntar_al_pedido(
        user.id, solicitud.creado_por_id,
        coordina=puede_tener(user, PERMISO_GESTIONAR), crea=puede_tener(user, PERMISO_CREAR),
    )


async def _archivos_del_pedido(db: AsyncSession, solicitud: PackagingSolicitud, user: User) -> list[dict]:
    puedo_sacar = _puede_adjuntar(user, solicitud)
    filas = await db.execute(
        select(PackagingArchivo, User.full_name)
        .outerjoin(User, PackagingArchivo.subido_por_id == User.id)
        .where(PackagingArchivo.solicitud_id == solicitud.id, PackagingArchivo.entrega_id.is_(None))
        .order_by(PackagingArchivo.created_at, PackagingArchivo.id)
    )
    return [_archivo(a, nombre, puedo_sacar=puedo_sacar) for a, nombre in filas]


async def _entregas_que_ve(db: AsyncSession, solicitud_id: int, user: User, *, solo: int | None = None) -> list[dict]:
    """Las entregas del pedido que ve `user` (ver archivos_svc.ve_la_entrega), de la más nueva a la más vieja, con
    sus archivos. La regla va en la consulta: lo que no ve ni sale de la base."""
    coordina = puede_tener(user, PERMISO_GESTIONAR)
    Subio = aliased(User)
    Reviso = aliased(User)
    consulta = (
        select(PackagingEntrega, Subio.full_name, Reviso.full_name)
        .outerjoin(Subio, PackagingEntrega.subido_por_id == Subio.id)
        .outerjoin(Reviso, PackagingEntrega.revisado_por_id == Reviso.id)
        .where(PackagingEntrega.solicitud_id == solicitud_id)
        .order_by(PackagingEntrega.created_at.desc(), PackagingEntrega.id.desc())
    )
    if solo is not None:
        consulta = consulta.where(PackagingEntrega.id == solo)
    if not coordina:
        consulta = consulta.where(or_(
            PackagingEntrega.estado.in_(comentarios.A_LA_VISTA), PackagingEntrega.subido_por_id == user.id,
        ))
    filas = (await db.execute(consulta)).all()
    ids = [e.id for e, _, _ in filas]
    por_entrega: dict[int, list[dict]] = {}
    if ids:
        for a in (await db.execute(
            select(PackagingArchivo).where(PackagingArchivo.entrega_id.in_(ids))
            .order_by(PackagingArchivo.created_at, PackagingArchivo.id)
        )).scalars():
            por_entrega.setdefault(a.entrega_id, []).append(_archivo(a, None))
    return [_entrega(e, subio, reviso, por_entrega.get(e.id, [])) for e, subio, reviso in filas]


def _entrega(e: PackagingEntrega, subio: str | None, reviso: str | None, archivos: list[dict]) -> dict:
    """Una fila del historial. Un comentario de quien coordina sale como «comentario», sin quién lo revisó: también
    los de antes del 31/12/2026, que quedaban «aprobados» por quien los escribía (comentarios.es_comentario). Así la
    ficha no dice «Aprobada» en un comentario que, por ejemplo, pide cambios."""
    comentario = comentarios.es_comentario(e.estado, e.subido_por_id, e.revisado_por_id)
    return {
        "id": e.id,
        "etapa": e.etapa,
        "comentario": e.comentario,
        "estado": comentarios.COMENTARIO if comentario else e.estado,
        "motivo": None if comentario else e.motivo,
        "subido_por_id": e.subido_por_id,
        "subido_por": subio,
        "fecha": _iso(e.created_at),
        "revisado_por": None if comentario else reviso,
        "revisado_at": None if comentario else _iso(e.revisado_at),
        "archivos": archivos,
    }


@router.get("/solicitudes/{solicitud_id}/ficha")
async def ficha(
    solicitud_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission(PERMISO_VER_TABLERO)),
):
    """Lo de la ficha que no viaja con el tablero: los archivos del pedido (los ve todo el que entra al tablero) y
    las entregas que ve quien mira."""
    solicitud = await _solicitud_o_404(db, solicitud_id)
    return {
        "archivos": await _archivos_del_pedido(db, solicitud, user),
        "entregas": await _entregas_que_ve(db, solicitud.id, user),
        "puedo_adjuntar": _puede_adjuntar(user, solicitud),
        "puedo_revisar": puede_tener(user, PERMISO_GESTIONAR),
    }


async def _validar_y_subir(
    db: AsyncSession, solicitud_id: int, archivos: list[UploadFile],
) -> tuple[archivos_svc.Almacen, list[tuple[str, str, str, int, str]]]:
    """Controla y sube al Storage: [(id, nombre, tipo, tamaño, clave)]. Si uno no se puede (tipo, peso, cuántos,
    el tope), no se sube ninguno y se dice cuál y por qué."""
    if len(archivos) > archivos_svc.MAX_POR_SUBIDA:
        raise HTTPException(status_code=422, detail=f"Hasta {archivos_svc.MAX_POR_SUBIDA} archivos por vez.")
    alm = archivos_svc.exigir_almacen()
    listos: list[tuple[str, str, str, int, str]] = []
    for archivo in archivos:
        try:
            nombre, tipo, tamano = archivos_svc.validar(archivo.filename, archivo.file)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        archivo_id = archivos_svc.nuevo_id()
        listos.append((archivo_id, nombre, tipo, tamano, archivos_svc.clave_de(solicitud_id, archivo_id, nombre)))
    await archivos_svc.exigir_lugar(db, sum(t for _, _, _, t, _ in listos))
    try:
        await archivos_svc.subir_todos(alm, [(clave, a.file, tipo) for (_, _, tipo, _, clave), a in zip(listos, archivos)])
    except Exception as exc:  # noqa: BLE001  (el error del Storage puede traer su dirección: no se muestra)
        raise HTTPException(
            status_code=502, detail="No se pudieron guardar los archivos en el Storage. Probá de nuevo en un rato.",
        ) from exc
    return alm, listos


@router.post("/solicitudes/{solicitud_id}/archivos", status_code=201)
@limiter.limit("20/minute")
async def adjuntar_al_pedido(
    request: Request,
    solicitud_id: int,
    campo: Literal["troquel", "legales"] = Form(...),
    archivos: list[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_any_permission(PERMISO_CREAR, PERMISO_GESTIONAR)),
):
    """Adjuntar uno o varios archivos al troquel o a la información legal del pedido. Nada de esto es obligatorio:
    se puede escribir el enlace, adjuntar, o las dos cosas."""
    solicitud = await _solicitud_o_404(db, solicitud_id)
    if not _puede_adjuntar(user, solicitud):
        raise HTTPException(status_code=403, detail="Los archivos del pedido los suben quien lo pidió y quien coordina Packaging.")
    alm, listos = await _validar_y_subir(db, solicitud.id, archivos)
    try:
        for archivo_id, nombre, tipo, tamano, clave in listos:
            db.add(PackagingArchivo(
                id=archivo_id, solicitud_id=solicitud.id, campo=campo, nombre=nombre, tipo_mime=tipo,
                tamano=tamano, clave=clave, subido_por_id=user.id,
            ))
        await db.commit()
    except Exception:
        await archivos_svc.borrar_del_storage(alm, [c for *_, c in listos])
        raise
    return {"archivos": await _archivos_del_pedido(db, solicitud, user)}


@router.delete("/archivos/{archivo_id}")
async def sacar_del_pedido(
    archivo_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_any_permission(PERMISO_CREAR, PERMISO_GESTIONAR)),
):
    archivo = await db.get(PackagingArchivo, archivo_id)
    if archivo is None:
        raise HTTPException(status_code=404, detail="Ese archivo ya no está.")
    if archivo.entrega_id is not None:
        raise HTTPException(status_code=400, detail="Los archivos de una entrega no se sacan: quedan en el historial del pedido.")
    solicitud = await _solicitud_o_404(db, archivo.solicitud_id)
    if not _puede_adjuntar(user, solicitud):
        raise HTTPException(status_code=403, detail="Los archivos del pedido los sacan quien lo pidió y quien coordina Packaging.")
    clave = archivo.clave
    await db.delete(archivo)
    await db.commit()
    alm = archivos_svc.almacen()
    if alm is not None:
        await archivos_svc.borrar_del_storage(alm, [clave])
    return {"id": archivo_id, "sacado": True}


@router.get("/archivos/{archivo_id}/enlace")
@limiter.limit("60/minute")
async def enlace_para_bajar(
    request: Request,
    archivo_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission(PERMISO_VER_TABLERO)),
):
    """El link firmado para bajar un archivo (dura archivos_svc.ENLACE_SEGUNDOS). Lo pide la pantalla con la
    sesión: el bucket no es público. El archivo de una entrega que quien mira no ve, para él no existe."""
    archivo = await db.get(PackagingArchivo, archivo_id)
    if archivo is not None and archivo.entrega_id is not None:
        entrega = await db.get(PackagingEntrega, archivo.entrega_id)
        if entrega is None or not archivos_svc.ve_la_entrega(
            entrega.estado, entrega.subido_por_id, user.id, coordina=puede_tener(user, PERMISO_GESTIONAR),
        ):
            archivo = None
    if archivo is None:
        raise HTTPException(status_code=404, detail="Ese archivo ya no está.")
    alm = archivos_svc.exigir_almacen()
    try:
        url = await asyncio.to_thread(alm.enlace, archivo.clave)
    except Exception as exc:  # noqa: BLE001  (el error del Storage puede traer su dirección: no se muestra)
        raise HTTPException(status_code=502, detail="No se pudo preparar la descarga. Probá de nuevo en un rato.") from exc
    return {"url": url, "nombre": archivo.nombre, "vence_en": archivos_svc.ENLACE_SEGUNDOS}


@router.get("/descarga")
@limiter.limit("60/minute")
async def descargar(request: Request, t: str = Query(..., max_length=4000)):
    """Baja un archivo del Drive con el link firmado que dio /archivos/{id}/enlace o /manuales/{tipo}/enlace (31/12/2026:
    el Drive no da links firmados como el Storage). Sin sesión, como aquel: lo abre una pestaña nueva; el link dice qué
    archivo y vence a los archivos_svc.ENLACE_SEGUNDOS."""
    permiso = archivos_svc.leer_bajada(t)
    if permiso is None:
        raise HTTPException(status_code=404, detail="El link venció o no es válido: volvé a tocar el archivo.")
    clave, nombre = permiso
    alm = archivos_svc.exigir_almacen()
    try:
        datos = await asyncio.to_thread(alm.leer, clave) if hasattr(alm, "leer") else None
    except Exception as exc:  # noqa: BLE001  (el texto del error puede traer una dirección: no se muestra)
        raise HTTPException(status_code=502, detail="No se pudo traer el archivo. Probá de nuevo en un rato.") from exc
    if datos is None:
        raise HTTPException(status_code=404, detail="Ese archivo ya no está.")
    # Siempre como descarga, con su nombre: la API no muestra archivos adentro de la pestaña (su CSP es
    # «default-src 'none'», app/main.py) y así un archivo subido nunca corre en la dirección de la API.
    return Response(content=datos, media_type=archivos_svc.tipo_de_la_clave(clave), headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(nombre, safe='')}",
        "Cache-Control": "private, max-age=300",
    })


@router.post("/solicitudes/{solicitud_id}/entregas", status_code=201)
@limiter.limit("20/minute")
async def entregar(
    request: Request,
    solicitud_id: int,
    etapa: str | None = Form(default=None),
    comentario: str | None = Form(default=None),
    archivos: list[UploadFile] | None = File(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission(PERMISO_VER_TABLERO)),
):
    """Lo que se manda desde «Comentarios y archivos» de la ficha, en una etapa del pedido (por defecto, la etapa en
    la que está): un texto y/o archivos.

    - De un área (sin packaging.tablero.manage) es una **entrega**: queda pendiente hasta que quien coordina la
      aprueba o la rechaza (revisar_entrega), y hasta entonces la ven solo quien la subió y quien coordina.
    - De quien coordina es un **comentario** (31/12/2026): no se aprueba ni aprueba nada, lo ven todos los del
      tablero y a los del pedido les llega a la campanita «Fulano comentó en el pedido…» (_avisar_del_comentario).

    Devuelve la fila del historial y `avisados`: a cuántos les llegó el aviso (0 en una entrega)."""
    solicitud = await _solicitud_o_404(db, solicitud_id)
    etapa = (etapa or "").strip() or solicitud.estado
    if etapa not in ESTADOS:
        raise HTTPException(status_code=422, detail="Esa etapa no existe.")
    texto = (comentario or "").strip() or None
    if texto and len(texto) > 5000:
        raise HTTPException(status_code=422, detail="El comentario es muy largo: hasta 5.000 letras.")
    archivos = [a for a in (archivos or []) if a.filename]
    if not texto and not archivos:
        raise HTTPException(status_code=422, detail="Escribí un comentario o subí al menos un archivo.")

    alm, listos = (await _validar_y_subir(db, solicitud.id, archivos)) if archivos else (None, [])
    # Quien coordina comenta (no se aprueba); un área entrega (espera la aprobación de quien coordina).
    estado = comentarios.estado_al_subir(coordina=puede_tener(user, PERMISO_GESTIONAR))
    avisados = 0
    try:
        entrega = PackagingEntrega(
            solicitud_id=solicitud.id, etapa=etapa, comentario=texto, estado=estado, subido_por_id=user.id,
        )
        db.add(entrega)
        await db.flush()
        for archivo_id, nombre, tipo, tamano, clave in listos:
            db.add(PackagingArchivo(
                id=archivo_id, solicitud_id=solicitud.id, entrega_id=entrega.id, nombre=nombre, tipo_mime=tipo,
                tamano=tamano, clave=clave, subido_por_id=user.id,
            ))
        if estado == comentarios.COMENTARIO:
            avisados = await _avisar_del_comentario(db, solicitud, entrega, user, [nombre for _, nombre, *_ in listos])
        await db.commit()
    except Exception:
        if alm is not None:
            await archivos_svc.borrar_del_storage(alm, [c for *_, c in listos])
        raise
    return {**(await _entregas_que_ve(db, solicitud.id, user, solo=entrega.id))[0], "avisados": avisados}


async def _avisar_del_comentario(
    db: AsyncSession, solicitud: PackagingSolicitud, entrega: PackagingEntrega, autor: User, archivos: list[str],
) -> int:
    """El aviso de un comentario de quien coordina, a la campanita de los del pedido (comentarios.a_quien_avisar):
    quien lo pidió, quien lo tiene y quienes ya comentaron o entregaron en él, nunca a quien comentó. Solo a los que
    siguen activos y entran al tablero: el aviso abre la ficha del pedido. Solo campanita, como los comentarios de
    las tarjetas (avisos_por_mail.SOLO_CAMPANITA). Va en la misma transacción que el comentario. Devuelve a cuántos."""
    participantes = (await db.execute(
        select(PackagingEntrega.subido_por_id).where(PackagingEntrega.solicitud_id == solicitud.id).distinct()
    )).scalars().all()
    ids = comentarios.a_quien_avisar(autor.id, solicitud.creado_por_id, solicitud.asignado_a_id, participantes)
    if not ids:
        return 0
    personas = {
        p.id: p for p in (await db.execute(
            select(User).where(User.id.in_(ids), User.is_active.is_(True))
        )).scalars()
    }
    mensaje = comentarios.mensaje_del_aviso(autor.full_name, solicitud.marca, solicitud.producto, entrega.comentario, archivos)
    ref = comentarios.referencia(solicitud.id, entrega.id)
    avisados = 0
    for uid in ids:
        persona = personas.get(uid)
        if persona is None or not puede_tener(persona, PERMISO_VER_TABLERO):
            continue
        db.add(Notificacion(
            user_id=uid, tipo=comentarios.ORIGEN, mensaje=mensaje, origen_tipo=comentarios.ORIGEN, origen_ref=ref,
            mail_pendiente=False,
        ))
        avisados += 1
    return avisados


@router.post("/entregas/{entrega_id}/revision")
async def revisar_entrega(
    entrega_id: int,
    payload: RevisionDeEntrega,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission(PERMISO_GESTIONAR)),
):
    """Quien coordina aprueba la entrega de un área (desde ahí la ven todos los que entran al tablero) o la rechaza con
    un motivo (la siguen viendo solo quien la subió, con el motivo, y quien coordina). Un comentario de quien coordina
    no se revisa (31/12/2026)."""
    entrega = await db.get(PackagingEntrega, entrega_id)
    if entrega is None:
        raise HTTPException(status_code=404, detail="No encontramos esa entrega.")
    if comentarios.es_comentario(entrega.estado, entrega.subido_por_id, entrega.revisado_por_id):
        raise HTTPException(status_code=400, detail="Es un comentario: no se aprueba ni se rechaza.")
    entrega.estado = payload.estado
    entrega.motivo = payload.motivo
    entrega.revisado_por_id = user.id
    entrega.revisado_at = datetime.now(timezone.utc)
    solicitud_id = entrega.solicitud_id
    await db.commit()
    return (await _entregas_que_ve(db, solicitud_id, user, solo=entrega_id))[0]


# --------------------------------------------------------------------------- los manuales de marca (30/12/2026)
#
# Ivan: «en Descargas está el manual de marca premium: sumalo». Uno por tipo (básico y premium; el premium es solo de
# TI), en el mismo bucket privado que los archivos de los pedidos (archivos_svc.clave_del_manual). No van a la base
# ni cuentan en el tope de Packaging: son dos archivos fijos que se pisan al reemplazarlos (hasta 50 MB entre los dos).

_NOMBRE_PARA_LA_PERSONA = {"premium": "el manual de marca premium", "basico": "el manual de marca básico"}
_STORAGE_NO_CONTESTA = "No se pudo mirar el Storage. Probá de nuevo en un rato."


def _manual(tipo: str, hay: dict[str, dict]) -> dict:
    datos = hay.get(tipo)
    return {
        "tipo": tipo,
        "cargado": datos is not None,
        "nombre": archivos_svc.NOMBRE_DEL_MANUAL[tipo],
        "tamano": datos["tamano"] if datos else None,
        "fecha": datos["fecha"] if datos else None,
    }


async def _manuales_o_502(alm: archivos_svc.Almacen, *, fresco: bool = False) -> dict[str, dict]:
    try:
        return await archivos_svc.manuales_cargados(alm, fresco=fresco)
    except Exception as exc:  # noqa: BLE001  (el error del Storage puede traer su dirección: no se muestra)
        raise HTTPException(status_code=502, detail=_STORAGE_NO_CONTESTA) from exc


@router.get("/manuales")
async def manuales(user: User = Depends(require_any_permission(*PERMISOS_DE_PACKAGING))):
    """Qué manuales de marca hay cargados, para mostrar el enlace en el pedido. `puedo_subir`: quien coordina."""
    hay = await _manuales_o_502(archivos_svc.exigir_almacen())
    return {
        "manuales": [_manual(tipo, hay) for tipo in archivos_svc.MANUALES],
        "puedo_subir": puede_tener(user, PERMISO_GESTIONAR),
    }


@router.get("/manuales/{tipo}/enlace")
@limiter.limit("60/minute")
async def enlace_del_manual(
    request: Request,
    tipo: TipoManual,
    _: User = Depends(require_any_permission(*PERMISOS_DE_PACKAGING)),
):
    """El link firmado para abrir o bajar un manual (dura archivos_svc.ENLACE_SEGUNDOS): el bucket no es público."""
    alm = archivos_svc.exigir_almacen()
    hay = await _manuales_o_502(alm)
    if tipo not in hay:  # recién subido por otro lado: se mira de nuevo antes de decir que no está
        hay = await _manuales_o_502(alm, fresco=True)
    if tipo not in hay:
        raise HTTPException(status_code=404, detail=f"Todavía no se cargó {_NOMBRE_PARA_LA_PERSONA[tipo]}.")
    try:
        url = await asyncio.to_thread(alm.enlace, archivos_svc.clave_del_manual(tipo))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail="No se pudo preparar la descarga. Probá de nuevo en un rato.") from exc
    return {"url": url, "nombre": archivos_svc.NOMBRE_DEL_MANUAL[tipo], "vence_en": archivos_svc.ENLACE_SEGUNDOS}


@router.put("/manuales/{tipo}")
@limiter.limit("10/minute")
async def subir_manual(
    request: Request,
    tipo: TipoManual,
    archivo: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission(PERMISO_GESTIONAR)),
):
    """Sube o reemplaza un manual de marca: solo quien coordina, en PDF y hasta archivos_svc.MAX_BYTES, con el mismo
    control que los demás archivos (la extensión y lo que hay adentro). Queda en audit_logs quién lo cambió."""
    alm = archivos_svc.exigir_almacen()
    try:
        nombre, mime, tamano = archivos_svc.validar_manual(archivo.filename, archivo.file)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:  # si había uno (para la auditoría): si el Storage no contesta acá, la subida igual se intenta
        reemplazo: bool | None = tipo in await archivos_svc.manuales_cargados(alm, fresco=True)
    except Exception:  # noqa: BLE001
        reemplazo = None
    try:
        await asyncio.to_thread(alm.subir, archivos_svc.clave_del_manual(tipo), archivo.file, mime)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=502, detail="No se pudo guardar el manual en el Storage. Probá de nuevo en un rato.",
        ) from exc
    finally:
        archivos_svc.olvidar_manuales(alm)
    db.add(AuditLog(
        user_id=user.id, action="packaging.manual", resource="packaging_manual", resource_id=tipo,
        ip_address=client_ip(request),
        details={"nombre": nombre, "bytes": tamano, "reemplazo": reemplazo},
    ))
    await db.commit()
    return {
        "tipo": tipo, "cargado": True, "nombre": archivos_svc.NOMBRE_DEL_MANUAL[tipo], "tamano": tamano,
        "fecha": datetime.now(timezone.utc).isoformat(), "reemplazo": bool(reemplazo),
    }
