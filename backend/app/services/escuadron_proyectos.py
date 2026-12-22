"""Los proyectos de la oficina del Escuadrón y su cronograma (0126).

Ivan (22/12/2026): «tendríamos que armar un cronograma para ver cómo van los
proyectos, cuánto se demora, una línea de tiempo de progreso de cada proyecto
que estamos realizando, todo con seguimiento».

- Un proyecto tiene etapas. Cada etapa: fechas estimadas y reales (el día en
  Montevideo), estado, porcentaje y peso. «en_pausa» no cuenta.
- Una etapa se engancha con tarjetas de la pizarra y lo que dicen sus tarjetas
  manda (lo_que_dicen): cuando una tarjeta cambia de estado
  (escuadron_pizarra.cambiar), la etapa se mueve sola (al_cambiar_la_tarjeta):
  en curso, esperando a Ivan, publicada (con la fecha real de la tarjeta) o
  frenada si se descartaron todas. El inicio real sale de cuándo la tarjeta
  pasó a en curso (o, si nunca pasó, de cuándo se aprobó o se creó). Una etapa
  publicada nunca vuelve atrás sola; una frenada o en pausa a mano, solo si
  las tarjetas dicen publicada.
- Al arrancar el servidor (al_arrancar), cada etapa enganchada se pone al día
  con sus tarjetas: así se cargan los estados de la precarga (0128) y se
  arregla lo que se haya perdido si el enganche falló. Mientras tanto, la
  pantalla avisa la etapa desfasada.
- Cada cambio (fechas, estado, porcentaje, tarjetas, título, nombre corto,
  detalle, orden, PR, peso, qué espera) queda en el historial, con su motivo y
  de dónde vino. Reprogramar (cambiar una fecha que ya estaba o pisar una
  real) exige decir por qué.
- Lo ve quien entra a la oficina y es del equipo de Tienda (los títulos nombran
  personas y proyectos internos), un admin o la cuenta de agente; lo edita Ivan
  (o un admin) y la cuenta de agente de las rutinas.

Lo puro (porcentajes, atraso, lo que dicen las tarjetas, el resumen de una
línea y los permisos) se prueba sin base: tests/test_proyectos_del_escuadron.py.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from sqlalchemy import delete, exists, func, select

from app.core.alcance import URUGUAY, hoy_en_uruguay
from app.core.externos import es_externo
from app.models.pizarra_escuadron import PizarraEscuadron
from app.models.proyecto_escuadron import (
    CUENTAN, ESTADOS_DE_ETAPA, ORIGENES, Proyecto, ProyectoEtapa, ProyectoEtapaTarjeta, ProyectoHistorial,
)
from app.services.escuadron_pizarra import MAX_ID, es_admin, es_cuenta_de_agente, es_quien_publica

logger = logging.getLogger(__name__)

MAX_CLAVE = 60
MAX_TITULO = 200
MAX_DETALLE = 2000
MAX_NOMBRE_CORTO = 40
MAX_ESPERANDO = 200
MAX_MOTIVO = 300
MAX_PR = 300
MAX_TARJETAS = 20
MAX_PROYECTOS_POR_CARGA = 30
MAX_ETAPAS = 30
MAX_HISTORIAL = 100
PATRON_CLAVE = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
PATRON_PR = r"^https://github\.com/\S{1,280}$"
FECHAS = ("inicio_estimado", "fin_estimado", "inicio_real", "fin_real")
# Las tarjetas que ya arrancaron (dicen cuándo empezó el trabajo).
EMPEZADAS = ("en_curso", "para_ivan", "hecho")
# Los atrasos que se marcan.
ATRASOS = ("atrasada", "esperando", "no_arranco")

REPROGRAMAR = "Decí por qué se reprograma: el motivo queda en el historial."
SIN_ESPERA = "Decí qué espera la etapa frenada (a quién o qué)."
FECHAS_AL_REVES = "La fecha de fin no puede ser anterior a la de inicio."
NO_ES_UN_PR = "El PR es un link de GitHub."
DESCARTADA = "La tarjeta #{n} quedó descartada: ya no cuenta para la etapa."
TODAS_DESCARTADAS = "que alguien decida cómo sigue: se descartó {cuales}"
YA_NO_FRENADA = "Ya no está frenada."


class NoExiste(LookupError):
    """El proyecto o la etapa no están (la ruta responde 404)."""


class YaExiste(ValueError):
    """Ya hay un proyecto (o una etapa del proyecto) con esa clave (409)."""


class FaltaMotivo(ValueError):
    """Se reprograma sin decir por qué (422)."""


# ---------------------------------------------------------------------------
# Quién ve y quién edita (puras)
# ---------------------------------------------------------------------------

def puede_ver(usuario) -> bool:
    """Quien entra a la oficina y es del equipo de Tienda (ve_correos: ni agencias ni locales de Redexpres), un admin
    o la cuenta de agente de las rutinas. Quien solo puede pedir cambios, no: los títulos nombran personas y
    proyectos internos. Pura."""
    if usuario is None or es_externo(usuario):
        return False
    if es_admin(usuario) or es_cuenta_de_agente(usuario):
        return True
    from app.services import escuadron, escuadron_archivo  # noqa: PLC0415 (escuadron importa la pizarra adentro)
    return escuadron.entra_a_la_oficina(usuario) and escuadron_archivo.ve_correos(usuario)


def puede_editar(usuario) -> bool:
    """Ivan (superadmin) o un admin, y la cuenta de agente de las rutinas. Pura."""
    if usuario is None or es_externo(usuario):
        return False
    return es_admin(usuario) or es_cuenta_de_agente(usuario)


# ---------------------------------------------------------------------------
# Las reglas (puras)
# ---------------------------------------------------------------------------

def _utc(momento: datetime) -> datetime:
    return momento.replace(tzinfo=timezone.utc) if momento.tzinfo is None else momento


def dia_de(momento: datetime | None) -> date | None:
    """El día en Montevideo de un momento (sin zona, se toma como UTC). Pura."""
    if momento is None:
        return None
    return _utc(momento).astimezone(URUGUAY).date()


def ddmm(d: date | None) -> str:
    return f"{d.day:02d}/{d.month:02d}" if d else ""


def _cuando(momento: datetime) -> str:
    """«el 22/12 a las 13:39» (hora de Montevideo)."""
    m = _utc(momento).astimezone(URUGUAY)
    return f"el {m.day:02d}/{m.month:02d} a las {m.hour:02d}:{m.minute:02d}"


def _dias(n: int) -> str:
    return "1 día" if n == 1 else f"{n} días"


def porcentaje_de(estado: str, porcentaje: int | None, hechas: int = 0, vivas: int = 0, para_ivan: int = 0) -> int:
    """El porcentaje de una etapa: publicada, 100; esperando a Ivan, 90 como mínimo; con tarjetas, nunca menos que lo
    que dicen (cada hecha vale 1 y cada una que espera a Ivan, 0,9, sobre las que siguen vivas, sin las descartadas);
    lo demás, lo que puso quien edita, hasta 99 (el 100 es estar publicada). El piso no se guarda: si la etapa vuelve
    de «esperando a Ivan» a «en curso», vuelve a lo que tenía. Pura."""
    if estado == "publicada":
        return 100
    p = max(0, min(100, int(porcentaje or 0)))
    if vivas > 0:
        p = max(p, round(100 * (hechas + 0.9 * para_ivan) / vivas))
    if estado == "para_ivan":
        p = max(p, 90)
    return min(p, 99)


def porcentaje_del_proyecto(etapas) -> int:
    """Σ(peso × %) ÷ Σ peso sobre las etapas que cuentan (sin las en pausa), redondeado. Cada etapa trae `estado`,
    `peso` y `porcentaje` (el que ya pasó por porcentaje_de). Ivan: 4 publicadas y la etapa 4 al 40 % dan 440/7 = 63 %.
    Pura."""
    total = peso = 0
    for e in etapas:
        if e["estado"] not in CUENTAN:
            continue
        w = max(1, int(e.get("peso") or 1))
        peso += w
        total += w * int(e["porcentaje"])
    return int(total / peso + 0.5) if peso else 0


def atraso_de(estado: str, inicio_estimado: date | None, fin_estimado: date | None, inicio_real: date | None,
              fin_real: date | None, hoy: date) -> dict:
    """Cuánto atraso tiene una etapa, en días corridos (hora de Montevideo). Nunca inventa una fecha: sin fin
    estimado, «sin_fecha». Pura.

    - publicada: «tarde» si se publicó después del fin estimado; si no, «a_tiempo».
    - abierta con el fin estimado pasado: «atrasada» (o «esperando», si está frenada esperando a otros).
    - en fila que nunca arrancó y ya pasó su inicio estimado: «no_arranco».
    - en pausa: «en_pausa».
    """
    if estado == "en_pausa":
        return {"tipo": "en_pausa", "dias": 0}
    if estado == "publicada":
        if fin_estimado is None:
            return {"tipo": "sin_fecha", "dias": 0}
        if fin_real is not None and fin_real > fin_estimado:
            return {"tipo": "tarde", "dias": (fin_real - fin_estimado).days}
        return {"tipo": "a_tiempo", "dias": 0}
    if fin_estimado is not None and hoy > fin_estimado:
        return {"tipo": "esperando" if estado == "frenada" else "atrasada", "dias": (hoy - fin_estimado).days}
    if estado == "en_fila" and inicio_real is None and inicio_estimado is not None and hoy > inicio_estimado:
        return {"tipo": "no_arranco", "dias": (hoy - inicio_estimado).days}
    if fin_estimado is None:
        return {"tipo": "sin_fecha", "dias": 0}
    return {"tipo": "a_tiempo", "dias": 0}


def esta_atrasada(atraso: dict | None) -> bool:
    return bool(atraso) and atraso.get("tipo") in ATRASOS and bool(atraso.get("dias"))


@dataclass
class LoQueDicen:
    """Lo que dicen las tarjetas de una etapa: el estado (None: nada todavía), el día real de inicio y de fin con de
    dónde salen (para el historial), qué espera si se descartaron todas, y cuántas hay de cada una."""
    estado: str | None = None
    inicio: date | None = None
    inicio_motivo: str = ""
    inicio_tarjeta: int | None = None
    fin: date | None = None
    fin_motivo: str = ""
    fin_tarjeta: int | None = None
    esperando: str | None = None
    vivas: int = 0
    hechas: int = 0
    para_ivan: int = 0


def _inicio(tarjetas) -> tuple[datetime | None, int | None, str]:
    """El momento más temprano en que arrancó el trabajo según las tarjetas que ya arrancaron: cuándo pasó a en curso
    (en_curso_at); si nunca pasó (o es de antes de la 0127), cuándo se aprobó su plan; si tampoco, cuándo se creó."""
    mejor: tuple[datetime, int | None, str] | None = None
    for t in tarjetas:
        if t.estado not in EMPEZADAS:
            continue
        for campo, como in (("en_curso_at", "pasó a en curso"), ("aprobado_at", "se aprobó"), ("creado_at", "se creó")):
            m = getattr(t, campo, None)
            if m is not None:
                if mejor is None or _utc(m) < mejor[0]:
                    mejor = (_utc(m), getattr(t, "id", None), como)
                break
    return mejor if mejor is not None else (None, None, "")


def lo_que_dicen(tarjetas) -> LoQueDicen:
    """Lo que dicen las tarjetas de una etapa (cada una con id, estado, en_curso_at, aprobado_at, creado_at,
    decision_hecha_at y actualizado_at). Pura.

    - Todas las no descartadas en «hecho» (al menos una): publicada, el día de la última decisión hecha (o del último
      cambio, si no hubo decisión).
    - Las que faltan esperan todas a Ivan: para_ivan.
    - Si no, alguna ya arrancó (en curso, esperando a Ivan o hecha): en_curso.
    - Se descartaron todas: frenada, esperando que alguien decida cómo sigue.
    - Si no (anotadas, con el plan listo o aprobadas): None, no cambia nada.
    """
    d = LoQueDicen()
    if not tarjetas:
        return d
    vivas = [t for t in tarjetas if t.estado != "descartado"]
    d.vivas = len(vivas)
    d.hechas = sum(1 for t in vivas if t.estado == "hecho")
    d.para_ivan = sum(1 for t in vivas if t.estado == "para_ivan")
    if not vivas:
        cuales = ", ".join(f"#{getattr(t, 'id', '?')}" for t in tarjetas)
        d.estado = "frenada"
        d.esperando = TODAS_DESCARTADAS.format(
            cuales=("la tarjeta " if len(tarjetas) == 1 else "las tarjetas ") + cuales)
        return d
    momento, tarjeta, como = _inicio(vivas)
    if momento is not None:
        d.inicio, d.inicio_tarjeta = dia_de(momento), tarjeta
        d.inicio_motivo = f"La tarjeta #{tarjeta} {como} {_cuando(momento)}."
    if d.hechas == d.vivas:
        d.estado = "publicada"
        ultimo: tuple[datetime, int | None] | None = None
        for t in vivas:
            m = getattr(t, "decision_hecha_at", None) or getattr(t, "actualizado_at", None)
            if m is not None and (ultimo is None or _utc(m) > ultimo[0]):
                ultimo = (_utc(m), getattr(t, "id", None))
        if ultimo is not None:
            d.fin, d.fin_tarjeta = dia_de(ultimo[0]), ultimo[1]
            d.fin_motivo = f"La tarjeta #{ultimo[1]} se publicó {_cuando(ultimo[0])}."
        return d
    pendientes = [t for t in vivas if t.estado != "hecho"]
    if all(t.estado == "para_ivan" for t in pendientes):
        d.estado = "para_ivan"
    elif any(t.estado in EMPEZADAS for t in vivas):
        d.estado = "en_curso"
    return d


def estado_por_tarjetas(tarjetas) -> tuple[str | None, date | None]:
    """El estado que dicen las tarjetas y el día real de fin si están todas hechas (lo_que_dicen, corto). Pura."""
    d = lo_que_dicen(tarjetas)
    return d.estado, d.fin


def se_moveria(actual: str, nuevo: str | None, respetar_lo_manual: bool = False) -> bool:
    """Si la etapa pasa a lo que dicen sus tarjetas. Una publicada nunca vuelve atrás sola. Con `respetar_lo_manual`
    (al arrancar el servidor, que no es un cambio de la tarjeta), una frenada o en pausa a mano solo se mueve si las
    tarjetas dicen publicada. Pura."""
    if nuevo is None or nuevo == actual or actual == "publicada":
        return False
    return not (respetar_lo_manual and actual in ("frenada", "en_pausa") and nuevo != "publicada")


def nombre_de(etapa: dict) -> str:
    return (etapa.get("nombre_corto") or "").strip() or etapa.get("titulo") or ""


def _la(nombre: str) -> str:
    """«la etapa 4» si el nombre es «Etapa 4»; si no, entre comillas («Calendario»)."""
    if nombre.lower().startswith("etapa "):
        return "la " + nombre[0].lower() + nombre[1:]
    return f"«{nombre}»"


def _primera(etapas, estado):
    return next((e for e in etapas if e["estado"] == estado), None)


def resumen_de(titulo: str, etapas: list[dict]) -> str:
    """La línea de cada proyecto, para las rutinas y los mails. Cada etapa trae estado, peso, porcentaje,
    nombre_corto, titulo, fin_estimado y fin_real (date), atraso, esperando_a y partes_para_ivan. El título, hasta los
    dos puntos («Clientes VIP: el pedido de…» → «Clientes VIP»). Pura.

    «Clientes VIP: 4 de 7 etapas publicadas, 63%, la etapa 4 en curso, se estima 23/12.»
    La etapa que se nombra: la primera en curso, la que espera a Ivan, la frenada o la que sigue en fila. Después, si
    hay otra atrasada, la peor; y si otra espera a Ivan (entera o una parte), cuál.
    """
    corto = (titulo or "").split(": ", 1)[0].strip() or titulo
    cuentan = [e for e in etapas if e["estado"] in CUENTAN]
    total = len(cuentan)
    if total == 0:
        return f"{corto}: en pausa." if etapas else f"{corto}: sin etapas cargadas todavía."
    publicadas = sum(1 for e in cuentan if e["estado"] == "publicada")
    if publicadas == total:
        fines = [e["fin_real"] for e in cuentan if e.get("fin_real")]
        cuando = f"terminado el {ddmm(max(fines))}" if fines else "terminado"
        return f"{corto}: {cuando} ({publicadas} de {total})."
    partes = [f"{corto}: {publicadas} de {total} etapas publicadas", f"{porcentaje_del_proyecto(cuentan)}%"]
    nombrada = (_primera(cuentan, "en_curso") or _primera(cuentan, "para_ivan") or _primera(cuentan, "frenada")
                or _primera(cuentan, "en_fila"))
    extras: list[str] = []
    if nombrada is not None:
        n = _la(nombre_de(nombrada))
        if nombrada["estado"] == "en_curso":
            partes_ivan = int(nombrada.get("partes_para_ivan") or 0)
            if partes_ivan:
                parte = "1 parte espera" if partes_ivan == 1 else f"{partes_ivan} partes esperan"
                partes.append(f"{n} en curso ({parte} a Ivan)")
            else:
                partes.append(f"{n} en curso")
        elif nombrada["estado"] == "para_ivan":
            partes.append(f"{n} espera a Ivan")
        elif nombrada["estado"] == "frenada":
            espera = (nombrada.get("esperando_a") or "").strip()
            partes.append(f"{n} frenada: espera {espera}" if espera else f"{n} frenada")
        else:
            partes.append(f"sigue {n}")
        atraso = nombrada.get("atraso") or {}
        if atraso.get("tipo") in ("atrasada", "esperando") and atraso.get("dias"):
            partes.append(f"atrasada {_dias(atraso['dias'])}")
        elif atraso.get("tipo") == "no_arranco" and atraso.get("dias"):
            partes.append(f"no arrancó: {_dias(atraso['dias'])}")
        elif nombrada.get("fin_estimado"):
            partes.append(f"se estima {ddmm(nombrada['fin_estimado'])}")
        else:
            partes.append("sin fecha estimada")
        otras = [e for e in cuentan if e is not nombrada and esta_atrasada(e.get("atraso"))]
        if otras:
            peor = max(otras, key=lambda e: e["atraso"]["dias"])
            mas = f" y {len(otras) - 1} más" if len(otras) > 1 else ""
            extras.append(f"atrasada {_la(nombre_de(peor))} ({_dias(peor['atraso']['dias'])}){mas}")
        esperan = [e for e in cuentan if e is not nombrada and e["estado"] != "publicada"
                   and (e["estado"] == "para_ivan" or e.get("partes_para_ivan"))]
        if esperan:
            extras.append("espera a Ivan " + " y ".join(_la(nombre_de(e)) for e in esperan[:2])
                          + (f" y {len(esperan) - 2} más" if len(esperan) > 2 else ""))
    return ", ".join(partes) + ("; " + "; ".join(extras) if extras else "") + "."


def estado_del_proyecto(etapas: list[dict]) -> str:
    """terminado (todas las que cuentan, publicadas), en_curso (alguna en curso o esperando a Ivan), frenado (alguna
    frenada y ninguna andando), en_fila (nada arrancó) o en_pausa (solo etapas en pausa). Pura."""
    cuentan = [e for e in etapas if e["estado"] in CUENTAN]
    if not cuentan:
        return "en_pausa" if etapas else "en_fila"
    estados = {e["estado"] for e in cuentan}
    if estados == {"publicada"}:
        return "terminado"
    if estados & {"en_curso", "para_ivan"}:
        return "en_curso"
    if "frenada" in estados:
        return "frenado"
    return "en_curso" if "publicada" in estados else "en_fila"


# ---------------------------------------------------------------------------
# Lo que ve la pantalla
# ---------------------------------------------------------------------------

def vista_de_etapa(e: ProyectoEtapa, tarjetas, hoy: date) -> dict:
    """Una etapa como la usan el resumen y la pantalla (fechas como date; _a_json las pasa a texto). `desfasada`: lo
    que dicen sus tarjetas, si la etapa no lo tomó (el enganche falló o la carga todavía no se puso al día)."""
    d = lo_que_dicen(tarjetas)
    prs: list[str] = []
    for pr in [e.pr, *(t.pr for t in tarjetas)]:
        if pr and pr not in prs:
            prs.append(pr)
    abierta = e.estado not in ("publicada", "en_pausa")
    return {
        "id": e.id, "clave": e.clave, "orden": e.orden, "titulo": e.titulo, "nombre_corto": e.nombre_corto,
        "detalle": e.detalle or "", "estado": e.estado, "cuenta": e.estado in CUENTAN,
        "porcentaje": porcentaje_de(e.estado, e.porcentaje, d.hechas, d.vivas, d.para_ivan), "peso": e.peso,
        "inicio_estimado": e.inicio_estimado, "fin_estimado": e.fin_estimado,
        "inicio_real": e.inicio_real, "fin_real": e.fin_real,
        "atraso": atraso_de(e.estado, e.inicio_estimado, e.fin_estimado, e.inicio_real, e.fin_real, hoy),
        "esperando_a": e.esperando_a, "pr": e.pr, "prs": prs,
        # Las tarjetas que esperan a Ivan cuando otras partes siguen (la etapa dice «en curso»).
        "partes_para_ivan": d.para_ivan if abierta and e.estado != "para_ivan" else 0,
        "sin_estimar": e.estado in CUENTAN and abierta and e.fin_estimado is None,
        "desfasada": d.estado if se_moveria(e.estado, d.estado, respetar_lo_manual=True) else None,
        "tarjetas": [{"id": t.id, "titulo": t.titulo, "estado": t.estado, "pr": t.pr or None} for t in tarjetas],
    }


def vista_de_proyecto(p: Proyecto, etapas: list[dict]) -> dict:
    cuentan = [e for e in etapas if e["cuenta"]]
    publicadas = sum(1 for e in cuentan if e["estado"] == "publicada")
    estado = estado_del_proyecto(etapas)
    fines = [e["fin_estimado"] for e in cuentan if e["fin_estimado"]]
    inicios = [d for e in cuentan for d in (e["inicio_real"], e["inicio_estimado"]) if d]
    atrasos = [e["atraso"]["dias"] for e in cuentan if esta_atrasada(e["atraso"])]
    fines_reales = [e["fin_real"] for e in cuentan if e["fin_real"]]
    return {
        "id": p.id, "clave": p.clave, "titulo": p.titulo, "detalle": p.detalle or "", "orden": p.orden,
        "archivado": p.archivado_at is not None,
        "porcentaje": porcentaje_del_proyecto(cuentan), "publicadas": publicadas, "total": len(cuentan),
        "estado": estado, "inicio": min(inicios) if inicios else None, "fin_estimado": max(fines) if fines else None,
        "fin_real": max(fines_reales) if estado == "terminado" and fines_reales else None,
        "atrasadas": len(atrasos), "atraso_max": max(atrasos) if atrasos else 0,
        "sin_estimar": sum(1 for e in cuentan if e["sin_estimar"]),
        "desfasadas": sum(1 for e in etapas if e["desfasada"]),
        "esperan_a_ivan": sum(1 for e in cuentan if e["estado"] == "para_ivan" or e["partes_para_ivan"]),
        "resumen": resumen_de(p.titulo, etapas), "etapas": etapas,
    }


def _a_json(valor):
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, dict):
        return {k: _a_json(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_a_json(v) for v in valor]
    return valor


def esperando_a_ivan(proyectos: list[dict]) -> list[dict]:
    """Lo que espera a Ivan: cada tarjeta en «para_ivan» de una etapa abierta (aunque otras partes de la etapa sigan
    en curso: `parte`), con su PR; y las etapas que esperan a Ivan sin tarjeta que lo diga (puestas a mano), con el
    PR de la etapa. Pura."""
    lista = []
    for p in proyectos:
        if p["archivado"]:
            continue
        for e in p["etapas"]:
            if e["estado"] in ("publicada", "en_pausa"):
                continue
            vivas = [t for t in e["tarjetas"] if t["estado"] != "descartado"]
            suyas = [t for t in vivas if t["estado"] == "para_ivan"]
            base = {"proyecto_id": p["id"], "proyecto": p["titulo"], "etapa_id": e["id"], "etapa": nombre_de(e)}
            for t in suyas:
                lista.append({**base, "tarjeta_id": t["id"], "tarjeta": t["titulo"], "parte": len(vivas) > 1,
                              "pr": t.get("pr") or None})
            if not suyas and e["estado"] == "para_ivan":
                lista.append({**base, "tarjeta_id": None, "tarjeta": None, "parte": False,
                              "pr": e["prs"][0] if e["prs"] else None})
    return lista


_COLUMNAS_DE_TARJETA = (PizarraEscuadron.id, PizarraEscuadron.titulo, PizarraEscuadron.estado, PizarraEscuadron.pr,
                        PizarraEscuadron.decision_hecha_at, PizarraEscuadron.actualizado_at,
                        PizarraEscuadron.en_curso_at, PizarraEscuadron.aprobado_at, PizarraEscuadron.creado_at)


async def _tarjetas_por_etapa(db, etapa_ids: list[int]) -> dict[int, list]:
    """Las tarjetas de cada etapa, en una sola consulta (lo justo: id, título, estado, PR y fechas)."""
    por_etapa: dict[int, list] = {i: [] for i in etapa_ids}
    if not etapa_ids:
        return por_etapa
    filas = (await db.execute(
        select(ProyectoEtapaTarjeta.etapa_id, *_COLUMNAS_DE_TARJETA)
        .join(PizarraEscuadron, PizarraEscuadron.id == ProyectoEtapaTarjeta.tarjeta_id)
        .where(ProyectoEtapaTarjeta.etapa_id.in_(etapa_ids))
        .order_by(PizarraEscuadron.id)
    )).all()
    for f in filas:
        por_etapa[f.etapa_id].append(f)
    return por_etapa


async def leer(db, usuario=None, archivados: bool = False, hoy: date | None = None) -> dict:
    """Todos los proyectos con sus etapas, porcentajes, atrasos y resumen, y lo que espera a Ivan. Tres consultas
    fijas (proyectos, etapas y tarjetas), sin una por etapa. `es_quien_publica`: si mira Ivan (el único que decide en
    la pizarra: «Te toca a vos»)."""
    hoy = hoy or hoy_en_uruguay()
    consulta = select(Proyecto)
    if not archivados:
        consulta = consulta.where(Proyecto.archivado_at.is_(None))
    proyectos = (await db.execute(consulta.order_by(Proyecto.orden, Proyecto.id))).scalars().all()
    ids = [p.id for p in proyectos]
    etapas = (await db.execute(
        select(ProyectoEtapa).where(ProyectoEtapa.proyecto_id.in_(ids)).order_by(ProyectoEtapa.orden, ProyectoEtapa.id)
    )).scalars().all() if ids else []
    tarjetas = await _tarjetas_por_etapa(db, [e.id for e in etapas])
    por_proyecto: dict[int, list[dict]] = {i: [] for i in ids}
    for e in etapas:
        por_proyecto[e.proyecto_id].append(vista_de_etapa(e, tarjetas[e.id], hoy))
    vistas = [vista_de_proyecto(p, por_proyecto[p.id]) for p in proyectos]
    return _a_json({"hoy": hoy, "puede_editar": puede_editar(usuario), "es_quien_publica": es_quien_publica(usuario),
                    "esperando_a_ivan": esperando_a_ivan(vistas), "proyectos": vistas})


async def leer_etapa(db, etapa_id: int, usuario=None, hoy: date | None = None) -> dict | None:
    """Una etapa con sus tarjetas y su historial (los últimos MAX_HISTORIAL), con el nombre de quien cambió cada cosa
    solo para el equipo de Tienda."""
    from app.models.user import User  # noqa: PLC0415
    from app.services.escuadron_archivo import ve_correos  # noqa: PLC0415

    if not 0 < etapa_id <= MAX_ID:
        return None
    etapa = await db.get(ProyectoEtapa, etapa_id)
    if etapa is None:
        return None
    proyecto = await db.get(Proyecto, etapa.proyecto_id)
    hoy = hoy or hoy_en_uruguay()
    tarjetas = (await _tarjetas_por_etapa(db, [etapa.id]))[etapa.id]
    filas = (await db.execute(
        select(ProyectoHistorial, User.full_name).outerjoin(User, User.id == ProyectoHistorial.quien_id)
        .where(ProyectoHistorial.etapa_id == etapa.id)
        .order_by(ProyectoHistorial.cuando.desc(), ProyectoHistorial.id.desc()).limit(MAX_HISTORIAL)
    )).all()
    ve_nombres = ve_correos(usuario) if usuario is not None else False
    return _a_json({
        "hoy": hoy, "puede_editar": puede_editar(usuario), "es_quien_publica": es_quien_publica(usuario),
        "proyecto": {"id": proyecto.id, "clave": proyecto.clave, "titulo": proyecto.titulo},
        "etapa": vista_de_etapa(etapa, tarjetas, hoy),
        "historial": [{
            "id": h.id, "cuando": h.cuando.isoformat() if h.cuando else None, "campo": h.campo, "antes": h.antes,
            "despues": h.despues, "motivo": h.motivo or "", "origen": h.origen, "tarjeta_id": h.tarjeta_id,
            "quien": (nombre or None) if ve_nombres else None,
        } for h, nombre in filas],
    })


# ---------------------------------------------------------------------------
# Editar, con el historial
# ---------------------------------------------------------------------------

@dataclass
class Quien:
    """Quién hace un cambio y de dónde viene (para el historial), cuándo, y lo que fue cambiando (la carga en seco lo
    devuelve) o lo que no tocó (la carga, con el porqué)."""
    origen: str
    quien_id: int | None = None
    tarjeta_id: int | None = None
    cuando: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    cambios: list = field(default_factory=list)
    sin_tocar: list = field(default_factory=list)

    @property
    def hoy(self) -> date:
        return dia_de(self.cuando)


def quien_es(usuario, origen: str | None = None) -> Quien:
    """La persona (o la rutina, si es la cuenta de agente) que cambia algo."""
    if origen not in ORIGENES:
        origen = "rutina" if es_cuenta_de_agente(usuario) else "persona"
    return Quien(origen=origen, quien_id=getattr(usuario, "id", None))


def _texto(valor, tope: int) -> str:
    return " ".join(str(valor or "").split())[:tope]


def _valor(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    return v.isoformat() if isinstance(v, date) else str(v)[:200]


def _anotar(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa | None, campo: str, antes, despues,
            motivo: str = "", tarjeta_id: int | None = None) -> None:
    db.add(ProyectoHistorial(
        proyecto_id=proyecto.id if proyecto is not None else etapa.proyecto_id, etapa_id=etapa.id if etapa else None,
        cuando=q.cuando, campo=campo, antes=_valor(antes), despues=_valor(despues),
        motivo=(motivo or "").strip()[:MAX_MOTIVO], origen=q.origen, quien_id=q.quien_id,
        tarjeta_id=q.tarjeta_id or tarjeta_id))
    q.cambios.append({"proyecto": proyecto.clave if proyecto is not None else None,
                      "etapa": etapa.clave if etapa is not None else None,
                      "campo": campo, "antes": _valor(antes), "despues": _valor(despues)})


def _pr(valor) -> str | None:
    pr = str(valor or "").strip()[:MAX_PR]
    if pr and not pr.startswith("https://github.com/"):
        raise ValueError(NO_ES_UN_PR)
    return pr or None


def _poner_estado(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, nuevo: str, motivo: str, dados: set,
                  hoy_si_falta: bool = True, dicen: LoQueDicen | None = None) -> None:
    """Pasa la etapa a otro estado, con lo que eso trae:
    - en curso, esperando a Ivan o publicada: el inicio real, si estaba vacío (el de las tarjetas; si no hay, en curso
      con `hoy_si_falta`, hoy);
    - publicada: el fin real, si estaba vacío (el de las tarjetas; si no hay, con `hoy_si_falta`, hoy);
    - salir de frenada: se borra qué esperaba; salir de publicada borra el fin real (hace falta el motivo).

    `dados`: los campos que vinieron en el mismo cambio (esos no se completan). `dicen`: lo que dicen las tarjetas,
    si el cambio viene de ellas. En ese caso, si la tarjeta se publicó antes del inicio real que estaba cargado, el
    inicio pasa a ese día (queda en el historial): la pizarra nunca se traba por el cronograma."""
    if nuevo not in ESTADOS_DE_ETAPA:
        raise ValueError("Ese estado no existe en el cronograma.")
    viejo = etapa.estado
    if nuevo == "frenada" and not (etapa.esperando_a or "").strip():
        raise ValueError(SIN_ESPERA)
    if viejo == "publicada" and etapa.fin_real is not None and "fin_real" not in dados:
        if not motivo:
            raise FaltaMotivo(REPROGRAMAR)
        _anotar(db, q, proyecto, etapa, "fin_real", etapa.fin_real, None, motivo)
        etapa.fin_real = None
    _anotar(db, q, proyecto, etapa, "estado", viejo, nuevo, motivo)
    etapa.estado = nuevo
    if viejo == "frenada" and nuevo != "frenada" and etapa.esperando_a and "esperando_a" not in dados:
        _anotar(db, q, proyecto, etapa, "esperando_a", etapa.esperando_a, None, YA_NO_FRENADA)
        etapa.esperando_a = None
    if nuevo in ("en_curso", "para_ivan", "publicada") and etapa.inicio_real is None and "inicio_real" not in dados:
        dia, por_que, tarjeta = (dicen.inicio, dicen.inicio_motivo, dicen.inicio_tarjeta) if dicen else (None, "", None)
        if dia is None and hoy_si_falta and nuevo == "en_curso":
            dia, por_que, tarjeta = q.hoy, "", None
        if dia is not None:
            _anotar(db, q, proyecto, etapa, "inicio_real", None, dia, por_que, tarjeta)
            etapa.inicio_real = dia
    if nuevo == "publicada" and etapa.fin_real is None and "fin_real" not in dados:
        dia, por_que, tarjeta = (dicen.fin, dicen.fin_motivo, dicen.fin_tarjeta) if dicen else (None, "", None)
        if dia is None and hoy_si_falta:
            dia, por_que, tarjeta = q.hoy, "", None
        if dia is not None:
            if etapa.inicio_real is not None and dia < etapa.inicio_real:
                if dicen is None:
                    raise ValueError(f"Se publicaría el {ddmm(dia)}, antes de su inicio real "
                                     f"({ddmm(etapa.inicio_real)}): revisá las fechas.")
                _anotar(db, q, proyecto, etapa, "inicio_real", etapa.inicio_real, dia,
                        f"Se publicó el {ddmm(dia)}, antes del inicio que estaba cargado ({ddmm(etapa.inicio_real)}): "
                        "el inicio pasa al día en que se publicó.", tarjeta)
                etapa.inicio_real = dia
            _anotar(db, q, proyecto, etapa, "fin_real", None, dia, por_que, tarjeta)
            etapa.fin_real = dia


def _completar_inicio(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, dicen: LoQueDicen) -> bool:
    """Una etapa que ya arrancó y no tiene inicio real toma el de sus tarjetas (si lo dicen)."""
    if etapa.inicio_real is not None or dicen.inicio is None or etapa.estado not in ("en_curso", "para_ivan",
                                                                                     "publicada"):
        return False
    if etapa.fin_real is not None and dicen.inicio > etapa.fin_real:
        return False
    _anotar(db, q, proyecto, etapa, "inicio_real", None, dicen.inicio, dicen.inicio_motivo, dicen.inicio_tarjeta)
    etapa.inicio_real = dicen.inicio
    return True


def aplicar(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, campos: dict, motivo: str = "",
            hoy_si_falta: bool = True) -> None:
    """Le aplica a una etapa los campos que vienen (los que no están no se tocan) y deja cada cambio en el historial.
    Reprogramar (cambiar una fecha que ya tenía valor) exige `motivo`; la primera estimación, no. Sin `hoy_si_falta`
    (la carga, una etapa nueva), cambiar el estado no completa fechas con hoy (_poner_estado)."""
    motivo = (motivo or "").strip()[:MAX_MOTIVO]

    def poner(campo: str, nuevo) -> None:
        viejo = getattr(etapa, campo)
        if nuevo != viejo:
            _anotar(db, q, proyecto, etapa, campo, viejo, nuevo, motivo)
            setattr(etapa, campo, nuevo)

    if "titulo" in campos and campos["titulo"] is not None:
        titulo = _texto(campos["titulo"], MAX_TITULO)
        if not titulo:
            raise ValueError("Falta el título de la etapa.")
        poner("titulo", titulo)
    if "nombre_corto" in campos:
        poner("nombre_corto", _texto(campos["nombre_corto"], MAX_NOMBRE_CORTO) or None)
    if "detalle" in campos:
        poner("detalle", str(campos["detalle"] or "").strip()[:MAX_DETALLE])
    if "orden" in campos and campos["orden"] is not None:
        poner("orden", int(campos["orden"]))
    if "pr" in campos:
        poner("pr", _pr(campos["pr"]))
    if "peso" in campos and campos["peso"] is not None:
        peso = int(campos["peso"])
        if not 1 <= peso <= 10:
            raise ValueError("El peso va de 1 a 10.")
        poner("peso", peso)
    if "esperando_a" in campos:
        poner("esperando_a", _texto(campos["esperando_a"], MAX_ESPERANDO) or None)
    for f in FECHAS:
        if f not in campos:
            continue
        nuevo, viejo = campos[f], getattr(etapa, f)
        if nuevo == viejo:
            continue
        if viejo is not None and not motivo:
            raise FaltaMotivo(REPROGRAMAR)
        _anotar(db, q, proyecto, etapa, f, viejo, nuevo, motivo if viejo is not None else "")
        setattr(etapa, f, nuevo)
    if "porcentaje" in campos and campos["porcentaje"] is not None:
        poner("porcentaje", max(0, min(100, int(campos["porcentaje"]))))
    if "estado" in campos and campos["estado"] is not None and campos["estado"] != etapa.estado:
        _poner_estado(db, q, proyecto, etapa, campos["estado"], motivo, set(campos), hoy_si_falta=hoy_si_falta)
    if (etapa.inicio_estimado and etapa.fin_estimado and etapa.fin_estimado < etapa.inicio_estimado) or (
            etapa.inicio_real and etapa.fin_real and etapa.fin_real < etapa.inicio_real):
        raise ValueError(FECHAS_AL_REVES)
    etapa.actualizado_at = q.cuando


def mover_por_tarjetas(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, tarjetas, hoy_si_falta: bool = True,
                       respetar_lo_manual: bool = False) -> bool:
    """Mueve la etapa a lo que dicen sus tarjetas (lo_que_dicen, se_moveria) y, si ya arrancó sin inicio real, le pone
    el de las tarjetas. Si se descartaron todas, queda frenada esperando que alguien decida cómo sigue. Devuelve si
    cambió algo."""
    d = lo_que_dicen(tarjetas)
    if not se_moveria(etapa.estado, d.estado, respetar_lo_manual):
        cambio = _completar_inicio(db, q, proyecto, etapa, d)
        if cambio:
            etapa.actualizado_at = q.cuando
        return cambio
    if d.estado == "frenada":
        _anotar(db, q, proyecto, etapa, "esperando_a", etapa.esperando_a, d.esperando)
        etapa.esperando_a = d.esperando
    _poner_estado(db, q, proyecto, etapa, d.estado, "", set(), hoy_si_falta=hoy_si_falta, dicen=d)
    etapa.actualizado_at = q.cuando
    return True


async def proyecto_por_id(db, proyecto_id: int) -> Proyecto:
    proyecto = await db.get(Proyecto, proyecto_id) if 0 < proyecto_id <= MAX_ID else None
    if proyecto is None:
        raise NoExiste("Ese proyecto no está.")
    return proyecto


async def _etapa(db, etapa_id: int) -> tuple[Proyecto, ProyectoEtapa]:
    etapa = await db.get(ProyectoEtapa, etapa_id) if 0 < etapa_id <= MAX_ID else None
    if etapa is None:
        raise NoExiste("Esa etapa no está.")
    return await db.get(Proyecto, etapa.proyecto_id), etapa


async def crear_proyecto(db, q: Quien, clave: str, titulo: str, detalle: str = "", orden: int | None = None) -> Proyecto:
    clave = (clave or "").strip().lower()[:MAX_CLAVE]
    titulo = _texto(titulo, MAX_TITULO)
    if not clave or not titulo:
        raise ValueError("Falta la clave o el título del proyecto.")
    if await db.scalar(select(Proyecto.id).where(Proyecto.clave == clave)) is not None:
        raise YaExiste(f"Ya hay un proyecto con la clave «{clave}».")
    if orden is None:
        orden = int(await db.scalar(select(func.coalesce(func.max(Proyecto.orden), 0))) or 0) + 1
    proyecto = Proyecto(clave=clave, titulo=titulo, detalle=str(detalle or "").strip()[:MAX_DETALLE], orden=orden,
                        creado_por_id=q.quien_id, creado_at=q.cuando, actualizado_at=q.cuando)
    db.add(proyecto)
    await db.flush()
    _anotar(db, q, proyecto, None, "creado", None, titulo)
    return proyecto


async def cambiar_proyecto(db, q: Quien, proyecto_id: int, campos: dict) -> Proyecto:
    """El título, el detalle, el orden o archivarlo; cada cambio queda en el historial del proyecto."""
    proyecto = await proyecto_por_id(db, proyecto_id)

    def poner(campo: str, nuevo) -> None:
        viejo = getattr(proyecto, campo)
        if nuevo != viejo:
            _anotar(db, q, proyecto, None, campo, viejo, nuevo)
            setattr(proyecto, campo, nuevo)

    if campos.get("titulo") is not None:
        titulo = _texto(campos["titulo"], MAX_TITULO)
        if not titulo:
            raise ValueError("Falta el título del proyecto.")
        poner("titulo", titulo)
    if campos.get("detalle") is not None:
        poner("detalle", str(campos["detalle"]).strip()[:MAX_DETALLE])
    if campos.get("orden") is not None:
        poner("orden", int(campos["orden"]))
    if campos.get("archivado") is not None and campos["archivado"] != (proyecto.archivado_at is not None):
        _anotar(db, q, proyecto, None, "archivado", proyecto.archivado_at is not None, bool(campos["archivado"]))
        proyecto.archivado_at = q.cuando if campos["archivado"] else None
    proyecto.actualizado_at = q.cuando
    await db.flush()
    return proyecto


async def _proxima_etapa(db, proyecto: Proyecto) -> int:
    cuantas = int(await db.scalar(select(func.count(ProyectoEtapa.id)).where(ProyectoEtapa.proyecto_id == proyecto.id))
                  or 0)
    if cuantas >= MAX_ETAPAS:
        raise ValueError(f"Un proyecto tiene hasta {MAX_ETAPAS} etapas.")
    return int(await db.scalar(select(func.coalesce(func.max(ProyectoEtapa.orden), 0))
                                .where(ProyectoEtapa.proyecto_id == proyecto.id)) or 0) + 1


async def _lo_que_dicen_de(db, etapa: ProyectoEtapa) -> LoQueDicen:
    return lo_que_dicen((await _tarjetas_por_etapa(db, [etapa.id]))[etapa.id])


async def _estado_pedido(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, estado: str | None,
                         motivo: str) -> None:
    """El estado que pide una carga o una etapa nueva. Si sus tarjetas ya dicen algo, mandan ellas y el pedido no se
    aplica (no queda en el historial un paso que nunca pasó); volver de publicada sin motivo, tampoco. Lo que no se
    aplica queda en `q.sin_tocar` con el porqué."""
    if estado is None or estado == etapa.estado:
        return
    dicen = await _lo_que_dicen_de(db, etapa)
    if dicen.estado is not None:
        q.sin_tocar.append({"proyecto": proyecto.clave, "etapa": etapa.clave, "campo": "estado",
                            "por_que": f"lo dicen sus tarjetas ({etapa.estado})"})
        return
    if etapa.estado == "publicada" and not motivo:
        q.sin_tocar.append({"proyecto": proyecto.clave, "etapa": etapa.clave, "campo": "estado",
                            "por_que": "ya está publicada (para volver atrás hace falta el motivo)"})
        return
    aplicar(db, q, proyecto, etapa, {"estado": estado}, motivo, hoy_si_falta=False)


async def crear_etapa(db, q: Quien, proyecto: Proyecto, datos: dict) -> ProyectoEtapa:
    """Una etapa nueva del proyecto, con sus fechas, estado y tarjetas. Primero lo que se sabe (fechas, PR, qué
    espera), después las tarjetas (que la mueven: enganchar) y al final el estado pedido, solo si las tarjetas no
    dicen nada."""
    clave = (datos.get("clave") or "").strip().lower()[:MAX_CLAVE]
    titulo = _texto(datos.get("titulo"), MAX_TITULO)
    if not clave or not titulo:
        raise ValueError("Falta la clave o el título de la etapa.")
    if await db.scalar(select(ProyectoEtapa.id).where(ProyectoEtapa.proyecto_id == proyecto.id,
                                                      ProyectoEtapa.clave == clave)) is not None:
        raise YaExiste(f"El proyecto ya tiene una etapa «{clave}».")
    orden = datos.get("orden")
    if orden is None:
        orden = await _proxima_etapa(db, proyecto)
    else:
        await _proxima_etapa(db, proyecto)
    peso = int(datos.get("peso") or 1)
    if not 1 <= peso <= 10:
        raise ValueError("El peso va de 1 a 10.")
    # Lo que la describe va con la etapa (el historial dice «se sumó»); las fechas y el avance, con su línea.
    etapa = ProyectoEtapa(proyecto_id=proyecto.id, clave=clave, orden=int(orden), titulo=titulo, estado="en_fila",
                          porcentaje=0, peso=peso, detalle=str(datos.get("detalle") or "").strip()[:MAX_DETALLE],
                          nombre_corto=_texto(datos.get("nombre_corto"), MAX_NOMBRE_CORTO) or None,
                          pr=_pr(datos.get("pr")), esperando_a=_texto(datos.get("esperando_a"), MAX_ESPERANDO) or None,
                          creado_at=q.cuando, actualizado_at=q.cuando)
    db.add(etapa)
    await db.flush()
    _anotar(db, q, proyecto, etapa, "creada", None, titulo)
    motivo = datos.get("motivo") or ""
    resto = {k: v for k, v in datos.items() if k in (*FECHAS, "porcentaje")}
    aplicar(db, q, proyecto, etapa, resto, motivo, hoy_si_falta=False)
    if datos.get("tarjetas"):
        await enganchar(db, q, proyecto, etapa, datos["tarjetas"])
    await _estado_pedido(db, q, proyecto, etapa, datos.get("estado"), motivo)
    await db.flush()
    return etapa


async def cambiar_etapa(db, q: Quien, etapa_id: int, campos: dict, motivo: str = "") -> ProyectoEtapa:
    proyecto, etapa = await _etapa(db, etapa_id)
    aplicar(db, q, proyecto, etapa, campos, motivo)
    await db.flush()
    return etapa


async def enganchar(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, tarjeta_ids) -> None:
    """Engancha la etapa con esas tarjetas de la pizarra (las que tenía y no están, se desenganchan) y la mueve ya a
    lo que dicen (así la carga saca de la pizarra misma el estado y las fechas reales)."""
    ids = list(dict.fromkeys(int(i) for i in tarjeta_ids))
    if len(ids) > MAX_TARJETAS:
        raise ValueError(f"Una etapa se engancha con hasta {MAX_TARJETAS} tarjetas.")
    if any(not 0 < i <= MAX_ID for i in ids):
        raise ValueError("Esa tarjeta no existe en la pizarra.")
    existen = set((await db.execute(select(PizarraEscuadron.id).where(PizarraEscuadron.id.in_(ids)))).scalars().all()) \
        if ids else set()
    faltan = [i for i in ids if i not in existen]
    if faltan:
        raise ValueError("No están en la pizarra: " + ", ".join(f"#{i}" for i in faltan) + ".")
    actuales = sorted((await db.execute(select(ProyectoEtapaTarjeta.tarjeta_id)
                                        .where(ProyectoEtapaTarjeta.etapa_id == etapa.id))).scalars().all())
    if actuales != sorted(ids):
        await db.execute(delete(ProyectoEtapaTarjeta).where(ProyectoEtapaTarjeta.etapa_id == etapa.id))
        db.add_all([ProyectoEtapaTarjeta(etapa_id=etapa.id, tarjeta_id=i) for i in ids])
        _anotar(db, q, proyecto, etapa, "tarjetas", ",".join(map(str, actuales)) or None,
                ",".join(map(str, sorted(ids))) or None)
        etapa.actualizado_at = q.cuando
        await db.flush()
    tarjetas = (await _tarjetas_por_etapa(db, [etapa.id]))[etapa.id]
    # Las fechas salen de las tarjetas mismas (cuándo arrancaron, cuándo se publicaron); lo que no dicen, no se inventa.
    mover_por_tarjetas(db, q, proyecto, etapa, tarjetas, hoy_si_falta=False)
    await db.flush()


async def enganchar_etapa(db, q: Quien, etapa_id: int, tarjeta_ids) -> ProyectoEtapa:
    proyecto, etapa = await _etapa(db, etapa_id)
    await enganchar(db, q, proyecto, etapa, tarjeta_ids)
    return etapa


def _sin_lo_que_pide_motivo(q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, campos: dict, motivo: str) -> dict:
    """De una carga sobre una etapa que ya existe: sin motivo, una fecha que ya tenía otro valor no se pisa (queda en
    `q.sin_tocar`). Así la misma carga se puede correr de nuevo aunque la pizarra o una persona hayan cambiado algo."""
    if motivo:
        return campos
    limpios = {}
    for k, v in campos.items():
        if k in FECHAS and getattr(etapa, k) is not None and v != getattr(etapa, k):
            q.sin_tocar.append({"proyecto": proyecto.clave, "etapa": etapa.clave, "campo": k,
                                "por_que": f"ya tiene {_valor(getattr(etapa, k))} (para cambiarla hace falta el motivo)"})
            continue
        limpios[k] = v
    return limpios


async def cargar(db, q: Quien, proyectos: list[dict]) -> dict:
    """Crea o actualiza por clave (proyecto y etapa): se puede correr de nuevo sin duplicar nada y sin error. Lo que
    viene null (o no viene) no se toca; las tarjetas se enganchan y mueven la etapa (enganchar), y si dicen algo,
    mandan ellas sobre el estado de la carga; sin motivo, una fecha que ya estaba no se pisa. Devuelve qué cambió y
    qué no tocó (con el porqué). La ruta hace la prueba en seco deshaciendo todo al final."""
    if len(proyectos) > MAX_PROYECTOS_POR_CARGA:
        raise ValueError(f"Se cargan hasta {MAX_PROYECTOS_POR_CARGA} proyectos por vez.")
    claves = []
    for datos in proyectos:
        clave = (datos.get("clave") or "").strip().lower()
        proyecto = (await db.execute(select(Proyecto).where(Proyecto.clave == clave))).scalars().first()
        if proyecto is None:
            proyecto = await crear_proyecto(db, q, clave, datos.get("titulo") or "", datos.get("detalle") or "",
                                            datos.get("orden"))
        else:
            await cambiar_proyecto(db, q, proyecto.id, {k: datos.get(k) for k in ("titulo", "detalle", "orden")})
        etapas = datos.get("etapas") or []
        if len(etapas) > MAX_ETAPAS:
            raise ValueError(f"{clave}: un proyecto tiene hasta {MAX_ETAPAS} etapas.")
        for e in etapas:
            e_clave = (e.get("clave") or "").strip().lower()
            try:
                etapa = (await db.execute(select(ProyectoEtapa).where(
                    ProyectoEtapa.proyecto_id == proyecto.id, ProyectoEtapa.clave == e_clave))).scalars().first()
                if etapa is None:
                    await crear_etapa(db, q, proyecto, {k: v for k, v in e.items() if v is not None})
                else:
                    motivo = e.get("motivo") or ""
                    campos = {k: v for k, v in e.items()
                              if v is not None and k not in ("clave", "tarjetas", "motivo", "estado")}
                    aplicar(db, q, proyecto, etapa, _sin_lo_que_pide_motivo(q, proyecto, etapa, campos, motivo),
                            motivo, hoy_si_falta=False)
                    if e.get("tarjetas") is not None:
                        await enganchar(db, q, proyecto, etapa, e["tarjetas"])
                    await _estado_pedido(db, q, proyecto, etapa, e.get("estado"), motivo)
                    await db.flush()
            except FaltaMotivo as exc:
                raise FaltaMotivo(f"{clave} / {e_clave}: {exc}") from None
            except YaExiste:
                raise
            except ValueError as exc:
                raise ValueError(f"{clave} / {e_clave}: {exc}") from None
        claves.append(clave)
    return {"proyectos": claves, "cambios": list(q.cambios), "sin_tocar": list(q.sin_tocar)}


# ---------------------------------------------------------------------------
# El enganche con la pizarra: cuando una tarjeta cambia de estado, y al arrancar
# ---------------------------------------------------------------------------

async def _por_la_tarjeta(db, tarjeta, antes: str) -> int:
    etapas = (await db.execute(
        select(ProyectoEtapa).join(ProyectoEtapaTarjeta, ProyectoEtapaTarjeta.etapa_id == ProyectoEtapa.id)
        .where(ProyectoEtapaTarjeta.tarjeta_id == tarjeta.id)
    )).scalars().all()
    if not etapas:
        return 0
    q = Quien(origen="pizarra", tarjeta_id=tarjeta.id)
    tarjetas = await _tarjetas_por_etapa(db, [e.id for e in etapas])
    movidas = 0
    for etapa in etapas:
        proyecto = await db.get(Proyecto, etapa.proyecto_id)
        if tarjeta.estado == "descartado":
            _anotar(db, q, proyecto, etapa, "tarjetas", antes, "descartado", DESCARTADA.format(n=tarjeta.id))
        if mover_por_tarjetas(db, q, proyecto, etapa, tarjetas[etapa.id]):
            movidas += 1
    await db.flush()
    return movidas


async def al_cambiar_la_tarjeta(db, tarjeta, antes: str) -> None:
    """Lo llama escuadron_pizarra.cambiar() cuando una tarjeta cambia de estado. Corre en un savepoint: si el
    cronograma falla, se deshace solo lo suyo, queda un aviso en el log y la pizarra (y el publicador) siguen igual.
    La etapa queda desfasada (la pantalla lo dice) hasta el próximo cambio de la tarjeta o el próximo arranque."""
    try:
        async with db.begin_nested():
            await _por_la_tarjeta(db, tarjeta, antes)
    except Exception:  # noqa: BLE001 (el cronograma nunca traba la pizarra)
        logger.warning("cronograma: no pude mover las etapas de la tarjeta #%s", getattr(tarjeta, "id", "?"),
                       exc_info=True)
        try:
            await db.refresh(tarjeta)
        except Exception:  # noqa: BLE001
            pass


async def sincronizar(db) -> int:
    """Pone al día con sus tarjetas cada etapa enganchada de un proyecto sin archivar (las publicadas no se tocan):
    los estados y las fechas reales de la precarga (0128) y lo que se haya perdido si el enganche falló. Respeta lo
    frenado o en pausa a mano, salvo que las tarjetas digan publicada. Cada etapa en su savepoint: una que falla no
    frena a las demás. Devuelve cuántas cambió."""
    con_tarjetas = exists().where(ProyectoEtapaTarjeta.etapa_id == ProyectoEtapa.id)
    etapas = (await db.execute(
        select(ProyectoEtapa).join(Proyecto, Proyecto.id == ProyectoEtapa.proyecto_id)
        .where(Proyecto.archivado_at.is_(None), ProyectoEtapa.estado != "publicada", con_tarjetas)
        .order_by(ProyectoEtapa.id)
    )).scalars().all()
    if not etapas:
        return 0
    tarjetas = await _tarjetas_por_etapa(db, [e.id for e in etapas])
    movidas = 0
    for etapa in etapas:
        try:
            async with db.begin_nested():
                proyecto = await db.get(Proyecto, etapa.proyecto_id)
                if mover_por_tarjetas(db, Quien(origen="pizarra"), proyecto, etapa, tarjetas[etapa.id],
                                      hoy_si_falta=False, respetar_lo_manual=True):
                    movidas += 1
                await db.flush()
        except Exception:  # noqa: BLE001 (una etapa rota no frena a las demás)
            logger.warning("cronograma: no pude poner al día la etapa %s", etapa.id, exc_info=True)
    return movidas


async def al_arrancar() -> None:
    """Lo llama app/main.py al arrancar, con la base ya migrada: sincronizar, sin trabar el arranque nunca."""
    from app.core.database import AsyncSessionLocal  # noqa: PLC0415

    try:
        async with AsyncSessionLocal() as db:
            movidas = await sincronizar(db)
            await db.commit()
        if movidas:
            logger.info("cronograma: %d etapas al día con la pizarra", movidas)
    except Exception:  # noqa: BLE001
        logger.warning("cronograma: no pude ponerlo al día con la pizarra al arrancar", exc_info=True)
