"""El catálogo de la competencia y los precios de cada sección, por cadena, semana a semana.

Pizarra del Escuadrón (15/12/2026), tarjetas 3 y 4:
- «El catálogo de la competencia: guardar el link y el código de cada producto del scrapeo de los
  lunes, para poner al día una sección a mitad de semana sin recorrer todo de nuevo.»
- «Los precios de tu sección, por cadena, cada semana: en Mi competencia, cuando esté el catálogo.»

Cómo:

1. **El lunes** (scripts/catalogo_competencia.py, un paso más de la corrida de los precios, en su
   propio proceso): de lo que bajó el scrapeo total, una fila por producto y cadena (en las que
   tienen sucursales, la de la sucursal de referencia: la que usan pricing y el control de precios),
   con su código (el de la cadena), su link, su precio, su moneda y si se puede comprar. Cada producto
   va a la sección de Tienda que le cuadra por su nombre, su marca y la categoría de la cadena
   (secciones_ti.Clasificador, aprendido de los productos de Tienda; el código de barras solo
   empuja). Se guarda en el Storage de los precios (el bucket «precios-plataforma»), nunca en la
   base (está casi llena):

       catalogo/AAAA-MM-DD/indice.json                 lo de cada cadena en cada sección y subsección,
                                                       comparado con la semana anterior   un año
       catalogo/AAAA-MM-DD/<sección>/<cadena>.json.gz  los productos de esa sección en esa cadena
                                                       (código, nombre, marca, subsección, precio,
                                                       precio sin descuento, moneda, disponible y
                                                       link)                              4 semanas
       catalogo/AAAA-MM-DD/al_dia/<cadena>.json        lo que se puso al día a mitad de semana
       catalogo/AAAA-MM-DD/al_dia/indice.json          qué secciones de qué cadenas y cuándo

2. **A mitad de semana**, una persona de Mi competencia pide poner al día una sección de una cadena
   (POST /mi-competencia/precios/al-dia). Se consultan solo esos productos, con el código o el link que
   guardó el lunes (app/jobs/catalogo_al_dia.py, en un proceso aparte y de a un trabajo pesado por
   vez): por código, de a muchos (scraper/por_codigo.py, lo del chequeo diario de las listas); por
   link, de a uno con una pausa y hasta TOPE_POR_LINK productos. Nunca mientras corre la de los
   lunes, la de las campañas u otro trabajo pesado, y la misma sección de la misma cadena, una vez
   cada ESPERA_ENTRE_S.

3. **En Mi competencia**, cada persona ve los precios de su sección: por cadena, semana a semana
   (cuántos productos, cuántos subieron y bajaron, y cuánto cambió en promedio), y entrando a una
   cadena, cada producto con su precio de las últimas semanas y el de hoy si se puso al día.

El precio es el de la web de cada cadena (el del scrapeo y el de por_codigo, los mismos que controla
el lunes verificar_precios.py). Botiga y FarmaShop son cadenas distintas: cada una con lo suyo.
"""
from __future__ import annotations

import asyncio
import gzip
import json
import logging
import re
import time
import unicodedata
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.services import secciones_ti as st

logger = logging.getLogger(__name__)

_UY = ZoneInfo("America/Montevideo")

PREFIJO = "catalogo/"
SIN_SECCION = "Sin sección"
SECCIONES = (*st.SECCIONES, SIN_SECCION)

# Una fila de un archivo de sección.
COLUMNAS = ("codigo", "nombre", "marca", "subseccion", "precio", "precio_lista", "moneda", "disponible", "link")
C_CODIGO, C_NOMBRE, C_MARCA, C_SUB, C_PRECIO, C_LISTA, C_MONEDA, C_DISPONIBLE, C_LINK = range(len(COLUMNAS))
# Lo de una cadena en una sección (o subsección), en el índice de la semana. `comparados`, `subieron`,
# `bajaron`, `variacion` y `nuevos` van en null si no hay semana anterior con qué comparar.
COLUMNAS_INDICE = ("productos", "con_precio", "sin_stock", "comparados", "subieron", "bajaron", "variacion", "nuevos")

