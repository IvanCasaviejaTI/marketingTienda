"""Cómo se hace cada paso de la prueba de la mañana: con el navegador (Playwright), como una persona, y con la API para
comprobar lo que no se ve y para limpiar.

Cada paso recibe el Contexto y devuelve una lista de resultados ({clave, estado, ms, error, detalle, avisos, url,
captura}). Un paso que no puede correr (sin permiso, sin navegador, sin IA en este servidor, porque falló otro) lo
dice con «no_se_pudo» y su motivo: nunca cuenta como que anda.

Reglas de producción (skill prueba-de-punta-a-punta): solo la cuenta de pruebas; lo que se crea lleva «ESCUADRÓN
PRUEBA» y se borra; nada de «Salió bien», confirmar alias, avisos ni mails a personas; lo justo de IA.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
import re
import sys
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "recorrido-humano" / "scripts"))

import registro as R  # noqa: E402
from plataforma import CuentaNoAutomatica, EntradaFallida, Plataforma, SinCuenta, tapar  # noqa: E402

PLACAS = RAIZ / "backend" / "evals" / "ejemplos" / "ramiro_rrss"
# La pantalla rota de Next o un error que se le ve a la persona.
ROTA = re.compile(r"Algo salió mal|Something went wrong|Application error|Unhandled Runtime Error|Error: ", re.I)
SIN_ACCESO = re.compile(r"no ten[eé]s (acceso|permiso)|sin permiso|no est[aá]s autorizad|tu cuenta no entra|"
                        r"no (es|son) de (redexpres|tienda)|no tenés un local|es la de los locales", re.I)
CRITICAS_EN_EL_CELULAR = ("/redes-sociales/validacion", "/materiales/cenefas", "/materiales/convertidor", "/precios",
                          "/calendario", "/entregas", "/redexpres/mi-pedido")


class Cortar(Exception):
    """Algo que deja sin sentido seguir (no se pudo entrar, la cuenta es peligrosa)."""


@dataclass
class Contexto:
    plataforma: Plataforma
    web: str
    entorno: str
    en_seco: bool
    salida: Path
    mapa: dict
    hoy: dt.date
    agente: Plataforma | None = None
    sin_navegador: bool = False
    estado: dict = field(default_factory=dict)
    navegador: "Navegador | None" = None
    sello: str = ""

    def nav(self) -> "Navegador | None":
        if self.sin_navegador:
            return None
        if self.navegador is None:
            self.navegador = Navegador(self.web, self.salida, self.plataforma)
        return self.navegador

    @property
    def yo(self) -> dict:
        return self.plataforma.yo or {}

    def tiene(self, *permisos: str) -> list[str]:
        """Los permisos que le faltan a la cuenta (vacío si los tiene todos)."""
        if self.yo.get("is_superuser"):
            return []
        propios = set(self.yo.get("permissions") or [])
        return [p for p in permisos if p not in propios]


def res(clave: str, estado: str, ms: int | None = None, error: str | None = None, detalle: str | None = None,
        avisos: list[str] | None = None, url: str | None = None, captura: str | None = None) -> dict:
    return {"clave": clave, "estado": estado, "ms": ms, "error": error, "detalle": detalle, "avisos": avisos or [],
            "url": url, "captura": captura, "probado_at": dt.datetime.now(dt.timezone.utc).isoformat()}


def todas(claves, estado: str, motivo: str, **kw) -> list[dict]:
    return [res(c, estado, error=motivo, **kw) for c in claves]


def _ms(t0: float) -> int:
    return round((time.monotonic() - t0) * 1000)


def _lento(ms: int | None, umbral: int | None) -> list[str]:
    if ms is not None and umbral and ms > umbral:
        return [f"lento: {ms / 1000:.1f} s (el tope es {umbral / 1000:.0f} s)"]
    return []


def sin_ia_aca(ctx: Contexto, r) -> bool:
    """En seco (la copia o una PC) la IA puede no estar: un 503 o un 502 de la IA no es una falla de la plataforma."""
    return ctx.en_seco and r.status in (502, 503)


def _umbral(ctx: Contexto, clave: str) -> int | None:
    for f in ctx.mapa["funciones"]:
        if f["clave"] == clave:
            return f.get("umbral_ms")
    return None


# --------------------------------------------------------------------------- el navegador

class Navegador:
    """Playwright, con la sesión de la cuenta de pruebas. Una pestaña por mundo; capturas JPEG en salida/capturas."""

    def __init__(self, web: str, salida: Path, plataforma: Plataforma):
        from playwright.sync_api import sync_playwright  # noqa: PLC0415

        self.web = web.rstrip("/")
        self.salida = salida
        self.plataforma = plataforma
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(channel=os.environ.get("NAVEGADOR_CANAL") or None)
        self.estado_sesion = None
        self.ms_entrar: int | None = None
        (salida / "capturas").mkdir(parents=True, exist_ok=True)

    def cerrar(self):
        try:
            self.browser.close()
        finally:
            self._pw.stop()

    def contexto(self, mundo: str | None = "tienda_inglesa", celular: bool = False, sesion: bool = True):
        opciones = {"locale": "es-UY", "timezone_id": "America/Montevideo", "accept_downloads": True}
        if celular:
            iphone = dict(self._pw.devices["iPhone 13"])
            iphone.pop("default_browser_type", None)
            opciones.update(iphone)
        else:
            opciones["viewport"] = {"width": 1366, "height": 768}
        if sesion and self.estado_sesion:
            opciones["storage_state"] = self.estado_sesion
        ctx = self.browser.new_context(**opciones)
        if mundo:
            valor = json.dumps({"state": {"elegido": mundo}, "version": 0})
            ctx.add_init_script(f"try {{ localStorage.setItem('core-tienda-mundo', {json.dumps(valor)}) }} catch (e) {{}}")
        return ctx

    def entrar(self, email: str, clave: str) -> int:
        """Entra por el formulario (como una persona) y guarda la sesión. Devuelve cuánto tardó."""
        ctx = self.contexto(mundo=None, sesion=False)
        p = ctx.new_page()
        t0 = time.monotonic()
        p.goto(self.web + "/login", wait_until="domcontentloaded", timeout=60000)
        p.locator("input[name=email]").fill(email)
        p.locator("input[name=password]").fill(clave)
        p.locator("form button[type=submit]").first.click()
        p.wait_for_url(lambda u: "/login" not in u, timeout=60000)
        self.ms_entrar = _ms(t0)
        if "/mundos" in p.url:
            try:
                p.get_by_text("Tienda Inglesa", exact=False).first.click(timeout=10000)
                p.wait_for_url(lambda u: "/mundos" not in u, timeout=20000)
            except Exception:  # noqa: BLE001
                pass
        self.estado_sesion = ctx.storage_state()
        ctx.close()
        return self.ms_entrar

    def mirar(self, p) -> dict:
        """Lo que se puede juntar de una pestaña: consola, excepciones y respuestas con error de nuestra API."""
        registro = {"consola": [], "excepciones": [], "red": []}
        api = self.plataforma.api
        p.on("console", lambda m: registro["consola"].append(m.text[:200]) if m.type == "error" else None)
        p.on("pageerror", lambda e: registro["excepciones"].append(str(e)[:200]))
        p.on("response", lambda r: registro["red"].append((r.status, r.request.method, r.url.replace(api, "")[:120]))
             if r.status >= 400 and r.url.startswith(api) else None)
        return registro

    def calma(self, p, ms: int = 15000) -> bool:
        """Espera a que la pantalla se quede quieta; False si a los `ms` sigue girando."""
        try:
            p.wait_for_load_state("networkidle", timeout=ms)
        except Exception:  # noqa: BLE001
            pass
        try:
            p.wait_for_function(
                "() => ![...document.querySelectorAll('.animate-spin')].some(e => e.offsetParent !== null)", timeout=ms)
        except Exception:  # noqa: BLE001
            return False
        p.wait_for_timeout(300)
        return True

    def captura(self, p, nombre: str) -> str | None:
        ruta = self.salida / "capturas" / (re.sub(r"[^a-z0-9.-]+", "-", nombre.lower()) + ".jpg")
        try:
            p.screenshot(path=str(ruta), type="jpeg", quality=55, scale="css", animations="disabled")
            return str(ruta)
        except Exception:  # noqa: BLE001
            return None


def _texto(p) -> str:
    try:
        return p.evaluate("() => (document.querySelector('main') || document.body).innerText || ''")
    except Exception:  # noqa: BLE001
        return ""


# --------------------------------------------------------------------------- servidor y entrar

def paso_servidor(ctx: Contexto) -> list[dict]:
    t0 = time.monotonic()
    try:
        r = ctx.plataforma.health()
    except Exception as e:  # noqa: BLE001
        ctx.estado["caido"] = f"El servidor no contesta: {type(e).__name__}"
        return [res("general.salud", "no_anda", _ms(t0), error=ctx.estado["caido"])]
    d = r.datos if isinstance(r.datos, dict) else {}
    ctx.estado["commit"] = d.get("commit")
    if r.status == 200 and d.get("status") == "ok":
        return [res("general.salud", "anda", r.ms, detalle=f"commit {d.get('commit')}, migraciones {d.get('migraciones')}",
                    avisos=_lento(r.ms, 3000))]
    ctx.estado["caido"] = f"/health contestó {r.status}"
    return [res("general.salud", "no_anda", r.ms, error=f"/health contestó {r.status}: {tapar(r.detalle())[:300]}")]


def paso_entrar(ctx: Contexto) -> list[dict]:
    out = []
    t0 = time.monotonic()
    try:
        yo = ctx.plataforma.entrar()
    except SinCuenta as e:
        raise Cortar(str(e)) from e
    except CuentaNoAutomatica as e:
        raise Cortar(str(e)) from e
    except EntradaFallida as e:
        out.append(res("entrada.entrar", "no_anda", _ms(t0), error=tapar(str(e), ctx.plataforma.secretos())))
        ctx.estado["resultados_de_corte"] = out
        raise Cortar("No se pudo entrar con la cuenta de pruebas (no se reintenta, para no bloquearla).") from e
    ms_api = _ms(t0)
    malos = R.permisos_peligrosos(yo.get("permissions") or [], bool(yo.get("is_superuser")))
    if malos and not ctx.en_seco:
        raise Cortar("La cuenta de pruebas tiene permisos que no puede tener (" + ", ".join(malos[:8]) +
                     "): la prueba no corre. Sacáselos en Administración.")
    avisos = []
    # Los avisos por mail de la cuenta de pruebas, apagados (no hay nadie del otro lado).
    if yo.get("avisos_por_mail", True):
        r = ctx.plataforma.pedir("PATCH", "/auth/me/preferencias", json_={"avisosPorMail": False})
        out.append(res("entrada.avisos-por-mail", "anda" if r.ok else "no_anda", r.ms,
                       error=None if r.ok else f"{r.status}: {r.detalle()[:200]}"))
    else:
        out.append(res("entrada.avisos-por-mail", "anda", detalle="ya estaban apagados"))
    t1 = time.monotonic()
    out.append(res("entrada.sesion", "anda" if ctx.plataforma.renovar() else "no_anda", _ms(t1),
                   error=None, detalle="el pase se renovó con /auth/refresh"))
    nav = ctx.nav()
    if nav is None:
        out.append(res("entrada.entrar", "anda", ms_api, detalle="por la API", avisos=["sin navegador: solo por la API"]))
        return out
    try:
        ms = nav.entrar(ctx.plataforma.email, ctx.plataforma.clave)
        avisos += _lento(ms, 4000)
        out.append(res("entrada.entrar", "anda", ms, detalle="por la pantalla y por la API", avisos=avisos))
    except Exception as e:  # noqa: BLE001
        out.append(res("entrada.entrar", "no_anda", ms_api,
                       error="Por la API entra, pero por la pantalla no: " + tapar(str(e), ctx.plataforma.secretos())[:300]))
    return out


# --------------------------------------------------------------------------- pantallas

def _puede_llegar(acceso: list[str], yo: dict) -> tuple[bool, str]:
    if "*" in acceso or "publica" in acceso:
        return True, ""
    if yo.get("is_superuser"):
        return True, ""
    propios = set(yo.get("permissions") or [])
    if "superusuario" in acceso:
        return False, "es solo de superusuarios"
    ok = any(a in propios for a in acceso if a not in ("local", "superusuario"))
    if "local" in acceso and (yo.get("assigned_locales") or []):
        ok = True
    if ok:
        return True, ""
    falta = " o ".join(a if a != "local" else "un local asignado" for a in acceso)
    return False, f"la cuenta no tiene {falta}"


def _abrir(nav: Navegador, page, ruta: str, ms_max: int = 60000) -> dict:
    registro = nav.mirar(page)
    t0 = time.monotonic()
    resp = page.goto(nav.web + ruta, wait_until="domcontentloaded", timeout=ms_max)
    quieta = nav.calma(page)
    ms = _ms(t0)
    final = page.url.replace(nav.web, "").split("?")[0].split("#")[0] or "/"
    texto = _texto(page)
    return {"status": resp.status if resp else None, "ms": ms, "final": final, "quieta": quieta, "texto": texto,
            **registro}


def paso_pantallas(ctx: Contexto) -> list[dict]:
    nav = ctx.nav()
    claves = R.claves_de_pantallas(ctx.mapa)
    if nav is None:
        return todas(claves, "no_se_pudo", "sin navegador en la nube (se probó solo por la API)")
    por = {f["clave"]: f for f in ctx.mapa["funciones"]}
    out = []
    contextos = {}
    try:
        from chequeos import MEDIDAS_JS  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        MEDIDAS_JS = None
    for clave in claves:
        f = por[clave]
        ruta = f["ruta"]
        publica = "publica" in f["acceso"]
        mundo = "redexpres" if ruta.startswith("/redexpres") else "tienda_inglesa"
        llave = ("sin-sesion" if publica else mundo)
        if llave not in contextos:
            contextos[llave] = nav.contexto(mundo=None if publica else mundo, sesion=not publica)
        page = contextos[llave].new_page()
        puede, motivo = _puede_llegar(f["acceso"], ctx.yo)
        resultado = None
        for intento in range(2):
            try:
                v = _abrir(nav, page, ruta)
            except Exception as e:  # noqa: BLE001
                resultado = res(clave, "no_anda", error=f"No abrió: {type(e).__name__}: {str(e)[:200]}", url=ruta,
                                captura=nav.captura(page, f"{clave}-no-abrio"))
                continue
            sin_acceso = bool(SIN_ACCESO.search(v["texto"]))
            # La raíz manda a /login (y el login, con sesión, se queda): llegar es terminar en una pantalla de verdad.
            llego = v["final"].rstrip("/") == ruta.rstrip("/") or ruta == "/"
            cinco = [r for r in v["red"] if r[0] >= 500]
            errores = [m for m in v["excepciones"]] + [f"{s} {m} {u}" for s, m, u in cinco]
            avisos = _lento(v["ms"], f.get("umbral_ms"))
            cuatro = [f"{s} {m} {u}" for s, m, u in v["red"] if 400 <= s < 500 and s not in (401,)]
            if cuatro and puede:
                avisos.append("pedidos con 4xx: " + "; ".join(cuatro[:3]))
            if not puede:
                # Una pantalla de los locales le explica a quien no es local que es de los locales: eso no es «entrar».
                if (llego and not sin_acceso and len(v["texto"].strip()) > 80 and "superusuario" not in motivo
                        and "local" not in f["acceso"]):
                    resultado = res(clave, "no_anda", v["ms"], url=ruta,
                                    error=f"La cuenta de pruebas entró sin permiso ({motivo}): revisar los permisos",
                                    captura=nav.captura(page, clave))
                else:
                    resultado = res(clave, "no_se_pudo", v["ms"], url=ruta,
                                    error=f"No se pudo probar adentro: {motivo} (a propósito). Se comprobó que no deja entrar.")
                break
            if v["status"] and v["status"] >= 400:
                problema = f"la página contestó {v['status']}"
            elif errores:
                problema = "errores: " + "; ".join(errores[:3])
            elif ROTA.search(v["texto"]) and "Error: " not in ruta:
                problema = "la pantalla dice que algo salió mal"
            elif sin_acceso:
                problema = "dice «No tenés acceso» y la cuenta tiene el permiso"
            elif not llego:
                problema = f"terminó en {v['final']} en lugar de {ruta}"
            elif not v["quieta"]:
                problema = "a los 15 s seguía girando"
            elif len(v["texto"].strip()) < 20:
                problema = "la pantalla quedó vacía"
            else:
                problema = None
            if problema is None:
                if ruta in CRITICAS_EN_EL_CELULAR and MEDIDAS_JS:
                    avisos += _en_el_celular(nav, mundo, ruta, MEDIDAS_JS)
                resultado = res(clave, "anda", v["ms"], avisos=avisos, url=ruta)
                break
            resultado = res(clave, "no_anda", v["ms"], error=problema, url=ruta, avisos=avisos,
                            detalle=("consola: " + "; ".join(v["consola"][:4])) if v["consola"] else None,
                            captura=nav.captura(page, clave))
            if intento == 0:
                resultado["avisos"] = resultado["avisos"] + ["falló una vez y se reintentó"]
        page.close()
        out.append(resultado)
    for c in contextos.values():
        c.close()
    return out


def _en_el_celular(nav: Navegador, mundo: str, ruta: str, medidas_js: str) -> list[str]:
    ctx = nav.contexto(mundo=mundo, celular=True)
    try:
        p = ctx.new_page()
        p.goto(nav.web + ruta, wait_until="domcontentloaded", timeout=60000)
        nav.calma(p)
        m = p.evaluate(medidas_js, True)
        avisos = []
        if m.get("desborde"):
            avisos.append(f"en el celular se sale de costado ({m.get('anchoPagina')}px en {m.get('ancho')}px)")
        return avisos
    except Exception as e:  # noqa: BLE001
        return [f"no se pudo mirar en el celular: {type(e).__name__}"]
    finally:
        ctx.close()


def paso_link_vencido(ctx: Contexto) -> list[dict]:
    nav = ctx.nav()
    claves = ["entrada.restablecer", "entrada.olvide"]
    if nav is None:
        return todas(claves, "no_se_pudo", "sin navegador en la nube")
    c = nav.contexto(mundo=None, sesion=False)
    out = []
    try:
        p = c.new_page()
        v = _abrir(nav, p, "/reset-password")
        tiene_tarjeta = re.search(r"venci|expir|ya no sirve|ped[ií] otro", v["texto"], re.I)
        link = p.locator("a[href*='forgot-password']").count() > 0
        if tiene_tarjeta and link:
            out.append(res("entrada.restablecer", "anda", v["ms"], url="/reset-password"))
        else:
            out.append(res("entrada.restablecer", "no_anda", v["ms"], url="/reset-password",
                           error="Sin token no muestra la tarjeta de «el link venció» con «Pedir otro link»",
                           captura=nav.captura(p, "restablecer")))
        p = c.new_page()
        v = _abrir(nav, p, "/forgot-password")
        if p.locator("input[type=email], input[name=email]").count() > 0 and not ROTA.search(v["texto"]):
            out.append(res("entrada.olvide", "anda", v["ms"], url="/forgot-password",
                           detalle="Se abrió el formulario sin mandar nada (no gasta mails)."))
        else:
            out.append(res("entrada.olvide", "no_anda", v["ms"], url="/forgot-password",
                           error="No aparece el formulario para pedir el link", captura=nav.captura(p, "olvide")))
    finally:
        c.close()
    return out


# --------------------------------------------------------------------------- Validación de RRSS

def _placa(nombre_carpeta: str) -> bytes:
    return (PLACAS / nombre_carpeta / "placa.png").read_bytes()


CSV_RRSS = "DESCRIPCION;PRECIO\nYerba Mate Suave 1 kg;$ 189\nAceite de Girasol 900 ml;$ 219\nArroz Blanco 1 kg;$ 89\n"


def _fila(img: dict, campo: str) -> dict | None:
    return next((f for f in (img.get("filas") or []) if f.get("campo") == campo), None)


def revisar_rrss(validacion: dict, con_planilla: bool) -> tuple[list[str], list[str]]:
    """Lo que tiene que salir de las placas de ejemplo: (problemas, lo que se vio). Pura."""
    problemas, visto = [], []
    imgs = {i.get("nombre_archivo"): i for i in validacion.get("imagenes") or []}
    yerba = next((i for n, i in imgs.items() if n and "yerba" in n.lower()), None)
    aceite = next((i for n, i in imgs.items() if n and "aceite" in n.lower()), None)
    if yerba is None:
        problemas.append("no está la placa de la yerba")
    else:
        precio = _fila(yerba, "oferta_precio")
        visto.append(f"yerba: {yerba.get('estado')}, precio {precio and precio.get('estado')}")
        if yerba.get("estado") in ("sin_match", "error"):
            problemas.append(f"la yerba salió {yerba.get('estado')} (tenía que emparejar)")
        elif precio is None or precio.get("severidad") == "error":
            problemas.append("el precio de la yerba ($ 189) salió con diferencias y estaba bien")
    if con_planilla:
        if aceite is None:
            problemas.append("no está la placa del aceite")
        else:
            precio = _fila(aceite, "oferta_precio")
            visto.append(f"aceite: {aceite.get('estado')}, precio {precio and precio.get('estado')}")
            if precio is None or precio.get("severidad") != "error":
                problemas.append("el precio del aceite ($ 199 en la placa contra $ 219 en la planilla) no salió marcado")
    return problemas, visto


def _limpiar_rrss(ctx: Contexto, vid: int) -> tuple[bool, str]:
    r = ctx.plataforma.delete(f"/rrss/validaciones/{vid}")
    if r.status not in (200, 204, 404):
        return False, f"DELETE contestó {r.status}"
    g = ctx.plataforma.get(f"/rrss/validaciones/{vid}")
    return (g.status == 404), (f"después de borrarla, GET contestó {g.status}" if g.status != 404 else "")


def paso_rrss_planilla(ctx: Contexto) -> list[dict]:
    paso = R.paso("rrss-planilla")
    claves = list(paso.cubre)
    falta = ctx.tiene(*paso.permisos)
    if falta:
        return todas(claves, "no_se_pudo", f"falta el permiso {', '.join(falta)}")
    nav = ctx.nav()
    if nav is None:
        return todas(claves, "no_se_pudo", "sin navegador en la nube (la validación por la API la cubre rrss-mailing)")
    out: dict[str, dict] = {}
    c = nav.contexto(mundo="tienda_inglesa")
    p = c.new_page()
    vid = None
    try:
        registro = nav.mirar(p)
        creada = {}
        p.on("response", lambda r: creada.setdefault("r", r) if r.request.method == "POST"
             and re.search(r"/rrss/validaciones$", r.url) else None)
        t0 = time.monotonic()
        p.goto(nav.web + "/redes-sociales/validacion", wait_until="domcontentloaded", timeout=60000)
        nav.calma(p)
        entradas = p.locator("input[type=file]")
        if entradas.count() < 2:
            cap = nav.captura(p, "rrss-pantalla")
            out["rrss.pantalla"] = res("rrss.pantalla", "no_anda", _ms(t0), error="No aparece la carga de placas y fuente",
                                       captura=cap, url="/redes-sociales/validacion")
            raise Cortar("rrss sin carga")
        out["rrss.pantalla"] = res("rrss.pantalla", "anda", _ms(t0), url="/redes-sociales/validacion")
        placas = [{"name": "yerba.png", "mimeType": "image/png", "buffer": _placa("01-precio-simple")},
                  {"name": "aceite.png", "mimeType": "image/png", "buffer": _placa("02-tachado")}]
        p.locator("input[type=file][multiple][accept*='image']").first.set_input_files(placas)
        boton = p.get_by_role("button", name=re.compile(r"Validar placas \(2\)"))
        try:
            boton.wait_for(timeout=10000)
            out["rrss.cargar-placas"] = res("rrss.cargar-placas", "anda")
        except Exception:  # noqa: BLE001
            out["rrss.cargar-placas"] = res("rrss.cargar-placas", "no_anda", error="No aparece «Validar placas (2)»",
                                            captura=nav.captura(p, "rrss-placas"))
            raise Cortar("sin placas")
        nombre_csv = f"{R.PREFIJO.replace(' ', '-')}-{ctx.sello}.csv"
        p.locator("input[type=file]:not([multiple])").last.set_input_files(
            {"name": nombre_csv, "mimeType": "text/csv", "buffer": CSV_RRSS.encode("utf-8")})
        try:
            p.get_by_text(nombre_csv, exact=False).first.wait_for(timeout=10000)
            out["rrss.cargar-fuente"] = res("rrss.cargar-fuente", "anda")
        except Exception:  # noqa: BLE001
            out["rrss.cargar-fuente"] = res("rrss.cargar-fuente", "no_anda", error="La planilla no aparece cargada",
                                            captura=nav.captura(p, "rrss-fuente"))
            raise Cortar("sin fuente")
        t1 = time.monotonic()
        boton.click()
        listo = re.compile(r"Listo: \d+ placas? revisadas?")
        fallo = re.compile(r"no pude|no se pudo|pausad|error del servidor|IA no est", re.I)
        fin = None
        while time.monotonic() - t1 < 200:
            texto = _texto(p)
            if listo.search(texto):
                fin = "listo"
                break
            if "r" in creada and creada["r"].status >= 400:
                fin = f"POST {creada['r'].status}"
                break
            if fallo.search(texto) and time.monotonic() - t1 > 5:
                fin = "error"
                break
            p.wait_for_timeout(1500)
        ms = _ms(t1)
        r = creada.get("r")
        if r is not None:
            try:
                vid = (r.json() or {}).get("id")
            except Exception:  # noqa: BLE001
                vid = None
        if fin != "listo":
            status = r.status if r is not None else None
            cap = nav.captura(p, "rrss-validar")
            if ctx.en_seco and status in (502, 503):
                out["rrss.validar-planilla"] = res("rrss.validar-planilla", "no_se_pudo", ms,
                                                   error=f"en seco: sin la IA de verdad en este servidor ({status})")
            else:
                out["rrss.validar-planilla"] = res("rrss.validar-planilla", "no_anda", ms, captura=cap,
                                                   error=f"No terminó: {fin or 'tardó más de 200 s'}",
                                                   detalle=tapar(_texto(p)[-600:]))
            raise Cortar("no terminó")
        out["rrss.validar-planilla"] = res("rrss.validar-planilla", "anda", ms, avisos=_lento(ms, paso.umbral_ms))
        # Lo que dijo Ramiro, campo por campo, por la API.
        g = ctx.plataforma.get(f"/rrss/validaciones/{vid}") if vid else None
        if g is None or not g.ok:
            out["rrss.revisar-placas"] = res("rrss.revisar-placas", "no_anda", error="No se pudo leer la validación")
        else:
            problemas, visto = revisar_rrss(g.datos, con_planilla=True)
            tiempos = [i.get("tiempos_ms", {}).get("total") for i in g.datos.get("imagenes") or []]
            sin_lectura = ctx.en_seco and all(i.get("estado") == "error" for i in g.datos.get("imagenes") or [])
            ctx.estado["rrss_sin_ia"] = sin_lectura
            if sin_lectura:
                out["rrss.revisar-placas"] = res("rrss.revisar-placas", "no_se_pudo",
                                                 error="en seco: la IA simulada no lee las placas")
            else:
                out["rrss.revisar-placas"] = res(
                    "rrss.revisar-placas", "no_anda" if problemas else "anda",
                    max([t for t in tiempos if t] or [0]) or None, error="; ".join(problemas) or None,
                    detalle="; ".join(visto))
            estado = g.datos.get("estado")
            out["rrss.cerrar"] = res("rrss.cerrar", "anda" if estado == "completada" else "no_anda",
                                     error=None if estado == "completada" else f"quedó {estado}")
        # La pantalla de la revisión
        texto = _texto(p)
        out["rrss.lista-de-productos"] = res(
            "rrss.lista-de-productos", "anda" if "aceite" in texto.lower() else "no_anda",
            error=None if "aceite" in texto.lower() else "la lista no muestra el aceite")
        if ctx.estado.get("rrss_sin_ia"):
            out["rrss.panel-de-la-placa"] = res("rrss.panel-de-la-placa", "no_se_pudo",
                                                error="en seco: sin lo que lee la IA no hay campos para comparar")
        else:
            out["rrss.panel-de-la-placa"] = res(
                "rrss.panel-de-la-placa", "anda" if re.search(r"199|219", texto) else "no_anda",
                error=None if re.search(r"199|219", texto) else "no se ve el precio de la placa contra la fuente")
        sin_placa = re.search(r"sin placa|ninguna placa reclam", texto, re.I)
        out["rrss.avisos-del-lote"] = res("rrss.avisos-del-lote", "anda" if sin_placa else "no_anda",
                                          error=None if sin_placa else "no avisa del arroz, que no tiene placa")
        # El Excel de correcciones, como lo baja una persona.
        try:
            with p.expect_download(timeout=120000) as descarga:
                p.get_by_role("button", name=re.compile("Descargar Excel de correcciones")).click()
            from openpyxl import load_workbook  # noqa: PLC0415

            # El archivo que baja el navegador no tiene extensión: openpyxl lo lee de los bytes.
            wb = load_workbook(io.BytesIO(Path(descarga.value.path()).read_bytes()))
            celdas = " ".join(str(c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value)
            imagenes = sum(len(getattr(ws, "_images", [])) for ws in wb.worksheets)
            bien = "aceite" in celdas.lower() and imagenes > 0
            if ctx.estado.get("rrss_sin_ia"):
                bien = "aceite" in celdas.lower()  # sin lo que lee la IA, la fila está pero sin recortes
            out["rrss.excel"] = res("rrss.excel", "anda" if bien else "no_anda",
                                    error=None if bien else "el Excel no trae la fila del aceite con su imagen")
        except Exception as e:  # noqa: BLE001
            out["rrss.excel"] = res("rrss.excel", "no_anda", error=f"No se bajó el Excel: {type(e).__name__}",
                                    captura=nav.captura(p, "rrss-excel"))
        # Las de hoy
        try:
            # Desde la revisión se vuelve con «Nueva validación», y ahí está la pestaña «Las de hoy».
            p.get_by_role("button", name=re.compile(r"Nueva validación")).first.click(timeout=10000)
            p.get_by_role("button", name=re.compile(r"Las de hoy")).first.click(timeout=10000)
            p.get_by_text(nombre_csv, exact=False).first.wait_for(timeout=15000)
            out["rrss.las-de-hoy"] = res("rrss.las-de-hoy", "anda")
        except Exception:  # noqa: BLE001
            out["rrss.las-de-hoy"] = res("rrss.las-de-hoy", "no_anda", error="La validación no aparece en «Las de hoy»",
                                         captura=nav.captura(p, "rrss-las-de-hoy"))
        if registro["excepciones"]:
            for r_ in out.values():
                r_["avisos"] = r_["avisos"] + ["excepciones en la pantalla: " + "; ".join(registro["excepciones"][:2])]
    except Cortar:
        pass
    except Exception as e:  # noqa: BLE001
        out.setdefault("rrss.validar-planilla", res("rrss.validar-planilla", "no_anda",
                                                    error=f"{type(e).__name__}: {str(e)[:300]}",
                                                    captura=nav.captura(p, "rrss-error")))
    finally:
        if vid:
            ok, motivo = _limpiar_rrss(ctx, vid)
            out["rrss.borrar"] = res("rrss.borrar", "anda" if ok else "no_anda", error=motivo or None)
            if not ok:
                ctx.estado.setdefault("restos", []).append(f"validación de RRSS {vid}")
        c.close()
    faltan = [k for k in claves if k not in out]
    return list(out.values()) + todas(faltan, "no_se_pudo", "dependía de un paso anterior que no anduvo")


def paso_rrss_mailing(ctx: Contexto) -> list[dict]:
    paso = R.paso("rrss-mailing")
    claves = list(paso.cubre)
    falta = ctx.tiene(*paso.permisos)
    if falta:
        return todas(claves, "no_se_pudo", f"falta el permiso {', '.join(falta)}")
    pl = ctx.plataforma
    out: dict[str, dict] = {}
    vid = None
    try:
        r = pl.post("/rrss/validaciones", form={"legal_alcohol": "", "fecha": ""},
                    archivos=[("mailing", f"{R.PREFIJO.replace(' ', '-')}-mailing-{ctx.sello}.png",
                               _placa("01-precio-simple"), "image/png")], timeout=320)
        if not r.ok:
            if sin_ia_aca(ctx, r):
                return todas(claves, "no_se_pudo", f"en seco: sin la IA de verdad en este servidor ({r.status})")
            out["rrss.validar-mailing"] = res("rrss.validar-mailing", "no_anda", r.ms,
                                              error=f"{r.status}: {tapar(r.detalle())[:300]}")
            raise Cortar("no abrió")
        vid = r.datos.get("id")
        out["rrss.validar-mailing"] = res("rrss.validar-mailing", "anda", r.ms, avisos=_lento(r.ms, 60000),
                                          detalle=f"{len((r.datos.get('mailing') or {}).get('productos') or [])} productos leídos")
        i = pl.post(f"/rrss/validaciones/{vid}/imagenes", form={"orden": "0"},
                    archivos=[("archivo", "yerba.png", _placa("01-precio-simple"), "image/png")], timeout=320)
        if not i.ok:
            out["rrss.revisar-placas"] = res("rrss.revisar-placas", "no_anda", i.ms, error=f"{i.status}: {i.detalle()[:300]}")
            raise Cortar("placa")
        c = pl.post(f"/rrss/validaciones/{vid}/cerrar")
        out["rrss.cerrar"] = res("rrss.cerrar", "anda" if c.ok else "no_anda", c.ms,
                                 error=None if c.ok else f"{c.status}: {c.detalle()[:200]}")
        g = pl.get(f"/rrss/validaciones/{vid}")
        out["rrss.abrir-una"] = res("rrss.abrir-una", "anda" if g.ok else "no_anda", g.ms,
                                    error=None if g.ok else f"{g.status}", avisos=_lento(g.ms, 5000))
        if g.ok:
            problemas, visto = revisar_rrss(g.datos, con_planilla=False)
            out["rrss.revisar-placas"] = res("rrss.revisar-placas", "no_anda" if problemas else "anda", i.ms,
                                             error="; ".join(problemas) or None, detalle="con mailing: " + "; ".join(visto))
    except Cortar:
        pass
    finally:
        if vid:
            ok, motivo = _limpiar_rrss(ctx, vid)
            out["rrss.borrar"] = res("rrss.borrar", "anda" if ok else "no_anda", error=motivo or None)
            if not ok:
                ctx.estado.setdefault("restos", []).append(f"validación de RRSS {vid}")
    faltan = [k for k in claves if k not in out]
    return list(out.values()) + todas(faltan, "no_se_pudo", "dependía de un paso anterior que no anduvo")


# --------------------------------------------------------------------------- Cenefas

def excel_de_cenefa(plantilla: bytes) -> tuple[bytes, list[str]]:
    """El Excel chico de 2 productos, armado sobre la plantilla que baja el generador: llena lo que reconoce por el
    nombre de la columna. Devuelve el Excel y los textos que tienen que aparecer en la cenefa."""
    from openpyxl import load_workbook  # noqa: PLC0415

    wb = load_workbook(io.BytesIO(plantilla))
    ws = wb["Cenefas"] if "Cenefas" in wb.sheetnames else wb.worksheets[0]
    encabezados = [str(c.value or "").strip() for c in ws[1]]
    if ws.max_row > 1:  # la plantilla trae filas de ejemplo: la cenefa chica va solo con los dos productos
        ws.delete_rows(2, ws.max_row - 1)
    productos = [
        {"codigo": "9990001", "descripcion": "Yerba Prueba Escuadrón 1 kg", "precio": 189, "anterior": 229},
        {"codigo": "9990002", "descripcion": "Aceite Prueba Escuadrón 900 ml", "precio": 219, "anterior": 259},
    ]
    for n, prod in enumerate(productos, start=2):
        for col, nombre in enumerate(encabezados, start=1):
            k = nombre.lower()
            valor = None
            if re.search(r"c[oó]d|sku", k):
                valor = prod["codigo"]
            elif "desc" in k:
                valor = prod["descripcion"]
            elif re.search(r"anterior|lista|antes", k):
                valor = prod["anterior"]
            elif re.search(r"oferta|precio", k) and "det" not in k:
                valor = prod["precio"]
            elif re.search(r"moneda", k):
                valor = "$"
            if valor is not None:
                ws.cell(row=n, column=col, value=valor)
    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue(), [productos[0]["descripcion"], str(productos[0]["precio"])]


def paso_cenefa_chica(ctx: Contexto) -> list[dict]:
    paso = R.paso("cenefa-chica")
    claves = list(paso.cubre)
    falta = ctx.tiene(*paso.permisos)
    if falta:
        return todas(claves, "no_se_pudo", f"falta el permiso {', '.join(falta)}")
    pl = ctx.plataforma
    out: dict[str, dict] = {}
    try:
        t = pl.get("/tools/cenefas/template", params={"destino": "redexpres"})
        if not t.ok or not t.crudo.startswith(b"PK"):
            out["cenefas.plantilla-excel"] = res("cenefas.plantilla-excel", "no_anda", t.ms, error=f"{t.status}")
            raise Cortar("plantilla")
        excel, esperado = excel_de_cenefa(t.crudo)
        out["cenefas.plantilla-excel"] = res("cenefas.plantilla-excel", "anda", t.ms)
        lista = pl.get("/tools/cenefas/v2/templates", params={"category": "redexpres"})
        plantillas = lista.datos if isinstance(lista.datos, list) else (lista.datos or {}).get("templates", []) if lista.ok else []
        if not plantillas:
            out["cenefas.cargar-excel-y-plantillas"] = res(
                "cenefas.cargar-excel-y-plantillas", "no_se_pudo" if ctx.en_seco else "no_anda", lista.ms,
                error="No hay plantillas de Redexpres en este entorno" if ctx.en_seco else
                f"No hay plantillas de Redexpres ({lista.status})")
            raise Cortar("sin plantillas")
        elegida = next((x for x in plantillas if "a4" in str(x.get("name") or x.get("nombre") or "").lower()), plantillas[0])
        tid = elegida.get("id")
        out["cenefas.cargar-excel-y-plantillas"] = res("cenefas.cargar-excel-y-plantillas", "anda", lista.ms,
                                                       detalle=f"plantilla {elegida.get('name') or elegida.get('nombre')}")
        nombre = f"{R.PREFIJO.replace(' ', '-')}-{ctx.sello}.xlsx"
        t0 = time.monotonic()
        lote = pl.post("/tools/cenefas/v2/lotes", form={
            "pares_json": json.dumps([{"excel": nombre, "templates": [tid]}]),
            "vigencia": "Válido del 22 al 28/12", "legales": "", "usar_legales": "false", "image_overrides_json": "{}",
        }, archivos=[("excels", nombre, excel,
                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")], timeout=120)
        if not lote.ok:
            out["cenefas.generar-lote"] = res("cenefas.generar-lote", "no_anda", lote.ms,
                                              error=f"{lote.status}: {lote.detalle()[:300]}")
            raise Cortar("lote")
        lid = lote.datos["lote_id"]
        estado = None
        while time.monotonic() - t0 < 120:
            g = pl.get(f"/tools/cenefas/v2/lotes/{lid}")
            estado = (g.datos or {}).get("status") if g.ok else None
            if estado in ("preview", "error", "parcial", "done"):
                break
            time.sleep(2.5)
        ms = _ms(t0)
        if estado != "preview":
            out["cenefas.generar-lote"] = res("cenefas.generar-lote", "no_anda", ms, error=f"El lote quedó {estado}",
                                              detalle=json.dumps((g.datos or {}).get("cenefas", [])[:1], ensure_ascii=False)[:600])
            raise Cortar("preview")
        out["cenefas.generar-lote"] = res("cenefas.generar-lote", "anda", ms, avisos=_lento(ms, 60000))
        cenefa = (g.datos.get("cenefas") or [{}])[0]
        jid = cenefa.get("id") or cenefa.get("job_id")
        j = pl.get(f"/tools/cenefas/v2/jobs/{jid}")
        resumen = (j.datos or {}).get("validation_summary") or {}
        bien = j.ok and resumen.get("total", 0) >= 2 and not resumen.get("critical_errors")
        faltan_vars = (j.datos or {}).get("missing_vars") or []
        out["cenefas.revisar-lote"] = res(
            "cenefas.revisar-lote", "anda" if bien else "no_anda", j.ms,
            detalle=f"{resumen.get('total')} cenefas, {resumen.get('with_warnings', 0)} con avisos"
                    + (f"; variables sin columna: {', '.join(map(str, faltan_vars[:5]))}" if faltan_vars else ""),
            error=None if bien else f"la revisión dice {resumen or 'nada'} ({j.status})")
        t1 = time.monotonic()
        cf = pl.post(f"/tools/cenefas/v2/lotes/{lid}/confirm", json_={})
        while cf.ok and time.monotonic() - t1 < 180:
            g = pl.get(f"/tools/cenefas/v2/lotes/{lid}")
            estado = (g.datos or {}).get("status") if g.ok else None
            if estado in ("done", "error", "parcial"):
                break
            time.sleep(3)
        ms = _ms(t1)
        if estado != "done":
            out["cenefas.confirmar"] = res("cenefas.confirmar", "no_anda", ms, error=f"Confirmado, quedó {estado}")
            raise Cortar("confirmar")
        out["cenefas.confirmar"] = res("cenefas.confirmar", "anda", ms, avisos=_lento(ms, 120000))
        b = pl.get(f"/tools/cenefas/v2/jobs/{jid}/download", timeout=120)
        textos = ""
        if b.ok:
            from pptx import Presentation  # noqa: PLC0415

            prs = Presentation(io.BytesIO(b.crudo))
            textos = " ".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
        z = pl.get(f"/tools/cenefas/v2/lotes/{lid}/download", timeout=120)
        zip_ok = z.ok and zipfile.is_zipfile(io.BytesIO(z.crudo))
        faltan = [e for e in esperado if e.split(" ")[0] not in textos]
        bien = b.ok and zip_ok and not faltan
        out["cenefas.bajar"] = res("cenefas.bajar", "anda" if bien else "no_anda", b.ms,
                                   error=None if bien else (f"el PPTX no trae {', '.join(faltan)}" if b.ok else f"{b.status}"))
    except Cortar:
        pass
    faltan = [k for k in claves if k not in out]
    return list(out.values()) + todas(faltan, "no_se_pudo", "dependía de un paso anterior que no anduvo")


# --------------------------------------------------------------------------- Convertidor

def listado_de_gestion() -> bytes:
    from openpyxl import Workbook  # noqa: PLC0415

    wb = Workbook()
    ws = wb.active
    ws.title = "Listado"
    ws.append(["CODIGO", "NOMBRE ARTICULO", "PRECIO ANTERIOR", "PRECIO", "OFERTA", "OFERTADET", "DSC_SUBFAMILIA"])
    # Como sale de gestión: PRECIO es el de la oferta, PRECIO ANTERIOR el de lista y OFERTA el código de la oferta.
    ws.append(["9990001", "YERBA PRUEBA ESCUADRON 1KG", 229, 189, "", "PRECIO OFERTA", "YERBAS"])
    ws.append(["9990002", "ACEITE GIRASOL PRUEBA ESCUADRON 900ML", 259, 219, "", "PRECIO OFERTA", "ACEITES"])
    ws.append(["9990003", "ARROZ PRUEBA ESCUADRON 1KG", 99, 89, "", "PRECIO OFERTA", "ARROCES"])
    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def paso_convertidor(ctx: Contexto) -> list[dict]:
    paso = R.paso("convertidor")
    claves = list(paso.cubre)
    if ctx.tiene("cenefas.convertidor.view"):
        return todas(claves, "no_se_pudo", "falta el permiso cenefas.convertidor.view")
    pl = ctx.plataforma
    out: dict[str, dict] = {}
    excel = listado_de_gestion()
    nombre = f"{R.PREFIJO.replace(' ', '-')}-{ctx.sello}.xlsx"
    nav = ctx.nav()
    if nav is not None:
        c = nav.contexto(mundo="tienda_inglesa")
        p = c.new_page()
        try:
            t0 = time.monotonic()
            p.goto(nav.web + "/materiales/convertidor", wait_until="domcontentloaded", timeout=60000)
            nav.calma(p)
            entrada = p.locator("input[type=file]").first
            entrada.set_input_files({"name": nombre, "mimeType": XLSX, "buffer": excel})
            p.wait_for_timeout(1500)
            texto = _texto(p)
            if ROTA.search(texto):
                out["convertidor.pantalla"] = res("convertidor.pantalla", "no_anda", _ms(t0), error="la pantalla dice que algo salió mal",
                                                  captura=nav.captura(p, "convertidor"))
            else:
                out["convertidor.pantalla"] = res("convertidor.pantalla", "anda", _ms(t0), detalle="se abrió y tomó el listado")
        except Exception as e:  # noqa: BLE001
            out["convertidor.pantalla"] = res("convertidor.pantalla", "no_anda", error=f"{type(e).__name__}: {str(e)[:200]}",
                                              captura=nav.captura(p, "convertidor"))
        finally:
            c.close()
    else:
        out["convertidor.pantalla"] = res("convertidor.pantalla", "no_se_pudo", error="sin navegador en la nube")
    try:
        col = pl.post("/tools/cenefas/convertidor/columnas", archivos=[("excel", nombre, excel, XLSX)])
        reconoce = col.ok and "codigo" in json.dumps(col.datos, ensure_ascii=False).lower()
        out["convertidor.columnas"] = res("convertidor.columnas", "anda" if reconoce else "no_anda", col.ms,
                                          error=None if reconoce else f"{col.status}: {col.detalle()[:200]}")
        pv = pl.post("/tools/cenefas/convertidor/preview", form={"mapeo_json": "{}"}, archivos=[("excel", nombre, excel, XLSX)])
        filas = (pv.datos or {}).get("rows") or [] if pv.ok else []
        primera = filas[0] if filas else {}
        precios = (str(primera.get("precioOferta")), str(primera.get("precioRegular")))
        bien = len(filas) == 3 and precios == ("189", "229")
        out["convertidor.preview"] = res(
            "convertidor.preview", "anda" if bien else "no_anda", pv.ms,
            detalle=f"{len(filas)} filas; la yerba: oferta {precios[0]}, regular {precios[1]}, «{primera.get('mecanica')}»",
            error=None if bien else f"{pv.status}: {len(filas)} filas (esperaba 3) y la yerba con oferta {precios[0]} "
                                    f"y regular {precios[1]} (esperaba 189 y 229)")
        if not filas:
            raise Cortar("sin filas")
        if ctx.tiene("ai.cenefas"):
            out["convertidor.descripciones-ia"] = res("convertidor.descripciones-ia", "no_se_pudo", error="falta el permiso ai.cenefas")
        else:
            pedido = [{"row_id": f.get("row_id", n), "codigo": str(f.get("codigo")),
                       "nombreArticulo": f.get("nombreArticulo", "")} for n, f in enumerate(filas[:2])]
            d = pl.post("/tools/cenefas/convertidor/descripciones/generar-ia", json_={"rows": pedido}, timeout=120)
            if sin_ia_aca(ctx, d):
                out["convertidor.descripciones-ia"] = res("convertidor.descripciones-ia", "no_se_pudo", d.ms,
                                                          error=f"en seco: sin la IA de verdad ({d.status})")
            else:
                texto = json.dumps(d.datos, ensure_ascii=False) if d.ok else ""
                bien = d.ok and bool((d.datos or {}).get("suggestions")) and "yerba" in texto.lower()
                if ctx.en_seco and "AuthenticationError" in texto:
                    out["convertidor.descripciones-ia"] = res("convertidor.descripciones-ia", "no_se_pudo", d.ms,
                                                              error="en seco: sin la IA de verdad (la clave es simulada)")
                else:
                    # Un 200 con todas las filas fallidas (la IA caída) también es «no anda».
                    out["convertidor.descripciones-ia"] = res(
                        "convertidor.descripciones-ia", "anda" if bien else "no_anda", d.ms, avisos=_lento(d.ms, 30000),
                        error=None if bien else f"{d.status}: {(d.detalle() or texto)[:200] or 'no propuso descripciones'}",
                        detalle="No se aprobaron (no se guardó nada en el Diccionario).")
        ex = pl.post("/tools/cenefas/convertidor/export", json_={"rows": filas})
        bien = False
        if ex.ok:
            from openpyxl import load_workbook  # noqa: PLC0415

            ws = load_workbook(io.BytesIO(ex.crudo)).worksheets[0]
            encabezados = [str(c.value or "") for c in ws[1]]
            # Las columnas sin datos no salen: alcanza con las de siempre y las 3 filas.
            bien = ws.max_row - 1 == 3 and {"codigo", "descripcion", "mecanica", "precioOferta"} <= set(encabezados)
        out["convertidor.export"] = res("convertidor.export", "anda" if bien else "no_anda", ex.ms,
                                        error=None if bien else f"{ex.status}: el Excel no trae las 3 filas con código, "
                                                                "descripción, mecánica y precio de oferta")
    except Cortar:
        pass
    faltan = [k for k in claves if k not in out]
    return list(out.values()) + todas(faltan, "no_se_pudo", "dependía de un paso anterior que no anduvo")


# --------------------------------------------------------------------------- Buscar precios

# Los nombres como los conoce el servidor (live_search._CADENAS_TODAS): «ElDorado», sin espacio.
CADENAS_DE_LA_PRUEBA = "Ta-Ta,ElDorado"
TERMINO = "leche entera 1 l"


def paso_buscar_precios(ctx: Contexto) -> list[dict]:
    paso = R.paso("buscar-precios")
    claves = list(paso.cubre)
    if ctx.tiene("precios.search"):
        return todas(claves, "no_se_pudo", "falta el permiso precios.search")
    pl = ctx.plataforma
    out: dict[str, dict] = {}
    cot = pl.get("/precios/cotizacion-dolar")
    d = cot.datos or {}
    bien = cot.ok and (d.get("compra") or 0) > 0 and (d.get("venta") or 0) >= (d.get("compra") or 0)
    out["precios.cotizacion"] = res("precios.cotizacion", "anda" if bien else "no_anda", cot.ms,
                                    detalle=f"compra {d.get('compra')}, venta {d.get('venta')}, del {d.get('fecha')}",
                                    error=None if bien else f"{cot.status}: {cot.detalle()[:200]}")
    # La búsqueda por la API (el respaldo: separa «cambió la pantalla» de «no anda»).
    eventos, status, ms = pl.stream("/precios/buscar-vivo-stream", {"q": TERMINO, "cadenas": CADENAS_DE_LA_PRUEBA})
    fin = next((e for e in eventos if e.get("done")), None)
    contestaron = [e for e in eventos if e.get("cadena") and e.get("items")]
    items = [i for e in eventos if e.get("cadena") for i in (e.get("items") or [])]
    ctx.estado["items_de_la_busqueda"] = items
    if status != 200 or fin is None:
        out["precios.buscar"] = res("precios.buscar", "no_anda", ms, error=f"El stream contestó {status} y no terminó")
    elif fin.get("error"):
        out["precios.buscar"] = res("precios.buscar", "no_anda", ms, error=f"Terminó con error: {fin.get('error')}")
    elif not contestaron:
        out["precios.buscar"] = res("precios.buscar", "no_anda", ms, error="Ninguna cadena contestó con productos")
    else:
        avisos = _lento(ms, 60000)
        cadenas = {e["cadena"] for e in contestaron}
        if len(cadenas) < 2:
            avisos.append("contestó una sola cadena de las dos")
        out["precios.buscar"] = res("precios.buscar", "anda", ms, avisos=avisos,
                                    detalle=f"{len(items)} productos de {', '.join(sorted(cadenas))}")
    nav = ctx.nav()
    ui = ["precios.pantalla", "precios.fuentes", "precios.totales-por-marca", "precios.filtros",
          "precios.orden-y-mas-barato", "precios.excel"]
    if nav is None:
        return list(out.values()) + todas(ui, "no_se_pudo", "sin navegador en la nube (la búsqueda por la API sí)")
    c = nav.contexto(mundo="tienda_inglesa")
    p = c.new_page()
    try:
        # Como una persona, pero solo en dos cadenas (para no cargar a las 20 ni gastar de más).
        def solo_dos(route):
            url = route.request.url
            url = re.sub(r"([?&])cadenas=[^&]*", "", url)
            route.continue_(url=url + ("&" if "?" in url else "?") + "cadenas=" + CADENAS_DE_LA_PRUEBA.replace(" ", "%20"))
        p.route("**/precios/buscar-vivo-stream*", solo_dos)
        t0 = time.monotonic()
        p.goto(nav.web + "/precios", wait_until="domcontentloaded", timeout=60000)
        nav.calma(p)
        out["precios.pantalla"] = res("precios.pantalla", "anda", _ms(t0))
        caja = p.locator("form input").first
        caja.fill(TERMINO)
        t1 = time.monotonic()
        with p.expect_response(lambda r: "buscar-vivo-stream" in r.url, timeout=30000):
            caja.press("Enter")
        p.wait_for_function("() => !document.querySelector('form input')?.disabled", timeout=150000)
        # Después del stream, Valentina filtra por relevancia («está revisando los resultados uno por uno») y recién
        # ahí aparece el modal de los totales por marca.
        dialogo = p.locator("[role=dialog]")
        while time.monotonic() - t1 < 150 and dialogo.count() == 0 and re.search(r"revisando los resultados", _texto(p)):
            p.wait_for_timeout(1500)
        p.wait_for_timeout(800)
        if re.search(r"revisando los resultados", _texto(p)) and dialogo.count() == 0:
            motivo = ("en seco: el filtro de Valentina con la IA simulada no termina" if ctx.en_seco
                      else "Valentina quedó «revisando los resultados» más de 150 s")
            cap = nav.captura(p, "precios-revisando")
            for k in ("precios.totales-por-marca", "precios.filtros", "precios.orden-y-mas-barato", "precios.excel"):
                out[k] = res(k, "no_se_pudo" if ctx.en_seco else "no_anda", error=motivo, captura=cap)
            out["precios.fuentes"] = res("precios.fuentes", "anda", _ms(t1),
                                         detalle="la búsqueda salió solo a las dos cadenas pedidas")
            raise Cortar("precios sin terminar")
        out["precios.fuentes"] = res("precios.fuentes", "anda", _ms(t1),
                                     detalle="la búsqueda salió solo a las dos cadenas pedidas")
        # El modal de totales por marca, si aparece, se confirma como lo haría una persona.
        dialogo = p.locator("[role=dialog]")
        if dialogo.count() > 0:
            out["precios.totales-por-marca"] = res("precios.totales-por-marca", "anda")
            botones = dialogo.first.locator("button")
            botones.nth(botones.count() - 1).click()
            p.wait_for_timeout(800)
        else:
            out["precios.totales-por-marca"] = res("precios.totales-por-marca", "no_anda",
                                                   error="No apareció el modal de totales por marca",
                                                   captura=nav.captura(p, "precios-totales"))
        texto = _texto(p)
        chips = [x for x in ("Ta-Ta", "El Dorado", "ElDorado") if x in texto]
        out["precios.filtros"] = res("precios.filtros", "anda" if chips else "no_anda",
                                     error=None if chips else "No aparecen los chips de las cadenas")
        barato = re.search(r"m[aá]s barato", texto, re.I)
        out["precios.orden-y-mas-barato"] = res("precios.orden-y-mas-barato", "anda" if barato else "no_anda",
                                                error=None if barato else "No aparece el renglón «Más barato»")
        try:
            with p.expect_download(timeout=60000) as descarga:
                p.get_by_role("button", name=re.compile(r"Excel", re.I)).first.click()
            from openpyxl import load_workbook  # noqa: PLC0415

            ws = load_workbook(io.BytesIO(Path(descarga.value.path()).read_bytes())).worksheets[0]
            bien = ws.max_row > 1
            out["precios.excel"] = res("precios.excel", "anda" if bien else "no_anda",
                                       error=None if bien else "El Excel salió vacío", detalle=f"{ws.max_row - 1} filas")
        except Exception as e:  # noqa: BLE001
            out["precios.excel"] = res("precios.excel", "no_anda", error=f"No se bajó el Excel: {type(e).__name__}",
                                       captura=nav.captura(p, "precios-excel"))
    except Cortar:
        pass
    except Exception as e:  # noqa: BLE001
        for k in ui:
            out.setdefault(k, res(k, "no_anda", error=f"En la pantalla: {type(e).__name__}: {str(e)[:200]}",
                                  detalle="Por la API la búsqueda anduvo: puede ser que cambió la pantalla."
                                  if out.get("precios.buscar", {}).get("estado") == "anda" else None))
        out["precios.pantalla"]["captura"] = out["precios.pantalla"].get("captura") or nav.captura(p, "precios")
    finally:
        c.close()
    return list(out.values())


# --------------------------------------------------------------------------- Listas

def paso_listas(ctx: Contexto) -> list[dict]:
    paso = R.paso("listas")
    claves = list(paso.cubre)
    if ctx.tiene("precios.listas"):
        return todas(claves, "no_se_pudo", "falta el permiso precios.listas")
    pl = ctx.plataforma
    out: dict[str, dict] = {}
    items = ctx.estado.get("items_de_la_busqueda") or []
    item = next((i for i in items if i.get("precio") and i.get("url")), None)
    if item is None:
        return todas(claves, "no_se_pudo", "la búsqueda de precios no trajo un producto para seguir")
    nombre = f"{R.PREFIJO} {ctx.hoy:%d/%m} {ctx.sello[-4:]}"
    lid = None
    try:
        t0 = time.monotonic()
        nueva = pl.post("/watchlist", json_={"nombre": nombre})
        if not nueva.ok:
            out["precios.estrella"] = res("precios.estrella", "no_anda", nueva.ms, error=f"{nueva.status}: {nueva.detalle()[:200]}")
            raise Cortar("lista")
        lid = nueva.datos.get("id")
        cuerpo = {k: item.get(k) for k in ("tienda", "sku", "nombre", "url", "precio", "moneda", "sucursal_id",
                                           "sucursal_nombre", "precio_lista") if item.get(k) is not None}
        cuerpo.setdefault("moneda", "$")
        cuerpo["termino_busqueda"] = TERMINO
        a = pl.post(f"/watchlist/{lid}/items", json_=cuerpo)
        out["precios.estrella"] = res("precios.estrella", "anda" if a.ok else "no_anda", _ms(t0),
                                      error=None if a.ok else f"{a.status}: {a.detalle()[:200]}")
        g = pl.get(f"/watchlist/{lid}")
        tiene = g.ok and len((g.datos or {}).get("items") or []) == 1
        avisos = []
        nav = ctx.nav()
        if nav is not None and tiene:
            c = nav.contexto(mundo="tienda_inglesa")
            p = c.new_page()
            try:
                p.goto(nav.web + f"/precios/listas?lista={lid}", wait_until="domcontentloaded", timeout=60000)
                nav.calma(p)
                if nombre not in _texto(p):
                    avisos.append("la lista no se ve en /precios/listas")
            finally:
                c.close()
        out["listas.pantalla"] = res("listas.pantalla", "anda" if tiene and not avisos else "no_anda", g.ms,
                                     error=None if tiene and not avisos else ("; ".join(avisos) or "la lista no trae el producto"))
    except Cortar:
        pass
    finally:
        if lid:
            b = pl.delete(f"/watchlist/{lid}")
            g = pl.get(f"/watchlist/{lid}")
            ok = b.status in (200, 204) and g.status == 404
            out["listas.borrar"] = res("listas.borrar", "anda" if ok else "no_anda", b.ms,
                                       error=None if ok else f"DELETE {b.status}, después GET {g.status}")
            if not ok:
                ctx.estado.setdefault("restos", []).append(f"lista {lid}")
    # La lista fija: el chequeo diario de las 7 corrió hace menos de 26 horas.
    listas = pl.get("/watchlist", params={"livianas": "true"})
    fija = None
    if listas.ok:
        todas_ = listas.datos if isinstance(listas.datos, list) else (listas.datos or {}).get("listas", [])
        fija = next((x for x in todas_ if x.get("nombre") == R.LISTA_FIJA), None)
    if fija is None:
        out["listas.chequeo-diario"] = res("listas.chequeo-diario", "no_se_pudo",
                                           error=f"falta la lista fija «{R.LISTA_FIJA}» de la cuenta de pruebas "
                                                 "(la crea la primera corrida con --preparar)")
    else:
        g = pl.get(f"/watchlist/{fija['id']}")
        fechas = [i.get("ultimo_chequeo") or i.get("ultima_actualizacion") for i in (g.datos or {}).get("items") or []]
        fechas = [f for f in fechas if f]
        if not fechas:
            out["listas.chequeo-diario"] = res("listas.chequeo-diario", "no_se_pudo", error="la lista fija no tiene chequeos todavía")
        else:
            ultima = max(dt.datetime.fromisoformat(f.replace("Z", "+00:00")) for f in fechas)
            horas = (dt.datetime.now(dt.timezone.utc) - ultima).total_seconds() / 3600
            out["listas.chequeo-diario"] = res("listas.chequeo-diario", "anda" if horas < 26 else "no_anda",
                                               detalle=f"último chequeo hace {horas:.0f} h",
                                               error=None if horas < 26 else f"el último chequeo fue hace {horas:.0f} h")
    faltan = [k for k in claves if k not in out]
    return list(out.values()) + todas(faltan, "no_se_pudo", "dependía de un paso anterior que no anduvo")


def crear_lista_fija(ctx: Contexto) -> str:
    """La lista fija de 1 producto de la cuenta de pruebas (para mirar el chequeo diario). Solo con --preparar."""
    pl = ctx.plataforma
    listas = pl.get("/watchlist", params={"livianas": "true"})
    todas_ = listas.datos if isinstance(listas.datos, list) else (listas.datos or {}).get("listas", []) if listas.ok else []
    if any(x.get("nombre") == R.LISTA_FIJA for x in todas_):
        return "La lista fija ya estaba."
    eventos, status, _ = pl.stream("/precios/buscar-vivo-stream", {"q": "yerba 1 kg", "cadenas": "Ta-Ta"})
    item = next((i for e in eventos if e.get("cadena") for i in (e.get("items") or []) if i.get("precio")), None)
    if item is None:
        return "No se pudo crear la lista fija: la búsqueda no trajo un producto."
    nueva = pl.post("/watchlist", json_={"nombre": R.LISTA_FIJA})
    cuerpo = {k: item.get(k) for k in ("tienda", "sku", "nombre", "url", "precio", "moneda", "sucursal_id",
                                       "sucursal_nombre", "precio_lista") if item.get(k) is not None}
    cuerpo.setdefault("moneda", "$")
    cuerpo["termino_busqueda"] = "yerba 1 kg"
    pl.post(f"/watchlist/{nueva.datos['id']}/items", json_=cuerpo)
    pl.pedir("PUT", f"/watchlist/{nueva.datos['id']}/avisos", json_={"avisos": False})
    return f"Lista fija creada con {item.get('nombre')}."


# --------------------------------------------------------------------------- lo de fondo

def paso_fondo(ctx: Contexto) -> list[dict]:
    pl = ctx.plataforma
    out = []

    def simple(clave, ruta, params=None, chequeo=None, permiso=None, sin_permiso=None):
        if permiso and ctx.tiene(permiso):
            out.append(res(clave, "no_se_pudo", error=sin_permiso or f"falta el permiso {permiso}"))
            return None
        r = pl.get(ruta, params=params)
        if not r.ok:
            out.append(res(clave, "no_anda", r.ms, error=f"{ruta} contestó {r.status}: {tapar(r.detalle())[:200]}"))
            return None
        problema = chequeo(r) if chequeo else None
        out.append(res(clave, "no_anda" if problema else "anda", r.ms, error=problema, avisos=_lento(r.ms, 8000)))
        return r

    simple("general.guia", "/guia", chequeo=lambda r: None if r.datos else "la guía vino vacía")
    simple("general.campanita", "/notificaciones/no-leidas/count")
    pl.post("/notificaciones/marcar-todas-leidas")

    def sin_personas(r):
        texto = json.dumps(r.datos, ensure_ascii=False)
        return "trae un mail" if re.search(r"[\w.+-]+@[\w-]+\.", texto) else None

    simple("general.soporte-cadenas", "/soporte/cadenas", chequeo=sin_personas)

    def sin_viejas(r):
        lista = r.datos if isinstance(r.datos, list) else []
        ahora = dt.datetime.now(dt.timezone.utc)
        viejas = [v for v in lista if v.get("created_at") and
                  ahora - dt.datetime.fromisoformat(v["created_at"].replace("Z", "+00:00")) > dt.timedelta(hours=25)]
        return f"hay {len(viejas)} validaciones de más de 24 h: la purga no corrió" if viejas else None

    simple("rrss.purga", "/rrss/validaciones", chequeo=sin_viejas, permiso="rrss.view")

    def corridas_de_ayer(r):
        lista = r.datos if isinstance(r.datos, list) else (r.datos or {}).get("jobs", [])
        propias = [j for j in lista if j.get("status") == "done" and str(j.get("excel_nombre") or "").startswith(
            R.PREFIJO.replace(" ", "-"))]
        ahora = dt.datetime.now(dt.timezone.utc)
        for j in propias:
            creada = j.get("created_at")
            if creada and ahora - dt.datetime.fromisoformat(creada.replace("Z", "+00:00")) > dt.timedelta(hours=25):
                d = pl.get(f"/tools/cenefas/v2/jobs/{j.get('id')}/download")
                if d.status != 410:
                    return f"la corrida de prueba de ayer se baja todavía ({d.status}): la purga no corrió"
                return None
        return None

    simple("cenefas.retencion", "/tools/cenefas/v2/jobs", chequeo=corridas_de_ayer, permiso="cenefas.view")

    def dia_habil(r):
        d = r.datos or {}
        fecha = d.get("fecha")
        if not fecha:
            return "sin fecha"
        dia = dt.date.fromisoformat(fecha[:10])
        habiles = 0
        x = dia
        while x < ctx.hoy:
            x += dt.timedelta(days=1)
            if x.weekday() < 5:
                habiles += 1
        return f"la cotización es del {fecha[:10]}" if habiles > 1 else None

    # La misma clave que mira Buscar precios: humo.py junta los dos resultados (gana el peor).
    simple("precios.cotizacion", "/precios/cotizacion-dolar", chequeo=dia_habil, permiso="precios.search")

    def competencia(r):
        d = r.datos or {}
        if d.get("sin_corrida") and ctx.hoy.weekday() < 5 and dt.datetime.now().hour >= 9 and not ctx.en_seco:
            return "Mi competencia no tiene la corrida de hoy"
        return None

    simple("competencia.pantalla", "/mi-competencia", chequeo=competencia, permiso="mi_competencia.view")

    def auto_sync(r):
        d = r.datos or {}
        return None if d.get("active") is not False else "el auto-sync está apagado"

    simple("medios.auto-sync", "/metrics/auto-sync/status", chequeo=auto_sync, permiso="analytics.view")
    simple("redexpres.locales-asignaciones", "/redexpres/locales",
           chequeo=lambda r: None if len(r.datos or []) >= 50 else f"trae {len(r.datos or [])} locales",
           permiso="redexpres.view")
    simple("productos-ti.ficha-excel", "/fichas/resumen",
           chequeo=lambda r: None if ctx.en_seco or ((r.datos or {}).get("skus") or 0) > 1000 else "la ficha tiene muy pocos SKU",
           permiso="precios.productos_ti")
    if ctx.agente is None:
        out.append(res("competencia.campanas-estado", "no_se_pudo", error="sin la cuenta de agente (VIP_*) en esta corrida"))
    else:
        r = ctx.agente.get("/campanas/estado", params={"fecha": ctx.hoy.isoformat()})
        if ctx.hoy.weekday() >= 5:
            out.append(res("competencia.campanas-estado", "no_se_pudo", error="hoy no hay corrida (fin de semana)"))
        elif r.ok:
            d = r.datos or {}
            bien = d.get("estado") in ("termino", "terminado", "ok", "lista") or d.get("termino")
            out.append(res("competencia.campanas-estado", "anda" if bien else "no_anda", r.ms,
                           detalle=json.dumps(d, ensure_ascii=False)[:300],
                           error=None if bien else "la corrida de campañas de hoy no terminó"))
        else:
            out.append(res("competencia.campanas-estado", "no_anda", r.ms, error=f"{r.status}"))
    return out


# --------------------------------------------------------------------------- la IA del día

def _ia(ctx: Contexto, clave: str, permisos: tuple[str, ...], metodo: str, ruta: str, cuerpo: dict,
        bien, timeout: int = 120) -> dict:
    falta = ctx.tiene(*permisos)
    if falta:
        return res(clave, "no_se_pudo", error=f"falta el permiso {', '.join(falta)}")
    r = ctx.plataforma.pedir(metodo, ruta, json_=cuerpo, timeout=timeout)
    if sin_ia_aca(ctx, r):
        return res(clave, "no_se_pudo", r.ms, error=f"en seco: sin la IA de verdad ({r.status})")
    if not r.ok:
        return res(clave, "no_anda", r.ms, error=f"{r.status}: {tapar(r.detalle())[:300]}")
    problema = bien(r.datos)
    return res(clave, "no_anda" if problema else "anda", r.ms, error=problema, avisos=_lento(r.ms, _umbral(ctx, clave)))


def _texto_de(d) -> str:
    return json.dumps(d, ensure_ascii=False).lower()


def paso_ia_lunes(ctx: Contexto) -> list[dict]:
    return [
        _ia(ctx, "competencia.perfil", ("mi_competencia.view",), "POST", "/mi-competencia/perfil/sugerir",
            {"quien_soy": "Soy comercial de bebidas, sigo Coca-Cola y Pepsi en Ta-Ta y Disco"},
            lambda d: None if "beb" in _texto_de(d) else "no sugirió Bebidas"),
        _ia(ctx, "chats.don-tino", ("ai.don_tino",), "POST", "/chat/message",
            {"message": "¿Cómo cargo una tarea en el calendario?", "history": []},
            lambda d: None if len(str((d or {}).get("reply") or "")) > 40 else "contestó vacío"),
    ]


def paso_ia_martes(ctx: Contexto) -> list[dict]:
    return [
        _ia(ctx, "rrss.ramiro", ("rrss.view",), "POST", "/rrss/ramiro/hablar",
            {"mensaje": "¿Qué revisás de una placa antes de publicarla?", "historial": []},
            lambda d: None if len(_texto_de(d)) > 60 else "contestó vacío"),
        _ia(ctx, "listas.valentina", ("ai.precios", "precios.listas"), "POST", "/precios/valentina/hablar",
            {"pantalla": "listas", "mensaje": "¿Qué listas tengo y qué cambió hoy?", "historial": []},
            lambda d: None if len(_texto_de(d)) > 40 else "contestó vacío"),
    ]


def paso_ia_miercoles(ctx: Contexto) -> list[dict]:
    out = []
    falta = ctx.tiene("ai.cenefas")
    if falta:
        return todas(["convertidor.columnas-ia", "convertidor.mecanica-ia"], "no_se_pudo", "falta el permiso ai.cenefas")
    from openpyxl import Workbook  # noqa: PLC0415

    wb = Workbook()
    ws = wb.active
    ws.append(["CODIGO", "NOMBRE ARTICULO", "PVP OFERTA ESPECIAL"])
    ws.append(["9990001", "YERBA PRUEBA 1KG", 189])
    salida = io.BytesIO()
    wb.save(salida)
    r = ctx.plataforma.post("/tools/cenefas/convertidor/columnas/sugerir-ia",
                            archivos=[("excel", "columnas.xlsx", salida.getvalue(), XLSX)], timeout=120)
    if sin_ia_aca(ctx, r):
        out.append(res("convertidor.columnas-ia", "no_se_pudo", r.ms, error=f"en seco: sin la IA de verdad ({r.status})"))
    else:
        out.append(res("convertidor.columnas-ia", "anda" if r.ok else "no_anda", r.ms,
                       error=None if r.ok else f"{r.status}: {r.detalle()[:200]}", detalle="Sin confirmar (no aprende nada)."))
    out.append(_ia(ctx, "convertidor.mecanica-ia", ("ai.cenefas",), "POST", "/tools/cenefas/convertidor/mecanica/sugerir-ia",
                   {"rows": [{"ofertaDet": "LLEVA 4 PAGA 3 ESPECIAL", "oferta": ""}]},
                   lambda d: None if d else "no propuso nada"))
    return out


def paso_ia_jueves(ctx: Contexto) -> list[dict]:
    items = ctx.estado.get("items_de_la_busqueda") or []
    claves = ["precios.valentina", "precios.solo-este", "precios.comparar-con-tienda"]
    if not items:
        return todas(claves, "no_se_pudo", "la búsqueda de precios no trajo productos")
    pocos = items[:20]
    out = [_ia(ctx, "precios.valentina", ("ai.precios",), "POST", "/precios/ia/consultar",
               {"termino": TERMINO, "items": pocos, "mensaje": "¿Cuál es el más barato?", "cadenas": CADENAS_DE_LA_PRUEBA.split(",")},
               lambda d: None if len(_texto_de(d)) > 40 else "contestó vacío")]
    out.append(_ia(ctx, "precios.solo-este", ("precios.search",), "POST", "/precios/mismo-producto",
                   {"producto": pocos[0], "candidatos": pocos, "cadenas": CADENAS_DE_LA_PRUEBA.split(",")},
                   lambda d: None if d else "no trajo nada", timeout=90))
    out.append(_ia(ctx, "precios.comparar-con-tienda", ("precios.productos_ti",), "POST", "/precios/equivalente-ti",
                   {"nombre": str(pocos[0].get("nombre") or TERMINO)[:400], "codigos": []},
                   lambda d: None, timeout=90))
    return out


# --------------------------------------------------------------------------- limpiar

def paso_limpiar(ctx: Contexto) -> list[dict]:
    """Borra lo que la cuenta dejó con el prefijo de la prueba hace más de 30 minutos (validaciones y listas)."""
    pl = ctx.plataforma
    yo = ctx.yo.get("id")
    ahora = dt.datetime.now(dt.timezone.utc)
    borradas = []
    v = pl.get("/rrss/validaciones")
    for x in (v.datos if v.ok and isinstance(v.datos, list) else []):
        nombre = str(x.get("nombre_mailing") or "")
        creada = x.get("created_at")
        if nombre.startswith(R.PREFIJO.replace(" ", "-")) and x.get("puede_borrar") and creada and \
                ahora - dt.datetime.fromisoformat(creada.replace("Z", "+00:00")) > dt.timedelta(minutes=30):
            if pl.delete(f"/rrss/validaciones/{x['id']}").status in (200, 204, 404):
                borradas.append(f"validación {x['id']}")
    listas = pl.get("/watchlist", params={"livianas": "true"})
    for x in (listas.datos if listas.ok and isinstance(listas.datos, list) else []):
        nombre = str(x.get("nombre") or "")
        if nombre.startswith(R.PREFIJO) and nombre != R.LISTA_FIJA and (x.get("user_id") in (None, yo)):
            if pl.delete(f"/watchlist/{x['id']}").status in (200, 204, 404):
                borradas.append(f"lista {x['id']}")
    ctx.estado["limpieza"] = borradas
    return []


PASOS = {
    "servidor": paso_servidor,
    "entrar": paso_entrar,
    "pantallas": paso_pantallas,
    "link-vencido": paso_link_vencido,
    "rrss-planilla": paso_rrss_planilla,
    "rrss-mailing": paso_rrss_mailing,
    "cenefa-chica": paso_cenefa_chica,
    "convertidor": paso_convertidor,
    "buscar-precios": paso_buscar_precios,
    "listas": paso_listas,
    "fondo": paso_fondo,
    "ia-lunes": paso_ia_lunes,
    "ia-martes": paso_ia_martes,
    "ia-miercoles": paso_ia_miercoles,
    "ia-jueves": paso_ia_jueves,
    "limpiar": paso_limpiar,
}
