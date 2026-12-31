"""Los precios de la competencia de la semana: el scrapeo de los lunes corre en el servidor.

Hasta el 08/12/2026 lo corría la rutina «📊 precios de la semana» desde la nube de Claude, y
FarmaShop y Botiga le contestan 403 a esas IP (desde el servidor contestan bien). Ahora:

- Los lunes a las 0:00 (hora de Montevideo; PRECIOS_SEMANA_HORA), o cuando un admin la pide, corre
  backend/scripts/precios_en_la_plataforma.py en un **proceso aparte**, con prioridad baja: en
  Render (1 CPU y 2 GB desde el 14/12/2026; antes, 0,1 CPU y 512 MB) si algo se pasa de memoria
  o de las 6 horas de tope
  (PRECIOS_SEMANA_TOPE_MIN), se corta ese proceso y no la API. Una corrida por vez, y nunca junto con la de las campañas (las dos son pesadas: la
  que llega segunda espera).
- Usa los mismos scripts que la nube (scrapeo_total, scrapeo_liviano, scrapeo_por_sucursal,
  subir_precios, veredicto_scrapeo y archivos_del_mail). Los Excel por cadena van al Drive del
  Escuadrón (subir_precios.py); lo demás (el resumen, el veredicto, los links, el bloque del mail y el
  Excel liviano), a scripts/almacen_precios.py: desde el 31/12/2026 el Drive del Escuadrón, «Core
  Tienda/Precios de la semana/» (antes, un bucket del Storage con la clave PRECIOS_S3_*). La base no
  se toca.
- Valentina lo baja con su cuenta (permiso `precios_semana.leer`, rutas en
  app/api/routes/precios_semana.py) y a las 7 manda el mail a pricing.
- En la oficina del Escuadrón se ve (14/12/2026): mientras corre, Valentina está trabajando; al
  terminar deja en su escritorio lo que bajó y, si alguna cadena no salió completa, un cartel
  (oficina_al_terminar). Contarlo nunca frena ni rompe la corrida.

Si a esa hora el servidor no estaba, corre apenas vuelve, pero solo dentro de su turno (de la hora
hasta que se cumple el tope: de 0 a 6, por defecto). Si se reinició en medio de la corrida (un
deploy), vuelve a correr una vez, también dentro del turno; si se corta de nuevo, no insiste (no sea
que la corrida sea la que lo tira). Si falla, no se repite sola: un admin puede pedirla y, si no, la
rutina la corre desde la nube como antes. Fuera del turno no arranca nunca sola (15/12/2026: un
reinicio a las 22:50 del lunes la volvió a lanzar cuando Valentina ya había mandado los precios).

Valentina figura trabajando recién cuando el script anotó en el Storage que arrancó, y solo
mientras corre en este proceso (escuadron.trabajos_parados). Si en ARRANQUE_S no lo anotó, está
trabada: se corta y queda «fallo» (15/12/2026: una quedó 6 horas abierta sin escribir nada).
"""
from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

PERMISO = "precios_semana.leer"
SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
SCRIPT = SCRIPTS / "precios_en_la_plataforma.py"
DIA, MINUTO = 0, 0  # los lunes, a la hora de PRECIOS_SEMANA_HORA (las 0, por defecto)
MARGEN_MIN = 10  # el script se ordena para terminar antes del tope: le queda para guardar y limpiar
_UY = ZoneInfo("America/Montevideo")
FINALES = ("terminada", "fallo")
MAX_INTENTOS = 2  # una cortada por un reinicio vuelve a correr una vez
CORTADA = "se cortó: el servidor se reinició durante la corrida"
ESPERA_OTRA_S = 300  # si está corriendo la de las campañas, se vuelve a mirar a los 5 minutos
ARRANQUE_S = 300  # si en 5 minutos el script no anotó que arrancó, está trabado: se corta
MIRAR_ARRANQUE_S = 10  # cada cuánto se mira si ya anotó que arrancó
QUE_HACE = "Bajando los precios de la competencia de la semana"

# La corrida en curso en este proceso (Render corre un solo proceso de la API): {"fecha", "inicio", "por"}
# y, cuando el script anotó que arrancó, "arranco".
_en_curso: dict = {}
_tareas: set[asyncio.Task] = set()
_automatica = {"activa": False}  # si corre el loop de los lunes en este proceso


class YaHayUnaCorrida(Exception):
    """Ya hay una corrida de los precios, o una de las campañas (no van las dos juntas)."""


