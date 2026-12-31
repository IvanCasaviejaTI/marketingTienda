"""Super en Casa y Sodimac, las dos cadenas del pedido de Ivan del 09/12/2026.

Ivan: «Podemos bucear en esta página https://superencasa.com.uy/#/lista-locales: la idea sería
agregarla como una página para scrapear, porque tiene varios lugares». Y: «hay que agregar Sodimac».

- Super en Casa: la tienda en línea de Scanntech, una cadena con sus locales como sucursales. La
  búsqueda en vivo va a 6 locales (SUPERENCASA_EN_VIVO); los lunes, todos los habilitados y abiertos.
- Sodimac: la API de búsqueda de su página (Falabella), un solo precio para todo el país.

Sin internet: los lectores con respuestas guardadas de cada sitio (tests/data, recortadas, del
09/12/2026) y las bajadas contra sitios de mentira con las reglas de los de verdad.
"""
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

from app.services.scraper import live_search as ls

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import precios_en_la_plataforma as pe  # noqa: E402
import scrapeo_excel as se  # noqa: E402
import scrapeo_por_sucursal as sps  # noqa: E402
import scrapeo_total as st  # noqa: E402
import verificar_precios as vp  # noqa: E402
import veredicto_scrapeo as vs  # noqa: E402

DATOS = Path(__file__).resolve().parent / "data"
RAIZ = Path(__file__).resolve().parents[2]
UY = ls._UY


def _json(nombre: str):
    return json.loads((DATOS / nombre).read_text(encoding="utf-8"))


def _filas(salida: st.Salida) -> list[dict]:
    return [json.loads(linea) for linea in salida.ruta.read_text(encoding="utf-8").splitlines()]


class _Resp:
    def __init__(self, datos=None, status=200, text=""):
        self._datos, self.status_code, self.text = datos, status, text or json.dumps(datos or {})

    def json(self):
        return self._datos

    def raise_for_status(self):
        if self.status_code >= 400:
            raise ls._requests.exceptions.HTTPError(f"HTTP {self.status_code}", response=self)


class _Sesion:
    """Un sitio de mentira: `rutas(url, params)` contesta cada pedido; anota todo lo que se pidió."""

    def __init__(self, rutas):
        self.rutas, self.pedidos, self.headers = rutas, [], {}

    def get(self, url, params=None, **kw):
        self.pedidos.append((url, dict(params or {})))
        return self.rutas(url, dict(params or {}))


@pytest.fixture
def sin_esperas(monkeypatch):
    monkeypatch.setattr(st.time, "sleep", lambda s: None)


@pytest.fixture
def sin_locales_guardados(monkeypatch):
    monkeypatch.setattr(ls, "_superencasa_locales", {})


def _local(id_="2049-1", nombre="Super Liro 1 (Montevideo)"):
    empresa, local = (int(x) for x in id_.split("-"))
    return {"empresa": empresa, "local": local, "id": id_, "nombre": nombre}


# ── Super en Casa: los locales ───────────────────────────────────────────────

def test_los_locales_con_su_ciudad():
    locales = {l["id"]: l for l in ls.locales_superencasa(_json("superencasa_locales.json"))}
    assert locales["2049-1"]["nombre"] == "Super Liro 1 (Montevideo)"
    assert locales["8062-215"]["nombre"] == "Super Rodi (Parque del Plata)"
    # La ciudad no se repite si el nombre ya la dice.
    assert locales["7853-1"]["nombre"] == "AHORRO EXPRESS JUAN LACAZE"
    assert locales["2049-1"]["departamento"] == "Montevideo" and locales["2049-4"]["habilitado"] is False


def test_dos_locales_con_el_mismo_nombre_llevan_su_numero():
    datos = {"result": [{"codigoEmpresa": 1, "codigoLocal": 1, "nombre": "Super", "ciudadApiDTO": {"descripcion": "Mercedes"}},
                        {"codigoEmpresa": 2, "codigoLocal": 1, "nombre": "Super", "ciudadApiDTO": {"descripcion": "Mercedes"}}]}
    assert [l["nombre"] for l in ls.locales_superencasa(datos)] == ["Super (Mercedes) [1-1]", "Super (Mercedes) [2-1]"]


def test_cuales_locales_se_bajan():
    """Los habilitados y abiertos. El cerrado por la noche o por hoy se baja (a la medianoche del lunes
    casi todos dirían «cerrado»); el cerrado hasta nuevo aviso, el que no dice hasta cuándo y el que está
    cerrado por más de 48 horas, no."""
    locales = {l["id"]: l for l in ls.locales_superencasa(_json("superencasa_locales.json"))}
    lunes = datetime(2026, 12, 14, 23, 59, tzinfo=UY)
    assert ls.local_abierto(locales["2049-1"], lunes)
    assert not ls.local_abierto(locales["2049-4"], lunes)            # sin habilitar
    assert not ls.local_abierto(locales["2038-1"], lunes)            # «31-12-2300»: hasta nuevo aviso
    assert ls.local_abierto(locales["2143-1"], lunes)                # hasta las 8 del día siguiente
    assert not ls.local_abierto(locales["2143-1"], datetime(2026, 12, 10, tzinfo=UY))  # faltan 5 días
    sin_fecha = {**locales["2049-1"], "cerrado": True, "cerrado_hasta": None}
    assert not ls.local_abierto(sin_fecha, lunes)
    por_hoy = {**locales["2049-1"], "cerrado": True, "cerrado_hasta": "14-12-2026"}  # «Cerrado por hoy»
    assert ls.local_abierto(por_hoy, datetime(2026, 12, 14, 10, tzinfo=UY))


