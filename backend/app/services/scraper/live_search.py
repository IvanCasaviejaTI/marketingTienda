"""
live_search.py — búsqueda en vivo de UN producto en todas las cadenas, sin
pasar por la base de datos. Golpea las mismas APIs que el scraper masivo,
pero filtradas por término y en todas las sucursales en paralelo.

Reusa los parsers de cada módulo (_parse_node, _parse_product_is, _parse_prices)
para no duplicar lógica de normalización — solo cambia CÓMO se piden los datos
(filtrado por término en vez de paginar el catálogo completo).

Cadenas con búsqueda por keyword real:
  - Ta-Ta:      GraphQL "term"        — 15 sucursales en paralelo.
  - El Dorado:  VTEX IS "query"       — 17 sucursales en paralelo.
  - GDU:        REST "Name" (param no documentado, descubierto por prueba) —
                catálogo filtrado + precios de TODAS las sucursales en una sola
                tanda de llamadas (la API de precios ya devuelve todas las
                sucursales por producto, no hace falta iterar una por una).
  - FarmaShop:  Magento 2 GraphQL — precio único, sin sucursales.
  - Botiga:     Magento 2 GraphQL (mismo servidor que FarmaShop, store_view 22).
  - Mosca:      Magento 2 GraphQL, un solo dominio (07/12/2026).
  - Pigalle:    Magento 2 GraphQL, como Mosca (09/12/2026; antes, su
                autocompletar, que no trae el SKU).
  - Farmacity:  VTEX Intelligent Search, como El Dorado pero sin sucursales
                (07/12/2026).
  - Fenicio (DIMM, Stienda, Zona Tecno, AMV, San Roque, El Clon, Divino): el
                autocompletar de la tienda, pocos productos por término (en
                San Roque, con el precio de la ficha de cada uno).
  - Super en Casa: la API de Scanntech (muchos supermercados, cada uno con
                sus locales), en SUPERENCASA_LOCALES_EN_VIVO locales en
                paralelo (09/12/2026).
  - Sodimac:    la API de búsqueda de su página (Falabella), una página de 40
                (09/12/2026).

Los precios, los mismos que muestra la web (Ivan, 09/12/2026: «lo más
importante es que los precios correspondan realmente a los precios que se
muestran en la web»): el código de cada producto y su precio salen de lo mismo
que lee el scrapeo de los lunes (scripts/scrapeo_total.py), y cada lunes un
control compara los dos (scripts/verificar_precios.py).

«No lo tiene» no es lo mismo que «falló» (Ivan, 03/12/2026: Valentina tiene
que darse cuenta de que tuvo un error y decirlo). Desde ese día, una cadena
que no contestó levanta FallaDeCadena (con el porqué) en vez de devolver una
lista vacía: una lista vacía quiere decir que el sitio contestó y no tiene el
producto. Una sucursal suelta que falla no tumba la cadena; si fallan todas,
sí. Quien junta las cadenas (buscar_todas_con_fallas, el stream) las devuelve
aparte, y app/services/soporte_cadenas.py las anota para el Escuadrón Lechuza.
"""

import html
import json
import logging
import os
import re
import threading
import time
import urllib.parse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests as _requests
from rapidfuzz import fuzz as _fuzz

from . import cotizaciones
from . import eldorado_rest as eldorado
from . import gdu_rest as gdu
from . import tata_graphql as tata
from .adapters import NO, SI, SIN_DATO, ProductRecord, disponible_schema

log = logging.getLogger(__name__)

_DATA_DIR = Path(os.environ.get("SCRAPER_DATA_DIR", "/tmp/scraper"))

# ── Cuando una cadena no contesta ─────────────────────────────────────────────

# El porqué, en palabras de la pantalla (lo dicen Valentina, Don Tino y la
# lista de Buscar precios: «FarmaShop no respondió: no contestó a tiempo»).
MOTIVOS = {
    "no_existe": "su página no existe (el sitio está caído para todos)",
    "tiempo":    "no contestó a tiempo",
    "bloqueo":   "no deja entrar al servidor de la plataforma",
    "caido":     "su sitio está dando error",
    "cambio":    "cambió cómo muestra los productos",
    "conexion":  "no se pudo conectar",
    "error":     "dio un error",
    "pais":      "no deja entrar a servidores de fuera de Uruguay, como el de la plataforma",
}
# Lo que no se arregla desde el código: un dominio que no existe más, o un sitio
# que no deja entrar desde fuera de Uruguay (Super en Casa, el 10/12/2026). No
# abre pedido al Escuadrón; Valentina lo explica y no promete un arreglo.
DE_AFUERA = frozenset({"no_existe", "pais"})
# Las que no dejan entrar al servidor se dicen así, con el nombre adelante y sin «no
# respondió»: «Electrohogar no deja entrar al servidor de la plataforma». Ivan, 29/12/2026:
# las pantallas dicen la verdad, nunca «0 resultados» ni «OK».
NO_DEJA_ENTRAR = frozenset({"bloqueo", "pais"})


def frase_de_falla(nombre: str, tipo: str, motivo: str | None = None) -> str:
    """La falla de una cadena en una frase, sin punto final: «Electrohogar no deja entrar al
    servidor de la plataforma» o «FarmaShop no respondió: no contestó a tiempo»."""
    motivo = motivo or MOTIVOS.get(tipo, MOTIVOS["error"])
    return f"{nombre} {motivo}" if tipo in NO_DEJA_ENTRAR else f"{nombre} no respondió: {motivo}"

_SIN_RESOLVER = ("nameresolution", "name or service not known", "getaddrinfo failed",
                 "nodename nor servname", "failed to resolve", "no address associated",
                 "temporary failure in name resolution")


class FallaDeCadena(Exception):
    """La cadena no contestó (no es «no tiene el producto»). `tipo` es una
    clave de MOTIVOS; `detalle`, lo técnico, corto y sin la consulta de la URL
    (en GDU trae códigos de productos)."""

    def __init__(self, tipo: str, detalle: str = ""):
        self.tipo = tipo if tipo in MOTIVOS else "error"
        self.detalle = _limpiar_detalle(detalle)
        super().__init__(f"{self.tipo}: {self.detalle}" if self.detalle else self.tipo)

    @property
    def motivo(self) -> str:
        return MOTIVOS[self.tipo]

    @property
    def de_afuera(self) -> bool:
        return self.tipo in DE_AFUERA

    def frase(self, nombre: str) -> str:
        """Lo que dicen las pantallas (frase_de_falla), con el nombre de la cadena."""
        return frase_de_falla(nombre, self.tipo, self.motivo)

    def como_dict(self, cadena: str | None = None) -> dict:
        d = {"tipo": self.tipo, "motivo": self.motivo, "de_afuera": self.de_afuera, "detalle": self.detalle}
        if cadena:
            d["cadena"] = cadena
        return d


def _limpiar_detalle(texto) -> str:
    # Sin la consulta de las URL (lo que se buscó, códigos de productos).
    texto = re.sub(r"\?[^\s'\"()]*", "", str(texto or ""))
    return " ".join(texto.split())[:200]


def falla_de(exc: BaseException) -> FallaDeCadena:
    """Qué tipo de falla es una excepción de requests (o de lo que sea)."""
    if isinstance(exc, FallaDeCadena):
        return exc
    texto = str(exc)
    bajo = texto.lower()
    if isinstance(exc, _requests.exceptions.HTTPError) and exc.response is not None:
        codigo = exc.response.status_code
        if codigo in (401, 403, 429, 451):
            return FallaDeCadena("bloqueo", f"HTTP {codigo}")
        if codigo >= 500:
            return FallaDeCadena("caido", f"HTTP {codigo}")
        return FallaDeCadena("cambio", f"HTTP {codigo}")
    if isinstance(exc, _requests.exceptions.Timeout) or "timed out" in bajo or "timeout" in bajo:
        return FallaDeCadena("tiempo", texto)
    if any(s in bajo for s in _SIN_RESOLVER):
        return FallaDeCadena("no_existe", texto)
    if isinstance(exc, _requests.exceptions.ConnectionError) or "connection" in bajo:
        return FallaDeCadena("conexion", texto)
    if "rate limit" in bajo:
        return FallaDeCadena("bloqueo", texto)
    if isinstance(exc, (ValueError, KeyError, TypeError, AttributeError, IndexError)):
        # JSON que no se puede leer o un campo que no está: el sitio cambió.
        return FallaDeCadena("cambio", f"{type(exc).__name__}: {texto}")
    return FallaDeCadena("error", f"{type(exc).__name__}: {texto}")


def _falla_de_todas(errores: list, total: int) -> "FallaDeCadena | None":
    """Si fallaron TODOS los pedidos de una cadena de varias sucursales, la
    falla (la más repetida); si contestó alguna, None: la cadena anduvo."""
    if not errores or len(errores) < total:
        return None
    fallas = [falla_de(e) for e in errores]
    tipos = [f.tipo for f in fallas]
    tipo = max(sorted(set(tipos)), key=tipos.count)
    return next(f for f in fallas if f.tipo == tipo)


_GDU_MAX_PAGES = 20  # tope de seguridad: 20 páginas x 100 = 2000 productos por término
_MIN_SCORE     = 55.0  # threshold mínimo de relevancia (0-100)


# ── Cuántas búsquedas a la vez, y la búsqueda liviana ─────────────────────────
# Ivan (09/12/2026): «Buscar gemelos» tiró el servidor dos veces (Render: 512 MB
# y 0,1 de CPU; si /health no contesta en 5 s, lo reinicia). Un pedido buscaba
# 3 frases en 19 cadenas a la vez, cada cadena con sus propios hilos (15
# sucursales de Ta-Ta, 17 de El Dorado…): cientos de conexiones y de respuestas
# abiertas juntas. Desde ese día:
# - Nunca hay más de BUSQUEDAS_A_LA_VEZ búsquedas de una cadena andando en todo
#   el proceso (una búsqueda = un término en una cadena), vengan de donde vengan
#   (gemelos, Buscar precios, el chat con Valentina, parecidos): las demás esperan su turno.
# - La búsqueda «liviana» (la de gemelos) usa pocos hilos adentro de cada cadena
#   (HILOS_LIVIANA) y en GDU junta enseguida las 72 sucursales de un producto en
#   un registro (ver buscar_gdu). Buscar precios sigue con todas las sucursales.
BUSQUEDAS_A_LA_VEZ = 4
# Con 3, las 17 sucursales de El Dorado eran 6 vueltas de pedidos (13 s); cada
# hilo de más pesa poco desde que hay un solo contexto TLS (app/core/contexto_tls.py).
HILOS_LIVIANA = 5
# «Buscar pares de una lista de SKUs» (09/12/2026) busca producto tras producto
# durante horas: de los BUSQUEDAS_A_LA_VEZ turnos, una tanda así usa como mucho
# TANDA_A_LA_VEZ, y cuando busca una persona (Buscar precios, «Buscar gemelos»
# a mano) se corre a un lado (ver _Turnos).
TANDA_A_LA_VEZ = 2
# Entre una búsqueda de una persona y la siguiente hay un hueco de milisegundos
# (una suelta su turno y la próxima todavía no lo pidió): si la tanda se mete
# ahí, la persona busca con la mitad de los turnos. Medido el 09/12/2026: un
# «Buscar gemelos» que solo tardaba 45 s, con una tanda andando tardó 125 s.
# Por eso la tanda espera este rato después de la última búsqueda de una persona.
GRACIA_PERSONAS = 2.0


class _Turnos:
    """Los BUSQUEDAS_A_LA_VEZ turnos de todo el proceso, con las personas
    primero. Una tanda (`tanda`) tiene como mucho TANDA_A_LA_VEZ a la vez y,
    mientras una persona busca (y `gracia` segundos después), se corre a un
    lado: no empieza búsquedas nuevas y las que andaban terminan. Así una
    persona espera como mucho a que terminen las que ya andaban, nunca a la
    cola de la tanda, y enseguida tiene todos los turnos. `parada()`: cuánto
    estuvo la tanda a un lado, para que su reloj no corra mientras tanto
    (relacionados.reloj_de_tanda)."""

    def __init__(self, total: int, de_tanda: int, gracia: float = GRACIA_PERSONAS):
        self.total, self.de_tanda, self.gracia = total, de_tanda, gracia
        self._cond = threading.Condition()
        self.en_uso = 0            # turnos tomados (de todos)
        self.en_uso_tanda = 0      # de esos, los de una tanda
        self.personas = 0          # búsquedas de personas, con turno o esperándolo
        self.personas_esperando = 0
        self._hasta = 0.0          # la tanda sigue a un lado hasta acá (la gracia)
        self._parada = 0.0         # segundos a un lado, sin contar la vez de ahora
        self._parada_desde: float | None = None

    def _a_un_lado(self, ahora: float) -> bool:
        """Si la tanda está a un lado; si ya no, cierra la vez que terminó."""
        if self.personas or ahora < self._hasta:
            return True
        if self._parada_desde is not None:
            self._parada += self._hasta - self._parada_desde
            self._parada_desde = None
        return False

    def parada(self) -> float:
        with self._cond:
            ahora = time.monotonic()
            self._a_un_lado(ahora)
            return self._parada + (ahora - self._parada_desde if self._parada_desde is not None else 0.0)

    def _sale_una_persona(self) -> None:
        self.personas -= 1
        if not self.personas:
            self._hasta = time.monotonic() + self.gracia

    def tomar(self, tanda: bool = False) -> None:
        with self._cond:
            if tanda:
                while True:
                    ahora = time.monotonic()
                    if self._a_un_lado(ahora):
                        # Hasta que salga la última persona, o hasta que pase la gracia.
                        self._cond.wait(None if self.personas else self._hasta - ahora)
                    elif self.en_uso >= self.total or self.en_uso_tanda >= self.de_tanda:
                        self._cond.wait()
                    else:
                        break
                self.en_uso_tanda += 1
            else:
                ahora = time.monotonic()
                self._a_un_lado(ahora)
                if self._parada_desde is None:
                    self._parada_desde = ahora
                self.personas += 1
                self.personas_esperando += 1
                try:
                    while self.en_uso >= self.total:
                        self._cond.wait()
                except BaseException:
                    self._sale_una_persona()
                    self._cond.notify_all()   # la tanda que esperaba a esta persona sigue
                    raise
                finally:
                    self.personas_esperando -= 1
            self.en_uso += 1

    def soltar(self, tanda: bool = False) -> None:
        with self._cond:
            self.en_uso -= 1
            if tanda:
                self.en_uso_tanda -= 1
            else:
                self._sale_una_persona()
            self._cond.notify_all()


_turnos = _Turnos(BUSQUEDAS_A_LA_VEZ, TANDA_A_LA_VEZ)
# Si la búsqueda que corre en este hilo es la liviana (lo pone _con_turno).
_modo = threading.local()


def _es_liviana() -> bool:
    return bool(getattr(_modo, "liviana", False))


def _hilos(cuantos: int) -> int:
    """Los hilos para los pedidos de adentro de una cadena: `cuantos`, o
    HILOS_LIVIANA como mucho en la búsqueda liviana."""
    return max(1, min(cuantos, HILOS_LIVIANA) if _es_liviana() else cuantos)


def _con_turno(fn, args: tuple, liviana: bool = False, tanda: bool = False):
    """Corre la búsqueda de una cadena cuando hay turno (BUSQUEDAS_A_LA_VEZ;
    la de una tanda, con los suyos: ver _Turnos)."""
    _turnos.tomar(tanda)
    try:
        _modo.liviana = liviana
        try:
            return fn(*args)
        finally:
            _modo.liviana = False
    finally:
        _turnos.soltar(tanda)


def _es_codigo(term: str) -> bool:
    """True si el término es puramente numérico — barcode EAN o SKU interno."""
    return term.strip().isdigit()


def solo_el_del_numero(term: str, records: list[ProductRecord]) -> list[ProductRecord]:
    """Con un número, si alguno es justo ese (su número en la cadena o su
    código de barras), solo esos. Los buscadores de Ta-Ta y El Dorado traen
    también los que tienen el número adentro del suyo («166» trae el 165735,
    el 166864…): eran cientos, todos con relevancia 100 (Ivan, 07/12/2026)."""
    if not _es_codigo(term):
        return records
    t = term.strip()
    exactos = [r for r in records if str(r.sku or "") == t or str(r.barcode or "") == t]
    return exactos or records


def score_match(nombre: str, term: str) -> float:
    """Relevancia 0–100 entre búsqueda y nombre de producto.

    Combina token_set_ratio (insensible al orden de palabras, útil cuando distintos
    supers nombran el mismo producto diferente) con cobertura de tokens (% de las
    palabras del término que aparecen en el nombre). Un resultado necesita ≥55 para
    no ser descartado.

    Nota: cuando el término mezcla una marca con una palabra de categoría genérica
    que no aparece literalmente en el nombre del producto (ej. "celular samsung" vs.
    "Samsung Galaxy A57 5G", que no dice "celular"), este puntaje no alcanza para
    distinguir eso de un falso positivo real de otra categoría (ej. "Auriculares
    Samsung Galaxy Buds") — ambos dan el mismo score porque a los dos les "falta"
    la misma palabra. Exigir que todas las palabras estén presentes literalmente
    rechaza los dos casos por igual (probado y descartado); arreglarlo bien
    requeriría cruzar contra la categoría real del producto, que no todos los
    adapters exponen.
    """
    n = (nombre or "").lower().strip()
    t = (term  or "").lower().strip()
    if not n or not t:
        return 0.0
    if t in n:
        return 100.0
    tsr = _fuzz.token_set_ratio(t, n)
    palabras = [w for w in t.split() if len(w) >= 3]
    if not palabras:
        return float(tsr)
    cobertura = sum(
        1 for p in palabras
        if _fuzz.partial_ratio(p, n) >= 80
    ) / len(palabras)
    return round(tsr * 0.55 + cobertura * 100 * 0.45, 1)


# ── Ta-Ta ─────────────────────────────────────────────────────────────────────

def _tata_search_url(term: str, region_id: str, first: int = 20) -> str:
    facets = [
        {"key": "channel", "value": f'{{"salesChannel":"4","regionId":"{region_id}"}}'},
        {"key": "locale", "value": "es-uy"},
    ]
    variables = {
        "first": first, "after": "0", "sort": "score_desc",
        "term": term, "selectedFacets": facets,
    }
    qs = urllib.parse.quote(json.dumps(variables))
    return f"https://www.tata.com.uy/api/graphql?operationName=ProductsQuery&variables={qs}"


