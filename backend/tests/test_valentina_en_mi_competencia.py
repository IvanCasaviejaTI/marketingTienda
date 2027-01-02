"""Valentina en Mi competencia (Ivan, 15/12/2026: «te dije que revises todas las herramientas, el asistente de
cada uno debe ser el que tiene la tarea»). Ver app/services/valentina_competencia.py.

- Las campañas son de Valentina: una tarea propia (agentes.TAREAS_PROPIAS), sin tocar las heredadas (la
  oficina, el cuadro de honor y GET /agentes las leen con «heredada_de»).
- Contesta con lo mismo que ve la página: lo suyo (o el ejemplo) y, para «qué hace tal cadena», todo el día.
- La ruta pide el permiso de la página (los comerciales no tienen uno de IA) con un tope por día bajo.
Sin base ni red: el día es de mentira y el modelo, simulado.
"""
import asyncio
import json
from datetime import date
from types import SimpleNamespace

import pytest

from app.services import agentes
from app.services import mi_competencia as mc
from app.services import valentina_competencia as vc

HOY = date(2026, 12, 15)
FECHA = HOY.isoformat()


def _usuario(*permisos, uid=5, superusuario=False):
    return SimpleNamespace(id=uid, email="comercial@prueba.test", full_name="Comercial de prueba",
                           permissions=list(permisos), is_superuser=superusuario, es_externo=False, es_comercial=True,
                           mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True)


COMERCIAL = _usuario(mc.PERMISO)
ADMIN = _usuario(mc.PERMISO, "platform.admin")


# ── La tarea ──────────────────────────────────────────────────────────────────

def test_las_campanas_son_una_tarea_propia_de_valentina_sin_tocar_las_heredadas():
    # Las heredadas siguen siendo las cuatro de los precursores (la oficina y el cuadro de honor).
    assert {t.ambito for t in agentes.TAREAS} == {"precios", "finanzas", "cenefas", "rrss"}
    assert {t.heredada_de for t in agentes.TAREAS} == {"Doña Tina", "DogTi", "Tinín", "CatTi"}
    assert [(t.agente, t.ambito, t.heredada_de) for t in agentes.TAREAS_PROPIAS] == [("valentina", "campanas", "")]
    assert agentes.AMBITOS == ("precios", "finanzas", "cenefas", "rrss", "campanas")
    p = agentes.persona("campanas", "LO QUE APRENDISTE: algo de campañas", soporte=True)
    assert p.startswith("Sos Valentina, economista y estadística del Escuadrón Lechuza")
    assert "Acá, en Mi competencia, trabajás al instante" in p and "LO QUE APRENDISTE: algo de campañas" in p
    assert agentes.persona_corta("campanas").startswith("Sos Valentina")
    for viejo in ("Doña Tina", "Tinín", "DogTi", "CatTi", "Don Tino"):
        assert viejo not in p


def test_lee_su_memoria_de_campanas(monkeypatch):
    """Su memoria de campañas, del Drive desde el 01/01/2027 (app/services/memoria_agentes.py)."""
    from app.services import memoria_agentes

    agentes.olvidar()

    async def leer(plazo=None):
        return [{"id": 1, "agente": "valentina", "ambito": "campanas", "tema": "Banners de Ta-Ta",
                 "texto": "El primero del carrusel es el más fuerte.", "activo": True},
                {"id": 2, "agente": "valentina", "ambito": "precios", "tema": "Gemelos", "texto": "Otra cosa.",
                 "activo": True},
                {"id": 3, "agente": "lucia", "ambito": "campanas", "tema": "De otra", "texto": "No va.",
                 "activo": True}]

    monkeypatch.setattr(memoria_agentes, "leer", leer)
    texto = asyncio.run(agentes.memoria(None, "campanas"))
    agentes.olvidar()
    assert "- Banners de Ta-Ta: El primero del carrusel es el más fuerte." in texto
    assert "Gemelos" not in texto and "De otra" not in texto


# ── El día, de mentira ────────────────────────────────────────────────────────

