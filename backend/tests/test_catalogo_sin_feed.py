"""El catálogo de Tienda cuando el feed no contesta (01/01/2027, pizarra 63): la copia del feed en el Drive del
Escuadrón y, por SKU, la web de Tienda. Ver app/services/productos_ti.py y app/services/productos_ti_web.py.

Sin red: el Drive es el de mentira (almacen.EnMemoria) y la web son respuestas guardadas de la de verdad (pedidas el
01/01/2027 con «CoreTienda/1.0», una por vez)."""
import asyncio
import gzip
import io
import json
import zipfile
from datetime import datetime, timedelta, timezone

import pytest
import requests

from app.services import almacen
from app.services import productos_ti as ti
from app.services import productos_ti_web as web
from tests.test_productos_tienda_inglesa import FEED, _cliente

CUANDO = datetime(2026, 12, 28, 17, 5, tzinfo=timezone.utc)  # 14:05 en Montevideo

# Lo que contestó la web de verdad al link con el SKU (https://www.tiendainglesa.com.uy/.p?<sku>), sin seguir la
# redirección: (estado, Location, cf-mitigated).
WEB_GUARDADA = {
    "370": (302, "/supermercado/leche-chocolatada-colet-1-l.producto?22", None),
    "851": (302, "/supermercado/trapo-rejilla-mecha-y-mecha-33-x-35-cm.producto?23", None),
    "950": (302, "/supermercado/pan-mignon-tienda-inglesa-kg.producto?92", None),
    "4015": (302, "/supermercado/pan-tortuga-con-sesamo-tienda-inglesa-con-6-unidades.producto?250", None),
    "777": (302, "/static/Resources/error404.html", None),
    "1234567": (302, "/static/Resources/error404.html", None),
}
# Lo que contestan la portada, las categorías y la ficha de cada producto a todo lo que no es un navegador: el
# desafío de Cloudflare («Just a moment…»).
DESAFIO = (403, None, "challenge")


def _del_feed(cuando: datetime = CUANDO) -> ti.Catalogo:
    return ti.leer_catalogo(io.StringIO(FEED, newline=""), cuando)


@pytest.fixture
def sin_feed(monkeypatch):
    """El feed no contesta (como desde el 29/12/2026), el Drive es de mentira y la web contesta lo guardado."""
    ahora = {"t": 1000.0, "dia": CUANDO + timedelta(days=1)}
    estado = {"feed_falla": True, "bajadas": 0, "web": dict(WEB_GUARDADA), "pedidos_web": []}

    def descargar():
        estado["bajadas"] += 1
        if estado["feed_falla"]:
            raise ti.ErrorDeCatalogo(f"No se pudo bajar el feed: timed out {ti.FEED_URL}", "agotado")
        return _del_feed(ahora["dia"])

    def pedir_a_la_web(sku, sesion=None):
        estado["pedidos_web"].append(sku)
        respuesta = estado["web"].get(sku, (302, "/static/Resources/error404.html", None))
        if isinstance(respuesta, Exception):
            raise respuesta
        return web.leer_respuesta(sku, *respuesta)

    ti._olvidar()
    web._olvidar()
    donde = almacen.EnMemoria()
    almacen.usar(donde)
    monkeypatch.delenv("ARCHIVOS_EN_DRIVE", raising=False)
    monkeypatch.setattr(ti, "MINIMO_PRODUCTOS", 5)
    monkeypatch.setattr(ti, "_descargar", descargar)
    monkeypatch.setattr(ti, "_reloj", lambda: ahora["t"])
    monkeypatch.setattr(ti, "_ahora", lambda: ahora["dia"])
    monkeypatch.setattr(web, "_pedir", pedir_a_la_web)
    monkeypatch.setattr(web, "_reloj", lambda: ahora["t"])
    yield ahora, estado, donde
    ti._olvidar()
    web._olvidar()
    almacen.olvidar()


