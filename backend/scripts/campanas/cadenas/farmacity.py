"""Farmacity Uruguay (VTEX IO, www.farmacity.com.uy) — promos y campañas activas.

Fuentes (todo sale del JSON de bloques que VTEX IO trae dentro de la página; no hace falta navegador):
  * Portada: cinta superior (preHeader), carrusel principal (image-list #01) y los demás banners de la portada
    (cada imagen trae título y link puestos por Farmacity, p. ej. «Si termina el año hay ofertas + bbva 30off»).
    Se toma lo que el editor del sitio cargó («content») y no lo que dejó apagado (toggle-layout en falso).
  * Bases: /medios-de-pago (tarjetas desplegables por banco; solo las visibles) y la sección «Términos y
    condiciones de promociones vigentes» de /terminos-y-condiciones (hoy todo vencido, 2022-2023).
  * Catálogo: el PDF del folleto, solo si es del mes en curso (hoy publican el de octubre: no va).
  * Bancos: bases de Santander y beneficios BROU que nombren a Farmacity.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ayudas_9cadenas import (activo, banco_brou, banco_santander, banner, es_promo, fechas, item, limpio,  # noqa: E402
                              mes_en_nombre, nombre_de_archivo, seguro, traer_html, vigente_por_texto,
                              vtex_io_bloques, vtex_valor, vtex_visible)

CADENA = "Farmacity"
BASE = "https://www.farmacity.com.uy"
_PAGINAS: dict = {}


def _pagina(web, ruta):
    clave = (id(web), ruta)
    if clave not in _PAGINAS:
        _PAGINAS[clave] = traer_html(web, BASE + ruta) or ""
    return _PAGINAS[clave]


def _md(t: str) -> str:
    """Texto de un rich-text de VTEX (markdown sencillo) a texto plano."""
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t or "")
    t = re.sub(r"<br\s*/?>", "\n", t)
    t = re.sub(r"[#*_`>]+", " ", t)
    return limpio(t)


def _orden_bloque(clave: str) -> tuple:
    m = re.search(r"toggle-layout#(\d+)", clave)
    return (int(m.group(1)) if m else 999, clave)


def portada(web, hoy):
    html = _pagina(web, "/")
    ext = vtex_io_bloques(html)
    if not ext:
        web.log.append("Farmacity: la portada no trajo el JSON de bloques de VTEX")
        return []
    out = []
    # cinta superior (preHeader): un rich-text por mensaje
    cintas = []
    for k in sorted(ext):
        if k.startswith("store.home/") and "preHeader" in k and "rich-text" in k and vtex_visible(ext, k):
            t = _md(vtex_valor(ext[k], "text"))
            if t and es_promo(t) and t not in cintas:
                cintas.append(t)
    for i, t in enumerate(cintas, 1):
        ok, d, h = vigente_por_texto(t, hoy)
        if ok:
            out.append(item(CADENA, "cinta", t, texto=t, resumen=t, desde=d, hasta=h,
                            vig_origen="texto" if (d or h) else "", fuente=BASE + "/",
                            posicion=f"Cinta superior {i}/{len(cintas)}", orden=50 + i))
    listas = [k for k in ext if k.startswith("store.home/")
              and "list-context.image-list" in k.split("/")[-1] and vtex_visible(ext, k)
              and not re.search(r"nuestra-empresa|footer|menu", k)]
    k_banner = 0
    for n, k in enumerate(sorted(listas, key=_orden_bloque)):
        imgs = []
        for im in vtex_valor(ext[k], "images") or []:
            link = ((im.get("link") or {}).get("url") or "").strip()
            if not im.get("image") or "/en-construccion" in link:
                continue
            titulo = limpio(im.get("title") or im.get("description") or "")
            if titulo.lower() == "description":
                titulo = ""
            titulo = re.sub(r"\s*-\s*ver m[aá]s\s*$", "", titulo, flags=re.I)
            imgs.append({"titulo": titulo, "link": urljoin(BASE + "/", link) if link and link != "#" else "",
                         "imagen": im["image"]})
        if not imgs:
            continue
        principal = "#01-" in k.split("/")[1] if len(k.split("/")) > 1 else False
        for i, x in enumerate(imgs, 1):
            if principal:
                pos, orden = f"Carrusel principal {i}/{len(imgs)}", i
            else:
                k_banner += 1
                pos, orden = f"Banner de portada {k_banner}", 100 + k_banner
            out.append(banner(CADENA, x["titulo"], imagen=x["imagen"], link=x["link"], posicion=pos, orden=orden,
                              fuente=BASE + "/"))
    # folleto / catálogo en PDF: solo si es del mes
    for u in set(re.findall(r"https?:[^\"'\s]+?\.pdf", html.replace("\\u002F", "/"))):
        if "catalogo" not in u.lower():
            continue
        mes = mes_en_nombre(nombre_de_archivo(u))
        if mes == hoy.month:
            out.append(item(CADENA, "catalogo", f"Catálogo {nombre_de_archivo(u)}", fuente=u, link=u,
                            posicion="Catálogo (PDF)", orden=300))
        else:
            web.log.append(f"Farmacity: el catálogo publicado no es de este mes ({nombre_de_archivo(u)}); no se toma")
    return out


def medios_de_pago(web, hoy):
    url = BASE + "/medios-de-pago"
    ext = vtex_io_bloques(_pagina(web, "/medios-de-pago"))
    tarjetas: dict[str, list[str]] = {}
    titulos: dict[str, str] = {}
    for k, b in ext.items():
        if not k.startswith("store.custom#medios/") or "rich-text" not in k or not vtex_visible(ext, k):
            continue
        t = _md(vtex_valor(b, "text"))
        if not t:
            continue
        m = re.match(r"(.*?/toggle-layout#content-\d+[^/]*)/", k)
        if m and "disclosure-content" in k:
            tarjetas.setdefault(m.group(1), []).append(t)
            continue
        m = re.match(r"(.*?/disclosure-layout#[^/]+)/disclosure-trigger", k)
        if m:
            titulos[m.group(1)] = t
    out, vistos = [], set()
    for grupo, textos in tarjetas.items():
        cuerpo = " ".join(textos[1:]) if len(textos) > 1 else textos[0]
        encabezado = textos[0] if len(textos) > 1 else ""
        card = next((v for p, v in titulos.items() if grupo.startswith(p)), "")
        todo = f"{encabezado} {cuerpo}"
        if not es_promo(todo) or cuerpo in vistos:
            continue
        vistos.add(cuerpo)
        d, h = fechas(cuerpo, hoy)
        if not activo(d, h, hoy):
            continue
        titulo = (encabezado or card).rstrip(". ")
        out.append(item(CADENA, "bases", titulo, texto=cuerpo, resumen=f"{titulo}: {cuerpo[:300]}", desde=d, hasta=h,
                        vig_origen="texto" if (d or h) else "", fuente=url,
                        nota="" if (d or h) else "Condición permanente (sin fechas)"))
    return out


def terminos(web, hoy):
    url = BASE + "/terminos-y-condiciones"
    ext = vtex_io_bloques(_pagina(web, "/terminos-y-condiciones"))
    out = []
    for k, b in ext.items():
        if "disclosure-trigger" not in k or "rich-text" not in k:
            continue
        if not re.search(r"promociones vigentes", _md(vtex_valor(b, "text")), re.I):
            continue
        base_k = k.split("/disclosure-trigger")[0]
        for k2, b2 in ext.items():
            if k2.startswith(base_k + "/disclosure-content") and "rich-text" in k2:
                for par in re.split(r"\n\s*\n", vtex_valor(b2, "text") or ""):
                    t = _md(par)
                    if not t or not es_promo(t):
                        continue
                    d, h = fechas(t, hoy)
                    if not (d or h) or not activo(d, h, hoy):
                        continue  # sin fecha o vencida (hoy están todas vencidas)
                    titulo = t.split(":")[0][:80] if ":" in t[:60] else t[:80]
                    out.append(item(CADENA, "bases", titulo, texto=t, resumen=t[:300], desde=d, hasta=h,
                                    vig_origen="texto", fuente=url))
    return out


def recolectar(web, hoy):
    out = []
    out += seguro(web, CADENA, "portada", portada, web, hoy)
    out += seguro(web, CADENA, "medios de pago", medios_de_pago, web, hoy)
    out += seguro(web, CADENA, "términos", terminos, web, hoy)
    out += seguro(web, CADENA, "Santander", banco_santander, web, hoy, CADENA, r"\bfarmacity\b")
    out += seguro(web, CADENA, "BROU", banco_brou, web, hoy, CADENA, "farmacity", r"\bfarmacity\b")
    return out
