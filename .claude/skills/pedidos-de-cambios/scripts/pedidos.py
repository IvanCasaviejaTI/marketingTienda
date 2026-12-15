#!/usr/bin/env python3
"""Los pedidos de cambios de la pizarra de la oficina (15/12/2026).

Un admin le pide un cambio a un agente en su chat de Core Tienda y queda en la pizarra. Acá la
rutina de Valentina (con su cuenta de agente) los lee, les pone el plan del Escuadrón y les cambia
el estado. Las credenciales las pone la rutina, no van en el repo.

    export VIP_API=https://core-tienda-api.onrender.com/api/v1
    export VIP_EMAIL=...  VIP_CLAVE=...

    python3 pedidos.py lista                          # los pedidos de cambios abiertos, por estado (JSON)
    python3 pedidos.py plan 12 --archivo plan.md       # le pone el plan y lo pasa a «plan listo» (avisa a quien lo pidió)
    python3 pedidos.py estado 12 en_curso              # lo construye la noche
    python3 pedidos.py estado 12 para_ivan --pr https://github.com/IvanCasaviejaTI/marketingTienda/pull/210
    python3 pedidos.py estado 12 hecho                 # (o descartado)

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

API = os.environ.get("VIP_API", "https://core-tienda-api.onrender.com/api/v1").rstrip("/")
ABIERTOS = ("anotado", "plan_listo", "aprobado", "en_curso", "para_ivan")
_token: str | None = None


def _pedir(metodo: str, ruta: str, cuerpo=None, timeout: int = 120):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(API + ruta, data=datos, method=metodo)
    req.add_header("User-Agent", "escuadron-lechuza-pedidos")
    if datos is not None:
        req.add_header("Content-Type", "application/json")
    if _token:
        req.add_header("Authorization", f"Bearer {_token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            contenido = r.read()
            return json.loads(contenido) if contenido else {}
    except urllib.error.HTTPError as e:
        raise SystemExit(f"La plataforma respondió {e.code} en {ruta}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        raise SystemExit(f"No llegué a la plataforma ({e.reason}).")


def _entrar() -> None:
    global _token
    email, clave = os.environ.get("VIP_EMAIL"), os.environ.get("VIP_CLAVE")
    if not email or not clave:
        raise SystemExit("Faltan VIP_EMAIL y VIP_CLAVE (están en las instrucciones de la rutina).")
    _token = _pedir("POST", "/auth/login", {"email": email, "password": clave}).get("access_token")


def main(argv: list[str]) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="orden", required=True)
    sub.add_parser("lista")
    pl = sub.add_parser("plan"); pl.add_argument("id", type=int)
    g = pl.add_mutually_exclusive_group(required=True); g.add_argument("--texto"); g.add_argument("--archivo")
    e = sub.add_parser("estado"); e.add_argument("id", type=int)
    e.add_argument("estado", choices=("en_curso", "para_ivan", "hecho", "descartado", "anotado"))
    e.add_argument("--pr")
    args = p.parse_args(argv)
    _entrar()
    if args.orden == "lista":
        pedidos = [x for x in _pedir("GET", "/escuadron/pizarra").get("pedido", [])
                   if x.get("es_pedido_de_cambio") and x.get("estado") in ABIERTOS]
        por_estado: dict[str, list] = {}
        for x in pedidos:
            por_estado.setdefault(x["estado"], []).append(
                {k: x.get(k) for k in ("id", "titulo", "detalle", "agente", "pantalla", "plan", "respuesta", "pr")})
        print(json.dumps(por_estado, ensure_ascii=False, indent=1))
    elif args.orden == "plan":
        texto = args.texto if args.texto is not None else Path(args.archivo).read_text(encoding="utf-8")
        r = _pedir("PATCH", f"/escuadron/pizarra/{args.id}", {"plan": texto.strip(), "estado": "plan_listo"})
        print(f"Plan puesto en el pedido {r.get('id')}: le llega a quien lo pidió.")
    elif args.orden == "estado":
        cuerpo = {"estado": args.estado}
        if args.pr:
            cuerpo["pr"] = args.pr
        r = _pedir("PATCH", f"/escuadron/pizarra/{args.id}", cuerpo)
        print(f"Pedido {r.get('id')}: {r.get('estado')}.")


if __name__ == "__main__":
    main(sys.argv[1:])
