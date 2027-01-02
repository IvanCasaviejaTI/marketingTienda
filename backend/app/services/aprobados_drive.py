"""Lo aprobado, al Drive: cada archivo que se aprueba queda en «Materiales aprobados/<Acción> <año>/<Subcarpeta>/».

Pedido de Ivan (31/12/2026): «Cuando nosotros aprobamos una imagen, que se guarde automáticamente en el Drive. Se
debe crear la carpeta con el nombre de la acción si no está creada ya; muchas veces tendrás muchas tareas distintas
que son de la misma acción, por eso es importante que esté bien relacionada la acción con la tarea. Adentro de esa
carpeta ordenaríamos con subcarpetas: Banners, RRSS, etc.» Y sobre quién lo ve («ok con link»): un botón «Ver lo
aprobado en el Drive» en cada acción, con un link que abre cualquiera que lo tenga (sin cuenta de Google). El link
aparece solo adentro de la plataforma, y solo para el equipo (una cuenta externa no lo recibe).

En el Drive del Escuadrón queda así:

    Materiales aprobados/                              privada: la ve solo la casilla
        Ciberlunes 2026/                               cualquiera con el link puede verla (el botón de la acción)
            Banners/
                BANNER-HEADER-WEB_Ciberlunes_2026-11.jpg
                BANNER-CHECKOUT_Ciberlunes_2026-11.png
            RRSS/
                RRSS-FEED_Ciberlunes_2026-11.jpg
            Versiones anteriores/
                Banners/
                    BANNER-HEADER-WEB_Ciberlunes_2026-11 (aprobada el 20-11-2026).jpg
        Navidad 2026 (Redexpres)/                      una acción de otro mundo lleva el nombre del mundo
        Sin acción - Folleto de verano 2027/           una tarjeta sin acción tiene su propia carpeta

**Qué se guarda.** El ORIGINAL de cada archivo aprobado, con el nombre de la nomenclatura (#333). El de una suelta lo
manda el navegador al entregar y queda en `calendario_version_archivos.original` (la referencia al Drive del almacén
o, si el Drive no anduvo, los bytes); el de un archivo del ZIP sale del ZIP guardado (que también va al Drive). La
vista previa de 1600 px nunca: lo que no tiene original queda «sin el original» y la acción lo dice, para pedírselo a
la agencia. (Solo el script de lo de antes, con --con-vistas-previas, guarda vistas previas, y con el nombre que lo
dice.)

**Cuándo.** Cuando el envío queda decidido. Imagen por imagen (0142): lo que quedó «Aprobada»; de la forma de antes
(o arrastrando la tarjeta a Finalizado): todo el envío, cuando se aprueba. Llevar la tarjeta a Finalizado a mano (sin
decidir: «se da por aprobada») también guarda lo aprobado, y lo que esperaba revisión (`anotar_lo_aprobado`). La
decisión anota qué hay que pasar en su misma transacción (`anotar`, estado «pendiente»): aprobar sigue siendo instantáneo y una aprobación nunca se pierde
porque el Drive no anduvo. El trabajo con el Drive va después, en segundo plano (`archivar_pendientes`, que la ruta
deja corriendo al contestar); si falla, la vuelta de cada CADA_MIN minutos lo reintenta con esperas cada vez más
largas, hasta MAX_INTENTOS.

**Lo reemplazado.** Si una pieza ya aprobada se reemplaza y se aprueba la nueva, la nueva queda en su lugar y la de
antes pasa a «Versiones anteriores/<Subcarpeta>», con la fecha en que se había aprobado. «La de antes» es la de la
historia de la pieza (`anterior_id`, 0142) o, en la misma tarjeta, una con el mismo nombre (otra fase, otro envío).
Si dos tarjetas distintas de la misma acción dan el mismo nombre, la segunda lleva « (2)»: nunca se pisa una con otra.

**El Drive.** El mismo permiso de siempre (`drive.file`: la plataforma ve y toca solo lo que creó ella). Las carpetas
las crea ella; el original de una suelta, que subió ella, se copia del lado de Google (files.copy: no baja ni sube
nada); lo del ZIP se saca del ZIP a un temporal y se sube de a tramos. Las copias llevan `origen=core-tienda-aprobados`
en appProperties: el barrido de huérfanos del almacén (scripts/archivos_al_drive.py) no las toca.

Lo puro está arriba (tests/test_aprobados_drive.py); en las pruebas, `usar(AprobadosEnMemoria())` pone un Drive de
mentira.
"""
from __future__ import annotations

import asyncio
import io
import logging
import mimetypes
import re
import tempfile
import threading
import zipfile
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.core import alcance
from app.core.database import AsyncSessionLocal
from app.core.mundos import MUNDOS
from app.models.aprobados_drive import CalendarioAprobadoDrive, CalendarioCarpetaDrive
from app.models.calendario import CalendarioBarra, CalendarioTarea
from app.models.entregas import (
    CalendarioVersion, CalendarioVersionArchivo, CalendarioVersionImagen, CalendarioVersionZip, CalendarioVeredicto,
)
from app.services import almacen, nomenclatura, sin_accion, tipos_de_tarea
from app.services import veredictos as por_imagen

logger = logging.getLogger(__name__)

RAIZ = "Materiales aprobados"
ANTERIORES = "Versiones anteriores"
OTROS = "Otros"
# El material de la nomenclatura → la subcarpeta. Los que Ivan nombró («Banners, RRSS, Mailing, POP…») como los
# dijo; los demás, con el nombre del catálogo. Lo que no tiene material (una tarjeta «Otro»), en «Otros».
SUBCARPETAS = {
    "BANNER": "Banners", "DESTACADO": "Destacados", "EMM": "Email marketing", "RRSS": "RRSS", "MAILING": "Mailing",
    "WHATSAPP": "WhatsApp", "PUSH": "Push", "CENEFA": "Cenefas", "PANTALLA": "Pantallas", "POP": "POP",
    "TOTEM": "Tótem", "IMPRENTA": "Imprenta", "VIDEO": "Video monitores", "ESCRIBANA": "Bases escribana",
    "BOMBAS": "Afiche bombas", nomenclatura.KV: "KV",
}

