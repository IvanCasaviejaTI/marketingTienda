"""Background task de generación — orquesta pipeline completo para un job."""
import asyncio
import logging
import pathlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, text, update

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.services import almacen
from app.services.espacio import compactar_en_segundo_plano, transaccion_actual
from app.models.cenefa_job import CenefaJob
from app.models.cenefa_template_v2 import CenefaTemplateV2
from app.services.cenefas.component_renderer import patch_image_overrides, render_template_to_pptx
from app.services.cenefas.data_engine import load_products_con_headers
from app.services.cenefas.pptx_importer import import_pptx
from app.services.cenefas.reglas_fijas import asegurar_reglas_fijas
from app.services.cenefas import conocimiento as saber
from app.services.cenefas.revision_previa import listado_sin_convertir, revisar
from app.services.cenefas.validation_engine import build_summary, validate_products

logger = logging.getLogger(__name__)

# Techo de tiempo para el render final (confirm_generation_job) -- sin esto,
# un render trabado deja el job en status="running" para siempre, y el
# polling del frontend (PreviewStep.tsx) espera en silencio sin límite.
#
# 180s alcanzaba de sobra en local (1291 productos ~20s), pero la instancia
# real de Render corre con 1 sola CPU (WEB_CONCURRENCY=1, ver logs) y ahí
# el mismo render de 1291 productos supera los 180s -- confirmado en vivo
# con el archivo real del usuario (disparó este mismo timeout). Subido con
# margen generoso para ese volumen real en hardware más lento.
_RENDER_TIMEOUT_SECONDS = 600

# UN trabajo pesado de cenefas a la vez EN TODO el proceso -- preparar un
# preview o renderizar un lote, no importa cual. Dentro de un mismo request
# los BackgroundTasks ya corren en fila (Starlette los awaitea uno a uno, por
# eso un lote de 5 cenefas siempre salio bien), pero entre DOS requests nunca
# hubo limite: dos lotes confirmados a la vez renderizaban en paralelo, cada
# uno con su plantilla parseada + PPTX entero + salida en RAM, y el proceso
# (512 MB en Render, ~190 en reposo) murio por oomKilled dos veces el
# 29/09/2026 (12:09 y 12:37, eventos de Render) exactamente en ese escenario.
# El semaforo restaura el comportamiento que el equipo recuerda ("se
# encolaban uno a uno"): N clicks = N resultados, en fila. Se adquiere ANTES
# de abrir la sesion de base, asi la espera no deja una conexion ociosa que
# el pooler pueda cortar (mismo criterio que el docstring de
# confirm_generation_job).
_UN_TRABAJO_A_LA_VEZ = asyncio.Semaphore(1)

_STATIC_DIR = pathlib.Path(__file__).parent.parent.parent / "static" / "cenefa_templates"

_BUILTIN_FILES = {
    "a4":      "Base cenefa A4 1.pptx",
    "pinchos": "Base pinchos 1.pptx",
    "black":   "Bases cenefas BLACK 1.pptx",
}

# Estado entre preview/confirmación + resultado final: persistido en
# Postgres (columnas staged_data/staged_source_pptx/staged_excel_bytes/
# result_bytes de CenefaJob, ver migración 0038), NO en un dict del proceso.
#
# Historia: el 15/07 se probó Redis para esto mismo, pero Render no tenía
# ningún Redis provisionado en producción (REDIS_URL caía al default
# "localhost:6379", inexistente ahí) y rompió /materiales/cenefas al toque.
# El 16/07 se revirtió a un dict en memoria para desbloquear la herramienta
# sin gastar en un plan Starter de Redis. Contrapartida ya conocida de ese
# dict: un job confirmado justo cuando el backend redespliega (o si hay más
# de una instancia sirviendo tráfico) quedaba inaccesible -- "el resultado
# ya fue descargado o el servidor se reinició" (410) sin haberse descargado
# nunca. Postgres ya está provisionado (sin costo extra) y no tiene ese
# problema de disponibilidad, así que reemplaza al dict directamente sin
# reintroducir la dependencia de Redis que ya se probó frágil acá.


@dataclass
class StagedJob:
    """Lo que queda guardado entre el preview y la confirmación.

    Desde 08/2026 hay UN solo motor de render para todos los destinos
    (component_renderer). Antes, Redexpres pasaba por render_engine.py --un
    motor aparte que reemplazaba texto directo sobre el PPTX y traía su
    propio ajuste automático de tamaño y centrado-- y por eso los
    position_overrides del preview se descartaban en ese camino. Ese motor
    se eliminó: ahora lo que se ve en el preview es lo que sale."""

    template_def:      dict
    products:          list
    target_format:     str
    source_pptx_bytes: bytes | None
    vigencia:          str = ""


_PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


async def store_job_result(job_id: uuid.UUID, pptx_bytes: bytes) -> None:
    # El archivo va al Drive y `result_bytes` guarda dónde está (o los bytes, si el Drive no anda): almacen,
    # 31/12/2026. Sube antes de abrir la conexión (no la tiene tomada mientras tanto) y queda también en la memoria
    # del proceso: la descarga que sigue sale de ahí, sin esperar al Drive.
    es_pdf = pptx_bytes[:4] == b"%PDF"
    guardado = await almacen.guardar(
        almacen.CENEFAS_RESULTADOS, f"{job_id}.{'pdf' if es_pdf else 'pptx'}", pptx_bytes,
        "application/pdf" if es_pdf else _PPTX,
    )
    async with AsyncSessionLocal() as db:
        job = await _get_job(db, job_id)
        if job is None:
            await almacen.borrar(guardado)
            return
        job.result_bytes = guardado
        await db.commit()


async def get_job_result(job_id: uuid.UUID) -> bytes | None:
    # No destructivo a propósito (a diferencia del dict en memoria de
    # antes): "Descargar de nuevo" en PreviewStep.tsx vuelve a pegarle a
    # este mismo endpoint, y con el dict eso ya daba 410 en el segundo
    # click -- guardado en Postgres no hay presión de memoria que obligue a
    # limpiarlo apenas se sirve una vez.
    #
    # Del Drive o de la base (almacen.leer): si está en el Drive y no se puede
    # traer, almacen.ArchivoNoDisponible (las rutas lo dicen con un 503).
    async with AsyncSessionLocal() as db:
        job = await _get_job(db, job_id)
        guardado = job.result_bytes if job is not None else None
    return await almacen.leer(guardado) if guardado is not None else None


async def store_job_products(job_id: uuid.UUID, staged: StagedJob) -> None:
    async with AsyncSessionLocal() as db:
        job = await _get_job(db, job_id)
        if job is None:
            return
        job.staged_data = {
            "template_def":      staged.template_def,
            "products":          staged.products,
            "target_format":     staged.target_format,
            "vigencia":          staged.vigencia,
        }
        job.staged_source_pptx = staged.source_pptx_bytes
        await db.commit()


def _staged_job_from_row(job: CenefaJob) -> StagedJob | None:
    d = job.staged_data
    if d is None:
        return None
    return StagedJob(
        template_def=d["template_def"],
        products=d["products"],
        target_format=d["target_format"],
        source_pptx_bytes=job.staged_source_pptx,
        vigencia=d.get("vigencia", ""),
    )


async def peek_job_products(job_id: uuid.UUID) -> StagedJob | None:
    async with AsyncSessionLocal() as db:
        job = await _get_job(db, job_id)
        if job is None:
            return None
        return _staged_job_from_row(job)


async def peek_job(job_id: uuid.UUID) -> CenefaJob | None:
    """Lectura suelta de un job (conexión propia) -- usada por
    confirm_generation_job para recuperar validation_report justo antes de
    escribir el resultado final, sin depender de la conexión abierta al
    principio de esa función (ver _finish_job)."""
    async with AsyncSessionLocal() as db:
        return await _get_job(db, job_id)


async def pop_job_products(job_id: uuid.UUID) -> StagedJob | None:
    # Destructivo a propósito, a diferencia de result_bytes: el PPTX/Excel
    # crudo de acá puede pesar varios MB y solo hace falta una vez, para
    # alimentar el render final -- no tiene sentido dejarlo ocupando la fila
    # para siempre después de confirmado.
    async with AsyncSessionLocal() as db:
        job = await _get_job(db, job_id)
        if job is None:
            return None
        staged = _staged_job_from_row(job)
        if staged is None:
            return None
        job.staged_data = None
        job.staged_source_pptx = None
        job.staged_excel_bytes = None
        await db.commit()
        return staged


