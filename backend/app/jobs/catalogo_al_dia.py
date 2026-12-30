"""Poner al día una sección de una cadena a mitad de semana, en un proceso aparte (app/core/aparte.py).

Lo lanza app/services/catalogo_competencia.pedir_al_dia, de a uno por vez; al terminar, el proceso le
devuelve al sistema toda la memoria que usó.

    python -m app.jobs.catalogo_al_dia   (por la entrada estándar, un JSON)

    {"fecha": "2026-12-28", "seccion": "Almacén" | "Almacén > Galletas", "cadena": "Disco",
     "tienda": "Disco", "sucursal": "105" | null}

Lee del catálogo de esa semana los productos de esa sección en esa cadena y pregunta solo por ellos,
con lo que guardó el lunes (catalogo_competencia.como_se_pone_al_dia):
- por código, de a muchos (scraper/por_codigo.py: lo del chequeo diario de las listas), en la misma
  sucursal del lunes;
- por link, de a uno, con una pausa entre uno y otro y hasta TOPE_POR_LINK productos (los de Fenicio,
  Cover Company y Sodimac con live_search.leer_link; Fama y Estación Hogar, su página de producto,
  como el scrapeo de los lunes). Si el sitio no contesta FALLAS_SEGUIDAS veces al hilo, deja de pedir.

A los TOPE_TRABAJO_S guarda lo que tenga y termina. Deja en el Storage de los precios lo de cada
producto (precio, precio sin descuento, moneda y si se puede comprar; «no aparece» si la cadena ya no
lo tiene) y termina con 0 y, en la última línea de la salida, cuántos pidió y cómo le fue. Nunca anota
el texto de un error.
"""
from __future__ import annotations

import logging
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from app.core import aparte
from app.services import catalogo_competencia as cat

log = logging.getLogger("catalogo_al_dia")

PAUSA_LINK = 0.5        # segundos entre dos páginas del mismo sitio
FALLAS_SEGUIDAS = 5     # el sitio no contesta: no se le sigue pidiendo
TANDA_CODIGOS = 500     # por código, de a tantos (entre tanda y tanda se mira el reloj)
_UY = ZoneInfo("America/Montevideo")


def productos_de(datos: dict, seccion: str) -> list[list]:
    """Las filas del archivo de la sección; de una subsección, solo las suyas. Pura."""
    filas = [f for f in (datos or {}).get("productos") or [] if isinstance(f, list) and len(f) == len(cat.COLUMNAS)]
    if " > " in seccion:
        sub = seccion.split(" > ", 1)[1]
        filas = [f for f in filas if f[cat.C_SUB] == sub]
    return filas


def lo_de(rec) -> list:
    """[precio, precio sin descuento, moneda, disponible] de un ProductRecord. Pura."""
    return [rec.precio, rec.precio_lista, rec.moneda, rec.disponible or cat.SIN_DATO]


def el_suyo(registros: list, codigo: str):
    """De lo que muestra el link de un producto, el suyo: el de su código; si no está y hay uno solo, ese;
    y si son varios con el mismo precio (las variantes de un producto de Cover Company), cualquiera. Pura."""
    for r in registros:
        if str(r.sku or "") == codigo:
            return r
    if len(registros) == 1 or (registros and len({(r.precio, r.moneda) for r in registros}) == 1):
        return registros[0]
    return None


def por_codigo(tienda: str, sucursal: str | None, filas: list[list], hasta: float) -> tuple[dict, int]:
    """(código → lo de cada producto, cuántos quedaron sin preguntar por el tope de tiempo)."""
    from app.services.scraper import por_codigo as pc  # noqa: PLC0415
    from app.services.scraper.adapters import ProductRecord  # noqa: PLC0415
    from app.services.scraper.live_search import _DATA_DIR  # noqa: PLC0415

    por_sitio: dict[str, list] = {}
    for f in filas:
        sitio = pc.sitio_para(tienda, f[cat.C_CODIGO], sucursal)
        if sitio:
            por_sitio.setdefault(sitio, []).append((f[cat.C_CODIGO], sucursal))
    precios: dict[str, list] = {}
    quedaron = 0
    for sitio, pares in por_sitio.items():
        for i in range(0, len(pares), TANDA_CODIGOS):
            if time.monotonic() > hasta:
                quedaron += len(pares) - i
                break
            for (codigo, _suc), rec in pc.consultar(sitio, pares[i:i + TANDA_CODIGOS], _DATA_DIR).items():
                if isinstance(rec, ProductRecord):
                    precios[codigo] = lo_de(rec)
                elif rec is None or rec == pc.EN_OTRA_SUCURSAL:
                    # No está en ninguna sucursal, o no en la del lunes: para esta sección, ya no aparece.
                    precios[codigo] = [None, None, None, cat.NO_APARECE]
    return precios, quedaron


