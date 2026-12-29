"""Sube los Excel de precios por sucursal al Storage de la plataforma y arma los links.

Ivan (02/12/2026): «se manda, aguanta una semana, se borra y se pone la nueva, y
así siempre estamos en los 200 MB». Va al Storage del proyecto de Supabase de la
plataforma (el plan gratis da 1 GB y acepta archivos de hasta 50 MB: por eso
scrapeo_por_sucursal.py parte las cadenas grandes), en un bucket PRIVADO solo
para esto, por el protocolo S3 de Supabase, con una clave que sirve solo para el
Storage (no para la base).

1. Sube los .xlsx de la carpeta (los que lista indice.json).
2. Arma un link de descarga por archivo, que dura 7 días (el máximo de S3:
   justo hasta el lunes siguiente), y los deja en links.json para el mail.
3. Sube el manifiesto de la semana (manifiesto.json), con su link de 7 días: por
   cadena, el nombre del Excel unido y sus partes, cada una con su link y sus
   sucursales. Lo lee la página «Descargar todo» (frontend/app/descargas/precios),
   que junta las partes en el navegador (Ivan, 02/12/2026: «un botón que diga
   descargar todo»). El link a esa página queda en links.json («descargar_todo»).
4. Recién con todo subido, borra lo demás del bucket (la semana anterior): queda
   solo la última semana completa. Hasta el 28/12/2026 se borraba antes de subir,
   y una subida que fallaba en el medio dejaba el bucket sin ninguna semana entera.
   Desde el 29/12/2026 los links son el scrapeo total (160 a 200 MB por semana):
   un ratito conviven las dos semanas (hasta ~400 MB), lejos del 1 GB del plan gratis.
5. Deja en links.json, para que el mail lo diga tal cual, cuánto baja cada
   «Descargar todo» y de qué tope («aviso_descargar_todo»): el Storage es el del
   proyecto de producción, y el plan gratis de Supabase da 5 GB de transferencia
   por mes para la base, Auth y Storage juntos (revisión del 02/12/2026). Y si la
   semana pasa de TOPE_SEMANA_MB, el aviso para Ivan («aviso_tope»).

    python scripts/subir_precios.py --destino /tmp/precios/excel

Necesita, en variables de entorno (las pasa la rutina; no van al repo):
    PRECIOS_S3_ENDPOINT   https://<proyecto>.supabase.co/storage/v1/s3
    PRECIOS_S3_REGION     la región del proyecto (por ejemplo, us-east-1)
    PRECIOS_S3_KEY_ID     y PRECIOS_S3_SECRET: la clave S3 del Storage
    PRECIOS_S3_BUCKET     por defecto, precios-semana
    PRECIOS_PAGINA_DESCARGA  la página «Descargar todo»; por defecto, la de
                          producción (PAGINA_DESCARGA, abajo)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

log = logging.getLogger("subir_precios")
SIETE_DIAS = 7 * 24 * 3600
TOPE_MB = 50.0
PAGINA_DESCARGA = "https://core-tienda.vercel.app/descargas/precios"
# Lo que da el plan gratis de Supabase de transferencia por mes, para la base, Auth y
# Storage juntos. Pasado el tope, Supabase puede restringir el proyecto entero, base incluida.
TOPE_TRANSFERENCIA_GB = 5
# El Storage del plan gratis: 1 GB entre todos los buckets (en vivo el 29/12/2026: ~50 MB fuera de
# este, entre precios-plataforma, campanas-competencia y salud-plataforma).
TOPE_STORAGE_MB = 1024
# Lo que puede pesar una semana de Excel antes de avisar (29/12/2026). El scrapeo total pesaba ~160 MB
# en diciembre (Disco unido 44,8 MB y Devoto 96,5 MB el 02/12/2026). Mientras se reemplaza conviven dos
# semanas: con 300 cada una más lo demás, ~650 MB, todavía con aire hasta el 1 GB. Pasado, el mail lo
# dice para que se decida a tiempo (achicar los Excel o sacarlos de este Storage), sin dejar de subir.
TOPE_SEMANA_MB = 300


def aviso_de_tope(mb: float, tope: float = TOPE_SEMANA_MB) -> str | None:
    """El aviso para Ivan si los Excel de la semana pasan el tope (None si no). Pura."""
    if mb <= tope:
        return None
    return (f"Aviso para Ivan: los Excel de esta semana pesan {round(mb)} MB, más que el tope de {round(tope)} MB "
            f"que nos pusimos para el Storage de la plataforma (el plan gratis tiene {TOPE_STORAGE_MB // 1024} GB "
            "entre todo, y mientras se reemplaza la semana conviven dos). Se subió igual; si sigue creciendo, hay "
            "que achicarlos o sacarlos de este Storage.")


def a_borrar(viejos: list[str], nuevos: list[str]) -> list[str]:
    """Lo que se borra después de subir: todo lo del bucket que no es de esta subida (la semana
    anterior y, si se volvió a correr el mismo día, las partes que ya no están). Pura."""
    quedan = set(nuevos)
    return [k for k in viejos if k not in quedan]


def aviso_de_transferencia(mb: float) -> str:
    """Lo que dice el mail de los precios debajo del link de «Descargar todo» (revisión del
    02/12/2026): cada bajada completa sale del Storage del proyecto de producción."""
    return (f"Cada «Descargar todo» baja unos {max(1, round(mb))} MB del Storage de la plataforma, que en el plan "
            f"gratis tiene un tope de {TOPE_TRANSFERENCIA_GB} GB de transferencia por mes compartido con su base de "
            "datos: conviene bajarlo una vez y compartir el archivo, no el link.")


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


def armar_manifiesto(indice: dict, links: list[dict], vence: str) -> dict:
    """Lo que lee la página «Descargar todo»: por cadena, el nombre del Excel unido
    (con tilde: es el nombre que ve pricing), sus filas y sus partes en orden, cada
    una con su link, sus filas y sus sucursales con cuántos productos trae cada una."""
    cadenas: dict[str, dict] = {}
    for a in links:  # en el orden de indice.json: las cadenas, en el orden de siempre
        c = cadenas.setdefault(a["cadena"], {"cadena": a["cadena"], "archivo": f"Precios {a['cadena']} {indice['fecha']}.xlsx",
                                             "filas": 0, "mb": 0.0, "partes": []})
        c["partes"].append({"parte": a.get("parte") or 1, "url": a["url"], "archivo": a["archivo"],
                            "filas": a["filas"], "mb": a.get("mb") or 0,
                            "sucursales": [{"nombre": s, "productos": a["productos"][s]} for s in a["sucursales"]]})
        c["filas"] += a["filas"]
        c["mb"] = round(c["mb"] + (a.get("mb") or 0), 1)
    for c in cadenas.values():
        c["partes"].sort(key=lambda p: p["parte"])
    return {"version": 1, "fecha": indice["fecha"], "vence": vence, "cadenas": list(cadenas.values()),
            "faltan": indice.get("faltan") or []}


def subir(destino: Path, s3=None, bucket: str | None = None) -> dict:
    bucket = bucket or os.environ.get("PRECIOS_S3_BUCKET", "precios-semana")
    indice = json.loads((destino / "indice.json").read_text(encoding="utf-8"))
    archivos = indice.get("archivos") or []
    if not archivos:
        raise SystemExit("indice.json no trae archivos: no hay nada para subir (y no se borra lo anterior).")
    mb_total = 0.0
    for a in archivos:
        ruta = destino / a["archivo"]
        if not ruta.exists():
            raise SystemExit(f"Falta {a['archivo']}: no se sube nada (y no se borra lo anterior).")
        mb = ruta.stat().st_size / 1_048_576
        mb_total += mb
        if mb > TOPE_MB:
            raise SystemExit(f"{a['archivo']} pesa {mb:.1f} MB: el Storage acepta hasta {TOPE_MB:.0f}.")
        productos = a.get("productos")
        if not isinstance(productos, dict) or any(s not in productos for s in a.get("sucursales") or []):
            raise SystemExit(f"indice.json no dice cuántos productos trae cada sucursal de {a['archivo']} (es de "
                             "antes de «Descargar todo»): hay que volver a armar los Excel con scrapeo_por_sucursal.py. "
                             "No se sube nada (y no se borra lo anterior).")
    s3 = s3 or _cliente()
    # El bucket se crea la primera vez (privado: por S3, Supabase los crea privados).
    try:
        s3.head_bucket(Bucket=bucket)
    except Exception:
        s3.create_bucket(Bucket=bucket)
        log.info("Creado el bucket %s (privado)", bucket)

    # Lo que hay de antes (la semana anterior): se borra al final, con todo lo nuevo ya subido.
    viejos = []
    for pagina in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        viejos += [o["Key"] for o in pagina.get("Contents") or []]

    # 1. Se sube lo nuevo.
    tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    claves = []
    for a in archivos:
        clave = f"{indice['fecha']}/{clave_segura(a['archivo'])}"
        s3.upload_file(str(destino / a["archivo"]), bucket, clave, ExtraArgs={"ContentType": tipo})
        claves.append(clave)
        log.info("Subido %s (%.1f MB)", a["archivo"], a.get("mb") or 0)

    # 2. El link de cada uno, todos juntos al final. «vence» se toma antes de
    # firmar el primero: ningún link deja de andar antes de esa hora.
    def firmar(clave: str) -> str:
        return s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": clave}, ExpiresIn=SIETE_DIAS)

    vence = (datetime.now(timezone.utc) + timedelta(seconds=SIETE_DIAS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    links = [{**a, "url": firmar(clave)} for a, clave in zip(archivos, claves)]

    # 3. El manifiesto, para la página «Descargar todo», y el link a esa página.
    manifiesto = armar_manifiesto(indice, links, vence)
    (destino / "manifiesto.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=1), encoding="utf-8")
    clave = f"{indice['fecha']}/manifiesto.json"
    s3.upload_file(str(destino / "manifiesto.json"), bucket, clave,
                   ExtraArgs={"ContentType": "application/json; charset=utf-8"})
    claves.append(clave)
    pagina_descarga = os.environ.get("PRECIOS_PAGINA_DESCARGA") or PAGINA_DESCARGA
    descargar_todo = f"{pagina_descarga}?m={quote(firmar(clave), safe='')}"
    log.info("Subido el manifiesto: «Descargar todo» va a %s", pagina_descarga)

    # 4. Todo subido: lo de antes se borra (Ivan: «se borra y se pone la nueva»). De a uno: el borrado
    # en lote (DeleteObjects) con el boto3 de ahora le llega al Storage de Supabase sin cuerpo («must
    # have required property 'Body'», 02/12/2026). Con el total son unos 25 archivos por semana.
    borrar = a_borrar(viejos, claves)
    for k in borrar:
        s3.delete_object(Bucket=bucket, Key=k)
    log.info("Borrados %d archivos de la semana anterior (después de subir los %d de esta)", len(borrar), len(claves))

    # 5. Lo que el mail dice debajo de ese link: cuánto baja y de qué tope; y si la semana pasa el suyo.
    tope = aviso_de_tope(mb_total)
    if tope:
        log.warning("%s", tope)
    salida = {"fecha": indice["fecha"], "vence_en_dias": 7, "vence": vence, "descargar_todo": descargar_todo,
              "aviso_descargar_todo": aviso_de_transferencia(mb_total),
              "mb_total": round(mb_total, 1), "tope_semana_mb": TOPE_SEMANA_MB, "aviso_tope": tope,
              "borrados": len(borrar),
              "archivos": links, "cadenas": indice.get("cadenas"), "faltan": indice.get("faltan")}
    (destino / "links.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    return salida


def main() -> int:
    ap = argparse.ArgumentParser(description="Sube los Excel por sucursal al Storage y arma los links")
    ap.add_argument("--destino", required=True, help="la carpeta con indice.json y los .xlsx")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    salida = subir(Path(args.destino))
    log.info("Listo: %d links y el de «Descargar todo», vencen el %s (links.json)", len(salida["archivos"]), salida["vence"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
