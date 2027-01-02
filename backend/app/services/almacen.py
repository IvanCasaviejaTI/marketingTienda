"""El almacén de archivos de Core Tienda: los bytes van al Drive del Escuadrón y la base guarda solo dónde están.

Ivan (31/12/2026): «Supabase va a desaparecer. Todo lo que no sea Clientes VIP puede pasar al Drive sin problemas, y
luego se mudará a Azure. Clientes VIP será de Salesforce.» Qué va a dónde y por qué: docs/ARCHIVOS_AL_DRIVE.md.

En el Drive de la casilla del Escuadrón queda así (privado: lo ve solo la casilla, nunca con link):

    Core Tienda/
        Facturación/2026-12/3f9a1c2e-Factura Conaprole.pdf
        Fotos de cadenas/2026-12/…
        Cenefas/Plantillas/…   Cenefas/Resultados/…
        Calendario/Adjuntos/2026-12/…
        Colocación/2026-12/…
        Entregas/Originales/2027-01/…   Entregas/ZIP/2027-01/…     (lo que manda la agencia: aprobados_drive.py)

**Sin migración.** La misma columna de bytes de siempre guarda o los bytes (las filas de antes, o si el Drive no
anduvo en el momento) o una REFERENCIA corta (unos 250 bytes) al archivo en el Drive:

    b"\\x00ct-almacen/1\\x00" + {"id": "<id en el Drive>", "clave": "Facturación/2026-12/…", "n": 123456,
                                 "sha256": "…"}

Ningún archivo de verdad empieza así (un PDF empieza con «%PDF», un JPEG con FF D8, un PNG con 89 «PNG», un
Excel, Word, PowerPoint o ZIP con «PK», y un CSV o un texto no lleva el byte 0), así que:

- **guardar** sube al Drive y devuelve la referencia, que es lo que va a la columna. Si no hay Drive, si está
  apagado (ARCHIVOS_EN_DRIVE=0) o si Google no contesta, devuelve los bytes y van a la base como siempre: una
  subida nunca se pierde porque el Drive no anduvo (scripts/archivos_al_drive.py la lleva después).
- **leer** mira la columna: si es una referencia, el archivo sale de la memoria o del Drive; si no, son los bytes
  de siempre. Lo que baja se compara con el tamaño y el SHA-256 de la referencia: nunca se sirve un archivo roto.
- **borrar** saca del Drive lo que se borró de la base (lo que se va solo con su tarea, en cascada, lo encuentra
  el barrido de huérfanos del mismo script).

**Rápido primero** (la regla de Ivan). Lo que se lee queda en memoria (LRU, ARCHIVOS_CACHE_MB, 64 MB; hasta 8 MB
por archivo): una foto de 3 KB o una plantilla de cenefa se bajan del Drive una vez por arranque del servidor y
después salen al instante. Lo que se sube también queda en memoria (el resultado de una cenefa se baja apenas se
genera). Hasta 5 MB se sube en un solo pedido (multipart); lo más grande, con la subida reanudable de
drive_escuadron. Cada lectura tiene un plazo (PLAZO_LECTURA_S) y cada subida otro (PLAZO_SUBIDA_S).

El cliente de Drive es scripts/drive_escuadron.py (el mismo permiso de los precios: `drive.file`, la plataforma ve
y toca solo lo que subió ella). De ese módulo no se cambia nada: acá se usan su `Drive.api`, `carpeta`, `subir`,
`listar` y `borrar`. Nunca nada de Clientes VIP: un área que suene a clientes no sube (AREA_PROHIBIDA).

En las pruebas, `usar(EnMemoria())` pone el Drive de mentira (con demora opcional, para medir).
"""
from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import logging
import os
import re
import secrets
import sys
import tempfile
import threading
import time
import unicodedata
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

logger = logging.getLogger(__name__)

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"

# --------------------------------------------------------------------------- las áreas

RAIZ = "Core Tienda"
FACTURACION = "Facturación"
FOTOS_DE_CADENAS = "Fotos de cadenas"
CENEFAS_PLANTILLAS = "Cenefas/Plantillas"
CENEFAS_RESULTADOS = "Cenefas/Resultados"
CALENDARIO_ADJUNTOS = "Calendario/Adjuntos"
COLOCACION = "Colocación"
# La historia de las tablas que solo crecen (etapa 2a, app/services/historia.py): un archivo por tabla y por mes, con
# su índice en las propiedades del archivo. Son archivos fijos (ORIGEN_FIJO): el barrido de huérfanos no los ve.
HISTORIA_NOTIFICACIONES = "Historia/Notificaciones"
HISTORIA_PRECIOS = "Historia/Precios de las listas"
HISTORIA_USO_DE_IA = "Historia/Uso de IA"
HISTORIA_AUDITORIA = "Historia/Auditoría"
HISTORIA_SALUD = "Historia/Salud"
AREAS_HISTORIA = (HISTORIA_NOTIFICACIONES, HISTORIA_PRECIOS, HISTORIA_USO_DE_IA, HISTORIA_AUDITORIA, HISTORIA_SALUD)
# Lo aprobado al Drive (0143, 01/01/2027): el ORIGINAL de cada imagen suelta que manda la agencia (el servidor
# recibía solo la vista previa de 1600 px) y el ZIP de cada envío. El original se sube desde un temporal
# (guardar_ruta): nunca entero en memoria. Ver app/services/aprobados_drive.py.
ENTREGAS_ORIGINALES = "Entregas/Originales"
ENTREGAS_ZIP = "Entregas/ZIP"
AREAS = (FACTURACION, FOTOS_DE_CADENAS, CENEFAS_PLANTILLAS, CENEFAS_RESULTADOS, CALENDARIO_ADJUNTOS, COLOCACION,
         ENTREGAS_ORIGINALES, ENTREGAS_ZIP, *AREAS_HISTORIA)