def _guardar_copia_en_el_drive(cat: ti.Catalogo) -> None:
    almacen.almacen().reemplazar_fijo(ti.CLAVE_COPIA, ti.armar_copia(cat), "application/gzip")


def _copias(donde) -> list[dict]:
    return [f for f in donde.archivos.values() if f["clave"] == ti.CLAVE_COPIA]


# ── La copia del feed ─────────────────────────────────────────────────────────

def test_la_copia_guarda_lo_mismo_que_se_toma_del_feed():
    feed = _del_feed()
    datos = ti.armar_copia(feed)
    copia = ti.leer_copia(datos)
    assert [(p.sku, p.nombre, p.moneda, p.precio, p.oferta, p.foto, p.gtin, p.marca, p.seccion, p.clave)
            for p in copia.productos] == \
           [(p.sku, p.nombre, p.moneda, p.precio, p.oferta, p.foto, p.gtin, p.marca, p.seccion, p.clave)
            for p in feed.productos]
    assert copia.origen == ti.ORIGEN_COPIA and feed.origen == ti.ORIGEN_FEED
    assert copia.actualizado == CUANDO                      # la hora del feed, no la de la copia
    assert copia.por_gtin.keys() == feed.por_gtin.keys()
    assert ti.buscar(copia, "leche")["items"] == ti.buscar(feed, "leche")["items"]


def test_una_copia_rota_o_de_otra_version_no_se_lee():
    with pytest.raises(ValueError):
        ti.leer_copia(b"no es una copia")
    otra = gzip.compress(json.dumps({"version": 99, "actualizado": CUANDO.isoformat(), "productos": []}).encode())
    with pytest.raises(ValueError, match="versión"):
        ti.leer_copia(otra)


def test_en_la_copia_una_foto_de_otro_lado_tampoco_se_usa():
    rara = gzip.compress(json.dumps({
        "version": ti.COPIA_VERSION, "actualizado": CUANDO.isoformat(),
        "productos": [["370", "Leche", "UYU", 118, None, "https://otro.example/robo.jpg", None, None, None],
                      ["851", "Trapo", "UYU", True, "x", "P000851-1.jpg?1", None, None, None], ["roto"]],
    }).encode())
    copia = ti.leer_copia(rara)
    assert copia.por_sku["370"].foto is None
    assert (copia.por_sku["851"].precio, copia.por_sku["851"].oferta) == (None, None)  # ni un «true» ni un texto
    assert [p.sku for p in copia.productos] == ["370", "851"]


def test_cada_bajada_buena_del_feed_deja_su_copia_en_el_drive(sin_feed):
    ahora, estado, donde = sin_feed
    estado["feed_falla"] = False

    async def probar():
        cat = await ti.catalogo()
        await ti._guardando
        assert len(_copias(donde)) == 1
        assert _copias(donde)[0]["origen"] == almacen.ORIGEN_FIJO   # el barrido de huérfanos no la toca
        # Otra bajada antes de COPIA_CADA_SEG no sube otra.
        ti._copiar_atras(cat)
        assert ti._guardando.done() and donde.pedidos.count("subir") == 1
        # A las 6 horas se renueva el feed y la copia se reemplaza (queda una sola).
        ahora["t"] += ti.VIGENCIA_SEG
        await ti.catalogo()
        await asyncio.sleep(0.05)
        await ti._renovando
        await ti._guardando
        assert donde.pedidos.count("subir") == 2 and len(_copias(donde)) == 1

    asyncio.run(probar())
    copia = ti.leer_copia(_copias(donde)[0]["datos"])
    assert len(copia.productos) == 7 and copia.por_sku["370"].precio == 118.0


def test_si_el_drive_falla_al_subir_el_catalogo_anda_igual(sin_feed):
    _, estado, donde = sin_feed
    estado["feed_falla"] = False
    donde.falla = RuntimeError("Google no contestó")

    async def probar():
        cat = await ti.catalogo()
        await ti._guardando
        return cat

    assert asyncio.run(probar()).origen == ti.ORIGEN_FEED and not _copias(donde)


