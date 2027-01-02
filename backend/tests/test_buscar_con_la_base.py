"""Buscar precios con la base viva (app/services/buscar_con_la_base.py, 31/12/2026).

Ivan: «que cuando tenga que volver a buscar, además de buscar nuevos resultados, pueda contar con la base que ya se
fue guardando». Lo conocido sale al toque, su precio se pone al día yendo directo a cada producto, lo nuevo se suma a
la base y Valentina (la IA) revisa solo lo que nunca juzgó. Todo contra la base de mentira (base_viva_falsa).
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services import base_viva as bv
from app.services import buscar_con_la_base as bcb
from app.services import precios_ia
from app.services.base_viva import ProductoBase, Veredicto
from app.services.scraper import live_search as ls
from app.services.scraper import por_codigo
from app.services.scraper.adapters import ProductRecord
from base_viva_falsa import BaseVivaFalsa

LUNES = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
AHORA = datetime(2026, 12, 31, 14, 0, tzinfo=timezone.utc)
CLASE = "aceite de girasol"
DIMM_LINK = "https://www.dimm.com.uy/aceite-girasol-optimo-900-ml"
DORADO_LINK = "https://www.eldorado.com.uy/aceite-girasol-uruguay-1l/p"


def _p(cadena, codigo, nombre, precio=100.0, **kw) -> ProductoBase:
    return ProductoBase(id=bv.id_de(cadena, codigo), cadena=cadena, codigo=codigo, nombre=nombre, precio=precio,
                        visto_en=kw.pop("visto_en", LUNES), **kw)


def _item(tienda, sku, nombre, precio, sucursal=None, **kw) -> dict:
    return {"tienda": tienda, "nombre": nombre, "precio": precio, "precio_lista": None, "sku": sku, "barcode": None,
            "marca": kw.pop("marca", None), "url": kw.pop("url", f"https://{tienda.lower()}.test/{sku}"),
            "sucursal_id": sucursal, "sucursal_nombre": sucursal, "relevancia": 90.0, "moneda": "UYU",
            "tienda_real": None, **kw}


@pytest.fixture
def falsa():
    base = bv.usar(BaseVivaFalsa())
    yield base
    bv.usar(None)


def correr(corutina):
    return asyncio.run(corutina)


# --------------------------------------------------------------------------- lo puro

def test_id_del_item_con_codigo_con_link_y_sin_nada():
    assert bcb.id_del_item({"tienda": "Ta-Ta", "sku": "123", "url": "x"}) == "Ta-Ta:123"
    sin_codigo = bcb.id_del_item({"tienda": "DIMM", "sku": None, "url": DIMM_LINK})
    assert sin_codigo == bv.id_de("DIMM", bv.codigo_de_link(DIMM_LINK))
    assert bcb.id_del_item({"tienda": "DIMM", "sku": None, "url": ""}) is None


def test_lo_vivo_dice_si_ya_estaba_y_desde_cuando_no_cambia():
    existentes = {"Ta-Ta:1": _p("Ta-Ta", "1", "Aceite Girasol Optimo 900 ml", 100.0,
                                precio_sin_cambios_desde=date(2026, 12, 20))}
    vivos = bcb.marcar_lo_vivo([
        _item("Ta-Ta", "1", "Aceite Girasol Optimo 900 ml", 100.0, sucursal="tatauymontevideo", disponible="si"),
        _item("Ta-Ta", "1", "Aceite Girasol Optimo 900 ml", 95.0, sucursal="tatauyrivera"),
        _item("Ta-Ta", "3", "Aceite Girasol Condesa 900 ml", 90.0),
    ], existentes, AHORA, {"Ta-Ta:1"})
    assert [v["origen"] for v in vivos] == ["base", "base", "nuevo"]
    assert vivos[0]["precio_desde"] == "2026-12-20" and vivos[0]["disponible"] == "si"
    assert vivos[1]["precio_desde"] is None            # en otra sucursal el precio es otro: no se sabe
    assert vivos[2]["disponible"] == "sin dato" and vivos[2]["precio_visto"] == AHORA.isoformat()
    assert all(v["id_base"] for v in vivos)


def test_de_la_base_es_solo_lo_ya_confirmado_para_esta_busqueda(falsa, monkeypatch):
    """Ivan (01/01/2027): «De la base» solo para lo que ya estaba confirmado para esa búsqueda (los conocidos). Lo que
    la base tenía de la semilla o de otra búsqueda y nunca se juzgó para esta dice «Nuevo», con lo que la base sabe de
    su precio."""
    falsa.sembrar([
        _p("Ta-Ta", "1", "Aceite Girasol Optimo 900 ml", 100.0),     # confirmado para esta búsqueda
        _p("Ta-Ta", "3", "Aceite Girasol Condesa 900 ml", 90.0,      # de la semilla: vuelve en vivo
           precio_sin_cambios_desde=date(2026, 12, 20)),
        _p("Mosca", "8", "Aceite Girasol Natura 900 ml", 95.0),      # de la semilla: no vuelve en vivo
    ])
    falsa.vs[("Ta-Ta:1", CLASE, "")] = Veredicto("Ta-Ta:1", CLASE, True)
    monkeypatch.setattr(precios_ia, "filtrar_relevancia_automatica", _ia_que_anota([]))
    lo = correr(bcb.al_empezar("Aceite de girasol", None))
    assert [p.id for p in lo.conocidos] == ["Ta-Ta:1"]
    vivos = [_item("Ta-Ta", "1", "Aceite Girasol Optimo 900 ml", 100.0),
             _item("Ta-Ta", "3", "Aceite Girasol Condesa 900 ml", 90.0)]
    items, _filtro = correr(bcb.al_terminar("Aceite de girasol", vivos, lo, bcb.AlDia()))
    por_id = {it["id_base"]: it for it in items}
    assert {pid: it["origen"] for pid, it in por_id.items()} == {
        "Ta-Ta:1": "base", "Ta-Ta:3": "nuevo", "Mosca:8": "nuevo"}
    assert por_id["Ta-Ta:3"]["precio_desde"] == "2026-12-20"          # lo que la base sabe del precio, igual
    assert por_id["Mosca:8"]["precio_visto"].startswith("2026-12-28")  # el precio guardado, con su fecha


def test_a_la_base_va_la_sucursal_de_referencia_y_la_marca_de_valentina():
    filas = [
        _item("Ta-Ta", "1", "Aceite Girasol 900 ml", 95.0, sucursal="tatauyrivera"),
        _item("Ta-Ta", "1", "Aceite Girasol 900 ml", 99.0, sucursal="tatauymontevideo"),
        _item("Farmacity", "9", "Aceite Girasol 900 ml", 80.0),
    ]
    productos = {p.id: p for p in bcb.productos_de_lo_vivo(filas, AHORA, {"Ta-Ta:1": "Optimo"})}
    assert productos["Ta-Ta:1"].precio == 99.0 and productos["Ta-Ta:1"].marca == "Optimo"
    assert productos["Farmacity:9"].visto_en == AHORA and productos["Farmacity:9"].marca is None


def test_el_precio_al_dia_lleva_la_historia():
    viejo = _p("Farmacity", "9", "Aceite", 80.0)
    igual = bcb.con_precio_al_dia(viejo, SimpleNamespace(precio=80.0, precio_lista=None, moneda="UYU",
                                                        disponible="si"), AHORA)
    assert igual.precio_sin_cambios_desde == date(2026, 12, 28) and igual.visto_en == AHORA
    cambio = bcb.con_precio_al_dia(viejo, SimpleNamespace(precio=85.0, precio_lista=90.0, moneda="UYU",
                                                         disponible="raro"), AHORA)
    assert cambio.precio == 85.0 and cambio.precio_sin_cambios_desde == date(2026, 12, 31)
    assert cambio.disponible == bv.SIN_DATO


# --------------------------------------------------------------------------- poner al día, yendo directo

def test_por_codigo_de_a_muchos_en_la_sucursal_de_referencia():
    productos = [_p("Ta-Ta", "1", "A"), _p("Ta-Ta", "2", "B"), _p("Ta-Ta", "3", "C"), _p("Farmacity", "9", "D")]
    pedidos = []

    def consultar(sitio, pares):
        pedidos.append((sitio, sorted(pares)))
        rec = lambda c: ProductRecord(tienda=sitio, url="", nombre="x", precio=50.0, sku=c)  # noqa: E731
        if sitio == "Ta-Ta":
            return {("1", "tatauymontevideo"): rec("1"), ("2", "tatauymontevideo"): None,
                    ("3", "tatauymontevideo"): por_codigo.EN_OTRA_SUCURSAL}
        return {("9", None): rec("9")}

    salida = bcb.poner_al_dia_bloqueante(productos, time.monotonic() + 5, consultar=consultar)
    assert sorted(pedidos) == [("Farmacity", [("9", None)]),
                               ("Ta-Ta", [("1", "tatauymontevideo"), ("2", "tatauymontevideo"),
                                          ("3", "tatauymontevideo")])]   # un pedido por sitio
    assert salida["Ta-Ta:1"].precio == 50.0 and salida["Farmacity:9"].precio == 50.0
    assert salida["Ta-Ta:2"] == bcb.MUERTO          # no está en ninguna sucursal
    assert "Ta-Ta:3" not in salida                  # está en otra sucursal: queda con lo guardado


def test_por_link_de_a_uno_con_tope_y_sin_insistir():
    dimm = [_p("DIMM", f"u:{n}", f"Aceite {n}", link=f"https://www.dimm.com.uy/{n}") for n in range(30)]
    leidos = []

    def leer_link(tienda, url):
        leidos.append(url)
        n = int(url.rsplit("/", 1)[1])
        if n == 0:
            return []                                # ya no es la página de un producto
        return [ProductRecord(tienda=tienda, url=url, nombre="x", precio=10.0 + n, sku=f"u:{n}")]

    salida = bcb.poner_al_dia_bloqueante(dimm, time.monotonic() + 5, leer_link=leer_link, pausa=0)
    assert len(leidos) == bcb.TOPE_POR_LINK and salida["DIMM:u:0"] == bcb.MUERTO
    assert salida["DIMM:u:5"].precio == 15.0

    leidos.clear()

    def no_contesta(tienda, url):
        leidos.append(url)
        raise TimeoutError("no contestó")

    assert bcb.poner_al_dia_bloqueante(dimm, time.monotonic() + 5, leer_link=no_contesta, pausa=0) == {}
    assert len(leidos) == bcb.FALLAS_SEGUIDAS      # deja de pedirle a un sitio que no contesta


def test_con_el_tiempo_vencido_no_pide_nada_y_saltea_lo_que_no_se_lee_directo():
    pedidos = []
    productos = [_p("Ta-Ta", "1", "A"), _p("LOi", "7", "B"), _p("Super en Casa", "8", "C", link="https://x"),
                 _p("Farmacity", "9", "D", link_muerto=True)]
    assert bcb.poner_al_dia_bloqueante(productos, time.monotonic() - 1,
                                       consultar=lambda s, p: pedidos.append(s) or {}) == {}
    assert pedidos == []
    assert [bcb.como_se_pone_al_dia(p) for p in productos] == ["codigo", None, None, None]


def test_poner_al_dia_no_espera_mas_que_el_presupuesto(monkeypatch):
    monkeypatch.setattr(bcb, "MARGEN_S", 0.0)

    def lento(productos, hasta):
        time.sleep(1.5)
        return {"Farmacity:9": ProductRecord(tienda="Farmacity", url="", nombre="x", precio=1.0)}

    # (asyncio.run espera al hilo al cerrar; en la ruta, la búsqueda sigue sin esperarlo.)
    al_dia = correr(bcb.poner_al_dia([_p("Farmacity", "9", "D")], presupuesto=0.2, leer=lento))
    assert al_dia.productos == {} and not al_dia.a_tiempo and al_dia.segundos < 1.0


# --------------------------------------------------------------------------- la IA, solo con lo que no se juzgó

def _ia_que_anota(llamadas, sirve=lambda nombre: "soja" not in nombre.lower(), falla=False):
    async def filtro(termino, items, db=None, user_id=None, *, decisiones=None):
        llamadas.append([it["nombre"] for it in items])
        if falla:
            raise RuntimeError("la IA no contestó")
        mantener = [i for i, it in enumerate(items) if sirve(it["nombre"])]
        for it in items if decisiones is not None else ():
            decisiones[(it["tienda"], it["nombre"])] = {"mantener": sirve(it["nombre"]), "marca": "Optimo"}
        return {"indices_mantener": mantener, "conteo_por_marca": {"Optimo": len(mantener)}, "fallo_parcial": False}
    return filtro


def test_lo_ya_juzgado_no_va_a_la_ia(falsa, monkeypatch):
    falsa.vs.update({v.clave: v for v in [
        Veredicto("Ta-Ta:1", CLASE, True), Veredicto("Ta-Ta:4", CLASE, False)]})
    llamadas = []
    monkeypatch.setattr(precios_ia, "filtrar_relevancia_automatica", _ia_que_anota(llamadas))
    items = [
        _item("Ta-Ta", "1", "Aceite Girasol Optimo", 100.0, sucursal="a", marca="Optimo"),
        _item("Ta-Ta", "1", "Aceite Girasol Optimo", 100.0, sucursal="b", marca="Optimo"),
        _item("Ta-Ta", "4", "Aceite Girasol Rancio", 50.0),
        _item("Ta-Ta", "2", "Aceite de Soja Optimo", 70.0),
        _item("Ta-Ta", "3", "Aceite Girasol Condesa", 90.0),
    ]
    r = correr(bcb.filtrar_con_veredictos("Aceite de Girasol", items))
    assert llamadas == [["Aceite de Soja Optimo", "Aceite Girasol Condesa"]]
    assert r["indices_mantener"] == [0, 1, 4]
    assert r["conteo_por_marca"] == {"Optimo": 3}
    assert r["ya_juzgados"] == 3 and r["a_la_ia"] == 2 and r["productos_a_la_ia"] == 2
    assert {(v.producto_id, v.sirve) for v in r["veredictos_nuevos"]} == {("Ta-Ta:2", False), ("Ta-Ta:3", True)}
    assert all(v.clase == CLASE and v.quien == bv.IA for v in r["veredictos_nuevos"])


def test_si_la_ia_falla_solo_lo_suyo_queda_sin_revisar_y_no_se_guarda(falsa, monkeypatch):
    falsa.vs[("Ta-Ta:4", CLASE, "")] = Veredicto("Ta-Ta:4", CLASE, False)
    monkeypatch.setattr(precios_ia, "filtrar_relevancia_automatica", _ia_que_anota([], falla=True))
    items = [_item("Ta-Ta", "4", "Aceite Girasol Rancio", 50.0), _item("Ta-Ta", "2", "Aceite de Soja", 70.0)]
    r = correr(bcb.filtrar_con_veredictos("aceite de girasol", items))
    assert r["indices_mantener"] == [1] and r["fallo_parcial"] and r["sin_revisar"] == 1
    assert r["veredictos_nuevos"] == []


def test_el_filtro_de_valentina_dice_lo_que_decidio_de_cada_producto(monkeypatch):
    """La IA de verdad (con el modelo de mentira): una tanda que vuelve y otra que falla."""
    respuestas = iter([
        json.dumps({"items": {"1": {"mantener": True, "marca": "Optimo"}, "2": {"mantener": False, "marca": None}}}),
        "esto no es JSON",
    ])

    async def ask(system, prompt, max_tokens=800, **_k):
        return next(respuestas), 100, 20

    monkeypatch.setattr(precios_ia, "_ask_claude", ask)
    monkeypatch.setattr(precios_ia, "_AUTO_FILTRO_MAX_POR_TANDA", 2)
    monkeypatch.setattr(precios_ia, "_TANDA_CONCURRENCY", 1)
    items = [_item("Ta-Ta", "1", "Aceite Girasol Optimo", 1.0), _item("Ta-Ta", "2", "Aceite Soja", 1.0),
             _item("Ta-Ta", "3", "Aceite Girasol Condesa", 1.0)]
    decisiones: dict = {}
    r = correr(precios_ia.filtrar_relevancia_automatica("aceite de girasol", items, decisiones=decisiones))
    assert decisiones == {("Ta-Ta", "Aceite Girasol Optimo"): {"mantener": True, "marca": "Optimo"},
                          ("Ta-Ta", "Aceite Soja"): {"mantener": False, "marca": None}}
    assert 0 in r["indices_mantener"] and 2 in r["indices_mantener"] and r["fallo_parcial"]


# --------------------------------------------------------------------------- la búsqueda entera, por la ruta

def _sembrar(falsa):
    falsa.sembrar([
        _p("Ta-Ta", "1", "Aceite Girasol Optimo 900 ml", 100.0, marca="Optimo"),
        _p("DIMM", bv.codigo_de_link(DIMM_LINK), "Aceite Girasol Optimo 900 ml", 120.0, link=DIMM_LINK),
        _p("ElDorado", "7", "Aceite Girasol Uruguay 1 l", 110.0, link=DORADO_LINK),
    ])
    falsa.vs.update({v.clave: v for v in [
        Veredicto("Ta-Ta:1", CLASE, True), Veredicto(bv.id_de("DIMM", bv.codigo_de_link(DIMM_LINK)), CLASE, True)]})


def _cliente(monkeypatch, demora_cadenas=0.3, demora_al_dia=0.05, ia=None):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    from app.api.routes import precios
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    class SesionFalsa:
        def add(self, _fila):
            pass

        async def commit(self):
            pass

        async def rollback(self):
            pass

        async def execute(self, *_a, **_k):
            raise RuntimeError("sin base en esta prueba")

    async def db_falsa():
        yield SesionFalsa()

    async def usuario():
        return SimpleNamespace(id=7, is_superuser=False, is_active=True, permissions=["precios.search"], mundos=[])

    def cadena(registros):
        def buscar(*_):
            time.sleep(demora_cadenas)
            return registros
        return buscar

    tata = [
        ProductRecord(tienda="Ta-Ta", url="https://tata.test/1", nombre="Aceite Girasol Optimo 900 ml", precio=105.0,
                      sku="1", sucursal_id="tatauymontevideo", sucursal_nombre="Montevideo", disponible="si"),
        ProductRecord(tienda="Ta-Ta", url="https://tata.test/1", nombre="Aceite Girasol Optimo 900 ml", precio=99.0,
                      sku="1", sucursal_id="tatauyrivera", sucursal_nombre="Rivera"),
        ProductRecord(tienda="Ta-Ta", url="https://tata.test/2", nombre="Aceite de Soja Optimo 900 ml", precio=70.0,
                      sku="2"),
        ProductRecord(tienda="Ta-Ta", url="https://tata.test/3", nombre="Aceite Girasol Condesa 900 ml", precio=90.0,
                      sku="3"),
    ]
    monkeypatch.setattr(ls, "_tareas_disponibles", lambda term, cache_dir: {
        "Ta-Ta": (cadena(tata), (term,)), "FarmaShop": (cadena([]), (term,))})
    ls._cache.clear()

    def leer(productos, hasta):
        time.sleep(demora_al_dia)
        salida = {}
        for p in productos:
            if p.cadena == "DIMM":
                salida[p.id] = ProductRecord(tienda="DIMM", url=p.link, nombre=p.nombre, precio=118.0,
                                             disponible="si")
            elif p.cadena == "ElDorado":
                salida[p.id] = bcb.MUERTO
        return salida

    monkeypatch.setattr(bcb, "poner_al_dia_bloqueante", leer)

    async def sin_sinonimos(*_a, **_k):
        return []

    llamadas: list = []
    monkeypatch.setattr(precios_ia, "generar_sinonimos_busqueda", sin_sinonimos)
    monkeypatch.setattr(precios_ia, "filtrar_relevancia_automatica", ia or _ia_que_anota(llamadas))
    limiter.reset()
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(precios.router)
    app.dependency_overrides[get_db] = db_falsa
    app.dependency_overrides[get_current_user] = usuario
    return TestClient(app), llamadas


def _buscar(cliente):
    r = cliente.get("/precios/buscar-vivo-stream",
                    params={"q": "Aceite de girasol", "cadenas": "Ta-Ta,FarmaShop,DIMM,ElDorado"})
    assert r.status_code == 200, r.text
    return [json.loads(linea[6:]) for linea in r.text.splitlines() if linea.startswith("data: ")]


def test_la_busqueda_muestra_lo_conocido_al_toque_y_la_ia_mira_solo_lo_nuevo(falsa, monkeypatch):
    _sembrar(falsa)
    cliente, llamadas = _cliente(monkeypatch)
    eventos = _buscar(cliente)

    # 1. Lo conocido sale primero, antes que cualquier cadena, marcado «de la base» y con la fecha de su precio.
    primero = eventos[0]
    assert primero["base"] is True and primero["clase"] == CLASE
    assert {it["id_base"] for it in primero["items"]} == {"Ta-Ta:1", bv.id_de("DIMM", bv.codigo_de_link(DIMM_LINK))}
    assert all(it["origen"] == "base" and it["precio_visto"].startswith("2026-12-28") for it in primero["items"])

    # 2. La puesta al día directa: el precio de ahora de DIMM y el link muerto de El Dorado.
    al_dia = next(e for e in eventos if e.get("base_al_dia"))
    assert [it["precio"] for it in al_dia["items"]] == [118.0] and al_dia["muertos"] == ["ElDorado:7"]

    # 3. Al final: lo de las cadenas más lo de la base que no vino en vivo; sin la soja ni el link muerto.
    fin = eventos[-1]
    assert fin["done"] is True
    por_nombre = {(it["tienda"], it["nombre"], it.get("sucursal_id")): it for it in fin["items_filtrados"]}
    assert set(por_nombre) == {
        ("Ta-Ta", "Aceite Girasol Optimo 900 ml", "tatauymontevideo"),
        ("Ta-Ta", "Aceite Girasol Optimo 900 ml", "tatauyrivera"),
        ("Ta-Ta", "Aceite Girasol Condesa 900 ml", None),
        ("DIMM", "Aceite Girasol Optimo 900 ml", None),
    }
    assert por_nombre[("Ta-Ta", "Aceite Girasol Optimo 900 ml", "tatauymontevideo")]["origen"] == "base"
    assert por_nombre[("Ta-Ta", "Aceite Girasol Optimo 900 ml", "tatauymontevideo")]["disponible"] == "si"
    assert por_nombre[("Ta-Ta", "Aceite Girasol Condesa 900 ml", None)]["origen"] == "nuevo"
    assert por_nombre[("DIMM", "Aceite Girasol Optimo 900 ml", None)]["precio"] == 118.0
    # 4. Valentina miró solo lo que nunca juzgó (ni lo conocido de Ta-Ta ni el de DIMM).
    assert llamadas == [["Aceite de Soja Optimo 900 ml", "Aceite Girasol Condesa 900 ml"]]
    assert fin["base"]["conocidos"] == 2 and fin["base"]["ya_juzgados"] == 3 and fin["base"]["a_la_ia"] == 2
    assert fin["base"]["al_dia"] == 1 and fin["base"]["links_muertos"] == 1 and fin["base"]["guardado"]

    # 5. Lo que quedó en la base: lo nuevo, el precio de ahora, el link muerto y los veredictos.
    assert falsa.productos["Ta-Ta:1"].precio == 105.0            # la sucursal de referencia
    assert falsa.productos["Ta-Ta:3"].marca == "Optimo"          # la marca que dijo Valentina
    assert falsa.productos["Ta-Ta:2"].nombre == "Aceite de Soja Optimo 900 ml"
    assert falsa.productos["ElDorado:7"].link_muerto
    assert falsa.vs[("Ta-Ta:2", CLASE, "")].sirve is False and falsa.vs[("Ta-Ta:3", CLASE, "")].sirve is True
    ls._cache.clear()


def test_la_misma_busqueda_otra_vez_no_le_pregunta_nada_a_la_ia(falsa, monkeypatch):
    _sembrar(falsa)
    cliente, llamadas = _cliente(monkeypatch)
    _buscar(cliente)
    ls._cache.clear()
    llamadas.clear()
    eventos = _buscar(cliente)
    assert llamadas == []                                        # todo tenía veredicto
    assert len(eventos[0]["items"]) == 3                         # ahora el Condesa también es conocido
    fin = eventos[-1]
    assert fin["base"]["a_la_ia"] == 0 and fin["base"]["nuevos"] == 0
    assert {it["origen"] for it in fin["items_filtrados"]} == {"base"}
    ls._cache.clear()


def test_sin_base_la_busqueda_sigue_como_siempre(monkeypatch):
    class Rota:
        def __getattr__(self, _nombre):
            async def falla(*_a, **_k):
                raise RuntimeError("el Drive no contesta")
            return falla

    bv.usar(Rota())
    try:
        cliente, llamadas = _cliente(monkeypatch)
        eventos = _buscar(cliente)
    finally:
        bv.usar(None)
        ls._cache.clear()
    assert not any(e.get("base") is True or e.get("base_al_dia") for e in eventos)   # nada de la base
    fin = eventos[-1]
    assert fin["done"] and len(llamadas) == 1 and len(llamadas[0]) == 4   # la IA revisó todo, como antes
    assert len(fin["items_filtrados"]) == 3 and fin["base"]["guardado"] is False


def test_con_base_viva_0_la_busqueda_es_la_de_antes(falsa, monkeypatch):
    """El interruptor (BASE_VIVA=0, base_viva.encendida): ni se le pregunta a la base, la IA revisa todo como antes de
    la base y ningún producto lleva las etiquetas de la base."""
    _sembrar(falsa)
    monkeypatch.setenv("BASE_VIVA", "0")
    cliente, llamadas = _cliente(monkeypatch)
    try:
        eventos = _buscar(cliente)
    finally:
        ls._cache.clear()
    assert not any(e.get("base") is True or e.get("base_al_dia") for e in eventos)
    assert falsa.llamadas == []                                   # la base ni se tocó
    fin = eventos[-1]
    assert fin["done"] and fin["base"] is None and not fin["fallo_parcial"]
    assert len(llamadas) == 1 and len(llamadas[0]) == 4           # la IA revisó todo lo de las cadenas
    assert len(fin["items_filtrados"]) == 3
    assert not any("origen" in it or "id_base" in it for it in fin["items_filtrados"])


def test_con_la_base_de_verdad_en_memoria(monkeypatch):
    """La misma búsqueda con la base de verdad (base_viva_drive.BaseEnDrive), en memoria y sin Drive."""
    from app.services import base_viva_drive as bvd

    base = bv.usar(bvd.BaseEnDrive(bvd.FijosEnMemoria(), guardar_cada_s=None, cargar_en_hilo=False))
    try:
        dimm = bv.id_de("DIMM", bv.codigo_de_link(DIMM_LINK))
        correr(base.agregar_o_actualizar([
            _p("Ta-Ta", "1", "Aceite Girasol Optimo 900 ml", 100.0, marca="Optimo"),
            _p("DIMM", bv.codigo_de_link(DIMM_LINK), "Aceite Girasol Optimo 900 ml", 120.0, link=DIMM_LINK),
            _p("ElDorado", "7", "Aceite Girasol Uruguay 1 l", 110.0, link=DORADO_LINK),
        ]))
        correr(base.guardar_veredictos([Veredicto("Ta-Ta:1", CLASE, True), Veredicto(dimm, CLASE, True)]))
        cliente, llamadas = _cliente(monkeypatch)
        eventos = _buscar(cliente)
        assert {it["id_base"] for it in eventos[0]["items"]} == {"Ta-Ta:1", dimm}
        assert llamadas == [["Aceite de Soja Optimo 900 ml", "Aceite Girasol Condesa 900 ml"]]
        fin = eventos[-1]
        assert fin["base"]["guardado"] and fin["base"]["links_muertos"] == 1
        assert "ElDorado:7" not in {it.get("id_base") for it in fin["items_filtrados"]}
        assert correr(base.obtener(["ElDorado:7"]))["ElDorado:7"].link_muerto

        ls._cache.clear()
        llamadas.clear()
        otra = _buscar(cliente)
        assert llamadas == [] and len(otra[0]["items"]) == 3      # el Condesa ya es conocido
    finally:
        bv.usar(None)
        ls._cache.clear()
