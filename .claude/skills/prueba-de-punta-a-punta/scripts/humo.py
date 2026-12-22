#!/usr/bin/env python3
"""La prueba de la mañana: Core Tienda en producción, con la IA de verdad, como una persona (skill
prueba-de-punta-a-punta). Entra con la cuenta de pruebas del Escuadrón, recorre los caminos críticos del mapa de pruebas,
limpia lo que crea y anota qué anda y qué no en el panel «Salud de la plataforma» de la oficina.

    # Cada mañana (la rutina), en fases de menos de 8 minutos:
    python humo.py --fase preparar --salida $S/humo
    python humo.py --fase pantallas --salida $S/humo
    python humo.py --fase flujos --salida $S/humo
    python humo.py --fase cierre --salida $S/humo --publicar

    python humo.py --preparar                       # que llegue a la web y a la API y que arranque Chromium
    python humo.py --solo rrss-planilla --salida …  # repetir un paso
    python humo.py --en-seco --publicar             # contra la plataforma local (http://localhost:3000), sin cuenta real
    python humo.py --sin-navegador                  # si la nube no llega a la web: solo por la API

Las variables: ESCUADRON_PRUEBAS_EMAIL y ESCUADRON_PRUEBAS_CLAVE (la cuenta de pruebas; nunca se imprimen),
PRODUCCION_WEB (por defecto https://core-tienda.vercel.app) y VIP_API (la API; por defecto la de producción). Si están
VIP_EMAIL y VIP_CLAVE (la cuenta de agente), además mira el estado de las campañas y avisa en la oficina.
«En seco» usa la cuenta de pruebas de la copia (escuadron-pruebas@example.com, con CLAVE_ESCUADRON_PRUEBAS) y nunca
corre contra producción.

Deja en --salida: informe.json (todo, para la rutina), informe.md (para leer: 30 líneas como mucho por pantalla) y
capturas/ (solo de lo que falló; de producción: nunca al cuaderno ni al repo).
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import os
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import pasos as P  # noqa: E402
import registro as R  # noqa: E402
from plataforma import Plataforma, tapar  # noqa: E402

RAIZ = AQUI.parents[3]
MAPA = RAIZ / "backend" / "app" / "data" / "mapa_de_pruebas.json"
# Uruguay no tiene horario de verano desde 2015 (y así no hace falta tzdata en una PC con Windows).
MONTEVIDEO = dt.timezone(dt.timedelta(hours=-3))
PRODUCCION_API = "https://core-tienda-api.onrender.com/api/v1"
PRODUCCION_WEB = "https://core-tienda.vercel.app"
LOCAL_API = "http://localhost:8000/api/v1"
LOCAL_WEB = "http://localhost:3000"
CUENTA_DE_LA_COPIA = "escuadron-pruebas@example.com"
ORDEN = {"no_anda": 0, "anda": 1, "no_se_pudo": 2}
EVIDENCIA_MAX = 380_000


def combinar(resultados: list[dict]) -> list[dict]:
    """Un resultado por clave: si dos pasos miraron lo mismo, gana el peor que se probó (no anda > anda > no se pudo).
    Los avisos y los detalles se juntan. Pura."""
    por: dict[str, dict] = {}
    for r in resultados:
        ya = por.get(r["clave"])
        if ya is None:
            por[r["clave"]] = dict(r)
            continue
        mejor, otro = (r, ya) if ORDEN[r["estado"]] < ORDEN[ya["estado"]] else (ya, r)
        junto = dict(mejor)
        junto["avisos"] = list(dict.fromkeys((mejor.get("avisos") or []) + (otro.get("avisos") or [])))
        if otro.get("detalle") and otro.get("detalle") != mejor.get("detalle"):
            junto["detalle"] = "; ".join(x for x in (mejor.get("detalle"), otro.get("detalle")) if x)
        junto["captura"] = mejor.get("captura") or otro.get("captura")
        por[r["clave"]] = junto
    return list(por.values())


def pasos_de_las_claves(claves: list[str], mapa: dict) -> list[str]:
    """Los pasos de la mañana que cubren esas claves del mapa (las que no cubre ninguno se ignoran). Pura."""
    por = {f["clave"]: f for f in mapa["funciones"]}
    pasos: list[str] = []
    for c in claves:
        for h in (por.get(c.strip()) or {}).get("humo") or []:
            if h not in pasos and h in R.POR_ID:
                pasos.append(h)
    return pasos


def con_dependencias(elegidos: list[R.Paso]) -> list[R.Paso]:
    """Los pasos elegidos más lo que necesitan (servidor y entrar), en orden. Pura."""
    ids = {p.id for p in elegidos}
    pendientes = list(elegidos)
    while pendientes:
        p = pendientes.pop()
        for d in p.depende:
            if d not in ids:
                ids.add(d)
                pendientes.append(R.paso(d))
    return R.orden_con_dependencias([p for p in R.PASOS if p.id in ids])


def para_publicar(r: dict, salida: Path) -> dict:
    """El resultado como lo recibe POST /escuadron/salud/resultados, con la captura (si falló) en base64."""
    cuerpo = {k: r.get(k) for k in ("clave", "estado", "ms", "error", "detalle", "avisos", "url", "probado_at")}
    cuerpo["avisos"] = (cuerpo["avisos"] or [])[:10]
    if r["estado"] != "anda" and r.get("captura"):
        datos = achicar(Path(r["captura"]))
        if datos:
            cuerpo["evidencia"] = base64.b64encode(datos).decode()
    return {k: v for k, v in cuerpo.items() if v is not None}


def achicar(ruta: Path) -> bytes | None:
    try:
        datos = ruta.read_bytes()
    except OSError:
        return None
    if len(datos) <= EVIDENCIA_MAX:
        return datos
    try:
        from PIL import Image  # noqa: PLC0415

        im = Image.open(io.BytesIO(datos)).convert("RGB")
        for ancho, calidad in ((1366, 50), (1000, 45), (800, 40)):
            im.thumbnail((ancho, ancho * 4))
            out = io.BytesIO()
            im.save(out, format="JPEG", quality=calidad)
            if out.tell() <= EVIDENCIA_MAX:
                return out.getvalue()
    except Exception:  # noqa: BLE001
        return None
    return None


def en_tandas(resultados: list[dict], por_tanda: int = 10) -> list[list[dict]]:
    """Tandas con hasta 10 capturas cada una (y hasta 400 resultados). Pura."""
    tandas, actual, capturas = [], [], 0
    for r in resultados:
        tiene = "evidencia" in r
        if actual and (len(actual) >= 400 or (tiene and capturas >= por_tanda)):
            tandas.append(actual)
            actual, capturas = [], 0
        actual.append(r)
        capturas += tiene
    if actual or not tandas:
        tandas.append(actual)
    return tandas


def informe_md(datos: dict) -> str:
    """Lo que lee la rutina: corto (30 líneas como mucho)."""
    rs = datos["resultados"]
    cuenta = {e: sum(r["estado"] == e for r in rs) for e in ORDEN}
    lineas = [
        f"# Prueba de la mañana · {datos['entorno']} · {datos['empezo_at'][:16]}Z",
        f"🟢 {cuenta['anda']} andan · 🔴 {cuenta['no_anda']} no andan · ⚪ {cuenta['no_se_pudo']} no se pudieron probar"
        f" · versión {datos.get('commit') or '?'}",
    ]
    if datos.get("corte"):
        lineas.append(f"⛔ Se cortó: {datos['corte']}")
    malos = [r for r in rs if r["estado"] == "no_anda"]
    if malos:
        lineas.append("")
        lineas.append("## No anda")
        for r in malos[:15]:
            lineas.append(f"- `{r['clave']}`: {(r.get('error') or '')[:160]}")
    grises = [r for r in rs if r["estado"] == "no_se_pudo"]
    if grises:
        motivos: dict[str, int] = {}
        for r in grises:
            motivos[(r.get("error") or "sin motivo")[:90]] = motivos.get((r.get("error") or "sin motivo")[:90], 0) + 1
        lineas.append("")
        lineas.append("## No se pudo probar")
        for m, n in sorted(motivos.items(), key=lambda x: -x[1])[:6]:
            lineas.append(f"- {n} × {m}")
    pub = datos.get("publicado")
    if pub:
        lineas.append("")
        lineas.append(f"Publicado: nuevas fallas {pub.get('nuevas_fallas')}, siguen {pub.get('siguen')}, "
                      f"volvieron {pub.get('volvieron')}, gasto de IA US$ {pub.get('costo_ia_usd')}")
    if datos.get("limpieza"):
        lineas.append(f"Limpieza de restos: {', '.join(datos['limpieza'][:5])}")
    if datos.get("restos"):
        lineas.append(f"⚠️ Quedaron restos sin borrar: {', '.join(datos['restos'][:5])}")
    return "\n".join(lineas[:30]) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--web")
    ap.add_argument("--api")
    ap.add_argument("--salida", default=os.environ.get("HUMO_SALIDA") or "humo")
    ap.add_argument("--solo", default="", help="pasos separados por coma (cualquier día)")
    ap.add_argument("--fase", choices=R.FASES)
    ap.add_argument("--entorno", choices=("produccion", "copia"))
    ap.add_argument("--en-seco", action="store_true", help="contra la plataforma local, con la cuenta de la copia")
    ap.add_argument("--sin-navegador", action="store_true")
    ap.add_argument("--publicar", action="store_true", help="anotar los resultados en el panel de la oficina")
    ap.add_argument("--preparar", action="store_true", help="solo comprobar que llega y que arranca el navegador")
    ap.add_argument("--dia", choices=R.DIAS[:5], help="hacer de cuenta que es ese día (para la IA del día)")
    ap.add_argument("--repetir", help="un archivo con claves del mapa (una por renglón, como cuaderno/salud/manana.txt): "
                                      "corre los pasos que las cubren")
    a = ap.parse_args()

    en_seco = a.en_seco
    entorno = a.entorno or ("copia" if en_seco else "produccion")
    api = (a.api or (LOCAL_API if en_seco else os.environ.get("VIP_API") or PRODUCCION_API)).rstrip("/")
    web = (a.web or (LOCAL_WEB if en_seco else os.environ.get("PRODUCCION_WEB") or PRODUCCION_WEB)).rstrip("/")
    if en_seco and ("onrender.com" in api or "core-tienda.vercel.app" in web):
        print("«En seco» nunca corre contra producción.")
        return 2
    email = os.environ.get("ESCUADRON_PRUEBAS_EMAIL") or (CUENTA_DE_LA_COPIA if en_seco else "")
    clave = os.environ.get("ESCUADRON_PRUEBAS_CLAVE") or (os.environ.get("CLAVE_ESCUADRON_PRUEBAS", "") if en_seco else "")

    salida = Path(a.salida).resolve()
    salida.mkdir(parents=True, exist_ok=True)
    mapa = json.loads(MAPA.read_text(encoding="utf-8"))
    ahora = dt.datetime.now(dt.timezone.utc)
    hoy = ahora.astimezone(MONTEVIDEO).date()
    if a.dia:
        hoy = hoy + dt.timedelta(days=(R.DIAS.index(a.dia) - hoy.weekday()))

    previo_ruta = salida / "informe.json"
    previo = {}
    if previo_ruta.exists():
        try:
            previo = json.loads(previo_ruta.read_text(encoding="utf-8"))
        except ValueError:
            previo = {}
    misma = previo.get("fecha") == hoy.isoformat() and previo.get("entorno") == entorno and not previo.get("terminada")
    corrida_id = previo["corrida"] if misma else f"humo-{entorno}-{ahora:%Y-%m-%dT%H%MZ}"
    empezo = previo["empezo_at"] if misma else ahora.isoformat()

    pl = Plataforma(api, email, clave)
    agente = None
    if os.environ.get("VIP_EMAIL") and os.environ.get("VIP_CLAVE") and not en_seco:
        agente = Plataforma(api, os.environ["VIP_EMAIL"], os.environ["VIP_CLAVE"])

    if a.preparar:
        return preparar(pl, web, a.sin_navegador, salida, mapa, hoy, en_seco, entorno)

    solo = tuple(s.strip() for s in a.solo.split(",") if s.strip())
    if a.repetir:
        solo = tuple(dict.fromkeys(solo + pasos_de_las_claves(Path(a.repetir).read_text(encoding="utf-8").split(), mapa)))
    elegidos = R.pasos_del_dia(hoy, a.fase, solo)
    elegidos = [p for p in elegidos if p.id != "publicar"]
    orden = con_dependencias(elegidos)
    ctx = P.Contexto(plataforma=pl, web=web, entorno=entorno, en_seco=en_seco, salida=salida, mapa=mapa, hoy=hoy,
                     agente=agente, sin_navegador=a.sin_navegador, sello=ahora.strftime("%m%d%H%M"))
    resultados: list[dict] = []
    tiempos: dict[str, int] = {}
    corte = None
    if agente is not None:
        try:
            agente.entrar()
        except Exception as e:  # noqa: BLE001
            print("La cuenta de agente no entró:", tapar(str(e), agente.secretos())[:160])
            ctx.agente = agente = None
    try:
        for paso in orden:
            t0 = time.monotonic()
            claves = R.claves_que_cubre(paso, mapa)
            if corte:
                resultados += P.todas(claves, "no_se_pudo", f"no se pudo: {corte}")
                continue
            if ctx.estado.get("caido") and paso.id != "servidor":
                resultados += P.todas(claves, "no_se_pudo", f"el servidor está caído ({ctx.estado['caido']})")
                continue
            print(f"→ {paso.titulo}", flush=True)
            try:
                resultados += P.PASOS[paso.id](ctx)
            except P.Cortar as e:
                corte = str(e)
                resultados += ctx.estado.pop("resultados_de_corte", [])
                ya = {r["clave"] for r in resultados}
                resultados += P.todas([c for c in claves if c not in ya], "no_se_pudo", f"no se pudo: {corte}")
            except Exception as e:  # noqa: BLE001  (una falla del script no se esconde, pero tampoco es «no anda»)
                resultados += P.todas(claves, "no_se_pudo",
                                      f"falló la prueba misma ({type(e).__name__}: {tapar(str(e), pl.secretos())[:200]}); "
                                      "revisar si es la plataforma o el script")
            tiempos[paso.id] = round((time.monotonic() - t0) * 1000)
    finally:
        if ctx.navegador is not None:
            ctx.navegador.cerrar()

    # Junta con las fases anteriores de la misma corrida: lo de esta fase pisa lo anterior.
    nuevos = combinar(resultados)
    anteriores = {r["clave"]: r for r in (previo.get("resultados") or [])} if misma else {}
    for r in nuevos:
        anteriores[r["clave"]] = r
    datos = {
        "corrida": corrida_id, "fecha": hoy.isoformat(), "entorno": entorno, "empezo_at": empezo,
        "commit": ctx.estado.get("commit") or previo.get("commit"), "corte": corte or (previo.get("corte") if misma else None),
        "tiempos_ms": {**(previo.get("tiempos_ms") or {} if misma else {}), **tiempos},
        "resultados": list(anteriores.values()), "limpieza": ctx.estado.get("limpieza"),
        "restos": ctx.estado.get("restos"), "terminada": a.fase in (None, "cierre") and not solo,
    }
    if a.publicar and a.fase not in (None, "cierre"):
        # Se publica una sola vez por corrida, al cierre: si no, una falla contaría dos veces seguidas.
        print("No se publica en esta fase: se publica todo junto con --fase cierre --publicar.")
    elif a.publicar:
        datos["publicado"] = publicar(pl, agente, datos, salida)
        if agente is not None and datos["publicado"] and entorno == "produccion":
            avisar_oficina(agente, datos)
    previo_ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    md = informe_md(datos)
    (salida / "informe.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


def publicar(pl: Plataforma, agente: Plataforma | None, datos: dict, salida: Path) -> dict | None:
    """Anota todo en el panel (la cuenta de pruebas, o la de agente si es la que tiene permiso). Devuelve qué cambió."""
    quien = pl if (pl.yo and ("escuadron.probar" in (pl.yo.get("permissions") or []) or pl.yo.get("is_superuser"))) else agente
    if quien is None or quien.pase is None:
        print("No se publicó: ninguna cuenta con escuadron.probar o escuadron.contar entró.")
        return None
    cuerpos = [para_publicar(r, salida) for r in datos["resultados"]]
    tandas = en_tandas(cuerpos)
    corrida = {"id": datos["corrida"], "origen": "humo", "entorno": datos["entorno"], "empezo_at": datos["empezo_at"],
               "commit": (datos.get("commit") or "")[:64] or None, "quien": "ramiro",
               "notas": ("Se cortó: " + datos["corte"])[:2000] if datos.get("corte") else None}
    junto = {"nuevas_fallas": [], "siguen": [], "volvieron": [], "costo_ia_usd": None, "evidencias": 0, "sin_storage": False}
    for n, tanda in enumerate(tandas):
        if n == len(tandas) - 1 and datos.get("terminada"):
            corrida["termino_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        r = quien.post("/escuadron/salud/resultados", json_={"corrida": corrida, "resultados": tanda}, timeout=120)
        if not r.ok:
            print(f"No se pudo publicar ({r.status}): {tapar(r.detalle(), quien.secretos())[:300]}")
            return None
        d = r.datos or {}
        for k in ("nuevas_fallas", "siguen", "volvieron"):
            junto[k] += d.get(k) or []
        junto["costo_ia_usd"] = d.get("costo_ia_usd", junto["costo_ia_usd"])
        junto["evidencias"] += (d.get("evidencias") or {}).get("guardadas", 0)
        junto["sin_storage"] = junto["sin_storage"] or (d.get("evidencias") or {}).get("sin_storage", False)
    return junto


def avisar_oficina(agente: Plataforma, datos: dict) -> None:
    rs = datos["resultados"]
    andan = sum(r["estado"] == "anda" for r in rs)
    no = sum(r["estado"] == "no_anda" for r in rs)
    cuerpo = {"estado": "descansando", "que_hace": "Terminó la prueba de la mañana", "minutos": 30,
              "entrega": f"Prueba de la mañana: {andan} andan, {no} no", "enlace": "/escuadron#salud"}
    if no:
        cuerpo["alerta"] = f"{no} cosas no andan en producción"
    agente.pedir("PUT", "/escuadron/estado/ramiro", json_=cuerpo)


def preparar(pl: Plataforma, web: str, sin_navegador: bool, salida: Path, mapa: dict, hoy, en_seco: bool,
             entorno: str) -> int:
    """Antes del primer día: ¿llega a la web, a la API y arranca Chromium? Y la lista fija de la cuenta."""
    import urllib.request  # noqa: PLC0415

    bien = True
    try:
        with urllib.request.urlopen(urllib.request.Request(web + "/login", headers={"User-Agent": "escuadron"}), timeout=30) as r:
            print(f"✓ La web contesta ({r.status}) en {web}")
    except Exception as e:  # noqa: BLE001
        bien = False
        print(f"✗ No llego a la web ({web}): {type(e).__name__}. ¿Está en la lista de dominios de la rutina?")
    h = pl.health()
    print(("✓" if h.ok else "✗") + f" La API contesta /health ({h.status})")
    bien = bien and h.ok
    if not sin_navegador:
        try:
            from playwright.sync_api import sync_playwright  # noqa: PLC0415

            with sync_playwright() as p:
                p.chromium.launch().close()
            print("✓ Chromium arranca")
        except Exception as e:  # noqa: BLE001
            bien = False
            print(f"✗ Chromium no arranca: {type(e).__name__}: {str(e)[:160]} (instalalo o usá --sin-navegador)")
    try:
        yo = pl.entrar()
        malos = R.permisos_peligrosos(yo.get("permissions") or [], bool(yo.get("is_superuser")))
        faltan = [x for x in R.PERMISOS_DE_LA_CUENTA if x not in (yo.get("permissions") or [])]
        print("✓ La cuenta de pruebas entra" + (f"; le faltan: {', '.join(faltan)}" if faltan else ""))
        if malos:
            bien = False
            print(f"✗ La cuenta tiene permisos que no puede tener: {', '.join(malos)}")
        ctx = P.Contexto(plataforma=pl, web=web, entorno=entorno, en_seco=en_seco, salida=salida, mapa=mapa, hoy=hoy)
        if "precios.listas" in (yo.get("permissions") or []):
            print("✓ " + P.crear_lista_fija(ctx))
    except Exception as e:  # noqa: BLE001
        bien = False
        print(f"✗ La cuenta de pruebas no entra: {tapar(str(e), pl.secretos())[:200]}")
    return 0 if bien else 1


if __name__ == "__main__":
    sys.exit(main())
