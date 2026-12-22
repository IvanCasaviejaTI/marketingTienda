#!/usr/bin/env python3
"""La prueba de la mañana: Core Tienda en producción, con la IA de verdad, como una persona (skill
prueba-de-punta-a-punta). Entra con la cuenta de pruebas del Escuadrón, recorre los caminos críticos del mapa de pruebas,
limpia lo que crea y anota qué anda y qué no en el panel «Salud de la plataforma» de la oficina.

    # Cada mañana (la rutina), una fase por comando (cada una entra en 8 minutos; el Bash de la rutina corta a los 10):
    python humo.py --fase preparar   --salida $S/humo
    python humo.py --fase pantallas  --salida $S/humo
    python humo.py --fase rrss       --salida $S/humo
    python humo.py --fase precios    --salida $S/humo
    python humo.py --fase materiales --salida $S/humo
    python humo.py --fase cierre     --salida $S/humo --publicar

    python humo.py --preparar                       # que llegue a la web y a la API y que arranque Chromium
    python humo.py --solo rrss-planilla --salida …  # repetir un paso (va aparte: repaso.json, y se publica como «manual»)
    python humo.py --en-seco --publicar             # contra la plataforma local (http://localhost:3000), sin cuenta real
    python humo.py --sin-navegador                  # si la nube no llega a la web: solo por la API

Las variables: ESCUADRON_PRUEBAS_EMAIL y ESCUADRON_PRUEBAS_CLAVE (la cuenta de pruebas; nunca se imprimen),
PRODUCCION_WEB (por defecto https://core-tienda.vercel.app) y VIP_API (la API; por defecto la de producción). Si están
VIP_EMAIL y VIP_CLAVE (la cuenta de agente), además mira el estado de las campañas y avisa en la oficina.
«En seco» usa la cuenta de pruebas de la copia (escuadron-pruebas@example.com, con CLAVE_ESCUADRON_PRUEBAS) y nunca
corre contra producción.

Deja en --salida: informe.json (todo, para la rutina; se guarda después de cada paso, así un corte no pierde nada),
informe.md (para leer: 30 líneas como mucho) y capturas/ (solo de lo que falló; de producción: nunca al cuaderno ni al
repo). Si una fase pasa los 9 minutos, guarda lo que tiene, marca el paso en curso como «no anda: se cortó» y sale con
código 3: lo que haya creado queda anotado en informe.json y lo borra la fase de cierre.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import os
import sys
import threading
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import pasos as P  # noqa: E402
import registro as R  # noqa: E402
from plataforma import CuentaNoAutomatica, EntradaFallida, Plataforma, SinCuenta, tapar  # noqa: E402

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
# Entrar de nuevo en cada fase (por la API; por la pantalla, cuando un paso abre el navegador): lo que se le suma a
# los topes de los pasos de la fase.
CONECTAR_S = 60
# El guardián: pasado esto, la fase guarda lo que tiene y sale (el Bash de la rutina corta a los 10 minutos).
GUARDIAN_S = 540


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


def juntar(anteriores: list[dict], nuevos: list[dict]) -> list[dict]:
    """Lo de las fases anteriores de la corrida con lo de esta: lo de esta fase pisa lo anterior. Pura."""
    por = {r["clave"]: r for r in anteriores}
    for r in combinar(nuevos):
        por[r["clave"]] = r
    return list(por.values())


def lo_que_se_corto(en_curso: dict | None, con_resultado: set[str], cuando: str) -> list[dict]:
    """Si una fase se cortó en el medio de un paso: sus claves sin resultado quedan «no anda» (algo se quedó
    esperando más de lo que el paso podía tardar). Pura."""
    if not en_curso:
        return []
    motivo = (f"la prueba se cortó {cuando} mientras corría «{en_curso.get('titulo') or en_curso.get('paso')}»: algo "
              "se quedó esperando más que el tope del paso")
    return [P.res(c, "no_anda", error=motivo) for c in en_curso.get("claves") or [] if c not in con_resultado]


def pasos_de_las_claves(claves: list[str], mapa: dict) -> list[str]:
    """Los pasos de la mañana que cubren esas claves del mapa (las que no cubre ninguno se ignoran). Pura."""
    por = {f["clave"]: f for f in mapa["funciones"]}
    pasos: list[str] = []
    for c in claves:
        for h in (por.get(c.strip()) or {}).get("humo") or []:
            if h not in pasos and h in R.POR_ID and h != "publicar":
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
    elif datos.get("no_se_publico"):
        lineas.append(f"⚠️ No se publicó: {datos['no_se_publico']}")
    if datos.get("limpieza"):
        lineas.append(f"Limpieza de restos: {', '.join(datos['limpieza'][:5])}")
    restos = [f"{x['tipo']} {x.get('id') or x['nombre']}" for x in datos.get("por_limpiar") or []]
    if restos:
        lineas.append(f"⚠️ Quedaron restos sin borrar: {', '.join(restos[:5])}"
                      + ("" if datos.get("terminada") else " (los borra la fase de cierre)"))
    return "\n".join(lineas[:30]) + "\n"


class Corrida:
    """Lo que se va juntando en la fase, y que se guarda en el archivo después de cada paso (y si corta el
    guardián). Un solo escritor a la vez."""

    def __init__(self, archivo: Path, base: dict, anteriores: list[dict]):
        self.archivo = archivo
        self.base = base
        self.anteriores = anteriores
        self.nuevos: list[dict] = []
        self.en_curso: dict | None = None
        self.ctx: P.Contexto | None = None
        self.cerrojo = threading.Lock()

    def datos(self) -> dict:
        d = dict(self.base)
        parciales = list((self.ctx.estado.get("parciales") or []) if self.ctx is not None else [])
        d["resultados"] = juntar(self.anteriores, self.nuevos + parciales)
        if self.ctx is not None:
            d["por_limpiar"] = list(self.ctx.por_limpiar)
            d["compartido"] = dict(self.ctx.compartido)
            d["commit"] = self.ctx.estado.get("commit") or d.get("commit")
            d["limpieza"] = list(dict.fromkeys((d.get("limpieza") or []) + (self.ctx.estado.get("limpieza") or [])))
        d["en_curso"] = self.en_curso
        return d

    def guardar(self, datos: dict | None = None) -> dict:
        with self.cerrojo:
            datos = datos or self.datos()
            self.archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
            (self.archivo.parent / self.archivo.name.replace(".json", ".md")).write_text(informe_md(datos),
                                                                                         encoding="utf-8")
            return datos


def guardian(corrida: Corrida, segundos: float) -> threading.Timer:
    """Si la fase pasa los `segundos`, guarda lo que tiene (el paso en curso, «no anda: se cortó») y sale con 3."""
    def cortar():
        try:
            datos = corrida.datos()
            # Lo que ya probó esta fase (lo de fases anteriores no cuenta: el paso en curso lo iba a volver a probar).
            parciales = (corrida.ctx.estado.get("parciales") or []) if corrida.ctx is not None else []
            ya = {r["clave"] for r in list(corrida.nuevos) + list(parciales)}
            datos["resultados"] = juntar(datos["resultados"], lo_que_se_corto(
                corrida.en_curso, ya, f"a los {segundos / 60:.0f} minutos de la fase"))
            datos["corte"] = f"la fase pasó los {segundos / 60:.0f} minutos y se cortó"
            datos["en_curso"] = None
            corrida.guardar(datos)
            print(f"⛔ La fase pasó los {segundos / 60:.0f} minutos: se guardó lo que había y se corta.", flush=True)
        finally:
            os._exit(3)

    t = threading.Timer(segundos, cortar)
    t.daemon = True
    t.start()
    return t


def conectar(ctx: P.Contexto) -> list[dict]:
    """En las fases después de «preparar»: ver que el servidor conteste, entrar de nuevo por la API (una vez; si falla,
    no se insiste) y controlar los permisos. Lo de la pantalla entra cuando un paso abre el navegador. Si el servidor
    no contesta, eso es lo que no anda (general.salud), no lo de cada paso."""
    h = ctx.plataforma.health()
    if not h.ok:
        motivo = f"el servidor no contesta ({h.que_paso()[:160]})"
        ctx.estado["caido"] = motivo
        return [P.res("general.salud", "no_anda", h.ms, error=f"/health en la fase: {motivo}")]
    try:
        yo = ctx.plataforma.entrar()
    except (SinCuenta, CuentaNoAutomatica, EntradaFallida) as e:
        raise P.Cortar(tapar(str(e), ctx.plataforma.secretos())) from e
    de_mas = R.permisos_de_mas(yo.get("permissions") or [], bool(yo.get("is_superuser")))
    if de_mas:
        raise P.Cortar("La cuenta de pruebas tiene permisos que no puede tener (" + ", ".join(de_mas[:8]) +
                       "): la prueba no corre.")
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--web")
    ap.add_argument("--api")
    ap.add_argument("--salida", default=os.environ.get("HUMO_SALIDA") or "humo")
    ap.add_argument("--solo", default="", help="pasos separados por coma (cualquier día; va aparte, en repaso.json)")
    ap.add_argument("--fase", choices=R.FASES)
    ap.add_argument("--entorno", choices=("produccion", "copia"))
    ap.add_argument("--en-seco", action="store_true", help="contra la plataforma local, con la cuenta de la copia")
    ap.add_argument("--sin-navegador", action="store_true")
    ap.add_argument("--publicar", action="store_true", help="anotar los resultados en el panel de la oficina")
    ap.add_argument("--preparar", action="store_true", help="solo comprobar que llega y que arranca el navegador")
    ap.add_argument("--dia", choices=R.DIAS[:5], help="hacer de cuenta que es ese día (para la IA del día)")
    ap.add_argument("--repetir", help="un archivo con claves del mapa (una por renglón, como cuaderno/salud/manana.txt): "
                                      "corre los pasos que las cubren")
    ap.add_argument("--guardian", type=int, default=GUARDIAN_S, help="segundos que puede durar la fase (9 minutos)")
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

    pl = Plataforma(api, email, clave)
    agente = None
    # La cuenta de agente (la de todas las rutinas) entra solo donde hace falta: el cierre (las campañas y el aviso en
    # la oficina) o una corrida suelta. No en cada fase.
    if os.environ.get("VIP_EMAIL") and os.environ.get("VIP_CLAVE") and not en_seco and a.fase in (None, "cierre"):
        agente = Plataforma(api, os.environ["VIP_EMAIL"], os.environ["VIP_CLAVE"])

    if a.preparar:
        return preparar(pl, web, a.sin_navegador, salida, mapa, hoy, en_seco, entorno)

    solo = tuple(s.strip() for s in a.solo.split(",") if s.strip())
    if a.repetir:
        solo = tuple(dict.fromkeys(solo + tuple(pasos_de_las_claves(
            Path(a.repetir).read_text(encoding="utf-8").split(), mapa))))
        if not solo:
            print("Ninguna de esas claves la cubre un paso de la mañana: nada que repetir.")
            return 0
    # Repetir un paso es una corrida aparte («manual»): no se mezcla con la de la mañana ni pisa su informe.
    repaso = bool(solo)
    archivo = salida / ("repaso.json" if repaso else "informe.json")
    previo: dict = {}
    if archivo.exists():
        try:
            previo = json.loads(archivo.read_text(encoding="utf-8"))
        except ValueError:
            previo = {}
    misma = previo.get("fecha") == hoy.isoformat() and previo.get("entorno") == entorno and not previo.get("terminada")
    misma = misma and not repaso and a.fase not in (None, "preparar")
    origen = "manual" if repaso else "humo"
    corrida_id = previo["corrida"] if misma else f"{origen}-{entorno}-{ahora:%Y-%m-%dT%H%MZ}"

    if repaso:
        orden = con_dependencias(R.pasos_del_dia(hoy, None, solo))
    else:
        orden = R.pasos_del_dia(hoy, a.fase)
        if a.fase in (None, "preparar"):
            orden = con_dependencias(orden)
    orden = [p for p in orden if p.id != "publicar"]
    terminada = repaso or a.fase in (None, "cierre")

    ctx = P.Contexto(plataforma=pl, web=web, entorno=entorno, en_seco=en_seco, salida=salida, mapa=mapa, hoy=hoy,
                     agente=agente, sin_navegador=a.sin_navegador, sello=ahora.strftime("%m%d%H%M"),
                     compartido=dict(previo.get("compartido") or {}) if misma else {},
                     # Lo que quedó para limpiar se hereda siempre (aunque sea de otra corrida): el cierre lo borra.
                     por_limpiar=list(previo.get("por_limpiar") or []) if previo.get("entorno") == entorno else [])
    anteriores = list(previo.get("resultados") or []) if misma else []
    # Si la fase anterior se cortó en el medio de un paso sin llegar a guardarlo, se dice acá.
    if misma and previo.get("en_curso"):
        anteriores = juntar(anteriores, lo_que_se_corto(previo["en_curso"], {r["clave"] for r in anteriores},
                                                        "(la cortó la rutina)"))
    base = {
        "corrida": corrida_id, "origen": origen, "fecha": hoy.isoformat(), "entorno": entorno,
        "empezo_at": previo["empezo_at"] if misma else ahora.isoformat(), "commit": previo.get("commit") if misma else None,
        "corte": previo.get("corte") if misma else None, "tiempos_ms": dict(previo.get("tiempos_ms") or {}) if misma else {},
        "limpieza": list(previo.get("limpieza") or []) if misma else [], "terminada": False, "fase": a.fase,
    }
    corrida = Corrida(archivo, base, anteriores)
    corrida.ctx = ctx
    ctx.al_cambiar = corrida.guardar
    # Una fase o un repaso: 9 minutos. Todo junto en un solo proceso (en seco, en una PC): lo que sumen los pasos.
    reloj = guardian(corrida, a.guardian if (a.fase or repaso) else max(a.guardian, sum(p.tope_s for p in orden) + 120))
    corte = None
    try:
        if agente is not None:
            try:
                agente.entrar()
            except Exception as e:  # noqa: BLE001
                print("La cuenta de agente no entró:", tapar(str(e), agente.secretos())[:160])
                ctx.agente = agente = None
        if a.fase not in (None, "preparar") and not repaso:
            pl.limite = time.monotonic() + CONECTAR_S
            try:
                corrida.nuevos += conectar(ctx)
            except P.Cortar as e:
                corte = str(e)
            finally:
                pl.limite = None
        for paso in orden:
            t0 = time.monotonic()
            claves = R.claves_que_cubre(paso, mapa)
            if corte:
                corrida.nuevos += P.todas(claves, "no_se_pudo", f"no se pudo: {corte}")
                continue
            if ctx.estado.get("caido") and paso.id != "servidor":
                corrida.nuevos += P.todas(claves, "no_se_pudo", f"el servidor está caído ({ctx.estado['caido']})")
                continue
            print(f"→ {paso.titulo}", flush=True)
            corrida.en_curso = {"paso": paso.id, "titulo": paso.titulo, "claves": claves}
            corrida.guardar()
            for x in (pl, agente):
                if x is not None:
                    x.limite = t0 + paso.tope_s
            try:
                corrida.nuevos += P.PASOS[paso.id](ctx)
            except P.Cortar as e:
                corte = str(e)
                corrida.nuevos += ctx.estado.pop("resultados_de_corte", [])
                ya = {r["clave"] for r in corrida.nuevos}
                corrida.nuevos += P.todas([c for c in claves if c not in ya], "no_se_pudo", f"no se pudo: {corte}")
            except Exception as e:  # noqa: BLE001  (una falla del script no se esconde, pero tampoco es «no anda»)
                corrida.nuevos += P.todas(claves, "no_se_pudo",
                                          f"falló la prueba misma ({type(e).__name__}: {tapar(str(e), pl.secretos())[:200]}); "
                                          "revisar si es la plataforma o el script")
            finally:
                for x in (pl, agente):
                    if x is not None:
                        x.limite = None
            corrida.base["tiempos_ms"][paso.id] = round((time.monotonic() - t0) * 1000)
            corrida.en_curso = None
            ctx.estado["parciales"] = []
            corrida.guardar()
    finally:
        if ctx.navegador is not None:
            ctx.navegador.cerrar()

    corrida.base["corte"] = corte or corrida.base.get("corte")
    corrida.base["terminada"] = terminada
    datos = corrida.datos()
    if a.publicar and not terminada:
        # Se publica una sola vez por corrida, al cierre: si no, una falla contaría dos veces seguidas.
        print("No se publica en esta fase: se publica todo junto con --fase cierre --publicar.")
    elif a.publicar:
        pl.limite = time.monotonic() + R.paso("publicar").tope_s
        publicado, problema = publicar(pl, agente, datos, salida)
        pl.limite = None
        if publicado is None:
            datos["no_se_publico"] = problema
        else:
            datos["publicado"] = publicado
            datos["resultados"] = juntar(datos["resultados"], publicado.pop("propios", []))
            if agente is not None and entorno == "produccion" and not repaso:
                avisar_oficina(agente, datos)
    reloj.cancel()
    corrida.guardar(datos)
    print(informe_md(datos))
    return 0


def publicar(pl: Plataforma, agente: Plataforma | None, datos: dict, salida: Path) -> tuple[dict | None, str | None]:
    """Anota todo en el panel con la cuenta de pruebas (la única que anota lo de producción), mira que el panel lo
    muestre y anota eso mismo («escuadron.salud»). Devuelve (qué cambió, el problema si no se pudo)."""
    quien = pl if (pl.yo and ("escuadron.probar" in (pl.yo.get("permissions") or []) or pl.yo.get("is_superuser"))) else None
    if quien is None and datos["entorno"] == "copia":
        quien = agente
    if quien is None or quien.pase is None:
        return None, "la cuenta de pruebas no entró o no tiene escuadron.probar"
    cuerpos = [para_publicar(r, salida) for r in datos["resultados"] if r["clave"] != "escuadron.salud"]
    tandas = en_tandas(cuerpos)
    corrida = {"id": datos["corrida"], "origen": datos.get("origen") or "humo", "entorno": datos["entorno"],
               "empezo_at": datos["empezo_at"], "commit": (datos.get("commit") or "")[:64] or None, "quien": "ramiro",
               "notas": ("Se cortó: " + datos["corte"])[:2000] if datos.get("corte") else None}
    junto = {"nuevas_fallas": [], "siguen": [], "volvieron": [], "costo_ia_usd": None, "evidencias": 0, "sin_storage": False}
    t0 = time.monotonic()
    for n, tanda in enumerate(tandas):
        if n == len(tandas) - 1 and datos.get("terminada"):
            corrida["termino_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        r = quien.post("/escuadron/salud/resultados", json_={"corrida": corrida, "resultados": tanda}, timeout=120)
        if not r.ok:
            return None, tapar(r.que_paso(), quien.secretos())[:300]
        _sumar(junto, r.datos or {})
    # «escuadron.salud»: que el panel muestre esta corrida con lo que se publicó.
    panel = quien.get("/escuadron/salud", timeout=60)
    clave_corrida = f"{corrida['origen']}-{datos['entorno']}"
    vista = ((panel.datos or {}).get("corridas") or {}).get(clave_corrida) if panel.ok else None
    if not panel.ok:
        problema = f"GET /escuadron/salud: {panel.que_paso()[:200]}"
    elif not vista or vista.get("id") != corrida["id"]:
        problema = f"el panel no muestra la corrida que se acaba de publicar ({clave_corrida})"
    elif (vista.get("andan") or 0) + (vista.get("no_andan") or 0) + (vista.get("no_se_pudo") or 0) < len(cuerpos):
        problema = "el panel cuenta menos funciones que las que se publicaron"
    else:
        problema = None
    propio = P.res("escuadron.salud", "no_anda" if problema else "anda", round((time.monotonic() - t0) * 1000),
                   error=problema, url="/escuadron#salud",
                   detalle=f"{len(cuerpos)} funciones en {len(tandas)} pedido(s)")
    if datos.get("terminada"):
        corrida["termino_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    r = quien.post("/escuadron/salud/resultados", json_={"corrida": corrida, "resultados": [para_publicar(propio, salida)]},
                   timeout=60)
    if r.ok:
        _sumar(junto, r.datos or {})
    junto["propios"] = [propio]
    return junto, None


def _sumar(junto: dict, d: dict) -> None:
    for k in ("nuevas_fallas", "siguen", "volvieron"):
        junto[k] += d.get(k) or []
    junto["costo_ia_usd"] = d.get("costo_ia_usd", junto["costo_ia_usd"])
    junto["evidencias"] += (d.get("evidencias") or {}).get("guardadas", 0)
    junto["sin_storage"] = junto["sin_storage"] or (d.get("evidencias") or {}).get("sin_storage", False)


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
    print(("✓" if h.ok else "✗") + f" La API contesta /health ({h.status or h.que_paso()})")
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
        de_mas = R.permisos_de_mas(yo.get("permissions") or [], bool(yo.get("is_superuser")))
        faltan = [x for x in R.PERMISOS_DE_LA_CUENTA if x not in (yo.get("permissions") or [])]
        print("✓ La cuenta de pruebas entra" + (f"; le faltan: {', '.join(faltan)}" if faltan else ""))
        if de_mas:
            bien = False
            print(f"✗ La cuenta tiene permisos que no puede tener: {', '.join(de_mas)}")
        ctx = P.Contexto(plataforma=pl, web=web, entorno=entorno, en_seco=en_seco, salida=salida, mapa=mapa, hoy=hoy)
        if "precios.listas" in (yo.get("permissions") or []) and not de_mas:
            print("✓ " + P.crear_lista_fija(ctx))
    except Exception as e:  # noqa: BLE001
        bien = False
        print(f"✗ La cuenta de pruebas no entra: {tapar(str(e), pl.secretos())[:200]}")
    return 0 if bien else 1


if __name__ == "__main__":
    sys.exit(main())
