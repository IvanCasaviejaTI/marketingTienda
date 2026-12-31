"""Scrapeo TOTAL del catálogo de la competencia, para el informe semanal de pricing.

No es la búsqueda en vivo (live_search.py), que pide un término y trae lo que
matchea: acá se baja el catálogo COMPLETO de cada cadena, sin buscar nada.

Cómo se corre:
    python scripts/scrapeo_total.py                  # todo, y arma el Excel
    python scripts/scrapeo_total.py --cadenas GDU    # solo una
    python scripts/scrapeo_total.py --solo-excel     # rearma el Excel con lo ya bajado
    python scripts/scrapeo_total.py --cadenas LOi --sin-excel   # solo baja (el informe
                                                     # semanal arma el liviano aparte)

Cada cadena escribe su JSONL en un archivo temporal y recién al terminar BIEN
reemplaza al anterior (--dir, por defecto ~/scrapeo_total): si una corrida se
corta, queda la última buena, no un archivo vaciado a medias.

Con cada cadena, termine bien o mal, se actualiza resumen.json: cuántos
productos dice publicar el sitio (leído en la misma corrida), cuántos se vieron
con y sin precio, también por sucursal, qué quedó fallando ni reintentando y
cómo terminó (02/12/2026: antes solo se escribía si terminaba bien, y una
cadena cortada a la mitad no dejaba rastro). De ahí salen la hoja Cobertura del
Excel y el veredicto de cada lunes (veredicto_scrapeo.py). Si alguna cadena se
corta, el script sale con 1.

UNA FILA = un producto (un SKU) en una sucursal, con su precio. Nunca se
agrupa (Ivan, 02/12/2026): dos sucursales son dos filas aunque tengan el mismo
precio, y dos SKU que se llaman igual en la misma sucursal también. Antes las
sucursales con el mismo precio iban juntas y no se podía filtrar por sucursal.
GDU solo son ~4,9 millones de filas: el Excel para pricing lo arma
scrapeo_por_sucursal.py, un archivo por cadena, en partes de menos de 50 MB.

Hasta dónde llega cada cadena (medido el 28/09/2026):
  GDU (Disco/Devoto/Géant)  catálogo completo, ~66.000 productos × 72 sucursales
  Ta-Ta                     catálogo completo por sucursal (15 regiones),
                            troceado por categoría (02/12/2026: su buscador
                            corta en la posición 2.500 de cada consulta)
  El Dorado                 catálogo completo por tienda (17), por
                            departamento, de a 100 (02/12/2026)
  LOi                       catálogo completo, ~3.100 (troceado por categoría:
                            Algolia no deja pasar de 1.000 por consulta)
  FarmaShop                 catálogo completo, ~15.800, por categoría y cada
                            una en una sola consulta (02/12/2026: paginando
                            el catálogo se reordenaba y perdía productos).
                            Solo lo suyo desde el 09/12/2026: antes eran
                            ~18.500, con ~2.300 de Botiga adentro
  Pigalle                   catálogo completo, ~7.200, igual que FarmaShop
  Electrohogar, CoverCompany  catálogo completo, precio único
Desde el 07/12/2026, cinco más, todas de precio único:
  Farmacity                 catálogo completo, ~6.200 (VTEX, por departamento)
  San Roque, El Clon, Divino  catálogo completo del listado de Fenicio: ~7.700,
                            ~11.900 y ~4.400 (Divino, en pesos y en dólares)
  Mosca                     catálogo completo, ~12.200, igual que FarmaShop
                            pero de a 500 por consulta; la moneda de cada
                            producto (pesos o dólares), aparte
Desde el 09/12/2026, las otras siete de Buscar precios, todas de precio único
(Ivan: «el día de mañana yo diga "hoy quiero hacer un scrapeo total" y lo haga
por mi cuenta… todos los lunes se va a hacer solo»):
  Botiga                    catálogo completo, ~2.500: el Magento de FarmaShop
                            con su tienda (header «Store») y su árbol; cada
                            una se queda con lo que tiene página y categorías
                            en ella (ver bajar_magento). Antes quedaba afuera
                            para no contar dos veces lo de FarmaShop.
  DIMM, Stienda, Zona Tecno, AMV  catálogo completo del listado de Fenicio, como
                            San Roque: ~2.100, ~240, ~2.100 y ~1.900 (en pesos
                            y en dólares). Se creía que no se podían listar.
  Fama, Estación Hogar      catálogo completo, página por página de su
                            sitemap (su buscador exige una palabra): ~3.000 y
                            ~4.300 productos (~3.000 y ~4.700 páginas)
Ya no queda afuera ninguna de Buscar precios: la hoja "Cobertura" del Excel
dice cuánto se bajó de cada una y cuál no se pudo bajar esa semana.
Y dos más del mismo día (Ivan: «porque tiene varios lugares» y «hay que agregar Sodimac»):
  Super en Casa             la tienda en línea de Scanntech: cada local
                            habilitado y abierto entero, de a 200 (59 locales,
                            ~218.000 filas, una por artículo y local)
  Sodimac                   catálogo completo por departamento (9, ~19.000),
                            precio único, en pesos o en dólares

Cada fila dice además si el producto se puede comprar hoy («disponible»: si, no o
sin dato) y, si la cadena lo da gratis, el motivo («disponible_detalle»). Santiago,
de pricing (30/12/2026): «si tomo de referencia algo que hace tiempo ya no se vende
y su precio quedó congelado, me guío mal». Las filas sin stock NO se sacan: se
marcan «no». Sale de lo mismo que ya se baja, sin un pedido más por producto
(medido el 30/12/2026 con unas páginas de cada cadena):
  El Dorado, Farmacity      su commertialOffer (AvailableQuantity / IsAvailable):
                            lo agotado viene con su último precio
  Ta-Ta                     el availability de la oferta (schema.org); su buscador
                            ya esconde lo agotado
  FarmaShop, Botiga, Pigalle, Mosca  stock_status del GraphQL (Botiga lista lo
                            agotado; las otras tres lo esconden)
  Electrohogar              is_in_stock / is_purchasable de la Store API
  CoverCompany              available de cada variante
  San Roque, El Clon, Divino, DIMM, Stienda, Zona Tecno, AMV  el data-disp del
                            ítem del listado (lo esconden: todo «si»)
  Fama, Estación Hogar      la página: itemprop availability y el aviso «Producto
                            sin stock» (Estación Hogar publica lo agotado)
  LOi                       «si»: solo lista lo habilitado (product_enabled) y
                            lo demás da 404 «producto no disponible»
  GDU                       «sin dato»: su API no dice el stock de cada sucursal
                            (los productos inactivos ya no se bajan)
  Super en Casa             «sin dato»: los locales no cargan stockOnline
  Sodimac                   «sin dato»: el producto no lo dice (live_search.registro_sodimac)

Y donde no se sabe el stock, desde cuándo tiene ese precio («precio_desde», Ivan, 31/12/2026: «Disponible»
primero; donde la cadena no publica el stock, «Precio sin cambios desde»): GDU lo dice su API de precios
(lastUpdatedDate, gdu_rest.precio_desde); LOi, Sodimac y Super en Casa no dicen nada del precio, y sale de
nuestros scrapeos (historia_precios.py: un archivo por cadena en el Drive, --historia). Las demás, vacío.
"""
import argparse
import contextlib
import gzip
import html
import http.cookiejar
import itertools
import json
import logging
import math
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.parse
from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, as_completed, wait
from datetime import datetime
from pathlib import Path
from threading import Lock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import historia_precios  # noqa: E402  (vive al lado; solo biblioteca estándar al importarse)
import jsonl_scrapeo  # noqa: E402  (vive al lado; solo biblioteca estándar)
import requests  # noqa: E402
import verificar_precios  # noqa: E402  (vive al lado: la muestra del control de precios de los lunes)

from app.services.scraper import eldorado_rest as eldorado  # noqa: E402
from app.services.scraper import gdu_rest as gdu  # noqa: E402
from app.services.scraper import live_search as ls  # noqa: E402
from app.services.scraper import tata_graphql as tata  # noqa: E402
from app.services.scraper.adapters import NO, SI, SIN_DATO  # noqa: E402
# Debajo de UMBRAL, los avisos del log dicen que la cadena (o la sucursal) bajó
# menos de lo que el sitio dice que publica: el mismo número que usa el veredicto.
from veredicto_scrapeo import UMBRAL as _UMBRAL  # noqa: E402  (vive al lado; solo biblioteca estándar)

log = logging.getLogger("scrapeo")

# «cadena» y «sucursal_id» van primero: scrapeo_liviano las lee del principio de la línea.
# «precio_desde»: «AAAA-MM-DD» o «<AAAA-MM-DD» («antes del», historia_precios.py); null donde se sabe el stock.
COLUMNAS = [
    "cadena", "sucursal_id", "sucursal", "sku", "barcode", "nombre", "marca", "categoria",
    "precio", "precio_lista", "moneda", "disponible", "disponible_detalle", "precio_desde", "url", "bajado",
]

# En resumen.json van hasta 50 de los pedidos que quedaron fallando (todos cuentan
# en fallidos_total).
MAX_FALLIDOS = 50


def _miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


# ── Escritura incremental ─────────────────────────────────────────────────

class Salida:
    """Un JSONL por cadena, escrito a medida que se baja, y lo que se midió.

    Escribe en un archivo temporal y recién al terminar BIEN reemplaza al
    definitivo: antes arrancaba vaciando el archivo, y si el reintento de una
    cadena fallaba a mitad de camino se perdía también lo de la semana
    anterior.

    Cada bajada además deja dicho, para resumen.json, lo que vio:
    - medir(): la cadena entera. `publica` es lo que el sitio dice que tiene,
      leído en la misma corrida; None si no se pudo leer (nunca un 0: con un 0
      el control del 99 % se salteaba). `vistos` y `con_precio` van en la misma
      unidad que `publica`.
    - sucursal(): una sucursal, con sus filas y lo que no salió en ella.
    - fallido(): lo que no salió ni reintentando, en texto corto («categoría
      almacen/desayuno», «página 412»). Lo que se baja cortado (un tope de la
      API) también: faltan datos.
    - fin: para las que no dicen cuántos tienen: «natural» (la lista terminó),
      «error» o «limite» (LIMITE_PAGINAS).
    - extra: lo propio de cada cadena (GDU: de dónde salieron las sucursales y
      la cotización, las sucursales sin filas y las listas de precios que no
      son ninguna sucursal conocida).

    Y la muestra del control de precios de los lunes (verificar_precios.py, Ivan,
    09/12/2026): 15 filas al azar de la sucursal de referencia, sorteadas
    mientras se escriben, que al terminar bien quedan en muestra_<cadena>.json.
    Así el control no vuelve a leer el JSONL (GDU son ~5 millones de filas).

    Con `historia` (historia_precios.Historia: LOi, Sodimac y Super en Casa), cada fila sin precio_desde
    lo toma de ahí, y la historia queda al día con esa fila (se guarda al terminar, en _correr)."""

    def __init__(self, carpeta: Path, cadena: str, historia: "historia_precios.Historia | None" = None):
        self.cadena = cadena
        self.historia = historia
        # Comprimido en el servidor de la plataforma (SCRAPEO_JSONL_GZ=1, jsonl_scrapeo.py): GDU
        # solo son ~1,8 GB sin comprimir. El nivel 1 comprime casi lo mismo y gasta mucho menos
        # procesador (el servidor tenía 0,1 CPU hasta el 14/12/2026; ahora, 1).
        gz = jsonl_scrapeo.comprimir()
        nombre = cadena.replace('/', '_')
        self.muestra = verificar_precios.Muestra(refs=verificar_precios.referencias())
        self._ruta_muestra = verificar_precios.archivo_de_muestra(carpeta, cadena)
        self.ruta = carpeta / f"{nombre}{jsonl_scrapeo.GZ if gz else jsonl_scrapeo.PLANO}"
        self._otra = carpeta / f"{nombre}{jsonl_scrapeo.PLANO if gz else jsonl_scrapeo.GZ}"
        self._tmp = self.ruta.with_name(self.ruta.name + ".tmp")
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._f = (gzip.open(self._tmp, "wt", encoding="utf-8", compresslevel=1) if gz
                   else self._tmp.open("w", encoding="utf-8"))
        self._lock = Lock()
        self.n = 0
        # Cuántos productos DICE publicar la cadena (para las que tienen
        # sucursales, la que más). Lo usan el Excel y el liviano.
        self.total_reportado: int | None = None
        self.cobertura: dict | None = None
        self.sucursales: dict[str, dict] = {}
        self.fallidos: list[str] = []
        self.fallidos_total = 0
        self.fin: str | None = None
        self.extra: dict = {}
        self.historia_guardada = False

    def fila(self, **kw) -> None:
        kw.setdefault("bajado", datetime.now().isoformat(timespec="seconds"))
        if kw.get("disponible") not in (SI, NO):
            kw["disponible"] = SIN_DATO  # la cadena no lo dice (o el parser no lo mira)
        if self.historia is not None and not kw.get("precio_desde"):
            with self._lock:  # Super en Casa y Sodimac escriben desde dos hilos
                kw["precio_desde"] = self.historia.ver(kw.get("sucursal_id"), kw.get("sku"), kw.get("precio"),
                                                       kw.get("moneda"))
        fila = {c: kw.get(c) for c in COLUMNAS}
        linea = json.dumps(fila, ensure_ascii=False)
        with self._lock:
            self._f.write(linea + "\n")
            self.muestra.ofrecer(fila)
            self.n += 1
            if self.n % 5000 == 0:
                self._f.flush()
                log.info("  … %s filas", f"{self.n:,}")

    def medir(self, publica: int | None, vistos: int, con_precio: int, unidad: str, referencia: str,
              esperadas: list[str] | None = None) -> None:
        self.cobertura = {"unidad": unidad, "referencia": referencia, "publica": publica,
                          "vistos": vistos, "con_precio": con_precio}
        if esperadas is not None:
            self.cobertura["sucursales_esperadas"] = list(esperadas)
        self.total_reportado = publica

    def sucursal(self, nombre: str, publica: int | None = None, vistos: int | None = None,
                 con_precio: int | None = None, filas: int = 0, fallidos=()) -> None:
        fallidos = list(fallidos)
        with self._lock:
            self.sucursales[nombre] = {"publica": publica, "vistos": vistos, "con_precio": con_precio,
                                       "filas": filas, "fallidos": fallidos[:MAX_FALLIDOS]}
        for texto in fallidos:
            self.fallido(f"{texto} ({nombre})")

    def fallido(self, texto: str) -> None:
        with self._lock:
            self.fallidos_total += 1
            if len(self.fallidos) < MAX_FALLIDOS:
                self.fallidos.append(texto)

    def cerrar(self, exito: bool = True) -> None:
        self._f.close()
        if exito and self.n > 0:
            os.replace(self._tmp, self.ruta)
            self._otra.unlink(missing_ok=True)  # que nadie lea el de otra corrida, el comprimido o no
            self.muestra.guardar(self._ruta_muestra)  # la de este JSONL (si se corta, queda la del anterior)
        else:
            self._tmp.unlink(missing_ok=True)
            log.warning("%s: la corrida no terminó bien — queda el archivo anterior tal cual",
                        self.ruta.stem)


