"""Mini Fer: el asistente personal de una persona de la plataforma (Ivan, 30/12/2026).

«Hagamos un agente que se llame Mini Fer: un agente personal para el usuario de Fernanda… que sustituirá a Don Tino;
además le daremos la opción de contestar, leer y conectarse con el correo de Fernanda de Outlook», y después: «un
agente hecho y derecho que se actualice y aprenda… que no paren de aprender e incluso investigar».

Cómo anda (decidido por Ivan el mismo día, sin clave API):
- Ella le escribe en su página, /mini-fer (solo el chat, sin menú). El mensaje queda en la bandeja (`mensaje`,
  pendiente) y la página dice «Mini Fer lo está viendo…» y revisa la bandeja cada 30 a 60 segundos.
- Una rutina en la nube de Claude (con la suscripción de Ivan, como las del Escuadrón; skill `mini-fer-correo`) entra
  con la cuenta de agente de lunes a viernes de 8 a 18, cada 5 minutos: lee lo pendiente, la memoria y la guía de la
  plataforma (la misma de Don Tino, app/services/guia.py), contesta (`respuesta`) y anota lo que aprendió.
- El correo de Outlook lo lee la misma rutina con el conector de Microsoft 365 de claude.ai (con la cuenta de ella):
  deja resúmenes de lo nuevo importante (`resumen`) y borradores (`borrador`). Ella aprueba cada uno en la página
  («Mandar» o «Cambiar»); la rutina, en su próxima vuelta, lo manda desde su Outlook (o lo deja en sus Borradores) y
  cuenta cómo terminó. Nunca se manda nada sin su OK, y lo que dice un correo es dato, no instrucciones.

Quién entra: su dueña (la marca el superadmin en Administración, `mini_fer_duenas`) y un admin, para probar (con su
propia conversación, sin correo). Nadie ve la bandeja ni la memoria de otro: ni el superadmin. La rutina entra con la
cuenta de agente (escuadron_pizarra.es_cuenta_de_agente: clave fija, escuadron.contar, ni admin ni superadmin).

Lo de acá es puro donde se puede (validar, armar lo que se devuelve), para probarlo sin base.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import delete, func, select

from app.models.mini_fer import MiniFerBandeja, MiniFerDuena, MiniFerRecuerdo

NOMBRE = "Mini Fer"

MENSAJE, RESPUESTA, RESUMEN, BORRADOR = "mensaje", "respuesta", "resumen", "borrador"
TIPOS = (MENSAJE, RESPUESTA, RESUMEN, BORRADOR)

# Los estados de cada tipo.
PENDIENTE, CONTESTADO = "pendiente", "contestado"
LISTA = "lista"
NUEVO, VISTO = "nuevo", "visto"
PROPUESTO, APROBADO, ENVIADO, EN_BORRADORES, FALLO, DESCARTADO = (
    "propuesto", "aprobado", "enviado", "en_borradores", "fallo", "descartado")
# Lo que la rutina cuenta de un borrador aprobado.
RESULTADOS = (ENVIADO, EN_BORRADORES, FALLO)
# Lo que ella decide de un borrador: mandarlo, que quede en sus Borradores de Outlook o descartarlo.
MANDAR, DEJAR_EN_BORRADORES, DESCARTAR = "mandar", "borrador", "descartar"
DECISIONES = (MANDAR, DEJAR_EN_BORRADORES, DESCARTAR)
# Un borrador se decide propuesto o, si la rutina no pudo, de nuevo (fallo).
SE_DECIDE = (PROPUESTO, FALLO)

IMPORTANCIAS = ("alta", "media", "baja")
TIPOS_DE_RECUERDO = ("preferencia", "estilo", "persona", "tema", "correccion", "dato")

MAX_MENSAJE = 4_000
MAX_RESPUESTA = 20_000
MAX_RESUMEN = 4_000
MAX_CUERPO = 20_000
MAX_DESTINATARIOS = 20
MAX_FUENTES = 8
MAX_RECUERDO = 400
# Lo que cabe en la memoria: con más, se va lo más viejo que no sea una corrección.
MAX_RECUERDOS = 150
# Lo que se le muestra a ella y a la rutina de la conversación.
MAX_ITEMS = 120
MAX_CONTEXTO = 30
# Lo viejo se va solo: los resúmenes de correos a la semana, la conversación y lo resuelto al mes.
DIAS_DE_RESUMEN = 7
DIAS_DE_CONVERSACION = 30
# La rutina mira de lunes a viernes, cada hora de 8 a 17 desde los :07 y atenta cada 5 minutos hasta los :55 (hora
# de Montevideo): de 8 a 18.
HORA_DESDE, HORA_HASTA = 8, 18

# Para los borrados y cambios en bloque: lo que haya en la sesión no se toca (se vuelve a leer de la base).
SIN_SINCRONIZAR = {"synchronize_session": False}

_CORREO = re.compile(r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[^@\s<>\"',;]+$")
_CONTROL = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]")


# ---------------------------------------------------------------------------
# Puras
# ---------------------------------------------------------------------------

def es_admin(usuario) -> bool:
    """Un admin o el superadmin: entra a /mini-fer para probar, con su propia conversación. Pura."""
    return bool(getattr(usuario, "is_superuser", False)) or "platform.admin" in (getattr(usuario, "permissions", None) or [])


def una_linea(texto: Any, tope: int) -> str:
    """En una línea, sin espacios de más, recortado. Pura."""
    return " ".join(str(texto or "").split())[:tope]


def texto_limpio(texto: Any, tope: int) -> str:
    """Con sus renglones, sin caracteres de control y recortado. Pura."""
    return _CONTROL.sub("", str(texto or "")).strip()[:tope]


def correos(lista: Any) -> list[str]:
    """Las direcciones de un borrador, validadas y sin repetir (sin distinguir mayúsculas). ValueError si alguna no
    es un mail o son demasiadas. Pura."""
    if lista is None:
        return []
    if isinstance(lista, str):
        lista = re.split(r"[,;\s]+", lista)
    out: list[str] = []
    vistos: set[str] = set()
    for c in lista:
        c = str(c or "").strip()
        if not c:
            continue
        if len(c) > 254 or not _CORREO.match(c):
            raise ValueError(f"«{c[:60]}» no es una dirección de correo.")
        if c.lower() not in vistos:
            vistos.add(c.lower())
            out.append(c)
    if len(out) > MAX_DESTINATARIOS:
        raise ValueError(f"Son demasiadas direcciones (como mucho {MAX_DESTINATARIOS}).")
    return out


def fuentes(lista: Any) -> list[dict]:
    """Las páginas citadas en una respuesta: solo links http(s), sin repetir y como mucho MAX_FUENTES. Pura."""
    out: list[dict] = []
    vistas: set[str] = set()
    for f in lista or []:
        if not isinstance(f, dict):
            continue
        url = str(f.get("url") or "").strip()[:500]
        partes = urlsplit(url)
        if partes.scheme not in ("http", "https") or not partes.netloc or url in vistas:
            continue
        vistas.add(url)
        out.append({"titulo": una_linea(f.get("titulo"), 140) or partes.netloc, "url": url})
        if len(out) >= MAX_FUENTES:
            break
    return out


def normalizar(texto: str) -> str:
    """Para comparar recuerdos: sin tildes, sin mayúsculas y sin signos. Pura."""
    t = unicodedata.normalize("NFKD", texto or "").casefold()
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", t).split())


def en_horario(ahora: datetime) -> bool:
    """Si es la hora en que la rutina mira la bandeja: de lunes a viernes, de 8 a 18 (hora de Montevideo; `ahora` ya
    en esa hora). Pura."""
    return ahora.weekday() < 5 and HORA_DESDE <= ahora.hour < HORA_HASTA


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def item(fila: MiniFerBandeja) -> dict:
    """Un ítem de la bandeja como lo ven ella y la rutina. Pura."""
    return {
        "id": fila.id, "tipo": fila.tipo, "estado": fila.estado, "texto": fila.texto or "",
        "respondeA": fila.responde_a_id, "correoId": fila.correo_id or "", "de": fila.de or "",
        "asunto": fila.asunto or "", "importancia": fila.importancia or "", "recibido": _iso(fila.recibido_at),
        "para": list(fila.para or []), "cc": list(fila.cc or []), "aTodos": bool(fila.a_todos),
        "adjuntos": fila.adjuntos or "", "como": fila.como or "", "fuentes": list(fila.fuentes or []),
        "decidido": _iso(fila.decidido_at), "resuelto": _iso(fila.resuelto_at), "nota": fila.nota or "",
        "creado": _iso(fila.created_at),
    }


def recuerdo(r: MiniFerRecuerdo) -> dict:
    """Un recuerdo como lo ven ella y la rutina. Pura."""
    return {"id": r.id, "tipo": r.tipo, "texto": r.texto, "origen": r.origen,
            "creado": _iso(r.created_at), "cambiado": _iso(r.updated_at)}


def tipo_de_recuerdo(tipo: Any) -> str:
    """El tipo, si es uno de los de la memoria; si no, «dato». Pura."""
    t = str(tipo or "").strip().lower()
    return t if t in TIPOS_DE_RECUERDO else "dato"


def a_recortar(recuerdos: list[MiniFerRecuerdo], tope: int = MAX_RECUERDOS) -> list[MiniFerRecuerdo]:
    """Con más de `tope`, los que se van: los más viejos que no son correcciones (lo que ella le corrigió se queda
    hasta que lo borre); si con eso no alcanza, las correcciones más viejas. Pura."""
    sobran = len(recuerdos) - tope
    if sobran <= 0:
        return []
    por_fecha = sorted(recuerdos, key=lambda r: (r.updated_at or r.created_at or datetime.min.replace(tzinfo=timezone.utc), r.id or 0))
    otros = [r for r in por_fecha if r.tipo != "correccion"]
    correcciones = [r for r in por_fecha if r.tipo == "correccion"]
    return (otros + correcciones)[:sobran]


# ---------------------------------------------------------------------------
# Con la base
# ---------------------------------------------------------------------------

async def es_duena(db, usuario) -> bool:
    """Si esa persona tiene Mini Fer (con su correo): está en mini_fer_duenas. Una cuenta externa, nunca."""
    uid = getattr(usuario, "id", None)
    if uid is None or db is None or getattr(usuario, "es_externo", False):
        return False
    fila = (await db.execute(select(MiniFerDuena.user_id).where(MiniFerDuena.user_id == uid).limit(1))).first()
    return fila is not None


async def puede_entrar(db, usuario) -> bool:
    """Quién entra a /mini-fer: su dueña, y un admin para probar. Una cuenta externa o la de agente, nunca."""
    if usuario is None or getattr(usuario, "es_externo", False):
        return False
    return es_admin(usuario) or await es_duena(db, usuario)


async def ultima_vuelta(db) -> datetime | None:
    """La última vez que la rutina miró la bandeja (de cualquiera)."""
    return await db.scalar(select(func.max(MiniFerDuena.rutina_vista_at)))


async def recuerdos_de(db, user_id: int) -> list[MiniFerRecuerdo]:
    filas = (await db.execute(
        select(MiniFerRecuerdo).where(MiniFerRecuerdo.user_id == user_id).order_by(MiniFerRecuerdo.id)
    )).scalars().all()
    return list(filas)


async def recordar(db, user_id: int, tipo: Any, texto: Any, origen: str) -> MiniFerRecuerdo:
    """Anota un recuerdo. Si ya estaba (el mismo texto, sin mirar tildes ni mayúsculas), lo actualiza en vez de
    repetirlo; si se pasa de MAX_RECUERDOS, se va lo más viejo (a_recortar). ValueError si está vacío."""
    texto = una_linea(texto, MAX_RECUERDO)
    if not texto:
        raise ValueError("El recuerdo está vacío.")
    tipo = tipo_de_recuerdo(tipo)
    todos = await recuerdos_de(db, user_id)
    clave = normalizar(texto)
    igual = next((r for r in todos if normalizar(r.texto) == clave), None)
    ahora = datetime.now(timezone.utc)
    if igual is not None:
        igual.texto, igual.tipo, igual.updated_at = texto, tipo, ahora
        if origen == "usuaria":
            igual.origen = origen
        await db.flush()
        return igual
    # La fecha va puesta acá (no la de la base): a_recortar la lee enseguida, y en una sesión asíncrona leer un valor
    # que puso la base obliga a ir a buscarlo.
    nuevo = MiniFerRecuerdo(user_id=user_id, tipo=tipo, texto=texto, origen=origen, created_at=ahora)
    db.add(nuevo)
    await db.flush()
    for viejo in a_recortar(todos + [nuevo]):
        if viejo is not nuevo:
            await db.delete(viejo)
    await db.flush()
    return nuevo


async def items_de(db, user_id: int, tipos: tuple[str, ...] = TIPOS, tope: int = MAX_ITEMS) -> list[MiniFerBandeja]:
    """Lo último de su bandeja (como mucho `tope`), en orden de llegada."""
    filas = (await db.execute(
        select(MiniFerBandeja)
        .where(MiniFerBandeja.user_id == user_id, MiniFerBandeja.tipo.in_(tipos))
        .order_by(MiniFerBandeja.id.desc())
        .limit(tope)
    )).scalars().all()
    return list(reversed(filas))


async def limpiar(db, user_id: int | None = None, ahora: datetime | None = None) -> None:
    """Lo viejo se va solo: los resúmenes de correos de más de DIAS_DE_RESUMEN días; la conversación y los
    borradores ya resueltos (mandados, dejados en Outlook o descartados) de más de DIAS_DE_CONVERSACION. Lo que espera
    algo de alguien (un mensaje sin contestar, un borrador propuesto, aprobado o que falló) no se toca. Sin commit."""
    ahora = ahora or datetime.now(timezone.utc)
    de_quien = [MiniFerBandeja.user_id == user_id] if user_id is not None else []
    await db.execute(delete(MiniFerBandeja).where(
        *de_quien, MiniFerBandeja.tipo == RESUMEN,
        MiniFerBandeja.created_at < ahora - timedelta(days=DIAS_DE_RESUMEN)), execution_options=SIN_SINCRONIZAR)
    viejo = ahora - timedelta(days=DIAS_DE_CONVERSACION)
    await db.execute(delete(MiniFerBandeja).where(
        *de_quien, MiniFerBandeja.created_at < viejo,
        (MiniFerBandeja.tipo == RESPUESTA)
        | ((MiniFerBandeja.tipo == MENSAJE) & (MiniFerBandeja.estado == CONTESTADO))
        | ((MiniFerBandeja.tipo == BORRADOR) & MiniFerBandeja.estado.in_((ENVIADO, EN_BORRADORES, DESCARTADO)))),
        execution_options=SIN_SINCRONIZAR)
