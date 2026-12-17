"""Lucía en el Diccionario (Ivan, 15/12/2026: «te dije que revises todas las herramientas, el asistente de cada
uno debe ser el que tiene la tarea»).

/materiales/diccionario es el catálogo de las descripciones de cenefa, que son de Lucía. Es el mismo chat de
Cenefas y el Convertidor (chat_cenefas.py) con el contexto «diccionario»: sabe dónde está y cómo se usa la
pantalla, y a quien puede ver el Diccionario le busca ahí qué hay y qué falta (cenefas/diccionario.py). Sin
base ni API: la base y el modelo son de mentira.
"""
import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql

from app.services import agentes
from app.services.cenefas import chat_cenefas as cc
from app.services.cenefas import diccionario as dic


def _usuario(*permisos, uid=7, externo=False):
    return SimpleNamespace(id=uid, full_name="X", permissions=list(permisos), is_superuser=False,
                           es_externo=externo, is_active=True)


SOLO_IA = _usuario("ai.cenefas")
DEL_DICCIONARIO = _usuario("ai.cenefas", "cenefas.diccionario")
DEL_CONVERTIDOR = _usuario("ai.cenefas", "cenefas.convertidor.view")
ADMIN = _usuario("ai.cenefas", "cenefas.diccionario", "platform.admin")


