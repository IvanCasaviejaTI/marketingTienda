"""Las sugerencias: las agencias (y cualquiera) proponen y ven en qué quedó (0137).

Ivan (25/11/2026, H-082 del cuaderno; OK el 30/12/2026): «una sección o botón de Sugerencias donde las agencias
puedan dejar comentarios. Cada sugerencia tendría un estado visible (Recibida, En evaluación, Implementada), así
ven que su aporte se tiene en cuenta. Sirve para priorizar con información real de quienes la usan».

Las reglas:

- **Dejar una** lo puede cualquiera con sesión, sin permiso (la agencia no puede tener otros que los suyos:
  app/core/externos.py). Título corto, el detalle y, si quiere, de qué pantalla habla.
- **Ver**: cada uno las suyas. Una cuenta de agencia, además, las de su agencia (las cuentas de una agencia
  comparten su tablero y se ven los nombres; ver externos.misma_empresa). Nadie más ve las de otro.
- **Administrarlas** (`sugerencias.gestionar`, viene con Admin; el superadmin siempre): verlas todas, filtrar por
  estado y por agencia, cambiar el estado y responder. «No por ahora» lleva el motivo, que es lo que lee quien la
  dejó. Una cuenta externa nunca, aunque le tildaran el permiso.
- **El aviso**: cuando cambia el estado (o el equipo le responde), a quien la dejó le llega a la campanita (y por
  mail, si los tiene prendidos), y el aviso lleva a /sugerencias?id=N. A quien la cambia, no (si es suya).
- **El aviso de una nueva** (ORIGEN_NUEVA): cuando entra una, les llega a quienes las administran (el permiso o
  superadmin; ni las cuentas externas ni las automáticas, ni quien la dejó), y lleva a «Todas» con esa marcada
  (/sugerencias?vista=todas&id=N). Sin esto nadie se enteraba de que había llegado algo.

Lo puro (sin base) va arriba, para probarlo sin levantar nada; lo que toca la base, abajo.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import Text, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import externos

PERMISO = "sugerencias.gestionar"
# El origen de los avisos de la campanita (Notificacion.origen_tipo); la referencia es el id de la sugerencia.
ORIGEN = "sugerencia"
# El de «entró una sugerencia nueva», a quienes las administran.
ORIGEN_NUEVA = "sugerencia_nueva"

ESTADOS = ("recibida", "en_evaluacion", "implementada", "no_por_ahora")
ESTADO_INICIAL = "recibida"
NOMBRES = {
    "recibida": "Recibida",
    "en_evaluacion": "En evaluación",
    "implementada": "Implementada",
    "no_por_ahora": "No por ahora",
}

MAX_TITULO = 120
MAX_DETALLE = 4000
MAX_RESPUESTA = 2000
# Cuántas puede dejar una persona en 24 horas: un freno por si algo se dispara solo (la base es de 500 MB).
MAX_POR_DIA = 30
# Cuántas trae la lista de quien las administra (las más nuevas primero).
MAX_EN_LA_LISTA = 500

# De qué pantalla habla: una clave corta («tablero», «calendario»…). La lista que se ofrece está en
# frontend/lib/sugerencias.ts (PANTALLAS); acá solo se cuida la forma.
_PANTALLA = re.compile(r"^[a-z0-9-]{1,40}$")

NO_TITULO = "Poné un título corto: de qué se trata, en pocas palabras."
TITULO_LARGO = f"El título va corto: hasta {MAX_TITULO} letras. Lo demás va en el detalle."
NO_DETALLE = "Contá tu sugerencia en el detalle: qué cambiarías y para qué te serviría."
DETALLE_LARGO = f"El detalle puede tener hasta {MAX_DETALLE} letras."
PANTALLA_MAL = "Esa pantalla no está en la lista. Elegí una de la lista o dejala en blanco."
ESTADO_MAL = "Ese estado no existe: Recibida, En evaluación, Implementada o No por ahora."
FALTA_MOTIVO = "Para dejarla en «No por ahora», escribí el motivo: es lo que va a leer quien la dejó."
RESPUESTA_LARGA = f"La respuesta puede tener hasta {MAX_RESPUESTA} letras."
DEMASIADAS = "Ya dejaste muchas sugerencias hoy. Probá de nuevo mañana."
NO_ESTA = "Esa sugerencia no existe."


# ---------------------------------------------------------------------------
# Lo puro
# ---------------------------------------------------------------------------

def puede_gestionar(usuario) -> bool:
    """Si ve todas y les cambia el estado: el superadmin o quien tiene el permiso, y nunca una cuenta externa
    (externos.puede_tener ya lo frena). Pura."""
    return usuario is not None and externos.puede_tener(usuario, PERMISO)


def clave_de_su_agencia(usuario) -> str | None:
    """La agencia cuyas sugerencias ve esta persona además de las suyas: la de su cuenta externa (sin tildes ni
    mayúsculas, como externos.clave_de_empresa). Del equipo, ninguna. Pura."""
    if not externos.es_externo(usuario):
        return None
    return externos.clave_de_empresa(getattr(usuario, "empresa", None))


def empresa_al_dejarla(usuario) -> str | None:
    """La agencia que queda guardada con la sugerencia: la de la cuenta externa, sin espacios de más. Pura."""
    if not externos.es_externo(usuario):
        return None
    return externos.limpiar_empresa(getattr(usuario, "empresa", None))


def validar_nueva(titulo: str | None, detalle: str | None, pantalla: str | None) -> tuple[str, str, str | None]:
    """(título, detalle, pantalla) listos para guardar, o ValueError con lo que hay que corregir. El título va en
    un renglón; el detalle conserva sus renglones. Pura."""
    t = " ".join((titulo or "").split())
    if not t:
        raise ValueError(NO_TITULO)
    if len(t) > MAX_TITULO:
        raise ValueError(TITULO_LARGO)
    d = (detalle or "").strip()
    if not d:
        raise ValueError(NO_DETALLE)
    if len(d) > MAX_DETALLE:
        raise ValueError(DETALLE_LARGO)
    p = (pantalla or "").strip().lower() or None
    if p is not None and not _PANTALLA.match(p):
        raise ValueError(PANTALLA_MAL)
    return t, d, p


def validar_cambio(estado_actual: str, respuesta_actual: str | None, *, estado: str | None = None,
                   respuesta: str | None = None, cambia_respuesta: bool = False) -> tuple[str, str | None]:
    """(estado, respuesta) como quedan, o ValueError. Se puede pasar a cualquier estado (también volver atrás:
    quien administra se puede equivocar). Lo que no se manda queda como estaba; una respuesta en blanco la borra.
    «No por ahora» exige un motivo (el que se manda o el que ya tenía). Pura."""
    nuevo_estado = estado_actual if estado is None else estado
    if nuevo_estado not in ESTADOS:
        raise ValueError(ESTADO_MAL)
    nueva_respuesta = respuesta_actual
    if cambia_respuesta:
        nueva_respuesta = (respuesta or "").strip() or None
    if nueva_respuesta is not None and len(nueva_respuesta) > MAX_RESPUESTA:
        raise ValueError(RESPUESTA_LARGA)
    if nuevo_estado == "no_por_ahora" and not nueva_respuesta:
        raise ValueError(FALTA_MOTIVO)
    return nuevo_estado, nueva_respuesta


def _corto(texto: str | None, largo: int) -> str:
    limpio = " ".join((texto or "").split())
    return limpio if len(limpio) <= largo else limpio[: largo - 1].rstrip() + "…"


def mensaje_del_aviso(titulo: str, estado_antes: str, estado: str, respuesta_antes: str | None,
                      respuesta: str | None) -> str | None:
    """Lo que le llega a la campanita de quien la dejó, o None si no hay nada que contarle (no cambió el estado ni
    le respondieron algo nuevo). Pura."""
    t = _corto(titulo, 80)
    r = _corto(respuesta, 300) if respuesta else ""
    respuesta_nueva = bool(r) and (respuesta or "").strip() != (respuesta_antes or "").strip()
    if estado != estado_antes:
        if estado == "no_por_ahora":
            return f"Tu sugerencia «{t}» quedó en «No por ahora». El motivo: {r}"
        if estado == "implementada":
            texto = f"Tu sugerencia «{t}» pasó a «Implementada»: ya está en la plataforma. ¡Gracias por proponerla!"
        else:
            texto = f"Tu sugerencia «{t}» pasó a «{NOMBRES[estado]}»."
        return f"{texto} El equipo te respondió: {r}" if respuesta_nueva else texto
    if respuesta_nueva:
        return f"El equipo respondió tu sugerencia «{t}»: {r}"
    return None


def mensaje_de_nueva(titulo: str, quien: str | None, empresa: str | None) -> str:
    """Lo que les llega a quienes las administran cuando entra una nueva: quién (y su agencia) y el título. Pura."""
    nombre = " ".join((quien or "").split()) or "Alguien"
    de = f"{nombre} ({empresa})" if empresa else nombre
    return f"{de} dejó una sugerencia: «{_corto(titulo, 80)}». Mirala en Sugerencias, en «Todas»."


def quienes_reciben_la_nueva(cuentas, salvo: int | None) -> list[int]:
    """A quiénes les llega el aviso de una nueva: las cuentas activas que las administran (superadmin o el permiso),
    ni externas (no pueden tenerlo) ni automáticas (clave fija: las de agente, que nadie lee), y no quien la dejó.
    `cuentas`: (id, permisos, superusuario, externa, clave_fija). Pura."""
    return [uid for uid, permisos, superusuario, externa, clave_fija in cuentas
            if uid != salvo and not externa and not clave_fija and (superusuario or PERMISO in (permisos or []))]


def _iso(valor: datetime | None) -> str | None:
    return valor.isoformat() if valor else None


def a_json(s, yo_id: int, quien: str | None = None, *, cambiada_por: str | None = None,
           para_quien_gestiona: bool = False) -> dict:
    """Una sugerencia como la ve quien mira. `quien` (el nombre de quien la dejó) va solo si la puede ver: quien
    las administra, o alguien de la misma agencia. Quién la cambió, solo a quien las administra. Pura."""
    salida = {
        "id": s.id,
        "titulo": s.titulo,
        "detalle": s.detalle,
        "pantalla": s.pantalla,
        "estado": s.estado,
        "respuesta": s.respuesta,
        "creadaEl": _iso(s.created_at),
        "estadoCambiadoEl": _iso(s.estado_cambiado_at),
        "propia": s.creada_por_id is not None and s.creada_por_id == yo_id,
        "quien": quien,
        "empresa": s.empresa,
    }
    if para_quien_gestiona:
        salida["cambiadaPor"] = cambiada_por
    return salida


def contar_por_estado(estados) -> dict[str, int]:
    """Cuántas hay en cada estado (todos, aunque sea 0), para los filtros. Pura."""
    cuenta = {e: 0 for e in ESTADOS}
    for e in estados:
        if e in cuenta:
            cuenta[e] += 1
    return cuenta


# ---------------------------------------------------------------------------
# Con la base
# ---------------------------------------------------------------------------

def _condicion_de_lo_que_ve(modelo, usuario):
    """Las suyas y, a una cuenta de agencia, las de su agencia (comparando como externos.misma_empresa)."""
    propias = modelo.creada_por_id == usuario.id
    clave = clave_de_su_agencia(usuario)
    if not clave:
        return propias
    return or_(propias, externos.empresa_en_sql(modelo.empresa) == clave)


async def las_de(db: AsyncSession, usuario) -> list[dict]:
    """Lo que ve en «Tus sugerencias»: las suyas (y las de su agencia), las más nuevas primero."""
    from app.models.sugerencia import Sugerencia
    from app.models.user import User

    filas = (await db.execute(
        select(Sugerencia, User.full_name)
        .outerjoin(User, User.id == Sugerencia.creada_por_id)
        .where(_condicion_de_lo_que_ve(Sugerencia, usuario))
        .order_by(Sugerencia.created_at.desc(), Sugerencia.id.desc())
        .limit(MAX_EN_LA_LISTA)
    )).all()
    # El nombre de un compañero de su agencia sí (se ven entre ellos); el propio no hace falta.
    return [a_json(s, usuario.id, None if s.creada_por_id == usuario.id else nombre) for s, nombre in filas]


async def cuantas_hoy(db: AsyncSession, usuario_id: int, ahora: datetime | None = None) -> int:
    from app.models.sugerencia import Sugerencia

    desde = (ahora or datetime.now(timezone.utc)) - timedelta(hours=24)
    return (await db.execute(
        select(func.count(Sugerencia.id)).where(Sugerencia.creada_por_id == usuario_id, Sugerencia.created_at >= desde)
    )).scalar_one()


async def dejar(db: AsyncSession, usuario, titulo: str, detalle: str, pantalla: str | None):
    """Guarda una sugerencia nueva (ya validada) en «Recibida» y les avisa a quienes las administran. No hace
    commit."""
    from app.models.notificacion import Notificacion
    from app.models.sugerencia import Sugerencia
    from app.models.user import User

    s = Sugerencia(titulo=titulo, detalle=detalle, pantalla=pantalla, estado=ESTADO_INICIAL,
                   creada_por_id=usuario.id, empresa=empresa_al_dejarla(usuario))
    db.add(s)
    await db.flush()
    await db.refresh(s)
    # Las candidatas las filtra la base (superadmin, o el permiso en su lista); la regla de verdad es la pura.
    cuentas = (await db.execute(
        select(User.id, User.permissions, User.is_superuser, User.es_externo, User.clave_fija).where(
            User.is_active.is_(True), User.es_externo.is_(False),
            or_(User.is_superuser.is_(True), cast(User.permissions, Text).like(f'%"{PERMISO}"%')),
        )
    )).all()
    mensaje = mensaje_de_nueva(s.titulo, getattr(usuario, "full_name", None), s.empresa)[:1000]
    for uid in quienes_reciben_la_nueva(cuentas, usuario.id):
        db.add(Notificacion(user_id=uid, tipo=ORIGEN_NUEVA, mensaje=mensaje, origen_tipo=ORIGEN_NUEVA,
                            origen_ref=str(s.id)))
    await db.flush()
    return s


async def todas(db: AsyncSession, usuario, *, estado: str | None = None, agencia: str | None = None,
                equipo: bool = False) -> dict:
    """Lo que ve quien las administra: todas (o las de un estado, de una agencia o las del equipo), con cuántas hay
    en cada estado (con el filtro de agencia puesto) y las agencias que dejaron alguna, para los filtros."""
    from app.models.sugerencia import Sugerencia
    from app.models.user import User

    if estado and estado not in ESTADOS:
        raise ValueError(ESTADO_MAL)
    de_agencia = []
    if equipo:
        de_agencia.append(Sugerencia.empresa.is_(None))
    elif agencia and (clave := externos.clave_de_empresa(agencia)):
        de_agencia.append(externos.empresa_en_sql(Sugerencia.empresa) == clave)

    autor, cambio = aliased(User), aliased(User)
    consulta = (
        select(Sugerencia, autor.full_name, cambio.full_name)
        .outerjoin(autor, autor.id == Sugerencia.creada_por_id)
        .outerjoin(cambio, cambio.id == Sugerencia.cambiada_por_id)
        .where(*de_agencia)
    )
    if estado:
        consulta = consulta.where(Sugerencia.estado == estado)
    filas = (await db.execute(
        consulta.order_by(Sugerencia.created_at.desc(), Sugerencia.id.desc()).limit(MAX_EN_LA_LISTA)
    )).all()
    estados = (await db.execute(select(Sugerencia.estado).where(*de_agencia))).scalars().all()
    empresas = (await db.execute(
        select(Sugerencia.empresa).where(Sugerencia.empresa.is_not(None)).distinct()
    )).scalars().all()
    return {
        "sugerencias": [a_json(s, usuario.id, nombre, cambiada_por=quien_cambio, para_quien_gestiona=True)
                        for s, nombre, quien_cambio in filas],
        "porEstado": contar_por_estado(estados),
        "agencias": sorted(externos.sin_repetir(empresas), key=lambda n: (externos.clave_de_empresa(n) or "")),
    }


async def cambiar(db: AsyncSession, usuario, sugerencia_id: int, *, estado: str | None = None,
                  respuesta: str | None = None, cambia_respuesta: bool = False):
    """Le cambia el estado y/o la respuesta y le avisa a quien la dejó (si no es quien la cambia). Devuelve la
    sugerencia, o None si no existe. ValueError si el cambio no vale. No hace commit."""
    from app.models.notificacion import Notificacion
    from app.models.sugerencia import Sugerencia

    s = await db.get(Sugerencia, sugerencia_id)
    if s is None:
        return None
    estado_antes, respuesta_antes = s.estado, s.respuesta
    nuevo_estado, nueva_respuesta = validar_cambio(estado_antes, respuesta_antes, estado=estado,
                                                   respuesta=respuesta, cambia_respuesta=cambia_respuesta)
    if nuevo_estado == estado_antes and nueva_respuesta == respuesta_antes:
        return s
    ahora = datetime.now(timezone.utc)
    if nuevo_estado != estado_antes:
        s.estado_cambiado_at = ahora
    s.estado, s.respuesta = nuevo_estado, nueva_respuesta
    s.cambiada_por_id = usuario.id
    mensaje = mensaje_del_aviso(s.titulo, estado_antes, nuevo_estado, respuesta_antes, nueva_respuesta)
    if mensaje and s.creada_por_id is not None and s.creada_por_id != usuario.id:
        db.add(Notificacion(user_id=s.creada_por_id, tipo=ORIGEN, mensaje=mensaje[:1000], origen_tipo=ORIGEN,
                            origen_ref=str(s.id)))
    await db.flush()
    return s


async def para_quien_gestiona(db: AsyncSession, usuario, s) -> dict:
    """Una sugerencia como la ve quien las administra (con quién la dejó y quién la cambió), después de cambiarla."""
    from app.models.user import User

    ids = [i for i in (s.creada_por_id, s.cambiada_por_id) if i is not None]
    nombres = dict((await db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))).all()) if ids else {}
    return a_json(s, usuario.id, nombres.get(s.creada_por_id), cambiada_por=nombres.get(s.cambiada_por_id),
                  para_quien_gestiona=True)


def destino_del_aviso(ref: str | None) -> str:
    """A dónde lleva el aviso (la campanita y el botón del mail): la lista, con esa sugerencia marcada. Lo mismo
    que destinoDelAviso en frontend/lib/sugerencias.ts. Pura."""
    ref = (ref or "").strip()
    return f"/sugerencias?id={ref}" if ref.isdigit() else "/sugerencias"


def destino_del_aviso_de_nueva(ref: str | None) -> str:
    """A dónde lleva «entró una sugerencia nueva»: «Todas», con esa marcada. Lo mismo que destinoDelAvisoDeNueva en
    frontend/lib/sugerencias.ts. Pura."""
    ref = (ref or "").strip()
    return f"/sugerencias?vista=todas&id={ref}" if ref.isdigit() else "/sugerencias?vista=todas"
