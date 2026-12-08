"""LOi — La Oferta Irresistible (Next.js, loi.com.uy) — promos y campañas activas.

Fuentes:
  * Portada: el carrusel principal viene como datos dentro de la página («slides»: título, link e imagen), así
    que no hace falta un navegador. Los títulos ya dicen la campaña (p. ej. «Navidad Irresistible - BROU»).
  * Bases: LOi no tiene una página pública de bases de promociones; /terminos trae los términos generales
    y su texto se carga desde una API que robots.txt no deja leer, así que no se usa.
  * Bancos: beneficios BROU (beneficios.brou.com.uy) que nombran a LOi, y bases de Santander si la nombran.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ayudas_9cadenas import banco_brou, banco_santander, banner, limpio, seguro, traer_html  # noqa: E402

CADENA = "LOi"
BASE = "https://loi.com.uy"


def slides_de(html: str) -> list[dict]:
    """El arreglo «slides» del payload de Next.js (viene con comillas escapadas dentro de un string)."""
    for texto in (html, html.replace('\\"', '"')):
        i = texto.find('"slides":[')
        if i < 0:
            continue
        try:
            arr, _ = json.JSONDecoder().raw_decode(texto, i + len('"slides":'))
        except ValueError:
            continue
        if isinstance(arr, list) and arr and isinstance(arr[0], dict):
            return arr
    return []


def portada(web, hoy):
    html = traer_html(web, BASE + "/")
    if not html:
        return []
    slides = slides_de(html)
    if not slides:
        web.log.append("LOi: no encontré el carrusel («slides») en la portada")
    out = []
    for i, x in enumerate(slides, 1):
        link = urljoin(BASE + "/", x.get("href") or "")
        link = re.sub(r"\?utm_[^#]*$", "", link)  # el link sin el rastreo de campaña
        out.append(banner(CADENA, limpio(x.get("title") or ""), imagen=x.get("image") or "", link=link,
                          posicion=f"Carrusel principal {i}/{len(slides)}", orden=i, fuente=BASE + "/"))
    return out


def recolectar(web, hoy):
    out = []
    out += seguro(web, CADENA, "portada", portada, web, hoy)
    out += seguro(web, CADENA, "BROU", banco_brou, web, hoy, CADENA, "loi", r"\bloi\b")
    out += seguro(web, CADENA, "Santander", banco_santander, web, hoy, CADENA, r"\bloi\b")
    return out
