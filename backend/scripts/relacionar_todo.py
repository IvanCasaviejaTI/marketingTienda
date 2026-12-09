"""La corrida masiva de productos relacionados: los ~53.000 productos de Tienda
Inglesa contra el catálogo COMPLETO de cada cadena, sin buscar de a uno.

Ivan (03/12/2026), sobre lo que pidió Santiago de pricing: «empezar ya
directamente con los 53.000 productos que tenemos de tienda inglesa… y ya
formar de una buena vez por todas las listas de monitoreo relacionadas». Y
sobre cómo: «hace todo el cruce. Doña Tina solo con los dudosos».

Los pasos, cada uno con lo del anterior en disco (así una prueba no rebaja
nada):

    python scripts/relacionar_todo.py bajar   --dir D [--cadenas GDU Ta-Ta ...]
    python scripts/relacionar_todo.py cruzar  --dir D [--muestra 500 | --skus F | --todos]
    python scripts/relacionar_todo.py huellas --dir D [--paralelo 8]
    python scripts/relacionar_todo.py mirar   --dir D [--tope-usd 3] [--paralelo 6] [--tandas 1 2] [--estimar]
    python scripts/relacionar_todo.py propuestas --dir D
    python scripts/relacionar_todo.py ficha   --dir D

Ivan (07/12/2026), sin la planilla de pricing («hacé de cuenta que la biblia
no existe») y con la ficha como resultado: «la idea es que vos encuentres el
número que tenga cada uno de los lugares… y nosotros utilizando ese número
poder relacionarlo con el SKU que tenemos de tienda inglesa». Lo que cambió:
el código de barras de verdad de Ta-Ta (su catálogo, paso «codigos», ya
dentro de «bajar»), lo que se contradice no es el mismo (tipo, sabor, uva,
gas, grasa: relacionados.choques), el desempate por el nombre más parecido,
la huella de la foto (paso «huellas»: confirma sin Doña Tina lo del mismo
código, tamaño y variante con la misma foto) y la ficha (paso «ficha»).

El re-piloto (03/12/2026, 500 de food y groceries con stock, todo con
Doña Tina y las fotos, sucursal de referencia de Montevideo): 71 % con al
menos una cadena (280 con las dos fotos, 77 solo «para revisar»), 1 error y
2 dudosos en 60 revisadas a mano, US$ 3,18 de Doña Tina (el modelo de costo
dio 1 % de diferencia con lo real). Proyección de la corrida grande, con
stock: food US$ 85, non-food estandarizado US$ 29, el resto US$ 10, marca
propia US$ 2 (US$ 127, ~12 h); los 53.058, US$ 222 (~22 h). Cruzar los
53.058 tarda ~30 min; bajar GDU, ~17 min.

1. **bajar**: el catálogo de cada cadena con los mismos scrapers del scrapeo
   total de los lunes (scrapeo_total.py), pero UNA fila por producto, con
   el precio de UNA sucursal de referencia fija de Montevideo por cadena
   (REFERENCIA_GDU, REFERENCIA_SUCURSAL). En Disco, Devoto y Géant, si el
   producto no está cargado en ella, va sin precio («No está cargado en esta
   sucursal»), nunca con el de otra. Ta-Ta y El Dorado se bajan con TODAS sus
   sucursales (09/12/2026: solo con la de Montevideo, Ta-Ta tenía 8.201
   productos y con las 15, 12.481; El Dorado sumó 383): si el producto no está
   en la de referencia, va con el precio más repetido y la sucursal de donde
   salió, como las demás cadenas. Al cargarlo en una lista, la plataforma lo
   pide en la sucursal de la lista (relacionados.ajustar_a_referencia), y sin
   precio si no está ahí. Deja `<cadena>.jsonl` en D/cadenas.
2. **cruzar**: el feed de Tienda (con stock, código de barras y sección)
   contra esos catálogos. Primero el código de barras, sin los genéricos
   (cruce_masivo.codigos_genericos); después candidatos por palabras (para
   no comparar todo contra todo) y el puntaje de la pestaña
   (relacionados.puntaje). Cada producto y cadena queda «seguro», «dudoso» o
   «nada» (cruce_masivo.clasificar). Deja D/cruce.jsonl.
3. **mirar**: Doña Tina SOLO con los dudosos, con las fotos lado a lado
   (relacionados.mirar_con_dona_tina), hasta un tope de gasto y por tandas:
   food y groceries, non-food estandarizado, el resto y la marca propia al
   final (TANDAS); dice lo que costaría cada una y lo que costó. Deja
   D/ia.jsonl; si se corta, cambia el cruce o se vuelven a bajar las
   cadenas, retoma por candidato (cadena y número de producto).
4. **propuestas**: junta las dos cosas en D/propuestas.jsonl: las relaciones
   propuestas (SKU de Tienda, cadena, id del producto en la cadena, link,
   nombre, precio, puntaje y cómo: «ia» si Doña Tina dijo que sí con las dos
   fotos, «foto» si lo confirmó la huella, «revisar» si le faltó una). El
   código de barras nunca relaciona solo (Ivan, 03/12/2026). El archivo se
   carga en una lista desde la pestaña Relacionadas, «Cargar relaciones
   (archivo)».
5. **ficha**: de las propuestas, D/ficha.xlsx (el número de cada cadena por
   SKU, como la planilla de pricing) y D/ficha.jsonl, que se carga en Core
   Tienda desde Productos Tienda Inglesa, «Cargar la ficha» (sin listas ni
   chequeo diario; ver app/services/fichas.py).

Nada de esto escribe en la base de producción: la carga es otro paso.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import io
import json
import logging
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

log = logging.getLogger("relacionar_todo")

# Las de los lunes que tienen catálogo entero. Botiga, desde el 09/12/2026: el
# scrapeo ya no la mezcla con FarmaShop (cada una por su árbol), y sin ella sus
# televisores y heladeras se perdían. DIMM, Stienda, Zona Tecno, AMV, Fama y
# Estación Hogar (también enteras los lunes desde ese día) no van por defecto:
# suman lo que cuesta la corrida con Doña Tina, y la ficha está en pausa hasta
# que Ivan la libere. Se piden con --cadenas. Super en Casa y Sodimac (del mismo
# día), tampoco: Super en Casa, además, tiene un precio por local y acá va uno
# solo por producto (habría que elegir su local de referencia).
CADENAS = ["GDU", "Ta-Ta", "ElDorado", "FarmaShop", "Botiga", "Pigalle", "LOi", "Electrohogar", "CoverCompany",
           "Farmacity", "SanRoque", "ElClon", "Mosca", "Divino"]
# UNA sucursal de referencia fija por cadena, de Montevideo (Ivan,
# 03/12/2026): así la comparación con Tienda es pareja. Las mismas que usa la
# pestaña cuando la lista no eligió otra (precio_por_sucursal.REFERENCIA_POR_DEFECTO).
# Disco, Devoto y Géant son empresas distintas: cada una con su sucursal, su
# precio y su fila (Disco Fresh Market Scoseria, Devoto Fresh Market Malvín y
# Géant Nuevocentro). Si el producto no está cargado en ella (falta de stock,
# no lo venden ahí o no llegó), la relación igual se propone, porque existe en
# la cadena, pero sin precio: la pantalla dice «No está cargado en esta
# sucursal». Nunca se toma el precio de otra sucursal; el selector de la
# pestaña sirve para mirarlas.
from app.services.precio_por_sucursal import MIEMBROS_DE_GDU, REFERENCIA_POR_DEFECTO  # noqa: E402

REFERENCIA_GDU = {t: REFERENCIA_POR_DEFECTO[t] for t in MIEMBROS_DE_GDU}
# Ta-Ta (la región Montevideo) y El Dorado (Montevideo). Hasta el 09/12/2026 se
# bajaban solo en esa sucursal, y lo que no estaba en Montevideo no existía
# para el cruce: Ta-Ta tenía 8.201 productos y con sus 15 regiones son 12.481.
# Ahora se bajan con todas: si el producto está en la de referencia, va con ese
# precio; si no, con el más repetido y la sucursal de donde salió (la fila no
# miente: dice de qué sucursal es). Al cargarlo en una lista, la plataforma lo
# vuelve a pedir en la sucursal de la lista y, si no está ahí, queda «No está
# cargado en esta sucursal» (relacionados.ajustar_a_referencia).
REFERENCIA_SUCURSAL = {t: REFERENCIA_POR_DEFECTO[t] for t in ("Ta-Ta", "ElDorado")}

# El orden de la corrida grande, por tandas (Ivan, 03/12/2026). No queda nada
# afuera: Doña Tina mira tanda por tanda y el log dice cuánto costó cada una.
#   1. food y groceries (Coca-Cola, arroz, galletitas, quesos, limpieza,
#      perfumería): lo que usa el equipo de Santiago;
#   2. non-food estandarizado: lo de fábrica, igual en cualquier cadena
#      (Stanley, televisores, parlantes, computadoras y microondas son
#      ejemplos, no la lista): toda la sección de electro y tecnología y, en
#      las demás, lo que tiene marca y código de barras de fabricante;
#   3. el resto (floreros, bermudas por talle, lo de marca «Otras»);
#   4. la marca propia, al final: puede ser de un fabricante que vende lo
#      mismo con otro nombre en otras cadenas.
# Las secciones son las del feed (google_product_category).
TANDAS = {1: "food y groceries", 2: "non-food estandarizado", 3: "el resto", 4: "marca propia"}
SECCIONES_FOOD = {"Almacén", "Bebidas", "Frescos", "Congelados", "Limpieza", "Perfumería"}
SECCIONES_ESTANDARIZADAS = {"Electro y Tecnología"}
MARCAS_SIN_MARCA = {"", "otras", "otros", "sin marca", "generico", "generica"}

# Lo que cuesta mirar un producto con Doña Tina (medido en los pilotos del
# 03/12/2026, claude-sonnet-5 a US$ 2 / 10 por millón de tokens): lo fijo de
# cada consulta más lo de cada candidato (su nombre y su foto).
COSTO_POR_CONSULTA = 0.0019
COSTO_POR_CANDIDATO = 0.0014


def es_marca_propia(marca: str | None) -> bool:
    """«Tienda Inglesa», «Tienda Inglesa Premium», «Selected Tienda Inglesa», «TIENDA CASA»."""
    from app.services.productos_ti import normalizar

    m = normalizar(marca or "")
    return "tienda inglesa" in m or m == "tienda casa"


def tanda(seccion: str | None, marca: str | None, codigo: str | None) -> int:
    """En qué tanda de la corrida grande va un producto de Tienda (TANDAS)."""
    import cruce_masivo as cm
    from app.services.productos_ti import normalizar

    if es_marca_propia(marca):
        return 4
    if seccion in SECCIONES_FOOD:
        return 1
    if seccion in SECCIONES_ESTANDARIZADAS:
        return 2
    if normalizar(marca or "") not in MARCAS_SIN_MARCA and cm.codigo_cruzable(codigo, "Tienda Inglesa"):
        return 2
    return 3


# El scrapeo total escribe la cadena como la nombra su sitio; la pestaña
# Relacionadas, como la búsqueda en vivo.
TIENDA_DE = {"El Dorado": "ElDorado", "Géant": "Geant"}


# ── 1. Bajar ─────────────────────────────────────────────────────────────────

def fila_de_referencia(tienda: str, en_la_referencia: dict | None, otra: dict | None) -> dict | None:
    """La fila de un producto de GDU: la de la sucursal de referencia de su
    cadena (REFERENCIA_GDU). Si no está cargado ahí, la de otra sucursal sirve
    solo para saber qué producto es: va sin precio, con la sucursal (y el
    link) de la de referencia."""
    from app.services import precio_por_sucursal as pps

    if en_la_referencia is not None:
        return dict(en_la_referencia)
    if otra is None:
        return None
    sid = REFERENCIA_GDU[tienda]
    return {**otra, "precio": None, "precio_lista": None, "sucursal_id": sid,
            "sucursal": pps.nombre_de_sucursal(tienda, sid), "url": pps.url_en_sucursal(otra.get("url"), sid)}


def _salida_de_referencia():
    import scrapeo_total as st

    class DeReferencia(st.Salida):
        """Como la Salida del scrapeo total, pero una fila por producto y
        cadena, con cuántas sucursales lo tienen. De Disco, Devoto y Géant,
        la de su sucursal de referencia (fila_de_referencia); de Ta-Ta y El
        Dorado, la de su sucursal de referencia si el producto está ahí y, si
        no, la del precio más repetido (REFERENCIA_SUCURSAL); de las demás (las
        tiendas online no tienen sucursales), la del precio más repetido."""

        def __init__(self, carpeta: Path, cadena: str):
            super().__init__(carpeta, cadena)
            self._grupos: dict[tuple, dict] = {}
            self._filas = 0

        def fila(self, **kw) -> None:
            tienda = TIENDA_DE.get(kw.get("cadena"), kw.get("cadena"))
            clave = (tienda, kw.get("sku") or kw.get("nombre"))
            with self._lock:
                self._filas += 1
                g = self._grupos.get(clave)
                if g is None:
                    g = self._grupos[clave] = {"precios": Counter(), "filas": {}, "sucursales": set(), "ref": None}
                    # Los scrapers usan `n` en sus avisos («N con precio»):
                    # acá cuenta productos desde el principio, no al cerrar.
                    self.n = len(self._grupos)
                precio = kw.get("precio")
                suc = str(kw.get("sucursal_id") or "")
                g["sucursales"].add(suc)
                if self._filas % 200_000 == 0:
                    log.info("  … %s filas, %s productos", f"{self._filas:,}", f"{len(self._grupos):,}")
                if tienda in REFERENCIA_GDU:
                    if suc == REFERENCIA_GDU[tienda]:
                        g["ref"] = {**kw, "cadena": tienda}
                    elif not g["filas"]:
                        g["filas"][None] = {**kw, "cadena": tienda}  # solo para saber qué producto es
                    return
                if suc and suc == REFERENCIA_SUCURSAL.get(tienda):
                    g["ref"] = {**kw, "cadena": tienda}
                g["precios"][precio] += 1
                actual = g["filas"].get(precio)
                if actual is None or suc < str(actual.get("sucursal_id") or ""):
                    g["filas"][precio] = {**kw, "cadena": tienda}

        def cerrar(self, exito: bool = True) -> None:
            self.n = 0
            sin_cargar: Counter = Counter()
            fuera_de_la_ref: Counter = Counter()  # Ta-Ta y El Dorado: lo que no está en la de referencia
            for (tienda, _), g in self._grupos.items():
                if tienda in REFERENCIA_GDU:
                    fila = fila_de_referencia(tienda, g["ref"], g["filas"].get(None))
                    if fila is None:
                        continue
                    if g["ref"] is None:
                        sin_cargar[tienda] += 1
                elif g["ref"] is not None:  # Ta-Ta y El Dorado, cuando está en la de referencia
                    fila = dict(g["ref"])
                else:
                    precio = g["precios"].most_common(1)[0][0]
                    fila = dict(g["filas"][precio])
                    if tienda in REFERENCIA_SUCURSAL:
                        fuera_de_la_ref[tienda] += 1
                fila["sucursales"] = len(g["sucursales"] - {""}) or 1
                self._f.write(json.dumps(fila, ensure_ascii=False) + "\n")
                self.n += 1
            for tienda, n in sorted(sin_cargar.items()):
                log.info("%s: %s productos no están cargados en su sucursal de referencia (%s): van sin precio",
                         tienda, f"{n:,}", REFERENCIA_GDU[tienda])
            for tienda, n in sorted(fuera_de_la_ref.items()):
                log.info("%s: %s productos no están en su sucursal de referencia (%s): van con el precio más "
                         "repetido de las otras", tienda, f"{n:,}", REFERENCIA_SUCURSAL[tienda])
            super().cerrar(exito)

    return DeReferencia


def bajar(carpeta: Path, cadenas: list[str]) -> int:
    """Cada cadena con su scraper de los lunes, una fila por producto
    (DeReferencia). Ta-Ta y El Dorado, con todas sus sucursales (09/12/2026:
    antes solo con la de Montevideo, y se perdía lo que no estaba ahí)."""
    import scrapeo_total as st

    destino = carpeta / "cadenas"
    destino.mkdir(parents=True, exist_ok=True)
    disponibles = st.cadenas_disponibles(destino / "cache", None)
    DeReferencia = _salida_de_referencia()
    fallaron = 0
    for cadena in cadenas:
        t0 = time.time()
        log.info("=== %s ===", cadena)
        salida = DeReferencia(destino, cadena)
        try:
            disponibles[cadena](salida)
            salida.cerrar(True)
            log.info("%s: %s productos en %.0f s", cadena, f"{salida.n:,}", time.time() - t0)
        except Exception as exc:
            fallaron += 1
            salida.cerrar(False)
            log.error("%s: se cortó — %s", cadena, exc, exc_info=True)
            continue
        if cadena == "Ta-Ta":
            codigos_de_tata(carpeta)
    return 1 if fallaron else 0


def codigos_de_tata(carpeta: Path) -> int:
    """Le agrega a cada producto de Ta-Ta (cadenas/Ta-Ta.jsonl) su código de
    barras, en «ean», del catálogo de Ta-Ta (tata_graphql.codigos_de_barras):
    su buscador trae solo su número propio. Se puede correr sola sobre una
    bajada que ya está (paso «codigos»)."""
    from app.services.scraper import tata_graphql as tata

    ruta = carpeta / "cadenas" / "Ta-Ta.jsonl"
    if not ruta.exists():
        log.warning("codigos: no está %s (bajar Ta-Ta primero)", ruta)
        return 1
    filas = [json.loads(l) for l in ruta.open(encoding="utf-8") if l.strip()]
    t0 = time.time()
    eans = tata.codigos_de_barras([f.get("sku") for f in filas])
    for f in filas:
        f["ean"] = eans.get(str(f.get("sku")))
    temporal = ruta.with_suffix(".tmp")
    with temporal.open("w", encoding="utf-8") as out:
        for f in filas:
            out.write(json.dumps(f, ensure_ascii=False) + "\n")
    temporal.replace(ruta)
    log.info("Ta-Ta: código de barras de %s de %s productos en %.0f s", f"{len(eans):,}", f"{len(filas):,}",
             time.time() - t0)
    return 0


# ── 2. Cruzar ────────────────────────────────────────────────────────────────

def _bajar_feed(carpeta: Path) -> Path:
    import requests

    from app.services import productos_ti

    ruta = carpeta / "feed.csv"
    if ruta.exists() and time.time() - ruta.stat().st_mtime < 12 * 3600:
        return ruta
    log.info("bajando el feed de Tienda Inglesa…")
    r = requests.get(productos_ti.FEED_URL, headers={"User-Agent": "CoreTienda/1.0"}, timeout=300)
    r.raise_for_status()
    ruta.write_bytes(r.content)
    return ruta


def leer_tienda(carpeta: Path):
    """El catálogo de Tienda (productos_ti.leer_catalogo) y, de cada SKU, si
    tiene stock y su sección (las columnas que el catálogo de la pantalla no
    guarda)."""
    from app.services import productos_ti

    texto = _bajar_feed(carpeta).read_text(encoding="utf-8-sig")
    cat = productos_ti.leer_catalogo(io.StringIO(texto))
    lector = csv.reader(io.StringIO(texto), delimiter=";")
    encabezado = [c.strip().lower() for c in next(lector)]
    i_id = encabezado.index("id")
    i_stock = encabezado.index("availability") if "availability" in encabezado else None
    # La sección: el feed deja vacío product_type y la pone en
    # google_product_category («Bebidas > Bebidas con alcohol > Vinos»).
    i_tipo = next((encabezado.index(c) for c in ("google_product_category", "product_type") if c in encabezado), None)
    i_marca = encabezado.index("brand") if "brand" in encabezado else None
    extra: dict[str, dict] = {}
    for fila in lector:
        if len(fila) <= i_id:
            continue
        sku = fila[i_id].strip()
        def col(i):
            return fila[i].strip() if i is not None and i < len(fila) else ""
        extra[sku] = {
            "stock": col(i_stock).lower() in ("in stock", "in_stock", "instock", "disponible"),
            "seccion": (col(i_tipo).split(">")[0].strip() or "Sin sección"),
            "marca": col(i_marca) or None,
        }
    return cat, extra


def leer_cadenas(carpeta: Path) -> list[dict]:
    salida = []
    for ruta in sorted((carpeta / "cadenas").glob("*.jsonl")):
        with ruta.open(encoding="utf-8") as f:
            for linea in f:
                r = json.loads(linea)
                # Sin precio sí: no está cargado en la sucursal de referencia,
                # pero el producto existe en la cadena.
                if not r.get("nombre"):
                    continue
                salida.append({
                    "tienda": TIENDA_DE.get(r.get("cadena"), r.get("cadena")), "sku": r.get("sku"),
                    "nombre": r["nombre"], "marca": r.get("marca"), "barcode": r.get("barcode"),
                    "precio": r.get("precio"), "precio_lista": r.get("precio_lista"),
                    "moneda": r.get("moneda") or "UYU", "url": r.get("url"),
                    "sucursal_id": r.get("sucursal_id"), "sucursal_nombre": r.get("sucursal"),
                    "sucursales": r.get("sucursales") or 1, "categoria": r.get("categoria"),
                    "ean": r.get("ean"),
                })
    return salida


def elegir_muestra(cat, extra: dict, n: int, semilla: int = 3) -> list:
    """`n` productos con stock, repartidos por sección en proporción (al
    menos uno por sección), siempre los mismos para la misma semilla."""
    por_seccion: dict[str, list] = defaultdict(list)
    for p in cat.productos:
        e = extra.get(p.sku)
        if e and e["stock"] and p.precio:
            por_seccion[e["seccion"]].append(p)
    total = sum(len(v) for v in por_seccion.values())
    azar = random.Random(semilla)
    elegidos = []
    for seccion, productos in sorted(por_seccion.items()):
        cuantos = max(1, round(n * len(productos) / total))
        elegidos += azar.sample(productos, min(cuantos, len(productos)))
    azar.shuffle(elegidos)
    return elegidos[:n]


def cruzar(carpeta: Path, muestra: int | None, todos: bool, skus: Path | None = None) -> int:
    import cruce_masivo as cm

    t0 = time.time()
    cat, extra = leer_tienda(carpeta)
    otros = leer_cadenas(carpeta)
    log.info("Tienda: %s productos (%s con stock); cadenas: %s publicaciones (%s)",
             f"{len(cat.productos):,}", f"{sum(1 for e in extra.values() if e['stock']):,}",
             f"{len(otros):,}", dict(Counter(o["tienda"] for o in otros)))
    if todos:
        elegidos = list(cat.productos)
    elif skus:  # los mismos de una corrida anterior (un SKU por línea)
        pedidos = [l.strip() for l in skus.read_text(encoding="utf-8").splitlines() if l.strip()]
        elegidos = [cat.por_sku[s] for s in pedidos if s in cat.por_sku]
        log.info("SKUs pedidos: %d, en el catálogo: %d", len(pedidos), len(elegidos))
    else:
        elegidos = elegir_muestra(cat, extra, muestra or 500)
    indice = cm.Indice(otros, cat)
    log.info("índice armado en %.0f s; códigos genéricos: %s", time.time() - t0,
             {t: len(g) for t, g in indice.genericos.items()})
    t1 = time.time()
    with (carpeta / "cruce.jsonl").open("w", encoding="utf-8") as f:
        for n, p in enumerate(elegidos, 1):
            e = extra.get(p.sku, {})
            fila = cm.cruzar_uno(indice, p, marca_feed=e.get("marca"))
            fila["seccion"] = e.get("seccion")
            fila["stock"] = e.get("stock")
            fila["tanda"] = tanda(e.get("seccion"), p.marca or e.get("marca"), p.gtin)
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
            if n % 500 == 0:
                log.info("  … %s de %s (%.0f s)", f"{n:,}", f"{len(elegidos):,}", time.time() - t1)
    log.info("cruce: %s productos en %.0f s (%.1f ms cada uno)", f"{len(elegidos):,}", time.time() - t1,
             1000 * (time.time() - t1) / max(1, len(elegidos)))
    return 0


# ── 3. Mirar (Doña Tina, solo los dudosos) ───────────────────────────────────

def _dudosos(fila: dict, vistos: set, resueltos: set = frozenset()) -> list[dict]:
    """Los candidatos dudosos de un producto que Doña Tina todavía no miró.
    Se reconocen por `ref` (cadena y número de producto), no por su lugar en
    el índice: así lo que ya miró sirve aunque se vuelvan a bajar las cadenas.
    Los de una cadena que ya quedó confirmada (`resueltos`: SKU y cadena; por
    ejemplo con la huella de la foto) no se miran."""
    return [c for g, cadena in fila["cadenas"].items() if cadena["estado"] == "dudoso"
            and (fila["sku"], g) not in resueltos
            for c in cadena["candidatos"] if (fila["sku"], c["ref"]) not in vistos]


def lo_ya_mirado(carpeta: Path) -> tuple[set, set, float]:
    """De ia.jsonl: los (SKU, candidato) ya mirados, las (SKU, cadena) ya
    confirmadas con las dos fotos y lo gastado."""
    vistos, resueltos, gastado = set(), set(), 0.0
    ruta_ia = carpeta / "ia.jsonl"
    if ruta_ia.exists():
        for l in ruta_ia.open(encoding="utf-8"):
            r = json.loads(l)
            gastado += _gasto(r)
            if r["fallo"]:
                continue
            for v in r["veredictos"]:
                if not v.get("ref"):
                    continue
                vistos.add((r["sku"], v["ref"]))
                if v.get("mismo") and v.get("foto") in ("igual", "distinta"):
                    resueltos.add((r["sku"], v["ref"].split(":", 1)[0]))
    return vistos, resueltos, gastado


def costo_estimado(candidatos: int) -> float:
    """Lo que cuesta mirar un producto con `candidatos` dudosos (US$)."""
    return COSTO_POR_CONSULTA + COSTO_POR_CANDIDATO * candidatos if candidatos else 0.0


def estimar_tandas(filas: list[dict], vistos: set = frozenset(), resueltos: set = frozenset()) -> dict[int, dict]:
    """Por tanda: productos, cuántos tienen dudosos sin mirar, cuántos
    candidatos y lo que costaría mirarlos."""
    salida = {t: {"productos": 0, "con_dudosos": 0, "candidatos": 0, "usd": 0.0} for t in TANDAS}
    for f in filas:
        t = salida[f.get("tanda") or 3]
        t["productos"] += 1
        n = len(_dudosos(f, vistos, resueltos))
        if n:
            t["con_dudosos"] += 1
            t["candidatos"] += n
            t["usd"] += costo_estimado(n)
    return salida


async def _mirar_uno(fila: dict, cat_por_sku: dict, vistos: set, resueltos: set = frozenset()) -> dict:
    from app.services import relacionados as rel
    from app.services.productos_ti import url_de_foto

    p = cat_por_sku[fila["sku"]]
    ti = rel.ti_como_dict(p)
    dudosos = _dudosos(fila, vistos, resueltos)
    links = await asyncio.gather(*(rel.foto_de_publicacion(c["url"], c.get("sku"), c["nombre"]) for c in dudosos))
    fotos = await asyncio.gather(
        rel.miniatura_de(url_de_foto(p.foto, rel.FOTO_TI_PARA_IA), rel._UA_TIENDA) if p.foto else asyncio.sleep(0),
        *(rel.miniatura_para_ver(link) for link in links),
    )
    veredictos, usage = await rel.mirar_con_dona_tina(ti, fotos[0], dudosos, list(fotos[1:]))
    return {
        "sku": fila["sku"],
        "veredictos": [
            {"tienda": c["tienda"], "ref": c["ref"], "imagen": link, "foto_ti": bool(fotos[0]),
             "foto_cadena": bool(fotos[i + 1]), **((veredictos or {}).get(i) or {})}
            for i, (c, link) in enumerate(zip(dudosos, links))
        ],
        "fallo": veredictos is None,
        "usage": usage,
        "fotos": sum(1 for f in fotos[1:] if f),
    }


def _gasto(r: dict) -> float:
    from app.core.ai_pricing import estimate_cost

    return sum(float(estimate_cost(u["provider"], u["model"], u["input_tokens"], u["output_tokens"]))
               for u in r["usage"])


async def _mirar(carpeta: Path, tope_usd: float, paralelo: int, tandas: list[int] | None = None,
                 solo_estimar: bool = False) -> int:
    """Doña Tina con los dudosos, tanda por tanda (TANDAS), hasta el tope.
    Antes dice lo que costaría cada tanda; al terminar cada una, lo que costó."""
    filas = [json.loads(l) for l in (carpeta / "cruce.jsonl").open(encoding="utf-8")]
    # Se retoma por candidato: si el cruce cambió (otra regla), solo se mira
    # lo que no se miró. Lo que falló se vuelve a mirar.
    vistos, resueltos, gastado = lo_ya_mirado(carpeta)
    ruta_ia = carpeta / "ia.jsonl"
    elegidas = sorted(tandas or TANDAS)
    estimado = estimar_tandas(filas, vistos, resueltos)
    for t in elegidas:
        e = estimado[t]
        log.info("tanda %d (%s): %s productos, %s con dudosos sin mirar (%s candidatos): ~US$ %.2f",
                 t, TANDAS[t], f"{e['productos']:,}", f"{e['con_dudosos']:,}", f"{e['candidatos']:,}", e["usd"])
    log.info("todas las tandas elegidas: ~US$ %.2f (ya gastado: US$ %.3f)",
             sum(estimado[t]["usd"] for t in elegidas), gastado)
    if solo_estimar:
        return 0

    cat, _ = leer_tienda(carpeta)
    cat_por_sku = {p.sku: p for p in cat.productos}
    t0 = time.time()
    with ruta_ia.open("a", encoding="utf-8") as f:
        for t in elegidas:
            pendientes = [x for x in filas if (x.get("tanda") or 3) == t and _dudosos(x, vistos, resueltos)]
            if not pendientes:
                continue
            log.info("=== tanda %d (%s): %d productos ===", t, TANDAS[t], len(pendientes))
            al_empezar = gastado
            for i in range(0, len(pendientes), paralelo):
                if gastado >= tope_usd:
                    log.warning("tope de US$ %.2f alcanzado: quedan %d de la tanda %d sin mirar",
                                tope_usd, len(pendientes) - i, t)
                    break
                lote = pendientes[i:i + paralelo]
                resultados = await asyncio.gather(*(_mirar_uno(x, cat_por_sku, vistos, resueltos) for x in lote),
                                                  return_exceptions=True)
                for x, r in zip(lote, resultados):
                    if isinstance(r, Exception):
                        log.warning("%s: no se pudo mirar — %s", x["sku"], r)
                        continue
                    gastado += _gasto(r)
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.flush()
                log.info("  … %d de %d, US$ %.3f, %.0f s", min(i + paralelo, len(pendientes)), len(pendientes),
                         gastado, time.time() - t0)
            log.info("tanda %d (%s): US$ %.3f", t, TANDAS[t], gastado - al_empezar)
            if gastado >= tope_usd:
                break
    log.info("Doña Tina: US$ %.3f en %.0f s", gastado, time.time() - t0)
    return 0


# ── 3a. La huella de la foto (antes de Doña Tina, sin gastar) ────────────────

async def _huella_uno(fila: dict, cat_por_sku: dict, vistos: set, resueltos: set) -> dict | None:
    """Los candidatos de un producto que se pueden confirmar con la huella
    (cruce_masivo.se_confirma_con_huella): baja la foto de Tienda y la de cada
    uno, y devuelve lo que confirmó, como un veredicto más de ia.jsonl (sin
    costo). Lo que no confirma queda para Doña Tina."""
    import cruce_masivo as cm
    from app.services import relacionados as rel
    from app.services.productos_ti import url_de_foto

    p = cat_por_sku.get(fila["sku"])
    candidatos = [c for c in _dudosos(fila, vistos, resueltos) if cm.se_confirma_con_huella(c)]
    if p is None or not p.foto or not candidatos:
        return None
    foto_ti = await rel.miniatura_de(url_de_foto(p.foto, rel.FOTO_TI_PARA_IA), rel._UA_TIENDA)
    huella_ti = rel.huella_de_foto(foto_ti)
    if huella_ti is None:
        return None
    links = await asyncio.gather(*(rel.foto_de_publicacion(c["url"], c.get("sku"), c["nombre"]) for c in candidatos))
    fotos = await asyncio.gather(*(rel.miniatura_para_ver(link) for link in links))
    confirmados = cm.confirmar_con_huella(candidatos, huella_ti, [rel.huella_de_foto(f) for f in fotos])
    if not confirmados:
        return None
    return {
        "sku": fila["sku"], "huella": True, "fallo": False, "usage": [], "fotos": sum(1 for f in fotos if f),
        "veredictos": [{"tienda": candidatos[i]["tienda"], "ref": candidatos[i]["ref"], "imagen": links[i],
                        "foto_ti": True, "foto_cadena": True, **v} for i, v in confirmados.items()],
    }


async def _huellas(carpeta: Path, paralelo: int) -> int:
    """Confirma con la huella de la foto lo que se puede, antes de Doña Tina,
    y lo deja en ia.jsonl (sin costo): así «mirar» no lo paga."""
    import cruce_masivo as cm

    filas = [json.loads(l) for l in (carpeta / "cruce.jsonl").open(encoding="utf-8")]
    vistos, resueltos, _ = lo_ya_mirado(carpeta)
    # Los que ya se miraron (con o sin confirmación): si se corta, retoma.
    ruta_hechos = carpeta / "huellas_hechas.txt"
    hechos = set(ruta_hechos.read_text(encoding="utf-8").split()) if ruta_hechos.exists() else set()
    pendientes = [f for f in filas if f["sku"] not in hechos
                  and any(cm.se_confirma_con_huella(c) for c in _dudosos(f, vistos, resueltos))]
    log.info("huellas: %s productos con candidatos del mismo código, tamaño y variante (%s ya mirados)",
             f"{len(pendientes):,}", f"{len(hechos):,}")
    cat, _ = leer_tienda(carpeta)
    cat_por_sku = {p.sku: p for p in cat.productos}
    confirmados = 0
    t0 = time.time()
    with (carpeta / "ia.jsonl").open("a", encoding="utf-8") as f, ruta_hechos.open("a", encoding="utf-8") as h:
        for i in range(0, len(pendientes), paralelo):
            lote = pendientes[i:i + paralelo]
            resultados = await asyncio.gather(*(_huella_uno(x, cat_por_sku, vistos, resueltos) for x in lote),
                                              return_exceptions=True)
            for x, r in zip(lote, resultados):
                if isinstance(r, Exception):
                    log.warning("%s: huella — %s", x["sku"], r)
                elif r:
                    confirmados += len(r["veredictos"])
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            h.write("".join(x["sku"] + "\n" for x, r in zip(lote, resultados) if not isinstance(r, Exception)))
            h.flush()
            if (i // paralelo) % 50 == 0:
                log.info("  … %s de %s, %s confirmados con la huella (%.0f s)", f"{min(i + paralelo, len(pendientes)):,}",
                         f"{len(pendientes):,}", f"{confirmados:,}", time.time() - t0)
    log.info("huellas: %s candidatos confirmados sin Doña Tina en %.0f s", f"{confirmados:,}", time.time() - t0)
    return 0


def propuestas(carpeta: Path) -> int:
    """Junta el cruce y lo que dijo Doña Tina en las relaciones propuestas."""
    import cruce_masivo as cm

    ia: dict[str, dict] = {}
    ruta_ia = carpeta / "ia.jsonl"
    if ruta_ia.exists():
        for l in ruta_ia.open(encoding="utf-8"):
            r = json.loads(l)
            if not r["fallo"]:  # un producto puede tener varias tandas
                ia.setdefault(r["sku"], {"sku": r["sku"], "fallo": False, "veredictos": []})["veredictos"] += r["veredictos"]
    n = 0
    with (carpeta / "propuestas.jsonl").open("w", encoding="utf-8") as f:
        for l in (carpeta / "cruce.jsonl").open(encoding="utf-8"):
            fila = json.loads(l)
            for prop in cm.relaciones_de(fila, ia.get(fila["sku"])):
                f.write(json.dumps(prop, ensure_ascii=False) + "\n")
                n += 1
    log.info("propuestas: %d relaciones producto-cadena", n)
    return 0


# ── 5. La ficha (el número de cada cadena para cada SKU) ─────────────────────

# Ivan (07/12/2026): «la idea es que vos encuentres el número que tenga cada
# uno de los lugares… para distinguir sus propios productos y nosotros
# utilizando ese número poder relacionarlo con el SKU que tenemos de tienda
# inglesa». Una fila por SKU con el número propio de cada cadena: GDU, el
# número de producto (el mismo en Disco, Devoto y Géant); Ta-Ta, el de la
# variante (skuId, el del final del link); El Dorado, su referencia (RefId);
# FarmaShop y Botiga, su SKU; Farmacity, el skuId; San Roque, El Clon y Divino,
# el código de Fenicio (codigoCompleto); las demás, el suyo.
COLUMNAS_FICHA = ["GDU", "Ta-Ta", "ElDorado", "FarmaShop", "Botiga", "Pigalle", "LOi", "Electrohogar", "CoverCompany",
                  "Farmacity", "SanRoque", "ElClon", "Mosca", "Divino"]
TITULO_COLUMNA = {"GDU": "GDU (Disco, Devoto, Géant)", "ElDorado": "El Dorado",
                  "SanRoque": "San Roque", "ElClon": "El Clon"}
COMO_SE_CONFIRMO = {"ia": "Doña Tina con las fotos", "foto": "Mismo código y misma foto",
                    "revisar": "Para revisar", "a_mano": "A mano", "codigo": "Por código"}


def filas_de_ficha(propuestas_: list[dict]) -> list[dict]:
    """Una fila por SKU de Tienda con el número de cada cadena (y, aparte, el
    detalle de cada una). GDU va una sola vez."""
    por_sku: dict[str, dict] = {}
    for p in propuestas_:
        fila = por_sku.setdefault(p["ti_sku"], {"sku": p["ti_sku"], "nombre": p["ti_nombre"], "cadenas": {}})
        fila["cadenas"].setdefault(p["grupo"], {
            "cadena": p.get("cadena"), "codigo": p.get("id_cadena"), "nombre": p.get("nombre"), "url": p.get("url"),
            "barcode": p.get("barcode"), "como": p.get("como"), "coincidencia": p.get("coincidencia"),
        })
    return sorted(por_sku.values(), key=lambda f: (len(f["sku"]), f["sku"]))


def ficha(carpeta: Path) -> int:
    """De propuestas.jsonl, ficha.xlsx: la hoja «Ficha» (SKU, nombre y el
    número de cada cadena, como la planilla de pricing) y «Detalle» (una fila
    por SKU y cadena, con el nombre en la cadena, el link y cómo se confirmó).
    Y ficha.jsonl, lo mismo para cargar en Core Tienda (Productos Tienda
    Inglesa › «Cargar la ficha»): una línea por SKU y cadena, GDU una vez."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    props = [json.loads(l) for l in (carpeta / "propuestas.jsonl").open(encoding="utf-8") if l.strip()]
    filas = filas_de_ficha(props)
    with (carpeta / "ficha.jsonl").open("w", encoding="utf-8") as f:
        for fila in filas:
            for d in fila["cadenas"].values():
                f.write(json.dumps({
                    "ti_sku": fila["sku"], "cadena": d["cadena"], "id_cadena": d["codigo"], "nombre": d["nombre"],
                    "url": d["url"], "barcode": d.get("barcode"), "como": d.get("como"),
                    "coincidencia": d.get("coincidencia"),
                }, ensure_ascii=False) + "\n")
    cat, _ = leer_tienda(carpeta)
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Ficha"
    hoja.append(["SKU Tienda Inglesa", "Producto", "Código de barras"] + [TITULO_COLUMNA.get(c, c) for c in COLUMNAS_FICHA])
    for f in filas:
        p = cat.por_sku.get(f["sku"])
        hoja.append([f["sku"], f["nombre"], (p.gtin if p else None) or ""]
                    + [(f["cadenas"].get(c) or {}).get("codigo") or "" for c in COLUMNAS_FICHA])
    detalle = libro.create_sheet("Detalle")
    detalle.append(["SKU Tienda Inglesa", "Producto", "Cadena", "Número en la cadena", "Nombre en la cadena",
                    "Código de barras", "Cómo se confirmó", "Coincidencia", "Link"])
    for f in filas:
        for c in COLUMNAS_FICHA:
            d = f["cadenas"].get(c)
            if d:
                detalle.append([f["sku"], f["nombre"], TITULO_COLUMNA.get(c, c), d["codigo"], d["nombre"],
                                d.get("barcode") or "", COMO_SE_CONFIRMO.get(d.get("como"), d.get("como") or ""),
                                d.get("coincidencia"), d.get("url") or ""])
    for h in (hoja, detalle):
        for celda in h[1]:
            celda.font = Font(bold=True)
        h.freeze_panes = "A2"
    libro.save(carpeta / "ficha.xlsx")
    por_cadena = Counter(c for f in filas for c in f["cadenas"])
    log.info("ficha: %s SKUs con al menos una cadena; por cadena: %s", f"{len(filas):,}", dict(por_cadena))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Productos relacionados en masa (Tienda Inglesa contra las cadenas)")
    ap.add_argument("paso", choices=["bajar", "codigos", "cruzar", "huellas", "mirar", "propuestas", "ficha"])
    ap.add_argument("--dir", required=True)
    ap.add_argument("--cadenas", nargs="*", default=CADENAS)
    ap.add_argument("--muestra", type=int, default=500)
    ap.add_argument("--todos", action="store_true", help="los ~53.000, no la muestra")
    ap.add_argument("--skus", type=Path, help="cruzar estos SKUs (uno por línea), no una muestra nueva")
    ap.add_argument("--tandas", type=int, nargs="*", choices=sorted(TANDAS),
                    help="mirar solo estas tandas (1 food, 2 estandarizado, 3 el resto, 4 marca propia)")
    ap.add_argument("--estimar", action="store_true", help="solo decir lo que costaría cada tanda")
    ap.add_argument("--tope-usd", type=float, default=3.0)
    ap.add_argument("--paralelo", type=int, default=4)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    for ruidoso in ("httpx", "anthropic", "urllib3"):
        logging.getLogger(ruidoso).setLevel(logging.WARNING)
    carpeta = Path(args.dir)
    carpeta.mkdir(parents=True, exist_ok=True)
    if args.paso == "bajar":
        return bajar(carpeta, args.cadenas)
    if args.paso == "codigos":
        return codigos_de_tata(carpeta)
    if args.paso == "huellas":
        return asyncio.run(_huellas(carpeta, args.paralelo))
    if args.paso == "ficha":
        return ficha(carpeta)
    if args.paso == "cruzar":
        return cruzar(carpeta, args.muestra, args.todos, args.skus)
    if args.paso == "mirar":
        return asyncio.run(_mirar(carpeta, args.tope_usd, args.paralelo, args.tandas, args.estimar))
    return propuestas(carpeta)


if __name__ == "__main__":
    raise SystemExit(main())
