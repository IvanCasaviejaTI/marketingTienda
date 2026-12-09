"""
por_codigo.py — precios de muchos productos juntos, por el código que cada
cadena le da al producto, para el chequeo diario de las listas de monitoreo.

Ivan (03/12/2026): las listas van a tener miles de productos de otras cadenas
relacionados con los de Tienda Inglesa, y buscarlos de a uno (live_search, con
el término que los encontró) no entra en un día. Acá se piden de a muchos, con
el código que ya está guardado en el ítem y en la sucursal de ese ítem (la de
referencia de su lista; nunca una fija):

- GDU (Disco, Devoto, Géant): el número de producto (el del link). Es lo mismo
  que hace buscar_gdu con un número: el catálogo (filtro `Ids`) da el nombre y
  si se vende en dólares, y la API de precios da todas las sucursales de las
  tres cadenas. Las dos aceptan 100 productos por pedido.
- Ta-Ta y El Dorado (VTEX): la simulación del carrito
  (/api/checkout/pub/orderForms/simulation) con el vendedor de la sucursal (el
  sucursal_id del ítem: «tatauyrivera», «eldoradouy470»…). Acepta hasta 300
  ítems; se piden de a 100. Ta-Ta guarda el skuId; El Dorado guarda el RefId,
  que se pasa a skuId con el buscador del catálogo (50 por pedido; el par no
  cambia y queda en memoria). Cómo se saca de ahí el mismo precio que muestra
  el buscador de cada una está en _precio_tata y _precio_eldorado.
- FarmaShop y Botiga (Magento, el mismo servidor): el filtro por SKU de su
  GraphQL no devuelve nada, pero la búsqueda por SKU sí, y se pueden mandar 10
  búsquedas en un pedido (su tope de alias). Mosca (otro Magento, 07/12/2026),
  igual: también acepta 10. Pigalle (09/12/2026), igual: 10 SKU en ~3 s,
  todos encontrados; antes no se podía, porque su búsqueda en vivo no traía
  el SKU (live_search.buscar_pigalle).
- Farmacity (VTEX, un solo precio para todo el país): el catálogo viejo
  (/api/catalog_system/pub/products/search) con `fq=skuId:` repetido, de a 50,
  y el mismo parser que la búsqueda en vivo y el scrapeo de los lunes.
- Electrohogar (WooCommerce, 09/12/2026): la Store API con `include=` (los ids,
  de a 100). No carga SKU: su código es el id del producto, el mismo del
  scrapeo de los lunes. Su búsqueda no encuentra algunos productos por su
  nombre entero (4 de 15 en el control de ese día; hay dos «HORNO DE EMPOTRAR
  – SMARTLIFE»): por el id, sí.
- Super en Casa (Scanntech, 09/12/2026): el pedido por código de la app
  (`articulos/por-codigos-articulos`), local por local (el sucursal_id del
  ítem, «2049-1»), de a 50 números (~5 s cada pedido). El número es el
  `artCodigo`, el del scrapeo de los lunes y el de la búsqueda en vivo. El
  que no vuelve no está en ese local (no se mira en los otros: son 59).

Cada par vuelve como lo devolvería chequear_item (watchlist_service.py): el
ProductRecord si está en la sucursal del ítem; EN_OTRA_SUCURSAL si la cadena
lo tiene en otras sucursales pero no en esa («No está cargado en esta
sucursal», Ivan); None si no está en ninguna. Si el lote falla (la cadena no
contestó después de los reintentos) o vuelve vacío entero, sus pares no
vuelven y el chequeo los busca uno por uno, como siempre.
"""

import html
import json
import logging
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

import requests

from . import cotizaciones
from . import eldorado_rest as eldorado
from . import gdu_rest as gdu
from . import tata_graphql as tata
from .adapters import ProductRecord
from .live_search import (ELECTROHOGAR_BASE, FARMACITY_BASE, _MOSCA_BASE, _PIGALLE_BASE, campos_moneda_magento,
                          moneda_magento_item, registro_woocommerce, registros_farmacity, sufijo_magento)
from .live_search import SUPERENCASA, articulos_por_codigo, local_de

log = logging.getLogger(__name__)

