"""entregas.py — entregas por fases con rondas de corrección (0067) y el
tablero de tarjetas estilo Trello (0070).

  PUT    /calendario/tareas/{id}/entregas     — que la tarea lleve entregas: tipo, pedido, fases, aprobadores (solo lo que cambia)
  DELETE /calendario/tareas/{id}/entregas     — que deje de llevarlas (solo si no se entregó nada)
  GET    /calendario/tareas/{id}/entregas     — todo: fases, rondas, imágenes (los ids), marcas, decisiones
  POST   /calendario/tareas/{id}/avisos-leidos — al abrir la tarjeta: mis avisos de la campanita de ella, leídos
  POST   /calendario/tareas/{id}/comentarios  — comentar en la tarjeta (respondiendo a otro y mencionando con @)
  GET    /calendario/tareas/{id}/mencionables — a quiénes se puede mencionar con @: quienes ven la tarjeta
  POST   /calendario/tareas/{id}/control-previo — antes de entregar: ¿se ve hecho lo pedido? (la IA; los cambios
                                                  o, en la primera ronda, el pedido inicial) y lo que
                                                  encontró en la pieza, como lo vería quien aprueba
  POST   /calendario/tareas/{id}/versiones    — entregar una ronda (multipart: imágenes y/o un link, y un ZIP)
  POST   /calendario/tareas/{id}/mover        — arrastrar la tarjeta a otra columna del tablero
  POST   /calendario/versiones/{id}/decision  — aprobar o pedir cambios (desde el 31/12/2026, imagen por imagen)
  GET    /calendario/archivos/{id}/historial  — la historia de una pieza: cada vez que se mandó y qué se dijo
  GET    /calendario/versiones/{id}/zip       — el ZIP original de la ronda, tal cual lo mandó la agencia
  GET    /calendario/barras/{id}/aprobados    — lo aprobado de la acción en el Drive (el link y cuántos): solo el equipo
  GET    /calendario/tareas/{id}/aprobados    — lo mismo, desde la tarjeta (con cuántos son de ella)
  GET    /calendario/entregas/imagenes/{id}   — una imagen (?tam=mini|grande)
  GET    /calendario/entregas?mundo=&rev=     — el tablero del mundo (5 columnas)
  GET    /calendario/entregas/metricas        — el análisis de entregas (rondas, tiempos y fechas por agencia)
  GET    /calendario/entregas/archivadas      — más de Archivado ("Ver más")
  GET    /calendario/entregas/buscar?q=       — el buscador, también en lo archivado de verdad
  GET    /calendario/mis-entregas             — lo que espera MI decisión y lo que me devolvieron

Pedido de Ivan (15/11/2026), como tarjetas de Trello con la agencia; y el
16/11/2026, el tablero en sí: Ingresado, En proceso, Esperando feedback,
Finalizado y Archivado, arrastrando las tarjetas. La lógica pura está en
app/services/entregas.py; acá están los permisos, que se cuidan todos del lado
del servidor:

- Ve todo esto quien tiene el calendario del mundo de la acción, dentro de
  su alcance (0070, app/core/alcance.py)... y sus tarjetas siempre, aunque la
  campaña quede fuera (ver es_tarjeta_propia). Una cuenta externa (la
  agencia) ve SOLO sus tarjetas (ver app/core/externos.py y `_tarea_y_barra`):
  de lo demás, un 404 igual al de algo que no existe.
- Configura (tipo, brief, fases, aprobadores) quien tiene `calendario.tareas`.
- Entrega quien la hace (`puede_entregar`): la persona asignada, o cualquier
  cuenta de la agencia de la tarjeta.
- Decide el aprobador al que le toca; quien tiene `calendario.tareas` puede
  decidir por él como respaldo. Nadie decide sobre lo que subió. Una cuenta
  externa no aprueba: no se la puede poner en la cadena ni decide.
- Las decisiones son dos: aprobar o pedir cambios. «Aprobado con cambios» (y
  con él las marcas de tipo "ajuste" y la ruta para tildarlas sueltas) se
  sacó el 19/11/2026 (Ivan: "me resulta raro ese botón. No creo que sume
  nada"). Las decisiones y marcas viejas quedan en la base y se siguen
  leyendo (ver reglas.APRUEBAN).
- La decisión puede llevar una nota interna (0069): la ve el equipo, nunca la
  agencia (ni en la tarea ni en el aviso). Las marcas y el comentario sí, que
  son para ella.
- Arrastrar en el tablero pasa por las mismas reglas (`mover`, y
  reglas.movimiento): la pantalla no alcanza.

Las imágenes NO viajan en /calendario/datos (que se pregunta cada 15 s): ahí va
solo el resumen de cada tarea (en qué fase, a quién le toca). Las imágenes se
piden al abrir la tarea, de a una.

Cada versión entregada se la revisa la IA en segundo plano, después de
contestar la subida (app/services/revision_ia.py). Lo que encontró se pide
aparte (app/api/routes/revision_ia.py) y lo ven solo los aprobadores y quien
gestiona: ver `puede_ver_revision`. Desde el 19/11/2026 la IA mira también lo
que venga en un ZIP (campo `zip` del multipart) y detrás del link
(app/services/materiales.py).

El ZIP, desde el 19/11/2026, se guarda tal cual como el original de la ronda
(calendario_version_zips): se baja de a partes, con las mismas reglas que las
imágenes de la versión (`_exigir_ver_archivos`). Y lo que el navegador no
pudo mostrar de adentro (las páginas de un PDF) el servidor lo pasa a
imágenes de la ronda al entregar: ver `entregar`.
"""
import asyncio
import hashlib
import json
import logging
from collections import Counter
from collections.abc import Sequence
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import LargeBinary, String, and_, delete, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.api.routes.calendario import (
    _ID, Fecha, _barra_o_404, _exigir_gestion_de_tareas, _nueva_revision, _puede_gestionar_tareas, _puede_ver_el_mundo,
    _rev_para, _ve_una_parte, ids_de_aprobadores_de, nombre_sin_mail, nombres_para_externo, poner_vence_a_mano,
    ve_el_nombre, vence_al_reabrir,
)
from app.api.routes.calendario import puede_pedir_piezas
from app.api.routes.watchlist import no_leidas_de
from app.models.adjuntos import CalendarioAdjunto
from app.services import adjuntos as reglas_adjuntos
from app.core.config import settings
from app.core import alcance, externos
from app.core.database import AsyncSessionLocal, get_db
from app.core.deps import require_nucleo, require_permission
from app.core.mundos import MUNDOS, exigir_mundo, mundos_de
from app.core.rate_limit import limiter
from app.models.calendario import CalendarioBarra, CalendarioRevision, CalendarioRevisionMundo, CalendarioTarea
from app.models.entregas import (
    CalendarioComentario, CalendarioDecision, CalendarioEntrega, CalendarioFase, CalendarioMarca, CalendarioVersion,
    CalendarioVersionArchivo, CalendarioVersionImagen, CalendarioVersionZip, CalendarioVeredicto,
)
from app.models.revision_ia import CalendarioRevisionIA
from app.models.user import User
from app.services import entregas as reglas
from app.services import almacen, aprobados_drive
from app.services import materiales, nombres_de_archivos, nomenclatura, revision_ia, sin_accion, tipos_de_tarea
from app.services import veredictos as por_imagen
from app.services.espacio import MB, entra, exigir_lugar, hay_lugar
from app.services.entregas import (
    MAX_BYTES_IMAGEN, MAX_BYTES_MINIATURA, MAX_IMAGENES, MAX_MARCAS, NoPuedeDecidir, FaseExistente,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/calendario", tags=["calendario-entregas"])

_NO_LLEVA = "Esta tarea no lleva entregas"
# «Avanzar» es seguir con lo que falta: si la plataforma midió que ya vino
# todo, la agencia tiene que saber qué mandar (H-036 de la auditoría del
# 25/11/2026: le llegaba «entregá lo que falta» y no faltaba nada).
_AVANZAR_CON_TODO = (
    "Ya están todas las piezas del pedido: para «Avanzar», escribí en el comentario qué falta, "
    "así la agencia sabe qué mandar. Si está todo, aprobala."
)


# ---------------------------------------------------------------------------
# Ayudas
# ---------------------------------------------------------------------------

_NO_EXISTE_LA_TAREA = "Esta tarea ya no existe: la borró otra persona."


def _puede_ver(usuario: User, mundo: str, tarea: CalendarioTarea) -> bool:
    """Quién ve las entregas de una tarea: quien tiene el calendario del mundo
    (el permiso y el mundo; su tablero lo ve aunque su alcance sea "No lo
    ve"). Una cuenta externa, además, solo las de SUS tareas. Lo de las
    fechas (el alcance) lo mira `_tarea_y_barra`."""
    if not _puede_ver_el_mundo(usuario, mundo):
        return False
    return not externos.es_externo(usuario) or externos.es_tarea_propia(usuario, tarea)


def puede_entregar(usuario: User, tarea: CalendarioTarea) -> bool:
    """Quién entrega (sube los materiales): la persona asignada (alguien de
    Tienda, o quien carga lo de una agencia de afuera) o, si la tarjeta es de
    una agencia de la plataforma, cualquiera de sus cuentas: la tarjeta es de
    la agencia (16/11/2026)."""
    if tarea.asignado_a_id is not None and tarea.asignado_a_id == usuario.id:
        return True
    return externos.es_externo(usuario) and tarea.para == "agencia" and externos.es_tarea_propia(usuario, tarea)


def puede_ver_revision(
    usuario: User, entrega: CalendarioEntrega, tarea: CalendarioTarea, version: CalendarioVersion | None,
) -> bool:
    """Si `usuario` ve lo que encontró la IA en `version`: los aprobadores de
    la cadena y quien gestiona las tareas, nunca quien entrega (ver
    revision_ia.puede_ver). Además tiene que poder ver la tarea (`_puede_ver`):
    eso lo controla quien llama.

    En una pieza de una agencia de AFUERA, quien la carga es alguien del
    equipo y suele ser quien la aprueba (ver `_autor`): no es quien la hace,
    así que la ve como cualquier aprobador. Antes era la única que decidía y
    la única que no veía lo que encontró la IA (revisión del 16/11/2026)."""
    afuera = getattr(tarea, "para", None) == "fuera"
    if not afuera and puede_entregar(usuario, tarea):
        return False
    return revision_ia.puede_ver(
        usuario.id, es_gestor=_puede_gestionar_tareas(usuario), aprobadores=list(entrega.aprobadores or []),
        responsable_id=None if afuera else tarea.asignado_a_id,
        subida_por_id=_autor(tarea, version.subida_por_id) if version else None,
        activa=settings.IA_REVISION_ACTIVA,
    )


async def _tarea_y_barra(
    db: AsyncSession, tarea_id: str, usuario: User, *, bloquear: bool = False,
) -> tuple[CalendarioTarea, CalendarioBarra]:
    """La tarea y su acción, si la persona las puede ver:

    - Una cuenta externa, solo sus tareas. Una ajena, para ella, no existe:
      el mismo 404, así no se puede ni deducir qué ids hay.
    - Una acción fuera de su alcance del calendario (0070) tampoco existe...
      salvo que la tarea sea una tarjeta suya (ver es_tarjeta_propia): esas
      se ven siempre, porque se trabajan con anticipación."""
    consulta = select(CalendarioTarea).where(CalendarioTarea.id == tarea_id)
    if bloquear:
        consulta = consulta.with_for_update()
    tarea = (await db.execute(consulta)).scalar_one_or_none()
    if tarea is None:
        raise HTTPException(status_code=404, detail=_NO_EXISTE_LA_TAREA)
    if externos.es_externo(usuario) and not externos.es_tarea_propia(usuario, tarea):
        raise HTTPException(status_code=404, detail=_NO_EXISTE_LA_TAREA)
    barra = (await db.execute(select(CalendarioBarra).where(CalendarioBarra.id == tarea.barra_id))).scalar_one_or_none()
    if barra is None:
        raise HTTPException(status_code=404, detail=_NO_EXISTE_LA_TAREA)
    # Una cuenta externa ya pasó por es_tarea_propia: su tarjeta, de cualquier
    # mundo (25/11/2026: la agencia no elige mundos).
    exigir_mundo(usuario, barra.mundo, propio=True)
    if not alcance.toca(barra.desde, barra.hasta, alcance.ventana_de(usuario)):
        entrega = await db.get(CalendarioEntrega, tarea.id)
        if entrega is None or not reglas.es_tarjeta_propia(usuario, tarea, entrega):
            raise HTTPException(status_code=404, detail=_NO_EXISTE_LA_TAREA)
    return tarea, barra


async def _entrega_bloqueada(db: AsyncSession, tarea_id: str) -> CalendarioEntrega:
    """La entrega, bloqueada hasta el final de la transacción: dos personas
    decidiendo (o entregando) a la vez sobre la misma tarea quedan en fila, y
    la segunda ve lo que hizo la primera.

    Siempre DESPUÉS de bloquear la tarea (`_tarea_y_barra(bloquear=True)`):
    con el mismo orden en todos lados, dos cambios a la vez esperan en vez de
    trabarse uno con otro (deadlock), que Postgres cortaría con un error."""
    entrega = (await db.execute(
        select(CalendarioEntrega).where(CalendarioEntrega.tarea_id == tarea_id).with_for_update()
    )).scalar_one_or_none()
    if entrega is None:
        raise HTTPException(status_code=404, detail=_NO_LLEVA)
    return entrega


async def _nombres(db: AsyncSession, ids) -> dict[int, str]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    return {
        u.id: (u.full_name or u.email)
        for u in (await db.execute(select(User).where(User.id.in_(ids)))).scalars()
    }


def _quien(usuario: User) -> str:
    return usuario.full_name or usuario.email


async def _resumen(db: AsyncSession, tarea_id: str) -> dict | None:
    return (await reglas.resumenes_de_entregas(db, [tarea_id])).get(tarea_id)


def quien_la_hace(tarea: CalendarioTarea, nombres: dict[int, str]) -> dict:
    """Quién hace la tarjeta, para mostrar y para filtrar el tablero:
    {"tipo": 'agencia' | 'fuera' | 'tienda', "nombre": ...}. De una agencia de
    afuera, también quién del equipo carga sus entregas."""
    if tarea.para == "agencia":
        return {"tipo": "agencia", "nombre": tarea.agencia}
    if tarea.para == "fuera":
        return {"tipo": "fuera", "nombre": tarea.agencia, "carga": nombres.get(tarea.asignado_a_id)}
    return {"tipo": "tienda", "nombre": nombres.get(tarea.asignado_a_id)}


# ---------------------------------------------------------------------------
# Configurar
# ---------------------------------------------------------------------------

class FasePedida(BaseModel):
    id: str | None = Field(None, pattern=_ID)
    nombre: str = Field(..., max_length=80)


class PedidoCambiado(BaseModel):
    """Lo que se pidió, con los mismos campos del formulario con el que se
    creó la tarjeta (H-054, 30/12/2026: «Cambiar el pedido» abría otro
    formulario, con otras palabras y las medidas vacías): lo tildado del tipo
    de tarea, sus datos de más (el CTA, los bloques…), lo escrito a mano (sin
    el pedido adelante) y el vencimiento. Solo viaja lo que cambió: lo que no
    viene queda como está. `detalle` y `vence` en null a propósito: sacarlos."""
    opciones: list[str] | None = Field(None, max_length=60)
    detalles: dict | None = None
    detalle: str | None = Field(None, max_length=5000)
    vence: Fecha | None = None


class EntregaConfig(BaseModel):
    tipoPieza: Literal["cenefa", "mailing", "banner", "redes", "otro"]
    # Sin mandarlo, el pedido a la agencia queda como está (H-054): «Cambiar
    # el pedido» ya no lo carga con los campos del formulario de antes, y lo
    # que ese formulario cargó (medidas, fechas) no se pierde.
    brief: dict | None = None
    # Sin mandarlas (o en null), quedan como están: «Cambiar el pedido» manda
    # solo lo que se tocó. Para que una tarea empiece a llevar entregas, van
    # las dos.
    aprobadores: list[int] | None = Field(None, max_length=reglas.MAX_APROBADORES)
    fases: list[FasePedida] | None = Field(None, max_length=reglas.MAX_FASES)
    # Cada archivo que se entrega lleva el SKU del producto (0096, 02/12/2026).
    # None: no cambia (una pantalla de antes no lo manda, y no lo apaga).
    pideSku: bool | None = None
    pedido: PedidoCambiado | None = None


_SIN_PIEZAS_PARA_TILDAR = "Esta tarjeta no tiene piezas para tildar: lo que se pide va en el detalle"


async def _exigir_aprobadores_validos(
    db: AsyncSession, tarea: CalendarioTarea, barra: CalendarioBarra, aprobadores: list[int],
) -> None:
    """La cadena nueva de quiénes aprueban, o un 422 que dice por qué no va."""
    # En una pieza de una agencia de AFUERA, quien la carga (la persona
    # asignada) es del equipo y puede aprobarla (ver `_autor`): es el camino
    # por defecto de «Nueva tarea». Sin esto, «Configurar» y «Más
    # opciones» no dejaban guardar esa tarjeta (revisión del 16/11/2026).
    if tarea.para != "fuera" and tarea.asignado_a_id is not None and tarea.asignado_a_id in aprobadores:
        raise HTTPException(
            status_code=422,
            detail="Quien entrega la pieza no puede estar entre los que la aprueban",
        )
    usuarios = (await db.execute(select(User).where(User.id.in_(aprobadores)))).scalars().all()
    if any(externos.es_externo(u) for u in usuarios):
        # Aprobar es una decisión de la casa: la agencia entrega, no aprueba.
        raise HTTPException(
            status_code=422,
            detail="Una cuenta externa (agencia) no aprueba piezas: elegí a alguien del equipo",
        )
    validos = {u.id for u in usuarios if u.is_active and _puede_ver_el_mundo(u, barra.mundo)}
    if any(a not in validos for a in aprobadores):
        raise HTTPException(
            status_code=422,
            detail=f"Hay aprobadores que no pueden abrir el calendario de {MUNDOS.get(barra.mundo, barra.mundo)}: no verían la pieza",
        )


def _cambiar_el_pedido(tarea: CalendarioTarea, barra: CalendarioBarra, brief: dict, pedido: PedidoCambiado) -> dict:
    """Aplica a la tarea lo que cambió del pedido (H-054) y devuelve el brief
    con el detalle armado como al nacer: lo pedido con sus medidas y, abajo,
    lo escrito (ver reglas.brief_con_el_pedido). Si el nombre de la tarjeta es
    el automático, sigue a lo tildado («… - Banners: Header y Carrito»); uno
    escrito a mano se respeta. ValueError con el mensaje para la persona."""
    cambios = pedido.model_fields_set
    opciones_antes = list(tarea.opciones or [])
    pedido_antes = tipos_de_tarea.descripcion_del_pedido(tarea.tipo, opciones_antes, tarea.detalles)
    if cambios & {"opciones", "detalles"}:
        if tipos_de_tarea.tipo_de(tarea.tipo) is None:
            raise ValueError(_SIN_PIEZAS_PARA_TILDAR)
        opciones = tipos_de_tarea.opciones_validas(
            tarea.tipo, pedido.opciones if "opciones" in cambios else opciones_antes,
        )
        detalles = tipos_de_tarea.detalles_validos(
            tarea.tipo, pedido.detalles if "detalles" in cambios else tarea.detalles, opciones,
        )
        nombre = tipos_de_tarea.nombre_con_las_opciones_nuevas(
            tarea.titulo, sin_accion.nombre_para_texto(barra) or "", tarea.tipo, opciones_antes, opciones,
        )
        if nombre:
            tarea.titulo = nombre
        tarea.opciones, tarea.detalles = opciones, detalles or None
    escrito = None
    if "detalle" in cambios:
        escrito = (pedido.detalle or "").strip()
        # El mismo detalle que se escribió al crearla: el de la ficha de la
        # acción y el de la tarjeta dicen lo mismo.
        tarea.descripcion = escrito or None
    if cambios & {"opciones", "detalles", "detalle"}:
        pedido_nuevo = tipos_de_tarea.descripcion_del_pedido(tarea.tipo, list(tarea.opciones or []), tarea.detalles)
        brief = reglas.brief_con_el_pedido(brief, pedido_antes, pedido_nuevo, escrito)
    if "vence" in cambios:
        poner_vence_a_mano(tarea, pedido.vence)
    return brief


@router.put("/tareas/{tarea_id}/entregas")
async def configurar_entregas(
    tarea_id: str,
    payload: EntregaConfig,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Que la tarea lleve entregas, o cambiarle el pedido, las fases o los
    aprobadores. Lo que ya se trabajó (fases con versiones) no se puede sacar
    ni reordenar: ver `plan_de_fases`. Lo que no viene (el brief, las fases,
    los aprobadores, cada parte del pedido) queda como está."""
    _exigir_gestion_de_tareas(current_user)
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user, bloquear=True)
    # Bloqueada después de la tarea, como en todos lados (ver _entrega_bloqueada).
    entrega = (await db.execute(
        select(CalendarioEntrega).where(CalendarioEntrega.tarea_id == tarea_id).with_for_update()
    )).scalar_one_or_none()
    if entrega is None and (payload.aprobadores is None or payload.fases is None):
        raise HTTPException(
            status_code=422,
            detail="Para que la tarea lleve entregas, elegí las fases y quiénes aprueban",
        )
    try:
        if "brief" in payload.model_fields_set:
            brief = reglas.limpiar_brief(payload.tipoPieza, payload.brief)
        elif entrega is not None and entrega.tipo_pieza == payload.tipoPieza:
            brief = dict(entrega.brief or {})
        else:
            brief = reglas.limpiar_brief(payload.tipoPieza, entrega.brief if entrega else None)
        if payload.pedido is not None:
            brief = _cambiar_el_pedido(tarea, barra, brief, payload.pedido)
        aprobadores = (
            reglas.aprobadores_validos(payload.aprobadores) if payload.aprobadores is not None
            else list(entrega.aprobadores or [])
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if payload.aprobadores is not None:
        await _exigir_aprobadores_validos(db, tarea, barra, aprobadores)

    plan: list[tuple[str | None, str]] | None = None
    if payload.fases is not None:
        existentes = (await db.execute(
            select(CalendarioFase).where(CalendarioFase.tarea_id == tarea_id).order_by(CalendarioFase.orden)
        )).scalars().all()
        con_versiones = {
            fid for (fid,) in (await db.execute(
                select(CalendarioVersion.fase_id).where(CalendarioVersion.tarea_id == tarea_id).distinct()
            )).all()
        }
        try:
            plan = reglas.plan_de_fases(
                [FaseExistente(f.id, f.estado, f.id in con_versiones) for f in existentes],
                [(f.id, f.nombre) for f in payload.fases],
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    turno_antes = entrega.aprobador_de_turno_id if entrega else None
    if entrega is None:
        entrega = CalendarioEntrega(
            tarea_id=tarea_id, tipo_pieza=payload.tipoPieza, brief=brief, aprobadores=aprobadores,
            momento="produccion", ronda=0, creado_por_id=current_user.id, pide_sku=bool(payload.pideSku),
        )
        db.add(entrega)
    else:
        entrega.tipo_pieza = payload.tipoPieza
        entrega.brief = brief
        entrega.aprobadores = aprobadores
        # «Cada archivo lleva el SKU del producto» (02/12/2026). En Destacados
        # lo pide el tipo siempre, se mande lo que se mande (ver requiere_sku).
        if payload.pideSku is not None:
            entrega.pide_sku = payload.pideSku

    if plan is not None:
        por_id = {f.id: f for f in existentes}
        quedan = {i for i, _ in plan if i is not None}
        for f in existentes:
            if f.id not in quedan:
                await db.delete(f)
        for orden, (fid, nombre) in enumerate(plan):
            if fid is None:
                db.add(CalendarioFase(
                    id=reglas.nuevo_id("fa"), tarea_id=tarea_id, orden=orden, nombre=nombre, estado="pendiente",
                ))
            else:
                por_id[fid].orden = orden
                por_id[fid].nombre = nombre
    await db.flush()
    await reglas.recalcular(db, entrega, tarea)

    avisados = 0
    # Si con la cadena nueva la versión que espera ya la aprobaron todos los
    # que quedan (se sacó al que faltaba), se aprueba ahora: si no, nadie
    # podría decidirla y la tarea quedaría trabada.
    if entrega.momento == "revision":
        version = await _ultima_version(db, entrega.fase_actual_id)
        if version is not None and reglas.resultado_de_version(
            aprobadores, await reglas.decisiones_de(db, version.id),
        ) == "aprobada":
            fase = await db.get(CalendarioFase, version.fase_id)
            ahora = datetime.now(timezone.utc)
            version.estado, version.decidida_at = "aprobada", ahora
            fase.estado, fase.aprobada_at = "aprobada", ahora
            await db.flush()
            await reglas.recalcular(db, entrega, tarea)
            for uid in await reglas.destinatarios_de_la_tarjeta(db, tarea, barra.mundo):
                if uid != current_user.id and await reglas.avisar(
                    db, uid, reglas.mensaje_de_aprobada_por_la_cadena(tarea.titulo),
                    reglas.referencia(barra.id, tarea.id, version.id, "aprobada"),
                ):
                    avisados += 1

    # Si con la cadena nueva le toca a otra persona una versión que está
    # esperando, se le avisa (una vez: la referencia lleva la persona).
    if entrega.momento == "revision" and entrega.aprobador_de_turno_id not in (None, turno_antes):
        version = await _ultima_version(db, entrega.fase_actual_id)
        if version is not None:
            nombres = await _nombres(db, [version.subida_por_id])
            if await reglas.avisar(
                db, entrega.aprobador_de_turno_id,
                reglas.mensaje_para_revisar(nombres.get(version.subida_por_id, "La agencia"), tarea.titulo, barra.nombre),
                reglas.referencia(barra.id, tarea.id, version.id, f"revisar-{entrega.aprobador_de_turno_id}"),
            ):
                avisados += 1

    resumen = await _resumen(db, tarea_id)
    rev = await _nueva_revision(db, barra.mundo)
    await db.commit()
    # A quien ve una parte, sin el contador de todos (ver _rev_para).
    return {"id": tarea_id, "rev": _rev_para(current_user, rev), "entrega": resumen, "avisados": avisados}


@router.delete("/tareas/{tarea_id}/entregas")
async def quitar_entregas(
    tarea_id: str,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Que la tarea vuelva a ser una tarea común. Solo si no se entregó nada:
    si no, se perdería la historia de rondas."""
    _exigir_gestion_de_tareas(current_user)
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user, bloquear=True)
    hay = (await db.execute(
        select(func.count()).select_from(CalendarioVersion).where(CalendarioVersion.tarea_id == tarea_id)
    )).scalar_one()
    if hay:
        raise HTTPException(
            status_code=409,
            detail="Ya se mandó algo a aprobar: las entregas no se pueden sacar sin perder la historia",
        )
    await db.execute(delete(CalendarioFase).where(CalendarioFase.tarea_id == tarea_id))
    await db.execute(delete(CalendarioEntrega).where(CalendarioEntrega.tarea_id == tarea_id))
    rev = await _nueva_revision(db, barra.mundo)
    await db.commit()
    return {"id": tarea_id, "rev": _rev_para(current_user, rev), "borrada": True}


async def _a_quien_avisar_lo_entregado(db: AsyncSession, entrega, tarea, barra, usuario: User) -> list[int]:
    """A quién le llega que hay algo nuevo para revisar (una versión, o
    archivos sumados a la que espera): al aprobador que le toca; sin cadena,
    a quien creó la tarea (que la puede decidir como respaldo si tiene
    calendario.tareas).

    Si a quien le tocaría es quien acaba de entregar y no puede decidir sobre
    lo suyo (una pieza de Tienda que se pidió a sí mismo), se les avisa a
    quienes pueden aprobarla como respaldo: si no, quedaba en Esperando
    feedback sin que nadie se enterara. En una pieza de una agencia de afuera
    no hace falta: quien la carga la decide (ver _autor)."""
    destino = entrega.aprobador_de_turno_id or tarea.creado_por_id
    if destino == usuario.id and _autor(tarea, usuario.id) is not None:
        return list(await reglas.gestores_del_mundo(db, barra.mundo, menos=usuario.id))
    return [destino] if destino is not None and destino != usuario.id else []


async def _ultima_version(db: AsyncSession, fase_id: str | None) -> CalendarioVersion | None:
    if fase_id is None:
        return None
    return (await db.execute(
        select(CalendarioVersion).where(CalendarioVersion.fase_id == fase_id)
        .order_by(CalendarioVersion.ronda.desc()).limit(1)
    )).scalar_one_or_none()


# ---------------------------------------------------------------------------
# Leer
# ---------------------------------------------------------------------------

def _autor(tarea, subida_por_id: int | None) -> int | None:
    """De quién es la versión, para la regla "nadie decide sobre lo que subió".

    En una pieza de una agencia de AFUERA de la plataforma quien la sube es
    alguien del equipo que carga lo que le mandaron por mail o WhatsApp: no
    es su trabajo, y es justo quien tiene que poder aprobarlo o pedir
    cambios. Sin esto, quien pedía un mailing y lo cargaba (el camino por
    defecto del formulario) dejaba la tarjeta trabada en Esperando feedback,
    sin que nadie más se enterara."""
    return None if getattr(tarea, "para", None) == "fuera" else subida_por_id


def _puede_decidir(usuario: User, tarea: CalendarioTarea, entrega: CalendarioEntrega,
                   version: CalendarioVersion | None, decisiones: reglas.Decisiones) -> tuple[bool, bool]:
    """(puede decidir, como respaldo). La misma regla que exige el POST."""
    if version is None or version.estado != "revision":
        return False, False
    try:
        _, _, respaldo = reglas.lugar_para_decidir(
            usuario.id, _puede_gestionar_tareas(usuario), list(entrega.aprobadores or []), decisiones,
            _autor(tarea, version.subida_por_id),
        )
        return True, respaldo
    except NoPuedeDecidir:
        return False, False


@router.post("/tareas/{tarea_id}/avisos-leidos")
async def avisos_leidos(
    tarea_id: str,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """La persona abrió la tarjeta: SUS avisos de la campanita de esta tarjeta
    quedan leídos (H-111, 26/11/2026). Devuelve el número de la campanita al
    día para que la pantalla lo cambie en el acto, sin esperar su próxima
    pregunta. Es un POST aparte, no algo que haga el GET de la tarjeta: ese
    se pregunta cada tanto con la tarjeta abierta y no tiene que escribir.

    Mismos controles que `ver_entregas`: de una tarjeta ajena (una cuenta
    externa, otra agencia), el mismo 404 que si no existiera."""
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user)
    if not _puede_ver(current_user, barra.mundo, tarea):
        raise HTTPException(status_code=403, detail="No podés ver esta tarea")
    marcados = await reglas.dar_por_leidos(db, current_user.id, barra.id, tarea.id)
    if marcados:
        await db.commit()
    return {"marcados": marcados, "noLeidos": await no_leidas_de(db, current_user)}


@router.get("/tareas/{tarea_id}/entregas")
async def ver_entregas(
    tarea_id: str,
    huella: str | None = None,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Todo lo de las entregas de una tarea. Las imágenes van por id: se piden
    aparte (ver `ver_imagen`).

    A una cuenta externa (solo de sus tareas, ver `_tarea_y_barra`) no le
    viajan las notas internas de las decisiones, y de las personas solo ve con
    nombre (sin mail) a las de su empresa y a quienes aprueban sus entregas."""
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user)
    if not _puede_ver(current_user, barra.mundo, tarea):
        raise HTTPException(status_code=403, detail="No podés ver esta tarea")
    externo = externos.es_externo(current_user)
    entrega = await db.get(CalendarioEntrega, tarea_id)
    if entrega is None:
        raise HTTPException(status_code=404, detail=_NO_LLEVA)
    # La tarjeta abierta pregunta cada tanto si cambió (Ivan, 20/11/2026: "si
    # se completa una tarea o una entrega y tengo abierta la tarjeta, su estado
    # no se actualiza solo"). Si no cambió nada, la respuesta es una línea.
    actual_huella = await _huella_de_la_tarjeta(db, tarea, barra)
    if huella is not None and huella == actual_huella:
        return {"huella": actual_huella, "sinCambios": True}

    fases = (await db.execute(
        select(CalendarioFase).where(CalendarioFase.tarea_id == tarea_id).order_by(CalendarioFase.orden)
    )).scalars().all()
    versiones = (await db.execute(
        select(CalendarioVersion).where(CalendarioVersion.tarea_id == tarea_id)
        .order_by(CalendarioVersion.created_at, CalendarioVersion.ronda)
    )).scalars().all()
    ids_v = [v.id for v in versiones]
    imagenes: dict[str, list[CalendarioVersionImagen]] = {}
    # Cuánto mide cada imagen guardada (26/11/2026): con eso la revisión
    # compara cada pieza con la anterior de su misma medida (un triple con el
    # triple, no con un genérico) sin pedir ninguna imagen. Sale del
    # principio de los bytes, en esta misma consulta.
    medidas: dict[str, tuple[int, int] | None] = {}
    decisiones: dict[str, list[CalendarioDecision]] = {}
    marcas: dict[str, list[CalendarioMarca]] = {}
    zips: dict[str, dict] = {}
    archivos: dict[str, list[CalendarioVersionArchivo]] = {}
    # El último veredicto de cada archivo (31/12/2026, imagen por imagen).
    veredicto_de: dict[str, CalendarioVeredicto] = {}
    if ids_v:
        for im, cabecera in (await db.execute(
            select(CalendarioVersionImagen,
                   func.substring(CalendarioVersionImagen.datos, 1, reglas.BYTES_PARA_MEDIR, type_=LargeBinary))
            .where(CalendarioVersionImagen.version_id.in_(ids_v))
            .order_by(CalendarioVersionImagen.orden)
        )).all():
            imagenes.setdefault(im.version_id, []).append(im)
            medidas[im.id] = reglas.medidas_de_imagen(cabecera)
        # El ZIP original de cada ronda (19/11/2026): nombre, peso y si se
        # guardó, sin traer los bytes (eso es al bajarlo, ver `bajar_zip`).
        # Desde el 02/12/2026, con el nombre con el que lo subió la agencia y
        # si los archivos de adentro quedaron renombrados (null en los de antes).
        for vid, nombre, tamano, fecha, guardado, original, renombrado in (await db.execute(
            select(CalendarioVersionZip.version_id, CalendarioVersionZip.nombre, CalendarioVersionZip.tamano,
                   CalendarioVersionZip.created_at, CalendarioVersionZip.datos.isnot(None),
                   CalendarioVersionZip.nombre_original, CalendarioVersionZip.renombrado)
            .where(CalendarioVersionZip.version_id.in_(ids_v))
        )).all():
            zips[vid] = {"nombre": nombre, "tamano": tamano, "guardado": bool(guardado),
                         "fecha": fecha.isoformat() if fecha else None, "nombreOriginal": original,
                         "renombrado": renombrado}
        # Los archivos de cada envío con su nombre (0096, 02/12/2026), en el
        # orden del envío. Los de antes no tienen: la lista va vacía.
        for a in (await db.execute(
            select(CalendarioVersionArchivo).where(CalendarioVersionArchivo.version_id.in_(ids_v))
            .order_by(CalendarioVersionArchivo.orden)
        )).scalars():
            archivos.setdefault(a.version_id, []).append(a)
        for f in (await db.execute(
            select(CalendarioVeredicto).where(CalendarioVeredicto.version_id.in_(ids_v)).order_by(CalendarioVeredicto.id)
        )).scalars():
            veredicto_de[f.archivo_id] = f
        for d in (await db.execute(
            select(CalendarioDecision).where(CalendarioDecision.version_id.in_(ids_v))
            .order_by(CalendarioDecision.id)
        )).scalars():
            decisiones.setdefault(d.version_id, []).append(d)
        for m in (await db.execute(
            select(CalendarioMarca).where(CalendarioMarca.version_id.in_(ids_v))
            .order_by(CalendarioMarca.numero)
        )).scalars():
            marcas.setdefault(m.version_id, []).append(m)
    comentarios = (await db.execute(
        select(CalendarioComentario).where(CalendarioComentario.tarea_id == tarea_id)
        .order_by(CalendarioComentario.created_at, CalendarioComentario.id)
    )).scalars().all()

    adjuntos_de_comentarios = await reglas_adjuntos.de_los_comentarios(db, tarea_id) if comentarios else {}

    personas = [tarea.asignado_a_id, tarea.creado_por_id, *list(entrega.aprobadores or [])]
    personas += [c.autor_id for c in comentarios]
    # Los mencionados con @ (01/12/2026): su nombre es lo que se resalta en el
    # comentario. A una cuenta externa le llegan solo los que ve con nombre.
    personas += [m for c in comentarios for m in (c.menciones or []) if isinstance(m, int)]
    personas += [v.subida_por_id for v in versiones]
    personas += [f.abierta_por_id for f in fases]
    personas += [d.aprobador_id for ds in decisiones.values() for d in ds]
    personas += [d.decidido_por_id for ds in decisiones.values() for d in ds]
    personas += [m.autor_id for ms in marcas.values() for m in ms]
    personas += [f.decidido_por_id for f in veredicto_de.values()]
    if externo:
        nombres = await nombres_para_externo(
            db, current_user, personas, await ids_de_aprobadores_de(db, current_user, barra.mundo),
        )
    else:
        nombres = await _nombres(db, personas)

    def decision_json(d: CalendarioDecision) -> dict:
        out = {
            "aprobador": d.aprobador_id, "decididoPor": d.decidido_por_id, "orden": d.orden,
            "decision": d.decision, "comentario": d.comentario,
            "fecha": d.created_at.isoformat() if d.created_at else None,
        }
        # La nota interna, solo al equipo: a la agencia no le viaja ni la clave.
        if not externo:
            out["notaInterna"] = d.nota_interna
        return out

    # Lo que la tarjeta le pone a los nombres (31/12/2026): para el control de
    # cada archivo guardado y para el formulario de entrega.
    contexto = _contexto_de_nomenclatura(tarea, barra)

    def imagen_json(im: CalendarioVersionImagen) -> dict:
        # `archivo`: de qué archivo del envío es (02/12/2026; null en las de antes).
        out = {"id": im.id, "orden": im.orden, "purgada": im.purgada_at is not None, "archivo": im.archivo_id}
        # El tamaño de la imagen guardada (la de 1600 px), si se pudo leer.
        medida = medidas.get(im.id)
        if medida:
            out["ancho"], out["alto"] = medida
        return out

    # Lo arrastrado (31/12/2026) no tiene imágenes propias: son las del
    # archivo que de verdad se subió (veredictos.origen).
    todos_los_archivos = [a for lista in archivos.values() for a in lista]
    anterior_de = {a.id: a.anterior_id for a in todos_los_archivos}
    es_arrastrado = {a.id: a.arrastrado for a in todos_los_archivos}
    imagenes_de_archivo: dict[str, list[CalendarioVersionImagen]] = {}
    for lista in imagenes.values():
        for im in lista:
            if im.archivo_id:
                imagenes_de_archivo.setdefault(im.archivo_id, []).append(im)

    def archivo_json(a: CalendarioVersionArchivo) -> dict:
        # Imagen por imagen (31/12/2026): cómo quedó en este envío
        # («aprobada», «cambios» o null: sin revisar, o revisado como antes),
        # lo que se le escribió (lo ve la agencia) y quién; `veniaAprobada`:
        # es arrastrado y nadie lo volvió a mirar. `anterior`: el archivo de
        # antes que reemplaza (o, arrastrado, el mismo de antes).
        f = veredicto_de.get(a.id)
        return {
            **_archivo_json(a, contexto), "anterior": a.anterior_id, "arrastrado": a.arrastrado,
            "veredicto": f.veredicto if f else None, "comentarioVeredicto": f.comentario if f else None,
            "veredictoPor": f.decidido_por_id if f else None,
            "veredictoEl": f.created_at.isoformat() if f and f.created_at else None,
            "veniaAprobada": bool(f and f.decision_id is None),
        }

    def arrastrado_json(a: CalendarioVersionArchivo) -> dict:
        original = por_imagen.origen(a.id, anterior_de, es_arrastrado)
        return {**archivo_json(a),
                "imagenes": [{**imagen_json(im), "archivo": a.id} for im in imagenes_de_archivo.get(original, [])]}

    def version_json(v: CalendarioVersion) -> dict:
        return {
            "id": v.id, "faseId": v.fase_id, "ronda": v.ronda, "estado": v.estado,
            "subidaPor": v.subida_por_id, "fecha": v.created_at.isoformat() if v.created_at else None,
            "decididaEl": v.decidida_at.isoformat() if v.decidida_at else None,
            "comentario": v.comentario, "link": v.link, "corregidas": list(v.corregidas or []),
            # Las piezas del pedido que no venían en esta ronda y por qué
            # (0087, 21/11/2026): lo ven quien aprueba y la agencia. La lista
            # vacía es que se midió y no faltaba nada; null, que no se pudo
            # medir (o es de antes): no se sabe (H-035).
            "faltan": list(v.faltan) if v.faltan is not None else None, "porQueFaltan": v.por_que_faltan,
            "imagenes": [imagen_json(im) for im in imagenes.get(v.id, [])],
            # Cada archivo del envío con el nombre que le puso la plataforma
            # (02/12/2026): lo ven el equipo y la agencia de la tarjeta, con
            # las mismas reglas que las imágenes. Vacía en los de antes.
            # Con el control de la nomenclatura de cada uno (31/12/2026).
            "archivos": [archivo_json(a) for a in archivos.get(v.id, []) if not a.arrastrado],
            # Lo que viene aprobado de antes (31/12/2026), con las imágenes de
            # su original: no se volvió a mandar. Vacía en los de antes.
            "arrastrados": [arrastrado_json(a) for a in archivos.get(v.id, []) if a.arrastrado],
            # El ZIP que vino con la ronda, si vino: {nombre, tamano, guardado,
            # fecha, nombreOriginal, renombrado}. `guardado` en false: no había
            # lugar (el tope de los ZIP o la base) y no se guardó.
            "zip": zips.get(v.id),
            "decisiones": [decision_json(d) for d in decisiones.get(v.id, [])],
            "marcas": [
                {
                    "id": m.id, "numero": m.numero, "imagenId": m.imagen_id, "x": m.x, "y": m.y,
                    "texto": m.texto, "tipo": m.tipo, "autor": m.autor_id, "corregida": m.corregida,
                    "corregidaEn": m.corregida_en_version_id,
                }
                for m in marcas.get(v.id, [])
            ],
        }

    actual = next((v for v in reversed(versiones) if v.fase_id == entrega.fase_actual_id), None)
    decisiones_actual = [(d.aprobador_id, d.decision) for d in decisiones.get(actual.id, [])] if actual else []
    puede_decidir, como_respaldo = _puede_decidir(current_user, tarea, entrega, actual, decisiones_actual)
    # Archivada sin terminar (cancelada): nadie entrega ni decide hasta que el
    # equipo la saque del archivo (ver `entregar` y `decidir`).
    cancelada = reglas.archivada_sin_terminar(entrega)
    if cancelada:
        puede_decidir, como_respaldo = False, False
    entrega_yo = puede_entregar(current_user, tarea)
    quien = _quien_mueve(current_user, tarea, entrega, puede_decidir)
    columna = reglas.columna_de_entrega(entrega)
    return {
        "huella": actual_huella,
        "tarea": {
            "id": tarea.id, "titulo": tarea.titulo, "descripcion": tarea.descripcion, "estado": tarea.estado,
            "asignadoA": tarea.asignado_a_id, "vence": tarea.vence.isoformat() if tarea.vence else None,
            "creadoPor": tarea.creado_por_id, "responsable": tarea.responsable_id,
            "ancla": tarea.ancla, "anclaDias": tarea.ancla_dias,
            "tipo": tarea.tipo, "opciones": list(tarea.opciones or []), "detalles": dict(tarea.detalles or {}),
            # Lo que se pidió con sus medidas ("Banners: Header (web 1920×416 ·
            # mobile 640×260)"), así quien la hace lo ve sin buscarlo.
            "pedido": tipos_de_tarea.descripcion_del_pedido(tarea.tipo, list(tarea.opciones or []), tarea.detalles),
            # Lo pedido, una pieza por medida ("Header (mobile)" 640×260): con
            # esto la pantalla dice sola, antes de mandar, si falta alguna
            # (21/11/2026, ver tipos_de_tarea.piezas_del_pedido).
            "piezas": tipos_de_tarea.piezas_del_pedido(tarea.tipo, list(tarea.opciones or [])),
            # La base del nombre de un archivo que no es de ninguna pieza
            # («Banners», «Cenefas A4»: 02/12/2026, ver _base_de_los_nombres).
            "nombreBase": _base_de_los_nombres(tarea, barra),
            # La nomenclatura (31/12/2026): el material de la tarjeta, la
            # acción y el mes que llevan los nombres («BANNER-…_Ciberlunes_
            # 2026-11»). La tabla de códigos se pide aparte (GET
            # /calendario/nomenclatura).
            "nomenclatura": contexto,
            "quienLaHace": quien_la_hace(tarea, nombres),
        },
        "accion": {
            "id": barra.id, "mundo": barra.mundo, "nombre": barra.nombre, "color": barra.color,
            "seccion": barra.seccion, "desde": barra.desde.isoformat(), "hasta": barra.hasta.isoformat(),
            **({"sinAccion": True} if sin_accion.es_sin_accion(barra.id) else {}),
        },
        "tipoPieza": entrega.tipo_pieza,
        "brief": entrega.brief or {},
        "aprobadores": list(entrega.aprobadores or []),
        # Si cada archivo que se manda lleva el SKU del producto (02/12/2026),
        # y si lo pide el tipo (Destacados: no se puede apagar desde «Editar»).
        "pideSku": reglas.requiere_sku(tarea, entrega),
        "pideSkuFijo": tipos_de_tarea.pide_sku(tarea.tipo),
        "resumen": await _resumen(db, tarea_id),
        "fases": [
            {
                "id": f.id, "orden": f.orden, "nombre": f.nombre, "estado": f.estado,
                "aprobadaEl": f.aprobada_at.isoformat() if f.aprobada_at else None,
                # Si la abrió una devolución (0072): qué hay que cambiar, quién
                # lo pidió y cuándo (26/11/2026: «Reabierta el 26/11: …»).
                "motivo": f.motivo, "abiertaPor": f.abierta_por_id,
                "abiertaEl": f.created_at.isoformat() if f.created_at else None,
                # La armó la plataforma (la de nacer, la de reabrir o las
                # viejas «Entrega N»): la pantalla no la nombra (26/11/2026).
                "automatica": reglas.es_fase_automatica(f.nombre),
                "versiones": [version_json(v) for v in versiones if v.fase_id == f.id],
            }
            for f in fases
        ],
        "personas": {str(k): v for k, v in nombres.items()},
        "columna": columna,
        "puedo": {
            # Mientras la fase no esté aprobada, también esperando feedback: la
            # nueva reemplaza a la que espera (25/11/2026, "ir y venir").
            "entregar": entrega_yo and entrega.momento in ("produccion", "cambios", "revision") and not cancelada,
            # Sumar archivos a la versión que espera, mientras nadie la decidió.
            "sumar": (
                entrega_yo and not cancelada and actual is not None and actual.estado == "revision"
                and not decisiones_actual and len(imagenes.get(actual.id, [])) < MAX_IMAGENES
            ),
            "decidir": puede_decidir,
            "comoRespaldo": como_respaldo,
            "configurar": _puede_gestionar_tareas(current_user),
            # Devolver una pieza ya aprobada, con un texto: abre otra fase (0072).
            "devolver": not externo and reglas.puede_devolver(
                current_user.id, _puede_gestionar_tareas(current_user), list(entrega.aprobadores or []), entrega.momento,
            ),
            # A qué columnas del tablero la puede llevar (ver reglas.movimiento).
            "mover": reglas.destinos_posibles(
                columna, quien, hay_versiones=bool(versiones), vuelve_a=reglas.columna_al_desarchivar(entrega),
            ),
            # Si le mostramos lo que encontró la IA en la versión en curso (el
            # front la pide aparte, y el servidor lo vuelve a controlar ahí).
            "verRevisionIA": puede_ver_revision(current_user, entrega, tarea, actual),
        },
        "limites": {
            "imagenes": MAX_IMAGENES, "bytesImagen": MAX_BYTES_IMAGEN, "marcas": MAX_MARCAS,
            # El ZIP que se suma a la entrega para que lo revise la IA (19/11/2026).
            "bytesZip": materiales.MAX_BYTES_ZIP,
        },
        # La conversación de la tarjeta, al costado como en Trello (0073).
        # Con lo que tiene adjuntado cada uno (0095, 01/12/2026).
        "comentarios": [_comentario_json(c, current_user, nombres, adjuntos_de_comentarios.get(c.id))
                        for c in comentarios],
        # Los archivos del pedido (0089, 24/11/2026: "deberíamos poder
        # adjuntar archivos, como el Excel"). Se bajan aparte
        # (routes/adjuntos.py).
        "adjuntos": await reglas_adjuntos.lista(
            db, tarea, current_user.id, gestiona=_puede_gestionar_tareas(current_user),
            pide=puede_pedir_piezas(current_user),
        ),
        "puedoAdjuntar": reglas_adjuntos.puede_adjuntar(
            current_user.id, tarea.creado_por_id, gestiona=_puede_gestionar_tareas(current_user),
            pide=puede_pedir_piezas(current_user),
        ),
    }


@router.get("/archivos/{archivo_id}/historial")
async def historial_del_archivo(
    archivo_id: str,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """La historia de una pieza (0142, Ivan, 31/12/2026: «con el botoncito de
    un reloj, dentro de esa imagen, veo el histórico de esa imagen»): cada vez
    que se mandó, del primero al último, con la fecha, quién lo mandó, cómo
    quedó cada vez («Aprobada», «Con cambios», quién y cuándo), sus marcas y
    lo que se le escribió. Lo arrastrado aparece como «siguió aprobada» (no se
    volvió a mandar) y lo que la agencia reemplazó antes de que lo revisaran,
    también: nada se borra.

    Mismas reglas que la tarjeta (`ver_entregas`): una cuenta externa, solo de
    sus tarjetas (de otra, el 404 de algo que no existe), y de las personas
    solo con nombre las de su empresa y quienes aprueban."""
    archivo = await db.get(CalendarioVersionArchivo, archivo_id)
    if archivo is None:
        raise HTTPException(status_code=404, detail="Ese archivo ya no existe")
    tarea, barra = await _tarea_y_barra(db, archivo.tarea_id, current_user)
    if not _puede_ver(current_user, barra.mundo, tarea):
        raise HTTPException(status_code=403, detail="No podés ver esta tarea")
    filas = (await db.execute(
        select(CalendarioVersionArchivo, CalendarioVersion)
        .join(CalendarioVersion, CalendarioVersion.id == CalendarioVersionArchivo.version_id)
        .where(CalendarioVersionArchivo.tarea_id == tarea.id)
        .order_by(CalendarioVersion.created_at, CalendarioVersion.ronda, CalendarioVersionArchivo.orden)
    )).all()
    anterior_de = {a.id: a.anterior_id for a, _ in filas}
    es_arrastrado = {a.id: a.arrastrado for a, _ in filas}
    de_la_pieza = set(por_imagen.linaje(archivo_id, anterior_de))
    entradas = [(a, v) for a, v in filas if a.id in de_la_pieza]
    original_de = {a.id: por_imagen.origen(a.id, anterior_de, es_arrastrado) for a, _ in entradas}

    imagenes_de: dict[str, list[CalendarioVersionImagen]] = {}
    for im in (await db.execute(
        select(CalendarioVersionImagen).where(CalendarioVersionImagen.archivo_id.in_(list(set(original_de.values()))))
        .order_by(CalendarioVersionImagen.orden)
    )).scalars():
        imagenes_de.setdefault(im.archivo_id, []).append(im)
    veredictos_de: dict[str, list[CalendarioVeredicto]] = {}
    for f in (await db.execute(
        select(CalendarioVeredicto).where(CalendarioVeredicto.archivo_id.in_(list(de_la_pieza))).order_by(CalendarioVeredicto.id)
    )).scalars():
        veredictos_de.setdefault(f.archivo_id, []).append(f)
    ids_imagenes = {im.id for lista in imagenes_de.values() for im in lista}
    marcas_de: dict[tuple[str, str], list[CalendarioMarca]] = {}
    if ids_imagenes:
        for m in (await db.execute(
            select(CalendarioMarca).where(
                CalendarioMarca.version_id.in_(list({v.id for _, v in entradas})), CalendarioMarca.imagen_id.in_(list(ids_imagenes)),
            ).order_by(CalendarioMarca.numero)
        )).scalars():
            marcas_de.setdefault((m.version_id, m.imagen_id), []).append(m)

    personas = [v.subida_por_id for _, v in entradas]
    personas += [f.decidido_por_id for lista in veredictos_de.values() for f in lista]
    personas += [m.autor_id for lista in marcas_de.values() for m in lista]
    if externos.es_externo(current_user):
        nombres = await nombres_para_externo(
            db, current_user, personas, await ids_de_aprobadores_de(db, current_user, barra.mundo),
        )
    else:
        nombres = await _nombres(db, personas)

    contexto = _contexto_de_nomenclatura(tarea, barra)

    def entrada(a: CalendarioVersionArchivo, v: CalendarioVersion) -> dict:
        imagenes = imagenes_de.get(original_de[a.id], [])
        return {
            "archivo": {**_archivo_json(a, contexto), "anterior": a.anterior_id, "arrastrado": a.arrastrado},
            "envio": {"id": v.id, "faseId": v.fase_id, "ronda": v.ronda, "estado": v.estado,
                      "fecha": v.created_at.isoformat() if v.created_at else None, "subidaPor": v.subida_por_id},
            "imagenes": [{"id": im.id, "orden": im.orden, "purgada": im.purgada_at is not None} for im in imagenes],
            "veredictos": [
                {"veredicto": f.veredicto, "comentario": f.comentario, "por": f.decidido_por_id,
                 "fecha": f.created_at.isoformat() if f.created_at else None,
                 # Sin decisión: es el de lo arrastrado («venía aprobada»).
                 "venia": f.decision_id is None}
                for f in veredictos_de.get(a.id, [])
            ],
            "marcas": [
                {"id": m.id, "numero": m.numero, "imagenId": m.imagen_id, "x": m.x, "y": m.y, "texto": m.texto,
                 "corregida": m.corregida}
                for im in imagenes for m in marcas_de.get((v.id, im.id), [])
            ],
            "esEste": a.id == archivo_id,
        }

    return {
        "archivo": archivo_id, "pieza": archivo.pieza,
        "entradas": [entrada(a, v) for a, v in entradas],
        "personas": {str(k): n for k, n in nombres.items()},
    }


def huella_de(*valores) -> str:
    """Un resumen corto de unos valores: cambia si cambia cualquiera. Pura."""
    return hashlib.sha1(repr(valores).encode("utf-8")).hexdigest()[:16]


async def _huella_de_la_tarjeta(db: AsyncSession, tarea, barra) -> str:
    """Lo que, si cambia, cambia lo que se ve en la tarjeta: la tarea (estado,
    nombre, vencimiento, responsable), la acción, la entrega (cada movimiento
    le toca `updated_at`: entregar, decidir, mover, archivar) y cuántas rondas,
    decisiones, marcas y comentarios hay, con la última de cada una. Una sola
    consulta chica: es lo que se pregunta cada pocos segundos mientras la
    tarjeta está abierta, en vez de traerla entera."""
    t = tarea.id
    def cuantos_y_ultimo(modelo, columna):
        return (
            select(func.count()).select_from(modelo).where(modelo.tarea_id == t).scalar_subquery(),
            select(func.max(columna)).where(modelo.tarea_id == t).scalar_subquery(),
        )
    decisiones = (
        select(func.count(CalendarioDecision.id), func.max(CalendarioDecision.id))
        .join(CalendarioVersion, CalendarioVersion.id == CalendarioDecision.version_id)
        .where(CalendarioVersion.tarea_id == t)
    ).subquery()
    # Los archivos del pedido (0089).
    adjuntos = cuantos_y_ultimo(CalendarioAdjunto, CalendarioAdjunto.id)
    fila = (await db.execute(select(
        select(CalendarioEntrega.updated_at).where(CalendarioEntrega.tarea_id == t).scalar_subquery(),
        select(CalendarioEntrega.momento).where(CalendarioEntrega.tarea_id == t).scalar_subquery(),
        *cuantos_y_ultimo(CalendarioVersion, CalendarioVersion.created_at),
        *cuantos_y_ultimo(CalendarioComentario, CalendarioComentario.created_at),
        *cuantos_y_ultimo(CalendarioMarca, CalendarioMarca.created_at),
        *decisiones.c,
        *adjuntos,
    ))).one()
    return huella_de(
        tuple(fila), tarea.estado, tarea.titulo, tarea.vence, tarea.asignado_a_id, tarea.descripcion,
        barra.nombre, barra.desde, barra.hasta, barra.color,
    )


def _comentario_json(c: CalendarioComentario, usuario: User, nombres: dict, adjuntos: list | None = None) -> dict:
    return {
        "id": c.id, "autor": c.autor_id, "autorNombre": nombres.get(c.autor_id) if c.autor_id else None,
        "texto": c.texto, "fecha": c.created_at.isoformat() if c.created_at else None,
        "mio": c.autor_id is not None and c.autor_id == usuario.id,
        # A qué comentario responde y a quiénes menciona (0095, 01/12/2026).
        "respuestaA": c.respuesta_a_id,
        "menciones": [m for m in (c.menciones or []) if isinstance(m, int)],
        # Lo adjuntado (0095): [{id, nombre, tipo, tamano}], sin los bytes. Se
        # baja por /calendario/adjuntos/{id}, con las reglas de la tarjeta.
        "adjuntos": list(adjuntos or []),
    }


async def _mencionables(db: AsyncSession, usuario: User, ven: list[User], mundo: str) -> dict[int, str]:
    """De quienes ven la tarjeta (`reglas.quienes_ven_la_tarjeta`), a quiénes
    puede nombrar `usuario` con @, con el nombre que ve: id -> nombre.

    Alguien del equipo, a todos (las cuentas de la agencia de la tarjeta
    incluidas). Una cuenta externa, solo a quienes ya ve con nombre en la
    tarjeta: los de su empresa y quienes aprueban sus entregas, sin mail
    (`ve_el_nombre`, como /calendario/personas). Nunca a alguien de otra
    agencia: esa no ve la tarjeta, y tampoco la vería con nombre."""
    if not ven:
        return {}
    if externos.es_externo(usuario):
        aprobadores = await ids_de_aprobadores_de(db, usuario, mundo)
        return {u.id: nombre_sin_mail(u) for u in ven if ve_el_nombre(usuario, u, aprobadores)}
    return {u.id: (u.full_name or u.email) for u in ven}


@router.get("/tareas/{tarea_id}/mencionables")
async def mencionables(
    tarea_id: str,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """A quiénes se puede mencionar con @ en los comentarios de la tarjeta
    (Ivan, 01/12/2026: «la opción de poder arrobar también debe de estar»):
    las personas que pueden abrirla (`reglas.puede_ver_la_tarjeta`) y que
    quien pregunta puede nombrar (`_mencionables`), menos ella misma. Solo id
    y nombre; a alguien del equipo, también de qué empresa es una cuenta de
    la agencia. Mismos controles que `ver_entregas`: de una tarjeta ajena, el
    mismo 404 que si no existiera.

    La lista ayuda a escribir; lo que vale es lo que controla `comentar` con
    la misma regla al guardar."""
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user)
    if not _puede_ver(current_user, barra.mundo, tarea):
        raise HTTPException(status_code=403, detail="No podés ver esta tarea")
    entrega = await db.get(CalendarioEntrega, tarea.id)
    if entrega is None:
        raise HTTPException(status_code=404, detail=_NO_LLEVA)
    ven = await reglas.quienes_ven_la_tarjeta(db, tarea, barra, entrega)
    nombres = await _mencionables(db, current_user, ven, barra.mundo)
    externo = externos.es_externo(current_user)
    out = []
    for u in ven:
        if u.id == current_user.id or u.id not in nombres:
            continue
        persona = {"id": u.id, "nombre": nombres[u.id]}
        if not externo and externos.es_externo(u) and u.empresa:
            persona["empresa"] = u.empresa
        out.append(persona)
    return sorted(out, key=lambda p: (p["nombre"].casefold(), p["id"]))


class _Comentario(BaseModel):
    id: str = Field(..., pattern=_ID)
    texto: str = Field("", max_length=2000)
    # Responder y mencionar (01/12/2026). `respuestaA`: el comentario de esta
    # tarjeta al que responde. `menciones`: los ids que eligió en la lista de
    # @; se controlan uno por uno al guardar (ver `comentar`).
    respuestaA: str | None = Field(None, pattern=_ID)
    menciones: list[int] = Field(default_factory=list, max_length=reglas.MAX_MENCIONES)


class ComentarioNuevo(_Comentario):
    texto: str = Field(..., max_length=2000)

    @field_validator("texto")
    @classmethod
    def _con_texto(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Escribí el comentario")
        return v


class ComentarioConArchivos(_Comentario):
    """Lo mismo, con archivos (01/12/2026): el texto puede ir vacío, el
    comentario puede ser solo la foto o el Excel."""

    @field_validator("texto")
    @classmethod
    def _sin_espacios(cls, v: str) -> str:
        return v.strip()


@router.post("/tareas/{tarea_id}/comentarios", status_code=201)
@limiter.limit("30/minute")
async def comentar(
    tarea_id: str,
    payload: ComentarioNuevo,
    request: Request,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Un comentario en la tarjeta (17/11/2026: "como tiene Trello en un
    costado, para poder explicar cambios"). Lo escribe cualquiera que ve la
    tarjeta: el equipo y el tablero al que va. Le llega a la campanita de los
    que la siguen: quien la hace (todo el tablero, si es de una agencia),
    quien la pidió, quienes la aprueban y quien la lleva por Tienda (su
    responsable, 0090; antes, quien llevaba la tarea de la que colgaba).
    Nunca a quien comentó.

    Responder y mencionar (Ivan, 01/12/2026: «responder a los comentarios y
    eso arrobe a la persona respondida, y la opción de poder arrobar»):

    - `respuestaA` tiene que ser un comentario de esta misma tarjeta (si no,
      422). A quien escribió ese le llega «te respondió», si todavía puede
      ver la tarjeta.
    - De `menciones` quedan solo los que ven la tarjeta, los que quien
      escribe puede nombrar (una agencia, a los de su empresa y a quienes
      aprueban sus entregas: nunca a otra agencia) y cuyo «@nombre» está en
      el texto (`reglas.menciones_validas`). Lo demás se ignora: no se confía
      en la pantalla.
    - A cada mencionado le llega «te mencionó», también por mail si los
      tiene prendidos. Un solo aviso por persona: el mencionado (o a quien le
      respondieron) no recibe además el «comentó en» de los que la siguen.

    Con archivos, `comentar_con_archivos` (la misma regla, en multipart)."""
    return await _guardar_comentario(db, tarea_id, current_user, payload, [])


@router.post("/tareas/{tarea_id}/comentarios/con-archivos", status_code=201)
@limiter.limit("20/minute")
async def comentar_con_archivos(
    tarea_id: str,
    request: Request,
    datos: str = Form(..., max_length=20_000),
    archivos: list[UploadFile] = File(...),
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Un comentario con archivos adjuntos (Ivan, 01/12/2026, mostrando
    «Comentarios y actividad»: «acá tendrías que poner adjunto también»).
    Multipart: `datos` es lo mismo que el JSON de `comentar` (id, texto,
    respuestaA, menciones) y `archivos`, de uno a
    MAX_ADJUNTOS_POR_COMENTARIO. El texto puede ir vacío.

    Es el sistema de adjuntos del pedido (0089, app/services/adjuntos.py), no
    otro: los mismos tipos y el mismo control de lo que tienen adentro, hasta
    10 MB cada uno y el tope de todos los adjuntos y de la base
    (`adjuntos.exigir_lugar`). Las imágenes ya llegan comprimidas del
    navegador. Se guarda todo junto o nada: si un archivo no va, no queda ni
    el comentario. Lo escribe y lo baja quien ve la tarjeta, como el
    comentario."""
    try:
        payload = ComentarioConArchivos.model_validate_json(datos)
    except ValidationError as exc:
        primero = exc.errors()[0] if exc.errors() else {}
        mensaje = str(primero.get("msg") or "El comentario no se pudo leer").removeprefix("Value error, ")
        raise HTTPException(status_code=422, detail=mensaje)
    return await _guardar_comentario(db, tarea_id, current_user, payload, archivos)


async def _guardar_comentario(
    db: AsyncSession, tarea_id: str, current_user: User, payload: _Comentario, archivos: list[UploadFile],
) -> dict:
    """Lo de `comentar` y `comentar_con_archivos`: ver sus explicaciones."""
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user)
    if not _puede_ver(current_user, barra.mundo, tarea):
        raise HTTPException(status_code=403, detail="No podés ver esta tarea")
    entrega = await db.get(CalendarioEntrega, tarea.id)
    if entrega is None:
        raise HTTPException(status_code=404, detail=_NO_LLEVA)
    ya = await db.get(CalendarioComentario, payload.id)
    if ya is not None:
        if ya.tarea_id != tarea.id:
            raise HTTPException(status_code=409, detail="Ese comentario ya existe en otra tarjeta")
        # Un reintento (se cortó la conexión después de guardarlo): lo que
        # quedó, con sus archivos, sin volver a subirlos ni a avisar.
        suyos = (await reglas_adjuntos.de_los_comentarios(db, tarea.id)).get(ya.id)
        return {
            "id": ya.id, "comentario": _comentario_json(ya, current_user, await _nombres(db, [ya.autor_id]), suyos),
            "avisados": 0,
        }

    # Los archivos se controlan todos antes de guardar nada (01/12/2026).
    if len(archivos) > reglas_adjuntos.MAX_ADJUNTOS_POR_COMENTARIO:
        raise HTTPException(
            status_code=422,
            detail=f"Hasta {reglas_adjuntos.MAX_ADJUNTOS_POR_COMENTARIO} archivos por comentario.",
        )
    leidos: list[tuple[str, str, bytes]] = []
    for archivo in archivos:
        # Uno más que el máximo: alcanza para saber que se pasó sin leer un
        # archivo gigante entero.
        contenido = await archivo.read(reglas_adjuntos.MAX_BYTES_ADJUNTO + 1)
        try:
            nombre, tipo = reglas_adjuntos.validar(archivo.filename, contenido, reglas_adjuntos.MAX_BYTES_ADJUNTO)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        leidos.append((nombre, tipo, contenido))
    if not payload.texto and not leidos:
        raise HTTPException(status_code=422, detail="Escribí el comentario o adjuntá un archivo")
    if leidos:
        await reglas_adjuntos.exigir_lugar(db, sum(len(c) for _, _, c in leidos))

    original = None
    if payload.respuestaA:
        original = await db.get(CalendarioComentario, payload.respuestaA)
        # Uno de otra tarjeta, para esta no existe: el mismo mensaje.
        if original is None or original.tarea_id != tarea.id:
            raise HTTPException(
                status_code=422, detail="El comentario al que respondías ya no está en esta tarjeta",
            )
    # Quiénes de los nombrados (y a quién le responde) ven la tarjeta, en una
    # sola consulta: la lista de la pantalla no alcanza (01/12/2026).
    pedidos = [m for m in payload.menciones if m != current_user.id]
    respondido_id = original.autor_id if original is not None else None
    ven = await reglas.quienes_ven_la_tarjeta(
        db, tarea, barra, entrega, ids=[*pedidos, *([respondido_id] if respondido_id is not None else [])],
    )
    menciones = reglas.menciones_validas(
        pedidos, payload.texto, await _mencionables(db, current_user, ven, barra.mundo), current_user.id,
    )
    # A quien le responden le llega aunque quien escribe no lo vea con nombre
    # (la agencia que le contesta a «Alguien del equipo»): alcanza con que
    # pueda ver la tarjeta.
    respondido = respondido_id if respondido_id in {u.id for u in ven} else None

    comentario = CalendarioComentario(
        id=payload.id, tarea_id=tarea.id, autor_id=current_user.id, texto=payload.texto,
        respuesta_a_id=original.id if original is not None else None, menciones=menciones or None,
    )
    db.add(comentario)
    await db.flush()
    await db.refresh(comentario)
    adjuntos = []
    # Cada uno con su hora, un microsegundo después del anterior: en la misma
    # transacción now() es la misma para todos, y se leen en el orden en que
    # se adjuntaron (ver adjuntos.de_los_comentarios).
    ahora = datetime.now(timezone.utc)
    # Al Drive, con la referencia en `datos` (o los bytes si el Drive no anda): adjuntos.para_la_columna.
    en_la_columna = await reglas_adjuntos.para_la_columna(leidos) if leidos else []
    for orden_del_archivo, (nombre, tipo, contenido) in enumerate(leidos):
        adjunto = CalendarioAdjunto(
            id=reglas_adjuntos.nuevo_id(), tarea_id=tarea.id, comentario_id=comentario.id, nombre=nombre,
            tipo_mime=tipo, tamano=len(contenido), datos=en_la_columna[orden_del_archivo],
            subido_por_id=current_user.id,
            created_at=ahora + timedelta(microseconds=orden_del_archivo),
        )
        db.add(adjunto)
        adjuntos.append({"id": adjunto.id, "nombre": nombre, "tipo": tipo, "tamano": len(contenido)})
    if adjuntos:
        await db.flush()

    # Lo que dice el aviso: el texto o, si es solo archivos, cuáles.
    dice = payload.texto or reglas_adjuntos.resumen_de_adjuntos([a["nombre"] for a in adjuntos])
    siguen = list(await reglas.destinatarios_de_la_tarjeta(db, tarea, barra.mundo))
    siguen += [tarea.creado_por_id, tarea.responsable_id, *list(entrega.aprobadores or [])]
    personales, comunes = reglas.avisos_del_comentario(current_user.id, siguen, menciones, respondido)
    avisados = 0
    for uid, tipo in personales.items():
        mensaje = reglas.mensaje_de_mencion(current_user.full_name, tarea.titulo, dice, respuesta=tipo == "respuesta")
        referencia = reglas.referencia(barra.id, tarea.id, comentario.id, reglas.evento_de_mencion(uid))
        if await reglas.avisar(db, uid, mensaje, referencia, por_mail=True):
            avisados += 1
    mensaje = reglas.mensaje_de_comentario(current_user.full_name, tarea.titulo, dice)
    referencia = reglas.referencia(barra.id, tarea.id, comentario.id, "comentario")
    for uid in comunes:
        if await reglas.avisar(db, uid, mensaje, referencia):
            avisados += 1
    await db.commit()
    nombres = await _nombres(db, [current_user.id])
    return {
        "id": comentario.id, "comentario": _comentario_json(comentario, current_user, nombres, adjuntos),
        "avisados": avisados,
    }


def _exigir_ver_archivos(
    usuario: User, tarea: CalendarioTarea, barra: CalendarioBarra, entrega: CalendarioEntrega | None, *,
    no_existe: str, no_podes: str,
) -> None:
    """Quién ve los archivos de una versión (sus imágenes y su ZIP original):
    lo mismo que la tarea (`_tarea_y_barra`). Una cuenta externa, solo los de
    sus tarjetas; nadie, los de una acción fuera de su alcance que no sea una
    tarjeta suya. Lo demás, el mismo 404 (`no_existe`) que algo que no
    existe; sin el calendario del mundo, 403 (`no_podes`)."""
    propia = entrega is not None and reglas.es_tarjeta_propia(usuario, tarea, entrega)
    if externos.es_externo(usuario) and not propia:
        raise HTTPException(status_code=404, detail=no_existe)
    if not propia and not alcance.toca(barra.desde, barra.hasta, alcance.ventana_de(usuario)):
        raise HTTPException(status_code=404, detail=no_existe)
    # Una cuenta externa llega acá solo con una tarjeta suya (arriba).
    exigir_mundo(usuario, barra.mundo, propio=True)
    if not _puede_ver(usuario, barra.mundo, tarea):
        raise HTTPException(status_code=403, detail=no_podes)


def _de_la_version(columnas: tuple, tabla, *, por, valor):
    """La consulta de un archivo de una versión con su tarea, su acción y su
    entrega (para `_exigir_ver_archivos`), en una sola ida a la base."""
    return (
        select(*columnas, CalendarioTarea, CalendarioBarra, CalendarioEntrega)
        .select_from(tabla)
        .join(CalendarioVersion, CalendarioVersion.id == tabla.version_id)
        .join(CalendarioTarea, CalendarioTarea.id == CalendarioVersion.tarea_id)
        .join(CalendarioBarra, CalendarioBarra.id == CalendarioTarea.barra_id)
        .join(CalendarioEntrega, CalendarioEntrega.tarea_id == CalendarioTarea.id, isouter=True)
        .where(por == valor)
    )


@router.get("/entregas/imagenes/{imagen_id}")
async def ver_imagen(
    imagen_id: str,
    tam: Literal["mini", "grande"] = "grande",
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Una imagen de una versión. Viaja con la sesión (el front la pide por
    axios y arma una URL local), no con un link público: una pieza sin
    lanzar no puede quedar abierta a quien tenga el link."""
    fila = (await db.execute(_de_la_version(
        (CalendarioVersionImagen.tipo_mime, CalendarioVersionImagen.tipo_mime_miniatura),
        CalendarioVersionImagen, por=CalendarioVersionImagen.id, valor=imagen_id,
    ))).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Esa imagen ya no existe")
    tipo, tipo_mini, tarea, barra, entrega = fila
    _exigir_ver_archivos(current_user, tarea, barra, entrega,
                         no_existe="Esa imagen ya no existe", no_podes="No podés ver esta imagen")
    columna = CalendarioVersionImagen.miniatura if tam == "mini" else CalendarioVersionImagen.datos
    datos = (await db.execute(select(columna).where(CalendarioVersionImagen.id == imagen_id))).scalar_one_or_none()
    if datos is None:
        # Venció: los bytes se borran a los 30 días de terminada la acción
        # (120 la versión final). La versión, sus marcas y decisiones quedan.
        raise HTTPException(
            status_code=410,
            detail="Esta imagen ya se borró: se guardan hasta un tiempo después de terminada la acción.",
        )
    return Response(
        content=datos,
        media_type=tipo_mini if tam == "mini" else tipo,
        headers={
            # Una imagen no cambia nunca (cada versión es nueva): el navegador
            # la guarda y no la vuelve a pedir.
            "Cache-Control": "private, max-age=31536000, immutable",
            # Ya viene comprimida: que el GZip de la app no la vuelva a comprimir.
            "Content-Encoding": "identity",
        },
    )


def _adjunto(nombre: str) -> str:
    """El Content-Disposition para bajar un archivo con su nombre, también
    con tildes y ñ (filename* va en UTF-8; filename, para los viejos)."""
    plano = "".join(c if 32 <= ord(c) < 127 and c not in '"\\' else "_" for c in nombre) or "archivo.zip"
    return f"attachment; filename=\"{plano}\"; filename*=UTF-8''{quote(nombre, safe='')}"


# El ZIP se manda de a partes de 1 MB (revisión del 19/11/2026): leerlo entero
# para bajarlo eran unos 80 MB de memoria por un ZIP de 40, retenidos mientras
# viajaba, y nada frenaba varias bajadas a la vez en los 512 MB del servidor.
_PARTE_DEL_ZIP = 1024 * 1024


async def _partes_del_zip(version_id: str, largo: int):
    """Los `largo` bytes del ZIP de una ronda, de a `_PARTE_DEL_ZIP`, cada
    parte con un `substring` en la base: en memoria hay una parte por vez.

    Corre mientras se manda la respuesta, así que lee con su propia sesión y
    la cierra al terminar: la del pedido (get_db) no se usa acá, y los
    permisos ya los miró `bajar_zip` con ella. Después de cada parte termina
    la transacción (solo leyó) y la conexión vuelve al pool: una bajada lenta
    no deja una conexión de la base tomada mientras el navegador recibe."""
    async with AsyncSessionLocal() as db:
        enviados = 0
        while enviados < largo:
            parte = (await db.execute(
                select(func.substring(CalendarioVersionZip.datos, enviados + 1, _PARTE_DEL_ZIP, type_=LargeBinary))
                .where(CalendarioVersionZip.version_id == version_id)
            )).scalar_one_or_none()
            await db.commit()
            if not parte:
                # Se borró mientras bajaba (alguien borró la tarea): se corta
                # acá, y el navegador da la bajada por fallida porque no llegó
                # todo lo que anunció el Content-Length.
                logger.warning("entregas: el ZIP de la versión %s se borró mientras se bajaba (%d de %d bytes)",
                               version_id, enviados, largo)
                return
            enviados += len(parte)
            yield parte


@router.get("/versiones/{version_id}/zip")
@limiter.limit("10/minute")
async def bajar_zip(
    request: Request,
    version_id: str,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """El ZIP original de una ronda, tal cual lo mandó la agencia (19/11/2026,
    Ivan: "cuando lo subís deberías de subir la carpeta comprimida"). Lo bajan
    el equipo y la agencia con las mismas reglas que las imágenes de esa
    versión (`_exigir_ver_archivos`), y viaja con la sesión, como ellas: una
    pieza sin lanzar no queda abierta a quien tenga un link.

    Con un tope por persona y por minuto: un ZIP pesa hasta 40 MB y cada
    bajada sale de la base (Supabase gratis tiene un tope de transferencia por
    mes); una pantalla que reintentara sola no tiene que poder gastarlo.

    Se manda de a partes (`_partes_del_zip`), con lo que pesa en el
    Content-Length: el navegador muestra el avance y sabe si llegó entero."""
    # Lo que pesa lo guardado (NULL si no se guardó): es lo que se manda.
    fila = (await db.execute(_de_la_version(
        (CalendarioVersionZip.nombre, func.octet_length(CalendarioVersionZip.datos)),
        CalendarioVersionZip, por=CalendarioVersionZip.version_id, valor=version_id,
    ))).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Ese envío no tiene un ZIP")
    nombre, largo, tarea, barra, entrega = fila
    _exigir_ver_archivos(current_user, tarea, barra, entrega,
                         no_existe="Ese envío no tiene un ZIP", no_podes="No podés ver este envío")
    if largo is None:
        raise HTTPException(
            status_code=404,
            detail="El ZIP de este envío no se guardó porque no había lugar en la base: pedile el link a quien la hace.",
        )
    if largo < almacen.TOPE_REFERENCIA:
        # Desde el 01/01/2027 (lo aprobado al Drive) el ZIP va al Drive del
        # almacén y acá queda la referencia: sale de ahí, comprobado contra su
        # huella (503 si el Drive no contesta, 404 si ya no está).
        valor = (await db.execute(
            select(CalendarioVersionZip.datos).where(CalendarioVersionZip.version_id == version_id)
        )).scalar_one_or_none()
        if almacen.es_referencia(valor):
            await db.close()
            return Response(
                content=await almacen.leer_para_servir(valor),
                media_type="application/zip",
                headers={
                    "Content-Disposition": _adjunto(nombre),
                    "Cache-Control": "private, max-age=31536000, immutable",
                    "Content-Encoding": "identity",
                },
            )
    # La sesión del pedido ya no hace falta: se suelta su conexión antes de
    # mandar (FastAPI la cierra recién cuando termina la bajada).
    await db.close()
    return StreamingResponse(
        _partes_del_zip(version_id, largo),
        media_type="application/zip",
        headers={
            "Content-Disposition": _adjunto(nombre),
            "Content-Length": str(largo),
            # El ZIP de una ronda no cambia nunca (cada ronda es nueva).
            "Cache-Control": "private, max-age=31536000, immutable",
            # Ya viene comprimido: que el GZip de la app no lo vuelva a comprimir.
            "Content-Encoding": "identity",
        },
    )


# ---------------------------------------------------------------------------
# Entregar
# ---------------------------------------------------------------------------

# El nombre de cada archivo que sube la agencia (02/12/2026). Ivan: «los
# nombres de los archivos deben ser descriptivos realmente de lo que son esos
# banners: automáticamente tenés que crearle las medidas, asignarlo al tamaño
# que dé y ponerle el nombre del tipo de banner (…) Hartos de que nos manden
# con cualquier nombre». Cada imagen, suelta o del ZIP, se mide en su tamaño
# original, se asigna a una pieza del pedido y se nombra
# («Header (web) 1920x416.png»); el ZIP se guarda ya renombrado y cada archivo
# queda anotado (calendario_version_archivos). En las tarjetas que piden el
# SKU (Destacados), sin un SKU válido en cada archivo no se manda. Lo arma
# app/services/nombres_de_archivos.py; la pantalla muestra lo mismo mientras
# se carga, pero manda lo que mide el servidor.

def _base_de_los_nombres(tarea: CalendarioTarea, barra: CalendarioBarra) -> str:
    """La base del nombre de un archivo que no es de ninguna pieza del pedido
    (ver tipos_de_tarea.base_generica)."""
    return tipos_de_tarea.base_generica(
        tarea.tipo, list(tarea.opciones or []), tarea.titulo, sin_accion.nombre_para_texto(barra),
    )


def _nombre_del_zip(tarea: CalendarioTarea, barra: CalendarioBarra, contexto: dict | None = None) -> str:
    """«Ciberlunes - Banners - 02-12-2026.zip»: la acción y el tipo (sin lo
    tildado; sin tipo o con «Otro», el título) y el día del envío en Montevideo.
    Con la nomenclatura (31/12/2026, `contexto`): «BANNER_Ciberlunes_2026-11_
    envio-02-12-2026.zip»."""
    if contexto is not None:
        return nomenclatura.nombre_del_zip(contexto, alcance.hoy_en_uruguay())
    base = tipos_de_tarea.base_del_zip(tarea.tipo, tarea.titulo, sin_accion.nombre_para_texto(barra))
    return nombres_de_archivos.nombre_del_zip(base, alcance.hoy_en_uruguay())


# La nomenclatura de lo que entrega la agencia (31/12/2026). Ivan: «el nombre
# de cada banner tendría que ser slider / la acción / 2026 octubre (…) así la
# plataforma puede medir si están bien los tamaños, los pesos, los formatos».
# Cada archivo se llama «BANNER-HEADER-WEB_Ciberlunes_2026-11.jpg» (ver
# app/services/nomenclatura.py): con el nombre se sabe qué pieza es y se mira
# si mide lo que tiene que medir y si va en su formato. Un archivo cuyo nombre
# no dice qué pieza es no se manda así: la agencia elige la pieza en «¿Qué
# pieza es?» y la plataforma le pone el nombre. Corre cuando la pantalla manda
# la lista `archivos` (la de hoy siempre la manda); una pantalla de antes, sin
# la lista, nombra como antes («Header (web) 1920x416.png»).

def _contexto_de_nomenclatura(tarea: CalendarioTarea, barra: CalendarioBarra) -> dict:
    """Lo que la tarjeta le pone al nombre: el material, la acción y su mes
    (sin acción, el título y el mes de hoy en Montevideo)."""
    accion = sin_accion.nombre_para_texto(barra)
    return nomenclatura.contexto_de(tarea.tipo, tarea.titulo, accion, barra.desde if accion else None,
                                    alcance.hoy_en_uruguay())


def _sku_o_del_nombre(nombre: str, sku: str | None, con_nomenclatura: bool) -> str | None:
    """El SKU escrito; si no se escribió y el nombre sigue la nomenclatura
    («…_SKU580735»), el del nombre."""
    if (sku or "").strip() or not con_nomenclatura:
        return sku
    leido = nomenclatura.leer_nombre(nombre, nomenclatura.indice())
    return leido.get("sku") if leido["ok"] else sku


def _archivo_json(a: CalendarioVersionArchivo, contexto: dict | None = None) -> dict:
    out = {
        "id": a.id, "nombre": a.nombre, "original": a.nombre_original, "origen": a.origen, "clase": a.clase,
        "ancho": a.ancho, "alto": a.alto, "pieza": a.pieza, "coincide": a.coincide, "sku": a.sku,
        # La ficha (31/12/2026): lo que pesa el original y su tipo; null en los de antes.
        "peso": a.peso, "tipo": a.tipo_mime,
    }
    # El control de la nomenclatura (31/12/2026): si el nombre con que llegó la
    # seguía, si mide lo que pide su pieza y si va en su formato, con el porqué
    # en palabras. Null en lo que se nombró antes de la nomenclatura.
    if contexto is not None:
        out["nomenclatura"] = nomenclatura.de_lo_guardado(
            a.nombre, a.nombre_original, a.ancho, a.alto, contexto, nomenclatura.indice(), peso=a.peso,
        ) if a.clase in nombres_de_archivos.CLASES else None
    return out


async def _leer_cabeceras(cabeceras: list[UploadFile], cuantas: int) -> list[bytes | None]:
    """El principio del archivo original de cada imagen que viaja, en el
    orden de `imagenes` (vacía en las que salieron del ZIP, o si el original no
    es JPG, PNG ni WebP). Una más grande que MAX_BYTES_CABECERA se ignora: se
    lee uno más que el tope, lo justo para saberlo."""
    salida: list[bytes | None] = []
    for i in range(cuantas):
        datos = await cabeceras[i].read(reglas.MAX_BYTES_CABECERA + 1) if i < len(cabeceras) else None
        salida.append(datos if datos and len(datos) <= reglas.MAX_BYTES_CABECERA else None)
    return salida


# Lo aprobado al Drive (0143, 01/01/2027): de cada suelta el navegador manda
# también el ORIGINAL (`originales`, en el orden de `imagenes`; vacío en las
# que salieron del ZIP). Se copia a un temporal de a 1 MB con su huella y sube
# al Drive del almacén MIENTRAS la entrega sigue con lo demás (medir, nombrar,
# renombrar el ZIP): casi no suma tiempo. Al final, en el archivo queda la
# referencia (o, si el Drive no anduvo, los bytes, con el tope de los ZIP).
# Lo aprobado se copia de ahí a «Materiales aprobados» (aprobados_drive).

def _empieza_con(ruta: Path, cabecera: bytes) -> bool:
    with open(ruta, "rb") as f:
        return f.read(len(cabecera)) == cabecera


async def _subir_original(tmp: almacen.Temporal, nombre: str | None, tipo: str | None) -> bytes | None:
    """Sube un original al Drive del almacén y borra su temporal. Da la
    referencia; si no hay Drive o no anduvo, los bytes (para la base, si
    entran en el tope: `_guardar_el_zip`)."""
    try:
        ref = await almacen.guardar_ruta(almacen.ENTREGAS_ORIGINALES, nombre, tmp.ruta, tmp.n, tmp.sha256,
                                         tipo or "application/octet-stream")
        return ref if ref is not None else await asyncio.to_thread(tmp.ruta.read_bytes)
    finally:
        try:
            tmp.ruta.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("entregas: no se pudo borrar el temporal de un original — %s", type(exc).__name__)


async def _recibir_originales(originales: list[UploadFile], sueltas: list[dict],
                              cabeceras: list[bytes | None]) -> dict[int, asyncio.Task]:
    """Los originales de las sueltas (`sueltas`: las de _suelta_para_nombrar,
    con su lugar en `imagenes`), cada uno ya subiendo: {parte: la subida}.
    Queda sin original lo que no vino o vino vacío, lo que pasa de
    MAX_BYTES_ORIGINAL o de MAX_BYTES_ORIGINALES entre todos, y lo que no
    empieza con su cabecera (no es el archivo que se midió y se nombró)."""
    subiendo: dict[int, asyncio.Task] = {}
    total = 0
    for a in sueltas:
        parte = a["parte"]
        if parte >= len(originales):
            continue
        tmp = await almacen.a_temporal(originales[parte].read, reglas.MAX_BYTES_ORIGINAL, "ct-original-")
        if tmp is None:
            continue
        cabecera = cabeceras[parte] if parte < len(cabeceras) else None
        if total + tmp.n > reglas.MAX_BYTES_ORIGINALES or (
                cabecera and not await asyncio.to_thread(_empieza_con, tmp.ruta, cabecera)):
            logger.info("entregas: el original de «%s» no se guarda (pasa del tope del pedido o no es el que se midió)",
                        a["nombre"])
            tmp.ruta.unlink(missing_ok=True)
            continue
        total += tmp.n
        subiendo[parte] = asyncio.create_task(_subir_original(tmp, a["nombre"], a.get("tipo")))
    return subiendo


async def _poner_originales(subiendo: dict[int, asyncio.Task], fila_de_parte: dict[int, CalendarioVersionArchivo],
                            ) -> list[tuple[CalendarioVersionArchivo, bytes]]:
    """Espera las subidas y deja en cada archivo la referencia de su original.
    Lo que no pudo ir al Drive vuelve como (archivo, bytes), para la base."""
    a_la_base: list[tuple[CalendarioVersionArchivo, bytes]] = []
    for parte, subida in subiendo.items():
        try:
            valor = await subida
        except Exception as exc:  # noqa: BLE001  (queda sin original; la entrega sigue)
            logger.warning("entregas: un original no se pudo guardar — %s", type(exc).__name__)
            valor = None
        fila = fila_de_parte.get(parte)
        if not valor or fila is None:
            continue
        if almacen.es_referencia(valor):
            fila.original = valor
        else:
            a_la_base.append((fila, valor))
    return a_la_base


def _nombre_de_suelta(parte: int, fila: dict | None, archivo: UploadFile) -> str:
    """El nombre con el que llegó una imagen suelta: el que tenía en la compu o
    el teléfono (lo manda la pantalla en `archivos`); si no vino, el de la
    subida («imagen-1.jpg»). Sin carpetas ni caracteres de control (el de la
    subida tampoco lo controla nadie más)."""
    nombre = (fila or {}).get("nombre") or archivo.filename or f"imagen-{parte + 1}.jpg"
    nombre = reglas.sin_caracteres_de_control(nombre.replace("\\", "/").rsplit("/", 1)[-1])
    return nombre or f"imagen-{parte + 1}.jpg"


def _suelta_para_nombrar(parte: int, fila: dict | None, archivo: UploadFile, datos: bytes,
                         cabecera: bytes | None) -> dict:
    """Una imagen suelta, lista para nombrar: su tamaño ORIGINAL sale de su
    cabecera, de la guardada o de lo que midió el navegador
    (reglas.medidas_de_la_suelta), y la extensión, del tipo del original.

    Para la ficha (31/12/2026): lo que pesa el original lo dice el navegador
    (acá llega achicada) y su tipo es el real, por la cabecera, si es la suya;
    si no, el que dice el navegador y, si tampoco, el de la extensión."""
    fila = fila or {}
    medidas = reglas.medidas_de_la_suelta(cabecera, fila.get("medidas"), reglas.medidas_de_imagen(datos))
    de_la_cabecera = reglas.medidas_del_original(cabecera) if cabecera else None
    real = reglas.tipo_de_imagen(cabecera) if cabecera and medidas is not None and medidas == de_la_cabecera else None
    nombre = _nombre_de_suelta(parte, fila, archivo)
    return {"origen": "suelta", "parte": parte, "indice": None, "nombre": nombre,
            "medidas": medidas, "ext": nombres_de_archivos.extension_por_tipo(real), "sku": fila.get("sku"),
            "pieza": fila.get("pieza"), "peso": fila.get("peso"),
            "tipo": real or fila.get("tipo") or reglas.tipo_por_extension(nombre)}


def _fila_de_archivo(version_id: str, tarea_id: str, orden: int, archivo: dict, nombrado: dict) -> CalendarioVersionArchivo:
    medidas = archivo.get("medidas") if nombrado["clase"] == "imagen" else None
    return CalendarioVersionArchivo(
        id=reglas.nuevo_id("ar"), version_id=version_id, tarea_id=tarea_id, orden=orden, origen=archivo["origen"],
        indice_zip=archivo.get("indice"), clase=nombrado["clase"], nombre=nombrado["nombre"],
        nombre_original=archivo["nombre"], ancho=medidas[0] if medidas else None, alto=medidas[1] if medidas else None,
        pieza=nombrado["pieza"], coincide=nombrado["coincide"], sku=nombrado["sku"],
        peso=archivo.get("peso"), tipo_mime=archivo.get("tipo"),
    )


def _nombrados_json(nombrados: list[dict]) -> list[dict]:
    """Lo que vuelve al que mandó: cómo quedó cada archivo. Con la
    nomenclatura (31/12/2026), además su código y el control de cada uno
    ({ok, codigo, pieza, problema, seguia, renombrado, avisoDePeso})."""
    salida = []
    for n in nombrados:
        fila = {"nombre": n["nombre"], "sku": n["sku"], "pieza": n["pieza"], "coincide": n["coincide"]}
        if "nomenclatura" in n:
            fila["codigo"], fila["nomenclatura"] = n["codigo"], n["nomenclatura"]
        salida.append(fila)
    return salida


# ---------------------------------------------------------------------------
# Imagen por imagen (0142, 31/12/2026)
# ---------------------------------------------------------------------------
# Ivan: «Aprobar por imagen y no tanto por tarea entregada (…) Lo que estaba
# bien se sigue arrastrando en los siguientes envíos, y la agencia puede
# sustituir los que estaban mal, pero manteniendo siempre el histórico». Las
# reglas puras están en app/services/veredictos.py; acá, lo que lee la base.

async def _conjunto_del_envio(db: AsyncSession, version_id: str) -> list[CalendarioVersionArchivo]:
    """Los archivos de un envío, en su orden: lo que mandó y, al final, lo que
    viene aprobado de antes (los arrastrados)."""
    return list((await db.execute(
        select(CalendarioVersionArchivo).where(CalendarioVersionArchivo.version_id == version_id)
        .order_by(CalendarioVersionArchivo.orden)
    )).scalars())


async def _origenes(db: AsyncSession, tarea_id: str, arrastrados: list[CalendarioVersionArchivo]) -> dict[str, str]:
    """{arrastrado: el archivo que de verdad se subió}, siguiendo la cadena
    (veredictos.origen). Los archivos de una tarjeta son pocos: se leen todos."""
    if not arrastrados:
        return {}
    filas = (await db.execute(
        select(CalendarioVersionArchivo.id, CalendarioVersionArchivo.anterior_id, CalendarioVersionArchivo.arrastrado)
        .where(CalendarioVersionArchivo.tarea_id == tarea_id)
    )).all()
    anterior = {i: a for i, a, _ in filas}
    arrastrado = {i: bool(x) for i, _, x in filas}
    return {a.id: por_imagen.origen(a.id, anterior, arrastrado) for a in arrastrados}


async def _imagenes_del_conjunto(
    db: AsyncSession, version_id: str, conjunto: list[CalendarioVersionArchivo],
) -> dict[str, str | None]:
    """{imagen: archivo del conjunto} de todas las imágenes que se ven al
    revisar un envío: las suyas (con su archivo; None en las de antes del
    02/12/2026) y las de cada arrastrado, que son las de su original."""
    salida: dict[str, str | None] = {
        i: a for i, a in (await db.execute(
            select(CalendarioVersionImagen.id, CalendarioVersionImagen.archivo_id)
            .where(CalendarioVersionImagen.version_id == version_id)
        )).all()
    }
    arrastrados = [a for a in conjunto if a.arrastrado]
    if arrastrados:
        de_origen: dict[str, str] = {}
        for arrastrado, original in (await _origenes(db, arrastrados[0].tarea_id, arrastrados)).items():
            de_origen.setdefault(original, arrastrado)
        for i, archivo in (await db.execute(
            select(CalendarioVersionImagen.id, CalendarioVersionImagen.archivo_id)
            .where(CalendarioVersionImagen.archivo_id.in_(list(de_origen)))
        )).all():
            salida[i] = de_origen[archivo]
    return salida


def _resumen_de_veredictos(conjunto: list[CalendarioVersionArchivo],
                           por_archivo: dict[str, tuple[str, str | None]]) -> por_imagen.Resumen:
    return por_imagen.resumen([(a.id, a.arrastrado) for a in conjunto], {k: v for k, (v, _) in por_archivo.items()})


async def _base_para_arrastrar(
    db: AsyncSession, fase_id: str, antes_de: int | None = None,
) -> tuple[list[CalendarioVersionArchivo], dict[str, CalendarioVeredicto]]:
    """El último envío decidido de la fase («con cambios» u «OK para avanzar»;
    los que la agencia reemplazó antes de que los revisaran no cuentan): sus
    archivos y el último veredicto de cada uno. Si se revisó de la forma de
    antes (sin veredictos), el diccionario va vacío: no se arrastra nada, pero
    lo nuevo igual se empareja con lo de antes, para la historia."""
    consulta = select(CalendarioVersion).where(
        CalendarioVersion.fase_id == fase_id, CalendarioVersion.estado.in_(("cambios", reglas.AVANZAR)),
    )
    if antes_de is not None:
        consulta = consulta.where(CalendarioVersion.ronda < antes_de)
    base = (await db.execute(consulta.order_by(CalendarioVersion.ronda.desc()).limit(1))).scalar_one_or_none()
    if base is None:
        return [], {}
    ultimo: dict[str, CalendarioVeredicto] = {}
    for f in (await db.execute(
        select(CalendarioVeredicto).where(CalendarioVeredicto.version_id == base.id).order_by(CalendarioVeredicto.id)
    )).scalars():
        ultimo[f.archivo_id] = f
    return await _conjunto_del_envio(db, base.id), ultimo


def _clave_de(a: CalendarioVersionArchivo):
    return por_imagen.clave(a.pieza, a.sku, a.ancho, a.alto, a.clase)


def _de_antes(archivos: list[CalendarioVersionArchivo], ultimo: dict[str, CalendarioVeredicto]) -> list[por_imagen.DeAntes]:
    return [por_imagen.DeAntes(a.id, _clave_de(a), ultimo[a.id].veredicto if a.id in ultimo else None) for a in archivos]


def _arrastrado(version_id: str, tarea_id: str, orden: int, b: CalendarioVersionArchivo) -> CalendarioVersionArchivo:
    """El archivo aprobado `b`, otra vez en el envío nuevo, sin volver a
    subirlo: los mismos datos y apuntando a él (sus imágenes son las de él)."""
    return CalendarioVersionArchivo(
        id=reglas.nuevo_id("ar"), version_id=version_id, tarea_id=tarea_id, orden=orden, origen=b.origen,
        indice_zip=None, clase=b.clase, nombre=b.nombre, nombre_original=b.nombre_original, ancho=b.ancho, alto=b.alto,
        pieza=b.pieza, coincide=b.coincide, sku=b.sku, peso=b.peso, tipo_mime=b.tipo_mime,
        anterior_id=b.id, arrastrado=True,
    )


async def _bytes_en_la_base(db: AsyncSession) -> int:
    """Lo que ocupan en la base los ZIP y los originales guardados con sus
    bytes. Desde el 01/01/2027 (lo aprobado al Drive) los dos van al Drive del
    almacén y acá queda solo la referencia (unos 250 bytes): esas filas no
    cuentan, y el tope de los ZIP frena solo lo que de verdad está en la base
    (lo que llegó cuando el Drive no anduvo). octet_length no trae el archivo:
    lee el tamaño guardado."""
    de_verdad = almacen.TOPE_REFERENCIA

    def suma(columna):
        largo = func.octet_length(columna)
        return select(func.coalesce(func.sum(largo), 0)).where(largo >= de_verdad).scalar_subquery()

    zips, originales = (await db.execute(
        select(suma(CalendarioVersionZip.datos), suma(CalendarioVersionArchivo.original))
    )).one()
    return int(zips or 0) + int(originales or 0)


async def _hay_lugar_para_el_zip(db: AsyncSession, peso: int, bytes_imagenes: int, *, ya_reservado: int = 0,
                                 que: str = "el ZIP") -> bool:
    """Si el ZIP original de una ronda (`peso` bytes) se puede guardar: entra
    en el tope propio de los ZIP (ZIP_TOPE_MB, contando lo que ya ocupan los
    guardados con sus bytes) y además en la base, junto con las imágenes de
    la ronda (`hay_lugar` de siempre). Revisión del 19/11/2026: antes era
    una reserva debajo del tope de la base, que dejaba a los ZIP llegar a
    350 de los 400 MB; ver ZIP_TOPE_MB en app/core/config.py. Si no hay
    lugar, deja un error en el log para quien administra: no se borra nada.

    Se llama adentro de _UN_ZIP_POR_VEZ, justo antes de guardar (ver
    _guardar_el_zip): a los guardados se les suman los que otra entrega ya
    mandó y todavía no confirmó (`_zips_sin_confirmar`) y lo que esta misma
    ya reservó (`ya_reservado`).

    Desde el 01/01/2027 cuenta solo los bytes que de verdad están en la base
    (`_bytes_en_la_base`): los ZIP que están en el Drive ya no frenan. Sirve
    también para el original de una imagen suelta que no pudo ir al Drive
    (`que`, para el log): va a la base con este mismo tope."""
    guardados = await _bytes_en_la_base(db) + _zips_sin_confirmar + ya_reservado
    if not entra(guardados, peso, settings.ZIP_TOPE_MB):
        logger.error(
            "entregas: los ZIP y originales guardados en la base ocupan %.1f MB y su tope es %d MB (ZIP_TOPE_MB): "
            "%s de %.1f MB no se guardó (la entrega sí). Para guardar más hay que subir el tope o volver a tener "
            "el Drive; no se borra nada.",
            guardados / MB, settings.ZIP_TOPE_MB, que, peso / MB,
        )
        return False
    return await hay_lugar(db, bytes_imagenes + ya_reservado + peso)


# Guardar el ZIP de una entrega, de a uno en todo el proceso (revisión del
# 19/11/2026): mandarle a la base un ZIP de 40 MB arma copias del pedido en
# memoria (el pico sube unos 120 MB además del ZIP), y dos entregas grandes a
# la vez no entraban en los 512 MB que tenía el servidor (2 GB desde el
# 14/12/2026). Adentro solo se mira si hay
# lugar (dos lecturas) y se manda el ZIP: no se espera ningún candado de la
# base, así que no se traba con otra entrega.
_UN_ZIP_POR_VEZ = asyncio.Semaphore(1)

# Los bytes de los ZIP que ya se mandaron a la base y todavía no se
# confirmaron (commit). Otra entrega no los ve en la suma de los guardados
# hasta el commit, así que el control del tope los suma de acá. Sin esto,
# mirar el tope adentro del candado no alcanzaba: la segunda entrega lo
# miraba cuando la primera ya había guardado su ZIP pero no lo había
# confirmado, y entraban las dos (revisión del 19/11/2026). Es por proceso,
# como el candado: el servidor corre en uno solo.
_zips_sin_confirmar = 0


@asynccontextmanager
async def _guardar_el_zip(db: AsyncSession, version_id: str, nombre: str | None, datos: bytes | None,
                          bytes_imagenes: int, *, nombre_original: str | None = None, renombrado: bool | None = None,
                          valor: bytes | None = None,
                          originales: Sequence[tuple[CalendarioVersionArchivo, bytes]] = ()):
    """El ZIP original de una ronda: se mira si hay lugar y se guarda, juntos
    y de a uno en todo el proceso (_UN_ZIP_POR_VEZ). Antes el control del
    tope iba afuera del candado: dos entregas con un ZIP grande casi a la vez
    lo pasaban las dos antes de que ninguna guardara, y dejaban el tope
    pasado por hasta 40 MB (revisión del 19/11/2026, arreglado el
    21/11/2026).

    Si no hay lugar (el tope propio de los ZIP o la base), queda la fila sin
    los bytes, para que la ficha diga que no se guardó; la entrega sigue
    igual (no es un 507) y nada se borra. Da si se guardó.

    Lo que guarda cuenta en `_zips_sin_confirmar` hasta que termina el
    bloque: adentro va el commit de la entrega.

    Desde el 01/01/2027 (lo aprobado al Drive): `valor` es lo que subió al
    Drive del almacén mientras tanto. Si es una referencia, va esa y no pasa
    por el tope (en la base no ocupa nada); si no, los bytes como siempre.
    `originales`: los de las sueltas que no pudieron ir al Drive, (su archivo,
    sus bytes): van a la base con el mismo tope, y los que no entran quedan
    sin original (si se aprueban, se le piden a la agencia)."""
    global _zips_sin_confirmar
    if datos is None and not originales:
        yield False
        return
    # Lo pendiente de la entrega se manda antes: adentro, solo esto.
    await db.flush()
    guardado, reservado = False, 0
    async with _UN_ZIP_POR_VEZ:
        if datos is not None:
            if almacen.es_referencia(valor):
                guardado, columna = True, valor
            else:
                guardado = await _hay_lugar_para_el_zip(db, len(datos), bytes_imagenes)
                columna = datos if guardado else None
                reservado += len(datos) if guardado else 0
            db.add(CalendarioVersionZip(
                version_id=version_id, nombre=nombre, tamano=len(datos), datos=columna,
                nombre_original=nombre_original, renombrado=renombrado,
            ))
        for fila, bytes_del_original in originales:
            if await _hay_lugar_para_el_zip(db, len(bytes_del_original), bytes_imagenes, ya_reservado=reservado,
                                            que=f"el original de «{fila.nombre}»"):
                fila.original = bytes_del_original
                reservado += len(bytes_del_original)
        await db.flush()
        _zips_sin_confirmar += reservado
    try:
        yield guardado
    finally:
        _zips_sin_confirmar -= reservado


async def _leer(archivo: UploadFile, maximo: int, que: str) -> tuple[bytes, str]:
    # Se lee uno más que el máximo: alcanza para saber que se pasó sin leer
    # un archivo gigante entero.
    datos = await archivo.read(maximo + 1)
    try:
        return datos, reglas.validar_imagen(datos, maximo=maximo, que=que)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/tareas/{tarea_id}/control-previo")
@limiter.limit("10/minute")
async def control_previo(
    request: Request,
    tarea_id: str,
    comentario: str = Form("", max_length=5000),
    faltan: str | None = Form(None, max_length=20_000),
    imagenes: list[UploadFile] | None = File(None),
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Antes de entregar, la IA mira si se hicieron los cambios pedidos (Ivan,
    20/11/2026: "que a la agencia, cuando va a subir los archivos, la IA le
    diga 'che, pará, acá faltan estas cositas de los cambios'") o, en la
    primera ronda de la fase, si la pieza cumple el pedido inicial (Ivan,
    21/11/2026: "La primera entrega debería compararse contra lo pedido
    inicialmente").

    Desde el 24/11/2026 le muestra también lo que encontró en la pieza, lo
    mismo que vería quien aprueba (Ivan: "la IA sigue encontrando cosas del
    lado de Tienda que no encuentra del lado de la agencia"), y mira aunque
    no haya nada pedido.

    Desde el 26/11/2026 puede venir `faltan`, el mismo JSON que al entregar
    (las piezas del pedido que la pantalla midió que no van): la IA mira lo
    que llega en este envío y no marca lo demás (Ivan: "la revisión con IA
    mira todo el pedido aunque llegó otra parte: tiene que mirar lo que
    llegó"). Sin él, como antes.

    Recibe las mismas imágenes que se van a entregar (sin las miniaturas: no
    se guarda nada de ellas) y no crea ninguna versión. Contesta
    {estado, cambios, controlId, inicial, observaciones, hallazgos}:
    'sin-pedido' si no hay imágenes o si ahora no se podría entregar (eso lo
    dice la entrega), 'listo' con cada marca o punto pedido [{numero, texto,
    veredicto, nota}] (vacío si no se pidió nada) y lo que encontró en las
    imágenes [{id, tipo, texto, gravedad, imagen, x, y}], o 'no-disponible'
    (sin IA, tope, falla, demora): la pantalla manda igual. `inicial`: si lo
    controlado es el pedido inicial. `hallazgos` (26/11/2026): todo junto en
    una sola lista, la misma que ve quien aprueba (ver
    revision_ia.hallazgos); lo de las piezas que no van, aunque la IA no
    ande. Nunca traba la entrega. Solo quien la hace (`puede_entregar`). Ver
    revision_ia.controlar_antes_de_entregar."""
    imagenes = imagenes or []
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user)
    if not puede_entregar(current_user, tarea):
        raise HTTPException(status_code=403, detail="Entrega solo quien hace la tarea")
    try:
        piezas_que_faltan = reglas.faltan_validas(faltan)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sin_pedido = revision_ia.ResultadoDelControl("sin-pedido", [], hallazgos=revision_ia.hallazgos(
        estado="", faltan=piezas_que_faltan, piezas=[p["nombre"] for p in revision_ia.piezas_de(tarea)],
    )).para_la_agencia()
    entrega = await db.get(CalendarioEntrega, tarea_id)
    if entrega is None or entrega.fase_actual_id is None or reglas.archivada_sin_terminar(entrega):
        return sin_pedido
    ultima = await _ultima_version(db, entrega.fase_actual_id)
    if ultima is not None and ultima.estado == "revision":
        return sin_pedido
    if not imagenes:
        return sin_pedido
    if len(imagenes) > MAX_IMAGENES:
        raise HTTPException(status_code=422, detail=f"Son demasiadas imágenes: hasta {MAX_IMAGENES} por envío")
    leidas = []
    for i, grande in enumerate(imagenes, 1):
        leidas.append(await _leer(grande, MAX_BYTES_IMAGEN, f"La imagen {i}" if len(imagenes) > 1 else "La imagen"))
    fase = await db.get(CalendarioFase, entrega.fase_actual_id)
    usuario_id = current_user.id
    resultado = await revision_ia.controlar_antes_de_entregar(
        db, tarea=tarea, entrega=entrega, barra=barra, fase=fase, ronda=(ultima.ronda if ultima else 0) + 1,
        usuario_id=usuario_id, imagenes=leidas, comentario=comentario, faltan=piezas_que_faltan,
    )
    return resultado.para_la_agencia()


@router.post("/tareas/{tarea_id}/versiones", status_code=201)
@limiter.limit("20/minute")
async def entregar(
    request: Request,
    background_tasks: BackgroundTasks,
    tarea_id: str,
    versionId: str = Form(..., pattern=_ID),
    comentario: str = Form("", max_length=5000),
    link: str = Form("", max_length=1000),
    corregidas: str = Form("[]", max_length=20_000),
    imagenes: list[UploadFile] | None = File(None),
    miniaturas: list[UploadFile] | None = File(None),
    archivo_zip: UploadFile | None = File(None, alias="zip"),
    zipYaSubidas: str = Form("[]", max_length=2000),
    faltan: str | None = Form(None, max_length=20_000),
    porQueFaltan: str = Form("", max_length=5000),
    archivos: str | None = Form(None, max_length=reglas.LARGO_ARCHIVOS),
    cabeceras: list[UploadFile] | None = File(None),
    originales: list[UploadFile] | None = File(None),
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Entrega una ronda de la fase en curso: la manda a "Esperando feedback".
    Solo quien la hace (`puede_entregar`). Los materiales son imágenes y/o un
    link al original (WeTransfer, Smash: 16/11/2026, "imágenes como hoy y/o un
    link"). Va todo en un pedido (las imágenes también): o queda la versión
    entera, o no queda nada.

    Desde el 19/11/2026 puede venir además un ZIP (`zip`, hasta 40 MB) con
    las piezas adentro. Se mira acá que sea un ZIP sano y:

    - Se guarda tal cual, como el original de la ronda (calendario_version_
      zips), en la misma transacción. Si no hay lugar (el tope propio de los
      ZIP, ZIP_TOPE_MB, o la base: `_hay_lugar_para_el_zip`), la entrega se
      hace igual sin guardarlo y queda anotado (la fila sin los bytes): la
      ficha lo dice. Nunca se borra nada para hacerle lugar. El control y el
      guardado van juntos y de a uno (`_guardar_el_zip`, 21/11/2026): dos
      entregas a la vez no pasan el tope.
    - Las imágenes de adentro las saca el navegador y las sube como imágenes
      de la ronda. `zipYaSubidas` dice cuáles (su lugar en el índice del
      ZIP), junto con las que la persona sacó de la ronda a propósito: esas
      no vuelven. Si quedan lugares de imagen libres, el servidor los llena
      con lo demás del ZIP, en su orden: imágenes que el navegador no pudo
      abrir y páginas de los PDF (materiales.imagenes_para_la_ronda). Así un
      ZIP solo alcanza para entregar si de él sale al menos una imagen.
    - La IA lo revisa en segundo plano, sin mirar dos veces lo que ya es
      imagen de la ronda.

    Desde el 21/11/2026 pueden venir `faltan` (JSON: los nombres de las
    piezas del pedido que la pantalla vio que no venían, por las medidas) y
    `porQueFaltan` (lo que escribió quien entrega: "Es el KV, para aprobarlo
    antes"). Se guardan con la ronda tal cual, con sus topes
    (reglas.faltan_validas): no traban la entrega. Si la pantalla pudo
    medir, `faltan` viene siempre, también vacía (no falta nada); si no
    vino, no se pudo medir y queda NULL: al revisar no se dice que está
    todo (H-035, 26/11/2026).

    Desde el 02/12/2026 cada archivo lleva un nombre que dice qué es (ver
    «El nombre de cada archivo», arriba): `archivos` (JSON, ver
    reglas.archivos_validos) trae, por cada imagen que viaja y cada imagen,
    PDF o video del ZIP, el nombre con el que llegó, lo que midió el
    navegador, el SKU y la pieza elegida (y desde el 31/12/2026, de las
    sueltas, lo que pesa el original y su tipo: la ficha de cada archivo, que
    del ZIP la saca el servidor); `cabeceras`, el principio del
    original de cada imagen que viaja. El servidor mide por su cuenta (el ZIP
    entero y las cabeceras), nombra, renombra el ZIP antes de guardarlo y
    anota cada archivo. Si la tarjeta pide el SKU (reglas.requiere_sku), sin
    `archivos` (una pantalla de antes), con solo un link o con algún archivo
    sin un SKU válido no se entrega.

    Desde el 01/01/2027 (lo aprobado al Drive) viajan también `originales`:
    el original de cada suelta (ver `_recibir_originales`), que sube al Drive
    del almacén mientras la entrega sigue; y el ZIP, ya renombrado, también va
    al Drive (en la base queda la referencia). Lo que se apruebe se copia de
    ahí a «Materiales aprobados/<Acción> <año>» (app/services/aprobados_drive.py)."""
    imagenes, miniaturas = imagenes or [], miniaturas or []
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user, bloquear=True)
    entrega = await _entrega_bloqueada(db, tarea_id)
    if not puede_entregar(current_user, tarea):
        raise HTTPException(status_code=403, detail="Entrega solo quien hace la tarea")

    existente = await db.get(CalendarioVersion, versionId)
    if existente is not None:
        if existente.tarea_id != tarea_id:
            raise HTTPException(status_code=409, detail="Ese envío es de otra tarea")
        # Un reintento de la misma subida: ya quedó.
        return {"id": versionId, "rev": None, "ronda": existente.ronda, "yaExistia": True,
                "entrega": await _resumen(db, tarea_id)}
    if entrega.fase_actual_id is None:
        raise HTTPException(status_code=409, detail="Todas las fases ya están aprobadas: no hay nada más para entregar")
    if reglas.archivada_sin_terminar(entrega):
        # Se canceló (16/11/2026): entregarla la reabría sola, sin que el
        # equipo se enterara de por qué volvía.
        raise HTTPException(
            status_code=409,
            detail="Esta tarjeta está archivada: para entregarla, el equipo tiene que sacarla del archivo",
        )
    fase = await db.get(CalendarioFase, entrega.fase_actual_id)
    ultima = await _ultima_version(db, entrega.fase_actual_id)
    # Ir y venir (25/11/2026, Ivan: "que la agencia pueda enviar entregas sin
    # esperar nuestra respuesta, mientras la tarjeta no esté aprobada"): si
    # la anterior todavía espera revisión, la nueva la reemplaza. La de antes
    # queda en el historial como reemplazada (se puede comparar con ella) y
    # la cadena de aprobación arranca de nuevo con la nueva.
    reemplaza = ultima if ultima is not None and ultima.estado == "revision" else None

    try:
        ya_subidas = json.loads(zipYaSubidas or "[]")
        if not isinstance(ya_subidas, list) or not all(type(i) is int and 0 <= i < 100_000 for i in ya_subidas):
            raise ValueError
    except ValueError:
        raise HTTPException(status_code=422, detail="La lista de imágenes sacadas del ZIP no tiene la forma esperada")
    zip_saltar = frozenset(ya_subidas)
    zip_datos, zip_nombre, inventario = None, None, None
    if archivo_zip is not None and archivo_zip.filename:
        # Uno más que el máximo: alcanza para saber que se pasó.
        zip_datos = await archivo_zip.read(materiales.MAX_BYTES_ZIP + 1)
        zip_nombre = reglas.sin_caracteres_de_control(
            archivo_zip.filename.replace("\\", "/").rsplit("/", 1)[-1])[:120] or "archivo.zip"
        if not zip_datos:
            zip_datos = None
        else:
            try:
                inventario = materiales.inspeccionar_zip(zip_datos)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc))
            if not any(e.clase != "otro" for e in inventario):
                raise HTTPException(
                    status_code=422,
                    detail="El ZIP no trae nada para revisar: adentro tiene que haber imágenes (JPG, PNG, WebP) o PDF",
                )
    if not imagenes and not (link or "").strip() and zip_datos is None:
        raise HTTPException(status_code=422, detail="Subí al menos una imagen o pegá el link al original")
    if len(imagenes) > MAX_IMAGENES:
        raise HTTPException(status_code=422, detail=reglas.DEMASIADAS_SUELTAS)
    if len(miniaturas) != len(imagenes):
        raise HTTPException(status_code=422, detail="Falta la miniatura de alguna imagen: volvé a elegirlas")
    try:
        link_ok = reglas.link_valido(link)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    try:
        pedidas = json.loads(corregidas or "[]")
    except json.JSONDecodeError:
        pedidas = None
    if not isinstance(pedidas, list) or not all(isinstance(x, str) for x in pedidas):
        raise HTTPException(status_code=422, detail="La lista de marcas corregidas no tiene la forma esperada")
    try:
        piezas_que_faltan = reglas.faltan_validas(faltan)
        por_que_faltan = reglas.por_que_faltan_valido(porQueFaltan, piezas_que_faltan)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    # Los archivos del envío (02/12/2026): lo del ZIP que se nombra (imágenes,
    # PDF y videos; lo demás queda como vino) y lo que dice la pantalla de
    # cada uno. Sin la lista (una pantalla de antes) se nombra igual, con lo
    # que mide el servidor.
    del_zip_a_nombrar = [e for e in inventario or []
                         if nombres_de_archivos.clase_para_nombre(e.nombre) in nombres_de_archivos.CLASES]
    try:
        filas = reglas.archivos_validos(archivos, len(imagenes), [e.indice for e in del_zip_a_nombrar])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    por_parte = {f["parte"]: f for f in filas or [] if f["parte"] is not None}
    por_indice = {f["indice"]: f for f in filas or [] if f["indice"] is not None}
    # Las sueltas: las imágenes que viajan y no salieron del ZIP.
    sueltas = [i for i in range(len(imagenes)) if (por_parte.get(i) or {}).get("indice") is None]
    # La nomenclatura (31/12/2026): con la lista de la pantalla de hoy.
    con_nomenclatura = filas is not None
    contexto = _contexto_de_nomenclatura(tarea, barra) if con_nomenclatura else None
    pide_sku = reglas.requiere_sku(tarea, entrega)
    if pide_sku:
        # Antes de leer nada pesado: un envío sin el SKU de cada archivo no sale.
        if filas is None:
            raise HTTPException(status_code=422, detail=reglas.SKU_RECARGAR)
        if not imagenes and zip_datos is None:
            raise HTTPException(status_code=422, detail=reglas.SKU_SOLO_LINK)
        sin_sku = reglas.mensaje_de_sku(
            [(nombre, _sku_o_del_nombre(nombre, (por_parte.get(i) or {}).get("sku"), con_nomenclatura))
             for i in sueltas for nombre in [_nombre_de_suelta(i, por_parte.get(i), imagenes[i])]]
            + [(e.nombre, _sku_o_del_nombre(e.nombre, (por_indice.get(e.indice) or {}).get("sku"), con_nomenclatura))
               for e in del_zip_a_nombrar]
        )
        if sin_sku:
            raise HTTPException(status_code=422, detail=sin_sku)
    if contexto is not None:
        # También antes de lo pesado: lo que no dice qué pieza es (ni por su
        # nombre ni porque se eligió) no se manda así.
        sin_pieza = nomenclatura.les_falta_la_pieza(
            [{"origen": "suelta", "nombre": _nombre_de_suelta(i, por_parte.get(i), imagenes[i]),
              "pieza": (por_parte.get(i) or {}).get("pieza")} for i in sueltas]
            + [{"origen": "zip", "nombre": e.nombre, "pieza": (por_indice.get(e.indice) or {}).get("pieza")}
               for e in del_zip_a_nombrar],
            nomenclatura.indice(), contexto["material"],
        )
        if sin_pieza:
            raise HTTPException(status_code=422, detail=nomenclatura.falta_la_pieza(sin_pieza))

    leidas = []
    for i, (grande, mini) in enumerate(zip(imagenes, miniaturas), 1):
        cual = f"La imagen {i}" if len(imagenes) > 1 else "La imagen"
        datos, tipo = await _leer(grande, MAX_BYTES_IMAGEN, cual)
        datos_mini, tipo_mini = await _leer(mini, MAX_BYTES_MINIATURA, f"La miniatura de {cual.lower()}")
        leidas.append((datos, tipo, datos_mini, tipo_mini))

    # Cuánto mide de verdad cada archivo y cómo se llama (02/12/2026): las
    # sueltas, por su cabecera y la guardada; las del ZIP, todas, leyendo el
    # principio de cada una (en un hilo). Manda lo que mide el servidor.
    del_cabeceras = await _leer_cabeceras(cabeceras or [], len(imagenes))
    envio = [_suelta_para_nombrar(i, por_parte.get(i), imagenes[i], leidas[i][0], del_cabeceras[i]) for i in sueltas]
    # El original de cada suelta (0143), ya subiendo al Drive mientras sigue lo demás.
    originales_subiendo = await _recibir_originales(originales or [], envio, del_cabeceras)
    medidas_zip: dict[int, tuple[int, int] | None] = {}
    tipos_zip: dict[int, str] = {}
    if zip_datos is not None and del_zip_a_nombrar:
        try:
            medidas_zip = await asyncio.to_thread(materiales.medidas_del_zip, zip_datos, del_zip_a_nombrar,
                                                  tipos=tipos_zip)
        except Exception as exc:  # el ZIP ya se miró arriba: esto no debería pasar
            logger.warning("entregas: no se pudo medir lo del ZIP «%s» — %s: %s", zip_nombre, type(exc).__name__, exc)
    # De cada una del ZIP, para la ficha (31/12/2026): lo que pesa según el
    # índice del ZIP y su tipo real (o el de la extensión, si no se pudo leer).
    envio += [
        {"origen": "zip", "parte": None, "indice": e.indice, "nombre": e.nombre, "medidas": medidas_zip.get(e.indice),
         "ext": nombres_de_archivos.extension_por_tipo(tipos_zip.get(e.indice)),
         "sku": (por_indice.get(e.indice) or {}).get("sku"), "pieza": (por_indice.get(e.indice) or {}).get("pieza"),
         "peso": e.tamano, "tipo": tipos_zip.get(e.indice) or reglas.tipo_por_extension(e.nombre)}
        for e in del_zip_a_nombrar
    ]
    # Lo del ZIP que no se nombra (las fuentes, un .psd) queda como vino:
    # nadie más puede llevar su nombre.
    quedan_como_vinieron = [e.nombre for e in inventario or [] if e.indice not in {x.indice for x in del_zip_a_nombrar}]
    piezas_pedidas = tipos_de_tarea.piezas_del_pedido(tarea.tipo, list(tarea.opciones or []))
    if contexto is not None:
        nombrados = nomenclatura.nombres_con_nomenclatura(
            envio, piezas_pedidas, _base_de_los_nombres(tarea, barra), pide_sku, nomenclatura.indice(), contexto,
            ocupados=quedan_como_vinieron,
        )
    else:
        nombrados = nombres_de_archivos.nombres_del_envio(
            envio, piezas_pedidas, _base_de_los_nombres(tarea, barra), pide_sku, ocupados=quedan_como_vinieron,
        )
    # El ZIP, con los nombres nuevos adentro antes de guardarlo: lo que baja
    # «Bajar el ZIP» y lo que mira la IA. Los lugares en el índice no cambian.
    # Si tiene contraseña o un formato raro, se guarda como vino (y la tarjeta
    # lo dice): los nombres igual quedan anotados. `zip_renombrado`: True si
    # se cambió algún nombre, False si hacía falta y no se pudo, None si no
    # había nada que cambiar (solo PDF sin SKU, nada que se pudiera medir):
    # la tarjeta no dice que vienen nombrados por pieza si no es así.
    zip_renombrado: bool | None = None
    nombre_del_zip = _nombre_del_zip(tarea, barra, contexto) if zip_datos is not None else None
    nuevo_de_indice: dict[int, str] = {}
    if zip_datos is not None:
        cambios = {a["indice"]: n["nombre"] for a, n in zip(envio, nombrados)
                   if a["origen"] == "zip" and n["nombre"] != a["nombre"]}
        if cambios:
            renombrado = await asyncio.to_thread(materiales.renombrar_zip, zip_datos, cambios)
            zip_renombrado = renombrado is not None
            if renombrado is None:
                logger.warning("entregas: el ZIP «%s» no se pudo renombrar (contraseña o formato raro): se guarda como vino",
                               zip_nombre)
            else:
                zip_datos, nuevo_de_indice = renombrado, cambios
    # El ZIP, ya con sus nombres, al Drive del almacén (0143) mientras sigue lo
    # demás: en la base queda solo la referencia. Si el Drive no anduvo, los
    # bytes como siempre (con el tope de los ZIP).
    zip_al_drive = asyncio.create_task(
        almacen.guardar(almacen.ENTREGAS_ZIP, nombre_del_zip, zip_datos, "application/zip")
    ) if zip_datos is not None else None

    # Lo del ZIP que el navegador no pudo mostrar, a los lugares de imagen que
    # quedan (19/11/2026: un ZIP con solo el PDF del folleto se rechazaba, y
    # Ivan no entendía por qué; no tenía que pasar). Pesado (descomprimir,
    # dibujar páginas): en un hilo, de a una cosa. Sobre el ZIP ya
    # renombrado: los lugares en el índice son los mismos.
    del_zip = materiales.SacadoDelZip()
    if zip_datos is not None and len(leidas) < MAX_IMAGENES:
        try:
            del_zip = await asyncio.to_thread(
                materiales.imagenes_para_la_ronda, zip_datos, lugar=MAX_IMAGENES - len(leidas), saltar=zip_saltar,
            )
        except Exception as exc:  # el ZIP ya se miró arriba: esto no debería pasar
            logger.warning("entregas: no se pudo sacar nada del ZIP «%s» — %s: %s", zip_nombre, type(exc).__name__, exc)
        leidas += [(im.datos, "image/jpeg", im.miniatura, "image/jpeg") for im in del_zip.imagenes]
    if not leidas and not link_ok:
        # Solo vino un ZIP, y de adentro no salió nada para ver.
        porque = "; ".join(del_zip.no_se_pudo[:3])
        raise HTTPException(
            status_code=422,
            detail="Del ZIP no salió ninguna imagen para mostrar" + (f" ({porque})" if porque else "")
            + ": subí una imagen o pegá el link al original, así quien aprueba ve la pieza",
        )
    # El freno general: con la base casi llena no se guarda ninguna imagen
    # (507, con el mensaje para la persona, y un error en el log). Solo si hay
    # imágenes: una entrega con un link solo no ocupa lugar, y con la base
    # llena recibía un 507 que decía «La imagen no se guardó» (16/11/2026).
    bytes_imagenes = sum(len(g) + len(m) for g, _, m, _ in leidas)
    if leidas:
        await exigir_lugar(db, bytes_imagenes)
    # El ZIP original se guarda al final, solo si entra en el tope de los ZIP
    # y en la base: ver _guardar_el_zip.

    # Imagen por imagen (31/12/2026): cada archivo nuevo se empareja con lo del
    # último envío decidido (lo que reemplaza: la historia de esa pieza),
    # primero con lo que eligió la agencia en la pantalla (`reemplaza`); y lo
    # aprobado que no volvió a venir pasa solo a este envío, sin subirlo de
    # nuevo. Si ese envío se revisó como antes (sin veredictos), no se arrastra
    # nada: la agencia manda todo, como siempre.
    base_archivos, base_veredictos = await _base_para_arrastrar(db, fase.id)
    de_antes = _de_antes(base_archivos, base_veredictos)
    elegidos: dict[int, str] = {}
    for lugar, a in enumerate(envio):
        fila = por_parte.get(a["parte"]) if a["origen"] == "suelta" else por_indice.get(a["indice"])
        if (fila or {}).get("reemplaza"):
            elegidos[lugar] = fila["reemplaza"]
    reemplaza_a = por_imagen.emparejar(
        [por_imagen.clave(n["pieza"], n["sku"], *((a.get("medidas") if n["clase"] == "imagen" else None) or (None, None)),
                          n["clase"]) for a, n in zip(envio, nombrados)],
        de_antes, elegidos,
    )
    por_id_de_antes = {b.id: b for b in base_archivos}
    arrastrar = [por_id_de_antes[i] for i in por_imagen.para_arrastrar(de_antes, reemplaza_a.values())] \
        if base_veredictos else []
    if arrastrar and piezas_que_faltan:
        # Lo arrastrado ya está: no falta (la pantalla mide solo lo que se manda).
        cubiertas = {b.pieza for b in arrastrar if b.pieza}
        piezas_que_faltan = [p for p in piezas_que_faltan if p not in cubiertas]
        if not piezas_que_faltan:
            por_que_faltan = None

    ronda = (ultima.ronda if ultima else 0) + 1
    if reemplaza is not None:
        reemplaza.estado = reglas.REEMPLAZADA
        reemplaza.decidida_at = datetime.now(timezone.utc)
    # Solo cuentan las marcas de ESTA tarea que estaban sin corregir: lo
    # demás (una que ya tildó otro, un id viejo) se ignora.
    marcas = (await db.execute(
        select(CalendarioMarca).where(
            CalendarioMarca.tarea_id == tarea_id, CalendarioMarca.id.in_(set(pedidas)),
            CalendarioMarca.corregida.is_(False),
        )
    )).scalars().all() if pedidas else []
    ahora = datetime.now(timezone.utc)
    db.add(CalendarioVersion(
        id=versionId, fase_id=fase.id, tarea_id=tarea_id, ronda=ronda, subida_por_id=current_user.id,
        comentario=(comentario or "").strip() or None, link=link_ok,
        corregidas=[m.id for m in marcas], estado="revision",
        faltan=piezas_que_faltan, por_que_faltan=por_que_faltan,
    ))
    # La versión tiene que existir antes que sus imágenes (FK): se manda ya.
    await db.flush()
    # Los archivos del envío con su nombre (02/12/2026), antes que las
    # imágenes que apuntan a ellos: las sueltas en el orden de las partes,
    # después el ZIP por su lugar en el índice.
    archivo_de_parte: dict[int, str] = {}
    archivo_de_indice: dict[int, str] = {}
    fila_de_parte: dict[int, CalendarioVersionArchivo] = {}
    for orden, (a, n) in enumerate(zip(envio, nombrados)):
        fila = _fila_de_archivo(versionId, tarea_id, orden, a, n)
        # Lo que reemplaza de antes (31/12/2026): la historia de esa pieza.
        fila.anterior_id = reemplaza_a.get(orden)
        db.add(fila)
        if a["origen"] == "suelta":
            archivo_de_parte[a["parte"]] = fila.id
            fila_de_parte[a["parte"]] = fila
        else:
            archivo_de_indice[a["indice"]] = fila.id
    # Lo aprobado que no volvió a venir, al final del envío y ya aprobado
    # («venía aprobada»: el veredicto sin decisión, con quién lo aprobó).
    arrastrados = [_arrastrado(versionId, tarea_id, len(envio) + k, b) for k, b in enumerate(arrastrar)]
    db.add_all(arrastrados)
    if envio or arrastrados:
        await db.flush()
    for nuevo, b in zip(arrastrados, arrastrar):
        db.add(CalendarioVeredicto(
            version_id=versionId, archivo_id=nuevo.id, decision_id=None, veredicto=por_imagen.APROBADA,
            decidido_por_id=base_veredictos[b.id].decidido_por_id,
        ))

    def archivo_de_imagen(orden: int) -> str | None:
        """De qué archivo es la imagen `orden` de la ronda: las que viajaron,
        por su parte (la del ZIP, por su lugar en el índice); las que sacó el
        servidor del ZIP, por la entrada de la que salieron."""
        if orden >= len(imagenes):
            return archivo_de_indice.get(del_zip.imagenes[orden - len(imagenes)].indice)
        indice = (por_parte.get(orden) or {}).get("indice")
        return archivo_de_indice.get(indice) if indice is not None else archivo_de_parte.get(orden)

    ids_de_imagenes: list[str] = []
    for orden, (datos, tipo, datos_mini, tipo_mini) in enumerate(leidas):
        ids_de_imagenes.append(reglas.nuevo_id("im"))
        db.add(CalendarioVersionImagen(
            id=ids_de_imagenes[-1], version_id=versionId, orden=orden, tipo_mime=tipo, datos=datos,
            tipo_mime_miniatura=tipo_mini, miniatura=datos_mini, tamano=len(datos), archivo_id=archivo_de_imagen(orden),
        ))
    for m in marcas:
        m.corregida = True
        m.corregida_en_version_id = versionId
        m.corregida_at = ahora
    await db.flush()
    await reglas.recalcular(db, entrega, tarea)
    # Si la IA ya miró exactamente estas imágenes en el control previo (Ivan,
    # 20/11/2026), la revisión de la versión sale de ahí y no se le paga dos
    # veces; desde el 21/11/2026, también en la primera ronda (el control del
    # pedido inicial). Con link o ZIP no: eso lo mira al entregar. Desde el
    # 26/11/2026 la huella lleva también lo que falta: la IA mira lo que
    # llegó, y un control hecho con otra lista no sirve. Uno hecho sin la
    # lista (una pantalla de antes, que la manda solo al entregar) sirve igual:
    # es el de siempre.
    crudas = [g for g, _, _, _ in leidas]
    del_control = bool(leidas) and await revision_ia.reusar_control(
        db, tarea_id=tarea_id, usuario_id=current_user.id, fase_id=fase.id, ronda=ronda,
        huella=revision_ia.huella_de(crudas, piezas_que_faltan), con_link=bool(link_ok),
        con_zip=zip_datos is not None, version_id=versionId, ids_de_imagenes=ids_de_imagenes,
        tambien=(revision_ia.huella_de(crudas),) if piezas_que_faltan is not None else (),
    )

    avisados = 0
    for uid in await _a_quien_avisar_lo_entregado(db, entrega, tarea, barra, current_user):
        if await reglas.avisar(
            db, uid,
            reglas.mensaje_para_revisar(
                _quien(current_user), tarea.titulo, barra.nombre, nota=comentario, reemplaza=reemplaza is not None,
            ),
            reglas.referencia(barra.id, tarea.id, versionId, f"revisar-{uid}"),
        ):
            avisados += 1
    # Quien entrega ya hizo lo que pedían sus avisos de esta tarjeta («pidió
    # cambios», «te toca entregar»): quedan leídos (H-111).
    await reglas.dar_por_leidos(db, current_user.id, barra.id, tarea.id)
    resumen = await _resumen(db, tarea_id)
    # El ZIP original, al final y antes de la revisión del calendario (su
    # fila es una sola para todos: no se la tiene tomada mientras se espera
    # el turno del ZIP). Lo que guarda cuenta para el tope hasta el commit.
    # Lo que subió al Drive mientras tanto (0143): cada original, con su
    # referencia en su archivo (o a la base, si el Drive no anduvo y entra en
    # el tope); el ZIP, su referencia.
    originales_a_la_base = await _poner_originales(originales_subiendo, fila_de_parte)
    zip_valor = await zip_al_drive if zip_al_drive is not None else None
    async with _guardar_el_zip(db, versionId, nombre_del_zip, zip_datos, bytes_imagenes, nombre_original=zip_nombre,
                               renombrado=zip_renombrado, valor=zip_valor,
                               originales=originales_a_la_base) as zip_guardado:
        rev = await _nueva_revision(db, barra.mundo)
        await db.commit()
    # La IA la revisa en segundo plano: arranca después de contestar (y ya
    # con la versión guardada, por el commit de arriba), abre su propia
    # sesión y no levanta nunca. Si falla, la entrega queda igual. El ZIP va
    # en memoria y el link lo baja ella (19/11/2026): la entrega no espera la
    # descarga. Lo que ya es imagen de la ronda no lo mira dos veces; y si del
    # ZIP no le queda ninguna imagen ni PDF por mirar (todo pasó a la ronda),
    # no se le pasa, como hacía antes la pantalla: así no queda ocupando
    # memoria mientras espera su turno.
    saltar_ia = zip_saltar | frozenset(del_zip.entradas)
    queda_para_la_ia = inventario is not None and any(
        e.clase != "otro" and e.indice not in saltar_ia for e in inventario
    )
    if revision_ia.activa() and not del_control and (leidas or queda_para_la_ia or link_ok):
        # La IA ve el ZIP con los nombres nuevos: sus observaciones nombran
        # «Header (web) 1920x416.png» y no «Artboard 3 copy.png».
        background_tasks.add_task(
            revision_ia.revisar_version, versionId,
            zip_datos=zip_datos if queda_para_la_ia else None,
            zip_nombre=nombre_del_zip if queda_para_la_ia else None,
            zip_saltar=saltar_ia, zip_paginas=dict(del_zip.paginas),
        )

    def en_el_zip(e: materiales.Entrada) -> str:
        """El nombre con el que quedó adentro del ZIP guardado."""
        return nuevo_de_indice.get(e.indice, e.nombre)

    return {
        "id": versionId, "rev": _rev_para(current_user, rev), "ronda": ronda, "entrega": resumen, "avisados": avisados,
        # La que reemplazó, si esperaba revisión (25/11/2026): su número.
        "reemplazo": reemplaza.ronda if reemplaza is not None else None,
        # Lo aprobado de antes que pasó solo a este envío (31/12/2026).
        "arrastrados": len(arrastrados),
        # Cómo quedó cada archivo (02/12/2026): el nombre, el SKU, la pieza y
        # si es de alguna medida del pedido.
        "archivos": _nombrados_json(nombrados),
        # El ZIP: si se guardó (si no, la pantalla avisa), cuántas imágenes de
        # la ronda salieron de él en el servidor, qué más se le va a mirar y
        # qué no es imagen ni PDF, para que quien entrega lo vea en el acto.
        # Desde el 02/12/2026, con el nombre que le puso la plataforma, el que
        # traía y si los de adentro quedaron renombrados.
        "zip": None if inventario is None else {
            "nombre": nombre_del_zip,
            "nombreOriginal": zip_nombre,
            "renombrado": zip_renombrado,
            "tamano": len(zip_datos),
            "guardado": zip_guardado,
            "sumadas": len(del_zip.imagenes),
            "archivos": [en_el_zip(e) for e in inventario if e.clase != "otro" and e.indice not in saltar_ia],
            "ignorados": [en_el_zip(e) for e in inventario if e.clase == "otro"],
        },
    }


@router.post("/versiones/{version_id}/archivos", status_code=201)
@limiter.limit("20/minute")
async def sumar_archivos(
    request: Request,
    background_tasks: BackgroundTasks,
    version_id: str,
    nota: str = Form("", max_length=1000),
    faltan: str | None = Form(None, max_length=20_000),
    imagenes: list[UploadFile] | None = File(None),
    miniaturas: list[UploadFile] | None = File(None),
    archivos: str | None = Form(None, max_length=reglas.LARGO_ARCHIVOS),
    cabeceras: list[UploadFile] | None = File(None),
    originales: list[UploadFile] | None = File(None),
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Sumar archivos a la versión que está esperando revisión, sin mandar
    una nueva (25/11/2026, Ivan: "si solo les faltó algo, pueden sumarlo a
    la versión actual sin generar una nueva").

    Desde el 02/12/2026 lo que se suma también se nombra (`archivos`, solo
    con `parte`, y `cabeceras`, como al entregar), sin repetir los nombres
    que ya tiene el envío; y si la tarjeta pide el SKU, cada imagen lo lleva.

    Solo quien la hace (`puede_entregar`), solo a la última versión de la
    fase en curso, mientras nadie la decidió (si ya la empezaron a aprobar,
    lo que se sume lo tienen que ver todos: va como versión nueva), y hasta
    MAX_IMAGENES por versión. Queda anotado en la conversación de la tarjeta
    («Sumé 1 archivo a la versión 2: …», con la nota si la hay), le avisa a
    quien la revisa y la IA la vuelve a mirar entera.

    `faltan` (JSON, como al entregar): las piezas del pedido que siguen
    faltando, medidas de nuevo en el navegador con lo que se suma. Solo
    achica la lista de la versión: sumar no hace faltar nada.

    `originales` (01/01/2027), como al entregar: el de cada imagen, al Drive
    del almacén, para guardarlo en «Materiales aprobados» si se aprueba."""
    imagenes, miniaturas = imagenes or [], miniaturas or []
    version = await db.get(CalendarioVersion, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Ese envío ya no existe")
    tarea, barra = await _tarea_y_barra(db, version.tarea_id, current_user, bloquear=True)
    entrega = await _entrega_bloqueada(db, tarea.id)
    if not puede_entregar(current_user, tarea):
        raise HTTPException(status_code=403, detail="Suma archivos solo quien hace la tarea")
    # Con la entrega bloqueada, se vuelve a leer: pudieron decidirla recién.
    await db.refresh(version)
    if reglas.archivada_sin_terminar(entrega):
        raise HTTPException(
            status_code=409,
            detail="Esta tarjeta está archivada: para entregarla, el equipo tiene que sacarla del archivo",
        )
    if version.fase_id != entrega.fase_actual_id or version.estado != "revision":
        raise HTTPException(
            status_code=409,
            detail="Ese envío ya no está esperando revisión: volvé a mandarlo a aprobar con todo",
        )
    if await reglas.decisiones_de(db, version.id):
        raise HTTPException(
            status_code=409,
            detail="Ya lo empezaron a revisar: para sumar algo, volvé a mandarlo a aprobar con todo",
        )
    if not imagenes:
        raise HTTPException(status_code=422, detail="Elegí al menos una imagen para sumar")
    try:
        quedan = reglas.faltan_validas(faltan)
        filas = reglas.archivos_validos(archivos, len(imagenes))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if len(miniaturas) != len(imagenes):
        raise HTTPException(status_code=422, detail="Falta la miniatura de alguna imagen: volvé a elegirlas")
    por_parte = {f["parte"]: f for f in filas or []}
    # La nomenclatura (31/12/2026), como al entregar: con la lista de la pantalla de hoy.
    contexto = _contexto_de_nomenclatura(tarea, barra) if filas is not None else None
    pide_sku = reglas.requiere_sku(tarea, entrega)
    if pide_sku:
        if filas is None:
            raise HTTPException(status_code=422, detail=reglas.SKU_RECARGAR)
        sin_sku = reglas.mensaje_de_sku(
            [(nombre, _sku_o_del_nombre(nombre, (por_parte.get(i) or {}).get("sku"), True))
             for i, im in enumerate(imagenes) for nombre in [_nombre_de_suelta(i, por_parte.get(i), im)]]
        )
        if sin_sku:
            raise HTTPException(status_code=422, detail=sin_sku)
    if contexto is not None:
        sin_pieza = nomenclatura.les_falta_la_pieza(
            [{"origen": "suelta", "nombre": _nombre_de_suelta(i, por_parte.get(i), im),
              "pieza": (por_parte.get(i) or {}).get("pieza")} for i, im in enumerate(imagenes)],
            nomenclatura.indice(), contexto["material"],
        )
        if sin_pieza:
            raise HTTPException(status_code=422, detail=nomenclatura.falta_la_pieza(sin_pieza))
    ya = (await db.execute(
        select(func.count(), func.max(CalendarioVersionImagen.orden))
        .where(CalendarioVersionImagen.version_id == version.id)
    )).one()
    cuantas, ultimo_orden = int(ya[0] or 0), ya[1]
    if cuantas + len(imagenes) > MAX_IMAGENES:
        lugar = MAX_IMAGENES - cuantas
        raise HTTPException(
            status_code=422,
            detail=(f"Este envío ya tiene {cuantas} y entran hasta {MAX_IMAGENES}"
                    + (f": podés sumar {lugar} más" if lugar > 0 else "")
                    + ". Si hace falta más, volvé a mandarlo a aprobar con todo"),
        )
    leidas = []
    for i, (grande, mini) in enumerate(zip(imagenes, miniaturas), 1):
        cual = f"La imagen {i}" if len(imagenes) > 1 else "La imagen"
        datos, tipo = await _leer(grande, MAX_BYTES_IMAGEN, cual)
        datos_mini, tipo_mini = await _leer(mini, MAX_BYTES_MINIATURA, f"La miniatura de {cual.lower()}")
        leidas.append((datos, tipo, datos_mini, tipo_mini))
    await exigir_lugar(db, sum(len(g) + len(m) for g, _, m, _ in leidas))
    if quedan is not None and version.faltan:
        # Si ya no falta ninguna, la lista queda vacía: se midió y está todo (H-035).
        version.faltan = [p for p in version.faltan if p in quedan]
        if not version.faltan:
            version.por_que_faltan = None
    # Cómo se llama lo que se suma (02/12/2026): sin repetir los nombres que
    # ya tiene el envío, y sin quitarle a ninguno de antes su pieza.
    ya_estan = (await db.execute(
        select(CalendarioVersionArchivo).where(CalendarioVersionArchivo.version_id == version.id)
        .order_by(CalendarioVersionArchivo.orden)
    )).scalars().all()
    del_cabeceras = await _leer_cabeceras(cabeceras or [], len(imagenes))
    envio = [_suelta_para_nombrar(i, por_parte.get(i), imagenes[i], leidas[i][0], del_cabeceras[i])
             for i in range(len(imagenes))]
    originales_subiendo = await _recibir_originales(originales or [], envio, del_cabeceras)
    piezas_pedidas = tipos_de_tarea.piezas_del_pedido(tarea.tipo, list(tarea.opciones or []))
    if contexto is not None:
        nombrados = nomenclatura.nombres_con_nomenclatura(
            envio, piezas_pedidas, _base_de_los_nombres(tarea, barra), pide_sku, nomenclatura.indice(), contexto,
            ocupados=[a.nombre for a in ya_estan], cubiertas=[a.pieza for a in ya_estan if a.pieza],
        )
    else:
        nombrados = nombres_de_archivos.nombres_del_envio(
            envio, piezas_pedidas, _base_de_los_nombres(tarea, barra), pide_sku,
            ocupados=[a.nombre for a in ya_estan], cubiertas=[a.pieza for a in ya_estan if a.pieza],
        )
    primer_archivo = (ya_estan[-1].orden + 1) if ya_estan else 0
    nuevos_archivos = [_fila_de_archivo(version.id, tarea.id, primer_archivo + i, a, n)
                       for i, (a, n) in enumerate(zip(envio, nombrados))]
    # Lo sumado también puede ser el reemplazo de algo que tenía cambios en el
    # último envío decidido (31/12/2026): queda en la historia de esa pieza.
    # Lo que ya sigue a algo de antes (otro reemplazo, lo arrastrado) no cuenta.
    base_archivos, base_veredictos = await _base_para_arrastrar(db, version.fase_id, antes_de=version.ronda)
    ya_siguen = {a.anterior_id for a in ya_estan if a.anterior_id}
    de_antes = [b for b in _de_antes(base_archivos, base_veredictos) if b.id not in ya_siguen]
    elegidos = {parte: f["reemplaza"] for parte, f in por_parte.items() if f.get("reemplaza")}
    for lugar, base_id in por_imagen.emparejar([_clave_de(f) for f in nuevos_archivos], de_antes, elegidos).items():
        nuevos_archivos[lugar].anterior_id = base_id
    db.add_all(nuevos_archivos)
    await db.flush()
    orden = (ultimo_orden if ultimo_orden is not None else -1) + 1
    for (datos, tipo, datos_mini, tipo_mini), archivo in zip(leidas, nuevos_archivos):
        db.add(CalendarioVersionImagen(
            id=reglas.nuevo_id("im"), version_id=version.id, orden=orden, tipo_mime=tipo, datos=datos,
            tipo_mime_miniatura=tipo_mini, miniatura=datos_mini, tamano=len(datos), archivo_id=archivo.id,
        ))
        orden += 1
    # Queda en la conversación de la tarjeta: lo ven el equipo y la agencia, y
    # cambia la huella (la tarjeta abierta del otro lado se pone al día sola).
    # Nombra el envío por su fecha, no por un número (26/11/2026).
    db.add(CalendarioComentario(
        id=reglas.nuevo_id("co"), tarea_id=tarea.id, autor_id=current_user.id,
        texto=reglas.texto_de_archivos_sumados(len(leidas), version.created_at, nota),
    ))
    await db.flush()

    avisados = 0
    mensaje = reglas.mensaje_de_archivos_sumados(_quien(current_user), len(leidas), tarea.titulo, nota)
    referencia = reglas.referencia(barra.id, tarea.id, version.id, f"sumados-{cuantas + len(leidas)}")
    for uid in await _a_quien_avisar_lo_entregado(db, entrega, tarea, barra, current_user):
        if await reglas.avisar(db, uid, mensaje, referencia):
            avisados += 1
    # La IA la vuelve a mirar entera, con lo sumado (si ya la había mirado; si
    # está mirándola ahora, lo sumado lo ve quien revisa).
    volver_a_mirar = False
    anterior_ia = await db.get(CalendarioRevisionIA, version.id)
    if anterior_ia is not None and anterior_ia.estado != "pendiente":
        await db.delete(anterior_ia)
        volver_a_mirar = True
    elif anterior_ia is None:
        volver_a_mirar = True
    resumen = await _resumen(db, tarea.id)
    originales_a_la_base = await _poner_originales(originales_subiendo, dict(enumerate(nuevos_archivos)))
    async with _guardar_el_zip(db, version.id, None, None, sum(len(g) + len(m) for g, _, m, _ in leidas),
                               originales=originales_a_la_base):
        rev = await _nueva_revision(db, barra.mundo)
        await db.commit()
    if volver_a_mirar and revision_ia.activa():
        background_tasks.add_task(revision_ia.revisar_version, version.id)
    return {
        "id": version.id, "ronda": version.ronda, "sumadas": len(leidas), "rev": _rev_para(current_user, rev),
        "entrega": resumen, "avisados": avisados,
        # Como en el detalle: la lista vacía es «se midió y no falta nada»;
        # null, que no se pudo medir (H-035). Con `or []` una versión sin
        # medir volvía como si estuviera todo.
        "faltan": list(version.faltan) if version.faltan is not None else None,
        # Cómo quedó cada archivo sumado (02/12/2026).
        "archivos": _nombrados_json(nombrados),
    }


# ---------------------------------------------------------------------------
# Decidir
# ---------------------------------------------------------------------------

class MarcaNueva(BaseModel):
    imagenId: str = Field(..., pattern=_ID)
    x: float = Field(..., ge=0, le=1)
    y: float = Field(..., ge=0, le=1)
    texto: str = Field(..., min_length=1, max_length=1000)
    # Si el aprobador la armó desde una observación de la IA ("Hacer marca"):
    # la observación queda como convertida. La marca es una marca más, del
    # aprobador; para la agencia no hay diferencia.
    observacionIA: str | None = Field(None, pattern=_ID)

    @field_validator("texto")
    @classmethod
    def _sin_espacios(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Cada marca necesita un texto: qué hay que cambiar")
        return v


class VeredictoNuevo(BaseModel):
    """Lo que se dice de UN archivo del envío (31/12/2026, ver app/services/veredictos.py)."""
    archivoId: str = Field(..., pattern=_ID)
    # 'aprobada' o 'cambios': lo controla veredictos.controlar, con un mensaje para la persona.
    veredicto: str = Field(..., max_length=20)
    # Lo que tiene que cambiar en ESE archivo (lo lee la agencia, con sus marcas).
    comentario: str | None = Field(None, max_length=por_imagen.LARGO_COMENTARIO)


class DecisionNueva(BaseModel):
    # 'aprobada', 'cambios' o 'avanzar' (reglas.DECISIONES). Es un texto y no un Literal
    # a propósito: así el 422 de «aprobado con cambios» (que ya no existe,
    # 19/11/2026) lleva un mensaje para la persona y no el genérico de
    # pydantic. Lo controla reglas.validar_decision al decidir.
    decision: str = Field(..., max_length=40)
    # Lo que lee la agencia, con las marcas.
    comentario: str | None = Field(None, max_length=5000)
    marcas: list[MarcaNueva] = Field(default_factory=list, max_length=MAX_MARCAS)
    # Solo para el equipo: la agencia nunca la ve (0069).
    notaInterna: str | None = Field(None, max_length=5000)
    # Imagen por imagen (0142, Ivan, 31/12/2026: «aprobar por imagen y no tanto
    # por tarea entregada»): uno por cada archivo del envío, también los que
    # vienen aprobados de antes. Sin la lista (una pantalla de antes, o
    # arrastrar la tarjeta en el tablero) se decide sobre todo el envío, como
    # siempre, y no queda nada para arrastrar.
    veredictos: list[VeredictoNuevo] | None = Field(None, max_length=por_imagen.MAX_VEREDICTOS)


@router.post("/versiones/{version_id}/decision")
async def decidir(
    version_id: str,
    payload: DecisionNueva,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    try:
        decision = reglas.validar_decision(payload.decision)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    version = await db.get(CalendarioVersion, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Ese envío ya no existe")
    if externos.es_externo(current_user):
        # La agencia entrega; aprobar o pedir cambios es de la casa. No se la
        # puede poner en la cadena (ver configurar_entregas) y acá tampoco
        # decide como respaldo.
        raise HTTPException(status_code=403, detail="Una cuenta externa no aprueba ni pide cambios")
    tarea, barra = await _tarea_y_barra(db, version.tarea_id, current_user, bloquear=True)
    entrega = await _entrega_bloqueada(db, tarea.id)
    # Con la entrega bloqueada, se vuelve a leer: otro pudo haber decidido.
    await db.refresh(version)
    if version.fase_id != entrega.fase_actual_id:
        raise HTTPException(status_code=409, detail="Eso ya no es lo que está esperando revisión: recargá")
    if version.estado == reglas.REEMPLAZADA:
        # Mientras la revisaba, la agencia mandó otra (25/11/2026).
        raise HTTPException(
            status_code=409,
            detail="La agencia volvió a mandar mientras revisabas: recargá para ver lo último",
        )
    if reglas.archivada_sin_terminar(entrega):
        raise HTTPException(
            status_code=409,
            detail="Esta tarjeta está archivada: para decidirla, el equipo tiene que sacarla del archivo",
        )
    resultado, avisados = await _aplicar_decision(
        db, current_user, tarea, barra, entrega, version, decision,
        comentario=payload.comentario, marcas=payload.marcas, nota_interna=payload.notaInterna,
        veredictos=payload.veredictos,
    )
    # Quien decide ya hizo lo que pedía su «Te toca revisarla»: sus avisos de
    # esta tarjeta quedan leídos (H-111).
    await reglas.dar_por_leidos(db, current_user.id, barra.id, tarea.id)
    resumen = await _resumen(db, tarea.id)
    rev = await _nueva_revision(db, barra.mundo)
    tarea_id = tarea.id
    await db.commit()
    # Lo aprobado, al Drive (0143): ya quedó anotado con la decisión; el Drive
    # trabaja después de contestar (aprobar sigue siendo instantáneo).
    if resultado in aprobados_drive.DECIDIDOS:
        background_tasks.add_task(aprobados_drive.archivar_en_segundo_plano, tarea_id)
    return {
        "id": version.id, "rev": _rev_para(current_user, rev), "resultado": resultado, "entrega": resumen,
        "avisados": avisados,
    }


class Devolucion(BaseModel):
    """Lo que hay que cambiar de una pieza que ya estaba aprobada."""
    comentario: str = Field(..., max_length=5000)

    @field_validator("comentario")
    @classmethod
    def _con_texto(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Escribí qué hay que cambiar")
        return v


@router.post("/tareas/{tarea_id}/devolver")
async def devolver_aprobada(
    tarea_id: str,
    payload: Devolucion,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Devolver una pieza que ya estaba aprobada, con lo que hay que cambiar.

    Pedido de Ivan (17/11/2026): con la última fase aprobada la tarjeta
    quedaba cerrada y no había dónde escribir para "volver para atrás el
    arte". Ahora quien la aprueba (o quien lidera) la devuelve con un texto:
    se abre una fase nueva al final, sin tope, que guarda ese texto, y a quien
    entrega le llega el aviso. La tarjeta deja de estar finalizada (y
    archivada, si ya lo estaba) y la tarea vuelve a en proceso: es lo que hace
    `recalcular` cuando vuelve a haber algo para entregar.

    Desde el 26/11/2026 la fase nueva no es «Entrega 2», «Entrega 3»... (Ivan:
    "eliminar «entrega 1, entrega 2, entrega 3…»"): se llama con la fecha
    («Reabierta el 26/11», ver reglas.nombre_de_reapertura), queda por dentro
    y la pantalla muestra el motivo con esa fecha. Las «Entrega N» que ya
    existen quedan como historia."""
    if externos.es_externo(current_user):
        raise HTTPException(status_code=403, detail="Una cuenta externa no devuelve piezas")
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user, bloquear=True)
    entrega = await _entrega_bloqueada(db, tarea.id)
    if entrega.momento != "aprobada":
        raise HTTPException(
            status_code=409,
            detail="Esta pieza todavía no está aprobada: los cambios se piden al revisar la entrega",
        )
    if not reglas.puede_devolver(
        current_user.id, _puede_gestionar_tareas(current_user), list(entrega.aprobadores or []), entrega.momento,
    ):
        raise HTTPException(
            status_code=403,
            detail="La devuelve quien la aprueba o quien lidera las tareas",
        )
    ultimo_orden = (await db.execute(
        select(func.max(CalendarioFase.orden)).where(CalendarioFase.tarea_id == tarea.id)
    )).scalar_one()
    nombre = reglas.nombre_de_reapertura(alcance.hoy_en_uruguay())
    fase = CalendarioFase(
        id=reglas.nuevo_id("fa"), tarea_id=tarea.id, orden=(ultimo_orden if ultimo_orden is not None else -1) + 1,
        nombre=nombre, estado="pendiente", motivo=payload.comentario, abierta_por_id=current_user.id,
    )
    db.add(fase)
    await db.flush()
    await reglas.recalcular(db, entrega, tarea)

    avisados = 0
    mensaje = reglas.mensaje_de_reapertura(current_user.full_name, tarea.titulo, barra.nombre, payload.comentario)
    for uid in await reglas.destinatarios_de_la_tarjeta(db, tarea, barra.mundo):
        if uid != current_user.id and await reglas.avisar(
            db, uid, mensaje, reglas.referencia(barra.id, tarea.id, fase.id, "devuelta"),
        ):
            avisados += 1
    resumen = await _resumen(db, tarea.id)
    rev = await _nueva_revision(db, barra.mundo)
    await db.commit()
    return {"id": tarea.id, "fase": {"id": fase.id, "nombre": nombre}, "rev": _rev_para(current_user, rev),
            "entrega": resumen, "avisados": avisados}


async def _aplicar_decision(
    db: AsyncSession, current_user: User, tarea: CalendarioTarea, barra: CalendarioBarra,
    entrega: CalendarioEntrega, version: CalendarioVersion, decision: str, *,
    comentario: str | None, marcas: list, nota_interna: str | None,
    veredictos: list[VeredictoNuevo] | None = None,
) -> tuple[str, int]:
    """Aprobar o pedir cambios sobre la versión que espera, con la tarea y la
    entrega ya bloqueadas. Es lo mismo desde el revisor (POST /decision) que
    arrastrando la tarjeta en el tablero (POST /mover): las reglas de la
    cadena son una sola. No hace commit. Devuelve (resultado de la versión, a
    cuántos se avisó). `decision` ya viene validada (reglas.validar_decision):
    'aprobada', 'cambios' o 'avanzar' (el OK a la ronda para que la agencia
    siga con lo que falta, 25/11/2026: no aprueba la fase).

    Con `veredictos` (31/12/2026), imagen por imagen: cada archivo del envío
    (también lo arrastrado) va «Aprobada» o «Con cambios», con su comentario;
    las marcas, solo en los que tienen cambios; y la decisión tiene que ser la
    que sale de ellos (ver veredictos.controlar). Quedan anotados con la
    decisión, y a la agencia le llega qué quedó aprobado y qué no."""
    comentario = (comentario or "").strip() or None
    nota_interna = (nota_interna or "").strip() or None
    if decision in ("aprobada", reglas.AVANZAR) and marcas:
        # Con marcas no hay aprobación: desde el 19/11/2026 una marca es
        # siempre algo que la agencia tiene que corregir en otra ronda. Lo
        # mismo con el OK para avanzar.
        boton = "Aprobar" if decision == "aprobada" else "Avanzar"
        raise HTTPException(
            status_code=422,
            detail=f"Con marcas, elegí «Pedir cambios»: «{boton}» las perdería",
        )
    if decision == "cambios" and not marcas and not comentario and veredictos is None:
        # La nota interna no cuenta: quien entrega no la ve, y no sabría qué cambiar.
        # Imagen por imagen, lo controla veredictos.controlar (cada una con cambios
        # dice qué: su marca, su comentario o el general).
        raise HTTPException(status_code=422, detail="Decí qué hay que cambiar: poné una marca sobre la imagen o un comentario")

    aprobadores = list(entrega.aprobadores or [])
    previas = await reglas.decisiones_de(db, version.id)
    try:
        aprobador, orden, _ = reglas.lugar_para_decidir(
            current_user.id, _puede_gestionar_tareas(current_user), aprobadores, previas,
            _autor(tarea, version.subida_por_id),
        )
    except NoPuedeDecidir as exc:
        raise HTTPException(status_code=exc.codigo, detail=str(exc))

    # Las imágenes que se ven al revisar: las del envío y las de lo que viene
    # aprobado de antes (31/12/2026), cada una con su archivo.
    conjunto = await _conjunto_del_envio(db, version.id)
    imagen_a_archivo = await _imagenes_del_conjunto(db, version.id, conjunto)
    ids_imagenes = set(imagen_a_archivo)
    if any(m.imagenId not in ids_imagenes for m in marcas):
        raise HTTPException(status_code=422, detail="Una marca está sobre una imagen que no es de este envío")
    por_archivo: dict[str, tuple[str, str | None]] | None = None
    if veredictos is not None:
        if not conjunto:
            # Un envío de antes del 02/12/2026, o solo un link: no hay archivos que revisar de a uno.
            raise HTTPException(status_code=422, detail="Este envío no trae archivos para revisar uno por uno: recargá")
        por_archivo = {}
        for v in veredictos:
            if v.archivoId in por_archivo:
                raise HTTPException(status_code=422, detail="Una imagen viene dos veces: recargá")
            por_archivo[v.archivoId] = (v.veredicto, (v.comentario or "").strip() or None)
        try:
            por_imagen.controlar(
                decision, por_archivo, [a.id for a in conjunto],
                Counter(imagen_a_archivo.get(m.imagenId) for m in marcas), comentario is not None,
                nombres={a.id: a.nombre for a in conjunto},
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if decision == reglas.AVANZAR and not comentario and reglas.vinieron_todas(
        len(tipos_de_tarea.piezas_del_pedido(tarea.tipo, list(tarea.opciones or []))), len(ids_imagenes),
        version.faltan,
    ):
        # La nota interna no cuenta: la agencia no la ve (como al pedir cambios).
        raise HTTPException(status_code=422, detail=_AVANZAR_CON_TODO)

    ahora = datetime.now(timezone.utc)
    nueva = CalendarioDecision(
        version_id=version.id, aprobador_id=aprobador, decidido_por_id=current_user.id, orden=orden,
        decision=decision, comentario=comentario, nota_interna=nota_interna,
    )
    db.add(nueva)
    if por_archivo is not None:
        # Cada veredicto, con la decisión (hace falta su número) y en el orden del envío.
        await db.flush()
        for a in conjunto:
            veredicto, de_este = por_archivo[a.id]
            db.add(CalendarioVeredicto(
                version_id=version.id, archivo_id=a.id, decision_id=nueva.id, veredicto=veredicto,
                comentario=de_este, decidido_por_id=current_user.id,
            ))
    hay = (await db.execute(
        select(func.coalesce(func.max(CalendarioMarca.numero), 0)).where(CalendarioMarca.version_id == version.id)
    )).scalar_one()
    de_la_ia: dict[str, tuple[str, int]] = {}
    for i, m in enumerate(marcas, 1):
        marca_id = reglas.nuevo_id("mk")
        # Solo hay marcas de tipo "cambio" (las tilda la agencia al
        # reentregar). El tipo "ajuste" era el del aprobado con cambios: ya no
        # se crea (19/11/2026); la columna queda por las marcas viejas.
        db.add(CalendarioMarca(
            id=marca_id, version_id=version.id, imagen_id=m.imagenId, tarea_id=tarea.id,
            numero=hay + i, x=m.x, y=m.y, texto=m.texto, tipo="cambio", autor_id=current_user.id,
        ))
        if m.observacionIA:
            de_la_ia[m.observacionIA] = (marca_id, hay + i)
    if de_la_ia:
        # Las observaciones de la IA que se hicieron marca. Si no hay revisión
        # (o no es de esta versión), no pasa nada: la marca ya está.
        revision = await db.get(CalendarioRevisionIA, version.id, with_for_update=True)
        if revision is not None and revision.estado == "lista":
            revision.observaciones = revision_ia.marcar_convertidas(
                list(revision.observaciones or []), de_la_ia, current_user.id, ahora,
            )

    resultado = reglas.resultado_de_version(aprobadores, previas + [(aprobador, decision)])
    fase = await db.get(CalendarioFase, version.fase_id)
    if resultado in ("aprobada", "cambios", reglas.AVANZAR):
        version.estado = resultado
        version.decidida_at = ahora
    if resultado == "aprobada":
        fase.estado = "aprobada"
        fase.aprobada_at = ahora
    await db.flush()
    await reglas.recalcular(db, entrega, tarea)
    # Lo aprobado, al Drive (0143, Ivan, 31/12/2026: «cuando nosotros
    # aprobamos una imagen, que se guarde automáticamente en el Drive»): queda
    # anotado en esta misma transacción, así una aprobación nunca se pierde
    # porque el Drive no anduvo; el Drive trabaja después de contestar.
    await aprobados_drive.anotar(
        db, tarea=tarea, barra=barra, version_id=version.id, resultado=resultado,
        veredicto_de=None if por_archivo is None else {k: v for k, (v, _) in por_archivo.items()},
        usuario_id=current_user.id,
    )

    # Los avisos: uno por persona y por decisión, nunca a uno mismo. Lo que
    # es "para quien la hace" le llega a la persona asignada y, si la tarjeta
    # es de una agencia, a todas sus cuentas (16/11/2026: "volvió con cambios
    # → a la agencia").
    quien = _quien(current_user)
    quienes_la_hacen = await reglas.destinatarios_de_la_tarjeta(db, tarea, barra.mundo)
    avisados = 0

    async def avisar(uid: int | None, mensaje: str, evento: str) -> None:
        nonlocal avisados
        if uid is None or uid == current_user.id:
            return
        if await reglas.avisar(db, uid, mensaje, reglas.referencia(barra.id, tarea.id, version.id, evento)):
            avisados += 1

    if resultado == "revision":
        # Aprobó y sigue la cadena: le toca al siguiente. A quien entrega no
        # se le avisa: no tiene nada que hacer todavía, y sería ruido.
        siguiente = entrega.aprobador_de_turno_id
        if siguiente is not None and siguiente != current_user.id:
            mando = (await _nombres(db, [version.subida_por_id])).get(version.subida_por_id, "")
            await avisar(siguiente, reglas.mensaje_para_revisar(
                mando, tarea.titulo, barra.nombre, aprobo_antes=quien,
            ), f"revisar-{siguiente}")
    elif resultado == "cambios":
        # Imagen por imagen (31/12/2026): lo que quedó aprobado y lo que no
        # («de los 4 que mandaste, 2 quedaron aprobados y 2 necesitan cambios»).
        if por_archivo is None:
            mensaje = reglas.mensaje_de_cambios(quien, tarea.titulo, len(marcas))
        else:
            mensaje = por_imagen.mensaje_de_veredictos(quien, tarea.titulo, _resumen_de_veredictos(conjunto, por_archivo))
        for uid in quienes_la_hacen:
            await avisar(uid, mensaje, "cambios")
    elif resultado == reglas.AVANZAR:
        # El OK para avanzar (25/11/2026): a quien la hace, que siga con lo
        # que falta. La fase no se aprobó: nada para quien la pidió.
        if por_archivo is None:
            mensaje = reglas.mensaje_de_avanzar(quien, tarea.titulo, comentario)
        else:
            mensaje = por_imagen.mensaje_de_veredictos(
                quien, tarea.titulo, _resumen_de_veredictos(conjunto, por_archivo),
                sigue="Seguí con lo que falta." + (f" Dice: «{comentario}»" if comentario else ""),
            )
        for uid in quienes_la_hacen:
            await avisar(uid, mensaje, "avanzar")
    else:
        terminada = entrega.momento == "aprobada"
        siguiente_fase = None
        if not terminada and entrega.fase_actual_id:
            siguiente_fase = (await db.get(CalendarioFase, entrega.fase_actual_id)).nombre
        for uid in quienes_la_hacen:
            await avisar(uid, reglas.mensaje_de_aprobacion(
                quien, fase.nombre, tarea.titulo,
                siguiente_fase=siguiente_fase, sigue_revisando=None, terminada=terminada,
            ), "aprobada")
        # Finalizada: además, a quien la pidió (16/11/2026).
        if terminada and tarea.creado_por_id not in quienes_la_hacen:
            await avisar(tarea.creado_por_id, reglas.mensaje_de_tarjeta_finalizada(tarea.titulo, barra.nombre), "hecha")
    return resultado, avisados


# ---------------------------------------------------------------------------
# Lo aprobado en el Drive (0143, 01/01/2027)
# ---------------------------------------------------------------------------
# «Ver lo aprobado en el Drive», en la ficha de la acción y en la tarjeta: la
# carpeta de la acción («cualquiera con el link puede ver») y cuántos archivos
# hay, cuántos se están guardando y cuáles no tienen el original. Solo el
# equipo: la carpeta junta lo aprobado de todas las agencias de la acción, así
# que una cuenta externa recibe 403 (Ivan, 01/01/2027: la agencia no ve el link).

_APROBADOS_DEL_EQUIPO = "Lo aprobado en el Drive lo ve el equipo"


@router.get("/barras/{barra_id}/aprobados")
async def aprobados_de_la_accion(
    barra_id: str,
    current_user: User = Depends(require_permission("calendario.view")),
    db: AsyncSession = Depends(get_db),
):
    """{link, carpeta, archivados, pendientes, fallidos, sinOriginal} de la
    acción. `link` en null mientras no se guardó nada (la carpeta se crea con
    el primer archivo aprobado)."""
    if externos.es_externo(current_user):
        raise HTTPException(status_code=403, detail=_APROBADOS_DEL_EQUIPO)
    barra = await _barra_o_404(db, barra_id, current_user)
    return await aprobados_drive.estado_de_la_carpeta(db, barra.id)


@router.get("/tareas/{tarea_id}/aprobados")
async def aprobados_de_la_tarjeta(
    tarea_id: str,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Lo mismo desde la tarjeta: la carpeta de su acción (o la suya, si no
    tiene acción), con `tarea`: cuántos de esos son de esta tarjeta."""
    if externos.es_externo(current_user):
        raise HTTPException(status_code=403, detail=_APROBADOS_DEL_EQUIPO)
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user)
    if not _puede_ver(current_user, barra.mundo, tarea):
        raise HTTPException(status_code=404, detail=_NO_EXISTE_LA_TAREA)
    return await aprobados_drive.estado_de_la_carpeta(
        db, aprobados_drive.clave_de_carpeta(barra.id, tarea.id), tarea.id)


# ---------------------------------------------------------------------------
# Mover la tarjeta en el tablero
# ---------------------------------------------------------------------------

def _quien_mueve(usuario: User, tarea: CalendarioTarea, entrega: CalendarioEntrega, decide: bool) -> reglas.QuienMueve:
    """Lo que esta persona puede hacer con esta tarjeta (ver reglas.movimiento)."""
    externo = externos.es_externo(usuario)
    del_equipo = not externo and (
        _puede_gestionar_tareas(usuario)
        or usuario.id in (tarea.creado_por_id, entrega.creado_por_id)
        or usuario.id in list(entrega.aprobadores or [])
    )
    return reglas.QuienMueve(
        es_externo=externo, entrega=puede_entregar(usuario, tarea), decide=decide and not externo,
        del_equipo_de_la_tarjeta=del_equipo,
        # El equipo de Tienda la mueve a cualquier columna (18/11/2026).
        libre=not externo,
    )


class Movimiento(BaseModel):
    # La columna donde la pantalla veía la tarjeta: si ya no está ahí (otra
    # persona la movió recién), no se mueve nada y se avisa.
    desde: Literal["ingresado", "en-proceso", "esperando", "finalizado", "archivado"]
    a: Literal["ingresado", "en-proceso", "esperando", "finalizado", "archivado"]
    # "¿Qué hay que cambiar?", al devolverla a En proceso.
    comentario: str | None = Field(None, max_length=5000)


@router.post("/tareas/{tarea_id}/mover")
async def mover(
    tarea_id: str,
    payload: Movimiento,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_permission("tablero.view")),
    db: AsyncSession = Depends(get_db),
):
    """Arrastrar una tarjeta a otra columna del tablero (o "Mover a…"). Las
    reglas son del servidor (reglas.movimiento): quien entrega arranca;
    Esperando feedback se llega entregando (POST /versiones); el equipo pide
    cambios o aprueba respetando la cadena, y archiva o saca del archivo."""
    tarea, barra = await _tarea_y_barra(db, tarea_id, current_user, bloquear=True)
    if not _puede_ver(current_user, barra.mundo, tarea):
        raise HTTPException(status_code=404, detail=_NO_EXISTE_LA_TAREA)
    entrega = await _entrega_bloqueada(db, tarea_id)
    actual = reglas.columna_de_entrega(entrega)
    if payload.desde != actual:
        raise HTTPException(
            status_code=409,
            detail=f"Esta tarjeta ya se movió: ahora está en {reglas.NOMBRES_DE_COLUMNA[actual]}.",
        )
    hay_versiones = (await db.execute(
        select(func.count()).select_from(CalendarioVersion).where(CalendarioVersion.tarea_id == tarea_id)
    )).scalar_one() > 0
    version = await _ultima_version(db, entrega.fase_actual_id) if entrega.momento == "revision" else None
    decide = False
    if version is not None and version.estado == "revision":
        decide, _ = _puede_decidir(current_user, tarea, entrega, version, await reglas.decisiones_de(db, version.id))
    quien = _quien_mueve(current_user, tarea, entrega, decide)
    try:
        accion = reglas.movimiento(
            actual, payload.a, quien, hay_versiones=hay_versiones, vuelve_a=reglas.columna_al_desarchivar(entrega),
        )
    except reglas.MovimientoInvalido as exc:
        raise HTTPException(status_code=exc.codigo, detail=str(exc))

    ahora = datetime.now(timezone.utc)
    avisados = 0
    resultado = None
    if accion == "nada":
        return {"id": tarea_id, "columna": actual, "rev": None, "avisados": 0}
    al_drive = False
    if accion == "a-mano":
        await _mover_a_mano(db, entrega, tarea, actual, payload.a, ahora, current_user)
        if payload.a == "finalizado":
            # Llevarla a Finalizado a mano también guarda lo aprobado en el
            # Drive (Ivan, 01/01/2027): se da por aprobada, así que también lo
            # que esperaba revisión. Lo que volvió con cambios, no.
            al_drive = await aprobados_drive.anotar_lo_aprobado(
                db, tarea=tarea, barra=barra, usuario_id=current_user.id) > 0
    elif accion == "arrancar":
        entrega.columna_manual = None
        entrega.iniciada_at = ahora
        # La ficha muestra el estado de la tarea: si la agencia la arrancó,
        # que no siga diciendo «Pendiente» hasta la primera entrega (16/11/2026).
        if tarea.estado == "pendiente":
            tarea.estado = "en-proceso"
    elif accion == "volver":
        entrega.columna_manual = None
        entrega.iniciada_at = None
        # Volver a Ingresado solo se puede sin nada entregado: vuelve a pendiente.
        if tarea.estado == "en-proceso":
            tarea.estado = "pendiente"
    elif accion in ("aprobar", "pedir-cambios"):
        if version is None:
            raise HTTPException(status_code=409, detail="No hay ninguna entrega esperando feedback: recargá")
        resultado, avisados = await _aplicar_decision(
            db, current_user, tarea, barra, entrega, version,
            "aprobada" if accion == "aprobar" else "cambios",
            comentario=payload.comentario, marcas=[], nota_interna=None,
        )
        # Arrastrar a Finalizado o devolverla es decidir: como en `decidir`.
        await reglas.dar_por_leidos(db, current_user.id, barra.id, tarea.id)
        al_drive = resultado in aprobados_drive.DECIDIDOS
    elif accion == "archivar":
        entrega.archivada_at = ahora
        entrega.archivada_por_id = current_user.id
        if entrega.momento != "aprobada":
            # Archivarla sin terminar es cancelarla (16/11/2026): la tarea se
            # cierra, como si quien lidera la tildara «hecha» en la ficha, y
            # deja de aparecer pendiente en Mis tareas.
            tarea.estado = "hecha"
    elif accion == "desarchivar":
        entrega.archivada_at = None
        entrega.archivada_por_id = None
        entrega.desarchivada_at = ahora
        if entrega.momento != "aprobada" and tarea.estado == "hecha":
            # Sacarla del archivo sin terminar es reabrirla: la tarea vuelve a
            # pendiente (o en proceso, si ya se entregó algo) y a su fecha
            # contada desde la acción, como al reabrirla desde la ficha.
            tarea.estado = reglas.estado_de_tarea(entrega.momento, hay_versiones, "pendiente")
            tarea.vence = vence_al_reabrir(tarea, barra.desde, barra.hasta)
    await db.flush()
    columna = reglas.columna_de_entrega(entrega)
    rev = await _nueva_revision(db, barra.mundo)
    await db.commit()
    if al_drive:
        background_tasks.add_task(aprobados_drive.archivar_en_segundo_plano, tarea_id)
    return {
        "id": tarea_id, "columna": columna, "resultado": resultado, "avisados": avisados,
        "rev": _rev_para(current_user, rev), "entrega": await _resumen(db, tarea_id),
        # Qué se hizo: "a-mano" es que el equipo la movió sin entregar ni decidir.
        "accion": accion,
    }


async def _mover_a_mano(
    db: AsyncSession, entrega: CalendarioEntrega, tarea: CalendarioTarea, actual: str, a: str,
    ahora: datetime, usuario: User,
) -> None:
    """Alguien del equipo lleva la tarjeta a una columna a la que las reglas
    no la llevan (18/11/2026, "libre, como Trello"). No se entrega ni se
    decide nada y no se avisa a nadie: solo cambia de columna.

    - Archivado: como archivar (sin terminar, cierra la tarea).
    - Finalizado: se da por aprobada (la tarea queda hecha y se archiva sola
      a los días, como cualquier finalizada).
    - Ingresado, En proceso o Esperando feedback: se guarda la columna
      (`columna_manual`) y la tarea queda pendiente o en proceso. Si estaba
      dada por aprobada, primero vuelve a lo que dicen sus entregas.
    Lo próximo que pase de verdad (una entrega, una decisión) vuelve a mandar.
    """
    if a == "archivado":
        entrega.archivada_at = ahora
        entrega.archivada_por_id = usuario.id
        if entrega.momento != "aprobada":
            tarea.estado = "hecha"
        return
    if actual == "archivado":
        entrega.archivada_at = None
        entrega.archivada_por_id = None
        entrega.desarchivada_at = ahora
    if a == "finalizado":
        entrega.columna_manual = None
        entrega.momento = "aprobada"
        entrega.aprobador_de_turno_id = None
        if entrega.finalizada_at is None or actual != "finalizado":
            entrega.finalizada_at = ahora
        tarea.estado = "hecha"
        return
    if entrega.momento == "aprobada":
        await reglas.recalcular(db, entrega, tarea)
    entrega.columna_manual = a
    tarea.estado = "pendiente" if a == "ingresado" else "en-proceso"


# Hasta el 19/11/2026 acá había PATCH /calendario/marcas/{id}, para tildar
# suelto un "ajuste" del aprobado con cambios. Se fue con él: las marcas que
# quedan ("cambio") se tildan al reentregar (ver `entregar`, `corregidas`).


# ---------------------------------------------------------------------------
# El tablero y "Mis tareas"
# ---------------------------------------------------------------------------
# Lo que más les molesta del Trello de hoy (16/11/2026) es que anda lentísimo
# porque carga miles de tarjetas viejas. Por eso el tablero lee solo lo que
# muestra:
#
# - las 4 columnas activas (Ingresado, En proceso, Esperando feedback,
#   Finalizado) enteras, y de Archivado solo las primeras POR_PAGINA (las más
#   recientes) con "Ver más" (GET /entregas/archivadas);
# - lo archivado hace OCULTAR_ARCHIVADAS_DIAS o más ni se lee: queda en la
#   base y lo encuentra el buscador (GET /entregas/buscar);
# - de cada tarjeta, lo justo: nada de historia ni marcas, y de la imagen solo
#   el id de la miniatura (la pantalla la pide cuando la tarjeta se ve);
# - todo en unas pocas consultas, sin una por tarjeta (ver _tarjetas).
#
# El análisis de entregas va aparte (GET /entregas/metricas): no cambia
# con cada movimiento y no tiene por qué viajar en cada pregunta.

POR_PAGINA = 20
_ACTIVOS = ("produccion", "revision", "cambios")


def _consulta_tarjetas():
    return (
        select(CalendarioEntrega, CalendarioTarea, CalendarioBarra)
        .join(CalendarioTarea, CalendarioTarea.id == CalendarioEntrega.tarea_id)
        .join(CalendarioBarra, CalendarioBarra.id == CalendarioTarea.barra_id)
    )


def _las_que_ve(usuario: User):
    """El WHERE de las tarjetas que una persona puede ver en un mundo: las de
    acciones dentro de su alcance del calendario y, siempre, las suyas (una
    cuenta externa, SOLO las suyas)."""
    propias = reglas.condicion_tarjeta_propia(usuario)
    if externos.es_externo(usuario):
        return propias
    v = alcance.ventana_de(usuario)
    if v is None:
        return true()
    return or_(alcance.condicion(CalendarioBarra, v), propias)


def _sin_ocultar():
    """El WHERE de lo que todavía se muestra: lo activo que no se archivó, y
    de lo archivado (aprobado, o cancelado sin terminar) lo que no lleva
    OCULTAR_ARCHIVADAS_DIAS en Archivado. Es un filtro grueso (con un día de
    margen, para no depender de la hora): el fino, en días de Uruguay, lo hace
    reglas.oculta al clasificar."""
    archivar = timedelta(days=max(0, settings.ARCHIVAR_TARJETAS_DIAS))
    margen = datetime.now(timezone.utc) - timedelta(days=max(0, settings.OCULTAR_ARCHIVADAS_DIAS) + 1)
    se_archiva = func.coalesce(
        CalendarioEntrega.archivada_at,
        func.greatest(CalendarioEntrega.finalizada_at, CalendarioEntrega.desarchivada_at) + archivar,
        func.coalesce(CalendarioEntrega.updated_at, CalendarioEntrega.created_at) + archivar,
    )
    return or_(
        and_(CalendarioEntrega.momento.in_(_ACTIVOS), CalendarioEntrega.archivada_at.is_(None)),
        # Una aprobada que alguien volvió a una columna a mano (0075) está activa.
        and_(CalendarioEntrega.columna_manual.isnot(None), CalendarioEntrega.archivada_at.is_(None)),
        # Lo archivado a mano, con cualquier momento (16/11/2026: también lo
        # cancelado), se archivó ese día: `se_archiva` es su archivada_at.
        and_(
            or_(CalendarioEntrega.momento == "aprobada", CalendarioEntrega.archivada_at.isnot(None)),
            se_archiva > margen,
        ),
    )


def _columna(e: CalendarioEntrega, hoy) -> str:
    return reglas.columna_de_entrega(e, hoy)


def _es_oculta(e: CalendarioEntrega, hoy) -> bool:
    """Si ya lleva OCULTAR_ARCHIVADAS_DIAS en Archivado: no se carga en el
    tablero (la encuentra el buscador). Lo aprobado, y también lo que se
    archivó sin terminar (cancelado)."""
    if e.archivada_at is None and e.columna_manual is not None:
        return False
    return (e.momento == "aprobada" or e.archivada_at is not None) and reglas.oculta(
        e.finalizada_at, e.archivada_at, e.desarchivada_at, hoy,
        settings.ARCHIVAR_TARJETAS_DIAS, settings.OCULTAR_ARCHIVADAS_DIAS,
    )


def _dia_de_archivo(e: CalendarioEntrega):
    return reglas.dia_de_archivo(e.finalizada_at, e.archivada_at, e.desarchivada_at, settings.ARCHIVAR_TARJETAS_DIAS)


async def _tarjetas(db: AsyncSession, filas, usuario: User, hoy=None) -> list[dict]:
    """Una tarjeta por tarea con entregas: lo que muestra el tablero (y "Mis
    tareas" y el buscador). Lo justo para pintarla: la miniatura va por id
    (se pide aparte), y nada de la historia. Todo en un puñado de consultas
    para todas juntas, nunca una por tarjeta.

    Para una cuenta externa, los nombres sin mail (los de afuera de su
    empresa, solo si aprueban)."""
    filas = list(filas)
    if not filas:
        return []
    hoy = hoy or alcance.hoy_en_uruguay()
    ids = [t.id for _, t, _ in filas]
    # Las entregas ya vinieron con las filas: no se vuelven a pedir.
    resumenes = await reglas.resumenes_de_entregas(db, ids, entregas=[e for e, _, _ in filas])
    # La última versión de cada tarjeta, con quién la subió y su miniatura,
    # en UNA consulta (con la base lejos, cada ida y vuelta pesa más que la
    # consulta misma).
    miniatura = (
        select(CalendarioVersionImagen.id)
        .where(CalendarioVersionImagen.version_id == CalendarioVersion.id, CalendarioVersionImagen.orden == 0,
               CalendarioVersionImagen.purgada_at.is_(None))
        .correlate(CalendarioVersion).limit(1).scalar_subquery()
    )
    ultimas: dict[str, tuple] = {
        tid: (vid, estado, subida, mini) for tid, vid, estado, subida, mini in (await db.execute(
            select(CalendarioVersion.tarea_id, CalendarioVersion.id, CalendarioVersion.estado,
                   CalendarioVersion.subida_por_id, miniatura)
            .where(CalendarioVersion.tarea_id.in_(ids))
            .distinct(CalendarioVersion.tarea_id)
            .order_by(CalendarioVersion.tarea_id, CalendarioVersion.created_at.desc())
        )).all()
    }
    miniaturas = {v[0]: v[3] for v in ultimas.values() if v[3]}
    subidas = {v[0]: v[2] for v in ultimas.values()}
    # Para saber quién puede aprobarlas arrastrando: las decisiones de las
    # versiones que esperan feedback, de una sola vez.
    en_revision = [v[0] for v in ultimas.values() if v[1] == "revision"]
    decisiones: dict[str, reglas.Decisiones] = {}
    if en_revision:
        for vid, a, d in (await db.execute(
            select(CalendarioDecision.version_id, CalendarioDecision.aprobador_id, CalendarioDecision.decision)
            .where(CalendarioDecision.version_id.in_(en_revision)).order_by(CalendarioDecision.id)
        )).all():
            decisiones.setdefault(vid, []).append((a, d))

    ids_personas = [t.asignado_a_id for _, t, _ in filas] + [e.aprobador_de_turno_id for e, _, _ in filas]
    if externos.es_externo(usuario):
        # Quiénes aprueban estas tarjetas (todas suyas): los ve con nombre.
        # Salen de las filas que ya están, sin ir otra vez a la base.
        aprobadores = {a for e, _, _ in filas for a in (e.aprobadores or []) if isinstance(a, int)}
        aprobadores |= {e.aprobador_de_turno_id for e, _, _ in filas if e.aprobador_de_turno_id is not None}
        nombres = await nombres_para_externo(db, usuario, ids_personas, aprobadores)
    else:
        nombres = await _nombres(db, ids_personas)
    gestor = _puede_gestionar_tareas(usuario)

    def tarjeta(e: CalendarioEntrega, t: CalendarioTarea, b: CalendarioBarra) -> dict:
        ultima = ultimas.get(t.id)
        decide = False
        # Archivada sin terminar (cancelada): ni se entrega ni se decide.
        cancelada = reglas.archivada_sin_terminar(e)
        if (ultima and ultima[1] == "revision" and e.momento == "revision" and not cancelada
                and not externos.es_externo(usuario)):
            try:
                reglas.lugar_para_decidir(
                    usuario.id, gestor, list(e.aprobadores or []), decisiones.get(ultima[0], []),
                    _autor(t, subidas.get(ultima[0])),
                )
                decide = True
            except NoPuedeDecidir:
                decide = False
        columna = _columna(e, hoy)
        quien = _quien_mueve(usuario, t, e, decide)
        archivo = _dia_de_archivo(e) if (e.momento == "aprobada" or e.archivada_at is not None) else None
        return {
            "tareaId": t.id, "titulo": t.titulo, "estado": t.estado,
            "columna": columna, "volvioConCambios": e.momento == "cambios" and not cancelada,
            # Archivada sin aprobarse: la pantalla la marca "Cancelada" para que
            # no se confunda con una pieza terminada.
            "cancelada": cancelada,
            "vence": t.vence.isoformat() if t.vence else None,
            "ancla": t.ancla, "anclaDias": t.ancla_dias,
            "tipo": t.tipo, "opciones": list(t.opciones or []),
            "asignadoA": t.asignado_a_id, "responsable": nombres.get(t.asignado_a_id),
            "turno": nombres.get(e.aprobador_de_turno_id),
            "hace": quien_la_hace(t, nombres),
            "accion": {
                "id": b.id, "mundo": b.mundo, "nombre": b.nombre, "color": b.color,
                "desde": b.desde.isoformat(), "hasta": b.hasta.isoformat(),
                # Una tarjeta sin acción (app/services/sin_accion.py): dice "Sin acción".
                **({"sinAccion": True} if sin_accion.es_sin_accion(b.id) else {}),
            },
            "entrega": resumenes.get(t.id),
            "miniatura": miniaturas.get(ultima[0]) if ultima else None,
            "puedo": {
                "entregar": quien.entrega and e.momento in ("produccion", "cambios", "revision") and not cancelada,
                "decidir": decide,
                "mover": reglas.destinos_posibles(
                    columna, quien, hay_versiones=ultima is not None, vuelve_a=reglas.columna_al_desarchivar(e),
                ),
            },
            "archivadaEl": archivo.isoformat() if archivo and columna == "archivado" else None,
            "actualizada": (e.updated_at or e.created_at).isoformat() if (e.updated_at or e.created_at) else None,
        }

    return [tarjeta(e, t, b) for e, t, b in filas]


def _del_mundo(mundo: str | None):
    """El WHERE del mundo del tablero. Sin mundo (`None`: una cuenta externa),
    todos: la agencia ve en un solo tablero lo que le piden de cualquier mundo
    (25/11/2026); lo que ve igual se recorta a lo suyo (`_las_que_ve`)."""
    return true() if mundo is None else CalendarioBarra.mundo == mundo


def _mundo_del_tablero(usuario: User, mundo: str | None) -> str | None:
    """El mundo que se mira: el pedido (alguien del equipo, que lo tiene que
    poder abrir), o ninguno (una cuenta externa: todos los suyos; si manda
    uno, igual tiene que existir)."""
    if externos.es_externo(usuario):
        if mundo is not None and mundo not in MUNDOS:
            raise HTTPException(status_code=422, detail="Ese mundo no existe")
        return None
    if mundo is None:
        raise HTTPException(status_code=422, detail="Falta el mundo")
    return exigir_mundo(usuario, mundo)


async def _filas_del_tablero(db: AsyncSession, usuario: User, mundo: str | None) -> list:
    """Las filas (entrega, tarea, acción) de lo que se muestra, ya sin lo
    oculto, en el orden del tablero (lo que vence antes, arriba). Sin mundo,
    las de todos (ver `_del_mundo`)."""
    hoy = alcance.hoy_en_uruguay()
    filas = (await db.execute(
        _consulta_tarjetas().where(_del_mundo(mundo), _las_que_ve(usuario), _sin_ocultar())
        .order_by(CalendarioTarea.vence.asc().nulls_last(), CalendarioBarra.desde, CalendarioTarea.id)
    )).all()
    return [f for f in filas if not _es_oculta(f[0], hoy)]


def _archivadas_primero_las_nuevas(filas, hoy) -> list:
    archivadas = [f for f in filas if _columna(f[0], hoy) == "archivado"]
    return sorted(archivadas, key=lambda f: (_dia_de_archivo(f[0]) or hoy, f[1].id), reverse=True)


async def _datos_del_tablero(db: AsyncSession, usuario: User, mundo: str | None) -> dict:
    hoy = alcance.hoy_en_uruguay()
    filas = await _filas_del_tablero(db, usuario, mundo)
    archivadas = _archivadas_primero_las_nuevas(filas, hoy)
    activas = [f for f in filas if _columna(f[0], hoy) != "archivado"]
    pagina = archivadas[:POR_PAGINA]
    return {
        "mundo": mundo,
        "hoy": hoy.isoformat(),
        "tarjetas": await _tarjetas(db, activas + pagina, usuario, hoy),
        "archivadas": {"total": len(archivadas), "mostradas": len(pagina)},
        "dias": {"archivar": settings.ARCHIVAR_TARJETAS_DIAS, "ocultar": settings.OCULTAR_ARCHIVADAS_DIAS},
    }


@router.get("/entregas")
async def tablero(
    mundo: str | None = None,
    rev: int | None = None,
    current_user: User = Depends(require_permission("tablero.view")),
    db: AsyncSession = Depends(get_db),
):
    """El tablero de un mundo: las tarjetas que la persona ve, con su columna
    (Ingresado, En proceso, Esperando feedback, Finalizado, Archivado). Lo ve
    aunque su alcance del calendario sea "No lo ve": es su trabajo.

    Como /datos, si nada de este mundo cambió desde `rev`, contesta "sin
    cambios" y no viaja nada más: el tablero pregunta cada 6 s (15 s hasta
    el 24/11/2026). Quien ve una
    parte (la agencia, un alcance limitado) recibe la huella de lo que ve,
    no el contador de todos. Que una tarjeta pase sola a Archivado no cambia
    la revisión hasta que el loop diario lo anota: por eso la respuesta dice
    `hoy`, y la pantalla trae todo de nuevo cuando cambia el día.

    Una cuenta externa no manda mundo (y si manda, no se usa): ve lo suyo de
    todos los mundos, cada tarjeta con el suyo (25/11/2026)."""
    mundo = _mundo_del_tablero(current_user, mundo)
    if _ve_una_parte(current_user):
        datos = await _datos_del_tablero(db, current_user, mundo)
        huella = externos.huella(datos)
        if rev is not None and rev == huella:
            return {"rev": huella, "sinCambios": True}
        return {"rev": huella, **datos}
    fila = (await db.execute(
        select(
            CalendarioRevision.rev,
            select(CalendarioRevisionMundo.rev).where(CalendarioRevisionMundo.mundo == mundo).scalar_subquery(),
        ).where(CalendarioRevision.id == 1)
    )).first()
    actual = fila[0] if fila else 0
    ultima_del_mundo = fila[1] if fila and fila[1] is not None else actual
    if rev is not None and ultima_del_mundo <= rev <= actual:
        return {"rev": actual, "sinCambios": True}
    return {"rev": actual, **await _datos_del_tablero(db, current_user, mundo)}


@router.get("/entregas/archivadas")
async def mas_archivadas(
    mundo: str | None = None,
    desde: int = 0,
    current_user: User = Depends(require_permission("tablero.view")),
    db: AsyncSession = Depends(get_db),
):
    """"Ver más" de Archivado: la página siguiente (las de los últimos
    OCULTAR_ARCHIVADAS_DIAS días; lo de antes, con el buscador)."""
    mundo = _mundo_del_tablero(current_user, mundo)
    if not (0 <= desde <= 100_000):
        raise HTTPException(status_code=422, detail="Esa página no existe")
    hoy = alcance.hoy_en_uruguay()
    archivadas = _archivadas_primero_las_nuevas(await _filas_del_tablero(db, current_user, mundo), hoy)
    pagina = archivadas[desde:desde + POR_PAGINA]
    return {
        "tarjetas": await _tarjetas(db, pagina, current_user, hoy),
        "total": len(archivadas), "hasta": desde + len(pagina),
    }


# También las mayúsculas acentuadas: que lower() de la base las baje depende
# de su configuración regional (con la "C", "DÍA" queda "dÍa" y no se
# encontraba buscando "dia"). Revisión del 16/11/2026.
_TILDES = (
    "áàâäãéèêëíìîïóòôöõúùûüñçÁÀÂÄÃÉÈÊËÍÌÎÏÓÒÔÖÕÚÙÛÜÑÇ",
    "aaaaaeeeeiiiiooooouuuuncaaaaaeeeeiiiiooooouuuunc",
)


def _normalizado(columna):
    """La columna en minúscula y sin tildes, para buscar como escribe la gente."""
    return func.translate(func.lower(columna), *_TILDES, type_=String)


@router.get("/entregas/buscar")
async def buscar(
    q: str,
    mundo: str | None = None,
    current_user: User = Depends(require_permission("tablero.view")),
    db: AsyncSession = Depends(get_db),
):
    """El buscador del tablero, por el nombre de la tarjeta y el de su acción:
    "ciberlunes banners" encuentra "Ciberlunes - Banners" (sin mirar
    mayúsculas, tildes ni el guión). Busca también en lo archivado de verdad
    (lo que ya no se carga en el tablero) y lo devuelve aparte, para abrirlo
    y ver sus materiales. Respeta lo mismo que el tablero: la agencia solo
    encuentra lo suyo (de cualquier mundo)."""
    mundo = _mundo_del_tablero(current_user, mundo)
    palabras = tipos_de_tarea.palabras_de_busqueda(q)
    if not palabras or sum(len(p) for p in palabras) < 2:
        return {"enTablero": [], "archivadas": [], "palabras": palabras}
    texto = _normalizado(func.concat(CalendarioTarea.titulo, " ", CalendarioBarra.nombre))
    condiciones = [texto.contains(p, autoescape=True) for p in palabras]
    filas = (await db.execute(
        _consulta_tarjetas().where(_del_mundo(mundo), _las_que_ve(current_user), *condiciones)
        .order_by(CalendarioBarra.desde.desc(), CalendarioTarea.id)
        .limit(200)
    )).all()
    hoy = alcance.hoy_en_uruguay()
    visibles = [f for f in filas if not _es_oculta(f[0], hoy)][:30]
    ocultas = [f for f in filas if _es_oculta(f[0], hoy)][:30]
    # Las dos listas en una sola tanda de consultas (y después se separan).
    tarjetas = {t["tareaId"]: t for t in await _tarjetas(db, visibles + ocultas, current_user, hoy)}
    return {
        "enTablero": [tarjetas[f[1].id] for f in visibles],
        "archivadas": [tarjetas[f[1].id] for f in ocultas],
        "palabras": palabras,
    }


async def _metricas(db: AsyncSession, usuario: User, mundo: str, dias: int) -> dict:
    """El análisis de entregas de los últimos `dias` días (ex «Retrabajo»,
    Ivan 20/11/2026):

    - las rondas de las fases aprobadas: del mundo que se mira (total, por
      tipo de pieza y por responsable) y la comparación entre los mundos que
      la persona puede abrir;
    - cuánto tarda cada agencia y cuántas piezas se pasan de fecha, en el
      mundo que se mira (ver `_tiempos` y reglas.analisis_por_agencia)."""
    mundos = mundos_de(usuario)
    desde = datetime.now(timezone.utc) - timedelta(days=dias)
    # Las rondas con el OK para avanzar (25/11/2026) y las que la agencia
    # reemplazó antes de que las revisaran (ir y venir, el mismo día) no son
    # retrabajo: la
    # agencia entregó por partes (primero el KV, después el resto), nadie le
    # pidió que corrija nada. Se descuentan de la ronda en que se aprobó: un
    # KV con OK y el resto aprobado a la primera es «a la primera».
    otra = aliased(CalendarioVersion)
    con_ok = (
        select(func.count()).select_from(otra)
        .where(otra.fase_id == CalendarioVersion.fase_id,
               otra.estado.in_((reglas.AVANZAR, reglas.REEMPLAZADA)),
               otra.ronda < CalendarioVersion.ronda)
        .correlate(CalendarioVersion).scalar_subquery()
    )
    consulta = (
        select(CalendarioEntrega.tipo_pieza, CalendarioVersion.subida_por_id, CalendarioBarra.mundo,
               CalendarioVersion.ronda - con_ok, CalendarioTarea.para, CalendarioTarea.agencia)
        .select_from(CalendarioVersion)
        .join(CalendarioTarea, CalendarioTarea.id == CalendarioVersion.tarea_id)
        .join(CalendarioEntrega, CalendarioEntrega.tarea_id == CalendarioTarea.id)
        .join(CalendarioBarra, CalendarioBarra.id == CalendarioTarea.barra_id)
        .where(
            CalendarioVersion.estado == "aprobada",
            CalendarioBarra.mundo.in_(mundos),
            CalendarioVersion.decidida_at >= desde,
        )
    )
    externo = externos.es_externo(usuario)
    if externo:
        # Una cuenta externa ve SU retrabajo (lo que entregó ella), no el de
        # los demás: ni de otras agencias ni del equipo. Son números, sin
        # nombres de acciones: por eso no se recorta al alcance.
        consulta = consulta.where(CalendarioVersion.subida_por_id == usuario.id)
    # De quién es el retrabajo: de quien subió la versión... salvo en una pieza
    # de una agencia de AFUERA, donde quien la sube es alguien del equipo que
    # carga lo que le mandaron: las rondas son de esa agencia, no de esa
    # persona (revisión del 16/11/2026). Ahí se agrupa por el nombre de la
    # agencia (sin mirar tildes, mayúsculas ni espacios: externos.clave_de_empresa).
    agencias: dict[str, str] = {}
    filas = []
    for tipo, subida, mundo_fila, ronda, para, agencia in (await db.execute(consulta)).all():
        limpia = externos.limpiar_empresa(agencia) if para == "fuera" else None
        if limpia:
            clave = f"fuera:{externos.clave_de_empresa(limpia)}"
            agencias.setdefault(clave, limpia)
            filas.append((tipo, clave, mundo_fila, ronda))
        else:
            filas.append((tipo, subida, mundo_fila, ronda))
    del_mundo = reglas.metricas_de_retrabajo([f for f in filas if f[2] == mundo])
    todos = reglas.metricas_de_retrabajo(filas)
    if externo:
        nombres = {usuario.id: nombre_sin_mail(usuario)}
    else:
        nombres = await _nombres(db, [g["clave"] for g in del_mundo["porResponsable"] if isinstance(g["clave"], int)])
    for g in del_mundo["porResponsable"]:
        if g["clave"] in agencias:
            g["nombre"] = f"{agencias[g['clave']]} (agencia de afuera)"
        else:
            g["nombre"] = nombres.get(g["clave"], "Alguien que ya no está")
    for g in del_mundo["porTipo"]:
        g["nombre"] = reglas.TIPOS_DE_PIEZA.get(g["clave"], g["clave"])
    por_mundo = [{**g, "nombre": MUNDOS.get(g["clave"], g["clave"])} for g in todos["porMundo"]]
    tiempos = await _tiempos(db, usuario, mundo, desde)
    return {
        **del_mundo, "porMundo": por_mundo, "dias": dias,
        "tiempos": tiempos["total"], "porAgencia": tiempos["porAgencia"],
    }


async def _tiempos(db: AsyncSession, usuario: User, mundo: str, desde: datetime) -> dict:
    """Las piezas del mundo que entran en el análisis por agencia: las que
    se entregaron por primera vez o se aprobaron desde `desde`, y las que hoy
    están vencidas esperando a quien las hace. Una cuenta externa (la
    agencia) solo las suyas, como en su tablero. Son números, sin nombres de
    acciones: no se recorta al alcance del calendario (igual que las rondas)."""
    hoy = alcance.hoy_en_uruguay()
    primera = (
        select(CalendarioVersion.tarea_id.label("tarea_id"), func.min(CalendarioVersion.created_at).label("at"))
        .group_by(CalendarioVersion.tarea_id)
        .subquery()
    )
    le_toca = and_(
        CalendarioEntrega.momento.in_(("produccion", "cambios")),
        CalendarioEntrega.archivada_at.is_(None),
        CalendarioTarea.estado != "hecha",
    )
    consulta = (
        select(
            CalendarioEntrega.tarea_id, CalendarioTarea.para, CalendarioTarea.agencia, CalendarioEntrega.created_at,
            primera.c.at, CalendarioEntrega.finalizada_at, CalendarioTarea.vence,
            CalendarioEntrega.momento, CalendarioEntrega.archivada_at, CalendarioTarea.estado,
        )
        .select_from(CalendarioEntrega)
        .join(CalendarioTarea, CalendarioTarea.id == CalendarioEntrega.tarea_id)
        .join(CalendarioBarra, CalendarioBarra.id == CalendarioTarea.barra_id)
        .outerjoin(primera, primera.c.tarea_id == CalendarioEntrega.tarea_id)
        .where(
            CalendarioBarra.mundo == mundo,
            or_(
                primera.c.at >= desde,
                CalendarioEntrega.finalizada_at >= desde,
                and_(le_toca, CalendarioTarea.vence < hoy),
            ),
        )
    )
    if externos.es_externo(usuario):
        consulta = consulta.where(externos.condicion_tarea_propia(CalendarioTarea, usuario))
    piezas = [
        reglas.PiezaDelAnalisis(
            tarea_id=tarea_id, para=para, agencia=agencia, pedida_at=pedida, primera_entrega_at=primera_at,
            aprobada_at=finalizada, vence=vence,
            le_toca_a_quien_la_hace=momento in ("produccion", "cambios") and archivada is None and estado != "hecha",
        )
        for tarea_id, para, agencia, pedida, primera_at, finalizada, vence, momento, archivada, estado
        in (await db.execute(consulta)).all()
    ]
    return reglas.analisis_por_agencia(piezas, desde, hoy)


@router.get("/entregas/metricas")
async def metricas(
    mundo: str,
    dias: int = 90,
    current_user: User = Depends(require_permission("tablero.view")),
    db: AsyncSession = Depends(get_db),
):
    """El análisis de entregas (ex «Retrabajo»): cuántas rondas llevó aprobar
    cada fase, cuánto tarda cada agencia y cuántas piezas se pasan de fecha.
    Aparte del tablero: se pide al abrirlo y al cambiar el período, no en
    cada pregunta. Se sigue llamando /metricas para no romper una pantalla
    que todavía no se actualizó (Vercel y Render despliegan por separado)."""
    exigir_mundo(current_user, mundo)
    # Solo en el mundo Tienda Inglesa. No alcanza con que no sea una agencia:
    # una persona interna de Redexpres tampoco debe recibir el análisis.
    if (
        externos.es_externo(current_user)
        or mundo != "tienda_inglesa"
        or "tienda_inglesa" not in mundos_de(current_user)
    ):
        raise HTTPException(status_code=403, detail="El análisis de entregas solo está disponible en Tienda Inglesa.")
    if not (7 <= dias <= 730):
        raise HTTPException(status_code=422, detail="El período va de 7 a 730 días")
    return await _metricas(db, current_user, mundo, dias)


@router.get("/mis-entregas")
async def mis_entregas(
    current_user: User = Depends(require_permission("tareas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Para "Mis tareas", en todos los mundos de la persona: lo que espera MI
    decisión (soy el aprobador de turno) y lo que me devolvieron con cambios
    (la hago yo, o mi agencia). Son tarjetas propias: se ven aunque la
    campaña quede fuera de su alcance del calendario (0070). Una cuenta
    externa, de todos los mundos: son tarjetas de su agencia (25/11/2026)."""
    externo = externos.es_externo(current_user)
    mundos = list(MUNDOS) if externo else mundos_de(current_user)
    # Ni lo que se canceló (archivada sin terminar) ni lo que quien lidera
    # cerró a mano («hecha»): no espera a nadie (revisión del 16/11/2026).
    vigentes = (CalendarioEntrega.archivada_at.is_(None), CalendarioTarea.estado != "hecha")
    para_revisar = [] if externo else (await db.execute(
        _consulta_tarjetas().where(
            CalendarioBarra.mundo.in_(mundos),
            CalendarioEntrega.momento == "revision",
            CalendarioEntrega.aprobador_de_turno_id == current_user.id,
            *vigentes,
        ).order_by(CalendarioTarea.vence.asc().nulls_last(), CalendarioTarea.id)
    )).all()
    mias = externos.condicion_tarea_propia(CalendarioTarea, current_user) if externo \
        else CalendarioTarea.asignado_a_id == current_user.id
    con_cambios = (await db.execute(
        _consulta_tarjetas().where(
            CalendarioBarra.mundo.in_(mundos),
            CalendarioEntrega.momento == "cambios",
            mias,
            *vigentes,
        ).order_by(CalendarioTarea.vence.asc().nulls_last(), CalendarioTarea.id)
    )).all()
    return {
        "paraRevisar": await _tarjetas(db, para_revisar, current_user),
        "conCambios": await _tarjetas(db, con_cambios, current_user),
    }
