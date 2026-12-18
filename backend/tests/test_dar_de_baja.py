"""Dar de baja sin sorpresas (H-049, 18/12/2026).

Martina, a ciegas, desactivó a Carla con un toque y Carla, al entrar con su
clave, leía «Email o contraseña incorrectos… se bloquea 15 minutos»: probaba
claves y pedía otra sin entender. Ahora:

- con la clave correcta, una cuenta desactivada lee «Tu cuenta está
  desactivada…» (403, sin pase ni cookies);
- con la clave mala, o bloqueada, lee exactamente lo mismo que un mail que no
  existe (401): no se delata qué cuentas hay;
- nadie se desactiva a sí mismo, ni por la pantalla ni por la API.

Usa la base de TEST_DATABASE_URL, armado como test_seguridad_cuentas.py.
"""
import asyncio
import os
import uuid
from datetime import datetime, timezone

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")
API = "/api/v1"
CLAVE = "Clave-de-prueba-1"


class Datos:
    pass


def correr(prueba, monkeypatch):
    asyncio.run(_correr(prueba, monkeypatch))


async def _correr(prueba, monkeypatch):
    import httpx
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    import app.core.database as database
    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import hash_password
    from app.main import app
    from app.models.user import User

    motor = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    Sesion = async_sessionmaker(motor, expire_on_commit=False)

    async def get_db_de_prueba():
        async with Sesion() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    monkeypatch.setattr(database, "engine", motor)
    monkeypatch.setitem(app.dependency_overrides, get_db, get_db_de_prueba)
    monkeypatch.setattr(limiter, "enabled", False)

    d = Datos()
    d.Sesion = Sesion
    d.sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(timezone.utc)
    clave = hash_password(CLAVE)
    async with Sesion() as s:
        def persona(nombre, permisos=(), **extra):
            datos = dict(
                email=f"{nombre}.{d.sufijo}@prueba-baja.test", full_name=nombre, hashed_password=clave,
                permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                must_change_password=False, password_changed_at=ahora,
            )
            datos.update(extra)
            u = User(**datos)
            s.add(u)
            return u
        d.super = persona("super", ["platform.super", "platform.users.view", "platform.users.manage"], is_superuser=True)
        d.admin = persona("admin", ["platform.users.view", "platform.users.manage"])
        d.carla = persona("carla", ["calendario.view"], is_active=False)
        d.activa = persona("activa", ["calendario.view"])
        d.agencia = persona("agencia", ["calendario.view", "tablero.view"], es_externo=True, empresa="Agencia X")
        d.local = persona("local", ["ai.don_tino"])
        await s.commit()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba", timeout=60) as http:
            d.http = http
            await prueba(d)
    finally:
        await motor.dispose()


def _cabecera(usuario) -> dict:
    from app.core.security import create_access_token
    return {"Authorization": f"Bearer {create_access_token(usuario.id)}"}


async def _entrar(d, email: str, clave: str):
    return await d.http.post(f"{API}/auth/login", json={"email": email, "password": clave})


@con_base
def test_desactivada_con_la_clave_correcta_lee_que_esta_desactivada(monkeypatch):
    from sqlalchemy import select

    from app.api.routes.auth import _CUENTA_DESACTIVADA
    from app.models.audit_log import AuditLog
    from app.models.user import User

    async def prueba(d):
        r = await _entrar(d, d.carla.email, CLAVE)
        assert r.status_code == 403, r.text
        assert r.json()["detail"] == _CUENTA_DESACTIVADA
        assert "access_token" not in r.text and "refresh_token" not in r.text
        assert not r.cookies.get("access_token") and not r.cookies.get("refresh_token")
        assert "set-cookie" not in r.headers
        async with d.Sesion() as s:
            filas = (await s.execute(select(AuditLog).where(AuditLog.user_id == d.carla.id))).scalars().all()
            u = await s.get(User, d.carla.id)
        assert [f.action for f in filas] == []  # no entró: sin «user.login»
        assert u.failed_login_attempts == 0 and not u.is_active
    correr(prueba, monkeypatch)