# La cadena lo tiene, pero no en la sucursal del ítem (watchlist_service.NO_CARGADO).
EN_OTRA_SUCURSAL = "en_otra_sucursal"
# Adentro: no estaba en la sucursal del ítem; falta ver si está en otra.
_FALTA = "falta_ver_en_otra"

Par = tuple[str, str | None]            # (código de la cadena, sucursal_id)
Respuesta = dict[Par, "ProductRecord | str | None"]

PAUSA_ENTRE_LOTES = 0.2   # segundos, entre dos pedidos seguidos al mismo sitio
_ESPERA_429_TOPE = 60     # lo más que se espera si el sitio pide esperar
_INTENTOS = 3
_FALLAS_SEGUIDAS = 3      # lotes fallados al hilo: el sitio no anda, el resto va uno por uno

_LOTE_VTEX = 100          # la simulación acepta 300 («el carrito alcanzó el límite»)
_LOTE_REFID = 50          # el buscador del catálogo devuelve 50 productos por página
_LOTE_MAGENTO = 10        # «Max Aliases in query should be 10»
_LOTE_VTEX_CATALOGO = 50  # el catálogo viejo de VTEX devuelve 50 por página
_LOTE_WOOCOMMERCE = 100   # la Store API devuelve hasta 100 por página
_LOTE_SUPERENCASA = 50    # el pedido por código tarda ~1 s más cada 10 números (50 en ~5 s)

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
_JSON = {"User-Agent": _UA, "Accept": "application/json", "Content-Type": "application/json"}

_MIEMBROS_DE_GDU = ("Disco", "Devoto", "Geant")
_MAGENTO = {"FarmaShop": "https://tienda.farmashop.com.uy", "Botiga": "https://botiga.farmashop.com.uy",
            "Mosca": _MOSCA_BASE, "Pigalle": _PIGALLE_BASE}
# Las VTEX de un solo precio: se piden al catálogo por skuId (_lote_vtex_catalogo).
_VTEX_CATALOGO = {"Farmacity": (FARMACITY_BASE, registros_farmacity)}
# Las WooCommerce cuyo código es el id del producto (_lote_woocommerce).
_WOOCOMMERCE = {"Electrohogar": ELECTROHOGAR_BASE}


@dataclass(frozen=True)
class _Vtex:
    base: str
    canal: str
    sucursales: dict[str, str]   # sellerId → nombre de la sucursal


_VTEX = {
    # www.tata.com.uy no publica /api/checkout; su cuenta VTEX sí.
    "Ta-Ta": _Vtex("https://tatauy.vtexcommercestable.com.br", "4",
                   {s["seller_id"]: s["nombre"] for s in tata.SUCURSALES}),
    "ElDorado": _Vtex(eldorado._BASE, "1", {s["id"]: s["nombre"] for s in eldorado.SUCURSALES}),
}

# El RefId de El Dorado → su skuId. No cambia: se guarda lo que se va sabiendo
# (acotado por el catálogo, unos 10.000 productos).
_SKU_DE_REFID: dict[str, str] = {}

# Si la página muestra el producto en dólares, por (cadena, skuId): la
# simulación da pesos y no lo dice; el catálogo sí (Ta-Ta «hasMultiCurrency»,
# El Dorado «precioDolar»). Cambia muy poco: se guarda lo que se va sabiendo.
_EN_DOLARES: dict[tuple[str, str], bool] = {}


def _anotar_dolares(cadena: str, producto: dict) -> None:
    """Anota los SKU de un producto del catálogo (el buscador viejo de VTEX)."""
    if cadena == "Ta-Ta":
        en_dolares = str((producto.get("hasMultiCurrency") or [""])[0]).lower() == "true"
    else:
        en_dolares = eldorado.en_dolares(producto)
    for it in producto.get("items") or []:
        _EN_DOLARES[(cadena, str(it.get("itemId")))] = en_dolares


