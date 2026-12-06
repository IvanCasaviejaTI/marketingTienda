from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.database import get_db
from app.core.deps import require_permission
from app.models.packaging import PackagingSolicitud
from app.models.user import User

router = APIRouter(prefix="/packaging", tags=["packaging"])

PERMISO_VER_PEDIDO = "packaging.pedido.view"
PERMISO_VER_TABLERO = "packaging.tablero.view"
PERMISO_CREAR = "packaging.pedido.create"
PERMISO_GESTIONAR = "packaging.tablero.manage"

PackagingEstado = Literal[
    "diseno", "legales", "mia", "pendiente_validacion", "a_proveedor", "ings", "finalizados"
]
TipoTrabajo = Literal["ajustar_legales", "ajustar_diseno", "hacer_de_cero", "otros"]
TipoManual = Literal["basico", "premium"]


class SolicitudNueva(BaseModel):
    model_config = ConfigDict(extra="forbid")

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

    @field_validator("producto")
    @classmethod
    def producto_no_vacio(cls, value: str) -> str:
        limpio = value.strip()
        if not limpio:
            raise ValueError("Indicá el producto o la marca.")
        return limpio

    @model_validator(mode="after")
    def validar_octogonos(self):
        if self.tiene_octogonos and self.cantidad_octogonos is None:
            raise ValueError("Indicá cuántos octógonos tiene el producto.")
        if not self.tiene_octogonos and self.cantidad_octogonos is not None:
            raise ValueError("No indiques octógonos si el producto no tiene.")
        if self.tipo_trabajo == "otros" and not (self.detalle_trabajo or "").strip():
            raise ValueError("Describí el otro tipo de trabajo.")
        return self


class ActualizarSolicitud(BaseModel):
    model_config = ConfigDict(extra="forbid")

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


def _fila(solicitud: PackagingSolicitud, creador: str | None, asignado: str | None) -> dict:
    return {
        "id": solicitud.id,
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
        "created_at": solicitud.created_at.isoformat() if solicitud.created_at else None,
        "updated_at": solicitud.updated_at.isoformat() if solicitud.updated_at else None,
    }


async def _con_nombres(db: AsyncSession, solicitud: PackagingSolicitud) -> dict:
    creador = await db.get(User, solicitud.creado_por_id) if solicitud.creado_por_id else None
    asignado = await db.get(User, solicitud.asignado_a_id) if solicitud.asignado_a_id else None
    return _fila(
        solicitud,
        creador.full_name if creador else None,
        asignado.full_name if asignado else None,
    )


@router.get("/solicitudes")
async def solicitudes(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_permission(PERMISO_VER_TABLERO)),
):
    Creador = aliased(User)
    Asignado = aliased(User)
    filas = await db.execute(
        select(PackagingSolicitud, Creador.full_name, Asignado.full_name)
        .outerjoin(Creador, PackagingSolicitud.creado_por_id == Creador.id)
        .outerjoin(Asignado, PackagingSolicitud.asignado_a_id == Asignado.id)
        .order_by(PackagingSolicitud.created_at.desc(), PackagingSolicitud.id.desc())
    )
    return [_fila(solicitud, creador, asignado) for solicitud, creador, asignado in filas]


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
        estado="diseno",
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
    _: User = Depends(require_permission(PERMISO_GESTIONAR)),
):
    solicitud = await db.get(PackagingSolicitud, solicitud_id)
    if solicitud is None:
        raise HTTPException(status_code=404, detail="No encontramos ese pedido de Packaging.")

    cambios = payload.model_dump(exclude_unset=True)
    campos_del_pedido = set(SolicitudNueva.model_fields)
    datos_actualizados = campos_del_pedido.intersection(cambios)
    if datos_actualizados:
        datos = {campo: getattr(solicitud, campo) for campo in campos_del_pedido}
        datos.update({campo: cambios[campo] for campo in datos_actualizados})
        try:
            normalizada = SolicitudNueva.model_validate(datos)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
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
    return await _con_nombres(db, solicitud)
