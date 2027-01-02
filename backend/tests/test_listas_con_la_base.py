"""Las listas de monitoreo con la base viva de productos (app/services/listas_con_la_base.py, 02/01/2027).

Ivan: «quiero una plataforma viva e interconectada». El chequeo de precios de las listas usa la base (va directo al
link o a la página de lo que ya conoce, en vez de buscarlo; a un ítem sin código le da el de la base) y la alimenta
(cada precio que lee, a la base; un link que ya no anda, marcado).

Sin Postgres ni internet: la tanda con una sesión de mentira (WatchlistItem de verdad, sin base de datos) y cadenas
de mentira que cuentan cada pedido. Con la base de mentira (tests/base_viva_falsa.py) y con la de verdad en memoria
(BaseEnDrive sin Drive). La medición de antes y después está en test_la_tanda_con_la_base_pide_menos_y_la_alimenta.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone

import pytest

from app.jobs import catalogo_al_dia as cad
from app.models.watchlist_item import WatchlistItem
from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
from app.services import base_viva as bv
from app.services import base_viva_drive as bvd
from app.services import listas_con_la_base as lcb
from app.services import watchlist_service as ws
from app.services.base_viva import ProductoBase, Veredicto
from app.services.catalogo_competencia import NO_APARECE
from app.services.scraper import live_search as ls
from app.services.scraper import por_codigo as pc
from app.services.scraper.adapters import ProductRecord
from base_viva_falsa import BaseVivaFalsa

AYER = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)


def _p(cadena, codigo, nombre, **kw) -> ProductoBase:
    return ProductoBase(id=bv.id_de(cadena, codigo), cadena=cadena, codigo=codigo, nombre=nombre,
                        visto_en=kw.pop("visto_en", AYER), precio=kw.pop("precio", 100.0), **kw)


def _correr(corrutina):
    return asyncio.run(corrutina)


@pytest.fixture(params=["falsa", "de_verdad"])
def base(request):
    """La base de mentira y la de verdad (en memoria, sin Drive): lo mismo tiene que andar con las dos."""
    b = BaseVivaFalsa() if request.param == "falsa" else bvd.BaseEnDrive(None)
    bv.usar(b)
    yield b
    bv.usar(None)


@pytest.fixture(autouse=True)
def sin_pausas(monkeypatch):
    monkeypatch.setattr(cad, "PAUSA_LINK", 0)
    monkeypatch.setattr(pc, "PAUSA_ENTRE_LOTES", 0)


def _sembrar(productos=(), muertos=(), veredictos=()):
    _correr(bv.agregar_o_actualizar(list(productos)))
    for id_ in muertos:
        _correr(bv.marcar_link_muerto(id_))
    if veredictos:
        _correr(bv.guardar_veredictos(list(veredictos)))


# ── Las cadenas de mentira ────────────────────────────────────────────────────

class Web:
    """Lo que muestra cada link, cada página de Fama, cada búsqueda y cada código. Cuenta los pedidos (un lote de la
    consulta por código cuenta uno) y puede tardar `demora` segundos por pedido."""

    def __init__(self, demora: float = 0.0):
        self.links: dict[str, list[ProductRecord]] = {}
        self.paginas: dict[str, dict] = {}
        self.busquedas: dict[str, list[ProductRecord]] = {}
        self.codigos: dict[tuple[str, str], ProductRecord] = {}
        self.caidas: set[str] = set()
        self.pedidos: Counter = Counter()
        self.por_link: list[str] = []
        self.demora = demora

    def _pedido(self, tipo: str, tienda: str) -> None:
        self.pedidos[tipo] += 1
        if self.demora:
            time.sleep(self.demora)
        if tienda in self.caidas:
            raise ConnectionError(f"{tienda} no contesta")

    def leer_link(self, tienda, url):
        self._pedido("link", tienda)
        self.por_link.append(url)
        return list(self.links.get(url, []))

    def pagina(self, url):
        self._pedido("pagina", "Fama")
        return self.paginas.get(url, NO_APARECE)

    def buscador(self, tienda):
        def buscar(_termino):
            self._pedido("busqueda", tienda)
            return list(self.busquedas.get(tienda, []))
        return buscar

    def consultar(self, sitio, pares, _cache_dir):
        for _ in pc.lotes_de(sitio, pares):
            self._pedido("lote", sitio)
        return {par: self.codigos.get((sitio, par[0])) for par in pares}

    @property
    def total(self) -> int:
        return sum(self.pedidos.values())


@pytest.fixture
def web(monkeypatch):
    w = Web()
    monkeypatch.setattr(ls, "leer_link", w.leer_link)
    monkeypatch.setattr(ws, "leer_link", w.leer_link)
    monkeypatch.setattr(cad, "_pagina_php", w.pagina)
    monkeypatch.setattr(pc, "consultar", w.consultar)
    for tienda in ("DIMM", "Stienda", "Fama", "FarmaShop", "Disco", "Ta-Ta"):
        monkeypatch.setitem(ws._BUSCAR_POR_CADENA, tienda, w.buscador(tienda))
    return w


# ── El escenario: un caso de cada cosa que le puede pasar a un ítem ──────────

@dataclass
class Escenario:
    items: list[dict] = field(default_factory=list)          # lo de cada WatchlistItem
    productos: list[ProductoBase] = field(default_factory=list)
    muertos: list[str] = field(default_factory=list)
    veredictos: list[Veredicto] = field(default_factory=list)
    ti_sku: dict[int, str] = field(default_factory=dict)

    def armar(self) -> list[WatchlistItem]:
        """Ítems nuevos (el chequeo los cambia), como los trae la base de datos."""
        return [WatchlistItem(watchlist_id=1, termino_busqueda="algo", precio_actual=100.0, moneda="UYU", **d)
                for d in self.items]

    def filas(self) -> list[dict]:
        return [lcb.fila_de(it, self.ti_sku.get(it.id)) for it in self.armar()]


DIMM, STIENDA, FAMA = ls.FENICIO["DIMM"], ls.FENICIO["Stienda"], ls.FAMA_BASE
CASOS = ("link_nuevo", "sin_codigo", "fama", "muerto_en_la_base", "ya_no_esta", "farmashop_sin_codigo",
         "confirmado", "disco_referencia", "tata_otra_sucursal")


def escenario(web: Web, k: int = 1) -> Escenario:
    """`k` ítems de cada caso (CASOS), con lo que tiene la base y lo que muestran las cadenas.

    - link_nuevo: DIMM con código; el link del ítem ya no anda y la base tiene el nuevo (de la semilla del lunes).
    - sin_codigo: Stienda sin código (de antes del 07/12/2026); la base lo tiene con el mismo nombre y link.
    - fama: Fama con código; la base tiene su página.
    - muerto_en_la_base: DIMM; la base ya sabe que su link no anda; la búsqueda lo trae en otro link.
    - ya_no_esta: DIMM; la base tiene su link, pero ya no lleva al producto y la búsqueda no lo trae.
    - farmashop_sin_codigo: FarmaShop sin código; la base tiene su código (se consulta en lote).
    - confirmado: Stienda sin código y con otro nombre; la base lo dio por equivalente a su SKU de Tienda (mismo link).
    - disco_referencia: Disco en la sucursal de referencia, en lote (no cambia; su precio va a la base).
    - tata_otra_sucursal: Ta-Ta en otra sucursal, en lote (su precio no va a la base).
    """
    e = Escenario()
    n = 0

    def item(caso, **d):
        nonlocal n
        n += 1
        e.items.append({"id": n, "nombre": d.pop("nombre", f"{caso} {n}"), **d})
        return n

    for j in range(k):
        # link_nuevo
        viejo, nuevo = f"{DIMM}/viejo-{j}", f"{DIMM}/nuevo-{j}"
        rec = ProductRecord(tienda="DIMM", url=nuevo, nombre=f"Licuadora {j}", precio=110.0, sku=f"D1{j}",
                            disponible="si")
        item("link_nuevo", tienda="DIMM", sku=f"D1{j}", url=viejo, nombre=f"Licuadora {j}")
        e.productos.append(_p("DIMM", f"D1{j}", f"Licuadora {j}", link=nuevo))
        web.links[viejo], web.links[nuevo] = [], [rec]
        web.busquedas.setdefault("DIMM", []).append(rec)

        # sin_codigo
        link = f"{STIENDA}/parlante-{j}"
        rec = ProductRecord(tienda="Stienda", url=link, nombre=f"Parlante Go {j}", precio=95.0, sku=f"S9{j}")
        item("sin_codigo", tienda="Stienda", sku=None, url=link, nombre=f"Parlante Go {j}")
        e.productos.append(_p("Stienda", f"S9{j}", f"Parlante Go {j}", link=link))
        web.links[link] = [rec]
        web.busquedas.setdefault("Stienda", []).append(rec)

        # fama
        link = f"{FAMA}/catalogo/taladro-{j}"
        item("fama", tienda="Fama", sku=f"F7{j}", url=link, nombre=f"Taladro {j}")
        e.productos.append(_p("Fama", f"F7{j}", f"Taladro {j}", link=link))
        web.paginas[link] = {"sku": f"F7{j}", "nombre": f"Taladro {j}", "precio": 5000.0, "precio_lista": 5500.0,
                             "moneda": "UYU", "disponible": "si"}
        web.busquedas.setdefault("Fama", []).append(
            ProductRecord(tienda="Fama", url=link, nombre=f"Taladro {j}", precio=5000.0, sku=f"F7{j}"))

        # muerto_en_la_base
        viejo, nuevo = f"{DIMM}/batidora-{j}", f"{DIMM}/batidora-nueva-{j}"
        item("muerto_en_la_base", tienda="DIMM", sku=f"D2{j}", url=viejo, nombre=f"Batidora {j}")
        e.productos.append(_p("DIMM", f"D2{j}", f"Batidora {j}", link=viejo))
        e.muertos.append(bv.id_de("DIMM", f"D2{j}"))
        web.links[viejo] = []
        web.busquedas["DIMM"].append(
            ProductRecord(tienda="DIMM", url=nuevo, nombre=f"Batidora {j}", precio=300.0, sku=f"D2{j}"))

        # ya_no_esta
        link = f"{DIMM}/tostadora-{j}"
        item("ya_no_esta", tienda="DIMM", sku=f"D3{j}", url=link, nombre=f"Tostadora {j}")
        e.productos.append(_p("DIMM", f"D3{j}", f"Tostadora {j}", link=link))
        web.links[link] = []

        # farmashop_sin_codigo
        nombre = f"Protector Solar Isdin {j} 50 Ml"
        item("farmashop_sin_codigo", tienda="FarmaShop", sku=None, url=f"https://tienda.farmashop.com.uy/p{j}",
             nombre=nombre)
        e.productos.append(_p("FarmaShop", f"123{j}", nombre, link=f"https://tienda.farmashop.com.uy/p{j}.html"))
        rec = ProductRecord(tienda="FarmaShop", url=f"https://tienda.farmashop.com.uy/p{j}.html", nombre=nombre,
                            precio=900.0, sku=f"123{j}")
        web.codigos[("FarmaShop", f"123{j}")] = rec
        web.busquedas.setdefault("FarmaShop", []).append(rec)

        # confirmado
        link = f"{STIENDA}/auriculares-{j}"
        i = item("confirmado", tienda="Stienda", sku=None, url=link, nombre=f"Producto viejo {j}")
        e.ti_sku[i] = f"TI-{j}"
        e.productos.append(_p("Stienda", f"S8{j}", f"Auriculares Sony {j}", link=link))
        e.veredictos.append(Veredicto(producto_id=bv.id_de("Stienda", f"S8{j}"), clase=f"auriculares sony {j}",
                                      sirve=True, quien=bv.PERSONA, sku_ti=f"TI-{j}"))
        rec = ProductRecord(tienda="Stienda", url=link, nombre=f"Auriculares Sony {j}", precio=2000.0, sku=f"S8{j}")
        web.links[link] = [rec]
        web.busquedas["Stienda"].append(rec)

        # disco_referencia y tata_otra_sucursal (en lote)
        item("disco_referencia", tienda="Disco", sku=f"16039{j}", sucursal_id="101", url="https://www.disco.com.uy/x",
             nombre=f"Coca Cola {j}")
        web.codigos[("GDU", f"16039{j}")] = ProductRecord(tienda="Disco", url="https://www.disco.com.uy/coca",
                                                          nombre=f"Coca Cola {j}", precio=90.0, sku=f"16039{j}",
                                                          sucursal_id="101")
        item("tata_otra_sucursal", tienda="Ta-Ta", sku=f"933{j}", sucursal_id="tatauyrivera", url="https://tata/x",
             nombre=f"Yerba {j}")
        web.codigos[("Ta-Ta", f"933{j}")] = ProductRecord(tienda="Ta-Ta", url="", precio=50.0, sku=f"933{j}",
                                                          sucursal_id="tatauyrivera")
    return e


# ── Una sesión de la base de datos de mentira ────────────────────────────────

class _Resultado:
    rowcount = 0

    def __init__(self, items=(), filas=()):
        self._items, self._filas = list(items), list(filas)

    def scalars(self):
        return self

    def all(self):
        return self._items or self._filas

    def scalar_one_or_none(self):
        return None


class SesionDeMentira:
    """Lo que usa el chequeo de la sesión: la tanda (select de WatchlistItem), las filas de _execute_check y de las
    pistas, la lista de un aviso (ninguna: sin avisos) y los UPDATE y DELETE del principio (nada)."""

    def __init__(self, items: list[WatchlistItem], ti_sku: dict[int, str] | None = None):
        self.items, self.ti_sku, self.agregados = items, ti_sku or {}, []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def execute(self, consulta):
        from sqlalchemy.sql.dml import UpdateBase

        if isinstance(consulta, UpdateBase):   # UPDATE o DELETE
            return _Resultado()
        columnas = consulta.column_descriptions
        if len(columnas) == 1:
            return _Resultado(self.items if columnas[0]["type"] is WatchlistItem else ())
        if len(columnas) == 3:   # las de _execute_check: (id, grupo, sucursal)
            return _Resultado(filas=[(it.id, "GDU" if it.tienda in ("Disco", "Devoto", "Geant") else it.tienda,
                                      "" if it.tienda in ("Disco", "Devoto", "Geant") else it.sucursal_id or "")
                                     for it in self.items])
        return _Resultado(filas=[(it.id, it.tienda, it.sku, it.url, it.nombre, it.sucursal_id, self.ti_sku.get(it.id))
                                 for it in self.items])   # las de las pistas

    def add(self, objeto):
        self.agregados.append(objeto)

    async def commit(self):
        pass

    async def rollback(self):
        pass

    async def refresh(self, _objeto):
        pass


def _tanda(monkeypatch, e: Escenario, pistas) -> tuple[dict, list[WatchlistItem]]:
    items = e.armar()
    monkeypatch.setattr(ws, "AsyncSessionLocal", lambda: SesionDeMentira(items, e.ti_sku))
    hecho = _correr(ws.chequear_tanda([it.id for it in items], None, pistas))
    return hecho, items


def _por_caso(e: Escenario, items: list[WatchlistItem]) -> dict[str, WatchlistItem]:
    return {caso: it for caso, it in zip(CASOS, items)}


# ── Lo puro ──────────────────────────────────────────────────────────────────

def test_la_pista_va_y_vuelve_por_la_entrada_del_proceso_aparte():
    pistas = {7: lcb.Pista("DIMM:1", "1", "https://www.dimm.com.uy/a", lcb.LINK),
              8: lcb.Pista("FarmaShop:2", "2", None, lcb.CODIGO)}
    assert lcb.pistas_de_json(json.loads(json.dumps(lcb.pistas_a_json(pistas)))) == pistas
    assert lcb.pistas_de_json({"x": ["a", "1", None, "link"], "9": ["a", "1", None, "otra cosa"], "10": 3}) == {}
    assert lcb.pistas_de_json(None) == {}


@pytest.mark.parametrize("tienda, sku, sucursal, sirve", [
    ("DIMM", "1", None, True),                  # Fenicio: por el link
    ("DIMM", None, None, True),                 # sin código: por el nombre
    ("Fama", "7", None, True),                  # la página
    ("CoverCompany", "7", None, True),
    ("FarmaShop", "19762", None, False),        # va en lote por su código
    ("FarmaShop", None, None, True),            # sin código: el de la base, en lote
    ("Disco", "160399", "101", False),          # en lote
    ("LOi", "777", None, False),                # ni link ni lote
    ("Super en Casa", "1", "2049-1", False),    # no deja entrar al servidor
    ("Electrohogar", "1", None, False),
])
def test_a_que_items_les_sirve_la_base(tienda, sku, sucursal, sirve):
    assert lcb.puede_usar_la_base({"tienda": tienda, "sku": sku, "sucursal_id": sucursal}) is sirve


def test_la_pista_de_cada_caso():
    dimm = {"id": 1, "tienda": "DIMM", "sku": "1", "url": f"{DIMM}/a"}
    vivo = _p("DIMM", "1", "Licuadora", link=f"{DIMM}/b")
    assert lcb.pista_para(dimm, vivo) == lcb.Pista("DIMM:1", "1", f"{DIMM}/b", lcb.LINK)
    muerto_igual = _p("DIMM", "1", "Licuadora", link=f"{DIMM}/a/", link_muerto=True)
    assert lcb.pista_para(dimm, muerto_igual).como == lcb.MUERTO_EN_LA_BASE   # no se lee el link del ítem
    assert lcb.pista_para(dimm, _p("DIMM", "1", "L", link=f"{DIMM}/c", link_muerto=True)) is None
    assert lcb.pista_para(dimm, _p("DIMM", "1", "L")) is None   # sin link
    fama = {"id": 2, "tienda": "Fama", "sku": "7", "url": f"{FAMA}/x"}
    assert lcb.pista_para(fama, _p("Fama", "7", "T", link=f"{FAMA}/x")).como == lcb.PAGINA
    farma = {"id": 3, "tienda": "FarmaShop", "sku": None, "sucursal_id": None}
    assert lcb.pista_para(farma, _p("FarmaShop", "19762", "P")) == lcb.Pista("FarmaShop:19762", "19762", None,
                                                                          lcb.CODIGO)
    assert lcb.pista_para(farma, _p("FarmaShop", "u:abc", "P")) is None   # la huella de un link no es un código


def test_elegir_por_nombre_el_del_mismo_link_o_el_unico_que_se_llama_igual():
    f = {"tienda": "Stienda", "url": f"{STIENDA}/a", "nombre": "Parlante JBL Go 3"}
    mismo_link = _p("Stienda", "1", "Otro nombre", link=f"{STIENDA}/a")
    igual = _p("Stienda", "2", "parlante  jbl GO 3", link=f"{STIENDA}/b")
    assert lcb.elegir_por_nombre(f, [igual, mismo_link]) == mismo_link
    assert lcb.elegir_por_nombre(f, [igual]) == igual
    assert lcb.elegir_por_nombre(f, [igual, _p("Stienda", "3", "Parlante JBL Go 3")]) is None   # dos: no se sabe
    assert lcb.elegir_por_nombre(f, [_p("DIMM", "2", "Parlante JBL Go 3")]) is None            # otra cadena
    assert lcb.elegir_por_nombre(f, [_p("Stienda", "1", "X", link=f"{STIENDA}/a", link_muerto=True)]) is None


def test_el_precio_que_va_a_la_base_es_el_de_la_sucursal_de_referencia():
    assert lcb.es_de_referencia("Disco", "101") and lcb.es_de_referencia("Ta-Ta", "tatauymontevideo")
    assert not lcb.es_de_referencia("Ta-Ta", "tatauyrivera")
    assert not lcb.es_de_referencia("Disco", None)
    assert lcb.es_de_referencia("DIMM", None)
    assert not lcb.es_de_referencia("Super en Casa", "2049-1")   # un precio por local


def test_al_dia_pone_el_precio_y_no_pisa_el_link_con_el_del_item():
    guardado = _p("Ta-Ta", "1", "Yerba Canarias 1 Kg", link="https://tata/canarias", marca="Canarias",
                  disponible=bv.SI, seccion_ti="Almacén")
    hoy = datetime(2027, 1, 2, 11, 0, tzinfo=timezone.utc)
    leido = _p("Ta-Ta", "1", "yerba del item", link="https://tata/link-del-item", precio=120.0, visto_en=hoy)
    del_lote = lcb.al_dia(guardado, leido, en_la_cadena=False)
    assert (del_lote.precio, del_lote.visto_en, del_lote.link, del_lote.nombre) == (
        120.0, hoy, "https://tata/canarias", "Yerba Canarias 1 Kg")
    assert (del_lote.marca, del_lote.seccion_ti, del_lote.disponible) == ("Canarias", "Almacén", bv.SI)
    de_la_cadena = lcb.al_dia(guardado, leido, en_la_cadena=True)
    assert (de_la_cadena.link, de_la_cadena.nombre) == ("https://tata/link-del-item", "yerba del item")
    muerto = lcb.al_dia(_p("Ta-Ta", "1", "Y", link_muerto=True), leido, en_la_cadena=True)
    assert muerto.link_muerto is False   # se leyó: vive
    assert lcb.al_dia(None, leido, en_la_cadena=False) is leido


# ── Usar la base ─────────────────────────────────────────────────────────────

def test_las_pistas_de_la_base(base, web):
    e = escenario(web)
    _sembrar(e.productos, e.muertos, e.veredictos)
    pistas = _correr(lcb.pistas_de(e.filas()))
    por_caso = {caso: pistas.get(n) for n, caso in enumerate(CASOS, start=1)}
    assert por_caso["link_nuevo"] == lcb.Pista("DIMM:D10", "D10", f"{DIMM}/nuevo-0", lcb.LINK)
    assert por_caso["sin_codigo"] == lcb.Pista("Stienda:S90", "S90", f"{STIENDA}/parlante-0", lcb.LINK)
    assert por_caso["fama"].como == lcb.PAGINA
    assert por_caso["muerto_en_la_base"].como == lcb.MUERTO_EN_LA_BASE
    assert por_caso["ya_no_esta"].como == lcb.LINK
    assert por_caso["farmashop_sin_codigo"] == lcb.Pista("FarmaShop:1230", "1230", "https://tienda.farmashop.com.uy/p0.html",
                                                         lcb.CODIGO)
    assert por_caso["confirmado"] == lcb.Pista("Stienda:S80", "S80", f"{STIENDA}/auriculares-0", lcb.LINK)
    assert por_caso["disco_referencia"] is None and por_caso["tata_otra_sucursal"] is None   # van en lote
    assert web.total == 0   # la base está en memoria: ni un pedido a las cadenas


def test_sin_tiempo_para_los_de_sin_codigo_quedan_las_pistas_de_los_de_codigo(web):
    class Lenta(BaseVivaFalsa):
        async def buscar(self, *a, **k):
            await asyncio.sleep(1)
            return []

    bv.usar(Lenta())
    try:
        e = escenario(web)
        _sembrar(e.productos, e.muertos)
        pistas = _correr(lcb.pistas_de(e.filas(), tope_s=0.2))
        assert pistas[1].como == lcb.LINK and pistas[3].como == lcb.PAGINA   # los de código, al toque
        assert 2 not in pistas and 7 not in pistas                          # los de sin código, sin pista
    finally:
        bv.usar(None)


def test_si_la_base_no_contesta_el_chequeo_sigue_sin_pistas(web):
    class Rota(BaseVivaFalsa):
        async def obtener(self, ids):
            raise RuntimeError("rota")

    bv.usar(Rota())
    try:
        assert _correr(lcb.pistas_de(escenario(web).filas())) == {}
    finally:
        bv.usar(None)


def test_ir_directo_si_el_sitio_no_contesta_sigue_como_siempre_y_deja_de_insistir(base, web, monkeypatch):
    monkeypatch.setattr(cad, "FALLAS_SEGUIDAS", 2)
    items = [WatchlistItem(id=i, watchlist_id=1, tienda="DIMM", sku=f"D{i}", url=f"{DIMM}/p{i}", nombre=f"P {i}",
                           termino_busqueda="p", precio_actual=100.0, moneda="UYU") for i in range(1, 5)]
    pistas = {it.id: lcb.Pista(f"DIMM:D{it.id}", f"D{it.id}", it.url, lcb.LINK) for it in items}
    web.caidas.add("DIMM")
    leidos = _correr(ws.leer_con_la_base(items, pistas))
    assert leidos == {1: lcb.FALLO, 2: lcb.FALLO} and web.pedidos["link"] == 2   # a la segunda falla, deja
    # El que falló no vuelve a pedir su link (es el mismo): va a la búsqueda. El que no se leyó, como siempre.
    web.caidas.clear()
    web.busquedas["DIMM"] = [ProductRecord(tienda="DIMM", url=f"{DIMM}/p1", nombre="P 1", precio=80.0, sku="D1")]
    assert _correr(ws.chequear_con_la_base(items[0], pistas[1], lcb.FALLO)).precio == 80.0
    assert web.pedidos["link"] == 2 and web.pedidos["busqueda"] == 1
    _correr(ws.chequear_con_la_base(items[2], pistas[3], None))
    assert web.pedidos["link"] == 3 and web.pedidos["busqueda"] == 2


def test_la_cortesia_espacia_los_pedidos_al_mismo_sitio():
    cortesia = lcb.Cortesia(pausa=0.05)
    momentos: dict[str, list[float]] = {"DIMM": [], "Fama": []}

    async def pedir(sitio):
        async with cortesia.turno(sitio):
            momentos[sitio].append(time.monotonic())

    async def varios():
        await asyncio.gather(*(pedir(s) for s in ("DIMM", "Fama", "DIMM", "Fama", "DIMM")))

    _correr(varios())
    for sitio, ts in momentos.items():
        assert all(b - a >= 0.045 for a, b in zip(ts, ts[1:])), sitio
    assert abs(momentos["DIMM"][0] - momentos["Fama"][0]) < 0.04   # dos sitios distintos, a la vez


# ── La tanda: lo que pide y lo que guarda ────────────────────────────────────

def test_la_tanda_con_la_base_pide_menos_y_la_alimenta(base, web, monkeypatch):
    """La medición: la misma tanda (10 ítems de cada caso) sin la base y con la base, contando los pedidos a las
    cadenas y lo que tarda (cada pedido, 10 ms)."""
    k = 10
    e = escenario(web, k)
    _sembrar(e.productos, e.muertos, e.veredictos)
    web.demora = 0.01

    t0 = time.perf_counter()
    antes, items_antes = _tanda(monkeypatch, e, None)
    s_antes, pedidos_antes = time.perf_counter() - t0, dict(web.pedidos)
    web.pedidos.clear()
    t0 = time.perf_counter()
    pistas = _correr(lcb.pistas_de(e.filas()))
    despues, items_despues = _tanda(monkeypatch, e, pistas)
    guardado = _correr(lcb.alimentar(json.loads(json.dumps(despues))))
    s_despues, pedidos_despues = time.perf_counter() - t0, dict(web.pedidos)
    print(f"\nantes: {sum(pedidos_antes.values())} pedidos {pedidos_antes} en {s_antes:.2f} s"
          f"\ndespués: {sum(pedidos_despues.values())} pedidos {pedidos_despues} en {s_despues:.2f} s")

    # Sin la base, la tanda es la de antes (y no devuelve nada para la base).
    assert set(antes) == {"chequeados", "cambios", "errores", "de_a_lote"}
    # Los mismos precios, con menos pedidos: el link nuevo en vez del viejo más la búsqueda, la página de Fama en
    # vez de la búsqueda, el link muerto sin volver a pedirlo y los de FarmaShop sin código en un lote. Y uno que la
    # búsqueda no encontraba (otro nombre, sin código), con la base sí: el que se dio por equivalente a su SKU.
    for (caso, a), d in zip(_por_caso(e, items_antes).items(), _por_caso(e, items_despues).values()):
        if caso == "confirmado":
            assert (a.precio_actual, d.precio_actual) == (100.0, 2000.0)
        else:
            assert a.precio_actual == d.precio_actual, caso
    assert antes["errores"] == despues["errores"] == 0
    assert pedidos_antes == {"link": 3 * k, "busqueda": 7 * k, "lote": 2}
    assert pedidos_despues == {"link": 4 * k, "pagina": k, "busqueda": 2 * k, "lote": 3}
    assert sum(pedidos_despues.values()) < sum(pedidos_antes.values())
    assert s_despues < s_antes
    assert despues["por_la_base"] == 5 * k

    # Los ítems sin código se quedan con el de la cadena (la próxima vez van por código o en lote).
    por_caso = _por_caso(e, items_despues)
    assert (por_caso["sin_codigo"].sku, por_caso["farmashop_sin_codigo"].sku, por_caso["confirmado"].sku) == (
        "S90", "1230", "S80")
    assert por_caso["sin_codigo"].precio_actual == 95.0 and por_caso["fama"].precio_actual == 5000.0

    # Y la base, al día: el precio y cuándo se vio; Fama con su precio de lista y disponible; el link muerto que
    # apareció en otro link, vivo y con ese link; el que ya no está, muerto; lo de Disco en su sucursal de
    # referencia, sumado; lo de Ta-Ta en otra sucursal, no.
    hay = _correr(bv.obtener(["DIMM:D10", "Fama:F70", "DIMM:D20", "DIMM:D30", "Disco:160390", "Ta-Ta:9330",
                              "FarmaShop:1230"]))
    assert hay["DIMM:D10"].precio == 110.0 and hay["DIMM:D10"].visto_en > AYER and hay["DIMM:D10"].disponible == bv.SI
    assert (hay["Fama:F70"].precio, hay["Fama:F70"].precio_lista, hay["Fama:F70"].disponible) == (5000.0, 5500.0,
                                                                                                   bv.SI)
    assert (hay["DIMM:D20"].precio, hay["DIMM:D20"].link, hay["DIMM:D20"].link_muerto) == (
        300.0, f"{DIMM}/batidora-nueva-0", False)
    assert hay["DIMM:D30"].link_muerto is True and hay["DIMM:D30"].precio == 100.0
    assert hay["Disco:160390"].precio == 90.0 and hay["Disco:160390"].link == "https://www.disco.com.uy/coca"
    assert "Ta-Ta:9330" not in hay
    assert hay["FarmaShop:1230"].precio == 900.0
    assert guardado == {"a_la_base": 7 * k, "muertos": k}


def test_con_base_viva_0_no_hay_pistas_ni_se_guarda_nada(web, monkeypatch):
    monkeypatch.setenv("BASE_VIVA", "0")
    falsa = bv.usar(BaseVivaFalsa())
    try:
        e = escenario(web)
        assert _correr(lcb.pistas_de(e.filas())) == {}
        assert _correr(lcb.alimentar({"para_la_base": [{"tienda": "DIMM", "sku": "1", "nombre": "x", "precio": 1}],
                                      "muertos": [["DIMM:1", None]]})) == {"a_la_base": 0, "muertos": 0}
        assert _correr(ws._pistas_de_la_tanda([1, 2])) is None
        assert falsa.llamadas == []
    finally:
        bv.usar(None)


# ── El chequeo de la mañana entero: la API, el proceso aparte y la base ──────

def _chequeo_de_la_manana(monkeypatch, e: Escenario):
    """_execute_check con cada tanda «aparte»: la entrada y el resultado pasan por JSON, como por el proceso, y la
    tanda corre con el código del trabajo (app/jobs/chequeo_de_precios._hacer). Devuelve las entradas y los ítems."""
    from app.jobs import chequeo_de_precios as trabajo

    items = e.armar()
    entradas = []

    async def correr(nombre, modulo, entrada=None, tope_s=0):
        entrada = json.loads(json.dumps(entrada))
        entradas.append(entrada)
        resultado = await trabajo._hacer(entrada)
        return {"ok": True, "codigo": 0, "resultado": json.loads(json.dumps({"ok": True, **resultado})),
                "segundos": 0}

    async def ninguna():
        return None

    def sin_redis():
        raise RuntimeError("sin Redis")

    monkeypatch.setattr(ws, "AsyncSessionLocal", lambda: SesionDeMentira(items, e.ti_sku))
    monkeypatch.setattr(ws, "EN_PROCESO_APARTE", True)
    monkeypatch.setattr(ws.aparte, "correr", correr)
    monkeypatch.setattr(ws, "get_redis", sin_redis)
    monkeypatch.setattr(ws, "_hay_otra_corrida_pesada", ninguna)
    monkeypatch.setattr(ws, "poner_al_dia_tienda", ninguna)
    monkeypatch.setattr(ws, "TANDA", 5)
    monkeypatch.setattr(ws, "_MINIMO_POR_TANDA", 1)
    assert _correr(ws._execute_check()) is True
    return [x for x in entradas if "tanda" in x], items


def test_el_chequeo_de_la_manana_pasa_las_pistas_a_cada_tanda_y_guarda_lo_que_leyo(base, web, monkeypatch):
    e = escenario(web)
    _sembrar(e.productos, e.muertos, e.veredictos)
    tandas, items = _chequeo_de_la_manana(monkeypatch, e)
    assert len(tandas) == 2 and all("base" in t for t in tandas)
    pistas = {int(i): p for t in tandas for i, p in t["base"]["pistas"].items()}
    assert pistas[1] == ["DIMM:D10", "D10", f"{DIMM}/nuevo-0", lcb.LINK]
    assert pistas[6][3] == lcb.CODIGO
    assert web.pedidos["busqueda"] == 2   # solo el muerto en la base y el que ya no está
    hay = _correr(bv.obtener(["DIMM:D10", "DIMM:D30", "Fama:F70"]))
    assert hay["DIMM:D10"].precio == 110.0 and hay["DIMM:D30"].link_muerto and hay["Fama:F70"].precio == 5000.0
    assert _por_caso(e, items)["sin_codigo"].sku == "S90"


def test_con_base_viva_0_el_chequeo_de_la_manana_es_el_de_antes(web, monkeypatch):
    monkeypatch.setenv("BASE_VIVA", "0")
    falsa = bv.usar(BaseVivaFalsa())
    try:
        e = escenario(web)
        falsa.sembrar(e.productos)
        tandas, items = _chequeo_de_la_manana(monkeypatch, e)
        assert tandas and all(set(t) == {"tanda", "desde"} for t in tandas)
        assert web.pedidos == {"link": 3, "busqueda": 7, "lote": 2}   # lo mismo que sin la base
        assert falsa.llamadas == []
        assert _por_caso(e, items)["link_nuevo"].precio_actual == 110.0
    finally:
        bv.usar(None)


def test_un_aviso_de_precio_con_la_base_sigue_igual(base, web, monkeypatch):
    """Con la base, el precio nuevo guarda su historial como siempre (aplicar_chequeo no cambia)."""
    e = escenario(web)
    _sembrar(e.productos)
    items = e.armar()
    sesion = SesionDeMentira(items)
    monkeypatch.setattr(ws, "AsyncSessionLocal", lambda: sesion)
    _correr(ws.chequear_tanda([it.id for it in items], None, _correr(lcb.pistas_de(e.filas()))))
    historial = {h.watchlist_item_id: h.precio for h in sesion.agregados}
    assert historial[1] == 110.0 and historial[3] == 5000.0 and 5 not in historial   # el que ya no está, sin precio
    assert all(isinstance(x, WatchlistPrecioHistorial) for x in sesion.agregados)   # la lista no está: sin avisos