def test_si_el_feed_no_contesta_usa_la_copia_con_su_fecha_y_sigue_probando_el_feed(sin_feed):
    ahora, estado, _ = sin_feed
    _guardar_copia_en_el_drive(_del_feed())

    async def probar():
        cat = await ti.catalogo()
        assert cat.origen == ti.ORIGEN_COPIA and cat.actualizado == CUANDO
        respuesta = ti.buscar(cat, "leche")
        assert respuesta["origen"] == "copia" and respuesta["actualizado"] == CUANDO.isoformat()
        assert [i["sku"] for i in respuesta["items"]] == ["370", "161", "777"]
        # Durante la espera no se vuelve a pedir el feed.
        assert await ti.catalogo() is cat and estado["bajadas"] == 1
        # Pasada la espera, el feed se prueba atrás: sigue sin contestar, sigue la copia.
        ahora["t"] += ti.ESPERA_TRAS_FALLO_SEG
        assert await ti.catalogo() is cat
        await ti._renovando
        assert estado["bajadas"] == 2 and await ti.catalogo() is cat
        # Vuelve el feed: la próxima prueba lo trae y reemplaza la copia.
        estado["feed_falla"] = False
        ahora["t"] += ti.ESPERA_TRAS_FALLO_SEG
        assert await ti.catalogo() is cat
        await ti._renovando
        nuevo = await ti.catalogo()
        assert nuevo.origen == ti.ORIGEN_FEED and nuevo.actualizado == ahora["dia"]

    asyncio.run(probar())


def test_una_copia_de_mas_de_dos_semanas_no_se_usa(sin_feed):
    _guardar_copia_en_el_drive(_del_feed(CUANDO - timedelta(days=ti.COPIA_MAXIMA_DIAS)))

    async def probar():
        with pytest.raises(ti.ErrorDeCatalogo) as info:
            await ti.catalogo()
        return info.value

    assert asyncio.run(probar()).categoria == "agotado"   # el 503 dice lo del feed


@pytest.mark.parametrize("como", ["sin-drive", "drive-no-contesta", "sin-copia"])
def test_sin_copia_avisa_lo_del_feed_como_siempre(sin_feed, como):
    _, _, donde = sin_feed
    if como == "sin-drive":
        almacen.usar(None)
    elif como == "drive-no-contesta":
        _guardar_copia_en_el_drive(_del_feed())
        donde.falla = RuntimeError("Google no contestó")

    async def probar():
        with pytest.raises(ti.ErrorDeCatalogo) as info:
            await ti.catalogo()
        return info.value

    assert asyncio.run(probar()).categoria == "agotado"


# ── La web de Tienda, por SKU ─────────────────────────────────────────────────

def test_el_link_con_el_sku_da_nombre_link_y_foto_sin_precio():
    p = web.leer_respuesta("370", *WEB_GUARDADA["370"])
    assert (p.sku, p.nombre, p.precio, p.oferta) == ("370", "Leche chocolatada colet 1 l", None, None)
    assert p.foto == "P000370-1.jpg"
    assert ti.como_json(p)["foto_grande"] == "https://prod-resize.tiendainglesa.com.uy/images/large/P000370-1.jpg"
    assert web.leer_respuesta("4015", *WEB_GUARDADA["4015"]).nombre == \
        "Pan tortuga con sesamo tienda inglesa con 6 unidades"
    assert web.foto_de("1234567") == "P1234567-1.jpg"
    assert web.link("370") == "https://www.tiendainglesa.com.uy/.p?370"