async def run_generation_job(
    job_id:          uuid.UUID,
    excel_bytes:     bytes,
    builtin_slug:    str | None,
    template_v2_id:  uuid.UUID | None,
    target_format:   str | None,
    vigencia:        str,
    legales:         str,
    usar_legales:    bool,
    image_overrides:       dict | None = None,
    template_upload_bytes: bytes | None = None,
) -> None:
    """Etapa A, en cola de a uno (ver _UN_TRABAJO_A_LA_VEZ). Mientras espera
    su turno el job sigue en "pending", que la pantalla ya muestra como
    cargando -- el estado no miente: todavía no empezó."""
    async with _UN_TRABAJO_A_LA_VEZ:
        await _run_generation_job(
            job_id=job_id, excel_bytes=excel_bytes, builtin_slug=builtin_slug,
            template_v2_id=template_v2_id, target_format=target_format,
            vigencia=vigencia, legales=legales, usar_legales=usar_legales,
            image_overrides=image_overrides, template_upload_bytes=template_upload_bytes,
        )


async def _run_generation_job(
    job_id:          uuid.UUID,
    excel_bytes:     bytes,
    builtin_slug:    str | None,
    template_v2_id:  uuid.UUID | None,
    target_format:   str | None,
    vigencia:        str,
    legales:         str,
    usar_legales:    bool,
    image_overrides:       dict | None = None,
    template_upload_bytes: bytes | None = None,
) -> None:
    """Etapa A: parsea Excel, valida, resuelve la definición de componentes
    (importando el PPTX crudo si vino como archivo) y hornea las imágenes
    subidas (ej. cocarda). Deja el job en status="preview" con los datos
    reales listos para que el frontend los muestre en el Canvas y el
    usuario pueda reposicionar antes de generar el PPTX final — ver
    confirm_generation_job() para la etapa B."""
    async with AsyncSessionLocal() as db:
        job = await _get_job(db, job_id)
        if job is None:
            logger.error("run_generation_job: job %s not found", job_id)
            return
        job.status = "running"
        await db.commit()

        try:
            if template_upload_bytes is not None:
                template_def = await asyncio.to_thread(
                    import_pptx, template_upload_bytes, "Plantilla subida"
                )
                source_pptx_bytes = template_upload_bytes
            else:
                template_def, source_pptx_bytes = await _resolve_template_def(
                    db, builtin_slug, template_v2_id
                )

            # El destino ya no cambia cómo se lee el Excel: las columnas se
            # llaman igual en todos lados. Antes se resolvía la plantilla
            # primero solo para conocer la categoría y ajustar el matching.
            products, headers = await asyncio.to_thread(
                load_products_con_headers, excel_bytes, vigencia, legales, usar_legales
            )
            # El listado de gestión subido directo (24/11/2026): se frena con
            # qué hacer, en vez de dibujar cenefas que salen solo con el código.
            sin_convertir = listado_sin_convertir(headers, products)
            if sin_convertir:
                raise ValueError(sin_convertir)
            validation = validate_products(products)
            summary    = build_summary(validation)

            # Revisión del archivo ENTERO contra esta plantilla, además de la
            # validación fila por fila. Es la que ve los errores que arruinan
            # una corrida completa -- una columna mal nombrada deja las N
            # cenefas sin precio y fila por fila no se nota. Nunca bloquea.
            vars_plantilla: set[str] = set()
            for c in template_def.get("components", []):
                if c.get("variable"):
                    vars_plantilla.add(c["variable"])
                for seg in (c.get("segments") or []):
                    if seg.get("type") == "variable" and seg.get("value"):
                        vars_plantilla.add(seg["value"])
            revision = await asyncio.to_thread(revisar, headers, products, vars_plantilla)

            # De los avisos que traen una sospecha concreta ("esta columna
            # parece ser precioRegular") sale una propuesta de conocimiento.
            # Es una deducción, no una decisión: nace propuesta y espera que
            # alguien la apruebe. Nunca puede voltear la generación.
            try:
                await saber.aprender_de_revision(db, revision, getattr(job, "excel_nombre", None))
            except Exception as e:
                logger.warning("no se pudo aprender de la revisión: %s", e)

            if image_overrides:
                template_def = {
                    **template_def,
                    "components": patch_image_overrides(template_def.get("components", []), image_overrides),
                }

            # Sin formato explícito: usar el master_format que ya detectó el
            # importer/la plantilla — es lo único que es correcto tanto para
            # diseños de hoja completa (a4) como de celda única (pinchos/3xa4).
            resolved_format = target_format or template_def.get("master_format", "a4")

            # EL PAPEL VIAJA CON EL TRABAJO. `template_def` es una foto de la
            # plantilla al momento de encolar, y el preview y el aviso de
            # desborde miden contra ella -- si la foto no trae la medida de la
            # hoja, los dos caerían al papel del formato declarado, que en las
            # cuatro plantillas apaisadas es la mitad del real y llenaría la
            # pantalla de avisos de desborde falsos. Se mide una vez acá y ya
            # queda adentro de la foto. Es una COPIA: no se le escribe encima a
            # la definición de la plantilla.
            from app.services.cenefas.pptx_importer import asegurar_hoja
            template_def = {**template_def}
            asegurar_hoja(template_def, source_pptx_bytes)

            await store_job_products(job_id, StagedJob(
                template_def=template_def,
                products=products,
                target_format=resolved_format,
                source_pptx_bytes=source_pptx_bytes,
                vigencia=vigencia,
            ))

            job.status            = "preview"
            job.format            = resolved_format
            job.row_count         = len(products)
            job.error_count       = len(validation["errors"])
            job.validation_report = {
                "summary":      summary,
                "errors":       validation["errors"],
                "warnings":     validation["warnings"],
                "missing_vars": [],
                "revision":     revision,
            }
            await db.commit()

            logger.info(
                "job %s en preview: %d products, %d errors", job_id, len(products), len(validation["errors"])
            )

        except Exception as exc:
            logger.error("job %s failed: %s", job_id, exc, exc_info=True)
            job.status            = "error"
            job.validation_report = {"error": str(exc)}
            job.completed_at      = datetime.now(timezone.utc)
            await db.commit()


