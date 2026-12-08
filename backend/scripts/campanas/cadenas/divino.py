"""Divino (Fenicio, www.divino.com.uy).

La cadena con más texto legal: /terminos-y-condiciones trae una tabla "Resumen de promociones recientes"
(promo, vigencia, beneficio) y las bases completas de cada una; /campanas-financieras trae las campañas
con bancos (Itaú, OCA) con fecha. Portada: franja superior de texto (cupones web), carrusel y banner
"12 cuotas de OCA". Complemento: la página de Cabal sobre Divino (cuotas sin recargo).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _fenicio import banco_pagina, recolectar_fenicio  # noqa: E402

CADENA = "Divino"
BASE = "https://www.divino.com.uy"
CABAL = "https://www.cabal.com.uy/promo-divino/"


def recolectar(web, hoy):
    items = []
    try:
        # HomeGrid/HomeMedioSlide = mosaicos de categorías; SliderCategoria ya queda fuera por defecto
        items += recolectar_fenicio(web, hoy, CADENA, BASE, excluir_areas=r"^(HomeGrid\d+|HomeMedioSlide)$",
                                    paginas_extra=[BASE + "/terminos-y-condiciones", BASE + "/campanas-financieras"])
    except Exception as e:
        web.log.append(f"FALLÓ {CADENA}: {type(e).__name__}: {e}")
    try:
        items += banco_pagina(web, hoy, CADENA, CABAL, "Cabal", ancla="Divino")
    except Exception as e:
        web.log.append(f"FALLÓ {CADENA} (Cabal): {type(e).__name__}: {e}")
    return items
