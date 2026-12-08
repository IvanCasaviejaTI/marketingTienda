"""El historial de las campañas de la competencia, en el Storage de la plataforma.

Cada día hábil se guardan el JSON y el Excel del día (campanas/AAAA-MM-DD.json y .xlsx) y se bajan
los JSON de los días anteriores: el último, para «Nuevas hoy», y los últimos N, para ver qué se
repite (una cadena que vuelve con el mismo día de banco, una campaña que lleva semanas). Ahí viven
también las notas de Valentina sobre cada competidor (campanas/aprendizajes.md) y los mails que ya
contestó (campanas/procesados.txt): nada de eso va al repo, que es público.

Usa la misma clave S3 del Storage que los precios (PRECIOS_S3_ENDPOINT, PRECIOS_S3_REGION,
PRECIOS_S3_KEY_ID y PRECIOS_S3_SECRET; las pasa la rutina), pero OTRO bucket: subir_precios.py
borra entero el de los precios cada lunes. Este es CAMPANAS_S3_BUCKET (por defecto
«campanas-competencia», privado: se crea la primera vez). Guarda un año (GUARDAR_DIAS): son unos
400 KB por día y el Storage gratis tiene 1 GB para todo.

Sin la clave no corta nada: dice «sin historial» y sale con 0 (el Excel sale igual y «Nuevas hoy»
compara con lo que haya en la carpeta).

    python historial_campanas.py bajar --destino /tmp/campanas/historial [--fecha AAAA-MM-DD] [--dias 10]
    python historial_campanas.py subir --carpeta /tmp/campanas --fecha AAAA-MM-DD
    python historial_campanas.py bajar-archivo aprendizajes.md /tmp/campanas/aprendizajes.md
    python historial_campanas.py subir-archivo /tmp/campanas/aprendizajes.md aprendizajes.md

Nunca muestra las variables ni el texto de un error del Storage (puede traer su dirección): solo
el tipo de error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

VARIABLES = ("PRECIOS_S3_ENDPOINT", "PRECIOS_S3_REGION", "PRECIOS_S3_KEY_ID", "PRECIOS_S3_SECRET")
BUCKET = "campanas-competencia"
PREFIJO = "campanas/"
DIA = re.compile(r"^campanas/(\d{4}-\d{2}-\d{2})\.(json|xlsx)$")
# Lo único que se guarda además de los días (lo demás no se sube ni se baja).
SUELTOS = {"aprendizajes.md": "text/markdown; charset=utf-8", "procesados.txt": "text/plain; charset=utf-8"}
GUARDAR_DIAS = 366
TIPOS = {".json": "application/json; charset=utf-8",
         ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def hay_clave() -> bool:
    return all(os.environ.get(v) for v in VARIABLES)


def hoy_uy() -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).date().isoformat()


def _cliente():
    import boto3  # noqa: PLC0415  (campanas_del_dia.sh lo instala solo si hay clave)
    from botocore.config import Config  # noqa: PLC0415

    return boto3.client(
        "s3",
        endpoint_url=os.environ["PRECIOS_S3_ENDPOINT"],
        region_name=os.environ["PRECIOS_S3_REGION"],
        aws_access_key_id=os.environ["PRECIOS_S3_KEY_ID"],
        aws_secret_access_key=os.environ["PRECIOS_S3_SECRET"],
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def _bucket() -> str:
    return os.environ.get("CAMPANAS_S3_BUCKET") or BUCKET


def _existe_bucket(s3, bucket: str) -> bool:
    try:
        s3.head_bucket(Bucket=bucket)
        return True
    except Exception:  # noqa: BLE001  (no existe todavía, o no hay permiso: igual no hay historial)
        return False


def claves_guardadas(s3, bucket: str) -> list[str]:
    claves = []
    for pagina in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIJO):
        claves += [o["Key"] for o in pagina.get("Contents") or []]
    return claves


def dias_guardados(claves: list[str]) -> list[str]:
    """Las fechas que tienen su JSON guardado, de la más vieja a la más nueva."""
    return sorted({m.group(1) for k in claves if (m := DIA.match(k)) and m.group(2) == "json"})


def elegir_dias(dias: list[str], fecha: str, n: int) -> list[str]:
    """Los últimos n días guardados ANTES de fecha (el de hoy nunca: si se corre dos veces el mismo
    día, se compara con el día hábil anterior, no consigo mismo). El último es «el anterior»: el día
    hábil anterior, o el último que se pudo correr si hubo feriado o falla."""
    return [d for d in sorted(dias) if d < fecha][-max(n, 1):]


def viejos(claves: list[str], fecha: str, guardar_dias: int = GUARDAR_DIAS) -> list[str]:
    """Los archivos de días de hace más de guardar_dias (aprendizajes y procesados no se tocan)."""
    limite = (dt.date.fromisoformat(fecha) - dt.timedelta(days=guardar_dias)).isoformat()
    return [k for k in claves if (m := DIA.match(k)) and m.group(1) < limite]


def bajar(s3, bucket: str, destino: Path, fecha: str, n: int) -> dict:
    destino.mkdir(parents=True, exist_ok=True)
    if not _existe_bucket(s3, bucket):
        return {"anterior": None, "dias": []}
    dias = elegir_dias(dias_guardados(claves_guardadas(s3, bucket)), fecha, n)
    for d in dias:
        s3.download_file(bucket, f"{PREFIJO}{d}.json", str(destino / f"{d}.json"))
    return {"anterior": str(destino / f"{dias[-1]}.json") if dias else None, "dias": dias}


def subir(s3, bucket: str, carpeta: Path, fecha: str) -> list[str]:
    archivos = [carpeta / f"campanas_{fecha}{ext}" for ext in (".json", ".xlsx")]
    faltan = [a.name for a in archivos if not a.is_file()]
    if faltan:
        raise SystemExit(f"Falta {', '.join(faltan)}: no se sube nada.")
    if not _existe_bucket(s3, bucket):
        s3.create_bucket(Bucket=bucket)
    subidas = []
    for a in archivos:
        clave = f"{PREFIJO}{fecha}{a.suffix}"
        s3.upload_file(str(a), bucket, clave, ExtraArgs={"ContentType": TIPOS[a.suffix]})
        subidas.append(clave)
    for k in viejos(claves_guardadas(s3, bucket), fecha):  # de a uno: el Storage de Supabase no acepta el borrado en lote
        s3.delete_object(Bucket=bucket, Key=k)
    return subidas


def _suelto(nombre: str) -> str:
    if nombre not in SUELTOS:
        raise SystemExit(f"Solo se guardan {', '.join(sorted(SUELTOS))} (y los días): no {nombre!r}.")
    return PREFIJO + nombre


def bajar_archivo(s3, bucket: str, nombre: str, destino: Path) -> bool:
    clave = _suelto(nombre)
    if not _existe_bucket(s3, bucket) or clave not in claves_guardadas(s3, bucket):
        return False
    destino.parent.mkdir(parents=True, exist_ok=True)
    s3.download_file(bucket, clave, str(destino))
    return True


def subir_archivo(s3, bucket: str, origen: Path, nombre: str) -> str:
    clave = _suelto(nombre)
    if not origen.is_file():
        raise SystemExit(f"No existe {origen}: no se sube nada.")
    if not _existe_bucket(s3, bucket):
        s3.create_bucket(Bucket=bucket)
    s3.upload_file(str(origen), bucket, clave, ExtraArgs={"ContentType": SUELTOS[nombre]})
    return clave


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bajar", help="los JSON de los últimos días (el último es el anterior)")
    b.add_argument("--destino", required=True)
    b.add_argument("--fecha", help="hoy (AAAA-MM-DD); por defecto, hoy en Uruguay")
    b.add_argument("--dias", type=int, default=10)
    s = sub.add_parser("subir", help="el JSON y el Excel del día")
    s.add_argument("--carpeta", required=True, help="donde están campanas_AAAA-MM-DD.json y .xlsx")
    s.add_argument("--fecha", help="AAAA-MM-DD; por defecto, hoy en Uruguay")
    ba = sub.add_parser("bajar-archivo", help="aprendizajes.md o procesados.txt")
    ba.add_argument("nombre")
    ba.add_argument("destino")
    sa = sub.add_parser("subir-archivo", help="aprendizajes.md o procesados.txt")
    sa.add_argument("origen")
    sa.add_argument("nombre")
    a = ap.parse_args(argv)

    if not hay_clave():
        print("=== Sin historial: falta la clave del Storage (PRECIOS_S3_*). Se sigue sin historial.")
        return 0
    bucket = _bucket()
    try:
        s3 = _cliente()
        if a.cmd == "bajar":
            r = bajar(s3, bucket, Path(a.destino), a.fecha or hoy_uy(), a.dias)
            print(json.dumps(r, ensure_ascii=False))
        elif a.cmd == "subir":
            print("Subidos:", " ".join(subir(s3, bucket, Path(a.carpeta), a.fecha or hoy_uy())))
        elif a.cmd == "bajar-archivo":
            if bajar_archivo(s3, bucket, a.nombre, Path(a.destino)):
                print(f"Bajado {a.nombre}")
            else:
                print(f"Todavía no hay {a.nombre} en el historial")
        else:
            print("Subido", subir_archivo(s3, bucket, Path(a.origen), a.nombre))
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001  (el detalle puede traer la dirección del Storage: solo el tipo)
        print(f"!!! No se pudo usar el historial ({a.cmd}): {type(e).__name__}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