def _fila(r) -> dict:
    """Un ProductRecord (un SKU en una sucursal) como fila: nunca se agrupa."""
    return dict(
        cadena=r.tienda, sucursal_id=r.sucursal_id, sucursal=r.sucursal_nombre,
        sku=r.sku, barcode=r.barcode, nombre=r.nombre, marca=r.marca, categoria=r.categoria,
        precio=r.precio, precio_lista=r.precio_lista, moneda=r.moneda, url=r.url,
        disponible=r.disponible, disponible_detalle=r.disponible_detalle, precio_desde=r.precio_desde,
    )


def _leer_publica(que: str, leer, pausa: float = 10.0) -> int | None:
    """Cuántos dice publicar el sitio, con un reintento después de una pausa.

    None si no se pudo leer. Antes quedaba en 0, y con 0 el control del 99 % se
    salteaba: una sucursal que no se pudo medir pasaba por completa."""
    for intento in (1, 2):
        try:
            valor = leer()
            if valor is not None:
                return int(valor)
        except Exception as exc:
            log.warning("%s: no se pudo leer cuántos publica, intento %d/2 — %s", que, intento, exc)
        if intento == 1:
            time.sleep(pausa)
    return None


def _entero(valor) -> int | None:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def _sin_tildes(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")


def _sin_entidades(texto):
    """El nombre como se ve en la página: WooCommerce (Electrohogar) y Magento (Mosca, Pigalle) lo
    mandan con entidades HTML («CARGA FRONTAL &#8211; SAMSUNG», «15,6&quot;»). El 09/12/2026 eran 82
    filas de Electrohogar, 57 de Mosca y 1 de Pigalle, y el Excel las mostraba así. La búsqueda en vivo
    ya los desescapa (live_search._buscar_woocommerce y _buscar_magento): así el nombre es el mismo."""
    return html.unescape(texto).strip() if isinstance(texto, str) else texto


# ── GDU (Disco / Devoto / Géant) ──────────────────────────────────────────

# Listas de precios numéricas que la API de precios de GDU publica sin que sean
# ninguna sucursal: no están en su API de sucursales (107 entradas, todas
# activas). Vistas el 02/12/2026 en cinco páginas del catálogo (500 productos),
# siempre estas tres. Una lista con precio que no esté acá, ni en la lista de
# sucursales, ni en las que gdu_rest ya excluye, sale en
# extra.sucursales_desconocidas: puede ser una sucursal nueva que no aparece.
_GDU_LISTAS_SIN_SUCURSAL = {"131", "179", "3115"}

_GDU_CADENA_LEGIBLE = {"Disco": "Disco", "Devoto": "Devoto", "Geant": "Géant"}


def _gdu_tiene_precio(rec: dict) -> bool:
    precio = rec.get("price") or {}
    return bool(precio.get("normalPrice") or precio.get("currentPrice"))


def _gdu_con_cadena(meta: dict) -> str:
    """«Express Rivera (Devoto)»: el nombre de la sucursal con su cadena, si no la dice."""
    cadena = _GDU_CADENA_LEGIBLE.get(meta["cadena"], meta["cadena"])
    if _sin_tildes(meta["nombre"]).lower().startswith(_sin_tildes(cadena).lower()):
        return meta["nombre"]
    return f"{meta['nombre']} ({cadena})"


def bajar_gdu(salida: Salida, cache: Path, limite_paginas: int | None = None,
              sucursales: set[str] | None = None) -> None:
    """GDU entero: todas las páginas del catálogo y, de cada lote de productos, los precios de todas
    sus sucursales (la API los trae juntos). Con `sucursales`, solo se guardan las filas de esas (una
    corrida a mano; los lunes, desde el 29/12/2026, se guardan todas: el adjunto del mail elige las de
    pricing al armarse, scrapeo_liviano.py); lo que se mide (vistos, con precio en alguna sucursal) es
    lo mismo, así el veredicto juzga igual.

    Disponible, «sin dato» en todas las filas: el catálogo solo dice si el producto está activo (se
    piden solo los activos: el 30/12/2026, 68.764 activos y 20.498 inactivos) y la API de precios no
    dice si cada sucursal lo tiene. La página de cada producto lo arma el navegador (Blazor), no
    viene en el HTML."""
    jwt = gdu._get_jwt(cache)
    session = con_tls(gdu._build_session(jwt))  # los certificados, una vez (ver AdaptadorTLS)
    try:
        # en vivo: para el informe conviene la lista del día, no la empaquetada
        branch_meta = {s["id"]: {"nombre": s["nombre"], "cadena": s["cadena"]}
                       for s in gdu.descargar_sucursales()}
        fuente = "en vivo"
    except Exception as exc:
        log.warning("GDU: no pude leer las sucursales en vivo (%s), uso la lista guardada", exc)
        branch_meta = gdu._load_branch_meta()
        fuente = "guardada"
    porcadena = Counter(m["cadena"] for m in branch_meta.values())
    log.info("GDU: %d sucursales — %s", len(branch_meta), dict(porcadena))
    elegidas = {b: m for b, m in branch_meta.items() if b in sucursales} if sucursales else branch_meta
    if sucursales:
        log.info("GDU: se guardan %d de esas sucursales — %s", len(elegidas),
                 ", ".join(m["nombre"] for m in elegidas.values()))
        if not elegidas:
            raise RuntimeError(f"GDU: ninguna de las sucursales pedidas está en la lista ({sorted(sucursales)})")

    def pagina(p: int) -> dict:
        r = gdu._llamar(session, "GET", f"{gdu._BASE_PRODS}/api/accounts/{gdu._ACCOUNT}/products",
                        params={"Page": p, "ItemsPerPage": gdu._PAGE_SIZE, "IsActive": True})
        return r.json()

    primera = pagina(1)
    total_paginas = primera.get("totalPageCount", 1)
    if limite_paginas:
        total_paginas = min(total_paginas, limite_paginas)
    publica = _entero(primera.get("totalItemCount"))
    salida.total_reportado = publica or None
    log.info("GDU: %s productos en %d páginas", f"{primera.get('totalItemCount', 0):,}", total_paginas)

    # Los productos en dólares se pasan con la cotización del sitio, lista por
    # lista (gdu.tasas_gdu). Si el sitio no contesta, la última calculada; si
    # nunca se pudo, quedan en pesos: el resumen lo dice.
    tasas, fuente_cotizacion = gdu.tasas_gdu_y_fuente(cache)
    cotizacion = tasas.por_cadena if tasas else None
    if fuente_cotizacion not in ("sitio", "cache"):
        log.warning("GDU: los productos en dólares van con la cotización «%s» (%s), no con la del sitio de hoy",
                    fuente_cotizacion, cotizacion)
    vistos: set[str] = set()       # todos los productos de las páginas, con o sin precio
    con_precio: set[str] = set()   # los que tienen precio en al menos una sucursal
    filas_por_sucursal: Counter = Counter()
    desconocidas: Counter = Counter()
    conocidas = set(branch_meta) | gdu._BRANCH_IDS_EXCLUIR | gdu._IDS_QUE_NO_SON_TIENDA | _GDU_LISTAS_SIN_SUCURSAL
    numeros = itertools.count(1)
    lotes_fallidos: list[tuple] = []  # precios que no salieron: se reintentan al final

    def procesar(items: list[dict]) -> None:
        names, barcodes, cats, dolar, ids = {}, {}, {}, set(), []
        for item in items:
            pid = item["id"]
            if pid in vistos:
                continue
            vistos.add(pid)
            ids.append(pid)
            desc = item.get("description", {}) or {}
            names[pid] = desc.get("name", pid)
            bl = item.get("barcodes") or []
            barcodes[pid] = bl[0].get("barcode") if bl else None
            cats[pid] = None
            for df in item.get("dynamicFields") or []:
                if df.get("fieldName") == "FILTER|Categoría":
                    cats[pid] = df.get("fieldValue")
                elif df.get("fieldName") == "FRONT_BACKEND|precioDolar" and str(df.get("fieldValue")).lower() == "true":
                    dolar.add(pid)
        if not ids:
            return
        for i in range(0, len(ids), gdu._PRICE_BATCH):
            precios(next(numeros), ids[i:i + gdu._PRICE_BATCH], names, barcodes, cats, dolar)

    def precios(numero, lote, names, barcodes, cats, dolar, reintento: bool = False) -> None:
        try:
            crudos = gdu._get_prices_batch(session, lote)
        except Exception as exc:
            log.warning("GDU: el lote de precios %d (%d productos) falló — %s", numero, len(lote), exc)
            if reintento:
                salida.fallido(f"lote de precios {numero} ({len(lote)} productos)")
            else:
                lotes_fallidos.append((numero, lote, names, barcodes, cats, dolar))
            return
        # Antes de _parse_prices, que descarta en silencio los precios de una lista
        # que no está en la lista de sucursales: una sucursal nueva no aparecería.
        for rec in crudos:
            pl = rec.get("priceListId", "")
            if isinstance(pl, str) and pl.isdigit() and pl not in conocidas and _gdu_tiene_precio(rec):
                desconocidas[pl] += 1
        registros: list = []
        gdu._parse_prices(crudos, names, barcodes, cats, branch_meta, registros,
                          precio_dolar_ids=dolar, tasas=tasas)
        for r in registros:  # una fila por producto Y sucursal
            con_precio.add(r.sku)
            if r.sucursal_id not in elegidas:
                continue
            salida.fila(**_fila(r))
            filas_por_sucursal[r.sucursal_id] += 1

    procesar(primera.get("items") or [])
    fallidas: list[int] = []
    for p in range(2, total_paginas + 1):
        try:
            procesar(pagina(p).get("items") or [])
        except Exception as exc:
            fallidas.append(p)
            log.warning("GDU: página %d falló — %s", p, exc)
        if p % 50 == 0:
            log.info("GDU: página %d/%d, %s filas", p, total_paginas, f"{salida.n:,}")
    # Una vuelta más por lo que falló: un corte de red pasajero no tiene que
    # costar productos (el 02/12/2026, 4 minutos sin red se llevaron 7 páginas).
    if fallidas or lotes_fallidos:
        log.info("GDU: reintento %d páginas y %d lotes de precios", len(fallidas), len(lotes_fallidos))
        time.sleep(30)
        for p in list(fallidas):
            try:
                procesar(pagina(p).get("items") or [])
                fallidas.remove(p)
            except Exception as exc:
                log.warning("GDU: página %d falló de nuevo — %s", p, exc)
        for numero, lote, names, barcodes, cats, dolar in lotes_fallidos:
            precios(numero, lote, names, barcodes, cats, dolar, reintento=True)
        for p in fallidas:
            salida.fallido(f"página {p}")
        if fallidas:
            log.warning("GDU: %d páginas no salieron ni reintentando: %s", len(fallidas), fallidas)

    # Por sucursal: la API no dice cuántos productos publica cada una. Está
    # completa si no quedó ningún lote de precios fallido (cada lote trae todas).
    sin_filas, nombres = [], set()
    for bid, meta in sorted(elegidas.items(), key=lambda kv: (kv[1]["cadena"], kv[1]["nombre"])):
        nombre = meta["nombre"] if meta["nombre"] not in nombres else f"{meta['nombre']} ({meta['cadena']})"
        nombres.add(nombre)
        salida.sucursal(nombre, filas=filas_por_sucursal.get(bid, 0))
        if not filas_por_sucursal.get(bid):
            sin_filas.append(_gdu_con_cadena(meta))
    salida.extra = {
        "sucursales_fuente": fuente,
        "cotizacion": fuente_cotizacion,
        "cotizacion_valor": cotizacion,
        "sucursales_sin_filas": sin_filas,
        "sucursales_desconocidas": dict(sorted(desconocidas.items())),
    }
    if desconocidas:
        log.warning("GDU: hay precios de listas que no son ninguna sucursal conocida: %s",
                    ", ".join(f"{pl} ({n} productos)" for pl, n in sorted(desconocidas.items())))
    salida.medir(publica, len(vistos), len(con_precio), "productos",
                 "totalItemCount del catálogo activo (página 1)")


# ── Ta-Ta ─────────────────────────────────────────────────────────────────

_TATA_PAGE = 100      # first=101 ya da HTTP 500
_TATA_VENTANA = 2500  # after + first no puede pasar de 2.500 (VTEX Intelligent Search)


def bajar_tata(salida: Salida, limite_paginas: int | None = None) -> None:
    """Ta-Ta COMPLETO, sucursal por sucursal (sus 15 regiones), por categoría.

    Detrás del GraphQL de tata.com.uy está VTEX Intelligent Search, que deja
    pedir solo las primeras 2.500 posiciones de una consulta: pidiendo el
    catálogo entero, cada sucursal se quedaba en 2.500 de ~8.500 (corrida del
    02/12/2026). Por categoría (38 de primer nivel; la que declara más de 2.500
    se baja por sus hijas) cada consulta queda debajo del corte. Probado el
    02/12/2026: Salto 8.933 de 8.933, Montevideo 8.262 de 8.262.

    Por sucursal queda en resumen.json cuántos publica la región (totalCount de
    la búsqueda vacía), cuántos se vieron con y sin precio, y las categorías que
    no salieron ni reintentando o que pasan de 2.500 sin hijas."""
    arbol = tata.categorias()
    lock = Lock()
    publicas: list[int] = []
    todos_cadena: set[str] = set()
    con_precio_cadena: set[str] = set()
    diagnosticada: list[bool] = []

    def pedir(cats: list[str], suc: dict, after: int, first: int) -> dict | None:
        url = tata._build_url(cats, first=first, after=str(after), region_id=suc["region_id"])
        data = tata._fetch(url, timeout=30)
        if data is None:
            diagnosticar(url)
            return None
        return ((data.get("data") or {}).get("search") or {}).get("products") or {}

    def diagnosticar(url) -> None:
        """tata._fetch devuelve None sin decir por qué. La primera vez que algo falla
        en la corrida, esa consulta se repite una vez para dejar el motivo en el log:
        el veredicto lo necesita para distinguir la red del entorno (o el sitio caído)
        de un cambio del sitio."""
        with lock:
            if diagnosticada:
                return
            diagnosticada.append(True)
        try:
            r = tata._SESSION.get(url, timeout=30)
            log.warning("Ta-Ta: repetí una consulta que falló para ver por qué: HTTP %d de %s",
                        r.status_code, urllib.parse.urlsplit(str(url)).hostname)
        except Exception as exc:
            log.warning("Ta-Ta: repetí una consulta que falló para ver por qué — %s", exc)

    def una_sucursal(suc: dict) -> None:
        vistos: set[str] = set()   # SKUs con precio, ya escritos
        todos: set[str] = set()    # también los sin precio: para la cobertura
        fallidos: list[dict] = []
        truncadas: dict[str, int] = {}

        def bajar(nodo: dict) -> None:
            cats = nodo["slug"].split("/")
            primera = pedir(cats, suc, 0, _TATA_PAGE)
            if primera is None:
                log.warning("Ta-Ta %s: %s no contestó", suc["nombre"], nodo["slug"])
                fallidos.append(nodo)
                return
            total = int((primera.get("pageInfo") or {}).get("totalCount") or 0)
            if total > _TATA_VENTANA and nodo.get("hijos"):
                for hijo in nodo["hijos"]:
                    bajar(hijo)
                return
            if total > _TATA_VENTANA:
                truncadas[nodo["slug"]] = total
            edges = list(primera.get("edges") or [])
            tope = min(total, _TATA_VENTANA)
            if limite_paginas:
                tope = min(tope, limite_paginas * _TATA_PAGE)
            after = len(edges)
            while after < tope:
                pag = pedir(cats, suc, after, min(_TATA_PAGE, _TATA_VENTANA - after))
                if pag is None:
                    log.warning("Ta-Ta %s: %s cortó en %d de %d", suc["nombre"], nodo["slug"], after, total)
                    fallidos.append(nodo)
                    break
                nuevos = pag.get("edges") or []
                if not nuevos:
                    break
                edges.extend(nuevos)
                after += len(nuevos)
                time.sleep(0.05)
            for e in edges:
                d = tata._parse_node(e["node"], suc)
                sku = str(d.get("sku") or "")
                if sku:
                    todos.add(sku)
                if not d.get("precio") or not sku or sku in vistos:
                    continue
                vistos.add(sku)
                lista = d.get("precio_lista")
                salida.fila(
                    cadena="Ta-Ta", sucursal_id=d.get("sucursal_id"), sucursal=d.get("sucursal_nombre"),
                    sku=sku, barcode=d.get("barcode"), nombre=d.get("nombre"), marca=d.get("marca"),
                    categoria=nodo["slug"].replace("/", " > "), precio=float(d["precio"]),
                    precio_lista=float(lista) if lista and lista != d["precio"] else None,
                    moneda=d["moneda"], url=d.get("url"),
                    disponible=d.get("disponible"), disponible_detalle=d.get("disponible_detalle"),
                )

        for nodo in arbol:
            bajar(nodo)
        # Una vuelta más por lo que falló (los SKU ya escritos no se repiten).
        if fallidos:
            time.sleep(20)
            otra_vez, fallidos[:] = list(fallidos), []
            for nodo in otra_vez:
                bajar(nodo)
        no_salieron = [f"categoría {n['slug']}" for n in fallidos]
        # Lo que se baja cortado en 2.500 también falta: es un pedido que no salió entero.
        no_salieron += [f"categoría {slug}: declara {_miles(t)} y no tiene hijas, se bajan {_miles(_TATA_VENTANA)}"
                        for slug, t in truncadas.items()]
        publica = _leer_publica(f"Ta-Ta {suc['nombre']}",
                                lambda: ((pedir([], suc, 0, 1) or {}).get("pageInfo") or {}).get("totalCount"))
        salida.sucursal(suc["nombre"], publica=publica, vistos=len(todos), con_precio=len(vistos),
                        filas=len(vistos), fallidos=no_salieron)
        with lock:
            if publica is not None:
                publicas.append(publica)
            todos_cadena.update(todos)
            con_precio_cadena.update(vistos)
        log.info("Ta-Ta: %s — %d productos con precio, %d en total (publica %s)",
                 suc["nombre"], len(vistos), len(todos), "?" if publica is None else publica)
        if no_salieron:
            log.warning("Ta-Ta %s: no salieron ni reintentando: %s", suc["nombre"], "; ".join(no_salieron))
        if publica is None:
            log.warning("Ta-Ta %s: no se pudo leer cuántos productos publica", suc["nombre"])
        elif not limite_paginas and len(todos) < publica * _UMBRAL:
            log.warning("Ta-Ta %s: bajó %d de %d publicados: ¿una categoría nueva que no está en "
                        "categorias_tata.json?", suc["nombre"], len(todos), publica)

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(una_sucursal, tata.SUCURSALES))
    # A nivel cadena: el catálogo de la sucursal que más publica, contra los
    # productos distintos que se vieron en toda la cadena.
    salida.medir(max(publicas) if publicas else None, len(todos_cadena), len(con_precio_cadena),
                 "productos", "totalCount de la búsqueda vacía de cada región",
                 esperadas=[s["nombre"] for s in tata.SUCURSALES])


