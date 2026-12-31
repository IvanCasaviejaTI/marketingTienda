"""Productos de Tienda Inglesa: el catálogo del e-commerce con precio y foto.

Ivan (03/12/2026): Santiago, de pricing, necesita sacar las fotos de los
productos. La fuente es el feed que arma el e-commerce para Facebook
(FEED_URL): unos 53.000 productos, ~40 MB, renovado cada ~6 horas.

Cómo está hecho, por pedido de Ivan:
- **Nada en Supabase** («no quiero tenerlo guardado en supabase»). El catálogo
  vive en la memoria del servidor (unos 20 MB) y las fotos se ven directo
  desde el servidor de fotos de Tienda Inglesa (FOTOS); acá no se guarda
  ninguna.
- **Sin cargar todo de una** («no matamos la red»): el feed se baja la primera
  vez que alguien busca, no al arrancar, y se renueva en segundo plano solo si
  pasaron VIGENCIA horas y alguien lo está usando. La pantalla trae de a
  POR_PAGINA productos y cada foto se pide recién cuando se ve.

Lo que se toma del feed: id (el SKU interno, el mismo número de la foto:
370 → P000370-1.jpg), title, price, sale_price, image_link, gtin (el código
de barras: con él «Comparar con Tienda Inglesa», en Buscar precios, encuentra
el mismo producto que tiene la competencia; ver mismo_producto.py) y brand
(la marca, para Productos relacionados: relacionados.py). El resto
(descripción, stock, proveedor…) no se guarda.
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import re
import time
import unicodedata
import zipfile
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from typing import Callable, Iterable

import requests
import urllib3

from app.services.codigos_de_barras import codigo_util

log = logging.getLogger(__name__)

FEED_URL = "https://rr.imasdev.com/fb/seofb.csv"
FOTOS = "https://prod-resize.tiendainglesa.com.uy/images"
# Los tamaños que tiene el servidor de fotos: small 300×200, medium 600×400,
# large 1200×900 (comprobado el 03/12/2026; cualquier otro da 403).
FOTO_CHICA = "small"
FOTO_GRANDE = "large"

VIGENCIA_SEG = 6 * 3600        # el feed se renueva cada ~6 horas
ESPERA_TRAS_FALLO_SEG = 15 * 60  # si falló la renovación, no reintentar en cada búsqueda
MINIMO_PRODUCTOS = 10_000      # menos que esto: el feed vino roto, se sigue con el anterior
ESPERA_REINTENTO_SEG = 2       # si no se pudo conectar al feed, un solo reintento tras esta espera
POR_PAGINA = 15
TOPE_SKUS = 1000               # SKUs pegados en una sola búsqueda
TOPE_ZIP = 200                 # fotos por ZIP
TOPE_FOTO_BYTES = 8 * 1024 * 1024
TOPE_NO_ENCONTRADOS = 200

_COLUMNAS = {"sku": "id", "nombre": "title", "precio": "price", "oferta": "sale_price", "foto": "image_link"}
# Las que pueden faltar sin que el feed se considere roto.
_COLUMNAS_OPCIONALES = {"gtin": "gtin", "marca": "brand", "seccion": "google_product_category"}
_PRECIO = re.compile(r"^([A-Za-z]{3})(?:\s+([\d.,]+))?$")
# image_link trae «https://…/images/large/P000370-1.jpg?20230503164232,Nombre-Del-Producto-».
# Se guarda solo el archivo (P000370-1.jpg?20230503164232) y la URL se arma
# siempre contra FOTOS: así un link raro en el feed nunca hace que el
# servidor le pida algo a otro lado.
_PREFIJO_FOTO = f"{FOTOS}/{FOTO_GRANDE}/"
_ARCHIVO_FOTO = re.compile(r"^[A-Za-z0-9._-]+\.(?:jpe?g|png|webp)(?:\?[0-9A-Za-z._-]*)?$", re.IGNORECASE)
_SEPARADORES_SKU = re.compile(r"[\s,;]+")
# Cloudflare, delante del servidor de fotos, rechaza con 403 al «python-requests»
# que manda requests por defecto (comprobado el 03/12/2026); con un nombre propio
# contesta la foto.
_CABECERAS = {"User-Agent": "CoreTienda/1.0"}


class ErrorDeCatalogo(Exception):
    """No se pudo traer o leer el feed.

    `categoria` dice por qué, sin la URL ni el texto de la excepción (que pueden
    traer el link del feed): «agotado» (el e-commerce tardó demasiado),
    «rechazo» (contestó con error o no hubo conexión), «columnas» (el archivo
    cambió de forma), «vacio» (vino vacío o con muy pocos productos) o None
    (falló otra cosa, sin saber qué). Con eso el 503 dice algo útil."""

    def __init__(self, mensaje: str, categoria: str | None = None):
        super().__init__(mensaje)
        self.categoria = categoria


# Lo que ve la gente en el 503, según la categoría. Sin «rechazó» cuando no se
# sabe: mejor decir que falló que inventar un motivo.
_MOTIVOS = {
    "agotado": "el e-commerce tardó demasiado en responder",
    "rechazo": "el e-commerce rechazó el pedido o no se pudo conectar",
    "columnas": "el archivo del e-commerce cambió de columnas",
    "vacio": "el archivo del e-commerce vino vacío o incompleto",
}
_MOTIVO_DESCONOCIDO = "falló la descarga o la lectura"


def aviso_sin_catalogo(exc: ErrorDeCatalogo) -> str:
    """El texto único del 503 de todas las pantallas que usan el catálogo."""
    motivo = _MOTIVOS.get(getattr(exc, "categoria", None), _MOTIVO_DESCONOCIDO)
    return f"No se pudo traer el catálogo de Tienda Inglesa ({motivo}). Probá de nuevo en unos minutos."


def _categoria_de(exc: BaseException) -> str | None:
    # Primero los vencimientos: la lectura por r.raw tira el ReadTimeoutError de
    # urllib3 (sin envolver en requests), y el TimeoutError de Python es un
    # OSError, que si no iría a «rechazo».
    if isinstance(exc, (requests.Timeout, urllib3.exceptions.TimeoutError, TimeoutError)):
        return "agotado"
    if isinstance(exc, (requests.RequestException, urllib3.exceptions.HTTPError, OSError)):
        return "rechazo"
    return None


@dataclass(frozen=True, slots=True)
class Producto:
    sku: str
    nombre: str
    moneda: str
    precio: float | None
    oferta: float | None
    foto: str | None   # solo el archivo: «P000370-1.jpg?20230503164232»
    clave: str         # el nombre normalizado, para buscar
    # El código de barras normalizado (codigos_de_barras.normalizar_codigo):
    # «07730197003661» → «7730197003661». None si el feed no lo trae o trae
    # algo que no es un código (el feed pone «1» cuando no lo tiene).
    gtin: str | None = None
    # La marca («El Trigal»): con ella, Productos relacionados (relacionados.py)
    # compara la marca de la competencia con la nuestra.
    marca: str | None = None
    # La sección y la subsección de Tienda («Almacén > Galletas»; el feed trae
    # un tercer nivel que no se guarda). Con ella se sabe de qué sección es
    # cada campaña de la competencia (secciones_ti.py). Un mismo texto para
    # todos los productos de la subsección: ~150 en total.
    seccion: str | None = None


@dataclass
class Catalogo:
    productos: list[Producto]
    por_sku: dict[str, Producto]
    actualizado: datetime
    cargado_en: float  # time.monotonic() del momento en que se cargó
    _busquedas: OrderedDict = field(default_factory=OrderedDict, repr=False)
    # Ivan (03/12/2026), «Comparar con Tienda Inglesa»: el producto por su
    # código de barras. Si dos SKUs comparten código (combos), queda el primero.
    por_gtin: dict[str, Producto] = field(default_factory=dict)


# ── Lectura del feed ──────────────────────────────────────────────────────────

def _normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y solo letras y números: «Piña COLET» → «pina colet»."""
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


