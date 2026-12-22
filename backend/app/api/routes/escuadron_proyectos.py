"""Los proyectos de la oficina del Escuadrón y su cronograma (0126; Ivan, 22/12/2026: «una línea de tiempo de
progreso de cada proyecto que estamos realizando, todo con seguimiento»).

- GET  /escuadron/proyectos: los proyectos con sus etapas, porcentajes, atrasos, el resumen de una línea y lo que
  espera a Ivan.
- GET  /escuadron/proyectos/etapas/{id}: una etapa con sus tarjetas, sus PR y su historial.
- POST /escuadron/proyectos · PATCH /escuadron/proyectos/{id}: crear un proyecto, cambiarle el título, el orden o
  archivarlo.
- POST /escuadron/proyectos/{id}/etapas · PATCH /escuadron/proyectos/etapas/{id}: crear o cambiar una etapa
  (reprogramar exige motivo).
- PUT  /escuadron/proyectos/etapas/{id}/tarjetas: con qué tarjetas de la pizarra se engancha.
- POST /escuadron/proyectos/cargar: crear o actualizar por clave (idempotente), también en seco. Lo usa
  `pedidos.py cargar-proyectos`.

Leer: quien entra a la oficina y es del equipo de Tienda, un admin o la cuenta de agente. Editar: Ivan (o un admin)
y la cuenta de agente de las rutinas. Las reglas, en app/services/escuadron_proyectos.py.
"""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rate_limit import limiter
from app.models.user import User
from app.services import escuadron_proyectos as ep

router = APIRouter(prefix="/escuadron/proyectos", tags=["escuadron"])

NO_LO_VE = "Los proyectos del Escuadrón los ve el equipo de Tienda que entra a la oficina."
NO_LO_EDITA = "Los proyectos los cargan Ivan, los admins y las rutinas del Escuadrón."
EstadoDeEtapa = Literal["en_fila", "en_curso", "para_ivan", "publicada", "frenada", "en_pausa"]


async def lo_ve(current_user: User = Depends(get_current_user)) -> User:
    if not ep.puede_ver(current_user):
        raise HTTPException(status_code=403, detail=NO_LO_VE)
    return current_user


async def lo_edita(current_user: User = Depends(get_current_user)) -> User:
    if not ep.puede_editar(current_user):
        raise HTTPException(status_code=403, detail=NO_LO_EDITA)
    return current_user


class NuevoProyecto(BaseModel):
    clave: str = Field(..., min_length=2, max_length=ep.MAX_CLAVE, pattern=ep.PATRON_CLAVE)
    titulo: str = Field(..., min_length=2, max_length=ep.MAX_TITULO)
    detalle: str = Field("", max_length=ep.MAX_DETALLE)
    orden: int | None = Field(None, ge=0, le=10_000)


class CambioDeProyecto(BaseModel):
    titulo: str | None = Field(None, min_length=2, max_length=ep.MAX_TITULO)
    detalle: str | None = Field(None, max_length=ep.MAX_DETALLE)
    orden: int | None = Field(None, ge=0, le=10_000)
    archivado: bool | None = None


class CamposDeEtapa(BaseModel):
    titulo: str | None = Field(None, min_length=2, max_length=ep.MAX_TITULO)
    nombre_corto: str | None = Field(None, max_length=ep.MAX_NOMBRE_CORTO)
    detalle: str | None = Field(None, max_length=ep.MAX_DETALLE)
    orden: int | None = Field(None, ge=0, le=10_000)
    estado: EstadoDeEtapa | None = None
    porcentaje: int | None = Field(None, ge=0, le=100)
    peso: int | None = Field(None, ge=1, le=10)
    inicio_estimado: date | None = None
    fin_estimado: date | None = None
    inicio_real: date | None = None
    fin_real: date | None = None
    esperando_a: str | None = Field(None, max_length=ep.MAX_ESPERANDO)
    # Un link de GitHub; «» lo saca.
    pr: str | None = Field(None, max_length=ep.MAX_PR, pattern=r"^(|https://github\.com/\S{1,280})$")
    # Por qué se reprograma (obligatorio al cambiar una fecha que ya estaba o al pisar una real).
    motivo: str | None = Field(None, max_length=ep.MAX_MOTIVO)


class NuevaEtapa(CamposDeEtapa):
    clave: str = Field(..., min_length=1, max_length=ep.MAX_CLAVE, pattern=ep.PATRON_CLAVE)
    titulo: str = Field(..., min_length=2, max_length=ep.MAX_TITULO)
    tarjetas: list[int] | None = Field(None, max_length=ep.MAX_TARJETAS)


class Enganche(BaseModel):
    tarjetas: list[int] = Field(..., max_length=ep.MAX_TARJETAS)


class ProyectoACargar(BaseModel):
    clave: str = Field(..., min_length=2, max_length=ep.MAX_CLAVE, pattern=ep.PATRON_CLAVE)
    titulo: str = Field(..., min_length=2, max_length=ep.MAX_TITULO)
    detalle: str | None = Field(None, max_length=ep.MAX_DETALLE)
    orden: int | None = Field(None, ge=0, le=10_000)
    etapas: list[NuevaEtapa] = Field(default_factory=list, max_length=ep.MAX_ETAPAS)


