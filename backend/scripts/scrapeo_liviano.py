"""El Excel LIVIANO de los precios de la competencia, para mandar por mail.

Ivan (01/12/2026) pidió que el Escuadrón Lechuza corra el scrapeo total todos
los lunes y le mande a pricing el resumen con un Excel adjunto. El Excel de
siempre (scrapeo_excel.py) tiene una fila por producto Y sucursal: Devoto sola
son casi 2 millones de filas, no entra en un mail. Este tiene UNA FILA POR
PRODUCTO Y CADENA, con el precio más común entre sus sucursales, el mínimo, el
máximo, el promedio y en cuántas sucursales está.

Además deja `resumen_semana.json`, con lo que el mail cuenta: cuántos productos
por cadena, el alcance (completo o parcial) y qué cadenas no se pudieron bajar.
Una cadena esperada sin su JSONL es una que falló esta vez: se dice, no se
esconde.

    python scripts/scrapeo_liviano.py --dir /tmp/scrapeo_total [--excel salida.xlsx]
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openpyxl import Workbook  # noqa: E402
from openpyxl.cell import WriteOnlyCell  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

from scrapeo_excel import (  # noqa: E402  (vive al lado)
    AZUL, GRIS, NOTA_ACTIVOS, NOTAS, _alcance, _hoja_cobertura, _leer, _limpiar,
)
from veredicto_scrapeo import CADENAS  # noqa: E402  (vive al lado)

log = logging.getLogger("scrapeo.liviano")

# Las cadenas que tiene que traer una corrida completa (el JSONL de cada una):
# las del veredicto, que son las de precios_de_la_semana.sh. GDU trae Disco,
# Devoto y Géant en un solo archivo. Botiga queda afuera a propósito (ver
# scrapeo_total.py).
ESPERADAS = list(CADENAS)

COLUMNAS = [
    ("Cadena", 12), ("SKU", 14), ("Código de barras", 17), ("Producto", 60), ("Marca", 18),
    ("Categoría", 24), ("Moneda", 8), ("Precio más común", 13), ("Precio mínimo", 12),
    ("Precio máximo", 12), ("Precio promedio", 12), ("Sucursales", 10), ("Link", 46),
]


def _numero(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def agrupar(registros) -> dict:
    """{(cadena, sku, moneda): producto} con los precios de todas sus sucursales.

    Cada registro del JSONL es un producto a UN precio, con cuántas sucursales
    lo tienen así: el promedio y el más común se pesan por sucursales. La
    moneda va en la clave: si unas sucursales lo dan en pesos y otras en
    dólares (una cotización que no se pudo leer deja el precio en pesos), son
    dos filas, nunca un promedio de pesos con dólares."""
    productos: dict = {}
    for reg in registros:
        precio = _numero(reg.get("precio"))
        if precio is None:
            continue
        moneda = reg.get("moneda") or "UYU"
        clave = (reg.get("cadena"), reg.get("sku"), moneda)
        p = productos.get(clave)
        if p is None:
            p = productos[clave] = {
                "cadena": reg.get("cadena"), "sku": reg.get("sku"), "barcode": reg.get("barcode"),
                "nombre": reg.get("nombre"), "marca": reg.get("marca"), "categoria": reg.get("categoria"),
                "moneda": moneda, "url": (reg.get("url") or "").split("?sc=")[0] or None,
                "precios": Counter(),
            }
        p["precios"][precio] += max(1, int(reg.get("sucursales") or 1))
    return productos


def fila(p: dict) -> list:
    precios: Counter = p["precios"]
    sucursales = sum(precios.values())
    # El más común; si empatan, el más bajo (el que ve más gente al mejor precio).
    comun = min(precios, key=lambda x: (-precios[x], x))
    promedio = round(sum(pr * n for pr, n in precios.items()) / sucursales, 2)
    return [p["cadena"], p["sku"], p["barcode"], p["nombre"], p["marca"], p["categoria"], p["moneda"],
            comun, min(precios), max(precios), promedio, sucursales, p["url"]]


def resumen_de(productos: dict, resumen_corrida: dict, presentes: set) -> dict:
    """Lo que cuenta el mail: por cadena, productos y alcance; las que fallaron."""
    por_cadena: dict = {}
    for (cadena, sku, _moneda) in productos:
        por_cadena.setdefault(cadena, set()).add(sku)
    cadenas = [
        {"cadena": c, "productos": len(skus), "alcance": _alcance(c, por_cadena, resumen_corrida)}
        for c, skus in sorted(por_cadena.items(), key=lambda kv: -len(kv[1]))
    ]
    return {
        "fecha": datetime.now().strftime("%d/%m/%Y"),
        "total_productos": len(productos),
        "cadenas": cadenas,
        "fallaron": [c for c in ESPERADAS if c not in presentes],
    }


def armar(carpeta: Path, destino: Path) -> dict:
    jsonls = sorted(carpeta.glob("*.jsonl"))
    presentes = {r.stem for r in jsonls}
    resumen_corrida: dict = {}
    if (carpeta / "resumen.json").exists():
        try:
            resumen_corrida = json.loads((carpeta / "resumen.json").read_text(encoding="utf-8"))
        except Exception as exc:
            log.warning("resumen.json ilegible (%s)", exc)

    productos = agrupar(reg for ruta in jsonls for reg in _leer(ruta))
    resumen = resumen_de(productos, resumen_corrida, presentes)

    wb = Workbook(write_only=True)
    _hoja_resumen(wb, resumen)
    ws = wb.create_sheet("Productos")
    _encabezado(ws)
    orden = {c["cadena"]: i for i, c in enumerate(resumen["cadenas"])}
    for p in sorted(productos.values(), key=lambda p: (orden.get(p["cadena"], 99), (p["nombre"] or "").casefold())):
        ws.append([_limpiar(v) for v in fila(p)])
    por_cadena = {c["cadena"]: [None] * c["productos"] for c in resumen["cadenas"]}
    _hoja_cobertura(wb, [c["cadena"] for c in resumen["cadenas"]], por_cadena, resumen_corrida)

    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    resumen["excel"] = destino.name
    resumen["excel_mb"] = round(destino.stat().st_size / 1e6, 1)
    (carpeta / "resumen_semana.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("Excel liviano: %s (%.1f MB, %s productos)", destino, resumen["excel_mb"], f"{len(productos):,}")
    return resumen


def _encabezado(ws) -> None:
    celdas = []
    for titulo, _ in COLUMNAS:
        c = WriteOnlyCell(ws, value=titulo)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=AZUL)
        c.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)
        celdas.append(c)
    ws.append(celdas)
    ws.freeze_panes = "A2"
    for i, (_, ancho) in enumerate(COLUMNAS, start=1):
        ws.column_dimensions[get_column_letter(i)].width = ancho


def _hoja_resumen(wb, resumen: dict) -> None:
    ws = wb.create_sheet("Resumen")
    for i, ancho in enumerate((16, 12, 60, 50), start=1):
        ws.column_dimensions[get_column_letter(i)].width = ancho

    def celda(texto, *, titulo=False, cabecera=False):
        c = WriteOnlyCell(ws, value=texto)
        if titulo:
            c.font = Font(bold=True, size=14, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=AZUL)
        elif cabecera:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor=GRIS)
        return c

    ws.append([celda("PRECIOS DE LA COMPETENCIA — RESUMEN DE LA SEMANA", titulo=True)])
    ws.append([f"Bajado el {resumen['fecha']}"])
    ws.append([])
    ws.append([celda(x, cabecera=True) for x in ("Cadena", "Productos", "Alcance", "Aclaración")])
    for c in resumen["cadenas"]:
        ws.append([c["cadena"], c["productos"], c["alcance"], NOTAS.get(c["cadena"], "")])
    ws.append([celda("TOTAL", cabecera=True), resumen["total_productos"]])
    if resumen["fallaron"]:
        ws.append([])
        ws.append([celda("No se pudieron bajar esta semana", cabecera=True), "", ", ".join(resumen["fallaron"])])
    ws.append([])
    ws.append(["UNA FILA = un producto en una cadena. Los precios son entre sus sucursales: el más común "
               "(el que tienen más sucursales), el mínimo, el máximo y el promedio."])
    ws.append(["El detalle por sucursal está en el Excel completo del scrapeo; este es el liviano, para el mail."])
    ws.append([NOTA_ACTIVOS])
    ws.append(["Mirá la hoja Cobertura: no todas las cadenas se pueden bajar enteras."])


def main() -> int:
    ap = argparse.ArgumentParser(description="Excel liviano de los precios de la competencia")
    ap.add_argument("--dir", default=str(Path.home() / "scrapeo_total"))
    ap.add_argument("--excel", default=None)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    carpeta = Path(args.dir)
    destino = Path(args.excel) if args.excel else carpeta / f"Precios competencia {datetime.now():%Y-%m-%d} (resumen).xlsx"
    resumen = armar(carpeta, destino)
    json.dump(resumen, sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
