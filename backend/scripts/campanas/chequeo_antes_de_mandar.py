#!/usr/bin/env python3
"""Antes de mandarle el mail a marketing: ¿están las 22 cadenas y funcionó el historial?

El mail no sale incompleto sin avisar. Para cada cadena tiene que haber un resultado (de la
plataforma, o completado desde la nube); el historial tiene que haber andado. Si después de todos
los caminos todavía falta algo, el mail sale igual con esas cadenas nombradas y su motivo, y ANTES
va un aviso corto a Ivan (alerta_a_ivan).

    python chequeo_antes_de_mandar.py --dia $S/campanas_2026-12-07.json --lecturas $S/lecturas.json \
        --historial "$(cat $S/historial.estado)"

Devuelve un JSON (listo, faltan, historial, banners, alerta_a_ivan, para_el_mail) y sale con 0 si
está todo, 1 si falta algo (el mail va igual, con el aviso a Ivan antes).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import completar_desde_la_nube as cn  # noqa: E402


def chequear(datos: dict | None, historial: str, lecturas: dict | None = None,
             esperadas: list[str] | None = None) -> dict:
    """Pura. `historial` es «ok» o el motivo por el que no anduvo."""
    esperadas = esperadas or cn.cadenas_esperadas()
    cadenas = (datos or {}).get("cadenas") or {}
    filas = (datos or {}).get("promos") or []
    lista, faltan = [], []
    for c in esperadas:
        x = cadenas.get(c)
        if x and x.get("estado") == "ok":
            lista.append({"cadena": c, "estado": "ok", "filas": x.get("filas", 0), "camino": x.get("camino") or "",
                          "nota": "" if x.get("filas") else "se leyó y no tiene campañas publicadas hoy"})
            continue
        motivo = (x or {}).get("detalle") or ("no está en el resultado del día" if datos else "no hay resultado del día")
        if c in cn.BLOQUEADAS_EN_LA_NUBE:  # la nube no la pudo completar
            motivo = f"{motivo}; {cn.BLOQUEADAS_EN_LA_NUBE[c]}"
        lista.append({"cadena": c, "estado": "falta", "filas": (x or {}).get("filas", 0),
                      "camino": (x or {}).get("camino") or "", "motivo": motivo})
        faltan.append({"cadena": c, "motivo": motivo})
    historial_ok = (historial or "").strip() == "ok"
    leidas = {h for h in (lecturas or {})}
    con_imagen = {f.get("imagen_hash") for f in filas if f.get("imagen_hash")}
    sin_leer = sorted(h for h in con_imagen if h not in leidas
                      and not any(f.get("leida_por_valentina") for f in filas if f.get("imagen_hash") == h))
    fecha = (datos or {}).get("fecha") or ""
    dia = dt.date.fromisoformat(fecha).strftime("%d/%m") if fecha else "hoy"
    para_el_mail = [f"{x['cadena']}: no se pudo leer hoy ({x['motivo']})" for x in faltan]
    if not historial_ok:
        para_el_mail.append("Hoy sin comparar con los días anteriores: el historial no respondió "
                            f"({historial or 'sin detalle'}). Todo sale como foto del día.")
    alerta = None
    if faltan or not historial_ok:
        partes = []
        if faltan:
            partes.append("Faltan " + "; ".join(f"{x['cadena']} ({x['motivo']})" for x in faltan) + ".")
        if not historial_ok:
            partes.append(f"El historial no anduvo ({historial or 'sin detalle'}): sin «Arrancaron hoy».")
        alerta = (f"Campañas de la competencia del {dia}, antes del mail a marketing. " + " ".join(partes)
                  + " El mail sale igual, con esto marcado.")
    return {"listo": not faltan and historial_ok, "fecha": fecha, "cadenas": lista, "faltan": faltan,
            "historial": {"ok": historial_ok, "detalle": historial or ""},
            "banners": {"con_imagen": len(con_imagen), "sin_leer": len(sin_leer)},
            "alerta_a_ivan": alerta, "para_el_mail": para_el_mail}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dia", required=True)
    ap.add_argument("--lecturas", help="el caché de lecturas de Valentina")
    ap.add_argument("--historial", default="", help="«ok» o el motivo por el que no anduvo")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    dia = Path(a.dia)
    datos = json.loads(dia.read_text(encoding="utf-8")) if dia.is_file() else None
    lecturas = {}
    if a.lecturas and Path(a.lecturas).is_file():
        lecturas = json.loads(Path(a.lecturas).read_text(encoding="utf-8")) or {}
    r = chequear(datos, a.historial, lecturas)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r["listo"] else 1


if __name__ == "__main__":
    sys.exit(main())