@con_base
def test_desactivada_con_la_clave_mala_lee_lo_mismo_que_un_mail_que_no_existe(monkeypatch):
    async def prueba(d):
        mala = await _entrar(d, d.carla.email, "otra-clave")
        inexistente = await _entrar(d, f"nadie.{d.sufijo}@prueba-baja.test", "otra-clave")
        activa_mala = await _entrar(d, d.activa.email, "otra-clave")
        assert mala.status_code == inexistente.status_code == activa_mala.status_code == 401
        assert mala.json() == inexistente.json() == activa_mala.json()
    correr(prueba, monkeypatch)


@con_base
def test_desactivada_y_bloqueada_la_correcta_da_lo_de_siempre(monkeypatch):
    """Con 5 claves malas se bloquea como cualquiera; bloqueada, la correcta
    tampoco dice que está desactivada (si no, se probaba la clave sin tope)."""
    from app.models.user import User

    async def prueba(d):
        for i in range(5):
            assert (await _entrar(d, d.carla.email, f"mala-{i}")).status_code == 401
        async with d.Sesion() as s:
            u = await s.get(User, d.carla.id)
            assert u.locked_until is not None
        r = await _entrar(d, d.carla.email, CLAVE)
        inexistente = await _entrar(d, f"nadie.{d.sufijo}@prueba-baja.test", CLAVE)
        assert r.status_code == 401, r.text
        assert r.json() == inexistente.json()
    correr(prueba, monkeypatch)


@con_base
def test_nadie_se_desactiva_a_si_mismo(monkeypatch):
    from app.models.user import User

    async def prueba(d):
        for quien in (d.admin, d.super):
            r = await d.http.patch(f"{API}/admin/users/{quien.id}/activate", headers=_cabecera(quien),
                                   json={"is_active": False})
            assert r.status_code == 403, r.text
            assert r.json()["detail"] == "No podés desactivar tu propia cuenta"
            async with d.Sesion() as s:
                assert (await s.get(User, quien.id)).is_active
    correr(prueba, monkeypatch)


@con_base
def test_el_super_desactiva_a_otro_y_su_pase_deja_de_servir(monkeypatch):
    from sqlalchemy import select

    from app.models.audit_log import AuditLog

    async def prueba(d):
        pase = _cabecera(d.activa)
        assert (await d.http.get(f"{API}/auth/me", headers=pase)).status_code == 200
        r = await d.http.patch(f"{API}/admin/users/{d.activa.id}/activate", headers=_cabecera(d.super),
                               json={"is_active": False})
        assert r.status_code == 200, r.text
        assert r.json() == {"is_active": False}
        async with d.Sesion() as s:
            filas = (await s.execute(select(AuditLog).where(
                AuditLog.user_id == d.super.id, AuditLog.resource_id == str(d.activa.id),
            ))).scalars().all()
        assert [f.action for f in filas] == ["admin.user.deactivate"]
        assert (await d.http.get(f"{API}/auth/me", headers=pase)).status_code == 401
        # Volver a activarla se puede, y entra.
        r = await d.http.patch(f"{API}/admin/users/{d.activa.id}/activate", headers=_cabecera(d.super),
                               json={"is_active": True})
        assert r.status_code == 200, r.text
        assert (await _entrar(d, d.activa.email, CLAVE)).status_code == 200
    correr(prueba, monkeypatch)


@con_base
def test_la_agencia_y_el_local_no_pueden_desactivar_a_nadie(monkeypatch):
    from app.models.user import User

    async def prueba(d):
        for quien in (d.agencia, d.local):
            r = await d.http.patch(f"{API}/admin/users/{d.activa.id}/activate", headers=_cabecera(quien),
                                   json={"is_active": False})
            assert r.status_code == 403, r.text
        async with d.Sesion() as s:
            assert (await s.get(User, d.activa.id)).is_active
    correr(prueba, monkeypatch)
