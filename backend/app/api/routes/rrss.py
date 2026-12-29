"""Rutas /rrss — Validación de redes sociales: la hace Ramiro, del Escuadrón Lechuza.

El flujo es de a pasos, no una sola request: se sube el mailing (se lee una
vez), después las placas de a una y al final se cierra el lote. Una sola
request con 30 placas de 2250 px pesaría decenas de MB y tardaría minutos;
de a una el usuario ve avanzar cada placa a medida que se valida, y un
archivo roto no tira abajo al resto. Ver app/services/rrss/.
"""
import io
import json
import logging
import re
import time
from typing import Annotated

import anthropic
from PIL import Image
from fastapi import APIRouter, Depends, File, Form, HTTPException, Path, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import require_permission
from app.core.externos import puede_tener
from app.core.rate_limit import limiter
from app.core.uploads import read_limited
from app.models.audit_log import AuditLog
from app.models.rrss_validacion import RrssValidacion, RrssValidacionImagen, RrssValidacionPagina
from app.models.user import User
from app.services import agentes
from app.services.ai_usage_service import log_ai_usage
from app.services.rrss import (archivos, comparador, correccion, excel, imagenes, lectura_ia, marcas, planilla,
                               validador)
from app.services.rrss.hilos import en_hilo

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rrss", tags=["rrss"])

_MAX_IMAGENES_POR_VALIDACION = 150
# Ni los tipos de archivo ni los tamaños máximos se escriben acá: viven en
# app/data/rrss_archivos.json y los lee tanto este módulo como la pantalla
# (GET /rrss/config). Ver archivos.py.

# Los ids de la URL entran en la columna (INTEGER de Postgres): uno más largo
# reventaba la consulta con un 500 en vez de decir que no existe. Así es un 422.
IdDeLaBase = Annotated[int, Path(ge=1, le=2**31 - 1)]


def _ya_no_esta() -> str:
    """Lo que se dice cuando se pide una validación que no existe. Casi
    siempre es una que se borró sola (duran RRSS_RETENCION_HORAS horas, ver
    services/rrss/retencion.py): un «no se encontró» pelado parece una falla."""
    horas = settings.RRSS_RETENCION_HORAS
    if horas <= 0:
        return "No se encontró esa validación"
    return f"Esa validación ya no está: las validaciones se borran solas a las {horas} horas."


async def _get_validacion_or_404(db: AsyncSession, validacion_id: int) -> RrssValidacion:
    v = await db.get(RrssValidacion, validacion_id)
    if v is None:
        raise HTTPException(status_code=404, detail=_ya_no_esta())
    return v


def _es_suya(creado_por_id: int | None, user: User) -> bool:
    """Cualquiera con rrss.view puede MIRAR una validación (las de hoy son
    del equipo), pero solo quien la creó -o un superusuario- puede
    modificarla o borrarla. La misma regla la usa la lista para decir en qué
    filas va el tacho (puede_borrar)."""
    return user.is_superuser or creado_por_id == user.id


def _exigir_dueno(v: RrssValidacion, user: User) -> None:
    if not _es_suya(v.creado_por_id, user):
        raise HTTPException(status_code=403, detail="Solo quien creó la validación puede modificarla")


def _imagen_a_dict(i: RrssValidacionImagen) -> dict:
    return {
        "id": i.id, "orden": i.orden, "nombre_archivo": i.nombre_archivo,
        "ancho": i.ancho, "alto": i.alto, "formato": i.formato, "estado": i.estado,
        **i.resultado,
        # La marca de la persona, sin quién la marcó ni su señal (ver marcas.py).
        "marca": marcas.publica(i.resultado.get("marca")),
        "vista": imagenes.data_uri(i.vista) if i.vista else None,
    }


async def _paginas(db: AsyncSession, validacion_id: int) -> list[RrssValidacionPagina]:
    res = await db.execute(
        select(RrssValidacionPagina).where(RrssValidacionPagina.validacion_id == validacion_id)
        .order_by(RrssValidacionPagina.numero)
    )
    return list(res.scalars())


def _puede_marcar(v: RrssValidacion, usuario: User | None) -> bool:
    """Quién marca las placas «Está bien» o «Está mal»: quien puede modificar la validación (la misma
    regla que reintentar o borrar). Los demás la miran. Cuándo: con el lote terminado (`estado`
    «completada»); eso lo mira aparte la pantalla, porque este dato viaja al crear la validación."""
    return usuario is not None and puede_tener(usuario, "rrss.validate") and _es_suya(v.creado_por_id, usuario)


