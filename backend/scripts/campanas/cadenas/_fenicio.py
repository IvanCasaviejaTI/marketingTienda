"""Ayudante compartido de las cadenas en Fenicio (DIMM, Stienda, Zona Tecno, AMV y Divino).

Fenicio arma todas sus tiendas igual:
  * Portada: cada banner es <div class="banner" data-area="..." data-id="...">. El área "HomeSlider"
    es el carrusel principal (en ese orden); "Top"/"TopNav" son las franjas de arriba; el resto son
    banners de portada. Algunos banners son HTML con texto (y a veces con la letra chica y las fechas).
  * Páginas institucionales (bases, términos, campañas financieras, sorteos): el texto está en
    #main y suele venir separado por títulos (h2/h3), una promo por título, con su vigencia.
    Se encuentran en los links de la portada y en /sitemap/destacados.xml.

También trae utilidades comunes (robots.txt, decodificar HTML, partir páginas legales en
secciones, fechas, páginas de bancos) que usan fama.py, estacion_hogar.py y electrohogar.py.
Nada de esto tira excepciones hacia afuera: lo que falla queda anotado en web.log.
"""
from __future__ import annotations

import calendar
import html as htmlmod
import re
import sys
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

AQUI = Path(__file__).resolve().parent
for _p in (AQUI.parent, AQUI):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from campanas_del_dia import MESES, RE_MES, activo, compacto, item, limpio, rango_fechas, sin_tildes  # noqa: E402

# --------------------------------------------------------------------------- red y robots.txt

_ROBOTS: dict[str, robotparser.RobotFileParser | None] = {}


def permitido(web, url: str, **kw) -> bool:
    """Respeta robots.txt (se lee una vez por sitio). Si no se puede leer, se asume permitido."""
    u = urlparse(url)
    host = f"{u.scheme}://{u.netloc}"
    if host not in _ROBOTS:
        rp = None
        r = web.get(host + "/robots.txt", **kw)
        if r is not None:
            rp = robotparser.RobotFileParser()
            rp.parse(r.text.splitlines())
        _ROBOTS[host] = rp
    rp = _ROBOTS[host]
    return True if rp is None else rp.can_fetch("*", url)


def decodificar(r) -> str:
    """Texto de la respuesta con la codificación correcta (Fama y Estación Hogar usan windows-1252)."""
    ctype = r.headers.get("Content-Type", "")
    enc = None
    if "charset=" in ctype.lower():
        enc = r.encoding
    else:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", r.content[:5000], re.I)
        enc = m.group(1).decode("ascii", "ignore") if m else "utf-8"
    try:
        return r.content.decode(enc or "utf-8", "replace")
    except LookupError:
        return r.content.decode("utf-8", "replace")


def pedir_html(web, url: str, **kw):
    """(soup, html) o (None, "") si falla o robots.txt no lo permite."""
    try:
        if not permitido(web, url, **kw):
            web.log.append(f"robots.txt no permite {url}: se saltea")
            return None, ""
        r = web.get(url, **kw)
        if r is None:
            return None, ""
        h = decodificar(r)
        return BeautifulSoup(h, "lxml"), h
    except Exception as e:  # una página rara no corta la cadena
        web.log.append(f"ERROR leyendo {url}: {type(e).__name__}: {e}")
        return None, ""


def absoluta(base: str, src: str) -> str:
    src = (src or "").strip().split(" ")[0]
    if not src or src.startswith("data:"):
        return ""
    if src.startswith("//"):
        return "https:" + src
    return urljoin(base, src)


def texto_de(tag) -> str:
    """Texto visible de un tag, sin estilos ni scripts (no modifica el árbol original)."""
    if tag is None:
        return ""
    t = BeautifulSoup(str(tag), "lxml")
    for x in t(["script", "style", "noscript", "svg", "template"]):
        x.decompose()
    return limpio(t.get_text(" "))


# --------------------------------------------------------------------------- fechas y textos

PROMO = re.compile(r"\d\s?%|cuotas?|descuento|\bdto\b|env[ií]os? gratis|gratis|bonificaci|sorteo|premio|"
                   r"reintegro|cup[oó]n|\b\d\s?x\s?\d\b|\boff\b|ahorr|regal|black|cyber|ciber|\bsale\b|"
                   r"promoci[oó]n|oferta|beneficio|canje|puntos", re.I)
