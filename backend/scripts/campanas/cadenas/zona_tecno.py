"""Zona Tecno (Fenicio, www.zonatecno.com.uy).

Banners del carrusel con alt descriptivo (la oferta en sí está en la imagen: OCR ayuda). Bases de sorteos
y planes (eco-canje) en páginas sueltas del sitemap. Complemento: el beneficio BBVA en Zona Tecno.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _fenicio import banco_pagina, recolectar_fenicio  # noqa: E402

CADENA = "Zona Tecno"
BASE = "https://www.zonatecno.com.uy"
BBVA = "https://www.bbva.com.uy/personas/productos/tarjetas/descuentos/tecnologia/zona-Tecno.html"


def recolectar(web, hoy):
    items = []
    try:
        # HomeCuarto2 = mosaico de categorías (Gaming, Zona Home, Impresoras, Movilidad)
        items += recolectar_fenicio(web, hoy, CADENA, BASE, excluir_areas=r"^HomeCuarto2$")
    except Exception as e:
        web.log.append(f"FALLÓ {CADENA}: {type(e).__name__}: {e}")
    try:
        items += banco_pagina(web, hoy, CADENA, BBVA, "BBVA", ancla="Zona Tecno")
    except Exception as e:
        web.log.append(f"FALLÓ {CADENA} (BBVA): {type(e).__name__}: {e}")
    return items
