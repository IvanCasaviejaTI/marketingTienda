"""El chat de Finanzas: Valentina (la economista del Escuadrón Lechuza, ver
app/services/agentes.py) responde preguntas sobre el presupuesto y los canjes, y
puede consultar datos reales con tools de solo lectura (consultar_dashboard,
buscar_movimientos, buscar_canjes) cuando el resumen fijo que ya tiene en el
contexto no alcanza para responder algo puntual (ej. "cuánto gastamos con
[proveedor] este año").

Mismo patrón de loop de tool-use que el chat de Cenefas (cenefas/chat_cenefas.py)
-- a diferencia de ese, ninguna de las tools de acá escribe nada: crear un movimiento o canje
sigue siendo exclusivo del flujo subir->revisar->confirmar (ver
documentos.py), nunca por chat. Si algún día Valentina necesita una acción real
de escritura desde el chat, sumar esa tool acá es un cambio acotado a este
archivo -- pero hoy es una decisión deliberada, no una limitación técnica.

Está en dos pantallas (el `contexto` que manda el botón): el dashboard
(/facturacion) y, desde el 15/12/2026, Cuentas (/facturacion/cuentas; Ivan: «el
asistente de cada uno debe ser el que tiene la tarea»). En Cuentas arranca con
cada cuenta y lo que tiene cargado (cuentas.cuentas_con_uso) en vez del
resumen del dashboard, y sabe qué pasa al crear, renombrar o desactivar una:
eso lo hace la persona en la pantalla, no ella."""
import json

import anthropic

from app.core.config import settings
from app.core.externos import puede_alguno
from app.services.ai_usage_service import log_ai_usage
from app.services.facturacion import cuentas as cuentas_service
from app.services.facturacion import documentos as documentos_service
from app.services import agentes

_MODEL = settings.MODELO_IA  # el de toda la familia -- ver MODELO_IA en config.py
_META = ("anthropic", _MODEL)
_MAX_TOOL_ITERATIONS = 4  # tope duro contra un loop de tool-use que no converge

_CONOCIMIENTO = """
Finanzas (el módulo antes llamado Facturación) tiene una o más cuentas de presupuesto (con listar_cuentas ves
cuáles hay y su id, si hace falta distinguirlas). Los movimientos (entradas/salidas) y los
canjes con marcas/proveedores nacen de facturas (en PDF o en foto: JPG, PNG o WEBP): la persona las sube
desde el botón "Subir factura" del dashboard, vos proponés los
datos leyendo la factura, y recién se guardan cuando la persona revisa y
confirma lo que propusiste. Un gasto sin factura se carga a mano con
"Cargar un gasto sin factura" y queda marcado "sin comprobante". Nunca
generás ni confirmás un movimiento o canje por chat -- si te piden crear
uno, explicá que tienen que subir la factura (o cargar el gasto) desde esa
pantalla.

Quien administra Finanzas puede anular un movimiento con un motivo, desde
la lista de movimientos: no se borra, queda tachado con quién y cuándo, y
deja de sumar al presupuesto (se puede deshacer). Los anulados no cuentan
en los totales ni aparecen en buscar_movimientos.

Ya tenés más abajo un resumen de lo que la persona tiene en pantalla (en el
dashboard, el saldo y los totales de canjes; en Cuentas, cada cuenta con lo que
tiene cargado). Para preguntas más específicas -- un proveedor puntual, un período,
una cuenta distinta a la que ya tenés, el detalle de los canjes -- usá las
tools disponibles en vez de inventar un número o decir que no sabés.
""".strip()

# Valentina en Finanzas (ver app/services/agentes.py).
_SYSTEM_PROMPT = agentes.persona("finanzas", _CONOCIMIENTO, soporte=True)

# Dónde está (el `contexto` que manda ValentinaEnFinanzas.tsx).
_CONTEXTOS = {
    "dashboard": "La persona está en el dashboard de Finanzas (/facturacion): el presupuesto, los canjes y la carga "
                 "de facturas.",
    "cuentas": "La persona está en Cuentas de Finanzas (/facturacion/cuentas), donde se crean, se renombran, se "
               "desactivan y se reactivan las cuentas. Ayudala con eso: qué pasa si desactiva o renombra una, qué "
               "tiene cargado cada una y cómo se elige la cuenta de una factura.",
}
_PANTALLAS = {"cuentas": "/facturacion/cuentas"}

