"""La foto de una publicación de Electrohogar, Cover Company y Ta-Ta
(relacionados.foto_de_publicacion), medido el 09/12/2026: sin la foto, la
revisión de pares con las dos fotos (Valentina, la corrida masiva) no anda.

- Electrohogar: su firewall corta la conexión al agente de Chrome (la página,
  su API y hasta las fotos). La foto sale de su API, con el agente de la
  plataforma, y va de a uno: con pedidos seguidos corta (403, 429 o 503).
- Cover Company (Shopify): con pedidos seguidos contesta 429. La foto sale de
  «<link>.js», de a uno.
- Ta-Ta: hay productos cuya página da 404 (sku 8561). La foto sale de su
  buscador, solo si la página no la dio.

Los sitios son de mentira (httpx.MockTransport en materiales.cliente_http,
como en test_revision_ia.py): se prueba el _bajar de verdad, con su agente, su
tope y sus reintentos, sin salir a internet. Las esperas, en cero, y nada
depende del reloj (ver Red.manejar).
"""
import asyncio

import httpx
import pytest

from app.services import materiales
from app.services import relacionados as r
from app.services.scraper import live_search

API_ELECTROHOGAR = "https://electrohogar.uy/wp-json/wc/store/products/396067"
LINK_ELECTROHOGAR = "https://electrohogar.uy/tienda/lavado/secarropas-con-ia-carga-frontal-samsung/"
FOTO_ELECTROHOGAR = "https://electrohogar.uy/wp-content/uploads/2026/10/SECARROPA-SAMSUNG.jpg"
LINK_COVER = "https://covercompany.com.uy/products/mouse-gamer-razer-cobra-personalizable"
FOTO_COVER = "//cdn.shopify.com/s/files/1/0690/9929/0837/files/MousegamerRazerCobrapersonalizable.jpg?v=1796763667"
LINK_TATA = "https://www.tata.com.uy/lentejas-rio-de-la-plata-400-g-1000051567-8561/p"
REGION_MONTEVIDEO = "U1cjdGF0YXV5bW9udGV2aWRlbw=="  # base64 de «SW#tatauymontevideo»


def _pagina(foto: str) -> str:
    return f'<html><head><meta property="og:image" content="{foto}"></head></html>'


class Red:
    """Los sitios de mentira: para cada link, sus respuestas en orden (la
    última se repite); lo que no está, 404. Anota cada pedido con su agente
    y cuántos hubo a la vez en cada servidor y entre todos."""

    def __init__(self):
        self.respuestas: dict[str, list[tuple]] = {}
        self.pedidos: list[tuple[str, str]] = []
        self._ahora: dict[str, int] = {}
        self.a_la_vez: dict[str, int] = {}
        self._ahora_en_total = 0
        self.a_la_vez_en_total = 0
        self._despues_de: dict[str, str] = {}
        self._llego: dict[str, asyncio.Event] = {}

    def contesta(self, url: str, *respuestas: tuple) -> None:
        """Cada respuesta: (estado, cuerpo) o (estado, cuerpo, cabeceras)."""
        self.respuestas[url] = list(respuestas)

    def contesta_cuando_llegue(self, url: str, otra: str) -> None:
        """Los pedidos a `url` quedan abiertos hasta que llega uno a `otra`."""
        self._despues_de[url] = otra

    def _evento(self, url: str) -> asyncio.Event:
        return self._llego.setdefault(url, asyncio.Event())

    def a(self, url: str) -> list[str]:
        return [u for u, _ in self.pedidos if u == url]

    async def manejar(self, pedido: httpx.Request) -> httpx.Response:
        url, host = str(pedido.url), pedido.url.host
        self.pedidos.append((url, pedido.headers.get("user-agent")))
        self._evento(url).set()
        self._ahora[host] = self._ahora.get(host, 0) + 1
        self.a_la_vez[host] = max(self.a_la_vez.get(host, 0), self._ahora[host])
        self._ahora_en_total += 1
        self.a_la_vez_en_total = max(self.a_la_vez_en_total, self._ahora_en_total)
        try:
            # Que se pisen, si pueden: el pedido queda abierto mientras el
            # loop atiende a todos los demás que están listos, así que los que
            # el código deja pasar juntos entran juntos. Sin reloj: hasta el
            # 22/12/2026 era una espera de 10 ms, y en Windows (Python 3.12)
            # el reloj del loop avanza de a 15,6 ms y da por vencida toda
            # espera más corta en cuanto el loop se despierta (al volver un
            # hilo): duraba menos de 1 ms y los pedidos casi nunca coincidían.
            await asyncio.sleep(0)
            if url in self._despues_de:
                await self._evento(self._despues_de[url]).wait()
            cola = self.respuestas.get(url)
            if not cola:
                return httpx.Response(404, text="no existe")
            estado, cuerpo, *resto = cola.pop(0) if len(cola) > 1 else cola[0]
            cabeceras = resto[0] if resto else {}
            if isinstance(cuerpo, (dict, list)):
                return httpx.Response(estado, json=cuerpo, headers=cabeceras)
            if isinstance(cuerpo, str):
                return httpx.Response(estado, text=cuerpo, headers=cabeceras)
            return httpx.Response(estado, content=cuerpo, headers=cabeceras)
        finally:
            self._ahora[host] -= 1
            self._ahora_en_total -= 1