async def _finish_job(
    job_id: uuid.UUID,
    *,
    status: str,
    validation_report: dict | None = None,
    result_path: str | None = None,
) -> None:
    """Escribe el estado final de un job en una conexión NUEVA -- separado a
    propósito del resto de confirm_generation_job (ver ahí el porqué): así
    el commit que reporta "done"/"error" nunca depende de una conexión que
    estuvo abierta e inactiva durante todo el render."""
    async with AsyncSessionLocal() as db:
        job = await _get_job(db, job_id)
        if job is None:
            logger.error("_finish_job: job %s not found", job_id)
            return
        job.status = status
        if validation_report is not None:
            job.validation_report = validation_report
        if result_path is not None:
            job.result_path = result_path
        job.completed_at = datetime.now(timezone.utc)
        await db.commit()


# Lo que un override puede cambiar de un cuadro, además de la caja y el
# estilo. Espejo de CAMPOS_DEL_OVERRIDE en frontend/lib/cenefas/overrides.ts:
# los dos lados se mueven juntos.
#
# Lista explícita y no un merge a ciegas: un override llega del navegador y no
# puede inyectar claves internas del motor (_source_shape_id, group_id,
# computed_bounds) sin romper el render.
#
# `z_index` NO está, y no es un olvido: el renderer no lo mira (con
# preserve_source el orden de dibujo sale del PPTX fuente), así que mandarlo no
# cambiaría nada en el archivo.
_CAMPOS_DE_CONTENIDO = ("variable", "static_value", "transform",
                        "vinculado_a", "image_data", "image_ext")


