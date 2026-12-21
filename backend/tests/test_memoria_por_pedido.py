"""Que la memoria del servidor no se acumule hasta tirarlo (09/12/2026).

Render daba 512 MB: después de un reinicio el servidor arrancaba en 224 MB y
subía escalonado hasta 485 MB, y una vez lo mató por memoria. El middleware
DevolverDespuesDeLosPesados (app/core/memoria.py, en app/main.py) mira la
memoria del proceso antes y después de cada pedido; si subió el umbral o más,
la devuelve aparte (sin demorar la respuesta) y deja una línea en el registro
con la plantilla de la ruta, cuánto subió y cuánto quedó.
"""
import asyncio
import sys
import threading
import time

import httpx
import pytest
from fastapi import FastAPI

from app.core import memoria


@pytest.fixture(autouse=True)
def _limpio(monkeypatch):
    """Cada prueba arranca sin devoluciones en curso y anota lo que se loguea."""
    monkeypatch.setattr(memoria, "_devolviendo", False)
    monkeypatch.setattr(memoria, "_en_curso", 0)
    lineas: list[str] = []
    monkeypatch.setattr(memoria.log, "info", lambda msg, *args: lineas.append(msg % args))
    yield lineas


def _memoria_que_marca(monkeypatch, *valores):
    """memoria_mb devuelve estos valores, uno por vez (el último se repite)."""
    pendientes = list(valores)

    def medir():
        return pendientes.pop(0) if len(pendientes) > 1 else pendientes[0]

    monkeypatch.setattr(memoria, "memoria_mb", medir)


def _devoluciones(monkeypatch, espera: threading.Event | None = None) -> list:
    hechas = []

    def devolver_ya():
        if espera is not None:
            espera.wait(5)
        hechas.append(True)

    monkeypatch.setattr(memoria, "devolver_ya", devolver_ya)
    return hechas


def _app(umbral=20):
    app = FastAPI()

    @app.get("/cosas/{numero}")
    async def una_cosa(numero: int):
        return {"numero": numero}

    @app.get("/rompe")
    async def rompe():
        raise ValueError("se rompió")

    app.add_middleware(memoria.DevolverDespuesDeLosPesados, umbral_mb=umbral)
    return app


async def _pedir(app, ruta, **kw):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
        return await http.get(ruta, **kw)


async def _que_terminen():
    await asyncio.gather(*list(memoria._tareas))


# ── Medir ────────────────────────────────────────────────────────────────────

@pytest.mark.skipif(not (sys.platform.startswith("linux") or sys.platform == "win32"), reason="solo Linux y Windows")
def test_mide_la_memoria_del_proceso():
    mb = memoria.memoria_mb()
    assert mb is not None and 10 < mb < 100_000
    # Sube si el proceso agarra 50 MB más (y baja cuando los suelta).
    bloque = bytearray(50 * 1024 * 1024)
    for i in range(0, len(bloque), 4096):
        bloque[i] = 1
    assert memoria.memoria_mb() - mb > 40
    del bloque


def test_si_no_se_puede_medir_da_none_y_no_rompe(monkeypatch):
    def rompe():
        raise OSError("sin /proc")

    monkeypatch.setattr(memoria, "_lector", rompe)
    assert memoria.memoria_mb() is None
    monkeypatch.setattr(memoria, "_lector", False)  # un sistema donde no se puede
    assert memoria.memoria_mb() is None


# ── El middleware ────────────────────────────────────────────────────────────

def test_un_pedido_pesado_devuelve_la_memoria_y_queda_anotado(monkeypatch, _limpio):
    _memoria_que_marca(monkeypatch, 100.0, 135.4, 104.2)
    hechas = _devoluciones(monkeypatch)

    async def prueba():
        res = await _pedir(_app(), "/cosas/123", params={"mail": "ana@tiendainglesa.com.uy", "q": "cafe"})
        assert res.status_code == 200 and res.json() == {"numero": 123}
        await _que_terminen()

    asyncio.run(prueba())
    assert hechas == [True]
    assert _limpio == ["memoria: GET /cosas/{numero} subió 35 MB (de 100 a 135 MB); devuelta, quedó en 104 MB"]
    # La plantilla de la ruta: ni el número, ni el mail, ni lo buscado.
    assert not any(x in _limpio[0] for x in ("123", "ana", "cafe", "?"))


