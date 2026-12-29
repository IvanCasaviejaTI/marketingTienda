"""¿El archivo subido es un Excel (.xlsx) de verdad? (H-203, Ramiro 29/12/2026)

Un archivo vacío, o un PDF o un CSV renombrado a .xlsx, llegaba hasta openpyxl y la persona leía «File is not a zip
file»: en inglés y sin decir qué hacer. En Cenefas, encima, recién al generar. Toda lectura de un Excel de Cenefas y
del Convertidor pasa por acá y, si no se puede abrir, dice lo mismo en castellano.
"""
import io
import logging
import zipfile

import openpyxl

logger = logging.getLogger(__name__)

NO_ES_EXCEL = (
    "Ese archivo no es un Excel (.xlsx) o está vacío. Abrilo en Excel, guardalo como "
    "«Libro de Excel (.xlsx)» y volvé a subirlo."
)


class NoEsExcel(ValueError):
    """El archivo no se puede abrir como Excel. El mensaje es para la persona."""

    def __init__(self, mensaje: str = NO_ES_EXCEL):
        super().__init__(mensaje)


def abrir_libro(datos: bytes, **opciones):
    """openpyxl.load_workbook con el error en castellano.

    Un .xlsx es un ZIP: lo vacío o lo que no es ZIP se frena antes de llamar a
    openpyxl. Lo que es ZIP pero no es un libro (un .docx renombrado) lo frena
    openpyxl, y cualquier cosa que tire al abrirlo quiere decir lo mismo para
    quien lo subió: ese archivo no se puede leer como Excel.
    """
    if not datos or not zipfile.is_zipfile(io.BytesIO(datos)):
        raise NoEsExcel()
    try:
        return openpyxl.load_workbook(io.BytesIO(datos), **opciones)
    except Exception as exc:  # noqa: BLE001 -- todo lo que falle al abrirlo es «no es un Excel»
        logger.info("no se pudo abrir el Excel subido: %s", exc)
        raise NoEsExcel() from exc


def revisar_excel(datos: bytes, nombre: str | None = None) -> None:
    """Frena en la subida un archivo que no se va a poder leer, con su nombre.

    Abre el libro en modo solo lectura: lee el índice de hojas y nada más, así
    que cuesta poco aunque el Excel sea grande.
    """
    try:
        libro = abrir_libro(datos, read_only=True)
    except NoEsExcel:
        if nombre:
            raise NoEsExcel(f"«{nombre}»: {NO_ES_EXCEL[0].lower()}{NO_ES_EXCEL[1:]}") from None
        raise
    libro.close()
