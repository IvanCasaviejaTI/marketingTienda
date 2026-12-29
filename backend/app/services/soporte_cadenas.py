"""Valentina (y los demás agentes) como soporte: las cadenas que no contestan.

Ivan (03/12/2026): «si se da cuenta de que tiene algún problema… che, mirá,
conseguí estos productos… tengo un error y no pude extraerlos, así que voy a
comunicarme con el equipo técnico… volver a entrar a ese chat…
todos los agentes de Core Tienda tienen que tener… esa misma finalidad, ser el
soporte usuario, poder brindar la solución».

El camino de una falla:

1. Una búsqueda en vivo (Buscar precios, el chat con Valentina, Don Tino, «Solo
   este producto») ve que una cadena no contestó (live_search.FallaDeCadena) y
   la anota acá: una sola fila abierta por cadena, con quién la vio, qué
   buscaba y desde qué conversación con Valentina.
2. Si a los MINUTOS_PARA_EL_ESCUADRON sigue sin andar, el pedido le llega al
   Escuadrón Lechuza (lo arregla Bruno, en su rutina de soporte del scrapeo):
   el workflow «Pedidos de la plataforma» lee
   GET /api/v1/soporte/cadenas (sin datos de nadie) y deja el pedido técnico en
   el cuaderno (cuaderno/soporte/), el mismo camino que el veredicto de los
   lunes (skill soporte-scrapeo). Lo de afuera (un dominio que no existe más)
   no abre pedido: se explica.
3. La plataforma la vuelve a probar sola cada MINUTOS_ENTRE_PRUEBAS (y apenas
   arranca, que es lo que pasa después de publicar un arreglo). También vale
   que una búsqueda de cualquiera la traiga bien. Cuando anda, se cierra y a
   cada persona que la vio fallar le llega un aviso en la campanita (de parte
   de Bruno) que la lleva de vuelta a su conversación, donde Valentina completa
   lo que faltaba.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models.notificacion import Notificacion
from app.models.soporte import CadenaConFalla, CadenaConFallaPersona, ConversacionDePrecios

log = logging.getLogger(__name__)

ORIGEN = "cadena_arreglada"  # el aviso de la campanita (y su destino)
ABIERTA = "abierta"
ARREGLADA = "arreglada"

# Una falla que se arregla sola en un rato (un timeout suelto) no le llega al
# Escuadrón: la plataforma la vuelve a probar antes.
MINUTOS_PARA_EL_ESCUADRON = 30
MINUTOS_ENTRE_PRUEBAS = 15
SEGUNDOS_ENTRE_VUELTAS = 300
ESPERA_AL_ARRANCAR = 120
# Lo que se muestra en el estado público: las abiertas y las arregladas hace poco.
DIAS_DE_ARREGLADAS = 14

# El chat con Valentina en Precios, solo texto y con tope (Supabase gratis, 500 MB).
TOPE_CONVERSACIONES = 30
TOPE_MENSAJES = 60
LARGO_DEL_MENSAJE = 4000
# Quién dijo cada mensaje guardado: «tina» es el rol de antes de Valentina y
# queda así (hay conversaciones guardadas con él y el front lo lee).
ROL_VALENTINA = "tina"
ROL_PERSONA = "persona"

_URUGUAY = ZoneInfo("America/Montevideo")

NOMBRES = {
    "ElDorado": "El Dorado", "GDU": "Disco, Devoto y Géant",
    "CoverCompany": "Cover Company", "Geant": "Géant",
    "SanRoque": "San Roque", "ElClon": "El Clon",
}


def nombre_de(cadena: str) -> str:
    return NOMBRES.get(cadena, cadena)


def _se_busca(cadena: str) -> bool:
    """Si la plataforma todavía busca en esa cadena. Una que se sacó (cerró)
    puede tener una falla abierta de antes en la base: no se vuelve a probar
    (probar_cadena no la conoce y la anotaría como «no contestó a tiempo») ni le
    llega al Escuadrón, porque no hay nada que arreglar. Lo mismo las que no
    dejan entrar al servidor y se bajan desde la oficina (live_search.DESDE_LA_OFICINA:
    Super en Casa y, desde el 29/12/2026, Electrohogar)."""
    from app.services.scraper.live_search import _CADENAS_TODAS

    return cadena in _CADENAS_TODAS


def _de_afuera() -> frozenset:
    """Los tipos de falla que no arregla el equipo técnico (live_search.DE_AFUERA)."""
    from app.services.scraper.live_search import DE_AFUERA

    return DE_AFUERA


def _motivo(tipo: str) -> str:
    from app.services.scraper.live_search import MOTIVOS

    return MOTIVOS.get(tipo, tipo)


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _hora(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_URUGUAY).strftime("%d/%m a las %H:%M")


def _lista(nombres: list[str]) -> str:
    nombres = [n for n in nombres if n]
    if len(nombres) <= 1:
        return "".join(nombres)
    return ", ".join(nombres[:-1]) + " y " + nombres[-1]


# ── Lo que dice Valentina (sin IA: siempre igual y gratis) ───────────────────

def frase_de_la_busqueda(encontradas: list[str], fallas: dict[str, dict]) -> str:
    """Lo que dice Valentina cuando una búsqueda termina con alguna cadena que
    no contestó. `fallas`: {cadena: FallaDeCadena.como_dict()}. La que no deja
    entrar al servidor lo dice así («Electrohogar no deja entrar al servidor de la
    plataforma»), no «no respondió» (live_search.frase_de_falla)."""
    from app.services.scraper.live_search import frase_de_falla

    partes: list[str] = []
    if encontradas:
        partes.append(f"Te traje lo de {_lista([nombre_de(c) for c in encontradas])}.")
    del_codigo = {c: f for c, f in fallas.items() if not f.get("de_afuera")}
    de_afuera = {c: f for c, f in fallas.items() if f.get("de_afuera")}
    for cadena, falla in del_codigo.items():
        partes.append(f"{frase_de_falla(nombre_de(cadena), falla.get('tipo') or 'error', falla.get('motivo'))}.")
    if del_codigo:
        cuales = _lista([nombre_de(c) for c in del_codigo])
        partes.append(
            f"Ya se lo pasé a Bruno, del Escuadrón, que es quien arregla las cadenas. Cuando {cuales} "
            "vuelva a andar te aviso en la campanita y, si volvés a esta conversación, lo completo acá mismo."
        )
    for cadena, falla in de_afuera.items():
        partes.append(
            f"{nombre_de(cadena)} no está: {falla['motivo']}. Eso no se arregla de nuestro lado; "
            "si vuelve, te aviso."
        )
    return " ".join(partes)


def frase_de_lo_completado(completadas: dict[str, int], siguen: dict[str, "CadenaConFalla | None"]) -> str:
    """Al volver a la conversación: lo que se completó y lo que todavía falta."""
    partes: list[str] = []
    for cadena, cuantos in completadas.items():
        if cuantos:
            partes.append(f"¡{nombre_de(cadena)} ya anda! Sumé {cuantos} producto{'s' if cuantos != 1 else ''} a la lista.")
        else:
            partes.append(f"¡{nombre_de(cadena)} ya anda! Lo busqué y no tiene lo que buscabas.")
    for cadena, falla in siguen.items():
        desde = f" desde el {_hora(falla.desde)}" if falla is not None else ""
        if falla is not None and falla.tipo == "no_existe":
            partes.append(f"{nombre_de(cadena)} sigue caído para todos{desde}; si vuelve, te aviso.")
            continue
        if falla is not None and falla.tipo in _de_afuera():
            partes.append(f"{nombre_de(cadena)} sigue sin estar{desde}: {_motivo(falla.tipo)}. Si vuelve, te aviso.")
            continue
        if falla is not None and falla.tipo == "bloqueo":
            partes.append(f"{nombre_de(cadena)} sigue sin dejar entrar al servidor de la plataforma{desde}. "
                          "Bruno, del Escuadrón, ya lo tiene; te aviso apenas ande.")
            continue
        partes.append(
            f"{nombre_de(cadena)} sigue sin responder{desde}. Bruno, del Escuadrón, ya lo tiene; te aviso apenas ande."
        )
    return " ".join(partes)


# ── Las fallas ───────────────────────────────────────────────────────────────

async def registrar_fallas(db, fallas: dict, *, user_id: int | None, termino: str,
                           conversacion_id: int | None = None) -> None:
    """Anota las cadenas que no contestaron ({cadena: FallaDeCadena}) y a quién
    avisarle. Una sola abierta por cadena (el índice único parcial de la 0098):
    si ya estaba, suma una vez más. No hace commit."""
    if not fallas:
        return
    ahora = _ahora()
    for cadena, falla in fallas.items():
        stmt = pg_insert(CadenaConFalla).values(
            cadena=cadena, tipo=falla.tipo, detalle=(falla.detalle or "")[:300], estado=ABIERTA,
            desde=ahora, ultima=ahora, veces=1, termino_de_prueba=(termino or "")[:200],
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["cadena"], index_where=text("estado = 'abierta'"),
            set_={
                "tipo": stmt.excluded.tipo, "detalle": stmt.excluded.detalle, "ultima": stmt.excluded.ultima,
                "veces": CadenaConFalla.veces + 1, "termino_de_prueba": stmt.excluded.termino_de_prueba,
            },
        ).returning(CadenaConFalla.id)
        falla_id = (await db.execute(stmt)).scalar_one()
        if user_id is None:
            continue
        persona = pg_insert(CadenaConFallaPersona).values(
            falla_id=falla_id, user_id=user_id, termino=(termino or "")[:200],
            conversacion_id=conversacion_id, avisado=False,
        )
        await db.execute(persona.on_conflict_do_update(
            constraint="uq_falla_persona",
            set_={"termino": persona.excluded.termino, "conversacion_id": persona.excluded.conversacion_id,
                  "avisado": False},
        ))


async def abiertas(db, cadenas: list[str] | None = None) -> dict[str, CadenaConFalla]:
    q = select(CadenaConFalla).where(CadenaConFalla.estado == ABIERTA)
    if cadenas is not None:
        if not cadenas:
            return {}
        q = q.where(CadenaConFalla.cadena.in_(cadenas))
    return {f.cadena: f for f in (await db.execute(q)).scalars().all()}


def _mensaje_del_aviso(cadena: str, termino: str) -> str:
    """El aviso de la campanita: lo arregló Bruno, del Escuadrón, y la consulta la completa Valentina."""
    if termino:
        return (f"Bruno, del Escuadrón, arregló {nombre_de(cadena)}: volvé a tu consulta «{termino[:80]}» "
                "y Valentina la completa.")
    return f"Bruno, del Escuadrón, arregló {nombre_de(cadena)}: ya podés volver a buscar ahí."


def destino_del_aviso(origen_ref: str | None) -> str:
    """A dónde lleva el aviso (lo mismo que resolverDestino en Campanita.tsx):
    la conversación, si la hay. `origen_ref` = «<conversacion o vacío>:<cadena>»."""
    conversacion = (origen_ref or "").split(":", 1)[0]
    return f"/precios?conversacion={conversacion}" if conversacion.isdigit() else "/precios"


async def marcar_arreglada(db, falla: CadenaConFalla, ahora: datetime | None = None) -> int:
    """La cierra y les avisa en la campanita a quienes la vieron fallar.
    Devuelve a cuántos. No hace commit."""
    ahora = ahora or _ahora()
    falla.estado = ARREGLADA
    falla.arreglada_at = ahora
    personas = (await db.execute(
        select(CadenaConFallaPersona).where(
            CadenaConFallaPersona.falla_id == falla.id, CadenaConFallaPersona.avisado.is_(False),
        )
    )).scalars().all()
    for p in personas:
        db.add(Notificacion(
            user_id=p.user_id, tipo=ORIGEN, mensaje=_mensaje_del_aviso(falla.cadena, p.termino),
            origen_tipo=ORIGEN, origen_ref=f"{p.conversacion_id or ''}:{falla.cadena}",
            # Solo campanita (avisos_por_mail.SOLO_CAMPANITA).
            mail_pendiente=False,
        ))
        p.avisado = True
    log.info("soporte: %s volvió a andar; aviso a %d persona(s)", falla.cadena, len(personas))
    return len(personas)


async def registrar_las_que_andan(db, cadenas_que_contestaron) -> list[str]:
    """Una búsqueda de cualquiera trajo bien estas cadenas: si alguna estaba
    abierta, se cierra (y se avisa). Devuelve las que se cerraron. No hace commit."""
    cerradas = []
    for cadena, falla in (await abiertas(db, list(cadenas_que_contestaron))).items():
        await marcar_arreglada(db, falla)
        cerradas.append(cadena)
    return cerradas


async def revisar_abiertas(db, probar=None, ahora: datetime | None = None) -> list[str]:
    """Vuelve a probar las abiertas a las que les toca (una cada
    MINUTOS_ENTRE_PRUEBAS) y cierra las que andan. `probar(cadena, termino)` es
    live_search.probar_cadena (se puede cambiar en las pruebas). Hace commit."""
    if probar is None:
        from app.services.scraper.live_search import probar_cadena as probar
    ahora = ahora or _ahora()
    tope = ahora - timedelta(minutes=MINUTOS_ENTRE_PRUEBAS)
    cerradas: list[str] = []
    for cadena, falla in (await abiertas(db)).items():
        if not _se_busca(cadena):
            continue
        ultima = falla.ultima_prueba
        if ultima is not None and ultima.tzinfo is None:
            ultima = ultima.replace(tzinfo=timezone.utc)
        if ultima is not None and ultima > tope:
            continue
        try:
            resultado = await asyncio.wait_for(
                asyncio.to_thread(probar, cadena, falla.termino_de_prueba or None), timeout=60)
        except Exception as exc:  # la prueba misma no terminó: sigue abierta
            resultado = {"anda": False, "tipo": "tiempo", "detalle": str(exc)[:200]}
        falla.ultima_prueba = ahora
        if resultado.get("anda"):
            await marcar_arreglada(db, falla, ahora)
            cerradas.append(cadena)
        else:
            falla.tipo = resultado.get("tipo") or falla.tipo
            falla.detalle = (resultado.get("detalle") or falla.detalle or "")[:300]
        await db.commit()
    return cerradas


async def run_revision_de_cadenas_loop() -> None:
    """Loop perpetuo: arranca con la base ya migrada (main.py). La primera
    vuelta, a los ESPERA_AL_ARRANCAR segundos: así, apenas se publica un
    arreglo, se prueba y se avisa."""
    from app.core.database import AsyncSessionLocal

    await asyncio.sleep(ESPERA_AL_ARRANCAR)
    while True:
        try:
            async with AsyncSessionLocal() as db:
                cerradas = await revisar_abiertas(db)
            if cerradas:
                log.info("soporte: volvieron a andar %s", cerradas)
        except Exception as exc:
            log.error("soporte: error revisando las cadenas — %s", exc, exc_info=True)
        await asyncio.sleep(SEGUNDOS_ENTRE_VUELTAS)


def para_el_escuadron(falla: CadenaConFalla, ahora: datetime | None = None) -> bool:
    """Si ya le toca al Escuadrón: abierta, del código (no de afuera), de una
    cadena que se sigue buscando y con más de MINUTOS_PARA_EL_ESCUADRON sin andar."""
    from app.services.scraper.live_search import DE_AFUERA

    if falla.estado != ABIERTA or falla.tipo in DE_AFUERA or not _se_busca(falla.cadena):
        return False
    desde = falla.desde if falla.desde.tzinfo else falla.desde.replace(tzinfo=timezone.utc)
    return (ahora or _ahora()) - desde >= timedelta(minutes=MINUTOS_PARA_EL_ESCUADRON)


async def estado_publico(db, ahora: datetime | None = None) -> dict:
    """Lo que lee el workflow «Pedidos de la plataforma»: solo la cadena, cómo
    falla y desde cuándo. Nada de personas, búsquedas ni productos (la ruta es
    pública y el cuaderno también)."""
    from app.services.scraper.live_search import MOTIVOS

    ahora = ahora or _ahora()
    filas = (await db.execute(
        select(CadenaConFalla).where(
            (CadenaConFalla.estado == ABIERTA)
            | (CadenaConFalla.arreglada_at >= ahora - timedelta(days=DIAS_DE_ARREGLADAS))
        ).order_by(CadenaConFalla.desde)
    )).scalars().all()

    def iso(dt):
        if dt is None:
            return None
        return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()

    return {
        "generado": iso(ahora),
        "minutos_para_el_escuadron": MINUTOS_PARA_EL_ESCUADRON,
        "cadenas": [
            {
                "cadena": f.cadena, "nombre": nombre_de(f.cadena), "estado": f.estado,
                "tipo": f.tipo, "motivo": MOTIVOS.get(f.tipo, f.tipo), "detalle": f.detalle,
                "de_afuera": f.tipo in _de_afuera(),
                "desde": iso(f.desde), "ultima": iso(f.ultima), "veces": f.veces,
                "ultima_prueba": iso(f.ultima_prueba), "arreglada": iso(f.arreglada_at),
                "para_el_escuadron": para_el_escuadron(f, ahora),
            }
            for f in filas
        ],
    }


# ── El chat con Valentina en Precios ─────────────────────────────────────────

async def conversacion_de(db, user_id: int, conversacion_id: int | None) -> ConversacionDePrecios | None:
    if not conversacion_id:
        return None
    c = await db.get(ConversacionDePrecios, conversacion_id)
    return c if c is not None and c.user_id == user_id else None


async def nueva_conversacion(db, user_id: int, termino: str, cadenas: list[str] | None) -> ConversacionDePrecios:
    """Una conversación nueva; si la persona ya tiene TOPE_CONVERSACIONES, se
    borran las más viejas. Hace flush (para tener el id), no commit."""
    viejas = (await db.execute(
        select(ConversacionDePrecios.id).where(ConversacionDePrecios.user_id == user_id)
        .order_by(ConversacionDePrecios.updated_at.desc(), ConversacionDePrecios.id.desc())
        .offset(TOPE_CONVERSACIONES - 1)
    )).scalars().all()
    if viejas:
        await db.execute(delete(ConversacionDePrecios).where(ConversacionDePrecios.id.in_(viejas)))
    c = ConversacionDePrecios(user_id=user_id, termino=(termino or "")[:200], cadenas=list(cadenas or []),
                              mensajes=[], pendientes=[], updated_at=_ahora())
    db.add(c)
    await db.flush()
    return c


def sumar_mensaje(c: ConversacionDePrecios, rol: str, texto: str) -> None:
    """Suma un mensaje (rol ROL_VALENTINA o ROL_PERSONA), con tope de largo y de cantidad.
    Se reasigna la lista para que SQLAlchemy vea el cambio en la columna JSON."""
    texto = (texto or "").strip()
    if not texto:
        return
    mensajes = list(c.mensajes or []) + [{"rol": rol, "texto": texto[:LARGO_DEL_MENSAJE], "en": _ahora().isoformat()}]
    c.mensajes = mensajes[-TOPE_MENSAJES:]
    c.updated_at = _ahora()


def como_json(c: ConversacionDePrecios, completa: bool = True) -> dict:
    d = {
        "id": c.id, "termino": c.termino, "cadenas": list(c.cadenas or []),
        "pendientes": list(c.pendientes or []),
        "actualizada": (c.updated_at.isoformat() if c.updated_at else None),
    }
    if completa:
        d["mensajes"] = list(c.mensajes or [])
    else:
        ultimo = (c.mensajes or [])[-1:] if c.mensajes else []
        d["ultimo"] = ultimo[0]["texto"][:140] if ultimo else ""
    return d


async def conversaciones_de(db, user_id: int) -> list[ConversacionDePrecios]:
    return list((await db.execute(
        select(ConversacionDePrecios).where(ConversacionDePrecios.user_id == user_id)
        .order_by(ConversacionDePrecios.updated_at.desc(), ConversacionDePrecios.id.desc())
        .limit(TOPE_CONVERSACIONES)
    )).scalars().all())


async def al_terminar_la_busqueda(db, *, user_id: int, termino: str, cadenas: list[str] | None,
                                  encontradas: list[str], contestaron: list[str], fallas: dict,
                                  conversacion_id: int | None, items_por_cadena: dict[str, int]) -> dict:
    """Lo que pasa cuando termina una búsqueda de Buscar precios.

    - Las cadenas que contestaron cierran sus fallas abiertas (y avisan).
    - Si alguna no contestó: se anota, y Valentina lo dice en una conversación
      (la que venía, o una nueva) que queda guardada con lo pendiente.
    - Si se volvió a una conversación con pendientes: lo que ya contestó se
      completa («¡FarmaShop ya anda! Sumé 12 productos») y lo que no, se dice.

    Devuelve {"conversacion_id", "mensaje"} (mensaje: lo que dijo Valentina,
    o None). Hace commit."""
    from app.services.scraper.live_search import FallaDeCadena

    await registrar_las_que_andan(db, contestaron)
    conversacion = await conversacion_de(db, user_id, conversacion_id)
    mensaje = None

    if conversacion is not None and conversacion.pendientes:
        completadas = {c: items_por_cadena.get(c, 0) for c in conversacion.pendientes if c in contestaron}
        if completadas or any(c in fallas for c in conversacion.pendientes):
            siguen_abiertas = await abiertas(db, [c for c in conversacion.pendientes if c not in completadas])
            siguen = {c: siguen_abiertas.get(c) for c in conversacion.pendientes if c not in completadas}
            mensaje = frase_de_lo_completado(completadas, siguen)
            conversacion.pendientes = [c for c in conversacion.pendientes if c not in completadas]

    if fallas:
        if conversacion is None:
            conversacion = await nueva_conversacion(db, user_id, termino, cadenas)
        nuevas = {c: f for c, f in fallas.items() if c not in (conversacion.pendientes or [])}
        if nuevas:
            frase = frase_de_la_busqueda(encontradas, {c: f.como_dict() for c, f in nuevas.items()})
            mensaje = f"{mensaje} {frase}".strip() if mensaje else frase
        conversacion.pendientes = list(dict.fromkeys(list(conversacion.pendientes or []) + list(fallas)))
        await registrar_fallas(
            db, {c: f for c, f in fallas.items() if isinstance(f, FallaDeCadena)},
            user_id=user_id, termino=termino, conversacion_id=conversacion.id,
        )

    if conversacion is not None and mensaje:
        sumar_mensaje(conversacion, ROL_VALENTINA, mensaje)
    await db.commit()
    return {"conversacion_id": conversacion.id if conversacion is not None else None, "mensaje": mensaje}


async def contexto_para_valentina(db, conversacion: ConversacionDePrecios | None) -> str:
    """Para Valentina, en su chat: qué quedó pendiente en esta conversación y cómo
    está cada cadena ahora. Vacío si no hay nada pendiente."""
    if conversacion is None or not conversacion.pendientes:
        return ""
    abiertas_ahora = await abiertas(db, list(conversacion.pendientes))
    lineas = []
    for c in conversacion.pendientes:
        f = abiertas_ahora.get(c)
        if f is None:
            lineas.append(f"- {nombre_de(c)}: ya anda de nuevo. Para completarla hay que volver a buscar "
                          "(la pantalla lo hace sola al volver a esta conversación).")
        elif f.tipo == "no_existe":
            lineas.append(f"- {nombre_de(c)}: su página no existe desde el {_hora(f.desde)}; es de afuera, "
                          "no lo arregla Bruno (el del Escuadrón que arregla las cadenas).")
        elif f.tipo in _de_afuera():
            lineas.append(f"- {nombre_de(c)}: {_motivo(f.tipo)} (desde el {_hora(f.desde)}); es de afuera, "
                          "no lo arregla Bruno (el del Escuadrón que arregla las cadenas).")
        elif f.tipo == "bloqueo":
            lineas.append(f"- {nombre_de(c)}: {_motivo(f.tipo)} desde el {_hora(f.desde)} (no es que no "
                          "tenga el producto); Bruno, del Escuadrón, ya lo tiene anotado y la plataforma avisa "
                          "en la campanita cuando ande.")
        else:
            lineas.append(f"- {nombre_de(c)}: sigue sin responder desde el {_hora(f.desde)}; Bruno, del "
                          "Escuadrón, ya lo tiene anotado y la plataforma avisa en la campanita cuando ande.")
    return "Cadenas que no contestaron en esta búsqueda:\n" + "\n".join(lineas)


__all__ = [
    "ORIGEN", "registrar_fallas", "registrar_las_que_andan", "revisar_abiertas", "run_revision_de_cadenas_loop",
    "estado_publico", "al_terminar_la_busqueda", "conversacion_de", "nueva_conversacion", "sumar_mensaje",
    "como_json", "conversaciones_de", "contexto_para_valentina", "frase_de_la_busqueda", "destino_del_aviso",
    "nombre_de", "ROL_VALENTINA", "ROL_PERSONA",
]
