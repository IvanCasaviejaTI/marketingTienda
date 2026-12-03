"""Productos relacionados (Ivan, 03/12/2026, pedido de Santiago de pricing):
un producto de Tienda Inglesa con el mismo producto en las otras cadenas.

Primero el código que compara (sin base ni internet): el tamaño, la
variante, las palabras que distinguen al producto, el porcentaje, qué se
busca en las cadenas y cómo se sugiere con y sin Doña Tina. Los casos son
los de verdad del 03/12/2026 (la Coca-Cola de 2 L y las Bridge, SKU 34888).

Después la API con una base Postgres (TEST_DATABASE_URL; sin eso se
saltea): guardar una relación (con su código R-000123), relacionar una lista
entera, «Actualizar ahora» con su tope, revisar fotos, borrar, los permisos
y el chequeo diario del precio de Tienda. Las cadenas y la IA se reemplazan:
nada sale a internet.
"""
import asyncio
import io
import json
import os
import uuid
from collections import Counter
from datetime import datetime, timezone

import pytest

from app.services import productos_ti as ti
from app.services import relacionados as r

FOTO = "https://prod-resize.tiendainglesa.com.uy/images/large"
FEED = (
    "id;title;price;sale_price;image_link;gtin;brand\r\n"
    f'306915;"COCA-COLA Original Retornable 2 L";"UYU 142";;"{FOTO}/P306915-1.jpg?1";7730197001377;"Coca-Cola"\r\n'
    f'453094;"COCA-COLA Zero Retornable 2 L";"UYU 141";;"{FOTO}/P453094-1.jpg?1";7730197002428;"Coca-Cola"\r\n'
    f'110364;"COCA-COLA Original 2.25 L";"UYU 197";"UYU 180";"{FOTO}/P110364-1.jpg?1";7730197112967;"Coca-Cola"\r\n'
    f'34888;"Galletas Obleas Bridge Rellenas de Chocolate EL TRIGAL 140 g";"UYU 138";;"{FOTO}/P034888-1.jpg?1";7730116460131;"El Trigal"\r\n'
    f'34899;"Galleta EL TRIGAL Salvaje Chica 140 g";"UYU 131";;"{FOTO}/P034899-1.jpg?1";7730116460117;"El Trigal"\r\n'
    f'620576;"Galletas EL TRIGAL Bañaditas Chocolate 90 g";"UYU 99";;;7730116551000;"El Trigal"\r\n'
)


# En cuántos productos del catálogo de verdad aparece cada palabra (medido el
# 03/12/2026 con el feed de 52.994 productos): en un catálogo de prueba de
# seis productos todas serían «raras».
FREC = Counter({
    "azucar": 359, "banaditas": 1, "bridge": 30, "chica": 74, "chocolate": 1270, "coca": 56, "cola": 77,
    "envase": 4, "galleta": 324, "galletas": 299, "incluye": 47, "oblea": 39, "obleas": 11, "original": 214,
    "refresco": 147, "rellenas": 81, "retornable": 25, "salvaje": 9, "trigal": 58, "zero": 80,
})


@pytest.fixture(autouse=True)
def frecuencias_de_verdad(monkeypatch):
    monkeypatch.setattr(r, "frecuencias", lambda cat: FREC)


def _catalogo(feed: str = FEED) -> ti.Catalogo:
    return ti.leer_catalogo(io.StringIO(feed, newline=""), datetime(2026, 12, 3, tzinfo=timezone.utc))


# ── El tamaño y la variante ──────────────────────────────────────────────────

def test_tamanos():
    assert r.tamanos("Coca Cola 2.25 l") == {"ml": 2250}
    assert r.tamanos("Refresco Coca Cola Retornable 2Lt .") == {"ml": 2000}
    assert r.tamanos("Galleta El Trigal Bridge Chocolate Oblea 140gr") == {"g": 140}
    assert r.tamanos("Galleta El Trigal Bridge Chocolate Oblea Pack X6") == {"pack": 6}
    assert r.tamanos("Cerveza 6 x 330 ml") == {"ml": 330, "pack": 6}
    assert r.tamanos('Televisor LG 50UT7300 50"') == {}


def test_mismo_tamano():
    assert r.mismo_tamano("COCA-COLA Original Retornable 2 L", "Coca Cola 2.25 l") is False
    assert r.mismo_tamano("Galletas Obleas Bridge 140 g", "Galleta Bridge Oblea 140gr") is True
    assert r.mismo_tamano("Galletas Obleas Bridge 140 g", "Galleta Bridge Oblea Pack X6") is False
    assert r.mismo_tamano("Galletas Obleas Bridge 140 g", "Obleas chocolate bridge EL TRIGAL") is None
    assert r.mismo_tamano("Agua 1 kg", "Agua 1000 g") is True


def test_variantes():
    assert r.variantes("COCA-COLA Original Retornable 2 L") == {"retornable"}
    assert r.variantes("Cola Coca No Retornable 2 L") == set()  # la común, no la retornable
    assert r.variantes("Coca Cola Zero Azúcar Retornable 2 L") == {"zero", "retornable"}
    assert r.variantes("COCA-COLA sin Azúcar 2.25 L") == {"zero"}


