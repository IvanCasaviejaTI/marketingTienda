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
corta, queda la última buena, no un archivo vaciado a medias. Con cada cadena
terminada se actualiza además resumen.json (cuántos publica la cadena y
cuántos se bajaron), que es de donde el Excel saca la hoja Cobertura.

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
  FarmaShop                 catálogo completo, ~18.000, por categoría y cada
                            una en una sola consulta (02/12/2026: paginando
                            el catálogo se reordenaba y perdía productos)
  Pigalle                   catálogo completo, ~7.200, igual que FarmaShop
  BlackDog / Electrohogar / CoverCompany   catálogo completo, precio único
Botiga queda AFUERA por defecto: su Magento devuelve exactamente el mismo
catálogo que FarmaShop y sumarla contaría todo dos veces. DIMM, Stienda, Fama,
Zona Tecno, AMV y Estación Hogar no exponen forma de listar el catálogo (sus
buscadores exigen un término): la hoja "Cobertura" del Excel lo dice
explícitamente para que nadie lea el informe como si fuera todo el mercado.
"""
import argparse
import json
import logging
import os
import sys
import time
import urllib.parse
from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, as_completed, wait
from datetime import datetime
from pathlib import Path
from threading import Lock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests  # noqa: E402

from app.services.scraper import eldorado_rest as eldorado  # noqa: E402
from app.services.scraper import gdu_rest as gdu  # noqa: E402
from app.services.scraper import live_search as ls  # noqa: E402
from app.services.scraper import tata_graphql as tata  # noqa: E402

log = logging.getLogger("scrapeo")

COLUMNAS = [
    "cadena", "sucursal_id", "sucursal", "sku", "barcode", "nombre", "marca", "categoria",
    "precio", "precio_lista", "moneda", "url", "bajado",
]


# ── Escritura incremental ─────────────────────────────────────────────────

class Salida:
    """Un JSONL por cadena, escrito a medida que se baja.

    Escribe en un archivo temporal y recién al terminar BIEN reemplaza al
    definitivo: antes arrancaba vaciando el archivo, y si el reintento de una
    cadena fallaba a mitad de camino se perdía también lo de la semana
    anterior."""

    def __init__(self, carpeta: Path, cadena: str):
        self.ruta = carpeta / f"{cadena.replace('/', '_')}.jsonl"
        self._tmp = self.ruta.with_name(self.ruta.name + ".tmp")
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._f = self._tmp.open("w", encoding="utf-8")
        self._lock = Lock()
        self.n = 0
        # Lo completa cada bajada: cuántos productos DICE publicar la cadena.
        # Va a resumen.json, de donde el Excel arma la hoja Cobertura.
        self.total_reportado: int | None = None

    def fila(self, **kw) -> None:
        kw.setdefault("bajado", datetime.now().isoformat(timespec="seconds"))
        linea = json.dumps({c: kw.get(c) for c in COLUMNAS}, ensure_ascii=False)
        with self._lock:
            self._f.write(linea + "\n")
            self.n += 1
            if self.n % 5000 == 0:
                self._f.flush()
                log.info("  … %s filas", f"{self.n:,}")

    def cerrar(self, exito: bool = True) -> None:
        self._f.close()
        if exito and self.n > 0:
            os.replace(self._tmp, self.ruta)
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
    )


# ── GDU (Disco / Devoto / Géant) ──────────────────────────────────────────

def bajar_gdu(salida: Salida, cache: Path, limite_paginas: int | None = None) -> None:
    jwt = gdu._get_jwt(cache)
    session = gdu._build_session(jwt)
    try:
        # en vivo: para el informe conviene la lista del día, no la empaquetada
        branch_meta = {s["id"]: {"nombre": s["nombre"], "cadena": s["cadena"]}
                       for s in gdu.descargar_sucursales()}
    except Exception as exc:
        log.warning("GDU: no pude leer las sucursales en vivo (%s), uso la lista guardada", exc)
        branch_meta = gdu._load_branch_meta()
    porcadena = Counter(m["cadena"] for m in branch_meta.values())
    log.info("GDU: %d sucursales — %s", len(branch_meta), dict(porcadena))

    def pagina(p: int) -> dict:
        r = gdu._llamar(session, "GET", f"{gdu._BASE_PRODS}/api/accounts/{gdu._ACCOUNT}/products",
                        params={"Page": p, "ItemsPerPage": gdu._PAGE_SIZE, "IsActive": True})
        return r.json()

    primera = pagina(1)
    total_paginas = primera.get("totalPageCount", 1)
    if limite_paginas:
        total_paginas = min(total_paginas, limite_paginas)
    salida.total_reportado = primera.get("totalItemCount") or None
    log.info("GDU: %s productos en %d páginas", f"{primera.get('totalItemCount', 0):,}", total_paginas)

    cotizacion = gdu._get_cotizacion_compra(cache)
    vistos: set[str] = set()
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
            precios(ids[i:i + gdu._PRICE_BATCH], names, barcodes, cats, dolar)

    def precios(lote, names, barcodes, cats, dolar, reintento: bool = False) -> None:
        try:
            crudos = gdu._get_prices_batch(session, lote)
        except Exception as exc:
            log.warning("GDU: precios fallaron para %d ids — %s", len(lote), exc)
            if not reintento:
                lotes_fallidos.append((lote, names, barcodes, cats, dolar))
            return
        registros: list = []
        gdu._parse_prices(crudos, names, barcodes, cats, branch_meta, registros,
                          precio_dolar_ids=dolar, cotizacion_compra=cotizacion)
        for r in registros:  # una fila por producto Y sucursal
            salida.fila(**_fila(r))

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
        for lote, names, barcodes, cats, dolar in lotes_fallidos:
            precios(lote, names, barcodes, cats, dolar, reintento=True)
        if fallidas:
            log.warning("GDU: %d páginas no salieron ni reintentando: %s", len(fallidas), fallidas)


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
    02/12/2026: Salto 8.933 de 8.933, Montevideo 8.262 de 8.262."""
    arbol = tata.categorias()
    totales: list[int] = []
    lock = Lock()

    def pedir(cats: list[str], suc: dict, after: int, first: int) -> dict | None:
        url = tata._build_url(cats, first=first, after=str(after), region_id=suc["region_id"])
        data = tata._fetch(url, timeout=30)
        if data is None:
            return None
        return ((data.get("data") or {}).get("search") or {}).get("products") or {}

    def una_sucursal(suc: dict) -> None:
        vistos: set[str] = set()   # SKUs con precio, ya escritos
        todos: set[str] = set()    # también los sin precio: para la cobertura
        avisos: list[str] = []
        fallidos: list[dict] = []

        def bajar(nodo: dict) -> None:
            cats = nodo["slug"].split("/")
            primera = pedir(cats, suc, 0, _TATA_PAGE)
            if primera is None:
                avisos.append(f"{nodo['slug']} no contestó")
                fallidos.append(nodo)
                return
            total = int((primera.get("pageInfo") or {}).get("totalCount") or 0)
            if total > _TATA_VENTANA and nodo.get("hijos"):
                for hijo in nodo["hijos"]:
                    bajar(hijo)
                return
            if total > _TATA_VENTANA:
                avisos.append(f"{nodo['slug']} declara {total} y no tiene hijas: se bajan 2.500")
            edges = list(primera.get("edges") or [])
            tope = min(total, _TATA_VENTANA)
            if limite_paginas:
                tope = min(tope, limite_paginas * _TATA_PAGE)
            after = len(edges)
            while after < tope:
                pag = pedir(cats, suc, after, min(_TATA_PAGE, _TATA_VENTANA - after))
                if pag is None:
                    avisos.append(f"{nodo['slug']} cortó en {after} de {total}")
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
                    moneda="UYU", url=d.get("url"),
                )

        for nodo in arbol:
            bajar(nodo)
        # Una vuelta más por lo que falló (los SKU ya escritos no se repiten).
        if fallidos:
            time.sleep(20)
            otra_vez, fallidos[:] = list(fallidos), []
            for nodo in otra_vez:
                bajar(nodo)
            if fallidos:
                avisos.append("no salieron ni reintentando: " + ", ".join(n["slug"] for n in fallidos))
        cabecera = pedir([], suc, 0, 1) or {}
        publica = int((cabecera.get("pageInfo") or {}).get("totalCount") or 0)
        with lock:
            totales.append(publica)
        log.info("Ta-Ta: %s — %d productos con precio, %d en total (publica %d)",
                 suc["nombre"], len(vistos), len(todos), publica)
        if avisos:
            log.warning("Ta-Ta %s: %s", suc["nombre"], "; ".join(avisos))
        if publica and not limite_paginas and len(todos) < publica * 0.99:
            log.warning("Ta-Ta %s: bajó %d de %d publicados: ¿una categoría nueva que no está en "
                        "categorias_tata.json?", suc["nombre"], len(todos), publica)

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(una_sucursal, tata.SUCURSALES))
    # El catálogo de una sucursal (el mayor): es lo que el resumen compara con
    # los productos distintos que se bajaron de la cadena.
    salida.total_reportado = max(totales) if totales else None