def test_los_locales_de_la_busqueda_en_vivo():
    """Los primeros 6 de SUPERENCASA_EN_VIVO que están abiertos: La Chacra está cerrada hasta nuevo aviso
    y entra Don Pepe. Sin la lista de locales, los primeros 6, con el nombre guardado."""
    locales = ls.locales_superencasa(_json("superencasa_locales.json"))
    elegidos = [l["id"] for l in ls.locales_en_vivo(locales, datetime(2026, 12, 9, 12, tzinfo=UY))]
    assert elegidos == ["2049-3", "8062-215", "2026-3", "9544-1", "6504-4", "2012-1"]
    sin_lista = ls.locales_en_vivo(None)
    assert [l["id"] for l in sin_lista] == [i for i, _ in ls.SUPERENCASA_EN_VIVO[:6]]
    assert sin_lista[0] == {"empresa": 2049, "local": 3, "id": "2049-3", "nombre": "Super Liro 3 (Montevideo)"}


# ── Super en Casa: los artículos ─────────────────────────────────────────────

def _articulo(nombre: str) -> dict:
    return next(a for a in _json("superencasa_busqueda.json")["content"] if a["descripcion"] == nombre)


@pytest.mark.parametrize("nombre, precio, lista", [
    ("PAPAS EL EMIGRANTE QUESO 120G", 99.0, 149.0),         # oferta: el de siempre, tachado
    ("MIX MANI/PASAS C/S EMIG 70G", 55.0, None),            # oferta igual al precio: nada tachado
    ("CIGARRO BM X20", 240.0, None),                        # sin oferta (precio None en la oferta)
    ("JAMON OTTONE COCI KG", 600.0, 774.0),                 # por kilo, con oferta
])
def test_el_precio_es_el_que_muestra_la_app(nombre, precio, lista):
    assert ls.precio_superencasa(_articulo(nombre)) == (precio, lista)


def test_el_precio_del_pedido_por_codigo_y_sin_precio():
    """En el pedido por código la oferta es un número, con estaEnOferta."""
    papas = next(a for a in ls.articulos_de_grupos(_json("superencasa_por_codigos.json"))
                 if a["artCodigo"] == "000000018323171")
    assert ls.precio_superencasa(papas) == (99.0, 149.0)
    assert ls.precio_superencasa({**papas, "estaEnOferta": False}) == (149.0, None)
    assert ls.precio_superencasa({"precio": 0, "oferta": None}) is None
    assert ls.precio_superencasa({"precio": None, "oferta": {"precio": None}}) is None


@pytest.mark.parametrize("nombre, codigo", [
    ("PAPAS EL EMIGRANTE QUESO 120G", "7730267011473"),        # el de la foto
    ("ALFAJOR CACHAFAZ CHOCOLATE NEGRO X6", "7798128000479"),  # la foto es la del suelto: vale el del modelo
    ("CIGARRO BM X20", "77350237"),                            # EAN-8, del modelo
    ("JAMON OTTONE COCI KG", None),                            # foto genérica («noEAN»)
    ("REFRESCO FANTA LATA 310 ML.", None),                     # sin foto ni modelo
])
def test_el_codigo_de_barras_del_modelo_o_de_la_foto(nombre, codigo):
    assert ls.codigo_de_barras_superencasa(_articulo(nombre)) == codigo


def test_una_foto_con_un_numero_que_no_es_un_codigo_no_cuenta():
    art = {"imagen": "https://imagenesipos.scanntech.com/imagenes/uy_todos/imagesencasa/7730267011470.gif"}
    assert ls.codigo_de_barras_superencasa(art) is None  # el dígito verificador no da


def test_un_articulo_como_registro():
    rec = ls.registro_superencasa(_articulo("PAPAS EL EMIGRANTE QUESO 120G"), _local())
    assert (rec.tienda, rec.nombre, rec.precio, rec.precio_lista, rec.moneda) == (
        "Super en Casa", "PAPAS EL EMIGRANTE QUESO 120G", 99.0, 149.0, "UYU")
    assert (rec.sku, rec.barcode, rec.categoria) == ("000000018323171", "7730267011473", "COMESTIBLES")
    assert (rec.sucursal_id, rec.sucursal_nombre) == ("2049-1", "Super Liro 1 (Montevideo)")
    assert rec.url == "https://superencasa.com.uy/#/redirectTo?empresa=2049&local=1&articulo=000000018323171"
    # Los que se llaman «INACTIVO» no son un producto.
    assert ls.registro_superencasa(_articulo("INACTIVO"), _local()) is None


def test_el_link_dice_el_local_y_el_articulo():
    url = ls.url_superencasa(8062, 215, "000000020603039")
    assert ls.datos_del_link_superencasa(url) == (8062, 215, "000000020603039")
    for malo in (None, "", "https://superencasa.com.uy/#/redirectTo?empresa=2049&local=1",
                 "https://otro.com.uy/#/redirectTo?empresa=1&local=1&articulo=2", "https://superencasa.com.uy/"):
        assert ls.datos_del_link_superencasa(malo) is None


def test_el_excel_por_sucursal_deja_el_link_entero():
    """El Excel saca la consulta del link (el ?sc= de GDU), pero la de Super en Casa va después del «#»:
    sin ella el link no abre el local."""
    url = ls.url_superencasa(2049, 1, "000000018323171")
    assert sps.link_sin_consulta(url) == url
    assert sps.link_sin_consulta("https://www.disco.com.uy/arroz/p?sc=101") == "https://www.disco.com.uy/arroz/p"
    assert sps.link_sin_consulta(None) == ""


