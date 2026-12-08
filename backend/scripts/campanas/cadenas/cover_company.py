"""Cover Company (Shopify, covercompany.com.uy) — promos y campañas activas.

Fuentes:
  * Portada: cinta superior (topbar), aviso del carrito (envío gratis), banner principal y tarjetas del primer
    bloque de banners («Portada principal»), y el segundo bloque de banners (lanzamientos). Las grillas de
    marcas y categorías no se toman. El banner principal no trae texto (alt genérico «Cover Company»): la
    campaña se lee del nombre del archivo y del link; la mecánica, si la hay, está en la imagen (OCR).
  * Bases: Cover no publica bases de promociones; solo términos generales. De /pages/medios-de-pago sale la
    condición de cuotas sin recargo por emisor (permanente, sin fechas).
  * Bancos: beneficios BROU y bases de Santander que nombren a Cover Company (hoy no hay).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ayudas_9cadenas import (banco_brou, banco_santander, banner, es_promo, item, limpio, seguro, sopa,  # noqa: E402
                              traer_html, vigente_por_texto)

CADENA = "Cover Company"
BASE = "https://covercompany.com.uy"
GENERICO = re.compile(r"^cover company$", re.I)


def _cinta(t, hoy, posicion, orden, link=""):
    ok, d, h = vigente_por_texto(t, hoy)
    if not ok:
        return []
    return [item(CADENA, "cinta", t, texto=t, resumen=t, desde=d, hasta=h, vig_origen="texto" if (d or h) else "",
                 fuente=BASE + "/", posicion=posicion, orden=orden, link=link)]


def _tarjetas(sec) -> list[dict]:
    """Tarjetas con imagen de un bloque grid_banner: título (encabezado o aria-label), texto, link e imagen."""
    out = []
    for a in sec.select("a.card-media--link[href], a[href]"):
        img = a.find("img")
        if img is None or not img.get("src"):
            continue
        head = a.select_one(".card-media__heading, h2, h3")
        desc = a.select_one(".card-media__description, .rte, p")
        titulo = limpio(head.get_text(" ")) if head else ""
        if not titulo:
            aria = BeautifulSoup(a.get("aria-label") or "", "html.parser").get_text(" ")
            titulo = "" if GENERICO.match(limpio(aria)) else limpio(aria)
        if not titulo and not GENERICO.match(limpio(img.get("alt") or "")):
            titulo = limpio(img.get("alt") or "")
        texto = limpio(desc.get_text(" ")) if desc else ""
        if texto == titulo:
            texto = ""
        src = re.sub(r"[?&]width=\d+", "", img["src"])
        out.append({"titulo": titulo, "texto": texto, "link": urljoin(BASE + "/", a["href"]),
                    "imagen": urljoin("https:", src) if src.startswith("//") else urljoin(BASE + "/", src)})
    vistos, unicas = set(), []
    for x in out:
        if (x["link"], x["imagen"]) not in vistos:
            vistos.add((x["link"], x["imagen"]))
            unicas.append(x)
    return unicas


def portada(web, hoy):
    html = traer_html(web, BASE + "/")
    if not html:
        return []
    s = sopa(html)
    out = []
    # cinta superior: el texto del centro de la topbar (el menú repite lo mismo con links)
    cintas = []
    for p in s.select('[id*="__topbar"] .topbar__text p'):
        t = limpio(p.get_text(" "))
        if t and t != "●" and es_promo(t) and t not in cintas:
            cintas.append(t)
    for i, t in enumerate(cintas, 1):
        out += _cinta(t, hoy, f"Cinta superior {i}/{len(cintas)}", 50 + i, link=BASE + "/pages/medios-de-pago")
    # aviso fijo del carrito (umbral de envío gratis)
    carrito = s.select_one('[id*="__cart-drawer"]')
    if carrito is not None:
        for el in carrito.find_all(string=re.compile(r"env[ií]o gratis", re.I)):
            t = limpio(el.parent.get_text(" ")) if el.parent else limpio(el)
            if re.search(r"\d", t) and len(t) < 160:
                out += _cinta(t, hoy, "Aviso del carrito", 60)
                break
    bloques = s.select('[id*="__grid_banner"]')
    bloques = [b for b in bloques if not re.search(r"marca|categor|brand", b.get("id") or "", re.I)]
    if bloques:
        tarjetas = _tarjetas(bloques[0])
        for i, x in enumerate(tarjetas, 1):
            out.append(banner(CADENA, x["titulo"], imagen=x["imagen"], link=x["link"], texto=x["texto"],
                              posicion=f"Portada principal {i}/{len(tarjetas)}", orden=i, fuente=BASE + "/"))
    k = 0
    for b in bloques[1:]:
        tarjetas = _tarjetas(b)
        if len(tarjetas) > 4:  # grillas «comprá por lo que buscás» y similares: navegación, no campañas
            continue
        for x in tarjetas:
            k += 1
            out.append(banner(CADENA, x["titulo"], imagen=x["imagen"], link=x["link"], texto=x["texto"],
                              posicion=f"Banner de portada {k}", orden=100 + k, fuente=BASE + "/"))
    return out


def cuotas(web, hoy):
    url = BASE + "/pages/medios-de-pago"
    html = traer_html(web, url)
    if not html:
        return []
    s = sopa(html)
    main = s.select_one("main") or s.body
    for el in main.find_all(["p", "div", "span"]):
        t = limpio(el.get_text(" "))
        if 60 < len(t) < 600 and re.search(r"cuotas", t, re.I) and re.search(r"emisor", t, re.I) \
                and not el.find(["p", "div"]):
            return [item(CADENA, "bases", "Hasta 12 cuotas sin recargo", texto=t,
                         resumen=f"Cuotas sin recargo: {t}", fuente=url,
                         nota="Condición permanente (página Medios de pago, sin fechas)")]
    return []


def recolectar(web, hoy):
    out = []
    out += seguro(web, CADENA, "portada", portada, web, hoy)
    out += seguro(web, CADENA, "cuotas", cuotas, web, hoy)
    out += seguro(web, CADENA, "Santander", banco_santander, web, hoy, CADENA, r"\bcover company\b")
    out += seguro(web, CADENA, "BROU", banco_brou, web, hoy, CADENA, "cover", r"\bcover\b")
    return out
