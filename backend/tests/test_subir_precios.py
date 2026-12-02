"""Subir los Excel por sucursal al Storage: se borra la semana anterior, se sube lo
nuevo y cada archivo queda con un link de 7 días (Ivan, 02/12/2026). Sin red: S3 falso."""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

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


def _carpeta(tmp_path, archivos, productos=True):
    """Los archivos como los deja scrapeo_por_sucursal.py: «Precios <cadena> <fecha>[ (parte k de n)].xlsx»,
    cada uno con dos sucursales de 5 productos."""
    lista = []
    for a in archivos:
        (tmp_path / a).write_bytes(b"x" * 10)
        cadena = a.removeprefix("Precios ").split(" 2026-12-07")[0]
        m = re.search(r"\(parte (\d+) de (\d+)\)", a)
        parte, partes = (int(m[1]), int(m[2])) if m else (1, 1)
        sucursales = [f"{cadena} {parte}A", f"{cadena} {parte}B"]
        lista.append({"cadena": cadena, "archivo": a, "parte": parte, "partes": partes,
                      "sucursales": sucursales, "filas": 10, "mb": 0.1,
                      **({"productos": dict.fromkeys(sucursales, 5)} if productos else {})})
    (tmp_path / "indice.json").write_text(json.dumps({
        "fecha": "2026-12-07", "cadenas": {"Disco": {"sucursales": 2, "filas": 10}}, "faltan": ["FarmaShop"],
        "archivos": lista,
    }), encoding="utf-8")


def test_borra_lo_viejo_sube_lo_nuevo_y_arma_links_de_7_dias(tmp_path):
    _carpeta(tmp_path, ["Precios Disco 2026-12-07 (parte 1 de 2).xlsx", "Precios Disco 2026-12-07 (parte 2 de 2).xlsx"])
    s3 = S3Falso(["2026-11-30/Precios Disco 2026-11-30.xlsx", "2026-11-30/manifiesto.json"])
    salida = sp.subir(tmp_path, s3=s3, bucket="precios-semana")
    assert s3.borrados == ["2026-11-30/Precios Disco 2026-11-30.xlsx", "2026-11-30/manifiesto.json"]
    assert s3.subidos == ["2026-12-07/Precios Disco 2026-12-07 (parte 1 de 2).xlsx",
                          "2026-12-07/Precios Disco 2026-12-07 (parte 2 de 2).xlsx",
                          "2026-12-07/manifiesto.json"]
    assert s3.firmados == [7 * 24 * 3600] * 3  # las dos partes y el manifiesto
    assert [a["url"] for a in salida["archivos"]][0].startswith("https://s3.falso/2026-12-07/")
    assert json.loads((tmp_path / "links.json").read_text(encoding="utf-8"))["vence_en_dias"] == 7


def test_los_nombres_van_sin_tildes(tmp_path):
    # El Storage de Supabase contesta «Invalid key» con «Géant» (02/12/2026).
    _carpeta(tmp_path, ["Precios Géant 2026-12-07.xlsx"])
    s3 = S3Falso([])
    salida = sp.subir(tmp_path, s3=s3, bucket="precios-semana")
    assert s3.subidos == ["2026-12-07/Precios Geant 2026-12-07.xlsx", "2026-12-07/manifiesto.json"]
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