def aplicar_overrides(template_def: dict, position_overrides: list[dict]) -> dict:
    """El template_def del job con los ajustes que la persona hizo en el preview.

    Cada override puede traer `base_bounds` (arrastre), `style` (resize con los
    4 puntos), `segments`, y los campos de CONTENIDO de `_CAMPOS_DE_CONTENIDO`.
    Solo se mergea lo que el override trae; lo que no manda queda como estaba.

    Los campos de contenido se sumaron el 09/09/2026. Hasta entonces el
    override llevaba caja + estilo + segmentos y nada más, así que cambiarle la
    variable a un cuadro en el preview se veía aplicado en pantalla y NO salía
    en el archivo: el template_def del job es una foto tomada al armar el
    preview, y nadie la actualizaba. La persona veía el cambio, apretaba
    Generar y bajaba el PPTX con el valor viejo, sin ningún aviso.

    Un override con `eliminado: true` saca el cuadro (11/09/2026, pedido de
    Ivan: poder borrar desde el preview un cuadro que sobra, como un "9"
    blanco olvidado en el diseño). No alcanza con sacarlo de la lista: el
    render parte del PPTX fuente y la forma original seguiría impresa. Por eso
    su `_source_shape_id` se anota en `formas_eliminadas`, y el render saca
    esas formas de la hoja base antes de copiarla (ver
    _sacar_formas_eliminadas en component_renderer.py). También se sueltan las
    relaciones (`vinculado_a`) y las reglas que apuntaban a ese cuadro.
    """
    overrides_by_id = {o["id"]: o for o in position_overrides if o.get("id")}
    eliminados = {o["id"] for o in position_overrides if o.get("id") and o.get("eliminado")}

    def _con_override(c: dict) -> dict:
        ov = overrides_by_id.get(c["id"])
        if not ov:
            return c
        nuevo = dict(c)
        if "base_bounds" in ov:
            nuevo["base_bounds"] = ov["base_bounds"]
        if "style" in ov:
            nuevo["style"] = {**c.get("style", {}), **ov["style"]}
        if "_manual_font_override" in ov:
            # La marca viaja EXPLÍCITA desde el navegador; acá no se deduce.
            #
            # Antes se infería de la presencia de `font_size` en el style del
            # override, y eso estaba mal por una razón que no se veía: el panel
            # de propiedades no manda la clave que tocaste, manda el objeto
            # `style` COMPLETO (PropertiesPanel.setStyle), y ese objeto siempre
            # incluye font_size. O sea que tildar la casilla "Negrita",
            # cambiar un color o tocar la alineación marcaba el cuadro como
            # "tamaño elegido a mano" sin que nadie hubiera tocado el tamaño.
            #
            # Lo que sigue es caro: con la marca puesta, _populate_text_frame
            # aplasta el font_size de TODOS los segmentos con el de la caja.
            # Medido en Rompe Precios Congelados A4, cuadro 63609775: la caja
            # dice 58,5 y sus segmentos 108 y 220, así que el precio salía
            # impreso en 58,5 -- un 73% más chico-- por haber tocado la negrita.
            # Y el preview no podía mostrarlo, porque en el navegador la marca
            # solo la pone el campo "Tamaño (pt)": la divergencia nacía recién
            # al confirmar. Reportado por Ivan (14/09/2026) como "en el preview
            # se ve enorme y en el PPTX sale notoriamente más chico".
            #
            # Rama propia y no `_CAMPOS_DE_CONTENIDO` porque su valor "apagado"
            # es False, no None.
            nuevo["_manual_font_override"] = bool(ov["_manual_font_override"])
        for campo in _CAMPOS_DE_CONTENIDO:
            if campo in ov:
                nuevo[campo] = ov[campo]
        # `segments` va aparte porque su valor "apagado" es null: es así como un
        # cuadro compuesto vuelve a modo simple, y un `if ov.get("segments")` lo
        # leía como "no vino nada" -- el cuadro volvía a simple en pantalla y
        # salía compuesto en el archivo. El `or None` normaliza la lista vacía
        # al mismo apagado, que es lo que manda el editor al borrar el último
        # segmento.
        if "segments" in ov:
            nuevo["segments"] = ov["segments"] or None
        return nuevo

    if not eliminados:
        return {
            **template_def,
            "components": [_con_override(c) for c in template_def.get("components", [])],
        }

    formas = list(template_def.get("formas_eliminadas") or [])
    componentes = []
    for c in template_def.get("components", []):
        if c.get("id") in eliminados:
            forma = c.get("_source_shape_id")
            if forma is not None and forma not in formas:
                formas.append(forma)
            continue
        nuevo = _con_override(c)
        if nuevo.get("vinculado_a") in eliminados:
            nuevo = {**nuevo, "vinculado_a": None}
        componentes.append(nuevo)
    return {
        **template_def,
        "components": componentes,
        "rules": [r for r in template_def.get("rules") or []
                  if r.get("target_component_id") not in eliminados],
        "formas_eliminadas": formas,
    }


async def confirm_generation_job(
    job_id: uuid.UUID,
    position_overrides: list[dict] | None = None,
    rules_override: list[dict] | None = None,
) -> None:
    """Etapa B, en cola de a uno (ver _UN_TRABAJO_A_LA_VEZ): dos lotes
    confirmados juntos se renderizan uno atrás del otro en vez de pelearse
    la memoria del proceso (512 MB entonces; 2 GB desde el 14/12/2026). La ruta ya dejó el job en "running"."""
    async with _UN_TRABAJO_A_LA_VEZ:
        await _confirm_generation_job(
            job_id=job_id, position_overrides=position_overrides, rules_override=rules_override,
        )


