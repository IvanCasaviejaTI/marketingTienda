"""adjuntos.py — los archivos del pedido de una tarea (0089).

  GET    /calendario/tareas/{id}/adjuntos  — los de la tarea
  POST   /calendario/tareas/{id}/adjuntos  — adjuntar (multipart: `archivos`, uno o varios)
  GET    /calendario/adjuntos/{id}         — bajarlo con su nombre
  DELETE /calendario/adjuntos/{id}         — sacarlo

Pedido de Ivan (24/11/2026): "en el brief de las tareas deberíamos poder
adjuntar archivos, como el Excel por ejemplo". Qué se acepta y cuánto está en
app/services/adjuntos.py; la tabla, en app/models/adjuntos.py. Permisos, del
lado del servidor:

- Ve y baja quien ve la tarea (las mismas reglas que la tarjeta:
  `_tarea_y_barra` y `_puede_ver`), la agencia de esa pieza incluida. Otra
  agencia: el 404 de siempre. Desde la 0090 cada tarea tiene los suyos: ya no
  hay tarea de afuera de la que heredarlos.
- Adjunta y saca quien gestiona las tareas, y quien creó la tarea si pide
  piezas (ver adjuntos.puede_adjuntar). La agencia no adjunta al pedido.

Desde el 01/12/2026 (0095) en la misma tabla van los archivos de los
comentarios de la tarjeta (`comentario_id`). Se suben con el comentario
(app/api/routes/entregas.py, `comentar_con_archivos`) y se bajan por acá, con
las mismas reglas: quien ve la tarjeta. No son del pedido: no cuentan entre
sus 5 y no se sacan desde acá (se van con el comentario).
"""
import logging

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.calendario import _puede_gestionar_tareas, puede_pedir_piezas
from app.api.routes.entregas import _adjunto, _puede_ver, _tarea_y_barra
from app.core.database import get_db
from app.core.deps import require_nucleo
from app.core.rate_limit import limiter
from app.models.adjuntos import CalendarioAdjunto
from app.models.calendario import CalendarioTarea
from app.models.user import User
from app.services import adjuntos as reglas
from app.services import almacen

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/calendario", tags=["calendario-adjuntos"])

_YA_NO_ESTA = "Ese archivo ya no está: lo sacaron del pedido."
_QUIEN_ADJUNTA = "Los archivos del pedido los suben y los sacan quien pidió la tarea y quien gestiona las tareas"
_DEL_COMENTARIO = "Ese archivo es de un comentario: queda con el comentario."


def _puede_adjuntar(usuario: User, tarea: CalendarioTarea) -> bool:
    return reglas.puede_adjuntar(
        usuario.id, tarea.creado_por_id,
        gestiona=_puede_gestionar_tareas(usuario), pide=puede_pedir_piezas(usuario),
    )


async def lista_para(db: AsyncSession, tarea: CalendarioTarea, usuario: User) -> list[dict]:
    """Los adjuntos que ve `usuario` en `tarea` (también los usa la ficha de
    entregas)."""
    return await reglas.lista(
        db, tarea, usuario.id, gestiona=_puede_gestionar_tareas(usuario), pide=puede_pedir_piezas(usuario),
    )


async def _tarea_visible(db: AsyncSession, tarea_id: str, usuario: User, *, bloquear: bool = False) -> CalendarioTarea:
    tarea, barra = await _tarea_y_barra(db, tarea_id, usuario, bloquear=bloquear)
    if not _puede_ver(usuario, barra.mundo, tarea):
        raise HTTPException(status_code=403, detail="No podés ver esta tarea")
    return tarea