# La copia del catálogo del e-commerce (app/services/productos_ti.py, 01/01/2027): un archivo fijo (ORIGEN_FIJO) que
# se reemplaza con cada bajada buena del feed y se lee cuando el feed no contesta.
CATALOGO_DE_TIENDA = "Catálogo de Tienda"
# Clientes VIP nunca va al Drive (Ivan: «Clientes VIP será de Salesforce»).
AREA_PROHIBIDA = re.compile(r"vip|client|ticket|c[eé]dula|fidelidad", re.I)

# Lo que sube el almacén lleva en appProperties su «origen». ORIGEN, lo de las filas de la base: el barrido de
# huérfanos de scripts/archivos_al_drive.py lista solo eso y borra lo que ninguna fila nombra. ORIGEN_FIJO, un archivo
# de clave fija que se reemplaza entero en cada corrida y que ninguna fila nombra (la historia de los precios de cada
# cadena, scripts/historia_precios.py): el barrido nunca lo ve. Ver Almacen.leer_fijo y Almacen.reemplazar_fijo.
ORIGEN = "core-tienda"
ORIGEN_FIJO = "core-tienda-fijo"

# --------------------------------------------------------------------------- la referencia

MAGICO = b"\x00ct-almacen/1\x00"
# Una referencia nunca pasa de esto; una fila con más bytes es un archivo de verdad. En SQL:
# octet_length(columna) < TOPE_REFERENCIA trae solo las referencias sin leer un archivo entero.
TOPE_REFERENCIA = 1024
# Drive guarda la clave en appProperties: clave y valor juntos, hasta 124 bytes.
TOPE_CLAVE = 110

# --------------------------------------------------------------------------- los plazos y la memoria

UN_PEDIDO_HASTA = 5 * 1024 * 1024        # multipart (un pedido); más grande, subida reanudable
PLAZO_LECTURA_S = 45.0
PLAZO_SUBIDA_S = 120.0
TIMEOUT_LECTURA = (5, 40)                # conectar, leer (cada pedido a Google)
TIMEOUT_SUBIDA = (5, 110)
A_LA_VEZ = 8                             # pedidos al Drive a la vez desde un proceso (sus propios hilos)
CACHE_MB = 64
CACHE_POR_ARCHIVO = 8 * 1024 * 1024


class ArchivoNoDisponible(Exception):
    """El archivo está en el Drive y no se pudo traer (sin permiso, Google no contesta, ya no está o llegó roto).
    El texto es para la persona; nunca trae un token ni una dirección."""


SIN_DRIVE = ("El archivo está guardado en el Drive del Escuadrón y este servidor no tiene el permiso del Drive "
             "(DRIVE_ESCUADRON_REFRESH_TOKEN).")
NO_CONTESTA = "El archivo está en el Drive y el Drive no contestó: probá de nuevo en un rato."
YA_NO_ESTA = "El archivo ya no está en el Drive."
ROTO = "El archivo que bajó del Drive no es el que se guardó (no coincide el tamaño o la huella)."


class Referencia(NamedTuple):
    id: str
    clave: str
    n: int
    sha256: str