# Cómo funciona Cuentas (frontend/app/(dashboard)/facturacion/cuentas/page.tsx, cuentas.py y recomendacion.py).
_EN_CUENTAS = "\n".join((
    "LA PANTALLA DE CUENTAS (/facturacion/cuentas, en Herramientas → Finanzas → Cuentas; la ve quien administra "
    "Finanzas):",
    "- Cada movimiento y cada canje va a una cuenta: al confirmar una factura se elige a cuál. Acá se administran.",
    "- Crear: el nombre en «Nombre de la cuenta» y «Crear». No puede haber dos cuentas con el mismo nombre.",
    "- Renombrar: el lápiz, el nombre nuevo y el tilde (o Enter). Lo cargado sigue en la misma cuenta y se ve con el "
    "nombre nuevo. Al leer una factura proponés la cuenta entre los nombres de las activas, así que desde ahí reconocés "
    "el nombre nuevo.",
    "- Desactivar (el tacho, que pide confirmar en la misma fila) no borra nada: los movimientos y canjes cargados la "
    "conservan, con su nombre, y siguen sumando en la torta General del dashboard. Deja de aparecer para cargar facturas "
    "nuevas y en los selectores de Presupuesto y Canjes, y los proveedores que se le recomendaban solos dejan de "
    "recomendarse (la persona elige la cuenta a mano). Una cuenta nunca se borra del todo.",
    "- «Ver inactivas» las muestra; la flecha (Reactivar) la vuelve a activar con todo lo que tenía.",
    "- Al leer una factura proponés la cuenta por lo que dice el PDF; si el proveedor siempre facturó a la misma cuenta, "
    "la plataforma la recomienda sola y esa gana. En los dos casos la persona revisa y confirma.",
    "- Lo cargado en cada cuenta lo tenés abajo (LAS CUENTAS AHORA); la plata de una, con consultar_dashboard y su id.",
    "- Las cuentas no las creás, ni las renombrás ni las desactivás vos: lo hace la persona en esta pantalla. Vos le "
    "explicás qué pasa y cómo, con los números de cada cuenta.",
))


def pantalla(contexto: str | None) -> str:
    """La ruta de la pantalla del chat (la pizarra la muestra en un pedido de cambio)."""
    return _PANTALLAS.get(contexto or "", "/facturacion")


# Lo que gasta en cada pantalla, en ai_usage_logs. «facturacion_dogti» es la clave de antes de Valentina (el
# dashboard): queda así para no partir el histórico. Cuentas (15/12/2026) tiene la suya, con un tope por persona
# por día (routes/facturacion.VALENTINA_EN_CUENTAS_POR_DIA), como los otros ayudantes.
FEATURE_DE_SIEMPRE = "facturacion_dogti"
FEATURES = {"cuentas": "valentina_cuentas"}

# Quién puede ver las cuentas: los mismos de GET /facturacion/cuentas (facturacion.view) o de la pantalla Cuentas
# (facturacion.manage), como la búsqueda de Lucía en el Diccionario pide los del Diccionario. Sin uno de los dos,
# ni listar_cuentas ni el contexto «cuentas» (la ruta contesta 403).
PERMISOS_CUENTAS = ("facturacion.view", "facturacion.manage")


def feature(contexto: str | None) -> str:
    """La clave de ai_usage_logs de lo que gasta Valentina en esa pantalla. Pura."""
    return FEATURES.get(contexto or "", FEATURE_DE_SIEMPRE)


def puede_ver_cuentas(usuario) -> bool:
    return usuario is not None and puede_alguno(usuario, PERMISOS_CUENTAS)