# Si se puede comprar (scraper/adapters.py: SI, NO, SIN_DATO) y, a mitad de semana, que ya no aparece.
SI, NO, SIN_DATO = "si", "no", "sin dato"
NO_APARECE = "no aparece"

# Cuánto se guarda: el detalle de cada producto, las últimas 4 semanas (las 4 columnas de precio de la
# pantalla); el índice de cada semana, un año (pesa poco: unos KB). El Storage del plan gratis es 1 GB
# entre todo y los Excel de los lunes ya ocupan la mayor parte (subir_precios.TOPE_SEMANA_MB): una semana
# de catálogo son ~275.000 productos, unos 10 MB comprimidos (estimado; el estado de la corrida dice cuánto).
GUARDAR_SEMANAS = 4
GUARDAR_INDICE_DIAS = 366
SEMANAS_EN_PANTALLA = 8
SEMANAS_DE_PRECIO = 4

# Un cambio de más del 50 % de una semana a otra casi siempre es otro producto con el mismo código o
# un precio mal cargado: cuenta como «subió» o «bajó», pero en el promedio pesa como un 50 %.
TOPE_CAMBIO = 0.5
# Lo que se considera el mismo precio (redondeo de cada sitio): medio centésimo.
MISMO_PRECIO = 0.005

POR_PAGINA = 50
MAX_BUSQUEDA = 80

# El nombre de pantalla de cada cadena, como en Mi competencia (las filas del scrapeo llevan el de
# Buscar precios: «Geant», «ElDorado»…).
NOMBRE_DE = {"Geant": "Géant", "ElDorado": "El Dorado", "CoverCompany": "Cover Company", "SanRoque": "San Roque",
             "ElClon": "El Clon"}
# El orden de las cadenas en pantalla: el de Mi competencia, y después las demás.
ORDEN = ("Disco", "Devoto", "Géant", "Ta-Ta", "El Dorado", "AMV", "Botiga", "Cover Company", "DIMM", "Divino",
         "El Clon", "Electrohogar", "Estación Hogar", "Fama", "Farmacity", "FarmaShop", "LOi", "Mosca", "Pigalle",
         "San Roque", "Stienda", "Zona Tecno", "Sodimac", "Super en Casa")

# Cómo se pone al día una cadena a mitad de semana (con el nombre de las filas del scrapeo).
# - Por código, de a muchos (scraper/por_codigo.py, el chequeo diario de las listas): GDU de a 100, Ta-Ta
#   y El Dorado de a 100 en su sucursal, los Magento de a 10, Farmacity de a 50.
# - Por link, de a uno: las de Fenicio y Cover Company (live_search.leer_link), Sodimac, y Fama y
#   Estación Hogar (su página de producto, como el scrapeo de los lunes).
# LOi no: no tiene consulta por código ni se lee por link (su índice se baja entero el lunes). Super en
# Casa y Electrohogar no dejan entrar al servidor (live_search.DESDE_LA_OFICINA): no están en el catálogo.
# tests/test_catalogo_competencia.py controla que sean las de por_codigo y live_search.
POR_CODIGO = ("Disco", "Devoto", "Geant", "Ta-Ta", "ElDorado", "FarmaShop", "Botiga", "Mosca", "Pigalle", "Farmacity")
POR_LINK = ("DIMM", "Stienda", "Zona Tecno", "AMV", "SanRoque", "ElClon", "Divino", "CoverCompany", "Sodimac")
POR_PAGINA_PHP = ("Fama", "Estación Hogar")

# A mitad de semana: de a un pedido por vez, la misma sección de la misma cadena una vez cada 2 horas,
# por link hasta 300 productos (de a uno, con una pausa: unos minutos), y 25 minutos de tope (el trabajo
# guarda lo que tenga a los 20).
ESPERA_ENTRE_S = 2 * 3600
TOPE_POR_LINK = 300
TOPE_S = 25 * 60
TOPE_TRABAJO_S = 20 * 60
TRABAJO = "app.jobs.catalogo_al_dia"
NOMBRE_DEL_TRABAJO = "el catálogo al día"