@lru_cache(maxsize=4096)
def normalizar(texto: str) -> str:
    """_normalizar, con memoria de los últimos nombres: el porcentaje de un par
    (relacionados.puntaje) normaliza los mismos dos nombres unas quince veces,
    y con esto «Cargar relaciones (archivo)» calcula los porcentajes en la
    mitad de tiempo (Ivan, 09/12/2026). Leer el catálogo, donde todos son
    distintos, usa _normalizar."""
    return _normalizar(texto)


def normalizar_sku(texto: str) -> str:
    s = (texto or "").strip()
    return str(int(s)) if s.isdigit() else s


def leer_precio(texto: str) -> tuple[str, float | None]:
    """«UYU 118» → (UYU, 118.0) · «UYU 45,20» → (UYU, 45.2) · «UYU» → (UYU, None) · «» → ("", None)."""
    m = _PRECIO.match((texto or "").strip())
    if not m:
        return "", None
    numero = m.group(2) or ""
    if "," in numero:
        numero = numero.replace(".", "").replace(",", ".")
    try:
        return m.group(1).upper(), float(numero) if numero else None
    except ValueError:
        return m.group(1).upper(), None


def archivo_de_foto(link: str) -> str | None:
    link = (link or "").split(",")[0].strip()
    if not link.startswith(_PREFIJO_FOTO):
        return None
    archivo = link[len(_PREFIJO_FOTO):]
    return archivo if _ARCHIVO_FOTO.match(archivo) else None


