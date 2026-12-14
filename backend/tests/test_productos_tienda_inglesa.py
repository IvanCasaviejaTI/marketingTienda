"""Productos de Tienda Inglesa (Ivan, 03/12/2026): el catálogo del e-commerce
con precio y foto, en memoria y sin tocar la base, de a 15 por pantalla.
Ver app/services/productos_ti.py. Sin red: el feed es un CSV armado acá."""
import asyncio
import io
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.services import productos_ti as ti

FOTO = "https://prod-resize.tiendainglesa.com.uy/images/large"

FEED = (
    "﻿id;title;description;availability;price;link;image_link;sale_price;gtin\r\n"
    f'370;"Leche Chocolatada COLET 1 L";"Con leche; para el desayuno\nen dos líneas";"in stock";"UYU 118";"x";'
    f'"{FOTO}/P000370-1.jpg?20230503164232,Leche-Chocolatada-COLET-1-L-";;7730105014017\r\n'
    f'851;"Trapo Rejilla MECHA Y MECHA 33 x 35 cm";"";"in stock";"UYU 36";"x";"{FOTO}/P000851-1.jpg?2017";;1\r\n'
    f'950;"Pan Mignon TIENDA INGLESA (kg)";"";"in stock";"UYU 515";"x";"{FOTO}/P000950-1.jpg?2017";"UYU 361";1\r\n'
    f'161;"Leche CONAPROLE Fresca Entera Sachet 1 L";"";"in stock";"UYU 45,20";"x";"{FOTO}/P000161-3.jpg?2026";;1\r\n'
    f'12043;"Aceite CASTROL 2T 946 ml";"";"in stock";"USD 18";"x";"{FOTO}/P012043-1.jpg?1";;1\r\n'
    f'4015;"Pan Tortuga con Sésamo TIENDA INGLESA";"";"in stock";"UYU";"x";"https://otro.example/robo.jpg";;1\r\n'
    f'0777;"Dulce de Leche LAPATAIA 450 g";"";"out of stock";"UYU 189";"x";"{FOTO}/../../x.jpg";;1\r\n'
    f'370;"Repetido, se ignora";"";"in stock";"UYU 1";"x";"";;1\r\n'
    ';"Sin SKU, se ignora";"";"in stock";"UYU 1";"x";"";;1\r\n'
)


def _catalogo() -> ti.Catalogo:
    return ti.leer_catalogo(io.StringIO(FEED, newline=""), datetime(2026, 12, 3, tzinfo=timezone.utc))


# ── Lectura del feed ──────────────────────────────────────────────────────────

def test_lee_solo_lo_que_importa_del_feed():
    cat = _catalogo()
    assert [p.sku for p in cat.productos] == ["370", "851", "950", "161", "12043", "4015", "777"]
    leche = cat.por_sku["370"]
    assert (leche.nombre, leche.moneda, leche.precio, leche.oferta) == ("Leche Chocolatada COLET 1 L", "UYU", 118.0, None)
    # El link de la foto sin el «,Nombre-Del-Producto-» del final.
    assert leche.foto == "P000370-1.jpg?20230503164232"
    assert cat.por_sku["950"].oferta == 361.0
    assert cat.por_sku["161"].precio == 45.2           # coma decimal
    assert cat.por_sku["12043"].moneda == "USD"
    assert (cat.por_sku["4015"].moneda, cat.por_sku["4015"].precio) == ("UYU", None)  # «UYU» sin número
    assert cat.por_sku["777"].sku == "777"              # sin ceros adelante


def test_una_foto_de_otro_lado_o_con_ruta_rara_no_se_usa():
    cat = _catalogo()
    assert cat.por_sku["4015"].foto is None   # otro servidor
    assert cat.por_sku["777"].foto is None    # «../../x.jpg»
    assert ti.url_de_foto(None, ti.FOTO_GRANDE) is None
    assert ti.url_de_foto("P000370-1.jpg?2023", ti.FOTO_CHICA) == \
        "https://prod-resize.tiendainglesa.com.uy/images/small/P000370-1.jpg?2023"


def test_si_el_feed_cambia_de_columnas_avisa():
    with pytest.raises(ti.ErrorDeCatalogo, match="image_link"):
        ti.leer_catalogo(io.StringIO("id;title;price;sale_price\r\n1;a;UYU 1;\r\n"))
    with pytest.raises(ti.ErrorDeCatalogo):
        ti.leer_catalogo(io.StringIO(""))


