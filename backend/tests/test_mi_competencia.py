"""Mi competencia y los comerciales (Ivan, 15/12/2026). Ver app/services/mi_competencia.py,
app/services/secciones_ti.py y app/api/routes/mi_competencia.py.

- La sección de cada campaña sale de sus productos, no del banner; el código
  de barras es solo un indicio (nunca decide); sin productos, «toda la
  tienda», la línea de la cadena, las palabras claras del texto o la marca.
- Lo que ve cada comercial: lo de sus secciones, cadenas y marcas, su foco
  primero, lo de toda la tienda, «más de esto» y «no me interesa», y lo que
  quedó fuera de su filtro.
- Las rutas: el permiso, el ejemplo, el perfil, la planificación sin IA, el
  banner solo del día y los perfiles para el Escuadrón.
- La cuenta de comercial en Administración y la 0114.
Sin base ni red: el usuario va por dependency_overrides, la base es de mentira y
el Storage es una carpeta.
"""
import asyncio
import importlib.util
import os
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES, LO_DE_TIENDA, SOLO_A_MANO
from app.services import campanas_competencia as cc
from app.services import mi_competencia as mc
from app.services import secciones_ti as st

HOY = date(2026, 12, 15)
FECHA = HOY.isoformat()
H1, H2 = "a" * 40, "b" * 40
URL = os.environ.get("TEST_DATABASE_URL")

# Un catálogo de Tienda chiquito, con sus secciones.
_TIENDA = [
    ("Refresco Coca-Cola 2,25 L", "Coca-Cola", "Bebidas > Bebidas sin alcohol"),
    ("Refresco Coca-Cola Zero 1,5 L", "Coca-Cola", "Bebidas > Bebidas sin alcohol"),
    ("Refresco Pepsi 2 L", "Pepsi", "Bebidas > Bebidas sin alcohol"),
    ("Agua mineral Salus 2 L", "Salus", "Bebidas > Bebidas sin alcohol"),
    ("Agua Salus con gas 1,5 L", "Salus", "Bebidas > Bebidas sin alcohol"),
    ("Cerveza Patricia 1 L", "Patricia", "Bebidas > Bebidas con alcohol"),
    ("Cerveza Pilsen 1 L", "Pilsen", "Bebidas > Bebidas con alcohol"),
    ("Vino tinto Tannat Don Pascual 750 ml", "Don Pascual", "Bebidas > Bebidas con alcohol"),
    ("Vino blanco Don Pascual 750 ml", "Don Pascual", "Bebidas > Bebidas con alcohol"),
    ("Espumante Cuvée Pinot 750 ml", "Cuvée", "Bebidas > Bebidas con alcohol"),
    ("Galletitas Maná dulces 400 g", "Maná", "Almacén > Galletas"),
    ("Galletitas Maná surtidas 300 g", "Maná", "Almacén > Galletas"),
    ("Galletitas de agua Famosa", "Famosa", "Almacén > Galletas"),
    ("Yerba Canarias 1 kg", "Canarias", "Almacén > Yerba"),
    ("Yerba Canarias serena 500 g", "Canarias", "Almacén > Yerba"),
    ("Papas fritas Lays 140 g", "Lays", "Almacén > Copetín"),
    ("Papas fritas Pringles 120 g", "Pringles", "Almacén > Copetín"),
    ("Maní salado Pehuajó 200 g", "Pehuajó", "Almacén > Copetín"),
    ("Pechuga de pollo x kg", "Tenent", "Frescos > Carnes"),
    ("Pechuga de pollo deshuesada", "Avícola", "Frescos > Carnes"),
    ("Asado de novillo x kg", "", "Frescos > Carnes"),
    ("Asado de cerdo x kg", "", "Frescos > Carnes"),
    ("Leche entera Conaprole 1 L", "Conaprole", "Frescos > Lácteos"),
    ("Leche descremada Conaprole 1 L", "Conaprole", "Frescos > Lácteos"),
    ("Shampoo Sedal 340 ml", "Sedal", "Perfumería > Cuidado Capilar y Coloración"),
    ("Shampoo Pantene 400 ml", "Pantene", "Perfumería > Cuidado Capilar y Coloración"),
    ("Detergente Nevex 3 L", "Nevex", "Limpieza > Limpieza de Ropa"),
    ("Detergente Ala 3 L", "Ala", "Limpieza > Limpieza de Ropa"),
    ("Smart TV Samsung 55 4K", "Samsung", "Electro y Tecnología > Audio - Smart TV - Video - Luces"),
    ("Smart TV LG 50", "LG", "Electro y Tecnología > Audio - Smart TV - Video - Luces"),
]


def _catalogo():
    productos = [SimpleNamespace(nombre=n, marca=m, seccion=s, gtin=None) for n, m, s in _TIENDA]
    return SimpleNamespace(productos=productos, por_gtin={})


@pytest.fixture(scope="module")
def clasificador():
    return st.clasificador_del_catalogo(_catalogo())