def test_el_listado_de_antes_y_el_pedido_por_codigo_vienen_agrupados():
    arts = ls.articulos_de_grupos(_json("superencasa_listado.json"))
    assert arts and all(a["nombreCategoria"] for a in arts)
    rec = ls.registro_superencasa(arts[0], _local("2049-3", "Super Liro 3 (Montevideo)"))
    assert rec.nombre == "Yerba canarias 1 kg." and rec.categoria == "COMESTIBLES" and rec.barcode == "7730241003654"
    with pytest.raises(ValueError):
        ls.articulos_de_grupos({"content": []})


# ── Super en Casa: la búsqueda en vivo ───────────────────────────────────────

def _sitio_superencasa(busqueda=None, elastic=200, locales=200, listado=None):
    """El sitio de mentira: los locales, la búsqueda (Elastic) y el listado de antes."""
    pedidos = []

    def get(url, params=None, **kw):
        params = dict(params or {})
        pedidos.append((url.rsplit("super-en-casa/", 1)[-1], params))
        if url.endswith("locales/entrega-local"):
            return _Resp(_json("superencasa_locales.json"), locales)
        if url.endswith("articulos/search"):
            return _Resp(busqueda or _json("superencasa_busqueda.json"), elastic)
        if url.endswith("/articulos"):
            return _Resp(listado or _json("superencasa_listado.json"))
        if url.endswith("articulos/por-codigos-articulos"):
            return _Resp(_json("superencasa_por_codigos.json"))
        return _Resp({}, 404)
    return get, pedidos


def test_la_busqueda_en_vivo_va_a_seis_locales(monkeypatch, sin_locales_guardados):
    get, pedidos = _sitio_superencasa()
    monkeypatch.setattr(ls._requests, "get", get)
    monkeypatch.setattr(ls, "local_abierto", lambda l, ahora=None: l["habilitado"] and not l["cerrado"])
    recs = ls.buscar_superencasa("papas emigrante queso")
    busquedas = [p for r, p in pedidos if r == "articulos/search"]
    assert sorted(f"{p['empresa']}-{p['local']}" for p in busquedas) == sorted(
        ["2049-3", "8062-215", "2026-3", "9544-1", "6504-4", "2012-1"])
    assert all(p["descripcion"] == "papas emigrante queso" and p["visible"] == "true" for p in busquedas)
    assert all((p["sort"], p["direction"]) == ("RELEVANCIA", "ASC") for p in busquedas)  # como la app
    # Una fila por local, solo lo relevante.
    assert {r.nombre for r in recs} == {"PAPAS EL EMIGRANTE QUESO 120G"} and len(recs) == 6
    assert {r.sucursal_nombre for r in recs} >= {"Super Liro 3 (Montevideo)", "Super Rodi (Parque del Plata)"}
    # La lista de locales queda guardada: la segunda búsqueda no la vuelve a pedir.
    ls.buscar_superencasa("cigarro")
    assert sum(1 for r, _ in pedidos if r == "locales/entrega-local") == 1


def test_si_elastic_da_500_busca_con_el_listado_de_antes(monkeypatch, sin_locales_guardados):
    """El 09/12/2026 la búsqueda de la app (Elastic) contestó 500 más de una hora mientras lo demás andaba."""
    get, pedidos = _sitio_superencasa(elastic=500)
    monkeypatch.setattr(ls._requests, "get", get)
    recs = ls.buscar_superencasa("yerba canarias")
    assert recs and {r.nombre for r in recs} >= {"Yerba canarias 1 kg."}
    listado = [p for r, p in pedidos if r == "articulos"]
    assert len(listado) == 6 and not any("sort" in p for p in listado)  # el listado de antes no ordena


def test_si_no_contesta_ningun_local_es_una_falla(monkeypatch, sin_locales_guardados):
    def get(url, params=None, **kw):
        if url.endswith("locales/entrega-local"):
            return _Resp(_json("superencasa_locales.json"))
        raise ls._requests.exceptions.ConnectionError("Connection aborted")
    monkeypatch.setattr(ls._requests, "get", get)
    with pytest.raises(ls.FallaDeCadena) as e:
        ls.buscar_superencasa("leche")
    assert e.value.tipo == "conexion"


def test_un_local_que_no_contesta_no_tumba_la_cadena(monkeypatch, sin_locales_guardados):
    base, _ = _sitio_superencasa()

    def get(url, params=None, **kw):
        if url.endswith("articulos/search") and (params or {}).get("empresa") == 2049:
            raise ls._requests.exceptions.ReadTimeout("timed out")
        return base(url, params, **kw)
    monkeypatch.setattr(ls._requests, "get", get)
    recs = ls.buscar_superencasa("papas emigrante queso")
    assert len(recs) == 5 and "2049-3" not in {r.sucursal_id for r in recs}


def test_sin_la_lista_de_locales_busca_en_los_guardados(monkeypatch, sin_locales_guardados):
    get, pedidos = _sitio_superencasa(locales=503)
    monkeypatch.setattr(ls._requests, "get", get)
    recs = ls.buscar_superencasa("papas emigrante queso")
    assert {r.sucursal_id for r in recs} == {i for i, _ in ls.SUPERENCASA_EN_VIVO[:6]}