# ── El Dorado ─────────────────────────────────────────────────────────────

def bajar_eldorado(salida: Salida, limite_paginas: int | None = None) -> None:
    """El Dorado COMPLETO, tienda por tienda (17), por departamento.

    Su buscador deja pedir hasta 50 páginas de 100 por consulta (5.000): con
    páginas de 50, como antes, se cortaba en 2.500 y faltaba el 75%. Ningún
    departamento pasa de 5.000 (Comestibles, el mayor, ~3.700); si alguno pasa,
    se trocea por sus subcategorías. Si el orden por nombre deja algún producto
    afuera (empates), se repasa ese departamento ordenado por precio. Probado el
    02/12/2026: Montevideo 9.983 de 9.983."""
    try:
        deptos = eldorado.departamentos()
    except Exception as exc:
        log.warning("ElDorado: no pude leer los departamentos en vivo (%s): uso la lista guardada", exc)
        deptos = list(eldorado.DEPARTAMENTOS)
    vistos: dict[str, set] = defaultdict(set)      # sucursal -> SKUs ya escritos
    productos: dict[str, set] = defaultdict(set)   # sucursal -> productos vistos
    publica: dict[str, int] = {}
    lock = Lock()
    pag, tope = eldorado._IS_PAGINA, eldorado._IS_TOPE

    def escribir(suc: dict, crudos: list[dict]) -> None:
        for p in crudos:
            with lock:  # todos los productos vistos, con o sin precio: para la cobertura
                productos[suc["id"]].add(p.get("productId"))
            for r in eldorado.parse_items(p, suc):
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
            log.warning("ElDorado %s: %s declara %d y no tiene hijas: se bajan %d", suc["nombre"], ruta, total, tope)
        # Siempre páginas completas de 100 (to = from + 99), también la última:
        # el buscador contesta HTTP 400 a una página recortada (from 1000, to 1008).
        crudos = list(primera.get("products") or [])
        hasta = min(total, tope) if not limite_paginas else min(total, tope, limite_paginas * pag)
        desde = pag
        while desde < hasta:
            nuevos = eldorado.buscar(ruta, suc["region_id"], desde, desde + pag - 1).get("products") or []
            if not nuevos:
                break
            crudos.extend(nuevos)
            desde += pag
            time.sleep(0.05)
        escribir(suc, crudos)  # antes del repaso: si el repaso falla, lo bajado no se pierde
        distintos = {p.get("productId") for p in crudos}
        if not limite_paginas and len(distintos) < min(total, tope):
            # El orden por nombre no es estable con nombres repetidos: se repasa
            # ordenado por precio y se suma lo que faltaba.
            extra, desde = [], 0
            try:
                while desde < min(total, tope):
                    pagina = eldorado.buscar(ruta, suc["region_id"], desde, desde + pag - 1,
                                             orden="price:asc").get("products") or []
                    if not pagina:
                        break
                    for p in pagina:
                        if p.get("productId") not in distintos:
                            distintos.add(p.get("productId"))
                            extra.append(p)
                    desde += pag
            except Exception as exc:
                log.warning("ElDorado %s: el repaso de %s falló (%s)", suc["nombre"], ruta, exc)
            escribir(suc, extra)

    def tarea(par) -> tuple | None:
        suc, depto = par
        try:
            particion(suc, f"category-1/{depto}")
            return None
        except Exception as exc:
            log.warning("ElDorado %s / %s: %s", suc["nombre"], depto, exc)
            return par

    with ThreadPoolExecutor(max_workers=8) as ex:
        fallidas = [p for p in ex.map(tarea, [(s, d) for s in eldorado.SUCURSALES for d in deptos]) if p]
    # Una vuelta más por lo que falló, de a una (los SKU ya escritos no se repiten):
    # el 02/12/2026 un corte de red de 4 minutos dejó sucursales enteras en cero.
    if fallidas:
        log.info("ElDorado: reintento %d departamentos que fallaron", len(fallidas))
        time.sleep(30)
        fallidas = [p for p in map(tarea, fallidas) if p]
        if fallidas:
            log.warning("ElDorado: no salieron ni reintentando: %s",
                        ", ".join(f"{s['nombre']}/{d}" for s, d in fallidas))

    for suc in eldorado.SUCURSALES:
        try:
            publica[suc["id"]] = int(eldorado.buscar("", suc["region_id"], 0, 0).get("recordsFiltered") or 0)
        except Exception:
            publica[suc["id"]] = 0
        n = len(productos[suc["id"]])
        log.info("ElDorado: %s — %d productos vistos, %d SKUs con precio (publica %d)",
                 suc["nombre"], n, len(vistos[suc["id"]]), publica[suc["id"]])
        if publica[suc["id"]] and not limite_paginas and n < publica[suc["id"]] * 0.99:
            log.warning("ElDorado %s: bajó %d de %d productos publicados", suc["nombre"], n, publica[suc["id"]])
    salida.total_reportado = max(publica.values()) if publica else None


