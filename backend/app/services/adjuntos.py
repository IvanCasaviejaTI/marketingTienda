"""Los archivos del pedido de una tarea: qué se acepta y cuánto (0089, ver
app/models/adjuntos.py). Cada tarea ve los suyos: desde la 0090 no hay
tareas adentro de otra.

Pedido de Ivan (24/11/2026): "en el brief de las tareas deberíamos poder
adjuntar archivos, como el Excel por ejemplo".

Qué se acepta: Excel (.xlsx, .xls), CSV, PDF, Word (.docx, .doc), imágenes
(.jpg, .png, .webp, .gif) y ZIP. Se mira la extensión Y lo que hay adentro
(`validar`): un .exe renombrado a .xlsx no pasa. Cuánto: hasta
MAX_BYTES_ADJUNTO por archivo y MAX_ADJUNTOS por tarea; entre todos, el tope
ADJUNTOS_TOPE_MB de app/core/config.py.

Lo de la base (`lista`) y lo puro (`validar`, `nombre_limpio`,
`puede_adjuntar`) están juntos; lo puro se prueba sin base
(tests/test_adjuntos_del_pedido.py). Las rutas están en
app/api/routes/adjuntos.py.

Desde el 01/12/2026 (0095) los comentarios de la tarjeta también llevan
archivos, con este mismo sistema (Ivan, mostrando «Comentarios y actividad»:
«acá tendrías que poner adjunto también»): los mismos tipos, el mismo peso por
archivo y el mismo tope para todos (`exigir_lugar`), hasta
MAX_ADJUNTOS_POR_COMENTARIO por comentario. Se suben con el comentario (ver
`comentar` en app/api/routes/entregas.py) y se bajan por la misma ruta que
los del pedido. No cuentan entre los 5 del pedido ni aparecen en él.
"""
from __future__ import annotations

import io
import logging
import secrets
import zipfile

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.adjuntos import CalendarioAdjunto
from app.models.calendario import CalendarioTarea
from app.services import almacen
from app.services.espacio import entra, hay_lugar

logger = logging.getLogger(__name__)

MB = 1024 * 1024
# Un Excel de 1.000 productos pesa unos 140 KB; un PDF con referencias, unos
# pocos MB. Más grande que esto, va como link en el detalle.
MAX_BYTES_ADJUNTO = 10 * MB
# Por tarea (los del pedido).
MAX_ADJUNTOS = 5
# Por comentario (01/12/2026). Las imágenes llegan comprimidas del navegador
# (1600 px, JPEG): una foto del teléfono queda en unos cientos de KB.
MAX_ADJUNTOS_POR_COMENTARIO = 5

_LLENO = (
    "Los archivos adjuntos de todas las tareas ya ocupan el lugar que tienen en la base ({tope} MB). "
    "Sacá los de tareas que ya pasaron, o avisale a quien administra Core Tienda. El archivo no se guardó."
)
_BASE_LLENA = "La base está casi llena: avisale a quien administra Core Tienda. El archivo no se guardó."

_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # .xls y .doc (los de antes de 2007)


def _zip_con(datos: bytes, carpeta: str | None) -> bool:
    """Si es un ZIP de verdad y, con `carpeta`, si trae algo adentro de ella
    (un .xlsx es un ZIP con xl/, un .docx uno con word/). Lee solo el índice
    del ZIP: no descomprime nada."""
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            nombres = z.namelist()
    except Exception:  # noqa: BLE001 — cualquier cosa que no se pueda abrir no es un ZIP
        return False
    return carpeta is None or any(n.startswith(carpeta) for n in nombres)


def _es_texto(datos: bytes) -> bool:
    # Un CSV es texto: sin bytes en cero. Un Excel, un PDF o una imagen
    # renombrados a .csv los tienen enseguida.
    return b"\x00" not in datos[:65536]


