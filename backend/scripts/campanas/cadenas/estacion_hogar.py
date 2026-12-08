"""Estación Hogar (www.estacionhogar.uy): mismo motor PHP que Fama (ver fama.py).

Portada: carrusel principal (#presentacion6cont) + banners de /banners/banners.php (centro, abajo...).
Casi todos los banners tienen alt genérico ("ESTACIÓN HOGAR"): la oferta está en la imagen, así que acá
el OCR sí hace falta; mientras tanto el link y el nombre del archivo ayudan (Plan Redondo, Zanella...).
Bases: no hay. /condiciones/ solo dice que los precios pueden variar por sucursal; /formas-de-pago/ es
una imagen; /planredondo/ es un listado de productos (Plan Redondo de UTE). Igual se revisa /condiciones/.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fama import recolectar_sublime  # noqa: E402

CADENA = "Estación Hogar"
BASE = "https://www.estacionhogar.uy"


def recolectar(web, hoy):
    try:
        return recolectar_sublime(web, hoy, CADENA, BASE, paginas_bases=[BASE + "/condiciones/"])
    except Exception as e:
        web.log.append(f"FALLÓ {CADENA}: {type(e).__name__}: {e}")
        return []