# ── El Dorado ─────────────────────────────────────────────────────────────

# De a 4 departamentos a la vez. Cada página de 100 trae mucho JSON: con 8 llegaba a 228 MB
# aun escribiendo página por página (14/12/2026), y el servidor tenía 512 con la API adentro.
# Con 4 tarda unos minutos más y le pega más suave al sitio.
_ELDORADO_HILOS = 4


def bajar_eldorado(salida: Salida, limite_paginas: int | None = None) -> None:
    """El Dorado COMPLETO, tienda por tienda (17), por departamento.

    Su buscador deja pedir hasta 50 páginas de 100 por consulta (5.000): con
    páginas de 50, como antes, se cortaba en 2.500 y faltaba el 75%. Ningún
    departamento pasa de 5.000 (Comestibles, el mayor, ~3.700); si alguno pasa,
    se trocea por sus subcategorías. Si el orden por nombre deja algún producto
    afuera (empates), se repasa ese departamento ordenado por precio. Probado el
    02/12/2026: Montevideo 9.983 de 9.983.

    Por tienda queda en resumen.json cuántos productos publica (recordsFiltered
    de la búsqueda vacía), cuántos se vieron con y sin precio (por producto:
    un producto con dos SKU cuenta una vez) y lo que no salió ni reintentando."""
    try:
        deptos = eldorado.departamentos()
    except Exception as exc:
        log.warning("ElDorado: no pude leer los departamentos en vivo (%s): uso la lista guardada", exc)
        deptos = list(eldorado.DEPARTAMENTOS)
    vistos: dict[str, set] = defaultdict(set)      # sucursal -> SKUs ya escritos
    productos: dict[str, set] = defaultdict(set)   # sucursal -> productos vistos, con o sin precio
    con_precio: dict[str, set] = defaultdict(set)  # sucursal -> productos con algún SKU con precio
    no_salieron: dict[str, dict] = defaultdict(dict)  # sucursal -> lo que no salió (sin repetir)
    lock = Lock()
    pag, tope = eldorado._IS_PAGINA, eldorado._IS_TOPE

    def anotar(suc: dict, texto: str) -> None:
        with lock:
            no_salieron[suc["id"]][texto] = None

    def escribir(suc: dict, crudos: list[dict]) -> None:
        for p in crudos:
            pid = p.get("productId")
            registros = eldorado.parse_items(p, suc)
            if pid is not None:
                with lock:  # todos los productos vistos, con o sin precio: para la cobertura
                    productos[suc["id"]].add(pid)
                    if registros:
                        con_precio[suc["id"]].add(pid)
            for r in registros:
                with lock:
                    if not r.sku or r.sku in vistos[suc["id"]]:
                        continue
                    vistos[suc["id"]].add(r.sku)
                salida.fila(**_fila(r))

    def particion(suc: dict, ruta: str) -> None:
        primera = eldorado.buscar(ruta, suc["region_id"], 0, pag - 1)
        total = int(primera.get("recordsFiltered") or 0)
        if total > tope and ruta.count("category-") < 3:
            hijas = eldorado.subcategorias(ruta, suc["region_id"])
            if hijas:
                for h in hijas:
                    particion(suc, h)
                return
        if total > tope:
            log.warning("ElDorado %s: %s declara %d y no se puede partir más: se bajan %d",
                        suc["nombre"], ruta, total, tope)
            anotar(suc, f"{ruta}: declara {_miles(total)}, se bajan {_miles(tope)}")
        # Siempre páginas completas de 100 (to = from + 99), también la última:
        # el buscador contesta HTTP 400 a una página recortada (from 1000, to 1008).
        # Cada página se escribe apenas llega y de ella queda solo el productId: juntar
        # el JSON de un departamento entero (hasta 5.000 productos, 8 a la vez) llegaba
        # a 470 MB y el servidor de la plataforma tenía 512 (corrida del 14/12/2026).
        distintos: set = set()

        def tomar(pagina: list[dict]) -> None:
            distintos.update(p.get("productId") for p in pagina)
            escribir(suc, pagina)

        tomar(primera.get("products") or [])
        del primera
        hasta = min(total, tope) if not limite_paginas else min(total, tope, limite_paginas * pag)
        desde = pag
        while desde < hasta:
            nuevos = eldorado.buscar(ruta, suc["region_id"], desde, desde + pag - 1).get("products") or []
            if not nuevos:
                break
            tomar(nuevos)
            desde += pag
            time.sleep(0.05)
        if not limite_paginas and len(distintos) < min(total, tope):
            # El orden por nombre no es estable con nombres repetidos: se repasa
            # ordenado por precio y se suma lo que faltaba (lo de antes ya quedó escrito).
            desde = 0
            try:
                while desde < min(total, tope):
                    pagina = eldorado.buscar(ruta, suc["region_id"], desde, desde + pag - 1,
                                             orden="price:asc").get("products") or []
                    if not pagina:
                        break
                    tomar([p for p in pagina if p.get("productId") not in distintos])
                    desde += pag
            except Exception as exc:
                log.warning("ElDorado %s: el repaso de %s falló (%s)", suc["nombre"], ruta, exc)
                anotar(suc, f"el repaso por precio de {ruta}")

    def tarea(par) -> tuple | None:
        suc, depto = par
        try:
            particion(suc, f"category-1/{depto}")
            return None
        except Exception as exc:
            log.warning("ElDorado %s / %s: %s", suc["nombre"], depto, exc)
            return par

    with ThreadPoolExecutor(max_workers=_ELDORADO_HILOS) as ex:
        fallidas = [p for p in ex.map(tarea, [(s, d) for s in eldorado.SUCURSALES for d in deptos]) if p]
    # Una vuelta más por lo que falló, de a una (los SKU ya escritos no se repiten):
    # el 02/12/2026 un corte de red de 4 minutos dejó sucursales enteras en cero.
    if fallidas:
        log.info("ElDorado: reintento %d departamentos que fallaron", len(fallidas))
        time.sleep(30)
        fallidas = [p for p in map(tarea, fallidas) if p]
        for s, d in fallidas:
            anotar(s, f"departamento {d}")
        if fallidas:
            log.warning("ElDorado: no salieron ni reintentando: %s",
                        ", ".join(f"{s['nombre']}/{d}" for s, d in fallidas))

    publicas: list[int] = []
    for suc in eldorado.SUCURSALES:
        sid = suc["id"]
        publica = _leer_publica(f"ElDorado {suc['nombre']}",
                                lambda: eldorado.buscar("", suc["region_id"], 0, 0).get("recordsFiltered"))
        if publica is not None:
            publicas.append(publica)
        n = len(productos[sid])
        salida.sucursal(suc["nombre"], publica=publica, vistos=n, con_precio=len(con_precio[sid]),
                        filas=len(vistos[sid]), fallidos=list(no_salieron[sid]))
        log.info("ElDorado: %s — %d productos vistos, %d SKUs con precio (publica %s)",
                 suc["nombre"], n, len(vistos[sid]), "?" if publica is None else publica)
        if publica is None:
            log.warning("ElDorado %s: no se pudo leer cuántos productos publica", suc["nombre"])
        elif not limite_paginas and n < publica * _UMBRAL:
            log.warning("ElDorado %s: bajó %d de %d productos publicados", suc["nombre"], n, publica)
    salida.medir(max(publicas) if publicas else None,
                 len(set().union(*productos.values())), len(set().union(*con_precio.values())),
                 "productos", "recordsFiltered de la búsqueda vacía de cada tienda",
                 esperadas=[s["nombre"] for s in eldorado.SUCURSALES])


# ── LOi (Algolia) ─────────────────────────────────────────────────────────
# Algolia no deja pasar de 1.000 resultados por consulta ("you can only fetch the
# 1000 hits for this query"), y el catálogo son 3.091: se trocea por categoría,
# que es el facet que el propio buscador del sitio ya usa.

_LOI_TOPE = 1000


def _loi_consulta(params: str, query: str = "") -> dict:
    # _loi_post trae la key vigente y, si LOi la rotó, la relee del sitio y
    # reintenta solo (pasó el 28/09/2026: 403 con la key de la semana anterior).
    r = ls._loi_post(
        {"requests": [{"indexName": ls._LOI_ALGOLIA_INDEX, "query": query, "params": params}]},
        timeout=20,
    )
    r.raise_for_status()
    return r.json()["results"][0]


def bajar_loi(salida: Salida) -> None:
    base_filtro = "facetFilters=%5B%22product_enabled%3A1%22%5D"
    cabecera = _loi_consulta(f"hitsPerPage=1&{base_filtro}&facets=%5B%22category%22%5D&maxValuesPerFacet=1000")
    categorias = sorted((cabecera.get("facets") or {}).get("category", {}).keys())
    publica = _entero(cabecera.get("nbHits"))
    salida.total_reportado = publica or None
    log.info("LOi: %s productos en %d categorías", f"{cabecera.get('nbHits', 0):,}", len(categorias))

    vistos: set[str] = set()
    con_precio: set[str] = set()
    truncadas: dict[str, int] = {}

    def guardar(hits: list[dict]) -> None:
        for h in hits:
            pid = ls.sku_loi(h)  # el mismo código que la búsqueda en vivo y el chequeo diario
            if not pid or pid in vistos:
                continue
            vistos.add(pid)
            precios = ls.precio_loi(h)  # con la oferta por tiempo, si hay
            if precios is None:
                continue
            con_precio.add(pid)
            precio, lista = precios
            salida.fila(
                cadena="LOi", sku=pid, barcode=None, nombre=h.get("product_name"),
                marca=h.get("fabricante_name") or h.get("producer_name"),
                categoria=h.get("category"), precio=precio, precio_lista=lista,
                moneda=ls.moneda_loi(h), sucursales=1, sucursales_detalle="",
                url=h.get("product_url") or "https://loi.com.uy",
                # Solo se pide lo habilitado (product_enabled:1): LOi saca de la web lo que no vende (lo
                # deshabilitado da 404 «producto no disponible») y lo que lista, su página lo da InStock
                # (30/12/2026). El índice no trae el stock: es un «si» implícito.
                disponible=SI,
            )

    def bajar_categoria(cat: str) -> bool:
        """La categoría entera; False si una consulta falló (se reintenta al final)."""
        filtro = urllib.parse.quote(json.dumps([["product_enabled:1"], [f"category:{cat}"]]))
        pagina = 0
        while True:
            try:
                res = _loi_consulta(f"hitsPerPage=1000&page={pagina}&facetFilters={filtro}")
            except Exception as exc:
                log.warning("LOi: categoría %s pág %d — %s", cat, pagina, exc)
                return False
            if pagina == 0 and (_entero(res.get("nbHits")) or 0) > _LOI_TOPE:
                truncadas[cat] = int(res["nbHits"])
            hits = res.get("hits") or []
            guardar(hits)
            if pagina + 1 >= (res.get("nbPages") or 1) or not hits:
                return True
            pagina += 1
            time.sleep(0.1)

    # Antes, una categoría que fallaba cortaba ahí, sin reintento y sin aviso en
    # el resumen. Ahora va a una vuelta más, después de una pausa.
    fallidas = [c for c in categorias if not bajar_categoria(c)]
    if fallidas:
        log.info("LOi: reintento %d categorías que fallaron", len(fallidas))
        time.sleep(20)
        fallidas = [c for c in fallidas if not bajar_categoria(c)]
        for cat in fallidas:
            salida.fallido(f"categoría {cat}")
        if fallidas:
            log.warning("LOi: no salieron ni reintentando: %s", ", ".join(fallidas))
    for cat, n in truncadas.items():
        salida.fallido(f"categoría {cat}: declara {_miles(n)}, Algolia da {_miles(_LOI_TOPE)}")
        log.warning("LOi: la categoría %s declara %d y Algolia da %d", cat, n, _LOI_TOPE)
    log.info("LOi: %s productos distintos", f"{len(vistos):,}")
    salida.medir(publica, len(vistos), len(con_precio), "productos", "nbHits con product_enabled:1")