@pytest.fixture
def red(monkeypatch):
    red = Red()

    async def resolver(host):
        return ["93.184.216.34"]  # una IP pública cualquiera: pasa el control de materiales

    monkeypatch.setattr(materiales, "cliente_http",
                        lambda: httpx.AsyncClient(transport=httpx.MockTransport(red.manejar)))
    monkeypatch.setattr(materiales, "_resolver", resolver)
    monkeypatch.setattr(r, "_cache_fotos", r.OrderedDict())
    monkeypatch.setattr(r, "_semaforos", {})
    monkeypatch.setattr(r, "_espera_429", lambda retry_after: 0)
    return red


@pytest.fixture
def buscador_de_tata(monkeypatch):
    """El buscador de Ta-Ta de mentira: anota cada búsqueda y contesta lo que
    diga la prueba (por defecto, nada: si se lo llama sin querer, se nota)."""
    buscador = {"busquedas": [], "respuesta": {"data": {"search": {"products": {"edges": []}}}}}

    def tata_get(url):
        buscador["busquedas"].append(url)
        if isinstance(buscador["respuesta"], Exception):
            raise buscador["respuesta"]
        return buscador["respuesta"]

    monkeypatch.setattr(live_search, "_tata_get", tata_get)
    return buscador


def _foto(url, sku=None, nombre=None):
    return asyncio.run(r.foto_de_publicacion(url, sku, nombre))


# ── Electrohogar ─────────────────────────────────────────────────────────────

def test_electrohogar_la_foto_sale_de_su_api_con_el_agente_que_deja_pasar(red):
    red.contesta(API_ELECTROHOGAR, (200, {"id": 396067, "sku": "", "images": [{"src": FOTO_ELECTROHOGAR}]}))
    assert _foto(LINK_ELECTROHOGAR, "396067", "SECARROPAS CON IA CARGA FRONTAL – SAMSUNG") == FOTO_ELECTROHOGAR
    # Solo la API (unos 5 KB), no la página; y con el agente de la plataforma,
    # no el de Chrome: a ese, su firewall le corta la conexión.
    assert red.pedidos == [(API_ELECTROHOGAR, r._UA_NEUTRO)]


@pytest.mark.parametrize("corte", [403, 429, 503])
def test_electrohogar_si_corta_espera_y_prueba_de_nuevo(red, corte):
    red.contesta(API_ELECTROHOGAR, (corte, "Wordfence"), (corte, "Wordfence"),
                 (200, {"images": [{"src": FOTO_ELECTROHOGAR}]}))
    assert _foto(LINK_ELECTROHOGAR, "396067") == FOTO_ELECTROHOGAR
    assert len(red.a(API_ELECTROHOGAR)) == 3


