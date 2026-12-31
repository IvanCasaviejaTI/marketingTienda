"""El Excel para pricing: UNA FILA POR PRODUCTO Y SUCURSAL, un archivo por cadena.

Ivan (02/12/2026): «todo separado por sucursales… si hay arroz de 5 kilos en una
sucursal de Devoto y hay arroz de 5 kilos en otra sucursal de Devoto… tiene que
haber 2 filas… Y si en la misma sucursal hay dos SKUs… que se llaman igual, pero
son dos productos… se dividen por fila». Pricing filtra por sucursal con el
filtro de Excel, y eso solo anda si cada fila es una sola sucursal.

- Un archivo por cadena, de todas las que baja scrapeo_total.py (09/12/2026: antes
  solo Disco, Devoto, Géant, Ta-Ta, El Dorado y FarmaShop). Las que no tienen
  sucursales van con «Web (precio único)» en la columna Sucursal.
- Una hoja «Precios» con filtro en todas las columnas y la primera fila fija, y
  una hoja «Sucursales» con las que trae ese archivo.
- La columna «Disponible» (30/12/2026): si se puede comprar hoy (Sí, No o Sin
  dato). Lo que no tiene stock queda, marcado «No»: su precio puede ser viejo.
- Al lado, «Precio sin cambios desde» (31/12/2026), solo donde la cadena no publica
  el stock: la fecha de GDU (Disco, Devoto, Géant) o la de nuestros scrapeos (LOi,
  Sodimac, Super en Casa), o «antes del <fecha>» si no cambió desde que la miramos
  (historia_precios.py). La hoja «Sucursales» dice de dónde sale en esa cadena.
- Excel aguanta 1.048.576 filas por hoja y el Storage de la plataforma, 50 MB
  por archivo: la cadena que no entra se parte en «partes», cada sucursal entera
  en una (nunca partida), y el índice dice qué sucursal está en qué parte.
- Las partes se vuelven a juntar en el navegador (Ivan, 02/12/2026: «un botón
  que diga descargar todo»): la página frontend/app/descargas/precios arma UN
  Excel por cadena con una hoja «Precios N» por parte, copiando cada hoja tal
  cual. Por eso cada parte es lo más grande que entra en una hoja.
- Dentro de cada parte, ordenado por producto y después por sucursal: un
  producto queda con todas sus sucursales juntas (y el archivo comprime mejor).
- Sin tener las filas en memoria (08/12/2026, para que entre en el servidor de
  la plataforma, 512 MB compartidos con la API): cada sucursal se ordena sola en
  un archivo comprimido y las de una parte se van mezclando fila por fila
  (heapq.merge). Sale exactamente lo mismo que ordenando la parte entera, que
  con GDU eran hasta un millón de filas en memoria.

    python scripts/scrapeo_por_sucursal.py --dir /tmp/precios [--destino /tmp/precios/excel]

Lee los JSONL de scrapeo_total.py (los de todas sus cadenas; comprimidos o no,
jsonl_scrapeo.py) y deja en el destino los .xlsx e indice.json (cadena, archivo, sucursales, productos de
cada sucursal, filas, MB).
"""
from __future__ import annotations

import argparse
import functools
import gzip
import heapq
import json
import logging
import re
import shutil
import sys
import tempfile
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

import xlsxwriter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import historia_precios  # noqa: E402  (vive al lado; solo biblioteca estándar al importarse)
import jsonl_scrapeo  # noqa: E402  (vive al lado; solo biblioteca estándar)

log = logging.getLogger("por_sucursal")

