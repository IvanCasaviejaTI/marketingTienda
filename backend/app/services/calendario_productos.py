"""El Excel de productos de una acción del calendario (30/12/2026): leerlo y dejarlo listo para cruzar por SKU.

Ivan: «subir ese Excel (…) con SKU, descripción, precio de oferta y precio regular». Se busca la fila de títulos en las
primeras filas de cada hoja y se toma la primera hoja que tiene una columna de SKU. Lo único que no puede faltar es el
SKU: si falta otra columna, la lista se guarda igual y se dice cuál faltó. El SKU se guarda como lo normaliza el catálogo
de Tienda Inglesa (sin ceros adelante), así un «000123» del Excel y un «123» del ticket son el mismo producto.

`skus_de_las_acciones` es lo que usa el cruce con los tickets de los clientes VIP cuando traigan el SKU
(clientes_vip_alertas_reglas.parte_en_acciones): qué parte de lo que compraron eran productos de cada acción. Eso dice que
compraron productos que estaban en la acción, no que hayan comprado por ella.
"""
from __future__ import annotations

import io
import math
import re
import unicodedata
import zipfile
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendario import CalendarioBarra
from app.models.calendario_productos import CalendarioProductos
from app.services.productos_ti import normalizar_sku

MB = 1024 * 1024
MAX_BYTES = 5 * MB
MAX_ABIERTO = 25 * MB          # lo que ocupa el Excel descomprimido
MAX_PRODUCTOS = 5_000
MAX_FILAS = 20_000
FILAS_DE_TITULOS = 15          # hasta dónde se busca la fila de títulos
MAX_DESCRIPCION = 200

CAMPOS = {"descripcion": "la descripción", "oferta": "el precio de oferta", "regular": "el precio regular"}
_SKU = {"sku", "skus", "codigo", "cod", "codigo sku", "cod sku", "codigo de articulo", "codigo articulo", "cod articulo",
        "codigo de producto", "codigo producto", "cod producto", "codigo interno", "plu", "id producto", "id articulo"}
_DESCRIPCION = {"descripcion", "producto", "articulo", "nombre", "detalle", "nombre del producto", "nombre producto"}
_OFERTA = {"oferta", "promo", "precio de oferta", "precio oferta", "precio promo", "precio promocional", "precio final"}
_REGULAR = {"regular", "precio regular", "precio normal", "precio de lista", "precio lista", "precio anterior",
            "precio antes", "precio sin oferta", "precio sin descuento", "precio"}


class ExcelInvalido(ValueError):
    """No se pudo leer: el mensaje dice qué hacer."""


