"""El bloque «### 📥 Los archivos» del mail de los precios, armado desde links.json.

Los links del Storage son links firmados de cientos de caracteres: uno retipeado,
acortado o cortado no baja nada. Nadie los copia a mano: este script escribe el
bloque entero, como el del mail a pricing del 02/12/2026, y Valentina lo suma al
mail tal cual.

Solo biblioteca estándar: corre con el python3 de la nube, sin venv.

    python3 backend/scripts/archivos_del_mail.py --dir /tmp/precios --salida /tmp/precios/archivos.md

- Hasta cuándo funcionan los links: la firma más vieja (X-Amz-Date + X-Amz-Expires),
  en hora de Montevideo.
- Primero, el link de «Descargar todo» (la página que junta las partes en un Excel
  por cadena, en el navegador) y debajo, tal cual, su aviso de transferencia
  (links.json: «descargar_todo» y «aviso_descargar_todo»). Las partes van después,
  por si alguien prefiere bajar una sola.
- Por cadena, sus sucursales y filas. Las de varias partes, con «Parte k de n: de
  <primera sucursal> a <última>»; las de un archivo, en «Las demás».
- Cada link entero, una sola vez, tal como viene en links.json.

Imprime los números en JSON (filas y sucursales por cadena, el total, las partes,
el vencimiento y las que faltan). Sin links.json lo dice y sale con 3: ese lunes
el mail va solo con el Excel liviano adjunto (que va siempre: una fila por
producto y cadena, de todas; desde el 09/12/2026 todas tienen además su Excel por
sucursal, las de precio único con «Web (precio único)»).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Montevideo es UTC-3 todo el año (no tiene horario de verano desde 2015).
MONTEVIDEO = timezone(timedelta(hours=-3))
# La sucursal de las cadenas sin sucursales (scrapeo_por_sucursal.SIN_SUCURSAL).
SIN_SUCURSAL = "Web (precio único)"


def _miles(n: int) -> str:
    return f"{int(n):,}".replace(",", ".")


def _sucursales(n: int) -> str:
    return f"{n} sucursal" if n == 1 else f"{n} sucursales"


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


def armar(links: dict) -> tuple[str, dict]:
    """El bloque en Markdown y los números."""
    archivos = links.get("archivos") or []
    por_cadena: dict[str, list[dict]] = {}
    for a in archivos:
        por_cadena.setdefault(a["cadena"], []).append(a)
    cadenas = links.get("cadenas") or {}
    numeros: dict = {"cadenas": {}, "faltan": links.get("faltan") or []}
    for cadena, partes in por_cadena.items():
        c = cadenas.get(cadena) or {}
        filas = c.get("filas") if c.get("filas") is not None else sum(a.get("filas") or 0 for a in partes)
        n = c.get("sucursales") if c.get("sucursales") is not None else len(
            {s for a in partes for s in a.get("sucursales") or []})
        numeros["cadenas"][cadena] = {"filas": filas, "sucursales": n, "partes": len(partes)}
    numeros["total_filas"] = sum(c["filas"] for c in numeros["cadenas"].values())
    numeros["archivos"] = len(archivos)
    vence = vencimiento([a["url"] for a in archivos if a.get("url")])
    numeros["vencen"] = vence.strftime("%Y-%m-%dT%H:%M") if vence else None

    bloques = ["### 📥 Los archivos"]
    bloques.append(f"Los links funcionan hasta el {vence:%d/%m} a las {vence:%H:%M}." if vence else
                   "Los links funcionan una semana.")
    numeros["descargar_todo"] = bool(links.get("descargar_todo"))
    if links.get("descargar_todo"):
        bloques.append(f"**[⬇️ Descargar todo]({links['descargar_todo']})**: un Excel por cadena, con todas sus "
                       "partes juntas. Se arma en tu navegador; no hace falta unir nada a mano.")
        if links.get("aviso_descargar_todo"):
            bloques.append(f"_{links['aviso_descargar_todo']}_")
        bloques.append("Si preferís bajar una parte sola:")
    sueltas = []
    for cadena, partes in por_cadena.items():
        partes = sorted(partes, key=lambda a: a.get("parte") or 1)
        c = numeros["cadenas"][cadena]
        if {s for a in partes for s in a.get("sucursales") or []} == {SIN_SUCURSAL}:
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
    bloque, numeros = armar(links)
    Path(args.salida).write_text(bloque, encoding="utf-8")
    print(json.dumps(numeros, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
