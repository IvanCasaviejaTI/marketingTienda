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

Una cadena por vez (08/12/2026, para que entre en el servidor de la plataforma,
512 MB compartidos con la API): antes juntaba en memoria los productos de todas
las cadenas a la vez. Ahora agrupa los de una, los deja ordenados en un archivo
comprimido y sigue con la otra; el Excel se escribe al final, leyendo esos
archivos en el orden de siempre. Sale lo mismo que antes. Los JSONL pueden venir
comprimidos (jsonl_scrapeo.py).

Solo lo de pricing (Ivan, 29/12/2026): desde ese día el lunes baja el scrapeo
total (todas las cadenas y todas sus sucursales, que van en los links del mail),
y el adjunto sigue siendo lo de antes: las cadenas de DEL_ADJUNTO y, de GDU, solo
las sucursales de SUCURSALES_GDU_DEL_ADJUNTO (veredicto_scrapeo.py). Las demás
filas se saltean al leer, sin armar su JSON (la de GDU dice su sucursal al
principio de la línea). resumen_semana.json cuenta lo del adjunto y, en
«sucursales», cuántas trae cada cadena (el mail lo dice). Medido con un GDU del
tamaño del total (4,4 millones de filas, 29/12/2026): 69 s y 149 MB de pico.

«Precio sin cambios desde» (Ivan, 31/12/2026), al lado de «Sin stock en», solo donde la cadena no publica el
stock (GDU, LOi, Sodimac, Super en Casa: historia_precios.py): de todas sus sucursales, la fecha más nueva,
o sea desde cuándo el precio no se movió en ninguna.

    python scripts/scrapeo_liviano.py --dir /tmp/scrapeo_total [--excel salida.xlsx] [--todo]