async def _detalle(db: AsyncSession, v: RrssValidacion, usuario: User | None = None) -> dict:
    res = await db.execute(
        select(RrssValidacionImagen).where(RrssValidacionImagen.validacion_id == v.id)
        .order_by(RrssValidacionImagen.orden, RrssValidacionImagen.id)
    )
    autor = await db.get(User, v.creado_por_id) if v.creado_por_id else None
    return {
        "id": v.id, "nombre_mailing": v.nombre_mailing, "estado": v.estado,
        "config": v.config, "mailing": v.mailing, "resumen": v.resumen,
        "created_at": v.created_at.isoformat() if v.created_at else None,
        "usuario": autor.full_name if autor else None,
        "puede_marcar": _puede_marcar(v, usuario),
        "paginas": [
            {"numero": p.numero, "ancho": p.ancho, "alto": p.alto, "imagen": imagenes.data_uri(p.imagen)}
            for p in await _paginas(db, v.id)
        ],
        "imagenes": [_imagen_a_dict(i) for i in res.scalars()],
    }


@router.get("/config")
async def get_config(_: User = Depends(require_permission("rrss.view"))):
    """Lo que se exige por defecto en cada placa, y qué archivos se aceptan.

    Los tipos van en la misma respuesta que ya se pedía al abrir la pantalla:
    así el `accept` de los inputs y los textos de ayuda salen del MISMO archivo
    que usa el backend para aceptar o rechazar, y no de una lista escrita a mano
    en el navegador (ver app/data/rrss_archivos.json)."""
    tipos = json.loads(json.dumps(archivos.TIPOS))  # copia: no se toca el dict compartido
    # Qué datos busca Ramiro en la planilla. Ya no son nombres de columna que
    # haya que respetar: desde el 22/09/2026 la planilla puede venir de
    # cualquier forma y qué columna es cada dato lo decide Ramiro (ver
    # planilla.CAMPOS_DE_LA_PLANILLA). La pantalla dice QUÉ busca, no cómo
    # tiene que llamarse.
    tipos["fuentes"]["planilla"]["columnas"] = planilla.DATOS_QUE_BUSCA
    return {**validador.CONFIG_DEFECTO, "tipos": tipos}