def _sql(expresion) -> str:
    return str(expresion.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


# ---------------------------------------------------------------------------
# Sabe dónde está y cómo se usa el Diccionario
# ---------------------------------------------------------------------------

def test_sabe_que_esta_en_el_diccionario():
    linea = cc._contexto_line("diccionario")
    assert "en el Diccionario (/materiales/diccionario)" in linea
    assert "se abrevia" in linea and "qué entrada falta" in linea and "cómo se usa la pantalla" in linea
    assert "mundo" not in linea                     # antes: «generando cenefas del mundo diccionario»
    # Lo de siempre no cambia.
    assert cc._contexto_line("convertidor") == "El usuario está en el Convertidor de Excel."
    assert cc._contexto_line("rompe_precios") == "El usuario está generando cenefas del mundo rompe precios."
    assert cc._contexto_line(None) == ""


def test_sabe_como_se_usa_y_como_se_escribe_lo_que_viene_abreviado():
    saber = cc._CONOCIMIENTO
    assert "EL DICCIONARIO (/materiales/diccionario" in saber
    for cosa in ("Singulares", "Plurales", "el lápiz", "el tacho borra el grupo", "Descargar Excel",
                 "En la pantalla no se agregan entradas", "actualizar_descripcion_sku", "buscar_en_el_diccionario"):
        assert cosa in saber, cosa
    # Lo que viene de gestión: abreviado y en mayúscula, y cómo se escribe entero.
    assert "AURICULAR PHILIPS INALAM. UPBEAT NEGRO" in saber
    assert "TI (o IT, T.I., T.INGLESA) es TIENDA INGLESA" in saber and "MH es MEAT HOUSE" in saber
    assert "1K. es 1 kg" in saber and "la marca nunca la deduzco" in saber
    # Va en la parte fija (la que se cachea), una sola vez.
    assert cc._SYSTEM_PROMPT.count("EL DICCIONARIO (/materiales/diccionario") == 1


def test_un_pedido_de_cambio_dice_desde_que_pantalla():
    assert cc.pantalla("diccionario") == "/materiales/diccionario"
    assert cc.pantalla("convertidor") == "/materiales/convertidor"
    assert cc.pantalla("rompe_precios") == "/materiales/cenefas" == cc.pantalla(None)


# ---------------------------------------------------------------------------
# Busca en el Diccionario, con los permisos de la pantalla
# ---------------------------------------------------------------------------

def _nombres(usuario):
    return [h["name"] for h in cc.herramientas_para(usuario)]


def test_la_busqueda_se_le_ofrece_a_quien_ve_el_diccionario():
    assert _nombres(SOLO_IA) == ["actualizar_descripcion_sku"]
    assert _nombres(DEL_DICCIONARIO) == ["actualizar_descripcion_sku", "buscar_en_el_diccionario"]
    assert _nombres(DEL_CONVERTIDOR) == ["actualizar_descripcion_sku", "buscar_en_el_diccionario"]
    assert _nombres(ADMIN) == ["actualizar_descripcion_sku", "buscar_en_el_diccionario", "pedir_cambio_al_escuadron"]
    assert _nombres(None) == ["actualizar_descripcion_sku"]
    # A una cuenta externa no le sirve el permiso aunque lo tuviera en la lista.
    assert "buscar_en_el_diccionario" not in _nombres(_usuario("cenefas.diccionario", externo=True))
    # Mismos permisos que las rutas GET del Diccionario.
    assert dic.PERMISOS == ("cenefas.convertidor.view", "cenefas.diccionario")
    assert dic.HERRAMIENTA["name"] == "buscar_en_el_diccionario"
    assert set(dic.HERRAMIENTA["input_schema"]["properties"]) == {"buscar", "codigos", "solo_en_mayuscula"}


def test_si_la_cuenta_no_ve_el_diccionario_no_busca():
    texto, es_error = asyncio.run(cc._ejecutar_tool(object(), 7, "buscar_en_el_diccionario", {"buscar": "coca"},
                                                    SOLO_IA))
    assert es_error and "no ve el Diccionario" in texto


def test_los_codigos_se_leen_como_los_guarda_el_catalogo():
    assert dic.codigos_pedidos(["608094, 12345 77", 17780.0, "608094", "", None, "  "]) == ["608094", "12345", "77", "17780"]
    assert dic.codigos_pedidos("608094;12345") == ["608094", "12345"]
    assert dic.codigos_pedidos(None) == []
    assert len(dic.codigos_pedidos([str(i) for i in range(200)])) == dic.MAX_CODIGOS
    assert dic.codigos_pedidos(["12345-A"]) == ["12345-A"]       # un código con variante sigue entero


def test_lo_que_sigue_como_viene_de_gestion_es_lo_que_no_tiene_minusculas():
    sql = _sql(dic.en_mayuscula(dic.SkuDescripcion.descripcion))
    assert "upper(sku_descripciones.descripcion) = sku_descripciones.descripcion" in sql
    assert "lower(sku_descripciones.descripcion) != sku_descripciones.descripcion" in sql   # y tiene letras
    singulares = " ".join(_sql(f) for f in dic.filtros_singulares("coca", ["608094"], True))
    assert "ILIKE '%%coca%%'" in singulares and "IN ('608094')" in singulares and "upper(" in singulares
    plurales = " ".join(_sql(f) for f in dic.filtros_plurales("coca", ["608094"], False))
    assert "array_to_string(cenefa_grupos_unificados.skus" in plurales
    assert "cenefa_grupos_unificados.skus && ARRAY['608094']" in plurales and "upper(" not in plurales
    assert dic.filtros_singulares("", [], False) == []


class _Resultado:
    def __init__(self, valor):
        self.valor = valor

    def scalar_one(self):
        return self.valor

    def all(self):
        return self.valor

    def scalars(self):
        return self


class _Base:
    """Contesta las consultas en el orden en que buscar() las hace."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.consultas = []

    async def execute(self, consulta):
        self.consultas.append(consulta)
        return _Resultado(self.respuestas.pop(0))


def test_dice_que_esta_y_que_falta_de_una_lista_de_codigos():
    tocada = datetime(2026, 12, 15, 2, 0, tzinfo=timezone.utc)    # en Montevideo, todavía el 14
    fila = SimpleNamespace(sku="608094", descripcion="Yogur CONAPROLE. Frutilla. 1 kg", updated_at=tocada)
    vieja = SimpleNamespace(sku="77", descripcion="AURICULAR PHILIPS INALAM. UPBEAT NEGRO", updated_at=None)
    grupo = SimpleNamespace(nombre="Coca Cola Light o Zero", descripcion="Refresco COCA COLA. Light o zero. 2.25 L",
                            skus=["63009", "211797"])
    db = _Base(2, [(fila, "Emi"), (vieja, None)], 1, [grupo], ["608094", "77"])
    r = asyncio.run(dic.buscar(db, None, ["608094", "12345", "77"], False))
    assert r["buscado"] is None
    assert r["singulares"] == {"encontradas": 2, "mostrando": "todas", "entradas": [
        {"codigo": "608094", "descripcion": "Yogur CONAPROLE. Frutilla. 1 kg", "actualizada": "2026-12-14",
         "quien": "Emi"},
        {"codigo": "77", "descripcion": "AURICULAR PHILIPS INALAM. UPBEAT NEGRO", "actualizada": None, "quien": None},
    ]}
    assert r["plurales"]["grupos"] == [{"nombre": "Coca Cola Light o Zero",
                                        "descripcion": "Refresco COCA COLA. Light o zero. 2.25 L",
                                        "codigos": ["63009", "211797"]}]
    assert r["codigos_sin_descripcion"] == ["12345"]
    assert len(db.consultas) == 5 and not db.respuestas


def test_con_muchas_dice_cuantas_muestra_y_sin_nada_da_los_totales():
    filas = [(SimpleNamespace(sku=str(i), descripcion="X", updated_at=None), None) for i in range(dic.MAX_ENTRADAS)]
    r = asyncio.run(dic.buscar(_Base(120, filas, 0, []), "  leche  entera ", None, False))
    assert r["buscado"] == "leche entera"
    assert r["singulares"]["mostrando"] == f"las primeras {dic.MAX_ENTRADAS} de 120"
    assert "codigos_sin_descripcion" not in r
    totales = asyncio.run(dic.buscar(_Base(9500, 320, 253)))
    assert totales["singulares"] == 9500 and totales["plurales"] == 320 and totales["singulares_en_mayuscula"] == 253


# ---------------------------------------------------------------------------
# El chat entero, con el modelo de mentira
# ---------------------------------------------------------------------------

class _Bloque(SimpleNamespace):
    pass


class _ClienteSimulado:
    """Primero busca en el Diccionario y pide un cambio; después contesta."""
    pedidos: list = []

    def __init__(self, *a, **k):
        self.messages = self

    async def create(self, **pedido):
        # Los mensajes como estaban en ese pedido (el chat sigue agregando a la misma lista).
        _ClienteSimulado.pedidos.append({**pedido, "messages": list(pedido["messages"])})
        uso = SimpleNamespace(input_tokens=100, output_tokens=20, cache_creation_input_tokens=0,
                              cache_read_input_tokens=0)
        if len(_ClienteSimulado.pedidos) == 1:
            return SimpleNamespace(stop_reason="tool_use", usage=uso, content=[
                _Bloque(type="tool_use", id="t1", name="buscar_en_el_diccionario", input={"codigos": ["608094"]}),
                _Bloque(type="tool_use", id="t2", name="pedir_cambio_al_escuadron",
                        input={"titulo": "Alta manual", "que_pide": "Agregar entradas desde el Diccionario"}),
            ])
        return SimpleNamespace(stop_reason="end_turn", usage=uso,
                               content=[_Bloque(type="text", text="El 608094 no está: falta en el Diccionario.")])


def test_en_el_diccionario_busca_y_contesta(monkeypatch):
    _ClienteSimulado.pedidos = []
    monkeypatch.setattr(cc.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(cc.anthropic, "AsyncAnthropic", _ClienteSimulado)
    usos, buscados, cambios = [], [], []

    async def registrar(_db, user_id, feature, *_a):
        usos.append((user_id, feature))

    async def memoria(_db, ambito):
        assert ambito == "cenefas"
        return ""

    async def buscar(_db, texto, codigos, solo_en_mayuscula):
        buscados.append((texto, codigos, solo_en_mayuscula))
        return {"codigos_sin_descripcion": ["608094"]}

    async def pedir_cambio(_db, agente, _usuario, _entrada, pantalla):
        cambios.append((agente, pantalla))
        return "Anotado en la pizarra como pedido #9."

    async def nada_aprobado(_db):
        return ""

    monkeypatch.setattr(cc, "log_ai_usage", registrar)
    monkeypatch.setattr(cc.agentes, "memoria", memoria)
    monkeypatch.setattr(cc.diccionario, "buscar", buscar)
    monkeypatch.setattr(agentes, "pedir_cambio", pedir_cambio)
    monkeypatch.setattr("app.services.cenefas.conocimiento.contexto_para_el_agente", nada_aprobado)

    r = asyncio.run(cc.consultar("¿está el 608094?", [], "diccionario", object(), 7, usuario=ADMIN))
    assert r["respuesta"] == "El 608094 no está: falta en el Diccionario."
    primero, segundo = _ClienteSimulado.pedidos
    assert primero["messages"][-1]["content"].startswith("El usuario está en el Diccionario")
    assert primero["messages"][-1]["content"].endswith("¿está el 608094?")
    assert [h["name"] for h in primero["tools"]] == [
        "actualizar_descripcion_sku", "buscar_en_el_diccionario", "pedir_cambio_al_escuadron"]
    assert buscados == [(None, ["608094"], False)]
    resultados = segundo["messages"][-1]["content"]
    assert json.loads(resultados[0]["content"]) == {"codigos_sin_descripcion": ["608094"]}
    assert resultados[0]["is_error"] is False
    assert cambios == [("lucia", "/materiales/diccionario")]    # la pizarra sabe de qué pantalla vino
    # Su propia clave en ai_usage_logs (16/12/2026: antes iba a «tinin_cenefas», la de Cenefas, sin tope).
    assert usos == [(7, "lucia_diccionario"), (7, "lucia_diccionario")]


# ---------------------------------------------------------------------------
# La ruta: el mismo permiso que el botón (ai.cenefas)
# ---------------------------------------------------------------------------

@pytest.fixture
def cliente(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    from app.api.routes import cenefas_convertidor as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    estado = {"usuario": _usuario("ai.cenefas", "cenefas.diccionario"), "contextos": [], "usados": 0, "contados": []}

    class Base:
        async def commit(self):
            pass

        async def scalar(self, consulta):
            # El tope del día: cuántos pedidos a la IA hizo hoy con esa clave (ai_usage_service.usos_de_hoy).
            estado["contados"].append(consulta.compile().params.get("feature_1"))
            return estado["usados"]

    async def base():
        yield Base()

    async def consultar(mensaje, historial, contexto, _db, user_id, **_kw):
        estado["contextos"].append(contexto)
        return {"respuesta": f"eco: {mensaje}", "usage_items": []}

    monkeypatch.setattr(rutas.chat_cenefas, "consultar", consultar)
    monkeypatch.setattr("app.core.config.settings.ANTHROPIC_API_KEY", "x")
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    limiter.reset()
    return TestClient(app), estado


def test_la_ruta_le_pasa_el_contexto_del_diccionario(cliente):
    c, estado = cliente
    r = c.post("/tools/cenefas/convertidor/chat/consultar",
               json={"mensaje": "¿cómo va TI?", "contexto": "diccionario", "historial": []})
    assert r.status_code == 200 and r.json()["respuesta"] == "eco: ¿cómo va TI?"
    assert estado["contextos"] == ["diccionario"]


def test_sin_ai_cenefas_no_hay_lucia(cliente):
    c, estado = cliente
    estado["usuario"] = _usuario("cenefas.diccionario")
    r = c.post("/tools/cenefas/convertidor/chat/consultar", json={"mensaje": "hola", "contexto": "diccionario"})
    assert r.status_code == 403


# ---------------------------------------------------------------------------
# Su clave en ai_usage_logs y su tope por día (16/12/2026): como los otros ayudantes
# ---------------------------------------------------------------------------

def test_cada_pantalla_nueva_anota_con_su_clave():
    assert cc.feature("diccionario") == "lucia_diccionario"
    for v2 in ("cenefas_v2", "cenefas_v2_generar", "cenefas_v2_informe", "cenefas_v2_jobs", "cenefas_v2_conocimiento"):
        assert cc.feature(v2) == "lucia_cenefas_v2", v2
    # Cenefas y el Convertidor, con la de siempre (el historial de consumo no se corta).
    assert cc.feature("convertidor") == cc.feature("rompe_precios") == cc.feature(None) == "tinin_cenefas"


def test_en_el_diccionario_tiene_tope_por_dia(cliente):
    from app.api.routes import cenefas_convertidor as rutas

    c, estado = cliente
    estado["usados"] = rutas.LUCIA_POR_DIA
    r = c.post("/tools/cenefas/convertidor/chat/consultar", json={"mensaje": "hola", "contexto": "diccionario"})
    assert r.status_code == 429 and "Mañana seguimos" in r.json()["detail"]
    assert estado["contextos"] == [] and estado["contados"] == ["lucia_diccionario"]
    estado["usados"] = rutas.LUCIA_POR_DIA - 1
    assert c.post("/tools/cenefas/convertidor/chat/consultar",
                  json={"mensaje": "hola", "contexto": "diccionario"}).status_code == 200
    # En Cenefas y el Convertidor no se cuenta nada (siguen como estaban).
    estado["usados"], estado["contados"] = 10_000, []
    assert c.post("/tools/cenefas/convertidor/chat/consultar",
                  json={"mensaje": "hola", "contexto": "convertidor"}).status_code == 200
    assert estado["contados"] == []


def test_en_el_diccionario_pide_tambien_el_permiso_del_diccionario(cliente):
    c, estado = cliente
    estado["usuario"] = _usuario("ai.cenefas", "cenefas.view")
    r = c.post("/tools/cenefas/convertidor/chat/consultar", json={"mensaje": "hola", "contexto": "diccionario"})
    assert r.status_code == 403 and "cenefas.diccionario" in r.json()["detail"]
    # Con el del Convertidor alcanza (los mismos que las rutas GET del Diccionario).
    estado["usuario"] = _usuario("ai.cenefas", "cenefas.convertidor.view")
    assert c.post("/tools/cenefas/convertidor/chat/consultar",
                  json={"mensaje": "hola", "contexto": "diccionario"}).status_code == 200


# ---------------------------------------------------------------------------
# Lucía en el motor v2 de cenefas (16/12/2026): el editor, generar, el informe, las corridas y lo aprendido
# ---------------------------------------------------------------------------

V2 = {"cenefas_v2": ("/materiales/cenefas/v2", "el editor de plantillas", "cenefas.edit"),
      "cenefas_v2_generar": ("/materiales/cenefas/v2/generar", "Generar cenefas", "cenefas.generate"),
      "cenefas_v2_informe": ("/materiales/cenefas/v2/informe", "Informe de producción", "cenefas.view"),
      "cenefas_v2_jobs": ("/materiales/cenefas/v2/jobs", "Historial de generaciones", "cenefas.view"),
      "cenefas_v2_conocimiento": ("/materiales/cenefas/v2/conocimiento", "Lo que aprendió Lucía", "cenefas.view")}


def test_en_el_motor_v2_sabe_en_que_pantalla_esta():
    for contexto, (ruta, nombre, permiso) in V2.items():
        linea = cc._contexto_line(contexto)
        assert f"({ruta})" in linea and nombre in linea, contexto
        assert "mundo" not in linea, contexto            # antes: «generando cenefas del mundo cenefas v2 …»
        assert cc.pantalla(contexto) == ruta              # un pedido de cambio dice de qué pantalla vino
        assert cc.PROPIAS[contexto].permisos == (permiso,), contexto
    # Las mismas pantallas que ponen a Lucía en el front, cada una con su contexto.
    from pathlib import Path

    front = Path(__file__).resolve().parents[2] / "frontend" / "app" / "(dashboard)"
    for contexto, (ruta, _n, _p) in V2.items():
        pagina = (front / ruta.lstrip("/") / "page.tsx").read_text(encoding="utf-8")
        assert f'<LuciaEnCenefas contexto="{contexto}"' in pagina, ruta


def test_en_el_motor_v2_pide_el_permiso_de_cada_pantalla(cliente):
    c, estado = cliente
    estado["usuario"] = _usuario("ai.cenefas", "cenefas.view")
    for contexto in ("cenefas_v2_informe", "cenefas_v2_jobs", "cenefas_v2_conocimiento"):
        assert c.post("/tools/cenefas/convertidor/chat/consultar",
                      json={"mensaje": "¿qué es esto?", "contexto": contexto}).status_code == 200, contexto
    # El editor pide cenefas.edit y generar, cenefas.generate (los de sus rutas): sin ellos, 403.
    for contexto, permiso in (("cenefas_v2", "cenefas.edit"), ("cenefas_v2_generar", "cenefas.generate")):
        r = c.post("/tools/cenefas/convertidor/chat/consultar", json={"mensaje": "hola", "contexto": contexto})
        assert r.status_code == 403 and permiso in r.json()["detail"], contexto
    assert estado["contextos"] == ["cenefas_v2_informe", "cenefas_v2_jobs", "cenefas_v2_conocimiento"]
    # Y el tope, compartido entre las cinco.
    from app.api.routes import cenefas_convertidor as rutas

    estado["usuario"], estado["usados"], estado["contados"] = _usuario("ai.cenefas", "cenefas.edit"), rutas.LUCIA_POR_DIA, []
    assert c.post("/tools/cenefas/convertidor/chat/consultar",
                  json={"mensaje": "hola", "contexto": "cenefas_v2"}).status_code == 429
    assert estado["contados"] == ["lucia_cenefas_v2"]