def _titulo(v) -> str:
    s = unicodedata.normalize("NFKD", str(v if v is not None else "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def que_columna(v) -> str | None:
    """Qué es una columna por su título. Pura."""
    t = _titulo(v)
    if not t:
        return None
    for campo, nombres in (("sku", _SKU), ("descripcion", _DESCRIPCION), ("oferta", _OFERTA), ("regular", _REGULAR)):
        if t in nombres:
            return campo
    if "sku" in t.split():
        return "sku"
    if t.startswith("descripcion"):
        return "descripcion"
    if "precio" in t.split() or "pvp" in t.split():
        if any(p in t for p in ("oferta", "promo")):
            return "regular" if t.startswith(("precio sin", "precio antes")) else "oferta"
        if any(p in t for p in ("regular", "normal", "lista", "antes", "anterior")):
            return "regular"
    return None


def columnas(fila) -> dict[str, int]:
    """En qué columna está cada cosa, si esa fila es la de títulos (tiene el SKU y algo más); si no, {}. Una que diga «SKU»
    gana a un «Código», una que diga «Descripción» gana a un «Artículo», y con «Artículo» y «Descripción» sin otro
    código, el artículo es el SKU. Pura."""
    donde: dict[str, int] = {}
    firme: set[str] = set()
    articulo = None
    for k, v in enumerate(fila):
        campo, t = que_columna(v), _titulo(v)
        if campo is None:
            continue
        if t in ("articulo", "id articulo") and articulo is None:
            articulo = k
        manda = "sku" in t.split() if campo == "sku" else t.startswith("descripcion") if campo == "descripcion" else False
        if campo not in donde or (manda and campo not in firme):
            donde[campo] = k
            firme |= {campo} if manda else set()
    if "sku" not in donde and articulo is not None and donde.get("descripcion") not in (None, articulo):
        donde["sku"] = articulo
    return donde if "sku" in donde and len(donde) > 1 else {}


def leer_sku(v) -> str:
    """El SKU de una celda, normalizado («000123», 123 y 123.0 son «123»); «» si no hay. Pura."""
    if v is None or isinstance(v, bool):
        return ""
    if isinstance(v, float):
        if not math.isfinite(v):
            return ""
        v = int(v) if v == int(v) else v
    s = str(v).strip()
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".")[0]
    s = normalizar_sku(s)
    return s if len(s) <= 40 and any(c.isdigit() for c in s) else ""


def leer_precio(v) -> float | None:
    """El precio de una celda: un número, o un texto como «$ 1.299,50», «1.299» o «99,90». None si no es un precio. Pura."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        x = float(v)
    else:
        m = re.fullmatch(r"\D*(\d[\d.,]*)\D*", str(v))      # «2x1» no es un precio
        if not m:
            return None
        s = m.group(1).rstrip(".,")
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
        elif "," in s:
            s = s.replace(",", ".") if s.count(",") == 1 else s.replace(",", "")
        elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
            s = s.replace(".", "")                      # «1.299» es mil doscientos noventa y nueve
        try:
            x = float(s)
        except ValueError:
            return None
    return round(x, 2) if math.isfinite(x) and 0 < x < 10_000_000 else None


def _productos_de(filas) -> tuple[list[list], list[str]] | None:
    """(productos, avisos) de las filas de una hoja, o None si no tiene una columna de SKU. Pura."""
    donde: dict[str, int] = {}
    productos: list[list] = []
    vistos: set[str] = set()
    repetidos = sin_sku = 0
    for n, fila in enumerate(filas):
        if not donde:
            if n >= FILAS_DE_TITULOS:
                return None
            donde = columnas(fila)
            continue
        if n > MAX_FILAS:
            raise ExcelInvalido(f"El Excel tiene más de {MAX_FILAS} filas: dejá solo los productos de la acción.")

        def celda(campo: str):
            k = donde.get(campo)
            return fila[k] if k is not None and k < len(fila) else None
        sku = leer_sku(celda("sku"))
        if not sku:
            sin_sku += any(c not in (None, "") for c in fila)
            continue
        if sku in vistos:
            repetidos += 1
            continue
        vistos.add(sku)
        texto = " ".join(str(celda("descripcion") if celda("descripcion") is not None else "").split())[:MAX_DESCRIPCION]
        productos.append([sku, texto, leer_precio(celda("oferta")), leer_precio(celda("regular"))])
        if len(productos) > MAX_PRODUCTOS:
            raise ExcelInvalido(f"El Excel tiene más de {MAX_PRODUCTOS} productos: dejá solo los de la acción.")
    if not donde:
        return None
    avisos = []
    faltan = [CAMPOS[c] for c in CAMPOS if c not in donde]
    if faltan:
        avisos.append("El Excel no trae " + " ni ".join(faltan) + ".")
    if repetidos:
        avisos.append("Un SKU estaba repetido: quedó una vez." if repetidos == 1
                      else f"{repetidos} filas tenían un SKU repetido: cada producto quedó una vez.")
    if sin_sku:
        avisos.append("Una fila no tenía SKU y no se cargó." if sin_sku == 1
                      else f"{sin_sku} filas no tenían SKU y no se cargaron.")
    return productos, avisos


def leer_excel(datos: bytes) -> tuple[list[list], list[str]]:
    """(productos, avisos) de un .xlsx. ExcelInvalido con qué hacer si no se puede. Pura; se llama en un hilo."""
    import openpyxl  # noqa: PLC0415

    if len(datos) > MAX_BYTES:
        raise ExcelInvalido(f"El Excel pesa más de {MAX_BYTES // MB} MB: dejá solo la hoja con los productos.")
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_ABIERTO:
                raise ExcelInvalido("El Excel es demasiado grande: dejá solo la hoja con los productos.")
        libro = openpyxl.load_workbook(io.BytesIO(datos), read_only=True, data_only=True)
    except ExcelInvalido:
        raise
    except Exception as exc:  # noqa: BLE001 — cualquier archivo que no sea un Excel de verdad
        raise ExcelInvalido("No se pudo abrir. Tiene que ser un Excel (.xlsx) sin contraseña.") from exc
    try:
        for hoja in libro.worksheets:
            hoja.reset_dimensions()      # algunos programas anotan mal el tamaño de la hoja y se leía solo la columna A
            r = _productos_de(hoja.iter_rows(values_only=True))
            if r is None:
                continue
            if not r[0]:
                raise ExcelInvalido("La hoja tiene los títulos pero ningún producto con SKU.")
            return r
    except ExcelInvalido:
        raise
    except Exception as exc:  # noqa: BLE001 — una hoja rota por adentro
        raise ExcelInvalido("No se pudo leer el Excel. Abrilo, guardalo de nuevo como .xlsx y probá otra vez.") from exc
    finally:
        libro.close()
    raise ExcelInvalido("No encontré la columna SKU. La primera fila tiene que decir: SKU, Descripción, Precio de oferta y "
                        "Precio regular.")


async def skus_de_las_acciones(db: AsyncSession, desde: date, hasta: date, mundo: str = "tienda_inglesa") -> dict[str, dict]:
    """Las acciones con lista de productos que tocan esas fechas: id → {nombre, desde, hasta, skus}."""
    filas = (await db.execute(
        select(CalendarioBarra.id, CalendarioBarra.nombre, CalendarioBarra.desde, CalendarioBarra.hasta, CalendarioProductos.productos)
        .join(CalendarioProductos, CalendarioProductos.barra_id == CalendarioBarra.id)
        .where(CalendarioBarra.mundo == mundo, CalendarioBarra.desde <= hasta, CalendarioBarra.hasta >= desde)
        .order_by(CalendarioBarra.desde, CalendarioBarra.id)
    )).all()
    return {i: {"nombre": n, "desde": d, "hasta": h, "skus": {p[0] for p in productos}} for i, n, d, h, productos in filas}