PENDIENTE = "pendiente"
ARCHIVADO = "archivado"
ANTERIOR = "anterior"
SIN_ORIGINAL = "sin-original"
FALLIDO = "fallido"
# Las decisiones que dejan el envío decidido (las demás lo pasan al siguiente de la cadena).
DECIDIDOS = ("aprobada", "cambios", "avanzar")

MAX_INTENTOS = 8
ESPERA_PRIMERA_MIN = 5
ESPERA_TOPE_MIN = 6 * 60
CADA_MIN = 10
POR_VUELTA = 100
# Lo más que se saca de adentro de un ZIP (el ZIP ya se controló al entregar: hasta 200 MB descomprimido).
MAX_BYTES_DE_UNA_ENTRADA = 200 * 1024 * 1024
ORIGEN_EN_EL_DRIVE = "core-tienda-aprobados"
SIN_EL_ORIGINAL = ("No llegó el original (una entrega de antes, una imagen de más de 25 MB o el Drive no anduvo): "
                   "pedíselo a la agencia")
ZIP_ILEGIBLE = "El ZIP de ese envío no se pudo abrir (tiene contraseña o está dañado)"


# --------------------------------------------------------------------------- puras

def material_del_nombre(nombre: str | None) -> str | None:
    """El material que dice el nombre según la nomenclatura («BANNER-HEADER-WEB_…» → BANNER; «KV_…» → KV); None
    si el nombre no la sigue (un archivo de antes del 31/12/2026). Pura."""
    ind = nomenclatura.indice()
    leido = nomenclatura.leer_nombre(nombre, ind)
    if not leido.get("ok"):
        return None
    pieza = ind.por_codigo.get(leido["codigo"])
    return pieza["material"] if pieza else None


def material_de_la_tarjeta(tipo: str | None) -> str | None:
    """El material del tipo de la tarjeta (banners → BANNER); None sin tipo o con «Otro». Pura."""
    t = tipos_de_tarea.tipo_de(tipo) if tipo and tipo != tipos_de_tarea.GENERICO else None
    return t["codigo"] if t else None


def subcarpeta(nombre: str | None, material_tarjeta: str | None) -> str:
    """«Banners», «RRSS», «KV»…: el material que dice el nombre del archivo y, si no dice, el de la tarjeta. Pura."""
    material = material_del_nombre(nombre) or material_tarjeta
    return SUBCARPETAS.get(material or "", OTROS)


def nombre_de_carpeta(accion: str | None, titulo: str | None, anio: int, mundo: str | None) -> str:
    """«Ciberlunes 2026»: la acción y su año (Ciberlunes 2026 y 2027 no se mezclan). Si el nombre ya trae el año
    («Navidad 2026»), no se repite. Una tarjeta sin acción: «Sin acción - <título> <año>». Una acción de otro mundo
    que Tienda Inglesa lleva el mundo: «Navidad 2026 (Redexpres)». Pura."""
    base = (accion or "").strip() or f"{sin_accion.NOMBRE} - {(titulo or 'Tarjeta').strip()}"
    nombre = base if re.search(rf"(?<!\d){anio}(?!\d)", base) else f"{base} {anio}"
    if mundo and mundo != "tienda_inglesa":
        nombre += f" ({MUNDOS.get(mundo, mundo)})"
    return almacen.nombre_seguro(nombre)[:150].rstrip(" .") or f"Acción {anio}"


def clave_de_carpeta(barra_id: str, tarea_id: str) -> str:
    """La de la acción; la de una tarjeta sin acción es suya (la acción de sistema junta todas). Pura."""
    return f"tarea:{tarea_id}" if sin_accion.es_sin_accion(barra_id) else barra_id


def nombre_en_el_drive(nombre: str | None) -> str:
    """El nombre del archivo, sin la carpeta de adentro del ZIP y sin lo que el Drive no acepta. Pura."""
    return almacen.nombre_seguro((nombre or "").replace("\\", "/").rsplit("/", 1)[-1])


def _partir(nombre: str) -> tuple[str, str]:
    punto = nombre.rfind(".")
    if 0 < punto and len(nombre) - punto <= 8:
        return nombre[:punto], nombre[punto:]
    return nombre, ""


def nombre_libre(nombre: str, ocupados: Iterable[str]) -> str:
    """El nombre, o con « (2)», « (3)»… antes de la extensión si ya está (sin mirar mayúsculas). Pura."""
    usados = {o.casefold() for o in ocupados}
    if nombre.casefold() not in usados:
        return nombre
    raiz, ext = _partir(nombre)
    n = 2
    while f"{raiz} ({n}){ext}".casefold() in usados:
        n += 1
    return f"{raiz} ({n}){ext}"


def nombre_de_anterior(nombre: str, aprobada: date) -> str:
    """«BANNER-HEADER-WEB_Ciberlunes_2026-11 (aprobada el 20-11-2026).jpg». Pura."""
    raiz, ext = _partir(nombre)
    return f"{raiz} (aprobada el {aprobada:%d-%m-%Y}){ext}"


def nombre_de_vista_previa(nombre: str) -> str:
    """«…_2026-11 (vista previa).jpg»: la de 1600 px, que no es el original (solo el script de lo de antes). Pura."""
    raiz, _ = _partir(nombre)
    return f"{raiz} (vista previa).jpg"


def espera(intentos: int) -> timedelta:
    """Cuánto esperar antes del próximo intento: 5, 10, 20… minutos, hasta 6 horas. Pura."""
    return timedelta(minutes=min(ESPERA_TOPE_MIN, ESPERA_PRIMERA_MIN * 2 ** max(0, intentos - 1)))


