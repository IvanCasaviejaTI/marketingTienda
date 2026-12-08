"""FarmaShop (Magento 2, tienda.farmashop.com.uy) — promos y campañas activas.

Fuentes:
  * Portada: cinta de texto de arriba (slider de PageBuilder sin imágenes), carrusel principal
    (slider «slider-home»: nombre del slide, imagen y link), carrusel «Promociones» y banners secundarios.
    De cada slide del carrusel principal se lee el texto de su página de campaña (ej. /4sale:
    «50% OFF en toda la línea Umbrella hoy de 19 a 23hs»).
  * Bases: /bases-y-condiciones. No tiene bases por campaña: solo las del programa (Descuento
    Santander Farmacard, Farmacard, Gift Card, Compra recurrente). Se toma la de Santander.
  * Bancos: bases de Santander que nombran a Farmashop y beneficios BROU.
Sin login ni carrito. Botiga (mismo grupo) usa este mismo código con otra dirección.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ayudas_9cadenas import (activo, banco_brou, banco_santander, banner, fechas, imagenes_con_link,  # noqa: E402
                              item, limpio, magento_sliders, pb_ocultos, seguro, sopa, texto_landing_magento,
                              traer_html, vigente_por_texto)

CADENA = "FarmaShop"
BASE = "https://tienda.farmashop.com.uy"


def portada(web, hoy, cadena, base, leer_landings=True):
    html = traer_html(web, base + "/")
    if not html:
        return []
    s, ocultos = sopa(html), pb_ocultos(html)
    out = []
    sliders = magento_sliders(s, base + "/", ocultos)
    principal = next((x for x in sliders if "slider-home" in x["clases"]), None)
    # cinta de arriba: slider de solo texto («HOY: 4SALE Umbrella con 50%»)
    for c in [x for x in sliders if x is not principal and not any(sl["imagen"] for sl in x["slides"])][:1]:
        sl = [x for x in c["slides"] if x["texto"]]
        for i, x in enumerate(sl, 1):
            ok, d, h = vigente_por_texto(x["texto"], hoy)
            if ok:
                out.append(banner(cadena, x["texto"], link=x["link"], posicion=f"Cinta superior {i}/{len(sl)}",
                                  orden=50 + i, fuente=base + "/", texto=x["texto"], desde=d, hasta=h, tipo="cinta"))
    # carrusel principal
    if principal is not None:
        sl = [x for x in principal["slides"] if x["imagen"]]
        for i, x in enumerate(sl, 1):
            texto = ""
            if leer_landings and x["link"] and urlparse(x["link"]).netloc == urlparse(base).netloc:
                texto = seguro(web, cadena, f"landing {x['link']}", lambda u=x["link"]: [texto_landing_magento(web, u)])
                texto = texto[0] if texto else ""
            ok, d, h = vigente_por_texto(texto, hoy)
            if not ok:
                continue
            out.append(banner(cadena, x["nombre"], imagen=x["imagen"], link=x["link"], texto=texto,
                              posicion=f"Carrusel principal {i}/{len(sl)}", orden=i, fuente=base + "/",
                              desde=d, hasta=h))
    # carrusel «Promociones» (también está en /ofertas-vigentes)
    promos = s.select("#main-promo-carousel .item")
    vistos = set()
    k = 0
    for x in promos:
        a, img = x.find("a"), x.find("img")
        if a is None or img is None or a.get("href") in vistos:
            continue
        vistos.add(a.get("href"))
        k += 1
        titulo = limpio(img.get("alt")) or limpio(x.get("data-title"))
        out.append(banner(cadena, titulo, imagen=img.get("src") or "", link=a.get("href"),
                          posicion=f"Carrusel de promociones {k}/{len(promos)}", orden=200 + k, fuente=base + "/"))
    # banners secundarios y terciarios
    k = 0
    vistos = set()
    for caja in s.select('[class*="secondary-banner"], [class*="terciary-banner"]'):
        for b in imagenes_con_link(caja, base + "/", ocultos, excluir=re.compile(r"product|modal|footer", re.I)):
            if b["link"] in vistos:
                continue
            vistos.add(b["link"])
            k += 1
            out.append(banner(cadena, b["titulo"], imagen=b["imagen"], link=b["link"],
                              posicion=f"Banner de portada {k}", orden=100 + k, fuente=base + "/"))
    return out


def bases_santander_farmacard(web, hoy, cadena, base):
    """El «Descuento Santander Farmacard» de /bases-y-condiciones (programa permanente, sin fecha)."""
    url = base + "/bases-y-condiciones"
    html = traer_html(web, url)
    if not html:
        return []
    s = sopa(html)
    main = s.select_one("#maincontent") or s.body
    lineas = []
    for caja in main.select("div.item.content"):
        # el texto propio de cada pestaña del acordeón (sin los acordeones de adentro)
        propio = [str(t) for t in caja.find_all(string=True)
                  if t.find_parent("div", class_="item") is caja and t.strip()]
        txt = "\n".join(limpio(x) for x in propio)
        bajo = txt.lower()
        # las pestañas de Santander (Aplicación, Consideraciones, Descuento Santander Farmacard); no las
        # del programa Farmacard ni la Gift Card, que nombran a Santander de pasada
        if bajo.count("santander") >= 2 and len(txt) < 5000 and "gift card" not in bajo:
            lineas += [x for x in txt.split("\n") if x and x not in lineas]
    texto = "\n".join(lineas)
    if not texto:
        return []
    lineas = [limpio(x) for x in texto.split("\n")]
    claves = ([x for x in lineas if re.search(r"martes|jueves|domingo", x, re.I)] +
              [x for x in lineas if re.search(r"no superar|tope m[aá]ximo", x, re.I)] +
              [x for x in lineas if re.search(r"\d\s?%", x)])
    claves = list(dict.fromkeys(claves))[:4]
    d, h = fechas(texto, hoy) if re.search(r"vigen|v[aá]lid", texto, re.I) else (None, None)
    if not activo(d, h, hoy):
        return []
    return [item(cadena, "bases", "Descuento Santander Farmacard", texto=limpio(texto),
                 resumen="Descuento Santander Farmacard: " + " ".join(claves)[:420], desde=d, hasta=h,
                 vig_origen="texto" if (d or h) else "", fuente=url,
                 nota="Programa permanente (bases generales, sin campañas con fecha)")]


def recolectar_grupo(web, hoy, cadena, base, patron_banco, consulta_brou):
    out = []
    out += seguro(web, cadena, "portada", portada, web, hoy, cadena, base)
    out += seguro(web, cadena, "bases", bases_santander_farmacard, web, hoy, cadena, base)
    out += seguro(web, cadena, "Santander", banco_santander, web, hoy, cadena, patron_banco)
    out += seguro(web, cadena, "BROU", banco_brou, web, hoy, cadena, consulta_brou, patron_banco)
    return out


def recolectar(web, hoy):
    return recolectar_grupo(web, hoy, CADENA, BASE, r"\bfarmashop\b", "farmashop")
