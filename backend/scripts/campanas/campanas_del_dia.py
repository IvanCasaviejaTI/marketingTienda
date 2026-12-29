#!/usr/bin/env python3
"""Las campañas de la competencia del día: el Excel diario de Valentina para marketing.

22 cadenas. Las cinco grandes están en este archivo (Disco, Devoto y Géant, del grupo GDU; Ta-Ta
y El Dorado); las otras 17, una por archivo en cadenas/ (se cargan solas: cada archivo
cadenas/<nombre>.py trae CADENA, BASE y recolectar(web, hoy); los que empiezan con «_» son
ayudantes compartidos y probar.py es para probarlas de a una).

Fuentes principales (pedido de Ivan):
  1. Las bases y condiciones de cada cadena (texto, días, medio de pago y vigencia en texto plano).
  2. Los banners de la portada, con su lugar en el carrusel (los primeros son las campañas fuertes).
Complementos: páginas de bancos (Santander, BROU, Midinero, Cabal, BBVA), catálogos/folletos y los
distintivos de producto con fecha (GDU). Solo páginas públicas: sin login ni carrito.

Todo por HTTP común (sin navegador). Pausas entre pedidos al mismo sitio. Respeta robots.txt
(por eso NO usa tatauy.myvtex.com ni tatauy.vtexcommercestable.com.br, que lo prohíben). Si un
sitio contesta 403 (FarmaShop bloquea las IP de la nube), no se le insiste y esa cadena sale como
«no se pudo leer hoy».

Uso:
  python campanas_del_dia.py --salida /tmp/campanas
  python campanas_del_dia.py --salida /tmp/campanas --sin-ocr --anterior /tmp/campanas/historial/2026-12-04.json
  python campanas_del_dia.py --salida /tmp/campanas --fecha 2026-12-07
  python campanas_del_dia.py --salida /tmp/directo --solo-cadenas "Fama,LOi" --camino "Valentina directo"

Deja en la carpeta de salida campanas_AAAA-MM-DD.json, campanas_AAAA-MM-DD.xlsx y
banners/AAAA-MM-DD/. «Nuevas hoy» compara con --anterior (el JSON de la corrida anterior); sin
--anterior, con el último campanas_*.json de la carpeta de salida.

Desde el 07/12/2026 la corrida de cada día la hace el servidor de la plataforma
(corrida_en_la_plataforma.py, con --camino plataforma y sin OCR: no le da la memoria) y los banners
los lee Valentina (lecturas_valentina.py). Desde la nube se corre solo para completar las cadenas
que en la plataforma no salieron (--solo-cadenas, completar_desde_la_nube.py). --camino queda en
cada cadena del JSON y en la hoja «Cómo se armó».
OCR opcional y gratis: pip install rapidocr-onnxruntime (si no está, se saltea).
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import hashlib
import importlib.util
import io
import json
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, quote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

UY = dt.timezone(dt.timedelta(hours=-3))
AQUI = Path(__file__).resolve().parent
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")
ORDEN_CADENAS = ["Disco", "Devoto", "Géant", "Ta-Ta", "El Dorado"]
GDU = {"Disco": "www.disco.com.uy", "Devoto": "www.devoto.com.uy", "Géant": "www.geant.com.uy"}
# El sitio propio de cada una de las cinco (las de cadenas/ traen el suyo en BASE): si no contesta,
# la cadena sale como «no se pudo leer hoy» aunque haya algo de los bancos.
SITIO = {**GDU, "Ta-Ta": "www.tata.com.uy", "El Dorado": "www.eldorado.com.uy"}
NO_SE_PUDO = "no se pudo leer hoy"
# Las que no dejan entrar al servidor de la plataforma, con su porqué. La corrida de la plataforma
# (--camino plataforma) no las intenta: salen «se baja desde la oficina», sin alerta ni cartel en la
# oficina (Ivan, 29/12/2026: Electrohogar le contesta al servidor con su verificación anti-robots
# desde por lo menos el 21/12, como Super en Casa en los precios; desde una PC en Uruguay se lee,
# con --solo-cadenas Electrohogar). Desde la nube se puede probar igual (completar_desde_la_nube.py):
# si no sale, sigue «se baja desde la oficina».
DESDE_LA_OFICINA = {"Electrohogar": "no deja entrar al servidor de la plataforma"}
DESDE_OFICINA = "se baja desde la oficina"
# La columna «Tipo» del Excel: de quién es la campaña. Sale de las bases (o de la página del banco)
# y, en los banners sin bases, de lo que lee Valentina en la imagen (lecturas_valentina.py): muchos
# headers son pautas pagas de una marca (Coca-Cola, Samsung) que no tienen bases en ningún lado.
TIPO_CADENA = "Campaña de la cadena"
TIPO_MARCA = "Pauta de una marca"
TIPO_BANCO = "Banco o medio de pago"
GDU_CMS = "https://gdupimmaster-b83ba3fe28b7.herokuapp.com/functions/mongoGetGDU"
GDU_MICRO = "https://gdumicrosites-f5d48bccb2d6.herokuapp.com"

# --------------------------------------------------------------------------- texto y fechas

MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
         "agosto": 8, "setiembre": 9, "septiembre": 9, "octubre": 10, "noviembre": 11,
         "diciembre": 12}
RE_MES = "|".join(MESES)
DIAS = [("lunes", "lunes"), ("martes", "martes"), ("miercoles", "miércoles"), ("jueves", "jueves"),
        ("viernes", "viernes"), ("sabado", "sábados"), ("domingo", "domingos")]


def sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))


def norm(s: str) -> str:
    s = sin_tildes(s).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9%$/.,]+", " ", s)).strip()


def compacto(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", sin_tildes(s).lower())


def limpio(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def html_a_texto(h: str) -> str:
    return limpio(BeautifulSoup(h or "", "lxml").get_text(" "))


def _fecha(d: int, m: int, y: int | None):
    try:
        return dt.date(y, m, d) if y else (d, m)
    except ValueError:
        return None


def rango_fechas(texto: str, hoy: dt.date):
    """Saca (desde, hasta) de un texto en castellano. Cualquiera puede ser None."""
    t = sin_tildes(texto or "").lower()
    hallados = []  # (posición, día, mes, año|None)

    def anio(s):
        if not s:
            return None
        y = int(s)
        return y + 2000 if y < 100 else y

    for m in re.finditer(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})(?!\d)", t):
        hallados.append((m.start(), int(m.group(1)), int(m.group(2)), anio(m.group(3))))
    for m in re.finditer(r"(?<!\d)(\d{1,2})/(\d{1,2})(?![\d/])", t):
        previo = t[max(0, m.start() - 25):m.start()]
        if re.search(r"del|al|hasta|desde|valid|vigen|entre|\(|el ", previo):
            hallados.append((m.start(), int(m.group(1)), int(m.group(2)), None))
    for m in re.finditer(rf"(\d{{1,2}})\s+de\s+({RE_MES})(?:\s*(?:de|del)?\s*(\d{{4}}))?", t):
        d, mes, y = int(m.group(1)), MESES[m.group(2)], anio(m.group(3))
        hallados.append((m.start(), d, mes, y))
        previo = t[max(0, m.start() - 40):m.start()]
        p = re.search(r"(?<!\d)(\d{1,2})\s*(?:,|y el|y|al|a|hasta el)\s*(?:\d{1,2}\s*(?:,|y|al)\s*)*$", previo)
        if p:
            hallados.append((m.start() - 1, int(p.group(1)), mes, y))
    for m in re.finditer(rf"(?:lunes|martes|miercoles|jueves|viernes|sabados|domingos|mes)\s+de\s+({RE_MES})"
                         rf"(?:\s*(?:de|del)\s*(\d{{4}}))?", t):
        mes, y = MESES[m.group(1)], anio(m.group(2))
        yy = y or hoy.year
        hallados.append((m.start(), 1, mes, y))
        hallados.append((m.start() + 1, calendar.monthrange(yy, mes)[1], mes, y))
    for m in re.finditer(r"todo el (?:ano )?(20\d\d)", t):
        y = int(m.group(1))
        hallados += [(m.start(), 1, 1, y), (m.start() + 1, 31, 12, y)]
    if not hallados:
        return None, None
    hallados.sort()
    anios = [h[3] for h in hallados if h[3]]
    base = max(set(anios), key=anios.count) if anios else hoy.year
    fechas, previa = [], None
    for _, d, m, y in hallados:
        f = _fecha(d, m, y or base)
        if not isinstance(f, dt.date):
            continue
        if y is None and previa and f < previa - dt.timedelta(days=60):
            f = _fecha(d, m, (y or base) + 1) or f
        fechas.append(f)
        previa = f
    if not fechas:
        return None, None
    if len(set(fechas)) == 1:
        pos = hallados[0][0]
        antes = t[max(0, pos - 30):pos]
        if "hasta" in antes or "al " in antes[-6:]:
            return None, fechas[0]
        if "desde" in antes:
            return fechas[0], None
        return fechas[0], fechas[0]
    return min(fechas), max(fechas)


def dias_de(texto: str) -> str:
    t = " " + norm(texto) + " "
    c = compacto(texto)
    if re.search(r"lunes a viernes", t):
        return "Lunes a viernes"
    if re.search(r"lunes a (sabado|domingo)", t):
        return "Lunes a " + re.search(r"lunes a (sabado|domingo)", t).group(1).replace("sabado", "sábado")
    if re.search(r"todos los dias(?! (lunes|martes|miercoles|jueves|viernes|sabado|domingo))", t) or re.search(r"todoslosdias(?!(lunes|martes|miercoles|jueves|viernes|sabado|domingo))", c):
        return "Todos los días"
    if "fin de semana" in t:
        return "Fin de semana"
    vistos = []
    for raiz, nombre in DIAS:
        m = re.search(rf"\b{raiz}s?\b", t) or re.search(rf"todoslos{raiz}", c)
        if m:
            vistos.append((m.start(), nombre))
    nombres = [n for _, n in sorted(vistos)]
    nombres = [n for i, n in enumerate(nombres) if n not in nombres[:i]]
    if not nombres:
        return ""
    s = nombres[0] if len(nombres) == 1 else ", ".join(nombres[:-1]) + " y " + nombres[-1]
    return s[0].upper() + s[1:]


MEDIOS = [
    (r"hiper ?mas", "HiperMás (Santander)"), (r"santander", "Santander"), (r"\boca\b", "OCA"),
    (r"\bbrou\b", "BROU"), (r"\bitau\b", "Itaú"), (r"bbva|comunidad plus", "BBVA"),
    (r"scotia", "Scotiabank"), (r"mi ?dinero", "Midinero"), (r"\bprex\b", "Prex"),
    (r"mastercard", "Mastercard"), (r"\bvisa\b", "Visa"), (r"\banda\b", "ANDA"),
    (r"creditel", "Creditel"), (r"\bcabal\b", "Cabal"), (r"tarjeta mas\b", "Tarjeta Más"),
    (r"hipercard", "Hipercard"), (r"puntos plus|clientes plus", "Puntos PLUS"),
    (r"mi descuento", "Mi Descuento"), (r"\bute\b", "UTE"),
]


def medio_de(texto: str) -> str:
    t = " " + norm(texto) + " "
    out = []
    for pat, nombre in MEDIOS:
        if re.search(pat, t) and nombre not in out:
            out.append(nombre)
    if "HiperMás (Santander)" in out and "Santander" in out:
        out.remove("Santander")
        out[out.index("HiperMás (Santander)")] = "Santander / HiperMás"
    if re.search(r"exclusivo (online|web)|compras? (web|online)|pagos? online|en la web|el dorado online", t):
        out.append("Online")
    m = re.search(r"tope[^$]{0,60}\$\s?([\d.]+)", t)
    if m:
        out.append(f"Tope ${m.group(1).rstrip('.')}")
    m = re.search(r"(?:monto )?minimo(?: de compra)?[^$]{0,25}\$\s?([\d.]+)", t)
    if m:
        out.append(f"Mínimo ${m.group(1).rstrip('.')}")
    m = re.search(r"cup[oó]n\s+([A-Z0-9]{5,})", texto or "")
    if m:
        out.append(f"Cupón {m.group(1)}")
    return " · ".join(out)


def oferta_en_imagen(ocr: str) -> str:
    """Lo que dice la imagen en grande (20% OFF, 3x2...), sacado del OCR."""
    t = sin_tildes(ocr or "").lower().replace("|", " ")
    out = []
    for m in re.finditer(r"(hasta\s+(?:\w+\s+){0,2})?(\d{1,2})\s*%\s*(off|dto|de descuento|descuento)?", t):
        s = ("Hasta " if m.group(1) else "") + m.group(2) + "%" + (" OFF" if m.group(3) else "")
        if s not in out:
            out.append(s)
    for m in re.finditer(r"(?<!\d)(\d{1,2})\s*x\s*(\d{1,3})(?!\d)", t):
        s = f"{m.group(1)}x{m.group(2)}"
        if s not in out:
            out.append(s)
    for m in re.finditer(r"2(?:da|°|a)\s*(?:unidad)?\s*al\s*(\d{2})\s*%", t):
        out.append(f"2da unidad al {m.group(1)}%")
    return " / ".join(out[:4])


STOP = set("""bases condiciones condicion promocion promociones promo descuento descuentos supermercado
supermercados disco devoto geant tata dorado todos todas tarjeta tarjetas credito debito valido valida
oferta ofertas para con los las del compra compras beneficio beneficios terminos legal legales banner
banners desde hasta online semana grupo local locales fresh market carru carrusel anuncio destacado
destacados web especial nuestro nuestras nuestros catalogo catalogos enero febrero marzo abril mayo junio julio agosto
setiembre septiembre octubre noviembre""".split())
ENTIDADES = ["santander", "hipermas", "oca", "brou", "itau", "bbva", "scotia", "midinero", "prex",
             "mastercard", "visa", "anda", "creditel", "cabal", "ute"]


def claves(titulo: str) -> list[str]:
    out = []
    for w in norm(titulo).replace("/", " ").replace(".", " ").replace(",", " ").split():
        if re.fullmatch(r"\d+x\d+", w) or (len(w) >= 4 and w not in STOP and not w.isdigit()):
            if w not in ENTIDADES and w not in out:
                out.append(w)
    return out


# --------------------------------------------------------------------------- red

class Web:
    # Un sitio que contesta 403/401 dos veces y nunca 200 nos está bloqueando (FarmaShop con las IP
    # de la nube): no se le pide más en esta corrida.
    BLOQUEO = (401, 403)

    def __init__(self, pausa: float = 1.25):  # segundos entre dos pedidos al mismo sitio
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "es-UY,es;q=0.9",
                               "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"})
        self.pausa = pausa
        self.ultimo: dict[str, float] = {}
        self.log: list[str] = []
        self.pedidos = 0
        # por sitio: cuántos pedidos salieron bien, cuántos mal y el último error. De acá salen la
        # lista de dominios de la corrida (para «Allowed domains» de la nube) y si una cadena se leyó.
        self.hosts: dict[str, dict] = {}

    def _host(self, url: str) -> dict:
        return self.hosts.setdefault(urlparse(url).netloc.lower(), {"ok": 0, "fallas": 0, "bloqueos": 0, "error": ""})

    def bloqueado(self, url: str) -> bool:
        h = self.hosts.get(urlparse(url).netloc.lower())
        return bool(h) and h["ok"] == 0 and h["bloqueos"] >= 2

    def _esperar(self, url: str, pausa: float):
        host = urlparse(url).netloc
        falta = pausa - (time.time() - self.ultimo.get(host, 0))
        if falta > 0:
            time.sleep(falta)
        self.ultimo[host] = time.time()

    def pedir(self, metodo: str, url: str, pausa: float | None = None, **kw):
        h = self._host(url)
        if self.bloqueado(url):
            return None
        for intento in range(2):
            self._esperar(url, self.pausa if pausa is None else pausa)
            self.pedidos += 1
            try:
                r = self.s.request(metodo, url, timeout=60, **kw)
            except requests.RequestException as e:
                self.log.append(f"ERROR {url}: {type(e).__name__}")
                h["fallas"] += 1
                h["error"] = type(e).__name__
                time.sleep(3)
                continue
            if r.status_code in (200, 206):  # VTEX contesta 206 en las búsquedas
                h["ok"] += 1
                return r
            self.log.append(f"HTTP {r.status_code} {url}")
            h["fallas"] += 1
            h["error"] = f"HTTP {r.status_code}"
            if r.status_code in self.BLOQUEO:
                h["bloqueos"] += 1
                if self.bloqueado(url):
                    self.log.append(f"{urlparse(url).netloc} no nos deja entrar (HTTP {r.status_code}): no se le pide más hoy")
            if r.status_code in (429, 502, 503, 504) and intento == 0:
                time.sleep(15)
                continue
            return None
        return None

    def estado_sitio(self, host: str) -> tuple[str, str]:
        """("ok", "") si el sitio de la cadena (www.disco.com.uy) contestó al menos una vez;
        ("no se pudo leer hoy", "HTTP 403") si todo lo que se le pidió falló; ("ok", "") también si no
        se le pidió nada."""
        h = self.hosts.get((host or "").lower())
        if h and h["ok"] == 0 and h["fallas"] > 0:
            return NO_SE_PUDO, h["error"]
        return "ok", ""

    def get(self, url, **kw):
        return self.pedir("GET", url, **kw)


# --------------------------------------------------------------------------- modelo

def item(cadena, tipo, titulo, **kw):
    d = {"cadena": cadena, "tipo": tipo, "titulo": limpio(titulo), "texto": "", "resumen": "",
         "desde": None, "hasta": None, "vig_origen": "", "fuente": "", "fuentes_extra": [],
         "imagen": "", "imagen_local": "", "posicion": "", "orden": 999, "descriptor": "",
         "ocr": "", "link": "", "nota": ""}
    d.update(kw)
    return d


def activo(desde, hasta, hoy) -> bool:
    return not ((desde and desde > hoy) or (hasta and hasta < hoy))


# --------------------------------------------------------------------------- productos de cada promo
# Ivan (09/12 y 14/12/2026): en el Excel, los productos de cada promo, sin un scrapeo aparte. El producto
# de las APIs del chequeo diario y del lunes no dice en qué promo está (GDU no trae nada; Ta-Ta y El
# Dorado traen sus colecciones), pero cada banner lleva a una colección y ahí están sus productos:
# - GDU: la página de la colección (GR_COL) que ya se abría para sacarle el nombre trae los productos
#   que muestra al abrirla, con sus precios, el de Hiper Más o el banco y el distintivo.
# - El Dorado: el mismo pedido al catálogo que ya se hacía para el nombre, con 50 filas en vez de 1.
# - Ta-Ta: un pedido al buscador (el de los lunes) filtrado por la colección del banner.
MAX_PRODUCTOS = 50
TATA_BUSCADOR = "https://www.tata.com.uy/api/graphql"


def producto(nombre, link, precio=None, precio_antes=None, precio_con=None, condicion="", marca="", codigo="",
             moneda="$", categoria=""):
    """Un producto de una promo. `precio_con` es el precio con la condición (Hiper Más, un banco) y
    `condicion`, lo que dice el producto de su promo («2x$299», «6x5», «20%OFF con Hipermas»). Un
    «precio con la condición» más alto que el precio es de otra unidad (GDU: el kilo de pavita y, con
    Hiper Más, la pieza entera): no se pone, para no compararlos. `categoria`, la de la cadena si la
    da («Bebidas > Refrescos», El Dorado): con ella se sabe mejor de qué sección de Tienda es la
    campaña (app/services/secciones_ti.py); si no la da, el producto no lleva la clave."""
    if precio_antes is not None and precio is not None and precio_antes <= precio:
        precio_antes = None
    if precio_con is not None and precio is not None and precio_con >= precio:
        precio_con = None
    marca = limpio(marca)
    if not re.search(r"\w", marca):  # GDU pone «-» cuando el producto no tiene marca
        marca = ""
    out = {"nombre": limpio(nombre), "marca": marca, "moneda": moneda, "precio": precio,
           "precio_antes": precio_antes, "precio_con": precio_con, "condicion": limpio(condicion), "link": link,
           "codigo": str(codigo or "")}
    if limpio(categoria):
        out["categoria"] = limpio(categoria)
    return out


def numero(s) -> float | None:
    """«1124», «1.124», «99,90», «$ 1.299,50» → número (como se escriben los precios en Uruguay)."""
    if isinstance(s, (int, float)):
        return float(s)
    t = re.sub(r"[^\d.,]", "", str(s or ""))
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def productos_gdu(html: str, base: str) -> list[dict]:
    """Los productos que muestra la página de una colección de GDU (la que se abre igual para el nombre)."""
    out, vistos = [], set()
    for it in BeautifulSoup(html, "lxml").select(".product-item"):
        a = it.select_one("h3 a[href]") or it.select_one("a[href*='/product/']")
        if a is None:
            continue
        link = urljoin(base, a["href"])
        if link in vistos:
            continue
        vistos.add(link)
        comun = next((x for x in it.select(".product-prices") if "prices-bank" not in (x.get("class") or [])), None)
        antes = numero(comun.select_one(".before .val").get_text()) if comun and comun.select_one(".before .val") else None
        precio = numero(comun.select_one(".text .val").get_text()) if comun and comun.select_one(".text .val") else None
        banco = it.select_one(".product-prices.prices-bank")
        precio_con, cond = None, []
        cucarda = it.select_one(".cucarda-icon img[alt]")
        if cucarda is not None:
            cond.append(cucarda["alt"])
        if banco is not None:
            val = banco.select_one(".val")
            precio_con = numero(val.get_text()) if val else None
            texto = limpio(re.sub(r"(U\$S|US\$|\$)\s*[\d.,]+", " ", banco.get_text(" ")))
            etiqueta = banco.select_one(".lbl-dcto img[alt]")
            if etiqueta is not None and compacto(etiqueta["alt"]) not in compacto(texto):
                texto = limpio(f"{texto} {etiqueta['alt']}")
            if texto:
                cond.append(texto)
        m = re.search(r"/(\d+)/?$", urlparse(link).path)
        marca = it.select_one(".prod-cats a")
        mon = it.select_one(".product-prices .mon")  # «$» o «U$S» (electrodomésticos)
        out.append(producto(a.get_text(" "), link, precio, antes, precio_con, " · ".join(dict.fromkeys(cond)),
                            marca.get_text(" ") if marca else "", m.group(1) if m else "",
                            "U$S" if mon is not None and "U" in mon.get_text().upper() else "$"))
    return out[:MAX_PRODUCTOS]


def _nombre_teaser(t: dict) -> str:
    return str(t.get("<Name>k__BackingField") or t.get("Name") or t.get("name") or "")


def productos_vtex_catalogo(datos, base: str) -> list[dict]:
    """Los productos de una colección VTEX que devuelve /api/catalog_system/pub/products/search (El
    Dorado): precio, el de lista si es más alto y sus promos por cantidad («6x5», «2da al 50%»)."""
    out = []
    for p in datos if isinstance(datos, list) else []:
        it = (p.get("items") or [{}])[0]
        of = ((it.get("sellers") or [{}])[0].get("commertialOffer") or {})
        precio = numero(of.get("Price"))
        if not precio:
            continue
        teasers = of.get("Teasers") or of.get("teasers") or []
        link = p.get("link") or (f"{base}/{p['linkText']}/p" if p.get("linkText") else "")
        # «/Bebidas/Refrescos/» → «Bebidas > Refrescos» (como eldorado_rest.py).
        cats = [c for c in (p.get("categories") or []) if isinstance(c, str)]
        categoria = cats[0].strip("/").replace("/", " > ") if cats else ""
        out.append(producto(p.get("productName") or "", link, precio, numero(of.get("ListPrice")), None,
                            " · ".join(dict.fromkeys(n for n in map(_nombre_teaser, teasers) if n)),
                            p.get("brand") or "", it.get("ean") or it.get("itemId") or "", categoria=categoria))
    return out[:MAX_PRODUCTOS]


def total_vtex(r) -> int | None:
    """Cuántos productos tiene la colección: VTEX lo dice en la cabecera «resources: 0-49/11»."""
    m = re.search(r"/(\d+)$", (r.headers.get("resources") or "") if r is not None else "")
    return int(m.group(1)) if m else None


def url_tata_coleccion(cid: str, primeros: int = MAX_PRODUCTOS) -> str:
    facetas = [{"key": "productClusterIds", "value": str(cid)},
               {"key": "channel", "value": '{"salesChannel":"4","regionId":""}'},
               {"key": "locale", "value": "es-uy"}]
    variables = {"first": primeros, "after": "0", "sort": "score_desc", "term": "", "selectedFacets": facetas}
    return f"{TATA_BUSCADOR}?operationName=ProductsQuery&variables={quote(json.dumps(variables))}"


def productos_tata(datos: dict) -> tuple[list[dict], int | None]:
    """Los productos del buscador de Ta-Ta (el nodo de la búsqueda de los lunes) y el total."""
    prods = (((datos or {}).get("data") or {}).get("search") or {}).get("products") or {}
    out = []
    for e in prods.get("edges") or []:
        n = e.get("node") or {}
        of = ((n.get("offers") or {}).get("offers") or [{}])[0]
        precio = numero(of.get("price") or (n.get("offers") or {}).get("lowPrice"))
        if not precio:
            continue
        cond = "precio en pesos: la página lo muestra en dólares" if n.get("hasMulticurrencyPrice") else ""
        out.append(producto(n.get("name") or "", f"https://www.tata.com.uy/{n.get('slug')}/p", precio,
                            numero(of.get("listPrice")), None, cond, (n.get("brand") or {}).get("name") or "",
                            n.get("gtin") or n.get("sku") or ""))
    return out[:MAX_PRODUCTOS], (prods.get("pageInfo") or {}).get("totalCount")


def productos_de_la_fila(grupo: list[dict]) -> tuple[list[dict], int | None, list[str]]:
    """Los productos de las colecciones a las que llevan los banners de una fila (los unidos incluidos),
    sin repetir; cuántos tienen en total esas colecciones y sus links."""
    todos = grupo + [e for g in grupo for e in g.get("extras", [])]
    prods, links, vistos, total = [], [], set(), 0
    for g in todos:
        de = g.get("productos_de")
        if not de or de in links:
            continue
        links.append(de)
        total += g.get("productos_total") or len(g.get("productos") or [])
        for x in g.get("productos") or []:
            if x["link"] not in vistos:
                vistos.add(x["link"])
                prods.append(x)
    return prods[:MAX_PRODUCTOS], (total or None), links


def iso_a_fecha_uy(s: str | None):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UY)
    except ValueError:
        return None


def tiene_fechas_vencidas(texto, hoy) -> bool:
    d, h = rango_fechas(texto, hoy)
    return bool(h and h < hoy) or bool(d and d > hoy)


# --------------------------------------------------------------------------- GDU

GDU_TIENDA = {"disco": ["Disco"], "devoto": ["Devoto"], "geant": ["Géant"]}
GDU_INSTITUCIONAL = ["ayudanos-a-prevenir-fraudes", "medios-de-pago", "tarjeta-mas", "misolicitud.santander",
                     "hipercard", "salon-del-vino", "zonas-horarios", "/info/cupones", "/info/catalogos",
                     "fresh-market", "apps.apple", "play.google", "/sucursales"]
TITULOS_GENERALES = re.compile(r"precios y pagos|generales|newsletter|servicio de entrega|consentimiento|"
                               r"gift card|^tarjeta m[aá]s$|hipercard|^mi descuento$|sal[oó]n del vino|"
                               r"cupones de descuento|promociones por cantidad|pol[ií]tica|privacidad|"
                               r"cambios|devoluciones|compra online|^titulo$|^espacio$", re.I)


def gdu_tiendas(store: str):
    return GDU_TIENDA.get((store or "").strip().lower(), list(GDU))


def gdu_cms(web: Web, coleccion: str):
    r = web.pedir("POST", GDU_CMS, json={"collectionName": coleccion},
                  headers={"Origin": GDU_MICRO, "Referer": GDU_MICRO + "/"})
    return r.json() if r is not None else []


def gdu_fecha(s):
    try:
        return dt.date.fromisoformat((s or "")[:10]) if s else None
    except ValueError:
        return None


def recolectar_gdu(web: Web, hoy: dt.date, cache_landing: dict):
    items = []
    # 1) bases y condiciones de GDU (las mismas que muestra /bases-de-promociones)
    for x in gdu_cms(web, "terminosycondiciones"):
        titulo = limpio(x.get("titulo"))
        if x.get("mostrar_en_front") is False or TITULOS_GENERALES.search(titulo):
            continue
        desde, hasta = gdu_fecha(x.get("fechaInicio")), gdu_fecha(x.get("fechaFin"))
        texto = html_a_texto(x.get("cuerpo"))
        if not (desde or hasta) and not re.search(r"%|off|gratis|2x1|3x2", titulo, re.I):
            continue
        if not activo(desde, hasta, hoy):
            continue
        d_txt, h_txt = rango_fechas(texto, hoy)
        if d_txt or h_txt:  # el texto que lee el cliente manda (el CMS a veces tiene un fin de relleno)
            desde, hasta = d_txt or desde, h_txt or hasta
        if not activo(desde, hasta, hoy):
            continue
        for cad in gdu_tiendas(x.get("store")):
            items.append(item(cad, "bases", titulo, texto=texto, resumen=f"{titulo}: {texto[:280]}",
                              desde=desde, hasta=hasta, vig_origen="texto" if (d_txt or h_txt) else "dato",
                              fuente=f"https://{GDU[cad]}/bases-de-promociones"))
    # 2) catálogos (folletos en Flipsnack) vigentes
    for x in gdu_cms(web, "catalogospdf"):
        desde, hasta = gdu_fecha(x.get("fechaInicio")), gdu_fecha(x.get("fechaFin"))
        if not x.get("activado") or not desde or not hasta or not activo(desde, hasta, hoy) or hasta < desde:
            continue
        nombre = limpio(x.get("nombreCatalogo"))
        if "prueba" in nombre.lower():
            continue
        for cad in gdu_tiendas(x.get("store")):
            items.append(item(cad, "catalogo", nombre, resumen=f"Catálogo «{nombre}»", desde=desde,
                              hasta=hasta, vig_origen="dato", fuente=x.get("url") or "",
                              imagen=x.get("imagen") or "", descriptor=nombre))
    # 3) portada de cada cadena: carrusel principal, banners y distintivos de producto
    for cad, dom in GDU.items():
        r = web.get(f"https://{dom}/")
        if r is None:
            continue
        soup = BeautifulSoup(r.text, "lxml")
        base = f"https://{dom}/"

        def info(img):
            # GDU carga diferido: la imagen real viene en data-lazy-src (desde el 23/12/2026; antes en
            # data-splide-lazy) y el src es un gif vacío «data:…» que no sirve como banner.
            src = (img.get("data-lazy-src") or img.get("data-splide-lazy") or img.get("data-image-src")
                   or img.get("src") or "")
            a = img.find_parent("a")
            href = urljoin(base, a.get("href")) if a is not None and a.get("href") else ""
            return ("" if src.startswith("data:") else src), limpio(img.get("alt")), href

        principal = soup.select_one("section.full-slider-container")
        en_principal = set()
        if principal is not None:
            # Cada diapositiva es un .cml-slider-item (desde el 23/12/2026) o un .splide__slide (antes).
            # Si un día vienen las dos clases anidadas, la misma imagen cuenta una sola vez.
            slides = []
            for sl in principal.select(".cml-slider-item, .splide__slide"):
                img = sl.find("img")
                if img is not None and id(img) not in en_principal:
                    en_principal.add(id(img))
                    slides.append(img)
            for i, img in enumerate(slides, 1):
                src, alt, href = info(img)
                items.append(item(cad, "banner", alt, imagen=src, link=href, descriptor=alt,
                                  posicion=f"Carrusel principal {i}/{len(slides)}", orden=i,
                                  fuente=base))
        k, vistos = 0, set()
        for img in soup.find_all("img"):
            if id(img) in en_principal or img.find_parent(class_="product-item") is not None:
                continue
            src, alt, href = info(img)
            if "strapi-uploads" not in src or src in vistos or not href:
                continue
            if any(x in href.lower() for x in GDU_INSTITUCIONAL) or "/products/category/" in href:
                continue
            vistos.add(src)
            k += 1
            items.append(item(cad, "banner", alt, imagen=src, link=href, descriptor=alt,
                              posicion=f"Banner de portada {k}", orden=100 + k, fuente=base))
        vistos = set()
        for img in soup.select(".cucarda-icon img"):
            alt, src = limpio(img.get("alt")), img.get("data-image-src") or ""
            if not alt or alt in vistos or "strapi" not in src:
                continue
            vistos.add(alt)
            desde, hasta = rango_fechas(alt, hoy)
            nombre = limpio(re.sub(r"\(.*?\)|\bcuca\b|\d{1,2}/\d{1,2}(/\d{2,4})?|\bal\b", " ", alt, flags=re.I))
            items.append(item(cad, "distintivo", nombre, resumen=f"Distintivo en productos: «{alt}»",
                              desde=desde, hasta=hasta, vig_origen="texto" if (desde or hasta) else "",
                              imagen=src, fuente=base, descriptor=alt))
    # nombre de la colección a la que lleva cada banner (título de la landing) y los productos que
    # muestra. Se abre en el sitio de cada cadena: la misma colección tiene otro precio en Géant.
    for it in items:
        if it["tipo"] != "banner" or not it["link"]:
            continue
        m = re.search(r"/productos/landing/(GR_COL_\d+)", it["link"])
        if m:
            cid, dom = m.group(1), urlparse(it["link"]).netloc
            url = f"https://{dom}/productos/landing/{cid}"
            if (dom, cid) not in cache_landing:
                r = web.get(url)
                nombre, prods = "", []
                if r is not None:
                    t = BeautifulSoup(r.text, "lxml").title
                    nombre = limpio(re.sub(r"^Resultados de", "", t.get_text() if t else "", flags=re.I))
                    prods = productos_gdu(r.text, f"https://{dom}/")
                cache_landing[(dom, cid)] = (nombre, prods)
            it["coleccion"], it["productos"] = cache_landing[(dom, cid)]
            if it["productos"]:
                it["productos_de"] = url
        else:
            m = re.search(r"/landing/([\w-]+)", it["link"])
            if m:
                it["coleccion"] = m.group(1).replace("-", " ")
        it["descriptor"] = limpio(f"{it['descriptor']} {it.get('coleccion', '')} "
                                  f"{' '.join(parse_qs(urlparse(it['link']).query).get('utmi_pc', []))}")
    return items


def recolectar_santander(web: Web, hoy: dt.date):
    """Bases de Santander: las promos de bancos en GDU tienen sus bases acá, no en la web de GDU."""
    r = web.get("https://www.santander.com.uy/bases-y-condiciones-de-promociones")
    if r is None:
        return []
    soup = BeautifulSoup(r.text, "lxml")
    items = []
    for it in soup.select("div.accordion-item")[:250]:  # vienen de la más nueva a la más vieja
        h, b = it.select_one(".accordion-header"), it.select_one(".accordion-body")
        if h is None or b is None:
            continue
        titulo, cuerpo = limpio(h.get_text(" ")), b.get_text("\n", strip=True)
        campos = {}
        for m in re.finditer(r"(Fecha|Vigencia|Beneficio|Alcance|Locales adheridos|Operativa|Tope[^:\n]{0,30})"
                             r"\s*:\s*\n?(.*?)(?=\n(?:Fecha|Vigencia|Beneficio|Alcance|Locales adheridos|"
                             r"Operativa|Tope[^:\n]{0,30})\s*:|\Z)", cuerpo, re.S):
            campos[m.group(1).split()[0].lower()] = limpio(m.group(2))
        donde = norm(titulo + " " + campos.get("locales", ""))
        cadenas = [c for c, pat in [("Disco", r"\bdisco\b"), ("Devoto", r"\bdevoto\b"), ("Géant", r"\bgeant\b"),
                                    ("Ta-Ta", r"\bta ?ta\b"), ("El Dorado", r"el dorado")] if re.search(pat, donde)]
        if not cadenas:
            continue
        desde, hasta = rango_fechas(campos.get("fecha") or campos.get("vigencia") or cuerpo, hoy)
        if not (desde or hasta) or not activo(desde, hasta, hoy):
            continue
        corto = limpio(re.sub(r"^(disco|devoto|geant|g[eé]ant|,|y|\s)+-\s*", "", titulo, flags=re.I))
        resumen = f"{corto}: {campos.get('beneficio', '')}"
        if campos.get("tope"):
            resumen += f" Tope: {campos['tope']}."
        for cad in cadenas:
            items.append(item(cad, "bases", titulo, texto=limpio(cuerpo), resumen=limpio(resumen),
                              desde=desde, hasta=hasta, vig_origen="texto",
                              fuente="https://www.santander.com.uy/bases-y-condiciones-de-promociones",
                              nota="Bases publicadas por Santander"))
    return items


# --------------------------------------------------------------------------- Ta-Ta

def draft_a_texto(s: str) -> str:
    try:
        return "\n".join(b.get("text", "") for b in json.loads(s).get("blocks", []))
    except (ValueError, AttributeError):
        return html_a_texto(s)


def recolectar_tata(web: Web, hoy: dt.date):
    items = []
    base = "https://www.tata.com.uy"
    # 1) bases: /beneficios-y-promociones (CMS de FastStore, JSON público)
    r = web.get(f"{base}/page-data/beneficios-y-promociones/page-data.json")
    if r is not None:
        edges = r.json()["result"]["data"]["allCmsInstitutionalPage"]["edges"]
        for e in edges:
            n = e["node"]
            slug = ((n.get("seo") or {}).get("siteMetadataWithSlug") or {}).get("slug", "")
            if slug == "/beneficios-y-promociones":
                titulo = None
                for s in n["sections"]:
                    if s["name"] != "RichText":
                        continue
                    d = s["data"]
                    titulo = limpio(d.get("textTitle") or "")
                    texto = draft_a_texto(d.get("richText") or "")
                    if not titulo or TITULOS_GENERALES.search(titulo):
                        continue
                    desde, hasta = rango_fechas(texto, hoy)
                    if not activo(desde, hasta, hoy):
                        continue
                    primera = limpio(" ".join(l for l in texto.split("\n") if l.strip())[:520])
                    items.append(item("Ta-Ta", "bases", titulo, texto=limpio(texto),
                                      resumen=f"{titulo}: {primera}", desde=desde, hasta=hasta,
                                      vig_origen="texto" if (desde or hasta) else "",
                                      fuente=f"{base}/beneficios-y-promociones"))
            elif slug == "/revista":
                for s in n["sections"]:
                    m = re.search(r'src=\\?"([^"\\]+)', json.dumps(s["data"]))
                    if m:
                        items.append(item("Ta-Ta", "catalogo", "Revista Ta-Ta", resumen="Revista de ofertas (PDF)",
                                          fuente=m.group(1), descriptor="revista"))
    # 2) portada: carrusel principal y banners promocionales
    r = web.get(f"{base}/page-data/index/page-data.json")
    if r is not None:
        secciones = r.json()["result"]["data"]["cmsHome"]["sections"]
        k = 0
        for s in secciones:
            d = s.get("data") or {}
            if s["name"] == "Carousel":
                todos = d.get("allItems") or []
                for i, x in enumerate(todos, 1):
                    src = next((y.get("srcSet") for y in x.get("sources", []) if "min-width" in y.get("media", "")), "")
                    locs = [l for l in (x.get("locations") or []) if l]
                    href = urljoin(base, x.get("href") or "") if x.get("href") else ""
                    camp = " ".join(parse_qs(urlparse(href).query).get("utm_campaign", []))
                    items.append(item("Ta-Ta", "banner", x.get("alt") or "", imagen=src, link=href,
                                      descriptor=f"{x.get('alt') or ''} {camp}".replace("_", " "),
                                      posicion=f"Carrusel principal {i}/{len(todos)}", orden=i, fuente=base + "/",
                                      nota=("Solo en " + ", ".join(locs)) if locs else ""))
            elif s["name"] == "NavigationCategory":
                for x in d.get("banners") or []:
                    if "mailing" in (x.get("href") or "").lower():
                        items.append(item("Ta-Ta", "catalogo", "Mailing / revista de ofertas",
                                          resumen="Mailing de ofertas (revista en grupovierci.uy)",
                                          fuente=x.get("href"), descriptor="mailing revista"))
            elif s["name"] == "PromotionalBanner":
                for x in d.get("allItems") or []:
                    src0 = next((y for y in x.get("sources", []) if "min-width" in y.get("media", "")), None)
                    if not src0:
                        continue
                    k += 1
                    href = urljoin(base, src0.get("href") or "") if src0.get("href") else ""
                    camp = " ".join(parse_qs(urlparse(href).query).get("utm_campaign", []))
                    items.append(item("Ta-Ta", "banner", src0.get("alt") or "", imagen=src0.get("srcSet", ""),
                                      link=href, descriptor=f"{src0.get('alt') or ''} {camp}".replace("_", " "),
                                      posicion=f"Banner de portada {k}", orden=100 + k, fuente=base + "/"))
    # los productos de la colección a la que lleva cada banner (/coleccion/8852): un pedido por colección
    cache: dict[str, tuple[list[dict], int | None]] = {}
    for it in items:
        m = re.match(r"/coleccion/(\d+)", urlparse(it.get("link") or "").path)
        if it["tipo"] != "banner" or not m or urlparse(it["link"]).netloc != urlparse(base).netloc:
            continue
        cid = m.group(1)
        if cid not in cache:
            r = web.get(url_tata_coleccion(cid))
            try:
                cache[cid] = productos_tata(r.json()) if r is not None else ([], None)
            except ValueError:
                cache[cid] = ([], None)
        it["productos"], it["productos_total"] = cache[cid]
        if it["productos"]:
            it["productos_de"] = f"{base}/coleccion/{cid}"
    return items


# --------------------------------------------------------------------------- El Dorado

def vtex_io_bloques(html: str) -> dict:
    for m in re.finditer(r"<script[^>]*>(.*?)</script>", html, re.S):
        s = m.group(1).strip()
        if s.startswith('{"store.') or s.startswith('{"vtex.store'):
            try:
                return json.loads(s)
            except ValueError:
                pass
    return {}


def _recorrer(o, clave):
    if isinstance(o, dict):
        if clave in o:
            yield o
        for v in o.values():
            yield from _recorrer(v, clave)
    elif isinstance(o, list):
        for v in o:
            yield from _recorrer(v, clave)


def bloque_activo(b, ahora: dt.datetime) -> bool:
    if b.get("isActive") is False:
        return False
    ini, fin = iso_a_fecha_uy(b.get("startDate")), iso_a_fecha_uy(b.get("endDate") or b.get("finalDate"))
    return not ((ini and ini > ahora) or (fin and fin < ahora))


def fechas_bloque(b):
    ini, fin = iso_a_fecha_uy(b.get("startDate")), iso_a_fecha_uy(b.get("endDate") or b.get("finalDate"))
    return (ini.date() if ini else None), (fin.date() if fin else None)


def recolectar_eldorado(web: Web, hoy: dt.date, ahora: dt.datetime, cache_col: dict):
    items = []
    base = "https://www.eldorado.com.uy"
    # 1) bases: /promos (bloques de texto programados, con fecha de alta y baja)
    r = web.get(f"{base}/promos")
    if r is not None:
        ext = vtex_io_bloques(r.text)
        ultima_imagen = ""
        for k, v in ext.items():
            if not k.endswith("custom-landing"):
                continue
            for b in _recorrer([v.get("props") or {}, v.get("content") or {}], "blockType"):
                if b.get("blockType") == "Main Banner":
                    ultima_imagen = ((b.get("bannerImages") or [{}])[0].get("imageDesktop") or "") \
                        if bloque_activo(b, ahora) else ""
                    continue
                if b.get("blockType") != "Rich Text" or not bloque_activo(b, ahora):
                    continue
                textos = [limpio(re.sub(r"[#*]+", " ", t.get("sectionText", ""))) for t in b.get("texts") or []]
                textos = [t for t in textos if t]
                if not textos or TITULOS_GENERALES.search(textos[0]) or "PROMOCIONES ONLINE" in textos[0]:
                    continue
                titulo, cuerpo = textos[0], " ".join(textos[1:])
                if TITULOS_GENERALES.search(titulo) or tiene_fechas_vencidas(cuerpo, hoy):
                    continue
                d1, h1 = fechas_bloque(b)
                d2, h2 = rango_fechas(cuerpo, hoy)
                items.append(item("El Dorado", "bases", titulo, texto=cuerpo, resumen=f"{titulo}: {cuerpo[:300]}",
                                  desde=d2 or d1, hasta=h2 or h1, vig_origen="texto" if (d2 or h2) else "dato",
                                  fuente=f"{base}/promos", imagen=ultima_imagen))
    # 2) portada: bloques programados (carrusel principal, banners) y cintas del encabezado
    r = web.get(f"{base}/")
    if r is not None:
        ext = vtex_io_bloques(r.text)
        k, hero = 0, None
        for clave, v in ext.items():
            if clave.endswith("custom-home"):
                for b in _recorrer([v.get("props") or {}, v.get("content") or {}], "blockType"):
                    if not bloque_activo(b, ahora) or str(b.get("__editorItemTitle", "")).lower().startswith("tabs"):
                        continue
                    titulo_ed = b.get("__editorItemTitle") or ""
                    d, h = fechas_bloque(b)
                    imgs = []
                    if b.get("blockType") == "Main Banner":
                        imgs = [(x.get("imageDesktop"), x.get("url")) for x in b.get("bannerImages") or []]
                    elif b.get("blockType") == "Product List Banner" and b.get("bannerImage"):
                        imgs = [(b.get("bannerImage"), b.get("bannerImageUrl"))]
                    elif b.get("blockType") == "Images Group":
                        for g in b.get("imagesGroups") or []:
                            for n in ("first", "second", "third"):
                                if g.get(f"{n}Image") and g.get(f"{n}Url"):
                                    imgs.append((g.get(f"{n}Image"), g.get(f"{n}Url")))
                    if not imgs:
                        continue
                    es_hero = hero is None and b.get("blockType") == "Main Banner"
                    if es_hero:
                        hero = titulo_ed
                    for i, (src, url) in enumerate(imgs, 1):
                        href = urljoin(base + "/", url or "")
                        if es_hero:
                            pos, orden = f"Carrusel principal {i}/{len(imgs)}", i
                        else:
                            k += 1
                            pos, orden = f"Banner de portada {k}", 100 + k
                        etiqueta = limpio(re.sub(r"\b(banner|carru|carrou)\b", " ", titulo_ed, flags=re.I))
                        ruta = urlparse(href).path.strip("/").replace("-", " ")
                        nombre = ruta if es_hero and len(imgs) > 1 else etiqueta
                        items.append(item("El Dorado", "banner", "" if nombre.isdigit() else nombre,
                                          imagen=src, link=href,
                                          descriptor=limpio(f"{etiqueta} {urlparse(href).path.strip('/').replace('-', ' ')}"),
                                          posicion=pos, orden=orden, fuente=base + "/",
                                          desde=None if es_hero and len(imgs) > 1 else d,
                                          hasta=None if es_hero and len(imgs) > 1 else h,
                                          vig_origen="" if es_hero and len(imgs) > 1 else ("dato" if (d or h) else ""),
                                          nota=f"Bloque «{titulo_ed}»"))
            elif "huinchas" in clave:
                cintas = [x for x in _recorrer([v.get("props") or {}, v.get("content") or {}], "text") if x.get("slideActive") is not False]
                activas = [x for x in cintas if bloque_activo(x, ahora)]
                for i, x in enumerate(activas, 1):
                    txt = limpio(re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"(\1)", x["text"]).replace("*", ""))
                    if re.search(r"decreto|estafa|veda", txt, re.I):
                        continue
                    d, h = fechas_bloque(x)
                    m = re.search(r"\]\(([^)]+)\)", x["text"])
                    items.append(item("El Dorado", "cinta", txt, resumen=txt, desde=d, hasta=h,
                                      vig_origen="dato" if (d or h) else "",
                                      link=urljoin(base + "/", m.group(1)) if m else "", fuente=base + "/",
                                      posicion=f"Cinta superior {i}/{len(activas)}", orden=50 + i, descriptor=txt))
    # nombre de la colección VTEX a la que llevan los banners (/788?map=productClusterIds) y sus
    # productos: el mismo pedido, con 50 filas
    for it in items:
        m = re.search(r"/(\d+)\?map=productClusterIds", it.get("link") or "")
        if it["tipo"] != "banner" or not m:
            continue
        cid = m.group(1)
        if cid not in cache_col:
            rr = web.get(f"{base}/api/catalog_system/pub/products/search?fq=productClusterIds:{cid}"
                         f"&_from=0&_to={MAX_PRODUCTOS - 1}")
            nombre, prods, total = "", [], None
            try:
                datos = rr.json() if rr is not None else []
                nombre = (datos[0].get("productClusters") or {}).get(cid, "") if datos else ""
                prods, total = productos_vtex_catalogo(datos, base), total_vtex(rr)
            except (ValueError, IndexError, AttributeError):
                pass
            cache_col[cid] = (nombre, prods, total)
        it["coleccion"], it["productos"], it["productos_total"] = cache_col[cid]
        if it["productos"]:
            it["productos_de"] = f"{base}/{cid}?map=productClusterIds"
        it["descriptor"] = limpio(f"{it['descriptor']} {it['coleccion']}")
    # 3) catálogos
    r = web.get(f"{base}/nuestros-catalogos")
    if r is not None:
        for clave, v in vtex_io_bloques(r.text).items():
            for b in _recorrer([v.get("props") or {}, v.get("content") or {}], "imagesGroups"):
                if not b.get("programmedBlock") or not bloque_activo(b, ahora):
                    continue
                d, h = fechas_bloque(b)
                for g in b.get("imagesGroups") or []:
                    for n in ("first", "second", "third"):
                        url = g.get(f"{n}Url")
                        if url:
                            nombre = url.strip("/").replace("catalogo-", "").replace("-", " ").title()
                            items.append(item("El Dorado", "catalogo", f"Catálogo {nombre}",
                                              resumen=f"Catálogo «{nombre}»", desde=d, hasta=h, vig_origen="dato",
                                              fuente=urljoin(base + "/", url), imagen=g.get(f"{n}Image") or "",
                                              descriptor=nombre))
    return items


# --------------------------------------------------------------------------- bancos (complemento)

def recolectar_bancos(web: Web, hoy: dt.date):
    items = []
    vistos = set()
    for q in ["tata", "dorado", "disco", "devoto", "geant"]:
        r = web.get(f"https://beneficios.brou.com.uy/search/{q}")
        if r is None:
            continue
        try:
            lista = r.json()
        except ValueError:
            continue
        for x in lista:
            if x.get("slug") in vistos:
                continue
            vistos.add(x.get("slug"))
            texto = limpio(f"{x.get('headline_texto', '')}. {x.get('full_texto', '')} "
                           f"{html_a_texto(x.get('descripcion'))} {html_a_texto(x.get('condiciones'))}")
            donde = norm(texto)
            cadenas = [c for c, pat in [("Disco", r"\bdisco\b"), ("Devoto", r"\bdevoto\b"), ("Géant", r"\bgeant\b"),
                                        ("Ta-Ta", r"\bta ?ta\b"), ("El Dorado", r"el dorado")] if re.search(pat, donde)]
            if not cadenas:
                continue
            hasta = None
            try:
                hasta = dt.datetime.strptime(x.get("valido") or "", "%d/%m/%Y").date()
            except ValueError:
                pass
            desde, h2 = rango_fechas(texto, hoy)
            hasta = hasta or h2
            if not activo(desde, hasta, hoy):
                continue
            titulo = limpio(x.get("headline_texto"))
            resumen = f"BROU – {titulo}: {limpio(html_a_texto(x.get('descripcion')))[:260]}"
            for cad in cadenas:
                items.append(item(cad, "banco", f"BROU {titulo}", texto=texto, resumen=resumen, desde=desde,
                                  hasta=hasta, vig_origen="dato",
                                  fuente=f"https://beneficios.brou.com.uy/{x.get('nombrewebcategoria')}/{x.get('slug')}",
                                  descriptor=f"brou recompensa {titulo}"))
    r = web.get("https://www.midinero.com.uy/beneficio/el-dorado/")
    if r is not None:
        s = BeautifulSoup(r.text, "lxml")
        for t in s(["script", "style", "nav", "header", "footer"]):
            t.decompose()
        texto = limpio((s.find("main") or s.body).get_text(" "))
        m = re.search(r"(\d{1,2}% de ahorro.*?)(Copiar Link|$)", texto)
        texto = m.group(1) if m else texto[:800]
        desde, hasta = rango_fechas(texto, hoy)
        if activo(desde, hasta, hoy):
            items.append(item("El Dorado", "banco", "Midinero – El Dorado", texto=texto,
                              resumen=f"Midinero: {texto[:300]}", desde=desde, hasta=hasta, vig_origen="texto",
                              fuente="https://www.midinero.com.uy/beneficio/el-dorado/",
                              descriptor="midinero lunes rinden"))
    return items


# --------------------------------------------------------------------------- imágenes y OCR

def bajar_imagenes(web: Web, items, carpeta: Path):
    """Baja la imagen de cada banner y le anota su huella (sha1 de los bytes): con ella Valentina
    lee cada banner una sola vez aunque siga en la portada varios días."""
    carpeta.mkdir(parents=True, exist_ok=True)
    hechas = {}
    for it in items:
        url = it.get("imagen")
        if it["tipo"] not in ("banner",) or not url:
            continue
        if url not in hechas:
            ext = Path(urlparse(url).path).suffix.lower()
            ext = ext if ext in (".jpg", ".jpeg", ".png", ".gif", ".webp") else ".png"
            nombre = re.sub(r"[^a-z0-9]+", "-", compacto(it["cadena"]) + f"-{it['orden']:03d}-"
                            + norm(it["descriptor"] or "banner")[:40]).strip("-") + ext
            r = web.get(url, pausa=0.3)
            if r is None:
                hechas[url] = ("", "")
                continue
            (carpeta / nombre).write_bytes(r.content)
            hechas[url] = (str(carpeta / nombre), hashlib.sha1(r.content).hexdigest())
        it["imagen_local"], it["imagen_hash"] = hechas[url]


def leer_imagenes(items):
    try:
        import numpy as np
        from PIL import Image
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        return "OCR no instalado (pip install rapidocr-onnxruntime): se saltea"
    motor = RapidOCR()
    cache = {}
    for it in items:
        p = it.get("imagen_local")
        if not p:
            continue
        if p not in cache:
            try:
                img = Image.open(p)
                img.seek(0)
                res, _ = motor(np.ascontiguousarray(np.array(img.convert("RGB"))[:, :, ::-1]))
                cache[p] = " | ".join(r[1] for r in (res or []) if r[2] > 0.5)
            except Exception as e:  # una imagen rara no corta la corrida
                cache[p] = f"(no se pudo leer: {type(e).__name__})"
        it["ocr"] = cache[p]
    return ""


# --------------------------------------------------------------------------- unir y armar filas

def puntaje(principal, otro) -> tuple[int, int]:
    blob = compacto(f"{otro.get('descriptor', '')} {otro.get('titulo', '')} {otro.get('ocr', '')} "
                    f"{otro.get('resumen', '') if otro['tipo'] in ('banco', 'cinta') else ''}")
    kw = claves(principal["titulo"])
    t = sum(1 for k in kw if k in blob)
    ents = [e for e in ENTIDADES if re.search(rf"\b{e}\b", norm(principal["titulo"] + " " + principal["texto"]).replace("hiper mas", "hipermas"))]
    e = sum(1 for x in ents if x in blob)
    return t, e


def orden_cadenas(nombres) -> list[str]:
    """Las cinco primero, en su orden; las demás (módulos de cadenas_extra) después, por nombre."""
    return [c for c in ORDEN_CADENAS if c in nombres] + sorted(c for c in nombres if c not in ORDEN_CADENAS)


def unir(items, hoy):
    """Une banners/bancos/distintivos/catálogos con las bases de la misma campaña."""
    filas = []
    por_cadena = {}
    for it in items:
        por_cadena.setdefault(it["cadena"], []).append(it)
    for cad in orden_cadenas(por_cadena):
        lista = por_cadena.get(cad, [])
        bases = [dict(x, extras=[]) for x in lista if x["tipo"] == "bases"]
        # banners que llevan al mismo lugar: una sola fila con todas sus posiciones
        banners, por_link = [], {}
        for b in sorted([x for x in lista if x["tipo"] in ("banner", "cinta")], key=lambda x: x["orden"]):
            clave_link = urlparse(b["link"]).path.rstrip("/") if b.get("link") else ""
            if clave_link and clave_link not in ("", "/", "/promos") and clave_link in por_link:
                por_link[clave_link]["extras"].append(b)
                continue
            nb = dict(b, extras=[])
            banners.append(nb)
            if clave_link:
                por_link[clave_link] = nb
        otros = [dict(x, extras=[]) for x in lista if x["tipo"] in ("distintivo", "catalogo")]
        # bancos: si dos páginas dicen lo mismo (mismos días y mismo %), una sola fila
        vistos_banco = {}
        for x in [dict(x, extras=[]) for x in lista if x["tipo"] == "banco"]:
            firma = (dias_de(x["texto"]), tuple(sorted(set(re.findall(r"(\d{1,2}) ?%", x["texto"])))))
            if firma in vistos_banco:
                vistos_banco[firma]["extras"].append(x)
            else:
                vistos_banco[firma] = x
                otros.append(x)
        # nivel 1: todo lo secundario contra las bases
        sueltos = []
        for o in banners + otros:
            mejor, mp = None, (0, 0)
            for b in ([] if (o.get("nota") or "").startswith("Solo en") else bases):
                t, e = puntaje(b, o)
                if t >= 1 and 2 * t + e >= 3 and 2 * t + e > 2 * mp[0] + mp[1]:
                    mejor, mp = b, (t, e)
            if mejor is not None:
                mejor["extras"].append(o)
            else:
                sueltos.append(o)
        # nivel 2: distintivos y catálogos contra banners sueltos (dan la vigencia del banner)
        banners_sueltos = [x for x in sueltos if x["tipo"] in ("banner", "cinta")]
        resto = []
        for o in sueltos:
            if o["tipo"] not in ("distintivo", "catalogo"):
                continue
            mejor, mt = None, 0
            for b in banners_sueltos:
                kw = claves(o["titulo"])
                blob = compacto(f"{b['descriptor']} {b.get('ocr', '')}")
                t = sum(1 for k in kw if k in blob)
                if kw and t >= max(1, min(2, len(kw))) and t > mt:
                    mejor, mt = b, t
            if mejor is not None:
                mejor["extras"].append(o)
            else:
                resto.append(o)
        conocidos = ("bases", "banner", "cinta", "banco", "distintivo", "catalogo")
        raros = [dict(x, extras=[]) for x in lista if x.get("tipo") not in conocidos]
        principales = bases + banners_sueltos + [x for x in sueltos if x["tipo"] == "banco"] + resto + raros
        for p in principales:
            filas.append(armar_fila(p, hoy))
    return filas


GENERICOS = {"", "anuncio", "destacado", "destacados", "banner", "generico"}
MAX_DIAS_IMAGEN = 183  # unos 6 meses


def texto_vigencia(desde, hasta) -> str:
    return f"{desde.strftime('%d/%m/%Y') if desde else '¿?'} – {hasta.strftime('%d/%m/%Y') if hasta else '¿?'}"


def fecha_de_imagen_dudosa(desde, hasta, hoy) -> bool:
    """Las fechas que el OCR lee en un banner a veces no tienen sentido (FarmaShop, «Mailing», el
    07/12/2026: «10/01/2027 – 07/12/2027»). Un banner que está hoy en la portada no arranca en el
    futuro ni dura más de unos 6 meses (contados desde que arranca o, si no se sabe, desde hoy):
    si pasa, esa fecha no se usa."""
    if desde and desde > hoy:
        return True
    return bool(hasta and (hasta - (desde or hoy)).days > MAX_DIAS_IMAGEN)


def tipo_de(p) -> str:
    """«Tipo» de la fila según de dónde sale: la página de un banco (o sus bases publicadas en las
    cadenas) es del banco; las bases, cintas, catálogos y distintivos son de la cadena. Un banner sin
    bases queda en blanco: lo dice la imagen, y la lee Valentina (lecturas_valentina.py)."""
    if p["tipo"] == "banco" or (p.get("nota") or "").startswith("Bases publicadas por"):
        return TIPO_BANCO
    if p["tipo"] == "banner":
        return ""
    return TIPO_CADENA


def armar_fila(p, hoy):
    grupo = [p] + p.get("extras", [])
    con_pos = sorted([g for g in grupo if g.get("posicion")] +
                     [e for g in grupo for e in g.get("extras", []) if e.get("posicion")], key=lambda x: x["orden"])
    banner = next((g for g in con_pos if g["tipo"] == "banner"), None)
    ocr = " / ".join(dict.fromkeys(g["ocr"] for g in grupo + ([banner] if banner else []) if g and g.get("ocr")))
    # texto claro
    if p["tipo"] in ("banner", "cinta"):
        alt = p["titulo"] if norm(p["titulo"]) not in GENERICOS else ""
        col = p.get("coleccion")
        sin_generico = re.sub(r"\b[\w-]+_[a-z]?\d+(\.\d+)?\b|\b(destacados?|anuncio)\b", "", p["descriptor"], flags=re.I)
        partes = [alt or col or limpio(sin_generico) or "Banner"]
        if col and compacto(col) not in compacto(partes[0]):
            partes.append(f"(lleva a: {col})")
        ruta = urlparse(p.get("link") or "").path
        if p["tipo"] == "banner" and not col and ruta not in ("", "/") and compacto(ruta) not in compacto(partes[0]):
            partes.append(f"(lleva a: {ruta})")
        oferta = oferta_en_imagen(ocr)
        if oferta:
            partes.append(f"— la imagen dice: {oferta}")
        promo = limpio(" ".join(partes))
        if p["tipo"] == "banner":
            promo = "[Banner] " + promo
    else:
        promo = p["resumen"] or p["titulo"]
    promo = re.sub(r"\s+([.,;:])", r"\1", promo)
    promo = re.sub(r"^BASES Y CONDICIONES( DE LA)? PROMOCI[OÓ]N\s*", "", promo, flags=re.I)
    promo = re.sub(r"T[eé]rminos y Condiciones de la promoci[oó]n\s*", "", promo)
    # vigencia: la de la fila; si no tiene, la de lo que se le unió; si no, la del OCR (si tiene sentido)
    desde, hasta, origen = p.get("desde"), p.get("hasta"), p.get("vig_origen")
    nota = ""
    for g in grupo[1:]:
        if not (desde or hasta) and (g.get("desde") or g.get("hasta")):
            desde, hasta, origen = g.get("desde"), g.get("hasta"), g.get("vig_origen") or "dato"
    if not (desde or hasta) and ocr:
        d, h = rango_fechas(ocr.replace("|", " "), hoy)
        if (d or h) and fecha_de_imagen_dudosa(d, h, hoy):
            nota = f"Fecha de la imagen dudosa (el OCR leyó {texto_vigencia(d, h)}): no se usa"
        elif d or h:
            desde, hasta, origen = d, h, "imagen"
    if desde or hasta:
        vig = texto_vigencia(desde, hasta)
        if origen == "imagen":
            vig += " (según la imagen)"
    else:
        vig = "" if nota else "No indicada"
    texto_todo = " ".join([p.get("texto", ""), p.get("resumen", ""), p["titulo"]] +
                          [g.get("texto", "") + " " + g.get("resumen", "") for g in grupo[1:] if g["tipo"] == "banco"])
    if p["tipo"] in ("banner", "cinta"):
        texto_todo += " " + p.get("descriptor", "") + " " + ocr
    dias = dias_de(texto_todo)
    medio = medio_de(texto_todo)
    solo_en = [g["nota"] for g in grupo if (g.get("nota") or "").startswith("Solo en")]
    if solo_en:
        medio = " · ".join(x for x in [medio] + solo_en if x)
    fuentes = list(dict.fromkeys([p["fuente"]] + [g["fuente"] for g in grupo[1:] if g.get("fuente")] +
                                 ([banner["link"]] if banner and banner.get("link") else [])))
    origen_txt = {"bases": "Bases y condiciones", "banner": "Banner de portada", "cinta": "Cinta del encabezado",
                  "banco": "Página del banco", "catalogo": "Catálogo / folleto",
                  "distintivo": "Distintivo en productos"}.get(p["tipo"], str(p["tipo"]).capitalize())
    unidos = sorted({ {"catalogo": "catálogo"}.get(g["tipo"], str(g["tipo"])) for g in grupo[1:]})
    if (p.get("nota") or "").startswith("Bases publicadas por"):
        origen_txt += " (" + p["nota"].replace("Bases publicadas por", "publicadas por") + ")"
    if unidos:
        origen_txt += " + " + ", ".join(unidos)
    if p["tipo"] == "bases":
        clave = f"bases|{p['cadena']}|{norm(p['titulo'])[:90]}"
    elif p["tipo"] in ("banner", "cinta"):
        clave = f"{p['tipo']}|{p['cadena']}|{norm(p['titulo'])}|{urlparse(p.get('link') or '').path}|" \
                f"{'' if (p['titulo'] or p.get('link')) else p.get('imagen')}"
    else:
        clave = f"{p['tipo']}|{p['cadena']}|{norm(p['titulo'])[:90]}"
    productos, total, colecciones = productos_de_la_fila(grupo)
    return {
        "cadena": p["cadena"], "promo": promo, "dias": dias, "medio_condicion": medio, "vigencia": vig,
        "desde": desde.isoformat() if desde else None, "hasta": hasta.isoformat() if hasta else None,
        "posicion": "; ".join(dict.fromkeys(g["posicion"] for g in con_pos)),
        "orden": con_pos[0]["orden"] if con_pos else 999,
        "fuente": fuentes[0] if fuentes else "", "otras_fuentes": fuentes[1:],
        # A dónde lleva el banner (Mi competencia lo pone en la tarjeta).
        "link": (banner or {}).get("link") or (p.get("link") if p["tipo"] in ("banner", "cinta") else "") or "",
        "imagen": (banner or {}).get("imagen") or p.get("imagen") or "",
        "imagen_local": (banner or {}).get("imagen_local") or p.get("imagen_local") or "",
        "imagen_hash": (banner or {}).get("imagen_hash") or p.get("imagen_hash") or "",
        "tipo": tipo_de(p),
        "origen": origen_txt, "nota": nota, "ocr": ocr[:600],
        "clave": hashlib.sha1(clave.encode()).hexdigest()[:16],
        "productos": productos, "productos_total": total, "productos_de": colecciones,
    }


# --------------------------------------------------------------------------- salida

def leer_anterior(ruta: Path | None, carpeta: Path, fecha: str) -> dict | None:
    """El JSON de la corrida anterior: el de --anterior o, si no vino, el último campanas_*.json de la
    carpeta de salida con fecha anterior a hoy. None si no hay (la primera corrida: todo es nuevo)."""
    if ruta is None:
        previas = sorted(p for p in carpeta.glob("campanas_*.json") if p.stem.split("_", 1)[1] < fecha)
        ruta = previas[-1] if previas else None
    if ruta is None or not Path(ruta).is_file():
        return None
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return datos if isinstance(datos, dict) else None


def nuevas_hoy(filas: list[dict], anterior: dict | None) -> tuple[list[dict], list[str]]:
    """Las filas de hoy que no estaban en la corrida anterior (misma «clave») y las cadenas que no se
    comparan porque en la anterior no se pudieron leer: si no, todo lo de esa cadena saldría como
    nuevo el día que vuelve."""
    if not anterior:
        return list(filas), []
    previas = {f.get("clave") for f in anterior.get("promos") or []}
    sin_leer = {c for c, x in (anterior.get("cadenas") or {}).items() if (x or {}).get("estado", "ok") != "ok"}
    nuevas = [f for f in filas if f["clave"] not in previas and f["cadena"] not in sin_leer]
    return nuevas, [c for c in orden_cadenas(sin_leer) if any(f["cadena"] == c for f in filas)]


def estado_de_cadenas(filas, sitios: dict[str, str], web: Web, fallos: dict[str, str], nuevas,
                      camino: str = "directo", desde_la_oficina: dict[str, str] | None = None) -> dict:
    """Por cadena: cuántas filas trae, cuántas son nuevas, si su sitio se pudo leer hoy y por qué
    camino salió («plataforma», «Valentina directo»). Las de `desde_la_oficina` (no se intentaron:
    DESDE_LA_OFICINA), con estado DESDE_OFICINA y su porqué."""
    out = {}
    desde_la_oficina = desde_la_oficina or {}
    for c in orden_cadenas(set(sitios) | {f["cadena"] for f in filas} | set(desde_la_oficina)):
        estado, detalle = web.estado_sitio(sitios[c]) if sitios.get(c) else ("ok", "")
        if c in desde_la_oficina:
            estado, detalle = DESDE_OFICINA, desde_la_oficina[c]
        if c in fallos:
            estado, detalle = NO_SE_PUDO, fallos[c]
        out[c] = {"filas": sum(f["cadena"] == c for f in filas), "nuevas": sum(f["cadena"] == c for f in nuevas),
                  "estado": estado, "detalle": detalle, "sitio": sitios.get(c, ""), "camino": camino}
    return out


COLUMNAS = [("Cadena", "cadena", 11), ("Promo (texto claro)", "promo", 70), ("Tipo", "tipo", 26), ("Días", "dias", 18),
            ("Medio de pago / condición", "medio_condicion", 32), ("Vigencia (desde–hasta)", "vigencia", 24),
            ("Posición en portada", "posicion", 26), ("Fuente (link)", "fuente", 40), ("Imagen (link)", "imagen", 40),
            ("Origen del dato", "origen", 26), ("Notas", "nota", 30), ("Texto leído en la imagen (OCR)", "ocr", 60)]


def filas_para_excel(filas: list[dict], cadenas: dict) -> list[dict]:
    """Las filas de la hoja «Promos de hoy», con un aviso arriba de cada cadena que no se pudo leer
    (aunque no tenga filas: así se ve que falta y no que no tiene campañas)."""
    out, avisadas = [], set()
    for c in orden_cadenas(set(cadenas) | {f["cadena"] for f in filas}):
        x = cadenas.get(c) or {}
        if x.get("estado") == DESDE_OFICINA and c not in avisadas:
            # No es que su sitio no contestó: no deja entrar al servidor y se baja desde la oficina.
            avisadas.add(c)
            out.append({"cadena": c, "promo": f"{DESDE_OFICINA.capitalize()}"
                        + (f" ({x['detalle']})" if x.get("detalle") else "") + ".",
                        "origen": "Aviso", "fuente": f"https://{x['sitio']}/" if x.get("sitio") else ""})
        if x.get("estado", "ok") != "ok" and c not in avisadas:
            avisadas.add(c)
            resto = " Lo de abajo sale de páginas de bancos." if any(f["cadena"] == c for f in filas) else ""
            out.append({"cadena": c, "promo": f"⚠️ {NO_SE_PUDO.capitalize()}"
                        + (f" ({x['detalle']})" if x.get("detalle") else "") + f": su sitio no contestó.{resto}",
                        "origen": "Aviso", "fuente": f"https://{x['sitio']}/" if x.get("sitio") else ""})
        out += [f for f in filas if f["cadena"] == c]
    return out


HOJA_PRODUCTOS = "Productos en promo"
COLUMNAS_PRODUCTOS = [("Cadena", "cadena", 11), ("Promo", "promo", 48), ("Producto", "nombre", 48),
                      ("Marca", "marca", 18), ("Moneda", "moneda", 8), ("Precio", "precio", 11),
                      ("Precio antes", "precio_antes", 12),
                      ("Precio con la condición", "precio_con", 13),
                      ("Lo que dice el producto (promo, banco, Hiper Más)", "condicion", 40),
                      ("Producto (link)", "link", 40), ("Colección del banner (link)", "coleccion", 40)]
PRECIOS = ("precio", "precio_antes", "precio_con")
LINKS_PRODUCTOS = ("link", "coleccion")


def filas_de_productos(filas: list[dict]) -> list[dict]:
    """Una fila por producto de cada promo, en el orden de «Promos de hoy»; si la colección tiene más de
    los que se listan, una fila al final que lo dice."""
    out = []
    for f in filas:
        prods = f.get("productos") or []
        if not prods:
            continue
        col = (f.get("productos_de") or [""])[0]
        out += [{"cadena": f["cadena"], "promo": f.get("promo") or "", **x, "coleccion": col} for x in prods]
        total = f.get("productos_total") or 0
        if total > len(prods):
            out.append({"cadena": f["cadena"], "promo": f.get("promo") or "", "coleccion": col,
                        "nombre": f"… y {total - len(prods)} más: están en la colección (link de la derecha)"})
    return out


def escribir_excel(ruta: Path, filas, nuevas, info, cadenas=None):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    for hoja, datos in [("Promos de hoy", filas_para_excel(filas, cadenas or {})), ("Nuevas hoy", nuevas)]:
        ws = wb.active if hoja == "Promos de hoy" else wb.create_sheet(hoja)
        ws.title = hoja
        ws.append([c[0] for c in COLUMNAS])
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F4E78")
            c.alignment = Alignment(vertical="center", wrap_text=True)
        for f in datos:
            ws.append([f.get(k) or "" for _, k, _ in COLUMNAS])
            fila = ws.max_row
            for j, (_, k, _) in enumerate(COLUMNAS, 1):
                cel = ws.cell(row=fila, column=j)
                cel.alignment = Alignment(vertical="top", wrap_text=k not in ("fuente", "imagen"))
                if k in ("fuente", "imagen") and str(cel.value).startswith("http"):
                    cel.hyperlink = cel.value
                    cel.font = Font(color="0563C1", underline="single")
            if f.get("origen") == "Aviso":
                ws.cell(row=fila, column=2).font = Font(bold=True, color="C00000")
        for j, (_, _, ancho) in enumerate(COLUMNAS, 1):
            ws.column_dimensions[ws.cell(row=1, column=j).column_letter].width = ancho
        ws.freeze_panes = "C2"
        ws.auto_filter.ref = ws.dimensions
        if hoja == "Nuevas hoy" and not datos:
            ws.append(["", "Nada nuevo respecto de la corrida anterior."])
    ws = wb.create_sheet(HOJA_PRODUCTOS)
    ws.append([c[0] for c in COLUMNAS_PRODUCTOS])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    productos = filas_de_productos(filas)
    for x in productos:
        ws.append([x.get(k) if k in PRECIOS else (x.get(k) or "") for _, k, _ in COLUMNAS_PRODUCTOS])
        fila = ws.max_row
        for j, (_, k, _) in enumerate(COLUMNAS_PRODUCTOS, 1):
            cel = ws.cell(row=fila, column=j)
            cel.alignment = Alignment(vertical="top", wrap_text=k not in LINKS_PRODUCTOS)
            if k in PRECIOS:
                cel.number_format = "#,##0.##"
            elif k in LINKS_PRODUCTOS and str(cel.value).startswith("http"):
                cel.hyperlink = cel.value
                cel.font = Font(color="0563C1", underline="single")
    for j, (_, _, ancho) in enumerate(COLUMNAS_PRODUCTOS, 1):
        ws.column_dimensions[ws.cell(row=1, column=j).column_letter].width = ancho
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions
    if not productos:
        ws.append(["", "Hoy ningún banner de Disco, Devoto, Géant, Ta-Ta o El Dorado lleva a una colección de productos."])
    ws = wb.create_sheet("Cómo se armó")
    for linea in info:
        ws.append([linea])
    ws.column_dimensions["A"].width = 140
    wb.save(ruta)


LEIDA_POR_VALENTINA = "imagen leída por Valentina"


def lineas_de_caminos(datos: dict) -> list[str]:
    """Una línea por cadena con el camino por el que salió: «plataforma» (la corrida del servidor),
    «Valentina directo» (la completó desde la nube) y, si Valentina leyó banners suyos, «+ imagen
    leída por Valentina»."""
    leidas = {f.get("cadena") for f in datos.get("promos") or [] if f.get("leida_por_valentina")}
    cadenas = datos.get("cadenas") or {}
    out = []
    for c in orden_cadenas(set(cadenas) | leidas):
        camino = (cadenas.get(c) or {}).get("camino") or "directo"
        out.append(f"{c}: {camino}" + (f" + {LEIDA_POR_VALENTINA}" if c in leidas else ""))
    return ["De dónde salió cada cadena: " + "; ".join(out) + "."] if out else []


def excel_desde_datos(datos: dict, ruta: Path) -> None:
    """El Excel del día a partir de su JSON: así se rehace igual después de completar cadenas desde la
    nube o de sumar las lecturas de Valentina, y en el servidor cuando ella sube el día enriquecido."""
    filas = datos.get("promos") or []
    nuevas_claves = set(datos.get("nuevas_hoy") or [])
    nuevas = [f for f in filas if f.get("clave") in nuevas_claves]
    info = list(datos.get("info") or []) + lineas_de_caminos(datos) + [f"Aviso: {x}" for x in datos.get("avisos") or []]
    escribir_excel(Path(ruta), filas, nuevas, info, datos.get("cadenas") or {})


def modulos_de_cadenas() -> list[Path]:
    """Las cadenas de cadenas/: un archivo por cadena con CADENA, BASE y recolectar(web, hoy). Los que
    empiezan con «_» son ayudantes compartidos; probar.py es para probarlas de a una."""
    carpeta = AQUI / "cadenas"
    if not carpeta.is_dir():
        return []
    return [f for f in sorted(carpeta.glob("*.py")) if not f.name.startswith("_") and f.name != "probar.py"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--salida", required=True, help="carpeta donde quedan el JSON, el Excel y los banners")
    ap.add_argument("--anterior", help="el JSON de la corrida anterior, para «Nuevas hoy» "
                    "(si no viene, el último campanas_*.json de --salida)")
    ap.add_argument("--fecha", help="AAAA-MM-DD (por defecto, hoy en Uruguay)")
    ap.add_argument("--sin-ocr", action="store_true", help="no leer el texto de las imágenes")
    ap.add_argument("--solo-modulos", action="store_true", help="correr solo las cadenas de cadenas/ (para probarlas)")
    ap.add_argument("--solo-cadenas", default="",
                    help="solo estas cadenas, separadas por coma (las que faltaron en la plataforma)")
    ap.add_argument("--camino", default="directo",
                    help="por dónde salió: «plataforma» o «Valentina directo» (queda en cada cadena del JSON)")
    a = ap.parse_args(argv)
    solo = {c.strip() for c in a.solo_cadenas.split(",") if c.strip()}

    def pedida(cadena: str) -> bool:
        return not solo or cadena in solo
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    t0 = time.time()
    ahora = dt.datetime.now(UY)
    if a.fecha:
        ahora = dt.datetime.combine(dt.date.fromisoformat(a.fecha), dt.time(12, 0), UY)
    hoy = ahora.date()
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    web = Web()
    items, tiempos, sitios, fallos = [], {}, {}, {}
    # Las que no dejan entrar al servidor: la corrida de la plataforma no las intenta (DESDE_LA_OFICINA).
    desde_la_oficina: dict[str, str] = {}
    # (nombre, cadenas que trae, si son sitios propios de esas cadenas, función). Santander y los
    # bancos son complemento de las cinco: corren si se pide cualquiera de ellas.
    grandes = [("GDU (Disco, Devoto, Géant)", list(GDU), True, lambda: recolectar_gdu(web, hoy, {})),
               ("Santander (bases)", list(ORDEN_CADENAS), False, lambda: recolectar_santander(web, hoy)),
               ("Ta-Ta", ["Ta-Ta"], True, lambda: recolectar_tata(web, hoy)),
               ("El Dorado", ["El Dorado"], True, lambda: recolectar_eldorado(web, hoy, ahora, {})),
               ("Bancos (BROU, Midinero)", list(ORDEN_CADENAS), False, lambda: recolectar_bancos(web, hoy))]
    for nombre, cubre, propias, fn in ([] if a.solo_modulos else grandes):
        if not any(pedida(c) for c in cubre):
            continue
        suyas = [c for c in cubre if pedida(c)] if propias else []
        t = time.time()
        sitios.update({c: SITIO[c] for c in suyas})
        try:
            nuevos = fn()
        except Exception as e:  # una fuente rota no corta las demás
            web.log.append(f"FALLÓ {nombre}: {type(e).__name__}: {e}")
            fallos.update(dict.fromkeys(suyas, f"error del programa: {type(e).__name__}"))
            nuevos = []
        items += nuevos
        tiempos[nombre] = round(time.time() - t, 1)
        print(f"{nombre}: {len(nuevos)} elementos en {tiempos[nombre]} s", flush=True)
    # los módulos de cadenas/ importan Web, item, activo y los ayudantes de texto de este archivo: que
    # usen este mismo módulo (y no una segunda copia) aunque se lo corra como programa
    sys.modules.setdefault("campanas_del_dia", sys.modules[__name__])
    if str(AQUI) not in sys.path:
        sys.path.insert(0, str(AQUI))
    for f in modulos_de_cadenas():
        nombre, t = f"cadenas/{f.name}", time.time()
        try:
            spec = importlib.util.spec_from_file_location(f"cadena_{f.stem}", f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            nombre = str(getattr(mod, "CADENA", f.stem))
            if not pedida(nombre):
                continue
            sitios[nombre] = urlparse(str(getattr(mod, "BASE", ""))).netloc
            if a.camino == "plataforma" and nombre in DESDE_LA_OFICINA:
                desde_la_oficina[nombre] = DESDE_LA_OFICINA[nombre]
                print(f"{nombre}: {DESDE_OFICINA} ({DESDE_LA_OFICINA[nombre]})", flush=True)
                continue
            nuevos = [x for x in (mod.recolectar(web, hoy) or []) if isinstance(x, dict) and x.get("cadena")]
        except Exception as e:  # un módulo roto no corta los demás
            web.log.append(f"FALLÓ {nombre}: {type(e).__name__}: {e}")
            fallos[nombre] = f"error del programa: {type(e).__name__}"
            nuevos = []
        items += nuevos
        tiempos[nombre] = round(time.time() - t, 1)
        print(f"{nombre}: {len(nuevos)} elementos en {tiempos[nombre]} s", flush=True)
    if solo:  # lo de los bancos que nombra a otras cadenas no se pidió
        items = [x for x in items if x.get("cadena") in solo]
    t = time.time()
    bajar_imagenes(web, items, salida / "banners" / hoy.isoformat())
    tiempos["Imágenes"] = round(time.time() - t, 1)
    aviso_ocr = "OCR desactivado (--sin-ocr)"
    if not a.sin_ocr:
        t = time.time()
        aviso_ocr = leer_imagenes(items) or "OCR con rapidocr (gratis, local)"
        tiempos["OCR"] = round(time.time() - t, 1)
    filas = unir(items, hoy)
    orden = orden_cadenas({f["cadena"] for f in filas})
    tipos_orden = ["Bases", "Página", "Cinta", "Banner", "Distintivo", "Catálogo"]
    filas.sort(key=lambda f: (orden.index(f["cadena"]), f["orden"],
                              next((i for i, x in enumerate(tipos_orden) if f["origen"].startswith(x)),
                                   len(tipos_orden))))
    fecha = hoy.isoformat()
    anterior = leer_anterior(Path(a.anterior) if a.anterior else None, salida, fecha)
    previo = (anterior or {}).get("fecha")
    nuevas, sin_comparar = nuevas_hoy(filas, anterior)
    cadenas = estado_de_cadenas(filas, sitios, web, fallos, nuevas, camino=a.camino,
                                desde_la_oficina=desde_la_oficina)
    no_leidas = [f"{c} ({x['detalle']})" if x["detalle"] else c for c, x in cadenas.items()
                 if x["estado"] not in ("ok", DESDE_OFICINA)]
    de_la_oficina = [f"{c} ({x['detalle']})" if x["detalle"] else c for c, x in cadenas.items()
                     if x["estado"] == DESDE_OFICINA]
    hosts = [{"host": h, **v} for h, v in sorted(web.hosts.items())]
    dur = round(time.time() - t0, 1)
    info = [f"Campañas de la competencia del {hoy:%d/%m/%Y}. Generado {dt.datetime.now(UY):%d/%m/%Y %H:%M} en "
            f"{dur} s, {web.pedidos} pedidos HTTP, {len(cadenas)} cadenas.",
            f"«Nuevas hoy» comparado con: {('la corrida del ' + previo) if previo else 'nada (primera corrida: todo es nuevo)'}."
            + (f" Sin comparar (en esa corrida no se pudieron leer): {', '.join(sin_comparar)}." if sin_comparar else ""),
            (f"No se pudo leer hoy: {', '.join(no_leidas)}." if no_leidas else "Se pudieron leer todas las cadenas.")
            + (f" Se bajan desde la oficina (no se intentan desde el servidor): {', '.join(de_la_oficina)}."
               if de_la_oficina else ""),
            "Fuentes principales: bases y condiciones de cada cadena (GDU: CMS de bases; Ta-Ta: "
            "/beneficios-y-promociones; El Dorado: /promos; Santander: bases de las promos en las cadenas; las "
            "demás, sus páginas de bases, términos y promociones) y banners de portada con su posición.",
            "Complementos: BROU, Midinero, Cabal y BBVA, catálogos/folletos vigentes y distintivos de producto con "
            "fecha (GDU).",
            "Cuando un banner y unas bases hablan de la misma campaña van en una sola fila: el texto sale de las "
            "bases y la posición del banner.",
            f"«{HOJA_PRODUCTOS}»: los productos de la colección a la que lleva cada banner (hasta {MAX_PRODUCTOS} "
            "por promo). Disco, Devoto y Géant: los que muestra la página de la colección al abrirla, con el "
            "precio de esa cadena; Ta-Ta y El Dorado: los de la colección en su catálogo. «Precio con la "
            "condición» es el de Hiper Más o el del banco que muestra la página.",
            aviso_ocr + ". El OCR solo sirve de pista: el texto grande y estilizado sale con palabras pegadas. "
            "Si la fecha que lee no tiene sentido (arranca en el futuro o dura más de 6 meses), no se usa y "
            "queda en «Notas».",
            "Tiempos (s): " + ", ".join(f"{k} {v}" for k, v in tiempos.items()),
            ]
    datos = {"fecha": fecha, "generado": dt.datetime.now(UY).isoformat(timespec="seconds"),
             "duracion_s": dur, "pedidos_http": web.pedidos, "comparado_con": previo, "sin_comparar": sin_comparar,
             "ocr": aviso_ocr, "tiempos_s": tiempos, "cadenas": cadenas, "hosts": hosts, "avisos": web.log,
             "promos": filas, "nuevas_hoy": [f["clave"] for f in nuevas], "info": info}
    (salida / f"campanas_{fecha}.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    excel_desde_datos(datos, salida / f"campanas_{fecha}.xlsx")
    print(f"{len(filas)} promos de {sum(1 for x in cadenas.values() if x['filas'])} cadenas ({len(nuevas)} nuevas) "
          f"en {dur} s -> {salida / f'campanas_{fecha}.xlsx'}")
    if no_leidas:
        print("no se pudo leer hoy:", ", ".join(no_leidas))
    print("sitios contactados:", " ".join(h["host"] for h in hosts))
    for x in web.log:
        print("aviso:", x)
    return 0


if __name__ == "__main__":
    sys.exit(main())
