"""Valentina en Mi competencia (Ivan, 15/12/2026: «te dije que revises todas las herramientas, el asistente de
cada uno debe ser el que tiene la tarea»).

El chat de abajo a la derecha de la página de cada comercial. Las campañas de la competencia las sigue
Valentina (la corrida de las 7:30, lo que lee en los banners, el mail de campañas): acá, con la API, contesta
sobre las que ve quien le escribe (por qué le aparece cada una, qué hace cada cadena, qué tan fuerte es una),
con lo que aprendió de las campañas (agente_memoria, ámbito «campanas»: la tarea propia de
agentes.TAREAS_PROPIAS). Solo lee: el perfil, la planificación, «Más de esto» y «No me interesa» los cambia la
persona en la pantalla. Quien puede pedirle cambios al Escuadrón (un admin o escuadron.pedir, 0119) se los pide
acá (agentes.HERRAMIENTA_PEDIR_CAMBIO).

Lo que mira es lo mismo que la página: mi_competencia.armar con el día de mi_competencia.el_dia y el perfil de
quien escribe (o el del ejemplo, si está mirando «El ejemplo»); para «qué hace tal cadena», todas las del día
(armar con el perfil vacío). Sabe qué tiene a la vista por lo que manda la pantalla: si es el ejemplo, la
cadena elegida, el filtro de las cifras y el orden.

El permiso es el de la página (`mi_competencia.view`), sin uno de IA: los comerciales entran con una cuenta
que trae solo ese (routes/admin.PERMISOS_DE_COMERCIAL). Para que el gasto no se dispare, el tope por persona y
por día es bajo (routes/mi_competencia.VALENTINA_POR_DIA) y cada pedido a la IA queda en ai_usage_logs
(«mi_competencia_valentina»).
"""
from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

import anthropic

from app.core.config import settings
from app.services import agentes
from app.services import mi_competencia as mc
from app.services.ai_usage_service import log_ai_usage

logger = logging.getLogger(__name__)

FEATURE = "mi_competencia_valentina"
RUTA = "/mi-competencia"
MAX_VUELTAS = 4
MAX_RESPUESTA_TOKENS = 900
MAX_EN_LISTA = 25
MAX_PRODUCTOS = 6
LARGO_PROMO = 160
LARGO_PROMO_ENTERA = 600
LARGO_QUIEN_SOY = 600

FILTROS = {"nuevas": "Nuevas hoy", "fuertes": "Fuertes", "pronto": "Terminan en 3 días"}
ORDENES = {"fuerza": "más fuertes primero", "vencen": "las que terminan antes primero"}
# De dónde salió la sección de una campaña (secciones_ti.de_campana y mi_competencia._seccion_de_la_fila).
SECCION_POR = {
    "productos": "por sus productos", "Valentina": "la corregiste vos al leer el banner",
    "toda la tienda": "el texto dice «toda la tienda»", "la cadena": "por el rubro de la cadena",
    "el texto": "por las palabras de la promo", "la marca": "por la marca del anunciante",
    "sin datos": "no se pudo saber (sin productos ni pistas en el texto)",
}

COMO_SE_ARMA = (
    "CÓMO SE ARMA MI COMPETENCIA (para explicarlo):\n"
    "- Las campañas son las de la corrida del día, de lunes a viernes a las 7:30: lo que cada una de las 22 cadenas "
    "tiene en su portada, con lo que leíste en los banners. Las tarjetas muestran el banner, la cadena, hasta "
    "cuándo va, qué tan fuerte es y la sección; tocándola se abre entera, con el link a la promo.\n"
    "- La sección sale de sus productos, no del banner: cada producto se ubica en una sección de Tienda y las "
    "secciones con al menos el 20 % de los productos son las de la campaña (hasta 3); si se reparte en 4 o más "
    "sin ninguna fuerte, es «General» (toda la tienda). Sin productos: «toda la tienda» en el texto es General, "
    "una cadena especializada va a su rubro, o salen de las palabras claras de la promo o de la marca. Si vos la "
    "corregiste al leer el banner, manda la tuya. El código de barras es un indicio, nunca decide.\n"
    "- Qué tan fuerte (de 0 a 7 puntos; fuerte desde 4, media desde 2, suave menos): +3 en el lugar 1 o 2 del "
    "carrusel principal (+1 si está más atrás en el carrusel), +2 si es un día fijo con un banco y +2 si el "
    "descuento llega al 30 % (+1 si llega al 20 %).\n"
    "- Por qué le aparece a cada uno: porque toca una sección que sigue (más si es la subsección exacta), una de "
    "sus marcas (en los productos o en el texto), una acción vigente de su planificación (esa pesa más) o porque "
    "es de toda la tienda; «Más de esto» la sube y también un poco las de la misma cadena y sección. Si eligió "
    "cadenas, solo esas. Sin nada elegido, ve todas. Lo que no le toca queda abajo, en «N campañas más, de otras "
    "secciones o cadenas». «No me interesa» la oculta.\n"
    "- El orden: primero lo que más le toca, después lo más fuerte. Arriba, las cifras del día («Para vos hoy», "
    "«Nuevas hoy», «Fuertes», «Terminan en 3 días») se tocan para ver solo eso, y hay un filtro por cadena y "
    "otro orden («Más fuertes primero», «Terminan antes»).\n"
    "- Desde el chat no cambiás su perfil ni su planificación, ni ocultás o marcás campañas: eso lo hace la "
    "persona en la pantalla («Editar» en Lo que seguís, «Cargar» la planificación, los botones de cada tarjeta). "
    "Los precios de lo suyo, día a día, están en las Listas de monitoreo (Precios)."
)

