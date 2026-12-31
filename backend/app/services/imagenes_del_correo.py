"""Las imágenes de los mails del Escuadrón, adentro del mail (31/12/2026).

Ivan, 31/12/2026: «En el correo, a través de la computadora, no se pueden ver las fotos, únicamente a través del
teléfono». Los mails del Escuadrón (POST /escuadron/correo/enviar) traían las imágenes como direcciones de afuera
(`<img src="https://raw.githubusercontent.com/…">`, y el logo de la plataforma), y Outlook de escritorio las bloquea
hasta que alguien toca «Descargar imágenes». Ahora la plataforma las baja y las mete en el mail
(multipart/related, con un Content-ID que el HTML nombra como `cid:`): Outlook muestra lo que viene adentro del
mail sin preguntar, y Gmail y el celular, igual que antes.

Cuidados:

- **Solo de lugares conocidos** (`ORIGENES`): las imágenes crudas de GitHub de este repo (el cuaderno del
  Escuadrón) y la plataforma (la web y la API). Solo https, sin usuario, puerto ni «..» en el camino; una
  redirección se sigue solo si va a otro de esos lugares. Lo demás no se baja: queda como estaba.
- **Con topes:** `MAX_IMAGENES` por mail, `MAX_BAJADA` por imagen bajada, `MAX_POR_IMAGEN` ya preparada y
  `MAX_TOTAL` entre todas; una imagen más ancha que `MAX_ANCHO` o más pesada que su tope se achica (y, si hace
  falta, pasa a JPG). Solo PNG, JPG o GIF salen tal cual; otra imagen (WebP) se convierte, y lo que no es imagen
  (un SVG, una página) no se mete.
- **Si algo falla** (no baja, tarda, no es imagen, no entra en los topes), esa imagen queda con su dirección de
  siempre y, si no es un adorno chico como el logo, con un link abajo («Abrir la imagen: …», con su texto
  alternativo) para verla en el navegador. El mail sale igual.
- **El texto alternativo** (`alt`) no se toca: es lo que dice qué muestra la imagen.

Las funciones de armar son puras (sin red): las prueba tests/test_correo_imagenes_en_linea.py. La única que sale a
internet es `_bajar`, que las pruebas cambian (conftest).
"""
from __future__ import annotations

import asyncio
import html as _html
import io
import logging
import re
import time
import uuid
from dataclasses import dataclass
from urllib.parse import unquote, urljoin, urlsplit

import httpx

from app.core.config import settings
from app.services import email_service

logger = logging.getLogger(__name__)

# De dónde se bajan: (host, comienzo del camino, en minúsculas). GitHub no distingue mayúsculas en el dueño y el repo.
REPO = "/ivancasaviejati/marketingtienda/"
ORIGENES_FIJOS: tuple[tuple[str, str], ...] = (
    ("raw.githubusercontent.com", REPO),
    ("github.com", REPO),                   # …/raw/… redirige a raw.githubusercontent.com (se mira de nuevo)
    ("core-tienda.vercel.app", "/"),        # la web: el logo del Escuadrón (frontend/public/escuadron)
    ("core-tienda-api.onrender.com", "/"),  # la API
)

MAX_IMAGENES = email_service.MAX_IMAGENES_EN_LINEA   # el logo y unas pocas: el mail lleva una o dos por cambio
MAX_BAJADA = 8_000_000            # lo que se baja de una imagen, como mucho
MAX_POR_IMAGEN = 1_500_000        # una imagen ya preparada
MAX_TOTAL = email_service.TOPE_IMAGENES_BYTES       # todas juntas (Gmail corta en 25 MB, con los adjuntos)
MAX_ANCHO = 1200                  # el mail las muestra a 600 px: el doble se ve nítido en pantallas finas
MAX_PIXELES = 40_000_000          # más que esto no se abre (una imagen trampa que pesa poco y ocupa mucho)
PLAZO_S = 10.0                    # cada bajada; van todas a la vez
MAX_REDIRECCIONES = 3
ANCHO_DE_ADORNO = 300             # una imagen declarada más chica (el logo, de 120) no lleva el link si falla