def a_archivar(conjunto: Sequence[tuple[str, str]], veredicto_de: Mapping[str, str] | None,
               resultado: str) -> list[str]:
    """Qué archivos de verdad pasan al Drive con una decisión, en su orden y sin repetir. `conjunto`: (archivo del
    envío, el archivo de verdad: él mismo o, si es arrastrado, el que se subió). `veredicto_de`: el veredicto de
    cada archivo (0142), o None si se decidió de la forma de antes. `resultado`: cómo quedó el envío.

    - Si el envío no quedó decidido (pasa al siguiente aprobador de la cadena), nada.
    - Imagen por imagen: lo «Aprobada» (lo arrastrado ya estaba: no se guarda dos veces).
    - De la forma de antes: todo, si se aprobó. Pura."""
    if resultado not in DECIDIDOS:
        return []
    if veredicto_de is None:
        elegidos = [original for _, original in conjunto] if resultado == "aprobada" else []
    else:
        elegidos = [original for archivo, original in conjunto if veredicto_de.get(archivo) == por_imagen.APROBADA]
    return list(dict.fromkeys(elegidos))


def antepasados(archivo_id: str, anterior_de: Mapping[str, str | None]) -> list[str]:
    """Los archivos que este reemplaza, del más cercano al primero (la historia de la pieza, 0142). Pura."""
    salida: list[str] = []
    actual = anterior_de.get(archivo_id)
    while actual is not None and actual not in salida and actual != archivo_id and len(salida) < 1000:
        salida.append(actual)
        actual = anterior_de.get(actual)
    return salida


class Archivado(NamedTuple):
    """Uno que ya está en la carpeta de la acción."""
    fila_id: int
    archivo_id: str
    tarea_id: str
    subcarpeta: str
    nombre: str              # en el Drive
    nombre_base: str         # el de la nomenclatura (sin « (2)»)
    drive_id: str
    aprobado: date


def pasan_a_anteriores(archivo_id: str, nombre_base: str, tarea_id: str, archivados: Sequence[Archivado],
                       anterior_de: Mapping[str, str | None]) -> list[Archivado]:
    """Lo que deja de valer cuando se guarda este archivo: lo que reemplaza (su historia) y, en la misma tarjeta,
    lo que tiene el mismo nombre (la misma pieza en otra fase u otro envío). Lo de otra tarjeta nunca. Pura."""
    previos = set(antepasados(archivo_id, anterior_de))
    base = nombre_base.casefold()
    return [a for a in archivados if a.archivo_id != archivo_id and a.tarea_id == tarea_id
            and (a.archivo_id in previos or a.nombre_base.casefold() == base)]


def nombre_para_guardar(nombre_base: str, sub: str, archivados: Sequence[Archivado],
                        se_van: Iterable[Archivado]) -> str:
    """El nombre en la subcarpeta: el de la nomenclatura, con « (2)» si otra tarjeta ya tiene uno igual. Pura."""
    fuera = {a.fila_id for a in se_van}
    return nombre_libre(nombre_base, [a.nombre for a in archivados if a.subcarpeta == sub and a.fila_id not in fuera])


def tipo_de(nombre: str, tipo_mime: str | None) -> str:
    return tipo_mime or mimetypes.guess_type(nombre)[0] or "application/octet-stream"


# --------------------------------------------------------------------------- el Drive

class DriveDeAprobados:
    """Lo que se le pide al Drive para guardar lo aprobado (el de verdad y el de mentira de las pruebas)."""

    def carpeta(self, nombre: str, padre: str = "root") -> str:  # la busca o la crea
        raise NotImplementedError

    def compartir(self, id_: str) -> None:  # cualquiera con el link puede ver
        raise NotImplementedError

    def copiar(self, origen: str, nombre: str, padre: str) -> str:
        raise NotImplementedError

    def subir(self, ruta: Path, nombre: str, padre: str, tipo: str) -> str:
        raise NotImplementedError

    def mover(self, id_: str, padre: str, nombre: str) -> None:
        raise NotImplementedError

    def olvidar_carpetas(self) -> None:
        pass


def _no_esta(exc: BaseException) -> bool:
    return getattr(exc, "estado", None) == 404


class EnDriveAprobados(DriveDeAprobados):
    """El Drive del Escuadrón (drive_escuadron.Drive), un cliente por hilo. Las carpetas se buscan una vez por
    proceso y quedan anotadas (si alguien borra una a mano, un 404 hace olvidarlas y se vuelven a buscar)."""

    def __init__(self, conectar=None):
        self._conectar = conectar or (lambda: almacen.drive_modulo().Drive.conectar())
        self._hilo = threading.local()
        self._carpetas: dict[tuple[str, str], str] = {}
        self._lock = threading.Lock()

    def drive(self):
        d = getattr(self._hilo, "drive", None)
        if d is None:
            d = self._hilo.drive = self._conectar()
        return d

    def carpeta(self, nombre: str, padre: str = "root") -> str:
        k = (padre, nombre)
        with self._lock:
            if k not in self._carpetas:
                self._carpetas[k], _ = self.drive().carpeta(nombre, padre)
            return self._carpetas[k]

    def olvidar_carpetas(self) -> None:
        with self._lock:
            self._carpetas.clear()

    def compartir(self, id_: str) -> None:
        self.drive().compartir_con_link(id_)

    def copiar(self, origen: str, nombre: str, padre: str) -> str:
        # appProperties: la copia no es del almacén (sin `clave`, y otro `origen`): el barrido de huérfanos no la ve.
        r = self.drive().api("POST", f"files/{origen}/copy", params={"fields": "id"}, json={
            "name": nombre, "parents": [padre], "appProperties": {"origen": ORIGEN_EN_EL_DRIVE, "clave": None}})
        return r.json()["id"]

    def subir(self, ruta: Path, nombre: str, padre: str, tipo: str) -> str:
        d = self.drive()
        propiedades = {"origen": ORIGEN_EN_EL_DRIVE}
        if ruta.stat().st_size <= almacen.UN_PEDIDO_HASTA:
            return d.crear_archivo(nombre, padre, ruta.read_bytes(), tipo, propiedades=propiedades)
        id_ = d.subir(ruta, padre, nombre, tipo=tipo)["id"]
        d.api("PATCH", f"files/{id_}", params={"fields": "id"}, json={"appProperties": propiedades})
        return id_

    def mover(self, id_: str, padre: str, nombre: str) -> None:
        d = self.drive()
        antes = d.api("GET", f"files/{id_}", params={"fields": "parents"}).json().get("parents") or []
        params = {"addParents": padre, "fields": "id"}
        quitar = [p for p in antes if p != padre]
        if quitar:
            params["removeParents"] = ",".join(quitar)
        d.api("PATCH", f"files/{id_}", params=params, json={"name": nombre})


