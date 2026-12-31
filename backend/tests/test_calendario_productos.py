"""El Excel de productos de una acción del calendario (30/12/2026): qué lee, qué avisa, qué rechaza, quién lo ve y quién lo
sube, y que queda listo para cruzar por SKU. Productos INVENTADOS."""
from __future__ import annotations

import io
import os
import uuid
from datetime import date

import openpyxl
import pytest

from app.services import calendario_productos as cp
from app.services.clientes_vip_alertas_reglas import parte_en_acciones

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
if URL:
    from sqlalchemy import text
    from test_tablero_agencia_api import Cliente, _persona, correr

TITULOS = ["SKU", "Descripción", "Precio de oferta", "Precio regular"]


def _excel(*hojas: list[list]) -> bytes:
    libro = openpyxl.Workbook()
    libro.remove(libro.active)
    for n, filas in enumerate(hojas):
        hoja = libro.create_sheet(f"Hoja {n}")
        for fila in filas:
            hoja.append(fila)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def test_las_cuatro_columnas_de_ivan():
    productos, avisos = cp.leer_excel(_excel([TITULOS, [123456, "Pan dulce inventado", 199, 259.5], ["000789", " Sidra  inventada ", "$ 1.299", "1.499,90"]]))
    assert productos == [["123456", "Pan dulce inventado", 199.0, 259.5], ["789", "Sidra inventada", 1299.0, 1499.9]]
    assert avisos == []


def test_un_excel_de_verdad_trae_titulo_arriba_y_otras_hojas():
    portada = [["NAVIDAD INVENTADA"], [], ["Vigencia", "del 1 al 24"]]
    lista = [["Promo de prueba"], [], ["Código de barras", "Código", "SKU", "Artículo", "Descripción", "PVP regular", "PVP oferta"],
             [779, 1, 555, "x", "Turrón", 100, 80], [None] * 7, [None, None, None, None, "Total", None, 80], [779, 1, 555, "x", "Turrón", 100, 80]]
    productos, avisos = cp.leer_excel(_excel(portada, lista))
    assert productos == [["555", "Turrón", 80.0, 100.0]]
    assert avisos == ["Un SKU estaba repetido: quedó una vez.", "Una fila no tenía SKU y no se cargó."]


def test_un_excel_que_anota_mal_el_tamano_de_la_hoja():
    """Otros programas escriben «A1» como tamaño: se leía solo la primera columna y decía que faltaba el SKU."""
    import re
    import zipfile

    entrada, salida = io.BytesIO(_excel([TITULOS, [1, "Uno", 5, 6]])), io.BytesIO()
    with zipfile.ZipFile(entrada) as a, zipfile.ZipFile(salida, "w") as b:
        for i in a.infolist():
            datos = a.read(i)
            if i.filename.startswith("xl/worksheets/"):
                datos = re.sub(rb'<dimension ref="[^"]*"', b'<dimension ref="A1"', datos)
                assert b'ref="A1"' in datos
            b.writestr(i, datos)
    assert cp.leer_excel(salida.getvalue())[0] == [["1", "Uno", 5.0, 6.0]]


@pytest.mark.parametrize("fila, donde", [
    (["Artículo", "Descripción", "Oferta"], {"sku": 0, "descripcion": 1, "oferta": 2}),
    (["Producto", "Cod.", "Precio", "Precio promo"], {"descripcion": 0, "sku": 1, "regular": 2, "oferta": 3}),
    (["Precio sin oferta", "SKU"], {"regular": 0, "sku": 1}),
    (["SKU"], {}), (["Nombre", "Precio"], {}), ([], {}),
])
def test_encuentra_las_columnas(fila, donde):
    assert cp.columnas(fila) == donde


@pytest.mark.parametrize("celda, precio", [
    (199, 199.0), ("$ 1.299,50", 1299.5), ("1.299", 1299.0), ("99,90", 99.9), ("99.90", 99.9), ("1,299.50", 1299.5), ("2x1", None), ("UYU 118 c/u", 118.0),
    # Solo pesos (H-215): un descuento, un número negativo o un precio en dólares no se inventan como pesos.
    ("20% OFF", None), ("20%", None), ("-50", None), ("U$S 10", None), ("USD 5", None), ("€ 3", None), ("$U 99", 99.0),
    ("$ 99.-", 99.0), ("99,-", 99.0), ("$1.299", 1299.0), ("120 pesos", 120.0),
    ("", None), (None, None), ("consultar", None), (0, None), (-5, None), (True, None), (float("nan"), None),
])
def test_los_precios(celda, precio):
    assert cp.leer_precio(celda) == precio


@pytest.mark.parametrize("celda, sku", [(123, "123"), (123.0, "123"), ("123.0", "123"), ("  00123 ", "123"), ("AB-12", "AB-12"),
                                        (None, ""), ("Total", ""), (float("inf"), ""), (True, "")])
def test_los_sku(celda, sku):
    assert cp.leer_sku(celda) == sku


