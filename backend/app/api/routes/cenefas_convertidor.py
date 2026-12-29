"""Rutas /tools/cenefas/convertidor/ — Convertidor de Excel de gestión.

Sin jobs asíncronos ni Redis: parsear un Excel y hacer lookups de SKU es
rápido, a diferencia de renderizar PPTX — no hay razón para repetir acá el
patrón de jobs del generador de Cenefas."""
import asyncio
import json
import logging
import math
import re
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import client_ip as _client_ip, require_any_permission, require_permission
from app.core.rate_limit import limiter
from app.core.uploads import read_limited
from app.models.audit_log import AuditLog
from app.models.convertidor_mapeo import ConvertidorMapeo
from app.models.convertidor_banco_preset import ConvertidorBancoPreset
from app.models.sku_descripcion import SkuDescripcion
from app.models.user import User
from app.models.cenefa_grupo_unificado import CenefaGrupoUnificado
from app.models.cenefa_ofertadet_alias import CenefaOfertadetAlias
from app.models.convertidor_header_alias import ConvertidorHeaderAlias
from app.services.cenefas.convertidor_variables import (
    FAMILIAS_MECANICA,
    familia_de_ofertadet,
)
from app.services.cenefas.variables import LEGAL_ALCOHOL, es_alcohol
from app.services.cenefas.convertidor import (
    _INPUT_ALIASES,
    _mapear_columnas,
    _norm,
    ConvertidorParseError,
    armar_zip_dividido,
    build_output_workbook,
    campos_reconocidos,
    grupos_para_skus,
    oferta_trae_precios,
    guardar_grupo_unificado,
    detectar_fila_headers,
    leer_filas,
    listar_hojas,
    match_rows,
    normalize_sku,
    parse_input_excel,
    upsert_sku_descripcion,
)
from app.services.cenefas.convertidor_ai import (
    _CAMPOS_SUGERIBLES,
    _FAMILIAS_EXPLICADAS,
    sugerir_familia_mecanica,
    detectar_alcohol,
    _ROWS_MAX_PER_REQUEST,
    detectar_grupos_unificables,
    sugerir_campos_de_columnas,
    generar_descripciones,
)
from app.services import agentes
from app.services.cenefas import chat_cenefas
from app.services.cenefas import conocimiento as saber
from app.services.cenefas import correcciones
from app.services.cenefas.convertidor_variables import VARIABLES_MAPEABLES
from app.services.cenefas.variables import ORDEN_EXPORT
from app.services.ai_usage_service import resumir_usage

logger = logging.getLogger(__name__)

# Cuántas filas se leen para juntar valores de muestra de cada columna cuando
# se le pregunta a Lucía qué es cada una. Son más que las 5 que muestra
# /columnas porque acá se quieren hasta 6 valores NO VACÍOS por columna, y en un
# export de gestión real las celdas vienen salteadas: con 5 filas una columna
# medio vacía llegaría sin un solo ejemplo, que es justo el dato que permite
# reconocerla cuando el nombre no dice nada.
_MUESTRAS_PARA_IA = 12

router = APIRouter(prefix="/tools/cenefas/convertidor", tags=["cenefas-convertidor"])


@router.post("/preview")
@limiter.limit("20/minute")
async def preview(
    request: Request,
    excel: UploadFile = File(...),
    mapeo_json: str = Form(default="{}", description='JSON {variable: nombre_de_columna} de la pantalla de mapeo'),
    valores_json: str = Form(default="{}", description='JSON {variable: texto_fijo} escrito a mano en la pantalla de mapeo'),
    campos_json: str = Form(default="{}", description='JSON {nombre_de_columna: campo} que pisa el campo de entrada de esa columna SOLO en esta corrida ("" para ignorarla)'),
    banco_calculado_json: str = Form(default="null", description='JSON {nombre, multiplicador} o null -- precioBanco/banco calculados como precioOferta × multiplicador en vez de mapear una columna (ver ConvertidorBancoPreset)'),
    hoja: int | None = Form(default=None, description="Índice de la hoja a convertir (0-based). Sin esto, la primera."),
    current_user: User = Depends(require_permission("cenefas.convertidor.view")),
    db: AsyncSession = Depends(get_db),
):
    excel_bytes = await read_limited(excel, "El Excel")
    try:
        mapeo = {str(k): str(v) for k, v in (json.loads(mapeo_json or "{}") or {}).items()}
        valores = {str(k): str(v) for k, v in (json.loads(valores_json or "{}") or {}).items()}
        campos = {str(k): str(v) for k, v in (json.loads(campos_json or "{}") or {}).items()}
        banco_calculado = json.loads(banco_calculado_json or "null")
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="El mapeo de columnas no es un JSON válido")
    banco_multiplicador: float | None = None
    banco_nombre: str | None = None
    if isinstance(banco_calculado, dict):
        try:
            banco_multiplicador = float(banco_calculado.get("multiplicador"))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="El multiplicador del banco calculado no es un número válido")
        # float("nan") y float("inf") son números para Python: "nan" llegaba
        # hasta la respuesta y el JSON reventaba en un 500; 0 o -1 daban
        # precios de banco en cero o negativos (H-205). Mismo criterio que los
        # bancos guardados (BancoPresetUpsert): mayor que cero.
        if not math.isfinite(banco_multiplicador) or banco_multiplicador <= 0:
            raise HTTPException(
                status_code=400,
                detail="El multiplicador del banco tiene que ser un número mayor que cero (por ejemplo 0,80)",
            )
        banco_nombre = str(banco_calculado.get("nombre") or "").strip() or None
    # Un campo que no existe no tendría efecto y podría pisar una columna buena
    # con basura -- se descarta acá para que el resultado no dependa de qué mandó
    # el cliente. "" es válido a propósito: quiere decir "ignorá esta columna".
    campos = {k: v for k, v in campos.items() if v == "" or v in _CAMPOS_SUGERIBLES}
    # Una variable fuera de la lista mapeable no tendría efecto (ver
    # construir_variables) -- se descarta acá para que el resultado no
    # dependa de qué mandó el cliente.
    mapeo = {k: v for k, v in mapeo.items() if k in VARIABLES_MAPEABLES}
    valores = {k: v for k, v in valores.items() if k in VARIABLES_MAPEABLES}
    # Las dos formas son excluyentes por variable: si llegaran las dos, gana
    # el valor escrito a mano, que es lo explícito para esta corrida.
    mapeo = {k: v for k, v in mapeo.items() if not str(valores.get(k, "")).strip()}
    # Lucía solo entra a clasificar columnas de fecha sin alias reconocido si
    # el usuario tiene el permiso de su tarea específica (misma separación
    # ai.don_tino/ai.precios/ai.cenefas/ai.triada que el resto de la IA acá) —
    # sin el permiso, esas columnas simplemente quedan sin reconocer, como si
    # no hubiera IA disponible en este ambiente.
    allow_ai = bool(settings.ANTHROPIC_API_KEY) and (
        current_user.is_superuser or "ai.cenefas" in (current_user.permissions or [])
    )
    try:
        # El cuarto valor es el resumen del juntado: los listados con stock por
        # sucursal vienen en formato largo (una fila por producto y por sucursal)
        # y el parser los junta en una sola fila por producto. Nadie lo pide ni
        # lo confirma -- el formato se reconoce solo por la columna `sucursal`,
        # así que acá no hay nada que mandarle.
        parsed, learned_aliases_count, _headers, juntado = await parse_input_excel(
            excel_bytes, excel.filename or "",
            db=db, current_user_id=current_user.id, allow_ai=allow_ai,
            mapeo=mapeo, valores=valores, campos=campos, hoja=hoja,
        )
    except ConvertidorParseError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("convertidor preview parse error: %s", e, exc_info=True)
        raise HTTPException(status_code=400, detail=f"Error al parsear el archivo: {e}")

    rows, ma_pairs = await match_rows(
        parsed, db, banco_multiplicador=banco_multiplicador, banco_nombre=banco_nombre,
    )
    if learned_aliases_count:
        await db.commit()
    matched = sum(1 for r in rows if r["matched"])
    return {
        "rows": rows,
        "total": len(rows),
        "matched_count": matched,
        "unmatched_count": len(rows) - matched,
        "ma_pairs": ma_pairs,
        # De dónde salieron estas filas cuando el listado venía en formato largo:
        # {filas, productos, sucursales, con_diferencias}. Es la única señal de
        # que 4.773 filas se volvieron 274 cenefas -- sin esto la grilla muestra
        # un total que no se parece en nada al Excel que la persona subió. None
        # en los listados de siempre: sin columna `sucursal` no hubo juntado y el
        # parser devuelve el resumen en cero, que no hay nada que contar.
        "juntado": juntado if juntado.get("sucursales") else None,
    }


@router.get("/descripciones")
async def listar_descripciones(
    q: str | None = Query(None, description="Busca por SKU o descripción"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_any_permission("cenefas.convertidor.view", "cenefas.diccionario")),
    db: AsyncSession = Depends(get_db),
):
    """Diccionario — vista de consulta/búsqueda sobre el catálogo compartido
    que alimentan el Convertidor y Lucía. No hay alta manual acá: las
    entradas nacen de un import del Convertidor o de una corrección puntual
    (esta misma pantalla reusa el PATCH de descripciones para editar)."""
    stmt = select(SkuDescripcion)
    count_stmt = select(func.count()).select_from(SkuDescripcion)
    if q:
        like = f"%{q.strip()}%"
        filtro = or_(SkuDescripcion.sku.ilike(like), SkuDescripcion.descripcion.ilike(like))
        stmt = stmt.where(filtro)
        count_stmt = count_stmt.where(filtro)

    total = (await db.execute(count_stmt)).scalar_one()
    result = await db.execute(
        stmt.order_by(SkuDescripcion.descripcion).offset(offset).limit(limit)
    )
    items = result.scalars().all()
    return {
        "items": [
            {"sku": i.sku, "descripcion": i.descripcion, "updated_at": i.updated_at.isoformat() if i.updated_at else None}
            for i in items
        ],
        "total": total,
    }


