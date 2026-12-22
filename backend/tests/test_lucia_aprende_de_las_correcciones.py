"""Lo que la gente le corrige a Lucía en el Convertidor le llega como señal.

Ivan (15/12/2026): «quiero conexión, aprendizaje». Lucía propone en la
plataforma (la descripción de un SKU, un grupo de variantes con su cartel, qué
es una columna que no se reconoce) y una persona decide. Cuando lo que se
guarda no es lo que ella propuso, se anota en agente_senales y ella lo revisa
en su rutina. Acá se fija cuándo se anota, qué se anota y cuándo NO (lo que se
aprueba tal cual no enseña nada y solo haría ruido).

Las rutas se llaman directo, con una base de mentira y `agentes.senal` simulada:
no hace falta Postgres.
"""
import asyncio
import uuid
from types import SimpleNamespace

import pytest

from app.api.routes import cenefas_convertidor as rutas
from app.services import agentes
from app.services.cenefas import correcciones

PERSONA = SimpleNamespace(id=7, is_superuser=False, permissions=["cenefas.edit"])


class BaseDeMentira:
    def __init__(self):
        self.commits = 0
        self.ejecutados = []

    async def execute(self, stmt):
        self.ejecutados.append(stmt)

    async def commit(self):
        self.commits += 1


@pytest.fixture
def senales(monkeypatch):
    anotadas = []

    async def senal(ambito, tipo, detalle=None, user_id=None):
        anotadas.append((ambito, tipo, detalle, user_id))

    monkeypatch.setattr(agentes, "senal", senal)
    return anotadas


# ---------------------------------------------------------------------------
# La descripción de un SKU (PATCH /descripciones/{sku})
# ---------------------------------------------------------------------------

@pytest.fixture
def upsert(monkeypatch):
    async def guardar(db, sku, descripcion, user_id):
        return sku.strip()
    monkeypatch.setattr(rutas, "upsert_sku_descripcion", guardar)


def _patch(descripcion, **extra):
    db = BaseDeMentira()
    payload = rutas.DescripcionUpdate(descripcion=descripcion, **extra)
    r = asyncio.run(rutas.update_descripcion("608094", payload, current_user=PERSONA, db=db))
    assert db.commits == 1
    return r


def test_si_cambian_la_descripcion_que_escribio_lucia_se_anota(senales, upsert):
    _patch("Aceite COCINERO. Girasol. 900 ml", sugerida="Aceite de girasol COCINERO. 900 ml")
    assert senales == [("cenefas", "descripcion_corregida",
                        {"sku": "608094", "antes": "Aceite de girasol COCINERO. 900 ml",
                         "despues": "Aceite COCINERO. Girasol. 900 ml"}, 7)]


def test_aprobada_tal_cual_o_editada_a_mano_no_se_anota(senales, upsert):
    _patch("Aceite COCINERO. 900 ml", sugerida="Aceite  COCINERO. 900 ml ")   # solo espacios
    _patch("Aceite COCINERO. 900 ml")                                         # la grilla o el Diccionario
    assert senales == []


def test_la_marca_en_mayuscula_tambien_es_una_correccion():
    assert correcciones.descripcion_corregida("1", "Vino Tienda Inglesa. 750 ml", "Vino TIENDA INGLESA. 750 ml") == {
        "sku": "1", "antes": "Vino Tienda Inglesa. 750 ml", "despues": "Vino TIENDA INGLESA. 750 ml"}
    assert correcciones.descripcion_corregida("1", "", "Vino. 750 ml") is None


# ---------------------------------------------------------------------------
# El grupo de variantes y su cartel (POST /grupos-unificados)
# ---------------------------------------------------------------------------

@pytest.fixture
def guardar_grupo(monkeypatch):
    async def guardar(db, *, nombre, descripcion, skus, user_id):
        return SimpleNamespace(id=uuid.uuid4(), nombre=nombre, skus=sorted(skus))
    monkeypatch.setattr(rutas, "guardar_grupo_unificado", guardar)


def _grupo(skus, descripcion, propuesta=None):
    db = BaseDeMentira()
    payload = rutas.GrupoUnificadoIn(nombre="Té LA VIRGINIA", descripcion=descripcion, skus=skus,
                                     propuesta=propuesta)
    asyncio.run(rutas.crear_grupo_unificado(payload, current_user=PERSONA, db=db))
    assert db.commits == 1


OPCIONES = ["Té LA VIRGINIA. Manzanilla, boldo o tilo. 25 saquitos",
            "Té LA VIRGINIA. Distintas variedades. 25 saquitos"]


def test_si_sacan_o_suman_productos_al_grupo_se_anota(senales, guardar_grupo):
    _grupo(["100", "200", "400"], OPCIONES[0],
           propuesta={"skus": ["100", "200", "300"], "opciones": OPCIONES})
    assert senales == [("cenefas", "categoria_corregida",
                        {"grupo": "Té LA VIRGINIA", "antes": ["100", "200", "300"], "despues": ["100", "200", "400"]},
                        7)]


def test_si_reescriben_el_cartel_se_anota_contra_la_opcion_mas_parecida(senales, guardar_grupo):
    _grupo(["100", "200"], "Té LA VIRGINIA. Distintas variedades. 20 saquitos",
           propuesta={"skus": ["200", "100"], "opciones": OPCIONES})
    assert senales == [("cenefas", "descripcion_corregida",
                        {"grupo": "Té LA VIRGINIA", "antes": OPCIONES[1],
                         "despues": "Té LA VIRGINIA. Distintas variedades. 20 saquitos"}, 7)]


