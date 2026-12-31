"""Los archivos de Packaging (0132, 29/12/2026): qué se acepta, dónde se guardan y quién ve qué.

Pedido de quien coordina Packaging (reenviado por Ivan): adjuntar archivos al troquel y a la información legal del
pedido («NO LO PONGAS OBLIGATORIO»), y que cada área le mande sus archivos y comentarios por la ficha del pedido,
«pero que solo vean lo que yo apruebo».

Se apoya en el sistema de adjuntos de las tareas (app/services/adjuntos.py): el mismo nombre limpio, la misma idea de
mirar la extensión Y lo que hay adentro (un .exe renombrado a .pdf no pasa) y el mismo freno «no se guarda y se
avisa, no se borra nada». Cambian dos cosas, por lo que pesa un archivo de packaging (un .ai o un .psd pasan
fácil los 10 MB de las tareas):

- **Dónde:** en el Storage de Supabase (S3), bucket privado «packaging-archivos», con la misma clave que ya usan los
  precios y las campañas (PRECIOS_S3_*). Nunca en la base, que es de 500 MB para todo. El Storage también es del
  plan gratis: 1 GB entre todo lo que guarda la plataforma ahí (precios, campañas, capturas). Por eso tiene su tope
  propio, PACKAGING_ARCHIVOS_TOPE_MB (app/core/config.py).
- **Cómo se baja:** con un link firmado que dura ENLACE_SEGUNDOS, que pide la pantalla con la sesión
  (GET /packaging/archivos/{id}/enlace). El bucket no es público.
- **Desde el 31/12/2026** (Ivan: «Supabase va a desaparecer»), si el servidor tiene el permiso del Drive del
  Escuadrón, van al Drive («Core Tienda/Packaging/», privado: AlmacenEnDrive) y el link firmado es de la API
  (GET /packaging/descarga, firmar_bajada), que los baja del Drive. Lo de antes que todavía no se copió sale del
  Storage como siempre.

Qué se acepta: PDF, Illustrator (AI), EPS, Photoshop (PSD), InDesign (INDD), imágenes (JPG, PNG, TIFF, WEBP, GIF),
Word, Excel y comprimidos (ZIP, RAR, 7Z), hasta MAX_BYTES por archivo y MAX_POR_SUBIDA por vez.

Desde el 30/12/2026 guarda también los manuales de marca (Ivan: «en Descargas está el manual de marca premium:
sumalo»): uno por tipo, en «manuales/<tipo>/…» del mismo bucket privado; ver la sección «los manuales de marca».

Lo puro (`validar`, `validar_manual`, `es_tienda_inglesa`, `etapa_inicial`, `ve_la_entrega`,
`puede_adjuntar_al_pedido`, `clave_de`, `clave_del_manual`, `manuales_de`) se prueba sin base ni red
(tests/test_packaging.py); las rutas, en app/api/routes/packaging.py.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import itertools
import json
import logging
import os
import re
import secrets
import time
import unicodedata
import zipfile
from typing import BinaryIO

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.packaging import PackagingArchivo
from app.services import adjuntos, packaging_comentarios
from app.services.espacio import entra

logger = logging.getLogger(__name__)

MB = 1024 * 1024
# Un .ai o un .psd de un envase pesan entre 5 y 20 MB; más que esto, va como enlace.
MAX_BYTES = 25 * MB
MAX_POR_SUBIDA = 10
BUCKET = "packaging-archivos"
# Lo que dura el link firmado para bajar un archivo: alcanza para que el navegador empiece la descarga.
ENLACE_SEGUNDOS = 10 * 60
# Lo que se mira del principio de cada archivo para saber qué es.
CABEZA = 64 * 1024

CAMPOS_DEL_PEDIDO = ("troquel", "legales")

_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # .xls y .doc (los de antes de 2007)
_INDD = bytes.fromhex("0606edf5d81d46e5bd31efe7fe74b71d")


def _zip_con(archivo: BinaryIO, carpeta: str | None) -> bool:
    """Si es un ZIP de verdad y, con `carpeta`, si trae algo adentro de ella (un .xlsx es un ZIP con xl/). Como
    adjuntos._zip_con, pero sobre el archivo (lee solo el índice, al final): sin cargarlo entero en memoria."""
    try:
        archivo.seek(0)
        with zipfile.ZipFile(archivo) as z:
            nombres = z.namelist()
    except Exception:  # noqa: BLE001 — cualquier cosa que no se pueda abrir no es un ZIP
        return False
    finally:
        archivo.seek(0)
    return carpeta is None or any(n.startswith(carpeta) for n in nombres)


def _pdf(c: bytes) -> bool:
    return b"%PDF-" in c[:1024]


def _postscript(c: bytes) -> bool:
    return c.startswith(b"%!PS-Adobe") or c[:4] == b"\xc5\xd0\xd3\xc6"  # EPS de texto o con vista previa (DOS)


def _jpg(c: bytes) -> bool:
    return c[:3] == b"\xff\xd8\xff"


# extensión → (tipo, cómo se dice, si lo que tiene adentro es eso: (cabeza, archivo) -> bool)
TIPOS: dict[str, tuple[str, str, object]] = {
    "pdf": ("application/pdf", "un PDF", lambda c, a: _pdf(c)),
    # Un .ai de Illustrator es un PDF por dentro (o, los muy viejos, PostScript).
    "ai": ("application/postscript", "un archivo de Illustrator", lambda c, a: _pdf(c) or _postscript(c)),
    "eps": ("application/postscript", "un EPS", lambda c, a: _postscript(c)),
    "psd": ("image/vnd.adobe.photoshop", "un archivo de Photoshop", lambda c, a: c[:4] == b"8BPS"),
    "psb": ("image/vnd.adobe.photoshop", "un archivo de Photoshop", lambda c, a: c[:4] == b"8BPS"),
    "indd": ("application/x-indesign", "un archivo de InDesign", lambda c, a: c[:16] == _INDD),
    "jpg": ("image/jpeg", "una imagen JPG", lambda c, a: _jpg(c)),
    "jpeg": ("image/jpeg", "una imagen JPG", lambda c, a: _jpg(c)),
    "png": ("image/png", "una imagen PNG", lambda c, a: c[:8] == b"\x89PNG\r\n\x1a\n"),
    "tif": ("image/tiff", "una imagen TIFF", lambda c, a: c[:4] in (b"II*\x00", b"MM\x00*")),
    "tiff": ("image/tiff", "una imagen TIFF", lambda c, a: c[:4] in (b"II*\x00", b"MM\x00*")),
    "webp": ("image/webp", "una imagen WEBP", lambda c, a: c[:4] == b"RIFF" and c[8:12] == b"WEBP"),
    "gif": ("image/gif", "una imagen GIF", lambda c, a: c[:6] in (b"GIF87a", b"GIF89a")),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "un Word",
             lambda c, a: _zip_con(a, "word/")),
    "doc": ("application/msword", "un Word", lambda c, a: c[:8] == _OLE),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "un Excel",
             lambda c, a: _zip_con(a, "xl/")),
    "xls": ("application/vnd.ms-excel", "un Excel", lambda c, a: c[:8] == _OLE),
    "zip": ("application/zip", "un ZIP", lambda c, a: _zip_con(a, None)),
    "rar": ("application/vnd.rar", "un RAR", lambda c, a: c[:7] == b"Rar!\x1a\x07\x00" or c[:8] == b"Rar!\x1a\x07\x01\x00"),
    "7z": ("application/x-7z-compressed", "un 7Z", lambda c, a: c[:6] == b"7z\xbc\xaf\x27\x1c"),
}

QUE_SE_PUEDE = ("PDF, Illustrator (AI), EPS, Photoshop (PSD), InDesign (INDD), imágenes (JPG, PNG, TIFF, WEBP o GIF), "
                "Word, Excel y comprimidos (ZIP, RAR o 7Z)")


def _mb(n: int) -> str:
    return f"{n / MB:.1f}".replace(".", ",").replace(",0", "")


def tamano_de(archivo: BinaryIO) -> int:
    """Lo que pesa un archivo subido (ya está en un temporal del servidor), sin leerlo."""
    archivo.seek(0, os.SEEK_END)
    n = archivo.tell()
    archivo.seek(0)
    return n


def validar(nombre: str | None, archivo: BinaryIO, maximo: int | None = None) -> tuple[str, str, int]:
    """(nombre limpio, tipo, tamaño) si el archivo se puede subir; si no, un ValueError con qué hacer, para la persona.
    Mira la extensión y además que adentro sea eso, leyendo solo el principio (y el índice, en los ZIP). `maximo`:
    MAX_BYTES si no se dice. Pura."""
    maximo = MAX_BYTES if maximo is None else maximo
    limpio = adjuntos.nombre_limpio(nombre)
    tamano = tamano_de(archivo)
    if tamano <= 0:
        raise ValueError(f"«{limpio}» está vacío.")
    if tamano > maximo:
        raise ValueError(
            f"«{limpio}» pesa más de {_mb(maximo)} MB, que es lo máximo por archivo. "
            "Si es más grande, dejá el enlace al archivo en el texto."
        )
    tipo = TIPOS.get(adjuntos.extension(limpio))
    if tipo is None:
        raise ValueError(f"«{limpio}»: ese tipo de archivo no se puede subir. Se puede: {QUE_SE_PUEDE}.")
    mime, como, es = tipo
    cabeza = archivo.read(CABEZA)
    archivo.seek(0)
    if not es(cabeza, archivo):  # type: ignore[operator]
        raise ValueError(
            f"«{limpio}» dice ser {como} pero adentro es otra cosa (¿le cambiaron la extensión?). "
            "Guardalo de nuevo desde el programa con el que se hizo."
        )
    return limpio, mime, tamano


_SECUENCIA = itertools.count()


def nuevo_id() -> str:
    """«pa-…»: el momento y un contador adelante (los de una misma subida quedan en orden, aunque la base les ponga
    la misma hora) y algo al azar atrás (no se repite entre dos servidores)."""
    return f"pa-{time.time_ns():016x}{next(_SECUENCIA) % 0x1000000:06x}{secrets.token_hex(4)}"


_NO_VA_EN_LA_CLAVE = re.compile(r"[^A-Za-z0-9 ._()\-]+")


def clave_de(solicitud_id: int, archivo_id: str, nombre: str) -> str:
    """Dónde va el archivo en el bucket: «pedidos/12/pa-…/Troquel galletitas.ai». El nombre va al final para que el
    archivo se baje con su nombre; sin tildes ni símbolos, porque el Storage de Supabase los rechaza («Invalid key»
    con «Géant», ver scripts/subir_precios.py). Pura."""
    ascii_ = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode("ascii")
    limpio = " ".join(_NO_VA_EN_LA_CLAVE.sub("_", ascii_).split()).strip(" .")
    ext = adjuntos.extension(nombre)
    if not limpio or limpio.lower() == ext:
        limpio = f"archivo.{ext}" if ext else "archivo"
    if len(limpio) > 120:
        limpio = f"{limpio[: 119 - len(ext)]}.{ext}" if ext and len(ext) <= 10 else limpio[:120]
    return f"pedidos/{int(solicitud_id)}/{archivo_id}/{limpio}"


# --------------------------------------------------------------------------- los manuales de marca

# Los manuales que hay, en el orden en que se muestran. El premium es solo de Tienda Inglesa (es_tienda_inglesa).
MANUALES = ("premium", "basico")
CARPETA_DE_MANUALES = "manuales/"
# Con qué nombre se baja cada uno: va al final de la clave (sin tildes, como en clave_de: el Storage las rechaza).
NOMBRE_DEL_MANUAL = {
    "premium": "Manual de marca premium.pdf",
    "basico": "Manual de marca basico.pdf",
}
# Lo que se recuerda la lista de los manuales que hay. La API corre en un solo proceso (Dockerfile) y subir uno la
# olvida al toque (olvidar_manuales): esto solo ahorra ir al Storage cada vez que se abre una ficha.
MANUALES_SEGUNDOS = 5 * 60


def clave_del_manual(tipo: str) -> str:
    """«manuales/premium/Manual de marca premium.pdf»: una clave fija por tipo, así reemplazarlo es subirlo de nuevo
    encima (no quedan versiones viejas ocupando lugar). Pura."""
    if tipo not in NOMBRE_DEL_MANUAL:
        raise ValueError(f"No hay un manual «{tipo}».")
    return f"{CARPETA_DE_MANUALES}{tipo}/{NOMBRE_DEL_MANUAL[tipo]}"


def validar_manual(nombre: str | None, archivo: BinaryIO) -> tuple[str, str, int]:
    """Como `validar`, pero solo PDF: (nombre limpio, tipo, tamaño), o un ValueError con qué hacer. Pura."""
    limpio = adjuntos.nombre_limpio(nombre)
    if adjuntos.extension(limpio) != "pdf":
        raise ValueError(f"«{limpio}»: el manual de marca va en PDF. Guardalo como PDF y subilo de nuevo.")
    return validar(nombre, archivo)


def manuales_de(objetos: list[dict]) -> dict[str, dict]:
    """Los manuales que hay, de lo que lista el Storage en CARPETA_DE_MANUALES: {tipo: {"tamano", "fecha"}}. Solo
    cuenta el que está en su clave exacta (clave_del_manual) y no está vacío. Pura."""
    por_clave = {clave_del_manual(t): t for t in MANUALES}
    hay: dict[str, dict] = {}
    for o in objetos:
        tipo = por_clave.get(o.get("Key") or "")
        tamano = int(o.get("Size") or 0)
        if tipo and tamano > 0:
            fecha = o.get("LastModified")
            hay[tipo] = {"tamano": tamano, "fecha": fecha.isoformat() if hasattr(fecha, "isoformat") else fecha}
    return hay


async def manuales_cargados(alm: "Almacen", *, fresco: bool = False) -> dict[str, dict]:
    """Los manuales que hay en el Storage (ver manuales_de), recordados MANUALES_SEGUNDOS. Si el Storage falla, tira
    el error (la ruta dice qué pasó)."""
    recordado = alm._manuales
    if not fresco and recordado is not None and time.monotonic() - recordado[0] < MANUALES_SEGUNDOS:
        return recordado[1]
    hay = manuales_de(await asyncio.to_thread(alm.listar, CARPETA_DE_MANUALES))
    alm._manuales = (time.monotonic(), hay)
    return hay


def olvidar_manuales(alm: "Almacen") -> None:
    alm._manuales = None


# --------------------------------------------------------------------------- las reglas

def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def es_tienda_inglesa(marca: str | None) -> bool:
    """Si la marca escrita es Tienda Inglesa: «TI», «ti», «T.I.», «Tienda Inglesa», con o sin espacios ni tildes.
    Solo TI tiene manual premium. Pura."""
    letras = "".join(c for c in _sin_tildes(marca or "").lower() if c.isalnum())
    return letras in ("ti", "tiendainglesa")


# La etapa en la que arranca un pedido según el tipo de trabajo. «Ajustar legales» va directo a Legales (quien
# coordina: «marqué "Ajustar legales" y fue a Diseño; debería ir directamente a Legales»); lo demás, a Diseño, como
# hasta ahora.
ETAPA_INICIAL = {
    "ajustar_legales": "legales",
    "ajustar_diseno": "diseno",
    "hacer_de_cero": "diseno",
    "otros": "diseno",
}


def etapa_inicial(tipo_trabajo: str) -> str:
    return ETAPA_INICIAL.get(tipo_trabajo, "diseno")


def ve_la_entrega(estado: str, subido_por_id: int | None, usuario_id: int, *, coordina: bool) -> bool:
    """Quién ve una entrega de un área: quien coordina, siempre; quien la subió, siempre (también para ver por qué
    se la rechazaron); los demás, solo si está aprobada. Un comentario de quien coordina (31/12/2026, ver
    app/services/packaging_comentarios.py) lo ven todos, como una aprobada. Pura."""
    return (coordina or estado in packaging_comentarios.A_LA_VISTA
            or (subido_por_id is not None and subido_por_id == usuario_id))


def puede_adjuntar_al_pedido(usuario_id: int, creado_por_id: int | None, *, coordina: bool, crea: bool) -> bool:
    """Quién sube y saca archivos del pedido (troquel y legales): quien coordina, y quien lo pidió si puede crear
    pedidos (los sube justo después de crearlo). Como adjuntos.puede_adjuntar en las tareas. Pura."""
    return coordina or (crea and creado_por_id is not None and creado_por_id == usuario_id)


# --------------------------------------------------------------------------- el Storage

class Almacen:
    """El bucket privado de Packaging en el Storage de Supabase (S3). boto3 es sincrónico: las rutas lo llaman en
    un hilo aparte (`asyncio.to_thread`) para no frenar al resto del servidor mientras sube un archivo."""

    def __init__(self, s3, bucket: str = BUCKET):
        self.s3 = s3
        self.bucket = bucket
        self._bucket_listo = False
        # (cuándo, {tipo: …}): los manuales de marca que hay (manuales_cargados).
        self._manuales: tuple[float, dict[str, dict]] | None = None

    def _asegurar_bucket(self) -> None:
        if not self._bucket_listo:
            try:
                self.s3.head_bucket(Bucket=self.bucket)
            except Exception:  # noqa: BLE001  (no existe todavía: se crea; por S3, Supabase lo crea privado)
                self.s3.create_bucket(Bucket=self.bucket)
            self._bucket_listo = True

    def subir(self, clave: str, archivo: BinaryIO, tipo: str) -> None:
        """De a partes si es grande (upload_fileobj): no se carga entero en memoria."""
        self._asegurar_bucket()
        archivo.seek(0)
        self.s3.upload_fileobj(archivo, self.bucket, clave, ExtraArgs={"ContentType": tipo})

    def enlace(self, clave: str, segundos: int = ENLACE_SEGUNDOS) -> str:
        return self.s3.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": clave}, ExpiresIn=segundos,
        )

    def borrar(self, clave: str) -> None:
        self.s3.delete_object(Bucket=self.bucket, Key=clave)

    def listar(self, prefijo: str) -> list[dict]:
        """Lo que hay bajo `prefijo` (Key, Size, LastModified). Para los manuales: son pocos, entran en una página."""
        self._asegurar_bucket()
        return list(self.s3.list_objects_v2(Bucket=self.bucket, Prefix=prefijo).get("Contents") or [])


# --------------------------------------------------------------------------- en el Drive (31/12/2026)

def firmar_bajada(clave: str, nombre: str, segundos: int = ENLACE_SEGUNDOS, ahora: float | None = None,
                  secreto: str | None = None) -> str:
    """El permiso para bajar un archivo del Drive por GET /packaging/descarga, como el link firmado del Storage: dice
    qué archivo, con qué nombre y hasta cuándo, firmado con la clave del servidor. Sin sesión (lo abre una pestaña
    nueva), pero nadie lo puede armar ni cambiar. Pura (salvo la hora)."""
    cuerpo = base64.urlsafe_b64encode(json.dumps(
        {"c": clave, "n": nombre, "e": int((time.time() if ahora is None else ahora) + segundos)},
        ensure_ascii=False, separators=(",", ":")).encode("utf-8")).rstrip(b"=").decode()
    return f"{cuerpo}.{_firma(cuerpo, secreto)}"


def leer_bajada(permiso: str, ahora: float | None = None, secreto: str | None = None) -> tuple[str, str] | None:
    """(clave, nombre) de un permiso de firmar_bajada si está bien firmado y no venció; si no, None. Pura."""
    cuerpo, _, firma = (permiso or "").partition(".")
    if not cuerpo or not firma or not hmac.compare_digest(firma, _firma(cuerpo, secreto)):
        return None
    try:
        d = json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)).decode("utf-8"))
        clave, nombre, vence = str(d["c"]), str(d["n"]), int(d["e"])
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return None
    if vence < (time.time() if ahora is None else ahora):
        return None
    return clave, nombre


def _firma(cuerpo: str, secreto: str | None) -> str:
    clave = hashlib.sha256(b"packaging-descarga:" + (secreto or settings.APP_SECRET_KEY).encode("utf-8")).digest()
    return base64.urlsafe_b64encode(hmac.new(clave, cuerpo.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()


def tipo_de_la_clave(clave: str) -> str:
    """El tipo del archivo por su extensión (los de TIPOS); si no, binario. Pura."""
    return (TIPOS.get(adjuntos.extension(clave)) or ("application/octet-stream",))[0]


class AlmacenEnDrive:
    """Desde el 31/12/2026 (Ivan: «Supabase va a desaparecer»), los archivos de Packaging en el Drive del Escuadrón
    («Core Tienda/Packaging/», privado; scripts/almacen_drive.py). Lo mismo que Almacen, salvo el link: el Drive no da
    links firmados, así que `enlace` da uno de la API (GET /packaging/descarga, firmado y de ENLACE_SEGUNDOS) que baja
    el archivo del Drive. Lo que todavía no se copió del Storage (scripts/storage_al_drive.py) sigue con el link
    firmado de allá."""

    def __init__(self, balde, base: str | None = None):
        self.balde = balde
        self.base = base
        self._manuales: tuple[float, dict[str, dict]] | None = None

    def subir(self, clave: str, archivo: BinaryIO, tipo: str) -> None:
        archivo.seek(0)
        self.balde.guardar(clave, archivo.read(), tipo)

    def leer(self, clave: str) -> bytes | None:
        return self.balde.leer(clave)

    def enlace(self, clave: str, segundos: int = ENLACE_SEGUNDOS, nombre: str | None = None) -> str:
        partes = [self.balde.primero, self.balde.respaldo] if hasattr(self.balde, "respaldo") else [self.balde]
        for parte in partes:
            if parte.existe(clave) is not None:
                if not parte.hay_drive:
                    return parte.firmar(clave, segundos)
                break
        permiso = firmar_bajada(clave, nombre or clave.rsplit("/", 1)[-1], segundos)
        return f"{self.base or _base_publica()}{settings.API_V1_PREFIX}/packaging/descarga?t={permiso}"

    def borrar(self, clave: str) -> None:
        self.balde.borrar(clave)

    def listar(self, prefijo: str) -> list[dict]:
        return [{"Key": o.clave, "Size": o.n or 0, "LastModified": o.modificado} for o in self.balde.listar(prefijo)]


def _base_publica() -> str:
    """La dirección pública de la API (RENDER_EXTERNAL_URL o URL_PUBLICA), sin la barra del final."""
    from app.services import despierto  # noqa: PLC0415

    return (despierto.direccion_publica(settings.URL_PUBLICA) or "").rstrip("/")


_almacen: Almacen | AlmacenEnDrive | None = None


def almacen() -> Almacen | AlmacenEnDrive | None:
    """Dónde van los archivos de Packaging: el Drive del Escuadrón si el servidor tiene su permiso (con el Storage de
    respaldo para leer mientras esté su clave); si no, el bucket del Storage; o None si no hay ninguno (entonces no se
    pueden subir ni bajar archivos y se dice). Uno solo para todo el proceso."""
    global _almacen
    if _almacen is None:
        from app.services import precios_semana  # noqa: PLC0415

        modulo = precios_semana.almacen_modulo()
        import almacen_drive  # noqa: PLC0415  (scripts/, al lado de almacen_precios)

        if almacen_drive.hay_drive():
            _almacen = AlmacenEnDrive(almacen_drive.abrir_balde(BUCKET))
            return _almacen
        if not modulo.hay_clave():
            return None
        bucket = os.environ.get("PACKAGING_S3_BUCKET") or BUCKET
        _almacen = Almacen(modulo.AlmacenS3(bucket=bucket).s3, bucket)
    return _almacen


SIN_STORAGE = ("Por ahora no se pueden subir ni bajar archivos: el servidor no tiene la clave del Storage. "
               "Avisale a quien administra Core Tienda. Mientras tanto, dejá el enlace al archivo en el texto.")


def exigir_almacen() -> Almacen:
    alm = almacen()
    if alm is None:
        raise HTTPException(status_code=503, detail=SIN_STORAGE)
    return alm


async def exigir_lugar(db: AsyncSession, nuevos: int) -> None:
    """Que `nuevos` bytes entren en el tope de los archivos de Packaging (PACKAGING_ARCHIVOS_TOPE_MB). Si no, 507 con
    qué hacer: no se guarda y no se borra nada solo."""
    ocupan = (await db.execute(select(func.coalesce(func.sum(PackagingArchivo.tamano), 0)))).scalar_one()
    tope = settings.PACKAGING_ARCHIVOS_TOPE_MB
    if not entra(int(ocupan), nuevos, tope):
        logger.error(
            "packaging: los archivos ocupan %.1f MB y su tope es %d MB (PACKAGING_ARCHIVOS_TOPE_MB): "
            "no se guardaron %.1f MB. No se borra nada.", int(ocupan) / MB, tope, nuevos / MB,
        )
        raise HTTPException(status_code=507, detail=(
            f"Los archivos de Packaging ya ocupan el lugar que tienen en el Storage ({tope} MB). "
            "Dejá el enlace al archivo en el texto, o avisale a quien administra Core Tienda. No se guardó nada."
        ))


async def subir_todos(alm: Almacen, archivos: list[tuple[str, BinaryIO, str]]) -> None:
    """Sube cada (clave, archivo, tipo). Si uno falla, saca los que ya subió y vuelve a tirar el error: se guardan
    todos o ninguno."""
    subidos: list[str] = []
    try:
        for clave, archivo, tipo in archivos:
            await asyncio.to_thread(alm.subir, clave, archivo, tipo)
            subidos.append(clave)
    except Exception:
        for clave in subidos:
            try:
                await asyncio.to_thread(alm.borrar, clave)
            except Exception:  # noqa: BLE001
                logger.warning("packaging: no se pudo sacar %s del Storage después de una subida fallida", clave)
        raise


async def borrar_del_storage(alm: Almacen, claves: list[str]) -> None:
    """Saca archivos del Storage (después de que la base ya no los nombra). Si falla, queda en el log: el archivo
    queda huérfano en el bucket, pero nadie lo ve."""
    for clave in claves:
        try:
            await asyncio.to_thread(alm.borrar, clave)
        except Exception:  # noqa: BLE001
            logger.warning("packaging: no se pudo sacar %s del Storage", clave)


async def borrar_todos_del_storage(alm: Almacen, claves: list[str]) -> None:
    """Saca los archivos de un pedido que se borra, ANTES de tocar la base: si uno no sale, tira el error y la ruta
    no borra el pedido (no quedan archivos huérfanos en el bucket que nadie ve ni cuenta). Borrar en S3 algo que ya
    no está no da error, así que volver a intentar termina lo que quedó a medio camino."""
    for clave in claves:
        try:
            await asyncio.to_thread(alm.borrar, clave)
        except Exception:
            logger.warning("packaging: no se pudo sacar %s del Storage al borrar el pedido", clave)
            raise