def _p(nombre, marca="", codigo="", categoria=None):
    p = {"nombre": nombre, "marca": marca, "codigo": codigo, "moneda": "$", "precio": 100.0, "link": "https://x"}
    if categoria:
        p["categoria"] = categoria
    return p


# ── La sección de cada campaña ────────────────────────────────────────────────

def test_las_palabras_que_dicen_algo():
    assert st.palabras("Galletitas Maná SURTIDAS 400 g x 3") == ["galletita", "mana", "surtida"]
    assert st.palabras("Vino de 750 ml") == ["vino"]
    assert st.clave_de_marca("Coca-Cola") == "marca:coca cola" and st.clave_de_marca("") is None


def test_un_producto_va_a_su_seccion_por_nombre_y_marca(clasificador):
    assert clasificador.clasificar("Cerveza Patricia 960 ml").subseccion == "Bebidas > Bebidas con alcohol"
    assert clasificador.clasificar("Galletitas surtidas 250 g").seccion == "Almacén"
    assert clasificador.clasificar("Pack x6", marca="Coca-Cola").seccion == "Bebidas"
    assert clasificador.clasificar("xyz qwerty") is None


def test_la_campana_es_de_la_seccion_de_sus_productos_no_del_banner(clasificador):
    # El banner dice «carne», pero los productos son bebidas: manda lo que trae.
    fila = {"cadena": "Disco", "promo": "Lo mejor para tu asado",
            "productos": [_p("Cerveza Patricia 1 L", "Patricia"), _p("Vino tinto Don Pascual", "Don Pascual"),
                          _p("Refresco Coca-Cola 1,5 L", "Coca-Cola")]}
    r = st.de_campana(fila, clasificador)
    assert r["secciones"] == ["Bebidas"] and r["fuente"] == "productos" and r["clasificados"] == 3
    assert "Bebidas > Bebidas con alcohol" in r["subsecciones"]


def test_mitad_y_mitad_es_de_las_dos(clasificador):
    fila = {"cadena": "Ta-Ta", "promo": "2x1", "productos": [
        _p("Galletitas Maná", "Maná"), _p("Galletitas de agua"), _p("Cerveza Pilsen", "Pilsen"), _p("Vino blanco")]}
    assert st.de_campana(fila, clasificador)["secciones"] == ["Almacén", "Bebidas"]


def test_repartida_en_muchas_secciones_es_general(clasificador):
    fila = {"cadena": "Géant", "promo": "Martes 20%", "productos": [
        _p("Galletitas Maná"), _p("Cerveza Patricia"), _p("Shampoo Sedal"), _p("Detergente Nevex"),
        _p("Smart TV Samsung"), _p("Pechuga de pollo")]}
    assert st.de_campana(fila, clasificador)["secciones"] == [st.GENERAL]


def test_el_codigo_de_barras_es_un_indicio_y_nunca_decide(clasificador):
    # El producto de Tienda con el mismo código es un shampoo (un código genérico): el nombre
    # dice cerveza. El código no cambia nada.
    shampoo = SimpleNamespace(seccion="Perfumería > Cuidado Capilar y Coloración")
    fila = {"cadena": "El Dorado", "promo": "x", "productos": [_p("Cerveza Patricia 1 L", codigo="7790001")]}
    r = st.de_campana(fila, clasificador, {"7790001": shampoo})
    assert r["secciones"] == ["Bebidas"]
    # Solo empuja hacia algo que el nombre ya proponía.
    base = clasificador.clasificar("Agua")
    empujado = clasificador.clasificar("Agua", por_codigo="Bebidas > Bebidas sin alcohol")
    assert empujado.confianza_sub >= base.confianza_sub
    assert clasificador.clasificar("Cerveza", por_codigo="Perfumería > Cuidado Capilar y Coloración").seccion == "Bebidas"


def test_la_categoria_de_la_cadena_ayuda(clasificador, monkeypatch):
    monkeypatch.setattr(st, "MINIMO_CATEGORIA", 2)   # el catálogo de juguete es chico
    r = clasificador.clasificar("Producto especial", categoria="Bebidas > Refrescos")
    assert r is None or r.seccion == "Bebidas"
    assert clasificador.clasificar("Promo especial", categoria="Bebidas > Cervezas").seccion == "Bebidas"


def test_sin_productos(clasificador):
    def de(promo, cadena="Disco", **extra):
        return st.de_campana({"cadena": cadena, "promo": promo, "productos": [], **extra}, clasificador)

    assert de("25% en toda la tienda con Santander") | {} == {**de("25% en toda la tienda con Santander"),
                                                               "secciones": [st.GENERAL], "fuente": "toda la tienda"}
    assert de("Black Week", cadena="Fama")["secciones"] == ["Electro y Tecnología"]
    assert de("Black Week", cadena="Fama")["fuente"] == "la cadena"
    assert de("Hasta 30% en vinos")["secciones"] == ["Bebidas"] and de("Hasta 30% en vinos")["fuente"] == "el texto"
    assert de("Frutas y verduras 30% de lunes a viernes")["secciones"] == ["Frescos"]
    assert de("Coca-Cola 2,25 L a $129", anunciante="Coca-Cola")["fuente"] == "la marca"
    assert de("Coca-Cola 2,25 L a $129", anunciante="Coca-Cola")["secciones"] == ["Bebidas"]
    assert de("Imperdibles de la semana")["secciones"] == [] and de("Imperdibles")["fuente"] == "sin datos"
    # Nombra muchas secciones: no se sabe.
    assert de("Juguetes, ropa, vinos y electro")["secciones"] == []


