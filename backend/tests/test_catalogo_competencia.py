"""El catálogo de la competencia y los precios de cada sección, por cadena, semana a semana (pizarra del
Escuadrón, tarjetas 3 y 4). Ver app/services/catalogo_competencia.py, scripts/catalogo_competencia.py y
app/jobs/catalogo_al_dia.py.

- El lunes: una fila por producto y cadena (la de su sucursal de referencia), con su código y su link,
  en su sección de Tienda; lo de cada sección comparado con la semana anterior; lo viejo se borra.
- Lo que ve la persona: por cadena, semana a semana, y los productos con sus precios.
- A mitad de semana: poner al día una sección de una cadena, solo esos productos, por código o por
  link, y cuándo no se puede.
Sin red ni base: el Storage es una carpeta, las cadenas son de mentira.
"""
import asyncio
import gzip
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.services import catalogo_competencia as cat
from app.services import secciones_ti as st

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import almacen_precios as alm  # noqa: E402
import catalogo_competencia as paso  # noqa: E402

LUNES, LUNES_2 = "2026-12-21", "2026-12-28"
REFS = {"Disco": "105", "Ta-Ta": "tatauymontevideo"}

# Un catálogo de Tienda chiquito, con sus secciones (para el clasificador).
_TIENDA = [
    ("Galletitas Maná dulces 400 g", "Maná", "Almacén > Galletas"),
    ("Galletitas Maná surtidas 300 g", "Maná", "Almacén > Galletas"),
    ("Galletitas de agua Famosa", "Famosa", "Almacén > Galletas"),
    ("Yerba Canarias 1 kg", "Canarias", "Almacén > Yerba"),
    ("Yerba Canarias serena 500 g", "Canarias", "Almacén > Yerba"),
    ("Refresco Coca-Cola 2,25 L", "Coca-Cola", "Bebidas > Bebidas sin alcohol"),
    ("Refresco Coca-Cola Zero 1,5 L", "Coca-Cola", "Bebidas > Bebidas sin alcohol"),
    ("Shampoo Sedal 340 ml", "Sedal", "Perfumería > Cuidado Capilar"),
    ("Shampoo Pantene 400 ml", "Pantene", "Perfumería > Cuidado Capilar"),
]


def _seccionador():
    productos = [SimpleNamespace(nombre=n, marca=m, seccion=s, gtin=None) for n, m, s in _TIENDA]
    return paso.Seccionador(st.clasificador_del_catalogo(SimpleNamespace(productos=productos)), {})


def _fila(cadena, suc, sku, nombre, marca, precio, moneda="UYU", disponible="si"):
    return {"cadena": cadena, "sucursal_id": suc, "sucursal": f"Sucursal {suc}" if suc else None, "sku": sku,
            "barcode": None, "nombre": nombre, "marca": marca, "categoria": None, "precio": precio,
            "precio_lista": None, "moneda": moneda, "disponible": disponible, "disponible_detalle": None,
            "url": f"https://{cadena.lower()}.prueba/p/{sku}", "bajado": "2026-12-21T01:00:00"}


