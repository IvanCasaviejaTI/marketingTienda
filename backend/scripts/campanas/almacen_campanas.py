"""Dónde guarda la plataforma las campañas de la competencia: desde el 31/12/2026 el Drive del Escuadrón
(«Core Tienda/Campañas de la competencia/», scripts/almacen_drive.py; Ivan: «Supabase va a desaparecer»), antes el
Storage (S3 de Supabase) o, si el servidor no tiene ninguno, una carpeta temporal («sin historial»). Mientras el
servidor tenga también la clave del Storage, lo que todavía no se copió (scripts/storage_al_drive.py) se lee de allá.

Lo usan la corrida del servidor (corrida_en_la_plataforma.py) y la API (app/services/
campanas_competencia.py). La base de datos no se toca: está casi llena (Ivan, 07/12/2026).

En el bucket de las campañas (CAMPANAS_S3_BUCKET, por defecto «campanas-competencia», privado; el
mismo que usaba la rutina de la nube, así el historial sigue de corrido):

    campanas/AAAA-MM-DD.json         el día (lo que sale de campanas_del_dia.py)      un año
    campanas/AAAA-MM-DD.xlsx         su Excel                                          un año
    campanas/resumen/AAAA-MM-DD.json lo que usa Valentina para el mail                 un año
    campanas/estado/AAAA-MM-DD.json  cómo terminó la corrida del servidor ese día      un año
    campanas/banners/<sha1>.jpg      los banners nuevos (achicados a 1280 px)          7 días
    campanas/lecturas.json           lo que leyó Valentina en cada banner, por huella  un año desde la última vez que se vio
    campanas/aprendizajes.md         lo que aprende de cada competidor                 siempre
    campanas/procesados.txt          los mails que ya contestó                         siempre

La clave del Storage es la de los precios (PRECIOS_S3_ENDPOINT, PRECIOS_S3_REGION,
PRECIOS_S3_KEY_ID y PRECIOS_S3_SECRET): en el servidor las pone el dueño en Render. Nunca se
muestran ni se escriben en un error (el texto de un error del Storage puede traer su dirección).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import historial_campanas as hc

PREFIJO = "campanas/"
DIA = re.compile(r"^campanas/(?:(resumen|estado|secciones)/)?(\d{4}-\d{2}-\d{2})\.(json|xlsx)$")
BANNER = re.compile(r"^campanas/banners/([0-9a-f]{40})\.jpg$")
HUELLA = re.compile(r"^[0-9a-f]{40}$")
SUELTOS = {"aprendizajes.md": "text/markdown; charset=utf-8", "procesados.txt": "text/plain; charset=utf-8"}
LECTURAS = PREFIJO + "lecturas.json"
GUARDAR_DIAS = hc.GUARDAR_DIAS  # los días, sus resúmenes y estados, y las lecturas: un año
GUARDAR_BANNERS_DIAS = 7
TIPOS = {".json": "application/json; charset=utf-8", ".jpg": "image/jpeg",
         ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         ".md": "text/markdown; charset=utf-8", ".txt": "text/plain; charset=utf-8"}


def clave_dia(fecha: str, que: str = "dia") -> str:
    """La clave de un archivo del día: «dia» (JSON), «excel», «resumen», «estado» o «secciones» (la
    sección de Tienda de cada campaña, de app/services/secciones_ti.py)."""
    dt.date.fromisoformat(fecha)  # solo fechas de verdad: nada de rutas armadas desde afuera
    return {"dia": f"{PREFIJO}{fecha}.json", "excel": f"{PREFIJO}{fecha}.xlsx",
            "resumen": f"{PREFIJO}resumen/{fecha}.json", "estado": f"{PREFIJO}estado/{fecha}.json",
            "secciones": f"{PREFIJO}secciones/{fecha}.json"}[que]


def clave_banner(huella: str) -> str:
    if not HUELLA.match(huella or ""):
        raise ValueError("huella inválida")
    return f"{PREFIJO}banners/{huella}.jpg"


def clave_suelto(nombre: str) -> str:
    if nombre not in SUELTOS:
        raise ValueError(f"solo {', '.join(sorted(SUELTOS))}")
    return PREFIJO + nombre


class Almacen:
    """Lo mínimo que se necesita: leer, guardar, listar (con la fecha de cada archivo) y borrar."""
    hay_historial = False

    def leer(self, clave: str) -> bytes | None: ...
    def guardar(self, clave: str, datos: bytes) -> None: ...
    def listar(self, prefijo: str = PREFIJO) -> list[tuple[str, dt.datetime | None]]: ...
    def borrar(self, clave: str) -> None: ...

    def existe(self, clave: str) -> bool:
        return any(k == clave for k, _ in self.listar(clave))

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
    al reiniciar y no hay días anteriores contra los que comparar («sin historial»)."""

    def __init__(self, carpeta: Path, hay_historial: bool = False):
        self.carpeta = Path(carpeta)
        self.hay_historial = hay_historial

    def _ruta(self, clave: str) -> Path:
        if ".." in clave or clave.startswith("/") or not clave.startswith(PREFIJO):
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
        base = self.carpeta / PREFIJO
        if not base.is_dir():
            return []
        out = []
        for r in base.rglob("*"):
            if r.is_file() and not r.name.endswith(".tmp"):
                clave = r.relative_to(self.carpeta).as_posix()
                if clave.startswith(prefijo):
                    out.append((clave, dt.datetime.fromtimestamp(r.stat().st_mtime, dt.timezone.utc)))
        return sorted(out)

    def borrar(self, clave):
        self._ruta(clave).unlink(missing_ok=True)