HERRAMIENTAS = [
    {
        "name": "campanas_del_dia",
        "description": (
            "Las campañas de la competencia del día. «lo_tuyo»: las que ve quien te escribe en su página, en ese "
            "orden y con por qué le aparece cada una. «todas»: todas las del día de las 22 cadenas, también las que "
            "no le tocan (para «qué hace tal cadena»). Se puede filtrar por cadena, por sección de Tienda o por "
            f"palabras de la promo o de sus productos. Devuelve hasta {MAX_EN_LISTA}, con su clave para ver_campana."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "alcance": {"type": "string", "enum": ["lo_tuyo", "todas"]},
                "cadena": {"type": "string", "description": "Una cadena, por ejemplo «Ta-Ta» (opcional)"},
                "seccion": {"type": "string", "description": "Una sección o subsección de Tienda (opcional)"},
                "texto": {"type": "string", "description": "Palabras de la promo o de sus productos (opcional)"},
            },
        },
    },
    {
        "name": "ver_campana",
        "description": (
            "Una campaña entera, por su clave: la promo, la vigencia, los días y el medio de pago, dónde está en la "
            "página de la cadena, el link, la sección y de dónde salió, qué tan fuerte es y por qué, algunos "
            "productos con su precio y si quien te escribe la ve en su página y por qué (o por qué no)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"clave": {"type": "string", "description": "La clave de la campaña"}},
            "required": ["clave"],
        },
    },
]


# ── Lo que lee, en pocas palabras (puras) ─────────────────────────────────────

def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.split(r"[^a-z0-9]+", t)).strip()


def _junto(texto: str) -> str:
    """«Ta-Ta», «tata» y «TA TA» son lo mismo; «Géant» y «geant» también. Pura."""
    return _norm(texto).replace(" ", "")


def _dia(iso: str | None) -> str:
    """«2026-12-15» → «15/12/2026». Pura."""
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(iso or "")


def titulo(promo: str, largo: int = LARGO_PROMO) -> str:
    """La promo en una línea, sin la etiqueta de adelante («[Banner] …») y recortada. Pura."""
    t = " ".join((promo or "").split())
    t = re.sub(r"^\[[^\]]{1,30}\]\s*", "", t)
    return t if len(t) <= largo else t[:largo - 1].rstrip() + "…"


def razon_dicha(r: dict) -> str:
    """Una razón de por qué le aparece una campaña (el `por_que` de mi_competencia.armar). Pura."""
    tipo, valor = r.get("tipo"), " ".join(str(r.get("valor") or "").split())
    if tipo == "seccion":
        return f"sigue {valor}"
    if tipo == "marca":
        return f"sigue la marca {valor}"
    if tipo == "foco":
        return f"su planificación «{valor}» ({r.get('seccion')}, hasta el {_dia(r.get('hasta'))})"
    if tipo == "general":
        return "es de toda la tienda"
    if tipo == "mas":
        return "marcó «Más de esto»"
    return valor or str(tipo)


def campana_corta(t: dict, la_ve: bool | None = None) -> dict:
    """Una campaña en una línea (una tarjeta de mi_competencia.armar). Pura."""
    d = {"clave": t["clave"], "cadena": t["cadena"], "promo": titulo(t.get("promo")), "tipo": t.get("tipo") or None,
         "hasta": t.get("hasta") or None, "fuerza": t["fuerza"]["nivel"], "secciones": t.get("secciones") or [],
         "nueva": bool(t.get("nueva"))}
    if t.get("por_que"):
        d["por_que_la_ve"] = [razon_dicha(r) for r in t["por_que"]]
    if la_ve is not None:
        d["la_ve"] = la_ve
    return d


