"""Un Excel vacío o que no es Excel dice qué pasa y qué hacer, en castellano (H-203, Ramiro 29/12/2026).

Antes: «File is not a zip file», en Cenefas recién al generar y en el Convertidor en /columnas y /preview. Ahora:
«Ese archivo no es un Excel (.xlsx) o está vacío…», y en Cenefas al cargarlo (al crear el lote o la corrida suelta),
con el nombre del archivo. Sin base: las rutas cortan antes de tocarla.
"""
import asyncio
import io
import zipfile
from types import SimpleNamespace

import openpyxl
import pytest
from fastapi import BackgroundTasks, HTTPException, UploadFile

from app.api.routes import cenefas_convertidor as conv
from app.api.routes import cenefas_v2
from app.services.cenefas import data_engine
from app.services.cenefas.convertidor import ConvertidorParseError, leer_filas, listar_hojas
from app.services.cenefas.excel_valido import NO_ES_EXCEL, NoEsExcel, abrir_libro, revisar_excel

PERSONA = SimpleNamespace(id=1, is_superuser=False, permissions=["cenefas.generate", "cenefas.convertidor.view"])


def _xlsx_bueno() -> bytes:
    wb = openpyxl.Workbook()
    wb.active.title = "Cenefas"
    wb.active.append(["codigo", "descripcion", "precioOferta"])
    wb.active.append(["1", "Copa", "75"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _docx_renombrado() -> bytes:
    """Un ZIP que no es un libro de Excel (como un .docx con otra extensión)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document/>")
    return buf.getvalue()


MALOS = {
    "vacio": b"",
    "texto": b"codigo;descripcion\n1;Copa\n",
    "pdf": b"%PDF-1.4 cualquier cosa",
    "zip_que_no_es_excel": _docx_renombrado(),
}


@pytest.mark.parametrize("nombre", list(MALOS))
def test_lo_que_no_es_excel_dice_que_hacer_en_castellano(nombre):
    with pytest.raises(NoEsExcel) as e:
        abrir_libro(MALOS[nombre])
    assert str(e.value) == NO_ES_EXCEL
    assert "zip" not in str(e.value).lower()


def test_un_excel_de_verdad_se_abre():
    assert abrir_libro(_xlsx_bueno(), read_only=True).sheetnames == ["Cenefas"]
    revisar_excel(_xlsx_bueno(), "bueno.xlsx")  # no tira


def test_al_revisar_la_subida_se_nombra_el_archivo():
    with pytest.raises(NoEsExcel) as e:
        revisar_excel(b"", "promo-enero.xlsx")
    assert str(e.value).startswith("«promo-enero.xlsx»: ese archivo no es un Excel (.xlsx) o está vacío")


@pytest.mark.parametrize("nombre", list(MALOS))
def test_el_convertidor_lo_dice_al_leer_las_hojas_y_las_filas(nombre):
    with pytest.raises(ConvertidorParseError) as e:
        listar_hojas(MALOS[nombre], "listado.xlsx")
    assert str(e.value) == NO_ES_EXCEL
    with pytest.raises(ConvertidorParseError):
        leer_filas(MALOS[nombre], "listado.xlsx")


def test_el_motor_de_cenefas_lo_dice_al_generar():
    with pytest.raises(NoEsExcel):
        data_engine.load_products_con_headers(b"")
    productos, _ = data_engine.load_products_con_headers(_xlsx_bueno())
    assert productos[0]["descripcion"] == "Copa"


def _subida(contenido: bytes, nombre="vacio.xlsx") -> UploadFile:
    return UploadFile(file=io.BytesIO(contenido), filename=nombre)


def test_cenefas_lo_frena_al_cargar_el_lote_con_el_nombre():
    with pytest.raises(HTTPException) as e:
        asyncio.run(cenefas_v2.create_lote(
            BackgroundTasks(), None, excels=[_subida(_xlsx_bueno(), "bueno.xlsx"), _subida(b"")],
            pares_json='[{"excel": "vacio.xlsx", "templates": ["00000000-0000-0000-0000-000000000000"]}]',
            vigencia="", legales="", usar_legales=False, image_overrides_json="{}", current_user=PERSONA, db=None,
        ))
    assert e.value.status_code == 400
    assert e.value.detail.startswith("«vacio.xlsx»: ese archivo no es un Excel")


def test_cenefas_lo_frena_al_cargar_la_corrida_suelta():
    with pytest.raises(HTTPException) as e:
        asyncio.run(cenefas_v2.create_job(
            BackgroundTasks(), None, excel=_subida(MALOS["pdf"], "listado.xlsx"), format_id=None, export_type="pptx",
            builtin_slug="a4", template_id=None, template_upload=None, vigencia="", legales="", usar_legales=False,
            image_overrides_json="{}", current_user=PERSONA, db=None,
        ))
    assert e.value.status_code == 400 and "no es un Excel" in e.value.detail


def test_el_convertidor_lo_dice_en_columnas():
    columnas = getattr(conv.columnas, "__wrapped__", conv.columnas)
    with pytest.raises(HTTPException) as e:
        asyncio.run(columnas(None, excel=_subida(b"", "listado.xlsx"), _=PERSONA, db=None))
    assert e.value.status_code == 400
    assert e.value.detail == NO_ES_EXCEL
