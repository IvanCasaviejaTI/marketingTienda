"""
por_codigo.py — precios de muchos productos juntos, por el código que cada
cadena le da al producto, para el chequeo diario de las listas de monitoreo.

Ivan (03/12/2026): las listas van a tener miles de productos de otras cadenas
relacionados con los de Tienda Inglesa, y buscarlos de a uno (live_search, con
el término que los encontró) no entra en un día. Acá se piden de a muchos, con
el código que ya está guardado en el ítem y en la sucursal que sigue:

- GDU (Disco, Devoto, Géant): el número de producto (el del link). Es lo mismo
  que hace buscar_gdu con un número: el catálogo (filtro `Ids`) da el nombre y
  si se vende en dólares, y la API de precios da todas las sucursales de las
  tres cadenas. Las dos aceptan 100 productos por pedido.
- Ta-Ta y El Dorado (VTEX): la simulación del carrito
  (/api/checkout/pub/orderForms/simulation) con el vendedor de la sucursal (el
  sucursal_id del ítem: «tatauyrivera», «eldoradouy470»…). Devuelve el mismo
  precio y precio de lista que su buscador en esa región (comprobado el
  03/12/2026; `price`, no `sellingPrice`, que a veces suma promociones de
  carrito). Acepta hasta 300 ítems; se piden de a 100. Ta-Ta guarda el skuId;
  El Dorado guarda el RefId, que se pasa a skuId con el buscador del catálogo
  (50 por pedido; el par no cambia y queda en memoria).
- FarmaShop y Botiga (Magento, el mismo servidor): el filtro por SKU de su
  GraphQL no devuelve nada, pero la búsqueda por SKU sí, y se pueden mandar 10
  búsquedas en un pedido (su tope de alias).

Regla de Ivan para lo que no vuelve: si el lote de una sucursal salió bien y
un producto no está, es que no está cargado en esa sucursal (no hay stock, no
lo venden ahí, no llegó). No es un error: se devuelve None, lo mismo que la
búsqueda uno por uno cuando no lo encuentra. Si el lote falla (la cadena no
contestó después de los reintentos) o vuelve vacío entero, ese grupo no se
devuelve y el chequeo lo busca uno por uno, como siempre.
"""

import html
import json
import logging
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

import requests

from . import eldorado_rest as eldorado
from . import gdu_rest as gdu
from . import tata_graphql as tata
from .adapters import ProductRecord

log = logging.getLogger(__name__)

Par = tuple[str, str | None]            # (código de la cadena, sucursal_id)
Respuesta = dict[Par, ProductRecord | None]

PAUSA_ENTRE_LOTES = 0.2   # segundos, entre dos pedidos seguidos al mismo sitio
_ESPERA_429_TOPE = 60     # lo más que se espera si el sitio pide esperar
_INTENTOS = 3

_TATA_VTEX = "https://tatauy.vtexcommercestable.com.br"  # www.tata.com.uy no publica /api/checkout
_TATA_CANAL = "4"
_ELDORADO_CANAL = "1"
_LOTE_VTEX = 100          # la simulación acepta 300 («el carrito alcanzó el límite»)
_LOTE_REFID = 50          # el buscador del catálogo devuelve 50 productos por página
_LOTE_MAGENTO = 10        # «Max Aliases in query should be 10»

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
_JSON = {"User-Agent": _UA, "Accept": "application/json", "Content-Type": "application/json"}

_MIEMBROS_DE_GDU = ("Disco", "Devoto", "Geant")
_SELLERS_TATA = {s["seller_id"]: s for s in tata.SUCURSALES}
_SUCURSALES_ELDORADO = {s["id"]: s for s in eldorado.SUCURSALES}
_MAGENTO = {"FarmaShop": "https://tienda.farmashop.com.uy", "Botiga": "https://botiga.farmashop.com.uy"}

# El RefId de El Dorado → su skuId. No cambia: se guarda lo que se va sabiendo
# (acotado por el catálogo, unos 10.000 productos).
_SKU_DE_REFID: dict[str, str] = {}


def sitio_para(tienda: str, codigo: str | None, sucursal_id: str | None) -> str | None:
    """A qué consulta por código va un ítem, o None si va uno por uno: cadena
    sin consulta en lote, sin código guardado o sin la sucursal que sigue."""
    if not codigo:
        return None
    if tienda in _MIEMBROS_DE_GDU:
        return "GDU" if codigo.isdigit() and sucursal_id else None
    if tienda == "Ta-Ta":
        return "Ta-Ta" if sucursal_id in _SELLERS_TATA else None
    if tienda == "ElDorado":
        return "ElDorado" if sucursal_id in _SUCURSALES_ELDORADO else None
    if tienda in _MAGENTO:
        return tienda
    return None