def _dolares_de(sesion: requests.Session, cadena: str, skus: list[str]) -> None:
    """Completa _EN_DOLARES con los SKU que faltan, de a 50. Si el catálogo no
    contesta, esos quedan sin saber y van uno por uno (_lote_vtex)."""
    v = _VTEX[cadena]
    faltan = [s for s in dict.fromkeys(skus) if (cadena, s) not in _EN_DOLARES]
    for i in range(0, len(faltan), _LOTE_REFID):
        tanda = faltan[i:i + _LOTE_REFID]
        try:
            time.sleep(PAUSA_ENTRE_LOTES)
            r = sesion.get(f"{v.base}/api/catalog_system/pub/products/search", timeout=20, headers={"User-Agent": _UA},
                           params=[("fq", f"skuId:{s}") for s in tanda] + [("_from", 0), ("_to", _LOTE_REFID - 1),
                                                                           ("sc", v.canal)])
            r.raise_for_status()
            for producto in r.json() or []:
                _anotar_dolares(cadena, producto)
        except Exception as exc:
            log.warning("por_codigo: %s no dijo qué productos van en dólares — %s", cadena, exc)


def sitio_para(tienda: str, codigo: str | None, sucursal_id: str | None) -> str | None:
    """A qué consulta por código va un ítem, o None si va uno por uno: cadena
    sin consulta en lote, sin código guardado o sin la sucursal que sigue."""
    if not codigo:
        return None
    if tienda in _MIEMBROS_DE_GDU:
        return "GDU" if codigo.isdigit() and sucursal_id else None
    if tienda in _VTEX:
        return tienda if sucursal_id in _VTEX[tienda].sucursales else None
    if tienda in _WOOCOMMERCE:
        return tienda if codigo.isdigit() else None
    if tienda in _MAGENTO or tienda in _VTEX_CATALOGO:
        return tienda
    if tienda == SUPERENCASA:
        return tienda if _local_superencasa(sucursal_id) else None
    return None


def _local_superencasa(sucursal_id: str | None) -> tuple[int, int] | None:
    """(empresa, local) de la sucursal de un ítem de Super en Casa («2049-1»), o None."""
    partes = str(sucursal_id or "").split("-")
    if len(partes) != 2 or not all(p.isdigit() for p in partes):
        return None
    return int(partes[0]), int(partes[1])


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
            tasas=gdu.tasas_gdu(cache_dir) if en_dolares else None,
        )
    # Como buscar_gdu: el link sin ?sc= y relevancia 100 (se buscó por número).
    por_par = {(rec.sku, rec.sucursal_id): replace(rec, url=rec.url.split("?")[0], relevancia=100.0)
               for rec in salida}
    con_precio = {rec.sku for rec in salida}   # en alguna sucursal de las tres cadenas
    return {par: por_par.get(par) or (EN_OTRA_SUCURSAL if par[0] in con_precio else None) for par in pares}


# ── Ta-Ta y El Dorado (VTEX) ──────────────────────────────────────────────────

def _precio_tata(it: dict) -> tuple[float, float | None]:
    """Lo que muestra el buscador de Ta-Ta (tata._parse_node), sacado de la
    simulación (comparado con 414 productos reales el 03/12/2026): su `price`,
    no `sellingPrice`, que suma promociones de carrito que el buscador no
    muestra; salvo lo que se vende por pieza de menos de un kilo
    (unitMultiplier < 1), que muestra el precio de la pieza (truncado, como la
    simulación). El de lista, tal cual (por kilo)."""
    precio = it["price"]
    if (it.get("unitMultiplier") or 1) < 1:
        precio = int(precio * it["unitMultiplier"])
    return precio / 100, (it.get("listPrice") or 0) / 100 or None


def _precio_eldorado(it: dict) -> tuple[float, float | None]:
    """Lo que muestra el buscador de El Dorado (_parse_product_is), sacado de
    la simulación (comparado con 404 productos reales el 03/12/2026): el
    precio con sus descuentos (`sellingPrice`, salvo los que da el carrito por
    juntar productos: _sin_promos_de_carrito), por kilo en lo que se pesa
    (dividido por unitMultiplier); sin precio de lista si es el mismo."""
    precio = round(it["sellingPrice"] / (it.get("unitMultiplier") or 1) / 100, 2)
    lista = (it.get("listPrice") or 0) / 100
    return precio, lista if lista and lista != precio else None


_PRECIO = {"Ta-Ta": _precio_tata, "ElDorado": _precio_eldorado}


def _disponible(it: dict) -> bool:
    return it.get("availability") == "available" and bool(it.get("price"))