def test_el_color_es_variante():
    """El mate Stanley «Rosa» de Tienda y el «Limestone» de Disco tienen el
    mismo código de barras y son otro producto (piloto del 03/12/2026)."""
    assert r.mismo_color("Mate STANLEY Rosa 236 ml", "Mate acero inoxidable Limestone STANLEY") is False
    assert r.mismo_color("Termo STANLEY Classic Color Verde 940 ml", "Termo Stanley Classic con Asa Green 940 ml") is True
    assert r.mismo_color("Termo STANLEY Classic Verde 940 ml", "Termo STANLEY Classic 940 ml") is None  # lo decide la foto
    # La marca no es un color.
    assert r.mismo_color("Grappamiel con Café ROSA NEGRA 750 ml", "Licor café 750 cc Blanco",
                         ("Rosa Negra", None)) is None
    assert r.mismo_color("Plancha BLACK+DECKER Blanca", "Plancha Black and Decker",
                         ("Black+Decker", None)) is None

    ti = {"nombre": "Mate STANLEY Rosa 236 ml", "marca": "Stanley", "barcode": "7898400000002", "precio": 1690}
    disco = {"tienda": "Disco", "nombre": "Mate acero inoxidable Limestone STANLEY 236 ml", "marca": "Stanley",
             "barcode": "7898400000002", "precio": 1690}
    p = r.puntaje(ti, disco)
    assert p["detalle"]["codigo"] is True and p["detalle"]["color"] is False
    assert p["total"] <= r.TOPE_SI_VARIANTE_DISTINTA


def test_distintivas_y_faltan():
    cat = _catalogo()
    frec = r.frecuencias(cat)
    bridge = cat.por_sku["34888"]
    assert r.distintivas(bridge.nombre, bridge.marca, frec) == ["obleas", "bridge"]
    coca = cat.por_sku["306915"]
    assert r.distintivas(coca.nombre, coca.marca, frec) == ["retornable"]
    assert r.faltan_en(["bridge", "obleas"], "Galleta El Trigal Bridge Chocolate Oblea 140gr") == []  # «oblea» vale
    assert r.faltan_en(["bridge", "obleas"], "Obleas Salvaje El Trigal 140 G") == ["bridge"]


# ── El porcentaje ────────────────────────────────────────────────────────────

def _ti(cat, sku):
    d = r.ti_como_dict(cat.por_sku[sku])
    d["distintivas"] = r.distintivas(d["nombre"], d["marca"], r.frecuencias(cat))
    return d


def test_puntaje_coca_cola_retornable():
    cat = _catalogo()
    coca = _ti(cat, "306915")
    # Ta-Ta la trae buscando el código de barras de Tienda: es esa.
    tata = r.puntaje(coca, {"tienda": "Ta-Ta", "nombre": "Coca Cola Retornable 2 L - Incluye Envase",
                            "marca": "Coca-Cola", "barcode": "1000049915", "precio": 165, "por_codigo": True})
    assert tata["total"] >= 85 and tata["detalle"]["codigo"] is True
    # El Dorado le pone un código de balanza (7771): no cuenta, ni a favor ni en contra.
    dorado = r.puntaje(coca, {"tienda": "ElDorado", "nombre": "Refresco Coca Cola Retornable 2Lt .",
                              "marca": "COCA COLA", "barcode": "7771", "precio": 165})
    assert dorado["detalle"]["codigo"] is None and dorado["total"] >= 80
    # La Zero no es la Original, aunque todo lo demás coincida.
    zero = r.puntaje(coca, {"tienda": "ElDorado", "nombre": "Refresco Coca Cola Zero Retornable 2Lt",
                            "marca": "COCA COLA", "barcode": "7730197010942", "precio": 165})
    assert zero["total"] <= r.TOPE_SI_VARIANTE_DISTINTA
    # La de plástico de Ta-Ta («No Retornable») tampoco.
    plastico = r.puntaje(coca, {"tienda": "Ta-Ta", "nombre": "Cola Coca No Retornable 2 L", "marca": "Coca-Cola",
                                "precio": 120})
    assert plastico["total"] <= r.TOPE_SI_VARIANTE_DISTINTA
    # Ni la de 2,25 L de FarmaShop.
    farma = r.puntaje(coca, {"tienda": "FarmaShop", "nombre": "Coca Cola 2.25 l", "precio": 216})
    assert farma["total"] <= r.TOPE_SI_TAMANO_DISTINTO and farma["detalle"]["tamano"] is False


