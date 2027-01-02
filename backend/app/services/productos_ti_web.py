"""La web de Tienda Inglesa, por SKU: lo último que queda cuando no hay catálogo (01/01/2027).

Desde el 29/12/2026 el feed del e-commerce (productos_ti.FEED_URL) no contesta (pizarra, 63). Lo primero es el feed y
lo segundo su copia en el Drive (productos_ti.py); esto es para cuando no hay ninguno de los dos.

Qué se puede leer de la web pública y qué no (comprobado el 01/01/2027 con el nombre de la plataforma,
«CoreTienda/1.0», a un pedido por vez):

- **Las páginas** (la portada, las 837 categorías del sitemap, la ficha de cada producto) contestan con el desafío
  anti-robots de Cloudflare («Just a moment…», 403 con `cf-mitigated: challenge`) a todo lo que no sea un navegador.
  No se esquiva: la plataforma no se hace pasar por un navegador. Si el e-commerce deja entrar a la plataforma
  (una regla en Cloudflare para «CoreTienda/1.0»), se puede leer el precio de la ficha; hoy no.
- **El buscador** (/busqueda) además está prohibido para robots en su robots.txt.
- **El link con el SKU** (https://www.tiendainglesa.com.uy/.p?<sku>, el «link constructor» de Ivan, 08/12/2026) no
  pasa por el desafío: contesta 302 a la página del producto («/supermercado/leche-chocolatada-colet-1-l.producto?22»)
  o, si el SKU no existe, a «/static/Resources/error404.html». De ahí salen el nombre (el de la dirección: en
  minúsculas y sin tildes) y el link. Tarda unos 0,2 s (0,8 s el primero, que abre la conexión).
- **La foto**, del servidor de fotos de siempre (productos_ti.FOTOS), por el SKU: 370 → P000370-1.jpg.
- **El precio, no**: está en la ficha, detrás del desafío. Lo de la web dice «sin precio».

Por eso se busca solo por SKU (nunca por nombre) y solo lo que la persona pidió, nunca la web entera: hasta TOPE_SKUS
por búsqueda, de a A_LA_VEZ, con memoria de VIGENCIA_SEG por SKU. Si la web no deja entrar o pide ir más despacio,
no se le vuelve a preguntar hasta que pase ESPERA_TRAS_BLOQUEO_SEG. «No está» (el 404 de la web) no es lo mismo que
«no contestó»: lo que no contestó va aparte (`sin_respuesta`).
"""

from __future__ import annotations

import asyncio
import logging
import re
import threading
import time
import urllib.parse
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

import requests

from app.services import productos_ti as ti

log = logging.getLogger(__name__)

WEB = "https://www.tiendainglesa.com.uy"
_HOST = "www.tiendainglesa.com.uy"
TIMEOUT = (5, 10)
A_LA_VEZ = 3                      # pedidos a la web a la vez
TOPE_SKUS = 60                    # SKUs por búsqueda (unos 4 s sin memoria)
VIGENCIA_SEG = 6 * 3600           # lo que ya se miró se recuerda, como el feed
ESPERA_TRAS_BLOQUEO_SEG = 15 * 60
TOPE_MEMORIA = 5000
TOPE_LISTA = ti.TOPE_NO_ENCONTRADOS

# «/supermercado/leche-chocolatada-colet-1-l.producto?22»
_PAGINA_DEL_PRODUCTO = re.compile(r"^/supermercado/([A-Za-z0-9%._~-]+)\.producto$")
_NO_EXISTE = re.compile(r"error404", re.I)

_MOTIVOS = {
    "bloqueo": "la web de Tienda no deja entrar al servidor de la plataforma",
    "limite": "la web de Tienda pidió que se le pregunte más despacio",
    "agotado": "la web de Tienda tardó demasiado en responder",
    "rechazo": "no se pudo conectar con la web de Tienda",
    "caido": "la web de Tienda está dando error",
    "cambio": "la web de Tienda cambió cómo arma el link de cada producto",
}
# Después de estas no se le pregunta de nuevo enseguida.
_CORTAN = frozenset({"bloqueo", "limite"})


class ErrorDeWeb(Exception):
    """La web no contestó como se esperaba. `categoria` es una clave de _MOTIVOS."""

    def __init__(self, categoria: str, detalle: str = ""):
        self.categoria = categoria if categoria in _MOTIVOS else "cambio"
        super().__init__(f"{self.categoria}: {detalle}" if detalle else self.categoria)