@router.post("/validaciones")
@limiter.limit("10/minute")
async def crear_validacion(
    request: Request,
    mailing: UploadFile = File(...),
    legal_bases: str | None = Form(None),
    legal_alcohol: str = Form(""),
    fecha: str = Form(""),
    current_user: User = Depends(require_permission("rrss.validate")),
    db: AsyncSession = Depends(get_db),
):
    """Sube la fuente contra la que se validan las placas y abre la validación.

    Son dos caminos, y el archivo decide cuál (ver services/rrss/archivos.py):
    - un MAILING (PDF o imagen): se renderiza, Ramiro lo lee y ubica cada
      producto. Tarda medio minuto y gasta tokens.
    - una PLANILLA (.xlsx/.csv): Ramiro mira la planilla UNA vez para decidir
      qué es cada columna (puede venir de cualquier forma), y los valores se
      leen de las celdas tal cual. Unos segundos y unos pocos miles de tokens.
      Es lo que pidió Ivan para las campañas que no tienen mailing físico.
    Los dos dejan el MISMO dict en `mailing`, que es contra lo que se comparan
    las placas después."""
    nombre_archivo = mailing.filename or ""
    origen = archivos.origen_de(nombre_archivo, mailing.content_type or "")
    # El tope global de subida (50 MB) se nombra como lo que se subió: "El
    # mailing supera el límite" para alguien que subió una planilla lo manda a
    # buscar un archivo que no existe. El nombre sale del mismo lugar que usan
    # la pantalla y el Excel para nombrar la fuente (correccion), y no de un
    # texto escrito acá.
    datos = await read_limited(mailing, correccion.nombre_de_la_fuente(origen).capitalize())
    # Lo que no es ni mailing ni planilla se rechaza NOMBRANDO los dos, en vez
    # de mandarlo al camino del mailing para que reviente con "No pude abrir el
    # archivo como imagen" -- un mensaje sobre imágenes, para un Word. El
    # `%PDF-` es el olfateo por bytes que ya estaba: un PDF con un content_type
    # raro y sin extensión sigue entrando, como entraba antes.
    if not archivos.acepta_fuente(nombre_archivo, mailing.content_type or "") \
            and not datos.startswith(b"%PDF"):
        raise HTTPException(
            status_code=400,
            detail=(
                f"'{nombre_archivo}' no se puede usar como fuente: tiene que ser el mailing "
                f"({archivos.etiqueta_fuente('mailing')}) o la planilla de la campaña "
                f"({archivos.etiqueta_fuente('planilla')})"
            ),
        )
    # El tope es distinto según el camino, y el de la planilla es chico a
    # propósito: un catálogo de 17 MB congelaba el único hilo de CPU del
    # servicio dos minutos y medio antes de rechazarlo. Acá se rechaza sin
    # abrir el archivo. Ver app/data/rrss_archivos.json.
    if len(datos) > archivos.max_bytes(origen):
        raise HTTPException(
            status_code=400,
            detail=(
                f"El archivo pesa {len(datos) // (1024 * 1024)} MB y el máximo para una "
                f"{'planilla' if origen == 'planilla' else 'fuente de este tipo'} es "
                f"{archivos.max_mb(origen)} MB."
                + (" Subí el listado de esta campaña, no el catálogo entero." if origen == "planilla" else "")
            ),
        )
    config = {
        "legal_bases": (validador.CONFIG_DEFECTO["legal_bases"] if legal_bases is None else legal_bases).strip()[:300],
        "legal_alcohol": legal_alcohol.strip()[:300],
        "fecha": fecha.strip()[:300],
    }

    try:
        if origen == "planilla":
            # Sin elegir hoja: la primera, que es lo que hace el Convertidor
            # desde siempre. Cuál se leyó queda guardado y se muestra en
            # pantalla, así que si fuera la equivocada se ve, no se descubre
            # después. Elegirla hace falta el día que una planilla de RRSS venga
            # con varias hojas de verdad; hoy no pasó.
            preparado = await validador.preparar_planilla(datos, mailing.filename or "")
        else:
            preparado = await validador.preparar_mailing(datos, mailing.content_type or "", mailing.filename or "")
    except planilla.PlanillaInvalida as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except imagenes.ArchivoInvalido as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except lectura_ia.LecturaFallida as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except anthropic.APIError as exc:
        logger.error("rrss: error de la API leyendo el mailing — %s", exc, exc_info=True)
        raise HTTPException(status_code=502, detail="No pude leer el mailing en este momento")
    except Exception as exc:
        # Cualquier otra cosa que salga de leer el archivo es un bug nuestro, no
        # una culpa de quien subió: un ValueError pelado de PIL por un salto de
        # línea adentro de una celda salía como un HTTP 500 sin ninguna pista
        # (ver planilla.py). Queda el stack en el log y la persona ve un motivo.
        logger.error("rrss: error leyendo la fuente %s — %s", nombre_archivo, exc, exc_info=True)
        raise HTTPException(
            status_code=400,
            detail=(
                "No pude leer este archivo. Si es una planilla, fijate que tenga una fila "
                "de encabezados con una columna DESCRIPCION y una de precio."
            ),
        )

    v = RrssValidacion(
        nombre_mailing=(mailing.filename or "mailing")[:255], estado="en_proceso",
        config=config, mailing=preparado.mailing, creado_por_id=current_user.id,
    )
    db.add(v)
    await db.flush()
    # Queda quién abrió la validación, para el uso por área (escuadron_uso
    # cuenta «rrss»). Solo de qué fuente: ni el nombre del archivo, ni lo legal,
    # ni la fecha, que el registro no se purga y la base tiene 500 MB.
    db.add(AuditLog(
        user_id=current_user.id, action="rrss.crear", resource="rrss_validacion", resource_id=str(v.id),
        details={"fuente": origen},
    ))
    # Las carillas ya viven en JPEG (imagenes.Carillas): se guardan tal cual, sin
    # abrirlas de nuevo ni volver a comprimirlas.
    for numero, (jpg, (ancho, alto)) in enumerate(
            zip(preparado.paginas.jpegs, preparado.paginas.tamanos)):
        db.add(RrssValidacionPagina(
            validacion_id=v.id, numero=numero, ancho=ancho, alto=alto, imagen=jpg,
        ))
    # Con una planilla no se llamó a la IA: loguear cero consumo ensuciaría el
    # informe con llamadas que no existieron.
    if preparado.tokens_in or preparado.tokens_out:
        await log_ai_usage(
            db, current_user.id, lectura_ia.FEATURE, lectura_ia.PROVEEDOR, lectura_ia._MODEL,
            preparado.tokens_in, preparado.tokens_out,
        )
    await db.commit()
    await db.refresh(v)
    return await _detalle(db, v, current_user)