# ── HTTP ──────────────────────────────────────────────────────────────────────

def _segundos(retry_after: str | None) -> int:
    try:
        return min(max(int(retry_after), 1), _ESPERA_429_TOPE)
    except (TypeError, ValueError):
        return 30


def _post(sesion: requests.Session, url: str, **kwargs) -> requests.Response:
    """POST con reintentos: ante un 429 espera lo que pide el sitio (hasta un
    minuto); ante un 5xx, un timeout o un corte, 2 y 4 segundos."""
    ultimo = None
    for intento in range(1, _INTENTOS + 1):
        try:
            r = sesion.post(url, timeout=20, **kwargs)
            if r.status_code == 200:
                return r
            if r.status_code == 429:
                espera = _segundos(r.headers.get("Retry-After"))
                log.warning("por_codigo: %s pide esperar %d s (429)", url, espera)
                time.sleep(espera)
                continue
            ultimo = f"HTTP {r.status_code}"
            if r.status_code < 500:
                break
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            ultimo = str(exc)
        if intento < _INTENTOS:
            time.sleep(2 ** intento)
    raise RuntimeError(f"por_codigo: {url} no contestó ({ultimo})")


def _sesion() -> requests.Session:
    s = requests.Session()
    s.headers.update(_JSON)
    return s


# ── GDU ───────────────────────────────────────────────────────────────────────

def lote_gdu(pares: list[Par], sesion: requests.Session, cache_dir: Path) -> Respuesta:
    """Hasta 100 productos de GDU, cada uno en su sucursal."""
    ids = list(dict.fromkeys(c for c, _ in pares))
    r = gdu._llamar(
        sesion, "GET", f"{gdu._BASE_PRODS}/api/accounts/{gdu._ACCOUNT}/products",
        params=[("Page", 1), ("ItemsPerPage", gdu._PAGE_SIZE)] + [("Ids", i) for i in ids],
    )
    datos = r.json()
    # Si el filtro se ignorara (otros nombres de parámetro devuelven el
    # catálogo entero, 87.000 productos), todo parecería «no está»: falla.
    if (datos.get("totalItemCount") or 0) > len(ids):
        raise RuntimeError("GDU: el catálogo no filtró por Ids")
    nombres, barcodes, categorias, en_dolares = {}, {}, {}, set()
    for item in datos.get("items") or []:
        pid = item["id"]
        nombres[pid] = (item.get("description") or {}).get("name", pid)
        codigos = item.get("barcodes") or []
        barcodes[pid] = codigos[0].get("barcode") if codigos else None
        categorias[pid] = None
        for df in item.get("dynamicFields") or []:
            if df.get("fieldName") == "FILTER|Categoría":
                categorias[pid] = df.get("fieldValue")
            elif df.get("fieldName") == "FRONT_BACKEND|precioDolar" and str(df.get("fieldValue")).lower() == "true":
                en_dolares.add(pid)
    salida: list[ProductRecord] = []
    if nombres:
        gdu._parse_prices(
            gdu._get_prices_batch(sesion, list(nombres)), nombres, barcodes, categorias,
            gdu._load_branch_meta(), salida, precio_dolar_ids=en_dolares,
            cotizacion_compra=gdu._get_cotizacion_compra(cache_dir) if en_dolares else None,
        )
    # Como buscar_gdu: el link sin ?sc= y relevancia 100 (se buscó por número).
    por_par = {(rec.sku, rec.sucursal_id): replace(rec, url=rec.url.split("?")[0], relevancia=100.0)
               for rec in salida}
    return {par: por_par.get(par) for par in pares}


# ── Ta-Ta y El Dorado (VTEX) ──────────────────────────────────────────────────

def _simular(sesion: requests.Session, base: str, canal: str, seller: str, skus: list[str]) -> dict:
    """{skuId: ítem de la simulación} de los que ese vendedor tiene para vender."""
    r = _post(sesion, f"{base}/api/checkout/pub/orderForms/simulation", params={"sc": canal},
              json={"items": [{"id": s, "quantity": 1, "seller": seller} for s in skus], "country": "URY"})
    return {str(it.get("id")): it for it in r.json().get("items") or []
            if it.get("seller") == seller and it.get("availability") == "available" and it.get("price")}


