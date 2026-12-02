"""Cuántas «cabezas» tienen las migraciones de alembic, sin importar nada de la app.

Lo usa .github/workflows/armar-pruebas.yml (01/12/2026): la rama `pruebas` junta
main con los PR que Ivan mandó a pruebas, y si dos PR traen cada uno su migración colgada
de la misma (0096 y 0097, las dos de 0095), en git no chocan pero alembic tiene
dos cabezas y `upgrade head` no arranca: el servidor de pruebas queda caído en
cada deploy, y vaciar la base no lo arregla. El workflow mergea un PR, cuenta
las cabezas y, si hay más de una, lo saca y lo dice.

Lee `revision` y `down_revision` de cada archivo con `ast` (no ejecuta nada).

    python3 backend/scripts/cabezas_de_migraciones.py backend/migrations/versions
    → imprime la cantidad de cabezas; con --lista, cuáles son.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path


def _valor(nodo):
    try:
        return ast.literal_eval(nodo)
    except Exception:
        return None


def revisiones(carpeta: Path) -> dict[str, tuple[str, ...]]:
    """{revision: (down_revision, …)} de cada archivo .py de la carpeta."""
    out: dict[str, tuple[str, ...]] = {}
    for ruta in sorted(carpeta.glob("*.py")):
        arbol = ast.parse(ruta.read_text(encoding="utf-8"), filename=str(ruta))
        datos: dict[str, object] = {}
        for nodo in arbol.body:
            if isinstance(nodo, ast.Assign):
                for destino in nodo.targets:
                    if isinstance(destino, ast.Name) and destino.id in ("revision", "down_revision"):
                        datos[destino.id] = _valor(nodo.value)
            elif isinstance(nodo, ast.AnnAssign) and isinstance(nodo.target, ast.Name) \
                    and nodo.target.id in ("revision", "down_revision") and nodo.value is not None:
                datos[nodo.target.id] = _valor(nodo.value)
        rev = datos.get("revision")
        if not isinstance(rev, str):
            continue
        baja = datos.get("down_revision")
        if baja is None:
            padres: tuple[str, ...] = ()
        elif isinstance(baja, str):
            padres = (baja,)
        else:
            padres = tuple(b for b in baja if isinstance(b, str))
        out[rev] = padres
    return out


def cabezas(revs: dict[str, tuple[str, ...]]) -> list[str]:
    """Las revisiones de las que no cuelga ninguna otra."""
    con_hijos = {p for padres in revs.values() for p in padres}
    return sorted(r for r in revs if r not in con_hijos)


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    carpeta = Path(args[0] if args else "backend/migrations/versions")
    lista = cabezas(revisiones(carpeta))
    print(" ".join(lista) if "--lista" in sys.argv else len(lista))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
