"""Ayudas compartidas por los colectores de FarmaShop, Botiga, Pigalle, LOi, Cover Company, Farmacity,
San Roque, El Clon y Mosca. No es un colector (el nombre empieza con _ y el programa lo saltea).

Todo pasa por traer(): respeta el robots.txt de cada sitio (reglas de «User-agent: *», con * y $)
y usa web.get() del prototipo, que hace la pausa entre pedidos al mismo sitio.
"""
from __future__ import annotations

import datetime as dt
import difflib
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlparse

AQUI = Path(__file__).resolve().parent
for _p in (AQUI, AQUI.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from bs4 import BeautifulSoup  # noqa: E402

from campanas_del_dia import activo, item, limpio, rango_fechas  # noqa: E402,F401

# --------------------------------------------------------------------------- texto


def sin_tildes(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))


def norma(s: str) -> str:
    return re.sub(r"[^a-z0-9%]+", " ", sin_tildes(s or "").lower()).strip()


PROMO_RE = re.compile(
    r"\d\s?%|\bgratis\b|\bcuotas?\b|descuento|\boff\b|\bpromo|cup[oó]n|\b\d\s?x\s?\d\b|\b2(da|°|a)\b|"
    r"segunda unidad|black|cyber|navidad|\bsale\b|sorteo|ahorr|reintegro|bonific|liquidaci|"
    r"precio especial|ofertas?\b|regal|hot ?sale|outlet|beneficio|\bmenos\b", re.I)


def es_promo(texto: str) -> bool:
    return bool(PROMO_RE.search(texto or ""))


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "setiembre",
         "septiembre", "octubre", "noviembre", "diciembre"]
NUM_MES = {m: i for i, m in enumerate(MESES[:8], 1)} | {"setiembre": 9, "septiembre": 9, "octubre": 10,
                                                         "noviembre": 11, "diciembre": 12}


def arreglar_meses(t: str) -> str:
    """«27 de novimebre de 2026» -> «27 de noviembre de 2026» (las bases tienen errores de tipeo)."""
    def fix(m):
        w = m.group(1)
        if sin_tildes(w.lower()) in NUM_MES:
            return m.group(0)
        c = difflib.get_close_matches(sin_tildes(w.lower()), MESES, n=1, cutoff=0.75)
        return c[0] if c else w
    return re.sub(r"(?<=\bde )([A-Za-zÁÉÍÓÚáéíóú]{4,11})(?= del? \d{4}\b| \d{4}\b)", fix, t or "")


CLAVES_VIG = re.compile(r"vigen|v[aá]lid|desde el|hasta el|\bdel \d|comenzar|finalizar|plazo|per[ií]odo|"
                        r"a partir|\bdurante\b|\bhoy\b", re.I)


VIG_FUERTE = re.compile(r"vigen|v[aá]lid|desde el|hasta el|a partir", re.I)


def _sin_direcciones(t: str, hoy: dt.date) -> str:
    """Saca «18 de Julio 1578» (una dirección, no una fecha) y años que no pueden ser de una promo."""
    def fix(m):
        y = int(m.group(1))
        return m.group(0) if hoy.year - 6 <= y <= hoy.year + 3 else " "
    t = re.sub(r"\b\d{1,2} de [A-Za-zÁÉÍÓÚáéíóú]+\s+(?:de\s+|del\s+)?(\d{3,5})\b", fix, t)
    return re.sub(r"(?i)\b(av\.?|avda\.?|avenida|calle|bulevar|direcci[oó]n|ubicad[ao] en)\s+18 de julio", " ", t)


def fechas(texto: str, hoy: dt.date):
    """(desde, hasta) de un texto de bases. Mira primero las frases de vigencia (así no toma la fecha
    del sorteo, de una ley, de un RUT o de una dirección) y si no hay, todo el texto."""
    t = _sin_direcciones(arreglar_meses(limpio(texto)), hoy)
    frases = re.split(r"(?<=[.;!?])\s+(?=[A-ZÁÉÍÓÚ0-9¡•\-])", t)
    fuertes = [f for f in frases if VIG_FUERTE.search(f)]
    for f in fuertes:  # una sola frase con «desde ... hasta ...» completa manda
        d, h = rango_fechas(f, hoy)
        if d and h and d != h:
            return d, h
    fuerte = " ".join(fuertes)
    vig = " ".join(f for f in frases if CLAVES_VIG.search(f))
    for cand in (fuerte, vig, t):
        if not cand:
            continue
        d, h = rango_fechas(cand, hoy)
        if d or h:
            if d and h and d == h and re.search(r"finaliz|vence|hasta|culmina", cand, re.I) \
                    and not re.search(r"desde|comienz|a partir|\bdel \d|inicia", cand, re.I):
                d = None
            return d, h
    return None, None