class Carga(BaseModel):
    proyectos: list[ProyectoACargar] = Field(..., max_length=ep.MAX_PROYECTOS_POR_CARGA)
    # Con en_seco, se hace todo y se deshace al final: devuelve qué cambiaría.
    en_seco: bool = False
    # «precarga»: la carga inicial de los proyectos de hoy (queda así en el historial).
    origen: Literal["precarga"] | None = None


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, ep.NoExiste):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, ep.YaExiste):
        return HTTPException(status_code=409, detail=str(exc))
    return HTTPException(status_code=422, detail=str(exc))


@router.get("")
async def proyectos(
    archivados: bool = False,
    current_user: User = Depends(lo_ve),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Los proyectos con sus etapas, el porcentaje ponderado, los atrasos (en días corridos, hora de Montevideo), el
    resumen de una línea y lo que espera a Ivan. `hoy` lo manda el servidor."""
    return await ep.leer(db, current_user, archivados=archivados)


@router.get("/etapas/{etapa_id}")
async def etapa(
    etapa_id: int = Path(..., ge=1, le=ep.MAX_ID),
    current_user: User = Depends(lo_ve),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Una etapa con sus tarjetas, sus PR, sus fechas y su historial (quién cambió cada cosa, solo para el equipo)."""
    datos = await ep.leer_etapa(db, etapa_id, current_user)
    if datos is None:
        raise HTTPException(status_code=404, detail="Esa etapa no está.")
    return datos


@router.post("", status_code=201)
@limiter.limit("30/minute")
async def crear_proyecto(
    request: Request,
    body: NuevoProyecto,
    current_user: User = Depends(lo_edita),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        proyecto = await ep.crear_proyecto(db, ep.quien_es(current_user), body.clave, body.titulo, body.detalle,
                                           body.orden)
    except (LookupError, ValueError) as exc:
        raise _error(exc) from None
    await db.commit()
    return {"id": proyecto.id, "clave": proyecto.clave, "titulo": proyecto.titulo}


@router.patch("/{proyecto_id}")
@limiter.limit("30/minute")
async def cambiar_proyecto(
    request: Request,
    body: CambioDeProyecto,
    proyecto_id: int = Path(..., ge=1, le=ep.MAX_ID),
    current_user: User = Depends(lo_edita),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        proyecto = await ep.cambiar_proyecto(db, ep.quien_es(current_user), proyecto_id,
                                             body.model_dump(exclude_unset=True))
    except (LookupError, ValueError) as exc:
        raise _error(exc) from None
    await db.commit()
    return {"id": proyecto.id, "clave": proyecto.clave, "titulo": proyecto.titulo,
            "archivado": proyecto.archivado_at is not None}


@router.post("/{proyecto_id}/etapas", status_code=201)
@limiter.limit("30/minute")
async def crear_etapa(
    request: Request,
    body: NuevaEtapa,
    proyecto_id: int = Path(..., ge=1, le=ep.MAX_ID),
    current_user: User = Depends(lo_edita),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        q = ep.quien_es(current_user)
        proyecto = await ep.proyecto_por_id(db, proyecto_id)
        etapa = await ep.crear_etapa(db, q, proyecto, body.model_dump(exclude_none=True))
        etapa_id = etapa.id
    except (LookupError, ValueError) as exc:
        raise _error(exc) from None
    await db.commit()
    return await ep.leer_etapa(db, etapa_id, current_user)


@router.patch("/etapas/{etapa_id}")
@limiter.limit("30/minute")
async def cambiar_etapa(
    request: Request,
    body: CamposDeEtapa,
    etapa_id: int = Path(..., ge=1, le=ep.MAX_ID),
    current_user: User = Depends(lo_edita),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Cualquier campo de la etapa, con `motivo` si se reprograma (si falta, 422 «Decí por qué se reprograma»). Pasar
    a «frenada» sin decir qué espera, 422. Lo que no viene no se toca; una fecha en null se borra (con motivo)."""
    campos = body.model_dump(exclude_unset=True)
    motivo = campos.pop("motivo", None) or ""
    try:
        await ep.cambiar_etapa(db, ep.quien_es(current_user), etapa_id, campos, motivo)
    except (LookupError, ValueError) as exc:
        raise _error(exc) from None
    await db.commit()
    return await ep.leer_etapa(db, etapa_id, current_user)


@router.put("/etapas/{etapa_id}/tarjetas")
@limiter.limit("30/minute")
async def enganchar(
    request: Request,
    body: Enganche,
    etapa_id: int = Path(..., ge=1, le=ep.MAX_ID),
    current_user: User = Depends(lo_edita),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Engancha (o desengancha) la etapa con esas tarjetas de la pizarra y la mueve al estado que dicen. Una tarjeta
    que no existe, 422."""
    try:
        await ep.enganchar_etapa(db, ep.quien_es(current_user), etapa_id, body.tarjetas)
    except (LookupError, ValueError) as exc:
        raise _error(exc) from None
    await db.commit()
    return await ep.leer_etapa(db, etapa_id, current_user)


@router.post("/cargar")
@limiter.limit("30/minute")
async def cargar(
    request: Request,
    body: Carga,
    current_user: User = Depends(lo_edita),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Crea o actualiza por clave (proyecto y etapa); se puede correr de nuevo sin duplicar. Lo que viene null no se
    toca. Con `en_seco`, se deshace todo al final y devuelve qué cambiaría."""
    q = ep.quien_es(current_user, body.origen)
    try:
        resultado = await ep.cargar(db, q, [p.model_dump(exclude_none=True) for p in body.proyectos])
    except (LookupError, ValueError) as exc:
        await db.rollback()
        raise _error(exc) from None
    if body.en_seco:
        await db.rollback()
    else:
        await db.commit()
    return {**resultado, "en_seco": body.en_seco}