def test_puntaje_bridge_y_el_codigo_que_no_alcanza():
    cat = _catalogo()
    bridge = _ti(cat, "34888")
    dorado = r.puntaje(bridge, {"tienda": "ElDorado", "nombre": "Galleta El Trigal Bridge Chocolate Oblea 140gr",
                                "marca": "EL TRIGAL", "barcode": "7730116460131", "precio": 143})
    assert dorado["total"] >= 90
    salvaje = r.puntaje(bridge, {"tienda": "Ta-Ta", "nombre": "Obleas Salvaje El Trigal 140 G", "marca": "El Trigal",
                                 "precio": 123})
    assert salvaje["total"] <= r.TOPE_SI_FALTA_PALABRA and salvaje["detalle"]["faltan"] == ["bridge"]
    # El mismo código de barras con otro tamaño: un código genérico no alcanza.
    generico = r.puntaje(bridge, {"tienda": "ElDorado", "nombre": "Galleta El Trigal Bridge Pack X6",
                                  "marca": "EL TRIGAL", "barcode": "7730116460131", "precio": 779})
    assert generico["detalle"]["codigo"] is True and generico["total"] <= r.TOPE_SI_TAMANO_DISTINTO
    # El código propio de Ta-Ta no se compara.
    assert r._codigo_comparable({"tienda": "Ta-Ta", "barcode": "7730116460131"}) is None


def test_consultas():
    cat = _catalogo()
    frec = r.frecuencias(cat)
    bridge = cat.por_sku["34888"]
    consultas = r.consultas_para(bridge.nombre, bridge.marca, frec)
    assert "el trigal bridge" in consultas
    assert all(c.startswith("el trigal") or c.startswith("galletas") for c in consultas)
    coca = cat.por_sku["306915"]
    assert r.consultas_para(coca.nombre, coca.marca, frec)[0] == "coca cola retornable"
    # Un electrodoméstico se busca por su modelo.
    assert r.consultas_para("Televisor LG Smart 50UT7300PSA UHD", "LG") == ["50UT7300PSA", "LG 50UT7300PSA"]


def test_agrupar_sigue_la_sucursal_del_precio_mas_comun_y_gdu_por_su_numero():
    filas = [
        ("bridge", {"tienda": "Disco", "nombre": "Obleas bridge", "sku": "744131", "precio": 150, "sucursal_id": "1"}),
        ("bridge", {"tienda": "Disco", "nombre": "Obleas bridge", "sku": "744131", "precio": 143, "sucursal_id": "7"}),
        ("bridge", {"tienda": "Disco", "nombre": "Obleas bridge", "sku": "744131", "precio": 143, "sucursal_id": "3"}),
        ("bridge", {"tienda": "Ta-Ta", "nombre": "Galletas Bridge", "sku": "751", "precio": 115, "sucursal_id": "2"}),
    ]
    grupos = r.agrupar(filas)
    disco = grupos[("Disco", "744131")]
    assert disco["precio"] == 143 and disco["sucursal_id"] == "3" and disco["sucursales"] == 3
    assert disco["termino"] == "744131"  # el chequeo diario lo pide directo por su número
    assert grupos[("Ta-Ta", "751")]["termino"] == "bridge"


# ── Buscar gemelos (cadenas e IA de mentira) ─────────────────────────────────

TATA_COCA = {"tienda": "Ta-Ta", "nombre": "Coca Cola Retornable 2 L - Incluye Envase", "precio": 165,
             "precio_lista": None, "sku": "6087", "barcode": "1000049915", "marca": "Coca-Cola", "moneda": "UYU",
             "url": "https://www.tata.com.uy/coca-cola-retornable-2-l-incluye-envase-1000049915-6087/p",
             "sucursal_id": "1", "sucursal_nombre": "Centro", "tienda_real": None}
TATA_ZERO = {**TATA_COCA, "nombre": "Coca Cola Zero Azúcar Retornable 2 L - Incluye Envase", "sku": "6086",
             "url": "https://www.tata.com.uy/coca-cola-zero-6086/p"}
DORADO_COCA = {"tienda": "ElDorado", "nombre": "Refresco Coca Cola Retornable 2Lt .", "precio": 165,
               "precio_lista": 170, "sku": "27540", "barcode": "7771", "marca": "COCA COLA", "moneda": "UYU",
               "url": "https://www.eldorado.com.uy/refresco-coca-cola-retornable-2lt/p", "sucursal_id": "5",
               "sucursal_nombre": "Punta", "tienda_real": None}


def _buscador(por_termino: dict, lento: set = frozenset(), llamadas: list | None = None):
    async def buscar(termino, cadena):
        if llamadas is not None:
            llamadas.append((termino, cadena))
        if cadena in lento:
            await asyncio.sleep(5)
        return [dict(x) for x in por_termino.get((termino, cadena), [])]
    return buscar


@pytest.fixture
def sin_internet(monkeypatch):
    """Las fotos y Doña Tina, de mentira."""
    preguntas = []

    async def foto(url, sku=None, nombre=None):
        return f"https://fotos.prueba/{sku}.jpg"

    async def miniatura(url, agente=None):
        return b"jpeg" if url else None

    monkeypatch.setattr(r, "foto_de_publicacion", foto)
    monkeypatch.setattr(r, "miniatura_de", miniatura)
    monkeypatch.setattr(r, "_cache_miniaturas", r.OrderedDict())
    return preguntas


def _doña_tina(monkeypatch, preguntas, respuesta):
    async def preguntar(bloques, max_tokens):
        preguntas.append(bloques)
        texto = respuesta(bloques) if callable(respuesta) else respuesta
        return texto, 1000, 200
    monkeypatch.setattr(r, "_preguntar_a_dona_tina", preguntar)