class DescripcionUpdate(BaseModel):
    descripcion: str = Field(min_length=1, max_length=300)
    # Lo que había escrito Lucía, cuando se guarda encima de eso: su sugerencia en
    # el modal de IA, o una descripción suya que ahora se corrige (la marca que el
    # listado no dice). Si lo guardado es otra cosa, ella lo revisa para aprender.
    sugerida: str | None = Field(default=None, max_length=300)

    @field_validator("descripcion")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


@router.patch("/descripciones/{sku:path}")
async def update_descripcion(
    sku: str,
    payload: DescripcionUpdate,
    current_user: User = Depends(require_any_permission("cenefas.convertidor.view", "cenefas.diccionario")),
    db: AsyncSession = Depends(get_db),
):
    try:
        sku_norm = await upsert_sku_descripcion(db, sku, payload.descripcion, current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    detalle = correcciones.descripcion_corregida(sku_norm, payload.sugerida, payload.descripcion)
    if detalle:
        await agentes.senal("cenefas", "descripcion_corregida", detalle, current_user.id)
    return {"sku": sku_norm, "descripcion": payload.descripcion}


class ConvertidorRowIn(BaseModel):
    """Una fila tal como vuelve del grid.

    Lleva las 31 variables (lo que se exporta) más el contexto del export de
    gestión, que no se exporta pero sí se usa para recalcular los warnings
    server-side: el coloreado del Excel final no confía en el array que
    mandó el browser.

    OJO: `extra="ignore"`. Una variable que falte acá se descarta en silencio
    al exportar, aunque el grid la muestre llena. Ya pasó con tipoOferta: 13
    filas la tenían y el Excel salía sin esa columna. Por eso al final del
    módulo hay un chequeo que compara estos campos contra ORDEN_EXPORT y
    revienta al importar si se desincronizan.
    """
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    row_id: int
    matched: bool = False

    # -- contexto de gestión (no se exporta) ------------------------------
    nombreArticulo:     str = ""
    comprador:           str = ""
    moneda:              str = "$"
    ofertaOrigen:       str = ""
    ofertaDet:          str = ""
    descripcionWeb:     str = ""
    # La propuesta de descripción sin la marca que el listado no dice (ver
    # match_rows). Vuelve con la fila para que el Excel marque la celda si
    # nadie la resolvió; la grilla la vacía cuando se corrige o se deja.
    descripcionMarcaCorregida: str = ""
    precioRaw:          str = ""
    precioAnteriorRaw: str = ""
    esFiambreKg:       bool = False
    warningsMecanica:   list[str] = Field(default_factory=list)
    # Los dos datos que deciden en qué archivo del ZIP cae la fila
    # (/export-dividido). Van declarados acá por la misma razón que el resto del
    # contexto: con `extra="ignore"`, un campo que no esté enumerado se descarta
    # SIN UN SOLO ERROR. Y el modo de fallar de estos dos es el peor de todos:
    # sin stockPorSucursal ninguna fila queda afuera de ninguna sucursal, y sin
    # categoriaProducto todas caen en "Sin categoría" -- o sea, el ZIP sale con
    # todas las filas repetidas en todas las carpetas y parece que anduvo. El
    # chequeo del final del módulo NO cubre este caso: solo mira ORDEN_EXPORT, y
    # estos dos justamente no se exportan (si se llamaran como una variable de
    # ORDEN_EXPORT se convertirían en columna del xlsx sin querer).
    #
    # El nombre de cada sucursal es el encabezado de su columna de stock, tal
    # cual vino del Excel de gestión: acá no se normaliza nada, porque lo que
    # mandó el grid es exactamente lo que se le devolvió en el preview.
    stockPorSucursal:   dict[str, int] = Field(default_factory=dict)
    categoriaProducto:  str = ""

    # -- las 31 variables --------------------------------------------------
    codigo:               str = ""
    descripcion:          str = ""
    mecanica:             str = ""
    tipoOferta:           str = ""
    tipoOfertaComprando:  str = ""
    unidad:               str = ""
    unidadMoneda:         str = ""
    precioRegular:        str = ""
    decimalPrecioRegular: str = ""
    precioOferta:         str = ""
    decimalPrecioOferta:  str = ""
    promoOferta:          str = ""
    decimalPromoOferta:   str = ""
    ofertaUno:            str = ""
    decimalPrecioUno:     str = ""
    ofertaDos:            str = ""
    decimalPrecioDos:     str = ""
    ofertaTres:           str = ""
    decimalPrecioTres:    str = ""
    ofertaCuatro:         str = ""
    decimalPrecioCuatro:  str = ""
    precioBanco:          str = ""
    decimalPrecioBanco:   str = ""
    banco:                str = ""
    vigencia:             str = ""
    aclaracionUno:        str = ""
    aclaracionDos:        str = ""
    aclaracionTres:       str = ""
    legales:              str = ""
    dia:                  str = ""
    mes:                  str = ""
    # La única variable con un carácter no ASCII. Pydantic no acepta "año"
    # como nombre de campo con tilde sin alias, así que el campo se llama
    # anio y el alias es el nombre real que viaja por la red.
    anio:                 str = Field(default="", alias="año")

    def to_export(self) -> dict:
        d = self.model_dump()
        d["año"] = d.pop("anio", "")
        return d


class ExportRequest(BaseModel):
    rows: list[ConvertidorRowIn]


@router.post("/export")
async def export(
    payload: ExportRequest,
    _: User = Depends(require_permission("cenefas.convertidor.view")),
):
    """Arma el Excel final exclusivamente a partir de lo que mandó el
    browser (no vuelve a leer la base) — lo que se ve en el grid es
    exactamente lo que se descarga, sin depender de si el debounce del
    último PATCH ya disparó o no."""
    xlsx_bytes = build_output_workbook([r.to_export() for r in payload.rows])
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="convertidor_cenefas.xlsx"'},
    )


class ExportDivididoRequest(BaseModel):
    rows: list[ConvertidorRowIn]
    por_categoria: bool = False
    por_sucursal:  bool = False
    nombre_base:   str = "cenefas"


def _nombre_para_descarga(texto: str) -> str:
    """Deja un texto usable adentro del header Content-Disposition.

    NO es lo mismo que el saneado de los nombres de archivo de adentro del ZIP
    (`_nombre_para_zip`, en el service): acá el problema no es Windows sino el
    header HTTP. Se sacan las comillas --que cerrarían el filename="..." antes
    de tiempo-- y los saltos de línea y caracteres de control, que permitirían
    inyectar un header entero; y se descarta lo que no entre en latin-1, que es
    como Starlette codifica los headers: un nombre con un carácter fuera de ese
    rango revienta con UnicodeEncodeError DESPUÉS de haber armado todo el ZIP,
    o sea 500 con el trabajo ya hecho.
    """
    limpio = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]', "", texto or "")
    limpio = limpio.encode("latin-1", "ignore").decode("latin-1")
    limpio = re.sub(r"\s+", " ", limpio).strip().rstrip(". ")
    return limpio[:120] or "cenefas"


