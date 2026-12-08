"""Electrohogar (electrohogar.uy): WordPress + WooCommerce.

Qué hay (revisado el 07/12/2026):
  * Portada sin carrusel ni banners de imagen: un encabezado de texto fijo ("¡Explore nuestros recién llegados!
    ¡Grandes precios en todo!") y bloques de productos. El bloque «Promociones» (categoría «Promociones del mes»)
    es lo más parecido a una campaña: se informa como un banner de portada con sus productos.
    El bloque «Ofertas» son rebajas sueltas por producto: no se lista (solo se cuenta en la nota).
  * Sin bases ni términos: el sitio tiene solo inicio, tienda, contacto y carrito. Igual se revisa cada día la
    lista pública de páginas de WordPress por si aparece una de bases/promos.
Ojo: el sitio corta la conexión si el pedido dice ser Chrome; con el User-Agent de requests contesta bien.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _fenicio import (PAT_LEGAL, PAT_NO, PROMO_FUERTE, bases_de_pagina, pedir_html, permitido,  # noqa: E402
                      texto_de)
from campanas_del_dia import item, limpio  # noqa: E402

CADENA = "Electrohogar"
BASE = "https://electrohogar.uy"
KW = {"headers": {"User-Agent": requests.utils.default_user_agent()}}


def _bloque(soup, nombre: str):
    """(encabezado, lista de productos) del bloque de portada con ese título, o (None, None)."""
    h = soup.find(lambda t: t.name in ("h2", "h3") and "gb-headline" in (t.get("class") or [])
                  and limpio(t.get_text(" ")).lower() == nombre.lower())
    if h is None:
        return None, None
    ul = h.find_next("ul", class_="products")
    return h, ul


def _productos(ul) -> list[tuple[str, str, str]]:
    out = []
    for li in ul.find_all("li", recursive=False) if ul is not None else []:
        n = li.select_one(".woocommerce-loop-product__title")
        a = li.select_one("a.woocommerce-LoopProduct-link") or li.find("a", href=True)
        pr = li.select_one(".price ins") or li.select_one(".price")
        if n is not None:
            out.append((limpio(n.get_text(" ")), limpio(pr.get_text(" ")) if pr else "", a["href"] if a else ""))
    return out


def portada(web, hoy) -> list[dict]:
    items = []
    soup, _ = pedir_html(web, BASE + "/", **KW)
    if soup is None:
        web.log.append(f"{CADENA}: no se pudo leer la portada")
        return items
    h1 = soup.find("h1")
    if h1 is not None:
        hero = limpio(f"{h1.get_text(' ')} {texto_de(h1.find_next(['p', 'h2']))}")
        if PROMO_FUERTE.search(hero):
            items.append(item(CADENA, "cinta", hero, posicion="Encabezado de portada", orden=1, fuente=BASE + "/",
                              descriptor=hero, nota="Texto fijo de la portada"))
    _, ul_of = _bloque(soup, "Ofertas")
    n_ofertas = len(_productos(ul_of))
    h, ul = _bloque(soup, "Promociones")
    prods = _productos(ul)
    if prods:
        lista = "; ".join(f"{n} ({p})" if p else n for n, p, _ in prods)
        img = ul.find("img") if ul is not None else None
        items.append(item(
            CADENA, "banner", "Promociones del mes (bloque de productos en la portada)",
            resumen=f"{len(prods)} productos: " + "; ".join(n.title() for n, _, _ in prods[:6]),
            texto=lista, posicion="Bloque «Promociones» de la portada", orden=10, fuente=BASE + "/",
            link=BASE + "/",  # la página de la categoría contesta 403: se apunta a la portada, donde está el bloque
            imagen=(img.get("src") or "") if img is not None else "",
            descriptor="promociones del mes " + " ".join(n for n, _, _ in prods),
            nota="Sin bases ni fechas publicadas" + (f"; además hay {n_ofertas} productos rebajados en el bloque "
                                                    "«Ofertas» (descuentos sueltos, no se listan)" if n_ofertas else "")))
    elif h is None:
        web.log.append(f"{CADENA}: la portada ya no tiene el bloque «Promociones» (¿cambió el diseño?)")
    return items


def paginas_bases(web, hoy) -> list[dict]:
    """Lista pública de páginas de WordPress; si aparece una de bases/promos, se lee."""
    items = []
    url = BASE + "/wp-json/wp/v2/pages?per_page=50&_fields=slug,link"
    if not permitido(web, url, **KW):
        return items
    r = web.get(url, **KW)
    if r is None:
        return items
    try:
        paginas = r.json()
    except ValueError:
        web.log.append(f"{CADENA}: la lista de páginas no vino en JSON")
        return items
    for p in paginas if isinstance(paginas, list) else []:
        slug, link = p.get("slug") or "", p.get("link") or ""
        if not link or not PAT_LEGAL.search("/" + slug) or PAT_NO.search(slug):
            continue
        soup, _ = pedir_html(web, link, **KW)
        main = soup.select_one(".entry-content") if soup is not None else None
        if main is not None:
            titulo = limpio(soup.title.get_text(" ")) if soup.title else slug
            items += bases_de_pagina(web, hoy, CADENA, link, main, titulo_pagina=re.sub(r"\s*[–|-]\s*Electrohogar.*$",
                                                                                        "", titulo))
    return items


def recolectar(web, hoy):
    items = []
    for nombre, fn in (("portada", portada), ("bases", paginas_bases)):
        try:
            items += fn(web, hoy)
        except Exception as e:
            web.log.append(f"{CADENA}: ERROR en {nombre}: {type(e).__name__}: {e}")
    return items
