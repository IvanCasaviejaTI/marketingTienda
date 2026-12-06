"""Revisión de seguridad del 03/12/2026 (Ivan: «estamos ya con data delicada…
necesitamos mucho refuerzo en lo que es la seguridad»): las cuentas que ven
Clientes VIP, las sesiones, el bloqueo por intentos, el rastro de quién mira
los datos y los Excel.

Lo puro corre siempre; lo que pasa por la API usa la base de
TEST_DATABASE_URL, como test_relacionados.py.
"""
import asyncio
import os
import uuid
from datetime import date, datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import settings
from app.core.security import _JWT_SECRET, create_refresh_token, decode_token

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")
API = "/api/v1"
CLAVE = "Clave-de-prueba-1"


# --- Lo puro ------------------------------------------------------------------

def test_el_pase_de_renovar_lleva_cuando_se_entro_y_no_se_estira():
    inicio = datetime.now(timezone.utc) - timedelta(days=3)
    datos = decode_token(create_refresh_token(7, inicio))
    assert datos["ini"] == int(inicio.timestamp())
    # Vence a los 7 días de haber entrado, no a los 7 de esta renovación.
    assert abs(datos["exp"] - (inicio + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)).timestamp()) < 2


def test_el_csv_de_clientes_vip_no_deja_formulas_y_respeta_los_numeros():
    from app.services.clientes_vip import _celda

    assert _celda("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert _celda("@SUMA(A1)") == "'@SUMA(A1)"
    assert _celda("+59899") == "'+59899"
    assert _celda(-1234) == "-1234"  # un número negativo queda como está
    assert _celda("Pocitos") == "Pocitos"
    assert _celda(date(2026, 10, 1)) == "2026-10"


def test_el_excel_de_rrss_guarda_como_texto_lo_que_empieza_con_igual():
    from openpyxl import Workbook

    from app.services.rrss.excel import _poner_texto

    ws = Workbook().active
    _poner_texto(ws["A1"], "=CMD()")
    _poner_texto(ws["A2"], "foto.jpg")
    _poner_texto(ws["A3"], 3)
    assert (ws["A1"].data_type, ws["A1"].value) == ("s", "=CMD()")
    assert ws["A2"].value == "foto.jpg" and ws["A3"].value == 3


# --- Por la API -----------------------------------------------------------------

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
    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(timezone.utc)
    clave = hash_password(CLAVE)
    async with Sesion() as s:
        def persona(nombre, permisos=(), **extra):
            u = User(email=f"{nombre}.{sufijo}@prueba-seguridad.test", full_name=nombre, hashed_password=clave,
                     permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                     must_change_password=False, password_changed_at=ahora, **extra)
            s.add(u)
            return u
        d.admin = persona("admin", ["platform.users.view", "platform.users.manage"])
        d.vip = persona("vip", ["clientes_vip.view"])
        d.agente = persona("agente", [], clave_fija=True)
        d.comun = persona("comun", ["precios.search"])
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


@con_base
def test_un_admin_no_puede_quedarse_con_una_cuenta_que_ve_clientes_vip(monkeypatch):
    """Un admin que le cambiaba la contraseña o el mail a quien ve Clientes VIP
    (o a la cuenta de agente de Valentina) se quedaba con su acceso."""
    async def prueba(d):
        for victima in (d.vip, d.agente):
            r = await d.http.post(f"{API}/admin/users/{victima.id}/reset-password", headers=_cabecera(d.admin))
            assert r.status_code == 403, r.text
            r = await d.http.patch(f"{API}/admin/users/{victima.id}", headers=_cabecera(d.admin),
                                   json={"email": f"otro.{uuid.uuid4().hex[:6]}@ejemplo.com.uy"})
            assert r.status_code == 403, r.text
        # A una cuenta común la sigue pudiendo atender.
        r = await d.http.post(f"{API}/admin/users/{d.comun.id}/reset-password", headers=_cabecera(d.admin))
        assert r.status_code == 200, r.text
    correr(prueba, monkeypatch)


@con_base
def test_cerrar_sesion_la_cierra_de_verdad(monkeypatch):
    async def prueba(d):
        # Un pase de renovar de hace un rato (el margen de 2 s es para los recién dados).
        hace_un_rato = datetime.now(timezone.utc) - timedelta(minutes=5)
        viejo = jwt.encode({"sub": str(d.comun.id), "iat": hace_un_rato, "exp": hace_un_rato + timedelta(days=7),
                            "type": "refresh", "ini": int(hace_un_rato.timestamp())}, _JWT_SECRET,
                           algorithm=settings.JWT_ALGORITHM)
        r = await d.http.post(f"{API}/auth/refresh", json={"refresh_token": viejo})
        assert r.status_code == 200, r.text
        r = await d.http.post(f"{API}/auth/logout", json={"refresh_token": viejo})
        assert r.status_code == 204
        r = await d.http.post(f"{API}/auth/refresh", json={"refresh_token": viejo})
        assert r.status_code == 401
        # Sin pase, cerrar sesión sigue contestando bien.
        assert (await d.http.post(f"{API}/auth/logout")).status_code == 204
    correr(prueba, monkeypatch)


@con_base
def test_la_sesion_dura_como_mucho_siete_dias_desde_que_se_entro(monkeypatch):
    async def prueba(d):
        reciente = create_refresh_token(d.comun.id, datetime.now(timezone.utc) - timedelta(days=2))
        r = await d.http.post(f"{API}/auth/refresh", json={"refresh_token": reciente})
        assert r.status_code == 200, r.text
        # La renovación conserva cuándo se entró.
        assert decode_token(r.json()["refresh_token"])["ini"] == decode_token(reciente)["ini"]
        # Un pase vigente pero de una sesión de hace 8 días ya no renueva.
        hace_8 = datetime.now(timezone.utc) - timedelta(days=8)
        estirado = jwt.encode({"sub": str(d.comun.id), "iat": datetime.now(timezone.utc),
                               "exp": datetime.now(timezone.utc) + timedelta(days=1), "type": "refresh",
                               "ini": int(hace_8.timestamp())}, _JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
        r = await d.http.post(f"{API}/auth/refresh", json={"refresh_token": estirado})
        assert r.status_code == 401
    correr(prueba, monkeypatch)


@con_base
def test_muchos_intentos_a_la_vez_bloquean_la_cuenta(monkeypatch):
    """Los intentos paralelos alcanzan el tope; los que llegan tras el bloqueo no cuentan."""
    from app.models.user import User

    async def prueba(d):
        email = d.comun.email
        rs = await asyncio.gather(*[d.http.post(f"{API}/auth/login", json={"email": email, "password": f"mala-{i}"})
                                    for i in range(12)])
        assert all(r.status_code == 401 for r in rs)
        async with d.Sesion() as s:
            u = await s.get(User, d.comun.id)
            assert 5 <= u.failed_login_attempts <= len(rs) and u.locked_until is not None
        # Bloqueada: ni la contraseña correcta entra.
        r = await d.http.post(f"{API}/auth/login", json={"email": email, "password": CLAVE})
        assert r.status_code == 401
        # Vencido el bloqueo, la cuenta empieza de nuevo y la correcta entra.
        async with d.Sesion() as s:
            u = await s.get(User, d.comun.id)
            u.locked_until = datetime.now(timezone.utc) - timedelta(minutes=1)
            await s.commit()
        r = await d.http.post(f"{API}/auth/login", json={"email": email, "password": CLAVE})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            u = await s.get(User, d.comun.id)
            assert u.failed_login_attempts == 0 and u.locked_until is None
    correr(prueba, monkeypatch)


@con_base
def test_queda_anotado_quien_baja_datos_de_clientes_vip(monkeypatch):
    from sqlalchemy import select

    from app.models.audit_log import AuditLog

    async def prueba(d):
        r = await d.http.get(f"{API}/clientes-vip/datos", params={"tabla": "clientes"}, headers=_cabecera(d.vip))
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            filas = (await s.execute(select(AuditLog).where(AuditLog.user_id == d.vip.id))).scalars().all()
        assert [(f.action, f.resource_id) for f in filas] == [("clientes_vip.datos.bajar", "clientes")]
    correr(prueba, monkeypatch)


@con_base
def test_al_cambiar_la_contrasena_mueren_los_otros_links_de_recuperacion(monkeypatch):
    from sqlalchemy import func, select

    from app.api.routes.auth import hash_de_token
    from app.models.password_reset_token import PasswordResetToken

    async def prueba(d):
        async with d.Sesion() as s:
            for t in ("link-uno", "link-dos"):
                s.add(PasswordResetToken(token=hash_de_token(t + d.comun.email), user_id=d.comun.id,
                                         expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            await s.commit()
        r = await d.http.post(f"{API}/auth/reset-password",
                              json={"token": "link-uno" + d.comun.email, "new_password": "Otra-clave-2"})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            quedan = (await s.execute(select(func.count()).select_from(PasswordResetToken)
                                      .where(PasswordResetToken.user_id == d.comun.id))).scalar_one()
        assert quedan == 0
    correr(prueba, monkeypatch)
