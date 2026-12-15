"""Valentina en Clientes VIP (Ivan, 15/12/2026: «siento que debería manejar Valentina lo que es el
informe VIP, acá no sé por qué está Don Tino»).

El chat de la pantalla de Clientes VIP. Valentina escribe el informe del mes en su rutina (con la
cuenta de Claude de Ivan, skill clientes-vip-analisis); acá, con la API, contesta sobre ese informe
y los datos, con su memoria de Clientes VIP (agente_memoria, ámbito clientes_vip: lo mismo que lee
en su rutina) y herramientas de solo lectura. Y filtra la lista de la pantalla («mostrame los que
están en riesgo en Carrasco»): la respuesta trae el filtro y la pantalla lo pone.

Es confidencial: solo con `clientes_vip.view` (la ruta), cada ficha que mira queda anotada como
las de la pantalla y nada sale de acá (ni mails ni nombres de otros lados).
"""
from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable

import anthropic
from sqlalchemy import func, or_, select

from app.core.config import settings
from app.models.clientes_vip import VipCliente, VipClienteMes, VipClienteValentina
from app.services import agentes, escuadron
from app.services import clientes_vip as vip
from app.services.ai_usage_service import log_ai_usage
from app.services.tino_personas import REGLA_DE_SOPORTE

logger = logging.getLogger(__name__)

FEATURE = "clientes_vip_valentina"
MAX_VUELTAS = 4
MAX_FILAS = 15
MAX_INFORME_CHARS = 6000
MAX_RESPUESTA_TOKENS = 900
ORDENES = ("riesgo", "venta", "esperada", "caida", "cliente")

ORDEN_SQL = {
    "riesgo": (VipCliente.riesgo.desc(), VipCliente.venta_3m_antes.desc()),
    "venta": (VipCliente.venta_12m.desc(),),
    "esperada": (VipCliente.venta_esperada.desc(),),
    "caida": ((VipCliente.venta_3m_antes - VipCliente.venta_3m).desc(),),
    "cliente": (VipCliente.id_cliente,),
}


def filtro_sql(segmento: str | None, texto: str | None) -> list:
    """El mismo filtro que la lista de la pantalla: segmento y una búsqueda por sucursal, categoría
    o número de cliente. Pura."""
    filtro = []
    if segmento:
        filtro.append(VipCliente.segmento == segmento)
    if texto and texto.strip():
        t = texto.strip()
        condiciones = [VipCliente.sucursal.ilike(f"%{t}%"), VipCliente.categoria.ilike(f"%{t}%")]
        if t.isdigit():
            condiciones.append(VipCliente.id_cliente == int(t))
        filtro.append(or_(*condiciones))
    return filtro


def fila_cliente(c: VipCliente) -> dict:
    return {
        "id_cliente": c.id_cliente, "segmento": c.segmento, "riesgo": c.riesgo, "venta_esperada": c.venta_esperada,
        "venta_12m": c.venta_12m, "venta_3m": c.venta_3m, "venta_3m_antes": c.venta_3m_antes,
        "margen_12m": c.margen_12m, "tickets_12m": c.tickets_12m, "meses_con_compra": c.meses_con_compra,
        "ultimo_mes": c.ultimo_mes.strftime("%Y-%m") if c.ultimo_mes else None, "sucursal": c.sucursal,
        "categoria": c.categoria, "parte_ecommerce": c.parte_ecommerce,
    }


def filtro_valido(entrada: dict) -> dict:
    """Lo que Valentina pide poner en la lista, limpio: un segmento que existe, una búsqueda corta y
    un orden de los que hay. Pura."""
    segmento = entrada.get("segmento") or None
    if segmento not in vip.SEGMENTOS:
        segmento = None
    buscar = " ".join(str(entrada.get("buscar") or "").split())[:40]
    orden = entrada.get("orden") if entrada.get("orden") in ORDENES else "riesgo"
    return {"segmento": segmento, "buscar": buscar, "orden": orden}