def url_de_foto(archivo: str | None, tamano: str) -> str | None:
    return f"{FOTOS}/{tamano}/{archivo}" if archivo else None


def leer_catalogo(lineas: Iterable[str], ahora: datetime | None = None) -> Catalogo:
    """Lee el CSV del feed (separado por «;», con comillas) y se queda con lo que importa."""
    lector = csv.reader(lineas, delimiter=";")
    encabezado = next(lector, None)
    if not encabezado:
        raise ErrorDeCatalogo("El feed vino vacío.", "vacio")
    encabezado = [c.strip().lstrip("﻿").lower() for c in encabezado]
    try:
        i = {clave: encabezado.index(col) for clave, col in _COLUMNAS.items()}
    except ValueError:
        faltan = [col for col in _COLUMNAS.values() if col not in encabezado]
        raise ErrorDeCatalogo(f"El feed ya no trae las columnas: {', '.join(faltan)}.", "columnas")
    ultima = max(i.values())
    opcionales = {clave: encabezado.index(col) for clave, col in _COLUMNAS_OPCIONALES.items() if col in encabezado}

    productos: list[Producto] = []
    por_sku: dict[str, Producto] = {}
    por_gtin: dict[str, Producto] = {}
    secciones: dict[str, str] = {}
    for fila in lector:
        if len(fila) <= ultima:
            continue
        sku = normalizar_sku(fila[i["sku"]])
        if not sku or sku in por_sku:
            continue
        nombre = " ".join(fila[i["nombre"]].split())
        moneda, precio = leer_precio(fila[i["precio"]])
        moneda_oferta, oferta = leer_precio(fila[i["oferta"]])
        columna_gtin = opcionales.get("gtin")
        gtin = codigo_util(fila[columna_gtin]) if columna_gtin is not None and columna_gtin < len(fila) else None
        columna_marca = opcionales.get("marca")
        marca = None
        if columna_marca is not None and columna_marca < len(fila):
            marca = " ".join(fila[columna_marca].split())[:120] or None
        columna_seccion = opcionales.get("seccion")
        seccion = None
        if columna_seccion is not None and columna_seccion < len(fila):
            niveles = [n.strip() for n in fila[columna_seccion].split(">") if n.strip()][:2]
            if niveles:
                texto = " > ".join(niveles)[:120]
                seccion = secciones.setdefault(texto, texto)
        p = Producto(
            sku=sku,
            nombre=nombre,
            moneda=moneda or moneda_oferta,
            precio=precio,
            oferta=oferta,
            foto=archivo_de_foto(fila[i["foto"]]),
            clave=_normalizar(nombre),
            gtin=gtin,
            marca=marca,
            seccion=seccion,
        )
        productos.append(p)
        por_sku[sku] = p
        if gtin:
            por_gtin.setdefault(gtin, p)

    return Catalogo(
        productos=productos,
        por_sku=por_sku,
        actualizado=ahora or datetime.now(timezone.utc),
        cargado_en=time.monotonic(),
        por_gtin=por_gtin,
    )


