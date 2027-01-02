"""La base viva de verdad (app/services/base_viva_drive.py) y su semilla (scripts/base_viva_semilla.py), sin red: los
archivos fijos en memoria (FijosEnMemoria) o en una carpeta, y Excel armados acá con el formato del scrapeo total.

Ivan (31/12/2026): «tener la dirección de dónde debe ir a buscarlo… siento que ya no trabajaría tanto». Lo que se
cuida: que cargue sin hacer esperar, que busque bien y rápido, que guarde solo lo que cambió, que nunca pise lo que
escribió otro proceso (la semilla de los lunes) y que los veredictos no se pierdan.
"""
from __future__ import annotations

import asyncio
import gzip
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.services import base_viva as bv
from app.services import base_viva_drive as bvd
from app.services.base_viva import ProductoBase, Veredicto

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import base_viva_semilla as semilla  # noqa: E402

LUNES = datetime(2026, 12, 29, 3, 0, tzinfo=timezone.utc)
HOY = datetime(2026, 12, 31, 15, 0, tzinfo=timezone.utc)


def _p(cadena="Ta-Ta", codigo="1", nombre="Aceite Girasol Optimo 900 ml", **kw) -> ProductoBase:
    kw.setdefault("visto_en", LUNES)
    kw.setdefault("precio", 100.0)
    return ProductoBase(id=bv.id_de(cadena, codigo), cadena=cadena, codigo=codigo, nombre=nombre, **kw)


def _base(fijos=None, **kw) -> bvd.BaseEnDrive:
    kw.setdefault("guardar_cada_s", 3600)   # en las pruebas se guarda a mano
    kw.setdefault("cargar_en_hilo", False)
    return bvd.BaseEnDrive(fijos, **kw)


@pytest.fixture(autouse=True)
def _drive_encendido(monkeypatch):
    monkeypatch.setattr(bvd, "subidas_encendidas", lambda: True)
    yield
    bv.usar(None)
    bvd.olvidar()


# --------------------------------------------------------------------------- los archivos

def test_cadena_ida_y_vuelta_y_rechaza_lo_que_no_es():
    filas = [bvd.fila_de(_p(codigo="1", disponible=bv.SI, precio_sin_cambios_desde=date(2026, 12, 20),
                            seccion_ti="Almacén > Aceites", barcode="7790001")),
             bvd.fila_de(_p(codigo="2", nombre="Aceite de Soja", precio=None, link_muerto=True))]
    cadena, vuelta = bvd.decodificar_cadena(bvd.codificar_cadena("Ta-Ta", filas))
    assert cadena == "Ta-Ta" and vuelta == filas
    p = bvd.producto_de("Ta-Ta", vuelta[0])
    assert p == _p(codigo="1", disponible=bv.SI, precio_sin_cambios_desde=date(2026, 12, 20),
                   seccion_ti="Almacén > Aceites", barcode="7790001")
    assert bvd.producto_de("Ta-Ta", vuelta[1]).link_muerto is True
    with pytest.raises(ValueError):
        bvd.decodificar_cadena(gzip.compress(json.dumps({"columnas": ["otra"]}).encode()))


def test_veredictos_ida_y_vuelta():
    v = Veredicto("Ta-Ta:1", "aceite de girasol", True, "es girasol", fecha=HOY, quien=bv.PERSONA, sku_ti="123")
    items = bvd.decodificar_veredictos(bvd.codificar_veredictos([(v.clave, bvd._ver_de(v))]))
    assert [bvd.veredicto_de(k, x) for k, x in items] == [v]


def test_claves_fijas():
    assert bvd.clave_cadena("Estación Hogar") == "Base de productos/Productos/estacion-hogar.json.gz"
    assert bvd.tanda_de("aceite de girasol") == bvd.tanda_de("aceite de girasol") < bvd.TANDAS_VEREDICTOS
    assert bvd.clave_tanda(3) == "Base de productos/Veredictos/03.json.gz"


# --------------------------------------------------------------------------- buscar