async def _confirm_generation_job(
    job_id: uuid.UUID,
    position_overrides: list[dict] | None = None,
    rules_override: list[dict] | None = None,
) -> None:
    """Etapa B: toma lo que quedó guardado por run_generation_job(), aplica
    los deltas de posición que el usuario movió en el preview (por id de
    componente) y genera el PPTX final.

    rules_override reemplaza template_def["rules"] entero cuando viene --
    es lo que manda LotePreviewStep/PreviewStep cuando la persona agrega o
    borra una regla de visibilidad revisando el job, en vez del editor de
    plantillas completo (que esa gente nunca abre). No se mergea por id
    como los overrides de componentes porque una regla nueva no tiene un id
    previo con el que emparejar -- se reemplaza la lista completa, ya
    resuelta del lado del frontend.

    A propósito NO mantiene una única conexión a la base abierta durante
    todo esto -- el render puede tardar hasta _RENDER_TIMEOUT_SECONDS, y
    dejar una conexión abierta e inactiva ese tiempo corre el riesgo de que
    el pool (Supabase/PgBouncer) la cierre por inactividad; si el commit
    final ("done"/"error") se hiciera sobre ESA misma conexión ya cortada,
    fallaría en silencio -- el job se queda en "running" para siempre sin
    ningún error visible en ningún lado (síntoma real reportado: "carga y
    carga y nunca termina", sin 409/410/timeout). peek_job_products/
    pop_job_products/store_job_result ya abren su propia conexión nueva
    cada vez (ver arriba) -- acá se hace lo mismo para leer el job inicial
    y para escribir el resultado final, en vez de reusar una sola conexión
    de punta a punta."""
    staged = await pop_job_products(job_id)
    if staged is None:
        await _finish_job(
            job_id, status="error",
            validation_report={"error": "No hay preview pendiente para este job (¿ya se confirmó o expiró?)"},
        )
        return

    try:
        template_def = staged.template_def
        if position_overrides:
            template_def = aplicar_overrides(template_def, position_overrides)
        if rules_override is not None:
            # `asegurar_reglas_fijas` va DESPUÉS del reemplazo: el panel del
            # preview manda la lista entera de reglas, así que si alguien
            # borra una fija ahí, esto la vuelve a poner para esta corrida.
            # Sin eso, una regla "bloqueada" se podría saltear generando en
            # vez de guardando, que es el camino por el que más se genera.
            template_def = asegurar_reglas_fijas({**template_def, "rules": rules_override})
        try:
            pptx_bytes, missing_vars = await asyncio.wait_for(
                asyncio.to_thread(
                    render_template_to_pptx, template_def, staged.products, staged.target_format,
                    None, staged.source_pptx_bytes,  # image_overrides ya horneado
                ),
                timeout=_RENDER_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            raise RuntimeError(
                f"La generación del archivo superó el límite de {_RENDER_TIMEOUT_SECONDS}s. "
                "Probá con menos productos o revisá la plantilla."
            )
        await store_job_result(job_id, pptx_bytes)

        job = await peek_job(job_id)
        report = dict((job.validation_report if job else None) or {})
        report["missing_vars"] = missing_vars

        await _finish_job(job_id, status="done", validation_report=report, result_path=str(job_id))
        logger.info("job %s confirmado y renderizado", job_id)

    except Exception as exc:
        logger.error("job %s confirm failed: %s", job_id, exc, exc_info=True)
        await _finish_job(job_id, status="error", validation_report={"error": str(exc)})


# ---------------------------------------------------------------------------
# Helpers privados
# ---------------------------------------------------------------------------

async def _get_job(db, job_id: uuid.UUID) -> CenefaJob | None:
    result = await db.execute(select(CenefaJob).where(CenefaJob.id == job_id))
    return result.scalar_one_or_none()


async def _resolve_template_v2(db, template_id: uuid.UUID) -> tuple[dict, bytes | None]:
    result = await db.execute(
        select(CenefaTemplateV2).where(CenefaTemplateV2.id == template_id)
    )
    tmpl = result.scalar_one_or_none()
    if tmpl is None:
        raise ValueError(f"Template {template_id} no encontrado")
    # El mundo (destino) se estampa en la definición que recibe el motor.
    #
    # La columna `category` es la que manda --es la que usa el selector de
    # mundos y la que se guarda en el job-- pero el motor solo ve el JSON, y
    # al 17/09/2026 NUEVE de las 22 plantillas guardadas no lo traían adentro
    # (solo en la columna). Sin esto, "esta corrida es del mundo X" es una
    # pregunta que el motor no puede contestar para casi la mitad de las
    # plantillas, y cualquier regla por mundo sería de mentira justo donde
    # más importa: ver `pruebas.es_de_pruebas`.
    definicion = {**(tmpl.definition or {}), "category": tmpl.category}
    # El PPTX original, del Drive (la primera vez por arranque; después, de la memoria) o de la base: almacen.
    return definicion, await almacen.leer(tmpl.source_pptx)


async def _resolve_template_def(
    db,
    builtin_slug:   str | None,
    template_v2_id: uuid.UUID | None,
) -> tuple[dict, bytes | None]:
    """Resuelve la plantilla a una definición de componentes.

    Dos orígenes posibles: una plantilla guardada del equipo, o uno de los
    PPTX base que vienen con el repo (builtin), que se importa al vuelo. Los
    dos terminan en el mismo formato y el mismo motor de render.

    Devuelve también los bytes crudos del PPTX origen cuando existen: el
    render final los usa como base para preservar el diseño completo
    (fondo, master, layout y cualquier shape que el importer no haya
    capturado como componente).
    """
    if template_v2_id is not None:
        return await _resolve_template_v2(db, template_v2_id)

    if builtin_slug is None:
        raise ValueError("Debés especificar una plantilla")

    filename = _BUILTIN_FILES.get(builtin_slug)
    if not filename:
        raise ValueError(f"Plantilla predeterminada desconocida: {builtin_slug!r}")
    path = _STATIC_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {path}")
    pptx_bytes = path.read_bytes()
    template_def = await asyncio.to_thread(import_pptx, pptx_bytes, "Plantilla importada")
    return template_def, pptx_bytes


# ---------------------------------------------------------------------------
# Recuperacion al arrancar + retencion de archivos (2026-08-29, pedido de Ivan)
# ---------------------------------------------------------------------------
#
# Politica de retencion:
#   - El NUMERO de cada corrida (cuantas cenefas, cuantas correctas) queda para
#     siempre: vive en columnas propias (row_count, validation_report) que la
#     purga no toca -- es lo que suma el informe de produccion.
#   - El ARCHIVO de toda corrida, verificada o no, se borra a las
#     CENEFAS_RETENCION_HORAS horas (24). Hasta el 26/11/2026 el de una
#     verificada se guardaba para siempre: 938 corridas llegaron a ocupar
#     203 MB, con la base en 397,9 de 400 MB y las entregas sin poder subir
#     imágenes. Ivan: «ya no tiene sentido que las guardemos… que quede
#     guardado a lo sumo un día y nada más».
#   - Después de borrar, la tabla se compacta (services/espacio.py,
#     compactar): si no, Postgres guarda el lugar para sí y la base sigue
#     «llena» para el freno y para la cuota de Supabase.


async def recuperar_jobs_huerfanos(arranque: datetime) -> int:
    """Marca como error los jobs que quedaron en pending/running de un proceso
    anterior.

    Los jobs corren con BackgroundTasks DENTRO del proceso web: un redeploy de
    Render mata el proceso y el job queda en "running" para siempre, sin error
    visible en ningun lado -- el frontend pollea en silencio sin limite (caso
    real: un job en running desde el 14/08). Al arrancar, ningun task de un
    proceso anterior puede seguir vivo, asi que todo pending/running creado
    ANTES de este arranque es huerfano seguro. El filtro por fecha evita tocar
    un job nuevo creado mientras esta funcion corre en background.
    """
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            update(CenefaJob)
            .where(
                CenefaJob.status.in_(("pending", "running")),
                CenefaJob.created_at < arranque,
            )
            .values(
                status="error",
                validation_report={"error": (
                    "El servidor se reinició mientras se generaba esta cenefa. "
                    "Volvé a generarla."
                )},
                completed_at=datetime.now(timezone.utc),
                staged_data=None,
                staged_source_pptx=None,
                staged_excel_bytes=None,
            )
        )
        await db.commit()
        if result.rowcount:
            logger.warning("recuperacion: %d job(s) huerfanos marcados como error", result.rowcount)
        return result.rowcount or 0