"""
from __future__ import annotations

import argparse
import gzip
import json
import logging
import re
import shutil
import sys
import tempfile
from collections import Counter
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openpyxl import Workbook  # noqa: E402
from openpyxl.cell import WriteOnlyCell  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

import historia_precios  # noqa: E402  (vive al lado; solo biblioteca estándar al importarse)
import jsonl_scrapeo  # noqa: E402  (vive al lado; solo biblioteca estándar)
from scrapeo_excel import (  # noqa: E402  (vive al lado)
    AZUL, GRIS, MIRA_LA_COBERTURA, NOTA_ACTIVOS, NOTAS, _alcance, _hoja_cobertura, _limpiar,
)
from veredicto_scrapeo import DEL_ADJUNTO, SUCURSALES_GDU_DEL_ADJUNTO  # noqa: E402  (vive al lado)

log = logging.getLogger("scrapeo.liviano")

# Las cadenas que tiene que traer el adjunto (el JSONL de cada una): lo que usa
# pricing (veredicto_scrapeo.DEL_ADJUNTO). GDU trae Disco, Devoto y Géant en un
# solo archivo. Desde el 14/12/2026, GDU (sus sucursales de Maldonado y los dos
# Géant), Ta-Ta y El Dorado; desde el 29/12/2026 el lunes baja el total, y esto
# sigue igual.
ESPERADAS = list(DEL_ADJUNTO)
# El recorte del adjunto: de qué JSONL (cadenas de scrapeo_total) y, de GDU, de qué
# sucursales (sucursal_id). None: todo lo bajado (--todo, o una prueba).
ADJUNTO = {"cadenas": tuple(DEL_ADJUNTO), "sucursales": {"GDU": frozenset(SUCURSALES_GDU_DEL_ADJUNTO)}}
# Lo que dice la hoja Resumen del adjunto: qué trae y dónde está el resto.
SOLO_PRICING = ("Este adjunto trae solo las sucursales de pricing: GDU en Maldonado y sus dos Géant grandes "
                "(Nuevocentro y Parque Roosevelt), Ta-Ta y El Dorado. El scrapeo total (todas las cadenas y todas "
                "sus sucursales, una fila por producto y sucursal) está en los links del mail.")

COLUMNAS = [
    ("Cadena", 12), ("SKU", 14), ("Código de barras", 17), ("Producto", 60), ("Marca", 18),
    ("Categoría", 24), ("Moneda", 8), ("Precio más común", 13), ("Precio mínimo", 12),
    ("Precio máximo", 12), ("Precio promedio", 12), ("Sucursales", 10), ("Disponible en", 11),
    ("Sin stock en", 11), ("Precio sin cambios desde", 14), ("Link", 46),
]
_COL_DESDE = 14
# «Disponible en» y «Sin stock en» (30/12/2026): en cuántas de sus sucursales se puede comprar hoy y en
# cuántas no (el «disponible» de scrapeo_total). Vacías si la cadena no lo dice (GDU).
NOTA_DISPONIBLE = ("«Disponible en» y «Sin stock en»: en cuántas de esas sucursales se puede comprar hoy y en "
                   "cuántas no (su precio puede ser uno viejo). Vacías si la cadena no lo publica: GDU no dice el "
                   "stock de cada sucursal.")
NOTA_PRECIO_DESDE = ("«Precio sin cambios desde»: primero mirá «Disponible en» y «Sin stock en». Donde la cadena no "
                     "publica el stock (GDU, LOi, Sodimac, Super en Casa), dice desde cuándo el precio no se movió en "
                     "ninguna de sus sucursales: en GDU, la fecha en que GDU lo tocó por última vez (lastUpdatedDate de "
                     "su lista de precios); en las otras, la de nuestros scrapeos («antes del <fecha>»: no cambió desde "
                     "que lo miramos). Un precio quieto hace meses puede ser uno congelado. Vacía donde la cadena "
                     "publica el stock.")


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
    dos filas, nunca un promedio de pesos con dólares.

    También cuenta en cuántas de esas sucursales se puede comprar («disponible»
    si) y en cuántas no («no»); las «sin dato» no cuentan en ninguna. Y, de los
    precio_desde de sus sucursales, el más nuevo (historia_precios.el_mas_nuevo)."""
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
                "precios": Counter(), "disponible": 0, "sin_stock": 0, "desde": None,
            }
        cuantas = max(1, int(reg.get("sucursales") or 1))
        p["precios"][precio] += cuantas
        disponible = reg.get("disponible")
        if disponible == "si":
            p["disponible"] += cuantas
        elif disponible == "no":
            p["sin_stock"] += cuantas
        desde = reg.get("precio_desde")
        if desde and desde != p["desde"]:
            p["desde"] = historia_precios.el_mas_nuevo((p["desde"], desde))
    return productos


def fila(p: dict) -> list:
    precios: Counter = p["precios"]
    sucursales = sum(precios.values())
    # El más común; si empatan, el más bajo (el que ve más gente al mejor precio).
    comun = min(precios, key=lambda x: (-precios[x], x))
    promedio = round(sum(pr * n for pr, n in precios.items()) / sucursales, 2)
    # Sin el dato en ninguna sucursal (GDU), las dos vacías: un 0 diría que no está en ninguna.
    con_dato = p.get("disponible", 0) + p.get("sin_stock", 0)
    disponible, sin_stock = (p.get("disponible", 0), p.get("sin_stock", 0)) if con_dato else (None, None)
    return [p["cadena"], p["sku"], p["barcode"], p["nombre"], p["marca"], p["categoria"], p["moneda"],
            comun, min(precios), max(precios), promedio, sucursales, disponible, sin_stock, p.get("desde"), p["url"]]


def resumen_de(productos: dict, resumen_corrida: dict, presentes: set) -> dict:
    """Lo que cuenta el mail: por cadena, productos y alcance; las que fallaron."""
    por_cadena: dict = {}
    for (cadena, sku, _moneda) in productos:
        por_cadena.setdefault(cadena, set()).add(sku)
    return _resumen({c: len(skus) for c, skus in por_cadena.items()}, len(productos), resumen_corrida, presentes)


