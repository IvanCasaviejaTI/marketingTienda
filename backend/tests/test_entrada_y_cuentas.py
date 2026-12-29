"""La entrada y las cuentas, sin trabas (hallazgos del Escuadrón, 29/12/2026).

- H-012: pasado el bloqueo, un error no vuelve a dejar a la persona 15 minutos
  afuera; y el mail entra aunque se escriba con mayúsculas o un espacio de más.
- H-148: dar de alta un mail que ya tiene cuenta (también si llegan dos altas a
  la vez, o cambian solo las mayúsculas) da 409 en palabras, nunca un 500; un
  nombre de más de 255 letras, 422 en palabras.
- H-011: el Super Admin no se saca a sí mismo su rol.
- H-104: cada uno corrige su nombre desde Mi perfil (una sucursal no).

Usa la base de TEST_DATABASE_URL, armado como test_dar_de_baja.py.
"""
import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone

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
    from app.models.local_asignacion import LocalAsignacion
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
        def persona(nombre, permisos=(), email=None, **extra):
            datos = dict(
                email=email or f"{nombre}.{d.sufijo}@prueba-entrada.test", full_name=nombre, hashed_password=clave,
                permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                must_change_password=False, password_changed_at=ahora,
            )
            datos.update(extra)
            u = User(**datos)
            s.add(u)
            return u
        d.super = persona("super", ["platform.super", "platform.users.view", "platform.users.manage"], is_superuser=True)
        d.admin = persona("admin", ["platform.users.view", "platform.users.manage"])
        d.ana = persona("ana", ["calendario.view"])
        d.local = persona("local", ["ai.don_tino"])
        await s.flush()
        s.add(LocalAsignacion(user_id=d.local.id, local_nombre=f"Centro {d.sufijo}"))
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


# --- H-012 ---------------------------------------------------------------------

@con_base
def test_pasado_el_bloqueo_un_error_no_vuelve_a_dejar_afuera(monkeypatch):
    """Ramiro (26/11): al vencer el bloqueo, una clave mala daba otros 15
    minutos y la buena volvía a rebotar."""
    from app.models.user import User

    async def prueba(d):
        for i in range(5):
            assert (await _entrar(d, d.ana.email, f"mala-{i}")).status_code == 401
        async with d.Sesion() as s:
            u = await s.get(User, d.ana.id)
            assert u.locked_until is not None
            u.locked_until = datetime.now(timezone.utc) - timedelta(minutes=1)  # venció
            await s.commit()
        # Un error después del bloqueo: cuenta como el primero, no bloquea.
        assert (await _entrar(d, d.ana.email, "otra-mala")).status_code == 401
        async with d.Sesion() as s:
            u = await s.get(User, d.ana.id)
            assert u.failed_login_attempts == 1 and u.locked_until is None
        # Y con la buena entra.
        r = await _entrar(d, d.ana.email, CLAVE)
        assert r.status_code == 200, r.text
    correr(prueba, monkeypatch)


@con_base
def test_el_mail_entra_con_mayusculas_o_un_espacio_de_mas(monkeypatch):
    async def prueba(d):
        r = await _entrar(d, f"  {d.ana.email.upper()} ", CLAVE)
        assert r.status_code == 200, r.text
        # Con la clave mala, lo de siempre (y sin delatar nada).
        mala = await _entrar(d, d.ana.email.upper(), "otra-mala")
        nadie = await _entrar(d, f"nadie.{d.sufijo}@prueba-entrada.test", "otra-mala")
        assert mala.status_code == nadie.status_code == 401
        assert mala.json() == nadie.json()
    correr(prueba, monkeypatch)


@con_base
def test_si_dos_cuentas_cambian_solo_en_mayusculas_no_se_elige_por_la_persona(monkeypatch):
    from app.core.security import hash_password
    from app.models.user import User

    async def prueba(d):
        base = f"dup.{d.sufijo}@prueba-entrada.test"
        async with d.Sesion() as s:
            for email in (base, base.replace("dup", "Dup")):
                s.add(User(email=email, full_name="dup", hashed_password=hash_password(CLAVE), permissions=[],
                           mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                           must_change_password=False, password_changed_at=datetime.now(timezone.utc)))
            await s.commit()
        # Escrita tal cual, entra la suya; con otras mayúsculas, ninguna.
        assert (await _entrar(d, base, CLAVE)).status_code == 200
        assert (await _entrar(d, base.upper(), CLAVE)).status_code == 401
    correr(prueba, monkeypatch)


# --- H-148 ---------------------------------------------------------------------

def _alta(d, email: str, nombre: str = "Persona nueva") -> dict:
    return {"email": email, "full_name": nombre, "password": "Clave-nueva-1"}


@con_base
def test_un_mail_que_ya_tiene_cuenta_da_409_aunque_cambien_las_mayusculas(monkeypatch):
    from app.api.routes.admin import _MAIL_CON_CUENTA

    async def prueba(d):
        r = await d.http.post(f"{API}/admin/users", headers=_cabecera(d.super), json=_alta(d, d.ana.email.upper()))
        assert r.status_code == 409, r.text
        assert r.json()["detail"] == _MAIL_CON_CUENTA
        # Cambiarle el mail a otra cuenta por el de Ana (con otras mayúsculas): lo mismo.
        r = await d.http.patch(f"{API}/admin/users/{d.admin.id}", headers=_cabecera(d.super),
                               json={"email": d.ana.email.upper()})
        assert r.status_code == 409, r.text
        # A la misma cuenta sí se le cambian las mayúsculas del suyo.
        r = await d.http.patch(f"{API}/admin/users/{d.ana.id}", headers=_cabecera(d.super),
                               json={"email": d.ana.email.replace("ana", "Ana")})
        assert r.status_code == 200, r.text
    correr(prueba, monkeypatch)