def _pedir_feed() -> requests.Response:
    """Pide el feed y, si no se pudo conectar, reintenta una sola vez.

    Solo se reintenta el ConnectTimeout: un corte de red pasajero al abrir la
    conexión. Lo demás (403, conexión rechazada, lectura vencida) no se arregla
    pidiendo de nuevo enseguida y alargaría la espera con el catálogo trabado.
    Si el segundo intento también falla, su error sube como cualquier otro.
    """
    try:
        return requests.get(FEED_URL, stream=True, timeout=(10, 60), headers=_CABECERAS)
    except requests.ConnectTimeout:
        log.warning(
            "productos_ti: no se pudo conectar (intento 1 de 2), reintento en %s s", ESPERA_REINTENTO_SEG
        )
        time.sleep(ESPERA_REINTENTO_SEG)
    return requests.get(FEED_URL, stream=True, timeout=(10, 60), headers=_CABECERAS)


def descargar_catalogo() -> Catalogo:
    """Baja el feed de a pedazos (no se arma el texto entero de 40 MB en memoria)."""
    try:
        with _pedir_feed() as r:
            r.raise_for_status()
            r.raw.decode_content = True
            # Sin esto urllib3 cierra la respuesta apenas lee el último byte y
            # TextIOWrapper, en vez de ver el fin, falla con «I/O operation on
            # closed file» (pasó con el feed real el 03/12/2026).
            r.raw.auto_close = False
            texto = io.TextIOWrapper(r.raw, encoding="utf-8", errors="replace", newline="")
            catalogo = leer_catalogo(texto)
    except ErrorDeCatalogo:
        raise
    except Exception as exc:  # red, HTTP, CSV roto
        raise ErrorDeCatalogo(f"No se pudo bajar el feed: {exc}", _categoria_de(exc)) from exc
    if len(catalogo.productos) < MINIMO_PRODUCTOS:
        raise ErrorDeCatalogo(f"El feed trajo solo {len(catalogo.productos)} productos.", "vacio")
    return catalogo


# ── El catálogo en memoria ────────────────────────────────────────────────────

_catalogo: Catalogo | None = None
_lock = asyncio.Lock()
_renovando: asyncio.Task | None = None
_ultimo_fallo: float | None = None
# Por qué falló la última bajada: la espera de 15 min la repite en el 503.
_ultima_categoria: str | None = None
# Se reemplazan en las pruebas.
_descargar: Callable[[], Catalogo] = descargar_catalogo
_reloj: Callable[[], float] = time.monotonic


def _fallo_reciente() -> bool:
    return _ultimo_fallo is not None and _reloj() - _ultimo_fallo < ESPERA_TRAS_FALLO_SEG