def _mira_como_doña_tina(bloques):
    """Dice que es el mismo todo lo que no es Zero; la foto de El Dorado es otra."""
    salida = []
    for t in (b["text"] for b in bloques if b["type"] == "text"):
        if t[:3].rstrip(". ").isdigit():
            n = int(t.split(".")[0])
            salida.append({"n": n, "mismo": "Zero" not in t,
                           "foto": "distinta" if "ElDorado" in t else "igual", "por_que": None})
    return json.dumps({"resultados": salida})


def test_gemelos_con_dona_tina(monkeypatch, sin_internet):
    cat = _catalogo()
    coca = cat.por_sku["306915"]
    buscar = _buscador({
        ("7730197001377", "Ta-Ta"): [TATA_COCA],
        ("coca cola retornable", "Ta-Ta"): [TATA_COCA, TATA_ZERO],
        ("coca cola retornable", "ElDorado"): [DORADO_COCA],
    })
    _doña_tina(monkeypatch, sin_internet, _mira_como_doña_tina)
    res = asyncio.run(r.buscar_gemelos(coca, ["Ta-Ta", "ElDorado", "GDU"], usar_ia=True, cat=cat, buscar=buscar))
    assert res["ia"] == "usada" and len(sin_internet) == 1
    sugeridos = {c["tienda"]: c for c in res["candidatos"] if c["sugerido"]}
    assert set(sugeridos) == {"Ta-Ta", "ElDorado"}
    assert sugeridos["Ta-Ta"]["sku"] == "6087" and sugeridos["Ta-Ta"]["como"] == "codigo"
    assert sugeridos["ElDorado"]["foto"] == "distinta" and sugeridos["ElDorado"]["imagen"]
    assert res["sin_encontrar"] == ["GDU"]
    zero = next(c for c in res["candidatos"] if c["sku"] == "6086")
    assert zero["ia"] is False and not zero["sugerido"]


def test_gemelos_sin_dona_tina_y_una_cadena_que_no_contesta(monkeypatch, sin_internet):
    cat = _catalogo()
    coca = cat.por_sku["306915"]
    buscar = _buscador({("coca cola retornable", "Ta-Ta"): [TATA_COCA, TATA_ZERO],
                        ("7730197001377", "Ta-Ta"): [TATA_COCA]}, lento={"FarmaShop"})
    _doña_tina(monkeypatch, sin_internet, "no se llama")
    res = asyncio.run(r.buscar_gemelos(coca, ["Ta-Ta", "FarmaShop"], usar_ia=False, cat=cat, buscar=buscar,
                                       tope_segundos=0.2))
    assert res["ia"] == "sin_permiso" and sin_internet == []
    assert res["sin_tiempo"] == ["FarmaShop"]
    sugeridos = [c for c in res["candidatos"] if c["sugerido"]]
    assert [c["sku"] for c in sugeridos] == ["6087"]  # el de más puntaje, y la Zero no



def test_una_cadena_caida_no_es_que_no_lo_tenga(monkeypatch, sin_internet):
    """Si la cadena da error (caída, bloqueo), va con las que no contestaron,
    no con las que «no lo tienen»."""
    from app.services.scraper.live_search import FallaDeCadena

    cat = _catalogo()
    coca = cat.por_sku["306915"]

    async def buscar(termino, cadena):
        if cadena == "GDU":
            raise FallaDeCadena("bloqueo", "403")
        return [TATA_COCA] if cadena == "Ta-Ta" else []

    _doña_tina(monkeypatch, sin_internet, "no se llama")
    res = asyncio.run(r.buscar_gemelos(coca, ["Ta-Ta", "GDU", "ElDorado"], usar_ia=False, cat=cat, buscar=buscar))
    assert res["sin_tiempo"] == ["GDU"]
    assert res["sin_encontrar"] == ["ElDorado"]

def test_un_codigo_generico_no_se_cree(monkeypatch, sin_internet):
    """Si buscando el código de barras una cadena trae dos productos
    distintos, el código ahí es genérico: ninguno queda «por código»."""
    cat = _catalogo()
    coca = cat.por_sku["306915"]
    buscar = _buscador({("7730197001377", "Ta-Ta"): [TATA_COCA, TATA_ZERO]})
    res = asyncio.run(r.buscar_gemelos(coca, ["Ta-Ta"], usar_ia=False, cat=cat, buscar=buscar))
    assert all(c["detalle"]["codigo"] is None for c in res["candidatos"])


def test_si_dona_tina_contesta_mal_queda_el_porcentaje(monkeypatch, sin_internet):
    cat = _catalogo()
    buscar = _buscador({("coca cola retornable", "Ta-Ta"): [TATA_COCA]})
    _doña_tina(monkeypatch, sin_internet, "esto no es JSON")
    res = asyncio.run(r.buscar_gemelos(cat.por_sku["306915"], ["Ta-Ta"], usar_ia=True, cat=cat, buscar=buscar))
    assert res["ia"] == "fallo"
    assert [c["sku"] for c in res["candidatos"] if c["sugerido"]] == ["6087"]


