"""Valentina en Cuentas de Finanzas (Ivan, 15/12/2026: «te dije que revises todas las herramientas, el asistente
de cada uno debe ser el que tiene la tarea»).

/facturacion/cuentas es donde se crean, renombran, desactivan y reactivan las cuentas de Finanzas, que es de
Valentina. Es el mismo chat del dashboard (chat_finanzas.py) con el contexto «cuentas»: arranca con cada cuenta y
lo que tiene cargado (cuentas.cuentas_con_uso), sabe qué pasa al desactivar o renombrar una, y no cambia nada:
eso lo hace la persona en la pantalla. Sin base ni API: la base y el modelo son de mentira.
"""
import asyncio
import json
from types import SimpleNamespace

import pytest

from app.services import agentes
from app.services.facturacion import chat_finanzas as cf
from app.services.facturacion import cuentas as cs
from app.services.tino_personas import REGLA_DE_SOPORTE


def _usuario(*permisos, uid=7):
    return SimpleNamespace(id=uid, full_name="X", permissions=list(permisos), is_superuser=False, es_externo=False,
                           is_active=True)


COMUN = _usuario("ai.finanzas", "facturacion.manage")
ADMIN = _usuario("ai.finanzas", "facturacion.manage", "platform.admin")

_CUENTAS = [SimpleNamespace(id=1, nombre="Marketing", activa=True), SimpleNamespace(id=2, nombre="Eventos", activa=False)]


def test_cada_cuenta_con_lo_que_tiene_cargado():
    datos = cs.armar_cuentas_con_uso(_CUENTAS, {1: 120, None: 3}, {1: 4}, {1: 12})
    assert datos == {
        "cuentas": [
            {"id": 1, "nombre": "Marketing", "activa": True, "movimientos": 120, "canjes": 4,
             "proveedores_que_se_le_recomiendan": 12},
            {"id": 2, "nombre": "Eventos", "activa": False, "movimientos": 0, "canjes": 0,
             "proveedores_que_se_le_recomiendan": 0},
        ],
        "movimientos_sin_cuenta": 3,      # los viejos, de antes de las cuentas
    }
    assert cs.armar_cuentas_con_uso([], {}, {}, {}) == {"cuentas": []}


class _Resultado:
    def __init__(self, valor):
        self.valor = valor

    def all(self):
        return self.valor

    def scalars(self):
        return self