def test_precios():
    assert ti.leer_precio("UYU 118") == ("UYU", 118.0)
    assert ti.leer_precio("UYU 1.234,50") == ("UYU", 1234.5)
    assert ti.leer_precio("usd 9") == ("USD", 9.0)
    assert ti.leer_precio("") == ("", None)
    assert ti.leer_precio("gratis") == ("", None)


# ── Buscar ────────────────────────────────────────────────────────────────────

def test_busca_por_palabras_sin_importar_tildes_ni_mayusculas():
    cat = _catalogo()
    r = ti.buscar(cat, "LECHE")
    # Primero las que empiezan con «leche»; «Dulce de Leche» después.
    assert [i["sku"] for i in r["items"]] == ["370", "161", "777"]
    assert ti.buscar(cat, "sesamo tienda")["items"][0]["sku"] == "4015"
    assert ti.buscar(cat, "leche conaprole")["total"] == 1
    assert ti.buscar(cat, "nada que ver")["total"] == 0
    item = ti.buscar(cat, "chocolatada")["items"][0]
    assert item["foto_chica"].startswith("https://prod-resize.tiendainglesa.com.uy/images/small/")
    assert item["foto_grande"].startswith("https://prod-resize.tiendainglesa.com.uy/images/large/")
    assert r["actualizado"].startswith("2026-12-03") and r["total_catalogo"] == 7


def test_una_letra_sola_no_trae_el_catalogo_entero():
    with pytest.raises(ValueError):
        ti.buscar(_catalogo(), "a")
    with pytest.raises(ValueError):
        ti.buscar(_catalogo(), " ; ")


def test_un_sku_o_una_lista_pegada_de_un_excel():
    cat = _catalogo()
    assert [i["sku"] for i in ti.buscar(cat, "950")["items"]] == ["950"]
    r = ti.buscar(cat, "851\n0370\t99999\n950, 851")
    assert [i["sku"] for i in r["items"]] == ["851", "370", "950"]   # en el orden pegado, sin repetir
    assert r["no_encontrados"] == ["99999"] and r["cantidad_no_encontrados"] == 1
    with pytest.raises(ValueError, match="hasta"):
        ti.buscar(cat, " ".join(str(n) for n in range(ti.TOPE_SKUS + 1)))


def test_trae_de_a_15():
    filas = "".join(f'{n};"Galleta numero {n}";"";"in stock";"UYU {n}";"x";"{FOTO}/P{n:06d}-1.jpg?1";;1\r\n'
                    for n in range(1, 41))
    cat = ti.leer_catalogo(io.StringIO(FEED.split("\r\n")[0] + "\r\n" + filas, newline=""))
    p1, p3 = ti.buscar(cat, "galleta", 1), ti.buscar(cat, "galleta", 3)
    assert p1["total"] == 40 and p1["por_pagina"] == 15
    assert len(p1["items"]) == 15 and len(ti.buscar(cat, "galleta", 2)["items"]) == 15 and len(p3["items"]) == 10
    assert ti.buscar(cat, "galleta", 4)["items"] == []
    vistos = [i["sku"] for n in (1, 2, 3) for i in ti.buscar(cat, "galleta", n)["items"]]
    assert len(set(vistos)) == 40


# ── El catálogo en memoria: se baja al buscar, se renueva cada 6 horas ────────

@pytest.fixture
def reloj(monkeypatch):
    ahora = {"t": 1000.0}
    bajadas = {"n": 0, "falla": False}

    def descargar():
        bajadas["n"] += 1
        if bajadas["falla"]:
            raise ti.ErrorDeCatalogo("no respondió")
        return _catalogo()

    ti._olvidar()
    monkeypatch.setattr(ti, "_reloj", lambda: ahora["t"])
    monkeypatch.setattr(ti, "_descargar", descargar)
    yield ahora, bajadas
    ti._olvidar()


def test_no_baja_nada_hasta_que_alguien_busca_y_despues_usa_el_que_tiene(reloj):
    ahora, bajadas = reloj

    async def probar():
        assert bajadas["n"] == 0
        a = await ti.catalogo()
        b = await ti.catalogo()
        ahora["t"] += ti.VIGENCIA_SEG - 1
        c = await ti.catalogo()
        return a, b, c

    a, b, c = asyncio.run(probar())
    assert a is b is c and bajadas["n"] == 1


