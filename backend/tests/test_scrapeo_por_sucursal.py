"""El Excel para pricing: una fila por producto y sucursal, nunca agrupado (Ivan, 02/12/2026)."""
import json
import re
import sys
import zipfile
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scrapeo_por_sucursal as ps  # noqa: E402


def _jsonl(ruta: Path, filas: list[dict]) -> None:
    ruta.write_text("\n".join(json.dumps(f, ensure_ascii=False) for f in filas) + "\n", encoding="utf-8")


def _fila(cadena, suc, sku, nombre, precio, url="https://x/p?sc=9"):
    return {"cadena": cadena, "sucursal_id": suc, "sucursal": suc, "sku": sku, "barcode": "77" + sku,
            "nombre": nombre, "marca": "M", "categoria": "C", "precio": precio, "precio_lista": None,
            "moneda": "UYU", "url": url}


def _leer(ruta: Path) -> list[tuple]:
    ws = load_workbook(ruta, read_only=True)["Precios"]
    return [tuple(c for c in fila) for fila in ws.iter_rows(min_row=2, values_only=True)]


def test_dos_sucursales_con_el_mismo_precio_son_dos_filas(tmp_path):
    _jsonl(tmp_path / "GDU.jsonl", [
        _fila("Devoto", "Devoto Pocitos", "1", "Arroz 5 kg", 389),
        _fila("Devoto", "Devoto Carrasco", "1", "Arroz 5 kg", 389),
        # dos SKU que se llaman igual en la misma sucursal: dos filas
        _fila("Devoto", "Devoto Pocitos", "2", "Arroz 5 kg", 389),
        # el mismo SKU repetido en la misma sucursal (vino dos veces al paginar): una
        _fila("Devoto", "Devoto Pocitos", "1", "Arroz 5 kg", 389),
        _fila("Disco", "Disco Centro", "1", "Arroz 5 kg", 395),
    ])
    indice = ps.armar(tmp_path, tmp_path / "excel", fecha="2026-12-07")
    devoto = next(a for a in indice["archivos"] if a["cadena"] == "Devoto")
    filas = _leer(tmp_path / "excel" / devoto["archivo"])
    assert len(filas) == 3
    assert sorted((f[0], f[1]) for f in filas) == [("Devoto Carrasco", "1"), ("Devoto Pocitos", "1"), ("Devoto Pocitos", "2")]
    assert all(f[11] == "https://x/p" for f in filas)  # el link sin ?sc=
    assert all(f[10] is None for f in filas)  # un JSONL sin «precio_desde»: vacía
    assert all(f[9] == "Sin dato" for f in filas)  # un JSONL sin «disponible» (GDU no lo dice)
    assert indice["cadenas"]["Disco"] == {"sucursales": 1, "filas": 1}
    assert "Ta-Ta" in indice["faltan"]


def test_las_partes_no_parten_sucursales(tmp_path):
    filas = [_fila("Devoto", f"Devoto {s}", str(k), f"Producto {k}", 10 + k)
             for s in "ABCDE" for k in range(30)]
    _jsonl(tmp_path / "GDU.jsonl", filas)
    indice = ps.armar(tmp_path, tmp_path / "excel", fecha="2026-12-07", filas_por_parte=70)
    archivos = [a for a in indice["archivos"] if a["cadena"] == "Devoto"]
    assert [len(a["sucursales"]) for a in archivos] == [2, 2, 1]
    assert [a["archivo"] for a in archivos][0] == "Precios Devoto 2026-12-07 (parte 1 de 3).xlsx"
    vistas = [s for a in archivos for s in a["sucursales"]]
    assert sorted(vistas) == [f"Devoto {s}" for s in "ABCDE"]  # cada una, una sola vez
    for a in archivos:
        sucs = {f[0] for f in _leer(tmp_path / "excel" / a["archivo"])}
        assert sucs == set(a["sucursales"])


def test_si_pasa_el_tope_de_mb_se_parte_en_dos(tmp_path):
    _jsonl(tmp_path / "GDU.jsonl", [_fila("Disco", f"Disco {s}", str(k), f"P {k}", 1) for s in "AB" for k in range(50)])
    indice = ps.armar(tmp_path, tmp_path / "excel", fecha="2026-12-07", tope_mb=0.0001)
    assert len([a for a in indice["archivos"] if a["cadena"] == "Disco"]) == 2


def test_cada_parte_es_lo_mas_grande_que_entra_en_una_hoja():
    # La página «Descargar todo» pone cada parte en una hoja del Excel unido: con el
    # encabezado, justo las 1.048.576 filas que aguanta una hoja de Excel.
    assert ps.FILAS_POR_PARTE + 1 == 1_048_576


def test_cada_parte_abre_en_sucursales_y_el_indice_dice_sus_productos(tmp_path):
    # La página «Descargar todo» junta las hojas «Precios» de las partes en un libro: si
    # cada una viniera seleccionada, Excel las abriría agrupadas (02/12/2026).
    _jsonl(tmp_path / "GDU.jsonl", [_fila("Devoto", f"Devoto {s}", str(k), f"Producto {k}", 10 + k)
                                    for s, n in (("A", 30), ("B", 20), ("C", 25)) for k in range(n)])
    indice = ps.armar(tmp_path, tmp_path / "excel", fecha="2026-12-07", filas_por_parte=50)
    archivos = [a for a in indice["archivos"] if a["cadena"] == "Devoto"]
    assert [a["productos"] for a in archivos] == [{"Devoto A": 30, "Devoto B": 20}, {"Devoto C": 25}]
    for a in archivos:
        assert sum(a["productos"].values()) == a["filas"]
        ruta = tmp_path / "excel" / a["archivo"]
        wb = load_workbook(ruta)
        assert wb.active.title == "Sucursales"
        assert wb["Sucursales"].sheet_view.tabSelected
        assert not wb["Precios"].sheet_view.tabSelected
        # Lo que la página da por sentado al copiar cada hoja «Precios» tal cual: los
        # textos van en la hoja (no hay tabla compartida), la hoja no tiene vínculos
        # propios y el encabezado usa el estilo 1, el mismo que usa la página para el
        # encabezado de la hoja «Sucursales» del Excel unido.
        with zipfile.ZipFile(ruta) as z:
            nombres = z.namelist()
            assert "xl/sharedStrings.xml" not in nombres
            assert not [n for n in nombres if n.startswith("xl/worksheets/_rels/")]
            for hoja in ("xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml"):
                assert re.search(r'<c r="A1" s="1" t="inlineStr">', z.read(hoja).decode("utf-8"))