# 3 por minuto, como las otras rutas pesadas del módulo y por la misma razón:
# armar la tanda es 100% CPU y la instancia de Render tiene una sola. Medido
# acá, 270 libros son 8 s en una máquina rápida; en Render la estimación
# realista es 25-60 s. Sin límite, dos clics seguidos en "Descargar ZIP" ponen
# dos tandas a pelear por ese único CPU: las dos tardan el doble y atrás queda
# esperando el polling de los jobs del generador.
@router.post("/export-dividido")
@limiter.limit("3/minute")
async def export_dividido(
    # `request` no se usa en el cuerpo: lo pide slowapi para sacar la IP del
    # cliente, y sin el parámetro el @limiter.limit de arriba revienta.
    request: Request,
    payload: ExportDivididoRequest,
    _: User = Depends(require_permission("cenefas.convertidor.view")),
):
    """Baja un ZIP con la misma tanda partida en varios Excel: una carpeta por
    sucursal y/o un archivo por categoría de producto (pedido de Ivan, 15/09/2026).

    Va aparte de /export y no como un parámetro suyo a propósito: el cliente de
    /export hardcodea la extensión .xlsx y handleConvertirACenefa le manda ese
    mismo blob al generador dando por sentado que es un Excel. Devolver un ZIP
    por ahí rompería las dos cosas sin que el tipo de dato lo delate.

    Igual que /export, se arma exclusivamente con lo que mandó el browser: la
    categoría que se ve corregida en la grilla es la que decide el archivo.
    """
    # Los dos apagados no es "bajame todo junto": para eso está /export, que
    # además devuelve un .xlsx de verdad y no un ZIP con un solo archivo adentro.
    if not payload.por_categoria and not payload.por_sucursal:
        raise HTTPException(
            status_code=400,
            detail="Elegí al menos una forma de dividir: por categorías, por sucursales o las dos",
        )

    rows = [r.to_export() for r in payload.rows]
    try:
        # openpyxl es 100% CPU y bloquea el event loop mientras escribe cada
        # libro. Acá no es un libro: son N sucursales × M categorías, y la
        # instancia de Render tiene 1 CPU (misma razón por la que el generador
        # empuja el render a un thread, ver services/cenefas/jobs.py:28-32). Sin
        # el to_thread, una tanda grande deja la API entera sin responder --
        # incluido el polling de los jobs de cenefas que estén corriendo.
        zip_bytes, resumen = await asyncio.to_thread(
            armar_zip_dividido,
            rows,
            por_categoria=payload.por_categoria,
            por_sucursal=payload.por_sucursal,
            nombre_base=payload.nombre_base,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("export_dividido: error armando el ZIP — %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"No pude armar el ZIP: {e}")

    # Contar ENTRADAS del ZIP, no bytes: un ZIP sin un solo archivo adentro pesa
    # igual 22 (el End Of Central Directory), así que esto se bajaba como un .zip
    # válido y VACÍO con HTTP 200 y el modal festejaba "ZIP descargado". Es
    # exactamente el bug que ya está documentado en cenefas_v2.py:1585-1590 para
    # el download del lote ("contar entradas, no bytes"), donde `if not
    # buffer.tell()` era siempre falso. Acá el caso concreto que lo dispara es
    # destildar todas las columnas de stock en la pantalla de mapeo: sin
    # stockPorSucursal ninguna fila llega a _STOCK_MINIMO en ninguna sucursal,
    # armar_zip_dividido las descarta a todas y devuelve archivos=0 sin levantar
    # un solo error.
    if not resumen.get("archivos"):
        if not rows:
            motivo = "No mandaste ninguna fila: no hay nada para dividir."
        elif payload.por_sucursal:
            sujeto = ("La única fila que mandaste no tiene" if len(rows) == 1
                      else f"Ninguna de las {len(rows)} filas tiene")
            motivo = (
                f"{sujeto} stock 1 o más en ninguna sucursal, así que el ZIP salía vacío. "
                "Fijate en la pantalla de mapeo que estén marcadas las columnas de stock "
                "de las sucursales."
            )
        else:
            motivo = "No quedó ninguna fila para armar el ZIP."
        raise HTTPException(status_code=400, detail=motivo)

    nombre = _nombre_para_descarga(payload.nombre_base)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{nombre}.zip"',
            # El resumen viaja en headers y no en el cuerpo porque el cuerpo ya
            # es el ZIP. Son los tres números que la pantalla necesita para poder
            # decir qué pasó con lo que NO está en el archivo: perder filas en
            # silencio es justo lo que motivó todo el sistema de warnings.
            "X-Archivos": str(resumen.get("archivos", 0)),
            "X-Filas-Sin-Stock": str(resumen.get("filas_sin_stock", 0)),
            "X-Filas-Sin-Categoria": str(resumen.get("filas_sin_categoria", 0)),
            # Sin esto el browser NO deja leer ninguno de estos headers desde
            # fetch/axios cuando el front está en otro origen (lo normal acá:
            # Vercel contra Render). El CORSMiddleware de main.py se registra sin
            # expose_headers, así que la lista tiene que salir en la respuesta
            # misma -- incluido Content-Disposition, de donde el front saca el
            # nombre del archivo en vez de hardcodearlo.
            "Access-Control-Expose-Headers": (
                "Content-Disposition, X-Archivos, X-Filas-Sin-Stock, X-Filas-Sin-Categoria"
            ),
        },
    )


class GenerarDescripcionItem(BaseModel):
    row_id: int
    codigo: str
    nombreArticulo: str = ""
    descripcionWeb: str = ""
    esFiambreKg: bool = False
    # "100g" | "kg" | "" — con qué unidad se cobra el producto cuando el nombre
    # de gestión no lo dice (ver _unidad_de_venta en convertidor.py). Es lo que
    # le permite a Lucía escribir el gramaje sin inventarlo.
    unidadVenta: str = ""


class GenerarDescripcionesRequest(BaseModel):
    rows: list[GenerarDescripcionItem]


@router.post("/descripciones/generar-ia")
# 30 y no 5 (16/10/2026): la clave del limiter es la IP (ver rate_limit.py) y
# en la oficina todos salen por la misma, así que el balde se comparte entre
# personas. Con los chunks en paralelo una tanda de 80 tarda ~6 s y una sola
# pantalla manda hasta 10 pedidos por minuto; con 5, al sexto el modal pegaba
# 429 y se quedaba 60 s "cargando" en silencio (RATE_LIMIT_RETRY_MS). El gasto
# sigue acotado por _ROWS_MAX_PER_REQUEST y por el permiso ai.cenefas.
@limiter.limit("30/minute")
async def generar_descripciones_ia(
    request: Request,
    payload: GenerarDescripcionesRequest,
    current_user: User = Depends(require_permission("ai.cenefas")),
    db: AsyncSession = Depends(get_db),
):
    """Genera sugerencias de descripción con Claude para filas sin match —
    nunca escribe en el catálogo acá, eso lo hace el PATCH existente cuando
    el usuario aprueba una sugerencia desde el modal de revisión."""
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=503, detail="La generación con IA no está configurada en este ambiente")
    if not payload.rows:
        raise HTTPException(status_code=400, detail="No hay productos para generar")

    truncated = len(payload.rows) > _ROWS_MAX_PER_REQUEST
    items = [r.model_dump() for r in payload.rows[:_ROWS_MAX_PER_REQUEST]]

    try:
        result = await generar_descripciones(items, db, current_user.id)
    except Exception as exc:
        logger.error("generar_descripciones_ia: error — %s", exc, exc_info=True)
        raise HTTPException(status_code=502, detail="No pude generar las descripciones en este momento")

    # Este commit solo persiste el ai_usage_log (métrica de costo, no dato de
    # usuario) -- si falla por un hipo transitorio del pooler de Supabase
    # (fragilidad ya documentada), NO puede tirar por la borda las
    # descripciones que Claude ya generó bien: eso convertía un problema de
    # 2 segundos de la base en "no pudimos generar las sugerencias" para
    # todo el lote, cuando el trabajo real ya estaba hecho.
    try:
        await db.commit()
    except Exception as exc:
        logger.warning("generar_descripciones_ia: no se pudo guardar el ai_usage_log — %s", exc)
        await db.rollback()
    return {
        "suggestions": result["suggestions"],
        "failed_row_ids": result["failed_row_ids"],
        # El motivo de cada fallo, para que la pantalla pueda decir QUÉ pasó en
        # vez de "completalos a mano" a secas.
        "errores": result.get("errores", []),
        "requested_count": len(payload.rows),
        "processed_count": len(items),
        "truncated": truncated,
    }


class UnificarCategoriasItem(BaseModel):
    row_id: int
    codigo: str
    nombreArticulo: str = ""
    descripcion: str = ""

    # Los precios NO se le muestran a Lucía: no los necesita para reconocer
    # que dos productos son variantes de la misma línea, que es lo suyo. Se
    # usan después, en un filtro exacto que descarta del grupo lo que no esté
    # al mismo precio (ver _filtrar_por_precio). Antes ni llegaban acá, y por
    # eso dos mermeladas de la misma marca a $369 y $299 se proponían juntas.
    #
    # Cada precio viene partido en sus dos columnas, como en toda la
    # plataforma: comparar solo la entera da $276,75 == $276.
    precioRegular: str = ""
    decimalPrecioRegular: str = ""
    precioOferta: str = ""
    decimalPrecioOferta: str = ""
    precioBanco: str = ""
    decimalPrecioBanco: str = ""
    ofertaUno: str = ""
    decimalPrecioUno: str = ""
    mecanica: str = ""
    unidadMoneda: str = ""
    banco: str = ""


class UnificarCategoriasRequest(BaseModel):
    rows: list[UnificarCategoriasItem]


@router.post("/categorias/unificar-ia")
@limiter.limit("5/minute")
async def unificar_categorias_ia(
    request: Request,
    payload: UnificarCategoriasRequest,
    current_user: User = Depends(require_permission("ai.cenefas")),
    db: AsyncSession = Depends(get_db),
):
    """Le pide a Lucía que agrupe variantes de la misma línea de producto (distinto
    peso, sabor, al agua/al aceite, etc.) entre TODAS las filas del Excel cargado, y
    proponga una descripción de cartel unificada por grupo. Nunca escribe nada -- al
    aprobar un grupo puntual desde el modal, el frontend combina esas filas en una sola
    (código = todos los SKUs unidos con " - ") y lo guarda en POST /grupos-unificados,
    junto con lo que ella había propuesto (ver ConvertidorGrid.tsx: commitUnificacion)
    -- no hace falta un endpoint de confirmación aparte, mismo criterio que commitMerge."""
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=503, detail="La generación con IA no está configurada en este ambiente")
    if not payload.rows:
        raise HTTPException(status_code=400, detail="No hay productos para analizar")

    items = [r.model_dump() for r in payload.rows]
    try:
        result = await detectar_grupos_unificables(items, db, current_user.id)
    except Exception as exc:
        logger.error("unificar_categorias_ia: error — %s", exc, exc_info=True)
        raise HTTPException(status_code=502, detail="No pude analizar los productos en este momento")

    try:
        await db.commit()  # solo el ai_usage_log -- ver el comentario en generar_descripciones_ia
    except Exception as exc:
        logger.warning("unificar_categorias_ia: no se pudo guardar el ai_usage_log — %s", exc)
        await db.rollback()
    return result


class TurnoDelChat(BaseModel):
    role: str
    content: str


class ConsultaALucia(BaseModel):
    mensaje: str = Field(min_length=1, max_length=2000)
    contexto: str | None = None
    historial: list[TurnoDelChat] = []
    # Las filas que la persona tiene en pantalla. Sin esto Lucía contesta a
    # ciegas: ante "por qué esta fila está marcada" solo puede tirar hipótesis.
    # Se acotan acá y se recortan de nuevo en el agente (ver _bloque_filas).
    filas: list[dict] = Field(default_factory=list, max_length=200)