@router.post("/validaciones/{validacion_id}/imagenes")
@limiter.limit("240/minute")
async def validar_imagen(
    request: Request,
    validacion_id: IdDeLaBase,
    archivo: UploadFile = File(...),
    # El rango de la columna (integer): un número más grande llegaba a la base
    # y daba 500; así se rechaza antes, con 422.
    orden: int = Form(0, ge=0, le=2**31 - 1),
    current_user: User = Depends(require_permission("rrss.validate")),
    db: AsyncSession = Depends(get_db),
):
    """Valida UNA placa contra el mailing de esta validación."""
    inicio = time.perf_counter()
    v = await _get_validacion_or_404(db, validacion_id)
    _exigir_dueno(v, current_user)
    # La placa que ya ocupa este `orden`, si hay: la nueva la reemplaza (ver abajo).
    estado_anterior = await db.scalar(
        select(RrssValidacionImagen.estado).where(
            RrssValidacionImagen.validacion_id == v.id, RrssValidacionImagen.orden == orden,
        ).limit(1)
    )
    # Con el lote cerrado solo se vuelve a mirar una placa que dio error
    # («Reintentar las que fallaron»): antes cada una volvía con «ya está
    # cerrada» y la única salida era rehacer todo (H-122). Una placa nueva no
    # se suma a un lote cerrado, y una que ya salió bien no se reenvía para no
    # gastar tokens de nuevo. Al terminar, la pantalla vuelve a cerrar el lote
    # y el resumen se recalcula con lo nuevo.
    if v.estado != "en_proceso" and estado_anterior != "error":
        raise HTTPException(status_code=400, detail="Esta validación ya está cerrada")

    total = await db.scalar(
        select(func.count()).select_from(RrssValidacionImagen).where(RrssValidacionImagen.validacion_id == v.id)
    )
    # Reemplazar una placa no suma: con el lote lleno, reintentar una igual se puede.
    if estado_anterior is None and (total or 0) >= _MAX_IMAGENES_POR_VALIDACION:
        raise HTTPException(status_code=400, detail=f"Máximo {_MAX_IMAGENES_POR_VALIDACION} placas por validación")
    if not archivos.acepta_placa(archivo.filename or "", archivo.content_type or ""):
        raise HTTPException(
            status_code=400,
            detail=f"'{archivo.filename}' no es una imagen {archivos.etiqueta_placas()}",
        )
    datos = await read_limited(archivo, "La placa")
    if len(datos) > archivos.max_bytes("placas"):
        raise HTTPException(
            status_code=400,
            detail=f"'{archivo.filename}' supera los {archivos.max_mb('placas')} MB",
        )

    # Lo que sigue tarda: Ramiro mira la placa hasta cinco veces. Hasta acá solo
    # se leyó, así que la transacción se cierra: si no, quedaba abierta todo
    # ese rato, con una conexión del pool tomada y las tablas de RRSS en uso, y
    # la purga no podía compactarlas (services/rrss/retencion.py). Lo que se
    # guarda al final va en una transacción corta.
    await db.commit()

    async def cargar_paginas():
        # Las páginas del mailing (ya renderizadas) sirven para recortar el lado del
        # mailing de cada diferencia: solo se traen si la placa tiene alguna.
        # Se entregan en JPEG y se abre solo la que se recorta: decodificar las
        # cuatro enteras por placa, con tres placas a la vez, tiraba el servidor
        # (ver imagenes.Carillas.desde_jpegs).
        paginas_db = await _paginas(db, v.id)
        await db.commit()  # lo mismo: después de traerlas, Ramiro vuelve a mirar
        return imagenes.Carillas.desde_jpegs(
            [p.imagen for p in paginas_db], [(p.ancho, p.alto) for p in paginas_db])

    r = await validador.validar_placa(datos, archivo.filename or "placa", v.mailing, cargar_paginas, v.config)
    r.resultado["tiempos_ms"]["hasta_guardar"] = round((time.perf_counter() - inicio) * 1000)

    # Que la validación siga estando mientras se guarda la placa: FOR KEY SHARE
    # no deja borrarla hasta el commit, y es la misma traba que pone la clave
    # foránea al insertar. Si ya no está (venció mientras Ramiro miraba, ver
    # services/rrss/retencion.py, o la borró quien la creó), la placa no tiene
    # dónde guardarse: se dice por qué, como al abrirla, en vez del 500 de la
    # clave foránea. Los tokens ya se gastaron: se anotan igual.
    sigue = await db.scalar(
        select(RrssValidacion.id).where(RrssValidacion.id == v.id).with_for_update(read=True, key_share=True)
    )
    if sigue is None:
        if r.tokens_in or r.tokens_out:
            await log_ai_usage(db, current_user.id, lectura_ia.FEATURE, lectura_ia.PROVEEDOR, lectura_ia._MODEL,
                               r.tokens_in, r.tokens_out)
            await db.commit()
        raise HTTPException(status_code=404, detail=_ya_no_esta())

    # Idempotente por `orden`: si el navegador reintenta una placa (la request se
    # cortó pero el servidor sí la había guardado) o la persona reintenta las que
    # fallaron, la nueva REEMPLAZA a la anterior en vez de duplicarla.
    await db.execute(delete(RrssValidacionImagen).where(
        RrssValidacionImagen.validacion_id == v.id, RrssValidacionImagen.orden == orden,
    ))
    fila = RrssValidacionImagen(
        validacion_id=v.id, orden=orden, nombre_archivo=(archivo.filename or "placa")[:255],
        ancho=r.ancho, alto=r.alto, formato=r.formato, estado=r.estado,
        resultado=r.resultado, vista=r.vista,
    )
    db.add(fila)
    if r.tokens_in or r.tokens_out:
        await log_ai_usage(db, current_user.id, lectura_ia.FEATURE, lectura_ia.PROVEEDOR, lectura_ia._MODEL,
                           r.tokens_in, r.tokens_out)
    await db.flush()  # asigna el id; no hace falta releer la fila (incluye la vista y todo el resultado)
    respuesta = _imagen_a_dict(fila)
    await db.commit()
    return respuesta


