"""Lo que la gente le corrige a Lucía en el Convertidor, para que aprenda.

Lucía propone (la descripción de un SKU, un grupo de variantes con su cartel,
qué es una columna que el Convertidor no reconoce, la mecánica de un OFERTADET
nuevo) y una persona decide. Cuando
lo que se guarda no es lo que ella propuso, eso enseña algo: las rutas lo anotan
como señal (agentes.senal, tabla agente_senales) recién después de guardar, y
Lucía lo revisa en su rutina; si vale la pena, lo vuelve una nota de su memoria.

Acá solo se decide QUÉ se anota. Son funciones puras: sin base y sin red.
Nada de datos personales: SKU, textos de cartel y nombres de columna.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from app.services.cenefas.convertidor import normalize_sku

# Cómo se anota «no es ninguno de los campos» en una columna.
NINGUNO = "ninguno"


def _texto(t) -> str:
    """El texto sin espacios de más. Un espacio doble no es una corrección. Pura."""
    return " ".join(str(t or "").split())


def descripcion_corregida(sku: str, sugerida: str | None, guardada: str) -> dict | None:
    """La persona guardó una descripción distinta de la que había escrito Lucía.

    None si no había nada de Lucía o si se guardó tal cual (mayúsculas
    incluidas: pasar la marca a mayúscula también es una corrección). Pura."""
    antes, despues = _texto(sugerida), _texto(guardada)
    if not antes or not despues or antes == despues:
        return None
    return {"sku": sku, "antes": antes, "despues": despues}


def grupo_corregido(
    nombre: str, skus: list[str], descripcion: str,
    skus_propuestos: list[str], opciones: list[str],
) -> list[tuple[str, dict]]:
    """Lo que cambió entre el grupo que propuso Lucía y el que se guardó.

    - «categoria_corregida»: sacaron o sumaron productos al grupo.
    - «descripcion_corregida»: el cartel no es ninguna de las redacciones que
      ella ofreció (elegir otra de sus opciones no es corregirla). «antes» es
      la opción más parecida, que es la que la persona tomó de base. Pura."""
    senales: list[tuple[str, dict]] = []
    propuestos = sorted({normalize_sku(s) for s in skus_propuestos if normalize_sku(s)})
    finales = sorted({normalize_sku(s) for s in skus if normalize_sku(s)})
    if propuestos and propuestos != finales:
        senales.append(("categoria_corregida", {"grupo": _texto(nombre), "antes": propuestos, "despues": finales}))

    ofrecidas = [o for o in (_texto(x) for x in opciones) if o]
    final = _texto(descripcion)
    if ofrecidas and final and final not in ofrecidas:
        base = max(ofrecidas, key=lambda o: SequenceMatcher(None, o, final).ratio())
        senales.append(("descripcion_corregida", {"grupo": _texto(nombre), "antes": base, "despues": final}))
    return senales


def columna_corregida(header_norm: str, sugerido: str | None, campo: str | None) -> dict | None:
    """La persona confirmó una columna con otro campo del que propuso Lucía.

    None (sin campo) es una respuesta válida de los dos lados: «no es ninguno».
    Pura."""
    if (sugerido or None) == (campo or None):
        return None
    return {"columna": header_norm, "antes": sugerido or NINGUNO, "despues": campo or NINGUNO}


def mecanica_corregida(
    ofertadet: str, sugerida: str | None, elegida: str, ejemplos: list[str] | None = None,
) -> dict | None:
    """La persona confirmó un OFERTADET con otra mecánica (familia) de la que sugirió Lucía.

    None si no había sugerencia de Lucía o si la aceptó tal cual: lo aceptado ya
    queda como mecánica aprendida y anotarlo solo haría ruido. «oferta» son hasta
    tres ejemplos de la columna OFERTA, que es lo que explica la mecánica. Pura."""
    antes, despues = _texto(sugerida), _texto(elegida)
    if not antes or not despues or antes == despues:
        return None
    detalle = {"ofertadet": _texto(ofertadet), "antes": antes, "despues": despues}
    oferta = [o for o in (_texto(e) for e in (ejemplos or [])) if o][:3]
    if oferta:
        detalle["oferta"] = " | ".join(oferta)
    return detalle