def test_las_secciones_de_tienda_son_las_mismas_en_las_lecturas_de_valentina():
    _, _, lv = cc.modulos()
    assert lv.SECCIONES_TI == st.SECCIONES + (st.GENERAL,)
    assert lv.validar({H1: {"promo": "x", "secciones": "Bebidas, Frescos, Bebidas"}})[H1]["secciones"] == "Bebidas, Frescos"
    with pytest.raises(ValueError, match="secciones"):
        lv.validar({H1: {"promo": "x", "secciones": "Carnes"}})


def test_las_22_cadenas_son_las_de_la_corrida():
    _, cd, _ = cc.modulos()
    carpeta = Path(cd.__file__).resolve().parent / "cadenas"
    otras = set()
    for f in carpeta.glob("*.py"):
        if not f.name.startswith("_") and f.name != "probar.py":
            m = re.search(r'^CADENA\s*=\s*"([^"]+)"', f.read_text(encoding="utf-8"), re.MULTILINE)
            if m:
                otras.add(m.group(1))
    assert set(mc.CADENAS) == set(cd.ORDEN_CADENAS) | otras and len(mc.CADENAS) == 22
    assert set(st.LINEA_DE_LA_CADENA) <= set(mc.CADENAS)


# ── Lo que ve cada uno ────────────────────────────────────────────────────────

def _fuerza(fila):
    return (5, ["carrusel principal, lugar 1"]) if "1/" in (fila.get("posicion") or "") else (0, [])


def _dia():
    return {"fecha": FECHA, "generado": "2026-12-15T07:40", "nuevas_hoy": ["c1"], "promos": [
        {"clave": "c1", "cadena": "Disco", "promo": "2x1 en cervezas", "imagen_hash": H1,
         "posicion": "Carrusel principal 1/5", "hasta": "2026-12-20",
         "productos": [_p("Cerveza Patricia 1 L", "Patricia")]},
        {"clave": "c2", "cadena": "Ta-Ta", "promo": "Galletitas 3x2", "imagen_hash": H2,
         "productos": [_p("Galletitas Maná", "Maná")]},
        {"clave": "c3", "cadena": "Ta-Ta", "promo": "Shampoo 20%", "productos": [_p("Shampoo Sedal", "Sedal")]},
        {"clave": "c4", "cadena": "Géant", "promo": "25% en toda la tienda con OCA", "productos": []},
        {"clave": "c5", "cadena": "Fama", "promo": "Black Week", "productos": []},
        {"clave": "c6", "cadena": "Devoto", "promo": "Coca-Cola a $99", "productos": [_p("Refresco Coca-Cola", "Coca-Cola")]},
    ]}


def _secciones(clasificador):
    return {f["clave"]: st.de_campana(f, clasificador) for f in _dia()["promos"]}


def _ver(clasificador, perfil, lecturas=None, guardados=frozenset({H1})):
    return mc.armar(_dia(), _secciones(clasificador), lecturas or {}, set(guardados),
                    {**mc.perfil_vacio(), **perfil}, _fuerza, HOY)


def _claves(vista):
    return [t["clave"] for t in vista["campanas"]]


def test_ve_lo_de_sus_secciones_y_lo_de_toda_la_tienda(clasificador):
    v = _ver(clasificador, {"secciones": ["Bebidas"]})
    assert _claves(v) == ["c1", "c6", "c4"]   # la más fuerte primero; lo de toda la tienda al final
    c1 = v["campanas"][0]
    assert c1["por_que"] == [{"tipo": "seccion", "valor": "Bebidas"}] and c1["secciones"] == ["Bebidas"]
    assert c1["fuerza"] == {"nivel": "fuerte", "puntos": 5, "por_que": "carrusel principal, lugar 1"}
    assert c1["banner"] == H1 and c1["nueva"] is True and c1["hasta"] == "2026-12-20"
    assert c1["productos"][0]["nombre"] == "Cerveza Patricia 1 L"
    assert v["campanas"][1]["banner"] is None   # c6 no tiene banner guardado
    assert v["campanas"][2]["por_que"] == [{"tipo": "general", "valor": ""}]
    fuera = v["fuera_de_tu_filtro"]
    assert fuera["total"] == 3 and {c["clave"] for c in fuera["campanas"]} == {"c2", "c3", "c5"}
    assert {x["seccion"] for x in fuera["por_seccion"]} == {"Almacén", "Perfumería", "Electro y Tecnología"}