# (nombre en el Excel, JSONL de scrapeo_total, valor de «cadena» en sus filas).
# Todas las de scrapeo_total.cadenas_disponibles, en el orden de los lunes
# (veredicto_scrapeo.CADENAS); tests/test_scrapeo_por_sucursal.py controla que
# no falte ninguna. Ivan (09/12/2026): «hoy quiero hacer un scrapeo total… y lo
# haga por mi cuenta».
CADENAS = [
    ("Disco", "GDU.jsonl", "Disco"),
    ("Devoto", "GDU.jsonl", "Devoto"),
    ("Géant", "GDU.jsonl", "Geant"),
    ("Ta-Ta", "Ta-Ta.jsonl", "Ta-Ta"),
    ("El Dorado", "ElDorado.jsonl", "ElDorado"),
    ("LOi", "LOi.jsonl", "LOi"),
    ("FarmaShop", "FarmaShop.jsonl", "FarmaShop"),
    ("Pigalle", "Pigalle.jsonl", "Pigalle"),
    ("Electrohogar", "Electrohogar.jsonl", "Electrohogar"),
    ("Cover Company", "CoverCompany.jsonl", "CoverCompany"),
    ("Farmacity", "Farmacity.jsonl", "Farmacity"),
    ("San Roque", "SanRoque.jsonl", "SanRoque"),
    ("El Clon", "ElClon.jsonl", "ElClon"),
    ("Mosca", "Mosca.jsonl", "Mosca"),
    ("Divino", "Divino.jsonl", "Divino"),
    ("Botiga", "Botiga.jsonl", "Botiga"),
    ("DIMM", "DIMM.jsonl", "DIMM"),
    ("Stienda", "Stienda.jsonl", "Stienda"),
    ("Zona Tecno", "ZonaTecno.jsonl", "Zona Tecno"),
    ("AMV", "AMV.jsonl", "AMV"),
    ("Fama", "Fama.jsonl", "Fama"),
    ("Estación Hogar", "EstacionHogar.jsonl", "Estación Hogar"),
    ("Super en Casa", "SuperEnCasa.jsonl", "Super en Casa"),
    ("Sodimac", "Sodimac.jsonl", "Sodimac"),
]
SIN_SUCURSAL = "Web (precio único)"
# Lo más que entra en una hoja de Excel (1.048.576 filas, con el encabezado):
# cada parte es una hoja del Excel unido de la página de descarga, y así son las
# menos hojas posibles. Pesa ~31 MB con estas columnas (medido el 02/12/2026).
FILAS_POR_PARTE = 1_048_575
TOPE_MB = 48.0             # el Storage de la plataforma acepta hasta 50 MB por archivo
COLUMNAS = [("Sucursal", 28), ("SKU", 12), ("Código de barras", 16), ("Producto", 52), ("Marca", 18),
            ("Categoría", 32), ("Moneda", 8), ("Precio", 11), ("Precio sin descuento", 12), ("Disponible", 11),
            ("Precio sin cambios desde", 14), ("Link", 48)]
_COL_DESDE = 10
# La columna Disponible (el «disponible» de scrapeo_total: si se puede comprar hoy). Santiago, de
# pricing (30/12/2026): no guiarse por el precio congelado de algo que ya no se vende. Las filas sin
# stock no se sacan: dicen «No». Un JSONL de antes, sin el dato, dice «Sin dato».
DISPONIBLE = {"si": "Sí", "no": "No"}
SIN_DATO = "Sin dato"
NOTA_DISPONIBLE = ("Disponible: «Sí», se puede comprar hoy; «No», sin stock o sin botón de compra (el precio "
                   "puede ser uno viejo); «Sin dato», la cadena no lo publica.")
# Las cadenas que no lo publican: por qué dicen «Sin dato» todas sus filas.
SIN_DATO_POR_CADENA = {
    **{c: "GDU no publica el stock de cada sucursal: solo se bajan los productos activos de su catálogo."
       for c in ("Disco", "Devoto", "Géant")},
    "Super en Casa": "Los locales no cargan su stock en la tienda en línea: está lo que cada local muestra en la app.",
    "Sodimac": "El producto no dice si tiene stock (su filtro de entrega da que casi todo se puede retirar en tienda).",
}
# «Precio sin cambios desde» (Ivan, 31/12/2026): primero «Disponible»; donde la cadena no publica el stock, esta
# columna dice hace cuánto el precio no se mueve (historia_precios.py). De dónde sale en cada cadena.
NOTA_PRECIO_DESDE = ("Precio sin cambios desde: primero mirá «Disponible». Donde la cadena no publica el stock, esta "
                     "columna dice desde cuándo el precio no se mueve: un precio que no cambia hace meses puede ser uno "
                     "congelado, de algo que ya no se vende. Donde la cadena publica el stock, va vacía.")
