"""Sube los Excel de precios por sucursal al Storage de la plataforma y arma los links.

Ivan (02/12/2026): «se manda, aguanta una semana, se borra y se pone la nueva, y
así siempre estamos en los 200 MB». Va al Storage del proyecto de Supabase de la
plataforma (el plan gratis da 1 GB y acepta archivos de hasta 50 MB: por eso
scrapeo_por_sucursal.py parte las cadenas grandes), en un bucket PRIVADO solo
para esto, por el protocolo S3 de Supabase, con una clave que sirve solo para el
Storage (no para la base).

1. Borra lo que haya en el bucket (la semana anterior).
2. Sube los .xlsx de la carpeta (los que lista indice.json).
3. Arma un link de descarga por archivo, que dura 7 días (el máximo de S3:
   justo hasta el lunes siguiente), y los deja en links.json para el mail.

    python scripts/subir_precios.py --destino /tmp/precios/excel

Necesita, en variables de entorno (las pasa la rutina; no van al repo):
    PRECIOS_S3_ENDPOINT   https://<proyecto>.supabase.co/storage/v1/s3
    PRECIOS_S3_REGION     la región del proyecto (por ejemplo, us-east-1)
    PRECIOS_S3_KEY_ID     y PRECIOS_S3_SECRET: la clave S3 del Storage
    PRECIOS_S3_BUCKET     por defecto, precios-semana
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import unicodedata
from pathlib import Path

log = logging.getLogger("subir_precios")
SIETE_DIAS = 7 * 24 * 3600
TOPE_MB = 50.0


def clave_segura(nombre: str) -> str:
    """El nombre sin tildes. El Storage de Supabase rechaza las letras con tilde en
    el nombre del archivo («Invalid key» con «Géant», 02/12/2026). El archivo se
    baja con este nombre: «Precios Geant ….xlsx»."""
    return unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode("ascii")


def _cliente():
    import boto3  # noqa: PLC0415  (solo hace falta acá; precios_de_la_semana.sh lo instala)
    from botocore.config import Config  # noqa: PLC0415

    faltan = [v for v in ("PRECIOS_S3_ENDPOINT", "PRECIOS_S3_REGION", "PRECIOS_S3_KEY_ID", "PRECIOS_S3_SECRET")
              if not os.environ.get(v)]
    if faltan:
        raise SystemExit(f"Faltan {', '.join(faltan)} (están en las instrucciones de la rutina).")
    return boto3.client(
        "s3",
        endpoint_url=os.environ["PRECIOS_S3_ENDPOINT"],
        region_name=os.environ["PRECIOS_S3_REGION"],
        aws_access_key_id=os.environ["PRECIOS_S3_KEY_ID"],
        aws_secret_access_key=os.environ["PRECIOS_S3_SECRET"],
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def subir(destino: Path, s3=None, bucket: str | None = None) -> dict:
    bucket = bucket or os.environ.get("PRECIOS_S3_BUCKET", "precios-semana")
    indice = json.loads((destino / "indice.json").read_text(encoding="utf-8"))
    archivos = indice.get("archivos") or []
    if not archivos:
        raise SystemExit("indice.json no trae archivos: no hay nada para subir (y no se borra lo anterior).")
    for a in archivos:
        ruta = destino / a["archivo"]
        if not ruta.exists():
            raise SystemExit(f"Falta {a['archivo']}: no se sube nada (y no se borra lo anterior).")
        mb = ruta.stat().st_size / 1_048_576
        if mb > TOPE_MB:
            raise SystemExit(f"{a['archivo']} pesa {mb:.1f} MB: el Storage acepta hasta {TOPE_MB:.0f}.")
    s3 = s3 or _cliente()
    # El bucket se crea la primera vez (privado: por S3, Supabase los crea privados).
    try:
        s3.head_bucket(Bucket=bucket)
    except Exception:
        s3.create_bucket(Bucket=bucket)
        log.info("Creado el bucket %s (privado)", bucket)

    # 1. Lo de la semana anterior se borra (Ivan: «se borra y se pone la nueva»).
    viejos = []
    for pagina in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        viejos += [o["Key"] for o in pagina.get("Contents") or []]
    # De a uno: el borrado en lote (DeleteObjects) con el boto3 de ahora le llega al
    # Storage de Supabase sin cuerpo («must have required property 'Body'», 02/12/2026).
    # Son unos 15 archivos por semana.
    for k in viejos:
        s3.delete_object(Bucket=bucket, Key=k)
    log.info("Borrados %d archivos de la semana anterior", len(viejos))

    # 2 y 3. Se sube lo nuevo y se arma el link de cada uno.
    tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    links = []
    for a in archivos:
        clave = f"{indice['fecha']}/{clave_segura(a['archivo'])}"
        s3.upload_file(str(destino / a["archivo"]), bucket, clave, ExtraArgs={"ContentType": tipo})
        url = s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": clave},
                                        ExpiresIn=SIETE_DIAS)
        links.append({**a, "url": url})
        log.info("Subido %s (%.1f MB)", a["archivo"], a.get("mb") or 0)
    salida = {"fecha": indice["fecha"], "vence_en_dias": 7, "archivos": links,
              "cadenas": indice.get("cadenas"), "faltan": indice.get("faltan")}
    (destino / "links.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    return salida


def main() -> int:
    ap = argparse.ArgumentParser(description="Sube los Excel por sucursal al Storage y arma los links")
    ap.add_argument("--destino", required=True, help="la carpeta con indice.json y los .xlsx")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    salida = subir(Path(args.destino))
    log.info("Listo: %d links, vencen en 7 días (links.json)", len(salida["archivos"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
