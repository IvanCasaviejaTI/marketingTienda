"""Pigalle (Magento 2, www.pigalle.com.uy) — promos y campañas activas.

Fuentes:
  * Portada: carrusel principal (Amasty Banner Slider: imagen, alt y link; se toman las versiones de
    escritorio) y banners de la portada (bloques de PageBuilder con imagen y link). Lo que el sitio tiene
    apagado (display:none de PageBuilder) no se toma.
  * Bases: /pag-info-bases-y-condiciones (una sección por promo, título en negrita, con vigencia).
  * Bancos: beneficios BROU y bases de Santander que nombren a Pigalle (hoy no hay).
robots.txt: «User-agent: *» permite todo salvo URLs con «?»; ninguna de las que se leen las tiene.
"""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ayudas_9cadenas import (banco_brou, banco_santander, banner, bases_de_secciones, imagenes_con_link,  # noqa: E402
                              limpio, oculto, pb_ocultos, secciones, seguro, sopa, traer_html)

CADENA = "Pigalle"
BASE = "https://www.pigalle.com.uy"


def portada(web, hoy):
    html = traer_html(web, BASE + "/")
    if not html:
        return []
    s, ocultos = sopa(html), pb_ocultos(html)
    out = []
    slides = []
    for b in s.select(".ambanner-item-block"):
        if b.get("data-ambanner-visible-on") == "2" or oculto(b, ocultos):  # 2 = solo celular
            continue
        img, a = b.find("img"), b.select_one("a.ambanner-link") or b.find("a")
        if img is None:
            continue
        slides.append({"titulo": limpio(img.get("alt") or (a.get("title") if a is not None else "")),
                       "link": urljoin(BASE + "/", a.get("href")) if a is not None and a.get("href") else "",
                       "imagen": urljoin(BASE + "/", img.get("src") or "")})
    for i, x in enumerate(slides, 1):
        out.append(banner(CADENA, x["titulo"], imagen=x["imagen"], link=x["link"],
                          posicion=f"Carrusel principal {i}/{len(slides)}", orden=i, fuente=BASE + "/"))
    main = s.select_one("#maincontent") or s.body
    vistos = {x["link"] for x in slides}
    k = 0
    for b in imagenes_con_link(main, BASE + "/", ocultos):
        if b["link"] in vistos and not b["titulo"]:
            continue
        vistos.add(b["link"])
        k += 1
        out.append(banner(CADENA, b["titulo"], imagen=b["imagen"], link=b["link"],
                          posicion=f"Banner de portada {k}", orden=100 + k, fuente=BASE + "/"))
    return out


def bases(web, hoy):
    url = BASE + "/pag-info-bases-y-condiciones"
    html = traer_html(web, url)
    if not html:
        return []
    s = sopa(html)
    cont = s.select_one("#ph-content") or s.select_one("#maincontent") or s.body
    return bases_de_secciones(CADENA, secciones(cont), hoy, url)


def recolectar(web, hoy):
    out = []
    out += seguro(web, CADENA, "portada", portada, web, hoy)
    out += seguro(web, CADENA, "bases", bases, web, hoy)
    out += seguro(web, CADENA, "Santander", banco_santander, web, hoy, CADENA, r"\bpigalle\b")
    out += seguro(web, CADENA, "BROU", banco_brou, web, hoy, CADENA, "pigalle", r"\bpigalle\b")
    return out
