"""Productos relacionados: un producto de Tienda Inglesa con sus «gemelos» en
las otras cadenas.

Ivan (03/12/2026), por lo que quiere Santiago de pricing: relacionar la
Coca-Cola de 2 L de Tienda Inglesa con la de Ta-Ta, El Dorado, GDU y
FarmaShop, y tenerlas juntas en una lista para ver los cambios sin buscar
cada vez. Se puede empezar desde Productos Tienda Inglesa (un SKU), desde
Buscar precios (un producto de la competencia) o desde Listas de monitoreo
(un producto, o la lista entera).

Cómo se decide que es el mismo producto, con dos controles a la vez:

1. **El puntaje** (`puntaje`), como el Python de Santiago: nombre, marca,
   tamaño (gramos, litros, unidades, packs), código de barras y precio, cada
   uno con su peso (PESOS), en un porcentaje. El código de barras pesa, pero
   nunca alcanza solo: hay códigos genéricos (El Dorado manda «7771», un
   código de balanza, para la Coca-Cola retornable) y propios de la cadena
   (Ta-Ta), así que un tamaño o una marca distintos bajan el puntaje aunque
   el código coincida (TOPE_SI_TAMANO_DISTINTO, TOPE_SI_MARCA_DISTINTA).
2. **Valentina** (`mirar_con_valentina`), el «par de ojos»: ve la foto de
   Tienda y la de cada candidato, con sus datos, y dice si es el mismo y si
   la foto es otra (para reclamarle al proveedor). Solo con el permiso
   ai.precios; sin él (o si falla) queda el puntaje solo (SUGERIDO_SIN_IA).

La persona siempre confirma antes de guardar: lo sugerido viene tildado.

Los códigos internos de las cadenas (investigados el 03/12/2026): GDU usa el
número de producto que está en el link (disco.com.uy/product/p/744131, el
mismo en Disco, Devoto y Géant), Ta-Ta su RefId y su skuId (también en el
link), El Dorado su RefId, FarmaShop su SKU de Magento. Son públicos y
estables, pero cada uno sirve solo en su cadena: no hay un código que una
dos cadenas salvo el de barras. Acá se usan para volver a encontrar la misma
publicación en el chequeo diario (en GDU se la busca directo por su número,
`termino_para_seguir`). El código que une todo es el de Core Tienda: R-000123.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import contextvars
import hashlib
import io
import json
import logging
import math
import re
import time
import weakref
from collections import Counter, OrderedDict, namedtuple
from functools import lru_cache
from typing import Awaitable, Callable
from urllib.parse import urlsplit

from rapidfuzz import fuzz

from app.core.config import settings
from app.services import precios_ia as pia
from app.services.codigos_de_barras import codigo_util, es_gtin
from app.services.mismo_producto import (
    CADENAS_QUE_BUSCAN_POR_CODIGO, MIEMBROS_DE_GDU, TIENDAS_CON_CODIGO_PROPIO, cadena_de, modelos_de, parecido,
)
from app.services.productos_ti import FOTO_CHICA, Catalogo, Producto, normalizar, url_de_foto
from app.services import agentes

log = logging.getLogger(__name__)

TIENDA_INGLESA = "Tienda Inglesa"

# Cuánto pesa cada parte en el porcentaje. Las que no se pueden comparar (la
# cadena no manda la marca, el nombre no dice el tamaño) no cuentan.
PESOS = {"nombre": 35, "marca": 15, "tamano": 25, "codigo": 15, "precio": 10}
TOPE_SI_TAMANO_DISTINTO = 45  # 2 L no es 2,25 L, ni un pack de 6 es una unidad
TOPE_SI_MARCA_DISTINTA = 55
TOPE_SI_VARIANTE_DISTINTA = 55  # «Zero» no es «Original», ni «retornable» la de plástico, ni rosa el gris
TOPE_SI_FALTA_PALABRA = 70      # «Obleas Salvaje» no es «Obleas Bridge», aunque marca y tamaño coincidan
RARA_HASTA = 60                 # una palabra en menos productos de Tienda que esto distingue al producto
MINIMO_PARA_MOSTRAR = 45      # menos que esto no se muestra como candidato
SUGERIDO_SIN_IA = 85          # sin Valentina, desde acá se sugiere (si el tamaño no es distinto)
POR_TIENDA = 3                # candidatos por tienda que se muestran
TOPE_FOTOS_IA = 16            # fotos de candidatos que mira Valentina en un pedido
LADO_MINIATURA = 384          # px: cada foto le cuesta a la IA unos 130 tokens; a 256 los octógonos
                              # del rotulado casi no se veían y la foto distinta se le escapaba
FOTO_TI_PARA_IA = "medium"    # la de Tienda, 600×400 (la chica, 300×200, quedaba más chica que las otras)
TOPE_SEGUNDOS = 40            # por cadena; la que no contesta queda en «sin_tiempo»
TOPE_ITEMS_LISTA = 60         # productos de una lista que se relacionan de una vez
TANDA_LISTA = 8               # productos por pregunta a Valentina al relacionar una lista
OPCIONES_TI = 6               # productos de Tienda que se ofrecen para elegir
TOKENS_PARA_PENSAR = 2000     # lo que puede pensar Valentina antes de contestar (se paga solo lo que usa)
TOPE_CANTIDAD = 1000          # unidades de un producto en el surtido de una lista (más que 0 y hasta esto)

# «revisar»: Valentina dijo que es el mismo sin ver alguna de las dos fotos;
# lo tiene que mirar una persona (corrida masiva, Ivan 03/12/2026).
# «foto»: mismo código de barras, tamaño y variante, y la misma foto (la
# huella, sin Valentina; corrida masiva, Ivan 07/12/2026). «ficha»: es el que
# dice la ficha de la cadena (app/services/fichas.py).
COMO_VALIDOS = {"codigo", "ia", "parecido", "a_mano", "revisar", "foto", "ficha"}
# El aviso de la campanita a quien cargó un archivo con relaciones «para
# revisar» (avisos_por_mail.destino y Campanita.tsx saben a dónde lleva).
ORIGEN_PARA_REVISAR = "relaciones_para_revisar"
DESTINO_PARA_REVISAR = "/precios/listas?tab=relacionadas"


# ── El tamaño ────────────────────────────────────────────────────────────────

_UNIDADES = {
    "ml": ("ml", 1), "cc": ("ml", 1), "cl": ("ml", 10),
    "l": ("ml", 1000), "lt": ("ml", 1000), "lts": ("ml", 1000), "litro": ("ml", 1000), "litros": ("ml", 1000),
    "g": ("g", 1), "gr": ("g", 1), "grs": ("g", 1), "gramo": ("g", 1), "gramos": ("g", 1),
    "kg": ("g", 1000), "kgs": ("g", 1000), "kilo": ("g", 1000), "kilos": ("g", 1000), "mg": ("g", 0.001),
    "un": ("un", 1), "u": ("un", 1), "uni": ("un", 1), "unid": ("un", 1), "unidades": ("un", 1),
    "ud": ("un", 1), "uds": ("un", 1),
}
_MEDIDA = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(" + "|".join(sorted(_UNIDADES, key=len, reverse=True)) + r")\b\.?", re.IGNORECASE,
)
# «Pack X6», «x 6», «6 x 330 ml», «pack de 3».
_PACK = re.compile(
    r"(?:\bpack\s*(?:x|de)?\s*(\d{1,3})\b)|(?:\b(\d{1,3})\s*x\s*\d)|(?:(?<![\d.,])x\s*(\d{1,3})\b(?!\s*(?:ml|cc|cl|l|lt|lts|g|gr|grs|kg|mg)\b))",
    re.IGNORECASE,
)


def tamanos(nombre: str) -> dict[str, float]:
    """Lo que dice el nombre del tamaño, en mililitros, gramos o unidades, y
    cuántos vienen («pack»): «Coca Cola 2.25 l» → {"ml": 2250}; «Galleta
    Bridge Oblea Pack X6» → {"pack": 6}."""
    texto = (nombre or "").lower()
    medidas: dict[str, float] = {}
    for numero, unidad in _MEDIDA.findall(texto):
        dim, factor = _UNIDADES[unidad.lower()]
        medidas.setdefault(dim, round(float(numero.replace(",", ".")) * factor, 3))
    for m in _PACK.finditer(texto):
        cuantos = next(g for g in m.groups() if g)
        if 1 < int(cuantos) <= 200:
            medidas.setdefault("pack", float(cuantos))
            break
    return medidas


def mismo_tamano(a: str, b: str) -> bool | None:
    """True si los dos nombres dicen el mismo tamaño, False si dicen otro y
    None si no se puede saber (uno no lo dice)."""
    ta, tb = tamanos(a), tamanos(b)
    if ta.get("pack", 1) != tb.get("pack", 1):
        return False
    comunes = [d for d in ("ml", "g", "un") if d in ta and d in tb]
    if not comunes:
        return None
    return all(abs(ta[d] - tb[d]) <= 0.03 * max(ta[d], tb[d]) for d in comunes)


# ── La marca ─────────────────────────────────────────────────────────────────

def misma_marca(marca_a: str | None, nombre_a: str, marca_b: str | None, nombre_b: str) -> bool | None:
    """Si la marca coincide: por las marcas, o por la marca de uno escrita en
    el nombre del otro («El Trigal» en «Obleas chocolate bridge EL TRIGAL»).
    None si ninguno dice la marca."""
    ma, mb = normalizar(marca_a or ""), normalizar(marca_b or "")
    na, nb = f" {normalizar(nombre_a)} ", f" {normalizar(nombre_b)} "
    if ma and mb:
        if ma == mb or fuzz.ratio(ma, mb) >= 85 or f" {ma} " in f" {mb} " or f" {mb} " in f" {ma} ":
            return True
        return f" {ma} " in nb or f" {mb} " in na
    if ma:
        return True if f" {ma} " in nb else None
    if mb:
        return True if f" {mb} " in na else None
    return None


# ── La variante ──────────────────────────────────────────────────────────────

# Lo que hace que dos productos de la misma marca y tamaño sean otros. Cada
# grupo junta las formas de decir lo mismo («zero» y «sin azúcar»).
_VARIANTES = {
    "zero": ("zero", "sin azucar"),
    "light": ("light", "lite", "diet"),
    # Ta-Ta dice «Incluye Envase» en las retornables (la Corona de 330 ml).
    "retornable": ("retornable", "incluye envase"),
    "descafeinado": ("descafeinado", "descafeinada"),
    # «0 % Lactosa» (Ta-Ta, la leche descremada deslactosada de Conaprole).
    "sin lactosa": ("deslactosada", "deslactosado", "sin lactosa", "0 lactosa", "cero lactosa"),
    "integral": ("integral",),
    "sin sal": ("sin sal",),
    "sin gluten": ("sin gluten", "sin tacc"),
    # Medido el 07/12/2026 (ver «Lo que no puede ser el mismo», abajo): la
    # Pilsen y la Pilsen 0 % sin alcohol, la Colet y la Colet bajas calorías.
    "sin alcohol": ("sin alcohol", "cero alcohol"),
    "bajas calorias": ("bajas calorias", "bajo en calorias"),
}


def variantes(nombre: str) -> set[str]:
    # «No retornable» es la común (la de plástico), no la retornable.
    n = f" {normalizar(nombre)} ".replace(" no retornable ", " ")
    return {grupo for grupo, formas in _VARIANTES.items() if any(f" {f} " in n for f in formas)}


# ── Lo que no puede ser el mismo ─────────────────────────────────────────────
#
# Ivan (07/12/2026), al pedir la ficha con el número de cada cadena: medido
# contra ~950 pares que tienen el mismo código de barras (bebidas y lácteos
# de Ta-Ta y El Dorado), el puntaje dejaba arriba «Jugo Conaprole Manzana»
# para «Leche UHT descremada», el agua con gas para la sin gas o el yogur de
# frutos rojos para el de durazno: la marca y el tamaño coinciden, y el
# nombre se parece. Si los dos dicen qué tipo de producto son, o el sabor, la
# uva, si es con gas o la leche entera o descremada, y no dicen lo mismo, es
# otro producto (tope de variante). Si uno no lo dice, no se sabe: decide lo
# demás (y la foto).

# Las frases van antes que sus palabras: «dulce de leche» no es «leche».
_TIPOS = (
    ("dulce de leche", ("dulce de leche",)), ("crema de leche", ("crema de leche",)),
    ("leche", ("leche", "leches")), ("yogur", ("yogur", "yogurt", "yoghurt")),
    ("jugo", ("jugo", "jugos", "nectar", "refresco", "refrescos", "gaseosa")),
    ("agua", ("agua", "aguas", "limonada", "limonadas")),
    ("cerveza", ("cerveza", "cervezas")), ("vino", ("vino", "vinos")),
    ("espumante", ("espumante", "champagne", "sidra", "prosecco")),
    ("postre", ("postre", "postres", "flan", "flanes", "pudding", "budin", "gelatina", "mousse")),
    ("queso", ("queso", "quesos")), ("manteca", ("manteca",)), ("whisky", ("whisky", "whiskey")),
    ("gin", ("gin",)), ("vodka", ("vodka",)), ("ron", ("ron",)), ("fernet", ("fernet",)),
    ("energizante", ("energizante", "energy")), ("isotonica", ("isotonica", "isotonico")),
)
_EXCLUYENTES = {
    "gas": (("con gas", ("con gas", "gasificada")), ("sin gas", ("sin gas",))),
    "leche": (("semidescremada", ("semidescremada", "semi descremada")),
              ("descremada", ("descremada", "descremado", "desnatada")), ("entera", ("entera", "entero"))),
    "uva": tuple((u, (u,)) for u in ("cabernet sauvignon", "cabernet franc", "sauvignon blanc", "tannat", "merlot",
                                      "malbec", "chardonnay", "moscatel", "albarino", "pinot noir", "pinot grigio",
                                      "torrontes", "bonarda", "marselan", "viognier", "riesling", "carmenere",
                                      "tempranillo")) + (("syrah", ("syrah", "shiraz")),),
    "sabor": tuple((s, (s,)) for s in ("frutos rojos", "frutos del bosque", "frutilla", "vainilla", "durazno",
                                        "manzana", "naranja", "pomelo", "limon", "menta", "mango", "anana", "pina",
                                        "pera", "banana", "maracuya", "multifruta", "tropical", "chocolate",
                                        "tonica", "lima", "cereza", "arandano", "kiwi", "sandia", "melon",
                                        "caramelo", "zanahoria", "almendra", "avena", "coco", "cola")),
}
# Tinto, blanco o rosado solo entre vinos: «queso blanco» no es un vino.
_COLOR_DE_VINO = (("tinto", ("tinto",)), ("blanco", ("blanco", "blanc")), ("rosado", ("rosado", "rose")))
_ENTRE_VINOS = {"vino", "espumante"}


def _encontrar(texto: str, opciones) -> tuple[set[str], str]:
    """Las opciones que dice `texto` (« … » con espacios), sacando cada frase
    encontrada para que sus palabras no cuenten de nuevo."""
    salida = set()
    for clave, formas in opciones:
        for f in formas:
            if f" {f} " in texto:
                salida.add(clave)
                texto = texto.replace(f" {f} ", " ")
    return salida, texto


@lru_cache(maxsize=200_000)
def atributos(nombre: str) -> dict[str, frozenset]:
    """Lo que dice el nombre del tipo de producto y de cada grupo excluyente:
    «Leche UHT descremada» → {"tipo": {"leche"}, "leche": {"descremada"}}."""
    n = f" {normalizar(nombre)} "
    salida: dict[str, frozenset] = {}
    tipos, resto = _encontrar(n, _TIPOS)
    if tipos:
        salida["tipo"] = frozenset(tipos)
    for grupo, opciones in _EXCLUYENTES.items():
        dice, _ = _encontrar(resto if grupo == "sabor" else n, opciones)
        if dice:
            salida[grupo] = frozenset(dice)
    if tipos & _ENTRE_VINOS:
        color, _ = _encontrar(n, _COLOR_DE_VINO)
        if color:
            salida["color_vino"] = frozenset(color)
    return salida


def choques(a: str, b: str) -> list[str]:
    """Lo que dicen los dos nombres y no es lo mismo: el tipo de producto (si
    no comparten ninguno), el sabor, la uva, el gas, la leche o el color del
    vino. Vacío si no se contradicen."""
    aa, ab = atributos(a), atributos(b)
    salida = []
    if "tipo" in aa and "tipo" in ab and not (aa["tipo"] & ab["tipo"]):
        salida.append("tipo")
    for grupo in ("gas", "leche", "uva", "sabor", "color_vino"):
        if grupo in aa and grupo in ab and aa[grupo] != ab[grupo]:
            salida.append(grupo)
    return salida


# El color también es la variante (Ivan, 03/12/2026: «variante: color, sabor
# o aroma»). El mate Stanley «Rosa» de Tienda y el «Limestone» de Disco tienen
# el mismo código de barras y son otro producto. En castellano y como lo
# escriben las marcas en inglés.
_COLORES = {
    "negro": ("negro", "negra", "negros", "negras", "black", "charcoal"),
    "blanco": ("blanco", "blanca", "blancos", "blancas", "white"),
    "gris": ("gris", "grises", "grey", "gray", "limestone", "plomo"),
    "rojo": ("rojo", "roja", "rojos", "rojas", "bordo", "bordeaux", "burgundy"),
    "rosa": ("rosa", "rosado", "rosada", "pink", "rose", "fucsia"),
    "azul": ("azul", "azules", "blue", "navy"),
    "celeste": ("celeste", "celestes", "turquesa"),
    "verde": ("verde", "verdes", "green"),
    "amarillo": ("amarillo", "amarilla", "yellow"),
    "naranja": ("naranja", "anaranjado", "orange"),
    "violeta": ("violeta", "lila", "purpura", "purple"),
    "marron": ("marron", "brown"),
    "dorado": ("dorado", "dorada", "gold"),
    "plateado": ("plateado", "plateada", "silver"),
}


def colores(nombre: str, marcas=()) -> set[str]:
    """Los colores que dice el nombre, sin contar las palabras de la marca
    («Rosa Negra», «Black+Decker», la marca «Celeste»)."""
    de_marcas = {w for m in marcas if m for w in normalizar(m).split()}
    n = " " + " ".join(w for w in normalizar(nombre).split() if w not in de_marcas) + " "
    return {color for color, formas in _COLORES.items() if any(f" {f} " in n for f in formas)}


def mismo_color(a: str, b: str, marcas=()) -> bool | None:
    """True si los dos dicen el mismo color, False si dicen otro y None si
    uno no lo dice (entonces lo decide la foto)."""
    ca, cb = colores(a, marcas), colores(b, marcas)
    if not ca or not cb:
        return None
    return ca == cb


# ── Las palabras que lo distinguen ───────────────────────────────────────────

def distintivas(nombre: str, marca: str | None, frec: Counter | None) -> list[str]:
    """Las palabras del nombre que casi no aparecen en el catálogo de Tienda
    (en menos de RARA_HASTA productos), sin la marca: «bridge» y «obleas» en
    «Galletas Obleas Bridge Rellenas de Chocolate EL TRIGAL 140 g»,
    «retornable» en «COCA-COLA Original Retornable 2 L». Si al otro le falta
    una, casi seguro es otro producto de la misma marca. Las que Tienda no
    usa nunca (0) no cuentan: son de cómo escribe la otra cadena."""
    if not frec:
        return []
    de_la_marca = set(normalizar(marca or "").split())
    return [w for w in dict.fromkeys(_palabras(nombre)) if w not in de_la_marca and 0 < frec.get(w, 0) < RARA_HASTA]


def faltan_en(palabras: list[str], nombre: str) -> list[str]:
    """Las `palabras` que no están en `nombre` (con un poco de tolerancia:
    «oblea» cuenta por «obleas»)."""
    del_nombre = normalizar(nombre).split()
    return [w for w in palabras if not any(x == w or (len(w) > 3 and fuzz.ratio(w, x) >= 85) for x in del_nombre)]


# ── El porcentaje ────────────────────────────────────────────────────────────

def _codigo_comparable(p: dict) -> str | None:
    """El código de barras que sirve para comparar entre cadenas: un GTIN de
    verdad y que no sea un número propio de la cadena (Ta-Ta)."""
    if p.get("ean"):
        # Ta-Ta: el código de barras de su catálogo, aparte de su número
        # propio (ver cruce_masivo.codigo_de).
        codigo = codigo_util(p["ean"])
    elif p.get("tienda") in TIENDAS_CON_CODIGO_PROPIO:
        return None
    else:
        codigo = codigo_util(p.get("barcode"))
    return codigo if codigo and es_gtin(codigo) else None


def _puntaje_precio(a: float | None, b: float | None) -> int | None:
    if not a or not b or a <= 0 or b <= 0:
        return None
    r = max(a, b) / min(a, b)
    if r <= 1.15:
        return 100
    if r <= 1.35:
        return 75
    if r <= 1.7:
        return 40
    return 0


def precio_vigente(p: dict) -> float | None:
    """Lo que se cobra hoy: la oferta si hay; si no, el precio."""
    return p.get("oferta") or p.get("precio")


def puntaje(ti: dict, otro: dict) -> dict:
    """Cuánto coincide `otro` (de una cadena) con `ti` (de Tienda Inglesa), de
    0 a 100, y el detalle de cada parte. `ti`: nombre, marca, barcode
    (gtin), precio, oferta, moneda. `otro`: nombre, marca, barcode, precio,
    moneda y, si se lo encontró buscando el código, `por_codigo`."""
    partes: dict[str, int] = {}
    detalle: dict = {}
    partes["nombre"] = round(parecido(ti["nombre"], otro["nombre"]))
    detalle["nombre"] = partes["nombre"]

    marca = misma_marca(ti.get("marca"), ti["nombre"], otro.get("marca"), otro["nombre"])
    detalle["marca"] = marca
    if marca is not None:
        partes["marca"] = 100 if marca else 0

    choca = choques(ti["nombre"], otro["nombre"])
    detalle["choca"] = choca
    variante = variantes(ti["nombre"]) == variantes(otro["nombre"]) and not choca
    detalle["variante"] = variante
    color = mismo_color(ti["nombre"], otro["nombre"], (ti.get("marca"), otro.get("marca")))
    detalle["color"] = color
    faltan = faltan_en(ti.get("distintivas") or [], otro["nombre"]) + faltan_en(otro.get("distintivas") or [], ti["nombre"])
    detalle["faltan"] = faltan

    tamano = mismo_tamano(ti["nombre"], otro["nombre"])
    detalle["tamano"] = tamano
    if tamano is not None:
        partes["tamano"] = 100 if tamano else 0

    codigo_ti, codigo_otro = _codigo_comparable(ti), _codigo_comparable(otro)
    if otro.get("por_codigo") or (codigo_ti and codigo_ti == codigo_otro):
        partes["codigo"], detalle["codigo"] = 100, True
    elif codigo_ti and codigo_otro:
        # Dos códigos distintos pueden ser el mismo producto (otro envase,
        # otra partida): baja, pero no descarta.
        partes["codigo"], detalle["codigo"] = 25, False
    else:
        detalle["codigo"] = None

    precio = None
    if (ti.get("moneda") or "UYU") == (otro.get("moneda") or "UYU"):
        precio = _puntaje_precio(precio_vigente(ti), otro.get("precio"))
    detalle["precio"] = precio
    if precio is not None:
        partes["precio"] = precio

    total = sum(PESOS[k] * v for k, v in partes.items()) / sum(PESOS[k] for k in partes)
    if tamano is False:
        total = min(total, TOPE_SI_TAMANO_DISTINTO)
    if marca is False:
        total = min(total, TOPE_SI_MARCA_DISTINTA)
    if not variante or color is False:
        total = min(total, TOPE_SI_VARIANTE_DISTINTA)
    if faltan:
        total = min(total, TOPE_SI_FALTA_PALABRA)
    return {"total": round(total), "detalle": detalle}


def parecido_del_nombre(c: dict) -> int:
    """Para desempatar: con los topes, muchos candidatos quedan con el mismo
    porcentaje (70, 55…) y ganaba el primero que había traído la búsqueda
    («Postre Vainilla Serenito» por «Gelatina Manzana Verde Serenito»). Entre
    dos con el mismo porcentaje, va primero el de nombre más parecido."""
    return (c.get("detalle") or {}).get("nombre") or 0


# ── Qué buscar en las cadenas ────────────────────────────────────────────────

_VACIAS = {
    "de", "del", "la", "las", "los", "el", "en", "con", "sin", "para", "por", "y", "a", "al", "x", "un", "una",
    "pack", "tipo", "sabor", "original", "nuevo", "nueva",
}
_frecuencias: tuple[int, float, Counter] | None = None


def frecuencias(cat: Catalogo) -> Counter:
    """En cuántos productos de Tienda aparece cada palabra: las raras
    («bridge») son las que encuentran al producto; las comunes («galletas»),
    no. Se arma una vez por catálogo."""
    global _frecuencias
    if _frecuencias and _frecuencias[0] == id(cat) and _frecuencias[1] == cat.cargado_en:
        return _frecuencias[2]
    cuenta: Counter = Counter()
    for p in cat.productos:
        cuenta.update(set(p.clave.split()))
    _frecuencias = (id(cat), cat.cargado_en, cuenta)
    return cuenta


def _palabras(nombre: str) -> list[str]:
    return [
        w for w in normalizar(nombre).split()
        if len(w) > 1 and w not in _VACIAS and not any(c.isdigit() for c in w)
    ]


_LO_NUESTRO = re.compile(r"\b(tienda\s+inglesa|tienda\s+casa)\b", re.I)


def es_marca_propia(marca: str | None) -> bool:
    """«Tienda Inglesa», «Tienda Inglesa Premium», «Selected Tienda Inglesa», «TIENDA CASA»."""
    m = normalizar(marca or "")
    return "tienda inglesa" in m or m == "tienda casa"


def sin_lo_nuestro(consulta: str) -> str:
    """La búsqueda sin «tienda inglesa» ni «tienda casa»: lo que se busca en una
    cadena queda en sus informes, y eso diría quién busca (auditoría del 14/12/2026)."""
    return " ".join(_LO_NUESTRO.sub(" ", consulta).split())


def consultas_para(nombre: str, marca: str | None, frec: Counter | None = None) -> list[str]:
    """Con qué buscar el producto en las cadenas. Un electrodoméstico, por su
    modelo («50UT7300»). Lo demás, por la marca y cada una de las dos palabras
    más raras del nombre en el catálogo de Tienda («el trigal obleas», «el
    trigal bridge», «coca cola retornable») y, si el nombre no empieza por la
    marca, por el tipo de producto y la más rara («galletas obleas»). Una marca
    propia de Tienda nunca va en la búsqueda: el producto se busca por lo que es."""
    consultas = _consultas_para(nombre, marca, frec)
    return list(dict.fromkeys(q for q in map(sin_lo_nuestro, consultas) if q))


def _consultas_para(nombre: str, marca: str | None, frec: Counter | None = None) -> list[str]:
    propia = es_marca_propia(marca)
    modelos = sorted(modelos_de(nombre), key=len, reverse=True)
    if modelos:
        original = next(
            (p.strip("()[],;:\"'") for p in nombre.split() if re.sub(r"[^a-z0-9]", "", p.lower()) == modelos[0]),
            modelos[0],
        )
        return [original] + ([f"{marca} {original}"] if marca and not propia else [])
    palabras = _palabras(nombre)
    if not palabras:
        return [normalizar(nombre)] if normalizar(nombre) else []
    de_la_marca = set(normalizar(marca or "").split())
    sin_marca = [w for w in palabras if w not in de_la_marca]
    frec = frec or Counter()
    raras = sorted(sin_marca, key=lambda w: (frec.get(w, 0), sin_marca.index(w)))
    rara = raras[0] if raras else None
    consultas: list[str] = []
    marca_n = "" if propia else normalizar(marca or "")
    if marca_n:
        # La palabra más rara del catálogo no siempre es la que usa la otra
        # cadena («obleas» en Tienda, «oblea» en El Dorado): van las dos más raras.
        consultas += [" ".join(x for x in (marca_n, w) if x) for w in (raras[:2] or [None])]
    if sin_marca and (not marca_n or palabras[0] not in de_la_marca):
        tipo = sin_marca[0]
        consultas.append(" ".join(dict.fromkeys(x for x in (tipo, rara) if x)))
    if not consultas:
        consultas.append(" ".join(palabras[:3]))
    return list(dict.fromkeys(c for c in consultas if c))


# ── Buscar en las cadenas ────────────────────────────────────────────────────

Buscador = Callable[[str, str], Awaitable[list[dict]]]


def _a_dict(r) -> dict:
    return {
        "tienda": r.tienda, "nombre": r.nombre, "precio": r.precio, "precio_lista": r.precio_lista,
        "sku": r.sku, "barcode": r.barcode, "marca": r.marca, "url": r.url,
        "sucursal_id": r.sucursal_id, "sucursal_nombre": r.sucursal_nombre,
        "moneda": r.moneda or "UYU", "tienda_real": r.tienda_real,
        # La búsqueda liviana junta las sucursales de un producto en un registro.
        "sucursales": getattr(r, "sucursales", None),
    }


# «Buscar gemelos» busca con la búsqueda liviana (live_search.BUSQUEDAS_A_LA_VEZ).
# Lo marca buscar_gemelos para sus búsquedas y lo lee buscar_en_una: así quien
# la reemplaza (las pruebas) o la llama sigue con la misma firma.
_busqueda_liviana: contextvars.ContextVar[bool] = contextvars.ContextVar("busqueda_liviana", default=False)
# «Buscar pares de una lista de SKUs» (09/12/2026): sus gemelos son de una
# tanda, que usa sus propios turnos (live_search.TANDA_A_LA_VEZ) para no
# sacárselos a las personas, y tiene su tiempo. Lo marca quien la corre
# (como_tanda) y lo leen _en_vivo y buscar_en_una, así buscar_gemelos no cambia.
_busqueda_de_tanda: contextvars.ContextVar[bool] = contextvars.ContextVar("busqueda_de_tanda", default=False)
_tanda_hasta: contextvars.ContextVar[float | None] = contextvars.ContextVar("tanda_hasta", default=None)


def reloj_de_tanda() -> float:
    """El reloj de una tanda: no corre mientras está a un lado porque busca
    una persona (live_search._Turnos.parada)."""
    from app.services.scraper import live_search

    return time.monotonic() - live_search._turnos.parada()


async def a_tiempo(hacer: asyncio.Future | Callable[[], Awaitable], hasta: float,
                   reloj: Callable[[], float] = time.monotonic):
    """Lo que trae `hacer` si llega antes de `hasta` en `reloj`; si no,
    TimeoutError. `hacer`: una tarea (se espera sin cancelarla) o algo que se
    puede volver a pedir (un acquire). Con el reloj de una tanda, que se para,
    se espera de nuevo lo que le queda (de a 0,25 s por lo menos: con el
    reloj parado justo al final, no da vueltas en el lugar)."""
    es_tarea = isinstance(hacer, asyncio.Future)
    while True:
        resta = hasta - reloj()
        if resta <= 0:
            raise asyncio.TimeoutError
        try:
            return await asyncio.wait_for(asyncio.shield(hacer) if es_tarea else hacer(), timeout=max(resta, 0.25))
        except asyncio.TimeoutError:
            if es_tarea and hacer.done():
                return hacer.result()   # terminó justo, o su propio error
            if hasta - reloj() <= 0:
                raise


@contextlib.contextmanager
def como_tanda(segundos: float | None = None):
    """Lo que se busca adentro (buscar_gemelos) es de una tanda: con los
    turnos de la tanda, sin sacárselos a las personas, y con el reloj de la
    tanda (reloj_de_tanda: mientras busca una persona no corre). Con
    `segundos`, la búsqueda en una cadena que no empezó en ese tiempo no
    empieza y queda como «no contestó» (sin_tiempo): se guarda lo que sí
    contestó, en vez de cortar todo (pasa con productos de muchas búsquedas
    lentas)."""
    marca = _busqueda_de_tanda.set(True)
    hasta = _tanda_hasta.set(None if segundos is None else reloj_de_tanda() + segundos)
    try:
        yield
    finally:
        _tanda_hasta.reset(hasta)
        _busqueda_de_tanda.reset(marca)


async def buscar_en_una(termino: str, cadena: str, liviana: bool | None = None) -> list[dict]:
    """Lo que trae una cadena para `termino` (con el caché corto de la
    búsqueda en vivo, el mismo de Buscar precios). Si la cadena no contestó,
    levanta su FallaDeCadena: no es lo mismo que «no lo tiene». `liviana`: la
    de gemelos (pocos hilos; en GDU, un registro por producto con la sucursal
    de referencia por defecto: ver live_search.BUSQUEDAS_A_LA_VEZ); sin
    decirlo, la que marcó buscar_gemelos. La de una tanda (como_tanda), con
    sus turnos. Pasar los registros a dicts también va en el hilo: fuera del
    event loop."""
    from app.services.scraper.live_search import _DATA_DIR, buscar_todas_cached_con_fallas

    if liviana is None:
        liviana = _busqueda_liviana.get()
    tanda = _busqueda_de_tanda.get()

    def buscar() -> list[dict]:
        # Sin tanda se llama como siempre (quien la reemplaza puede no conocer «tanda»).
        resultado, fallas = buscar_todas_cached_con_fallas(termino, _DATA_DIR, [cadena], liviana=liviana,
                                                           **({"tanda": True} if tanda else {}))
        if cadena in fallas:
            raise fallas[cadena]
        return [_a_dict(r) for recs in resultado.values() for r in recs if r.nombre and r.precio]

    return await asyncio.to_thread(buscar)


def termino_para_seguir(p: dict, termino: str) -> str:
    """Con qué la vuelve a buscar el chequeo diario: en GDU, su número de
    producto (la API lo trae directo, sin buscar por nombre); en el resto,
    lo que la encontró."""
    if p.get("tienda") in MIEMBROS_DE_GDU and (p.get("sku") or "").isdigit():
        return p["sku"]
    return termino


def _url_sin_query(url: str | None) -> str:
    return (url or "").split("?")[0].rstrip("/")


def agrupar(items: list[tuple[str, dict]], referencias: dict | None = None) -> dict[tuple[str, str], dict]:
    """Uno por publicación (tienda + SKU o nombre), con cuántas sucursales lo
    tienen. En las cadenas con sucursales se sigue la de referencia
    (`referencias` de la lista o, si no eligió, la de Montevideo por defecto;
    Ivan, 03/12/2026): si el producto no está cargado ahí, va sin precio,
    nunca con el de otra. En las demás, la del precio más repetido (si
    empatan, la de número más bajo): así el chequeo diario siempre mira la
    misma."""
    from app.services import precio_por_sucursal as pps

    grupos: dict[tuple[str, str], list[tuple[str, dict]]] = {}
    for termino, it in items:
        if not (it.get("tienda") and it.get("nombre")):
            continue
        clave = (it["tienda"], it.get("sku") or normalizar(it["nombre"]))
        grupos.setdefault(clave, []).append((termino, it))
    salida: dict[tuple[str, str], dict] = {}
    for clave, filas in grupos.items():
        precios = Counter(f[1].get("precio") for f in filas)
        mas_comun = precios.most_common(1)[0][0]
        con_ese = sorted(
            (f for f in filas if f[1].get("precio") == mas_comun),
            key=lambda f: (str(f[1].get("sucursal_id") or ""),),
        )
        termino, elegido = con_ese[0]
        ref = pps.referencia_de(clave[0], referencias)
        if ref is not None:
            en_ref = [f for f in filas if str(f[1].get("sucursal_id") or "") == ref]
            if en_ref:
                termino, elegido = en_ref[0]
            else:
                elegido = {**elegido, "precio": None, "precio_lista": None, "sucursal_id": ref,
                           "sucursal_nombre": pps.nombre_de_sucursal(clave[0], ref),
                           "url": pps.url_en_sucursal(elegido.get("url"), ref)}
        sucursales = {f[1].get("sucursal_id") for f in filas if f[1].get("sucursal_id")}
        # Un registro de la búsqueda liviana ya dice en cuántas está (GDU).
        juntadas = max((f[1].get("sucursales") or 0) for f in filas)
        salida[clave] = {
            **elegido,
            "termino": termino_para_seguir(elegido, termino),
            "sucursales": max(len(sucursales), juntadas) or 1,
            "por_codigo": any(f[1].get("por_codigo") for f in filas),
        }
    return salida


# ── Las fotos ────────────────────────────────────────────────────────────────

_OG_IMAGE = re.compile(
    r"<meta[^>]+(?:property|name)=[\"']og:image[\"'][^>]*content=[\"']([^\"']+)"
    r"|<meta[^>]+content=[\"']([^\"']+)[\"'][^>]*(?:property|name)=[\"']og:image[\"']",
    re.IGNORECASE,
)
# Los datos del producto para los buscadores (schema.org, JSON-LD). GDU
# (Disco, Devoto, Géant) deja el og:image VACÍO y pone la foto acá, con el
# «+» escrito «&#x2B;» (Ivan, 03/12/2026: 144 productos del piloto quedaron
# sin foto en las tres aunque la foto está en la página).
_JSONLD = re.compile(
    r"<script[^>]+type=[\"']application/ld(?:\+|&#x2B;|&#43;)json[\"'][^>]*>(.*?)</script>",
    re.IGNORECASE | re.DOTALL,
)


def _foto_de_jsonld(html: str, sku: str | None = None) -> str | None:
    """La foto del producto según su JSON-LD (schema.org Product). Si el
    bloque dice su SKU y no es el que se busca, no sirve. Pura."""
    for bloque in _JSONLD.findall(html):
        try:
            datos = json.loads(bloque.strip())
        except ValueError:
            continue
        if isinstance(datos, dict):
            cosas = datos.get("@graph") if isinstance(datos.get("@graph"), list) else [datos]
        else:
            cosas = datos if isinstance(datos, list) else []
        for cosa in cosas:
            if not isinstance(cosa, dict) or "Product" not in str(cosa.get("@type", "")):
                continue
            if sku and cosa.get("sku") and str(cosa["sku"]).lstrip("0") != str(sku).lstrip("0"):
                continue
            foto = cosa.get("image")
            if isinstance(foto, list):
                foto = foto[0] if foto else None
            if isinstance(foto, dict):
                foto = foto.get("url") or foto.get("contentUrl")
            if isinstance(foto, str) and foto.strip():
                return foto.strip()
    return None
_UA_TIENDA = "CoreTienda/1.0"  # Cloudflare, delante de las fotos de Tienda, rechaza al de python
# Ante una cadena, un nombre que no diga quiénes somos (Ivan, 10/12/2026: «no está bueno que
# se pidan las cosas con el nombre Core Tienda»). Dice lo que es, sin hacerse pasar por un
# navegador. El 10/12/2026 Electrohogar lo dejó pasar en la ficha, la foto y la API (al de
# python le contesta 403 en la ficha).
_UA_NEUTRO = "ComparadorDePrecios/1.0"
_AGENTE_WEB = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
_HOST_ELECTROHOGAR = "electrohogar.uy"
_HOST_COVER = "covercompany.com.uy"
_HOST_TATA = "www.tata.com.uy"
_HOST_SUPERENCASA = "superencasa.com.uy"
_HOST_SODIMAC = "www.sodimac.com.uy"
# El agente con el que se le pide a un servidor si no se dice otro: el neutro,
# siempre. Hasta el 14/12/2026 el de por defecto era el de materiales.py, que
# termina en «CoreTienda/1.0», y le llegaba a todas las cadenas menos a
# Electrohogar en cada ficha y cada foto (la auditoría de «cómo nos ven» del
# 14/12). Electrohogar (09/12/2026): su firewall corta la conexión si llega uno
# de Chrome sin el resto de lo que manda un navegador; al neutro lo deja pasar.
# _UA_TIENDA es solo para las fotos de Tienda, y se pasa a mano.
_AGENTE_DEL_SERVIDOR = {_HOST_ELECTROHOGAR: _UA_NEUTRO}
_AGENTE_POR_DEFECTO = _UA_NEUTRO
_cache_fotos: OrderedDict[str, tuple[float, str | None]] = OrderedDict()
_TOPE_CACHE_FOTOS = 3000
_VIGENCIA_FOTO_SEG = 24 * 3600


# Las fotos de una misma cadena se piden de a dos: de a muchas juntas, el CDN
# de FarmaShop contesta 429 («demasiados pedidos») y se quedaban sin foto. Si
# igual contesta 429, se espera y se prueba una vez más.
POR_SERVIDOR = 2
# Electrohogar y Cover Company van de a uno (09/12/2026): con pedidos
# seguidos, el firewall de Electrohogar corta (403, 429 o 503) y Cover Company
# contesta 429. Si cortan, se espera sin soltar el turno (mientras tanto nadie
# más les pide nada) y se prueba de nuevo, hasta INTENTOS_DE_A_UNO veces.
DE_A_UNO = {_HOST_ELECTROHOGAR: frozenset({403, 429, 503}), _HOST_COVER: frozenset({429})}
INTENTOS_DE_A_UNO = 4
_semaforos: dict[tuple[int, str], asyncio.Semaphore] = {}


def _turno(url: str) -> asyncio.Semaphore:
    host = urlsplit(url).netloc
    clave = (id(asyncio.get_running_loop()), host)
    if clave not in _semaforos:
        if len(_semaforos) > 200:
            _semaforos.clear()
        _semaforos[clave] = asyncio.Semaphore(1 if host in DE_A_UNO else POR_SERVIDOR)
    return _semaforos[clave]


# Las fotos (y las páginas de donde salen) se bajan y se achican de a
# FOTOS_A_LA_VEZ en todo el servidor, y cada una se abre ya chica (_miniatura):
# el 09/12/2026 «Buscar gemelos» bajaba las 16 de Valentina a la vez, de hasta
# 4 MB cada una y abiertas enteras (una de 2000 × 2000 son 12 MB), y el
# servidor (512 MB) se quedó sin memoria.
FOTOS_A_LA_VEZ = 2
_de_a_pocas_por_loop: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Semaphore]]" = (
    weakref.WeakKeyDictionary()
)


def _de_a_pocas(nombre: str, cuantas: int) -> asyncio.Semaphore:
    """Un semáforo de `cuantas` para todo el servidor (uno por event loop:
    cada prueba trae el suyo)."""
    del_loop = _de_a_pocas_por_loop.setdefault(asyncio.get_running_loop(), {})
    if nombre not in del_loop:
        del_loop[nombre] = asyncio.Semaphore(cuantas)
    return del_loop[nombre]


# Un lugar de FOTOS_A_LA_VEZ se ocupa solo mientras se baja o se achica algo,
# nunca mientras se espera (22/12/2026). Antes, una foto de Cover que esperaba
# el turno de su servidor, o la que esperaba después de un corte (hasta 3
# esperas de 1 a 8 s), tenía tomado su lugar: con dos así, las fotos de las
# demás cadenas («Buscar gemelos», la revisión de pares) quedaban paradas hasta
# unos 24 s aunque su servidor estuviera libre.
class _Lugar:
    __slots__ = ("semaforo", "tarea", "tomado")

    def __init__(self, semaforo: asyncio.Semaphore, tarea: asyncio.Task | None):
        self.semaforo, self.tarea, self.tomado = semaforo, tarea, True


_lugar_de_foto: contextvars.ContextVar[_Lugar | None] = contextvars.ContextVar("lugar_de_foto", default=None)


@contextlib.asynccontextmanager
async def _un_lugar_de_foto():
    """Uno de los FOTOS_A_LA_VEZ lugares de todo el servidor, para bajar y
    achicar una foto (o la página de donde sale)."""
    semaforo = _de_a_pocas("fotos", FOTOS_A_LA_VEZ)
    await semaforo.acquire()
    lugar = _Lugar(semaforo, asyncio.current_task())
    token = _lugar_de_foto.set(lugar)
    try:
        yield
    finally:
        _lugar_de_foto.reset(token)
        if lugar.tomado:
            semaforo.release()


@contextlib.asynccontextmanager
async def _sin_el_lugar():
    """Suelta el lugar de FOTOS_A_LA_VEZ de esta tarea mientras espera, y lo
    vuelve a tomar antes de seguir. Si se cancela esperando, no lo vuelve a
    tomar (_un_lugar_de_foto ve que no lo tiene). Sin lugar tomado, o en otra
    tarea que heredó el contexto, no hace nada."""
    lugar = _lugar_de_foto.get()
    if lugar is None or not lugar.tomado or lugar.tarea is not asyncio.current_task():
        yield
        return
    lugar.semaforo.release()
    lugar.tomado = False
    cancelada = False
    try:
        yield
    except asyncio.CancelledError:
        cancelada = True
        raise
    finally:
        if not cancelada:
            await lugar.semaforo.acquire()
            lugar.tomado = True


@contextlib.asynccontextmanager
async def _con_turno(url: str):
    """El turno del servidor de `url` (_turno). Si está libre se toma enseguida;
    si hay que esperarlo, se espera sin ocupar un lugar de FOTOS_A_LA_VEZ."""
    turno = _turno(url)
    tomado = False
    try:
        if turno.locked():
            async with _sin_el_lugar():
                await turno.acquire()
                tomado = True
        else:
            await turno.acquire()
            tomado = True
        yield
    finally:
        if tomado:
            turno.release()


async def _esperar_el_corte(r) -> None:
    """La espera después de un corte (_espera_429), sin ocupar un lugar de
    FOTOS_A_LA_VEZ: mientras tanto se bajan las fotos de las demás cadenas."""
    async with _sin_el_lugar():
        await asyncio.sleep(_espera_429(r.cabeceras.get("retry-after")))


def _espera_429(retry_after: str | None) -> float:
    """Cuánto esperar después de un 429: lo que pide el servidor, entre 1 y 8
    segundos; si no dice, 5 (Cloudflare, el de FarmaShop, corta por ráfaga y
    a los 2 segundos todavía seguía cortando)."""
    try:
        return min(8.0, max(1.0, float(retry_after)))
    except (TypeError, ValueError):
        return 5.0


async def _bajar(url: str, tope: int, agente: str | None = None, json_cuerpo: dict | None = None) -> bytes | None:
    """Baja algo de internet con los cuidados de los links de las entregas
    (materiales.py: solo servidores públicos, redirecciones controladas,
    tope de tamaño). Con `json_cuerpo`, es un POST. None si no se pudo. Si
    el servidor contesta 429, espera un poco y prueba una vez más (los de
    DE_A_UNO, como dice ahí). Se reemplaza en las pruebas."""
    from app.services import materiales

    host = urlsplit(url).netloc
    agente = agente or _AGENTE_DEL_SERVIDOR.get(host) or _AGENTE_POR_DEFECTO
    cabeceras = {"User-Agent": agente}
    if json_cuerpo is not None:
        cabeceras["Content-Type"] = "application/json"

    async def pedir():
        async with materiales.cliente_http() as cliente:
            return await materiales._pedir(
                cliente, "POST" if json_cuerpo is not None else "GET", url, tope=tope,
                json_cuerpo=json_cuerpo, cabeceras=cabeceras or None,
            )

    try:
        if host in DE_A_UNO:
            r = await _de_a_uno(url, pedir, DE_A_UNO[host])
        else:
            for intento in range(2):
                async with _con_turno(url):
                    r = await pedir()
                # Con «cf-mitigated» es el desafío anti-robots de Cloudflare, no
                # un «esperá un poco»: insistir no sirve.
                if r.estado != 429 or intento or r.cabeceras.get("cf-mitigated"):
                    break
                await _esperar_el_corte(r)
        if r.estado != 200:
            log.info("relacionados: %s contestó %s", url[:120], r.estado)
            return None
        return r.cuerpo
    except Exception as exc:
        log.info("relacionados: no se pudo bajar %s — %s", url[:120], exc)
        return None


async def _de_a_uno(url: str, pedir: Callable[[], Awaitable], cortes: frozenset[int]):
    """Un pedido a un servidor de DE_A_UNO, con el turno tomado de punta a
    punta: si corta, se espera y se prueba de nuevo, y mientras tanto nadie
    más le pide nada (pero las fotos de las demás cadenas sí se bajan)."""
    async with _con_turno(url):
        for _ in range(INTENTOS_DE_A_UNO - 1):
            r = await pedir()
            if r.estado not in cortes or r.cabeceras.get("cf-mitigated"):
                return r
            log.info("relacionados: %s cortó (%s); se espera y se prueba de nuevo", url[:120], r.estado)
            await _esperar_el_corte(r)
        return await pedir()


def _es_link_web(url: str | None) -> bool:
    return bool(url) and url.lower().startswith(("http://", "https://"))


async def _json_en_hilo(datos: bytes):
    """json.loads en un hilo: lo que contesta una cadena puede pesar cientos
    de KB, y leerlo en el event loop traba el servidor."""
    return await asyncio.to_thread(json.loads, datos)


def _foto_de_la_pagina(pagina: bytes, sku: str | None) -> str | None:
    """La foto de la página de un producto: la de og:image o, si no, la de
    los datos del producto (JSON-LD, como en GDU). Va en un hilo
    (_buscar_foto_de_publicacion) y el og:image se busca primero en <head>,
    que es donde va: sobre una página entera de ~2 MB la expresión tardaba
    ~80 ms con el GIL tomado, y mientras tanto el servidor no contestaba
    (09/12/2026). Solo si no hay ni og:image en <head> ni JSON-LD, en toda la
    página, como antes."""
    texto = pagina[:2_500_000].decode("utf-8", errors="replace")
    fin = max(texto.find("</head>"), texto.find("</HEAD>"))
    m = _OG_IMAGE.search(texto, 0, fin) if fin >= 0 else None
    if m:
        return (m.group(1) or m.group(2)).replace("&amp;", "&").strip()
    foto = _foto_de_jsonld(texto, sku)
    if foto:
        return foto
    m = _OG_IMAGE.search(texto, max(fin, 0))
    return (m.group(1) or m.group(2)).replace("&amp;", "&").strip() if m else None


async def _foto_de_vtex_viejo(url: str) -> str | None:
    """El Dorado (VTEX de antes) no pone la foto en la página: la da su API
    de catálogo con el mismo final del link («…/galleta-…-140gr/p»)."""
    partes = urlsplit(url)
    datos = await _bajar(f"{partes.scheme}://{partes.netloc}/api/catalog_system/pub/products/search{partes.path}", 600_000)
    if not datos:
        return None
    try:
        producto = (await _json_en_hilo(datos))[0]
        return producto["items"][0]["images"][0]["imageUrl"]
    except Exception:
        return None


_HOSTS_MAGENTO = {"tienda.farmashop.com.uy", "botiga.farmashop.com.uy"}
_FOTO_MAGENTO = "query F($s: String!) { products(search: $s, pageSize: 10) { items { sku small_image { url } } } }"


async def _foto_de_magento(url: str, sku: str | None, nombre: str | None) -> str | None:
    """FarmaShop y Botiga: algunos links que da su búsqueda no abren (404),
    así que la foto se pide a su API (la misma de Buscar precios) por el
    nombre, y se elige la del mismo SKU."""
    if not (sku and nombre):
        return None
    partes = urlsplit(url)
    datos = await _bajar(f"{partes.scheme}://{partes.netloc}/graphql", 300_000, _AGENTE_WEB,
                         json_cuerpo={"query": _FOTO_MAGENTO, "variables": {"s": nombre}})
    if not datos:
        return None
    try:
        for item in (await _json_en_hilo(datos))["data"]["products"]["items"]:
            if str(item.get("sku")) == str(sku):
                return (item.get("small_image") or {}).get("url")
    except Exception:
        return None
    return None


async def _foto_de_woocommerce(url: str, sku: str) -> str | None:
    """Electrohogar (WooCommerce): la da su API de la tienda, la misma del
    buscador, con el número del producto (el SKU de la plataforma): unos 5 KB
    en vez de la página entera."""
    partes = urlsplit(url)
    datos = await _bajar(f"{partes.scheme}://{partes.netloc}/wp-json/wc/store/products/{sku}", 300_000)
    if not datos:
        return None
    try:
        return (await _json_en_hilo(datos))["images"][0]["src"]
    except Exception:
        return None


async def _foto_de_shopify(url: str) -> str | None:
    """Cover Company (Shopify): la página tiene la foto, pero con pedidos
    seguidos contesta 429. Lo más liviano que la trae es «<link del
    producto>.js» (unos 5 KB): la principal, en featured_image
    («//cdn.shopify.com/…», sin el «https:», que se agrega en
    foto_de_publicacion)."""
    partes = urlsplit(url)
    datos = await _bajar(f"{partes.scheme}://{partes.netloc}{partes.path.rstrip('/')}.js", 1_000_000)
    if not datos:
        return None
    try:
        foto = (await _json_en_hilo(datos)).get("featured_image")
    except Exception:
        return None
    return foto if isinstance(foto, str) else None


async def _foto_del_buscador_de_tata(sku: str | None) -> str | None:
    """Ta-Ta: hay productos que salen en su buscador pero cuya página da 404
    (las lentejas Río de la Plata, sku 8561, 09/12/2026). La foto sale del
    mismo buscador, el de Buscar precios, en la sucursal de referencia."""
    if not sku:
        return None
    from app.services import precio_por_sucursal as pps
    from app.services.scraper import live_search
    from app.services.scraper import tata_graphql as tata

    referencia = pps.referencia_de("Ta-Ta")
    region = next((s["region_id"] for s in tata.SUCURSALES if s["seller_id"] == referencia), None)
    if not region:
        return None
    busqueda = live_search._tata_search_url(str(sku), region)
    try:
        async with _con_turno(busqueda):
            datos = await asyncio.to_thread(live_search._tata_get, busqueda)
        for e in datos["data"]["search"]["products"]["edges"]:
            nodo = e.get("node") or {}
            if str(nodo.get("sku")) == str(sku):
                return nodo["image"][0]["url"]
    except Exception as exc:
        log.info("relacionados: el buscador de Ta-Ta no dio la foto de %s — %s", sku, exc)
    return None


async def _foto_de_superencasa(url: str) -> str | None:
    """Super en Casa (09/12/2026): no tiene una página por producto (el link abre la tienda en su
    local), así que la foto la da su API, el pedido por código de la app, con el local y el
    número que van en el link (live_search.datos_del_link_superencasa). Unos 2 KB."""
    from urllib.parse import urlencode

    from app.services.scraper import live_search

    datos = live_search.datos_del_link_superencasa(url)
    if datos is None:
        return None
    empresa, local, articulo = datos
    consulta = urlencode({"empresa": empresa, "local": local, "codigos": articulo})
    cuerpo = await _bajar(f"{live_search.SUPERENCASA_API}articulos/por-codigos-articulos?{consulta}", 300_000)
    if not cuerpo:
        return None
    try:
        for art in live_search.articulos_de_grupos(await _json_en_hilo(cuerpo)):
            if str(art.get("artCodigo") or "") == articulo:
                return art.get("urlImagen") or None
    except Exception:
        return None
    return None


def _foto_de_sodimac(url: str) -> str | None:
    """Sodimac (09/12/2026): la foto principal de cada producto está en el servidor de fotos de
    Falabella con su skuId (el último número del link), sin pedir nada: la misma que trae su API
    («mediaUrls») y su página (JSON-LD), que pesa ~700 KB."""
    from app.services.scraper import live_search

    ids = live_search.ids_del_link_sodimac(url)
    return f"https://media.falabella.com/sodimacUY/{ids[1]}/public" if ids else None


async def foto_de_publicacion(url: str, sku: str | None = None, nombre: str | None = None) -> str | None:
    """La foto de una publicación de otra cadena: la que la página declara
    para compartirla (og:image) o, si está vacía, la de los datos del
    producto (JSON-LD, como en GDU); o la de su API en El Dorado, FarmaShop,
    Botiga, Electrohogar (si se sabe su número) y Super en Casa, la de
    «<link>.js» en Cover Company y la de su servidor de fotos en Sodimac. En
    Ta-Ta, si la página no la da, la de su buscador. Se recuerda un día."""
    if not _es_link_web(url):
        return None
    ahora = time.monotonic()
    guardada = _cache_fotos.get(url)
    if guardada and ahora - guardada[0] < _VIGENCIA_FOTO_SEG:
        return guardada[1]
    async with _un_lugar_de_foto():
        foto = await _buscar_foto_de_publicacion(url, sku, nombre)
    _cache_fotos[url] = (ahora, foto)
    _cache_fotos.move_to_end(url)
    while len(_cache_fotos) > _TOPE_CACHE_FOTOS:
        _cache_fotos.popitem(last=False)
    return foto


async def _buscar_foto_de_publicacion(url: str, sku: str | None, nombre: str | None) -> str | None:
    """Lo de foto_de_publicacion que sale a internet (sin el caché)."""
    foto: str | None = None
    host = urlsplit(url).netloc or ""
    if "eldorado.com.uy" in host and urlsplit(url).path.endswith("/p"):
        foto = await _foto_de_vtex_viejo(url)
    elif host in _HOSTS_MAGENTO:
        foto = await _foto_de_magento(url, sku, nombre)
    elif host == _HOST_ELECTROHOGAR and re.fullmatch(r"[0-9]+", str(sku or "")):
        foto = await _foto_de_woocommerce(url, str(sku))
    elif host == _HOST_COVER and "/products/" in urlsplit(url).path:
        foto = await _foto_de_shopify(url)
    elif host == _HOST_SUPERENCASA:
        foto = await _foto_de_superencasa(url)
    elif host == _HOST_SODIMAC and "/product/" in urlsplit(url).path:
        foto = _foto_de_sodimac(url)
    else:
        pagina = await _bajar(url, 2_500_000)
        if pagina:
            foto = await asyncio.to_thread(_foto_de_la_pagina, pagina, sku)
        # Que la página (hasta 2,5 MB) no siga en memoria si hay que esperar
        # el turno del buscador de Ta-Ta: esa espera no ocupa un lugar de
        # FOTOS_A_LA_VEZ (_con_turno).
        del pagina
        if not foto and host == _HOST_TATA:
            foto = await _foto_del_buscador_de_tata(sku)
    if foto and foto.startswith("//"):
        foto = "https:" + foto
    if not _es_link_web(foto) or len(foto) > 500:
        foto = None
    return foto


# La foto de un producto en una cadena anda en 1 o 2 megapíxeles; 20 es de sobra.
MAX_PIXELES_FOTO = 20_000_000


def _miniatura(datos: bytes) -> bytes | None:
    """La foto achicada a LADO_MINIATURA, en JPEG: así cada una le cuesta a la
    IA unos 130 tokens. None si no es una imagen."""
    from PIL import Image

    try:
        img = Image.open(io.BytesIO(datos))
        img.seek(0)
        # Antes de abrirla en memoria (revisión de seguridad, 03/12/2026): un
        # PNG de 200 KB puede declarar 13.000 × 13.000 píxeles, y convertirlo
        # pedía unos 700 MB y tiraba el servidor.
        if img.width * img.height > MAX_PIXELES_FOTO:
            return None
        # Ya chica (09/12/2026): una JPEG se lee a la mitad, a un cuarto o a
        # un octavo de su tamaño, sin armar la foto entera en memoria.
        img.draft("RGB", (LADO_MINIATURA * 2, LADO_MINIATURA * 2))
        img = _sobre_blanco(img)
        img.thumbnail((LADO_MINIATURA, LADO_MINIATURA))
        salida = io.BytesIO()
        img.save(salida, format="JPEG", quality=80)
        return salida.getvalue()
    except Exception:
        return None


def _sobre_blanco(img):
    """La imagen en RGB; si tiene partes transparentes (los PNG de algunas
    cadenas), sobre fondo blanco: convertirla directo las dejaba negras."""
    from PIL import Image

    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        img = img.convert("RGBA")
        fondo = Image.new("RGBA", img.size, (255, 255, 255, 255))
        return Image.alpha_composite(fondo, img).convert("RGB")
    return img.convert("RGB")


# ── La huella de la foto ─────────────────────────────────────────────────────
#
# Ivan (07/12/2026), la ficha de cada cadena: muchas veces las cadenas usan
# la misma foto del fabricante. Una huella de la foto (pHash: el dibujo de
# las formas grandes, sin el margen blanco) dice sin IA si dos fotos son la
# misma. Medido con pares del mismo código de barras (bebidas y lácteos):
# a 6 o menos, el mismo producto en 19 de 56 (Ta-Ta) y 32 de 59 (El Dorado);
# otro producto de la misma marca, en 2 de 56 y 1 de 59. Por eso sola no
# decide: confirma, junto con el mismo código, tamaño y variante.
MISMA_FOTO_HASTA = 6
_LADO_HUELLA = 32
_COSENOS = [
    [math.cos(math.pi * (2 * x + 1) * u / (2 * _LADO_HUELLA)) * math.sqrt(2 / _LADO_HUELLA)
     * (1 / math.sqrt(2) if u == 0 else 1) for x in range(_LADO_HUELLA)]
    for u in range(8)
]


def huella_de_foto(datos: bytes | None) -> int | None:
    """La huella (64 bits) de una foto, o None si no es una imagen."""
    if not datos:
        return None
    from PIL import Image, ImageOps

    try:
        img = Image.open(io.BytesIO(datos))
        if img.width * img.height > MAX_PIXELES_FOTO:
            return None
        img = _sobre_blanco(img).convert("L")
        # Sin el blanco de alrededor: cada cadena le pone otro margen.
        caja = ImageOps.invert(img).point(lambda v: 255 if v > 18 else 0).getbbox()
        if caja:
            img = img.crop(caja)
        px = list(img.resize((_LADO_HUELLA, _LADO_HUELLA), Image.LANCZOS).getdata())
    except Exception:
        return None
    n = _LADO_HUELLA
    # La transformada del coseno de las 8×8 frecuencias más bajas.
    filas = [[sum(px[y * n + x] * _COSENOS[u][x] for x in range(n)) for u in range(8)] for y in range(n)]
    coef = [sum(filas[y][u] * _COSENOS[v][y] for y in range(n)) for v in range(8) for u in range(8)]
    mediana = sorted(coef[1:])[len(coef[1:]) // 2]
    bits = 0
    for i, valor in enumerate(coef):
        if valor > mediana:
            bits |= 1 << i
    return bits


def misma_foto(a: int | None, b: int | None) -> bool | None:
    """True si las dos huellas son de la misma foto; None si falta una."""
    if a is None or b is None:
        return None
    return bin(a ^ b).count("1") <= MISMA_FOTO_HASTA


async def miniatura_de(url: str | None, agente: str | None = None) -> bytes | None:
    """La foto bajada y achicada (_miniatura), de a FOTOS_A_LA_VEZ."""
    if not _es_link_web(url):
        return None
    async with _un_lugar_de_foto():
        datos = await _bajar(url, 4_000_000, agente)
        return await asyncio.to_thread(_miniatura, datos) if datos else None


_cache_miniaturas: OrderedDict[str, tuple[float, bytes | None]] = OrderedDict()
_TOPE_CACHE_MINIATURAS = 400  # ~3 MB: cada una pesa unos 8 KB


async def miniatura_para_ver(url: str | None) -> bytes | None:
    """La foto de una publicación de otra cadena, achicada, para verla en la
    pantalla: el navegador no puede pedírsela directo a cada cadena (la
    política de seguridad de la página solo deja ver las fotos de Tienda
    Inglesa). Siempre sale una JPEG hecha de nuevo, así que por acá no pasa
    nada que no sea una imagen. Se recuerda un día; las que no se pudieron
    bajar, cinco minutos (el CDN de FarmaShop a veces corta un rato con 429
    justo después de buscar en su sitio). Valentina usa las mismas: así la
    pantalla no las vuelve a pedir."""
    if not _es_link_web(url):
        return None
    ahora = time.monotonic()
    guardada = _cache_miniaturas.get(url)
    if guardada and ahora - guardada[0] < (_VIGENCIA_FOTO_SEG if guardada[1] else 300):
        return guardada[1]
    jpeg = await miniatura_de(url)
    _cache_miniaturas[url] = (ahora, jpeg)
    _cache_miniaturas.move_to_end(url)
    while len(_cache_miniaturas) > _TOPE_CACHE_MINIATURAS:
        _cache_miniaturas.popitem(last=False)
    return jpeg


# La foto que se MUESTRA en la pantalla, aparte de la que mira Valentina
# (Ivan, 03/12/2026: «que las fotos no pesen nada»; en la oficina hay
# conexiones de 200 KB/s). En la pantalla ningún recuadro pasa de 96 px de
# alto, así que alcanza con 128 px de lado y calidad 55: unos 3 KB en vez de
# los ~20 KB de la de 384 px que necesita la IA. Se hace a partir de esa.
#
# Y se GUARDA PARA SIEMPRE en la base (fotos_de_cadenas, Ivan: «guardalas,
# que queden ahí siempre, no las borres»): la foto de un producto casi nunca
# cambia y volver a bajarla es trabajo repetido. Las 547 del piloto son menos
# de 2 MB. Solo si entra (espacio.hay_lugar, BASE_TOPE_MB); si no, se muestra
# igual y no se borra nada. En memoria quedan las últimas 3.000 (~10 MB).
LADO_PANTALLA = 128
CALIDAD_PANTALLA = 55
_cache_pantalla: OrderedDict[str, tuple[float, bytes | None]] = OrderedDict()
_TOPE_CACHE_PANTALLA = 3000


def _achicar_para_pantalla(jpeg: bytes) -> bytes | None:
    from PIL import Image

    try:
        img = Image.open(io.BytesIO(jpeg)).convert("RGB")
        img.thumbnail((LADO_PANTALLA, LADO_PANTALLA))
        salida = io.BytesIO()
        img.save(salida, format="JPEG", quality=CALIDAD_PANTALLA, optimize=True, progressive=True)
        return salida.getvalue()
    except Exception:
        return None


def clave_de_foto(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def _recordar_en_pantalla(url: str, jpeg: bytes | None) -> None:
    _cache_pantalla[url] = (time.monotonic(), jpeg)
    _cache_pantalla.move_to_end(url)
    while len(_cache_pantalla) > _TOPE_CACHE_PANTALLA:
        _cache_pantalla.popitem(last=False)


async def guardar_foto(db, url: str, jpeg: bytes) -> bool:
    """La deja guardada para siempre, si entra en la base. True si quedó.

    Solo la foto de un producto que está en alguna lista (WatchlistItem.imagen):
    el link lo puede mandar cualquiera con acceso a las listas, y antes cada
    link nuevo quedaba guardado para siempre, así que alguien podía llenar la
    base con fotos inventadas y frenar las cargas de toda la plataforma
    (revisión de seguridad, 03/12/2026). Las demás se muestran igual, desde la
    memoria."""
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert

    from app.models.foto_de_cadena import FotoDeCadena
    from app.models.watchlist_item import WatchlistItem
    from app.services import almacen
    from app.services.espacio import hay_lugar

    if len(url) > 500:
        return False
    if (await db.execute(select(WatchlistItem.id).where(WatchlistItem.imagen == url).limit(1))).first() is None:
        return False
    # La foto va al Drive y la base guarda solo dónde está (almacen, 31/12/2026); si el Drive no anda, la foto,
    # como siempre. `tamano` es siempre lo que pesa la foto.
    clave = clave_de_foto(url)
    guardada = await almacen.guardar(almacen.FOTOS_DE_CADENAS, f"{clave}.jpg", jpeg, "image/jpeg")
    if not await hay_lugar(db, len(guardada)):
        await almacen.borrar(guardada)
        return False
    await db.execute(insert(FotoDeCadena).values(
        url_hash=clave, url=url, jpeg=guardada, tamano=len(jpeg),
    ).on_conflict_do_nothing(index_elements=["url_hash"]))
    await db.commit()
    return True


async def foto_para_pantalla(url: str | None, db=None) -> bytes | None:
    """La foto de otra cadena, chiquita, para la pantalla (GET
    /relacionados/foto): de la memoria, si no de la base y, si no, se baja,
    se achica y se guarda."""
    if not _es_link_web(url):
        return None
    guardada = _cache_pantalla.get(url)
    if guardada and (guardada[1] is not None or time.monotonic() - guardada[0] < 300):
        return guardada[1]
    if db is not None:
        from app.models.foto_de_cadena import FotoDeCadena
        from app.services import almacen

        fila = await db.get(FotoDeCadena, clave_de_foto(url))
        if fila is not None:
            # En el Drive (la referencia) o en la base (las de antes). Si el Drive no la da, se vuelve a bajar
            # de la cadena, como una que nunca se guardó: la pantalla no se queda sin foto.
            try:
                jpeg = await almacen.leer(fila.jpeg)
            except almacen.ArchivoNoDisponible as exc:
                log.warning("relacionados: la foto %s no salió del Drive — %s", url[:120], exc)
                jpeg = None
            if jpeg:
                _recordar_en_pantalla(url, jpeg)
                return jpeg
    grande = await miniatura_para_ver(url)
    chica = await asyncio.to_thread(_achicar_para_pantalla, grande) if grande else None
    _recordar_en_pantalla(url, chica)
    if chica and db is not None:
        try:
            await guardar_foto(db, url, chica)
        except Exception as exc:  # que no guardarla no deje sin foto a la pantalla
            log.warning("relacionados: no se guardó la foto %s — %s", url[:120], exc)
            await db.rollback()
    return chica


# ── Valentina mira ───────────────────────────────────────────────────────────

async def _preguntar_a_valentina(bloques: list[dict], max_tokens: int) -> tuple[str, int, int]:
    """Una pregunta con texto y fotos. Devuelve (texto, tokens de entrada, de
    salida). Se reemplaza en las pruebas.

    Con esfuerzo «low»: el modelo piensa antes de contestar y lo que piensa
    sale del mismo `max_tokens` (ver debate_service._ask_claude). Sin el
    freno, con 13 fotos gastó el techo entero pensando y no contestó nada
    (probado el 03/12/2026)."""
    import anthropic

    from app.core.llm_retry import llm_call_with_retry

    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY no configurado")
    cliente = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    r = await llm_call_with_retry(lambda: cliente.messages.create(
        model=settings.MODELO_IA, max_tokens=max_tokens, system=agentes.persona_corta("precios"),
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": bloques}],
    ), label="relacionados")
    texto = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    if not texto and r.stop_reason == "max_tokens":
        raise RuntimeError(f"gastó los {max_tokens} tokens pensando y no llegó a contestar")
    return texto, r.usage.input_tokens, r.usage.output_tokens


def _lado_a_lado(izquierda: bytes, derecha: bytes) -> bytes | None:
    """Las dos fotos en una, la de Tienda a la izquierda: con cada una por
    separado, Valentina a veces le adjudicaba a una cadena lo que veía en la
    foto de otra (probado el 03/12/2026 con Bridge en GDU y El Dorado)."""
    from PIL import Image

    try:
        a = Image.open(io.BytesIO(izquierda)).convert("RGB")
        b = Image.open(io.BytesIO(derecha)).convert("RGB")
    except Exception:
        return None
    alto = max(a.height, b.height)
    lienzo = Image.new("RGB", (a.width + 8 + b.width, alto), "white")
    lienzo.paste(a, (0, (alto - a.height) // 2))
    lienzo.paste((170, 170, 170), (a.width + 3, 0, a.width + 5, alto))
    lienzo.paste(b, (a.width + 8, (alto - b.height) // 2))
    salida = io.BytesIO()
    lienzo.save(salida, format="JPEG", quality=80)
    return salida.getvalue()


def _bloque_foto(jpeg: bytes) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.b64encode(jpeg).decode("ascii")}}


def _describir(p: dict) -> str:
    partes = [f"[{p.get('tienda')}] {p.get('nombre')}"]
    if p.get("marca"):
        partes.append(f"marca: {p['marca']}")
    precio = precio_vigente(p) if p.get("tienda") == TIENDA_INGLESA else p.get("precio")
    if precio:
        partes.append(f"precio: {p.get('moneda') or 'UYU'} {precio:g}")
    codigo = codigo_util(p.get("barcode"))
    if codigo:
        partes.append(f"código: {codigo}" + (" (propio de la cadena)" if p.get("tienda") in TIENDAS_CON_CODIGO_PROPIO else ""))
    return " · ".join(partes)


_REGLAS = (
    "Es el MISMO producto solo si coinciden la marca, la variante (sabor, versión, «light», «zero», "
    "«retornable»/«descartable») y el tamaño o la cantidad (2 L no es 2,25 L; 100 g no es 140 g; un pack de 6 "
    "no es una unidad). El código de barras ayuda, pero a veces es genérico: si el nombre o el tamaño dicen otra "
    "cosa, no es el mismo. El precio puede ser distinto en cada cadena. Cada cadena lo escribe distinto: fijate "
    "en lo que es. Si dudás, decí que no."
)


# «Equivalente de otra marca» (mirar_con_valentina con `equivalente`).
_REGLAS_EQUIVALENTES = (
    "Sirve como equivalente si es el mismo tipo de producto y cumple lo que pide la persona (la capacidad, la "
    "potencia, el tamaño, la tecnología…); la marca puede ser cualquiera. Si el nombre o la foto dicen otra cosa, "
    "o no se puede saber si lo cumple, decí que no. El precio puede ser distinto.\n\n"
    'Devolvé SOLO un JSON: {"resultados": [{"n": 1, "equivalente": true, "por_que": "..."}]} con uno por cada '
    "número. «por_que»: cinco a diez palabras, siempre: por qué sirve o por qué no."
)


async def _usar(db, user_id, entrada: int, salida: int, usage: list[dict]) -> None:
    usage.append({"provider": "anthropic", "model": settings.MODELO_IA, "input_tokens": entrada, "output_tokens": salida})
    await pia._log_uso(db, user_id, ("anthropic", settings.MODELO_IA), entrada, salida)


async def mirar_con_valentina(
    ti: dict, foto_ti: bytes | None, candidatos: list[dict], fotos: list[bytes | None], *, db=None, user_id=None,
    equivalente: bool = False, indicaciones: str | None = None,
) -> tuple[dict[int, dict] | None, list[dict]]:
    """Valentina mira el de Tienda y cada candidato (datos y foto) y dice, de
    cada uno, si es el mismo producto y si la foto es otra. Devuelve
    ({índice: {"mismo", "foto", "por_que"}}, usage), o (None, usage) si no
    pudo contestar.

    Con `equivalente` («Equivalente de otra marca», 09/12/2026) no pregunta si
    es el mismo sino si sirve como equivalente, con lo que pidió la persona
    (`indicaciones`): «mismo» es «sirve», siempre con el porqué, y sin «foto»."""
    # En un hilo: armar ~16 fotos dobles traba el servidor (09/12/2026).
    juntas = await asyncio.to_thread(lambda: [_lado_a_lado(foto_ti, f) if foto_ti and f else None for f in fotos])
    pregunta = (
        "Tenés que decir cuáles de estos productos de otras cadenas sirven como EQUIVALENTE del que vende "
        "Tienda Inglesa: no hace falta que sean de la misma marca, pero tienen que ser el mismo tipo de producto "
        "y cumplir lo que pide la persona." if equivalente else
        "Tenés que decir cuáles de estos productos de otras cadenas son EXACTAMENTE el mismo producto que "
        "vende Tienda Inglesa."
    )
    bloques: list[dict] = [{"type": "text", "text": (
        f"{pregunta} Mirá los datos y las fotos: en la foto de cada número, a la IZQUIERDA está la "
        "de Tienda Inglesa y a la DERECHA la de esa cadena.\n\n"
        f"Tienda Inglesa: {_describir({**ti, 'tienda': TIENDA_INGLESA})}" + ("" if foto_ti else " (sin foto)")
        + (f"\nLo que pide la persona: «{indicaciones}»" if equivalente and indicaciones else "")
    )}]
    if foto_ti and not all(juntas):
        bloques.append(_bloque_foto(foto_ti))  # para los que no tienen foto propia
    for n, (c, foto, junta) in enumerate(zip(candidatos, fotos, juntas), start=1):
        bloques.append({"type": "text", "text": f"{n}. {_describir(c)}" + ("" if foto else " (sin foto)")})
        if junta or foto:
            bloques.append(_bloque_foto(junta or foto))
    bloques.append({"type": "text", "text": _REGLAS_EQUIVALENTES if equivalente else (
        f"{_REGLAS}\n\nDe la foto, comparada con la de Tienda Inglesa: «igual» si es el mismo envase, aunque "
        "esté de otro ángulo; «distinta» si el envase cambió: mirá los detalles (los octógonos negros del "
        "rotulado, el gramaje impreso, los colores, los textos y dónde está el logo); si uno tiene algo que el "
        "otro no, es «distinta» (una de las dos es una foto vieja). «sin_foto» si falta alguna de las dos.\n"
        "Contá también los octógonos negros de advertencia («EXCESO EN…») que se ven en el envase de Tienda "
        "Inglesa y en el de cada cadena, el de la DERECHA (0 si no tiene o no se ven; null si no hay foto).\n\n"
        'Devolvé SOLO un JSON: {"octogonos_tienda": 0, "resultados": [{"n": 1, "mismo": true, "foto": "igual", '
        '"octogonos": 0, "por_que": "..."}]} con uno por cada número. «por_que»: cinco a diez palabras, solo si '
        "no es el mismo o la foto es distinta."
    )})
    usage: list[dict] = []
    try:
        texto, entrada, salida = await _preguntar_a_valentina(bloques, max_tokens=TOKENS_PARA_PENSAR + 60 * len(candidatos))
        await _usar(db, user_id, entrada, salida, usage)
        respuesta = json.loads(pia._strip_json_fence(texto))
        resultados = respuesta.get("resultados") or []
    except Exception as exc:
        log.warning("relacionados: Valentina no pudo mirar — %s", exc)
        return None, usage
    octogonos_ti = _cuantos(respuesta.get("octogonos_tienda")) if foto_ti else None
    salida_por_n: dict[int, dict] = {}
    for r in resultados:
        n = r.get("n") if isinstance(r, dict) else None
        if isinstance(n, int) and 1 <= n <= len(candidatos) and equivalente:
            salida_por_n[n - 1] = {"mismo": r.get("equivalente") is True, "foto": None,
                                   "por_que": str(r.get("por_que") or "")[:140] or None}
        elif isinstance(n, int) and 1 <= n <= len(candidatos):
            foto = r.get("foto") if r.get("foto") in ("igual", "distinta", "sin_foto") else None
            por_que = str(r.get("por_que") or "")[:140] or None
            octogonos = _cuantos(r.get("octogonos")) if fotos[n - 1] else None
            if foto == "igual" and octogonos_ti is not None and octogonos is not None and octogonos != octogonos_ti:
                # Si una tiene el rotulado y la otra no, una de las dos es vieja.
                foto = "distinta"
                por_que = por_que or f"Tiene {octogonos} octógonos y la de Tienda Inglesa {octogonos_ti}"
            salida_por_n[n - 1] = {"mismo": bool(r.get("mismo")), "foto": foto, "por_que": por_que}
    return salida_por_n, usage


def _cuantos(valor) -> int | None:
    """Los octógonos que contó Valentina, si es un número creíble (0 a 5)."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    return int(valor) if 0 <= valor <= 5 else None