async def purgar_archivos_vencidos(horas: int) -> tuple[int, int]:
    """Una pasada de retencion. Devuelve (archivos_purgados, previews_vencidos)."""
    corte = datetime.now(timezone.utc) - timedelta(hours=horas)
    terminadas_vencidas = (
        CenefaJob.status.in_(("done", "error")),
        # coalesce a mano: los jobs viejos no siempre tienen completed_at
        or_(CenefaJob.completed_at < corte,
            CenefaJob.completed_at.is_(None) & (CenefaJob.created_at < corte)),
    )
    async with AsyncSessionLocal() as db:
        # Los resultados que están en el Drive (solo la referencia, sin leer
        # archivos): se sacan de ahí después de vaciarlos acá.
        en_el_drive = list((await db.execute(
            select(CenefaJob.result_bytes)
            .where(*terminadas_vencidas, almacen.solo_referencias(CenefaJob.result_bytes))
        )).scalars().all())
        # 1. Corridas terminadas, verificadas o no: se va el archivo, queda
        #    el numero (y si alguien la verifico, que es lo que cuenta el informe).
        r1 = await db.execute(
            update(CenefaJob)
            .where(
                *terminadas_vencidas,
                or_(CenefaJob.result_bytes.isnot(None),
                    CenefaJob.staged_data.isnot(None),
                    CenefaJob.staged_source_pptx.isnot(None),
                    CenefaJob.staged_excel_bytes.isnot(None)),
            )
            .values(result_bytes=None, staged_data=None,
                    staged_source_pptx=None, staged_excel_bytes=None)
        )
        # 2. Previews que nadie confirmo: vencen, y su staged (que pesa varios
        #    MB por job) se libera. El numero no se pierde: nunca se genero nada.
        r2 = await db.execute(
            update(CenefaJob)
            .where(CenefaJob.status == "preview", CenefaJob.created_at < corte)
            .values(
                status="error",
                validation_report={"error": (
                    f"El preview venció sin confirmarse (más de {horas} horas)."
                )},
                completed_at=datetime.now(timezone.utc),
                staged_data=None, staged_source_pptx=None, staged_excel_bytes=None,
            )
        )
        purgados, vencidos = r1.rowcount or 0, r2.rowcount or 0
        xid = await transaccion_actual(db) if purgados or vencidos else None
        await db.commit()
    await almacen.borrar(*en_el_drive)
    if xid is not None:
        # Sin esto el lugar no vuelve: Postgres lo guarda para sí. No hace
        # fila detrás de quien esté usando la tabla (eso colgaba las pantallas
        # de cenefas): si sigue en uso, queda para la próxima purga. Nunca falla.
        await compactar_en_segundo_plano(["cenefa_jobs"], xid)
    await compactar_plantillas_si_sobra_lugar()
    return purgados, vencidos


