"""DIMM (Fenicio, www.dimm.com.uy): carrusel y banners de portada + /promociones y bases que aparezcan.

Hoy DIMM no publica bases con fecha: /promociones es fija (planes de hasta 24 cuotas, 1 año extra de
garantía de regalo) y /terminos-condiciones es privacidad y garantía. La campaña se ve en los banners.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _fenicio import recolectar_fenicio  # noqa: E402

CADENA = "DIMM"
BASE = "https://www.dimm.com.uy"


def recolectar(web, hoy):
    try:
        # HomeTop1 = teléfono 0800; HomeTercio1 = servicios (seguros, garantía extendida), no campañas
        return recolectar_fenicio(web, hoy, CADENA, BASE, excluir_areas=r"^(HomeTop1|HomeTercio1)$",
                                  paginas_extra=[BASE + "/promociones"])
    except Exception as e:
        web.log.append(f"FALLÓ {CADENA}: {type(e).__name__}: {e}")
        return []
