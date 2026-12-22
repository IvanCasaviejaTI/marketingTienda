"""La salud de la plataforma (0126): qué anda y qué no, función por función.

- GET /escuadron/salud: lo que muestra el panel «Salud de la plataforma» de la oficina (/escuadron#salud). Lo ven quien
  entra a la oficina, las cuentas de agente, la cuenta de pruebas y los admins.
- POST /escuadron/salud/resultados: la prueba de la mañana (la cuenta de pruebas, escuadron.probar) y la sesión de la
  noche (la cuenta de agente, escuadron.contar) anotan lo que probaron. Contesta qué empezó a fallar, qué sigue y qué
  volvió a andar: la rutina avisa solo de eso. Lo de producción y la prueba de la mañana («humo») los anota solo la
  cuenta de pruebas (o un superusuario): la de agente prueba en la copia y anota en la copia, así un error de la
  noche nunca pisa un rojo de la mañana.
- GET /escuadron/salud/evidencia/{clave}: la captura de una falla, del Storage privado (datos reales: solo quien entra
  a la oficina o un admin).

Lo de adentro: app/services/salud_plataforma.py. El mapa: app/data/mapa_de_pruebas.json.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_any_permission
from app.core.rate_limit import limiter
from app.models.user import User
from app.services import salud_plataforma as salud

router = APIRouter(prefix="/escuadron/salud", tags=["escuadron"])

LO_VE = require_any_permission("escuadron.oficina", "escuadron.contar", salud.PERMISO, "platform.admin")
LO_ANOTA = require_any_permission("escuadron.contar", salud.PERMISO)
VE_LA_CAPTURA = require_any_permission("escuadron.oficina", "platform.admin")


class ResultadoIn(BaseModel):
    clave: str = Field(min_length=3, max_length=80)
    estado: Literal["anda", "no_anda", "no_se_pudo"]
    ms: int | None = Field(default=None, ge=0, le=3_600_000)
    # Se recortan al guardar (1000 y 2000): acá solo se frena lo absurdo.
    error: str | None = Field(default=None, max_length=8000)
    detalle: str | None = Field(default=None, max_length=8000)
    avisos: list[str] = Field(default_factory=list, max_length=20)
    url: str | None = Field(default=None, max_length=500)
    probado_at: datetime | None = None
    # La captura en base64 (JPEG, PNG o WebP de hasta 400 KB).
    evidencia: str | None = Field(default=None, max_length=600_000)

    @field_validator("url")
    @classmethod
    def _url_interna_o_web(cls, v):
        if v and not (v.startswith("/") or v.startswith("https://") or v.startswith("http://")):
            raise ValueError("la url empieza con / o con http(s)://")
        return v


class CorridaIn(BaseModel):
    id: str = Field(pattern=r"^[A-Za-z0-9._:-]{6,64}$")
    origen: Literal["humo", "exploratoria", "noche", "manual"]
    entorno: Literal["produccion", "copia"]
    empezo_at: datetime
    termino_at: datetime | None = None
    commit: str | None = Field(default=None, max_length=64)
    notas: str | None = Field(default=None, max_length=2000)
    quien: str | None = Field(default=None, max_length=30)


class Publicacion(BaseModel):
    corrida: CorridaIn
    resultados: list[ResultadoIn] = Field(default_factory=list, max_length=400)


def puede_anotar(usuario: User, entorno: str, origen: str) -> str | None:
    """Si esa cuenta puede anotar en ese entorno y con ese origen; si no, por qué. Pura."""
    if usuario.is_superuser:
        return None
    propios = set(usuario.permissions or [])
    if salud.PERMISO in propios:
        return None
    if entorno == "produccion":
        return "Lo de producción lo anota la cuenta de pruebas del Escuadrón (escuadron.probar), que es la que lo probó."
    if origen == "humo":
        return "La prueba de la mañana («humo») la anota solo la cuenta de pruebas del Escuadrón."
    return None


def _con_zona(momento: datetime | None) -> datetime | None:
    if momento is None:
        return None
    return momento if momento.tzinfo else momento.replace(tzinfo=timezone.utc)


@router.get("")
async def ver(_: User = Depends(LO_VE), db: AsyncSession = Depends(get_db)):
    return await salud.resumen(db)


@router.post("/resultados")
@limiter.limit("30/minute")
async def anotar(
    request: Request,
    cuerpo: Publicacion,
    usuario: User = Depends(LO_ANOTA),
    db: AsyncSession = Depends(get_db),
):
    no_puede = puede_anotar(usuario, cuerpo.corrida.entorno, cuerpo.corrida.origen)
    if no_puede:
        raise HTTPException(status_code=403, detail=no_puede)
    desconocidas = salud.claves_desconocidas(r.clave for r in cuerpo.resultados)
    if desconocidas:
        raise HTTPException(status_code=422, detail={
            "mensaje": "Esas funciones no están en el mapa de pruebas (app/data/mapa_de_pruebas.json).",
            "claves": desconocidas[:50],
        })
    claves = [r.clave for r in cuerpo.resultados]
    repetidas = sorted({c for c in claves if claves.count(c) > 1})
    if repetidas:
        raise HTTPException(status_code=422, detail={"mensaje": "Una función va una sola vez por pedido.",
                                                     "claves": repetidas[:50]})
    con_captura = [r for r in cuerpo.resultados if r.evidencia]
    if len(con_captura) > salud.EVIDENCIAS_POR_PEDIDO:
        raise HTTPException(status_code=422,
                            detail=f"Hasta {salud.EVIDENCIAS_POR_PEDIDO} capturas por pedido (mandá el resto aparte).")
    evidencias: dict[str, bytes] = {}
    for r in con_captura:
        try:
            evidencias[r.clave] = salud.preparar_evidencia(r.evidencia)
        except salud.EvidenciaInvalida as e:
            raise HTTPException(status_code=422, detail=f"{r.clave}: {e}") from e

    ahora = datetime.now(timezone.utc)
    corrida = cuerpo.corrida.model_dump()
    corrida["empezo_at"] = _con_zona(corrida["empezo_at"])
    corrida["termino_at"] = _con_zona(corrida["termino_at"])
    if corrida["empezo_at"] > ahora + timedelta(minutes=5):
        raise HTTPException(status_code=422, detail="La corrida no puede empezar en el futuro.")
    resultados = []
    for r in cuerpo.resultados:
        cuando = _con_zona(r.probado_at) or ahora
        # Lo que dice el script vale si es razonable: nunca en el futuro ni de antes de que empezó la corrida.
        if cuando > ahora + timedelta(minutes=5) or cuando < corrida["empezo_at"] - timedelta(minutes=5):
            cuando = ahora
        resultados.append(salud.Resultado(
            clave=r.clave, estado=r.estado, probado_at=cuando, ms=r.ms, error=r.error, detalle=r.detalle,
            avisos=list(r.avisos), url=r.url,
        ))
    # El Storage: para guardar las capturas y para borrar las que ya no hacen falta (lo que volvió a andar y, al
    # terminar una corrida, lo de más de 30 días).
    alm = salud.almacen() if (evidencias or any(r.estado == "anda" for r in resultados) or corrida["termino_at"]) else None
    respuesta = await salud.anotar(db, usuario.id, corrida, resultados, evidencias, alm if evidencias else None,
                                   alm_para_limpiar=alm)
    await db.commit()
    return respuesta


@router.get("/evidencia/{clave}")
async def captura(
    clave: str,
    entorno: Literal["produccion", "copia"] = Query("produccion"),
    _: User = Depends(VE_LA_CAPTURA),
    db: AsyncSession = Depends(get_db),
):
    if salud.claves_desconocidas([clave]):
        raise HTTPException(status_code=404, detail="Esa función no está en el mapa de pruebas.")
    datos = await salud.evidencia(db, clave, entorno)
    if datos is None:
        raise HTTPException(status_code=404, detail="No hay captura de esa función.")
    return Response(content=datos, media_type="image/jpeg", headers={
        "Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff",
    })