def test_buscar_por_palabras_cadenas_y_orden():
    b = _base()
    b._agregar([
        _p("Ta-Ta", "1", "Aceite Girasol Optimo 900 ml", marca="Optimo"),
        _p("Disco", "2", "Aceite de Soja Condesa 900 ml"),
        _p("Geant", "3", "Aceite de Girasol Uruguay 1,5 L"),
        _p("Devoto", "4", "Aceites Girasol Cocinero Pack x 3"),
        _p("Ta-Ta", "5", "Girasol semillas"),
        _p("Ta-Ta", "6", "Smart TV Televisor Samsung 50\" 4K"),
    ])
    assert [p.id for p in asyncio.run(b.buscar("aceite de girasol", None, 10))] == [
        "Ta-Ta:1", "Geant:3", "Devoto:4"]
    assert [p.id for p in asyncio.run(b.buscar("aceite girasol", ["GDU"], 10))] == ["Geant:3", "Devoto:4"]
    assert [p.id for p in asyncio.run(b.buscar("televisores 50", None, 10))] == ["Ta-Ta:6"]
    assert asyncio.run(b.buscar("televisor 5", None, 10)) == []          # 5 no es 50
    assert [p.id for p in asyncio.run(b.buscar("optimo", None, 10))] == ["Ta-Ta:1"]  # también por la marca
    assert len(asyncio.run(b.buscar("aceite", None, 2))) == 2
    assert asyncio.run(b.buscar("de", None, 10)) == []


def test_buscar_salta_los_links_muertos_y_ve_los_nombres_nuevos():
    b = _base()
    b._agregar([_p("Ta-Ta", "1", "Yerba Canarias 1 Kg")])
    assert asyncio.run(b.buscar("yerba 1 kg", None, 10))
    asyncio.run(b.marcar_link_muerto("Ta-Ta:1"))
    assert asyncio.run(b.buscar("yerba", None, 10)) == []
    b._agregar([_p("Ta-Ta", "1", "Yerba Baldo 1 Kg", visto_en=HOY)])   # volvió a aparecer: revive, nombre nuevo
    assert [p.nombre for p in asyncio.run(b.buscar("baldo", None, 10))] == ["Yerba Baldo 1 Kg"]


def test_buscar_rapido_con_muchos_productos():
    b = _base()
    marcas = ["Optimo", "Condesa", "Uruguay", "Cocinero", "Natura", "Rio de la Plata"]
    tipos = ["Aceite Girasol", "Aceite Soja", "Arroz", "Yerba", "Fideos", "Galletas", "Leche", "Detergente"]
    b._agregar(_p(f"C{i % 20}", str(i), f"{tipos[i % 8]} {marcas[i % 6]} {i % 997} ml") for i in range(200_000))
    asyncio.run(b.buscar("aceite girasol", None, 500))   # arma el índice de cada cadena (una vez)
    t0 = time.perf_counter()
    hay = asyncio.run(b.buscar("aceite girasol", None, 500))
    assert len(hay) == 500 and time.perf_counter() - t0 < 1.0


# --------------------------------------------------------------------------- veredictos

def test_veredictos_conocidos_y_confirmados():
    b = _base()
    b._agregar([_p("Ta-Ta", "1", visto_en=LUNES), _p("Geant", "3", visto_en=HOY), _p("Disco", "2")])
    clase = bv.clase_de("Aceite de girasol")
    asyncio.run(b.guardar_veredictos([Veredicto("Ta-Ta:1", clase, True), Veredicto("Geant:3", clase, True),
                                      Veredicto("Disco:2", clase, False, "soja")]))
    assert set(asyncio.run(b.veredictos(clase, None, None))) == {"Ta-Ta:1", "Geant:3", "Disco:2"}
    assert set(asyncio.run(b.veredictos(clase, ["Disco:2", "X:9"], None))) == {"Disco:2"}
    assert [p.id for p, _ in asyncio.run(b.conocidos(clase, None, None))] == ["Geant:3", "Ta-Ta:1"]
    assert [p.id for p, _ in asyncio.run(b.conocidos(clase, ["Ta-Ta"], None))] == ["Ta-Ta:1"]
    # La persona manda: la IA no la pisa.
    asyncio.run(b.guardar_veredictos([Veredicto("Disco:2", clase, True, quien=bv.PERSONA, sku_ti="777")]))
    assert asyncio.run(b.guardar_veredictos([Veredicto("Disco:2", clase, False, sku_ti="777")])) == 0
    assert [p.id for p, v in asyncio.run(b.confirmados_para("777"))] == ["Disco:2"]
    assert asyncio.run(b.veredictos(clase, None, "777"))["Disco:2"].quien == bv.PERSONA


