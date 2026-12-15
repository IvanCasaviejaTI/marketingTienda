"""Valentina en Clientes VIP (Ivan, 15/12/2026: «debería manejar Valentina lo que es el informe VIP,
acá no sé por qué está Don Tino»). Ver app/services/valentina_vip.py."""
import asyncio
from types import SimpleNamespace

import pytest

from app.services import valentina_vip as vv

TABLERO = {
    "ultimo_mes": "2026-11", "clientes": 1200,
    "segmentos": [{"segmento": "En riesgo", "clientes": 90}, {"segmento": "Creciendo", "clientes": 300}],
    "prediccion_valentina": {"venta": 123456, "desde": 110000, "hasta": 130000},
    "informe": {"mes": "2026-11", "analisis": "## Noviembre\nLos de Carrasco crecieron 8%."},
}
NOTAS = [
    {"tema": "Fiestas", "texto": "En diciembre la venta sube   20%.", "activo": True},
    {"tema": "_correo_procesado", "texto": "abc", "activo": True},
    {"tema": "Vieja", "texto": "no vale", "activo": False},
]


def test_es_valentina_con_su_informe_y_su_memoria():
    s = vv.sistema(TABLERO, NOTAS)
    assert s.startswith("Sos Valentina, economista y estadística del Escuadrón Lechuza")
    assert "confidencial" in s and "nunca inventes un número" in s
    assert "hasta 2026-11, 1200 clientes VIP" in s and "En riesgo: 90 clientes" in s
    assert "Los de Carrasco crecieron 8%." in s
    assert "- Fiestas: En diciembre la venta sube 20%." in s
    assert "_correo_procesado" not in s and "no vale" not in s      # lo interno y lo retirado no
    for viejo in ("Don Tino", "Doña Tina"):
        assert viejo not in s.split("REGLA")[0]
    assert "Todavía no hay datos cargados" in vv.sistema({"ultimo_mes": None}, [])


def test_el_filtro_que_pone_en_la_lista_es_valido():
    assert vv.filtro_valido({"segmento": "En riesgo", "buscar": "  Carrasco  ", "orden": "caida"}) == {
        "segmento": "En riesgo", "buscar": "Carrasco", "orden": "caida"}
    assert vv.filtro_valido({"segmento": "Inventado", "orden": "cualquiera", "buscar": "x" * 99}) == {
        "segmento": None, "buscar": "x" * 40, "orden": "riesgo"}


class _Bloque(SimpleNamespace):
    pass


class _ClienteSimulado:
    """Primero pide poner un filtro en la lista y después contesta."""

    def __init__(self, *a, **k):
        self.messages = self
        self.vueltas = 0

    async def create(self, **pedido):
        self.vueltas += 1
        uso = SimpleNamespace(input_tokens=100, output_tokens=20)
        if self.vueltas == 1:
            assert pedido["tools"] == vv.HERRAMIENTAS and "Valentina" in pedido["system"]
            return SimpleNamespace(stop_reason="tool_use", usage=uso, content=[_Bloque(
                type="tool_use", id="t1", name="mostrar_en_la_lista",
                input={"segmento": "En riesgo", "buscar": "Carrasco", "orden": "caida"})])
        return SimpleNamespace(stop_reason="end_turn", usage=uso,
                               content=[_Bloque(type="text", text="Te dejé a la vista los de Carrasco en riesgo.")])


def test_filtra_la_lista_y_lo_cuenta(monkeypatch):
    monkeypatch.setattr(vv.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(vv.anthropic, "AsyncAnthropic", _ClienteSimulado)

    async def tablero(_db):
        return TABLERO

    async def memoria(_db):
        return NOTAS

    usos = []

    async def registrar(_db, user_id, feature, *_a):
        usos.append((user_id, feature))

    monkeypatch.setattr(vv.vip, "tablero", tablero)
    monkeypatch.setattr(vv.vip, "memoria", memoria)
    monkeypatch.setattr(vv, "log_ai_usage", registrar)

    async def anotar(*_a):
        raise AssertionError("no miró ninguna ficha")

    r = asyncio.run(vv.hablar("mostrame los de Carrasco en riesgo", [], object(), 7, anotar))
    assert r["respuesta"] == "Te dejé a la vista los de Carrasco en riesgo."
    assert r["filtro"] == {"segmento": "En riesgo", "buscar": "Carrasco", "orden": "caida"}
    assert usos == [(7, "clientes_vip_valentina")] * 2


def test_cada_ficha_que_mira_queda_anotada(monkeypatch):
    anotadas = []

    async def anotar(accion, que):
        anotadas.append((accion, que))

    class Base:
        async def get(self, _modelo, _id):
            return None

    r = asyncio.run(vv._herramienta(Base(), "ficha_cliente", {"id_cliente": 42}, anotar, {}))
    assert anotadas == [("clientes_vip.valentina.ficha", "42")]
    assert "no está en los datos" in r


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

    from app.api.routes import clientes_vip as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    estado = {"usuario": _usuario("clientes_vip.view"), "usados": 0}

    class Base:
        async def scalar(self, _q):
            return estado["usados"]

        async def commit(self):
            pass

        async def rollback(self):
            pass

        def add(self, _x):
            pass

    async def base():
        yield Base()

    async def hablar(mensaje, historial, _db, user_id, _anotar, **_kw):
        return {"respuesta": f"eco: {mensaje}", "filtro": {"segmento": None, "buscar": "", "orden": "venta"},
                "usage_items": [{"input_tokens": 10, "output_tokens": 5}]}

    monkeypatch.setattr(vv, "hablar", hablar)
    monkeypatch.setattr("app.core.config.settings.ANTHROPIC_API_KEY", "x")
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    limiter.reset()
    return TestClient(app), estado


def test_contesta_con_el_filtro_y_lo_que_gasto(cliente):
    c, _ = cliente
    r = c.post("/clientes-vip/valentina/hablar", json={"mensaje": "los que más compran", "historial": []})
    assert r.status_code == 200
    assert r.json() == {"respuesta": "eco: los que más compran",
                        "filtro": {"segmento": None, "buscar": "", "orden": "venta"},
                        "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}}


def test_sin_acceso_a_clientes_vip_no_le_habla(cliente):
    c, estado = cliente
    estado["usuario"] = _usuario("calendario.view", "ai.don_tino")
    assert c.post("/clientes-vip/valentina/hablar", json={"mensaje": "hola"}).status_code == 403


def test_tiene_tope_por_dia(cliente):
    c, estado = cliente
    estado["usados"] = 80
    r = c.post("/clientes-vip/valentina/hablar", json={"mensaje": "hola"})
    assert r.status_code == 429 and "Mañana seguimos" in r.json()["detail"]