def almacen_modulo():
    """scripts/almacen_precios.py (va en la imagen del servidor: el Dockerfile copia todo backend/)."""
    if str(SCRIPTS) not in sys.path:
        sys.path.append(str(SCRIPTS))
    import almacen_precios  # noqa: PLC0415
    return almacen_precios


def almacen():
    return almacen_modulo().abrir()


def hora() -> int:
    from app.core.config import settings  # noqa: PLC0415

    return settings.PRECIOS_SEMANA_HORA


def tope_s() -> int:
    """El tope de la corrida entera, en segundos (PRECIOS_SEMANA_TOPE_MIN; 6 horas por defecto)."""
    from app.core.config import settings  # noqa: PLC0415

    return settings.PRECIOS_SEMANA_TOPE_MIN * 60


def hoy_uy(ahora: datetime | None = None) -> str:
    return (ahora or datetime.now(timezone.utc)).astimezone(_UY).date().isoformat()


def otra_corrida_pesada() -> str | None:
    """Si está corriendo la de las campañas (las dos juntas no entran en la memoria del servidor)."""
    from app.services import campanas_competencia  # noqa: PLC0415

    return "la de las campañas de la competencia" if campanas_competencia.corriendo() else None


# --------------------------------------------------------------------------- cuándo

def es_dia(d: date) -> bool:
    return d.weekday() == DIA


def turno_de(ahora: datetime) -> datetime:
    return ahora.astimezone(_UY).replace(hour=hora(), minute=MINUTO, second=0, microsecond=0)


def que_toca(ahora: datetime, guardado: dict, en_curso: bool) -> tuple[datetime, int]:
    """Cuándo corre la de hoy y con qué intento. Una que quedó «corriendo» sin proceso (el servidor
    se reinició en el medio) vuelve a correr con el intento siguiente; pasado MAX_INTENTOS, hoy ya
    no corre. Pura."""
    cortada = guardado.get("estado") == "corriendo" and not en_curso
    intento = int(guardado.get("intento") or 1) + 1 if cortada else 1
    hecho = guardado.get("estado") in FINALES or (cortada and intento > MAX_INTENTOS)
    return cuando_correr(ahora, hecho), intento


def ventana() -> timedelta:
    """Hasta cuándo puede arrancar sola la de los lunes, contado desde su hora: lo que dura su tope
    (de 0 a 6, por defecto; a las 7 Valentina ya mandó el mail con lo que haya)."""
    return timedelta(seconds=tope_s())


def en_su_turno(ahora: datetime) -> bool:
    """Si es lunes y todavía no pasó su turno (antes de la hora, o dentro de la ventana). Pura."""
    turno = turno_de(ahora)
    return es_dia(turno.date()) and ahora < turno + ventana()


def cuando_correr(ahora: datetime, hecho_hoy: bool) -> datetime:
    """La próxima corrida: el lunes a la hora de PRECIOS_SEMANA_HORA (las 0) de Uruguay. Si la de hoy (lunes) no corrió (el
    servidor estaba caído o se reinició), ya, pero solo dentro de su turno: pasado, el lunes que viene. Pura."""
    turno = turno_de(ahora)
    if es_dia(turno.date()):
        if ahora < turno:
            return turno
        if not hecho_hoy and ahora < turno + ventana():
            return ahora
    siguiente = turno + timedelta(days=1)
    while not es_dia(siguiente.date()):
        siguiente += timedelta(days=1)
    return siguiente


# --------------------------------------------------------------------------- estado

def estado_guardado(fecha: str, a=None) -> dict | None:
    return (a or almacen()).leer_json(almacen_modulo().clave(fecha, "estado"))


def guardar_estado(fecha: str, estado: dict) -> None:
    almacen().guardar_json(almacen_modulo().clave(fecha, "estado"), estado)


