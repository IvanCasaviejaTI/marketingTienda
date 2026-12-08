"""Fama (www.fama.com.uy): sitio PHP propio ("Sublime"), el mismo motor que Estación Hogar.

Portada:
  * Carrusel principal: <div id="presentacion6cont"> con un <article class="item"> por slide (imagen, alt, link).
  * Banners por posición (centro, abajo, popup...): los carga /banners/banners.php como arrays de JavaScript
    (id, imagen, link codificado, texto_alt). Se leen sin navegador. El link viene "ofuscado" para contar
    clics (banners_ctrl.php); se decodifica acá para no generar clics falsos.
Bases: /terminos-y-condiciones/ es solo garantía (hoy no hay bases de promos); igual se revisa cada día
por si aparecen promos con fecha.
Este archivo también exporta recolectar_sublime(), que usa estacion_hogar.py.
"""
from __future__ import annotations

import html as htmlmod
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _fenicio import (PROMO, absoluta, decodificar, fechas, frases_promo, permitido, pedir_html,  # noqa: E402
                      resumen_de, texto_de)
from campanas_del_dia import activo, compacto, item, limpio, sin_tildes  # noqa: E402

CADENA = "Fama"
BASE = "https://www.fama.com.uy"

NOMBRES_POS = {"centro": "Banners centrales", "centro2": "Banners centrales 2", "arriba": "Banner superior",
               "arriba2": "Banner superior 2", "abajo": "Banner inferior", "abajo2": "Banner inferior 2",
               "abajo3": "Banner inferior 3", "super": "Popup de portada"}


def decodificar_click(codigo: str, bid: str) -> str:
    """El link va como números de 3 cifras = texto XOR una clave corta que se repite. El texto empieza con
    '<id>|https://', así que la clave se deduce de ese comienzo. Si algo no cierra, devuelve ''."""
    try:
        nums = [int(codigo[i:i + 3]) for i in range(0, len(codigo) - len(codigo) % 3, 3)]
        prefijo = f"{bid}|https://"
        if len(nums) <= len(prefijo):
            return ""
        clave = [nums[i] ^ ord(c) for i, c in enumerate(prefijo)]
        periodo = next((p for p in range(1, len(clave) - 2) if all(clave[i] == clave[i % p] for i in range(len(clave)))),
                       None)
        if periodo is None:
            return ""
        texto = "".join(chr(n ^ clave[i % periodo]) for i, n in enumerate(nums))
        url = texto.split("|", 1)[1] if texto.startswith(f"{bid}|http") else ""
        return url if re.fullmatch(r"https?://[\x21-\x7e]+", url) else ""
    except (ValueError, IndexError):
        return ""


def _descriptor_imagen(src: str) -> str:
    nombre = Path(urlparse(src).path).stem
    nombre = re.sub(r"[-_]\d+(-\d+)?$", "", nombre)
    return "" if re.fullmatch(r"(presentaciones|filename)\d*(_\d+)?", nombre) else nombre.replace("-", " ")


GENERICAS = {"catalogo", "productos", "fama", "estacionhogar", "on", "off", "index.php"}


def destino(link: str) -> str:
    """Adónde lleva el banner, en palabras: 'sony parlante portatil ult tower srs ult500', 'outlet', 'búsqueda zanella'."""
    if not link:
        return ""
    u = urlparse(link)
    busq = parse_qs(u.query).get("buscar")
    if busq:
        return f"búsqueda {busq[0]}"
    partes = [x for x in u.path.strip("/").split("/") if x and x.lower() not in GENERICAS and not x.endswith(".php")]
    if not partes:
        return ""
    return re.sub(r"-(eh|fa)?\d{5,}$|-[a-z]{2}\d{6}$", "", partes[-1], flags=re.I).replace("-", " ")


def _nota(alt: str, link: str, dest: str) -> str:
    if not alt:
        return "La imagen no trae texto: ver la imagen (o el OCR)" + (f"; lleva a: {dest}" if dest else "")
    palabras = [w for w in re.findall(r"\w{4,}", sin_tildes(alt).lower())]
    if "/catalogo/" in link and len(dest.split()) >= 3 and palabras and not any(w in sin_tildes(dest).lower()
                                                                                 for w in palabras):
        return f"Ojo: el texto de la imagen («{alt}») no coincide con el link ({dest}): puede estar desactualizado"
    return ""


def _descriptor(*partes: str) -> str:
    """Une los textos sin repetir uno que ya está contenido en lo anterior."""
    out = ""
    for x in partes:
        x = limpio(x)
        if x and compacto(x) not in compacto(out):
            out = f"{out} {x}".strip()
    return out


