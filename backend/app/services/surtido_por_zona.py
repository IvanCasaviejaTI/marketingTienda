"""«¿Dónde conviene comprar esta lista?» en una zona (Ivan, 09/12/2026: vive
en el Centro, trabaja en Carrasco y prefiere ir a comprar). En el panel de
«Mi surtido» elige «Centro» o «Carrasco» y el orden se hace con las
sucursales de esa zona (frontend/lib/precios/canasta.ts suma y ordena; acá,
los precios).

- Disco, Devoto y Géant tienen precio por sucursal. De cada una se toma la
  sucursal cercana al punto de la zona (las coordenadas de
  scraper/sucursales_gdu.json): la más cercana de las que tienen más
  productos de la lista, entre las que están a menos de RADIO_KM. No la más
  cercana a secas: en el Centro, la Devoto más cercana (Express San José, a
  0,4 km) tenía precio en 10 de los 17 productos de «Mi surtido», y Express
  Canelones, 20 metros más allá, en los 17 (medido el 09/12/2026). Ivan
  busca UN lugar donde comprar todo.
- La API de precios de GDU da todas las sucursales de hasta 100 productos en
  un pedido: el surtido entero sale en uno (no un pedido por producto), con
  un caché de 10 minutos por producto. Pasar de Centro a Carrasco no vuelve
  a pedir nada.
- Ta-Ta, El Dorado y Tienda Inglesa tienen un solo precio en Montevideo:
  quedan como están en la lista.

No se guarda nada en la base (como precio_por_sucursal.py).
"""
from __future__ import annotations

import json
import math
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

MIEMBROS_DE_GDU = ("Disco", "Devoto", "Geant")
RADIO_KM = 5.0           # se elige entre las que están a menos de esto del punto (si hay alguna)
TOPE_PRODUCTOS = 500     # productos de GDU distintos por pedido de zona (5 pedidos a la API de precios)
VIGENCIA_SEG = 10 * 60   # lo que se pidió vale 10 minutos
_TOPE_CACHE = 3000       # productos guardados (cada uno, con sus ~100 sucursales)


@dataclass(frozen=True)
class Zona:
    nombre: str
    lat: float
    lon: float


ZONAS = {
    "centro": Zona("Centro", -34.9058, -56.1913),
    "carrasco": Zona("Carrasco", -34.8867, -56.0581),
}

# {(sku, en_dolares): (cuándo, {sucursal_id: {"precio", "precio_lista", "moneda"}})}
_cache: OrderedDict[tuple[str, bool], tuple[float, dict[str, dict]]] = OrderedDict()
_lock = threading.Lock()

# Los precios de todas las sucursales de esos productos: (skus, en_dolares) → registros de la API.
Pedido = Callable[[list[str], set[str]], list]


def distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """En línea recta, sobre la Tierra (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


@lru_cache(maxsize=1)
def _sucursales() -> dict[str, list[dict]]:
    """Las sucursales de cada cadena de GDU con su lugar: las activas, con
    coordenadas y que la API de precios conoce (las mismas que lee el
    scraper). «Devoto 3099» y «Disco 199» vienen en 0,0: quedan afuera."""
    from pathlib import Path

    from app.services.scraper import gdu_rest as gdu

    meta = gdu._load_branch_meta()
    datos = json.loads((Path(gdu.__file__).parent / "sucursales_gdu.json").read_text(encoding="utf-8"))
    salida: dict[str, list[dict]] = {t: [] for t in MIEMBROS_DE_GDU}
    for sucursales in datos.values():
        for s in sucursales:
            m = meta.get(s.get("id"))
            if not m or m["cadena"] not in salida or not s.get("activa", True) or not (s.get("lat") and s.get("lon")):
                continue
            salida[m["cadena"]].append({"id": s["id"], "nombre": m["nombre"], "lat": s["lat"], "lon": s["lon"]})
    return salida


def sucursales_de(tienda: str) -> list[dict]:
    """[{"id", "nombre", "lat", "lon"}] de esa cadena de GDU (vacío si no es de GDU)."""
    return _sucursales().get(tienda, [])


def elegir_sucursal(tienda: str, zona: Zona, con_precio: dict[str, int]) -> dict | None:
    """La sucursal de `tienda` para `zona`: entre las que están a menos de
    RADIO_KM del punto (si ninguna, la más cercana), la que tiene más
    productos de la lista y, entre esas, la más cercana. Solo cuentan las que
    tienen precio en alguno (`con_precio`: sucursal → cuántos productos de la
    lista tienen precio ahí). {"id", "nombre", "km"}; None si ninguna."""
    candidatas = [{"id": s["id"], "nombre": s["nombre"], "km": distancia_km(zona.lat, zona.lon, s["lat"], s["lon"])}
                  for s in sucursales_de(tienda) if con_precio.get(s["id"])]
    if not candidatas:
        return None
    cerca = [s for s in candidatas if s["km"] <= RADIO_KM] or [min(candidatas, key=lambda s: s["km"])]
    return min(cerca, key=lambda s: (-con_precio[s["id"]], s["km"]))


def _pedir_a_gdu(skus: list[str], en_dolares: set[str]) -> list:
    """Los precios de esos productos en todas las sucursales de GDU, de a
    100 por pedido (lo que acepta la API). Los que GDU vende en dólares
    (televisores…) se pasan con la cotización de su lista, como en el sitio."""
    from app.services.scraper import gdu_rest as gdu
    from app.services.scraper.live_search import _DATA_DIR

    session = gdu._build_session(gdu._get_jwt(_DATA_DIR))
    tasas = gdu.tasas_gdu(_DATA_DIR) if en_dolares else None
    meta = gdu._load_branch_meta()
    salida: list = []
    for i in range(0, len(skus), gdu._PRICE_BATCH):
        tanda = skus[i:i + gdu._PRICE_BATCH]
        gdu._parse_prices(gdu._get_prices_batch(session, tanda), {}, {}, {}, meta, salida,
                          precio_dolar_ids=(en_dolares & set(tanda)) or None, tasas=tasas)
    return salida


def _guardar(clave: tuple[str, bool], valor: dict[str, dict]) -> None:
    with _lock:
        _cache[clave] = (time.monotonic(), valor)
        _cache.move_to_end(clave)
        while len(_cache) > _TOPE_CACHE:
            _cache.popitem(last=False)


def _del_cache(clave: tuple[str, bool]) -> dict[str, dict] | None:
    with _lock:
        guardado = _cache.get(clave)
    if guardado and time.monotonic() - guardado[0] < VIGENCIA_SEG:
        return guardado[1]
    return None


def precios_por_sucursal(skus: list[str], en_dolares: set[str], pedir: Pedido | None = None) -> dict[str, dict[str, dict]]:
    """{sku: {sucursal_id: {"precio", "precio_lista", "moneda"}}} en todas las
    sucursales de GDU donde está cargado. Lo que no está en el caché sale en
    un pedido (de a 100). Bloqueante (va en un hilo)."""
    salida: dict[str, dict[str, dict]] = {}
    faltan: list[str] = []
    for sku in dict.fromkeys(skus):
        guardado = _del_cache((sku, sku in en_dolares))
        if guardado is None:
            faltan.append(sku)
        else:
            salida[sku] = guardado
    if faltan:
        nuevos: dict[str, dict[str, dict]] = {sku: {} for sku in faltan}
        for rec in (pedir or _pedir_a_gdu)(faltan, en_dolares & set(faltan)):
            if rec.sku in nuevos and rec.precio:
                nuevos[rec.sku][str(rec.sucursal_id)] = {"precio": rec.precio, "precio_lista": rec.precio_lista,
                                                         "moneda": rec.moneda or "UYU"}
        for sku, por_sucursal in nuevos.items():
            _guardar((sku, sku in en_dolares), por_sucursal)
        salida.update(nuevos)
    return salida


def surtido_en_zona(zona: str, items: list[dict], pedir: Pedido | None = None) -> dict:
    """Los productos de Disco, Devoto y Géant de la lista (`items`:
    [{"id", "relacion_id", "tienda", "sku", "moneda"}]) en su sucursal de
    `zona`. Por cadena: la sucursal, a cuántos km, cuántos de sus productos
    de la lista tienen precio ahí y el precio de cada uno (None si ahí no lo
    venden). Levanta KeyError si la zona no existe y la excepción de GDU si
    no contestó."""
    punto = ZONAS[zona]
    de_gdu = [it for it in items if it.get("tienda") in MIEMBROS_DE_GDU and it.get("relacion_id") is not None]
    con_sku = [it for it in de_gdu if str(it.get("sku") or "").strip()]
    en_dolares = {str(it["sku"]).strip() for it in con_sku if (it.get("moneda") or "UYU") != "UYU"}
    precios = precios_por_sucursal([str(it["sku"]).strip() for it in con_sku], en_dolares, pedir) if con_sku else {}
    cadenas = []
    for tienda in MIEMBROS_DE_GDU:
        suyos = [it for it in de_gdu if it["tienda"] == tienda]
        if not suyos:
            continue
        de_la_cadena = {s["id"] for s in sucursales_de(tienda)}
        # En cada sucursal, cuántos productos de Tienda de la lista (relaciones) tienen precio.
        relaciones_en: dict[str, set[int]] = {}
        for it in suyos:
            for suc in precios.get(str(it.get("sku") or "").strip(), {}):
                if suc in de_la_cadena:
                    relaciones_en.setdefault(suc, set()).add(it["relacion_id"])
        con_precio = {suc: len(rels) for suc, rels in relaciones_en.items()}
        elegida = elegir_sucursal(tienda, punto, con_precio)
        if elegida is None:
            # Ninguna sucursal lo tiene: la más cercana, sin precio (le falta todo, no queda como en la lista).
            elegida = min(({"id": s["id"], "nombre": s["nombre"], "km": distancia_km(punto.lat, punto.lon, s["lat"], s["lon"])}
                           for s in sucursales_de(tienda)), key=lambda s: s["km"], default=None)
            if elegida is None:
                continue
        precios_ahi = []
        for it in suyos:
            p = precios.get(str(it.get("sku") or "").strip(), {}).get(elegida["id"])
            precios_ahi.append({"item_id": it["id"], "precio": p["precio"] if p else None,
                                "precio_lista": p["precio_lista"] if p else None,
                                "moneda": p["moneda"] if p else (it.get("moneda") or "UYU")})
        cadenas.append({
            "tienda": tienda, "sucursal_id": elegida["id"], "sucursal_nombre": elegida["nombre"],
            "km": round(elegida["km"], 2),
            "productos": len({it["relacion_id"] for it in suyos}),
            "con_precio": con_precio.get(elegida["id"], 0),
            "items": precios_ahi,
        })
    return {"zona": zona, "zona_nombre": punto.nombre, "cadenas": cadenas}