def test_electrohogar_sin_foto_en_la_api_o_sin_su_numero(red):
    red.contesta(API_ELECTROHOGAR, (200, {"id": 396067, "images": []}))
    assert _foto(LINK_ELECTROHOGAR, "396067") is None
    # Sin el número del producto (o uno que no lo es) no se arma el link de la
    # API: se mira la página, como siempre, con el agente que deja pasar.
    r._cache_fotos.clear()
    red.pedidos.clear()
    red.contesta(LINK_ELECTROHOGAR, (200, _pagina(FOTO_ELECTROHOGAR)))
    assert _foto(LINK_ELECTROHOGAR, None) == FOTO_ELECTROHOGAR
    r._cache_fotos.clear()
    assert _foto(LINK_ELECTROHOGAR, "../../wp-admin") == FOTO_ELECTROHOGAR
    assert red.pedidos == [(LINK_ELECTROHOGAR, r._UA_NEUTRO)] * 2


def test_las_fotos_de_electrohogar_tambien_se_bajan_con_ese_agente(red):
    """La foto misma también: con el agente de Chrome, su servidor corta la
    conexión y Valentina se quedaba sin la foto aunque se supiera el link."""
    red.contesta(FOTO_ELECTROHOGAR, (200, b"\xff\xd8\xff jpeg"))
    assert asyncio.run(r._bajar(FOTO_ELECTROHOGAR, 4_000_000)) == b"\xff\xd8\xff jpeg"
    assert red.pedidos == [(FOTO_ELECTROHOGAR, r._UA_NEUTRO)]


# ── Cover Company ────────────────────────────────────────────────────────────

def test_cover_la_foto_sale_de_su_js_con_https(red):
    js = LINK_COVER + ".js"
    red.contesta(js, (200, {"id": 26875, "title": "Mouse Gamer Razer Cobra", "featured_image": FOTO_COVER}))
    # El link puede venir con la variante o con la barra final: el .js es el del producto.
    assert _foto(LINK_COVER + "/?variant=4455", "26875") == "https:" + FOTO_COVER
    assert red.a(js) == [js] and len(red.pedidos) == 1


def test_cover_si_contesta_429_espera_y_prueba_de_nuevo(red):
    js = LINK_COVER + ".js"
    red.contesta(js, (429, "local_rate_limited", {"retry-after": "60"}),
                 (429, "local_rate_limited", {"retry-after": "60"}), (200, {"featured_image": FOTO_COVER}))
    assert _foto(LINK_COVER, "26875") == "https:" + FOTO_COVER
    assert len(red.a(js)) == 3


def test_cover_si_sigue_cortando_queda_sin_foto_sin_romper(red):
    js = LINK_COVER + ".js"
    red.contesta(js, (429, "local_rate_limited", {"retry-after": "60"}))
    assert _foto(LINK_COVER, "26875") is None
    assert len(red.a(js)) == r.INTENTOS_DE_A_UNO


@pytest.mark.parametrize("respuesta", [
    (200, {"featured_image": None}),        # un producto sin foto
    (200, "<html>no es JSON</html>"),
    (200, b"{" + b" " * 1_000_001 + b"}"),   # más que el tope: no se lee
    (404, "no existe"),
])
def test_cover_lo_que_no_sirve_queda_sin_foto(red, respuesta):
    red.contesta(LINK_COVER + ".js", respuesta)
    assert _foto(LINK_COVER, "26875") is None


def test_cover_un_link_que_no_es_de_un_producto_se_mira_como_siempre(red):
    coleccion = "https://covercompany.com.uy/collections/fundas"
    red.contesta(coleccion, (200, _pagina("https://covercompany.com.uy/cdn/fundas.jpg")))
    assert _foto(coleccion) == "https://covercompany.com.uy/cdn/fundas.jpg"
    assert [u for u, _ in red.pedidos] == [coleccion]