# ── LOi (Algolia) ─────────────────────────────────────────────────────────
# Algolia no deja pasar de 1.000 resultados por consulta ("you can only fetch the
# 1000 hits for this query"), y el catálogo son 3.091: se trocea por categoría,
# que es el facet que el propio buscador del sitio ya usa.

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
    salida.total_reportado = cabecera.get("nbHits") or None
    log.info("LOi: %s productos en %d categorías", f"{cabecera.get('nbHits', 0):,}", len(categorias))

    vistos: set[str] = set()

    def guardar(hits: list[dict]) -> None:
        for h in hits:
            pid = str(h.get("product_sku") or h.get("product_id") or h.get("objectID"))
            if pid in vistos:
                continue
            vistos.add(pid)
            precio = h.get("product_price_int")
            if precio is None:
                continue
            lista = h.get("market_price_int")
            salida.fila(
                cadena="LOi", sku=pid, barcode=None, nombre=h.get("product_name"),
                marca=h.get("fabricante_name") or h.get("producer_name"),
                categoria=h.get("category"), precio=float(precio),
                precio_lista=float(lista) if lista and lista > precio else None,
                moneda=h.get("currency") or "UYU", sucursales=1, sucursales_detalle="",
                url=h.get("product_url") or "https://loi.com.uy",
            )

    for cat in categorias:
        filtro = urllib.parse.quote(json.dumps([["product_enabled:1"], [f"category:{cat}"]]))
        pagina = 0
        while True:
            try:
                res = _loi_consulta(f"hitsPerPage=1000&page={pagina}&facetFilters={filtro}")
            except Exception as exc:
                log.warning("LOi: categoría %s pág %d — %s", cat, pagina, exc)
                break
            hits = res.get("hits") or []
            guardar(hits)
            if pagina + 1 >= (res.get("nbPages") or 1) or not hits:
                break
            pagina += 1
            time.sleep(0.1)
    log.info("LOi: %s productos distintos", f"{len(vistos):,}")