def campana_entera(t: dict) -> dict:
    """Todo lo de una campaña, como la tarjeta abierta. Pura."""
    fuerza = t.get("fuerza") or {}
    return {
        "clave": t["clave"], "cadena": t["cadena"], "promo": titulo(t.get("promo"), LARGO_PROMO_ENTERA),
        "tipo": t.get("tipo") or None, "dias": t.get("dias") or None, "con": t.get("medio_condicion") or None,
        "desde": t.get("desde") or None, "hasta": t.get("hasta") or None, "vigencia": t.get("vigencia") or None,
        "donde_esta": t.get("posicion") or None, "link": t.get("link") or None,
        "secciones": t.get("secciones") or [], "subsecciones": t.get("subsecciones") or [],
        "seccion_por": SECCION_POR.get(t.get("seccion_por") or "", t.get("seccion_por")),
        "fuerza": {"nivel": fuerza.get("nivel"), "puntos": fuerza.get("puntos"), "por_que": fuerza.get("por_que") or None},
        "productos": [{k: p.get(k) for k in ("nombre", "marca", "moneda", "precio", "precio_antes")}
                      for p in (t.get("productos") or [])[:MAX_PRODUCTOS]],
        "productos_total": t.get("productos_total") or 0,
        "nueva": bool(t.get("nueva")),
    }


def por_que_no_la_ve(t: dict, perfil: dict) -> str:
    """Por qué una campaña del día no está en la página de quien escribe. Pura."""
    if (perfil.get("reacciones") or {}).get(t["clave"]) == "no":
        return "la ocultó con «No me interesa»"
    cadenas = perfil.get("cadenas") or []
    if cadenas and t["cadena"] not in cadenas:
        return f"no es de las cadenas que eligió ({', '.join(cadenas)})"
    return ("no toca sus secciones, sus marcas ni su planificación: está abajo de todo, en «N campañas más, de otras "
            "secciones o cadenas»")


def filtrar(campanas: list[dict], cadena: str | None = None, seccion: str | None = None,
            texto: str | None = None) -> list[dict]:
    """Las campañas de esa cadena, de esa sección (o subsección) y con esas palabras en la promo o en sus
    productos. Sin tildes ni mayúsculas. Pura."""
    out = campanas
    if cadena and _junto(cadena):
        c = _junto(cadena)
        out = [t for t in out if _junto(t["cadena"]) == c] or [t for t in out if c in _junto(t["cadena"])]
    if seccion and _norm(seccion):
        s = _norm(seccion)
        out = [t for t in out if any(s in _norm(x) for x in (t.get("secciones") or []) + (t.get("subsecciones") or []))]
    if texto and _norm(texto):
        palabras = _norm(texto).split()

        def dice(t: dict) -> str:
            return _norm(" ".join([t.get("promo") or "", t.get("tipo") or ""]
                                  + [p.get("nombre") or "" for p in t.get("productos") or []]))

        out = [t for t in out if all(p in dice(t) for p in palabras)]
    return out


@dataclass
class Dia:
    """Lo del día que lee Valentina: las campañas de la página de quien escribe y todas las del día."""
    fecha: str | None
    perfil: dict
    suyas: list[dict] = field(default_factory=list)
    todas: list[dict] = field(default_factory=list)
    fuera: int = 0
    ocultas: int = 0

    @property
    def hay(self) -> bool:
        return bool(self.todas)


def armar_dia(fecha: str | None, dia: dict | None, lecturas: dict, guardados: set[str], secciones: dict,
              perfil: dict, fuerza, hoy: date) -> Dia:
    """Lo mismo que la página (mi_competencia.armar) con el perfil y con el perfil vacío. Pura."""
    if not dia:
        return Dia(fecha=fecha, perfil=perfil)
    suya = mc.armar(dia, secciones, lecturas, guardados, perfil, fuerza, hoy)
    todas = mc.armar(dia, secciones, lecturas, guardados, mc.perfil_vacio(), fuerza, hoy)
    return Dia(fecha=fecha, perfil=perfil, suyas=suya["campanas"], todas=todas["campanas"],
               fuera=suya["fuera_de_tu_filtro"]["total"], ocultas=suya["ocultas"])


