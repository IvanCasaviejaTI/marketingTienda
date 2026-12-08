#!/usr/bin/env python3
"""Completar desde la nube las cadenas que no salieron en la corrida de la plataforma.

La corrida de cada día la hace el servidor de la plataforma. Si falló entera, o una cadena salió
vacía o «no se pudo leer», la rutina de Valentina corre esas cadenas directo desde la nube
(campanas_del_dia.py --solo-cadenas, --camino «Valentina directo») y las suma al día con esto. Las
que la nube no puede leer (sus sitios bloquean las IP de la nube) no se intentan: quedan con su
motivo.

    python completar_desde_la_nube.py faltan --dia $S/campanas_2026-12-07.json      # JSON: cuáles correr
    python completar_desde_la_nube.py unir --dia $S/campanas_2026-12-07.json \
        --directo $S/directo/campanas_2026-12-07.json                               # las suma y rehace el Excel

Sin el día de la plataforma (--dia no existe), «faltan» devuelve todas y «unir» deja como día lo que
salió de la nube.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import campanas_del_dia as cd  # noqa: E402

CAMINO_NUBE = "Valentina directo"
# Las que desde la nube no se pueden leer (diagnóstico del 07/12/2026: Cloudflare bloquea por IP
# todo lo que sale de la nube, con cualquier navegador). Por eso las lee la plataforma.
BLOQUEADAS_EN_LA_NUBE = {
    "FarmaShop": "su sitio bloquea las IP de la nube (Cloudflare): solo la lee la plataforma",
    "Botiga": "su sitio bloquea las IP de la nube (Cloudflare): solo la lee la plataforma",
}


def cadenas_esperadas() -> list[str]:
    """Las 22: las cinco grandes y una por archivo de cadenas/ (su CADENA), sin cargar los módulos."""
    extra = []
    for f in cd.modulos_de_cadenas():
        m = re.search(r'^CADENA\s*=\s*"([^"]+)"', f.read_text(encoding="utf-8"), re.M)
        if m:
            extra.append(m.group(1))
    return cd.orden_cadenas(set(cd.ORDEN_CADENAS) | set(extra))


def faltan(datos: dict | None, esperadas: list[str] | None = None) -> dict:
    """Qué cadenas correr desde la nube: las que no están en el día de la plataforma, las que no se
    pudieron leer ahí y las que salieron vacías. Las bloqueadas en la nube van aparte. Pura."""
    esperadas = esperadas or cadenas_esperadas()
    cadenas = (datos or {}).get("cadenas") or {}
    motivos = {}
    for c in esperadas:
        x = cadenas.get(c)
        if datos is None:
            motivos[c] = "la corrida de la plataforma no está"
        elif x is None:
            motivos[c] = "no está en la corrida de la plataforma"
        elif x.get("estado") != "ok":
            motivos[c] = f"en la plataforma: {x.get('estado')}" + (f" ({x['detalle']})" if x.get("detalle") else "")
        elif not x.get("filas"):
            motivos[c] = "en la plataforma salió vacía"
    correr = [c for c in motivos if c not in BLOQUEADAS_EN_LA_NUBE]
    return {"correr": correr, "motivos": motivos,
            "bloqueadas": {c: BLOQUEADAS_EN_LA_NUBE[c] for c in motivos if c in BLOQUEADAS_EN_LA_NUBE},
            "todas": datos is None}


def _mejor(plataforma: dict | None, nube: dict | None) -> bool:
    """Si lo de la nube le gana a lo de la plataforma para esa cadena."""
    if not nube:
        return False
    if not plataforma or plataforma.get("estado") != "ok":
        return nube.get("estado") == "ok" or not plataforma
    return nube.get("estado") == "ok" and nube.get("filas", 0) > plataforma.get("filas", 0)


def unir(plataforma: dict | None, directo: dict, corridas: list[str]) -> dict:
    """El día con las cadenas de `corridas` tomadas de la corrida desde la nube (cuando salieron
    mejor que en la plataforma). «Nuevas hoy» de cada cadena sale de la corrida de donde vino. Pura."""
    if plataforma is None:
        out = dict(directo)
        out["info"] = ["La corrida de la plataforma no estuvo: todo salió desde la nube (Valentina directo)."] \
            + list(directo.get("info") or [])
        return out
    cad_p, cad_n = plataforma.get("cadenas") or {}, directo.get("cadenas") or {}
    tomadas = [c for c in corridas if _mejor(cad_p.get(c), cad_n.get(c))]
    sin_suerte = [c for c in corridas if c not in tomadas]
    promos = [f for f in plataforma.get("promos") or [] if f.get("cadena") not in tomadas] \
        + [f for f in directo.get("promos") or [] if f.get("cadena") in tomadas]
    orden = cd.orden_cadenas({f.get("cadena") for f in promos})
    promos.sort(key=lambda f: (orden.index(f.get("cadena")), f.get("orden", 999)))
    claves_tomadas = {f.get("clave") for f in directo.get("promos") or [] if f.get("cadena") in tomadas}
    claves_dejadas = {f.get("clave") for f in plataforma.get("promos") or [] if f.get("cadena") in tomadas}
    nuevas = [k for k in plataforma.get("nuevas_hoy") or [] if k not in claves_dejadas] \
        + [k for k in directo.get("nuevas_hoy") or [] if k in claves_tomadas]
    cadenas = dict(cad_p)
    for c in tomadas:
        cadenas[c] = dict(cad_n[c], camino=CAMINO_NUBE)
    for c in sin_suerte:
        if c in cad_n:
            previo = cadenas.get(c) or {}
            cadenas[c] = dict(previo, detalle="; ".join(x for x in (
                previo.get("detalle"), f"desde la nube: {cad_n[c].get('detalle') or cad_n[c].get('estado')}") if x))
    orden_c = cd.orden_cadenas(set(cadenas))
    out = dict(plataforma)
    out.update({
        "promos": promos, "nuevas_hoy": list(dict.fromkeys(nuevas)),
        "cadenas": dict(sorted(cadenas.items(), key=lambda kv: orden_c.index(kv[0]))),
        "hosts_nube": directo.get("hosts") or [],
        "avisos": list(plataforma.get("avisos") or []) + [f"(nube) {x}" for x in directo.get("avisos") or []],
        "info": list(plataforma.get("info") or []) + (
            [f"Completadas desde la nube (Valentina directo): {', '.join(tomadas)}."] if tomadas else []) + (
            [f"Probadas desde la nube sin suerte: {', '.join(sin_suerte)}."] if sin_suerte else []),
    })
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("faltan")
    f.add_argument("--dia", required=True)
    u = sub.add_parser("unir")
    u.add_argument("--dia", required=True, help="el día de la plataforma (se reescribe con lo sumado)")
    u.add_argument("--directo", required=True, help="el JSON de la corrida desde la nube")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    dia = Path(a.dia)
    plataforma = json.loads(dia.read_text(encoding="utf-8")) if dia.is_file() else None
    if a.cmd == "faltan":
        print(json.dumps(faltan(plataforma), ensure_ascii=False, indent=1))
        return 0
    directo = json.loads(Path(a.directo).read_text(encoding="utf-8"))
    corridas = list((directo.get("cadenas") or {}).keys())
    datos = unir(plataforma, directo, corridas)
    dia.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    cd.excel_desde_datos(datos, dia.with_suffix(".xlsx"))
    tomadas = [c for c in corridas if (datos.get("cadenas") or {}).get(c, {}).get("camino") == CAMINO_NUBE]
    print(f"Desde la nube: {', '.join(tomadas) or 'ninguna'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
