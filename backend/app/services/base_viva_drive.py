"""Dónde vive la base viva de productos (app/services/base_viva.py): en la memoria del servidor y en el Drive.

En el Drive del Escuadrón (privado, solo la casilla) quedan archivos de **clave fija**, que se reescriben (el mismo id
siempre), nunca filas de la base de datos:

    Core Tienda/Base de productos/
        indice.json                      de qué extracción arrancó, cuántos productos hay de cada cadena, cuándo
        Productos/<cadena>.json.gz       los productos de una cadena (una fila por código)
        Veredictos/00.json.gz … 15.json.gz   los veredictos, repartidos por la clase (crc32 % 16)

Son archivos fijos del almacén (almacen.Almacen.reemplazar_fijo, como la historia de los precios): en appProperties su
clave y `origen = core-tienda-fijo`, que el barrido de huérfanos de scripts/archivos_al_drive.py nunca ve.

**Rápido primero.** En memoria, cada cadena es una tabla compacta (Tabla): una tupla por producto, sus palabras
normalizadas en un solo texto (para buscar con una expresión regular y no producto por producto) y un diccionario
código → fila. Se carga sola (un pedido para listar y uno por archivo, de a 4) la primera vez que alguien la usa; hasta
que termina, todo contesta vacío al toque (nunca hace esperar una búsqueda). Lo que cambia se guarda en el Drive de a
tandas (GUARDAR_CADA_S después del primer cambio), solo lo que cambió.

**Nunca se pisa lo de otro.** La semilla de los lunes (scripts/base_viva_semilla.py) escribe desde otro proceso. Antes
de reescribir un archivo, si en el Drive cambió desde que se leyó, se baja y se fusiona (base_viva.fusionar: gana lo
visto más recientemente; para los veredictos, la persona y después lo más nuevo); y cada REVISAR_CADA_S se mira si
hay algo nuevo en el Drive (un pedido) y se trae.

Sin Drive (una PC, las pruebas) es una base en memoria que empieza vacía. En las pruebas: FijosEnMemoria.

Con BASE_VIVA=0 (base_viva.encendida) no se crea: precalentar no hace nada y base_viva contesta vacío sin pasar por acá.
"""
from __future__ import annotations

import asyncio
import bisect
import gzip
import json
import logging
import re
import sys
import threading
import time
import zlib
from array import array
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, datetime, timezone
from typing import Iterable, Protocol

from app.services import base_viva as bv
from app.services.base_viva import ProductoBase, Veredicto

logger = logging.getLogger(__name__)

CARPETA = "Base de productos"
CLAVE_INDICE = f"{CARPETA}/indice.json"
PREFIJO_PRODUCTOS = f"{CARPETA}/Productos/"
PREFIJO_VEREDICTOS = f"{CARPETA}/Veredictos/"
TANDAS_VEREDICTOS = 16
GZ = "application/gzip"
JSON = "application/json; charset=utf-8"

GUARDAR_CADA_S = 60.0
REVISAR_CADA_S = 15 * 60.0
REINTENTAR_CARGA_S = 5 * 60.0
BAJAR_A_LA_VEZ = 4
VERSION = 1
VERSION_LINEAS = 2     # el archivo de una cadena, de a líneas (codificar_crudas)

# Las columnas de una fila de producto, en el archivo y en la memoria (la tupla).
COLUMNAS = ("codigo", "nombre", "marca", "tamano", "link", "foto", "precio", "lista", "moneda", "visto",
            "disponible", "desde", "seccion", "barcode", "muerto")
(F_CODIGO, F_NOMBRE, F_MARCA, F_TAMANO, F_LINK, F_FOTO, F_PRECIO, F_LISTA, F_MONEDA, F_VISTO, F_DISPONIBLE,
 F_DESDE, F_SECCION, F_BARCODE, F_MUERTO) = range(len(COLUMNAS))
COLUMNAS_VEREDICTO = ("producto_id", "clase", "sirve", "por_que", "fecha", "quien", "sku_ti")


# --------------------------------------------------------------------------- las claves (puras)

def slug(texto: str) -> str:
    """«Estación Hogar» → «estacion-hogar». Pura."""
    return re.sub(r"[^a-z0-9]+", "-", bv.sin_tildes(texto)).strip("-") or "x"


def clave_cadena(cadena: str) -> str:
    return f"{PREFIJO_PRODUCTOS}{slug(cadena)}.json.gz"


def tanda_de(clase: str) -> int:
    """En qué archivo de veredictos va una clase (siempre el mismo). Pura."""
    return zlib.crc32(clase.encode("utf-8")) % TANDAS_VEREDICTOS


def clave_tanda(n: int) -> str:
    return f"{PREFIJO_VEREDICTOS}{n:02d}.json.gz"


# --------------------------------------------------------------------------- filas ↔ productos (puras)

_COMPARTIDOS: dict = {}


def _compartido(valor):
    """El mismo objeto para los valores que se repiten mucho (marcas, monedas, fechas, secciones): ahorra memoria."""
    if valor is None:
        return None
    hay = _COMPARTIDOS.get(valor)
    if hay is None:
        if len(_COMPARTIDOS) > 50_000:
            return sys.intern(valor) if isinstance(valor, str) else valor
        hay = _COMPARTIDOS[valor] = valor
    return hay


def _epoch(cuando: datetime | None) -> int | None:
    if cuando is None:
        return None
    if cuando.tzinfo is None:
        cuando = cuando.replace(tzinfo=timezone.utc)
    return int(cuando.timestamp())