# extensión → (tipo, cómo se dice, si lo que tiene adentro es eso)
TIPOS: dict[str, tuple[str, str, object]] = {
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "un Excel",
             lambda d: _zip_con(d, "xl/")),
    "xls": ("application/vnd.ms-excel", "un Excel", lambda d: d[:8] == _OLE),
    "csv": ("text/csv", "un CSV", _es_texto),
    "pdf": ("application/pdf", "un PDF", lambda d: b"%PDF-" in d[:1024]),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "un Word",
             lambda d: _zip_con(d, "word/")),
    "doc": ("application/msword", "un Word", lambda d: d[:8] == _OLE),
    "jpg": ("image/jpeg", "una imagen JPG", lambda d: d[:3] == b"\xff\xd8\xff"),
    "jpeg": ("image/jpeg", "una imagen JPG", lambda d: d[:3] == b"\xff\xd8\xff"),
    "png": ("image/png", "una imagen PNG", lambda d: d[:8] == b"\x89PNG\r\n\x1a\n"),
    "webp": ("image/webp", "una imagen WEBP", lambda d: d[:4] == b"RIFF" and d[8:12] == b"WEBP"),
    "gif": ("image/gif", "una imagen GIF", lambda d: d[:6] in (b"GIF87a", b"GIF89a")),
    "zip": ("application/zip", "un ZIP", lambda d: _zip_con(d, None)),
}

QUE_SE_PUEDE = "Excel, CSV, PDF, Word, imágenes (JPG, PNG, WEBP o GIF) y ZIP"


def _mb(n: int) -> str:
    return f"{n / MB:.1f}".replace(".", ",")


def extension(nombre: str) -> str:
    return nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""


def nombre_limpio(nombre: str | None) -> str:
    """El nombre con el que se guarda y se baja: sin la carpeta, sin
    caracteres de control y de hasta 255 (cortando antes de la extensión).
    Pura."""
    n = (nombre or "").replace("\\", "/").split("/")[-1]
    n = " ".join("".join(c for c in n if c.isprintable()).split())
    if not n:
        return "archivo"
    if len(n) > 255:
        ext = extension(n)
        # El nombre se corta antes de la extensión, así se sigue abriendo.
        n = f"{n[: 254 - len(ext)]}.{ext}" if ext and len(ext) <= 10 else n[:255]
    return n


def validar(nombre: str | None, datos: bytes, maximo: int = MAX_BYTES_ADJUNTO) -> tuple[str, str]:
    """(nombre limpio, tipo) si el archivo se puede adjuntar; si no, un
    ValueError con qué hacer, para la persona. Mira la extensión y además
    que adentro sea eso. Pura."""
    limpio = nombre_limpio(nombre)
    if not datos:
        raise ValueError(f"«{limpio}» está vacío.")
    if len(datos) > maximo:
        raise ValueError(
            f"«{limpio}» pesa más de {_mb(maximo)} MB, que es lo máximo por archivo. "
            "Si es más grande, dejá el link en el detalle."
        )
    tipo = TIPOS.get(extension(limpio))
    if tipo is None:
        raise ValueError(f"«{limpio}»: ese tipo de archivo no se puede adjuntar. Se puede: {QUE_SE_PUEDE}.")
    mime, como, es = tipo
    if not es(datos):  # type: ignore[operator]
        raise ValueError(
            f"«{limpio}» dice ser {como} pero adentro es otra cosa (¿le cambiaron la extensión?). "
            "Guardalo de nuevo desde el programa con el que se hizo."
        )
    return limpio, mime


def puede_adjuntar(usuario_id: int, creado_por_id: int | None, *, gestiona: bool, pide: bool) -> bool:
    """Quién adjunta y saca archivos del pedido de una tarea: quien gestiona
    las tareas (calendario.tareas), y quien la creó si pide piezas
    (calendario.pedidos), que es quien las crea y edita. La agencia nunca
    (ni `gestiona` ni `pide` le dan true: externos.puede_tener). Pura."""
    return gestiona or (pide and creado_por_id is not None and creado_por_id == usuario_id)


def nuevo_id() -> str:
    return f"ad-{secrets.token_hex(8)}"


def resumen_de_adjuntos(nombres: list[str]) -> str:
    """Lo que dice el aviso de un comentario que es solo archivos: «Adjuntó
    «Listado.xlsx».» o «Adjuntó 3 archivos.» (01/12/2026). Pura."""
    if len(nombres) == 1:
        return f"Adjuntó «{nombres[0]}»."
    return f"Adjuntó {len(nombres)} archivos."