# --------------------------------------------------------------------------- el Drive

def test_se_guarda_solo_lo_que_cambio_y_vuelve_igual():
    fijos = bvd.FijosEnMemoria()
    b = _base(fijos)
    assert b.cargar()
    b._agregar([_p("Ta-Ta", "1"), _p("Disco", "2")])
    asyncio.run(b.guardar_veredictos([Veredicto("Ta-Ta:1", "aceite de girasol", True)]))
    assert b.guardar() == 3      # dos cadenas y una tanda de veredictos (más el índice)
    assert set(fijos.archivos) == {bvd.clave_cadena("Ta-Ta"), bvd.clave_cadena("Disco"),
                                   bvd.clave_tanda(bvd.tanda_de("aceite de girasol")), bvd.CLAVE_INDICE}
    b._agregar([_p("Ta-Ta", "1", precio=120.0, visto_en=HOY)])
    antes = dict(fijos.archivos)
    assert b.guardar() == 1
    assert fijos.archivos[bvd.clave_cadena("Disco")] is antes[bvd.clave_cadena("Disco")]

    otra = _base(fijos)
    assert otra.cargar()
    p = asyncio.run(otra.obtener(["Ta-Ta:1"]))["Ta-Ta:1"]
    assert p.precio == 120.0 and p.precio_sin_cambios_desde == date(2026, 12, 31)
    assert [x.id for x, _ in asyncio.run(otra.conocidos("aceite de girasol", None, None))] == ["Ta-Ta:1"]
    estado = asyncio.run(otra.estado())
    assert estado["productos"] == 2 and estado["veredictos"] == 1 and estado["bytes_en_drive"] > 0


def test_nunca_pisa_lo_que_escribio_otro_proceso():
    fijos = bvd.FijosEnMemoria()
    servidor = _base(fijos)
    servidor.cargar()
    servidor._agregar([_p("Ta-Ta", "1", precio=100.0, visto_en=LUNES)])
    servidor.guardar()
    # La semilla del lunes (otro proceso) suma un producto y pone al día otro.
    lunes = _base(fijos)
    lunes.cargar()
    lunes._agregar([_p("Ta-Ta", "2", "Aceite Soja", visto_en=LUNES), _p("Ta-Ta", "1", precio=95.0, visto_en=HOY)])
    lunes.guardar()
    # El servidor, que no sabía nada, cambia el 1 con algo más viejo y guarda: se fusiona, no se pisa.
    servidor._agregar([_p("Ta-Ta", "1", precio=101.0, visto_en=LUNES + timedelta(hours=1), marca="Optimo")])
    servidor.guardar()
    final = _base(fijos)
    final.cargar()
    productos = asyncio.run(final.obtener(["Ta-Ta:1", "Ta-Ta:2"]))
    assert set(productos) == {"Ta-Ta:1", "Ta-Ta:2"}
    assert productos["Ta-Ta:1"].precio == 95.0 and productos["Ta-Ta:1"].marca == "Optimo"


def test_trae_lo_nuevo_del_drive_sin_cambios_propios():
    fijos = bvd.FijosEnMemoria()
    servidor = _base(fijos, revisar_cada_s=0)
    servidor.cargar()
    otro = _base(fijos)
    otro.cargar()
    otro._agregar([_p("Ta-Ta", "9", "Yerba Canarias 1 Kg")])
    otro.guardar()
    servidor._revisar_remoto()
    assert [p.id for p in asyncio.run(servidor.buscar("yerba", None, 5))] == ["Ta-Ta:9"]


