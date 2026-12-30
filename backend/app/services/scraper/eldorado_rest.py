"""
eldorado_rest.py — Scraper de El Dorado via VTEX IO Intelligent Search.

Una fila por (producto × sucursal) — 17 tiendas en Uruguay.
Precios con regionId para el precio real de cada tienda (varían por departamento).

APIs:
  /api/checkout/pub/regions                  → regionId por código postal (usado
                                                para descubrir los IDs; están
                                                hardcodeados en SUCURSALES abajo)
  /_v/api/intelligent-search/product_search  → precios + catálogo con regionId

El buscador deja pedir hasta 50 páginas de hasta 100 productos por consulta
(5.000; más allá contesta HTTP 400). Con páginas de 50, como antes, el corte
quedaba en 2.500 y faltaba el 75% del catálogo. El catálogo completo se baja
por departamento (`category-1/<slug>` en la ruta), ordenado por nombre, y si un
departamento pasa de 5.000 se trocea por sus subcategorías (las facetas del
buscador). Probado el 02/12/2026: Montevideo 9.983 de 9.983.
"""

import logging
import time
from typing import Iterator

import requests

from . import cotizaciones
from .adapters import NO, SI, SIN_DATO, ProductRecord

log = logging.getLogger(__name__)

_UA      = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0"
_BASE    = "https://www.eldorado.com.uy"
_IS_URL  = f"{_BASE}/_v/api/intelligent-search/product_search"
_IS_PAGE = 50
_IS_MAX  = 2499   # la búsqueda en vivo sigue con páginas de 50 (no necesita más)
_IS_PAGINA = 100  # el máximo por página
_IS_TOPE = 5000   # el máximo por consulta: 50 páginas de 100

# Los departamentos (category-1) por si el árbol en vivo no contesta.
DEPARTAMENTOS = ["bebidas", "comestibles", "cuidado-personal", "ferreteria", "hogar",
                 "electro-audio-y-tv", "limpieza", "mascotas", "temporada-y-festivos",
                 "kiosko", "frescos", "tienda"]

_HEADERS = {
    "User-Agent": _UA,
    "Accept":     "application/json",
}

# ── Tiendas con regionId (obtenidos via /api/checkout/pub/regions + CP) ───────

SUCURSALES = [
    {"id": "eldoradouy2099", "nombre": "Montevideo",         "region_id": "v2.DD35665D6A73D8DCA70480411AD8CAA4"},
    {"id": "eldoradouy770",  "nombre": "La Paz",             "region_id": "v2.304A1DEFCB2E4B29E2DD3441ABD2E0A2"},
    {"id": "eldoradouy765",  "nombre": "Ciudad de la Costa", "region_id": "v2.B2FD9AE189A8BB61E36DC1662DD8CF2B"},
    {"id": "eldoradouy761",  "nombre": "Barros Blancos",     "region_id": "v2.E621B8D5AECA52D35DE77A393A734C2E"},
    {"id": "eldoradouy950",  "nombre": "Maldonado",          "region_id": "v2.7FEF430037A06712D4072D9A8F12ACC9"},
    {"id": "eldoradouy554",  "nombre": "San Carlos",         "region_id": "v2.1F8E022C7447B730FC86F0E92464D1C6"},
    {"id": "eldoradouy550",  "nombre": "Punta del Este",     "region_id": "v2.0BB7FC0C99CF9FD34C25B753FBC5F147"},
    {"id": "eldoradouy830",  "nombre": "Rocha",              "region_id": "v2.26432E369E1543ACC1E5167AF313685C"},
    {"id": "eldoradouy880",  "nombre": "Rocha Centro",       "region_id": "v2.F17CC5856BAA58DD72193116D68902C5"},
    {"id": "eldoradouy470",  "nombre": "Colonia",            "region_id": "v2.F5930DA9396D2913B7BA36C2EE557C95"},
    {"id": "eldoradouy620",  "nombre": "Treinta y Tres",     "region_id": "v2.36FDA2809DB75E8DF80673E230CF58B2"},
    {"id": "eldoradouy2610", "nombre": "Salto",              "region_id": "v2.15205C22914B42269AA9E6CC07AE0D54"},
    {"id": "eldoradouy1710", "nombre": "Paysandú",           "region_id": "v2.8D872B090EE3E9398F8041B3F5DCEFE8"},
    {"id": "eldoradouy2310", "nombre": "Tacuarembó",         "region_id": "v2.B4841C53A78B32B3A14A567A4881821F"},
    {"id": "eldoradouy1410", "nombre": "Durazno",            "region_id": "v2.808DE92B37CB259A492482D11A9F1955"},
    {"id": "eldoradouy2410", "nombre": "Rivera",             "region_id": "v2.B564BD1B4559562BA5DD10EAAB42E0AC"},
    {"id": "eldoradouy2510", "nombre": "Florida",            "region_id": "v2.86F646CDE3A12758759620B06035858D"},
]