def _resumen(skus_por_cadena: dict, total: int, resumen_corrida: dict, presentes: set,
             esperadas=None) -> dict:
    """resumen_de con lo que se contó de cada cadena: {cadena: productos distintos} (en el orden en que
    aparecieron) y el total de filas del Excel."""
    contados = {c: range(n) for c, n in skus_por_cadena.items()}  # _alcance solo mira cuántos son
    cadenas = [
        {"cadena": c, "productos": n, "alcance": _alcance(c, contados, resumen_corrida)}
        for c, n in sorted(skus_por_cadena.items(), key=lambda kv: -kv[1])
    ]
    return {
        "fecha": datetime.now().strftime("%d/%m/%Y"),
        "total_productos": total,
        "cadenas": cadenas,
        "fallaron": [c for c in (ESPERADAS if esperadas is None else esperadas) if c not in presentes],
    }


# scrapeo_total escribe «cadena» primero: alcanza con el principio de la línea para saber de qué
# cadena es, sin leerla entera (GDU trae Disco, Devoto y Géant en el mismo archivo).
_PREFIJO = '{"cadena": "'
_CADENA = re.compile(r'^\{"cadena": ("(?:[^"\\]|\\.)*"|null)[,}]')
_ROTA = object()


def _cadena_de(linea: str):
    # Lo de siempre, sin regex ni json (son ~5 millones de líneas por pasada): «{"cadena": "Disco", …».
    if linea.startswith(_PREFIJO):
        fin = linea.find('"', len(_PREFIJO))
        if fin > 0 and "\\" not in linea[len(_PREFIJO):fin] and linea[fin + 1:fin + 2] in (",", "}"):
            return linea[len(_PREFIJO):fin]
    m = _CADENA.match(linea)
    if m:
        return json.loads(m.group(1))
    try:
        reg = json.loads(linea)
    except ValueError:
        return _ROTA  # la última línea a medio escribir si se cortó el proceso
    return reg.get("cadena") if isinstance(reg, dict) else _ROTA


_SUCURSAL_ID = ', "sucursal_id": "'


def _sucursal_de(linea: str):
    """El sucursal_id de una línea de scrapeo_total sin leerla entera: va segundo, justo después de
    «cadena» («{"cadena": "Disco", "sucursal_id": "105", …»). _ROTA si la línea no tiene esa forma
    (entonces se lee entera). Con el total, la mayoría de las filas de GDU no van al adjunto: así no
    se arma su JSON."""
    if not linea.startswith(_PREFIJO):
        return _ROTA
    fin = linea.find('"', len(_PREFIJO))
    if fin < 0 or not linea.startswith(_SUCURSAL_ID, fin + 1):
        return _ROTA
    desde = fin + 1 + len(_SUCURSAL_ID)
    hasta = linea.find('"', desde)
    if hasta < 0 or "\\" in linea[desde:hasta]:
        return _ROTA
    return linea[desde:hasta]


def _vacia(linea: str) -> bool:
    return len(linea) < 3 and not linea.strip()  # json.loads no necesita que se le saque el salto de línea


def cadenas_de(ruta: Path) -> list:
    """Las cadenas de un JSONL."""
    vistas: dict = {}
    with jsonl_scrapeo.abrir(ruta) as f:
        for linea in f:
            if not _vacia(linea):
                c = _cadena_de(linea)
                if c is not _ROTA:
                    vistas.setdefault(c, None)
    return list(vistas)