_VIGENCIA_CACHE = 10 * 60
_MAX_ARCHIVOS_EN_CACHE = 8


# ── Nombres y claves ──────────────────────────────────────────────────────────

def slug(texto: str) -> str:
    """«Electro y Tecnología» → «electro-y-tecnologia»; «Ta-Ta» → «ta-ta». Pura."""
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "x"


def nombre_de_cadena(tienda: str) -> str:
    """El nombre de pantalla de una cadena («Geant» → «Géant»). Pura."""
    return NOMBRE_DE.get(tienda, tienda)


def seccion_de(texto: str) -> str:
    """«Almacén > Galletas» → «Almacén»; vacío → «Sin sección». Pura."""
    s = (texto or "").split(" > ")[0].strip()
    return s if s in SECCIONES else SIN_SECCION


def es_seccion(texto: str) -> bool:
    """Una sección de Tienda, «Sin sección» o una subsección («Almacén > Galletas»). Pura."""
    if texto in SECCIONES:
        return True
    partes = (texto or "").split(" > ")
    return len(partes) == 2 and partes[0] in st.SECCIONES and bool(partes[1].strip()) and len(texto) <= 120


def _fecha(fecha: str) -> str:
    date.fromisoformat(fecha)
    return fecha


def clave_indice(fecha: str) -> str:
    return f"{PREFIJO}{_fecha(fecha)}/indice.json"


def clave_seccion(fecha: str, seccion: str, cadena: str) -> str:
    """Los productos de una sección (de las 14, o «Sin sección») en una cadena (nombre de pantalla)."""
    return f"{PREFIJO}{_fecha(fecha)}/{slug(seccion_de(seccion))}/{slug(cadena)}.json.gz"


def clave_al_dia(fecha: str, cadena: str) -> str:
    return f"{PREFIJO}{_fecha(fecha)}/al_dia/{slug(cadena)}.json"


def clave_al_dia_indice(fecha: str) -> str:
    return f"{PREFIJO}{_fecha(fecha)}/al_dia/indice.json"


_FECHA_DE = re.compile(r"^catalogo/(\d{4}-\d{2}-\d{2})/(.+)$")


def fechas(claves: list[str]) -> list[str]:
    """Las semanas con índice, de la más vieja a la más nueva. Pura."""
    return sorted({m.group(1) for k in claves if (m := _FECHA_DE.match(k)) and m.group(2) == "indice.json"})


def a_borrar(claves: list[str], hoy: date) -> list[str]:
    """Lo viejo: el detalle (y lo puesto al día) de antes de las últimas GUARDAR_SEMANAS semanas, y el
    índice de hace más de un año. Pura."""
    semanas = sorted({m.group(1) for k in claves if (m := _FECHA_DE.match(k))})
    guardar_detalle = set(semanas[-GUARDAR_SEMANAS:])
    limite = (hoy - timedelta(days=GUARDAR_INDICE_DIAS)).isoformat()
    out = []
    for k in claves:
        m = _FECHA_DE.match(k)
        if not m:
            continue
        if m.group(2) == "indice.json":
            if m.group(1) < limite:
                out.append(k)
        elif m.group(1) not in guardar_detalle:
            out.append(k)
    return out


# ── Los archivos ──────────────────────────────────────────────────────────────

def a_gzip(valor) -> bytes:
    return gzip.compress(json.dumps(valor, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), compresslevel=6)


