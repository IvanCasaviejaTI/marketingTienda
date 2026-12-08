"""Botiga (Magento 2, botiga.farmashop.com.uy; mismo grupo y mismo servidor que FarmaShop).

Misma estructura que FarmaShop (ver farmashop.py): cinta de texto, carrusel principal «slider-home»,
banners secundarios/terciarios y /bases-y-condiciones (las mismas bases de programa que FarmaShop:
Descuento Santander Farmacard, con tope de $2.000 por mes para artículos Botiga).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from farmashop import recolectar_grupo  # noqa: E402

CADENA = "Botiga"
BASE = "https://botiga.farmashop.com.uy"


def recolectar(web, hoy):
    return recolectar_grupo(web, hoy, CADENA, BASE, r"\bbotiga\b", "botiga")
