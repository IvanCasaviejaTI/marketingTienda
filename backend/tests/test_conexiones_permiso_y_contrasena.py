"""Conexiones: la contraseña equivocada y la falta de permiso ya no se confunden (H-013).

Antes las dos eran 403 y la pantalla decía «Contraseña incorrecta» a quien escribía bien su clave pero no tenía
connections.manage. Ahora la contraseña equivocada es 400 (como en /auth/change-password) y el 403 es el del
permiso. Por la API entera (httpx contra la app), con la persona y la base de mentira; sin Postgres.
"""
import asyncio
from types import SimpleNamespace

import httpx

from app.core.security import hash_password

CLAVE = "la-clave-de-verdad-123"
HASH = hash_password(CLAVE)
CONEXION = {"platform": "meta", "account_id": "123", "access_token": "EAAB-falso"}


class _Res:
    def __init__(self, fila):
        self.fila = fila

    def scalar_one_or_none(self):
        return self.fila


class BaseDeMentira:
    def __init__(self, existente=None):
        self.existente = existente
        self.agregados = []

    async def execute(self, *_a, **_k):
        return _Res(self.existente)

    def add(self, objeto):
        self.agregados.append(objeto)

    async def flush(self):
        pass

    async def commit(self):
        pass

    async def rollback(self):
        pass

    async def close(self):
        pass


def _pedir(permisos, metodo, ruta, cuerpo, base=None):
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter
    from app.main import app

    persona = SimpleNamespace(id=4, email="persona@prueba.test", is_superuser=False, es_externo=False,
                              permissions=list(permisos), hashed_password=HASH)
    db = base or BaseDeMentira()

    async def _db():
        yield db

    async def _correr():
        app.dependency_overrides[get_current_user] = lambda: persona
        app.dependency_overrides[get_db] = _db
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba/api/v1") as c:
            return await c.request(metodo, ruta, json=cuerpo)

    antes = limiter.enabled
    limiter.enabled = False
    try:
        return asyncio.run(_correr()), db
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_db, None)
        limiter.enabled = antes


def test_sin_permiso_de_gestionar_es_403_aunque_la_clave_este_bien():
    r, db = _pedir(["connections.view"], "POST", "/connections/", {**CONEXION, "current_password": CLAVE})
    assert r.status_code == 403
    assert r.json()["detail"] == "Permiso requerido: connections.manage"
    assert db.agregados == []


def test_con_permiso_y_la_clave_equivocada_es_400_y_no_403():
    r, db = _pedir(["connections.manage"], "POST", "/connections/", {**CONEXION, "current_password": "otra"})
    assert r.status_code == 400 and r.json()["detail"] == "Tu contraseña no es correcta"
    assert db.agregados == []


def test_borrar_con_la_clave_equivocada_tambien_es_400():
    r, _ = _pedir(["connections.manage"], "DELETE", "/connections/7", {"current_password": "otra"})
    assert r.status_code == 400 and r.json()["detail"] == "Tu contraseña no es correcta"


def test_una_cuenta_ya_conectada_lo_dice_en_castellano():
    r, db = _pedir(["connections.manage"], "POST", "/connections/", {**CONEXION, "current_password": CLAVE},
                   base=BaseDeMentira(existente=SimpleNamespace(id=1)))
    assert r.status_code == 409 and r.json()["detail"] == "Esa cuenta ya está conectada"
    assert db.agregados == []
