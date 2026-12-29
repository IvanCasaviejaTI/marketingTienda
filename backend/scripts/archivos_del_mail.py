"""El bloque «### 📥 Los archivos» del mail de los precios, armado desde links.json.

Los links del Storage son links firmados de cientos de caracteres: uno retipeado,
acortado o cortado no baja nada. Nadie los copia a mano: este script escribe el
bloque entero, como el del mail a pricing del 02/12/2026, y Valentina lo suma al
mail tal cual.

Solo biblioteca estándar: corre con el python3 de la nube, sin venv.

    python3 backend/scripts/archivos_del_mail.py --dir /tmp/precios --salida /tmp/precios/archivos.md

- Primero, qué es cada cosa (Ivan, 29/12/2026), con las cantidades reales: el
  adjunto (el Excel liviano, resumen_semana.json) trae solo las sucursales de
  pricing; los links, el scrapeo total (todas las cadenas que se bajan desde el
  servidor y todas sus sucursales), con las que no se pueden bajar desde ahí y su
  porqué (veredicto_scrapeo.NO_DESDE_EL_SERVIDOR), las que no llegaron esa semana
  y, si los Excel pasan el tope del Storage, el aviso para Ivan (links.json:
  «aviso_tope»).
- Hasta cuándo funcionan los links: la firma más vieja (X-Amz-Date + X-Amz-Expires),
  en hora de Montevideo.
- Primero, el link de «Descargar todo» (la página que junta las partes en un Excel
  por cadena, en el navegador) y debajo, tal cual, su aviso de transferencia
  (links.json: «descargar_todo» y «aviso_descargar_todo»). Las partes van después,
  por si alguien prefiere bajar una sola.
- Desde el 29/12/2026, si los Excel quedaron en el Drive del Escuadrón (links.json:
  «drive»), en lugar de lo anterior: hasta cuándo quedan ahí (12 semanas) y primero el
  link a la carpeta de la semana, abierta a cualquiera con el link; después, cada Excel
  con su link del Drive. Sin «Descargar todo»: bajaría del Storage.
- Por cadena, sus sucursales y filas. Las de varias partes, con «Parte k de n: de
  <primera sucursal> a <última>»; las de un archivo, en «Las demás».
- Cada link entero, una sola vez, tal como viene en links.json.

Imprime los números en JSON (filas y sucursales por cadena, el total, las partes,
el vencimiento, las que faltan y lo del adjunto). Sin links.json lo dice y sale con
3: ese lunes el mail va solo con el Excel liviano adjunto (que va siempre: una fila
por producto y cadena, de las sucursales de pricing).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from veredicto_scrapeo import NO_DESDE_EL_SERVIDOR, NOMBRES  # noqa: E402  (vive al lado; solo biblioteca estándar)

# Montevideo es UTC-3 todo el año (no tiene horario de verano desde 2015).
MONTEVIDEO = timezone(timedelta(hours=-3))
# La sucursal de las cadenas sin sucursales (scrapeo_por_sucursal.SIN_SUCURSAL).
SIN_SUCURSAL = "Web (precio único)"
# Las cadenas del adjunto como las escribe scrapeo_total en sus filas, con el nombre que lee pricing.
_LEGIBLE = {**NOMBRES, "Geant": "Géant"}


def _miles(n: int) -> str:
    return f"{int(n):,}".replace(",", ".")


def _sucursales(n: int) -> str:
    return f"{n} sucursal" if n == 1 else f"{n} sucursales"


def _y(partes: list[str]) -> str:
    """«a, b y c». Pura."""
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


def que_es_cada_cosa(links: dict, numeros: dict, resumen: dict | None) -> list[str]:
    """Las líneas «Qué es cada cosa» (Ivan, 29/12/2026: el adjunto, las sucursales de pricing; los
    links, el scrapeo total), con las cantidades reales. Pura."""
    lineas = ["**Qué es cada cosa**"]
    if resumen:
        por_cadena = resumen.get("sucursales") or {}
        detalle = _y([f"{_LEGIBLE.get(c, c)} ({_sucursales(n)})" for c, n in por_cadena.items() if n]) \
            if any(por_cadena.values()) else ""
        cuantas = resumen.get("total_productos")
        que = "solo las sucursales de pricing" if resumen.get("solo_pricing") else "todo lo bajado"
        texto = f"- **El adjunto** (el Excel liviano): {que}"
        if detalle:
            texto += f": {detalle}"
        texto += ". Una fila por producto y cadena"
        if isinstance(cuantas, int):
            texto += f": {_miles(cuantas)} filas"
        lineas.append(texto + ".")
    cadenas = numeros["cadenas"]
    con_sucursales = {c: x for c, x in cadenas.items() if not x.get("precio_unico")}
    unicas = len(cadenas) - len(con_sucursales)
    texto = (f"- **Los links** (abajo): el scrapeo total, todas las cadenas que se bajan desde el servidor y todas "
             f"sus sucursales: {len(cadenas)} cadenas")
    if con_sucursales:
        texto += (f", {_miles(sum(x['sucursales'] for x in con_sucursales.values()))} sucursales en las "
                  f"{len(con_sucursales)} que tienen sucursales")
    if unicas:
        texto += f" y {unicas} con un solo precio para todo el país"
    texto += f"; {_miles(numeros['total_filas'])} filas, una por producto y sucursal"
    if links.get("mb_total"):
        texto += f" ({_miles(round(links['mb_total']))} MB)"
    texto += "."
    afuera = [f"{NOMBRES.get(c, c)} ({por_que})" for c, por_que in NO_DESDE_EL_SERVIDOR.items()]
    if afuera:
        texto += f" No están: {_y(afuera)}."
    if numeros.get("faltan"):
        texto += f" Esta semana no llegaron: {_y(list(numeros['faltan']))}."
    lineas.append(texto)
    if links.get("aviso_tope"):
        lineas.append(f"⚠️ {links['aviso_tope']}")
    return lineas


def vencimiento(urls: list[str]) -> datetime | None:
    """Cuándo deja de andar el primer link: la firma más vieja más lo que dura, en
    hora de Montevideo. None si ninguno trae X-Amz-Date y X-Amz-Expires."""
    vencen = []
    for url in urls:
        qs = parse_qs(urlparse(url).query)
        try:
            firmado = datetime.strptime(qs["X-Amz-Date"][0], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            vencen.append(firmado + timedelta(seconds=int(qs["X-Amz-Expires"][0])))
        except (KeyError, IndexError, ValueError):
            continue
    return min(vencen).astimezone(MONTEVIDEO) if vencen else None


def en_el_drive(drive: dict) -> str:
    """El link a la carpeta de la semana en el Drive del Escuadrón y hasta cuándo queda ahí (29/12/2026). Pura."""
    semanas = drive.get("semanas") or 12
    try:
        hasta = datetime.strptime(str(drive.get("hasta")), "%Y-%m-%d")
    except ValueError:
        hasta = None
    texto = (f"**[📁 La carpeta de la semana en Drive]({drive['carpeta']})**: todos los Excel de esta semana"
             + (" y el liviano" if drive.get("liviano") else "")
             + ". Se bajan de a uno o la carpeta entera (Drive la entrega en un .zip), sin cuenta de Google.")
    cuanto = f"Quedan en el Drive del Escuadrón {semanas} semanas" + (f", hasta el {hasta:%d/%m/%Y}." if hasta else ".")
    return f"{texto}\n\n{cuanto}"


def armar(links: dict, resumen: dict | None = None) -> tuple[str, dict]:
    """El bloque en Markdown y los números. `resumen`: el resumen_semana.json del adjunto (si está, el
    bloque dice qué sucursales trae)."""
    archivos = links.get("archivos") or []
    por_cadena: dict[str, list[dict]] = {}
    for a in archivos:
        por_cadena.setdefault(a["cadena"], []).append(a)
    cadenas = links.get("cadenas") or {}
    numeros: dict = {"cadenas": {}, "faltan": links.get("faltan") or []}
    for cadena, partes in por_cadena.items():
        c = cadenas.get(cadena) or {}
        filas = c.get("filas") if c.get("filas") is not None else sum(a.get("filas") or 0 for a in partes)
        sucursales = {s for a in partes for s in a.get("sucursales") or []}
        n = c.get("sucursales") if c.get("sucursales") is not None else len(sucursales)
        numeros["cadenas"][cadena] = {"filas": filas, "sucursales": n, "partes": len(partes),
                                      "precio_unico": sucursales == {SIN_SUCURSAL}}
    numeros["total_filas"] = sum(c["filas"] for c in numeros["cadenas"].values())
    numeros["archivos"] = len(archivos)
    numeros["mb_total"] = links.get("mb_total")
    if resumen:
        numeros["adjunto"] = {"filas": resumen.get("total_productos"), "sucursales": resumen.get("sucursales") or {},
                              "solo_pricing": bool(resumen.get("solo_pricing"))}
    vence = vencimiento([a["url"] for a in archivos if a.get("url")])
    numeros["vencen"] = vence.strftime("%Y-%m-%dT%H:%M") if vence else None
    drive = links.get("drive") if isinstance(links.get("drive"), dict) else {}
    numeros["drive"] = bool(drive.get("carpeta"))

    bloques = ["### 📥 Los archivos"]
    bloques.append("\n".join(que_es_cada_cosa(links, numeros, resumen)))
    numeros["descargar_todo"] = bool(links.get("descargar_todo")) and not numeros["drive"]
    if numeros["drive"]:
        bloques.append(en_el_drive(drive))
        bloques.append("Si preferís bajar uno solo:")
    else:
        bloques.append(f"Los links funcionan hasta el {vence:%d/%m} a las {vence:%H:%M}." if vence else
                       "Los links funcionan una semana.")
    if numeros["descargar_todo"]:
        bloques.append(f"**[⬇️ Descargar todo]({links['descargar_todo']})**: un Excel por cadena, con todas sus "
                       "partes juntas. Se arma en tu navegador; no hace falta unir nada a mano.")
        if links.get("aviso_descargar_todo"):
            bloques.append(f"_{links['aviso_descargar_todo']}_")
        bloques.append("Si preferís bajar una parte sola:")
    sueltas = []
    for cadena, partes in por_cadena.items():
        partes = sorted(partes, key=lambda a: a.get("parte") or 1)
        c = numeros["cadenas"][cadena]
        if c["precio_unico"]:
            detalle = f"un solo precio para todo el país, el de su web · {_miles(c['filas'])} productos"
        else:
            detalle = f"{_sucursales(c['sucursales'])} · {_miles(c['filas'])} filas"
        if len(partes) == 1:
            sueltas.append(f"- **{cadena}** · {detalle}: [descargar]({partes[0]['url']})")
            continue
        bloques.append(f"**{cadena}** · {detalle}, en {len(partes)} partes:")
        bloques.append("\n".join(
            f"- [Parte {a.get('parte')} de {a.get('partes') or len(partes)}]({a['url']}): "
            f"de {(a.get('sucursales') or ['?'])[0].strip()} a {(a.get('sucursales') or ['?'])[-1].strip()}"
            for a in partes))
    if sueltas:
        hay_partes = len(sueltas) < len(por_cadena)
        bloques.append("**Las demás**, en un archivo cada una:" if hay_partes else "Un archivo por cadena:")
        bloques.append("\n".join(sueltas))
    return "\n\n".join(bloques) + "\n", numeros


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="El bloque de los links del mail de precios, desde links.json")
    ap.add_argument("--dir", required=True, help="la carpeta de la corrida (tiene excel/links.json)")
    ap.add_argument("--salida", required=True, help="el .md con el bloque, para sumarlo al mail tal cual")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    ruta = Path(args.dir) / "excel" / "links.json"
    try:
        links = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None
    except ValueError:
        links = None
    if not links or not links.get("archivos"):
        print(f"No hay links: falta {ruta} o no trae archivos (la subida no se hizo o falló; mirá subir.log). "
              "El mail va solo con el Excel liviano adjunto.")
        return 3
    try:
        resumen = json.loads((Path(args.dir) / "resumen_semana.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        resumen = None  # sin el resumen del adjunto, el bloque dice solo lo de los links
    bloque, numeros = armar(links, resumen if isinstance(resumen, dict) else None)
    Path(args.salida).write_text(bloque, encoding="utf-8")
    print(json.dumps(numeros, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
