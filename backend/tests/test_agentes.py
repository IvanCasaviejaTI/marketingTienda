"""El Escuadrón con la API: quién es en cada pantalla, lo que aprendió y lo que la gente corrige.

Ivan (15/12/2026): «quiero que los agentes hereden y los viejos se borren… quiero conexión,
aprendizaje». Doña Tina, Tinín, DogTi y CatTi ya no están: lo suyo lo hacen Valentina, Lucía y
Ramiro (app/services/agentes.py), con su memoria compartida entre la API y sus rutinas.
"""
import asyncio
import importlib.util
import pathlib
from types import SimpleNamespace

import pytest

from app.services import agentes, escuadron, tino_personas

RAIZ = pathlib.Path(__file__).resolve().parents[1]


def test_cada_tarea_la_hace_uno_del_escuadron_y_dice_de_quien_la_heredo():
    assert {t.ambito: t.agente for t in agentes.TAREAS} == {
        "precios": "valentina", "finanzas": "valentina", "cenefas": "lucia", "rrss": "ramiro"}
    assert {t.ambito: t.heredada_de for t in agentes.TAREAS} == {
        "precios": "Doña Tina", "finanzas": "DogTi", "cenefas": "Tinín", "rrss": "CatTi"}
    for t in agentes.TAREAS:
        assert t.agente in escuadron.POR_CLAVE


def test_la_persona_es_la_del_escuadron_con_lo_que_hace_aca():
    p = agentes.persona("precios")
    assert p.startswith("Sos Valentina, economista y estadística del Escuadrón Lechuza")
    assert escuadron.POR_CLAVE["valentina"].como_es in p
    assert "Acá, en Precios, trabajás al instante" in p and "en tus rutinas" in p
    assert "modelo de lenguaje" in p                     # nunca dice que es un modelo
    assert tino_personas.REGLA_DE_SOPORTE not in p
    assert tino_personas.REGLA_DE_SOPORTE in agentes.persona("precios", soporte=True)
    assert "LO QUE APRENDISTE" in agentes.persona("cenefas", "LO QUE APRENDISTE: algo")
    for viejo in ("Doña Tina", "Tinín", "DogTi", "CatTi", "familia Tino"):
        for t in agentes.TAREAS:
            assert viejo not in agentes.persona(t.ambito), (viejo, t.ambito)
            assert viejo not in agentes.persona_corta(t.ambito), (viejo, t.ambito)


def test_la_presentacion_corta_es_una_linea_para_lo_de_mucho_volumen():
    corta = agentes.persona_corta("precios")
    assert corta.startswith("Sos Valentina, economista y estadística del Escuadrón Lechuza")
    assert "\n" not in corta
    # La corta cuesta mucho menos: va en los ~1.400 pedidos por día del filtro y los gemelos.
    assert len(corta) < len(agentes.persona("precios")) / 2
    assert agentes.persona_corta("rrss").startswith("Sos Ramiro, pruebas")
    assert agentes.persona_corta("cenefas").startswith("Sos Lucía, diseño")


def test_ya_no_estan_las_personas_viejas():
    for nombre in ("DONA_TINA_BASE", "TININ_BASE", "DOGTI_BASE", "CATTI_BASE"):
        assert not hasattr(tino_personas, nombre)
    assert hasattr(tino_personas, "DON_TINO_BASE")   # Don Tino sigue


def _nota(tema, texto):
    return SimpleNamespace(tema=tema, texto=texto)


def test_la_memoria_como_la_lee_el_agente():
    assert agentes.como_texto([]) == ""
    texto = agentes.como_texto([_nota("Gemelos: tamaños", "Si difiere el tamaño,\n no es el mismo.")])
    assert texto.startswith("LO QUE APRENDISTE")
    assert "- Gemelos: tamaños: Si difiere el tamaño, no es el mismo." in texto
    muchas = [_nota(f"tema {i}", "x" * 300) for i in range(100)]
    assert len(agentes.como_texto(muchas)) <= agentes.MAX_MEMORIA_CHARS + 200   # tope de largo


