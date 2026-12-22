#!/usr/bin/env python3
"""El mapa de pruebas de Core Tienda (backend/app/data/mapa_de_pruebas.json): leerlo, controlarlo y pasarlo a Markdown.

Ivan (22/12/2026): «el Escuadrón tiene que probar toda la app, como usuarios, como testers, romperla de todas las
maneras, probar cada rincón de la aplicación y tener la seguridad de qué anda y qué no anda». El mapa es la lista de
todo lo que hay que probar: cada pantalla y cada función, con quién la usa, el camino feliz, los casos borde, cómo
intentar romperla, si usa la IA, qué datos crea y cómo se limpian, qué tan crítica es y dónde se puede probar. El JSON
es la fuente única; el Markdown se genera.

    python scripts/mapa_de_pruebas.py --md          # escribe docs/equipo-nocturno/MAPA_DE_PRUEBAS.md
    python scripts/mapa_de_pruebas.py --verificar   # qué pantalla o ruta de la API falta en el mapa (importa la app)

Lo controla backend/tests/test_mapa_de_pruebas.py: si mañana sale una pantalla, una ruta o un trabajo de fondo nuevo
sin su entrada, el CI se pone en rojo. Solo biblioteca estándar (salvo --verificar, que importa la app).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

BACKEND = pathlib.Path(__file__).resolve().parents[1]
RAIZ = BACKEND.parent
MAPA = BACKEND / "app" / "data" / "mapa_de_pruebas.json"
MARKDOWN = RAIZ / "docs" / "equipo-nocturno" / "MAPA_DE_PRUEBAS.md"

TIPOS = ("pantalla", "funcion", "fondo", "api")
CRITICAS = ("alta", "media", "baja")
DONDES = ("produccion", "solo_lectura_en_produccion", "solo_copia")
NOCHES = ("lunes", "martes", "miercoles", "jueves", "viernes")
CAMPOS = ("clave", "area", "tipo", "pantalla", "ruta", "api", "quien", "permiso", "que_hace", "camino_feliz",
          "casos_borde", "como_romperla", "usa_ia", "critica", "datos", "donde", "humo", "umbral_ms", "ia_rotacion")
CLAVE = re.compile(r"^[a-z0-9-]+\.[a-z0-9-]+$")
METODO_Y_RUTA = re.compile(r"^(GET|POST|PUT|PATCH|DELETE) (/\S*)$")
TRABAJO = re.compile(r"^run_\w+$")
MAIN = BACKEND / "app" / "main.py"

# Rutas de la API que a propósito no van en el mapa, cada una con su motivo. Hoy no hay ninguna: si hace falta una,
# va acá con el porqué (y el test lo controla).
RUTAS_SIN_ENTRADA: dict[str, str] = {}

# Rutas de ramas que estaban abiertas cuando entró el mapa (22/12/2026): así, si entran después, su CI no se pone en
# rojo por algo que no sabían. Cuentan como cubiertas (existan o no). Cuando una entra, la noche de su área le escribe
# su entrada en el mapa y la saca de acá (el test no lo puede exigir sin poner en rojo a esa misma rama).
RUTAS_POR_LLEGAR: dict[str, str] = {
    **{f"{m} /api/v1/escuadron/{r}": "feat/escuadron-proactivo (#252): el uso de cada agente"
       for m, r in (("GET", "uso"), ("GET", "uso/contactos"))},
    **{f"{m} /api/v1/escuadron/proyectos{r}": "feat/cronograma-de-proyectos: el cronograma de la oficina"
       for m, r in (("GET", ""), ("POST", ""), ("PATCH", "/{}"), ("POST", "/{}/etapas"), ("GET", "/etapas/{}"),
                    ("PATCH", "/etapas/{}"), ("PUT", "/etapas/{}/tarjetas"), ("POST", "/cargar"))},
    **{f"{m} /api/v1/clientes-vip/{r}": "feat/vip-etapa6: Clientes VIP, etapa 6"
       for m, r in (("GET", "etapa6/estado"), ("GET", "etapa6/resumen"), ("GET", "otras-cargas"), ("POST", "otras-cargas"),
                    ("POST", "otras-cargas/{}/filas"), ("POST", "otras-cargas/{}/terminar"), ("GET", "tienda/peso"),
                    ("GET", "tienda/seleccion"), ("GET", "tienda/seleccion/lista"), ("PUT", "tienda/regla"),
                    ("GET", "loyalty/resumen"), ("GET", "marca-propia/estado"), ("GET", "salesforce/estado"),
                    ("POST", "salesforce/sincronizar"), ("GET", "gestion/grupo/composicion"))},
}


def cargar(ruta: pathlib.Path = MAPA) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8"))


def normalizar(metodo_y_ruta: str) -> str:
    """«GET /api/v1/watchlist/{watchlist_id}/» → «GET /api/v1/watchlist/{}»: los parámetros se llaman como sea y la
    barra final no cuenta. Pura."""
    metodo, _, ruta = metodo_y_ruta.strip().partition(" ")
    ruta = re.sub(r"\{[^}]*\}", "{}", ruta.strip()).rstrip("/") or "/"
    return f"{metodo.upper()} {ruta}"


def rutas_de_la_app(app) -> list[str]:
    """Todas las rutas de la app como «MÉTODO /ruta», también las de los routers incluidos (FastAPI 0.139 los deja
    adentro de un _IncludedRouter, sin copiarlas a app.routes)."""
    def recorrer(rutas, prefijo=""):
        for r in rutas:
            contexto = getattr(r, "include_context", None)
            if contexto is not None:
                yield from recorrer(contexto.included_router.routes, prefijo + (contexto.prefix or ""))
            elif getattr(r, "methods", None) and hasattr(r, "path"):
                for metodo in sorted(set(r.methods) - {"HEAD", "OPTIONS"}):
                    yield f"{metodo} {prefijo}{r.path}"
    return sorted(set(recorrer(app.routes)))


def trabajos_de_fondo(main: pathlib.Path = MAIN) -> list[str]:
    """Los trabajos de fondo que arranca el servidor (cada `asyncio.create_task(run_…(…))` de app/main.py): la
    curaduría de Lucía, el archivado de tarjetas, las purgas, mantener despierto… No tienen pantalla ni ruta, así que
    sin esto no se verían si dejan de correr."""
    return sorted(set(re.findall(r"create_task\(\s*(run_\w+)\(", main.read_text(encoding="utf-8"))))


def trabajos_sin_entrada(mapa: dict, trabajos: list[str]) -> list[str]:
    """Los trabajos de fondo sin una entrada que los nombre (en `trabajos`), y los que el mapa nombra y ya no
    arrancan. Pura."""
    nombrados = {t for f in mapa["funciones"] for t in f.get("trabajos") or []}
    malos = [f"{t}: ningún trabajo de fondo del mapa lo nombra" for t in trabajos if t not in nombrados]
    malos += [f"{t}: el mapa lo nombra y app/main.py no lo arranca" for t in sorted(nombrados - set(trabajos))]
    return malos


def pantallas_del_front(raiz: pathlib.Path = RAIZ) -> list[str]:
    """Cada page.tsx de frontend/app como ruta («/», «/login», «/precios/listas»…). Las de un dato en la ruta ([id])
    no hay hoy; si aparecen, van con su forma («/x/[id]»)."""
    app = raiz / "frontend" / "app"
    rutas = set()
    for p in app.rglob("page.tsx"):
        partes = [x for x in p.relative_to(app).parent.parts if not (x.startswith("(") and x.endswith(")"))]
        rutas.add("/" + "/".join(partes))
    return sorted(rutas)


def problemas(mapa: dict) -> list[str]:
    """Lo que está mal en el mapa en sí (claves, campos, valores). Pura."""
    malos: list[str] = []
    areas = {a["clave"]: a for a in mapa.get("areas", [])}
    for a in areas.values():
        if a.get("noche") not in NOCHES:
            malos.append(f"el área {a['clave']} no tiene noche de lunes a viernes")
    vistas: set[str] = set()
    for f in mapa.get("funciones", []):
        clave = f.get("clave", "?")
        faltan = [c for c in CAMPOS if c not in f]
        if faltan:
            malos.append(f"{clave}: le faltan {', '.join(faltan)}")
            continue
        if clave in vistas:
            malos.append(f"{clave}: repetida")
        vistas.add(clave)
        if not CLAVE.match(clave) or clave.split(".")[0] != f["area"]:
            malos.append(f"{clave}: la clave tiene que ser <área>.<nombre> en minúsculas")
        if f["area"] not in areas:
            malos.append(f"{clave}: el área {f['area']} no existe")
        if f["tipo"] not in TIPOS:
            malos.append(f"{clave}: tipo {f['tipo']!r}")
        if f["critica"] not in CRITICAS:
            malos.append(f"{clave}: crítica {f['critica']!r}")
        if f["donde"] not in DONDES:
            malos.append(f"{clave}: dónde {f['donde']!r}")
        for campo in ("pantalla", "quien", "permiso", "que_hace", "camino_feliz"):
            if not str(f[campo] or "").strip():
                malos.append(f"{clave}: {campo} vacío")
        if not isinstance(f["usa_ia"], bool):
            malos.append(f"{clave}: usa_ia tiene que ser true o false")
        if not f["como_romperla"]:
            malos.append(f"{clave}: falta cómo intentar romperla")
        if not f["casos_borde"] or not all(str(x).strip() for x in f["casos_borde"]):
            malos.append(f"{clave}: faltan los casos borde")
        for t in f.get("trabajos") or []:
            if not TRABAJO.match(str(t)):
                malos.append(f"{clave}: trabajo de fondo mal escrito: {t!r}")
        if f.get("trabajos") and f["tipo"] != "fondo":
            malos.append(f"{clave}: solo una entrada de tipo fondo nombra trabajos")
        if not isinstance(f["datos"], dict) or not {"crea", "limpieza"} <= set(f["datos"]):
            malos.append(f"{clave}: datos tiene que traer crea y limpieza")
        for a in f["api"]:
            if not METODO_Y_RUTA.match(a):
                malos.append(f"{clave}: API mal escrita: {a!r}")
        if f["tipo"] == "pantalla":
            if not f["ruta"] or not str(f["ruta"]).startswith("/"):
                malos.append(f"{clave}: una pantalla lleva su ruta")
            if f["donde"] == "solo_copia":
                malos.append(f"{clave}: abrir una pantalla siempre se puede en producción")
            if not f["humo"]:
                malos.append(f"{clave}: toda pantalla se abre en la prueba de la mañana (humo)")
            if not f.get("acceso"):
                malos.append(f"{clave}: falta acceso (los permisos para llegar)")
    return malos


def pantallas_sin_entrada(mapa: dict, pantallas: list[str]) -> list[str]:
    """Las pantallas del front sin su entrada de tipo pantalla (exactamente una por ruta). Pura."""
    por_ruta: dict[str, int] = {}
    for f in mapa["funciones"]:
        if f["tipo"] == "pantalla":
            por_ruta[f["ruta"]] = por_ruta.get(f["ruta"], 0) + 1
    malos = [f"{r}: sin entrada de pantalla" for r in pantallas if r not in por_ruta]
    malos += [f"{r}: {n} entradas de pantalla (va una)" for r, n in por_ruta.items() if n > 1]
    malos += [f"{r}: es una pantalla del mapa que no existe en frontend/app" for r in por_ruta if r not in pantallas]
    return malos


def rutas_sin_entrada(mapa: dict, rutas: list[str]) -> list[str]:
    """Las rutas de la API que ninguna entrada nombra (salvo RUTAS_SIN_ENTRADA), y las que el mapa nombra y no
    existen. Pura."""
    cubiertas = {normalizar(a) for f in mapa["funciones"] for a in f["api"]}
    existen = {normalizar(r) for r in rutas}
    sin_motivo = {normalizar(r) for r in RUTAS_SIN_ENTRADA} | {normalizar(r) for r in RUTAS_POR_LLEGAR}
    malos = [f"{r}: ninguna entrada del mapa la nombra" for r in rutas
             if normalizar(r) not in cubiertas and normalizar(r) not in sin_motivo]
    malos += [f"{r}: el mapa la nombra y no existe en la API" for r in sorted(cubiertas - existen)]
    return malos


# --------------------------------------------------------------------------- Markdown

_NOCHE = {"lunes": "lunes", "martes": "martes", "miercoles": "miércoles", "jueves": "jueves", "viernes": "viernes"}
_DONDE = {"produccion": "en producción, limpiando lo que crea", "solo_lectura_en_produccion":
          "en producción solo se mira; lo que escribe, en la copia", "solo_copia": "solo en la copia"}


def a_markdown(mapa: dict) -> str:
    """El mapa para leer. Se genera: no se edita a mano. Pura."""
    funciones = mapa["funciones"]
    por_area: dict[str, list[dict]] = {}
    for f in funciones:
        por_area.setdefault(f["area"], []).append(f)
    criticas = sum(f["critica"] == "alta" for f in funciones)
    con_ia = sum(f["usa_ia"] for f in funciones)
    diarias = sum(bool(f["humo"]) for f in funciones)
    o = [
        "# El mapa de pruebas de Core Tienda",
        "",
        "> Se genera desde `backend/app/data/mapa_de_pruebas.json` con "
        "`python backend/scripts/mapa_de_pruebas.py --md`. **No lo edites a mano**: cambiá el JSON.",
        "",
        "Ivan (22/12/2026): «el Escuadrón es un equipo dedicado a la plataforma y a Tienda Inglesa; tienen que probar "
        "toda la app, como usuarios, como testers, romperla de todas las maneras, probar cada rincón de la aplicación "
        "y tener la seguridad de qué anda y qué no anda».",
        "",
        f"Son **{len(funciones)} funciones** en **{len(mapa['areas'])} áreas**: {criticas} críticas (las usa gente "
        f"todos los días), {con_ia} con IA y {diarias} que la prueba de la mañana prueba en producción. Cómo se usa: "
        "skill `prueba-de-punta-a-punta`. Qué anda y qué no, hoy: el panel «Salud de la plataforma» de la oficina "
        "(`/escuadron#salud`).",
        "",
        "## Las áreas y su noche",
        "",
        "Cada noche Ramiro (como tester) y Martina (como usuaria) rompen las áreas de su noche en la copia; en la "
        "semana se cubre todo.",
        "",
        "| Área | Noche | Funciones | Críticas | Quién la usa |",
        "|---|---|---|---|---|",
    ]
    for a in mapa["areas"]:
        fs = por_area.get(a["clave"], [])
        o.append(f"| [{a['nombre']}](#{a['clave']}) | {_NOCHE[a['noche']]} | {len(fs)} | "
                 f"{sum(f['critica'] == 'alta' for f in fs)} | {a['quien']} |")
    o += ["", "Dónde se prueba cada cosa:", ""]
    o += [f"- **{k}**: {v}" for k, v in mapa["donde"].items()]
    for a in mapa["areas"]:
        o += ["", f'<a id="{a["clave"]}"></a>', "", f"## {a['nombre']}", "", f"Noche: {_NOCHE[a['noche']]}.", ""]
        for f in por_area.get(a["clave"], []):
            marcas = [f"crítica {f['critica']}", f["tipo"], "usa IA" if f["usa_ia"] else "sin IA",
                      _DONDE[f["donde"]]]
            if f["humo"]:
                marcas.append("prueba de la mañana: " + ", ".join(f"`{h}`" for h in f["humo"]))
            if f.get("ia_rotacion"):
                marcas.append(f"su IA se prueba los {_NOCHE.get(f['ia_rotacion'], f['ia_rotacion'])}")
            o += [f"### {f['pantalla']}", "", f"`{f['clave']}` · " + " · ".join(marcas), ""]
            if f["ruta"]:
                o.append(f"- **Dónde:** `{f['ruta']}`")
            if f["api"]:
                o.append("- **API:** " + " · ".join(f"`{x}`" for x in f["api"]))
            if f.get("trabajos"):
                o.append("- **Trabajo de fondo:** " + " · ".join(f"`{x}`" for x in f["trabajos"]) + " (app/main.py)")
            o.append(f"- **Quién:** {f['quien']}")
            o.append(f"- **Permiso:** {f['permiso']}")
            o.append(f"- **Qué hace:** {f['que_hace']}")
            o.append(f"- **Camino feliz:** {f['camino_feliz']}")
            if f["casos_borde"]:
                o.append("- **Casos borde:**")
                o += [f"  - {x}" for x in f["casos_borde"]]
            o.append("- **Cómo intentar romperla:**")
            o += [f"  - {x}" for x in f["como_romperla"]]
            datos = f["datos"]
            if (datos.get("crea") or "Nada.") != "Nada." or (datos.get("limpieza") or "Nada.") != "Nada.":
                o.append(f"- **Datos:** crea {datos.get('crea') or 'nada'} · se limpia: {datos.get('limpieza') or '—'}")
            o.append("")
    return "\n".join(o).rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--md", action="store_true", help="escribir docs/equipo-nocturno/MAPA_DE_PRUEBAS.md")
    ap.add_argument("--verificar", action="store_true", help="pantallas y rutas que faltan en el mapa")
    a = ap.parse_args()
    mapa = cargar()
    malos = problemas(mapa)
    if a.md:
        MARKDOWN.write_text(a_markdown(mapa), encoding="utf-8", newline="\n")
        print(f"Escrito {MARKDOWN.relative_to(RAIZ)} ({len(mapa['funciones'])} funciones)")
    if a.verificar:
        sys.path.insert(0, str(BACKEND))
        from app.main import app  # noqa: PLC0415
        malos += pantallas_sin_entrada(mapa, pantallas_del_front())
        malos += rutas_sin_entrada(mapa, rutas_de_la_app(app))
        malos += trabajos_sin_entrada(mapa, trabajos_de_fondo())
    for m in malos:
        print("-", m)
    if not (a.md or a.verificar):
        ap.print_help()
    return 1 if malos else 0


if __name__ == "__main__":
    sys.exit(main())
