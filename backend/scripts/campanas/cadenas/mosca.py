"""Mosca (Magento 2, www.mosca.com.uy) — promos y campañas activas.

Fuentes:
  * Portada: cinta superior (promo-bar), carrusel principal (slider de PageBuilder) y banners sueltos de la
    portada (imágenes de PageBuilder con link a promos o con nombre de promo). Lo que el sitio tiene apagado
    (display:none) no se toma. Las imágenes casi nunca tienen texto alternativo: el título sale del nombre del
    archivo y la mecánica está dentro de la imagen (hace falta OCR).
  * Bases: /promociones (una sección por promo con título en negrita). Esa página acumula promos viejas
    sin borrar, así que solo se toman las que traen fecha y están vigentes hoy.
robots.txt: no deja leer URLs con «?» (búsquedas); no se pide ninguna.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ayudas_9cadenas import (banco_brou, banco_santander, banner, bases_de_secciones, es_promo, item,  # noqa: E402
                              limpio, magento_sliders, nombre_de_archivo, oculto, pb_ocultos, secciones, seguro,
                              sopa, traer_html, vigente_por_texto)

CADENA = "Mosca"
BASE = "https://www.mosca.com.uy"
NO_BANNER = re.compile(r"button|icon|bitmap|^group|ezgif|logo", re.I)
LINK_PROMO = re.compile(r"promo|oferta|sale|descuento|black|cyber|bases", re.I)


def portada(web, hoy):
    html = traer_html(web, BASE + "/")
    if not html:
        return []
    s, ocultos = sopa(html), pb_ocultos(html)
    out = []
    # cinta superior que pasa (promo-bar): el mismo texto se repite para la animación
    cintas = []
    for sp in s.select(".promo-bar .promo-item"):
        t = limpio(sp.get_text(" "))
        if t and t not in cintas and es_promo(t):
            cintas.append(t)
    for i, t in enumerate(cintas, 1):
        ok, d, h = vigente_por_texto(t, hoy)
        if ok:
            out.append(item(CADENA, "cinta", t, texto=t, resumen=t, desde=d, hasta=h,
                            vig_origen="texto" if (d or h) else "", fuente=BASE + "/",
                            posicion=f"Cinta superior {i}/{len(cintas)}", orden=50 + i))
    main = s.select_one("#maincontent") or s.body
    sliders = magento_sliders(main, BASE + "/", ocultos)
    slides = sliders[0]["slides"] if sliders else []
    for i, x in enumerate(slides, 1):
        out.append(banner(CADENA, x["nombre"] or x["texto"], imagen=x["imagen"], link=x["link"],
                          posicion=f"Carrusel principal {i}/{len(slides)}", orden=i, fuente=BASE + "/",
                          texto=x["texto"]))
    # banners sueltos: imágenes de PageBuilder (versión escritorio)
    vistos, k = set(), 0
    for fig in main.select('[data-content-type="image"]'):
        if oculto(fig, ocultos) or fig.find_parent(attrs={"data-content-type": "slider"}):
            continue
        img = fig.select_one("img.pagebuilder-mobile-hidden") or fig.find("img")
        if img is None or not img.get("src"):
            continue
        a = img.find_parent("a")
        link = urljoin(BASE + "/", a["href"]) if a is not None and a.get("href") and a["href"] != "#" else ""
        imagen = urljoin(BASE + "/", img["src"])
        nombre = nombre_de_archivo(imagen)
        titulo = limpio(img.get("alt") or img.get("title") or "")
        pista = f"{titulo} {nombre}"
        if NO_BANNER.search(nombre) and not es_promo(pista):
            continue
        if not (es_promo(pista) or (link and LINK_PROMO.search(link)) or (link and nombre)):
            continue
        if not link and not es_promo(pista):
            continue
        clave = (link, nombre.lower())
        if clave in vistos:
            continue
        vistos.add(clave)
        k += 1
        out.append(banner(CADENA, titulo, imagen=imagen, link=link, posicion=f"Banner de portada {k}",
                          orden=100 + k, fuente=BASE + "/"))
    return out


def bases(web, hoy):
    url = BASE + "/promociones"
    html = traer_html(web, url)
    if not html:
        return []
    s = sopa(html)
    cont = s.select_one("#maincontent .column.main") or s.select_one("#maincontent") or s.body
    return bases_de_secciones(CADENA, secciones(cont), hoy, url, requiere_fecha=True)


def recolectar(web, hoy):
    out = []
    out += seguro(web, CADENA, "portada", portada, web, hoy)
    out += seguro(web, CADENA, "bases", bases, web, hoy)
    out += seguro(web, CADENA, "Santander", banco_santander, web, hoy, CADENA, r"\bmosca\b")
    out += seguro(web, CADENA, "BROU", banco_brou, web, hoy, CADENA, "mosca", r"\bmosca\b")
    return out
