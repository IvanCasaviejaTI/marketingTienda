"""El precio de un producto de otra cadena en la sucursal que se elige, en
vivo (Ivan, 03/12/2026: en la pestaña Relacionadas, cada producto con un
selector de sucursal para ver el precio de esa sucursal).

No se guarda nada en la base: GDU solo son ~66.000 productos × 72 sucursales
y Supabase es de 500 MB. Cada producto relacionado guarda el precio de UNA
sucursal de referencia (la que sigue el chequeo diario); las demás se piden
cuando la persona las elige, con un caché corto en memoria:

- GDU (Disco, Devoto, Géant): su API de precios da TODAS las sucursales de un
  producto en un solo pedido, por su número de producto (el SKU que ya
  tenemos). Un pedido llena el caché de las 72.
- Ta-Ta y El Dorado: el precio depende del regionId de la sucursal; se busca
  con el mismo término que encontró el producto, en esa región, y se toma el
  del mismo SKU.

El resto de las cadenas tiene un solo precio para todo el país: no hay
selector.

La sucursal de referencia (Ivan, 03/12/2026): cada cadena tiene una fija de
Montevideo por defecto (REFERENCIA_POR_DEFECTO), que cada lista relacionada
puede cambiar (watchlists.sucursales_referencia). Si el producto no está
cargado en ella, queda sin precio: «No está cargado en esta sucursal».
"""
from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from functools import lru_cache

log = logging.getLogger(__name__)

MIEMBROS_DE_GDU = ("Disco", "Devoto", "Geant")
CADENAS_CON_SUCURSAL = frozenset({*MIEMBROS_DE_GDU, "Ta-Ta", "ElDorado"})
# La de cada cadena mientras la lista no elija otra: de Montevideo, la que más
# productos tiene (Disco, Devoto y Géant son empresas distintas, cada una con
# la suya). La usan la carga de la corrida masiva y «Buscar gemelos».
REFERENCIA_POR_DEFECTO = {
    "Disco": "101",                 # Disco Fresh Market Scoseria
    "Devoto": "3001",               # Devoto Fresh Market Malvín
    "Geant": "1501",                # Géant Nuevocentro
    "Ta-Ta": "tatauymontevideo",    # región Montevideo
    "ElDorado": "eldoradouy2099",   # Montevideo
}
_PARALELO_REGIONES = 8
VIGENCIA_SEG = 10 * 60        # un precio pedido vale 10 minutos
_TOPE_CACHE = 5000            # entradas (cada una, unos pocos números)

_cache: OrderedDict[tuple, tuple[float, dict | None]] = OrderedDict()
_lock = threading.Lock()


def sucursales_de(tienda: str) -> list[dict]:
    """Las sucursales de una cadena, [{"id", "nombre"}] por nombre. Salen de
    lo que ya usa la búsqueda en vivo (el JSON de GDU y las listas de Ta-Ta y
    El Dorado). Vacío si la cadena no tiene precio por sucursal."""
    if tienda in MIEMBROS_DE_GDU:
        from app.services.scraper import gdu_rest as gdu

        sucursales = [{"id": bid, "nombre": m["nombre"]} for bid, m in gdu._load_branch_meta().items()
                      if m["cadena"] == tienda]
    elif tienda == "Ta-Ta":
        from app.services.scraper import tata_graphql as tata

        sucursales = [{"id": s["seller_id"], "nombre": s["nombre"]} for s in tata.SUCURSALES]
    elif tienda == "ElDorado":
        from app.services.scraper import eldorado_rest as eldorado

        sucursales = [{"id": s["id"], "nombre": s["nombre"]} for s in eldorado.SUCURSALES]
    else:
        return []
    return sorted(sucursales, key=lambda s: s["nombre"].lower())


def referencia_de(tienda: str, referencias: dict | None = None) -> str | None:
    """La sucursal de referencia de una cadena en una lista: la que eligió la
    lista o, si no eligió, la de Montevideo por defecto. None si la cadena
    tiene un solo precio para todo el país."""
    if tienda not in CADENAS_CON_SUCURSAL:
        return None
    return str((referencias or {}).get(tienda) or REFERENCIA_POR_DEFECTO[tienda])