@router.post("/validaciones/{validacion_id}/cerrar")
async def cerrar_validacion(
    validacion_id: IdDeLaBase,
    current_user: User = Depends(require_permission("rrss.validate")),
    db: AsyncSession = Depends(get_db),
):
    """Termina el lote: agrupa las adaptaciones de cada producto y revisa lo
    que solo se ve mirando el conjunto (formatos que faltan, CTA mezclados)."""
    v = await _get_validacion_or_404(db, validacion_id)
    _exigir_dueno(v, current_user)
    estado_antes = v.estado
    # FOR UPDATE: una marca que llega mientras se cierra espera, y no se pisa al reescribir el resultado.
    # Sin la vista: acá no se usa.
    res = await db.execute(
        select(RrssValidacionImagen).options(defer(RrssValidacionImagen.vista))
        .where(RrssValidacionImagen.validacion_id == v.id)
        .order_by(RrssValidacionImagen.orden, RrssValidacionImagen.id)
        .with_for_update()
    )
    filas = list(res.scalars())
    leidas = [
        {
            "id": i.id, "nombre_archivo": i.nombre_archivo, "formato": i.formato,
            "match_indice": (i.resultado.get("match") or {}).get("indice"),
            "lectura": i.resultado["lectura"],
        }
        for i in filas if i.estado != "error" and i.resultado.get("lectura")
    ]
    chequeos = comparador.chequeos_del_lote(leidas, v.mailing["productos"])

    # Lo que solo se ve mirando el conjunto --cuántas adaptaciones tiene cada
    # producto-- se escribe sobre cada placa del grupo, en sus filas, y se
    # recalcula su estado. Así la pantalla y el Excel lo muestran donde
    # muestran todo lo demás, y una placa "ok" de un producto al que le falta
    # una adaptación deja de estar "ok". Regla fija, ver rrss_reglas.json.
    avisos_de = {}
    for grupo in chequeos.get("grupos", []):
        de_placa = [a for a in grupo.get("avisos", []) if a.get("tipo") in comparador._AVISOS_DEL_LOTE_EN_LA_PLACA]
        for img_id in grupo.get("imagenes", []):
            avisos_de[img_id] = de_placa
    # El logo y el isotipo son los mismos en todas las placas de la campaña: si la mayoría los tiene, el
    # «falta» de una (que ya pasó por la segunda lectura) pide mirar en vez de acusar (Ivan, 28/12/2026).
    # Se recalcula entero en cada cierre, así que cerrar dos veces no acumula.
    coherentes = comparador.con_coherencia_del_lote(
        {img.id: img.resultado.get("filas") or [] for img in filas if img.estado != "error"})
    for img in filas:
        if img.estado == "error":
            continue
        viejas = img.resultado.get("filas") or []
        # Las filas del lote se rehacen siempre: también se le saca a la que ya tenía el aviso de un cierre
        # anterior y ahora no le toca (al reintentar una placa que había fallado, su producto puede
        # completar las adaptaciones). Si nada cambió, la placa queda como estaba.
        nuevas = comparador.aplicar_avisos_del_lote(coherentes[img.id], avisos_de.get(img.id, []))
        if nuevas == viejas:
            continue
        idx = (img.resultado.get("match") or {}).get("indice")
        # Reasignar el dict entero: una mutación adentro del JSONB no se
        # detecta como cambio y no se guardaría.
        img.resultado = {**img.resultado, "filas": nuevas}
        img.estado = comparador.estado_de_la_placa(nuevas, idx)

    v.resumen = validador.resumir_lote([i.estado for i in filas], chequeos)
    v.estado = "completada"
    # Se anota el primer cierre, no cada uno: «Reintentar las que fallaron»
    # vuelve a cerrar un lote ya cerrado y eso no es otra validación.
    if estado_antes != "completada":
        db.add(AuditLog(
            user_id=current_user.id, action="rrss.cerrar", resource="rrss_validacion",
            resource_id=str(v.id), details={"placas": len(filas)},
        ))
    # Cómo quedó cada placa, para que la pantalla en vivo muestre el estado definitivo sin volver a
    # pedir todo (las vistas y los recortes pesan): el estado, las filas del lote y las del logo y el
    # isotipo, que son las únicas que cambian al cerrar (no llevan recorte). Antes una placa seguía «Bien»
    # en la pantalla y en el servidor estaba «Con diferencias» (22/12/2026).
    respuesta = {
        "resumen": v.resumen,
        "placas": [
            {"id": i.id, "estado": i.estado,
             "filas_del_lote": [f for f in (i.resultado.get("filas") or [])
                                if f.get("grupo") == comparador.GRUPO_DEL_LOTE],
             "filas_revisadas": [f for f in (i.resultado.get("filas") or [])
                                 if f.get("campo") in comparador.CAMPOS_DE_PRESENCIA]}
            for i in filas if i.estado != "error"
        ],
    }
    await db.commit()
    return respuesta