def carrusel(cadena: str, base: str, soup) -> list[dict]:
    items = []
    cont = next((c for c in soup.select("div[id^=presentacion]") if (c.get("id") or "").endswith("cont")
                 and c.select("article.item img")), None)
    if cont is None:
        return items
    slides = [a for a in cont.find_all("article", class_="item") if a.find("img")]
    for i, sl in enumerate(slides, 1):
        img = sl.find("img")
        src = absoluta(base + "/", img.get("src") or img.get("data-src") or "")
        alt = limpio(img.get("alt"))
        if re.fullmatch(r"(?i)(fama|estaci[oó]n hogar|banner|imagen)?", alt):
            alt = ""
        a = sl.find("a", href=True)
        link = absoluta(base + "/", a["href"]) if a is not None else ""
        dest = destino(link)
        items.append(item(cadena, "banner", alt, imagen=src, link=link, posicion=f"Carrusel principal {i}/{len(slides)}",
                          orden=i, fuente=base + "/", descriptor=_descriptor(alt, _descriptor_imagen(src), dest),
                          nota=_nota(alt, link, dest)))
    return items


def banners_js(web, cadena: str, base: str, html: str, **kw) -> list[dict]:
    m = re.search(r"""src=["']([^"']*/banners/banners\.php\?[^"']+)""", html)
    if not m:
        return []
    url = absoluta(base + "/", htmlmod.unescape(m.group(1)))
    if not permitido(web, url, **kw):
        return []
    r = web.get(url, **kw)
    if r is None:
        return []
    js = decodificar(r)
    alts = {k: v for k, v in re.findall(r"texto_alt\[(\d+)\]\s*=\s*'((?:[^'\\]|\\.)*)'", js)}
    nombres = {k: v for k, v in re.findall(r"banner_nombres\[(\d+)\]\s*=\s*'((?:[^'\\]|\\.)*)'", js)}
    items, orden = [], 200
    posiciones = [(pos, arr) for pos, arr in re.findall(r"var banner_(\w+)\s*=\s*Array\((.+?)\);\s*(?=var |\n|$)", js)
                  if f'id="banner_{pos}"' in html]  # solo las posiciones que existen en la portada
    posiciones.sort(key=lambda x: html.index(f'id="banner_{x[0]}"'))  # en el orden en que se ven
    for pos, arr in posiciones:
        filas = re.findall(r"Array\((\d+),\s*(\d+),\s*'([^']*)',\s*'([^']*)',\s*'([^']*)',\s*(\d+),\s*(\d+),\s*(\d+)",
                           arr)
        vistos, lista = set(), []
        for bid, _tipo, img, cod, _target, _w, _h, sin_click in filas:
            if bid not in vistos:
                vistos.add(bid)
                lista.append((bid, img, cod, sin_click))
        for k, (bid, img, cod, sin_click) in enumerate(lista, 1):
            alt = limpio(htmlmod.unescape(alts.get(bid) or nombres.get(bid) or ""))
            link = "" if sin_click == "1" else decodificar_click(cod, bid)
            orden += 1
            nombre_pos = NOMBRES_POS.get(pos, f"Banner ({pos})")
            dest = destino(link)
            items.append(item(cadena, "banner", alt, imagen=absoluta(base + "/", img), link=link,
                              posicion=f"{nombre_pos} {k}/{len(lista)}" if len(lista) > 1 else nombre_pos,
                              orden=orden if pos != "super" else 90, fuente=base + "/",
                              descriptor=_descriptor(alt, dest), nota=_nota(alt, link, dest)))
    return items


def bases_sublime(web, hoy, cadena: str, url: str, **kw) -> list[dict]:
    """Páginas de condiciones del motor Sublime: texto en .contenido_sublime. Solo si hay promo con fecha vigente."""
    soup, _ = pedir_html(web, url, **kw)
    if soup is None:
        return []
    cont = soup.select_one(".contenido_sublime") or soup.select_one("main")
    texto = texto_de(cont)
    if not texto or not PROMO.search(texto):
        return []
    d, h = fechas(texto, hoy)
    if not (d or h) or not activo(d, h, hoy):
        return []
    titulo = limpio(soup.title.get_text(" ")) if soup.title else "Bases"
    return [item(cadena, "bases", titulo, texto=texto[:5000], resumen=resumen_de(titulo, texto), desde=d, hasta=h,
                 vig_origen="texto", fuente=url, link=url, descriptor=frases_promo(texto))]


def recolectar_sublime(web, hoy, cadena: str, base: str, paginas_bases=()) -> list[dict]:
    base = base.rstrip("/")
    items = []
    soup, html = pedir_html(web, base + "/")
    if soup is None:
        web.log.append(f"{cadena}: no se pudo leer la portada")
    else:
        for nombre, fn in (("carrusel", lambda: carrusel(cadena, base, soup)),
                           ("banners", lambda: banners_js(web, cadena, base, html))):
            try:
                items += fn()
            except Exception as e:
                web.log.append(f"{cadena}: ERROR en {nombre}: {type(e).__name__}: {e}")
    for url in paginas_bases:
        try:
            items += bases_sublime(web, hoy, cadena, url)
        except Exception as e:
            web.log.append(f"{cadena}: ERROR en {url}: {type(e).__name__}: {e}")
    return items


def recolectar(web, hoy):
    try:
        return recolectar_sublime(web, hoy, CADENA, BASE, paginas_bases=[BASE + "/terminos-y-condiciones/"])
    except Exception as e:
        web.log.append(f"FALLÓ {CADENA}: {type(e).__name__}: {e}")
        return []