class NoEsta(Exception):
    """Lo que tira el Drive de mentira cuando algo no está (como un 404 del de verdad)."""
    estado = 404


class AprobadosEnMemoria(DriveDeAprobados):
    """El Drive de mentira: carpetas, archivos y permisos en diccionarios. `falla`: el error del próximo pedido;
    `fallar_en`: el nombre del pedido que falla (una vez)."""

    def __init__(self):
        self.carpetas: dict[str, dict] = {}
        self.archivos: dict[str, dict] = {}
        self.compartidas: set[str] = set()
        self.pedidos: list[str] = []
        self.falla: Exception | None = None
        self.fallar_en: str | None = None
        self._n = 0
        self._lock = threading.Lock()

    def _pedido(self, que: str) -> None:
        self.pedidos.append(que)
        if self.falla is not None and (self.fallar_en is None or self.fallar_en == que):
            falla, self.falla, self.fallar_en = self.falla, None, None
            raise falla

    def _nuevo(self, prefijo: str) -> str:
        with self._lock:
            self._n += 1
            return f"{prefijo}{self._n}"

    def carpeta(self, nombre: str, padre: str = "root") -> str:
        self._pedido("carpeta")
        if padre != "root" and padre not in self.carpetas:
            raise NoEsta(padre)
        hay = next((i for i, c in self.carpetas.items() if c["nombre"] == nombre and c["padre"] == padre), None)
        if hay:
            return hay
        id_ = self._nuevo("c")
        self.carpetas[id_] = {"nombre": nombre, "padre": padre}
        return id_

    def compartir(self, id_: str) -> None:
        self._pedido("compartir")
        self.compartidas.add(id_)

    def copiar(self, origen: str, nombre: str, padre: str) -> str:
        self._pedido("copiar")
        if padre not in self.carpetas:
            raise NoEsta(padre)
        id_ = self._nuevo("a")
        self.archivos[id_] = {"nombre": nombre, "padre": padre, "copia_de": origen, "datos": None, "tipo": None}
        return id_

    def subir(self, ruta: Path, nombre: str, padre: str, tipo: str) -> str:
        self._pedido("subir")
        if padre not in self.carpetas:
            raise NoEsta(padre)
        id_ = self._nuevo("a")
        self.archivos[id_] = {"nombre": nombre, "padre": padre, "copia_de": None, "datos": Path(ruta).read_bytes(),
                              "tipo": tipo}
        return id_

    def mover(self, id_: str, padre: str, nombre: str) -> None:
        self._pedido("mover")
        if id_ not in self.archivos:
            raise NoEsta(id_)
        self.archivos[id_].update(padre=padre, nombre=nombre)

    def ruta(self, id_: str) -> str:
        """«Materiales aprobados/Ciberlunes 2026/Banners/X.jpg» (de un archivo o una carpeta)."""
        partes = []
        actual = self.archivos[id_]["padre"] if id_ in self.archivos else id_
        if id_ in self.archivos:
            partes.append(self.archivos[id_]["nombre"])
        while actual in self.carpetas:
            partes.append(self.carpetas[actual]["nombre"])
            actual = self.carpetas[actual]["padre"]
        return "/".join(reversed(partes))

    def rutas(self) -> list[str]:
        return sorted(self.ruta(i) for i in self.archivos)


_drive: DriveDeAprobados | None = None
_forzado = False
_lock = threading.Lock()


def drive_de_aprobados() -> DriveDeAprobados | None:
    """El Drive del proceso, o None si no hay permiso del Drive (una PC, las pruebas) o las subidas están
    apagadas (ARCHIVOS_EN_DRIVE=0): lo anotado espera."""
    global _drive
    if _forzado:
        return _drive
    if not almacen.subidas_encendidas():
        return None
    if _drive is None:
        with _lock:
            if _drive is None:
                try:
                    hay = almacen.drive_modulo().hay_drive()
                except Exception:  # noqa: BLE001
                    hay = False
                if hay:
                    _drive = EnDriveAprobados()
    return _drive


def usar(drive: DriveDeAprobados | None) -> DriveDeAprobados | None:
    """Para las pruebas y los scripts: pone un Drive (None: sin Drive)."""
    global _drive, _forzado
    _drive, _forzado = drive, True
    return drive


def olvidar() -> None:
    global _drive, _forzado
    _drive, _forzado = None, False


def preparar_para_un_script() -> DriveDeAprobados | None:
    """Para la consola de Render o una PC: el permiso de las variables de entorno o el del archivo de
    autorizar_drive.py."""
    de = almacen.drive_modulo()
    if de.credenciales(de.CREDENCIALES) is None:
        return drive_de_aprobados()
    return usar(EnDriveAprobados(conectar=lambda: de.Drive.conectar(archivo=de.CREDENCIALES)))


# --------------------------------------------------------------------------- anotar (en la decisión)

async def conjunto_con_originales(db: AsyncSession, tarea_id: str, version_id: str) -> tuple[
        list[tuple[str, str]], dict[str, str], dict[str, str | None]]:
    """Los archivos del envío con su archivo de verdad, de qué envío es cada uno y la historia de la tarjeta
    ({archivo: anterior}). Los archivos de una tarjeta son pocos: se leen todos."""
    filas = (await db.execute(
        select(CalendarioVersionArchivo.id, CalendarioVersionArchivo.version_id, CalendarioVersionArchivo.anterior_id,
               CalendarioVersionArchivo.arrastrado)
        .where(CalendarioVersionArchivo.tarea_id == tarea_id)
        .order_by(CalendarioVersionArchivo.version_id, CalendarioVersionArchivo.orden)
    )).all()
    anterior_de = {i: ant for i, _, ant, _ in filas}
    arrastrado = {i: bool(x) for i, _, _, x in filas}
    version_de = {i: v for i, v, _, _ in filas}
    conjunto = [(i, por_imagen.origen(i, anterior_de, arrastrado)) for i, v, _, _ in filas if v == version_id]
    return conjunto, version_de, anterior_de


