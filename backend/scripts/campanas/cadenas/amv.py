"""AMV Store (Fenicio, amvstore.com.uy).

Carrusel con alt descriptivo ("Navidad 2026", "Deportes y Fitness 30% OFF"); franja superior en imagen
("Envíos GRATIS"). Bases: solo aparecen en campañas puntuales (p. ej. /ciberlunes-tyc), que se leen del
sitemap. Además: "Pago Después" (hasta 12 cuotas solo con cédula), que la portada ofrece en todo el sitio.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _fenicio import recolectar_fenicio, texto_de  # noqa: E402
from campanas_del_dia import item, limpio  # noqa: E402

CADENA = "AMV"
BASE = "https://amvstore.com.uy"


def pago_despues(soup):
    """Financiación propia que la portada muestra en un modal (no es banner ni tiene bases con fecha)."""
    texto = " ".join(texto_de(m) for m in soup.select(".paigoModal"))
    patron = r"Compr[aá] en 3 o hasta (\d+) cuotas\*?[^*]{0,40}?c[eé]dula[^.!]*[.!]?"
    m = re.search(patron, texto)
    if not m:
        texto = texto_de(soup.body)
        m = re.search(patron, texto)
    if not m:
        return []
    frase = limpio(m.group(0))
    cond = "sujeto a aprobación crediticia" if re.search(r"aprobaci[oó]n crediticia", texto, re.I) else ""
    return [item(CADENA, "cinta", f"Pago Después: hasta {m.group(1)} cuotas solo con la cédula",
                 texto=texto[:1500], resumen=limpio(f"{frase} {('(' + cond + ')') if cond else ''}"),
                 posicion="Aviso en portada y productos", orden=60, fuente=BASE + "/", link=BASE + "/",
                 descriptor="pago despues cuotas cedula", nota="Financiación propia (Paigo), sin fecha")]


def recolectar(web, hoy):
    try:
        # HomeCuarto1..8 = mosaico de categorías
        return recolectar_fenicio(web, hoy, CADENA, BASE, excluir_areas=r"^HomeCuarto\d+$", con_portada=pago_despues)
    except Exception as e:
        web.log.append(f"FALLÓ {CADENA}: {type(e).__name__}: {e}")
        return []