# Lo que puede hablar cada persona por día con Lucía en las pantallas que tienen su propia clave (el Diccionario
# y las del motor v2: chat_cenefas.PROPIAS), como Ramiro en RRSS y Valentina en Clientes VIP: cuenta los pedidos
# a la IA (una pregunta usa de 1 a 4). Cenefas y el Convertidor siguen como estaban.
LUCIA_POR_DIA = 80


@router.post("/chat/consultar")
@limiter.limit("15/minute")
async def consultar_a_lucia(
    request: Request,
    payload: ConsultaALucia,
    current_user: User = Depends(require_permission("ai.cenefas")),
    db: AsyncSession = Depends(get_db),
):
    """El chat de Lucía en Cenefas, el Convertidor, el Diccionario y el motor v2
    — guía sobre templates, destinos y el flujo de generación, y puede guardar
    una descripción en el catálogo compartido si se lo piden explícitamente. No
    dispara generación de cenefas (ver chat_cenefas.py)."""
    from datetime import datetime, time as hora  # noqa: PLC0415

    from app.core.alcance import URUGUAY, hoy_en_uruguay  # noqa: PLC0415
    from app.core.externos import puede_alguno  # noqa: PLC0415
    from app.services.ai_usage_service import usos_de_hoy  # noqa: PLC0415

    propia = chat_cenefas.PROPIAS.get(payload.contexto or "")
    # En una pantalla suya con permiso propio, también el de la pantalla: el botón sale solo ahí.
    if propia and not puede_alguno(current_user, propia.permisos):
        raise HTTPException(status_code=403, detail=f"Permiso requerido: {' o '.join(propia.permisos)}")
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=503, detail="El asistente no está configurado en este ambiente")
    if propia:
        desde = datetime.combine(hoy_en_uruguay(), hora.min, tzinfo=URUGUAY)
        if await usos_de_hoy(db, current_user.id, propia.feature, desde) >= LUCIA_POR_DIA:
            raise HTTPException(status_code=429, detail="Por hoy ya hablamos un montón. Mañana seguimos.")

    try:
        result = await chat_cenefas.consultar(
            payload.mensaje,
            [h.model_dump() for h in payload.historial],
            payload.contexto,
            db,
            current_user.id,
            filas=payload.filas,
            usuario=current_user,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        logger.error("consultar_a_lucia: error — %s", exc, exc_info=True)
        raise HTTPException(status_code=502, detail="No pude procesar tu consulta en este momento")

    await db.commit()  # persiste el ai_usage_log acumulado + cualquier descripción guardada por la tool
    return {"respuesta": result["respuesta"], "usage": resumir_usage(result["usage_items"])}


# ---------------------------------------------------------------------------
# Pantalla de mapeo
# ---------------------------------------------------------------------------

@router.post("/columnas")
@limiter.limit("20/minute")
async def columnas(
    request: Request,
    excel: UploadFile = File(...),
    _: User = Depends(require_permission("cenefas.convertidor.view")),
    db: AsyncSession = Depends(get_db),
):
    """Columnas del archivo subido, para armar la pantalla de mapeo.

    Se llama ANTES de convertir: la persona necesita ver qué columnas trae su
    archivo para decir a cuál corresponde cada variable. Devuelve también un
    par de valores de muestra por columna, que es lo que en la práctica
    permite reconocerla cuando el nombre no dice nada ("COMENTARIOS2").

    Devuelve TODAS las hojas, cada una con sus columnas. Un boceto real trae
    varias y son listados distintos: el export crudo de gestión, el "Frente"
    curado a mano y el "Dorso". Hasta 08/2026 se leía la primera y punto, así
    que un archivo de tres hojas se convertía por la que no era y nadie se
    enteraba hasta mirar el resultado.

    Una hoja que no se puede leer no rompe el pedido: viaja con su `error` y
    las demás se devuelven igual. Solo se falla si NINGUNA sirve.
    """
    excel_bytes = await read_limited(excel, "El Excel")
    try:
        nombres = listar_hojas(excel_bytes, excel.filename or "")
    except ConvertidorParseError as e:
        # Vacío o que no es un Excel: el motivo ya viene en castellano (H-203).
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("convertidor columnas: %s", e, exc_info=True)
        raise HTTPException(status_code=400, detail=f"No pude leer el archivo: {e}")

    def _columnas_de(filas: list, header_idx: int) -> list[dict]:
        header = filas[header_idx]
        muestras = filas[header_idx + 1: header_idx + 6]
        salida = []
        for i, celda in enumerate(header):
            nombre = str(celda).strip() if celda is not None else ""
            if not nombre:
                continue
            valores = [
                str(f[i]).strip() for f in muestras
                if i < len(f) and f[i] is not None and str(f[i]).strip()
            ]
            # El col_idx ya se calculaba y se tiraba. Se devuelve desde 09/2026
            # porque el aviso de formato largo (ver _formato_largo_de) trabaja
            # por índice de columna y no por nombre: un export de gestión puede
            # traer el mismo encabezado repetido, y ahí el nombre solo no alcanza
            # para saber de cuál se está hablando. Es aditivo: lo que ya leía
            # `nombre` y `muestras` no se entera.
            salida.append({"nombre": nombre, "muestras": valores[:3], "col_idx": i})
        return salida

    def _formato_largo_de(filas: list, header_idx: int, col_map: dict[int, str]) -> dict | None:
        """¿Esta hoja viene en formato largo, una fila por producto y por sucursal?

        El export real de stock que pasó Ivan (15/09/2026) trae 4.772 filas con
        CODIGO que son 273 productos repetidos en 18 sucursales, con el nombre de
        la sucursal como VALOR de la columna `sucursal`. El Convertidor hace UNA
        cenefa por producto, así que al convertir esas filas se juntan (ver
        juntar_filas_por_producto) -- y la pantalla de mapeo tiene que poder
        avisarlo ANTES, porque ver 4.772 y después 273 sin explicación parece un
        archivo que se perdió por el camino.

        Se calcula acá y no con parse_input_excel: parsear el archivo entero
        cuesta lo mismo que convertirlo, y esta ruta corre para TODAS las hojas
        del archivo. Con los dos índices de columna alcanza, y la pasada sobre
        las filas solo se hace en las hojas que tienen columna `sucursal` -- un
        listado de oferta de los de siempre no paga nada.

        None cuando la hoja no trae esa columna, o la trae toda vacía: en los dos
        casos no hay nada que juntar y no hay nada que avisar.
        """
        idx_sucursal = next((i for i, campo in col_map.items() if campo == "sucursal"), None)
        idx_codigo = next((i for i, campo in col_map.items() if campo == "codigo"), None)
        if idx_sucursal is None or idx_codigo is None:
            return None

        sucursales: list[str] = []
        vistas: set[str] = set()
        productos: set[str] = set()
        filas_con_codigo = 0
        for f in filas[header_idx + 1:]:
            # Mismo criterio de "esto es una fila" que parse_input_excel: sin
            # CODIGO legible la fila no existe. No es teoría: el export de Ivan
            # termina con una fila entera en blanco que openpyxl igual reporta, y
            # contándola el aviso diría 4.773 filas y 274 productos (el vacío
            # cuenta como uno más) mientras la grilla muestra 4.772 y 273. Dos
            # números distintos para lo mismo es justo lo que este aviso viene a
            # evitar.
            if idx_codigo >= len(f):
                continue
            codigo = normalize_sku(f[idx_codigo])
            if not codigo:
                continue
            filas_con_codigo += 1
            productos.add(codigo)
            suc = str(f[idx_sucursal]).strip() if idx_sucursal < len(f) and f[idx_sucursal] is not None else ""
            if suc and suc not in vistas:
                vistas.add(suc)
                sucursales.append(suc)
        if not sucursales:
            return None
        # En orden de aparición, igual que el resumen del juntado: es el orden en
        # que gestión escribe las sucursales y el que la persona espera leer.
        return {"filas": filas_con_codigo, "productos": len(productos), "sucursales": sucursales}

    hojas_out: list[dict] = []
    for indice, nombre_hoja in enumerate(nombres):
        try:
            filas = leer_filas(excel_bytes, excel.filename or "", indice)
        except Exception as e:
            hojas_out.append({
                "indice": indice, "nombre": nombre_hoja, "columnas": [],
                # None pero PRESENTE: la hoja ilegible viaja igual en el listado
                # y el front lee `formato_largo` de cada hoja para decidir si
                # muestra el aviso. Que en una falte la clave rompe la pantalla
                # entera por una hoja que ni siquiera se puede usar.
                "formato_largo": None,
                "total_filas": 0, "error": f"No pude leer la hoja: {e}",
            })
            continue

        header_idx = detectar_fila_headers(filas)
        if header_idx is None:
            hojas_out.append({
                "indice": indice, "nombre": nombre_hoja, "columnas": [],
                "formato_largo": None,  # ver el comentario de la rama de arriba
                "total_filas": 0,
                "error": "No encontré una columna 'CODIGO' reconocible en las primeras filas",
            })
            continue

        # Filas con algo escrito, no la distancia hasta el final de la hoja:
        # openpyxl reporta como usadas las filas que solo tienen formato, y una
        # hoja vacía con estilos aparecía con cientos de filas fantasma.
        con_datos = sum(
            1 for f in filas[header_idx + 1:]
            if any(v is not None and str(v).strip() for v in f)
        )
        cols = _columnas_de(filas, header_idx)
        reconocidos = await campos_reconocidos(filas[header_idx], db)

        # El stock por sucursal no viene en columnas (pedido de Ivan, 15/09/2026):
        # hasta que llegó el export real se suponía una columna por sucursal y se
        # detectaban por el nombre del encabezado contra una lista de sucursales.
        # El archivo de verdad es formato LARGO -- una fila por producto y por
        # sucursal, con la sucursal como valor -- así que no hay nada que detectar
        # por nombre ni nada que tildar: el formato se reconoce solo. Lo único que
        # queda es avisarlo, con la misma doctrina que oferta_con_precios: el
        # backend detecta, la pantalla avisa, la persona decide.
        #
        # El col_map sale de los alias fijos, que es donde vive `sucursal` desde
        # esta misma vuelta. Un export que titule esa columna distinto no dispara
        # el aviso hasta que la persona la mapee a mano en la pantalla -- el
        # mismo camino que cualquier otra columna que gestión renombra.
        col_map, _codigo = _mapear_columnas(filas[header_idx])
        formato_largo = _formato_largo_de(filas, header_idx, col_map)

        # La columna OFERTA trae precios en vez del titular de la mecánica. Pasa
        # cuando alguien edita el Excel a mano, y el Convertidor la seguía
        # leyendo como titular: la mecánica quedaba sin parsear y el precio que
        # estaba ahí no lo usaba nadie. Se avisa acá, que es el único momento del
        # flujo en que alguien está mirando las columnas, con los valores que lo
        # delatan -- y la persona decide, porque cuál es el precio de oferta
        # cuando hay una columna PRECIO y además una OFERTA con números es una
        # pregunta de negocio, no de código.
        #
        # Se usan más filas de muestra que las 3 que se muestran en pantalla: con
        # tres valores, dos vacíos dejan la señal en uno solo.
        aviso = None
        if "oferta" in reconocidos:
            idx_oferta = next(
                (i for i, celda in enumerate(filas[header_idx])
                 if celda is not None and _INPUT_ALIASES.get(_norm(celda)) == "oferta"),
                None,
            )
            if idx_oferta is not None:
                # OFERTADET y PRECIO de las mismas filas, para no avisar por el
                # formato normal de gestión (ver oferta_trae_precios).
                def _idx_de(campo):
                    return next(
                        (i for i, celda in enumerate(filas[header_idx])
                         if celda is not None and _INPUT_ALIASES.get(_norm(celda)) == campo),
                        None,
                    )
                idx_det, idx_precio = _idx_de("ofertaDet"), _idx_de("precio")
                def _celda(f, idx):
                    if idx is None:
                        return None
                    return str(f[idx]).strip() if idx < len(f) and f[idx] is not None else ""
                ventana = [
                    f for f in filas[header_idx + 1: header_idx + 1 + _MUESTRAS_PARA_IA]
                    if idx_oferta < len(f) and f[idx_oferta] is not None and str(f[idx_oferta]).strip()
                ]
                muestras = [str(f[idx_oferta]).strip() for f in ventana]
                if oferta_trae_precios(
                    muestras,
                    [_celda(f, idx_det) for f in ventana],
                    [_celda(f, idx_precio) for f in ventana],
                ):
                    aviso = {
                        "columna": str(filas[header_idx][idx_oferta]).strip(),
                        "campo_actual": "oferta",
                        "campo_propuesto": "precio",
                        "muestras": muestras[:5],
                    }

        hojas_out.append({
            "indice": indice, "nombre": nombre_hoja,
            "columnas": cols,
            # Qué campos de entrada ya resuelve el Convertidor solo en ESTA hoja.
            # Es por hoja y no del archivo: un boceto real trae el export crudo y
            # una hoja curada a mano, y no traen las mismas columnas.
            "campos_reconocidos": sorted(reconocidos),
            # null si la columna OFERTA está bien. Ver el bloque de arriba.
            "oferta_con_precios": aviso,
            # {filas, productos, sucursales} -- null si esta hoja no viene en
            # formato largo, que es el caso normal. Va por hoja y no del archivo
            # por lo mismo que campos_reconocidos: el export crudo y la hoja
            # curada a mano no traen las mismas columnas.
            "formato_largo": formato_largo,
            "total_filas": con_datos, "error": None,
        })

    utiles = [h for h in hojas_out if h["error"] is None]
    if not utiles:
        raise HTTPException(
            status_code=400,
            detail="No encontré una columna 'CODIGO' reconocible en ninguna hoja "
                   "— verificá que sea el export crudo de gestión.",
        )

    # La sugerida es la primera que TRAE FILAS: en los bocetos reales la última
    # hoja suele estar vacía (solo encabezados) y no sirve para arrancar.
    con_filas = [h for h in utiles if h["total_filas"] > 0]
    sugerida = (con_filas or utiles)[0]

    return {
        "hojas": hojas_out,
        "hoja_sugerida": sugerida["indice"],
        # Compat: lo que el front leía cuando solo existía una hoja.
        "columnas": sugerida["columnas"],
        "variables_mapeables": list(VARIABLES_MAPEABLES),
        "campos_reconocidos": sugerida.get("campos_reconocidos", []),
        # Compat: el aviso de la hoja sugerida (el detalle por hoja va en `hojas`).
        "oferta_con_precios": sugerida.get("oferta_con_precios"),
        # Compat: el aviso de formato largo de la hoja sugerida (el detalle por
        # hoja va en `hojas`), mismo criterio que la línea de arriba.
        "formato_largo": sugerida.get("formato_largo"),
        # Los campos a los que se puede reasignar una columna, con su explicación.
        # Salen del mismo diccionario que usa Lucía para clasificar columnas, así
        # la lista no se duplica en el frontend.
        "campos_asignables": _CAMPOS_SUGERIBLES,
        # Qué variable mapeable deja de pedirse cuando tal campo de entrada ya
        # vino reconocido. Viaja desde el backend para que el frontend no tenga
        # que saber de dónde sale cada variable calculada: hoy es una sola
        # (tipoOferta sale de la columna OFERTA leída junto con OFERTADET, ver
        # construir_variables) y si mañana hay otra se agrega acá.
        "resuelta_por_campo": {"tipoOferta": "oferta"},
        "total_filas": sugerida["total_filas"],
    }


# ---------------------------------------------------------------------------
# Mecánicas que el motor no reconoce
# ---------------------------------------------------------------------------


class MecanicaItem(BaseModel):
    ofertaDet: str = ""
    oferta: str = ""


class SugerirMecanicaRequest(BaseModel):
    rows: list[MecanicaItem]


@router.post("/mecanica/sugerir-ia")
@limiter.limit("5/minute")
async def sugerir_mecanica_ia(
    request: Request,
    payload: SugerirMecanicaRequest,
    current_user: User = Depends(require_permission("ai.cenefas")),
    db: AsyncSession = Depends(get_db),
):
    """Los OFERTADET que el motor no reconoce, con la propuesta de Lucía.

    Se agrupa por tipo, no por fila: un listado puede traer cuarenta filas con
    el mismo OFERTADET nuevo y es UNA sola pregunta. A Lucía se le pasan los
    ejemplos de la columna OFERTA de esas filas, que es lo que de verdad
    explica la mecánica.

    No aplica nada: devuelve sugerencias para confirmar."""
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=503, detail="La sugerencia con IA no está configurada en este ambiente")
    if not payload.rows:
        raise HTTPException(status_code=400, detail="No hay filas para revisar")

    # Solo lo que el codigo NO resuelve. Un OFERTADET que familia_de_ofertadet
    # ya sabe leer no tiene nada que preguntar.
    porTipo: dict[str, dict] = {}
    for r in payload.rows[:_ROWS_MAX_PER_REQUEST]:
        det = (r.ofertaDet or "").strip()
        if not det or familia_de_ofertadet(det) is not None:
            continue
        norm = _norm(det)
        entrada = porTipo.setdefault(norm, {
            "ofertadet_norm": norm, "ofertadet_display": det, "ejemplos_oferta": [],
        })
        ofe = (r.oferta or "").strip()
        if ofe and ofe not in entrada["ejemplos_oferta"] and len(entrada["ejemplos_oferta"]) < 6:
            entrada["ejemplos_oferta"].append(ofe)

    if not porTipo:
        return {"sugerencias": [], "ya_aprendidas": [], "errores": [], "familias": _FAMILIAS_EXPLICADAS}

    # Lo ya confirmado se informa aparte, sin gastar una llamada: sirve para
    # entender POR QUE un OFERTADET raro igual funciono.
    aprendidas = {
        a.ofertadet_norm: a
        for a in (await db.execute(
            select(CenefaOfertadetAlias)
            .where(CenefaOfertadetAlias.ofertadet_norm.in_(porTipo.keys()))
        )).scalars().all()
    }
    pendientes = [v for k, v in porTipo.items() if k not in aprendidas]

    resultado = await sugerir_familia_mecanica(pendientes, db, current_user.id)
    try:
        await db.commit()  # solo el ai_usage_log -- ver el comentario en generar_descripciones_ia
    except Exception as exc:
        logger.warning("sugerir_familia_mecanica route: no se pudo guardar el ai_usage_log — %s", exc)
        await db.rollback()
    return {
        "sugerencias":   resultado["sugerencias"],
        "ya_aprendidas": [
            {"ofertadet_norm": a.ofertadet_norm,
             "ofertadet_display": a.ofertadet_display or a.ofertadet_norm,
             "familia": a.familia}
            for a in aprendidas.values()
        ],
        "errores":  resultado["errores"],
        "familias": _FAMILIAS_EXPLICADAS,
    }