@con_base
def test_dos_altas_a_la_vez_con_el_mismo_mail_no_dan_500(monkeypatch):
    from sqlalchemy import func, select

    from app.models.user import User

    async def prueba(d):
        email = f"doble.{d.sufijo}@prueba-entrada.test"
        rs = await asyncio.gather(*[
            d.http.post(f"{API}/admin/users", headers=_cabecera(d.super), json=_alta(d, email)) for _ in range(2)
        ])
        assert sorted(r.status_code for r in rs) == [201, 409], [r.text for r in rs]
        async with d.Sesion() as s:
            assert (await s.execute(select(func.count()).select_from(User).where(User.email == email))).scalar_one() == 1
    correr(prueba, monkeypatch)


@con_base
def test_un_nombre_de_mas_de_255_letras_se_dice_en_palabras(monkeypatch):
    async def prueba(d):
        largo = "a" * 256
        r = await d.http.post(f"{API}/admin/users", headers=_cabecera(d.super),
                              json=_alta(d, f"largo.{d.sufijo}@prueba-entrada.test", largo))
        assert r.status_code == 422, r.text
        assert "hasta 255" in r.json()["detail"][0]["msg"]
        r = await d.http.patch(f"{API}/admin/users/{d.ana.id}", headers=_cabecera(d.super), json={"full_name": largo})
        assert r.status_code == 422, r.text
        r = await d.http.post(f"{API}/admin/users", headers=_cabecera(d.super),
                              json=_alta(d, f"vacio.{d.sufijo}@prueba-entrada.test", "   "))
        assert r.status_code == 422, r.text
        # 255 justas, entra.
        r = await d.http.post(f"{API}/admin/users", headers=_cabecera(d.super),
                              json=_alta(d, f"justo.{d.sufijo}@prueba-entrada.test", "a" * 255))
        assert r.status_code == 201, r.text
    correr(prueba, monkeypatch)


# --- H-011 ---------------------------------------------------------------------

@con_base
def test_el_super_no_se_saca_a_si_mismo_el_rol(monkeypatch):
    from app.models.user import User

    async def prueba(d):
        r = await d.http.patch(f"{API}/admin/users/{d.super.id}/role", headers=_cabecera(d.super), json={"role_id": None})
        assert r.status_code == 403, r.text
        assert r.json()["detail"] == "No podés sacarte a vos mismo el rol de Super Admin"
        async with d.Sesion() as s:
            assert (await s.get(User, d.super.id)).is_superuser
        # Un admin tampoco toca el suyo (como antes).
        r = await d.http.patch(f"{API}/admin/users/{d.admin.id}/role", headers=_cabecera(d.admin), json={"role_id": None})
        assert r.status_code == 403, r.text
        # A otro, el super le cambia el rol como siempre.
        r = await d.http.patch(f"{API}/admin/users/{d.ana.id}/role", headers=_cabecera(d.super), json={"role_id": None})
        assert r.status_code == 200, r.text
    correr(prueba, monkeypatch)


# --- H-104 ---------------------------------------------------------------------

@con_base
def test_cada_uno_corrige_su_nombre_y_queda_anotado(monkeypatch):
    from sqlalchemy import select

    from app.models.audit_log import AuditLog
    from app.models.user import User

    async def prueba(d):
        r = await d.http.patch(f"{API}/auth/me/nombre", headers=_cabecera(d.ana), json={"full_name": "  Ana María  "})
        assert r.status_code == 200, r.text
        assert r.json() == {"full_name": "Ana María"}
        me = await d.http.get(f"{API}/auth/me", headers=_cabecera(d.ana))
        assert me.json()["full_name"] == "Ana María"
        async with d.Sesion() as s:
            assert (await s.get(User, d.ana.id)).full_name == "Ana María"
            filas = (await s.execute(select(AuditLog).where(AuditLog.user_id == d.ana.id))).scalars().all()
        assert [(f.action, f.details) for f in filas] == [("user.update_name", {"antes": "ana", "despues": "Ana María"})]
        # Vacío o largo, no.
        for malo in ("   ", "a" * 256):
            r = await d.http.patch(f"{API}/auth/me/nombre", headers=_cabecera(d.ana), json={"full_name": malo})
            assert r.status_code == 422, r.text
    correr(prueba, monkeypatch)


@con_base
def test_una_sucursal_no_se_cambia_el_nombre(monkeypatch):
    from app.models.user import User

    async def prueba(d):
        r = await d.http.patch(f"{API}/auth/me/nombre", headers=_cabecera(d.local), json={"full_name": "Otro local"})
        assert r.status_code == 403, r.text
        async with d.Sesion() as s:
            assert (await s.get(User, d.local.id)).full_name == "local"
        # Sin sesión, nada.
        assert (await d.http.patch(f"{API}/auth/me/nombre", json={"full_name": "X"})).status_code == 401
    correr(prueba, monkeypatch)


# --- Sin base ------------------------------------------------------------------

def test_el_nombre_de_la_cuenta_se_valida_en_palabras():
    from app.schemas.auth import NOMBRE_MAXIMO, nombre_de_cuenta

    assert nombre_de_cuenta("  Ana  ") == "Ana"
    assert nombre_de_cuenta("a" * NOMBRE_MAXIMO) == "a" * NOMBRE_MAXIMO
    for malo, dice in (("   ", "Escribí el nombre"), ("a" * (NOMBRE_MAXIMO + 1), "hasta 255")):
        with pytest.raises(ValueError, match=dice):
            nombre_de_cuenta(malo)
