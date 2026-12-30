"""Valentina lee una factura (PDF o foto) y extrae sus datos. Primer uso de
bloques `document` de Claude en este repo -- no había precedente de mandarle
un PDF directo al modelo. Se fuerza tool_choice a una sola tool para que la
respuesta sea siempre el JSON estructurado que espera el flujo de revisión
(ver facturacion/documentos.py), en vez de parsear texto libre.

Facturas en foto (Ivan, 30/12/2026): JPG, PNG o WEBP, con el mismo flujo. La
foto va como bloque `image` en vez de `document`, en el mismo pedido (una
lectura por factura, como el PDF). Antes se endereza (EXIF) y se achica a
LADO_MAXIMO_FOTO: el modelo no ve más que eso, y la API no acepta imágenes de
más de 5 MB (una foto del teléfono puede pesar 15). HEIC no: Pillow no lo
abre sin instalar otra librería; el iPhone la convierte sola a JPG al
elegirla desde el navegador. La foto original queda guardada tal cual en el
documento (auditoría y vista previa)."""
import asyncio
import base64
import io

import anthropic

from app.core.config import settings
from app.services.ai_usage_service import log_ai_usage
from app.services import agentes

_MODEL = settings.MODELO_IA  # el de toda la familia -- ver MODELO_IA en config.py
_META = ("anthropic", _MODEL)

# Las fotos que lee Valentina (lo que entiende la API, menos el GIF: una factura no viene en GIF).
TIPOS_DE_FOTO = ("image/jpeg", "image/png", "image/webp")
# El lado mayor con que va la foto: el máximo que ve Sonnet 5 (alta resolución, 2576 px). Más grande, la
# API la achica igual; más chica, se pierde la letra chica de una factura.
LADO_MAXIMO_FOTO = 2576
# La API rechaza imágenes de más de 5 MB (en base64 crecen un tercio): con 3,5 MB de bytes queda margen.
MAX_BYTES_FOTO_IA = 3_500_000
# Más que esto no se abre: 60 MP son ~180 MB en memoria (el servidor tiene 2 GB). Un teléfono saca de 12 a 50.
MAX_PIXELES_FOTO = 60_000_000

_INSTRUCCION_EXTRACCION = """
Te paso una factura de un proveedor/marca, en PDF o en una foto. Extraé sus
datos con la tool registrar_extraccion_factura.

Si es una foto, puede venir torcida, con sombras o cortada: leé lo que se ve
y, si algún dato clave no se lee bien, decilo en notas y bajá la confianza.
No completes con lo que te imaginás que dice.

- tipo_sugerido: "canje" solo si el documento menciona explícitamente un
  trueque/canje/permuta (ej. "nota de canje", "canje publicitario", pago en
  especie). Si es una factura de compra/venta normal, es "movimiento".
- monto: el importe total de la factura, en número (sin separador de miles,
  punto como separador decimal).
- moneda: el símbolo tal cual aparece ("$", "UYU", "U$S", "USD", etc.) — si
  no lo encontrás, poné "UYU".
- fecha: la fecha de emisión de la factura, en formato YYYY-MM-DD.
- cuenta_sugerida: a cuál de las cuentas de la empresa pertenece esta
  factura (lista de opciones en la tool) — buscá cualquier señal en el
  documento que la identifique (razón social/RUT, local, código de compra,
  membrete, etc.). Si no hay ninguna señal clara, NO la completes — mejor
  dejarla sin definir que adivinar mal.
- confianza: "alta" si todos los campos clave (proveedor, monto, fecha)
  están claros y sin ambigüedad en el documento; "media" si tuviste que
  inferir alguno; "baja" si el PDF o la foto vienen borrosos, incompletos,
  o no parece una factura.
- notas: cualquier cosa que la persona que revise esto debería confirmar a
  mano (campo dudoso, texto ilegible, más de un monto posible, cuenta
  incierta, etc.) — dejalo vacío si no hay nada que aclarar.
- vigencia_desde/vigencia_hasta: completalos solo si el documento es un
  canje con un período de vigencia explícito.
""".strip()

_PROPERTIES_BASE = {
    "tipo_sugerido": {"type": "string", "enum": ["movimiento", "canje"]},
    "proveedor_marca": {"type": "string", "description": "Nombre del proveedor/marca que emite la factura"},
    "concepto": {"type": "string", "description": "Breve descripción de qué es la factura"},
    "monto": {"type": "number"},
    "moneda": {"type": "string"},
    "fecha": {"type": "string", "description": "YYYY-MM-DD"},
    "numero_factura": {"type": "string"},
    "vigencia_desde": {"type": "string", "description": "YYYY-MM-DD, solo si es un canje con vigencia"},
    "vigencia_hasta": {"type": "string", "description": "YYYY-MM-DD, solo si es un canje con vigencia"},
    "confianza": {"type": "string", "enum": ["alta", "media", "baja"]},
    "notas": {"type": "string"},
}
_REQUIRED_BASE = ["tipo_sugerido", "proveedor_marca", "concepto", "monto", "moneda", "fecha", "confianza"]


def _construir_tools(cuentas_activas: list[str]) -> list[dict]:
    """cuenta_sugerida como enum de las cuentas activas -- si no hay ninguna
    cuenta creada todavía, se omite el campo entero (un enum vacío no es
    válido). Nunca va en `required`: Valentina debe poder dejarla sin definir
    si no encuentra ninguna señal en el documento (ver instrucción)."""
    properties = dict(_PROPERTIES_BASE)
    if cuentas_activas:
        properties["cuenta_sugerida"] = {
            "type": "string",
            "enum": cuentas_activas,
            "description": "A cuál cuenta pertenece esta factura, solo si hay una señal clara en el documento.",
        }
    return [{
        "name": "registrar_extraccion_factura",
        "description": "Registra los datos extraídos de una factura de proveedor/marca (en PDF o en una foto).",
        "input_schema": {"type": "object", "properties": properties, "required": _REQUIRED_BASE},
    }]