def _guardar(libro) -> bytes:
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def test_un_precio_que_no_es_en_pesos_queda_vacio_y_se_avisa():
    """H-215: una celda con formato de porcentaje (20 % es 0,2) o de dólares no es un precio en pesos."""
    libro = openpyxl.Workbook()
    hoja = libro.active
    for fila in (TITULOS, [1, "Uno", 0.2, 100], [2, "Dos", 10, 90], [3, "Tres", "20% OFF", "-50"], [4, "Cuatro", "-", "—"], [5, "Cinco", 80, 99]):
        hoja.append(fila)
    hoja["C2"].number_format = "0%"
    hoja["C3"].number_format = '"US$" #,##0.00'
    productos, avisos = cp.leer_excel(_guardar(libro))
    assert productos == [["1", "Uno", None, 100.0], ["2", "Dos", None, 90.0], ["3", "Tres", None, None], ["4", "Cuatro", None, None],
                         ["5", "Cinco", 80.0, 99.0]]
    assert avisos == ["3 filas tenían un precio que no se pudo leer: quedó vacío."]
    libro = openpyxl.Workbook()
    libro.active.append(TITULOS)
    libro.active.append([1, "Uno", 10, 99])
    libro.active["C2"].number_format = '"U$D" #,##0'
    assert cp.leer_excel(_guardar(libro))[0] == [["1", "Uno", None, 99.0]]
    uno = cp.leer_excel(_excel([TITULOS, [1, "Uno", "2x1", 99]]))[1]
    assert uno == ["1 fila tenía un precio que no se pudo leer: quedó vacío."]


def test_las_filas_ocultas_no_se_cargan():
    """H-216: un Excel filtrado trae las filas que el filtro esconde; no entran, y si un SKU se repite gana la que se ve."""
    libro = openpyxl.Workbook()
    hoja = libro.active
    for fila in (TITULOS, [10, "Se ve", 1, 2], [11, "Oculta", 1, 2], [None], [12, "Oculta repetida", 5, 6], [12, "Visible", 7, 8], [13, "Oculta", 1, 2]):
        hoja.append(fila)
    for r in (3, 5, 7):
        hoja.row_dimensions[r].hidden = True
    productos, avisos = cp.leer_excel(_guardar(libro))
    assert productos == [["10", "Se ve", 1.0, 2.0], ["12", "Visible", 7.0, 8.0]]
    assert avisos == ["3 filas ocultas (o filtradas) no se cargaron."]
    hoja.row_dimensions[5].hidden = hoja.row_dimensions[7].hidden = False
    assert cp.leer_excel(_guardar(libro))[1] == ["Un SKU estaba repetido: quedó una vez.", "1 fila oculta (o filtrada) no se cargó."]


def test_si_todas_las_filas_estan_ocultas_pide_sacar_el_filtro():
    libro = openpyxl.Workbook()
    hoja = libro.active
    for fila in (TITULOS, [10, "Uno", 1, 2], [11, "Dos", 1, 2]):
        hoja.append(fila)
    hoja.row_dimensions[2].hidden = hoja.row_dimensions[3].hidden = True
    with pytest.raises(cp.ExcelInvalido, match="Sacá el filtro"):
        cp.leer_excel(_guardar(libro))


def test_una_hoja_oculta_no_gana():
    """H-216: una hoja oculta con una lista vieja antes de la buena: se lee la que se ve y se avisa."""
    libro = openpyxl.Workbook()
    libro.remove(libro.active)
    vieja, nueva = libro.create_sheet("Vieja"), libro.create_sheet("Nueva")
    vieja.append(TITULOS), vieja.append([111, "Vieja", 1, 2])
    nueva.append(TITULOS), nueva.append([222, "Nueva", 3, 4])
    vieja.sheet_state = "hidden"
    productos, avisos = cp.leer_excel(_guardar(libro))
    assert productos == [["222", "Nueva", 3.0, 4.0]] and avisos == ["1 hoja oculta no se leyó."]
    nueva.delete_rows(1, 2)
    nueva.append(["Nada", "por acá"])
    with pytest.raises(cp.ExcelInvalido, match="hay 1 hoja oculta"):
        cp.leer_excel(_guardar(libro))


def test_filas_ocultas_lee_el_xml_de_la_hoja():
    libro = openpyxl.Workbook()
    hoja = libro.active
    for k in range(1, 8):
        hoja.append([k])
    for r in (2, 6):
        hoja.row_dimensions[r].hidden = True
    abierto = openpyxl.load_workbook(io.BytesIO(_guardar(libro)), read_only=True)
    try:
        assert cp.filas_ocultas(abierto.worksheets[0]) == {2, 6}
    finally:
        abierto.close()


def test_si_falta_una_columna_se_guarda_y_lo_dice():
    productos, avisos = cp.leer_excel(_excel([["SKU", "Descripción"], [1, "Uno"]]))
    assert productos == [["1", "Uno", None, None]] and avisos == ["El Excel no trae el precio de oferta ni el precio regular."]