# ── De a uno, de a dos y FOTOS_A_LA_VEZ en todo el servidor ─────────────────
#
# Son dos topes y cada uno tiene su prueba. El turno de cada servidor
# (_turno: Electrohogar y Cover de a uno, las demás de a POR_SERVIDOR) y el
# de todo el servidor (FOTOS_A_LA_VEZ, del 09/12/2026, posterior a la primera
# prueba). Medidos juntos, que dos de Stienda coincidieran dependía de quién
# tenía los dos lugares de FOTOS_A_LA_VEZ en ese momento (hasta el 22/12/2026
# los tomaban también las de Cover y Electrohogar que esperaban su turno, y
# ahora los toman las que se están bajando), o sea de cuánto tardaba cada hilo
# que lee lo que contestó el servidor: la prueba fallaba sola, en Windows 8 de
# cada 10 veces (22/12/2026).

def _doce_publicaciones(red: Red) -> list[tuple[str, str | None]]:
    """Cuatro de Cover Company, cuatro de Electrohogar (con su número) y cuatro
    de Stienda, con lo que contesta cada sitio."""
    publicaciones: list[tuple[str, str | None]] = []
    for i in range(4):
        link = f"https://covercompany.com.uy/products/funda-{i}"
        red.contesta(link + ".js", (200, {"featured_image": f"//covercompany.com.uy/cdn/{i}.jpg"}))
        publicaciones.append((link, None))
    for i in range(4):
        red.contesta(f"https://electrohogar.uy/wp-json/wc/store/products/{100 + i}",
                     (200, {"images": [{"src": f"https://electrohogar.uy/wp-content/uploads/{i}.jpg"}]}))
        publicaciones.append((f"https://electrohogar.uy/tienda/x/producto-{i}/", str(100 + i)))
    for i in range(4):
        link = f"https://www.stienda.uy/catalogo/producto-{i}"
        red.contesta(link, (200, _pagina(f"https://www.stienda.uy/fotos/{i}.jpg")))
        publicaciones.append((link, None))
    return publicaciones


def _todas_juntas(publicaciones: list[tuple[str, str | None]]) -> list[str | None]:
    async def todas():
        return await asyncio.gather(*(r.foto_de_publicacion(u, sku) for u, sku in publicaciones))

    return asyncio.run(todas())


def test_electrohogar_y_cover_van_de_a_uno_y_las_demas_de_a_dos(red, monkeypatch):
    """El turno de cada servidor, solo: sin el tope de todo el servidor, que
    tiene sus pruebas abajo."""
    publicaciones = _doce_publicaciones(red)
    monkeypatch.setattr(r, "FOTOS_A_LA_VEZ", len(publicaciones))
    assert all(_todas_juntas(publicaciones))
    assert red.a_la_vez == {"covercompany.com.uy": 1, "electrohogar.uy": 1, "www.stienda.uy": r.POR_SERVIDOR}


def test_de_cadenas_distintas_se_bajan_de_a_fotos_a_la_vez(red):
    """El tope de todo el servidor (el 09/12/2026 «Buscar gemelos» bajaba las
    16 fotos de Valentina a la vez y el servidor se quedó sin memoria): seis
    cadenas distintas, cada una con lugar de sobra en su turno, y nunca más de
    FOTOS_A_LA_VEZ juntas, pero tampoco de a una."""
    links = [f"https://www.cadena-{i}.com.uy/catalogo/producto" for i in range(6)]
    for i, link in enumerate(links):
        red.contesta(link, (200, _pagina(f"https://www.cadena-{i}.com.uy/fotos/{i}.jpg")))
    assert all(_todas_juntas([(link, None) for link in links]))
    assert red.a_la_vez_en_total == r.FOTOS_A_LA_VEZ < len(links)