# ── HTTP helpers ──────────────────────────────────────────────────────────────

def _get(url: str, params: dict, timeout: int = 8, fast_fail: bool = False) -> requests.Response:
    max_attempts = 2 if fast_fail else 3
    for attempt in range(1, max_attempts + 1):
        try:
            r = requests.get(url, params=params, headers=_HEADERS, timeout=timeout)
            if r.status_code in (200, 206):
                return r
            if r.status_code == 429:
                if fast_fail:
                    raise RuntimeError(f"ElDorado: rate limit (live search fast-fail)")
                wait = int(r.headers.get("Retry-After", 30))
                log.warning("ElDorado: rate limit — esperando %ds", wait)
                time.sleep(wait)
                continue
            log.warning("ElDorado: HTTP %d intento %d/%d — %s", r.status_code, attempt, max_attempts, url)
        except requests.exceptions.Timeout:
            log.warning("ElDorado: timeout intento %d/%d", attempt, max_attempts)
        except requests.exceptions.ConnectionError as e:
            log.warning("ElDorado: conexión intento %d/%d — %s", attempt, max_attempts, e)
        if attempt < max_attempts and not fast_fail:
            time.sleep(2 ** attempt)
    raise RuntimeError(f"ElDorado: fallo definitivo tras {max_attempts} intentos — {url}")


# ── Iterador de productos via Intelligent Search ──────────────────────────────

def _iter_store_is(region_id: str) -> Iterator[dict]:
    """
    Itera los productos de una tienda via IS con su regionId.

    La IS de ElDorado no soporta filtrado por categoría (fq= → HTTP 400) ni
    ordenamiento (sort= → HTTP 400).  Se accede directamente desde la posición
    0 hasta _IS_MAX (2499).  Más allá de ese valor la API devuelve HTTP 400.
    """
    from_idx = 0

    while from_idx <= _IS_MAX:
        to_idx = min(from_idx + _IS_PAGE - 1, _IS_MAX)
        r = _get(_IS_URL, {
            "query":                "",
            "count":                _IS_PAGE,
            "locale":               "es-UY",
            "from":                 from_idx,
            "to":                   to_idx,
            "regionId":             region_id,
            "hideUnavailableItems": "false",
        })
        data     = r.json()
        products = data.get("products") or []
        if not products:
            break

        for p in products:
            yield p

        from_idx = to_idx + 1
        time.sleep(0.05)


# ── Catálogo completo (scrapeo total) ─────────────────────────────────────────

def departamentos() -> list[str]:
    """Los departamentos de El Dorado, de su árbol de categorías en vivo."""
    r = _get(f"{_BASE}/api/catalog_system/pub/category/tree/1", {}, timeout=15)
    return [n["url"].rstrip("/").rsplit("/", 1)[-1] for n in r.json() if n.get("url")]