def estado(fecha: str, ahora: datetime | None = None) -> dict:
    """Cómo está la corrida de ese día: «corriendo», «terminada», «fallo», «esperando» (todavía no
    es la hora) o «sin corrida». Lo que dice el Storage, corregido con lo que pasa en este proceso."""
    ahora = ahora or datetime.now(timezone.utc)
    a = almacen()
    guardado = estado_guardado(fecha, a) or {}
    storage = "ok" if a.hay_storage else "sin storage"
    if _en_curso.get("fecha") == fecha:
        return {**guardado, "fecha": fecha, "estado": "corriendo", "inicio": _en_curso.get("inicio"),
                "lanzada": lanzada_por(_en_curso.get("por")), "arranco": bool(_en_curso.get("arranco")),
                "storage": storage}
    hoy_toca = (_automatica["activa"] and hoy_uy(ahora) == fecha and es_dia(date.fromisoformat(fecha))
                and en_su_turno(ahora))
    if guardado.get("estado") == "corriendo":
        # Quedó «corriendo» de un proceso que ya no está (el servidor se reinició en el medio).
        if hoy_toca and int(guardado.get("intento") or 1) < MAX_INTENTOS:
            return {"fecha": fecha, "estado": "esperando", "storage": storage,
                    "aviso": f"{CORTADA}: vuelve a correr sola",
                    "proxima": ahora.astimezone(_UY).isoformat(timespec="minutes")}
        guardado = {**guardado, "estado": "fallo", "error": CORTADA}
    if guardado.get("estado") in FINALES:
        return {"storage": storage, **guardado}
    if hoy_toca:
        # Hoy toca: a la hora o, si ya pasó, apenas se pueda.
        proxima = cuando_correr(ahora, False)
        return {"fecha": fecha, "estado": "esperando", "storage": storage,
                "proxima": proxima.astimezone(_UY).isoformat(timespec="minutes")}
    return {"fecha": fecha, "estado": "sin corrida", "storage": storage}


def corriendo() -> dict | None:
    return dict(_en_curso) if _en_curso else None


def corriendo_de_verdad() -> bool:
    """Si hay una corrida en este proceso y el script ya anotó que arrancó (la oficina muestra a
    Valentina trabajando solo así)."""
    return bool(_en_curso.get("arranco"))


def lanzada_por(por: str | None) -> str:
    """Quién la lanzó, sin el mail del admin (el estado lo ve la cuenta de Valentina). Pura."""
    return "a pedido de un admin" if str(por or "").startswith("a pedido") else "sola (la de los lunes)"


def ya_arranco(guardado: dict, desde: datetime) -> bool:
    """Si el script ya anotó que arrancó esta corrida: su «inicio» es de `desde` en adelante. Pura."""
    try:
        inicio = datetime.fromisoformat(str(guardado.get("inicio") or ""))
    except ValueError:
        return False
    return inicio.tzinfo is not None and inicio >= desde


# --------------------------------------------------------------------------- correr

async def _proceso(fecha: str, intento: int = 1, tope_min: float = 180):
    """El proceso de la corrida (aparte en las pruebas). En su propio grupo: si pasa el tope se corta
    con todo lo que lanzó (cada cadena y cada paso van en un proceso hijo suyo)."""
    log = Path(tempfile.gettempdir()) / f"precios-{fecha}.log"
    salida = open(log, "wb")  # noqa: SIM115  (lo cierra correr_proceso)
    proc = await asyncio.create_subprocess_exec(
        sys.executable, str(SCRIPT), "--fecha", fecha, "--intento", str(intento),
        "--tope-min", str(max(10, int(tope_min) - MARGEN_MIN)), cwd=str(SCRIPTS),
        stdout=salida, stderr=asyncio.subprocess.STDOUT, start_new_session=(os.name == "posix"))
    return proc, salida


def _cortar(proc) -> None:
    try:
        if os.name == "posix" and getattr(proc, "pid", None):
            os.killpg(proc.pid, signal.SIGKILL)
            return
    except (ProcessLookupError, PermissionError, OSError):
        pass
    proc.kill()


async def _leer_estado(fecha: str) -> dict:
    try:
        return await asyncio.to_thread(estado_guardado, fecha) or {}
    except Exception as e:  # noqa: BLE001  (si el Storage no contesta, el script tampoco puede anotar)
        logger.info("precios_semana: no se pudo leer el estado (%s)", type(e).__name__)
        return {}


async def _esperar_arranque(fecha: str, desde: datetime, espera: asyncio.Future, plazo: float) -> bool:
    """Espera a que el script anote en el Storage que arrancó (True), a que termine o a que pase el
    plazo (False)."""
    fin = asyncio.get_running_loop().time() + plazo
    while True:
        if ya_arranco(await _leer_estado(fecha), desde):
            return True
        resta = fin - asyncio.get_running_loop().time()
        if espera.done() or resta <= 0:
            return False
        await asyncio.wait({espera}, timeout=min(MIRAR_ARRANQUE_S, resta))