def fila_de(p: ProductoBase) -> tuple:
    """La tupla de memoria (y la fila del archivo) de un producto. Pura."""
    return (
        p.codigo, p.nombre, _compartido(p.marca), _compartido(p.tamano), p.link, p.foto_url,
        None if p.precio is None else round(float(p.precio), 2),
        None if p.precio_lista is None else round(float(p.precio_lista), 2),
        _compartido(p.moneda or "UYU"), _compartido(_epoch(p.visto_en)), _compartido(p.disponible or bv.SIN_DATO),
        _compartido(p.precio_sin_cambios_desde.isoformat() if p.precio_sin_cambios_desde else None),
        _compartido(p.seccion_ti), p.barcode, 1 if p.link_muerto else 0,
    )


def producto_de(cadena: str, f: tuple) -> ProductoBase:
    """El ProductoBase de una tupla. Pura."""
    return ProductoBase(
        id=bv.id_de(cadena, f[F_CODIGO]), cadena=cadena, codigo=f[F_CODIGO], nombre=f[F_NOMBRE], marca=f[F_MARCA],
        tamano=f[F_TAMANO], link=f[F_LINK], foto_url=f[F_FOTO], precio=f[F_PRECIO], precio_lista=f[F_LISTA],
        moneda=f[F_MONEDA] or "UYU",
        visto_en=datetime.fromtimestamp(f[F_VISTO], timezone.utc) if f[F_VISTO] else None,
        disponible=f[F_DISPONIBLE] if f[F_DISPONIBLE] in bv.DISPONIBLES else bv.SIN_DATO,
        precio_sin_cambios_desde=date.fromisoformat(f[F_DESDE]) if f[F_DESDE] else None,
        seccion_ti=f[F_SECCION], barcode=f[F_BARCODE], link_muerto=bool(f[F_MUERTO]),
    )


def _fila_valida(f) -> tuple | None:
    if not isinstance(f, list) or len(f) != len(COLUMNAS) or not f[F_CODIGO] or not f[F_NOMBRE]:
        return None
    f[F_CODIGO], f[F_NOMBRE] = str(f[F_CODIGO]), str(f[F_NOMBRE])
    for i in (F_MARCA, F_TAMANO, F_MONEDA, F_VISTO, F_DISPONIBLE, F_DESDE, F_SECCION):
        f[i] = _compartido(f[i])
    return tuple(f)


def codificar_cadena(cadena: str, filas: Iterable[tuple], texto: str | None = None) -> bytes:
    """El archivo de una cadena (codificar_crudas, a partir de las tuplas). Puro."""
    return codificar_crudas(cadena, [_cruda(f) for f in filas], texto)


def _cruda(f) -> str:
    return json.dumps(list(f), ensure_ascii=False, separators=(",", ":"))


def _tupla(cruda: str) -> tuple:
    f = json.loads(cruda)
    for i in (F_MARCA, F_TAMANO, F_MONEDA, F_VISTO, F_DISPONIBLE, F_DESDE, F_SECCION):
        f[i] = _compartido(f[i])
    return tuple(f)


def codificar_crudas(cadena: str, crudas: list[str], texto: str | None = None) -> bytes:
    """El archivo de una cadena, comprimido y de a líneas: la cabecera (JSON), una línea por producto (su fila en
    JSON) y, si se da, el texto para buscar (una línea por producto: Tabla.texto). Así cargar no arma ninguna tupla
    ni normaliza ningún nombre: cada línea queda tal cual en memoria. Puro."""
    cabeza = json.dumps({"v": VERSION_LINEAS, "cadena": cadena, "columnas": list(COLUMNAS), "n": len(crudas),
                         "texto": texto is not None}, ensure_ascii=False, separators=(",", ":"))
    partes = [cabeza, *crudas]
    cuerpo = "\n".join(partes) + "\n" + (texto or "")
    return gzip.compress(cuerpo.encode("utf-8"), 6)


_CODIGO_DE_CRUDA = re.compile(r'^\["((?:[^"\\]|\\.)*)",')


def decodificar_tabla(datos: bytes) -> "Tabla":
    """La Tabla de un archivo de cadena (con su texto, si viene y cuadra). ValueError si no es uno."""
    contenido = gzip.decompress(datos).decode("utf-8")
    primera, _, resto = contenido.partition("\n")
    cabeza = json.loads(primera)
    if not isinstance(cabeza, dict) or cabeza.get("columnas") != list(COLUMNAS) or not cabeza.get("cadena"):
        raise ValueError("no es un archivo de la base viva")
    if "filas" in cabeza:   # el formato de antes: un solo JSON
        crudas = cabeza.get("filas") or []
        filas = [f for f in map(_fila_valida, crudas) if f is not None]
        texto = cabeza.get("texto") if len(filas) == len(crudas) and isinstance(cabeza.get("texto"), str) else None
        return Tabla(str(cabeza["cadena"]), filas, texto)
    n = int(cabeza.get("n") or 0)
    lineas = resto.split("\n")
    crudas = lineas[:n]
    if len(crudas) != n:
        raise ValueError("archivo cortado")
    codigos = []
    for c in crudas:
        m = _CODIGO_DE_CRUDA.match(c)
        if not m:
            raise ValueError("fila rota")
        codigo = m.group(1)
        codigos.append(json.loads(f'"{codigo}"') if "\\" in codigo else codigo)
    texto = lineas[n:2 * n] if cabeza.get("texto") else None
    return Tabla.de_crudas(str(cabeza["cadena"]), crudas, codigos, texto)


def decodificar_cadena(datos: bytes) -> tuple[str, list[tuple]]:
    """(cadena, filas) de un archivo de cadena. ValueError si no es uno. Puro."""
    t = decodificar_tabla(datos)
    return t.cadena, t.filas


def _ver_de(v: Veredicto) -> tuple:
    return (bool(v.sirve), v.por_que or "", _epoch(v.fecha) or 0, _compartido(v.quien or bv.IA))


