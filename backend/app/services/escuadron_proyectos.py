"""Los proyectos de la oficina del Escuadrón y su cronograma (0126).

Ivan (22/12/2026): «tendríamos que armar un cronograma para ver cómo van los
proyectos, cuánto se demora, una línea de tiempo de progreso de cada proyecto
que estamos realizando, todo con seguimiento».

- Un proyecto tiene etapas. Cada etapa: fechas estimadas y reales (el día en
  Montevideo), estado, porcentaje y peso. «en_pausa» no cuenta.
- Una etapa se engancha con tarjetas de la pizarra. Cuando una tarjeta cambia
  de estado (escuadron_pizarra.cambiar), la etapa se mueve sola
  (al_cambiar_la_tarjeta): en curso, esperando a Ivan o publicada con la
  fecha real. Una etapa publicada nunca vuelve atrás sola.
- Cada cambio de fecha, estado, porcentaje o tarjetas queda en el historial,
  con su motivo y de dónde vino. Reprogramar (cambiar una fecha estimada que ya
  estaba o pisar una real) exige decir por qué.
- Lo ve quien entra a la oficina y es del equipo de Tienda (los títulos nombran
  personas y proyectos internos), un admin o la cuenta de agente; lo edita Ivan
  (o un admin) y la cuenta de agente de las rutinas.

Lo puro (porcentajes, atraso, el estado que dicen las tarjetas, el resumen de
una línea y los permisos) se prueba sin base: tests/test_proyectos_del_escuadron.py.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from sqlalchemy import delete, func, select

from app.core.alcance import URUGUAY, hoy_en_uruguay
from app.core.externos import es_externo
from app.models.pizarra_escuadron import PizarraEscuadron
from app.models.proyecto_escuadron import (
    CUENTAN, ESTADOS_DE_ETAPA, ORIGENES, Proyecto, ProyectoEtapa, ProyectoEtapaTarjeta, ProyectoHistorial,
)
from app.services.escuadron_pizarra import MAX_ID, es_admin, es_cuenta_de_agente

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

REPROGRAMAR = "Decí por qué se reprograma: el motivo queda en el historial."
SIN_ESPERA = "Decí qué espera la etapa frenada (a quién o qué)."
FECHAS_AL_REVES = "La fecha de fin no puede ser anterior a la de inicio."
NO_ES_UN_PR = "El PR es un link de GitHub."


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

def dia_de(momento: datetime | None) -> date | None:
    """El día en Montevideo de un momento (sin zona, se toma como UTC). Pura."""
    if momento is None:
        return None
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(URUGUAY).date()


def ddmm(d: date | None) -> str:
    return f"{d.day:02d}/{d.month:02d}" if d else ""


def _dias(n: int) -> str:
    return "1 día" if n == 1 else f"{n} días"


def porcentaje_de(estado: str, porcentaje: int | None, hechas: int = 0, vivas: int = 0) -> int:
    """El porcentaje de una etapa: publicada, 100; esperando a Ivan, 90 como mínimo; con varias tarjetas, nunca menos
    que las hechas sobre las que siguen vivas (sin las descartadas); lo demás, lo que puso quien edita, hasta 99 (el
    100 es estar publicada). Pura."""
    if estado == "publicada":
        return 100
    p = max(0, min(100, int(porcentaje or 0)))
    if vivas > 0:
        p = max(p, round(100 * hechas / vivas))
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


def estado_por_tarjetas(tarjetas) -> tuple[str | None, date | None]:
    """El estado que dicen las tarjetas de una etapa (cada una con estado, decision_hecha_at y actualizado_at), y el
    día real de fin si están todas hechas. Pura.

    - Todas las no descartadas en «hecho» (al menos una): publicada, el día de la última decisión hecha (o del último
      cambio, si no hubo decisión).
    - Alguna en curso: en_curso. Si no, alguna esperando a Ivan: para_ivan. Si no, alguna hecha pero no todas:
      en_curso.
    - Si no (todas anotadas, con el plan listo o aprobadas): None, no cambia nada.
    """
    vivas = [t for t in tarjetas if t.estado != "descartado"]
    if not vivas:
        return None, None
    if all(t.estado == "hecho" for t in vivas):
        dias = [dia_de(getattr(t, "decision_hecha_at", None) or getattr(t, "actualizado_at", None)) for t in vivas]
        dias = [d for d in dias if d is not None]
        return "publicada", (max(dias) if dias else None)
    estados = {t.estado for t in vivas}
    if "en_curso" in estados:
        return "en_curso", None
    if "para_ivan" in estados:
        return "para_ivan", None
    if "hecho" in estados:
        return "en_curso", None
    return None, None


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
    nombre_corto, titulo, fin_estimado y fin_real (date), atraso y esperando_a. El título, hasta los dos puntos
    («Clientes VIP: el pedido de…» → «Clientes VIP»). Pura.

    «Clientes VIP: 4 de 7 etapas publicadas, 63%, la etapa 4 en curso, se estima 23/12.»
    La etapa que se nombra: la primera en curso, la que espera a Ivan, la frenada o la que sigue en fila.
    """
    corto = (titulo or "").split(": ", 1)[0].strip() or titulo
    cuentan = [e for e in etapas if e["estado"] in CUENTAN]
    total = len(cuentan)
    if total == 0:
        en_pausa = len(etapas)
        return f"{corto}: en pausa." if en_pausa else f"{corto}: sin etapas cargadas todavía."
    publicadas = sum(1 for e in cuentan if e["estado"] == "publicada")
    if publicadas == total:
        fines = [e["fin_real"] for e in cuentan if e.get("fin_real")]
        cuando = f"terminado el {ddmm(max(fines))}" if fines else "terminado"
        return f"{corto}: {cuando} ({publicadas} de {total})."
    partes = [f"{corto}: {publicadas} de {total} etapas publicadas", f"{porcentaje_del_proyecto(cuentan)}%"]
    nombrada = (_primera(cuentan, "en_curso") or _primera(cuentan, "para_ivan") or _primera(cuentan, "frenada")
                or _primera(cuentan, "en_fila"))
    if nombrada is not None:
        n = _la(nombre_de(nombrada))
        if nombrada["estado"] == "en_curso":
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
    return ", ".join(partes) + "."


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

