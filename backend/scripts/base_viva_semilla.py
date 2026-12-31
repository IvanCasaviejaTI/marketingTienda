#!/usr/bin/env python3
"""La semilla de la base viva de productos de la competencia (app/services/base_viva.py): la última extracción
completa, una fila por producto y cadena, fusionada con lo que ya hay en la base (nunca la pisa: gana lo visto más
recientemente, y los veredictos no se tocan).

Ivan (31/12/2026): «podés usar para esto la última extracción que ya se hizo, con todas las mejoras nuevas que
pusimos hoy de activo/no activo o última modificación».

    # La primera vez: los Excel del scrapeo total de la semana en el Drive del Escuadrón
    # («Precios de la competencia/<semana>», una fila por producto y sucursal)
    python scripts/base_viva_semilla.py --excel-drive [--semana 2026-12-29] --subir

    # Cada lunes (precios_en_la_plataforma.py, después del catálogo de la competencia): los JSONL de la corrida, que
    # traen «Disponible» y «Precio sin cambios desde», con la sección de Tienda del catálogo de la semana
    python scripts/base_viva_semilla.py --jsonl /tmp/precios --fecha 2027-01-04 --secciones --subir

    # O el catálogo de una semana que ya pasó (sin «Precio sin cambios desde»)
    python scripts/base_viva_semilla.py --catalogo 2027-01-04 --subir

    # Para probar o medir en una PC: Excel de una carpeta y la base en otra carpeta (nada al Drive)
    python scripts/base_viva_semilla.py --excel-carpeta D --fecha 2026-12-29 --salida X [--secciones]

De cada producto queda el precio de una sola sucursal: en las que tienen sucursales, la de referencia de la plataforma
(PREFERIDAS: las de Montevideo de precio_por_sucursal.REFERENCIA_POR_DEFECTO); si en esa no está, la primera. Las
filas con «Disponible» (desde el 30/12/2026) lo traen; los Excel de antes, «sin dato». «Precio sin cambios desde» lo
lleva la base sola de una semana a otra (base_viva.fusionar) y, cuando la cadena lo dice (la historia de los precios),
se toma de ahí.

`--subir` escribe en el Drive con el permiso de las variables de entorno (el servidor) o el de
~/.core-tienda/drive_escuadron.json (una PC). Sin `--subir` ni `--salida`, solo cuenta. Deja en --informe cómo le
fue (JSON). Nunca escribe el texto de un error (puede traer una dirección).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo

AQUI = Path(__file__).resolve().parent
for _ruta in (str(AQUI.parent), str(AQUI)):
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)

from app.services import base_viva as bv  # noqa: E402
from app.services import base_viva_drive as bvd  # noqa: E402

_UY = ZoneInfo("America/Montevideo")

# El nombre del Excel → el de las filas (el `tienda` de la búsqueda en vivo): scrapeo_por_sucursal.CADENAS.
NOMBRE_EN_LAS_FILAS = {
    "Disco": "Disco", "Devoto": "Devoto", "Géant": "Geant", "Ta-Ta": "Ta-Ta", "El Dorado": "ElDorado", "LOi": "LOi",
    "FarmaShop": "FarmaShop", "Pigalle": "Pigalle", "Electrohogar": "Electrohogar", "Cover Company": "CoverCompany",
    "Farmacity": "Farmacity", "San Roque": "SanRoque", "El Clon": "ElClon", "Mosca": "Mosca", "Divino": "Divino",
    "Botiga": "Botiga", "DIMM": "DIMM", "Stienda": "Stienda", "Zona Tecno": "Zona Tecno", "AMV": "AMV",
    "Fama": "Fama", "Estación Hogar": "Estación Hogar", "Super en Casa": "Super en Casa", "Sodimac": "Sodimac",
}
# La sucursal de cada cadena cuyo precio queda (por un pedazo de su nombre, sin tildes): las de Montevideo que usa
# la plataforma por defecto (precio_por_sucursal.REFERENCIA_POR_DEFECTO).
PREFERIDAS = {"Disco": "scoseria", "Devoto": "malvin", "Geant": "nuevocentro", "Ta-Ta": "montevideo",
              "ElDorado": "montevideo"}
_ARCHIVO = re.compile(r"^Precios (.+?) (\d{4}-\d{2}-\d{2})(?: \(parte (\d+) de (\d+)\))?\.xlsx$")
_DISPONIBLE = {"si": bv.SI, "sí": bv.SI, "no": bv.NO}


def _norm(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto or ""))
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).lower().split())


def _numero(valor) -> float | None:
    try:
        n = round(float(valor), 2)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _texto(valor, largo: int = 300) -> str | None:
    t = " ".join(str(valor or "").split())[:largo]
    return t or None


def cuando_de(fecha: str) -> dt.datetime:
    """La medianoche de Montevideo de esa fecha, con zona (el momento en que «se vio» lo de la extracción). Pura."""
    return dt.datetime.combine(dt.date.fromisoformat(fecha), dt.time(0, 0), _UY).astimezone(dt.timezone.utc)


def archivos_por_cadena(nombres: list[str]) -> dict[str, list[str]]:
    """Nombre de las filas → sus Excel (las partes en orden). Los que no son de una cadena conocida, afuera. Pura."""
    salida: dict[str, list[tuple[int, str]]] = {}
    for n in nombres:
        m = _ARCHIVO.match(unicodedata.normalize("NFC", n))
        if not m or m.group(1) not in NOMBRE_EN_LAS_FILAS:
            continue
        salida.setdefault(NOMBRE_EN_LAS_FILAS[m.group(1)], []).append((int(m.group(3) or 1), n))
    return {c: [n for _, n in sorted(v)] for c, v in salida.items()}


def fecha_de(nombres: list[str]) -> str | None:
    fechas = sorted({m.group(2) for n in nombres if (m := _ARCHIVO.match(unicodedata.normalize("NFC", n)))})
    return fechas[-1] if fechas else None


def filas_de_excel(ruta: Path):
    """Las filas de la hoja «Precios» como dicts por encabezado normalizado (sucursal, sku, codigo de barras,
    producto, marca, categoria, moneda, precio, precio sin descuento, disponible, link). De a una, sin cargar el
    archivo entero."""
    import openpyxl  # noqa: PLC0415

    wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    try:
        ws = wb["Precios"] if "Precios" in wb.sheetnames else wb.worksheets[0]
        filas = ws.iter_rows(values_only=True)
        cabeza = [_norm(c) for c in next(filas, ())]
        for valores in filas:
            yield dict(zip(cabeza, valores))
    finally:
        wb.close()


def elegir(filas, cadena: str) -> dict[str, dict]:
    """Código → la fila que queda: la de la sucursal preferida, si aparece; si no, la primera. Pura."""
    preferida = PREFERIDAS.get(cadena)
    elegidas: dict[str, dict] = {}
    de_la_preferida: set[str] = set()
    for f in filas:
        codigo = _texto(f.get("sku"), 80)
        if not codigo or not _texto(f.get("producto")) or _numero(f.get("precio")) is None:
            continue
        es = bool(preferida) and preferida in _norm(f.get("sucursal"))
        if codigo not in elegidas or (es and codigo not in de_la_preferida):
            elegidas[codigo] = f
            if es:
                de_la_preferida.add(codigo)
    return elegidas


def producto_de_fila(cadena: str, codigo: str, f: dict, visto: dt.datetime, seccion: str | None = None
                     ) -> bv.ProductoBase:
    """Un ProductoBase de una fila del Excel (o del catálogo, con los mismos nombres de columna). Pura."""
    nombre = _texto(f.get("producto")) or ""
    disponible = _DISPONIBLE.get(_norm(f.get("disponible")), bv.SIN_DATO)
    desde = bv.fecha_desde(f.get("precio sin cambios desde") or f.get("precio desde"))
    return bv.ProductoBase(
        id=bv.id_de(cadena, codigo), cadena=cadena, codigo=codigo, nombre=nombre,
        marca=_texto(f.get("marca"), 80), tamano=bv.tamano_de(nombre), link=_texto(f.get("link"), 500),
        precio=_numero(f.get("precio")), precio_lista=_numero(f.get("precio sin descuento")),
        moneda=_texto(f.get("moneda"), 8) or "UYU", visto_en=visto, disponible=disponible,
        precio_sin_cambios_desde=desde, seccion_ti=seccion or None, barcode=_texto(f.get("codigo de barras"), 20),
    )


class Secciones:
    """La sección de Tienda de cada producto, como el catálogo de la competencia (secciones_ti, con el feed de
    Tienda). Sin el feed, ninguna."""

    def __init__(self, activa: bool):
        self.seccionador = None
        if activa:
            import catalogo_competencia as cc  # noqa: PLC0415  (vive al lado)

            self.cc = cc
            self.seccionador, ok = cc.seccionador_de_tienda()
            if not ok:
                self.seccionador = None

    def de(self, cadena: str, codigo: str, f: dict) -> str | None:
        if self.seccionador is None:
            return None
        from app.services import catalogo_competencia as cat  # noqa: PLC0415
        from app.services import secciones_ti as st  # noqa: PLC0415

        linea = st.LINEA_DE_LA_CADENA.get(cat.nombre_de_cadena(cadena), ())
        p = (codigo, _texto(f.get("producto")) or "", _texto(f.get("marca")) or "", _texto(f.get("categoria")) or "",
             None, None, None, None, None, _texto(f.get("codigo de barras")) or "", "", "")
        return self.seccionador.de(p, linea, None) or None


# --------------------------------------------------------------------------- las fuentes

def de_carpeta(carpeta: Path, fecha: str | None, secciones: Secciones):
    """(cadena, productos, fecha) de los Excel de una carpeta, cadena por cadena."""
    nombres = [p.name for p in carpeta.glob("*.xlsx")]
    fecha = fecha or fecha_de(nombres)
    visto = cuando_de(fecha)
    for cadena, archivos in sorted(archivos_por_cadena(nombres).items()):
        def filas():
            for a in archivos:
                yield from filas_de_excel(carpeta / a)
        elegidas = elegir(filas(), cadena)
        yield cadena, [producto_de_fila(cadena, c, f, visto, secciones.de(cadena, c, f)) for c, f in elegidas.items()]


def de_drive(semana: str | None, secciones: Secciones, drive=None):
    """Lo mismo, bajando de a un Excel de «Precios de la competencia/<semana>» del Drive (solo lectura) a una
    carpeta temporal que se borra al terminar cada cadena."""
    import tempfile  # noqa: PLC0415

    import drive_escuadron as de  # noqa: PLC0415

    d = drive or de.Drive.conectar(**({} if de.hay_drive() else {"archivo": de.CREDENCIALES}))
    raiz = d.listar(de.consulta(de.RAIZ, "root", carpeta=True))
    if not raiz:
        raise SystemExit("No está la carpeta «Precios de la competencia» en el Drive")
    semanas = [s for s in d.listar(de.consulta(None, raiz[0]["id"], carpeta=True)) if de.es_semana(s["name"])]
    elegida = next((s for s in semanas if s["name"] == semana), None) if semana else (semanas[-1] if semanas else None)
    if elegida is None:
        raise SystemExit(f"No está la semana {semana or '(ninguna)'} en el Drive")
    archivos = {f["name"]: f for f in d.listar(de.consulta(None, elegida["id"]))}
    visto = cuando_de(fecha_de(list(archivos)) or elegida["name"])
    for cadena, nombres in sorted(archivos_por_cadena(list(archivos)).items()):
        with tempfile.TemporaryDirectory() as tmp:
            rutas = []
            for n in nombres:
                ruta = Path(tmp) / f"{len(rutas)}.xlsx"
                r = d.api("GET", f"files/{archivos[n]['id']}", params={"alt": "media"}, timeout=(15, 600), stream=True)
                with open(ruta, "wb") as out:
                    for parte in r.iter_content(1 << 20):
                        out.write(parte)
                rutas.append(ruta)

            def filas():
                for ruta in rutas:
                    yield from filas_de_excel(ruta)
            elegidas = elegir(filas(), cadena)
            yield cadena, [producto_de_fila(cadena, c, f, visto, secciones.de(cadena, c, f))
                           for c, f in elegidas.items()]


_SKU = re.compile(r'"sku": "((?:[^"\\]|\\.)*)"')


def link_sin_consulta(url: str | None) -> str | None:
    """El link sin lo que va después de «?» (el ?sc= de la sucursal en GDU); lo de «#» queda (Super en Casa lo
    necesita): scrapeo_por_sucursal.link_sin_consulta. Pura."""
    if not url:
        return None
    base, numeral, fragmento = url.partition("#")
    return base.split("?")[0] + numeral + fragmento


def de_jsonl(carpeta: Path, fecha: str, secciones: dict | None = None):
    """Los lunes: de los JSONL del scrapeo total (los de la corrida, antes de que se borren), que traen «Disponible»
    y «Precio sin cambios desde». De cada código, la fila de la sucursal de referencia del control
    (verificar_precios.referencias) o, si en esa no está, la primera; las demás filas se saltean leyendo solo el
    principio de la línea (GDU son millones). `secciones`: (cadena, código) → sección de Tienda (del catálogo de la
    misma semana)."""
    import catalogo_competencia as cc  # noqa: PLC0415  (viven al lado)
    import jsonl_scrapeo  # noqa: PLC0415

    refs = cc.referencias()
    visto = cuando_de(fecha)
    secciones = secciones or {}
    for ruta in jsonl_scrapeo.todos(carpeta):
        por_cadena: dict[str, dict[str, tuple[bool, bv.ProductoBase]]] = {}
        with jsonl_scrapeo.abrir(ruta, errors="replace") as f:
            for linea in f:
                cabeza = cc._cabeza(linea)
                r = None
                if cabeza is None:
                    try:
                        r = json.loads(linea)
                    except ValueError:
                        continue
                    cabeza = (str(r.get("cadena") or ""), str(r.get("sucursal_id") or ""))
                cadena, sucursal = cabeza
                if not cadena:
                    continue
                es_ref = refs.get(cadena) is not None and sucursal == refs[cadena]
                elegidas = por_cadena.setdefault(cadena, {})
                if not es_ref and r is None:
                    m = _SKU.search(linea)
                    if m and m.group(1) in elegidas:
                        continue
                if r is None:
                    try:
                        r = json.loads(linea)
                    except ValueError:
                        continue
                codigo = _texto(r.get("sku"), 80)
                if not codigo or (codigo in elegidas and (elegidas[codigo][0] or not es_ref)):
                    continue
                fila = {"producto": r.get("nombre"), "marca": r.get("marca"), "precio": r.get("precio"),
                        "precio sin descuento": r.get("precio_lista"), "moneda": r.get("moneda"),
                        "disponible": r.get("disponible"), "precio desde": r.get("precio_desde"),
                        "link": link_sin_consulta(r.get("url")), "codigo de barras": r.get("barcode")}
                if not _texto(fila["producto"]) or _numero(fila["precio"]) is None:
                    continue
                elegidas[codigo] = (es_ref, producto_de_fila(cadena, codigo, fila, visto,
                                                             secciones.get((cadena, codigo))))
        for cadena, elegidas in sorted(por_cadena.items()):
            yield cadena, [p for _, p in elegidas.values()]
        del por_cadena


def secciones_del_catalogo(fecha: str) -> dict[tuple[str, str], str]:
    """(cadena, código) → «Sección > Subsección» del catálogo de la competencia de esa semana, si ya está. {} si no."""
    try:
        return {(p.cadena, p.codigo): p.seccion_ti for _, ps in de_catalogo(fecha) for p in ps if p.seccion_ti}
    except Exception as e:  # noqa: BLE001  (sin el Storage: sin secciones, la base sigue)
        print(f"!!! sin las secciones del catálogo ({type(e).__name__})", flush=True)
        return {}


def de_catalogo(fecha: str):
    """Del catálogo de la competencia de la semana (catalogo/<fecha>/<sección>/<cadena>.json.gz en el Storage de los
    precios): ya tiene una fila por producto (la de la sucursal de referencia) y la sección de Tienda."""
    import almacen_precios as alm  # noqa: PLC0415

    from app.services import catalogo_competencia as cat  # noqa: PLC0415

    almacen = alm.abrir()
    filas_de = {v: k for k, v in cat.NOMBRE_DE.items()}   # «Géant» → «Geant»
    visto = cuando_de(fecha)
    por_cadena: dict[str, list[bv.ProductoBase]] = {}
    for clave in almacen.listar(f"{cat.PREFIJO}{fecha}/"):
        if not clave.endswith(".json.gz") or "/al_dia/" in clave:
            continue
        datos = cat.de_gzip(almacen.leer(clave)) or {}
        if datos.get("columnas") != list(cat.COLUMNAS):
            continue
        cadena = filas_de.get(datos.get("cadena"), datos.get("cadena"))
        seccion = datos.get("seccion")
        seccion = None if seccion in (None, cat.SIN_SECCION) else seccion
        for f in datos.get("productos") or []:
            fila = dict(zip(("sku", "producto", "marca", "sub", "precio", "precio sin descuento", "moneda",
                             "disponible", "link"), f))
            sub = f"{seccion} > {fila['sub']}" if seccion and fila.get("sub") else seccion
            por_cadena.setdefault(cadena, []).append(producto_de_fila(cadena, str(fila["sku"]), fila, visto, sub))
    yield from sorted(por_cadena.items())


# --------------------------------------------------------------------------- correr

def fijos_para(subir: bool, salida: Path | None):
    if salida is not None:
        return bvd.FijosEnCarpeta(salida)
    if not subir:
        return None
    from app.services import almacen  # noqa: PLC0415

    a = almacen.preparar_para_un_script()
    if a is None or not isinstance(a.donde, almacen.EnDrive):
        raise SystemExit("Sin permiso del Drive del Escuadrón (DRIVE_ESCUADRON_* o autorizar_drive.py)")
    return bvd.FijosEnDrive(a)


def correr(fuente, fijos, descripcion: dict) -> dict:
    """Fusiona cada cadena de la fuente con la base (la de `fijos`, o una en memoria) y la guarda. Devuelve cómo le
    fue."""
    t0 = time.time()
    base = bvd.BaseEnDrive(fijos, guardar_cada_s=None, cargar_en_hilo=False)
    if fijos is not None and not base.cargar():
        raise RuntimeError(f"no se pudo leer la base de antes ({base.error})")
    por_cadena: dict[str, dict] = {}
    for cadena, productos in fuente:
        cambiaron = base._agregar(productos)
        por_cadena[cadena] = {"filas": len(productos), "cambiaron": cambiaron,
                              "disponible": sum(1 for p in productos if p.disponible != bv.SIN_DATO),
                              "con_seccion": sum(1 for p in productos if p.seccion_ti)}
        print(f"=== {cadena}: {len(productos):,} productos ({cambiaron:,} nuevos o cambiados)".replace(",", "."),
              flush=True)
    base._indice["semilla"] = {**descripcion, "cadenas": {c: d["filas"] for c, d in por_cadena.items()},
                               "productos": sum(d["filas"] for d in por_cadena.values()),
                               "hecha": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    for cadena in por_cadena:
        base._sucias.add(bvd.clave_cadena(cadena))
    escritos = base.guardar() if fijos is not None else 0
    estado = base._estado()
    return {"cadenas": por_cadena, "productos": estado["productos"], "veredictos": estado["veredictos"],
            "archivos": escritos, "bytes": estado["bytes_en_drive"], "segundos": round(time.time() - t0, 1)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    fuente = ap.add_mutually_exclusive_group(required=True)
    fuente.add_argument("--excel-drive", action="store_true", help="los Excel de la semana en el Drive")
    fuente.add_argument("--excel-carpeta", help="los Excel de una carpeta")
    fuente.add_argument("--catalogo", metavar="FECHA", help="el catálogo de la competencia de esa semana")
    fuente.add_argument("--jsonl", metavar="CARPETA", help="los JSONL del scrapeo total (la corrida de los lunes)")
    ap.add_argument("--semana", help="con --excel-drive, la carpeta de la semana (AAAA-MM-DD); sin, la última")
    ap.add_argument("--fecha", help="con --excel-carpeta o --jsonl, la fecha de la extracción")
    ap.add_argument("--secciones", action="store_true",
                    help="la sección de Tienda de cada producto (con Excel, baja el feed; con --jsonl, la del catálogo)")
    ap.add_argument("--subir", action="store_true", help="fusiona y escribe en el Drive del Escuadrón")
    ap.add_argument("--salida", help="la base en una carpeta (para probar o medir), en vez del Drive")
    ap.add_argument("--informe", help="dónde dejar cómo le fue (JSON)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        fijos = fijos_para(a.subir, Path(a.salida) if a.salida else None)
        if a.catalogo:
            origen, descripcion = de_catalogo(a.catalogo), {"fuente": "catálogo de la competencia", "fecha": a.catalogo}
        elif a.jsonl:
            if not a.fecha:
                raise SystemExit("--jsonl va con --fecha")
            origen = de_jsonl(Path(a.jsonl), a.fecha, secciones_del_catalogo(a.fecha) if a.secciones else None)
            descripcion = {"fuente": "scrapeo total de los lunes", "fecha": a.fecha}
        else:
            secciones = Secciones(a.secciones)
            if a.excel_drive:
                origen = de_drive(a.semana, secciones)
                descripcion = {"fuente": "Excel del scrapeo total en el Drive", "fecha": a.semana or "la última"}
            else:
                carpeta = Path(a.excel_carpeta)
                fecha = a.fecha or fecha_de([p.name for p in carpeta.glob("*.xlsx")])
                origen = de_carpeta(carpeta, fecha, secciones)
                descripcion = {"fuente": "Excel del scrapeo total", "fecha": fecha}
        r = correr(origen, fijos, descripcion)
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        import traceback  # noqa: PLC0415

        tb = traceback.extract_tb(e.__traceback__)
        donde = f" en {Path(tb[-1].filename).name}:{tb[-1].lineno}" if tb else ""
        r = {"error": f"{type(e).__name__}{donde}"}
        print(f"!!! La base viva no se pudo sembrar: {r['error']}", flush=True)
    if a.informe:
        Path(a.informe).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    if "error" in r:
        return 1
    print(f"=== Base viva: {r['productos']:,} productos, {r['archivos']} archivos ({r['bytes'] / 1e6:.1f} MB) "
          f"en {r['segundos']} s".replace(",", "."), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