# para cintas/franjas de texto: más estricto ("¡LLAMÁ GRATIS!" no es una promo)
PROMO_FUERTE = re.compile(r"\d\s?%|cuotas?|descuento|\bdto\b|env[ií]os? gratis|bonificaci|sorteo|reintegro|"
                          r"cup[oó]n|c[oó]digo|\b\d\s?x\s?\d\b|\boff\b|black|cyber|ciber|navidad|\bsale\b|"
                          r"precio especial|oferta", re.I)
GENERALES = re.compile(r"privacidad|cookies|datos personales|garant[ií]a|env[ií]os? y|devoluc|cambios y|"
                       r"preguntas|consentimiento|newsletter|uso del sitio|propiedad intelectual|jurisdicci|"
                       r"resumen de promociones|[ií]ndice|medios de pago$|formas de pago$|"
                       r"^t[eé]rminos (y|legales)", re.I)


_CALLE = re.compile(rf"(?i)\b(?:av\.?|avda\.?|avenida|calle|bv\.?|bulevar|boulevard|rambla|esq\.?|esquina|"
                    rf"direcci[oó]n|frente a)\s+\d{{1,2}}\s+de\s+(?:{RE_MES})\b(?:\s+\d{{1,5}})?")
_CALLE_NUM = re.compile(rf"(?i)\b\d{{1,2}}\s+de\s+(?:{RE_MES})\s+(?!20\d\d\b)\d{{3,5}}\b(?!:)")


def normalizar_fechas(t: str) -> str:
    t = sin_tildes(t or "")
    t = _CALLE.sub(" ", t)        # "Av. 8 de Octubre 3743", "dirección 18 de Julio 2201": calles, no fechas
    t = _CALLE_NUM.sub(" ", t)
    t = re.sub(r"(\d{1,2})\s*(?:\.?\s*[º°o]|ro|ero)(?=\s|$|[,.;])", r"\1", t)   # "1.º de diciembre" -> "1 de diciembre"
    t = re.sub(r"(?i)\basta\b", "hasta", t)
    if re.match(r"\s*\d{1,2}/\d{1,2}", t):           # celdas "01/12 al 13/12/2026"
        t = "del " + t
    return t


def mes_anio(titulo: str, hoy):
    """'... noviembre 2026' -> (1/11/2026, 30/11/2026). Solo si el título nombra mes y año."""
    m = re.search(rf"\b({RE_MES})\b[\s/-]*(?:de\s+)?(20\d\d)\b", sin_tildes(titulo or "").lower())
    if not m:
        return None, None
    import datetime as dt
    mes, y = MESES[m.group(1)], int(m.group(2))
    return dt.date(y, mes, 1), dt.date(y, mes, calendar.monthrange(y, mes)[1])


def fechas(texto: str, hoy):
    try:
        return rango_fechas(normalizar_fechas(texto), hoy)
    except Exception:
        return None, None


def frases_promo(texto: str, n: int = 2) -> str:
    """Las primeras frases que dicen el beneficio (no la vigencia ni la letra chica)."""
    out = []
    for f in re.split(r"(?<=[.!;])\s+|\s+[·•]\s+", texto or ""):
        f = limpio(f)
        if len(f) < 8 or re.match(r"(?i)(vigencia|fecha|v[aá]lid|promoci[oó]n v[aá]lida|desde el|del \d)", f):
            continue
        if re.search(r"\d\s?%|cuotas|descuento|bonificaci|reintegro|gratis|cup[oó]n|premio|sorteo|\b\d\s?x\s?\d\b|"
                     r"precio|usd|\$|de regalo", f, re.I):
            out.append(f)
        if len(out) >= n:
            break
    return limpio(" ".join(out))[:300]


def resumen_de(titulo: str, texto: str) -> str:
    b = frases_promo(texto)
    if not b:
        b = limpio(texto)[:220]
    return limpio(f"{titulo}: {b}") if titulo else b


# --------------------------------------------------------------------------- páginas legales en secciones