def _iso(d) -> str | None:
    return d.isoformat() if d is not None else None


def vista_de_etapa(e: ProyectoEtapa, tarjetas, hoy: date) -> dict:
    """Una etapa como la usan el resumen y la pantalla (fechas como date; _a_json las pasa a texto)."""
    vivas = [t for t in tarjetas if t.estado != "descartado"]
    hechas = sum(1 for t in vivas if t.estado == "hecho")
    prs: list[str] = []
    for pr in [e.pr, *(t.pr for t in tarjetas)]:
        if pr and pr not in prs:
            prs.append(pr)
    return {
        "id": e.id, "clave": e.clave, "orden": e.orden, "titulo": e.titulo, "nombre_corto": e.nombre_corto,
        "detalle": e.detalle or "", "estado": e.estado, "cuenta": e.estado in CUENTAN,
        "porcentaje": porcentaje_de(e.estado, e.porcentaje, hechas, len(vivas)), "peso": e.peso,
        "inicio_estimado": e.inicio_estimado, "fin_estimado": e.fin_estimado,
        "inicio_real": e.inicio_real, "fin_real": e.fin_real,
        "atraso": atraso_de(e.estado, e.inicio_estimado, e.fin_estimado, e.inicio_real, e.fin_real, hoy),
        "esperando_a": e.esperando_a, "pr": e.pr, "prs": prs,
        "tarjetas": [{"id": t.id, "titulo": t.titulo, "estado": t.estado, "pr": t.pr or None} for t in tarjetas],
    }


