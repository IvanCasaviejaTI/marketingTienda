"""«Buscar gemelos» sin tirar el servidor (09/12/2026).

Ese día el botón tiró dos veces el servidor de Render (512 MB y 0,1 de CPU):
una vez sin memoria y otra sin contestar /health a tiempo. Estas pruebas
cuidan lo que lo arregló, sin internet:

- nunca hay más de BUSQUEDAS_A_LA_VEZ búsquedas de una cadena a la vez, y la
  búsqueda liviana usa pocos hilos adentro de cada cadena;
- GDU, en la liviana, junta enseguida las sucursales de un producto en un
  registro, y los gemelos salen iguales que con todas las sucursales;
- las fotos se bajan de a FOTOS_A_LA_VEZ y se abren ya chicas;
- un solo contexto TLS para todo el proceso (requests y httpx);
- la memoria se devuelve al terminar.
"""
import asyncio
import io
import ssl
import threading
import time
from datetime import datetime, timezone

import pytest
import requests

from app.core import contexto_tls, memoria
from app.services import productos_ti as ti
from app.services import relacionados as r
from app.services.scraper import gdu_rest as gdu
from app.services.scraper import live_search as ls
from app.services.scraper import tata_graphql as tata
from app.services.scraper.adapters import ProductRecord


class Contador:
    """Cuántos hay adentro a la vez, como mucho."""

    def __init__(self):
        self.ahora = 0
        self.maximo = 0
        self._lock = threading.Lock()

    def entra(self):
        with self._lock:
            self.ahora += 1
            self.maximo = max(self.maximo, self.ahora)

    def sale(self):
        with self._lock:
            self.ahora -= 1


# ── El tope de búsquedas a la vez ────────────────────────────────────────────