class MecanicaConfirmada(BaseModel):
    ofertadet_norm: str = Field(min_length=1, max_length=120)
    ofertadet_display: str = Field(default="", max_length=255)
    familia: str
    # Lo que había sugerido Lucía y los ejemplos de OFERTA que vio. Solo cuenta
    # si vino: si la persona eligió otra familia, se le anota para que aprenda.
    sugerida: str | None = Field(default=None, max_length=60)
    ejemplos_oferta: list[str] = Field(default_factory=list, max_length=6)

    @field_validator("familia")
    @classmethod
    def _familia_conocida(cls, v: str) -> str:
        if v not in FAMILIAS_MECANICA:
            raise ValueError(f"Familia desconocida: {v!r}")
        return v


class ConfirmarMecanicaRequest(BaseModel):
    mecanicas: list[MecanicaConfirmada]


@router.post("/mecanica/confirmar-alias")
async def confirmar_alias_mecanica(
    payload: ConfirmarMecanicaRequest,
    current_user: User = Depends(require_permission("cenefas.edit")),
    db: AsyncSession = Depends(get_db),
):
    """Guarda las confirmaciones. Desde acá ese OFERTADET lo resuelve el
    código, igual que los que están hardcodeados, solo que aprendido — y no
    vuelve a pasar por IA nunca.

    A diferencia de los alias de columna, acá no hay respuesta nula:
    "sin_mecanica" ES la respuesta para lo que no anuncia nada."""
    if not payload.mecanicas:
        raise HTTPException(status_code=400, detail="No hay nada que confirmar")

    stmt = pg_insert(CenefaOfertadetAlias).values([
        {"ofertadet_norm": m.ofertadet_norm, "familia": m.familia,
         "ofertadet_display": m.ofertadet_display or m.ofertadet_norm,
         "confirmado_por": current_user.id}
        for m in payload.mecanicas
    ])
    await db.execute(stmt.on_conflict_do_update(
        index_elements=["ofertadet_norm"],
        set_={"familia": stmt.excluded.familia,
              "ofertadet_display": stmt.excluded.ofertadet_display,
              "confirmado_por": stmt.excluded.confirmado_por},
    ))
    await db.commit()
    # Recién después de guardar: lo que se corrigió le llega a Lucía (mecanica_corregida).
    for m in payload.mecanicas:
        detalle = correcciones.mecanica_corregida(
            m.ofertadet_display or m.ofertadet_norm, m.sugerida, m.familia, m.ejemplos_oferta)
        if detalle:
            await agentes.senal("cenefas", "mecanica_corregida", detalle, current_user.id)
    return {"guardados": len(payload.mecanicas)}


