"""Formateo puro — sin I/O ni PPTX.

Quedaron solo tres funciones. Las constantes de layout (tamanos de fuente en
pt del precio, la descripcion y demas) y parse_combo vivian acá para el motor
de render viejo y la lógica de combos del generador; los dos se eliminaron en
08/2026 -- el motor respeta el PPTX tal cual y los combos los resuelve el
Convertidor (ver convertidor_variables.py).
"""
import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

# ---------------------------------------------------------------------------
# Precio
# ---------------------------------------------------------------------------

def fmt_price(value: Any) -> str:
    """Precio en formato uruguayo: "899", "1.234", "1.234,50".

    Se redondea a centavos ANTES de partir entero y decimales. Antes la parte
    entera se tomaba por truncamiento --int(value)-- y los decimales por
    redondeo --f"{value:.2f}"--, así que cuando el redondeo se llevaba uno, el
    entero no se enteraba: un precio de Excel salido de una fórmula
    (729 x 0,7 = 510.9999999999999) se imprimía **$510** en un cartel que
    tenía que decir **$511**. Se ve poco porque hace falta que el valor caiga
    justo debajo de un entero, pero cuando pasa es plata mal impresa.

    Se usa Decimal sobre la representación decimal del número, no float: en
    binario 0,1 + 0,2 no da 0,3 y el redondeo a mitad queda al azar.
    """
    if value is None:
        return "0"
    d = Decimal(str(float(value))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    signo = "-" if d < 0 else ""
    d = abs(d)
    entero = int(d)
    centavos = int((d - entero) * 100)
    ent_str = f"{entero:,}".replace(",", ".") if entero >= 1000 else str(entero)
    if centavos == 0:
        return signo + ent_str
    return f"{signo}{ent_str},{centavos:02d}"


# ---------------------------------------------------------------------------
# Cenefas: precios sin centavos
# ---------------------------------------------------------------------------
#
# Ivan (02/12/2026): en las cenefas, los precios oferta, regulares y los de las
# promos («Comprando 2, $69,50 la unidad») no llevan centavos. De ,00 a ,49 se
# redondea para abajo; de ,50 a ,99, para arriba. Es solo para las cenefas: la
# planilla de RRSS sigue usando fmt_price con centavos.

_PRECIO_CON_CENTAVOS = re.compile(r"(\$|U\$S)(\s?)(\d{1,3}(?:\.\d{3})+|\d+),(\d{1,2})(?!\d)")


def redondear_precio(value: Any) -> int:
    """El precio redondeado a entero: ,50 o más sube, ,49 o menos baja."""
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def fmt_precio_redondo(value: Any) -> str:
    """Como fmt_price, pero sin centavos: "899", "1.234" (1.233,50 -> "1.234")."""
    if value is None:
        return "0"
    entero = redondear_precio(value)
    signo = "-" if entero < 0 else ""
    entero = abs(entero)
    return signo + (f"{entero:,}".replace(",", ".") if entero >= 1000 else str(entero))


def redondear_entero_y_decimal(entero: str, decimal: str) -> tuple[str, str]:
    """Junta el entero y su columna de decimales en un precio sin centavos.

    ("39", ",50") -> ("40", ""); ("1.234", ",40") -> ("1.234", ""). Lo que no es
    un precio ("2x1", "6x5") pasa tal cual.
    """
    entero = (entero or "").strip()
    decimal = (decimal or "").strip()
    if not decimal:
        return entero, ""
    if not re.fullmatch(r"\d{1,3}(?:\.\d{3})+|\d+", entero):
        return entero, decimal
    digitos = decimal.lstrip(",").strip()
    if not digitos.isdigit():
        return entero, decimal
    valor = Decimal(entero.replace(".", "")) + Decimal("0." + digitos)
    return fmt_precio_redondo(valor), ""


def redondear_precios_en_texto(texto: str) -> str:
    """Los «$69,50» de un texto («Comprando 2, $69,50 la unidad.») pasan a «$70».

    Solo números detrás de «$» o «U$S»: un «1.35 L» o un «2,25 L» no es un precio.
    """
    if not texto or "," not in texto:
        return texto

    def cambio(m: re.Match) -> str:
        valor = Decimal(m.group(3).replace(".", "")) + Decimal("0." + m.group(4).ljust(2, "0"))
        return f"{m.group(1)}{m.group(2)}{fmt_precio_redondo(valor)}"

    return _PRECIO_CON_CENTAVOS.sub(cambio, texto)


def primer_redondeo_en_texto(texto: str) -> str | None:
    """El primer precio con centavos de un texto, como se va a redondear: «74,50 → 75».

    Lo usa la revisión previa para avisar que la cenefa va sin centavos (H-207).
    None si el texto no trae ninguno.
    """
    m = _PRECIO_CON_CENTAVOS.search(texto or "")
    if not m or not int(m.group(4)):
        return None
    valor = Decimal(m.group(3).replace(".", "")) + Decimal("0." + m.group(4).ljust(2, "0"))
    return f"{m.group(3)},{m.group(4).ljust(2, '0')} → {fmt_precio_redondo(valor)}"


def parse_price_raw(value: Any) -> float:
    """Convierte valor crudo a float. Soporta formatos europeos y strings con texto."""
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    m = re.match(r"^(\d[\d.,]*)", str(value).strip())
    if not m:
        return 0.0
    num_str = m.group(1)
    if "." in num_str and "," in num_str:
        num_str = num_str.replace(".", "").replace(",", ".")
    elif "," in num_str:
        num_str = num_str.replace(",", ".")
    try:
        return float(num_str)
    except ValueError:
        return 0.0


# ---------------------------------------------------------------------------
# Bold detection para marcas en ALL-CAPS
# ---------------------------------------------------------------------------

def split_caps(text: str) -> list[tuple[str, bool]]:
    """Divide texto en segmentos (texto, es_bold). Las palabras ALL-CAPS van en bold."""
    pattern = r"([A-Z]{2,}[A-Z0-9\-/]*(?:\s+[A-Z]{2,}[A-Z0-9\-/]*)*)"
    parts = re.split(pattern, text)
    result = []
    for part in parts:
        if not part:
            continue
        is_bold = bool(re.fullmatch(
            r"[A-Z]{2,}[A-Z0-9\-/]*(?:\s+[A-Z]{2,}[A-Z0-9\-/]*)*", part
        ))
        result.append((part, is_bold))
    return result