def test_incluir_el_de_la_competencia_aunque_la_busqueda_no_lo_traiga(sin_internet):
    cat = _catalogo()
    res = asyncio.run(r.buscar_gemelos(cat.por_sku["306915"], ["Ta-Ta"], usar_ia=False, cat=cat,
                                       buscar=_buscador({}), incluir={**DORADO_COCA, "termino": "coca cola"}))
    assert [c["tienda"] for c in res["candidatos"]] == ["ElDorado"]


# ── El de Tienda para uno de otra cadena ─────────────────────────────────────

def test_opciones_ti_y_eleccion_sin_ia():
    cat = _catalogo()
    dorado_bridge = {"tienda": "ElDorado", "nombre": "Galleta El Trigal Bridge Chocolate Oblea 140gr",
                     "marca": "EL TRIGAL", "barcode": "7730116460131", "precio": 143}
    opciones = r.opciones_ti(cat, dorado_bridge)
    assert opciones[0][0].sku == "34888"
    assert r._seguro_sin_ia(opciones)  # mismo código, tamaño y marca
    assert r.elegir_ti_sin_ia(opciones).sku == "34888"
    # La Salvaje (otra galleta de la marca, mismo tamaño) queda atrás: la
    # tiene que descartar Doña Tina, o la persona.
    salvaje = next(pt for p, pt in opciones if p.sku == "34899")
    assert salvaje["total"] < opciones[0][1]["total"] - 8


def test_elegir_ti_con_dona_tina(monkeypatch, sin_internet):
    cat = _catalogo()
    _doña_tina(monkeypatch, sin_internet, '{"elegidos": {"1": 1, "2": null}}')
    p1 = {"tienda": "Ta-Ta", "nombre": "Coca Cola Retornable 2 L", "precio": 165}
    p2 = {"tienda": "Ta-Ta", "nombre": "Algo que no está", "precio": 10}
    skus, usage = asyncio.run(r.elegir_ti_con_dona_tina(
        [p1, p2], [[cat.por_sku["306915"], cat.por_sku["453094"]], [cat.por_sku["34888"]]],
    ))
    assert skus == ["306915", None] and usage[0]["input_tokens"] == 1000


# ── La API, con una base de verdad ───────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    import httpx
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.notificacion import Notificacion
    from app.models.relacion import Relacion
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from app.models.watchlist_share import WatchlistShare
    from app.services import watchlist_service
    from app.services.scraper.adapters import ProductRecord

API = "/api/v1"


class Datos:
    pass


class Cliente:
    def __init__(self, http, usuario):
        self.http = http
        self.headers = {"Authorization": f"Bearer {create_access_token(usuario.id)}"}

    async def get(self, ruta, **kw):
        return await self.http.get(API + ruta, headers=self.headers, **kw)

    async def post(self, ruta, **kw):
        return await self.http.post(API + ruta, headers=self.headers, **kw)

    async def delete(self, ruta, **kw):
        return await self.http.delete(API + ruta, headers=self.headers, **kw)


async def _sembrar(s) -> Datos:
    d = Datos()
    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(timezone.utc)
    clave = hash_password("Clave-de-prueba-1")

    def persona(nombre, permisos):
        u = User(email=f"{nombre}.{sufijo}@prueba-relacionados.test", full_name=nombre, hashed_password=clave,
                 permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                 must_change_password=False, password_changed_at=ahora)
        s.add(u)
        return u

    d.santi = persona("santiago", ["precios.listas", "precios.search", "ai.dona_tina"])
    d.sin_ia = persona("sinia", ["precios.listas"])
    d.sin_listas = persona("sinlistas", ["precios.search", "ai.dona_tina"])
    await s.flush()
    # Una lista de monitoreo de Santiago con productos de otras cadenas.
    d.monitoreo = Watchlist(user_id=d.santi.id, nombre="Gaseosas", fecha_inicio=ahora.date())
    s.add(d.monitoreo)
    await s.flush()
    for p in (TATA_COCA, DORADO_COCA, {**TATA_COCA, "nombre": "Galletas Bridge Oblea El Trigal 140 G",
                                        "sku": "999", "barcode": None, "precio": 140,
                                        "url": "https://www.tata.com.uy/bridge-999/p"}):
        s.add(WatchlistItem(watchlist_id=d.monitoreo.id, tienda=p["tienda"], sku=p["sku"], nombre=p["nombre"],
                            termino_busqueda="coca cola", url=p["url"], precio_actual=p["precio"], moneda="UYU",
                            sucursal_id=p["sucursal_id"], barcode=p["barcode"]))
    await s.flush()
    return d


def correr(prueba):
    asyncio.run(_correr(prueba))


