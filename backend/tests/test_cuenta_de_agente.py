"""Cuenta de agente (0092, 25/11/2026): sin cambio de contraseña.

Ivan: «un check… para que el usuario, una vez que yo lo cree, no tenga que
luego cambiar la contraseña después de la primera vez que entra», para la
cuenta de Valentina, que entra sola desde la nube. Cubre también el cambio
cada 60 días (si no, a los dos meses quedaría trabada sin que nadie se
entere). Solo el superadmin la crea, y nunca para una cuenta externa.
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.core import deps

URL = os.environ.get("TEST_DATABASE_URL")


def _pide(*, clave_fija: bool, primera_vez=False, dias: int | None = None) -> bool:
    cambiada = None if dias is None else datetime.now(timezone.utc) - timedelta(days=dias)
    u = SimpleNamespace(must_change_password=primera_vez, password_changed_at=cambiada, clave_fija=clave_fija)
    return asyncio.run(deps._needs_password_change(u, db=None, es_sucursal=False))


def test_a_una_cuenta_de_agente_no_se_le_pide_cambiar_la_contrasena():
    assert not _pide(clave_fija=True, primera_vez=True)
    assert not _pide(clave_fija=True, dias=400)


def test_a_las_demas_se_les_sigue_pidiendo():
    assert _pide(clave_fija=False, primera_vez=True)
    assert _pide(clave_fija=False, dias=61)
    assert not _pide(clave_fija=False, dias=10)


if URL:
    from app.models.user import User
    from test_tablero_agencia_api import API, Cliente, _persona, correr

_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


@_con_base
def test_el_superadmin_crea_la_cuenta_de_agente_y_entra_sin_cambiar_la_contrasena():
    async def prueba(d):
        promo = Cliente(d.http, d.promo)  # superadmin
        email, clave = f"valentina.{d.sufijo}@internal.prueba", "Clave-de-agente-1"
        r = await promo.post("/admin/users", json={"email": email, "full_name": "Valentina Agente", "password": clave,
                                                   "clave_fija": True})
        assert r.status_code == 201, r.text
        nuevo = r.json()["id"]
        async with d.Sesion() as s:
            u = await s.get(User, nuevo)
            assert u.clave_fija is True and u.must_change_password is False
        # Entra con la contraseña que le pusieron y usa la plataforma sin el cambio forzado.
        r = await d.http.post(API + "/auth/login", json={"email": email, "password": clave})
        assert r.status_code == 200, r.text
        token = r.json()["access_token"]
        r = await d.http.get(API + "/guia", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200, r.text
        # Ni a los 100 días se le pide.
        async with d.Sesion() as s:
            (await s.get(User, nuevo)).password_changed_at = datetime.now(timezone.utc) - timedelta(days=100)
            await s.commit()
        assert (await d.http.get(API + "/guia", headers={"Authorization": f"Bearer {token}"})).status_code == 200
        # En la lista del panel se ve que es de agente.
        lista = {x["id"]: x for x in (await promo.get("/admin/users")).json()}
        assert lista[nuevo]["clave_fija"] is True

        # Una común: la primera vez sí se le pide.
        r = await promo.post("/admin/users", json={"email": f"comun.{d.sufijo}@ti.uy", "full_name": "Comun",
                                                   "password": "Clave-comun-12"})
        assert r.status_code == 201
        r = await d.http.post(API + "/auth/login", json={"email": f"comun.{d.sufijo}@ti.uy", "password": "Clave-comun-12"})
        t2 = r.json().get("access_token")
        r = await d.http.get(API + "/guia", headers={"Authorization": f"Bearer {t2}"})
        assert r.status_code == 403 and "PASSWORD_CHANGE_REQUIRED" in r.text
    correr(prueba)


@_con_base
def test_solo_el_superadmin_y_nunca_una_externa():
    async def prueba(d):
        gestor = Cliente(d.http, await _persona(d, "Gestor Agentes", permisos=("platform.users.manage", "calendario.view")))
        r = await gestor.post("/admin/users", json={"email": f"x.{d.sufijo}@internal.prueba", "full_name": "X",
                                                    "password": "Clave-de-agente-1", "clave_fija": True})
        assert r.status_code == 403
        promo = Cliente(d.http, d.promo)
        r = await promo.post("/admin/users", json={"email": f"y.{d.sufijo}@pampa.uy", "full_name": "Y",
                                                   "password": "Clave-de-agente-1", "clave_fija": True,
                                                   "es_externo": True, "empresa": "Agencia Y"})
        assert r.status_code == 422
    correr(prueba)


# ---------------------------------------------------------------------------
# Ponerla y sacarla después de creada (H-147, 04/12/2026)
# ---------------------------------------------------------------------------
# Martina a ciegas dio de alta a «Sofía Gómez» y un toque de más la dejó
# automática: nunca se le iba a pedir cambiar la contraseña y el panel no
# tenía cómo sacarlo. PATCH /admin/users/{id}/clave-fija: solo el superadmin.


@_con_base
def test_el_superadmin_saca_y_pone_la_cuenta_automatica():
    async def prueba(d):
        from sqlalchemy import select

        from app.models.audit_log import AuditLog
        promo = Cliente(d.http, d.promo)
        email, clave = f"sofia.{d.sufijo}@ti.uy", "Clave-de-Sofia-1"
        r = await promo.post("/admin/users", json={"email": email, "full_name": "Sofía Gómez", "password": clave,
                                                   "clave_fija": True})
        assert r.status_code == 201, r.text
        sofia = r.json()["id"]
        r = await d.http.post(API + "/auth/login", json={"email": email, "password": clave})
        token = {"Authorization": f"Bearer {r.json()['access_token']}"}
        assert (await d.http.get(API + "/guia", headers=token)).status_code == 200

        # Se la saca: es una persona, la próxima vez se le pide una contraseña propia.
        r = await promo.patch(f"/admin/users/{sofia}/clave-fija", json={"clave_fija": False})
        assert r.status_code == 200, r.text
        assert r.json() == {"id": sofia, "clave_fija": False}
        async with d.Sesion() as s:
            u = await s.get(User, sofia)
            assert u.clave_fija is False and u.must_change_password is True
        r = await d.http.get(API + "/guia", headers=token)
        assert r.status_code == 403 and "PASSWORD_CHANGE_REQUIRED" in r.text
        lista = {x["id"]: x for x in (await promo.get("/admin/users")).json()}
        assert lista[sofia]["clave_fija"] is False

        # Y se la vuelve a poner: entra sin el cambio forzado.
        r = await promo.patch(f"/admin/users/{sofia}/clave-fija", json={"clave_fija": True})
        assert r.status_code == 200 and r.json()["clave_fija"] is True
        async with d.Sesion() as s:
            u = await s.get(User, sofia)
            assert u.clave_fija is True and u.must_change_password is False
        assert (await d.http.get(API + "/guia", headers=token)).status_code == 200

        # Queda anotado quién lo cambió y cómo estaba.
        async with d.Sesion() as s:
            filas = (await s.execute(
                select(AuditLog).where(AuditLog.action == "admin.user.clave_fija", AuditLog.resource_id == str(sofia))
                .order_by(AuditLog.id)
            )).scalars().all()
        assert [(f.user_id, f.details["antes"], f.details["despues"]) for f in filas] == [
            (d.promo.id, True, False), (d.promo.id, False, True)]
    correr(prueba)


@_con_base
def test_cambiar_si_es_automatica_solo_el_superadmin_y_no_a_cualquiera():
    async def prueba(d):
        from app.models.local_asignacion import LocalAsignacion
        promo = Cliente(d.http, d.promo)
        persona = await _persona(d, "Persona Comun")
        # Quien gestiona usuarios pero no es superadmin: no (ni al crear puede).
        gestor = Cliente(d.http, await _persona(d, "Gestor Agentes", permisos=("platform.users.manage", "calendario.view")))
        r = await gestor.patch(f"/admin/users/{persona.id}/clave-fija", json={"clave_fija": True})
        assert r.status_code == 403 and "superadmin" in r.json()["detail"]
        # Una cuenta externa, un login de sucursal o un superadmin, nunca.
        r = await promo.patch(f"/admin/users/{d.a1.id}/clave-fija", json={"clave_fija": True})
        assert r.status_code == 422
        local = await _persona(d, "Local Centro")
        async with d.Sesion() as s:
            s.add(LocalAsignacion(user_id=local.id, local_nombre=f"Centro {d.sufijo}"))
            await s.commit()
        r = await promo.patch(f"/admin/users/{local.id}/clave-fija", json={"clave_fija": True})
        assert r.status_code == 422
        # El superadmin a sí mismo tampoco: es una persona.
        r = await promo.patch(f"/admin/users/{d.promo.id}/clave-fija", json={"clave_fija": True})
        assert r.status_code == 422
        r = await promo.patch("/admin/users/999999999/clave-fija", json={"clave_fija": True})
        assert r.status_code == 404
        # Nada de eso tocó a nadie.
        async with d.Sesion() as s:
            for uid in (persona.id, d.a1.id, local.id, d.promo.id):
                assert not (await s.get(User, uid)).clave_fija
    correr(prueba)


# ---------------------------------------------------------------------------
# «Arranca sin permisos» al lado de un rol que trae 20 (H-147 / H-061)
# ---------------------------------------------------------------------------

@_con_base
def test_la_descripcion_vieja_del_rol_usuario_se_corrige_sola_y_la_propia_no():
    async def prueba():
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine
        from sqlalchemy.pool import NullPool

        from app.core.tenant_migration import _DESCRIPCION_VIEJA_DE_USUARIO, corregir_descripciones_viejas
        from app.models.role import DEFAULT_ROLES
        hoy = next(r["description"] for r in DEFAULT_ROLES if r["name"] == "Usuario")
        engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
        try:
            async with engine.connect() as conn:
                trans = await conn.begin()
                try:
                    await conn.execute(text("""
                        INSERT INTO roles (name, description, permissions, is_system, view_only)
                        VALUES ('Usuario', :d, '[]', TRUE, FALSE)
                        ON CONFLICT (name) DO UPDATE SET description = :d
                    """), {"d": _DESCRIPCION_VIEJA_DE_USUARIO})
                    desc = lambda: conn.scalar(text("SELECT description FROM roles WHERE name = 'Usuario'"))  # noqa: E731
                    await corregir_descripciones_viejas(conn)
                    assert await desc() == hoy
                    # Correrla de nuevo no cambia nada.
                    await corregir_descripciones_viejas(conn)
                    assert await desc() == hoy
                    # Si alguien la escribió a mano, se respeta.
                    await conn.execute(text("UPDATE roles SET description = 'La de la casa' WHERE name = 'Usuario'"))
                    await corregir_descripciones_viejas(conn)
                    assert await desc() == "La de la casa"
                finally:
                    await trans.rollback()
        finally:
            await engine.dispose()
    asyncio.run(prueba())