async def _cargar() -> Catalogo:
    global _catalogo, _ultimo_fallo, _ultima_categoria
    inicio = _reloj()
    try:
        nuevo = await asyncio.to_thread(_descargar)
    except ErrorDeCatalogo as exc:
        _ultimo_fallo = _reloj()
        _ultima_categoria = exc.categoria
        log.warning("productos_ti: %s", exc)
        raise
    nuevo.cargado_en = _reloj()
    _catalogo = nuevo
    _ultimo_fallo = None
    _ultima_categoria = None
    log.info("productos_ti: %d productos en %.1f s", len(nuevo.productos), _reloj() - inicio)
    return nuevo


async def _renovar_en_segundo_plano() -> None:
    try:
        async with _lock:
            await _cargar()
    except ErrorDeCatalogo:
        pass  # se sigue con el que había; ya quedó en el log


async def catalogo() -> Catalogo:
    """El catálogo para buscar. La primera vez lo baja (unos segundos); después
    contesta con el que tiene y, si está viejo, lo renueva en segundo plano."""
    global _renovando
    actual = _catalogo
    if actual is None:
        async with _lock:
            if _catalogo is not None:
                return _catalogo
            if _fallo_reciente():
                raise ErrorDeCatalogo("El feed falló hace un rato.", _ultima_categoria)
            return await _cargar()
    vencido = _reloj() - actual.cargado_en >= VIGENCIA_SEG
    if vencido and not _fallo_reciente() and (_renovando is None or _renovando.done()):
        _renovando = asyncio.create_task(_renovar_en_segundo_plano())
    return actual


def catalogo_si_esta() -> Catalogo | None:
    """El catálogo si ya está en memoria, sin bajarlo: para mostrar el precio
    de hoy donde se pueda sin hacer esperar a nadie (las listas relacionadas)."""
    return _catalogo


def _olvidar() -> None:
    """Para las pruebas: vuelve al estado de recién arrancado."""
    global _catalogo, _renovando, _ultimo_fallo, _ultima_categoria
    _catalogo, _renovando, _ultimo_fallo, _ultima_categoria = None, None, None, None


# ── Buscar ────────────────────────────────────────────────────────────────────

def skus_de(q: str) -> list[str] | None:
    """Si la búsqueda es solo números (uno o una lista pegada de un Excel), los
    SKUs en el orden en que vinieron y sin repetir; si tiene texto, None."""
    partes = [p for p in _SEPARADORES_SKU.split(q or "") if p]
    if not partes or not all(p.isdigit() for p in partes):
        return None
    vistos: dict[str, None] = {}
    for p in partes:
        vistos.setdefault(normalizar_sku(p), None)
    return list(vistos)


def _por_texto(cat: Catalogo, q: str) -> list[Producto]:
    palabras = normalizar(q).split()
    if not palabras or sum(len(p) for p in palabras) < 2:
        raise ValueError("Escribí al menos 2 letras, un SKU o una lista de SKUs.")
    clave = " ".join(palabras)
    guardada = cat._busquedas.get(clave)
    if guardada is not None:
        cat._busquedas.move_to_end(clave)
        return guardada
    hallados = [p for p in cat.productos if all(w in p.clave for w in palabras)]
    # Primero los que empiezan con lo buscado («leche» antes que «dulce de leche»).
    hallados.sort(key=lambda p: (not p.clave.startswith(palabras[0]), p.clave))
    cat._busquedas[clave] = hallados
    if len(cat._busquedas) > 50:
        cat._busquedas.popitem(last=False)
    return hallados


def resultados(cat: Catalogo, q: str) -> tuple[list[Producto], list[str]]:
    """Todos los productos que da la búsqueda y los SKUs pedidos que no están."""
    skus = skus_de(q)
    if skus is None:
        return _por_texto(cat, q), []
    if len(skus) > TOPE_SKUS:
        raise ValueError(f"Se pueden pegar hasta {TOPE_SKUS} SKUs por vez (vinieron {len(skus)}).")
    hallados = [cat.por_sku[s] for s in skus if s in cat.por_sku]
    return hallados, [s for s in skus if s not in cat.por_sku]


