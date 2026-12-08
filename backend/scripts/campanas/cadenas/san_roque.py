"""San Roque (Fenicio, www.sanroque.com.uy) — promos y campañas activas.

Fuentes:
  * Portada: cinta superior (zona Top), carrusel principal (HomeSlider) y banners de la portada (HomeFull,
    HomeTercio...). Cada banner trae su nombre, así que se entiende sin OCR (p. ej. «ITAU 25%»).
  * Bases: /promociones (descuentos con receta, convenios, Itaú...; se descartan las secciones vencidas) y las
    páginas de bases de campañas enlazadas desde la portada (/byc-...; hoy «Navidad 2026»).
  * Bancos: bases de Santander y beneficios BROU que nombren a San Roque.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ayudas_9cadenas import (activo, banco_brou, banco_santander, bases_de_secciones, fechas, item,  # noqa: E402
                              items_fenicio, limpio, secciones, seguro, sopa, traer_html)

CADENA = "San Roque"
BASE = "https://www.sanroque.com.uy"
_HOME: dict = {}


def _home(web):
    if id(web) not in _HOME:
        _HOME[id(web)] = traer_html(web, BASE + "/") or ""
    return _HOME[id(web)]


def portada(web, hoy):
    html = _home(web)
    return items_fenicio(CADENA, html, BASE + "/", hoy) if html else []


def promociones(web, hoy):
    url = BASE + "/promociones"
    html = traer_html(web, url)
    if not html:
        return []
    s = sopa(html)
    cont = s.select_one("#main .text") or s.select_one("#main") or s.body
    return bases_de_secciones(CADENA, secciones(cont), hoy, url)


def bases_de_campania(web, hoy, url):
    """Una página de bases (/byc-...): título, vigencia, mecánica y premio."""
    html = traer_html(web, url)
    if not html:
        return []
    s = sopa(html)
    cont = s.select_one("#main .text") or s.select_one("#main") or s.body
    secs = secciones(cont)
    if not secs:
        return []
    titulo = limpio(secs[0][0]) or limpio(s.title.get_text() if s.title else "")
    por_tit = {limpio(t).upper(): c for t, c in secs}
    vig = next((c for t, c in por_tit.items() if re.search(r"VIGENCIA|PLAZO DE LA|DURACI", t)), "")
    mec = next((c for t, c in por_tit.items() if re.search(r"MEC[AÁ]NICA|C[OÓ]MO PARTICIPAR", t)), "")
    premio = next((c for t, c in por_tit.items() if re.match(r"PREMIO", t)), "")
    d, h = fechas(vig, hoy) if vig else (None, None)
    if not (d or h):
        d, h = fechas(" ".join(c for _, c in secs), hoy)
    if not activo(d, h, hoy):
        return []
    partes = [f"Vigencia: {limpio(vig)}" if vig else "", f"Mecánica: {limpio(mec)[:900]}" if mec else "",
              f"Premio: {limpio(premio)[:500]}" if premio else ""]
    texto = " ".join(p for p in partes if p) or limpio(secs[0][1])[:1500]
    resumen = f"{titulo}: {limpio(mec or secs[0][1])[:220]}" + (f" Premio: {limpio(premio)[:120]}" if premio else "")
    return [item(CADENA, "bases", titulo, texto=texto, resumen=resumen, desde=d, hasta=h,
                 vig_origen="texto" if (d or h) else "", fuente=url)]


def campanias(web, hoy):
    """Sigue los links de la portada a páginas de bases (/byc-..., /bases-...)."""
    s = sopa(_home(web))
    urls = []
    for a in s.find_all("a", href=True):
        u = urljoin(BASE + "/", a["href"])
        p = urlparse(u)
        if p.netloc.endswith("sanroque.com.uy") and re.match(r"/(byc|bases)[-_]", p.path, re.I) and u not in urls:
            urls.append(u.split("#")[0])
    out = []
    for u in urls[:6]:
        out += seguro(web, CADENA, f"bases {u}", bases_de_campania, web, hoy, u)
    return out


def recolectar(web, hoy):
    out = []
    out += seguro(web, CADENA, "portada", portada, web, hoy)
    out += seguro(web, CADENA, "bases de campañas", campanias, web, hoy)
    out += seguro(web, CADENA, "promociones", promociones, web, hoy)
    out += seguro(web, CADENA, "Santander", banco_santander, web, hoy, CADENA, r"\bsan roque\b")
    out += seguro(web, CADENA, "BROU", banco_brou, web, hoy, CADENA, "roque", r"\bsan roque\b")  # el buscador no acepta espacios
    return out
