"""Devolver la memoria después de un pedido pesado.

Render da 512 MB. Python no le devuelve al sistema lo que libera: lo guarda
para volver a usarlo, y en Linux el malloc de glibc lo deja repartido en sus
«arenas» (una por hilo). Después de un pedido pesado («Buscar gemelos»:
cientos de respuestas de las cadenas, 09/12/2026), `devolver()` junta la
basura con ciclos (gc) y le pide a glibc que devuelva lo que quedó libre
(malloc_trim). Sin glibc (Windows, Alpine), solo lo primero.
"""
from __future__ import annotations

import asyncio
import ctypes
import ctypes.util
import gc
import logging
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
