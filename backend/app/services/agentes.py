"""Los agentes del Escuadrón Lechuza cuando trabajan con la API, dentro de la plataforma.

Ivan (15/12/2026): «no quiero que sean dos agentes con el mismo nombre, quiero
conexión, aprendizaje… que tengan divididas las tareas que llevan con API y
las que llevan en la nube con mi cuenta». Doña Tina, Tinín, DogTi y CatTi ya
no están (quedan en el cuadro de honor de la oficina). Sus tareas las heredan
tres del Escuadrón:

- Valentina: Precios (lo que era de Doña Tina) y Finanzas (lo que era de DogTi).
- Lucía: Cenefas y el Convertidor (lo que era de Tinín).
- Ramiro: la validación de Redes Sociales (lo que era de CatTi).

Y una que no heredó de nadie (TAREAS_PROPIAS): Valentina en Mi competencia, las campañas de la
competencia, que sigue desde que empezaron.

Cada uno es uno solo, con dos maneras de trabajar:
- con la API, acá: al instante, en la pantalla (este módulo arma quién es);
- en sus rutinas, con la cuenta de Claude de Ivan: lo de fondo.

Las une la memoria (en el Drive: memoria_agentes.py): lo que aprendió en sus rutinas lo usa
acá, y lo que la gente corrige acá (`agente_senales`) lo revisa en su rutina y,
si enseña algo, lo vuelve una nota de su memoria. Ver
.claude/skills/aprender-de-la-plataforma/SKILL.md.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from app.services import escuadron
from app.services.tino_personas import REGLA_DE_SOPORTE

logger = logging.getLogger(__name__)

# Lo de siempre de quien habla con la gente (lo que antes era el tono de la «familia Tino»).
TONO = (
    "Hablás en primera persona, en español rioplatense. Nunca mencionás que sos un modelo de lenguaje "
    "ni cuál: para quien te lee, siempre sos vos, respondiendo directamente."
)


@dataclass(frozen=True)
class Tarea:
    """Una de las tareas que un agente hace con la API."""
    agente: str      # la clave del Escuadrón: «valentina»
    ambito: str      # el de su memoria y sus señales: «precios»
    donde: str       # dónde la hace, como lo dice ella: «Precios»
    que: str         # qué hace ahí, en una línea
    heredada_de: str  # de quién la heredó (para la oficina y el cuadro de honor)


TAREAS: tuple[Tarea, ...] = (
    Tarea("valentina", "precios", "Precios",
          "buscás los precios de la competencia, filtrás lo que no es, comparás con Tienda Inglesa, "
          "decidís qué productos son el mismo (los gemelos) y escribís el reporte de precios",
          "Doña Tina"),
    Tarea("valentina", "finanzas", "Finanzas",
          "leés las facturas (en PDF o en foto) y contestás sobre el presupuesto, los movimientos y los canjes",
          "DogTi"),
    Tarea("lucia", "cenefas", "Cenefas y el Convertidor",
          "escribís las descripciones de los carteles de precio, agrupás categorías, reconocés las columnas "
          "de los Excel y ayudás con las plantillas de cenefas",
          "Tinín"),
    Tarea("ramiro", "rrss", "la validación de Redes Sociales",
          "revisás letra por letra las placas de redes sociales contra el mailing: precio, descripción, "
          "legales y fechas; leés lo que hay, tal cual está, sin corregirlo ni completarlo",
          "CatTi"),
)
POR_AMBITO: dict[str, Tarea] = {t.ambito: t for t in TAREAS}

# Las que no heredó de nadie. No van en TAREAS: esas son las de los precursores, y GET /agentes las
# lista con su «heredada_de» para la oficina y el cuadro de honor (y test_agentes.py las controla).
# Mi competencia (15/12/2026): las campañas de la competencia las sigue Valentina desde que empezaron
# (07/12/2026), y en la página de cada comercial contesta ella, con lo que aprendió de las campañas.
TAREAS_PROPIAS: tuple[Tarea, ...] = (
    Tarea("valentina", "campanas", "Mi competencia",
          "seguís las campañas de la competencia de cada día (las 22 cadenas, de lunes a viernes a las 7:30), "
          "las leés en los banners y le contás a cada comercial las que tocan lo suyo: por qué le aparece cada "
          "una, qué hace cada cadena y qué tan fuerte es",
          ""),
)
_DE_CADA_AMBITO: dict[str, Tarea] = {**POR_AMBITO, **{t.ambito: t for t in TAREAS_PROPIAS}}

# Los ámbitos de la memoria que existen (clientes_vip es de Valentina y confidencial: no entra acá).
AMBITOS = tuple(_DE_CADA_AMBITO)
AGENTES_DE_LA_API = tuple(dict.fromkeys(t.agente for t in TAREAS))


def tarea(ambito: str) -> Tarea:
    """La tarea de ese ámbito, heredada o propia (persona, persona_corta y memoria la usan)."""
    return _DE_CADA_AMBITO[ambito]


def persona(ambito: str, memoria: str = "", soporte: bool = False) -> str:
    """Quién es el agente que hace esa tarea, para el comienzo del prompt: el mismo del
    Escuadrón (nombre, oficio, manera de ser), lo que hace acá y lo que aprendió. Pura."""
    t = tarea(ambito)
    i = escuadron.POR_CLAVE[t.agente]
    partes = [
        f"Sos {i.nombre}, {i.oficio} del Escuadrón Lechuza de Core Tienda (la plataforma de marketing de "
        f"Tienda Inglesa). {i.como_es}",
        f"Acá, en {t.donde}, trabajás al instante desde la plataforma: {t.que}. Lo de fondo lo hacés en "
        f"tus rutinas del Escuadrón ({i.que_hace}).",
        TONO,
    ]
    if memoria:
        partes.append(memoria)
    if soporte:
        partes.append(REGLA_DE_SOPORTE)
    return "\n\n".join(partes)


def persona_corta(ambito: str) -> str:
    """Quién es, en una línea, para las tareas automáticas de mucho volumen (el filtro de cada
    búsqueda, los gemelos de las 7:10, los sinónimos, cada descripción): la persona entera en
    cada pedido duplicaba lo que se gasta en Precios (unos 1.400 pedidos por día). Pura."""
    t = tarea(ambito)
    i = escuadron.POR_CLAVE[t.agente]
    return f"Sos {i.nombre}, {i.oficio} del Escuadrón Lechuza de Core Tienda (Tienda Inglesa): {t.que}."


# ---------------------------------------------------------------------------
# La memoria (desde el 01/01/2027 en el Drive: memoria_agentes.py): lo que aprendió, para usarlo acá
# ---------------------------------------------------------------------------

MAX_NOTAS = 30
MAX_MEMORIA_CHARS = 4000
# La memoria cambia poco (la escriben sus rutinas): el texto de cada ámbito se arma una vez cada 10 minutos. El
# filtro de cada búsqueda y los gemelos de las 7:10 (miles de pedidos) no van al Drive cada vez.
CACHE_S = 600
# Lo más que espera una tarea a que el Drive conteste (solo sin nada en memoria: al prender el servidor). Si no
# contesta, la tarea sigue sin la memoria (o con la de antes) y se prueba de nuevo en REINTENTAR_S.
PLAZO_S = 3.0
REINTENTAR_S = 30
_cache: dict[str, tuple[float, str]] = {}


def _campo(n: Any, campo: str) -> str:
    return str((n.get(campo) if isinstance(n, dict) else getattr(n, campo, "")) or "")


def como_texto(notas: list[Any]) -> str:
    """Las notas activas, como las lee el agente: «- tema: texto». Pura."""
    if not notas:
        return ""
    lineas = []
    total = 0
    for n in notas[:MAX_NOTAS]:
        linea = f"- {_campo(n, 'tema').strip()}: {' '.join(_campo(n, 'texto').split())}"
        if total + len(linea) > MAX_MEMORIA_CHARS:
            break
        lineas.append(linea)
        total += len(linea)
    return ("LO QUE APRENDISTE (de tus rutinas y de lo que la gente corrigió). Usalo, pero si un dato de "
            "ahora lo contradice, manda el dato:\n" + "\n".join(lineas))


async def memoria(db, ambito: str) -> str:
    """El texto de la memoria del agente de ese ámbito, del Drive (memoria_agentes). Vacío si no hay; si el Drive no
    contesta, la tarea sigue igual: con la de antes, si había, o sin memoria. `db` ya no se usa (la memoria salió de
    la base el 01/01/2027); queda para no cambiar a quienes la llaman."""
    from app.services import memoria_agentes

    ahora = time.monotonic()
    guardada = _cache.get(ambito)
    if guardada and ahora - guardada[0] < CACHE_S:
        return guardada[1]
    try:
        t = tarea(ambito)
        notas = await memoria_agentes.leer(plazo=PLAZO_S)
        texto = como_texto(memoria_agentes.recientes(notas, t.agente, (ambito,), MAX_NOTAS))
        _cache[ambito] = (ahora, texto)
    except Exception as exc:  # noqa: BLE001  (sin la memoria, la tarea sigue)
        logger.info("agentes: %s sigue sin su memoria por ahora (%s)", ambito, type(exc).__name__)
        texto = guardada[1] if guardada else ""
        _cache[ambito] = (ahora - CACHE_S + REINTENTAR_S, texto)
    return texto


def olvidar() -> None:
    """Para las pruebas y cuando una rutina anota algo nuevo: la próxima vez se arma de nuevo con lo del Drive."""
    _cache.clear()


# ---------------------------------------------------------------------------
# Las señales (agente_senales): lo que la gente corrige, para aprender
# ---------------------------------------------------------------------------

MAX_DETALLE = 2000
TIPOS_DE_SENAL = (
    "no_es_el_mismo",     # Precios: la persona dijo que un gemelo/par no es el mismo producto
    "es_el_mismo",        # Precios: confirmó uno que se había dudado
    "descripcion_corregida",  # Cenefas: cambió a mano una descripción que había escrito el agente
    "categoria_corregida",    # Cenefas: cambió un grupo de categorías
    "columna_corregida",      # Cenefas: cambió una columna que el agente había reconocido
    "mecanica_corregida",     # Cenefas: eligió otra mecánica (familia) que la que sugirió el agente
    "factura_corregida",      # Finanzas: corrigió un campo leído de una factura
    "validacion_corregida",   # RRSS: marcó una placa «Está bien» o «Está mal» distinto que el agente, o dijo
                              # qué estaba mal, o cambió una marca que el agente ya había revisado
                              # (rrss/marcas.py; se anota con senal_que_cambia)
    "mas_de_esto", "no_me_interesa",  # Mi competencia
    "comentario",         # lo que alguien le dijo en el chat y vale la pena recordar
)


def _recortar(detalle: dict) -> dict:
    """El detalle, sin textos larguísimos (cada valor de texto hasta 400 caracteres). Pura."""
    limpio: dict = {}
    for clave, valor in (detalle or {}).items():
        if isinstance(valor, str):
            valor = " ".join(valor.split())[:400]
        limpio[str(clave)[:60]] = valor
    return limpio


def _abrir_sesion():
    from app.core.database import AsyncSessionLocal
    return AsyncSessionLocal()


async def senal(ambito: str, tipo: str, detalle: dict | None = None, user_id: int | None = None) -> None:
    """Anota algo que la gente corrigió o marcó, para que el agente lo revise en su rutina. Va en
    una sesión propia (no depende de que el pedido guarde) y nunca rompe lo que se estaba
    haciendo: si falla, se pierde esa señal y nada más."""
    if tipo not in TIPOS_DE_SENAL or (ambito not in POR_AMBITO and ambito != "campanas"):
        return
    try:
        from app.models.agente_senal import AgenteSenal
        agente = POR_AMBITO[ambito].agente if ambito in POR_AMBITO else "valentina"
        async with _abrir_sesion() as db:
            db.add(AgenteSenal(agente=agente, ambito=ambito, tipo=tipo, detalle=_recortar(detalle or {}),
                               user_id=user_id))
            await db.commit()
    except Exception as exc:
        logger.warning("agentes: no se pudo anotar la señal %s/%s (%s)", ambito, tipo, type(exc).__name__)


async def senal_revisada(db, sid: int | None) -> bool | None:
    """Si el agente ya revisó esa señal: True o False, o None si no hay o ya no está. La traba hasta el
    commit (FOR UPDATE): si la rutina la está marcando revisada en ese momento, se espera a que termine y
    se ve cómo quedó; si llega después, ya no la encuentra (ver /agentes/{agente}/senales/revisadas)."""
    if not sid:
        return None
    from app.models.agente_senal import AgenteSenal
    s = await db.get(AgenteSenal, sid, with_for_update=True)
    return None if s is None else bool(s.revisada)


async def senal_que_cambia(db, pendiente: int | None, ambito: str, tipo: str, detalle: dict | None,
                           user_id: int | None) -> int | None:
    """Una señal sobre algo que la persona puede volver a marcar (la marca de una placa de RRSS, 22/12/2026):
    vale la última. Va en la sesión del pedido y sin commit, porque la marca y su señal se guardan juntas.

    `pendiente` es la señal que dejó la marca anterior, si el agente todavía no la revisó (una revisada
    no se toca: es parte de lo que se aprendió). Se borra, y si `detalle` no es None se anota una nueva.
    Una señal no se cambia nunca en el lugar: si la rutina la bajó y la persona cambió la marca antes de
    que la marque revisada, la nueva no queda revisada sin que nadie la vea; la vieja ya no está, y la
    rutina se entera al marcarla. Cuándo hace falta una señal lo decide quien llama (para RRSS,
    rrss/marcas.hace_falta_senal).

    Devuelve el id de la señal nueva (None si no queda ninguna)."""
    if tipo not in TIPOS_DE_SENAL or ambito not in POR_AMBITO:
        return None
    from app.models.agente_senal import AgenteSenal
    if pendiente:
        previa = await db.get(AgenteSenal, pendiente, with_for_update=True)
        if previa is not None and not previa.revisada:
            await db.delete(previa)
    if detalle is None:
        return None
    nueva = AgenteSenal(agente=POR_AMBITO[ambito].agente, ambito=ambito, tipo=tipo, detalle=_recortar(detalle),
                        user_id=user_id)
    db.add(nueva)
    await db.flush()
    return nueva.id


# ---------------------------------------------------------------------------
# Los pedidos de cambios (Ivan, 15/12/2026): quien puede pedir cambios le pide algo a un agente en su chat.
# Hasta el 20/12/2026, solo un admin; desde la 0119, también quien tiene escuadron.pedir (lo da un admin en
# Administración). Desde el 21/12/2026 el permiso alcanza solo (quien pidió ve y aprueba su plan en «Tus pedidos»,
# sin la oficina) y se pide en cualquier chat de un agente, también en el de la oficina (Ivan: «cualquier agente,
# una Clara, lo que sea»); ningún chat manda un pedido al mail. La regla es una sola:
# escuadron_pizarra.puede_pedir_cambios.
# ---------------------------------------------------------------------------

HERRAMIENTA_PEDIR_CAMBIO = {
    "name": "pedir_cambio_al_escuadron",
    "description": (
        "Anota en la pizarra de la oficina un cambio en la plataforma que pide quien te escribe (puede pedirle "
        "cambios al Escuadrón: es admin o tiene el permiso): un control nuevo, un filtro, un dato que no está, algo "
        "que no se puede hacer con lo que hay. Antes de usarla, decile si ya se puede con lo que hay y cómo; usala "
        "solo si hace falta programar y la persona está de acuerdo en pedirlo. El Escuadrón arma un plan, se lo "
        "manda a la campanita para que lo apruebe, lo construye apenas está aprobado (en el horario de trabajo, a "
        "la hora siguiente; si no, a la noche) y después Ivan decide si se publica."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "titulo": {"type": "string", "description": "El cambio en una línea, claro (hasta 120 letras)"},
            "que_pide": {"type": "string", "description": "Qué quiere, con sus palabras y el detalle que dio"},
            "por_que": {"type": "string", "description": "Para qué lo necesita (si lo dijo)"},
        },
        "required": ["titulo", "que_pide"],
    },
}

INSTRUCCION_PUEDE_PEDIR = (
    "QUIEN TE ESCRIBE PUEDE PEDIRLE CAMBIOS AL ESCUADRÓN (es admin o tiene el permiso): si te pide un cambio en "
    "la plataforma (un control, un filtro, un dato nuevo, algo que no anda), primero fijate si ya se puede con lo "
    "que hay y decíselo concreto. Si no se puede, recomendá desarrollarlo, contá en una frase cómo lo harías y "
    "preguntale si querés que se lo pidas al Escuadrón; si dice que sí, usá pedir_cambio_al_escuadron. Todo pedido "
    "que te hacen acá se anota acá, en la pizarra: nunca lo mandes al mail. Después contale cómo sigue: el "
    "Escuadrón lo piensa en equipo (lo evalúa, lo cuestiona y arma el plan), le llega a la campanita para "
    "aprobarlo (tocando el aviso ve el plan, aunque no entre a la oficina) y, apenas lo aprueba, lo construyen (de "
    "lunes a viernes de 8 a 18, en la hora siguiente; si no, a la noche); Ivan decide si se publica y, si dice A "
    "PRODUCCIÓN, en unos minutos se ve en la plataforma."
)
INSTRUCCION_NO_PUEDE_PEDIR = (
    "QUIEN TE ESCRIBE NO TIENE EL PERMISO PARA PEDIRLE CAMBIOS AL ESCUADRÓN. Si te pide un cambio en la plataforma "
    "(algo que hoy no se puede hacer, algo nuevo o algo que no anda), decile sin vueltas que no se lo podés anotar: "
    "para pedir cambios hace falta el permiso «Pedirle cambios al Escuadrón Lechuza», que lo da un admin en "
    "Administración (con ese permiso lo pide en cualquier chat de un agente, o a Clara en «Tus pedidos» si no entra "
    "a la oficina, y aprueba su plan ahí mismo). No lo mandes a pedirlo a otro lado: sin el permiso no se anota en ningún lado. Igual ayudalo con lo "
    "que hay: decile qué se puede hacer hoy y cómo, concreto."
)


# La misma herramienta en el chat de la oficina (Ivan, 21/12/2026): ahí no hay una pantalla, así que dice cuál toca.
HERRAMIENTA_PEDIR_CAMBIO_EN_LA_OFICINA = {
    **HERRAMIENTA_PEDIR_CAMBIO,
    "description": HERRAMIENTA_PEDIR_CAMBIO["description"] + (
        " En la oficina: queda como pedido a vos (el integrante con el que habla) y la pizarra la ve toda la "
        "oficina, así que va sin datos de clientes ni números confidenciales."
    ),
    "input_schema": {
        **HERRAMIENTA_PEDIR_CAMBIO["input_schema"],
        "properties": {
            **HERRAMIENTA_PEDIR_CAMBIO["input_schema"]["properties"],
            "pantalla": {"type": "string", "description": (
                "La pantalla de la plataforma que toca el cambio, como aparece en el menú («Cenefas», «Mi "
                "competencia»); vacío si es de la oficina o de varias")},
        },
    },
}


# Cómo empieza lo que devuelve pedir_cambio cuando lo anotó (la oficina lo mira para no anotarlo dos veces).
ANOTADO = "Anotado en la pizarra como pedido #"


def puede_pedir_cambios(usuario) -> bool:
    """Si a esa persona se le ofrece la herramienta: la regla de escuadron_pizarra (admin, o escuadron.pedir)."""
    from app.services.escuadron_pizarra import puede_pedir_cambios as regla
    return regla(usuario)


def instruccion_de_cambios(usuario) -> str:
    return INSTRUCCION_PUEDE_PEDIR if puede_pedir_cambios(usuario) else INSTRUCCION_NO_PUEDE_PEDIR


async def pedir_cambio(db, agente: str, usuario, entrada: dict, pantalla: str | None = None) -> str:
    """Lo que hace la herramienta: lo anota en la pizarra (y avisa a Ivan). Devuelve el texto para el agente."""
    from app.services import escuadron_pizarra
    titulo = " ".join(str(entrada.get("titulo") or "").split())[:120]
    que = str(entrada.get("que_pide") or "").strip()[:1800]
    if len(titulo) < 2 or not que:
        return "Falta el título o qué pide: preguntale y volvé a intentarlo."
    try:
        fila = await escuadron_pizarra.pedir_cambio(db, agente, usuario, titulo, que, str(entrada.get("por_que") or ""),
                                                    pantalla)
    except PermissionError as exc:
        return str(exc)
    return (f"{ANOTADO}{fila.id}: «{fila.titulo}». El Escuadrón lo piensa en equipo, arma el plan y le llega a la "
            "campanita para aprobarlo (tocando el aviso lo ve, aunque no entre a la oficina); Ivan ya está avisado.")