_DE_GDU = ("la fecha la da GDU: la última vez que tocó el precio de ese producto en esa sucursal (lastUpdatedDate "
           "de su lista de precios). Si lo volvió a cargar igual, es la de esa carga.")
_DE_NUESTROS_SCRAPEOS = ("la fecha sale de nuestros scrapeos: la del scrapeo en que vimos el precio nuevo (cambió "
                         "entre ese y el anterior). «antes del <fecha>»: no cambió desde la primera vez que lo vimos.")
PRECIO_DESDE_POR_CADENA = {
    **{c: _DE_GDU for c in ("Disco", "Devoto", "Géant")},
    **{c: _DE_NUESTROS_SCRAPEOS for c in ("Sodimac", "Super en Casa")},
    "LOi": "lista solo lo habilitado y no dice el stock (su «Sí» es implícito): " + _DE_NUESTROS_SCRAPEOS,
}


def _slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_") or "x"


def link_sin_consulta(url: str | None) -> str:
    """El link sin lo que va después de «?» (el ?sc= de GDU): la sucursal ya está en su columna, y
    así es el mismo texto en todas. Lo que va después de «#» queda: en Super en Casa (09/12/2026)
    es la tienda abierta en su local («…/#/redirectTo?empresa=2049&local=1&articulo=…»), y sin eso
    el link no lleva a ningún lado."""
    base, numeral, fragmento = (url or "").partition("#")
    return base.split("?")[0] + numeral + fragmento


def _fila(reg: dict) -> list:
    """Lo que va al Excel de una fila del JSONL (el link, con link_sin_consulta; precio_desde tal cual, lo
    traduce _desde al escribir)."""
    return [reg.get("sucursal") or SIN_SUCURSAL, reg.get("sku"), reg.get("barcode"), reg.get("nombre"),
            reg.get("marca"), reg.get("categoria"), reg.get("moneda") or "UYU",
            reg.get("precio"), reg.get("precio_lista"), DISPONIBLE.get(reg.get("disponible"), SIN_DATO),
            reg.get("precio_desde") or None, link_sin_consulta(reg.get("url"))]


_DIA_CERO = date(1899, 12, 30)  # el día 0 de las fechas de Excel


@functools.lru_cache(maxsize=4096)
def _desde(valor: str) -> int | str | None:
    """La celda «Precio sin cambios desde» de un precio_desde: el número de día de Excel (va con formato de fecha)
    o el texto «antes del 04/01/2027». Las fechas se repiten mucho: GDU son ~1 millón de filas por parte."""
    celda = historia_precios.texto_excel(valor)
    return (celda - _DIA_CERO).days if isinstance(celda, date) else celda


def _clave(fila: list) -> tuple:
    """Por producto, después SKU y después sucursal: un producto con todas sus sucursales juntas."""
    return ((fila[3] or "").casefold(), str(fila[1] or ""), fila[0] or "")


def _filas(ruta: Path):
    with gzip.open(ruta, "rt", encoding="utf-8") as f:
        for linea in f:
            yield json.loads(linea)


def ordenar_sucursal(ruta: Path) -> tuple[int, int]:
    """Las filas de una sucursal, ordenadas y sin el MISMO SKU repetido (vale la primera que vino):
    reescribe el archivo y devuelve (filas, repetidas). En memoria, una sucursal sola, y de cada fila
    solo su clave y la línea tal cual (se reescribe sin volver a armar el JSON)."""
    filas, vistos, repetidas = [], set(), 0
    with gzip.open(ruta, "rt", encoding="utf-8") as f:
        for linea in f:
            fila = json.loads(linea)
            sku = str(fila[1] or "")
            if sku and sku in vistos:
                repetidas += 1
                continue
            vistos.add(sku)
            filas.append((_clave(fila), linea))
    filas.sort(key=lambda x: x[0])  # estable: las que empatan quedan como vinieron
    with gzip.open(ruta, "wt", encoding="utf-8", compresslevel=1) as f:
        f.writelines(linea for _, linea in filas)
    return len(filas), repetidas