def de_gzip(datos: bytes | None):
    if datos is None:
        return None
    try:
        return json.loads(gzip.decompress(datos).decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None


def _numero(valor) -> float | None:
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def cambio(precio, moneda, antes, moneda_antes) -> float | None:
    """Cuánto cambió un precio (0,1 = subió 10 %): solo con los dos precios y en la misma moneda;
    hasta medio centésimo es el mismo precio. Pura."""
    p, a = _numero(precio), _numero(antes)
    if p is None or a is None or (moneda or "") != (moneda_antes or ""):
        return None
    if abs(p - a) < MISMO_PRECIO:
        return 0.0
    return p / a - 1


def estadistica(filas: list, anterior: dict | None) -> list:
    """Lo de una cadena en una sección (COLUMNAS_INDICE). `filas`: las de COLUMNAS; `anterior`: código →
    (precio, moneda) de la semana anterior de esa cadena (None si no hay semana anterior). Pura."""
    con_precio = sum(1 for f in filas if _numero(f[C_PRECIO]) is not None)
    sin_stock = sum(1 for f in filas if f[C_DISPONIBLE] == NO)
    if anterior is None:
        return [len(filas), con_precio, sin_stock, None, None, None, None, None]
    comparados = subieron = bajaron = nuevos = 0
    suma = 0.0
    for f in filas:
        antes = anterior.get(f[C_CODIGO])
        if antes is None:
            nuevos += 1
            continue
        c = cambio(f[C_PRECIO], f[C_MONEDA], antes[0], antes[1])
        if c is None:
            continue
        comparados += 1
        subieron += c > 0
        bajaron += c < 0
        suma += max(-TOPE_CAMBIO, min(TOPE_CAMBIO, c))
    variacion = round(suma / comparados, 4) if comparados else None
    return [len(filas), con_precio, sin_stock, comparados, subieron, bajaron, variacion, nuevos]


def como_se_pone_al_dia(tienda: str) -> str | None:
    """«codigo», «link» o None (esa cadena se pone al día solo los lunes). Pura."""
    if tienda in POR_CODIGO:
        return "codigo"
    if tienda in POR_LINK or tienda in POR_PAGINA_PHP:
        return "link"
    return None


# ── Lo que ve la persona (puro) ───────────────────────────────────────────────

def _orden_de_cadena(nombre: str) -> int:
    return ORDEN.index(nombre) if nombre in ORDEN else len(ORDEN)


def _stats(fila) -> dict | None:
    if not isinstance(fila, list) or len(fila) != len(COLUMNAS_INDICE):
        return None
    return dict(zip(COLUMNAS_INDICE, fila))


def armar_vista(indices: list[dict], seccion: str, cadenas_tuyas: list[str], al_dia: dict | None) -> dict:
    """Los precios de una sección (o subsección), por cadena, semana a semana. `indices`: los índices de
    las semanas, del más viejo al más nuevo; `al_dia`: el índice de lo puesto al día de la última. Pura."""
    indices = [i for i in indices if isinstance(i, dict) and i.get("fecha")][-SEMANAS_EN_PANTALLA:]
    if not indices:
        return {"seccion": seccion, "fecha": None, "semanas": [], "cadenas": [], "sin_catalogo": True}
    ultimo = indices[-1]
    tuyas = set(cadenas_tuyas or [])
    cadenas = []
    for nombre, datos in (ultimo.get("cadenas") or {}).items():
        actual = _stats((datos.get("secciones") or {}).get(seccion))
        if not actual or not actual["productos"]:
            continue
        semanas = [_stats((((i.get("cadenas") or {}).get(nombre) or {}).get("secciones") or {}).get(seccion))
                   for i in indices]
        hecho = (((al_dia or {}).get(slug(nombre)) or {}).get("secciones") or {})
        # Lo puesto al día de esta sección, o de la sección entera si se mira una subsección.
        puesto = hecho.get(seccion) or (hecho.get(seccion_de(seccion)) if " > " in seccion else None)
        tienda = datos.get("tienda") or nombre
        cadenas.append({
            "cadena": nombre, "sucursal": datos.get("sucursal_nombre") or "", "es_tuya": nombre in tuyas,
            "semanas": semanas, "al_dia": puesto,
            "se_pone_al_dia": como_se_pone_al_dia(tienda),
        })
    cadenas.sort(key=lambda c: (not c["es_tuya"], _orden_de_cadena(c["cadena"]), c["cadena"]))
    return {"seccion": seccion, "fecha": ultimo["fecha"], "semanas": [i["fecha"] for i in indices],
            "cadenas": cadenas, "sin_catalogo": False}


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.split(r"[^a-z0-9]+", t)).strip()