def huella(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def armar_referencia(id_: str, clave: str, datos: bytes) -> bytes:
    """Lo que va en la columna en vez de los bytes. Pura."""
    return armar_referencia_de(id_, clave, len(datos), huella(datos))


def armar_referencia_de(id_: str, clave: str, n: int, sha256: str) -> bytes:
    """La referencia de un archivo del que ya se sabe el tamaño y la huella (uno que se subió desde un temporal,
    sin tenerlo entero en memoria). Pura."""
    cuerpo = json.dumps({"id": id_, "clave": clave, "n": int(n), "sha256": sha256},
                        ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ref = MAGICO + cuerpo
    if len(ref) >= TOPE_REFERENCIA:
        raise ValueError("La referencia quedó demasiado larga")
    return ref


def referencia_de(valor) -> Referencia | None:
    """La referencia que hay en la columna, o None si son los bytes de un archivo (o nada). Pura."""
    if valor is None:
        return None
    if isinstance(valor, memoryview):
        valor = valor.tobytes()
    if not isinstance(valor, (bytes, bytearray)) or len(valor) >= TOPE_REFERENCIA or not valor.startswith(MAGICO):
        return None
    try:
        d = json.loads(bytes(valor[len(MAGICO):]).decode("utf-8"))
        ref = Referencia(str(d["id"]), str(d["clave"]), int(d["n"]), str(d["sha256"]))
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return None
    return ref if ref.id and re.fullmatch(r"[0-9a-f]{64}", ref.sha256) else None


def es_referencia(valor) -> bool:
    return referencia_de(valor) is not None


def tamano_real(valor) -> int:
    """Lo que pesa el archivo: el de la referencia o el de los bytes. Pura."""
    ref = referencia_de(valor)
    if ref is not None:
        return ref.n
    return len(valor) if valor is not None else 0


# --------------------------------------------------------------------------- las claves

_NO_VA = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def nombre_seguro(nombre: str | None) -> str:
    """El nombre del archivo para el Drive: sin carpetas ni caracteres raros, en una línea. Pura."""
    limpio = _NO_VA.sub(" ", unicodedata.normalize("NFC", nombre or "")).strip(" .")
    return re.sub(r"\s+", " ", limpio) or "archivo"


def _recortar_utf8(texto: str, tope: int) -> str:
    while len(texto.encode("utf-8")) > tope:
        texto = texto[:-1]
    return texto


def armar_clave(area: str, unico: str, nombre: str | None, cuando: datetime | None = None) -> str:
    """«Facturación/2026-12/<unico>-<nombre>», de hasta TOPE_CLAVE bytes (se recorta el nombre, nunca lo que la
    hace única). Pura."""
    if area not in AREAS:
        raise ValueError(f"Área desconocida: {area!r}")
    if AREA_PROHIBIDA.search(area):
        raise ValueError("Nada de clientes va al Drive")
    mes = (cuando or datetime.now(timezone.utc)).strftime("%Y-%m")
    base = f"{area}/{mes}/{unico}-"
    nombre = nombre_seguro(nombre)
    punto = nombre.rfind(".")
    ext = nombre[punto:] if 0 < punto and len(nombre) - punto <= 8 else ""
    raiz = nombre[: len(nombre) - len(ext)] if ext else nombre
    lugar = TOPE_CLAVE - len(base.encode("utf-8")) - len(ext.encode("utf-8"))
    if lugar < 1:
        raise ValueError("La clave no entra")
    return base + _recortar_utf8(raiz, lugar).rstrip(" .") + ext


def clave_nueva(area: str, nombre: str | None, cuando: datetime | None = None) -> str:
    return armar_clave(area, secrets.token_hex(4), nombre, cuando)


def separar(clave: str) -> tuple[str, str]:
    """(carpeta adentro de «Core Tienda», nombre del archivo). Pura."""
    carpeta, _, nombre = clave.rpartition("/")
    return carpeta, nombre


# Drive: cada propiedad (clave y valor juntos) hasta 124 bytes, y hasta 30 por archivo.
TOPE_PROPIEDAD = 124
TOPE_PROPIEDADES = 30


def propiedades_del_archivo(clave: str, origen: str = ORIGEN, extra: dict | None = None) -> dict[str, str]:
    """Las appProperties de un archivo del almacén: su clave, su origen y las de `extra` (la historia guarda ahí su
    índice; no pueden pisar la clave ni el origen). ValueError si alguna no entra en lo que acepta Drive. Pura."""
    props = {str(k): str(v) for k, v in (extra or {}).items() if v is not None}
    props.update(clave=clave, origen=origen)
    if len(props) > TOPE_PROPIEDADES:
        raise ValueError("Demasiadas propiedades para un archivo del Drive")
    for k, v in props.items():
        if len(k.encode("utf-8")) + len(v.encode("utf-8")) > TOPE_PROPIEDAD:
            raise ValueError(f"La propiedad {k!r} no entra en el Drive")
    return props


# --------------------------------------------------------------------------- la memoria

class Memoria:
    """Lo último que se leyó o se subió, por id del Drive, hasta `tope` bytes en total (LRU). Sirve desde varios
    hilos a la vez."""

    def __init__(self, tope: int = CACHE_MB * 1024 * 1024, por_archivo: int = CACHE_POR_ARCHIVO):
        self.tope = tope
        self.por_archivo = por_archivo
        self._datos: OrderedDict[str, bytes] = OrderedDict()
        self._ocupa = 0
        self._lock = threading.Lock()
        self.aciertos = 0
        self.fallas = 0

    def traer(self, id_: str) -> bytes | None:
        with self._lock:
            datos = self._datos.get(id_)
            if datos is None:
                self.fallas += 1
                return None
            self._datos.move_to_end(id_)
            self.aciertos += 1
            return datos

    def guardar(self, id_: str, datos: bytes) -> None:
        if len(datos) > min(self.por_archivo, self.tope):
            return
        with self._lock:
            viejo = self._datos.pop(id_, None)
            if viejo is not None:
                self._ocupa -= len(viejo)
            self._datos[id_] = datos
            self._ocupa += len(datos)
            while self._ocupa > self.tope and self._datos:
                _, sale = self._datos.popitem(last=False)
                self._ocupa -= len(sale)

    def olvidar(self, id_: str | None = None) -> None:
        with self._lock:
            if id_ is None:
                self._datos.clear()
                self._ocupa = 0
            else:
                viejo = self._datos.pop(id_, None)
                if viejo is not None:
                    self._ocupa -= len(viejo)

    @property
    def ocupa(self) -> int:
        return self._ocupa


# --------------------------------------------------------------------------- dónde se guardan los bytes

class EnMemoria:
    """El Drive de mentira, para las pruebas y para medir: guarda en un dict. `demora`, los segundos que tarda cada
    pedido (para estimar lo que agrega la red); `falla`, el error que tira el próximo pedido."""

    def __init__(self, demora: float = 0.0):
        self.archivos: dict[str, dict] = {}
        self.demora = demora
        self.falla: Exception | None = None
        self.pedidos: list[str] = []
        self._n = 0
        self._lock = threading.Lock()

    def _pedido(self, que: str) -> None:
        self.pedidos.append(que)
        if self.demora:
            time.sleep(self.demora)
        if self.falla is not None:
            falla, self.falla = self.falla, None
            raise falla

    def subir(self, clave: str, datos: bytes, tipo: str, origen: str = ORIGEN, propiedades: dict | None = None) -> str:
        props = propiedades_del_archivo(clave, origen, propiedades)
        self._pedido("subir")
        with self._lock:
            self._n += 1
            id_ = f"m{self._n}"
            self.archivos[id_] = {"id": id_, "clave": clave, "datos": bytes(datos), "tipo": tipo, "origen": origen,
                                  "creado": datetime.now(timezone.utc).isoformat(), "props": props}
        return id_

    def subir_ruta(self, clave: str, ruta: Path, tipo: str, origen: str = ORIGEN,
                   propiedades: dict | None = None) -> str:
        return self.subir(clave, Path(ruta).read_bytes(), tipo, origen, propiedades)

    def bajar(self, id_: str) -> bytes:
        self._pedido("bajar")
        if id_ not in self.archivos:
            raise ArchivoNoDisponible(YA_NO_ESTA)
        return self.archivos[id_]["datos"]

    def borrar(self, id_: str) -> None:
        self._pedido("borrar")
        self.archivos.pop(id_, None)

    def buscar(self, clave: str) -> dict | None:
        self._pedido("buscar")
        return next(({"id": f["id"], "n": len(f["datos"])} for f in self.archivos.values() if f["clave"] == clave),
                    None)

    def todos(self) -> list[dict]:
        self._pedido("listar")
        return [{"id": f["id"], "nombre": separar(f["clave"])[1], "n": len(f["datos"]), "creado": f["creado"]}
                for f in self.archivos.values() if f.get("origen", ORIGEN) == ORIGEN]

    def con_clave(self, clave: str) -> list[dict]:
        """Todos los que tienen esa clave, del más viejo al más nuevo (como los lista el Drive)."""
        self._pedido("buscar")
        return [{"id": f["id"], "n": len(f["datos"]), "creado": f["creado"]}
                for f in self.archivos.values() if f["clave"] == clave]

    def listar_por(self, clave: str, valor: str) -> list[dict]:
        self._pedido("listar")
        return [{"id": f["id"], "nombre": separar(f["clave"])[1], "n": len(f["datos"]), "creado": f["creado"],
                 "props": dict(f.get("props") or {})}
                for f in list(self.archivos.values()) if (f.get("props") or {}).get(clave) == valor]

    def marcar(self, id_: str, propiedades: dict) -> None:
        self._pedido("marcar")
        if id_ not in self.archivos:
            raise ArchivoNoDisponible(YA_NO_ESTA)
        props = self.archivos[id_].setdefault("props", {})
        for k, v in propiedades.items():
            if v is None:
                props.pop(k, None)
            else:
                props[k] = str(v)


def drive_modulo():
    """scripts/drive_escuadron.py (va en la imagen del servidor: el Dockerfile copia todo backend/)."""
    if str(SCRIPTS) not in sys.path:
        sys.path.append(str(SCRIPTS))
    import drive_escuadron  # noqa: PLC0415

    return drive_escuadron


def _pausa_corta(segundos: float) -> None:
    """Entre reintentos, a lo sumo un segundo: alguien está esperando el archivo en la pantalla."""
    time.sleep(min(segundos, 1.0))


class EnDrive:
    """El Drive de verdad (drive_escuadron.Drive), un cliente por hilo (requests.Session no se comparte). Las
    carpetas se buscan o se crean una vez por proceso y quedan anotadas."""

    def __init__(self, conectar=None):
        self._conectar = conectar or (lambda: drive_modulo().Drive.conectar(dormir=_pausa_corta))
        self._hilo = threading.local()
        self._carpetas: dict[str, str] = {}
        self._lock_carpetas = threading.Lock()

    def drive(self):
        d = getattr(self._hilo, "drive", None)
        if d is None:
            d = self._hilo.drive = self._conectar()
        return d

    def carpeta(self, ruta: str) -> str:
        """El id de «Core Tienda/<ruta>», creando lo que falte. Una sola vez por proceso para cada carpeta."""
        completa = f"{RAIZ}/{ruta}" if ruta else RAIZ
        hecho = self._carpetas.get(completa)
        if hecho:
            return hecho
        with self._lock_carpetas:
            padre, camino = "root", []
            for parte in completa.split("/"):
                camino.append(parte)
                clave = "/".join(camino)
                if clave not in self._carpetas:
                    self._carpetas[clave], _ = self.drive().carpeta(parte, padre)
                padre = self._carpetas[clave]
            return padre

    def subir(self, clave: str, datos: bytes, tipo: str, origen: str = ORIGEN, propiedades: dict | None = None) -> str:
        propiedades = propiedades_del_archivo(clave, origen, propiedades)
        carpeta, nombre = separar(clave)
        padre = self.carpeta(carpeta)
        d = self.drive()
        if len(datos) <= UN_PEDIDO_HASTA:
            limite = "ct" + secrets.token_hex(16)
            meta = {"name": nombre, "parents": [padre], "mimeType": tipo, "appProperties": propiedades}
            cuerpo = b"".join([
                f"--{limite}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode(),
                json.dumps(meta, ensure_ascii=False).encode("utf-8"),
                f"\r\n--{limite}\r\nContent-Type: {tipo}\r\n\r\n".encode(),
                bytes(datos),
                f"\r\n--{limite}--".encode(),
            ])
            r = d.api("POST", drive_modulo().SUBIDA, params={"uploadType": "multipart", "fields": "id,size"},
                      data=cuerpo, headers={"Content-Type": f"multipart/related; boundary={limite}"},
                      timeout=TIMEOUT_SUBIDA)
            return r.json()["id"]
        # Grande: la subida reanudable de drive_escuadron, de a tramos desde el disco; después, la clave.
        with tempfile.TemporaryDirectory() as carpeta_local:
            ruta = Path(carpeta_local) / "archivo"
            ruta.write_bytes(datos)
            return self._subir_de_a_tramos(ruta, padre, nombre, tipo, propiedades)

    def subir_ruta(self, clave: str, ruta: Path, tipo: str, origen: str = ORIGEN,
                   propiedades: dict | None = None) -> str:
        """subir, desde un archivo del disco: lo grande va de a tramos sin leerlo entero (el original de una
        entrega, hasta 25 MB)."""
        ruta = Path(ruta)
        if ruta.stat().st_size <= UN_PEDIDO_HASTA:
            return self.subir(clave, ruta.read_bytes(), tipo, origen, propiedades)
        propiedades = propiedades_del_archivo(clave, origen, propiedades)
        carpeta, nombre = separar(clave)
        return self._subir_de_a_tramos(ruta, self.carpeta(carpeta), nombre, tipo, propiedades)

    def _subir_de_a_tramos(self, ruta: Path, padre: str, nombre: str, tipo: str, propiedades: dict) -> str:
        d = self.drive()
        id_ = d.subir(ruta, padre, nombre, tipo=tipo)["id"]
        d.api("PATCH", f"files/{id_}", params={"fields": "id"}, json={"appProperties": propiedades},
              timeout=TIMEOUT_SUBIDA)
        return id_

    def bajar(self, id_: str) -> bytes:
        de = drive_modulo()
        try:
            r = self.drive().api("GET", f"files/{id_}", params={"alt": "media"}, timeout=TIMEOUT_LECTURA)
        except de.ErrorDeDrive as exc:
            if exc.estado == 404:
                raise ArchivoNoDisponible(YA_NO_ESTA) from exc
            raise
        return r.content

    def borrar(self, id_: str) -> None:
        self.drive().borrar(id_)

    def buscar(self, clave: str) -> dict | None:
        de = drive_modulo()
        q = f"appProperties has {{ key='clave' and value='{de.comillas(clave)}' }} and trashed = false"
        hay = self.drive().listar(q)
        if not hay:
            return None
        return {"id": hay[0]["id"], "n": int(hay[0].get("size") or 0)}

    def todos(self) -> list[dict]:
        """Todo lo que subió la plataforma al almacén (para el barrido de huérfanos)."""
        q = "appProperties has { key='origen' and value='core-tienda' } and trashed = false"
        return [{"id": f["id"], "nombre": f.get("name"), "n": int(f.get("size") or 0), "creado": f.get("createdTime")}
                for f in self.drive().listar(q)]

    def con_clave(self, clave: str) -> list[dict]:
        """Todos los que tienen esa clave, del más viejo al más nuevo (listar ordena por createdTime)."""
        de = drive_modulo()
        q = f"appProperties has {{ key='clave' and value='{de.comillas(clave)}' }} and trashed = false"
        return [{"id": f["id"], "n": int(f.get("size") or 0), "creado": f.get("createdTime")}
                for f in self.drive().listar(q)]

    def listar_por(self, clave: str, valor: str) -> list[dict]:
        """Los archivos con esa propiedad (la historia: su índice), del más viejo al más nuevo, con sus propiedades.
        Un solo pedido hasta mil archivos."""
        de = drive_modulo()
        q = f"appProperties has {{ key='{de.comillas(clave)}' and value='{de.comillas(valor)}' }} and trashed = false"
        return [{"id": f["id"], "nombre": f.get("name"), "n": int(f.get("size") or 0), "creado": f.get("createdTime"),
                 "props": dict(f.get("appProperties") or {})}
                for f in self.drive().listar(q, campos="id,name,size,createdTime,appProperties")]

    def marcar(self, id_: str, propiedades: dict) -> None:
        """Cambia propiedades del archivo (None las saca); las demás quedan como estaban."""
        self.drive().api("PATCH", f"files/{id_}", params={"fields": "id"},
                         json={"appProperties": {k: (None if v is None else str(v)) for k, v in propiedades.items()}},
                         timeout=TIMEOUT_LECTURA)


# --------------------------------------------------------------------------- el almacén

class Almacen:
    """Lo que usan la plataforma y el script de la copia: guardar, leer y borrar, con la memoria adelante."""

    def __init__(self, donde, memoria: Memoria | None = None, a_la_vez: int = A_LA_VEZ):
        self.donde = donde
        self.memoria = memoria or Memoria()
        self._turnos = threading.BoundedSemaphore(a_la_vez)

    def guardar(self, area: str, nombre: str | None, datos: bytes, tipo: str = "application/octet-stream",
                clave: str | None = None) -> bytes:
        """Sube y devuelve la referencia para la columna. Tira el error si no pudo (el que llama decide)."""
        clave = clave or clave_nueva(area, nombre)
        if AREA_PROHIBIDA.search(clave.split("/", 1)[0]):
            raise ValueError("Nada de clientes va al Drive")
        with self._turnos:
            id_ = self.donde.subir(clave, datos, tipo or "application/octet-stream")
        self.memoria.guardar(id_, bytes(datos))
        return armar_referencia(id_, clave, datos)

    def guardar_ruta(self, area: str, nombre: str | None, ruta: Path, n: int, sha256: str,
                     tipo: str = "application/octet-stream") -> bytes:
        """guardar, desde un temporal del que ya se sabe el tamaño y la huella (se calcularon al copiarlo de a 1
        MB). No queda en memoria: nadie lo lee enseguida (lo aprobado se copia del lado de Google)."""
        clave = clave_nueva(area, nombre)
        if AREA_PROHIBIDA.search(clave.split("/", 1)[0]):
            raise ValueError("Nada de clientes va al Drive")
        with self._turnos:
            id_ = self.donde.subir_ruta(clave, ruta, tipo or "application/octet-stream")
        return armar_referencia_de(id_, clave, n, sha256)

    # ---- la historia (app/services/historia.py): archivos fijos con su índice en las propiedades

    def subir_con_propiedades(self, clave: str, datos: bytes, tipo: str, propiedades: dict) -> Referencia:
        """Sube un archivo fijo (ORIGEN_FIJO: el barrido de huérfanos no lo ve) con más appProperties, sin borrar
        nada: el que llama comprueba y borra lo viejo después. Devuelve su referencia."""
        if AREA_PROHIBIDA.search(clave.split("/", 1)[0]):
            raise ValueError("Nada de clientes va al Drive")
        with self._turnos:
            id_ = self.donde.subir(clave, datos, tipo or "application/octet-stream", origen=ORIGEN_FIJO,
                                   propiedades=propiedades)
        self.memoria.guardar(id_, bytes(datos))
        return Referencia(id_, clave, len(datos), huella(datos))

    def listar_por(self, clave: str, valor: str) -> list[dict]:
        with self._turnos:
            return self.donde.listar_por(clave, valor)

    def marcar(self, id_: str, propiedades: dict) -> None:
        with self._turnos:
            self.donde.marcar(id_, propiedades)

    def copiar(self, clave: str, datos: bytes, tipo: str) -> tuple[bytes, bool]:
        """Para la copia de lo que ya estaba en la base: si ya hay un archivo con esa clave y ese tamaño (una
        corrida que se cortó antes de anotar la referencia), lo usa en vez de subir otro. (referencia, si subió)."""
        with self._turnos:
            hay = self.donde.buscar(clave)
        if hay and hay["n"] == len(datos):
            return armar_referencia(hay["id"], clave, datos), False
        return self.guardar(clave.split("/", 1)[0], None, datos, tipo, clave=clave), True

    # ---- los archivos fijos: una clave que no cambia y un archivo que se reemplaza entero (ORIGEN_FIJO)

    def leer_fijo(self, clave: str) -> bytes | None:
        """El archivo de esa clave (el más nuevo, si quedaron dos de un reemplazo que se cortó) o None si no hay
        ninguno. Si el Drive no contesta o llega roto, tira: el que llama no tiene que confundir «no hay» con «no
        se pudo leer» (la historia de los precios no se vuelve a empezar porque el Drive no anduvo un rato)."""
        with self._turnos:
            hay = self.donde.con_clave(clave)
        if not hay:
            return None
        ultimo = hay[-1]
        with self._turnos:
            datos = bytes(self.donde.bajar(ultimo["id"]))
        if ultimo.get("n") and len(datos) != ultimo["n"]:
            raise ArchivoNoDisponible(ROTO)
        return datos

    def reemplazar_fijo(self, clave: str, datos: bytes, tipo: str = "application/octet-stream") -> str:
        """Sube el archivo de esa clave y recién después borra los anteriores: si la subida falla, queda el de
        antes. Devuelve el id nuevo. Si un borrado falla queda uno de más, que leer_fijo saltea (lee el más nuevo)
        y el próximo reemplazo borra."""
        if AREA_PROHIBIDA.search(clave.split("/", 1)[0]):
            raise ValueError("Nada de clientes va al Drive")
        with self._turnos:
            antes = self.donde.con_clave(clave)
            id_ = self.donde.subir(clave, datos, tipo or "application/octet-stream", origen=ORIGEN_FIJO)
        for viejo in antes:
            try:
                with self._turnos:
                    self.donde.borrar(viejo["id"])
            except Exception as exc:  # noqa: BLE001
                logger.warning("almacen: no se pudo borrar el %s anterior (%s)", clave, _motivo(exc))
        return id_

    def leer(self, ref: Referencia) -> bytes:
        datos = self.memoria.traer(ref.id)
        return datos if datos is not None else self.bajar(ref)

    def bajar(self, ref: Referencia) -> bytes:
        """Del Drive, sin mirar la memoria; lo comprueba contra la referencia y lo deja en memoria."""
        with self._turnos:
            datos = bytes(self.donde.bajar(ref.id))
        if len(datos) != ref.n or huella(datos) != ref.sha256:
            raise ArchivoNoDisponible(ROTO)
        self.memoria.guardar(ref.id, datos)
        return datos

    def borrar(self, ref: Referencia) -> None:
        self.memoria.olvidar(ref.id)
        with self._turnos:
            self.donde.borrar(ref.id)


_almacen: Almacen | None = None
_forzado = False
_lock = threading.Lock()
_pool: ThreadPoolExecutor | None = None


async def en_hilo(fn, *args):
    """En los hilos del almacén (A_LA_VEZ), no en los de asyncio.to_thread: esperar al Drive no le quita hilos al
    resto del servidor (Pillow, los Excel, los JSON de las cadenas). Lo usa también lo aprobado al Drive."""
    global _pool
    if _pool is None:
        with _lock:
            if _pool is None:
                _pool = ThreadPoolExecutor(max_workers=A_LA_VEZ, thread_name_prefix="almacen")
    return await asyncio.get_running_loop().run_in_executor(_pool, functools.partial(fn, *args))


_en_hilo = en_hilo


def subidas_encendidas(env=None) -> bool:
    """ARCHIVOS_EN_DRIVE: «0» apaga las subidas nuevas al Drive (lo que ya está se sigue leyendo); sin poner o «1»,
    suben si hay permiso del Drive."""
    env = os.environ if env is None else env
    return (env.get("ARCHIVOS_EN_DRIVE") or "1").strip().lower() not in ("0", "false", "no", "off")


def almacen() -> Almacen | None:
    """El almacén del proceso, o None si no hay Drive (sin DRIVE_ESCUADRON_REFRESH_TOKEN: una PC, las pruebas)."""
    global _almacen
    if _almacen is not None or _forzado:
        return _almacen
    with _lock:
        if _almacen is None and not _forzado:
            try:
                hay = drive_modulo().hay_drive()
            except Exception:  # noqa: BLE001  (sin el módulo, sin Drive)
                hay = False
            if hay:
                try:
                    mb = int(os.environ.get("ARCHIVOS_CACHE_MB") or CACHE_MB)
                except ValueError:
                    mb = CACHE_MB
                _almacen = Almacen(EnDrive(), Memoria(tope=max(0, mb) * 1024 * 1024))
    return _almacen


def usar(almacen_o_donde) -> Almacen | None:
    """Para las pruebas: pone un almacén (o un EnMemoria, que se envuelve). None: sin Drive."""
    global _almacen, _forzado
    if almacen_o_donde is not None and not isinstance(almacen_o_donde, Almacen):
        almacen_o_donde = Almacen(almacen_o_donde)
    _almacen, _forzado = almacen_o_donde, True
    return _almacen


def preparar_para_un_script() -> Almacen | None:
    """Para un script de una PC o de la consola de Render: el permiso de las variables de entorno o, si no están,
    el del archivo que deja autorizar_drive.py. None si no hay ninguno (lo que está en la base se lee igual)."""
    de = drive_modulo()
    if de.credenciales(de.CREDENCIALES) is None:
        return almacen()
    return usar(Almacen(EnDrive(conectar=lambda: de.Drive.conectar(archivo=de.CREDENCIALES, dormir=_pausa_corta))))


def olvidar() -> None:
    """Vuelve a mirar la configuración la próxima vez (las pruebas, al terminar)."""
    global _almacen, _forzado
    _almacen, _forzado = None, False


def _motivo(exc: BaseException) -> str:
    try:
        return drive_modulo().error_sin_secretos(exc)
    except Exception:  # noqa: BLE001
        return type(exc).__name__


# --------------------------------------------------------------------------- lo que usa la plataforma

async def guardar(area: str, nombre: str | None, datos: bytes, tipo: str = "application/octet-stream") -> bytes:
    """Lo que va en la columna: la referencia al Drive o, si no hay Drive o no anduvo, los mismos bytes. Nunca
    tira por el Drive."""
    a = almacen()
    if a is None or not datos or not subidas_encendidas():
        return datos
    try:
        return await asyncio.wait_for(_en_hilo(a.guardar, area, nombre, datos, tipo), PLAZO_SUBIDA_S)
    except Exception as exc:  # noqa: BLE001  (queda en la base y la copia la lleva después)
        logger.warning("almacen: %s no subió al Drive (%s); queda en la base", area, _motivo(exc))
        return datos


async def guardar_ruta(area: str, nombre: str | None, ruta: Path, n: int, sha256: str,
                       tipo: str = "application/octet-stream") -> bytes | None:
    """guardar, desde un temporal (ver a_temporal): la referencia, o None si no hay Drive, está apagado o no
    anduvo (el que llama decide si los bytes van a la base). Nunca tira por el Drive."""
    a = almacen()
    if a is None or not n or not subidas_encendidas():
        return None
    try:
        return await asyncio.wait_for(en_hilo(a.guardar_ruta, area, nombre, ruta, n, sha256, tipo), PLAZO_SUBIDA_S)
    except Exception as exc:  # noqa: BLE001
        logger.warning("almacen: %s no subió al Drive (%s)", area, _motivo(exc))
        return None


class Temporal(NamedTuple):
    """Un archivo que llegó, copiado a un temporal: dónde, cuánto pesa y su SHA-256."""
    ruta: Path
    n: int
    sha256: str


async def a_temporal(leer, tope: int, prefijo: str = "ct-") -> Temporal | None:
    """Copia lo que da `leer(n)` (el read de un UploadFile) a un temporal de a 1 MB, con su SHA-256, sin tenerlo
    entero en memoria. None si viene vacío o pasa de `tope` bytes (el temporal se borra). El que llama borra el
    temporal cuando termina."""
    h = hashlib.sha256()
    n = 0
    with tempfile.NamedTemporaryFile(prefix=prefijo, delete=False) as f:
        ruta = Path(f.name)
        while parte := await leer(1024 * 1024):
            n += len(parte)
            if n > tope:
                break
            h.update(parte)
            f.write(parte)
    if n <= 0 or n > tope:
        ruta.unlink(missing_ok=True)
        return None
    return Temporal(ruta, n, h.hexdigest())


async def guardar_varios(area: str, archivos: list[tuple[str | None, bytes, str]]) -> list[bytes]:
    """guardar para varios (nombre, datos, tipo) a la vez, en el mismo orden."""
    return list(await asyncio.gather(*(guardar(area, n, d, t) for n, d, t in archivos)))


async def leer(valor) -> bytes | None:
    """Los bytes del archivo a partir de lo que hay en la columna. ArchivoNoDisponible si está en el Drive y no se
    pudo traer."""
    ref = referencia_de(valor)
    if ref is None:
        return valor.tobytes() if isinstance(valor, memoryview) else valor
    a = almacen()
    if a is None:
        raise ArchivoNoDisponible(SIN_DRIVE)
    rapido = a.memoria.traer(ref.id)
    if rapido is not None:
        return rapido
    try:
        return await asyncio.wait_for(_en_hilo(a.bajar, ref), PLAZO_LECTURA_S)
    except ArchivoNoDisponible:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("almacen: no se pudo leer %s del Drive (%s)", ref.clave, _motivo(exc))
        raise ArchivoNoDisponible(NO_CONTESTA) from exc


async def leer_para_servir(valor) -> bytes | None:
    """leer, para una ruta: si el Drive no lo da, 503 con qué hacer (o 404 si ya no está)."""
    from fastapi import HTTPException  # noqa: PLC0415

    try:
        return await leer(valor)
    except ArchivoNoDisponible as exc:
        raise HTTPException(status_code=404 if str(exc) == YA_NO_ESTA else 503, detail=str(exc)) from exc


def leer_sincronico(valor) -> bytes | None:
    """leer, para los scripts sin asyncio."""
    ref = referencia_de(valor)
    if ref is None:
        return valor.tobytes() if isinstance(valor, memoryview) else valor
    a = almacen()
    if a is None:
        raise ArchivoNoDisponible(SIN_DRIVE)
    return a.leer(ref)


async def borrar(*valores) -> int:
    """Saca del Drive los archivos de esas referencias (lo demás, bytes o None, se ignora). Nunca tira: lo que no se
    pudo borrar lo encuentra el barrido de huérfanos. Devuelve cuántos borró."""
    refs = [r for r in (referencia_de(v) for v in valores) if r is not None]
    a = almacen() if refs else None
    if a is None:
        return 0

    def trabajo() -> int:
        hechos = 0
        for ref in refs:
            try:
                a.borrar(ref)
                hechos += 1
            except Exception as exc:  # noqa: BLE001
                logger.warning("almacen: no se pudo borrar %s del Drive (%s)", ref.clave, _motivo(exc))
        return hechos

    try:
        return await asyncio.wait_for(_en_hilo(trabajo), PLAZO_SUBIDA_S)
    except Exception as exc:  # noqa: BLE001
        logger.warning("almacen: el borrado en el Drive no terminó (%s)", _motivo(exc))
        return 0


def solo_referencias(columna):
    """La condición de SQL para traer solo las filas cuya columna es (puede ser) una referencia, sin leer los
    archivos enteros: octet_length(columna) < TOPE_REFERENCIA. Después se confirma con referencia_de."""
    from sqlalchemy import func  # noqa: PLC0415

    return func.octet_length(columna) < TOPE_REFERENCIA
