"""Ramiro en la Validación de RRSS (Ivan, 15/12/2026: «en validación de RRSS sigue estando Tinín en lugar
del nuevo agente… el asistente de cada uno debe ser el que tiene la tarea»). Ver
app/services/rrss/ramiro_chat.py."""
import asyncio
from types import SimpleNamespace

import pytest

from app.services import agentes
from app.services.rrss import ramiro_chat as rc
from app.services.rrss import reglas

ADMIN = SimpleNamespace(id=3, full_name="Emi", permissions=["platform.admin"], is_superuser=False)
COMUN = SimpleNamespace(id=4, full_name="Pepe", permissions=["rrss.view"], is_superuser=False)


def test_es_ramiro_con_como_valida_y_los_legales():
    s = rc.sistema("LO QUE APRENDISTE:\n- Combos: ojo con «unidad».", COMUN)
    assert s.startswith("Sos Ramiro") and "Escuadrón Lechuza" in s
    assert "la validación de Redes Sociales" in s                      # su tarea, la de agentes.TAREAS
    assert "letra por letra" in s and "nunca inventes un resultado" in s
    assert reglas.LEGAL_BASES in s and reglas.LEGAL_ALCOHOL in s
    assert "precio regular no va tachado" in s
    assert "- Combos: ojo con «unidad»." in s                          # su memoria de RRSS
    for viejo in ("Tinín", "CatTi", "Don Tino"):
        assert viejo not in s.split("CÓMO VALIDÁS")[0], viejo
    assert agentes.INSTRUCCION_NO_PUEDE_PEDIR in s
    assert agentes.INSTRUCCION_PUEDE_PEDIR in rc.sistema("", ADMIN)


def test_cada_placa_dice_que_no_coincide():
    imagen = SimpleNamespace(nombre_archivo="leche.png", estado="diferencias", resultado={
        "filas": [
            {"campo": "precio", "etiqueta": "Precio", "placa": "$ 59", "mailing": "$ 55", "estado": "diferente", "nota": ""},
            {"campo": "descripcion", "etiqueta": "Descripción", "placa": "Leche", "mailing": "Leche", "estado": "ok"},
        ],
        "error": None, "sin_pareja": None})
    assert rc.placa_resumida(imagen) == {
        "placa": "leche.png", "estado": "diferencias",
        "no_coincide": [{"que": "Precio", "dice_la_placa": "$ 59", "dice_la_fuente": "$ 55", "nota": None}],
        "error": None, "sin_pareja": None,
    }
    # Una placa que no se pudo leer: sin filas, con su error.
    rota = SimpleNamespace(nombre_archivo="x.png", estado="error", resultado={"filas": [], "error": "No se pudo leer"})
    assert rc.placa_resumida(rota)["error"] == "No se pudo leer"


def test_una_validacion_que_ya_no_esta():
    class Base:
        async def get(self, _modelo, _id):
            return None

    r = asyncio.run(rc._herramienta(Base(), "ver_validacion", {"id": 99}))
    assert "se borran solas" in r


class _Bloque(SimpleNamespace):
    pass


class _ClienteSimulado:
    def __init__(self, *a, **k):
        self.messages = self

    async def create(self, **pedido):
        assert pedido["tools"] == rc.HERRAMIENTAS and pedido["system"].startswith("Sos Ramiro")
        return SimpleNamespace(stop_reason="end_turn", usage=SimpleNamespace(input_tokens=50, output_tokens=10),
                               content=[_Bloque(type="text", text="Comparo letra por letra contra el mailing.")])


def test_contesta_y_anota_lo_que_gasto(monkeypatch):
    monkeypatch.setattr(rc.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(rc.anthropic, "AsyncAnthropic", _ClienteSimulado)
    usos = []

    async def registrar(_db, user_id, feature, *_a):
        usos.append((user_id, feature))

    async def memoria(_db, ambito):
        assert ambito == "rrss"
        return ""

    monkeypatch.setattr(rc, "log_ai_usage", registrar)
    monkeypatch.setattr(rc.agentes, "memoria", memoria)
    r = asyncio.run(rc.hablar("¿cómo validás?", [], object(), 4, usuario=COMUN))
    assert r["respuesta"] == "Comparo letra por letra contra el mailing."
    assert usos == [(4, "rrss_ramiro")]


# ---------------------------------------------------------------------------
# La ruta
# ---------------------------------------------------------------------------

def _usuario(*permisos):
    return SimpleNamespace(id=7, full_name="X", permissions=list(permisos), is_superuser=False, es_externo=False,
                           mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True)


@pytest.fixture
def cliente(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    from app.api.routes import rrss as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    estado = {"usuario": _usuario("rrss.view"), "usados": 0}

    class Base:
        async def scalar(self, _q):
            return estado["usados"]

        async def commit(self):
            pass

        async def rollback(self):
            pass

    async def base():
        yield Base()

    async def hablar(mensaje, historial, _db, user_id, **_kw):
        return {"respuesta": f"eco: {mensaje}", "usage_items": [{"input_tokens": 10, "output_tokens": 5}]}

    monkeypatch.setattr(rc, "hablar", hablar)
    monkeypatch.setattr("app.core.config.settings.ANTHROPIC_API_KEY", "x")
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    limiter.reset()
    return TestClient(app), estado


def test_contesta_con_lo_que_gasto(cliente):
    c, _ = cliente
    r = c.post("/rrss/ramiro/hablar", json={"mensaje": "¿qué encontraste hoy?", "historial": []})
    assert r.status_code == 200
    assert r.json() == {"respuesta": "eco: ¿qué encontraste hoy?",
                        "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}}


def test_sin_acceso_a_rrss_no_le_habla(cliente):
    c, estado = cliente
    estado["usuario"] = _usuario("calendario.view")
    assert c.post("/rrss/ramiro/hablar", json={"mensaje": "hola"}).status_code == 403


def test_tiene_tope_por_dia(cliente):
    c, estado = cliente
    estado["usados"] = 80
    r = c.post("/rrss/ramiro/hablar", json={"mensaje": "hola"})
    assert r.status_code == 429 and "Mañana seguimos" in r.json()["detail"]