def buscar(ruta: str, region_id: str, desde: int, hasta: int, orden: str = "name:asc") -> dict:
    """Una página del buscador para una ruta de categorías (\"\" = todo)."""
    url = f"{_IS_URL}/{ruta}" if ruta else _IS_URL
    r = _get(url, {
        "query": "", "count": hasta - desde + 1, "locale": "es-UY",
        "from": desde, "to": hasta, "regionId": region_id,
        "hideUnavailableItems": "false", "sort": orden,
    }, timeout=30)
    return r.json() or {}


def subcategorias(ruta: str, region_id: str) -> list[str]:
    """Las rutas de las hijas de una ruta (category-N+1), de las facetas."""
    nivel = ruta.count("category-") + 1
    r = _get(f"{_BASE}/_v/api/intelligent-search/facets/{ruta}",
             {"query": "", "locale": "es-UY", "regionId": region_id}, timeout=30)
    for f in (r.json() or {}).get("facets") or []:
        if f.get("key") == f"category-{nivel}":
            return [f"{ruta}/category-{nivel}/{v['value']}" for v in f.get("values") or [] if v.get("value")]
    return []


def en_dolares(raw: dict) -> bool:
    """Si el producto se muestra en dólares: la propiedad «precioDolar» (la que
    mira la página). La API lo da en pesos; la página lo pasa con su cotización."""
    for prop in raw.get("properties") or []:
        if prop.get("name") == "precioDolar":
            return "true" in [str(v).lower() for v in prop.get("values") or []]
    return str((raw.get("precioDolar") or [""])[0]).lower() == "true"   # el catálogo viejo


def _como_se_muestra(raw: dict, precio: float, lista: float | None) -> tuple[float, float | None, str]:
    """El precio, el de lista y la moneda como los muestra la página."""
    if en_dolares(raw):
        tasa = cotizaciones.tasa("ElDorado")
        if tasa:
            return cotizaciones.a_dolares(precio, tasa), cotizaciones.a_dolares(lista, tasa), "USD"
    return precio, lista, "UYU"


def parse_items(raw: dict, sucursal: dict) -> list[ProductRecord]:
    """Un registro por SKU (ítem) con precio: dos SKU del mismo producto son dos
    filas (Ivan, 02/12/2026). `_parse_product_is` (uno por producto) queda para la
    búsqueda en vivo."""
    return registros_vtex(raw, "ElDorado", _BASE, sucursal=sucursal, como_se_muestra=_como_se_muestra)


def disponible_vtex(offer: dict) -> str:
    """Si se puede comprar un SKU de VTEX, de su commertialOffer (el de esa región, en El Dorado).
    `IsAvailable` si viene (Farmacity, el catálogo viejo); si no, `AvailableQuantity` (el buscador
    nuevo de El Dorado no trae IsAvailable). Lo que no tiene stock viene igual con su último precio:
    medido el 30/12/2026, 82 de 576 SKU en electro y ferretería de El Dorado Florida (cantidad 0) y
    169 de 372 en Farmacity (IsAvailable false). La cantidad no se guarda: El Dorado da 10.000 (el
    tope de VTEX) o 0, y Farmacity escalones (1, 10, 100), no lo que hay."""
    if offer.get("IsAvailable") is not None:
        return SI if offer["IsAvailable"] else NO
    cantidad = offer.get("AvailableQuantity")
    if cantidad is None:
        return SIN_DATO
    try:
        return SI if float(cantidad) > 0 else NO
    except (TypeError, ValueError):
        return SIN_DATO


