"""El mapa de pruebas (app/data/mapa_de_pruebas.json) tiene todo y está al día (22/12/2026).

Ivan: «probar cada rincón de la aplicación». Que no falte ninguna, nunca:

1. Las claves son únicas, los campos están y los valores son válidos.
2. Cada pantalla del front (cada page.tsx) tiene exactamente una entrada de pantalla.
3. Cada ruta de la API aparece en alguna entrada, y el mapa no nombra rutas que no existen.
4. El Markdown (docs/equipo-nocturno/MAPA_DE_PRUEBAS.md) está al día con el JSON.
5. Cada área tiene su noche.
6. El mapa y los pasos de la prueba de la mañana dicen lo mismo, y ningún paso que corre en producción cubre algo
   que solo se prueba en la copia.

Si sale una pantalla o una ruta nueva sin su entrada, esto se pone en rojo: se suma al JSON y se corre
`python backend/scripts/mapa_de_pruebas.py --md`. Sin base ni red.
"""
import importlib.util
import pathlib
import sys

import pytest

BACKEND = pathlib.Path(__file__).resolve().parents[1]
RAIZ = BACKEND.parent
sys.path.insert(0, str(BACKEND / "scripts"))

import mapa_de_pruebas as M  # noqa: E402

REGISTRO = RAIZ / ".claude" / "skills" / "prueba-de-punta-a-punta" / "scripts" / "registro.py"


def _registro():
    if not REGISTRO.exists():
        pytest.skip("sin el skill prueba-de-punta-a-punta (la imagen del servidor solo trae backend/)")
    spec = importlib.util.spec_from_file_location("registro_de_humo", REGISTRO)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["registro_de_humo"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def mapa():
    return M.cargar()


def test_el_mapa_esta_bien_armado(mapa):
    assert M.problemas(mapa) == []
    assert len(mapa["funciones"]) >= 250
    assert {a["noche"] for a in mapa["areas"]} == set(M.NOCHES)


def test_las_areas_que_pidio_ivan_estan(mapa):
    nombres = " ".join(f["pantalla"] for f in mapa["funciones"]).lower()
    for algo in ("validación de rrss", "cenefa", "convertidor", "buscar precios", "buscar pares", "listas",
                 "mi competencia", "calendario", "tablero", "packaging", "redexpres", "finanzas", "clientes vip",
                 "dashboard", "administración", "oficina", "pizarra", "entrar", "contraseña", "don tino", "ramiro"):
        assert algo in nombres, algo


def test_cada_pantalla_del_front_tiene_su_entrada(mapa):
    pantallas = M.pantallas_del_front()
    assert "/redes-sociales/validacion" in pantallas and "/" in pantallas
    assert M.pantallas_sin_entrada(mapa, pantallas) == []


def test_cada_ruta_de_la_api_esta_en_el_mapa(mapa):
    from app.main import app

    rutas = M.rutas_de_la_app(app)
    assert len(rutas) > 300  # FastAPI 0.139 deja los routers incluidos adentro: si esto da 1, el recorrido se rompió
    assert "POST /api/v1/rrss/validaciones" in rutas
    assert M.rutas_sin_entrada(mapa, rutas) == []
    for ruta, motivo in M.RUTAS_SIN_ENTRADA.items():
        assert motivo.strip(), f"{ruta}: sin motivo"


def test_una_ruta_nueva_sin_entrada_se_ve():
    chico = {"funciones": [{"api": ["GET /api/v1/a/{id}"]}]}
    assert M.rutas_sin_entrada(chico, ["GET /api/v1/a/{a_id}/", "POST /api/v1/b"]) == [
        "POST /api/v1/b: ninguna entrada del mapa la nombra"]
    assert M.rutas_sin_entrada(chico, []) == ["GET /api/v1/a/{}: el mapa la nombra y no existe en la API"]
    assert M.normalizar("get /api/v1/watchlist/{watchlist_id}/") == "GET /api/v1/watchlist/{}"


def test_el_markdown_esta_al_dia(mapa):
    hecho = M.MARKDOWN.read_text(encoding="utf-8")
    assert hecho == M.a_markdown(mapa), "corré: python backend/scripts/mapa_de_pruebas.py --md"


def test_el_mapa_y_los_pasos_de_la_manana_dicen_lo_mismo(mapa):
    R = _registro()
    por = {f["clave"]: f for f in mapa["funciones"]}
    for paso in R.PASOS:
        for clave in R.claves_que_cubre(paso, mapa):
            assert clave in por, f"{paso.id}: {clave} no está en el mapa"
            assert paso.id in por[clave]["humo"], f"{clave}: el mapa no dice que la cubre {paso.id}"
    for f in mapa["funciones"]:
        for h in f["humo"]:
            assert h in R.POR_ID, f"{f['clave']}: el paso {h} no existe"
            assert h == "pantallas" or f["clave"] in R.POR_ID[h].cubre, f"{f['clave']}: {h} no la cubre"
        assert f["ia_rotacion"] == R.ia_del_dia(f["clave"]), f["clave"]


def test_ningun_paso_de_produccion_toca_lo_que_es_solo_de_la_copia(mapa):
    R = _registro()
    por = {f["clave"]: f for f in mapa["funciones"]}
    for paso in R.PASOS:
        for clave in R.claves_que_cubre(paso, mapa):
            assert por[clave]["donde"] != "solo_copia", f"{paso.id} cubre {clave}, que es solo de la copia"


def test_las_criticas_de_todos_los_dias_se_prueban_cada_manana(mapa):
    """Lo urgente del 22/12/2026: la Validación de RRSS, con la IA de verdad, todas las mañanas."""
    R = _registro()
    diarios = {c for p in R.PASOS if len(p.dias) == 5 for c in R.claves_que_cubre(p, mapa)}
    for clave in ("rrss.validar-planilla", "rrss.validar-mailing", "rrss.revisar-placas", "rrss.excel",
                  "rrss.borrar", "cenefas.generar-lote", "convertidor.export", "precios.buscar", "entrada.entrar"):
        assert clave in diarios, clave
    assert R.paso("rrss-planilla").usa_ia and R.paso("rrss-mailing").usa_ia


def test_la_cuenta_de_pruebas_tiene_los_permisos_justos():
    from app.models.role import ALL_PERMISSIONS, SOLO_A_MANO
    from app.services import salud_plataforma

    R = _registro()
    assert tuple(R.PERMISOS_DE_LA_CUENTA) == salud_plataforma.PERMISOS_DE_LA_CUENTA_DE_PRUEBAS
    assert set(R.PERMISOS_DE_LA_CUENTA) <= set(ALL_PERMISSIONS)
    assert R.permisos_peligrosos(R.PERMISOS_DE_LA_CUENTA) == []
    assert "escuadron.probar" in SOLO_A_MANO
    # Cada paso pide permisos que la cuenta tiene.
    for paso in R.PASOS:
        assert R.falta_para(paso, set(R.PERMISOS_DE_LA_CUENTA)) == [], paso.id
