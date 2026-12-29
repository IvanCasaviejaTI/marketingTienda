#!/usr/bin/env python3
"""Sube a mano una carpeta de Excel de precios al Drive del Escuadrón, como una semana más.

Ivan (29/12/2026): subir el scrapeo total del 29/12 que se bajó en la PC de la oficina (28 Excel, 176 MB).

    python scripts/subir_a_drive.py --carpeta "C:/Users/…/Escritorio/Scrapeo total 29-12" --semana 2026-12-29

Sube los .xlsx de la carpeta (no las subcarpetas, ni los «~$…» que deja Excel con un archivo abierto) a «Precios
de la competencia/<semana>» en el Drive del Escuadrón, con la carpeta de la semana abierta a cualquiera con el
link, y después deja las últimas 12 semanas (PRECIOS_DRIVE_SEMANAS, o --semanas). Si esa semana ya estaba,
reemplaza lo de adentro y el link de la carpeta sigue siendo el mismo. Lo mismo que hace la corrida de los lunes
(drive_escuadron.subir_semana), con el mismo permiso: las variables DRIVE_ESCUADRON_* o, en una PC, el archivo
que deja autorizar_drive.py.

Solo precios de la competencia, que son públicos: nunca nada de VIP ni de clientes (no sube un archivo cuyo
nombre suene a eso, drive_escuadron.NOMBRE_PROHIBIDO).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import drive_escuadron as de  # noqa: E402


def archivos_de(carpeta: Path) -> list[Path]:
    """Los .xlsx de la carpeta, por nombre, sin los «~$…» de Excel ni lo de las subcarpetas."""
    return sorted((p for p in Path(carpeta).iterdir()
                   if p.is_file() and p.suffix.lower() == ".xlsx" and not p.name.startswith("~$")),
                  key=lambda p: p.name.lower())


def main(argv: list[str] | None = None, drive=None) -> int:
    ap = argparse.ArgumentParser(description="Sube una carpeta de Excel de precios al Drive del Escuadrón")
    ap.add_argument("--carpeta", required=True, help="la carpeta con los .xlsx")
    ap.add_argument("--semana", required=True, help="el nombre de la carpeta en el Drive: AAAA-MM-DD")
    ap.add_argument("--semanas", type=int, help="cuántas semanas quedan en el Drive (por defecto, "
                                                f"PRECIOS_DRIVE_SEMANAS o {de.SEMANAS})")
    ap.add_argument("--credenciales", default=str(de.CREDENCIALES),
                    help="el archivo que deja autorizar_drive.py (si no están las variables DRIVE_ESCUADRON_*)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if not de.es_semana(a.semana):
        print("La semana va como AAAA-MM-DD (por ejemplo, 2026-12-29).")
        return 2
    carpeta = Path(a.carpeta)
    if not carpeta.is_dir():
        print(f"No existe la carpeta {carpeta}.")
        return 2
    archivos = archivos_de(carpeta)
    if not archivos:
        print(f"No hay .xlsx en {carpeta}.")
        return 2
    if drive is None:
        try:
            drive = de.Drive.conectar(Path(a.credenciales))
        except de.SinConectar as e:
            print(e)
            return 3
    mb = sum(p.stat().st_size for p in archivos) / 1_048_576
    print(f"Subiendo {len(archivos)} Excel ({mb:.0f} MB) a «{de.RAIZ}/{a.semana}» en el Drive del Escuadrón…",
          flush=True)
    try:
        r = de.subir_semana(drive, archivos, a.semana, guardar=a.semanas or de.semanas_a_guardar(),
                            avisar=lambda t: print(t, flush=True))
    except (de.ErrorDeDrive, ValueError, FileNotFoundError, OSError) as e:
        print(f"No se subió: {de.error_sin_secretos(e) if not isinstance(e, ValueError) else e}. En el Drive no "
              "quedó nada a medias.")
        return 1
    print(f"\nListo: {len(r['archivos'])} Excel ({r['mb']:.0f} MB). La carpeta de la semana, abierta a cualquiera con "
          f"el link:\n{r['carpeta']}")
    if r["reemplazados"]:
        print(f"Esa semana ya estaba: se reemplazaron {r['reemplazados']} archivos (el link es el mismo).")
    if r["borradas"]:
        print(f"Se borraron las semanas más viejas: {', '.join(r['borradas'])} (quedan {r['semanas']}).")
    if r.get("espacio") and r["espacio"].get("total_gb"):
        print(f"La casilla usa {r['espacio']['usado_gb']} GB de {r['espacio']['total_gb']}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