def _semana(carpeta: Path, precios: dict[str, float]) -> Path:
    """Los JSONL de una semana: GDU (Disco en la de referencia y en otra, con otro precio), Ta-Ta (sin
    filas de su sucursal de referencia) y FarmaShop y Botiga, cada una con lo suyo."""
    carpeta.mkdir(parents=True, exist_ok=True)
    gdu = []
    for sku, nombre, marca in (("1", "Galletitas Maná dulces 400 g", "Maná"), ("2", "Yerba Canarias 1 kg", "Canarias"),
                               ("3", "Refresco Coca-Cola 2,25 L", "Coca-Cola"), ("4", "Cosa rarísima", "")):
        gdu.append(_fila("Disco", "105", sku, nombre, marca, precios.get(sku, 100)))
        gdu.append(_fila("Disco", "101", sku, nombre, marca, 999))
    with gzip.open(carpeta / "GDU.jsonl.gz", "wt", encoding="utf-8") as f:
        f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in gdu))
    tata = [_fila("Ta-Ta", "tatauyrivera", "10", "Galletitas Maná surtidas 300 g", "Maná", 80),
            _fila("Ta-Ta", "tatauyartigas", "10", "Galletitas Maná surtidas 300 g", "Maná", 81),
            _fila("Ta-Ta", "tatauyartigas", "11", "Yerba Canarias serena 500 g", "Canarias", 70)]
    (carpeta / "Ta-Ta.jsonl").write_text("".join(json.dumps(x) + "\n" for x in tata), encoding="utf-8")
    farma = [_fila("FarmaShop", None, "S1", "Shampoo Sedal 340 ml", "Sedal", precios.get("S1", 200), disponible="no")]
    (carpeta / "FarmaShop.jsonl").write_text("".join(json.dumps(x) + "\n" for x in farma), encoding="utf-8")
    botiga = [_fila("Botiga", None, "B1", "Shampoo Pantene 400 ml", "Pantene", 300)]
    (carpeta / "Botiga.jsonl").write_text("".join(json.dumps(x) + "\n" for x in botiga), encoding="utf-8")
    return carpeta


@pytest.fixture
def almacen(tmp_path, monkeypatch):
    a = alm.AlmacenLocal(tmp_path / "storage")
    monkeypatch.setattr(cat, "_almacen", lambda: a)
    cat.olvidar()
    cat._en_curso.clear()
    cat._ultimo.clear()
    yield a
    cat.olvidar()
    cat._en_curso.clear()
    cat._ultimo.clear()


def _dos_semanas(tmp_path, a):
    paso.correr(_semana(tmp_path / "s1", {}), LUNES, a, _seccionador(), REFS)
    return paso.correr(_semana(tmp_path / "s2", {"1": 110, "2": 90, "S1": 200}), LUNES_2, a, _seccionador(), REFS)


# ── Nombres y claves ──────────────────────────────────────────────────────────

def test_nombres_y_claves_fijas():
    assert cat.slug("Electro y Tecnología") == "electro-y-tecnologia" and cat.slug("Ta-Ta") == "ta-ta"
    assert cat.nombre_de_cadena("Geant") == "Géant" and cat.nombre_de_cadena("FarmaShop") == "FarmaShop"
    assert cat.seccion_de("Almacén > Galletas") == "Almacén" and cat.seccion_de("") == cat.SIN_SECCION
    assert cat.es_seccion("Almacén") and cat.es_seccion("Almacén > Galletas") and cat.es_seccion(cat.SIN_SECCION)
    assert not cat.es_seccion("Carnes") and not cat.es_seccion("Almacén > ") and not cat.es_seccion("../x")
    claves = [cat.clave_indice(LUNES), cat.clave_seccion(LUNES, "Almacén > Galletas", "Géant"),
              cat.clave_seccion(LUNES, cat.SIN_SECCION, "El Dorado"), cat.clave_al_dia(LUNES, "Ta-Ta"),
              cat.clave_al_dia_indice(LUNES)]
    assert claves[1] == "catalogo/2026-12-21/almacen/geant.json.gz"
    assert all(alm.CLAVE_CATALOGO.match(k) for k in claves)
    with pytest.raises(ValueError):
        cat.clave_indice("21/12/2026")


def test_lo_viejo_se_borra_el_detalle_a_las_4_semanas_y_el_indice_al_anio():
    semanas = ["2025-12-01", "2026-11-30", "2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28"]
    claves = [k for f in semanas for k in (cat.clave_indice(f), cat.clave_seccion(f, "Almacén", "Disco"),
                                           cat.clave_al_dia(f, "Disco"))]
    borrar = set(cat.a_borrar(claves, date(2026, 12, 28)))
    assert cat.fechas(claves) == semanas
    assert cat.clave_indice("2025-12-01") in borrar and cat.clave_indice("2026-11-30") not in borrar
    assert {cat.clave_seccion(f, "Almacén", "Disco") for f in semanas[:2]} <= borrar
    assert not {cat.clave_seccion(f, "Almacén", "Disco") for f in semanas[2:]} & borrar
    assert cat.clave_al_dia("2026-11-30", "Disco") in borrar and cat.clave_al_dia("2026-12-28", "Disco") not in borrar


