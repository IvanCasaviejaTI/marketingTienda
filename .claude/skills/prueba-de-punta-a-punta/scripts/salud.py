#!/usr/bin/env python3
"""La salud de la plataforma desde la rutina: ver qué anda y qué no, anotar lo que se probó a mano o de noche, elegir qué
probar y dejar en la pizarra lo que no anda (skill prueba-de-punta-a-punta).

    python salud.py ver [--fallas]                     # el panel en texto (lo mismo que /escuadron#salud)
    python salud.py area-de-hoy                         # las áreas que se rompen esta noche (rotación de la semana)
    python salud.py proximas [--area rrss] [--n 15]     # las que hace más días que no se prueban (las críticas primero)
    python salud.py anotar --clave tablero.mover --estado no_anda --error "…" [--detalle …] [--captura x.jpg] \\
        [--origen exploratoria] [--entorno copia] [--quien ramiro] [--ms 1200]
    python salud.py anotar --archivo noche.json [--quien ramiro]   # varias de una vez: entra una sola vez
    python salud.py falla --clave rrss.validar-planilla --error "…"    # «No anda: …» en la pizarra (arreglo del día)
    python salud.py volvio --fila 123                   # la fila de la pizarra de esa falla pasa a «hecho»

Entra con la cuenta de agente de las rutinas (VIP_API, VIP_EMAIL y VIP_CLAVE), que tiene escuadron.contar y anota
solo lo que se probó en la copia. Lo de producción (--entorno produccion) lo anota la cuenta de pruebas
(ESCUADRON_PRUEBAS_EMAIL y ESCUADRON_PRUEBAS_CLAVE): el servidor no deja que otra lo haga, y salud.py la elige sola.
Las capturas de producción nunca van al cuaderno ni al repo: van con --captura al Storage privado.

El archivo de --archivo es una lista JSON: [{"clave": "tablero.mover", "estado": "no_anda", "error": "…", "detalle":
"…", "captura": "x.jpg", "ms": 1200}, …]. Se anota todo en una corrida, entrando una sola vez (el login tiene un tope
de 10 por minuto y la cuenta se bloquea al quinto error).
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import registro as R  # noqa: E402
from plataforma import Plataforma, tapar  # noqa: E402

# Los orígenes que se anotan a mano o de noche: «humo» es solo la prueba de la mañana (humo.py).
ORIGENES_A_MANO = ("exploratoria", "noche", "manual")

MAPA = AQUI.parents[3] / "backend" / "app" / "data" / "mapa_de_pruebas.json"
# Uruguay no tiene horario de verano desde 2015 (y así no hace falta tzdata en una PC con Windows).
MONTEVIDEO = dt.timezone(dt.timedelta(hours=-3))
API = os.environ.get("VIP_API", "https://core-tienda-api.onrender.com/api/v1")


def mapa() -> dict:
    return json.loads(MAPA.read_text(encoding="utf-8"))


def areas_de(dia: int, m: dict) -> list[dict]:
    """Las áreas que se rompen ese día de la semana (0 = lunes). Pura."""
    return [a for a in m["areas"] if a["noche"] == R.DIAS[dia]] if dia < 5 else []


def proximas(panel: dict, area: str | None, n: int) -> list[dict]:
    """Las funciones que hace más tiempo no se prueban (en ningún entorno), las críticas primero; nunca probadas antes
    que cualquier otra. Pura."""
    criticas = {"alta": 0, "media": 1, "baja": 2}
    fs = [f for f in panel["funciones"] if area is None or f["area"] == area]

    def ultima(f):
        fechas = [r["probado_at"] for r in (f.get("produccion"), f.get("copia")) if r and r.get("probado_at")]
        return max(fechas) if fechas else ""

    return sorted(fs, key=lambda f: (ultima(f) != "", criticas.get(f["critica"], 3), ultima(f), f["clave"]))[:n]


def _cuenta(cual: str) -> Plataforma:
    if cual == "pruebas":
        pl = Plataforma(API, os.environ.get("ESCUADRON_PRUEBAS_EMAIL"), os.environ.get("ESCUADRON_PRUEBAS_CLAVE"))
    else:
        pl = Plataforma(API, os.environ.get("VIP_EMAIL"), os.environ.get("VIP_CLAVE"))
    try:
        pl.entrar()
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"No se pudo entrar: {tapar(str(e), pl.secretos())}") from e
    return pl


def cmd_ver(a) -> int:
    pl = _cuenta(a.cuenta)
    r = pl.get("/escuadron/salud")
    if not r.ok:
        raise SystemExit(f"/escuadron/salud: {r.que_paso()}")
    d = r.datos
    s = d["resumen"]
    print(f"🟢 {s['anda']} andan · 🔴 {s['no_anda']} no andan · ⚪ {s['no_se_pudo']} no se pudieron probar · "
          f"{s['nunca']} sin probar · probadas en 7 días: {s['cobertura_7_dias']['probadas']} de {s['total']}")
    manana = d["corridas"].get("humo-produccion")
    if manana:
        print(f"Última prueba de la mañana: {manana['empezo_at'][:16]}Z, versión {manana.get('commit')}, "
              f"gasto de IA US$ {manana.get('costo_ia_usd')}")
    if d.get("falta_la_de_la_manana"):
        print("⚠️ La prueba de esta mañana no corrió.")
    for f in d["funciones"]:
        p = f.get("produccion") or {}
        if p.get("estado") == "no_anda" or (not a.fallas and p.get("estado") == "no_se_pudo"):
            print(f"- {p.get('estado')} `{f['clave']}` desde {str(p.get('desde_at'))[:16]}: {(p.get('error') or '')[:140]}")
    return 0


def cmd_area_de_hoy(a) -> int:
    hoy = dt.datetime.now(MONTEVIDEO).date()
    dia = R.DIAS.index(a.dia) if a.dia else hoy.weekday()
    areas = areas_de(dia, mapa())
    if not areas:
        print("Hoy no hay noche de romper (fin de semana).")
    for x in areas:
        print(f"{x['clave']}: {x['nombre']}")
    return 0


def cmd_proximas(a) -> int:
    pl = _cuenta(a.cuenta)
    r = pl.get("/escuadron/salud")
    if not r.ok:
        raise SystemExit(f"/escuadron/salud contestó {r.status}")
    hoy = dt.datetime.now(MONTEVIDEO).date()
    areas = [a.area] if a.area else [x["clave"] for x in areas_de(hoy.weekday(), mapa())] or [None]
    por_area = max(1, a.n // len(areas))
    for area in areas:
        for f in proximas(r.datos, area, por_area):
            ultima = max([x["probado_at"] for x in (f.get("produccion"), f.get("copia")) if x] or ["nunca"])
            print(f"{f['clave']} · {f['critica']} · última vez: {ultima[:10]} · {f['nombre']}")
    return 0


def resultados_a_anotar(filas: list[dict], claves_del_mapa: set[str], ahora: dt.datetime) -> list[dict]:
    """Lo que se va a anotar, controlado: cada clave en el mapa, una sola vez, con un estado válido. Las capturas se
    leen aparte. Pura."""
    vistas, out = set(), []
    for f in filas:
        clave = str(f.get("clave") or "").strip()
        if clave not in claves_del_mapa:
            raise SystemExit(f"{clave or '(sin clave)'} no está en el mapa de pruebas")
        if clave in vistas:
            raise SystemExit(f"{clave} está dos veces: va una sola por corrida")
        if f.get("estado") not in ("anda", "no_anda", "no_se_pudo"):
            raise SystemExit(f"{clave}: el estado es anda, no_anda o no_se_pudo")
        vistas.add(clave)
        r = {"clave": clave, "estado": f["estado"], "probado_at": ahora.isoformat()}
        for campo in ("error", "detalle", "url", "ms"):
            if f.get(campo) not in (None, ""):
                r[campo] = f[campo]
        if f.get("captura"):
            r["captura"] = f["captura"]
        out.append(r)
    return out


def cmd_anotar(a) -> int:
    claves = {f["clave"] for f in mapa()["funciones"]}
    ahora = dt.datetime.now(dt.timezone.utc)
    if a.archivo:
        filas = json.loads(Path(a.archivo).read_text(encoding="utf-8"))
    elif a.clave and a.estado:
        filas = [{"clave": a.clave, "estado": a.estado, "error": a.error, "detalle": a.detalle, "url": a.url,
                  "ms": a.ms, "captura": a.captura}]
    else:
        raise SystemExit("Falta --clave y --estado, o --archivo")
    resultados = resultados_a_anotar(filas, claves, ahora)
    # Lo de producción lo anota la cuenta de pruebas (el servidor no deja que la de agente lo haga).
    pl = _cuenta("pruebas" if a.entorno == "produccion" else a.cuenta)
    for r in resultados:
        captura = r.pop("captura", None)
        if captura:
            r["evidencia"] = base64.b64encode(Path(captura).read_bytes()).decode()
    corrida = {"id": a.corrida or f"{a.origen}-{a.entorno}-{ahora:%Y-%m-%dT%H%M%SZ}"[:64], "origen": a.origen,
               "entorno": a.entorno, "empezo_at": ahora.isoformat(), "quien": a.quien}
    junto = {"nuevas_fallas": [], "siguen": [], "volvieron": []}
    # De a 10 capturas por pedido, como pide el servidor; la última cierra la corrida.
    tandas, actual = [], []
    for r in resultados:
        if actual and ("evidencia" in r and sum("evidencia" in x for x in actual) >= 10 or len(actual) >= 400):
            tandas.append(actual)
            actual = []
        actual.append(r)
    tandas.append(actual)
    for n, tanda in enumerate(tandas):
        if n == len(tandas) - 1:
            corrida["termino_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        r = pl.post("/escuadron/salud/resultados", json_={"corrida": corrida, "resultados": tanda})
        if not r.ok:
            raise SystemExit(f"No se anotó: {tapar(r.que_paso(), pl.secretos())[:300]}")
        for k in junto:
            junto[k] += (r.datos or {}).get(k) or []
    print(json.dumps({"anotadas": len(resultados), **junto}, ensure_ascii=False))
    return 0


def cmd_falla(a) -> int:
    f = next((x for x in mapa()["funciones"] if x["clave"] == a.clave), None)
    if f is None:
        raise SystemExit(f"{a.clave} no está en el mapa de pruebas")
    pl = _cuenta("agente")
    titulo = f"No anda: {f['pantalla']}"[:200]
    detalle = (f"Lo vio la prueba de la mañana ({dt.datetime.now(MONTEVIDEO):%d/%m %H:%M}).\n\n"
               f"Qué se probó: {f['camino_feliz']}\n\nQué pasó: {a.error}\n\n"
               f"Desde cuándo y la captura: /escuadron#salud (función `{a.clave}`).")
    estado = "en_curso" if f["critica"] == "alta" or f["area"] in ("entrada", "rrss") else "anotado"
    r = pl.post("/escuadron/pizarra", json_={"lado": "plan", "titulo": titulo, "detalle": detalle[:2000],
                                             "quien": "ramiro", "estado": estado})
    if not r.ok:
        raise SystemExit(f"No se anotó en la pizarra ({r.status}): {r.detalle()[:300]}")
    print(json.dumps({"fila": (r.datos or {}).get("id"), "estado": estado}, ensure_ascii=False))
    return 0


def cmd_volvio(a) -> int:
    pl = _cuenta("agente")
    r = pl.pedir("PATCH", f"/escuadron/pizarra/{a.fila}", json_={"estado": "hecho"})
    print("listo" if r.ok else f"no se pudo ({r.status}): {r.detalle()[:200]}")
    return 0 if r.ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cuenta", choices=("agente", "pruebas"), default="agente")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("ver")
    v.add_argument("--fallas", action="store_true")
    h = sub.add_parser("area-de-hoy")
    h.add_argument("--dia", choices=R.DIAS[:5])
    p = sub.add_parser("proximas")
    p.add_argument("--area")
    p.add_argument("--n", type=int, default=15)
    n = sub.add_parser("anotar")
    n.add_argument("--clave")
    n.add_argument("--estado", choices=("anda", "no_anda", "no_se_pudo"))
    n.add_argument("--archivo", help="una lista JSON de resultados (varias funciones, un solo login)")
    n.add_argument("--error")
    n.add_argument("--detalle")
    n.add_argument("--url")
    n.add_argument("--ms", type=int)
    n.add_argument("--captura")
    n.add_argument("--origen", default="exploratoria", choices=ORIGENES_A_MANO)
    n.add_argument("--entorno", default="copia", choices=("produccion", "copia"))
    n.add_argument("--quien", default="ramiro")
    n.add_argument("--corrida")
    f = sub.add_parser("falla")
    f.add_argument("--clave", required=True)
    f.add_argument("--error", required=True)
    w = sub.add_parser("volvio")
    w.add_argument("--fila", type=int, required=True)
    a = ap.parse_args()
    return {"ver": cmd_ver, "area-de-hoy": cmd_area_de_hoy, "proximas": cmd_proximas, "anotar": cmd_anotar,
            "falla": cmd_falla, "volvio": cmd_volvio}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
