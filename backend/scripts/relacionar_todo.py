"""La corrida masiva de productos relacionados: los ~53.000 productos de Tienda
Inglesa contra el catálogo COMPLETO de cada cadena, sin buscar de a uno.

Ivan (03/12/2026), sobre lo que pidió Santiago de pricing: «empezar ya
directamente con los 53.000 productos que tenemos de tienda inglesa… y ya
formar de una buena vez por todas las listas de monitoreo relacionadas». Y
sobre cómo: «hace todo el cruce. Doña Tina solo con los dudosos».

Cuatro pasos, cada uno con lo del anterior en disco (así una prueba no rebaja
nada):

    python scripts/relacionar_todo.py bajar  --dir D [--cadenas GDU Ta-Ta ...]
    python scripts/relacionar_todo.py cruzar --dir D [--muestra 500 | --skus F | --todos]
    python scripts/relacionar_todo.py mirar  --dir D [--tope-usd 3] [--paralelo 6]
    python scripts/relacionar_todo.py propuestas --dir D

El piloto (03/12/2026, 500 productos con stock al azar): 48 % con al menos
una cadena, 2 errores en 60 relaciones revisadas a mano, US$ 2,26 de Doña
Tina. Cruzar los 53.058 tarda 24 min; bajar las cadenas, ~22 min.

1. **bajar**: el catálogo de cada cadena con los mismos scrapers del scrapeo
   total de los lunes (scrapeo_total.py), pero UNA fila por producto: para
   saber qué producto es no hacen falta las 72 sucursales de GDU. Ta-Ta y El
   Dorado se bajan solo en Montevideo; de GDU, que da todas las sucursales en
   el mismo pedido, se queda la del precio más repetido de cada cadena
   (Disco, Devoto, Géant), como la pestaña Relacionadas
   (relacionados.agrupar). Deja `<cadena>.jsonl` en D/cadenas.
2. **cruzar**: el feed de Tienda (con stock, código de barras y sección)
   contra esos catálogos. Primero el código de barras, sin los genéricos
   (cruce_masivo.codigos_genericos); después candidatos por palabras (para
   no comparar todo contra todo) y el puntaje de la pestaña
   (relacionados.puntaje). Cada producto y cadena queda «seguro», «dudoso» o
   «nada» (cruce_masivo.clasificar). Deja D/cruce.jsonl.
3. **mirar**: Doña Tina SOLO con los dudosos, con las fotos lado a lado
   (relacionados.mirar_con_dona_tina), hasta un tope de gasto. Deja
   D/ia.jsonl; si se corta o cambia el cruce, retoma por candidato.
4. **propuestas**: junta las dos cosas en D/propuestas.jsonl: las relaciones
   propuestas (SKU de Tienda, cadena, id del producto en la cadena, link,
   nombre, precio, puntaje y cómo: «ia» si Doña Tina dijo que sí con las dos
   fotos, «revisar» si le faltó una). El código de barras nunca relaciona
   solo (Ivan, 03/12/2026). El archivo se carga en una lista desde la
   pestaña Relacionadas, «Cargar relaciones (archivo)».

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

# Las de los lunes que tienen catálogo entero. Botiga repite el de FarmaShop;
# Black Dog no existe desde el 01/12/2026.
CADENAS = ["GDU", "Ta-Ta", "ElDorado", "FarmaShop", "Pigalle", "LOi", "Electrohogar", "CoverCompany"]
# La sucursal de referencia donde la cadena tiene una por región.
REFERENCIA_TATA = "Montevideo"
REFERENCIA_ELDORADO = "eldoradouy2099"  # Montevideo

# El scrapeo total escribe la cadena como la nombra su sitio; la pestaña
# Relacionadas, como la búsqueda en vivo.
TIENDA_DE = {"El Dorado": "ElDorado", "Géant": "Geant"}


# ── 1. Bajar ─────────────────────────────────────────────────────────────────

def _salida_de_referencia():
    import scrapeo_total as st

    class DeReferencia(st.Salida):
        """Como la Salida del scrapeo total, pero una fila por producto y
        cadena: de sus sucursales, la del precio más repetido (si empatan, la
        de id más bajo), con cuántas sucursales lo tienen."""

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
                    g = self._grupos[clave] = {"precios": Counter(), "filas": {}, "sucursales": set()}
                    # Los scrapers usan `n` en sus avisos («N con precio»):
                    # acá cuenta productos desde el principio, no al cerrar.
                    self.n = len(self._grupos)
                precio = kw.get("precio")
                g["precios"][precio] += 1
                suc = str(kw.get("sucursal_id") or "")
                g["sucursales"].add(suc)
                actual = g["filas"].get(precio)
                if actual is None or suc < str(actual.get("sucursal_id") or ""):
                    g["filas"][precio] = {**kw, "cadena": tienda}
                if self._filas % 200_000 == 0:
                    log.info("  … %s filas, %s productos", f"{self._filas:,}", f"{len(self._grupos):,}")

        def cerrar(self, exito: bool = True) -> None:
            self.n = 0
            for (tienda, _), g in self._grupos.items():
                precio = g["precios"].most_common(1)[0][0]
                fila = dict(g["filas"][precio])
                fila["sucursales"] = len(g["sucursales"] - {""}) or 1
                self._f.write(json.dumps(fila, ensure_ascii=False) + "\n")
                self.n += 1
            super().cerrar(exito)

    return DeReferencia


def bajar(carpeta: Path, cadenas: list[str]) -> int:
    import scrapeo_total as st
    from app.services.scraper import eldorado_rest as eldorado
    from app.services.scraper import tata_graphql as tata

    tata.SUCURSALES = [s for s in tata.SUCURSALES if s["nombre"] == REFERENCIA_TATA]
    eldorado.SUCURSALES = [s for s in eldorado.SUCURSALES if s["id"] == REFERENCIA_ELDORADO]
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
    return 1 if fallaron else 0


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
                if not r.get("nombre") or not r.get("precio"):
                    continue
                salida.append({
                    "tienda": TIENDA_DE.get(r.get("cadena"), r.get("cadena")), "sku": r.get("sku"),
                    "nombre": r["nombre"], "marca": r.get("marca"), "barcode": r.get("barcode"),
                    "precio": r.get("precio"), "precio_lista": r.get("precio_lista"),
                    "moneda": r.get("moneda") or "UYU", "url": r.get("url"),
                    "sucursal_id": r.get("sucursal_id"), "sucursal_nombre": r.get("sucursal"),
                    "sucursales": r.get("sucursales") or 1, "categoria": r.get("categoria"),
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
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
            if n % 500 == 0:
                log.info("  … %s de %s (%.0f s)", f"{n:,}", f"{len(elegidos):,}", time.time() - t1)
    log.info("cruce: %s productos en %.0f s (%.1f ms cada uno)", f"{len(elegidos):,}", time.time() - t1,
             1000 * (time.time() - t1) / max(1, len(elegidos)))
    return 0


# ── 3. Mirar (Doña Tina, solo los dudosos) ───────────────────────────────────

def _dudosos(fila: dict, vistos: set) -> list[dict]:
    """Los candidatos dudosos de un producto que Doña Tina todavía no miró."""
    return [c for cadena in fila["cadenas"].values() if cadena["estado"] == "dudoso"
            for c in cadena["candidatos"] if (fila["sku"], c["tienda"], c["clave"]) not in vistos]


async def _mirar_uno(fila: dict, cat_por_sku: dict, vistos: set) -> dict:
    from app.services import relacionados as rel
    from app.services.productos_ti import url_de_foto

    p = cat_por_sku[fila["sku"]]
    ti = rel.ti_como_dict(p)
    dudosos = _dudosos(fila, vistos)
    links = await asyncio.gather(*(rel.foto_de_publicacion(c["url"], c.get("sku"), c["nombre"]) for c in dudosos))
    fotos = await asyncio.gather(
        rel.miniatura_de(url_de_foto(p.foto, rel.FOTO_TI_PARA_IA), rel._UA_TIENDA) if p.foto else asyncio.sleep(0),
        *(rel.miniatura_para_ver(link) for link in links),
    )
    veredictos, usage = await rel.mirar_con_dona_tina(ti, fotos[0], dudosos, list(fotos[1:]))
    return {
        "sku": fila["sku"],
        "veredictos": [
            {"tienda": c["tienda"], "clave": c["clave"], "imagen": link, "foto_ti": bool(fotos[0]),
             "foto_cadena": bool(fotos[i + 1]), **((veredictos or {}).get(i) or {})}
            for i, (c, link) in enumerate(zip(dudosos, links))
        ],
        "fallo": veredictos is None,
        "usage": usage,
        "fotos": sum(1 for f in fotos[1:] if f),
    }


async def _mirar(carpeta: Path, tope_usd: float, paralelo: int) -> int:
    from app.core.ai_pricing import estimate_cost

    cat, _ = leer_tienda(carpeta)
    cat_por_sku = {p.sku: p for p in cat.productos}
    filas = [json.loads(l) for l in (carpeta / "cruce.jsonl").open(encoding="utf-8")]
    # Se retoma por candidato: si el cruce cambió (otra regla), solo se mira
    # lo que no se miró. Lo que falló se vuelve a mirar.
    vistos: set = set()
    gastado = 0.0
    ruta_ia = carpeta / "ia.jsonl"
    if ruta_ia.exists():
        for l in ruta_ia.open(encoding="utf-8"):
            r = json.loads(l)
            for u in r["usage"]:
                gastado += float(estimate_cost(u["provider"], u["model"], u["input_tokens"], u["output_tokens"]))
            if not r["fallo"]:
                vistos |= {(r["sku"], v["tienda"], v["clave"]) for v in r["veredictos"]}
    pendientes = [f for f in filas if _dudosos(f, vistos)]
    log.info("Doña Tina: %d productos con dudosos sin mirar (%d candidatos ya mirados, US$ %.3f)",
             len(pendientes), len(vistos), gastado)
    t0 = time.time()
    with ruta_ia.open("a", encoding="utf-8") as f:
        for i in range(0, len(pendientes), paralelo):
            if gastado >= tope_usd:
                log.warning("tope de US$ %.2f alcanzado: quedan %d sin mirar", tope_usd, len(pendientes) - i)
                break
            tanda = pendientes[i:i + paralelo]
            resultados = await asyncio.gather(*(_mirar_uno(x, cat_por_sku, vistos) for x in tanda),
                                              return_exceptions=True)
            for x, r in zip(tanda, resultados):
                if isinstance(r, Exception):
                    log.warning("%s: no se pudo mirar — %s", x["sku"], r)
                    continue
                for u in r["usage"]:
                    gastado += float(estimate_cost(u["provider"], u["model"], u["input_tokens"], u["output_tokens"]))
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            log.info("  … %d de %d, US$ %.3f, %.0f s", min(i + paralelo, len(pendientes)), len(pendientes),
                     gastado, time.time() - t0)
    log.info("Doña Tina: US$ %.3f en %.0f s", gastado, time.time() - t0)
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Productos relacionados en masa (Tienda Inglesa contra las cadenas)")
    ap.add_argument("paso", choices=["bajar", "cruzar", "mirar", "propuestas"])
    ap.add_argument("--dir", required=True)
    ap.add_argument("--cadenas", nargs="*", default=CADENAS)
    ap.add_argument("--muestra", type=int, default=500)
    ap.add_argument("--todos", action="store_true", help="los ~53.000, no la muestra")
    ap.add_argument("--skus", type=Path, help="cruzar estos SKUs (uno por línea), no una muestra nueva")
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
    if args.paso == "cruzar":
        return cruzar(carpeta, args.muestra, args.todos, args.skus)
    if args.paso == "mirar":
        return asyncio.run(_mirar(carpeta, args.tope_usd, args.paralelo))
    return propuestas(carpeta)


if __name__ == "__main__":
    raise SystemExit(main())