def test_con_los_dos_topes_ninguno_se_pasa(red):
    """Como en la plataforma, con los dos topes a la vez: llegan las doce y
    ninguno se pasa (que dos de Stienda coincidan depende de quién tenga los
    lugares de FOTOS_A_LA_VEZ, así que acá se mide solo el máximo)."""
    assert all(_todas_juntas(_doce_publicaciones(red)))
    assert red.a_la_vez_en_total <= r.FOTOS_A_LA_VEZ
    assert red.a_la_vez["covercompany.com.uy"] == red.a_la_vez["electrohogar.uy"] == 1
    assert red.a_la_vez["www.stienda.uy"] <= r.POR_SERVIDOR


def test_mientras_se_espera_por_un_corte_nadie_mas_le_pide_nada(red):
    """Si la espera soltara el turno, el siguiente pediría en el medio y
    también cortaría (era lo que pasaba en la corrida masiva)."""
    uno, otro = LINK_COVER, "https://covercompany.com.uy/products/funda-iphone-16"
    red.contesta(uno + ".js", (429, "local_rate_limited"), (200, {"featured_image": FOTO_COVER}))
    red.contesta(otro + ".js", (200, {"featured_image": "//covercompany.com.uy/cdn/funda.jpg"}))

    async def las_dos():
        return await asyncio.gather(r.foto_de_publicacion(uno), r.foto_de_publicacion(otro))

    assert all(asyncio.run(las_dos()))
    assert [u for u, _ in red.pedidos] == [uno + ".js", uno + ".js", otro + ".js"]


# ── Lo que espera no ocupa un lugar de FOTOS_A_LA_VEZ ───────────────────────
#
# Hasta el 22/12/2026, una foto de Cover que esperaba su turno, o la espera
# después de un corte (hasta 3, de 1 a 8 s), tenía tomado su lugar: con dos
# así, las fotos de las demás cadenas quedaban paradas hasta unos 24 s aunque
# su servidor estuviera libre.

STIENDA = "https://www.stienda.uy/catalogo/parlante"
OTRA_DE_COVER = "https://covercompany.com.uy/products/funda-iphone-16"


def test_mientras_cover_espera_su_turno_las_demas_cadenas_se_bajan(red):
    """La primera de Cover no termina hasta que llega el pedido a Stienda. Si
    la segunda, que espera el turno de Cover, tuviera tomado el otro lugar,
    Stienda no llegaría nunca: las tres quedarían esperándose (el tope de 10 s
    es para que entonces falle en vez de quedar trabada; si anda, no se usa)."""
    red.contesta(LINK_COVER + ".js", (200, {"featured_image": FOTO_COVER}))
    red.contesta(OTRA_DE_COVER + ".js", (200, {"featured_image": "//covercompany.com.uy/cdn/funda.jpg"}))
    red.contesta(STIENDA, (200, _pagina("https://www.stienda.uy/fotos/parlante.jpg")))
    red.contesta_cuando_llegue(LINK_COVER + ".js", STIENDA)

    async def las_tres():
        return await asyncio.wait_for(asyncio.gather(
            r.foto_de_publicacion(LINK_COVER), r.foto_de_publicacion(OTRA_DE_COVER),
            r.foto_de_publicacion(STIENDA),
        ), 10)

    assert all(asyncio.run(las_tres()))
    pedidos = [u for u, _ in red.pedidos]
    assert sorted(pedidos) == sorted([LINK_COVER + ".js", OTRA_DE_COVER + ".js", STIENDA])
    assert pedidos.index(STIENDA) < pedidos.index(OTRA_DE_COVER + ".js")
    assert red.a_la_vez["covercompany.com.uy"] == 1
    assert red.a_la_vez_en_total <= r.FOTOS_A_LA_VEZ