async def correr_proceso(fecha: str, tope: float | None = None, intento: int = 1, al_arrancar=None,
                         plazo_arranque: float | None = None) -> dict:
    """Corre la de la semana y devuelve cómo terminó. Si en `plazo_arranque` (ARRANQUE_S) no anotó
    que arrancó, o si se pasa del tope (en segundos), se corta. `al_arrancar`: lo que se hace apenas
    anotó que arrancó (contarlo en la oficina)."""
    tope = tope or tope_s()
    plazo = min(ARRANQUE_S if plazo_arranque is None else plazo_arranque, tope)
    reloj = asyncio.get_running_loop().time
    t0 = reloj()
    desde = datetime.now(_UY).replace(microsecond=0)
    proc, salida = await _proceso(fecha, intento, tope / 60)
    espera = asyncio.ensure_future(proc.wait())
    codigo, motivo = None, ""
    try:
        if await _esperar_arranque(fecha, desde, espera, plazo):
            if al_arrancar is not None:
                await al_arrancar()
        elif not espera.done():
            motivo = (f"no arrancó en {int(plazo // 60)} minutos (no pudo anotar en el Storage que empezaba) "
                      "y se cortó") if plazo < tope else ""
        if not motivo:
            try:
                codigo = await asyncio.wait_for(espera, timeout=max(0.01, tope - (reloj() - t0)))
            except asyncio.TimeoutError:
                motivo = f"se pasó del tope de {int(tope // 60)} minutos y se cortó"
        if motivo:
            espera.cancel()
            _cortar(proc)
            await proc.wait()
    finally:
        espera.cancel()
        salida.close()
    final = await _leer_estado(fecha)
    if motivo:
        final = {"fecha": fecha, "estado": "fallo", "error": motivo}
    elif codigo != 0 or final.get("estado") != "terminada":
        if final.get("estado") != "fallo":
            final = {"fecha": fecha, "estado": "fallo", "error": f"el proceso terminó con código {codigo}"}
    else:
        return final
    final["fin"] = datetime.now(_UY).isoformat(timespec="seconds")
    await asyncio.to_thread(guardar_estado, fecha, final)
    return final


# --------------------------------------------------------------------------- en la oficina

# Lo del veredicto que no es para un cartel: salió, o ya se sabe por qué no (CONOCIDOS), o se corrió
# con tope de páginas para probar.
SIN_CARTEL = ("COMPLETA", "YA CONOCIDO", "LIMITADA")