def test_no_espera_la_carga_y_lo_de_antes_no_se_pierde():
    fijos = bvd.FijosEnMemoria()
    sembrada = _base(fijos)
    sembrada.cargar()
    sembrada._agregar([_p("Ta-Ta", "1", "Yerba Canarias 1 Kg")])
    sembrada.guardar()
    fijos.demora = 0.3   # el Drive tarda: cada pedido, 0,3 s

    b = bvd.BaseEnDrive(fijos, guardar_cada_s=3600, cargar_en_hilo=True)
    t0 = time.perf_counter()
    assert asyncio.run(b.buscar("yerba", None, 5)) == []      # todavía cargando: contesta vacío, al toque
    assert time.perf_counter() - t0 < 0.2
    asyncio.run(b.agregar_o_actualizar([_p("Ta-Ta", "2", "Yerba Baldo 1 Kg", visto_en=HOY)]))
    assert b.guardar() == 0                                   # nunca guarda a medias antes de cargar
    for _ in range(100):
        if b.lista:
            break
        time.sleep(0.05)
    assert b.lista
    assert {p.id for p in asyncio.run(b.buscar("yerba", None, 5))} == {"Ta-Ta:1", "Ta-Ta:2"}


def test_sin_drive_o_con_el_drive_caido():
    b = _base(None)
    assert b.lista and asyncio.run(b.buscar("x", None, 5)) == [] and b.guardar() == 0
    fijos = bvd.FijosEnMemoria()
    fijos.falla = OSError("sin red")
    caida = _base(fijos)
    assert caida.cargar() is False and not caida.lista
    assert asyncio.run(caida.conocidos("x", None, None)) == []
    assert asyncio.run(caida.estado())["error"] == "OSError"


def test_drive_de_verdad_usa_los_archivos_fijos_del_almacen():
    """Con el almacén de mentira (almacen.EnMemoria): reemplazar_fijo (origen core-tienda-fijo, que el barrido de
    huérfanos no ve) y un solo listado para todo."""
    from app.services import almacen

    class DriveDeMentira:
        def __init__(self, donde):
            self.donde = donde

        def listar(self, q, campos=None):
            assert "core-tienda-fijo" in q
            return [{"id": f["id"], "size": len(f["datos"]), "appProperties": {"clave": f["clave"]}}
                    for f in self.donde.archivos.values() if f.get("origen") == almacen.ORIGEN_FIJO]

    donde = almacen.EnMemoria()
    donde.drive = lambda: DriveDeMentira(donde)
    fijos = bvd.FijosEnDrive(almacen.Almacen(donde))
    b = _base(fijos)
    b.cargar()
    b._agregar([_p("Ta-Ta", "1")])
    b.guardar()
    assert all(f["origen"] == almacen.ORIGEN_FIJO for f in donde.archivos.values())
    assert donde.todos() == []        # lo que lista el barrido de huérfanos: nada de la base
    b._agregar([_p("Ta-Ta", "1", precio=130.0, visto_en=HOY)])
    b.guardar()
    assert len([f for f in donde.archivos.values() if f["clave"] == bvd.clave_cadena("Ta-Ta")]) == 1
    otra = _base(fijos)
    otra.cargar()
    assert asyncio.run(otra.obtener(["Ta-Ta:1"]))["Ta-Ta:1"].precio == 130.0


def test_la_interfaz_usa_la_base_del_proceso(monkeypatch):
    monkeypatch.setattr(bvd, "fijos_del_proceso", lambda: None)
    bv.usar(None)
    bvd.olvidar()
    asyncio.run(bv.agregar_o_actualizar([_p("Ta-Ta", "1", "Yerba Canarias 1 Kg")]))
    assert [p.id for p in asyncio.run(bv.buscar("yerba"))] == ["Ta-Ta:1"]
    assert asyncio.run(bv.estado())["productos"] == 1


# --------------------------------------------------------------------------- la semilla

def _excel(ruta: Path, filas: list[list], disponible: bool = True) -> None:
    import xlsxwriter

    cabeza = ["Sucursal", "SKU", "Código de barras", "Producto", "Marca", "Categoría", "Moneda", "Precio",
              "Precio sin descuento"] + (["Disponible", "Precio sin cambios desde"] if disponible else []) + ["Link"]
    wb = xlsxwriter.Workbook(str(ruta))
    ws = wb.add_worksheet("Precios")
    ws.write_row(0, 0, cabeza)
    for i, f in enumerate(filas, start=1):
        ws.write_row(i, 0, f)
    wb.close()


