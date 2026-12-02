"""Subir los Excel por sucursal al Storage: se borra la semana anterior, se sube lo
nuevo y cada archivo queda con un link de 7 días (Ivan, 02/12/2026). Sin red: S3 falso."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import subir_precios as sp  # noqa: E402


class S3Falso:
    def __init__(self, hay):
        self.objetos = dict.fromkeys(hay, b"viejo")
        self.borrados, self.subidos, self.firmados = [], [], []

    def head_bucket(self, Bucket):
        return {}

    def get_paginator(self, _nombre):
        objetos = self.objetos
        class P:
            def paginate(self, Bucket):
                return [{"Contents": [{"Key": k} for k in list(objetos)]}]
        return P()

    def delete_object(self, Bucket, Key):
        self.borrados.append(Key)
        self.objetos.pop(Key, None)

    def delete_objects(self, Bucket, Delete):
        # Con el boto3 de ahora, el Storage de Supabase lo rechaza: no se usa.
        raise AssertionError("borrado en lote: el Storage de Supabase lo rechaza")

    def upload_file(self, ruta, Bucket, Key, ExtraArgs=None):
        self.subidos.append(Key)
        self.objetos[Key] = Path(ruta).read_bytes()

    def generate_presigned_url(self, _op, Params, ExpiresIn):
        self.firmados.append(ExpiresIn)
        return f"https://s3.falso/{Params['Key']}?firma"


def _carpeta(tmp_path, archivos):
    for a in archivos:
        (tmp_path / a).write_bytes(b"x" * 10)
    (tmp_path / "indice.json").write_text(json.dumps({
        "fecha": "2026-12-07", "cadenas": {"Disco": {"sucursales": 2, "filas": 10}}, "faltan": [],
        "archivos": [{"cadena": "Disco", "archivo": a, "parte": i + 1, "partes": len(archivos),
                      "sucursales": ["Disco A"], "filas": 5, "mb": 0.1} for i, a in enumerate(archivos)],
    }), encoding="utf-8")


def test_borra_lo_viejo_sube_lo_nuevo_y_arma_links_de_7_dias(tmp_path):
    _carpeta(tmp_path, ["Precios Disco 2026-12-07 (parte 1 de 2).xlsx", "Precios Disco 2026-12-07 (parte 2 de 2).xlsx"])
    s3 = S3Falso(["2026-11-30/Precios Disco 2026-11-30.xlsx"])
    salida = sp.subir(tmp_path, s3=s3, bucket="precios-semana")
    assert s3.borrados == ["2026-11-30/Precios Disco 2026-11-30.xlsx"]
    assert s3.subidos == ["2026-12-07/Precios Disco 2026-12-07 (parte 1 de 2).xlsx",
                          "2026-12-07/Precios Disco 2026-12-07 (parte 2 de 2).xlsx"]
    assert set(s3.firmados) == {7 * 24 * 3600}
    assert [a["url"] for a in salida["archivos"]][0].startswith("https://s3.falso/2026-12-07/")
    assert json.loads((tmp_path / "links.json").read_text(encoding="utf-8"))["vence_en_dias"] == 7


def test_los_nombres_van_sin_tildes(tmp_path):
    # El Storage de Supabase contesta «Invalid key» con «Géant» (02/12/2026).
    _carpeta(tmp_path, ["Precios Géant 2026-12-07.xlsx"])
    s3 = S3Falso([])
    salida = sp.subir(tmp_path, s3=s3, bucket="precios-semana")
    assert s3.subidos == ["2026-12-07/Precios Geant 2026-12-07.xlsx"]
    assert salida["archivos"][0]["archivo"] == "Precios Géant 2026-12-07.xlsx"  # el mail lo nombra bien
    assert sp.clave_segura("Fernández Crespo, Piriápolis, Ñandú (parte 1 de 2).xlsx") == \
        "Fernandez Crespo, Piriapolis, Nandu (parte 1 de 2).xlsx"


def test_si_falta_un_archivo_no_borra_nada(tmp_path):
    _carpeta(tmp_path, ["Precios Disco 2026-12-07.xlsx"])
    (tmp_path / "Precios Disco 2026-12-07.xlsx").unlink()
    s3 = S3Falso(["2026-11-30/viejo.xlsx"])
    with pytest.raises(SystemExit):
        sp.subir(tmp_path, s3=s3, bucket="precios-semana")
    assert s3.borrados == [] and s3.subidos == []