@router.get("/tareas/{tarea_id}/adjuntos")
async def ver_adjuntos(
    tarea_id: str,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    tarea = await _tarea_visible(db, tarea_id, current_user)
    return {
        "adjuntos": await lista_para(db, tarea, current_user),
        "puedoAdjuntar": _puede_adjuntar(current_user, tarea),
    }


@router.post("/tareas/{tarea_id}/adjuntos", status_code=201)
@limiter.limit("20/minute")
async def adjuntar(
    request: Request,
    tarea_id: str,
    archivos: list[UploadFile] = File(...),
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """Adjuntar uno o varios archivos al pedido. Se guardan todos o ninguno:
    si uno no se puede (tipo, peso, cuántos), se dice cuál y por qué."""
    # La tarea queda bloqueada hasta el final: dos subidas a la vez no pasan
    # juntas el tope de archivos por tarea.
    tarea = await _tarea_visible(db, tarea_id, current_user, bloquear=True)
    if not _puede_adjuntar(current_user, tarea):
        raise HTTPException(status_code=403, detail=_QUIEN_ADJUNTA)
    # Los del pedido: los de los comentarios (0095) no cuentan.
    ya = (await db.execute(
        select(func.count()).select_from(CalendarioAdjunto)
        .where(CalendarioAdjunto.tarea_id == tarea.id, CalendarioAdjunto.comentario_id.is_(None))
    )).scalar_one()
    if ya + len(archivos) > reglas.MAX_ADJUNTOS:
        quedan = max(0, reglas.MAX_ADJUNTOS - ya)
        raise HTTPException(
            status_code=422,
            detail=f"Hasta {reglas.MAX_ADJUNTOS} archivos por tarea, y ya tiene {ya}: "
                   + (f"podés sumar {quedan} más." if quedan else "sacá alguno para sumar otro."),
        )
    leidos: list[tuple[str, str, bytes]] = []
    for archivo in archivos:
        # Uno más que el máximo: alcanza para saber que se pasó sin leer un
        # archivo gigante entero.
        datos = await archivo.read(reglas.MAX_BYTES_ADJUNTO + 1)
        try:
            nombre, tipo = reglas.validar(archivo.filename, datos, reglas.MAX_BYTES_ADJUNTO)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        leidos.append((nombre, tipo, datos))

    # El tope de todos los adjuntos (los del pedido y los de los comentarios)
    # y el de la base: ver reglas.exigir_lugar.
    await reglas.exigir_lugar(db, sum(len(d) for _, _, d in leidos))

    # Los archivos van al Drive y `datos` guarda dónde están (o los bytes, si el Drive no anda): almacen.
    en_la_columna = await reglas.para_la_columna(leidos)
    for (nombre, tipo, datos), guardado in zip(leidos, en_la_columna):
        db.add(CalendarioAdjunto(
            id=reglas.nuevo_id(), tarea_id=tarea.id, nombre=nombre, tipo_mime=tipo, tamano=len(datos),
            datos=guardado, subido_por_id=current_user.id,
        ))
    await db.flush()
    adjuntos = await lista_para(db, tarea, current_user)
    await db.commit()
    return {"adjuntos": adjuntos, "puedoAdjuntar": True}


@router.get("/adjuntos/{adjunto_id}")
@limiter.limit("30/minute")
async def bajar_adjunto(
    request: Request,
    adjunto_id: str,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    """El archivo, con su nombre. Viaja con la sesión (la pantalla lo pide y
    arma la descarga), no con un link público."""
    fila = (await db.execute(
        select(CalendarioAdjunto.tarea_id, CalendarioAdjunto.nombre, CalendarioAdjunto.tipo_mime)
        .where(CalendarioAdjunto.id == adjunto_id)
    )).first()
    if fila is None:
        raise HTTPException(status_code=404, detail=_YA_NO_ESTA)
    de_la_tarea, nombre, tipo = fila
    await _tarea_visible(db, de_la_tarea, current_user)
    datos = (await db.execute(
        select(CalendarioAdjunto.datos).where(CalendarioAdjunto.id == adjunto_id)
    )).scalar_one_or_none()
    if datos is None:
        raise HTTPException(status_code=404, detail=_YA_NO_ESTA)
    # Del Drive (la columna guarda la referencia) o de la base, si es de antes: almacen.
    datos = await almacen.leer_para_servir(datos)
    encabezados = {
        "Content-Disposition": _adjunto(nombre),
        # Se baja, no se abre en el navegador: que no adivine otro tipo.
        "X-Content-Type-Options": "nosniff",
        # Sin guardarlo en el navegador: uno que se sacó del pedido ya no se
        # baja, ni de lo que quedó guardado de antes.
        "Cache-Control": "private, no-store",
    }
    if tipo != "text/csv":
        # Ya viene comprimido (Excel, Word, PDF, imágenes, ZIP): que el GZip
        # de la app no lo vuelva a comprimir.
        encabezados["Content-Encoding"] = "identity"
    return Response(content=datos, media_type=tipo, headers=encabezados)


@router.delete("/adjuntos/{adjunto_id}")
async def sacar_adjunto(
    adjunto_id: str,
    current_user: User = Depends(require_nucleo()),
    db: AsyncSession = Depends(get_db),
):
    fila = (await db.execute(
        select(CalendarioAdjunto.tarea_id, CalendarioAdjunto.comentario_id).where(CalendarioAdjunto.id == adjunto_id)
    )).first()
    if fila is None:
        raise HTTPException(status_code=404, detail=_YA_NO_ESTA)
    de_la_tarea, de_un_comentario = fila
    tarea = await _tarea_visible(db, de_la_tarea, current_user, bloquear=True)
    # Lo de un comentario (0095) no es del pedido: queda con su comentario,
    # como el texto, que tampoco se borra.
    if de_un_comentario is not None:
        raise HTTPException(status_code=409, detail=_DEL_COMENTARIO)
    if not _puede_adjuntar(current_user, tarea):
        raise HTTPException(status_code=403, detail=_QUIEN_ADJUNTA)
    # Si está en el Drive, se saca de ahí después de borrarlo de la base (solo la referencia: sin leer el archivo).
    en_el_drive = (await db.execute(
        select(CalendarioAdjunto.datos)
        .where(CalendarioAdjunto.id == adjunto_id, almacen.solo_referencias(CalendarioAdjunto.datos))
    )).scalar_one_or_none()
    await db.execute(delete(CalendarioAdjunto).where(CalendarioAdjunto.id == adjunto_id))
    await db.commit()
    await almacen.borrar(en_el_drive)
    return {"id": adjunto_id, "sacado": True}
