"""El historial de las campañas en el Storage: se bajan los días anteriores (nunca el de hoy), se
sube el día en campanas/AAAA-MM-DD.(json|xlsx) en su propio bucket (el de los precios se borra entero
cada lunes), sin clave sigue sin historial y nunca muestra la dirección del Storage. Sin red: S3 falso."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "campanas"))
import historial_campanas as hc  # noqa: E402


class S3Falso:
    def __init__(self, objetos=None, existe=True):
        self.objetos = {k: b"x" for k in (objetos or [])}
        self.existe = existe
        self.subidos, self.bajados, self.borrados = [], [], []

    def head_bucket(self, Bucket):
        if not self.existe:
            raise RuntimeError("NoSuchBucket")

    def create_bucket(self, Bucket):
        self.existe = True

    def get_paginator(self, _nombre):
        objetos = self.objetos

        class P:
            def paginate(self, Bucket, Prefix=""):
                return [{"Contents": [{"Key": k} for k in sorted(objetos) if k.startswith(Prefix)]}]
        return P()

    def download_file(self, Bucket, Key, Filename):
        self.bajados.append(Key)
        Path(Filename).write_bytes(self.objetos[Key])

    def upload_file(self, Filename, Bucket, Key, ExtraArgs=None):
        self.subidos.append((Key, ExtraArgs["ContentType"]))
        self.objetos[Key] = Path(Filename).read_bytes()

    def delete_object(self, Bucket, Key):
        self.borrados.append(Key)
        self.objetos.pop(Key)


DIAS = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07"]


def _guardados():
    return [f"campanas/{d}.{e}" for d in DIAS for e in ("json", "xlsx")] + ["campanas/aprendizajes.md"]


def test_baja_los_ultimos_dias_antes_de_hoy_y_el_ultimo_es_el_anterior(tmp_path):
    s3 = S3Falso(_guardados())
    r = hc.bajar(s3, "campanas-competencia", tmp_path, "2026-12-07", 3)
    # hoy (07/12) ya estaba guardado (una segunda corrida): no se compara consigo mismo
    assert r == {"anterior": str(tmp_path / "2026-12-04.json"), "dias": ["2026-12-02", "2026-12-03", "2026-12-04"]}
    assert s3.bajados == ["campanas/2026-12-02.json", "campanas/2026-12-03.json", "campanas/2026-12-04.json"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2026-12-02.json", "2026-12-03.json", "2026-12-04.json"]


def test_el_lunes_el_anterior_es_el_viernes_y_sin_nada_guardado_no_hay_anterior(tmp_path):
    assert hc.elegir_dias(DIAS[:4], "2026-12-07", 1) == ["2026-12-04"]
    assert hc.elegir_dias([], "2026-12-07", 10) == []
    assert hc.bajar(S3Falso(existe=False), "b", tmp_path, "2026-12-07", 10) == {"anterior": None, "dias": []}


def test_sube_el_json_y_el_excel_del_dia_y_borra_lo_de_hace_mas_de_un_anio(tmp_path):
    (tmp_path / "campanas_2026-12-07.json").write_text("{}", encoding="utf-8")
    (tmp_path / "campanas_2026-12-07.xlsx").write_bytes(b"xlsx")
    s3 = S3Falso(["campanas/2025-12-05.json", "campanas/2025-12-05.xlsx", "campanas/2025-12-08.json",
                  "campanas/aprendizajes.md", "campanas/procesados.txt"], existe=False)
    assert hc.subir(s3, "campanas-competencia", tmp_path, "2026-12-07") == ["campanas/2026-12-07.json",
                                                                              "campanas/2026-12-07.xlsx"]
    assert s3.existe  # el bucket se crea la primera vez
    assert s3.subidos == [("campanas/2026-12-07.json", "application/json; charset=utf-8"),
                          ("campanas/2026-12-07.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")]
    assert s3.borrados == ["campanas/2025-12-05.json", "campanas/2025-12-05.xlsx"]
    assert "campanas/aprendizajes.md" in s3.objetos and "campanas/procesados.txt" in s3.objetos


def test_si_falta_el_excel_no_sube_nada(tmp_path):
    (tmp_path / "campanas_2026-12-07.json").write_text("{}", encoding="utf-8")
    s3 = S3Falso()
    with pytest.raises(SystemExit, match="campanas_2026-12-07.xlsx"):
        hc.subir(s3, "b", tmp_path, "2026-12-07")
    assert s3.subidos == []


def test_solo_se_guardan_los_aprendizajes_y_los_procesados(tmp_path):
    s3 = S3Falso(["campanas/aprendizajes.md"])
    assert hc.bajar_archivo(s3, "b", "aprendizajes.md", tmp_path / "a.md")
    assert not hc.bajar_archivo(s3, "b", "procesados.txt", tmp_path / "p.txt")  # todavía no hay
    (tmp_path / "p.txt").write_text("id1\n", encoding="utf-8")
    assert hc.subir_archivo(s3, "b", tmp_path / "p.txt", "procesados.txt") == "campanas/procesados.txt"
    with pytest.raises(SystemExit):
        hc.subir_archivo(s3, "b", tmp_path / "p.txt", "../precios-semana/manifiesto.json")
    with pytest.raises(SystemExit):
        hc.bajar_archivo(s3, "b", "2026-12-04.json", tmp_path / "x.json")


def _sin_clave(monkeypatch):
    for v in hc.VARIABLES:
        monkeypatch.delenv(v, raising=False)


def test_sin_la_clave_sigue_sin_historial(monkeypatch, capsys, tmp_path):
    _sin_clave(monkeypatch)
    assert hc.main(["bajar", "--destino", str(tmp_path / "h")]) == 0
    assert "Sin historial: falta la clave del Storage (PRECIOS_S3_*)" in capsys.readouterr().out
    assert hc.main(["subir", "--carpeta", str(tmp_path)]) == 0


def test_un_error_del_storage_no_muestra_su_direccion(monkeypatch, capsys, tmp_path):
    for v in hc.VARIABLES:
        monkeypatch.setenv(v, "https://secreto-del-proyecto.supabase.co/storage/v1/s3")

    def roto():
        raise ConnectionError("Could not connect to https://secreto-del-proyecto.supabase.co/storage/v1/s3")

    monkeypatch.setattr(hc, "_cliente", roto)
    assert hc.main(["bajar", "--destino", str(tmp_path / "h")]) == 1
    salida = capsys.readouterr().out
    assert "ConnectionError" in salida and "secreto" not in salida


def test_usa_su_propio_bucket_y_no_el_de_los_precios(monkeypatch):
    monkeypatch.delenv("CAMPANAS_S3_BUCKET", raising=False)
    assert hc._bucket() == "campanas-competencia"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import subir_precios
    assert "precios-semana" in Path(subir_precios.__file__).read_text(encoding="utf-8")
    assert hc._bucket() != "precios-semana"
