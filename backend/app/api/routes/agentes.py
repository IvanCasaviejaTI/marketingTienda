"""Lo que el Escuadrón aprende de la plataforma (Ivan, 15/12/2026: «quiero conexión, aprendizaje»).

Valentina, Lucía y Ramiro trabajan con la API en Precios, Finanzas, Cenefas y
Redes Sociales (app/services/agentes.py). Lo que la gente corrige de eso queda
como señal; en sus rutinas (con la cuenta de Claude de Ivan) las revisan y lo
que enseña algo lo anotan en su memoria, que usan la próxima vez acá. Estas
rutas son las de las rutinas (las cuentas de agente, con `escuadron.contar`)
y las de un admin que quiera mirar. Clientes VIP tiene las suyas (es
confidencial): routes/clientes_vip.py.

«El Escuadrón que aprende» (Ivan, 30/12/2026): los ocho tienen además su
memoria del oficio (ámbito `oficio`) y lo que dejan para estudiar
(`para_estudiar`), y guardan lo que estudian en su biblioteca, que desde el
31/12/2026 vive solo en el Drive de las lechuzas (nada en la base):

- POST /agentes/{agente}/lecciones y GET /agentes/{agente}/lecciones: una
  lección de la hora de estudio (o algo que buscó porque no lo sabía), con su
  fuente, un resumen y cómo se aplica en Tienda Inglesa, en el Drive.
- GET /agentes/{agente}/lo-que-sabe: lo que lee antes de trabajar (su memoria
  y lo último que estudió), en un texto corto.
- GET /agentes/biblioteca/semana: quién ya estudió esta semana y a quién le
  toca.
- POST /agentes/biblioteca/reindexar: vuelve a armar el índice del Drive con
  los archivos de las lecciones (si se rompió o lo borraron).

Desde el 01/01/2027 la memoria también vive en el Drive (app/services/memoria_agentes.py), con las mismas rutas y
lo mismo que devolvían: GET y POST /agentes/{agente}/memoria y POST .../retirar. La de Clientes VIP no: sigue en la
base, con sus rutas. Las señales (agente_senales) también siguen en la base.

Si el Drive no contesta, las rutas de la biblioteca dicen 503 con «La
biblioteca del Drive no contesta ahora» y las de la memoria, con «La memoria
del Drive no contesta ahora» (lo-que-sabe no: sigue sin lo que falte y lo
dice). Ver app/services/biblioteca.py y .claude/skills/hora-de-estudio/SKILL.md.
"""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_any_permission
from app.models.agente_senal import AgenteSenal
from app.models.user import User
from app.services import agentes, biblioteca, escuadron, memoria_agentes

router = APIRouter(prefix="/agentes", tags=["agentes"])

DEL_ESCUADRON = require_any_permission("escuadron.contar", "platform.admin")
MAX_SENALES = 500


def _ambito_de(agente: str, ambito: str) -> str:
    """El ámbito, si es de ese agente (Clientes VIP no: tiene sus rutas). Si no, 404. `oficio` y `para_estudiar`
    los tienen los ocho (biblioteca.AMBITOS_DE_TODOS)."""
    if agente in escuadron.POR_CLAVE and ambito in biblioteca.AMBITOS_DE_TODOS:
        return ambito
    propio = ambito in agentes.POR_AMBITO and agentes.POR_AMBITO[ambito].agente == agente
    if not (propio or (agente == "valentina" and ambito == "campanas")):
        raise HTTPException(status_code=404, detail="Ese agente no tiene ese ámbito.")
    return ambito


def _sin_memoria(exc: memoria_agentes.SinMemoria, despues: str = "") -> HTTPException:
    """503 con «La memoria del Drive no contesta ahora» y el motivo (sin secretos), para la rutina."""
    motivo = f" ({exc.motivo})" if exc.motivo else ""
    return HTTPException(status_code=503,
                         detail=f"{memoria_agentes.NO_CONTESTA}{motivo}{' ' + despues if despues else ''}")


@router.get("")
async def que_hace_cada_uno(_: User = Depends(DEL_ESCUADRON)) -> list[dict]:
    """Las tareas con la API de cada uno y de quién las heredó."""
    return [{"agente": t.agente, "ambito": t.ambito, "donde": t.donde, "que": t.que, "heredada_de": t.heredada_de}
            for t in agentes.TAREAS]


@router.get("/{agente}/memoria")
async def memoria(agente: str, ambito: str = Query(...), todas: bool = False,
                  _: User = Depends(DEL_ESCUADRON)) -> list[dict]:
    """Las notas de ese ámbito (las activas; con `todas`, también las retiradas), por tema. Del Drive."""
    ambito = _ambito_de(agente, ambito)
    try:
        notas = await memoria_agentes.leer()
    except memoria_agentes.SinMemoria as exc:
        raise _sin_memoria(exc) from None
    return [memoria_agentes.como_nota(n) for n in memoria_agentes.del_ambito(notas, agente, ambito, todas)]