def _p(nombre, marca=""):
    return {"nombre": nombre, "marca": marca, "moneda": "$", "precio": 100.0, "precio_antes": 120.0, "link": "https://x"}


def _dia():
    return {"fecha": FECHA, "nuevas_hoy": ["c1"], "promos": [
        {"clave": "c1", "cadena": "Disco", "promo": "[Banner] 2x1 en cervezas", "posicion": "Carrusel principal 1/5",
         "hasta": "2026-12-20", "fuente": "https://www.disco.com.uy/", "link": "https://www.disco.com.uy/cervezas",
         "productos": [_p("Cerveza Patricia 1 L", "Patricia")]},
        {"clave": "c2", "cadena": "Ta-Ta", "promo": "Galletitas 3x2", "productos": [_p("Galletitas Maná", "Maná")]},
        {"clave": "c3", "cadena": "Ta-Ta", "promo": "Shampoo 20%", "productos": [_p("Shampoo Sedal", "Sedal")]},
        {"clave": "c4", "cadena": "Géant", "promo": "25% en toda la tienda con OCA", "productos": []},
    ]}


SECCIONES = {
    "c1": {"secciones": ["Bebidas"], "subsecciones": ["Bebidas > Bebidas con alcohol"], "fuente": "productos"},
    "c2": {"secciones": ["Almacén"], "subsecciones": ["Almacén > Galletas"], "fuente": "productos"},
    "c3": {"secciones": ["Perfumería"], "subsecciones": [], "fuente": "productos"},
    "c4": {"secciones": ["General"], "subsecciones": [], "fuente": "toda la tienda"},
}


def _fuerza(fila):
    return (5, ["carrusel principal, lugar 1"]) if "1/" in (fila.get("posicion") or "") else (0, [])


def _armado(perfil):
    return vc.armar_dia(FECHA, _dia(), {}, set(), SECCIONES, {**mc.perfil_vacio(), **perfil}, _fuerza, HOY)


def _respuesta(nombre, entrada, dia):
    return json.loads(vc.responder_herramienta(nombre, entrada, dia))


def test_arma_lo_suyo_y_todo_el_dia():
    dia = _armado({"secciones": ["Bebidas"], "cadenas": ["Disco", "Géant"], "reacciones": {"c3": "no"}})
    assert [t["clave"] for t in dia.suyas] == ["c1", "c4"] and len(dia.todas) == 4
    assert (dia.fuera, dia.ocultas) == (1, 1)   # c2 no le toca; c3 la ocultó
    assert vc.armar_dia(None, None, {}, set(), {}, mc.perfil_vacio(), _fuerza, HOY).hay is False


def test_las_campanas_de_lo_suyo_y_las_de_todo_el_dia():
    dia = _armado({"secciones": ["Bebidas"]})
    suyas = _respuesta("campanas_del_dia", {}, dia)
    assert suyas["alcance"] == "lo_tuyo" and [c["clave"] for c in suyas["campanas"]] == ["c1", "c4"]
    c1 = suyas["campanas"][0]
    assert c1["promo"] == "2x1 en cervezas" and c1["fuerza"] == "fuerte" and c1["nueva"] is True
    assert c1["por_que_la_ve"] == ["sigue Bebidas"] and "la_ve" not in c1
    assert suyas["campanas"][1]["por_que_la_ve"] == ["es de toda la tienda"]
    todas = _respuesta("campanas_del_dia", {"alcance": "todas", "cadena": "tata"}, dia)
    assert [c["clave"] for c in todas["campanas"]] == ["c2", "c3"] and all(c["la_ve"] is False for c in todas["campanas"])
    assert [c["clave"] for c in _respuesta("campanas_del_dia", {"alcance": "todas", "cadena": "Geant"}, dia)["campanas"]] == ["c4"]
    assert [c["clave"] for c in _respuesta("campanas_del_dia", {"alcance": "todas", "seccion": "galletas"}, dia)["campanas"]] == ["c2"]
    assert [c["clave"] for c in _respuesta("campanas_del_dia", {"alcance": "todas", "texto": "SEDAL"}, dia)["campanas"]] == ["c3"]
    vacia = _respuesta("campanas_del_dia", {"alcance": "todas", "cadena": "Fama"}, dia)
    assert vacia["total"] == 0 and "no haberse podido leer" in vacia["nota"]


