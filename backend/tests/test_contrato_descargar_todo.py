"""El contrato entre los scripts de precios y la página «Descargar todo» (revisión del 02/12/2026).

scrapeo_por_sucursal.py arma las partes y subir_precios.py, el manifiesto; la página
(frontend/lib/precios/unir.ts) lee el manifiesto y une las partes. Cada lado tenía sus
pruebas, pero con datos hechos a mano: si uno cambiaba el nombre de un campo
(«productos», «sucursales», «vence») o XlsxWriter cambiaba cómo escribe una hoja, las dos
suites seguían en verde y la página dejaba de andar.

Esta prueba arma con el código de verdad las partes de dos cadenas chicas (Devoto en dos
partes y Géant en una) y el manifiesto, tal como quedan en el Storage, y los compara con
los de frontend/lib/precios/contrato/, que son los que leen unir.test.ts y
descarga.test.ts (npm run test:precios). Si algo cambió, falla. Para dejarlos al día:

    REGENERAR_CONTRATO=1 python -m pytest -q tests/test_contrato_descargar_todo.py

y después, desde frontend/, npm run test:precios: dice si la página los sigue entendiendo.
"""
import io
import json
import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scrapeo_por_sucursal as ps  # noqa: E402
import subir_precios as sp  # noqa: E402

CONTRATO = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "precios" / "contrato"
# El único Storage del que la página acepta links (HOST_DEL_STORAGE en unir.ts).
STORAGE = "https://hjxdfsvlgybridctpiyu.supabase.co/storage/v1/s3"


class _Reloj(datetime):
    """La hora de la corrida, fija: de ella sale hasta cuándo andan los links (el «vence» del manifiesto)."""

    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 7, 7, 12, tzinfo=timezone.utc)


class _Storage:
    """El Storage, sin red: guarda lo subido y firma los links como S3, con la fecha de _Reloj."""

    def __init__(self):
        self.objetos: dict[str, bytes] = {}

    def head_bucket(self, Bucket):
        return {}

    def get_paginator(self, _nombre):
        class Vacio:
            def paginate(self, Bucket):
                return [{}]
        return Vacio()

    def upload_file(self, ruta, Bucket, Key, ExtraArgs=None):
        self.objetos[Key] = Path(ruta).read_bytes()

    def generate_presigned_url(self, _op, Params, ExpiresIn):
        return (f"{STORAGE}/{Params['Bucket']}/{quote(Params['Key'], safe='/~')}?X-Amz-Algorithm=AWS4-HMAC-SHA256"
                f"&X-Amz-Credential=prueba&X-Amz-Date=20261207T071200Z&X-Amz-Expires={ExpiresIn}"
                "&X-Amz-SignedHeaders=host&X-Amz-Signature=prueba")


def _fila(cadena, sucursal, sku, nombre, precio, desde=None):
    return {"cadena": cadena, "sucursal_id": sucursal, "sucursal": sucursal, "sku": sku, "barcode": "77" + sku,
            "nombre": nombre, "marca": "M", "categoria": "Almacén", "precio": precio, "precio_lista": None,
            "moneda": "UYU", "precio_desde": desde, "url": f"https://x/p/{sku}?sc=9"}


def _armar(tmp_path: Path, monkeypatch) -> dict[str, bytes]:
    """Lo que queda en el Storage después de la corrida: cada archivo, por el nombre con que se sube."""
    datos = tmp_path / "datos"
    datos.mkdir()
    filas = [
        # «Precio sin cambios desde» (31/12/2026): la parte 1 de Devoto con fechas y la 2 sin ninguna, para que la
        # página compruebe que el formato (xl/styles.xml) es el mismo en las dos aunque una no use el de fecha.
        _fila("Devoto", "Devoto Carrasco", "1", "Arroz 5 kg", 389, "2026-03-28"),
        _fila("Devoto", "Devoto Carrasco", "2", "Aceite & vinagre <1 L>", 120.5, "2026-12-07"),
        _fila("Devoto", "Devoto Pocitos", "1", "Arroz 5 kg", 389, "<2026-12-07"),
        _fila("Devoto", "Devoto Punta del Este", "1", "Arroz 5 kg", 399),
        _fila("Devoto", "Devoto Punta del Este", "3", "Ñandú", 10),
        _fila("Geant", "Géant Nuevocentro", "1", "Arroz 5 kg", 379, "2026-11-09"),
    ]
    (datos / "GDU.jsonl").write_text("\n".join(json.dumps(f, ensure_ascii=False) for f in filas) + "\n",
                                     encoding="utf-8")
    destino = tmp_path / "excel"
    # Tres filas por parte: Devoto queda en dos (Carrasco y Pocitos; Punta del Este) y Géant en una.
    ps.armar(datos, destino, fecha="2026-12-07", filas_por_parte=3)
    monkeypatch.setattr(sp, "datetime", _Reloj)
    storage = _Storage()
    sp.subir(destino, s3=storage, bucket="precios-semana")
    return {clave.rsplit("/", 1)[-1]: contenido for clave, contenido in storage.objetos.items()}


def _comparable(nombre: str, contenido: bytes):
    """Lo que importa de cada archivo. Del .xlsx, cada archivo de adentro descomprimido, con los saltos de
    línea de Linux (XlsxWriter escribe el XML en modo texto: en Windows sale \\r\\n) y sin la hora en que se
    armó (docProps/core.xml). Del manifiesto, el JSON."""
    if nombre.endswith(".json"):
        return json.loads(contenido.decode("utf-8"))
    with zipfile.ZipFile(io.BytesIO(contenido)) as z:
        return [(n, b"" if n == "docProps/core.xml" else z.read(n).replace(b"\r\n", b"\n")) for n in z.namelist()]


def test_las_partes_y_el_manifiesto_de_la_pagina_estan_al_dia(tmp_path, monkeypatch):
    nuevos = _armar(tmp_path, monkeypatch)
    assert sorted(nuevos) == ["Precios Devoto 2026-12-07 (parte 1 de 2).xlsx",
                              "Precios Devoto 2026-12-07 (parte 2 de 2).xlsx",
                              "Precios Geant 2026-12-07.xlsx", "manifiesto.json"]
    if os.environ.get("REGENERAR_CONTRATO"):
        CONTRATO.mkdir(parents=True, exist_ok=True)
        for viejo in CONTRATO.iterdir():
            if viejo.name not in nuevos:
                viejo.unlink()
        for nombre, contenido in nuevos.items():
            ruta = CONTRATO / nombre
            # Solo si cambió algo: si no, cada vez cambiaría la hora de adentro y el repo vería un archivo nuevo.
            if not ruta.exists() or _comparable(nombre, ruta.read_bytes()) != _comparable(nombre, contenido):
                ruta.write_bytes(contenido)

    como_regenerar = ("las partes o el manifiesto que arman los scripts ya no son como los de "
                      "frontend/lib/precios/contrato/. Regeneralos (REGENERAR_CONTRATO=1 python -m pytest -q "
                      "tests/test_contrato_descargar_todo.py) y corré npm run test:precios en frontend/")
    assert sorted(p.name for p in CONTRATO.iterdir()) == sorted(nuevos), como_regenerar
    for nombre, contenido in nuevos.items():
        assert _comparable(nombre, (CONTRATO / nombre).read_bytes()) == _comparable(nombre, contenido), \
            f"{nombre}: {como_regenerar}"