class SinAnotar(NamedTuple):
    """Un archivo aprobado que todavía no tiene su fila en calendario_aprobados_drive."""
    archivo_id: str
    tarea_id: str
    version_id: str


async def _insertar(db: AsyncSession, filas: Sequence[SinAnotar], clave_de: Mapping[str, str],
                    usuario_id: int | None, estado: str = PENDIENTE, error: str | None = None,
                    de_vista_previa: bool = False) -> int:
    """Las filas, sin tocar las que ya estaban (una por archivo). No hace commit. Devuelve cuántas anotó."""
    if not filas:
        return 0
    r = await db.execute(insert(CalendarioAprobadoDrive).values([
        {"archivo_id": f.archivo_id, "tarea_id": f.tarea_id, "version_id": f.version_id,
         "carpeta_clave": clave_de[f.tarea_id], "estado": estado, "error": error, "de_vista_previa": de_vista_previa,
         "aprobado_por_id": usuario_id}
        for f in filas
    ]).on_conflict_do_nothing(index_elements=["archivo_id"]))
    return max(0, r.rowcount or 0)


async def anotar(db: AsyncSession, *, tarea: CalendarioTarea, barra: CalendarioBarra, version_id: str,
                 resultado: str, veredicto_de: Mapping[str, str] | None, usuario_id: int | None) -> int:
    """Lo que esta decisión deja aprobado, anotado para pasar al Drive (estado «pendiente»), en la misma
    transacción que la decisión. No hace commit. Lo que ya estaba anotado no se toca. Devuelve cuántos anotó."""
    if resultado not in DECIDIDOS:
        return 0
    conjunto, version_de, _ = await conjunto_con_originales(db, tarea.id, version_id)
    ids = a_archivar(conjunto, veredicto_de, resultado)
    return await _insertar(db, [SinAnotar(i, tarea.id, version_de.get(i, version_id)) for i in ids],
                           {tarea.id: clave_de_carpeta(barra.id, tarea.id)}, usuario_id)


async def lo_aprobado_sin_anotar(db: AsyncSession, tarea_ids: Sequence[str] | None = None) -> list[SinAnotar]:
    """Lo aprobado que todavía no tiene su fila (de esas tarjetas, o de todas): imagen por imagen, lo que quedó
    «Aprobada» en su último veredicto de un envío decidido; de la forma de antes, todo lo de un envío aprobado. Lo
    arrastrado, por su archivo de verdad. Lo usan Finalizado a mano y el script de lo de antes."""
    consulta = select(CalendarioVersion.id, CalendarioVersion.tarea_id, CalendarioVersion.estado).where(
        CalendarioVersion.estado.in_(DECIDIDOS))
    if tarea_ids is not None:
        consulta = consulta.where(CalendarioVersion.tarea_id.in_(list(tarea_ids)))
    versiones = (await db.execute(consulta.order_by(CalendarioVersion.tarea_id, CalendarioVersion.created_at,
                                                     CalendarioVersion.id))).all()
    if not versiones:
        return []
    tareas = sorted({t for _, t, _ in versiones})
    archivos = (await db.execute(
        select(CalendarioVersionArchivo.id, CalendarioVersionArchivo.version_id, CalendarioVersionArchivo.anterior_id,
               CalendarioVersionArchivo.arrastrado)
        .where(CalendarioVersionArchivo.tarea_id.in_(tareas))
        .order_by(CalendarioVersionArchivo.version_id, CalendarioVersionArchivo.orden)
    )).all()
    anterior_de = {i: a for i, _, a, _ in archivos}
    arrastrado = {i: bool(x) for i, _, _, x in archivos}
    version_de = {i: v for i, v, _, _ in archivos}
    del_envio: dict[str, list[str]] = {}
    for i, v, _, _ in archivos:
        del_envio.setdefault(v, []).append(i)
    veredictos: dict[str, dict[str, str]] = {}
    for archivo, veredicto, version in (await db.execute(
        select(CalendarioVeredicto.archivo_id, CalendarioVeredicto.veredicto, CalendarioVeredicto.version_id)
        .where(CalendarioVeredicto.version_id.in_([v for v, _, _ in versiones])).order_by(CalendarioVeredicto.id)
    )).all():
        veredictos.setdefault(version, {})[archivo] = veredicto
    ya = set((await db.execute(
        select(CalendarioAprobadoDrive.archivo_id).where(CalendarioAprobadoDrive.tarea_id.in_(tareas))
    )).scalars())
    salida: list[SinAnotar] = []
    for version_id, tarea_id, estado in versiones:
        conjunto = [(i, por_imagen.origen(i, anterior_de, arrastrado)) for i in del_envio.get(version_id, [])]
        for i in a_archivar(conjunto, veredictos.get(version_id), estado):
            if i not in ya:
                ya.add(i)
                salida.append(SinAnotar(i, tarea_id, version_de.get(i, version_id)))
    return salida


async def anotar_lo_aprobado(db: AsyncSession, *, tarea: CalendarioTarea, barra: CalendarioBarra,
                             usuario_id: int | None, con_lo_que_espera: bool = True) -> int:
    """Finalizado a mano (Ivan, 01/01/2027: llevar la tarjeta a Finalizado sin decidir también guarda lo aprobado).
    Lo aprobado de la tarjeta que todavía no estaba anotado y, con `con_lo_que_espera`, lo que esperaba revisión: la
    tarjeta se da por aprobada. Lo que volvió con cambios, no. No hace commit. Devuelve cuántos anotó."""
    filas = await lo_aprobado_sin_anotar(db, [tarea.id])
    if con_lo_que_espera:
        tomados = {f.archivo_id for f in filas}
        for (version_id,) in (await db.execute(
            select(CalendarioVersion.id).where(CalendarioVersion.tarea_id == tarea.id,
                                               CalendarioVersion.estado == "revision")
        )).all():
            conjunto, version_de, _ = await conjunto_con_originales(db, tarea.id, version_id)
            for i in a_archivar(conjunto, None, "aprobada"):
                if i not in tomados:
                    tomados.add(i)
                    filas.append(SinAnotar(i, tarea.id, version_de.get(i, version_id)))
    return await _insertar(db, filas, {tarea.id: clave_de_carpeta(barra.id, tarea.id)}, usuario_id)