def oficina_al_empezar() -> dict:
    """Valentina, trabajando mientras corre (como mucho, el tope de la corrida)."""
    from app.services import escuadron  # noqa: PLC0415

    return {"estado": "trabajando", "que_hace": QUE_HACE,
            "minutos": max(1, min(tope_s() // 60, escuadron.MAX_MINUTOS))}


def oficina_al_terminar(final: dict) -> dict:
    """Lo que Valentina deja en su escritorio cuando termina la corrida de los lunes: lo que bajó
    (no hay una pantalla de los precios de la semana: el enlace va vacío) y, si alguna cadena no salió
    completa por algo que no se sabe (HAY QUE ARREGLAR, NO CORRIÓ, NO ES DEL CÓDIGO), el cartel con
    cuáles. Si falló, solo el cartel. Pura."""
    if final.get("estado") != "terminada":
        error = str(final.get("error") or "no terminó")
        return {"estado": "descansando", "que_hace": "", "minutos": 1,
                "alerta": f"Los precios de la semana no se pudieron bajar: {error}"}
    total = final.get("total_productos")
    cuanto = f": {total:,} productos".replace(",", ".") if isinstance(total, int) and total > 0 else ""
    faltan = [str(c) for c, r in (final.get("resultados") or {}).items() if c and r not in SIN_CARTEL]
    return {"estado": "descansando", "que_hace": "", "minutos": 1,
            "entrega": f"Bajé los precios de la competencia de la semana{cuanto}", "enlace": "",
            "alerta": f"No salieron completas: {', '.join(faltan)}" if faltan else ""}


async def _a_la_oficina(datos) -> None:
    """Lo cuenta en la oficina del Escuadrón, como Valentina. Nunca frena la corrida."""
    try:
        from app.services import escuadron  # noqa: PLC0415

        await escuadron.contar_desde_el_servidor("valentina", **(datos() if callable(datos) else datos))
    except Exception as e:  # noqa: BLE001
        logger.info("precios_semana: no se pudo contar en la oficina (%s)", type(e).__name__)


async def correr(fecha: str, por: str, intento: int = 1) -> dict:
    """Una corrida (una por vez en este proceso, y nunca junto con la de las campañas)."""
    if _en_curso:
        raise YaHayUnaCorrida(f"la de los precios del {_en_curso.get('fecha')}")
    otra = otra_corrida_pesada()
    if otra:
        raise YaHayUnaCorrida(otra)
    _en_curso.update({"fecha": fecha, "inicio": datetime.now(_UY).isoformat(timespec="seconds"), "por": por})
    try:
        logger.info("precios_semana: corrida del %s (%s)", fecha, por)

        async def al_arrancar():
            # Recién cuando el script anotó que arrancó: Valentina, trabajando.
            _en_curso["arranco"] = True
            logger.info("precios_semana: la corrida del %s arrancó", fecha)
            await _a_la_oficina(oficina_al_empezar)

        # De a un trabajo pesado por vez en el servidor (app/core/aparte.py): si
        # justo corre una tanda del chequeo diario, espera a que termine.
        from app.core import aparte  # noqa: PLC0415

        async with aparte.turno("los precios de la semana"):
            final = await correr_proceso(fecha, intento=intento, al_arrancar=al_arrancar)
        logger.info("precios_semana: corrida del %s %s %s", fecha, final.get("estado"), final.get("error") or "")
        await _a_la_oficina(oficina_al_terminar(final))
        return final
    except Exception as e:  # noqa: BLE001
        logger.error("precios_semana: la corrida del %s no se pudo lanzar: %s", fecha, type(e).__name__)
        final = {"fecha": fecha, "estado": "fallo", "error": f"no se pudo lanzar: {type(e).__name__}"}
        try:
            await asyncio.to_thread(guardar_estado, fecha, final)
        except Exception:  # noqa: BLE001
            pass
        await _a_la_oficina(oficina_al_terminar(final))
        return final
    finally:
        _en_curso.clear()


def iniciar(fecha: str, por: str) -> None:
    """La corrida en segundo plano (para «correr ahora»). YaHayUnaCorrida si hay una en curso (de los
    precios o de las campañas)."""
    if _en_curso:
        raise YaHayUnaCorrida(f"la de los precios del {_en_curso.get('fecha')}")
    otra = otra_corrida_pesada()
    if otra:
        raise YaHayUnaCorrida(otra)
    tarea = asyncio.create_task(correr(fecha, por))
    _tareas.add(tarea)
    tarea.add_done_callback(_tareas.discard)


async def run_precios_semana_loop() -> None:
    """Loop perpetuo: arranca con la API (si corre el mantenimiento) y corre la de cada lunes."""
    _automatica["activa"] = True
    try:
        await asyncio.sleep(120)  # que el servidor termine de arrancar
        while True:
            try:
                await _una_vuelta()
            except YaHayUnaCorrida:
                await asyncio.sleep(ESPERA_OTRA_S)
            except Exception as exc:  # noqa: BLE001
                logger.error("precios_semana: error en el loop: %s", type(exc).__name__)
                await asyncio.sleep(300)
    finally:
        _automatica["activa"] = False


async def _una_vuelta(ahora: datetime | None = None, dormir=asyncio.sleep) -> None:
    """Mira el estado de hoy y espera (una hora como mucho), corre, o deja como fallo la que se
    cortó dos veces. Si está corriendo la de las campañas, espera a que termine."""
    ahora = ahora or datetime.now(timezone.utc)
    hoy = hoy_uy(ahora)
    guardado = await asyncio.to_thread(estado_guardado, hoy) or {}
    cuando, intento = que_toca(ahora, guardado, bool(_en_curso))
    if intento > MAX_INTENTOS:
        await asyncio.to_thread(guardar_estado, hoy, {
            **guardado, "estado": "fallo", "error": f"{CORTADA}, dos veces: hoy no vuelve a correr",
            "fin": datetime.now(_UY).isoformat(timespec="seconds")})
        return
    espera = (cuando - ahora).total_seconds()
    if espera > 0:
        logger.info("precios_semana: próxima corrida el %s (en %.1f h)",
                    cuando.astimezone(_UY).strftime("%d/%m %H:%M"), espera / 3600)
        await dormir(min(espera, 3600))  # se vuelve a mirar cada hora como mucho
        return
    otra = otra_corrida_pesada()
    if otra:
        logger.info("precios_semana: espera a que termine %s", otra)
        await dormir(ESPERA_OTRA_S)
        return
    await correr(hoy, "la corrida de los lunes" if intento == 1 else "otra vez: la anterior se cortó", intento)
