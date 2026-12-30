#!/usr/bin/env python3
"""La rutina de Mini Fer y la plataforma: la bandeja, la memoria y lo que sabe Don Tino.

Mini Fer (Ivan, 30/12/2026) es el asistente personal de una persona de Core Tienda. La plataforma no llama a ninguna
IA: guarda lo que ella escribe y muestra lo que deja esta rutina. La rutina entra con la cuenta de agente de siempre
(clave fija, escuadron.contar). Las credenciales las exporta la rutina; no van en el repo (es público).

    export MINI_FER_API=https://core-tienda-api.onrender.com/api/v1
    export MINI_FER_EMAIL=...  MINI_FER_CLAVE=...

    python3 mini_fer_api.py pendiente                    # para quién hay algo (JSON). Sale con 4 si no hay /mini-fer
    python3 mini_fer_api.py hay                          # sale con 0 si hay algo que hacer (para la espera con until)
    python3 mini_fer_api.py trabajo 12                   # lo pendiente, la conversación, lo aprobado y la memoria
    python3 mini_fer_api.py contexto 12                  # la guía de la plataforma (la de Don Tino) y sus consultas
    python3 mini_fer_api.py consultar 12 calendario_tareas --entrada '{"responsable": "yo", "periodo": "hoy"}'
    python3 mini_fer_api.py dejar 12 respuesta --texto-de r.md [--responde-a 40,41] [--fuentes f.json]
    python3 mini_fer_api.py dejar 12 resumen --correo-id AAMk.. --de "Ana <ana@x.uy>" --asunto ".." --texto ".." \\
        --importancia alta --recibido 2026-12-30T10:05:00-03:00
    python3 mini_fer_api.py dejar 12 borrador --texto-de b.txt [--responde-a 55] [--correo-id AAMk..] \\
        [--para a@x.uy,b@y.uy] [--cc ..] [--asunto ..] [--a-todos] [--adjuntos "la planilla de precios"]
    python3 mini_fer_api.py resultado 60 enviado|en_borradores|fallo [--nota "te lo dejé en Borradores: adjuntá X"]
    python3 mini_fer_api.py aprender 12 --tipo estilo --texto "Le gusta que le escriba corto, con viñetas."
    python3 mini_fer_api.py corregir 12 7 --texto "..." [--tipo ..]
    python3 mini_fer_api.py olvidar 12 7

`--texto-de` lee el texto de un archivo (mejor que `--texto` para lo largo o con comillas). El token se guarda en
MINI_FER_TOKEN (por defecto /tmp/mini_fer_token) para no entrar de nuevo en cada comando.

Sin dependencias: solo la biblioteca estándar.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = os.environ.get("MINI_FER_API", "https://core-tienda-api.onrender.com/api/v1").rstrip("/")
TOKEN = Path(os.environ.get("MINI_FER_TOKEN", "/tmp/mini_fer_token"))
SIN_MINI_FER = 4
_token: str | None = None


class NoEsta(Exception):
    """La plataforma contestó 404."""


def _pedir(metodo: str, ruta: str, cuerpo=None, timeout: int = 120, intentos: int = 3, reintentar_sesion: bool = True):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    for intento in range(intentos):
        req = urllib.request.Request(API + ruta, data=datos, method=metodo)
        req.add_header("User-Agent", "rutina-mini-fer")
        if datos is not None:
            req.add_header("Content-Type", "application/json")
        if _token:
            req.add_header("Authorization", f"Bearer {_token}")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                contenido = r.read()
                return json.loads(contenido) if contenido else {}
        except urllib.error.HTTPError as e:
            texto = e.read().decode(errors="replace")[:400]
            if e.code == 401 and reintentar_sesion and ruta != "/auth/login":
                entrar(forzar=True)
                return _pedir(metodo, ruta, cuerpo, timeout, intentos, reintentar_sesion=False)
            if e.code == 404:
                raise NoEsta(texto)
            if e.code >= 500 and intento < intentos - 1:
                continue
            raise SystemExit(f"La plataforma respondió {e.code} en {metodo} {ruta}: {texto}")
        except urllib.error.URLError as e:
            if intento < intentos - 1:
                continue
            raise SystemExit(f"No se pudo llegar a la plataforma ({API}): {e.reason}.")
    raise SystemExit(f"No se pudo hacer {metodo} {ruta}.")


def entrar(forzar: bool = False) -> None:
    global _token
    if not forzar and TOKEN.exists():
        _token = TOKEN.read_text(encoding="utf-8").strip() or None
        if _token:
            return
    email, clave = os.environ.get("MINI_FER_EMAIL"), os.environ.get("MINI_FER_CLAVE")
    if not email or not clave:
        raise SystemExit("Faltan MINI_FER_EMAIL y MINI_FER_CLAVE (las exporta la rutina).")
    _token = None
    r = _pedir("POST", "/auth/login", {"email": email, "password": clave}, timeout=120, reintentar_sesion=False)
    _token = r.get("access_token")
    if not _token:
        raise SystemExit(f"No se pudo entrar a Core Tienda: {str(r)[:200]}")
    try:
        TOKEN.write_text(_token, encoding="utf-8")
        TOKEN.chmod(0o600)
    except OSError:
        pass


def _imprimir(datos) -> None:
    print(json.dumps(datos, ensure_ascii=False, indent=1))


def _texto(args) -> str:
    if getattr(args, "texto_de", None):
        return Path(args.texto_de).read_text(encoding="utf-8")
    return args.texto or ""


def _lista(valor: str | None) -> list[str]:
    return [x.strip() for x in (valor or "").split(",") if x.strip()]


def _ids(valor: str | None) -> list[int]:
    return [int(x) for x in _lista(valor)]


def pendiente() -> dict:
    try:
        return _pedir("GET", "/mini-fer/agente/pendiente")
    except NoEsta:
        print("La plataforma todavía no tiene /mini-fer: termino sin hacer nada.", file=sys.stderr)
        raise SystemExit(SIN_MINI_FER)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="La rutina de Mini Fer y Core Tienda")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pendiente")
    sub.add_parser("hay")
    for nombre in ("trabajo", "contexto"):
        sub.add_parser(nombre).add_argument("persona", type=int)
    c = sub.add_parser("consultar")
    c.add_argument("persona", type=int)
    c.add_argument("herramienta")
    c.add_argument("--entrada", default="{}", help="JSON con lo que pide la consulta")
    d = sub.add_parser("dejar")
    d.add_argument("persona", type=int)
    d.add_argument("tipo", choices=("respuesta", "resumen", "borrador"))
    d.add_argument("--texto")
    d.add_argument("--texto-de")
    d.add_argument("--responde-a", help="ids separados por coma (respuesta: mensajes; borrador: el resumen)")
    d.add_argument("--fuentes", help="archivo JSON con [{titulo, url}]")
    d.add_argument("--correo-id", default="")
    d.add_argument("--de", default="")
    d.add_argument("--asunto", default="")
    d.add_argument("--importancia", default="", choices=("", "alta", "media", "baja"))
    d.add_argument("--recibido")
    d.add_argument("--para")
    d.add_argument("--cc")
    d.add_argument("--a-todos", action="store_true")
    d.add_argument("--adjuntos", default="")
    r = sub.add_parser("resultado")
    r.add_argument("item", type=int)
    r.add_argument("resultado", choices=("enviado", "en_borradores", "fallo"))
    r.add_argument("--nota", default="")
    a = sub.add_parser("aprender")
    a.add_argument("persona", type=int)
    a.add_argument("--tipo", default="dato")
    a.add_argument("--texto", required=True)
    co = sub.add_parser("corregir")
    co.add_argument("persona", type=int)
    co.add_argument("recuerdo", type=int)
    co.add_argument("--texto")
    co.add_argument("--tipo")
    o = sub.add_parser("olvidar")
    o.add_argument("persona", type=int)
    o.add_argument("recuerdo", type=int)
    args = ap.parse_args(argv)

    entrar()
    try:
        if args.cmd == "pendiente":
            _imprimir(pendiente())
        elif args.cmd == "hay":
            p = pendiente()
            if not p.get("hayTrabajo"):
                raise SystemExit(1)
            print("hay")
        elif args.cmd in ("trabajo", "contexto"):
            _imprimir(_pedir("GET", f"/mini-fer/agente/{args.persona}/{args.cmd}"))
        elif args.cmd == "consultar":
            _imprimir(_pedir("POST", f"/mini-fer/agente/{args.persona}/consultar",
                             {"herramienta": args.herramienta, "entrada": json.loads(args.entrada)}, timeout=180))
        elif args.cmd == "dejar":
            cuerpo = {"tipo": args.tipo, "texto": _texto(args), "respondeA": _ids(args.responde_a),
                      "correoId": args.correo_id, "de": args.de, "asunto": args.asunto, "importancia": args.importancia,
                      "para": _lista(args.para), "cc": _lista(args.cc), "aTodos": args.a_todos, "adjuntos": args.adjuntos}
            if args.recibido:
                cuerpo["recibido"] = args.recibido
            if args.fuentes:
                cuerpo["fuentes"] = json.loads(Path(args.fuentes).read_text(encoding="utf-8"))
            _imprimir(_pedir("POST", f"/mini-fer/agente/{args.persona}/items", cuerpo))
        elif args.cmd == "resultado":
            _imprimir(_pedir("POST", f"/mini-fer/agente/items/{args.item}/resultado",
                             {"resultado": args.resultado, "nota": args.nota}))
        elif args.cmd == "aprender":
            _imprimir(_pedir("POST", f"/mini-fer/agente/{args.persona}/memoria", {"tipo": args.tipo, "texto": args.texto}))
        elif args.cmd == "corregir":
            cambio = {k: v for k, v in (("texto", args.texto), ("tipo", args.tipo)) if v}
            _imprimir(_pedir("PATCH", f"/mini-fer/agente/{args.persona}/memoria/{args.recuerdo}", cambio))
        elif args.cmd == "olvidar":
            _imprimir(_pedir("DELETE", f"/mini-fer/agente/{args.persona}/memoria/{args.recuerdo}"))
    except NoEsta as e:
        raise SystemExit(f"La plataforma respondió 404: {e}")


if __name__ == "__main__":
    main()
