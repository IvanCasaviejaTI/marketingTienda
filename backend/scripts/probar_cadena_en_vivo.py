"""¿Anda la búsqueda en vivo de una cadena? Lo mismo que prueba la plataforma.

Para el Escuadrón Lechuza (skill soporte-scrapeo, «Los pedidos de la
plataforma»): reproduce un pedido `cuaderno/soporte/AAAA-MM-DD-<cadena>-en-vivo.md`
y prueba un arreglo. Es la misma prueba que hace la plataforma cada 15
minutos con las cadenas caídas (app/services/soporte_cadenas.py), con el
mismo código de búsqueda (app/services/scraper/live_search.py).

    cd backend
    python scripts/probar_cadena_en_vivo.py FarmaShop            # con su término de prueba
    python scripts/probar_cadena_en_vivo.py FarmaShop --termino "shampoo"
    python scripts/probar_cadena_en_vivo.py --todas              # todas las de la búsqueda

Imprime cómo le fue (anda / no anda, el porqué y el detalle técnico) y
cuántos productos trajo. Nunca nombres ni precios: lo que se pega en el
pedido o en el PR no los lleva. Código de salida: 0 si todas andan, 1 si
alguna no.

No necesita la base ni claves: solo los paquetes de backend/requirements.txt.
Una consulta por cadena (con --todas, una cadena por vez): el ritmo con los
sitios de la skill.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.services.scraper import live_search  # noqa: E402


def probar(cadenas: list[str], termino: str | None) -> list[dict]:
    resultados = []
    for i, cadena in enumerate(cadenas):
        if i:
            time.sleep(1)  # una consulta por vez, con pausa (skill soporte-scrapeo)
        inicio = time.monotonic()
        r = live_search.probar_cadena(cadena, termino)
        r["segundos"] = round(time.monotonic() - inicio, 1)
        r["termino"] = termino or live_search.TERMINO_DE_PRUEBA.get(cadena, live_search.TERMINO_DE_PRUEBA_POR_DEFECTO)
        resultados.append(r)
    return resultados


def linea(r: dict) -> str:
    if r["anda"]:
        return f"{r['cadena']}: ANDA — {r['productos']} productos con «{r['termino']}» ({r['segundos']} s)"
    afuera = " · es de afuera, no se arregla desde el código" if r.get("de_afuera") else ""
    return (f"{r['cadena']}: NO ANDA ({r['tipo']}: {r['motivo']}){afuera} — {r['segundos']} s\n"
            f"    detalle: {r.get('detalle') or '(sin detalle)'}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cadenas", nargs="*", help="Ta-Ta, ElDorado, GDU, FarmaShop, Botiga, Pigalle, …")
    ap.add_argument("--todas", action="store_true", help="todas las de la búsqueda por defecto")
    ap.add_argument("--termino", help="qué buscar (por defecto, el término de prueba de cada cadena)")
    ap.add_argument("--json", action="store_true", help="la salida en JSON")
    args = ap.parse_args(argv)

    cadenas = list(live_search._CADENAS_DEFAULT) if args.todas else args.cadenas
    if not cadenas:
        ap.error("decí qué cadena probar, o --todas")
    # Super en Casa y Electrohogar no están en la búsqueda (no dejan entrar al servidor), pero se
    # pueden probar.
    conocidas = live_search._CADENAS_TODAS + live_search._DESDE_LA_OFICINA
    desconocidas = [c for c in cadenas if c not in conocidas]
    if desconocidas:
        ap.error(f"no conozco {', '.join(desconocidas)}; las que hay: {', '.join(conocidas)}")

    resultados = probar(cadenas, args.termino)
    if args.json:
        print(json.dumps(resultados, ensure_ascii=False, indent=2))
    else:
        for r in resultados:
            print(linea(r))
    return 0 if all(r["anda"] for r in resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
