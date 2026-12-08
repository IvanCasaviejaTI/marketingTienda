"""Stienda (Fenicio, stienda.uy, tienda oficial Samsung).

El carrusel es un banner armado en HTML con capas (las capas dicen "la usa 3544, no borrar": de ahí sale
el nombre de la campaña) y un bloque de portada con la letra chica y la vigencia ("válidos del 7 al 25
de diciembre..."). Las bases de promos Samsung (pre-ventas, sorteos) están en páginas sueltas que lista
/sitemap/destacados.xml; casi todas son viejas y quedan fuera por fecha.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _fenicio import recolectar_fenicio  # noqa: E402

CADENA = "Stienda"
BASE = "https://stienda.uy"


def recolectar(web, hoy):
    try:
        return recolectar_fenicio(web, hoy, CADENA, BASE)
    except Exception as e:
        web.log.append(f"FALLÓ {CADENA}: {type(e).__name__}: {e}")
        return []