async def _correr(prueba):
    engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    conn = await engine.connect()
    trans = await conn.begin()
    Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")

    async def get_db_de_prueba():
        async with Sesion() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    app.dependency_overrides[get_db] = get_db_de_prueba
    limite_antes = limiter.enabled
    limiter.enabled = False
    catalogo_antes = ti._catalogo
    ti._catalogo = _catalogo()
    ti._catalogo.cargado_en = ti._reloj()
    try:
        async with Sesion() as s:
            d = await _sembrar(s)
            await s.commit()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            d.http = http
            d.Sesion = Sesion
            await prueba(d)
    finally:
        ti._catalogo = catalogo_antes
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


@pytest.fixture
def cadenas_de_mentira(monkeypatch, sin_internet):
    llamadas = []
    monkeypatch.setattr(r, "buscar_en_una", _buscador({
        ("7730197001377", "Ta-Ta"): [TATA_COCA],
        ("coca cola retornable", "Ta-Ta"): [TATA_COCA, TATA_ZERO],
        ("coca cola retornable", "ElDorado"): [DORADO_COCA],
    }, llamadas=llamadas))
    _doña_tina(monkeypatch, sin_internet, _mira_como_doña_tina)
    return llamadas


@con_base
def test_buscar_y_guardar_una_relacion(cadenas_de_mentira, sin_internet):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        res = await santi.post("/relacionados/gemelos", json={"ti_sku": "306915", "cadenas": ["Ta-Ta", "ElDorado"]})
        assert res.status_code == 200, res.text
        datos = res.json()
        assert datos["ti"]["sku"] == "306915" and datos["ia"] == "usada"
        elegidos = [c for c in datos["candidatos"] if c["sugerido"]]
        assert {c["tienda"] for c in elegidos} == {"Ta-Ta", "ElDorado"}

        res = await santi.post("/relacionados", json={"ti_sku": "306915", "nueva_lista": "Productos relacionados",
                                                      "productos": elegidos})
        assert res.status_code == 201, res.text
        guardado = res.json()
        codigo = guardado["relacion"]["codigo"]
        assert codigo == f"R-{guardado['relacion']['id']:06d}"
        assert len(guardado["items"]) == 2 and all(it["relacion_id"] for it in guardado["items"])
        dorado = next(it for it in guardado["items"] if it["tienda"] == "ElDorado")
        assert dorado["precio_lista"] == 170 and dorado["coincidencia"] >= 80

        # Guardarlo de nuevo no duplica nada.
        res = await santi.post("/relacionados", json={"ti_sku": "306915", "watchlist_id": guardado["watchlist_id"],
                                                      "productos": elegidos})
        assert res.status_code == 201 and res.json()["relacion"]["codigo"] == codigo
        assert len(res.json()["items"]) == 2

        listas = (await santi.get("/watchlist")).json()
        relacionada = next(l for l in listas if l["id"] == guardado["watchlist_id"])
        assert relacionada["tipo"] == "relacionada"
        assert [x["codigo"] for x in relacionada["relaciones"]] == [codigo]
        assert relacionada["relaciones"][0]["ti_precio"] == 142
        assert next(l for l in listas if l["id"] == d.monitoreo.id)["tipo"] == "monitoreo"

        async with d.Sesion() as s:
            historial = (await s.execute(
                select(func.count()).select_from(WatchlistPrecioHistorial)
                .join(WatchlistItem, WatchlistItem.id == WatchlistPrecioHistorial.watchlist_item_id)
                .where(WatchlistItem.watchlist_id == guardado["watchlist_id"])
            )).scalar()
        assert historial == 2  # el precio del día en que se relacionó
    correr(prueba)


@con_base
def test_sin_doña_tina_no_se_le_pregunta(cadenas_de_mentira, sin_internet):
    async def prueba(d):
        res = await Cliente(d.http, d.sin_ia).post("/relacionados/gemelos", json={"ti_sku": "306915",
                                                                                  "cadenas": ["Ta-Ta"]})
        assert res.status_code == 200 and res.json()["ia"] == "sin_permiso"
        assert sin_internet == []
        res = await Cliente(d.http, d.sin_ia).post("/relacionados/1/fotos")
        assert res.status_code == 403
    correr(prueba)


@con_base
def test_permisos_y_links(cadenas_de_mentira):
    async def prueba(d):
        res = await Cliente(d.http, d.sin_listas).post("/relacionados/gemelos", json={"ti_sku": "306915"})
        assert res.status_code == 403
        santi = Cliente(d.http, d.santi)
        malo = {**TATA_COCA, "url": "javascript:alert(1)"}
        res = await santi.post("/relacionados", json={"ti_sku": "306915", "nueva_lista": "X", "productos": [malo]})
        assert res.status_code == 422
        res = await santi.post("/relacionados/gemelos", json={"ti_sku": "no-existe"})
        assert res.status_code == 404
        # La lista de otro no se toca.
        res = await Cliente(d.http, d.sin_ia).post("/relacionados", json={
            "ti_sku": "306915", "watchlist_id": d.monitoreo.id, "productos": [TATA_COCA]})
        assert res.status_code == 404
    correr(prueba)