def test_a_donde_lleva_el_banner():
    home = "https://www.disco.com.uy/"
    # Desde el 16/12 la corrida lo guarda en «link».
    assert mc.a_donde_lleva({"fuente": home, "link": "https://www.disco.com.uy/coleccion/123"}) ==         "https://www.disco.com.uy/coleccion/123"
    # Antes: el link del banner es el último de los otros links; la portada de la cadena nunca.
    assert mc.a_donde_lleva({"fuente": home, "otras_fuentes": ["https://www.disco.com.uy/bases", "https://www.disco.com.uy/landing/navidad"]}) ==         "https://www.disco.com.uy/landing/navidad"
    assert mc.a_donde_lleva({"fuente": home, "otras_fuentes": [home.rstrip("/")],
                             "productos_de": ["https://www.disco.com.uy/coleccion/9"]}) == "https://www.disco.com.uy/coleccion/9"
    assert mc.a_donde_lleva({"fuente": home, "link": "javascript:alert(1)"}) == ""
    assert mc.a_donde_lleva({"fuente": home}) == ""


def test_la_subseccion_pesa_mas_que_la_seccion(clasificador):
    v = _ver(clasificador, {"secciones": ["Bebidas > Bebidas sin alcohol", "Bebidas"]})
    assert _claves(v)[0] == "c6"


def test_sus_cadenas_filtran(clasificador):
    v = _ver(clasificador, {"secciones": ["Bebidas", "Almacén"], "cadenas": ["Ta-Ta"]})
    assert _claves(v) == ["c2"]
    assert {c["clave"] for c in v["fuera_de_tu_filtro"]["campanas"]} == {"c1", "c3", "c4", "c5", "c6"}


def test_sus_marcas_traen_lo_de_otras_secciones(clasificador):
    v = _ver(clasificador, {"marcas": ["Sedal"]})
    assert "c3" in _claves(v)
    assert next(t for t in v["campanas"] if t["clave"] == "c3")["por_que"] == [{"tipo": "marca", "valor": "Sedal"}]


def test_su_foco_va_primero(clasificador):
    foco = [{"seccion": "Almacén > Galletas", "desde": FECHA, "hasta": "2026-12-28", "detalle": "Galletitas 40%"}]
    v = _ver(clasificador, {"secciones": ["Bebidas"], "foco": foco})
    assert _claves(v)[0] == "c2"
    assert v["campanas"][0]["por_que"][0]["tipo"] == "foco" and v["campanas"][0]["por_que"][0]["valor"] == "Galletitas 40%"
    # Un foco que ya pasó no cuenta.
    viejo = [{**foco[0], "desde": "2026-11-01", "hasta": "2026-11-30"}]
    assert "c2" not in _claves(_ver(clasificador, {"secciones": ["Bebidas"], "foco": viejo}))


def test_no_me_interesa_la_saca_y_mas_de_esto_la_trae(clasificador):
    v = _ver(clasificador, {"secciones": ["Bebidas"], "reacciones": {"c1": "no", "c5": "mas"}})
    assert "c1" not in _claves(v) and v["ocultas"] == 1
    assert "c5" in _claves(v)
    assert not any(c["clave"] == "c1" for c in v["fuera_de_tu_filtro"]["campanas"])


def test_sin_nada_elegido_ve_todo_lo_de_sus_cadenas(clasificador):
    v = _ver(clasificador, {"cadenas": ["Ta-Ta"]})
    assert sorted(_claves(v)) == ["c2", "c3"]


def test_valentina_corrige_la_seccion_de_un_banner(clasificador):
    v = _ver(clasificador, {"secciones": ["Perfumería"]}, lecturas={H2: {"promo": "x", "secciones": "Perfumería"}})
    c2 = next(t for t in v["campanas"] if t["clave"] == "c2")
    assert c2["secciones"] == ["Perfumería"] and c2["seccion_por"] == "Valentina"


def test_lo_que_manda_la_persona_se_limpia():
    assert mc.es_seccion("Almacén") and mc.es_seccion("Almacén > Galletas")
    assert not mc.es_seccion("Carnes") and not mc.es_seccion("Almacén > ")
    assert not mc.es_seccion("Almacén > Inventada", {"Almacén > Galletas"})
    assert mc.limpiar_lista(["  Coca-Cola ", "Coca-Cola", "", "x" * 200]) == ["Coca-Cola", "x" * mc.MAX_LARGO_ITEM]
    focos = mc.limpiar_foco([
        {"seccion": "Frescos > Carnes", "desde": "2026-12-22", "hasta": "2026-12-28", "detalle": "60% en carnes"},
        {"seccion": "Carnes", "desde": "2026-12-22", "hasta": "2026-12-28"},
        {"seccion": "Frescos", "desde": "2026-12-28", "hasta": "2026-12-22"},
        {"seccion": "Frescos", "desde": "mañana", "hasta": "2026-12-22"},
        "no es un foco",
    ])
    assert focos == [{"seccion": "Frescos > Carnes", "desde": "2026-12-22", "hasta": "2026-12-28",
                      "detalle": "60% en carnes"}]