def _tata_get(url: str) -> dict:
    """Un intento, como tata._fetch(retries=1, fast_fail=True), pero que dice
    por qué falló (tata._fetch devuelve None y se pierde el motivo)."""
    r = tata._SESSION.get(url, timeout=5)
    r.raise_for_status()
    return r.json()


def buscar_tata(term: str) -> list[ProductRecord]:
    records: list[ProductRecord] = []
    errores: list[BaseException] = []
    lock = threading.Lock()

    def _una(sucursal: dict):
        url = _tata_search_url(term, sucursal["region_id"])
        try:
            data = _tata_get(url)
        except Exception as exc:
            with lock:
                errores.append(exc)
            return
        search = (data.get("data") or {}).get("search") or {}
        edges = (search.get("products") or {}).get("edges") or []
        parsed = []
        for e in edges:
            d = tata._parse_node(e["node"], sucursal)
            score = 100.0 if _es_codigo(term) else score_match(d["nombre"], term)
            if score < _MIN_SCORE:
                continue
            parsed.append(ProductRecord(
                tienda=d["tienda"],
                nombre=d["nombre"],
                precio=d["precio"],
                precio_lista=d["precio_lista"],
                moneda=d["moneda"],
                sku=d["sku"],
                barcode=d["barcode"],
                marca=d["marca"],
                categoria=None,
                url=d["url"],
                sucursal_id=d["sucursal_id"],
                sucursal_nombre=d["sucursal_nombre"],
                relevancia=score,
            ))
        with lock:
            records.extend(parsed)

    with ThreadPoolExecutor(max_workers=_hilos(len(tata.SUCURSALES))) as ex:
        list(ex.map(_una, tata.SUCURSALES))

    falla = _falla_de_todas(errores, len(tata.SUCURSALES))
    if falla:
        raise falla
    return solo_el_del_numero(term, records)


# ── El Dorado ─────────────────────────────────────────────────────────────────

def buscar_eldorado(term: str) -> list[ProductRecord]:
    records: list[ProductRecord] = []
    errores: list[BaseException] = []
    lock = threading.Lock()

    def _una(sucursal: dict):
        try:
            r = eldorado._get(eldorado._IS_URL, {
                "query":                term,
                "count":                20,
                "locale":               "es-UY",
                "from":                 0,
                "to":                   19,
                "regionId":             sucursal["region_id"],
                "hideUnavailableItems": "false",
            }, timeout=5, fast_fail=True)
            data = r.json()
        except Exception as exc:
            log.warning("ElDorado live: %s falló — %s", sucursal["nombre"], exc)
            with lock:
                errores.append(exc)
            return
        parsed = []
        for raw in data.get("products") or []:
            rec = eldorado._parse_product_is(raw, sucursal)
            if rec is None:
                continue
            score = 100.0 if _es_codigo(term) else score_match(rec.nombre, term)
            if score < _MIN_SCORE:
                continue
            parsed.append(replace(rec, relevancia=score))
        with lock:
            records.extend(parsed)

    with ThreadPoolExecutor(max_workers=_hilos(len(eldorado.SUCURSALES))) as ex:
        list(ex.map(_una, eldorado.SUCURSALES))

    falla = _falla_de_todas(errores, len(eldorado.SUCURSALES))
    if falla:
        raise falla
    return solo_el_del_numero(term, records)


# ── Farmacity (VTEX, sin sucursales) ──────────────────────────────────────────
# Farmacia y perfumería, ~6.200 productos, un solo precio para todo el país y
# en pesos (07/12/2026). Su buscador es el mismo de El Dorado (VTEX Intelligent
# Search) y sus productos traen los mismos campos: se leen con el mismo parser
# (eldorado_rest.registros_vtex). Su robots.txt solo cierra /busca/.

FARMACITY_BASE = "https://www.farmacity.com.uy"


def registros_farmacity(raw: dict) -> list[ProductRecord]:
    """Un producto de Farmacity (del buscador o del catálogo) como un registro
    por SKU, con el skuId como SKU (el chequeo diario pide por skuId)."""
    return eldorado.registros_vtex(raw, "Farmacity", FARMACITY_BASE, sku_del_item=True)


def buscar_farmacity(term: str) -> list[ProductRecord]:
    try:
        r = _requests.get(
            f"{FARMACITY_BASE}/_v/api/intelligent-search/product_search/",
            params={"query": term, "count": 30, "from": 0, "to": 29, "locale": "es-UY",
                    "hideUnavailableItems": "false"},
            headers=_UA_HEADERS,
            timeout=8,
        )
        r.raise_for_status()
        productos = r.json().get("products") or []
    except Exception as exc:
        log.warning("Farmacity: error buscando '%s' — %s", term, exc)
        raise falla_de(exc) from exc

    records: list[ProductRecord] = []
    for raw in productos:
        for rec in registros_farmacity(raw):
            score = 100.0 if _es_codigo(term) else score_match(rec.nombre or "", term)
            if score >= _MIN_SCORE:
                records.append(replace(rec, relevancia=score))
    # El mismo buscador de El Dorado: «166» trae también el 1660, el 1667…
    return solo_el_del_numero(term, records)


# ── GDU (Disco / Devoto / Géant) ───────────────────────────────────────────────

# La búsqueda liviana (la de gemelos): los precios de GDU vienen de todas las
# sucursales juntas (~72 por producto, ~27 KB de respuesta por producto), así
# que «detergente dosificador» eran 302 productos, 3 respuestas de ~3 MB y
# 24.302 registros (medido el 09/12/2026). En la liviana se piden los
# GDU_PRODUCTOS_LIVIANA más parecidos al término, de a GDU_LOTE_LIVIANO, hasta
# GDU_PAGINAS_LIVIANA páginas del catálogo por palabra, y cada lote se junta
# enseguida en un registro por producto (juntar_por_producto).
GDU_PAGINAS_LIVIANA = 8
GDU_PRODUCTOS_LIVIANA = 100
GDU_LOTE_LIVIANO = 50


def juntar_por_producto(records: list[ProductRecord]) -> list[ProductRecord]:
    """Un registro por producto y cadena, con en cuántas sucursales está
    (`sucursales`): el de la sucursal de referencia (la que sigue una lista
    relacionada, precio_por_sucursal.referencia_de) si lo tiene cargado; si
    no, el del precio más repetido (si empatan, la sucursal de número más
    bajo), como elige relacionados.agrupar. El precio de cada sucursal no se
    pierde: el selector de la tarjeta lo pide en vivo (precio_por_sucursal)."""
    from app.services.precio_por_sucursal import referencia_de

    grupos: dict[tuple, list[ProductRecord]] = {}
    for r in records:
        grupos.setdefault((r.tienda, r.sku), []).append(r)
    salida = []
    for (tienda, _), filas in grupos.items():
        ref = referencia_de(tienda)
        elegido = next((r for r in filas if str(r.sucursal_id or "") == ref), None)
        if elegido is None:
            precios = Counter(r.precio for r in filas)
            mas_comun = precios.most_common(1)[0][0]
            elegido = min((r for r in filas if r.precio == mas_comun), key=lambda r: str(r.sucursal_id or ""))
        salida.append(replace(elegido, sucursales=len({r.sucursal_id for r in filas if r.sucursal_id}) or 1))
    return salida


def buscar_gdu(term: str, cache_dir: Path = _DATA_DIR) -> list[ProductRecord]:
    liviana     = _es_liviana()
    jwt         = gdu._get_jwt(cache_dir)
    session     = gdu._build_session(jwt)
    branch_meta = gdu._load_branch_meta()

    product_ids:      list[str]             = []
    names:            dict[str, str]        = {}
    barcodes:         dict[str, str | None] = {}
    categorias:       dict[str, str | None] = {}
    seen_ids:         set[str]              = set()
    # Productos cuyo catálogo trae dynamicFields["FRONT_BACKEND|precioDolar"]
    # ="true" — la API de precios los devuelve igual en pesos crudos, sin
    # avisar; hay que reconvertirlos en gdu._parse_prices (ver ahí el porqué).
    precio_dolar_ids: set[str]              = set()
    # Las consultas al catálogo: si fallan todas, GDU no contestó (no es
    # «no lo tiene»).
    consultas = {"ok": 0, "errores": []}

    def _registrar_item(item: dict) -> None:
        pid = item["id"]
        if pid in seen_ids:
            return
        seen_ids.add(pid)
        desc = item.get("description", {})
        name = desc.get("name", pid)
        barcodes_list = item.get("barcodes") or []
        barcode = barcodes_list[0].get("barcode") if barcodes_list else None
        categoria = None
        for df in item.get("dynamicFields") or []:
            field_name = df.get("fieldName")
            if field_name == "FILTER|Categoría":
                categoria = df.get("fieldValue")
            elif field_name == "FRONT_BACKEND|precioDolar" and str(df.get("fieldValue")).lower() == "true":
                precio_dolar_ids.add(pid)
        product_ids.append(pid)
        names[pid]      = name
        barcodes[pid]   = barcode
        categorias[pid] = categoria

    def _buscar_param(param_name: str, param_value: str) -> None:
        page, total_pages = 1, None
        while True:
            try:
                r = gdu._llamar(
                    session, "GET",
                    f"{gdu._BASE_PRODS}/api/accounts/{gdu._ACCOUNT}/products",
                    params={"Page": page, "ItemsPerPage": gdu._PAGE_SIZE, "IsActive": True, param_name: param_value},
                )
                data = r.json()
            except Exception as exc:
                log.warning("GDU live: error buscando %s='%s' pág %d — %s", param_name, param_value, page, exc)
                consultas["errores"].append(exc)
                break
            consultas["ok"] += 1
            if total_pages is None:
                total_pages = min(data.get("totalPageCount", 1), GDU_PAGINAS_LIVIANA if liviana else _GDU_MAX_PAGES)
            for item in data.get("items", []):
                _registrar_item(item)
            if page >= total_pages:
                break
            page += 1

    term_clean = term.strip()
    if _es_codigo(term_clean):
        # Término numérico: podría ser un product ID de GDU (ej: "110025")
        # El endpoint SSE ya resolvió barcode → nombre antes de llegar aquí,
        # así que lo más probable es que sea un ID interno de GDU.
        try:
            r = gdu._llamar(
                session, "GET",
                f"{gdu._BASE_PRODS}/api/accounts/{gdu._ACCOUNT}/products/{term_clean}",
            )
            _registrar_item(r.json())
        except Exception:
            pass
        # Ivan (03/12/2026), «Solo este producto»: Valentina busca el EAN en
        # cada cadena, y como ID de GDU no aparece nunca. La API filtra por
        # código de barras con «Barcodes» (comprobado: 7730197003661 → «Refresco
        # COCA COLA Light 2 L Retornable»; «Barcode», en singular, lo ignora y
        # devuelve el catálogo entero).
        if not product_ids:
            _buscar_param("Barcodes", term_clean)
        if not product_ids:
            _buscar_param("Name", term_clean)
    else:
        # Búsqueda por nombre: OR de cada palabra significativa
        palabras = [w for w in term_clean.split() if w.isalpha() and len(w) >= 3] or [term_clean]
        for palabra in palabras:
            _buscar_param("Name", palabra)

    if consultas["ok"] == 0 and consultas["errores"]:
        raise falla_de(consultas["errores"][-1])

    # Filtrar por relevancia ANTES del batch de precios — cada llamada de precios
    # cuesta una request a la API de GDU; descartar irrelevantes aquí ahorra tiempo.
    if not _es_codigo(term_clean):
        puntajes = {pid: score_match(names.get(pid, ""), term_clean) for pid in product_ids}
        product_ids = [pid for pid in product_ids if puntajes[pid] >= _MIN_SCORE]
        if liviana and len(product_ids) > GDU_PRODUCTOS_LIVIANA:
            # Los más parecidos (si empatan, los primeros), en el orden de siempre.
            quedan = set(sorted(product_ids, key=lambda pid: -puntajes[pid])[:GDU_PRODUCTOS_LIVIANA])
            product_ids = [pid for pid in product_ids if pid in quedan]

    # Solo se pide la cotización si de verdad hay algún producto en dólares en
    # este batch — la gran mayoría de búsquedas no la necesita. Es la del sitio,
    # lista por lista (gdu_rest.tasas_gdu).
    tasas = gdu.tasas_gdu(cache_dir) if precio_dolar_ids else None

    api_records: list[ProductRecord] = []
    lote = GDU_LOTE_LIVIANO if liviana else gdu._PRICE_BATCH
    for i in range(0, len(product_ids), lote):
        batch = product_ids[i:i + lote]
        price_records = gdu._get_prices_batch(session, batch)
        if liviana:
            del_lote: list[ProductRecord] = []
            gdu._parse_prices(
                price_records, names, barcodes, categorias, branch_meta, del_lote,
                precio_dolar_ids=precio_dolar_ids, tasas=tasas,
            )
            del price_records
            api_records.extend(juntar_por_producto(del_lote))
            continue
        gdu._parse_prices(
            price_records, names, barcodes, categorias, branch_meta, api_records,
            precio_dolar_ids=precio_dolar_ids, tasas=tasas,
        )

    # Deduplicar por (product_id, cadena, sucursal): solo protege contra un
    # duplicado literal de la MISMA sucursal (si la API llegara a repetir un
    # registro), nunca colapsa sucursales distintas aunque compartan precio —
    # mostrar el precio real de CADA sucursal es el objetivo del comparador,
    # no un detalle a esconder.
    dedup: dict[tuple, ProductRecord] = {}
    for r in api_records:
        key = (r.sku, r.tienda, r.sucursal_id)
        dedup.setdefault(key, r)
    # Limpiar URL: quitar ?sc= porque el precio en el website depende de la sesión
    # del usuario (sucursal seleccionada), no del parámetro URL. Un link con ?sc=119
    # muestra el mismo precio que sin él si la sesión del usuario tiene otra tienda.
    # La URL limpia abre el producto correctamente; el precio de la sesión es el real.
    api_records = [
        replace(r, url=r.url.split("?")[0] if r.url else r.url)
        for r in dedup.values()
    ]

    # Asignar score de relevancia a cada record (nombres vienen del catálogo, ya disponibles)
    scored: list[ProductRecord] = []
    for r in api_records:
        s = 100.0 if _es_codigo(term_clean) else score_match(r.nombre or "", term_clean)
        scored.append(replace(r, relevancia=s))
    api_records = scored

    return api_records


# ── FarmaShop / Botiga (Magento 2 GraphQL) ────────────────────────────────────

_MAGENTO_QUERY = """
query Search($search: String!, $pageSize: Int!, $currentPage: Int!) {
  products(search: $search, pageSize: $pageSize, currentPage: $currentPage) {
    total_count
    items {
      name
      sku
      price_range {
        minimum_price {
          final_price   { value currency }
          regular_price { value }
        }
      }
      url_key
    }
  }
}
"""

_MAGENTO_HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
}
_MAGENTO_PAGE_SIZE = 50
_MAGENTO_MAX       = 300

_FARMASHOP_BASE = "https://tienda.farmashop.com.uy"
_BOTIGA_BASE    = "https://botiga.farmashop.com.uy"
_MOSCA_BASE     = "https://www.mosca.com.uy"
_MAGENTO_VERIFY_WORKERS = 8
# FarmaShop y Botiga son dos tiendas («store view») del mismo Magento y el mismo
# GraphQL contesta en los dos dominios. Sin el header «Store» contesta como
# FarmaShop (store «default», raíz 2) en cualquiera de los dos; con
# «Store: botiga_view», como Botiga: su raíz (48001, «Botiga_Base»), su árbol de
# categorías (Novedades, Electrobelleza, Hogar…) y sus links en
# botiga.farmashop.com.uy (visto el 09/12/2026 en su storeConfig y en la página,
# que dice «storeId 22»). Lo usa el scrapeo de los lunes (scrapeo_total.py).
BOTIGA_STORE    = "botiga_view"

# Cómo termina el link de un producto en cada Magento: FarmaShop y Botiga,
# «<url_key>.html»; Pigalle y Mosca, sin el «.html» (con él da 404: Pigalle lo
# vio la corrida de productos relacionados del 03/12/2026, Mosca el 07/12/2026).
MAGENTO_SUFIJO = {"Pigalle": "", "Mosca": ""}


def sufijo_magento(tienda: str) -> str:
    return MAGENTO_SUFIJO.get(tienda, ".html")

# Headers para requests GET simples (WooCommerce/Shopify/DIMM/Fama) — sin
# Content-Type: algunos WAF (Wordfence en WooCommerce) bloquean con 403 un GET
# que trae Content-Type: application/json, por parecer tráfico no-browser.
_UA_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
}


def moneda_magento(precio: dict | None) -> str:
    """La moneda de un precio de Magento (FarmaShop, Botiga, Pigalle): el
    GraphQL la dice en `final_price { value currency }` («UYU», «USD»). Sin
    el dato, pesos, que es en lo que publican hoy (verificado el 07/12/2026)."""
    return str((precio or {}).get("currency") or "").strip().upper() or "UYU"


# Mosca muestra cada producto en su moneda («U$S 249» un auricular, «$ 690» un
# cuaderno), pero su GraphQL dice «UYU» en todos: el número es el que se ve y
# la moneda está en el atributo «currency» del producto (USD o UYU), que solo
# se lee con custom_attributesV2 (07/12/2026). Pedirlo cuesta: 500 productos
# tardan ~34 s en vez de 4, y la búsqueda de «cuaderno» (209 resultados), 39 s
# en vez de 16. Por eso se pide aparte, por código (MAGENTO_MONEDAS), en
# paralelo.
MAGENTO_ATRIBUTO_MONEDA = {"Mosca": "currency"}
MAGENTO_ATRIBUTOS = ("custom_attributesV2(filters: {used_in_product_listing: true}) "
                     "{ items { code ... on AttributeSelectedOptions { selected_options { value } } } }")
MAGENTO_MONEDAS = """
query Monedas($skus: [String], $pageSize: Int!) {
  products(filter: {sku: {in: $skus}}, pageSize: $pageSize) { items { sku %s } }
}
"""
_MAGENTO_MONEDAS_LOTE = 50


def campos_moneda_magento(tienda: str) -> str:
    """Lo que se le suma a `items { … }` para saber la moneda de cada producto
    (nada, salvo en Mosca)."""
    return MAGENTO_ATRIBUTOS if tienda in MAGENTO_ATRIBUTO_MONEDA else ""


