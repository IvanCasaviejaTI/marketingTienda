"""Trabajos aparte (app/core/aparte.py): lo pesado corre en un proceso propio,
que al terminar le devuelve al sistema toda la memoria que usó, y de a uno por
vez. Ivan, 14/12/2026: «se usa la memoria, se hace la tarea, se termina la
tarea, se libera la memoria».

Con procesos de verdad: un trabajo de prueba escrito en una carpeta temporal y,
con una base (TEST_DATABASE_URL), una tanda del chequeo diario de punta a punta.
"""
import asyncio
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.core import aparte, memoria

BACKEND = Path(__file__).resolve().parents[1]

_TRABAJO = '''
import os, sys, time
from app.core import aparte

entrada = aparte.leer_entrada()
modo = entrada.get("modo")
if modo == "env":
    aparte.responder({"ok": True, "valor": os.environ.get(entrada["var"]), "path": bool(os.environ.get("PATH"))})
    sys.exit(0)
if modo == "falla":
    sys.exit(1)
if modo == "duerme":
    time.sleep(120)
if modo == "memoria":
    pesado = b"x" * (entrada["mb"] * 1024 * 1024)   # escrita: ocupa de verdad
    print("algo que el trabajo dice en el medio")
aparte.responder({"ok": True, "eco": entrada})
'''


@pytest.fixture
def trabajo(tmp_path, monkeypatch):
    """Un trabajo de prueba (`python -m trabajo_de_prueba`) que encuentra el paquete app."""
    (tmp_path / "trabajo_de_prueba.py").write_text(_TRABAJO, encoding="utf-8")
    monkeypatch.setattr(aparte, "BACKEND", tmp_path)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, [str(BACKEND), os.environ.get("PYTHONPATH")])))
    return "trabajo_de_prueba"


def test_el_trabajo_termina_y_dice_como_le_fue(trabajo):
    r = asyncio.run(aparte.correr("prueba", trabajo, {"modo": "ok", "n": 3}))
    assert r["ok"] is True and r["codigo"] == 0
    assert r["resultado"]["eco"] == {"modo": "ok", "n": 3}
    assert "pico_mb" in r["resultado"]


def test_las_variables_de_entorno_llegan_al_trabajo(trabajo):
    """`env` se suma al entorno de la API (la etapa 2 de Clientes VIP pasa así MALLOC_ARENA_MAX y la base)."""
    r = asyncio.run(aparte.correr("prueba", trabajo, {"modo": "env", "var": "VARIABLE_DE_PRUEBA_VIP"},
                                  env={"VARIABLE_DE_PRUEBA_VIP": "llegó"}))
    assert r["ok"] and r["resultado"]["valor"] == "llegó" and r["resultado"]["path"] is True
    assert "VARIABLE_DE_PRUEBA_VIP" not in os.environ


def test_si_el_trabajo_falla_no_hay_resultado(trabajo):
    r = asyncio.run(aparte.correr("prueba", trabajo, {"modo": "falla"}))
    assert r == {**r, "ok": False, "codigo": 1, "resultado": None}


def test_si_se_pasa_del_tope_se_corta(trabajo):
    t0 = time.monotonic()
    r = asyncio.run(aparte.correr("prueba", trabajo, {"modo": "duerme"}, tope_s=3))
    assert r["ok"] is False and r["codigo"] is None and r["resultado"] is None
    assert time.monotonic() - t0 < 60   # no esperó los 120 s del trabajo


def test_la_memoria_del_trabajo_no_queda_en_la_api(trabajo):
    """El trabajo ocupa 200 MB; la API (este proceso) no sube: al terminar el
    proceso, el sistema recupera todo."""
    antes = memoria.memoria_mb()
    r = asyncio.run(aparte.correr("prueba", trabajo, {"modo": "memoria", "mb": 200}))
    despues = memoria.memoria_mb()
    assert r["ok"] is True   # la última línea es el resultado, aunque haya dicho algo antes
    if antes is not None and despues is not None:
        assert despues - antes < 30
    if sys.platform.startswith("linux"):
        assert r["resultado"]["pico_mb"] >= 200