TIPOS_TAL_CUAL = {"png", "jpeg", "gif"}

_IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_SRC = re.compile(r"""(\bsrc\s*=\s*)("([^"]*)"|'([^']*)'|([^\s"'>]+))""", re.IGNORECASE)
_ALT = re.compile(r"""\balt\s*=\s*("([^"]*)"|'([^']*)')""", re.IGNORECASE)
_WIDTH = re.compile(r"""\bwidth\s*=\s*["']?(\d+)""", re.IGNORECASE)


@dataclass(frozen=True)
class ImagenEnLinea:
    """Una imagen que va adentro del mail: su Content-ID (sin «<>»; el HTML la nombra `cid:<cid>`), los bytes, el
    subtipo (png, jpeg o gif) y un nombre de archivo."""
    cid: str
    contenido: bytes
    subtipo: str
    nombre: str


@dataclass(frozen=True)
class Resultado:
    html: str | None
    imagenes: list[ImagenEnLinea]
    como_link: int          # las que quedaron con su dirección (no se pudieron meter)

    @property
    def resumen(self) -> dict:
        return {"en_linea": len(self.imagenes), "como_link": self.como_link}


class NoSeBaja(Exception):
    """Esa imagen no se bajó (el motivo en el texto, sin datos de nadie)."""


# ---------------------------------------------------------------------------------------------------------------
# Puras
# ---------------------------------------------------------------------------------------------------------------

def _origenes() -> tuple[tuple[str, str], ...]:
    """Los fijos y la web configurada (FRONTEND_URL), si es https."""
    extra = []
    web = urlsplit((settings.FRONTEND_URL or "").strip())
    if web.scheme == "https" and web.hostname:
        extra.append((web.hostname.lower(), "/"))
    return ORIGENES_FIJOS + tuple(extra)


def url_permitida(url: str) -> bool:
    """Si de esa dirección se puede bajar una imagen para el mail. Pura (salvo FRONTEND_URL)."""
    try:
        partes = urlsplit((url or "").strip())
        puerto = partes.port
    except ValueError:
        return False
    if partes.scheme != "https" or not partes.hostname or partes.username or partes.password:
        return False
    if puerto not in (None, 443) or "\\" in url:
        return False
    camino = unquote(partes.path or "/")
    if ".." in camino.split("/") or "\\" in camino:
        return False
    host, camino = partes.hostname.lower(), camino.lower()
    return any(host == h and camino.startswith(c) for h, c in _origenes())


def imagenes_del_html(html: str | None) -> list[str]:
    """Las direcciones http(s) de las `<img>` del HTML, sin repetir y en orden (ya sin `&amp;`). Pura."""
    vistas: list[str] = []
    for etiqueta in _IMG.findall(html or ""):
        url = _src(etiqueta)
        if url and url.lower().startswith(("http://", "https://")) and url not in vistas:
            vistas.append(url)
    return vistas


def _src(etiqueta: str) -> str | None:
    m = _SRC.search(etiqueta)
    if not m:
        return None
    crudo = next(g for g in (m.group(3), m.group(4), m.group(5)) if g is not None)
    return _html.unescape(crudo).strip()


def _alt(etiqueta: str) -> str:
    m = _ALT.search(etiqueta)
    if not m:
        return ""
    return _html.unescape(m.group(2) if m.group(2) is not None else m.group(3)).strip()


def _es_adorno(etiqueta: str) -> bool:
    m = _WIDTH.search(etiqueta)
    return bool(m) and int(m.group(1)) < ANCHO_DE_ADORNO


