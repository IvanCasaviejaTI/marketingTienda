"""sugerencias.py — las agencias (y cualquiera) proponen y ven en qué quedó (0137).

  GET   /sugerencias          — las suyas (a una cuenta de agencia, también las de su agencia)
  POST  /sugerencias          — dejar una (cualquier sesión, sin permiso)
  GET   /sugerencias/todas    — todas, con filtros por estado y por agencia (sugerencias.gestionar)
  PATCH /sugerencias/{id}     — cambiar el estado y responder; avisa a quien la dejó (sugerencias.gestionar)

Ivan (25/11/2026, H-082 del cuaderno; OK el 30/12/2026): «una sección o botón de Sugerencias donde las agencias
puedan dejar comentarios. Cada sugerencia tendría un estado visible (Recibida, En evaluación, Implementada), así
ven que su aporte se tiene en cuenta. Sirve para priorizar con información real de quienes la usan».

Una cuenta externa llega acá (externos.RUTAS_DE_EXTERNOS) y solo a lo suyo: /todas y el PATCH piden el permiso, que
una externa no puede tener. Las reglas están en app/services/sugerencias.py.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.models.user import User
from app.services import sugerencias as svc

router = APIRouter(prefix="/sugerencias", tags=["sugerencias"])


class SugerenciaNueva(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Los topes de verdad (con el mensaje en castellano) los pone svc.validar_nueva; estos solo frenan lo absurdo.
    titulo: str = Field(default="", max_length=2_000)
    detalle: str = Field(default="", max_length=20_000)
    pantalla: str | None = Field(default=None, max_length=200)


class CambioDeSugerencia(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estado: str | None = Field(default=None, max_length=40)
    # Si viene (aunque sea vacía), reemplaza la respuesta; si no viene, queda la que estaba.
    respuesta: str | None = Field(default=None, max_length=20_000)


@router.get("")
async def mis_sugerencias(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return {
        "sugerencias": await svc.las_de(db, user),
        "puedeGestionar": svc.puede_gestionar(user),
        # A una cuenta de agencia la lista le muestra también las de sus compañeros: la pantalla lo dice.
        "conLasDeSuAgencia": svc.clave_de_su_agencia(user) is not None,
    }


@router.post("", status_code=201)
async def dejar_sugerencia(cuerpo: SugerenciaNueva, user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)):
    try:
        titulo, detalle, pantalla = svc.validar_nueva(cuerpo.titulo, cuerpo.detalle, cuerpo.pantalla)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if await svc.cuantas_hoy(db, user.id) >= svc.MAX_POR_DIA:
        raise HTTPException(status_code=429, detail=svc.DEMASIADAS)
    s = await svc.dejar(db, user, titulo, detalle, pantalla)
    await db.commit()
    return svc.a_json(s, user.id)


@router.get("/todas")
async def todas_las_sugerencias(
    estado: str | None = Query(default=None, max_length=40),
    agencia: str | None = Query(default=None, max_length=120),
    equipo: bool = False,
    user: User = Depends(require_permission(svc.PERMISO)),
    db: AsyncSession = Depends(get_db),
):
    """Todas, las más nuevas primero. `estado` filtra por uno; `agencia`, por la de quien la dejó (sin mirar tildes
    ni mayúsculas); `equipo=true`, las del equipo de Tienda (sin agencia)."""
    try:
        return await svc.todas(db, user, estado=estado or None, agencia=agencia, equipo=equipo)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.patch("/{sugerencia_id}")
async def cambiar_sugerencia(sugerencia_id: int, cuerpo: CambioDeSugerencia,
                             user: User = Depends(require_permission(svc.PERMISO)),
                             db: AsyncSession = Depends(get_db)):
    try:
        s = await svc.cambiar(db, user, sugerencia_id, estado=cuerpo.estado, respuesta=cuerpo.respuesta,
                              cambia_respuesta="respuesta" in cuerpo.model_fields_set)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if s is None:
        raise HTTPException(status_code=404, detail=svc.NO_ESTA)
    salida = await svc.para_quien_gestiona(db, user, s)
    await db.commit()
    return salida