def test_el_ejemplo_tiene_todo_valido():
    e = mc.ejemplo(HOY)
    assert all(mc.es_seccion(s) for s in e["secciones"])
    assert all(c in mc.CADENAS for c in e["cadenas"])
    assert mc.limpiar_foco(e["foco"]) == e["foco"] and e["foco"][0]["desde"] == FECHA


# ── El permiso y la 0114 ──────────────────────────────────────────────────────

def _migracion():
    ruta = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0114_comerciales_y_pizarra.py"
    spec = importlib.util.spec_from_file_location("m0114", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_el_permiso_viene_con_admin_y_no_es_secreto():
    assert mc.PERMISO in ALL_PERMISSIONS and mc.PERMISO not in SOLO_A_MANO and mc.PERMISO not in LO_DE_TIENDA
    admin = next(r for r in DEFAULT_ROLES if r["name"] == "Admin")
    assert mc.PERMISO in admin["permissions"]


def test_la_0114_se_lo_da_a_los_admins_del_equipo():
    m = _migracion()
    assert m.revision == "0114" and m.down_revision == "0113" and m.PERMISO == mc.PERMISO
    assert m.con_permiso(["platform.admin"], externo=False) == ["platform.admin", mc.PERMISO]
    assert m.con_permiso(["platform.admin", mc.PERMISO], externo=False) == ["platform.admin", mc.PERMISO]
    assert m.con_permiso(["calendario.view"], externo=False) == ["calendario.view"]
    assert m.con_permiso(["platform.admin"], externo=True) == ["platform.admin"]
    assert m.con_permiso(None, externo=False) == []
    lados = {x[0] for x in m.PIZARRA_INICIAL}
    assert lados == {"pedido", "plan"} and all(x[3] in ("anotado", "en_curso", "hecho") for x in m.PIZARRA_INICIAL)


# ── La API ────────────────────────────────────────────────────────────────────

class _Base:
    """Lo mínimo de la sesión para las rutas: get, add y commit, en memoria."""

    def __init__(self):
        self.filas = {}

    async def get(self, modelo, clave):
        return self.filas.get((modelo.__name__, clave))

    def add(self, obj):
        self.filas[(type(obj).__name__, getattr(obj, "user_id", None))] = obj

    async def commit(self):
        pass

    async def flush(self):
        pass


@pytest.fixture
def storage(monkeypatch, tmp_path):
    alm, _, _ = cc.modulos()
    a = alm.AlmacenLocal(tmp_path, hay_historial=True)
    monkeypatch.setattr(cc, "almacen", lambda: a)
    monkeypatch.setattr(cc, "hoy_uy", lambda ahora=None: FECHA)
    monkeypatch.setattr(mc, "_catalogo", _catalogo_async)
    from app.services import productos_ti

    monkeypatch.setattr(productos_ti, "catalogo_si_esta", lambda: _catalogo_con_subsecciones())
    mc.olvidar()
    a.guardar_json(alm.clave_dia(FECHA), _dia())
    a.guardar(alm.clave_banner(H1), b"\xff\xd8jpg")
    a.guardar(alm.clave_banner("c" * 40), b"\xff\xd8otro")
    yield a
    mc.olvidar()


async def _catalogo_async():
    return _catalogo()


def _catalogo_con_subsecciones():
    return _catalogo()


def _cliente(app, permisos, base, user_id=1, **extra):
    from app.core.database import get_db
    from app.core.deps import get_current_user

    usuario = SimpleNamespace(id=user_id, email="comercial@prueba.test", full_name="Comercial de prueba",
                              is_superuser=False, es_externo=False, es_comercial=True,
                              permissions=list(permisos), **extra)
    app.dependency_overrides[get_current_user] = lambda: usuario

    async def db():
        yield base

    app.dependency_overrides[get_db] = db
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba/api/v1")


def _correr_api(prueba):
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter
    from app.main import app

    antes = limiter.enabled
    limiter.enabled = False
    try:
        asyncio.run(prueba(app))
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_db, None)
        limiter.enabled = antes


def test_sin_el_permiso_no_se_entra(storage):
    async def prueba(app):
        async with _cliente(app, ["calendario.view"], _Base()) as c:
            for ruta in ("/mi-competencia", "/mi-competencia/opciones", f"/mi-competencia/banner/{H1}",
                         "/mi-competencia/perfiles"):
                assert (await c.get(ruta)).status_code == 403, ruta
            assert (await c.put("/mi-competencia/perfil", json={})).status_code == 403
            assert (await c.put("/mi-competencia/reaccion", json={"clave": "c1", "reaccion": "no"})).status_code == 403
    _correr_api(prueba)