def _pagina_php(url: str):
    """Lo de la página de un producto de Fama o Estación Hogar: el producto, NO_APARECE (404 o 410) o
    None (no contestó)."""
    import requests  # noqa: PLC0415

    from app.services.scraper import live_search as ls  # noqa: PLC0415

    r = requests.get(url, headers=ls._UA_HEADERS, timeout=30)
    if r.status_code in (404, 410):
        return cat.NO_APARECE
    r.raise_for_status()
    return ls.producto_php(r.text) or cat.NO_APARECE


def por_link(tienda: str, filas: list[list], hasta: float, pausa: float = PAUSA_LINK) -> tuple[dict, int, int]:
    """(código → lo de cada producto, cuántos no contestaron, cuántos quedaron sin preguntar). De a uno."""
    from app.services.scraper import live_search as ls  # noqa: PLC0415

    precios: dict[str, list] = {}
    sin_respuesta = fallas = 0
    pedidos = filas[:cat.TOPE_POR_LINK]
    quedaron = len(filas) - len(pedidos)
    for n, f in enumerate(pedidos):
        if time.monotonic() > hasta or fallas >= FALLAS_SEGUIDAS:
            quedaron += len(pedidos) - n
            break
        if n:
            time.sleep(pausa)
        codigo, link = f[cat.C_CODIGO], f[cat.C_LINK]
        try:
            if tienda in cat.POR_PAGINA_PHP:
                p = _pagina_php(link)
                if p == cat.NO_APARECE:
                    precios[codigo] = [None, None, None, cat.NO_APARECE]
                else:
                    precios[codigo] = [p.get("precio"), p.get("precio_lista"), p.get("moneda"),
                                       p.get("disponible") or cat.SIN_DATO]
            else:
                registros = ls.leer_link(tienda, link)
                if registros is None:   # el link no es de esa cadena
                    continue
                rec = el_suyo(registros, codigo)
                precios[codigo] = lo_de(rec) if rec is not None else [None, None, None, cat.NO_APARECE]
            fallas = 0
        except Exception as e:  # noqa: BLE001
            sin_respuesta += 1
            fallas += 1
            log.info("%s: un producto no contestó (%s)", tienda, type(e).__name__)
    if fallas >= FALLAS_SEGUIDAS:
        log.warning("%s no contesta: se dejó de pedir", tienda)
    return precios, sin_respuesta, quedaron


def hacer(entrada: dict, almacen=None, reloj=time.monotonic) -> dict:
    t0 = reloj()
    hasta = t0 + cat.TOPE_TRABAJO_S
    fecha, seccion, cadena = entrada["fecha"], entrada["seccion"], entrada["cadena"]
    tienda = entrada.get("tienda") or cadena
    if almacen is None:
        from app.services import precios_semana  # noqa: PLC0415

        almacen = precios_semana.almacen()
    filas = productos_de(cat.de_gzip(almacen.leer(cat.clave_seccion(fecha, seccion, cadena))) or {}, seccion)
    metodo = cat.como_se_pone_al_dia(tienda)
    sin_respuesta = quedaron = 0
    if metodo == "codigo":
        precios, quedaron = por_codigo(tienda, entrada.get("sucursal"), filas, hasta)
    elif metodo == "link":
        precios, sin_respuesta, quedaron = por_link(tienda, filas, hasta)
    else:
        precios = {}
    hecho = datetime.now(_UY).isoformat(timespec="seconds")
    resumen = cat.guardar_al_dia(almacen, fecha, cadena, seccion, precios, hecho, len(filas))
    log.info("%s de %s: %d productos, %d con precio, %d ya no aparecen, %d sin respuesta, %d sin preguntar",
             seccion, cadena, len(filas), resumen["con_precio"], resumen["no_aparecen"], sin_respuesta, quedaron)
    return {"pedidos": len(filas), "con_precio": resumen["con_precio"], "no_aparecen": resumen["no_aparecen"],
            "sin_respuesta": sin_respuesta, "quedaron": quedaron, "segundos": round(reloj() - t0)}


def main() -> int:
    aparte.preparar_registro("catálogo al día")
    try:
        resultado = hacer(aparte.leer_entrada())
    except Exception as e:  # noqa: BLE001
        log.error("el trabajo no terminó (%s)", type(e).__name__)
        return 1
    aparte.responder({"ok": True, **resultado})
    return 0


if __name__ == "__main__":
    sys.exit(main())