# ---------------------------------------------------------------------------
# Bebidas con alcohol que no se nombran por tipo
# ---------------------------------------------------------------------------


class AlcoholItem(BaseModel):
    row_id: int
    codigo: str = ""
    descripcion: str = ""
    nombreArticulo: str = ""


class DetectarAlcoholRequest(BaseModel):
    rows: list[AlcoholItem]


@router.post("/alcohol/detectar-ia")
@limiter.limit("5/minute")
async def detectar_alcohol_ia(
    request: Request,
    payload: DetectarAlcoholRequest,
    current_user: User = Depends(require_permission("ai.cenefas")),
    db: AsyncSession = Depends(get_db),
):
    """Bebidas con alcohol entre las filas que el chequeo por TIPO no reconoció.

    Solo se le pregunta por lo que `es_alcohol()` dejó pasar: una cerveza ya está
    resuelta por código, gratis y sin margen de error, y no tiene sentido gastar
    una llamada en confirmarla.

    Devuelve sugerencias. La leyenda no se agrega sola."""
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=503, detail="La detección con IA no está configurada en este ambiente")
    if not payload.rows:
        raise HTTPException(status_code=400, detail="No hay filas para revisar")

    # El filtro por tipo se aplica ACA y no en el cliente: es la misma funcion
    # que despues decide la leyenda al generar, asi que no puede haber dos
    # criterios distintos.
    pendientes = [
        r.model_dump() for r in payload.rows[:_ROWS_MAX_PER_REQUEST]
        if not es_alcohol(r.descripcion, r.nombreArticulo)
    ]
    ya_reconocidas = len(payload.rows) - len(pendientes)

    resultado = await detectar_alcohol(pendientes, db, current_user.id)
    await db.commit()
    return {
        "alcohol":         resultado["alcohol"],
        "errores":         resultado["errores"],
        "revisadas":       len(pendientes),
        "ya_reconocidas":  ya_reconocidas,
        "leyenda":         LEGAL_ALCOHOL,
    }


# Acá vivía POST /categorias/detectar-ia: se borró el 15/09/2026 porque la categoría sale de la columna dsc_subfamilia del listado y no hay nada que deducir.


# ---------------------------------------------------------------------------
# Grupos unificados: varios SKU, un solo cartel
# ---------------------------------------------------------------------------


class PropuestaDeLucia(BaseModel):
    """El grupo tal como lo propuso Lucía, antes de que la persona lo tocara."""
    skus: list[str] = Field(default_factory=list, max_length=200)
    # Las redacciones que ofreció para el cartel (2 o 3, o la única que hubo).
    opciones: list[str] = Field(default_factory=list, max_length=5)


class GrupoUnificadoIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=150)
    descripcion: str = Field(min_length=1, max_length=300)
    skus: list[str] = Field(min_length=2)
    # Solo cuando el grupo sale de una propuesta de Lucía (unificar variantes, o
    # la descripción de un par M/A): si la persona sacó o sumó productos, o
    # reescribió el cartel, ella lo revisa para aprender.
    propuesta: PropuestaDeLucia | None = None


@router.post("/grupos-unificados", status_code=201)
async def crear_grupo_unificado(
    payload: GrupoUnificadoIn,
    current_user: User = Depends(require_permission("cenefas.edit")),
    db: AsyncSession = Depends(get_db),
):
    """Guarda el grupo por su CONJUNTO de SKU, sin tocar las descripciones
    individuales de cada uno: esas son las que permiten rearmar el texto cuando
    mañana venga solo una parte del grupo."""
    try:
        grupo = await guardar_grupo_unificado(
            db, nombre=payload.nombre, descripcion=payload.descripcion,
            skus=payload.skus, user_id=current_user.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    await db.commit()
    if payload.propuesta is not None:
        for tipo, detalle in correcciones.grupo_corregido(
            payload.nombre, payload.skus, payload.descripcion,
            payload.propuesta.skus, payload.propuesta.opciones,
        ):
            await agentes.senal("cenefas", tipo, detalle, current_user.id)
    return {"id": str(grupo.id), "nombre": grupo.nombre, "skus": grupo.skus}


@router.post("/grupos-unificados/buscar")
async def buscar_grupos_unificados(
    payload: dict,
    _: User = Depends(require_permission("cenefas.convertidor.view")),
    db: AsyncSession = Depends(get_db),
):
    """Grupos guardados que tocan los SKU de la grilla actual.

    Los `completo: false` son el caso que importa: la promo trae parte del
    grupo, así que su descripción guardada menciona productos que hoy no están
    en oferta y NO se puede reusar tal cual."""
    skus = [str(x) for x in (payload.get("skus") or [])][:500]
    grupos = await grupos_para_skus(db, skus)
    return {
        "grupos":    grupos,
        "parciales": [g for g in grupos if not g["completo"]],
    }


# Declarado ANTES de /grupos-unificados/{grupo_id}: con el path param tipado
# UUID, un GET /grupos-unificados/export matchearía primero esa ruta y daría
# 422 en vez de llegar acá.
@router.get("/grupos-unificados/export")
async def export_grupos_unificados(
    request: Request,
    current_user: User = Depends(require_any_permission("cenefas.convertidor.view", "cenefas.diccionario")),
    db: AsyncSession = Depends(get_db),
):
    """Excel con TODOS los grupos unificados — la solapa Plurales del
    Diccionario, para revisarla o editarla afuera."""
    grupos = (await db.execute(
        select(CenefaGrupoUnificado).order_by(CenefaGrupoUnificado.nombre)
    )).scalars().all()
    filas = [
        # updated_at como texto: openpyxl rechaza datetimes con tzinfo y la
        # columna es DateTime(timezone=True).
        (g.nombre, g.descripcion, ", ".join(g.skus), len(g.skus),
         g.updated_at.date().isoformat() if g.updated_at else "")
        for g in grupos
    ]
    xlsx = _diccionario_xlsx(
        "Plurales",
        ["Nombre del grupo", "Descripción del cartel", "SKUs", "Cantidad", "Actualizado"],
        filas,
        anchos=[30, 60, 44, 10, 14],
    )
    from datetime import date as _date
    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.diccionario.export", resource="cenefa_grupo_unificado",
        details={"tipo": "plurales", "filas": len(filas)}, ip_address=_client_ip(request),
    ))
    await db.commit()
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="diccionario_plurales_{_date.today().isoformat()}.xlsx"'},
    )


@router.get("/grupos-unificados")
async def listar_grupos_unificados(
    q: str | None = Query(None, description="Busca por nombre, descripción o SKU"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _: User = Depends(require_any_permission("cenefas.convertidor.view", "cenefas.diccionario")),
    db: AsyncSession = Depends(get_db),
):
    """La solapa Plurales del Diccionario: los grupos de varios SKU que
    comparten un cartel. Viven en su propia tabla y NUNCA pisan las
    descripciones singulares (regla del 2026-08-28)."""
    stmt = select(CenefaGrupoUnificado)
    count_stmt = select(func.count()).select_from(CenefaGrupoUnificado)
    if q:
        like = f"%{q.strip()}%"
        filtro = or_(
            CenefaGrupoUnificado.nombre.ilike(like),
            CenefaGrupoUnificado.descripcion.ilike(like),
            # func.array_to_string para buscar un SKU adentro del ARRAY
            func.array_to_string(CenefaGrupoUnificado.skus, " ").ilike(like),
        )
        stmt = stmt.where(filtro)
        count_stmt = count_stmt.where(filtro)
    total = (await db.execute(count_stmt)).scalar_one()
    grupos = (await db.execute(
        stmt.order_by(CenefaGrupoUnificado.nombre).offset(offset).limit(limit)
    )).scalars().all()
    return {
        "items": [
            {
                "id":          str(g.id),
                "nombre":      g.nombre,
                "descripcion": g.descripcion,
                "skus":        g.skus,
                "updated_at":  g.updated_at.isoformat() if g.updated_at else None,
            }
            for g in grupos
        ],
        "total": total,
    }


class GrupoUnificadoUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=150)
    descripcion: str | None = Field(default=None, min_length=1, max_length=300)