class NotaNueva(BaseModel):
    ambito: str = Field(min_length=1, max_length=40)
    tema: str = Field(min_length=1, max_length=120)
    texto: str = Field(min_length=1, max_length=2000)
    fuente: str = Field(default="", max_length=240)


@router.post("/{agente}/memoria", status_code=201)
async def anotar(agente: str, body: NotaNueva, _: User = Depends(DEL_ESCUADRON)) -> dict:
    """Anota una nota en su memoria, en el Drive. La misma nota activa (mismo ámbito, tema y texto) no se duplica:
    reintentar devuelve la que ya estaba. Lo de Clientes VIP, 422 (va a su memoria, en la base). Si el Drive no
    contesta, 503 y la rutina la vuelve a mandar."""
    ambito = _ambito_de(agente, body.ambito)
    try:
        n = await memoria_agentes.anotar(agente, ambito, body.tema, body.texto, body.fuente)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except memoria_agentes.SinMemoria as exc:
        raise _sin_memoria(exc, memoria_agentes.NO_SE_GUARDO) from None
    agentes.olvidar()
    return memoria_agentes.como_nota(n)


@router.post("/{agente}/memoria/{nota_id}/retirar")
async def retirar(agente: str, nota_id: int, _: User = Depends(DEL_ESCUADRON)) -> dict:
    """La retira (deja de leerse pero queda). Retirar una ya retirada la devuelve igual."""
    try:
        n = await memoria_agentes.retirar(agente, nota_id)
    except memoria_agentes.SinMemoria as exc:
        raise _sin_memoria(exc) from None
    if n is None:
        raise HTTPException(status_code=404, detail="No encontré esa nota.")
    agentes.olvidar()
    return memoria_agentes.como_nota(n)


@router.get("/{agente}/senales")
async def senales(agente: str, ambito: str | None = None, pendientes: bool = True,
                  limite: int = Query(200, ge=1, le=MAX_SENALES),
                  _: User = Depends(DEL_ESCUADRON), db: AsyncSession = Depends(get_db)) -> list[dict]:
    """Lo que la gente corrigió de lo que hizo el agente (sin nombres: solo si fue la misma persona)."""
    q = select(AgenteSenal).where(AgenteSenal.agente == agente)
    if ambito:
        q = q.where(AgenteSenal.ambito == _ambito_de(agente, ambito))
    if pendientes:
        q = q.where(AgenteSenal.revisada.is_(False))
    filas = (await db.execute(q.order_by(AgenteSenal.id).limit(limite))).scalars().all()
    return [{"id": s.id, "ambito": s.ambito, "tipo": s.tipo, "detalle": s.detalle, "persona": s.user_id,
             "cuando": s.created_at.isoformat() if s.created_at else None} for s in filas]


class Revisadas(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=MAX_SENALES)


@router.post("/{agente}/senales/revisadas")
async def marcar_revisadas(agente: str, body: Revisadas, _: User = Depends(DEL_ESCUADRON),
                           db: AsyncSession = Depends(get_db)) -> dict:
    """Las da por revisadas. `ya_no_estan`: las que no encontró. Una señal que la persona puede cambiar
    (la marca de una placa de RRSS) no se edita: se borra y se anota otra. Si eso pasó entre que la
    rutina las bajó y las marca, la vieja ya no está y la nueva sigue pendiente para la próxima vuelta;
    lo que se haya sacado de la vieja hay que revisarlo (skill aprender-de-la-plataforma)."""
    r = await db.execute(update(AgenteSenal).where(AgenteSenal.agente == agente, AgenteSenal.id.in_(body.ids))
                         .values(revisada=True).returning(AgenteSenal.id))
    marcadas = set(r.scalars().all())
    await db.commit()
    return {"revisadas": len(marcadas), "ya_no_estan": sorted(set(body.ids) - marcadas)}


# ---------------------------------------------------------------------------
# El Escuadrón que aprende (30/12/2026): la biblioteca de lo aprendido
# ---------------------------------------------------------------------------

def _del_escuadron(agente: str) -> str:
    if agente not in escuadron.POR_CLAVE:
        raise HTTPException(status_code=404, detail=biblioteca.NO_ES_DEL_ESCUADRON)
    return agente


class Fuente(BaseModel):
    titulo: str = Field("", max_length=biblioteca.MAX_TITULO)
    url: str = Field(min_length=10, max_length=biblioteca.MAX_URL)