def test_lo_que_cambio_de_una_semana_a_otra():
    assert cat.cambio(110, "UYU", 100, "UYU") == pytest.approx(0.1)
    assert cat.cambio(100.004, "UYU", 100, "UYU") == 0.0                      # el redondeo del sitio
    assert cat.cambio(3, "USD", 120, "UYU") is None                            # otra moneda: no se compara
    assert cat.cambio(None, "UYU", 100, "UYU") is None
    filas = [["1", "a", "", "", 110, None, "UYU", "si", ""], ["2", "b", "", "", 90, None, "UYU", "no", ""],
             ["3", "c", "", "", 300, None, "UYU", "si", ""], ["4", "d", "", "", 50, None, "UYU", "si", ""],
             ["5", "e", "", "", None, None, "UYU", "si", ""]]
    anterior = {"1": (100, "UYU"), "2": (100, "UYU"), "3": (100, "UYU"), "4": (50, "UYU")}
    productos, con_precio, sin_stock, comparados, subieron, bajaron, variacion, nuevos = cat.estadistica(filas, anterior)
    assert (productos, con_precio, sin_stock, comparados, subieron, bajaron, nuevos) == (5, 4, 1, 4, 2, 1, 1)
    # +10 %, -10 %, +200 % (cuenta como +50 % en el promedio) y 0 %.
    assert variacion == pytest.approx((0.1 - 0.1 + 0.5 + 0) / 4)
    assert cat.estadistica(filas, None)[3:] == [None] * 5


def test_como_se_pone_al_dia_cada_cadena_es_lo_que_saben_por_codigo_y_live_search():
    from app.services.scraper import live_search as ls
    from app.services.scraper import por_codigo as pc
    import veredicto_scrapeo as vs
    import verificar_precios as vp

    sucursal = {"Disco": "105", "Devoto": "3009", "Geant": "1501", "Ta-Ta": "tatauymontevideo",
                "ElDorado": "eldoradouy2099"}
    for tienda in cat.POR_CODIGO:
        assert pc.sitio_para(tienda, "123", sucursal.get(tienda)), tienda
    assert set(cat.POR_LINK) == set(ls.POR_LINK) - {ls.SUPERENCASA}
    # Cada cadena de los lunes se pone al día de alguna manera, salvo LOi (su índice se baja entero).
    filas = [n for c in vs.DEL_LUNES for n in vp.partes_de(c)]
    assert [t for t in filas if cat.como_se_pone_al_dia(t) is None] == ["LOi"]


# ── El lunes ──────────────────────────────────────────────────────────────────

def test_el_lunes_guarda_cada_producto_con_su_codigo_y_su_link_en_su_seccion(tmp_path, almacen):
    r = paso.correr(_semana(tmp_path / "s1", {}), LUNES, almacen, _seccionador(), REFS)
    assert r["anterior"] is None and set(r["cadenas"]) == {"Disco", "Ta-Ta", "FarmaShop", "Botiga"}
    indice = almacen.leer_json(cat.clave_indice(LUNES))
    disco = indice["cadenas"]["Disco"]
    # Una fila por producto, la de su sucursal de referencia (no la de 999).
    assert disco["productos"] == 4 and disco["sucursal"] == "105" and disco["sucursal_nombre"] == "Sucursal 105"
    assert disco["tienda"] == "Disco" and disco["sin_seccion"] == 1
    assert disco["secciones"]["Almacén"][:3] == [2, 2, 0] and disco["secciones"]["Almacén > Galletas"][0] == 1
    almacen_disco = cat.de_gzip(almacen.leer(cat.clave_seccion(LUNES, "Almacén", "Disco")))
    assert almacen_disco["columnas"] == list(cat.COLUMNAS)
    assert almacen_disco["productos"] == [
        ["1", "Galletitas Maná dulces 400 g", "Maná", "Galletas", 100.0, None, "UYU", "si", "https://disco.prueba/p/1"],
        ["2", "Yerba Canarias 1 kg", "Canarias", "Yerba", 100.0, None, "UYU", "si", "https://disco.prueba/p/2"]]
    assert almacen.leer(cat.clave_seccion(LUNES, cat.SIN_SECCION, "Disco")) is not None
    # Ta-Ta no trajo filas de su sucursal de referencia: va la primera de cada producto, sin decir sucursal.
    tata = indice["cadenas"]["Ta-Ta"]
    assert tata["productos"] == 2 and tata["sucursal"] is None and tata["sucursal_nombre"] == ""
    # FarmaShop y Botiga, cada una con lo suyo; lo sin stock se marca, no se saca.
    assert indice["cadenas"]["FarmaShop"]["secciones"]["Perfumería"][:3] == [1, 1, 1]
    assert indice["cadenas"]["Botiga"]["productos"] == 1
    assert all(v[3] is None for c in indice["cadenas"].values() for v in c["secciones"].values())


