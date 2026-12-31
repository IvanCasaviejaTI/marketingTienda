"""Rutas /tools/cenefas/v2/ — API del nuevo motor de componentes."""
import base64 as _b64
import io
import json
import logging
import os
import pathlib
import re
import unicodedata
import tempfile
import uuid
from datetime import date
import zipfile

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_permission, client_ip as _client_ip
from app.core.uploads import read_limited
from app.models.audit_log import AuditLog
from app.models.cenefa_destino import CenefaDestino, CenefaDestinoBorrado
from app.core.mundos import MUNDO_POR_DEFECTO, exigir_mundo
from app.models.cenefa_job import CenefaJob
from app.models.cenefa_template_v2 import CenefaTemplateV2
from app.models.user import User
from app.services import almacen
from sqlalchemy.orm import defer
from sqlalchemy.orm.attributes import flag_modified
from starlette.background import BackgroundTask

from app.services.cenefas.capacidad import capacidad_por_componente, segmentos_por_componente
from app.services.cenefas.component_renderer import (
    _cobertura_vertical,
    _dollar_parejas,
    _variables_del_componente,
)
from app.services.cenefas.data_engine import load_products_con_headers
from app.services.cenefas.excel_valido import NoEsExcel, revisar_excel
from app.services.cenefas.revision_previa import listado_sin_convertir
from app.services.cenefas.reglas_fijas import asegurar_reglas_fijas
from app.services.cenefas.reglas_medicion import CRUDO as _REGLAS_DE_MEDICION
from app.services.cenefas.formatos_de_hoja import (
    CRUDO as _FORMATOS_DE_HOJA,
    hoja_de_definicion,
    papel_cm,
)
from app.services.cenefas.component_renderer import (
    _detect_slot_bands, como_se_imprimen, detectar_desbordes_del_lote,
    detectar_solapes_del_lote, preparar_componentes,
)
from app.services.cenefas.jobs import (
    confirm_generation_job,
    get_job_result,
    peek_job_products,
    run_generation_job,
)
from app.services.cenefas import conocimiento as saber
from app.services.cenefas import informe as informe_service
from app.services.cenefas.layout_engine import FORMATS
from app.services.cenefas.rules_engine import evaluate_rules, evaluate_segment_rules
from app.services.cenefas.validation_engine import build_summary, validate_products

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tools/cenefas/v2", tags=["cenefas-v2"])

# Los listados no traen los archivos de cada cenefa (el PPTX de origen, el Excel
# y el resultado, de a MB cada uno): solo dibujan su estado. Antes la lista de
# corridas, que la pantalla pide cada 3 s mientras se genera, los leía todos de
# la base en cada pedido (14/12/2026: lo pesado se usa y se suelta). Si algo los
# tocara igual, falla a la vista en vez de leerlos de a uno.
_SIN_ARCHIVOS = (defer(CenefaJob.staged_source_pptx, raiseload=True),
                 defer(CenefaJob.staged_excel_bytes, raiseload=True),
                 defer(CenefaJob.result_bytes, raiseload=True))

_STATIC_DIR = pathlib.Path(__file__).parent.parent.parent / "static" / "cenefa_templates"

_PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _tiene_hoja(definicion) -> bool:
    """Si la plantilla ya tiene el papel medido (lo mismo que mira asegurar_hoja antes de abrir el PPTX). Pura."""
    hoja = definicion.get("hoja") if isinstance(definicion, dict) else None
    return bool(isinstance(hoja, dict) and hoja.get("ancho_cm") and hoja.get("alto_cm"))

# Cache en memoria de las definiciones builtin (se parsean una sola vez al arrancar)
_builtin_definitions_cache: list | None = None

_BUILTIN_PPTX = {
    "a4": {
        "slug":      "a4",
        "name":      "Cenefa A4",
        "format_id": "a4",
        "file":      "Base cenefa A4 1.pptx",
    },
    "pinchos": {
        "slug":      "pinchos",
        "name":      "Pinchos",
        "format_id": "pinchos",
        "file":      "Base pinchos 1.pptx",
    },
    "black": {
        "slug":      "black",
        "name":      "Cenefas 3xA4",
        "format_id": "3xa4",
        "file":      "Bases cenefas BLACK 1.pptx",
    },
}

# ---------------------------------------------------------------------------
# Importación de PPTX
# ---------------------------------------------------------------------------

@router.post("/import-pptx")
async def import_pptx(
    file: UploadFile = File(..., description="Archivo PPTX a importar"),
    name: str = Form(default="Template importado"),
    category: str | None = Form(default=None),
    _: User = Depends(require_permission("cenefas.import")),
):
    """Parsea un PPTX y devuelve una definición v2 lista para cargar en el editor."""
    if not file.filename or not file.filename.lower().endswith(".pptx"):
        raise HTTPException(status_code=400, detail="El archivo debe ser .pptx")

    pptx_bytes = await read_limited(file, "El PPTX")

    from app.services.cenefas.pptx_importer import import_pptx as _import
    try:
        definition = _import(pptx_bytes, name=name.strip() or "Template importado", category=category)
    except Exception as exc:
        logger.warning("import_pptx error: %s", exc)
        raise HTTPException(status_code=422, detail=f"No se pudo parsear el PPTX: {exc}")

    return definition


@router.get("/builtin-definitions")
async def get_builtin_definitions(_: User = Depends(require_permission("cenefas.view"))):
    """Devuelve las definiciones v2 de los templates predeterminados.
    Las parsea una vez al primer request y cachea en memoria."""
    global _builtin_definitions_cache

    if _builtin_definitions_cache is not None:
        return _builtin_definitions_cache

    from app.services.cenefas.pptx_importer import import_pptx as _import

    result = []
    for slug, info in _BUILTIN_PPTX.items():
        path = _STATIC_DIR / info["file"]
        if not path.exists():
            logger.warning("builtin-definitions: archivo no encontrado: %s", path)
            continue
        try:
            definition = _import(path.read_bytes(), name=info["name"])
        except Exception as exc:
            logger.warning("builtin-definitions: error parseando %s: %s", slug, exc)
            continue
        result.append({
            "slug":       slug,
            "name":       info["name"],
            "format_id":  info["format_id"],
            "definition": definition,
        })

    _builtin_definitions_cache = result
    return result


# ---------------------------------------------------------------------------
# Formatos del sistema
# ---------------------------------------------------------------------------

@router.get("/formats")
async def list_formats(_: User = Depends(require_permission("cenefas.view"))):
    """Devuelve los formatos disponibles con sus dimensiones."""
    # width_cm/height_cm son la CELDA (lo que ocupa una cenefa), que es lo que
    # compute_layout escala. El PAPEL que sale de la impresora va aparte y con
    # su nombre: la pantalla mostraba "6xA4 14.85×7" al lado de un preview que
    # decía "6XA4 29.7×21 cm", dos números distintos para el mismo formato en
    # la misma pantalla. Los dos salen del archivo único.
    return [
        {
            "id":        fmt_id,
            "label":     fmt["label"],
            "width_cm":  fmt["width_cm"],
            "height_cm": fmt["height_cm"],
            "papel_cm":  {"ancho": papel_cm(fmt_id)[0], "alto": papel_cm(fmt_id)[1]},
            "slots":     fmt["slots"],
            "slot_cols": fmt.get("slot_cols", 1),
            "slot_rows": fmt.get("slot_rows", 1),
        }
        for fmt_id, fmt in FORMATS.items()
    ]


@router.get("/reglas-de-medicion")
async def get_reglas_de_medicion(_: User = Depends(require_permission("cenefas.view"))):
    """Las reglas de medicion, para que el preview mida como mide el exportador.

    Una cenefa se dibuja dos veces --acá se arma el PPTX, en el navegador se
    dibuja el preview-- y cada regla de medición estaba escrita a mano en los
    dos lados. Cuando una se tocaba y la otra no, la pantalla dejaba de mostrar
    lo que salía impreso y nadie se enteraba hasta que un cartel salía mal.

    Ahora los números viven en UN solo archivo (app/data/reglas_de_medicion.json)
    y esto es la ventanita por la que el navegador los lee: los dos despliegues
    están rooteados cada uno en su carpeta, así que el frontend no puede
    importar ese archivo -- lo pide.

    Devuelve el JSON TAL CUAL, sin rearmar nada: si acá se reformateara, la
    forma pasaría a ser un segundo lugar donde se puede desfasar.
    """
    return _REGLAS_DE_MEDICION


@router.get("/formatos-de-hoja")
async def get_formatos_de_hoja(_: User = Depends(require_permission("cenefas.view"))):
    """El tamaño de hoja, para que el preview dibuje EL PAPEL.

    Segunda ventanita del mismo patrón, y por la misma razón que la de las
    reglas de medición: el número vive en UN archivo del backend
    --app/data/formatos_de_hoja.json-- y el navegador no puede importarlo
    porque los dos despliegues están rooteados cada uno en su carpeta, así que
    lo pide.

    QUÉ ESTABA ROTO. El tamaño de hoja estaba escrito a mano en cinco tablas
    distintas, y tres de los seis formatos tenían números DIFERENTES según a
    cuál se le preguntara, porque unas decían el PAPEL que sale de la
    impresora y otras la CELDA que ocupa una cenefa adentro de él, y las dos
    cosas se llamaban igual ("3xa4"). Encima el preview tomaba una sexta
    decisión al dibujar: agrandaba la hoja hasta que entrara el contenido, así
    que un cuadro fuera del papel se veía adentro en pantalla y salía cortado
    de la impresora (Ivan, 18/09/2026, una 3xA4 SOLO X 25). Ahora las dos
    medidas viven acá, separadas por nombre y con la orientación de cada
    formato escrita (Ivan, 22/09/2026), y el papel de una plantilla IMPORTADA
    no sale ni de esta tabla: sale del PPTX original, guardado en
    definition.hoja al importar.

    Devuelve el JSON TAL CUAL, sin rearmar nada, por el mismo motivo que el
    otro: si acá se reformateara, la forma sería un segundo lugar donde los
    dos lados se pueden desfasar.
    """
    return _FORMATOS_DE_HOJA


class _SlotBandsRequest(BaseModel):
    components: list[dict]


class _CapacidadRequest(BaseModel):
    components: list[dict]