def test_a_las_6_horas_contesta_con_el_que_tiene_y_lo_renueva_atras(reloj):
    ahora, bajadas = reloj

    async def probar():
        viejo = await ti.catalogo()
        ahora["t"] += ti.VIGENCIA_SEG
        mientras = await ti.catalogo()          # no espera la bajada
        await asyncio.sleep(0.05)
        await ti._renovando
        despues = await ti.catalogo()
        return viejo, mientras, despues

    viejo, mientras, despues = asyncio.run(probar())
    assert mientras is viejo and despues is not viejo and bajadas["n"] == 2


def test_si_la_renovacion_falla_sigue_con_el_anterior_y_no_reintenta_en_cada_busqueda(reloj):
    ahora, bajadas = reloj

    async def probar():
        viejo = await ti.catalogo()
        bajadas["falla"] = True
        ahora["t"] += ti.VIGENCIA_SEG
        await ti.catalogo()
        await asyncio.sleep(0.05)
        await ti._renovando
        for _ in range(5):
            assert await ti.catalogo() is viejo
            await asyncio.sleep(0)
        return bajadas["n"]

    assert asyncio.run(probar()) == 2


def test_si_la_primera_bajada_falla_avisa_y_espera_antes_de_reintentar(reloj):
    ahora, bajadas = reloj
    bajadas["falla"] = True

    async def probar():
        for _ in range(3):
            with pytest.raises(ti.ErrorDeCatalogo):
                await ti.catalogo()
        ahora["t"] += ti.ESPERA_TRAS_FALLO_SEG
        bajadas["falla"] = False
        return await ti.catalogo()

    assert asyncio.run(probar()).por_sku["370"] and bajadas["n"] == 2


def test_un_catalogo_chico_es_un_feed_roto(monkeypatch):
    class Respuesta:
        raw = io.BytesIO(FEED.encode("utf-8"))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            pass

    monkeypatch.setattr(ti.requests, "get", lambda *a, **k: Respuesta())
    with pytest.raises(ti.ErrorDeCatalogo, match="solo 7"):
        ti.descargar_catalogo()
    monkeypatch.setattr(ti, "MINIMO_PRODUCTOS", 5)
    Respuesta.raw = io.BytesIO(FEED.encode("utf-8"))
    assert len(ti.descargar_catalogo().productos) == 7


# ── Fotos ─────────────────────────────────────────────────────────────────────

def test_el_zip_tiene_una_foto_por_sku_y_avisa_las_que_faltan():
    cat = _catalogo()
    pedidas = []

    def bajar(url):
        pedidas.append(url)
        return None if "P000851" in url else b"\xff\xd8foto"

    hallados, _ = ti.resultados(cat, "370 851 4015")
    with zipfile.ZipFile(io.BytesIO(ti.armar_zip(hallados, bajar))) as z:
        assert sorted(z.namelist()) == ["370.jpg", "sin foto.txt"]
        assert z.read("370.jpg") == b"\xff\xd8foto"
        faltan = z.read("sin foto.txt").decode()
    assert "851\tTrapo Rejilla" in faltan and "4015\tPan Tortuga" in faltan
    # Solo se piden fotos al servidor de fotos de Tienda Inglesa (4015 no tiene).
    assert sorted(pedidas) == sorted(f"{FOTO}/{cat.por_sku[s].foto}" for s in ("370", "851"))


def test_las_fotos_se_piden_con_nombre_propio_porque_cloudflare_rechaza_el_de_python():
    pedidos = []

    class Sesion:
        def get(self, url, **k):
            pedidos.append(k.get("headers", {}).get("User-Agent", ""))
            return SimpleNamespace(status_code=200, headers={"Content-Type": "image/jpeg"}, content=b"\xff\xd8")

    assert ti.bajar_foto(f"{FOTO}/P000370-1.jpg", Sesion()) == b"\xff\xd8"
    assert pedidos and pedidos[0] and "python-requests" not in pedidos[0]
    no_es_foto = SimpleNamespace(status_code=403, headers={"Content-Type": "text/html"}, content=b"<html>")
    assert ti.bajar_foto("x", SimpleNamespace(get=lambda url, **k: no_es_foto)) is None