class _Base:
    """Contesta las consultas en el orden en que se hacen."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)

    async def execute(self, _consulta):
        return _Resultado(self.respuestas.pop(0))


def test_lee_las_cuentas_y_cuenta_lo_de_cada_una():
    db = _Base(_CUENTAS, [(1, 120), (None, 3)], [(1, 4)], [(1, 12)])
    assert asyncio.run(cs.cuentas_con_uso(db)) == cs.armar_cuentas_con_uso(_CUENTAS, {1: 120, None: 3}, {1: 4}, {1: 12})
    assert not db.respuestas


def test_en_cuentas_sabe_donde_esta_y_que_pasa_con_cada_una():
    datos = cs.armar_cuentas_con_uso(_CUENTAS, {1: 120, None: 3}, {1: 4}, {1: 12})
    s = cf.sistema("cuentas", None, datos, "LO QUE APRENDISTE:\n- Proveedor X: va a Marketing.", COMUN)
    assert s.startswith("Sos Valentina") and REGLA_DE_SOPORTE in s
    assert "La persona está en Cuentas de Finanzas (/facturacion/cuentas)" in s
    assert "LA PANTALLA DE CUENTAS" in s
    for cosa in ("no borra nada", "siguen sumando en la torta General", "dejan de recomendarse", "Ver inactivas",
                 "No puede haber dos cuentas con el mismo nombre", "no las creás, ni las renombrás ni las desactivás"):
        assert cosa in s, cosa
    assert "- #1 Marketing (activa): 120 movimientos, 4 canjes, 12 proveedores que se le recomiendan solos" in s
    assert "- #2 Eventos (inactiva): 0 movimientos" in s
    assert "Sin cuenta (cargados antes de que hubiera cuentas): 3 movimientos" in s
    assert "- Proveedor X: va a Marketing." in s                 # su memoria de Finanzas
    assert "ESTADO ACTUAL DEL PRESUPUESTO" not in s               # en Cuentas no hace falta el dashboard
    assert agentes.INSTRUCCION_NO_PUEDE_PEDIR in s
    assert agentes.INSTRUCCION_PUEDE_PEDIR in cf.sistema("cuentas", None, datos, "", ADMIN)
    sin_cuentas = cf.sistema("cuentas", None, {"cuentas": []})
    assert "Todavía no hay ninguna cuenta" in sin_cuentas


def test_en_el_dashboard_sigue_como_siempre():
    resumen = {"presupuesto": {"entradas_total": 10, "salidas_total": 4, "saldo": 6}, "canjes": {"total_valor": 2}}
    s = cf.sistema("dashboard", resumen, None, "", COMUN)
    assert "La persona está en el dashboard de Finanzas (/facturacion)" in s
    assert "ESTADO ACTUAL DEL PRESUPUESTO" in s and "- Saldo: 6" in s
    assert "LA PANTALLA DE CUENTAS" not in s and "LAS CUENTAS AHORA" not in s
    # Sin contexto (el front viejo), lo mismo de antes, sin línea de pantalla.
    assert "La persona está" not in cf.sistema(None, resumen)


def test_un_pedido_de_cambio_dice_desde_que_pantalla():
    assert cf.pantalla("cuentas") == "/facturacion/cuentas"
    assert cf.pantalla("dashboard") == "/facturacion" == cf.pantalla(None)


def test_listar_cuentas_es_de_solo_lectura(monkeypatch):
    assert "listar_cuentas" in [h["name"] for h in cf._TOOLS]

    async def cuentas_con_uso(_db):
        return {"cuentas": [{"id": 1, "nombre": "Marketing"}]}

    monkeypatch.setattr(cf.cuentas_service, "cuentas_con_uso", cuentas_con_uso)
    assert json.loads(asyncio.run(cf._ejecutar_tool(object(), "listar_cuentas", {}, COMUN))) == {
        "cuentas": [{"id": 1, "nombre": "Marketing"}]}
    # Ninguna herramienta de acá escribe: crear, renombrar o desactivar lo hace la persona en la pantalla.
    for h in cf._TOOLS:
        assert not h["name"].startswith(("crear", "editar", "renombrar", "desactivar", "borrar")), h["name"]


# ---------------------------------------------------------------------------
# El chat entero, con el modelo de mentira
# ---------------------------------------------------------------------------

class _Bloque(SimpleNamespace):
    pass


class _ClienteSimulado:
    pedidos: list = []

    def __init__(self, *a, **k):
        self.messages = self

    async def create(self, **pedido):
        _ClienteSimulado.pedidos.append({**pedido, "messages": list(pedido["messages"])})
        uso = SimpleNamespace(input_tokens=80, output_tokens=15)
        if len(_ClienteSimulado.pedidos) == 1:
            return SimpleNamespace(stop_reason="tool_use", usage=uso, content=[
                _Bloque(type="tool_use", id="t1", name="pedir_cambio_al_escuadron",
                        input={"titulo": "Unir dos cuentas", "que_pide": "Pasar lo de Eventos a Marketing"}),
            ])
        return SimpleNamespace(stop_reason="end_turn", usage=uso, content=[
            _Bloque(type="text", text="Si desactivás Eventos no se borra nada: tiene 0 movimientos.")])


def test_en_cuentas_contesta_con_las_cuentas_y_su_memoria(monkeypatch):
    _ClienteSimulado.pedidos = []
    monkeypatch.setattr(cf.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(cf.anthropic, "AsyncAnthropic", _ClienteSimulado)
    usos, cambios = [], []

    async def registrar(_db, user_id, feature, *_a):
        usos.append((user_id, feature))

    async def memoria(_db, ambito):
        assert ambito == "finanzas"
        return "LO QUE APRENDISTE:\n- Algo de Finanzas."

    async def cuentas_con_uso(_db):
        return cs.armar_cuentas_con_uso(_CUENTAS, {1: 120}, {}, {})

    async def pedir_cambio(_db, agente, _usuario, _entrada, pantalla):
        cambios.append((agente, pantalla))
        return "Anotado en la pizarra como pedido #9."

    monkeypatch.setattr(cf, "log_ai_usage", registrar)
    monkeypatch.setattr(cf.agentes, "memoria", memoria)
    monkeypatch.setattr(cf.cuentas_service, "cuentas_con_uso", cuentas_con_uso)
    monkeypatch.setattr(agentes, "pedir_cambio", pedir_cambio)

    r = asyncio.run(cf.consultar("¿qué pasa si desactivo Eventos?", [], "cuentas", object(), 7, usuario=ADMIN))
    assert r["respuesta"] == "Si desactivás Eventos no se borra nada: tiene 0 movimientos."
    primero = _ClienteSimulado.pedidos[0]
    assert "LAS CUENTAS AHORA" in primero["system"] and "- #2 Eventos (inactiva)" in primero["system"]
    assert "- Algo de Finanzas." in primero["system"]
    assert [h["name"] for h in primero["tools"]] == [
        "consultar_dashboard", "buscar_movimientos", "buscar_canjes", "listar_cuentas", "pedir_cambio_al_escuadron"]
    assert cambios == [("valentina", "/facturacion/cuentas")]
    # Su propia clave en ai_usage_logs (16/12/2026: antes iba a «facturacion_dogti», la del dashboard, sin tope).
    assert usos == [(7, "valentina_cuentas"), (7, "valentina_cuentas")]


# ---------------------------------------------------------------------------
# La ruta: el mismo permiso que el botón (ai.finanzas), y en Cuentas sin calcular el dashboard
# ---------------------------------------------------------------------------

@pytest.fixture
def cliente(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    from app.api.routes import facturacion as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    estado = {"usuario": _usuario("ai.finanzas", "facturacion.manage"), "llamadas": [], "dashboards": 0,
              "usados": 0, "contados": []}

    class Base:
        async def commit(self):
            pass

        async def scalar(self, consulta):
            # El tope del día: cuántos pedidos a la IA hizo hoy con esa clave (ai_usage_service.usos_de_hoy).
            estado["contados"].append(consulta.compile().params.get("feature_1"))
            return estado["usados"]

    async def base():
        yield Base()

    async def obtener_dashboard(_db, **_kw):
        estado["dashboards"] += 1
        return {"presupuesto": {}, "canjes": {}}

    async def consultar(mensaje, historial, contexto, _db, user_id, resumen_dashboard=None, **_kw):
        estado["llamadas"].append((contexto, resumen_dashboard))
        return {"respuesta": f"eco: {mensaje}", "usage_items": []}

    monkeypatch.setattr(rutas.documentos_service, "obtener_dashboard", obtener_dashboard)
    monkeypatch.setattr(rutas.chat_finanzas, "consultar", consultar)
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    limiter.reset()
    return TestClient(app), estado


def test_en_cuentas_no_calcula_el_dashboard(cliente):
    c, estado = cliente
    r = c.post("/facturacion/chat/consultar", json={"mensaje": "¿qué cuentas hay?", "contexto": "cuentas"})
    assert r.status_code == 200 and r.json()["respuesta"] == "eco: ¿qué cuentas hay?"
    assert estado["llamadas"] == [("cuentas", None)] and estado["dashboards"] == 0
    # En el dashboard, como siempre: con su resumen.
    assert c.post("/facturacion/chat/consultar", json={"mensaje": "¿saldo?", "contexto": "dashboard"}).status_code == 200
    assert estado["llamadas"][-1] == ("dashboard", {"presupuesto": {}, "canjes": {}}) and estado["dashboards"] == 1


def test_sin_ai_finanzas_no_hay_valentina(cliente):
    c, estado = cliente
    estado["usuario"] = _usuario("facturacion.manage")
    assert c.post("/facturacion/chat/consultar", json={"mensaje": "hola", "contexto": "cuentas"}).status_code == 403


# ---------------------------------------------------------------------------
# Su clave en ai_usage_logs y su tope por día (16/12/2026), como los otros ayudantes
# ---------------------------------------------------------------------------

def test_en_cuentas_anota_con_su_clave():
    assert cf.feature("cuentas") == "valentina_cuentas"
    assert cf.feature("dashboard") == cf.feature(None) == "facturacion_dogti"   # el dashboard, como siempre


def test_en_cuentas_tiene_tope_por_dia(cliente):
    from app.api.routes import facturacion as rutas

    c, estado = cliente
    estado["usados"] = rutas.VALENTINA_EN_CUENTAS_POR_DIA
    r = c.post("/facturacion/chat/consultar", json={"mensaje": "¿qué cuentas hay?", "contexto": "cuentas"})
    assert r.status_code == 429 and "Mañana seguimos" in r.json()["detail"]
    assert estado["llamadas"] == [] and estado["contados"] == ["valentina_cuentas"]
    estado["usados"] = rutas.VALENTINA_EN_CUENTAS_POR_DIA - 1
    assert c.post("/facturacion/chat/consultar", json={"mensaje": "hola", "contexto": "cuentas"}).status_code == 200
    # En el dashboard no se cuenta (sigue como estaba).
    estado["usados"], estado["contados"] = 10_000, []
    assert c.post("/facturacion/chat/consultar", json={"mensaje": "hola", "contexto": "dashboard"}).status_code == 200
    assert estado["contados"] == []


# ---------------------------------------------------------------------------
# Las cuentas, solo a quien las puede ver (16/12/2026): además de ai.finanzas, facturacion.view o
# facturacion.manage (los de GET /facturacion/cuentas y de la pantalla), como Lucía y el Diccionario
# ---------------------------------------------------------------------------

SOLO_IA = _usuario("ai.finanzas")
QUE_VE = _usuario("ai.finanzas", "facturacion.view")


def test_listar_cuentas_solo_a_quien_ve_las_cuentas(monkeypatch):
    nombres = lambda u: [h["name"] for h in cf.herramientas_para(u)]  # noqa: E731
    assert "listar_cuentas" not in nombres(SOLO_IA) and "listar_cuentas" not in nombres(None)
    assert "listar_cuentas" in nombres(QUE_VE) and "listar_cuentas" in nombres(COMUN)
    assert nombres(SOLO_IA) == ["consultar_dashboard", "buscar_movimientos", "buscar_canjes"]
    assert cf.PERMISOS_CUENTAS == ("facturacion.view", "facturacion.manage")
    # Aunque la pidiera igual, no lee nada.
    leidas = []

    async def cuentas_con_uso(_db):
        leidas.append(1)
        return {"cuentas": []}

    monkeypatch.setattr(cf.cuentas_service, "cuentas_con_uso", cuentas_con_uso)
    r = json.loads(asyncio.run(cf._ejecutar_tool(object(), "listar_cuentas", {}, SOLO_IA)))
    assert "no ve las cuentas" in r["error"] and leidas == []


def test_en_cuentas_sin_poder_verlas_no_hay_cuentas(cliente):
    c, estado = cliente
    estado["usuario"] = SOLO_IA
    r = c.post("/facturacion/chat/consultar", json={"mensaje": "¿qué cuentas hay?", "contexto": "cuentas"})
    assert r.status_code == 403 and "facturacion.view o facturacion.manage" in r.json()["detail"]
    assert estado["llamadas"] == []
    # En el dashboard, con ai.finanzas alcanza (como siempre).
    assert c.post("/facturacion/chat/consultar", json={"mensaje": "¿saldo?", "contexto": "dashboard"}).status_code == 200
    estado["usuario"] = QUE_VE
    assert c.post("/facturacion/chat/consultar", json={"mensaje": "hola", "contexto": "cuentas"}).status_code == 200


def test_el_chat_no_lee_las_cuentas_sin_el_permiso(monkeypatch):
    _ClienteSimulado.pedidos = []
    monkeypatch.setattr(cf.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(cf.anthropic, "AsyncAnthropic", _ClienteSimulado)
    leidas = []

    async def nada(*_a, **_k):
        return ""

    async def cuentas_con_uso(_db):
        leidas.append(1)
        return {"cuentas": []}

    monkeypatch.setattr(cf, "log_ai_usage", nada)
    monkeypatch.setattr(cf.agentes, "memoria", nada)
    monkeypatch.setattr(cf.cuentas_service, "cuentas_con_uso", cuentas_con_uso)
    asyncio.run(cf.consultar("hola", [], "cuentas", object(), 7, usuario=SOLO_IA))
    primero = _ClienteSimulado.pedidos[0]
    assert leidas == [] and "LAS CUENTAS AHORA (las de la pantalla" not in primero["system"]
    assert "listar_cuentas" not in [h["name"] for h in primero["tools"]]


def test_el_alias_viejo_del_chat_de_finanzas_ya_no_esta():
    """Pedido #21 (22/12/2026): «/facturacion/dogti/consultar» era el alias de antes de Valentina.
    El front publicado usa «/facturacion/chat/consultar» desde el 21/12: el viejo se borró."""
    from app.api.routes import facturacion

    rutas = {r.path for r in facturacion.router.routes}
    assert not any(p.endswith("/dogti/consultar") for p in rutas)
    assert any(p.endswith("/chat/consultar") for p in rutas)
