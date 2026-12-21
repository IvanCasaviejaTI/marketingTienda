"""Devolver la memoria después de un pedido pesado.

Render daba 512 MB (desde el 14/12/2026, 2 GB). Python no le devuelve al sistema lo que libera: lo guarda
para volver a usarlo, y en Linux el malloc de glibc lo deja repartido en sus
«arenas» (una por hilo). Después de un pedido pesado («Buscar gemelos»:
cientos de respuestas de las cadenas, 09/12/2026), `devolver()` junta la
basura con ciclos (gc) y le pide a glibc que devuelva lo que quedó libre
(malloc_trim). Sin glibc (Windows, Alpine), solo lo primero.

Después de CUALQUIER pedido pesado, no solo gemelos (09/12/2026): después de
un reinicio el servidor arrancaba en 224 MB y subía escalonado (458, 426,
455, 485 MB) hasta el próximo deploy, y una vez lo mató Render por memoria.
`DevolverDespuesDeLosPesados` (el middleware de app/main.py) mira cuánta
memoria tiene el proceso antes y después de cada pedido (`memoria_mb`, unos
microsegundos) y, si subió MEMORIA_UMBRAL_MB o más, la devuelve aparte, sin
demorar la respuesta ni trabar el servidor, y deja una línea en el registro:

    memoria: GET /watchlist/{watchlist_id}/historial subió 72 MB
    (de 205 a 277 MB); devuelta, quedó en 210 MB

Con la plantilla de la ruta (la de FastAPI, sin el /api/v1 de adelante),
nunca la dirección tal cual (puede traer un mail, lo buscado o un token). En `render logs`, buscar «memoria:» para encontrar al
próximo pedido que la hace subir antes de que tire el servidor.
"""
from __future__ import annotations

import asyncio
import ctypes
import ctypes.util
import gc
import logging
import os
import sys
import threading

log = logging.getLogger(__name__)

_lock = threading.Lock()
_malloc_trim = None  # None: todavía no se buscó; False: no hay


def _trim():
    global _malloc_trim
    if _malloc_trim is None:
        _malloc_trim = False
        if sys.platform.startswith("linux"):
            try:
                libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6")
                funcion = libc.malloc_trim
                funcion.argtypes = [ctypes.c_size_t]
                funcion.restype = ctypes.c_int
                _malloc_trim = funcion
            except (OSError, AttributeError):
                log.info("memoria: sin malloc_trim (no es glibc)")
    return _malloc_trim or None


def devolver_ya() -> None:
    """gc y malloc_trim(0), uno a la vez aunque terminen dos pedidos juntos.

    El gc, solo de las generaciones jóvenes: uno completo recorre también el
    catálogo de Tienda (~270.000 objetos) y tardaba 160-214 ms en la PC de
    la oficina con todo el servidor quieto (en Render, ~2 s sin contestar);
    el de las jóvenes, 0 ms. Lo viejo lo junta Python solo, como siempre."""
    with _lock:
        gc.collect(1)
        trim = _trim()
        if trim:
            trim(0)


async def devolver() -> None:
    """devolver_ya en un hilo aparte (malloc_trim suelta el GIL)."""
    try:
        await asyncio.to_thread(devolver_ya)
    except Exception as exc:  # devolver memoria nunca rompe un pedido
        log.warning("memoria: no se pudo devolver — %s", exc)


# ── Cuánta memoria tiene el proceso ──────────────────────────────────────────

_MB = 1024 * 1024
_lector = None  # None: todavía no se armó; False: en este sistema no se puede


def _lector_de_linux():
    """El RSS de /proc/self/statm (la segunda cifra, en páginas): leerlo es
    abrir, leer 30 bytes y cerrar, sin pasar por los objetos de archivo de
    Python."""
    pagina = os.sysconf("SC_PAGE_SIZE")

    def leer() -> float:
        fd = os.open("/proc/self/statm", os.O_RDONLY)
        try:
            datos = os.read(fd, 128)
        finally:
            os.close(fd)
        return int(datos.split()[1]) * pagina / _MB

    return leer


