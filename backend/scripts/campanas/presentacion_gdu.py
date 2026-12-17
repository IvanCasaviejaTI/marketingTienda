#!/usr/bin/env python3
"""La presentación de los lunes: las campañas de GDU (Disco, Devoto y Géant) del día, en PowerPoint,
para el mail de campañas de Valentina y para mostrar en la reunión de los lunes.

Ivan (15/12/2026): «Lo que se presenta todos los lunes es un reporte de GDU entero de todas las
campañas: una PPT en la que se ponen los pantallazos de todas las acciones, de los banners, de las
promociones, con un poco de información de los banners, así tal cual como vos lo armás en la
plataforma, pero en una PPT… que solo lo mande los lunes».

- Las filas son las MISMAS del Excel del mail: el campanas_F.json después de «aplicar» (con lo que
  Valentina leyó en los banners), solo las de Disco, Devoto y Géant.
- Cada lámina dice lo mismo que la tarjeta de Mi competencia (app/services/mi_competencia.armar, con
  el perfil vacío): la cadena, el título, hasta cuándo va, la vigencia, los días, el medio de pago, el
  tipo, dónde está, la sección, qué tan fuerte es, los productos principales con su precio y el link.
- Una campaña, una lámina: lo que es la misma campaña va junto aunque cada cadena suba su propio
  recorte del banner o la promo esté en un banner y en unas bases (juntar: la misma imagen, el mismo
  texto, la misma lectura de Valentina, el mismo destino del link o la misma colección, el mismo nombre
  de banner, productos en común, el banner y las únicas bases de su cadena que lo nombran (con un nombre
  que diga cuál es: «Visa» sola, no), o el catálogo de una cadena con el banner de esa cadena de las mismas
  fechas; nunca con fechas que no coinciden, ni por un nombre que no dice nada como «catalogo», ni lo que
  lleva a lugares distintos). Arriba, las cadenas donde está; en «Dónde está», el lugar en cada una (y el
  catálogo que se le sumó, con su nombre, si no es el de la campaña: si se juntó mal, se ve).
- El orden: primero lo que está en las tres cadenas, después lo que está en dos y lo de cada una sola
  (Disco, Devoto, Géant), cada parte con su índice (si no entra en una lámina, sigue en otra; la parte de
  una o dos campañas va directo, con la parte en la cabecera), y en cada parte la más fuerte primero.
  Antes, la tapa, el resumen de la semana (cuántas por cadena, qué arrancó y qué terminó en la semana) y
  lo que más se destaca (las de fuerza media o fuerte y las que terminan en los próximos 7 días); sin nada
  con qué comparar, el resumen del día y lo que más se destaca van en una sola lámina, si entran.
- La semana: la reunión es semanal, así que «arrancó», «terminó» y la insignia «Nueva» son contra la
  corrida de hace una semana (el lunes anterior) o, cerca de esa fecha, la del día en el que se leyeron
  las tres de GDU (o alguna), del historial ($S/historial, lo baja plataforma_campanas.py); si no es la de
  hace una semana, la lámina lo dice y las listas dicen desde cuándo. Se compara cada cadena con lo suyo:
  lo que GDU extiende de una cadena a otra también arrancó, en esa («Disco y Devoto · Juguetes», la
  insignia «Nueva en Disco y Devoto»), y lo que se fue de una cadena terminó en esa. La cadena que ese día
  no se leyó, «no se pudo comparar»; la que no se pudo leer hoy, «no se pudo leer hoy». Sin historial, la
  corrida anterior del día.
- Para proyectar: los datos en 18 pt, el título en 28, los productos en 16 (a lo sumo 4; el precio de
  antes en 15 y el descuento en 16) y el banner lo más grande que entra. Los muy anchos (casi todos los de
  GDU) van arriba, a lo ancho; los medianos con productos, arriba a la izquierda con los productos abajo
  en dos columnas; los demás, al costado. El catálogo sin banner, con su tapa (se baja del CDN de GDU).
  Sin imagen (unas bases), la tarjeta grande con la cifra de la oferta («Sin imagen»). Las fechas de otro
  año llevan el año. En las listas del resumen, el título en dos renglones si entra toda la lista y su
  dato en 16. Las imágenes van en JPEG de hasta 1280 px: si el archivo pasa de 15 MB, se rehace más
  liviano. Los links, con los espacios escapados.
- Los textos que no entran se cortan con «…» (el texto entero queda en las notas de la lámina): el título
  largo sigue en «Detalle» desde donde se cortó, y al nombre de un producto se le saca lo del medio (lo
  que lo distingue de los otros está al final). En el índice y en las listas, el nombre sin «(lleva a: …)».

    python presentacion_gdu.py --dia /tmp/campanas/campanas_2026-12-21.json
        [--salida /tmp/campanas/campanas_gdu_2026-12-21.pptx]
        [--banners /tmp/campanas/banners_gdu --banners /tmp/campanas/banners_para_leer]
        [--lecturas /tmp/campanas/lecturas.json] [--secciones /tmp/campanas/secciones.json]
        [--historial /tmp/campanas/historial] [--sin-red] [--forzar]

Solo los lunes, por la fecha del día (no por el reloj): otro día dice «Hoy no es lunes: sin
presentación», sale con 0 y no deja archivo (--forzar la arma igual, para probar). Por defecto busca
todo al lado del día: banners_gdu/ y banners_para_leer/ (<huella>.jpg, los baja plataforma_campanas.py
presentacion), lecturas.json, secciones.json e historial/, y la deja en campanas_gdu_<fecha>.pptx. Un
banner que no está en esas carpetas sale de lo completado desde la nube (imagen_local) o, si no, se baja
de la cadena (su CDN, con poco plazo; --sin-red no lo intenta). Si algo falla, dice «!!!», sale con 1 y
no deja archivo: el mail sale igual, sin la presentación.

Necesita python-pptx y Pillow (el venv de la rutina los instala los lunes, campanas_del_dia.sh).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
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
# «Se destaca»: la fuerza media o fuerte de Mi competencia (mi_competencia.MEDIA; una prueba lo cuida).
DESTACA = 2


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
TINTA, GRIS, GRIS_CLARO, FONDO, BLANCO = "0F172A", "475569", "CBD5E1", "F1F5F9", "FFFFFF"
VERDE = "047857"
AZUL_CLARO = "C9D8EE"  # el texto chico sobre el azul de la tapa
# Un tono por cadena, para reconocerla de un vistazo (fondo, texto). No son los colores de las cadenas.
TONOS = {"Disco": ("D1FAE5", "065F46"), "Devoto": ("E0F2FE", "075985"), "Géant": ("FEF3C7", "92400E")}
# Gotham Rounded (la de la marca) no viene en las PC: Arial para leer y Arial Rounded para los títulos
# grandes (si falta, PowerPoint pone otra parecida).
LETRA, LETRA_TITULOS = "Arial", "Arial Rounded MT Bold"


# --------------------------------------------------------------------------- textos que se pueden escribir
# U+FFFE, U+FFFF, un surrogate suelto (un JSON con «\ud83c» sin su pareja) y los caracteres de control
# (U+0000–U+001F, menos el tab y los saltos de línea) no van en un XML: tiraban la presentación entera (en
# un link, python-pptx no los escapa). Se sacan de todo lo del día antes de armarla.

_NO_VAN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def limpio(texto) -> str:
    return _NO_VAN.sub("", texto if isinstance(texto, str) else str(texto or ""))


def url_para_link(url) -> str:
    """El link de un botón o de un texto, con los espacios (y lo demás que no va en una URL) escapados: Géant
    publica «…utmi_pc=mujer -textil_b4» y algún visor no abre un link con un espacio. Lo que ya viene escapado
    («%20») queda igual; en las notas va el link tal cual."""
    return urllib.parse.quote(limpio(url).strip(), safe=":/?#[]@!$&'()*+,;=%~")


def sin_caracteres_rotos(x):
    """Lo mismo, con los textos sacados de esos caracteres (en todo el árbol: dicts, listas y textos)."""
    if isinstance(x, str):
        return limpio(x)
    if isinstance(x, list):
        return [sin_caracteres_rotos(v) for v in x]
    if isinstance(x, dict):
        return {(limpio(k) if isinstance(k, str) else k): sin_caracteres_rotos(v) for k, v in x.items()}
    return x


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


def _reglas_de_medicion():
    """Las reglas de medición de las cenefas (app/services/cenefas/reglas_medicion.py, que lee el único
    archivo donde viven: app/data/reglas_de_medicion.json). El alto de un renglón es la misma regla de
    PowerPoint, y test_factor_voladita.py no deja escribirla a mano. Se carga el archivo del módulo y no el
    paquete: el paquete trae el motor de cenefas entero (sqlalchemy, la configuración de la app), que el
    venv de la rutina no tiene."""
    ruta = BACKEND / "app" / "services" / "cenefas" / "reglas_medicion.py"
    spec = importlib.util.spec_from_file_location("_reglas_de_medicion_gdu", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.REGLAS


# Cuánto ocupa de alto un renglón, en múltiplos del tamaño de la letra (el interlineado de PowerPoint).
ALTO_DE_LINEA = _reglas_de_medicion().alto_de_linea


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
    # Que no corte en una palabra que no dice nada («15% de…», «30% de descuento los…»): el corte queda en
    # la última que sí («15%…»), y lo que sigue, en el resto (recortar_y_resto).
    palabras = ultima.split(" ")
    while len(palabras) > 1 and _norm(palabras[-1]) in VACIAS:
        palabras.pop()
    ultima = re.sub(r"[\s,;:.–-]+$", "", " ".join(palabras))
    return "\n".join(partes[:max_lineas - 1] + [ultima + "…"]), max_lineas


def recortar_y_resto(texto: str, ancho: float, tam: float, max_lineas: int, negrita: bool = False,
                     factor: float = 1.0) -> tuple[str, int, str]:
    """Como recortar, y además lo que quedó afuera (vacío si entra todo): para seguir el texto en otro
    lado (el título largo sigue en «Detalle», sin que se pierda lo del medio)."""
    corto, n = recortar(texto, ancho, tam, max_lineas, negrita, factor)
    entero = " ".join((texto or "").split())
    if len(lineas(entero, ancho, tam, negrita, factor)) <= max_lineas:
        return corto, n, ""
    pos = 0  # hasta dónde llega lo que se ve, letra por letra (los saltos de línea no cuentan)
    for ch in corto[:-1]:
        if ch.isspace():
            continue
        while pos < len(entero) and entero[pos] == " ":
            pos += 1
        if pos >= len(entero) or entero[pos] != ch:
            break
        pos += 1
    if 0 < pos < len(entero) and entero[pos].isalnum() and entero[pos - 1].isalnum():
        pos = entero.rfind(" ", 0, pos) + 1  # una palabra cortada por la mitad (un link): sigue entera en el resto
    return corto, n, entero[pos:].lstrip(" ,;:.–-")


def recortar_al_medio(texto: str, ancho: float, tam: float, max_lineas: int, negrita: bool = False) -> tuple[str, int]:
    """Como recortar, pero lo que no entra se saca del medio: «Whisky Escocés JOHNNIE WALKER … Tumbler 100 ml».
    En el nombre de un producto lo que lo distingue de los otros (la variante, el tamaño) está al final."""
    texto = " ".join((texto or "").split())
    partes = lineas(texto, ancho, tam, negrita)
    if len(partes) <= max_lineas:
        return "\n".join(partes), max(1, len(partes))
    palabras = texto.split()
    for cola in (3, 2, 1):  # las últimas palabras, siempre; de adelante, las que entren
        if len(palabras) < cola + 3:
            continue
        for cabeza in range(len(palabras) - cola - 1, 1, -1):
            prueba = lineas(" ".join(palabras[:cabeza] + ["…"] + palabras[-cola:]), ancho, tam, negrita)
            if len(prueba) <= max_lineas:
                return "\n".join(prueba), len(prueba)
    return recortar(texto, ancho, tam, max_lineas, negrita)


def entra(texto: str, ancho: float, tam: float, negrita: bool = False) -> bool:
    return ancho_pt(texto, tam, negrita) <= ancho * 72 * HOLGURA


def alto_linea(tam: float) -> float:
    """La altura de una línea (en pulgadas) con el interlineado fijo que se usa en todo el mazo."""
    return tam * ALTO_DE_LINEA / 72


# --------------------------------------------------------------------------- lo que muestra la plataforma
# Casi lo mismo que frontend/lib/mi-competencia.ts (tituloDe, cifraDe, dondeDicho, seccionDicha,
# precioDicho, descuentoDicho, diaCorto, diasQueFaltan), en Python. Para la reunión, dos cosas distintas:
# el título sin la ruta de la web («(lleva a: /textiles)») y la cifra grande nunca es un mínimo de compra.

LARGO_TITULO = 140
POR_QUE_SECCION = {"productos": "según sus productos", "toda la tienda": "es para toda la tienda",
                   "la cadena": "según lo que vende la cadena", "el texto": "según lo que dice la promo",
                   "la marca": "según la marca", "Valentina": "la leyó Valentina en el banner"}
NIVELES = {"fuerte": "Fuerte", "media": "Media", "suave": "Suave"}
ETIQUETA = re.compile(r"^\[([^\]]{1,30})\]\s*")
# «(lleva a: /product/cerveza-…)», «(lleva a: https://…)»: una ruta o una URL, no un nombre.
LLEVA_A_RUTA = re.compile(r"\s*\(lleva a:\s*(?:/|https?://|www\.)[^)]*\)", re.I)
LLEVA_A = re.compile(r"\(lleva a:\s*([^)]*)\)", re.I)
# «Catálogo «Catálogo de Fidelidad»»: GDU ya le puso «Catálogo» al nombre; el título es «Catálogo de Fidelidad».
CATALOGO_DOBLE = re.compile(r"^Cat[aá]logo\s+«\s*(Cat[aá]logo\b[^»]*?)\s*»$", re.I)


def _gritado(texto: str) -> bool:
    letras = re.sub(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", "", texto)
    if len(letras) < 6:
        return False
    return len(re.sub(r"[^A-ZÁÉÍÓÚÜÑ]", "", letras)) / len(letras) > 0.8


def _titulo_y_detalle(promo: str, cortar: bool = True) -> tuple[str, str | None, str]:
    """(título, etiqueta, detalle). El detalle es lo que el título dejó afuera: lo de después de los dos
    puntos o, si el título se cortó por largo, lo que sigue (con «…» adelante, sin repetir el título).
    `cortar=False`: el título sin cortar por largo (la lámina lo corta donde deja de entrar)."""
    texto = " ".join((promo or "").split())
    etiqueta = None
    if (m := ETIQUETA.match(texto)):
        etiqueta, texto = m.group(1).strip(), texto[m.end():]
    texto = CATALOGO_DOBLE.sub(r"\1", LLEVA_A_RUTA.sub("", texto).strip())
    detalle = ""
    if len(texto) > LARGO_TITULO:
        dos = texto.find(":")
        if 12 <= dos <= 90:
            texto, detalle = texto[:dos].strip(), texto[dos + 1:].strip()
    if _gritado(texto):
        texto = texto.lower()
    texto = texto[:1].upper() + texto[1:]  # «mujer (lleva a: …)» → «Mujer (lleva a: …)»
    if len(texto) > LARGO_TITULO and cortar:
        corte = texto.rfind(" ", 0, LARGO_TITULO + 1)
        corte = corte if corte > 60 else LARGO_TITULO
        detalle = "…" + texto[corte:].strip()
        texto = re.sub(r"[\s,;:.–-]+$", "", texto[:corte]) + "…"
    if detalle and _gritado(detalle):
        detalle = detalle.lower()
    return texto, etiqueta, detalle


def titulo_de(promo: str) -> tuple[str, str | None, bool]:
    """(título, etiqueta, completo): «[Banner] …» → etiqueta «Banner»; el texto legal entero, lo de antes
    de los dos puntos; todo en mayúsculas, en minúscula; sin «(lleva a: /ruta)». Como tituloDe."""
    titulo, etiqueta, detalle = _titulo_y_detalle(promo)
    return titulo, etiqueta, not detalle


def detalle_de(promo: str) -> str:
    """Lo que el título dejó afuera (el texto legal largo de unas bases). Vacío si el título lo dice todo."""
    return _titulo_y_detalle(promo)[2]


def titulo_corto(titulo: str) -> str:
    """Para el índice y las listas del resumen: el nombre, sin «(lleva a: …)» («Black Label Walker»); el
    «lleva a» queda en el título de la lámina de la campaña. Si el nombre solo no dice nada («Martes (lleva
    a: Mercado de Carnes)», «Catalogo (lleva a: …)»), el título entero."""
    nombre = re.sub(r"\s*\(lleva a:[^)]*(\)|…?$)", "", titulo or "", flags=re.I).strip()
    if nombre == (titulo or "").strip() or not (_palabras(nombre) - GENERICOS):
        return titulo
    return nombre


# Lo que va antes de un mínimo de compra: «mínimo de compra: $600», «compra mínima de», «compras mayores a»,
# «superiores o iguales a», «que superen los», «compras desde», «compras web a partir de», «por cada compra
# de»… «A partir de» solo si habla de la compra (o de lo que se gasta): «Canastas navideñas a partir de
# $ 990» es el precio, la oferta.
_MINIMO = re.compile(
    r"(m[ií]nim[oa]s?(\s+de(\s+compras?)?)?|compras?\s+m[ií]nimas?(\s+de)?"
    r"|(mayor|superior)(es)?(\s+o\s+iguales?)?\s+(a|de)(\s+los)?|iguales?\s+o\s+(mayor|superior)(es)?\s+(a|de)(\s+los)?"
    r"|(que\s+)?super(en|e|ando)(\s+los)?|compras?\s+desde|(compras?|gast\w*)(\s+\S+){0,3}?\s+a\s+partir\s+de"
    r"|m[aá]s\s+de|por\s+cada\s+compra(\s+de)?|por\s+compras?\s+de)\s*:?\s*$", re.I)
# Y lo que va después: «$ 1.000 o más», «$ 1.000 en adelante».
_MINIMO_DESPUES = re.compile(r"^\s*(o\s+m[aá]s|en\s+adelante|o\s+superiores?)\b", re.I)


def cifra_de(*textos: str) -> str | None:
    """Lo que se ve grande en la portada de una campaña sin banner: «40%», «2x1», las cuotas, «Envío
    gratis», «Sorteo», el precio. Nunca un mínimo de compra («compras mayores a $600» no es la oferta)."""
    t = " ".join(x for x in textos if x)
    pcts = [int(x) for x in re.findall(r"(\d{1,2})\s?%", t) if int(x) > 0]
    if pcts:
        return f"{max(pcts)}%"
    if (m := re.search(r"\b(\d)\s?[xX]\s?(\d)\b", t)):
        return f"{m.group(1)}x{m.group(2)}"
    if (m := re.search(r"(\d{1,2})\s?cuotas", t, re.I)):
        return f"{m.group(1)} cuotas"
    if re.search(r"env[ií]os? gratis", t, re.I):
        return "Envío gratis"
    if re.search(r"sorteo", t, re.I):  # antes que el monto: en un sorteo, el monto es lo que hay que comprar
        return "Sorteo"
    for m in re.finditer(r"(U\$S|US\$|\$)\s?(\d{1,3}(?:\.\d{3})+|\d{2,6})(?:,\d+)?", t):
        if not (_MINIMO.search(t[max(0, m.start() - 40):m.start()]) or _MINIMO_DESPUES.match(t[m.end():m.end() + 20])):
            return f"{'$' if m.group(1) == '$' else 'US$'} {m.group(2)}"
    return None


def donde_dicho(posicion: str, junto: bool = False) -> str:
    """«Carrusel principal 1/8; Banner de portada 3» → «Carrusel principal, lugar 1 de 8 · Banner de portada 3».
    `junto` (cuando va al lado de otras cadenas): «… lugar 1 de 8 y banner de portada 3» (con tres: «…, … y
    …»), para que el « · » quede solo entre cadena y cadena."""
    partes = [re.sub(r"^(.*?)\s+(\d+)/(\d+)$", r"\1, lugar \2 de \3", p.strip())
              for p in (posicion or "").split(";") if p.strip()]
    if not junto or len(partes) < 2:
        return " · ".join(partes)
    partes = [p if i == 0 else p[:1].lower() + p[1:] for i, p in enumerate(partes)]
    return ", ".join(partes[:-1]) + " y " + partes[-1]


def seccion_dicha(s: str) -> str:
    """«Almacén > Copetín» → «Copetín (Almacén)»."""
    arriba, _, abajo = s.partition(" > ")
    return f"{abajo} ({arriba})" if abajo else s


def _de_otro_anio(iso: str | None, hoy: str | None) -> bool:
    """Si la fecha es de otro año que `hoy`: va con el año («06/01» sola no dice de qué año es)."""
    return bool(hoy and re.match(r"^\d{4}-", iso or "") and iso[:4] != hoy[:4])


def dia_corto(iso: str | None, hoy: str | None = None, con_anio: bool = False) -> str:
    """«06/01»; con el año si es de otro año que `hoy` (o si se pide): «06/01/2027»."""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", iso or "")
    if not m:
        return ""
    return f"{m.group(3)}/{m.group(2)}" + (f"/{m.group(1)}" if con_anio or _de_otro_anio(iso, hoy) else "")


def dias_que_faltan(hasta: str | None, hoy: str) -> int | None:
    try:
        return (dt.date.fromisoformat((hasta or "")[:10]) - dt.date.fromisoformat(hoy[:10])).days
    except ValueError:
        return None


def hasta_dicho(hasta: str | None, hoy: str, desde: str | None = None) -> tuple[str | None, bool]:
    """«Termina hoy», «Termina mañana», «Hasta el 30/12» (y si es pronto: 3 días o menos). Con el año si
    termina otro año: «Hasta el 06/01/2027», nunca «06/01» solo. (`desde` no cambia nada: queda por las
    llamadas de antes.)"""
    faltan = dias_que_faltan(hasta, hoy)
    if faltan is None:
        return None, False
    dia = dia_corto(hasta, hoy)
    texto = (f"Terminó el {dia}" if faltan < 0 else "Termina hoy" if faltan == 0
             else "Termina mañana" if faltan == 1 else f"Hasta el {dia}")
    return texto, 0 <= faltan <= 3


def vigencia_dicha(t: dict, hoy: str | None = None) -> str:
    """«15/12 – 29/12»; si una de las dos es de otro año, las dos con el año: «07/12/2026 – 06/01/2027» (un
    catálogo del 01/06/2026 al 01/06/2027 no puede decir «01/06 – 01/06»)."""
    if t.get("desde") and t.get("hasta"):
        anio = _de_otro_anio(t["desde"], hoy) or _de_otro_anio(t["hasta"], hoy)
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


def dia_dicho(fecha: str) -> str:
    """«2026-12-16» → «miércoles 16/12»."""
    d = dt.date.fromisoformat(fecha[:10])
    return f"{DIAS_SEMANA[d.weekday()]} {d:%d/%m}"


def cadenas_dichas(cadenas: list[str]) -> str:
    """«Disco», «Disco y Devoto», «Disco, Devoto y Géant»."""
    return cadenas[0] if len(cadenas) == 1 else ", ".join(cadenas[:-1]) + " y " + cadenas[-1]


def quien_dicho(cadenas: list[str]) -> str:
    """En las listas: «Las tres», «Disco y Devoto», «Géant»."""
    return "Las tres" if len(cadenas) >= 3 else cadenas_dichas(list(cadenas))


def es_lunes(fecha: str) -> bool:
    return dt.date.fromisoformat(fecha).weekday() == 0


def cadena_gdu(nombre) -> str | None:
    """«Disco», «Devoto» o «Géant» (también «Geant»); None si es otra cadena."""
    clave = re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(nombre or "")).encode("ascii", "ignore")
                   .decode().lower())
    return {"disco": "Disco", "devoto": "Devoto", "geant": "Géant"}.get(clave)


# --------------------------------------------------------------------------- la misma campaña
# Cada cadena de GDU sube su propio recorte del banner (1920x400 en una, 315x385 en otra) y la misma
# promo puede estar en un banner y en unas bases: es UNA campaña. Se juntan con criterio, nunca cosas
# distintas: «mujer» y «hombre» que llevan a «Novedades Verano», o el envío gratis con Mastercard y el
# de Santander, quedan separadas.

SITIOS_GDU = {"disco.com.uy", "devoto.com.uy", "geant.com.uy"}
COLECCION = re.compile(r"GR_COL_\d+", re.I)
RUTAS_GENERALES = {"", "/", "/index.html", "/sucursales", "/bases-de-promociones", "/promociones", "/ofertas",
                   "/landing", "/productos"}
# Nombres que no dicen qué campaña es: dos banners que se llaman así no son por eso la misma.
GENERICOS = {"banner", "banners", "anuncio", "generico", "catalogo", "catalogos", "promo", "promos", "promocion",
             "promociones", "oferta", "ofertas", "descuento", "descuentos", "proveedor", "proovedor", "novedades",
             "landing", "home", "slider", "lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo",
             "semana", "mes", "dia", "dias", "hoy", "nuevo", "nueva", "especial", "especiales"}
VACIAS = {"de", "del", "la", "las", "el", "los", "y", "en", "con", "a", "al", "por", "para", "un", "una", "e", "o",
          "tu", "tus", "su", "sus", "que", "lleva"}


def _norm(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9%$]+", " ", t).strip()


def _palabras(texto) -> set[str]:
    return {p for p in _norm(texto).split() if p not in VACIAS and (len(p) >= 3 or any(ch.isdigit() for ch in p))}


def nombre_de(promo: str) -> str:
    """El nombre de la campaña en una fila: el título sin «[Banner]», sin «(lleva a: …)» ni lo que la
    imagen dice."""
    texto = ETIQUETA.sub("", " ".join(str(promo or "").split()))
    texto = re.split(r"\s*\(lleva a:|\s+—\s+la imagen dice", texto)[0]
    if len(texto) > LARGO_TITULO and 12 <= texto.find(":") <= 90:
        texto = texto[:texto.find(":")]
    return texto.strip()


def es_banner(f: dict) -> bool:
    return bool(HUELLA.match(f.get("imagen_hash") or "")) or (f.get("origen") or "").startswith(("Banner", "Cinta"))


def _palabras_del_nombre(f: dict) -> set[str]:
    return _palabras(nombre_de(f.get("promo"))) - GENERICOS


def _dice_cual(palabras: set[str]) -> bool:
    """Si esas palabras del nombre alcanzan para reconocer la campaña: dos o más, o una de cinco letras o
    más («Mastercard» sí; «Visa», «OCA» o «Día» solas, no: las nombran promos distintas)."""
    return bool(palabras) and (len(palabras) > 1 or len(next(iter(palabras))) >= 5)


def _lleva_a(f: dict) -> str:
    """El nombre de a dónde lleva («Mercado de Carnes»), si no es una ruta."""
    m = LLEVA_A.search(str(f.get("promo") or ""))
    if not m or re.match(r"(/|https?://|www\.)", m.group(1).strip()):
        return ""
    return _norm(m.group(1))


def destinos_de(f: dict) -> set[str]:
    """A dónde lleva la campaña, para reconocerla en otra cadena: la colección de productos de GDU
    (GR_COL_…), el catálogo (el hash de flipsnack) o la ruta en el sitio de la cadena (sin la portada ni
    las páginas generales). Las páginas de los bancos no: una misma página tiene varias promos."""
    out = set()
    urls = [f.get("link")] + list(f.get("productos_de") or [])
    if (f.get("origen") or "").startswith("Catálogo"):
        urls.append(f.get("fuente"))
    for url in urls:
        url = str(url or "")
        if (m := COLECCION.search(url)):
            out.add(m.group(0).upper())
            continue
        p = urllib.parse.urlsplit(url)
        host = (p.hostname or "").removeprefix("www.")
        if host.endswith("flipsnack.com"):
            if (h := urllib.parse.parse_qs(p.query).get("hash")):
                out.add("catálogo:" + h[0])
        elif host in SITIOS_GDU:
            ruta = p.path.rstrip("/").lower()
            if ruta not in RUTAS_GENERALES:
                out.add("ruta:" + ruta)
    return out


def _productos_de(f: dict) -> set[str]:
    return {_norm(p.get("nombre")) for p in f.get("productos") or [] if isinstance(p, dict) and p.get("nombre")}


class _Grupos:
    """Los grupos (union-find), cada uno con sus fechas: dos grupos con fechas distintas no se juntan
    (salvo por la misma imagen: es el mismo banner)."""

    def __init__(self, filas: list[dict]):
        self.padre = list(range(len(filas)))
        self.desde = [{f["desde"]} if f.get("desde") else set() for f in filas]
        self.hasta = [{f["hasta"]} if f.get("hasta") else set() for f in filas]

    def raiz(self, i: int) -> int:
        while self.padre[i] != i:
            self.padre[i] = self.padre[self.padre[i]]
            i = self.padre[i]
        return i

    def compatibles(self, i: int, j: int) -> bool:
        a, b = self.raiz(i), self.raiz(j)
        return all(not x or not y or bool(x & y) for x, y in ((self.desde[a], self.desde[b]),
                                                               (self.hasta[a], self.hasta[b])))

    def unir(self, i: int, j: int, siempre: bool = False) -> bool:
        a, b = self.raiz(i), self.raiz(j)
        if a == b:
            return True
        if not siempre and not self.compatibles(a, b):
            return False
        self.padre[b] = a
        self.desde[a] |= self.desde[b]
        self.hasta[a] |= self.hasta[b]
        return True


def _lectura(f: dict, lecturas: dict) -> str:
    """Lo que Valentina leyó en el banner de la fila (vacío si no lo leyó)."""
    return str((lecturas.get(f.get("imagen_hash") or "") or {}).get("promo") or "")


def es_catalogo(f: dict) -> bool:
    return not es_banner(f) and (f.get("origen") or "").startswith("Catálogo")


def _con_catalogo(f: dict) -> bool:
    """Si la corrida ya le sumó su catálogo a la fila («Banner de portada + catálogo»)."""
    return "catálogo" in (f.get("origen") or "").lower()


def nombre_del_catalogo(f: dict) -> str:
    """«Compartí el sabor de las fiestas» de «Catálogo «Compartí el sabor de las fiestas»»."""
    promo = str(f.get("promo") or "")
    if (m := re.search(r"«([^»]+)»", promo)):
        return " ".join(m.group(1).split())
    return re.sub(r"^Cat[aá]logo\s*", "", titulo_de(promo)[0]).strip()


def clave_de_tapa(f: dict) -> str:
    """La tapa de un catálogo: la imagen que trae la fila (en el CDN de GDU), que no tiene huella porque no
    es un banner de la portada y la plataforma no la guarda. Una clave por su URL, para bajarla y ponerla en
    la lámina («Catálogo de Fidelidad» y «Puntaje Extra» salían con el recuadro vacío). "" si no tiene."""
    if not es_catalogo(f) or HUELLA.match(f.get("imagen_hash") or ""):
        return ""
    url = str(f.get("imagen") or "")
    partes = urllib.parse.urlsplit(url)
    if partes.scheme != "https" or partes.hostname not in HOSTS_DE_IMAGENES:
        return ""
    return "tapa-" + hashlib.sha1(url.encode("utf-8")).hexdigest()


def clave_de_imagen(f: dict) -> str:
    """La imagen de la fila: su huella (un banner) o la clave de la tapa (un catálogo). "" si no tiene."""
    h = f.get("imagen_hash") or ""
    return h if HUELLA.match(h) else clave_de_tapa(f)


def juntar(filas: list[dict], lecturas: dict | None = None) -> list[list[int]]:
    """Qué filas son la misma campaña: grupos de índices de `filas`, en el orden de la primera de cada uno.
    Se juntan (de más a menos seguro): la misma imagen; el mismo texto o la misma lectura de Valentina (si
    no llevan a lugares distintos, y nunca por un nombre que no dice nada: todos los banners de catálogo de
    GDU dicen «catalogo»); el mismo destino (la colección GR_COL, el catálogo, la ruta en el sitio); el mismo
    nombre de banner (y, si los dos dicen a dónde llevan, el mismo); productos en común (3 o más, la mitad
    de los de la más chica, y una palabra del nombre en común); un banner con las únicas bases o el único
    catálogo de su cadena que lo nombran (si el nombre dice cuál es); y el catálogo de una cadena con el
    único banner de esa cadena de las mismas fechas exactas, si lo dice el banner (lo que leyó Valentina) o
    si en las otras cadenas la corrida ya le sumó su catálogo (esto último no prueba que sea ESE catálogo:
    la lámina lo nombra en «Dónde está»). Todo menos la misma imagen, solo si las fechas coinciden (o una
    no las tiene)."""
    lecturas = lecturas or {}
    n = len(filas)
    g = _Grupos(filas)

    def por_clave(claves_de, aceptar=None):
        por: dict = {}
        for i, f in enumerate(filas):
            for k in claves_de(f):
                por.setdefault(k, []).append(i)
        for idx in por.values():
            for a in range(len(idx)):
                for b in range(a + 1, len(idx)):
                    if aceptar is None or aceptar(filas[idx[a]], filas[idx[b]]):
                        g.unir(idx[a], idx[b])

    # 1. La misma imagen: el mismo banner, siempre.
    huellas: dict[str, int] = {}
    for i, f in enumerate(filas):
        h = f.get("imagen_hash") or ""
        if HUELLA.match(h):
            g.unir(huellas.setdefault(h, i), i, siempre=True)

    destinos_por_id = {id(f): destinos_de(f) for f in filas}

    def al_mismo_lugar(a, b) -> bool:
        """Dos que dicen lo mismo pero llevan a lugares distintos (dos catálogos) no son la misma."""
        da, db = destinos_por_id[id(a)], destinos_por_id[id(b)]
        return not da or not db or bool(da & db)

    def texto(f):
        if es_banner(f) and not _palabras_del_nombre(f):  # «[Banner] catalogo (lleva a: /index.html)»
            return set()
        t = _norm(ETIQUETA.sub("", str(f.get("promo") or "")))
        return {t} if len(t) >= 12 else set()

    def leida(f):
        t = _norm(_lectura(f, lecturas))
        return {t} if len(t) >= 8 and (_palabras(t) - GENERICOS) else set()

    def nombre(f):
        if not es_banner(f) or not _dice_cual(_palabras_del_nombre(f)):
            return set()
        return {_norm(nombre_de(f.get("promo")))}

    por_clave(texto, aceptar=al_mismo_lugar)          # 2.
    por_clave(leida, aceptar=al_mismo_lugar)          # 3.
    por_clave(lambda f: destinos_por_id[id(f)])       # 4.
    por_clave(nombre, aceptar=lambda a, b: not _lleva_a(a) or not _lleva_a(b) or _lleva_a(a) == _lleva_a(b))  # 5.
    # 6. Productos en común.
    prods = [_productos_de(f) for f in filas]
    pals = [_palabras_del_nombre(f) for f in filas]
    for i in range(n):
        for j in range(i + 1, n):
            a, b = prods[i], prods[j]
            comunes = len(a & b)
            if comunes >= 3 and comunes * 2 >= min(len(a), len(b)) and pals[i] & pals[j]:
                g.unir(i, j)
    # 7. Un banner y las bases (o el catálogo) de la misma promo: las únicas que lo nombran en su título, que
    #    sean de la cadena del banner (o estén con las de esa cadena: las mismas bases en las tres) y con un
    #    nombre que diga cuál es. Un «[Banner] Mastercard» de Disco no va con unas bases solo de Géant, ni un
    #    «[Banner] Visa» con «Envío gratis con Santander HiperMás Visa»: «Visa» sola la nombran promos distintas.
    titulos = [_palabras(titulo_de(f.get("promo") or "")[0]) for f in filas]
    for i, f in enumerate(filas):
        if not es_banner(f) or not _dice_cual(pals[i]):
            continue
        candidatos = {g.raiz(j) for j, b in enumerate(filas) if not es_banner(b) and pals[i] <= titulos[j]}
        candidatos = {r for r in candidatos
                      if any(filas[k].get("cadena") == f.get("cadena") for k in range(n) if g.raiz(k) == r)}
        if len(candidatos) == 1:
            g.unir(i, candidatos.pop())
    # 8. El catálogo de una cadena y el banner de la misma campaña en esa cadena, cuando el nombre no los
    #    junta («Comidas de fin de año» y el catálogo «Compartí el sabor de las fiestas» en Géant, del 11/12 al
    #    31/12): el único grupo con un banner de esa cadena y las mismas fechas exactas, si el banner lo dice
    #    (lo que leyó Valentina) o si las otras cadenas ya traen su catálogo (en Disco y Devoto, la corrida le
    #    sumó el suyo). Dos grupos con esas fechas (Super Look y Super Sale, del 07/12 al 20/12): no se sabe.
    elegidos: dict[int, list[int]] = {}
    for k, cat in enumerate(filas):
        if not (es_catalogo(cat) and cat.get("desde") and cat.get("hasta")):
            continue
        rk = g.raiz(k)
        if any(es_banner(filas[j]) for j in range(n) if g.raiz(j) == rk):
            continue  # ya está con su banner
        cadena = cat.get("cadena")
        fechas = ({cat["desde"]}, {cat["hasta"]})
        grupos_con_banner = {g.raiz(j) for j, b in enumerate(filas) if es_banner(b) and b.get("cadena") == cadena}
        candidatos = [r for r in grupos_con_banner - {rk} if (g.desde[r], g.hasta[r]) == fechas]
        if len(candidatos) != 1:
            continue
        r = candidatos[0]
        miembros = [filas[j] for j in range(n) if g.raiz(j) == r]
        de_la_cadena = [f for f in miembros if f.get("cadena") == cadena]
        if any(es_catalogo(f) or _con_catalogo(f) for f in de_la_cadena):
            continue  # esa cadena ya tiene su catálogo en la campaña
        nombre_cat = _palabras(re.sub(r"^Cat[aá]logo\s*", "", titulo_de(cat.get("promo") or "")[0])) - GENERICOS
        lo_dice = bool(nombre_cat) and any(nombre_cat <= _palabras(_lectura(f, lecturas)) for f in de_la_cadena)
        las_otras = any(_con_catalogo(f) for f in miembros if f.get("cadena") != cadena)
        if lo_dice or las_otras:
            elegidos.setdefault(r, []).append(k)
    for r, ks in elegidos.items():
        por_cadena: dict[str, list[int]] = {}
        for k in ks:
            por_cadena.setdefault(filas[k].get("cadena"), []).append(k)
        for de_la_cadena in por_cadena.values():
            if len(de_la_cadena) == 1:  # dos catálogos de la misma cadena para el mismo banner: no se sabe
                g.unir(r, de_la_cadena[0])
    grupos: dict[int, list[int]] = {}
    for i in range(n):
        grupos.setdefault(g.raiz(i), []).append(i)
    return list(grupos.values())


# --------------------------------------------------------------------------- la semana
# La reunión es de los lunes: lo que arrancó y lo que terminó es en la semana, contra la corrida de hace
# siete días (el lunes anterior) o la del día más cercano a esa fecha que haya en el historial.

def _fecha_de(d: dict) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(d.get("fecha") or "")[:10])
    except ValueError:
        return None


VENTANA = 3  # días alrededor de hace una semana en los que un día con las tres leídas gana al más cercano


def comparacion(datos: dict, historial: list[dict] | None) -> dict:
    """Contra qué corrida se compara: {como: «semana» | «dia» | None, ref (el día), fecha, objetivo (hace
    siete días), exacta (si es la de hace siete días), dias (los del historial después de ref, para saber
    cuándo apareció o se fue cada una), sin_comparar (las cadenas de GDU que no se leyeron ese día: lo suyo
    no se compara), descartada (la de hace siete días está pero no leyó GDU)}. Del historial: hasta VENTANA
    días de hace una semana, el más cercano en el que se leyeron las tres y, si no hay, el más cercano en el
    que se leyó alguna (con el 14/12 sin Géant y el 07/12 completo, el 14/12: mejor Disco y Devoto contra
    hace una semana que las tres contra hace dos); más lejos, el más cercano. Un día que no leyó ninguna (las
    tres en error, o vacío o roto) no sirve. Sin historial, la corrida anterior del día (comparado_con)."""
    hoy = dt.date.fromisoformat(datos["fecha"])
    objetivo = hoy - dt.timedelta(days=7)
    por_fecha: dict[dt.date, dict] = {}
    for d in historial or []:
        if isinstance(d, dict) and (f := _fecha_de(d)) and f < hoy:
            por_fecha[f] = d
    leidas = {f: gdu_leidas(d) for f, d in por_fecha.items()}
    sirven = {f: d for f, d in por_fecha.items() if leidas[f]}
    completas = {f: d for f, d in sirven.items() if leidas[f] >= set(GDU)}
    base = {"hoy": hoy.isoformat(), "objetivo": objetivo.isoformat(), "exacta": False, "dias": [], "ref": None,
            "fecha": None, "sin_comparar": [], "descartada": objetivo in por_fecha and objetivo not in completas}
    if sirven:
        def preferencia(x):
            lejos = abs((x - objetivo).days)
            return (lejos > VENTANA, lejos if lejos > VENTANA else 0, x not in completas, lejos, x)
        f = min(sirven, key=preferencia)
        return {**base, "como": "semana", "ref": sirven[f], "fecha": f.isoformat(), "exacta": f == objetivo,
                "dias": [sirven[x] for x in sorted(sirven) if x > f],
                "sin_comparar": [c for c in GDU if c not in leidas[f]]}
    if datos.get("comparado_con"):
        sin = {cadena_gdu(c) for c in datos.get("sin_comparar") or [] if isinstance(c, str)}
        return {**base, "como": "dia", "fecha": str(datos["comparado_con"])[:10],
                "sin_comparar": [c for c in GDU if c in sin]}
    return {**base, "como": None}


def _leidas_bien(dia: dict) -> set[str] | None:
    """Las cadenas de GDU que se pudieron leer ese día (None: el día no lo dice, se toman todas)."""
    cadenas = dia.get("cadenas")
    if not cadenas or not isinstance(cadenas, dict):
        return None
    return {c for k, x in cadenas.items()
            if (c := cadena_gdu(k)) and (x if isinstance(x, dict) else {}).get("estado", "ok") == "ok"}


def gdu_leidas(dia: dict) -> set[str]:
    """Las cadenas de GDU que ese día se leyeron: las que dicen «ok» y trajeron filas (un día con las
    promos vacías o rotas no leyó ninguna)."""
    if not isinstance(dia.get("promos"), list):
        return set()
    con_filas = {f["cadena"] for f in filas_de_gdu(dia)}
    bien = _leidas_bien(dia)
    return con_filas if bien is None else con_filas & bien


def _marcas(f: dict) -> set[tuple[str, str]]:
    """Cómo se reconoce una fila otro día, EN SU CADENA: su clave, su imagen y, en un banner, su nombre (si
    la corrida cambió un detalle del texto, la clave cambia pero la campaña es la misma). Cada marca va con
    la cadena: que Géant ya tuviera el banner de Juguetes no hace vieja la campaña que llegó a Disco en la
    semana (GDU extiende una promo de una cadena a otra, y eso también arrancó)."""
    cadena = f.get("cadena")
    out = {(cadena, "c:" + str(f.get("clave") or ""))}
    if HUELLA.match(f.get("imagen_hash") or ""):
        out.add((cadena, "h:" + f["imagen_hash"]))
    if es_banner(f) and _dice_cual(_palabras_del_nombre(f)):
        out.add((cadena, "n:" + _norm(nombre_de(f.get("promo")))))
    return out


def _todas_las_marcas(filas: list[dict]) -> set[tuple[str, str]]:
    return set().union(*(_marcas(f) for f in filas)) if filas else set()


def estado_en_la_semana(comp: dict, datos: dict):
    """Una función fila → «nueva» (en su cadena no estaba en la corrida contra la que se compara), «estaba»
    o None (no se sabe: su cadena no se pudo leer ese día, o no hay contra qué comparar)."""
    sin = set(comp.get("sin_comparar") or [])
    if comp["como"] == "semana":
        vistas = _todas_las_marcas(filas_de_gdu(comp["ref"]))

        def estado(f):
            if f.get("cadena") in sin:
                return None
            return "estaba" if _marcas(f) & vistas else "nueva"
        return estado
    if comp["como"] == "dia":
        nuevas = set(datos.get("nuevas_hoy") or [])

        def estado(f):
            if f.get("cadena") in sin:  # (la corrida no las pone en nuevas_hoy: no se sabe)
                return None
            return "nueva" if f.get("clave") in nuevas else "estaba"
        return estado
    return lambda f: None


def _cuando(dias: list[dict], marcas: set[tuple[str, str]], ultima: bool) -> str | None:
    """El primer (o el último) día del historial en que se vio alguna de esas marcas (en su cadena)."""
    for d in (reversed(dias) if ultima else dias):
        if any(_marcas(f) & marcas for f in filas_de_gdu(d)):
            return str(d.get("fecha"))[:10]
    return None


def terminaron(comp: dict, datos: dict, filas_hoy: list[dict]) -> list[dict] | None:
    """Las campañas que estaban hace una semana en una cadena y hoy ya no están en esa cadena (solo de
    cadenas leídas los dos días), juntas como las de hoy, la más fuerte primero, con las cadenas donde
    terminaron y el último día que se vieron. None si no hay contra qué comparar."""
    if comp["como"] != "semana":
        return None
    ref = comp["ref"]
    hoy = _todas_las_marcas(filas_hoy)
    sin, bien_hoy = set(comp.get("sin_comparar") or []), _leidas_bien(datos)
    idas = [f for f in filas_de_gdu(ref) if not (_marcas(f) & hoy)
            and f["cadena"] not in sin and (bien_hoy is None or f["cadena"] in bien_hoy)]
    out = []
    for idx in juntar(idas):
        miembros = sorted((idas[i] for i in idx), key=lambda f: (-resumen_del_dia.fuerza(f)[0], GDU.index(f["cadena"]),
                                                                 f.get("orden", 999)))
        marcas = set().union(*(_marcas(f) for f in miembros))
        # El título, como el de su lámina cuando estaba: el de las bases si el banner solo dice «Mastercard».
        fuente = _de_donde_el_titulo([(f, f) for f in miembros])
        out.append({"titulo": titulo_de(fuente.get("promo") or "")[0],
                    "cadenas": sorted({f["cadena"] for f in miembros}, key=GDU.index),
                    "puntos": resumen_del_dia.fuerza(miembros[0])[0],
                    "ultima": _cuando(comp["dias"], marcas, ultima=True) or comp["fecha"]})
    return sorted(out, key=lambda x: (-x["puntos"], len(GDU) - len(x["cadenas"]), x["titulo"].lower()))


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


def _completar(t0: dict, otras: list[dict]) -> dict:
    """La tarjeta de la principal, con lo que le falta tomado de las otras de la misma campaña (las bases
    traen la vigencia, los días y el medio de pago que el banner no dice)."""
    t = dict(t0)
    t.setdefault("cadena_productos", t["cadena"])
    t.setdefault("cadena_link", t["cadena"])
    if not (t.get("desde") or t.get("hasta")):
        if (x := next((x for x in otras if x.get("desde") or x.get("hasta")), None)):
            t["desde"], t["hasta"], t["vigencia"] = x.get("desde"), x.get("hasta"), x.get("vigencia")
    for k in ("dias", "medio_condicion", "tipo"):
        if not str(t.get(k) or "").strip():
            t[k] = next((x[k] for x in otras if str(x.get(k) or "").strip()), "")
    if not t.get("productos") and (x := next((x for x in otras if x.get("productos")), None)):
        t["productos"], t["productos_total"], t["cadena_productos"] = x["productos"], x.get("productos_total"), x["cadena"]
    if not (t.get("secciones") or t.get("subsecciones")) and (x := next((x for x in otras if x.get("secciones")), None)):
        t["secciones"], t["subsecciones"], t["seccion_por"] = x["secciones"], x.get("subsecciones"), x.get("seccion_por")
    if not str(t.get("link") or "").startswith("https://"):
        if (x := next((x for x in otras if str(x.get("link") or "").startswith("https://")), None)):
            t["link"], t["cadena_link"] = x["link"], x["cadena"]
    return t


def _de_donde_el_titulo(miembros: list[tuple[dict, dict]]) -> dict:
    """La tarjeta de la que sale el título: la de la principal; si es un banner que solo dice un nombre
    («Mastercard», «catalogo») y en la campaña hay unas bases o un catálogo que lo dicen entero («Envío
    gratis con Mastercard», «Catálogo «Un mundo de regalos»»), esa; si el nombre no dice nada («Martes») y
    otra cadena le puso uno que sí («Mercado de carnes»), ese."""
    t0, f0 = miembros[0]
    if es_banner(f0) and not f0.get("leida_por_valentina"):
        pal = _palabras(nombre_de(t0.get("promo"))) - GENERICOS
        for t, f in miembros[1:]:
            if not es_banner(f) and (not pal or pal <= _palabras(titulo_de(t.get("promo") or "")[0])):
                return t
        if not pal:
            for t, _ in miembros[1:]:
                if _palabras(nombre_de(t.get("promo"))) - GENERICOS:
                    return t
    return t0


def estado_por_cadena(miembros: list[tuple[dict, dict]], estado) -> dict[str, str | None]:
    """Cadena → «nueva» (arrancó en la semana en esa cadena: ninguna de sus filas estaba), «estaba» o None
    (esa cadena no se pudo comparar)."""
    por: dict[str, list] = {}
    for t, f in miembros:
        por.setdefault(t["cadena"], []).append(estado(f))
    out = {}
    for c, es in por.items():
        out[c] = None if None in es else "estaba" if "estaba" in es else "nueva"
    return out


def insignia_nueva(c: dict) -> str:
    """«Nueva» si arrancó en la semana en todas sus cadenas; «Nueva en Disco y Devoto» si arrancó solo en
    esas (en las otras ya estaba o no se pudo comparar); "" si no."""
    if not c.get("nueva_en"):
        return ""
    return "Nueva" if c.get("nueva") else f"Nueva en {cadenas_dichas(c['nueva_en'])}"


def agrupar(tarjetas: list[dict], filas: list[dict], lecturas: dict | None = None, estado=None,
            comp: dict | None = None) -> list[dict]:
    """Una campaña por lámina (juntar). La principal es la más fuerte (a igualdad, la primera cadena): de
    ahí salen los datos, los productos y el link, completados con los de las otras; «dónde está» dice el
    lugar en cada cadena (y el catálogo que se le sumó, si su nombre no es el de la campaña). Arrancó en la
    semana en las cadenas donde todas sus filas son nuevas (nueva_en); es «nueva» si arrancó en todas."""
    estado = estado or (lambda f: None)
    por_clave = {f["clave"]: f for f in filas}
    pares = [(t, por_clave.get(t["clave"]) or {"clave": t["clave"], "cadena": t["cadena"]}) for t in tarjetas]
    out = []
    for idx in juntar([f for _, f in pares], lecturas):
        miembros = sorted((pares[i] for i in idx), key=lambda tf: (-tf[0]["fuerza"]["puntos"], GDU.index(tf[0]["cadena"]),
                                                                   tf[1].get("orden", 999)))
        t0, _ = miembros[0]
        tarjeta = _completar(t0, [t for t, _ in miembros[1:]])
        fuente = _de_donde_el_titulo(miembros)
        titulo, etiqueta, detalle = _titulo_y_detalle(fuente.get("promo") or "")
        # Sin cortar por largo: la lámina corta donde deja de entrar y el detalle sigue desde ahí.
        entero, _, detalle_dos_puntos = _titulo_y_detalle(fuente.get("promo") or "", cortar=False)
        cadenas = sorted({t["cadena"] for t, _ in miembros}, key=GDU.index)
        donde: dict[str, list[str]] = {}
        origen: dict[str, str] = {}
        for t, f in sorted(miembros, key=lambda tf: (GDU.index(tf[0]["cadena"]), tf[1].get("orden", 999))):
            for p in (t.get("posicion") or "").split(";"):
                if (p := p.strip()) and p not in donde.setdefault(t["cadena"], []):
                    donde[t["cadena"]].append(p)
            o = (f.get("origen") or "").split(" + ")[0].split(" (")[0]
            if o and t["cadena"] not in origen:
                origen[t["cadena"]] = o
        por_cadena = estado_por_cadena(miembros, estado)
        nueva_en = [c for c in cadenas if por_cadena.get(c) == "nueva"]
        nueva = bool(nueva_en) and len(nueva_en) == len(cadenas)
        huellas = list(dict.fromkeys(f["imagen_hash"] for _, f in miembros if HUELLA.match(f.get("imagen_hash") or "")))
        tapas = list(dict.fromkeys(k for _, f in miembros if (k := clave_de_tapa(f))))
        desde = None
        if nueva_en and comp and comp.get("como") == "semana":
            marcas = _todas_las_marcas([f for t, f in miembros if t["cadena"] in nueva_en])
            desde = _cuando(comp["dias"], marcas, ultima=False) or comp["hoy"]
        # El catálogo que se sumó a la campaña y no le da el nombre («Comidas de fin de año» con el catálogo
        # «Compartí el sabor de las fiestas» en Géant): que se vea en «Dónde está» (si se juntó mal, se nota).
        en_el_titulo = _palabras(entero)
        catalogos: dict[str, list[str]] = {}
        for t, f in miembros:
            nombre_cat = nombre_del_catalogo(f) if es_catalogo(f) else ""
            if nombre_cat and not ((_palabras(nombre_cat) - GENERICOS) <= en_el_titulo):
                if nombre_cat not in catalogos.setdefault(t["cadena"], []):
                    catalogos[t["cadena"]].append(nombre_cat)
        out.append({
            "tarjeta": tarjeta, "fila": miembros[0][1], "cadenas": cadenas, "titulo": titulo, "etiqueta": etiqueta,
            "detalle": detalle, "titulo_entero": entero, "detalle_dos_puntos": detalle_dos_puntos,
            "promo_del_titulo": fuente.get("promo") or "", "nueva": nueva, "nueva_en": nueva_en,
            "estado_por_cadena": por_cadena, "desde_cuando": desde,
            "puntos": t0["fuerza"]["puntos"], "huellas": huellas, "huella": huellas[0] if huellas else "",
            "tapas": tapas, "orden": min(f.get("orden", 999) for _, f in miembros),
            "donde": {c: "; ".join(v) for c, v in donde.items() if v}, "origen": origen, "catalogos": catalogos,
            "filas": [f for _, f in miembros], "tarjetas": [t for t, _ in miembros],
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
        lista = sorted(grupos[clave], key=lambda c: (-c["puntos"], not c.get("nueva_en"), GDU.index(c["cadenas"][0]),
                                                     c["orden"], c["titulo"].lower()))
        cadenas = tuple(sorted({x for c in lista for x in c["cadenas"]}, key=GDU.index))
        if clave[0] == 0:
            nombre, sub, corto = cadenas_dichas(list(cadenas)), "La misma campaña en las tres cadenas", "En las tres"
        elif clave[0] == 1:
            nombre, sub, corto = "En dos cadenas", "La misma campaña en dos de las tres", "En dos cadenas"
        else:
            nombre, sub = cadenas[0], f"Solo en {cadenas[0]}"
            corto = sub
        out.append({"cadenas": cadenas, "nombre": nombre, "sub": sub, "corto": corto, "lista": lista,
                    "con_cadenas": clave[0] == 1})
    return out


def nota_de_la_comparacion(comp: dict) -> str:
    """Contra qué se compara, dicho para la lámina (y qué cadena no se pudo comparar)."""
    sin = list(comp.get("sin_comparar") or [])
    if comp["como"] == "semana":
        if comp["exacta"]:
            nota = f"«Nueva», lo que arrancó y lo que terminó: contra la corrida del {fecha_dicha(comp['fecha'])} (hace una semana)."
        elif comp.get("descartada"):
            nota = (f"La corrida de hace una semana ({fecha_dicha(comp['objetivo'])}) no leyó todo GDU: «Nueva», lo que "
                    f"arrancó y lo que terminó son contra la del {fecha_dicha(comp['fecha'])}, la más cercana en la que se leyó.")
        else:
            nota = (f"No está la corrida de hace una semana ({fecha_dicha(comp['objetivo'])}): «Nueva», lo que arrancó y "
                    f"lo que terminó son contra la del {fecha_dicha(comp['fecha'])}, la más cercana que hay.")
        if sin:
            nota += (f" Ese día {_no_se_pudo(sin)} leer {cadenas_dichas(sin)}: lo de "
                     + ("esa cadena" if len(sin) == 1 else "esas cadenas") + " no se compara.")
        return nota
    if comp["como"] == "dia":
        nota = (f"Sin el historial de la semana: «Nueva» y lo que arrancó son contra la corrida del "
                f"{fecha_dicha(comp['fecha'])}; no se sabe qué terminó.")
        if sin:
            nota += f" {cadenas_dichas(sin)} {_no_se_pudo(sin)} comparar con esa corrida."
        return nota
    return "Sin corridas anteriores para comparar: es la foto del día (no se sabe qué arrancó ni qué terminó)."


def _ni(cadenas) -> str:
    """«Disco, Devoto ni Géant», «Disco ni Devoto», «Disco»."""
    cadenas = list(cadenas)
    return cadenas[0] if len(cadenas) == 1 else ", ".join(cadenas[:-1]) + " ni " + cadenas[-1]


def _no_se_pudo(cadenas) -> str:
    """«no se pudo» (una cadena) o «no se pudieron» (dos o tres)."""
    return "no se pudo" if len(list(cadenas)) == 1 else "no se pudieron"


def en_que_lapso(comp: dict, corto: bool = False) -> str:
    """« en la semana» si se compara con la corrida de hace siete días; si no, desde cuándo de verdad
    (« desde el miércoles 16/12»; `corto`: « desde el 16/12»): con otra corrida, «en la semana» no sería
    cierto (con la de hace dos semanas, lo que arrancó es de dos semanas)."""
    if comp.get("como") == "semana" and comp.get("exacta"):
        return " en la semana"
    if not comp.get("fecha"):
        return ""
    return f" desde el {dia_corto(comp['fecha']) if corto else dia_dicho(comp['fecha'])}"


def sin_leer_hoy(datos: dict) -> list[str]:
    """Las cadenas de GDU que hoy no se pudieron leer (lo suyo sale de las otras fuentes: bancos, bases)."""
    estados = datos.get("cadenas") if isinstance(datos.get("cadenas"), dict) else {}
    out = []
    for c in GDU:
        e = next((v for k, v in estados.items() if cadena_gdu(k) == c), None)
        if isinstance(e, dict) and e.get("estado", "ok") != "ok":
            out.append(c)
    return out


def textos_de_la_semana(comp: dict, hoy_no: list[str] | tuple = ()) -> dict:
    """Lo que dicen las listas de «Arrancaron» y «Terminaron» cuando no hay ninguna o no se sabe, según con
    qué cadenas se pudo comparar: las que no se leyeron el día con el que se compara y las que no se
    pudieron leer hoy (`hoy_no`) no entran en «Nada nuevo» ni en «No se fue ninguna», y se dice por qué."""
    sin = [c for c in GDU if c in (comp.get("sin_comparar") or [])]
    hoy_no = [c for c in GDU if c in hoy_no and c not in sin]
    con = [c for c in GDU if c not in sin and c not in hoy_no]
    motivos = ([f"{cadenas_dichas(sin)} {_no_se_pudo(sin)} comparar"] if sin else []) + (
        [f"{cadenas_dichas(hoy_no)} {_no_se_pudo(hoy_no)} leer hoy"] if hoy_no else [])
    aparte = f" ({'; '.join(motivos)})" if motivos and con else ""
    if not con:
        if hoy_no:
            no_se = f"{'; '.join(motivos)[:1].upper()}{'; '.join(motivos)[1:]}: no se sabe qué"
        else:
            cuando = f"la corrida del {dia_dicho(comp['fecha'])}" if comp.get("fecha") else "la corrida anterior"
            no_se = f"GDU no se pudo comparar con {cuando}: no se sabe qué"
        return {"vacio_arranco": "", "vacio_termino": "", "sin_arranco": f"{no_se} arrancó.",
                "sin_termino": f"{no_se} terminó.", "nada": True}
    return {"vacio_arranco": f"Nada nuevo en {_ni(con)}{aparte}.", "vacio_termino": f"No se fue ninguna{aparte}.",
            "sin_arranco": "Sin una corrida anterior no se sabe qué arrancó.",
            "sin_termino": "Sin la corrida de la semana pasada no se sabe qué terminó.", "nada": False}


def resumen_de_gdu(datos: dict, campanas: list[dict], comp: dict | None = None, idas: list[dict] | None = None,
                   con_imagen: set[str] | None = None) -> dict:
    """Lo de las láminas de resumen: cuántas por cadena (cada campaña cuenta en cada cadena donde está; es
    nueva en las cadenas donde arrancó en la semana), qué arrancó (en qué cadenas) y qué terminó en la
    semana, las que se destacan (fuerza media o fuerte: el mismo criterio en la cifra de cada cadena y en la
    lista) y las que terminan en los próximos 7 días."""
    comp = comp or comparacion(datos, None)
    fecha = datos["fecha"]
    con_imagen = con_imagen if con_imagen is not None else {h for c in campanas for h in c["huellas"]}
    por_cadena = {c: {"campanas": 0, "nuevas": 0, "destacan": 0, "con_banner": 0} for c in GDU}
    for camp in campanas:
        for c in camp["cadenas"]:
            x = por_cadena[c]
            x["campanas"] += 1
            x["nuevas"] += int(c in camp.get("nueva_en", []))
            x["destacan"] += int(camp["puntos"] >= DESTACA)
            x["con_banner"] += int(any(h in con_imagen for h in camp["huellas"]))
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
    hoy_no = sin_leer_hoy(datos)
    semana = textos_de_la_semana(comp, hoy_no)
    se_compara = bool(comp["como"]) and not semana["nada"]
    sin_comparar = [c for c in GDU if c in (comp.get("sin_comparar") or [])] if se_compara else []
    return {
        "por_cadena": por_cadena,
        "en_las_tres": sum(1 for c in campanas if len(c["cadenas"]) == 3),
        "fecha": fecha, "comparacion": comp, "nota": nota_de_la_comparacion(comp), "semana": semana,
        "lapso": en_que_lapso(comp), "lapso_corto": en_que_lapso(comp, corto=True),
        "sin_comparar": sin_comparar,
        "sin_leer_hoy": [c for c in hoy_no if c not in sin_comparar] if se_compara else [],
        "arrancaron": (sorted((c for c in campanas if c.get("nueva_en")), key=lambda c: (-c["puntos"], c["orden"]))
                       if se_compara else None),
        "terminaron": idas if comp["como"] == "semana" and se_compara else None,
        "destacan": sorted((c for c in campanas if c["puntos"] >= DESTACA), key=lambda c: (-c["puntos"], c["orden"])),
        "terminan": [c for _, _, c in sorted(terminan, key=lambda x: (x[0], x[1]))],
        "no_leidas": no_leidas,
        "con_banner": sum(1 for c in campanas if any(h in con_imagen for h in c["huellas"])),
    }


# --------------------------------------------------------------------------- las imágenes

def buscar_banners(filas: list[dict], carpetas: list[Path]) -> dict[str, Path]:
    """La imagen de cada huella (o de cada tapa de catálogo, clave_de_tapa): la que bajó de la plataforma
    (<huella>.jpg en las carpetas) o, en lo completado desde la nube, su archivo (imagen_local)."""
    out: dict[str, Path] = {}
    for f in filas:
        h = clave_de_imagen(f)
        if not h or h in out:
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
    """Los banners que faltan (y las tapas de los catálogos, que la plataforma no guarda), desde la cadena
    (la URL de la imagen en la fila, solo de los hosts de GDU): con poco plazo, hasta `tope_s` en total y,
    después de `max_fallas` seguidas, no insiste."""
    out: dict[str, Path] = {}
    hasta, seguidas = reloj() + tope_s, 0
    for f in filas:
        h, url = clave_de_imagen(f), str(f.get("imagen") or "")
        if not h or h in ya or h in out:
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
# Para proyectar en la reunión: lo que se lee desde el fondo de la sala (Ivan, 17/12/2026). Si no entra
# todo, menos cosas por lámina (a lo sumo 4 productos), nunca letra más chica.

ANCHO, ALTO, M = 13.333, 7.5, 0.5
W_UTIL = ANCHO - 2 * M
Y0, Y_FIN = 0.95, 6.86        # donde empieza y termina el cuerpo de las láminas de campaña
ANCHA = 3.0                   # un banner así de ancho (o más) va arriba, a lo ancho (casi todos los de GDU)
MEDIANO = 1.3                 # uno así (528x220), con productos, va arriba a la izquierda y los productos abajo
IZQ_ANCHA, IZQ_MIN = 6.75, 4.6  # abajo del banner ancho: los datos, entre estos anchos (lo que necesiten)
PRODUCTOS_MAX = 6.6           # y los productos a la derecha, con el resto (hasta este ancho)
BANNER_MIN = 1.6              # el banner ancho nunca más bajo que esto (antes se saca el detalle)
TAM, TAM_ETIQUETA = 18, 14    # el dato y su nombre
TAM_TITULO = 28
# El precio de antes y el descuento también se comentan en la reunión: casi del tamaño del precio.
TAM_PRODUCTO, TAM_ANTES, TAM_DESCUENTO = 16, 15, 16
ENTRE_COLUMNAS = 0.5          # entre las dos columnas de productos de la grilla
# En las listas del resumen, el título en 18 y su dato («Hasta el 20/12», «Media · lunes con Santander») en
# 16: lo que se comenta en la reunión se lee desde el fondo de la sala.
TAM_LISTA, TAM_LISTA_2 = 18, 16
TAM_PASTILLA, TAM_BOTON = 15, 15
ETIQUETA_W = 1.75             # la columna de «Vigencia», «Dónde está»…
SEPARA = 0.1                  # entre dato y dato
MAX_PRODUCTOS = 4
ALTO_BOTON = 0.48
PASO_INDICE = 0.48
INDICE_Y0, INDICE_Y0_SIGUE, INDICE_FIN = 2.95, 1.7, 6.9


def lugares_del_indice(primera: bool) -> int:
    """Cuántas campañas entran en una lámina de índice (dos columnas)."""
    return 2 * int(round((INDICE_FIN - (INDICE_Y0 if primera else INDICE_Y0_SIGUE)) / PASO_INDICE, 6))


SIN_INDICE = 2  # una parte de una o dos campañas va directo a sus láminas (un índice así es un salto vacío)


def paginas_del_indice(n: int) -> int:
    if n <= SIN_INDICE:
        return 0
    primera = lugares_del_indice(True)
    return 1 if n <= primera else 1 + math.ceil((n - primera) / lugares_del_indice(False))


# --------------------------------------------------------------------------- las listas del resumen
# Cada renglón: «Las tres · Juguetes y regalos», con el dato al lado (desde o hasta cuándo) o abajo (la
# fuerza, hasta cuándo va). El título en un renglón; en dos si se cortaba y entra toda la lista igual (así
# no queda «Lunes de diciembre: 15%…» cuando hay lugar para leerlo entero).

ALTO_MAS = alto_linea(TAM_LISTA_2) + 0.05  # el renglón de «y N más»
CABEZA_DE_LISTA = 0.62  # la raya, el título de la lista y el aire hasta el primer renglón
EXPLICA_DESTACA = ("Se destacan las de fuerza media o fuerte en Mi competencia: lugar 1 o 2 del carrusel, un día fijo "
                   "con un banco o un descuento grande.")


def renglones_de_la_lista(lista: list[dict], w: float, que: str, fecha: str) -> list[dict]:
    """Los renglones de una lista del resumen, medidos: {item, cabeza, uno (título en un renglón), dos (en
    dos, si en uno se corta; None si no), dato, rojo, nota (para las notas de la lámina), alto1, alto2}.
    `que`: «nueva» (dice en qué cadenas arrancó), «termino», «fuerza» o «hasta» (estas dos con el dato abajo)."""
    abajo = que in ("fuerza", "hasta")
    alto1 = alto_linea(TAM_LISTA) + (alto_linea(TAM_LISTA_2) + 0.16 if abajo else 0.1)  # (entre renglón y renglón)
    out = []
    for item in lista:
        cadenas = (item.get("nueva_en") or item["cadenas"]) if que == "nueva" else item["cadenas"]
        quien = quien_dicho(cadenas)
        cabeza = f"{quien} · "
        aparte = []
        if que == "nueva":
            d = item.get("desde_cuando")
            extra = ("  desde hoy" if d == fecha else f"  desde el {dia_dicho(d)}") if d else ""
            ya = [c for c, e in (item.get("estado_por_cadena") or {}).items() if e == "estaba"]
            if ya:  # en las notas: en cuál ya estaba («llegó a Disco y Devoto; en Géant ya estaba»)
                aparte.append(f"ya estaba en {cadenas_dichas(sorted(ya, key=GDU.index))}")
        elif que == "termino":
            extra = f"  hasta el {dia_dicho(item['ultima'])}" if item.get("ultima") else ""
        else:
            extra = ""
        dato, rojo = "", False
        if que == "fuerza":
            f = item["tarjeta"]["fuerza"]
            dato = NIVELES.get(f["nivel"], f["nivel"]) + (f" · {f['por_que']}" if f.get("por_que") else "")
        elif que == "hasta":
            dato, rojo = hasta_dicho(item["tarjeta"].get("hasta"), fecha, item["tarjeta"].get("desde"))
            dato = dato or ""
        entre = "; ".join(([extra.strip()] if extra else []) + aparte)
        nota = f"- {quien} · {item['titulo']}" + (f" ({entre})" if entre else "") + (f" — {dato}" if dato else "")
        disponible = w - ancho_in(cabeza, TAM_LISTA, True) - 0.02
        nombre = " ".join(titulo_corto(item["titulo"]).split())  # sin «(lleva a: …)»: en la lista alcanza
        w_extra = ancho_in(extra, TAM_LISTA_2) + 0.05 if extra else 0
        extra1 = extra if extra and entra(nombre, disponible - w_extra, TAM_LISTA) else ""  # solo si no corta
        uno, _ = recortar(nombre, disponible - (w_extra if extra1 else 0), TAM_LISTA, 1)
        dos = None
        if not entra(nombre, disponible, TAM_LISTA):
            palabras = nombre.split()
            primera = lineas(nombre, disponible, TAM_LISTA)[0]
            k = len(primera.split())
            if " ".join(palabras[:k]) == primera and k < len(palabras):  # (si partió una palabra, no)
                segunda, _ = recortar(" ".join(palabras[k:]), w, TAM_LISTA, 1)
                extra2 = extra if extra and (ancho_in(segunda, TAM_LISTA) + w_extra) <= w * HOLGURA else ""
                dos = {"titulo": f"{primera}\n{segunda}", "extra": extra2}
        out.append({"item": item, "cabeza": cabeza, "uno": {"titulo": uno, "extra": extra1}, "dos": dos,
                    "dato": dato, "rojo": rojo, "nota": nota, "alto1": alto1, "alto2": alto1 + alto_linea(TAM_LISTA)})
    return out


def elegir_renglones(renglones: list[dict], disponible: float) -> tuple[list[bool], int]:
    """(cuáles van con el título en dos renglones, cuántos entran). Si entran todos, se pasan a dos
    renglones los que se cortaban, en orden, mientras siga entrando todo; si no entran todos, ninguno en dos
    y los que entran (dejando lugar para «y N más»)."""
    total = sum(r["alto1"] for r in renglones)
    if total > disponible + 1e-9:
        y, n = 0.0, 0
        for k, r in enumerate(renglones):
            if y + r["alto1"] > disponible - (ALTO_MAS if len(renglones) - k > 1 else 0):
                break
            y, n = y + r["alto1"], n + 1
        return [False] * len(renglones), n
    dobles = []
    for r in renglones:
        mas = r["alto2"] - r["alto1"]
        dobles.append(bool(r["dos"]) and total + mas <= disponible + 1e-9)
        total += mas if dobles[-1] else 0
    return dobles, len(renglones)


def partes_de_la_tarjeta(r: dict, cadena: str) -> list[str]:
    """Lo que dice abajo del número la tarjeta de una cadena en el resumen: las nuevas (o por qué no se
    sabe) y cuántas se destacan."""
    x = r["por_cadena"][cadena]
    if r["arrancaron"] is None:
        partes = []
    elif cadena in r["sin_comparar"]:  # no se leyó el día con el que se compara: no se sabe qué es nuevo
        partes = ["no se pudo comparar"]
    elif cadena in r["sin_leer_hoy"]:  # hoy no se leyó: lo suyo sale de las otras fuentes
        partes = ["no se pudo leer hoy"]
    else:
        semana = r["lapso_corto"] if r["comparacion"]["como"] == "semana" else ""
        partes = [f"{x['nuevas']} nueva" + ("s" if x["nuevas"] != 1 else "") + semana]
    return partes + [f"{x['destacan']} se destaca" + ("n" if x["destacan"] != 1 else "")]


def geometria_del_resumen(r: dict, junto: bool) -> dict:
    """Dónde va cada cosa en la lámina del resumen: la nota de arriba (con lo que es «se destaca», si van
    juntas), las tarjetas de cada cadena (de un renglón o dos abajo del número) y las dos listas."""
    nota, nn = recortar(r["nota"] + (" " + EXPLICA_DESTACA if junto else ""), W_UTIL, 14, 2)
    y_cifras = 1.0 + alto_linea(14) * nn + 0.25
    renglones = max(len(partes_de_la_tarjeta(r, c)) for c in GDU)
    alto_tarjeta = 1.25 + renglones * alto_linea(15) + 0.12
    return {"nota": nota, "nn": nn, "y_cifras": y_cifras, "alto_tarjeta": alto_tarjeta,
            "y_listas": y_cifras + alto_tarjeta + 0.3, "fin": 6.85 - (0.45 if r["no_leidas"] else 0)}


def resumen_en_una_lamina(r: dict) -> bool:
    """Sin nada con qué comparar, «Arrancaron» y «Terminaron» solo dirían «no se sabe»: la lámina del
    resumen lleva entonces lo que más se destaca y lo que termina esta semana (una lámina menos), si entran
    enteras abajo de las tarjetas. Si no entran, van en su lámina, como siempre."""
    if r["arrancaron"] is not None or r["terminaron"] is not None:
        return False
    g = geometria_del_resumen(r, True)
    w = (W_UTIL - 0.5) / 2
    disponible = g["fin"] - (g["y_listas"] + CABEZA_DE_LISTA)
    for lista, que in ((r["destacan"], "fuerza"), (r["terminan"], "hasta")):
        if lista and elegir_renglones(renglones_de_la_lista(lista, w, que, r["fecha"]), disponible)[1] < len(lista):
            return False
    return True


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
            self.texto(s, M, 7.08, 8, 0.28, [[(f"Campañas de GDU · {fecha_dicha(self.fecha)}", 11, False, GRIS)]])
            self.texto(s, ANCHO - M - 2, 7.08, 2, 0.28, [[(f"{self.n} / {self.laminas}", 11, False, GRIS)]],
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
            c.click_action.hyperlink.address = url_para_link(link)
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
            if runs:  # (un párrafo vacío no tiene letra: queda con el interlineado del cuadro)
                p.line_spacing = Pt(max(r[1] for r in runs) * ALTO_DE_LINEA)
            p.space_before = p.space_after = Pt(0)
            for r in runs:
                texto, tam, negrita, color = r[:4]
                letra = r[4] if len(r) > 4 and r[4] else LETRA
                link = r[5] if len(r) > 5 else None
                tachado = r[6] if len(r) > 6 else False
                for k, pedazo in enumerate(limpio(texto).split("\n")):  # «\n»: salto de línea (los pone recortar)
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
                        run.hyperlink.address = url_para_link(link)
        return cuadro

    def pastilla(self, s, x, y, texto, fondo, color, tam=TAM_PASTILLA) -> float:
        """Una pastilla redondeada con un texto corto (la cadena, «Nueva»). Devuelve dónde termina."""
        w = ancho_in(texto, tam, True) + 0.36
        c = self.caja(s, x, y, w, tam / 72 * 2.1, fondo, redondeo=0.5)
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

    # ---- la tapa y el resumen

    def tapa(self, r: dict, total: int):
        s = self.lamina(pie=False)
        self.caja(s, 0, 0, ANCHO, ALTO, AZUL)
        self.caja(s, 0, ALTO - 0.16, ANCHO, 0.16, ROJO)
        self.texto(s, M + 0.1, 0.6, 8, 0.35, [[("Tienda Inglesa · Marketing", 16, True, AZUL_CLARO)]])
        titulo = f"Campañas de GDU · {fecha_dicha(self.fecha)}"
        tam = 44
        while tam > 28 and ancho_in(titulo, tam, True, ROUNDED) > (W_UTIL - 0.2) * HOLGURA:
            tam -= 2
        self.texto(s, M + 0.1, 2.3, W_UTIL - 0.2, 1.0, [[(titulo, tam, False, BLANCO, LETRA_TITULOS)]])
        self.caja(s, M + 0.1, 3.45, 1.5, 0.1, ROJO)
        linea = f"Disco, Devoto y Géant: {total} campañas, {r['con_banner']} con banner"
        if r["arrancaron"] is not None:
            nuevas = len(r["arrancaron"])
            if r["comparacion"]["como"] == "semana":
                linea += (f" · {nuevas} arrancaron" if nuevas != 1 else " · 1 arrancó") + r["lapso"]
            else:
                linea += (f" · {nuevas} nueva" + ("s" if nuevas != 1 else "") +
                          f" desde el {dia_dicho(r['comparacion']['fecha'])}")
            sin = [f"{cadenas_dichas(r['sin_comparar'])}, que {_no_se_pudo(r['sin_comparar'])} comparar"
                   ] if r["sin_comparar"] else []
            if r["sin_leer_hoy"]:
                sin.append(f"{cadenas_dichas(r['sin_leer_hoy'])}, que {_no_se_pudo(r['sin_leer_hoy'])} leer hoy")
            if sin:
                linea += f" (sin contar {' ni '.join(sin)})"
        tam = 24
        while tam > 20 and not entra(linea, W_UTIL - 0.2, tam):
            tam -= 1
        texto, n = recortar(linea, W_UTIL - 0.2, tam, 2)
        self.texto(s, M + 0.1, 3.8, W_UTIL - 0.2, alto_linea(tam) * n + 0.05, [[(texto, tam, False, BLANCO)]])
        self.texto(s, M + 0.1, 3.95 + alto_linea(tam) * n, W_UTIL - 0.2, 0.9, [[(
            "Una lámina por campaña, con su banner y lo mismo que muestra Mi competencia. "
            "Son las mismas campañas del Excel del mail.", 18, False, AZUL_CLARO)]])
        self.texto(s, M + 0.1, 6.5, W_UTIL - 0.2, 0.35, [[(
            f"La armó Valentina (Escuadrón Lechuza) con la corrida de las 7:30 del "
            f"{dt.date.fromisoformat(self.fecha):%d/%m/%Y}.", 14, False, AZUL_CLARO)]])

    def _lista(self, s, x, y, w, fin, titulo, color, lista, que, vacio, sin_dato) -> list[str]:
        """Una lista del resumen: el título con cuántas son y una campaña por renglón («Las tres · Juguetes y
        regalos»; en «Arrancaron», las cadenas donde arrancó), con su dato abajo en las de dos renglones y el
        título en dos si se cortaba y entra todo (renglones_de_la_lista, elegir_renglones). Si no entran
        todas, «y N más» (la lista entera va en las notas de la lámina). Devuelve los renglones para las
        notas."""
        self.caja(s, x, y, w, 0.05, color)
        cuantas = f"  {len(lista)}" if lista else ""
        self.texto(s, x, y + 0.14, w, 0.4, [[(titulo, 20, True, color), (cuantas, 20, False, GRIS)]])
        y += CABEZA_DE_LISTA
        if lista is None:
            self.texto(s, x, y, w, 1.0, [[(recortar(sin_dato, w, 16, 3)[0], 16, False, GRIS)]])
            return [f"{titulo}: {sin_dato}"]
        if not lista:
            self.texto(s, x, y, w, 1.0, [[(recortar(vacio, w, 16, 3)[0], 16, False, GRIS)]])
            return [f"{titulo}: {vacio}"]
        renglones = renglones_de_la_lista(lista, w, que, self.fecha)
        dobles, entran = elegir_renglones(renglones, fin - y)
        for k, rr in enumerate(renglones[:entran]):
            v = rr["dos"] if dobles[k] else rr["uno"]
            runs = [(rr["cabeza"], TAM_LISTA, True, AZUL if color == TINTA else color), (v["titulo"], TAM_LISTA, False, TINTA)]
            if v["extra"]:
                runs.append((v["extra"], TAM_LISTA_2, False, GRIS))
            parrafos = [runs]
            if que in ("fuerza", "hasta") and rr["dato"]:
                parrafos.append([(recortar(rr["dato"], w, TAM_LISTA_2, 1)[0], TAM_LISTA_2, rr["rojo"],
                                  ROJO if rr["rojo"] else GRIS)])
            alto = rr["alto2"] if dobles[k] else rr["alto1"]
            cuadro = self.texto(s, x, y, w, alto - 0.06, parrafos)
            if "tarjeta" in rr["item"]:
                self.saltar(cuadro, rr["item"])
            y += alto
        if entran < len(renglones):
            self.texto(s, x, y, w, ALTO_MAS, [[(f"y {len(renglones) - entran} más (la lista entera, en las notas de "
                                                "esta lámina)", TAM_LISTA_2, False, GRIS)]])
        return [f"{titulo} ({len(lista)}):"] + [rr["nota"] for rr in renglones]

    def resumen(self, r: dict, junto: bool = False):
        """La lámina de la semana: cuántas por cadena y qué arrancó y qué terminó. `junto` (sin nada con qué
        comparar, resumen_en_una_lamina): la del día, con lo que más se destaca y lo que termina esta semana
        en lugar de «Arrancaron» y «Terminaron», que solo dirían «no se sabe»."""
        s = self.lamina()
        g = geometria_del_resumen(r, junto)
        titulo = "Resumen del día" if junto else "Resumen de la semana"
        self.texto(s, M, 0.3, W_UTIL, 0.62, [[(titulo, 32, False, AZUL, LETRA_TITULOS)]])
        self.texto(s, M, 0.95, W_UTIL, alto_linea(14) * g["nn"] + 0.05, [[(g["nota"], 14, False, GRIS)]])
        y_cifras, alto_tarjeta = g["y_cifras"], g["alto_tarjeta"]
        w = (W_UTIL - 3 * 0.25) / 4
        for i, c in enumerate(GDU + ("En las tres",)):
            x = M + i * (w + 0.25)
            if c in TONOS:
                fondo, tinta = TONOS[c]
                numero, partes = r["por_cadena"][c]["campanas"], partes_de_la_tarjeta(r, c)
            else:
                fondo, tinta = FONDO, AZUL
                numero = r["en_las_tres"]
                partes = ["en una lámina" if numero == 1 else "una lámina cada una"]
            que = "campaña" if numero == 1 else "campañas"
            self.caja(s, x, y_cifras, w, alto_tarjeta, fondo, redondeo=0.08)
            self.texto(s, x + 0.2, y_cifras + 0.12, w - 0.4, 0.34, [[(c, 18, True, tinta)]])
            self.texto(s, x + 0.2, y_cifras + 0.45, w - 0.4, 0.66, [[(str(numero), 40, False, tinta, LETRA_TITULOS),
                                                                    (f"  {que}", 16, False, tinta)]], ancla="abajo")
            parrafos = [[(recortar(p, w - 0.4, 15, 1)[0], 15, False, tinta)] for p in partes]
            self.texto(s, x + 0.2, y_cifras + 1.2, w - 0.4, alto_linea(15) * len(partes) + 0.04, parrafos)
        y, fin = g["y_listas"], g["fin"]
        w = (W_UTIL - 0.5) / 2
        notas = [r["nota"]]
        comp = r["comparacion"]
        if junto:
            notas.append(EXPLICA_DESTACA)
            notas += self._lista(s, M, y, w, fin, "Las que más se destacan", AZUL, r["destacan"], "fuerza",
                                 "Ninguna se destaca hoy.", "")
            notas += self._lista(s, M + w + 0.5, y, w, fin, "Terminan esta semana", TINTA, r["terminan"], "hasta",
                                 "Ninguna dice que termina en los próximos 7 días.", "")
        else:
            if comp["como"] == "dia":
                titulo, titulo_t = f"Nuevas desde el {dia_dicho(comp['fecha'])}", "Terminaron en la semana"
            elif comp["como"] == "semana":
                titulo, titulo_t = "Arrancaron" + r["lapso"], "Terminaron" + r["lapso"]
            else:
                titulo, titulo_t = "Arrancaron en la semana", "Terminaron en la semana"
            semana = r["semana"]
            notas += self._lista(s, M, y, w, fin, titulo, ROJO, r["arrancaron"], "nueva",
                                 semana["vacio_arranco"], semana["sin_arranco"])
            notas += self._lista(s, M + w + 0.5, y, w, fin, titulo_t, TINTA, r["terminaron"], "termino",
                                 semana["vacio_termino"], semana["sin_termino"])
        if r["no_leidas"]:
            texto, _ = recortar("No se pudo leer hoy: " + ", ".join(r["no_leidas"]) +
                                ". Lo de esa cadena sale de las otras fuentes (bancos, bases).", W_UTIL, 16, 1)
            self.texto(s, M, 6.5, W_UTIL, 0.32, [[(texto, 16, True, ROJO)]])
            notas.append(texto)
        s.notes_slide.notes_text_frame.text = limpio("\n".join(notas))

    def destacan(self, r: dict):
        """La lámina de lo que más se destaca y lo que termina en los próximos 7 días."""
        s = self.lamina()
        self.texto(s, M, 0.3, W_UTIL, 0.62, [[("Lo que más se destaca", 32, False, AZUL, LETRA_TITULOS)]])
        self.texto(s, M, 0.95, W_UTIL, 0.3, [[(EXPLICA_DESTACA, 14, False, GRIS)]])
        w = (W_UTIL - 0.5) / 2
        notas = self._lista(s, M, 1.55, w, 6.85, "Las que más se destacan", AZUL, r["destacan"], "fuerza",
                            "Ninguna se destaca hoy.", "")
        notas += self._lista(s, M + w + 0.5, 1.55, w, 6.85, "Terminan esta semana", TINTA, r["terminan"], "hasta",
                             "Ninguna dice que termina en los próximos 7 días.", "")
        s.notes_slide.notes_text_frame.text = limpio("\n".join(notas))

    # ---- el índice de cada parte

    def indice(self, parte: dict, pagina: int, paginas: int, desde: int, hasta: int):
        """La lámina que abre cada parte (y las que siguen, si no entra): las cadenas, cuántas son y el índice
        (tocando una, va a su lámina)."""
        s = self.lamina()
        nombre, sub, lista = parte["nombre"], parte["sub"], parte["lista"]
        x = M
        y_past = 0.55 if pagina == 0 else 0.4
        for c in parte["cadenas"]:
            x = self.pastilla(s, x, y_past, c, *TONOS[c]) + 0.1
        if pagina == 0:
            tam = 44
            while tam > 28 and ancho_in(nombre, tam, True, ROUNDED) > W_UTIL * HOLGURA:
                tam -= 2
            self.texto(s, M, 1.0, W_UTIL, 0.8, [[(nombre, tam, False, AZUL, LETRA_TITULOS)]])
            self.caja(s, M, 1.95, 1.5, 0.08, ROJO)
            n, nuevas = len(lista), sum(bool(insignia_nueva(c)) for c in lista)  # las que dicen «Nueva…» abajo
            destacan = sum(c["puntos"] >= DESTACA for c in lista)
            cifras = [f"{n} campaña" + ("s" if n != 1 else "")]
            if nuevas:
                cifras.append(f"{nuevas} nueva" + ("s" if nuevas != 1 else ""))
            if destacan:
                cifras.append(f"{destacan} se destaca" + ("n" if destacan != 1 else ""))
            runs = [(sub, 20, False, GRIS), ("   " + " · ".join(cifras), 20, True, TINTA)]
            if paginas > 1:  # que se sepa que el índice sigue
                runs.append((f"   (el índice sigue en la lámina {self.n + 1})", 16, False, GRIS))
            self.texto(s, M, 2.18, W_UTIL, 0.42, [runs])
            y0 = INDICE_Y0
        else:
            self.texto(s, M, 0.98, W_UTIL, 0.5, [[(f"{nombre} · sigue el índice ({pagina + 1} de {paginas})", 24, False,
                                                   AZUL, LETRA_TITULOS)]])
            y0 = INDICE_Y0_SIGUE
        filas = lugares_del_indice(pagina == 0) // 2
        w = (W_UTIL - 0.5) / 2
        tam = 16
        for i, c in enumerate(lista[desde:hasta]):
            x, y = M + (i // filas) * (w + 0.5), y0 + (i % filas) * PASO_INDICE
            self.caja(s, x, y + PASO_INDICE - 0.08, w, 0.008, "E2E8F0")
            self.rayitas(s, x, y + 0.04, c["tarjeta"]["fuerza"]["nivel"], escala=1.1)
            numero = str(self.numeros.get(id(c), ""))
            antes = [(f"{insignia_nueva(c)} · ", tam, True, ROJO)] if insignia_nueva(c) else []
            if parte["con_cadenas"]:  # en «En dos cadenas», de cuáles es cada una
                antes.append((f"{cadenas_dichas(c['cadenas'])} · ", tam, True, AZUL))
            ancho_t = w - 0.35 - 0.55 - sum(ancho_in(r[0], tam, True) for r in antes)
            titulo, _ = recortar(titulo_corto(c["titulo"]), ancho_t, tam, 1)  # el «lleva a», en su lámina
            self.saltar(self.texto(s, x + 0.35, y, w - 0.9, alto_linea(tam), [antes + [(titulo, tam, False, TINTA)]]), c)
            self.texto(s, x + w - 0.55, y + 0.02, 0.55, alto_linea(14), [[(numero, 14, False, GRIS)]], alinear="der")

    # ---- la lámina de cada campaña

    def campana(self, c: dict, parte: str = "", parte_corta: str = ""):
        """La lámina de una campaña. `parte`: «Solo en Devoto», cuando su parte no tiene índice (una o dos
        campañas): va en la cabecera, para que se sepa dónde está (`parte_corta`, «En las tres», si la larga
        no entra al lado de la insignia y el botón)."""
        s = self.lamina()
        t = c["tarjeta"]
        huella, img = self._imagen_de(c)
        # Arriba, a lo ancho: los banners muy anchos y, si no hay productos para poner abajo, los medianos
        # (528x220); al costado, los verticales, los cuadrados y los medianos con productos.
        hay_prods = any(p.get("nombre") for p in t.get("productos") or [])
        ancha = bool(img) and (img[1] / img[2] >= ANCHA or (img[1] / img[2] >= 1.8 and not hay_prods))
        grilla = None if ancha else self._plan_grilla(c, img)
        # La cabecera: las cadenas, «Nueva» y hasta cuándo va; en la del banner ancho (y en la grilla),
        # también el botón (a la derecha: abajo, el lugar es para los datos y los productos).
        x = M
        for cad in c["cadenas"]:
            x = self.pastilla(s, x, 0.28, cad, *TONOS[cad]) + 0.1
        if insignia_nueva(c):  # «Nueva», o «Nueva en Disco y Devoto» si en las otras ya estaba
            x = self.pastilla(s, x, 0.28, insignia_nueva(c), ROJO, BLANCO) + 0.1
        hasta, pronto = hasta_dicho(t.get("hasta"), self.fecha, t.get("desde"))
        w_hasta = ancho_in(hasta, 18, True) / HOLGURA + 0.1 if hasta else 0
        boton_arriba = (ancha or grilla is not None) and bool(self._url(c)[0])
        if boton_arriba:
            w_boton = self._ancho_boton(c)
            self._boton(s, c, ANCHO - M - w_boton, 0.26, w_boton)
            if hasta:
                self.texto(s, x + 0.15, 0.33, w_hasta, 0.34, [[(hasta, 18, True, ROJO if pronto else GRIS)]])
                x += 0.15 + w_hasta
            fin_etiqueta = ANCHO - M - w_boton - 0.2
        else:
            if hasta:
                self.texto(s, ANCHO - M - w_hasta, 0.33, w_hasta, 0.34,
                           [[(hasta, 18, True, ROJO if pronto else GRIS)]], alinear="der")
            fin_etiqueta = ANCHO - M - w_hasta - 0.2
        etiqueta = c["etiqueta"] if c["etiqueta"] and c["etiqueta"].strip().lower() != "banner" else ""  # «Banner» ya lo dice la imagen
        # La parte entera, la corta o ninguna (las pastillas ya dicen en cuántas cadenas está: cortada no sirve);
        # la etiqueta («Bases», «Catálogo»), cortada si hace falta.
        lugar = fin_etiqueta - x - 0.2
        opciones = [" · ".join(e for e in (p, etiqueta) if e) for p in dict.fromkeys((parte, parte_corta or parte, ""))]
        etiqueta = next((e for e in opciones if entra(e, lugar, 14)), opciones[-1])
        if etiqueta and lugar >= 0.8:  # (con «Nueva en Disco y Devoto» y el botón puede no quedar lugar)
            etiqueta, _ = recortar(etiqueta, lugar, 14, 1)
            self.texto(s, x + 0.1, 0.36, max(0.1, fin_etiqueta - x - 0.1), 0.3, [[(etiqueta, 14, False, GRIS)]])
        if ancha:
            self._ancha(s, c, huella, img)
        elif grilla is not None:
            self._grilla(s, c, huella, grilla)
        else:
            self._al_costado(s, c, huella, img)
        self._notas(s, c)

    def _imagen_de(self, c) -> tuple[str, tuple | None]:
        """El banner de la lámina: el de la principal; si no es de los anchos y otra cadena subió un recorte
        ancho de la misma campaña, ese (se ve más grande). Sin banner, la tapa del catálogo."""
        con = [(h, self.imagenes[h]) for h in c["huellas"] + c.get("tapas", []) if h in self.imagenes]
        if not con:
            return "", None
        anchos = [x for x in con if x[1][1] / x[1][2] >= ANCHA]
        if anchos and con[0][1][1] / con[0][1][2] < ANCHA:
            return max(anchos, key=lambda x: x[1][1] * x[1][2])
        return con[0]

    @staticmethod
    def _titulo_en(c, w, max_l) -> tuple[str, int, str]:
        """(título, renglones, detalle): el título que entra en `max_l` renglones de `w` y el detalle de la
        lámina, que sigue desde donde el título se cortó («…» y lo que no se vio, sin saltear nada) y suma lo
        de después de los dos puntos."""
        if "titulo_entero" not in c:
            titulo, n = recortar(c["titulo"], w, TAM_TITULO, max_l, negrita=True)
            return titulo, n, c.get("detalle") or ""
        titulo, n, resto = recortar_y_resto(c["titulo_entero"], w, TAM_TITULO, max_l, negrita=True)
        dos = c.get("detalle_dos_puntos") or ""
        detalle = ("…" + resto + (f": {dos}" if dos else "")) if resto else dos
        return titulo, n, detalle

    def _filas_de_datos(self, c, detalle: str | None = None) -> list[tuple]:
        """Lo de la tarjeta abierta de Mi competencia, en su orden: (nombre, valor, líneas). Los días, el
        medio de pago, el tipo y la sección, solo si hay (como en la plataforma); los días y el medio de pago
        juntos en «Cuándo» («Martes · con Santander»: un renglón menos para proyectar). «Dónde está» va con
        un renglón por cadena y «Qué tan fuerte» con la fuerza de la tarjeta ({nivel, puntos, por_que}).
        `detalle`: el de la lámina (_titulo_en)."""
        t = c["tarjeta"]
        detalle = c.get("detalle") if detalle is None else detalle
        out = [("Detalle", detalle, 2)] if detalle else []
        out.append(("Vigencia", vigencia_dicha(t, self.fecha) or "No indicada", 1))
        dias, medio = (t.get("dias") or "").strip(), (t.get("medio_condicion") or "").strip()
        if dias and medio:
            out.append(("Cuándo", f"{dias} · con {medio}", 2))
        elif dias:
            out.append(("Días", dias, 2))
        elif medio:
            out.append(("Con", medio, 2))
        if (t.get("tipo") or "").strip():
            out.append(("Tipo", t["tipo"], 2))
        out.append(("Dónde está", self._donde(c), 2))
        secciones = [seccion_dicha(x) for x in (t.get("subsecciones") or t.get("secciones") or [])]
        if secciones:
            # (la sección, por qué): el porqué solo si no agrega un renglón (lo arma _plan)
            out.append(("Sección", (", ".join(secciones), POR_QUE_SECCION.get(t.get("seccion_por") or "") or ""), 2))
        out.append(("Qué tan fuerte", t["fuerza"], 2))
        return out

    @staticmethod
    def _donde(c) -> list[str]:
        """Un renglón por cadena con su lugar; la que no está en la portada, de dónde sale. El catálogo que se
        le sumó en una cadena y no le da el nombre va en su propio renglón, con su nombre («Géant: catálogo
        «Compartí el sabor de las fiestas»»): si se juntó mal, se ve en la lámina (y no se corta con el lugar)."""
        def catalogos(cad):
            return [f"catálogo «{x}»" for x in (c.get("catalogos") or {}).get(cad, [])]

        if not c["donde"]:
            origen = next(iter(c["origen"].values()), "")
            cats = [x for cad in c["cadenas"] for x in catalogos(cad)]
            if cats:
                return [f"No está en la portada: {cadenas_dichas(cats)}"]
            return [f"No está en la portada: sale de {origen[:1].lower() + origen[1:]}" if origen
                    else "No está en la portada"]
        if len(c["cadenas"]) == 1:
            cats = catalogos(c["cadenas"][0])
            return [donde_dicho(c["donde"][c["cadenas"][0]])] + [x[:1].upper() + x[1:] for x in cats]
        out = []
        for cad in c["cadenas"]:
            cats = catalogos(cad)
            if c["donde"].get(cad):
                out.append(f"{cad}: {donde_dicho(c['donde'][cad], junto=True)}")
                out += [f"{cad}: {x}" for x in cats]
            else:
                origen = cadenas_dichas(cats) if cats else c["origen"].get(cad, "")
                out.append(f"{cad}: no está en la portada" + (f" ({origen[:1].lower() + origen[1:]})" if origen else ""))
        return out

    def _plan(self, filas, w, porque: bool = True) -> list[dict]:
        """Cómo quedan las filas de datos en `w` pulgadas: los renglones de cada una (`porque`: la sección
        con su porqué)."""
        plan = []
        vw = w - ETIQUETA_W
        for nombre, valor, max_l in filas:
            if isinstance(valor, tuple):  # la sección y su porqué («· según sus productos»), si hay lugar
                base, por = valor
                valor = f"{base} · {por}" if por and porque else base
            if isinstance(valor, dict):  # qué tan fuerte: las rayitas, la palabra y el porqué
                palabra = NIVELES.get(valor.get("nivel"), str(valor.get("nivel") or ""))
                resto = f" · {valor['por_que']}" if valor.get("por_que") else ""
                texto, n = recortar(palabra + resto, vw - 0.42, TAM, max_l)
                cuerpo = texto[len(palabra):] if texto.startswith(palabra) else texto
                plan.append({"nombre": nombre, "fuerza": valor, "palabra": palabra, "cuerpo": cuerpo, "n": n})
            else:
                partes, n = [], 0
                for cosa in (valor if isinstance(valor, list) else [valor]):
                    texto, k = recortar(cosa, vw, TAM, max_l)
                    partes.append(texto)
                    n += k
                plan.append({"nombre": nombre, "partes": partes, "n": n})
        return plan

    @staticmethod
    def _alto(plan) -> float:
        return sum(p["n"] * alto_linea(TAM) for p in plan) + SEPARA * max(0, len(plan) - 1)

    @staticmethod
    def _ancho_usado(plan) -> float:
        """Lo que ocupan a lo ancho las filas de datos ya partidas en renglones (con la columna del nombre):
        con ese ancho, cada renglón sigue entrando igual."""
        out = 0.0
        for p in plan:
            if "fuerza" in p:
                primera, *resto = p["cuerpo"].split("\n")
                anchos = [ancho_pt(p["palabra"], TAM, True) + ancho_pt(primera, TAM)] + [ancho_pt(x, TAM) for x in resto]
                out = max(out, ETIQUETA_W + 0.42 + max(anchos) / 72 / HOLGURA)
            else:
                anchos = [ancho_pt(x, TAM) for parte in p["partes"] for x in parte.split("\n")]
                out = max(out, ETIQUETA_W + max(anchos, default=0) / 72 / HOLGURA)
        return out

    def _plan_que_entra(self, filas, w, alto) -> list[dict]:
        """Las filas que entran en `alto`: primero el detalle en un renglón, la sección sin su porqué, después
        sin la sección y sin el tipo (lo menos importante para la reunión); la vigencia, dónde está y la
        fuerza quedan siempre."""
        plan = self._plan(filas, w)
        if self._alto(plan) > alto:
            filas = [(n, v, 1) if n == "Detalle" else (n, v, k) for n, v, k in filas]
            plan = self._plan(filas, w)
        if self._alto(plan) > alto:
            plan = self._plan(filas, w, porque=False)
        for sacar in ("Sección", "Tipo", "Detalle"):
            if self._alto(plan) <= alto:
                break
            plan = [p for p in plan if p["nombre"] != sacar]
        return plan

    def _dibujar(self, s, x, y, w, fin, plan) -> float:
        """Las filas de datos (nombre a la izquierda, valor a la derecha) desde `y`, sin pasar de `fin`."""
        lh = alto_linea(TAM)
        if not plan:
            return y
        for p in plan:
            if y + p["n"] * lh > fin + 0.01:
                break
            self.texto(s, x, y + 0.045, ETIQUETA_W, alto_linea(TAM_ETIQUETA), [[(p["nombre"], TAM_ETIQUETA, False, GRIS)]])
            if "fuerza" in p:
                nivel = p["fuerza"].get("nivel")
                self.rayitas(s, x + ETIQUETA_W, y + 0.06, nivel, escala=1.25)
                self.texto(s, x + ETIQUETA_W + 0.42, y, w - ETIQUETA_W - 0.42, p["n"] * lh + 0.02,
                           [[(p["palabra"], TAM, True, ROJO if nivel == "fuerte" else TINTA), (p["cuerpo"], TAM, False, GRIS)]])
            else:
                self.texto(s, x + ETIQUETA_W, y, w - ETIQUETA_W, p["n"] * lh + 0.02,
                           [[(texto, TAM, False, TINTA)] for texto in p["partes"]])
            y += p["n"] * lh + SEPARA
        return y - SEPARA

    def _plan_productos(self, c, w, alto, max_n: int = MAX_PRODUCTOS, columnas: int = 1) -> dict | None:
        """Los productos principales de la promo que entran en `alto` (a lo sumo 4, el nombre en hasta dos
        renglones; si no entra, se saca lo del medio y queda lo que lo distingue, al final), con su precio
        (y el de antes, tachado, con el descuento). `columnas`: 2 para ponerlos de a dos por renglón."""
        t = c["tarjeta"]
        prods = [p for p in t.get("productos") or [] if p.get("nombre")]
        if not prods:
            return None
        lh = alto_linea(TAM_PRODUCTO)
        wc = (w - ENTRE_COLUMNAS * (columnas - 1)) / columnas
        items = []
        for p in prods[:min(max_n, MAX_PRODUCTOS)]:
            precio = precio_dicho(p.get("moneda"), p.get("precio"))
            antes = precio_dicho(p.get("moneda"), p.get("precio_antes"))
            desc = descuento_dicho(p.get("precio"), p.get("precio_antes"))
            runs = [(precio, TAM_PRODUCTO, True, TINTA)] if precio else []
            pw = ancho_in(precio, TAM_PRODUCTO, True)
            if antes and desc:  # el de antes tachado (sin tachar los espacios de adelante) y el descuento
                runs += [("  ", TAM_ANTES, False, GRIS), (antes, TAM_ANTES, False, GRIS, None, None, True),
                         (f" {desc}", TAM_DESCUENTO, True, VERDE)]
                pw += ancho_in(f"  {antes}", TAM_ANTES) + ancho_in(f" {desc}", TAM_DESCUENTO, True)
            pw = pw / HOLGURA + 0.05 if runs else 0
            nombre, nl = recortar_al_medio(p["nombre"], wc - pw - 0.2, TAM_PRODUCTO, 2)
            items.append({"nombre": nombre, "n": nl, "runs": runs, "pw": pw})
        usado, filas = lh + 0.16, []
        for i in range(0, len(items), columnas):
            renglon = items[i:i + columnas]
            alto_r = max(x["n"] for x in renglon) * lh + 0.16
            if usado + alto_r > alto:
                break
            filas.extend(renglon)
            usado += alto_r
        if not filas:
            return None
        cabeza = "Productos" + (f" en {t['cadena_productos']}" if len(c["cadenas"]) > 1 else "")
        try:
            total = int(t.get("productos_total") or len(prods))
        except (TypeError, ValueError):
            total = len(prods)
        if total > len(filas):
            cabeza += f" ({len(filas)} de {total})"
        return {"cabeza": cabeza, "filas": filas, "alto": usado, "columnas": columnas, "wc": wc}

    def _alto_productos(self, c, w, n, columnas: int = 1) -> float:
        """Lo que ocupan la cabecera y los primeros `n` productos (con el nombre en sus renglones)."""
        plan = self._plan_productos(c, w, 99, max_n=n, columnas=columnas)
        return plan["alto"] if plan else 0

    def _productos(self, s, x, y, w, plan) -> float:
        lh = alto_linea(TAM_PRODUCTO)
        self.texto(s, x, y, w, lh, [[(plan["cabeza"], TAM_PRODUCTO, True, TINTA)]])
        y += lh + 0.16
        columnas, wc = plan.get("columnas", 1), plan.get("wc", w)
        filas = plan["filas"]
        for i in range(0, len(filas), columnas):
            renglon = filas[i:i + columnas]
            for k, f in enumerate(renglon):
                xc = x + k * (wc + ENTRE_COLUMNAS)
                self.caja(s, xc, y - 0.08, wc, 0.01, "E2E8F0")
                self.texto(s, xc, y, wc - f["pw"] - 0.12, f["n"] * lh, [[(f["nombre"], TAM_PRODUCTO, False, TINTA)]])
                if f["runs"]:
                    self.texto(s, xc + wc - f["pw"], y, f["pw"], lh, [f["runs"]], alinear="der")
            y += max(f["n"] for f in renglon) * lh + 0.16
        return y

    @staticmethod
    def _url(c) -> tuple[str, bool]:
        t = c["tarjeta"]
        link = t.get("link") if str(t.get("link") or "").startswith("https://") else ""
        fuente = t.get("fuente") if str(t.get("fuente") or "").startswith("https://") else ""
        return link or fuente, bool(link)

    def _texto_del_boton(self, c) -> tuple[str, str]:
        """(url, texto) del botón: «Ir a la promo en Disco ›» (a donde lleva el banner; el link entero va en
        las notas); si no lleva a ningún lado, «Ver la página» (donde se vio: la portada, las bases); un
        catálogo, «Ver el catálogo». Sin link, ("", "")."""
        url, es_link = self._url(c)
        if not url:
            return "", ""
        t = c["tarjeta"]
        host = (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.")
        cadena = t.get("cadena_link") if es_link else t["cadena"]
        del_sitio = host == {"Disco": "disco.com.uy", "Devoto": "devoto.com.uy", "Géant": "geant.com.uy"}.get(cadena)
        if host.endswith("flipsnack.com"):
            return url, "Ver el catálogo  ›"
        return url, ("Ir a la promo" if es_link else "Ver la página") + (f" en {cadena}" if del_sitio else "") + "  ›"

    def _ancho_boton(self, c) -> float:
        _, boton = self._texto_del_boton(c)
        return ancho_in(boton, TAM_BOTON, True) / HOLGURA + 0.5 if boton else 0

    def _boton(self, s, c, x, y, w) -> None:
        url, boton = self._texto_del_boton(c)
        b = self.caja(s, x, y, min(w, self._ancho_boton(c)), ALTO_BOTON, TINTA, redondeo=0.2, link=url)
        self.texto(s, 0, 0, 0, 0, [[(boton, TAM_BOTON, True, BLANCO)]], alinear="centro", ancla="medio", en=b)

    def _ancha(self, s, c, huella, img):
        """El banner arriba, a lo ancho y lo más grande que entra (el botón va en la cabecera); abajo el
        título, a todo el ancho el detalle y dónde está en cada cadena, y dos columnas: los demás datos a la
        izquierda y los productos a la derecha. Si no entra todo con el banner de su alto mínimo: el detalle
        en un renglón, después sin el detalle (queda en las notas), sin la sección y sin el tipo; nunca sin
        la vigencia, dónde está ni la fuerza."""
        pad = 0.1
        ratio = img[1] / img[2]
        titulo, nt, detalle = self._titulo_en(c, W_UTIL, 2)
        h_titulo = nt * alto_linea(TAM_TITULO)
        filas = self._filas_de_datos(c, detalle)
        donde = self._plan([f for f in filas if f[0] == "Dónde está"], W_UTIL)
        hay_prods = bool([p for p in c["tarjeta"].get("productos") or [] if p.get("nombre")])
        w_izq = IZQ_ANCHA if hay_prods else W_UTIL
        x_der = w_der = h_prods = 0
        base = Y_FIN - Y0 - 2 * pad - 0.2 - h_titulo - 0.15 - self._alto(donde) - SEPARA
        for n_det, porque, sin in ((2, True, ()), (1, True, ()), (0, True, ()), (0, False, ()), (0, False, ("Sección",)),
                                   (0, False, ("Sección", "Tipo"))):
            plan_det = self._plan([("Detalle", detalle, n_det)], W_UTIL) if n_det and detalle else []
            plan = self._plan([f for f in filas if f[0] not in ("Detalle", "Dónde está") + sin],
                              IZQ_ANCHA if hay_prods else W_UTIL, porque)
            if hay_prods:
                # Los datos de la izquierda ocupan lo que necesitan; el resto es para los productos (que el
                # nombre entero entre en dos renglones), sin pasar de PRODUCTOS_MAX.
                w_izq = min(IZQ_ANCHA, max(IZQ_MIN, self._ancho_usado(plan) + 0.1))
                x_der = max(M + w_izq + 0.45, ANCHO - M - PRODUCTOS_MAX)
                w_der = ANCHO - M - x_der
                h_prods = self._alto_productos(c, w_der, 2)  # que entren al menos dos
            fijo = base - (self._alto(plan_det) + SEPARA if plan_det else 0) - max(self._alto(plan), h_prods)
            if fijo >= BANNER_MIN:
                break
        bh = min((W_UTIL - 2 * pad) / ratio, 2.95, max(BANNER_MIN, fijo))
        bw = bh * ratio
        self.caja(s, M, Y0, W_UTIL, bh + 2 * pad, FONDO, redondeo=0.03)
        self.imagen(s, huella, M + (W_UTIL - bw) / 2, Y0 + pad, bw, bh)
        y = Y0 + bh + 2 * pad + 0.2
        self.texto(s, M, y, W_UTIL, h_titulo + 0.05, [[(titulo, TAM_TITULO, True, TINTA)]])
        y += h_titulo + 0.15
        if plan_det:
            y = self._dibujar(s, M, y, W_UTIL, Y_FIN, plan_det) + SEPARA
        y = self._dibujar(s, M, y, W_UTIL, Y_FIN, donde) + SEPARA
        self._dibujar(s, M, y, w_izq, Y_FIN, plan)
        if hay_prods and (pp := self._plan_productos(c, w_der, Y_FIN - y)):
            self._productos(s, x_der, y, w_der, pp)

    def _plan_grilla(self, c, img) -> dict | None:
        """Un banner mediano (528x220) con productos: arriba el banner a la izquierda y, a su derecha, el
        título y los datos; abajo, a todo el ancho, los productos de a dos por renglón (el botón va en la
        cabecera). Así no queda vacío abajo del banner. None si así no entran todos los datos o todos los
        productos que se pueden mostrar (entonces va al costado, como los demás)."""
        if not img or img[1] / img[2] < MEDIANO or img[1] / img[2] >= ANCHA:
            return None
        prods = [p for p in c["tarjeta"].get("productos") or [] if p.get("nombre")]
        if not prods:
            return None
        pad, w_izq = 0.15, 6.2
        dw = w_izq - 2 * pad
        dh = min(dw / (img[1] / img[2]), 3.0)
        abajo = Y0 + dh + 2 * pad
        x = M + w_izq + 0.45
        w = ANCHO - M - x
        quiero = min(len(prods), MAX_PRODUCTOS)
        minimo = self._alto_productos(c, W_UTIL, min(quiero, 2), columnas=2) + 0.3
        for max_t in (3, 2):
            titulo, nt, detalle = self._titulo_en(c, w, max_t)
            filas = self._filas_de_datos(c, detalle)
            y = Y0 + nt * alto_linea(TAM_TITULO) + 0.2
            plan = self._plan_que_entra(filas, w, Y_FIN - y - minimo)
            if {p["nombre"] for p in plan} == {f[0] for f in filas}:
                break
        else:
            return None
        y_prods = max(abajo, y + self._alto(plan)) + 0.3
        pp = self._plan_productos(c, W_UTIL, Y_FIN - y_prods, columnas=2)
        if not pp or len(pp["filas"]) < quiero:
            return None
        return {"dw": dw, "dh": dh, "pad": pad, "w_izq": w_izq, "x": x, "w": w, "titulo": titulo, "nt": nt,
                "y": y, "plan": plan, "y_prods": y_prods, "productos": pp}

    def _grilla(self, s, c, huella, g):
        self.caja(s, M, Y0, g["w_izq"], g["dh"] + 2 * g["pad"], FONDO, redondeo=0.03)
        self.imagen(s, huella, M + (g["w_izq"] - g["dw"]) / 2, Y0 + g["pad"], g["dw"], g["dh"])
        h_titulo = g["nt"] * alto_linea(TAM_TITULO)
        self.texto(s, g["x"], Y0 - 0.04, g["w"], h_titulo + 0.05, [[(g["titulo"], TAM_TITULO, True, TINTA)]])
        self._dibujar(s, g["x"], g["y"], g["w"], Y_FIN, g["plan"])
        self._productos(s, M, g["y_prods"], W_UTIL, g["productos"])

    def _al_costado(self, s, c, huella, img):
        """El banner (o la tarjeta «Sin imagen») a la izquierda, con el botón abajo, y a la derecha el título
        y los datos: como la tarjeta abierta de Mi competencia. Los productos, donde entran más: abajo del
        banner (uno mediano) o a la derecha, abajo de los datos."""
        pad = 0.15
        url, _ = self._url(c)
        h_boton = ALTO_BOTON + 0.2 if url else 0
        alto_izq = Y_FIN - Y0 - h_boton
        hay_prods = bool([p for p in c["tarjeta"].get("productos") or [] if p.get("nombre")])
        if img:
            ratio = img[1] / img[2]
            if ratio >= MEDIANO:  # mediano (528x220): a lo ancho de la columna (más ancho si no hay productos)
                w_izq = 6.2 if hay_prods else 7.0
                dw = w_izq - 2 * pad
                dh = min(dw / ratio, 4.4)
                dw = dh * ratio
            else:             # vertical o cuadrado: a lo alto
                dh = alto_izq - 2 * pad
                dw = min(dh * ratio, 6.2 - 2 * pad)
                dh = dw / ratio
                w_izq = max(3.6, dw + 2 * pad)
            self.caja(s, M, Y0, w_izq, dh + 2 * pad, FONDO, redondeo=0.03)
            self.imagen(s, huella, M + (w_izq - dw) / 2, Y0 + pad, dw, dh)
            abajo = Y0 + dh + 2 * pad
        else:
            w_izq = 5.9
            abajo = self._sin_imagen(s, c, M, Y0, w_izq, alto_izq)
        if url:
            self._boton(s, c, M, Y_FIN - ALTO_BOTON, w_izq)
        x = M + w_izq + 0.45
        w = ANCHO - M - x
        # El título en hasta cuatro renglones si igual entran todos los datos; si no, en tres. En cinco solo si
        # así entra entero (mejor que un detalle de dos palabras: «…y Nuevocentro»).
        entero = len(lineas(c.get("titulo_entero") or c["titulo"], w, TAM_TITULO, True)) <= 5
        for max_t in ((5,) if entero else ()) + (4, 3):
            titulo, nt, detalle = self._titulo_en(c, w, max_t)
            filas = self._filas_de_datos(c, detalle)
            h_titulo = nt * alto_linea(TAM_TITULO)
            y = Y0 + h_titulo + 0.2
            if self._alto(self._plan(filas, w)) <= Y_FIN - y:
                break
        self.texto(s, x, Y0 - 0.04, w, h_titulo + 0.05, [[(titulo, TAM_TITULO, True, TINTA)]])
        # Los productos donde entran más: abajo del banner (si la columna es ancha) o abajo de los datos.
        prods_izq = (self._plan_productos(c, w_izq, Y_FIN - h_boton - (abajo + 0.3))
                     if hay_prods and img and w_izq >= 5.5 else None)
        prods_der = None
        if hay_prods:
            plan = self._plan_que_entra(filas, w, Y_FIN - y - (self._alto_productos(c, w, 2) + 0.3))
            prods_der = self._plan_productos(c, w, Y_FIN - (y + self._alto(plan)) - 0.3)
        if prods_izq and (not prods_der or len(prods_izq["filas"]) >= len(prods_der["filas"])):
            self._productos(s, M, abajo + 0.3, w_izq, prods_izq)
            self._dibujar(s, x, y, w, Y_FIN, self._plan_que_entra(filas, w, Y_FIN - y))
        else:
            plan = self._plan_que_entra(filas, w, Y_FIN - y - (self._alto_productos(c, w, 2) + 0.3 if hay_prods else 0))
            y = self._dibujar(s, x, y, w, Y_FIN, plan)
            if hay_prods and (pp := self._plan_productos(c, w, Y_FIN - y - 0.3)):
                self._productos(s, x, y + 0.3, w, pp)

    def _sin_imagen(self, s, c, x, y, w, h) -> float:
        """La portada de una campaña sin banner, como la de Mi competencia pero grande: las cadenas, la
        cifra de la oferta (nunca un mínimo de compra), «Sin imagen» y de dónde salió."""
        fondo, tinta = TONOS[c["cadenas"][0]] if len(c["cadenas"]) == 1 else (FONDO, AZUL)
        self.caja(s, x, y, w, h, fondo, redondeo=0.04)
        t = c["tarjeta"]
        cifra = cifra_de(c.get("promo_del_titulo") or t.get("promo") or "", t.get("tipo") or "")
        w_pill = ancho_in("Sin imagen", 14, True) + 0.36
        self.pastilla(s, x + w - 0.35 - w_pill, y + 0.3, "Sin imagen", BLANCO, tinta, tam=14)
        quien = cadenas_dichas(c["cadenas"])
        if cifra:
            texto, _ = recortar(quien, w - w_pill - 0.9, 20, 1, negrita=True)
            self.texto(s, x + 0.4, y + 0.34, w - w_pill - 0.8, 0.4, [[(texto, 20, True, tinta)]])
        grande = cifra or quien
        tam = 120 if cifra else 60
        while tam > 24 and (ancho_in(grande, tam, True, ROUNDED) > (w - 0.8) * HOLGURA
                            or (len(lineas(grande, w - 0.8, tam, True, ROUNDED)) > 1 and cifra)):
            tam -= 4
        texto, n = recortar(grande, w - 0.8, tam, 2, negrita=True, factor=ROUNDED)
        alto_g = alto_linea(tam) * n
        self.texto(s, x + 0.4, y + (h - alto_g) / 2, w - 0.8, alto_g + 0.05,
                   [[(texto, tam, False, tinta, LETRA_TITULOS)]])
        origen = next(iter(c["origen"].values()), "")
        if origen:
            texto, _ = recortar(origen, w - 0.8, 18, 1)
            self.texto(s, x + 0.4, y + h - 0.65, w - 0.8, 0.35, [[(texto, 18, False, tinta)]])
        return y + h

    def _notas(self, s, c):
        """En las notas de la lámina, el texto entero de cada fila de la campaña y los links (lo que en la
        lámina se cortó)."""
        t = c["tarjeta"]
        renglones = []
        for tx, fx in zip(c["tarjetas"], c["filas"]):
            renglones.append(f"{tx.get('cadena')}: {tx.get('promo') or ''}" + (f" ({fx['posicion']})" if fx.get("posicion") else ""))
        for nombre, valor in (("Vigencia", t.get("vigencia")), ("Días", t.get("dias")),
                              ("Medio de pago o condición", t.get("medio_condicion")), ("Tipo", t.get("tipo")),
                              ("Origen del dato", c["fila"].get("origen")), ("Notas", c["fila"].get("nota")),
                              ("A dónde lleva", t.get("link")), ("Dónde se vio", t.get("fuente"))):
            if valor:
                renglones.append(f"{nombre}: {valor}")
        for fx in c["filas"]:
            if fx.get("imagen"):
                renglones.append(f"Imagen ({fx.get('cadena')}): {fx['imagen']}")
        s.notes_slide.notes_text_frame.text = limpio("\n".join(renglones))


# --------------------------------------------------------------------------- armar

def _numeros(partes, antes: int = 3) -> dict[int, int]:
    """En qué lámina queda cada campaña (`antes`: las de adelante, la tapa y el resumen, que son una o dos;
    cada parte abre con su índice, de una o más láminas)."""
    out, n = {}, antes
    for parte in partes:
        n += paginas_del_indice(len(parte["lista"]))
        for c in parte["lista"]:
            n += 1
            out[id(c)] = n
    return out


def _armar(datos: dict, campanas: list[dict], partes, comp: dict, idas, rutas: dict[str, Path], ruta: Path,
           ancho: int, calidad: int) -> tuple[int, int]:
    imagenes = {}
    for h, p in rutas.items():
        if (x := preparar_imagen(p, ancho, calidad)) is not None:
            imagenes[h] = x
    r = resumen_de_gdu(datos, campanas, comp, idas, con_imagen=set(imagenes))
    junto = resumen_en_una_lamina(r)  # sin nada con qué comparar, el resumen y lo que se destaca, juntos
    antes = 2 if junto else 3
    laminas = antes + sum(paginas_del_indice(len(p["lista"])) for p in partes) + len(campanas)
    mazo = _Mazo(datos["fecha"], laminas, imagenes, _numeros(partes, antes))
    mazo.tapa(r, len(campanas))
    mazo.resumen(r, junto)
    if not junto:
        mazo.destacan(r)
    for parte in partes:
        n = len(parte["lista"])
        paginas = paginas_del_indice(n)
        desde = 0
        for pagina in range(paginas):
            hasta = desde + lugares_del_indice(pagina == 0)
            mazo.indice(parte, pagina, paginas, desde, min(hasta, n))
            desde = hasta
        for c in parte["lista"]:
            # Sin índice, la cabecera dice de qué parte es.
            mazo.campana(c, parte="" if paginas else parte["sub"], parte_corta="" if paginas else parte["corto"])
    mazo.cerrar()
    tmp = ruta.with_name(f".{ruta.name}.armando")
    mazo.prs.save(tmp)
    os.replace(tmp, ruta)
    return laminas, r["con_banner"]


def presentacion_desde_datos(datos: dict, ruta: Path, *, banners: list[Path] = (), lecturas: dict | None = None,
                             secciones: dict | None = None, historial: list[dict] | None = None, bajar=None,
                             cache: Path | None = None, tope_mb: float = TOPE_MB) -> dict | None:
    """Arma la presentación de las campañas de GDU del día en `ruta`. None (y sin archivo) si hoy no hay
    ninguna de GDU. `bajar` (bajar_de_la_cadena) trae los banners que no están en `banners`. `historial`:
    los días anteriores (para la semana). Si el archivo pasa de `tope_mb`, se rehace con las imágenes más
    chicas; si igual pasa, ErrorDePresentacion."""
    ruta = Path(ruta)
    datos = sin_caracteres_rotos(datos)
    lecturas = sin_caracteres_rotos(lecturas or {})
    filas = filas_de_gdu(datos)
    if not filas:
        return None
    rutas = buscar_banners(filas, [Path(b) for b in banners])
    if bajar is not None:
        rutas.update(bajar(filas, Path(cache or ruta.parent / "banners_de_la_cadena"), rutas))
    tarjetas = tarjetas_de_gdu(datos, filas, sin_caracteres_rotos(secciones or {}), lecturas,
                               {h for h in rutas if HUELLA.match(h)})  # los banners (no las tapas)
    comp = comparacion(datos, sin_caracteres_rotos(historial or []))
    campanas = agrupar(tarjetas, filas, lecturas, estado_en_la_semana(comp, datos), comp)
    partes = partes_de_la_presentacion(campanas)
    idas = terminaron(comp, datos, filas)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    mb = 0.0
    for ancho, calidad in CALIDADES:
        laminas, con_banner = _armar(datos, campanas, partes, comp, idas, rutas, ruta, ancho, calidad)
        mb = ruta.stat().st_size / 1e6
        if mb <= tope_mb:
            sin = list(comp.get("sin_comparar") or [])
            nada = set(GDU) <= set(sin)  # ninguna de las tres se pudo comparar: es la foto del día
            return {"fecha": datos["fecha"], "laminas": laminas, "campanas": len(campanas), "filas": len(filas),
                    "con_banner": con_banner, "sin_banner": len(campanas) - con_banner, "mb": round(mb, 2),
                    "imagenes": f"{ancho} px, calidad {calidad}", "comparado_con": None if nada else comp["fecha"],
                    "comparacion": None if nada else comp["como"], "sin_comparar": [] if nada else sin}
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


def leer_historial(carpeta: Path | None) -> list[dict]:
    """Los días del historial (AAAA-MM-DD.json, los baja plataforma_campanas.py bajar). Lo que no se puede
    leer se saltea."""
    if not carpeta or not Path(carpeta).is_dir():
        return []
    out = []
    for p in sorted(Path(carpeta).glob("*.json")):
        if (d := _leer_json(p, {})) and d.get("fecha"):
            out.append(d)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dia", required=True, help="el campanas_AAAA-MM-DD.json del día (después de «aplicar»)")
    ap.add_argument("--salida", help="por defecto, campanas_gdu_<fecha>.pptx al lado del día")
    ap.add_argument("--banners", action="append", help="carpeta con <huella>.jpg (se puede repetir)")
    ap.add_argument("--lecturas", help="lo que leyó Valentina (lecturas.json)")
    ap.add_argument("--secciones", help="las secciones del día que calculó la plataforma (secciones.json)")
    ap.add_argument("--historial", help="la carpeta con los días anteriores (por defecto, historial/ al lado del día)")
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
            historial=leer_historial(Path(a.historial) if a.historial else carpeta / "historial"),
            bajar=None if a.sin_red else bajar_de_la_cadena, cache=carpeta / "banners_de_la_cadena")
    except Exception as e:  # noqa: BLE001  (sin la presentación, el mail sale igual)
        salida.unlink(missing_ok=True)
        pista = " (¿está python-pptx en el venv?)" if isinstance(e, ImportError) else ""
        print(f"!!! No se pudo armar la presentación de GDU: {type(e).__name__}: {str(e)[:200]}{pista}")
        return 1
    if r is None:
        print("Hoy no hay campañas de Disco, Devoto ni Géant: sin presentación")
        return 0
    contra = {"semana": f", comparada con el {r['comparado_con']}", "dia": f", comparada con el {r['comparado_con']} "
              "(sin el historial de la semana)"}.get(r["comparacion"], ", sin corrida anterior para comparar")
    if r.get("sin_comparar"):
        contra += f" (sin comparar: {', '.join(r['sin_comparar'])})"
    print(f"=== Presentación de GDU: {r['campanas']} campañas ({r['con_banner']} con banner, {r['filas']} filas del "
          f"Excel) en {r['laminas']} láminas, {r['mb']:.1f} MB{contra} -> {salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
