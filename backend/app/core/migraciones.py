"""Subir las migraciones al arrancar, aunque dos ramas hayan dejado dos cabezas (22/12/2026).

Varias ramas se arman el mismo día y cada una cuelga su migración de la última de main. Si se publican dos, alembic
queda con dos cabezas y `upgrade head` no arranca: el servidor contesta 503 «degraded» hasta que alguien suma una
migración que las una. Mientras tanto no hace falta tirar producción: si el único problema son varias cabezas, se
suben todas (`heads`), cada una con lo suyo, y queda un error en el log para sumar la que las une (el CI también lo
dice: tests/test_cabezas_de_migraciones.py). Cualquier otro error de alembic sigue cortando como siempre.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def son_varias_cabezas(error: Exception) -> bool:
    """Si el error de alembic es solo que hay más de una cabeza. Pura."""
    texto = str(error).lower()
    return "multiple head" in texto


def subir(cfg, upgrade=None) -> str:
    """Sube a `head`; si hay varias cabezas, a `heads`. Devuelve a qué subió."""
    if upgrade is None:
        from alembic import command  # noqa: PLC0415

        upgrade = command.upgrade
    try:
        upgrade(cfg, "head")
        return "head"
    except Exception as e:
        if not son_varias_cabezas(e):
            raise
        logger.error("Alembic: hay más de una cabeza (%s). Se suben todas con «heads»; hay que sumar una migración "
                     "que las una (alembic merge heads).", e)
        upgrade(cfg, "heads")
        return "heads"