HERRAMIENTAS = [
    {
        "name": "buscar_clientes",
        "description": (
            "Busca clientes VIP con el mismo filtro que la lista de la pantalla y devuelve cuántos hay en total "
            f"y los primeros (hasta {MAX_FILAS}), con sus números. Para preguntas como «cuántos están en riesgo», "
            "«los que más cayeron en Carrasco» o «los clientes de bebidas»."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "segmento": {"type": "string", "enum": vip.SEGMENTOS},
                "texto": {"type": "string", "description": "Sucursal, categoría o número de cliente"},
                "orden": {"type": "string", "enum": list(ORDENES)},
                "limite": {"type": "integer", "minimum": 1, "maximum": MAX_FILAS},
            },
        },
    },
    {
        "name": "ficha_cliente",
        "description": "La ficha de un cliente: sus números, tu análisis de ese cliente y sus últimos meses.",
        "input_schema": {
            "type": "object",
            "properties": {"id_cliente": {"type": "integer"}},
            "required": ["id_cliente"],
        },
    },
    {
        "name": "mostrar_en_la_lista",
        "description": (
            "Pone ese filtro en la lista de clientes de la pantalla, para que la persona los vea (y los baje si "
            "quiere). Usala cuando te pidan ver, mostrar, filtrar u ordenar clientes. Solo lo que existe: un "
            "segmento, una búsqueda por sucursal, categoría o número, y un orden."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "segmento": {"type": "string", "enum": vip.SEGMENTOS},
                "buscar": {"type": "string", "description": "Sucursal, categoría o número de cliente"},
                "orden": {"type": "string", "enum": list(ORDENES),
                          "description": "riesgo (por defecto), venta (12 meses), esperada, caida (lo que más cayó), cliente"},
            },
        },
    },
]


def sistema(tablero: dict, notas: list[dict]) -> str:
    """Quién es y lo que sabe de entrada: la persona de Valentina, el resumen del tablero, su último
    informe y su memoria de Clientes VIP. Pura."""
    i = escuadron.POR_CLAVE["valentina"]
    partes = [
        f"Sos {i.nombre}, {i.oficio} del Escuadrón Lechuza de Core Tienda (Tienda Inglesa). {i.como_es}",
        "Acá, en Clientes VIP, contestás sobre tu informe del mes y los datos de los clientes VIP. Lo de fondo "
        "(el análisis, las predicciones, el informe) lo hacés en tu rutina; acá respondés al instante. Es "
        "confidencial: quien te escribe tiene acceso, pero no saques nada de esta pantalla (ni mails ni nombres "
        "de otros lados). Para datos puntuales usá las herramientas: nunca inventes un número. Decí cuánta "
        "confianza tiene lo que afirmás. Si te piden ver o filtrar clientes, usá mostrar_en_la_lista y contá "
        "qué dejaste a la vista. Contestá corto, en castellano rioplatense.",
        agentes.TONO,
        REGLA_DE_SOPORTE,
    ]
    if tablero.get("ultimo_mes"):
        segs = "; ".join(f"{s.get('segmento')}: {s.get('clientes')} clientes" for s in tablero.get("segmentos") or [])
        resumen = [f"DATOS CARGADOS: hasta {tablero['ultimo_mes']}, {tablero.get('clientes', 0)} clientes VIP.",
                   f"Por segmento: {segs}." if segs else ""]
        pred = tablero.get("prediccion_valentina") or tablero.get("prediccion")
        if pred:
            resumen.append(f"Predicción del mes que viene: {json.dumps(pred, ensure_ascii=False, default=str)[:600]}")
        partes.append("\n".join(x for x in resumen if x))
    else:
        partes.append("Todavía no hay datos cargados de Clientes VIP.")
    informe = (tablero.get("informe") or {}).get("analisis") or ""
    if informe:
        partes.append(f"TU ÚLTIMO INFORME ({(tablero.get('informe') or {}).get('mes')}):\n{informe[:MAX_INFORME_CHARS]}")
    utiles = [n for n in notas if n.get("activo", True) and not str(n.get("tema", "")).startswith("_")]
    if utiles:
        partes.append("LO QUE APRENDISTE DE CLIENTES VIP (tu memoria):\n" + "\n".join(
            f"- {n['tema']}: {' '.join(str(n['texto']).split())}" for n in utiles[:30]))
    return "\n\n".join(partes)