class AlmacenS3(Almacen):
    hay_historial = True

    def __init__(self, s3=None, bucket: str | None = None):
        self.s3 = s3 if s3 is not None else hc._cliente()
        self.bucket = bucket or hc._bucket()
        self._bucket_listo = False

    def _asegurar_bucket(self):
        if not self._bucket_listo:
            if not hc._existe_bucket(self.s3, self.bucket):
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
        if not hc._existe_bucket(self.s3, self.bucket):
            return []
        out = []
        for pagina in self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefijo):
            out += [(o["Key"], o.get("LastModified")) for o in pagina.get("Contents") or []]
        return sorted(out, key=lambda x: x[0])

    def borrar(self, clave):  # de a uno: el Storage de Supabase no acepta el borrado en lote
        self.s3.delete_object(Bucket=self.bucket, Key=clave)


def _no_existe(e: Exception) -> bool:
    """Si el error del Storage es «no existe» (el archivo o el bucket todavía no están)."""
    respuesta = getattr(e, "response", None)
    codigo = str(((respuesta or {}).get("Error") or {}).get("Code", "")) if isinstance(respuesta, dict) else ""
    return codigo in ("NoSuchKey", "404", "NotFound", "NoSuchBucket") or type(e).__name__ in ("NoSuchKey", "NoSuchBucket")


class AlmacenDrive(Almacen):
    """El Drive del Escuadrón, «Core Tienda/Campañas de la competencia/» (scripts/almacen_drive.py, etapa 3 de
    docs/ARCHIVOS_AL_DRIVE.md). Con la clave del Storage, lo que todavía no se copió se sigue leyendo de allá."""
    hay_historial = True

    def __init__(self, balde):
        self.balde = balde

    def leer(self, clave):
        return self.balde.leer(clave)

    def guardar(self, clave, datos):
        self.balde.guardar(clave, datos, TIPOS.get(Path(clave).suffix, "application/octet-stream"))

    def listar(self, prefijo=PREFIJO):
        return [(o.clave, o.modificado) for o in self.balde.listar(prefijo)]

    def borrar(self, clave):
        self.balde.borrar(clave)

    def existe(self, clave):
        return self.balde.existe(clave) is not None


def carpeta_local() -> Path:
    return Path(os.environ.get("CAMPANAS_CARPETA_LOCAL") or Path(tempfile.gettempdir()) / "campanas-plataforma")


def _almacen_drive():
    """scripts/almacen_drive.py (en la carpeta de arriba)."""
    arriba = str(Path(__file__).resolve().parents[1])
    if arriba not in sys.path:
        sys.path.append(arriba)
    import almacen_drive  # noqa: PLC0415

    return almacen_drive


def abrir() -> Almacen:
    """Desde el 31/12/2026, el Drive del Escuadrón si el servidor tiene su permiso (DRIVE_ESCUADRON_*; Ivan:
    «Supabase va a desaparecer»), con el Storage de respaldo para leer mientras esté su clave. Si no, el Storage si
    está la clave (PRECIOS_S3_*); si no, la carpeta temporal, sin historial."""
    ad = _almacen_drive()
    if ad.hay_drive():
        return AlmacenDrive(ad.abrir_balde(hc.BUCKET))
    if hc.hay_clave():
        return AlmacenS3()
    return AlmacenLocal(carpeta_local())


# --------------------------------------------------------------------------- lo que se guarda

def dias_guardados(almacen: Almacen) -> list[str]:
    """Las fechas con su JSON guardado, de la más vieja a la más nueva."""
    return sorted({m.group(2) for k, _ in almacen.listar(PREFIJO)
                   if (m := DIA.match(k)) and m.group(1) is None and m.group(3) == "json"})


def a_borrar(claves: list[tuple[str, dt.datetime | None]], hoy: dt.date,
             en_portada: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """Lo viejo: los días (y sus resúmenes, estados y secciones) de hace más de un año y los banners
    de hace más de 7 días, menos los que hoy siguen en la portada (`en_portada`, sus huellas: «Mi
    competencia» los muestra). Ni las lecturas, ni los aprendizajes, ni los procesados. Pura."""
    limite_dias = (hoy - dt.timedelta(days=GUARDAR_DIAS)).isoformat()
    limite_banners = dt.datetime.combine(hoy - dt.timedelta(days=GUARDAR_BANNERS_DIAS), dt.time(), dt.timezone.utc)
    out = []
    for k, cuando in claves:
        if (m := DIA.match(k)) and m.group(2) < limite_dias:
            out.append(k)
        elif ((b := BANNER.match(k)) and cuando is not None and _utc(cuando) < limite_banners
              and b.group(1) not in en_portada):
            out.append(k)
    return out


def _utc(cuando: dt.datetime) -> dt.datetime:
    return cuando if cuando.tzinfo else cuando.replace(tzinfo=dt.timezone.utc)


def podar_lecturas(lecturas: dict, hoy: dt.date) -> dict:
    """Las lecturas de banners que no se ven hace más de un año se van. Pura."""
    limite = (hoy - dt.timedelta(days=GUARDAR_DIAS)).isoformat()
    return {h: x for h, x in (lecturas or {}).items()
            if HUELLA.match(h) and isinstance(x, dict) and (x.get("vista") or x.get("leida") or "9999") >= limite}


def limpiar(almacen: Almacen, hoy: dt.date, en_portada: set[str] | frozenset[str] = frozenset()) -> int:
    borrados = a_borrar(almacen.listar(PREFIJO), hoy, en_portada)
    for k in borrados:
        almacen.borrar(k)
    lecturas = almacen.leer_json(LECTURAS, {})
    podadas = podar_lecturas(lecturas, hoy)
    if len(podadas) != len(lecturas):
        almacen.guardar_json(LECTURAS, podadas)
    return len(borrados)