def test_la_memoria_se_lee_una_vez_cada_tanto_y_si_falla_sigue(monkeypatch):
    """Desde el 01/01/2027 la memoria sale del Drive (memoria_agentes; lo del Drive, en test_memoria_agentes.py)."""
    from app.services import memoria_agentes

    agentes.olvidar()
    llamadas = []

    async def leer(plazo=None):
        llamadas.append(plazo)
        return [{"id": 1, "agente": "valentina", "ambito": "precios", "tema": "A", "texto": "b", "activo": True},
                {"id": 2, "agente": "valentina", "ambito": "finanzas", "tema": "C", "texto": "d", "activo": True}]

    monkeypatch.setattr(memoria_agentes, "leer", leer)
    primera = asyncio.run(agentes.memoria(None, "precios"))
    segunda = asyncio.run(agentes.memoria(None, "precios"))
    assert "- A: b" in primera and "- C: d" not in primera and primera == segunda
    # Una vez cada 10 minutos, y nunca esperando al Drive más de PLAZO_S.
    assert llamadas == [agentes.PLAZO_S]
    agentes.olvidar()

    async def rota(plazo=None):
        raise memoria_agentes.SinMemoria("ConnectionError")

    monkeypatch.setattr(memoria_agentes, "leer", rota)
    assert asyncio.run(agentes.memoria(None, "cenefas")) == ""
    agentes.olvidar()


def test_una_senal_se_anota_en_su_sesion_y_nunca_rompe(monkeypatch):
    guardadas = []

    class Sesion:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        def add(self, fila):
            guardadas.append(fila)

        async def commit(self):
            pass

    monkeypatch.setattr(agentes, "_abrir_sesion", lambda: Sesion())
    asyncio.run(agentes.senal("cenefas", "descripcion_corregida", {"antes": "  YOGUR   " + "x" * 900}, user_id=3))
    assert len(guardadas) == 1
    s = guardadas[0]
    assert (s.agente, s.ambito, s.tipo, s.user_id) == ("lucia", "cenefas", "descripcion_corregida", 3)
    assert s.detalle["antes"].startswith("YOGUR x") and len(s.detalle["antes"]) == 400
    # Un tipo o un ámbito que no existe no se anota; si la base falla, no pasa nada.
    asyncio.run(agentes.senal("cenefas", "inventado", {}))
    asyncio.run(agentes.senal("clientes_vip", "comentario", {}))
    assert len(guardadas) == 1

    class Rota(Sesion):
        async def commit(self):
            raise RuntimeError("sin base")

    monkeypatch.setattr(agentes, "_abrir_sesion", lambda: Rota())
    asyncio.run(agentes.senal("rrss", "validacion_corregida", {"campo": "precio"}))


