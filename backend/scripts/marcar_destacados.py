"""Marca «pide SKU» en las tarjetas de destacados que ya existen (02/12/2026).

Ivan: «si son una tarea de destacados, OBLIGADAMENTE DEBEN PONER EL SKU del
producto: si no ponen el SKU no pueden avanzar ni hacer el envío». Desde el
02/12/2026 el tipo de tarea «Destacados» lo pide siempre; las que se pidieron
antes se cargaron como Banners, Otro u «Otra cosa», con «destacado» en el
nombre. Este script las busca —sin terminar (no aprobadas) y sin archivar, con
una palabra que empieza con «destacad» en el título o en lo tildado, sin mirar
tildes ni mayúsculas— y las lista. Con --aplicar les pone `pide_sku = true`: lo
mismo que tildar «Cada archivo lleva el SKU del producto» en «Editar».

Primero en el entorno de pruebas; en producción, solo con el OK de Ivan. No va
en la migración 0096: así se ve la lista antes de tocar nada. Lee la base de
DATABASE_URL (o del .env del backend).

    python scripts/marcar_destacados.py            # solo lista
    python scripts/marcar_destacados.py --aplicar  # las marca
"""
from __future__ import annotations

import asyncio
import json
import os
import pathlib
import re
import sys
import unicodedata

# Una palabra que empieza con «destacad» (destacado, destacados, destacadas),
# no adentro de otra.
_PALABRA = re.compile(r"(?<![0-9a-z])destacad")

_CONSULTA = """
select t.id, t.titulo, t.tipo, t.opciones, b.nombre as accion, e.momento
from calendario_entregas e
join calendario_tareas t on t.id = e.tarea_id
join calendario_barras b on b.id = t.barra_id
where e.momento <> 'aprobada' and e.archivada_at is null and not e.pide_sku
  and coalesce(t.tipo, '') <> 'destacados'
order by b.desde, t.titulo
"""


def _sin_tildes(texto: str) -> str:
    base = unicodedata.normalize("NFKD", (texto or "").casefold())
    return "".join(c for c in base if not unicodedata.combining(c))


def es_de_destacados(titulo: str | None, opciones) -> bool:
    """Si una tarjeta parece de destacados: una palabra que empieza con
    «destacad» en el título o en alguna opción tildada (sin tildes ni
    mayúsculas). Pura."""
    if isinstance(opciones, str):
        try:
            opciones = json.loads(opciones)
        except ValueError:
            opciones = [opciones]
    textos = [titulo or "", *(str(o) for o in (opciones or []))]
    return any(_PALABRA.search(_sin_tildes(t)) for t in textos)


async def main() -> int:
    import asyncpg
    from dotenv import load_dotenv

    aplicar = "--aplicar" in sys.argv
    load_dotenv(pathlib.Path(__file__).resolve().parent.parent / ".env")
    dsn = re.sub(r"^postgresql\+\w+://", "postgresql://", os.getenv("DATABASE_URL", "")).split("?")[0]
    if not dsn:
        print("ERROR: falta DATABASE_URL")
        return 1
    conn = await asyncpg.connect(dsn, timeout=30)
    try:
        filas = [f for f in await conn.fetch(_CONSULTA) if es_de_destacados(f["titulo"], f["opciones"])]
        if not filas:
            print("No hay tarjetas de destacados sin terminar que marcar.")
            return 0
        print(f"{len(filas)} tarjeta(s) de destacados sin terminar que no piden el SKU:")
        for f in filas:
            print(f"  {f['id']}  «{f['titulo']}»  (acción: {f['accion']}; tipo: {f['tipo'] or 'sin tipo'}; "
                  f"momento: {f['momento']})")
        if not aplicar:
            print("\nNo se tocó nada. Para marcarlas: --aplicar")
            return 0
        await conn.execute(
            "update calendario_entregas set pide_sku = true, updated_at = now() where tarea_id = any($1::varchar[])",
            [f["id"] for f in filas],
        )
        print(f"\nListo: {len(filas)} tarjeta(s) ahora piden el SKU de cada archivo.")
        return 0
    finally:
        await conn.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