def con_imagenes_en_linea(html: str, cids: dict[str, str]) -> str:
    """El HTML con cada `<img>` cuya dirección está en `cids` apuntando a `cid:` (lo demás de la etiqueta, el alt
    incluido, igual). Las imágenes http(s) que no están en `cids` quedan con su dirección y, salvo los adornos
    chicos, con un link abajo para abrirlas en el navegador. Pura."""
    def cambiar(m: re.Match) -> str:
        etiqueta = m.group(0)
        url = _src(etiqueta)
        if not url or not url.lower().startswith(("http://", "https://")):
            return etiqueta
        cid = cids.get(url)
        if cid is not None:
            return _SRC.sub(lambda s: f'{s.group(1)}"cid:{cid}"', etiqueta, count=1)
        if _es_adorno(etiqueta):
            return etiqueta
        alt = _alt(etiqueta)
        texto = "Abrir la imagen" + (f": {alt[:140]}" if alt else "")
        return (f'{etiqueta}<br><a href="{_html.escape(url, quote=True)}" '
                f'style="color:#1d4ed8;font-size:13px">{_html.escape(texto, quote=False)}</a>')

    return _IMG.sub(cambiar, html)


def tipo_por_los_bytes(datos: bytes) -> str | None:
    """png, jpeg, gif, webp o None, por los primeros bytes (no por lo que diga el servidor). Pura."""
    if datos.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if datos.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if datos[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "webp"
    return None


def preparar(datos: bytes, tope: int = MAX_POR_IMAGEN) -> tuple[bytes, str] | None:
    """La imagen lista para el mail: (bytes, subtipo), o None si no es una imagen que sirva o no entra en `tope`.
    Una PNG, JPG o GIF que ya entra (en bytes y en MAX_ANCHO) va tal cual; si no, se achica a MAX_ANCHO de ancho y se
    guarda como PNG (si tiene transparencia y entra) o JPG, bajando la calidad y, si hace falta, el tamaño. Pura."""
    tipo = tipo_por_los_bytes(datos)
    if tipo is None or tope <= 0:
        return None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(datos)) as im:
            ancho, alto = im.size
            if ancho <= 0 or alto <= 0 or ancho * alto > MAX_PIXELES:
                return None
            if tipo in TIPOS_TAL_CUAL and len(datos) <= tope and ancho <= MAX_ANCHO:
                return datos, tipo
            im.seek(0)
            im.load()
            transparente = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
            lienzo = im.convert("RGBA" if transparente else "RGB")
        if lienzo.width > MAX_ANCHO:
            lienzo = lienzo.resize((MAX_ANCHO, max(1, round(lienzo.height * MAX_ANCHO / lienzo.width))),
                                   Image.LANCZOS)
        if transparente:
            png = io.BytesIO()
            lienzo.save(png, "PNG", optimize=True)
            if png.tell() <= tope:
                return png.getvalue(), "png"
            fondo = Image.new("RGB", lienzo.size, "white")
            fondo.paste(lienzo, mask=lienzo.getchannel("A"))
            lienzo = fondo
        # Primero baja la calidad; si igual no entra, la achica (hasta la mitad del ancho).
        for escala in (1.0, 0.75, 0.5):
            if escala == 1.0:
                version = lienzo
            else:
                version = lienzo.resize((max(1, round(lienzo.width * escala)),
                                         max(1, round(lienzo.height * escala))), Image.LANCZOS)
            for calidad in (85, 72, 60):
                jpg = io.BytesIO()
                version.save(jpg, "JPEG", quality=calidad, optimize=True)
                if jpg.tell() <= tope:
                    return jpg.getvalue(), "jpeg"
    except Exception as exc:  # noqa: BLE001  (una imagen rota o rara no frena el mail: queda como link)
        logger.info("correo: una imagen no se pudo preparar (%s)", type(exc).__name__)
    return None


def _nuevo_cid(n: int) -> str:
    return f"imagen{n}.{uuid.uuid4().hex}@escuadron.core-tienda"


# ---------------------------------------------------------------------------------------------------------------
# Con red
# ---------------------------------------------------------------------------------------------------------------