def vista_de_proyecto(p: Proyecto, etapas: list[dict]) -> dict:
    cuentan = [e for e in etapas if e["cuenta"]]
    publicadas = sum(1 for e in cuentan if e["estado"] == "publicada")
    estado = estado_del_proyecto(etapas)
    fines = [e["fin_estimado"] for e in cuentan if e["fin_estimado"]]
    inicios = [d for e in cuentan for d in (e["inicio_real"], e["inicio_estimado"]) if d]
    atrasos = [e["atraso"]["dias"] for e in cuentan if e["atraso"]["tipo"] in ("atrasada", "esperando", "no_arranco")]
    fines_reales = [e["fin_real"] for e in cuentan if e["fin_real"]]
    return {
        "id": p.id, "clave": p.clave, "titulo": p.titulo, "detalle": p.detalle or "", "orden": p.orden,
        "archivado": p.archivado_at is not None,
        "porcentaje": porcentaje_del_proyecto(cuentan), "publicadas": publicadas, "total": len(cuentan),
        "estado": estado, "inicio": min(inicios) if inicios else None, "fin_estimado": max(fines) if fines else None,
        "fin_real": max(fines_reales) if estado == "terminado" and fines_reales else None,
        "atrasadas": len(atrasos), "atraso_max": max(atrasos) if atrasos else 0,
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
    """Las etapas que esperan a Ivan: con la tarjeta que tiene que decidir en la pizarra (o el PR, si no tiene).
    Pura."""
    lista = []
    for p in proyectos:
        if p["archivado"]:
            continue
        for e in p["etapas"]:
            if e["estado"] != "para_ivan":
                continue
            tarjeta = next((t for t in e["tarjetas"] if t["estado"] == "para_ivan"), None)
            lista.append({"proyecto_id": p["id"], "proyecto": p["titulo"], "etapa_id": e["id"], "etapa": nombre_de(e),
                          "tarjeta_id": tarjeta["id"] if tarjeta else None,
                          "pr": (tarjeta or {}).get("pr") or (e["prs"][0] if e["prs"] else None)})
    return lista


_COLUMNAS_DE_TARJETA = (PizarraEscuadron.id, PizarraEscuadron.titulo, PizarraEscuadron.estado, PizarraEscuadron.pr,
                        PizarraEscuadron.decision_hecha_at, PizarraEscuadron.actualizado_at)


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
    fijas (proyectos, etapas y tarjetas), sin una por etapa."""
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
    return _a_json({"hoy": hoy, "puede_editar": puede_editar(usuario), "esperando_a_ivan": esperando_a_ivan(vistas),
                    "proyectos": vistas})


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
        "hoy": hoy, "puede_editar": puede_editar(usuario),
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
    devuelve)."""
    origen: str
    quien_id: int | None = None
    tarjeta_id: int | None = None
    cuando: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    cambios: list = field(default_factory=list)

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
    return v.isoformat() if isinstance(v, date) else str(v)[:200]


def _anotar(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa | None, campo: str, antes, despues,
            motivo: str = "", tarjeta_id: int | None = None) -> None:
    db.add(ProyectoHistorial(
        proyecto_id=proyecto.id if proyecto is not None else etapa.proyecto_id, etapa_id=etapa.id if etapa else None,
        cuando=q.cuando, campo=campo, antes=_valor(antes), despues=_valor(despues),
        motivo=(motivo or "").strip()[:MAX_MOTIVO], origen=q.origen, quien_id=q.quien_id,
        tarjeta_id=tarjeta_id or q.tarjeta_id))
    q.cambios.append({"proyecto": proyecto.clave if proyecto is not None else None,
                      "etapa": etapa.clave if etapa is not None else None,
                      "campo": campo, "antes": _valor(antes), "despues": _valor(despues)})


def _pr(valor) -> str | None:
    pr = str(valor or "").strip()[:MAX_PR]
    if pr and not pr.startswith("https://github.com/"):
        raise ValueError(NO_ES_UN_PR)
    return pr or None


def _poner_estado(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, nuevo: str, motivo: str,
                  fechas_dadas: set, fin: date | None = None, hoy_si_falta: bool = True) -> None:
    """Pasa la etapa a otro estado, con lo que eso trae: en curso, el inicio real (si estaba vacío); publicada, el fin
    real (el de las tarjetas o hoy, si estaba vacío). Salir de publicada borra el fin real: hace falta el motivo.

    Con `hoy_si_falta` (lo que pasa ahora: la tarjeta que cambia, una persona que la mueve), lo que falta es hoy. Sin
    él (la carga, una etapa nueva, enganchar tarjetas que ya venían andando), lo que no se sabe queda vacío: el fin
    real sale solo de las tarjetas y el inicio no se inventa."""
    if nuevo not in ESTADOS_DE_ETAPA:
        raise ValueError("Ese estado no existe en el cronograma.")
    viejo = etapa.estado
    if nuevo == "frenada" and not (etapa.esperando_a or "").strip():
        raise ValueError(SIN_ESPERA)
    if viejo == "publicada" and etapa.fin_real is not None and "fin_real" not in fechas_dadas:
        if not motivo:
            raise FaltaMotivo(REPROGRAMAR)
        _anotar(db, q, proyecto, etapa, "fin_real", etapa.fin_real, None, motivo)
        etapa.fin_real = None
    _anotar(db, q, proyecto, etapa, "estado", viejo, nuevo, motivo)
    etapa.estado = nuevo
    if nuevo == "en_curso" and etapa.inicio_real is None and "inicio_real" not in fechas_dadas and hoy_si_falta:
        _anotar(db, q, proyecto, etapa, "inicio_real", None, q.hoy)
        etapa.inicio_real = q.hoy
    dia = fin or (q.hoy if hoy_si_falta else None)
    if nuevo == "publicada" and etapa.fin_real is None and "fin_real" not in fechas_dadas and dia is not None:
        if etapa.inicio_real is not None and dia < etapa.inicio_real:
            raise ValueError(f"Se publicó el {ddmm(dia)}, antes de su inicio real ({ddmm(etapa.inicio_real)}): "
                             "revisá las fechas.")
        _anotar(db, q, proyecto, etapa, "fin_real", None, dia)
        etapa.fin_real = dia


def _normalizar_porcentaje(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, antes: int, motivo: str = "") -> None:
    """El porcentaje guardado sigue las reglas del estado (porcentaje_de, sin las tarjetas) y, si cambió, queda en
    el historial una sola vez."""
    etapa.porcentaje = porcentaje_de(etapa.estado, etapa.porcentaje)
    if etapa.porcentaje != antes:
        _anotar(db, q, proyecto, etapa, "porcentaje", antes, etapa.porcentaje, motivo)


def aplicar(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, campos: dict, motivo: str = "",
            hoy_si_falta: bool = True) -> None:
    """Le aplica a una etapa los campos que vienen (los que no están no se tocan) y deja cada cambio en el historial.
    Reprogramar (cambiar una fecha que ya tenía valor) exige `motivo`; la primera estimación, no. Sin `hoy_si_falta`
    (la carga, una etapa nueva), cambiar el estado no completa fechas con hoy (_poner_estado)."""
    motivo = (motivo or "").strip()[:MAX_MOTIVO]
    p0 = etapa.porcentaje
    if "titulo" in campos and campos["titulo"] is not None:
        titulo = _texto(campos["titulo"], MAX_TITULO)
        if not titulo:
            raise ValueError("Falta el título de la etapa.")
        if titulo != etapa.titulo:
            _anotar(db, q, proyecto, etapa, "titulo", etapa.titulo, titulo, motivo)
            etapa.titulo = titulo
    if "nombre_corto" in campos:
        etapa.nombre_corto = _texto(campos["nombre_corto"], MAX_NOMBRE_CORTO) or None
    if "detalle" in campos:
        etapa.detalle = str(campos["detalle"] or "").strip()[:MAX_DETALLE]
    if "orden" in campos and campos["orden"] is not None:
        etapa.orden = int(campos["orden"])
    if "pr" in campos:
        etapa.pr = _pr(campos["pr"])
    if "peso" in campos and campos["peso"] is not None and int(campos["peso"]) != etapa.peso:
        peso = int(campos["peso"])
        if not 1 <= peso <= 10:
            raise ValueError("El peso va de 1 a 10.")
        _anotar(db, q, proyecto, etapa, "peso", etapa.peso, peso, motivo)
        etapa.peso = peso
    if "esperando_a" in campos:
        espera = _texto(campos["esperando_a"], MAX_ESPERANDO) or None
        if espera != etapa.esperando_a:
            _anotar(db, q, proyecto, etapa, "esperando_a", etapa.esperando_a, espera, motivo)
            etapa.esperando_a = espera
    dadas = {f for f in FECHAS if f in campos}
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
        etapa.porcentaje = max(0, min(100, int(campos["porcentaje"])))
    if "estado" in campos and campos["estado"] is not None and campos["estado"] != etapa.estado:
        _poner_estado(db, q, proyecto, etapa, campos["estado"], motivo, dadas, hoy_si_falta=hoy_si_falta)
    if (etapa.inicio_estimado and etapa.fin_estimado and etapa.fin_estimado < etapa.inicio_estimado) or (
            etapa.inicio_real and etapa.fin_real and etapa.fin_real < etapa.inicio_real):
        raise ValueError(FECHAS_AL_REVES)
    _normalizar_porcentaje(db, q, proyecto, etapa, p0, motivo)
    etapa.actualizado_at = q.cuando


def mover_por_tarjetas(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, tarjetas, hoy_si_falta: bool = True) -> bool:
    """Mueve la etapa al estado que dicen sus tarjetas (estado_por_tarjetas). Una publicada no vuelve atrás sola; lo que
    viene de las tarjetas le gana a un «frenada» o «en pausa» puesto a mano (quiere decir que se está trabajando).
    Devuelve si cambió."""
    if etapa.estado == "publicada":
        return False
    nuevo, fin = estado_por_tarjetas(tarjetas)
    if nuevo is None or nuevo == etapa.estado:
        return False
    p0 = etapa.porcentaje
    _poner_estado(db, q, proyecto, etapa, nuevo, "", set(), fin, hoy_si_falta)
    _normalizar_porcentaje(db, q, proyecto, etapa, p0)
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
    proyecto = await proyecto_por_id(db, proyecto_id)
    if campos.get("titulo") is not None:
        titulo = _texto(campos["titulo"], MAX_TITULO)
        if not titulo:
            raise ValueError("Falta el título del proyecto.")
        if titulo != proyecto.titulo:
            _anotar(db, q, proyecto, None, "titulo", proyecto.titulo, titulo)
            proyecto.titulo = titulo
    if campos.get("detalle") is not None:
        proyecto.detalle = str(campos["detalle"]).strip()[:MAX_DETALLE]
    if campos.get("orden") is not None:
        proyecto.orden = int(campos["orden"])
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


async def crear_etapa(db, q: Quien, proyecto: Proyecto, datos: dict) -> ProyectoEtapa:
    """Una etapa nueva del proyecto, con sus fechas, estado y tarjetas (las tarjetas la mueven ya: enganchar)."""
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
    etapa = ProyectoEtapa(proyecto_id=proyecto.id, clave=clave, orden=int(orden), titulo=titulo, estado="en_fila",
                          porcentaje=0, peso=1, detalle="", creado_at=q.cuando, actualizado_at=q.cuando)
    db.add(etapa)
    await db.flush()
    _anotar(db, q, proyecto, etapa, "creada", None, titulo)
    resto = {k: v for k, v in datos.items() if k not in ("clave", "titulo", "orden", "tarjetas", "motivo")}
    aplicar(db, q, proyecto, etapa, resto, datos.get("motivo") or "", hoy_si_falta=False)
    if datos.get("tarjetas"):
        await enganchar(db, q, proyecto, etapa, datos["tarjetas"])
    await db.flush()
    return etapa


async def cambiar_etapa(db, q: Quien, etapa_id: int, campos: dict, motivo: str = "") -> ProyectoEtapa:
    proyecto, etapa = await _etapa(db, etapa_id)
    aplicar(db, q, proyecto, etapa, campos, motivo)
    await db.flush()
    return etapa


async def enganchar(db, q: Quien, proyecto: Proyecto, etapa: ProyectoEtapa, tarjeta_ids) -> None:
    """Engancha la etapa con esas tarjetas de la pizarra (las que tenía y no están, se desenganchan) y la mueve ya al
    estado que dicen (así la carga saca las fechas reales de la pizarra misma)."""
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
    # Al enganchar no se sabe desde cuándo venían andando: el fin real sale de las tarjetas, el inicio no se inventa.
    mover_por_tarjetas(db, q, proyecto, etapa, tarjetas, hoy_si_falta=False)
    await db.flush()


async def enganchar_etapa(db, q: Quien, etapa_id: int, tarjeta_ids) -> ProyectoEtapa:
    proyecto, etapa = await _etapa(db, etapa_id)
    await enganchar(db, q, proyecto, etapa, tarjeta_ids)
    return etapa


async def cargar(db, q: Quien, proyectos: list[dict]) -> dict:
    """Crea o actualiza por clave (proyecto y etapa): se puede correr de nuevo sin duplicar nada. Lo que viene null
    (o no viene) no se toca; las tarjetas se enganchan y mueven la etapa (enganchar). Devuelve qué cambió. La ruta
    hace la prueba en seco deshaciendo todo al final."""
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
                    campos = {k: v for k, v in e.items() if v is not None and k not in ("clave", "tarjetas", "motivo")}
                    aplicar(db, q, proyecto, etapa, campos, e.get("motivo") or "", hoy_si_falta=False)
                    if e.get("tarjetas") is not None:
                        await enganchar(db, q, proyecto, etapa, e["tarjetas"])
                    await db.flush()
            except FaltaMotivo as exc:
                raise FaltaMotivo(f"{clave} / {e_clave}: {exc}") from None
            except YaExiste:
                raise
            except ValueError as exc:
                raise ValueError(f"{clave} / {e_clave}: {exc}") from None
        claves.append(clave)
    return {"proyectos": claves, "cambios": list(q.cambios)}


# ---------------------------------------------------------------------------
# El enganche con la pizarra: cuando una tarjeta cambia de estado
# ---------------------------------------------------------------------------

DESCARTADA = "La tarjeta #{n} quedó descartada: la etapa no se mueve sola, lo decide una persona."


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
            continue
        if mover_por_tarjetas(db, q, proyecto, etapa, tarjetas[etapa.id]):
            movidas += 1
    await db.flush()
    return movidas


async def al_cambiar_la_tarjeta(db, tarjeta, antes: str) -> None:
    """Lo llama escuadron_pizarra.cambiar() cuando una tarjeta cambia de estado. Corre en un savepoint: si el
    cronograma falla, se deshace solo lo suyo, queda un aviso en el log y la pizarra (y el publicador) siguen igual."""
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