def moneda_del_atributo(item: dict, tienda: str) -> str | None:
    """La moneda que dice el atributo del producto (Mosca), o None si no vino."""
    codigo = MAGENTO_ATRIBUTO_MONEDA.get(tienda)
    for atributo in ((item.get("custom_attributesV2") or {}).get("items") or []) if codigo else []:
        if atributo.get("code") == codigo:
            for opcion in atributo.get("selected_options") or []:
                valor = str(opcion.get("value") or "").strip().upper()
                if valor in ("UYU", "USD"):
                    return valor
    return None


def _monedas_en_vivo(base_url: str, tienda: str, skus: list[str]) -> dict[str, str | None]:
    """La moneda de cada SKU (Mosca), de a 50 por consulta y en paralelo. Si
    no contesta ninguna consulta, es una falla de la cadena."""
    consulta = MAGENTO_MONEDAS % campos_moneda_magento(tienda)
    lotes = [skus[i:i + _MAGENTO_MONEDAS_LOTE] for i in range(0, len(skus), _MAGENTO_MONEDAS_LOTE)]
    monedas: dict[str, str | None] = {}
    errores: list[Exception] = []

    def uno(lote: list[str]) -> None:
        try:
            r = _requests.post(f"{base_url}/graphql", headers=_MAGENTO_HEADERS, timeout=10,
                               json={"query": consulta, "variables": {"skus": lote, "pageSize": len(lote)}})
            r.raise_for_status()
            for it in ((r.json().get("data") or {}).get("products") or {}).get("items") or []:
                monedas[it.get("sku")] = moneda_del_atributo(it, tienda)
        except Exception as exc:
            log.warning("%s: no se supo la moneda de %d productos — %s", tienda, len(lote), exc)
            errores.append(exc)

    with ThreadPoolExecutor(max_workers=_hilos(min(len(lotes), 6) or 1)) as ex:
        list(ex.map(uno, lotes))
    if lotes and len(errores) == len(lotes):
        raise falla_de(errores[0])
    return monedas


def moneda_magento_item(item: dict, tienda: str) -> str:
    """La moneda de un producto de Magento: en Mosca, la de su atributo; en
    las demás (o si el atributo no vino), la del precio (moneda_magento)."""
    precio = ((item.get("price_range") or {}).get("minimum_price") or {}).get("final_price")
    return moneda_del_atributo(item, tienda) or moneda_magento(precio)


def _resolver_url_magento(
    url_key: str,
    base_primario: str, tienda_primaria: str,
    base_alternativo: str, tienda_alternativa: str,
) -> tuple[str, str]:
    """
    FarmaShop y Botiga comparten el mismo backend Magento (mismo store_code
    "default" en /graphql, catálogo idéntico) pero cada producto solo resuelve
    como página real en UNO de los dos dominios — no hay ninguna señal en la
    respuesta de GraphQL para saber cuál (categories vuelve vacío siempre).
    Se verifica en vivo con un HEAD corto y, si el dominio primario da 404,
    se asume que vive en el alternativo (sin verificarlo también, para no
    duplicar la latencia — es mejor esfuerzo, no garantía).

    Devuelve (url, tienda_real) — tienda_real distingue de la cadena bajo la
    que el producto quedó listado cuando el link termina apuntando a la otra.
    """
    candidato = f"{base_primario}/{url_key}.html"
    try:
        r = _requests.head(candidato, headers=_UA_HEADERS, timeout=4, allow_redirects=True)
        if r.status_code == 200:
            return candidato, tienda_primaria
    except Exception:
        pass
    return f"{base_alternativo}/{url_key}.html", tienda_alternativa


def _buscar_magento(
    term: str,
    base_url: str, tienda_nombre: str,
    base_alternativo: str | None = None, tienda_alternativa: str | None = None,
    paginas: int | None = None,
) -> list[ProductRecord]:
    """La búsqueda del GraphQL de un Magento 2. Sin `base_alternativo` (Mosca,
    Pigalle: un solo dominio) el link sale directo del url_key, sin
    verificarlo; con él (FarmaShop y Botiga) se resuelve en cuál de los dos abre.
    `paginas`: cuántas páginas de 50 como mucho (vienen por relevancia).

    Con un número, el producto que tiene justo ese SKU va con relevancia 100
    (su nombre no lo dice), y si está, solo él (solo_el_del_numero): «Buscar
    gemelos» busca así el número de la ficha de cada cadena. Un GraphQL que
    contesta con errores y sin productos no contestó: no es «no lo tiene»."""
    records: list[ProductRecord] = []
    url_keys: list[str] = []
    current_page = 1
    numero = term.strip() if _es_codigo(term) else None

    while len(records) < _MAGENTO_MAX:
        payload = {
            "query": _MAGENTO_QUERY,
            "variables": {"search": term, "pageSize": _MAGENTO_PAGE_SIZE, "currentPage": current_page},
        }
        try:
            r = _requests.post(
                f"{base_url}/graphql",
                json=payload,
                headers=_MAGENTO_HEADERS,
                timeout=8,
            )
            r.raise_for_status()
            data = r.json()
        except Exception as exc:
            log.warning("magento %s: error en página %d — %s", tienda_nombre, current_page, exc)
            if current_page == 1:
                raise falla_de(exc) from exc
            break

        products = (data.get("data") or {}).get("products") or {}
        if data.get("errors") and not products:
            # Pigalle contestaba así («Internal server error») cuando su
            # buscador estaba roto: antes salía como que no tenía nada.
            log.warning("magento %s: el GraphQL contestó con errores en la página %d", tienda_nombre, current_page)
            if current_page == 1:
                raise FallaDeCadena("cambio", f"GraphQL: {str(data['errors'])[:150]}")
            break
        total    = products.get("total_count", 0)
        items    = products.get("items") or []
        if not items:
            break

        for item in items:
            nombre_item = html.unescape(item.get("name") or "")
            score = score_match(nombre_item, term)
            if numero and str(item.get("sku") or "") == numero:
                score = 100.0
            if score < _MIN_SCORE:
                continue

            mp          = (item.get("price_range") or {}).get("minimum_price") or {}
            final_price = (mp.get("final_price") or {}).get("value")
            reg_price   = (mp.get("regular_price") or {}).get("value")
            if not final_price:
                continue

            records.append(ProductRecord(
                tienda          = tienda_nombre,
                nombre          = nombre_item,
                precio          = final_price,
                precio_lista    = reg_price if reg_price and reg_price > (final_price or 0) else None,
                moneda          = moneda_magento(mp.get("final_price")),
                sku             = item.get("sku"),
                barcode         = None,
                marca           = None,
                categoria       = None,
                url             = base_url,  # placeholder — se resuelve en paralelo más abajo
                sucursal_id     = None,
                sucursal_nombre = None,
                relevancia      = score,
            ))
            url_keys.append(item.get("url_key") or "")

        if len(records) >= total or (paginas and current_page >= paginas):
            break
        current_page += 1

    if not records:
        return records

    if numero:
        # Con un número, si alguno es justo ese SKU, solo ese (solo_el_del_numero).
        exactos = [i for i, r in enumerate(records) if str(r.sku or "") == numero]
        if exactos:
            records, url_keys = [records[i] for i in exactos], [url_keys[i] for i in exactos]

    if tienda_nombre in MAGENTO_ATRIBUTO_MONEDA:
        # Mosca: la moneda de cada producto, aparte. Sin saberla, no va: un
        # precio en dólares que sale como pesos es peor que uno que falta.
        monedas = _monedas_en_vivo(base_url, tienda_nombre, [r.sku for r in records])
        juntos = [(replace(r, moneda=monedas[r.sku]), uk) for r, uk in zip(records, url_keys) if monedas.get(r.sku)]
        records, url_keys = [r for r, _ in juntos], [uk for _, uk in juntos]

    if base_alternativo is None:
        sufijo = sufijo_magento(tienda_nombre)
        return [replace(rec, url=f"{base_url}/{uk}{sufijo}" if uk else base_url)
                for rec, uk in zip(records, url_keys)]

    # Resolver URLs en paralelo — cada HEAD es independiente y con timeout corto,
    # así que un lote de N productos no cuesta N veces la latencia de a uno.
    with ThreadPoolExecutor(max_workers=_hilos(_MAGENTO_VERIFY_WORKERS)) as ex:
        resueltos = list(ex.map(
            lambda uk: _resolver_url_magento(uk, base_url, tienda_nombre, base_alternativo, tienda_alternativa)
                       if uk else (base_url, tienda_nombre),
            url_keys,
        ))
    records = [
        replace(rec, url=url, tienda_real=(tienda_real if tienda_real != rec.tienda else None))
        for rec, (url, tienda_real) in zip(records, resueltos)
    ]

    return records


def buscar_farmashop(term: str) -> list[ProductRecord]:
    return _buscar_magento(term, _FARMASHOP_BASE, "FarmaShop", _BOTIGA_BASE, "Botiga")


def buscar_botiga(term: str) -> list[ProductRecord]:
    return _buscar_magento(term, _BOTIGA_BASE, "Botiga", _FARMASHOP_BASE, "FarmaShop")


def buscar_mosca(term: str) -> list[ProductRecord]:
    """Mosca (papelería, juguetería, libros, regalos y tecnología): Magento 2
    con el GraphQL abierto; cada producto en su moneda (MAGENTO_ATRIBUTO_MONEDA).
    Su robots.txt no deja pedir links con «?»: el GraphQL va por POST, como el
    de FarmaShop."""
    return _buscar_magento(term, _MOSCA_BASE, "Mosca")


# ── Pigalle (Magento 2) ────────────────────────────────────────────────────────
# Hasta el 09/12/2026 la búsqueda en vivo usaba su autocompletar
# (/search/ajax/suggest/), porque el products() de su GraphQL contestaba
# «Internal server error» a cualquier búsqueda o filtro. Ese autocompletar no
# trae el SKU (solo el id interno de Magento, otro número): el scrapeo de los
# lunes, que lee el GraphQL por categoría, guardaba el SKU (32887 en «ELITE
# PAÑUELOS FACIAL CUBO PREMIUM TRIPLE HOJA 60 uni.») y la búsqueda nada, así
# que el chequeo diario nunca encontraba lo que se cargó del scrapeo (Ivan,
# 09/12/2026: «que los precios correspondan realmente a los precios que se
# muestran en la web»). Probado ese día: el GraphQL ya busca bien (products
# (search:), 2 a 3 s por página de 50) y trae el mismo SKU y el mismo precio
# que el scrapeo; también acepta las 10 búsquedas por SKU juntas del chequeo
# en lote (por_codigo.py). Si un día vuelve a fallar, queda el autocompletar
# (sin SKU: el chequeo lo encuentra por el nombre). Una página sola, los 50
# más parecidos: el autocompletar traía 5 en ~5 s, y con «shampoo» (507) las
# 6 páginas de 50 tardarían 15 s.
_PIGALLE_BASE = "https://www.pigalle.com.uy"
_PIGALLE_PAGINAS = 1
# data-price-amount aparece antes o después de data-price-type según el caso
# (con/sin "Special Price") -- el lookahead no consume, así que matchea el
# atributo sin depender de en qué orden vengan los dos dentro del <span>.
_PIGALLE_FINAL_PRICE_RE = re.compile(r'<span\b(?=[^>]*data-price-type="finalPrice")[^>]*\bdata-price-amount="([\d.]+)"')
_PIGALLE_OLD_PRICE_RE = re.compile(r'<span\b(?=[^>]*data-price-type="oldPrice")[^>]*\bdata-price-amount="([\d.]+)"')


def buscar_pigalle(term: str) -> list[ProductRecord]:
    """El GraphQL, como FarmaShop y Mosca: el SKU y el precio de lo mismo que
    lee el scrapeo de los lunes. Si no contesta, su autocompletar."""
    try:
        return _buscar_magento(term, _PIGALLE_BASE, "Pigalle", paginas=_PIGALLE_PAGINAS)
    except FallaDeCadena as falla:
        log.warning("Pigalle: el GraphQL no contestó (%s), busco con el autocompletar", falla)
        try:
            return _pigalle_sugerencias(term)
        except FallaDeCadena:
            raise falla from None


def _pigalle_sugerencias(term: str) -> list[ProductRecord]:
    """El autocompletar de Pigalle (~5 productos, sin SKU). precio = finalPrice;
    precio_lista = oldPrice cuando hay descuento activo. Se ignora a propósito
    el precio "scotia" que trae el HTML (descuento de un medio de pago
    específico, no un precio de lista/oferta general comparable con el resto de
    las cadenas)."""
    records: list[ProductRecord] = []
    try:
        r = _requests.get(
            f"{_PIGALLE_BASE}/search/ajax/suggest/",
            params={"q": term},
            headers=_UA_HEADERS,
            timeout=8,
        )
        r.raise_for_status()
        items = r.json()
    except Exception as exc:
        log.warning("Pigalle: error buscando '%s' — %s", term, exc)
        raise falla_de(exc) from exc

    for item in items or []:
        if item.get("type") != "product":
            continue
        nombre_item = html.unescape(item.get("title") or "")
        score = 100.0 if _es_codigo(term) else score_match(nombre_item, term)
        if score < _MIN_SCORE:
            continue

        price_html = item.get("price") or ""
        m_final = _PIGALLE_FINAL_PRICE_RE.search(price_html)
        if not m_final:
            continue
        m_old = _PIGALLE_OLD_PRICE_RE.search(price_html)

        records.append(ProductRecord(
            tienda          = "Pigalle",
            nombre          = nombre_item,
            precio          = float(m_final.group(1)),
            precio_lista    = float(m_old.group(1)) if m_old else None,
            sku             = None,
            barcode         = None,
            marca           = None,
            categoria       = None,
            url             = item.get("url") or _PIGALLE_BASE,
            sucursal_id     = None,
            sucursal_nombre = None,
            relevancia      = score,
            moneda          = "UYU",
        ))

    return records


# ── Utilidades de precio en formato uruguayo (miles con punto, decimales con coma) ──

def _parse_precio_uy(raw: str) -> float | None:
    """Convierte '1.149,00' o '1.158' a float. Sin separador de miles también funciona."""
    if not raw:
        return None
    limpio = raw.strip().replace(".", "").replace(",", ".")
    try:
        return float(limpio)
    except ValueError:
        return None


# ── WooCommerce (Electrohogar) ─────────────────────────────────────────────────

def _buscar_woocommerce(term: str, base_url: str, tienda_nombre: str) -> list[ProductRecord]:
    records: list[ProductRecord] = []
    try:
        # Sin headers custom a propósito: el WAF (Wordfence) de estos sitios devuelve
        # 403 ante un UA de Chrome sin el resto de headers típicos de un browser real
        # (Accept, Sec-Ch-Ua, etc.), pero deja pasar el UA default de requests.
        r = _requests.get(
            f"{base_url}/wp-json/wc/store/products",
            params={"search": term, "per_page": 30},
            timeout=8,
        )
        r.raise_for_status()
        try:
            items = r.json()
        except ValueError as exc:
            raise _falla_sin_json(r) from exc
    except Exception as exc:
        log.warning("woocommerce %s: error buscando '%s' — %s", tienda_nombre, term, exc)
        raise falla_de(exc) from exc

    for item in items or []:
        score = score_match(html.unescape(item.get("name") or ""), term)
        if score < _MIN_SCORE:
            continue
        rec = registro_woocommerce(item, tienda_nombre, base_url)
        if rec is not None:
            records.append(replace(rec, relevancia=score))

    return records


# Electrohogar está en SiteGround (su cabecera «Host-Header»), que a veces, en vez de los
# productos, le contesta a un servidor con su verificación anti-robots: un 202 con una
# página que lleva a «/.well-known/sgcaptcha/». Eso es lo que veía la plataforma del 03/12 al
# 05/12/2026 y desde el 10/12/2026 («JSONDecodeError … char 0»), mientras desde una PC y desde
# servidores de 8 países la misma consulta daba los productos: no cambió el sitio, no nos dejó
# entrar. No se esquiva (skill soporte-scrapeo): se dice bien y se espera.
# Desde por lo menos el 21/12/2026 (el 15/12 todavía andaba) se lo contesta al servidor de la
# plataforma siempre, mientras desde una PC en Uruguay anda: Ivan, 29/12/2026, sale de la búsqueda
# en vivo como Super en Casa (DESDE_LA_OFICINA).
_VERIFICACION_ANTI_ROBOTS = ("sgcaptcha", "captcha", "challenge-platform", "just a moment")


def _falla_sin_json(r) -> "FallaDeCadena":
    """Qué pasó cuando una API de productos contesta algo que no es JSON: su verificación
    anti-robots (bloqueo) o, si no, otra cosa (cambio). El detalle dice qué llegó."""
    tipo_contenido = (r.headers.get("Content-Type") or "sin tipo").split(";")[0].strip()
    cuerpo = (r.text or "")[:4000].lower()
    if r.status_code == 202 or any(m in cuerpo for m in _VERIFICACION_ANTI_ROBOTS):
        return FallaDeCadena("bloqueo", f"HTTP {r.status_code} {tipo_contenido}: una verificación anti-robots "
                                        "en vez de los productos")
    return FallaDeCadena("cambio", f"HTTP {r.status_code} {tipo_contenido}: no vino JSON")


def registro_woocommerce(item: dict, tienda: str, base_url: str) -> ProductRecord | None:
    """Un producto de la Store API de WooCommerce (de la búsqueda o del chequeo
    en lote por id, por_codigo.py) como registro; None si no tiene precio. El
    código, como el scrapeo de los lunes (bajar_woocommerce): su SKU o, si no
    tiene, su id. Electrohogar no carga SKU (viene "") y hasta el 09/12/2026 la
    búsqueda daba None: el chequeo diario no encontraba nada del scrapeo."""
    prices = item.get("prices") or {}
    raw_price   = prices.get("price")
    raw_regular = prices.get("regular_price")
    if not raw_price:
        return None
    minor = prices.get("currency_minor_unit", 2)
    precio       = float(raw_price) / (10 ** minor)
    precio_lista = float(raw_regular) / (10 ** minor) if raw_regular and raw_regular != raw_price else None
    return ProductRecord(
        tienda          = tienda,
        nombre          = html.unescape(item.get("name") or ""),
        precio          = precio,
        precio_lista    = precio_lista,
        sku             = item.get("sku") or (str(item["id"]) if item.get("id") else None),
        url             = item.get("permalink") or base_url,
        moneda          = prices.get("currency_code") or "USD",
    )


