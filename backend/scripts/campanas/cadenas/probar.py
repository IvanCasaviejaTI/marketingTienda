#!/usr/bin/env python3
"""Prueba los colectores de cadenas/ con la fecha de hoy y muestra qué encontró cada uno.

Uso:
  python probar.py                       # todas las cadenas de la carpeta
  python probar.py farmashop pigalle     # solo esos módulos (nombre del archivo, sin .py)
  python probar.py --fecha 2026-12-07

Por cada cadena: cuántas promos activas encontró y, por cada una, tipo, posición, título, días,
medio de pago, vigencia y link. Al final, los avisos (páginas caídas, robots.txt, errores).
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
for _p in (AQUI.parent, AQUI):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from campanas_del_dia import Web, dias_de, medio_de  # noqa: E402

UY = dt.timezone(dt.timedelta(hours=-3))


def modulos(filtro: list[str]) -> list[Path]:
    out = [f for f in sorted(AQUI.glob("*.py")) if not f.name.startswith("_") and f.name != "probar.py"]
    if filtro:
        out = [f for f in out if f.stem in filtro]
    return out


def vigencia(it) -> str:
    d, h = it.get("desde"), it.get("hasta")
    if not (d or h):
        return "No indicada"
    f = lambda x: x.strftime("%d/%m/%Y") if hasattr(x, "strftime") else (str(x) if x else "¿?")  # noqa: E731
    return f"{f(d)} – {f(h)}"


def corto(s: str, n: int) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("solo", nargs="*", help="módulos a correr (por defecto, todos)")
    ap.add_argument("--fecha", help="AAAA-MM-DD (por defecto, hoy en Uruguay)")
    a = ap.parse_args()
    hoy = dt.date.fromisoformat(a.fecha) if a.fecha else dt.datetime.now(UY).date()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    web = Web()
    resumen = []
    for f in modulos(a.solo):
        t0, nlog = time.time(), len(web.log)
        try:
            spec = importlib.util.spec_from_file_location(f"cadena_{f.stem}", f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            cadena = str(getattr(mod, "CADENA", f.stem))
            items = [x for x in (mod.recolectar(web, hoy) or []) if isinstance(x, dict)]
        except Exception as e:  # un módulo roto no corta los demás
            cadena, items = f.stem, []
            web.log.append(f"FALLÓ el módulo {f.name}: {type(e).__name__}: {e}")
        seg = round(time.time() - t0, 1)
        resumen.append((cadena, len(items), seg))
        print(f"\n=== {cadena}: {len(items)} promos activas ({seg} s, {f.name})")
        for it in sorted(items, key=lambda x: (x.get("orden", 999), x.get("tipo", ""))):
            todo = " ".join([it.get("titulo", ""), it.get("texto", ""), it.get("resumen", ""),
                             it.get("descriptor", "") if it.get("tipo") in ("banner", "cinta") else ""])
            titulo = it.get("titulo") or f"({corto(it.get('descriptor', ''), 60)})"
            print(f"- [{it.get('tipo')}] {it.get('posicion') or '-'} | {corto(titulo, 90)}")
            print(f"    días: {dias_de(todo) or '-'} | medio: {corto(medio_de(todo), 70) or '-'} | "
                  f"vigencia: {vigencia(it)}")
            if it.get("resumen") and it.get("tipo") not in ("banner",):
                print(f"    texto: {corto(it['resumen'], 160)}")
            print(f"    link: {it.get('link') or it.get('fuente') or '-'}")
            if it.get("nota"):
                print(f"    nota: {it['nota']}")
        for x in web.log[nlog:]:
            print(f"  aviso: {x}")
    print("\nResumen:")
    for cadena, n, seg in resumen:
        print(f"  {cadena:<16} {n:>3} promos  {seg:>6} s")
    print(f"  pedidos HTTP: {web.pedidos}")


if __name__ == "__main__":
    sys.exit(main())