@router.patch("/grupos-unificados/{grupo_id}")
async def update_grupo_unificado(
    grupo_id: uuid.UUID,
    payload: GrupoUnificadoUpdate,
    current_user: User = Depends(require_any_permission("cenefas.edit", "cenefas.diccionario")),
    db: AsyncSession = Depends(get_db),
):
    grupo = await db.get(CenefaGrupoUnificado, grupo_id)
    if grupo is None:
        raise HTTPException(status_code=404, detail="Grupo no encontrado")
    if payload.nombre is not None:
        grupo.nombre = payload.nombre.strip()
    if payload.descripcion is not None:
        grupo.descripcion = payload.descripcion.strip()
    await db.commit()
    return {"id": str(grupo.id), "nombre": grupo.nombre, "descripcion": grupo.descripcion, "skus": grupo.skus}


@router.delete("/grupos-unificados/{grupo_id}", status_code=204)
async def borrar_grupo_unificado(
    grupo_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_any_permission("cenefas.edit", "cenefas.diccionario")),
    db: AsyncSession = Depends(get_db),
):
    grupo = await db.get(CenefaGrupoUnificado, grupo_id)
    if grupo is None:
        raise HTTPException(status_code=404, detail="Grupo no encontrado")
    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.grupo.delete", resource="cenefa_grupo_unificado",
        resource_id=str(grupo_id), details={"nombre": grupo.nombre, "skus": grupo.skus},
        ip_address=_client_ip(request),
    ))
    await db.delete(grupo)
    await db.commit()


def _diccionario_xlsx(titulo: str, headers: list[str], filas: list[tuple], anchos: list[int]) -> bytes:
    """Workbook simple para las descargas del Diccionario — mismo estilo visual
    que la plantilla de cenefas (generate_template_bytes)."""
    import io as _io

    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = titulo
    header_fill = PatternFill("solid", fgColor="1E3A5F")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    for col, name in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(col)].width = anchos[col - 1]
    for r, fila in enumerate(filas, 2):
        for c, valor in enumerate(fila, 1):
            ws.cell(row=r, column=c, value=valor).alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"
    buf = _io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@router.get("/descripciones/export")
async def export_descripciones(
    request: Request,
    current_user: User = Depends(require_any_permission("cenefas.convertidor.view", "cenefas.diccionario")),
    db: AsyncSession = Depends(get_db),
):
    """Excel con TODO el catálogo singular — un SKU, una descripción de ESE
    producto (las claves combinadas se eliminaron el 2026-08-28)."""
    items = (await db.execute(
        select(SkuDescripcion).order_by(SkuDescripcion.descripcion)
    )).scalars().all()
    filas = [
        (i.sku, i.descripcion,
         i.updated_at.date().isoformat() if i.updated_at else "",
         # NULL = fila del seed original, nunca editada por una persona.
         "" if i.updated_by_id is None else str(i.updated_by_id))
        for i in items
    ]
    xlsx = _diccionario_xlsx(
        "Singulares",
        ["SKU", "Descripción", "Actualizado", "Editado por (id)"],
        filas,
        anchos=[16, 64, 14, 16],
    )
    from datetime import date as _date
    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.diccionario.export", resource="sku_descripcion",
        details={"tipo": "singulares", "filas": len(filas)}, ip_address=_client_ip(request),
    ))
    await db.commit()
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="diccionario_singulares_{_date.today().isoformat()}.xlsx"'},
    )


# ---------------------------------------------------------------------------
# Columnas sin reconocer: Lucía propone, la persona confirma
# ---------------------------------------------------------------------------
#
# Agregar un alias a mano cada vez que gestión inventa un nombre nuevo es una
# carrera que se pierde ("NOMBRE DE ARTICULO" con "de", "DESCRIPCIONES WEB" en
# plural, "precioOferta" como nombre de entrada...). Y una columna que no
# matchea se ignora EN SILENCIO, así que el problema aparece mucho después y
# disfrazado de otra cosa.
#
# Estas dos rutas cierran el circuito: la primera pregunta, la segunda aprende.


@router.post("/columnas/sugerir-ia")
@limiter.limit("5/minute")
async def sugerir_columnas_ia(
    request: Request,
    excel: UploadFile = File(...),
    hoja: str | None = Form(default=None),
    current_user: User = Depends(require_permission("ai.cenefas")),
    db: AsyncSession = Depends(get_db),
):
    """Las columnas que el sistema no reconoció, con la propuesta de Lucía.

    No aplica nada: devuelve sugerencias para confirmar. Lo que ya está
    aprendido en ConvertidorHeaderAlias no se vuelve a preguntar.

    `hoja` es la que se está mapeando. Sin esto miraba siempre la primera, y en
    un boceto de varias hojas eso significa proponerle a la persona las
    columnas de un listado distinto al que tiene delante."""
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=503, detail="La sugerencia con IA no está configurada en este ambiente")

    excel_bytes = await read_limited(excel, "El Excel")
    try:
        filas = leer_filas(excel_bytes, excel.filename or "", hoja)
    except ConvertidorParseError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"No pude leer el archivo: {e}")

    idx = detectar_fila_headers(filas)
    if idx is None:
        raise HTTPException(status_code=400, detail="No encontré una fila de encabezados reconocible")

    header = filas[idx]
    muestras_filas = filas[idx + 1: idx + 1 + _MUESTRAS_PARA_IA]

    # Solo las que NO resuelve el codigo. Las que ya matchean por nombre no
    # tienen nada que preguntar.
    candidatos: list[dict] = []
    # Los campos que OTRAS columnas de este mismo archivo ya resuelven. Se le
    # dicen a Lucía para que no proponga uno tomado: en una prueba real mapeó
    # "SUBCATEGORIA" -> comprador en un archivo que YA traía la columna
    # COMPRADOR, y confirmar eso aprende un alias que pisa una columna de
    # verdad, para siempre.
    ya_resueltos: set[str] = set()
    for celda in header:
        norm = _norm(celda) if celda is not None else ""
        if norm in _INPUT_ALIASES:
            ya_resueltos.add(_INPUT_ALIASES[norm])

    for i, celda in enumerate(header):
        nombre = str(celda).strip() if celda is not None else ""
        if not nombre:
            continue
        norm = _norm(nombre)
        if norm in _INPUT_ALIASES:
            continue
        vals = [str(f[i]).strip() for f in muestras_filas
                if i < len(f) and f[i] is not None and str(f[i]).strip()]
        candidatos.append({"header_norm": norm, "header_display": nombre, "muestras": vals[:6]})

    if not candidatos:
        return {"sugerencias": [], "ya_aprendidas": [], "errores": [], "campos": list(_CAMPOS_SUGERIBLES)}

    # Lo ya aprendido se informa aparte: sirve para que se vea POR QUE una
    # columna con nombre raro igual funciono, sin gastar una llamada a IA.
    aprendidas = {
        r.header_norm: r.field_name
        for r in (await db.execute(
            select(ConvertidorHeaderAlias)
            .where(ConvertidorHeaderAlias.header_norm.in_([c["header_norm"] for c in candidatos]))
        )).scalars().all()
    }
    pendientes = [c for c in candidatos if c["header_norm"] not in aprendidas]

    # Lo ya aprendido también cuenta como tomado: si una columna rara de este
    # archivo ya está confirmada como `precio`, otra no puede serlo.
    ya_resueltos |= set(aprendidas.values())
    resultado = await sugerir_campos_de_columnas(
        pendientes, db, current_user.id, sorted(ya_resueltos))
    await db.commit()   # persiste el ai_usage_log
    return {
        "sugerencias":   resultado["sugerencias"],
        "ya_aprendidas": [
            {"header_norm": k, "header_display": next(
                (c["header_display"] for c in candidatos if c["header_norm"] == k), k),
             "campo": v}
            for k, v in aprendidas.items()
        ],
        "errores": resultado["errores"],
        # LISTA de nombres, no el dict {campo: descripcion}: el frontend
        # declara campos: string[] y hace .map -- el dict volteaba la pantalla
        # del mapeo entera ("(intermediate value).map is not a function",
        # visto en produccion el 2026-08-29 cuando el analisis paso a correr
        # automatico y este camino dejo de ser opcional.
        "campos":  list(_CAMPOS_SUGERIBLES),
    }


class AliasConfirmado(BaseModel):
    header_norm: str = Field(min_length=1, max_length=120)
    # None = "esta columna no es ninguno de los campos". Se guarda igual: es una
    # respuesta valida y evita volver a preguntar por ese header.
    campo: str | None = None
    # Lo que había propuesto Lucía para esa columna (None también: «ninguno»).
    # Solo cuenta si vino: si la persona eligió otra cosa, ella lo revisa.
    sugerido: str | None = Field(default=None, max_length=60)

    @field_validator("campo")
    @classmethod
    def _campo_conocido(cls, v: str | None) -> str | None:
        if v is not None and v not in _CAMPOS_SUGERIBLES:
            raise ValueError(f"Campo desconocido: {v!r}")
        return v


class ConfirmarAliasRequest(BaseModel):
    aliases: list[AliasConfirmado]