def test_en_gemelos_super_en_casa_usa_pocos_hilos(monkeypatch, sin_locales_guardados):
    """Lo de «Buscar gemelos» sin tirar el servidor (#175): en la búsqueda liviana, HILOS_LIVIANA
    locales a la vez como mucho; en Buscar precios, los 6."""
    import threading
    import time

    base, _ = _sitio_superencasa()
    a_la_vez = {"ahora": 0, "maximo": 0}
    candado = threading.Lock()

    def get(url, params=None, **kw):
        if not url.endswith("articulos/search"):
            return base(url, params, **kw)
        with candado:
            a_la_vez["ahora"] += 1
            a_la_vez["maximo"] = max(a_la_vez["maximo"], a_la_vez["ahora"])
        time.sleep(0.05)
        with candado:
            a_la_vez["ahora"] -= 1
        return base(url, params, **kw)
    monkeypatch.setattr(ls._requests, "get", get)
    assert len(ls._con_turno(ls.buscar_superencasa, ("papas emigrante queso",), True)) == 6
    assert a_la_vez["maximo"] <= ls.HILOS_LIVIANA < 6
    assert not ls._es_liviana()  # el hilo queda como estaba
    a_la_vez["maximo"] = 0
    ls._con_turno(ls.buscar_superencasa, ("papas emigrante queso",))
    assert a_la_vez["maximo"] == 6


def test_las_dos_entran_en_el_tope_de_busquedas_a_la_vez(monkeypatch):
    """Como las demás, las corre _con_turno (BUSQUEDAS_A_LA_VEZ en todo el proceso), y en gemelos
    van como búsqueda liviana."""
    vistas = {}

    def falsa(cadena):
        def buscar(term):
            vistas[cadena] = ls._es_liviana()
            return []
        return buscar
    monkeypatch.setattr(ls, "buscar_superencasa", falsa("Super en Casa"))
    monkeypatch.setattr(ls, "buscar_sodimac", falsa("Sodimac"))
    turnos = []
    original = ls._con_turno
    monkeypatch.setattr(ls, "_con_turno",
                        lambda fn, args, liviana=False: turnos.append(fn) or original(fn, args, liviana))
    resultados, fallas = ls.buscar_todas_con_fallas("yerba", cadenas=["Super en Casa", "Sodimac"], liviana=True)
    assert set(resultados) == {"Super en Casa", "Sodimac"} and not fallas
    assert vistas == {"Super en Casa": True, "Sodimac": True} and len(turnos) == 2


def test_el_link_de_un_producto_se_lee_en_su_local(monkeypatch, sin_locales_guardados):
    """El chequeo diario (POR_LINK): el número y el local salen del link."""
    get, pedidos = _sitio_superencasa()
    monkeypatch.setattr(ls._requests, "get", get)
    url = ls.url_superencasa(2049, 1, "000000018323171")
    recs = ls.leer_link("Super en Casa", url)
    assert [(r.sku, r.precio, r.precio_lista, r.sucursal_id, r.sucursal_nombre) for r in recs] == [
        ("000000018323171", 99.0, 149.0, "2049-1", "Super Liro 1 (Montevideo)")]
    por_codigo = [p for r, p in pedidos if r == "articulos/por-codigos-articulos"]
    assert por_codigo == [{"empresa": 2049, "local": 1, "codigos": "000000018323171"}]


# ── Super en Casa: el scrapeo de los lunes ───────────────────────────────────

def _articulos(n: int, desde: int = 0) -> list[dict]:
    base = _articulo("CIGARRO BM X20")
    return [{**base, "artCodigo": f"{i:015d}", "descripcion": f"PRODUCTO {i}", "id": i} for i in range(desde, desde + n)]


def test_el_lunes_baja_cada_local_abierto_entero(tmp_path, monkeypatch, sin_esperas):
    """De a 200 por página; los sin habilitar y los cerrados hasta nuevo aviso no se piden; «INACTIVO»
    se ve pero no es fila; cada local es una sucursal en resumen.json."""
    paginas = {"2049-1": [_articulos(200), _articulos(200, 200), _articulos(49, 400) + [_articulo("INACTIVO")]],
               "6504-4": [_articulos(3, 1000)]}
    totales = {"2049-1": 450, "6504-4": 3}

    def rutas(url, params):
        if url.endswith("locales/entrega-local"):
            return _Resp(_json("superencasa_locales.json"))
        local = f"{params['empresa']}-{params['local']}"
        return _Resp({"content": paginas[local][params["page"]], "totalElements": totales[local]})
    sesion = _Sesion(rutas)
    monkeypatch.setattr(st, "sesion_nueva", lambda: sesion)
    monkeypatch.setattr(ls, "local_abierto", lambda l, ahora=None: l["id"] in totales)
    salida = st.Salida(tmp_path, "SuperEnCasa")
    st.bajar_superencasa(salida)
    salida.cerrar()
    filas = _filas(salida)
    assert len(filas) == 452 and {f["cadena"] for f in filas} == {"Super en Casa"}
    assert {f["sucursal"] for f in filas} == {"Super Liro 1 (Montevideo)", "La Veneciana 3 (Montevideo)"}
    liro = salida.sucursales["Super Liro 1 (Montevideo)"]
    assert (liro["publica"], liro["vistos"], liro["con_precio"], liro["filas"]) == (450, 450, 449, 449)
    assert salida.cobertura["sucursales_esperadas"] == ["Super Liro 1 (Montevideo)", "La Veneciana 3 (Montevideo)"]
    assert (salida.cobertura["publica"], salida.cobertura["vistos"]) == (453, 453)
    pedidas = [(p["empresa"], p["local"], p["page"], p["size"], p["sort"]) for u, p in sesion.pedidos if "articulos" in u]
    # Por nombre: sin orden, Super Liro 1 perdía 55 de 9.735 entre una página y otra.
    assert sorted(pedidas) == [(2049, 1, 0, 200, "NOMBRE"), (2049, 1, 1, 200, "NOMBRE"), (2049, 1, 2, 200, "NOMBRE"),
                               (6504, 4, 0, 200, "NOMBRE")]
    assert salida.extra["sin_habilitar"] == ["Super Liro 4 (Montevideo)"] and salida.extra["locales"] == 12