@router.get("/validaciones")
async def listar_validaciones(
    current_user: User = Depends(require_permission("rrss.view")),
    db: AsyncSession = Depends(get_db),
):
    """Las validaciones de hoy, una fila por validación con sus contadores:
    para retomar una si se cerró la pestaña. No es un historial: cada una se
    borra sola a las RRSS_RETENCION_HORAS horas (services/rrss/retencion.py).

    `puede_borrar` dice si ESTA persona puede borrar esa fila (rrss.validate y
    que sea suya, o superusuario), con la misma regla que DELETE: la pantalla
    mostraba el tacho en todas y, al tocarlo en la de otra persona, el 403
    reemplazaba la lista entera por un error (H-016, Ramiro 26/11/2026)."""
    puede_validar = puede_tener(current_user, "rrss.validate")
    I = RrssValidacionImagen
    res = await db.execute(
        select(
            RrssValidacion.id, RrssValidacion.nombre_mailing, RrssValidacion.estado, RrssValidacion.created_at,
            User.full_name,
            func.count(I.id),
            func.count(I.id).filter(I.estado == "ok"),
            func.count(I.id).filter(I.estado.in_(("diferencias", "avisos"))),
            func.count(I.id).filter(I.estado == "sin_match"),
            func.count(I.id).filter(I.estado == "error"),
            RrssValidacion.creado_por_id,
        )
        .outerjoin(I, I.validacion_id == RrssValidacion.id)
        .outerjoin(User, User.id == RrssValidacion.creado_por_id)
        .group_by(RrssValidacion.id, User.full_name)
        .order_by(RrssValidacion.created_at.desc())
        .limit(200)
    )
    return [
        {
            "id": r[0], "nombre_mailing": r[1], "estado": r[2],
            "created_at": r[3].isoformat() if r[3] else None, "usuario": r[4],
            "total": r[5], "ok": r[6], "con_diferencias": r[7], "sin_match": r[8], "error": r[9],
            "puede_borrar": puede_validar and _es_suya(r[10], current_user),
        }
        for r in res.all()
    ]


@router.get("/validaciones/{validacion_id}")
async def get_validacion(
    validacion_id: IdDeLaBase,
    current_user: User = Depends(require_permission("rrss.view")),
    db: AsyncSession = Depends(get_db),
):
    return await _detalle(db, await _get_validacion_or_404(db, validacion_id), current_user)


class MarcaDePlaca(BaseModel):
    correcta: bool
    que_estaba_mal: str = Field("", max_length=marcas.MAX_QUE_ESTABA_MAL)


