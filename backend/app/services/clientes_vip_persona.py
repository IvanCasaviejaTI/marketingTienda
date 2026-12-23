"""Clientes VIP, etapa 6, parte 1 (tarjeta #14): el sexo y la edad de cada cliente VIP. Puro: sin base y sin numpy
(lo usan la API, el trabajo de la etapa 2 y las pruebas).

- El sexo: F, M, X, Femenino, Masculino, Mujer, Hombre, Otro o vacío. Lo demás queda sin dato y se cuenta.
- El año de nacimiento: se guarda SOLO el año. El navegador ya manda el año (la fecha entera no sale de la PC de quien
  carga); el servidor acepta igual una fecha y la corta al año, por defensa.
- La edad es la que cumple en el año del mes que se mira (año del mes − año de nacimiento): como se guarda solo el año,
  quien todavía no cumplió figura con un año más, así que en el borde de un tramo puede errar en 1 año (va al pie).
  Una edad de menos de 16 o de más de 105 queda «sin dato» y se cuenta en la calidad («fechas raras»).
"""
from __future__ import annotations

import re
import unicodedata

# Los códigos (los mismos en la base, en el perfil del mes y en el cubo). 0: sin dato.
SIN_DATO = 0
SEXOS = ["Sin dato", "Femenino", "Masculino", "Otro"]
SEXO_SLUG = {"femenino": 1, "masculino": 2, "otro": 3}
SLUG_DE_SEXO = {v: k for k, v in SEXO_SLUG.items()}
# Cómo puede venir el sexo en el archivo (sin tildes y en minúsculas).
_SEXO = {"f": 1, "fem": 1, "femenino": 1, "mujer": 1, "femenina": 1,
         "m": 2, "masc": 2, "masculino": 2, "hombre": 2, "varon": 2,
         "x": 3, "o": 3, "otro": 3, "otra": 3, "no binario": 3, "nb": 3}

# Los tramos de edad: (slug, nombre, desde, hasta). El primero toma también a quien figura con 16 o 17 (va al pie).
TRAMOS = [("18_24", "18 a 24", 16, 24), ("25_34", "25 a 34", 25, 34), ("35_44", "35 a 44", 35, 44),
          ("45_54", "45 a 54", 45, 54), ("55_64", "55 a 64", 55, 64), ("65_74", "65 a 74", 65, 74),
          ("75_o_mas", "75 o más", 75, 105)]
NOMBRES_TRAMO = ["Sin dato"] + [t[1] for t in TRAMOS]
TRAMO_SLUG = {t[0]: i + 1 for i, t in enumerate(TRAMOS)}
SLUG_DE_TRAMO = {v: k for k, v in TRAMO_SLUG.items()}
EDAD_MINIMA, EDAD_MAXIMA = 16, 105
# Los años que se aceptan al cargar (lo de afuera es un error de tipeo: no se guarda y se cuenta).
ANIO_MINIMO, ANIO_MAXIMO = 1900, 2030

REGLA_EDAD = ("La edad es la que cumple en el año del mes que se mira (año del mes menos año de nacimiento): se guarda "
              "solo el año, así que quien todavía no cumplió figura con un año más y, en el borde de un tramo, puede "
              "errar en 1 año. «18 a 24» incluye a quien figura con 16 o 17. Menos de 16 o más de 105 años queda sin "
              "dato (fechas raras).")
ACA_VA = ("Acá va: falta el sexo y la fecha de nacimiento de cada cliente; los sube Fidelidad con «Sexo y edad» "
          "(en Cargar archivo).")


def _limpio(texto) -> str:
    sin = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return " ".join(sin.replace(".", " ").split())


def leer_sexo(valor) -> tuple[int | None, bool]:
    """(código o None, si se reconoció). Vacío: (None, True), sin dato pero no es un error; lo que no se reconoce:
    (None, False), se cuenta."""
    if valor is None:
        return None, True
    t = _limpio(valor)
    if not t:
        return None, True
    if t in _SEXO:
        return _SEXO[t], True
    if isinstance(valor, int) and valor in (1, 2, 3):
        return int(valor), True
    return None, False


_FECHA_ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})")
_FECHA_UY = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})")


def leer_anio(valor) -> tuple[int | None, bool]:
    """(año o None, si se leyó). Acepta el año solo (1980), una fecha AAAA-MM-DD (con hora o sin ella) o DD/MM/AAAA:
    de cualquier fecha se queda solo el año. Vacío: (None, True); lo que no se lee o un año fuera de 1900 a 2030:
    (None, False)."""
    if valor is None:
        return None, True
    if isinstance(valor, bool):
        return None, False
    if isinstance(valor, (int, float)):
        # NaN o infinito (un pedido armado a mano): no es un año (int() tiraría un error común).
        if isinstance(valor, float) and (valor != valor or valor in (float("inf"), float("-inf"))):
            return None, False
        if float(valor) != int(valor):
            return None, False
        a = int(valor)
        return (a, True) if ANIO_MINIMO <= a <= ANIO_MAXIMO else (None, False)
    t = str(valor).strip()
    if not t:
        return None, True
    if t.isdecimal() and len(t) == 4:
        a = int(t)
    else:
        m = _FECHA_ISO.match(t) or _FECHA_UY.match(t)
        if not m:
            return None, False
        a = int(m.group(1) if m.re is _FECHA_ISO else m.group(3))
    return (a, True) if ANIO_MINIMO <= a <= ANIO_MAXIMO else (None, False)


def edad(anio_nacimiento: int | None, anio: int) -> int | None:
    """La edad que cumple en `anio`, o None si no hay dato o da menos de 16 o más de 105 (fecha rara)."""
    if not anio_nacimiento:
        return None
    e = int(anio) - int(anio_nacimiento)
    return e if EDAD_MINIMA <= e <= EDAD_MAXIMA else None


def es_rara(anio_nacimiento: int | None, anio: int) -> bool:
    """Si hay año pero la edad da menos de 16 o más de 105."""
    return bool(anio_nacimiento) and edad(anio_nacimiento, anio) is None


def tramo(anio_nacimiento: int | None, anio: int) -> int:
    """El código del tramo (1 a 7) en `anio`, o 0 (sin dato)."""
    e = edad(anio_nacimiento, anio)
    if e is None:
        return SIN_DATO
    for i, (_s, _n, desde, hasta) in enumerate(TRAMOS):
        if desde <= e <= hasta:
            return i + 1
    return SIN_DATO


def tabla_de_tramos(anio: int) -> dict[int, int]:
    """año de nacimiento → código de tramo en `anio`, para los años posibles (así el trabajo lo aplica con numpy)."""
    return {a: tramo(a, anio) for a in range(ANIO_MINIMO, ANIO_MAXIMO + 1)}


def edad_aproximada(anio_nacimiento: int | None, anio: int) -> dict | None:
    """Para la ficha: la edad como rango (n−1 a n: no se sabe si ya cumplió este año) y el tramo de hoy. Nunca la
    fecha. None sin dato o con una fecha rara."""
    e = edad(anio_nacimiento, anio)
    if e is None:
        return None
    return {"desde": e - 1, "hasta": e, "texto": f"{e - 1} o {e} años", "tramo": NOMBRES_TRAMO[tramo(anio_nacimiento, anio)]}


def con_dato(n: int, de: int) -> str:
    """«con dato N de M»."""
    return f"con dato {n:,} de {de:,}".replace(",", ".")


def nombre_fuente(f: str | None) -> str | None:
    return {"a": "el archivo de Fidelidad", "s": "Salesforce"}.get(f or "")