def test_el_lunes_una_pagina_que_no_sale_queda_anotada(tmp_path, monkeypatch, sin_esperas):
    def rutas(url, params):
        if url.endswith("locales/entrega-local"):
            return _Resp(_json("superencasa_locales.json"))
        if params["page"] == 1:
            return _Resp({}, 502)
        return _Resp({"content": _articulos(200 if params["page"] == 0 else 10, params["page"] * 200),
                      "totalElements": 410})
    monkeypatch.setattr(st, "sesion_nueva", lambda: _Sesion(rutas))
    monkeypatch.setattr(ls, "local_abierto", lambda l, ahora=None: l["id"] == "2049-1")
    salida = st.Salida(tmp_path, "SuperEnCasa")
    st.bajar_superencasa(salida)
    salida.cerrar()
    liro = salida.sucursales["Super Liro 1 (Montevideo)"]
    assert liro["fallidos"] == ["página 1"] and liro["vistos"] == 210
    assert salida.fallidos_total == 1
    motivos = vs.motivos_de_cobertura("SuperEnCasa", {"cobertura": salida.cobertura, "sucursales": salida.sucursales,
                                                      "fallidos": salida.fallidos, "fallidos_total": 1})
    assert {m["tipo"] for m in motivos} == {"cobertura", "fallidos"}


def test_el_lunes_un_local_que_no_contesta_sale_sin_medir(tmp_path, monkeypatch, sin_esperas):
    def rutas(url, params):
        if url.endswith("locales/entrega-local"):
            return _Resp(_json("superencasa_locales.json"))
        raise ls._requests.exceptions.ConnectionError("Connection reset")
    monkeypatch.setattr(st, "sesion_nueva", lambda: _Sesion(rutas))
    monkeypatch.setattr(ls, "local_abierto", lambda l, ahora=None: l["id"] == "2049-1")
    salida = st.Salida(tmp_path, "SuperEnCasa")
    st.bajar_superencasa(salida)
    salida.cerrar(exito=False)
    assert salida.sucursales["Super Liro 1 (Montevideo)"]["publica"] is None
    assert salida.fallidos_total == 1 and salida.cobertura["publica"] is None


def test_el_veredicto_juzga_cada_local(tmp_path):
    entrada = {"filas": 900, "estado": "terminó", "limitada": False, "fallidos": [], "fallidos_total": 0, "fin": None,
               "cobertura": {"unidad": "productos", "referencia": "locales", "publica": 1000, "vistos": 990,
                             "con_precio": 980, "sucursales_esperadas": ["Super Liro 1 (Montevideo)", "Felice"]},
               "sucursales": {"Super Liro 1 (Montevideo)": {"publica": 900, "vistos": 900, "con_precio": 890, "filas": 890,
                                                            "fallidos": []},
                              "Felice": {"publica": 100, "vistos": 90, "con_precio": 90, "filas": 90, "fallidos": []}},
               "extra": {}}
    (tmp_path / "resumen.json").write_text(json.dumps({"SuperEnCasa": entrada}), encoding="utf-8")
    (tmp_path / "cadenas.tsv").write_text("SuperEnCasa\t0\t1\t2\n", encoding="utf-8")
    r = vs.juzgar("SuperEnCasa", vs.Corrida(tmp_path), con_calidad=False)
    assert r["resultado"] == vs.HAY_QUE_ARREGLAR and "Felice 90 de 100" in r["linea"]
    entrada["sucursales"]["Felice"]["vistos"] = 100
    (tmp_path / "resumen.json").write_text(json.dumps({"SuperEnCasa": entrada}), encoding="utf-8")
    assert vs.juzgar("SuperEnCasa", vs.Corrida(tmp_path), con_calidad=False)["resultado"] == vs.COMPLETA


def test_el_excel_de_super_en_casa_una_fila_por_articulo_y_local(tmp_path):
    filas = []
    for local, nombre in (("2049-1", "Super Liro 1 (Montevideo)"), ("6504-4", "La Veneciana 3 (Montevideo)")):
        rec = ls.registro_superencasa(_articulo("PAPAS EL EMIGRANTE QUESO 120G"), _local(local, nombre))
        filas.append({**st._fila(rec), "bajado": "2026-12-14T00:10:00"})
    (tmp_path / "SuperEnCasa.jsonl").write_text("".join(json.dumps(f) + "\n" for f in filas), encoding="utf-8")
    indice = sps.armar(tmp_path, tmp_path / "excel", "2026-12-14")
    assert indice["cadenas"]["Super en Casa"] == {"sucursales": 2, "filas": 2}
    from openpyxl import load_workbook
    hoja = load_workbook(tmp_path / "excel" / "Precios Super en Casa 2026-12-14.xlsx")["Precios"]
    valores = [[c.value for c in fila] for fila in hoja.iter_rows(min_row=2)]
    assert {v[0] for v in valores} == {"Super Liro 1 (Montevideo)", "La Veneciana 3 (Montevideo)"}
    assert {v[11] for v in valores} == {ls.url_superencasa(2049, 1, "000000018323171"),
                                        ls.url_superencasa(6504, 4, "000000018323171")}
    assert {v[9] for v in valores} == {"Sin dato"}  # los locales no cargan stockOnline