def _simular(sesion: requests.Session, v: _Vtex, seller: str, skus: list[str]) -> dict[str, dict]:
    """{skuId: ítem de la simulación} de los que ese vendedor tiene cargados
    (con o sin stock). Un SKU que no tiene no vuelve («no encontrado o no
    disponible»)."""
    r = _post(sesion, f"{v.base}/api/checkout/pub/orderForms/simulation", params={"sc": v.canal},
              json={"items": [{"id": s, "quantity": 1, "seller": seller} for s in skus], "country": "URY"})
    return {str(it.get("id")): it for it in r.json().get("items") or [] if it.get("seller") == seller}


def _promos(it: dict) -> set[str]:
    """Las promociones que le bajan el precio a un ítem de la simulación
    (priceTags «discount@price-<promoción>#…»)."""
    return {t["name"].split("@price-", 1)[1].split("#", 1)[0]
            for t in it.get("priceTags") or [] if "@price-" in (t.get("name") or "")}


def _sin_promos_de_carrito(sesion: requests.Session, v: _Vtex, seller: str, tiene: dict[str, dict]) -> set[str]:
    """Los SKU del lote cuyo precio no depende de con qué otros productos se
    pidió. El lote es un carrito con hasta 100 productos y ahí entran
    promociones que no se dan con un producto solo («2x$129», lleva 3 y paga
    2, por monto del carrito) y que el buscador no muestra. De cada promoción
    que aparece se pide una vez por chequeo un producto solo: si ahí no está,
    los que la tienen van uno por uno."""
    sola: dict[str, bool] | None = getattr(sesion, "promo_sola", None)
    if sola is None:
        sola = sesion.promo_sola = {}
    for sku, it in tiene.items():
        nuevas = _promos(it) - sola.keys()
        if nuevas and _disponible(it):
            time.sleep(PAUSA_ENTRE_LOTES)
            aparte = _promos(_simular(sesion, v, seller, [sku]).get(sku) or {})
            sola.update({promo: promo in aparte for promo in nuevas})
    return {sku for sku, it in tiene.items() if all(sola.get(promo, False) for promo in _promos(it))}


def _skus_de_eldorado(sesion: requests.Session, refids: list[str]) -> None:
    """Completa _SKU_DE_REFID con los RefId que faltan, de a 50."""
    faltan = [r for r in dict.fromkeys(refids) if r not in _SKU_DE_REFID]
    for i in range(0, len(faltan), _LOTE_REFID):
        if i:
            time.sleep(PAUSA_ENTRE_LOTES)
        tanda = faltan[i:i + _LOTE_REFID]
        r = eldorado._get(f"{eldorado._BASE}/api/catalog_system/pub/products/search",
                          [("fq", f"alternateIds_RefId:{x}") for x in tanda] + [("_from", 0), ("_to", _LOTE_REFID - 1)],
                          timeout=20)
        buscados = set(tanda)
        for producto in r.json() or []:
            _anotar_dolares("ElDorado", producto)
            for it in producto.get("items") or []:
                for ref in it.get("referenceId") or []:
                    if ref.get("Value") in buscados:
                        _SKU_DE_REFID[ref["Value"]] = str(it["itemId"])


def _sku_vtex(cadena: str, codigo: str) -> str | None:
    """El skuId con el que se pide a la simulación: Ta-Ta guarda el skuId; El
    Dorado, el RefId (None si el catálogo no lo conoce)."""
    return _SKU_DE_REFID.get(codigo) if cadena == "ElDorado" else codigo