# ── FarmaShop / Botiga / Pigalle / Mosca (Magento 2) ──────────────────────

# products(search:"") devuelve 0 en este Magento: la busqueda vacia no lista nada.
# Filtrando por la categoria raiz (category_id=2, "Base") sí sale el catalogo
# entero -- 18.424 productos, medido el 21/09/2026.
#
# FarmaShop y Botiga (09/12/2026). Ivan: «por más que compartan el mismo mundo,
# son dos e-commerce distintos… FarmaShop no vende televisores, Botiga vende
# televisores». Son dos tiendas («store view») del mismo Magento y del mismo
# GraphQL: con el header «Store: botiga_view» (live_search.BOTIGA_STORE)
# contesta como Botiga, con su raíz (48001, «Botiga_Base»: Novedades,
# Electrobelleza, Hogar…), y sin él, como FarmaShop (raíz 2), en cualquiera de
# los dos dominios. Pero el filtro por categoría no separa las tiendas: el
# 09/12/2026 el árbol de FarmaShop traía 2.858 de los 2.911 productos de Botiga
# (su «Hogar» dice tener 342 y el filtro trae más de 1.000: 866 son de Botiga),
# y así se le colaban los televisores y las heladeras de Botiga, con un link que
# daba 404. Lo que separa es lo que el producto tiene EN ESA TIENDA: su página
# (url_rewrites) y sus categorías, las dos. Medido ese día barriendo la raíz de
# cada tienda y abriendo 25 páginas de cada caso: con las dos, abrían las 25 en
# FarmaShop (14.960 productos) y las 25 en Botiga (2.506); sin ninguna, 404 las
# 25 en las dos tiendas; con página pero sin categorías, 404 las 25 en FarmaShop
# (211) y 15 de 25 en Botiga (43); con categorías pero sin página, casi todas
# 404 o redirigidas (27 y 10). Con solo la página se colaban esos 211 de
# FarmaShop. Así cada una se queda con lo suyo (_MAGENTO_SOLO_LO_SUYO), con el
# link de su página, y lo que venden las dos (unos 200) está una vez en cada
# una: nada se cuenta dos veces en una misma cadena.
#
# Pero PAGINAR ese catálogo pierde productos: el orden tiene empates y cada
# consulta puede caer en otra réplica del buscador, así que entre una página y
# la siguiente el catálogo se reordena. El 02/12/2026 salieron 3.970 productos
# distintos de los 18.134 de FarmaShop (la página 40, pedida de nuevo, traía
# 100 que no habían salido), y ordenar no se puede: solo acepta position,
# relevance y special_pickup, con los mismos empates. Por eso se baja POR
# CATEGORÍA, cada una en UNA sola consulta de hasta 1.000 productos (contesta
# 1.000 en ~5 s; con 5.000 su servidor corta a los 30 s): lo que viene en una
# sola respuesta no depende del orden. La que tiene más de 1.000 va por sus hijas.
_MAGENTO_RAIZ = "2"
# Cómo termina el link de cada producto (FarmaShop y Botiga, «.html»; Pigalle y
# Mosca, nada): live_search.sufijo_magento.
_MAGENTO_PAGINA = 1000
# Mosca no deja pedir más de 500 por consulta, y lo dice de la peor manera: con
# 501 o más contesta total_count 0 y ninguno, sin error (07/12/2026). Con 1.000,
# cada categoría habría «venido entera» vacía.
_MAGENTO_PAGINA_DE = {"Mosca": 500}
_MAGENTO_CATALOGO = """
query Catalogo($cat: String!, $pageSize: Int!, $currentPage: Int!) {
  products(filter: {category_id: {eq: $cat}}, pageSize: $pageSize, currentPage: $currentPage) {
    total_count
    items {
      name
      sku
      url_key
      stock_status
      price_range { minimum_price { final_price { value currency } regular_price { value } } }
    }
  }
}
"""
# stock_status (IN_STOCK / OUT_OF_STOCK): si se puede comprar en esa tienda. No hace más lenta la
# consulta (medido el 30/12/2026: FarmaShop, 1.000 con página y categorías, 18 a 20 s sin y 19 a 21
# con). FarmaShop, Pigalle y Mosca listan solo lo que tienen; Botiga, también lo agotado (14 de 207).
_MAGENTO_DISPONIBLE = {"IN_STOCK": SI, "OUT_OF_STOCK": NO}
# Con la página (url_rewrites) y las categorías de cada producto en la tienda:
# para las que comparten el Magento (_MAGENTO_SOLO_LO_SUYO). En una categoría no
# hace más lenta la consulta (medido el 09/12/2026: 10 a 14 s por 1.000, con y
# sin). En las páginas hondas de la raíz, sí: la 16 de FarmaShop pasa de 18 s a
# más de 30 y el servidor corta (ese día, la 15 a la 18 no contestaron en
# ninguna vuelta). Por eso el barrido de la raíz pide solo la página
# (_MAGENTO_CATALOGO_SOLO_PAGINA): lo que sale únicamente ahí (~100 productos de
# 18.500) se separa con la página nomás: lo que cuelga solo de la raíz no tiene
# categorías aunque se venda (de los que suma así, abren ~7 de cada 10).
_MAGENTO_CATALOGO_SOLO_PAGINA = _MAGENTO_CATALOGO.replace("url_key\n", "url_key\n      url_rewrites { url }\n")
_MAGENTO_CATALOGO_CON_PAGINA = _MAGENTO_CATALOGO_SOLO_PAGINA.replace(
    "url_rewrites { url }\n", "url_rewrites { url }\n      categories { id }\n")
_MAGENTO_HIJAS = """
query Hijas($id: String!) { categoryList(filters: {ids: {eq: $id}}) { children { id name } } }
"""
# La tienda («store view») con la que se le habla al GraphQL, si no es la de
# por defecto: Botiga (ver arriba). Su raíz sale de su storeConfig.
_MAGENTO_STORE = {"Botiga": ls.BOTIGA_STORE}
_MAGENTO_STORE_CONFIG = "query Tienda { storeConfig { store_code root_category_id } }"
# Las que comparten el Magento con otra tienda: cada producto es suyo solo si
# tiene página (url_rewrites) y categorías en ella; el que no, es de la otra y no
# es fila ni cuenta como visto.
_MAGENTO_SOLO_LO_SUYO = {"FarmaShop", "Botiga"}
# Mosca muestra cada producto en su moneda y el GraphQL dice «UYU» en todos: la
# de verdad está en un atributo que cuesta pedir (live_search.MAGENTO_ATRIBUTO_MONEDA;
# con el catálogo, de a 500, cada consulta tardaría ~34 s en vez de 4). Se baja
# el catálogo como siempre y después la moneda, de a 200 códigos por consulta
# (~10 s cada una, el 07/12/2026). El producto cuya moneda no se supo no es una
# fila: un precio en dólares que sale como pesos es peor que uno que falta.
_MAGENTO_MONEDA_LOTE = 200


def _monedas_magento(cadena: str, base: str, skus: list[str]) -> tuple[dict[str, str | None], list[list[str]]]:
    """La moneda de cada SKU según su atributo: {sku: «USD», «UYU» o None si el
    producto no lo trae}, y los lotes que no contestaron ni reintentando."""
    consulta = ls.MAGENTO_MONEDAS % ls.campos_moneda_magento(cadena)
    lotes = [skus[i:i + _MAGENTO_MONEDA_LOTE] for i in range(0, len(skus), _MAGENTO_MONEDA_LOTE)]
    monedas: dict[str, str | None] = {}

    def uno(lote: list[str]) -> list[str] | None:
        data = _magento(cadena, base, consulta, {"skus": lote, "pageSize": len(lote)})
        if data is None:
            return lote
        for it in (data.get("products") or {}).get("items") or []:
            monedas[it.get("sku")] = ls.moneda_del_atributo(it, cadena)
        return None

    with ThreadPoolExecutor(max_workers=4) as ex:
        fallaron = [lote for lote in ex.map(uno, lotes) if lote]
    if fallaron:  # una vez más, después de una pausa
        time.sleep(20)
        fallaron = [lote for lote in map(uno, fallaron) if lote]
    return monedas, fallaron


def _magento(cadena: str, base: str, query: str, variables: dict, intentos: int = 3) -> dict | None:
    """Una consulta al GraphQL de Magento, con reintentos.

    FarmaShop tarda hasta 25 segundos por consulta: con el timeout de 20 s de
    antes, una consulta lenta cortaba la cadena entera a la mitad (pasó el
    21/09 y el 28/09). Timeout largo, tres intentos con espera, y si ni así
    sale se devuelve None, para reintentarla al final sin frenar el resto.

    Botiga va con su tienda en el header «Store» (_MAGENTO_STORE): sin él, el
    GraphQL contesta como FarmaShop también en su dominio."""
    cabeceras = dict(ls._MAGENTO_HEADERS)
    if cadena in _MAGENTO_STORE:
        cabeceras["Store"] = _MAGENTO_STORE[cadena]
    for intento in range(1, intentos + 1):
        try:
            r = requests.post(f"{base}/graphql", json={"query": query, "variables": variables},
                              headers=cabeceras, timeout=60)
            r.raise_for_status()
            cuerpo = r.json()
            if cuerpo.get("data") is None:
                raise RuntimeError(str(cuerpo.get("errors"))[:300])
            return cuerpo["data"]
        except Exception as exc:
            log.warning("%s: %s, intento %d/%d — %s", cadena, variables, intento, intentos, exc)
            if intento < intentos:
                time.sleep(3 * intento)
    return None


def _raiz_magento(cadena: str, base: str) -> str:
    """La categoría raíz de la tienda: 2 en todas, salvo las que van con su
    tienda en el header (Botiga), que la dicen en su storeConfig. Si el GraphQL
    no contesta como esa tienda, se corta: bajaría lo de FarmaShop con el nombre
    de Botiga."""
    if cadena not in _MAGENTO_STORE:
        return _MAGENTO_RAIZ
    data = _magento(cadena, base, _MAGENTO_STORE_CONFIG, {})
    config = (data or {}).get("storeConfig") or {}
    if config.get("store_code") != _MAGENTO_STORE[cadena] or not config.get("root_category_id"):
        raise RuntimeError(f"{cadena}: el GraphQL no contestó como su tienda ({_MAGENTO_STORE[cadena]}): "
                           f"{config or 'sin storeConfig'}")
    return str(config["root_category_id"])


