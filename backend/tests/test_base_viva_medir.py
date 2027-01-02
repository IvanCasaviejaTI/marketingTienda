"""La medición de la memoria de la base viva (scripts/base_viva_medir.py): arma la base con Excel de una carpeta, la
carga en un proceso nuevo como el servidor y dice lo medido, sin tocar el Drive."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import base_viva_medir as medir  # noqa: E402
from test_base_viva_drive import _excel  # noqa: E402


def _fila(sucursal, sku, nombre, precio):
    return [sucursal, sku, None, nombre, "Marca", "Almacén", "UYU", precio, None, "Sí", None,
            f"https://x.uy/{sku}/p"]


def test_mide_con_excel_de_una_carpeta_y_rapido_lee_la_ultima_parte(tmp_path, capsys):
    _excel(tmp_path / "Precios Devoto 2026-12-29 (parte 1 de 2).xlsx",
           [_fila("Devoto Punta del Este", str(i), f"Aceite Girasol {i} 900 ml", 100.0 + i) for i in range(30)])
    _excel(tmp_path / "Precios Devoto 2026-12-29 (parte 2 de 2).xlsx",
           [_fila("Devoto Fresh Market Malvín", str(i), f"Aceite Girasol {i} 900 ml", 90.0 + i) for i in range(25)])
    _excel(tmp_path / "Precios Ta-Ta 2026-12-29.xlsx", [_fila("Montevideo", "7", "Yerba Canarias 1 Kg", 250.0)])
    assert medir.main(["--excel-carpeta", str(tmp_path), "--rapido"]) == 0
    salida = capsys.readouterr().out
    resumen = json.loads(salida.split("=== RESUMEN ", 1)[1].splitlines()[0])
    assert resumen["por_cadena"] == {"Devoto": 25, "Ta-Ta": 1}          # de Devoto, solo la última parte
    assert resumen["carga_s"] is not None and resumen["tiempos"]["buscar «aceite de girasol»"]["resultados"] == 25
    assert "=== Cargada en" in salida


def test_elegir_archivos():
    por_cadena = {"Devoto": ["p1", "p2"], "Ta-Ta": ["t"], "AMV": ["a"]}
    assert medir.elegir_archivos(por_cadena, None, True) == {"AMV": ["a"], "Devoto": ["p2"], "Ta-Ta": ["t"]}
    assert medir.elegir_archivos(por_cadena, {"Devoto"}, False) == {"Devoto": ["p1", "p2"]}


def test_al_drive_solo_le_pide_listar_y_bajar():
    class Drive:
        def __init__(self):
            self.pedidos = []

        def listar(self, q, campos=None):
            self.pedidos.append(("listar", q))
            return []

        def api(self, metodo, ruta, **_kw):
            self.pedidos.append((metodo, ruta))
            return "ok"

        def carpeta(self, *_a):
            raise AssertionError("no tenía que llegar acá")

    d = Drive()
    solo = medir.DriveSoloLectura(d)
    assert solo.listar("q") == [] and solo.api("GET", "files/1") == "ok"
    for metodo in ("POST", "PATCH", "DELETE", "PUT"):
        with pytest.raises(PermissionError):
            solo.api(metodo, "files/1")
    with pytest.raises(PermissionError):
        solo.carpeta("Base de productos")
    assert d.pedidos == [("listar", "q"), ("GET", "files/1")]


def test_la_base_que_se_mide_no_llega_al_drive(monkeypatch):
    from app.services import base_viva_drive as bvd

    for nombre in ("FijosEnDrive", "fijos_del_proceso", "subidas_encendidas"):
        monkeypatch.setattr(bvd, nombre, getattr(bvd, nombre))   # se restauran al terminar
    medir.sin_drive_para_la_base(bvd)
    assert bvd.fijos_del_proceso() is None and bvd.subidas_encendidas() is True
    with pytest.raises(PermissionError):
        bvd.FijosEnDrive(object())