def registros_vtex(raw: dict, tienda: str, base: str, sucursal: dict | None = None,
                   sku_del_item: bool = False, como_se_muestra=None) -> list[ProductRecord]:
    """Un producto de VTEX (el catálogo viejo, /api/catalog_system, o el
    buscador nuevo, que trae los mismos campos) como un registro por SKU con
    precio. Lo usan El Dorado (por tienda, con su conversión a dólares) y
    Farmacity (sin sucursales, en pesos: 07/12/2026).

    - El SKU es el RefId (lo que guarda El Dorado) o, con `sku_del_item`, el
      skuId del ítem (Farmacity: su RefId a veces falta, y el chequeo diario
      pide por skuId).
    - `como_se_muestra(raw, precio, lista)` → (precio, lista, moneda); sin
      ella, en pesos, tal cual.
    - Sin precio (0 o nada) no hay registro; con precio y sin stock, sí, con
      disponible «no» (disponible_vtex)."""
    link_text = raw.get("linkText", "")
    items = raw.get("items") or []
    if not link_text or not items:
        return []
    cats = raw.get("categories") or []
    cat = cats[0].strip("/").replace("/", " > ") if cats else None
    nombre = raw.get("productName") or raw.get("productTitle")
    out = []
    for it in items:
        offer = (it.get("sellers") or [{}])[0].get("commertialOffer", {})
        precio = offer.get("Price")
        if not precio:
            continue
        lista = offer.get("ListPrice")
        if sku_del_item:
            sku = it.get("itemId")
        else:
            ref_ids = it.get("referenceId") or []
            sku = (ref_ids[0].get("Value") if ref_ids else None) or it.get("itemId")
        lista = float(lista) if lista and lista != precio else None
        if como_se_muestra is not None:
            precio_v, lista_v, moneda = como_se_muestra(raw, float(precio), lista)
        else:
            precio_v, lista_v, moneda = float(precio), lista, "UYU"
        out.append(ProductRecord(
            tienda=tienda, url=f"{base}/{link_text}/p",
            nombre=(it.get("nameComplete") or nombre) if len(items) > 1 else nombre,
            precio=precio_v, precio_lista=lista_v, moneda=moneda,
            sku=str(sku) if sku else None, barcode=str(it["ean"]) if it.get("ean") else None,
            marca=raw.get("brand") or None, categoria=cat,
            sucursal_id=sucursal["id"] if sucursal else None,
            sucursal_nombre=sucursal["nombre"] if sucursal else None,
            disponible=disponible_vtex(offer),
        ))
    return out


# ── Parser de productos ───────────────────────────────────────────────────────

def _parse_product_is(raw: dict, sucursal: dict) -> ProductRecord | None:
    link_text = raw.get("linkText", "")
    if not link_text:
        return None

    items = raw.get("items") or []
    if not items:
        return None

    # Preferir primer SKU con stock; si no, usar el primero disponible
    sku_item = None
    for it in items:
        sellers = it.get("sellers") or []
        if sellers and sellers[0].get("commertialOffer", {}).get("AvailableQuantity", 0) > 0:
            sku_item = it
            break
    if sku_item is None:
        sku_item = items[0]

    offer  = (sku_item.get("sellers") or [{}])[0].get("commertialOffer", {})
    precio = offer.get("Price")
    lista  = offer.get("ListPrice")

    if not precio:  # None o 0 — producto sin precio en esta sucursal
        return None

    ref_ids = sku_item.get("referenceId") or []
    sku     = ref_ids[0].get("Value") if ref_ids else sku_item.get("itemId")
    barcode = sku_item.get("ean") or None

    cats = raw.get("categories") or []
    cat  = cats[0].strip("/").replace("/", " > ") if cats else None

    precio_v, lista_v, moneda = _como_se_muestra(
        raw, float(precio), float(lista) if lista and lista != precio else None)
    return ProductRecord(
        tienda          = "ElDorado",
        url             = f"{_BASE}/{link_text}/p",
        nombre          = raw.get("productName") or raw.get("productTitle"),
        precio          = precio_v,
        precio_lista    = lista_v,
        moneda          = moneda,
        sku             = str(sku) if sku else None,
        barcode         = str(barcode) if barcode else None,
        marca           = raw.get("brand") or None,
        categoria       = cat,
        sucursal_id     = sucursal["id"],
        sucursal_nombre = sucursal["nombre"],
    )