def test_una_cadena_por_vuelta_sin_leer_entera_cada_fila_de_otra_sucursal(tmp_path, monkeypatch):
    filas = [_fila("Disco", "105", "1", "a", "", 10), _fila("Disco", "101", "2", "b", "", 11),
             _fila("Devoto", "3009", "1", "a", "", 12), _fila("Devoto", "3500", "3", "c", "", 13),
             {**_fila("Devoto", "3009", "4", "d", "", 14), "sucursal_id": 3009}]
    ruta = tmp_path / "GDU.jsonl"
    ruta.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in filas), encoding="utf-8")
    leidas = []
    loads = json.loads
    monkeypatch.setattr(paso.json, "loads", lambda s, *a, **k: leidas.append(s) or loads(s, *a, **k))
    vueltas = [(t, sorted(p)) for t, p in paso.leer_jsonl(ruta, {"Disco": "105", "Devoto": "3009"})]
    assert vueltas == [("Disco", ["1"]), ("Devoto", ["1", "4"])]
    assert len(leidas) == 3   # solo las de su sucursal de referencia se leen enteras


def test_la_semana_siguiente_se_compara_con_la_anterior(tmp_path, almacen):
    r = _dos_semanas(tmp_path, almacen)
    assert r["anterior"] == LUNES
    disco = almacen.leer_json(cat.clave_indice(LUNES_2))["cadenas"]["Disco"]["secciones"]
    productos, con_precio, sin_stock, comparados, subieron, bajaron, variacion, nuevos = disco["Almacén"]
    assert (comparados, subieron, bajaron, nuevos) == (2, 1, 1, 0) and variacion == pytest.approx(0.0)
    assert disco["Almacén > Galletas"][4] == 1 and disco["Almacén > Yerba"][5] == 1


def test_sin_el_feed_de_tienda_cada_producto_queda_en_su_seccion_de_antes(tmp_path, almacen):
    paso.correr(_semana(tmp_path / "s1", {}), LUNES, almacen, _seccionador(), REFS)
    r = paso.correr(_semana(tmp_path / "s2", {}), LUNES_2, almacen, paso.Seccionador(), REFS)
    disco = almacen.leer_json(cat.clave_indice(LUNES_2))["cadenas"]["Disco"]["secciones"]
    assert r["cadenas"]["Disco"]["productos"] == 4 and disco["Almacén > Galletas"][0] == 1
    # Farmacity y las de una sola línea, sin clasificar: la de su línea.
    assert paso.Seccionador().de(("x",) * 12, ("Perfumería",), None) == "Perfumería"


def test_otra_corrida_del_mismo_lunes_suma_sus_cadenas_y_lo_viejo_se_va(tmp_path, almacen):
    paso.correr(_semana(tmp_path / "s1", {}), LUNES, almacen, _seccionador(), REFS)
    solo = tmp_path / "solo"
    solo.mkdir()
    (solo / "Botiga.jsonl").write_text(json.dumps(_fila("Botiga", None, "B2", "Galletitas de agua Famosa", "Famosa", 40))
                                       + "\n", encoding="utf-8")
    paso.correr(solo, LUNES, almacen, _seccionador(), REFS)
    indice = almacen.leer_json(cat.clave_indice(LUNES))
    assert set(indice["cadenas"]) == {"Disco", "Ta-Ta", "FarmaShop", "Botiga"}
    assert "Almacén" in indice["cadenas"]["Botiga"]["secciones"]
    assert almacen.leer(cat.clave_seccion(LUNES, "Perfumería", "Botiga")) is None   # ya no tiene Perfumería