def codificar_veredictos(items: Iterable[tuple[tuple[str, str, str], tuple]]) -> bytes:
    """Un archivo de veredictos: ((producto_id, clase, sku), (sirve, por_que, fecha, quien)). Puro."""
    filas = [[pid, clase, 1 if sirve else 0, por_que, fecha, quien, sku or None]
             for (pid, clase, sku), (sirve, por_que, fecha, quien) in items]
    cuerpo = {"v": VERSION, "columnas": list(COLUMNAS_VEREDICTO), "filas": filas}
    return gzip.compress(json.dumps(cuerpo, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 6)


def decodificar_veredictos(datos: bytes) -> list[tuple[tuple[str, str, str], tuple]]:
    cuerpo = json.loads(gzip.decompress(datos).decode("utf-8"))
    if not isinstance(cuerpo, dict) or cuerpo.get("columnas") != list(COLUMNAS_VEREDICTO):
        raise ValueError("no es un archivo de veredictos")
    out = []
    for f in cuerpo.get("filas") or []:
        if isinstance(f, list) and len(f) == len(COLUMNAS_VEREDICTO) and f[0] and f[1]:
            out.append(((str(f[0]), _compartido(str(f[1])), str(f[6] or "")),
                        (bool(f[2]), str(f[3] or ""), int(f[4] or 0), _compartido(str(f[5] or bv.IA)))))
    return out


def veredicto_de(clave: tuple[str, str, str], valor: tuple) -> Veredicto:
    (pid, clase, sku), (sirve, por_que, fecha, quien) = clave, valor
    return Veredicto(producto_id=pid, clase=clase, sirve=sirve, por_que=por_que,
                     fecha=datetime.fromtimestamp(fecha, timezone.utc), quien=quien, sku_ti=sku or None)


def gana_valor(nuevo: tuple, viejo: tuple | None) -> bool:
    """Al juntar dos copias de un veredicto (la de la memoria y la del Drive): la persona, y si no, el más nuevo."""
    if viejo is None:
        return True
    if (nuevo[3] == bv.PERSONA) != (viejo[3] == bv.PERSONA):
        return nuevo[3] == bv.PERSONA
    return nuevo[2] >= viejo[2]


# --------------------------------------------------------------------------- una cadena en memoria

def linea_de(f: tuple) -> str:
    """La línea de un producto en el texto para buscar: sus palabras (base_viva.palabras_de), cada una con un espacio
    adelante, así buscar una palabra es buscar « palabra» (un literal: el re salta rápido). Pura."""
    return "".join(" " + p for p in bv.palabras_de(f[F_NOMBRE], f[F_MARCA]))


class Tabla:
    """Los productos de una cadena: una tupla por producto, código → fila, y el texto para buscar (las palabras
    normalizadas de cada producto, una línea por fila, en un solo str). Ese texto viaja en el archivo (así cargar no
    normaliza 250.000 nombres) y, si cambia un nombre, se rearma con las líneas que ya tenía: solo las nuevas se
    normalizan."""

    __slots__ = ("cadena", "_crudas", "_muertos", "codigos", "_texto", "_inicios", "_nuevas")

    # Cada producto se guarda como su fila en JSON (un str: unos 250 bytes) y se arma la tupla recién cuando se usa
    # (buscar devuelve hasta 500): con 400.000 productos, unos 110 MB menos que una tupla por producto. Si el link
    # está muerto va aparte (_muertos), para que buscar no tenga que leer la fila.

    def __init__(self, cadena: str, filas: list[tuple] | None = None, texto: str | None = None):
        self.cadena = cadena
        self._crudas: list[str] = []
        self._muertos = bytearray()
        self.codigos: dict[str, int] = {}
        self._texto: str | None = None
        self._inicios: array | None = None
        self._nuevas: dict[int, str] = {}        # fila → su línea, si cambió desde que se armó el texto
        filas = list(filas or ())
        lineas = texto.split("\n")[:-1] if texto else None
        if lineas is not None and len(lineas) == len(filas) and all(ln.startswith(" ") for ln in lineas):
            for f in filas:
                if f[F_CODIGO] not in self.codigos:
                    self.codigos[f[F_CODIGO]] = len(self._crudas)
                    self._crudas.append(_cruda(f))
                    self._muertos.append(1 if f[F_MUERTO] else 0)
            if len(self._crudas) == len(filas):
                self._armar(lineas)
                return
            self._crudas, self._muertos, self.codigos = [], bytearray(), {}
        for f in filas:
            self.poner(f)

    @classmethod
    def de_crudas(cls, cadena: str, crudas: list[str], codigos: list[str], lineas: list[str] | None) -> "Tabla":
        """La tabla de un archivo (decodificar_tabla): cada fila queda en memoria tal cual vino, sin armarla."""
        t = cls(cadena)
        if len(set(codigos)) != len(codigos):   # un archivo con códigos repetidos: por el camino largo
            return cls(cadena, [_tupla(c) for c in crudas])
        t._crudas = crudas
        t._muertos = bytearray(1 if c.endswith(",1]") else 0 for c in crudas)
        t.codigos = {c: i for i, c in enumerate(codigos)}
        if lineas is not None and len(lineas) == len(crudas) and all(ln.startswith(" ") for ln in lineas):
            t._armar(lineas)
        else:
            t._nuevas = {i: linea_de(_tupla(c)) for i, c in enumerate(crudas)}
        return t

    def __len__(self) -> int:
        return len(self._crudas)

    @property
    def filas(self) -> list[tuple]:
        """Todas las filas como tuplas (arma todas: para escribir o fusionar una cadena entera, no para buscar)."""
        return [_tupla(c) for c in self._crudas]

    def crudas(self) -> list[str]:
        return list(self._crudas)

    def fila_i(self, i: int) -> tuple:
        return _tupla(self._crudas[i])

    def fila(self, codigo: str) -> tuple | None:
        i = self.codigos.get(codigo)
        return None if i is None else _tupla(self._crudas[i])

    def poner(self, f: tuple) -> None:
        i = self.codigos.get(f[F_CODIGO])
        if i is None:
            i = self.codigos[f[F_CODIGO]] = len(self._crudas)
            self._crudas.append(_cruda(f))
            self._muertos.append(1 if f[F_MUERTO] else 0)
            self._nuevas[i] = linea_de(f)
        else:
            viejo = _tupla(self._crudas[i])
            self._crudas[i] = _cruda(f)
            self._muertos[i] = 1 if f[F_MUERTO] else 0
            if viejo[F_NOMBRE] != f[F_NOMBRE] or viejo[F_MARCA] != f[F_MARCA]:
                self._nuevas[i] = linea_de(f)

    def _linea(self, i: int) -> str:
        if i in self._nuevas:
            return self._nuevas[i]
        fin = self._texto.find("\n", self._inicios[i])
        return self._texto[self._inicios[i]:fin]

    def _armar(self, lineas: list[str]) -> None:
        inicios = array("l")
        pos = 0
        for linea in lineas:
            inicios.append(pos)
            pos += len(linea) + 1
        self._texto = "\n".join(lineas) + "\n"
        self._inicios = inicios
        self._nuevas = {}

    def texto(self) -> str:
        """El texto para buscar, al día (una línea por fila, cada una terminada en salto de línea)."""
        if self._texto is None or self._nuevas:
            self._armar([self._linea(i) for i in range(len(self._crudas))])
        return self._texto

    def preparar(self) -> None:
        self.texto()

    def _filas_con(self, palabra: str, texto: str) -> set[int]:
        fin = r"(?=[ \n])" if palabra[0].isdigit() else ""
        patron = re.compile(re.escape(" " + palabra) + fin)   # empieza con un literal: el re salta rápido
        inicios = self._inicios
        return {bisect.bisect_right(inicios, m.start()) - 1
                for m in patron.finditer(texto)}

    def buscar(self, palabras: list[str]) -> list[tuple[float, int]]:
        """(parecido, fila) de los productos que tienen todas las palabras (base_viva.coincide): las filas de cada
        palabra con una expresión regular sobre el texto entero, cruzadas entre sí."""
        if not palabras or not self._crudas:
            return []
        texto = self.texto()
        candidatas: set[int] | None = None
        for p in sorted(set(palabras), key=len, reverse=True):
            filas = self._filas_con(p, texto)
            candidatas = filas if candidatas is None else candidatas & filas
            if not candidatas:
                return []
        salida = []
        for i in candidatas:
            if self._muertos[i]:
                continue
            tokens = self._linea(i).split()
            enteras = sum(1 for p in palabras if p in tokens)
            salida.append((enteras * 10 - len(tokens) * 0.1, i))
        return salida


# --------------------------------------------------------------------------- dónde se guardan los archivos

class Fijos(Protocol):
    def listar(self) -> dict[str, dict]: ...                 # clave → {"id", "n", "modificado"}
    def leer(self, id_: str) -> bytes: ...
    def escribir(self, clave: str, datos: bytes, tipo: str, id_: str | None = None) -> dict: ...  # {"id","modificado"}


class FijosEnMemoria:
    """Los archivos de clave fija en un dict (las pruebas y para medir). `demora`, segundos por pedido; `falla`, el
    error del próximo pedido; `pedidos`, lo que se pidió."""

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

    def listar(self) -> dict[str, dict]:
        self._pedido("listar")
        with self._lock:
            return {c: {"id": a["id"], "n": len(a["datos"]), "modificado": a["modificado"]}
                    for c, a in self.archivos.items()}

    def leer(self, id_: str) -> bytes:
        self._pedido("leer")
        with self._lock:
            for a in self.archivos.values():
                if a["id"] == id_:
                    return a["datos"]
        raise FileNotFoundError(id_)

    def escribir(self, clave: str, datos: bytes, tipo: str, id_: str | None = None) -> dict:
        self._pedido("escribir")
        with self._lock:
            self._n += 1
            hay = self.archivos.get(clave)
            nuevo = {"id": hay["id"] if hay else f"f{self._n}", "datos": bytes(datos), "tipo": tipo,
                     "modificado": f"{self._n:08d}"}
            self.archivos[clave] = nuevo
            return {"id": nuevo["id"], "modificado": nuevo["modificado"]}


class FijosEnCarpeta:
    """Los mismos archivos en una carpeta de la PC (para probar la semilla y medir lo que pesa, sin el Drive)."""

    def __init__(self, carpeta):
        from pathlib import Path  # noqa: PLC0415

        self.carpeta = Path(carpeta)

    def listar(self) -> dict[str, dict]:
        if not self.carpeta.exists():
            return {}
        salida = {}
        for ruta in self.carpeta.rglob("*"):
            if ruta.is_file():
                clave = ruta.relative_to(self.carpeta).as_posix()
                st = ruta.stat()
                salida[clave] = {"id": clave, "n": st.st_size, "modificado": str(st.st_mtime_ns)}
        return salida

    def leer(self, id_: str) -> bytes:
        return (self.carpeta / id_).read_bytes()

    def escribir(self, clave: str, datos: bytes, tipo: str, id_: str | None = None) -> dict:
        ruta = self.carpeta / clave
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(datos)
        return {"id": clave, "modificado": str(ruta.stat().st_mtime_ns)}


class FijosEnDrive:
    """En el Drive del Escuadrón, con los archivos fijos del almacén (almacen.Almacen.reemplazar_fijo: sube el nuevo
    y recién después borra el de antes, con origen core-tienda-fijo, que el barrido de huérfanos no ve). Cada
    reemplazo es un id nuevo: el id es la «versión» con la que se sabe si otro proceso lo cambió. Para no pedir
    archivo por archivo, se listan todos los fijos en un pedido y se quedan los de la base (si quedaron dos de un
    reemplazo cortado, el más nuevo, como leer_fijo)."""

    CAMPOS = "id,name,size,createdTime,appProperties"

    def __init__(self, almacen_):
        self.almacen = almacen_

    def listar(self) -> dict[str, dict]:
        from app.services import almacen as alm  # noqa: PLC0415

        q = f"appProperties has {{ key='origen' and value='{alm.ORIGEN_FIJO}' }} and trashed = false"
        salida: dict[str, dict] = {}
        for f in self.almacen.donde.drive().listar(q, campos=self.CAMPOS):   # del más viejo al más nuevo
            clave = (f.get("appProperties") or {}).get("clave") or ""
            if clave.startswith(f"{CARPETA}/"):
                salida[clave] = {"id": f["id"], "n": int(f.get("size") or 0), "modificado": f["id"]}
        return salida

    def leer(self, id_: str) -> bytes:
        return bytes(self.almacen.donde.bajar(id_))

    def escribir(self, clave: str, datos: bytes, tipo: str, id_: str | None = None) -> dict:
        nuevo = self.almacen.reemplazar_fijo(clave, datos, tipo)
        return {"id": nuevo, "modificado": nuevo}


def fijos_del_proceso() -> Fijos | None:
    """Los del Drive si el servidor tiene el permiso (almacen.almacen()), o None."""
    from app.services import almacen  # noqa: PLC0415

    a = almacen.almacen()
    if a is None:
        return None
    if isinstance(a.donde, almacen.EnDrive):
        return FijosEnDrive(a)
    return a.donde if hasattr(a.donde, "listar") and hasattr(a.donde, "escribir") else None


def subidas_encendidas() -> bool:
    from app.services import almacen  # noqa: PLC0415

    return almacen.subidas_encendidas()


# --------------------------------------------------------------------------- la base

class BaseEnDrive:
    """La base de verdad (base_viva.Base). `fijos` None: solo en memoria (empieza vacía y lista). `guardar_cada_s`
    None: no se guarda sola (la semilla guarda una vez al final)."""

    def __init__(self, fijos: Fijos | None, guardar_cada_s: float | None = GUARDAR_CADA_S,
                 revisar_cada_s: float = REVISAR_CADA_S, cargar_en_hilo: bool = True):
        self.fijos = fijos
        self.guardar_cada_s = guardar_cada_s
        self.revisar_cada_s = revisar_cada_s
        self.cargar_en_hilo = cargar_en_hilo
        self.tablas: dict[str, Tabla] = {}
        self._vs: dict[tuple[str, str, str], tuple] = {}
        self._por_clase: dict[str, set[tuple[str, str]]] = {}
        self._por_sku: dict[str, set[tuple[str, str]]] = {}
        self._lock = threading.RLock()
        self._sucias: set[str] = set()                 # claves de archivos con cambios sin guardar
        self._remoto: dict[str, dict] = {}             # clave → {"id", "modificado", "n"} como lo vimos por última vez
        self._indice: dict = {}
        self.lista = fijos is None
        self._cargando = False
        self._ultimo_intento = 0.0
        self._ultima_revision = time.monotonic()
        self._timer: threading.Timer | None = None
        self._guardando = threading.Lock()
        self.cargada_en_s: float | None = 0.0 if fijos is None else None
        self.ultimo_guardado: str | None = None
        self.error: str | None = None

    # ---- la carga

    def asegurar(self) -> bool:
        """Lista para usar; si no, arranca la carga (en un hilo) y devuelve False sin esperar."""
        if self.lista:
            if self.fijos is not None and time.monotonic() - self._ultima_revision > self.revisar_cada_s:
                self._ultima_revision = time.monotonic()
                threading.Thread(target=self._revisar_remoto, daemon=True, name="base-viva-revisar").start()
            return True
        with self._lock:
            if self._cargando or time.monotonic() - self._ultimo_intento < REINTENTAR_CARGA_S and self._ultimo_intento:
                return False
            self._cargando = True
            self._ultimo_intento = time.monotonic()
        if self.cargar_en_hilo:
            threading.Thread(target=self.cargar, daemon=True, name="base-viva-carga").start()
            return False
        self.cargar()
        return self.lista

    def cargar(self) -> bool:
        """Baja del Drive el índice, los productos y los veredictos, y arma las tablas. Sincrónica."""
        t0 = self._ultimo_intento = time.monotonic()
        try:
            listado = self.fijos.listar()
            archivos = {c: m for c, m in listado.items()
                        if c == CLAVE_INDICE or c.startswith(PREFIJO_PRODUCTOS) or c.startswith(PREFIJO_VEREDICTOS)}
            with ThreadPoolExecutor(BAJAR_A_LA_VEZ, thread_name_prefix="base-viva-bajar") as pool:
                datos = dict(zip(archivos, pool.map(lambda c: self.fijos.leer(archivos[c]["id"]), archivos)))
            tablas: dict[str, Tabla] = {}
            vs: list = []
            indice = {}
            for clave, contenido in datos.items():
                try:
                    if clave == CLAVE_INDICE:
                        indice = json.loads(contenido.decode("utf-8"))
                    elif clave.startswith(PREFIJO_PRODUCTOS):
                        tabla = decodificar_tabla(contenido)
                        tablas[tabla.cadena] = tabla
                    else:
                        vs += decodificar_veredictos(contenido)
                except (ValueError, OSError, UnicodeDecodeError) as exc:
                    logger.warning("base_viva: %s no se pudo leer (%s); se saltea", clave, type(exc).__name__)
            for t in tablas.values():
                t.preparar()
            with self._lock:
                # Lo que llegó mientras cargaba (agregar_o_actualizar antes de estar lista) se fusiona encima.
                for cadena, t in self.tablas.items():
                    destino = tablas.setdefault(cadena, Tabla(cadena))
                    for f in t.filas:
                        _fusionar_en(destino, f)
                self.tablas = tablas
                for k, v in vs:
                    self._poner_veredicto(k, v, comparar=True)
                self._remoto = {c: dict(m) for c, m in archivos.items()}
                self._indice = indice if isinstance(indice, dict) else {}
                self.lista = True
                self.error = None
            self.cargada_en_s = round(time.monotonic() - t0, 2)
            logger.info("base_viva: lista en %.1f s (%d productos de %d cadenas, %d veredictos)", self.cargada_en_s,
                        sum(len(t) for t in tablas.values()), len(tablas), len(self._vs))
            return True
        except Exception as exc:  # noqa: BLE001  (sin Drive o sin red: se reintenta más tarde; todo contesta vacío)
            self.error = type(exc).__name__
            logger.warning("base_viva: no se pudo cargar del Drive (%s); se reintenta en %d min", self.error,
                           REINTENTAR_CARGA_S // 60)
            return False
        finally:
            self._cargando = False

    # ---- veredictos en memoria

    def _poner_veredicto(self, clave: tuple[str, str, str], valor: tuple, comparar: bool) -> bool:
        viejo = self._vs.get(clave)
        if comparar and not gana_valor(valor, viejo):
            return False
        if viejo == valor:
            return False
        self._vs[clave] = valor
        pid, clase, sku = clave
        self._por_clase.setdefault(clase, set()).add((pid, sku))
        if sku:
            self._por_sku.setdefault(sku, set()).add((pid, clase))
        return True

    # ---- guardar en el Drive

    def _ensuciar(self, clave: str) -> None:
        self._sucias.add(clave)
        if self.fijos is None or self._timer is not None or self.guardar_cada_s is None:
            return
        self._timer = threading.Timer(self.guardar_cada_s, self._guardar_en_hilo)
        self._timer.daemon = True
        self._timer.start()

    def _guardar_en_hilo(self) -> None:
        try:
            self.guardar()
        except Exception as exc:  # noqa: BLE001
            logger.warning("base_viva: no se pudo guardar en el Drive (%s); se reintenta", type(exc).__name__)
            with self._lock:
                self._timer = None
                if self._sucias:
                    self._ensuciar(next(iter(self._sucias)))

    def guardar(self) -> int:
        """Escribe en el Drive lo que cambió (fusionando antes lo que haya cambiado allá). Devuelve cuántos archivos
        escribió. Sincrónica; de a una vez."""
        if self.fijos is None or not subidas_encendidas():
            with self._lock:
                self._timer = None
            return 0
        if not self.lista:   # nunca se escribe una cadena a medias: primero se carga lo del Drive
            with self._lock:
                self._timer = None
                if self._sucias:
                    self._ensuciar(next(iter(self._sucias)))
            return 0
        with self._guardando:
            with self._lock:
                self._timer = None
                sucias, self._sucias = set(self._sucias), set()
            if not sucias:
                return 0
            try:
                remoto = self.fijos.listar()
                escritos = 0
                for clave in sorted(sucias):
                    self._traer_si_cambio(clave, remoto.get(clave))
                    datos, tipo = self._archivo(clave)
                    hecho = self.fijos.escribir(clave, datos, tipo, (remoto.get(clave) or {}).get("id"))
                    with self._lock:
                        self._remoto[clave] = {"id": hecho["id"], "modificado": hecho.get("modificado"),
                                               "n": len(datos)}
                    escritos += 1
                indice = self._archivo_indice()
                hecho = self.fijos.escribir(CLAVE_INDICE, indice, JSON, (remoto.get(CLAVE_INDICE) or {}).get("id"))
                with self._lock:
                    self._remoto[CLAVE_INDICE] = {"id": hecho["id"], "modificado": hecho.get("modificado"),
                                                  "n": len(indice)}
                self.ultimo_guardado = datetime.now(timezone.utc).isoformat(timespec="seconds")
                return escritos
            except Exception:
                with self._lock:
                    self._sucias |= sucias
                raise

    def _archivo(self, clave: str) -> tuple[bytes, str]:
        """Lo que va en ese archivo: se copia la lista con el candado y se comprime sin él (una cadena grande tarda
        medio segundo y no frena las búsquedas)."""
        with self._lock:
            if clave.startswith(PREFIJO_PRODUCTOS):
                t = next((t for c, t in self.tablas.items() if clave_cadena(c) == clave), None)
                cadena, crudas, texto = (t.cadena, t.crudas(), t.texto()) if t else ("?", [], None)
            else:
                n = int(clave[len(PREFIJO_VEREDICTOS):].split(".")[0])
                items = [(k, v) for k, v in self._vs.items() if tanda_de(k[1]) == n]
        if clave.startswith(PREFIJO_PRODUCTOS):
            return codificar_crudas(cadena, crudas, texto), GZ
        return codificar_veredictos(items), GZ

    def _archivo_indice(self) -> bytes:
        with self._lock:
            indice = dict(self._indice)
            indice.update({
                "v": VERSION,
                "actualizado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "cadenas": {c: {"productos": len(t), "clave": clave_cadena(c)} for c, t in sorted(self.tablas.items())},
                "veredictos": len(self._vs),
            })
            self._indice = indice
        return json.dumps(indice, ensure_ascii=False, indent=1).encode("utf-8")

    def _traer_si_cambio(self, clave: str, remoto: dict | None) -> bool:
        """Si el archivo del Drive cambió desde que lo vimos (otro proceso escribió), lo baja y lo fusiona."""
        if remoto is None:
            return False
        with self._lock:
            visto = self._remoto.get(clave)
        if visto and visto.get("modificado") == remoto.get("modificado"):
            return False
        contenido = self.fijos.leer(remoto["id"])
        with self._lock:
            if clave == CLAVE_INDICE:
                try:
                    de_alla = json.loads(contenido.decode("utf-8"))
                    if isinstance(de_alla, dict) and de_alla.get("semilla"):
                        self._indice["semilla"] = de_alla["semilla"]
                except ValueError:
                    pass
            elif clave.startswith(PREFIJO_PRODUCTOS):
                cadena, filas = decodificar_cadena(contenido)
                t = self.tablas.setdefault(cadena, Tabla(cadena))
                for f in filas:
                    if _fusionar_en(t, f, del_drive=True):
                        self._sucias.add(clave)
            else:
                for k, v in decodificar_veredictos(contenido):
                    self._poner_veredicto(k, v, comparar=True)
                    if self._vs.get(k) != v:
                        self._sucias.add(clave)
            self._remoto[clave] = dict(remoto)
        return True

    def _revisar_remoto(self) -> None:
        """Trae lo que otro proceso escribió en el Drive (la semilla de los lunes). Nunca tira."""
        try:
            remoto = self.fijos.listar()
            for clave, meta in remoto.items():
                if clave == CLAVE_INDICE or clave.startswith(PREFIJO_PRODUCTOS) or clave.startswith(PREFIJO_VEREDICTOS):
                    self._traer_si_cambio(clave, meta)
        except Exception as exc:  # noqa: BLE001
            logger.info("base_viva: no se pudo mirar si hay algo nuevo en el Drive (%s)", type(exc).__name__)

    # ---- lo de la interfaz, sincrónico (se llama en un hilo)

    def _buscar(self, consulta: str, cadenas: list[str] | None, limite: int) -> list[ProductoBase]:
        palabras = bv.palabras_de_busqueda(consulta)
        if not palabras:
            return []
        quienes = bv.cadenas_de(cadenas)
        with self._lock:
            hallados = []
            for cadena, t in self.tablas.items():
                if quienes is None or cadena in quienes:
                    hallados += [(-parecido, cadena, i, t) for parecido, i in t.buscar(palabras)]
        hallados.sort(key=lambda x: (x[0], x[1], x[2]))
        with self._lock:
            return [producto_de(c, t.fila_i(i)) for _, c, i, t in hallados[:max(0, limite)]]

    def _fila_de_id(self, id_: str) -> tuple[str, tuple] | None:
        cadena, _, codigo = id_.partition(":")
        t = self.tablas.get(cadena)
        f = t.fila(codigo) if t else None
        return (cadena, f) if f else None

    def _obtener(self, ids: Iterable[str]) -> dict[str, ProductoBase]:
        with self._lock:
            salida = {}
            for i in ids:
                hay = self._fila_de_id(i)
                if hay:
                    salida[i] = producto_de(*hay)
            return salida

    def _agregar(self, productos: Iterable[ProductoBase]) -> int:
        cambiaron = 0
        with self._lock:
            for p in productos:
                if not p.cadena or not p.codigo or not p.nombre:
                    continue
                t = self.tablas.get(p.cadena)
                if t is None:
                    t = self.tablas[p.cadena] = Tabla(p.cadena)
                if _fusionar_en(t, fila_de(p)):
                    cambiaron += 1
                    self._ensuciar(clave_cadena(p.cadena))
        return cambiaron

    def _veredictos(self, clase: str, ids: Iterable[str] | None, sku_ti: str | None) -> dict[str, Veredicto]:
        sku = sku_ti or ""
        with self._lock:
            if ids is None:
                return {pid: veredicto_de((pid, clase, s), self._vs[(pid, clase, s)])
                        for pid, s in self._por_clase.get(clase, ()) if s == sku}
            salida = {}
            for pid in ids:
                v = self._vs.get((pid, clase, sku))
                if v is not None:
                    salida[pid] = veredicto_de((pid, clase, sku), v)
            return salida

    def _conocidos(self, clase: str, cadenas: list[str] | None, sku_ti: str | None):
        sku = sku_ti or ""
        quienes = bv.cadenas_de(cadenas)
        with self._lock:
            salida = []
            for pid, s in self._por_clase.get(clase, ()):
                v = self._vs[(pid, clase, s)]
                if s != sku or not v[0]:
                    continue
                hay = self._fila_de_id(pid)
                if hay is None or hay[1][F_MUERTO] or (quienes is not None and hay[0] not in quienes):
                    continue
                salida.append((hay[1][F_VISTO] or 0, pid, hay, (pid, clase, s), v))
        salida.sort(key=lambda x: (-x[0], x[1]))
        return [(producto_de(*hay), veredicto_de(k, v)) for _, _, hay, k, v in salida]

    def _guardar_veredictos(self, vs: Iterable[Veredicto]) -> int:
        guardados = 0
        with self._lock:
            for v in vs:
                if not v.producto_id or not v.clase:
                    continue
                clave = v.clave
                viejo = self._vs.get(clave)
                if viejo is not None and not bv.le_gana(v, veredicto_de(clave, viejo)):
                    continue
                if self._poner_veredicto(clave, _ver_de(v), comparar=False):
                    self._ensuciar(clave_tanda(tanda_de(v.clase)))
                guardados += 1
        return guardados

    def _marcar_link_muerto(self, id_: str) -> bool:
        with self._lock:
            hay = self._fila_de_id(id_)
            if hay is None:
                return False
            cadena, f = hay
            if not f[F_MUERTO]:
                self.tablas[cadena].poner(f[:F_MUERTO] + (1,))
                self._ensuciar(clave_cadena(cadena))
            return True

    def _confirmados_para(self, sku_ti: str):
        with self._lock:
            salida = []
            for pid, clase in self._por_sku.get(sku_ti or "", ()):
                v = self._vs[(pid, clase, sku_ti)]
                hay = self._fila_de_id(pid)
                if v[0] and hay is not None:
                    salida.append((v[2], pid, hay, (pid, clase, sku_ti), v))
        salida.sort(key=lambda x: (-x[0], x[1]))
        return [(producto_de(*hay), veredicto_de(k, v)) for _, _, hay, k, v in salida]

    def _estado(self) -> dict:
        with self._lock:
            por_cadena = {c: len(t) for c, t in sorted(self.tablas.items())}
            return {
                "lista": self.lista, "con_drive": self.fijos is not None, "error": self.error,
                "productos": sum(por_cadena.values()), "por_cadena": por_cadena, "veredictos": len(self._vs),
                "semilla": self._indice.get("semilla"),
                "bytes_en_drive": sum(int(m.get("n") or 0) for m in self._remoto.values()),
                "cargada_en_s": self.cargada_en_s, "ultimo_guardado": self.ultimo_guardado,
                "sin_guardar": len(self._sucias),
            }

    # ---- la interfaz (base_viva.Base)

    async def _correr(self, fn, *args, vacio=None):
        if not self.asegurar():
            return vacio() if callable(vacio) else vacio
        return await asyncio.to_thread(fn, *args)

    async def buscar(self, consulta: str, cadenas: list[str] | None, limite: int) -> list[ProductoBase]:
        return await self._correr(self._buscar, consulta, cadenas, limite, vacio=list)

    async def obtener(self, ids: Iterable[str]) -> dict[str, ProductoBase]:
        return await self._correr(self._obtener, list(ids), vacio=dict)

    async def agregar_o_actualizar(self, productos: Iterable[ProductoBase]) -> int:
        # Aunque no esté lista: queda en memoria y se fusiona con lo del Drive cuando termine de cargar.
        self.asegurar()
        return await asyncio.to_thread(self._agregar, list(productos))

    async def veredictos(self, clase: str, ids: Iterable[str] | None, sku_ti: str | None) -> dict[str, Veredicto]:
        return await self._correr(self._veredictos, clase, None if ids is None else list(ids), sku_ti, vacio=dict)

    async def conocidos(self, clase: str, cadenas: list[str] | None, sku_ti: str | None):
        return await self._correr(self._conocidos, clase, cadenas, sku_ti, vacio=list)

    async def guardar_veredictos(self, vs: Iterable[Veredicto]) -> int:
        self.asegurar()
        return await asyncio.to_thread(self._guardar_veredictos, list(vs))

    async def marcar_link_muerto(self, id_: str) -> bool:
        return await self._correr(self._marcar_link_muerto, id_, vacio=False)

    async def confirmados_para(self, sku_ti: str):
        return await self._correr(self._confirmados_para, sku_ti, vacio=list)

    async def estado(self) -> dict:
        self.asegurar()
        return await asyncio.to_thread(self._estado)


def _fusionar_en(t: Tabla, f: tuple, del_drive: bool = False) -> bool:
    """Pone la fila en la tabla fusionándola con la que había (base_viva.fusionar). Con `del_drive`, la que llega es
    la del Drive y la de memoria es la «nueva» (lo mismo visto a la misma hora queda como está en memoria). Devuelve
    si la tabla quedó distinta de lo que llegó (del Drive) o de lo que había (si no)."""
    hay = t.fila(f[F_CODIGO])
    if hay is None:
        t.poner(f)
        return not del_drive
    if hay == f:
        return False
    if del_drive:
        junto = fila_de(bv.fusionar(producto_de(t.cadena, f), producto_de(t.cadena, hay)))
        if junto != hay:
            t.poner(junto)
        return junto != f
    junto = fila_de(bv.fusionar(producto_de(t.cadena, hay), producto_de(t.cadena, f)))
    if junto == hay:
        return False
    t.poner(junto)
    return True


_la: BaseEnDrive | None = None
_lock_la = threading.Lock()


def base_del_proceso() -> BaseEnDrive:
    """La base del servidor: con el Drive si hay permiso; si no, en memoria."""
    global _la
    if _la is None:
        with _lock_la:
            if _la is None:
                try:
                    fijos = fijos_del_proceso()
                except Exception:  # noqa: BLE001
                    fijos = None
                _la = BaseEnDrive(fijos)
    return _la


def olvidar() -> None:
    """Para las pruebas."""
    global _la
    _la = None


def precalentar() -> None:
    """Arranca la carga del Drive en un hilo (al arrancar el servidor), para que la primera búsqueda ya la tenga. Con
    BASE_VIVA=0, nada: ni se baja ni ocupa memoria."""
    if not bv.encendida():
        logger.info("base_viva: apagada (BASE_VIVA=0): no se carga")
        return
    base_del_proceso().asegurar()


async def guardar_al_apagar(tope_s: float = 20.0) -> None:
    """Al apagar el servidor: lo que quedó sin guardar va al Drive, con un tope (nunca traba el apagado)."""
    if _la is None or not _la._sucias:
        return
    try:
        await asyncio.wait_for(asyncio.to_thread(_la.guardar), tope_s)
    except Exception as exc:  # noqa: BLE001
        logger.warning("base_viva: al apagar no se pudo guardar todo (%s)", type(exc).__name__)