def disponible_woocommerce(item: dict) -> tuple[str, str | None]:
    """(disponible, detalle) de un producto de la Store API de WooCommerce. «no» si no tiene stock
    (`is_in_stock`) o si la página no deja comprarlo (`is_purchasable` falso: sale «Leer más» en vez
    de «Añadir al carrito»); el detalle, lo que dice la página («Sin existencias», «Disponible para
    reserva»: se compra por encargo, y es «si»). Medido en Electrohogar el 30/12/2026: de 300, 255
    para reserva, 35 en stock y 10 sin existencias o sin botón de compra."""
    if "is_in_stock" not in item and "is_purchasable" not in item:
        return SIN_DATO, None
    texto = html.unescape(str((item.get("stock_availability") or {}).get("text") or "")).strip() or None
    if item.get("is_purchasable") is False:
        return NO, "no se puede comprar en la web"
    if item.get("is_in_stock") is False:
        return NO, texto or "sin existencias"
    return SI, texto


ELECTROHOGAR_BASE = "https://electrohogar.uy"


def buscar_electrohogar(term: str) -> list[ProductRecord]:
    return _buscar_woocommerce(term, ELECTROHOGAR_BASE, "Electrohogar")


# ── Shopify (Cover Company) ─────────────────────────────────────────────────────

def como_muestra_covercompany(precio: float, lista: float | None) -> tuple[float, float | None, str]:
    """CoverCompany vende en pesos (su API y su carrito), pero su página muestra
    todo en dólares de entrada (USD 29,00 una funda de $ 1.189; se puede pasar a
    pesos con un botón): los pesos divididos por la cotización de su tema
    (cotizaciones.tasa). Sin cotización, en pesos."""
    tasa = cotizaciones.tasa("CoverCompany")
    if not tasa:
        return precio, lista, "UYU"
    return cotizaciones.a_dolares(precio, tasa), cotizaciones.a_dolares(lista, tasa), "USD"


COVERCOMPANY_BASE = "https://covercompany.com.uy"
# Los productos de una búsqueda se leen todos a la vez (su buscador da 10 como mucho): una sola vuelta de
# pedidos más, no dos (medido el 09/12/2026, con una red de ~4 s por pedido: 20 s con 5 a la vez).
_SHOPIFY_HILOS = 10


def registros_shopify(prod: dict, tienda: str, base: str) -> list[ProductRecord]:
    """Un producto de Shopify (de /products.json o de /products/<handle>.json)
    como un registro por variante, con lo que muestra la página: el código de la
    variante (su SKU o, si no tiene, su id), «Producto - Variante» de nombre (sin
    la variante si es la única, «Default Title»), su precio y el tachado si es
    mayor. Lo usan el scrapeo de los lunes (scrapeo_total.bajar_shopify), la
    búsqueda en vivo y el chequeo diario: el mismo número y el mismo precio en
    los tres (Ivan, 09/12/2026). En CoverCompany, en dólares, como los muestra
    su página (como_muestra_covercompany). Si se puede comprar, el `available`
    de la variante (131 de 797 agotadas en CoverCompany, el 30/12/2026)."""
    url = f"{base}/products/{prod.get('handle')}"
    registros: list[ProductRecord] = []
    for v in prod.get("variants") or []:
        try:
            precio = float(v.get("price"))
        except (TypeError, ValueError):
            continue
        sku = v.get("sku") or (str(v["id"]) if v.get("id") else None)
        if not sku:
            continue
        try:
            lista = float(v.get("compare_at_price")) if v.get("compare_at_price") else None
        except (TypeError, ValueError):
            lista = None
        lista = lista if lista and lista > precio else None
        titulo = prod.get("title") or ""
        if v.get("title") and v["title"].lower() != "default title":
            titulo = f"{titulo} - {v['title']}"
        moneda = "UYU"
        if tienda == "CoverCompany":
            precio, lista, moneda = como_muestra_covercompany(precio, lista)
        disponible = v.get("available")
        registros.append(ProductRecord(
            tienda=tienda, url=url, nombre=titulo, precio=precio, precio_lista=lista, moneda=moneda,
            sku=str(sku), marca=prod.get("vendor") or None, categoria=prod.get("product_type") or None,
            disponible=SIN_DATO if disponible is None else (SI if disponible else NO),
        ))
    return registros


def _producto_shopify(base: str, handle: str) -> dict | None:
    """Un producto de Shopify con todas sus variantes (/products/<handle>.json);
    None si no existe más."""
    r = _requests.get(f"{base}/products/{handle}.json", headers=_UA_HEADERS, timeout=8)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json().get("product")


def buscar_covercompany(term: str) -> list[ProductRecord]:
    """El buscador de la tienda (/search/suggest.json) da los productos sin sus
    variantes: cada uno se lee entero (/products/<handle>.json, en paralelo)
    para dar lo mismo que el scrapeo de los lunes, un registro por variante con
    su SKU (registros_shopify). Hasta el 09/12/2026 iba un registro por
    producto, con el número del producto (9090466087125, «Case Silicona Wave
    Para Iphone 13 Pro»), que no es ninguno de los del scrapeo (el SKU de cada
    color: 23485 el CREMA), y el chequeo diario no encontraba lo que se cargó
    del scrapeo. Los colores de un producto pueden tener otro precio (131 de
    2.137 productos el 08/12/2026)."""
    try:
        r = _requests.get(
            f"{COVERCOMPANY_BASE}/search/suggest.json",
            params={"q": term, "resources[type]": "product", "resources[limit]": 10},
            headers=_UA_HEADERS,
            timeout=8,
        )
        r.raise_for_status()
        data = r.json()
    except Exception as exc:
        log.warning("CoverCompany: error buscando '%s' — %s", term, exc)
        raise falla_de(exc) from exc

    products = ((data.get("resources") or {}).get("results") or {}).get("products") or []
    candidatos = []
    for item in products:
        score = score_match(item.get("title") or "", term)
        if item.get("handle") and score >= _MIN_SCORE:
            candidatos.append((item["handle"], score))
    if not candidatos:
        return []

    def uno(par):
        handle, score = par
        try:
            prod = _producto_shopify(COVERCOMPANY_BASE, handle)
        except Exception as exc:
            return [], exc
        regs = registros_shopify(prod, "CoverCompany", COVERCOMPANY_BASE) if prod else []
        return [replace(rec, relevancia=score) for rec in regs], None

    with ThreadPoolExecutor(max_workers=_hilos(min(len(candidatos), _SHOPIFY_HILOS))) as ex:
        resultados = list(ex.map(uno, candidatos))
    errores = [e for _, e in resultados if e is not None]
    if len(errores) == len(candidatos):
        raise falla_de(errores[0])
    if errores:
        log.warning("CoverCompany: %d de %d productos no se pudieron leer — %s", len(errores), len(candidatos), errores[0])
    return [rec for regs, _ in resultados for rec in regs]


def producto_covercompany(url: str, tienda: str = "CoverCompany") -> list[ProductRecord]:
    """Las variantes del producto de un link de CoverCompany (…/products/<handle>),
    como las da registros_shopify (el chequeo diario lo lee directo del link)."""
    ruta = urllib.parse.urlsplit(url).path.rstrip("/")
    handle = ruta.split("/products/", 1)[1] if "/products/" in ruta else ""
    if not handle or "/" in handle:
        return []
    prod = _producto_shopify(COVERCOMPANY_BASE, handle)
    return [replace(rec, relevancia=100.0) for rec in registros_shopify(prod, tienda, COVERCOMPANY_BASE)] if prod else []


# ── Fenicio: DIMM / Stienda / Zona Tecno / AMV / San Roque / El Clon / Divino ──
# Mismo backend (Fenicio, CDN f.fcdn.app) para todas estas tiendas. El typeahead
# "buscador-sugerencias" se encontró en el bundle JS minificado (Twitter
# Typeahead + Bloodhound) — no aparece en el HTML ni en ningún sitemap de
# búsqueda. Trae pocos productos por término (es un autocompletar: el
# 09/12/2026, 3 como mucho, aunque diga que hay 311).

_MONTO_RE   = re.compile(r'class="monto">([\d.,]+)<')
_MONEDA_RE  = re.compile(r'class="sim">([A-Z$]+)<')


def precio_fenicio(venta_html: str, lista_html: str = "") -> tuple[float, float | None, str] | None:
    """(precio, precio de lista, moneda) de los dos pedacitos de HTML de un
    precio de Fenicio («<span class="sim">USD</span> <span class="monto">2.590</span>»),
    o None si no hay precio. El de lista solo si es otro. La moneda: «$» y
    «UYU» son pesos; «USD», dólares (Divino muestra cada producto en la suya)."""
    precio_match = _MONTO_RE.search(venta_html or "")
    if not precio_match:
        return None
    precio = _parse_precio_uy(precio_match.group(1))
    if precio is None:
        return None
    lista_match  = _MONTO_RE.search(lista_html or "")
    precio_lista = _parse_precio_uy(lista_match.group(1)) if lista_match else None
    if precio_lista == precio:
        precio_lista = None
    moneda_match = _MONEDA_RE.search(venta_html or "")
    moneda = moneda_match.group(1) if moneda_match else "USD"
    moneda = "UYU" if moneda == "$" else moneda
    return precio, precio_lista, moneda


# Las tiendas cuyo buscador no muestra el precio para todos: en ellas el precio
# de cada producto que trae el autocompletar sale de su ficha (fenicio_ficha).
#
# San Roque (09/12/2026): su buscador (el autocompletar y el listado con «q=»)
# muestra los medicamentos con el precio de «Compra con receta» (mutualista o
# salud pública), no con el de todos. «Ginplus 500mg 10 Comprimidos» sale a
# $ 532 en la búsqueda y a $ 709 en su página y en el listado del catálogo (el
# que baja el scrapeo de los lunes); «Tilpam 20 Comprimidos», $ 409 y $ 545;
# «Canesten Spray 1% 40ml», $ 562 y $ 749. Es un 25 % menos, lo mismo que el
# descuento de las tarjetas Itaú que la página muestra al lado, y por eso
# parecía el de la tarjeta; pero el 532 es el `data-pricePriv` de la ficha (el
# de la receta), y en la búsqueda el de Itaú va aparte, sobre el 532 ($ 399).
# Ni el autocompletar ni el listado con «q=» traen otro campo con el 709. Ivan
# (09/12/2026): vale el que la web muestra para todos.
FENICIO_PRECIO_DE_LA_FICHA = frozenset({"SanRoque"})
_FENICIO_FICHA_HILOS = 6


def _buscar_dimm_stienda(term: str, base_url: str, tienda_nombre: str) -> list[ProductRecord]:
    """El autocompletar de una tienda Fenicio. El código del producto
    (`codVar`, el mismo «codigoCompleto» del listado del catálogo) va como SKU:
    así el chequeo diario encuentra lo que se relacionó con el catálogo de los
    lunes (07/12/2026). En FENICIO_PRECIO_DE_LA_FICHA (San Roque), el precio de
    cada uno sale de su ficha."""
    records: list[ProductRecord] = []
    try:
        r = _requests.get(
            f"{base_url}/ajax",
            params={"service": "buscador-sugerencias", "q": term},
            headers=_UA_HEADERS,
            timeout=8,
        )
        r.raise_for_status()
        data = r.json()
    except Exception as exc:
        log.warning("%s: error buscando '%s' — %s", tienda_nombre, term, exc)
        raise falla_de(exc) from exc

    for item in data.get("datos") or []:
        if item.get("t") != "a":  # "c" = categoría, "all" = resumen — solo interesan productos
            continue

        nombre_item = item.get("nom") or ""
        score = score_match(nombre_item, term)
        if score < _MIN_SCORE:
            continue

        precios = precio_fenicio(item.get("prV") or "", item.get("prL") or "")
        if precios is None:
            continue
        precio, precio_lista, moneda = precios

        records.append(ProductRecord(
            tienda          = tienda_nombre,
            nombre          = nombre_item,
            precio          = precio,
            precio_lista    = precio_lista,
            sku             = str(item["codVar"]) if item.get("codVar") else None,
            barcode         = None,
            marca           = None,
            categoria       = None,
            url             = item.get("url") or base_url,
            sucursal_id     = None,
            sucursal_nombre = None,
            relevancia      = score,
            moneda          = moneda,
        ))

    if records and tienda_nombre in FENICIO_PRECIO_DE_LA_FICHA:
        records = _con_el_precio_de_la_ficha(records, tienda_nombre)
    return records


def _con_el_precio_de_la_ficha(records: list[ProductRecord], tienda: str) -> list[ProductRecord]:
    """Cada producto del autocompletar con el precio de su ficha, en paralelo
    (el autocompletar trae 3 como mucho). El que no se pudo leer no va: un
    precio que no es el de la web es peor que uno que falta. Si no se pudo leer
    ninguno, la cadena no contestó."""
    def uno(rec: ProductRecord):
        try:
            de_la_ficha = next((f for f in ficha_fenicio(rec.url, tienda) if f.sku == rec.sku), None)
        except Exception as exc:
            return None, exc
        if de_la_ficha is None:
            return None, None
        return replace(rec, precio=de_la_ficha.precio, precio_lista=de_la_ficha.precio_lista,
                       moneda=de_la_ficha.moneda), None

    with ThreadPoolExecutor(max_workers=_hilos(min(len(records), _FENICIO_FICHA_HILOS))) as ex:
        resultados = list(ex.map(uno, records))
    errores = [e for _, e in resultados if e is not None]
    if errores and len(errores) == len(records):
        raise falla_de(errores[0])
    if errores:
        log.warning("%s: %d de %d fichas no se pudieron leer — %s", tienda, len(errores), len(records), errores[0])
    return [rec for rec, _ in resultados if rec is not None]


# Las Fenicio también se bajan enteras los lunes (scrapeo_total.bajar_fenicio, con FENICIO): estas tres
# desde el 07/12/2026, y DIMM, Stienda, Zona Tecno y AMV desde el 09/12/2026.
SANROQUE_BASE = "https://www.sanroque.com.uy"   # farmacia y perfumería, ~7.700
ELCLON_BASE   = "https://www.elclon.com.uy"     # bazar, hogar, limpieza, juguetes, ~11.900
DIVINO_BASE   = "https://www.divino.com.uy"     # hogar, muebles y electro, ~4.400; pesos y dólares

# Todas las Fenicio, con su dominio.
FENICIO = {
    "DIMM": "https://www.dimm.com.uy",
    "Stienda": "https://stienda.uy",
    "Zona Tecno": "https://www.zonatecno.com.uy",
    "AMV": "https://amvstore.com.uy",
    "SanRoque": SANROQUE_BASE,
    "ElClon": ELCLON_BASE,
    "Divino": DIVINO_BASE,
}


def buscar_dimm(term: str) -> list[ProductRecord]:
    return _buscar_dimm_stienda(term, FENICIO["DIMM"], "DIMM")


def buscar_stienda(term: str) -> list[ProductRecord]:
    return _buscar_dimm_stienda(term, FENICIO["Stienda"], "Stienda")


def buscar_zonatecno(term: str) -> list[ProductRecord]:
    return _buscar_dimm_stienda(term, FENICIO["Zona Tecno"], "Zona Tecno")


def buscar_amv(term: str) -> list[ProductRecord]:
    return _buscar_dimm_stienda(term, FENICIO["AMV"], "AMV")


def buscar_sanroque(term: str) -> list[ProductRecord]:
    return _buscar_dimm_stienda(term, SANROQUE_BASE, "SanRoque")


def buscar_elclon(term: str) -> list[ProductRecord]:
    return _buscar_dimm_stienda(term, ELCLON_BASE, "ElClon")


def buscar_divino(term: str) -> list[ProductRecord]:
    return _buscar_dimm_stienda(term, DIVINO_BASE, "Divino")


# El listado del catálogo de Fenicio (/catalogo?js=1&pag=N, lo que pide su
# botón «Ver más»): 12 productos por página (Divino, 16), con el total en
# data-totAbs. Cada producto trae, además del precio que se ve, un <input
# class="json"> con sus datos (código, nombre, categoría, marca, link y la
# moneda). Lo usa el scrapeo de los lunes (scrapeo_total.bajar_fenicio).
_FENICIO_TOTALES_RE = re.compile(r"data-tot='(\d+)'\s+data-totAbs='(\d+)'")
_FENICIO_ITEM_RE    = re.compile(r"<div class='it\s")
_FENICIO_JSON_RE    = re.compile(r'<input type="hidden" class="json"[^>]*value="([^"]*)"')
_FENICIO_VENTA_RE   = re.compile(r'<strong class="precio venta">(.*?)</strong>', re.S)
_FENICIO_LISTA_RE   = re.compile(r'<del class="precio lista">(.*?)</del>', re.S)
_FENICIO_LINK_RE    = re.compile(r'<a class="tit" href="([^"]+)"')
_FENICIO_PROD_RE    = re.compile(r"data-codProd='([^']*)'")
# Si se puede comprar: el data-disp del ítem («1» disponible). El «tieneStock» de sus datos no sirve
# en el listado: viene false en todos, también en lo que se vende (en la ficha, true).
_FENICIO_DISP_RE    = re.compile(r"^[^>]*\bdata-disp='(\d*)'")


