#!/usr/bin/env python3
"""La presentación de los lunes: las campañas de GDU (Disco, Devoto y Géant) del día, en PowerPoint,
para el mail de campañas de Valentina.

Ivan (15/12/2026): «Lo que se presenta todos los lunes es un reporte de GDU entero de todas las
campañas: una PPT en la que se ponen los pantallazos de todas las acciones, de los banners, de las
promociones, con un poco de información de los banners, así tal cual como vos lo armás en la
plataforma, pero en una PPT… que solo lo mande los lunes».

- Las filas son las MISMAS del Excel del mail: el campanas_F.json después de «aplicar» (con lo que
  Valentina leyó en los banners), solo las de Disco, Devoto y Géant.
- Cada lámina dice lo mismo que la tarjeta de Mi competencia (app/services/mi_competencia.armar, con
  el perfil vacío): la cadena, el título, hasta cuándo va, la vigencia, los días, el medio de pago, el
  tipo, dónde está, la sección, qué tan fuerte es, los productos principales con su precio y el link.
- La misma campaña en varias cadenas (el mismo banner, o las mismas bases, que GDU publica en los
  tres sitios) va en una sola lámina, con las tres cadenas arriba y dónde está en cada una.
- El orden: primero lo que está en las tres cadenas, después lo que está en dos y lo de cada una sola
  (Disco, Devoto, Géant), cada parte con su índice, y en cada parte la más fuerte primero. Antes, la
  tapa y una lámina de resumen (cuántas por cadena, las que arrancaron hoy, las más fuertes y las que
  terminan esta semana).
- El banner, grande y sin deformar: los anchos (casi todos los de GDU, de 5 a 1) arriba, a lo ancho;
  los demás, al costado. Sin imagen (unas bases, un catálogo), la lámina igual, con el recuadro «Sin
  imagen» y el link. Las imágenes van en JPEG de hasta 1280 px: si el archivo pasa de 15 MB, se
  rehace más liviano.
- Los textos que no entran se cortan con «…» (el texto entero queda en las notas de la lámina).

    python presentacion_gdu.py --dia /tmp/campanas/campanas_2026-12-21.json
        [--salida /tmp/campanas/campanas_gdu_2026-12-21.pptx]
        [--banners /tmp/campanas/banners_gdu --banners /tmp/campanas/banners_para_leer]
        [--lecturas /tmp/campanas/lecturas.json] [--secciones /tmp/campanas/secciones.json]
        [--sin-red] [--forzar]

Solo los lunes, por la fecha del día (no por el reloj): otro día dice «Hoy no es lunes: sin
presentación», sale con 0 y no deja archivo (--forzar la arma igual, para probar). Por defecto busca
todo al lado del día: banners_gdu/ y banners_para_leer/ (<huella>.jpg, los baja plataforma_campanas.py
presentacion), lecturas.json y secciones.json, y la deja en campanas_gdu_<fecha>.pptx. Un banner que no
está en esas carpetas sale de lo completado desde la nube (imagen_local) o, si no, se baja de la
cadena (su CDN, con poco plazo; --sin-red no lo intenta). Si algo falla, dice «!!!», sale con 1 y no
deja archivo: el mail sale igual, sin la presentación.

Necesita python-pptx y Pillow (el venv de la rutina los instala los lunes, campanas_del_dia.sh).
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BACKEND = AQUI.parents[1]
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))
if str(BACKEND) not in sys.path:  # app.services.mi_competencia: la tarjeta de la plataforma
    sys.path.append(str(BACKEND))

import resumen_del_dia  # noqa: E402  (la fuerza: la misma cuenta del mail y de Mi competencia)

# Las cadenas de GDU en la corrida de campañas (= campanas_del_dia.GDU; una prueba lo cuida). En las
# campañas no hay sucursales: Géant Maldonado y las grandes superficies son del scrapeo de precios.
GDU = ("Disco", "Devoto", "Géant")
HUELLA = re.compile(r"^[0-9a-f]{40}$")
TOPE_MB = 15.0
# (ancho máximo en px, calidad JPEG): la primera es la de los banners que guarda la plataforma.
CALIDADES = ((1280, 80), (1024, 68), (800, 58))
MAX_BYTES_IMAGEN = 8 * 1024 * 1024
# De dónde se puede bajar un banner que falta (el CDN de GDU y sus sitios: están en la red de la rutina).
HOSTS_DE_IMAGENES = ("admincms.blob.core.windows.net", "www.disco.com.uy", "www.devoto.com.uy", "www.geant.com.uy")
AGENTE = "Mozilla/5.0 (compatible; campanas-competencia)"
DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


class ErrorDePresentacion(Exception):
    pass


# --------------------------------------------------------------------------- la marca de Tienda

def colores_de_tienda() -> tuple[str, str]:
    """El azul y el rojo de Tienda Inglesa, de app/data/marcas.json (la única fuente de la marca)."""
    try:
        datos = json.loads((BACKEND / "app" / "data" / "marcas.json").read_text(encoding="utf-8"))
        colores = {c["nombre"]: c["hex"].lstrip("#").upper() for c in datos["marcas"]["tienda_inglesa"]["colores"]}
        return colores["Azul Tienda Inglesa"], colores["Rojo Tienda Inglesa"]
    except (OSError, ValueError, KeyError, TypeError):
        return "1A55A6", "EE3049"


AZUL, ROJO = colores_de_tienda()
TINTA, GRIS, GRIS_CLARO, FONDO, BLANCO = "0F172A", "64748B", "CBD5E1", "F1F5F9", "FFFFFF"
VERDE = "047857"
AZUL_CLARO = "C9D8EE"  # el texto chico sobre el azul de la tapa
# Un tono por cadena, para reconocerla de un vistazo (fondo, texto). No son los colores de las cadenas.
TONOS = {"Disco": ("D1FAE5", "065F46"), "Devoto": ("E0F2FE", "075985"), "Géant": ("FEF3C7", "92400E")}
# Gotham Rounded (la de la marca) no viene en las PC: Arial para leer y Arial Rounded para los títulos
# grandes (si falta, PowerPoint pone otra parecida).
LETRA, LETRA_TITULOS = "Arial", "Arial Rounded MT Bold"


# --------------------------------------------------------------------------- medir el texto
# Lo que ocupa cada letra en Arial (las mismas medidas que Helvetica), en milésimos del tamaño. Con
# esto se sabe, sin abrir PowerPoint y en cualquier máquina, hasta dónde entra un texto.

def _tabla(anchos: str) -> dict[str, int]:
    return {chr(32 + i): int(x) for i, x in enumerate(anchos.split())}


_ARIAL = _tabla("""278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556
556 556 556 278 278 584 584 584 556 1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 667 778 722 667
611 722 667 944 667 667 611 278 278 278 469 556 333 556 556 500 556 556 278 556 556 222 222 500 222 833 556 556 556
556 333 500 278 556 500 722 500 500 500 334 260 334 584""")
_ARIAL_NEGRITA = _tabla("""278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556
556 556 556 333 333 584 584 584 611 975 722 722 722 722 667 611 778 722 278 556 722 611 833 722 778 667 778 722 667
611 722 667 944 667 667 611 333 278 333 584 556 333 556 611 556 611 556 333 611 611 278 278 556 278 889 611 611 611
611 389 556 333 611 556 778 556 556 500 389 280 389 584""")
_OTRAS = {"…": 1000, "–": 556, "—": 1000, "«": 556, "»": 556, "·": 278, "°": 400, "¿": 611, "¡": 333, "€": 556,
          "×": 584, "’": 222, "‘": 222, "“": 333, "”": 333, "•": 350, "ª": 370, "º": 365, "›": 333, "‹": 333}
HOLGURA = 0.97  # un poco de aire: mejor que sobre lugar a que el texto se pase del cuadro
ROUNDED = 1.05  # Arial Rounded MT Bold es un poco más ancha que Arial en negrita


def _letra(ch: str, tabla: dict[str, int], negrita: bool) -> int:
    if ch in tabla:
        return tabla[ch]
    if ch in _OTRAS:
        return _OTRAS[ch]
    base = unicodedata.normalize("NFKD", ch)[:1]
    if base in tabla:
        return tabla[base]
    return 1000 if ord(ch) >= 0x2E80 else (611 if negrita else 556)


def ancho_pt(texto: str, tam: float, negrita: bool = False, factor: float = 1.0) -> float:
    """Cuánto ocupa un texto en una línea, en puntos."""
    tabla = _ARIAL_NEGRITA if negrita else _ARIAL
    return sum(_letra(ch, tabla, negrita) for ch in texto) * tam / 1000 * factor


def ancho_in(texto: str, tam: float, negrita: bool = False, factor: float = 1.0) -> float:
    return ancho_pt(texto, tam, negrita, factor) / 72


def lineas(texto: str, ancho: float, tam: float, negrita: bool = False, factor: float = 1.0) -> list[str]:
    """El texto partido en las líneas que entran en `ancho` pulgadas, como lo parte PowerPoint (por
    palabras; una palabra más larga que la línea se parte)."""
    limite = ancho * 72 * HOLGURA
    out, actual = [], ""
    for palabra in (texto or "").split():
        prueba = f"{actual} {palabra}" if actual else palabra
        if ancho_pt(prueba, tam, negrita, factor) <= limite:
            actual = prueba
            continue
        if actual:
            out.append(actual)
        actual = palabra
        while ancho_pt(actual, tam, negrita, factor) > limite and len(actual) > 1:
            corte = len(actual) - 1
            while corte > 1 and ancho_pt(actual[:corte], tam, negrita, factor) > limite:
                corte -= 1
            out.append(actual[:corte])
            actual = actual[corte:]
    if actual:
        out.append(actual)
    # Sin una palabra sola en la última línea («…lugar 2, hasta / 50%»): baja una más, si entra.
    if len(out) >= 2 and " " not in out[-1] and out[-2].count(" ") >= 2:
        resto, _, ultima = out[-2].rpartition(" ")
        if ancho_pt(f"{ultima} {out[-1]}", tam, negrita, factor) <= limite:
            out[-2:] = [resto, f"{ultima} {out[-1]}"]
    return out


def recortar(texto: str, ancho: float, tam: float, max_lineas: int, negrita: bool = False,
             factor: float = 1.0) -> tuple[str, int]:
    """El texto que entra en `max_lineas` líneas (cortado con «…» si no entra), con un salto («\\n») donde
    termina cada línea, y cuántas líneas usa. Con los saltos puestos, PowerPoint parte donde se contó (y el
    alto de cada cuadro es el que se calculó)."""
    partes = lineas(" ".join((texto or "").split()), ancho, tam, negrita, factor)
    if len(partes) <= max_lineas:
        return "\n".join(partes), max(1, len(partes))
    limite = ancho * 72 * HOLGURA
    ultima = partes[max_lineas - 1]
    while ultima and ancho_pt(ultima + "…", tam, negrita, factor) > limite:
        ultima = ultima.rsplit(" ", 1)[0] if " " in ultima else ultima[:-1]
    ultima = re.sub(r"[\s,;:.–-]+$", "", ultima)
    return "\n".join(partes[:max_lineas - 1] + [ultima + "…"]), max_lineas


def alto_linea(tam: float) -> float:
    """La altura de una línea (en pulgadas) con el interlineado fijo que se usa en todo el mazo."""
    return tam * 1.2 / 72


# --------------------------------------------------------------------------- lo que muestra la plataforma
# Lo mismo que frontend/lib/mi-competencia.ts (tituloDe, cifraDe, dondeDicho, seccionDicha,
# precioDicho, descuentoDicho, diaCorto, diasQueFaltan), en Python: es solo cómo se escribe.

LARGO_TITULO = 140
POR_QUE_SECCION = {"productos": "según sus productos", "toda la tienda": "es para toda la tienda",
                   "la cadena": "según lo que vende la cadena", "el texto": "según lo que dice la promo",
                   "la marca": "según la marca", "Valentina": "la leyó Valentina en el banner"}
NIVELES = {"fuerte": "Fuerte", "media": "Media", "suave": "Suave"}


def _gritado(texto: str) -> bool:
    letras = re.sub(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", "", texto)
    if len(letras) < 6:
        return False
    return len(re.sub(r"[^A-ZÁÉÍÓÚÜÑ]", "", letras)) / len(letras) > 0.8


def titulo_de(promo: str) -> tuple[str, str | None, bool]:
    """(título, etiqueta, completo): «[Banner] …» → etiqueta «Banner»; el texto legal entero, lo de antes
    de los dos puntos; todo en mayúsculas, en minúscula. Como tituloDe de la plataforma."""
    texto = " ".join((promo or "").split())
    etiqueta = None
    m = re.match(r"^\[([^\]]{1,30})\]\s*", texto)
    if m:
        etiqueta, texto = m.group(1).strip(), texto[m.end():]
    completo = True
    if len(texto) > LARGO_TITULO:
        dos = texto.find(":")
        if 12 <= dos <= 90:
            texto, completo = texto[:dos].strip(), False
    if _gritado(texto):
        texto = texto.lower()
    texto = texto[:1].upper() + texto[1:]  # «mujer (lleva a: …)» → «Mujer (lleva a: …)»
    if len(texto) > LARGO_TITULO:
        corte = texto.rfind(" ", 0, LARGO_TITULO + 1)
        texto = re.sub(r"[\s,;:.–-]+$", "", texto[:corte if corte > 60 else LARGO_TITULO]) + "…"
        completo = False
    return texto, etiqueta, completo


def detalle_de(promo: str) -> str:
    """Lo que el título dejó afuera (el texto legal largo de unas bases): lo de después de los dos puntos
    o, si el título se cortó por largo, el texto entero. Vacío si el título ya lo dice todo."""
    titulo, _, completo = titulo_de(promo)
    if completo:
        return ""
    texto = re.sub(r"^\[[^\]]{1,30}\]\s*", "", " ".join((promo or "").split()))
    dos = texto.find(":")
    return texto[dos + 1:].strip() if not titulo.endswith("…") and dos >= 0 else texto


def cifra_de(*textos: str) -> str | None:
    """Lo que se ve grande en la portada de una campaña sin banner: «40%», «2x1», las cuotas, el precio."""
    t = " ".join(x for x in textos if x)
    pcts = [int(x) for x in re.findall(r"(\d{1,2})\s?%", t) if int(x) > 0]
    if pcts:
        return f"{max(pcts)}%"
    if (m := re.search(r"\b(\d)\s?[xX]\s?(\d)\b", t)):
        return f"{m.group(1)}x{m.group(2)}"
    if (m := re.search(r"(\d{1,2})\s?cuotas", t, re.I)):
        return f"{m.group(1)} cuotas"
    if (m := re.search(r"(U\$S|US\$|\$)\s?(\d{1,3}(?:\.\d{3})+|\d{2,6})(?:,\d+)?", t)):
        return f"{'$' if m.group(1) == '$' else 'US$'} {m.group(2)}"
    if re.search(r"sorteo", t, re.I):
        return "Sorteo"
    if re.search(r"env[ií]o gratis", t, re.I):
        return "Envío gratis"
    return None


def donde_dicho(posicion: str, junto: bool = False) -> str:
    """«Carrusel principal 1/8; Banner de portada 3» → «Carrusel principal, lugar 1 de 8 · Banner de portada 3».
    `junto` (cuando va al lado de otras cadenas): «… lugar 1 de 8 y banner de portada 3», para que el
    « · » quede solo entre cadena y cadena."""
    partes = [re.sub(r"^(.*?)\s+(\d+)/(\d+)$", r"\1, lugar \2 de \3", p.strip())
              for p in (posicion or "").split(";") if p.strip()]
    if not junto:
        return " · ".join(partes)
    return " y ".join(p if i == 0 else p[:1].lower() + p[1:] for i, p in enumerate(partes))


def seccion_dicha(s: str) -> str:
    """«Almacén > Copetín» → «Copetín (Almacén)»."""
    arriba, _, abajo = s.partition(" > ")
    return f"{abajo} ({arriba})" if abajo else s


def _lejos(iso: str | None, hoy: str | None) -> bool:
    return hoy is not None and abs(dias_que_faltan(iso, hoy) or 0) > 180


def dia_corto(iso: str | None, hoy: str | None = None, con_anio: bool = False) -> str:
    """«06/01»; con el año si está a más de medio año de `hoy` (o si se pide)."""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", iso or "")
    if not m:
        return ""
    return f"{m.group(3)}/{m.group(2)}" + (f"/{m.group(1)}" if con_anio or _lejos(iso, hoy) else "")


def dias_que_faltan(hasta: str | None, hoy: str) -> int | None:
    try:
        return (dt.date.fromisoformat((hasta or "")[:10]) - dt.date.fromisoformat(hoy[:10])).days
    except ValueError:
        return None


def hasta_dicho(hasta: str | None, hoy: str) -> tuple[str | None, bool]:
    """«Termina hoy», «Termina mañana», «Hasta el 06/01» (y si es pronto: 3 días o menos)."""
    faltan = dias_que_faltan(hasta, hoy)
    if faltan is None:
        return None, False
    texto = (f"Terminó el {dia_corto(hasta, hoy)}" if faltan < 0 else "Termina hoy" if faltan == 0
             else "Termina mañana" if faltan == 1 else f"Hasta el {dia_corto(hasta, hoy)}")
    return texto, 0 <= faltan <= 3


def vigencia_dicha(t: dict, hoy: str | None = None) -> str:
    """«07/12 – 06/01»; si una de las dos está lejos, las dos con el año (un catálogo del 01/06/2026 al
    01/06/2027 no puede decir «01/06 – 01/06»)."""
    if t.get("desde") and t.get("hasta"):
        anio = _lejos(t["desde"], hoy) or _lejos(t["hasta"], hoy)
        return f"{dia_corto(t['desde'], con_anio=anio)} – {dia_corto(t['hasta'], con_anio=anio)}"
    if t.get("hasta"):
        return f"hasta el {dia_corto(t['hasta'], hoy)}"
    return t.get("vigencia") or ""


def precio_dicho(moneda: str | None, precio) -> str:
    """«$ 1.299» / «U$S 12,50»: como se escriben los precios en Uruguay."""
    try:
        x = float(precio)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(x):
        return ""
    numero = f"{x:,.0f}" if x == int(x) else f"{x:,.2f}"
    return f"{(moneda or '$').strip()} {numero.replace(',', '#').replace('.', ',').replace('#', '.')}"


def descuento_dicho(precio, antes) -> str:
    try:
        p, a = float(precio), float(antes)
    except (TypeError, ValueError):
        return ""
    if not (a > p > 0):
        return ""
    pct = round((1 - p / a) * 100)
    return f"-{pct}%" if pct >= 1 else ""


def fecha_dicha(fecha: str) -> str:
    """«2026-12-21» → «lunes 21/12/2026»."""
    d = dt.date.fromisoformat(fecha)
    return f"{DIAS_SEMANA[d.weekday()]} {d:%d/%m/%Y}"


def cadenas_dichas(cadenas: list[str]) -> str:
    """«Disco», «Disco y Devoto», «Disco, Devoto y Géant»."""
    return cadenas[0] if len(cadenas) == 1 else ", ".join(cadenas[:-1]) + " y " + cadenas[-1]


def es_lunes(fecha: str) -> bool:
    return dt.date.fromisoformat(fecha).weekday() == 0


def cadena_gdu(nombre) -> str | None:
    """«Disco», «Devoto» o «Géant» (también «Geant»); None si es otra cadena."""
    clave = re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(nombre or "")).encode("ascii", "ignore")
                   .decode().lower())
    return {"disco": "Disco", "devoto": "Devoto", "geant": "Géant"}.get(clave)


# --------------------------------------------------------------------------- las campañas

def filas_de_gdu(datos: dict) -> list[dict]:
    """Las filas del día (las del Excel) de Disco, Devoto y Géant, con el nombre de la cadena de siempre."""
    out = []
    for f in datos.get("promos") or []:
        if isinstance(f, dict) and (c := cadena_gdu(f.get("cadena"))) and f.get("clave"):
            out.append({**f, "cadena": c})
    return out


def tarjetas_de_gdu(datos: dict, filas: list[dict], secciones: dict, lecturas: dict, con_banner: set[str]) -> list[dict]:
    """Las tarjetas de Mi competencia de esas filas, con el perfil vacío (entran todas). La sección: la
    que guardó la plataforma (con el catálogo de Tienda) y, si no está, la que calcula ella sin el
    catálogo (lo que dice la promo); la corrección de Valentina en su lectura manda."""
    from app.services import mi_competencia as mc  # noqa: PLC0415
    from app.services import secciones_ti as st  # noqa: PLC0415

    todas = dict(secciones or {})
    for f in filas:
        if f["clave"] not in todas:
            todas[f["clave"]] = st.de_campana(f, None)
    dia = {**datos, "promos": filas}
    vista = mc.armar(dia, todas, lecturas or {}, con_banner, mc.perfil_vacio(), resumen_del_dia.fuerza,
                     dt.date.fromisoformat(datos["fecha"]))
    return vista["campanas"]  # con el perfil vacío no queda ninguna «fuera de tu filtro»


def _clave_de_grupo(t: dict, f: dict) -> tuple:
    h = f.get("imagen_hash") or ""
    if HUELLA.match(h):
        return ("banner", h)
    texto = re.sub(r"[^a-z0-9%$]+", " ", unicodedata.normalize("NFKD", t.get("promo") or "")
                   .encode("ascii", "ignore").decode().lower()).strip()
    return ("texto", texto, t.get("desde") or "", t.get("hasta") or "", t.get("tipo") or "")


def agrupar(tarjetas: list[dict], filas: list[dict], comparado: bool) -> list[dict]:
    """Una campaña por lámina: el mismo banner (o las mismas bases) en varias cadenas de GDU va junto.
    La principal es la más fuerte (a igualdad, la primera cadena): de ahí salen el título, los datos, los
    productos y el link; «dónde está» dice el lugar en cada cadena."""
    por_clave = {f["clave"]: f for f in filas}
    grupos: dict[tuple, list[tuple[dict, dict]]] = {}
    for t in tarjetas:
        f = por_clave.get(t["clave"]) or {}
        grupos.setdefault(_clave_de_grupo(t, f), []).append((t, f))
    out = []
    for miembros in grupos.values():
        miembros.sort(key=lambda tf: (-tf[0]["fuerza"]["puntos"], GDU.index(tf[0]["cadena"]), tf[1].get("orden", 999)))
        t, f = miembros[0]
        cadenas = sorted({x["cadena"] for x, _ in miembros}, key=GDU.index)
        donde = []  # (cadena, posicion tal cual): se escribe al armar la lámina
        for x, fx in sorted(miembros, key=lambda tf: (GDU.index(tf[0]["cadena"]), tf[1].get("orden", 999))):
            d = (x.get("posicion") or "").strip()
            if d and (x["cadena"], d) not in donde:
                donde.append((x["cadena"], d))
        titulo, etiqueta, completo = titulo_de(t.get("promo") or "")
        out.append({
            "tarjeta": t, "fila": f, "cadenas": cadenas, "titulo": titulo, "etiqueta": etiqueta,
            "completo": completo, "detalle": detalle_de(t.get("promo") or ""),
            "nueva": comparado and any(x.get("nueva") for x, _ in miembros),
            "puntos": t["fuerza"]["puntos"], "huella": f.get("imagen_hash") if HUELLA.match(f.get("imagen_hash") or "") else "",
            "orden": min(fx.get("orden", 999) for _, fx in miembros), "donde": donde,
            "filas": [fx for _, fx in miembros],
        })
    return out


def partes_de_la_presentacion(campanas: list[dict]) -> list[dict]:
    """Las campañas en partes, a lo sumo cinco: lo que está en las tres cadenas, lo que está en dos (todo
    junto: una parte por cada par serían láminas de una o dos campañas) y lo de cada una sola, en el orden
    Disco, Devoto, Géant. En cada parte, la más fuerte primero. Cada parte: {cadenas, nombre, sub, lista,
    con_cadenas} (con_cadenas: el índice dice de qué cadenas es cada una)."""
    grupos: dict[tuple[int, int], list[dict]] = {}
    for c in campanas:
        n = len(c["cadenas"])
        grupos.setdefault((0, 0) if n >= 3 else (1, 0) if n == 2 else (2, GDU.index(c["cadenas"][0])), []).append(c)
    out = []
    for clave in sorted(grupos):
        lista = sorted(grupos[clave], key=lambda c: (-c["puntos"], not c["nueva"], GDU.index(c["cadenas"][0]),
                                                     c["orden"], c["titulo"].lower()))
        cadenas = tuple(sorted({x for c in lista for x in c["cadenas"]}, key=GDU.index))
        if clave[0] == 0:
            nombre, sub = cadenas_dichas(list(cadenas)), "La misma campaña en las tres cadenas"
        elif clave[0] == 1:
            nombre, sub = "En dos cadenas", "La misma campaña en dos de las tres"
        else:
            nombre, sub = cadenas[0], f"Solo en {cadenas[0]}"
        out.append({"cadenas": cadenas, "nombre": nombre, "sub": sub, "lista": lista, "con_cadenas": clave[0] == 1})
    return out


def resumen_de_gdu(datos: dict, campanas: list[dict]) -> dict:
    """Lo de la lámina de resumen: cuántas por cadena (cada fila cuenta en su cadena), las que arrancaron
    hoy, las más fuertes y las que terminan esta semana (como resumen_del_dia: en los próximos 7 días)."""
    fecha = datos["fecha"]
    por_cadena = {c: {"campanas": 0, "nuevas": 0, "fuertes": 0, "con_banner": 0} for c in GDU}
    for camp in campanas:
        for c in camp["cadenas"]:
            x = por_cadena[c]
            x["campanas"] += 1
            x["nuevas"] += int(camp["nueva"])
            x["fuertes"] += int(camp["tarjeta"]["fuerza"]["nivel"] == "fuerte")
            x["con_banner"] += int(bool(camp["huella"]))
    estados = datos.get("cadenas") or {}
    no_leidas = []
    for c in GDU:
        e = next((v for k, v in estados.items() if cadena_gdu(k) == c), None) or {}
        if e and e.get("estado", "ok") != "ok":
            no_leidas.append(f"{c} ({e['detalle']})" if e.get("detalle") else c)
    terminan = []
    for camp in campanas:
        faltan = dias_que_faltan(camp["tarjeta"].get("hasta"), fecha)
        if faltan is not None and 0 <= faltan <= 6:
            terminan.append((faltan, -camp["puntos"], camp))
    return {
        "por_cadena": por_cadena,
        "en_las_tres": sum(1 for c in campanas if len(c["cadenas"]) == 3),
        "comparado_con": datos.get("comparado_con") or "",
        "arrancaron": sorted((c for c in campanas if c["nueva"]), key=lambda c: -c["puntos"]),
        "fuertes": sorted((c for c in campanas if c["puntos"] >= 2), key=lambda c: (-c["puntos"], c["orden"])),
        "terminan": [c for _, _, c in sorted(terminan, key=lambda x: (x[0], x[1]))],
        "no_leidas": no_leidas,
    }


# --------------------------------------------------------------------------- las imágenes

def buscar_banners(filas: list[dict], carpetas: list[Path]) -> dict[str, Path]:
    """La imagen de cada huella: la que bajó de la plataforma (<huella>.jpg en las carpetas) o, en lo
    completado desde la nube, su archivo (imagen_local)."""
    out: dict[str, Path] = {}
    for f in filas:
        h = f.get("imagen_hash") or ""
        if not HUELLA.match(h) or h in out:
            continue
        candidatos = [Path(c) / f"{h}.jpg" for c in carpetas] + ([Path(f["imagen_local"])] if f.get("imagen_local") else [])
        for c in candidatos:
            if c.is_file():
                out[h] = c
                break
    return out


def bajar_de_la_cadena(filas: list[dict], carpeta: Path, ya: dict[str, Path], *, abrir=urllib.request.urlopen,
                       plazo_s: float = 15, tope_s: float = 120, max_fallas: int = 3,
                       reloj=time.monotonic) -> dict[str, Path]:
    """Los banners que faltan, desde la cadena (la URL de la imagen en la fila, solo de los hosts de GDU):
    con poco plazo, hasta `tope_s` en total y, después de `max_fallas` seguidas, no insiste."""
    out: dict[str, Path] = {}
    hasta, seguidas = reloj() + tope_s, 0
    for f in filas:
        h, url = f.get("imagen_hash") or "", str(f.get("imagen") or "")
        if not HUELLA.match(h) or h in ya or h in out:
            continue
        partes = urllib.parse.urlsplit(url)
        if partes.scheme != "https" or partes.hostname not in HOSTS_DE_IMAGENES:
            continue
        if seguidas >= max_fallas or reloj() > hasta:
            break
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENTE})
            with abrir(req, timeout=plazo_s) as r:
                datos = r.read(MAX_BYTES_IMAGEN + 1)
        except Exception:  # noqa: BLE001  (sin la imagen, la lámina sale con el recuadro)
            seguidas += 1
            continue
        seguidas = 0
        if not datos or len(datos) > MAX_BYTES_IMAGEN:
            continue
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / f"{h}.img"
        destino.write_bytes(datos)
        out[h] = destino
    return out


def preparar_imagen(ruta: Path, ancho_max: int, calidad: int) -> tuple[bytes, int, int] | None:
    """La imagen en JPEG de hasta `ancho_max` px de ancho (y de alto), con fondo blanco si tenía
    transparencia (PowerPoint no lee WebP). El JPEG que ya es chico va tal cual. None si no se puede leer."""
    from PIL import Image  # noqa: PLC0415

    try:
        crudo = ruta.read_bytes()
        with Image.open(io.BytesIO(crudo)) as im:
            if getattr(im, "n_frames", 1) > 1:
                im.seek(0)
            im.load()
            if (im.format == "JPEG" and im.mode == "RGB" and max(im.size) <= ancho_max
                    and len(crudo) <= 350_000 and ancho_max == CALIDADES[0][0]):
                return crudo, im.width, im.height
            if im.mode in ("RGBA", "LA", "P", "PA"):
                im = im.convert("RGBA")
                fondo = Image.new("RGB", im.size, "white")
                fondo.paste(im, mask=im.getchannel("A"))
                im = fondo
            elif im.mode != "RGB":
                im = im.convert("RGB")
            escala = min(1.0, ancho_max / max(im.size))
            if escala < 1:
                im = im.resize((max(1, round(im.width * escala)), max(1, round(im.height * escala))), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=calidad, optimize=True, progressive=True)
            return buf.getvalue(), im.width, im.height
    except Exception:  # noqa: BLE001  (una imagen rota: la lámina sale con el recuadro «sin imagen»)
        return None


# --------------------------------------------------------------------------- el mazo

ANCHO, ALTO, M = 13.333, 7.5, 0.5
W_UTIL = ANCHO - 2 * M
Y0, Y_FIN = 0.92, 6.95       # donde empieza y termina el cuerpo de las láminas de campaña
ANCHA = 1.9                  # un banner así de ancho (o más) va arriba, a lo ancho
ETIQUETA_W = 1.12            # la columna de «Vigencia», «Días»…
TAM, TAM_ETIQUETA = 12, 10   # el texto de los datos y el de su nombre
COLUMNA_1 = ("Vigencia", "Días", "Con")  # en las láminas anchas; lo demás va en la segunda columna


class _Mazo:
    """Las láminas, con python-pptx. Todo se ubica con medidas calculadas (ancho_pt y alto_linea): nada
    depende de que PowerPoint achique el texto."""

    def __init__(self, fecha: str, laminas: int, imagenes: dict[str, tuple[bytes, int, int]], numeros: dict[int, int]):
        from pptx import Presentation  # noqa: PLC0415
        from pptx.util import Inches  # noqa: PLC0415

        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(ANCHO), Inches(ALTO)
        self.blanca = self.prs.slide_layouts[6]
        self.fecha, self.laminas, self.imagenes, self.numeros, self.n = fecha, laminas, imagenes, numeros, 0
        self.saltos: list[tuple[object, int]] = []  # (forma, lámina a la que lleva al tocarla)
        p = self.prs.core_properties
        p.title = f"Campañas de GDU · {fecha_dicha(fecha)}"
        p.author = "Valentina · Escuadrón Lechuza"
        p.subject = "Las campañas de Disco, Devoto y Géant del día, con sus banners"
        p.language = "es-UY"

    # ---- piezas

    def lamina(self, pie: bool = True):
        s = self.prs.slides.add_slide(self.blanca)
        self.n += 1
        if pie:
            self.caja(s, 0, 0, ANCHO, 0.09, AZUL)
            self.texto(s, M, 7.1, 8, 0.25, [[(f"Campañas de GDU · {fecha_dicha(self.fecha)}", 9, False, GRIS)]])
            self.texto(s, ANCHO - M - 2, 7.1, 2, 0.25, [[(f"{self.n} / {self.laminas}", 9, False, GRIS)]],
                       alinear="der")
        return s

    def caja(self, s, x, y, w, h, fondo=None, redondeo=None, borde=None, link=None):
        from pptx.dml.color import RGBColor  # noqa: PLC0415
        from pptx.enum.shapes import MSO_SHAPE  # noqa: PLC0415
        from pptx.util import Inches, Pt  # noqa: PLC0415

        forma = MSO_SHAPE.ROUNDED_RECTANGLE if redondeo else MSO_SHAPE.RECTANGLE
        c = s.shapes.add_shape(forma, Inches(x), Inches(y), Inches(w), Inches(h))
        if redondeo:
            c.adjustments[0] = redondeo
        if fondo:
            c.fill.solid()
            c.fill.fore_color.rgb = RGBColor.from_string(fondo)
        else:
            c.fill.background()
        if borde:
            c.line.color.rgb = RGBColor.from_string(borde)
            c.line.width = Pt(0.75)
        else:
            c.line.fill.background()
        c.shadow.inherit = False
        if link:
            c.click_action.hyperlink.address = link
        return c

    def texto(self, s, x, y, w, h, parrafos, alinear="izq", ancla="arriba", en=None):
        """Un cuadro de texto. `parrafos`: listas de (texto, tamaño, negrita, color[, letra, link, tachado]).
        Interlineado fijo (alto_linea) para que la cuenta de cuánto ocupa sea la de PowerPoint."""
        from pptx.dml.color import RGBColor  # noqa: PLC0415
        from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN  # noqa: PLC0415
        from pptx.util import Inches, Pt  # noqa: PLC0415

        if en is None:
            cuadro = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        else:
            cuadro = en
        tf = cuadro.text_frame
        tf.word_wrap = True
        tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = {"arriba": MSO_ANCHOR.TOP, "medio": MSO_ANCHOR.MIDDLE, "abajo": MSO_ANCHOR.BOTTOM}[ancla]
        for i, runs in enumerate(parrafos):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = {"izq": PP_ALIGN.LEFT, "der": PP_ALIGN.RIGHT, "centro": PP_ALIGN.CENTER}[alinear]
            p.line_spacing = Pt(max((r[1] for r in runs), default=12) * 1.2)
            p.space_before = p.space_after = Pt(0)
            for r in runs:
                texto, tam, negrita, color = r[:4]
                letra = r[4] if len(r) > 4 and r[4] else LETRA
                link = r[5] if len(r) > 5 else None
                tachado = r[6] if len(r) > 6 else False
                for k, pedazo in enumerate(texto.split("\n")):  # «\n»: salto de línea (los pone recortar)
                    if k:
                        p.add_line_break()
                    if not pedazo:
                        continue
                    run = p.add_run()
                    run.text = pedazo
                    run.font.size = Pt(tam)
                    run.font.bold = negrita
                    run.font.name = letra
                    run.font.color.rgb = RGBColor.from_string(color)
                    rpr = run.font._rPr
                    rpr.set("lang", "es-UY")
                    if tachado:
                        rpr.set("strike", "sngStrike")
                    if link:
                        run.hyperlink.address = link
        return cuadro

    def pastilla(self, s, x, y, texto, fondo, color, tam=11.5) -> float:
        """Una pastilla redondeada con un texto corto (la cadena, «Nueva»). Devuelve dónde termina."""
        w = ancho_in(texto, tam, True) + 0.3
        c = self.caja(s, x, y, w, 0.34, fondo, redondeo=0.5)
        self.texto(s, 0, 0, 0, 0, [[(texto, tam, True, color)]], alinear="centro", ancla="medio", en=c)
        return x + w

    def rayitas(self, s, x, y, nivel, escala=1.0):
        """Las tres rayitas de la fuerza (como la señal del teléfono), como en Mi competencia."""
        n = {"fuerte": 3, "media": 2}.get(nivel, 1)
        for i, alto in enumerate((0.08, 0.12, 0.16)):
            color = (ROJO if nivel == "fuerte" else "334155") if i < n else GRIS_CLARO
            self.caja(s, x + i * 0.07 * escala, y + (0.17 - alto) * escala, 0.045 * escala, alto * escala, color)

    def imagen(self, s, huella, x, y, w, h):
        from pptx.dml.color import RGBColor  # noqa: PLC0415
        from pptx.util import Inches, Pt  # noqa: PLC0415

        pic = s.shapes.add_picture(io.BytesIO(self.imagenes[huella][0]), Inches(x), Inches(y), Inches(w), Inches(h))
        pic.line.color.rgb = RGBColor.from_string("E2E8F0")
        pic.line.width = Pt(0.75)
        return pic

    def saltar(self, forma, c: dict):
        """Al tocar la forma (en la presentación), va a la lámina de la campaña."""
        if id(c) in self.numeros:
            self.saltos.append((forma, self.numeros[id(c)]))

    def cerrar(self):
        for forma, numero in self.saltos:
            forma.click_action.target_slide = self.prs.slides[numero - 1]

    # ---- la tapa, el resumen y las partes

    def tapa(self, r: dict, total: int, con_banner: int):
        s = self.lamina(pie=False)
        self.caja(s, 0, 0, ANCHO, ALTO, AZUL)
        self.caja(s, 0, ALTO - 0.16, ANCHO, 0.16, ROJO)
        self.texto(s, M + 0.1, 0.6, 8, 0.3, [[("Tienda Inglesa · Marketing", 13, True, AZUL_CLARO)]])
        titulo = f"Campañas de GDU · {fecha_dicha(self.fecha)}"
        tam = 40
        while tam > 26 and ancho_in(titulo, tam, True, ROUNDED) > (W_UTIL - 0.2) * HOLGURA:
            tam -= 2
        self.texto(s, M + 0.1, 2.45, W_UTIL - 0.2, 0.9, [[(titulo, tam, False, BLANCO, LETRA_TITULOS)]])
        self.caja(s, M + 0.1, 3.5, 1.5, 0.1, ROJO)
        nuevas = len(r["arrancaron"])
        linea = f"Disco, Devoto y Géant: {total} campañas, {con_banner} con banner"
        if r["comparado_con"]:
            linea += f" · {nuevas} arrancaron hoy" if nuevas != 1 else " · 1 arrancó hoy"
        self.texto(s, M + 0.1, 3.85, W_UTIL - 0.2, 0.45, [[(linea, 20, False, BLANCO)]])
        self.texto(s, M + 0.1, 4.45, W_UTIL - 0.2, 0.8, [[(
            "Una lámina por campaña, con su banner y lo mismo que muestra Mi competencia. "
            "Son las mismas campañas del Excel del mail.", 14, False, AZUL_CLARO)]])
        self.texto(s, M + 0.1, 6.55, W_UTIL - 0.2, 0.3, [[(
            f"La armó Valentina (Escuadrón Lechuza) con la corrida de las 7:30 del "
            f"{dt.date.fromisoformat(self.fecha):%d/%m/%Y}.", 11, False, AZUL_CLARO)]])

    def resumen(self, r: dict):
        s = self.lamina()
        self.texto(s, M, 0.32, 6, 0.5, [[("Resumen del día", 26, False, AZUL, LETRA_TITULOS)]])
        sub = fecha_dicha(self.fecha)
        sub += (f" · «Nueva» es contra la corrida del {fecha_dicha(r['comparado_con'])}" if r["comparado_con"]
                else " · sin corrida anterior para comparar: es la foto del día")
        self.texto(s, ANCHO - M - 7.5, 0.42, 7.5, 0.3, [[(sub, 11, False, GRIS)]], alinear="der")
        # Las cuatro cifras: cada cadena y lo que está en las tres.
        w = (W_UTIL - 3 * 0.25) / 4
        for i, c in enumerate(GDU + ("En las tres",)):
            x = M + i * (w + 0.25)
            if c in TONOS:
                fondo, tinta = TONOS[c]
                x_ = r["por_cadena"][c]
                numero, que = x_["campanas"], "campañas"
                partes = ([f"{x_['nuevas']} nuevas"] if r["comparado_con"] else []) + [
                    f"{x_['fuertes']} fuertes", f"{x_['con_banner']} con banner"]
                linea = " · ".join(partes)
            else:
                fondo, tinta = FONDO, AZUL
                numero, que, linea = r["en_las_tres"], "iguales en las tres", "una sola lámina para las tres cadenas"
            self.caja(s, x, 1.0, w, 1.55, fondo, redondeo=0.08)
            self.texto(s, x + 0.2, 1.12, w - 0.4, 0.3, [[(c, 13, True, tinta)]])
            self.texto(s, x + 0.2, 1.42, w - 0.4, 0.62, [[(str(numero), 34, False, tinta, LETRA_TITULOS),
                                                         (f"  {que}", 11, False, tinta)]], ancla="abajo")
            texto, _ = recortar(linea, w - 0.4, 10, 1)
            self.texto(s, x + 0.2, 2.12, w - 0.4, 0.25, [[(texto, 10, False, tinta)]])
        # Las tres listas.
        cols = [("Arrancaron hoy", ROJO, r["arrancaron"] if r["comparado_con"] else None, "nueva"),
                ("Las más fuertes", AZUL, r["fuertes"], "fuerza"),
                ("Terminan esta semana", TINTA, r["terminan"], "hasta")]
        w = (W_UTIL - 2 * 0.35) / 3
        fin = (6.4 if r["no_leidas"] else 6.85) - 0.3  # deja lugar para «y N más»
        for i, (titulo, color, lista, que) in enumerate(cols):
            x, y = M + i * (w + 0.35), 2.9
            self.caja(s, x, y, w, 0.05, color)
            cuantas = f"  {len(lista)}" if lista else ""
            self.texto(s, x, y + 0.14, w, 0.32, [[(titulo, 15, True, color), (cuantas, 15, False, GRIS)]])
            y += 0.6
            if lista is None:
                self.texto(s, x, y, w, 0.8, [[("Sin corrida anterior para comparar: no se sabe qué arrancó hoy.",
                                                 11, False, GRIS)]])
                continue
            if not lista:
                vacio = {"nueva": "Nada nuevo desde la corrida anterior.", "fuerza": "Ninguna se destaca hoy.",
                         "hasta": "Ninguna dice que termina en los próximos 7 días."}[que]
                self.texto(s, x, y, w, 0.5, [[(vacio, 11, False, GRIS)]])
                continue
            for k, camp in enumerate(lista):
                quien = "Las tres" if len(camp["cadenas"]) == 3 else cadenas_dichas(camp["cadenas"])
                hasta, pronto = hasta_dicho(camp["tarjeta"].get("hasta"), self.fecha)
                extra = {"nueva": "", "fuerza": camp["tarjeta"]["fuerza"]["por_que"], "hasta": hasta or ""}[que]
                cabeza = f"{quien} · "
                titulo_c, _ = recortar(camp["titulo"], w - ancho_in(cabeza, 11, True) - 0.02, 11, 1)
                alto = alto_linea(11) + (alto_linea(9.5) if extra else 0) + 0.14
                if k == 6 or y + alto > fin:
                    self.texto(s, x, y, w, 0.25, [[(f"y {len(lista) - k} más (en sus láminas)", 10, False, GRIS)]])
                    break
                parrafos = [[(cabeza, 11, True, AZUL if color == TINTA else color), (titulo_c, 11, False, TINTA)]]
                if extra:
                    extra_c, _ = recortar(extra, w, 9.5, 1)
                    rojo = que == "hasta" and pronto
                    parrafos.append([(extra_c, 9.5, rojo, ROJO if rojo else GRIS)])
                self.saltar(self.texto(s, x, y, w, alto - 0.1, parrafos), camp)
                y += alto
        if r["no_leidas"]:
            self.texto(s, M, 6.55, W_UTIL, 0.3, [[("No se pudo leer hoy: ", 11, True, ROJO),
                                                   (", ".join(r["no_leidas"]) + ". Lo de esa cadena sale de las otras "
                                                    "fuentes (bancos, bases).", 11, False, ROJO)]])

    def separador(self, parte: dict):
        """La lámina que abre cada parte: las cadenas, cuántas son y el índice (tocando una, va a su lámina)."""
        s = self.lamina()
        nombre, sub, lista = parte["nombre"], parte["sub"], parte["lista"]
        x = M
        for c in parte["cadenas"]:
            x = self.pastilla(s, x, 0.62, c, *TONOS[c]) + 0.1
        tam = 40
        while tam > 26 and ancho_in(nombre, tam, True, ROUNDED) > W_UTIL * HOLGURA:
            tam -= 2
        self.texto(s, M, 1.08, W_UTIL, 0.75, [[(nombre, tam, False, AZUL, LETRA_TITULOS)]])
        self.caja(s, M, 1.95, 1.5, 0.08, ROJO)
        n, nuevas = len(lista), sum(c["nueva"] for c in lista)
        fuertes = sum(c["tarjeta"]["fuerza"]["nivel"] == "fuerte" for c in lista)
        cifras = [f"{n} campaña" + ("s" if n != 1 else "")]
        if nuevas:
            cifras.append(f"{nuevas} nueva" + ("s" if nuevas != 1 else ""))
        if fuertes:
            cifras.append(f"{fuertes} fuerte" + ("s" if fuertes != 1 else ""))
        self.texto(s, M, 2.2, W_UTIL, 0.4, [[(sub, 18, False, GRIS), ("   " + " · ".join(cifras), 16, True, TINTA)]])
        # El índice: dos columnas, la más fuerte primero (el orden de las láminas).
        y0, paso, cols = 3.0, 0.34, 2
        filas = int((6.9 - y0) // paso)
        w = (W_UTIL - 0.5) / cols
        lugares = filas * cols
        for i, c in enumerate(lista):
            if i == lugares - 1 and len(lista) > lugares:
                x, y = M + (i // filas) * (w + 0.5), y0 + (i % filas) * paso
                self.texto(s, x + 0.3, y, w - 0.3, 0.25, [[(f"y {len(lista) - i} más", 11, False, GRIS)]])
                break
            x, y = M + (i // filas) * (w + 0.5), y0 + (i % filas) * paso
            self.caja(s, x, y + paso - 0.06, w, 0.008, "E2E8F0")
            self.rayitas(s, x, y + 0.02, c["tarjeta"]["fuerza"]["nivel"], escala=0.9)
            numero = str(self.numeros.get(id(c), ""))
            antes = [("Nueva · ", 12, True, ROJO)] if c["nueva"] else []
            if parte["con_cadenas"]:  # en «En dos cadenas», de cuáles es cada una
                antes.append((f"{cadenas_dichas(c['cadenas'])} · ", 12, True, AZUL))
            ancho_t = w - 0.3 - 0.5 - sum(ancho_in(r[0], 12, True) for r in antes)
            titulo, _ = recortar(c["titulo"], ancho_t, 12, 1)
            self.saltar(self.texto(s, x + 0.3, y, w - 0.8, alto_linea(12), [antes + [(titulo, 12, False, TINTA)]]), c)
            self.texto(s, x + w - 0.5, y, 0.5, alto_linea(12), [[(numero, 11, False, GRIS)]], alinear="der")

    # ---- la lámina de cada campaña

    def campana(self, c: dict):
        s = self.lamina()
        t = c["tarjeta"]
        # La cabecera: las cadenas, «Nueva», de dónde salió y hasta cuándo va.
        x = M
        for cad in c["cadenas"]:
            x = self.pastilla(s, x, 0.28, cad, *TONOS[cad]) + 0.08
        if c["nueva"]:
            x = self.pastilla(s, x, 0.28, "Nueva", ROJO, BLANCO) + 0.08
        hasta, pronto = hasta_dicho(t.get("hasta"), self.fecha)
        w_hasta = ancho_in(hasta, 12, True) / HOLGURA + 0.1 if hasta else 0
        if c["etiqueta"]:
            etiqueta, _ = recortar(c["etiqueta"], ANCHO - M - w_hasta - x - 0.3, 11, 1)
            self.texto(s, x + 0.06, 0.34, ANCHO - M - w_hasta - x - 0.2, 0.25, [[(etiqueta, 11, False, GRIS)]])
        if hasta:
            self.texto(s, ANCHO - M - w_hasta, 0.33, w_hasta, 0.26,
                       [[(hasta, 12, True, ROJO if pronto else GRIS)]], alinear="der")
        img = self.imagenes.get(c["huella"]) if c["huella"] else None
        if img and img[1] / img[2] >= ANCHA:
            self._ancha(s, c, img)
        else:
            self._al_costado(s, c, img)
        self._notas(s, c)

    def _ancha(self, s, c, img):
        """El banner arriba, a lo ancho; abajo el título, el detalle (si el título no es todo), dónde está y
        tres columnas: los datos, la sección y la fuerza, y los productos con el link."""
        pad, h_max = 0.12, 3.0
        dw = W_UTIL - 2 * pad
        dh = dw * img[2] / img[1]
        if dh > h_max - 2 * pad:
            dh = h_max - 2 * pad
            dw = dh * img[1] / img[2]
        self.caja(s, M, Y0, W_UTIL, dh + 2 * pad, FONDO, redondeo=0.03)
        self.imagen(s, c["huella"], M + (W_UTIL - dw) / 2, Y0 + pad, dw, dh)
        y = self._titulo(s, c, M, Y0 + dh + 2 * pad + 0.2, W_UTIL, 2)
        filas = self._filas_de_datos(c)
        a_lo_ancho = ("Detalle", "Dónde está")
        y = self._datos(s, M, y, W_UTIL, Y_FIN - y, [(n, " · ".join(v) if isinstance(v, list) else v, 2)
                                                     for n, v, _ in filas if n in a_lo_ancho])
        filas = [f for f in filas if f[0] not in a_lo_ancho]
        y += 0.06
        # Tres columnas: la de la vigencia, los días y el medio de pago (textos cortos), la del tipo, la
        # sección y la fuerza (la más ancha: el porqué de la fuerza entra en una línea) y la de los productos.
        w1, w3 = 3.0, 3.9
        w2 = W_UTIL - 2 * 0.3 - w1 - w3
        self._datos(s, M, y, w1, Y_FIN - y, [f for f in filas if f[0] in COLUMNA_1])
        self._datos(s, M + w1 + 0.3, y, w2, Y_FIN - y, [f for f in filas if f[0] not in COLUMNA_1])
        x3 = M + w1 + w2 + 0.6
        alto_link = self._link(s, c, x3, Y_FIN, w3, medir=True)
        self._productos(s, c, x3, y, w3, Y_FIN - alto_link - (0.12 if alto_link else 0))
        self._link(s, c, x3, Y_FIN, w3)

    def _al_costado(self, s, c, img):
        """El banner (o el recuadro «Sin imagen») a la izquierda, con el link abajo, y todo lo demás a la
        derecha: como la tarjeta abierta de Mi competencia."""
        w_izq, pad = 5.55, 0.15
        alto_link = self._link(s, c, M, 0, w_izq, medir=True)
        h_izq = Y_FIN - Y0 - (alto_link + 0.2 if alto_link else 0)
        if img:
            dw = w_izq - 2 * pad
            dh = dw * img[2] / img[1]
            if dh > h_izq - 2 * pad:
                dh = h_izq - 2 * pad
                dw = dh * img[1] / img[2]
            self.caja(s, M, Y0, w_izq, dh + 2 * pad, FONDO, redondeo=0.03)
            self.imagen(s, c["huella"], M + (w_izq - dw) / 2, Y0 + pad, dw, dh)
            abajo = Y0 + dh + 2 * pad
        else:
            abajo = self._sin_imagen(s, c, M, Y0, w_izq)
        if alto_link:
            self._link(s, c, M, abajo + 0.2 + alto_link, w_izq)
        x = M + w_izq + 0.4
        w = ANCHO - M - x
        y = self._titulo(s, c, x, Y0 - 0.02, w, 4)
        y = self._datos(s, x, y, w, Y_FIN - y, self._filas_de_datos(c))
        self._productos(s, c, x, y + 0.1, w, Y_FIN)

    def _sin_imagen(self, s, c, x, y, w) -> float:
        """La portada de una campaña sin banner, como la de Mi competencia (la cadena y la cifra de la promo),
        con «Sin imagen» y de dónde salió."""
        h = w * 9 / 16
        # El tono de la cadena; lo que está en varias, en el gris azulado de la plataforma.
        fondo, tinta = TONOS[c["cadenas"][0]] if len(c["cadenas"]) == 1 else (FONDO, AZUL)
        self.caja(s, x, y, w, h, fondo, redondeo=0.04)
        t = c["tarjeta"]
        cifra = cifra_de(t.get("promo") or "", t.get("tipo") or "")
        if cifra:
            self.texto(s, x + 0.3, y + 0.25, w - 1.9, 0.3, [[(cadenas_dichas(c["cadenas"]), 14, True, tinta)]])
        grande = cifra or cadenas_dichas(c["cadenas"])
        tam = 66 if cifra else 48
        while tam > 20 and ancho_in(grande, tam, True, ROUNDED) > (w - 0.6) * HOLGURA:
            tam -= 2
        self.texto(s, x + 0.3, y + h - 0.55 - alto_linea(tam), w - 0.6, alto_linea(tam),
                   [[(grande, tam, False, tinta, LETRA_TITULOS)]], ancla="abajo")
        self.pastilla(s, x + w - 0.3 - (ancho_in("Sin imagen", 10.5, True) + 0.3), y + 0.22, "Sin imagen", BLANCO,
                      tinta, tam=10.5)
        origen = (c["fila"].get("origen") or "").split(" + ")[0].split(" (")[0]
        if origen:
            texto, _ = recortar(origen, w - 0.6, 11, 1)
            self.texto(s, x + 0.3, y + h - 0.45, w - 0.6, 0.25, [[(texto, 11, False, tinta)]])
        return y + h

    def _titulo(self, s, c, x, y, w, max_lineas) -> float:
        titulo, n = recortar(c["titulo"], w, 22, max_lineas, negrita=True)
        self.texto(s, x, y, w, alto_linea(22) * n + 0.05, [[(titulo, 22, True, TINTA)]])
        return y + alto_linea(22) * n + 0.16

    def _filas_de_datos(self, c) -> list[tuple]:
        """Lo de la tarjeta abierta de Mi competencia, en su orden: (nombre, valor, líneas). Los días, el
        medio de pago, el tipo y la sección, solo si hay (como en la plataforma). «Dónde está» va con un
        renglón por cadena y «Qué tan fuerte» con la fuerza de la tarjeta ({nivel, puntos, por_que})."""
        t = c["tarjeta"]
        out = [("Detalle", c["detalle"], 3)] if c.get("detalle") else []
        out.append(("Vigencia", vigencia_dicha(t, self.fecha) or "No indicada", 1))
        if (t.get("dias") or "").strip():
            out.append(("Días", t["dias"], 2))
        if (t.get("medio_condicion") or "").strip():
            out.append(("Con", t["medio_condicion"], 2))
        if (t.get("tipo") or "").strip():
            out.append(("Tipo", t["tipo"], 2))
        if len(c["cadenas"]) > 1 or len(c["donde"]) > 1:
            donde = [f"{cad}: {donde_dicho(d, junto=True)}" for cad, d in c["donde"]]
        else:
            donde = [donde_dicho(d) for _, d in c["donde"]]
        if not donde:
            origen = (c["fila"].get("origen") or "").split(" + ")[0].split(" (")[0]
            donde = [f"No está en la portada: sale de {origen[:1].lower() + origen[1:]}" if origen
                     else "No está en la portada"]
        out.append(("Dónde está", donde, 2))
        secciones = [seccion_dicha(x) for x in (t.get("subsecciones") or t.get("secciones") or [])]
        if secciones:
            por = POR_QUE_SECCION.get(t.get("seccion_por") or "")
            out.append(("Sección", ", ".join(secciones) + (f" · {por}" if por else ""), 2))
        out.append(("Qué tan fuerte", t["fuerza"], 2))
        return out

    def _datos(self, s, x, y, w, alto, filas) -> float:
        """Las filas de datos (nombre a la izquierda, valor a la derecha) desde `y`, sin pasar de `y + alto`.
        Un valor que es una lista va con un renglón por cosa (hasta `líneas` cada una)."""
        lh = alto_linea(TAM)
        fin = y + alto
        for nombre, valor, max_l in filas:
            if isinstance(valor, dict):  # qué tan fuerte: las rayitas, la palabra y el porqué
                palabra = NIVELES.get(valor.get("nivel"), str(valor.get("nivel") or ""))
                resto = f" · {valor['por_que']}" if valor.get("por_que") else ""
                vw = w - ETIQUETA_W - 0.3
                texto, n = recortar(palabra + resto, vw, TAM, max_l)
                if y + n * lh > fin:
                    break
                cuerpo = texto[len(palabra):] if texto.startswith(palabra) else texto
                self.rayitas(s, x + ETIQUETA_W, y + 0.02, valor.get("nivel"))
                parrafos = [[(palabra, TAM, True, ROJO if valor.get("nivel") == "fuerte" else TINTA),
                             (cuerpo, TAM, False, GRIS)]]
                vx = x + ETIQUETA_W + 0.3
            else:
                vw = w - ETIQUETA_W
                cosas = valor if isinstance(valor, list) else [valor]
                parrafos, n = [], 0
                for cosa in cosas:
                    texto, k = recortar(cosa, vw, TAM, max_l)
                    parrafos.append([(texto, TAM, False, TINTA)])
                    n += k
                if y + n * lh > fin:
                    break
                vx = x + ETIQUETA_W
            self.texto(s, x, y + 0.02, ETIQUETA_W, lh, [[(nombre, TAM_ETIQUETA, False, GRIS)]])
            self.texto(s, vx, y, vw, n * lh + 0.02, parrafos)
            y += n * lh + 0.09
        return y

    def _productos(self, s, c, x, y, w, fin) -> float:
        """Los productos principales de la promo, con su precio (y el de antes, tachado, con el descuento)."""
        t = c["tarjeta"]
        prods = [p for p in t.get("productos") or [] if p.get("nombre")]
        if not prods:
            return y
        tam, lh = 11, alto_linea(11)
        paso = lh + 0.09
        caben = int((fin - y - alto_linea(12) - 0.1) // paso)
        if caben < 1:
            return y
        mostrar = prods[:min(caben, 6)]
        cabeza = "Productos" + (f" en {t['cadena']}" if len(c["cadenas"]) > 1 else "")
        total = int(t.get("productos_total") or len(prods))
        if total > len(mostrar):
            cabeza += f" ({len(mostrar)} de {total})"
        self.texto(s, x, y, w, alto_linea(12), [[(cabeza, 12, True, TINTA)]])
        y += alto_linea(12) + 0.1
        for p in mostrar:
            precio = precio_dicho(p.get("moneda"), p.get("precio"))
            antes = precio_dicho(p.get("moneda"), p.get("precio_antes"))
            desc = descuento_dicho(p.get("precio"), p.get("precio_antes"))
            runs = [(precio, tam, True, TINTA)] if precio else []
            pw = ancho_in(precio, tam, True)
            if antes and desc:  # el de antes tachado (sin tachar los espacios de adelante) y el descuento
                runs += [("  ", 9.5, False, GRIS), (antes, 9.5, False, GRIS, None, None, True),
                         (f" {desc}", 9.5, True, VERDE)]
                pw += ancho_in(f"  {antes}", 9.5) + ancho_in(f" {desc}", 9.5, True)
            pw = pw / HOLGURA + 0.05 if runs else 0
            self.caja(s, x, y - 0.05, w, 0.008, "E2E8F0")
            nombre, _ = recortar(p["nombre"], w - pw - 0.15, tam, 1)
            self.texto(s, x, y, w - pw - 0.1, lh, [[(nombre, tam, False, TINTA)]])
            if runs:
                self.texto(s, x + w - pw, y, pw, lh, [runs], alinear="der")
            y += paso
        return y

    def _link(self, s, c, x, abajo, w, medir=False) -> float:
        """El botón «Ir a la promo en Disco» (a donde lleva el banner) y el link escrito; si no lleva a ningún
        lado, «Ver la página» (donde se vio: la portada, las bases). Devuelve cuánto ocupa."""
        t = c["tarjeta"]
        link = t.get("link") if str(t.get("link") or "").startswith("https://") else ""
        fuente = t.get("fuente") if str(t.get("fuente") or "").startswith("https://") else ""
        url = link or fuente
        if not url:
            return 0
        alto = 0.42 + 0.08 + alto_linea(9.5)
        if medir:
            return alto
        del_sitio = (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.") == \
            {"Disco": "disco.com.uy", "Devoto": "devoto.com.uy", "Géant": "geant.com.uy"}.get(t["cadena"])
        boton = ("Ir a la promo" if link else "Ver la página") + (f" en {t['cadena']}" if del_sitio else "")
        y = abajo - alto
        bw = min(w, ancho_in(boton + "  ›", 12, True) / HOLGURA + 0.4)
        b = self.caja(s, x, y, bw, 0.42, TINTA, redondeo=0.2, link=url)
        self.texto(s, 0, 0, 0, 0, [[(boton + "  ›", 12, True, BLANCO)]], alinear="centro", ancla="medio", en=b)
        escrito, _ = recortar(re.sub(r"^https://(www\.)?", "", url), w, 9.5, 1)
        self.texto(s, x, y + 0.5, w, alto_linea(9.5) + 0.02, [[(escrito, 9.5, False, AZUL, None, url)]])
        return alto

    def _notas(self, s, c):
        """En las notas de la lámina, el texto entero y los links (lo que en la lámina se cortó)."""
        t, f = c["tarjeta"], c["fila"]
        renglones = [t.get("promo") or ""]
        for fx in c["filas"]:
            if fx.get("posicion"):
                renglones.append(f"{fx.get('cadena')}: {fx['posicion']}")
        for nombre, valor in (("Vigencia", f.get("vigencia")), ("Días", t.get("dias")),
                              ("Medio de pago o condición", t.get("medio_condicion")), ("Tipo", t.get("tipo")),
                              ("Origen del dato", f.get("origen")), ("Notas", f.get("nota")),
                              ("A dónde lleva", t.get("link")), ("Dónde se vio", t.get("fuente")),
                              ("Imagen", f.get("imagen"))):
            if valor:
                renglones.append(f"{nombre}: {valor}")
        s.notes_slide.notes_text_frame.text = "\n".join(renglones)


# --------------------------------------------------------------------------- armar

def _numeros(partes) -> dict[int, int]:
    """En qué lámina queda cada campaña (la tapa es la 1 y el resumen la 2; cada parte abre con la suya)."""
    out, n = {}, 2
    for parte in partes:
        n += 1
        for c in parte["lista"]:
            n += 1
            out[id(c)] = n
    return out


def _armar(datos: dict, campanas: list[dict], partes, r: dict, rutas: dict[str, Path], ruta: Path,
           ancho: int, calidad: int) -> tuple[int, int]:
    imagenes = {}
    for h, p in rutas.items():
        if (x := preparar_imagen(p, ancho, calidad)) is not None:
            imagenes[h] = x
    laminas = 2 + len(partes) + len(campanas)
    mazo = _Mazo(datos["fecha"], laminas, imagenes, _numeros(partes))
    mazo.tapa(r, len(campanas), sum(1 for c in campanas if c["huella"] in imagenes))
    mazo.resumen(r)
    for parte in partes:
        mazo.separador(parte)
        for c in parte["lista"]:
            mazo.campana(c)
    mazo.cerrar()
    tmp = ruta.with_name(f".{ruta.name}.armando")
    mazo.prs.save(tmp)
    os.replace(tmp, ruta)
    return laminas, sum(1 for c in campanas if c["huella"] in imagenes)


def presentacion_desde_datos(datos: dict, ruta: Path, *, banners: list[Path] = (), lecturas: dict | None = None,
                             secciones: dict | None = None, bajar=None, cache: Path | None = None,
                             tope_mb: float = TOPE_MB) -> dict | None:
    """Arma la presentación de las campañas de GDU del día en `ruta`. None (y sin archivo) si hoy no hay
    ninguna de GDU. `bajar` (bajar_de_la_cadena) trae los banners que no están en `banners`. Si el
    archivo pasa de `tope_mb`, se rehace con las imágenes más chicas; si igual pasa, ErrorDePresentacion."""
    ruta = Path(ruta)
    filas = filas_de_gdu(datos)
    if not filas:
        return None
    rutas = buscar_banners(filas, [Path(b) for b in banners])
    if bajar is not None:
        rutas.update(bajar(filas, Path(cache or ruta.parent / "banners_de_la_cadena"), rutas))
    tarjetas = tarjetas_de_gdu(datos, filas, secciones or {}, lecturas or {}, set(rutas))
    campanas = agrupar(tarjetas, filas, comparado=bool(datos.get("comparado_con")))
    partes = partes_de_la_presentacion(campanas)
    r = resumen_de_gdu(datos, campanas)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    mb = 0.0
    for ancho, calidad in CALIDADES:
        laminas, con_banner = _armar(datos, campanas, partes, r, rutas, ruta, ancho, calidad)
        mb = ruta.stat().st_size / 1e6
        if mb <= tope_mb:
            return {"fecha": datos["fecha"], "laminas": laminas, "campanas": len(campanas), "filas": len(filas),
                    "con_banner": con_banner, "sin_banner": len(campanas) - con_banner, "mb": round(mb, 2),
                    "imagenes": f"{ancho} px, calidad {calidad}"}
    ruta.unlink(missing_ok=True)
    raise ErrorDePresentacion(f"pesa {mb:.1f} MB aun con las imágenes más chicas (el tope es {tope_mb:.0f} MB)")


# --------------------------------------------------------------------------- programa

def _leer_json(ruta: Path | None, defecto):
    if not ruta or not Path(ruta).is_file():
        return defecto
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto
    return datos if isinstance(datos, type(defecto)) else defecto


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dia", required=True, help="el campanas_AAAA-MM-DD.json del día (después de «aplicar»)")
    ap.add_argument("--salida", help="por defecto, campanas_gdu_<fecha>.pptx al lado del día")
    ap.add_argument("--banners", action="append", help="carpeta con <huella>.jpg (se puede repetir)")
    ap.add_argument("--lecturas", help="lo que leyó Valentina (lecturas.json)")
    ap.add_argument("--secciones", help="las secciones del día que calculó la plataforma (secciones.json)")
    ap.add_argument("--sin-red", action="store_true", help="no bajar de la cadena los banners que falten")
    ap.add_argument("--forzar", action="store_true", help="armarla aunque no sea lunes (para probar)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    dia = Path(a.dia)
    datos = _leer_json(dia, {})
    fecha = str(datos.get("fecha") or "")
    try:
        lunes = es_lunes(fecha)
    except ValueError:
        print(f"!!! No se pudo leer el día ({dia.name}): sin la presentación de GDU")
        return 1
    if not lunes and not a.forzar:
        print("Hoy no es lunes: sin presentación")
        return 0
    salida = Path(a.salida) if a.salida else dia.with_name(f"campanas_gdu_{fecha}.pptx")
    salida.unlink(missing_ok=True)
    carpeta = dia.parent
    banners = [Path(b) for b in a.banners] if a.banners else [carpeta / "banners_gdu", carpeta / "banners_para_leer"]
    try:
        r = presentacion_desde_datos(
            datos, salida, banners=banners,
            lecturas=_leer_json(Path(a.lecturas) if a.lecturas else carpeta / "lecturas.json", {}),
            secciones=_leer_json(Path(a.secciones) if a.secciones else carpeta / "secciones.json", {}),
            bajar=None if a.sin_red else bajar_de_la_cadena, cache=carpeta / "banners_de_la_cadena")
    except Exception as e:  # noqa: BLE001  (sin la presentación, el mail sale igual)
        salida.unlink(missing_ok=True)
        pista = " (¿está python-pptx en el venv?)" if isinstance(e, ImportError) else ""
        print(f"!!! No se pudo armar la presentación de GDU: {type(e).__name__}: {str(e)[:200]}{pista}")
        return 1
    if r is None:
        print("Hoy no hay campañas de Disco, Devoto ni Géant: sin presentación")
        return 0
    print(f"=== Presentación de GDU: {r['campanas']} campañas ({r['con_banner']} con banner, {r['filas']} filas del "
          f"Excel) en {r['laminas']} láminas, {r['mb']:.1f} MB -> {salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