def registros(ruta: Path, cadena, sucursales=None, vistas: set | None = None):
    """Las filas de una cadena de un JSONL, sin repetidas (como _leer de scrapeo_excel, que leía todas
    las cadenas juntas), cada una con su número de línea. Con `sucursales` (los sucursal_id del
    adjunto), solo las de esas; en `vistas` deja las sucursales de lo que devolvió.

    Repetida es la misma fila en la misma SUCURSAL (08/12/2026): desde que el JSONL trae una fila por
    producto y sucursal, sin mirar la sucursal se quedaba con una sola de todas las que tenían el mismo
    precio, y la columna Sucursales contaba precios distintos (un producto de Disco en 26 sucursales
    decía 1). Las sucursales ya vistas de cada (SKU, precio) van en los bits de un entero: un set de
    (SKU, precio, sucursal) con las ~3 millones de filas de Devoto no entra en el servidor."""
    numero: dict = {}  # sucursal → su bit
    vistos: dict = {}  # (SKU, precio, sucursales_detalle) → las sucursales en que ya se vio
    with jsonl_scrapeo.abrir(ruta) as f:
        for n, linea in enumerate(f):
            if _vacia(linea) or _cadena_de(linea) != cadena:
                continue
            if sucursales is not None:
                suc = _sucursal_de(linea)
                if suc is not _ROTA and suc not in sucursales:
                    continue  # no va al adjunto: ni se arma su JSON
            try:
                reg = json.loads(linea)
            except ValueError:
                continue
            if sucursales is not None and str(reg.get("sucursal_id")) not in sucursales:
                continue
            clave = (reg.get("sku"), reg.get("precio"), reg.get("sucursales_detalle"))
            bit = 1 << numero.setdefault(reg.get("sucursal"), len(numero))
            ya = vistos.get(clave, 0)
            if ya & bit:
                continue
            vistos[clave] = ya | bit
            yield n, reg
    if vistas is not None:
        vistas.update(s for s in numero if s)


def _de_la_cadena(cadena, rutas: list, primera: dict, filtros: dict | None = None, vistas: set | None = None):
    """Las filas de una cadena de todos sus archivos (con el filtro de sucursales de cada archivo, si
    hay). Anota en `primera` dónde está la primera con precio (archivo, línea): las cadenas se ordenan
    por cuántos productos tienen y, si empatan, por eso, como cuando se juntaban todas en memoria."""
    for k, ruta in rutas:
        for n, reg in registros(ruta, cadena, (filtros or {}).get(ruta), vistas):
            if cadena not in primera and _numero(reg.get("precio")) is not None:
                primera[cadena] = (k, n)
            yield reg


def recortar(jsonls: list[Path], recorte: dict | None) -> tuple[list[Path], dict]:
    """Los JSONL que van al Excel y el filtro de sucursales de cada uno: con el recorte del adjunto,
    solo las cadenas de pricing y, de GDU, sus sucursales; sin recorte (None), todo. Pura."""
    if recorte is None:
        return list(jsonls), {}
    elegidos = [r for r in jsonls if jsonl_scrapeo.nombre_de(r) in recorte["cadenas"]]
    sucursales = recorte.get("sucursales") or {}
    return elegidos, {r: sucursales[jsonl_scrapeo.nombre_de(r)] for r in elegidos
                      if jsonl_scrapeo.nombre_de(r) in sucursales}