# --------------------------------------------------------------------------- pasarlo al Drive

class Plan(NamedTuple):
    """Lo que hay que hacer en el Drive con un archivo (se arma con la base y se hace sin ella)."""
    nombre_carpeta: str
    carpeta_id: str | None       # la de la acción, si ya se creó
    sub: str
    nombre: str
    copiar_de: str | None        # una suelta en el Drive del almacén: se copia
    ruta: Path | None            # si no, el temporal que se sube
    tipo: str
    ya_copiado: str | None       # una vuelta anterior que copió y no terminó de mover las de antes
    anteriores: tuple[Archivado, ...]


class Hecho(NamedTuple):
    carpeta_id: str
    drive_id: str
    movidos: tuple[tuple[int, str], ...]    # (fila, nombre nuevo) de lo que pasó a «Versiones anteriores»
    falta_mover: str | None                 # el error, si alguna de antes no se pudo mover


def _en_el_drive(drive: DriveDeAprobados, plan: Plan) -> Hecho:
    """Hace el plan (en un hilo: todo es esperar a Google). Si la carpeta de la acción ya no está (la borraron a
    mano), se vuelve a buscar o a crear, una vez."""
    for vuelta in range(2):
        raiz = drive.carpeta(RAIZ)
        carpeta = plan.carpeta_id if vuelta == 0 and plan.carpeta_id else None
        try:
            if carpeta is None:
                carpeta = drive.carpeta(plan.nombre_carpeta, raiz)
                drive.compartir(carpeta)
            sub = drive.carpeta(plan.sub, carpeta)
            drive_id = plan.ya_copiado or (
                drive.copiar(plan.copiar_de, plan.nombre, sub) if plan.copiar_de
                else drive.subir(plan.ruta, plan.nombre, sub, plan.tipo)
            )
            break
        except Exception as exc:
            if vuelta == 0 and _no_esta(exc):
                drive.olvidar_carpetas()
                continue
            raise
    movidos: list[tuple[int, str]] = []
    falta = None
    if plan.anteriores:
        try:
            viejas = drive.carpeta(ANTERIORES, carpeta)
            for a in plan.anteriores:
                nuevo = nombre_de_anterior(a.nombre_base, a.aprobado)
                try:
                    drive.mover(a.drive_id, drive.carpeta(a.subcarpeta, viejas), nuevo)
                except Exception as exc:  # noqa: BLE001
                    if not _no_esta(exc):  # ya no estaba: no hay nada que mover
                        raise
                movidos.append((a.fila_id, nuevo))
        except Exception as exc:  # noqa: BLE001  (lo nuevo ya está: lo de antes se mueve en la próxima vuelta)
            falta = almacen._motivo(exc)
    return Hecho(carpeta, drive_id, tuple(movidos), falta)


def _a_temporal(datos: bytes, sufijo: str = "") -> Path:
    with tempfile.NamedTemporaryFile(prefix="ct-aprobado-", suffix=sufijo, delete=False) as f:
        f.write(datos)
    return Path(f.name)


def sacar_del_zip(datos: bytes, indice: int, tope: int = MAX_BYTES_DE_UNA_ENTRADA) -> Path | None:
    """El archivo que está en el lugar `indice` del índice del ZIP (el mismo que anotó la entrega), a un temporal,
    de a 1 MB. None si no está, es una carpeta, tiene contraseña, pasa del tope o el ZIP no se puede abrir."""
    ruta: Path | None = None
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as zf:
            infos = zf.infolist()
            if not 0 <= indice < len(infos):
                return None
            info = infos[indice]
            if info.is_dir() or info.flag_bits & 0x1 or info.file_size > tope:
                return None
            with zf.open(info) as origen, tempfile.NamedTemporaryFile(prefix="ct-aprobado-", delete=False) as destino:
                ruta = Path(destino.name)
                leido = 0
                while parte := origen.read(1024 * 1024):
                    leido += len(parte)
                    if leido > tope:
                        raise ValueError("pasa del tope")
                    destino.write(parte)
            return ruta
    except (zipfile.BadZipFile, RuntimeError, ValueError, OSError, NotImplementedError, EOFError):
        if ruta is not None:
            ruta.unlink(missing_ok=True)
        return None


class _Datos(NamedTuple):
    """Lo que se leyó de la base para un archivo."""
    fila: CalendarioAprobadoDrive
    archivo: CalendarioVersionArchivo
    nombre_carpeta: str
    carpeta_id: str | None
    sub: str
    nombre: str
    anteriores: tuple[Archivado, ...]
    original: bytes | None       # la columna `original` (referencia o bytes) de una suelta
    zip_valor: bytes | None      # la columna del ZIP (referencia o bytes) de uno del ZIP
    vista_previa: bytes | None