def lote_tata(pares: list[Par], sesion: requests.Session, cache_dir: Path) -> Respuesta:
    """Hasta 100 SKU de Ta-Ta, todos de la misma sucursal."""
    suc = _SELLERS_TATA[pares[0][1]]
    vendidos = _simular(sesion, _TATA_VTEX, _TATA_CANAL, suc["seller_id"], [c for c, _ in pares])
    salida: Respuesta = {}
    for codigo, sucursal_id in pares:
        it = vendidos.get(codigo)
        if it is None:
            salida[(codigo, sucursal_id)] = None
            continue
        # Como tata._parse_node: el precio de lista tal cual lo manda. La
        # simulación no trae nombre ni link: los completa quien llama.
        salida[(codigo, sucursal_id)] = ProductRecord(
            tienda="Ta-Ta", url="", precio=it["price"] / 100,
            precio_lista=(it.get("listPrice") or 0) / 100 or None, sku=codigo,
            sucursal_id=suc["seller_id"], sucursal_nombre=suc["nombre"], relevancia=100.0,
        )
    return salida


def _skus_de_eldorado(sesion: requests.Session, refids: list[str]) -> None:
    """Completa _SKU_DE_REFID con los RefId que faltan, de a 50."""
    faltan = [r for r in dict.fromkeys(refids) if r not in _SKU_DE_REFID]
    for i in range(0, len(faltan), _LOTE_REFID):
        tanda = faltan[i:i + _LOTE_REFID]
        r = eldorado._get(f"{eldorado._BASE}/api/catalog_system/pub/products/search",
                          [("fq", f"alternateIds_RefId:{x}") for x in tanda] + [("_from", 0), ("_to", _LOTE_REFID - 1)],
                          timeout=20)
        buscados = set(tanda)
        for producto in r.json() or []:
            for it in producto.get("items") or []:
                for ref in it.get("referenceId") or []:
                    if ref.get("Value") in buscados:
                        _SKU_DE_REFID[ref["Value"]] = str(it["itemId"])
        if i + _LOTE_REFID < len(faltan):
            time.sleep(PAUSA_ENTRE_LOTES)


def lote_eldorado(pares: list[Par], sesion: requests.Session, cache_dir: Path) -> Respuesta:
    """Hasta 100 productos de El Dorado (por su RefId), todos de la misma
    sucursal. Un RefId que el catálogo no conoce no se pudo preguntar: no
    vuelve, y ese ítem va uno por uno."""
    suc = _SUCURSALES_ELDORADO[pares[0][1]]
    _skus_de_eldorado(sesion, [c for c, _ in pares])
    con_sku = [(c, s) for c, s in pares if c in _SKU_DE_REFID]
    if not con_sku:
        return {}
    vendidos = _simular(sesion, eldorado._BASE, _ELDORADO_CANAL, suc["id"], [_SKU_DE_REFID[c] for c, _ in con_sku])
    salida: Respuesta = {}
    for codigo, sucursal_id in con_sku:
        it = vendidos.get(_SKU_DE_REFID[codigo])
        if it is None:
            salida[(codigo, sucursal_id)] = None
            continue
        precio, lista = it["price"] / 100, (it.get("listPrice") or 0) / 100
        salida[(codigo, sucursal_id)] = ProductRecord(
            # Como eldorado._parse_product_is: sin precio de lista si es el mismo.
            tienda="ElDorado", url="", precio=precio,
            precio_lista=lista if lista and lista != precio else None, sku=codigo,
            sucursal_id=suc["id"], sucursal_nombre=suc["nombre"], relevancia=100.0,
        )
    return salida


# ── FarmaShop y Botiga (Magento) ──────────────────────────────────────────────

_MAGENTO_CAMPOS = ("items { name sku url_key price_range { minimum_price { "
                   "final_price { value } regular_price { value } } } }")