def test_lo_que_no_sirve_dice_que_hacer(monkeypatch):
    for datos, dice in ((b"no soy un excel", "Excel"), (_excel([["Nombre", "Precio"], ["x", 1]]), "columna SKU"),
                        (_excel([TITULOS]), "ningún producto"), (b"x" * (cp.MAX_BYTES + 1), "pesa más")):
        with pytest.raises(cp.ExcelInvalido, match=dice):
            cp.leer_excel(datos)
    monkeypatch.setattr(cp, "MAX_PRODUCTOS", 2)
    with pytest.raises(cp.ExcelInvalido, match="más de 2 productos"):
        cp.leer_excel(_excel([TITULOS, *[[k, "x", 1, 2] for k in range(1, 5)]]))
    monkeypatch.setattr(cp, "MAX_ABIERTO", 10)
    with pytest.raises(cp.ExcelInvalido, match="demasiado grande"):
        cp.leer_excel(_excel([TITULOS, [1, "x", 1, 2]]))


@_con_base
def test_subir_ver_reemplazar_y_sacar():
    async def prueba(d):
        edita = Cliente(d.http, await _persona(d, "Edita Productos", permisos=("calendario.view", "calendario.edit")))
        mira = Cliente(d.http, await _persona(d, "Mira Productos", permisos=("calendario.view",)))
        nada = Cliente(d.http, await _persona(d, "Sin Calendario", permisos=()))
        barra, header = f"br-{uuid.uuid4().hex[:12]}", f"br-{uuid.uuid4().hex[:12]}"
        async with d.Sesion() as s:
            for i, seccion in ((barra, "comercial"), (header, "header")):
                await s.execute(text("INSERT INTO calendario_barras (id, mundo, seccion, banda, carril, nombre, desde, hasta) VALUES "
                                     "(:i, 'tienda_inglesa', :s, 'MEGA EVENTO', 0, 'Navidad inventada', '2026-12-01', '2026-12-24')"),
                                {"i": i, "s": seccion})
            await s.commit()
        ruta = f"/calendario/barras/{barra}/productos"
        assert (await mira.get(ruta)).json() == {"lista": None}
        assert (await nada.get(ruta)).status_code == 403
        archivo = {"archivo": ("Navidad.xlsx", _excel([TITULOS, [10, "Pan dulce", 199, 259], [11, "Sidra", 99, 120]]))}
        assert (await mira.put(ruta, files=archivo)).status_code == 403
        r = await edita.put(ruta, files=archivo)
        assert r.status_code == 200, r.text
        lista = (await mira.get(ruta)).json()["lista"]
        assert lista["cantidad"] == 2 and lista["archivo"] == "Navidad.xlsx" and lista["subidoPor"] == "Edita Productos"
        assert lista["productos"][0] == {"sku": "10", "descripcion": "Pan dulce", "oferta": 199.0, "regular": 259.0}
        # Uno que no se puede leer no toca la lista que había.
        r = await edita.put(ruta, files={"archivo": ("malo.xlsx", b"cualquier cosa")})
        assert r.status_code == 422 and (await mira.get(ruta)).json()["lista"]["cantidad"] == 2
        # Otro la reemplaza.
        r = await edita.put(ruta, files={"archivo": ("v2.xlsx", _excel([TITULOS, [10, "Pan dulce", 189, 259]]))})
        assert r.json()["lista"]["cantidad"] == 1
        # Lista para el cruce: con los tickets de un cliente (inventados), qué parte era de la acción.
        async with d.Sesion() as s:
            acciones = await cp.skus_de_las_acciones(s, date(2026, 12, 1), date(2026, 12, 31))
            fuera = await cp.skus_de_las_acciones(s, date(2027, 1, 1), date(2027, 1, 31))
        assert acciones[barra]["skus"] == {"10"} and barra not in fuera
        x = parte_en_acciones([("10", 700), ("999", 300)], {barra: acciones[barra]["skus"]})
        assert x["pct"] == 70.0
        # En un header no va; en una que no existe, 404; y la saca solo quien edita.
        assert (await edita.put(f"/calendario/barras/{header}/productos", files=archivo)).status_code == 422
        assert (await edita.get("/calendario/barras/br-no-existe/productos")).status_code == 404
        assert (await mira.delete(ruta)).status_code == 403
        assert (await edita.delete(ruta)).json() == {"lista": None}
        assert (await mira.get(ruta)).json() == {"lista": None}
        # Si se borra la acción, su lista se va con ella (y nada más).
        await edita.put(ruta, files=archivo)
        assert (await edita.delete(f"/calendario/barras/{barra}")).status_code == 200
        async with d.Sesion() as s:
            assert await s.scalar(text("SELECT count(*) FROM calendario_productos WHERE barra_id = :b"), {"b": barra}) == 0
    correr(prueba)
