"""Los manuales de marca (Tienda Inglesa y Red Expres), leídos del ÚNICO lugar donde viven:
app/data/marcas.json (ver su "_porque").

Ivan (15/12/2026): «es necesario empezar a tener los manuales de marca y que el Escuadrón Lechuza
también los tenga, para que a futuro… podamos contar con ello para la validación de las placas y
materiales». La plataforma los da en `GET /marcas`; el Escuadrón los lee con el skill
manuales-de-marca; los agentes que revisan piezas los reciben con `para_agentes`.
"""
from __future__ import annotations

import json
import pathlib
from functools import lru_cache

_RUTA = pathlib.Path(__file__).parent.parent / "data" / "marcas.json"


@lru_cache(maxsize=1)
def todas() -> dict:
    """Las marcas, como están en el archivo (sin el "_porque")."""
    return json.loads(_RUTA.read_text(encoding="utf-8"))["marcas"]


def hex_de(rgb: list[int]) -> str:
    """[26, 85, 166] → «#1A55A6». Pura."""
    return "#" + "".join(f"{c:02X}" for c in rgb)


def _color(c: dict) -> str:
    nombre = f"{c['nombre']}: " if c.get("nombre") else ""
    uso = f" ({c['uso']})" if c.get("uso") else ""
    return f"{nombre}{c['hex']} · Pantone {c['pantone']} · RGB {', '.join(map(str, c['rgb']))}{uso}"


def para_agentes(clave: str) -> str:
    """Lo de una marca en texto, para el prompt de un agente que revisa piezas. Pura (lee el archivo)."""
    m = todas()[clave]
    lineas = [f"MANUAL DE MARCA DE {m['nombre'].upper()}"]
    if m.get("eslogan"):
        lineas.append(f"Eslogan: «{m['eslogan']}»")
    lineas.append("Colores: " + "; ".join(_color(c) for c in m["colores"]))
    lineas.append(f"Logo: {m['logo']['que_es']} Versiones: " + " ".join(m["logo"]["versiones"]))
    if m.get("isotipo"):
        lineas.append(f"Isotipo: {m['isotipo']['que_es']}")
    t = m["tipografias"]
    lineas.append(f"Tipografía principal: {t['principal']['nombre']} ({', '.join(t['principal']['pesos'])}). Secundarias: "
                  + ", ".join(f"{s['nombre']} ({s['como_es']})" for s in t["secundarias"]))
    for pieza, reglas in (m.get("piezas") or {}).items():
        lineas.append(f"{pieza.replace('_', ' ').capitalize()}: " + " ".join(reglas))
    return "\n".join(lineas)
