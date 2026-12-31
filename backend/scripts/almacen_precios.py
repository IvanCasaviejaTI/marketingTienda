"""Dónde guarda la plataforma lo que deja la corrida de los precios de la semana: desde el 31/12/2026 el Drive del
Escuadrón («Core Tienda/Precios de la semana/», almacen_drive.py; Ivan: «Supabase va a desaparecer»), antes el
Storage (S3 de Supabase) o, si el servidor no tiene ninguno, una carpeta temporal («sin Storage»). Mientras el
servidor tenga también la clave del Storage, lo que todavía no se copió (scripts/storage_al_drive.py) se lee de allá.

Lo usan la corrida del servidor (precios_en_la_plataforma.py) y la API (app/services/
precios_semana.py). La base de datos no se toca: está casi llena.

Los Excel por cadena (una fila por producto y sucursal) los sigue subiendo subir_precios.py al
bucket de siempre (PRECIOS_S3_BUCKET, «precios-semana»), que se vacía cada lunes. Lo demás va a un
bucket aparte, privado (PRECIOS_PLATAFORMA_S3_BUCKET, por defecto «precios-plataforma»): si fuera al
mismo, la subida de los Excel lo borraría en medio de la corrida.

    semana/AAAA-MM-DD/estado.json          cómo va o cómo terminó la corrida             un año
    semana/AAAA-MM-DD/resumen_semana.json  lo que cuenta el mail (scrapeo_liviano.py)    un año
    semana/AAAA-MM-DD/veredicto.json       el veredicto por cadena (--json)              un año
    semana/AAAA-MM-DD/links.json           los links de los Excel por cadena (7 días)    un año
    semana/AAAA-MM-DD/archivos.md          el bloque «📥 Los archivos» del mail          un año
    semana/AAAA-MM-DD/liviano.xlsx         el Excel liviano, el adjunto del mail          5 semanas

Y el catálogo de la competencia (catalogo/AAAA-MM-DD/…: un índice por semana y los productos de cada
sección en cada cadena; lo arma catalogo_competencia.py y lo lee app/services/catalogo_competencia.py,
que dice cuánto se guarda de cada cosa). Sus claves también son fijas (CLAVE_CATALOGO).

La clave es la de los precios (PRECIOS_S3_ENDPOINT, PRECIOS_S3_REGION, PRECIOS_S3_KEY_ID y
PRECIOS_S3_SECRET), la misma que usan subir_precios.py y las campañas. Nunca se muestra ni se
escribe en un error (el texto de un error del Storage puede traer su dirección).

Solo biblioteca estándar, salvo boto3 cuando hay clave.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import tempfile
from pathlib import Path

VARIABLES = ("PRECIOS_S3_ENDPOINT", "PRECIOS_S3_REGION", "PRECIOS_S3_KEY_ID", "PRECIOS_S3_SECRET")
BUCKET = "precios-plataforma"
PREFIJO = "semana/"
# Lo único que se guarda de cada semana: nada de nombres armados desde afuera.
ARCHIVOS = {
    "estado": "estado.json",
    "resumen": "resumen_semana.json",
    "veredicto": "veredicto.json",
    "links": "links.json",
    "archivos": "archivos.md",
    "liviano": "liviano.xlsx",
}
CLAVE = re.compile(r"^semana/(\d{4}-\d{2}-\d{2})/([a-z_]+\.(?:json|md|xlsx))$")
# El catálogo de la competencia: el índice de la semana, lo puesto al día y un archivo por sección y cadena.
CLAVE_CATALOGO = re.compile(
    r"^catalogo/(\d{4}-\d{2}-\d{2})/(indice\.json|al_dia/[a-z0-9-]+\.json|[a-z0-9-]+/[a-z0-9-]+\.json\.gz)$")
GUARDAR_DIAS = 366
GUARDAR_LIVIANO_DIAS = 35
TIPOS = {".json": "application/json; charset=utf-8", ".md": "text/markdown; charset=utf-8",
         ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".gz": "application/gzip"}


def clave(fecha: str, que: str) -> str:
    """La clave de un archivo de la semana. Solo fechas de verdad y los nombres de ARCHIVOS."""
    dt.date.fromisoformat(fecha)
    if que not in ARCHIVOS:
        raise ValueError(f"solo {', '.join(ARCHIVOS)}")
    return f"{PREFIJO}{fecha}/{ARCHIVOS[que]}"


def clave_valida(clave: str) -> bool:
    """Una clave de la semana o del catálogo: nada de nombres armados desde afuera."""
    return bool(CLAVE.match(clave or "") or CLAVE_CATALOGO.match(clave or ""))


def hay_clave() -> bool:
    return all(os.environ.get(v) for v in VARIABLES)


class Almacen:
    """Lo mínimo: leer, guardar, listar (con la fecha de cada archivo) y borrar."""
    hay_storage = False

    def leer(self, clave: str) -> bytes | None: ...
    def guardar(self, clave: str, datos: bytes) -> None: ...
    def listar(self, prefijo: str = PREFIJO) -> list[str]: ...
    def borrar(self, clave: str) -> None: ...

    def leer_json(self, clave: str, defecto=None):
        datos = self.leer(clave)
        if datos is None:
            return defecto
        try:
            return json.loads(datos.decode("utf-8"))
        except ValueError:
            return defecto

    def guardar_json(self, clave: str, valor) -> None:
        self.guardar(clave, json.dumps(valor, ensure_ascii=False, indent=1).encode("utf-8"))


class AlmacenLocal(Almacen):
    """Una carpeta. En el servidor sin la clave del Storage: lo de hoy se puede bajar, pero se pierde
    al reiniciar."""

    def __init__(self, carpeta: Path):
        self.carpeta = Path(carpeta)

    def _ruta(self, clave: str) -> Path:
        if not clave_valida(clave):
            raise ValueError("clave inválida")
        return self.carpeta / clave

    def leer(self, clave):
        r = self._ruta(clave)
        return r.read_bytes() if r.is_file() else None

    def guardar(self, clave, datos):
        r = self._ruta(clave)
        r.parent.mkdir(parents=True, exist_ok=True)
        tmp = r.with_name(r.name + ".tmp")
        tmp.write_bytes(datos)
        tmp.replace(r)

    def listar(self, prefijo=PREFIJO):
        raiz = prefijo.split("/", 1)[0]
        base = self.carpeta / raiz
        if not raiz or not base.is_dir():
            return []
        claves = (r.relative_to(self.carpeta).as_posix() for r in base.rglob("*") if r.is_file())
        return sorted(c for c in claves if clave_valida(c) and c.startswith(prefijo))

    def borrar(self, clave):
        self._ruta(clave).unlink(missing_ok=True)


class AlmacenS3(Almacen):
    hay_storage = True

    def __init__(self, s3=None, bucket: str | None = None):
        self.s3 = s3 if s3 is not None else _cliente()
        self.bucket = bucket or os.environ.get("PRECIOS_PLATAFORMA_S3_BUCKET") or BUCKET
        self._bucket_listo = False

    def _asegurar_bucket(self):
        if not self._bucket_listo:
            try:
                self.s3.head_bucket(Bucket=self.bucket)
            except Exception:  # noqa: BLE001  (no existe todavía: se crea, privado)
                self.s3.create_bucket(Bucket=self.bucket)
            self._bucket_listo = True

    def leer(self, clave):
        try:
            r = self.s3.get_object(Bucket=self.bucket, Key=clave)
        except Exception as e:  # noqa: BLE001
            if _no_existe(e):
                return None
            raise
        return r["Body"].read()

    def guardar(self, clave, datos):
        self._asegurar_bucket()
        tipo = TIPOS.get(Path(clave).suffix, "application/octet-stream")
        self.s3.put_object(Bucket=self.bucket, Key=clave, Body=datos, ContentType=tipo)

    def listar(self, prefijo=PREFIJO):
        try:
            self.s3.head_bucket(Bucket=self.bucket)
        except Exception:  # noqa: BLE001  (todavía no hay nada guardado)
            return []
        out = []
        for pagina in self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefijo):
            out += [o["Key"] for o in pagina.get("Contents") or []]
        return sorted(out)

    def borrar(self, clave):  # de a uno: el Storage de Supabase no acepta el borrado en lote
        self.s3.delete_object(Bucket=self.bucket, Key=clave)


def _cliente():
    import boto3  # noqa: PLC0415  (en el servidor está: requirements.txt)
    from botocore.config import Config  # noqa: PLC0415

    return boto3.client(
        "s3",
        endpoint_url=os.environ["PRECIOS_S3_ENDPOINT"],
        region_name=os.environ["PRECIOS_S3_REGION"],
        aws_access_key_id=os.environ["PRECIOS_S3_KEY_ID"],
        aws_secret_access_key=os.environ["PRECIOS_S3_SECRET"],
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def _no_existe(e: Exception) -> bool:
    """Si el error del Storage es «no existe» (el archivo o el bucket todavía no están)."""
    respuesta = getattr(e, "response", None)
    codigo = str(((respuesta or {}).get("Error") or {}).get("Code", "")) if isinstance(respuesta, dict) else ""
    return codigo in ("NoSuchKey", "404", "NotFound", "NoSuchBucket") or type(e).__name__ in ("NoSuchKey", "NoSuchBucket")


class AlmacenDrive(Almacen):
    """El Drive del Escuadrón, «Core Tienda/Precios de la semana/» (almacen_drive.py, etapa 3 de
    docs/ARCHIVOS_AL_DRIVE.md). Con la clave del Storage, lo que todavía no se copió se sigue leyendo de allá."""
    hay_storage = True

    def __init__(self, balde):
        self.balde = balde

    def leer(self, clave):
        return self.balde.leer(clave)

    def guardar(self, clave, datos):
        self.balde.guardar(clave, datos, TIPOS.get(Path(clave).suffix, "application/octet-stream"))

    def listar(self, prefijo=PREFIJO):
        return [o.clave for o in self.balde.listar(prefijo)]

    def borrar(self, clave):
        self.balde.borrar(clave)


def carpeta_local() -> Path:
    return Path(os.environ.get("PRECIOS_CARPETA_LOCAL") or Path(tempfile.gettempdir()) / "precios-plataforma")


def abrir() -> Almacen:
    """Desde el 31/12/2026, el Drive del Escuadrón si el servidor tiene su permiso (DRIVE_ESCUADRON_*; Ivan:
    «Supabase va a desaparecer»), con el Storage de respaldo para leer mientras esté su clave. Si no, el Storage si
    está la clave (PRECIOS_S3_*); si no, la carpeta temporal."""
    import almacen_drive  # noqa: PLC0415  (vive al lado; solo biblioteca estándar)

    if almacen_drive.hay_drive():
        return AlmacenDrive(almacen_drive.abrir_balde(BUCKET))
    if hay_clave():
        return AlmacenS3()
    return AlmacenLocal(carpeta_local())


# --------------------------------------------------------------------------- lo que se guarda

def semanas(almacen: Almacen) -> list[str]:
    """Las fechas con algo guardado, de la más vieja a la más nueva."""
    return sorted({m.group(1) for k in almacen.listar(PREFIJO) if (m := CLAVE.match(k))})


def a_borrar(claves: list[str], hoy: dt.date) -> list[str]:
    """Lo viejo: lo de hace más de un año y el Excel liviano de hace más de 5 semanas. Pura."""
    limite = (hoy - dt.timedelta(days=GUARDAR_DIAS)).isoformat()
    limite_liviano = (hoy - dt.timedelta(days=GUARDAR_LIVIANO_DIAS)).isoformat()
    out = []
    for k in claves:
        m = CLAVE.match(k)
        if not m:
            continue
        if m.group(1) < limite or (m.group(2) == ARCHIVOS["liviano"] and m.group(1) < limite_liviano):
            out.append(k)
    return out


def limpiar(almacen: Almacen, hoy: dt.date) -> int:
    borrados = a_borrar(almacen.listar(PREFIJO), hoy)
    for k in borrados:
        almacen.borrar(k)
    return len(borrados)