# ── FarmaShop / Botiga / Pigalle (Magento 2) ──────────────────────────────

# products(search:"") devuelve 0 en este Magento: la busqueda vacia no lista nada.
# Filtrando por la categoria raiz (category_id=2, "Base") sí sale el catalogo
# entero -- 18.424 productos, medido el 21/09/2026.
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
_MAGENTO_PAGINA = 1000
_MAGENTO_CATALOGO = """
query Catalogo($cat: String!, $pageSize: Int!, $currentPage: Int!) {
  products(filter: {category_id: {eq: $cat}}, pageSize: $pageSize, currentPage: $currentPage) {
    total_count
    items {
      name
      sku
      url_key
      price_range { minimum_price { final_price { value } regular_price { value } } }
    }
  }
}
"""
_MAGENTO_HIJAS = """
query Hijas($id: String!) { categoryList(filters: {ids: {eq: $id}}) { children { id name } } }
"""


def _magento(cadena: str, base: str, query: str, variables: dict, intentos: int = 3) -> dict | None:
    """Una consulta al GraphQL de Magento, con reintentos.

    FarmaShop tarda hasta 25 segundos por consulta: con el timeout de 20 s de
    antes, una consulta lenta cortaba la cadena entera a la mitad (pasó el
    21/09 y el 28/09). Timeout largo, tres intentos con espera, y si ni así
    sale se devuelve None, para reintentarla al final sin frenar el resto."""
    for intento in range(1, intentos + 1):
        try:
            r = requests.post(f"{base}/graphql", json={"query": query, "variables": variables},
                              headers=ls._MAGENTO_HEADERS, timeout=60)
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


