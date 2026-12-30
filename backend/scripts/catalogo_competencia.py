#!/usr/bin/env python3
"""El catálogo de la competencia de la semana (pizarra del Escuadrón, tarjeta 3): lo arma la corrida de
los lunes (precios_en_la_plataforma.py) con lo que bajó el scrapeo total, en su propio proceso, antes de
borrar los JSONL. Qué guarda y para qué: app/services/catalogo_competencia.py.

    python scripts/catalogo_competencia.py --dir D --fecha AAAA-MM-DD [--salida D/catalogo.json]
                                           [--carpeta-local X]

Cadena por cadena (un JSONL por vez, leído línea por línea):

1. Una fila por producto (su código de la cadena): en las que tienen sucursales, la de la sucursal de
   referencia (verificar_precios.referencias: la de pricing y del control de precios). Si en esa no
   hay ninguna fila (otra semana la cadena cambió el número), la primera de cada producto.
2. La sección de Tienda de cada producto (secciones_ti.Clasificador, armado con el feed de Tienda; el
   código de barras solo empuja): la subsección si le cuadra, si no la sección, y si no «Sin sección»
   (en una cadena de una sola línea, como Farmacity, la de su línea). Si el feed no se pudo bajar, la
   que tenía el producto la semana anterior.
3. Lo de cada sección y subsección comparado con la semana anterior (estadistica) y un archivo por
   sección con sus productos. Al final, el índice de la semana (si ya había uno de la misma fecha, de
   una corrida parcial, se le suman las cadenas de esta) y se borra lo viejo.

Escribe directo en el Storage de los precios (almacen_precios.abrir; sin la clave, la carpeta de
--carpeta-local o la temporal) y deja en --salida cómo le fue. Nunca escribe el texto de un error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
for _ruta in (str(AQUI.parent), str(AQUI)):
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)

import almacen_precios as alm  # noqa: E402
import jsonl_scrapeo  # noqa: E402

from app.services import catalogo_competencia as cat  # noqa: E402
from app.services import secciones_ti as st  # noqa: E402

# Una fila leída del JSONL: lo que se guarda de cada producto (las columnas de cat.COLUMNAS, más su
# categoría y código de barras para clasificarlo, y su sucursal).
_CODIGO, _NOMBRE, _MARCA, _CATEGORIA, _PRECIO, _LISTA, _MONEDA, _DISPONIBLE, _LINK, _BARRAS, _SUCURSAL, _SUC_NOMBRE = range(12)


def referencias() -> dict[str, str]:
    """La sucursal de referencia de cada cadena con sucursales (verificar_precios: la del control)."""
    import verificar_precios  # noqa: PLC0415  (vive al lado)

    return {k: str(v) for k, v in verificar_precios.referencias().items()}


def _texto(valor, largo: int = 200) -> str:
    return " ".join(str(valor or "").split())[:largo]


def _numero(valor) -> float | None:
    try:
        n = round(float(valor), 2)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


# El principio de cada línea, como lo escribe scrapeo_total.Salida («cadena» y «sucursal_id» van primero):
# así se saltean sin leer la línea entera las de otra cadena o de otra sucursal (GDU son ~5 millones de
# filas y de cada cadena sirven las ~66.000 de su sucursal de referencia).
_CABEZA = re.compile(r'^\{"cadena": "([^"\\]*)", "sucursal_id": (?:null|"([^"\\]*)"|(-?\d+))[,}]')


def _cabeza(linea: str) -> tuple[str, str] | None:
    """(cadena, sucursal) del principio de la línea, o None si no empieza como las de scrapeo_total."""
    m = _CABEZA.match(linea)
    return (m.group(1), m.group(2) or m.group(3) or "") if m else None


def leer_jsonl(ruta: Path, refs: dict[str, str]):
    """Cadena por cadena (el nombre de las filas): (cadena, código → fila), una fila por código: la de
    su sucursal de referencia, o la primera si la cadena no tiene una (o si en la suya no hay ninguna
    fila). De a una cadena por vez: un archivo con varias (GDU: Disco, Devoto y Géant) se lee una vez por
    cadena, y en memoria queda solo la de esa vuelta."""
    hechas: set[str] = set()
    while True:
        objetivo, productos, otras, de_otra_sucursal = _una_vuelta(ruta, refs, hechas, sin_referencia=False)
        if objetivo is None:
            return
        if not productos and de_otra_sucursal:
            print(f"!!! {objetivo}: sin filas de su sucursal de referencia (va la primera de cada producto)", flush=True)
            _, productos, _, _ = _una_vuelta(ruta, refs, hechas, sin_referencia=True, solo=objetivo)
        yield objetivo, productos
        hechas.add(objetivo)
        del productos
        if not otras - hechas:
            return


def _una_vuelta(ruta: Path, refs: dict[str, str], hechas: set[str], sin_referencia: bool,
                solo: str | None = None) -> tuple[str | None, dict[str, tuple], set[str], int]:
    """Una lectura del archivo para una cadena (la primera que aparece y no está en `hechas`, o `solo`):
    (esa cadena, sus productos, las otras cadenas que vio, cuántas filas suyas eran de otra sucursal)."""
    textos: dict[str, str] = {}

    def uno(valor, largo: int = 200) -> str:
        t = _texto(valor, largo)
        return textos.setdefault(t, t)

    objetivo, productos, otras, de_otra_sucursal = solo, {}, set(), 0
    with jsonl_scrapeo.abrir(ruta, errors="replace") as f:
        for linea in f:
            cabeza = _cabeza(linea)
            r = None
            if cabeza is None:
                try:
                    r = json.loads(linea)
                except ValueError:
                    continue
                cabeza = (str(r.get("cadena") or ""), str(r.get("sucursal_id") or ""))
            tienda, sucursal = cabeza
            if not tienda or tienda in hechas:
                continue
            if objetivo is None:
                objetivo = tienda
            if tienda != objetivo:
                otras.add(tienda)
                continue
            ref = None if sin_referencia else refs.get(tienda)
            if ref is not None and sucursal != ref:
                de_otra_sucursal += 1
                continue
            if r is None:
                try:
                    r = json.loads(linea)
                except ValueError:
                    continue
            codigo = _texto(r.get("sku"), 80)
            if not codigo or codigo in productos:
                continue
            productos[codigo] = (
                codigo, uno(r.get("nombre")), uno(r.get("marca"), 80), uno(r.get("categoria"), 160),
                _numero(r.get("precio")), _numero(r.get("precio_lista")), uno(r.get("moneda"), 8),
                uno(r.get("disponible") or cat.SIN_DATO, 12), _texto(r.get("url"), 500),
                _texto(r.get("barcode"), 20), str(r.get("sucursal_id") or ""), uno(r.get("sucursal"), 120))
    return objetivo, productos, otras, de_otra_sucursal


class Seccionador:
    """La sección de Tienda de un producto de otra cadena. Con el feed de Tienda, el clasificador; sin él
    (no se pudo bajar), la que tenía el producto la semana anterior."""

    def __init__(self, clasificador=None, por_gtin: dict | None = None):
        self.clasificador = clasificador
        self.por_gtin = por_gtin or {}
        self._ya: dict[tuple, str] = {}

    def de(self, p: tuple, linea: tuple[str, ...], antes: str | None) -> str:
        """«Almacén > Galletas», «Almacén» o «» (sin sección)."""
        if self.clasificador is None:
            return antes or (linea[0] if len(linea) == 1 else "")
        clave = (p[_NOMBRE], p[_MARCA], p[_CATEGORIA], p[_BARRAS])
        if clave in self._ya:
            sub = self._ya[clave]
        else:
            from app.services.codigos_de_barras import codigo_util  # noqa: PLC0415

            gemelo = self.por_gtin.get(codigo_util(p[_BARRAS]) or "") if p[_BARRAS] else None
            r = self.clasificador.clasificar(p[_NOMBRE], p[_MARCA] or None, p[_CATEGORIA] or None,
                                             getattr(gemelo, "seccion", None))
            sub = ""
            if r is not None and r.confianza >= st.CONFIANZA_SECCION:
                sub = r.subseccion if r.confianza_sub >= st.CONFIANZA_MINIMA else r.seccion
            self._ya[clave] = sub
        return sub or (linea[0] if len(linea) == 1 else "")


def seccionador_de_tienda() -> tuple[Seccionador, bool]:
    """(el seccionador, si se armó con el feed de Tienda). CATALOGO_TI_ARCHIVO: el feed de un archivo
    (las pruebas, sin red)."""
    from app.services import productos_ti  # noqa: PLC0415

    try:
        archivo = os.environ.get("CATALOGO_TI_ARCHIVO")
        if archivo:
            with open(archivo, encoding="utf-8", newline="") as f:
                catalogo = productos_ti.leer_catalogo(f)
        else:
            catalogo = productos_ti.descargar_catalogo()
        clasificador = st.clasificador_del_catalogo(catalogo)
        por_gtin = catalogo.por_gtin
        del catalogo
        return Seccionador(clasificador, por_gtin), True
    except Exception as e:  # noqa: BLE001
        print(f"!!! sin el feed de Tienda ({type(e).__name__}): cada producto queda en su sección de la semana "
              "anterior", flush=True)
        return Seccionador(), False


def leer_anterior(almacen: alm.Almacen, claves: list[str], cadena: str) -> dict[str, tuple] | None:
    """Código → (precio, moneda, subsección «Sección > Sub» o «Sección») de la cadena en la semana
    anterior; None si esa semana no la tuvo (no se compara)."""
    sufijo = f"/{cat.slug(cadena)}.json.gz"
    mias = [k for k in claves if k.endswith(sufijo) and "/al_dia/" not in k]
    if not mias:
        return None
    out: dict[str, tuple] = {}
    for k in mias:
        datos = cat.de_gzip(almacen.leer(k)) or {}
        seccion = datos.get("seccion") or cat.SIN_SECCION
        for f in datos.get("productos") or []:
            if isinstance(f, list) and len(f) == len(cat.COLUMNAS):
                sub = f"{seccion} > {f[cat.C_SUB]}" if f[cat.C_SUB] else (seccion if seccion != cat.SIN_SECCION else "")
                out[f[cat.C_CODIGO]] = (f[cat.C_PRECIO], f[cat.C_MONEDA], sub)
    return out


def armar_cadena(tienda: str, productos: dict[str, tuple], seccionador: Seccionador,
                 anterior: dict[str, tuple] | None) -> tuple[dict, dict]:
    """(los archivos por sección: sección → filas de cat.COLUMNAS, lo de la cadena para el índice). Pura
    salvo el clasificador."""
    nombre = cat.nombre_de_cadena(tienda)
    linea = st.LINEA_DE_LA_CADENA.get(nombre, ())
    por_seccion: dict[str, list] = {}
    for p in productos.values():
        sub = seccionador.de(p, linea, (anterior or {}).get(p[_CODIGO], (None, None, None))[2])
        seccion = cat.seccion_de(sub)
        fila = [p[_CODIGO], p[_NOMBRE], p[_MARCA], sub.split(" > ", 1)[1] if " > " in sub else "",
                p[_PRECIO], p[_LISTA], p[_MONEDA], p[_DISPONIBLE], p[_LINK]]
        por_seccion.setdefault(seccion, []).append(fila)
    previos = {k: (v[0], v[1]) for k, v in anterior.items()} if anterior is not None else None
    secciones: dict[str, list] = {}
    for seccion, filas in por_seccion.items():
        filas.sort(key=lambda f: (f[cat.C_NOMBRE].lower(), f[cat.C_CODIGO]))
        secciones[seccion] = cat.estadistica(filas, previos)
        subs: dict[str, list] = {}
        for f in filas:
            if f[cat.C_SUB]:
                subs.setdefault(f"{seccion} > {f[cat.C_SUB]}", []).append(f)
        for sub, de_la_sub in subs.items():
            secciones[sub] = cat.estadistica(de_la_sub, previos)
    una = next(iter(productos.values()), None)
    sucursal = una[_SUCURSAL] if una else ""
    sucursales = {p[_SUCURSAL] for p in productos.values()}
    datos = {
        "tienda": tienda, "productos": len(productos),
        "sucursal": sucursal if len(sucursales) == 1 and sucursal else None,
        "sucursal_nombre": (una[_SUC_NOMBRE] or sucursal) if una and len(sucursales) == 1 and sucursal else "",
        "sin_seccion": len(por_seccion.get(cat.SIN_SECCION, [])),
        "secciones": secciones,
    }
    return por_seccion, datos


def correr(carpeta: Path, fecha: str, almacen: alm.Almacen, seccionador: Seccionador | None = None,
           refs: dict[str, str] | None = None) -> dict:
    t0 = time.time()
    dt.date.fromisoformat(fecha)
    refs = referencias() if refs is None else refs
    con_tienda = True
    if seccionador is None:
        seccionador, con_tienda = seccionador_de_tienda()
    claves = almacen.listar(cat.PREFIJO)
    anteriores = [f for f in cat.fechas(claves) if f < fecha]
    anterior = anteriores[-1] if anteriores else None
    claves_anterior = [k for k in claves if anterior and k.startswith(f"{cat.PREFIJO}{anterior}/")]
    de_hoy = {k for k in claves if k.startswith(f"{cat.PREFIJO}{fecha}/") and k.endswith(".json.gz")}
    indice = almacen.leer_json(cat.clave_indice(fecha)) or {}
    cadenas = dict(indice.get("cadenas") or {})
    resumen: dict[str, dict] = {}
    archivos = peso = 0
    for ruta in jsonl_scrapeo.todos(carpeta):
        for tienda, productos in leer_jsonl(ruta, refs):
            nombre = cat.nombre_de_cadena(tienda)
            previos = leer_anterior(almacen, claves_anterior, nombre)
            por_seccion, datos = armar_cadena(tienda, productos, seccionador, previos)
            escritas = set()
            for seccion, filas in por_seccion.items():
                clave = cat.clave_seccion(fecha, seccion, nombre)
                comprimido = cat.a_gzip({"fecha": fecha, "cadena": nombre, "seccion": seccion,
                                         "sucursal": datos["sucursal"], "columnas": list(cat.COLUMNAS),
                                         "productos": filas})
                almacen.guardar(clave, comprimido)
                escritas.add(clave)
                archivos += 1
                peso += len(comprimido)
            # Lo de una corrida anterior de la misma fecha que ya no tiene productos de esa sección.
            for clave in de_hoy:
                if clave.endswith(f"/{cat.slug(nombre)}.json.gz") and clave not in escritas:
                    almacen.borrar(clave)
            cadenas[nombre] = datos
            resumen[nombre] = {"productos": datos["productos"], "secciones": len(por_seccion),
                               "sin_seccion": datos["sin_seccion"]}
            print(f"=== {nombre}: {datos['productos']:,} productos en {len(por_seccion)} secciones "
                  f"({datos['sin_seccion']:,} sin sección)".replace(",", "."), flush=True)
            del productos, por_seccion
    indice = {"fecha": fecha, "generado": dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).isoformat(timespec="seconds"),
              "anterior": anterior, "columnas": list(cat.COLUMNAS_INDICE), "con_tienda": con_tienda,
              "cadenas": cadenas}
    if cadenas:
        almacen.guardar_json(cat.clave_indice(fecha), indice)
    borrados = cat.a_borrar(almacen.listar(cat.PREFIJO), dt.date.fromisoformat(fecha))
    for k in borrados:
        almacen.borrar(k)
    return {"cadenas": resumen, "anterior": anterior, "con_tienda": con_tienda, "archivos": archivos,
            "mb": round(peso / 1e6, 1), "borrados": len(borrados), "segundos": round(time.time() - t0, 1)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, help="la carpeta de la corrida, con los JSONL de cada cadena")
    ap.add_argument("--fecha", required=True, help="AAAA-MM-DD (el lunes de la corrida)")
    ap.add_argument("--salida", help="dónde dejar cómo le fue (JSON)")
    ap.add_argument("--carpeta-local", help="sin la clave del Storage: la carpeta donde guardar")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    almacen = alm.AlmacenLocal(Path(a.carpeta_local)) if a.carpeta_local and not alm.hay_clave() else alm.abrir()
    try:
        r = correr(Path(a.dir), a.fecha, almacen)
    except Exception as e:  # noqa: BLE001
        import traceback  # noqa: PLC0415

        tb = traceback.extract_tb(e.__traceback__)
        donde = f" en {Path(tb[-1].filename).name}:{tb[-1].lineno}" if tb else ""
        r = {"error": f"{type(e).__name__}{donde}"}
        print(f"!!! El catálogo no se pudo armar: {r['error']}", flush=True)
    if a.salida:
        Path(a.salida).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    if "error" in r:
        return 1
    print(f"=== Catálogo de la competencia: {r['archivos']} archivos ({r['mb']} MB) en {r['segundos']} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