def fenicio_listado(pagina: str, tienda: str) -> tuple[int | None, int | None, list[dict]]:
    """Una página del listado de Fenicio: (productos en esta página, total que
    dice publicar, productos). Cada producto es {"sku", "nombre", "marca",
    "categoria", "url", "precio", "precio_lista", "moneda", "disponible",
    "disponible_detalle"}; sin precio, con precio None (cuenta como visto, no
    como fila).

    Disponible, del data-disp del ítem: «1» es «si», «0» es «no» y sin él,
    «sin dato». Medido el 30/12/2026 en las siete (tres páginas de cada una):
    todos «1», el listado ya esconde lo agotado.

    El precio es el que se ve («precio venta»); el de lista, el tachado
    («precio lista»). Los descuentos por medio de pago (Itaú 25 %…, en
    «descuentosMDP») no cuentan: no son el precio para todos. La moneda, la de
    sus datos (`moneda.cod`, UYU o USD) o, si no está, la del símbolo. Ojo: es
    el listado del catálogo (sin buscar nada); el de una búsqueda («q=») de San
    Roque trae los medicamentos con el precio con receta
    (FENICIO_PRECIO_DE_LA_FICHA)."""
    m = _FENICIO_TOTALES_RE.search(pagina or "")
    en_pagina, total = (int(m.group(1)), int(m.group(2))) if m else (None, None)
    productos: list[dict] = []
    for bloque in _FENICIO_ITEM_RE.split(pagina or "")[1:]:
        datos: dict = {}
        mj = _FENICIO_JSON_RE.search(bloque)
        if mj:
            try:
                datos = json.loads(html.unescape(mj.group(1)))
            except ValueError:
                datos = {}
        mp = _FENICIO_PROD_RE.search(bloque)
        ml = _FENICIO_LINK_RE.search(bloque)
        mv = _FENICIO_VENTA_RE.search(bloque)
        mt = _FENICIO_LISTA_RE.search(bloque)
        producto = _producto_fenicio(tienda, datos, mv.group(1) if mv else "", mt.group(1) if mt else "",
                                     sku=mp.group(1) if mp else None, url=ml.group(1) if ml else None)
        if producto:
            md = _FENICIO_DISP_RE.search(bloque)
            disp = md.group(1) if md else ""
            producto["disponible"] = SI if disp == "1" else (NO if disp == "0" else SIN_DATO)
            producto["disponible_detalle"] = None
            productos.append(producto)
    return en_pagina, total, productos


def _producto_fenicio(tienda: str, datos: dict, venta_html: str, lista_html: str,
                      sku: str | None = None, url: str | None = None) -> dict | None:
    """Un producto de Fenicio (del listado o de la ficha) con sus datos (el
    JSON que trae la página) y sus dos precios en HTML. `sku` y `url`, si sus
    datos no los traen. None si no tiene código."""
    variante = datos.get("variante") or {}
    producto = datos.get("producto") or {}
    sku = variante.get("codigoCompleto") or sku
    if not sku:
        return None
    precios = precio_fenicio(venta_html, lista_html)
    if precios is None and datos.get("precioMonto"):
        precios = (float(datos["precioMonto"]), None, "")
    precio, lista, moneda = precios if precios else (None, None, "")
    cod = ((datos.get("moneda") or {}).get("cod") or "").strip().upper()
    return {
        "tienda": tienda,
        "sku": str(sku),
        "nombre": html.unescape(datos.get("nombreCompleto") or datos.get("nombre") or variante.get("nombreCompleto")
                                or producto.get("nombre") or ""),
        "marca": producto.get("marca") or None,
        "categoria": html.unescape(producto.get("categoria") or "") or None,
        "url": variante.get("url") or url,
        "precio": precio,
        "precio_lista": lista,
        "moneda": cod or moneda or "UYU",
    }


# La ficha de un producto de Fenicio (su página; con «?js=1», solo el centro:
# ~36 KB en vez de ~114 en San Roque). Sus datos van en un <div
# id="_jsonDataFicha_"> (el mismo JSON que el listado) y sus precios, en el
# primer «preciosWrapper» (el «precio venta» y el «precio lista», como en el
# listado; los de los medios de pago y los de los productos relacionados, que
# vienen más abajo, no). Comprobado el 09/12/2026 en las siete.
_FENICIO_FICHA_JSON_RE    = re.compile(r'id="_jsonDataFicha_"[^>]*>(.*?)</div>', re.S)
_FENICIO_FICHA_PRECIOS_RE = re.compile(r'class="preciosWrapper">.*?<div class="precios">(.*?)</div>', re.S)


def fenicio_ficha(pagina: str, tienda: str, url: str | None = None) -> dict | None:
    """La ficha de un producto de Fenicio como un producto de fenicio_listado:
    el precio es el que la página le muestra a todos («precio venta»), no el
    de los medios de pago ni el de la compra con receta. None si la página no
    es la ficha de un producto."""
    mj = _FENICIO_FICHA_JSON_RE.search(pagina or "")
    if not mj:
        return None
    texto = mj.group(1).strip()
    try:
        datos = json.loads(texto)
    except ValueError:
        try:
            datos = json.loads(html.unescape(texto))
        except ValueError:
            return None
    if not isinstance(datos, dict):
        return None
    mp = _FENICIO_FICHA_PRECIOS_RE.search(pagina)
    bloque = mp.group(1) if mp else ""
    mv = _FENICIO_VENTA_RE.search(bloque)
    mt = _FENICIO_LISTA_RE.search(bloque)
    return _producto_fenicio(tienda, datos, mv.group(1) if mv else "", mt.group(1) if mt else "", url=url)


def ficha_fenicio(url: str, tienda: str) -> list[ProductRecord]:
    """El producto de un link de Fenicio, leído de su ficha: [el registro], o
    [] si el link ya no es el de un producto (404, o una página sin ficha)."""
    r = _requests.get(url, params={"js": 1}, headers=_UA_HEADERS, timeout=8)
    if r.status_code == 404:
        return []
    r.raise_for_status()
    p = fenicio_ficha(r.text, tienda, url)
    if p is None or p["precio"] is None:
        return []
    return [ProductRecord(
        tienda=tienda, url=p["url"] or url, nombre=p["nombre"], precio=p["precio"], precio_lista=p["precio_lista"],
        moneda=p["moneda"], sku=p["sku"], marca=p["marca"], categoria=p["categoria"], relevancia=100.0,
    )]


# ── Por el link del producto ───────────────────────────────────────────────────
# Las cadenas en las que el chequeo diario lee el producto directo de su link
# (el que se guardó con el ítem), en vez de buscarlo por el término (Ivan,
# 09/12/2026). Es la página que ve la gente, y un pedido por producto:
# - Fenicio: el autocompletar trae 3 productos como mucho, y un producto que no
#   está entre esos 3 para su nombre no aparecía nunca (2 de 15 de San Roque y
#   1 de 15 de El Clon en el control de esa noche); además, en San Roque, la
#   ficha es la que tiene el precio para todos (FENICIO_PRECIO_DE_LA_FICHA).
# - CoverCompany: el JSON del producto trae todas sus variantes, con su SKU; la
#   búsqueda necesita uno más por cada producto que encuentra.
POR_LINK = {**{t: ficha_fenicio for t in FENICIO}, "CoverCompany": producto_covercompany}
_BASE_DEL_LINK = {**FENICIO, "CoverCompany": COVERCOMPANY_BASE}


def leer_link(tienda: str, url: str | None) -> list[ProductRecord] | None:
    """Los productos que muestra el link de un producto de `tienda` (en
    CoverCompany, todas las variantes del producto). None si esa cadena no se
    lee por el link o el link no es de su dominio; [] si el link ya no es el de
    un producto. Levanta si el sitio no contestó."""
    leer, base = POR_LINK.get(tienda), _BASE_DEL_LINK.get(tienda)
    if leer is None or not url or not url.startswith(base + "/"):
        return None
    return leer(url, tienda)


# ── Fama / Estación Hogar (buscador dinámico PHP) ───────────────────────────────
# Mismo endpoint y formato de respuesta para las dos tiendas — encontrado en un
# <script> inline que arma la URL para el plugin EasyAutocomplete, tampoco
# aparece en HTML plano ni en sitemap. Catálogo con precios mixtos: algunos
# productos en USD, otros en pesos ($). "stock" en la respuesta no es
# confiable como filtro de disponibilidad (se vieron productos con stock=0
# pero mostrar_boton_comprar=1) — igual que Fama, no se usa acá.

def _buscar_buscador_dinamico_php(term: str, base_url: str, tienda_nombre: str) -> list[ProductRecord]:
    records: list[ProductRecord] = []
    try:
        r = _requests.get(
            f"{base_url}/productos/scripts/buscador_dinamico_productos.php",
            params={"p": 0, "idc": 0, "q": term},
            headers=_UA_HEADERS,
            timeout=8,
        )
        r.raise_for_status()
        items = r.json()
    except Exception as exc:
        log.warning("%s: error buscando '%s' — %s", tienda_nombre, term, exc)
        raise falla_de(exc) from exc

    for item in items or []:
        if not item.get("tiene_precio"):
            continue

        nombre_item = item.get("text") or ""
        score = score_match(nombre_item, term)
        if score < _MIN_SCORE:
            continue

        precio_raw = (item.get("precio") or "").strip()
        partes = precio_raw.split(maxsplit=1)
        if len(partes) != 2:
            continue
        moneda = "UYU" if partes[0] == "$" else partes[0]
        precio = _parse_precio_uy(partes[1])
        if precio is None:
            continue

        url = item.get("url") or ""
        if url and not url.startswith("http"):
            url = f"{base_url}{url}"

        records.append(ProductRecord(
            tienda          = tienda_nombre,
            nombre          = nombre_item,
            precio          = precio,
            precio_lista    = None,
            sku             = str(item["id"]) if item.get("id") else None,
            barcode         = None,
            marca           = None,
            categoria       = None,
            url             = url or base_url,
            sucursal_id     = None,
            sucursal_nombre = None,
            relevancia      = score,
            moneda          = moneda,
        ))

    return records


FAMA_BASE          = "https://www.fama.com.uy"       # electro, motos y herramientas, ~3.000
ESTACIONHOGAR_BASE = "https://www.estacionhogar.uy"  # electro, bicicletas, motos y hogar, ~4.700


def buscar_fama(term: str) -> list[ProductRecord]:
    return _buscar_buscador_dinamico_php(term, FAMA_BASE, "Fama")


def buscar_estacionhogar(term: str) -> list[ProductRecord]:
    return _buscar_buscador_dinamico_php(term, ESTACIONHOGAR_BASE, "Estación Hogar")


# La página de un producto de Fama o Estación Hogar (/catalogo/…). El buscador
# exige una palabra y trae de a 26, así que el scrapeo de los lunes recorre las
# páginas de su sitemap, una por una (scrapeo_total.bajar_sitemap, 09/12/2026).
# El número de producto (el SKU de la plataforma) es el «id» del link
# «productos_masinfo.php?…», el mismo `id` que devuelve el buscador: sus
# parámetros vienen en cualquier orden («secc=productos&id=8852&path=…» o
# «…&path=0.10321.10343&id=10464»; esperando path antes que id se perdía el 18 %
# de Estación Hogar). Si no está, el de «send_to_fav(N,…)», el botón de favoritos.
_PHP_URL_PRODUCTO_RE = re.compile(r'itemprop="url"\s+href="[^"]*productos_masinfo\.php\?[^"]*?\bid=(\d+)')
_PHP_MASINFO_RE      = re.compile(r'productos_masinfo\.php\?[^"\'<>\s]*?\bid=(\d+)')
_PHP_FAVORITO_RE     = re.compile(r"send_to_fav\((\d+),")
_PHP_NOMBRE_RE       = re.compile(r'itemprop="name"[^>]*\bcontent="([^"]*)"')
_PHP_MONEDA_RE       = re.compile(r'itemprop="priceCurrency"[^>]*\bcontent="([^"]*)"')
_PHP_MONEDA_SPAN_RE  = re.compile(r'<span class="moneda">(?:<meta[^>]*>)?([^<]+)<')
_PHP_PRECIO_RE       = re.compile(r'itemprop="price"[^>]*\bcontent="([^"]*)"')
_PHP_ENTERO_RE       = re.compile(r'id="precio_ent_actual"[^>]*>([^<]*)<')
_PHP_DECIMAL_RE      = re.compile(r'id="precio_dec_actual"[^>]*>([^<]*)<')
_PHP_ANTERIOR_RE     = re.compile(r'id="contenedor_precio_anterior"([^>]*)>')
_PHP_ENTERO_ANT_RE   = re.compile(r'id="precio_ent_anterior"[^>]*>([^<]*)<')
_PHP_DECIMAL_ANT_RE  = re.compile(r'id="precio_dec_anterior"[^>]*>([^<]*)<')
_PHP_MARCA_RE        = re.compile(r'itemprop="brand"[^>]*>([^<]*)<')
_PHP_MIGAS_RE        = re.compile(r'"@type":\s*"BreadcrumbList".*?</script>', re.S)
_PHP_MIGA_RE         = re.compile(r'"name":\s*"([^"]*)"')
# «1.090» o «2.685,50»: el punto es de miles. «7.70» o «26.19»: es la coma decimal.
_PHP_CON_MILES_RE    = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?")
# Lo que muestran en «moneda»: «USD» y «$U» (pesos). Otra cosa va tal cual (el
# veredicto marca las monedas que no son UYU ni USD).
_PHP_MONEDAS = {"USD": "USD", "U$S": "USD", "US$": "USD", "$U": "UYU", "$": "UYU", "UYU": "UYU"}
# Si se puede comprar: el <link itemprop="availability" href="http://schema.org/InStock"/> de la página.
# Lo agotado no lo trae y abre un aviso «Producto sin stock.» (DHTMLALERT): medido el 30/12/2026, 14
# de 40 páginas de Estación Hogar (todas con precio) y ninguna de 40 de Fama.
_PHP_DISPONIBLE_RE   = re.compile(r'itemprop="availability"[^>]*\bhref="([^"]*)"')
_PHP_SIN_STOCK_RE    = re.compile(r"""DHTMLALERT\(\s*["']\s*<h3>\s*Producto sin stock""", re.I)


def precio_php(texto: str | None) -> float | None:
    """El precio del itemprop «price» de Fama y Estación Hogar. Estación Hogar
    escribe los miles con punto («1.090», USD 1.090) y los decimales también
    («7.70», USD 7,70): con punto y grupos de tres es de miles; si no, decimal.
    _parse_precio_uy no sirve acá: «7.70» le da 770. Sin precio, o en 0, None."""
    t = (texto or "").strip()
    if not t:
        return None
    if _PHP_CON_MILES_RE.fullmatch(t):
        t = t.replace(".", "").replace(",", ".")
    try:
        precio = float(t.replace(",", "."))
    except ValueError:
        return None
    return precio if precio > 0 else None


def _precio_visible_php(entero: str | None, decimal: str | None) -> float | None:
    """El precio de los <span> que se ven («2.689» y «,00»): miles con punto, decimales con coma."""
    if not entero or not entero.strip():
        return None
    precio = _parse_precio_uy(entero.strip() + (decimal or "").strip())
    return precio if precio and precio > 0 else None


def disponible_php(pagina: str) -> tuple[str, str | None]:
    """(disponible, detalle) de una página de producto de Fama o Estación Hogar: «no» si abre el
    aviso «Producto sin stock.»; si no, lo que diga su itemprop «availability» (disponible_schema);
    sin ninguno de los dos, «sin dato»."""
    if _PHP_SIN_STOCK_RE.search(pagina or ""):
        return NO, "la página dice «Producto sin stock»"
    m = _PHP_DISPONIBLE_RE.search(pagina or "")
    return disponible_schema(m.group(1)) if m else (SIN_DATO, None)


def producto_php(pagina: str) -> dict | None:
    """Una página de producto de Fama o Estación Hogar: {"sku", "nombre",
    "marca", "categoria", "precio", "precio_lista", "moneda", "disponible",
    "disponible_detalle"}; None si no es la página de un producto (no trae su
    número ni su nombre). Sin precio, con precio None (cuenta como visto, no
    como fila). Disponible, de disponible_php.

    El precio es el del itemprop «price» (precio_php) o, si no está, el de los
    <span> que se ven. El de lista, el tachado («contenedor_precio_anterior»),
    solo si se muestra (sin «display:none») y es más que el precio. La moneda,
    la del itemprop «priceCurrency» («USD» o «$U») o la que se ve; sin ninguna,
    no hay precio: uno en dólares que sale como pesos es peor que uno que
    falta. La categoría, las migas de la página (el JSON-LD «BreadcrumbList»)."""
    pagina = pagina or ""
    m = (_PHP_URL_PRODUCTO_RE.search(pagina) or _PHP_MASINFO_RE.search(pagina)
         or _PHP_FAVORITO_RE.search(pagina))
    mn = _PHP_NOMBRE_RE.search(pagina)
    nombre = html.unescape(mn.group(1)).strip() if mn else ""
    if not m or not nombre:
        return None
    mp = _PHP_PRECIO_RE.search(pagina)
    precio = precio_php(mp.group(1)) if mp else None
    if precio is None:
        me, md = _PHP_ENTERO_RE.search(pagina), _PHP_DECIMAL_RE.search(pagina)
        precio = _precio_visible_php(me.group(1) if me else None, md.group(1) if md else None)
    mm = _PHP_MONEDA_RE.search(pagina) or _PHP_MONEDA_SPAN_RE.search(pagina)
    simbolo = html.unescape(mm.group(1)).strip().upper() if mm else ""
    moneda = _PHP_MONEDAS.get(simbolo, simbolo)
    if not moneda:
        precio = None
    lista = None
    ma = _PHP_ANTERIOR_RE.search(pagina)
    if precio is not None and ma and "none" not in ma.group(1).replace(" ", "").lower():
        me, md = _PHP_ENTERO_ANT_RE.search(pagina), _PHP_DECIMAL_ANT_RE.search(pagina)
        anterior = _precio_visible_php(me.group(1) if me else None, md.group(1) if md else None)
        lista = anterior if anterior and anterior > precio else None
    mb = _PHP_MARCA_RE.search(pagina)
    marca = html.unescape(mb.group(1)).strip() if mb else ""
    migas = _PHP_MIGAS_RE.search(pagina)
    categoria = " > ".join(html.unescape(n).strip() for n in _PHP_MIGA_RE.findall(migas.group(0))) if migas else ""
    disponible, detalle = disponible_php(pagina)
    return {
        "sku": m.group(1),
        "nombre": nombre,
        "marca": marca or None,
        "categoria": categoria or None,
        "precio": precio,
        "precio_lista": lista,
        "moneda": moneda or None,
        "disponible": disponible,
        "disponible_detalle": detalle,
    }


