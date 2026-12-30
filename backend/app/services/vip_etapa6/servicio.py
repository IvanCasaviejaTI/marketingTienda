"""La etapa 6 de Clientes VIP del lado de la API: cuándo se calcula lo pesado (quiénes serían VIP hoy y Loyalty), su
estado y la revisión de cada hora. Sin numpy.

- Al terminar la carga de la venta de todos los clientes (o de Loyalty) y al guardar la regla, se agenda el trabajo
  aparte (`despues_de_una_carga`) y la respuesta vuelve enseguida.
- El trabajo (app/jobs/vip_etapa6.py) corre con aparte.turno (nunca junto con los resúmenes de la etapa 2, los precios
  o las campañas), con prioridad baja y su vigilante de memoria.
- Cada hora (desde el ciclo de los resúmenes VIP, vip_resumenes/servicio.run_resumenes_vip_loop) se revisa: si cambió
  la huella de lo que usa un cálculo (la carga, la lista VIP, la regla), se vuelve a lanzar. Uno que falló no se relanza
  solo hasta que cambien los datos.
- El estado de cada cálculo queda en vip_calculo (pendiente, corriendo, lista o fallo, con el error, los segundos y el
  pico de MB). Uno «pendiente» o «corriendo» que este proceso no está corriendo (`_corriendo`: la API es un solo
  proceso) quedó trabado: lo cortó un reinicio de Render mientras esperaba su turno o corría, o el reintento por el
  código 98 volvió a dar 98. La revisión de cada hora lo vuelve a lanzar y, mientras tanto, `estado` lo da por
  «desactualizado» (no «calculando» para siempre).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core import aparte, memoria
from app.services.clientes_vip_alertas_reglas import VERSION as VERSION_ALERTAS

logger = logging.getLogger(__name__)

NOMBRE = "la etapa 6 de Clientes VIP"
MODULO = "app.jobs.vip_etapa6"
TOPE_S = 900
VERSION = 1
# Lo que usa cada cálculo: si cambia, se vuelve a calcular. El trabajo pone esta misma huella en lo que guarda.
SQL_HUELLA = {
    "seleccion": f"""SELECT md5(concat_ws('|', {VERSION},
        (SELECT max(id) FROM vip_cargas_extra WHERE tipo = 'todos' AND estado = 'lista'),
        (SELECT concat_ws(',', count(*), max(id), sum(filas), max(terminada_at)) FROM vip_cargas),
        (SELECT huella FROM vip_calculo WHERE clave = 'regla:seleccion')))""",
    "loyalty": f"""SELECT md5(concat_ws('|', {VERSION},
        (SELECT max(id) FROM vip_cargas_extra WHERE tipo = 'loyalty' AND estado = 'lista'),
        (SELECT concat_ws(',', count(*), max(id), sum(filas), max(terminada_at)) FROM vip_cargas)))""",
    # Las alertas (30/12/2026) dependen de lo cargado, de sus reglas y del mes de hoy: el 1° cierra un mes más.
    "alertas": f"""SELECT md5(concat_ws('|', {VERSION}, {VERSION_ALERTAS},
        to_char(now() AT TIME ZONE 'America/Montevideo', 'YYYY-MM'),
        (SELECT concat_ws(',', count(*), max(id), sum(filas), max(terminada_at)) FROM vip_cargas),
        (SELECT concat_ws(',', count(*), max(mes)) FROM vip_clientes, (SELECT max(mes) AS mes FROM vip_cliente_mes) x)))""",
}
TIPO_DE = {"seleccion": "todos", "loyalty": "loyalty"}
# Los que no salen de una carga de la etapa 6 sino de las compras de los clientes: hay que calcularlos si hay clientes.
DE_LAS_COMPRAS = ("alertas",)
SQL_HAY = {**{q: ("SELECT 1 FROM vip_cargas_extra WHERE tipo = :t AND estado = 'lista' LIMIT 1", {"t": t})
              for q, t in TIPO_DE.items()},
           # Mientras se sube un archivo, o si uno se cortó y nadie lo volvió a subir, no: mezclaría dos archivos. Se calcula
           # cuando termina (su /terminar lo pide).
           **{q: ("SELECT 1 WHERE EXISTS (SELECT 1 FROM vip_cliente_mes) AND NOT EXISTS (SELECT 1 FROM vip_cargas c, "
                  "json_array_elements_text(c.meses) m WHERE c.estado <> 'lista' AND NOT EXISTS (SELECT 1 FROM vip_cargas l, "
                  "json_array_elements_text(l.meses) k WHERE l.id > c.id AND l.estado = 'lista' AND k = m))", {})
              for q in DE_LAS_COMPRAS}}

_tareas: set[asyncio.Task] = set()
_corriendo: set[str] = set()
# Lo que se pidió calcular mientras ya corría (guardar la regla durante el cálculo de Selección): al terminar, se vuelve
# a lanzar enseguida. Antes se descartaba («ya_corre») y el trabajo en curso guardaba lo de la regla vieja hasta la
# revisión de cada hora.
_de_nuevo: set[str] = set()
VUELTAS_SEGUIDAS = 3


def _settings():
    from app.core.config import settings  # noqa: PLC0415

    return settings


def _sesion():
    from app.core.database import AsyncSessionLocal  # noqa: PLC0415

    return AsyncSessionLocal()


def _ahora():
    return datetime.now(timezone.utc)


async def _anotar(que: str, **campos) -> None:
    sets = ", ".join(f"{k} = :{k}" for k in campos)
    async with _sesion() as db:
        await db.execute(text(
            f"INSERT INTO vip_calculo (clave, estado) VALUES (:clave, :estado0) ON CONFLICT (clave) DO UPDATE SET {sets}"),
            {"clave": que, "estado0": campos.get("estado", "pendiente"), **campos})
        await db.commit()


async def huella_actual(db, que: str) -> str | None:
    return ((await db.execute(text(SQL_HUELLA[que]))).scalar() or "")[:32] or None


def _entrada(que: str) -> dict:
    s = _settings()
    return {"que": que, "tope_mb": int(getattr(s, "VIP_ETAPA6_TOPE_MB", 250)),
            "base_tope_mb": int(getattr(s, "BASE_TOPE_MB", 400))}


def _env() -> dict[str, str]:
    from app.services.vip_resumenes.servicio import ENV  # noqa: PLC0415

    return {**ENV, "DATABASE_URL": _settings().DATABASE_URL, "PYTHONIOENCODING": "utf-8"}


async def lanzar(que: str, motivo: str) -> str:
    """Corre el trabajo para `que` (seleccion, loyalty o alertas): espera su turno y anota cómo terminó. Devuelve el estado."""
    if que in _corriendo:
        _de_nuevo.add(que)
        return "ya_corre"
    _corriendo.add(que)
    try:
        await memoria.devolver()
        await _anotar(que, estado="pendiente", error=None)
        async with aparte.turno(NOMBRE):
            await _anotar(que, estado="corriendo")
            logger.info("vip_etapa6: %s (%s)", que, motivo)
            r = await aparte.correr(NOMBRE, MODULO, _entrada(que), tope_s=TOPE_S, env=_env())
        codigo, res = r["codigo"], r["resultado"] or {}
        if r["ok"]:
            if res.get("resultado") == "sin_datos":
                await _anotar(que, estado="lista", error=None)
            return "lista"
        if codigo == 98:
            await _anotar(que, estado="pendiente", error="cambiaron los datos mientras se leían: se vuelve a calcular")
            return "otra_vez"
        if codigo in (99, 137) or (codigo is not None and codigo < 0):
            error = "memoria: el trabajo pasó su tope de memoria y se cortó (la API siguió)"
        elif codigo is None:
            error = f"tiempo: pasó de {TOPE_S // 60} minutos y se cortó"
        elif codigo == 97:
            error = "la base está casi llena: no se guardó nada (BASE_TOPE_MB)"
        else:
            error = f"el trabajo terminó con error (código {codigo})"
        async with _sesion() as db:
            h = await huella_actual(db, que)
        await _anotar(que, estado="fallo", error=error[:400], huella=h, terminado_at=_ahora())
        logger.error("vip_etapa6: %s falló: %s", que, error)
        return "fallo"
    finally:
        _corriendo.discard(que)


async def _lanzar_sin_romper(que: str, motivo: str) -> None:
    try:
        r = await lanzar(que, motivo)
        if r == "ya_corre":
            return              # lo vuelve a lanzar el que está corriendo, al terminar (_de_nuevo)
        if r == "otra_vez":     # cambiaron los datos mientras se leían (98): una vez más
            await lanzar(que, motivo + " (otra vez)")
        # Si alguien pidió calcular mientras corría (guardó la regla, subió otro archivo), otra vuelta con lo nuevo.
        for _ in range(VUELTAS_SEGUIDAS):
            if que not in _de_nuevo:
                break
            _de_nuevo.discard(que)
            await lanzar(que, motivo + " (lo pidieron mientras corría)")
    except Exception as exc:  # noqa: BLE001  (calcular nunca rompe nada de la API)
        logger.error("vip_etapa6: %s no terminó (%s): %s", que, motivo, type(exc).__name__)
        try:
            await _anotar(que, estado="fallo", error=f"no terminó ({type(exc).__name__})", terminado_at=_ahora())
        except Exception:  # noqa: BLE001
            pass


async def despues_de_una_carga(que: str, motivo: str) -> None:
    """Agenda el cálculo y vuelve (la tarea de fondo de /terminar y de la regla)."""
    if not getattr(_settings(), "VIP_RESUMENES_AUTO", True):
        return
    tarea = asyncio.get_running_loop().create_task(_lanzar_sin_romper(que, motivo))
    _tareas.add(tarea)
    tarea.add_done_callback(_tareas.discard)


async def pendientes(db) -> list[str]:
    """Los cálculos cuya huella cambió (y tienen su carga): los que hay que lanzar. Uno que falló con la misma huella
    no (hasta que cambien los datos)."""
    salida = []
    for que, (sql, params) in SQL_HAY.items():
        try:
            async with db.begin_nested():
                hay = (await db.execute(text(sql), params)).first()
                if not hay:
                    continue
                h = await huella_actual(db, que)
                fila = (await db.execute(text("SELECT huella, estado FROM vip_calculo WHERE clave = :c"),
                                         {"c": que})).first()
        except SQLAlchemyError:
            return []                  # la 0131 todavía no corrió
        if fila is None or trabado(que, fila[1]) or (fila[0] != h and fila[1] not in ("pendiente", "corriendo")):
            salida.append(que)
    return salida


def trabado(que: str, estado_guardado: str | None) -> bool:
    """«pendiente» o «corriendo» en la base sin que este proceso lo esté corriendo: lo cortó un reinicio (o el
    reintento por el 98 volvió a dar 98). Nadie lo va a terminar: hay que volver a lanzarlo."""
    return estado_guardado in ("pendiente", "corriendo") and que not in _corriendo


async def revisar(motivo: str = "revisión") -> list[str]:
    """La revisión de cada hora: lanza lo que quedó desactualizado (de a uno, en orden)."""
    try:
        async with _sesion() as db:
            lista = await pendientes(db)
    except Exception as exc:  # noqa: BLE001
        logger.warning("vip_etapa6: la revisión no pudo leer la base (%s)", type(exc).__name__)
        return []
    for que in lista:
        await _lanzar_sin_romper(que, motivo)
    return lista


async def estado(db, que: str) -> dict:
    """En qué está un cálculo: falta (sin carga), pendiente, corriendo, lista, desactualizado o fallo."""
    try:
        async with db.begin_nested():
            fila = (await db.execute(text("SELECT huella, estado, error, segundos, pico_mb, terminado_at FROM vip_calculo "
                                          "WHERE clave = :c"), {"c": que})).first()
            h = await huella_actual(db, que)
    except SQLAlchemyError:
        return {"estado": "preparando"}
    if fila is None:
        return {"estado": "pendiente" if que in _corriendo else "falta"}
    est = fila[1]
    if (est == "lista" and fila[0] != h) or trabado(que, est):
        # Trabado: lo relanza la revisión de cada hora; mientras, lo guardado está desactualizado.
        est = "desactualizado"
    return {"estado": est, "error": fila[2], "segundos": round(fila[3]) if fila[3] is not None else None,
            "pico_mb": round(fila[4]) if fila[4] is not None else None,
            "terminado": fila[5].isoformat() if fila[5] else None}
