"""El filtro de Valentina en Buscar precios (Ivan, 31/12/2026).

Ivan buscó «aceite de girasol» y le salió aceite de soja. No quiso reglas por
palabra («tiene que haber pienso de uno de ustedes que filtre»): lo que se
fija acá es que

1. a Valentina se le pide mirar la variedad (girasol no es soja) como
   criterio, sin rechazar por tamaño ni presentación, y con un techo de
   razonamiento (effort="low") para que no devuelva un JSON cortado;
2. una tanda que falla se parte en dos y se reintenta una vez antes de
   dejarla pasar sin revisar;
3. lo que queda sin revisar se cuenta («sin_revisar», contando cada
   sucursal) y llega a la pantalla en el evento final de la búsqueda, también
   cuando el filtro entero se cae.

Las de la ruta necesitan TEST_DATABASE_URL (como las de soporte); el resto no
usa base (db=None).
"""
import asyncio
import json
import re

from app.services import precios_ia


def _item(tienda: str, nombre: str) -> dict:
    return {"tienda": tienda, "nombre": nombre, "marca": None}


ITEMS = [
    _item("Ta-Ta", "Aceite Girasol Optimo 900 ml"),
    _item("Ta-Ta", "Aceite Girasol Optimo 900 ml"),  # otra sucursal: misma decisión
    _item("Disco", "Aceite de Soja Condesa 1 L"),
    _item("Devoto", "Sunflower oil Uruguay 1,5 L"),
]


def _respuesta_para(prompt: str) -> str:
    """Lo que contestaría un buen filtro: la soja afuera, el resto adentro."""
    items = {}
    for n, nombre in re.findall(r"^(\d+)\. \[[^\]]+\] (.+)$", prompt, re.M):
        es_soja = "soja" in nombre.lower()
        items[n] = {"mantener": not es_soja, "marca": None if es_soja else "Optimo"}
    return json.dumps({"items": items})


def _con_claude(monkeypatch, *, fallas: int = 0, falla_si=lambda prompt: False):
    """Reemplaza a Claude: las primeras `fallas` llamadas (y las que cumplen `falla_si`) devuelven
    un JSON cortado, como el que deja un modelo que se quedó sin tokens."""
    llamadas = []

    async def falso(system, prompt, max_tokens=800, effort=None):
        llamadas.append({"prompt": prompt, "max_tokens": max_tokens, "effort": effort})
        if len(llamadas) <= fallas or falla_si(prompt):
            return '{"items": {"1": {"mantener": tr', 10, 10
        return _respuesta_para(prompt), 10, 10

    monkeypatch.setattr(precios_ia, "_ask_claude", falso)
    return llamadas


def _filtrar(items=ITEMS):
    return asyncio.run(precios_ia.filtrar_relevancia_automatica("aceite de girasol", items, None, None))


def test_le_pide_mirar_la_variedad_sin_rechazar_por_tamano_y_con_techo_de_razonamiento(monkeypatch):
    llamadas = _con_claude(monkeypatch, fallas=0)
    _filtrar()
    prompt = llamadas[0]["prompt"]
    assert "variedad" in prompt and "soja no es aceite de girasol" in prompt
    assert "No rechaces por tamaño ni presentación" in prompt
    assert "lavarropas james" in prompt  # el ejemplo de la marca sigue
    assert llamadas[0]["effort"] == "low"


def test_si_la_tanda_vuelve_cortada_se_parte_en_dos_y_la_soja_queda_afuera(monkeypatch):
    llamadas = _con_claude(monkeypatch, fallas=1)
    filtro = _filtrar()
    assert len(llamadas) == 3  # la tanda entera y sus dos mitades
    assert filtro["indices_mantener"] == [0, 1, 3]
    assert filtro["sin_revisar"] == 0 and filtro["fallo_parcial"] is False
    assert filtro["conteo_por_marca"] == {"Optimo": 3}