def mes_en_nombre(nombre: str) -> int | None:
    n = sin_tildes(nombre or "").lower()
    for m, i in NUM_MES.items():
        if m in n:
            return i
    return None


def nombre_de_archivo(url: str) -> str:
    """Palabras útiles del nombre de una imagen: «Banner_ITAU_U_ltimos_Di_as_200x50px_9.png» -> «ITAU U ltimos Di as»."""
    stem = Path(unquote(urlparse(url or "").path)).stem
    stem = re.sub(r"___[0-9a-f]{20,}", "", stem)
    w = [x for x in re.split(r"[_\-\s.]+", stem) if x]
    fuera = re.compile(r"^(\d+(x\d+)?(px)?|desktop|mobile|movil|web|banner|banners|home|copia|img|image|"
                       r"[0-9a-f]{8,}|v\d+|final|new|nuevo|\d+x\d+px|homeslider|slider)$", re.I)
    return " ".join(x for x in w if not fuera.match(x))


def ruta_legible(link: str) -> str:
    p = unquote(urlparse(link or "").path).strip("/")
    p = re.sub(r"\.html?$", "", p)
    return re.sub(r"[/_\-]+", " ", p)


def abs_url(u: str, base: str = "https://") -> str:
    if not u:
        return ""
    if u.startswith("//"):
        return "https:" + u
    return urljoin(base, u)


# --------------------------------------------------------------------------- red (robots.txt)

_ROBOTS: dict[str, list[tuple[str, bool]]] = {}


def _reglas_robots(web, base: str) -> list[tuple[str, bool]]:
    if base in _ROBOTS:
        return _ROBOTS[base]
    reglas: list[tuple[str, bool]] = []
    n = len(web.log)
    r = web.get(base + "/robots.txt")
    if r is None or "text/html" in (r.headers.get("content-type") or ""):
        del web.log[n:]  # sin robots.txt (404): todo permitido; no es un problema para avisar
    else:
        agentes, en_reglas, aplica = [], False, False
        for linea in r.text.splitlines():
            linea = linea.split("#", 1)[0].strip()
            if ":" not in linea:
                continue
            k, v = (x.strip() for x in linea.split(":", 1))
            k = k.lower()
            if k == "user-agent":
                if en_reglas:
                    agentes, en_reglas = [], False
                agentes.append(v.lower())
                aplica = "*" in agentes
            elif k in ("allow", "disallow"):
                en_reglas = True
                if aplica and v:
                    reglas.append((v, k == "allow"))
    _ROBOTS[base] = reglas
    return reglas


def permitido(web, url: str) -> bool:
    u = urlparse(url)
    reglas = _reglas_robots(web, f"{u.scheme}://{u.netloc}")
    ruta = (u.path or "/") + (("?" + u.query) if u.query else "")
    mejor = None
    for patron, allow in reglas:
        rx = "^" + re.escape(patron).replace(r"\*", ".*")
        if rx.endswith(r"\$"):
            rx = rx[:-2] + "$"
        if re.match(rx, ruta):
            if mejor is None or len(patron) > mejor[0] or (len(patron) == mejor[0] and allow):
                mejor = (len(patron), allow)
    return True if mejor is None else mejor[1]


def traer(web, url: str, **kw):
    if not permitido(web, url):
        web.log.append(f"robots.txt no deja leer {url}: se saltea")
        return None
    return web.get(url, **kw)


def traer_html(web, url: str) -> str | None:
    r = traer(web, url)
    if r is None:
        return None
    r.encoding = r.encoding if (r.encoding or "").lower() not in ("iso-8859-1", "") else "utf-8"
    return r.text


def sopa(html: str) -> BeautifulSoup:
    return BeautifulSoup(html or "", "lxml")