def armar(carpeta: Path, destino: Path, recorte: dict | None = ADJUNTO) -> dict:
    """El Excel liviano y resumen_semana.json. Por defecto, el adjunto del mail (ADJUNTO: lo de
    pricing); con recorte=None, todo lo que haya en la carpeta."""
    jsonls, filtros = recortar(jsonl_scrapeo.todos(carpeta), recorte)
    presentes = {jsonl_scrapeo.nombre_de(r) for r in jsonls}
    resumen_corrida: dict = {}
    if (carpeta / "resumen.json").exists():
        try:
            resumen_corrida = json.loads((carpeta / "resumen.json").read_text(encoding="utf-8"))
        except Exception as exc:
            log.warning("resumen.json ilegible (%s)", exc)

    # Cada cadena, con los archivos en que aparece (casi siempre uno).
    archivos_de: dict = {}
    for k, ruta in enumerate(jsonls):
        for cadena in cadenas_de(ruta):
            archivos_de.setdefault(cadena, []).append((k, ruta))

    tmp = Path(tempfile.mkdtemp(prefix="liviano_", dir=carpeta))
    try:
        skus_por_cadena: dict = {}
        sucursales_de: dict = {}
        filas_de: dict = {}
        primera: dict = {}
        total = 0
        for i, (cadena, rutas) in enumerate(archivos_de.items()):
            vistas: set = set()
            productos = agrupar(_de_la_cadena(cadena, rutas, primera, filtros, vistas))
            if not productos:
                continue
            skus_por_cadena[cadena] = len({sku for (_c, sku, _m) in productos})
            sucursales_de[cadena] = len(vistas)
            total += len(productos)
            filas_de[cadena] = tmp / f"{i}.jsonl.gz"
            with gzip.open(filas_de[cadena], "wt", encoding="utf-8", compresslevel=1) as f:
                for p in sorted(productos.values(), key=lambda p: (p["nombre"] or "").casefold()):
                    f.write(json.dumps([_limpiar(v) for v in fila(p)], ensure_ascii=False) + "\n")
            del productos
        skus_por_cadena = dict(sorted(skus_por_cadena.items(), key=lambda kv: primera[kv[0]]))
        resumen = _resumen(skus_por_cadena, total, resumen_corrida, presentes,
                           esperadas=None if recorte is None else list(recorte["cadenas"]))
        # Lo que el mail cuenta del adjunto (archivos_del_mail.py): cuántas sucursales trae cada cadena.
        resumen["solo_pricing"] = recorte is not None
        resumen["sucursales"] = {c["cadena"]: sucursales_de[c["cadena"]] for c in resumen["cadenas"]}

        wb = Workbook(write_only=True)
        _hoja_resumen(wb, resumen)
        ws = wb.create_sheet("Productos")
        _encabezado(ws)
        for c in resumen["cadenas"]:
            with gzip.open(filas_de[c["cadena"]], "rt", encoding="utf-8") as f:
                for linea in f:
                    valores = json.loads(linea)
                    if valores[_COL_DESDE]:
                        valores[_COL_DESDE] = _celda_desde(ws, valores[_COL_DESDE])
                    ws.append(valores)
        por_cadena = {c["cadena"]: [None] * c["productos"] for c in resumen["cadenas"]}
        _hoja_cobertura(wb, [c["cadena"] for c in resumen["cadenas"]], por_cadena, resumen_corrida,
                        resumen["fallaron"])

        destino.parent.mkdir(parents=True, exist_ok=True)
        wb.save(destino)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    resumen["excel"] = destino.name
    resumen["excel_mb"] = round(destino.stat().st_size / 1e6, 1)
    (carpeta / "resumen_semana.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("Excel liviano: %s (%.1f MB, %s productos)", destino, resumen["excel_mb"], f"{total:,}")
    return resumen


def _celda_desde(ws, valor):
    """La celda «Precio sin cambios desde»: la fecha, con formato de fecha, o el texto «antes del 04/01/2027»."""
    celda = historia_precios.texto_excel(valor)
    if not isinstance(celda, date):
        return celda
    c = WriteOnlyCell(ws, value=celda)
    c.number_format = "DD/MM/YYYY"
    return c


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
    if resumen.get("solo_pricing"):
        ws.append([SOLO_PRICING])
    else:
        ws.append(["El detalle por sucursal está en el Excel completo del scrapeo; este es el liviano, para el mail."])
    ws.append([NOTA_DISPONIBLE])
    ws.append([NOTA_PRECIO_DESDE])
    ws.append([NOTA_ACTIVOS])
    ws.append([MIRA_LA_COBERTURA])


def main() -> int:
    ap = argparse.ArgumentParser(description="Excel liviano de los precios de la competencia")
    ap.add_argument("--dir", default=str(Path.home() / "scrapeo_total"))
    ap.add_argument("--excel", default=None)
    ap.add_argument("--todo", action="store_true",
                    help="todo lo bajado, no solo lo de pricing (por defecto, el adjunto del mail)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    carpeta = Path(args.dir)
    destino = Path(args.excel) if args.excel else carpeta / f"Precios competencia {datetime.now():%Y-%m-%d} (resumen).xlsx"
    resumen = armar(carpeta, destino, recorte=None if args.todo else ADJUNTO)
    json.dump(resumen, sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