def test_elegir_otra_de_sus_opciones_no_es_corregirla(senales, guardar_grupo):
    _grupo(["100", "200"], OPCIONES[1], propuesta={"skus": ["100", "200"], "opciones": OPCIONES})
    _grupo(["100", "200"], OPCIONES[1])        # un grupo que no salió de Lucía (uno guardado, un par M/A sin IA)
    assert senales == []


# ---------------------------------------------------------------------------
# Las columnas que no se reconocen (POST /columnas/confirmar-alias)
# ---------------------------------------------------------------------------

def _columnas(aliases):
    db = BaseDeMentira()
    payload = rutas.ConfirmarAliasRequest(aliases=aliases)
    r = asyncio.run(rutas.confirmar_alias_columnas(payload, current_user=PERSONA, db=db))
    assert db.commits == 1 and len(db.ejecutados) == 1
    return r


def test_si_la_columna_se_confirma_con_otro_campo_se_anota(senales):
    r = _columnas([
        {"header_norm": "pvp", "campo": "precio", "sugerido": "precioAnterior"},   # la corrigió
        {"header_norm": "importeanterior", "campo": "precioAnterior", "sugerido": "precioAnterior"},  # tal cual
        {"header_norm": "subcategoria", "campo": None, "sugerido": "comprador"},  # «no es ninguno»
        {"header_norm": "codigointerno", "campo": "codigo"},                       # sin propuesta de Lucía
    ])
    assert r == {"guardados": 4}
    assert senales == [
        ("cenefas", "columna_corregida", {"columna": "pvp", "antes": "precioAnterior", "despues": "precio"}, 7),
        ("cenefas", "columna_corregida", {"columna": "subcategoria", "antes": "comprador", "despues": "ninguno"}, 7),
    ]


def test_ninguno_de_los_dos_lados_no_es_una_correccion():
    assert correcciones.columna_corregida("x", None, None) is None
    assert correcciones.columna_corregida("x", None, "precio") == {"columna": "x", "antes": "ninguno", "despues": "precio"}


# ---------------------------------------------------------------------------
# Las mecánicas que no se reconocen (POST /mecanica/confirmar-alias), pedido #21
# ---------------------------------------------------------------------------

def _mecanicas(mecanicas):
    db = BaseDeMentira()
    payload = rutas.ConfirmarMecanicaRequest(mecanicas=mecanicas)
    r = asyncio.run(rutas.confirmar_alias_mecanica(payload, current_user=PERSONA, db=db))
    assert db.commits == 1 and len(db.ejecutados) == 1
    return r


def test_si_eligen_otra_mecanica_que_la_de_lucia_se_anota(senales):
    r = _mecanicas([
        {"ofertadet_norm": "llevatres", "ofertadet_display": "LLEVA TRES", "familia": "mxn",
         "sugerida": "combo", "ejemplos_oferta": ["3x2", " 3x2 ", ""]},                     # la corrigió
        {"ofertadet_norm": "pfijo", "ofertadet_display": "P FIJO", "familia": "sin_mecanica",
         "sugerida": "sin_mecanica"},                                                      # la aceptó tal cual
        {"ofertadet_norm": "viejo", "familia": "segunda"},                                 # sin sugerencia (front viejo)
    ])
    assert r == {"guardados": 3}
    assert senales == [("cenefas", "mecanica_corregida",
                        {"ofertadet": "LLEVA TRES", "antes": "combo", "despues": "mxn", "oferta": "3x2 | 3x2"}, 7)]


def test_mecanica_corregida_es_un_tipo_de_senal_valido():
    assert "mecanica_corregida" in agentes.TIPOS_DE_SENAL
    assert correcciones.mecanica_corregida("X", None, "combo") is None
    assert correcciones.mecanica_corregida("X", "combo", "combo") is None
    assert correcciones.mecanica_corregida("X", "combo", "mxn") == {"ofertadet": "X", "antes": "combo", "despues": "mxn"}


def test_lucia_lee_lo_aprendido_al_sugerir_mecanicas(monkeypatch):
    from app.services.cenefas import convertidor_ai

    vistos = {}

    async def memoria(db, ambito):
        vistos["ambito"] = ambito
        return "LO QUE APRENDISTE: «LLEVA N» es mxn, no combo."

    async def preguntar(sistema, prompt, max_tokens=0, **kw):
        vistos["sistema"] = sistema
        return '{"mecanicas": {"1": {"familia": "mxn", "motivo": "3x2"}}}', 1, 1

    async def log(*a, **k):
        return None

    monkeypatch.setattr(agentes, "memoria", memoria)
    monkeypatch.setattr(convertidor_ai, "_ask_claude", preguntar)
    monkeypatch.setattr(convertidor_ai, "log_ai_usage", log)
    r = asyncio.run(convertidor_ai.sugerir_familia_mecanica(
        [{"ofertadet_norm": "llevatres", "ofertadet_display": "LLEVA TRES", "ejemplos_oferta": ["3x2"]}], None, 7))
    assert vistos["ambito"] == "cenefas"
    assert vistos["sistema"].endswith("LO QUE APRENDISTE: «LLEVA N» es mxn, no combo.")
    assert r["sugerencias"][0]["familia"] == "mxn" and r["sugerencias"][0]["ejemplos_oferta"] == ["3x2"]