def test_nunca_hay_mas_de_n_busquedas_a_la_vez(monkeypatch):
    adentro = Contador()

    def cadena_lenta(term):
        adentro.entra()
        time.sleep(0.03)
        adentro.sale()
        return [ProductRecord(tienda="X", url="https://x.uy/p", nombre=term, precio=10)]

    cadenas = [f"C{i}" for i in range(10)]
    monkeypatch.setattr(ls, "_tareas_disponibles",
                        lambda term, cache_dir: {c: (cadena_lenta, (term,)) for c in cadenas})
    resultados = []

    def una_persona(n):
        if n == 0:  # Buscar precios, con el stream
            resultados.append(len(list(ls.buscar_todas_streaming(f"t{n}", cadenas=cadenas))))
        else:       # gemelos y los demás, de a una cadena o todas juntas
            res, fallas = ls.buscar_todas_con_fallas(f"t{n}", cadenas=cadenas if n % 2 else cadenas[:1],
                                                     liviana=bool(n % 2))
            resultados.append(len(res) + len(fallas))

    hilos = [threading.Thread(target=una_persona, args=(n,)) for n in range(6)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert sorted(resultados) == [1, 1, 10, 10, 10, 10]
    assert 1 < adentro.maximo <= ls.BUSQUEDAS_A_LA_VEZ


def test_la_liviana_usa_pocos_hilos_adentro_de_cada_cadena(monkeypatch):
    adentro = Contador()

    def pedido(url):
        adentro.entra()
        time.sleep(0.02)
        adentro.sale()
        return {"data": {"search": {"products": {"edges": []}}}}

    monkeypatch.setattr(ls, "_tata_get", pedido)
    assert ls._con_turno(ls.buscar_tata, ("leche",), True) == []
    assert adentro.maximo <= ls.HILOS_LIVIANA
    assert not ls._es_liviana()  # el hilo queda como estaba
    adentro.maximo = 0
    ls._con_turno(ls.buscar_tata, ("leche",))
    assert adentro.maximo > ls.HILOS_LIVIANA  # Buscar precios, todas las sucursales a la vez
    assert len(tata.SUCURSALES) > ls.HILOS_LIVIANA


def test_la_liviana_va_aparte_en_el_cache(monkeypatch):
    llamadas = []

    def cadena(term):
        llamadas.append(ls._es_liviana())
        return []

    monkeypatch.setattr(ls, "_tareas_disponibles", lambda term, cache_dir: {"GDU": (cadena, (term,))})
    ls._cache.clear()
    ls.buscar_todas_cached_con_fallas("leche", cadenas=["GDU"], liviana=True)
    ls.buscar_todas_cached_con_fallas("leche", cadenas=["GDU"])
    ls.buscar_todas_cached_con_fallas("leche", cadenas=["GDU"], liviana=True)
    assert llamadas == [True, False]  # la tercera, del caché de la liviana
    ls._cache.clear()


# ── GDU: un registro por producto ────────────────────────────────────────────

def _gdu(sku, tienda, sucursal, precio, nombre="Detergente CIF Active 750 ml"):
    return ProductRecord(tienda=tienda, url=f"https://www.{tienda.lower()}.com.uy/product/p/{sku}", nombre=nombre,
                         precio=precio, sku=sku, sucursal_id=sucursal, sucursal_nombre=f"Sucursal {sucursal}")


# Uno que está en la de referencia (101, con otro precio que las demás), uno
# que no (Devoto, solo en 3002 y 3003) y uno de Géant que empata en precio.
POR_SUCURSAL = [
    _gdu("1", "Disco", "102", 90), _gdu("1", "Disco", "101", 100), _gdu("1", "Disco", "103", 90),
    _gdu("1", "Devoto", "3003", 95), _gdu("1", "Devoto", "3002", 95), _gdu("1", "Devoto", "3004", 99),
    _gdu("2", "Geant", "1502", 50), _gdu("2", "Geant", "1503", 60),
]


def test_juntar_por_producto_se_queda_con_la_sucursal_de_referencia():
    juntos = {(x.tienda, x.sku): x for x in ls.juntar_por_producto(POR_SUCURSAL)}
    assert len(juntos) == 3
    disco = juntos[("Disco", "1")]
    assert (disco.sucursal_id, disco.precio, disco.sucursales) == ("101", 100, 3)
    devoto = juntos[("Devoto", "1")]  # no está en la 3001: el precio más repetido, la de número más bajo
    assert (devoto.sucursal_id, devoto.precio, devoto.sucursales) == ("3002", 95, 3)
    geant = juntos[("Geant", "2")]
    assert (geant.sucursal_id, geant.sucursales) == ("1502", 2)


def test_con_gdu_juntado_los_gemelos_salen_iguales():
    """Lo que ve la persona (precio, sucursal y en cuántas está) es lo mismo
    con las 72 sucursales que con un registro por producto."""
    def vista(registros):
        grupos = r.agrupar([("cif active", r._a_dict(x)) for x in registros])
        return {k: (v["precio"], v["sucursal_id"], v["sucursal_nombre"], v["url"], v["sucursales"])
                for k, v in grupos.items()}

    assert vista(ls.juntar_por_producto(POR_SUCURSAL)) == vista(POR_SUCURSAL)
    # Devoto no lo tiene en su sucursal de referencia: va sin precio, en la 3001.
    assert vista(POR_SUCURSAL)[("Devoto", "1")][:2] == (None, "3001")


def _gdu_falso(monkeypatch, cuantos: int):
    """GDU con `cuantos` productos que se llaman parecido, en tres sucursales
    de Disco. Devuelve los lotes de precios que se pidieron."""
    nombres = {str(i): f"Detergente CIF Active {i} ml" for i in range(1, cuantos + 1)}
    lotes = []

    class Respuesta:
        def __init__(self, datos):
            self._datos = datos

        def json(self):
            return self._datos

    def llamar(session, method, url, params=None, **kw):
        items = [{"id": pid, "description": {"name": n}, "barcodes": [], "dynamicFields": []} for pid, n in nombres.items()]
        return Respuesta({"totalPageCount": 1, "items": items if params and params.get("Name") == "cif" else []})

    def precios(session, ids):
        lotes.append(len(ids))
        return [{"priceListId": suc, "productId": pid, "price": {"currentPrice": 0, "normalPrice": 100 + int(pid)}}
                for pid in ids for suc in ("101", "102", "103")]

    monkeypatch.setattr(gdu, "_get_jwt", lambda cache_dir: "jwt")
    monkeypatch.setattr(gdu, "_build_session", lambda jwt: None)
    monkeypatch.setattr(gdu, "_load_branch_meta",
                        lambda: {s: {"nombre": f"Disco {s}", "cadena": "Disco"} for s in ("101", "102", "103")})
    monkeypatch.setattr(gdu, "_llamar", llamar)
    monkeypatch.setattr(gdu, "_get_prices_batch", precios)
    return lotes


def test_gdu_liviano_un_registro_por_producto_y_con_tope(monkeypatch):
    lotes = _gdu_falso(monkeypatch, 130)
    registros = ls._con_turno(ls.buscar_gdu, ("cif active",), True)
    assert len(registros) == ls.GDU_PRODUCTOS_LIVIANA  # los más parecidos, no los 130
    assert max(lotes) <= ls.GDU_LOTE_LIVIANO
    assert {(x.sucursal_id, x.sucursales) for x in registros} == {("101", 3)}
    # Buscar precios sigue con cada sucursal.
    lotes.clear()
    registros = ls._con_turno(ls.buscar_gdu, ("cif active",))
    assert len(registros) == 130 * 3 and max(lotes) == gdu._PRICE_BATCH


# ── Los gemelos, de a pocas búsquedas ────────────────────────────────────────

FEED = (
    "id;title;price;sale_price;image_link;gtin;brand\r\n"
    '306915;"COCA-COLA Original Retornable 2 L";"UYU 142";;"https://prod-resize.tiendainglesa.com.uy/images/large/'
    'P306915-1.jpg?1";7730197001377;"Coca-Cola"\r\n'
)


def test_gemelos_busca_con_la_liviana_y_parecidos_no(monkeypatch):
    """La de gemelos es la liviana sin cambiar cómo se llama a buscar_en_una
    (las pruebas y otros la reemplazan por una de dos argumentos)."""
    cat = ti.leer_catalogo(io.StringIO(FEED, newline=""), datetime(2026, 12, 9, tzinfo=timezone.utc))
    livianas = []

    def buscar_todas(term, cache_dir=None, cadenas=None, liviana=False):
        livianas.append(liviana)
        return {}, {}

    monkeypatch.setattr(ls, "buscar_todas_cached_con_fallas", buscar_todas)
    asyncio.run(r.buscar_gemelos(cat.por_sku["306915"], ["Ta-Ta", "GDU"], usar_ia=False, cat=cat))
    assert livianas and all(livianas)
    livianas.clear()
    asyncio.run(r.buscar_en_una("suprema de pollo", "GDU"))  # «Buscar parecido»: con cada sucursal
    assert livianas == [False]


def test_la_ficha_de_gdu_se_busca_y_se_usa(monkeypatch):
    """Hasta el 09/12/2026 la ficha de GDU no se usaba: se buscaba «Disco» en
    las cadenas, que dicen «GDU» (lo encontró el agente de «Buscar pares»)."""
    cat = ti.leer_catalogo(io.StringIO(FEED, newline=""), datetime(2026, 12, 9, tzinfo=timezone.utc))
    llamadas = []
    referencia = {"Disco": "101", "Devoto": "3001", "Geant": "1501"}

    def publicacion(tienda, sku):
        return {"tienda": tienda, "nombre": "Refresco COCA COLA Original Retornable 2 L", "precio": 140.0,
                "precio_lista": None, "sku": sku, "barcode": None, "marca": None, "moneda": "UYU",
                "url": f"https://www.{tienda.lower()}.com.uy/product/p/{sku}", "sucursal_id": referencia[tienda],
                "sucursal_nombre": None, "tienda_real": None}

    async def buscar(termino, cadena):
        llamadas.append((termino, cadena))
        if (termino, cadena) == ("936548", "GDU"):  # el número trae también los que lo tienen adentro
            return [publicacion(t, s) for t in referencia for s in ("936548", "1936548")]
        return []

    async def foto(url, sku=None, nombre=None):
        return None

    monkeypatch.setattr(r, "foto_de_publicacion", foto)
    ficha = [{"grupo": "GDU", "codigo": "936548", "como": "persona"}]
    res = asyncio.run(r.buscar_gemelos(cat.por_sku["306915"], ["Ta-Ta", "GDU"], usar_ia=False, cat=cat,
                                       buscar=buscar, ficha=ficha))
    assert llamadas[0] == ("936548", "GDU") and llamadas.count(("936548", "GDU")) == 1
    sugeridos = {c["tienda"]: c for c in res["candidatos"] if c["sugerido"]}
    assert set(sugeridos) == {"Disco", "Devoto", "Geant"}
    assert {(c["sku"], c["como"], c["ficha"]) for c in sugeridos.values()} == {("936548", "ficha", "persona")}
    assert not any(c["sku"] == "1936548" for c in res["candidatos"])


def test_gemelos_de_a_pocas_y_primero_el_codigo(monkeypatch):
    cat = ti.leer_catalogo(io.StringIO(FEED, newline=""), datetime(2026, 12, 9, tzinfo=timezone.utc))
    adentro = Contador()
    orden = []

    async def buscar(termino, cadena):
        orden.append((termino, cadena))
        adentro.entra()
        await asyncio.sleep(0.01)
        adentro.sale()
        return []

    cadenas = ["DIMM", "Ta-Ta", "Fama", "GDU", "ElDorado", "Stienda", "Mosca", "AMV"]
    res = asyncio.run(r.buscar_gemelos(cat.por_sku["306915"], cadenas, usar_ia=False, cat=cat, buscar=buscar))
    assert adentro.maximo <= ls.BUSQUEDAS_A_LA_VEZ
    por_codigo = [p for p in orden if p[0] == "7730197001377"]
    assert por_codigo and orden[:len(por_codigo)] == por_codigo  # el código antes que el texto
    texto = orden[len(por_codigo):]
    assert len(texto) == len(res["consultas"]) * len(cadenas)
    lentas = [c for _, c in texto[:3 * len(res["consultas"])]]
    assert set(lentas) == {"GDU", "ElDorado", "Ta-Ta"}  # las que tardan, primero


# ── Las fotos ────────────────────────────────────────────────────────────────

def _jpeg(lado: int) -> bytes:
    from PIL import Image

    salida = io.BytesIO()
    Image.new("RGB", (lado, lado), (200, 30, 30)).save(salida, format="JPEG")
    return salida.getvalue()


def test_las_fotos_se_abren_ya_chicas(monkeypatch):
    abiertas = []
    sobre_blanco = r._sobre_blanco

    def mirar(img):
        abiertas.append(img.size)
        return sobre_blanco(img)

    monkeypatch.setattr(r, "_sobre_blanco", mirar)
    from PIL import Image

    jpeg = r._miniatura(_jpeg(3000))
    assert max(Image.open(io.BytesIO(jpeg)).size) == r.LADO_MINIATURA
    assert abiertas == [(1500, 1500)]  # se leyó a la mitad, no las 3000 × 3000 (27 MB)


def test_las_fotos_van_de_a_pocas(monkeypatch):
    adentro = Contador()
    jpeg = _jpeg(500)

    async def bajar(url, tope, agente=None, json_cuerpo=None):
        adentro.entra()
        await asyncio.sleep(0.01)
        adentro.sale()
        return b'<meta property="og:image" content="https://fotos.uy/1.jpg">' if "pagina" in url else jpeg

    monkeypatch.setattr(r, "_bajar", bajar)
    monkeypatch.setattr(r, "_cache_fotos", r.OrderedDict())

    async def todo():
        return await asyncio.gather(
            *(r.miniatura_de(f"https://fotos.uy/{i}.jpg") for i in range(8)),
            *(r.foto_de_publicacion(f"https://cadena{i}.uy/pagina") for i in range(8)),
        )

    resultados = asyncio.run(todo())
    assert all(resultados)
    assert adentro.maximo <= r.FOTOS_A_LA_VEZ


# ── Un solo contexto TLS ─────────────────────────────────────────────────────

def test_requests_usa_un_solo_contexto_tls():
    contexto_tls.instalar()
    contexto_tls.instalar()  # dos veces no lo instala dos veces
    compartido = contexto_tls.para_requests()
    assert compartido.verify_mode == ssl.CERT_REQUIRED and len(compartido.get_ca_certs()) > 50
    pedido = requests.Request("GET", "https://www.tata.com.uy/api/graphql").prepare()
    for _ in range(2):  # dos sesiones distintas, el mismo contexto
        adaptador = requests.adapters.HTTPAdapter()
        _, pileta = adaptador.build_connection_pool_key_attributes(pedido, True, None)
        assert pileta["ssl_context"] is compartido
        conexion = adaptador.get_connection_with_tls_context(pedido, True)
        adaptador.cert_verify(conexion, pedido.url, True, None)
        assert conexion.conn_kw["ssl_context"] is compartido
        assert conexion.cert_reqs == "CERT_REQUIRED" and conexion.ca_certs is None  # no los vuelve a leer


def test_requests_sin_verificar_o_con_otros_certificados_sigue_como_antes():
    import certifi

    contexto_tls.instalar()
    adaptador = requests.adapters.HTTPAdapter()
    pedido = requests.Request("GET", "https://www.tata.com.uy/").prepare()
    _, pileta = adaptador.build_connection_pool_key_attributes(pedido, False, None)
    assert "ssl_context" not in pileta
    conexion = adaptador.get_connection_with_tls_context(pedido, False)
    adaptador.cert_verify(conexion, pedido.url, False, None)
    assert conexion.cert_reqs == "CERT_NONE"
    _, pileta = adaptador.build_connection_pool_key_attributes(pedido, certifi.where(), None)
    assert "ssl_context" not in pileta and pileta["ca_certs"] == certifi.where()
    http = requests.Request("GET", "http://www.tata.com.uy/").prepare()
    assert "ssl_context" not in adaptador.build_connection_pool_key_attributes(http, True, None)[1]


def test_httpx_usa_un_solo_contexto_tls():
    from app.services import materiales

    uno, otro = materiales.cliente_http(), materiales.cliente_http()
    try:
        compartido = contexto_tls.para_httpx()
        assert compartido.verify_mode == ssl.CERT_REQUIRED and compartido.check_hostname
        assert uno._transport._pool._ssl_context is compartido
        assert otro._transport._pool._ssl_context is compartido
    finally:
        asyncio.run(uno.aclose())
        asyncio.run(otro.aclose())


# ── Devolver la memoria ──────────────────────────────────────────────────────

def test_devolver_la_memoria(monkeypatch):
    pedidos = []
    monkeypatch.setattr(memoria, "_trim", lambda: pedidos.append)
    asyncio.run(memoria.devolver())
    assert pedidos == [0]
    monkeypatch.setattr(memoria, "_trim", lambda: None)  # sin glibc (Windows)
    asyncio.run(memoria.devolver())


def test_devolver_la_memoria_nunca_rompe_el_pedido(monkeypatch):
    def rompe():
        raise RuntimeError("no")

    monkeypatch.setattr(memoria, "devolver_ya", rompe)
    asyncio.run(memoria.devolver())


@pytest.mark.skipif(not __import__("sys").platform.startswith("linux"), reason="malloc_trim es de glibc")
def test_en_linux_hay_malloc_trim():
    assert memoria._trim() is not None