def secciones(main) -> list[tuple[str, str, BeautifulSoup]]:
    """Parte el contenido en (título, texto, sopa) usando el nivel de título que más se repite arriba."""
    if main is None:
        return []
    main = BeautifulSoup(str(main), "lxml")   # copia: el pie de página a veces queda adentro (HTML mal cerrado)
    for x in main.find_all(["footer", "header", "nav", "script", "style"]):
        x.decompose()
    h = str(main.body or main)
    nivel = None
    for n in (1, 2, 3, 4):
        hs = main.find_all(f"h{n}")
        if len(hs) >= 2:
            # si los "títulos" son párrafos largos (DIMM usa h3 para todo), la página va entera
            nivel = n if sum(len(texto_de(x)) for x in hs) / len(hs) <= 90 else None
            break
    if nivel is None:
        s = BeautifulSoup(h, "lxml")
        hd = s.find(["h1", "h2", "h3", "h4"])
        titulo = texto_de(hd) if hd else ""
        return [(titulo if len(titulo) <= 90 else "", texto_de(s), s)]
    out = []
    for trozo in re.split(rf"(?=<h{nivel}[\s>])", h):
        s = BeautifulSoup(trozo, "lxml")
        hd = s.find(f"h{nivel}")
        titulo = texto_de(hd) if hd else ""
        if hd is not None:
            hd.decompose()
        texto = texto_de(s)
        if titulo or len(texto) > 40:
            out.append((titulo, texto, s))
    return out


def tabla_resumen(main, hoy) -> list[dict]:
    """Tablas tipo 'Promoción | Vigencia | Beneficio' (Divino): una fila por promo, con fechas."""
    filas = []
    if main is None:
        return filas
    for tb in main.find_all("table"):
        trs = tb.find_all("tr")
        if len(trs) < 2:
            continue
        cab = [limpio(c.get_text(" ")).lower() for c in trs[0].find_all(["th", "td"])]
        if not cab or not re.search(r"promoci|campa", cab[0]) or not any("vigencia" in c for c in cab):
            continue
        iv = next(i for i, c in enumerate(cab) if "vigencia" in c)
        ib = next((i for i, c in enumerate(cab) if re.search(r"beneficio|descuento", c)), None)
        for tr in trs[1:]:
            cel = [limpio(c.get_text(" ")) for c in tr.find_all(["th", "td"])]
            if len(cel) <= iv or not cel[0]:
                continue
            d, h = fechas(cel[iv], hoy)
            if not (d or h):
                continue
            filas.append({"nombre": cel[0], "vig": cel[iv], "beneficio": cel[ib] if ib is not None and ib < len(cel) else "",
                          "desde": d, "hasta": h})
    return filas


def _parecidos(nombre_fila: str, titulo: str) -> bool:
    """La fila de la tabla resumen habla de esta sección: todas sus palabras están en el título."""
    wa = {w for w in re.findall(r"[a-z0-9]{4,}", sin_tildes(nombre_fila).lower())} - {"promo", "promocion", "terminos",
                                                                                        "condiciones"}
    wb = {w.rstrip("s") for w in re.findall(r"[a-z0-9]{4,}", sin_tildes(titulo).lower())}
    return bool(wa) and (compacto(nombre_fila) in compacto(titulo) or {w.rstrip("s") for w in wa} <= wb)


