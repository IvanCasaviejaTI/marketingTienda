#!/usr/bin/env python3
"""Conectar el Drive del Escuadrón, una sola vez: un link, entrar con la cuenta del Escuadrón y «Permitir».

Ivan (29/12/2026): los Excel de precios de cada lunes van al Drive de la casilla de Gmail del Escuadrón (15 GB).
Para que la plataforma suba ahí, la cuenta del Escuadrón le da un permiso a Google una vez. Es `drive.file`: la
plataforma ve y toca solo lo que subió ella (la carpeta «Precios de la competencia»), nada más del Drive ni del
Gmail de la casilla.

    python scripts/autorizar_drive.py --cliente "C:/Users/…/Downloads/client_secret_….json" [--a-render]

1. Imprime el link. Quien tiene la cuenta del Escuadrón lo abre EN ESTA PC, entra con esa cuenta y toca
   «Permitir» (dejando tildado lo del Drive).
2. Google vuelve a http://localhost:8765/: el script lo recibe, canjea el código por el permiso duradero (el
   refresh token) y prueba que anda: dice de qué cuenta es el Drive y cuánto lugar le queda. Si se conoce la
   cuenta del Escuadrón (--cuenta, DRIVE_ESCUADRON_CUENTA o SMTP_USER) y se entró con otra, no guarda nada.
3. Lo guarda en un archivo de esta PC, fuera del repo (drive_escuadron.CREDENCIALES): con eso ya anda
   subir_a_drive.py. Con --a-render lo carga además en Render (DRIVE_ESCUADRON_REFRESH_TOKEN,
   DRIVE_ESCUADRON_CLIENT_ID y DRIVE_ESCUADRON_CLIENT_SECRET) con la API de Render (RENDER_API_KEY y
   RENDER_SERVICE_ID en el entorno): la plataforma lo usa desde el próximo deploy. Nunca imprime el permiso ni las
   claves.

Si el link se abrió en otro aparato (el celular), Google vuelve a una página que no carga («localhost»): copiá la
dirección entera de esa página y pasala con --codigo, dentro de los 10 minutos:

    python scripts/autorizar_drive.py --codigo "http://localhost:8765/?state=…&code=…" [--a-render]

Para cargar en Render un permiso que ya está en esta PC, sin volver a pedirlo:

    python scripts/autorizar_drive.py --solo-render

El cliente OAuth: el JSON que se baja de la consola de Google Cloud (APIs y servicios → Credenciales → el cliente
→ Descargar JSON) o DRIVE_ESCUADRON_CLIENT_ID y DRIVE_ESCUADRON_CLIENT_SECRET (si no, GOOGLE_CLIENT_ID y
GOOGLE_CLIENT_SECRET, los de GA4) en el entorno. Si el cliente es de tipo «Aplicación web», en la consola tiene que
estar http://localhost:8765/ entre los URI de redireccionamiento autorizados; si es «App de escritorio», no hace
falta. El proyecto de ese cliente tiene que tener habilitada la Google Drive API y la pantalla de consentimiento
«En producción» (en «Prueba», Google vence el permiso a los 7 días).

Solo biblioteca estándar y requests (está en requirements.txt).
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import time
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import drive_escuadron as de  # noqa: E402

PUERTO = 8765
ESPERA_S = 600   # Google da 10 minutos para canjear el código
RENDER_API = "https://api.render.com/v1"


# --------------------------------------------------------------------------- puras

def cliente_de_json(d: dict) -> tuple[str, str] | None:
    """El client_id y el client_secret del JSON que baja la consola de Google («installed» o «web»). Pura."""
    for c in (d.get("installed"), d.get("web"), d):
        if isinstance(c, dict) and c.get("client_id") and c.get("client_secret"):
            return c["client_id"], c["client_secret"]
    return None


def cliente_del_entorno(env) -> tuple[str, str] | None:
    cid = env.get("DRIVE_ESCUADRON_CLIENT_ID") or env.get("GOOGLE_CLIENT_ID")
    secreto = env.get("DRIVE_ESCUADRON_CLIENT_SECRET") or env.get("GOOGLE_CLIENT_SECRET")
    return (cid, secreto) if cid and secreto else None


def link_de_permiso(client_id: str, redirect: str, state: str, cuenta: str | None = None) -> str:
    """El link que abre la cuenta del Escuadrón: pide drive.file, el permiso duradero (offline) y que Google lo
    vuelva a preguntar (consent: así manda siempre el refresh token). Pura."""
    params = {"client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": de.SCOPE,
              "access_type": "offline", "prompt": "consent", "state": state}
    if cuenta:
        params["login_hint"] = cuenta
    return f"{de.AUTH_URL}?{urlencode(params)}"


def codigo_de(texto: str, state: str | None) -> str:
    """El código de lo que volvió del navegador: la dirección entera (con su state, que tiene que ser el de este
    pedido) o el código solo. Pura."""
    texto = (texto or "").strip()
    if "code=" in texto or "error=" in texto:
        qs = parse_qs(urlparse(texto).query)
        if qs.get("error"):
            raise SystemExit(f"Google dijo «{qs['error'][0]}»: ¿se tocó «Cancelar»? Volvé a correr el script.")
        if state and (qs.get("state") or [None])[0] != state:
            raise SystemExit("Esa dirección no es de este pedido (el state no coincide): volvé a correr el script "
                             "sin --codigo y usá el link nuevo.")
        return qs["code"][0]
    if not texto:
        raise SystemExit("Falta el código.")
    return texto


def variables_para_render(cred: dict) -> dict:
    """Lo que va a Render: el permiso y el cliente con el que se pidió (un permiso solo anda con su cliente). Pura."""
    return {"DRIVE_ESCUADRON_REFRESH_TOKEN": cred["refresh_token"],
            "DRIVE_ESCUADRON_CLIENT_ID": cred["client_id"],
            "DRIVE_ESCUADRON_CLIENT_SECRET": cred["client_secret"]}


def cuenta_esperada(arg: str | None, env) -> str | None:
    return arg or env.get("DRIVE_ESCUADRON_CUENTA") or env.get("SMTP_USER") or None


# --------------------------------------------------------------------------- con red

def _sesion():
    import requests  # noqa: PLC0415
    return requests.Session()


def canjear(codigo: str, client_id: str, client_secret: str, redirect: str, sesion=None) -> dict:
    """El código por el permiso duradero. Revisa que venga el refresh token y que incluya drive.file."""
    sesion = sesion or _sesion()
    r = sesion.post(de.TOKEN_URL, timeout=30, data={"code": codigo, "client_id": client_id,
                                                    "client_secret": client_secret, "redirect_uri": redirect,
                                                    "grant_type": "authorization_code"})
    if r.status_code != 200:
        raise SystemExit(f"Google no dio el permiso ({r.status_code} {de._motivo(r)}). Si dice «invalid_grant», el "
                         "código venció o ya se usó: volvé a correr el script. Si dice «redirect_uri_mismatch», "
                         "falta el URI de redireccionamiento en la consola de Google Cloud.")
    d = r.json()
    if not d.get("refresh_token"):
        raise SystemExit("Google no mandó el permiso duradero (refresh token). Volvé a correr el script.")
    if de.SCOPE not in str(d.get("scope") or "").split():
        raise SystemExit("El permiso no incluye el Drive: en la pantalla de Google hay que dejar tildado lo de "
                         "«archivos de Google Drive que usás con esta app». Volvé a correr el script.")
    return d


def esperar_codigo(redirect: str, state: str, espera: float = ESPERA_S) -> str:
    """Escucha en esta PC (el localhost del redirect) hasta que Google vuelve con el código."""
    u = urlparse(redirect)
    host = "127.0.0.1" if u.hostname in (None, "localhost") else u.hostname
    recibido: dict = {}

    class Vuelta(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            qs = parse_qs(urlparse(self.path).query)
            if "code" not in qs and "error" not in qs:  # el favicon y cosas así
                self.send_response(404)
                self.end_headers()
                return
            recibido.update({k: v[0] for k, v in qs.items()})
            ok = "code" in qs and (qs.get("state") or [""])[0] == state
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            texto = ("Listo: el Drive del Escuadrón quedó autorizado. Ya podés cerrar esta pestaña." if ok else
                     "No se pudo: mirá la terminal.")
            self.wfile.write(f"<!doctype html><meta charset='utf-8'><h2>{texto}</h2>".encode("utf-8"))

        def log_message(self, *_):  # sin ruido en la terminal (y sin el código)
            pass

    servidor = HTTPServer((host, u.port or 80), Vuelta)
    servidor.timeout = 2
    fin = time.monotonic() + espera
    try:
        while not recibido and time.monotonic() < fin:
            servidor.handle_request()
    finally:
        servidor.server_close()
    if not recibido:
        raise SystemExit("Pasaron 10 minutos sin respuesta de Google. Volvé a correr el script (o, si el link se "
                         "abrió en otro aparato, usá --codigo con la dirección a la que volvió).")
    return codigo_de("http://localhost/?" + urlencode(recibido), state)


def cargar_en_render(cred: dict, api_key: str, servicio: str, sesion=None) -> list[str]:
    """Carga (o pisa) las tres variables en el servicio de Render, de a una. No despliega: se aplican con el
    próximo deploy. Nunca imprime los valores."""
    sesion = sesion or _sesion()
    cargadas = []
    for clave, valor in variables_para_render(cred).items():
        r = sesion.put(f"{RENDER_API}/services/{servicio}/env-vars/{clave}", timeout=30, json={"value": valor},
                       headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"})
        if r.status_code not in (200, 201):
            raise SystemExit(f"Render no aceptó {clave} (contestó {r.status_code}). El permiso quedó en esta PC: "
                             "probá de nuevo con --solo-render.")
        cargadas.append(clave)
    return cargadas


def guardar(cred: dict, ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(cred, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.name == "posix":
        os.chmod(ruta, 0o600)


def _a_render(cred: dict) -> int:
    api_key, servicio = os.environ.get("RENDER_API_KEY"), os.environ.get("RENDER_SERVICE_ID")
    if not api_key or not servicio:
        print("Para cargarlo en Render faltan RENDER_API_KEY y RENDER_SERVICE_ID en el entorno.")
        return 4
    cargadas = cargar_en_render(cred, api_key, servicio)
    print(f"Cargado en Render: {', '.join(cargadas)}. La plataforma lo usa desde el próximo deploy.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Conectar el Drive del Escuadrón (una vez)")
    ap.add_argument("--cliente", help="el JSON del cliente OAuth que baja la consola de Google Cloud")
    ap.add_argument("--puerto", type=int, default=PUERTO, help=f"el de http://localhost:<puerto>/ ({PUERTO})")
    ap.add_argument("--codigo", help="la dirección entera a la que volvió el navegador (si se abrió en otro aparato)")
    ap.add_argument("--link", action="store_true", help="solo imprimir el link (después, --codigo)")
    ap.add_argument("--cuenta", help="el mail de la casilla del Escuadrón (si se entra con otra, no se guarda nada)")
    ap.add_argument("--credenciales", default=str(de.CREDENCIALES), help="dónde queda el permiso en esta PC")
    ap.add_argument("--a-render", action="store_true", help="cargarlo además en Render (RENDER_API_KEY y "
                                                            "RENDER_SERVICE_ID en el entorno)")
    ap.add_argument("--solo-render", action="store_true", help="cargar en Render el permiso que ya está en esta PC")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    ruta = Path(a.credenciales)
    pendiente = ruta.with_name(ruta.stem + ".pendiente.json")

    if a.solo_render:
        cred = de.credenciales(ruta, env={})
        if not cred:
            print(f"No hay permiso guardado en {ruta}: corré el script sin --solo-render.")
            return 3
        return _a_render(cred)

    if a.codigo:  # lo pedido antes (con --link o con el link de una corrida que no recibió la vuelta)
        p = de._leer_archivo(pendiente)
        if not p.get("client_id"):
            print("No hay un pedido abierto en esta PC: corré el script sin --codigo para tener el link.")
            return 3
        client_id, client_secret, redirect, state = p["client_id"], p["client_secret"], p["redirect"], p["state"]
        codigo = codigo_de(a.codigo, state)
    else:
        if a.cliente:
            try:
                par = cliente_de_json(json.loads(Path(a.cliente).read_text(encoding="utf-8")))
            except (OSError, ValueError):
                par = None
        else:
            par = cliente_del_entorno(os.environ)
        if not par:
            print("Falta el cliente OAuth: pasá --cliente con el JSON que baja la consola de Google Cloud, o poné "
                  "DRIVE_ESCUADRON_CLIENT_ID y DRIVE_ESCUADRON_CLIENT_SECRET en el entorno.")
            return 2
        client_id, client_secret = par
        redirect = f"http://localhost:{a.puerto}/"
        state = secrets.token_urlsafe(24)
        guardar({"client_id": client_id, "client_secret": client_secret, "redirect": redirect, "state": state},
                pendiente)
        print("Abrí este link en esta PC, entrá con la cuenta del Escuadrón y tocá «Permitir» (dejando tildado lo "
              "del Drive):\n")
        print(link_de_permiso(client_id, redirect, state, cuenta_esperada(a.cuenta, os.environ)))
        print()
        if a.link:
            print("Cuando vuelva (aunque la página no cargue), pasá la dirección con --codigo.")
            return 0
        print(f"Esperando la vuelta en {redirect} (10 minutos)…", flush=True)
        codigo = esperar_codigo(redirect, state)

    d = canjear(codigo, client_id, client_secret, redirect)
    cred = {"client_id": client_id, "client_secret": client_secret, "refresh_token": d["refresh_token"]}
    try:
        espacio = de.Drive(**cred).espacio(estricto=True) or {}
    except de.ErrorDeDrive as e:
        print(f"Google dio el permiso, pero Drive no contesta ({e}). Si dice «accessNotConfigured», falta habilitar "
              "la Google Drive API en el proyecto del cliente (consola de Google Cloud → APIs y servicios → "
              "Biblioteca). No se guardó nada: volvé a correr el script después.")
        return 6
    esperada = cuenta_esperada(a.cuenta, os.environ)
    if esperada and espacio.get("cuenta") and espacio["cuenta"].lower() != esperada.lower():
        print(f"Se entró con {espacio['cuenta']}, no con la cuenta del Escuadrón: no se guardó nada. Volvé a correr "
              "el script y entrá con la del Escuadrón.")
        return 5
    guardar({**cred, "cuenta": espacio.get("cuenta"), "autorizado": date.today().isoformat()}, ruta)
    pendiente.unlink(missing_ok=True)
    lugar = ""
    if espacio.get("total_gb"):
        lugar = f" ({round(espacio['total_gb'] - espacio['usado_gb'], 1)} GB libres de {espacio['total_gb']})"
    print(f"Listo: el Drive de {espacio.get('cuenta') or 'la cuenta'} quedó conectado{lugar}. El permiso quedó en "
          f"{ruta} (no lo subas a ningún lado).")
    return _a_render(cred) if a.a_render else 0


if __name__ == "__main__":
    raise SystemExit(main())