class LeccionNueva(BaseModel):
    tema: str = Field(min_length=3, max_length=biblioteca.MAX_TITULO)
    resumen: str = Field(min_length=40, max_length=4000)
    como_se_aplica: str = Field(min_length=20, max_length=2500)
    fuentes: list[Fuente] = Field(min_length=1, max_length=biblioteca.MAX_FUENTES)
    origen: Literal["estudio", "investigacion"] = "estudio"
    # Por qué lo estudió: «hora de estudio: el temario», «Ivan corrigió…», «no sabía… en el pedido #12».
    motivo: str = Field("", max_length=600)
    # El del temario del skill (.claude/skills/hora-de-estudio/temario.json), si es de ahí.
    tema_id: str | None = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{1,59}$")


def _sin_biblioteca(exc: biblioteca.SinBiblioteca, despues: str = "") -> HTTPException:
    """503 con «La biblioteca del Drive no contesta ahora» y el motivo (sin secretos), para la rutina."""
    motivo = f" ({exc.motivo})" if exc.motivo else ""
    return HTTPException(status_code=503, detail=f"{biblioteca.NO_CONTESTA}{motivo}{' ' + despues if despues else ''}")


@router.get("/biblioteca/semana")
async def semana_de_estudio(desde: date | None = None, _: User = Depends(DEL_ESCUADRON)) -> dict:
    """De cada uno de los ocho: sus lecciones, si ya estudió esta semana (desde el lunes de Montevideo, o `desde`),
    qué temas ya estudió y qué dejó para estudiar; y a quién le toca la próxima hora de estudio (`le_toca`). Si el
    Drive no contesta, 503: sin las lecciones no se sabe a quién le toca, y sin la memoria, qué dejó para estudiar."""
    desde = desde or biblioteca.lunes_de(biblioteca.hoy_en_montevideo())
    try:
        agentes_ = await biblioteca.semana(desde)
    except biblioteca.SinBiblioteca as exc:
        raise _sin_biblioteca(exc) from None
    except memoria_agentes.SinMemoria as exc:
        raise _sin_memoria(exc) from None
    return {"desde": desde.isoformat(), "agentes": agentes_,
            "le_toca": [a["agente"] for a in biblioteca.turnos(agentes_)]}


@router.post("/biblioteca/reindexar")
async def reindexar_biblioteca(_: User = Depends(DEL_ESCUADRON)) -> dict:
    """Vuelve a armar el índice de la biblioteca (indice.json, en el Drive) con los archivos de las lecciones. Para
    cuando se rompió o alguien lo borró: los archivos mandan."""
    try:
        return await biblioteca.reindexar()
    except biblioteca.SinBiblioteca as exc:
        raise _sin_biblioteca(exc) from None


@router.get("/{agente}/lecciones")
async def sus_lecciones(agente: str, limite: int = Query(50, ge=1, le=200), _: User = Depends(DEL_ESCUADRON)
                        ) -> list[dict]:
    """Lo que estudió (de lo más nuevo a lo más viejo), con la fuente, el resumen y cómo se aplica. Del Drive."""
    agente = _del_escuadron(agente)
    try:
        return [biblioteca.como_leccion(f) for f in await biblioteca.lecciones(agente, limite)]
    except biblioteca.SinBiblioteca as exc:
        raise _sin_biblioteca(exc) from None


@router.post("/{agente}/lecciones", status_code=201)
async def guardar_leccion(agente: str, body: LeccionNueva, _: User = Depends(DEL_ESCUADRON)) -> dict:
    """Guarda una lección en su biblioteca, en el Drive de las lechuzas (la misma del mismo día y el mismo tema se
    pisa: se puede reintentar). `drive` dice dónde quedó: {"estado": "guardada", "archivos", "carpeta"}. Si el Drive
    no contesta, 503 y la lección no queda en ningún lado: la rutina la vuelve a mandar."""
    agente = _del_escuadron(agente)
    try:
        fila, drive = await biblioteca.guardar_leccion(agente, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except biblioteca.SinBiblioteca as exc:
        raise _sin_biblioteca(exc, biblioteca.NO_SE_GUARDO) from None
    return {**biblioteca.como_leccion(fila), "drive": drive}


@router.get("/{agente}/lo-que-sabe")
async def lo_que_sabe(agente: str, _: User = Depends(DEL_ESCUADRON)) -> dict:
    """Lo que lee antes de trabajar: su memoria del oficio, lo que aprendió en sus tareas con la API (sin Clientes
    VIP) y lo último que estudió (todo del Drive). `texto` es eso mismo, corto, para pasárselo tal cual. Si el Drive
    no contesta, sigue sin lo que falte y lo dice (`aviso` y una línea en `texto`)."""
    return await biblioteca.lo_que_sabe(_del_escuadron(agente))
