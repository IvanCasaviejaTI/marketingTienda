"""La API de Anthropic, simulada: para probar sin clave, sin red y sin gastar.

Contesta con la forma real de la API (POST /v1/messages devuelve un Message en
JSON, con `content`, `stop_reason` y `usage`) a través de un transporte de
httpx. El SDK de verdad arma el pedido, lo "manda" y parsea la respuesta, así
que se prueba todo el camino menos el modelo mismo: lo que contesta acá está
grabado o armado con reglas simples, no es lo que diría Claude.

Si el pedido viene con `stream: true` (la oficina del Escuadrón; antes Clara), la misma respuesta
llega como la manda la API en ese caso: eventos SSE, con el texto de a pedazos
(ver `flujo`).

Dos usos:

- `ApiGrabada`: las pruebas le cargan las respuestas en orden y después miran
  qué pedidos le llegaron (modelo, herramientas, salida estructurada...).
- `SimuladorDeDonTino`: para levantar el servidor de prueba
  (scripts/servidor_ia_simulada.py) y ver las pantallas andando. Elige
  herramientas por palabras clave y arma la respuesta con lo que ellas
  devolvieron de la base de verdad. Sirve para probar permisos, links y
  pantallas; NO dice nada de la calidad de las respuestas del modelo real.
  También contesta la revisión de piezas de las entregas, con observaciones
  DE EJEMPLO armadas con el pedido (no mira la imagen: ver `_revision`), y
  hace de los integrantes del Escuadrón con frases armadas (ver `_escuadron`)
  y de Valentina en el chat de Clientes VIP (ver `_valentina_vip`: elige su
  herramienta por palabras clave y cuenta lo que devolvió).

No es un test (no empieza con test_): pytest no lo junta solo.
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Callable

import anthropic
import httpx

MODELO = "claude-sonnet-5"


# ---------------------------------------------------------------------------
# La forma de la API
# ---------------------------------------------------------------------------

def texto(t: str) -> dict:
    return {"type": "text", "text": t}


def herramienta(nombre: str, entrada: dict) -> dict:
    return {"type": "tool_use", "id": f"toolu_{uuid.uuid4().hex[:24]}", "name": nombre, "input": entrada}


def pensamiento() -> dict:
    # Con la familia 5 el razonamiento viene "omitido" por defecto: el bloque
    # llega con el texto vacío y una firma. Está para que el código que
    # devuelve `content` al historial lo pase tal cual, como con la API real.
    return {"type": "thinking", "thinking": "", "signature": "EqQBCkgIBxABGAIiQ" + uuid.uuid4().hex}


def mensaje(contenido: list[dict], stop_reason: str = "end_turn", *, entrada: int = 1_200,
            salida: int = 180, cache_leido: int = 0, cache_escrito: int = 0, modelo: str = MODELO) -> dict:
    return {
        "id": f"msg_{uuid.uuid4().hex[:24]}",
        "type": "message",
        "role": "assistant",
        "model": modelo,
        "content": contenido,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {
            "input_tokens": entrada,
            "output_tokens": salida,
            "cache_creation_input_tokens": cache_escrito,
            "cache_read_input_tokens": cache_leido,
            "service_tier": "standard",
        },
    }


def _sse(tipo: str, datos: dict) -> str:
    return f"event: {tipo}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n"


def _de_a_tres_palabras(t: str) -> list[str]:
    """El texto en trozos de tres palabras (con sus espacios), para que se vea
    llegar de a poco, como con la API de verdad."""
    palabras = re.findall(r"\s*\S+\s*", t)
    return ["".join(palabras[i:i + 3]) for i in range(0, len(palabras), 3)] or [t]


def flujo(m: dict) -> bytes:
    """Un Message de `mensaje(...)` como lo manda la API con `stream: true`:
    message_start (con la entrada y la caché), cada bloque con sus deltas,
    message_delta (con el stop_reason y la salida) y message_stop.

    Si el dict trae "_cortar_despues_de": n, después de n deltas de texto
    llega un evento `error` (overloaded_error), como cuando la API se cae a
    mitad de una respuesta."""
    uso = m["usage"]
    cortar = m.get("_cortar_despues_de")
    inicio = {k: v for k, v in m.items() if not k.startswith("_")}
    inicio.update(content=[], stop_reason=None, stop_sequence=None, usage={**uso, "output_tokens": 1})
    partes = [_sse("message_start", {"type": "message_start", "message": inicio})]
    deltas_de_texto = 0
    for i, b in enumerate(m["content"]):
        if b["type"] == "thinking":
            partes.append(_sse("content_block_start", {"type": "content_block_start", "index": i,
                                                       "content_block": {"type": "thinking", "thinking": "", "signature": ""}}))
            if b.get("thinking"):
                partes.append(_sse("content_block_delta", {"type": "content_block_delta", "index": i,
                                                           "delta": {"type": "thinking_delta", "thinking": b["thinking"]}}))
            partes.append(_sse("content_block_delta", {"type": "content_block_delta", "index": i,
                                                       "delta": {"type": "signature_delta", "signature": b["signature"]}}))
        elif b["type"] == "text":
            partes.append(_sse("content_block_start", {"type": "content_block_start", "index": i,
                                                       "content_block": {"type": "text", "text": ""}}))
            for trozo in _de_a_tres_palabras(b["text"]):
                if cortar is not None and deltas_de_texto >= cortar:
                    partes.append(_sse("error", {"type": "error",
                                                 "error": {"type": "overloaded_error", "message": "Overloaded"}}))
                    return "".join(partes).encode("utf-8")
                partes.append(_sse("content_block_delta", {"type": "content_block_delta", "index": i,
                                                           "delta": {"type": "text_delta", "text": trozo}}))
                deltas_de_texto += 1
        elif b["type"] == "tool_use":
            partes.append(_sse("content_block_start", {"type": "content_block_start", "index": i,
                                                       "content_block": {"type": "tool_use", "id": b["id"],
                                                                         "name": b["name"], "input": {}}}))
            partes.append(_sse("content_block_delta", {"type": "content_block_delta", "index": i,
                                                       "delta": {"type": "input_json_delta",
                                                                 "partial_json": json.dumps(b["input"], ensure_ascii=False)}}))
        partes.append(_sse("content_block_stop", {"type": "content_block_stop", "index": i}))
    partes.append(_sse("message_delta", {"type": "message_delta",
                                         "delta": {"stop_reason": m["stop_reason"], "stop_sequence": None},
                                         "usage": {"output_tokens": uso["output_tokens"]}}))
    partes.append(_sse("message_stop", {"type": "message_stop"}))
    return "".join(partes).encode("utf-8")


def cliente_con(responder: Callable[[dict], dict]) -> anthropic.AsyncAnthropic:
    """Un AsyncAnthropic de verdad cuyo transporte contesta `responder(body)`:
    en JSON, o en SSE si el pedido vino con `stream: true`."""
    def manejar(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/messages", request.url.path
        cuerpo = json.loads(request.content)
        respuesta = responder(cuerpo)
        if cuerpo.get("stream"):
            return httpx.Response(200, content=flujo(respuesta),
                                  headers={"content-type": "text/event-stream", "request-id": "req_simulado"})
        respuesta = {k: v for k, v in respuesta.items() if not k.startswith("_")}
        return httpx.Response(200, json=respuesta, headers={"request-id": "req_simulado"})

    return anthropic.AsyncAnthropic(
        api_key="sk-ant-simulada-no-es-una-clave",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(manejar)),
        max_retries=0,
    )


class ApiGrabada:
    """Contesta en orden las respuestas cargadas y guarda los pedidos."""

    def __init__(self, respuestas: list[dict]):
        self.respuestas = list(respuestas)
        self.pedidos: list[dict] = []

    def __call__(self, cuerpo: dict) -> dict:
        self.pedidos.append(cuerpo)
        if not self.respuestas:
            raise AssertionError("La API simulada recibió más pedidos de los esperados")
        return self.respuestas.pop(0)

    def cliente(self) -> anthropic.AsyncAnthropic:
        return cliente_con(self)


# ---------------------------------------------------------------------------
# El simulador para el servidor de prueba
# ---------------------------------------------------------------------------

_NUMEROS = {
    "uno": "1", "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5", "seis": "6", "siete": "7",
    "ocho": "8", "nueve": "9", "diez": "10", "veinte": "20", "treinta": "30", "cuarenta": "40",
    "cincuenta": "50", "sesenta": "60", "setenta": "70", "ochenta": "80", "noventa": "90",
    "cien": "100", "doscientas": "200", "trescientas": "300", "quinientas": "500",
}


def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").casefold()
    return "".join(c for c in s if not unicodedata.combining(c))


# Cómo se reconoce una conversación de la oficina del Escuadrón: el prompt
# arranca con esto, y la línea siguiente dice quién es («Sos Valentina, …»).
# Es app.services.escuadron.MARCA (una prueba controla que coincidan); acá va
# copiado para no importar la app desde la IA simulada.
_MARCA_DEL_ESCUADRON = "Estás en la oficina del Escuadrón Lechuza, en Core Tienda."

# Lo que dicen en el entorno de pruebas: frases armadas, no el modelo. Cada
# regla es (palabras que se buscan, sin tildes; respuesta). Gana la primera
# que aparece; el saludo va después, así «hola, ¿quiénes son?» contesta lo que
# se preguntó. {nombre} es quien contesta.
SALUDO_DEL_ESCUADRON = ("{hola} Soy {nombre}, del Escuadrón Lechuza. Estoy en modo de prueba: te contesto con frases "
                        "armadas, no con la IA de verdad. Preguntame quiénes somos, cuándo trabajamos o cómo pedirnos "
                        "un cambio.")
REGLAS_DEL_ESCUADRON: tuple[tuple[tuple[str, ...], str], ...] = (
    (("quienes", "equipo", "escuadron", "integrantes"),
     "Somos ocho: Sofía, Martina, Lucía, Tomás, Bruno, Ramiro, Clara y Valentina. Cada uno tiene su oficio."),
    (("cuando", "horario", "horarios", "noche", "hora", "horas"),
     "El equipo de la noche trabaja de lunes a viernes, de dos a cinco de la mañana. El correo lo contestamos de "
     "ocho a dieciocho, cada hora."),
    (("pedir", "pido", "pedido", "pedidos", "cambio", "cambios", "mejora", "mejoras"),
     "Contalo respondiendo a un mail del equipo: lo anotamos y te decimos cuándo lo hacemos. Ivan va en copia y "
     "decide qué se publica."),
    (("prueba", "pruebas", "produccion", "publicar", "publica", "publican"),
     "Solo Ivan decide: con A PRUEBAS lo vemos en el entorno de pruebas, con A PRODUCCIÓN se publica y con NO se "
     "descarta."),
    (("vip", "cliente", "clientes"),
     "Lo de Clientes VIP es solo de Valentina y es confidencial: respondele a un mail de ella."),
    (("persona", "humana", "humano", "real", "robot"),
     "Soy una inteligencia artificial del Escuadrón Lechuza: el personaje de la oficina es un dibujo."),
    (("hola", "buen dia", "buenos dias", "buenas"), SALUDO_DEL_ESCUADRON),
)
ECO_DEL_ESCUADRON = ('Me escribiste: "{texto}". En el entorno de pruebas contesto con frases armadas: probá '
                     'preguntarme quiénes somos o cómo pedirnos un cambio.')


def _dice(p: str, palabras: tuple[str, ...]) -> bool:
    return re.search(r"\b(" + "|".join(re.escape(x) for x in palabras) + r")\b", p) is not None


def _texto_del_sistema(cuerpo: dict, i: int) -> str:
    system = cuerpo.get("system")
    if isinstance(system, str):
        return system if i == 0 else ""
    if isinstance(system, list) and len(system) > i:
        return system[i].get("text", "")
    return ""


def es_del_escuadron(cuerpo: dict) -> bool:
    return _texto_del_sistema(cuerpo, 0).startswith(_MARCA_DEL_ESCUADRON)


# El chat de Clientes VIP (app/services/valentina_vip.py) se reconoce por sus herramientas.
HERRAMIENTAS_DE_VALENTINA_VIP = ("buscar_clientes", "ficha_cliente", "mostrar_en_la_lista", "como_viene_un_grupo",
                                 "acciones_y_resultados")


def es_de_valentina_vip(cuerpo: dict) -> bool:
    return "como_viene_un_grupo" in {t.get("name") for t in cuerpo.get("tools") or []}


_ESTADOS_VIP = (("en riesgo", "En riesgo"), ("perdid", "Perdido"), ("crecien", "Creciendo"), ("estable", "Estable"),
                ("nuevo", "Nuevo"), ("bajando", "Bajando"))
_TIPOS_VIP = (("fresco", "Frescos"), ("rotiser", "Rotisería"), ("almacen", "Almacén y limpieza"),
              ("electro", "Electro y no alimentos"), ("mixto", "Mixto"))


def grupo_de_la_pregunta(pregunta: str) -> dict:
    """El filtro general que se lee en una pregunta por un grupo de clientes VIP, con palabras clave (no es el
    modelo): canal, quintil, estado, tipo y mes (AAAA-MM). Vacío si no nombra ninguno."""
    p = _norm(pregunta)
    salida: dict = {}
    if re.search(r"\b(e-?commerce|online|web)\b", p):
        salida["canal"] = "ecommerce"
    elif re.search(r"\b(salon|tienda fisica)\b", p):
        salida["canal"] = "salon"
    q = re.search(r"\bq([0-5])\b|quintil ([0-5])\b", p)
    if q:
        salida["quintil"] = int(q.group(1) or q.group(2))
    elif re.search(r"quintil mas alto|mas gastan|que mas gasta", p):
        salida["quintil"] = 5
    elif re.search(r"quintil mas bajo|menos gastan|que menos gasta", p):
        salida["quintil"] = 1
    for palabra, estado in _ESTADOS_VIP:
        if palabra in p:
            salida["estado"] = estado
            break
    for palabra, tipo in _TIPOS_VIP:
        if palabra in p:
            salida["tipo"] = tipo
            break
    mes = re.search(r"\b(20\d\d-(0[1-9]|1[0-2]))\b", p)
    if mes:
        salida["mes"] = mes.group(1)
    return salida


def _plata(n) -> str:
    return "—" if n is None else "$ " + f"{int(round(n)):,}".replace(",", ".")


def _pct(x) -> str:
    if x is None:
        return "sin variación"
    return f"{'+' if x > 0 else ''}{x:.1f}%".replace(".", ",")


class SimuladorDeDonTino:
    """Reglas simples en lugar del modelo. Ver el docstring del módulo."""

    def __call__(self, cuerpo: dict) -> dict:
        if es_del_escuadron(cuerpo):
            return self._escuadron(cuerpo)
        if es_de_valentina_vip(cuerpo):
            return self._valentina_vip(cuerpo)
        formato = (cuerpo.get("output_config") or {}).get("format")
        if formato and "observaciones" in (formato.get("schema") or {}).get("properties", {}):
            return self._revision(cuerpo)
        if formato:
            return self._brief(cuerpo)
        return self._chat(cuerpo)

    # --- Don Tino ------------------------------------------------------------

    def _chat(self, cuerpo: dict) -> dict:
        ofrecidas = {t["name"] for t in cuerpo.get("tools") or []}
        ultimo = cuerpo["messages"][-1]
        if isinstance(ultimo["content"], str):
            return self._elegir_herramientas(ultimo["content"], ofrecidas)
        resultados = [b for b in ultimo["content"] if b.get("type") == "tool_result"]
        pregunta = next(
            (m["content"] for m in reversed(cuerpo["messages"]) if m["role"] == "user" and isinstance(m["content"], str)),
            "",
        )
        pedidas = {}
        for m in cuerpo["messages"]:
            if m["role"] == "assistant" and isinstance(m["content"], list):
                for b in m["content"]:
                    if b.get("type") == "tool_use":
                        pedidas[b["id"]] = b["name"]
        partes = [self._redactar(pedidas.get(r["tool_use_id"], ""), json.loads(r["content"]), pregunta)
                  for r in resultados]
        return mensaje([pensamiento(), texto("\n\n".join(p for p in partes if p))],
                       entrada=3_400, salida=420, cache_leido=11_000)

    def _elegir_herramientas(self, pregunta: str, ofrecidas: set[str]) -> dict:
        p = _norm(pregunta)
        llamadas: list[tuple[str, dict]] = []
        if "cargad" in p:
            periodo = "semana_que_viene" if "que viene" in p or "proxima" in p else "esta_semana"
            llamadas.append(("calendario_carga", {"periodo": periodo}))
        elif "pieza" in p:
            args: dict = {"periodo": "semana_que_viene" if "que viene" in p else "esta_semana"}
            if "sin aprobar" in p:
                args["estados"] = ["pendiente", "en-proceso"]
            if "express" in p:
                args["mundo"] = "tienda_express"
            llamadas.append(("calendario_piezas", args))
        elif "hacer hoy" in p or "tengo que hacer" in p:
            llamadas.append(("calendario_tareas", {"responsable": "yo", "periodo": "hoy"}))
            llamadas.append(("calendario_avisos", {"para": "yo", "periodo": "hoy"}))
        else:
            m = re.search(r"(?:estado|viene)\s+(?:del|de la|de|el|la)\s+([a-zA-ZáéíóúñÁÉÍÓÚÑ0-9 ]+?)(?:\s+para\b|\?|$)",
                          pregunta, re.IGNORECASE)
            if m and ("como viene" in p or "estado" in p):
                llamadas.append(("calendario_accion", {"texto": m.group(1).strip()}))
        llamadas = [(n, a) for n, a in llamadas if n in ofrecidas]
        if not llamadas:
            if any(k in p for k in ("pieza", "cargad", "hacer hoy", "como viene", "estado")):
                return mensaje([texto("No tengo acceso al calendario con tus permisos: pedile a un "
                                      "administrador el permiso de ver el calendario.")])
            return mensaje([texto("(Modo de prueba, sin IA real.) Preguntame por el calendario: "
                                  "\"¿cómo viene el Ciberlunes?\", \"¿qué tengo que hacer hoy?\"...")])
        return mensaje([pensamiento(), texto("Me fijo en el calendario.")] + [herramienta(n, a) for n, a in llamadas],
                       "tool_use", entrada=1_100, salida=90, cache_escrito=10_900)

    @staticmethod
    def _fecha(iso: str | None) -> str:
        return f"{iso[8:10]}/{iso[5:7]}" if iso else "sin fecha"

    def _redactar(self, nombre: str, datos: dict, pregunta: str) -> str:
        if "error" in datos:
            ajeno = re.search(r"no tiene acceso a ([^:]+):", datos["error"])
            if ajeno:
                return f"No tenés acceso a {ajeno.group(1)}, así que no te puedo contar nada de ese mundo."
            return f"No puedo contestarte eso: {datos['error']}"
        f = self._fecha
        if nombre == "calendario_accion":
            a = datos["accion"]
            link = f"[{a['nombre']}]({a['link']})"
            piezas = datos.get("piezas", [])
            tareas = datos.get("tareas", [])
            listas = [p for p in piezas if p["estado"] in ("aprobado", "publicado")]
            faltan = [p for p in piezas if p["estado"] not in ("aprobado", "publicado")]
            abiertas = [t for t in tareas if t["estado"] != "hecha"]
            hechas = [t for t in tareas if t["estado"] == "hecha"]
            riesgos = [p for p in faltan if p.get("atrasada")] + [t for t in abiertas if t.get("vencida")]
            if "gerencia" not in _norm(pregunta):
                return (f"{link} ({a.get('categoria', 'sin categoría')}) va del {f(a['desde'])} al {f(a['hasta'])}: "
                        f"{a['cuando']}. Piezas: {len(listas)} de {len(piezas)} aprobadas o publicadas. "
                        f"Tareas: {len(hechas)} de {len(tareas)} hechas.")
            renglones = [
                "**Resumen**",
                f"- {link}, del {f(a['desde'])} al {f(a['hasta'])} ({a['cuando']}). "
                f"{len(listas)} de {len(piezas)} piezas listas y {len(hechas)} de {len(tareas)} tareas hechas.",
                "**Listo**",
                *([f"- {p['area']}: {p['formato']} ({p['estado']})" for p in listas] + [f"- Tarea: {t['titulo']}" for t in hechas]
                  or ["- Nada todavía."]),
                "**Falta**",
                *([f"- {p['area']}: {p['formato']}, {p['estado']}, sale el {f(p.get('sale'))}" for p in faltan]
                  + [f"- {t['titulo']}: {t['responsable']}, vence el {f(t.get('vence'))}" for t in abiertas]
                  or ["- Nada."]),
                "**Riesgos**",
                *([f"- {r.get('titulo') or r.get('formato')}: atrasada o vencida" for r in riesgos] or ["- No hay riesgos a la vista."]),
                "**Próximos pasos**",
                *([f"- {t['responsable']}: {t['titulo']}" for t in abiertas[:4]] or ["- Seguir el plan."]),
            ]
            return "\n".join(renglones)
        if nombre == "calendario_piezas":
            piezas = datos.get("piezas", [])
            if not piezas:
                return "No hay piezas en ese período con esos estados."
            return "\n".join([f"Encontré {datos['total']} pieza(s):"] + [
                f"- [{p['accion']['nombre']}]({p['accion']['link']}) · {p['area']}: {p['formato']} — "
                f"{p['estado']}, sale el {f(p['sale'])}" for p in piezas])
        if nombre == "calendario_tareas":
            tareas = datos.get("tareas", [])
            if not tareas:
                return "No tenés tareas para hoy ni vencidas."
            return "\n".join(["Tus tareas:"] + [
                f"- {t['titulo']} ([{t['accion']['nombre']}]({t['accion']['link']})) — "
                f"{'venció' if t.get('vencida') else 'vence'} el {f(t.get('vence'))}" for t in tareas])
        if nombre == "calendario_avisos":
            avisos = datos.get("avisos", [])
            if not avisos:
                return "Hoy no te sale ningún aviso."
            return "\n".join(["Avisos:"] + [f"- [{a['accion']['nombre']}]({a['accion']['link']}) arranca el {f(a['arranca'])}"
                                            for a in avisos])
        if nombre == "calendario_carga":
            personas = datos.get("personas", [])
            if not personas:
                return "Nadie tiene tareas abiertas en ese período."
            return "\n".join([f"Del {f(datos['periodo']['desde'])} al {f(datos['periodo']['hasta'])}:"] + [
                f"- **{r['persona']}**: {r['vencen_en_el_periodo']} vencen en el período, {r['vencidas']} vencidas, "
                f"{r['abiertas']} abiertas en total" for r in personas])
        return json.dumps(datos, ensure_ascii=False)[:500]

    # --- La oficina del Escuadrón ---------------------------------------------

    def _escuadron(self, cuerpo: dict) -> dict:
        """Frases armadas según lo que dijo la persona (REGLAS_DEL_ESCUADRON),
        en boca de quien le toca (la segunda línea del prompt) y con el nombre
        de pila de quien escribe (del bloque de la conversación). Para probar
        la pantalla con sus estados, tres pedidos especiales:
        - «falla la ia»: la API simulada se cae (como en la revisión);
        - «cortate»: el saludo se corta a mitad, con un error de la API;
        - «no contestes»: el modelo se niega sin decir nada (refusal)."""
        contenido = cuerpo["messages"][-1]["content"]
        if isinstance(contenido, list):
            contenido = " ".join(b.get("text", "") for b in contenido if b.get("type") == "text")
        p = _norm(contenido)
        quien = re.search(r"Te habla (.+?)\.", _texto_del_sistema(cuerpo, 1))
        hola = f"¡Hola, {quien.group(1).split()[0]}!" if quien else "¡Hola!"
        soy = re.search(r"^Sos ([^,]+),", _texto_del_sistema(cuerpo, 0), re.M)
        nombre = soy.group(1) if soy else "del Escuadrón"
        saludo = SALUDO_DEL_ESCUADRON.replace("{hola}", hola).replace("{nombre}", nombre)
        if "falla la ia" in p:
            raise ConnectionError("IA simulada caída a propósito")
        if "no contestes" in p:
            return mensaje([pensamiento()], "refusal", entrada=900, salida=8, cache_leido=8_000)
        if "cortate" in p:
            return {**mensaje([pensamiento(), texto(saludo)], entrada=900, salida=60, cache_leido=8_000),
                    "_cortar_despues_de": 2}
        regla = next((r for palabras, r in REGLAS_DEL_ESCUADRON if _dice(p, palabras)), None)
        if regla is not None:
            respuesta = regla.replace("{hola}", hola).replace("{nombre}", nombre)
        else:
            dicho = " ".join(contenido.split())
            respuesta = ECO_DEL_ESCUADRON.replace("{texto}", dicho if len(dicho) <= 120 else dicho[:119] + "…")
        return mensaje([pensamiento(), texto(respuesta)], entrada=900, salida=60, cache_leido=8_000)

    # --- Valentina en Clientes VIP ----------------------------------------------

    def _valentina_vip(self, cuerpo: dict) -> dict:
        """Valentina en el chat de Clientes VIP, con reglas: una pregunta por un grupo («¿cómo vienen los de
        Ecommerce del quintil más alto?») pide como_viene_un_grupo; «mostrame…» o «filtrá…», mostrar_en_la_lista;
        «ficha del 1234», ficha_cliente; «¿cómo rindió la acción X?» o «¿cómo rindieron las acciones?»,
        acciones_y_resultados (antes que el grupo: «Cupón de almacén» es el nombre de la acción, no el tipo Almacén, y
        no cambia el filtro de la pantalla). Con lo que devuelven arma la respuesta: de un grupo y de una acción, solo
        totales y porcentajes (como le pide la consigna al modelo de verdad)."""
        ultimo = cuerpo["messages"][-1]
        if isinstance(ultimo["content"], str):
            p = _norm(ultimo["content"])
            grupo = grupo_de_la_pregunta(ultimo["content"])
            ficha = re.search(r"\b(?:ficha|cliente)\D{0,12}(\d{3,})", p)
            accion = re.search(r"\baccion(?:es)?\b\s*(.*)", p)
            if accion:
                nombre = re.sub(r"[?¿!.]+", " ", accion.group(1)).strip()
                llamada = ("acciones_y_resultados", {"buscar": nombre} if nombre else {})
            elif ficha:
                llamada = ("ficha_cliente", {"id_cliente": int(ficha.group(1))})
            elif re.search(r"\b(mostra|mostrame|filtra|filtrame|poneme|dejame|ver los|ver las)", p):
                llamada = ("mostrar_en_la_lista", grupo)
            elif grupo:
                llamada = ("como_viene_un_grupo", grupo)
            else:
                return mensaje([texto("(Modo de prueba, sin IA real.) Preguntame por un grupo: «¿cómo vienen los de "
                                      "Ecommerce del quintil más alto?» o «mostrame los En riesgo».")])
            return mensaje([pensamiento(), texto("Me fijo en los datos.")] + [herramienta(*llamada)], "tool_use",
                           entrada=1_300, salida=80, cache_escrito=9_000)
        pedidas = {b["id"]: b["name"] for m in cuerpo["messages"] if m["role"] == "assistant"
                   and isinstance(m["content"], list) for b in m["content"] if b.get("type") == "tool_use"}
        partes = []
        for r in ultimo["content"]:
            if r.get("type") != "tool_result":
                continue
            contenido = r["content"] if isinstance(r["content"], str) else json.dumps(r["content"])
            try:
                datos = json.loads(contenido)
            except ValueError:
                partes.append(contenido)          # mostrar_en_la_lista contesta en texto
                continue
            partes.append(self._redactar_vip(pedidas.get(r["tool_use_id"], ""), datos))
        return mensaje([pensamiento(), texto("\n\n".join(x for x in partes if x))], entrada=2_800, salida=300,
                       cache_leido=9_000)

    @staticmethod
    def _redactar_vip(nombre: str, datos: dict) -> str:
        if "error" in datos:
            return f"No puedo contestarte eso: {datos['error']}"
        if nombre == "como_viene_un_grupo":
            cab = f"**{datos['grupo']}** ({datos['sobre']})."
            if datos.get("grupo_chico"):
                return f"{cab} {datos.get('aviso', '')}".strip()
            v, c, r = datos["venta"], datos["clientes_que_compraron"], (datos.get("riesgo") or {}).get("ahora")
            frase = (f"{cab} En {datos['mes']} compraron {_plata(v['ahora'])} ({_pct(v['variacion'])} contra "
                     f"{datos['anterior']}, los mismos clientes); compraron {c['ahora']} ({_pct(c['variacion'])}).")
            if r:
                frase += f" En riesgo o perdidos: {str(r['pct']).replace('.', ',')}% del grupo."
            return " ".join([frase, *datos.get("avisos", [])])
        if nombre == "acciones_y_resultados":
            acciones = datos.get("acciones") or []
            if not acciones:
                return "No encontré ninguna acción registrada con ese nombre."
            lineas = []
            for a in acciones[:3]:
                r = a.get("resultado") or {}
                que = r.get("texto") or r.get("nota") or a.get("espera") or a.get("estado")
                lineas.append(f"**{a['nombre']}** ({a['grupo']}, del {a['desde']} al {a['hasta']}): {que}")
            return "\n".join(lineas + ["Es una estimación: el rango es del 95%."])
        if nombre == "buscar_clientes":
            return f"Hay {datos['total']} clientes{(' (' + datos['sobre'] + ')') if datos.get('sobre') else ''}."
        if nombre == "ficha_cliente":
            c = datos.get("cliente") or {}
            return f"La ficha del cliente {c.get('id_cliente')}: está {c.get('segmento', 'sin estado')}."
        return json.dumps(datos, ensure_ascii=False)[:300]

    # --- Brief -----------------------------------------------------------------

    def _brief(self, cuerpo: dict) -> dict:
        contenido = cuerpo["messages"][-1]["content"]
        dictado = re.search(r"<dictado>\n(.*)\n</dictado>", contenido, re.S).group(1)
        tipo = re.search(r"Tipo de pieza: ([^.]+)\.", contenido).group(1)
        esquema = cuerpo["output_config"]["format"]["schema"]
        de_campos = esquema["properties"]["campos"]
        if "$ref" in de_campos:
            de_campos = esquema["$defs"][de_campos["$ref"].split("/")[-1]]
        claves = list(de_campos["properties"])
        d = _norm(dictado)
        # Lo mínimo para entender números dichos en palabras ("dos por uno",
        # "cuarenta locales"); el modelo de verdad entiende mucho más.
        for palabra, numero in _NUMEROS.items():
            d = re.sub(rf"\b{palabra}\b", numero, d)
        d = re.sub(r"\b(\d+) por (\d+)\b", r"\1x\2", d)
        campos: dict = {c: None for c in claves}
        dudas: list[str] = []

        def buscar(patron: str) -> re.Match | None:
            return re.search(patron, d)

        # Con unidad: "2x1" es una mecánica, no una medida.
        if "medidas" in campos and (m := buscar(r"(\d+\s*x\s*\d+\s*(?:cm|mm|px)|\ba[345]\b)")):
            campos["medidas"] = m.group(1).upper() if m.group(1).startswith("a") else m.group(1)
        if "cantidad" in campos and (m := buscar(r"(\d+)\s*(?:cenefas|unidades|piezas)")):
            campos["cantidad"] = m.group(1)
        if "precio_mecanica" in campos and (m := buscar(r"(\d+\s*x\s*\d+(?:\s+en\s+[a-z ]+?)?)(?:,|\.|$| del| para)")):
            campos["precio_mecanica"] = m.group(1).strip()
        if (m := buscar(r"del?\s+(\d{1,2})\s+al\s+(\d{1,2})(?:\s+de\s+([a-z]+))?")):
            valor = f"del {m.group(1)} al {m.group(2)}" + (f" de {m.group(3)}" if m.group(3) else "")
            for c in ("vigencia", "fechas", "fecha", "fecha_envio"):
                if c in campos:
                    campos[c] = valor
                    break
            if not m.group(3):
                dudas.append("¿De qué mes son las fechas?")
        if "locales" in campos and (m := buscar(r"(\d+)\s+locales")):
            campos["locales"] = f"{m.group(1)} locales"
        if "legales" in campos and ("sin legales" in d or "no lleva legales" in d):
            campos["legales"] = "No lleva"
        if "asunto" in campos and (m := re.search(r"asunto:?\s+([^,.]+)", dictado, re.I)):
            campos["asunto"] = m.group(1).strip()
        if "fecha_envio" in campos and (m := re.search(r"sale (?:el )?([^,.]+)", dictado, re.I)):
            campos["fecha_envio"] = m.group(1).strip()
        if "llamado_accion" in campos and (m := re.search(r"bot[oó]n:?\s+([^,.]+)", dictado, re.I)):
            campos["llamado_accion"] = m.group(1).strip()
        if "texto" in campos:
            campos["texto"] = dictado.strip()
        campana = re.search(r"para (?:el|la) ([A-Za-zÁÉÍÓÚáéíóúñ]+)", dictado)
        resumen = f"{tipo}" + (f" {campana.group(1)}" if campana else "")
        if campos.get("precio_mecanica"):
            resumen += f": {campos['precio_mecanica']}"
        salida = {"resumen": resumen, "campos": campos,
                  "notas": f"Para {campana.group(1)}." if campana else None, "dudas": dudas}
        return mensaje([texto(json.dumps(salida, ensure_ascii=False))], entrada=820, salida=160)

    # --- Revisión de piezas ------------------------------------------------------

    def _revision(self, cuerpo: dict) -> dict:
        """Observaciones DE EJEMPLO para ver la pantalla del aprobador: no mira
        la imagen (no hay modelo). Siempre las mismas tres, armadas con el
        pedido: una de ortografía sobre el título («OFERAT»), una de precio
        si el pedido trae precio y una de legales si los trae. La imagen de
        prueba del recorrido se dibuja con esos errores para que coincidan.
        La de ortografía va en cada imagen, con su lugar en cada una (21/11/2026:
        es lo que se le pide ahora al modelo cuando un problema está en
        varias imágenes); las otras dos, en la primera.
        Si el pedido dice "sin observaciones", devuelve la lista vacía; si
        dice "falla la ia" (por ejemplo, en el comentario de la agencia), la
        API simulada se cae, para ver que la entrega sigue igual. Si trae los
        cambios pedidos en la ronda anterior, dice algo de cada marca (ver
        `_cambios_pedidos`)."""
        bloques = cuerpo["messages"][-1]["content"]
        tamanos = [tuple(int(n) for n in m.groups()) for b in bloques if b.get("type") == "text"
                   for m in [re.match(r"Imagen \d+ de \d+ \((\d+) × (\d+) px\):", b["text"])] if m]
        pedido = next(b["text"] for b in reversed(bloques) if b.get("type") == "text")
        ancho, alto = tamanos[0] if tamanos else (1000, 1000)
        cambios = self._cambios_pedidos(pedido)
        if "falla la ia" in _norm(pedido):
            raise ConnectionError("IA simulada caída a propósito")
        if "sin observaciones" in _norm(pedido):
            return mensaje([pensamiento(), texto(json.dumps({"observaciones": [], "cambios_pedidos": cambios},
                                                            ensure_ascii=False))], entrada=4_300, salida=900)
        obs = [{
            "tipo": "ortografia", "gravedad": "importante", "imagen": i,
            "texto": "Dice «OFERAT»: debería ser «OFERTA».",
            "x": round(a * 0.30), "y": round(h * 0.12),
        } for i, (a, h) in enumerate(tamanos or [(ancho, alto)], 1)]
        if (precio := re.search(r"^- Precio: (.+)$", pedido, re.M)):
            obs.append({
                "tipo": "precio_vigencia", "gravedad": "importante", "imagen": 1,
                "texto": f"El precio de la pieza no es el del pedido: el pedido dice {precio.group(1).strip()}.",
                "x": round(ancho * 0.28), "y": round(alto * 0.52),
            })
        if re.search(r"^- Legales: ", pedido, re.M):
            obs.append({
                "tipo": "legal", "gravedad": "a_revisar", "imagen": 1,
                "texto": "No se ven los legales que pide el pedido. Deberían ir abajo.",
                "x": round(ancho * 0.5), "y": round(alto * 0.94),
            })
        return mensaje([pensamiento(), texto(json.dumps({"observaciones": obs, "cambios_pedidos": cambios},
                                                        ensure_ascii=False))],
                       entrada=4_800, salida=1_400)

    @staticmethod
    def _cambios_pedidos(pedido: str) -> list[dict]:
        """Lo que dice de cada marca pedida en la ronda anterior (19/11/2026),
        DE EJEMPLO: no mira la imagen. La primera, hecha; la segunda, que
        falta; las demás, dudosas. Así se ven las tres en la pantalla de quien
        aprueba. Sin cambios pedidos, la lista va vacía. En la primera entrega
        (21/11/2026) hace lo mismo con cada punto del pedido inicial ("-
        Punto N:"), con otras notas; y también con los pedidos del
        comentario ("- Marca N (pedida en el comentario…"), que antes se
        salteaba.

        Un punto o una marca que no es un pedido sobre la pieza (21/11/2026:
        un plazo como «Para el viernes», un saludo, un «Cualquier duda…»)
        va "no_aplica", como le piden las instrucciones al modelo de verdad;
        los demás siguen con su lugar en la lista."""
        bloque = re.search(r"<cambios_pedidos>\n(.*?)\n</cambios_pedidos>", pedido, re.S)
        if not bloque:
            return []
        if bloque.group(1).startswith("Es la primera entrega"):
            ejemplos = [("hecho", "Se ve cumplido lo que se pidió."), ("falta", "No se ve en la pieza."),
                        ("dudoso", "No se llega a ver si está.")]
        else:
            ejemplos = [("hecho", "Se ve el cambio que se pidió."), ("falta", "Sigue igual que en el envío anterior."),
                        ("dudoso", "No se llega a ver si se cambió.")]
        cambios = []
        renglones = re.findall(r"^- (?:Marca|Punto) (\d+)[^:\n]*: (.*)$", bloque.group(1), re.M)
        for i, (n, que) in enumerate(renglones):
            veredicto, nota = ejemplos[min(i, 2)]
            if re.match(r"(para (el|la|este|esta|manana|hoy)\b|cualquier (duda|cosa|consulta)|saludos|gracias)",
                        _norm(que)):
                veredicto, nota = "no_aplica", "No es un pedido sobre la pieza."
            cambios.append({"numero": int(n), "veredicto": veredicto, "nota": nota})
        return cambios
