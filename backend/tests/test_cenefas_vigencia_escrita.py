"""La vigencia que se escribe en la pantalla gana (H-167, 17/12/2026).

Una persona de Redexpres escribió «Del 18 al 24/12» y las cenefas salieron con
«Válido del 24.8 al 27.9», la que traía cada fila del Excel (la plantilla de
ejemplo la trae). Lo escrito en la pantalla es lo último que decidió la persona:
si no está vacío, va en todas las cenefas. Vacío, sigue valiendo la del Excel
(Ivan pidió el 26/11 que el campo no sea obligatorio). Cuando lo escrito tapa
una vigencia distinta del Excel, la revisión lo avisa.
"""
from app.services.cenefas.data_engine import (
    generate_template_bytes,
    load_products_con_headers,
    process_row,
)
from app.services.cenefas.revision_previa import revisar

H = {"codigo": 0, "descripcion": 1, "precioOferta": 2, "vigencia": 3}


def _fila(vigencia_excel: str) -> tuple:
    return ("610389", "ALFOMBRAS X4 GOMA AUTO", "899", vigencia_excel)


def test_la_escrita_gana_y_queda_la_del_excel_aparte():
    r = process_row(_fila("Válido del 24.8 al 27.9"), H, vigencia="Del 18 al 24/12")
    assert r["vigencia"] == "Del 18 al 24/12"
    assert r["vigenciaExcel"] == "Válido del 24.8 al 27.9"


def test_vacia_vale_la_de_la_fila():
    r = process_row(_fila("Válido del 24.8 al 27.9"), H, vigencia="")
    assert r["vigencia"] == "Válido del 24.8 al 27.9"
    assert "vigenciaExcel" not in r


def test_solo_espacios_cuenta_como_vacia():
    r = process_row(_fila("Válido del 24.8 al 27.9"), H, vigencia="   ")
    assert r["vigencia"] == "Válido del 24.8 al 27.9"
    assert "vigenciaExcel" not in r


def test_las_dos_vacias_queda_vacia():
    r = process_row(_fila(""), H, vigencia="")
    assert r["vigencia"] == ""
    assert "vigenciaExcel" not in r


def test_fila_sin_vigencia_usa_la_escrita_sin_aviso():
    r = process_row(_fila(""), H, vigencia="Del 18 al 24/12")
    assert r["vigencia"] == "Del 18 al 24/12"
    assert "vigenciaExcel" not in r


def test_igual_a_la_del_excel_no_guarda_nada_aparte():
    r = process_row(_fila("Del 18 al 24/12"), H, vigencia="Del 18 al 24/12")
    assert r["vigencia"] == "Del 18 al 24/12"
    assert "vigenciaExcel" not in r


def test_la_escrita_va_sin_los_espacios_de_los_costados():
    r = process_row(_fila(""), H, vigencia="  Del 18 al 24/12 ")
    assert r["vigencia"] == "Del 18 al 24/12"


def test_la_revision_avisa_cinco_de_cinco_con_la_plantilla_de_ejemplo():
    productos, headers = load_products_con_headers(
        generate_template_bytes(), vigencia="Del 18 al 24/12",
    )
    assert len(productos) == 5
    assert all(p["vigencia"] == "Del 18 al 24/12" for p in productos)

    avisos = [h for h in revisar(headers, productos) if h["tipo"] == "vigencia_escrita"]
    assert len(avisos) == 1
    aviso = avisos[0]
    assert aviso["nivel"] == "medio"
    assert aviso["titulo"] == "Se usa la vigencia que escribiste en las 5 cenefas"
    assert aviso["detalle"].startswith("5 de 5 filas traían otra en el Excel")
    assert "«Válido del 24.8 al 27.9»" in aviso["detalle"]
    assert "dejá la vigencia vacía" in aviso["sugerencia"]


def test_sin_vigencia_escrita_la_revision_no_dice_nada():
    productos, headers = load_products_con_headers(generate_template_bytes(), vigencia="")
    assert all(p["vigencia"] == "Válido del 24.8 al 27.9" for p in productos)
    assert not [h for h in revisar(headers, productos) if h["tipo"] == "vigencia_escrita"]


def test_la_vigencia_del_excel_no_aparece_como_columna_sin_cuadro():
    # vigenciaExcel es un dato interno del aviso: no es una variable que la
    # plantilla pueda o deba imprimir.
    productos, headers = load_products_con_headers(
        generate_template_bytes(), vigencia="Del 18 al 24/12",
    )
    hallazgos = revisar(headers, productos, {"codigo", "descripcion", "precioOferta", "vigencia"})
    assert not any("vigenciaExcel" in (h["titulo"] + h["detalle"]) for h in hallazgos)


def test_el_aviso_va_primero_entre_los_de_revisar():
    # Con la plantilla de ejemplo y una plantilla que no imprime casi nada, la
    # revisión trae varios «medio»: el de la vigencia tiene que ser el primero
    # (la pantalla los muestra de a uno, con «Siguiente»).
    productos, headers = load_products_con_headers(
        generate_template_bytes(), vigencia="Del 18 al 24/12",
    )
    hallazgos = revisar(headers, productos, {"descripcion", "precioOferta", "vigencia"})
    medios = [h["tipo"] for h in hallazgos if h["nivel"] == "medio"]
    assert len(medios) > 1
    assert medios[0] == "vigencia_escrita"