@pytest.mark.parametrize("respuesta, categoria", [
    (DESAFIO, "bloqueo"),
    ((403, None, None), "bloqueo"),
    ((429, None, None), "limite"),
    ((502, None, None), "caido"),
    ((200, None, None), "cambio"),
    ((302, "https://otro.example/supermercado/x.producto?1", None), "cambio"),
    ((302, "/supermercado/otra-cosa", None), "cambio"),
])
def test_lo_que_no_es_la_pagina_de_un_producto_no_se_inventa(respuesta, categoria):
    with pytest.raises(web.ErrorDeWeb) as info:
        web.leer_respuesta("370", *respuesta)
    assert info.value.categoria == categoria


def test_un_sku_que_no_existe_no_esta():
    assert web.leer_respuesta("777", *WEB_GUARDADA["777"]) is None
    assert web.leer_respuesta("1", 404, None) is None


def test_pide_sin_seguir_la_redireccion_y_con_el_nombre_de_la_plataforma():
    pedidos = []

    class Sesion:
        def get(self, url, **k):
            pedidos.append((url, k))
            r = requests.Response()
            r.status_code, r.headers["Location"], r.raw = 302, WEB_GUARDADA["851"][1], io.BytesIO(b"")
            return r

    assert web.pedir("851", Sesion()).nombre == "Trapo rejilla mecha y mecha 33 x 35 cm"
    url, k = pedidos[0]
    assert url == "https://www.tiendainglesa.com.uy/.p?851"
    assert k["allow_redirects"] is False and k["headers"]["User-Agent"] == "CoreTienda/1.0"

    for error, categoria in ((requests.ConnectTimeout("x"), "agotado"), (requests.ConnectionError("x"), "rechazo")):
        class Falla:
            def get(self, url, **k):
                raise error
        with pytest.raises(web.ErrorDeWeb) as info:
            web.pedir("851", Falla())
        assert info.value.categoria == categoria


def test_recuerda_lo_que_ya_miro_y_tiene_tope(sin_feed):
    _, estado, _ = sin_feed
    primera = web.consultar(["370", "777", "851"])
    segunda = web.consultar(["851", "370", "777"])
    assert estado["pedidos_web"].count("370") == 1 and len(estado["pedidos_web"]) == 3
    assert [p.sku for p in primera.productos] == ["370", "851"] and primera.no_estan == ["777"]
    assert [p.sku for p in segunda.productos] == ["851", "370"]
    with pytest.raises(ValueError, match="hasta 60"):
        web.consultar([str(n) for n in range(1, web.TOPE_SKUS + 2)])


def test_lo_que_no_contesto_va_aparte_de_lo_que_no_esta(sin_feed):
    _, estado, _ = sin_feed
    estado["web"]["851"] = web.ErrorDeWeb("agotado")
    res = web.consultar(["370", "851", "777"])
    assert [p.sku for p in res.productos] == ["370"]
    assert res.no_estan == ["777"] and res.sin_respuesta == ["851"]


def test_si_la_web_no_deja_entrar_corta_y_no_vuelve_a_preguntar_enseguida(sin_feed, monkeypatch):
    ahora, estado, _ = sin_feed
    monkeypatch.setattr(web, "A_LA_VEZ", 1)
    estado["web"] = {s: DESAFIO for s in WEB_GUARDADA}
    with pytest.raises(web.ErrorDeWeb) as info:
        web.consultar(list(WEB_GUARDADA))
    assert info.value.categoria == "bloqueo" and len(estado["pedidos_web"]) == 1
    with pytest.raises(web.ErrorDeWeb):
        web.consultar(["370"])
    assert len(estado["pedidos_web"]) == 1
    ahora["t"] += web.ESPERA_TRAS_BLOQUEO_SEG
    estado["web"] = dict(WEB_GUARDADA)
    assert [p.sku for p in web.consultar(["370"]).productos] == ["370"]


# ── Las pantallas ─────────────────────────────────────────────────────────────

class _BaseDeMentira:
    async def commit(self):
        pass