# ── LOi (Algolia — mismo índice que usa el buscador real del sitio) ───────────
# La API pública documentada de LOi (/api/v1/products.json, "LOi Uruguay
# Product Feed") resultó ser un SUBCONJUNTO incompleto del catálogo real —
# confirmado con un caso concreto: "Lavarropas JAMES LR 1006" está vivo y a la
# venta en el sitio, pero jamás aparece en ese feed pase lo que se le
# pregunte (probado con "1006", "lavarropas james 1006", "lr 1006", etc.,
# todos 0 resultados). El buscador real del sitio (loi.com.uy) le pega
# directo a Algolia con una search-only key expuesta del lado del cliente —
# así funciona Algolia por diseño (es la misma clase de key que ya usa
# cualquier visitante al escribir en el buscador, no es un acceso
# privilegiado ni un login). App ID + key acá abajo se obtuvieron capturando
# el tráfico real del navegador al buscar en el sitio (no están en el HTML
# estático: ese trae una key vieja/distinta que da 403 — parece que el sitio
# tiene un widget de búsqueda legacy sin usar además del que sí está activo).
#
# Ventajas sobre el feed público, verificadas: catálogo completo (mismo
# índice que usan los clientes reales), sin el problema de "coincidencia de
# frase" del feed viejo (acá "lavarropas james" sí trae las 6 variantes,
# incluida "Lavarropas Inverter JAMES"), y el precio ya viene neto de IVA y
# con descuento aplicado (nunca hace falta el ajuste ×1.22 que sí requería
# el feed público).
#
# Riesgo conocido: esta key no es una API pública documentada — LOi la rota
# cada tanto. Pasó el 28/09/2026: la key capturada del tráfico en su momento
# ("004b9115...") empezó a dar 403, y la vigente resultó ser la del HTML
# estático del sitio (input oculto `algolia_key`), al revés que cuando se
# escribió el comentario de arriba. Por eso ante un 403 la key se relee del
# HTML de loi.com.uy y se reintenta sola (_loi_post), en vez de quedar rota
# hasta que alguien la recapture a mano.
_LOI_ALGOLIA_APP_ID  = "90I0MRELM2"
# La key con la que arranca: la del sitio al 28/09/2026. Si dejó de servir,
# _loi_post la repone sola desde el HTML.
_LOI_ALGOLIA_API_KEY = "d85010fc1b48ca21fcbb3bb8d5771014"
_LOI_ALGOLIA_INDEX   = "uy_products"
_LOI_ALGOLIA_URL     = f"https://{_LOI_ALGOLIA_APP_ID}-dsn.algolia.net/1/indexes/*/queries"

# La última key que funcionó en este proceso (la leída del sitio, si hizo falta).
_loi_key_viva: str | None = None
_LOI_KEY_RE = re.compile(r'id="algolia_key"[^>]*value="([A-Za-z0-9]{16,64})"')
# Desde que el sitio pasó a Next.js (visto el 01/12/2026), la key viene en el
# payload del buscador con las comillas escapadas: \"searchKey\":\"…\".
_LOI_KEY_RE_NEXT = re.compile(r'\\?"searchKey\\?"\s*:\s*\\?"([A-Za-z0-9]{16,64})')


def _extraer_algolia_key(html_del_sitio: str) -> str | None:
    """La search key que loi.com.uy le entrega a cualquier visitante, tal como
    viene en su HTML (input oculto `algolia_key`)."""
    m = _LOI_KEY_RE.search(html_del_sitio or "") or _LOI_KEY_RE_NEXT.search(html_del_sitio or "")
    return m.group(1) if m else None


def _loi_key_del_sitio() -> str | None:
    try:
        r = _requests.get("https://loi.com.uy", headers=_UA_HEADERS, timeout=8)
        r.raise_for_status()
        return _extraer_algolia_key(r.text)
    except Exception as exc:
        log.warning("LOi: no se pudo leer la key del sitio — %s", exc)
        return None


def _loi_post(body: dict, timeout: int = 8) -> "_requests.Response":
    """Consulta a Algolia con la key vigente. Ante un 403 (key rotada), relee
    la key del HTML del sitio y reintenta UNA vez; si funciona, queda para las
    próximas consultas del proceso."""
    global _loi_key_viva
    key = _loi_key_viva or _LOI_ALGOLIA_API_KEY
    headers = {
        "x-algolia-api-key": key,
        "x-algolia-application-id": _LOI_ALGOLIA_APP_ID,
        "Content-Type": "application/x-www-form-urlencoded",
    }
    r = _requests.post(_LOI_ALGOLIA_URL, headers=headers, json=body, timeout=timeout)
    if r.status_code == 403:
        nueva = _loi_key_del_sitio()
        if nueva and nueva != key:
            log.info("LOi: la key de Algolia rotó, usando la del sitio")
            headers["x-algolia-api-key"] = nueva
            r = _requests.post(_LOI_ALGOLIA_URL, headers=headers, json=body, timeout=timeout)
            if r.ok:
                _loi_key_viva = nueva
    return r


_UY = ZoneInfo("America/Montevideo")