def bajar_magento(salida: Salida, cadena: str, base: str, limite_paginas: int | None = None) -> None:
    """El catálogo entero, por categoría (ver arriba por qué no se pagina).

    Con limite_paginas (para probar rápido) baja solo esa cantidad de
    categorías de primer nivel y no barre la raíz."""
    vistos: set = set()  # todos los SKU vistos, con o sin precio: para la cobertura
    lock = Lock()
    fallidas: list[tuple[str, str]] = []

    def escribir(items) -> int:
        nuevos = 0
        with lock:
            for it in items or []:
                sku = it.get("sku")
                if not sku or sku in vistos:
                    continue  # el mismo producto está en varias categorías: una fila
                vistos.add(sku)
                nuevos += 1
                precios = ((it.get("price_range") or {}).get("minimum_price") or {})
                final = (precios.get("final_price") or {}).get("value")
                regular = (precios.get("regular_price") or {}).get("value")
                if not final:
                    continue
                salida.fila(
                    cadena=cadena, sku=sku, nombre=it.get("name"), precio=float(final),
                    precio_lista=float(regular) if regular and regular > final else None,
                    moneda="UYU",
                    url=f"{base}/{it.get('url_key')}.html" if it.get("url_key") else base,
                )
        return nuevos

    def pagina(cat: str, cuantos: int, numero: int) -> dict | None:
        data = _magento(cadena, base, _MAGENTO_CATALOGO,
                        {"cat": cat, "pageSize": cuantos, "currentPage": numero})
        return None if data is None else (data.get("products") or {})

    def hijas(cat: str) -> list[tuple[str, str]] | None:
        """Las hijas de una categoría; None si la consulta no salió (no es lo mismo que no tener)."""
        data = _magento(cadena, base, _MAGENTO_HIJAS, {"id": cat})
        if data is None:
            return None
        lista = data.get("categoryList") or []
        return [(str(h["id"]), h.get("name") or str(h["id"]))
                for h in ((lista[0].get("children") if lista else None) or [])]

    def barrer(cat: str, total: int, vueltas: int = 3) -> None:
        """Por páginas, varias vueltas, hasta que una no traiga nada nuevo: para
        una categoría sin hijas con más de 1.000, o lo que cuelga directo de la raíz.
        Se recorre por CANTIDAD de páginas, no hasta la primera corta: Pigalle
        devolvía 99 items en una página del medio."""
        for vuelta in range(1, vueltas + 1):
            nuevos = 0
            for numero in range(1, -(-total // _MAGENTO_PAGINA) + 1):
                datos = pagina(cat, _MAGENTO_PAGINA, numero)
                if datos is not None:
                    nuevos += escribir(datos.get("items"))
            log.info("%s: categoría %s por páginas, vuelta %d: %d nuevos", cadena, cat, vuelta, nuevos)
            if not nuevos:
                return

    def categoria(cat: str, nombre: str) -> list[tuple[str, str]]:
        """Baja la categoría en una consulta. Si tiene más de 1.000, devuelve sus hijas."""
        try:
            datos = pagina(cat, _MAGENTO_PAGINA, 1)
            if datos is None:
                raise RuntimeError("no contestó")
            escribir(datos.get("items"))
            total = datos.get("total_count") or 0
            if total <= _MAGENTO_PAGINA:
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

    cabecera = pagina(_MAGENTO_RAIZ, 1, 1)
    if cabecera is None:
        raise RuntimeError(f"{cadena}: no contestó")
    total = cabecera.get("total_count") or 0
    salida.total_reportado = total or None
    # Sin la lista de categorías, todo queda para el barrido de la raíz de abajo.
    primeras = hijas(_MAGENTO_RAIZ) or []
    if limite_paginas:
        primeras = primeras[:limite_paginas]
    exploradas: set[str] = {_MAGENTO_RAIZ} | {c for c, _ in primeras}
    log.info("%s: %s productos publicados, %d categorías de primer nivel",
             cadena, f"{total:,}", len(primeras))
    recorrer(primeras)

    # Una vuelta más por lo que falló: suele ser el sitio lento, no roto.
    if fallidas:
        time.sleep(20)
        otra_vez, fallidas[:] = list(fallidas), []
        recorrer(otra_vez)
        if fallidas:
            log.warning("%s: no salieron ni reintentando: %s", cadena, ", ".join(n for _, n in fallidas))
    # Lo que cuelga directo de la raíz y de ninguna categoría (o un sitio sin
    # categorías): por páginas, varias vueltas.
    if not limite_paginas and len(vistos) < total:
        log.info("%s: por categoría salieron %s de %s; barro la raíz",
                 cadena, f"{len(vistos):,}", f"{total:,}")
        barrer(_MAGENTO_RAIZ, total)
    log.info("%s: %s productos distintos, %s con precio, de %s publicados",
             cadena, f"{len(vistos):,}", f"{salida.n:,}", f"{total:,}")
    if total and not limite_paginas and len(vistos) < total * 0.99:
        log.warning("%s: bajó %s de %s publicados", cadena, f"{len(vistos):,}", f"{total:,}")


# ── WooCommerce (BlackDog, Electrohogar) ──────────────────────────────────
# La Store API de WooCommerce lista el catalogo sin autenticacion. Los precios
# vienen como enteros en la unidad minima: currency_minor_unit dice cuantos
# decimales tiene. BlackDog publica en dolares (currency_code USD).

_UA_JSON = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0",
            "Accept": "application/json"}


def _woo_precio(valor, minor: int):
    if valor in (None, ""):
        return None
    try:
        return round(int(valor) / (10 ** minor), 2)
    except (TypeError, ValueError):
        return None


def bajar_woocommerce(salida: Salida, cadena: str, base: str, limite_paginas: int | None = None) -> None:
    pagina = 1
    while True:
        try:
            r = requests.get(f"{base}/wp-json/wc/store/v1/products",
                             params={"per_page": 100, "page": pagina}, headers=_UA_JSON, timeout=25)
            r.raise_for_status()
            items = r.json()
        except Exception as exc:
            log.warning("%s: página %d — %s", cadena, pagina, exc)
            break
        if not isinstance(items, list) or not items:
            break
        if pagina == 1:
            log.info("%s: %s productos", cadena, r.headers.get("X-WP-Total", "?"))
        for it in items:
            precios = it.get("prices") or {}
            minor = precios.get("currency_minor_unit", 2)
            precio = _woo_precio(precios.get("price"), minor)
            if precio is None:
                continue
            regular = _woo_precio(precios.get("regular_price"), minor)
            marcas = [b.get("name") for b in (it.get("brands") or []) if b.get("name")]
            cats = [c.get("name") for c in (it.get("categories") or []) if c.get("name")]
            salida.fila(
                cadena=cadena, sku=it.get("sku") or str(it.get("id")), barcode=None,
                nombre=it.get("name"), marca=", ".join(marcas) or None,
                categoria=" > ".join(cats) or None, precio=precio,
                precio_lista=regular if regular and regular > precio else None,
                moneda=precios.get("currency_code") or "UYU",
                sucursales=1, sucursales_detalle="", url=it.get("permalink") or base,
            )
        if len(items) < 100:
            break
        pagina += 1
        if limite_paginas and pagina > limite_paginas:
            break
        time.sleep(0.1)


# ── Shopify (CoverCompany) ────────────────────────────────────────────────
# /products.json es el feed publico de cualquier tienda Shopify. Una fila por
# VARIANTE: cada una tiene su SKU y su precio.

def bajar_shopify(salida: Salida, cadena: str, base: str, limite_paginas: int | None = None) -> None:
    pagina = 1
    total = 0
    while True:
        try:
            r = requests.get(f"{base}/products.json", params={"limit": 250, "page": pagina},
                             headers=_UA_JSON, timeout=25)
            r.raise_for_status()
            productos = (r.json() or {}).get("products") or []
        except Exception as exc:
            log.warning("%s: página %d — %s", cadena, pagina, exc)
            break
        if not productos:
            break
        for prod in productos:
            for v in prod.get("variants") or []:
                try:
                    precio = float(v.get("price"))
                except (TypeError, ValueError):
                    continue
                try:
                    lista = float(v.get("compare_at_price")) if v.get("compare_at_price") else None
                except (TypeError, ValueError):
                    lista = None
                titulo = prod.get("title") or ""
                if v.get("title") and v["title"].lower() != "default title":
                    titulo = f"{titulo} - {v['title']}"
                salida.fila(
                    cadena=cadena, sku=v.get("sku") or str(v.get("id")), barcode=None,
                    nombre=titulo, marca=prod.get("vendor"), categoria=prod.get("product_type"),
                    precio=precio, precio_lista=lista if lista and lista > precio else None,
                    moneda="UYU", sucursales=1, sucursales_detalle="",
                    url=f"{base}/products/{prod.get('handle')}",
                )
                total += 1
        pagina += 1
        if limite_paginas and pagina > limite_paginas:
            break
        time.sleep(0.1)
    log.info("%s: %s filas", cadena, f"{total:,}")


# ── Orquestador ───────────────────────────────────────────────────────────

def _actualizar_resumen(carpeta: Path, cadena: str, salida: Salida) -> None:
    """resumen.json: por cadena, cuántos productos dice publicar y cuántas
    filas se bajaron. Es de donde el Excel arma la hoja Cobertura, para que
    los números salgan de la corrida real y no queden escritos a mano."""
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
    }
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")