def test_una_campana_entera_y_por_que_la_ve_o_no():
    dia = _armado({"secciones": ["Bebidas"], "marcas": ["Patricia"], "cadenas": ["Disco", "Géant", "Ta-Ta"],
                   "reacciones": {"c3": "no"}})
    c1 = _respuesta("ver_campana", {"clave": "c1"}, dia)
    assert c1["la_ve"] is True and c1["por_que_la_ve"] == ["sigue Bebidas", "sigue la marca Patricia"]
    assert c1["link"] == "https://www.disco.com.uy/cervezas" and c1["seccion_por"] == "por sus productos"
    assert c1["fuerza"] == {"nivel": "fuerte", "puntos": 5, "por_que": "carrusel principal, lugar 1"}
    assert c1["productos"][0] == {"nombre": "Cerveza Patricia 1 L", "marca": "Patricia", "moneda": "$", "precio": 100.0,
                                  "precio_antes": 120.0}
    assert c1["donde_esta"] == "Carrusel principal 1/5"
    assert _respuesta("ver_campana", {"clave": "c3"}, dia)["por_que_no_la_ve"] == "la ocultó con «No me interesa»"
    assert "no toca sus secciones" in _respuesta("ver_campana", {"clave": "c2"}, dia)["por_que_no_la_ve"]
    solo_disco = _armado({"secciones": ["Almacén"], "cadenas": ["Disco"]})
    assert "no es de las cadenas que eligió (Disco)" in _respuesta("ver_campana", {"clave": "c2"}, solo_disco)["por_que_no_la_ve"]
    sin_perfil = _armado({})
    assert _respuesta("ver_campana", {"clave": "c2"}, sin_perfil)["por_que_la_ve"] == [
        "todavía no eligió qué sigue: ve todas las del día"]
    assert "no está entre las del día" in _respuesta("ver_campana", {"clave": "zz"}, dia)["error"]
    assert "desconocida" in _respuesta("borrar_campana", {}, dia)["error"]


def test_sin_corrida_lo_dice():
    sin = vc.armar_dia(None, None, {}, set(), {}, mc.perfil_vacio(), _fuerza, HOY)
    assert "7:30" in _respuesta("campanas_del_dia", {}, sin)["error"]
    assert vc.resumen_dicho(sin, HOY).startswith("TODAVÍA NO HAY CAMPAÑAS")


def test_las_razones_y_la_planificacion():
    foco = {"tipo": "foco", "valor": "Fiestas: espumantes", "seccion": "Bebidas > Bebidas con alcohol",
            "desde": FECHA, "hasta": "2026-12-29"}
    assert vc.razon_dicha(foco) == "su planificación «Fiestas: espumantes» (Bebidas > Bebidas con alcohol, hasta el 29/12/2026)"
    assert vc.razon_dicha({"tipo": "mas", "valor": ""}) == "marcó «Más de esto»"
    assert vc.titulo("[Banner]   " + "x" * 300).endswith("…") and len(vc.titulo("x" * 300)) == vc.LARGO_PROMO


# ── Lo que sabe de entrada ────────────────────────────────────────────────────