def responder_herramienta(nombre: str, entrada: dict, dia: Dia) -> str:
    """Lo que devuelven campanas_del_dia y ver_campana, sobre lo ya armado. Pura."""
    if not dia.hay:
        return json.dumps({"error": "Todavía no hay campañas guardadas: se buscan de lunes a viernes a las 7:30."},
                          ensure_ascii=False)
    suyas = {t["clave"]: t for t in dia.suyas}
    if nombre == "campanas_del_dia":
        alcance = "todas" if entrada.get("alcance") == "todas" else "lo_tuyo"
        base = dia.todas if alcance == "todas" else dia.suyas
        halladas = filtrar(base, entrada.get("cadena"), entrada.get("seccion"), entrada.get("texto"))
        salida = {"fecha": dia.fecha, "alcance": alcance, "total": len(halladas),
                  "campanas": [campana_corta(t, (t["clave"] in suyas) if alcance == "todas" else None)
                               for t in halladas[:MAX_EN_LISTA]]}
        if len(halladas) > MAX_EN_LISTA:
            salida["no_se_muestran"] = len(halladas) - MAX_EN_LISTA
            salida["por_cadena"] = dict(Counter(t["cadena"] for t in halladas).most_common())
        if not halladas and entrada.get("cadena"):
            salida["nota"] = "Esa cadena no tiene campañas ahí: puede no haber tenido o no haberse podido leer hoy."
        return json.dumps(salida, ensure_ascii=False)
    if nombre == "ver_campana":
        clave = str(entrada.get("clave") or "").strip()
        t = next((x for x in dia.todas if x["clave"] == clave), None)
        if t is None:
            return json.dumps({"error": "Esa campaña no está entre las del día."}, ensure_ascii=False)
        salida = campana_entera(t)
        suya = suyas.get(clave)
        salida["la_ve"] = suya is not None
        if suya is not None:
            salida["por_que_la_ve"] = ([razon_dicha(r) for r in suya.get("por_que") or []]
                                       or ["todavía no eligió qué sigue: ve todas las del día"])
        else:
            salida["por_que_no_la_ve"] = por_que_no_la_ve(t, dia.perfil)
        return json.dumps(salida, ensure_ascii=False)
    return json.dumps({"error": f"Herramienta desconocida: {nombre}"})


def perfil_dicho(perfil: dict, nombre: str, ejemplo: bool, hoy: date) -> str:
    """Lo que sigue quien escribe (o el comercial del ejemplo), para Valentina. Pura."""
    quien = (f"el comercial del ejemplo, «{nombre}» (quien te escribe está mirando el ejemplo)" if ejemplo
             else f"quien te escribe, {nombre}" if nombre else "quien te escribe")
    secciones = ", ".join(perfil.get("secciones") or [])
    cadenas = ", ".join(perfil.get("cadenas") or [])
    marcas = ", ".join(perfil.get("marcas") or [])
    focos = [f for f in perfil.get("foco") or [] if str(f.get("hasta") or "") >= hoy.isoformat()]
    lineas = [f"LO QUE SIGUE {quien}:"]
    if not (secciones or marcas or focos):
        lineas.append("- Todavía no eligió qué sigue: ve todas las campañas del día" + (f" de {cadenas}." if cadenas else "."))
    else:
        lineas.append(f"- Secciones: {secciones or 'ninguna'}")
        lineas.append(f"- Cadenas: {cadenas or 'todas'}")
        lineas.append(f"- Marcas: {marcas or 'ninguna'}")
    for f in focos[:mc.MAX_FOCOS]:
        lineas.append(f"- Planificación vigente: «{f.get('detalle') or f['seccion']}» ({f['seccion']}, del "
                      f"{_dia(f.get('desde'))} al {_dia(f.get('hasta'))})")
    quien_soy = " ".join(str(perfil.get("quien_soy") or "").split())
    if quien_soy:
        recorte = quien_soy if len(quien_soy) <= LARGO_QUIEN_SOY else quien_soy[:LARGO_QUIEN_SOY - 1] + "…"
        lineas.append(f"- Lo que contó de sí: «{recorte}»")
    return "\n".join(lineas)


def resumen_dicho(dia: Dia, hoy: date) -> str:
    """Las cifras del día, como arriba de la página. Pura."""
    if not dia.hay:
        return "TODAVÍA NO HAY CAMPAÑAS GUARDADAS: se buscan de lunes a viernes a las 7:30."
    aviso = "" if dia.fecha == hoy.isoformat() else (
        f" (hoy es {_dia(hoy.isoformat())}: la corrida de hoy todavía no está; se busca de lunes a viernes a las "
        "7:30)")
    por_cadena = Counter(t["cadena"] for t in dia.todas).most_common()
    lineas = [
        f"LAS CAMPAÑAS SON DEL {_dia(dia.fecha)}{aviso}:",
        f"- En total, {len(dia.todas)} campañas de {len(por_cadena)} cadenas: "
        + ", ".join(f"{c} {n}" for c, n in por_cadena) + ".",
        f"- En su página: {len(dia.suyas)}; quedaron fuera de lo que sigue {dia.fuera}"
        + (f"; ocultó {dia.ocultas} con «No me interesa»" if dia.ocultas else "") + ".",
    ]
    if dia.suyas:
        lineas.append("- Las primeras de su página: " + "; ".join(
            f"{t['cadena']}: {titulo(t.get('promo'), 80)} ({t['fuerza']['nivel']})" for t in dia.suyas[:5]) + ".")
    return "\n".join(lineas)