# ── Super en Casa: el chequeo diario en lote ─────────────────────────────────

def test_el_chequeo_diario_va_en_lote_por_local(monkeypatch, sin_locales_guardados):
    from app.services.scraper import por_codigo as pc

    assert pc.sitio_para("Super en Casa", "000000018323171", "2049-1") == "Super en Casa"
    assert pc.sitio_para("Super en Casa", "000000018323171", None) is None
    assert pc.sitio_para("Super en Casa", None, "2049-1") is None
    pares = [("000000018323171", "2049-1"), ("000000000157943", "2049-1"), ("000000999999999", "2049-1"),
             ("000000018323171", "6504-4")]
    lotes = pc.lotes_de("Super en Casa", pares)
    assert sorted(len(l) for l in lotes) == [1, 3] and all(len({s for _, s in l}) == 1 for l in lotes)
    pedidos = []

    def get(url, params=None, **kw):
        pedidos.append(dict(params or {}))
        if url.endswith("locales/entrega-local"):
            return _Resp(_json("superencasa_locales.json"))
        return _Resp(_json("superencasa_por_codigos.json"))
    monkeypatch.setattr(pc.requests.Session, "get", lambda self, url, **kw: get(url, **kw))
    monkeypatch.setattr(ls._requests, "get", get)
    monkeypatch.setattr(pc, "PAUSA_ENTRE_LOTES", 0)
    respuesta = pc.consultar("Super en Casa", pares[:3], Path("."))
    papas = respuesta[("000000018323171", "2049-1")]
    assert (papas.precio, papas.precio_lista, papas.sucursal_id, papas.relevancia) == (99.0, 149.0, "2049-1", 100.0)
    assert respuesta[("000000000157943", "2049-1")].precio == 399.0
    assert respuesta[("000000999999999", "2049-1")] is None  # no está en ese local
    assert any(p.get("codigos") == "000000018323171,000000000157943,000000999999999" for p in pedidos)


def test_el_control_de_precios_la_reconoce():
    assert vp.partes_de("SuperEnCasa") == ("Super en Casa",) and vp.grupo_de("Super en Casa") == "SuperEnCasa"
    assert vp.partes_de("Sodimac") == ("Sodimac",)


# ── Sodimac ──────────────────────────────────────────────────────────────────

def _sodimac(nombre_parcial: str) -> dict:
    return next(x for x in _json("sodimac_categoria.json")["data"]["results"] if nombre_parcial in x["displayName"])


@pytest.mark.parametrize("nombre, esperado", [
    ("bandejas de aluminio", (20.0, None, "UYU")),      # NORMAL solo
    ("esponjas tonos verdes", (37.0, 49.0, "UYU")),     # INTERNET, con el NORMAL tachado
    ("bonobril", (59.0, 79.0, "UYU")),                  # AB
    ("Portacepillo", (2.0, None, "USD")),               # en dólares
    ("Enfriador de aire 4 L", (72.0, 89.0, "USD")),     # AB en dólares
])
def test_los_precios_de_sodimac(nombre, esperado):
    assert ls.precio_sodimac(_sodimac(nombre)["prices"]) == esperado


def test_el_precio_de_un_evento_y_lo_que_no_cuenta():
    evento = [{"type": "EVENT", "symbol": "$", "priceWithoutFormatting": 6225, "label": ""},
              {"type": "NORMAL", "symbol": "$", "priceWithoutFormatting": 7299, "label": "Normal"}]
    assert ls.precio_sodimac(evento) == (6225.0, 7299.0, "UYU")
    # Un precio de tarjeta (no es para todos) no cuenta; el formateado sirve si falta el número.
    tarjeta = [{"type": "CMR", "symbol": "$", "priceWithoutFormatting": 5000},
               {"type": "NORMAL", "symbol": "$", "price": "7.299,00"}]
    assert ls.precio_sodimac(tarjeta) == (7299.0, None, "UYU")
    assert ls.precio_sodimac([]) is None and ls.precio_sodimac(None) is None


def test_el_link_como_lo_arma_la_web():
    url = ls.url_sodimac("2538628", "Aire acondicionado split inverter frío/calor 12000 BTU blanco", "2538628")
    assert url == ("https://www.sodimac.com.uy/sodimac-uy/product/2538628/"
                   "aire-acondicionado-split-inverter-frio-calor-12000-btu-blanco/2538628/")
    assert ls.ids_del_link_sodimac(url) == ("2538628", "2538628")
    assert ls.ids_del_link_sodimac("https://www.sodimac.com.uy/sodimac-uy/product/342782X/termotanque/342782X") == (
        "342782X", "342782X")
    assert ls.ids_del_link_sodimac("https://www.sodimac.com.uy/sodimac-uy/category/cat20630/aires/") is None
    rec = ls.registro_sodimac(_sodimac("Enfriador de aire 4 L"), categoria="Electrohogar")
    assert (rec.tienda, rec.sku, rec.categoria, rec.moneda, rec.precio) == ("Sodimac", "8983119", "Electrohogar", "USD", 72.0)
    assert rec.marca
    assert rec.url.endswith("/8983119/enfriador-de-aire-4-l-frio/8983119/")