def repartir(carpeta: Path, tmp: Path, historia_desde: dict[str, str] | None = None
             ) -> tuple[dict[str, Counter], dict[tuple, Path]]:
    """Una pasada por cada JSONL: deja un archivo comprimido por (cadena, sucursal) en tmp, y después
    ordena cada uno (ordenar_sucursal). Devuelve {cadena: {sucursal: filas}} y {(cadena, sucursal):
    archivo}. Nunca junta filas: solo saca el MISMO SKU repetido en la MISMA sucursal (un producto que
    vino dos veces al paginar). En `historia_desde` deja, de cada cadena con historia propia, el «antes del»
    más viejo (desde cuándo la miramos, para la hoja «Sucursales»)."""
    por_archivo: dict[str, dict[str, str]] = defaultdict(dict)
    for nombre, archivo, valor in CADENAS:
        por_archivo[jsonl_scrapeo.nombre_de(Path(archivo))][valor] = nombre
    rutas: dict[tuple, Path] = {}
    for archivo, valores in por_archivo.items():
        ruta = jsonl_scrapeo.ruta_de(carpeta, archivo)
        if not ruta.exists():
            log.warning("%s: no está (esa cadena no se bajó)", ruta.name)
            continue
        # Los de un JSONL se cierran al terminarlo: con el total (29/12/2026) son ~100 sucursales de GDU
        # y unas 150 en todas las cadenas, y cada uno abierto ocupa su búfer de compresión.
        abiertos: dict[tuple, object] = {}
        try:
            with jsonl_scrapeo.abrir(ruta) as f:
                for linea in f:
                    try:
                        reg = json.loads(linea)
                    except ValueError:
                        continue
                    nombre = valores.get(reg.get("cadena"))
                    if not nombre or reg.get("precio") in (None, ""):
                        continue
                    desde = reg.get("precio_desde")
                    if historia_desde is not None and historia_precios.es_antes(desde) and (
                            nombre not in historia_desde or desde < historia_desde[nombre]):
                        historia_desde[nombre] = desde
                    clave = (nombre, reg.get("sucursal") or SIN_SUCURSAL)
                    if clave not in abiertos:
                        d = tmp / _slug(nombre)
                        d.mkdir(parents=True, exist_ok=True)
                        # Por número y no por el nombre: dos sucursales que se escriben casi igual
                        # («Géant» y «Geant») no pueden caer en el mismo archivo.
                        rutas[clave] = d / f"{len(rutas)}.jsonl.gz"
                        abiertos[clave] = gzip.open(rutas[clave], "wt", encoding="utf-8", compresslevel=1)
                    abiertos[clave].write(json.dumps(_fila(reg), ensure_ascii=False) + "\n")
        finally:
            for f in abiertos.values():
                f.close()
    conteo: dict[str, Counter] = defaultdict(Counter)
    repetidos = Counter()
    for (nombre, suc), ruta in rutas.items():
        conteo[nombre][suc], repetidas = ordenar_sucursal(ruta)
        repetidos[nombre] += repetidas
    for nombre, n in repetidos.items():
        if n:
            log.info("%s: %d filas repetidas (mismo SKU en la misma sucursal) se contaron una vez", nombre, n)
    return conteo, rutas


def partes(conteo: Counter, filas_por_parte: int = FILAS_POR_PARTE) -> list[list[str]]:
    """Sucursales enteras, en orden alfabético, en grupos de hasta filas_por_parte."""
    grupos, actual, n = [], [], 0
    for suc in sorted(conteo, key=lambda s: _slug(s).lower()):
        if actual and n + conteo[suc] > filas_por_parte:
            grupos.append(actual)
            actual, n = [], 0
        actual.append(suc)
        n += conteo[suc]
    if actual:
        grupos.append(actual)
    return grupos