def test_sabe_lo_que_sigue_las_cifras_del_dia_y_lo_que_tiene_a_la_vista():
    perfil = {**mc.perfil_vacio(), "secciones": ["Bebidas"], "cadenas": ["Disco", "Géant"], "marcas": ["Patricia"],
              "quien_soy": "Soy comercial de bebidas.",
              "foco": [{"seccion": "Bebidas", "desde": FECHA, "hasta": "2026-12-29", "detalle": "Fiestas"},
                       {"seccion": "Almacén", "desde": "2026-11-01", "hasta": "2026-11-30", "detalle": "Ya pasó"}]}
    dia = vc.armar_dia(FECHA, _dia(), {}, set(), SECCIONES, perfil, _fuerza, HOY)
    s = vc.sistema("", COMERCIAL, perfil, "Ana", False, {"cadena": "Disco", "filtro": "fuertes", "orden": "vencen"},
                   dia, HOY)
    assert s.startswith("Sos Valentina") and "Acá, en Mi competencia" in s and vc.COMO_SE_ARMA in s
    assert "LO QUE SIGUE quien te escribe, Ana:" in s and "- Secciones: Bebidas" in s and "- Cadenas: Disco, Géant" in s
    assert "- Planificación vigente: «Fiestas» (Bebidas, del 15/12/2026 al 29/12/2026)" in s and "Ya pasó" not in s
    assert "«Soy comercial de bebidas.»" in s
    assert "LAS CAMPAÑAS SON DEL 15/12/2026:" in s and "En total, 4 campañas de 3 cadenas: Ta-Ta 2, " in s
    assert "Disco 1" in s and "Géant 1" in s
    assert "En su página: 2; quedaron fuera de lo que sigue 2." in s
    assert "LO QUE TIENE A LA VISTA AHORA: lo suyo; solo la cadena Disco; solo las de «Fuertes»; ordenadas: las que " \
           "terminan antes primero." in s
    assert agentes.INSTRUCCION_NO_PUEDE_PEDIR in s
    assert agentes.INSTRUCCION_PUEDE_PEDIR in vc.sistema("", ADMIN, perfil, "Ana", False, {}, dia, HOY)
    # El ejemplo y un día que no es hoy.
    ejemplo = mc.ejemplo(HOY)
    nombre = ejemplo.pop("nombre")
    e = vc.sistema("", COMERCIAL, ejemplo, nombre, True, {}, dia, date(2026, 12, 16))
    assert "el comercial del ejemplo, «Comercial de Almacén y Bebidas (ejemplo)»" in e
    assert "«El ejemplo»" in e and "la corrida de hoy todavía no está" in e
    sin_nada = vc.perfil_dicho(mc.perfil_vacio(), "Ana", False, HOY)
    assert "Todavía no eligió qué sigue: ve todas las campañas del día." in sin_nada


# ── La conversación, con el modelo simulado ───────────────────────────────────

class _Bloque(SimpleNamespace):
    pass


def _respuesta_ia(*bloques, parar="end_turn"):
    return SimpleNamespace(stop_reason=parar, usage=SimpleNamespace(input_tokens=80, output_tokens=15),
                           content=list(bloques))