# ── Los gemelos de un producto de Tienda ─────────────────────────────────────

def ti_como_dict(p: Producto) -> dict:
    return {
        "tienda": TIENDA_INGLESA, "sku": p.sku, "nombre": p.nombre, "marca": p.marca, "barcode": p.gtin,
        "precio": p.precio, "oferta": p.oferta, "moneda": p.moneda or "UYU", "foto": p.foto,
    }


# Las cadenas que más tardan en contestar van primero: con pocas búsquedas a la
# vez (live_search.BUSQUEDAS_A_LA_VEZ), así no quedan todas para el final.
_LENTAS = ("GDU", "ElDorado", "Ta-Ta", "FarmaShop", "Botiga", "CoverCompany", "Mosca")


def _primero_las_lentas(pedidos: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return sorted(pedidos, key=lambda p: _LENTAS.index(p[1]) if p[1] in _LENTAS else len(_LENTAS))


async def _en_vivo(termino: str, cadena: str, buscar: Buscador | None, tope_segundos: float,
                   fallas: dict | None = None) -> list[dict] | None:
    """Una búsqueda de gemelos (un término en una cadena), con su turno
    (live_search.BUSQUEDAS_A_LA_VEZ en todo el servidor). None si la cadena no
    contestó (caída, bloqueo, error o sin tiempo): no es lo mismo que «no lo
    tiene». En `fallas` queda el porqué, si la cadena lo dijo (su
    live_search.FallaDeCadena): así la pantalla dice «Electrohogar no deja
    entrar al servidor de la plataforma» y no «no contestaron» (Ivan, 29/12/2026).

    El turno antes del reloj: el tope de tiempo es para la cadena, no para la
    espera. Si la cadena no contesta a tiempo, el turno se suelta cuando de
    verdad termina (su hilo sigue andando): si no, los hilos de las que no
    contestan se juntarían.

    Las de una tanda (como_tanda) esperan con su propio semáforo, de
    live_search.TANDA_A_LA_VEZ: así no ocupan los lugares de las personas
    mientras esperan turno, y con el reloj de la tanda: el tope de la cadena
    no corre mientras la tanda está a un lado porque busca una persona. Si la
    tanda tiene tiempo y se le acabó antes de tener turno, no empieza: None,
    como una que no contestó."""
    from app.services.scraper.live_search import BUSQUEDAS_A_LA_VEZ, TANDA_A_LA_VEZ

    if _busqueda_de_tanda.get():
        a_la_vez, reloj = _de_a_pocas("en_vivo_tanda", TANDA_A_LA_VEZ), reloj_de_tanda
    else:
        a_la_vez, reloj = _de_a_pocas("en_vivo", BUSQUEDAS_A_LA_VEZ), time.monotonic
    hasta = _tanda_hasta.get()
    if hasta is None:
        await a_la_vez.acquire()
    else:
        try:
            await a_tiempo(a_la_vez.acquire, hasta, reloj)
        except asyncio.TimeoutError:
            return None
    try:
        tarea = asyncio.ensure_future((buscar or buscar_en_una)(termino, cadena))
    except Exception as exc:  # falló antes de empezar: como cualquier falla
        a_la_vez.release()
        log.warning("relacionados: falló «%s» en %s — %s", termino, cadena, exc)
        return None

    def soltar_turno(t: asyncio.Future) -> None:
        a_la_vez.release()
        if not t.cancelled():
            t.exception()  # la de una que no contestó a tiempo: que no quede sin leer

    tarea.add_done_callback(soltar_turno)
    try:
        return await a_tiempo(tarea, reloj() + tope_segundos, reloj)
    except asyncio.TimeoutError:
        return None
    except Exception as exc:
        log.warning("relacionados: falló «%s» en %s — %s", termino, cadena, exc)
        from app.services.scraper.live_search import FallaDeCadena

        if fallas is not None and isinstance(exc, FallaDeCadena):
            fallas.setdefault(cadena, exc)
        return None


def no_respondieron(fallas: dict, sin_tiempo: set[str], encontradas: set[str]) -> list[dict]:
    """Las cadenas de una búsqueda de gemelos que no contestaron y dijeron por qué
    (_en_vivo), como en Buscar precios (routes/precios._no_respondieron): con
    `frase`, lo que dice la pantalla. Las que no dijeron nada (se les acabó el
    tiempo) siguen en «sin_tiempo»."""
    from app.services.soporte_cadenas import nombre_de

    return [{**f.como_dict(), "cadena": c, "nombre": nombre_de(c), "frase": f.frase(nombre_de(c))}
            for c, f in sorted(fallas.items()) if c in sin_tiempo and c not in encontradas]


async def _con_fotos(candidatos: list[dict]) -> tuple[dict[str, list[dict]], list[str]]:
    """Las fotos: la de cada publicación distinta (GDU, una sola para Disco,
    Devoto y Géant), las de mayor puntaje primero y hasta TOPE_FOTOS_IA,
    quedan en `imagen`. Devuelve los candidatos de cada publicación y las
    publicaciones a las que se les buscó la foto."""
    unicas: dict[str, list[dict]] = {}
    for c in sorted(candidatos, key=lambda c: (-c["coincidencia"], -parecido_del_nombre(c))):
        unicas.setdefault(_clave_publicacion(c), []).append(c)
    claves = list(unicas)[:TOPE_FOTOS_IA]
    links = await asyncio.gather(*(
        foto_de_publicacion(unicas[k][0]["url"], unicas[k][0].get("sku"), unicas[k][0].get("nombre")) for k in claves
    ))
    for k, link in zip(claves, links):
        for c in unicas[k]:
            c["imagen"] = link
    return unicas, claves


async def _todas_livianas(busquedas) -> list:
    """Las búsquedas (corrutinas), juntas y con la búsqueda liviana
    (_busqueda_liviana)."""
    marca = _busqueda_liviana.set(True)
    try:
        return await asyncio.gather(*busquedas)
    finally:
        _busqueda_liviana.reset(marca)


def _clave_publicacion(c: dict) -> str:
    """La misma publicación aunque la traigan dos tiendas: GDU es un solo
    catálogo para Disco, Devoto y Géant, y Botiga comparte el de FarmaShop."""
    if c.get("tienda") in MIEMBROS_DE_GDU and c.get("sku"):
        return f"gdu:{c['sku']}"
    if c.get("tienda") in ("FarmaShop", "Botiga") and c.get("sku"):
        return f"magento:{c['sku']}"
    if c.get("tienda") == "Super en Casa" and c.get("sku"):
        # Sin «?», todos sus links son el mismo (la tienda: el local y el número van en la
        # consulta). El número es el del catálogo de Scanntech: el mismo producto en sus locales.
        return f"superencasa:{c['sku']}"
    return _url_sin_query(c.get("url")) or f"{c.get('tienda')}:{c.get('nombre')}"


async def buscar_gemelos(
    ti_producto: Producto,
    cadenas: list[str],
    *,
    usar_ia: bool,
    cat: Catalogo | None = None,
    incluir: dict | None = None,
    buscar: Buscador | None = None,
    db=None,
    user_id=None,
    tope_segundos: float = TOPE_SEGUNDOS,
    ficha: list[dict] | None = None,
) -> dict:
    """Busca el producto de Tienda en las `cadenas` (las de Buscar precios) y
    devuelve los candidatos de cada tienda con su porcentaje y, si se pudo,
    lo que dijo Valentina. `incluir`: un producto de una cadena que ya se
    sabe que hay que mirar (el que se eligió en Buscar precios o en una
    lista), aunque la búsqueda no lo traiga. `ficha`: el número del producto
    en cada cadena, si ya se sabe ({grupo, codigo, como}, app/services/
    fichas.py): ahí se busca primero por ese número y, si está confirmado,
    ese es el sugerido, sin preguntarle a Valentina.

    Para no tirar el servidor (09/12/2026): las búsquedas van de a
    live_search.BUSQUEDAS_A_LA_VEZ en todo el servidor (primero la ficha y el
    código, después el texto, las cadenas lentas antes), son las livianas
    (buscar_en_una) y las fotos van de a FOTOS_A_LA_VEZ."""
    from app.services import fichas

    ti = ti_como_dict(ti_producto)
    gtin = codigo_util(ti_producto.gtin)
    # En un hilo: la primera vez de cada catálogo recorre los ~53.000 productos.
    frec = await asyncio.to_thread(frecuencias, cat) if cat else None
    ti["distintivas"] = distintivas(ti_producto.nombre, ti_producto.marca, frec)
    consultas = consultas_para(ti_producto.nombre, ti_producto.marca, frec)
    pedidos: list[tuple[str, str]] = []
    # El código de una marca propia es de Tienda (GS1): buscarlo en otra cadena dice quién busca.
    if gtin and es_gtin(gtin) and not es_marca_propia(ti_producto.marca):
        pedidos += [(gtin, c) for c in cadenas if c in CADENAS_QUE_BUSCAN_POR_CODIGO]
    pedidos += _primero_las_lentas([(q, c) for q in consultas for c in cadenas])
    # (tienda, número en la cadena) → cómo se confirmó, de la ficha. GDU se
    # busca como una cadena (cadena_de) y son tres tiendas (Disco, Devoto,
    # Géant): hasta el 09/12/2026 se buscaba la tienda en `cadenas` («GDU»)
    # y la ficha de GDU no se usaba nunca.
    por_ficha: dict[tuple[str, str], str] = {}
    for f in ficha or ():
        for t in fichas.tiendas_de(f["grupo"]):
            if cadena_de(t) in cadenas:
                por_ficha[(t, str(f["codigo"]))] = f["como"]
    # Cada número de la ficha, una vez, en la cadena donde se busca.
    numeros_de_ficha = list(dict.fromkeys((codigo, cadena_de(t)) for t, codigo in por_ficha))
    pedidos = numeros_de_ficha + pedidos

    sin_tiempo: set[str] = set()
    respondieron: set[str] = set()
    fallas: dict = {}  # el porqué de las que no contestaron, si lo dijeron

    async def uno(termino: str, cadena: str) -> list[tuple[str, dict]]:
        items = await _en_vivo(termino, cadena, buscar, tope_segundos, fallas)
        if items is None:
            sin_tiempo.add(cadena)
            return []
        respondieron.add(cadena)
        if (termino, cadena) in numeros_de_ficha:
            # Buscar un número trae también los que lo tienen adentro del suyo.
            items = [it for it in items if str(it.get("sku") or "") == termino]
        if termino == gtin:
            # Si una cadena que busca por código trae un solo producto para el
            # EAN, es ese (como en «Solo este producto»); si trae varios, el
            # código es genérico ahí y no se le cree.
            nombres = {(it.get("tienda"), normalizar(it.get("nombre") or "")) for it in items}
            por_tienda = Counter(t for t, _ in nombres)
            items = [{**it, "por_codigo": por_tienda[it.get("tienda")] == 1} for it in items]
        return [(termino, it) for it in items]

    tandas = await _todas_livianas(uno(t, c) for t, c in pedidos)
    encontrados = [x for tanda in tandas for x in tanda]
    if incluir:
        encontrados.append((incluir.get("termino") or incluir.get("nombre") or "", {**incluir}))
    # El puntaje de cada una y las mejores de cada tienda. En un hilo: con
    # cientos de publicaciones de GDU, el servidor no contestaba ~0,2 s (en
    # Render, ~2 s; 09/12/2026).
    def puntuar() -> list[dict]:
        candidatos: list[dict] = []
        for c in agrupar(encontrados).values():
            p = puntaje(ti, c)
            c.update(coincidencia=p["total"], detalle=p["detalle"])
            c["ficha"] = por_ficha.get((c["tienda"], str(c.get("sku") or "")))
            if (c["coincidencia"] >= MINIMO_PARA_MOSTRAR or c["ficha"]
                    or (incluir and _clave_publicacion(c) == _clave_publicacion(incluir))):
                candidatos.append(c)
        return candidatos

    candidatos = await asyncio.to_thread(puntuar)
    candidatos.sort(key=lambda c: (c["tienda"], not c["ficha"], -c["coincidencia"], -parecido_del_nombre(c)))
    por_tienda: dict[str, list[dict]] = {}
    for c in candidatos:
        por_tienda.setdefault(c["tienda"], [])
        if len(por_tienda[c["tienda"]]) < POR_TIENDA:
            por_tienda[c["tienda"]].append(c)
    candidatos = [c for lista in por_tienda.values() for c in lista]

    unicas, claves = await _con_fotos(candidatos)

    # Las tiendas donde la ficha ya dice cuál es: Valentina no las mira.
    con_ficha = {c["tienda"] for c in candidatos if fichas.RANGO.get(c["ficha"], 0) >= fichas.CONFIRMADA_DESDE}
    a_mirar = [k for k in claves if any(c["tienda"] not in con_ficha for c in unicas[k])]
    usage: list[dict] = []
    ia = "sin_permiso"
    if usar_ia and a_mirar:
        foto_ti_url = url_de_foto(ti_producto.foto, FOTO_TI_PARA_IA)
        fotos = await asyncio.gather(
            miniatura_de(foto_ti_url, _UA_TIENDA),
            *(miniatura_para_ver(unicas[k][0].get("imagen")) for k in a_mirar),
        )
        representantes = [unicas[k][0] for k in a_mirar]
        veredictos, usage = await mirar_con_valentina(
            ti, fotos[0], representantes, list(fotos[1:]), db=db, user_id=user_id,
        )
        if veredictos is None:
            ia = "fallo"
        else:
            ia = "usada"
            for i, k in enumerate(a_mirar):
                v = veredictos.get(i)
                for c in unicas[k]:
                    c["ia"] = v["mismo"] if v else None
                    c["foto"] = v["foto"] if v else None
                    c["por_que"] = v["por_que"] if v else None
    elif usar_ia:
        ia = "no_hizo_falta"

    # Lo sugerido: uno por tienda, el que Valentina confirmó con más puntaje
    # (o, sin ella, el de más puntaje si pasa SUGERIDO_SIN_IA).
    for lista in por_tienda.values():
        for c in lista:
            c.setdefault("ia", None)
            c.setdefault("foto", None)
            c.setdefault("por_que", None)
            c.setdefault("imagen", None)
            c["sugerido"] = False
            c["como"] = "codigo" if c["detalle"].get("codigo") else "parecido"
            if c["ia"]:
                c["como"] = "ia" if not c["detalle"].get("codigo") else "codigo"
        de_la_ficha = [c for c in lista if fichas.RANGO.get(c["ficha"], 0) >= fichas.CONFIRMADA_DESDE]
        if de_la_ficha:
            de_la_ficha[0]["sugerido"], de_la_ficha[0]["como"] = True, "ficha"
            continue
        if ia == "usada":
            elegibles = [c for c in lista if c["ia"]]
        else:
            elegibles = [c for c in lista if c["coincidencia"] >= SUGERIDO_SIN_IA and c["detalle"].get("tamano") is not False]
        if elegibles:
            max(elegibles, key=lambda c: (c["coincidencia"], parecido_del_nombre(c)))["sugerido"] = True

    encontradas = {cadena_de(c["tienda"]) for c in candidatos}
    for c in candidatos:
        c.pop("por_codigo", None)
        c["cadena"] = cadena_de(c["tienda"])
    candidatos.sort(key=lambda c: (not c["sugerido"], c["cadena"], c["tienda"], -c["coincidencia"],
                                   -parecido_del_nombre(c)))
    return {
        "candidatos": candidatos,
        "consultas": consultas,
        "sin_encontrar": [c for c in cadenas if c not in encontradas and c not in sin_tiempo],
        "sin_tiempo": sorted(c for c in sin_tiempo if c not in encontradas),
        # De las de «sin_tiempo», las que dijeron por qué (la pantalla lo dice con su frase).
        "no_respondieron": no_respondieron(fallas, sin_tiempo, encontradas),
        "ia": ia,
        "usage_items": usage,
    }


# ── Equivalentes de otra marca (non food) ────────────────────────────────────
#
# Ivan (09/12/2026), por lo que le contaron de non food: «muchas veces van a
# buscar desde non food productos que no son de la misma marca del que están
# buscando, pero sí son el mismo producto (…) los aires acondicionados». En
# «Buscar gemelos» se elige «Equivalente de otra marca» y se le dice a
# Valentina qué tener en cuenta («Split 12.000 BTU inverter frío/calor, cualquier
# marca»). Con el permiso de Valentina, ella arma con eso de 2 a 4 frases de
# búsqueda genéricas y después dice de cada candidato si sirve y por qué; sin
# el permiso, las indicaciones son las frases y no hay juicio. Lo que se elige
# se guarda como lo de «Buscar parecido» (`parecido`): a la lista, «a mano», y
# NO a la ficha de cadenas, que es de los gemelos exactos.

TOPE_INDICACIONES = 300       # letras de lo que se le dice a Valentina
FRASES_EQUIVALENTES = 4       # frases de búsqueda, como mucho
PALABRAS_POR_FRASE = 5        # GDU busca cada palabra aparte: más palabras, más páginas
# Lo que no es qué buscar: «tiene que ser inverter» → «inverter».
_DE_RELLENO = {
    "que", "tiene", "tenga", "tener", "ser", "sea", "debe", "deberia", "busco", "buscar", "algo", "como", "tipo",
    "de", "del", "la", "el", "los", "las", "un", "una", "con", "y", "o", "a", "al", "en", "es", "para", "por",
    "cualquier", "otra", "otro", "otras", "otros", "igual", "parecido", "similar", "equivalente", "no", "importa",
}


def _palabras_de(texto: str) -> list[str]:
    """Las palabras de un texto sin tildes ni signos y con los miles juntos
    («12.000 BTU» → «12000», «btu»)."""
    return normalizar(re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", texto or "")).split()


def _frase(texto: str) -> str:
    """Una frase de búsqueda: _palabras_de, sin relleno y de hasta
    PALABRAS_POR_FRASE palabras."""
    return " ".join([w for w in _palabras_de(texto) if w not in _DE_RELLENO][:PALABRAS_POR_FRASE])


def cuanto_cumple(nombre: str, frases: list[str]) -> int:
    """0-100: cuántas de las palabras que se buscaron dice el nombre. Para un
    equivalente vale más que el parecido del nombre: «Split Samsung 12000 BTU
    Inverter Frío Calor» dice todo lo pedido y «Split Philco 9000 BTU», no."""
    pedidas = list(dict.fromkeys(w for f in frases for w in f.split()))
    if not pedidas:
        return 0
    tiene = set(_palabras_de(nombre))
    return round(100 * sum(w in tiene for w in pedidas) / len(pedidas))


def frases_de_indicaciones(indicaciones: str | None, nombre: str, marca: str | None) -> list[str]:
    """Las frases de búsqueda sin Valentina: cada parte de las indicaciones
    (separadas por coma, punto y coma o renglón) como frase, menos las que
    hablan de la marca («cualquier marca»), y al final lo que es el producto
    de Tienda sin la marca ni el tamaño («aire acondicionado split»):
    «Split 12.000 BTU inverter frío/calor, cualquier marca» → «split 12000
    btu inverter frio» y «aire acondicionado split»."""
    from app.services.parecidos import nombre_generico

    frases = []
    for parte in re.split(r"[,;\n]+", indicaciones or ""):
        if {"marca", "marcas"} & set(normalizar(parte).split()):
            continue
        frase = _frase(parte)
        if any(len(w) >= 3 for w in frase.split()):
            frases.append(frase)
    generico = _frase(nombre_generico(nombre, marca))
    frases = [f for f in dict.fromkeys(frases) if f != generico][:FRASES_EQUIVALENTES - 1]
    return frases + ([generico] if generico else [])


async def frases_con_valentina(ti: dict, indicaciones: str | None, *, db=None,
                               user_id=None) -> tuple[list[str] | None, list[dict]]:
    """Valentina pasa el producto y las indicaciones a 2-4 frases de búsqueda
    genéricas («aire acondicionado 12000 btu inverter»). (None, usage) si no
    pudo."""
    texto = (
        "Una persona de Tienda Inglesa busca en otras cadenas de Uruguay productos EQUIVALENTES a este, de "
        f"cualquier marca.\n\nTienda Inglesa: {_describir({**ti, 'tienda': TIENDA_INGLESA})}\n"
        + (f"Lo que tiene que tener en cuenta: «{indicaciones}»\n" if indicaciones else "")
        + "\nArmá de 2 a 4 frases de búsqueda cortas (de 2 a 5 palabras), genéricas y sin marca, como las "
        "escribiría alguien en el buscador de un supermercado o de una casa de electrodomésticos: qué es el "
        "producto y lo que lo define (por ejemplo «aire acondicionado 12000 btu inverter»).\n\n"
        'Devolvé SOLO un JSON: {"frases": ["...", "..."]}'
    )
    usage: list[dict] = []
    try:
        respuesta, entrada, salida = await _preguntar_a_valentina(
            [{"type": "text", "text": texto}], max_tokens=TOKENS_PARA_PENSAR + 200,
        )
        await _usar(db, user_id, entrada, salida, usage)
        crudas = json.loads(pia._strip_json_fence(respuesta)).get("frases") or []
    except Exception as exc:
        log.warning("relacionados: Valentina no armó las frases — %s", exc)
        return None, usage
    frases = list(dict.fromkeys(_frase(f) for f in crudas if isinstance(f, str)))
    frases = [f for f in frases if any(len(w) >= 3 for w in f.split())][:FRASES_EQUIVALENTES]
    return frases or None, usage


async def buscar_equivalentes(
    ti_producto: Producto,
    cadenas: list[str],
    *,
    indicaciones: str | None,
    usar_ia: bool,
    buscar: Buscador | None = None,
    db=None,
    user_id=None,
    tope_segundos: float = TOPE_SEGUNDOS,
) -> dict:
    """«Equivalente de otra marca»: productos de las `cadenas` que sirven como
    el de Tienda, de cualquier marca, con lo que pidió la persona
    (`indicaciones`). Devuelve lo mismo que buscar_gemelos, con `modo`
    «equivalente» y las `frases` con que se buscó. Con los mismos cuidados
    que buscar_gemelos: las búsquedas livianas y de a pocas, y las fotos de
    a FOTOS_A_LA_VEZ."""
    indicaciones = (indicaciones or "").strip()[:TOPE_INDICACIONES] or None
    ti = ti_como_dict(ti_producto)
    usage: list[dict] = []
    frases = None
    if usar_ia:
        frases, usage = await frases_con_valentina(ti, indicaciones, db=db, user_id=user_id)
    fallo_ia = usar_ia and frases is None
    frases = frases or frases_de_indicaciones(indicaciones, ti_producto.nombre, ti_producto.marca)

    sin_tiempo: set[str] = set()
    fallas: dict = {}  # el porqué de las que no contestaron, si lo dijeron

    async def uno(frase: str, cadena: str) -> list[tuple[str, dict]]:
        items = await _en_vivo(frase, cadena, buscar, tope_segundos, fallas)
        if items is None:
            sin_tiempo.add(cadena)
            return []
        return [(frase, it) for it in items]

    tandas = await _todas_livianas(uno(f, c) for f, c in _primero_las_lentas([(f, c) for f in frases for c in cadenas]))
    encontrados = [x for tanda in tandas for x in tanda]

    # Cuánto de lo buscado dice cada una (no cuánto se parece al de Tienda:
    # la marca y el nombre pueden ser otros); si empatan, la de nombre más
    # parecido a lo buscado. En un hilo, como el puntaje de gemelos.
    def puntuar() -> list[tuple[dict, float]]:
        salida = []
        for c in agrupar(encontrados).values():
            c.update(coincidencia=cuanto_cumple(c["nombre"], frases), detalle=puntaje(ti, c)["detalle"], ficha=None)
            salida.append((c, max(parecido(f, c["nombre"]) for f in frases)))
        return salida

    puntuados = await asyncio.to_thread(puntuar)
    puntuados.sort(key=lambda cp: (cp[0]["tienda"], -cp[0]["coincidencia"], -cp[1], cp[0]["nombre"]))
    candidatos = [c for c, _ in puntuados]
    por_tienda: dict[str, list[dict]] = {}
    for c in candidatos:
        if len(por_tienda.setdefault(c["tienda"], [])) < POR_TIENDA:
            por_tienda[c["tienda"]].append(c)
    candidatos = [c for lista in por_tienda.values() for c in lista]

    unicas, claves = await _con_fotos(candidatos)
    ia = "sin_permiso"
    if usar_ia and claves:
        fotos = await asyncio.gather(
            miniatura_de(url_de_foto(ti_producto.foto, FOTO_TI_PARA_IA), _UA_TIENDA),
            *(miniatura_para_ver(unicas[k][0].get("imagen")) for k in claves),
        )
        veredictos, gasto = await mirar_con_valentina(
            ti, fotos[0], [unicas[k][0] for k in claves], list(fotos[1:]), db=db, user_id=user_id,
            equivalente=True, indicaciones=indicaciones,
        )
        usage += gasto
        ia = "fallo" if veredictos is None else "usada"
        for i, k in enumerate(claves):
            v = (veredictos or {}).get(i)
            for c in unicas[k]:
                c["ia"], c["por_que"] = (v["mismo"], v["por_que"]) if v else (None, None)
    elif usar_ia:
        ia = "fallo" if fallo_ia else "no_hizo_falta"

    # Lo sugerido: uno por tienda, el que Valentina dijo que sirve con más
    # parecido a lo buscado. Sin ella, ninguno: lo elige la persona.
    for lista in por_tienda.values():
        for c in lista:
            c.setdefault("ia", None)
            c.setdefault("por_que", None)
            c.setdefault("imagen", None)
            c.update(foto=None, sugerido=False, como="a_mano", cadena=cadena_de(c["tienda"]))
            c.pop("por_codigo", None)
        sirven = [c for c in lista if c["ia"]]
        if sirven:
            max(sirven, key=lambda c: c["coincidencia"])["sugerido"] = True
    encontradas = {cadena_de(c["tienda"]) for c in candidatos}
    candidatos.sort(key=lambda c: (not c["sugerido"], c["cadena"], c["tienda"], -c["coincidencia"]))
    return {
        "modo": "equivalente",
        "frases": frases,
        "candidatos": candidatos,
        "consultas": frases,
        "sin_encontrar": [c for c in cadenas if c not in encontradas and c not in sin_tiempo],
        "sin_tiempo": sorted(c for c in sin_tiempo if c not in encontradas),
        "no_respondieron": no_respondieron(fallas, sin_tiempo, encontradas),
        "ia": ia,
        "usage_items": usage,
    }


# ── El producto de Tienda para uno de la competencia ─────────────────────────

def opciones_ti(cat: Catalogo, producto: dict, tope: int = OPCIONES_TI) -> list[tuple[Producto, dict]]:
    """Los productos de Tienda que pueden ser `producto` (de otra cadena), con
    su puntaje: primero el del mismo código de barras, después los más
    parecidos (de mismo_producto.candidatos_ti)."""
    from app.services.mismo_producto import candidatos_ti

    vistos: dict[str, Producto] = {}
    codigo = _codigo_comparable(producto)
    if codigo and codigo in cat.por_gtin:
        vistos[cat.por_gtin[codigo].sku] = cat.por_gtin[codigo]
    for p in candidatos_ti(cat, producto["nombre"], producto.get("marca"), tope=15):
        vistos.setdefault(p.sku, p)
    # Acá no se usan las palabras que distinguen: las raras del nombre de otra
    # cadena suelen ser de cómo escribe ella («Incluye Envase»), no del producto.
    puntuados = [(p, puntaje(ti_como_dict(p), producto)) for p in vistos.values()]
    puntuados.sort(key=lambda pp: -pp[1]["total"])
    return [(p, pt) for p, pt in puntuados if pt["total"] >= MINIMO_PARA_MOSTRAR][:tope]


async def elegir_ti_con_valentina(
    productos: list[dict], opciones: list[list[Producto]], *, db=None, user_id=None,
) -> tuple[list[str | None] | None, list[dict]]:
    """Para cada producto de otra cadena, cuál de sus opciones de Tienda es el
    mismo (o ninguno). Una sola pregunta para varios (las listas enteras van
    de a TANDA_LISTA). Devuelve ([sku o None por producto], usage) o (None,
    usage) si no pudo."""
    texto = [
        "Para cada producto de otra cadena, decí cuál de los productos de Tienda Inglesa que se le parecen es "
        "EXACTAMENTE el mismo, o ninguno.\n"
    ]
    for i, (p, ops) in enumerate(zip(productos, opciones), start=1):
        texto.append(f"\nProducto {i}: {_describir(p)}")
        for j, o in enumerate(ops, start=1):
            texto.append(f"  {i}.{j} {_describir({**ti_como_dict(o), 'tienda': TIENDA_INGLESA})}")
    texto.append(
        f"\n{_REGLAS}\n\nDevolvé SOLO un JSON: {{\"elegidos\": {{\"1\": 2, \"2\": null}}}} con, para cada número "
        "de producto, el número de la opción de Tienda Inglesa que es el mismo (2 = la opción 1.2) o null."
    )
    usage: list[dict] = []
    try:
        respuesta, entrada, salida = await _preguntar_a_valentina(
            [{"type": "text", "text": "\n".join(texto)}], max_tokens=TOKENS_PARA_PENSAR + 20 * len(productos),
        )
        await _usar(db, user_id, entrada, salida, usage)
        elegidos = json.loads(pia._strip_json_fence(respuesta)).get("elegidos") or {}
    except Exception as exc:
        log.warning("relacionados: Valentina no pudo elegir el de Tienda — %s", exc)
        return None, usage
    salida_skus: list[str | None] = []
    for i, ops in enumerate(opciones, start=1):
        j = elegidos.get(str(i))
        salida_skus.append(ops[j - 1].sku if isinstance(j, int) and 1 <= j <= len(ops) else None)
    return salida_skus, usage


def elegir_ti_sin_ia(opciones: list[tuple[Producto, dict]]) -> Producto | None:
    """Sin Valentina: el primero si pasa SUGERIDO_SIN_IA, no tiene un tamaño
    distinto y le saca ventaja al segundo (si no, no se elige ninguno)."""
    if not opciones:
        return None
    p, pt = opciones[0]
    if pt["total"] < SUGERIDO_SIN_IA or pt["detalle"].get("tamano") is False:
        return None
    if len(opciones) > 1 and opciones[1][1]["total"] > pt["total"] - 8:
        return None
    return p


# ── Guardar ──────────────────────────────────────────────────────────────────

def _corto(texto: str | None, largo: int) -> str | None:
    texto = (texto or "").strip()
    return texto[:largo] or None


def _ti_a_relacion(rel, p: Producto) -> None:
    rel.ti_nombre = p.nombre[:300]
    rel.ti_marca = _corto(p.marca, 120)
    rel.ti_moneda = p.moneda or "UYU"
    rel.ti_precio = p.precio
    rel.ti_oferta = p.oferta
    rel.ti_foto = p.foto if p.foto and len(p.foto) <= 200 else None
    rel.ti_gtin = _corto(p.gtin, 20)


def item_como_dict(it) -> dict:
    return {
        "tienda": it.tienda, "nombre": it.nombre, "precio": it.precio_actual, "moneda": it.moneda,
        "sku": it.sku, "barcode": it.barcode, "url": it.url, "sucursal_id": it.sucursal_id,
        "termino": it.termino_busqueda,
    }


def _mismo_item(it, p: dict) -> bool:
    if it.tienda != p.get("tienda"):
        return False
    if p.get("sku") and it.sku:
        return it.sku == p["sku"] and (it.sucursal_id or None) == (p.get("sucursal_id") or None)
    return (_url_sin_query(it.url) == _url_sin_query(p.get("url"))
            and normalizar(it.nombre) == normalizar(p.get("nombre") or ""))


def _foto_distinta(valor) -> bool | None:
    return {"distinta": True, "igual": False}.get(valor) if isinstance(valor, str) else None


def cantidad_valida(valor) -> float | None:
    """La cantidad de un producto en el surtido de la lista, si es un número
    mayor que 0 y hasta TOPE_CANTIDAD (2, 1.5, «3» o «1,5»); si no, None."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, str):
        valor = valor.strip().replace(",", ".")
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and 0 < n <= TOPE_CANTIDAD else None


def cantidad_de(filas: list[dict]) -> float | None:
    """La cantidad del producto de Tienda en el archivo de propuestas: la de
    la primera de sus líneas (las que se pudieron cargar) que trae una válida;
    None si ninguna trae."""
    return next((f["cantidad"] for f in filas if f.get("cantidad") is not None), None)


def propuestas_por_producto(texto: str) -> tuple[dict[str, list[dict]], int]:
    """Las líneas del archivo de propuestas de la corrida masiva
    (scripts/relacionar_todo.py, propuestas.jsonl), por SKU de Tienda y como
    los productos que recibe guardar_relacion. Devuelve también cuántas
    líneas no se pudieron leer.

    Una línea puede traer además la `cantidad` de ese producto de Tienda en el
    surtido de la lista (Ivan, 08/12/2026): queda en cada producto, ya
    validada (None si no vino o no sirve); ver cantidad_de."""
    por_sku: dict[str, list[dict]] = {}
    malas = 0
    for linea in texto.splitlines():
        if not linea.strip():
            continue
        try:
            f = json.loads(linea)
        except ValueError:
            malas += 1
            continue
        if not isinstance(f, dict) or not str(f.get("ti_sku") or "").strip() or not f.get("cadena"):
            malas += 1
            continue
        if f.get("quitar") is True:   # las lee pares_a_quitar
            continue
        por_sku.setdefault(str(f["ti_sku"]).strip(), []).append({
            "tienda": f["cadena"], "nombre": f.get("nombre"), "precio": f.get("precio"),
            "precio_lista": f.get("precio_lista"), "moneda": f.get("moneda") or "UYU",
            "sku": None if f.get("id_cadena") is None else str(f["id_cadena"]),
            "barcode": f.get("barcode"), "marca": f.get("marca"), "url": f.get("url"),
            "sucursal_id": None if f.get("sucursal_id") is None else str(f["sucursal_id"]),
            "sucursal_nombre": f.get("sucursal_nombre"), "como": f.get("como"),
            "imagen": f.get("imagen"), "foto": f.get("foto"), "coincidencia": f.get("coincidencia"),
            "cantidad": cantidad_valida(f.get("cantidad")),
        })
    return por_sku, malas


def pares_a_quitar(texto: str) -> dict[str, set[tuple[str, str]]]:
    """Las líneas «quitar» del archivo de propuestas: pares que una revisión
    con las fotos dijo que NO son el mismo producto (Ivan, 08/12/2026:
    «revisá todos los productos, porque ahí no tenían relación y sin embargo
    los relacionaste»). Una línea así:

        {"ti_sku": "590175", "cadena": "Disco", "id_cadena": "235723", "quitar": true}

    Devuelve, por SKU de Tienda, los (cadena, número en la cadena). Las
    aplica carga_de_relaciones, después de cargar las propuestas."""
    por_sku: dict[str, set[tuple[str, str]]] = {}
    for linea in texto.splitlines():
        try:
            f = json.loads(linea) if linea.strip() else None
        except ValueError:
            continue
        if not isinstance(f, dict) or f.get("quitar") is not True:
            continue
        sku, cadena, codigo = (str(f.get(k) or "").strip() for k in ("ti_sku", "cadena", "id_cadena"))
        if sku and cadena and codigo:
            por_sku.setdefault(sku, set()).add((cadena, codigo))
    return por_sku


# ── Lo que la gente corrige (para que Valentina aprenda) ─────────────────────
#
# Ivan (15/12/2026): «quiero conexión, aprendizaje». Cuando una persona
# confirma o corrige lo que dijo Valentina de un gemelo, queda una señal
# (agentes.senal) que ella revisa en su rutina y, si enseña algo, vuelve una
# nota de su memoria. Sin datos de nadie: los dos productos y lo que dijo.

def _lo_que_dijo(mismo: bool, por_que: str | None = None, sin_las_fotos: bool = False) -> str:
    texto = ("es el mismo" if mismo else "no es el mismo") + (" (sin ver las dos fotos)" if sin_las_fotos else "")
    return f"{texto}: {por_que}" if por_que else texto


def senales_al_guardar(ti_nombre: str, elegidos: list[dict], descartados: list[dict]) -> list[tuple[str, dict]]:
    """Las señales de un «Buscar gemelos» que se guardó: «es_el_mismo» por cada
    uno que la persona guardó aunque Valentina había dicho que no (`ia` False),
    y «no_es_el_mismo» por cada uno que ella había propuesto y la persona
    destildó (`descartados`), con el que eligió en su lugar en esa tienda si
    eligió otro. Pura."""
    senales: list[tuple[str, dict]] = []
    for p in elegidos:
        if p.get("ia") is False:
            senales.append(("es_el_mismo", {
                "ti": ti_nombre, "tienda": p.get("tienda"), "producto": p.get("nombre"),
                "valentina_dijo": _lo_que_dijo(False, p.get("por_que")),
            }))
    elegido_en = {p.get("tienda"): p.get("nombre") for p in elegidos}
    for p in descartados:
        detalle = {"ti": ti_nombre, "tienda": p.get("tienda"), "producto": p.get("nombre"),
                   "valentina_dijo": _lo_que_dijo(True, p.get("por_que"))}
        if elegido_en.get(p.get("tienda")):
            detalle["eligio_en_cambio"] = elegido_en[p.get("tienda")]
        senales.append(("no_es_el_mismo", detalle))
    return senales


def senal_al_sacar(ti_nombre: str | None, item) -> tuple[str, dict] | None:
    """Sacar de una relación un producto que Valentina había dado por el mismo
    («ia»: viendo las dos fotos; «revisar»: sin poder verlas) es decirle que no
    era: «no_es_el_mismo». Lo demás (por código, por parecido, a mano, la
    ficha) no lo había dicho ella: None. Pura."""
    if not getattr(item, "relacion_id", None) or item.como not in ("ia", "revisar"):
        return None
    return ("no_es_el_mismo", {
        "ti": ti_nombre, "tienda": item.tienda, "producto": item.nombre,
        "valentina_dijo": _lo_que_dijo(True, sin_las_fotos=item.como == "revisar"),
        "accion": "lo sacó de la relación",
    })


# «Es el mismo» en un par «para revisar» (02/01/2027): lo confirmó una persona.
COMO_CONFIRMADO_POR_PERSONA = "a_mano"


def se_puede_confirmar(item) -> bool:
    """Si un par de una relación está «para revisar» (puede ser el mismo producto, pero nadie lo confirmó): solo
    esos llevan «Es el mismo». Pura."""
    return bool(getattr(item, "relacion_id", None)) and item.como == "revisar"


async def confirmar_par(db, ti_sku: str, item) -> None:
    """Una persona dijo «Es el mismo» en un par «para revisar»: queda confirmado por ella en la lista («a mano»,
    como lo que elige en «Buscar gemelos») y en la ficha (app/services/fichas.py: «persona», que ninguna corrida
    pisa; la fila «para revisar» que dejó «Buscar pares» sube a confirmada). No hace commit."""
    from app.services import fichas

    item.como = COMO_CONFIRMADO_POR_PERSONA
    fila = fichas.fila_de(ti_sku, {**item_como_dict(item), "coincidencia": item.coincidencia}, "persona")
    if fila:
        await fichas.anotar(db, [fila])


async def guardar_relacion(
    db, lista, ti_producto: Producto, *, productos: list[dict] = (), item_ids: list[int] = (),
    como_por_item: dict[int, str] | None = None, user_id: int | None = None, por_persona: bool = False,
    cantidad: float | None = None, a_la_ficha: bool = True,
):
    """Guarda (o completa) la relación del producto de Tienda en la `lista`:
    los `productos` de las otras cadenas entran como ítems de la lista (si ya
    estaban, se les pone la relación) y los `item_ids` de la lista se suman
    tal cual. La lista pasa a ser «relacionada». Devuelve la relación.

    Con `cantidad`, esas son las unidades del producto en el surtido de la
    lista; sin ella, la relación nueva va con 1 y la que ya estaba queda como
    estaba.

    También quedan en la ficha (app/services/fichas.py), con cómo se
    confirmaron: «persona» si los eligió una persona (`por_persona`). Sin
    `a_la_ficha` no: un parecido de «Mi surtido» (otra marca u otro envase)
    no es el mismo producto.

    «Cargar relaciones (archivo)» hace lo mismo para miles de SKU, en lote
    (app/services/carga_de_relaciones.py): una regla que cambie acá cambia
    allá también (tests/test_carga_de_relaciones.py compara las dos)."""
    from app.services import fichas
    from sqlalchemy import select

    from app.models.relacion import Relacion
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial

    rel = (await db.execute(
        select(Relacion).where(Relacion.watchlist_id == lista.id, Relacion.ti_sku == ti_producto.sku)
    )).scalar_one_or_none()
    if rel is None:
        rel = Relacion(watchlist_id=lista.id, ti_sku=ti_producto.sku, ti_nombre=ti_producto.nombre[:300],
                       creado_por_id=user_id)
        db.add(rel)
    if cantidad is not None:
        rel.cantidad = cantidad
    _ti_a_relacion(rel, ti_producto)
    await db.flush()

    ti = ti_como_dict(ti_producto)
    existentes = list((await db.execute(
        select(WatchlistItem).where(WatchlistItem.watchlist_id == lista.id)
    )).scalars().all())
    pedidos = set(item_ids)
    para_ficha: list[dict | None] = []
    for it in existentes:
        if it.id in pedidos:
            it.relacion_id = rel.id
            it.coincidencia = puntaje(ti, item_como_dict(it))["total"]
            it.como = (como_por_item or {}).get(it.id) or it.como or "a_mano"
            para_ficha.append(fichas.fila_de(ti_producto.sku, {**item_como_dict(it), "coincidencia": it.coincidencia},
                                             "persona" if por_persona else it.como))

    nuevos = []
    for p in productos:
        como = p.get("como") if p.get("como") in COMO_VALIDOS else "a_mano"
        coincidencia = puntaje(ti, {**p, "por_codigo": como == "codigo"})["total"]
        imagen = p.get("imagen") if _es_link_web(p.get("imagen")) and len(p["imagen"]) <= 500 else None
        foto = _foto_distinta(p.get("foto"))
        para_ficha.append(fichas.fila_de(ti_producto.sku, {**p, "coincidencia": coincidencia},
                                         "persona" if por_persona else como))
        ya = next((it for it in existentes if _mismo_item(it, p)), None)
        if ya:
            ya.relacion_id, ya.coincidencia, ya.como = rel.id, coincidencia, como
            ya.imagen = imagen or ya.imagen
            ya.foto_distinta = foto if foto is not None else ya.foto_distinta
            continue
        it = WatchlistItem(
            watchlist_id=lista.id, tienda=p["tienda"][:50], sku=_corto(p.get("sku"), 120), nombre=p["nombre"][:300],
            termino_busqueda=(p.get("termino") or p["nombre"])[:200], url=p["url"][:500],
            precio_actual=p.get("precio"), moneda=(p.get("moneda") or "UYU")[:10],
            sucursal_id=_corto(p.get("sucursal_id"), 50), sucursal_nombre=_corto(p.get("sucursal_nombre"), 200),
            precio_lista=p.get("precio_lista") if (p.get("precio_lista") or 0) > (p.get("precio") or 0) else None,
            barcode=_corto(p.get("barcode"), 40), relacion_id=rel.id, coincidencia=coincidencia, como=como,
            imagen=imagen, foto_distinta=foto,
        )
        db.add(it)
        existentes.append(it)
        nuevos.append(it)
    await db.flush()
    # El precio del día en que se relacionó: así, desde el primer cambio, se
    # ve de cuánto a cuánto pasó.
    # Sin precio («No está cargado en esta sucursal»), todavía no hay historial.
    for it in nuevos:
        if it.precio_actual is not None:
            db.add(WatchlistPrecioHistorial(watchlist_item_id=it.id, precio=it.precio_actual, moneda=it.moneda,
                                            sucursal_id=it.sucursal_id))
    if a_la_ficha:
        await fichas.anotar(db, para_ficha)
    lista.tipo = "relacionada"
    return rel


# ── La sucursal de referencia de una lista ──────────────────────────────────

PARALELO_SUCURSAL = 8   # pedidos a la vez al pasar una lista a otra sucursal


async def _precio_en(tienda: str, sku, nombre: str, termino: str | None, sucursal_id: str, moneda: str | None):
    from app.services import precio_por_sucursal as pps

    return await asyncio.wait_for(asyncio.to_thread(
        pps.precio_en_sucursal, tienda=tienda, sku=str(sku or ""), nombre=nombre, termino=termino or nombre,
        sucursal_id=sucursal_id, moneda=moneda or "UYU",
    ), timeout=25)


async def _con_reintento(funcion, *args):
    """Una vez más si la cadena no contestó; si tampoco, la excepción."""
    try:
        return await funcion(*args)
    except ValueError:
        raise
    except Exception:
        return await funcion(*args)


async def ajustar_a_referencia(productos: list[dict], referencias: dict | None) -> list[dict]:
    """Los productos que entran a una lista (carga del archivo, gemelos,
    «Relacionar con Tienda»), en la sucursal de referencia de la lista: los
    que vienen de otra se piden en la de la lista. Sin precio si no está
    cargado ahí. Levanta la excepción de la cadena si no contestó."""
    from app.services import precio_por_sucursal as pps

    sem = asyncio.Semaphore(PARALELO_SUCURSAL)

    async def uno(p: dict) -> dict:
        ref = pps.referencia_de(p.get("tienda") or "", referencias)
        if ref is None or str(p.get("sucursal_id") or "") == ref:
            return p
        async with sem:
            valor = await _con_reintento(_precio_en, p["tienda"], p.get("sku"), p["nombre"], p.get("termino"),
                                         ref, p.get("moneda"))
        # La moneda viaja con el precio: el de la sucursal de la lista puede
        # venir en otra (antes quedaba la de la sucursal donde se encontró).
        return {**p, "sucursal_id": ref, "sucursal_nombre": pps.nombre_de_sucursal(p["tienda"], ref),
                "url": pps.url_en_sucursal(p.get("url"), ref),
                "precio": valor["precio"] if valor else None,
                "precio_lista": valor.get("precio_lista") if valor else None,
                "moneda": (valor.get("moneda") if valor else None) or p.get("moneda") or "UYU"}

    return list(await asyncio.gather(*(uno(p) for p in productos)))


async def cambiar_sucursal_referencia(db, lista, tienda: str, sucursal_id: str) -> dict:
    """Pasa todos los productos de `tienda` de la lista a otra sucursal de
    referencia (Ivan, 03/12/2026), con el precio de ahí. No es un cambio de
    precio: sin aviso y sin «antes» (el historial guarda de qué sucursal es
    cada precio). El que no está cargado en la nueva queda sin precio. Si la
    cadena no contesta, no cambia nada (levanta la excepción). El chequeo
    diario sigue item.sucursal_id: desde ya, la nueva."""
    from datetime import datetime, timezone

    from sqlalchemy import select

    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from app.services import precio_por_sucursal as pps

    items = list((await db.execute(
        select(WatchlistItem).where(WatchlistItem.watchlist_id == lista.id, WatchlistItem.tienda == tienda)
        .order_by(WatchlistItem.id)
    )).scalars().all())
    a_mover = [it for it in items if str(it.sucursal_id or "") != sucursal_id]
    sem = asyncio.Semaphore(PARALELO_SUCURSAL)

    async def precio(it):
        async with sem:
            return await _con_reintento(_precio_en, tienda, it.sku, it.nombre, it.termino_busqueda, sucursal_id,
                                        it.moneda)

    valores = await asyncio.gather(*(precio(it) for it in a_mover))
    nombre = pps.nombre_de_sucursal(tienda, sucursal_id)
    ahora = datetime.now(timezone.utc)
    sin_cargar = 0
    for it, valor in zip(a_mover, valores):
        it.sucursal_id, it.sucursal_nombre = sucursal_id, (nombre or "")[:200]
        it.url = (pps.url_en_sucursal(it.url, sucursal_id) or it.url)[:500]
        it.ultimo_chequeo = ahora
        if valor and valor.get("precio"):
            it.precio_actual = valor["precio"]
            lista_ = valor.get("precio_lista")
            it.precio_lista = lista_ if lista_ and lista_ > valor["precio"] else None
            it.moneda = (valor.get("moneda") or it.moneda)[:10]
            db.add(WatchlistPrecioHistorial(watchlist_item_id=it.id, precio=it.precio_actual, moneda=it.moneda,
                                            sucursal_id=sucursal_id))
        else:
            it.precio_actual, it.precio_lista = None, None
            sin_cargar += 1
    lista.sucursales_referencia = {**(lista.sucursales_referencia or {}), tienda: sucursal_id}
    return {"tienda": tienda, "sucursal_id": sucursal_id, "sucursal_nombre": nombre,
            "productos": len(items), "movidos": len(a_mover), "sin_cargar": sin_cargar}


# ── Una lista entera ─────────────────────────────────────────────────────────

def _seguro_sin_ia(opciones: list[tuple[Producto, dict]]) -> bool:
    """El primero es el mismo sin preguntar: mismo código de barras, mismo
    tamaño y misma marca (o no se sabe) y pasa SUGERIDO_SIN_IA."""
    if not opciones:
        return False
    detalle, total = opciones[0][1]["detalle"], opciones[0][1]["total"]
    return (detalle.get("codigo") is True and detalle.get("tamano") is not False
            and detalle.get("marca") is not False and total >= SUGERIDO_SIN_IA)


async def relacionar_lista(db, lista, cat: Catalogo, *, usar_ia: bool, user_id: int | None = None) -> dict:
    """«Valentina, relacioná esta lista con los productos de Tienda»: para
    cada producto de la lista que todavía no tiene par (hasta
    TOPE_ITEMS_LISTA), el mismo de Tienda Inglesa. Primero por el código de
    barras (si todo lo demás coincide); el resto se lo pregunta a Valentina
    de a TANDA_LISTA, con los productos de Tienda más parecidos de cada uno.
    Los que caen en el mismo producto de Tienda quedan en la misma relación.
    Antes que nada, la ficha (app/services/fichas.py)."""
    from sqlalchemy import select

    from app.models.watchlist_item import WatchlistItem
    from app.services import fichas

    sueltos = list((await db.execute(
        select(WatchlistItem).where(WatchlistItem.watchlist_id == lista.id, WatchlistItem.relacion_id.is_(None))
        .order_by(WatchlistItem.id)
    )).scalars().all())
    tanda_total, quedan = sueltos[:TOPE_ITEMS_LISTA], max(0, len(sueltos) - TOPE_ITEMS_LISTA)
    productos = [item_como_dict(it) for it in tanda_total]
    # Primero la ficha: si el número del producto en su cadena ya está
    # relacionado con un SKU de Tienda, es ese, sin buscar ni preguntar.
    de_ficha = await fichas.skus_de(db, [(p["tienda"], p.get("sku")) for p in productos])
    elegidos: dict[int, tuple[str, str]] = {}  # índice → (sku de Tienda, cómo)
    for i, p in enumerate(productos):
        f = de_ficha.get((p["tienda"], (p.get("sku") or "").strip()))
        if f and f.ti_sku in cat.por_sku:
            elegidos[i] = (f.ti_sku, "ficha")
    opciones = await asyncio.to_thread(
        lambda: [[] if i in elegidos else opciones_ti(cat, p) for i, p in enumerate(productos)]
    )

    preguntar: list[int] = []
    for i, ops in enumerate(opciones):
        if i in elegidos:
            continue
        if _seguro_sin_ia(ops):
            elegidos[i] = (ops[0][0].sku, "codigo")
        elif ops:
            preguntar.append(i)

    usage: list[dict] = []
    ia = "sin_permiso" if not usar_ia else ("usada" if preguntar else "no_hizo_falta")
    for desde in range(0, len(preguntar), TANDA_LISTA):
        tanda = preguntar[desde:desde + TANDA_LISTA]
        respuesta = None
        if usar_ia:
            respuesta, u = await elegir_ti_con_valentina(
                [productos[i] for i in tanda], [[p for p, _ in opciones[i]] for i in tanda], db=db, user_id=user_id,
            )
            usage += u
            if respuesta is None:
                ia = "fallo"
        for n, i in enumerate(tanda):
            if respuesta is not None:
                if respuesta[n]:
                    elegidos[i] = (respuesta[n], "ia")
            else:
                p = elegir_ti_sin_ia(opciones[i])
                if p:
                    elegidos[i] = (p.sku, "parecido")

    por_sku: dict[str, list[int]] = {}
    for i, (sku, _) in elegidos.items():
        por_sku.setdefault(sku, []).append(i)
    codigos = []
    for sku, indices in por_sku.items():
        if sku not in cat.por_sku:
            continue
        rel = await guardar_relacion(
            db, lista, cat.por_sku[sku], item_ids=[tanda_total[i].id for i in indices],
            como_por_item={tanda_total[i].id: elegidos[i][1] for i in indices}, user_id=user_id,
        )
        codigos.append(rel.codigo)
    sin_par = [tanda_total[i].nombre for i in range(len(tanda_total)) if i not in elegidos]
    return {
        "relacionados": len(elegidos), "relaciones": codigos, "sin_par": sin_par[:30],
        "cantidad_sin_par": len(sin_par), "quedan": quedan, "ia": ia, "usage_items": usage,
    }


# ── Las fotos de una relación ────────────────────────────────────────────────

async def revisar_fotos(db, rel, items: list, *, user_id: int | None = None) -> tuple[list[dict], str, list[dict]]:
    """Valentina compara la foto de Tienda con la de cada producto de la
    relación (las que falten se buscan): marca las que son otra foto (para
    reclamarle al proveedor) y avisa si alguno no le parece el mismo.
    Devuelve ([{id, mismo, foto, por_que}], estado de la IA, usage)."""
    items = items[:TOPE_FOTOS_IA]
    faltan = [it for it in items if not it.imagen]
    links = await asyncio.gather(*(foto_de_publicacion(it.url, it.sku, it.nombre) for it in faltan))
    for it, link in zip(faltan, links):
        it.imagen = link
    fotos = await asyncio.gather(
        miniatura_de(url_de_foto(rel.ti_foto, FOTO_TI_PARA_IA), _UA_TIENDA),
        *(miniatura_para_ver(it.imagen) for it in items),
    )
    ti = {"nombre": rel.ti_nombre, "marca": rel.ti_marca, "barcode": rel.ti_gtin, "precio": rel.ti_precio,
          "oferta": rel.ti_oferta, "moneda": rel.ti_moneda}
    # La misma publicación con la misma foto (Disco, Devoto y Géant comparten
    # la de GDU) va una sola vez: menos fotos, menos costo y menos confusión.
    unicos: dict[tuple, int] = {}
    for i, it in enumerate(items):
        unicos.setdefault((_clave_publicacion(item_como_dict(it)), it.imagen), i)
    orden = list(unicos.values())
    veredictos, usage = await mirar_con_valentina(
        ti, fotos[0], [item_como_dict(items[i]) for i in orden], [fotos[1 + i] for i in orden],
        db=db, user_id=user_id,
    )
    if veredictos is None:
        return [], "fallo", usage
    de_cada = {i: veredictos.get(k) for k, i in enumerate(orden)}
    salida = []
    for i, it in enumerate(items):
        v = de_cada.get(unicos[(_clave_publicacion(item_como_dict(it)), it.imagen)])
        if not v:
            continue
        it.foto_distinta = _foto_distinta(v["foto"])
        salida.append({"id": it.id, **v})
    return salida, "usada", usage


# ── Lo que lee la pantalla ───────────────────────────────────────────────────

def relacion_como_json(rel, cat: Catalogo | None = None) -> dict:
    """La relación para la pantalla: lo guardado de Tienda Inglesa o, si el
    catálogo ya está en memoria, el precio de hoy. `rel` puede ser la
    Relacion o una fila con sus columnas (relaciones_de)."""
    from app.models.relacion import codigo_de_relacion

    p = cat.por_sku.get(rel.ti_sku) if cat else None
    return {
        "id": rel.id, "codigo": codigo_de_relacion(rel.id), "watchlist_id": rel.watchlist_id, "ti_sku": rel.ti_sku,
        "ti_nombre": p.nombre if p else rel.ti_nombre,
        "ti_marca": p.marca if p else rel.ti_marca,
        "ti_moneda": (p.moneda if p else rel.ti_moneda) or "UYU",
        "ti_precio": p.precio if p else rel.ti_precio,
        "ti_oferta": p.oferta if p else rel.ti_oferta,
        "ti_foto": url_de_foto(p.foto if p else rel.ti_foto, FOTO_CHICA),
        "ti_gtin": p.gtin if p else rel.ti_gtin,
        # Unidades en el surtido de la lista («¿Dónde conviene comprar esta lista?»).
        "cantidad": rel.cantidad if rel.cantidad is not None else 1.0,
        "created_at": rel.created_at.isoformat() if rel.created_at else None,
        "ultimo_chequeo": rel.ultimo_chequeo.isoformat() if rel.ultimo_chequeo else None,
    }


_COLUMNAS_RELACION = (
    "id", "watchlist_id", "ti_sku", "ti_nombre", "ti_marca", "ti_moneda", "ti_precio", "ti_oferta", "ti_foto",
    "ti_gtin", "cantidad", "created_at", "ultimo_chequeo",
)
_FilaRelacion = namedtuple("_FilaRelacion", _COLUMNAS_RELACION)


async def relaciones_de(db, watchlist_ids: list[int]) -> dict[int, list[dict]]:
    """Las relaciones de esas listas, como las lee la pantalla. Se leen las
    columnas y cada fila como una tupla con nombre, no los objetos: con 10.000
    relaciones en una lista, de ~700 a ~150 ms (Ivan, 09/12/2026: «velocidad
    primero»)."""
    from sqlalchemy import select

    from app.models.relacion import Relacion
    from app.services.productos_ti import catalogo_si_esta

    if not watchlist_ids:
        return {}
    cat = catalogo_si_esta()
    filas = (await db.execute(
        select(*[Relacion.__table__.c[nombre] for nombre in _COLUMNAS_RELACION])
        .where(Relacion.watchlist_id.in_(watchlist_ids)).order_by(Relacion.id)
    )).tuples().all()
    salida: dict[int, list[dict]] = {}
    for rel in map(_FilaRelacion._make, filas):
        salida.setdefault(rel.watchlist_id, []).append(relacion_como_json(rel, cat))
    return salida


async def ultimos_dos_precios(db, *condiciones) -> dict[int, tuple]:
    """De cada ítem que cumple `condiciones` (sobre WatchlistItem o el
    historial) y tiene al menos dos precios en la sucursal que sigue hoy: el
    precio y la moneda de antes del último cambio, y desde cuándo rige el de
    ahora. Solo los de esa sucursal: si la lista cambió de sucursal de
    referencia, el de la otra no es un «antes». La base devuelve una fila por
    ítem con cambios, no dos por cada ítem."""
    from sqlalchemy import func, select

    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial as H

    orden = func.row_number().over(partition_by=H.watchlist_item_id, order_by=(H.checked_at.desc(), H.id.desc()))
    sub = select(H.watchlist_item_id.label("item"), H.precio, H.moneda, H.checked_at, orden.label("n")).join(
        WatchlistItem, WatchlistItem.id == H.watchlist_item_id
    ).where(H.sucursal_id.is_not_distinct_from(WatchlistItem.sucursal_id), *condiciones).subquery()
    filas = await db.execute(
        select(
            sub.c.item,
            func.max(sub.c.precio).filter(sub.c.n == 2),
            func.max(sub.c.moneda).filter(sub.c.n == 2),
            func.max(sub.c.checked_at).filter(sub.c.n == 1),
        ).where(sub.c.n <= 2).group_by(sub.c.item).having(func.count() == 2)
    )
    return {item: (precio, moneda, desde) for item, precio, moneda, desde in filas.tuples()}


def _como_antes(precio, moneda, desde) -> dict:
    return {"precio": precio, "moneda": moneda, "desde": desde.isoformat() if desde else None}


async def precios_anteriores(db, item_ids: list[int]) -> dict[int, dict]:
    """El precio de antes del último cambio de cada ítem (de su historial),
    para ver «de cuánto a cuánto». Para pocos ítems (los de una relación):
    los de listas enteras, con precios_anteriores_de_listas."""
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial as H

    if not item_ids:
        return {}
    return {i: _como_antes(*v) for i, v in (await ultimos_dos_precios(db, H.watchlist_item_id.in_(item_ids))).items()}


async def precios_anteriores_de_listas(db, watchlist_ids: list[int]) -> dict[int, dict]:
    """Lo mismo, para todos los ítems de esas listas: se filtra por la lista y
    no se manda un número por ítem (con 25.000 ítems eran 25.000 parámetros, y
    Postgres acepta hasta 32.767 en una consulta)."""
    from app.models.watchlist_item import WatchlistItem

    if not watchlist_ids:
        return {}
    return {i: _como_antes(*v) for i, v in
            (await ultimos_dos_precios(db, WatchlistItem.watchlist_id.in_(watchlist_ids))).items()}


# ── El chequeo diario ────────────────────────────────────────────────────────

async def poner_al_dia_ti(db) -> int:
    """Pone al día los datos de Tienda Inglesa de las relaciones de listas
    activas (precio, oferta, nombre, foto) con el catálogo del feed. Lo
    llama el chequeo diario de las listas, después de chequear las otras
    cadenas. Devuelve cuántas relaciones miró."""
    from datetime import datetime, timezone

    from sqlalchemy import select

    from app.models.relacion import Relacion
    from app.models.watchlist import Watchlist
    from app.services import productos_ti

    relaciones = list((await db.execute(
        select(Relacion).join(Watchlist, Watchlist.id == Relacion.watchlist_id).where(Watchlist.estado == "activa")
    )).scalars().all())
    if not relaciones:
        return 0
    cat = await productos_ti.catalogo()
    ahora = datetime.now(timezone.utc)
    for rel in relaciones:
        p = cat.por_sku.get(rel.ti_sku)
        if p:
            _ti_a_relacion(rel, p)
        rel.ultimo_chequeo = ahora
    await db.commit()
    return len(relaciones)