def test_el_manifiesto_dice_cada_cadena_con_sus_partes_para_descargar_todo(tmp_path, monkeypatch):
    # Ivan (02/12/2026): «un botón que diga descargar todo» que junte las partes en Excels únicos.
    monkeypatch.delenv("PRECIOS_PAGINA_DESCARGA", raising=False)
    _carpeta(tmp_path, ["Precios Disco 2026-12-07 (parte 1 de 2).xlsx", "Precios Disco 2026-12-07 (parte 2 de 2).xlsx",
                        "Precios Géant 2026-12-07.xlsx"])
    s3 = S3Falso([])
    antes = datetime.now(timezone.utc).replace(microsecond=0)
    salida = sp.subir(tmp_path, s3=s3, bucket="precios-semana")
    despues = datetime.now(timezone.utc)

    m = json.loads(s3.objetos["2026-12-07/manifiesto.json"].decode("utf-8"))
    assert m == json.loads((tmp_path / "manifiesto.json").read_text(encoding="utf-8"))
    assert m["version"] == 1 and m["fecha"] == "2026-12-07" and m["faltan"] == ["FarmaShop"]
    vence = datetime.strptime(m["vence"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    assert antes + timedelta(days=7) <= vence <= despues + timedelta(days=7)
    assert salida["vence"] == m["vence"]

    disco, geant = m["cadenas"]
    # El nombre del Excel unido, con tilde: es el que ve pricing (la clave del Storage va sin).
    assert disco["archivo"] == "Precios Disco 2026-12-07.xlsx"
    assert geant["archivo"] == "Precios Géant 2026-12-07.xlsx"
    assert disco["filas"] == 20 and len(disco["partes"]) == 2
    assert [p["url"] for p in disco["partes"]] == [
        "https://s3.falso/2026-12-07/Precios Disco 2026-12-07 (parte 1 de 2).xlsx?firma",
        "https://s3.falso/2026-12-07/Precios Disco 2026-12-07 (parte 2 de 2).xlsx?firma"]
    assert disco["partes"][1]["sucursales"] == [{"nombre": "Disco 2A", "productos": 5},
                                               {"nombre": "Disco 2B", "productos": 5}]
    assert disco["partes"][0]["filas"] == 10
    assert geant["partes"][0]["url"] == "https://s3.falso/2026-12-07/Precios Geant 2026-12-07.xlsx?firma"

    # El link de «Descargar todo»: la página, con el link del manifiesto codificado.
    link = salida["descargar_todo"]
    assert link == ("https://core-tienda.vercel.app/descargas/precios?m="
                    + quote("https://s3.falso/2026-12-07/manifiesto.json?firma", safe=""))
    assert parse_qs(urlsplit(link).query)["m"] == ["https://s3.falso/2026-12-07/manifiesto.json?firma"]
    assert json.loads((tmp_path / "links.json").read_text(encoding="utf-8"))["descargar_todo"] == link


def test_la_pagina_de_descargar_todo_se_puede_cambiar(tmp_path, monkeypatch):
    # El entorno de pruebas usa su propia web.
    monkeypatch.setenv("PRECIOS_PAGINA_DESCARGA", "https://core-tienda-pruebas.vercel.app/descargas/precios")
    _carpeta(tmp_path, ["Precios Disco 2026-12-07.xlsx"])
    salida = sp.subir(tmp_path, s3=S3Falso([]), bucket="precios-semana")
    assert salida["descargar_todo"].startswith("https://core-tienda-pruebas.vercel.app/descargas/precios?m=https%3A%2F%2F")


def test_un_indice_sin_productos_por_sucursal_no_borra_nada(tmp_path):
    # Sin los productos de cada sucursal, la página no puede armar la hoja «Sucursales».
    _carpeta(tmp_path, ["Precios Disco 2026-12-07.xlsx"], productos=False)
    s3 = S3Falso(["2026-11-30/viejo.xlsx"])
    with pytest.raises(SystemExit, match="productos"):
        sp.subir(tmp_path, s3=s3, bucket="precios-semana")
    assert s3.borrados == [] and s3.subidos == []


def test_links_json_trae_para_el_mail_cuanto_baja_descargar_todo_y_de_que_tope(tmp_path):
    # Revisión del 02/12/2026: cada «Descargar todo» baja todas las partes del Storage del proyecto
    # de producción, y el plan gratis de Supabase da 5 GB de transferencia por mes para la base, Auth
    # y Storage juntos. El mail lo dice tal cual, con lo que pesan las partes de esa semana.
    nombres = ["Precios Disco 2026-12-07 (parte 1 de 2).xlsx", "Precios Disco 2026-12-07 (parte 2 de 2).xlsx"]
    _carpeta(tmp_path, nombres)
    for nombre, mb in zip(nombres, (3.4, 1.2)):
        with (tmp_path / nombre).open("r+b") as f:
            f.truncate(int(mb * 1_048_576))
    salida = sp.subir(tmp_path, s3=S3Falso([]), bucket="precios-semana")
    aviso = salida["aviso_descargar_todo"]
    assert aviso.startswith("Cada «Descargar todo» baja unos 5 MB del Storage de la plataforma")
    assert "tope de 5 GB de transferencia por mes compartido con su base de datos" in aviso
    assert aviso.endswith("conviene bajarlo una vez y compartir el archivo, no el link.")
    assert json.loads((tmp_path / "links.json").read_text(encoding="utf-8"))["aviso_descargar_todo"] == aviso