def test_contesta_mirando_las_campanas_y_anota_lo_que_gasta(monkeypatch):
    pedidos, usos = [], []
    respuestas = [
        _respuesta_ia(_Bloque(type="tool_use", id="t1", name="ver_campana", input={"clave": "c2"}), parar="tool_use"),
        _respuesta_ia(_Bloque(type="text", text="No te aparece porque no sigue Almacén.")),
    ]

    class Cliente:
        def __init__(self, *a, **k):
            self.messages = self

        async def create(self, **pedido):
            pedidos.append({**pedido, "messages": list(pedido["messages"])})
            return respuestas.pop(0)

    async def el_dia(fecha):
        assert fecha is None
        return FECHA, _dia(), {}, set(), SECCIONES

    async def memoria(_db, ambito):
        assert ambito == "campanas"
        return ""

    async def registrar(_db, user_id, feature, *_a):
        usos.append((user_id, feature))

    monkeypatch.setattr(vc.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(vc.anthropic, "AsyncAnthropic", Cliente)
    monkeypatch.setattr(vc.mc, "el_dia", el_dia)
    monkeypatch.setattr(vc.mc, "fuerza_de_valentina", lambda: _fuerza)
    monkeypatch.setattr(vc.agentes, "memoria", memoria)
    monkeypatch.setattr(vc, "log_ai_usage", registrar)
    perfil = {**mc.perfil_vacio(), "secciones": ["Bebidas"]}
    r = asyncio.run(vc.hablar("¿por qué no me aparece la de galletitas?", [], None, 5, usuario=COMERCIAL,
                              perfil=perfil, nombre="Ana", pantalla={"filtro": "todas"}, hoy=HOY))
    assert r["respuesta"] == "No te aparece porque no sigue Almacén." and usos == [(5, "mi_competencia_valentina")] * 2
    assert [h["name"] for h in pedidos[0]["tools"]] == ["campanas_del_dia", "ver_campana"]   # sin pedir cambios
    assert "LO QUE SIGUE quien te escribe, Ana:" in pedidos[0]["system"]
    devuelto = json.loads(pedidos[1]["messages"][-1]["content"][0]["content"])
    assert devuelto["clave"] == "c2" and devuelto["la_ve"] is False


def test_un_admin_le_pide_un_cambio_desde_mi_competencia(monkeypatch):
    anotados = []
    respuestas = [
        _respuesta_ia(_Bloque(type="tool_use", id="t1", name=agentes.HERRAMIENTA_PEDIR_CAMBIO["name"],
                              input={"titulo": "Filtro por marca", "que_pide": "Ver solo una marca"}), parar="tool_use"),
        _respuesta_ia(_Bloque(type="text", text="Listo, quedó anotado.")),
    ]

    class Cliente:
        def __init__(self, *a, **k):
            self.messages = self

        async def create(self, **pedido):
            assert agentes.HERRAMIENTA_PEDIR_CAMBIO in pedido["tools"]
            return respuestas.pop(0)

    async def el_dia(_fecha):
        return None, None, {}, set(), {}

    async def nada(*_a, **_k):
        return ""

    async def pedir_cambio(_db, agente, usuario, entrada, pantalla):
        anotados.append((agente, usuario.id, entrada["titulo"], pantalla))
        return "Anotado en la pizarra como pedido #9."

    monkeypatch.setattr(vc.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(vc.anthropic, "AsyncAnthropic", Cliente)
    monkeypatch.setattr(vc.mc, "el_dia", el_dia)
    monkeypatch.setattr(vc.agentes, "memoria", nada)
    monkeypatch.setattr(vc.agentes, "pedir_cambio", pedir_cambio)
    monkeypatch.setattr(vc, "log_ai_usage", nada)
    r = asyncio.run(vc.hablar("quiero filtrar por marca", [], None, 5, usuario=ADMIN, perfil=mc.perfil_vacio(), hoy=HOY))
    assert r["respuesta"] == "Listo, quedó anotado."
    assert anotados == [("valentina", 5, "Filtro por marca", "/mi-competencia")]


# ── La ruta ───────────────────────────────────────────────────────────────────

@pytest.fixture
def cliente(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    from app.api.routes import mi_competencia as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    estado = {"usuario": COMERCIAL, "usados": 0, "hablo": []}

    class Base:
        async def scalar(self, _q):
            return estado["usados"]

        async def get(self, _modelo, _clave):
            return None   # sin perfil guardado

        async def commit(self):
            pass

        async def rollback(self):
            pass

    async def base():
        yield Base()

    async def hablar(mensaje, historial, _db, user_id, **kw):
        estado["hablo"].append(kw)
        return {"respuesta": f"eco: {mensaje}", "usage_items": [
            {"provider": "anthropic", "model": vc.settings.MODELO_IA, "input_tokens": 10, "output_tokens": 5}]}

    monkeypatch.setattr(vc, "hablar", hablar)
    monkeypatch.setattr("app.core.config.settings.ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(rutas, "_hoy", lambda: HOY)
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    limiter.reset()
    return TestClient(app), estado, rutas


def test_un_comercial_sin_permisos_de_ia_le_habla(cliente):
    c, estado, _ = cliente
    r = c.post("/mi-competencia/valentina/hablar", json={
        "mensaje": "¿qué hace Ta-Ta hoy?", "pantalla": {"cadena": "Ta-Ta", "filtro": "nuevas", "orden": "fuerza"}})
    assert r.status_code == 200 and r.json()["respuesta"] == "eco: ¿qué hace Ta-Ta hoy?"
    assert r.json()["usage"]["total_tokens"] == 15
    kw = estado["hablo"][0]
    assert kw["perfil"] == mc.perfil_vacio() and kw["nombre"] == "Comercial de prueba" and kw["ejemplo"] is False
    assert kw["pantalla"] == {"cadena": "Ta-Ta", "filtro": "nuevas", "orden": "fuerza"} and kw["hoy"] == HOY
    assert kw["usuario"] is COMERCIAL


def test_mirando_el_ejemplo_contesta_sobre_el_ejemplo(cliente):
    c, estado, _ = cliente
    assert c.post("/mi-competencia/valentina/hablar", json={"mensaje": "¿qué sigue?", "ejemplo": True}).status_code == 200
    kw = estado["hablo"][0]
    assert kw["ejemplo"] is True and kw["nombre"] == "Comercial de Almacén y Bebidas (ejemplo)"
    assert kw["perfil"]["secciones"] == ["Almacén", "Bebidas"] and "nombre" not in kw["perfil"]


def test_sin_el_permiso_de_la_pagina_no(cliente):
    c, estado, _ = cliente
    estado["usuario"] = _usuario("ai.precios", "calendario.view")
    assert c.post("/mi-competencia/valentina/hablar", json={"mensaje": "hola"}).status_code == 403
    assert estado["hablo"] == []


def test_tope_por_dia_bajo(cliente):
    c, estado, rutas = cliente
    assert rutas.VALENTINA_POR_DIA < 80          # más bajo que el de los otros ayudantes (80)
    estado["usados"] = rutas.VALENTINA_POR_DIA
    r = c.post("/mi-competencia/valentina/hablar", json={"mensaje": "hola"})
    assert r.status_code == 429 and "Mañana seguimos" in r.json()["detail"]
    estado["usados"] = rutas.VALENTINA_POR_DIA - 1
    assert c.post("/mi-competencia/valentina/hablar", json={"mensaje": "hola"}).status_code == 200


def test_lo_que_manda_la_pagina_se_controla(cliente):
    c, _, _ = cliente
    assert c.post("/mi-competencia/valentina/hablar",
                  json={"mensaje": "hola", "pantalla": {"filtro": "todo"}}).status_code == 422
    assert c.post("/mi-competencia/valentina/hablar", json={"mensaje": "h"}).status_code == 422


def test_lo_que_dice_el_tope_es_cierto():
    """El comentario del tope (16/12/2026) decía «una pregunta usa de 1 a 3» (son hasta MAX_VUELTAS, 4) y
    comparaba con «las pantallas que piden un permiso de IA», entre ellas Ramiro y Clientes VIP, que piden el de
    su página como esta."""
    import inspect

    from app.api.routes import clientes_vip, mi_competencia, precios, rrss
    from app.services import valentina_competencia as vc

    fuente = inspect.getsource(mi_competencia)
    comentario = fuente[fuente.rindex("\n\n", 0, fuente.index("VALENTINA_POR_DIA = ")):fuente.index("VALENTINA_POR_DIA = ")]
    assert f"de 1 a vc.MAX_VUELTAS, {vc.MAX_VUELTAS})" in comentario
    assert "1 a 3" not in comentario and "piden un permiso de IA" not in comentario
    assert "contra 80" in comentario and rrss.RAMIRO_POR_DIA == clientes_vip.VALENTINA_POR_DIA == precios.VALENTINA_POR_DIA == 80
    # Ramiro y Clientes VIP piden el permiso de su página, no uno de IA (por eso «como Ramiro… que tampoco»).
    assert 'require_permission("rrss.view")' in inspect.getsource(rrss.hablar_con_ramiro)
    assert "vip.PERMISO_VER" in inspect.getsource(clientes_vip)
