"""Valentina en Clientes VIP (Ivan, 15/12/2026: «debería manejar Valentina lo que es el informe VIP,
acá no sé por qué está Don Tino»). Ver app/services/valentina_vip.py."""
import asyncio
from types import SimpleNamespace

import pytest

from app.services import valentina_vip as vv

TABLERO = {
    "ultimo_mes": "2026-11", "clientes": 1200, "meses": [{"mes": "2025-12"}, {"mes": "2026-01"}, {"mes": "2026-11"}],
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
    # Sabe qué meses hay, para filtrar por uno (pedido #7, 15/12/2026).
    assert "MESES CARGADOS: de 2025-12 a 2026-11" in s


SIN_GENERAL = {"sucursal": None, "canal": None, "estado": None, "quintil": None, "tipo": None}


def test_el_filtro_que_pone_en_la_lista_es_valido():
    # El segmento de antes es el estado del filtro general (etapa 3): un solo concepto.
    assert vv.filtro_valido({"segmento": "En riesgo", "buscar": "  Carrasco  ", "orden": "caida"}) == {
        **SIN_GENERAL, "segmento": "En riesgo", "estado": "en_riesgo", "buscar": "Carrasco", "orden": "caida",
        "mes": None}
    assert vv.filtro_valido({"segmento": "Inventado", "orden": "cualquiera", "buscar": "x" * 99}) == {
        **SIN_GENERAL, "segmento": None, "buscar": "x" * 40, "orden": "riesgo", "mes": None}


def test_el_filtro_general_de_valentina_tiene_las_dimensiones_nuevas():
    """«¿Cómo vienen los de Ecommerce del quintil más alto?»: canal, quintil, estado, tipo y sucursal, solo con
    valores de las listas cerradas (lo que no existe queda afuera)."""
    f = vv.filtro_valido({"canal": "Ecommerce", "quintil": 5, "estado": "En riesgo", "tipo": "Almacén y limpieza",
                          "sucursal": "  Punta   Carretas "})
    assert (f["canal"], f["quintil"], f["estado"], f["tipo"], f["sucursal"]) == (
        "ecommerce", 5, "en_riesgo", "almacen_y_limpieza", "Punta Carretas")
    assert f["segmento"] == "En riesgo"
    assert vv.filtro_valido({"quintil": "Q4"})["quintil"] == 4
    malo = vv.filtro_valido({"canal": "teléfono", "quintil": 9, "estado": "Feliz", "tipo": "Ropa", "sucursal": ""})
    assert all(malo[d] is None for d in ("canal", "quintil", "estado", "tipo", "sucursal"))
    general = vv.filtro_general(f)
    assert general.clave() == "canal=ecommerce;estado=en_riesgo;quintil=5;sucursal=punta carretas;tipo=almacen_y_limpieza"
    assert vv.filtro_general(vv.filtro_valido({})).vacio()
    # Las herramientas que filtran tienen las mismas dimensiones.
    for nombre in ("buscar_clientes", "mostrar_en_la_lista", "como_viene_un_grupo"):
        props = next(h for h in vv.HERRAMIENTAS if h["name"] == nombre)["input_schema"]["properties"]
        assert {"sucursal", "canal", "estado", "quintil", "tipo"} <= set(props), nombre
    # De un grupo, sin nombrar ni dar el número de ningún cliente.
    assert "sin nombrar ni dar el número de ningún cliente" in vv.sistema(TABLERO, [])


def test_el_mes_tiene_que_ser_uno_cargado():
    cargados = ["2025-12", "2026-01"]
    assert vv.filtro_valido({"mes": "2026-01"}, cargados)["mes"] == "2026-01"
    assert vv.filtro_valido({"mes": "2026-05"}, cargados)["mes"] is None      # no está cargado
    assert vv.filtro_valido({"mes": "enero"}, cargados)["mes"] is None        # no es un mes
    assert vv.filtro_valido({"mes": "2026-13"})["mes"] is None
    assert vv.filtro_valido({"mes": "2026-01"})["mes"] == "2026-01"            # sin saber cuáles hay, el formato


def test_buscar_de_un_mes_usa_la_misma_lista_que_la_pantalla(monkeypatch):
    pedidos = []

    async def lista(_db, **kw):
        pedidos.append(kw)
        return {"total": 3, "pagina": 1, "por_pagina": kw["por_pagina"], "filas": [{"id_cliente": 1}]}

    monkeypatch.setattr(vv.vip, "lista_de_clientes", lista)

    async def anotar(*_a):
        pass

    r = asyncio.run(vv._herramienta(object(), "buscar_clientes", {"texto": "Carrasco", "mes": "2026-01", "orden": "venta",
                                                                  "limite": 5}, anotar, {}, None, ["2026-01"]))
    assert '"total": 3' in r and '"mes": "2026-01"' in r
    assert pedidos == [{"texto": "Carrasco", "orden": "venta", "mes": vv.vip.mes_de("2026-01"), "por_pagina": 5,
                        "ids": None, "perfil": None, "traer_perfil": True}]
    r = asyncio.run(vv._herramienta(object(), "buscar_clientes", {"mes": "2024-01"}, anotar, {}, None, ["2026-01"]))
    assert "no está cargado" in r and len(pedidos) == 1


def test_mostrar_un_mes_pone_la_pantalla_en_ese_mes():
    async def anotar(*_a):
        pass

    filtro: dict = {}
    r = asyncio.run(vv._herramienta(object(), "mostrar_en_la_lista", {"mes": "2026-01", "orden": "venta"}, anotar,
                                    filtro, None, ["2025-12", "2026-01"]))
    assert filtro == {**SIN_GENERAL, "segmento": None, "buscar": "", "orden": "venta", "mes": "2026-01"}
    assert "2026-01" in r
    r = asyncio.run(vv._herramienta(object(), "mostrar_en_la_lista", {"mes": "2023-01"}, anotar, filtro, None,
                                    ["2025-12", "2026-01"]))
    assert filtro["mes"] is None and "no está cargado" in r


class _Bloque(SimpleNamespace):
    pass


async def _grupo_inventado(_db, mes, f, puede_cargar=False):
    """El grupo de un perfil INVENTADO de 4 clientes (sin base)."""
    from datetime import date

    from app.services.vip_resumenes import perfil as pf

    blob = pf.armar_perfil("2026-11", ["Carrasco"], True, {
        "ids": [11, 12, 13, 14], "sucursal": [0, 0, -1, 0], "canal": [1, 0, 1, 2], "estado": [4, 4, 0, 5],
        "quintil": [5, 4, 5, 0], "tipo": [0, 2, 2, 5], "online": [80, 10, 70, 255], "venta_12m": [900, 500, 800, 0]})
    p = pf.leer_perfil(blob)
    return mes or date(2026, 11, 1), date(2026, 11, 1), p, vv.filtro_vip.posiciones(p, f)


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
    monkeypatch.setattr(vv.filtro_vip, "grupo", _grupo_inventado)

    async def anotar(*_a):
        raise AssertionError("no miró ninguna ficha")

    r = asyncio.run(vv.hablar("mostrame los de Carrasco en riesgo", [], object(), 7, anotar))
    assert r["respuesta"] == "Te dejé a la vista los de Carrasco en riesgo."
    # El estado va al filtro general (la pantalla lo pone en todo el tablero) y en `segmento` (la pantalla de antes).
    assert r["filtro"] == {**SIN_GENERAL, "segmento": "En riesgo", "estado": "en_riesgo", "buscar": "Carrasco",
                           "orden": "caida", "mes": None}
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