def precio_loi(hit: dict, ahora: datetime | None = None) -> tuple[float, float | None] | None:
    """El precio que muestra LOi y el tachado (o None si no tiene precio).

    Una oferta por tiempo (`datosHotSale`: «USD 449, termina en 14:37:11»)
    no cambia `product_price_int` («Precio LOi», tachado mientras dura): su
    precio va en `precio_final`, de `inicio` a `final` (hora de Uruguay; visto
    el 07/12/2026). Mientras dura, ese es el precio, y el tachado el regular
    (`market_price_int`) o, si no hay, el de LOi. Los descuentos por medio de
    pago (BROU, OCA) no cuentan: no son el precio para todos."""
    precio = hit.get("product_price_int")
    if precio is None:
        return None
    precio = float(precio)
    de_siempre = precio
    oferta = hit.get("datosHotSale") or {}
    try:
        ahora = ahora or datetime.now(_UY)
        inicio = datetime.strptime(oferta["inicio"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=_UY)
        final = datetime.strptime(oferta["final"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=_UY)
        if inicio <= ahora < final and 0 < float(oferta["precio_final"]) < precio:
            precio = float(oferta["precio_final"])
    except (KeyError, TypeError, ValueError):
        pass
    lista = hit.get("market_price_int")
    lista = float(lista) if lista and lista > precio else (de_siempre if de_siempre > precio else None)
    return precio, lista


def moneda_loi(hit: dict) -> str:
    """LOi dice «USD» o, en lo que vende en pesos, «$» (a veces nada)."""
    moneda = (hit.get("currency") or "").strip().upper()
    return "UYU" if moneda in ("", "$", "UYU", "$U") else moneda


def sku_loi(hit: dict) -> str | None:
    """El código de un producto de LOi: su SKU («017257») o, si no tiene, su id.
    El mismo en la búsqueda en vivo, el chequeo diario y el scrapeo de los
    lunes (scrapeo_total.bajar_loi)."""
    codigo = hit.get("product_sku") or hit.get("product_id") or hit.get("objectID")
    return str(codigo) if codigo else None


def buscar_loi(term: str) -> list[ProductRecord]:
    if _es_codigo(term):
        return []  # sin evidencia de que este índice indexe SKU/barcode como campo buscable

    records: list[ProductRecord] = []
    try:
        r = _loi_post({"requests": [{
            "indexName": _LOI_ALGOLIA_INDEX,
            "query": term,
            # product_enabled:1 -- mismo facet que ya aplica el buscador real del
            # sitio, para no traer productos deshabilitados/de baja.
            "params": "hitsPerPage=30&facetFilters=%5B%22product_enabled%3A1%22%5D",
        }]})
        r.raise_for_status()
        hits = r.json()["results"][0].get("hits") or []
    except Exception as exc:
        log.warning("LOi: error buscando '%s' — %s", term, exc)
        raise falla_de(exc) from exc

    for hit in hits:
        nombre_item = hit.get("product_name") or ""
        score = score_match(nombre_item, term)
        if score < _MIN_SCORE:
            continue

        precios = precio_loi(hit)
        if precios is None:
            continue
        precio, precio_lista = precios

        records.append(ProductRecord(
            tienda          = "LOi",
            nombre          = nombre_item,
            precio          = float(precio),
            precio_lista    = float(precio_lista) if precio_lista is not None else None,
            sku             = sku_loi(hit),
            barcode         = None,
            marca           = hit.get("fabricante_name") or hit.get("producer_name") or None,
            categoria       = hit.get("category") or None,
            url             = hit.get("product_url") or "https://loi.com.uy",
            sucursal_id     = None,
            sucursal_nombre = None,
            relevancia      = score,
            moneda          = moneda_loi(hit),
        ))

    return records


# ── Super en Casa (Scanntech: muchos supermercados, cada uno con sus locales) ──
# Ivan (09/12/2026): «Podemos bucear en esta página https://superencasa.com.uy/#/lista-locales:
# la idea sería agregarla como una página para scrapear, porque tiene varios lugares». Es la
# tienda en línea de Scanntech, el sistema de cajas de muchos supermercados independientes: una
# app (Ionic) que le pide todo a su API, sin login (SUPERENCASA_API; las rutas están en su JS).
# Para la plataforma es UNA cadena, «Super en Casa», y cada local es una sucursal («Super Liro 1
# (Montevideo)»), como en Ta-Ta. Lo que se vio el 09/12/2026:
# - Los locales: `locales/entrega-local?pais=233`, 71 de 55 empresas (59 habilitados). La otra
#   lista, `locales/entrega-domicilio`, pide un punto y trae los que envían ahí: en 34 puntos de
#   todo el país no apareció ninguno que no estuviera en la primera.
# - Los artículos de un local: `articulos/search?empresa&local&page&size` (las páginas desde 0,
#   hasta 200 por página: con 300 contesta 500), con `descripcion` para buscar y `visible=true`,
#   como la app. Ningún local de los probados pidió login.
# - El número del producto (el SKU de la plataforma) es su `artCodigo`: el del catálogo de
#   Scanntech, el mismo en casi todas las empresas («YERBA CANARIAS 1 KG.» es 000000000133714 en
#   Super Liro, La Veneciana, La Chacra y Salinas; Prisma tiene los suyos). Nunca se repite en un
#   local (los 9.735 de Super Liro 1).
# - Por número: `articulos/por-codigos-articulos?empresa&local&codigos=a,b` (el chequeo diario de
#   las listas, por_codigo.py, y el link de un producto). La búsqueda por código de barras
#   (`articulos/codigos-barras/…`) pide login: no se usa, y `descripcion` no encuentra códigos.
# - No hay página de cada producto: el link abre la tienda en su local (url_superencasa).

SUPERENCASA = "Super en Casa"
SUPERENCASA_BASE = "https://superencasa.com.uy"
SUPERENCASA_API = f"{SUPERENCASA_BASE}/products-app-en-casa/v4/super-en-casa/"
SUPERENCASA_PAIS = 233  # Uruguay
SUPERENCASA_POR_PAGINA = 200    # lo más que contesta (con 300, HTTP 500)
_SUPERENCASA_EN_VIVO_POR_PAGINA = 50  # lo que pide la app al buscar
# Los locales de la búsqueda en vivo (Buscar precios y Buscar gemelos): uno por empresa, de
# Montevideo y Canelones, los de más artículos (contados el 09/12/2026). Buscar en los 59
# habilitados serían 59 pedidos por frase, y «Buscar gemelos» manda tres frases por producto:
# demasiado para el servidor (Render tenía entonces 512 MB y 0,1 de CPU). Con 6 son 6 pedidos de ~50 KB, en
# paralelo. Si uno no está habilitado o está cerrado hasta nuevo aviso, va el siguiente de la
# lista. Los demás locales salen en el scrapeo de los lunes (scrapeo_total.bajar_superencasa).
SUPERENCASA_EN_VIVO = (
    ("2049-3", "Super Liro 3 (Montevideo)"),             # 11.136 artículos
    ("8062-215", "Super Rodi (Parque del Plata)"),       # 7.367 (Prisma)
    ("2038-1", "SUPERMERCADO LA CHACRA (Montevideo)"),   # 6.462
    ("2026-3", "Supermercado Salinas 3"),                # 6.220 (en Salinas)
    ("9544-1", "Super Lucho (Soca)"),                    # 5.610
    ("6504-4", "La Veneciana 3 (Montevideo)"),           # 4.830
    ("2012-1", "Supermercado Don Pepe (Montevideo)"),    # 2.819
    ("63449-1", "TAMISUR SAUCE"),                        # 2.403 (en Sauce)
)
SUPERENCASA_LOCALES_EN_VIVO = 6
# Un local «cerrado» puede estarlo por la noche: la app dice «Cerrado hasta las 08:00» o
# «Cerrado por hoy», y también «hasta nuevo aviso» (cerradoHasta en el año 2300). A la
# medianoche del lunes, cuando corre el scrapeo, cerraría casi todo, y su precio es el de todos
# los días. Cuenta como cerrado de verdad el que no dice hasta cuándo o lo está por más que esto.
CERRADO_POR_UN_RATO_HORAS = 48
_SUPERENCASA_LOCALES_VIGENCIA = 6 * 3600  # la lista de locales, en memoria, para la búsqueda en vivo
_superencasa_locales: dict = {}
_superencasa_lock = threading.Lock()
# El código de barras en el nombre de la foto: …/imagesencasa/7730267011473.gif
_SUPERENCASA_FOTO_EAN_RE = re.compile(r"/(\d{8,14})\.(?:gif|png|jpe?g|webp)$", re.I)
_SUPERENCASA_MONEDAS = {"$": "UYU", "$U": "UYU", "UYU": "UYU", "U$S": "USD", "US$": "USD", "USD": "USD"}


def _sin_tildes_minusculas(texto: str) -> str:
    import unicodedata  # noqa: PLC0415

    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii").lower()


def _numero_positivo(valor) -> float | None:
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _cerrado_hasta(texto) -> datetime | None:
    """El «cerradoHasta» de un local: «31-12-2300 00:00» (como lo lee la app: día-mes-año y la
    hora), solo el día («09-12-2026»: todo ese día) o ISO. None si no se entiende."""
    t = str(texto or "").strip()
    m = re.match(r"(\d{1,2})-(\d{1,2})-(\d{4})(?:[ T](\d{1,2}):(\d{2}))?", t)
    if m:
        dia, mes, anio, hora, minuto = m.groups()
        try:
            if hora is None:
                return datetime(int(anio), int(mes), int(dia), 23, 59, tzinfo=_UY)
            return datetime(int(anio), int(mes), int(dia), int(hora), int(minuto), tzinfo=_UY)
        except ValueError:
            return None
    try:
        hasta = datetime.fromisoformat(t)
    except ValueError:
        return None
    return hasta if hasta.tzinfo else hasta.replace(tzinfo=_UY)


def locales_superencasa(datos: dict) -> list[dict]:
    """Los locales de `locales/entrega-local`: {"empresa", "local", "id" («2049-1»), "nombre"
    («Super Liro 1 (Montevideo)»: el del local y su ciudad, si no la dice), "ciudad",
    "departamento", "habilitado", "cerrado", "cerrado_hasta"}. Si dos se llaman igual, cada uno
    lleva su id al final: el nombre es la sucursal en el Excel y en el resumen."""
    locales = []
    for x in (datos or {}).get("result") or []:
        try:
            empresa, local = int(x["codigoEmpresa"]), int(x["codigoLocal"])
        except (KeyError, TypeError, ValueError):
            continue
        nombre = " ".join(str(x.get("nombre") or "").split()) or f"Local {empresa}-{local}"
        ciudad = " ".join(str((x.get("ciudadApiDTO") or {}).get("descripcion") or "").split())
        if ciudad and _sin_tildes_minusculas(ciudad) not in _sin_tildes_minusculas(nombre):
            nombre = f"{nombre} ({ciudad})"
        locales.append({
            "empresa": empresa, "local": local, "id": f"{empresa}-{local}", "nombre": nombre, "ciudad": ciudad or None,
            "departamento": (x.get("departamentoApiDTO") or {}).get("descripcion") or None,
            "habilitado": x.get("habilitado") is not False, "cerrado": bool(x.get("estaCerrado")),
            "cerrado_hasta": x.get("cerradoHasta"),
        })
    repetidos = {n for n, k in Counter(l["nombre"] for l in locales).items() if k > 1}
    for l in locales:
        if l["nombre"] in repetidos:
            l["nombre"] = f"{l['nombre']} [{l['id']}]"
    return locales


def local_abierto(local: dict, ahora: datetime | None = None) -> bool:
    """Si el local se baja los lunes y se busca en vivo: habilitado y no cerrado de verdad (ver
    CERRADO_POR_UN_RATO_HORAS: el que está cerrado por la noche o por hoy, sí)."""
    if not local.get("habilitado"):
        return False
    if not local.get("cerrado"):
        return True
    hasta = _cerrado_hasta(local.get("cerrado_hasta"))
    ahora = ahora or datetime.now(_UY)
    return hasta is not None and hasta - ahora <= timedelta(hours=CERRADO_POR_UN_RATO_HORAS)


def precio_superencasa(art: dict) -> tuple[float, float | None] | None:
    """(precio, precio sin descuento) de un artículo, como lo muestra la app: con oferta, el de
    la oferta, con el de siempre tachado (si es más); sin oferta, el de siempre. En la búsqueda la
    oferta es {"precio", "fechaDesde", "fechaHasta", "soloAppMovil"} (sin oferta, con precio
    None); en el pedido por código, un número con `estaEnOferta`. La app no mira las fechas (el
    servidor manda las vigentes) y la web es la misma app, así que la «oferta app» también vale.
    None si no tiene precio (o es 0)."""
    precio = _numero_positivo(art.get("precio"))
    oferta = art.get("oferta")
    if isinstance(oferta, dict):
        oferta = oferta.get("precio")
    elif art.get("estaEnOferta") is False:
        oferta = None
    oferta = _numero_positivo(oferta)
    if oferta is not None:
        return oferta, (precio if precio is not None and precio > oferta else None)
    return (precio, None) if precio is not None else None


def codigo_de_barras_superencasa(art: dict) -> str | None:
    """El código de barras de un artículo: el del modelo del catálogo de Scanntech al que está
    atado (`modelo.codigoBarra`) o, si no tiene, el del nombre de su foto
    (…/imagesencasa/7730267011473.gif), si es un código de verdad (es_gtin). El del modelo va
    primero porque la foto a veces es la de otro producto: en Super Liro 1 (09/12/2026) los dos
    difieren en 305 de 4.684, y en las fotos repetidas el del modelo es el bueno («ALFAJOR
    CACHAFAZ CHOCOLATE NEGRO X6» tiene la foto del alfajor suelto, 77934499, y su modelo es
    7798128000479). La mitad de los artículos no tiene ninguno de los dos (sin foto, o con una
    genérica de «noEAN»)."""
    from app.services.codigos_de_barras import es_gtin  # noqa: PLC0415

    modelo = str((art.get("modelo") or {}).get("codigoBarra") or art.get("codigoBarras") or "").strip()
    if modelo and es_gtin(modelo):
        return modelo
    m = _SUPERENCASA_FOTO_EAN_RE.search(str(art.get("imagen") or art.get("urlImagen") or "").strip())
    return m.group(1) if m and es_gtin(m.group(1)) else None


def moneda_superencasa(simbolo) -> str:
    """«$» son pesos (en los 9.735 artículos de Super Liro 1 no hay otra); «U$S», dólares."""
    s = str(simbolo or "").strip().upper()
    return _SUPERENCASA_MONEDAS.get(s, s or "UYU")


def url_superencasa(empresa, local, articulo) -> str:
    """El link de un artículo: la tienda abierta en su local, como el link que comparte la app
    («redirectTo?empresa=…&local=…»; no tiene una página por producto). `articulo` no lo usa la
    app: hace que cada producto tenga su link (la plataforma lo usa para saber cuál es: el
    chequeo diario y la foto lo leen de ahí, datos_del_link_superencasa)."""
    return f"{SUPERENCASA_BASE}/#/redirectTo?empresa={empresa}&local={local}&articulo={articulo}"


def datos_del_link_superencasa(url: str | None) -> tuple[int, int, str] | None:
    """(empresa, local, artCodigo) del link de un artículo (url_superencasa), o None."""
    if not url or not url.startswith(SUPERENCASA_BASE + "/"):
        return None
    fragmento = urllib.parse.urlsplit(url).fragment
    datos = urllib.parse.parse_qs(fragmento.split("?", 1)[1] if "?" in fragmento else "")
    try:
        empresa, local = int(datos["empresa"][0]), int(datos["local"][0])
        articulo = datos["articulo"][0].strip()
    except (KeyError, IndexError, ValueError):
        return None
    return (empresa, local, articulo) if articulo else None


def registro_superencasa(art: dict, local: dict) -> ProductRecord | None:
    """Un artículo de un local (de la búsqueda, del listado del lunes o del pedido por código)
    como registro, o None si no es un producto con precio: sin código, sin precio, o los que se
    llaman «INACTIVO» (en Super Liro 1, 47 de 9.735: el sistema de caja los dejó a la vista con
    ese nombre)."""
    nombre = " ".join(str(art.get("descripcion") or art.get("nombre") or "").split())
    codigo = str(art.get("artCodigo") or "").strip()
    if not nombre or not codigo or nombre.upper() == "INACTIVO":
        return None
    precios = precio_superencasa(art)
    if precios is None:
        return None
    precio, lista = precios
    rubro = (art.get("rubro") or {}).get("descripcion") if isinstance(art.get("rubro"), dict) else None
    disponible, detalle = disponible_superencasa(art)
    return ProductRecord(
        tienda=SUPERENCASA, url=url_superencasa(local["empresa"], local["local"], codigo), nombre=nombre,
        precio=precio, precio_lista=lista, moneda=moneda_superencasa(art.get("moneda")), sku=codigo,
        barcode=codigo_de_barras_superencasa(art), categoria=rubro or art.get("nombreCategoria") or None,
        sucursal_id=local["id"], sucursal_nombre=local["nombre"], disponible=disponible, disponible_detalle=detalle,
    )


def disponible_superencasa(art: dict) -> tuple[str, str | None]:
    """(disponible, detalle) de un artículo de un local: su `stockOnline`, si el local lo carga. El
    30/12/2026 venía vacío en los 1.000 artículos de 5 locales (los locales no cargan el stock en la
    tienda en línea): «sin dato». Lo que se lista ya es lo que el local muestra en la app (visible=true)."""
    stock = art.get("stockOnline")
    if stock is None or stock == "":
        return SIN_DATO, None
    try:
        cantidad = float(stock)
    except (TypeError, ValueError):
        return SIN_DATO, None
    return (SI, f"stock en línea: {cantidad:g}") if cantidad > 0 else (NO, "stock en línea: 0")


def _locales_superencasa_vivos() -> list[dict] | None:
    """La lista de locales, guardada unas horas (la búsqueda en vivo la necesita para saber
    cuáles están habilitados y cómo se llaman). Si no contesta, la última que se tuvo; None si
    nunca se pudo."""
    with _superencasa_lock:
        guardada = _superencasa_locales.get("lista")
    if guardada and time.monotonic() - guardada[0] < _SUPERENCASA_LOCALES_VIGENCIA:
        return guardada[1]
    try:
        r = _requests.get(f"{SUPERENCASA_API}locales/entrega-local", params={"pais": SUPERENCASA_PAIS},
                          headers=_UA_HEADERS, timeout=8)
        r.raise_for_status()
        locales = locales_superencasa(r.json())
        if not locales:
            raise ValueError("la lista de locales vino vacía")
    except Exception as exc:
        log.warning("Super en Casa: no se pudo leer la lista de locales — %s", exc)
        return guardada[1] if guardada else None
    with _superencasa_lock:
        _superencasa_locales["lista"] = (time.monotonic(), locales)
    return locales


def locales_en_vivo(locales: list[dict] | None, ahora: datetime | None = None) -> list[dict]:
    """Los locales donde busca la búsqueda en vivo: los primeros SUPERENCASA_LOCALES_EN_VIVO de
    SUPERENCASA_EN_VIVO que están habilitados y abiertos (local_abierto). Sin la lista de locales,
    los primeros, con el nombre guardado."""
    if not locales:
        elegidos = []
        for id_, nombre in SUPERENCASA_EN_VIVO[:SUPERENCASA_LOCALES_EN_VIVO]:
            empresa, local = (int(x) for x in id_.split("-"))
            elegidos.append({"empresa": empresa, "local": local, "id": id_, "nombre": nombre})
        return elegidos
    por_id = {l["id"]: l for l in locales}
    abiertos = [por_id[i] for i, _ in SUPERENCASA_EN_VIVO if i in por_id and local_abierto(por_id[i], ahora)]
    return abiertos[:SUPERENCASA_LOCALES_EN_VIVO]


def articulos_de_grupos(datos: dict) -> list[dict]:
    """Los artículos de una respuesta agrupada por categoría (el listado de antes de Elastic y el
    pedido por código: {"totalCount", "result": [{"nombreCategoria", "articulos": […]}]}), cada uno
    con el nombre de su categoría."""
    if not isinstance(datos, dict) or "result" not in datos:
        raise ValueError("la respuesta no trae «result»")
    return [{**art, "nombreCategoria": grupo.get("nombreCategoria")}
            for grupo in datos.get("result") or [] for art in grupo.get("articulos") or []]


def articulos_de_local(local: dict, pagina: int, por_pagina: int, descripcion: str | None = None,
                       sesion=None, timeout: float = 8, orden: str = "RELEVANCIA") -> tuple[list[dict], int | None]:
    """Una página de los artículos de un local, con lo que dice tener en total: la búsqueda de la
    app (Elastic, `articulos/search`), en `orden` («RELEVANCIA», el de la app al buscar, o
    «NOMBRE»: sin orden, Super Liro 1 entera dio 9.680 distintos de 9.735, y por nombre los 9.735,
    el 09/12/2026). Si contesta con un error del servidor (ese día estuvo caída más de una hora,
    «Ha ocurrido un error inesperado al obtener articulos», mientras lo demás andaba), el listado
    de antes de Elastic (`articulos`, sin orden), el que usa la app cuando Elastic no está: busca
    la frase entera y tarda más (1 a 5 s una búsqueda; ~13 s una página de 200). Lo mismo si la
    búsqueda no contesta a tiempo: el 10/12/2026 tardaba 30 s en dar ese error, y con los 8 s de
    la búsqueda en vivo se cortaba antes de llegar al listado (los 6 locales, «no contestó a
    tiempo»), mientras el listado contestaba en 1 a 5 s. Levanta si no contesta ninguno."""
    params = {"empresa": local["empresa"], "local": local["local"], "page": pagina, "size": por_pagina,
              "visible": "true"}
    if descripcion:
        params["descripcion"] = descripcion
    pedir = (sesion or _requests).get
    try:
        r = pedir(f"{SUPERENCASA_API}articulos/search", params={**params, "sort": orden, "direction": "ASC"},
                  headers=_UA_HEADERS, timeout=timeout)
    except _requests.exceptions.Timeout:
        r = None
    if r is None or r.status_code >= 500:
        log.info("Super en Casa: la búsqueda de %s %s, voy por el listado de antes", local["nombre"],
                 "no contestó a tiempo" if r is None else f"contestó {r.status_code}")
        r2 = pedir(f"{SUPERENCASA_API}articulos", params=params, headers=_UA_HEADERS, timeout=max(timeout, 20))
        if r2.status_code < 500 or r is None:
            r2.raise_for_status()
            datos = r2.json()
            return articulos_de_grupos(datos), datos.get("totalCount")
    r.raise_for_status()
    datos = r.json()
    if not isinstance(datos, dict) or datos.get("content") is None:
        raise ValueError("la búsqueda no trae «content»")
    return datos["content"], datos.get("totalElements")


# Super en Casa no deja entrar a servidores de fuera de Uruguay. El 10/12/2026, desde 20
# servidores de 14 países (Brasil, Estados Unidos, Alemania…), su API y hasta su página de
# inicio daban 403 con la página de Apache «You don't have permission to access this
# resource», y desde Uruguay, 200. El servidor de la plataforma (Render) está en Estados Unidos:
# desde que se publicó (09/12/2026, 15:48) nunca la pudo leer. No se esquiva (skill
# soporte-scrapeo): es de afuera, y Valentina lo dice así, sin prometer un arreglo.
_SUPERENCASA_FUERA_DE_URUGUAY = "permission to access this resource"


def _falla_superencasa(exc: BaseException) -> BaseException:
    """El 403 de fuera de Uruguay, como falla «pais» (de afuera); lo demás, como vino."""
    resp = getattr(exc, "response", None)
    if (isinstance(exc, _requests.exceptions.HTTPError) and resp is not None and resp.status_code == 403
            and _SUPERENCASA_FUERA_DE_URUGUAY in (resp.text or "").lower()):
        return FallaDeCadena("pais", "HTTP 403: «You don't have permission to access this resource»")
    return exc


def buscar_superencasa(term: str) -> list[ProductRecord]:
    """La búsqueda de la app en los locales de la búsqueda en vivo (locales_en_vivo), todos a la
    vez: una fila por producto y local, como Ta-Ta. La búsqueda de Scanntech trae lo que tiene
    alguna de las palabras («detergente magistral»: los 66 detergentes de Super Liro 1), así que
    pasa por score_match como en las demás. Un local que no contesta no tumba la cadena; si no
    contesta ninguno, sí. Como las demás, corre con turno (BUSQUEDAS_A_LA_VEZ, en los que la
    llaman) y, en la búsqueda liviana de gemelos, con HILOS_LIVIANA hilos como mucho (_hilos)."""
    locales = locales_en_vivo(_locales_superencasa_vivos())
    records: list[ProductRecord] = []
    errores: list[BaseException] = []
    lock = threading.Lock()

    def _una(local: dict) -> None:
        try:
            contenido, _ = articulos_de_local(local, 0, _SUPERENCASA_EN_VIVO_POR_PAGINA, term)
        except Exception as exc:
            log.warning("Super en Casa: %s no contestó — %s", local["nombre"], exc)
            with lock:
                errores.append(_falla_superencasa(exc))
            return
        parsed = []
        for art in contenido:
            rec = registro_superencasa(art, local)
            if rec is None:
                continue
            score = 100.0 if _es_codigo(term) else score_match(rec.nombre or "", term)
            if score >= _MIN_SCORE:
                parsed.append(replace(rec, relevancia=score))
        with lock:
            records.extend(parsed)

    with ThreadPoolExecutor(max_workers=_hilos(len(locales))) as ex:
        list(ex.map(_una, locales))
    falla = _falla_de_todas(errores, len(locales))
    if falla:
        raise falla
    return records


def articulos_por_codigo(local: dict, codigos: list[str], sesion=None, timeout: float = 30) -> list[ProductRecord]:
    """Los artículos de esos números en un local, con su precio (como registro_superencasa): el
    pedido por código de la app. Tarda ~1 s más cada 10 números (50 en ~5 s, el 09/12/2026). El
    que no vuelve no está en ese local. Levanta si el sitio no contestó."""
    r = (sesion or _requests).get(f"{SUPERENCASA_API}articulos/por-codigos-articulos", params={
        "empresa": local["empresa"], "local": local["local"], "codigos": ",".join(codigos),
    }, headers=_UA_HEADERS, timeout=timeout)
    r.raise_for_status()
    salida = []
    for art in articulos_de_grupos(r.json()):
        rec = registro_superencasa(art, local)
        if rec is not None:
            salida.append(rec)
    return salida


def local_de(empresa: int, local: int) -> dict:
    """El local con su nombre (de la lista guardada para la búsqueda en vivo), o con uno de
    relleno si no está en la lista."""
    id_ = f"{empresa}-{local}"
    for l in _locales_superencasa_vivos() or ():
        if l["id"] == id_:
            return l
    nombre = next((n for i, n in SUPERENCASA_EN_VIVO if i == id_), f"Local {id_}")
    return {"empresa": empresa, "local": local, "id": id_, "nombre": nombre}


def producto_superencasa(url: str, tienda: str = SUPERENCASA) -> list[ProductRecord]:
    """El artículo del link de un producto de Super en Casa (url_superencasa), en su local: [el
    registro], o [] si ya no está ahí (POR_LINK: el chequeo diario lo lee de su link)."""
    datos = datos_del_link_superencasa(url)
    if datos is None:
        return []
    empresa, local, articulo = datos
    return [replace(r, relevancia=100.0) for r in articulos_por_codigo(local_de(empresa, local), [articulo])
            if r.sku == articulo]


# ── Sodimac (la plataforma de Falabella) ──────────────────────────────────────
# Ivan (09/12/2026): «hay que agregar Sodimac». Construcción, ferretería, hogar, electro y
# jardín: ~19.000 productos en 9 departamentos, un solo precio para todo el país, en pesos o en
# dólares (los aires acondicionados, en USD). Su página es Next.js y le pide todo a su API de
# búsqueda, sin login (SODIMAC_API). Lo que se vio el 09/12/2026:
# - Buscar: `?q=<frase>&currentpage=N`, 40 por página, por relevancia. Una frase sin sentido
#   trae 1.000 «parecidos»: la relevancia la decide score_match. Con el número de un producto,
#   ese producto solo.
# - Una categoría: `/category/products?categoryId=catNNN&categoryName=…&currentpage=N`. La
#   página va en `currentpage`: con `page` contesta siempre la primera. Lo usa el scrapeo de los
#   lunes (scrapeo_total.bajar_sodimac, con sus trampas).
# - Los precios: [{"type", "symbol", "priceWithoutFormatting", "label"}] (precio_sodimac).
# - Ni la zona ni la tienda cambian el precio: probado con las zonas y las cuatro tiendas
#   (Sayago, Giannattasio, Maldonado y Plaza Italia) en la API y en las cookies, 34 de 34
#   iguales. Lo que cambia es dónde se puede retirar o a dónde se envía.
# - El link: /sodimac-uy/product/<productId>/<el nombre sin tildes, en minúsculas y con
#   guiones>/<skuId>/, como lo arma la web (iguales a los 34 links de una categoría); con otro
#   nombre, la web redirige al bueno.

SODIMAC = "Sodimac"
SODIMAC_BASE = "https://www.sodimac.com.uy"
SODIMAC_API = f"{SODIMAC_BASE}/s/search/v1/souy"
SODIMAC_POR_PAGINA = 40
# El precio que se ve, de mejor a peor: el de un evento («a pagar con cualquier medio de pago»),
# el de internet o el rebajado («AB»). Con alguno de esos, el NORMAL (con label «Normal») es el
# tachado; sin ninguno, el NORMAL es el precio. Otro tipo que no esté acá (el de una tarjeta, que
# no es para todos) no cuenta.
_SODIMAC_PRECIOS_DE_VENTA = ("EVENT", "INTERNET", "AB")
_SODIMAC_MONEDAS = {"$": "UYU", "$U": "UYU", "UYU": "UYU", "USD": "USD", "U$S": "USD", "US$": "USD"}


def precio_sodimac(precios: list[dict] | None) -> tuple[float, float | None, str] | None:
    """(precio, precio tachado, moneda) de la lista de precios de un producto de Sodimac, como lo
    muestra la página (ver _SODIMAC_PRECIOS_DE_VENTA). None si no tiene precio."""
    normal = None
    venta: list[tuple[float, str]] = []
    for p in precios or []:
        valor = _numero_positivo(p.get("priceWithoutFormatting"))
        if valor is None:
            valor = _parse_precio_uy(str(p.get("price") or ""))
            valor = valor if valor and valor > 0 else None
        if valor is None:
            continue
        simbolo = str(p.get("symbol") or "").strip().upper()
        moneda = _SODIMAC_MONEDAS.get(simbolo, simbolo or "UYU")
        tipo = str(p.get("type") or "").strip().upper()
        if tipo == "NORMAL":
            normal = (valor, moneda)
        elif tipo in _SODIMAC_PRECIOS_DE_VENTA:
            venta.append((valor, moneda))
    if venta:
        precio, moneda = min(venta)
        lista = normal[0] if normal and normal[1] == moneda and normal[0] > precio else None
        return precio, lista, moneda
    if normal:
        return normal[0], None, normal[1]
    return None


def url_sodimac(product_id, nombre: str | None, sku_id=None) -> str:
    """El link de un producto, como lo arma la web: el nombre sin tildes, en minúsculas y con
    guiones entre las palabras."""
    slug = re.sub(r"[^a-z0-9]+", "-", _sin_tildes_minusculas(nombre or "")).strip("-") or "producto"
    return f"{SODIMAC_BASE}/sodimac-uy/product/{product_id}/{slug}/{sku_id or product_id}/"


def ids_del_link_sodimac(url: str | None) -> tuple[str, str] | None:
    """(productId, skuId) del link de un producto de Sodimac (…/product/<productId>/<nombre>/<skuId>/),
    o None. Sin el skuId, el del producto."""
    if not url or not url.startswith(SODIMAC_BASE + "/"):
        return None
    partes = [p for p in urllib.parse.urlsplit(url).path.split("/") if p]
    if len(partes) < 3 or partes[:2] != ["sodimac-uy", "product"]:
        return None
    return partes[2], (partes[4] if len(partes) >= 5 else partes[2])


def registro_sodimac(raw: dict, categoria: str | None = None) -> ProductRecord | None:
    """Un producto de la búsqueda o de una categoría como registro (el skuId es el SKU), o None
    si no tiene precio.

    Disponible, «sin dato»: el producto no dice si tiene stock. Su filtro «Opciones de entrega»
    sí (el 30/12/2026, 18.824 de los 18.869 de los nueve departamentos se podían retirar en tienda),
    pero saber cuáles son los otros 45 pide bajar cada departamento otra vez con el filtro."""
    precios = precio_sodimac(raw.get("prices"))
    sku = str(raw.get("skuId") or raw.get("productId") or "").strip()
    nombre = html.unescape(" ".join(str(raw.get("displayName") or "").split()))
    if precios is None or not sku or not nombre:
        return None
    precio, lista, moneda = precios
    return ProductRecord(
        tienda=SODIMAC, url=url_sodimac(raw.get("productId") or sku, nombre, sku), nombre=nombre, precio=precio,
        precio_lista=lista, moneda=moneda, sku=sku, marca=(raw.get("brand") or None), categoria=categoria,
        disponible=SIN_DATO,
    )


def _sodimac_get(url: str, params: dict, timeout: float = 10) -> dict:
    """Un pedido a la API de Sodimac: {"data": …}. Un error que dice «no encontrado» es que no hay
    nada (una lista vacía); otro error, o una respuesta sin «data», es que no contestó."""
    r = _requests.get(url, params=params, headers=_UA_HEADERS, timeout=timeout)
    r.raise_for_status()
    datos = r.json()
    if not isinstance(datos, dict):
        raise ValueError("la respuesta no es un objeto")
    if "data" not in datos:
        errores = datos.get("errors") or []
        if errores and all(str(e.get("status")) == "404" for e in errores if isinstance(e, dict)):
            return {"data": {"results": []}}
        raise ValueError(f"la respuesta no trae «data»: {str(errores)[:150]}")
    return datos


def buscar_sodimac(term: str) -> list[ProductRecord]:
    """El buscador de la página: la primera página (los 40 más relevantes para Sodimac), con la
    relevancia de score_match. Con el número de un producto, solo ese (solo_el_del_numero)."""
    try:
        datos = _sodimac_get(SODIMAC_API, {"q": term, "currentpage": 1})
    except Exception as exc:
        log.warning("Sodimac: error buscando '%s' — %s", term, exc)
        raise falla_de(exc) from exc
    records: list[ProductRecord] = []
    for raw in (datos.get("data") or {}).get("results") or []:
        rec = registro_sodimac(raw)
        if rec is None:
            continue
        score = 100.0 if _es_codigo(term) else score_match(rec.nombre or "", term)
        if score >= _MIN_SCORE:
            records.append(replace(rec, relevancia=score))
    return solo_el_del_numero(term, records)


def producto_sodimac(url: str, tienda: str = SODIMAC) -> list[ProductRecord]:
    """El producto del link de Sodimac, buscado por su número (POR_LINK: el chequeo diario lo lee
    de su link): [el registro], o [] si ya no está. Es la misma búsqueda de Buscar precios y el
    mismo precio del scrapeo de los lunes."""
    ids = ids_del_link_sodimac(url)
    if ids is None:
        return []
    product_id, sku = ids
    datos = _sodimac_get(SODIMAC_API, {"q": product_id, "currentpage": 1})
    salida = []
    for raw in (datos.get("data") or {}).get("results") or []:
        if str(raw.get("productId") or "") != product_id:
            continue
        rec = registro_sodimac(raw)
        if rec is not None:
            salida.append(replace(rec, relevancia=100.0))
    return [r for r in salida if r.sku == sku] or salida


# Super en Casa y Sodimac también se leen por el link del producto en el chequeo diario (ver
# POR_LINK más arriba): Super en Casa, en su local (el link dice cuál); Sodimac, por su número.
POR_LINK.update({SUPERENCASA: producto_superencasa, SODIMAC: producto_sodimac})
_BASE_DEL_LINK.update({SUPERENCASA: SUPERENCASA_BASE, SODIMAC: SODIMAC_BASE})


# ── Orquestador ───────────────────────────────────────────────────────────────

# LOi queda afuera de la selección por defecto: a diferencia del resto de estas
# cadenas (supermercados/farmacias/electro que compiten directo con nuestro
# rubro), LOi es un catálogo general (celulares, hogar, belleza...) sin
# relación con la mayoría de lo que se busca acá — traerlo siempre significaría
# gastar presupuesto de su rate limit documentado en búsquedas donde nunca iba
# a aparecer (ej. "coca cola"). Se busca solo si el usuario la selecciona a
# propósito desde el filtro de cadenas.
# Las cinco del 07/12/2026 (Farmacity y San Roque, farmacias como FarmaShop;
# El Clon y Divino, hogar como Electrohogar o Estación Hogar; Mosca, papelería
# y juguetería) van por defecto, como las de su rubro: ninguna publica un
# límite de consultas y cada una es un solo pedido por búsqueda.
# Sodimac (hogar y construcción, como Estación Hogar), del 09/12/2026, también:
# un pedido por búsqueda.
# Las que no dejan entrar al servidor de la plataforma (DESDE_LA_OFICINA) no:
# - Super en Casa no deja entrar a servidores de fuera de Uruguay y el de la
#   plataforma está en Estados Unidos (ver _SUPERENCASA_FUERA_DE_URUGUAY). Ivan,
#   10/12/2026: sale de la búsqueda en vivo y se baja desde la PC de la oficina,
#   avisándole antes.
# - Electrohogar le contesta al servidor con su verificación anti-robots en vez de
#   los productos (ver _VERIFICACION_ANTI_ROBOTS), desde por lo menos el 21/12/2026;
#   desde una PC en Uruguay anda. Ivan, 29/12/2026: igual que Super en Casa.
# Tampoco se miran en el chequeo diario de las listas (watchlist_service: sus
# productos quedan, con el aviso) ni en el scrapeo de los lunes en el servidor
# (veredicto_scrapeo.NO_DESDE_EL_SERVIDOR). Su búsqueda queda en
# _tareas_disponibles para probarla (probar_cadena, probar_cadena_en_vivo.py) el
# día que nos dejen entrar; la plataforma no la prueba sola (soporte_cadenas._se_busca).
DESDE_LA_OFICINA = {
    SUPERENCASA: "no deja entrar a servidores de fuera de Uruguay, como el de la plataforma",
    "Electrohogar": "no deja entrar al servidor de la plataforma (le contesta con una verificación anti-robots)",
}
_CADENAS_DEFAULT = [
    "Ta-Ta", "ElDorado", "GDU", "FarmaShop", "Botiga", "Pigalle",
    "CoverCompany", "DIMM", "Stienda", "Fama",
    "Zona Tecno", "AMV", "Estación Hogar",
    "Farmacity", "SanRoque", "ElClon", "Mosca", "Divino",
    SODIMAC,
]
_CADENAS_OPT_IN = ["LOi"]
_DESDE_LA_OFICINA = list(DESDE_LA_OFICINA)
_CADENAS_TODAS  = _CADENAS_DEFAULT + _CADENAS_OPT_IN


def _tareas_disponibles(term: str, cache_dir: Path) -> dict[str, tuple]:
    return {
        "Ta-Ta":         (buscar_tata,         (term,)),
        "ElDorado":      (buscar_eldorado,     (term,)),
        "GDU":           (buscar_gdu,          (term, cache_dir)),
        "FarmaShop":     (buscar_farmashop,    (term,)),
        "Botiga":        (buscar_botiga,       (term,)),
        "Pigalle":       (buscar_pigalle,      (term,)),
        "Electrohogar":  (buscar_electrohogar, (term,)),
        "CoverCompany":  (buscar_covercompany, (term,)),
        "DIMM":          (buscar_dimm,         (term,)),
        "Stienda":       (buscar_stienda,      (term,)),
        "Fama":          (buscar_fama,         (term,)),
        "Zona Tecno":    (buscar_zonatecno,    (term,)),
        "AMV":           (buscar_amv,          (term,)),
        "Estación Hogar": (buscar_estacionhogar, (term,)),
        "Farmacity":     (buscar_farmacity,    (term,)),
        "SanRoque":      (buscar_sanroque,     (term,)),
        "ElClon":        (buscar_elclon,       (term,)),
        "Mosca":         (buscar_mosca,        (term,)),
        "Divino":        (buscar_divino,       (term,)),
        SUPERENCASA:     (buscar_superencasa,  (term,)),
        SODIMAC:         (buscar_sodimac,      (term,)),
        "LOi":           (buscar_loi,          (term,)),
    }


def buscar_todas_con_fallas(
    term: str,
    cache_dir: Path = _DATA_DIR,
    cadenas: list[str] | None = None,
    liviana: bool = False,
    tanda: bool = False,
) -> tuple[dict[str, list[ProductRecord]], dict[str, FallaDeCadena]]:
    """Busca `term` en las cadenas seleccionadas en paralelo (todas las de
    _CADENAS_DEFAULT si `cadenas` es None — ver _CADENAS_OPT_IN), de a
    BUSQUEDAS_A_LA_VEZ en todo el proceso. Devuelve ({cadena: [ProductRecord,
    ...]}, {cadena: FallaDeCadena}): las que contestaron (aunque sea sin nada)
    y, aparte, las que no. Nunca lanza. `liviana`: la de gemelos (ver
    BUSQUEDAS_A_LA_VEZ). `tanda`: la de una tanda de «Buscar pares», con sus
    turnos (TANDA_A_LA_VEZ)."""
    seleccion = set(cadenas) if cadenas is not None else set(_CADENAS_DEFAULT)
    activas = {c: t for c, t in _tareas_disponibles(term, cache_dir).items() if c in seleccion}

    resultados: dict[str, list[ProductRecord]] = {}
    fallas: dict[str, FallaDeCadena] = {}
    de_tanda = (True,) if tanda else ()   # sin tanda, _con_turno se llama como siempre

    def anotar(cadena: str, hacer) -> None:
        try:
            resultados[cadena] = hacer()
            log.info("live_search: %s — %d registros para '%s'", cadena, len(resultados[cadena]), term)
        except Exception as exc:
            fallas[cadena] = falla_de(exc)
            log.warning("live_search: %s no respondió — %s", cadena, fallas[cadena])

    if len(activas) == 1:
        # Una sola cadena (gemelos busca de a una): en este hilo, sin abrir otro.
        cadena, (fn, args) = next(iter(activas.items()))
        anotar(cadena, lambda: _con_turno(fn, args, liviana, *de_tanda))
        return resultados, fallas
    with ThreadPoolExecutor(max_workers=max(len(activas), 1)) as ex:
        futs = {cadena: ex.submit(_con_turno, fn, args, liviana, *de_tanda) for cadena, (fn, args) in activas.items()}
        for cadena, fut in futs.items():
            anotar(cadena, fut.result)

    return resultados, fallas


def buscar_todas(
    term: str,
    cache_dir: Path = _DATA_DIR,
    cadenas: list[str] | None = None,
) -> dict[str, list[ProductRecord]]:
    """Como buscar_todas_con_fallas, sin las fallas: una cadena que no
    contestó vuelve con la lista vacía. Lo nuevo usa la otra (03/12/2026)."""
    resultados, fallas = buscar_todas_con_fallas(term, cache_dir, cadenas)
    return {**resultados, **{c: [] for c in fallas}}


def buscar_todas_streaming(term: str, cache_dir: Path = _DATA_DIR, cadenas: list[str] | None = None):
    """Generador síncrono que hace yield de (cadena, records, falla) en orden
    de llegada. La cadena más rápida aparece primero — ideal para streaming
    SSE. `falla` es None si la cadena contestó, o la FallaDeCadena si no.
    `cadenas` selecciona qué cadenas consultar (_CADENAS_DEFAULT si es None)."""
    seleccion = set(cadenas) if cadenas is not None else set(_CADENAS_DEFAULT)
    activas = {c: t for c, t in _tareas_disponibles(term, cache_dir).items() if c in seleccion}

    with ThreadPoolExecutor(max_workers=max(len(activas), 1)) as ex:
        futs = {ex.submit(_con_turno, fn, args): cadena for cadena, (fn, args) in activas.items()}
        for fut in as_completed(futs):
            cadena = futs[fut]
            try:
                records = fut.result()
                log.info("live_search streaming: %s — %d registros para '%s'", cadena, len(records), term)
                yield cadena, records, None
            except Exception as exc:
                falla = falla_de(exc)
                log.warning("live_search streaming: %s no respondió — %s", cadena, falla)
                yield cadena, [], falla


# Para probar si una cadena anda (soporte_cadenas.py la vuelve a probar sola,
# y el Escuadrón lo usa para reproducir: backend/scripts/probar_cadena_en_vivo.py).
# Algo que esas cadenas siempre tienen; si contesta, anda (aunque no traiga nada).
TERMINO_DE_PRUEBA = {
    "Ta-Ta": "leche", "ElDorado": "leche", "GDU": "leche",
    "FarmaShop": "shampoo", "Botiga": "shampoo", "Pigalle": "shampoo",
    "CoverCompany": "funda",
    "Farmacity": "shampoo", "SanRoque": "shampoo", "ElClon": "detergente",
    "Mosca": "cuaderno", "Divino": "silla",
    SUPERENCASA: "leche", SODIMAC: "pintura",
}
TERMINO_DE_PRUEBA_POR_DEFECTO = "televisor"


def probar_cadena(cadena: str, termino: str | None = None, cache_dir: Path = _DATA_DIR) -> dict:
    """Busca en una sola cadena y dice cómo le fue, sin productos: {"cadena",
    "anda", "productos" (cuántos), y si no anda "tipo", "motivo", "detalle"}."""
    tareas = _tareas_disponibles(termino or TERMINO_DE_PRUEBA.get(cadena, TERMINO_DE_PRUEBA_POR_DEFECTO), cache_dir)
    if cadena not in tareas:
        raise ValueError(f"No conozco la cadena {cadena!r}")
    fn, args = tareas[cadena]
    try:
        records = _con_turno(fn, args)
    except Exception as exc:
        return {"cadena": cadena, "anda": False, "productos": 0, **falla_de(exc).como_dict()}
    return {"cadena": cadena, "anda": True, "productos": len(records)}


# ── Caché corto de resultados ──────────────────────────────────────────────────
# Una sola búsqueda ya dispara ~40-70 requests HTTP repartidos en ~11 sitios
# externos (15 sucursales de Ta-Ta, 17 de El Dorado, paginado de GDU/Magento,
# etc.) y ninguna de esas cadenas —salvo LOi, que publica su propio límite—
# tiene rate limit propio. Un doble clic, un usuario indeciso reintentando el
# mismo término, o un script pegándole seguido al endpoint repite ese fan-out
# completo cada vez. Este caché de 60s evita repetir el trabajo (y el tráfico
# hacia terceros) cuando el mismo término + misma selección de cadenas ya se
# buscó hace poco; el rate limit en la ruta HTTP (ver precios.py) cubre el caso
# de términos distintos buscados muy seguido, que esto no puede prevenir.
_CACHE_TTL = 60.0  # segundos
_cache_lock = threading.Lock()
_cache: dict[tuple, tuple[float, dict]] = {}


def _cache_key(term: str, cadenas: list[str], liviana: bool = False) -> tuple:
    # La liviana trae otra cosa (GDU, un registro por producto): va aparte.
    return (term.strip().lower(), tuple(sorted(cadenas))) + (("liviana",) if liviana else ())


def _cache_get(key: tuple) -> dict | None:
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < _CACHE_TTL:
            return hit[1]
        return None


def _cache_put(key: tuple, value: dict) -> None:
    now = time.monotonic()
    with _cache_lock:
        _cache[key] = (now, value)
        # Purga oportunista de entradas vencidas en cada escritura — con un TTL
        # de 60s esto acota el tamaño del dict a lo buscado en la última
        # ventana, en vez de crecer sin límite durante la vida del proceso.
        vencidas = [k for k, (ts, _) in _cache.items() if now - ts >= _CACHE_TTL]
        for k in vencidas:
            del _cache[k]


def buscar_todas_cached_con_fallas(
    term: str,
    cache_dir: Path = _DATA_DIR,
    cadenas: list[str] | None = None,
    liviana: bool = False,
    tanda: bool = False,
) -> tuple[dict[str, list[ProductRecord]], dict[str, FallaDeCadena]]:
    """Como buscar_todas_con_fallas, pero sirve del caché de 60s si el mismo
    término (+ misma selección de cadenas) ya se buscó recientemente. Una
    búsqueda con alguna cadena que no contestó no se guarda: la próxima la
    vuelve a probar en vez de repetir la falla durante un minuto."""
    seleccion = cadenas if cadenas is not None else _CADENAS_DEFAULT
    key = _cache_key(term, seleccion, liviana)
    cached = _cache_get(key)
    if cached is not None:
        return cached, {}
    resultado, fallas = buscar_todas_con_fallas(term, cache_dir, cadenas, liviana=liviana, tanda=tanda)
    if not fallas:
        _cache_put(key, resultado)
    return resultado, fallas


def buscar_todas_cached(
    term: str,
    cache_dir: Path = _DATA_DIR,
    cadenas: list[str] | None = None,
) -> dict[str, list[ProductRecord]]:
    """Como buscar_todas_cached_con_fallas, sin las fallas (las que no
    contestaron vuelven con la lista vacía)."""
    resultado, fallas = buscar_todas_cached_con_fallas(term, cache_dir, cadenas)
    return {**resultado, **{c: [] for c in fallas}}


def buscar_todas_streaming_cached(term: str, cache_dir: Path = _DATA_DIR, cadenas: list[str] | None = None):
    """Como buscar_todas_streaming, pero si hay un resultado cacheado reciente
    para el mismo término + cadenas lo sirve de una sola vez (no hay nada que
    esperar) en vez de volver a golpear las cadenas externas."""
    seleccion = cadenas if cadenas is not None else _CADENAS_DEFAULT
    key = _cache_key(term, seleccion)
    cached = _cache_get(key)
    if cached is not None:
        for cadena, records in cached.items():
            yield cadena, records, None
        return

    acumulado: dict[str, list[ProductRecord]] = {}
    alguna_fallo = False
    for cadena, records, falla in buscar_todas_streaming(term, cache_dir, cadenas):
        if falla is None:
            acumulado[cadena] = records
        else:
            alguna_fallo = True
        yield cadena, records, falla
    # Con alguna que no contestó no se guarda (ver buscar_todas_cached_con_fallas).
    if not alguna_fallo:
        _cache_put(key, acumulado)