@router.post("/capacidad")
async def calcular_capacidad(
    payload: _CapacidadRequest,
    _: User = Depends(require_permission("cenefas.view")),
):
    """Cuantas "X" entra en cada cuadro rellenable, a su caja y su cuerpo.

    Lo usa el preview para mostrar el cartel LLENO en vez del primer producto
    del Excel: asi se ve de entrada cuanto texto soporta cada cuadro, y
    aparecen tambien las variables que ese producto no trae (el caso tipico
    es el decimal, que si el primer precio es redondo no se ve nunca).

    Se calcula con la misma tabla de metricas de fuente que usa el render
    final, asi que lo que se ve en pantalla es la misma cuenta que despues
    decide el achique al exportar.

    Devuelve DOS claves:

      "capacidad": {id: str}        el relleno del cuadro entero, como siempre.
      "segmentos": {id: [str, ...]} un relleno POR SEGMENTO, en el orden de
                                    component.segments, y solo para los cuadros
                                    de 2 o mas segmentos.

    `segmentos` se agrego el 18/09/2026 por la plantilla de Alemania, que mete
    moneda + precio + decimal en un solo cuadro: con un unico string el decimal
    nunca se dibujaba con su cuerpo y no habia forma de verlo ni de acomodarlo.
    `capacidad` queda igual a proposito -- los cuadros de una sola variable son
    la mayoria y el front los sigue leyendo de ahi.
    """
    definition = {"components": payload.components}
    return {
        "capacidad": capacidad_por_componente(definition),
        "segmentos": segmentos_por_componente(definition),
    }


class _RelacionesRequest(BaseModel):
    components: list[dict]


@router.post("/detectar-relaciones")
async def detectar_relaciones(
    payload: _RelacionesRequest,
    _: User = Depends(require_permission("cenefas.view")),
):
    """PROPONE con qué cuadro se podría relacionar cada "$" suelto.

    Solo propone: no guarda nada ni cambia la plantilla. La relación queda
    declarada cuando la persona la confirma en el editor, y a partir de ahi
    el render usa esa y deja de adivinar (ver _CAMPO_RELACION en
    component_renderer).

    Se devuelve la confianza de cada propuesta -- cuanto del alto del "$"
    cae dentro del cuadro propuesto -- para poder mostrar primero las
    seguras y marcar las dudosas.
    """
    comps = payload.components
    por_uuid = {c.get("id"): c for c in comps if c.get("id")}
    sugerencias = []
    parejas = _dollar_parejas(comps)
    # _dollar_parejas indexa por precio; se da vuelta para responder por "$"
    for precio_pyid, bounds_dollar in parejas.items():
        precio = next((c for c in comps if id(c) == precio_pyid), None)
        if precio is None:
            continue
        fijo = next(
            (c for c in comps
             if (c.get("computed_bounds") or c.get("base_bounds")) == bounds_dollar
             and not _variables_del_componente(c)),
            None,
        )
        if fijo is None or fijo.get("vinculado_a"):
            continue
        cobertura = _cobertura_vertical(
            bounds_dollar,
            precio.get("computed_bounds") or precio.get("base_bounds") or {},
        )
        sugerencias.append({
            "desde": fijo.get("id"),
            "desde_nombre": fijo.get("name") or fijo.get("static_value"),
            "hacia": precio.get("id"),
            "hacia_nombre": precio.get("name"),
            "confianza": round(cobertura, 3),
        })
    sugerencias.sort(key=lambda x: -x["confianza"])
    ya = [
        {"desde": c.get("id"), "desde_nombre": c.get("name") or c.get("static_value"),
         "hacia": c.get("vinculado_a"),
         "hacia_nombre": (por_uuid.get(c.get("vinculado_a")) or {}).get("name")}
        for c in comps if c.get("vinculado_a")
    ]
    return {"sugerencias": sugerencias, "ya_declaradas": ya}


@router.post("/slot-bands")
async def detect_slot_bands(
    payload: _SlotBandsRequest,
    _: User = Depends(require_permission("cenefas.view")),
):
    """Agrupa los componentes de una plantilla multi-banda (3xA4/6xA4/A5/
    pinchos) en bandas -- una por cenefa de la hoja -- para que el editor
    standalone pueda vincular edición entre bandas (mover/achicar/agrandar
    una variable en una banda replica el cambio en las demás), igual que ya
    hace PreviewStep con job.slot_bands.

    Reusa `_detect_slot_bands` tal cual -- es la misma lógica ya probada en
    generación (jobs.py), no se reimplementa nada acá ni en el frontend."""
    bands = _detect_slot_bands(payload.components)
    return {
        "slot_bands": [[c["id"] for c in band] for band in bands] if bands else None,
    }


# ---------------------------------------------------------------------------
# CRUD de templates v2
# ---------------------------------------------------------------------------

@router.get("/templates")
async def list_templates(
    category: str | None = Query(default=None),
    _: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    query = select(CenefaTemplateV2).order_by(CenefaTemplateV2.created_at.desc())
    if category is not None:
        query = query.where(CenefaTemplateV2.category == category)
    result = await db.execute(query)
    templates = result.scalars().all()
    return [
        {
            "id":         str(t.id),
            "name":       t.name,
            "formats":    t.formats,
            "category":   t.category,
            "is_builtin": t.is_builtin,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        }
        for t in templates
    ]


@router.post("/templates", status_code=status.HTTP_201_CREATED)
async def create_template(
    payload: dict,
    current_user: User = Depends(require_permission("cenefas.edit")),
    db: AsyncSession = Depends(get_db),
):
    _validate_template_payload(payload)
    # Las reglas que el sistema garantiza se ponen acá, no en el navegador:
    # una plantilla guardada NUNCA queda sin ellas, venga de donde venga el
    # payload (editor, import, o un POST a mano). Ver reglas_fijas.py.
    # El mundo queda guardado adentro de la definición: el estándar por
    # formato depende de él, y el camino de los jobs lo recalcula a partir de
    # la definición guardada (ver estandar_por_formato.mundo_de).
    if payload.get("category"):
        payload = {**payload, "category": payload["category"]}
    payload = asegurar_reglas_fijas(payload, categoria=payload.get("category"))

    # source_pptx_b64: bytes del PPTX original en base64 (si el template vino
    # de importar un archivo, no de armarlo desde cero en el editor) — se
    # guarda aparte, no adentro del JSONB, para que el render final pueda
    # preservar el diseño (ver component_renderer.render_template_to_pptx).
    source_pptx_b64 = payload.pop("source_pptx_b64", None)
    source_pptx = None
    if source_pptx_b64:
        try:
            source_pptx = _b64.b64decode(source_pptx_b64)
        except Exception:
            source_pptx = None
    if source_pptx:
        # Al Drive; la columna guarda dónde está (o el PPTX, si el Drive no anda): almacen, 31/12/2026.
        source_pptx = await almacen.guardar(
            almacen.CENEFAS_PLANTILLAS, f"{payload['name'].strip()}.pptx", source_pptx, _PPTX)

    tmpl = CenefaTemplateV2(
        created_by=current_user.id,
        name=payload["name"].strip(),
        definition=payload,
        formats=payload.get("formats", []),
        category=payload.get("category"),
        source_pptx=source_pptx,
    )
    db.add(tmpl)
    await db.flush()
    await db.refresh(tmpl)
    return {"id": str(tmpl.id), "name": tmpl.name, "created_at": tmpl.created_at.isoformat()}


@router.get("/templates/{template_id}")
async def get_template(
    template_id: uuid.UUID,
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    tmpl = await _get_template_o_404(template_id, db)
    # EL PAPEL, PARA LAS PLANTILLAS DE ANTES. Hasta el 22/09/2026 el tamaño de
    # la hoja se leía del PPTX al importar y se tiraba, así que ninguna de las
    # plantillas cargadas lo tiene guardado. El número es recuperable exacto
    # --el PPTX original está entero en `source_pptx`-- y se recupera acá, la
    # primera vez que alguien abre la plantilla, para que nadie dependa de
    # acordarse de correr un script. Después de eso ya está en la definición y
    # esto no vuelve a hacer nada.
    #
    # Se hace en la LECTURA y no en un arranque porque el preview dibuja con
    # lo que devuelve esta ruta: si la plantilla llegara sin hoja, el preview
    # caería al papel del formato declarado -- y justo las 4 apaisadas tienen
    # el formato mal detectado, así que dibujaría media hoja.
    #
    # El PPTX se trae (del Drive o de la base: almacen) solo si a la plantilla
    # le falta la hoja: abrir una plantilla que ya la tiene no lo baja.
    from app.services.cenefas.pptx_importer import asegurar_hoja
    if tmpl.source_pptx and not _tiene_hoja(tmpl.definition):
        try:
            pptx = await almacen.leer(tmpl.source_pptx)
        except almacen.ArchivoNoDisponible:
            pptx = None  # la próxima vez que alguien la abra
        if asegurar_hoja(tmpl.definition, pptx):
            flag_modified(tmpl, "definition")
            await db.flush()
    return {
        "id":         str(tmpl.id),
        "name":       tmpl.name,
        "formats":    tmpl.formats,
        "category":   tmpl.category,
        "is_builtin": tmpl.is_builtin,
        "definition": tmpl.definition,
        "created_at": tmpl.created_at.isoformat() if tmpl.created_at else None,
        "updated_at": tmpl.updated_at.isoformat() if tmpl.updated_at else None,
    }


@router.get("/templates/{template_id}/pptx")
async def download_template_pptx(
    template_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """El PPTX original con el que se importó la plantilla, con sus
    <<placeholders>>: es el archivo que hay que editar para tocar el diseño y
    volver a importar.

    Hasta el 06/10/2026 estaba guardado entero en `source_pptx` (el render lo
    usa de base) pero no había forma de bajarlo: el único PPTX a mano era el
    del diseñador, con "xxx" en vez de variables (Ivan: "descargame la
    plantilla con variables de la 3xA4"). Una plantilla armada en el editor
    no tiene archivo: 404 con el motivo.
    """
    tmpl = await _get_template_o_404(template_id, db)
    if not tmpl.source_pptx:
        raise HTTPException(
            status_code=404,
            detail="Esta plantilla no tiene PPTX original guardado: se armó en el editor, no vino de un archivo",
        )
    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.template.download", resource="cenefa_template_v2",
        resource_id=str(template_id), ip_address=_client_ip(request),
    ))
    nombre = re.sub(r"[^A-Za-z0-9 _.-]+", "_", tmpl.name or "").strip(" ._") or "plantilla"
    return Response(
        content=await almacen.leer_para_servir(tmpl.source_pptx),
        media_type=_PPTX,
        headers={"Content-Disposition": f'attachment; filename="{nombre}.pptx"'},
    )


@router.put("/templates/{template_id}")
async def update_template(
    template_id: uuid.UUID,
    payload: dict,
    current_user: User = Depends(require_permission("cenefas.edit")),
    db: AsyncSession = Depends(get_db),
):
    tmpl = await _get_template_o_404(template_id, db)
    if tmpl.is_builtin:
        raise HTTPException(status_code=403, detail="No se pueden modificar templates del sistema")

    _validate_template_payload(payload)
    # Idem create_template: borrar una regla fija desde la UI y guardar no la
    # borra, vuelve acá mismo. Es lo que la hace fija. El mundo sale del
    # payload si lo trae y si no de la fila, y se deja adentro de la
    # definición (ver create_template); `cambia_categoria` conserva la regla
    # de más abajo: la fila solo cambia de mundo si el payload lo pidió.
    cambia_categoria = "category" in payload
    mundo = payload.get("category") if cambia_categoria else tmpl.category
    payload = asegurar_reglas_fijas({**payload, "category": mundo}, categoria=mundo)

    # source_pptx_b64 opcional: mismo criterio que create_template (ver línea
    # ~183) — se popea del payload ANTES de guardarlo como definition, para
    # no duplicar el base64 del pptx dentro del JSONB. Permite "Reemplazar"
    # el diseño de una plantilla ya guardada sin perder su identidad
    # (id/name/formats/category quedan a criterio del caller).
    source_pptx_b64 = payload.pop("source_pptx_b64", None)
    reemplazado = None
    if source_pptx_b64:
        try:
            nuevo = _b64.b64decode(source_pptx_b64)
        except Exception:
            nuevo = None
        if nuevo:
            # Al Drive (almacen); el de antes se saca de ahí cuando quede guardado el nuevo.
            reemplazado = tmpl.source_pptx
            tmpl.source_pptx = await almacen.guardar(
                almacen.CENEFAS_PLANTILLAS, f"{payload['name'].strip()}.pptx", nuevo, _PPTX)

    tmpl.name       = payload["name"].strip()
    tmpl.definition = payload
    tmpl.formats    = payload.get("formats", tmpl.formats)
    if cambia_categoria:
        tmpl.category = payload.get("category")
    respuesta = {"id": str(tmpl.id), "name": tmpl.name}
    if almacen.es_referencia(reemplazado):
        await db.commit()
        await almacen.borrar(reemplazado)
    return respuesta


@router.patch("/templates/{template_id}/rename")
async def rename_template(
    template_id: uuid.UUID,
    payload: dict,
    current_user: User = Depends(require_permission("cenefas.edit")),
    db: AsyncSession = Depends(get_db),
):
    tmpl = await _get_template_o_404(template_id, db)
    if tmpl.is_builtin:
        raise HTTPException(status_code=403, detail="No se pueden modificar templates del sistema")
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="El nombre no puede estar vacío")
    tmpl.name = name
    return {"id": str(tmpl.id), "name": tmpl.name}


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: uuid.UUID,
    current_user: User = Depends(require_permission("cenefas.delete")),
    db: AsyncSession = Depends(get_db),
):
    tmpl = await _get_template_o_404(template_id, db)
    if tmpl.is_builtin:
        raise HTTPException(status_code=403, detail="No se pueden eliminar templates del sistema")
    # AsyncSession.delete() es una corrutina (a diferencia de Session.delete()
    # en la API sync) -- sin el await acá, la llamada crea un objeto
    # corrutina que nunca corre: el delete nunca se registra en la unit-of-
    # work, el commit del get_db() de abajo no tiene nada pendiente que
    # confirmar, y el endpoint devuelve 204 sin haber borrado la fila.
    en_el_drive = tmpl.source_pptx if almacen.es_referencia(tmpl.source_pptx) else None
    await db.delete(tmpl)
    if en_el_drive is not None:
        # Del Drive, recién con la fila borrada (almacen).
        await db.commit()
        await almacen.borrar(en_el_drive)