def test_el_paso_de_la_corrida_con_el_feed_de_un_archivo(tmp_path, monkeypatch):
    feed = tmp_path / "feed.csv"
    feed.write_text("id;title;price;sale_price;image_link;brand;google_product_category\n" + "".join(
        f"{i};{n};UYU 10;;;{m};{s}\n" for i, (n, m, s) in enumerate(_TIENDA, 1)), encoding="utf-8")
    monkeypatch.setenv("CATALOGO_TI_ARCHIVO", str(feed))
    monkeypatch.setattr(paso, "referencias", lambda: REFS)
    carpeta = _semana(tmp_path / "s1", {})
    storage = tmp_path / "storage"
    assert paso.main(["--dir", str(carpeta), "--fecha", LUNES, "--salida", str(tmp_path / "c.json"),
                      "--carpeta-local", str(storage)]) == 0
    salida = json.loads((tmp_path / "c.json").read_text(encoding="utf-8"))
    assert salida["con_tienda"] is True and salida["archivos"] >= 5 and salida["mb"] >= 0
    indice = alm.AlmacenLocal(storage).leer_json(cat.clave_indice(LUNES))
    assert indice["cadenas"]["Disco"]["secciones"]["Almacén"][0] == 2


# ── Lo que ve la persona ──────────────────────────────────────────────────────

def test_por_cadena_semana_a_semana_las_suyas_primero(tmp_path, almacen):
    _dos_semanas(tmp_path, almacen)
    v = asyncio.run(cat.vista("Almacén", ["Ta-Ta"]))
    assert v["fecha"] == LUNES_2 and v["semanas"] == [LUNES, LUNES_2] and not v["sin_catalogo"]
    assert [c["cadena"] for c in v["cadenas"]] == ["Ta-Ta", "Disco"]
    disco = v["cadenas"][1]
    assert disco["sucursal"] == "Sucursal 105" and disco["se_pone_al_dia"] == "codigo" and disco["al_dia"] is None
    assert disco["semanas"][0]["comparados"] is None and disco["semanas"][1]["subieron"] == 1
    sub = asyncio.run(cat.vista("Almacén > Yerba", []))
    assert [c["cadena"] for c in sub["cadenas"]] == ["Disco", "Ta-Ta"] and sub["cadenas"][0]["semanas"][1]["bajaron"] == 1
    assert asyncio.run(cat.vista("Textiles", []))["cadenas"] == []


def test_sin_catalogo_lo_dice():
    v = cat.armar_vista([], "Almacén", [], None)
    assert v["sin_catalogo"] is True and v["cadenas"] == []


def test_los_productos_con_sus_precios_de_cada_semana_y_el_de_hoy(tmp_path, almacen):
    _dos_semanas(tmp_path, almacen)
    r = asyncio.run(cat.productos("Almacén", "Disco"))
    assert r["semanas"] == [LUNES_2, LUNES] and r["total"] == 2 and r["sucursal"] == "Sucursal 105"
    primero = r["productos"][0]
    assert primero["codigo"] in ("1", "2") and primero["precios"][1] == 100.0
    assert {p["codigo"]: p["cambio"] for p in r["productos"]} == pytest.approx({"1": 0.1, "2": -0.1})
    assert r["productos"][0]["link"].startswith("https://disco.prueba/p/")
    # La búsqueda (sin tildes), la subsección y el orden por nombre.
    assert [p["codigo"] for p in asyncio.run(cat.productos("Almacén", "Disco", q="mana"))["productos"]] == ["1"]
    assert [p["codigo"] for p in asyncio.run(cat.productos("Almacén > Yerba", "Disco"))["productos"]] == ["2"]
    assert [p["nombre"][:4] for p in asyncio.run(cat.productos("Almacén", "Disco", orden="nombre"))["productos"]] == \
        ["Gall", "Yerb"]
    assert asyncio.run(cat.productos("Almacén", "Walmart")) is None
    # Lo puesto al día aparece al lado.
    cat.guardar_al_dia(almacen, LUNES_2, "Disco", "Almacén", {"1": [120, None, "UYU", "si"]}, "2026-12-30T10:00:00-03:00", 2)
    cat.olvidar()
    r = asyncio.run(cat.productos("Almacén", "Disco", orden="nombre"))
    assert r["productos"][0]["al_dia"] == {"precio": 120, "precio_lista": None, "moneda": "UYU", "disponible": "si",
                                           "hecho": "2026-12-30T10:00:00-03:00"}
    assert r["productos"][1]["al_dia"] is None
    v = asyncio.run(cat.vista("Almacén > Galletas", []))
    assert v["cadenas"][0]["al_dia"]["con_precio"] == 1   # lo de la sección entera vale para su subsección