def bajar_magento(salida: Salida, cadena: str, base: str, limite_paginas: int | None = None) -> None:
    """El catálogo entero, por categoría (ver arriba por qué no se pagina).

    Con limite_paginas (para probar rápido) baja solo esa cantidad de
    categorías de primer nivel y no barre la raíz."""
    vistos: set = set()  # todos los SKU vistos, con o sin precio: para la cobertura
    con_precio = 0
    sufijo = ls.sufijo_magento(cadena)
    por_consulta = _MAGENTO_PAGINA_DE.get(cadena, _MAGENTO_PAGINA)
    lock = Lock()
    fallidas: list[tuple[str, str]] = []
    # Mosca: las filas esperan a saber su moneda (_monedas_magento).
    sin_moneda: list[dict] | None = [] if cadena in ls.MAGENTO_ATRIBUTO_MONEDA else None
    # FarmaShop y Botiga: lo que trae el filtro y no tiene página en esta tienda es de la otra.
    solo_lo_suyo = cadena in _MAGENTO_SOLO_LO_SUYO
    consulta = _MAGENTO_CATALOGO_CON_PAGINA if solo_lo_suyo else _MAGENTO_CATALOGO
    ajenos: set = set()

    def escribir(items) -> int:
        nonlocal con_precio
        nuevos = 0
        with lock:
            for it in items or []:
                sku = it.get("sku")
                if not sku or sku in vistos or sku in ajenos:
                    continue  # el mismo producto está en varias categorías: una fila
                link = None
                if solo_lo_suyo:
                    paginas_suyas = sorted((r.get("url") for r in it.get("url_rewrites") or [] if r.get("url")),
                                           key=lambda u: (u.count("/"), len(u)))
                    # Las categorías, si se pidieron (el barrido de la raíz no las pide).
                    sin_categorias = "categories" in it and not it["categories"]
                    if not paginas_suyas or sin_categorias:
                        ajenos.add(sku)  # sin página o sin categorías en esta tienda: es de la otra
                        nuevos += 1      # para el barrido, también es algo que no se había visto
                        continue
                    link = f"{base}/{paginas_suyas[0]}"  # la suya, no la de una categoría
                vistos.add(sku)
                nuevos += 1
                precios = ((it.get("price_range") or {}).get("minimum_price") or {})
                final = (precios.get("final_price") or {}).get("value")
                regular = (precios.get("regular_price") or {}).get("value")
                if not final:
                    continue
                con_precio += 1
                fila = dict(
                    cadena=cadena, sku=sku, nombre=_sin_entidades(it.get("name")), precio=float(final),
                    precio_lista=float(regular) if regular and regular > final else None,
                    # La que dice Magento (FarmaShop, Botiga y Pigalle, pesos); sin el dato, pesos.
                    moneda=ls.moneda_magento(precios.get("final_price")),
                    url=link or (f"{base}/{it.get('url_key')}{sufijo}" if it.get("url_key") else base),
                    disponible=_MAGENTO_DISPONIBLE.get(str(it.get("stock_status") or "").upper(), SIN_DATO),
                )
                if sin_moneda is None:
                    salida.fila(**fila)
                else:
                    sin_moneda.append(fila)
        return nuevos

    def pagina(cat: str, cuantos: int, numero: int, q: str | None = None) -> dict | None:
        data = _magento(cadena, base, q or consulta, {"cat": cat, "pageSize": cuantos, "currentPage": numero})
        return None if data is None else (data.get("products") or {})

    def hijas(cat: str) -> list[tuple[str, str]] | None:
        """Las hijas de una categoría; None si la consulta no salió (no es lo mismo que no tener)."""
        data = _magento(cadena, base, _MAGENTO_HIJAS, {"id": cat})
        if data is None:
            return None
        lista = data.get("categoryList") or []
        return [(str(h["id"]), h.get("name") or str(h["id"]))
                for h in ((lista[0].get("children") if lista else None) or [])]

    def barrer(cat: str, total: int, vueltas: int = 3, q: str | None = None) -> None:
        """Por páginas, varias vueltas, hasta que una no traiga nada nuevo: para
        una categoría sin hijas con más de 1.000 (Mosca, 500), o lo que cuelga directo de la raíz.
        Se recorre por CANTIDAD de páginas, no hasta la primera corta: Pigalle
        devolvía 99 items en una página del medio.

        La página que no contestó en ninguna vuelta queda como pedido fallido: el
        02/12/2026, en FarmaShop, las páginas 17 y 18 de la raíz fallaban los tres
        intentos y no lo decía nadie."""
        sin_respuesta: set[int] | None = None
        for vuelta in range(1, vueltas + 1):
            nuevos = 0
            fallaron: set[int] = set()
            for numero in range(1, -(-total // por_consulta) + 1):
                datos = pagina(cat, por_consulta, numero, q)
                if datos is None:
                    fallaron.add(numero)
                    continue
                nuevos += escribir(datos.get("items"))
            sin_respuesta = fallaron if sin_respuesta is None else sin_respuesta & fallaron
            log.info("%s: categoría %s por páginas, vuelta %d: %d nuevos", cadena, cat, vuelta, nuevos)
            if not nuevos:
                break
        for numero in sorted(sin_respuesta or ()):
            salida.fallido(f"página {numero} de la categoría {cat} (por páginas)")
        if sin_respuesta:
            log.warning("%s: categoría %s, páginas que no contestaron en ninguna vuelta: %s",
                        cadena, cat, sorted(sin_respuesta))

    def categoria(cat: str, nombre: str) -> list[tuple[str, str]]:
        """Baja la categoría en una consulta. Si tiene más de 1.000 (Mosca, 500), devuelve sus hijas."""
        try:
            datos = pagina(cat, por_consulta, 1)
            if datos is None:
                raise RuntimeError("no contestó")
            escribir(datos.get("items"))
            total = datos.get("total_count") or 0
            if total <= por_consulta:
                return []  # vino entera en una sola consulta
            sub = hijas(cat)
            if sub is None:
                raise RuntimeError("no contestó la lista de sus hijas")
            if not sub:
                barrer(cat, total)
            return sub
        except Exception as exc:
            log.warning("%s: categoría %s (%s) — %s", cadena, nombre, cat, exc)
            with lock:
                fallidas.append((cat, nombre))
            return []

    def recorrer(cats: list[tuple[str, str]]) -> None:
        """Cuatro consultas a la vez. Las hijas de una categoría grande entran a la
        misma cola: Promociones, en FarmaShop, tiene unas 300."""
        with ThreadPoolExecutor(max_workers=4) as ex:
            pendientes = {ex.submit(categoria, c, n) for c, n in cats}
            while pendientes:
                hechos, pendientes = wait(pendientes, return_when=FIRST_COMPLETED)
                for f in hechos:
                    for c, n in f.result():
                        with lock:
                            if c in exploradas:
                                continue
                            exploradas.add(c)
                        pendientes.add(ex.submit(categoria, c, n))

    raiz = _raiz_magento(cadena, base)
    cabecera = pagina(raiz, 1, 1)
    if cabecera is None:
        raise RuntimeError(f"{cadena}: no contestó")
    total_raiz = _entero(cabecera.get("total_count"))
    total = total_raiz or 0
    salida.total_reportado = total or None
    # Sin la lista de categorías, todo queda para el barrido de la raíz de abajo.
    primeras = hijas(raiz) or []
    if limite_paginas:
        primeras = primeras[:limite_paginas]
    exploradas: set[str] = {raiz} | {c for c, _ in primeras}
    log.info("%s: %s productos en la raíz (category_id %s), %d categorías de primer nivel",
             cadena, f"{total:,}", raiz, len(primeras))
    recorrer(primeras)

    # Una vuelta más por lo que falló: suele ser el sitio lento, no roto.
    if fallidas:
        time.sleep(20)
        otra_vez, fallidas[:] = list(fallidas), []
        recorrer(otra_vez)
        for cat, nombre in fallidas:
            salida.fallido(f"categoría {nombre} ({cat})")
        if fallidas:
            log.warning("%s: no salieron ni reintentando: %s", cadena, ", ".join(n for _, n in fallidas))
    # Lo que cuelga directo de la raíz y de ninguna categoría (o un sitio sin
    # categorías): por páginas, varias vueltas. En FarmaShop y Botiga, lo de la
    # otra tienda también cuenta como visto (no es lo que falta), y la raíz se
    # pide sin las categorías de cada producto (_MAGENTO_CATALOGO_SOLO_PAGINA).
    if not limite_paginas and len(vistos) + len(ajenos) < total:
        log.info("%s: por categoría salieron %s de %s; barro la raíz",
                 cadena, f"{len(vistos) + len(ajenos):,}", f"{total:,}")
        barrer(raiz, total, q=_MAGENTO_CATALOGO_SOLO_PAGINA if solo_lo_suyo else None)
    # Lo que publica: lo de la raíz. En FarmaShop y Botiga, sin lo de la otra
    # tienda (su raíz trae las dos: la de FarmaShop, 18.500, con 2.858 de Botiga
    # el 09/12/2026).
    publica, referencia = total_raiz, f"total_count de la raíz (category_id {raiz})"
    if solo_lo_suyo:
        publica = None if total_raiz is None else max(0, total_raiz - len(ajenos))
        referencia += ", sin lo que es de la otra tienda (sin página o sin categorías en esta)"
        salida.extra = {"de_la_otra_tienda": len(ajenos)}
        log.info("%s: %s de lo que trae su raíz es de la otra tienda (sin página o sin categorías acá): no son filas",
                 cadena, f"{len(ajenos):,}")
    total = publica or 0
    if sin_moneda:
        monedas, fallaron = _monedas_magento(cadena, base, [f["sku"] for f in sin_moneda])
        for lote in fallaron:
            salida.fallido(f"la moneda de {len(lote)} productos (no contestó)")
        no_contesto = {sku for lote in fallaron for sku in lote}
        sin_atributo = 0
        for fila in sin_moneda:
            moneda = monedas.get(fila["sku"])
            if moneda is None:  # su lote no contestó, o el producto no vino con el atributo
                con_precio -= 1
                sin_atributo += fila["sku"] not in no_contesto
                continue
            salida.fila(**{**fila, "moneda": moneda})
        if sin_atributo:
            salida.fallido(f"la moneda de {sin_atributo} productos (no vino el atributo)")
        log.info("%s: moneda de cada producto: %s en dólares, %s en pesos, %s sin saber (sin fila)", cadena,
                 f"{sum(1 for m in monedas.values() if m == 'USD'):,}",
                 f"{sum(1 for m in monedas.values() if m == 'UYU'):,}", f"{len(sin_moneda) - salida.n:,}")
    log.info("%s: %s productos distintos, %s con precio, de %s publicados",
             cadena, f"{len(vistos):,}", f"{con_precio:,}", f"{total:,}")
    if total and not limite_paginas and len(vistos) < total * _UMBRAL:
        log.warning("%s: bajó %s de %s publicados", cadena, f"{len(vistos):,}", f"{total:,}")
    salida.medir(publica, len(vistos), con_precio, "productos", referencia)


# ── WooCommerce (Electrohogar) ────────────────────────────────────────────
# La Store API de WooCommerce lista el catalogo sin autenticacion. Los precios
# vienen como enteros en la unidad minima: currency_minor_unit dice cuantos
# decimales tiene.

_UA_JSON = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0",
            "Accept": "application/json"}
# Una página que falla se pide de nuevo después de esta pausa; si sigue fallando,
# queda como pedido fallido y se sigue con la próxima (antes cortaba la cadena).
_PAUSA_PAGINA = 10
# Tantas páginas seguidas que fallan son un sitio que dejó de contestar: se corta.
_PAGINAS_SEGUIDAS = 3
# Un 429 dice cuánto esperar (Retry-After): se respeta, hasta 2 minutos y dos
# veces por página. El 02/12/2026 CoverCompany contestó 429 con «retry-after: 60»
# a la primera página: reintentar a los 10 s era insistir más rápido de lo que
# pedía el sitio.
_ESPERA_429_TOPE = 120
_ESPERAS_429 = 2


def _segundos(valor, si_no: int = 30) -> int:
    try:
        return max(1, math.ceil(float(valor)))
    except (TypeError, ValueError):
        return si_no


def _pedir_pagina(cadena: str, pagina: int, url: str, params: dict, leer):
    """Una página de WooCommerce o Shopify, con un reintento después de una pausa.
    Ante un 429 se espera lo que pide el sitio. Devuelve lo que devuelve
    leer(respuesta) (que levanta si la respuesta no sirve), o None si no salió."""
    fallas = esperas = 0
    while True:
        try:
            r = requests.get(url, params=params, headers=_UA_JSON, timeout=25)
            if r.status_code == 429 and esperas < _ESPERAS_429:
                espera = min(_segundos(r.headers.get("Retry-After")), _ESPERA_429_TOPE)
                esperas += 1
                log.warning("%s: página %d: el sitio pide esperar %d s (429)", cadena, pagina, espera)
                time.sleep(espera)
                continue
            r.raise_for_status()
            return leer(r)
        except Exception as exc:
            fallas += 1
            log.warning("%s: página %d, intento %d/2 — %s", cadena, pagina, fallas, exc)
            if fallas >= 2:
                return None
            time.sleep(_PAUSA_PAGINA)


def _woo_precio(valor, minor: int):
    if valor in (None, ""):
        return None
    try:
        return round(int(valor) / (10 ** minor), 2)
    except (TypeError, ValueError):
        return None


def bajar_woocommerce(salida: Salida, cadena: str, base: str, limite_paginas: int | None = None) -> None:
    """El catálogo entero de la Store API, de a 100.

    El total sale de la cabecera X-WP-Total de la primera página (antes no se
    guardaba). Una página del medio que falla se reintenta una vez después de
    una pausa y, si no sale, queda como pedido fallido y se sigue con la
    próxima: antes cortaba todo lo que venía después, en silencio, y la cadena
    terminaba «bien»."""
    vistos: set = set()       # productos vistos, con o sin precio
    con_precio: set = set()
    escritos: set[str] = set()  # SKU ya escritos: una fila por SKU, como las demás
    publica: int | None = None
    paginas: int | None = None

    def leer(r):
        items = r.json()
        if not isinstance(items, list):
            raise ValueError("la respuesta no es una lista de productos")
        return r, items

    def pedir(p: int):
        return _pedir_pagina(cadena, p, f"{base}/wp-json/wc/store/v1/products", {"per_page": 100, "page": p}, leer)

    pagina, seguidas = 1, 0
    while True:
        if limite_paginas and pagina > limite_paginas:
            salida.fin = "limite"
            break
        if paginas is not None and pagina > paginas:
            salida.fin = "natural"
            break
        respuesta = pedir(pagina)
        if respuesta is None:
            if pagina == 1:
                raise RuntimeError(f"{cadena}: no contestó la primera página")
            salida.fallido(f"página {pagina}")
            seguidas += 1
            if paginas is None or seguidas >= _PAGINAS_SEGUIDAS:
                salida.fin = "error"
                break
            pagina += 1
            continue
        seguidas = 0
        r, items = respuesta
        if pagina == 1:
            publica = _entero(r.headers.get("X-WP-Total"))
            paginas = _entero(r.headers.get("X-WP-TotalPages"))
            if paginas is None and publica is not None:
                paginas = max(1, math.ceil(publica / 100))
            log.info("%s: %s productos", cadena, "?" if publica is None else f"{publica:,}")
        for it in items:
            pid = it.get("id")
            vistos.add(pid)
            precios = it.get("prices") or {}
            minor = precios.get("currency_minor_unit", 2)
            precio = _woo_precio(precios.get("price"), minor)
            if precio is None:
                continue
            con_precio.add(pid)
            sku = it.get("sku") or str(pid)
            if sku in escritos:
                continue
            escritos.add(sku)
            regular = _woo_precio(precios.get("regular_price"), minor)
            marcas = [_sin_entidades(b.get("name")) for b in (it.get("brands") or []) if b.get("name")]
            cats = [_sin_entidades(c.get("name")) for c in (it.get("categories") or []) if c.get("name")]
            disponible, detalle = ls.disponible_woocommerce(it)
            salida.fila(
                cadena=cadena, sku=sku, barcode=None,
                nombre=_sin_entidades(it.get("name")), marca=", ".join(marcas) or None,
                categoria=" > ".join(cats) or None, precio=precio,
                precio_lista=regular if regular and regular > precio else None,
                moneda=precios.get("currency_code") or "UYU",
                sucursales=1, sucursales_detalle="", url=it.get("permalink") or base,
                disponible=disponible, disponible_detalle=detalle,
            )
        if len(items) < 100:
            salida.fin = "natural"
            break
        pagina += 1
        time.sleep(0.1)
    salida.medir(publica, len(vistos), len(con_precio), "productos", "cabecera X-WP-Total de la página 1")


# ── Shopify (CoverCompany) ────────────────────────────────────────────────
# /products.json es el feed publico de cualquier tienda Shopify. Una fila por
# VARIANTE: cada una tiene su SKU y su precio.

def bajar_shopify(salida: Salida, cadena: str, base: str, limite_paginas: int | None = None) -> None:
    """Su API no dice cuántos productos tiene: está completa si la lista terminó
    sola (una página vacía, fin «natural») y sin páginas que fallaran. Una página
    que falla se reintenta una vez después de una pausa; si no sale, queda como
    pedido fallido y se sigue (antes cortaba todo lo que venía después)."""
    productos_vistos: set = set()
    productos_con_precio: set = set()
    escritos: set[str] = set()
    total = 0

    def pedir(p: int) -> list | None:
        return _pedir_pagina(cadena, p, f"{base}/products.json", {"limit": 250, "page": p},
                             lambda r: (r.json() or {}).get("products") or [])

    pagina, seguidas = 1, 0
    while True:
        if limite_paginas and pagina > limite_paginas:
            salida.fin = "limite"
            break
        productos = pedir(pagina)
        if productos is None:
            if pagina == 1:
                raise RuntimeError(f"{cadena}: no contestó la primera página")
            salida.fallido(f"página {pagina}")
            seguidas += 1
            if seguidas >= _PAGINAS_SEGUIDAS:
                salida.fin = "error"
                break
            pagina += 1
            continue
        seguidas = 0
        if not productos:
            salida.fin = "natural"
            break
        for prod in productos:
            pid = prod.get("id") or prod.get("handle")
            productos_vistos.add(pid)
            # Cada variante con su SKU, su nombre y su precio como los da la
            # búsqueda en vivo y el chequeo diario (live_search.registros_shopify):
            # el mismo número en los tres (09/12/2026). CoverCompany, en dólares.
            registros = ls.registros_shopify(prod, cadena, base)
            if registros:
                productos_con_precio.add(pid)
            for rec in registros:
                if rec.sku in escritos:
                    continue
                escritos.add(rec.sku)
                salida.fila(**_fila(rec))
                total += 1
        pagina += 1
        time.sleep(0.1)
    log.info("%s: %s filas", cadena, f"{total:,}")
    salida.medir(None, len(productos_vistos), len(productos_con_precio), "productos",
                 "su API no dice cuántos tiene: vale que la lista termine sola")


# ── VTEX sin sucursales (Farmacity) ───────────────────────────────────────
# El catálogo viejo de VTEX (/api/catalog_system/pub/products/search) lista sin
# buscar nada, de a 50, y dice el total en la cabecera «resources: 0-49/6241».
# No deja pasar de la posición 2.500 (_from 3000 da HTTP 400): se baja por
# departamento (fq=C:/<id>/) y el que pase de 2.550, por sus hijas. Medido el
# 07/12/2026 en Farmacity: 6.241 productos, el departamento mayor (Medicamentos)
# 1.812, y los departamentos suman exactamente el total.

_VTEX_PAGINA = 50
_VTEX_TOPE = 2550   # la última página que contesta empieza en 2.500


def _vtex_total(r) -> int | None:
    """El total de la cabecera «resources: 0-49/6241»."""
    valor = (r.headers.get("resources") or "").rsplit("/", 1)[-1]
    return _entero(valor)


def bajar_vtex(salida: Salida, cadena: str, base: str, registros, limite_paginas: int | None = None) -> None:
    """El catálogo entero de una tienda VTEX de un solo precio, por departamento.
    `registros(producto)` lo pasa a ProductRecord (uno por SKU con precio):
    Farmacity usa live_search.registros_farmacity, lo mismo que su búsqueda en
    vivo. Una página o un departamento que falla se reintenta al final, después
    de una pausa; si no sale, queda como pedido fallido."""
    buscador = f"{base}/api/catalog_system/pub/products/search"
    vistos: set = set()        # productos vistos, con o sin precio
    con_precio: set = set()
    escritos: set[str] = set()  # SKU ya escritos: una fila por SKU

    def pedir(url: str, params: dict | None = None):
        ultimo = None
        for intento in (1, 2, 3):
            try:
                r = requests.get(url, params=params, headers=_UA_JSON, timeout=60)
                if r.status_code in (200, 206):
                    return r
                ultimo = f"HTTP {r.status_code}"
                if r.status_code == 429:
                    time.sleep(min(_segundos(r.headers.get("Retry-After")), _ESPERA_429_TOPE))
                    continue
            except requests.RequestException as exc:
                ultimo = str(exc)
            if intento < 3:
                time.sleep(3 * intento)
        raise RuntimeError(f"{cadena}: no contestó ({ultimo})")

    def pagina(fq: str | None, desde: int) -> tuple[int | None, list[dict]]:
        params = {"_from": desde, "_to": desde + _VTEX_PAGINA - 1}
        if fq:
            params["fq"] = fq
        r = pedir(buscador, params)
        return _vtex_total(r), r.json() or []

    def escribir(productos: list[dict]) -> None:
        for raw in productos:
            pid = raw.get("productId") or raw.get("linkText")
            vistos.add(pid)
            for rec in registros(raw):
                con_precio.add(pid)
                if rec.sku in escritos:
                    continue
                escritos.add(rec.sku)
                salida.fila(**_fila(rec))

    def departamento(ruta: str, nodo: dict) -> list[tuple]:
        """Baja un departamento (ruta «/2228/»); devuelve las páginas que fallaron."""
        fq = f"C:{ruta}"
        total, primeros = pagina(fq, 0)
        total = total or 0
        hijas = nodo.get("children") or []
        if total > _VTEX_TOPE and hijas:
            fallas = []
            for h in hijas:
                fallas += departamento(f"{ruta}{h['id']}/", h)
            return fallas
        if total > _VTEX_TOPE:
            salida.fallido(f"{nodo.get('name')}: declara {_miles(total)}, se bajan {_miles(_VTEX_TOPE)}")
        escribir(primeros)
        hasta = min(total, _VTEX_TOPE)
        if limite_paginas:
            hasta = min(hasta, limite_paginas * _VTEX_PAGINA)
        fallas = []
        for desde in range(_VTEX_PAGINA, hasta, _VTEX_PAGINA):
            time.sleep(0.1)
            try:
                escribir(pagina(fq, desde)[1])
            except Exception as exc:
                log.warning("%s: %s desde %d — %s", cadena, nodo.get("name"), desde, exc)
                fallas.append((fq, desde, nodo.get("name")))
        return fallas

    publica = _leer_publica(cadena, lambda: pagina(None, 0)[0])
    salida.total_reportado = publica
    deptos = pedir(f"{base}/api/catalog_system/pub/category/tree/3").json() or []
    if limite_paginas:
        deptos = deptos[:limite_paginas]
    log.info("%s: %s productos publicados, %d departamentos", cadena,
             "?" if publica is None else f"{publica:,}", len(deptos))
    paginas_fallidas: list[tuple] = []
    deptos_fallidos: list[dict] = []
    for d in deptos:
        try:
            paginas_fallidas += departamento(f"/{d['id']}/", d)
        except Exception as exc:
            log.warning("%s: el departamento %s no contestó — %s", cadena, d.get("name"), exc)
            deptos_fallidos.append(d)
    # Una vuelta más por lo que falló, después de una pausa.
    if paginas_fallidas or deptos_fallidos:
        time.sleep(20)
        for d in deptos_fallidos:
            try:
                paginas_fallidas += departamento(f"/{d['id']}/", d)
            except Exception as exc:
                log.warning("%s: el departamento %s no salió ni reintentando — %s", cadena, d.get("name"), exc)
                salida.fallido(f"departamento {d.get('name')}")
        for fq, desde, nombre in paginas_fallidas:
            try:
                escribir(pagina(fq, desde)[1])
            except Exception as exc:
                log.warning("%s: %s desde %d no salió ni reintentando — %s", cadena, nombre, desde, exc)
                salida.fallido(f"{nombre}, desde el {desde}")
    log.info("%s: %s productos vistos, %s con precio, %s filas", cadena, f"{len(vistos):,}",
             f"{len(con_precio):,}", f"{salida.n:,}")
    if publica and not limite_paginas and len(vistos) < publica * _UMBRAL:
        log.warning("%s: bajó %s de %s publicados", cadena, f"{len(vistos):,}", f"{publica:,}")
    salida.medir(publica, len(vistos), len(con_precio), "productos",
                 "cabecera resources del catálogo (sin filtro)")


# ── Fenicio (San Roque, El Clon, Divino) ──────────────────────────────────
# El listado del catálogo (/catalogo?js=1&pag=N, lo que pide el botón «Ver
# más»): 12 productos por página (Divino, 16) con el precio que se ve, el
# tachado y, en sus datos, el código, la categoría, la marca y la moneda
# (live_search.fenicio_listado). El total sale de data-totAbs de la primera.
# Una página por pedido, de a dos a la vez: El Clon (~11.900, ~1.000 páginas)
# contesta en ~1 s por página pero su sitemap tardó más de 40 s el 07/12/2026.
# El sitemap no hace falta: el listado dice cuántos tiene y trae los precios;
# producto por producto serían 12 veces más pedidos.

_FENICIO_HILOS = 2
_FENICIO_PAUSA = 0.2


def bajar_fenicio(salida: Salida, cadena: str, base: str, limite_paginas: int | None = None) -> None:
    """El catálogo entero del listado de una tienda Fenicio. Si una vuelta
    termina con menos de los que dice publicar (el orden «recomendados» puede
    moverse entre una página y otra), se repasa hasta que una vuelta no traiga
    nada nuevo, como el barrido de Magento (tres vueltas como mucho)."""
    # El sitio cierra la conexión en cada página: con el contexto TLS compartido, los certificados no
    # se cargan de nuevo cada vez (AdaptadorTLS).
    sesion = sesion_nueva()
    sesion.headers.update(ls._UA_HEADERS)
    vistos: set[str] = set()
    con_precio: set[str] = set()
    lock = Lock()

    def pedir(numero: int):
        r = None
        for intento in (1, 2, 3):
            try:
                r = sesion.get(f"{base}/catalogo", params={"js": 1, "pag": numero}, timeout=60)
                if r.status_code == 200:
                    return ls.fenicio_listado(r.text, cadena)
                if r.status_code == 429:
                    time.sleep(min(_segundos(r.headers.get("Retry-After")), _ESPERA_429_TOPE))
                    continue
            except requests.RequestException as exc:
                log.warning("%s: página %d, intento %d/3 — %s", cadena, numero, intento, exc)
            time.sleep(3 * intento)
        raise RuntimeError(f"{cadena}: la página {numero} no contestó"
                           + (f" (HTTP {r.status_code})" if r is not None else ""))

    def escribir(productos: list[dict]) -> int:
        nuevos = 0
        with lock:
            for p in productos:
                if p["sku"] in vistos:
                    continue
                vistos.add(p["sku"])
                nuevos += 1
                if p["precio"] is None:
                    continue
                con_precio.add(p["sku"])
                salida.fila(cadena=cadena, sku=p["sku"], barcode=None, nombre=p["nombre"], marca=p["marca"],
                            categoria=p["categoria"], precio=p["precio"], precio_lista=p["precio_lista"],
                            moneda=p["moneda"], url=p["url"], disponible=p.get("disponible"),
                            disponible_detalle=p.get("disponible_detalle"))
        return nuevos

    def una(numero: int):
        try:
            _, _, productos = pedir(numero)
        except Exception as exc:
            log.warning("%s: %s", cadena, exc)
            return numero, None
        time.sleep(_FENICIO_PAUSA)
        return numero, escribir(productos)

    en_pagina, publica, primeros = pedir(1)
    if not en_pagina or publica is None:
        raise RuntimeError(f"{cadena}: el listado no dice cuántos productos tiene (¿cambió la página?)")
    salida.total_reportado = publica
    paginas = max(1, math.ceil(publica / en_pagina))
    if limite_paginas:
        paginas = min(paginas, limite_paginas)
    log.info("%s: %s productos publicados, %d páginas de %d", cadena, f"{publica:,}", paginas, en_pagina)
    escribir(primeros)

    sin_respuesta: set[int] | None = None
    for vuelta in (1, 2, 3):
        nuevos, fallaron = 0, set()
        with ThreadPoolExecutor(max_workers=_FENICIO_HILOS) as ex:
            for numero, n in ex.map(una, range(2, paginas + 1)):
                if n is None:
                    fallaron.add(numero)
                else:
                    nuevos += n
                if numero % 100 == 0:
                    log.info("%s: página %d/%d, %s productos", cadena, numero, paginas, f"{len(vistos):,}")
        if fallaron:  # una vez más cada una, después de una pausa: suele ser el sitio lento
            time.sleep(20)
            for numero in sorted(fallaron):
                _, n = una(numero)
                if n is not None:
                    fallaron.discard(numero)
                    nuevos += n
        sin_respuesta = fallaron if sin_respuesta is None else sin_respuesta & fallaron
        log.info("%s: vuelta %d, %s productos distintos de %s", cadena, vuelta, f"{len(vistos):,}", f"{publica:,}")
        # Otra vuelta solo si quedó debajo del umbral del veredicto: el
        # 07/12/2026 una vuelta de San Roque dio 7.678 de 7.681 (el orden se
        # corrió un poco) y repetirla son 12 minutos más por 3 productos.
        if limite_paginas or len(vistos) >= publica * _UMBRAL or not nuevos:
            break
    for numero in sorted(sin_respuesta or ()):
        salida.fallido(f"página {numero}")
    salida.fin = "limite" if limite_paginas else "natural"
    if not limite_paginas and len(vistos) < publica * _UMBRAL:
        log.warning("%s: bajó %s de %s publicados", cadena, f"{len(vistos):,}", f"{publica:,}")
    salida.medir(publica, len(vistos), len(con_precio), "productos", "data-totAbs del listado (página 1)")


# ── Fama y Estación Hogar (las páginas de producto de su sitemap) ─────────
# Su buscador (/productos/scripts/buscador_dinamico_productos.php) exige una
# palabra y trae de a 26: no sirve para listar el catálogo. Su /sitemap.xml
# lista todas las páginas de producto (/catalogo/…): 3.035 de Fama y 4.749 de
# Estación Hogar el 09/12/2026. Se leen una por una, ocho a la vez, con
# live_search.producto_php: el número que usa la plataforma (el «id» del
# buscador), el nombre, la marca, las migas, el precio, el tachado y la moneda.
# Desde una PC, el 09/12/2026: Fama en 291 s y Estación Hogar en 328 s, ~1,5 ms
# de procesador por página. Cada hilo lee su página y se queda solo con el
# producto: con el HTML entero (~170 KB) esperando su turno, una página lenta
# juntaba cientos en memoria, y en el servidor había 512 MB compartidos con la API
# (2 GB desde el 14/12/2026).
#
# Se mide en páginas: lo que el sitio publica son las páginas del sitemap que
# existen (las que contestan 404 o 410 ya no están, y van en extra.sin_pagina) y
# lo visto, las que se leyeron como un producto. Un producto puede estar en dos
# links (Estación Hogar tiene la olla Tramontina 62655/240 con «/» y con «-»):
# una fila por número de producto.

_SITEMAP_HILOS = 8
_SITEMAP_POR_LIMITE = 20  # con --limite-paginas N, solo las primeras N × 20 páginas (para probar)
_SITEMAP_INTENTOS = 3
_LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")


def paginas_del_sitemap(texto: str) -> list[str]:
    """Los links de producto (/catalogo/…) del sitemap, sin repetir y ordenados."""
    return sorted({html.unescape(u) for u in _LOC_RE.findall(texto or "") if "/catalogo/" in u})


def bajar_sitemap(salida: Salida, cadena: str, base: str, limite_paginas: int | None = None) -> None:
    """El catálogo entero de una tienda con el buscador PHP (Fama, Estación
    Hogar): todas las páginas de producto de su sitemap. Una página que no
    contesta se pide tres veces y, si no sale, otra vez al final después de una
    pausa; la que no sale ni así queda como pedido fallido."""
    def pedir(url: str):
        """(«ok», texto), («no_esta», None) con 404 o 410, o («error», motivo)."""
        motivo = ""
        for intento in range(1, _SITEMAP_INTENTOS + 1):
            try:
                r = requests.get(url, headers=ls._UA_HEADERS, timeout=40)
                if r.status_code == 200:
                    return "ok", r.text
                if r.status_code in (404, 410):
                    return "no_esta", None
                motivo = f"HTTP {r.status_code}"
                if r.status_code == 429:
                    time.sleep(min(_segundos(r.headers.get("Retry-After")), _ESPERA_429_TOPE))
                    continue
            except requests.RequestException as exc:
                motivo = str(exc)
            if intento < _SITEMAP_INTENTOS:
                time.sleep(2 * intento)
        return "error", motivo

    estado, texto = pedir(f"{base}/sitemap.xml")
    if estado != "ok":
        raise RuntimeError(f"{cadena}: el sitemap no contestó ({texto or estado})")
    urls = paginas_del_sitemap(texto)
    if not urls:
        raise RuntimeError(f"{cadena}: el sitemap no trae páginas de producto (/catalogo/): ¿cambió?")
    if limite_paginas:
        urls = urls[:limite_paginas * _SITEMAP_POR_LIMITE]
    log.info("%s: %s páginas de producto en el sitemap", cadena, f"{len(urls):,}")

    escritos: set[str] = set()  # números de producto ya escritos: una fila por producto
    vistas = con_precio = 0     # páginas leídas como un producto, y las que tienen precio
    sin_pagina: list[str] = []  # 404 o 410: ya no están
    no_es_producto: list[str] = []

    def leer(url: str, estado: str, p) -> bool:
        """Anota una página ya leída (`p`, el producto o None); False si hay que volver a pedirla."""
        nonlocal vistas, con_precio
        if estado == "no_esta":
            sin_pagina.append(url)
            return True
        if estado != "ok":
            return False
        if p is None:
            no_es_producto.append(url)
            return True
        vistas += 1
        if p["precio"] is None:
            return True
        con_precio += 1
        if p["sku"] in escritos:
            return True
        escritos.add(p["sku"])
        salida.fila(cadena=cadena, sku=p["sku"], barcode=None, nombre=p["nombre"], marca=p["marca"],
                    categoria=p["categoria"], precio=p["precio"], precio_lista=p["precio_lista"],
                    moneda=p["moneda"], url=url, disponible=p.get("disponible"),
                    disponible_detalle=p.get("disponible_detalle"))
        return True

    def una(url: str):
        """(url, estado, el producto leído o el motivo del error). La página se lee en el hilo: lo que
        espera su turno es el producto, no los ~170 KB de HTML."""
        estado, texto = pedir(url)
        return url, estado, (ls.producto_php(texto) if estado == "ok" else texto)

    fallaron: list[tuple[str, str]] = []
    with ThreadPoolExecutor(max_workers=_SITEMAP_HILOS) as ex:
        for i, (url, estado, dato) in enumerate(ex.map(una, urls), 1):
            if not leer(url, estado, dato):
                fallaron.append((url, dato))
            if i % 500 == 0:
                log.info("%s: %s de %s páginas, %s productos", cadena, f"{i:,}", f"{len(urls):,}",
                         f"{len(escritos):,}")
    # Una vuelta más por lo que falló, después de una pausa: suele ser el sitio lento.
    if fallaron:
        log.info("%s: reintento %d páginas que no contestaron", cadena, len(fallaron))
        time.sleep(20)
        otra_vez, fallaron = fallaron, []
        for url, _ in otra_vez:
            url, estado, dato = una(url)
            if not leer(url, estado, dato):
                fallaron.append((url, dato))
    for url, motivo in fallaron:
        salida.fallido(f"página {url.split('/catalogo/', 1)[-1].strip('/')} ({motivo or 'no contestó'})")
    if fallaron:
        log.warning("%s: %d páginas no salieron ni reintentando", cadena, len(fallaron))
    if no_es_producto:
        log.warning("%s: %d páginas del sitemap no se leen como un producto (¿cambió la página?), por ejemplo %s",
                    cadena, len(no_es_producto), no_es_producto[0])
    publica = len(urls) - len(sin_pagina)
    salida.fin = "limite" if limite_paginas else "natural"
    salida.extra = {"paginas_sitemap": len(urls), "sin_pagina": len(sin_pagina),
                    "no_es_producto": len(no_es_producto), "productos": len(escritos)}
    log.info("%s: %s productos distintos con precio; %s páginas leídas (%s con precio) de %s que existen "
             "(%s ya no están)", cadena, f"{len(escritos):,}", f"{vistas:,}", f"{con_precio:,}", f"{publica:,}",
             f"{len(sin_pagina):,}")
    if not limite_paginas and vistas < publica * _UMBRAL:
        log.warning("%s: leyó %s de %s páginas de producto", cadena, f"{vistas:,}", f"{publica:,}")
    salida.medir(publica, vistas, con_precio, "páginas de producto",
                 "las páginas /catalogo/ de su sitemap.xml que existen")


# ── Super en Casa (Scanntech: cada local es una sucursal) ─────────────────
# Todos los locales habilitados y abiertos (live_search.local_abierto: el cerrado por la noche o
# por hoy, sí; el cerrado hasta nuevo aviso, no), cada uno entero, de a 200 artículos por página
# (lo más que contesta la API), con la búsqueda de la app sin palabras y ordenada por nombre
# (live_search.articulos_de_local: sin orden, Super Liro 1 perdía 55 de 9.735 entre páginas). De a
# _SUPERENCASA_HILOS locales a la vez y con una pausa entre página y página: es un servidor de los
# supermercados, no de una tienda grande. Medido el 09/12/2026 desde una PC: Super Liro 1 y Granja
# La Veneciana, 13.471 artículos en 68 páginas, 54 s. Los 59 locales habilitados son ~218.000
# artículos (~1.100 páginas): ~15 minutos de a dos. Si la búsqueda de la app no contesta (Elastic
# caído), cada página sale del listado de antes, que tarda ~13 s: la corrida llega hasta donde le
# dé el tope, y el veredicto dice qué locales quedaron cortos.
#
# Por local queda en resumen.json cuántos artículos dice tener (totalElements), cuántos se vieron
# y cuántos con precio (sin los que se llaman «INACTIVO»: se ven pero no son fila), y las páginas
# que no salieron ni reintentando. Si una vuelta queda debajo del umbral (el orden cambió entre
# una página y otra), se repasa ese local hasta que una vuelta no traiga nada nuevo.

_SUPERENCASA_HILOS = 2
_SUPERENCASA_PAUSA = 0.3


def bajar_superencasa(salida: Salida, limite_paginas: int | None = None) -> None:
    sesion = sesion_nueva()
    sesion.headers.update(ls._UA_HEADERS)
    locales = []
    for intento in (1, 2, 3):
        try:
            r = sesion.get(f"{ls.SUPERENCASA_API}locales/entrega-local", params={"pais": ls.SUPERENCASA_PAIS},
                           timeout=60)
            r.raise_for_status()
            locales = ls.locales_superencasa(r.json())
            break
        except Exception as exc:
            log.warning("Super en Casa: la lista de locales, intento %d/3 — %s", intento, exc)
            if intento == 3:
                raise
            time.sleep(10 * intento)
    if not locales:
        raise RuntimeError("Super en Casa: la lista de locales vino vacía (¿cambió la API?)")
    abiertos = [l for l in locales if ls.local_abierto(l)]
    salida.extra = {
        "locales": len(locales), "abiertos": len(abiertos),
        "sin_habilitar": sorted(l["nombre"] for l in locales if not l["habilitado"]),
        "cerrados": sorted(l["nombre"] for l in locales if l["habilitado"] and not ls.local_abierto(l)),
    }
    log.info("Super en Casa: %d locales, %d habilitados y abiertos", len(locales), len(abiertos))
    lock = Lock()
    totales: dict[str, int] = {}
    vistos_por_local: dict[str, int] = {}
    con_precio_por_local: dict[str, int] = {}

    def pedir(local: dict, numero: int):
        """Una página, con tres intentos; None si no salió."""
        for intento in (1, 2, 3):
            try:
                return ls.articulos_de_local(local, numero, ls.SUPERENCASA_POR_PAGINA, sesion=sesion, timeout=60,
                                             orden="NOMBRE")
            except Exception as exc:
                log.warning("Super en Casa %s: página %d, intento %d/3 — %s", local["nombre"], numero, intento, exc)
                if intento < 3:
                    time.sleep(3 * intento)
        return None

    def un_local(local: dict) -> None:
        vistos: set[str] = set()      # artCodigo vistos, con o sin precio
        con_precio: set[str] = set()  # los que son fila
        fallidas: set[int] = set()

        def escribir(articulos: list[dict]) -> int:
            nuevos = 0
            for art in articulos:
                codigo = str(art.get("artCodigo") or "").strip()
                if not codigo or codigo in vistos:
                    continue
                vistos.add(codigo)
                nuevos += 1
                rec = ls.registro_superencasa(art, local)
                if rec is None:
                    continue
                con_precio.add(codigo)
                salida.fila(**_fila(rec))
            return nuevos

        primera = pedir(local, 0)
        if primera is None:
            salida.sucursal(local["nombre"], fallidos=["página 0 (no contestó: el local entero)"])
            return
        articulos, total = primera
        total = _entero(total)
        escribir(articulos)
        paginas = max(1, math.ceil((total or 0) / ls.SUPERENCASA_POR_PAGINA))
        if limite_paginas:
            paginas = min(paginas, limite_paginas)
        for vuelta in (1, 2, 3):
            nuevos = 0
            for numero in range(1 if vuelta == 1 else 0, paginas):
                time.sleep(_SUPERENCASA_PAUSA)
                pagina = pedir(local, numero)
                if pagina is None:
                    fallidas.add(numero)
                    continue
                fallidas.discard(numero)
                nuevos += escribir(pagina[0])
            # Otra vuelta solo si quedó debajo del umbral y la anterior trajo algo nuevo (como Fenicio).
            if limite_paginas or total is None or len(vistos) >= total * _UMBRAL or not nuevos:
                break
            log.info("Super en Casa %s: vuelta %d con %d de %d, repaso", local["nombre"], vuelta, len(vistos), total)
        salida.sucursal(local["nombre"], publica=total, vistos=len(vistos), con_precio=len(con_precio),
                        filas=len(con_precio), fallidos=[f"página {n}" for n in sorted(fallidas)])
        with lock:
            totales[local["id"]] = total or 0
            vistos_por_local[local["id"]] = len(vistos)
            con_precio_por_local[local["id"]] = len(con_precio)
        log.info("Super en Casa: %s — %d artículos vistos, %d con precio (dice %s)", local["nombre"], len(vistos),
                 len(con_precio), "?" if total is None else total)
        if total and not limite_paginas and len(vistos) < total * _UMBRAL:
            log.warning("Super en Casa %s: bajó %d de %d artículos", local["nombre"], len(vistos), total)

    with ThreadPoolExecutor(max_workers=_SUPERENCASA_HILOS) as ex:
        list(ex.map(un_local, abiertos))
    # A nivel cadena, la suma de los locales (cada local tiene sus artículos; el mismo producto
    # en dos locales son dos filas, como en Ta-Ta).
    salida.medir(sum(totales.values()) if totales else None, sum(vistos_por_local.values()),
                 sum(con_precio_por_local.values()), "productos",
                 "totalElements de la búsqueda sin palabras de cada local (la suma de los locales)",
                 esperadas=[l["nombre"] for l in abiertos])


# ── Sodimac (la API de búsqueda de su página, por departamento) ───────────
# Los departamentos son los del menú de la página (el __NEXT_DATA__ de la portada:
# categoriesMenu.rootCategories, 9 el 09/12/2026, ~19.000 productos sumados). Cada uno se baja
# entero de a 40 (lo único que contesta), ordenado por nombre: el orden por defecto
# («recomendados») cambia entre una página y otra (Electrohogar y Climatización, 1.150 productos:
# 833 distintos en 1.150 filas), por nombre salieron 1.148 y por precio 1.131. Si un
# departamento queda debajo del umbral, se repasa ordenado por precio y después por marca,
# hasta que una vuelta no traiga nada nuevo (como El Dorado). Un producto puede estar en dos
# departamentos: una fila por SKU. Se mide por departamento (lo que dice cada uno, contra los
# distintos que se vieron en él), y la cadena es la suma.

_SODIMAC_HILOS = 2
_SODIMAC_PAUSA = 0.3
_SODIMAC_ORDENES = ("variant.name,asc", "derived.price.event.search.7021,asc", "product.brandName,asc")
# Los del 09/12/2026, por si la portada no los trae (se usan con un aviso en el log).
_SODIMAC_DEPARTAMENTOS = [
    ("cat2170008", "Construcción y Ferretería"), ("cat1160003", "Pisos, Pinturas y Aberturas"),
    ("cat20862", "Herramientas y maquinarias"), ("cat2170005", "Baño, Cocina y Limpieza"),
    ("cat1140017", "Electrohogar y Climatización"), ("cat2170009", "Muebles y Organización"),
    ("cat1140016", "Decoración, Bazar e Iluminación"), ("cat2170003", "Aire Libre, Jardin y Mascotas"),
    ("cat30018", "Automóvil"),
]
_NEXT_DATA_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def departamentos_sodimac(pagina: str) -> list[tuple[str, str]]:
    """(id, nombre) de los departamentos del menú de la portada de Sodimac, o [] si no están."""
    m = _NEXT_DATA_RE.search(pagina or "")
    if not m:
        return []
    try:
        datos = json.loads(m.group(1))
        raices = datos["props"]["pageProps"]["serverData"]["categoriesMenu"]["state"]["rootCategories"]
    except (ValueError, KeyError, TypeError):
        return []
    salida = []
    for r in raices or []:
        cid = str((r or {}).get("link") or "").strip().strip("/").rsplit("/", 1)[-1]
        if re.fullmatch(r"cat\d+", cid) and cid not in {c for c, _ in salida}:
            salida.append((cid, html.unescape(str(r.get("label") or cid)).strip()))
    return salida


def bajar_sodimac(salida: Salida, limite_paginas: int | None = None) -> None:
    sesion = sesion_nueva()
    sesion.headers.update(ls._UA_HEADERS)
    try:
        r = sesion.get(f"{ls.SODIMAC_BASE}/sodimac-uy", timeout=60)
        r.raise_for_status()
        deptos = departamentos_sodimac(r.text)
    except Exception as exc:
        log.warning("Sodimac: no se pudo leer la portada (%s)", exc)
        deptos = []
    if not deptos:
        log.warning("Sodimac: la portada no trae los departamentos, uso los guardados")
        deptos = list(_SODIMAC_DEPARTAMENTOS)
    if limite_paginas:
        deptos = deptos[:limite_paginas]
    log.info("Sodimac: %d departamentos", len(deptos))
    lock = Lock()
    escritos: set[str] = set()   # SKU ya escritos: una fila por SKU aunque esté en dos departamentos
    medidas: dict[str, tuple] = {}

    def pedir(cid: str, nombre: str, numero: int, orden: str):
        """Una página de un departamento, con tres intentos; None si no salió."""
        for intento in (1, 2, 3):
            try:
                datos = sesion.get(f"{ls.SODIMAC_API}/category/products", timeout=60, params={
                    "categoryId": cid, "categoryName": nombre, "currentpage": numero, "sortBy": orden}).json()
                data = datos.get("data")
                if data is None:
                    raise ValueError(f"sin «data»: {str(datos.get('errors'))[:100]}")
                return data
            except Exception as exc:
                log.warning("Sodimac %s: página %d, intento %d/3 — %s", nombre, numero, intento, exc)
                if intento < 3:
                    time.sleep(3 * intento)
        return None

    def un_departamento(par: tuple[str, str]) -> None:
        cid, nombre = par
        vistos: set[str] = set()
        con_precio: set[str] = set()
        total: int | None = None
        paginas: int | None = None

        def escribir(resultados: list[dict]) -> int:
            nuevos = 0
            for raw in resultados:
                sku = str(raw.get("skuId") or raw.get("productId") or "").strip()
                if not sku or sku in vistos:
                    continue
                vistos.add(sku)
                nuevos += 1
                rec = ls.registro_sodimac(raw, categoria=nombre)
                if rec is None:
                    continue
                con_precio.add(sku)
                with lock:
                    if sku in escritos:
                        continue
                    escritos.add(sku)
                salida.fila(**_fila(rec))
            return nuevos

        fallaron: set[int] = set()
        orden = _SODIMAC_ORDENES[0]
        for orden in _SODIMAC_ORDENES:
            nuevos, fallaron, numero = 0, set(), 1
            while paginas is None or numero <= paginas:
                if numero > 1:
                    time.sleep(_SODIMAC_PAUSA)
                data = pedir(cid, nombre, numero, orden)
                if data is None:
                    fallaron.add(numero)
                    if paginas is None:  # la primera no salió: no se sabe cuántas hay
                        break
                    numero += 1
                    continue
                if paginas is None:
                    total = _entero((data.get("pagination") or {}).get("count"))
                    paginas = max(1, math.ceil((total or 0) / ls.SODIMAC_POR_PAGINA))
                    if limite_paginas:
                        paginas = min(paginas, limite_paginas)
                resultados = data.get("results") or []
                if not resultados:
                    break
                nuevos += escribir(resultados)
                numero += 1
            if fallaron and paginas is not None:  # una vez más cada una, después de una pausa
                time.sleep(20)
                for n in sorted(fallaron):
                    data = pedir(cid, nombre, n, orden)
                    if data is not None:
                        fallaron.discard(n)
                        nuevos += escribir(data.get("results") or [])
            if limite_paginas or total is None or len(vistos) >= total * _UMBRAL or not nuevos:
                break
            log.info("Sodimac %s: %d de %d con el orden %s, repaso con otro", nombre, len(vistos), total, orden)
        # Las páginas que no salieron en la última vuelta (en una anterior pudieron faltar
        # productos que otra vuelta encontró).
        for n in sorted(fallaron):
            salida.fallido(f"página {n} de {nombre} (orden {orden.split(',')[0]})")
        with lock:
            medidas[cid] = (total, len(vistos), len(con_precio))
        log.info("Sodimac: %s — %d productos distintos de %s", nombre, len(vistos), "?" if total is None else total)
        if total and not limite_paginas and len(vistos) < total * _UMBRAL:
            log.warning("Sodimac %s: bajó %d de %d productos", nombre, len(vistos), total)

    with ThreadPoolExecutor(max_workers=_SODIMAC_HILOS) as ex:
        list(ex.map(un_departamento, deptos))
    medidos = [m for m in medidas.values() if m[0] is not None]
    for cid, nombre in deptos:
        if medidas.get(cid, (None,))[0] is None:
            salida.fallido(f"departamento {nombre} (no se pudo leer cuántos tiene)")
    salida.medir(sum(m[0] for m in medidos) if medidos else None, sum(m[1] for m in medidas.values()),
                 sum(m[2] for m in medidas.values()), "productos",
                 "lo que dice cada departamento del menú (pagination.count), sumado: un producto en dos "
                 "departamentos cuenta en los dos")
    salida.fin = "limite" if limite_paginas else "natural"
    salida.extra = {"departamentos": len(deptos), "productos": len(escritos)}


# ── Orquestador ───────────────────────────────────────────────────────────

def _actualizar_resumen(carpeta: Path, cadena: str, salida: Salida, estado: str = "terminó",
                        error: str | None = None, segundos: float | None = None,
                        limitada: bool = False) -> None:
    """resumen.json: por cadena, lo que se midió y cómo terminó. Se escribe
    SIEMPRE, también si la cadena se cortó: antes solo si terminaba bien, y una
    cadena que fallaba no dejaba rastro. Lo usan la hoja Cobertura del Excel, el
    liviano y el veredicto de cada lunes (veredicto_scrapeo.py)."""
    ruta = carpeta / "resumen.json"
    datos: dict = {}
    if ruta.exists():
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            datos = {}
    datos[cadena] = {
        "filas": salida.n,
        "total_reportado": salida.total_reportado,
        "bajado": datetime.now().isoformat(timespec="seconds"),
        "estado": estado,
        "error": error[:300] if error else None,
        "segundos": round(segundos) if segundos is not None else None,
        "limitada": limitada,
        "cobertura": salida.cobertura,
        "sucursales": salida.sucursales,
        "fallidos": salida.fallidos,
        "fallidos_total": salida.fallidos_total,
        "fin": salida.fin,
        "extra": salida.extra,
    }
    if salida.historia is not None:  # LOi, Sodimac y Super en Casa: desde cuándo hay historia y si se guardó
        datos[cadena]["historia_precios"] = {**salida.historia.resumen(), "guardada": salida.historia_guardada}
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")


def cadenas_disponibles(cache: Path, limite: int | None, sucursales_gdu: set[str] | None = None) -> dict:
    return {
        "GDU":       lambda s: bajar_gdu(s, cache, limite, sucursales_gdu),
        "Ta-Ta":     lambda s: bajar_tata(s, limite),
        "ElDorado":  lambda s: bajar_eldorado(s, limite),
        "LOi":       lambda s: bajar_loi(s),
        "FarmaShop": lambda s: bajar_magento(s, "FarmaShop", ls._FARMASHOP_BASE, limite),
        "Pigalle":   lambda s: bajar_magento(s, "Pigalle", ls._PIGALLE_BASE, limite),
        "Electrohogar": lambda s: bajar_woocommerce(s, "Electrohogar", "https://electrohogar.uy", limite),
        "CoverCompany": lambda s: bajar_shopify(s, "CoverCompany", "https://covercompany.com.uy", limite),
        "Farmacity": lambda s: bajar_vtex(s, "Farmacity", ls.FARMACITY_BASE, ls.registros_farmacity, limite),
        "SanRoque":  lambda s: bajar_fenicio(s, "SanRoque", ls.SANROQUE_BASE, limite),
        "ElClon":    lambda s: bajar_fenicio(s, "ElClon", ls.ELCLON_BASE, limite),
        "Mosca":     lambda s: bajar_magento(s, "Mosca", ls._MOSCA_BASE, limite),
        "Divino":    lambda s: bajar_fenicio(s, "Divino", ls.DIVINO_BASE, limite),
        # Las del 09/12/2026, en el orden de los lunes (veredicto_scrapeo.CADENAS). La
        # clave (el archivo, --cadenas, resumen.json) va sin espacios ni tildes; las
        # filas, con el nombre de Buscar precios.
        "Botiga":    lambda s: bajar_magento(s, "Botiga", ls._BOTIGA_BASE, limite),
        "DIMM":      lambda s: bajar_fenicio(s, "DIMM", ls.FENICIO["DIMM"], limite),
        "Stienda":   lambda s: bajar_fenicio(s, "Stienda", ls.FENICIO["Stienda"], limite),
        "ZonaTecno": lambda s: bajar_fenicio(s, "Zona Tecno", ls.FENICIO["Zona Tecno"], limite),
        "AMV":       lambda s: bajar_fenicio(s, "AMV", ls.FENICIO["AMV"], limite),
        "Fama":      lambda s: bajar_sitemap(s, "Fama", ls.FAMA_BASE, limite),
        "EstacionHogar": lambda s: bajar_sitemap(s, "Estación Hogar", ls.ESTACIONHOGAR_BASE, limite),
        # Las dos del pedido de Ivan del 09/12/2026 (filas «Super en Casa» y «Sodimac»).
        "SuperEnCasa": lambda s: bajar_superencasa(s, limite),
        "Sodimac":   lambda s: bajar_sodimac(s, limite),
    }


class _SinCookies(http.cookiejar.DefaultCookiePolicy):
    def set_ok(self, cookie, request):
        return False


_CANDADO_TLS = Lock()
_CONTEXTO_TLS: list = []


def contexto_tls():
    """Un solo contexto TLS para todo el scrapeo, con los certificados de requests (certifi) cargados una
    vez. Cargarlos cuesta ~0,4 s de procesador en una PC (OpenSSL 3, medido el 08/12/2026), y requests
    los volvía a cargar en cada conexión nueva."""
    with _CANDADO_TLS:
        if not _CONTEXTO_TLS:
            from urllib3.util.ssl_ import create_urllib3_context  # noqa: PLC0415

            contexto = create_urllib3_context()  # el mismo que arma urllib3 en cada conexión
            contexto.load_verify_locations(requests.certs.where())
            _CONTEXTO_TLS.append(contexto)
        return _CONTEXTO_TLS[0]


class AdaptadorTLS(requests.adapters.HTTPAdapter):
    """Las conexiones nuevas usan el contexto TLS compartido (contexto_tls()) en vez de cargar los
    certificados cada vez. San Roque, El Clon y Divino cierran la conexión en cada página: eran ~640,
    ~1.000 y ~370 cargas, y San Roque sola gastaba ~600 s de procesador en eso en una PC.

    Verifica lo mismo que antes: los mismos certificados, y la misma comprobación del nombre del sitio.
    Un pedido sin verify=True (ninguno del scrapeo) o por un proxy va como siempre, sin el compartido."""

    def __init__(self, *args, **kwargs):
        self._comun = requests.adapters.HTTPAdapter()
        super().__init__(*args, **kwargs)

    def init_poolmanager(self, *args, **kwargs):
        kwargs.setdefault("ssl_context", contexto_tls())
        super().init_poolmanager(*args, **kwargs)

    def send(self, request, **kwargs):
        if kwargs.get("verify", True) is not True:
            return self._comun.send(request, **kwargs)  # el compartido no se toca nunca
        return super().send(request, **kwargs)

    def cert_verify(self, conn, url, verify, cert):
        super().cert_verify(conn, url, verify, cert)
        if verify is True and (getattr(conn, "conn_kw", None) or {}).get("ssl_context") is contexto_tls():
            conn.ca_certs = None  # ya están en el contexto compartido: que no se vuelvan a cargar

    def close(self):
        self._comun.close()
        super().close()


def con_tls(sesion):
    """La sesión, con el contexto TLS compartido (AdaptadorTLS), si es una sesión de requests."""
    if isinstance(sesion, requests.sessions.Session):
        sesion.mount("https://", AdaptadorTLS())
    return sesion


def sesion_nueva() -> requests.Session:
    """Una sesión con el contexto TLS compartido (AdaptadorTLS)."""
    return con_tls(requests.Session())


@contextlib.contextmanager
def conexiones_reusadas():
    """Que requests.get/post (los de acá y los de app/services/scraper) reusen la conexión de cada hilo.

    Sin sesión, cada pedido abría una conexión nueva y armaba su contexto TLS, cargando todos los
    certificados: medido el 08/12/2026, ~0,4 s de procesador por pedido en una PC, y Pigalle sola
    gastaba ~225 s de procesador en eso. En el servidor de la plataforma (0,1 CPU) eran más de media
    hora. Cada hilo tiene su sesión (requests no garantiza una sesión compartida entre hilos), con el
    contexto TLS compartido (sesion_nueva), y no guarda cookies: cada pedido va como iba antes, sin
    nada de los anteriores, solo que por la misma conexión."""
    local, sesiones, candado = threading.local(), [], Lock()

    def pedir(method, url, **kwargs):
        sesion = getattr(local, "sesion", None)
        if sesion is None:
            sesion = local.sesion = sesion_nueva()
            sesion.cookies.set_policy(_SinCookies())
            with candado:
                sesiones.append(sesion)
        return sesion.request(method=method, url=url, **kwargs)
    antes = requests.api.request
    requests.api.request = pedir  # requests.get, .post, … lo buscan acá en cada llamada
    # Ta-Ta tiene su propia sesión (de 20 conexiones): también con los certificados una vez.
    adaptador_tata = tata._SESSION.get_adapter("https://")
    tata._SESSION.mount("https://", AdaptadorTLS(pool_connections=20, pool_maxsize=20))
    try:
        yield
    finally:
        requests.api.request = antes
        tata._SESSION.mount("https://", adaptador_tata)
        for sesion in sesiones:
            sesion.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Scrapeo total del catálogo de la competencia")
    ap.add_argument("--dir", default=str(Path.home() / "scrapeo_total"))
    ap.add_argument("--cadenas", nargs="*", help="por defecto, todas")
    ap.add_argument("--limite-paginas", type=int, help="para probar rápido")
    ap.add_argument("--solo-excel", action="store_true", help="no baja nada: rearma el Excel con lo ya bajado")
    ap.add_argument("--excel", default=None, help="ruta del .xlsx de salida")
    ap.add_argument("--sin-excel", action="store_true",
                    help="solo baja: el Excel se arma aparte (precios_de_la_semana.sh, cadena por cadena)")
    ap.add_argument("--sucursales-gdu", nargs="*", default=None,
                    help="de GDU, solo las filas de estas sucursales (por defecto, todas: el scrapeo total de "
                         "los lunes); «adjunto» para las del adjunto del mail "
                         "(veredicto_scrapeo.SUCURSALES_GDU_DEL_ADJUNTO)")
    ap.add_argument("--historia", default="auto",
                    help="dónde va la historia de precios de LOi, Sodimac y Super en Casa (historia_precios.py): "
                         "«auto» (el Drive si el proceso tiene su permiso en las variables de entorno, como el "
                         "servidor; si no, ningún lado), «drive» (también con el archivo de autorizar_drive.py: la "
                         "PC de la oficina), «no» o una carpeta. Con --limite-paginas se lee y no se guarda.")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    with conexiones_reusadas():
        return _correr(args)


def sucursales_gdu(pedidas: list[str] | None) -> set[str] | None:
    """Las sucursales de GDU que se guardan: todas (None) si no se pide nada o con «todas» (desde el
    29/12/2026, el lunes es el scrapeo total; del 14/12 al 28/12 eran solo las de Maldonado y los dos
    Géant), las del adjunto del mail con «adjunto», o las que se pidan por su número."""
    if pedidas is None or not pedidas or [p.lower() for p in pedidas] == ["todas"]:
        return None
    if [p.lower() for p in pedidas] == ["adjunto"]:
        from veredicto_scrapeo import SUCURSALES_GDU_DEL_ADJUNTO  # noqa: PLC0415  (vive al lado)

        return set(SUCURSALES_GDU_DEL_ADJUNTO)
    return {p.strip() for p in pedidas if p.strip()}


def _correr(args) -> int:
    carpeta = Path(args.dir)
    carpeta.mkdir(parents=True, exist_ok=True)
    cache = carpeta / "cache"
    disponibles = cadenas_disponibles(cache, args.limite_paginas, sucursales_gdu(args.sucursales_gdu))
    # Todas, también Botiga (09/12/2026): cada una se baja por su propio árbol de
    # categorías y ya no se cuenta nada dos veces (ver bajar_magento).
    elegidas = args.cadenas or list(disponibles)

    cortadas = 0
    if not args.solo_excel:
        for cadena in elegidas:
            if cadena not in disponibles:
                log.warning("cadena desconocida: %s", cadena)
                continue
            log.info("=== %s ===", cadena)
            t0 = time.time()
            historia = historia_precios.abrir(cadena, getattr(args, "historia", "auto"))
            salida = Salida(carpeta, cadena, historia=historia)
            exito, error = True, None
            try:
                disponibles[cadena](salida)
            except Exception as exc:
                exito, error = False, f"{type(exc).__name__}: {exc}"
                log.error("%s: se cortó — %s", cadena, exc, exc_info=True)
            finally:
                salida.cerrar(exito)
                # Solo una corrida que terminó bien y sin tope de páginas pone al día la historia.
                if historia is not None and exito and salida.n > 0 and not args.limite_paginas:
                    salida.historia_guardada = historia_precios.guardar(historia)
                _actualizar_resumen(carpeta, cadena, salida, "terminó" if exito else "error", error,
                                    time.time() - t0, bool(args.limite_paginas))
                if exito:
                    log.info("%s: %s filas en %.0f s -> %s", cadena, f"{salida.n:,}", time.time() - t0, salida.ruta.name)
            if not exito:
                cortadas += 1

    if not args.sin_excel:
        # Una fila por producto y sucursal: un Excel por cadena, en partes de menos
        # de 50 MB (scrapeo_por_sucursal.py). El liviano agrupado: scrapeo_liviano.py.
        from scrapeo_por_sucursal import armar  # noqa: E402  (vive al lado)
        destino = Path(args.excel) if args.excel else carpeta / "excel"
        armar(carpeta, destino)
    # Una cadena que se cortó no puede terminar con 0: precios_de_la_semana.sh lo
    # anota en cadenas.tsv y el veredicto lo dice.
    return 1 if cortadas else 0


if __name__ == "__main__":
    raise SystemExit(main())