def como_json(p: Producto) -> dict:
    return {
        "sku": p.sku,
        "nombre": p.nombre,
        "moneda": p.moneda,
        "precio": p.precio,
        "oferta": p.oferta,
        "foto_chica": url_de_foto(p.foto, FOTO_CHICA),
        "foto_grande": url_de_foto(p.foto, FOTO_GRANDE),
        "gtin": p.gtin,
        "marca": p.marca,
    }


def buscar(cat: Catalogo, q: str, pagina: int = 1) -> dict:
    hallados, no_encontrados = resultados(cat, q)
    desde = (max(pagina, 1) - 1) * POR_PAGINA
    return {
        "total": len(hallados),
        "pagina": max(pagina, 1),
        "por_pagina": POR_PAGINA,
        "items": [como_json(p) for p in hallados[desde:desde + POR_PAGINA]],
        "no_encontrados": no_encontrados[:TOPE_NO_ENCONTRADOS],
        "cantidad_no_encontrados": len(no_encontrados),
        "actualizado": cat.actualizado.isoformat(),
        "total_catalogo": len(cat.productos),
    }


# ── Fotos ─────────────────────────────────────────────────────────────────────

def bajar_foto(url: str, sesion: requests.Session | None = None) -> bytes | None:
    """La foto, o None si no vino una imagen."""
    try:
        r = (sesion or requests).get(url, timeout=(5, 20), headers=_CABECERAS)
    except requests.RequestException:
        return None
    tipo = r.headers.get("Content-Type", "")
    if r.status_code != 200 or not tipo.startswith("image/") or len(r.content) > TOPE_FOTO_BYTES:
        return None
    return r.content


def nombre_de_archivo(p: Producto) -> str:
    extension = (p.foto or ".jpg").split("?")[0].rsplit(".", 1)[-1].lower()
    return f"{p.sku}.{extension}"


def armar_zip(productos: list[Producto], bajar: Callable[[str], bytes | None] | None = None) -> bytes:
    """El ZIP de `escribir_zip`, en memoria (para las pruebas y los pocos)."""
    salida = io.BytesIO()
    escribir_zip(productos, salida, bajar)
    return salida.getvalue()


# De a cuántas fotos se bajan y se escriben: en la memoria nunca hay más que
# estas (antes se juntaban las 200 y después se copiaban dos veces al ZIP: con
# fotos de varios MB, cientos de MB en un servidor de 512; 14/12/2026).
_FOTOS_POR_VEZ = 16


def escribir_zip(productos: list[Producto], destino, bajar: Callable[[str], bytes | None] | None = None) -> None:
    """Un ZIP con la foto grande de cada producto, llamada por su SKU (370.jpg),
    escrito en `destino` (una ruta o un archivo abierto) a medida que llegan las
    fotos. Los que no tienen foto, o cuya foto no bajó, quedan en «sin foto.txt»."""
    productos = productos[:TOPE_ZIP]
    sin_foto = []
    with requests.Session() as sesion, zipfile.ZipFile(destino, "w", zipfile.ZIP_STORED) as z:
        traer = bajar or (lambda url: bajar_foto(url, sesion))

        def una(p: Producto) -> tuple[Producto, bytes | None]:
            url = url_de_foto(p.foto, FOTO_GRANDE)
            return p, traer(url) if url else None

        with ThreadPoolExecutor(max_workers=8) as hilos:
            for i in range(0, len(productos), _FOTOS_POR_VEZ):
                for p, datos in hilos.map(una, productos[i:i + _FOTOS_POR_VEZ]):
                    if datos:
                        z.writestr(nombre_de_archivo(p), datos)
                    else:
                        sin_foto.append(f"{p.sku}\t{p.nombre}")
        if sin_foto:
            z.writestr("sin foto.txt", "SKU\tProducto\n" + "\n".join(sin_foto) + "\n")