def _lote_vtex(cadena: str, pares: list[Par], sesion: requests.Session, cache_dir: Path) -> Respuesta:
    """Hasta 100 productos de Ta-Ta o El Dorado, todos de la misma sucursal.

    - Disponible en su sucursal: su precio.
    - La sucursal no lo tiene: _FALTA; después, todos juntos, se ve si está
      en otra (_en_otra_vtex).
    - La sucursal lo tiene sin stock: no vuelve y va uno por uno. Ahí los
      buscadores no son parejos (el de El Dorado muestra un precio viejo; el
      de Ta-Ta, a veces nada) y la simulación no puede dar lo mismo.
    - El Dorado, con una promoción que solo se da por juntarlo con otros en
      el carrito: no vuelve (uno por uno; ver _sin_promos_de_carrito).
    - El Dorado: un RefId que el catálogo no conoce no vuelve (uno por uno)."""
    v = _VTEX[cadena]
    seller = pares[0][1]
    if cadena == "ElDorado":
        _skus_de_eldorado(sesion, [c for c, _ in pares])
    codigo_de = {sku: c for c, _ in pares if (sku := _sku_vtex(cadena, c))}
    if not codigo_de:
        return {}
    tiene = _simular(sesion, v, seller, list(codigo_de))
    # El precio de El Dorado sale del carrito, con sus promociones.
    sin_promos_de_carrito = _sin_promos_de_carrito(sesion, v, seller, tiene) if cadena == "ElDorado" else set(tiene)
    _dolares_de(sesion, cadena, [s for s in tiene if _disponible(tiene[s])])
    salida: Respuesta = {}
    for sku, codigo in codigo_de.items():
        it = tiene.get(sku)
        if it is None:
            salida[(codigo, seller)] = _FALTA
        elif _disponible(it) and sku in sin_promos_de_carrito and (cadena, sku) in _EN_DOLARES:
            precio, lista = _PRECIO[cadena](it)
            moneda = "UYU"
            # Lo que la página muestra en dólares, con su cotización (como el buscador).
            if _EN_DOLARES[(cadena, sku)] and (tasa := cotizaciones.tasa(cadena)):
                precio, lista, moneda = cotizaciones.a_dolares(precio, tasa), cotizaciones.a_dolares(lista, tasa), "USD"
            # La simulación no trae nombre ni link: los completa quien llama.
            salida[(codigo, seller)] = ProductRecord(
                tienda=cadena, url="", precio=precio, precio_lista=lista, moneda=moneda, sku=codigo,
                sucursal_id=seller, sucursal_nombre=v.sucursales[seller], relevancia=100.0,
            )
    return salida


def _en_otra_vtex(cadena: str, faltan: list[Par], sesion: requests.Session) -> Respuesta:
    """Los que su sucursal no tiene: ¿la cadena los tiene disponibles en otra
    (EN_OTRA_SUCURSAL) o en ninguna (None)? Como chequear_item, que mira las
    demás sucursales de la búsqueda. Todos juntos, sucursal por sucursal y de a
    100, hasta encontrarlos: así cuesta unos pocos pedidos por cadena y no por
    lote. El que solo aparece sin stock en otra no vuelve (uno por uno, por lo
    mismo que en _lote_vtex). Levanta si una sucursal no contesta."""
    v = _VTEX[cadena]
    pendientes = list(dict.fromkeys(faltan))
    sin_stock: set[Par] = set()
    salida: Respuesta = {}
    for seller in v.sucursales:
        if not pendientes:
            break
        preguntar = [par for par in pendientes if par[1] != seller]
        skus = list(dict.fromkeys(_sku_vtex(cadena, c) for c, _ in preguntar))
        tiene: dict[str, dict] = {}
        for i in range(0, len(skus), _LOTE_VTEX):
            time.sleep(PAUSA_ENTRE_LOTES)
            tiene.update(_simular(sesion, v, seller, skus[i:i + _LOTE_VTEX]))
        for par in preguntar:
            it = tiene.get(_sku_vtex(cadena, par[0]))
            if it is not None and _disponible(it):
                salida[par] = EN_OTRA_SUCURSAL
            elif it is not None:
                sin_stock.add(par)
        pendientes = [par for par in pendientes if par not in salida]
    salida.update({par: None for par in pendientes if par not in sin_stock})
    return salida


# ── FarmaShop, Botiga y Mosca (Magento) ───────────────────────────────────────

_MAGENTO_CAMPOS = ("items { name sku url_key price_range { minimum_price { "
                   "final_price { value currency } regular_price { value } } } %s }")