def _migracion():
    ruta = RAIZ / "migrations" / "versions" / "0115_herencia_de_los_agentes.py"
    spec = importlib.util.spec_from_file_location("m0115", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_la_0115_cambia_los_permisos_sin_que_nadie_gane_ni_pierda():
    m = _migracion()
    assert m.renombrado(["calendario.view", "ai.dona_tina", "ai.tinin", "ai.dogti"], m.RENOMBRES) == [
        "calendario.view", "ai.precios", "ai.cenefas", "ai.finanzas"]
    # Si ya tenía el nuevo, no queda repetido; lo demás no se toca.
    assert m.renombrado(["ai.precios", "ai.dona_tina", "ai.don_tino"], m.RENOMBRES) == ["ai.precios", "ai.don_tino"]
    assert m.renombrado(None, m.RENOMBRES) == []
    assert (m.revision, m.down_revision) == ("0115", "0114")


def test_los_permisos_nuevos_estan_y_los_viejos_no():
    from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES
    for nuevo in ("ai.precios", "ai.cenefas", "ai.finanzas"):
        assert nuevo in ALL_PERMISSIONS
    for viejo in ("ai.dona_tina", "ai.tinin", "ai.dogti"):
        assert viejo not in ALL_PERMISSIONS
    usuario = next(r for r in DEFAULT_ROLES if r["name"] == "Usuario")
    assert "ai.precios" in usuario["permissions"] and "ai.cenefas" in usuario["permissions"]
    assert "Valentina" in ALL_PERMISSIONS["ai.precios"] and "Lucía" in ALL_PERMISSIONS["ai.cenefas"]


# ---------------------------------------------------------------------------
# Las rutas de las rutinas
# ---------------------------------------------------------------------------

def _usuario(*permisos, uid=7):
    return SimpleNamespace(id=uid, full_name="X", permissions=list(permisos), is_superuser=False, es_externo=False,
                           mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True)


@pytest.fixture
def cliente(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import agentes as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.services import memoria_agentes

    async def sin_notas(plazo=None):
        return []

    # La memoria, del Drive (vacía): lo del Drive se prueba en test_memoria_agentes.py.
    monkeypatch.setattr(memoria_agentes, "leer", sin_notas)
    estado = {"usuario": _usuario("escuadron.contar")}

    class Base:
        async def execute(self, _consulta):
            return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: []), rowcount=0)

    async def base():
        yield Base()

    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    return TestClient(app), estado


def test_las_rutinas_ven_las_tareas_y_las_senales(cliente):
    c, _ = cliente
    r = c.get("/agentes")
    assert r.status_code == 200 and {x["heredada_de"] for x in r.json()} == {"Doña Tina", "DogTi", "Tinín", "CatTi"}
    assert c.get("/agentes/lucia/senales", params={"ambito": "cenefas"}).json() == []
    assert c.get("/agentes/valentina/memoria", params={"ambito": "precios"}).json() == []


def test_cada_uno_solo_ve_sus_ambitos_y_clientes_vip_no_entra_aca(cliente):
    c, _ = cliente
    assert c.get("/agentes/lucia/memoria", params={"ambito": "precios"}).status_code == 404
    assert c.get("/agentes/valentina/memoria", params={"ambito": "clientes_vip"}).status_code == 404
    assert c.get("/agentes/valentina/memoria", params={"ambito": "campanas"}).status_code == 200


def test_sin_ser_agente_ni_admin_no_se_entra(cliente):
    c, estado = cliente
    estado["usuario"] = _usuario("calendario.view", "ai.precios")
    assert c.get("/agentes").status_code == 403
    assert c.get("/agentes/lucia/senales").status_code == 403
    estado["usuario"] = _usuario("platform.admin")
    assert c.get("/agentes").status_code == 200


def test_el_chequeo_de_las_listas_se_ve_en_la_oficina_como_valentina(monkeypatch):
    """Desde el 15/12/2026 el chequeo de las listas (con los gemelos) es de Valentina: mientras corre
    se la ve trabajando y al terminar deja en su escritorio cuántos miró. Nunca rompe el chequeo."""
    from app.services import watchlist_service

    avisos = []

    async def anotar(agente, estado, que_hace="", minutos=60, **extra):
        avisos.append((agente, estado, que_hace, extra.get("entrega"), extra.get("enlace")))
        return True

    monkeypatch.setattr(escuadron, "contar_desde_el_servidor", anotar)
    asyncio.run(watchlist_service._en_la_oficina(True))
    asyncio.run(watchlist_service._en_la_oficina(False, 812, 37))
    assert avisos[0][:3] == ("valentina", "trabajando", "Revisando los precios y los gemelos de las listas de monitoreo")
    assert avisos[1] == ("valentina", "descansando", "",
                         "Revisé los precios de las listas de monitoreo: 812 productos, 37 con cambio de precio",
                         "/precios/listas")

    async def rota(*_a, **_k):
        raise RuntimeError("sin base")

    monkeypatch.setattr(escuadron, "contar_desde_el_servidor", rota)
    asyncio.run(watchlist_service._en_la_oficina(True))   # no tira