# ---------------------------------------------------------------------------
# Validación de CSV contra template
# ---------------------------------------------------------------------------

@router.post("/validate")
async def validate_csv(
    excel: UploadFile = File(..., description="Archivo Excel o CSV"),
    template_id: uuid.UUID = Form(...),
    vigencia: str = Form(default=""),
    legales: str = Form(default=""),
    usar_legales: bool = Form(default=False),
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Valida el CSV contra un template v2 sin generar el PPTX.

    Devuelve:
    - total de filas parseadas
    - variables requeridas faltantes en el CSV
    - resumen por regla: cuántas filas activan cada regla
    """
    tmpl = await _get_template_o_404(template_id, db)
    definition = tmpl.definition

    excel_bytes = await read_limited(excel, "El Excel")
    try:
        products, headers = load_products_con_headers(excel_bytes, vigencia, legales, usar_legales)
    except NoEsExcel as e:
        raise HTTPException(status_code=400, detail=str(e))
    except KeyError as e:
        raise HTTPException(status_code=400, detail=f"Columna requerida faltante en el Excel: {e}")
    except Exception as e:
        logger.error("validate_csv parse error: %s", e, exc_info=True)
        raise HTTPException(status_code=400, detail=f"Error al parsear el archivo: {e}")
    # El listado de gestión subido directo (24/11/2026): qué hacer, antes de seguir.
    sin_convertir = listado_sin_convertir(headers, products)
    if sin_convertir:
        raise HTTPException(status_code=422, detail=sin_convertir)

    rules       = definition.get("rules", [])
    variables   = {v["name"]: v for v in definition.get("variables", [])}
    rule_names  = {r["id"]: r.get("name", r["id"]) for r in rules if "id" in r}

    # Verificar variables requeridas contra columnas disponibles del primer producto
    missing_required: list[str] = []
    if products:
        sample = products[0]
        for var_name, var_def in variables.items():
            if var_def.get("required") and var_name not in sample:
                missing_required.append(var_name)

    # Contar activaciones por regla
    rule_hits: dict[str, int] = {r["id"]: 0 for r in rules if "id" in r}
    for product in products:
        visibility = evaluate_rules(rules, product)
        # Las reglas de segmento se resuelven aparte: sin esto, una regla que
        # oculta un pedazo del texto no aparecía nunca como activada (el
        # cuadro no está en `visibility`, así que se leía como visible).
        seg_visibility = evaluate_segment_rules(rules, product)
        for rule in rules:
            if "id" not in rule:
                continue
            action = rule.get("action", {}).get("type", "show")
            comp_id = rule.get("target_component_id", "")
            seg_idx = rule.get("target_segment_index")
            is_visible = (
                visibility.get(comp_id, True) if seg_idx is None
                else seg_visibility.get(comp_id, {}).get(seg_idx, True)
            )
            if (action == "show" and is_visible) or (action == "hide" and not is_visible):
                rule_hits[rule["id"]] += 1

    return {
        "total_rows":       len(products),
        "missing_required": missing_required,
        "rule_summary": [
            {
                "rule_id":   rule_id,
                "rule_name": rule_names.get(rule_id, rule_id),
                "hits":      hits,
                "pct":       round(hits / len(products) * 100, 1) if products else 0,
            }
            for rule_id, hits in rule_hits.items()
        ],
        "status": "error" if missing_required else "ok",
    }


# ---------------------------------------------------------------------------
# Helpers privados
# ---------------------------------------------------------------------------

async def _get_template_o_404(
    template_id: uuid.UUID,
    db: AsyncSession,
) -> CenefaTemplateV2:
    result = await db.execute(
        select(CenefaTemplateV2).where(CenefaTemplateV2.id == template_id)
    )
    tmpl = result.scalar_one_or_none()
    if not tmpl:
        raise HTTPException(status_code=404, detail="Template no encontrado")
    # NO se chequea quién la creó. Hasta el 18/09/2026 una plantilla solo la
    # podía modificar su autor (o un superusuario), y eso frenaba el trabajo
    # real: las cenefas las arma el equipo entre varios, y el "dueño" terminaba
    # siendo quien apretó subir primero. Valentina no podía guardar cambios en
    # "3xA4 SOLO X 25" porque la había creado Ivan, y recibía un 403 sin
    # explicación en la pantalla. Decisión de Ivan: las plantillas son de la
    # empresa, no de quien las subió.
    #
    # El control no desaparece, se mueve a donde corresponde: cada endpoint pide
    # su propio permiso --`cenefas.edit` para guardar y renombrar,
    # `cenefas.delete` para borrar-- y ahí se decide quién puede qué. Lo único
    # que sigue protegido acá abajo es `is_builtin`, que son las del sistema.
    return tmpl


def _validate_template_payload(payload: dict) -> None:
    required_keys = {"name", "components", "variables", "rules"}
    missing = required_keys - set(payload.keys())
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Campos requeridos faltantes en el template: {sorted(missing)}",
        )
    if not payload.get("name", "").strip():
        raise HTTPException(status_code=422, detail="El campo 'name' no puede estar vacío")


# ---------------------------------------------------------------------------
# Jobs de generación
# ---------------------------------------------------------------------------

def _frenar_si_no_es_excel(datos: bytes, nombre: str | None) -> None:
    """400 con el nombre del archivo si no se puede abrir como Excel (H-203)."""
    try:
        revisar_excel(datos, nombre)
    except NoEsExcel as e:
        raise HTTPException(status_code=400, detail=str(e))


def _parse_image_overrides(image_overrides_json: str) -> dict | None:
    """{variable: "ext:base64"} -> {variable: (bytes, ext)}.

    Un JSON roto no rompe la generación: se ignora y la cenefa sale sin la
    imagen, que es preferible a perder el trabajo entero por una cocarda.
    """
    try:
        crudo = json.loads(image_overrides_json or "{}")
        parsed: dict[str, tuple[bytes, str]] = {}
        for var_name, encoded in crudo.items():
            if ":" in encoded:
                ext, b64_data = encoded.split(":", 1)
                parsed[var_name] = (_b64.b64decode(b64_data), ext.lower())
        return parsed or None
    except Exception:
        return None


@router.post("/jobs", status_code=status.HTTP_202_ACCEPTED)
async def create_job(
    background_tasks: BackgroundTasks,
    request: Request,
    excel: UploadFile = File(..., description="Archivo Excel con hoja 'Cenefas'"),
    format_id: str | None = Form(
        default=None,
        description="Formato destino: a4 | a3 | 3xa4 | pinchos | a5 | 6xa4. "
                    "Si se omite, se usa el master_format detectado de la plantilla.",
    ),
    export_type: str = Form(default="pptx", description="Tipo de salida: pptx"),
    builtin_slug: str | None = Form(None, description="Slug de una plantilla base del repo"),
    template_id: uuid.UUID | None = Form(None, description="UUID de la plantilla del equipo"),
    template_upload: UploadFile | None = File(None, description="PPTX subido al vuelo, sin guardar como plantilla"),
    vigencia: str = Form(default=""),
    legales: str = Form(default="", description="Texto de legales -- solo se usa si usar_legales=true"),
    usar_legales: bool = Form(default=False, description="Habilita sustituir la variable legales"),
    image_overrides_json: str = Form(
        default="{}",
        description='JSON {variable_name: "ext:base64"} con imágenes a inyectar en componentes de imagen',
    ),
    current_user: User = Depends(require_permission("cenefas.generate")),
    db: AsyncSession = Depends(get_db),
):
    """Inicia un job de generación async.

    Acepta una plantilla del equipo, una plantilla base del repo o un PPTX
    subido al vuelo. Los tres caminos terminan en el mismo motor."""
    if format_id is not None and format_id not in FORMATS:
        raise HTTPException(status_code=400, detail=f"Formato inválido. Disponibles: {list(FORMATS)}")
    if not builtin_slug and not template_id and not template_upload:
        raise HTTPException(
            status_code=400,
            detail="Debés especificar una plantilla (template_id, builtin_slug o template_upload)",
        )
    if not excel.filename or not excel.filename.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(status_code=400, detail="El Excel debe ser .xlsx o .xlsm")

    excel_bytes = await read_limited(excel, "El Excel")
    _frenar_si_no_es_excel(excel_bytes, excel.filename)
    template_upload_bytes = await read_limited(template_upload, "El PPTX") if template_upload else None

    image_overrides = _parse_image_overrides(image_overrides_json)

    # Plantilla y mundo quedan grabados en el job. Este camino no los guardaba,
    # y por eso las corridas de junio al 23/08 figuran como "(sin registrar)"
    # en el informe de produccion: el dato existia en el request y se perdia.
    # Con builtin_slug o template_upload no hay plantilla del equipo de donde
    # sacar el mundo, asi que ahi quedan en NULL igual que antes.
    tmpl_nombre: str | None = None
    tmpl_categoria: str | None = None
    if template_id is not None:
        tmpl = (await db.execute(
            select(CenefaTemplateV2).where(CenefaTemplateV2.id == template_id)
        )).scalar_one_or_none()
        if tmpl is None:
            raise HTTPException(status_code=404, detail=f"Plantilla {template_id} no encontrada")
        tmpl_nombre, tmpl_categoria = tmpl.name, tmpl.category

    job = CenefaJob(
        created_by=current_user.id,
        status="pending",
        format=format_id or "",  # se resuelve en run_generation_job si viene vacío
        export_type=export_type,
        excel_nombre=excel.filename,
        template_id=template_id,
        template_nombre=tmpl_nombre,
        categoria=tmpl_categoria,
    )
    db.add(job)
    await db.flush()
    await db.refresh(job)
    job_id = job.id
    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.job.create", resource="cenefa_job", resource_id=str(job_id),
        details={"format": format_id, "export_type": export_type}, ip_address=_client_ip(request),
    ))
    # Commit explícito acá: BackgroundTasks corre en un momento del ciclo de
    # request/response que no está garantizado a ser posterior al commit
    # automático de la dependencia get_db — sin esto, run_generation_job
    # puede abrir su propia sesión y no encontrar todavía esta fila, y el
    # job queda colgado en "pending" para siempre (get_job hace return sin
    # tocar el status). El AuditLog viaja en el mismo commit.
    await db.commit()

    background_tasks.add_task(
        run_generation_job,
        job_id=job_id,
        excel_bytes=excel_bytes,
        builtin_slug=builtin_slug,
        template_v2_id=template_id,
        template_upload_bytes=template_upload_bytes,
        target_format=format_id,
        vigencia=vigencia,
        legales=legales,
        usar_legales=usar_legales,
        image_overrides=image_overrides,
    )

    return {"job_id": str(job_id), "status": "pending", "format": format_id}


@router.post("/jobs/{job_id}/confirm", status_code=status.HTTP_202_ACCEPTED)
async def confirm_job(
    job_id: uuid.UUID,
    payload: dict,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_permission("cenefas.generate")),
    db: AsyncSession = Depends(get_db),
):
    """Confirma el preview (con los componentes eventualmente reposicionados
    por el usuario) y dispara la generación final del PPTX.

    payload: {"components": [{"id": "...", "base_bounds": {"x","y","width","height"}}],
    "rules": [...]} — solo hace falta mandar los componentes que se
    movieron, el resto conserva su posición original. "rules", si viene,
    reemplaza la lista de reglas de visibilidad completa (ver
    confirm_generation_job) -- lo manda LotePreviewStep/PreviewStep cuando
    se agrega o borra una regla revisando el job."""
    job = await _get_job(job_id, current_user, db)
    estado_leido = job.status

    position_overrides = payload.get("components") or []
    rules_override = payload.get("rules")

    # Marcarlo "running" ya mismo (no al empezar el background task) y EN LA
    # BASE, de una: UPDATE ... WHERE status='preview'. Leer el estado y después
    # escribirlo dejaba pasar dos POST /confirm casi juntos (doble clic con la
    # red lenta): los dos veían "preview", los dos encolaban el render y el
    # segundo, sin preview que tomar, dejaba la corrida en error y sin archivo
    # (H-204, 29/12/2026). Con el UPDATE, Postgres bloquea la fila: el segundo
    # espera al primero y ya no la encuentra en "preview".
    tomada = (await db.execute(
        update(CenefaJob)
        .where(CenefaJob.id == job_id, CenefaJob.status == "preview")
        .values(status="running")
        .returning(CenefaJob.id)
    )).scalar_one_or_none()
    await db.commit()
    if tomada is None:
        # Si se leyó en "preview" y no se pudo tomar, otro pedido la acaba de
        # tomar: ya está generándose.
        actual = "running" if estado_leido == "preview" else estado_leido
        raise HTTPException(
            status_code=409,
            detail=f"El job no está en estado 'preview' (estado actual: {actual})",
        )

    background_tasks.add_task(
        confirm_generation_job,
        job_id=job_id,
        position_overrides=position_overrides,
        rules_override=rules_override,
    )

    return {"job_id": str(job_id), "status": "running"}


# ---------------------------------------------------------------------------
# Lo que sabe Lucía (el conocimiento aprobado de cenefas)
# ---------------------------------------------------------------------------

class DecidirConocimiento(BaseModel):
    # activo = aprobado y entra a lo que sabe Lucía
    # descartado = rechazado, y no vuelve a proponerse
    # archivado = fue cierto pero ya no aplica
    estado: str
    # Permite corregir el texto al aprobarlo, en vez de rechazar y reescribir.
    contenido: str | None = None


@router.get("/conocimiento")
async def listar_conocimiento(
    estado: str | None = Query(None, description="propuesto | activo | descartado | archivado"),
    tipo: str | None = Query(None),
    _: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Lo que Lucía aprendio de como se usa el modulo.

    Nada de esto esta activo hasta que una persona lo aprueba: lo `propuesto`
    es lo que el sistema noto y todavia no miro nadie.
    """
    items = await saber.listar(db, estado=estado, tipo=tipo)
    return [
        {
            "id":          str(i.id),
            "tipo":        i.tipo,
            "contenido":   i.contenido,
            "detalle":     i.detalle or {},
            "origen":      i.origen,
            "estado":      i.estado,
            "veces_visto": i.veces_visto,
            "visto_at":    i.visto_at.isoformat() if i.visto_at else None,
            "decidido_at": i.decidido_at.isoformat() if i.decidido_at else None,
        }
        for i in items
    ]


@router.patch("/conocimiento/{item_id}")
async def decidir_conocimiento(
    item_id: uuid.UUID,
    payload: DecidirConocimiento,
    request: Request,
    current_user: User = Depends(require_permission("cenefas.edit")),
    db: AsyncSession = Depends(get_db),
):
    """Aprueba, descarta o archiva algo que Lucía aprendio.

    Aprobar hace que entre a lo que sabe Lucía (su chat de cenefas). Descartar es definitivo en
    el sentido de que no vuelve a proponerse solo, aunque se siga contando
    cuantas veces reaparece.
    """
    try:
        item = await saber.decidir(db, item_id, payload.estado, current_user.id, payload.contenido)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if item is None:
        raise HTTPException(status_code=404, detail="No encontre eso")
    db.add(AuditLog(
        user_id=current_user.id, action=f"cenefas.conocimiento.{payload.estado}",
        resource="cenefa_conocimiento", resource_id=str(item_id),
        details={"contenido": item.contenido[:200]}, ip_address=_client_ip(request),
    ))
    await db.commit()
    return {"id": str(item.id), "estado": item.estado, "contenido": item.contenido}


# ---------------------------------------------------------------------------
# Informe de produccion
# ---------------------------------------------------------------------------

@router.get("/informe")
async def informe(
    desde: date | None = Query(None, description="Incluye desde esta fecha (YYYY-MM-DD)"),
    hasta: date | None = Query(None, description="Incluye hasta esta fecha, inclusive"),
    template: str | None = Query(None, description="Filtra por nombre de plantilla"),
    costo: float = Query(informe_service.COSTO_POR_CENEFA, ge=0,
                         description="Costo por cenefa disenada, en pesos"),
    detalle: bool = Query(True, description="Incluye la lista corrida por corrida"),
    _: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Cuantas cenefas se hicieron, cuantas salieron correctas y cuanto vale.

    Solo cuenta las corridas confirmadas (status "done"): una en "preview" es
    una previsualizacion que nadie confirmo, y una en "error" no produjo nada.
    Cada corrida cuenta por separado aunque sea el mismo listado reprocesado
    -- es trabajo pedido a la herramienta y se paga igual.
    """
    data = await informe_service.resumen(db, desde, hasta, template, costo)
    data["plantillas"] = await informe_service.plantillas_del_historial(db)
    if detalle:
        filas = await informe_service.detalle(db, desde, hasta, template, costo, limite=100000)
        # La lista plana se recorta; el agrupado por listado sale de todas,
        # que es justamente lo que hace util ver los intentos.
        data["detalle"] = filas[:500]
        data["intentos"] = informe_service.agrupar_intentos(filas)
    return data


class VerificarRequest(BaseModel):
    verificado: bool


@router.patch("/informe/{job_id}/verificar")
async def verificar_corrida(
    job_id: uuid.UUID,
    payload: VerificarRequest,
    request: Request,
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Marca (o desmarca) una corrida como revisada y correcta por una persona.

    La validacion automatica dice si la cenefa se pudo armar, no si quedo
    bien: eso solo lo sabe alguien que abrio el PPTX. Queda registrado quien
    y cuando, para que el informe pueda separar "el motor no encontro
    problemas" de "una persona lo miro y esta bien".
    """
    # _get_job y no db.get: sin el chequeo de pertenencia, cualquiera con
    # cenefas.view podia verificar o DESverificar una corrida ajena -- y los
    # ids se los servia el propio listado. Desverificar no es cosmetico:
    # baja "verificadas" en el informe (el archivo ya no depende de esto:
    # desde el 26/11/2026 el de toda corrida se borra a las 24 horas). Del
    # otro lado, verificar corridas ajenas infla "verificadas" en el
    # informe, que es la cifra que se factura.
    job = await _get_job(job_id, current_user, db)
    if job.status != "done":
        raise HTTPException(
            status_code=409,
            detail=f"Solo se puede verificar una corrida terminada (estado: {job.status})",
        )

    job.verificado = payload.verificado
    job.verificado_por = current_user.id if payload.verificado else None
    job.verificado_at = func.now() if payload.verificado else None
    db.add(AuditLog(
        user_id=current_user.id,
        action="cenefas.corrida.verificar" if payload.verificado else "cenefas.corrida.desverificar",
        resource="cenefa_job", resource_id=str(job_id),
        details={"cenefas": job.row_count}, ip_address=_client_ip(request),
    ))
    await db.commit()
    await db.refresh(job)
    return {
        "id": str(job.id),
        "verificado": job.verificado,
        "verificado_at": job.verificado_at.isoformat() if job.verificado_at else None,
    }


@router.get("/informe/export")
async def informe_export(
    desde: date | None = Query(None),
    hasta: date | None = Query(None),
    template: str | None = Query(None),
    costo: float = Query(informe_service.COSTO_POR_CENEFA, ge=0),
    _: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """El mismo informe en Excel: una hoja de resumen y otra con el detalle."""
    resumen = await informe_service.resumen(db, desde, hasta, template, costo)
    filas = await informe_service.detalle(db, desde, hasta, template, costo, limite=100000)
    xlsx = informe_service.a_excel(resumen, filas)
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="informe_cenefas.xlsx"'},
    )


@router.get("/informe/export/pdf")
async def informe_export_pdf(
    desde: date | None = Query(None),
    hasta: date | None = Query(None),
    template: str | None = Query(None),
    costo: float = Query(informe_service.COSTO_POR_CENEFA, ge=0),
    _: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """El informe como PDF, pensado para mandarse como reporte semanal: lo
    real adelante y el respaldo detras. El Excel queda para auditar corrida
    por corrida; esto es lo que se presenta."""
    resumen = await informe_service.resumen(db, desde, hasta, template, costo)
    pdf = informe_service.a_pdf(resumen)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="informe_semanal_cenefas.pdf"'},
    )


@router.get("/jobs")
async def list_jobs(
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Lista los últimos 20 jobs: los de todos para un superusuario (la
    pantalla del Historial es suya), los propios para cualquier otro.

    Antes una cuenta común con cenefas.view leía por API las corridas de todos
    --nombres de Excel y de plantilla-- aunque el detalle de las ajenas le diera
    403 (mapa de pruebas, cenefas.corridas): el mismo criterio que _get_job."""
    consulta = select(CenefaJob).options(*_SIN_ARCHIVOS)
    if not current_user.is_superuser:
        consulta = consulta.where(CenefaJob.created_by == current_user.id)
    result = await db.execute(consulta.order_by(CenefaJob.created_at.desc()).limit(20))
    jobs = result.scalars().all()
    # include_preview=False, por lo mismo que el listado de un lote (ver el
    # docstring de _job_to_dict): con el preview puesto, esta lista lee de
    # Postgres el PPTX de origen de CADA job en estado "preview" -- 1,7 MB y
    # ~15s medidos con 13 previews -- y la pantalla de jobs la pollea cada 3s
    # mientras hay una corrida activa, compitiendo con los workers que están
    # generando. Además mandaba template_def y preview_products (descripción,
    # SKU y precios del Excel) de jobs ajenos a cualquiera con cenefas.view,
    # justo lo que _get_job se ocupa de impedir en el detalle. La lista dibuja
    # id/status/format/row_count/error_count/created_at y lo de
    # _para_el_historial.
    return [{**await _job_to_dict(j, include_preview=False), **_para_el_historial(j, current_user)}
            for j in jobs]


def _para_el_historial(job: CenefaJob, current_user: User) -> dict:
    """Lo que el Historial necesita además del estado (H-202, 29/12/2026).

    Una corrida en «Error» decía «Problemas 0» y nada más: ni qué Excel era ni
    por qué falló. Y una «Esperando confirmación» no se podía retomar: el lote
    vivía solo en la pantalla que lo había creado. Con el motivo, los nombres y
    el lote (más su tipo de cenefa, que es la dirección de la pantalla) el
    Historial dice qué pasó y lleva a la revisión. `es_mia`: solo quien la
    pidió puede retomarla (get_lote filtra por dueño)."""
    motivo = None
    if job.status == "error":
        motivo = str((job.validation_report or {}).get("error") or "").strip() or "Falló sin motivo registrado"
    return {
        "excel":     job.excel_nombre,
        "template":  job.template_nombre,
        "lote_id":   str(job.lote_id) if job.lote_id else None,
        "categoria": job.categoria,
        "motivo":    motivo,
        "es_mia":    job.created_by == current_user.id,
    }


@router.get("/jobs/{job_id}")
async def get_job(
    job_id: uuid.UUID,
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Consulta el estado de un job (polling)."""
    job = await _get_job(job_id, current_user, db)
    return await _job_to_dict(job, include_report=True)


@router.get("/jobs/{job_id}/download")
async def download_job_result(
    job_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Descarga el archivo generado una vez que el job está en estado 'done'."""
    job = await _get_job(job_id, current_user, db)

    if job.status != "done":
        raise HTTPException(
            status_code=409,
            detail=f"El job aún no está listo (estado: {job.status})",
        )
    if not job.result_path:
        raise HTTPException(status_code=404, detail="Resultado no disponible")

    try:
        result_bytes = await get_job_result(job.id)
    except almacen.ArchivoNoDisponible as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not result_bytes:
        # No debería pasar en un job nuevo (result_bytes queda persistido en
        # Postgres, no se borra al descargar -- "Descargar de nuevo" pega acá
        # mismo). Solo puede darse en un job "done" de ANTES de este cambio,
        # cuyo resultado vivía en memoria y se perdió en algún redeploy.
        raise HTTPException(
            status_code=410,
            detail="El resultado ya no está disponible — confirmá la generación de nuevo",
        )

    # Se loguea solo la descarga que efectivamente se sirve, no los intentos
    # que cortan arriba en 409/404/410 -- get_db() commitea esto solo, no hay
    # commit explícito en esta ruta (a diferencia de create_job).
    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.job.download", resource="cenefa_job", resource_id=str(job_id),
        ip_address=_client_ip(request),
    ))

    media_type = (
        "application/pdf"
        if job.export_type == "pdf"
        else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )
    ext = job.export_type or "pptx"
    # Cuando el job viene de un lote se conocen los nombres reales: conviene
    # bajar "Mega Rompe Precios-3xA4 - Carniceria.pptx" y no un UUID que no le
    # dice nada a nadie. Mismo criterio que los archivos dentro del ZIP.
    if job.template_nombre or job.excel_nombre:
        excel = _nombre_archivo(pathlib.PurePath(job.excel_nombre or "").stem)
        plantilla = _nombre_archivo(job.template_nombre or "cenefa")
        nombre = f"{plantilla} - {excel}.{ext}" if excel else f"{plantilla}.{ext}"
    else:
        nombre = f"cenefas_{job_id}.{ext}"
    return Response(
        content=result_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


# ---------------------------------------------------------------------------
# Helpers de jobs
# ---------------------------------------------------------------------------

async def _get_job(
    job_id: uuid.UUID,
    current_user: User,
    db: AsyncSession,
) -> CenefaJob:
    """Los jobs solo son visibles para quien los creó o para un superusuario.

    Acá el dueño SÍ importa, al revés que en las plantillas: los Excel subidos a
    un job pueden traer precios y datos de negocio de la sucursal que los generó,
    así que no deberían quedar accesibles por UUID para cualquier otro usuario
    con cenefas.view. Una plantilla, en cambio, es de la empresa y la edita
    cualquiera con el permiso (ver _get_template_o_404, 18/09/2026)."""
    result = await db.execute(
        select(CenefaJob).where(CenefaJob.id == job_id)
    )
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job no encontrado")
    if job.created_by != current_user.id and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="No tenés permiso para acceder a este job")
    return job


def _nombre_archivo(texto: str) -> str:
    """Deja un texto usable como nombre de archivo o carpeta dentro del ZIP.

    Saca separadores de ruta y caracteres de control: un nombre de plantilla es
    texto libre cargado por el usuario y termina siendo una entrada del ZIP, así
    que una barra ahí crearía carpetas fantasma al descomprimir.
    """
    limpio = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]', "", texto or "").strip()
    limpio = re.sub(r"\s+", " ", limpio)
    return limpio[:120] or "sin nombre"


async def _job_to_dict(
    job: CenefaJob, include_report: bool = False, include_preview: bool = True
) -> dict:
    """Serializa un job.

    include_preview=False saltea el preview (definición de componentes +
    productos). Es lo que usa el listado de un lote: cargarlo por cada job
    significa leer de Postgres el PPTX de origen de cada uno --varios MB en
    total-- en CADA polling, compitiendo con los mismos workers que están
    generando las cenefas. El preview se pide aparte, solo para la que se
    está mirando.
    """
    d = {
        "id":          str(job.id),
        "status":      job.status,
        "format":      job.format,
        "export_type": job.export_type,
        # Solo presente cuando el job se generó desde una plantilla del
        # equipo (no builtin_slug ni template_upload) -- PreviewStep lo usa
        # para saber si tiene sentido ofrecer "guardar estos cambios en la
        # plantilla" al confirmar (ver PreviewStep.tsx).
        "template_id": str(job.template_id) if job.template_id else None,
        "row_count":   job.row_count,
        "error_count": job.error_count,
        # Una persona confirmó que esta corrida salió bien: suma aparte en el
        # informe. El archivo, verificada o no, se borra a las
        # CENEFAS_RETENCION_HORAS horas (ver purga en jobs.py).
        "verificado":  job.verificado,
        "created_at":  job.created_at.isoformat() if job.created_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }
    if include_report and job.validation_report:
        summary = job.validation_report.get("summary")
        d["validation_summary"] = summary
        # Variables del template que no se encontraron en el Excel
        missing = job.validation_report.get("missing_vars", [])
        if missing:
            d["missing_vars"] = missing
        # Exponer lista completa de errores y warnings para mostrar en el historial
        errors = job.validation_report.get("errors", [])
        if errors:
            d["errors"] = errors
        warnings = job.validation_report.get("warnings", [])
        if warnings:
            d["warnings"] = warnings
        # Expose error message so the frontend can display it instead of "Error desconocido"
        # La revisión previa del archivo: qué va a salir mal antes de confirmar.
        d["revision"] = (job.validation_report or {}).get("revision", [])
        if job.status == "error":
            d["validation_report"] = {"error": job.validation_report.get("error", "Error interno")}
    if include_preview and job.status == "preview":
        staged = await peek_job_products(job.id)
        if staged:
            componentes = staged.template_def.get("components", [])
            # Plantillas multi-banda (ej. 3xA4): exponer a qué componentes les
            # toca cada producto, para que el preview muestre 3 productos
            # distintos en vez de repetir el mismo en las 3 bandas (ver
            # Canvas.tsx). Mismo algoritmo que usa el render final -- no se
            # duplica la lógica de conteo/orden-por-Y en el frontend.
            slot_bands = _detect_slot_bands(componentes)

            # Las reglas se aplican ACÁ TAMBIÉN, con los mismos datos y por la
            # MISMA función que usa el render final (preparar_componentes): si
            # no, se aprueba en pantalla algo distinto de lo que se imprime.
            #
            # Que sea la misma función y no "los mismos pasos en el mismo
            # orden" es el punto. Hasta el 14/09/2026 acá corrían los tres pasos
            # del achique automático, copiados uno por uno del render, y el
            # preview igual mentía: los llamaba SIN el ancho de papel. En
            # pantalla ninguna caja se recortaba contra el borde de la hoja y
            # entonces nada se achicaba; al exportar sí se recortaba y los
            # cuerpos se iban al piso. Ese era el "el preview lo veo divino y el
            # export no tiene nada que ver".
            #
            # Ahora no hay nada que medir --el cuerpo lo declara una regla sobre
            # el largo del texto-- y las dos rutas entran por la misma puerta.
            # `componentes` se devuelve CRUDO, tal como está en la plantilla.
            #
            # Antes se devolvía el resultado de aplicar las reglas, y eso era el
            # agujero por el que se filtraban datos: el template_def que sale de
            # acá es el mismo objeto que "Guardar en la plantilla" escribe
            # encima del diseño, así que cualquier valor DERIVADO que se le
            # pegue queda horneado como si lo hubiera elegido una persona.
            # Ya pasó dos veces -- con el cuerpo de letra (auditoría 10/09) y
            # con `visible`, que dejó muertos los dos cuadros "unidad" de Rompe
            # Precios Congelados (14/09, reportado por Ivan).
            #
            # Y no hace falta: el canvas evalúa las reglas por su cuenta
            # --visibilidad Y tamaño, ver lib/cenefas/reglas.ts-- así que
            # mandarle el resultado ya masticado era además redundante.
            #
            # preparar_componentes se sigue usando, pero solo para MEDIR: los
            # avisos de solape necesitan los tamaños y las visibilidades reales
            # de esta fila. Ese resultado no sale de esta función.
            reglas = staged.template_def.get("rules", [])
            # TODAS las filas, no solo la primera: un desborde que aparece en la
            # fila 7 --el precio más largo del listado, la descripción más
            # larga-- no daba ningún aviso, y la pantalla mostraba la fila 1
            # limpia. Los avisos vienen agrupados por par de cuadros, con su
            # peor caso y en cuántas filas pasa (ver detectar_solapes_del_lote).
            avisos_solape = detectar_solapes_del_lote(
                componentes, reglas, staged.products, slot_bands)

            # EL PAPEL DE ESTA PLANTILLA. Lo mismo que dibuja el preview y lo
            # mismo sobre lo que imprime PowerPoint: la medida del PPTX
            # original, guardada al importar. Una sola puerta, la de
            # formatos_de_hoja -- acá no se calcula ningún tamaño.
            #
            # Los trabajos encolados ANTES del 22/09/2026 tienen una foto de la
            # plantilla sin la medida de la hoja. El PPTX original viaja en el
            # mismo paquete, así que se mide de ahí en vez de caer al papel del
            # formato -- que en las cuatro apaisadas es la mitad del real y
            # llenaría la pantalla de avisos de desborde falsos.
            from app.services.cenefas.pptx_importer import asegurar_hoja
            asegurar_hoja(staged.template_def, getattr(staged, "source_pptx_bytes", None))
            # Se mide LO QUE SE VA A IMPRIMIR, no la plantilla cruda: si la
            # corrida pide otro formato que el master, el render escala el
            # diseño a esa celda (y con bandas no escala nada y el destino no
            # cambia el papel). como_se_imprimen reproduce exactamente esa
            # decisión; medir los base_bounds del master contra el papel del
            # destino era comparar centímetros de una hoja con el borde de otra.
            medibles, formato_del_papel = como_se_imprimen(
                componentes, staged.template_def.get("master_format"),
                staged.target_format, slot_bands)
            hoja = hoja_de_definicion(staged.template_def, formato_del_papel)
            # Lo que se imprime FUERA del papel, mirando TODAS las filas por el
            # mismo motivo que los solapes: el texto que se sale es el más
            # largo del listado, y casi nunca es el primero.
            avisos_desborde = detectar_desbordes_del_lote(
                medibles, reglas, staged.products, hoja, slot_bands)

            # Ya no se achica solo para despejar un choque: se avisa y decide la
            # persona, poniéndole una regla de tamaño al cuadro que invade.
            d["avisos_solape"]    = avisos_solape
            # Ver detectar_desbordes: se avisa, no se acomoda nada.
            d["avisos_desborde"]  = avisos_desborde
            d["hoja"]             = hoja
            d["template_def"]     = {**staged.template_def, "components": componentes}
            d["preview_product"]  = staged.products[0] if staged.products else {}
            if slot_bands:
                d["slot_bands"]       = [[c["id"] for c in band] for band in slot_bands]
                d["preview_products"] = staged.products[: len(slot_bands)]
    return d


# ---------------------------------------------------------------------------
# Destinos ("mundos")
# ---------------------------------------------------------------------------
#
# Un destino agrupa las plantillas de una campaña. No cambia cómo se procesa
# nada: las variables, el Excel y el motor de render son idénticos para
# todos. Son datos y no código para que sumar un mundo nuevo ("Mega Rompe
# Precios") no requiera tocar el repo ni desplegar.

# Íconos y colores que el frontend sabe dibujar. Se validan acá para que un
# valor inventado no llegue nunca a la UI: el frontend cae a un default, pero
# es mejor rechazarlo en el borde que mostrar un mundo sin identidad visual.
_ICONOS_VALIDOS = {
    "Store", "PartyPopper", "Wine", "ShoppingCart", "Tag", "Percent",
    "Sparkles", "Flame", "Gift", "Beef", "Apple", "Snowflake",
}
_COLORES_VALIDOS = {
    "emerald", "rose", "purple", "amber", "sky", "indigo", "orange", "teal",
}

_RE_SLUG = re.compile(r"^[a-z][a-z0-9_]{1,48}$")


def _slugify(nombre: str) -> str:
    """Nombre visible -> slug estable.

    "Mega Rompe Precios" -> "mega_rompe_precios". Se normaliza sin acentos
    porque el slug termina en una URL y en una columna de texto que ya
    contiene los slugs viejos, todos ASCII.
    """
    base = unicodedata.normalize("NFD", nombre).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-zA-Z0-9]+", "_", base).strip("_").lower()
    return base[:49]


@router.get("/destinos")
async def list_destinos(
    mundo: str | None = None,
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Los destinos de cenefas. Con `mundo` vienen solo los de ese mundo de la
    plataforma (y hay que poder entrar a él): es lo que usa la pantalla de
    cenefas, que ya no mezcla Redexpres con Tienda Inglesa. Sin `mundo` vienen
    todos, que es lo que necesita el informe de producción."""
    consulta = select(CenefaDestino).order_by(CenefaDestino.orden, CenefaDestino.nombre)
    if mundo is not None:
        consulta = consulta.where(CenefaDestino.mundo == exigir_mundo(current_user, mundo))
    result = await db.execute(consulta)
    return [
        {
            "slug":        d.slug,
            "mundo":       d.mundo,
            "nombre":      d.nombre,
            "descripcion": d.descripcion,
            "icono":       d.icono,
            "color":       d.color,
            # Si el trabajo de este mundo se valoriza en el informe de
            # produccion. Redexpres y el mundo de pruebas van en false.
            "cobrable":    d.cobrable,
            "cenefas_previas": d.cenefas_previas,
        }
        for d in result.scalars().all()
    ]


@router.post("/destinos", status_code=status.HTTP_201_CREATED)
async def create_destino(
    payload: dict,
    request: Request,
    current_user: User = Depends(require_permission("cenefas.edit")),
    db: AsyncSession = Depends(get_db),
):
    nombre = str(payload.get("nombre", "")).strip()
    if not nombre:
        raise HTTPException(status_code=422, detail="El nombre del mundo no puede estar vacío")
    if len(nombre) > 120:
        raise HTTPException(status_code=422, detail="El nombre no puede superar los 120 caracteres")

    slug = _slugify(nombre)
    if not _RE_SLUG.match(slug):
        raise HTTPException(
            status_code=422,
            detail="El nombre tiene que tener al menos dos caracteres alfanuméricos",
        )

    # El destino nace en el mundo de la plataforma desde el que se lo crea.
    mundo = exigir_mundo(current_user, str(payload.get("mundo") or MUNDO_POR_DEFECTO))

    existente = await db.get(CenefaDestino, slug)
    if existente is not None:
        raise HTTPException(status_code=409, detail=f"Ya existe un mundo llamado {existente.nombre!r}")

    # Un mundo nace cobrable salvo que se diga lo contrario: es lo normal.
    cobrable = bool(payload.get("cobrable", True))
    # Volver a crear un mundo borrado (los de Tienda Inglesa, 0094) lo
    # continúa: sus corridas tienen el mismo slug y el informe las lee del
    # mundo vivo. Si el nuevo se cobrara distinto, cambiaría lo ya facturado:
    # crear «Pruebas» sin tildar la casilla pasaba a cobrar todas sus corridas
    # desde 2025. Eso no se deja; se dice qué hacer.
    borrado = await db.get(CenefaDestinoBorrado, slug)
    if borrado is not None and borrado.cobrable != cobrable:
        if borrado.cobrable:
            como, hacer = "sumaba al informe de producción", "dejá sin tildar"
        else:
            como, hacer = "no sumaba al informe de producción", "tildá"
        raise HTTPException(status_code=409, detail=(
            f"Ya hubo un tipo de cenefa «{borrado.nombre}» que {como}, y sus cenefas siguen en el informe "
            f"así. Para volver a crearlo, {hacer} «No suma al informe de producción»; si es otro, "
            "elegí otro nombre."
        ))
    if borrado is not None:
        # Y con el nombre que tenía: el informe muestra el del mundo vivo, y
        # «GRAN BRETANA» (el mismo slug) les cambiaba el nombre a las corridas
        # facturadas de «Gran Bretaña».
        nombre = borrado.nombre

    icono = str(payload.get("icono") or "Store")
    color = str(payload.get("color") or "emerald")
    if icono not in _ICONOS_VALIDOS:
        icono = "Store"
    if color not in _COLORES_VALIDOS:
        color = "emerald"

    # El nuevo va al final: los mundos existentes ya tienen un orden con el
    # que el equipo está acostumbrado a verlos.
    max_orden = (await db.execute(select(func.max(CenefaDestino.orden)))).scalar() or 0

    destino = CenefaDestino(
        slug=slug,
        nombre=nombre,
        descripcion=str(payload.get("descripcion", "")).strip()[:300],
        icono=icono,
        color=color,
        orden=max_orden + 10,
        mundo=mundo,
        # Se marca en false para Redexpres y para el mundo de pruebas, que
        # pasan por el motor pero no son trabajo facturable.
        cobrable=cobrable,
        created_by=current_user.id,
    )
    db.add(destino)
    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.destino.create", resource="cenefa_destino",
        resource_id=slug, details={"nombre": nombre, "mundo": mundo}, ip_address=_client_ip(request),
    ))
    await db.commit()
    return {
        "slug": slug, "mundo": mundo, "nombre": nombre, "descripcion": destino.descripcion,
        "icono": icono, "color": color, "cobrable": destino.cobrable,
        "cenefas_previas": destino.cenefas_previas,
    }


@router.delete("/destinos/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_destino(
    slug: str,
    request: Request,
    current_user: User = Depends(require_permission("cenefas.edit")),
    db: AsyncSession = Depends(get_db),
):
    destino = await db.get(CenefaDestino, slug)
    if destino is None:
        raise HTTPException(status_code=404, detail="Mundo no encontrado")
    exigir_mundo(current_user, destino.mundo)

    # Un mundo con plantillas no se borra: las plantillas quedarían
    # inalcanzables (el picker filtra por category) sin ningún aviso, y
    # recuperarlas exigiría entrar a la base. Que las borren primero.
    en_uso = (await db.execute(
        select(func.count()).select_from(CenefaTemplateV2).where(CenefaTemplateV2.category == slug)
    )).scalar_one()
    if en_uso:
        raise HTTPException(
            status_code=409,
            detail=f"El mundo tiene {en_uso} plantilla(s). Borralas antes de eliminarlo.",
        )

    # Lo que el informe necesita de este mundo queda guardado (0094): sus
    # corridas siguen contando con su nombre, cobrables o no, y el informe da
    # lo mismo que antes de borrarlo. Si el slug ya se había borrado una vez,
    # manda el último; lo declarado no se pisa (un mundo creado desde acá
    # nace sin producción declarada).
    guardar = pg_insert(CenefaDestinoBorrado).values(
        slug=destino.slug, nombre=destino.nombre, descripcion=destino.descripcion, icono=destino.icono,
        color=destino.color, orden=destino.orden, mundo=destino.mundo, cobrable=destino.cobrable,
        cenefas_previas=destino.cenefas_previas, cenefas_previas_nota=destino.cenefas_previas_nota,
        created_at=destino.created_at,
    )
    await db.execute(guardar.on_conflict_do_update(
        index_elements=[CenefaDestinoBorrado.slug],
        set_={**{c: guardar.excluded[c] for c in ("nombre", "descripcion", "icono", "color", "orden", "mundo",
                                                   "cobrable", "created_at")},
              "borrado_at": func.now()},
    ))
    await db.delete(destino)
    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.destino.delete", resource="cenefa_destino",
        resource_id=slug, details={"nombre": destino.nombre}, ip_address=_client_ip(request),
    ))
    await db.commit()