def bases_de_pagina(web, hoy, cadena: str, url: str, main, titulo_pagina: str = "",
                    sin_fecha_ok: bool = False, tipo: str = "bases", nota: str = "") -> list[dict]:
    """Promos activas de una página de bases/términos. Una por sección con beneficio y vigencia vigente.
    Las secciones sin fecha solo cuentan si sin_fecha_ok (páginas tipo 'Promociones')."""
    items = []
    try:
        resumen_tabla = tabla_resumen(main, hoy)
        usadas = set()
        for titulo, texto, _ in secciones(main):
            if not titulo:
                titulo = titulo_pagina
            if not texto or not PROMO.search(f"{titulo} {texto}"):
                continue
            if GENERALES.search(titulo) and not re.search(r"promo|campa|sorteo|bases", titulo, re.I):
                continue
            if re.search(r"(?i)resumen de promociones", titulo):
                continue
            d, h = fechas(texto, hoy)
            if not (d or h):
                d, h = mes_anio(titulo, hoy)
            fila = next((f for f in resumen_tabla if _parecidos(f["nombre"], titulo)), None)
            if fila is not None:  # la tabla resumen de la propia cadena manda (la sección trae otras fechas sueltas)
                usadas.add(id(fila))
                d, h = fila["desde"] or d, fila["hasta"] or h
            if not (d or h) and not sin_fecha_ok:
                continue
            if not activo(d, h, hoy):
                continue
            if d and not h and (hoy - d).days > 90:  # "desde junio hasta que termine el Mundial": ya no es de hoy
                continue
            titulo_limpio = limpio(re.sub(r"(?i)^t[eé]rminos y condiciones\s*[–—:-]\s*", "", titulo)) or titulo
            resumen = resumen_de(titulo_limpio, texto)
            if fila is not None and fila["beneficio"]:
                resumen = limpio(f"{titulo_limpio}: {fila['beneficio']}")
            items.append(item(cadena, tipo, titulo_limpio, texto=texto[:5000], resumen=resumen, desde=d, hasta=h,
                              vig_origen="texto" if (d or h) else "", fuente=url, link=url, nota=nota,
                              descriptor=titulo_limpio))
        for f in resumen_tabla:  # filas de la tabla sin sección propia
            if id(f) in usadas or not activo(f["desde"], f["hasta"], hoy):
                continue
            items.append(item(cadena, tipo, f["nombre"], texto=f"{f['nombre']}. {f['beneficio']}. Vigencia: {f['vig']}",
                              resumen=limpio(f"{f['nombre']}: {f['beneficio']}"), desde=f["desde"], hasta=f["hasta"],
                              vig_origen="texto", fuente=url, link=url, nota=nota, descriptor=f["nombre"]))
    except Exception as e:
        web.log.append(f"ERROR partiendo {url}: {type(e).__name__}: {e}")
    return items


def banco_pagina(web, hoy, cadena: str, url: str, banco: str, ancla: str = "", **kw) -> list[dict]:
    """Página de un banco/tarjeta sobre la cadena (complemento). Devuelve 0 o 1 item activo."""
    soup, _ = pedir_html(web, url, **kw)
    if soup is None:
        return []
    for t in soup(["header", "footer", "nav"]):
        t.decompose()
    texto = texto_de(soup.find("main") or soup.body)
    if ancla:
        i = sin_tildes(texto).lower().find(sin_tildes(ancla).lower())
        if i >= 0:
            texto = texto[i:]
    texto = texto[:4000]
    if not PROMO.search(texto):
        return []
    d, h = fechas(texto, hoy)
    if not activo(d, h, hoy):
        return []
    titulo = f"{banco} en {cadena}"
    return [item(cadena, "banco", titulo, texto=texto, resumen=resumen_de(titulo, texto), desde=d, hasta=h,
                 vig_origen="texto" if (d or h) else "", fuente=url, link=url, descriptor=f"{banco} {cadena}",
                 nota="" if (d or h) else f"{banco} no publica fecha en esa página")]


# --------------------------------------------------------------------------- Fenicio: portada

AREAS_FUERA = re.compile(r"^(SubMenu|CategoriaMenu|SliderCategoria|HomeSliderCategorias|Marcas|HomeBlog|HomeTab|"
                         r"HomeTitulo|Footer|Header$|Logo|Redes|Whats|Menu|Buscador|Ficha|Producto|Login)", re.I)
AREAS_FRANJA = re.compile(r"^(Top|TopNav|TopBar|HomeTop\d*|Cinta|Aviso|Anuncio|PreHeader)", re.I)
ALT_GENERICO = re.compile(r"^(banner|imagen|img|home\w*\d*|slide\d*|foto|sin t[ií]tulo|\s*)$", re.I)
CAPA = re.compile(r"no borrar|\(l[ao]s? usan?\b", re.I)


def _limpiar_alt(alt: str) -> str:
    alt = limpio(alt)
    alt = re.sub(r"(?i)^(banner|cuarto|full|medio|tercio)\s*[-–:]?\s+", "", alt)
    alt = re.sub(r"(?i)\s+ok$", "", alt)
    return "" if ALT_GENERICO.match(alt) else alt