def test_de_a_50_por_pagina():
    filas = [[str(i), f"Producto {i:03d}", "", "", 10.0, None, "UYU", "si", ""] for i in range(120)]
    r = cat.armar_productos({"productos": filas}, [], None, "Almacén", orden="nombre", pagina=3)
    assert (r["total"], r["paginas"], r["pagina"], len(r["productos"])) == (120, 3, 3, 20)
    assert cat.armar_productos({"productos": filas}, [], None, "Almacén", pagina=99)["pagina"] == 3


# ── Poner al día a mitad de semana ────────────────────────────────────────────

def test_cuando_no_se_puede_poner_al_dia():
    indice = {"cadenas": {"Disco": {"tienda": "Disco", "secciones": {"Almacén": [2, 2, 0, None, None, None, None, None]}},
                          "LOi": {"tienda": "LOi", "secciones": {"Almacén": [5, 5, 0, None, None, None, None, None]}}}}
    ahora = datetime(2026, 12, 30, 13, 0, tzinfo=timezone.utc)
    assert cat.por_que_no(indice, {}, "Almacén", "Disco", ahora) is None
    assert cat.por_que_no(indice, {}, "Bebidas", "Disco", ahora).codigo == 404
    assert cat.por_que_no(indice, {}, "Almacén", "LOi", ahora).codigo == 422
    hace_un_rato = {"disco": {"secciones": {"Almacén": {"hecho": (ahora - timedelta(minutes=30)).isoformat()}}}}
    no = cat.por_que_no(indice, hace_un_rato, "Almacén", "Disco", ahora)
    assert no.codigo == 429 and "Se puede de nuevo desde las" in no.motivo
    hace_tres_horas = {"disco": {"secciones": {"Almacén": {"hecho": (ahora - timedelta(hours=3)).isoformat()}}}}
    assert cat.por_que_no(indice, hace_tres_horas, "Almacén", "Disco", ahora) is None


def test_el_trabajo_pregunta_solo_por_los_de_esa_seccion_por_codigo(tmp_path, almacen, monkeypatch):
    from app.jobs import catalogo_al_dia as job
    from app.services.scraper import por_codigo as pc
    from app.services.scraper.adapters import ProductRecord

    _dos_semanas(tmp_path, almacen)
    pedidos = []

    def consultar(sitio, pares, cache):
        pedidos.append((sitio, sorted(pares)))
        return {("1", "105"): ProductRecord(tienda="Disco", url="u", precio=125.0, moneda="UYU", sku="1", disponible="si"),
                ("2", "105"): None}
    monkeypatch.setattr(pc, "consultar", consultar)
    r = job.hacer({"fecha": LUNES_2, "seccion": "Almacén", "cadena": "Disco", "tienda": "Disco", "sucursal": "105"},
                  almacen)
    assert pedidos == [("GDU", [("1", "105"), ("2", "105")])]
    assert (r["pedidos"], r["con_precio"], r["no_aparecen"], r["quedaron"]) == (2, 1, 1, 0)
    al_dia = almacen.leer_json(cat.clave_al_dia(LUNES_2, "Disco"))["precios"]
    assert al_dia["1"][:4] == [125.0, None, "UYU", "si"] and al_dia["2"][3] == cat.NO_APARECE
    indice = almacen.leer_json(cat.clave_al_dia_indice(LUNES_2))
    assert indice["disco"]["secciones"]["Almacén"]["con_precio"] == 1