def _lote_magento(tienda: str, pares: list[Par], sesion: requests.Session, cache_dir: Path) -> Respuesta:
    """Hasta 10 SKU de FarmaShop, Botiga, Mosca o Pigalle: una búsqueda por SKU, todas en un
    pedido (con alias). Un solo precio para todo el país: el que no vuelve no
    está (None)."""
    base = _MAGENTO[tienda]
    campos = _MAGENTO_CAMPOS % campos_moneda_magento(tienda)  # Mosca: la moneda de cada producto
    consulta = "query {" + " ".join(
        f"p{i}: products(search: {json.dumps(c)}, pageSize: 5) {{ {campos} }}"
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
            tienda=tienda, url=f"{base}/{it.get('url_key')}{sufijo_magento(tienda)}",
            nombre=html.unescape(it.get("name") or ""),
            precio=final, precio_lista=regular if regular and regular > final else None, sku=codigo,
            moneda=moneda_magento_item(it, tienda), relevancia=100.0,
        )
    return salida


# ── Farmacity (VTEX, un solo precio) ──────────────────────────────────────────

def _lote_vtex_catalogo(tienda: str, pares: list[Par], sesion: requests.Session, cache_dir: Path) -> Respuesta:
    """Hasta 50 SKU de una VTEX de un solo precio (Farmacity): el catálogo
    con `fq=skuId:` repetido (vale como «o») trae cada producto con el precio
    que muestra la página. El que no vuelve, o vuelve sin precio (sin stock),
    no está (None)."""
    base, registros = _VTEX_CATALOGO[tienda]
    codigos = list(dict.fromkeys(c for c, _ in pares))
    r = sesion.get(f"{base}/api/catalog_system/pub/products/search", timeout=20, headers={"User-Agent": _UA},
                   params=[("fq", f"skuId:{c}") for c in codigos] + [("_from", 0), ("_to", _LOTE_VTEX_CATALOGO - 1)])
    if r.status_code not in (200, 206):
        raise RuntimeError(f"{tienda}: HTTP {r.status_code}")
    por_sku = {rec.sku: replace(rec, relevancia=100.0) for raw in r.json() or [] for rec in registros(raw)}
    return {(c, s): por_sku.get(c) for c, s in pares}


# ── Electrohogar (WooCommerce) ────────────────────────────────────────────────

def _lote_woocommerce(tienda: str, pares: list[Par], sesion: requests.Session, cache_dir: Path) -> Respuesta:
    """Hasta 100 productos de una WooCommerce por su id (`include=`), con el mismo
    parser que la búsqueda en vivo. Sin cabeceras propias, como la búsqueda: el
    firewall de estos sitios (Wordfence) le contesta 403 a un GET con
    «Content-Type: application/json». Solo vale el producto cuyo código (su SKU
    o, si no tiene, su id) es el del ítem; el que no vuelve no está (None)."""
    base = _WOOCOMMERCE[tienda]
    codigos = list(dict.fromkeys(c for c, _ in pares))
    r = requests.get(f"{base}/wp-json/wc/store/v1/products", timeout=20,
                     params={"include": ",".join(codigos), "per_page": len(codigos)})
    r.raise_for_status()
    por_codigo = {}
    for item in r.json() or []:
        rec = registro_woocommerce(item, tienda, base)
        if rec is not None:
            por_codigo[rec.sku] = replace(rec, relevancia=100.0)
    return {(c, s): por_codigo.get(c) for c, s in pares}


# ── Super en Casa (Scanntech, un precio por local) ────────────────────────────

def _lote_superencasa(pares: list[Par], sesion: requests.Session, cache_dir: Path) -> Respuesta:
    """Hasta 50 artículos de UN local de Super en Casa (lotes_de los agrupa por sucursal), con el
    pedido por código de la app y el mismo parser que la búsqueda en vivo y el scrapeo de los lunes
    (live_search.registro_superencasa). El que no vuelve no está en ese local (None)."""
    empresa, local = _local_superencasa(pares[0][1])
    codigos = list(dict.fromkeys(c for c, _ in pares))
    por_codigo = {rec.sku: replace(rec, relevancia=100.0)
                  for rec in articulos_por_codigo(local_de(empresa, local), codigos, sesion=sesion)}
    return {(c, s): por_codigo.get(c) for c, s in pares}