def test_si_falla_tambien_el_reintento_lo_dice_contando_cada_sucursal(monkeypatch):
    # Falla toda tanda donde está la soja: la entera y la mitad [soja, sunflower]; la de girasol anda.
    llamadas = _con_claude(monkeypatch, falla_si=lambda prompt: "Soja" in prompt)
    filtro = _filtrar()
    assert len(llamadas) == 3
    assert filtro["fallo_parcial"] is True
    assert filtro["sin_revisar"] == 2  # soja y sunflower, una sucursal cada uno
    assert filtro["indices_mantener"] == [0, 1, 2, 3]  # la soja pasa, pero ahora la pantalla lo dice


def test_un_solo_producto_que_falla_no_se_reintenta(monkeypatch):
    llamadas = _con_claude(monkeypatch, fallas=5)
    filtro = _filtrar([_item("Disco", "Aceite de Soja Condesa 1 L")])
    assert len(llamadas) == 1
    assert filtro == {"indices_mantener": [0], "conteo_por_marca": {}, "fallo_parcial": True, "sin_revisar": 1}


def test_si_el_modelo_se_saltea_productos_cuentan_como_sin_revisar_no_como_descartados(monkeypatch):
    # JSON válido pero incompleto: solo contestó por el 1 (girasol) y el 3 no es un dict.
    async def incompleto(system, prompt, max_tokens=800, effort=None):
        return json.dumps({"items": {"1": {"mantener": True, "marca": "Optimo"}, "3": "sí"}}), 10, 10

    monkeypatch.setattr(precios_ia, "_ask_claude", incompleto)
    filtro = _filtrar()
    assert filtro["indices_mantener"] == [0, 1, 2, 3]  # la soja (2) y el sunflower (3) no se pierden callados
    assert filtro["sin_revisar"] == 2 and filtro["fallo_parcial"] is True


def test_items_vacio_es_todo_sin_revisar(monkeypatch):
    async def vacio(system, prompt, max_tokens=800, effort=None):
        return '{"items": {}}', 10, 10

    monkeypatch.setattr(precios_ia, "_ask_claude", vacio)
    filtro = _filtrar()
    assert filtro["indices_mantener"] == [0, 1, 2, 3] and filtro["sin_revisar"] == 4


def test_sin_resultados_no_hay_nada_sin_revisar():
    assert _filtrar([])["sin_revisar"] == 0


# ── La ruta: el evento final dice cuántos no se revisaron ────────────────────

from test_soporte_de_los_agentes import URL, _con_base, _producto, _tareas_falsas  # noqa: E402

if URL:
    from test_tablero_agencia_api import Cliente, _persona, correr


def _buscar(monkeypatch, filtro):
    from app.services.scraper import live_search as ls

    async def sin_sinonimos(*_a, **_k):
        return []

    monkeypatch.setattr(precios_ia, "filtrar_relevancia_automatica", filtro)
    monkeypatch.setattr(precios_ia, "generar_sinonimos_busqueda", sin_sinonimos)
    _tareas_falsas(monkeypatch, **{"Ta-Ta": [_producto("Ta-Ta", 1), _producto("Ta-Ta", 2)]})
    fin = {}

    async def prueba(d):
        ana = await _persona(d, "Ana Precios", permisos=("precios.search",))
        r = await Cliente(d.http, ana).get("/precios/buscar-vivo-stream", params={"q": "aceite", "cadenas": "Ta-Ta"})
        assert r.status_code == 200
        fin.update([json.loads(l[6:]) for l in r.text.splitlines() if l.startswith("data: ")][-1])
    correr(prueba)
    ls._cache.clear()
    return fin


@_con_base
def test_el_fin_de_la_busqueda_trae_cuantos_quedaron_sin_revisar(monkeypatch):
    async def a_medias(termino, items, db=None, user_id=None, **_k):  # la base viva le pasa «decisiones»
        return {"indices_mantener": [0, 1], "conteo_por_marca": {}, "fallo_parcial": True, "sin_revisar": 1}

    fin = _buscar(monkeypatch, a_medias)
    assert fin["done"] is True and fin["fallo_parcial"] is True and fin["sin_revisar"] == 1


@_con_base
def test_si_el_filtro_se_cae_entero_todos_quedan_sin_revisar(monkeypatch):
    async def roto(*_a, **_k):
        raise RuntimeError("sin IA")

    fin = _buscar(monkeypatch, roto)
    assert fin["fallo_parcial"] is True and fin["sin_revisar"] == len(fin["items_filtrados"]) == 2