def cadenas_disponibles(cache: Path, limite: int | None) -> dict:
    return {
        "GDU":       lambda s: bajar_gdu(s, cache, limite),
        "Ta-Ta":     lambda s: bajar_tata(s, limite),
        "ElDorado":  lambda s: bajar_eldorado(s, limite),
        "LOi":       lambda s: bajar_loi(s),
        "FarmaShop": lambda s: bajar_magento(s, "FarmaShop", ls._FARMASHOP_BASE, limite),
        "Botiga":    lambda s: bajar_magento(s, "Botiga", ls._BOTIGA_BASE, limite),
        "Pigalle":   lambda s: bajar_magento(s, "Pigalle", ls._PIGALLE_BASE, limite),
        "BlackDog":  lambda s: bajar_woocommerce(s, "BlackDog", "https://www.bde.com.uy", limite),
        "Electrohogar": lambda s: bajar_woocommerce(s, "Electrohogar", "https://electrohogar.uy", limite),
        "CoverCompany": lambda s: bajar_shopify(s, "CoverCompany", "https://covercompany.com.uy", limite),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Scrapeo total del catálogo de la competencia")
    ap.add_argument("--dir", default=str(Path.home() / "scrapeo_total"))
    ap.add_argument("--cadenas", nargs="*", help="por defecto, todas")
    ap.add_argument("--limite-paginas", type=int, help="para probar rápido")
    ap.add_argument("--solo-excel", action="store_true", help="no baja nada: rearma el Excel con lo ya bajado")
    ap.add_argument("--excel", default=None, help="ruta del .xlsx de salida")
    ap.add_argument("--sin-excel", action="store_true",
                    help="solo baja: el Excel se arma aparte (precios_de_la_semana.sh, cadena por cadena)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    carpeta = Path(args.dir)
    carpeta.mkdir(parents=True, exist_ok=True)
    cache = carpeta / "cache"
    disponibles = cadenas_disponibles(cache, args.limite_paginas)
    # Botiga solo si se la pide por nombre: su Magento devuelve exactamente el
    # mismo catálogo que FarmaShop, y con las dos el informe cuenta todo dos veces.
    elegidas = args.cadenas or [c for c in disponibles if c != "Botiga"]

    if not args.solo_excel:
        for cadena in elegidas:
            if cadena not in disponibles:
                log.warning("cadena desconocida: %s", cadena)
                continue
            log.info("=== %s ===", cadena)
            t0 = time.time()
            salida = Salida(carpeta, cadena)
            exito = True
            try:
                disponibles[cadena](salida)
            except Exception as exc:
                exito = False
                log.error("%s: se cortó — %s", cadena, exc, exc_info=True)
            finally:
                salida.cerrar(exito)
                if exito:
                    _actualizar_resumen(carpeta, cadena, salida)
                    log.info("%s: %s filas en %.0f s -> %s", cadena, f"{salida.n:,}", time.time() - t0, salida.ruta.name)

    if args.sin_excel:
        return 0
    # Una fila por producto y sucursal: un Excel por cadena, en partes de menos
    # de 50 MB (scrapeo_por_sucursal.py). El liviano agrupado: scrapeo_liviano.py.
    from scrapeo_por_sucursal import armar  # noqa: E402  (vive al lado)
    destino = Path(args.excel) if args.excel else carpeta / "excel"
    armar(carpeta, destino)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