def aviso_sin_nada(feed: ti.ErrorDeCatalogo, web: ErrorDeWeb) -> str:
    """El 503 cuando no hay catálogo ni web: por qué falló cada uno, sin links."""
    catalogo = ti.aviso_sin_catalogo(feed).removesuffix(" Probá de nuevo en unos minutos.").rstrip(".")
    return f"{catalogo}, y por SKU tampoco: {_MOTIVOS[web.categoria]}. Probá de nuevo en unos minutos."


def link(sku: str) -> str:
    return f"{WEB}/.p?{sku}"


def foto_de(sku: str) -> str | None:
    """El archivo de la foto en el servidor de fotos: 370 → P000370-1.jpg."""
    return f"P{int(sku):06d}-1.jpg" if sku.isdigit() else None


def nombre_de_la_direccion(parte: str) -> str:
    """«leche-chocolatada-colet-1-l» → «Leche chocolatada colet 1 l». Pura."""
    texto = " ".join(urllib.parse.unquote(parte).replace("-", " ").replace("_", " ").split())
    return texto[:1].upper() + texto[1:]


def leer_respuesta(sku: str, estado: int, destino: str | None, cf_mitigated: str | None = None) -> ti.Producto | None:
    """Lo que dice la web del link con el SKU: el producto (sin precio), None si el SKU no existe, o ErrorDeWeb si
    no contestó como se esperaba. Pura: las pruebas le pasan respuestas guardadas."""
    if cf_mitigated or estado == 403:
        raise ErrorDeWeb("bloqueo", f"HTTP {estado}")
    if estado == 429:
        raise ErrorDeWeb("limite", "HTTP 429")
    if estado == 404:
        return None
    if estado in (301, 302, 303, 307, 308):
        partes = urllib.parse.urlsplit(destino or "")
        if partes.netloc and partes.netloc.lower() != _HOST:
            raise ErrorDeWeb("cambio", "redirige a otro sitio")
        if _NO_EXISTE.search(partes.path):
            return None
        m = _PAGINA_DEL_PRODUCTO.match(partes.path)
        if not m or not partes.query.isdigit():
            raise ErrorDeWeb("cambio", "el destino no es la página de un producto")
        nombre = nombre_de_la_direccion(m.group(1))[:300]
        return ti.Producto(sku=sku, nombre=nombre, moneda="", precio=None, oferta=None, foto=foto_de(sku),
                           clave=ti.normalizar(nombre))
    if estado >= 500:
        raise ErrorDeWeb("caido", f"HTTP {estado}")
    raise ErrorDeWeb("cambio", f"HTTP {estado}")


def pedir(sku: str, sesion: requests.Session | None = None) -> ti.Producto | None:
    """Un pedido a la web: el link con el SKU, sin seguir la redirección (la página de destino tiene el desafío)."""
    try:
        r = (sesion or requests).get(link(sku), allow_redirects=False, timeout=TIMEOUT, headers=ti._CABECERAS)
    except requests.Timeout as exc:
        raise ErrorDeWeb("agotado", type(exc).__name__) from exc
    except requests.RequestException as exc:
        raise ErrorDeWeb("rechazo", type(exc).__name__) from exc
    try:
        return leer_respuesta(sku, r.status_code, r.headers.get("Location"), r.headers.get("cf-mitigated"))
    finally:
        r.close()


@dataclass
class Resultado:
    productos: list[ti.Producto]   # en el orden en que se pidieron
    no_estan: list[str]            # la web dice que no existen
    sin_respuesta: list[str]       # la web no contestó por ellos (no es «no están»)
    consultado: datetime           # cuándo se miró la web (lo más viejo de lo que se usó)


# ── La memoria y el freno ─────────────────────────────────────────────────────

_memoria: OrderedDict[str, tuple[float, ti.Producto | None, datetime]] = OrderedDict()
_lock = threading.Lock()
_bloqueo: tuple[float, str] | None = None   # (cuándo, categoría) de la última vez que no dejó entrar
# Se reemplazan en las pruebas.
_pedir: Callable[[str, requests.Session | None], ti.Producto | None] = pedir
_reloj: Callable[[], float] = time.monotonic
_ahora: Callable[[], datetime] = lambda: datetime.now(timezone.utc)  # noqa: E731


def _olvidar() -> None:
    """Para las pruebas: sin memoria ni freno."""
    global _bloqueo
    with _lock:
        _memoria.clear()
        _bloqueo = None