def escribir(ruta: Path, cadena: str, sucursales: list[str], rutas: dict[tuple, Path], conteo: Counter,
             fecha: str, historia_desde: str | None = None) -> int:
    # Por producto y después por sucursal (un producto con todas sus sucursales juntas). Cada
    # sucursal ya viene ordenada: se mezclan fila por fila y, en un empate, va primero la sucursal
    # que va primero en la parte, como si se ordenara la parte entera de una vez.
    filas = heapq.merge(*(_filas(rutas[(cadena, suc)]) for suc in sucursales), key=_clave)

    wb = xlsxwriter.Workbook(str(ruta), {"constant_memory": True, "strings_to_urls": False,
                                         "strings_to_numbers": False, "strings_to_formulas": False})
    cab = wb.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#1B3A6B",
                         "border": 1, "text_wrap": True, "valign": "top"})
    plata = wb.add_format({"num_format": "#,##0.00"})
    dia = wb.add_format({"num_format": "dd/mm/yyyy"})
    ws = wb.add_worksheet("Precios")
    for c, (nombre, ancho) in enumerate(COLUMNAS):
        # La de la fecha, con su formato: así está en el libro aunque esta parte no traiga ninguna, y el formato
        # (xl/styles.xml) es el mismo en todas las partes, como pide la página que las une (unir.ts).
        ws.set_column(c, c, ancho, dia if c == _COL_DESDE else None)
    ws.write_row(0, 0, [c for c, _ in COLUMNAS], cab)
    n = 0
    for i, (suc, sku, ean, nom, marca, cat, moneda, precio, lista, disponible, desde, url) in enumerate(filas,
                                                                                                     start=1):
        ws.write_string(i, 0, suc)
        for col, valor in ((1, sku), (2, ean), (3, nom), (4, marca), (5, cat), (6, moneda), (9, disponible),
                           (11, url)):
            if valor not in (None, ""):
                ws.write_string(i, col, str(valor))
        if precio not in (None, ""):
            ws.write_number(i, 7, float(precio), plata)
        if lista not in (None, ""):
            ws.write_number(i, 8, float(lista), plata)
        if desde:
            celda = _desde(desde)
            if isinstance(celda, int):
                ws.write_number(i, _COL_DESDE, celda, dia)
            elif celda:
                ws.write_string(i, _COL_DESDE, celda)
        n = i
    ws.autofilter(0, 0, max(n, 1), len(COLUMNAS) - 1)
    ws.freeze_panes(1, 0)

    hoja = wb.add_worksheet("Sucursales")
    hoja.set_column(0, 0, 40)
    hoja.set_column(1, 1, 12)
    hoja.write_row(0, 0, ["Sucursal", "Productos"], cab)
    for i, suc in enumerate(sucursales, start=1):
        hoja.write_string(i, 0, suc)
        hoja.write_number(i, 1, conteo[suc])
    hoja.write_string(len(sucursales) + 2, 0,
                      f"{cadena} · precios del {fecha} · una fila por producto y sucursal, sin agrupar. "
                      "Para ver una sucursal: hoja Precios, filtro de la columna Sucursal.")
    notas = [NOTA_DISPONIBLE]
    if cadena in SIN_DATO_POR_CADENA:
        notas.append(f"{cadena}: {SIN_DATO_POR_CADENA[cadena]}")
    notas.append(NOTA_PRECIO_DESDE)
    if cadena in PRECIO_DESDE_POR_CADENA:
        nota = f"{cadena}: {PRECIO_DESDE_POR_CADENA[cadena]}"
        if historia_desde:
            nota += f" La historia de {cadena} arranca el {historia_precios.fecha_de(historia_desde):%d/%m/%Y}."
        notas.append(nota)
    for k, nota in enumerate(notas):
        hoja.write_string(len(sucursales) + 3 + k, 0, nota)
    # El Excel abre en «Sucursales», no en «Precios». La página de descarga junta
    # las «Precios» de todas las partes en un libro, y si cada una viniera
    # seleccionada (tabSelected), Excel las abriría agrupadas: lo que se escribe
    # en una se escribe en todas.
    hoja.activate()
    wb.close()
    return n