def test_sin_catalogo_productos_tienda_inglesa_busca_los_skus_en_la_web(sin_feed, monkeypatch):
    from app.core.deps import get_current_user
    from app.main import app

    monkeypatch.setattr(ti, "bajar_foto", lambda url, sesion=None: b"\xff\xd8" if "P000370-1.jpg" in url else None)

    async def probar():
        try:
            async with _cliente(app, ["precios.productos_ti"]) as c:
                r = await c.post("/productos-ti/buscar", json={"q": "370 777 851"})
                assert r.status_code == 200, r.text
                d = r.json()
                assert d["origen"] == "web" and d["total_catalogo"] is None and d["actualizado"]
                assert [(i["sku"], i["nombre"], i["precio"]) for i in d["items"]] == [
                    ("370", "Leche chocolatada colet 1 l", None),
                    ("851", "Trapo rejilla mecha y mecha 33 x 35 cm", None)]
                assert d["no_encontrados"] == ["777"] and d["sin_respuesta"] == []

                # Por nombre no hay web: el 503 de siempre, con la causa del feed.
                r = await c.post("/productos-ti/buscar", json={"q": "leche"})
                assert r.status_code == 503 and "tardó demasiado" in r.json()["detail"]

                r = await c.post("/productos-ti/buscar", json={"q": " ".join(str(n) for n in range(1, 70))})
                assert r.status_code == 400 and "hasta 60" in r.json()["detail"]

                r = await c.post("/productos-ti/fotos", json={"q": "370"})
                assert r.status_code == 200
                with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                    assert z.read("370.jpg") == b"\xff\xd8"
                assert (await c.get("/productos-ti/foto/370")).status_code == 200
                assert (await c.get("/productos-ti/foto/777")).status_code == 404
        finally:
            app.dependency_overrides.pop(get_current_user, None)

    asyncio.run(probar())


def test_si_tampoco_la_web_deja_entrar_el_aviso_dice_las_dos_cosas_sin_links(sin_feed):
    from app.core.deps import get_current_user
    from app.main import app

    _, estado, _ = sin_feed
    estado["web"] = {s: DESAFIO for s in WEB_GUARDADA}

    async def probar():
        try:
            async with _cliente(app, ["precios.productos_ti"]) as c:
                r = await c.post("/productos-ti/buscar", json={"q": "370"})
        finally:
            app.dependency_overrides.pop(get_current_user, None)
        assert r.status_code == 503
        detalle = r.json()["detail"]
        assert detalle.startswith("No se pudo traer el catálogo de Tienda Inglesa (el e-commerce tardó demasiado")
        assert "no deja entrar al servidor de la plataforma" in detalle and detalle.endswith("unos minutos.")
        for no_va in ("http", "imasdev", "cloudflare", "403"):
            assert no_va not in detalle.lower()

    asyncio.run(probar())


def test_con_la_copia_las_pantallas_dicen_de_donde_sale_y_de_cuando(sin_feed):
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.main import app

    _guardar_copia_en_el_drive(_del_feed())

    async def base():
        yield _BaseDeMentira()

    async def probar():
        app.dependency_overrides[get_db] = base
        try:
            async with _cliente(app, ["precios.productos_ti"]) as c:
                r = await c.post("/productos-ti/buscar", json={"q": "leche"})
                assert r.status_code == 200, r.text
                assert (r.json()["origen"], r.json()["actualizado"]) == ("copia", CUANDO.isoformat())
                # «Comparar con Tienda Inglesa», por el código de barras de la leche Colet.
                r = await c.post("/precios/equivalente-ti",
                                 json={"nombre": "Leche chocolatada Colet 1 L", "codigos": ["7730105014017"]})
                assert r.status_code == 200, r.text
                d = r.json()
                assert d["producto"]["sku"] == "370" and d["como"] == "codigo"
                assert (d["origen"], d["actualizado"]) == ("copia", CUANDO.isoformat())
        finally:
            app.dependency_overrides.pop(get_current_user, None)
            app.dependency_overrides.pop(get_db, None)

    asyncio.run(probar())
