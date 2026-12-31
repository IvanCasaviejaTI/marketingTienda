"""Los baldes del Storage de Supabase, en el Drive del Escuadrón (etapa 3 de docs/ARCHIVOS_AL_DRIVE.md, 31/12/2026).

Ivan (31/12/2026): «Supabase va a desaparecer. Todo lo que no sea Clientes VIP puede pasar al Drive». La etapa 1
(app/services/almacen.py) llevó los archivos que estaban en columnas de la base; esta lleva lo que estaba en los
baldes (buckets) del Storage, que se leen y se escriben por clave («campanas/2026-12-30.json»,
«semana/2026-12-28/estado.json»), no por fila:

    balde                    carpeta en el Drive (privada: la ve solo la casilla, nunca con link)
    precios-plataforma       Core Tienda/Precios de la semana/<grupo>/…   (semana, catalogo, escuadron)
    campanas-competencia     Core Tienda/Campañas de la competencia/campanas/…
    packaging-archivos       Core Tienda/Packaging/<grupo>/…              (pedidos, manuales)
    salud-plataforma         Core Tienda/Salud de la plataforma/<grupo>/… (produccion, copia)

El grupo es lo que va antes de la primera «/» de la clave. Cada archivo lleva en appProperties de dónde es
(origen ORIGEN, su balde, su grupo, su clave y cuándo se guardó): se busca por eso, nunca por el nombre. El barrido
de huérfanos de la etapa 1 (scripts/archivos_al_drive.py --huerfanos) mira solo el origen «core-tienda», así que no
los toca. Los Excel de los precios de cada lunes NO van acá: siguen en «Precios de la competencia/<fecha>» con su link
abierto (drive_escuadron.py, desde el 29/12/2026).

**Lo mismo que el Storage:** leer, guardar (reemplaza si ya estaba: el id y el archivo siguen siendo el mismo),
listar por prefijo (con la fecha de cada uno) y borrar. Así almacen_precios.py, almacen_campanas.py, la salud de la
plataforma y Packaging cambian de lugar sin cambiar lo demás.

**Rápido primero** (la regla de Ivan):
- lo que se lee queda en memoria (LRU de CACHE_MB, hasta CACHE_POR_ARCHIVO por archivo) por id y huella (md5): un
  banner, el día de campañas o una sección del catálogo se bajan una vez por arranque;
- dónde está cada clave queda anotado VIGENCIA_S segundos (y lo de listar, también): leer lo que se acaba de listar
  es un solo pedido (la bajada); lo que otro proceso cambió se ve a más tardar en VIGENCIA_S;
- reescribir un archivo chico es un solo pedido; uno de más de UN_PEDIDO_HASTA (el Excel liviano de los lunes, 14 MB)
  va con la subida reanudable de drive_escuadron, de a tramos.

**Nada se pierde en el camino:** mientras el servidor tenga además la clave del Storage (PRECIOS_S3_*), ConRespaldo
lee primero del Drive y, lo que todavía no se copió (scripts/storage_al_drive.py), del Storage; escribe solo en el
Drive; lista lo de los dos; y borra de los dos. Con ARCHIVOS_EN_DRIVE=0 (el mismo interruptor de la etapa 1) se da
vuelta: el Storage primero, como antes, y el Drive para leer lo que ya se escribió ahí.

**Nunca nada de Clientes VIP** (Ivan: «Clientes VIP será de Salesforce»): una clave cuya carpeta suene a clientes
(«copia/clientes-vip.pantalla/…», la captura de una pantalla de Clientes VIP) no va al Drive (prohibida): con el
Storage, queda en el Storage como antes; sin él, no se guarda.

Solo biblioteca estándar al importarse (requests llega con drive_escuadron al conectarse; boto3, solo si hay clave
del Storage). Ningún error dice una clave, un token ni una dirección.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import sys
import tempfile
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import drive_escuadron as de  # noqa: E402  (solo biblioteca estándar al importarse)

log = logging.getLogger("almacen_drive")

RAIZ = "Core Tienda"
ORIGEN = "core-tienda-balde"
# Cada balde del Storage y su carpeta en «Core Tienda/». El balde de los Excel de cada lunes (precios-semana) no
# está: esos van a «Precios de la competencia/<fecha>» (drive_escuadron.subir_semana), con su link abierto.
CARPETAS = {
    "precios-plataforma": "Precios de la semana",
    "campanas-competencia": "Campañas de la competencia",
    "packaging-archivos": "Packaging",
    "salud-plataforma": "Salud de la plataforma",
}
# Si el servidor usa otro nombre de balde en el Storage (para el respaldo y la copia).
VARIABLE_DEL_BALDE = {
    "precios-plataforma": "PRECIOS_PLATAFORMA_S3_BUCKET",
    "campanas-competencia": "CAMPANAS_S3_BUCKET",
    "packaging-archivos": "PACKAGING_S3_BUCKET",
    "salud-plataforma": "SALUD_S3_BUCKET",
}
VARIABLES_S3 = ("PRECIOS_S3_ENDPOINT", "PRECIOS_S3_REGION", "PRECIOS_S3_KEY_ID", "PRECIOS_S3_SECRET")
PROHIBIDO = re.compile(r"vip|client|ticket|c[eé]dula|fidelidad", re.I)
SUELTOS = "(sueltos)"  # la carpeta de las claves sin «/» (hoy no hay ninguna)
# Drive guarda cada propiedad (nombre y valor juntos) en hasta 124 bytes: una clave más larga va como huella y entera
# en la descripción del archivo.
TOPE_PROPIEDAD = 110
UN_PEDIDO_HASTA = 5 * 1024 * 1024
CACHE_MB = 48
CACHE_POR_ARCHIVO = 8 * 1024 * 1024
VIGENCIA_S = 15.0
TIMEOUT_LECTURA = (5, 40)
TIMEOUT_SUBIDA = (5, 110)
CAMPOS = "id,name,size,md5Checksum,modifiedTime,createdTime,appProperties,description"
TIPOS = {".json": "application/json; charset=utf-8", ".md": "text/markdown; charset=utf-8",
         ".txt": "text/plain; charset=utf-8", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
         ".gz": "application/gzip", ".pdf": "application/pdf",
         ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}

NADA_DE_CLIENTES = "Nada de Clientes VIP va al Drive"


class ArchivoRoto(Exception):
    """Lo que bajó (o lo que dice el Drive que subió) no es lo que se guardó: no coincide el tamaño o la huella."""


class YaNoEsta(Exception):
    """El id ya no está en el Drive (otro proceso lo reemplazó o lo borró)."""


class Objeto(NamedTuple):
    clave: str
    n: int | None
    modificado: datetime | None
    md5: str | None = None
    id: str | None = None


# --------------------------------------------------------------------------- puras

def prohibida(balde: str, clave: str) -> bool:
    """Si una clave no puede ir al Drive: su balde o su carpeta (lo que va antes del nombre del archivo) suenan a
    clientes. El nombre del archivo no cuenta: un troquel «para clientes.ai» de Packaging sí va. Pura."""
    return bool(PROHIBIDO.search(balde or "") or PROHIBIDO.search((clave or "").rpartition("/")[0]))


def grupo_de(clave: str) -> str:
    """La carpeta del Drive de una clave: lo que va antes de la primera «/». Pura."""
    return clave.split("/", 1)[0] if "/" in clave else SUELTOS


def nombre_en_drive(clave: str) -> str:
    """Cómo se ve el archivo en su carpeta: la clave sin el grupo, con « · » en vez de «/». Pura."""
    resto = clave.split("/", 1)[1] if "/" in clave else clave
    return resto.replace("/", " · ") or "archivo"


def huella_de_clave(clave: str) -> str:
    return "#" + hashlib.sha256(clave.encode("utf-8")).hexdigest()[:40]


def propiedad_clave(clave: str) -> str:
    """Lo que va en appProperties.clave: la clave o, si no entra, su huella. Pura."""
    return clave if len(clave.encode("utf-8")) <= TOPE_PROPIEDAD else huella_de_clave(clave)


def iso(cuando: datetime) -> str:
    if cuando.tzinfo is None:
        cuando = cuando.replace(tzinfo=timezone.utc)
    return cuando.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def de_iso(texto) -> datetime | None:
    if not texto:
        return None
    try:
        d = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def propiedades(balde: str, clave: str, cuando: datetime) -> dict:
    """Las appProperties de un archivo del balde. Pura."""
    return {"origen": ORIGEN, "balde": balde, "grupo": grupo_de(clave), "clave": propiedad_clave(clave),
            "modificado": iso(cuando)}


def clave_de_archivo(f: dict, balde: str | None = None) -> str | None:
    """La clave de un archivo que lista el Drive, o None si no es de un balde (o de otro). Pura."""
    p = f.get("appProperties") or {}
    if p.get("origen") != ORIGEN or (balde is not None and p.get("balde") != balde):
        return None
    c = str(p.get("clave") or "")
    if c.startswith("#"):
        entera = str(f.get("description") or "")
        return entera if entera and huella_de_clave(entera) == c else None
    return c or None


def objeto_de(f: dict, clave: str) -> Objeto:
    p = f.get("appProperties") or {}
    try:
        n = int(f["size"]) if f.get("size") not in (None, "") else None
    except (TypeError, ValueError):
        n = None
    return Objeto(clave, n, de_iso(p.get("modificado")) or de_iso(f.get("modifiedTime")), f.get("md5Checksum"),
                  f.get("id"))


def tipo_de(clave: str) -> str:
    return TIPOS.get(Path(clave).suffix.lower(), "application/octet-stream")


def md5(datos: bytes) -> str:
    return hashlib.md5(datos, usedforsecurity=False).hexdigest()


def md5_de_etag(etag) -> str | None:
    """El md5 que da S3 en el ETag de lo que se subió de una vez (no el de una subida por partes, que lleva «-n»).
    Pura."""
    e = str(etag or "").strip('"').lower()
    return e if re.fullmatch(r"[0-9a-f]{32}", e) else None


def drive_primero(env=None) -> bool:
    """ARCHIVOS_EN_DRIVE (el interruptor de la etapa 1): «0» vuelve al Storage primero, como antes."""
    env = os.environ if env is None else env
    return (env.get("ARCHIVOS_EN_DRIVE") or "1").strip().lower() not in ("0", "false", "no", "off")


def hay_clave_s3(env=None) -> bool:
    env = os.environ if env is None else env
    return all(env.get(v) for v in VARIABLES_S3)


def nombre_del_balde_s3(balde: str, env=None) -> str:
    env = os.environ if env is None else env
    return env.get(VARIABLE_DEL_BALDE.get(balde, "")) or balde


# --------------------------------------------------------------------------- la memoria

class Memoria:
    """Lo último que se leyó o se guardó, hasta `tope` bytes (LRU). Sirve desde varios hilos."""

    def __init__(self, tope: int = CACHE_MB * 1024 * 1024, por_archivo: int = CACHE_POR_ARCHIVO):
        self.tope = tope
        self.por_archivo = por_archivo
        self._datos: OrderedDict[str, bytes] = OrderedDict()
        self._ocupa = 0
        self._lock = threading.Lock()

    def traer(self, clave: str) -> bytes | None:
        with self._lock:
            datos = self._datos.get(clave)
            if datos is not None:
                self._datos.move_to_end(clave)
            return datos

    def guardar(self, clave: str, datos: bytes) -> None:
        if len(datos) > min(self.por_archivo, self.tope):
            return
        with self._lock:
            viejo = self._datos.pop(clave, None)
            if viejo is not None:
                self._ocupa -= len(viejo)
            self._datos[clave] = datos
            self._ocupa += len(datos)
            while self._ocupa > self.tope and self._datos:
                _, sale = self._datos.popitem(last=False)
                self._ocupa -= len(sale)

    def olvidar_id(self, id_: str) -> None:
        with self._lock:
            for k in [k for k in self._datos if k.startswith(f"{id_}:")]:
                self._ocupa -= len(self._datos.pop(k))

    @property
    def ocupa(self) -> int:
        return self._ocupa


def _en_memoria(o: Objeto) -> str:
    return f"{o.id}:{o.md5 or (iso(o.modificado) if o.modificado else '')}:{o.n}"


# --------------------------------------------------------------------------- el Drive de verdad

def _pausa_corta(segundos: float) -> None:
    """Entre reintentos, a lo sumo un segundo: puede haber alguien esperando en la pantalla."""
    time.sleep(min(segundos, 1.0))


class DriveConPropiedades(de.Drive):
    """drive_escuadron.Drive, con la subida reanudable que crea el archivo ya con sus appProperties y su descripción
    (`extra`): un archivo grande nunca queda un rato sin clave."""

    extra: dict | None = None

    def _abrir_subida(self, nombre: str, padre: str, tipo: str, total: int) -> str:
        r = self.api("POST", de.SUBIDA, params={"uploadType": "resumable", "fields": CAMPOS},
                     json={"name": nombre, "parents": [padre], "mimeType": tipo, **(self.extra or {})},
                     headers={"X-Upload-Content-Type": tipo, "X-Upload-Content-Length": str(total)})
        url = r.headers.get("Location")
        if not url:
            raise de.ErrorDeDrive(r.status_code, "sin direccion de subida")
        return url


class EnDrive:
    """La API del Drive para los baldes: un cliente por hilo (requests.Session no se comparte) y las carpetas,
    buscadas o creadas una vez por proceso."""

    def __init__(self, conectar=None):
        self._conectar = conectar or (lambda: DriveConPropiedades.conectar(dormir=_pausa_corta))
        self._hilo = threading.local()
        self._carpetas: dict[tuple, str] = {}
        self._lock = threading.Lock()

    def drive(self):
        d = getattr(self._hilo, "drive", None)
        if d is None:
            d = self._hilo.drive = self._conectar()
        return d

    def carpeta(self, partes: tuple[str, ...], crear: bool) -> str | None:
        """El id de RAIZ/partes…, o None si no está y no se pide `crear`. Lo encontrado queda anotado."""
        ruta = (RAIZ, *partes)
        if ruta in self._carpetas:
            return self._carpetas[ruta]
        with self._lock:
            padre = "root"
            for i in range(1, len(ruta) + 1):
                tramo = ruta[:i]
                if tramo not in self._carpetas:
                    d = self.drive()
                    hay = d.listar(de.consulta(ruta[i - 1], padre, carpeta=True))
                    if hay:
                        self._carpetas[tramo] = hay[0]["id"]
                    elif crear:
                        r = d.api("POST", "files", params={"fields": "id"},
                                  json={"name": ruta[i - 1], "mimeType": de.CARPETA, "parents": [padre]})
                        self._carpetas[tramo] = r.json()["id"]
                    else:
                        return None
                padre = self._carpetas[tramo]
            return padre

    def subcarpetas(self, padre: str) -> list[dict]:
        return self.drive().listar(de.consulta(padre=padre, carpeta=True))

    def listar(self, padre: str) -> list[dict]:
        return self.drive().listar(de.consulta(padre=padre, carpeta=False), campos=CAMPOS)

    def buscar(self, padre: str, clave: str) -> list[dict]:
        q = (de.consulta(padre=padre, carpeta=False)
             + f" and appProperties has {{ key='clave' and value='{de.comillas(propiedad_clave(clave))}' }}")
        return self.drive().listar(q, campos=CAMPOS)

    def crear(self, padre: str, nombre: str, datos: bytes, tipo: str, props: dict, descripcion: str) -> dict:
        d = self.drive()
        meta = {"name": nombre, "parents": [padre], "mimeType": tipo, "appProperties": props,
                "description": descripcion}
        if len(datos) <= UN_PEDIDO_HASTA:
            cuerpo, contenido = de.multipart(meta, bytes(datos), tipo)
            return d.api("POST", de.SUBIDA, params={"uploadType": "multipart", "fields": CAMPOS}, data=cuerpo,
                         headers={"Content-Type": contenido}, timeout=TIMEOUT_SUBIDA).json()
        # Grande: de a tramos desde el disco, con lo de afuera desde el primer pedido.
        with tempfile.TemporaryDirectory() as carpeta_local:
            ruta = Path(carpeta_local) / "archivo"
            ruta.write_bytes(datos)
            d.extra = {"appProperties": props, "description": descripcion}
            try:
                return d.subir(ruta, padre, nombre, tipo=tipo)
            finally:
                d.extra = None

    def reescribir(self, id_: str, datos: bytes, tipo: str, props: dict) -> dict:
        """Los datos nuevos de un archivo chico (y la fecha en sus propiedades), en un pedido: el id sigue igual."""
        cuerpo, contenido = de.multipart({"mimeType": tipo, "appProperties": props}, bytes(datos), tipo)
        try:
            return self.drive().api("PATCH", f"{de.SUBIDA}/{id_}", params={"uploadType": "multipart",
                                                                             "fields": CAMPOS},
                                    data=cuerpo, headers={"Content-Type": contenido}, timeout=TIMEOUT_SUBIDA).json()
        except de.ErrorDeDrive as exc:
            if exc.estado == 404:
                raise YaNoEsta(id_) from exc
            raise

    def bajar(self, id_: str) -> bytes:
        try:
            return self.drive().api("GET", f"files/{id_}", params={"alt": "media"}, timeout=TIMEOUT_LECTURA).content
        except de.ErrorDeDrive as exc:
            if exc.estado == 404:
                raise YaNoEsta(id_) from exc
            raise

    def borrar(self, id_: str) -> None:
        self.drive().borrar(id_)


class EnMemoria:
    """El Drive de mentira para las pruebas (lo mismo que EnDrive, en un dict). `falla`: el error del próximo
    pedido; `pedidos`: lo que se pidió."""

    def __init__(self):
        self.carpetas: dict[tuple, str] = {}
        self.archivos: dict[str, dict] = {}
        self.pedidos: list[str] = []
        self.falla: Exception | None = None
        self._n = 0
        self._lock = threading.Lock()

    def _pedido(self, que: str) -> None:
        self.pedidos.append(que)
        if self.falla is not None:
            falla, self.falla = self.falla, None
            raise falla

    def _id(self) -> str:
        self._n += 1
        return f"m{self._n}"

    def carpeta(self, partes, crear):
        ruta = tuple(partes)
        if ruta not in self.carpetas:
            self._pedido("carpeta")
            if not crear:
                return None
            for i in range(1, len(ruta) + 1):   # con las de arriba, como en el Drive
                if ruta[:i] not in self.carpetas:
                    self.carpetas[ruta[:i]] = self._id()
        return self.carpetas[ruta]

    def subcarpetas(self, padre):
        self._pedido("subcarpetas")
        return [{"id": i, "name": r[-1]} for r, i in self.carpetas.items()
                if len(r) > 1 and self.carpetas.get(r[:-1]) == padre]

    def _ver(self, f: dict) -> dict:
        return {k: v for k, v in f.items() if k not in ("datos", "padre")}

    def listar(self, padre):
        self._pedido("listar")
        return [self._ver(f) for f in self.archivos.values() if f["padre"] == padre]

    def buscar(self, padre, clave):
        self._pedido("buscar")
        c = propiedad_clave(clave)
        return [self._ver(f) for f in self.archivos.values()
                if f["padre"] == padre and f["appProperties"].get("clave") == c]

    def crear(self, padre, nombre, datos, tipo, props, descripcion):
        self._pedido("crear")
        with self._lock:
            id_ = self._id()
            self.archivos[id_] = {"id": id_, "name": nombre, "padre": padre, "mimeType": tipo,
                                  "appProperties": dict(props), "description": descripcion, "datos": bytes(datos),
                                  "size": str(len(datos)), "md5Checksum": md5(bytes(datos)),
                                  "createdTime": f"{self._n:08d}"}
        return self._ver(self.archivos[id_])

    def reescribir(self, id_, datos, tipo, props):
        self._pedido("reescribir")
        f = self.archivos.get(id_)
        if f is None:
            raise YaNoEsta(id_)
        f.update(datos=bytes(datos), mimeType=tipo, size=str(len(datos)), md5Checksum=md5(bytes(datos)))
        f["appProperties"].update(props)
        return self._ver(f)

    def bajar(self, id_):
        self._pedido("bajar")
        f = self.archivos.get(id_)
        if f is None:
            raise YaNoEsta(id_)
        return f["datos"]

    def borrar(self, id_):
        self._pedido("borrar")
        self.archivos.pop(id_, None)


# --------------------------------------------------------------------------- un balde en el Drive

class Balde:
    """Un balde del Storage, en el Drive: leer, guardar, listar, borrar y existe, con la memoria adelante."""

    hay_drive = True

    def __init__(self, balde: str, donde, memoria: Memoria | None = None, vigencia_s: float = VIGENCIA_S,
                 reloj=time.monotonic):
        if balde not in CARPETAS:
            raise ValueError(f"Balde desconocido: {balde!r}")
        self.balde = balde
        self.donde = donde
        self.memoria = memoria or Memoria()
        self.vigencia_s = vigencia_s
        self.reloj = reloj
        self._indice: dict[str, tuple[float, Objeto | None]] = {}
        self._lock = threading.Lock()

    def _carpeta(self, grupo: str, crear: bool = False) -> str | None:
        return self.donde.carpeta((CARPETAS[self.balde], grupo), crear)

    def _anotar(self, clave: str, obj: Objeto | None) -> None:
        with self._lock:
            self._indice[clave] = (self.reloj(), obj)

    def _buscar(self, clave: str) -> list[Objeto]:
        """Lo que hay en el Drive con esa clave, del más viejo al más nuevo (dos, si un reemplazo se cortó)."""
        padre = self._carpeta(grupo_de(clave))
        if padre is None:
            return []
        hay = [objeto_de(f, clave) for f in self.donde.buscar(padre, clave)
               if clave_de_archivo(f, self.balde) == clave]
        return hay

    def _entrada(self, clave: str) -> Objeto | None:
        with self._lock:
            x = self._indice.get(clave)
        if x is not None and self.reloj() - x[0] < self.vigencia_s:
            return x[1]
        hay = self._buscar(clave)
        obj = hay[-1] if hay else None
        self._anotar(clave, obj)
        return obj

    def existe(self, clave: str) -> Objeto | None:
        return self._entrada(clave)

    def fresco(self, clave: str) -> Objeto | None:
        """Lo que hay ahora en el Drive con esa clave (siempre pregunta; queda anotado)."""
        hay = self._buscar(clave)
        obj = hay[-1] if hay else None
        self._anotar(clave, obj)
        return obj

    def leer(self, clave: str) -> bytes | None:
        obj = self._entrada(clave)
        if obj is None:
            return None
        rapido = self.memoria.traer(_en_memoria(obj))
        if rapido is not None:
            return rapido
        try:
            datos = bytes(self.donde.bajar(obj.id))
        except YaNoEsta:
            # Otro proceso lo reemplazó grande (otro id) o lo borró: se mira de nuevo una vez.
            hay = self._buscar(clave)
            obj = hay[-1] if hay else None
            self._anotar(clave, obj)
            if obj is None:
                return None
            datos = bytes(self.donde.bajar(obj.id))
        if (obj.n is not None and len(datos) != obj.n) or (obj.md5 and md5(datos) != obj.md5):
            raise ArchivoRoto(clave)
        self.memoria.guardar(_en_memoria(obj), datos)
        return datos

    def guardar(self, clave: str, datos: bytes, tipo: str | None = None,
                modificado: datetime | None = None) -> Objeto:
        """Guarda (o reemplaza) el archivo de esa clave. `modificado`: la fecha que lleva (la copia del Storage le
        deja la de allá, así lo que se borra por viejo sigue su cuenta)."""
        if prohibida(self.balde, clave):
            raise ValueError(NADA_DE_CLIENTES)
        datos = bytes(datos)
        tipo = tipo or tipo_de(clave)
        cuando = modificado or datetime.now(timezone.utc)
        props = propiedades(self.balde, clave, cuando)
        with self._lock:
            x = self._indice.get(clave)
        if x is not None and self.reloj() - x[0] < self.vigencia_s:   # recién buscado o listado: se sabe
            viejos = [x[1]] if x[1] is not None else []
        else:
            viejos = self._buscar(clave)
        meta = None
        if viejos and len(datos) <= UN_PEDIDO_HASTA:
            try:
                meta = self.donde.reescribir(viejos[-1].id, datos, tipo, {"modificado": props["modificado"]})
                sobran = viejos[:-1]
            except YaNoEsta:
                viejos = self._buscar(clave)
        if meta is None:
            meta = self.donde.crear(self._carpeta(grupo_de(clave), crear=True), nombre_en_drive(clave), datos, tipo,
                                    props, clave)
            sobran = viejos
        local = md5(datos)
        n = int(meta["size"]) if meta.get("size") not in (None, "") else len(datos)
        if n != len(datos) or (meta.get("md5Checksum") and meta["md5Checksum"] != local):
            raise ArchivoRoto(clave)
        for v in sobran:  # el de antes (si se subió otro) y los de más de un reemplazo cortado
            if v.id and v.id != meta.get("id"):
                try:
                    self.donde.borrar(v.id)
                except Exception as exc:  # noqa: BLE001  (queda uno de más: se lee el más nuevo)
                    log.warning("almacen_drive: no se pudo borrar un %s anterior (%s)", clave, _motivo(exc))
                self.memoria.olvidar_id(v.id)
        obj = Objeto(clave, len(datos), cuando, meta.get("md5Checksum") or local, meta["id"])
        self._anotar(clave, obj)
        self.memoria.guardar(_en_memoria(obj), datos)
        return obj

    def borrar(self, clave: str) -> None:
        for v in self._buscar(clave):
            self.donde.borrar(v.id)
            self.memoria.olvidar_id(v.id)
        self._anotar(clave, None)

    def grupos(self) -> list[str]:
        padre = self.donde.carpeta((CARPETAS[self.balde],), False)
        return sorted(c["name"] for c in self.donde.subcarpetas(padre)) if padre else []

    def listar(self, prefijo: str = "") -> list[Objeto]:
        """Lo que hay bajo `prefijo`, por clave (el más nuevo de cada una). Siempre pregunta al Drive."""
        grupos = [grupo_de(prefijo)] if "/" in prefijo else self.grupos()
        out: dict[str, Objeto] = {}
        for g in grupos:
            padre = self._carpeta(g)
            if padre is None:
                continue
            for f in self.donde.listar(padre):  # del más viejo al más nuevo: gana el último de cada clave
                c = clave_de_archivo(f, self.balde)
                if c and c.startswith(prefijo) and grupo_de(c) == g:
                    out[c] = objeto_de(f, c)
        for c, o in out.items():
            self._anotar(c, o)
        return sorted(out.values(), key=lambda o: o.clave)


def _motivo(exc: BaseException) -> str:
    return de.error_sin_secretos(exc)


# --------------------------------------------------------------------------- el Storage (respaldo y copia)

class BaldeS3:
    """Un balde del Storage de Supabase por S3, con la misma forma que Balde (para el respaldo y la copia)."""

    hay_drive = False

    def __init__(self, balde: str, s3=None, nombre: str | None = None):
        self.balde = balde
        self.nombre = nombre or nombre_del_balde_s3(balde)
        self._s3 = s3

    @property
    def s3(self):
        if self._s3 is None:
            self._s3 = cliente_s3()
        return self._s3

    def leer(self, clave: str) -> bytes | None:
        try:
            r = self.s3.get_object(Bucket=self.nombre, Key=clave)
        except Exception as e:  # noqa: BLE001
            if no_existe(e):
                return None
            raise
        return r["Body"].read()

    def guardar(self, clave: str, datos: bytes, tipo: str | None = None, modificado=None) -> Objeto:
        try:
            self.s3.head_bucket(Bucket=self.nombre)
        except Exception:  # noqa: BLE001  (no existe todavía: se crea, privado)
            self.s3.create_bucket(Bucket=self.nombre)
        self.s3.put_object(Bucket=self.nombre, Key=clave, Body=bytes(datos), ContentType=tipo or tipo_de(clave))
        return Objeto(clave, len(datos), datetime.now(timezone.utc), md5(bytes(datos)))

    def listar(self, prefijo: str = "") -> list[Objeto]:
        try:
            self.s3.head_bucket(Bucket=self.nombre)
        except Exception:  # noqa: BLE001  (no hay balde: no hay nada)
            return []
        out = []
        for pagina in self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.nombre, Prefix=prefijo):
            for o in pagina.get("Contents") or []:
                cuando = o.get("LastModified")
                if isinstance(cuando, datetime) and cuando.tzinfo is None:
                    cuando = cuando.replace(tzinfo=timezone.utc)
                out.append(Objeto(o["Key"], int(o.get("Size") or 0), cuando, md5_de_etag(o.get("ETag"))))
        return sorted(out, key=lambda o: o.clave)

    def existe(self, clave: str) -> Objeto | None:
        try:
            r = self.s3.head_object(Bucket=self.nombre, Key=clave)
        except Exception as e:  # noqa: BLE001
            if no_existe(e):
                return None
            raise
        return Objeto(clave, int(r.get("ContentLength") or 0), r.get("LastModified"), md5_de_etag(r.get("ETag")))

    def borrar(self, clave: str) -> None:  # de a uno: el Storage de Supabase no acepta el borrado en lote
        self.s3.delete_object(Bucket=self.nombre, Key=clave)

    def firmar(self, clave: str, segundos: int) -> str:
        return self.s3.generate_presigned_url("get_object", Params={"Bucket": self.nombre, "Key": clave},
                                              ExpiresIn=segundos)


def no_existe(e: Exception) -> bool:
    """Si el error del Storage es «no existe» (el archivo o el balde todavía no están)."""
    respuesta = getattr(e, "response", None)
    codigo = str(((respuesta or {}).get("Error") or {}).get("Code", "")) if isinstance(respuesta, dict) else ""
    return codigo in ("NoSuchKey", "404", "NotFound", "NoSuchBucket") or type(e).__name__ in ("NoSuchKey",
                                                                                              "NoSuchBucket")


def cliente_s3():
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


# --------------------------------------------------------------------------- los dos juntos

class ConRespaldo:
    """El primero para todo; el respaldo, para leer lo que el primero no tiene (lo que todavía no se copió), para
    listar (los dos juntos) y para borrar (de los dos). Lo que no puede ir al Drive (Clientes VIP) va al Storage."""

    def __init__(self, primero, respaldo):
        self.primero = primero
        self.respaldo = respaldo

    @property
    def hay_drive(self) -> bool:
        return bool(self.primero.hay_drive or self.respaldo.hay_drive)

    @property
    def drive(self):
        return self.primero if self.primero.hay_drive else self.respaldo

    def leer(self, clave: str) -> bytes | None:
        error = None
        try:
            datos = self.primero.leer(clave)
            if datos is not None:
                return datos
        except Exception as exc:  # noqa: BLE001  (se prueba con el otro; si tampoco, este error)
            error = exc
            log.warning("almacen_drive: %s no se pudo leer del primero (%s); se prueba el respaldo", clave,
                        _motivo(exc))
        try:
            datos = self.respaldo.leer(clave)
        except Exception:
            if error is not None:
                raise error from None
            raise
        if datos is None and error is not None:
            raise error
        return datos

    def guardar(self, clave: str, datos: bytes, tipo: str | None = None, modificado=None) -> Objeto:
        if self.primero.hay_drive and prohibida(self.primero.balde, clave):
            return self.respaldo.guardar(clave, datos, tipo, modificado)
        return self.primero.guardar(clave, datos, tipo, modificado)

    def existe(self, clave: str) -> Objeto | None:
        return self.primero.existe(clave) or self.respaldo.existe(clave)

    def listar(self, prefijo: str = "") -> list[Objeto]:
        mios = {o.clave: o for o in self.primero.listar(prefijo)}
        try:
            otros = {o.clave: o for o in self.respaldo.listar(prefijo)}
        except Exception as exc:  # noqa: BLE001  (sin el respaldo se lista lo del primero)
            log.warning("almacen_drive: no se pudo listar el respaldo (%s)", _motivo(exc))
            otros = {}
        return sorted({**otros, **mios}.values(), key=lambda o: o.clave)

    def borrar(self, clave: str) -> None:
        self.primero.borrar(clave)
        try:
            self.respaldo.borrar(clave)
        except Exception as exc:  # noqa: BLE001  (lo que quede en el respaldo, se va con el Storage)
            log.warning("almacen_drive: %s no se pudo borrar del respaldo (%s)", clave, _motivo(exc))


# --------------------------------------------------------------------------- el del proceso

_abiertos: dict[str, object] = {}
_forzados: dict[str, object] = {}
_sin_drive = {"si": False}
_lock_abrir = threading.Lock()


def hay_drive(env=None) -> bool:
    """Si el servidor tiene el permiso del Drive del Escuadrón (DRIVE_ESCUADRON_*). En las pruebas, nunca, salvo el
    balde que pone `usar`."""
    return not _sin_drive["si"] and de.hay_drive(env)


def abrir_balde(balde: str, env=None):
    """El balde de este proceso: el Drive (con el Storage de respaldo si está su clave), solo el Storage si no hay
    Drive, o None si no hay ninguno. Uno por proceso y por balde (la memoria y lo anotado se comparten)."""
    if balde in _forzados:
        return _forzados[balde]
    if balde in _abiertos:
        return _abiertos[balde]
    with _lock_abrir:
        if balde not in _abiertos:
            drive = Balde(balde, EnDrive()) if hay_drive(env) else None
            s3 = BaldeS3(balde, nombre=nombre_del_balde_s3(balde, env)) if hay_clave_s3(env) else None
            if drive is not None and s3 is not None:
                elegido = ConRespaldo(drive, s3) if drive_primero(env) else ConRespaldo(s3, drive)
            else:
                elegido = drive or s3
            if elegido is None:
                return None
            _abiertos[balde] = elegido
    return _abiertos[balde]


def usar(balde: str, almacen) -> None:
    """Para las pruebas: este balde es `almacen` (un Balde con EnMemoria, un ConRespaldo…)."""
    _forzados[balde] = almacen


def sin_drive(si: bool = True) -> None:
    """Para las pruebas: como si el servidor no tuviera el permiso del Drive."""
    _sin_drive["si"] = si


def olvidar() -> None:
    _abiertos.clear()
    _forzados.clear()
