"""Valentina en Clientes VIP (Ivan, 15/12/2026: «debería manejar Valentina lo que es el informe VIP,
acá no sé por qué está Don Tino»). Ver app/services/valentina_vip.py."""
import asyncio
import json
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


# Etapa 6: también sexo y edad.
SIN_GENERAL = {"sucursal": None, "canal": None, "estado": None, "quintil": None, "tipo": None, "sexo": None, "edad": None}


def test_el_filtro_que_pone_en_la_lista_es_valido():
    # El segmento de antes es el estado del filtro general (etapa 3): un solo concepto.
    assert vv.filtro_valido({"segmento": "En riesgo", "buscar": "  Carrasco  ", "orden": "caida"}) == {
        **SIN_GENERAL, "segmento": "En riesgo", "estado": "en_riesgo", "buscar": "Carrasco", "orden": "caida",
        "mes": None}
    assert vv.filtro_valido({"segmento": "Inventado", "orden": "cualquiera", "buscar": "x" * 99}) == {
        **SIN_GENERAL, "segmento": None, "buscar": "x" * 40, "orden": "alerta", "mes": None}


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
                        "ids": None, "perfil": None, "traer_perfil": True, "en_orden": None}]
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
    from app.services import ia_cliente

    monkeypatch.setattr(vv.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(ia_cliente, "cliente_anthropic", _ClienteSimulado)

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


async def _nada(*_a, **_k):
    return None


def _de_un_grupo(f, chico=False) -> dict:
    """Lo que devolvería como_viene de un grupo INVENTADO de 31 clientes (sin base)."""
    return {"grupo": vv.filtro_vip.texto(f), "mes": "2026-11", "anterior": "2025-11",
            "sobre": "Sobre 31 de 600 clientes VIP (5,2%), como estaban en noviembre 2026", "clientes_del_grupo": 31,
            "avisos": [], "grupo_chico": chico,
            "venta": {"ahora": 733917, "antes": 880000, "variacion": -16.6},
            "clientes_que_compraron": {"ahora": 28, "antes": 30, "variacion": -6.7},
            "frecuencia": {"ahora": 2.1, "antes": 2.2, "variacion": -4.5},
            "ticket": {"ahora": 12483, "antes": 13333, "variacion": -6.4},
            "riesgo": {"ahora": {"pct": 12.9, "clientes": 4, "de": 31}, "antes": None, "puntos": None,
                       "valentina": {"probabilidad_promedio": 0.21, "alto_riesgo": 3, "con_analisis": 31,
                                     "es_estimacion": True}},
            "venta_esperada_del_mes_que_viene": None, "perfil": {}}


def test_en_el_entorno_de_pruebas_contesta_con_la_ia_simulada(monkeypatch):
    """El punto 6 en el entorno de pruebas (22/12/2026): «¿Cómo vienen los de Ecommerce del quintil más alto?»
    contestaba 502 porque `hablar` armaba su propio cliente de Anthropic y salía a la API real con la clave de
    mentira. Ahora usa ia_cliente.cliente_anthropic() (el que pisan servidor_ia_simulada.py y
    servidor_de_pruebas.py), y la IA simulada sabe usar las herramientas de Valentina."""
    import anthropic
    import ia_simulada
    from app.services import ia_cliente

    simulada = ia_simulada.cliente_con(ia_simulada.SimuladorDeDonTino())

    class LaDeVerdad:
        def __init__(self, *_a, **_k):
            raise AssertionError("salió a la API real")

    monkeypatch.setattr(anthropic, "AsyncAnthropic", LaDeVerdad)
    monkeypatch.setattr(ia_cliente, "cliente_anthropic", lambda: simulada)
    monkeypatch.setattr(vv.settings, "ANTHROPIC_API_KEY", "sk-ant-simulada-no-es-una-clave")

    async def tablero(_db):
        return TABLERO

    async def memoria(_db):
        return NOTAS

    pedidos = []

    async def como_viene(_db, mes, f):
        pedidos.append((mes, f.clave()))
        return _de_un_grupo(f)

    anotadas = []

    async def anotar(accion, que):
        anotadas.append((accion, que))

    monkeypatch.setattr(vv.vip, "tablero", tablero)
    monkeypatch.setattr(vv.vip, "memoria", memoria)
    monkeypatch.setattr(vv, "log_ai_usage", _nada)
    monkeypatch.setattr(vv.filtro_vip, "como_viene", como_viene)
    r = asyncio.run(vv.hablar("¿Cómo vienen los de Ecommerce del quintil más alto?", [], object(), 7, anotar))
    assert pedidos == [(None, "canal=ecommerce;quintil=5")]
    assert "Ecommerce · Q5 (el 20% que más gasta)" in r["respuesta"] and "-16,6%" in r["respuesta"]
    assert "Sobre 31 de 600" in r["respuesta"]
    # Pone el grupo en la pantalla y queda anotado que miró un grupo (no un cliente).
    assert (r["filtro"]["canal"], r["filtro"]["quintil"]) == ("ecommerce", 5)
    assert anotadas == [("clientes_vip.valentina.grupo", "canal=ecommerce;quintil=5")]
    assert len(r["usage_items"]) == 2


def test_de_un_grupo_buscar_clientes_no_trae_las_filas_de_cada_uno(monkeypatch):
    """«Nunca datos de un cliente» de un grupo no depende solo de la consigna: con el filtro general,
    buscar_clientes devuelve cuántos son y no las filas (antes, «Buscame los de Ecommerce Q5 en riesgo» le pasaba al
    modelo el número, la venta y el riesgo de cada uno)."""
    async def lista(_db, **kw):
        filas = [{"id_cliente": i, "venta_12m": 1000 * i, "riesgo": 80} for i in kw["ids"] or [11, 12]]
        return {"total": len(filas), "pagina": 1, "por_pagina": kw["por_pagina"], "filas": filas}

    monkeypatch.setattr(vv.vip, "lista_de_clientes", lista)
    monkeypatch.setattr(vv.filtro_vip, "grupo", _grupo_inventado)
    monkeypatch.setattr(vv, "_en_orden", _nada)                      # sin base: el orden de las alertas, aparte
    r = json.loads(asyncio.run(vv._herramienta(object(), "buscar_clientes", {"canal": "ecommerce", "quintil": 5},
                                               _nada, {}, None, ["2026-11"])))
    assert r["total"] == 2 and r["clientes"] == [] and "como_viene_un_grupo" in r["nota"]
    assert r["sobre"].startswith("Sobre 2 de 4 clientes VIP")
    assert "id_cliente" not in json.dumps(r)
    # Por texto (sin el filtro general), como siempre: los primeros, con su número.
    r = json.loads(asyncio.run(vv._herramienta(object(), "buscar_clientes", {"texto": "Carrasco"}, _nada, {}, None,
                                               ["2026-11"])))
    assert [f["id_cliente"] for f in r["clientes"]] == [11, 12]


def test_mostrar_un_grupo_dice_el_mes(monkeypatch):
    """Con el filtro general, mostrar_en_la_lista avisa si el mes no está cargado (antes contestaba «Listo» con el
    grupo del último mes) y dice de qué mes es el grupo («como estaban en enero 2026»)."""
    monkeypatch.setattr(vv.filtro_vip, "grupo", _grupo_inventado)
    meses = ["2025-12", "2026-01", "2026-11"]
    filtro: dict = {}
    r = asyncio.run(vv._herramienta(object(), "mostrar_en_la_lista", {"canal": "ecommerce", "mes": "2024-03"}, _nada,
                                    filtro, None, meses))
    assert "Ese mes no está cargado (hay de 2025-12 a 2026-11)" in r and filtro["mes"] is None
    assert "como estaban en noviembre 2026" in r                      # el grupo es del último mes
    r = asyncio.run(vv._herramienta(object(), "mostrar_en_la_lista", {"canal": "ecommerce", "mes": "2026-01"}, _nada,
                                    filtro, None, meses))
    assert r.startswith("Listo") and "como estaban en enero 2026" in r and filtro["mes"] == "2026-01"


def test_el_quintil_raro_no_rompe_a_valentina():
    """«²» pasa isdigit() pero int() no lo lee: antes tiraba ValueError (502 en el chat)."""
    for raro in ("²", "Q³", "④"):
        assert vv.filtro_valido({"quintil": raro})["quintil"] is None
    assert vv.filtro_valido({"quintil": 0})["quintil"] == 0          # los que no compraron en 12 meses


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


def _accion_inventada(nombre: str, recibieron: int, control: int) -> dict:
    return {"id": 1, "nombre": nombre, "que": "Un cupón (inventado)", "canal": "cupon", "desde": "2026-10-05",
            "hasta": "2026-10-20", "estado": "medida", "recibieron": recibieron, "control": control,
            "grupo": {"nombre": "Alto riesgo de abandono", "tipo": "riesgo"}, "espera": None, "anulada": None,
            "superpuesta": [], "huella_lista": "abc",
            "resultado": {"mes": "2026-11", "texto": "No se ve un efecto.", "avisos": [],
                          "venta": {"veredicto": "sin_efecto", "r": 9_000.0, "c": 8_800.0, "diferencia": 200.0,
                                    "desde": -2_800.0, "hasta": 3_200.0, "minimo": 4_300.0, "minimo_pct": 48.9,
                                    "chico": True, "total": None},
                          "frecuencia": {"r": 3.1, "c": 3.0, "diferencia": 0.1, "desde": -0.4, "hasta": 0.6},
                          "siguieron": {"r": 90.0, "c": 88.0, "diferencia": 2.0, "desde": -9.0, "hasta": 13.0},
                          "riesgo": {"falta": True, "texto": "Se suma cuando se arme el perfil de noviembre 2026."}}}


def test_como_rindio_una_accion_solo_totales_y_sin_montos_de_un_grupo_chico(monkeypatch):
    """Etapa 4: «¿cómo rindió la acción X?». La herramienta devuelve solo totales; si un lado tiene menos de 10
    clientes, ningún monto (lo cumple la herramienta, no solo la consigna). Queda anotado qué buscó."""
    from app.services import clientes_vip_acciones as acc

    async def listar(_db, *_a, **_k):
        return {"preparando": False, "rendimiento": {"todas": None, "por_tipo": {}, "medidas": 2},
                "acciones": [_accion_inventada("Cupón de almacén", 75, 75), _accion_inventada("Cupón chiquito", 12, 6),
                             _accion_inventada("Mail de bebidas", 300, 300)]}

    monkeypatch.setattr(acc, "listar", listar)
    anotadas = []

    async def anotar(accion, que):
        anotadas.append((accion, que))

    r = json.loads(asyncio.run(vv._herramienta(object(), "acciones_y_resultados", {"buscar": "  cupon "}, anotar, {})))
    assert anotadas == [("clientes_vip.valentina.acciones", "cupon")]
    assert r["total"] == 2 and [a["nombre"] for a in r["acciones"]] == ["Cupón de almacén", "Cupón chiquito"]
    grande, chica = r["acciones"]
    venta = grande["resultado"]["venta_por_cliente_por_mes"]
    assert (venta["diferencia"], venta["desde"], venta["hasta"]) == (200.0, -2_800.0, 3_200.0)
    assert grande["resultado"]["grupo_chico"] and grande["resultado"]["veredicto"] == "sin_efecto"
    assert chica["resultado"] == {"nota": "Un lado tiene menos de 10 clientes: no doy montos."}
    assert "huella_lista" not in grande and "id" not in grande
    # Sin buscar, todas (hasta 10); la consigna le dice cuándo usarla.
    assert json.loads(asyncio.run(vv._herramienta(object(), "acciones_y_resultados", {}, anotar, {})))["total"] == 3
    assert anotadas[-1] == ("clientes_vip.valentina.acciones", "todas")
    assert "acciones_y_resultados" in {h["name"] for h in vv.HERRAMIENTAS}
    assert "¿cómo rindió la acción X?" in vv.sistema(TABLERO, [])


def test_en_el_chat_como_rindio_una_accion_con_la_ia_simulada(monkeypatch):
    """«¿Cómo rindió la acción Cupón de almacén de octubre?» de punta a punta con la IA simulada (la del entorno de
    pruebas): pide acciones_y_resultados con el nombre, contesta con el resultado y no le cambia el filtro a la
    pantalla (antes contestaba sobre el tipo «Almacén y limpieza» y filtraba). «¿Cómo rindieron las acciones?», todas."""
    import ia_simulada
    from app.services import clientes_vip_acciones as acc
    from app.services import ia_cliente

    simulada = ia_simulada.cliente_con(ia_simulada.SimuladorDeDonTino())
    monkeypatch.setattr(ia_cliente, "cliente_anthropic", lambda: simulada)
    monkeypatch.setattr(vv.settings, "ANTHROPIC_API_KEY", "sk-ant-simulada-no-es-una-clave")

    async def tablero(_db):
        return TABLERO

    async def memoria(_db):
        return NOTAS

    async def como_viene(*_a, **_k):
        raise AssertionError("contestó sobre un grupo en vez de la acción")

    async def listar(_db, *_a, **_k):
        return {"preparando": False, "rendimiento": {"todas": None, "por_tipo": {}, "medidas": 2},
                "acciones": [_accion_inventada("Cupón de almacén de octubre", 300, 300),
                             _accion_inventada("Mail de bebidas", 300, 300)]}

    anotadas = []

    async def anotar(accion, que):
        anotadas.append((accion, que))

    monkeypatch.setattr(vv.vip, "tablero", tablero)
    monkeypatch.setattr(vv.vip, "memoria", memoria)
    monkeypatch.setattr(vv, "log_ai_usage", _nada)
    monkeypatch.setattr(vv.filtro_vip, "como_viene", como_viene)
    monkeypatch.setattr(acc, "listar", listar)
    r = asyncio.run(vv.hablar("¿Cómo rindió la acción Cupón de almacén de octubre?", [], object(), 7, anotar))
    assert anotadas == [("clientes_vip.valentina.acciones", "cupon de almacen de octubre")]
    assert "**Cupón de almacén de octubre**" in r["respuesta"] and "No se ve un efecto" in r["respuesta"]
    assert "Mail de bebidas" not in r["respuesta"] and "estimación" in r["respuesta"]
    assert not r.get("filtro")
    r = asyncio.run(vv.hablar("¿Cómo rindieron las acciones?", [], object(), 7, anotar))
    assert anotadas[-1] == ("clientes_vip.valentina.acciones", "todas")
    assert "Cupón de almacén de octubre" in r["respuesta"] and "Mail de bebidas" in r["respuesta"]
    assert "Modo de prueba" not in r["respuesta"]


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


def test_valentina_filtra_por_sexo_y_edad_y_la_ficha_no_suma_nada_de_la_etapa_6():
    """Etapa 6 (#14): sexo y tramo de edad son dimensiones más (listas cerradas); la ficha del chat no cambia."""
    f = vv.filtro_valido({"sexo": "Femenino", "edad": "35_44"})
    assert (f["sexo"], f["edad"]) == ("femenino", "35_44")
    assert vv.filtro_general(f).clave() == "edad=35_44;sexo=femenino"
    malo = vv.filtro_valido({"sexo": "nadie", "edad": "30_40"})
    assert malo["sexo"] is None and malo["edad"] is None
    for h in vv.HERRAMIENTAS:
        if h["name"] in ("buscar_clientes", "mostrar_en_la_lista", "como_viene_un_grupo"):
            assert {"sexo", "edad"} <= set(h["input_schema"]["properties"]), h["name"]
        if h["name"] == "ficha_cliente":
            assert set(h["input_schema"]["properties"]) == {"id_cliente"}