# Lo que tiene que sobrar en la tabla de plantillas para que valga trabarla.
SOBRA_EN_PLANTILLAS = 4 * 1024 * 1024
# Lo que ocupa la tabla y lo que ocupan sus plantillas. pg_column_size lee el
# tamaño guardado sin traer el PPTX (está en TOAST): es barato.
_LUGAR_DE_LAS_PLANTILLAS = text(
    "SELECT pg_total_relation_size('cenefa_templates_v2'), "
    "       coalesce(sum(pg_column_size(source_pptx)), 0) + coalesce(sum(pg_column_size(definition)), 0) "
    "  FROM cenefa_templates_v2"
)


async def compactar_plantillas_si_sobra_lugar() -> None:
    """Compacta la tabla de plantillas si ocupa bastante más que ellas.

    Las plantillas no tienen purga, y el lugar de las que se borran Postgres
    lo guarda para sí. La 0094 (26/11/2026) borró las de Tienda Inglesa —en
    producción, 35 de 41: unos 33 MB— y compacta la tabla al publicarse, pero
    si justo había una corrida generándose (la tiene tomada mientras lee el
    Excel) no puede y la deja para la próxima: esta es la próxima, en cada
    pasada de la purga. Vale también para una plantilla borrada desde la
    pantalla. Nunca falla."""
    try:
        async with AsyncSessionLocal() as db:
            total, plantillas = (await db.execute(_LUGAR_DE_LAS_PLANTILLAS)).one()
        if total - plantillas > SOBRA_EN_PLANTILLAS:
            await compactar_en_segundo_plano(["cenefa_templates_v2"])
    except Exception as exc:
        logger.error("purga_cenefas: no se pudo revisar el lugar de las plantillas -- %s", exc)


async def run_purga_cenefas_loop() -> None:
    """Loop perpetuo, mismo patron que run_cotizacion_check_loop: una pasada
    al arrancar (asi el primer deploy ya limpia lo acumulado) y despues una
    por hora: con 24 horas de retencion, una por dia dejaba archivos hasta
    48 horas."""
    while True:
        try:
            purgados, vencidos = await purgar_archivos_vencidos(settings.CENEFAS_RETENCION_HORAS)
            if purgados or vencidos:
                logger.info("purga_cenefas: %d archivo(s) liberados, %d preview(s) vencidos",
                            purgados, vencidos)
        except Exception as exc:
            logger.error("purga_cenefas: fallo la pasada -- %s", exc, exc_info=True)
        await asyncio.sleep(3600)
