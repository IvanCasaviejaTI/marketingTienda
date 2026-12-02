"""El Excel para pricing: una fila por producto y sucursal, nunca agrupado (Ivan, 02/12/2026)."""
import json
import sys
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
    assert all(f[9] == "https://x/p" for f in filas)  # el link sin ?sc=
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