def referencias_de(referencias: dict | None = None) -> dict[str, str]:
    """La de cada cadena con sucursales, para una lista."""
    return {t: referencia_de(t, referencias) for t in REFERENCIA_POR_DEFECTO}


def url_en_sucursal(url: str | None, sucursal_id: str) -> str | None:
    """El link de GDU lleva la sucursal (?sc=101): el de la otra, en esta."""
    import re

    if not url:
        return url
    return re.sub(r"([?&]sc=)[^&]*", lambda m: m.group(1) + sucursal_id, url)


def nombre_de_sucursal(tienda: str, sucursal_id: str | None) -> str | None:
    return _nombres_de_sucursales(tienda).get(sucursal_id, sucursal_id)


@lru_cache(maxsize=None)
def _nombres_de_sucursales(tienda: str) -> dict:
    """{id: nombre} de las sucursales de una cadena, armado una sola vez: las
    de GDU salían de leer y ordenar su JSON en cada llamada (de 4 a 60 ms), y
    «Buscar gemelos» lo pedía por cada producto que no está en la sucursal
    de referencia, en el hilo del servidor (09/12/2026). Las sucursales
    vienen con el código: cambian con un deploy."""
    return {s["id"]: s["nombre"] for s in sucursales_de(tienda)}


def _guardar(clave: tuple, valor: dict | None) -> None:
    with _lock:
        _cache[clave] = (time.monotonic(), valor)
        _cache.move_to_end(clave)
        while len(_cache) > _TOPE_CACHE:
            _cache.popitem(last=False)


def _del_cache(clave: tuple) -> tuple[bool, dict | None]:
    with _lock:
        guardado = _cache.get(clave)
    if guardado and time.monotonic() - guardado[0] < VIGENCIA_SEG:
        return True, guardado[1]
    return False, None


def _como_dict(rec) -> dict:
    return {"precio": rec.precio, "precio_lista": rec.precio_lista, "moneda": rec.moneda or "UYU",
            "sucursal_id": rec.sucursal_id, "sucursal_nombre": rec.sucursal_nombre}


def _gdu(tienda: str, sku: str, nombre: str, en_dolares: bool) -> None:
    """Un pedido a la API de precios de GDU: llena el caché con todas las
    sucursales de esa cadena (las que no lo venden quedan en None)."""
    from app.services.scraper import gdu_rest as gdu
    from app.services.scraper.live_search import _DATA_DIR

    session = gdu._build_session(gdu._get_jwt(_DATA_DIR))
    registros = gdu._get_prices_batch(session, [sku])
    salida: list = []
    gdu._parse_prices(
        registros, {sku: nombre}, {}, {}, gdu._load_branch_meta(), salida,
        precio_dolar_ids={sku} if en_dolares else None,
        tasas=gdu.tasas_gdu(_DATA_DIR) if en_dolares else None,
    )
    por_sucursal = {r.sucursal_id: r for r in salida if r.tienda == tienda}
    for s in sucursales_de(tienda):
        r = por_sucursal.get(s["id"])
        _guardar((tienda, sku, s["id"]), _como_dict(r) if r else None)


def _tata(sku: str, termino: str, sucursal: dict) -> dict | None:
    from app.services.scraper import tata_graphql as tata
    from app.services.scraper.live_search import _tata_get, _tata_search_url

    datos = _tata_get(_tata_search_url(termino, sucursal["region_id"], first=50))
    edges = (((datos.get("data") or {}).get("search") or {}).get("products") or {}).get("edges") or []
    for e in edges:
        d = tata._parse_node(e["node"], sucursal)
        if str(d.get("sku")) == sku and d.get("precio"):
            return {"precio": d["precio"], "precio_lista": d.get("precio_lista"), "moneda": d["moneda"],
                    "sucursal_id": sucursal["seller_id"], "sucursal_nombre": sucursal["nombre"]}
    return None