def consultar(skus: list[str]) -> Resultado:
    """Los productos de esos SKUs según la web. ValueError si son más de TOPE_SKUS; ErrorDeWeb si la web no contestó
    por ninguno (o no deja entrar hace poco). Bloquea: se llama desde un hilo."""
    global _bloqueo
    if len(skus) > TOPE_SKUS:
        raise ValueError(
            f"Mientras el catálogo del e-commerce no contesta, se buscan hasta {TOPE_SKUS} SKUs por vez en la web "
            f"de Tienda (vinieron {len(skus)})."
        )
    ahora = _reloj()
    hallados: dict[str, tuple[ti.Producto | None, datetime]] = {}
    faltan: list[str] = []
    with _lock:
        for s in skus:
            guardado = _memoria.get(s)
            if guardado is not None and ahora - guardado[0] < VIGENCIA_SEG:
                _memoria.move_to_end(s)
                hallados[s] = (guardado[1], guardado[2])
            else:
                faltan.append(s)
        frenado = _bloqueo if _bloqueo is not None and ahora - _bloqueo[0] < ESPERA_TRAS_BLOQUEO_SEG else None

    errores: dict[str, ErrorDeWeb] = {}
    if faltan and frenado is not None:
        errores = {s: ErrorDeWeb(frenado[1], "esperando tras el bloqueo") for s in faltan}
    elif faltan:
        # Si la web no deja entrar o pide ir más despacio, lo que falta ni se pide.
        cortar = threading.Event()
        corte = {"categoria": "bloqueo"}

        def uno(sesion: requests.Session, s: str):
            if cortar.is_set():
                return s, None, ErrorDeWeb(corte["categoria"], "cortado")
            try:
                return s, _pedir(s, sesion), None
            except ErrorDeWeb as exc:
                if exc.categoria in _CORTAN:
                    corte["categoria"] = exc.categoria
                    cortar.set()
                return s, None, exc

        with requests.Session() as sesion, ThreadPoolExecutor(max_workers=A_LA_VEZ) as hilos:
            for s, producto, exc in hilos.map(lambda s: uno(sesion, s), faltan):
                if exc is not None:
                    errores[s] = exc
                    continue
                cuando = _ahora()
                hallados[s] = (producto, cuando)
                with _lock:
                    _memoria[s] = (_reloj(), producto, cuando)
                    _memoria.move_to_end(s)
                    while len(_memoria) > TOPE_MEMORIA:
                        _memoria.popitem(last=False)
        if cortar.is_set():
            with _lock:
                _bloqueo = (_reloj(), corte["categoria"])
            log.warning("productos_ti_web: %s; no se le pregunta por %d min",
                        _MOTIVOS[corte["categoria"]], ESPERA_TRAS_BLOQUEO_SEG // 60)

    if errores and not hallados:
        primero = next(iter(errores.values()))
        log.warning("productos_ti_web: la web no contestó por ningún SKU (%s)", primero)
        raise primero
    if errores:
        log.info("productos_ti_web: la web no contestó por %d de %d SKUs", len(errores), len(skus))
    productos = [p for s in skus if s in hallados and (p := hallados[s][0]) is not None]
    return Resultado(
        productos=productos,
        no_estan=[s for s in skus if s in hallados and hallados[s][0] is None],
        sin_respuesta=[s for s in skus if s in errores],
        consultado=min((c for _, c in hallados.values()), default=_ahora()),
    )


async def buscar_skus(skus: list[str]) -> Resultado:
    return await asyncio.to_thread(consultar, skus)


def como_busqueda(res: Resultado, pagina: int = 1) -> dict:
    """La misma respuesta que productos_ti.buscar, con `origen` «web» y lo que no contestó aparte."""
    pagina = max(pagina, 1)
    desde = (pagina - 1) * ti.POR_PAGINA
    return {
        "total": len(res.productos),
        "pagina": pagina,
        "por_pagina": ti.POR_PAGINA,
        "items": [ti.como_json(p) for p in res.productos[desde:desde + ti.POR_PAGINA]],
        "no_encontrados": res.no_estan[:TOPE_LISTA],
        "cantidad_no_encontrados": len(res.no_estan),
        "sin_respuesta": res.sin_respuesta[:TOPE_LISTA],
        "actualizado": res.consultado.isoformat(),
        "total_catalogo": None,
        "origen": ti.ORIGEN_WEB,
    }
