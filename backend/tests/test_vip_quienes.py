"""A quiénes les contesta Valentina en Clientes VIP (21/12/2026).

Su lista estaba escrita a mano en la rutina y quedaba afuera gente con acceso. Ahora sale de la plataforma:

- la regla (clientes_vip.correos_con_acceso): las personas activas del equipo con el permiso de ver Clientes VIP (o
  superadmin), sin las cuentas automáticas (las de agente), las externas, las de prueba ni la de quien pregunta;
- la ruta (GET /clientes-vip/quienes): solo para quien carga (la cuenta de Valentina);
- el comando (vip_api.py quienes): la lista separada por coma, con Ivan (CORREO_COPIA_SIEMPRE), lista para
  --permitidos; si la plataforma no devuelve a nadie, corta.

Nombres y direcciones inventados.
"""
import importlib.util
import io
import json
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import clientes_vip as vip

VIP_API = Path(__file__).resolve().parents[2] / ".claude" / "skills" / "clientes-vip-analisis" / "scripts" / "vip_api.py"


def _cuenta(*permisos, email, uid=7, super_=False, clave_fija=False, externo=False, activa=True):
    return SimpleNamespace(id=uid, full_name="Alguien", email=email, permissions=list(permisos), is_superuser=super_,
                           clave_fija=clave_fija, es_externo=externo, is_active=activa, empresa=None,
                           mundos=["tienda_inglesa"], calendario_alcance="todo")


VALENTINA = _cuenta("clientes_vip.view", "clientes_vip.cargar", "escuadron.contar", email="valentina@ejemplo.test",
                    uid=11, clave_fija=True)


def test_la_regla_trae_a_quienes_ven_clientes_vip():
    from app.services.cuentas_de_prueba import CUENTAS

    cuentas = [
        _cuenta("clientes_vip.view", email=" Emilia@Ejemplo.test "),
        _cuenta("clientes_vip.view", "calendario.view", email="carla@ejemplo.test"),
        _cuenta("clientes_vip.view", email="carla@ejemplo.test"),  # repetida
        _cuenta(email="ivan@ejemplo.test", super_=True),  # el superadmin ve todo
        _cuenta("calendario.view", email="pepe@ejemplo.test"),  # sin el permiso
        _cuenta("clientes_vip.view", email="vieja@ejemplo.test", activa=False),  # dada de baja
        _cuenta("clientes_vip.view", email="agencia@otra.test", externo=True),  # externa
        _cuenta("clientes_vip.view", "clientes_vip.cargar", email="robot@ejemplo.test", clave_fija=True),  # agente
        _cuenta("clientes_vip.view", email=CUENTAS[0].email),  # de prueba
        _cuenta("clientes_vip.view", email="  "),  # sin mail
        VALENTINA,
    ]
    assert vip.correos_con_acceso(cuentas) == ["carla@ejemplo.test", "emilia@ejemplo.test", "ivan@ejemplo.test"]
    # La de quien pregunta, tampoco (aunque no fuera automática).
    assert vip.correos_con_acceso(cuentas, propio="CARLA@ejemplo.test") == ["emilia@ejemplo.test",
                                                                           "ivan@ejemplo.test"]
    assert vip.correos_con_acceso([]) == []


class _Filas:
    def __init__(self, filas):
        self.filas = filas

    def all(self):
        return self.filas


class _Sesion:
    """Lo justo de una sesión: devuelve las cuentas activas del equipo, como la consulta."""

    def __init__(self, cuentas):
        self.cuentas = cuentas

    async def execute(self, _consulta):
        return _Filas([(c.email, c.permissions, c.is_superuser, c.clave_fija) for c in self.cuentas
                       if c.is_active and not c.es_externo])


def test_la_ruta_es_solo_para_quien_carga():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import clientes_vip as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user

    cuentas = [_cuenta("clientes_vip.view", email="emilia@ejemplo.test"),
               _cuenta(email="ivan@ejemplo.test", super_=True),
               _cuenta("calendario.view", email="pepe@ejemplo.test"),
               VALENTINA]
    estado = {"usuario": VALENTINA}

    async def base():
        yield _Sesion(cuentas)

    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    c = TestClient(app)
    r = c.get("/clientes-vip/quienes")
    assert r.status_code == 200, r.text
    assert r.json() == {"correos": ["emilia@ejemplo.test", "ivan@ejemplo.test"]}
    # Quien solo ve Clientes VIP no ve la lista de personas; sin el permiso, menos.
    estado["usuario"] = cuentas[0]
    assert c.get("/clientes-vip/quienes").status_code == 403
    estado["usuario"] = cuentas[2]
    assert c.get("/clientes-vip/quienes").status_code == 403
    # Cargar sin ver, tampoco (como el resto de lo de Valentina).
    estado["usuario"] = _cuenta("clientes_vip.cargar", email="solo.carga@ejemplo.test")
    assert c.get("/clientes-vip/quienes").status_code == 403


# ---------------------------------------------------------------------------
# vip_api.py quienes
# ---------------------------------------------------------------------------

def _vip():
    if not VIP_API.is_file():
        pytest.skip("No está el cliente de Clientes VIP (.claude/skills)")
    spec = importlib.util.spec_from_file_location("vip_api_quienes", VIP_API)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class _Respuesta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _plataforma(monkeypatch, modulo, correos):
    def abrir(req, timeout=None):
        ruta = req.full_url.split("/api/v1", 1)[1]
        if ruta == "/clientes-vip/quienes":
            return _Respuesta(json.dumps({"correos": correos}).encode())
        raise urllib.error.HTTPError(req.full_url, 404, "no", {}, io.BytesIO(b"{}"))

    monkeypatch.setattr(modulo.urllib.request, "urlopen", abrir)


def test_el_comando_da_la_lista_con_ivan(monkeypatch):
    v = _vip()
    _plataforma(monkeypatch, v, ["emilia@ejemplo.test", "Carla@Ejemplo.test", "ivan@ejemplo.test"])
    monkeypatch.setenv("CORREO_COPIA_SIEMPRE", "ivan@ejemplo.test")
    assert v.quienes() == "emilia@ejemplo.test,carla@ejemplo.test,ivan@ejemplo.test"
    # Si Ivan no tiene cuenta con ese mail, va igual: está siempre en copia.
    monkeypatch.setenv("CORREO_COPIA_SIEMPRE", "ivan.trabajo@ejemplo.test")
    assert v.quienes() == "emilia@ejemplo.test,carla@ejemplo.test,ivan@ejemplo.test,ivan.trabajo@ejemplo.test"


def test_sin_nadie_corta(monkeypatch):
    v = _vip()
    _plataforma(monkeypatch, v, [])
    monkeypatch.setenv("CORREO_COPIA_SIEMPRE", "ivan@ejemplo.test")
    with pytest.raises(SystemExit, match="no devolvió a nadie"):
        v.quienes()


def test_sin_la_ruta_corta_y_la_rutina_usa_el_respaldo(monkeypatch):
    """Con la plataforma vieja (sin la ruta), el comando sale con error: la rutina usa su lista de respaldo."""
    v = _vip()

    def abrir(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 404, "no", {}, io.BytesIO(b'{"detail":"Not Found"}'))

    monkeypatch.setattr(v.urllib.request, "urlopen", abrir)
    with pytest.raises(SystemExit, match="404"):
        v.quienes()
