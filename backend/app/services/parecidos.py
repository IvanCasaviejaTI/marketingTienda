"""«Buscar parecido» en «Mi surtido» (Ivan, 09/12/2026): cuando a una cadena
le falta un producto del surtido, buscar en esa cadena uno que sirva igual.

En la lista grande de relacionadas el par tiene que ser el MISMO producto;
el surtido es una canasta: vale un equivalente de otra marca u otro envase,
que el panel compara por kilo o por litro (frontend/lib/precios/tamano.ts).

- Se busca con el nombre genérico del producto de Tienda, sin la marca ni el
  tamaño: «Suprema de Pollo GRANJA TRES ARROYOS (kg)» → «suprema de pollo».
  Con la búsqueda en vivo de siempre (la de «Buscar gemelos» y Buscar
  precios), en esa cadena sola; si trae pocos, también con menos palabras.
- Hasta TOPE_OPCIONES opciones, primero las que tienen precio en la sucursal
  de referencia de la lista y, entre esas, las de nombre más parecido. Las
  que la lista ya tiene para ese producto no se ofrecen.
- La que elige la persona se guarda como cualquier par («a mano»), pero NO
  va a la ficha de cadenas: la ficha dice qué producto de la cadena ES el de
  Tienda, y un parecido no lo es (ver GuardarRequest.parecido).
"""
from __future__ import annotations

import asyncio
import logging
import re
import unicodedata

from app.services.mismo_producto import cadena_de, parecido

log = logging.getLogger(__name__)

TOPE_OPCIONES = 6
PALABRAS = 3                 # palabras que dicen qué es («suprema de pollo», «yogur bebible light»)
TOPE_FOTO_SEG = 15
# Lo que no dice qué es el producto.
_VACIAS = {"de", "del", "la", "las", "el", "los", "con", "sin", "en", "y", "a", "al", "para", "por", "x"}
_UNIDADES = {"g", "gr", "grs", "kg", "kgs", "ml", "cc", "cl", "l", "lt", "lts", "un", "u", "und", "unid", "unidades",
             "ud", "uds", "pack", "aprox", "litro", "litros", "kilo", "kilos", "gramos"}


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def nombre_generico(nombre: str, marca: str | None = None, palabras: int = PALABRAS) -> str:
    """Lo que es el producto, sin la marca ni el tamaño, en minúsculas:
    «Suprema de Pollo GRANJA TRES ARROYOS (kg)» → «suprema de pollo». La
    marca es la de Tienda y lo que el nombre escribe en mayúsculas (así
    escribe Tienda las marcas). Hasta `palabras` palabras que dicen algo
    (las «de», «sin»… del medio quedan: «queso magro sin sal»)."""
    texto = re.sub(r"\([^)]*\)", " ", nombre or "")
    de_la_marca = set(_sin_tildes(marca or "").lower().split())
    salida: list[str] = []
    dicen = 0
    for crudo in re.findall(r"[^\W\d_]+|\d+(?:[.,]\d+)?", texto):
        letras = [c for c in crudo if c.isalpha()]
        palabra = _sin_tildes(crudo).lower()
        if len(letras) >= 2 and all(c.isupper() for c in letras):
            continue   # en mayúsculas: la marca
        if palabra in de_la_marca or palabra in _UNIDADES or palabra[0].isdigit():
            continue
        if palabra in _VACIAS:
            if salida:
                salida.append(palabra)
            continue
        if dicen == palabras:
            break
        salida.append(palabra)
        dicen += 1
    while salida and salida[-1] in _VACIAS:
        salida.pop()
    return " ".join(salida)


def consultas_de(nombre: str, marca: str | None) -> list[str]:
    """Con qué buscar: el nombre genérico y, por si trae poco, con dos
    palabras («leche ultrapasteurizada descremada», «leche ultrapasteurizada»)."""
    return list(dict.fromkeys(c for c in (nombre_generico(nombre, marca), nombre_generico(nombre, marca, 2)) if c))


async def buscar_parecidos(*, ti_nombre: str, ti_marca: str | None, tienda: str, referencias: dict | None,
                           ya_estan: set[str], buscar=None, foto=None) -> dict:
    """Hasta TOPE_OPCIONES productos de `tienda` parecidos al de Tienda, con
    el precio de la sucursal de referencia de la lista (`referencias`), su
    foto y con qué se buscó. `ya_estan`: los números de los productos de esa
    cadena que la lista ya tiene para ese producto de Tienda. Levanta la
    excepción de la cadena si no contestó en ninguna búsqueda."""
    from app.services import relacionados as rel_svc

    buscar = buscar or rel_svc.buscar_en_una
    foto = foto or rel_svc.foto_de_publicacion
    consultas = consultas_de(ti_nombre, ti_marca)
    filas: list[tuple[str, dict]] = []
    fallo: Exception | None = None
    for termino in consultas:
        try:
            filas += [(termino, it) for it in await buscar(termino, cadena_de(tienda)) if it.get("tienda") == tienda]
        except Exception as exc:   # no contestó: se prueba con la otra
            fallo = exc
            log.warning("parecidos: «%s» en %s — %s", termino, tienda, exc)
        if len({(it.get("sku") or it.get("nombre")) for _, it in filas}) >= TOPE_OPCIONES:
            break
    if not filas and fallo is not None:
        raise fallo
    generico = consultas[0] if consultas else ""
    candidatos = [c for c in rel_svc.agrupar(filas, referencias).values() if str(c.get("sku") or "") not in ya_estan]
    candidatos.sort(key=lambda c: (c.get("precio") is None, -parecido(generico, c["nombre"]), c["nombre"]))
    elegidos = candidatos[:TOPE_OPCIONES]

    async def con_foto(c: dict) -> dict:
        try:
            imagen = await asyncio.wait_for(foto(c.get("url"), c.get("sku"), c.get("nombre")), timeout=TOPE_FOTO_SEG)
        except Exception:
            imagen = None
        return {k: c.get(k) for k in ("tienda", "nombre", "precio", "precio_lista", "moneda", "sku", "barcode", "marca",
                                       "url", "sucursal_id", "sucursal_nombre", "termino")} | {"imagen": imagen}

    return {"termino": generico, "opciones": list(await asyncio.gather(*(con_foto(c) for c in elegidos)))}
