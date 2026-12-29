"""Lo que Valentina necesita para escribir el mail de campañas, a partir del JSON de hoy y de los
días anteriores (historial_campanas.py bajar). Sin red y sin inventar nada: solo ordena y cuenta.

    python resumen_del_dia.py --hoy /tmp/campanas/campanas_2026-12-08.json --historial /tmp/campanas/historial

Devuelve un JSON con:
  arrancaron_hoy         las nuevas, agrupadas por cadena, la más fuerte primero (lugar 1 o 2 del
                         carrusel, día de banco, descuento grande) y con el porqué de la fuerza
  siguen                 por cadena, las 3 más fuertes de las que ya estaban
  terminan_esta_semana   las que dicen que terminan en los próximos 7 días
  se_fueron              las que estaban en la corrida anterior y hoy no (solo de cadenas que se
                         pudieron leer los dos días)
  se_repite              por cadena, los días de banco que aparecen en varios de los días guardados
  vista_en               en cada fila, en cuántos de los días guardados estaba (y desde cuándo)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

BANCOS = ("Santander", "HiperMás", "OCA", "BROU", "Itaú", "BBVA", "Scotiabank", "Midinero", "Prex", "Cabal",
          "Creditel", "ANDA", "Visa", "Mastercard")
CAMPOS = ("cadena", "promo", "tipo", "dias", "medio_condicion", "vigencia", "posicion", "fuente")
# El estado de las que no dejan entrar al servidor (campanas_del_dia.DESDE_OFICINA, el mismo texto: lo
# controla tests/test_electrohogar_desde_la_oficina.py): no van en «no_se_pudo_leer» sino aparte.
DESDE_OFICINA = "se baja desde la oficina"


def fuerza(fila: dict) -> tuple[int, list[str]]:
    """Qué tan fuerte es una campaña, con el porqué: el lugar 1 o 2 del carrusel principal (lo
    primero que ve el cliente), un día fijo con un banco y un descuento grande."""
    puntos, por_que = 0, []
    posiciones = (fila.get("posicion") or "").split("; ")
    if any(re.match(r"Carrusel principal [12]/", p) for p in posiciones):
        puntos += 3
        por_que.append("carrusel principal, lugar " + next(p.split()[2].split("/")[0] for p in posiciones
                                                            if re.match(r"Carrusel principal [12]/", p)))
    elif any(p.startswith("Carrusel principal") for p in posiciones):
        puntos += 1
        por_que.append("en el carrusel principal")
    medio, dias = fila.get("medio_condicion") or "", fila.get("dias") or ""
    bancos = [b for b in BANCOS if b in medio]
    if bancos and dias and dias != "Todos los días":
        puntos += 2
        por_que.append(f"{dias.lower()} con {bancos[0]}")
    pcts = [int(x) for x in re.findall(r"(\d{1,2})\s?%", f"{fila.get('promo', '')} {fila.get('ocr', '')}")]
    if pcts and max(pcts) >= 30:
        puntos += 2
        por_que.append(f"hasta {max(pcts)}%")
    elif pcts and max(pcts) >= 20:
        puntos += 1
        por_que.append(f"hasta {max(pcts)}%")
    return puntos, por_que


def _corta(fila: dict, extra: dict | None = None) -> dict:
    p, por_que = fuerza(fila)
    return {**{k: fila.get(k) or "" for k in CAMPOS}, "hasta": fila.get("hasta"), "fuerza": p,
            "por_que": ", ".join(por_que), **(extra or {})}


def _leidas(datos: dict | None) -> set[str]:
    return {c for c, x in ((datos or {}).get("cadenas") or {}).items() if (x or {}).get("estado") == "ok"}


def resumen(hoy: dict, historial: list[dict]) -> dict:
    fecha = dt.date.fromisoformat(hoy["fecha"])
    previos = sorted((d for d in historial if d.get("fecha", "") < hoy["fecha"]), key=lambda d: d["fecha"])
    anterior = next((d for d in previos if d["fecha"] == hoy.get("comparado_con")), previos[-1] if previos else None)
    vistas: dict[str, list[str]] = {}
    for d in previos:
        for f in d.get("promos") or []:
            vistas.setdefault(f.get("clave"), []).append(d["fecha"])
    dias_guardados = len(previos) + 1

    def con_vista(f):
        antes = vistas.get(f["clave"], [])
        return {"vista_en": f"{len(antes) + 1} de {dias_guardados} días",
                "desde_cuando": antes[0] if antes else hoy["fecha"]}

    nuevas = set(hoy.get("nuevas_hoy") or [])
    filas = hoy.get("promos") or []
    arrancaron: dict[str, list[dict]] = {}
    siguen: dict[str, list[dict]] = {}
    for f in filas:
        destino = arrancaron if f["clave"] in nuevas else siguen
        destino.setdefault(f["cadena"], []).append(_corta(f, con_vista(f)))

    def ordenar(grupos, tope=None):
        for v in grupos.values():
            v.sort(key=lambda x: -x["fuerza"])
        orden = sorted(grupos, key=lambda c: -max(x["fuerza"] for x in grupos[c]))
        return [{"cadena": c, "campanas": grupos[c][:tope]} for c in orden]

    terminan = []
    for f in filas:
        if f.get("hasta"):
            h = dt.date.fromisoformat(f["hasta"])
            if fecha <= h <= fecha + dt.timedelta(days=6):
                terminan.append(_corta(f, {"quedan_dias": (h - fecha).days}))
    terminan.sort(key=lambda x: (x["quedan_dias"], -x["fuerza"]))

    se_fueron = []
    if anterior:
        hoy_claves = {f["clave"] for f in filas}
        ambas = _leidas(hoy) & _leidas(anterior) if (hoy.get("cadenas") and anterior.get("cadenas")) else None
        for f in anterior.get("promos") or []:
            if f.get("clave") not in hoy_claves and (ambas is None or f.get("cadena") in ambas):
                se_fueron.append(_corta(f))

    # los días de banco de cada cadena, en cuántos de los días guardados aparecen
    combos: dict[tuple[str, str, str], set[str]] = {}
    for d in previos + [hoy]:
        for f in d.get("promos") or []:
            bancos = [b for b in BANCOS if b in (f.get("medio_condicion") or "")]
            if bancos and f.get("dias") and f["dias"] != "Todos los días":
                combos.setdefault((f["cadena"], f["dias"], bancos[0]), set()).add(d["fecha"])
    se_repite = [{"cadena": c, "dias": di, "banco": b, "dias_vista": len(v), "de": dias_guardados}
                 for (c, di, b), v in sorted(combos.items()) if len(v) >= 2]

    return {
        "fecha": hoy["fecha"], "comparado_con": hoy.get("comparado_con"), "dias_guardados": dias_guardados,
        "ocr": hoy.get("ocr", ""),
        "cadenas": hoy.get("cadenas") or {},
        "no_se_pudo_leer": [f"{c} ({x.get('detalle')})" if x.get("detalle") else c
                            for c, x in (hoy.get("cadenas") or {}).items()
                            if x.get("estado") not in ("ok", DESDE_OFICINA)],
        "desde_la_oficina": [f"{c} ({x.get('detalle')})" if x.get("detalle") else c
                             for c, x in (hoy.get("cadenas") or {}).items() if x.get("estado") == DESDE_OFICINA],
        "sin_comparar": hoy.get("sin_comparar") or [],
        "arrancaron_hoy": ordenar(arrancaron),
        "siguen": ordenar(siguen, tope=3),
        "terminan_esta_semana": terminan,
        "se_fueron": se_fueron,
        "se_repite": se_repite,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hoy", required=True, help="el campanas_AAAA-MM-DD.json de hoy")
    ap.add_argument("--historial", help="la carpeta con los AAAA-MM-DD.json de los días anteriores")
    a = ap.parse_args(argv)
    hoy = json.loads(Path(a.hoy).read_text(encoding="utf-8"))
    historial = []
    if a.historial and Path(a.historial).is_dir():
        for p in sorted(Path(a.historial).glob("*.json")):
            try:
                historial.append(json.loads(p.read_text(encoding="utf-8")))
            except ValueError:
                print(f"aviso: {p.name} no se pudo leer", file=sys.stderr)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    print(json.dumps(resumen(hoy, historial), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