def test_los_departamentos_de_la_portada():
    deptos = st.departamentos_sodimac((DATOS / "sodimac_portada.html").read_text(encoding="utf-8"))
    assert len(deptos) == 9 and deptos[0] == ("cat2170008", "Construcción y Ferretería")
    assert ("cat30018", "Automóvil") in deptos
    assert st.departamentos_sodimac("<html>sin datos</html>") == []
    assert [c for c, _ in deptos] == [c for c, _ in st._SODIMAC_DEPARTAMENTOS]


def test_la_busqueda_en_vivo_de_sodimac(monkeypatch):
    pedidos = []

    def get(url, params=None, **kw):
        pedidos.append(dict(params or {}))
        return _Resp(_json("sodimac_busqueda.json"))
    monkeypatch.setattr(ls._requests, "get", get)
    recs = ls.buscar_sodimac("aire acondicionado 12000")
    assert recs and all(r.relevancia >= 55 and r.tienda == "Sodimac" for r in recs)
    assert pedidos[0] == {"q": "aire acondicionado 12000", "currentpage": 1}  # «page» no lo mira
    # Con un número, solo ese producto.
    numero = recs[0].sku
    assert [r.sku for r in ls.buscar_sodimac(numero)] == [numero]


def test_sodimac_sin_resultados_no_es_una_falla(monkeypatch):
    monkeypatch.setattr(ls._requests, "get", lambda *a, **k: _Resp({"errors": [{"status": "404", "title": "Not Found"}]}))
    assert ls.buscar_sodimac("xqzwvkjh") == []
    monkeypatch.setattr(ls._requests, "get", lambda *a, **k: _Resp({"errors": [{"status": "500"}]}))
    with pytest.raises(ls.FallaDeCadena) as e:
        ls.buscar_sodimac("taladro")
    assert e.value.tipo == "cambio"
    monkeypatch.setattr(ls._requests, "get", lambda *a, **k: _Resp({}, 503))
    with pytest.raises(ls.FallaDeCadena) as e:
        ls.buscar_sodimac("taladro")
    assert e.value.tipo == "caido"


def test_el_link_de_sodimac_se_lee_por_su_numero(monkeypatch):
    pedidos = []
    monkeypatch.setattr(ls._requests, "get", lambda url, params=None, **k: pedidos.append(params) or _Resp(
        _json("sodimac_busqueda.json")))
    rec = ls.registro_sodimac(_json("sodimac_busqueda.json")["data"]["results"][1])
    recs = ls.leer_link("Sodimac", rec.url)
    assert [(r.sku, r.precio) for r in recs] == [(rec.sku, rec.precio)] and pedidos[0]["q"] == rec.sku


def _departamento(n: int, desde: int = 0) -> list[dict]:
    base = _sodimac("bandejas de aluminio")
    return [{**base, "productId": str(i), "skuId": str(i), "displayName": f"Producto {i}"} for i in range(desde, desde + n)]


def test_el_lunes_sodimac_por_departamento_sin_repetir(tmp_path, monkeypatch, sin_esperas):
    """Dos departamentos, con un producto en los dos: una fila por SKU. El primero, ordenado por nombre,
    deja afuera uno (el orden de Sodimac cambia entre páginas): se repasa con otro orden."""
    por_nombre = {1: _departamento(40), 2: _departamento(40, 40), 3: _departamento(1, 79)}   # falta el 80
    por_precio = {1: _departamento(40, 41), 2: _departamento(40, 1), 3: _departamento(1, 0)}  # trae el 80
    otro = {1: _departamento(2, 79)}  # el 79 también está en el primero

    def rutas(url, params):
        if url.endswith("/sodimac-uy"):
            return _Resp(text=(DATOS / "sodimac_portada.html").read_text(encoding="utf-8"))
        if params["categoryId"] == "cat1":
            pagina = (por_nombre if params["sortBy"].startswith("variant.name") else por_precio)[params["currentpage"]]
            return _Resp({"data": {"results": pagina, "pagination": {"count": 81, "currentPage": params["currentpage"]}}})
        return _Resp({"data": {"results": otro.get(params["currentpage"], []), "pagination": {"count": 2}}})
    sesion = _Sesion(rutas)
    monkeypatch.setattr(st, "sesion_nueva", lambda: sesion)
    monkeypatch.setattr(st, "departamentos_sodimac", lambda pagina: [("cat1", "Uno"), ("cat2", "Dos")])
    salida = st.Salida(tmp_path, "Sodimac")
    st.bajar_sodimac(salida)
    salida.cerrar()
    filas = _filas(salida)
    assert len(filas) == 81 and len({f["sku"] for f in filas}) == 81
    assert {f["moneda"] for f in filas} == {"UYU"} and {f["sucursal"] for f in filas} == {None}
    assert salida.cobertura["publica"] == 83 and salida.cobertura["vistos"] == 83  # el 79 cuenta en los dos
    ordenes = {p["sortBy"] for u, p in sesion.pedidos if p.get("categoryId") == "cat1"}
    assert ordenes == {"variant.name,asc", "derived.price.event.search.7021,asc"}
    assert salida.fallidos_total == 0 and salida.fin == "natural"