def test_uno_liviano_no_hace_nada(monkeypatch, _limpio):
    _memoria_que_marca(monkeypatch, 100.0, 119.9)
    hechas = _devoluciones(monkeypatch)
    res = asyncio.run(_pedir(_app(), "/cosas/1"))
    assert res.status_code == 200
    assert hechas == [] and _limpio == [] and not memoria._tareas


def test_devolver_no_demora_la_respuesta(monkeypatch, _limpio):
    """La respuesta sale entera antes de que empiece a devolver: la
    devolución es una tarea aparte (y en otro hilo)."""
    _memoria_que_marca(monkeypatch, 100.0, 300.0, 120.0)
    sigue = threading.Event()
    hechas = _devoluciones(monkeypatch, espera=sigue)

    async def prueba():
        t0 = time.perf_counter()
        res = await _pedir(_app(), "/cosas/7")
        assert res.json() == {"numero": 7} and time.perf_counter() - t0 < 2
        assert hechas == [] and memoria._devolviendo  # todavía devolviendo
        sigue.set()
        await _que_terminen()

    asyncio.run(prueba())
    assert hechas == [True] and not memoria._devolviendo
    assert _limpio == ["memoria: GET /cosas/{numero} subió 200 MB (de 100 a 300 MB); devuelta, quedó en 120 MB"]


def test_una_devolucion_a_la_vez(monkeypatch, _limpio):
    """Si termina otro pesado mientras se devuelve, se anota y no se larga otra."""
    _memoria_que_marca(monkeypatch, 100.0, 150.0, 100.0, 150.0, 110.0)
    sigue = threading.Event()
    hechas = _devoluciones(monkeypatch, espera=sigue)

    async def prueba():
        app = _app()
        await _pedir(app, "/cosas/1")
        await _pedir(app, "/cosas/2")
        sigue.set()
        await _que_terminen()

    asyncio.run(prueba())
    assert hechas == [True]
    assert _limpio == [
        "memoria: GET /cosas/{numero} subió 50 MB (de 100 a 150 MB); ya se estaba devolviendo",
        "memoria: GET /cosas/{numero} subió 50 MB (de 100 a 150 MB); devuelta, quedó en 110 MB",
    ]


def test_dice_cuantos_pedidos_mas_habia(monkeypatch, _limpio):
    """Con otros pedidos en curso, lo que subió puede ser de ellos: se dice."""
    _memoria_que_marca(monkeypatch, 100.0, 140.0, 100.0)
    _devoluciones(monkeypatch)
    monkeypatch.setattr(memoria, "_en_curso", 2)

    async def prueba():
        await _pedir(_app(), "/cosas/1")
        await _que_terminen()

    asyncio.run(prueba())
    assert _limpio == ["memoria: GET /cosas/{numero} subió 40 MB (de 100 a 140 MB), con 2 pedidos más en curso; "
                       "devuelta, quedó en 100 MB"]


def test_si_medir_falla_el_pedido_sigue_como_si_nada(monkeypatch, _limpio):
    hechas = _devoluciones(monkeypatch)
    # No se puede medir: ni antes ni después.
    monkeypatch.setattr(memoria, "memoria_mb", lambda: None)
    res = asyncio.run(_pedir(_app(), "/cosas/5"))
    assert res.status_code == 200 and res.json() == {"numero": 5}
    # Midió antes y después rompe (memoria_mb nunca rompe, pero por las dudas).
    vueltas = iter([100.0])

    def rompe_la_segunda():
        try:
            return next(vueltas)
        except StopIteration:
            raise RuntimeError("no") from None

    monkeypatch.setattr(memoria, "memoria_mb", rompe_la_segunda)
    res = asyncio.run(_pedir(_app(), "/cosas/6"))
    assert res.status_code == 200 and res.json() == {"numero": 6}
    assert hechas == [] and _limpio == []


