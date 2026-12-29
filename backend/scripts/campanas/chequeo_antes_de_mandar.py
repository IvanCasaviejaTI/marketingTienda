#!/usr/bin/env python3
"""Antes de mandarle el mail a marketing: ¿están las 22 cadenas y funcionó el historial?

El mail no sale incompleto sin avisar. Para cada cadena tiene que haber un resultado (de la
plataforma, o completado desde la nube); el historial tiene que haber andado. Si después de todos
los caminos todavía falta algo, el mail sale igual con esas cadenas nombradas y su motivo, y ANTES
va un aviso corto a Ivan (alerta_a_ivan). Las que no dejan entrar al servidor y se bajan desde la
oficina (campanas_del_dia.DESDE_LA_OFICINA: Electrohogar, desde el 29/12/2026) no faltan: van en
«desde_la_oficina» y en una línea del mail («Electrohogar: se baja desde la oficina (…)»), sin aviso.

    python chequeo_antes_de_mandar.py --dia $S/campanas_2026-12-07.json --lecturas $S/lecturas.json \
        --historial "$(cat $S/historial.estado)"

Devuelve un JSON (listo, faltan, desde_la_oficina, gdu_sin_carrusel, gdu_carrusel_sin_imagen, historial, banners,
alerta_a_ivan, para_el_mail)
y sale con 0 si está todo, 1 si falta algo (el mail va igual, con el aviso a Ivan antes).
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

# GDU es el foco del scrapeo (Ivan, 23/12/2026): su portada siempre tiene carrusel principal. Si una
# cadena de GDU sale «ok» sin ninguna fila del carrusel, el sitio cambió cómo lo arma y faltan campañas,
# aunque la cadena no esté en «faltan».
GDU = tuple(cn.cd.GDU)  # Disco, Devoto y Géant
CARRUSEL = "Carrusel principal"


def _es_carrusel(f: dict) -> bool:
    """La fila viene del carrusel principal (la posición puede venir unida con «; » cuando la fila juntó
    varios banners)."""
    return any(p.strip().startswith(CARRUSEL) for p in (f.get("posicion") or "").split(";"))


def _gdu_leidas(cadenas: dict, esperadas: list[str]) -> list[str]:
    return [c for c in GDU if c in esperadas and (cadenas.get(c) or {}).get("estado") == "ok"]


def gdu_sin_carrusel(cadenas: dict, filas: list[dict], esperadas: list[str]) -> list[str]:
    """Las cadenas de GDU leídas «ok» sin ninguna fila del carrusel principal."""
    con = {f.get("cadena") for f in filas if _es_carrusel(f)}
    return [c for c in _gdu_leidas(cadenas, esperadas) if c not in con]


def gdu_carrusel_sin_imagen(cadenas: dict, filas: list[dict], esperadas: list[str]) -> dict[str, tuple[int, int]]:
    """Las cadenas de GDU leídas «ok» cuyo carrusel principal salió con más de la mitad de los banners sin
    imagen: {cadena: (sin imagen, total)}. Si GDU renombra el atributo de la carga diferida, la diapositiva
    sale con imagen="" y sin hash, y sin la imagen no hay pauta que leer. La cadena sin carrusel no entra:
    esa ya la avisa gdu_sin_carrusel."""
    r = {}
    for c in _gdu_leidas(cadenas, esperadas):
        del_carrusel = [f for f in filas if f.get("cadena") == c and _es_carrusel(f)]
        sin = sum(1 for f in del_carrusel if not (f.get("imagen") or f.get("imagen_hash")))
        if del_carrusel and sin * 2 > len(del_carrusel):
            r[c] = (sin, len(del_carrusel))
    return r


def _y(nombres: list[str]) -> str:
    return nombres[0] if len(nombres) == 1 else ", ".join(nombres[:-1]) + " y " + nombres[-1]


def _todas_gdu(cadenas_con_falla, esperadas: list[str]) -> bool:
    """Fallan todas las de GDU que se esperaban (y son más de una): va una sola línea en el mail."""
    gdu = [c for c in GDU if c in esperadas]
    return len(gdu) > 1 and list(cadenas_con_falla) == gdu


def chequear(datos: dict | None, historial: str, lecturas: dict | None = None,
             esperadas: list[str] | None = None) -> dict:
    """Pura. `historial` es «ok» o el motivo por el que no anduvo."""
    esperadas = esperadas or cn.cadenas_esperadas()
    cadenas = (datos or {}).get("cadenas") or {}
    filas = (datos or {}).get("promos") or []
    lista, faltan, de_la_oficina = [], [], []
    for c in esperadas:
        x = cadenas.get(c)
        if x and x.get("estado") == "ok":
            lista.append({"cadena": c, "estado": "ok", "filas": x.get("filas", 0), "camino": x.get("camino") or "",
                          "nota": "" if x.get("filas") else "se leyó y no tiene campañas publicadas hoy"})
            continue
        if x and x.get("estado") == cn.cd.DESDE_OFICINA:
            # No deja entrar al servidor (Electrohogar, Ivan 29/12/2026): se dice en el mail, sin aviso a Ivan.
            lista.append({"cadena": c, "estado": cn.cd.DESDE_OFICINA, "filas": 0, "camino": x.get("camino") or "",
                          "motivo": x.get("detalle") or ""})
            de_la_oficina.append({"cadena": c, "motivo": x.get("detalle") or ""})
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
    para_el_mail += [f"{x['cadena']}: {cn.cd.DESDE_OFICINA}" + (f" ({x['motivo']})" if x["motivo"] else "")
                     for x in de_la_oficina]
    sin_carrusel = gdu_sin_carrusel(cadenas, filas, esperadas)
    # Si fallan todas las de GDU, una sola línea: tres líneas iguales en el mail no dicen más que una.
    sobre_carrusel = ("sin el carrusel principal de la portada (el sitio cambió cómo lo arma); faltan esas "
                      "campañas y algunas pueden salir como que se fueron")
    if _todas_gdu(sin_carrusel, esperadas):
        para_el_mail.append(f"{_y(sin_carrusel)}: se leyó, pero {sobre_carrusel}")
    else:
        para_el_mail += [f"{c}: se leyó, pero {sobre_carrusel}" for c in sin_carrusel]
    sin_imagen = gdu_carrusel_sin_imagen(cadenas, filas, esperadas)
    if _todas_gdu(sin_imagen, esperadas):
        para_el_mail.append(f"{_y(list(sin_imagen))}: se leyó el carrusel principal, pero salió casi sin imágenes "
                            "en las tres (el sitio cambió cómo las carga); esas campañas pueden estar incompletas")
    else:
        para_el_mail += [f"{c}: se leyó el carrusel principal, pero {sin} de {total} banners salieron sin imagen "
                         "(el sitio cambió cómo las carga); esas campañas pueden estar incompletas"
                         for c, (sin, total) in sin_imagen.items()]
    if not historial_ok:
        para_el_mail.append("Hoy sin comparar con los días anteriores: el historial no respondió "
                            f"({historial or 'sin detalle'}). Todo sale como foto del día.")
    alerta = None
    if faltan or not historial_ok or sin_carrusel or sin_imagen:
        partes = []
        if faltan:
            partes.append("Faltan " + "; ".join(f"{x['cadena']} ({x['motivo']})" for x in faltan) + ".")
        if sin_carrusel:
            partes.append("No se leyó el carrusel principal de " + ", ".join(sin_carrusel)
                          + ": hay que arreglar el scrapeo de GDU.")
        if sin_imagen:
            partes.append(f"El carrusel principal de {', '.join(sin_imagen)} salió casi sin imágenes: GDU cambió "
                          "la carga diferida, hay que arreglar el scrapeo.")
        if not historial_ok:
            partes.append(f"El historial no anduvo ({historial or 'sin detalle'}): sin «Arrancaron hoy».")
        alerta = (f"Campañas de la competencia del {dia}, antes del mail a marketing. " + " ".join(partes)
                  + " El mail sale igual, con esto marcado.")
    return {"listo": not faltan and historial_ok and not sin_carrusel and not sin_imagen, "fecha": fecha,
            "cadenas": lista, "faltan": faltan, "desde_la_oficina": de_la_oficina, "gdu_sin_carrusel": sin_carrusel,
            "gdu_carrusel_sin_imagen": list(sin_imagen),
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
