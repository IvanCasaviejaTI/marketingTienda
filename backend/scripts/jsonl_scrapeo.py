"""Los JSONL del scrapeo total, comprimidos o no.

scrapeo_total.py deja un `<cadena>.jsonl` por cadena. En el servidor de la plataforma
(precios_en_la_plataforma.py, 08/12/2026) los deja comprimidos, `<cadena>.jsonl.gz`
(SCRAPEO_JSONL_GZ=1): GDU solo son ~5 millones de filas, ~1,8 GB sin comprimir, y el disco del
servidor es poco. Quienes los leen (scrapeo_liviano, scrapeo_por_sucursal, scrapeo_excel y el
veredicto) aceptan los dos con estas funciones.

Solo biblioteca estándar: el veredicto corre con el python3 de la nube, sin venv.
"""
from __future__ import annotations

import gzip
import os
from pathlib import Path

GZ = ".jsonl.gz"
PLANO = ".jsonl"


def comprimir() -> bool:
    """Si scrapeo_total tiene que dejar los JSONL comprimidos."""
    return os.environ.get("SCRAPEO_JSONL_GZ", "").strip() not in ("", "0", "false", "no")


def nombre_de(ruta: Path) -> str:
    """«GDU» de GDU.jsonl o de GDU.jsonl.gz."""
    n = ruta.name
    return n[: -len(GZ)] if n.endswith(GZ) else n[: -len(PLANO)] if n.endswith(PLANO) else ruta.stem


def ruta_de(carpeta: Path, nombre: str) -> Path:
    """El JSONL de una cadena: el comprimido si está, si no el de siempre (exista o no)."""
    gz = carpeta / f"{nombre}{GZ}"
    return gz if gz.exists() else carpeta / f"{nombre}{PLANO}"


def todos(carpeta: Path) -> list[Path]:
    """Los JSONL de la carpeta, uno por cadena (si están los dos, el comprimido), por nombre."""
    por_nombre: dict[str, Path] = {}
    for patron in (f"*{PLANO}", f"*{GZ}"):  # el comprimido, después: si están los dos, gana
        for r in carpeta.glob(patron):
            por_nombre[nombre_de(r)] = r
    return [por_nombre[n] for n in sorted(por_nombre)]


def abrir(ruta: Path, errors: str = "strict"):
    """Para leer línea por línea, comprimido o no."""
    if ruta.name.endswith(".gz"):
        return gzip.open(ruta, "rt", encoding="utf-8", errors=errors)
    return ruta.open(encoding="utf-8", errors=errors)