def test_mientras_cover_espera_despues_de_un_corte_las_demas_cadenas_se_bajan(red, monkeypatch):
    """Con un solo lugar: Cover corta y, mientras espera para probar de nuevo,
    se baja la de Stienda. Antes Stienda esperaba a que Cover terminara."""
    monkeypatch.setattr(r, "FOTOS_A_LA_VEZ", 1)
    red.contesta(LINK_COVER + ".js", (429, "local_rate_limited"), (200, {"featured_image": FOTO_COVER}))
    red.contesta(STIENDA, (200, _pagina("https://www.stienda.uy/fotos/parlante.jpg")))

    async def las_dos():
        return await asyncio.gather(r.foto_de_publicacion(LINK_COVER), r.foto_de_publicacion(STIENDA))

    assert all(asyncio.run(las_dos()))
    assert [u for u, _ in red.pedidos] == [LINK_COVER + ".js", STIENDA, LINK_COVER + ".js"]
    assert red.a_la_vez_en_total == 1


def _esperar_el_turno_y_cancelar(monkeypatch, cancelar_con_el_turno: bool) -> tuple[int, bool]:
    """Una foto de Cover espera su turno (lo tiene otro) y se cancela: antes de
    tenerlo, o ya con el turno y esperando volver a tomar su lugar. Devuelve
    cuántos lugares de FOTOS_A_LA_VEZ quedan libres al final y si el turno de
    Cover quedó tomado."""
    monkeypatch.setattr(r, "_semaforos", {})
    monkeypatch.setattr(r, "FOTOS_A_LA_VEZ", 1)

    async def probar():
        turno = r._turno(LINK_COVER)
        lugares = r._de_a_pocas("fotos", r.FOTOS_A_LA_VEZ)
        await turno.acquire()  # lo tiene otra foto de Cover

        async def una_foto():
            async with r._un_lugar_de_foto():
                async with r._con_turno(LINK_COVER):
                    await asyncio.Event().wait()  # no termina: se la cancela antes

        tarea = asyncio.create_task(una_foto())
        await asyncio.sleep(0)
        assert not lugares.locked()  # espera el turno sin ocupar su lugar
        if cancelar_con_el_turno:
            await lugares.acquire()  # otra foto toma el lugar
            turno.release()          # y la primera de Cover termina
            for _ in range(3):
                await asyncio.sleep(0)
            assert turno.locked() and not tarea.done()  # tiene el turno y espera su lugar
        tarea.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarea
        if cancelar_con_el_turno:
            lugares.release()
        else:
            turno.release()
        return lugares._value, turno.locked()

    return asyncio.run(probar())


@pytest.mark.parametrize("cancelar_con_el_turno", [False, True])
def test_si_se_cancela_mientras_espera_no_se_pierde_ni_el_lugar_ni_el_turno(monkeypatch, cancelar_con_el_turno):
    """Si un pedido se cancela (se cerró la pantalla) mientras espera, su
    lugar no se cuenta dos veces ni se pierde, y el turno de Cover queda libre."""
    assert _esperar_el_turno_y_cancelar(monkeypatch, cancelar_con_el_turno) == (1, False)


# ── Ta-Ta ────────────────────────────────────────────────────────────────────

def _nodo(sku: str, foto: str) -> dict:
    return {"node": {"sku": sku, "name": "Lentejas Río De La Plata 400 g", "image": [{"url": foto}]}}


def test_tata_si_la_pagina_da_404_la_foto_sale_de_su_buscador(red, buscador_de_tata):
    foto = "https://tatauy.vtexassets.com/arquivos/ids/8561-lentejas.jpg"
    red.contesta(LINK_TATA, (404, "<html>página no encontrada</html>"))
    buscador_de_tata["respuesta"] = {"data": {"search": {"products": {"edges": [
        _nodo("85610", "https://tatauy.vtexassets.com/arquivos/ids/otro.jpg"),  # otro producto: no
        _nodo("8561", foto),
    ]}}}}
    assert _foto(LINK_TATA, "8561", "Lentejas Río De La Plata 400 g") == foto
    # Por el número, en la sucursal de referencia de Ta-Ta (Montevideo).
    assert buscador_de_tata["busquedas"] == [live_search._tata_search_url("8561", REGION_MONTEVIDEO)]


