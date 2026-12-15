"""Los manuales de marca (Ivan, 15/12/2026: «que el Escuadrón Lechuza también los tenga… para la validación
de las placas y materiales»). Ver app/data/marcas.json y app/services/marcas.py."""
import os
import pathlib

from app.services import marcas


def _colores(m: dict) -> list[dict]:
    salida = list(m["colores"])
    for lista in (m.get("colores_de_secciones") or {}).values():
        salida += lista
    return salida


def test_estan_las_dos_marcas_con_lo_basico():
    todas = marcas.todas()
    assert set(todas) == {"tienda_inglesa", "red_expres"}
    for m in todas.values():
        assert m["nombre"] and len(m["colores"]) == 2 and m["logo"]["versiones"]
        assert m["tipografias"]["principal"]["nombre"]
    assert todas["tienda_inglesa"]["tipografias"]["principal"]["nombre"] == "Gotham Rounded"
    assert todas["red_expres"]["tipografias"]["principal"]["nombre"] == "Poppins"
    assert todas["red_expres"]["eslogan"] == "Más ahorro. Más cerca."
    assert set(todas["red_expres"]["colores_de_secciones"]) == {
        "Carnicería", "Fiambrería", "Panadería", "Vinos", "Frutas y verduras", "Rotisería"}


def test_cada_hex_sale_de_su_rgb():
    for clave, m in marcas.todas().items():
        for c in _colores(m):
            assert c["hex"] == marcas.hex_de(c["rgb"]), (clave, c)
            assert len(c["cmyk"]) == 4 and c["pantone"].endswith(" C"), (clave, c)
    assert marcas.hex_de([26, 85, 166]) == "#1A55A6"


def test_el_texto_para_los_agentes():
    ti = marcas.para_agentes("tienda_inglesa")
    assert ti.startswith("MANUAL DE MARCA DE TIENDA INGLESA")
    assert "#1A55A6 · Pantone 2728 C" in ti and "#EE3049 · Pantone 032 C" in ti and "Gotham Rounded" in ti
    re = marcas.para_agentes("red_expres")
    assert "Eslogan: «Más ahorro. Más cerca.»" in re and "Poppins" in re
    assert "Rrss: " in re and "círculo rojo" in re


def test_los_pdf_no_van_al_repo():
    """El repo es público: de los manuales va lo que dicen, nunca los PDF."""
    raiz = pathlib.Path(__file__).resolve().parents[2]
    saltar = {"node_modules", ".next", ".venv", ".git", ".test-build", "__pycache__"}
    pdfs = []
    for carpeta, subcarpetas, archivos in os.walk(raiz):
        subcarpetas[:] = [d for d in subcarpetas if d not in saltar]
        pdfs += [a for a in archivos if a.lower().endswith(".pdf") and "manual" in a.lower()]
    assert pdfs == []
