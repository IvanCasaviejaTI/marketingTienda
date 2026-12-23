"""La pizarra de la oficina del Escuadrón (Ivan, 15/12/2026): lo que nos
pidieron y el plan grande. Ver app/models/pizarra_escuadron.py.

La escriben los agentes (Valentina anota lo que le piden por mail) y los
admins; la ve todo el que entra a la oficina. Quién pidió cada cosa, solo el
equipo de Tienda (escuadron_archivo.ve_correos).

Quién le puede pedir cambios al Escuadrón (0119): el superadmin, un admin o
quien tiene `escuadron.pedir` (puede_pedir_cambios). Desde el 21/12/2026 el
permiso alcanza solo: quien pidió ve y aprueba su plan en «Tus pedidos»
(/escuadron sin la oficina: solo los suyos, leer(..., solo_de=) y
leer_abierta(..., solo_de=)). La oficina muestra la lista
(quienes_pueden_pedir).

Lo terminado va a la biblioteca (Ivan, 21/12/2026: «todas las tareas
completadas deberían estar archivadas en la biblioteca, deberían desaparecer
de la pizarra, porque ocupan espacio al pedo»): la pantalla lee solo lo
abierto (leer_abierta) y la biblioteca, lo terminado (terminados). `leer`
sigue trayendo todo: lo usan las rutinas (pedidos.py) y el publicador.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from types import SimpleNamespace

from sqlalchemy import and_, case, func, not_, or_, select

from app.core.config import settings
from app.core.externos import es_externo
from app.models.pizarra_escuadron import DECISIONES, ESTADOS, LADOS, PizarraEscuadron

MAX_TITULO = 200
MAX_DETALLE = 2000
MAX_QUIEN = 120
# Primero lo que está en curso, después lo anotado y al final lo hecho.
_ORDEN_ESTADO = case((PizarraEscuadron.estado.in_(("plan_listo", "aprobado", "en_curso", "para_ivan")), 0),
                     (PizarraEscuadron.estado == "anotado", 1), else_=2)


def es_admin(usuario) -> bool:
    """Un admin (o el superadmin): aprueba cualquier plan, engancha cualquier mail a un pedido y pide cambios
    (como quien tiene escuadron.pedir: puede_pedir_cambios). Pura."""
    return bool(getattr(usuario, "is_superuser", False)) or "platform.admin" in (getattr(usuario, "permissions", None) or [])


# Pedirle cambios al Escuadrón (0119): el permiso que da Ivan (o un admin) en Administración. Alcanza solo (Ivan,
# 21/12/2026: «cualquier usuario que tenga el permiso habilitado para poder pedir cambios dentro de la
# plataforma»): sin la oficina, quien pidió ve y aprueba su plan en «Tus pedidos» (GET /escuadron/pizarra y POST
# /escuadron/pizarra/{id}/respuesta, solo los suyos).
PERMISO_PEDIR = "escuadron.pedir"


def puede_pedir_cambios(usuario) -> bool:
    """Quién le puede pedir cambios al Escuadrón, en cualquier chat de un agente (el de cada herramienta o el de la
    oficina) o por mail: el superadmin, un admin o quien tiene escuadron.pedir (Ivan, 20/12/2026: «Ahora es Emi, o
    Carolina, o Lucía, o Santiago los que hablan con el team; mañana serán otras personas»; hasta ese día, solo un
    admin). Es la única regla: la usan los chats (agentes.puede_pedir_cambios), lo que llega por mail y la lista de
    la oficina. El permiso alcanza solo (Ivan, 21/12/2026): quien pidió ve y aprueba su plan en «Tus pedidos», sin
    la oficina (antes hacía falta también escuadron.oficina, porque el plan solo se veía ahí). Una cuenta externa
    nunca; una automática (clave fija, como la de agente de las rutinas) no pide por el permiso aunque se lo
    tilden. Pura."""
    if usuario is None or es_externo(usuario):
        return False
    if es_admin(usuario):
        return True
    permisos = getattr(usuario, "permissions", None) or []
    return PERMISO_PEDIR in permisos and not getattr(usuario, "clave_fija", False)


def puede_sumar_a_quien_pide(usuario) -> bool:
    """Si esa persona puede habilitar a otra en Administración: el superadmin, o quien entra al panel, gestiona
    usuarios (platform.admin y platform.users.manage) y tiene el permiso de pedir (nadie da un permiso que no
    tiene). Pura."""
    if usuario is None or es_externo(usuario):
        return False
    if getattr(usuario, "is_superuser", False):
        return True
    return ({"platform.admin", "platform.users.manage", PERMISO_PEDIR}
            <= set(getattr(usuario, "permissions", None) or []))


def puede_responder(fila: PizarraEscuadron, usuario) -> bool:
    """Si esa persona puede aprobar (o pedir cambios a) el plan: quien lo pidió o un admin, y solo
    con el plan listo. Una propuesta del Escuadrón («El plan», lado plan) la decide solo Ivan (22/12/2026: «quiero un
    equipo proactivo»): el equipo la deja en plan_listo con `pedidos.py iniciativa-a-ivan` y él toca «Me parece bien»
    o «Quiero cambiar algo», sin que se publique nada. Pura."""
    if fila.estado != "plan_listo" or usuario is None:
        return False
    if getattr(fila, "lado", "pedido") == "plan":
        return es_quien_publica(usuario)
    return fila.pedido_por_id == getattr(usuario, "id", None) or es_admin(usuario)


def es_cuenta_de_agente(usuario) -> bool:
    """La cuenta de agente de las rutinas (0118): clave fija (solo la pone el superadmin), escuadron.contar y
    ni admin ni superadmin. Las rutas de lo que llega por mail son solo para ella: actúan a nombre de quien
    escribió, y eso solo lo puede hacer quien leyó el mail verificado (revisión del 20/12/2026: dos cuentas
    de personas admin también tienen escuadron.contar). Pura."""
    return (usuario is not None and bool(getattr(usuario, "clave_fija", False))
            and "escuadron.contar" in (getattr(usuario, "permissions", None) or [])
            and not es_admin(usuario))


def es_quien_publica(usuario) -> bool:
    """Si es Ivan, el único que decide qué se publica (settings.QUIEN_PUBLICA_ID, y superadmin). Pura."""
    return (usuario is not None and bool(getattr(usuario, "is_superuser", False))
            and getattr(usuario, "id", None) == settings.QUIEN_PUBLICA_ID)


def puede_decidir(fila: PizarraEscuadron, usuario) -> bool:
    """Si esa persona puede decidir A PRUEBAS / A PRODUCCIÓN / NO: solo Ivan, y solo con el cambio
    hecho (para_ivan, con su PR). Mientras el Escuadrón no lo hizo, puede cambiar de idea. Pura."""
    return fila.estado == "para_ivan" and bool(getattr(fila, "pr", "") or "") and es_quien_publica(usuario)


def nombre_del_agente(clave: str | None) -> str | None:
    """El nombre de verdad de un agente del Escuadrón, con su tilde («Tomás», «Lucía», «Sofía»), el de
    escuadron.POR_CLAVE (la revisión del 21/12/2026: con `clave.capitalize()` salía «Tomas»). Una clave que no es de
    los ocho, con mayúscula; sin clave, None. Pura."""
    if not clave:
        return None
    from app.services.escuadron import POR_CLAVE  # noqa: PLC0415 (escuadron ya importa este módulo adentro)
    integrante = POR_CLAVE.get(clave)
    return integrante.nombre if integrante is not None else clave[:1].upper() + clave[1:]


def _iso(valor) -> str | None:
    return valor.isoformat() if isinstance(valor, datetime) else None


def como_json(fila: PizarraEscuadron, ve_nombres: bool, usuario=None) -> dict:
    return {
        "id": fila.id, "lado": fila.lado, "titulo": fila.titulo, "detalle": fila.detalle or "",
        "estado": fila.estado, "quien": (fila.quien or None) if ve_nombres else None,
        "creado": fila.creado_at.isoformat() if fila.creado_at else None,
        "actualizado": fila.actualizado_at.isoformat() if fila.actualizado_at else None,
        # Los pedidos de cambios (0116). Con el nombre del agente, para que la tarjeta diga «Tomás» y no «Tomas».
        "agente": getattr(fila, "agente", None), "agente_nombre": nombre_del_agente(getattr(fila, "agente", None)),
        "pantalla": getattr(fila, "pantalla", None),
        "plan": getattr(fila, "plan", "") or "", "pr": getattr(fila, "pr", "") or "",
        "respuesta": getattr(fila, "respuesta", "") or "",
        "es_pedido_de_cambio": getattr(fila, "pedido_por_id", None) is not None,
        "puede_responder": puede_responder(fila, usuario),
        # Si lo pidió quien mira (22/12/2026): su plan va en «Te toca a vos»; el de otro, un admin lo puede aprobar en
        # su lugar, pero espera a quien lo pidió (plan → OK de quien lo pidió → construir → Ivan decide).
        # Una propuesta del Escuadrón que espera a Ivan es suya (va en su «Te toca a vos», con los botones).
        "es_tuyo": ((usuario is not None and getattr(fila, "pedido_por_id", None) is not None
                     and fila.pedido_por_id == getattr(usuario, "id", None))
                    or (getattr(fila, "lado", "pedido") == "plan" and puede_responder(fila, usuario))),
        # Si el plan lo aprobó Ivan (QUIEN_PUBLICA_ID) y no otra cuenta: lo que `pedidos.py iniciativas` lee como su
        # «dale» a una propuesta del Escuadrón.
        "aprobado_por_ivan": (getattr(fila, "aprobado_por_id", None) is not None
                              and fila.aprobado_por_id == settings.QUIEN_PUBLICA_ID),
        # Una iniciativa del Escuadrón (la anota `pedidos.py iniciativa-nueva`, «<Nombre>, del Escuadrón»), no lo que
        # Claude e Ivan tienen en «El plan». Sin nombres: lo ve también quien no ve quién pidió cada cosa.
        "iniciativa_del_escuadron": es_iniciativa_del_escuadron(fila),
        # La decisión de Ivan (0117): pendiente hasta que el Escuadrón la hace.
        "decision": getattr(fila, "decision", None),
        "decision_at": fila.decision_at.isoformat() if getattr(fila, "decision_at", None) else None,
        # Por mail (0125): cuándo llegó a la pizarra (la espera se cuenta desde acá) y hasta dónde vio Ivan el PR (el
        # publicador no publica lo que llegó después). Del botón, llegó al decidir y el corte va vacío.
        "decision_llego": _iso(getattr(fila, "decision_llego_at", None)),
        "decision_corte": _iso(getattr(fila, "decision_corte_at", None)),
        "decision_pendiente": bool(getattr(fila, "decision", None)) and getattr(fila, "decision_hecha_at", None) is None,
        "decision_nota": getattr(fila, "decision_nota", "") or "",
        "puede_decidir": puede_decidir(fila, usuario),
        # Los pedidos que llegan por mail (0118): de qué mail salieron y a qué casilla llegaron, para que la
        # rutina mande el plan en ese hilo. Las casillas de recepción son privadas: solo para el equipo y la
        # cuenta de agente (un local de Redexpres con la oficina no las ve).
        "llego_por_correo": bool(getattr(fila, "correo_id", None)),
        "correo_id": getattr(fila, "correo_id", None) if (ve_nombres or es_cuenta_de_agente(usuario)) else None,
        "correo_casilla": (getattr(fila, "correo_casilla", None)
                           if (ve_nombres or es_cuenta_de_agente(usuario)) else None),
    }


def _solo_los_de(solo_de: int | None) -> list:
    """Los filtros de «Tus pedidos»: solo los pedidos de cambio de esa persona. Sin nadie (None), ninguno."""
    if solo_de is None:
        return []
    return [PizarraEscuadron.pedido_por_id == solo_de, PizarraEscuadron.lado == "pedido"]


async def leer(db, ve_nombres: bool, usuario=None, solo_de: int | None = None) -> dict:
    """Toda la pizarra, lo terminado también: así la leen las rutinas (pedidos.py) y el publicador. La pantalla
    usa leer_abierta. Con `solo_de`, solo los pedidos de cambio de esa persona («Tus pedidos»: quien pidió y no
    entra a la oficina ve y aprueba su plan sin ver los de los demás; el plan grande, vacío)."""
    filas = (await db.execute(
        select(PizarraEscuadron).where(*_solo_los_de(solo_de))
        .order_by(_ORDEN_ESTADO, PizarraEscuadron.orden, PizarraEscuadron.id)
    )).scalars().all()
    return {lado: [como_json(f, ve_nombres, usuario) for f in filas if f.lado == lado] for lado in LADOS}


# ---------------------------------------------------------------------------
# Lo terminado, a la biblioteca (Ivan, 21/12/2026)
# ---------------------------------------------------------------------------

TERMINADOS = ("hecho", "descartado")
POR_PAGINA_TERMINADOS = 20
# Las últimas que terminaron, para que la pantalla diga «Publicado: pasó a la biblioteca» cuando se va una tarjeta.
RECIEN_TERMINADOS = 5
_ESCAPE = "!"
# El id de la pizarra es un integer de Postgres: un número más grande (un link mal copiado,
# /escuadron?pedido=3000000000) no se busca. La base lo rechazaba y se caía la lista entera (revisión del 21/12/2026).
MAX_ID = 2_147_483_647


def esta_abierta(fila) -> bool:
    """Si va en la pizarra: lo que no terminó y, aunque esté terminado, lo que tiene una decisión de Ivan sin hacer
    («Publicando…»: se ve hasta que el publicador la marca). Lo demás va a la biblioteca. Pura."""
    pendiente = bool(getattr(fila, "decision", None)) and getattr(fila, "decision_hecha_at", None) is None
    return fila.estado not in TERMINADOS or pendiente


def _terminada():
    """Lo contrario de esta_abierta, en SQL (sin nulos en el medio: se puede negar)."""
    P = PizarraEscuadron
    return and_(P.estado.in_(TERMINADOS),
                or_(P.decision.is_(None), P.decision == "", P.decision_hecha_at.is_not(None)))


async def leer_abierta(db, ve_nombres: bool, usuario=None, solo_de: int | None = None) -> dict:
    """La pizarra de la pantalla: solo lo abierto (esta_abierta), cuántas cosas terminadas hay en la biblioteca y
    las últimas que terminaron, con cómo terminaron (hecho o descartado). Con `solo_de`, todo eso solo de los
    pedidos de esa persona («Tus pedidos»: sin la oficina no ve los de los demás)."""
    P = PizarraEscuadron
    suyos = _solo_los_de(solo_de)
    filas = (await db.execute(
        select(P).where(not_(_terminada()), *suyos).order_by(_ORDEN_ESTADO, P.orden, P.id)
    )).scalars().all()
    total = int(await db.scalar(select(func.count(P.id)).where(_terminada(), *suyos)) or 0)
    recien = (await db.execute(
        select(P.id, P.estado).where(_terminada(), *suyos).order_by(P.actualizado_at.desc(), P.id.desc())
        .limit(RECIEN_TERMINADOS)
    )).all()
    return {
        **{lado: [como_json(f, ve_nombres, usuario) for f in filas if f.lado == lado] for lado in LADOS},
        "terminados": total,
        "recien_terminados": [{"id": i, "estado": e} for i, e in recien],
    }


def _como_terminado(fila: PizarraEscuadron, ve_nombres: bool, usuario=None) -> dict:
    # Cuándo terminó: la última vez que cambió (después de terminar, nada lo vuelve a tocar).
    return {**como_json(fila, ve_nombres, usuario),
            "terminado": fila.actualizado_at.isoformat() if fila.actualizado_at else None}


async def terminados(db, ve_nombres: bool, usuario=None, *, pagina: int = 1, q: str = "",
                     resaltar: int | None = None) -> dict:
    """Lo terminado de la pizarra, para la biblioteca: del más reciente al más viejo, de a POR_PAGINA_TERMINADOS
    (`q` busca en el título, el detalle y el plan). Con `resaltar` (el pedido del aviso de la campanita, ya
    terminado), ese pedido aparte, esté en la página que esté; None si no existe (o no puede existir: más que
    MAX_ID) o sigue abierto."""
    P = PizarraEscuadron
    filtros = [_terminada()]
    q = " ".join((q or "").split())
    if q:
        patron = "%" + q.replace(_ESCAPE, _ESCAPE * 2).replace("%", _ESCAPE + "%").replace("_", _ESCAPE + "_") + "%"
        filtros.append(or_(P.titulo.ilike(patron, escape=_ESCAPE), P.detalle.ilike(patron, escape=_ESCAPE),
                           P.plan.ilike(patron, escape=_ESCAPE)))
    pagina = max(1, int(pagina))
    total = int(await db.scalar(select(func.count(P.id)).where(*filtros)) or 0)
    filas = (await db.execute(
        select(P).where(*filtros).order_by(P.actualizado_at.desc(), P.id.desc())
        .offset((pagina - 1) * POR_PAGINA_TERMINADOS).limit(POR_PAGINA_TERMINADOS)
    )).scalars().all()
    resaltado = None
    if resaltar and 0 < resaltar <= MAX_ID:
        fila = await db.get(P, resaltar)
        if fila is not None and not esta_abierta(fila):
            resaltado = _como_terminado(fila, ve_nombres, usuario)
    return {
        "items": [_como_terminado(f, ve_nombres, usuario) for f in filas],
        "total": total, "pagina": pagina, "por_pagina": POR_PAGINA_TERMINADOS, "resaltado": resaltado,
    }


def _texto(valor: str | None, tope: int) -> str:
    return " ".join(str(valor or "").split())[:tope] if tope <= MAX_TITULO else str(valor or "").strip()[:tope]


async def anotar(db, lado: str, titulo: str, detalle: str = "", quien: str | None = None,
                 estado: str = "anotado") -> PizarraEscuadron:
    if lado not in LADOS or estado not in ESTADOS:
        raise ValueError("lado es pedido o plan; estado, anotado, en_curso o hecho")
    titulo = _texto(titulo, MAX_TITULO)
    if not titulo:
        raise ValueError("falta el título")
    ultimo = (await db.execute(select(PizarraEscuadron.orden).where(PizarraEscuadron.lado == lado)
                               .order_by(PizarraEscuadron.orden.desc()).limit(1))).scalar()
    fila = PizarraEscuadron(lado=lado, titulo=titulo, detalle=_texto(detalle, MAX_DETALLE),
                            quien=_texto(quien, MAX_QUIEN) or None, estado=estado, orden=(ultimo or 0) + 1,
                            en_curso_at=datetime.now(timezone.utc) if estado == "en_curso" else None)
    db.add(fila)
    await db.flush()
    await db.refresh(fila)
    return fila


class DecisionCambiada(Exception):
    """Lo que el Escuadrón cuenta es de una decisión de Ivan que ya no es la vigente (la cambió con «Cambiar mi
    decisión» mientras se hacía, o ya estaba contada): no se marca nada (la ruta responde 409)."""


DECISION_CAMBIADA = ("Ivan cambió la decisión mientras se hacía (o ya estaba contada): no se marca nada. La que vale "
                     "es la nueva, y se hace en la vuelta siguiente.")


def _momento(valor) -> datetime | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, str):
        try:
            valor = datetime.fromisoformat(valor.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return valor if valor.tzinfo is not None else valor.replace(tzinfo=timezone.utc)


def es_la_decision_vigente(fila: PizarraEscuadron, decision_at) -> bool:
    """Si la decisión que hizo el Escuadrón (su `decision_at`, el que leyó en la pizarra) es la que vale ahora y
    sigue sin hacerse. Pura."""
    vista, vigente = _momento(decision_at), _momento(getattr(fila, "decision_at", None))
    return (bool(getattr(fila, "decision", None)) and getattr(fila, "decision_hecha_at", None) is None
            and vista is not None and vigente is not None and abs((vista - vigente).total_seconds()) < 0.001)


SIN_EFECTO = ("Tu decisión «{d}» quedó sin efecto: el cambio ya no es el que viste (otro PR, o volvió a "
              "construirse). Miralo y decidí de nuevo.")
# La nota de una decisión que llegó por mail («Ivan, por mail (22/12 10:05)», decision_por_correo.py).
PREFIJO_POR_MAIL = "Ivan, por mail"


def con_el_origen(nota: str, nota_de_antes: str) -> str:
    """La nota de lo que pasó con la decisión y, si la decisión vino por mail, de dónde vino: «Publicado: ya está en
    la plataforma. · Ivan, por mail (22/12 10:05)». Así se ve en la tarjeta, la biblioteca y la campanita (la
    revisión del 22/12/2026: la nota del mail se pisaba con la del publicador y no se veía nunca). Pura."""
    nota, antes = (nota or "").strip(), (nota_de_antes or "").strip()
    if not antes.startswith(PREFIJO_POR_MAIL) or antes in nota:
        return nota[:MAX_NOTA]
    sufijo = f" · {antes}"[:MAX_NOTA // 2]
    return nota[:MAX_NOTA - len(sufijo)].rstrip() + sufijo


def _sin_decision(fila) -> None:
    fila.decision = None
    fila.decision_at = None
    fila.decision_hecha_at = None
    fila.decision_llego_at = None
    fila.decision_corte_at = None


async def _con_candado(db, fila_id: int) -> PizarraEscuadron | None:
    """La tarjeta, trabada hasta el commit (FOR UPDATE) y leída de nuevo: el botón de Ivan, el publicador (cuando
    cuenta qué pasó) y la decisión por mail la tocan de a uno. Sin esto, un mail podía pisar con su hora vieja el
    botón que Ivan tocó en el mismo momento, o quedar como «hecha» sin haberse hecho (la revisión del 22/12/2026)."""
    return await db.get(PizarraEscuadron, fila_id, with_for_update=True, populate_existing=True)


# Lo que queda en el AuditLog cuando una tarjeta pasa a otro PR (el link de antes, en resource_id): un mail de Ivan
# sobre el PR de antes no se aplica (decidir_por_correo), igual que el botón (la decisión queda SIN_EFECTO).
PR_REEMPLAZADO = "escuadron.pizarra.pr_reemplazado"


def pr_canonico(url: str | None) -> str:
    """El link de un PR como se guarda en el AuditLog: «https://github.com/<repo>/pull/<n>», en minúsculas y sin
    «/files» ni nada atrás. Si no es el link de un PR, el texto tal cual (en minúsculas). Pura."""
    m = _URL_DEL_PR.match((url or "").strip())
    if not m:
        return (url or "").strip().lower()
    return f"https://github.com/{m.group(1)}/pull/{int(m.group(2))}".lower()


class SoloIvan(PermissionError):
    """Lo que el Escuadrón le propone a Ivan («El plan») lo decide solo él, con sus botones (responder_plan)."""


SOLO_IVAN_APRUEBA = ("Lo que el Escuadrón le propone a Ivan lo aprueba solo él, con «Me parece bien» en su «Te toca a "
                     "vos»: «aprobado» no se pone a mano, y una iniciativa nunca pasa a «para_ivan» (sus botones de "
                     "publicar no los mira el publicador).")
SOLO_IVAN_DECIDE = ("Esa propuesta espera a Ivan: hasta que la decida, el Escuadrón solo la puede retirar (anotado o "
                    "descartado), no empezarla ni darla por hecha.")


def es_iniciativa_del_escuadron(fila) -> bool:
    """Una iniciativa del Escuadrón en «El plan» (la anota `pedidos.py iniciativa-nueva`, «<Nombre>, del Escuadrón»),
    no lo que Claude e Ivan tienen ahí (las etapas de los proyectos, que sí pasan a «para_ivan» con su PR). Pura."""
    return (getattr(fila, "lado", "pedido") == "plan"
            and str(getattr(fila, "quien", "") or "").endswith(", del Escuadrón"))


def cambio_de_una_iniciativa(fila, estado: str | None) -> str | None:
    """Por qué el Escuadrón no puede poner ese estado en una de sus iniciativas de «El plan» (None si puede). Pura.

    La revisión del 22/12/2026: el freno «lo que proponemos lo decide solo Ivan» estaba solo en el botón, y con la
    cuenta de agente un PATCH dejaba una propuesta «aprobado» (y `iniciativas` lo leía como el «dale» de Ivan) o
    «para_ivan» (con botones de publicar que nadie hace). Lo de Claude e Ivan en «El plan» (los proyectos, 0128) se
    mueve como siempre: sus tarjetas pasan a en curso y a «para_ivan» con su PR."""
    if not es_iniciativa_del_escuadron(fila) or estado is None or estado == fila.estado:
        return None
    if estado in ("aprobado", "para_ivan"):
        return SOLO_IVAN_APRUEBA
    if fila.estado == "plan_listo" and estado not in ("anotado", "descartado"):
        return SOLO_IVAN_DECIDE
    return None


async def cambiar(db, fila_id: int, **campos) -> PizarraEscuadron | None:
    fila = await _con_candado(db, fila_id)
    if fila is None:
        return None
    if (motivo := cambio_de_una_iniciativa(fila, campos.get("estado"))) is not None:
        raise SoloIvan(motivo)
    antes = fila.estado
    # Lo que decía la nota antes: si la decisión vino por mail («Ivan, por mail (…)»), lo que pasó lo sigue diciendo.
    nota_de_antes = getattr(fila, "decision_nota", "") or ""
    # El Escuadrón cuenta qué pasó con la decisión de Ivan (0117): «hecha» (y el estado que sigue)
    # o «no_se_pudo» (la decisión se borra: los botones vuelven, con el porqué en la nota).
    resultado = campos.get("decision_resultado")
    if resultado is not None:
        if resultado not in ("hecha", "no_se_pudo"):
            raise ValueError("el resultado de la decisión es hecha o no_se_pudo")
        # Con la decisión que hizo (el publicador la manda siempre): si Ivan la cambió en el medio, no se marca la
        # nueva como hecha sin haberla hecho (la revisión del 21/12/2026).
        if campos.get("decision_at") is not None and not es_la_decision_vigente(fila, campos["decision_at"]):
            raise DecisionCambiada(DECISION_CAMBIADA)
        if not getattr(fila, "decision", None):
            raise ValueError("ese pedido no tiene una decisión de Ivan para hacer")
        fila.decision_nota = con_el_origen(str(campos.get("decision_nota") or ""), nota_de_antes)
        if resultado == "hecha":
            fila.decision_hecha_at = datetime.now(timezone.utc)
        else:
            _sin_decision(fila)
    if campos.get("estado") is not None and campos["estado"] not in ESTADOS:
        raise ValueError("ese estado no existe en la pizarra")
    pr = str(campos["pr"]).strip()[:300] if campos.get("pr") is not None else None
    if pr and not pr.startswith("https://github.com/"):
        raise ValueError("el PR es un link de GitHub")
    # Una decisión de Ivan sin hacer es sobre el cambio que vio: si la tarjeta pasa a otro PR o sale de «para_ivan»
    # (vuelve a construirse), queda sin efecto. Si no, el publicador haría lo que Ivan decidió sobre otra cosa.
    pendiente = bool(getattr(fila, "decision", None)) and getattr(fila, "decision_hecha_at", None) is None
    otro_pr = pr is not None and pr != (getattr(fila, "pr", "") or "")
    sale = campos.get("estado") is not None and campos["estado"] != "para_ivan" and fila.estado == "para_ivan"
    sin_efecto = None
    if pendiente and (otro_pr or sale):
        sin_efecto = SIN_EFECTO.format(d=DICHO.get(fila.decision, fila.decision))
        _sin_decision(fila)
        fila.decision_nota = con_el_origen(sin_efecto, nota_de_antes)
    if campos.get("estado") is not None:
        fila.estado = campos["estado"]
        if fila.estado == "en_curso" and getattr(fila, "en_curso_at", None) is None:
            # El inicio real de su etapa en el cronograma (0127): la primera vez que se empieza a construir.
            fila.en_curso_at = datetime.now(timezone.utc)
    if campos.get("plan") is not None:
        fila.plan = str(campos["plan"]).strip()[:MAX_PLAN]
    if otro_pr and (getattr(fila, "pr", "") or "").strip():
        # El PR de antes queda anotado: un mail de Ivan sobre ese PR ya no decide nada (decidir_por_correo).
        from app.models.audit_log import AuditLog  # noqa: PLC0415
        db.add(AuditLog(user_id=None, action=PR_REEMPLAZADO, resource="pizarra",
                        resource_id=pr_canonico(fila.pr)[:255], details={"fila": fila.id, "nuevo": pr}))
    if pr is not None:
        fila.pr = pr
    if campos.get("titulo") is not None:
        titulo = _texto(campos["titulo"], MAX_TITULO)
        if not titulo:
            raise ValueError("falta el título")
        fila.titulo = titulo
    if campos.get("detalle") is not None:
        fila.detalle = _texto(campos["detalle"], MAX_DETALLE)
    if campos.get("quien") is not None:
        fila.quien = _texto(campos["quien"], MAX_QUIEN) or None
    await db.flush()
    await db.refresh(fila)
    if fila.estado != antes:
        # El cronograma de proyectos (0126): la etapa enganchada con esta tarjeta se mueve sola. En un savepoint: si
        # falla, la pizarra y el publicador siguen igual.
        from app.services import escuadron_proyectos  # noqa: PLC0415 (escuadron_proyectos importa este módulo)
        await escuadron_proyectos.al_cambiar_la_tarjeta(db, fila, antes)
    if fila.estado != antes and fila.pedido_por_id:
        # Si lo hizo por una decisión de Ivan, a él le llega la nota (abajo), no el paso.
        await _avisar_a_quien_pidio(db, fila, salvo=fila.decision_por_id if resultado is not None else None)
    if (resultado is not None or sin_efecto) and fila.decision_por_id:
        # A Ivan le llega a la campanita qué pasó con lo que decidió (o que quedó sin efecto).
        db.add(_aviso(fila.decision_por_id, f"«{fila.titulo}»: {fila.decision_nota or 'listo.'}", fila.id))
        await db.flush()
    return fila


# ---------------------------------------------------------------------------
# Los pedidos de cambios (0116): alguien que puede pedir cambios (un admin o quien tiene escuadron.pedir,
# 0119) le pide algo a un agente en cualquiera de sus chats (el de cada herramienta o el de la oficina)
# ---------------------------------------------------------------------------

MAX_PLAN = 6000
MAX_RESPUESTA = 1000
MAX_NOTA = 300
AVISO = "pedido_escuadron"

# Lo que le llega a quien lo pidió (la campanita, y el mail si lo tiene prendido) en cada paso.
_PASOS = {
    # Lleva a /escuadron?pedido=N: la pizarra, o «Tus pedidos» a quien no entra a la oficina.
    "plan_listo": "El Escuadrón armó el plan de tu pedido «{t}»: miralo (tocando este aviso) y decí si te parece bien.",
    "en_curso": "El Escuadrón está construyendo tu pedido «{t}».",
    "para_ivan": "Tu pedido «{t}» está hecho: ahora Ivan lo revisa y decide si va a pruebas o a producción.",
    "hecho": "Tu pedido «{t}» ya está publicado.",
    "descartado": "Tu pedido «{t}» quedó descartado. Si querés, hablalo con Ivan.",
}


def _aviso(user_id: int, mensaje: str, fila_id: int):
    from app.models.notificacion import Notificacion
    return Notificacion(user_id=user_id, tipo=AVISO, mensaje=mensaje[:1000], origen_tipo=AVISO, origen_ref=str(fila_id))


# A Ivan, cuando un pedido hecho espera su decisión (0117).
PARA_DECIDIR = ("«{t}» está hecho y espera tu decisión: en la pizarra de la oficina, A pruebas, A producción "
                "o No.")


async def _avisar_a_quien_pidio(db, fila: PizarraEscuadron, salvo: int | None = None) -> None:
    from app.models.user import User
    texto = _PASOS.get(fila.estado)
    ivan = settings.QUIEN_PUBLICA_ID
    if (texto and fila.pedido_por_id and fila.pedido_por_id != salvo
            and not (fila.estado == "para_ivan" and fila.pedido_por_id == ivan)):
        db.add(_aviso(fila.pedido_por_id, texto.format(t=fila.titulo), fila.id))
    if fila.estado == "para_ivan" and await db.get(User, ivan) is not None:
        db.add(_aviso(ivan, PARA_DECIDIR.format(t=fila.titulo), fila.id))
    await db.flush()


async def _avisar_a_los_superadmin(db, mensaje: str, fila_id: int, salvo: int | None = None) -> None:
    from app.models.user import User
    ids = (await db.execute(select(User.id).where(User.is_superuser.is_(True), User.is_active.is_(True)))).scalars().all()
    for uid in ids:
        if uid != salvo:
            db.add(_aviso(uid, mensaje, fila_id))
    await db.flush()


# Lo que se le contesta a quien no puede pedir cambios (en el chat, lo lee el agente y se lo dice con palabras).
NO_PUEDE_PEDIR = ("Para pedirle cambios al Escuadrón hace falta el permiso «Pedirle cambios al Escuadrón Lechuza»: "
                  "lo da un admin en Administración. No lo anotes; contale lo que se puede hacer hoy con lo que hay.")


async def pedir_cambio(db, agente: str, usuario, titulo: str, que_pide: str, por_que: str = "",
                       pantalla: str | None = None) -> PizarraEscuadron:
    """Lo anota en la pizarra como pedido de cambio (solo quien puede pedir cambios: puede_pedir_cambios). Avisa
    a Ivan (los superadmin)."""
    if not puede_pedir_cambios(usuario):
        raise PermissionError(NO_PUEDE_PEDIR)
    detalle = que_pide.strip() + (f"\n\nPor qué: {por_que.strip()}" if por_que.strip() else "")
    fila = await anotar(db, "pedido", titulo, detalle, getattr(usuario, "full_name", None), "anotado")
    fila.pedido_por_id = usuario.id
    fila.agente = agente
    fila.pantalla = (pantalla or "")[:120] or None
    await db.flush()
    nombre = getattr(usuario, "full_name", None) or "Alguien"
    await _avisar_a_los_superadmin(db, f"{nombre} le pidió un cambio a {nombre_del_agente(agente)}: «{fila.titulo}». "
                                       "El Escuadrón arma el plan.", fila.id, salvo=usuario.id)
    return fila


async def responder_plan(db, fila_id: int, usuario, ok: bool, comentario: str = "",
                         solo_suyos: bool = False) -> PizarraEscuadron | None:
    """Quien lo pidió (o un admin) aprueba el plan, o pide cambiarle algo (vuelve a anotado con lo que
    dijo, y el Escuadrón lo rehace). Con `solo_suyos` (quien no entra a la oficina: «Tus pedidos»), un pedido de
    otro es como si no estuviera (None: la ruta dice 404), así no se sabe ni que existe."""
    fila = await db.get(PizarraEscuadron, fila_id)
    if fila is None or (solo_suyos and fila.pedido_por_id != getattr(usuario, "id", None)):
        return None
    if not puede_responder(fila, usuario):
        raise PermissionError("Ese plan no espera tu respuesta.")
    nombre = getattr(usuario, "full_name", None) or "Alguien"
    if ok:
        fila.estado = "aprobado"
        fila.aprobado_por_id = usuario.id
        fila.aprobado_at = datetime.now(timezone.utc)
        fila.respuesta = ""
        aviso = f"{nombre} aprobó el plan de «{fila.titulo}»: el Escuadrón lo construye y te llega para decidir."
    else:
        fila.estado = "anotado"
        fila.respuesta = (comentario or "").strip()[:MAX_RESPUESTA]
        # Un «dale» de antes ya no vale para lo que se rehace.
        fila.aprobado_por_id = None
        fila.aprobado_at = None
        aviso = f"{nombre} quiere cambiarle algo al plan de «{fila.titulo}»: el Escuadrón lo rehace."
    await db.flush()
    await db.refresh(fila)
    await _avisar_a_los_superadmin(db, aviso, fila.id, salvo=usuario.id)
    return fila


# ---------------------------------------------------------------------------
# La decisión de Ivan (0117): A PRUEBAS, A PRODUCCIÓN o NO, con un botón
# ---------------------------------------------------------------------------

DICHO = {"a_pruebas": "A pruebas", "a_produccion": "A producción", "no": "No"}


async def decidir(db, fila_id: int, usuario, decision: str) -> PizarraEscuadron | None:
    """Ivan decide qué pasa con un pedido hecho (Ivan, 15/12/2026: «tendría que haber un lugar para
    que yo dé el ok o no»). Queda pendiente hasta que el Escuadrón lo hace (la rutina de los pedidos,
    skill pedidos-de-cambios): sube a pruebas, publica o descarta, y cuenta qué pasó."""
    if decision not in DECISIONES:
        raise ValueError("la decisión es a_pruebas, a_produccion o no")
    fila = await _con_candado(db, fila_id)
    if fila is None:
        return None
    if not puede_decidir(fila, usuario):
        raise PermissionError("Esto lo decide Ivan, cuando el cambio está hecho.")
    ahora = datetime.now(timezone.utc)
    fila.decision = decision
    fila.decision_por_id = usuario.id
    fila.decision_at = ahora
    fila.decision_hecha_at = None
    fila.decision_nota = ""
    # Con el botón, llegó al decidir y vio el PR como está ahora (el corte vacío: vale decision_at).
    fila.decision_llego_at = ahora
    fila.decision_corte_at = None
    await db.flush()
    await db.refresh(fila)
    if fila.pedido_por_id and fila.pedido_por_id != usuario.id:
        db.add(_aviso(fila.pedido_por_id, f"Ivan decidió «{DICHO[decision]}» para tu pedido «{fila.titulo}».", fila.id))
        await db.flush()
    return fila


# La decisión de Ivan por mail (22/12/2026): su palabra clave en la primera línea de su respuesta vale lo mismo que el
# botón, para cualquier PR (Ivan: «NO ENTIENDO POR QUÉ no pueden publicar desde el mail, me parece cualquiera»). El
# mail lo verifica app/services/decision_por_correo.py; acá se pone en la tarjeta, a nombre de Ivan, y la hace el
# publicador como la del botón. Los PR que propuso el Escuadrón por mail sin pasar por la pizarra (los de la noche,
# los del soporte del scrapeo) no tienen tarjeta: se les arma una, ya decidida, solo si el Escuadrón mandó ese PR
# por mail (está en el AuditLog de /escuadron/correo/enviar).
PLAN_DE_LA_NOCHE = "lo_construye: la noche del Escuadrón"
DETALLE_DE_LA_NOCHE = ("Un cambio que propuso el Escuadrón (el informe de la noche, por mail). Ivan lo decidió "
                       "contestando ese mail: {pr}")
# Los que no son de la noche (el soporte del scrapeo, por ejemplo): la tarjeta no dice que los hizo la noche (la
# revisión del 22/12/2026).
PLAN_DEL_ESCUADRON = "lo_construye: el Escuadrón (lo propuso por mail)"
DETALLE_DEL_ESCUADRON = ("Un cambio que propuso el Escuadrón por mail («{asunto}»). Ivan lo decidió contestando ese "
                         "mail: {pr}")
# El informe de la noche sale con la luna en el asunto («🌙 Cenefas y precios más claros · 17/12»).
LUNA = "\U0001F319"
SIN_PROPUESTA = ("El PR #{pr} no tiene tarjeta en la pizarra y el Escuadrón no lo mandó por mail (no hay un informe "
                 "suyo con ese PR): no se le arma una. Eso Ivan lo decide en GitHub, o se lo pide a Claude.")
PR_DE_ANTES = ("El PR #{pr} era el de un pedido que después pasó a otro PR: la decisión de ese mail quedó sin efecto, "
               "como con el botón. Que Ivan mire el PR nuevo y decida de nuevo.")
PEDIDO_CON_OTRO_PR = ("Ese mail es del pedido #{n}, que ahora es el PR #{otro}, no el #{pr}: la decisión quedó sin "
                      "efecto, como con el botón. Que Ivan mire el PR nuevo y decida de nuevo.")
_PEDIDO_EN_EL_ASUNTO = re.compile(r"\bPedido #(\d{1,9})\b", re.IGNORECASE)
_URL_DEL_PR = re.compile(r"^https://github\.com/([^/\s]+/[^/\s]+)/pull/(\d+)(?:/[a-z]+)?/?(?:[?#]\S*)?$")


def numero_de_pr(url: str | None, repo: str) -> int | None:
    """El número del PR de un link, solo si es de ese repo (como el publicador: nada de PR de otro lado). Pura."""
    m = _URL_DEL_PR.match((url or "").strip())
    if not m or m.group(1).lower() != repo.lower():
        return None
    return int(m.group(2))


async def _tarjeta_del_pr(db, numero: int, repo: str, pedido_id: int | None) -> PizarraEscuadron | None:
    """La tarjeta del pedido de cambio de ese PR: la de `pedido_id` (tiene que ser de ese PR) o, sin él, la que lo
    tiene (la que espera a Ivan primero; si no, la más nueva). None si ningún pedido de cambio tiene ese PR."""
    P = PizarraEscuadron
    if pedido_id is not None:
        fila = await _con_candado(db, pedido_id) if 0 < pedido_id <= MAX_ID else None
        if fila is None or fila.lado != "pedido" or not fila.pedido_por_id:
            raise ValueError(f"No hay un pedido de cambio #{pedido_id} en la pizarra.")
        if numero_de_pr(fila.pr, repo) != numero:
            raise ValueError(f"El pedido #{fila.id} no es del PR #{numero}: no se le pone la decisión.")
        return fila
    # Trabadas hasta el commit (como en _con_candado): el botón y el publicador esperan.
    filas = (await db.execute(
        select(P).where(P.lado == "pedido", P.pedido_por_id.is_not(None), P.pr.like(f"%/pull/{int(numero)}%"))
        .order_by(P.id.desc()).with_for_update().execution_options(populate_existing=True)
    )).scalars().all()
    suyas = [f for f in filas if numero_de_pr(f.pr, repo) == numero]
    return next((f for f in suyas if f.estado == "para_ivan"), suyas[0] if suyas else None)


_NO_ESPERA = {
    "hecho": "El pedido #{n} (PR #{pr}) ya está publicado: no hay nada que decidir.",
    "descartado": "El pedido #{n} (PR #{pr}) está descartado. Si va, hay que retomarlo con Claude.",
}
SE_ESTA_CONSTRUYENDO = ("El pedido #{n} (PR #{pr}) no espera a Ivan: se está armando o construyendo de nuevo. Cuando "
                        "vuelva a «Para Ivan», que decida de nuevo.")
DECIDIO_DESPUES = ("Ivan decidió «{d}» después de ese mail (el {cuando}): vale esa, la más nueva. El mail no cambia "
                   "nada.")


async def _pr_reemplazado(db, url: str) -> bool:
    """Si alguna tarjeta tuvo ese PR y pasó a otro (el AuditLog de `cambiar`)."""
    from app.models.audit_log import AuditLog  # noqa: PLC0415

    return (await db.execute(
        select(AuditLog.id).where(AuditLog.action == PR_REEMPLAZADO, AuditLog.resource_id == pr_canonico(url)[:255])
        .limit(1)
    )).first() is not None


async def _se_puede_armar(db, numero: int, repo: str, propuesta: str | None) -> None:
    """Si se le puede armar una tarjeta a un PR que no tiene (ValueError con el porqué, si no): solo si el Escuadrón
    mandó ese PR por mail (`propuesta`: el asunto de ese mail, del AuditLog de /escuadron/correo/enviar), y nunca si
    fue el PR de un pedido que después pasó a otro (la revisión del 22/12/2026: con el botón esa decisión queda sin
    efecto; por mail, sin esto, se armaba una tarjeta nueva y el publicador publicaba el PR viejo)."""
    url = f"https://github.com/{repo}/pull/{int(numero)}"
    if propuesta is None:
        raise ValueError(SIN_PROPUESTA.format(pr=numero))
    if await _pr_reemplazado(db, url):
        raise ValueError(PR_DE_ANTES.format(pr=numero))
    m = _PEDIDO_EN_EL_ASUNTO.search(propuesta)
    if m and 0 < int(m.group(1)) <= MAX_ID:
        pedido = await db.get(PizarraEscuadron, int(m.group(1)))
        if pedido is not None and pedido.lado == "pedido" and pedido.pedido_por_id:
            otro = numero_de_pr(pedido.pr, repo)
            raise ValueError(PEDIDO_CON_OTRO_PR.format(n=pedido.id, otro=otro if otro else "?", pr=numero))


async def decidir_por_correo(db, ivan, decision: str, numero: int, repo: str, cuando: datetime, nota: str, *,
                             llego: datetime | None = None, corte: datetime | None = None,
                             pedido_id: int | None = None, titulo: str = "",
                             propuesta: str | None = None) -> tuple[PizarraEscuadron, bool]:
    """Pone la decisión de Ivan que llegó por mail en la tarjeta del PR, como si hubiera tocado el botón: la
    decisión, cuándo decidió (`cuando`: la hora de su mail; con ella se ve cuál vale si decidió dos veces), cuándo
    llegó a la pizarra (`llego`: la paciencia del publicador se cuenta desde acá), hasta dónde vio el PR (`corte`: la
    hora del informe al que contestó; el publicador no publica lo que llegó al PR después), quién (Ivan) y la nota.
    Si ningún pedido tiene ese PR (los de la noche), arma la tarjeta: un pedido de Ivan, para Ivan, ya decidido, solo
    si el Escuadrón lo mandó por mail (`propuesta`, _se_puede_armar). Devuelve la tarjeta y si es nueva.

    La tarjeta se traba hasta el commit (FOR UPDATE), como en el botón y en lo que cuenta el publicador. No se pone
    (ValueError, con el porqué) si la tarjeta no espera a Ivan (hecha, descartada o construyéndose de nuevo) o si
    Ivan decidió después de ese mail (en la pizarra o en otro mail: vale la más nueva). Si ya tiene esa misma
    decisión sin hacer, no se toca (el publicador ya la está haciendo)."""
    if decision not in DECISIONES:
        raise ValueError("la decisión es a_pruebas, a_produccion o no")
    url = f"https://github.com/{repo}/pull/{int(numero)}"
    fila = await _tarjeta_del_pr(db, numero, repo, pedido_id)
    nueva = fila is None
    if nueva:
        await _se_puede_armar(db, numero, repo, propuesta)
        de_la_noche = LUNA in (propuesta or "")
        detalle = (DETALLE_DE_LA_NOCHE.format(pr=url) if de_la_noche
                   else DETALLE_DEL_ESCUADRON.format(asunto=" ".join((propuesta or "").split())[:120], pr=url))
        fila = await anotar(db, "pedido", titulo or f"PR #{numero}", detalle, getattr(ivan, "full_name", None),
                            "para_ivan")
        fila.pedido_por_id = ivan.id
        fila.plan = PLAN_DE_LA_NOCHE if de_la_noche else PLAN_DEL_ESCUADRON
        fila.pr = url
    else:
        if fila.estado in _NO_ESPERA:
            raise ValueError(_NO_ESPERA[fila.estado].format(n=fila.id, pr=numero))
        if fila.estado != "para_ivan":
            raise ValueError(SE_ESTA_CONSTRUYENDO.format(n=fila.id, pr=numero))
        vigente = _momento(getattr(fila, "decision_at", None))
        if vigente is not None and vigente > cuando:
            from app.services.calendario_consultas import URUGUAY  # noqa: PLC0415
            raise ValueError(DECIDIO_DESPUES.format(d=DICHO.get(fila.decision, "una decisión"),
                                                    cuando=vigente.astimezone(URUGUAY).strftime("%d/%m %H:%M")))
        if fila.decision == decision and fila.decision_hecha_at is None:
            return fila, False
    fila.decision = decision
    fila.decision_por_id = ivan.id
    fila.decision_at = cuando
    fila.decision_hecha_at = None
    fila.decision_nota = nota.strip()[:MAX_NOTA]
    fila.decision_llego_at = llego or datetime.now(timezone.utc)
    fila.decision_corte_at = corte
    await db.flush()
    await db.refresh(fila)
    if not nueva and fila.pedido_por_id and fila.pedido_por_id != ivan.id:
        db.add(_aviso(fila.pedido_por_id, f"Ivan decidió «{DICHO[decision]}» para tu pedido «{fila.titulo}» "
                                          "(por mail).", fila.id))
        await db.flush()
    return fila, nueva


# ---------------------------------------------------------------------------
# Los pedidos que llegan por mail (0118)
# ---------------------------------------------------------------------------
# Ivan (20/12/2026): «si a Valentina le llega algo así, o a quien le llegue algo así, lo sumen al tablero…
# que evalúen, recomienden, planifiquen y esperen el ok de la persona… lo desarrollan en sus procesos de la
# noche, me lo mandan a mí para aprobar, aparece en la pizarra y por mail… yo puedo aprobarlos por ambos
# medios». Lo anota la rutina del agente que recibió el mail (con su cuenta de agente), solo si el mail vino
# verificado (DMARC) de alguien del equipo: eso lo mira la rutina, con correo.py. Acá se mira que quien
# escribió tenga cuenta y pueda pedir cambios (puede_pedir_cambios: admin, o escuadron.pedir), igual que en el
# chat.

MAX_CORREO_ID = 100
MAX_CASILLA = 200
NO_PUEDE_PEDIR_POR_CORREO = (
    "Quien escribió no tiene el permiso para pedirle cambios al Escuadrón: los piden los admins y las personas que "
    "tienen el permiso «Pedirle cambios al Escuadrón Lechuza», que lo da un admin en Administración. Contestale "
    "eso, con palabras (Ivan lo ve en copia), y lo que se puede hacer hoy con lo que hay; no lo anotes en la "
    "pizarra.")
SIN_CUENTA = "Quien escribió no tiene una cuenta activa en Core Tienda con ese mail."
NO_LLEGO_POR_CORREO = ("Ese pedido no llegó por mail: su plan se aprueba en la plataforma (en la pizarra o, sin la "
                       "oficina, en «Tus pedidos»).")
# El id del mail y la casilla terminan en un comando de la rutina (el mail del plan, skill pedidos-de-cambios):
# solo letras, números y guiones en el id (los de Gmail, «gm-» y números; los de Resend de antes, un UUID) y una
# dirección simple en la casilla, sin
# nada que una consola pueda interpretar (revisión del 20/12/2026).
PATRON_CORREO_ID = r"^[A-Za-z0-9-]{1,100}$"
PATRON_CASILLA = r"^[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9-]{1,63}(\.[A-Za-z0-9-]{1,63}){1,5}$"
_ID_DE_CORREO = re.compile(PATRON_CORREO_ID)
_CASILLA = re.compile(PATRON_CASILLA)


def _correo(texto: str | None) -> str:
    return "".join(str(texto or "").split()).lower()


def validar_correo_id(valor: str | None) -> str:
    v = str(valor or "").strip()
    if not _ID_DE_CORREO.fullmatch(v):
        raise ValueError("El id del mail son letras, números y guiones (el que da correo.py leer).")
    return v


def validar_casilla(valor: str | None) -> str:
    v = str(valor or "").strip().lower()
    if len(v) > MAX_CASILLA or not _CASILLA.fullmatch(v):
        raise ValueError("La casilla es una dirección simple: la CORREO_CASILLA de la rutina que leyó el mail (o la "
                         "de Resend de antes, si el mail llegó ahí).")
    return v


async def usuario_por_correo(db, correo: str | None):
    """La cuenta activa con ese mail (sin mayúsculas ni espacios), o None."""
    from sqlalchemy import func as sql
    from app.models.user import User

    c = _correo(correo)
    if c.count("@") != 1 or len(c) > 255:
        return None
    return (await db.execute(
        select(User).where(sql.lower(User.email) == c, User.is_active.is_(True)).limit(1)
    )).scalars().first()


async def _pedido_de_correo(db, correo_id: str) -> PizarraEscuadron | None:
    return (await db.execute(
        select(PizarraEscuadron).where(PizarraEscuadron.correo_id == correo_id).limit(1)
    )).scalars().first()


async def pedir_cambio_por_correo(db, agente: str, de: str, titulo: str, que_pide: str, por_que: str = "",
                                  pantalla: str | None = None, correo_id: str = "",
                                  casilla: str = "") -> tuple[PizarraEscuadron, bool]:
    """Anota en la pizarra el pedido que llegó por mail, como si lo hubiera pedido en el chat: a nombre de
    quien escribió (tiene que poder pedir cambios: puede_pedir_cambios), con el mail y la casilla para seguir en
    ese hilo. Devuelve la fila y si es nueva: el mismo mail (la rutina lo volvió a leer) no se anota dos veces."""
    if not str(correo_id or "").strip():
        raise ValueError("falta el id del mail")
    correo_id = validar_correo_id(correo_id)
    casilla = validar_casilla(casilla)
    if (ya := await _pedido_de_correo(db, correo_id)) is not None:
        return ya, False
    usuario = await usuario_por_correo(db, de)
    if usuario is None:
        raise PermissionError(SIN_CUENTA)
    if not puede_pedir_cambios(usuario):
        raise PermissionError(NO_PUEDE_PEDIR_POR_CORREO)
    fila = await pedir_cambio(db, agente, usuario, titulo, que_pide, por_que, pantalla)
    fila.correo_id = correo_id
    fila.correo_casilla = casilla
    await db.flush()
    await db.refresh(fila)
    return fila, True


NO_ES_DE_QUIEN_PIDIO = ("Ese mail no es de quien pidió el pedido ni de un admin: no se le engancha. Contestale con el "
                        "número del pedido y que lo sigue quien lo pidió.")
YA_TIENE_HILO = "El pedido #{n} ya sigue en el hilo de otro mail: contestale con su número y en qué estado está."


async def vincular_correo(db, fila_id: int, de: str, correo_id: str, casilla: str) -> PizarraEscuadron | None:
    """Un pedido que ya estaba (del chat, o anotado a mano) y después llegó también por mail: se le engancha ese
    mail y su casilla, para mandarle el plan por mail y que la respuesta vuelva a esa casilla. Solo si el mail es
    de quien pidió el pedido o de un admin (el plan va solo a quien escribió, y tiene que poder aprobarlo); un
    mail, un pedido; y un pedido que ya sigue el hilo de otro mail no se pasa a otro (revisión del 20/12/2026)."""
    correo_id = validar_correo_id(correo_id)
    casilla = validar_casilla(casilla)
    fila = await db.get(PizarraEscuadron, fila_id)
    if fila is None:
        return None
    if not fila.pedido_por_id or fila.estado in ("hecho", "descartado"):
        raise ValueError("Ese no es un pedido de cambio abierto.")
    if fila.correo_id == correo_id:
        return fila
    if fila.correo_id:
        raise ValueError(YA_TIENE_HILO.format(n=fila.id))
    if (otro := await _pedido_de_correo(db, correo_id)) is not None:
        raise ValueError(f"Ese mail ya es el pedido #{otro.id}.")
    usuario = await usuario_por_correo(db, de)
    if usuario is None:
        raise PermissionError(SIN_CUENTA)
    if usuario.id != fila.pedido_por_id and not es_admin(usuario):
        raise PermissionError(NO_ES_DE_QUIEN_PIDIO)
    fila.correo_id = correo_id
    fila.correo_casilla = casilla
    await db.flush()
    await db.refresh(fila)
    return fila


async def responder_plan_por_correo(db, fila_id: int, de: str, ok: bool,
                                    comentario: str = "") -> PizarraEscuadron | None:
    """Quien pidió el cambio (o un admin) contestó el mail del plan: «me parece bien» o qué cambiaría. Lo
    mismo que los botones de la pizarra (responder_plan), a nombre de quien escribió. Solo para los pedidos que
    llegaron por mail: los del chat se aprueban en la pizarra."""
    fila = await db.get(PizarraEscuadron, fila_id)
    if fila is None:
        return None
    if not fila.correo_id:
        raise PermissionError(NO_LLEGO_POR_CORREO)
    usuario = await usuario_por_correo(db, de)
    if usuario is None:
        raise PermissionError(SIN_CUENTA)
    return await responder_plan(db, fila_id, usuario, ok, comentario)


# ---------------------------------------------------------------------------
# Quiénes le pueden pedir cambios (0119), para la oficina
# ---------------------------------------------------------------------------
# Ivan (20/12/2026): «en los permisos de la oficina, agregar el listado de personas habilitadas».


def _para_ordenar(nombre: str) -> str:
    """El nombre sin tildes ni mayúsculas, para ordenar y no repetir: «Álvaro» va con la A. Pura."""
    sin_tildes = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().casefold()
    return sin_tildes or nombre.casefold()


def nombres_de_quienes_piden(cuentas) -> list[str]:
    """De las cuentas activas del equipo, los nombres de las que pueden pedir cambios (puede_pedir_cambios), sin
    las automáticas (clave fija: las de agente) ni las de prueba del entorno de pruebas, cada nombre una vez y
    en orden alfabético. Cada cuenta trae full_name, email, permissions, is_superuser y clave_fija. Pura."""
    from app.services.cuentas_de_prueba import CUENTAS

    de_prueba = {_correo(c.email) for c in CUENTAS}
    nombres: dict[str, str] = {}
    for c in cuentas:
        if (getattr(c, "clave_fija", False) or _correo(getattr(c, "email", "")) in de_prueba
                or not puede_pedir_cambios(c)):
            continue
        nombre = " ".join(str(getattr(c, "full_name", "") or "").split())
        if nombre:
            nombres.setdefault(_para_ordenar(nombre), nombre)
    return [nombres[k] for k in sorted(nombres)]


async def quienes_pueden_pedir(db, ve_nombres: bool, usuario=None) -> dict:
    """Quiénes le pueden pedir cambios al Escuadrón, para la oficina: los nombres solo para el equipo de Tienda
    (`ve_nombres`, como quién pidió cada cosa en la pizarra); a los demás, cuántos son. Y si quien mira puede
    pedir y si puede sumar a alguien en Administración."""
    from app.models.user import User

    filas = (await db.execute(
        select(User.full_name, User.email, User.permissions, User.is_superuser, User.clave_fija)
        .where(User.is_active.is_(True), User.es_externo.is_(False))
    )).all()
    nombres = nombres_de_quienes_piden(
        SimpleNamespace(full_name=nombre, email=correo, permissions=permisos or [], is_superuser=bool(superusuario),
                        clave_fija=bool(clave_fija), es_externo=False)
        for nombre, correo, permisos, superusuario, clave_fija in filas
    )
    return {
        "total": len(nombres),
        "nombres": nombres if ve_nombres else None,
        "puede_pedir": puede_pedir_cambios(usuario),
        "puede_sumar": puede_sumar_a_quien_pide(usuario),
    }