def _lector_de_windows():
    """El «working set» (lo que psutil llama rss en Windows), con
    K32GetProcessMemoryInfo: para medir en una PC de la oficina."""
    from ctypes import wintypes

    class Contadores(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    contar = kernel32.K32GetProcessMemoryInfo
    contar.argtypes = [wintypes.HANDLE, ctypes.POINTER(Contadores), wintypes.DWORD]
    contar.restype = wintypes.BOOL
    proceso = kernel32.GetCurrentProcess()

    def leer() -> float:
        c = Contadores()
        c.cb = ctypes.sizeof(c)
        if not contar(proceso, ctypes.byref(c), c.cb):
            raise OSError("K32GetProcessMemoryInfo")
        return c.WorkingSetSize / _MB

    return leer


def _armar_lector():
    try:
        if sys.platform.startswith("linux"):
            leer = _lector_de_linux()
        elif sys.platform == "win32":
            leer = _lector_de_windows()
        else:
            return None
        leer()
        return leer
    except Exception as exc:
        log.info("memoria: no se puede medir la del proceso — %s", exc)
        return None


def memoria_mb() -> float | None:
    """Lo que ocupa el proceso en la memoria (RSS), en MB; None si en este
    sistema no se puede saber. Nunca rompe."""
    global _lector
    if _lector is None:
        _lector = _armar_lector() or False
    if not _lector:
        return None
    try:
        return _lector()
    except Exception:
        return None


# ── Después de cada pedido ───────────────────────────────────────────────────

_en_curso = 0          # pedidos adentro de la app en este momento
_devolviendo = False   # hay una devolución corriendo: no se larga otra
_tareas: set[asyncio.Task] = set()


def _ruta(scope) -> str:
    """El método y la plantilla de la ruta («GET /watchlist/{watchlist_id}»:
    desde FastAPI 0.139, la del router, sin el /api/v1): nunca la dirección
    tal cual ni lo que va después del «?»."""
    ruta = getattr(scope.get("route"), "path", None) or "(sin ruta)"
    return f"{scope.get('method', '')} {ruta}"


def _despues_de_un_pesado(ruta: str, antes: float, despues: float, otros: int) -> None:
    global _devolviendo
    linea = f"memoria: {ruta} subió {despues - antes:.0f} MB (de {antes:.0f} a {despues:.0f} MB)"
    if otros:
        linea += f", con {otros} pedido{'s' if otros > 1 else ''} más en curso"
    if _devolviendo:
        log.info("%s; ya se estaba devolviendo", linea)
        return
    _devolviendo = True
    tarea = asyncio.get_running_loop().create_task(_devolver_y_anotar(linea))
    _tareas.add(tarea)  # que no la junte el gc antes de terminar
    tarea.add_done_callback(_tareas.discard)


async def _devolver_y_anotar(linea: str) -> None:
    global _devolviendo
    try:
        await devolver()
        quedo = memoria_mb()
    finally:
        _devolviendo = False
    log.info("%s; devuelta, quedó en %s MB", linea, "?" if quedo is None else f"{quedo:.0f}")


class DevolverDespuesDeLosPesados:
    """Middleware ASGI: mide la memoria del proceso antes y después de cada
    pedido HTTP (con la respuesta ya mandada entera, también la que va por
    partes) y, si subió `umbral_mb` o más, la devuelve (`devolver`) en una
    tarea aparte y lo anota. Es ASGI puro y no BaseHTTPMiddleware, que arma
    tareas y colas en cada pedido: acá son dos lecturas de /proc y dos
    restas. Si medir falla, el pedido sigue como si no estuviera."""

    def __init__(self, app, umbral_mb: float = 20):
        self.app = app
        self.umbral_mb = umbral_mb

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or self.umbral_mb <= 0:
            await self.app(scope, receive, send)
            return
        antes = memoria_mb()
        if antes is None:
            await self.app(scope, receive, send)
            return
        global _en_curso
        _en_curso += 1
        try:
            await self.app(scope, receive, send)
        finally:
            _en_curso -= 1
            try:
                despues = memoria_mb()
                if despues is not None and despues - antes >= self.umbral_mb:
                    _despues_de_un_pesado(_ruta(scope), antes, despues, _en_curso)
            except Exception as exc:  # medir nunca rompe un pedido
                log.debug("memoria: no se pudo mirar el pedido — %s", exc)