@con_base
def test_el_de_tienda_para_uno_de_otra_cadena(sin_internet, monkeypatch):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        # Mismo código, tamaño y marca: sin preguntarle a nadie.
        res = await santi.post("/relacionados/ti-para", json={"producto": {
            "tienda": "ElDorado", "nombre": "Galleta El Trigal Bridge Chocolate Oblea 140gr", "marca": "EL TRIGAL",
            "barcode": "7730116460131", "precio": 143, "url": "https://www.eldorado.com.uy/bridge/p"}})
        assert res.status_code == 200, res.text
        assert res.json()["elegido"]["sku"] == "34888" and res.json()["como"] == "codigo"
        assert sin_internet == []
        # Sin código: elige Doña Tina.
        _doña_tina(monkeypatch, sin_internet, '{"elegidos": {"1": 1}}')
        res = await santi.post("/relacionados/ti-para", json={"producto": DORADO_COCA})
        assert res.json()["ia"] == "usada" and res.json()["elegido"]["sku"] == res.json()["opciones"][0]["sku"]
        res = await santi.get("/relacionados/ti-buscar", params={"q": "bridge"})
        assert [p["sku"] for p in res.json()["items"]] == ["34888"]
    correr(prueba)


@con_base
def test_relacionar_la_lista_entera(sin_internet, monkeypatch):
    def respuesta(bloques):
        texto = bloques[0]["text"]
        # Producto 1 y 2 (las Coca-Cola): la opción 1; el 3 (Bridge): la opción 1.
        numeros = [ln.split(":")[0].split()[-1] for ln in texto.splitlines() if ln.startswith("Producto ")]
        return json.dumps({"elegidos": {n: 1 for n in numeros}})

    _doña_tina(monkeypatch, sin_internet, respuesta)

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        res = await santi.post(f"/relacionados/lista/{d.monitoreo.id}")
        assert res.status_code == 200, res.text
        datos = res.json()
        assert datos["relacionados"] == 3 and datos["cantidad_sin_par"] == 0
        lista = (await santi.get(f"/watchlist/{d.monitoreo.id}")).json()
        assert lista["tipo"] == "relacionada"
        skus = {x["ti_sku"] for x in lista["relaciones"]}
        assert "34888" in skus and len(lista["relaciones"]) == len(datos["relaciones"])
        assert all(it["relacion_id"] for it in lista["items"])
        # Una segunda vez no hay nada suelto: no se le pregunta a Doña Tina.
        antes = len(sin_internet)
        res = await santi.post(f"/relacionados/lista/{d.monitoreo.id}")
        assert res.json()["relacionados"] == 0 and len(sin_internet) == antes
        # Otro no puede relacionar la lista de Santiago.
        assert (await Cliente(d.http, d.sin_ia).post(f"/relacionados/lista/{d.monitoreo.id}")).status_code == 404
    correr(prueba)


@con_base
def test_actualizar_ahora_con_tope_fotos_compartir_y_borrar(cadenas_de_mentira, sin_internet, monkeypatch):
    chequeos = []

    async def chequear(item):
        chequeos.append(item.id)
        return ProductRecord(tienda=item.tienda, url=item.url, nombre=item.nombre, precio=item.precio_actual - 10,
                             precio_lista=item.precio_actual, sku=item.sku, sucursal_id=item.sucursal_id)

    monkeypatch.setattr(watchlist_service, "chequear_item", chequear)

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        guardado = (await santi.post("/relacionados", json={
            "ti_sku": "306915", "nueva_lista": "Relacionados", "productos": [TATA_COCA, DORADO_COCA]})).json()
        rid = guardado["relacion"]["id"]

        res = await santi.post(f"/relacionados/{rid}/actualizar")
        assert res.status_code == 200, res.text
        datos = res.json()
        assert datos["al_dia"] is False and len(chequeos) == 2
        tata = next(it for it in datos["items"] if it["tienda"] == "Ta-Ta")
        assert tata["precio_actual"] == 155 and tata["precio_lista"] == 165
        assert tata["antes"]["precio"] == 165  # de cuánto a cuánto
        async with d.Sesion() as s:
            avisos = (await s.execute(select(func.count()).select_from(Notificacion)
                                      .where(Notificacion.user_id == d.santi.id))).scalar()
        assert avisos == 2

        # Con tope: recién chequeados, no se vuelve a buscar.
        res = await santi.post(f"/relacionados/{rid}/actualizar")
        assert res.json()["al_dia"] is True and len(chequeos) == 2

        # Las fotos: Doña Tina marca la que es otra.
        _doña_tina(monkeypatch, sin_internet, '{"resultados": [{"n": 1, "mismo": true, "foto": "distinta", '
                                              '"por_que": "envase viejo"}, {"n": 2, "mismo": true, "foto": "igual"}]}')
        res = await santi.post(f"/relacionados/{rid}/fotos")
        assert res.status_code == 200, res.text
        fotos = {it["tienda"]: it["foto_distinta"] for it in res.json()["items"]}
        assert fotos == {"Ta-Ta": True, "ElDorado": False}

        # Compartida: el colaborador la ve y la actualiza, pero no la borra ni revisa fotos.
        async with d.Sesion() as s:
            s.add(WatchlistShare(watchlist_id=guardado["watchlist_id"], user_id=d.sin_ia.id))
            await s.commit()
        colaborador = Cliente(d.http, d.sin_ia)
        assert (await colaborador.post(f"/relacionados/{rid}/actualizar")).status_code == 200
        assert (await colaborador.delete(f"/relacionados/{rid}")).status_code == 404

        assert (await santi.delete(f"/relacionados/{rid}")).status_code == 204
        async with d.Sesion() as s:
            assert (await s.get(Relacion, rid)) is None
            quedan = (await s.execute(select(func.count()).select_from(WatchlistItem)
                                      .where(WatchlistItem.watchlist_id == guardado["watchlist_id"]))).scalar()
        assert quedan == 0
    correr(prueba)