def _eldorado(sku: str, termino: str, sucursal: dict) -> dict | None:
    from app.services.scraper import eldorado_rest as eldorado

    r = eldorado._get(eldorado._IS_URL, {
        "query": termino, "count": 50, "locale": "es-UY", "from": 0, "to": 49,
        "regionId": sucursal["region_id"], "hideUnavailableItems": "false",
    }, timeout=8, fast_fail=True)
    for raw in r.json().get("products") or []:
        rec = eldorado._parse_product_is(raw, sucursal)
        if rec is not None and str(rec.sku) == sku and rec.precio:
            return _como_dict(rec)
    return None


def precio_en_sucursal(*, tienda: str, sku: str, nombre: str, termino: str, sucursal_id: str,
                       moneda: str = "UYU") -> dict | None:
    """El precio de ese producto (`sku` de esa cadena) en esa sucursal, o
    None si ahí no está. Bloqueante (va en un hilo). Levanta ValueError si la
    cadena no tiene precio por sucursal o la sucursal no es de ella, y la
    excepción de la cadena si no contestó."""
    if tienda not in CADENAS_CON_SUCURSAL:
        raise ValueError(f"{tienda} tiene un solo precio para todo el país")
    sucursal = next((s for s in _sucursales_completas(tienda) if s["id"] == sucursal_id), None)
    if sucursal is None:
        raise ValueError(f"{sucursal_id} no es una sucursal de {tienda}")
    clave = (tienda, sku, sucursal_id)
    esta, valor = _del_cache(clave)
    if esta:
        return valor
    if tienda in MIEMBROS_DE_GDU:
        _gdu(tienda, sku, nombre, moneda == "USD")
        return _del_cache(clave)[1]
    valor = (_tata if tienda == "Ta-Ta" else _eldorado)(sku, termino, sucursal)
    _guardar(clave, valor)
    return valor


def disponibles(*, tienda: str, sku: str, nombre: str, termino: str, moneda: str = "UYU") -> list[dict]:
    """Las sucursales donde ese producto está cargado, con su precio, para
    el selector de la tarjeta: [{"id", "nombre", "precio", "precio_lista",
    "moneda"}] por nombre. GDU: un solo pedido trae todas. Ta-Ta y El Dorado:
    sus regiones en paralelo (son 15 y 17), cada una con el caché de 10
    minutos. Bloqueante (va en un hilo)."""
    from concurrent.futures import ThreadPoolExecutor

    sucursales = sucursales_de(tienda)
    if not sucursales:
        raise ValueError(f"{tienda} tiene un solo precio para todo el país")

    def una(s: dict) -> dict | None:
        try:
            return precio_en_sucursal(tienda=tienda, sku=sku, nombre=nombre, termino=termino,
                                      sucursal_id=s["id"], moneda=moneda)
        except ValueError:
            return None

    if tienda in MIEMBROS_DE_GDU:
        precios = [una(s) for s in sucursales]  # el primero llena el caché de todas
    else:
        with ThreadPoolExecutor(max_workers=_PARALELO_REGIONES) as pool:
            precios = list(pool.map(una, sucursales))
    return [{"id": s["id"], "nombre": s["nombre"], "precio": v["precio"], "precio_lista": v.get("precio_lista"),
             "moneda": v.get("moneda") or moneda} for s, v in zip(sucursales, precios) if v and v.get("precio")]


def _sucursales_completas(tienda: str) -> list[dict]:
    """Como sucursales_de, pero con lo que hace falta para pedir el precio
    (el regionId de Ta-Ta y El Dorado)."""
    if tienda == "Ta-Ta":
        from app.services.scraper import tata_graphql as tata

        return [{**s, "id": s["seller_id"]} for s in tata.SUCURSALES]
    if tienda == "ElDorado":
        from app.services.scraper import eldorado_rest as eldorado

        return list(eldorado.SUCURSALES)
    return sucursales_de(tienda)