def test_de_a_un_trabajo_pesado_por_vez():
    """El segundo espera a que termine el primero, en orden de llegada, y se
    sabe cuál está corriendo."""
    eventos = []

    async def uno(nombre, demora):
        await asyncio.sleep(demora)
        async with aparte.turno(nombre):
            eventos.append(("empieza", nombre, aparte.ocupado()))
            await asyncio.sleep(0.05)
            eventos.append(("termina", nombre))

    async def todo():
        await asyncio.gather(uno("el chequeo", 0), uno("las campañas", 0.01), uno("los precios", 0.02))
        return aparte.ocupado()

    assert asyncio.run(todo()) is None
    assert eventos == [("empieza", "el chequeo", "el chequeo"), ("termina", "el chequeo"),
                       ("empieza", "las campañas", "las campañas"), ("termina", "las campañas"),
                       ("empieza", "los precios", "los precios"), ("termina", "los precios")]


# ── Una tanda del chequeo diario, aparte y con la base de verdad ─────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(
    not URL or os.environ.get("DATABASE_URL") != URL,
    reason="El trabajo aparte usa DATABASE_URL: tiene que ser la base de prueba (TEST_DATABASE_URL)")


@con_base
def test_una_tanda_del_chequeo_aparte_de_punta_a_punta():
    """app.jobs.chequeo_de_precios en su propio proceso: lee la tanda, la mira,
    la guarda en la base y termina diciendo cuántos miró. Con una cadena que el
    chequeo no conoce, así no sale a ningún sitio."""
    from sqlalchemy import delete, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.security import hash_password
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.services import watchlist_service as ws

    async def prueba():
        engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
        Sesion = async_sessionmaker(engine, expire_on_commit=False)
        ids, usuario = [], None
        try:
            async with Sesion() as s:
                u = User(email=f"aparte.{uuid.uuid4().hex[:8]}@prueba.test", full_name="Aparte",
                         hashed_password=hash_password("Clave-de-prueba-1"), permissions=["precios.listas"],
                         mundos=["tienda_inglesa"], is_active=True, is_superuser=False, must_change_password=False,
                         password_changed_at=datetime.now(timezone.utc))
                s.add(u)
                await s.flush()
                usuario = u.id
                lista = Watchlist(user_id=u.id, nombre="Aparte")
                s.add(lista)
                await s.flush()
                for n in range(3):
                    it = WatchlistItem(watchlist_id=lista.id, tienda="Cadena de prueba", sku=f"77{n}", nombre=f"p{n}",
                                       termino_busqueda="x", url="https://ejemplo.test", precio_actual=100.0,
                                       moneda="UYU")
                    s.add(it)
                    await s.flush()
                    ids.append(it.id)
                await s.commit()

            r = await aparte.correr("una tanda de prueba", ws.TRABAJO, {"tanda": ids, "desde": None}, tope_s=300)
            assert r["ok"] is True, r
            assert r["resultado"] == {**r["resultado"], "ok": True, "chequeados": 3, "errores": 0, "cambios": 0}
            assert r["resultado"]["pico_mb"]

            async with Sesion() as s:
                filas = (await s.execute(select(WatchlistItem).where(WatchlistItem.id.in_(ids)))).scalars().all()
                assert len(filas) == 3
                assert all(f.ultimo_chequeo is not None and f.precio_actual == 100.0 for f in filas)
        finally:
            if usuario is not None:
                async with Sesion() as s:
                    await s.execute(delete(WatchlistItem).where(WatchlistItem.id.in_(ids)))
                    await s.execute(delete(Watchlist).where(Watchlist.user_id == usuario))
                    await s.execute(delete(User).where(User.id == usuario))
                    await s.commit()
            await engine.dispose()

    asyncio.run(prueba())