def test_el_lunes_sodimac_sin_portada_usa_los_departamentos_guardados(tmp_path, monkeypatch, sin_esperas):
    def rutas(url, params):
        if url.endswith("/sodimac-uy"):
            return _Resp({}, 500)
        return _Resp({"data": {"results": [], "pagination": {"count": 0}}})
    sesion = _Sesion(rutas)
    monkeypatch.setattr(st, "sesion_nueva", lambda: sesion)
    salida = st.Salida(tmp_path, "Sodimac")
    st.bajar_sodimac(salida)
    salida.cerrar(exito=False)
    pedidos = {p["categoryId"] for u, p in sesion.pedidos if p.get("categoryId")}
    assert pedidos == {c for c, _ in st._SODIMAC_DEPARTAMENTOS}


# ── Las fotos y Buscar gemelos ───────────────────────────────────────────────

def test_la_foto_de_sodimac_sale_del_link():
    from app.services import relacionados as r

    url = ls.url_sodimac("2538628", "Aire", "2538628")
    assert asyncio.run(r.foto_de_publicacion(url)) == "https://media.falabella.com/sodimacUY/2538628/public"


def test_la_foto_de_super_en_casa_sale_de_su_api(monkeypatch):
    from app.services import relacionados as r

    pedidos = []

    async def bajar(url, tope, agente=None, json_cuerpo=None):
        pedidos.append(url)
        return (DATOS / "superencasa_por_codigos.json").read_bytes()
    monkeypatch.setattr(r, "_bajar", bajar)
    monkeypatch.setattr(r, "_cache_fotos", r.OrderedDict())
    papas = ls.url_superencasa(2049, 1, "000000018323171")
    helado = ls.url_superencasa(2049, 1, "000000000157943")
    assert asyncio.run(r.foto_de_publicacion(papas)).endswith("/imagesencasa/7730267011473.gif")
    assert asyncio.run(r.foto_de_publicacion(helado)).endswith("/imagesencasa/7730916580442.gif")
    assert pedidos[0].endswith("por-codigos-articulos?empresa=2049&local=1&codigos=000000018323171")


def test_buscar_gemelos_no_junta_productos_distintos_de_super_en_casa():
    """Sin «?» todos sus links son el mismo: la publicación es su número (el mismo en todos sus locales)."""
    from app.services import relacionados as r

    a = {"tienda": "Super en Casa", "sku": "1", "url": ls.url_superencasa(2049, 1, "1")}
    b = {"tienda": "Super en Casa", "sku": "2", "url": ls.url_superencasa(2049, 1, "2")}
    c = {"tienda": "Super en Casa", "sku": "1", "url": ls.url_superencasa(6504, 4, "1")}
    assert r._clave_publicacion(a) != r._clave_publicacion(b)
    assert r._clave_publicacion(a) == r._clave_publicacion(c)


# ── En todos lados ───────────────────────────────────────────────────────────

def test_estan_en_la_busqueda_en_vivo_el_chequeo_y_los_lunes():
    from app.services import watchlist_service as ws
    from app.services.scraper import por_codigo as pc

    for cadena in ("Super en Casa", "Sodimac"):
        assert cadena in ls._tareas_disponibles("x", Path("."))
        assert cadena in ws._BUSCAR_POR_CADENA and cadena in ls.POR_LINK and cadena in ls.TERMINO_DE_PRUEBA
    # Ivan, 10/12/2026: Super en Casa no deja entrar al servidor (fuera de Uruguay): sale de la
    # búsqueda en vivo y se baja los lunes desde la PC de la oficina.
    assert "Sodimac" in ls._CADENAS_DEFAULT
    # Desde el 29/12/2026, con Electrohogar (test_electrohogar_desde_la_oficina.py).
    assert "Super en Casa" not in ls._CADENAS_TODAS and "Super en Casa" in ls._DESDE_LA_OFICINA
    assert "Super en Casa" in pc.SITIOS
    assert vs.CADENAS[-2:] == ["SuperEnCasa", "Sodimac"]
    assert list(st.cadenas_disponibles(Path("."), None))[-2:] == ["SuperEnCasa", "Sodimac"]
    for clave in ("SuperEnCasa", "Sodimac"):
        assert vs.DOMINIOS[clave] and clave in pe.TOPES_MIN and clave in pe.EN_PARALELO
    assert vs.NOMBRES["SuperEnCasa"] == "Super en Casa"
    assert ("Super en Casa", "SuperEnCasa.jsonl", "Super en Casa") in sps.CADENAS
    assert ("Sodimac", "Sodimac.jsonl", "Sodimac") in sps.CADENAS
    assert se.NOTAS["Super en Casa"] and se.NOTAS["Sodimac"] and se._CADENA_FUENTE["Super en Casa"] == "SuperEnCasa"


def test_el_front_las_conoce():
    """La pantalla de Precios busca por defecto las mismas que el servidor, y cada una tiene su color y su rubro."""
    pagina = (RAIZ / "frontend" / "app" / "(dashboard)" / "precios" / "page.tsx").read_text(encoding="utf-8")
    import re

    defecto = json.loads(re.search(r"const CADENAS_DEFAULT = (\[[^\]]*\]);", pagina).group(1))
    assert sorted(defecto) == sorted(ls._CADENAS_DEFAULT)
    config = (RAIZ / "frontend" / "components" / "precios" / "cadenaConfig.tsx").read_text(encoding="utf-8")
    assert '"Super en Casa":  { bg:' in config and '"Sodimac":        { bg:' in config
    assert '"Super en Casa": "Supermercados"' in config and '"Sodimac": "Hogar"' in config