def banners_fenicio(web, hoy, cadena: str, base: str, soup, excluir: str | None = None) -> list[dict]:
    items = []
    fuera = re.compile(excluir, re.I) if excluir else None
    crudos, campana = [], {}
    vistos = set()
    for el in soup.select("[data-area]"):
        area = el.get("data-area") or ""
        bid = el.get("data-id") or ""
        if AREAS_FUERA.match(area) or (fuera and fuera.search(area)) or (area, bid) in vistos:
            continue
        vistos.add((area, bid))
        img = el.find("img")
        src = ""
        if img is not None:
            src = img.get("src") or img.get("data-src") or ""
            if not src or src.startswith("data:"):
                fuente = el.find("source")
                src = (fuente.get("srcset") or "") if fuente is not None else src
        links = [a for a in el.find_all("a", href=True) if not a["href"].startswith(("tel:", "mailto:", "javascript"))]
        a = next((x for x in links if "cta" in (x.get("class") or []) or re.search(r"(?i)ver (todas las )?ofertas",
                                                                                   x.get_text(" "))), None)
        a = a or (links[0] if links else None)
        alt = limpio((img.get("alt") if img is not None else "") or (a.get("data-track-label") if a is not None else "")
                     or (a.get("title") if a is not None else "") or "")
        if CAPA.search(alt):  # capa interna de un banner armado en HTML (Stienda): da el nombre de la campaña
            nombre = limpio(re.split(r"\s+[·|–-]\s+", alt)[0])
            for n in re.findall(r"\b(\d{3,7})\b", alt):
                campana[n] = nombre
            continue
        texto = texto_de(el)
        heads = [texto_de(x) for x in BeautifulSoup(str(el), "lxml").find_all(["h1", "h2", "h3"])]
        legal = " ".join(texto_de(x) for x in BeautifulSoup(str(el), "lxml").select(".lgl, .legal, small, .bases"))
        crudos.append(dict(area=area, id=bid, src=absoluta(base, src), alt=alt, texto=texto,
                           heads=[x for x in heads if x][:3], legal=legal,
                           link=absoluta(base + "/", a["href"]) if a is not None else ""))
    n_carrusel = sum(1 for c in crudos if c["area"] == "HomeSlider")
    i_carr = k_franja = k_otro = 0
    for c in crudos:
        alt = _limpiar_alt(c["alt"])
        es_texto = not c["src"] and len(c["texto"]) > 3
        camp = campana.get(c["id"], "")
        if es_texto:
            titulo = " · ".join(c["heads"]) or c["texto"][:140]
        else:
            titulo = alt
        if camp and compacto(camp) not in compacto(titulo):
            titulo = limpio(f"{camp}: {titulo}" if c["heads"] or (titulo and not es_texto) else camp)
        d, h = fechas(c["legal"] or c["texto"] or alt, hoy)
        if not activo(d, h, hoy):
            continue
        tipo, nota = "banner", f"Fenicio, área «{c['area']}» (id {c['id']})"
        if c["area"] == "HomeSlider":
            i_carr += 1
            pos, orden = f"Carrusel principal {i_carr}/{n_carrusel}", i_carr
        elif AREAS_FRANJA.match(c["area"]):
            if not PROMO_FUERTE.search(f"{titulo} {c['texto']}"):
                continue
            k_franja += 1
            tipo = "cinta" if es_texto else "banner"
            pos, orden = f"Franja superior {k_franja}", 50 + k_franja
        elif re.search(r"popup", c["area"], re.I):
            pos, orden = "Popup de portada", 90
        else:
            k_otro += 1
            pos, orden = f"Banner de portada {k_otro} ({c['area']})", 100 + k_otro
        ruta = urlparse(c["link"]).path.strip("/").replace("-", " ").replace("/", " ") if c["link"] else ""
        extra = frases_promo(c["texto"]) if es_texto else ""
        if extra and compacto(extra)[:40] in compacto(titulo):
            extra = ""
        items.append(item(cadena, tipo, titulo, texto=c["texto"][:3000] if es_texto else "",
                          resumen=limpio(f"{titulo}. {extra}") if extra else titulo,
                          desde=d, hasta=h, vig_origen="texto" if (d or h) else "", imagen=c["src"], link=c["link"],
                          posicion=pos, orden=orden, fuente=base + "/", nota=nota, campana=camp,
                          descriptor=limpio(f"{camp} {alt or titulo} {ruta}")))
    # misma campaña (capas de Stienda): si una parte trae la vigencia, vale para las otras
    for it in items:
        if it.get("campana") and not (it["desde"] or it["hasta"]):
            otro = next((x for x in items if x.get("campana") == it["campana"] and (x["desde"] or x["hasta"])), None)
            if otro is not None:
                it.update(desde=otro["desde"], hasta=otro["hasta"], vig_origen="texto")
    return items