def test_el_zip_tiene_tope():
    filas = "".join(f'{n};"Galleta {n}";"";"in stock";"UYU {n}";"x";"{FOTO}/P{n:06d}-1.jpg?1";;1\r\n'
                    for n in range(1, ti.TOPE_ZIP + 51))
    cat = ti.leer_catalogo(io.StringIO(FEED.split("\r\n")[0] + "\r\n" + filas, newline=""))
    pedidas = []
    datos = ti.armar_zip(cat.productos, lambda url: pedidas.append(url) or b"x")
    assert len(pedidas) == ti.TOPE_ZIP
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        assert len(z.namelist()) == ti.TOPE_ZIP


def test_el_zip_se_escribe_a_medida_que_llegan_las_fotos():
    """De a unas pocas: cuando se pide la foto 17, las primeras ya están
    escritas (antes se juntaban las 200 en la memoria y después se copiaban)."""
    filas = "".join(f'{n};"Galleta {n}";"";"in stock";"UYU {n}";"x";"{FOTO}/P{n:06d}-1.jpg?1";;1\r\n'
                    for n in range(1, 41))
    cat = ti.leer_catalogo(io.StringIO(FEED.split("\r\n")[0] + "\r\n" + filas, newline=""))
    salida = io.BytesIO()
    escrito_al_pedir = []

    def bajar(url):
        escrito_al_pedir.append(salida.tell())
        return b"x" * 1000

    ti.escribir_zip(cat.productos, salida, bajar)
    assert len(escrito_al_pedir) == 40
    assert sorted(escrito_al_pedir)[ti._FOTOS_POR_VEZ] >= 1000 * ti._FOTOS_POR_VEZ
    with zipfile.ZipFile(io.BytesIO(salida.getvalue())) as z:
        assert len(z.namelist()) == 40


# ── La API: con el permiso de Buscar precios ──────────────────────────────────

def _cliente(app, permisos):
    from app.core.deps import get_current_user

    usuario = SimpleNamespace(id=1, is_superuser=False, es_externo=False, permissions=list(permisos))
    app.dependency_overrides[get_current_user] = lambda: usuario
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba/api/v1")


def test_la_api_busca_de_a_15_y_pide_el_permiso_de_productos_ti(reloj, monkeypatch):
    from app.core.deps import get_current_user
    from app.main import app

    async def probar():
        try:
            async with _cliente(app, ["precios.productos_ti"]) as c:
                r = await c.post("/productos-ti/buscar", json={"q": "leche"})
                assert r.status_code == 200, r.text
                assert [i["sku"] for i in r.json()["items"]] == ["370", "161", "777"]
                assert (await c.post("/productos-ti/buscar", json={"q": "a"})).status_code == 400

                monkeypatch.setattr(ti, "bajar_foto", lambda url, sesion=None: b"\xff\xd8" if "P000370" in url else None)
                antes = set(Path(tempfile.gettempdir()).glob("fotos-ti-*.zip"))
                r = await c.post("/productos-ti/fotos", json={"q": "370"})
                assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
                assert 'filename="fotos-tienda-inglesa.zip"' in r.headers["content-disposition"]
                with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                    assert z.read("370.jpg") == b"\xff\xd8"
                # El archivo temporal se borró al mandarlo.
                assert set(Path(tempfile.gettempdir()).glob("fotos-ti-*.zip")) <= antes
                r = await c.get("/productos-ti/foto/370")
                assert r.status_code == 200 and 'filename="370.jpg"' in r.headers["content-disposition"]
                assert (await c.get("/productos-ti/foto/4015")).status_code == 404
            # Con Buscar precios solo ya no alcanza (03/12/2026: cada pantalla con su casilla).
            for otros in (["calendario.view"], ["precios.search"]):
                async with _cliente(app, otros) as c:
                    assert (await c.post("/productos-ti/buscar", json={"q": "leche"})).status_code == 403
                    assert (await c.post("/productos-ti/fotos", json={"q": "370"})).status_code == 403
        finally:
            app.dependency_overrides.pop(get_current_user, None)

    asyncio.run(probar())


def test_si_el_feed_no_responde_la_api_lo_dice(reloj):
    from app.core.deps import get_current_user
    from app.main import app

    _, bajadas = reloj
    bajadas["falla"] = True

    async def probar():
        try:
            async with _cliente(app, ["precios.productos_ti"]) as c:
                r = await c.post("/productos-ti/buscar", json={"q": "leche"})
                assert r.status_code == 503 and "Probá de nuevo" in r.json()["detail"]
        finally:
            app.dependency_overrides.pop(get_current_user, None)

    asyncio.run(probar())
