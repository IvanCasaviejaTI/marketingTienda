#!/usr/bin/env python3
"""El control de precios de los lunes: ¿el precio del scrapeo es el que muestra la web?

Ivan (09/12/2026): «Lo más importante es que los precios correspondan realmente a los precios que se
muestran en la web… que no caigamos en lo mismo que teníamos hace unos días, de que había diferencias
entre los precios del scrapeo y los de las webs». La plataforma tiene que ser una sola: lo que se
aprendió en un lado se replica en los otros.

Toma N productos al azar de cada cadena del scrapeo total (en las que tienen sucursales, de la sucursal
de referencia de la plataforma: precio_por_sucursal.REFERENCIA_POR_DEFECTO) y los consulta en vivo con
el MISMO código del chequeo diario de las listas (watchlist_service.chequear_por_lotes y chequear_item,
que comparte lo suyo con la búsqueda en vivo). Cada producto da:

- igual: el mismo precio (hasta medio peso o un centavo de dólar, o el 0,5 %) y la misma moneda;
- distinto: otro precio u otra moneda;
- no aparece: el chequeo no lo encuentra (¿otro código que el del scrapeo?);
- no cargado: la cadena lo tiene, pero no en esa sucursal;
- sin respuesta: la cadena no contestó (no dice nada del precio).

La muestra la arma el scrapeo mientras escribe (Muestra: muestra_<cadena>.json, al lado del JSONL), así
no se vuelve a leer el JSONL (GDU son ~5 millones de filas, y el servidor de la plataforma tenía 0,1 CPU
hasta el 14/12/2026).
Si no está (una carpeta de antes) o se piden más productos de los que tiene, se lee el JSONL.

    python scripts/verificar_precios.py --dir DIR [--n 15] [--cadenas GDU SanRoque] [--salida F.json]

Deja DIR/verificacion_precios.json: por cadena, cuántos se miraron y cómo dio cada uno, y el detalle de
cada producto, con los dos precios y su link (para quien lo diagnostica). El veredicto de los lunes
(veredicto_scrapeo.py) usa solo los conteos: una cadena con otro precio que la web es HAY QUE ARREGLAR y
abre un pedido técnico para el soporte. Sale con 0 si pudo mirar, aunque haya diferencias (las dice el
veredicto).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import random
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

AQUI = Path(__file__).resolve().parent
for _carpeta in (AQUI.parent, AQUI):
    if str(_carpeta) not in sys.path:
        sys.path.insert(0, str(_carpeta))

import jsonl_scrapeo  # noqa: E402  (vive al lado; solo biblioteca estándar)
from veredicto_scrapeo import DEL_LUNES, REFERENCIA_GDU_DEL_LUNES  # noqa: E402  (vive al lado; solo biblioteca estándar)

log = logging.getLogger("control_de_precios")

N = 15
ARCHIVO = "verificacion_precios.json"
# GDU es un archivo con tres cadenas (y una sucursal de referencia cada una).
PARTES = {"GDU": ("Disco", "Devoto", "Geant")}
# Las de los lunes cuyas filas dicen otro nombre que su clave (09/12/2026): la clave va sin espacios (el
# .sh separa las cadenas por espacio) y las filas, con el nombre de Buscar precios, que es el que busca el
# chequeo diario.
NOMBRE_EN_LAS_FILAS = {"ZonaTecno": "Zona Tecno", "EstacionHogar": "Estación Hogar", "SuperEnCasa": "Super en Casa"}
ESTADOS = ("igual", "distinto", "no_aparece", "no_cargado", "sin_respuesta")
CONCURRENCIA = 6      # productos que se miran a la vez de a uno (de cadenas distintas, salteadas)
TOPE_POR_PRODUCTO = 90  # segundos
UY = timezone(timedelta(hours=-3))  # Montevideo: UTC-3 todo el año


def referencias() -> dict[str, str]:
    """La sucursal de referencia de cada cadena con sucursales (la que sigue el chequeo diario
    mientras la lista no elija otra). De Disco y Devoto, una de Maldonado, y de Géant, Nuevocentro: las
    del adjunto del mail, lo que usa pricing (veredicto_scrapeo.SUCURSALES_GDU_DEL_ADJUNTO, 14/12/2026;
    desde el 29/12/2026 el lunes baja todas y estas siguen siendo la referencia)."""
    from app.services.precio_por_sucursal import REFERENCIA_POR_DEFECTO  # noqa: PLC0415

    return {**REFERENCIA_POR_DEFECTO, **REFERENCIA_GDU_DEL_LUNES}


def partes_de(cadena: str) -> tuple[str, ...]:
    return PARTES.get(cadena) or (NOMBRE_EN_LAS_FILAS.get(cadena, cadena),)


def grupo_de(cadena_de_la_fila: str) -> str:
    """«GDU» para Disco, Devoto y Géant; «ZonaTecno» para «Zona Tecno» (NOMBRE_EN_LAS_FILAS); la misma
    cadena para las demás."""
    grupo = next((g for g, ps in PARTES.items() if cadena_de_la_fila in ps), None)
    return grupo or next((k for k, v in NOMBRE_EN_LAS_FILAS.items() if v == cadena_de_la_fila), cadena_de_la_fila)


def archivo_de_muestra(carpeta: Path, cadena: str) -> Path:
    return carpeta / f"muestra_{cadena.replace('/', '_')}.json"


# ── La muestra ────────────────────────────────────────────────────────────

class Muestra:
    """N filas al azar de cada cadena, sorteadas mientras se escriben (reservorio): en las que tienen
    sucursales, solo las de su sucursal de referencia. La arma scrapeo_total.Salida fila por fila (bajo
    su candado) y la guarda al terminar bien; también sirve para leer un JSONL."""

    def __init__(self, n: int = N, refs: dict[str, str] | None = None, azar: random.Random | None = None):
        self.n = n
        self.refs = refs or {}
        self.azar = azar or random.Random()
        self.vistas: Counter = Counter()
        self.filas: dict[str, list[dict]] = {}

    def ofrecer(self, fila: dict) -> None:
        cadena = fila.get("cadena") or ""
        ref = self.refs.get(cadena)
        if (ref is not None and fila.get("sucursal_id") != ref) or fila.get("precio") is None:
            return
        self.vistas[cadena] += 1
        elegidas = self.filas.setdefault(cadena, [])
        if len(elegidas) < self.n:
            elegidas.append(fila)
        else:
            j = self.azar.randrange(self.vistas[cadena])
            if j < self.n:
                elegidas[j] = fila

    def como_dict(self) -> dict:
        return {"n": self.n, "vistas": dict(self.vistas), "filas": self.filas}

    def guardar(self, ruta: Path) -> None:
        tmp = ruta.with_name(ruta.name + ".tmp")
        tmp.write_text(json.dumps(self.como_dict(), ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, ruta)


def muestra_del_jsonl(ruta: Path, cadena: str, n: int, refs: dict[str, str], azar: random.Random) -> Muestra:
    """La muestra leyendo el JSONL entero (una pasada; solo se leen las filas de la sucursal de
    referencia: GDU tarda ~20 s en una PC)."""
    m = Muestra(n, refs, azar)
    patrones = [f'"sucursal_id": "{refs[p]}"' for p in partes_de(cadena) if p in refs]
    with jsonl_scrapeo.abrir(ruta, errors="replace") as f:
        for linea in f:
            if patrones and not any(p in linea for p in patrones):
                continue
            try:
                m.ofrecer(json.loads(linea))
            except ValueError:
                continue
    return m


def tomar_muestra(carpeta: Path, cadena: str, n: int, refs: dict[str, str], azar: random.Random) -> dict[str, list[dict]]:
    """{cadena de la fila: filas} de una cadena de los lunes: la que dejó el scrapeo o, si no está o
    tiene menos de las que se piden (y la cadena tiene más), la del JSONL. Vacío si no hay ninguna."""
    guardada = None
    ruta = archivo_de_muestra(carpeta, cadena)
    if ruta.is_file():
        try:
            guardada = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            guardada = None
    if isinstance(guardada, dict) and isinstance(guardada.get("filas"), dict):
        vistas, filas = guardada.get("vistas") or {}, guardada["filas"]
        if all(len(filas.get(p) or []) >= min(n, vistas.get(p) or 0) for p in partes_de(cadena)):
            return {p: azar.sample(filas[p], min(n, len(filas[p]))) for p in partes_de(cadena) if filas.get(p)}
    jsonl = jsonl_scrapeo.ruta_de(carpeta, cadena)
    if not jsonl.exists():
        return {}
    m = muestra_del_jsonl(jsonl, cadena, n, refs, azar)
    return {p: m.filas[p] for p in partes_de(cadena) if m.filas.get(p)}


# ── La comparación ────────────────────────────────────────────────────────

def mismo_precio(a: float, b: float, moneda: str) -> bool:
    """Iguales hasta medio peso (o un centavo de dólar) o el 0,5 %: el redondeo, y la cotización de
    un sitio que se movió un poco entre el scrapeo y el control."""
    return abs(a - b) <= max(0.5 if moneda == "UYU" else 0.01, 0.005 * max(abs(a), abs(b)))


def comparar(fila: dict, vivo, no_cargado: str, sin_respuesta: str) -> dict:
    """Un producto del scrapeo contra lo que dio el chequeo diario."""
    salida = {"cadena": fila.get("cadena"), "sku": fila.get("sku"), "nombre": fila.get("nombre"),
              "sucursal": fila.get("sucursal"), "scrapeo": fila.get("precio"), "moneda": fila.get("moneda") or "UYU",
              "web": None, "moneda_web": None, "url": fila.get("url")}
    if vivo == no_cargado:
        return {**salida, "estado": "no_cargado"}
    if vivo == sin_respuesta:
        return {**salida, "estado": "sin_respuesta"}
    if vivo is None or isinstance(vivo, str) or vivo.precio is None:
        return {**salida, "estado": "no_aparece"}
    salida.update(web=vivo.precio, moneda_web=vivo.moneda or "UYU")
    if vivo.sku and str(vivo.sku) != str(fila.get("sku")):
        salida["sku_web"] = vivo.sku
    igual = (salida["moneda_web"] == salida["moneda"]
             and mismo_precio(float(fila["precio"]), float(vivo.precio), salida["moneda"]))
    return {**salida, "estado": "igual" if igual else "distinto"}


def _termino(fila: dict) -> str:
    """Con qué lo buscaría el chequeo diario (relacionados.termino_para_seguir): en GDU, su número de
    producto; en el resto, su nombre."""
    if grupo_de(fila.get("cadena") or "") == "GDU" and str(fila.get("sku") or "").isdigit():
        return str(fila["sku"])
    return (fila.get("nombre") or "")[:200]


def item_de(i: int, fila: dict) -> SimpleNamespace:
    """Un producto del scrapeo como un ítem de una lista (lo que mira el chequeo diario)."""
    return SimpleNamespace(
        id=i, tienda=fila.get("cadena"), sku=str(fila["sku"]) if fila.get("sku") else None,
        sucursal_id=fila.get("sucursal_id"), sucursal_nombre=fila.get("sucursal"), nombre=fila.get("nombre") or "",
        url=fila.get("url") or "", termino_busqueda=_termino(fila), moneda=fila.get("moneda") or "UYU",
        precio_actual=fila.get("precio"),
    )


async def chequear(filas: list[dict], concurrencia: int = CONCURRENCIA, tope: float = TOPE_POR_PRODUCTO) -> list[dict]:
    """Cada fila, con el chequeo diario: primero todo lo que va en lote (por código), después el resto
    de a uno, `concurrencia` a la vez, salteando cadenas (así no son seis pedidos seguidos al mismo
    sitio)."""
    from app.services import watchlist_service as ws  # noqa: PLC0415

    items = [item_de(i, fila) for i, fila in enumerate(filas, start=1)]
    try:
        vivos = await ws.chequear_por_lotes(items)
    except Exception as exc:  # noqa: BLE001
        log.warning("el chequeo en lote falló entero, va todo de a uno — %s", exc)
        vivos = {}
    turno: Counter = Counter()
    faltan = []
    for it in items:
        if it.id not in vivos:
            turno[it.tienda] += 1
            faltan.append((turno[it.tienda], it))
    faltan.sort(key=lambda x: (x[0], x[1].tienda))
    semaforo = asyncio.Semaphore(concurrencia)

    async def uno(it):
        async with semaforo:
            try:
                return it.id, await asyncio.wait_for(ws.chequear_item(it), tope)
            except Exception as exc:  # noqa: BLE001  (pasó su tope o algo que no se esperaba)
                log.warning("%s %s: no se pudo mirar — %s", it.tienda, it.sku, type(exc).__name__)
                return it.id, ws.SIN_RESPUESTA

    for i, r in await asyncio.gather(*(uno(it) for _, it in faltan)):
        vivos[i] = r
    return [comparar(fila, vivos.get(it.id), ws.NO_CARGADO, ws.SIN_RESPUESTA) for it, fila in zip(items, filas)]


def _conteo(productos: list[dict]) -> dict:
    estados = Counter(p["estado"] for p in productos)
    return {"muestra": len(productos), **{e: estados.get(e, 0) for e in ESTADOS}}


def resumir(productos: list[dict], cadenas: list[str]) -> dict:
    """Los conteos de cada cadena de los lunes (GDU, con los de Disco, Devoto y Géant aparte). Una
    cadena sin muestra (no corrió, o 0 filas) va con muestra 0."""
    salida = {}
    for cadena in cadenas:
        suyos = [p for p in productos if grupo_de(p.get("cadena") or "") == cadena]
        salida[cadena] = _conteo(suyos)
        if cadena in PARTES:
            salida[cadena]["partes"] = {p: _conteo([x for x in suyos if x["cadena"] == p]) for p in PARTES[cadena]}
    return salida


def linea(cadena: str, c: dict) -> str:
    if not c["muestra"]:
        return f"{cadena}: sin muestra (no hay filas del scrapeo)"
    partes = [f"{c['igual']} de {c['muestra']} iguales a la web"]
    nombres = {"distinto": "con otro precio", "no_aparece": "no aparecen", "no_cargado": "no cargados en su sucursal",
               "sin_respuesta": "sin respuesta"}
    partes += [f"{c[e]} {nombres[e]}" for e in ESTADOS[1:] if c[e]]
    return f"{cadena}: " + ", ".join(partes)


# ── El programa ───────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, help="la carpeta del scrapeo total (sus JSONL y sus muestras)")
    ap.add_argument("--n", type=int, default=N, help=f"productos por cadena (por defecto, {N})")
    ap.add_argument("--cadenas", nargs="*", help=f"por defecto, las de los lunes: {' '.join(DEL_LUNES)}")
    ap.add_argument("--salida", help=f"por defecto, DIR/{ARCHIVO}")
    ap.add_argument("--semilla", type=int, help="para repetir el mismo sorteo")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    # Los módulos de la app piden estas variables al importarse. En el servidor están; si no (la
    # reproducción del soporte), valores de relleno, como precios_de_la_semana.sh: no se conecta a ninguna base.
    os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://relleno:relleno@localhost:5432/relleno")
    os.environ.setdefault("APP_SECRET_KEY", "relleno")
    os.environ.setdefault("ENCRYPTION_KEY", "Y2q_vIGd2FgQ4CqY3Fh3du3ZehOWmx4pVHPfpJC44bA=")

    t0 = time.time()
    carpeta = Path(args.dir)
    cadenas = list(args.cadenas or DEL_LUNES)
    azar = random.Random(args.semilla)
    refs = referencias()
    filas: list[dict] = []
    for cadena in cadenas:
        for suyas in tomar_muestra(carpeta, cadena, args.n, refs, azar).values():
            filas += suyas
    log.info("control de precios: %d productos de %d cadenas", len(filas), len(cadenas))
    productos = asyncio.run(chequear(filas)) if filas else []
    resumen = resumir(productos, cadenas)
    resultado = {"fecha": datetime.now(UY).isoformat(timespec="seconds"), "n": args.n,
                 "segundos": round(time.time() - t0), "cadenas": resumen, "productos": productos}
    salida = Path(args.salida) if args.salida else carpeta / ARCHIVO
    salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    for cadena in cadenas:
        print(linea(cadena, resumen[cadena]), flush=True)
    print(f"Listo en {resultado['segundos']} s: {salida}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