async def _herramienta(db, nombre: str, entrada: dict, anotar: Callable[[str, str], Awaitable[None]],
                       filtro: dict, usuario=None) -> str:
    if nombre == agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]:
        return await agentes.pedir_cambio(db, "valentina", usuario, entrada, "/clientes-vip")
    if nombre == "buscar_clientes":
        cond = filtro_sql(entrada.get("segmento") if entrada.get("segmento") in vip.SEGMENTOS else None,
                          entrada.get("texto"))
        orden = ORDEN_SQL.get(entrada.get("orden") or "riesgo", ORDEN_SQL["riesgo"])
        limite = max(1, min(int(entrada.get("limite") or 10), MAX_FILAS))
        total = await db.scalar(select(func.count()).select_from(VipCliente).where(*cond))
        filas = (await db.execute(select(VipCliente).where(*cond).order_by(*orden).limit(limite))).scalars().all()
        return json.dumps({"total": total or 0, "clientes": [fila_cliente(c) for c in filas]},
                          ensure_ascii=False, default=str)
    if nombre == "ficha_cliente":
        id_cliente = int(entrada.get("id_cliente") or 0)
        await anotar("clientes_vip.valentina.ficha", str(id_cliente))
        c = await db.get(VipCliente, id_cliente)
        if c is None:
            return json.dumps({"error": "Ese cliente no está en los datos cargados."}, ensure_ascii=False)
        suya = await db.get(VipClienteValentina, id_cliente)
        meses = (await db.execute(
            select(VipClienteMes).where(VipClienteMes.id_cliente == id_cliente)
            .order_by(VipClienteMes.mes.desc()).limit(6)
        )).scalars().all()
        return json.dumps({
            "cliente": fila_cliente(c),
            "tu_analisis": ({"riesgo_abandono": suya.riesgo_abandono, "proxima_categoria": suya.proxima_categoria,
                             "potencial_mensual": suya.potencial_mensual, "accion": suya.accion}
                            if suya else None),
            "ultimos_meses": [{"mes": m.mes.strftime("%Y-%m"), "venta": m.venta, "tickets": m.tickets} for m in meses],
        }, ensure_ascii=False, default=str)
    if nombre == "mostrar_en_la_lista":
        filtro.clear()
        filtro.update(filtro_valido(entrada))
        return "Listo: la lista de la pantalla ya muestra eso."
    return json.dumps({"error": f"Herramienta desconocida: {nombre}"})


async def hablar(mensaje: str, historial: list[dict], db, user_id: int,
                 anotar: Callable[[str, str], Awaitable[None]], usuario=None) -> dict:
    """{"respuesta", "filtro" (o None), "usage_items"}. `anotar(accion, que)` deja el rastro de cada
    ficha que mira (como la pantalla). No commitea: el caller es dueño de la transacción."""
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY no configurado")
    tablero = await vip.tablero(db)
    notas = await vip.memoria(db)
    # Un admin le puede pedir cambios en la plataforma (pedidos de cambios, 15/12/2026).
    system = sistema(tablero, notas) + "\n\n" + agentes.instruccion_de_cambios(usuario)
    herramientas = HERRAMIENTAS + ([agentes.HERRAMIENTA_PEDIR_CAMBIO] if agentes.puede_pedir_cambios(usuario) else [])
    cliente = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    mensajes = [{"role": m["role"], "content": m["content"]} for m in historial][-20:]
    mensajes.append({"role": "user", "content": mensaje})
    filtro: dict = {}
    usos: list[dict] = []
    for _ in range(MAX_VUELTAS):
        r = await cliente.messages.create(model=settings.MODELO_IA, max_tokens=MAX_RESPUESTA_TOKENS,
                                          system=system, tools=herramientas, messages=mensajes)
        usos.append({"provider": "anthropic", "model": settings.MODELO_IA,
                     "input_tokens": r.usage.input_tokens, "output_tokens": r.usage.output_tokens})
        await log_ai_usage(db, user_id, FEATURE, "anthropic", settings.MODELO_IA,
                           r.usage.input_tokens, r.usage.output_tokens)
        mensajes.append({"role": "assistant", "content": r.content})
        if r.stop_reason != "tool_use":
            texto = next((b.text for b in r.content if b.type == "text"), "")
            return {"respuesta": texto, "filtro": filtro or None, "usage_items": usos}
        resultados = []
        for bloque in r.content:
            if bloque.type == "tool_use":
                resultados.append({"type": "tool_result", "tool_use_id": bloque.id,
                                   "content": await _herramienta(db, bloque.name, bloque.input, anotar, filtro,
                                                                 usuario)})
        mensajes.append({"role": "user", "content": resultados})
    return {"respuesta": "Se me complicó terminar de responder: probá con una pregunta más puntual.",
            "filtro": filtro or None, "usage_items": usos}