def test_el_comercial_arma_su_perfil_y_ve_lo_suyo(storage, monkeypatch):
    async def sin_ia(*a, **kw):
        raise RuntimeError("sin IA en las pruebas")

    from app.services import debate_service
    monkeypatch.setattr(debate_service, "_ask_claude", sin_ia)
    base = _Base()

    async def prueba(app):
        async with _cliente(app, [mc.PERMISO], base) as c:
            # Sin perfil, ve todo lo del día.
            r = (await c.get("/mi-competencia")).json()
            assert r["fecha"] == FECHA and r["es_ejemplo"] is False and len(r["campanas"]) == 6
            # El ejemplo: las campañas de verdad con el perfil de ejemplo.
            e = (await c.get("/mi-competencia", params={"ejemplo": "true"})).json()
            assert e["es_ejemplo"] is True and e["nombre"].endswith("(ejemplo)") and e["perfil"]["secciones"] == ["Almacén", "Bebidas"]
            assert {t["clave"] for t in e["campanas"]} >= {"c1", "c2", "c6"}
            # Las opciones.
            o = (await c.get("/mi-competencia/opciones")).json()
            assert o["secciones"][0] == "Almacén" and "Bebidas > Bebidas con alcohol" in o["subsecciones"]
            assert len(o["cadenas"]) == 22
            # Sugerir sin IA: las palabras claras del texto.
            s = (await c.post("/mi-competencia/perfil/sugerir",
                              json={"quien_soy": "Soy comercial de vinos y cervezas, miro Ta-Ta y Disco"})).json()
            assert s == {"secciones": ["Bebidas"], "cadenas": ["Disco", "Ta-Ta"], "marcas": [], "con_ia": False}
            # Guarda su perfil: lo que no es de Tienda no entra.
            p = (await c.put("/mi-competencia/perfil", json={
                "quien_soy": "Comercial de bebidas", "secciones": ["Bebidas", "Carnes", "Bebidas"],
                "cadenas": ["Disco", "Ta-Ta", "Walmart"], "marcas": ["Coca-Cola"]})).json()
            assert p["secciones"] == ["Bebidas"] and p["cadenas"] == ["Disco", "Ta-Ta"] and p["marcas"] == ["Coca-Cola"]
            mc.olvidar()
            r = (await c.get("/mi-competencia")).json()
            assert [t["clave"] for t in r["campanas"]] == ["c1"]
            # Su planificación (sin IA): las secciones que nombra, dos semanas.
            pl = (await c.post("/mi-competencia/planificacion",
                               json={"texto": "La semana que viene 60% en carnes"})).json()
            assert pl["con_ia"] is False and pl["foco"][0]["seccion"] == "Frescos" and pl["foco"][0]["desde"] == FECHA
            # La corrige.
            f = (await c.put("/mi-competencia/foco", json={"foco": [
                {"seccion": "Almacén > Galletas", "desde": FECHA, "hasta": "2026-12-30", "detalle": "galletitas"}]})).json()
            assert f["foco"][0]["seccion"] == "Almacén > Galletas"
            r = (await c.get("/mi-competencia")).json()
            assert [t["clave"] for t in r["campanas"]] == ["c2", "c1"]   # el foco primero
            # «No me interesa» y deshacer.
            assert (await c.put("/mi-competencia/reaccion", json={"clave": "c2", "reaccion": "no"})).status_code == 200
            r = (await c.get("/mi-competencia")).json()
            assert [t["clave"] for t in r["campanas"]] == ["c1"] and r["ocultas"] == 1
            await c.put("/mi-competencia/reaccion", json={"clave": "c2", "reaccion": None})
            assert (await c.put("/mi-competencia/reaccion", json={"clave": "c2", "reaccion": "tal vez"})).status_code == 422
    _correr_api(prueba)


def test_el_banner_solo_si_es_del_dia(storage):
    async def prueba(app):
        async with _cliente(app, [mc.PERMISO], _Base()) as c:
            r = await c.get(f"/mi-competencia/banner/{H1}")
            assert r.status_code == 200 and r.content == b"\xff\xd8jpg" and "private" in r.headers["cache-control"]
            assert (await c.get(f"/mi-competencia/banner/{'c' * 40}")).status_code == 404   # guardado, pero no es de hoy
            assert (await c.get(f"/mi-competencia/banner/{H2}")).status_code == 404         # de hoy, pero no guardado
            assert (await c.get("/mi-competencia/banner/..%2Fsecreto")).status_code == 404
    _correr_api(prueba)


def test_la_planificacion_desde_un_archivo(storage):
    async def prueba(app):
        async with _cliente(app, [mc.PERMISO], _Base()) as c:
            r = await c.post("/mi-competencia/planificacion/archivo",
                             files={"archivo": ("plan.csv", "Semana;Acción\n22/12;Carnes 60%\n".encode(), "text/csv")})
            assert r.status_code == 200 and r.json()["texto"] == "Semana · Acción\n22/12 · Carnes 60%"
            r = await c.post("/mi-competencia/planificacion/archivo",
                             files={"archivo": ("plan.exe", b"MZ", "application/octet-stream")})
            assert r.status_code == 415
    _correr_api(prueba)