async def _leer(db: AsyncSession, fila_id: int) -> _Datos | None:
    fila = await db.get(CalendarioAprobadoDrive, fila_id)
    if fila is None or fila.estado != PENDIENTE:
        return None
    archivo = (await db.execute(
        select(CalendarioVersionArchivo).options(undefer(CalendarioVersionArchivo.original))
        .where(CalendarioVersionArchivo.id == fila.archivo_id)
    )).scalar_one_or_none()
    tarea = await db.get(CalendarioTarea, fila.tarea_id)
    barra = await db.get(CalendarioBarra, tarea.barra_id) if tarea is not None else None
    if archivo is None or tarea is None or barra is None:
        return None
    carpeta = await db.get(CalendarioCarpetaDrive, fila.carpeta_clave)
    accion = sin_accion.nombre_para_texto(barra)
    anio = barra.desde.year if accion else alcance.hoy_en_uruguay(fila.created_at).year
    nombre_carpeta = carpeta.nombre if carpeta else nombre_de_carpeta(accion, tarea.titulo, anio, barra.mundo)
    nombre_base = nombre_en_el_drive(archivo.nombre)
    if fila.de_vista_previa:
        nombre_base = nombre_de_vista_previa(nombre_base)
    sub = subcarpeta(archivo.nombre, material_de_la_tarjeta(tarea.tipo))
    # Lo que ya está en la carpeta de la acción, con el nombre de la nomenclatura de cada uno.
    archivados = [
        Archivado(f.id, f.archivo_id, f.tarea_id, f.subcarpeta or OTROS, f.nombre or "", nombre_en_el_drive(nombre),
                  f.drive_id or "", alcance.hoy_en_uruguay(f.archivado_at or f.created_at))
        for f, nombre in (await db.execute(
            select(CalendarioAprobadoDrive, CalendarioVersionArchivo.nombre)
            .join(CalendarioVersionArchivo, CalendarioVersionArchivo.id == CalendarioAprobadoDrive.archivo_id)
            .where(CalendarioAprobadoDrive.carpeta_clave == fila.carpeta_clave,
                   CalendarioAprobadoDrive.estado == ARCHIVADO, CalendarioAprobadoDrive.drive_id.isnot(None))
        )).all()
    ]
    anterior_de = {i: a for i, a in (await db.execute(
        select(CalendarioVersionArchivo.id, CalendarioVersionArchivo.anterior_id)
        .where(CalendarioVersionArchivo.tarea_id == tarea.id)
    )).all()}
    se_van = pasan_a_anteriores(archivo.id, nombre_base, tarea.id, archivados, anterior_de)
    nombre = fila.nombre if fila.drive_id and fila.nombre else nombre_para_guardar(nombre_base, sub, archivados, se_van)
    zip_valor = vista = None
    if fila.de_vista_previa:
        vista = (await db.execute(
            select(CalendarioVersionImagen.datos).where(CalendarioVersionImagen.archivo_id == archivo.id)
            .order_by(CalendarioVersionImagen.orden).limit(1)
        )).scalar_one_or_none()
    elif archivo.origen == "zip":
        zip_valor = (await db.execute(
            select(CalendarioVersionZip.datos).where(CalendarioVersionZip.version_id == archivo.version_id)
        )).scalar_one_or_none()
    return _Datos(fila, archivo, nombre_carpeta, carpeta.drive_id if carpeta else None, sub, nombre, tuple(se_van),
                  archivo.original, zip_valor, vista)


async def _fuente(d: _Datos) -> tuple[str | None, Path | None, str | None]:
    """(id en el Drive para copiar, temporal para subir, por qué no hay original). ArchivoNoDisponible si el ZIP
    está en el Drive y no contestó (se reintenta)."""
    if d.vista_previa:
        return None, await asyncio.to_thread(_a_temporal, bytes(d.vista_previa), ".jpg"), None
    if d.archivo.origen == "suelta":
        ref = almacen.referencia_de(d.original)
        if ref is not None:
            return ref.id, None, None
        if d.original:
            return None, await asyncio.to_thread(_a_temporal, bytes(d.original)), None
        return None, None, SIN_EL_ORIGINAL
    if d.archivo.indice_zip is None or not d.zip_valor:
        return None, None, SIN_EL_ORIGINAL
    try:
        datos = await almacen.leer(d.zip_valor)
    except almacen.ArchivoNoDisponible as exc:
        if str(exc) == almacen.YA_NO_ESTA:
            return None, None, almacen.YA_NO_ESTA
        raise
    ruta = await asyncio.to_thread(sacar_del_zip, datos, d.archivo.indice_zip)
    return (None, ruta, None) if ruta is not None else (None, None, ZIP_ILEGIBLE)


def _sesiones():
    # Se mira acá (y no al importar) para que las pruebas pongan la suya.
    return AsyncSessionLocal


async def _archivar_una(fila_id: int, sesiones, drive: DriveDeAprobados, ahora: datetime) -> str | None:
    async with sesiones() as db:
        d = await _leer(db, fila_id)
    if d is None:
        return None
    ruta: Path | None = None
    try:
        try:
            copiar_de, ruta, sin = (None, None, None) if d.fila.drive_id else await _fuente(d)
            if sin is not None:
                async with sesiones() as db:
                    fila = await db.get(CalendarioAprobadoDrive, fila_id)
                    fila.estado, fila.error, fila.proximo_intento_at = SIN_ORIGINAL, sin, None
                    await db.commit()
                return SIN_ORIGINAL
            plan = Plan(d.nombre_carpeta, d.carpeta_id, d.sub, d.nombre, copiar_de, ruta,
                        tipo_de(d.nombre, d.archivo.tipo_mime), d.fila.drive_id, d.anteriores)
            hecho = await almacen.en_hilo(_en_el_drive, drive, plan)
        except Exception as exc:  # noqa: BLE001  (queda pendiente y se reintenta)
            motivo = almacen._motivo(exc)
            logger.warning("aprobados: %s no pasó al Drive (%s); se reintenta", d.nombre, motivo)
            async with sesiones() as db:
                fila = await db.get(CalendarioAprobadoDrive, fila_id)
                fila.intentos += 1
                fila.error = motivo
                fila.estado = FALLIDO if fila.intentos >= MAX_INTENTOS else PENDIENTE
                fila.proximo_intento_at = ahora + espera(fila.intentos)
                await db.commit()
                return fila.estado
    finally:
        if ruta is not None:
            ruta.unlink(missing_ok=True)

    link = almacen.drive_modulo().link_carpeta(hecho.carpeta_id)
    async with sesiones() as db:
        clave = d.fila.carpeta_clave
        carpeta = await db.get(CalendarioCarpetaDrive, clave)
        if carpeta is None:
            tarea = await db.get(CalendarioTarea, d.fila.tarea_id)
            await db.execute(insert(CalendarioCarpetaDrive).values(
                clave=clave, barra_id=None if clave.startswith("tarea:") else tarea.barra_id,
                nombre=d.nombre_carpeta, drive_id=hecho.carpeta_id, link=link,
            ).on_conflict_do_update(index_elements=["clave"], set_={"drive_id": hecho.carpeta_id, "link": link}))
        elif carpeta.drive_id != hecho.carpeta_id:
            carpeta.drive_id, carpeta.link = hecho.carpeta_id, link
        fila = await db.get(CalendarioAprobadoDrive, fila_id)
        fila.drive_id, fila.nombre, fila.subcarpeta = hecho.drive_id, d.nombre, d.sub
        if hecho.falta_mover:
            fila.intentos += 1
            fila.error = f"Se guardó; faltó pasar lo de antes a «{ANTERIORES}» ({hecho.falta_mover})"
            fila.estado = FALLIDO if fila.intentos >= MAX_INTENTOS else PENDIENTE
            fila.proximo_intento_at = ahora + espera(fila.intentos)
        else:
            fila.estado, fila.error, fila.proximo_intento_at, fila.archivado_at = ARCHIVADO, None, None, ahora
        nombre_de = dict(hecho.movidos)
        for a in d.anteriores:
            if a.fila_id in nombre_de:
                vieja = await db.get(CalendarioAprobadoDrive, a.fila_id)
                if vieja is not None:
                    vieja.estado, vieja.movido_at = ANTERIOR, ahora
                    vieja.subcarpeta, vieja.nombre = f"{ANTERIORES}/{a.subcarpeta}", nombre_de[a.fila_id]
        await db.commit()
        return fila.estado


