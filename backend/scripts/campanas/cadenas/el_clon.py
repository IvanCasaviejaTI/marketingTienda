"""El Clon (Fenicio, www.elclon.com.uy) — promos y campañas activas.

Fuentes:
  * Portada: cinta superior (zona Top, si hay), carrusel principal (HomeSlider) y banners de la portada
    (HomeGrupo, HomeMedio, HomeTercio...). Los banners traen nombre (p. ej. «Ofertas de la semana»); algunos
    vienen sin nombre y la promo está solo en la imagen (OCR).
  * Catálogo: /mailingdelmes (el folleto del mes, publicado en Issuu; el contenido es una imagen/PDF).
  * Bases: El Clon no publica bases de promociones; solo términos generales (/terminos-condiciones).
  * Bancos: bases de Santander y beneficios BROU que nombren a El Clon.
El servidor de El Clon es lento: si no contesta, se anota el aviso y se sigue.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ayudas_9cadenas import (banco_brou, banco_santander, item, items_fenicio, limpio, seguro, sopa,  # noqa: E402
                              traer_html)

CADENA = "El Clon"
BASE = "https://www.elclon.com.uy"


def portada(web, hoy):
    html = traer_html(web, BASE + "/")
    if not html:
        web.log.append("El Clon: la portada no respondió")
        return []
    return items_fenicio(CADENA, html, BASE + "/", hoy)


def mailing(web, hoy):
    url = BASE + "/mailingdelmes"
    html = traer_html(web, url)
    if not html:
        return []
    s = sopa(html)
    h1 = s.select_one("h1")
    titulo = limpio(h1.get_text(" ")) if h1 else "Mailing del mes"
    m = re.search(r"issuu\.com/embed\.html\?d=([\w\-]+)&(?:amp;)?u=([\w\-]+)", html)
    link = f"https://issuu.com/{m.group(2)}/docs/{m.group(1)}" if m else url
    return [item(CADENA, "catalogo", titulo, texto=f"{titulo} (folleto del mes en Issuu)",
                 resumen=f"{titulo}: folleto del mes publicado en Issuu", fuente=url, link=link,
                 posicion="Mailing del mes", orden=300,
                 nota="El folleto está en Issuu (imágenes): las ofertas no se leen sin OCR")]


def recolectar(web, hoy):
    out = []
    out += seguro(web, CADENA, "portada", portada, web, hoy)
    out += seguro(web, CADENA, "mailing", mailing, web, hoy)
    out += seguro(web, CADENA, "Santander", banco_santander, web, hoy, CADENA, r"\bel clon\b")
    out += seguro(web, CADENA, "BROU", banco_brou, web, hoy, CADENA, "clon", r"\bel clon\b")  # el buscador no acepta espacios
    return out