def test_las_secciones_del_dia_se_guardan_una_vez(storage):
    alm, _, _ = cc.modulos()
    assert asyncio.run(mc.clasificar_dia(FECHA)) == 6
    guardadas = storage.leer_json(alm.clave_dia(FECHA, "secciones"))
    assert guardadas["c1"]["secciones"] == ["Bebidas"] and guardadas["c4"]["secciones"] == [st.GENERAL]
    assert asyncio.run(mc.clasificar_dia("2026-12-01")) == 0   # sin corrida ese día


def test_una_palabra_rara_de_la_categoria_no_manda():
    # Ivan (15/12/2026): «temporada» está solo en dos vinos de Tienda; las velas de «Temporada Y
    # Festivos > Navidad» de El Dorado no son Bebidas.
    tienda = [("Vino Tinto Temporada 1 750 ml", "", "Bebidas > Bebidas con alcohol"),
              ("Vino Tinto Temporada 2 750 ml", "", "Bebidas > Bebidas con alcohol")]
    tienda += [(f"Vela navideña {i}", "", "Hogar y Tiempo Libre > Navidad") for i in range(25)]
    tienda += [(f"Adorno navideño {i}", "", "Hogar y Tiempo Libre > Navidad") for i in range(25)]
    clasificador = st.Clasificador(tienda)
    r = clasificador.clasificar("Vela en vaso 5 cm", categoria="Temporada Y Festivos > Navidad > Acc Navidad")
    assert r.seccion == "Hogar y Tiempo Libre"
    assert clasificador.puntajes("", categoria="Temporada Y Festivos") == {}


def test_la_campana_de_adornos_de_el_dorado_no_es_de_bebidas():
    # Ivan (15/12/2026), «¿por qué tenemos esa promo acá, cuando la descripción del perfil es esta?»: los
    # adornos navideños de El Dorado le salían al comercial de Almacén y Bebidas por «Seguís Bebidas» y por
    # su plan de espumantes y sidras. «temporada» está en dos vinos; «navidad», en muchos productos de Tienda.
    tienda = [("Vino PROTAGONISTA Temporada 1 Episodio 1 Tinto 750 ml", "", "Bebidas > Bebidas con alcohol"),
              ("Vino PROTAGONISTA Temporada 1 Episodio 2 Barrica 750 ml", "", "Bebidas > Bebidas con alcohol")]
    tienda += [(f"Vino Rosado {m} 750 ml", "", "Bebidas > Bebidas con alcohol") for m in ("Garzón", "Pizzorno", "Bouza")]
    tienda += [(f"Champagne {m} Brut 750 ml", "", "Bebidas > Bebidas con alcohol") for m in ("Chandon", "Baron B")]
    tienda += [("Whisky Johnnie Walker Red 1 L", "", "Bebidas > Bebidas con alcohol")] * 3
    tienda += [("Vaso de vidrio 350 ml", "", "Hogar y Tiempo Libre > Bazar")] * 6
    tienda += [(f"Adorno de navidad {c}", "", "Hogar y Tiempo Libre > Navidad") for c in range(10)]
    tienda += [(f"Vela de navidad {c}", "", "Hogar y Tiempo Libre > Navidad") for c in range(5)]
    tienda += [(f"Árbol de navidad {c}", "", "Hogar y Tiempo Libre > Navidad") for c in range(5)]
    clasificador = st.Clasificador(tienda)
    navidad = "Temporada Y Festivos > Navidad > Acc Navidad"
    fila = {"clave": "ed-274", "cadena": "El Dorado", "promo": "40% en adornos, luces y árboles navideños",
            "posicion": "Banner de portada 3", "productos": [_p(n, "OTRAS MARCAS", categoria=navidad) for n in (
                "VELA PINO EN CAJA 7*17CM", "VELA NAVIDEÑA EN VASO 5.5*6.5CM DISPLAY", "Adorno Rosado Redondo 12.5cm",
                "Adorno Champagne Copa 11*14cm", "Adorno Rosado Estrella 12cm", "Árbol Navideño 17cm con base Dorado")]}
    sec = st.de_campana(fila, clasificador)
    assert sec["secciones"] == ["Hogar y Tiempo Libre"] and sec["subsecciones"] == ["Hogar y Tiempo Libre > Navidad"]
    v = mc.armar({"promos": [fila]}, {"ed-274": sec}, {}, set(), mc.ejemplo(HOY), _fuerza, HOY)
    assert v["campanas"] == [] and [c["clave"] for c in v["fuera_de_tu_filtro"]["campanas"]] == ["ed-274"]
    # El pack de whisky con vaso sigue siendo Bebidas.
    assert clasificador.clasificar("Whisky Johnnie Walker Red 1L + Vaso").seccion == "Bebidas"


