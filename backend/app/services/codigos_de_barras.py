"""Códigos de barras: el mismo número escrito de distintas formas.

Ivan (03/12/2026), «Solo este producto» en Buscar precios: el EAN de El
Dorado, el de GDU y el gtin del feed de Tienda Inglesa tienen que coincidir
aunque uno venga con ceros adelante (un UPC de 12 dígitos o un GTIN-14 son el
mismo número que el EAN-13 con uno o dos ceros más) o con espacios. Se
comparan solo los dígitos y sin los ceros de la izquierda.
"""

import re

_NO_DIGITOS = re.compile(r"\D+")

# Menos que esto no es un código de barras: El Dorado manda a veces un código
# de balanza de 4 cifras («7771» para la Coca Cola retornable) y el feed de
# Tienda Inglesa pone «1» cuando no tiene el código.
MINIMO_DIGITOS = 8


def normalizar_codigo(texto: object) -> str:
    """«07730197003661» → «7730197003661» · «7730197 003661» → igual · None → «»."""
    if texto is None:
        return ""
    return _NO_DIGITOS.sub("", str(texto)).lstrip("0")


def codigo_util(texto: object) -> str | None:
    """El código normalizado, o None si es tan corto que no sirve para comparar."""
    n = normalizar_codigo(texto)
    return n if len(n) >= MINIMO_DIGITOS else None


def es_gtin(texto: object) -> bool:
    """Si es un código de barras de verdad (EAN-8, UPC-12, EAN-13 o GTIN-14 con
    el dígito verificador bien) y no un número propio de la cadena: Ta-Ta, por
    ejemplo, manda en «gtin» un número suyo (1000049917) que no existe en
    ningún otro lado. Solo con un GTIN tiene sentido buscar en otras cadenas."""
    n = codigo_util(texto)
    if n is None or len(n) > 14:
        return False
    digitos = [int(c) for c in n.zfill(14)]
    # El verificador pesa 3 y 1 alternados desde la derecha; con 14 cifras,
    # las posiciones pares (desde 0) son las que pesan 3.
    suma = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(digitos[:-1]))
    return (10 - suma % 10) % 10 == digitos[-1]