def a_la_vista(pantalla: dict, ejemplo: bool) -> str:
    """Lo que tiene a la vista: lo suyo o el ejemplo, la cadena elegida, el filtro de las cifras y el orden. Pura."""
    partes = ["«El ejemplo» (el comercial de ejemplo con las campañas de verdad; lo que toque ahí no se guarda)"
              if ejemplo else "lo suyo"]
    cadena = " ".join(str(pantalla.get("cadena") or "").split())[:60]
    if cadena:
        partes.append(f"solo la cadena {cadena}")
    if pantalla.get("filtro") in FILTROS:
        partes.append(f"solo las de «{FILTROS[pantalla['filtro']]}»")
    if pantalla.get("orden") in ORDENES:
        partes.append(f"ordenadas: {ORDENES[pantalla['orden']]}")
    return "LO QUE TIENE A LA VISTA AHORA: " + "; ".join(partes) + "."


def sistema(memoria: str, usuario, perfil: dict, nombre: str, ejemplo: bool, pantalla: dict, dia: Dia,
            hoy: date) -> str:
    """Quién es y lo que sabe de entrada: la Valentina de las campañas, cómo se arma la página, lo que sigue
    quien escribe, las cifras del día y lo que tiene a la vista. Pura."""
    partes = [
        agentes.persona("campanas", memoria, soporte=True),
        "Acá contestás sobre las campañas de la competencia que ve quien te escribe: por qué le aparece una, qué "
        "hace una cadena, qué tan fuerte es una campaña, cuándo termina. Para datos puntuales usá las "
        "herramientas: nunca inventes una campaña, un precio ni una fecha; si no la encontrás, decilo. Nombrá cada "
        "campaña por su cadena y su promo, nunca por la clave. Contestá corto, en castellano rioplatense.",
        COMO_SE_ARMA,
        perfil_dicho(perfil, nombre, ejemplo, hoy),
        resumen_dicho(dia, hoy),
        a_la_vista(pantalla, ejemplo),
        agentes.instruccion_de_cambios(usuario),
    ]
    return "\n\n".join(p for p in partes if p)


async def hablar(mensaje: str, historial: list[dict], db, user_id: int, *, usuario=None, perfil: dict,
                 nombre: str = "", ejemplo: bool = False, pantalla: dict | None = None,
                 hoy: date | None = None) -> dict:
    """{"respuesta", "usage_items"}. `perfil` es el de quien escribe (con el calendario) o el del ejemplo, como
    los arma la ruta. No commitea: el caller es dueño de la transacción."""
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY no configurado")
    hoy = hoy or date.today()
    fecha, dia_crudo, lecturas, guardados, secciones = await mc.el_dia(None)
    dia = armar_dia(fecha, dia_crudo, lecturas, guardados, secciones, perfil,
                    mc.fuerza_de_valentina() if dia_crudo else None, hoy)
    system = sistema(await agentes.memoria(db, "campanas"), usuario, perfil, nombre, ejemplo, pantalla or {}, dia, hoy)
    herramientas = HERRAMIENTAS + ([agentes.HERRAMIENTA_PEDIR_CAMBIO] if agentes.puede_pedir_cambios(usuario) else [])
    cliente = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    mensajes = [{"role": m["role"], "content": m["content"]} for m in historial][-20:]
    mensajes.append({"role": "user", "content": mensaje})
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
            return {"respuesta": texto, "usage_items": usos}
        resultados = []
        for bloque in r.content:
            if bloque.type != "tool_use":
                continue
            if bloque.name == agentes.HERRAMIENTA_PEDIR_CAMBIO["name"] and agentes.puede_pedir_cambios(usuario):
                contenido = await agentes.pedir_cambio(db, "valentina", usuario, bloque.input, RUTA)
            else:
                contenido = responder_herramienta(bloque.name, bloque.input, dia)
            resultados.append({"type": "tool_result", "tool_use_id": bloque.id, "content": contenido})
        mensajes.append({"role": "user", "content": resultados})
    return {"respuesta": "Se me complicó terminar de responder: probá con una pregunta más puntual.",
            "usage_items": usos}