def preparar_foto(datos: bytes) -> tuple[bytes, str]:
    """(bytes, tipo) de la foto como va a Valentina. Tal cual si ya sirve (un tipo que la API lee, derecha,
    no más grande que LADO_MAXIMO_FOTO y liviana); si no, derecha (EXIF), achicada y en JPEG. ValueError si no
    se puede abrir o es demasiado grande. Sin base ni red: corre en un hilo (ver extraer_factura_raw)."""
    from PIL import Image, ImageOps

    try:
        img = Image.open(io.BytesIO(datos))  # lee solo el encabezado
        tipo = Image.MIME.get(img.format or "")
        # Una foto de pocos MB puede decir que mide 20.000 x 20.000: abierta ocuparía GB.
        if img.width * img.height > MAX_PIXELES_FOTO:
            raise ValueError(f"la foto es demasiado grande ({img.width} × {img.height} px)")
        # 0x0112 es la orientación del EXIF: 1 (o nada) es derecha.
        girada = (img.getexif().get(0x0112) or 1) != 1
        if (tipo in TIPOS_DE_FOTO and not girada and max(img.size) <= LADO_MAXIMO_FOTO
                and len(datos) <= MAX_BYTES_FOTO_IA):
            return datos, tipo
        # Un JPEG se puede decodificar ya achicado (a la mitad, a un cuarto...): mucha menos memoria.
        img.draft("RGB", (LADO_MAXIMO_FOTO, LADO_MAXIMO_FOTO))
        img.load()
        derecha = ImageOps.exif_transpose(img) if girada else img
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 — lo que Pillow no abre no es una foto que se pueda leer
        raise ValueError("no se pudo abrir la foto") from exc
    if max(derecha.size) > LADO_MAXIMO_FOTO:
        derecha = derecha.copy()
        derecha.thumbnail((LADO_MAXIMO_FOTO, LADO_MAXIMO_FOTO), Image.LANCZOS)
    if derecha.mode != "RGB":
        fondo = Image.new("RGB", derecha.size, "white")
        con_alfa = derecha.convert("RGBA")
        fondo.paste(con_alfa, mask=con_alfa.split()[-1])
        derecha = fondo
    salida = b""
    for calidad in (85, 75, 65, 55):
        buffer = io.BytesIO()
        derecha.save(buffer, "JPEG", quality=calidad)
        salida = buffer.getvalue()
        if len(salida) <= MAX_BYTES_FOTO_IA:
            break
    return salida, "image/jpeg"


def bloque_del_archivo(datos: bytes, tipo: str) -> dict:
    """El bloque del mensaje con la factura: `document` para un PDF, `image` para una foto (ya preparada con
    preparar_foto). Puro."""
    b64 = base64.standard_b64encode(datos).decode()
    if tipo in TIPOS_DE_FOTO:
        return {"type": "image", "source": {"type": "base64", "media_type": tipo, "data": b64}}
    return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": b64}}


def _cliente() -> anthropic.AsyncAnthropic:
    # Aparte, para que las pruebas pongan la API simulada (tests/ia_simulada.py).
    return anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)


async def extraer_factura_raw(
    file_bytes: bytes, cuentas_activas: list[str], content_type: str = "application/pdf",
) -> tuple[dict, int, int]:
    """La llamada a Claude en sí, sin tocar la base -- así el caller puede
    correr varias extracciones en paralelo (asyncio.gather, ver
    documentos.py::crear_documentos_y_extraer) sin compartir una AsyncSession
    entre corutinas concurrentes, algo que SQLAlchemy no soporta. Devuelve
    (campos_extraidos, input_tokens, output_tokens) -- el caller decide
    cuándo/cómo loguear el uso (ver registrar_uso_extraccion).

    content_type: "application/pdf" o una foto (TIPOS_DE_FOTO). La foto se
    prepara antes en un hilo (preparar_foto usa Pillow: así no frena al resto)."""
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY no configurado")

    es_foto = content_type in TIPOS_DE_FOTO
    if es_foto:
        try:
            file_bytes, content_type = await asyncio.to_thread(preparar_foto, file_bytes)
        except ValueError as exc:
            raise RuntimeError(f"Valentina no pudo leer la foto: {exc}") from exc

    response = await _cliente().messages.create(
        model=_MODEL,
        max_tokens=1500,
        system=f"{agentes.persona_corta('finanzas')}\n\n{_INSTRUCCION_EXTRACCION}",
        tools=_construir_tools(cuentas_activas),
        tool_choice={"type": "tool", "name": "registrar_extraccion_factura"},
        messages=[{
            "role": "user",
            "content": [
                bloque_del_archivo(file_bytes, content_type),
                {"type": "text", "text": "Extraé los datos de esta factura (es una foto)." if es_foto
                 else "Extraé los datos de esta factura."},
            ],
        }],
    )

    tool_block = next((b for b in response.content if b.type == "tool_use"), None)
    if tool_block is None:
        raise RuntimeError("Valentina no pudo leer la foto" if es_foto else "Valentina no pudo leer el PDF")
    return tool_block.input, response.usage.input_tokens, response.usage.output_tokens


async def registrar_uso_extraccion(db, user_id: int, input_tokens: int, output_tokens: int) -> None:
    # "facturacion_extraccion": la clave de siempre (de antes de Valentina), para no partir el histórico.
    await log_ai_usage(db, user_id, "facturacion_extraccion", _META[0], _META[1], input_tokens, output_tokens)