async def _bajar(cliente: httpx.AsyncClient, url: str) -> bytes:
    """Los bytes de la imagen, siguiendo como mucho MAX_REDIRECCIONES redirecciones a lugares permitidos y cortando
    en MAX_BAJADA. NoSeBaja si no se puede."""
    actual = url
    for _ in range(MAX_REDIRECCIONES + 1):
        if not url_permitida(actual):
            raise NoSeBaja("de un lugar que no está permitido")
        async with cliente.stream("GET", actual) as r:
            if r.status_code in (301, 302, 303, 307, 308):
                actual = urljoin(actual, r.headers.get("location", ""))
                continue
            if r.status_code != 200:
                raise NoSeBaja(f"contestó {r.status_code}")
            if not (r.headers.get("content-type") or "").lower().startswith("image/"):
                raise NoSeBaja("no es una imagen")
            if int(r.headers.get("content-length") or 0) > MAX_BAJADA:
                raise NoSeBaja("pesa de más")
            datos = bytearray()
            async for parte in r.aiter_bytes():
                datos += parte
                if len(datos) > MAX_BAJADA:
                    raise NoSeBaja("pesa de más")
            return bytes(datos)
    raise NoSeBaja("demasiadas redirecciones")


# Las chicas que se repiten (el logo va en todos los mails) se guardan un rato en memoria: así cada mail no las baja
# de nuevo. Pocas y livianas: GUARDAR_MAX de hasta GUARDAR_HASTA bytes cada una.
GUARDAR_HASTA = 200_000
GUARDAR_S = 600.0
GUARDAR_MAX = 16
_guardadas: dict[str, tuple[float, bytes]] = {}


def olvidar() -> None:
    """Vacía las imágenes guardadas (las pruebas)."""
    _guardadas.clear()


async def _bajar_con_plazo(cliente: httpx.AsyncClient, url: str) -> bytes | None:
    ahora = time.monotonic()
    guardada = _guardadas.get(url)
    if guardada is not None and ahora - guardada[0] < GUARDAR_S:
        return guardada[1]
    try:
        datos = await asyncio.wait_for(_bajar(cliente, url), PLAZO_S)
    except Exception as exc:  # noqa: BLE001  (cualquier falla es «queda como link»)
        logger.info("correo: una imagen del mail no se bajó (%s)", str(exc)[:80] if isinstance(exc, NoSeBaja)
                    else type(exc).__name__)
        return None
    if len(datos) <= GUARDAR_HASTA:
        _guardadas.pop(url, None)
        while len(_guardadas) >= GUARDAR_MAX:
            _guardadas.pop(next(iter(_guardadas)))
        _guardadas[url] = (ahora, datos)
    return datos


async def incrustar(html: str | None) -> Resultado:
    """El HTML con las imágenes permitidas adentro del mail, y esas imágenes. Nunca corta el mail: lo que no se puede
    meter queda con su dirección (ver con_imagenes_en_linea)."""
    urls = imagenes_del_html(html)
    if not html or not urls:
        return Resultado(html, [], 0)
    candidatas = [u for u in urls if url_permitida(u)][:MAX_IMAGENES]
    bajadas: list[bytes | None] = []
    if candidatas:
        async with httpx.AsyncClient(timeout=PLAZO_S, follow_redirects=False,
                                     headers={"User-Agent": "CoreTienda-correo/1.0"}) as cliente:
            bajadas = list(await asyncio.gather(*(_bajar_con_plazo(cliente, u) for u in candidatas)))
    imagenes: list[ImagenEnLinea] = []
    cids: dict[str, str] = {}
    total = 0
    for url, datos in zip(candidatas, bajadas):
        if datos is None:
            continue
        lista = await asyncio.to_thread(preparar, datos, min(MAX_POR_IMAGEN, MAX_TOTAL - total))
        if lista is None:
            continue
        contenido, subtipo = lista
        total += len(contenido)
        cid = _nuevo_cid(len(imagenes) + 1)
        extension = "jpg" if subtipo == "jpeg" else subtipo
        imagenes.append(ImagenEnLinea(cid, contenido, subtipo, f"imagen-{len(imagenes) + 1}.{extension}"))
        cids[url] = cid
    return Resultado(con_imagenes_en_linea(html, cids), imagenes, len(urls) - len(imagenes))