def test_archivos_por_cadena_y_fecha():
    nombres = ["Precios Devoto 2026-12-29 (parte 2 de 2).xlsx", "Precios Devoto 2026-12-29 (parte 1 de 2).xlsx",
               "Precios Géant 2026-12-29.xlsx", "Precios Cover Company 2026-12-29.xlsx", "otra cosa.xlsx"]
    assert semilla.archivos_por_cadena(nombres) == {
        "Devoto": ["Precios Devoto 2026-12-29 (parte 1 de 2).xlsx", "Precios Devoto 2026-12-29 (parte 2 de 2).xlsx"],
        "Geant": ["Precios Géant 2026-12-29.xlsx"], "CoverCompany": ["Precios Cover Company 2026-12-29.xlsx"]}
    assert semilla.fecha_de(nombres) == "2026-12-29"
    assert semilla.cuando_de("2026-12-29") == datetime(2026, 12, 29, 3, 0, tzinfo=timezone.utc)


def test_elegir_se_queda_con_la_sucursal_preferida():
    filas = [{"sucursal": "Devoto Punta del Este", "sku": "1", "producto": "Arroz", "precio": 60},
             {"sucursal": "Devoto Fresh Market Malvín", "sku": "1", "producto": "Arroz", "precio": 55},
             {"sucursal": "Devoto Punta del Este", "sku": "2", "producto": "Fideos", "precio": 40},
             {"sucursal": "Devoto Punta del Este", "sku": "3", "producto": "Sin precio", "precio": None}]
    elegidas = semilla.elegir(filas, "Devoto")
    assert elegidas["1"]["precio"] == 55 and elegidas["2"]["precio"] == 40 and "3" not in elegidas


def test_semilla_de_excel_a_una_carpeta_y_otra_vez_fusiona(tmp_path):
    excel = tmp_path / "excel"
    excel.mkdir()
    _excel(excel / "Precios Ta-Ta 2026-12-29.xlsx", [
        ["Montevideo", "100", "7790001", "Aceite Girasol Optimo 900 ml", "Optimo", "Almacén", "UYU", 99.0, 120.0, "Sí",
         "antes del 20/12/2026", "https://www.tata.com.uy/aceite/p"],
        ["Maldonado", "100", "7790001", "Aceite Girasol Optimo 900 ml", "Optimo", "Almacén", "UYU", 105.0, None, "Sí",
         None, "https://www.tata.com.uy/aceite/p"],
        ["Montevideo", "200", None, "Yerba Canarias 1 Kg", "Canarias", "Almacén", "UYU", 250.0, None, "No", None,
         "https://www.tata.com.uy/yerba/p"]])
    _excel(excel / "Precios AMV 2026-12-29.xlsx", [
        ["Web (precio único)", "10586", None, "Access Point TP-LINK 13DBI", "TPLINK", "RED", "USD", 65, None,
         "https://amvstore.com.uy/x"]], disponible=False)
    base = tmp_path / "base"
    assert semilla.main(["--excel-carpeta", str(excel), "--salida", str(base), "--informe",
                         str(tmp_path / "i.json")]) == 0
    informe = json.loads((tmp_path / "i.json").read_text(encoding="utf-8"))
    assert informe["productos"] == 3 and informe["cadenas"]["Ta-Ta"]["filas"] == 2
    b = _base(bvd.FijosEnCarpeta(base))
    assert b.cargar()
    p = asyncio.run(b.obtener(["Ta-Ta:100"]))["Ta-Ta:100"]
    assert (p.precio, p.precio_lista, p.disponible, p.tamano, p.barcode) == (99.0, 120.0, bv.SI, "900 ml", "7790001")
    assert p.precio_sin_cambios_desde == date(2026, 12, 20)
    assert asyncio.run(b.obtener(["AMV:10586"]))["AMV:10586"].moneda == "USD"
    assert asyncio.run(b.estado())["semilla"]["fecha"] == "2026-12-29"
    # Un veredicto guardado entre medio no se pierde cuando la semilla vuelve a correr.
    asyncio.run(b.guardar_veredictos([Veredicto("Ta-Ta:200", "yerba 1 kg", True)]))
    b.guardar()
    assert semilla.main(["--excel-carpeta", str(excel), "--salida", str(base)]) == 0
    otra = _base(bvd.FijosEnCarpeta(base))
    otra.cargar()
    assert [x.id for x, _ in asyncio.run(otra.conocidos("yerba 1 kg", None, None))] == ["Ta-Ta:200"]