@router.put("/validaciones/{validacion_id}/imagenes/{imagen_id}/marca")
@limiter.limit("60/minute")
async def marcar_placa(
    request: Request,
    validacion_id: IdDeLaBase,
    imagen_id: IdDeLaBase,
    body: MarcaDePlaca,
    current_user: User = Depends(require_permission("rrss.validate")),
    db: AsyncSession = Depends(get_db),
):
    """La persona dice si la placa está bien o mal y, si está mal, qué estaba mal (tarjeta #20). Se puede
    cambiar: vale la última. Si no es lo que dijo Ramiro, o si dice qué estaba mal, queda como señal
    validacion_corregida para él, que sobrevive al borrado de la validación (ver rrss/marcas.py).

    Solo con el lote terminado: al cerrarlo, la regla de las adaptaciones puede cambiar el estado de la
    placa, y la marca tiene que ser sobre el definitivo."""
    v = await _get_validacion_or_404(db, validacion_id)
    _exigir_dueno(v, current_user)
    if v.estado != "completada":
        raise HTTPException(status_code=400, detail="Esta validación todavía no terminó: las placas se marcan al final")
    # FOR UPDATE: dos marcas seguidas de la misma placa no pisan la señal de la otra. Sin la vista: no hace falta.
    img = await db.scalar(
        select(RrssValidacionImagen).options(defer(RrssValidacionImagen.vista))
        .where(RrssValidacionImagen.id == imagen_id, RrssValidacionImagen.validacion_id == v.id)
        .with_for_update()
    )
    if img is None:
        raise HTTPException(status_code=404, detail="Esa placa ya no está en la validación")
    if not marcas.se_puede_marcar(img.estado):
        raise HTTPException(status_code=400, detail="Esta placa no se pudo validar: no hay nada que marcar")
    texto = "" if body.correcta else marcas.limpiar(body.que_estaba_mal)
    resultado = img.resultado or {}
    antes = resultado.get("marca")
    if antes and bool(antes.get("correcta")) == body.correcta and (antes.get("que_estaba_mal") or "") == texto:
        return {"marca": marcas.publica(antes)}  # la misma marca: no cambia nada ni se anota de nuevo
    # Lo que Ramiro ya revisó de esta placa: con eso se decide si la marca nueva le tiene que llegar.
    anterior = (antes or {}).get("senal_id")
    revisada = await agentes.senal_revisada(db, anterior)
    sabe = marcas.lo_que_sabe_ramiro(antes, revisada)
    hace_falta = marcas.hace_falta_senal(marcas.lo_que_leyo(img.estado, resultado), body.correcta, texto, sabe)
    detalle = marcas.detalle(
        mailing=v.mailing or {}, nombre_mailing=v.nombre_mailing, nombre_archivo=img.nombre_archivo,
        formato=img.formato, estado=img.estado, resultado=resultado, correcta=body.correcta,
        que_estaba_mal=texto, sabe=sabe,
    ) if hace_falta else None
    senal_id = await agentes.senal_que_cambia(
        db, anterior if revisada is False else None, marcas.AMBITO, marcas.TIPO, detalle, current_user.id,
    )
    marca = marcas.nueva(body.correcta, texto, current_user.id, senal_id, sabe)
    # Reasignar el dict entero: una mutación adentro del JSONB no se detecta como cambio.
    img.resultado = {**(img.resultado or {}), "marca": marca}
    # La misma marca de nuevo ya volvió más arriba sin llegar acá. Qué estaba
    # mal no va: es texto de la persona y para eso está la señal a Ramiro.
    db.add(AuditLog(
        user_id=current_user.id, action="rrss.marcar", resource="rrss_placa", resource_id=str(imagen_id),
        details={"correcta": body.correcta, "validacion": validacion_id},
    ))
    await db.commit()
    return {"marca": marcas.publica(marca)}


def _nombre_para_descarga(texto: str) -> str:
    """Un nombre usable dentro del header Content-Disposition: sin comillas ni
    caracteres de control (cerrarían el filename="..." o inyectarían un header)
    y solo latin-1, que es como Starlette codifica los headers -- un carácter
    fuera de ese rango revienta con UnicodeEncodeError DESPUÉS de armar el Excel.
    Mismo criterio que cenefas_convertidor._nombre_para_descarga."""
    limpio = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]', "", texto or "")
    limpio = limpio.encode("latin-1", "ignore").decode("latin-1")
    return re.sub(r"\s+", " ", limpio).strip().rstrip(". ")[:120] or "placas"