def test_el_trabajo_por_link_de_a_uno_y_si_el_sitio_no_contesta_deja_de_pedir(monkeypatch):
    from app.jobs import catalogo_al_dia as job
    from app.services.scraper import live_search as ls
    from app.services.scraper.adapters import ProductRecord

    filas = [[str(i), f"P{i}", "", "", 10.0, None, "UYU", "si", f"https://www.elclon.com.uy/p{i}"] for i in range(9)]
    vistos = []

    def leer_link(tienda, url):
        vistos.append(url)
        if url.endswith("p0"):
            return [ProductRecord(tienda=tienda, url=url, precio=12.0, moneda="UYU", sku="0")]
        if url.endswith("p1"):
            return []
        raise RuntimeError("no contestó")
    monkeypatch.setattr(ls, "leer_link", leer_link)
    precios, sin_respuesta, quedaron = job.por_link("ElClon", filas, hasta=float("inf"), pausa=0)
    assert precios == {"0": [12.0, None, "UYU", cat.SIN_DATO], "1": [None, None, None, cat.NO_APARECE]}
    assert sin_respuesta == job.FALLAS_SEGUIDAS and len(vistos) == 2 + job.FALLAS_SEGUIDAS
    assert quedaron == 9 - len(vistos)
    # De una subsección, solo las suyas.
    assert job.productos_de({"productos": [["1", "a", "", "Yerba", 1, None, "UYU", "si", ""],
                                           ["2", "b", "", "Galletas", 1, None, "UYU", "si", ""]]},
                            "Almacén > Yerba") == [["1", "a", "", "Yerba", 1, None, "UYU", "si", ""]]


def test_pedir_al_dia_en_segundo_plano_y_de_a_uno(tmp_path, almacen, monkeypatch):
    from app.core import aparte
    from app.jobs import catalogo_al_dia as job

    _dos_semanas(tmp_path, almacen)
    monkeypatch.setattr(cat, "otro_trabajo", lambda: None)
    lanzados = []

    async def correr(nombre, modulo, entrada, tope_s=0, env=None):
        lanzados.append((modulo, entrada))
        await asyncio.sleep(0)
        r = job.hacer(entrada, almacen) if entrada["cadena"] != "Ta-Ta" else {}
        return {"ok": True, "codigo": 0, "resultado": r, "segundos": 0}
    monkeypatch.setattr(aparte, "correr", correr)
    monkeypatch.setattr(job, "por_link", lambda *a, **k: ({}, 0, 0))

    async def prueba():
        from app.services.scraper import por_codigo as pc
        monkeypatch.setattr(pc, "consultar", lambda sitio, pares, cache: {})
        en_curso = await cat.pedir_al_dia("Almacén", "Disco", "prueba")
        assert en_curso["cadena"] == "Disco" and en_curso["metodo"] == "codigo"
        with pytest.raises(cat.NoSePuede):   # uno por vez
            await cat.pedir_al_dia("Almacén", "Ta-Ta", "prueba")
        await asyncio.gather(*cat._tareas)
        assert cat.corriendo() is None and cat.ultimo()["ok"] is True and cat.ultimo()["pedidos"] == 2
        # La misma sección de la misma cadena, recién puesta al día: en un rato.
        with pytest.raises(cat.NoSePuede) as e:
            await cat.pedir_al_dia("Almacén", "Disco", "prueba")
        assert e.value.codigo == 429
    asyncio.run(prueba())
    assert lanzados[0][0] == cat.TRABAJO and lanzados[0][1] == {
        "fecha": LUNES_2, "seccion": "Almacén", "cadena": "Disco", "tienda": "Disco", "sucursal": "105"}