@con_base
def test_la_foto_de_otra_cadena_pasa_achicada(sin_internet):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        res = await santi.get("/relacionados/foto", params={"url": "https://fotos.prueba/1.jpg"})
        assert res.status_code == 200 and res.headers["content-type"] == "image/jpeg" and res.content == b"jpeg"
        assert (await santi.get("/relacionados/foto", params={"url": "javascript:alert(1)//x"})).status_code == 400
        assert (await Cliente(d.http, d.sin_listas).get(
            "/relacionados/foto", params={"url": "https://fotos.prueba/1.jpg"})).status_code == 403
    correr(prueba)


def test_miniatura_de_verdad():
    """Pillow: una foto cualquiera sale JPEG de LADO_MINIATURA; lo que no es
    una imagen, no sale."""
    from PIL import Image

    original = io.BytesIO()
    Image.new("RGBA", (1200, 600), (200, 30, 30, 255)).save(original, format="PNG")
    jpeg = r._miniatura(original.getvalue())
    assert jpeg[:3] == b"\xff\xd8\xff"
    assert Image.open(io.BytesIO(jpeg)).size == (r.LADO_MINIATURA, r.LADO_MINIATURA // 2)
    assert r._miniatura(b"<html>no soy una foto</html>") is None


@con_base
def test_el_chequeo_diario_pone_al_dia_el_precio_de_tienda(cadenas_de_mentira):
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        guardado = (await santi.post("/relacionados", json={
            "ti_sku": "306915", "nueva_lista": "Relacionados", "productos": [TATA_COCA]})).json()
        # Mañana el feed trae otro precio.
        ti._catalogo = _catalogo(FEED.replace('"UYU 142";;', '"UYU 150";"UYU 129";'))
        ti._catalogo.cargado_en = ti._reloj()
        async with d.Sesion() as s:
            assert await r.poner_al_dia_ti(s) >= 1
            rel = await s.get(Relacion, guardado["relacion"]["id"])
            assert (rel.ti_precio, rel.ti_oferta) == (150, 129) and rel.ultimo_chequeo is not None
    correr(prueba)


def test_cuanto_esperar_despues_de_un_429():
    assert r._espera_429("3") == 3
    assert r._espera_429("120") == 8
    assert r._espera_429("0") == 1
    assert r._espera_429(None) == 5
    assert r._espera_429("Wed, 21 Oct 2026 07:28:00 GMT") == 5


def test_si_cambian_los_octogonos_la_foto_es_otra(monkeypatch, sin_internet):
    """Doña Tina dice «igual» pero cuenta octógonos distintos: una de las dos
    fotos es vieja (la de Tienda, sin el rotulado)."""
    respuesta = json.dumps({"octogonos_tienda": 0, "resultados": [
        {"n": 1, "mismo": True, "foto": "igual", "octogonos": 2},
        {"n": 2, "mismo": True, "foto": "igual", "octogonos": 0},
        {"n": 3, "mismo": True, "foto": "igual", "octogonos": 3},
    ]})
    _doña_tina(monkeypatch, sin_internet, respuesta)
    ti = {"nombre": "Bridge 140 g", "marca": "El Trigal", "precio": 138}
    candidatos = [{"tienda": t, "nombre": "Bridge 140 g", "precio": 143} for t in ("Disco", "ElDorado", "Ta-Ta")]
    veredictos, _ = asyncio.run(r.mirar_con_dona_tina(ti, b"ti", candidatos, [b"gdu", b"ed", None]))
    assert veredictos[0]["foto"] == "distinta" and "octógonos" in veredictos[0]["por_que"]
    assert veredictos[1]["foto"] == "igual"
    assert veredictos[2]["foto"] == "igual"  # sin foto, lo que contó no vale


def test_las_dos_fotos_van_en_una():
    from PIL import Image

    def jpeg(ancho, alto, color):
        salida = io.BytesIO()
        Image.new("RGB", (ancho, alto), color).save(salida, format="JPEG")
        return salida.getvalue()

    junta = r._lado_a_lado(jpeg(384, 256, "red"), jpeg(200, 384, "blue"))
    img = Image.open(io.BytesIO(junta))
    assert img.size == (384 + 8 + 200, 384)
    assert img.getpixel((10, 192))[0] > 200 and img.getpixel((500, 192))[2] > 200
    assert r._lado_a_lado(b"no es foto", jpeg(10, 10, "red")) is None