@router.get("/validaciones/{validacion_id}/excel")
@limiter.limit("6/minute")
async def descargar_excel(
    request: Request,
    validacion_id: IdDeLaBase,
    _: User = Depends(require_permission("rrss.view")),
    db: AsyncSession = Depends(get_db),
):
    """El Excel de correcciones para el diseñador: solo las placas con algo para
    corregir, con la placa, el mailing y qué hacer (ver rrss/excel.py)."""
    v = await _get_validacion_or_404(db, validacion_id)
    res = await db.execute(
        select(RrssValidacionImagen).where(RrssValidacionImagen.validacion_id == v.id)
        .order_by(RrssValidacionImagen.orden, RrssValidacionImagen.id)
    )
    datos = {
        "mailing": v.mailing,
        "imagenes": [
            {
                "nombre_archivo": i.nombre_archivo, "formato": i.formato, "estado": i.estado, "orden": i.orden,
                **i.resultado, "vista": i.vista,
            }
            for i in res.scalars()
        ],
    }
    try:
        # decodifica y arma imágenes: CPU puro, va a un hilo (ver hilos.py)
        xlsx = await en_hilo(excel.construir, datos)
    except excel.NadaParaCorregir as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    base = re.sub(r"\.[A-Za-z0-9]+$", "", v.nombre_mailing or "")
    nombre = _nombre_para_descarga(f"Correcciones RRSS - {base}")
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nombre}.xlsx"'},
    )


@router.delete("/validaciones/{validacion_id}")
async def borrar_validacion(
    validacion_id: IdDeLaBase,
    current_user: User = Depends(require_permission("rrss.validate")),
    db: AsyncSession = Depends(get_db),
):
    v = await _get_validacion_or_404(db, validacion_id)
    _exigir_dueno(v, current_user)
    await db.delete(v)  # las páginas y las placas se van en cascada
    db.add(AuditLog(
        user_id=current_user.id, action="rrss.borrar", resource="rrss_validacion", resource_id=str(validacion_id),
    ))
    await db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Ramiro, en la pantalla (Ivan, 15/12/2026: «el asistente de cada uno debe ser el que tiene la tarea»)
# ---------------------------------------------------------------------------

# Lo que puede hablar cada persona por día (la API se paga por uso), como con Valentina en Clientes VIP.
RAMIRO_POR_DIA = 80


class TurnoConRamiro(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=4000)


class PedidoARamiro(BaseModel):
    mensaje: str = Field(..., min_length=2, max_length=2000)
    historial: list[TurnoConRamiro] = Field(default_factory=list, max_length=20)


@router.post("/ramiro/hablar")
@limiter.limit("15/minute")
async def hablar_con_ramiro(
    request: Request,
    body: PedidoARamiro,
    db: AsyncSession = Depends(get_db),
    usuario: User = Depends(require_permission("rrss.view")),
):
    """Ramiro contesta sobre cómo valida y sobre lo que encontró en las validaciones de hoy."""
    from datetime import datetime, time as hora  # noqa: PLC0415

    from app.core.alcance import URUGUAY, hoy_en_uruguay  # noqa: PLC0415
    from app.models.ai_usage_log import AIUsageLog  # noqa: PLC0415
    from app.services.rrss import ramiro_chat  # noqa: PLC0415

    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(503, "Ramiro no está disponible ahora (falta la configuración de la IA).")
    desde = datetime.combine(hoy_en_uruguay(), hora.min, tzinfo=URUGUAY)
    usados = await db.scalar(select(func.count()).select_from(AIUsageLog).where(
        AIUsageLog.user_id == usuario.id, AIUsageLog.feature == ramiro_chat.FEATURE, AIUsageLog.created_at >= desde))
    if (usados or 0) >= RAMIRO_POR_DIA:
        raise HTTPException(429, "Por hoy ya hablamos un montón. Mañana seguimos.")
    try:
        r = await ramiro_chat.hablar(body.mensaje.strip(), [t.model_dump() for t in body.historial],
                                     db, usuario.id, usuario=usuario)
    except Exception as exc:  # noqa: BLE001
        logger.warning("rrss: Ramiro no pudo contestar (%s)", type(exc).__name__)
        await db.rollback()
        raise HTTPException(502, "Ramiro no pudo contestar ahora. Probá de nuevo en un rato.") from exc
    await db.commit()
    usos = r["usage_items"]
    return {
        "respuesta": r["respuesta"],
        "usage": {"input_tokens": sum(u["input_tokens"] for u in usos),
                  "output_tokens": sum(u["output_tokens"] for u in usos),
                  "total_tokens": sum(u["input_tokens"] + u["output_tokens"] for u in usos)},
    }