def _lote_magento(tienda: str, pares: list[Par], sesion: requests.Session, cache_dir: Path) -> Respuesta:
    """Hasta 10 SKU de FarmaShop o Botiga: una búsqueda por SKU, todas en un
    pedido (con alias)."""
    base = _MAGENTO[tienda]
    consulta = "query {" + " ".join(
        f"p{i}: products(search: {json.dumps(c)}, pageSize: 5) {{ {_MAGENTO_CAMPOS} }}"
        for i, (c, _) in enumerate(pares)
    ) + "}"
    datos = _post(sesion, f"{base}/graphql", json={"query": consulta}).json()
    if datos.get("errors"):
        raise RuntimeError(f"{tienda}: {str(datos['errors'])[:200]}")
    salida: Respuesta = {}
    for i, (codigo, sucursal_id) in enumerate(pares):
        items = ((datos.get("data") or {}).get(f"p{i}") or {}).get("items") or []
        it = next((x for x in items if x.get("sku") == codigo), None)
        precios = ((it or {}).get("price_range") or {}).get("minimum_price") or {}
        final = (precios.get("final_price") or {}).get("value")
        regular = (precios.get("regular_price") or {}).get("value")
        if not final:
            salida[(codigo, sucursal_id)] = None
            continue
        salida[(codigo, sucursal_id)] = ProductRecord(
            # Como _buscar_magento en live_search.py (sin resolver si el link
            # es de FarmaShop o de Botiga: el chequeo no usa el link).
            tienda=tienda, url=f"{base}/{it.get('url_key')}.html", nombre=html.unescape(it.get("name") or ""),
            precio=final, precio_lista=regular if regular and regular > final else None, sku=codigo,
            relevancia=100.0,
        )
    return salida


# ── Por sitio ─────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Sitio:
    lote: int
    # Cómo se agrupa antes de partir en lotes: por la sucursal de cada ítem
    # (Ta-Ta, El Dorado: el precio se pide al vendedor de esa sucursal), por
    # producto (GDU: un pedido trae todas las sucursales del producto, y cada
    # ítem toma la suya) o nada (FarmaShop y Botiga: un precio para todo el país).
    agrupar: str
    pedir: Callable[[list[Par], requests.Session, Path], Respuesta]


SITIOS: dict[str, _Sitio] = {
    "GDU": _Sitio(gdu._PRICE_BATCH, "producto", lote_gdu),
    "Ta-Ta": _Sitio(_LOTE_VTEX, "sucursal", lote_tata),
    "ElDorado": _Sitio(_LOTE_VTEX, "sucursal", lote_eldorado),
    "FarmaShop": _Sitio(_LOTE_MAGENTO, "", lambda p, s, d: _lote_magento("FarmaShop", p, s, d)),
    "Botiga": _Sitio(_LOTE_MAGENTO, "", lambda p, s, d: _lote_magento("Botiga", p, s, d)),
}


def lotes_de(sitio: str, pares: list[Par]) -> list[list[Par]]:
    """Los pares sin repetir, partidos en lotes del tamaño del sitio. Nunca
    hay una sucursal fija: cada par trae la de su ítem (la sucursal de
    referencia se elige por lista). En Ta-Ta y El Dorado, dos sucursales van
    en lotes distintos; en GDU, el lote es de hasta 100 productos y lleva
    todos los pares de cada uno (sus sucursales)."""
    s = SITIOS[sitio]
    unicos = list(dict.fromkeys(pares))
    if s.agrupar == "producto":
        por_producto: dict[str, list[Par]] = {}
        for par in unicos:
            por_producto.setdefault(par[0], []).append(par)
        codigos = list(por_producto)
        return [[par for c in codigos[i:i + s.lote] for par in por_producto[c]]
                for i in range(0, len(codigos), s.lote)]
    grupos: dict[str | None, list[Par]] = {}
    for par in unicos:
        grupos.setdefault(par[1] if s.agrupar == "sucursal" else None, []).append(par)
    return [g[i:i + s.lote] for g in grupos.values() for i in range(0, len(g), s.lote)]


def consultar(sitio: str, pares: list[Par], cache_dir: Path) -> Respuesta:
    """Los precios de `pares` en un sitio, lote por lote, con una pausa corta
    entre pedidos. Bloqueante (va en un hilo). Lo que devuelve: los pares que
    se pudieron preguntar, con su ProductRecord o None (no está cargado en esa
    sucursal). Los de un lote que falló o volvió vacío entero no están: van
    uno por uno."""
    s = SITIOS[sitio]
    sesion = gdu._build_session(gdu._get_jwt(cache_dir)) if sitio == "GDU" else _sesion()
    salida: Respuesta = {}
    lotes = lotes_de(sitio, pares)
    for n, lote in enumerate(lotes):
        if n:
            time.sleep(PAUSA_ENTRE_LOTES)
        try:
            respuesta = s.pedir(lote, sesion, cache_dir)
        except Exception as exc:
            log.warning("por_codigo: lote %d/%d de %s falló, %d productos van uno por uno — %s",
                        n + 1, len(lotes), sitio, len(lote), exc)
            continue
        if not any(respuesta.values()):
            log.warning("por_codigo: lote %d/%d de %s volvió vacío, %d productos van uno por uno",
                        n + 1, len(lotes), sitio, len(lote))
            continue
        salida.update(respuesta)
    return salida