def test_semilla_de_los_jsonl_del_lunes(tmp_path, monkeypatch):
    """La corrida de los lunes: la fila de la sucursal de referencia (o la primera), con «Disponible» y «Precio sin
    cambios desde», y la sección del catálogo de la semana."""
    import catalogo_competencia as cc

    monkeypatch.setattr(cc, "referencias", lambda: {"Disco": "105"})
    columnas = ["cadena", "sucursal_id", "sucursal", "sku", "barcode", "nombre", "marca", "categoria", "precio",
                "precio_lista", "moneda", "disponible", "disponible_detalle", "precio_desde", "url", "bajado"]

    def fila(*valores):
        return json.dumps(dict(zip(columnas, valores)), ensure_ascii=False)

    (tmp_path / "GDU.jsonl").write_text("\n".join([
        fila("Disco", "200", "Disco Pocitos", "1", None, "Arroz Saman 1 Kg", "Saman", "", 60.0, None, "UYU", "sin dato",
             None, "2026-11-02", "https://www.disco.com.uy/arroz/p?sc=200", "x"),
        fila("Disco", "105", "Disco Scoseria", "1", None, "Arroz Saman 1 Kg", "Saman", "", 55.0, None, "UYU", "sin dato",
             None, "<2026-12-28", "https://www.disco.com.uy/arroz/p?sc=105", "x"),
        fila("Disco", "200", "Disco Pocitos", "2", None, "Fideos Adria", "Adria", "", 40.0, None, "UYU", "sin dato",
             None, None, "https://www.disco.com.uy/fideos/p?sc=200", "x"),
        fila("Disco", "300", "Disco Carrasco", "2", None, "Fideos Adria", "Adria", "", 41.0, None, "UYU", "sin dato",
             None, None, "https://www.disco.com.uy/fideos/p?sc=300", "x"),
    ]) + "\n", encoding="utf-8")
    (tmp_path / "Ta-Ta.jsonl").write_text(fila(
        "Ta-Ta", "tatauymontevideo", "Montevideo", "9", "779", "Yerba Canarias 1 Kg", "Canarias", "", 250.0, 270.0,
        "UYU", "no", "sin stock", None, "https://www.tata.com.uy/yerba/p", "x") + "\n", encoding="utf-8")
    hay = dict(semilla.de_jsonl(tmp_path, "2027-01-04", {("Disco", "1"): "Almacén > Arroz"}))
    disco = {p.codigo: p for p in hay["Disco"]}
    assert disco["1"].precio == 55.0 and disco["1"].precio_sin_cambios_desde == date(2026, 12, 28)
    assert disco["1"].link == "https://www.disco.com.uy/arroz/p" and disco["1"].seccion_ti == "Almacén > Arroz"
    assert disco["2"].precio == 40.0                          # sin la de referencia: la primera
    yerba = hay["Ta-Ta"][0]
    assert (yerba.disponible, yerba.precio_lista, yerba.barcode, yerba.tamano) == (bv.NO, 270.0, "779", "1 kg")
    assert yerba.visto_en == datetime(2027, 1, 4, 3, 0, tzinfo=timezone.utc)


def test_archivo_de_a_lineas_con_codigos_raros_y_texto():
    t = bvd.Tabla("DIMM", [bvd.fila_de(_p("DIMM", 'a"b\\c', "Mate de calabaza")),
                           bvd.fila_de(_p("DIMM", "u:12ab", "Termo Stanley 1 L", link_muerto=True))])
    vuelta = bvd.decodificar_tabla(bvd.codificar_crudas("DIMM", t.crudas(), t.texto()))
    assert vuelta.filas == t.filas and vuelta.texto() == t.texto()
    assert vuelta.fila('a"b\\c')[bvd.F_NOMBRE] == "Mate de calabaza"
    assert vuelta.buscar(["termo"]) == [] and len(vuelta.buscar(["mate"])) == 1   # el muerto no aparece