# ── Por sitio ─────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Sitio:
    lote: int
    # Cómo se agrupa antes de partir en lotes: por la sucursal de cada ítem
    # (Ta-Ta, El Dorado: el precio se pide al vendedor de esa sucursal), por
    # producto (GDU: un pedido trae todas las sucursales del producto, y cada
    # ítem toma la suya) o nada (FarmaShop, Botiga, Mosca, Pigalle, Farmacity y
    # Electrohogar: un precio para todo el país).
    agrupar: str
    pedir: Callable[[list[Par], requests.Session, Path], Respuesta]
    # Para los _FALTA de todos los lotes: ¿en otra sucursal o en ninguna?
    en_otra: Callable[[list[Par], requests.Session], Respuesta] | None = None


SITIOS: dict[str, _Sitio] = {
    "GDU": _Sitio(gdu._PRICE_BATCH, "producto", lote_gdu),
    "Ta-Ta": _Sitio(_LOTE_VTEX, "sucursal", lambda p, s, d: _lote_vtex("Ta-Ta", p, s, d),
                    lambda f, s: _en_otra_vtex("Ta-Ta", f, s)),
    "ElDorado": _Sitio(_LOTE_VTEX, "sucursal", lambda p, s, d: _lote_vtex("ElDorado", p, s, d),
                       lambda f, s: _en_otra_vtex("ElDorado", f, s)),
    "FarmaShop": _Sitio(_LOTE_MAGENTO, "", lambda p, s, d: _lote_magento("FarmaShop", p, s, d)),
    "Botiga": _Sitio(_LOTE_MAGENTO, "", lambda p, s, d: _lote_magento("Botiga", p, s, d)),
    "Mosca": _Sitio(_LOTE_MAGENTO, "", lambda p, s, d: _lote_magento("Mosca", p, s, d)),
    "Pigalle": _Sitio(_LOTE_MAGENTO, "", lambda p, s, d: _lote_magento("Pigalle", p, s, d)),
    "Farmacity": _Sitio(_LOTE_VTEX_CATALOGO, "", lambda p, s, d: _lote_vtex_catalogo("Farmacity", p, s, d)),
    "Electrohogar": _Sitio(_LOTE_WOOCOMMERCE, "", lambda p, s, d: _lote_woocommerce("Electrohogar", p, s, d)),
    # Por local, como Ta-Ta y El Dorado: el precio es el de ese local.
    SUPERENCASA: _Sitio(_LOTE_SUPERENCASA, "sucursal", _lote_superencasa),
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
    entre pedidos. Bloqueante (va en un hilo). Devuelve los pares que se
    pudieron preguntar (ver el principio del módulo); los de un lote que falló
    o volvió vacío entero no están: van uno por uno."""
    s = SITIOS[sitio]
    sesion = gdu._build_session(gdu._get_jwt(cache_dir)) if sitio == "GDU" else _sesion()
    salida: Respuesta = {}
    faltan: list[Par] = []
    lotes = lotes_de(sitio, pares)
    fallas = 0
    for n, lote in enumerate(lotes):
        if fallas >= _FALLAS_SEGUIDAS:
            # Cada lote fallado espera sus reintentos: no se gasta eso en todos.
            log.warning("por_codigo: %s no contesta, los %d lotes que faltan van uno por uno", sitio, len(lotes) - n)
            break
        if n:
            time.sleep(PAUSA_ENTRE_LOTES)
        try:
            respuesta = s.pedir(lote, sesion, cache_dir)
        except Exception as exc:
            fallas += 1
            log.warning("por_codigo: lote %d/%d de %s falló, %d productos van uno por uno — %s",
                        n + 1, len(lotes), sitio, len(lote), exc)
            continue
        fallas = 0
        if not any(isinstance(v, ProductRecord) or v == EN_OTRA_SUCURSAL for v in respuesta.values()):
            log.warning("por_codigo: lote %d/%d de %s volvió vacío, %d productos van uno por uno",
                        n + 1, len(lotes), sitio, len(lote))
            continue
        for par, valor in respuesta.items():
            if valor == _FALTA:
                faltan.append(par)
            else:
                salida[par] = valor
    if faltan and s.en_otra:
        try:
            salida.update(s.en_otra(faltan, sesion))
        except Exception as exc:
            log.warning("por_codigo: %s no pudo ver si %d productos están en otra sucursal, van uno por uno — %s",
                        sitio, len(faltan), exc)
    return salida