def test_si_la_app_falla_el_error_sigue_su_camino(monkeypatch, _limpio):
    """El middleware no se traga los errores (los maneja error_handling_middleware)."""
    _memoria_que_marca(monkeypatch, 100.0, 130.0, 100.0)
    hechas = _devoluciones(monkeypatch)

    async def prueba():
        with pytest.raises(ValueError, match="se rompió"):
            await _pedir(_app(), "/rompe")
        await _que_terminen()

    asyncio.run(prueba())
    # La memoria igual se mira y se devuelve.
    assert hechas == [True] and _limpio[0].startswith("memoria: GET /rompe subió 30 MB")


def test_apagado_o_sin_http_no_mide(monkeypatch):
    medidas = []
    monkeypatch.setattr(memoria, "memoria_mb", lambda: medidas.append(1) or 100.0)
    res = asyncio.run(_pedir(_app(umbral=0), "/cosas/1"))
    assert res.status_code == 200 and medidas == []

    llamadas = []

    async def app(scope, receive, send):
        llamadas.append(scope["type"])

    mw = memoria.DevolverDespuesDeLosPesados(app, umbral_mb=20)
    for tipo in ("lifespan", "websocket"):
        asyncio.run(mw({"type": tipo}, None, None))
    assert llamadas == ["lifespan", "websocket"] and medidas == []


# ── En la app de verdad ──────────────────────────────────────────────────────

def test_esta_en_la_app_por_dentro_de_cors():
    from fastapi.middleware.cors import CORSMiddleware

    from app.core.config import settings
    from app.main import app

    capas = app.user_middleware
    assert capas[0].cls is CORSMiddleware  # CORS sigue siendo la de afuera
    assert capas[1].cls is memoria.DevolverDespuesDeLosPesados
    assert capas[1].kwargs == {"umbral_mb": settings.MEMORIA_UMBRAL_MB} and settings.MEMORIA_UMBRAL_MB == 20


def test_en_la_app_de_verdad_anota_la_plantilla_de_la_ruta(monkeypatch, _limpio):
    """Con las rutas de la API, sin token: igual se ve qué ruta fue (la
    plantilla del router, sin el /api/v1), nunca el número de la lista."""
    from app.main import app

    _memoria_que_marca(monkeypatch, 100.0, 125.0, 101.0)
    _devoluciones(monkeypatch)

    async def prueba():
        res = await _pedir(app, "/api/v1/watchlist/4321/historial")
        assert res.status_code in (401, 403)
        await _que_terminen()

    asyncio.run(prueba())
    assert len(_limpio) == 1, _limpio
    assert _limpio[0].startswith("memoria: GET /watchlist/{watchlist_id}/historial subió 25 MB")
    assert "4321" not in _limpio[0]


def test_cuesta_menos_de_un_milisegundo_por_pedido():
    """Lo que agrega a cada pedido (medir antes y después, de verdad): muy
    por debajo de 1 ms. En una PC de la oficina, con Windows, ~0,01 ms."""
    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def enviar(mensaje):
        pass

    mw = memoria.DevolverDespuesDeLosPesados(app, umbral_mb=10_000)
    alcance = {"type": "http", "method": "GET", "path": "/"}
    vueltas = 3_000

    async def medir(capa):
        t0 = time.perf_counter()
        for _ in range(vueltas):
            await capa(alcance, None, enviar)
        return (time.perf_counter() - t0) / vueltas

    async def prueba():
        await medir(mw)  # que arme el lector
        sin = min([await medir(app) for _ in range(3)])
        con = min([await medir(mw) for _ in range(3)])
        return con - sin

    extra = asyncio.run(prueba())
    assert extra < 0.001, f"{extra * 1000:.3f} ms por pedido"
