"""Trabajos aparte: lo pesado corre en un proceso propio, que al terminar le
devuelve toda su memoria al sistema. Y de a uno por vez.

Ivan, 14/12/2026: «se usa la memoria, se hace la tarea, se termina la tarea,
se libera la memoria». Python no le devuelve al sistema lo que libera: lo
guarda para volver a usarlo (memoria.py). Un trabajo pesado adentro de la API
deja su memoria arriba hasta el próximo reinicio, y la API va subiendo hasta
que Render la mata (512 MB: el 13 y el 14/12/2026, con el chequeo diario
adentro). En un proceso aparte, cuando el proceso termina, el sistema recupera
todo lo que usó, siempre.

De a uno por vez (`turno`): el chequeo diario, las campañas de la competencia
y los precios de los lunes nunca corren juntos. Así en el servidor hay, como
mucho, la API y un trabajo.

El trabajo es un módulo de Python (`python -m <modulo>`, desde backend/): lee
lo que necesita de la entrada (`leer_entrada`, un JSON), hace lo suyo (en la
base) y termina con `responder`, que deja en la última línea de la salida un
JSON con cómo le fue y su pico de memoria. Lo que va anotando (logging) sale
al registro de la API como siempre, con su nombre: en `render logs`, buscar
«aparte:» para ver cada trabajo, cuánto usó y cómo quedó la API.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import signal
import sys
import time
import weakref
from pathlib import Path
from typing import Any

from app.core import memoria

log = logging.getLogger(__name__)

# backend/: desde ahí `python -m app.jobs.<trabajo>` encuentra el paquete app.
BACKEND = Path(__file__).resolve().parents[2]

# Un candado por loop de asyncio (en las pruebas cada asyncio.run trae el suyo).
_candados: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock]" = weakref.WeakKeyDictionary()
_ocupado: dict[str, Any] = {}


def _candado() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    candado = _candados.get(loop)
    if candado is None:
        candado = _candados[loop] = asyncio.Lock()
    return candado


def ocupado() -> str | None:
    """Qué trabajo tiene el turno ahora (None si ninguno)."""
    return _ocupado.get("nombre")


@contextlib.asynccontextmanager
async def turno(nombre: str):
    """Un trabajo pesado por vez. Espera a que termine el que está (en orden de
    llegada) y anota cuánto esperó."""
    candado = _candado()
    if candado.locked():
        log.info("aparte: %s espera a que termine %s", nombre, ocupado() or "otro trabajo")
    t0 = time.monotonic()
    async with candado:
        espera = time.monotonic() - t0
        if espera >= 1:
            log.info("aparte: %s arranca (esperó %d s)", nombre, espera)
        _ocupado["nombre"] = nombre
        try:
            yield
        finally:
            _ocupado.clear()


def _cortar(proc) -> None:
    """El proceso y lo que haya lanzado (su grupo, en Linux)."""
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except (ProcessLookupError, PermissionError, OSError):
        pass


def _resultado(salida: bytes) -> dict | None:
    """El JSON de la última línea de la salida (lo que dejó `responder`)."""
    for linea in reversed(salida.decode("utf-8", "replace").splitlines()):
        linea = linea.strip()
        if not linea:
            continue
        try:
            dato = json.loads(linea)
        except ValueError:
            return None
        return dato if isinstance(dato, dict) else None
    return None


async def correr(nombre: str, modulo: str, entrada: Any = None, tope_s: float = 1800,
                 env: dict[str, str] | None = None) -> dict:
    """Corre `python -m modulo` aparte, con `entrada` (JSON) por la entrada
    estándar, y espera a que termine (si pasa `tope_s`, lo corta).

    `env`: variables de entorno que se suman a las de la API para el proceso
    (por ejemplo, MALLOC_ARENA_MAX). Lo que va ahí no sale en el registro.

    Devuelve {"ok", "codigo", "resultado", "segundos"}: ok si terminó con 0 y
    dejó su resultado. No toma el turno: quien llama lo pide con `turno` (así
    un trabajo de varias partes las corre todas en orden)."""
    t0 = time.monotonic()
    api_antes = memoria.memoria_mb()
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", modulo, cwd=str(BACKEND),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=None,
        env={**os.environ, **env} if env else None,
        start_new_session=(os.name == "posix"))
    datos = json.dumps(entrada if entrada is not None else {}).encode("utf-8")
    try:
        salida, _ = await asyncio.wait_for(proc.communicate(datos), timeout=tope_s)
        codigo = proc.returncode
    except asyncio.TimeoutError:
        _cortar(proc)
        await proc.wait()
        salida, codigo = b"", None
    except BaseException:
        # Si a la API la cortan (un deploy), el trabajo no queda suelto.
        _cortar(proc)
        raise
    segundos = round(time.monotonic() - t0)
    resultado = _resultado(salida) if codigo == 0 else None
    ok = codigo == 0 and resultado is not None
    api_despues = memoria.memoria_mb()
    pico = (resultado or {}).get("pico_mb")
    if ok:
        log.info("aparte: %s terminó bien en %d s (usó hasta %s MB); la API, en %s MB (antes %s)",
                 nombre, segundos, pico if pico is not None else "?", _mb(api_despues), _mb(api_antes))
    elif codigo is None:
        log.warning("aparte: %s se pasó de %d minutos y se cortó", nombre, tope_s // 60)
    else:
        log.warning("aparte: %s terminó mal (código %s) en %d s; la API, en %s MB",
                    nombre, codigo, segundos, _mb(api_despues))
    return {"ok": ok, "codigo": codigo, "resultado": resultado, "segundos": segundos}


def _mb(valor: float | None) -> str:
    return "?" if valor is None else str(round(valor))


# ── Del lado del trabajo ─────────────────────────────────────────────────────

def leer_entrada() -> Any:
    """Lo que le pasó `correr` (el JSON de la entrada estándar)."""
    texto = sys.stdin.read()
    return json.loads(texto) if texto.strip() else {}


def pico_mb() -> float | None:
    """Lo más que usó este proceso (en Linux, el pico de verdad; en Windows, lo
    de ahora)."""
    try:
        import resource  # noqa: PLC0415  (no existe en Windows)

        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)  # Linux: en KB
    except ImportError:
        actual = memoria.memoria_mb()
        return round(actual) if actual is not None else None


def responder(resultado: dict) -> None:
    """La última línea de la salida: cómo le fue, con su pico de memoria. En ASCII («ó» va como \\u00f3): así se
    lee igual con cualquier codificación de la salida (en Windows, sin PYTHONIOENCODING, es cp1252 y `correr`
    la lee como UTF-8)."""
    sys.stdout.write("\n" + json.dumps({**resultado, "pico_mb": pico_mb()}) + "\n")
    sys.stdout.flush()


def preparar_registro(nombre: str) -> None:
    """Lo que anota el trabajo, al registro de la API (stderr), con su nombre."""
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format=f"%(asctime)s %(levelname)s [{nombre}] %(name)s: %(message)s")