def test_las_secciones_guardadas_con_otra_version_se_recalculan(storage, monkeypatch):
    # Las del 15/12 quedaron guardadas con el clasificador de antes: se vuelven a calcular solas, sin tocar
    # el Storage a mano. Sin catálogo, la guardada se queda (no se cambia por una peor).
    # Están guardadas TODAS las campañas del día (sin versión), como el 15/12: lo único que puede
    # disparar el recálculo es la versión, no una clave que falte.
    alm, _, _ = cc.modulos()
    vieja = {f["clave"]: {"secciones": ["Perfumería"], "subsecciones": [], "fuente": "productos"}
             for f in _dia()["promos"]}
    armados = []
    armar = st.clasificador_del_catalogo
    monkeypatch.setattr(st, "clasificador_del_catalogo", lambda cat: armados.append(1) or armar(cat))

    storage.guardar_json(alm.clave_dia(FECHA, "secciones"), vieja)
    assert asyncio.run(mc.clasificar_dia(FECHA)) == 6
    guardadas = storage.leer_json(alm.clave_dia(FECHA, "secciones"))
    assert guardadas["c1"]["secciones"] == ["Bebidas"] and guardadas["c4"]["secciones"] == [st.GENERAL]
    assert all(s["version"] == st.VERSION for s in guardadas.values())
    assert len(armados) == 1

    # Ya al día: la vez siguiente no se arma el clasificador ni se recalcula nada.
    assert asyncio.run(mc.clasificar_dia(FECHA)) == 6
    assert len(armados) == 1

    async def sin_catalogo():
        return None

    # Sin catálogo, la guardada se queda: ni en el Storage ni en lo que se muestra.
    storage.guardar_json(alm.clave_dia(FECHA, "secciones"), vieja)
    monkeypatch.setattr(mc, "_catalogo", sin_catalogo)
    mc.olvidar()
    asyncio.run(mc.clasificar_dia(FECHA))
    assert storage.leer_json(alm.clave_dia(FECHA, "secciones")) == vieja
    _f, dia, _l, _g, guardadas = mc._leer_todo(FECHA)
    assert asyncio.run(mc.secciones_del_dia(FECHA, dia, guardadas))["c1"]["secciones"] == ["Perfumería"]


def test_la_corrida_le_pone_la_seccion_a_cada_campana(monkeypatch):
    llamadas = []

    async def proceso(fecha, intento=1):
        return {"fecha": fecha, "estado": "terminada"}

    async def clasificar(fecha):
        llamadas.append(fecha)
        return 1

    async def a_la_oficina(datos):
        pass

    monkeypatch.setattr(cc, "correr_proceso", proceso)
    monkeypatch.setattr(cc, "_a_la_oficina", a_la_oficina)
    monkeypatch.setattr(mc, "clasificar_dia", clasificar)
    assert asyncio.run(cc.correr(FECHA, "prueba"))["estado"] == "terminada"
    assert llamadas == [FECHA]


# ---------------------------------------------------------------------------
# Las acciones del comercial, con las del calendario (Ivan, 15/12/2026: «las acciones de los
# comerciales se deberían de poder relacionar directamente con las acciones de los calendarios»)
# ---------------------------------------------------------------------------

def test_un_foco_guarda_su_accion_del_calendario():
    from app.services import mi_competencia as mc_

    focos = mc_.limpiar_foco([
        {"seccion": "Bebidas", "desde": "2026-12-18", "hasta": "2026-12-31", "detalle": "Fiestas", "accion_id": "br-123"},
        {"seccion": "Bebidas", "desde": "2026-12-18", "hasta": "2026-12-31", "accion_id": "<script>"},
    ])
    assert focos[0]["accion_id"] == "br-123"
    assert "accion_id" not in focos[1]                 # un id raro no se guarda


def test_las_fechas_siguen_a_la_accion_del_calendario():
    from app.services import mi_competencia as mc_

    focos = [
        {"seccion": "Bebidas", "desde": "2026-12-18", "hasta": "2026-12-31", "detalle": "", "accion_id": "br-1"},
        {"seccion": "Almacén", "desde": "2026-12-01", "hasta": "2026-12-10", "detalle": "Lo mío"},
        {"seccion": "Carnes", "desde": "2026-12-01", "hasta": "2026-12-10", "detalle": "Asado", "accion_id": "br-borrada"},
    ]
    acciones = {"br-1": {"desde": "2026-12-20", "hasta": "2027-06-30", "nombre": "  MEGA   Fiestas "}}
    salida = mc_.alinear_con_calendario(focos, acciones)
    # Se movió en el calendario: el foco se mueve (hasta 120 días) y, sin detalle, toma el nombre.
    assert salida[0] == {"seccion": "Bebidas", "desde": "2026-12-20", "hasta": "2027-04-19", "detalle": "MEGA Fiestas",
                         "accion_id": "br-1"}
    assert salida[1] == focos[1]                        # sin acción del calendario, como estaba
    assert salida[2] == focos[2]                        # la acción ya no está: queda como estaba
