"""Lo que la gente hace en Core Tienda, para el Escuadrón (22/12/2026).

Ivan: «quiero agentes pensantes… un equipo proactivo». Para que cada dueño conozca a quien usa su parte de la
plataforma (docs/equipo-nocturno/EQUIPO.md), la reunión del día mira qué se hizo la última semana:

- GET /escuadron/uso: por área (el prefijo de la acción del registro: `calendario.copiar` es de «calendario»),
  cuántas veces y cuántas personas, y lo que gastó la IA por función. Todo contado: sin nombres, sin mails y sin
  ids. Lo que usan menos de 3 personas va junto en «otras»: un área que usa una sola persona la nombraría (la revisión
  del 22/12/2026). Lo que hacen las cuentas del propio Escuadrón (la de agente de las rutinas y la de pruebas) va
  aparte: no es uso de la gente, pero lo que gasta la prueba de la mañana se tiene que ver.
- GET /escuadron/uso/contactos: hasta 3 personas de Tienda Inglesa (@tiendainglesa.com.uy, activas, ni externas ni
  del Escuadrón, y no Ivan) que más usaron un área en los últimos 30 días, para que su dueño les pueda escribir una
  pregunta (una por semana y por persona, con Ivan en copia: EQUIPO.md, «Hablar con la gente»; el servidor lo frena,
  ver `PREGUNTA`). Eso lo lee solo la sesión de la rutina: nunca va al cuaderno, a un PR ni al repo.

Clientes VIP no sale nunca (la revisión del 22/12/2026): ni sus accesos en el uso, ni su IA, ni a quién escribirle.
Es confidencial y lo lleva Valentina en su rutina, no la reunión.

Las dos las pide la cuenta de agente de las rutinas (escuadron.contar) o un admin. El registro guarda lo que se
crea, se cambia, se borra o se exporta (no cada pantalla que se abre): es lo que la gente hace, no todo lo que mira.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select

from app.core.config import settings
from app.core.externos import es_externo
from app.models.ai_usage_log import AIUsageLog
from app.models.audit_log import AuditLog
from app.models.user import User
from app.services.escuadron_pizarra import es_admin, es_cuenta_de_agente

DOMINIO_DE_TIENDA = "@tiendainglesa.com.uy"
MAX_DIAS = 90
ACCIONES_POR_AREA = 8
MAX_CONTACTOS = 3
# Lo que usan menos personas que esto va junto en «otras»: con 1 o 2, el área dice quién es.
MIN_PERSONAS = 3
OTRAS = "otras"
# Un principio de acción del registro: «calendario», «cenefas.diccionario», «productos-ti» (el guion es del mapa).
_AREA = re.compile(r"^[a-z][a-z0-9_-]{1,39}(\.[a-z0-9_]{1,40}){0,2}$")
AREA_INVALIDA = ("El área es el principio de una acción del registro, en minúsculas («calendario», «cenefas», "
                 "«cenefas.diccionario»).")
# Lo confidencial: no sale del servidor por acá (acciones «clientes_vip.*», funciones de IA «clientes_vip_*»).
CONFIDENCIALES = ("clientes_vip",)
ES_CONFIDENCIAL = "Clientes VIP es confidencial: no sale del servidor por acá. Lo lleva Valentina en su rutina."


def area_de(accion: str | None) -> str:
    """El área de una acción del registro: lo que va antes del primer punto. Pura."""
    return (accion or "").split(".", 1)[0].strip().lower() or "otra"


def es_confidencial(nombre: str | None) -> bool:
    """Una acción, una función de IA o un área de Clientes VIP. Pura."""
    n = (nombre or "").strip().lower().replace("-", "_")
    return any(n == c or n.startswith(c + ".") or n.startswith(c + "_") for c in CONFIDENCIALES)


def es_cuenta_de_pruebas(usuario) -> bool:
    """La cuenta de pruebas del Escuadrón: la de settings.ESCUADRON_PRUEBAS_ID o una «Cuenta automática» (clave fija,
    que solo pone el superadmin) que no es admin ni externa: un programa, no una persona. Pura."""
    if usuario is None:
        return False
    fija = settings.ESCUADRON_PRUEBAS_ID
    if fija and getattr(usuario, "id", None) == fija:
        return True
    return (bool(getattr(usuario, "clave_fija", False)) and not es_admin(usuario)
            and not es_externo(usuario))


def es_del_escuadron(usuario) -> bool:
    """Si es una cuenta del Escuadrón (lo que hace no es uso de la gente): la de agente de las rutinas
    (escuadron_pizarra.es_cuenta_de_agente: clave fija, escuadron.contar y ni admin ni superadmin) o la de pruebas.
    Un permiso solo no alcanza (la revisión del 22/12/2026): escuadron.contar lo tienen también dos personas admin y
    todo superadmin, y su uso y su IA se contaban como del Escuadrón. Pura."""
    return usuario is not None and (es_cuenta_de_agente(usuario) or es_cuenta_de_pruebas(usuario))


def es_quien_publica(usuario) -> bool:
    return getattr(usuario, "id", None) == settings.QUIEN_PUBLICA_ID


def puede_ser_contacto(usuario) -> bool:
    """Alguien de Tienda Inglesa a quien el dueño de un área le puede escribir: activo, con mail de Tienda, ni
    externo (una agencia, un local), ni del Escuadrón, ni Ivan (a él se le cuenta en el cierre). Pura."""
    correo = str(getattr(usuario, "email", "") or "").strip().lower()
    return (usuario is not None and bool(getattr(usuario, "is_active", False))
            and correo.endswith(DOMINIO_DE_TIENDA)
            and not es_externo(usuario)
            and not es_del_escuadron(usuario)
            and not es_quien_publica(usuario))


def _dias(dias) -> int:
    return max(1, min(int(dias), MAX_DIAS))


def resumir(acciones, ia, del_escuadron: set[int], dias: int) -> dict:
    """Arma el resumen sin nombres. `acciones`: filas (acción, user_id, veces); `ia`: filas (función, user_id,
    veces, costo). Lo de las cuentas de `del_escuadron` no suma al uso de la gente: su IA va aparte. Clientes VIP no
    sale. Lo que usan menos de MIN_PERSONAS personas va junto: las áreas, en «otras» (sin detalle); las acciones de un
    área, en «<área>.otras»; las funciones de la IA, en «otras». Pura."""
    areas: dict[str, dict] = {}
    gente: set[int] = set()
    for accion, uid, veces in acciones:
        if (uid is not None and uid in del_escuadron) or es_confidencial(accion):
            continue
        nombre = area_de(accion)
        area = areas.setdefault(nombre, {"area": nombre, "veces": 0, "personas": set(), "acciones": {}})
        por_accion = area["acciones"].setdefault(accion, {"accion": accion, "veces": 0, "personas": set()})
        area["veces"] += int(veces)
        por_accion["veces"] += int(veces)
        if uid is not None:
            area["personas"].add(uid)
            por_accion["personas"].add(uid)
            gente.add(uid)

    def contado(cosa: dict) -> dict:
        return {**cosa, "personas": len(cosa["personas"])}

    lista_de_areas = []
    otras = {"area": OTRAS, "veces": 0, "personas": set()}
    for area in sorted(areas.values(), key=lambda a: (-a["veces"], a["area"])):
        if len(area["personas"]) < MIN_PERSONAS:
            otras["veces"] += area["veces"]
            otras["personas"] |= area["personas"]
            continue
        grandes, juntas = [], {"accion": f"{area['area']}.{OTRAS}", "veces": 0, "personas": set()}
        for a in sorted(area["acciones"].values(), key=lambda a: (-a["veces"], a["accion"])):
            if len(a["personas"]) >= MIN_PERSONAS:
                grandes.append(a)
            else:
                juntas["veces"] += a["veces"]
                juntas["personas"] |= a["personas"]
        detalle = [contado(a) for a in grandes[:ACCIONES_POR_AREA]]
        if juntas["veces"]:
            detalle.append(contado(juntas))
        lista_de_areas.append({**contado({k: v for k, v in area.items() if k != "acciones"}), "acciones": detalle})
    if otras["veces"]:
        lista_de_areas.append({**contado(otras), "acciones": []})

    de_la_gente: dict[str, dict] = {}
    del_equipo: dict[str, dict] = {}
    for funcion, uid, veces, costo in ia:
        if es_confidencial(funcion):
            continue
        destino = del_equipo if (uid is not None and uid in del_escuadron) else de_la_gente
        f = destino.setdefault(funcion or "otra", {"funcion": funcion or "otra", "veces": 0, "usd": 0.0,
                                                    "personas": set()})
        f["veces"] += int(veces)
        f["usd"] += float(costo or 0)
        if uid is not None:
            f["personas"].add(uid)

    # Las funciones de la gente que usan menos de MIN_PERSONAS, juntas (el gasto total no cambia).
    juntas_ia = {"funcion": OTRAS, "veces": 0, "usd": 0.0, "personas": set()}
    for nombre in [n for n, f in de_la_gente.items() if len(f["personas"]) < MIN_PERSONAS]:
        f = de_la_gente.pop(nombre)
        juntas_ia["veces"] += f["veces"]
        juntas_ia["usd"] += f["usd"]
        juntas_ia["personas"] |= f["personas"]

    def funciones(d: dict[str, dict], con_personas: bool, al_final: dict | None = None) -> list[dict]:
        salida = []
        for f in sorted(d.values(), key=lambda x: (-x["usd"], x["funcion"])):
            fila = {"funcion": f["funcion"], "veces": f["veces"], "usd": round(f["usd"], 4)}
            if con_personas:
                fila["personas"] = len(f["personas"])
            salida.append(fila)
        if al_final and al_final["veces"]:
            salida.append({"funcion": al_final["funcion"], "veces": al_final["veces"], "usd": round(al_final["usd"], 4),
                           "personas": len(al_final["personas"])})
        return salida

    return {
        "dias": dias,
        "personas": len(gente),
        "areas": lista_de_areas,
        "ia": {
            "usd": round(sum(f["usd"] for f in de_la_gente.values()) + juntas_ia["usd"], 4),
            "funciones": funciones(de_la_gente, True, juntas_ia),
            "del_escuadron_usd": round(sum(f["usd"] for f in del_equipo.values()), 4),
            "del_escuadron": funciones(del_equipo, False),
        },
    }


async def _del_escuadron(db, ids: set[int]) -> set[int]:
    if not ids:
        return set()
    usuarios = (await db.execute(select(User).where(User.id.in_(ids)))).scalars().all()
    return {u.id for u in usuarios if es_del_escuadron(u)}


def _no_confidencial(columna):
    """Lo que no es de Clientes VIP, en SQL (el filtro de verdad lo hace `resumir`; esto ahorra traerlo). Lo que no
    tiene nombre (NULL) se trae igual."""
    return or_(columna.is_(None),
               ~or_(*[columna.like(c.replace("_", "\\_") + "%", escape="\\") for c in CONFIDENCIALES]))


async def resumen(db, dias: int = 7, ahora: datetime | None = None) -> dict:
    """Lo que se hizo en los últimos `dias` (1 a 90), por área y sin nombres, y lo que gastó la IA."""
    dias = _dias(dias)
    desde = (ahora or datetime.now(timezone.utc)) - timedelta(days=dias)
    acciones = (await db.execute(
        select(AuditLog.action, AuditLog.user_id, func.count())
        .where(AuditLog.created_at >= desde, _no_confidencial(AuditLog.action))
        .group_by(AuditLog.action, AuditLog.user_id)
    )).all()
    ia = (await db.execute(
        select(AIUsageLog.feature, AIUsageLog.user_id, func.count(),
               func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0))
        .where(AIUsageLog.created_at >= desde, _no_confidencial(AIUsageLog.feature))
        .group_by(AIUsageLog.feature, AIUsageLog.user_id)
    )).all()
    ids = {fila[1] for fila in (*acciones, *ia) if fila[1] is not None}
    resultado = resumir(acciones, ia, await _del_escuadron(db, ids), dias)
    resultado["desde"] = desde.isoformat()
    return resultado


def normalizar_area(area: str | None) -> str:
    """El área como la anota el registro: en minúsculas y con «_» en lugar de «-» («productos-ti» → «productos_ti»).
    ValueError si no tiene forma de área o si es confidencial. Pura."""
    a = (area or "").strip().lower()
    if not _AREA.match(a):
        raise ValueError(AREA_INVALIDA)
    a = a.replace("-", "_")
    if es_confidencial(a):
        raise ValueError(ES_CONFIDENCIAL)
    return a


async def contactos(db, area: str, dias: int = 30, maximo: int = MAX_CONTACTOS,
                    ahora: datetime | None = None) -> list[dict]:
    """Hasta `maximo` (3 como mucho) personas de Tienda Inglesa que más usaron un área: nombre, mail y cuántas
    veces. Para que el dueño del área les escriba una pregunta; nunca se anota en ningún lado."""
    area = normalizar_area(area)
    maximo = max(1, min(int(maximo), MAX_CONTACTOS))
    desde = (ahora or datetime.now(timezone.utc)) - timedelta(days=_dias(dias))
    filas = (await db.execute(
        select(AuditLog.user_id, func.count().label("veces"))
        .where(AuditLog.created_at >= desde, AuditLog.user_id.is_not(None),
               or_(AuditLog.action == area,
                   AuditLog.action.like(area.replace("_", "\\_") + ".%", escape="\\")))
        .group_by(AuditLog.user_id)
        .order_by(func.count().desc(), AuditLog.user_id)
        .limit(50)
    )).all()
    if not filas:
        return []
    usuarios = {u.id: u for u in (await db.execute(
        select(User).where(User.id.in_([uid for uid, _ in filas])))).scalars().all()}
    salida = []
    for uid, veces in filas:
        u = usuarios.get(uid)
        if u is not None and puede_ser_contacto(u):
            salida.append({"nombre": u.full_name, "correo": u.email.strip().lower(), "veces": int(veces)})
        if len(salida) >= maximo:
            break
    return salida


# ---------------------------------------------------------------------------
# «Salir a preguntar» (EQUIPO.md, «Hablar con la gente»): los frenos están en el servidor, no solo en el texto (la
# revisión del 22/12/2026). Lo pasa POST /escuadron/correo/enviar con `pregunta`.
# ---------------------------------------------------------------------------

PREGUNTA = "escuadron.correo.pregunta"
DIAS_ENTRE_PREGUNTAS = 7


def dominios_de_pregunta() -> set[str]:
    return {d.strip().lower().lstrip("@") for d in (settings.ESCUADRON_PREGUNTA_DOMINIOS or "").split(",")
            if d.strip()}


def huella_de_persona(correo: str) -> str:
    """La huella de una dirección (HMAC con la clave del servidor): el AuditLog guarda a quién se le preguntó sin
    guardar la dirección. Pura."""
    clave = (settings.APP_SECRET_KEY or "escuadron").encode("utf-8")
    return hmac.new(clave, (correo or "").strip().lower().encode("utf-8"), hashlib.sha256).hexdigest()[:40]


def problema_de_la_pregunta(para: list[str], cc: list[str], adjuntos: int, cabeceras: dict) -> str | None:
    """Lo que hace que un mail no sea una pregunta del dueño de un área (None si está bien). Pura.

    Una sola persona en «para», de los dominios de ESCUADRON_PREGUNTA_DOMINIOS; sin adjuntos; un mail nuevo (no la
    respuesta a un hilo: esa ya es una conversación)."""
    if len(para) != 1:
        return "Una pregunta va a una sola persona."
    correo = (para[0] or "").strip().lower()
    if "@" not in correo or correo.rsplit("@", 1)[-1] not in dominios_de_pregunta():
        return (f"Una pregunta va solo a direcciones de {', '.join(sorted(dominios_de_pregunta())) or 'ningún dominio'}"
                ": a otra, nunca.")
    if adjuntos:
        return "Una pregunta va sin adjuntos."
    if any(k.lower() in ("in-reply-to", "references") for k in (cabeceras or {})):
        return "Una pregunta es un mail nuevo: para seguir un hilo, se responde."
    return None


async def por_que_no_se_puede_preguntar(db, correo: str, dueno: str,
                                        ahora: datetime | None = None) -> tuple[int, str] | None:
    """Por qué no se le puede mandar esa pregunta (el código HTTP y el motivo), o None si se puede: la dirección tiene
    que ser de alguien a quien se le puede escribir (puede_ser_contacto, lo mismo que da `contactos`: 422) y ni a esa
    persona ni a ese dueño les tiene que haber tocado ya su pregunta de la semana (429)."""
    correo = (correo or "").strip().lower()
    usuario = (await db.execute(select(User).where(func.lower(User.email) == correo))).scalars().first()
    if usuario is None or not puede_ser_contacto(usuario):
        return 422, "Esa dirección no es de alguien a quien el dueño de un área le pueda escribir (la da `contactos`)."
    desde = (ahora or datetime.now(timezone.utc)) - timedelta(days=DIAS_ENTRE_PREGUNTAS)
    filas = (await db.execute(
        select(AuditLog.details).where(AuditLog.action == PREGUNTA, AuditLog.created_at >= desde)
    )).scalars().all()
    huella = huella_de_persona(correo)
    for d in filas:
        d = d or {}
        if d.get("persona") == huella:
            return 429, "A esa persona ya le preguntamos esta semana: una pregunta por semana y por persona."
        if d.get("dueno") == dueno:
            return 429, "Ese dueño ya hizo su pregunta de esta semana: una por semana y por dueño."
    return None