_turno = asyncio.Lock()


async def archivar_pendientes(tarea_id: str | None = None, *, sesiones=None, drive: DriveDeAprobados | None = None,
                              ahora: datetime | None = None) -> dict:
    """Pasa al Drive lo anotado que espera (de una tarjeta, o todo lo que ya puede reintentarse). De a un archivo
    por vez en todo el proceso (_turno): dos aprobaciones seguidas no crean la carpeta dos veces. Sin Drive no hace
    nada: lo anotado espera. Devuelve cuántos quedaron en cada estado."""
    drive = drive or drive_de_aprobados()
    if drive is None:
        return {"sinDrive": True}
    sesiones = sesiones or _sesiones()
    ahora = ahora or datetime.now(timezone.utc)
    cuenta: Counter = Counter()
    async with _turno:
        async with sesiones() as db:
            consulta = select(CalendarioAprobadoDrive.id).where(
                CalendarioAprobadoDrive.estado == PENDIENTE,
                or_(CalendarioAprobadoDrive.proximo_intento_at.is_(None),
                    CalendarioAprobadoDrive.proximo_intento_at <= ahora),
            )
            if tarea_id is not None:
                consulta = consulta.where(CalendarioAprobadoDrive.tarea_id == tarea_id)
            ids = list((await db.execute(consulta.order_by(CalendarioAprobadoDrive.id).limit(POR_VUELTA))).scalars())
        for fila_id in ids:
            estado = await _archivar_una(fila_id, sesiones, drive, ahora)
            if estado:
                cuenta[estado] += 1
    return dict(cuenta)


async def archivar_en_segundo_plano(tarea_id: str) -> None:
    """Lo que la ruta deja corriendo después de contestar una decisión. Nunca levanta: lo que no pase, lo
    reintenta la vuelta de cada CADA_MIN minutos."""
    try:
        await archivar_pendientes(tarea_id)
    except Exception as exc:  # noqa: BLE001
        logger.error("aprobados: falló la pasada de la tarjeta %s -- %s", tarea_id, almacen._motivo(exc))


async def run_aprobados_al_drive_loop() -> None:
    """La vuelta: a los 2 minutos de arrancar y cada CADA_MIN minutos, lo pendiente que ya se puede reintentar
    (lo que falló, lo que quedó de un reinicio en medio de una pasada)."""
    await asyncio.sleep(120)
    while True:
        try:
            if drive_de_aprobados() is not None:
                hecho = await archivar_pendientes()
                if hecho:
                    logger.info("aprobados: vuelta al Drive %s", hecho)
        except Exception as exc:  # noqa: BLE001
            logger.error("aprobados: falló la vuelta -- %s", almacen._motivo(exc), exc_info=True)
        await asyncio.sleep(CADA_MIN * 60)


# --------------------------------------------------------------------------- lo que ve la pantalla

def resumen_de(filas: Iterable[tuple[str, str | None]]) -> dict:
    """{archivados, pendientes, fallidos, sinOriginal: [nombres]} de (estado, nombre del archivo). Pura."""
    filas = list(filas)
    contar = Counter(e for e, _ in filas)
    return {
        "archivados": contar[ARCHIVADO], "pendientes": contar[PENDIENTE], "fallidos": contar[FALLIDO],
        "sinOriginal": [nombre_en_el_drive(n) for e, n in filas if e == SIN_ORIGINAL][:50],
    }


async def estado_de_la_carpeta(db: AsyncSession, clave: str, tarea_id: str | None = None) -> dict:
    """Lo que muestra el botón: el link de la carpeta (si ya hay algo guardado), cuántos están y cuántos esperan,
    de la acción entera y, con `tarea_id`, de esa tarjeta."""
    carpeta = await db.get(CalendarioCarpetaDrive, clave)
    filas = (await db.execute(
        select(CalendarioAprobadoDrive.estado, CalendarioAprobadoDrive.tarea_id, CalendarioVersionArchivo.nombre)
        .join(CalendarioVersionArchivo, CalendarioVersionArchivo.id == CalendarioAprobadoDrive.archivo_id)
        .where(CalendarioAprobadoDrive.carpeta_clave == clave)
        .order_by(CalendarioAprobadoDrive.id)
    )).all()
    salida = {"link": carpeta.link if carpeta else None, "carpeta": carpeta.nombre if carpeta else None,
              **resumen_de((e, n) for e, _, n in filas)}
    if tarea_id is not None:
        salida["tarea"] = resumen_de((e, n) for e, t, n in filas if t == tarea_id)
    return salida