_TOOLS = [
    {
        "name": "consultar_dashboard",
        "description": (
            "Trae los totales actuales de presupuesto (entradas, salidas, saldo) y canjes "
            "(valor total, por estado) de una cuenta específica. Usala cuando te pregunten por "
            "una cuenta distinta a la que ya tenés resumida en el contexto."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "cuenta_id": {"type": "integer", "description": "ID de la cuenta a consultar"},
            },
        },
    },
    {
        "name": "buscar_movimientos",
        "description": (
            "Busca movimientos (entradas/salidas) del ledger de presupuesto con filtros, y "
            "devuelve el monto total que matchea (sobre TODOS los que matchean, no solo los que "
            "se listan). Usala para preguntas sobre un proveedor, un período o un tipo concreto. Los "
            "movimientos anulados no cuentan ni se listan."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "proveedor": {"type": "string", "description": "Nombre o parte del nombre del proveedor/marca"},
                "desde": {"type": "string", "description": "Fecha desde, formato YYYY-MM-DD"},
                "hasta": {"type": "string", "description": "Fecha hasta, formato YYYY-MM-DD"},
                "tipo": {"type": "string", "enum": ["entrada", "salida"]},
                "cuenta_id": {"type": "integer"},
            },
        },
    },
    {
        "name": "buscar_canjes",
        "description": "Busca canjes con marcas/proveedores, con filtros por estado o cuenta.",
        "input_schema": {
            "type": "object",
            "properties": {
                "estado": {"type": "string", "enum": ["pendiente", "activo", "cerrado"]},
                "cuenta_id": {"type": "integer"},
            },
        },
    },
    {
        "name": "listar_cuentas",
        "description": (
            "Las cuentas de Finanzas, activas e inactivas, con su id y lo que tiene cargado cada una: cuántos "
            "movimientos y canjes, y cuántos proveedores se le recomiendan solos al subir una factura. Usala para "
            "saber qué cuentas hay, el id de una para las otras herramientas o qué pasa si se desactiva una."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
]


def herramientas_para(usuario) -> list[dict]:
    """Las que se le ofrecen a esa persona: listar_cuentas solo si puede ver las cuentas (PERMISOS_CUENTAS) y
    pedir un cambio si puede pedirle cambios al Escuadrón (un admin o escuadron.pedir). Pura."""
    return ([h for h in _TOOLS if h["name"] != "listar_cuentas" or puede_ver_cuentas(usuario)]
            + ([agentes.HERRAMIENTA_PEDIR_CAMBIO] if agentes.puede_pedir_cambios(usuario) else []))


async def _ejecutar_tool(db, name: str, tool_input: dict, usuario=None) -> str:
    """Todas las tools de acá son de solo lectura -- nunca levantan, un error
    de datos (ej. cuenta_id inexistente) se le devuelve a Claude como
    resultado para que pueda reaccionar, no rompe el turno."""
    if name == "listar_cuentas":
        if not puede_ver_cuentas(usuario):
            return json.dumps({"error": "La cuenta de quien te escribe no ve las cuentas de Finanzas."},
                              ensure_ascii=False)
        return json.dumps(await cuentas_service.cuentas_con_uso(db), ensure_ascii=False, default=str)
    if name == "consultar_dashboard":
        cuenta_id = tool_input.get("cuenta_id")
        resumen = await documentos_service.obtener_dashboard(
            db, limit=1, offset=0, presupuesto_cuenta_id=cuenta_id, canjes_cuenta_id=cuenta_id,
        )
        return json.dumps(resumen, ensure_ascii=False, default=str)
    if name == "buscar_movimientos":
        resultado = await documentos_service.buscar_movimientos_filtrados(
            db,
            proveedor=tool_input.get("proveedor"),
            desde=tool_input.get("desde"),
            hasta=tool_input.get("hasta"),
            tipo=tool_input.get("tipo"),
            cuenta_id=tool_input.get("cuenta_id"),
        )
        return json.dumps(resultado, ensure_ascii=False, default=str)
    if name == "buscar_canjes":
        resultado = await documentos_service.buscar_canjes_filtrados(
            db, estado=tool_input.get("estado"), cuenta_id=tool_input.get("cuenta_id"),
        )
        return json.dumps(resultado, ensure_ascii=False, default=str)
    return json.dumps({"error": f"Herramienta desconocida: {name}"})


def _resumen_dashboard(resumen: dict | None) -> str:
    """Convierte el resumen que ya calcula obtener_dashboard() en un bloque
    de contexto compacto -- se le da siempre de arranque para no gastar una
    vuelta de tool-use en lo más común (¿cómo vamos de saldo?); las tools
    quedan para profundizar más allá de esto."""
    if not resumen:
        return ""
    presupuesto = resumen.get("presupuesto", {})
    canjes = resumen.get("canjes", {})
    return (
        "\n\nESTADO ACTUAL DEL PRESUPUESTO (usalo para responder con números reales):\n"
        f"- Entradas totales: {presupuesto.get('entradas_total', 0)}\n"
        f"- Salidas totales: {presupuesto.get('salidas_total', 0)}\n"
        f"- Saldo: {presupuesto.get('saldo', 0)}\n"
        f"- Canjes, valor total: {canjes.get('total_valor', 0)}\n"
        f"- Canjes por estado: {canjes.get('por_estado', {})}\n"
    )


def _bloque_cuentas(datos: dict | None) -> str:
    """Las cuentas que la persona tiene en pantalla en Cuentas, con lo cargado en cada una (lo de
    cuentas.cuentas_con_uso): así contesta «¿qué pasa si desactivo X?» con los números de X, sin gastar una
    vuelta de tool-use. Pura."""
    if datos is None:
        return ""
    lineas = ["LAS CUENTAS AHORA (las de la pantalla, activas e inactivas, con lo que tiene cargado cada una):"]
    for c in datos.get("cuentas") or []:
        lineas.append(
            f"- #{c['id']} {c['nombre']} ({'activa' if c['activa'] else 'inactiva'}): {c['movimientos']} movimientos, "
            f"{c['canjes']} canjes, {c['proveedores_que_se_le_recomiendan']} proveedores que se le recomiendan solos"
        )
    if not datos.get("cuentas"):
        lineas.append("- Todavía no hay ninguna cuenta: hay que crear la primera para poder confirmar facturas.")
    sin_cuenta = [f"{datos[clave]} {que}" for clave, que in (("movimientos_sin_cuenta", "movimientos"),
                                                            ("canjes_sin_cuenta", "canjes")) if datos.get(clave)]
    if sin_cuenta:
        lineas.append(f"- Sin cuenta (cargados antes de que hubiera cuentas): {' y '.join(sin_cuenta)}")
    return "\n".join(lineas)


def sistema(contexto: str | None = None, resumen_dashboard: dict | None = None, cuentas: dict | None = None,
            memoria: str = "", usuario=None) -> str:
    """Lo que sabe de entrada: quién es (con lo de Finanzas), lo que aprendió en sus rutinas, dónde está la
    persona (y, en Cuentas, cómo funciona esa pantalla), lo que tiene en pantalla y si puede pedir cambios. Pura."""
    partes = [
        _SYSTEM_PROMPT,
        memoria,
        _CONTEXTOS.get(contexto or "", ""),
        _EN_CUENTAS if contexto == "cuentas" else "",
        _resumen_dashboard(resumen_dashboard).strip(),
        _bloque_cuentas(cuentas),
        # Quien puede pedirle cambios al Escuadrón (un admin o escuadron.pedir, 0119) se los pide acá (pedidos de
        # cambios, 15/12/2026).
        agentes.instruccion_de_cambios(usuario),
    ]
    return "\n\n".join(p for p in partes if p)


async def consultar(
    mensaje: str,
    historial: list[dict],
    contexto: str | None,
    db,
    user_id: int,
    resumen_dashboard: dict | None = None,
    usuario=None,
) -> dict:
    """Mismo contrato que el chat de Cenefas (mensaje, historial, contexto, db,
    user_id) -> {"respuesta": str, "usage_items": [...]}: ValentinaEnFinanzas.tsx
    es un espejo estructural del chat flotante de Cenefas.
    historial: turnos previos como [{"role": "user"|"assistant", "content": str}].
    En Cuentas (contexto «cuentas») lee cada cuenta con lo cargado; en el
    dashboard, el resumen viene del caller.
    No commitea -- el caller es dueño de la transacción."""
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY no configurado")

    client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    # Las cuentas, solo a quien las puede ver (la ruta ya contesta 403 si no: esto es por las dudas).
    cuentas = (await cuentas_service.cuentas_con_uso(db)
               if contexto == "cuentas" and puede_ver_cuentas(usuario) else None)
    # Lo que aprendió en sus rutinas (agente_memoria, ámbito «finanzas»), como Lucía y Ramiro en sus pantallas.
    system = sistema(contexto, resumen_dashboard, cuentas, await agentes.memoria(db, "finanzas"), usuario)
    herramientas = herramientas_para(usuario)
    messages: list[dict] = [{"role": m["role"], "content": m["content"]} for m in historial]
    messages.append({"role": "user", "content": mensaje})

    usage_items: list[dict] = []

    for _ in range(_MAX_TOOL_ITERATIONS):
        response = await client.messages.create(
            model=_MODEL, max_tokens=800, system=system, tools=herramientas, messages=messages,
        )
        usage_items.append({
            "provider": _META[0], "model": _META[1],
            "input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens,
        })
        # En el dashboard, "facturacion_dogti" (la clave de antes de Valentina); en Cuentas, la suya.
        await log_ai_usage(
            db, user_id, feature(contexto), _META[0], _META[1],
            response.usage.input_tokens, response.usage.output_tokens,
        )

        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            texto = next((b.text for b in response.content if b.type == "text"), "")
            return {"respuesta": texto, "usage_items": usage_items}

        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            if block.name == agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]:
                resultado = await agentes.pedir_cambio(db, "valentina", usuario, block.input, pantalla(contexto))
            else:
                resultado = await _ejecutar_tool(db, block.name, block.input, usuario)
            tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": resultado})
        messages.append({"role": "user", "content": tool_results})

    return {
        "respuesta": "Se me complicó terminar de procesar tu consulta — probá con un mensaje más puntual.",
        "usage_items": usage_items,
    }