async def exigir_lugar(db: AsyncSession, nuevos: int) -> None:
    """Que `nuevos` bytes de adjuntos entren: en el tope de todos los
    adjuntos (ADJUNTOS_TOPE_MB, los del pedido y los de los comentarios
    juntos) y en la base (BASE_TOPE_MB). Si no, 507 con qué hacer: no se
    guarda y no se borra nada solo."""
    ocupan = (await db.execute(select(func.coalesce(func.sum(CalendarioAdjunto.tamano), 0)))).scalar_one()
    if not entra(ocupan, nuevos, settings.ADJUNTOS_TOPE_MB):
        logger.error(
            "adjuntos: los archivos adjuntos ocupan %.1f MB y su tope es %d MB (ADJUNTOS_TOPE_MB): "
            "no se guardaron %.0f KB. No se borra nada.",
            ocupan / MB, settings.ADJUNTOS_TOPE_MB, nuevos / 1024,
        )
        raise HTTPException(status_code=507, detail=_LLENO.format(tope=settings.ADJUNTOS_TOPE_MB))
    if not await hay_lugar(db, nuevos):
        raise HTTPException(status_code=507, detail=_BASE_LLENA)


async def para_la_columna(leidos: list[tuple[str, str, bytes]]) -> list[bytes]:
    """Lo que va en `datos` de cada (nombre, tipo, bytes), en el mismo orden: la referencia al archivo en el Drive
    o, si el Drive no anda, los bytes, como siempre (app/services/almacen.py, 31/12/2026). Suben todos a la vez."""
    return await almacen.guardar_varios(almacen.CALENDARIO_ADJUNTOS, [(n, d, t) for n, t, d in leidos])


async def de_los_comentarios(db: AsyncSession, tarea_id: str) -> dict[str, list[dict]]:
    """Lo adjuntado a cada comentario de la tarjeta, sin los bytes: id del
    comentario -> [{id, nombre, tipo, tamano}]. Una sola consulta."""
    out: dict[str, list[dict]] = {}
    for aid, comentario_id, nombre, mime, tamano in (await db.execute(
        select(CalendarioAdjunto.id, CalendarioAdjunto.comentario_id, CalendarioAdjunto.nombre,
               CalendarioAdjunto.tipo_mime, CalendarioAdjunto.tamano)
        .where(CalendarioAdjunto.tarea_id == tarea_id, CalendarioAdjunto.comentario_id.isnot(None))
        .order_by(CalendarioAdjunto.created_at, CalendarioAdjunto.id)
    )).all():
        out.setdefault(comentario_id, []).append({"id": aid, "nombre": nombre, "tipo": mime, "tamano": tamano})
    return out


async def lista(
    db: AsyncSession, tarea: CalendarioTarea, usuario_id: int, *, gestiona: bool, pide: bool,
) -> list[dict]:
    """Los adjuntos del pedido de `tarea`, sin los bytes. Desde la 0090 cada
    tarea tiene los suyos: ya no hay tarea de afuera de la que heredarlos.
    Los de los comentarios no (0095): esos se ven en su comentario."""
    filas = (await db.execute(
        select(CalendarioAdjunto.id, CalendarioAdjunto.nombre,
               CalendarioAdjunto.tipo_mime, CalendarioAdjunto.tamano, CalendarioAdjunto.created_at)
        .where(CalendarioAdjunto.tarea_id == tarea.id, CalendarioAdjunto.comentario_id.is_(None))
        .order_by(CalendarioAdjunto.created_at, CalendarioAdjunto.id)
    )).all()
    puedo_sacar = puede_adjuntar(usuario_id, tarea.creado_por_id, gestiona=gestiona, pide=pide)
    return [
        {
            "id": aid, "nombre": nombre, "tipo": mime, "tamano": tamano,
            "fecha": fecha.isoformat() if fecha else None,
            "puedoSacar": puedo_sacar,
        }
        for aid, nombre, mime, tamano, fecha in filas
    ]