def seguro(web, cadena: str, etiqueta: str, fn, *a, **kw) -> list:
    """Corre una fuente; si se rompe, lo anota en web.log y sigue con las demás."""
    try:
        return list(fn(*a, **kw) or [])
    except Exception as e:  # una página rota no corta el colector
        web.log.append(f"FALLÓ {cadena} ({etiqueta}): {type(e).__name__}: {e}")
        return []


# --------------------------------------------------------------------------- items


def banner(cadena, titulo, *, imagen="", link="", posicion="", orden=999, fuente="", nota="", texto="",
           desde=None, hasta=None, tipo="banner"):
    titulo = limpio(titulo)
    desc = limpio(f"{titulo} {ruta_legible(link)} {nombre_de_archivo(imagen)}")
    return item(cadena, tipo, titulo, imagen=imagen, link=link, posicion=posicion, orden=orden, fuente=fuente,
                descriptor=desc, nota=nota, texto=limpio(texto), resumen=limpio(texto)[:300] if texto else "",
                desde=desde, hasta=hasta, vig_origen="texto" if (desde or hasta) else "")


def vigente_por_texto(texto: str, hoy: dt.date):
    """Para banners y cintas: si el texto trae fechas y ya vencieron, no va. Devuelve (ok, desde, hasta)."""
    d, h = fechas(texto, hoy) if re.search(r"\d", texto or "") else (None, None)
    return activo(d, h, hoy), d, h


TITULOS_GENERICOS = re.compile(r"^(promociones|bases y condiciones|t[eé]rminos y condiciones|condiciones generales"
                               r"|bases|legales?)\s*:?$", re.I)


BENEFICIO = re.compile(r"\d\s?%|\b\d\s?x\s?\d\b|gratis|cuotas|reintegro|2(da|°) unidad", re.I)


def bases_de_secciones(cadena, secciones, hoy, fuente, requiere_fecha=False, nota=""):
    """Una fila «bases» por sección con promo; solo las activas hoy."""
    out = []
    for tit, cuerpo in secciones:
        tit, cuerpo = limpio(tit).rstrip(":"), limpio(cuerpo)
        partes = [p for p in tit.split(" · ") if not TITULOS_GENERICOS.match(p.strip())]
        tit = " · ".join(partes) if partes else tit  # «Promociones · 25% OFF Itaú» -> «25% OFF Itaú»
        if not cuerpo or TITULOS_GENERICOS.match(tit or "") and not BENEFICIO.search(cuerpo[:400]):
            continue  # «Promociones: las fechas se indican en la comunicación...» (reglas generales)
        if not es_promo(f"{tit} {cuerpo}"):
            continue
        d, h = fechas(cuerpo, hoy)
        if not (d or h):
            d, h = fechas(tit, hoy)
        if requiere_fecha and not (d or h):
            continue
        if not activo(d, h, hoy):
            continue
        # bases legales largas (sorteos): lo esencial está al principio; el resto (horarios de locales, datos
        # personales...) confunde la lectura de días y medios de pago. El texto completo queda en la fuente.
        texto = cuerpo if len(cuerpo) <= 4000 else cuerpo[:1800].rsplit(" ", 1)[0] + " … (texto completo en la fuente)"
        out.append(item(cadena, "bases", tit or cuerpo[:80], texto=texto, resumen=f"{tit}: {cuerpo[:300]}",
                        desde=d, hasta=h, vig_origen="texto" if (d or h) else "", fuente=fuente,
                        nota=nota or ("" if (d or h) else "Sin fechas en las bases (condición permanente)")))
    return out


# --------------------------------------------------------------------------- secciones por títulos