def test_no_se_pone_al_dia_si_el_servidor_esta_con_otra_cosa(almacen, monkeypatch):
    monkeypatch.setattr(cat, "otro_trabajo", lambda: "los precios de la competencia de la semana")
    with pytest.raises(cat.NoSePuede) as e:
        asyncio.run(cat.pedir_al_dia("Almacén", "Disco", "prueba"))
    assert e.value.codigo == 409 and "los precios de la competencia" in e.value.motivo
    monkeypatch.setattr(cat, "otro_trabajo", lambda: None)
    with pytest.raises(cat.NoSePuede) as e:   # sin catálogo todavía
        asyncio.run(cat.pedir_al_dia("Almacén", "Disco", "prueba"))
    assert e.value.codigo == 404


def test_otro_trabajo_mira_la_de_los_lunes_las_campanas_y_los_trabajos_aparte(monkeypatch):
    from app.core import aparte
    from app.services import campanas_competencia, precios_semana

    monkeypatch.setattr(precios_semana, "corriendo", lambda: None)
    monkeypatch.setattr(campanas_competencia, "corriendo", lambda: None)
    monkeypatch.setattr(aparte, "ocupado", lambda: None)
    assert cat.otro_trabajo() is None
    monkeypatch.setattr(aparte, "ocupado", lambda: "el chequeo diario")
    assert cat.otro_trabajo() == "el chequeo diario"
    monkeypatch.setattr(campanas_competencia, "corriendo", lambda: {"fecha": "x"})
    assert cat.otro_trabajo() == "las campañas de la competencia"


# ── Las rutas ─────────────────────────────────────────────────────────────────

def test_las_rutas_de_los_precios(tmp_path, almacen, monkeypatch):
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter
    from app.main import app
    from app.services import mi_competencia as mc

    _dos_semanas(tmp_path, almacen)

    class _Base:
        async def get(self, modelo, clave):
            return None

        async def commit(self):
            pass

    def usuario(permisos):
        return SimpleNamespace(id=7, email="c@prueba.test", full_name="Comercial", is_superuser=False,
                               es_externo=False, es_comercial=True, permissions=permisos)

    async def db():
        yield _Base()

    async def prueba():
        transporte = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://prueba/api/v1") as c:
            app.dependency_overrides[get_current_user] = lambda: usuario(["calendario.view"])
            assert (await c.get("/mi-competencia/precios")).status_code == 403
            assert (await c.post("/mi-competencia/precios/al-dia", json={"seccion": "Almacén", "cadena": "Disco"})
                    ).status_code == 403
            app.dependency_overrides[get_current_user] = lambda: usuario([mc.PERMISO])
            # Sin perfil: Almacén.
            r = (await c.get("/mi-competencia/precios")).json()
            assert r["seccion"] == "Almacén" and r["tuyas"] == [] and r["puede_poner_al_dia"] is True
            assert [x["cadena"] for x in r["cadenas"]] == ["Disco", "Ta-Ta"]
            # El ejemplo sigue Almacén y Bebidas, y mira sin poner al día.
            e = (await c.get("/mi-competencia/precios", params={"ejemplo": "true"})).json()
            assert e["tuyas"] == ["Almacén", "Bebidas"] and e["puede_poner_al_dia"] is False
            assert (await c.get("/mi-competencia/precios", params={"seccion": "Carnes"})).status_code == 422
            p = (await c.get("/mi-competencia/precios/productos", params={"seccion": "Almacén", "cadena": "Disco"})).json()
            assert p["total"] == 2
            assert (await c.get("/mi-competencia/precios/productos",
                                params={"seccion": "Almacén", "cadena": "Walmart"})).status_code == 404
            monkeypatch.setattr(cat, "otro_trabajo", lambda: "el chequeo diario")
            r = await c.post("/mi-competencia/precios/al-dia", json={"seccion": "Almacén", "cadena": "Disco"})
            assert r.status_code == 409 and "chequeo diario" in r.json()["detail"]
            assert (await c.get("/mi-competencia/precios/al-dia")).json() == {"en_curso": None, "ultimo": None}

    antes = limiter.enabled
    limiter.enabled = False
    app.dependency_overrides[get_db] = db
    try:
        asyncio.run(prueba())
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_db, None)
        limiter.enabled = antes