def test_tata_si_la_pagina_tiene_la_foto_no_se_usa_el_buscador(red, buscador_de_tata):
    foto = "https://tatauy.vtexassets.com/arquivos/ids/88399-cepita.jpg"
    link = "https://www.tata.com.uy/jugo-cepita-fresh-manzana-1-5l-88399/p"
    red.contesta(link, (200, _pagina(foto)))
    assert _foto(link, "88399") == foto
    assert buscador_de_tata["busquedas"] == []


@pytest.mark.parametrize("respuesta", [
    {"data": {"search": {"products": {"edges": [_nodo("85610", "https://tatauy.vtexassets.com/otro.jpg")]}}}},
    {"data": None, "errors": [{"message": "algo cambió"}]},
    {"data": {"search": {"products": {"edges": [{"node": {"sku": "8561", "image": []}}]}}}},
    TimeoutError("no contestó"),
])
def test_tata_si_el_buscador_tampoco_la_da_queda_sin_foto_sin_romper(red, buscador_de_tata, respuesta):
    red.contesta(LINK_TATA, (404, "no existe"))
    buscador_de_tata["respuesta"] = respuesta
    assert _foto(LINK_TATA, "8561") is None
    assert len(buscador_de_tata["busquedas"]) == 1


# ── Las demás cadenas, como siempre ──────────────────────────────────────────

def test_las_demas_cadenas_no_cambian(red, buscador_de_tata):
    link = "https://www.stienda.uy/catalogo/parlante-jbl-go-4"
    red.contesta(link, (200, _pagina("https://www.stienda.uy/fotos/jbl.jpg")))
    assert _foto(link, "123") == "https://www.stienda.uy/fotos/jbl.jpg"
    # La página, con el agente neutro (hasta el 14/12/2026 iba el de materiales.py, con «CoreTienda»).
    assert red.pedidos == [(link, r._UA_NEUTRO)]
    # Un 429 se prueba una sola vez más, y un 403 ninguna.
    otro, prohibido = link + "-2", link + "-3"
    red.contesta(otro, (429, "más despacio"))
    red.contesta(prohibido, (403, "no"))
    assert _foto(otro) is None and len(red.a(otro)) == 2
    assert _foto(prohibido) is None and len(red.a(prohibido)) == 1
    assert buscador_de_tata["busquedas"] == []


def test_ante_las_cadenas_no_decimos_quienes_somos():
    """Ivan, 10/12/2026: «no está bueno que se pidan las cosas con el nombre Core Tienda». Ningún
    pedido a una cadena lleva el nombre de Tienda ni de la plataforma (el de Tienda queda para sus
    propias fotos), y tampoco se hace pasar por un navegador."""
    for host, agente in [*r._AGENTE_DEL_SERVIDOR.items(), ("por defecto", r._AGENTE_POR_DEFECTO)]:
        bajo = agente.lower()
        assert "tienda" not in bajo and "core" not in bajo and "marketing" not in bajo, host
        assert not bajo.startswith("mozilla"), host
    assert r._UA_NEUTRO == "ComparadorDePrecios/1.0"


def test_ningun_pedido_a_una_cadena_lleva_el_nombre(red, buscador_de_tata):
    """La auditoría del 14/12/2026: el agente de por defecto terminaba en «CoreTienda/1.0» y le
    llegaba a todas las cadenas menos a Electrohogar. Ahora cada pedido, con el neutro."""
    links = ["https://www.disco.com.uy/product/p/137210?sc=101", "https://www.stienda.uy/catalogo/x",
             "https://www.fama.com.uy/catalogo/y/", "https://electrohogar.uy/tienda/z/"]
    for link in links:
        red.contesta(link, (200, _pagina("https://cdn.ejemplo.test/foto.jpg")))
        _foto(link, "1")
    agentes = [a for _, a in red.pedidos]
    assert agentes and all(a == r._UA_NEUTRO for a in agentes), agentes