def armar_cadena(cadena: str, conteo: Counter, rutas: dict[tuple, Path], destino: Path, fecha: str,
                 filas_por_parte: int = FILAS_POR_PARTE, tope_mb: float = TOPE_MB,
                 historia_desde: str | None = None) -> list[dict]:
    pendientes = partes(conteo, filas_por_parte)
    hechas: list[tuple[list[str], Path, int, float]] = []
    while pendientes:
        grupo = pendientes.pop(0)
        ruta = destino / f".{_slug(cadena)}_{len(hechas)}_{len(pendientes)}.xlsx"
        n = escribir(ruta, cadena, grupo, rutas, conteo, fecha, historia_desde)
        mb = ruta.stat().st_size / 1_048_576
        if mb > tope_mb and len(grupo) > 1:
            ruta.unlink()
            mitad = len(grupo) // 2
            pendientes[0:0] = [grupo[:mitad], grupo[mitad:]]
            log.info("%s: %.1f MB con %d sucursales, pasa el tope: se parte en dos", cadena, mb, len(grupo))
            continue
        if mb > tope_mb:
            log.warning("%s: la sucursal %s sola pesa %.1f MB (pasa el tope de %.0f)", cadena, grupo[0], mb, tope_mb)
        hechas.append((grupo, ruta, n, mb))
    salida = []
    for k, (grupo, ruta, n, mb) in enumerate(hechas, start=1):
        sufijo = f" (parte {k} de {len(hechas)})" if len(hechas) > 1 else ""
        final = destino / f"Precios {cadena} {fecha}{sufijo}.xlsx"
        final.unlink(missing_ok=True)
        ruta.rename(final)
        # «productos»: cuántos trae cada sucursal de la parte. Con eso la página de
        # descarga arma la hoja «Sucursales» del Excel unido (y en qué hoja está cada una).
        salida.append({"cadena": cadena, "archivo": final.name, "parte": k, "partes": len(hechas),
                       "sucursales": grupo, "productos": {s: conteo[s] for s in grupo},
                       "filas": n, "mb": round(mb, 1)})
        log.info("%s: %s — %d sucursales, %s filas, %.1f MB", cadena, final.name, len(grupo), f"{n:,}", mb)
    return salida


def _del_lunes() -> set[str]:
    """Las cadenas de los lunes (veredicto_scrapeo.DEL_LUNES): «faltan» son solo esas. Desde el
    29/12/2026, el scrapeo total: todas las que se bajan desde el servidor (Super en Casa y
    Electrohogar no: veredicto_scrapeo.NO_DESDE_EL_SERVIDOR), y de
    GDU, Disco, Devoto y Géant enteras."""
    from veredicto_scrapeo import DEL_LUNES  # noqa: PLC0415  (vive al lado; solo biblioteca estándar)

    return set(DEL_LUNES)


def armar(carpeta: Path, destino: Path, fecha: str | None = None,
          filas_por_parte: int = FILAS_POR_PARTE, tope_mb: float = TOPE_MB) -> dict:
    fecha = fecha or datetime.now().strftime("%Y-%m-%d")
    destino.mkdir(parents=True, exist_ok=True)
    for viejo in destino.glob("Precios *.xlsx"):
        viejo.unlink()  # que no se mezclen archivos de otra semana
    tmp = Path(tempfile.mkdtemp(prefix="por_sucursal_", dir=destino))
    try:
        historia_desde: dict[str, str] = {}
        conteo, rutas = repartir(carpeta, tmp, historia_desde)
        archivos = []
        for nombre, _, _ in CADENAS:
            if conteo.get(nombre):
                archivos += armar_cadena(nombre, conteo[nombre], rutas, destino, fecha, filas_por_parte, tope_mb,
                                         historia_desde.get(nombre))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    indice = {
        "fecha": fecha,
        "archivos": archivos,
        "cadenas": {n: {"sucursales": len(c), "filas": sum(c.values())} for n, c in conteo.items()},
        "faltan": [n for n, archivo, _ in CADENAS if not conteo.get(n) and Path(archivo).stem in _del_lunes()],
        "mb_total": round(sum(a["mb"] for a in archivos), 1),
    }
    (destino / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8")
    return indice


def main() -> int:
    ap = argparse.ArgumentParser(description="Excel por sucursal para pricing (un archivo por cadena)")
    ap.add_argument("--dir", default=str(Path.home() / "scrapeo_total"), help="donde están los JSONL")
    ap.add_argument("--destino", default=None, help="por defecto, <dir>/excel")
    ap.add_argument("--fecha", default=None, help="AAAA-MM-DD (por defecto, hoy)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    carpeta = Path(args.dir)
    indice = armar(carpeta, Path(args.destino) if args.destino else carpeta / "excel", args.fecha)
    log.info("Listo: %d archivos, %.1f MB en total; faltan: %s", len(indice["archivos"]), indice["mb_total"],
             ", ".join(indice["faltan"]) or "ninguna")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