# ---------------------------------------------------------------------------
# Lotes: varios Excel, cada uno contra varias plantillas
# ---------------------------------------------------------------------------
#
# Un lote NO es un motor nuevo: cada combinación (Excel × plantilla) se resuelve
# con el mismo job de siempre, con su preview y su confirmación. El lote es la
# etiqueta que los agrupa para poder mirarlos juntos y bajarlos en un ZIP.

# Tope por Excel, a pedido explícito. Evita además que un descuido
# (seleccionar todas las plantillas del mundo) dispare decenas de renders.
MAX_PLANTILLAS_POR_EXCEL = 5
MAX_EXCELS_POR_LOTE = 20


def _par_bien_formado(par) -> bool:
    """Un par de pares_json: {"excel": texto, "templates": [texto, ...]} (templates puede faltar)."""
    if not isinstance(par, dict) or not isinstance(par.get("excel"), str):
        return False
    plantillas = par.get("templates")
    return plantillas is None or (
        isinstance(plantillas, list) and all(isinstance(t, str) for t in plantillas)
    )


@router.post("/lotes", status_code=status.HTTP_202_ACCEPTED)
async def create_lote(
    background_tasks: BackgroundTasks,
    request: Request,
    excels: list[UploadFile] = File(..., description="Uno o varios Excel"),
    pares_json: str = Form(
        ...,
        description='JSON [{"excel": "nombre.xlsx", "templates": ["uuid", ...]}] — '
                    "a qué plantillas va cada Excel",
    ),
    vigencia: str = Form(default=""),
    legales: str = Form(default=""),
    usar_legales: bool = Form(default=False),
    image_overrides_json: str = Form(default="{}"),
    current_user: User = Depends(require_permission("cenefas.generate")),
    db: AsyncSession = Depends(get_db),
):
    """Crea un lote: una cenefa por cada par (Excel, plantilla) declarado."""
    try:
        pares = json.loads(pares_json or "[]")
        if not isinstance(pares, list):
            raise ValueError
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="pares_json no es un JSON válido")
    # La forma de cada par se revisa ACÁ, antes de usarla: ["a"] o
    # {"templates": 5} llegaban hasta un .get() o un len() y salían como un 500
    # (H-205, Ramiro 29/12/2026).
    if not all(_par_bien_formado(p) for p in pares):
        raise HTTPException(
            status_code=400,
            detail='Cada par de pares_json tiene que ser {"excel": "nombre.xlsx", "templates": ["id", ...]}',
        )

    if not pares:
        raise HTTPException(status_code=400, detail="No hay ningún Excel emparejado con una plantilla")
    if len(excels) > MAX_EXCELS_POR_LOTE:
        raise HTTPException(
            status_code=400,
            detail=f"Máximo {MAX_EXCELS_POR_LOTE} Excel por lote (llegaron {len(excels)})",
        )

    # Los dos topes de arriba cuentan archivos subidos y plantillas por par,
    # pero `pares` no tenía ninguno y NADA impide repetir el mismo nombre de
    # Excel: con un solo archivo subido y mil pares apuntándole, se encolaban
    # miles de corridas de una. Cada una es una fila en cenefa_jobs y trabajo
    # para los workers, y ademas ensucia el informe. El techo es el que los dos
    # topes ya daban a entender.
    MAX_JOBS_POR_LOTE = MAX_EXCELS_POR_LOTE * MAX_PLANTILLAS_POR_EXCEL
    total_pedido = sum(len(p.get("templates") or []) for p in pares if isinstance(p, dict))
    if total_pedido > MAX_JOBS_POR_LOTE:
        raise HTTPException(
            status_code=400,
            detail=f"Máximo {MAX_JOBS_POR_LOTE} cenefas por lote (pediste {total_pedido})",
        )

    # Los archivos se leen UNA vez y se reusan para cada plantilla de ese Excel:
    # un UploadFile no se puede releer, y además evita subir el mismo contenido
    # a memoria tantas veces como plantillas tenga.
    contenidos: dict[str, bytes] = {}
    for archivo in excels:
        if not archivo.filename or not archivo.filename.lower().endswith((".xlsx", ".xlsm")):
            raise HTTPException(status_code=400, detail=f"{archivo.filename!r} no es un .xlsx/.xlsm")
        contenidos[archivo.filename] = await read_limited(archivo, "El Excel")
        # Un Excel vacío o que no es Excel se dice ACÁ, al cargarlo, y no
        # recién al generar como «File is not a zip file» (H-203).
        _frenar_si_no_es_excel(contenidos[archivo.filename], archivo.filename)

    image_overrides = _parse_image_overrides(image_overrides_json)

    lote_id = uuid.uuid4()
    creados: list[dict] = []

    for par in pares:
        nombre_excel = str(par.get("excel", ""))
        ids = par.get("templates") or []
        if nombre_excel not in contenidos:
            raise HTTPException(status_code=400, detail=f"No subiste el Excel {nombre_excel!r}")
        if not ids:
            continue
        if len(ids) > MAX_PLANTILLAS_POR_EXCEL:
            raise HTTPException(
                status_code=400,
                detail=f"{nombre_excel!r}: máximo {MAX_PLANTILLAS_POR_EXCEL} plantillas por Excel",
            )

        for template_id in ids:
            try:
                tid = uuid.UUID(str(template_id))
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Plantilla inválida: {template_id!r}")

            tmpl = (await db.execute(
                select(CenefaTemplateV2).where(CenefaTemplateV2.id == tid)
            )).scalar_one_or_none()
            if tmpl is None:
                raise HTTPException(status_code=404, detail=f"Plantilla {tid} no encontrada")

            job = CenefaJob(
                created_by=current_user.id,
                status="pending",
                format="",
                export_type="pptx",
                lote_id=lote_id,
                excel_nombre=nombre_excel,
                template_nombre=tmpl.name,
                template_id=tid,
                # Copiado, no referenciado: el FK a la plantilla es ON DELETE
                # SET NULL y borrar una plantilla dejaba la corrida sin mundo.
                categoria=tmpl.category,
            )
            db.add(job)
            await db.flush()
            creados.append({
                "job_id": str(job.id),
                "excel": nombre_excel,
                "template_id": str(tid),
                "template": tmpl.name,
                "_bytes": contenidos[nombre_excel],
            })

    if not creados:
        raise HTTPException(status_code=400, detail="Ningún Excel quedó emparejado con una plantilla")

    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.lote.create", resource="cenefa_lote",
        resource_id=str(lote_id),
        details={"cenefas": len(creados), "excels": len(contenidos)},
        ip_address=_client_ip(request),
    ))
    # Mismo motivo que en create_job: BackgroundTasks puede arrancar antes del
    # commit automático de get_db y no encontrar las filas.
    await db.commit()

    for c in creados:
        background_tasks.add_task(
            run_generation_job,
            job_id=uuid.UUID(c["job_id"]),
            excel_bytes=c.pop("_bytes"),
            builtin_slug=None,
            template_v2_id=uuid.UUID(c["template_id"]),
            template_upload_bytes=None,
            target_format=None,
            vigencia=vigencia,
            legales=legales,
            usar_legales=usar_legales,
            image_overrides=image_overrides,
        )

    return {"lote_id": str(lote_id), "cenefas": creados}