@router.post("/columnas/confirmar-alias")
async def confirmar_alias_columnas(
    payload: ConfirmarAliasRequest,
    current_user: User = Depends(require_permission("cenefas.edit")),
    db: AsyncSession = Depends(get_db),
):
    """Guarda las confirmaciones. Desde acá en adelante esos encabezados los
    resuelve el código, igual que cualquier entrada de _INPUT_ALIASES, solo que
    aprendida en vez de hardcodeada — y no vuelven a pasar por IA nunca."""
    if not payload.aliases:
        raise HTTPException(status_code=400, detail="No hay nada que confirmar")

    stmt = pg_insert(ConvertidorHeaderAlias).values(
        [{"header_norm": a.header_norm, "field_name": a.campo} for a in payload.aliases]
    )
    await db.execute(stmt.on_conflict_do_update(
        index_elements=["header_norm"],
        set_={"field_name": stmt.excluded.field_name},
    ))
    await db.commit()
    for a in payload.aliases:
        if "sugerido" not in a.model_fields_set:
            continue
        detalle = correcciones.columna_corregida(a.header_norm, a.sugerido, a.campo)
        if detalle:
            await agentes.senal("cenefas", "columna_corregida", detalle, current_user.id)
    return {"guardados": len(payload.aliases)}


# ---------------------------------------------------------------------------
# Plantillas de mapeo
# ---------------------------------------------------------------------------

def _nombre_no_vacio(v: str) -> str:
    """Un nombre con solo espacios pasaba el min_length=1 y se guardaba vacío
    después del strip: quedaba un mapeo sin nombre en el menú (H-205)."""
    v = v.strip()
    if not v:
        raise ValueError("El nombre no puede quedar vacío")
    return v


class MapeoUpsert(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    destino: str | None = Field(default=None, max_length=50)
    mapeo: dict[str, str] = Field(default_factory=dict)
    valores: dict[str, str] = Field(default_factory=dict)

    @field_validator("nombre")
    @classmethod
    def _nombre(cls, v: str) -> str:
        return _nombre_no_vacio(v)

    @field_validator("mapeo", "valores")
    @classmethod
    def _solo_mapeables(cls, v: dict[str, str]) -> dict[str, str]:
        # Una variable fuera de la lista no tendría efecto (construir_variables
        # solo aplica las mapeables), así que se rechaza en vez de guardarla y
        # dejar a alguien esperando que funcione.
        desconocidas = set(v) - set(VARIABLES_MAPEABLES)
        if desconocidas:
            raise ValueError(f"Variables no mapeables: {sorted(desconocidas)}")
        return {k: val for k, val in v.items() if val and val.strip()}


@router.get("/mapeos")
async def listar_mapeos(
    destino: str | None = Query(None, description="Filtra por mundo; los sin destino salen siempre"),
    _: User = Depends(require_permission("cenefas.convertidor.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ConvertidorMapeo).order_by(ConvertidorMapeo.nombre)
    if destino:
        # Los mapeos sin destino sirven para cualquier mundo, así que
        # aparecen siempre -- filtrarlos obligaría a duplicar el mismo mapeo
        # una vez por mundo.
        stmt = stmt.where(
            or_(ConvertidorMapeo.destino == destino, ConvertidorMapeo.destino.is_(None))
        )
    result = await db.execute(stmt)
    return [
        {
            "id": str(m.id), "nombre": m.nombre, "destino": m.destino,
            "mapeo": m.mapeo, "valores": m.valores or {},
            "updated_at": m.updated_at.isoformat() if m.updated_at else None,
        }
        for m in result.scalars().all()
    ]


@router.post("/mapeos", status_code=201)
async def crear_mapeo(
    payload: MapeoUpsert,
    request: Request,
    current_user: User = Depends(require_permission("cenefas.convertidor.view")),
    db: AsyncSession = Depends(get_db),
):
    nombre = payload.nombre.strip()
    # Mismo nombre + mismo destino se pisa en vez de duplicar: el gesto real
    # es "guardá esto como 'Mundo Hogar'", y a la segunda vez se espera
    # actualizar, no terminar con dos entradas iguales en el menú.
    existente = (await db.execute(
        select(ConvertidorMapeo).where(
            ConvertidorMapeo.nombre == nombre,
            ConvertidorMapeo.destino.is_(None) if payload.destino is None
            else ConvertidorMapeo.destino == payload.destino,
        )
    )).scalar_one_or_none()

    if existente is not None:
        existente.mapeo = payload.mapeo
        existente.valores = payload.valores
        accion = "cenefas.mapeo.update"
        m = existente
    else:
        m = ConvertidorMapeo(
            nombre=nombre, destino=payload.destino, mapeo=payload.mapeo,
            valores=payload.valores, created_by=current_user.id,
        )
        db.add(m)
        accion = "cenefas.mapeo.create"

    await db.flush()
    # Guardar un mapeo es una persona diciendo "esta columna es esta variable".
    # Es la fuente más confiable que tiene el agente, así que se anota. Queda
    # como propuesta hasta que alguien la apruebe.
    try:
        await saber.aprender_de_mapeo(db, payload.mapeo, payload.destino)
    except Exception as e:                       # aprender nunca rompe guardar
        logger.warning("no se pudo aprender del mapeo: %s", e)
    db.add(AuditLog(
        user_id=current_user.id, action=accion, resource="convertidor_mapeo",
        resource_id=str(m.id), details={"nombre": nombre, "destino": payload.destino},
        ip_address=_client_ip(request),
    ))
    await db.commit()
    return {"id": str(m.id), "nombre": m.nombre, "destino": m.destino,
            "mapeo": m.mapeo, "valores": m.valores or {}}


@router.delete("/mapeos/{mapeo_id}", status_code=204)
async def borrar_mapeo(
    mapeo_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission("cenefas.convertidor.view")),
    db: AsyncSession = Depends(get_db),
):
    m = await db.get(ConvertidorMapeo, mapeo_id)
    if m is None:
        raise HTTPException(status_code=404, detail="Plantilla de mapeo no encontrada")
    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.mapeo.delete", resource="convertidor_mapeo",
        resource_id=str(mapeo_id), details={"nombre": m.nombre}, ip_address=_client_ip(request),
    ))
    await db.delete(m)
    await db.commit()


# ---------------------------------------------------------------------------
# Presets de banco con descuento (precioBanco = precioOferta × multiplicador)
# ---------------------------------------------------------------------------

class BancoPresetUpsert(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    multiplicador: float = Field(gt=0, allow_inf_nan=False)

    @field_validator("nombre")
    @classmethod
    def _nombre(cls, v: str) -> str:
        return _nombre_no_vacio(v)


@router.get("/bancos")
async def listar_bancos(
    _: User = Depends(require_permission("cenefas.convertidor.view")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ConvertidorBancoPreset).order_by(ConvertidorBancoPreset.nombre))
    return [
        {"id": str(b.id), "nombre": b.nombre, "multiplicador": b.multiplicador}
        for b in result.scalars().all()
    ]


@router.post("/bancos", status_code=201)
async def crear_banco(
    payload: BancoPresetUpsert,
    request: Request,
    current_user: User = Depends(require_permission("cenefas.convertidor.view")),
    db: AsyncSession = Depends(get_db),
):
    nombre = payload.nombre.strip()
    # Mismo nombre se pisa en vez de duplicar -- mismo criterio que /mapeos:
    # "guardá Scotia con 0,80" una segunda vez actualiza el multiplicador,
    # no deja dos "Scotia" en la lista.
    existente = (await db.execute(
        select(ConvertidorBancoPreset).where(ConvertidorBancoPreset.nombre == nombre)
    )).scalar_one_or_none()

    if existente is not None:
        existente.multiplicador = payload.multiplicador
        accion = "cenefas.banco_preset.update"
        b = existente
    else:
        b = ConvertidorBancoPreset(
            nombre=nombre, multiplicador=payload.multiplicador, created_by=current_user.id,
        )
        db.add(b)
        accion = "cenefas.banco_preset.create"

    await db.flush()
    db.add(AuditLog(
        user_id=current_user.id, action=accion, resource="convertidor_banco_preset",
        resource_id=str(b.id), details={"nombre": nombre, "multiplicador": payload.multiplicador},
        ip_address=_client_ip(request),
    ))
    await db.commit()
    return {"id": str(b.id), "nombre": b.nombre, "multiplicador": b.multiplicador}


@router.delete("/bancos/{banco_id}", status_code=204)
async def borrar_banco(
    banco_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission("cenefas.convertidor.view")),
    db: AsyncSession = Depends(get_db),
):
    b = await db.get(ConvertidorBancoPreset, banco_id)
    if b is None:
        raise HTTPException(status_code=404, detail="Preset de banco no encontrado")
    db.add(AuditLog(
        user_id=current_user.id, action="cenefas.banco_preset.delete", resource="convertidor_banco_preset",
        resource_id=str(banco_id), details={"nombre": b.nombre}, ip_address=_client_ip(request),
    ))
    await db.delete(b)
    await db.commit()


# Guarda contra el desfasaje silencioso: ConvertidorRowIn enumera las variables
# a mano y `extra="ignore"` hace que una que falte se descarte sin ruido al
# exportar. Ya pasó con tipoOferta. Si vuelve a desincronizarse, esto falla al
# importar el módulo en vez de bajar un Excel al que le falta una columna.
_campos_modelo = set(ConvertidorRowIn.model_fields) | {"año"}
_faltan_en_modelo = set(ORDEN_EXPORT) - _campos_modelo
assert not _faltan_en_modelo, (
    f"ConvertidorRowIn quedó desincronizado de ORDEN_EXPORT: faltan {sorted(_faltan_en_modelo)}. "
    "Sin esos campos, el Excel del Convertidor sale sin esas columnas y nadie se entera."
)