# --------------------------------------------------------------------------- Fenicio: páginas legales

PAT_LEGAL = re.compile(r"(^|[/_-])(bases|condiciones|terminos|terminosycondiciones|tyc|legales|promo\w*|"
                       r"campanas?-financieras|campana|"
                       r"financ\w*|sorteos?|ciberlunes|cyber\w*|black\w*|eco-?canje|plan|beneficios?|cuotas)"
                       r"(?=[/_-]|$)", re.I)
PAT_NO = re.compile(r"garantia|envio|devoluc|privacidad|cambios|como-comprar|preguntas|contacto|sucursal|trabaja|"
                    r"blog|/catalogo|condiciones-de-compra|armado|mi-cuenta|login|registro|\.(jpg|png|pdf)$", re.I)
MAX_PAGINAS = 14


def paginas_legales(web, base: str, soup_home, extra=()) -> list[str]:
    host = urlparse(base).netloc
    urls, vistas = [], set()

    def sumar(u):
        u = absoluta(base + "/", htmlmod.unescape(u or ""))
        p = urlparse(u)
        if p.netloc != host or not p.path.strip("/"):
            return
        clave = p.path.rstrip("/").lower()
        if clave in vistas or not PAT_LEGAL.search(p.path) or PAT_NO.search(p.path) or p.query:
            return
        vistas.add(clave)
        urls.append(f"{p.scheme}://{p.netloc}{p.path}")

    for u in extra:
        sumar(u)
    if soup_home is not None:
        for a in soup_home.find_all("a", href=True):
            sumar(a["href"])
    try:
        r = web.get(base + "/sitemap/destacados.xml")
        if r is not None:
            for loc in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\]\s]+)", r.text):
                sumar(loc)
    except Exception as e:
        web.log.append(f"ERROR sitemap {base}: {type(e).__name__}")
    return urls[:MAX_PAGINAS]


def titulo_pagina(soup) -> str:
    t = soup.title.get_text(" ") if soup is not None and soup.title else ""
    return limpio(re.split(r"\s+[—|–-]\s+(?=[^—|–-]+$)", t)[0]) if t else ""


def recolectar_fenicio(web, hoy, cadena: str, base: str, excluir_areas: str | None = None, paginas_extra=(),
                       con_portada=None) -> list[dict]:
    """Todo lo de una tienda Fenicio: banners de portada + bases/términos activos.
    con_portada(soup) -> list[dict] permite que el módulo de la cadena agregue algo propio de la portada."""
    base = base.rstrip("/")
    items = []
    soup, _ = pedir_html(web, base + "/")
    if soup is None:
        web.log.append(f"{cadena}: no se pudo leer la portada")
    else:
        try:
            items += banners_fenicio(web, hoy, cadena, base, soup, excluir_areas)
        except Exception as e:
            web.log.append(f"{cadena}: ERROR en banners: {type(e).__name__}: {e}")
        if con_portada is not None:
            try:
                items += con_portada(soup) or []
            except Exception as e:
                web.log.append(f"{cadena}: ERROR en extra de portada: {type(e).__name__}: {e}")
    try:
        urls = paginas_legales(web, base, soup, paginas_extra)
    except Exception as e:
        web.log.append(f"{cadena}: ERROR buscando páginas legales: {type(e).__name__}: {e}")
        urls = []
    vistos = set()
    for url in urls:
        s, _ = pedir_html(web, url)
        if s is None:
            continue
        main = s.select_one("#main")
        if main is None:  # landing de productos: no es una página de bases
            continue
        sin_fecha = bool(re.search(r"/promociones?$", urlparse(url).path.rstrip("/"), re.I))
        for it in bases_de_pagina(web, hoy, cadena, url, main, titulo_pagina(s), sin_fecha_ok=sin_fecha):
            clave = (compacto(it["titulo"])[:60], it["desde"], it["hasta"])
            if clave not in vistos:
                vistos.add(clave)
                items.append(it)
    return items