_BLOQUES = ["p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "div", "td", "dt", "dd"]


def _todo_negrita(el) -> bool:
    total, negrita = "", ""
    for s in el.find_all(string=True):
        t = str(s)
        if not t.strip():
            continue
        total += t
        p = s.parent
        while p is not None and p is not el and p.name not in ("strong", "b"):
            p = p.parent
        if p is not None and p.name in ("strong", "b"):
            negrita += t
    return bool(negrita.strip()) and norma(negrita) == norma(total)


def secciones(contenedor, tags_titulo=(), max_titulo=160) -> list[tuple[str, str]]:
    """Corta un texto legal en (título, cuerpo). Título = bloque todo en negrita (o un h2/h3 si se pide)."""
    out: list[list[str]] = []
    if contenedor is None:
        return []
    for el in contenedor.find_all(_BLOQUES):
        if el.find(_BLOQUES + ["table", "ul", "ol", "section", "article"]):
            continue
        txt = limpio(el.get_text(" "))
        if not txt:
            continue
        es_tit = len(txt) <= max_titulo and (_todo_negrita(el) or (el.name in tags_titulo and len(txt) <= 100))
        if es_tit:
            if out and not out[-1][1]:
                out[-1][0] = limpio(f"{out[-1][0]} · {txt}")
            else:
                out.append([txt, ""])
        else:
            if not out:
                out.append(["", ""])
            out[-1][1] = limpio(f"{out[-1][1]} {txt}")
    return [(a, b) for a, b in out]


# --------------------------------------------------------------------------- Magento 2 (PageBuilder)


def pb_ocultos(html: str) -> set[str]:
    """data-pb-style de PageBuilder con display:none en escritorio (lo que el sitio tiene apagado)."""
    css = " ".join(re.findall(r"<style[^>]*>(.*?)</style>", html or "", re.S))
    css = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", " ", css)
    out = set()
    for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if re.search(r"display\s*:\s*none", decl):
            out.update(re.findall(r"data-pb-style=([A-Z0-9]+)", sel))
    return out


def oculto(el, ocultos: set[str]) -> bool:
    p = el
    while p is not None and getattr(p, "get", None):
        if p.get("data-pb-style") in ocultos:
            return True
        p = p.parent
    return False


def magento_sliders(s: BeautifulSoup, base: str, ocultos: set[str]) -> list[dict]:
    out = []
    for sl in s.select('[data-content-type="slider"]'):
        if oculto(sl, ocultos):
            continue
        slides = []
        for x in sl.select('[data-content-type="slide"]'):
            if oculto(x, ocultos):
                continue
            a = x.find("a")
            href = urljoin(base, a.get("href")) if a is not None and a.get("href") else ""
            img = ""
            w = x.select_one("[data-background-images]")
            if w is not None:
                raw = (w.get("data-background-images") or "").replace('\\"', '"').strip()
                try:
                    j = json.loads(raw) if raw not in ("", "{}") else {}
                except ValueError:
                    j = {}
                img = j.get("desktop_image") or j.get("mobile_image") or ""
            if not img:
                im = x.find("img")
                img = (im.get("src") or "") if im is not None else ""
            slides.append({"nombre": limpio(x.get("data-slide-name")), "link": href, "imagen": abs_url(img, base),
                           "texto": limpio(x.get_text(" "))})
        out.append({"clases": " ".join(sl.get("class") or []), "slides": slides})
    return out


FUERA_CLASES = re.compile(r"product|brand|marca|categor|blog|footer|logo|icon|modal|menu|navigation|nav-|"
                          r"slider|carousel|header|payment|pago|social|award|minicart", re.I)


def imagenes_con_link(raiz, base: str, ocultos: set[str], excluir=FUERA_CLASES) -> list[dict]:
    """Banners sueltos (imagen con link) en orden de aparición, sin duplicar escritorio/celular."""
    out, vistos = [], set()
    for img in raiz.find_all("img"):
        a = img.find_parent("a")
        if a is None or not a.get("href") or oculto(img, ocultos):
            continue
        clases, p = "", img.parent
        while p is not None and p is not raiz:  # solo hasta el contenedor (el body trae clases de página)
            clases += " " + " ".join(p.get("class") or []) + " " + (p.get("id") or "")
            p = p.parent
        if excluir.search(clases) or "pagebuilder-mobile-only" in (img.get("class") or []):
            continue
        src = img.get("data-src") or img.get("data-original") or img.get("src") or ""
        if not src or src.startswith("data:") or re.search(r"\.svg|facebook\.com|pixel|logo|icon", src, re.I):
            continue
        href = urljoin(base, a.get("href"))
        alt = limpio(img.get("alt") or img.get("title") or a.get("title") or "")
        clave = (href, alt) if alt else (href, nombre_de_archivo(src)[:20])
        if clave in vistos or (href, "") in vistos:
            continue
        vistos.add(clave)
        out.append({"titulo": alt, "link": href, "imagen": abs_url(src, base)})
    return out


def texto_landing_magento(web, url: str, maximo: int = 400) -> str:
    """El texto de promo de una página de campaña de Magento (sin la grilla de productos)."""
    html = traer_html(web, url)
    if not html:
        return ""
    s = sopa(html)
    main = s.select_one("#maincontent") or s.body
    if main is None:
        return ""
    ocultos = pb_ocultos(html)
    textos = []
    fuera = re.compile(r"product|footer|slider")
    for b in main.select('[data-content-type="text"], .category-description, .cms-content'):
        if oculto(b, ocultos):
            continue
        p, malo = b.parent, False
        while p is not None and p is not main:  # solo dentro del contenido (el body dice «page-products»)
            if fuera.search(" ".join(p.get("class") or [])):
                malo = True
                break
            p = p.parent
        if malo:
            continue
        t = limpio(b.get_text(" "))
        if t and es_promo(t) and t not in textos:
            textos.append(t)
    return limpio(" ".join(textos))[:maximo]


# --------------------------------------------------------------------------- Fenicio

AREAS_FUERA = re.compile(r"categor|blog|marca|titul|title|footer|popup|newsletter|redes|instagram|app|ayuda",
                         re.I)
AVISOS_NO_PROMO = re.compile(r"ayuda|ll[aá]manos|whatsapp|0800|horario|atenci[oó]n al cliente", re.I)


def fenicio_banners(html: str, base: str) -> list[dict]:
    s = sopa(html)
    out, vistos = [], set()
    for b in s.select("div.banner[data-area]"):
        area, bid = b.get("data-area") or "", b.get("data-id") or ""
        if (area, bid) in vistos:  # el carrusel clona slides
            continue
        vistos.add((area, bid))
        a = b.find("a")
        lab = limpio(a.get("data-track-label")) if a is not None else ""
        h = (a.get("href") or "").strip() if a is not None else ""
        href = urljoin(base, h) if h and not h.startswith(("tel:", "javascript", "#", "mailto:")) else ""
        so, img = b.select_one("source[srcset]"), b.find("img")
        src = so.get("srcset").split()[0] if so is not None else ((img.get("src") or img.get("data-src") or "")
                                                                   if img is not None else "")
        txt = limpio(b.get_text(" "))
        out.append({"area": area, "id": bid, "titulo": lab or txt or (limpio(img.get("alt")) if img is not None else ""),
                    "link": href, "imagen": abs_url(src, base), "texto": txt})
    return out


def items_fenicio(cadena: str, html: str, base: str, hoy: dt.date) -> list[dict]:
    """Cintas (zona Top), carrusel principal (HomeSlider) y banners de portada de un sitio Fenicio."""
    todos = fenicio_banners(html, base)
    out = []
    cintas = [b for b in todos if b["area"].lower() == "top" and es_promo(b["titulo"])
              and not AVISOS_NO_PROMO.search(b["titulo"])]
    for i, b in enumerate(cintas, 1):
        ok, d, h = vigente_por_texto(b["titulo"], hoy)
        if ok:
            out.append(banner(cadena, b["titulo"], link=b["link"], posicion=f"Cinta superior {i}/{len(cintas)}",
                              orden=50 + i, fuente=base, texto=b["titulo"], desde=d, hasta=h, tipo="cinta"))
    slides = [b for b in todos if b["area"].lower() == "homeslider" and b["imagen"]]
    for i, b in enumerate(slides, 1):
        out.append(banner(cadena, b["titulo"], imagen=b["imagen"], link=b["link"],
                          posicion=f"Carrusel principal {i}/{len(slides)}", orden=i, fuente=base))
    k = 0
    for b in todos:
        a = b["area"]
        if a.lower() in ("top", "homeslider") or AREAS_FUERA.search(a) or not b["imagen"] or not a.lower().startswith("home"):
            continue
        k += 1
        out.append(banner(cadena, b["titulo"] if norma(b["titulo"]) != norma(a) else "", imagen=b["imagen"],
                          link=b["link"], posicion=f"Banner de portada {k}", orden=100 + k, fuente=base,
                          nota=f"Zona «{a}»"))
    return out


# --------------------------------------------------------------------------- VTEX IO


def vtex_io_bloques(html: str) -> dict:
    for m in re.finditer(r"<script[^>]*>(.*?)</script>", html or "", re.S):
        s = m.group(1).strip()
        if s.startswith('{"store.') or s.startswith('{"vtex.store'):
            try:
                return json.loads(s)
            except ValueError:
                pass
    return {}


def vtex_valor(bloque: dict, clave: str):
    """El valor que se ve: el del editor del sitio (content) si está, si no el del tema (props)."""
    c, p = bloque.get("content") or {}, bloque.get("props") or {}
    return c[clave] if clave in c else p.get(clave)


def vtex_visible(ext: dict, clave: str) -> bool:
    """Falso si algún toggle-layout de arriba está apagado (renderChildren: false)."""
    partes = clave.split("/")
    for i in range(1, len(partes) + 1):
        k = "/".join(partes[:i])
        if partes[i - 1].startswith("toggle-layout") and k in ext and vtex_valor(ext[k], "renderChildren") is False:
            return False
    return True


# --------------------------------------------------------------------------- bancos (complemento)

_CACHE: dict = {}
SANTANDER = "https://www.santander.com.uy/bases-y-condiciones-de-promociones"


def banco_santander(web, hoy: dt.date, cadena: str, patron: str) -> list[dict]:
    """Bases de promos de Santander que nombran a la cadena (la página se baja una vez por corrida)."""
    clave = ("santander", id(web))
    if clave not in _CACHE:
        html = traer_html(web, SANTANDER) or ""
        lista = []
        for it in sopa(html).select("div.accordion-item")[:300]:  # de la más nueva a la más vieja
            h, b = it.select_one(".accordion-header"), it.select_one(".accordion-body")
            if h is not None and b is not None:
                lista.append((limpio(h.get_text(" ")), b.get_text("\n", strip=True)))
        _CACHE[clave] = lista
    out = []
    for titulo, cuerpo in _CACHE[clave]:
        if not re.search(patron, norma(f"{titulo} {cuerpo[:600]}")):
            continue
        m = re.search(r"(?:Fecha|Vigencia)\s*:\s*\n?([^\n]+)", cuerpo)
        d, h = fechas(m.group(1) if m else cuerpo, hoy)
        if not (d or h) or not activo(d, h, hoy):
            continue
        b = re.search(r"Beneficio\s*:\s*\n?([^\n]+)", cuerpo)
        out.append(item(cadena, "banco", f"Santander – {titulo}", texto=limpio(cuerpo),
                        resumen=limpio(f"{titulo}: {b.group(1) if b else cuerpo[:250]}"), desde=d, hasta=h,
                        vig_origen="texto", fuente=SANTANDER, nota="Bases publicadas por Santander"))
    return out


def banco_brou(web, hoy: dt.date, cadena: str, consulta: str, patron: str) -> list[dict]:
    """Beneficios BROU (buscador público de beneficios.brou.com.uy) que nombran a la cadena."""
    from campanas_del_dia import html_a_texto
    r = traer(web, f"https://beneficios.brou.com.uy/search/{quote(consulta)}")
    if r is None:
        return []
    try:
        lista = r.json()
    except ValueError:
        return []
    out = []
    for x in lista if isinstance(lista, list) else []:
        texto = limpio(f"{x.get('headline_texto', '')}. {x.get('full_texto', '')} "
                       f"{html_a_texto(x.get('descripcion'))} {html_a_texto(x.get('condiciones'))}")
        if not re.search(patron, norma(f"{x.get('headline_texto', '')} {x.get('full_texto', '')} {x.get('slug', '')}")):
            continue
        hasta = None
        try:
            hasta = dt.datetime.strptime(x.get("valido") or "", "%d/%m/%Y").date()
        except ValueError:
            pass
        d, h = fechas(texto, hoy)
        hasta = hasta or h
        if not activo(d, hasta, hoy):
            continue
        tit = limpio(x.get("headline_texto"))
        out.append(item(cadena, "banco", f"BROU – {tit}", texto=texto,
                        resumen=f"BROU – {tit}: {limpio(html_a_texto(x.get('descripcion')))[:280]}",
                        desde=d, hasta=hasta, vig_origen="dato",
                        fuente=f"https://beneficios.brou.com.uy/{x.get('nombrewebcategoria')}/{x.get('slug')}",
                        descriptor=f"brou {tit}"))
    return out