def _estado_del_lote(estados: set[str]) -> str:
    """El estado del lote entero a partir del de cada cenefa.

    Mientras alguna siga pendiente o corriendo, el lote está «running»: la
    revisión (LotePreviewStep) deja de consultar apenas el lote sale de
    «running». Antes un error ganaba primero y devolvía «parcial» con otras
    cenefas todavía en cola, y esas quedaban «en cola» para siempre en la
    pantalla y no se podían generar (Ramiro, 29/12/2026: un Excel vacío y uno
    bueno en el mismo lote). «parcial» y «error» solo cuando ya no queda nada
    en curso."""
    if estados & {"pending", "running"}:
        return "running"
    if "error" in estados:
        return "error" if estados == {"error"} else "parcial"
    if estados <= {"done"}:
        return "done"
    if estados <= {"preview", "done"}:
        return "preview"
    return "running"


@router.get("/lotes/{lote_id}")
async def get_lote(
    lote_id: uuid.UUID,
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """Estado y preview de cada cenefa del lote, en el orden en que se pidieron."""
    result = await db.execute(
        select(CenefaJob)
        .options(*_SIN_ARCHIVOS)
        .where(CenefaJob.lote_id == lote_id, CenefaJob.created_by == current_user.id)
        .order_by(CenefaJob.created_at, CenefaJob.excel_nombre, CenefaJob.template_nombre)
    )
    jobs = result.scalars().all()
    if not jobs:
        raise HTTPException(status_code=404, detail="Lote no encontrado")

    cenefas = []
    for job in jobs:
        d = await _job_to_dict(job, include_report=True, include_preview=False)
        d["excel"] = job.excel_nombre
        d["template"] = job.template_nombre
        cenefas.append(d)

    estado = _estado_del_lote({c["status"] for c in cenefas})

    return {"lote_id": str(lote_id), "status": estado, "total": len(cenefas), "cenefas": cenefas}


class _ConfirmLoteBody(BaseModel):
    # job_id (string) -> overrides de ESE job, mismo formato que ya acepta
    # POST /jobs/{id}/confirm (ver ComponentOverride en el frontend). Ausente
    # o vacío = comportamiento de siempre, sin ajustes.
    overrides: dict[str, list[dict]] = {}
    # job_id (string) -> lista de reglas que reemplaza template_def["rules"]
    # entero para ESE job (ver confirm_generation_job). Mismo patrón que
    # overrides, pero para reglas de visibilidad en vez de posición/estilo.
    rules: dict[str, list[dict]] = {}


@router.post("/lotes/{lote_id}/confirm", status_code=status.HTTP_202_ACCEPTED)
async def confirm_lote(
    lote_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    body: _ConfirmLoteBody | None = None,
    current_user: User = Depends(require_permission("cenefas.generate")),
    db: AsyncSession = Depends(get_db),
):
    """Confirma de una todas las cenefas del lote que estén en preview.

    `body.overrides` trae, por cenefa que la persona ajustó en LotePreviewStep
    (arrastre/resize en el canvas), los mismos cambios que ya viajan en
    POST /jobs/{id}/confirm -- acá simplemente se reparten, cada uno a SU
    job, antes de confirmar todo el lote junto."""
    # Las cenefas se toman de una sola vez y en la base: UPDATE ... WHERE
    # status='preview' RETURNING id. Antes era leerlas con un SELECT y después
    # marcarlas "running": dos confirmaciones al mismo tiempo (doble clic con la
    # red lenta) leían las mismas cenefas en "preview", las dos respondían
    # «confirmadas: 1» y encolaban la generación, y la segunda, sin preview que
    # tomar, dejaba la corrida en error y sin archivo (H-204, Ramiro
    # 29/12/2026). Con el UPDATE, Postgres bloquea las filas: la segunda
    # confirmación espera a la primera y ya no encuentra ninguna en "preview".
    ids = list((await db.execute(
        update(CenefaJob)
        .where(
            CenefaJob.lote_id == lote_id,
            CenefaJob.created_by == current_user.id,
            CenefaJob.status == "preview",
        )
        .values(status="running")
        .returning(CenefaJob.id)
    )).scalars().all())
    await db.commit()
    if not ids:
        # No es un error: pasa si se toca el boton dos veces, o si el lote ya
        # se confirmo desde otra pestana. Se responde que no habia nada nuevo
        # que disparar en vez de un 409 que el frontend tendria que
        # distinguir de un problema real.
        existe = (await db.execute(
            select(func.count()).select_from(CenefaJob).where(
                CenefaJob.lote_id == lote_id, CenefaJob.created_by == current_user.id)
        )).scalar_one()
        if not existe:
            raise HTTPException(status_code=404, detail="Lote no encontrado")
        return {"lote_id": str(lote_id), "confirmadas": 0}

    overrides_por_job = (body.overrides if body else {}) or {}
    rules_por_job = (body.rules if body else {}) or {}
    for job_id in ids:
        propios = overrides_por_job.get(str(job_id))
        reglas = rules_por_job.get(str(job_id))
        background_tasks.add_task(
            confirm_generation_job, job_id=job_id, position_overrides=propios, rules_override=reglas,
        )

    return {"lote_id": str(lote_id), "confirmadas": len(ids)}


async def _escribir_zip_del_lote(jobs: list[CenefaJob], ruta: str) -> int:
    """El ZIP del lote en `ruta`, una cenefa por vez (cada una se lee de la base
    y se suelta). Devuelve cuántas se escribieron."""
    escritas = 0
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as zf:
        usados: set[str] = set()
        for job in jobs:
            try:
                contenido = await get_job_result(job.id)
            except almacen.ArchivoNoDisponible as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            if contenido is None:
                continue
            excel = _nombre_archivo(pathlib.PurePath(job.excel_nombre or "excel").stem)
            plantilla = _nombre_archivo(job.template_nombre or "plantilla")
            ruta_en_zip = f"{excel}/{plantilla} - {excel}.pptx"
            # Dos plantillas del mismo nombre en el mismo Excel se pisarian
            # dentro del ZIP sin que nadie se entere.
            n = 2
            while ruta_en_zip in usados:
                ruta_en_zip = f"{excel}/{plantilla} ({n}) - {excel}.pptx"
                n += 1
            usados.add(ruta_en_zip)
            zf.writestr(ruta_en_zip, contenido)
            del contenido
            escritas += 1
    return escritas


@router.get("/lotes/{lote_id}/download")
async def download_lote(
    lote_id: uuid.UUID,
    current_user: User = Depends(require_permission("cenefas.view")),
    db: AsyncSession = Depends(get_db),
):
    """ZIP del lote, con una subcarpeta por Excel."""
    result = await db.execute(
        select(CenefaJob)
        .options(*_SIN_ARCHIVOS)
        .where(CenefaJob.lote_id == lote_id, CenefaJob.created_by == current_user.id)
        .order_by(CenefaJob.excel_nombre, CenefaJob.template_nombre)
    )
    jobs = [j for j in result.scalars().all() if j.status == "done"]
    if not jobs:
        raise HTTPException(status_code=404, detail="El lote todavía no tiene ninguna cenefa lista")

    # En un archivo temporal, una cenefa por vez, y desde ahí al navegador: en
    # la memoria nunca está el lote entero (antes, dos veces: el ZIP y su copia).
    # Se borra al terminar de mandarlo.
    fd, zip_ruta = tempfile.mkstemp(prefix="cenefas-lote-", suffix=".zip")
    os.close(fd)
    try:
        escritas = await _escribir_zip_del_lote(jobs, zip_ruta)

        # Contar entradas, no bytes: un ZIP vacio igual pesa 22 (el End Of Central
        # Directory), asi que mirar el tamaño no sirve para saber si quedó vacío.
        # Pasa de verdad cuando las corridas del lote ya pasaron la retencion sin
        # verificarse: la purga les deja result_bytes en NULL pero el status en
        # "done", get_job_result devuelve None para todas y se saltean todas.
        if not escritas:
            raise HTTPException(
                status_code=410,
                detail="Las cenefas de este lote ya no estan disponibles — volve a generarlas",
            )
    except BaseException:
        os.unlink(zip_ruta)
        raise
    if escritas < len(jobs):
        # Antes salia incompleto en silencio; que al menos quede en el log.
        logger.warning(
            "download_lote %s: %d de %d cenefas recuperadas, el ZIP va incompleto",
            lote_id, escritas, len(jobs),
        )

    return FileResponse(zip_ruta, media_type="application/zip", filename=f"cenefas_{lote_id.hex[:8]}.zip",
                        background=BackgroundTask(os.unlink, zip_ruta))