def armar_productos(actual: dict, anteriores: list[dict | None], al_dia: dict | None, seccion: str,
                    q: str = "", orden: str = "cambio", pagina: int = 1) -> dict:
    """Los productos de una sección (o subsección) de una cadena: el precio de esta semana y de las
    anteriores (`anteriores`: los archivos de la misma sección, de la semana anterior para atrás) y el
    de hoy si se puso al día. Con búsqueda (nombre, marca o código), orden y de a POR_PAGINA. Pura."""
    filas = [f for f in actual.get("productos") or [] if isinstance(f, list) and len(f) == len(COLUMNAS)]
    if " > " in seccion:
        sub = seccion.split(" > ", 1)[1]
        filas = [f for f in filas if f[C_SUB] == sub]
    palabras = _norm(q)[:MAX_BUSQUEDA].split()
    if palabras:
        filas = [f for f in filas
                 if all(p in _norm(f"{f[C_NOMBRE] or ''} {f[C_MARCA] or ''} {f[C_CODIGO] or ''}") for p in palabras)]
    previos = []
    for a in anteriores[:SEMANAS_DE_PRECIO - 1]:
        previos.append({f[C_CODIGO]: (f[C_PRECIO], f[C_MONEDA]) for f in (a or {}).get("productos") or []
                        if isinstance(f, list) and len(f) == len(COLUMNAS)} if a else None)
    puestos = (al_dia or {}).get("precios") or {}

    def item(f) -> dict:
        semanas = [f[C_PRECIO]] + [((p or {}).get(f[C_CODIGO]) or (None, None))[0] if p is not None else None
                                   for p in previos]
        antes = (previos[0] or {}).get(f[C_CODIGO]) if previos else None
        hoy = puestos.get(f[C_CODIGO])
        return {
            "codigo": f[C_CODIGO], "nombre": f[C_NOMBRE] or "", "marca": f[C_MARCA] or "",
            "subseccion": f[C_SUB] or "", "moneda": f[C_MONEDA] or "", "precios": semanas,
            "precio_lista": f[C_LISTA], "disponible": f[C_DISPONIBLE] or SIN_DATO, "link": f[C_LINK] or "",
            "cambio": cambio(f[C_PRECIO], f[C_MONEDA], antes[0], antes[1]) if antes else None,
            "al_dia": ({"precio": hoy[0], "precio_lista": hoy[1], "moneda": hoy[2], "disponible": hoy[3],
                        "hecho": hoy[4]} if isinstance(hoy, list) and len(hoy) >= 5 else None),
        }
    items = [item(f) for f in filas]
    if orden == "nombre":
        items.sort(key=lambda x: _norm(x["nombre"]))
    elif orden == "precio":
        items.sort(key=lambda x: (x["precios"][0] is None, x["precios"][0] or 0))
    else:  # «cambio»: lo que más cambió primero (para arriba o para abajo), después por nombre
        items.sort(key=lambda x: (x["cambio"] is None or x["cambio"] == 0, -abs(x["cambio"] or 0), _norm(x["nombre"])))
    total = len(items)
    paginas = max(1, -(-total // POR_PAGINA))
    pagina = max(1, min(int(pagina or 1), paginas))
    return {"total": total, "pagina": pagina, "paginas": paginas, "por_pagina": POR_PAGINA,
            "productos": items[(pagina - 1) * POR_PAGINA: pagina * POR_PAGINA]}


# ── Leer el Storage (con caché) ───────────────────────────────────────────────

_cache: dict[str, tuple[float, object]] = {}
_archivos: OrderedDict[str, tuple[float, object]] = OrderedDict()


def olvidar() -> None:
    _cache.clear()
    _archivos.clear()


def _de_cache(clave: str):
    x = _cache.get(clave)
    return x[1] if x and time.monotonic() - x[0] < _VIGENCIA_CACHE else None


def _almacen():
    from app.services import precios_semana  # noqa: PLC0415

    return precios_semana.almacen()


def semanas_guardadas(almacen=None) -> list[str]:
    """Las semanas con catálogo, de la más vieja a la más nueva (caché de 10 minutos)."""
    if (en_cache := _de_cache("semanas")) is not None:
        return en_cache
    lista = fechas((almacen or _almacen()).listar(PREFIJO))
    _cache["semanas"] = (time.monotonic(), lista)
    return lista


def leer_indice(fecha: str, almacen=None) -> dict | None:
    clave = f"indice:{fecha}"
    if (en_cache := _de_cache(clave)) is not None:
        return en_cache
    indice = (almacen or _almacen()).leer_json(clave_indice(fecha))
    if isinstance(indice, dict):
        _cache[clave] = (time.monotonic(), indice)
    return indice


def leer_al_dia_indice(fecha: str, almacen=None) -> dict:
    """Lo puesto al día de una semana (sin caché: cambia a mitad de semana)."""
    datos = (almacen or _almacen()).leer_json(clave_al_dia_indice(fecha))
    return datos if isinstance(datos, dict) else {}


def leer_seccion(fecha: str, seccion: str, cadena: str, almacen=None) -> dict | None:
    """El archivo de una sección de una cadena, con caché (los de una semana no cambian; se guardan
    los últimos _MAX_ARCHIVOS_EN_CACHE)."""
    clave = clave_seccion(fecha, seccion, cadena)
    x = _archivos.get(clave)
    if x and time.monotonic() - x[0] < _VIGENCIA_CACHE:
        _archivos.move_to_end(clave)
        return x[1]
    datos = de_gzip((almacen or _almacen()).leer(clave))
    if isinstance(datos, dict):
        _archivos[clave] = (time.monotonic(), datos)
        while len(_archivos) > _MAX_ARCHIVOS_EN_CACHE:
            _archivos.popitem(last=False)
    return datos


def leer_al_dia(fecha: str, cadena: str, almacen=None) -> dict | None:
    datos = (almacen or _almacen()).leer_json(clave_al_dia(fecha, cadena))
    return datos if isinstance(datos, dict) else None


def _vista(seccion: str, cadenas_tuyas: list[str]) -> dict:
    """Bloqueante: lee el Storage."""
    a = _almacen()
    semanas = semanas_guardadas(a)[-SEMANAS_EN_PANTALLA:]
    indices = [leer_indice(f, a) for f in semanas]
    al_dia = leer_al_dia_indice(semanas[-1], a) if semanas else {}
    return armar_vista([i for i in indices if i], seccion, cadenas_tuyas, al_dia)


async def vista(seccion: str, cadenas_tuyas: list[str]) -> dict:
    return {**await asyncio.to_thread(_vista, seccion, cadenas_tuyas), "en_curso": corriendo(), "ultimo": ultimo()}


def _productos(seccion: str, cadena: str, q: str, orden: str, pagina: int) -> dict | None:
    """Bloqueante: lee el Storage. None si esa cadena no tiene esa sección esta semana."""
    a = _almacen()
    semanas = semanas_guardadas(a)
    if not semanas:
        return None
    fecha = semanas[-1]
    indice = leer_indice(fecha, a) or {}
    datos = (indice.get("cadenas") or {}).get(cadena)
    if not datos:
        return None
    actual = leer_seccion(fecha, seccion, cadena, a)
    if actual is None:
        return None
    anteriores = [leer_seccion(f, seccion, cadena, a) for f in reversed(semanas[-SEMANAS_DE_PRECIO:-1])]
    al_dia = leer_al_dia(fecha, cadena, a)
    armado = armar_productos(actual, anteriores, al_dia, seccion, q, orden, pagina)
    return {"fecha": fecha, "semanas": [fecha] + list(reversed(semanas[-SEMANAS_DE_PRECIO:-1])),
            "seccion": seccion, "cadena": cadena, "sucursal": datos.get("sucursal_nombre") or "", **armado}


async def productos(seccion: str, cadena: str, q: str = "", orden: str = "cambio", pagina: int = 1) -> dict | None:
    return await asyncio.to_thread(_productos, seccion, cadena, q, orden, pagina)


# ── Guardar lo puesto al día (lo usa el trabajo aparte) ───────────────────────

def guardar_al_dia(almacen, fecha: str, cadena: str, seccion: str, precios: dict, hecho: str, pedidos: int) -> dict:
    """Suma lo puesto al día de una sección de una cadena: los precios (código → [precio, precio sin
    descuento, moneda, disponible]) y en el índice de la semana, cuándo y cuántos. Devuelve lo del índice."""
    datos = leer_al_dia(fecha, cadena, almacen) or {"cadena": cadena, "fecha": fecha, "precios": {}}
    datos.setdefault("precios", {}).update({k: [*v[:4], hecho] for k, v in precios.items()})
    almacen.guardar_json(clave_al_dia(fecha, cadena), datos)
    indice = leer_al_dia_indice(fecha, almacen)
    con_precio = sum(1 for v in precios.values() if _numero(v[0]) is not None)
    resumen = {"hecho": hecho, "pedidos": pedidos, "con_precio": con_precio,
               "no_aparecen": sum(1 for v in precios.values() if v[3] == NO_APARECE)}
    de_la_cadena = indice.setdefault(slug(cadena), {"cadena": cadena, "secciones": {}})
    de_la_cadena.setdefault("secciones", {})[seccion] = resumen
    almacen.guardar_json(clave_al_dia_indice(fecha), indice)
    return resumen


# ── Poner al día una sección a mitad de semana (en la API) ────────────────────

class NoSePuede(Exception):
    """No se puede poner al día ahora (con el código HTTP que corresponde)."""

    def __init__(self, motivo: str, codigo: int = 409):
        super().__init__(motivo)
        self.motivo = motivo
        self.codigo = codigo


_en_curso: dict = {}
_ultimo: dict = {}
_tareas: set[asyncio.Task] = set()


def corriendo() -> dict | None:
    return dict(_en_curso) if _en_curso else None


def ultimo() -> dict | None:
    return dict(_ultimo) if _ultimo else None


def _hora(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).astimezone(_UY).strftime("%H:%M")
    except (TypeError, ValueError):
        return ""


def otro_trabajo() -> str | None:
    """Si el servidor ya está con algo pesado: la corrida de los lunes, la de las campañas u otro
    trabajo aparte (el chequeo diario). No se encola detrás: se pide de nuevo en un rato."""
    from app.core import aparte  # noqa: PLC0415
    from app.services import campanas_competencia, precios_semana  # noqa: PLC0415

    if precios_semana.corriendo():
        return "los precios de la competencia de la semana"
    if campanas_competencia.corriendo():
        return "las campañas de la competencia"
    return aparte.ocupado()


def por_que_no(indice: dict | None, al_dia: dict, seccion: str, cadena: str, ahora: datetime) -> NoSePuede | None:
    """Por qué no se puede poner al día esa sección de esa cadena, o None si se puede. Pura."""
    datos = ((indice or {}).get("cadenas") or {}).get(cadena)
    if not datos or not ((datos.get("secciones") or {}).get(seccion) or [0])[0]:
        return NoSePuede(f"{cadena} no tiene productos de {seccion} en el catálogo de esta semana.", 404)
    if como_se_pone_al_dia(datos.get("tienda") or cadena) is None:
        return NoSePuede(f"{cadena} se pone al día solo los lunes: no se puede consultar de a un producto.", 422)
    hecho = (((al_dia.get(slug(cadena)) or {}).get("secciones") or {}).get(seccion) or {}).get("hecho")
    if hecho:
        try:
            cuando = datetime.fromisoformat(hecho)
        except ValueError:
            cuando = None
        if cuando and ahora - cuando < timedelta(seconds=ESPERA_ENTRE_S):
            desde = cuando + timedelta(seconds=ESPERA_ENTRE_S)
            return NoSePuede(f"Ya se puso al día a las {_hora(hecho)}. Se puede de nuevo desde las "
                             f"{desde.astimezone(_UY).strftime('%H:%M')}.", 429)
    return None


def _preparar(seccion: str, cadena: str) -> dict:
    """Bloqueante: la semana, el índice y lo puesto al día. NoSePuede si no se puede."""
    a = _almacen()
    olvidar()
    semanas = semanas_guardadas(a)
    if not semanas:
        raise NoSePuede("Todavía no hay catálogo: se arma con el scrapeo de los lunes.", 404)
    fecha = semanas[-1]
    indice = leer_indice(fecha, a)
    motivo = por_que_no(indice, leer_al_dia_indice(fecha, a), seccion, cadena, datetime.now(timezone.utc))
    if motivo:
        raise motivo
    datos = indice["cadenas"][cadena]
    return {"fecha": fecha, "seccion": seccion, "cadena": cadena, "tienda": datos.get("tienda") or cadena,
            "sucursal": datos.get("sucursal")}


async def pedir_al_dia(seccion: str, cadena: str, por: str) -> dict:
    """Lanza en segundo plano la puesta al día de una sección de una cadena. NoSePuede si no se puede."""
    if _en_curso:
        raise NoSePuede(f"Ya se está poniendo al día {_en_curso.get('seccion')} de {_en_curso.get('cadena')}. "
                        "Probá cuando termine.")
    if (otro := otro_trabajo()):
        raise NoSePuede(f"Ahora el servidor está con {otro}. Probá en un rato.")
    entrada = await asyncio.to_thread(_preparar, seccion, cadena)
    if _en_curso:  # otro pedido llegó mientras se leía el Storage
        raise NoSePuede("Ya se está poniendo al día otra sección. Probá cuando termine.")
    _en_curso.update({"seccion": seccion, "cadena": cadena, "inicio": datetime.now(_UY).isoformat(timespec="seconds"),
                      "metodo": como_se_pone_al_dia(entrada["tienda"])})
    logger.info("catalogo: poner al día %s de %s (%s)", seccion, cadena, por)
    tarea = asyncio.create_task(_correr(entrada))
    _tareas.add(tarea)
    tarea.add_done_callback(_tareas.discard)
    return corriendo() or {}


async def _correr(entrada: dict) -> None:
    from app.core import aparte  # noqa: PLC0415

    resultado: dict = {}
    try:
        async with aparte.turno(NOMBRE_DEL_TRABAJO):
            r = await aparte.correr(NOMBRE_DEL_TRABAJO, TRABAJO, entrada, tope_s=TOPE_S)
        resultado = r.get("resultado") or {}
        ok = bool(r.get("ok"))
        error = "" if ok else ("se pasó del tope y se cortó" if r.get("codigo") is None else "no terminó bien")
    except Exception as e:  # noqa: BLE001
        logger.warning("catalogo: la puesta al día no se pudo lanzar (%s)", type(e).__name__)
        ok, error = False, "no se pudo lanzar"
    finally:
        fin = datetime.now(_UY).isoformat(timespec="seconds")
        _ultimo.clear()
        _ultimo.update({"seccion": entrada["seccion"], "cadena": entrada["cadena"], "fin": fin})
        _en_curso.clear()
        olvidar()
    _ultimo.update({"ok": ok, "error": error, **{k: resultado.get(k) for k in
                                                ("pedidos", "con_precio", "no_aparecen", "sin_respuesta", "quedaron")}})
