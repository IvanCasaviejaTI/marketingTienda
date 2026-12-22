#!/usr/bin/env python3
"""Lo que el Escuadrón aprende de la plataforma: las señales y la memoria (15/12/2026).

Valentina, Lucía y Ramiro trabajan con la API dentro de Core Tienda (Precios,
Finanzas, Cenefas y el Convertidor, Redes Sociales). Lo que la gente corrige de
eso queda como señal; acá se bajan, se anotan las lecciones en la memoria de
cada uno y se marcan como revisadas. Usa la cuenta de agente de Valentina
(la de sus rutinas): las credenciales las pone la rutina, no van en el repo.

    export VIP_API=https://core-tienda-api.onrender.com/api/v1
    export VIP_EMAIL=...  VIP_CLAVE=...

    python3 aprender.py resumen                                   # cuántas señales sin revisar tiene cada uno
    python3 aprender.py senales lucia --ambito cenefas            # las señales sin revisar (JSON)
    python3 aprender.py memoria lucia --ambito cenefas            # lo que ya aprendió (JSON)
    python3 aprender.py anotar lucia --ambito cenefas --tema "..." --texto "..." --fuente "3 correcciones del 15/12"
    python3 aprender.py retirar lucia 12                          # una nota que dejó de valer
    python3 aprender.py revisadas lucia 31 32 33                  # señales ya revisadas

Sin dependencias: solo la biblioteca estándar.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

API = os.environ.get("VIP_API", "https://core-tienda-api.onrender.com/api/v1").rstrip("/")
AMBITOS = {"valentina": ("precios", "finanzas", "campanas"), "lucia": ("cenefas",), "ramiro": ("rrss",)}
_token: str | None = None


def _pedir(metodo: str, ruta: str, cuerpo=None, timeout: int = 120, intentos: int = 3):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(API + ruta, data=datos, method=metodo)
    req.add_header("User-Agent", "escuadron-lechuza-aprender")
    if datos is not None:
        req.add_header("Content-Type", "application/json")
    if _token:
        req.add_header("Authorization", f"Bearer {_token}")
    for intento in range(intentos):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                contenido = r.read()
                return json.loads(contenido) if contenido else {}
        except urllib.error.HTTPError as e:
            texto = e.read().decode(errors="replace")[:300]
            if e.code >= 500 and intento < intentos - 1:
                continue
            raise SystemExit(f"La plataforma respondió {e.code} en {ruta}: {texto}")
        except urllib.error.URLError as e:
            if intento < intentos - 1:
                continue
            raise SystemExit(f"No llegué a la plataforma ({e.reason}).")
    return {}


def _entrar() -> None:
    global _token
    email, clave = os.environ.get("VIP_EMAIL"), os.environ.get("VIP_CLAVE")
    if not email or not clave:
        raise SystemExit("Faltan VIP_EMAIL y VIP_CLAVE (están en las instrucciones de la rutina).")
    _token = _pedir("POST", "/auth/login", {"email": email, "password": clave}).get("access_token")
    if not _token:
        raise SystemExit("La plataforma no devolvió la sesión.")


def _agente(nombre: str) -> str:
    if nombre not in AMBITOS:
        raise SystemExit(f"Agente desconocido: {nombre}. Son: {', '.join(AMBITOS)}.")
    return nombre


def main(argv: list[str]) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="orden", required=True)
    sub.add_parser("resumen")
    s = sub.add_parser("senales"); s.add_argument("agente"); s.add_argument("--ambito")
    m = sub.add_parser("memoria"); m.add_argument("agente"); m.add_argument("--ambito", required=True)
    a = sub.add_parser("anotar"); a.add_argument("agente"); a.add_argument("--ambito", required=True)
    a.add_argument("--tema", required=True); a.add_argument("--texto", required=True); a.add_argument("--fuente", default="")
    r = sub.add_parser("retirar"); r.add_argument("agente"); r.add_argument("id", type=int)
    v = sub.add_parser("revisadas"); v.add_argument("agente"); v.add_argument("ids", type=int, nargs="+")
    args = p.parse_args(argv)
    _entrar()

    if args.orden == "resumen":
        total = 0
        for agente in AMBITOS:
            senales = _pedir("GET", f"/agentes/{agente}/senales?pendientes=true&limite=500")
            por_ambito: dict[str, int] = {}
            for x in senales:
                por_ambito[x["ambito"]] = por_ambito.get(x["ambito"], 0) + 1
            total += len(senales)
            detalle = ", ".join(f"{k} {n}" for k, n in sorted(por_ambito.items())) or "nada"
            print(f"{agente}: {len(senales)} sin revisar ({detalle})")
        print(f"total: {total}")
    elif args.orden == "senales":
        ruta = f"/agentes/{_agente(args.agente)}/senales?pendientes=true&limite=500"
        if args.ambito:
            ruta += f"&ambito={args.ambito}"
        print(json.dumps(_pedir("GET", ruta), ensure_ascii=False, indent=1))
    elif args.orden == "memoria":
        print(json.dumps(_pedir("GET", f"/agentes/{_agente(args.agente)}/memoria?ambito={args.ambito}"),
                         ensure_ascii=False, indent=1))
    elif args.orden == "anotar":
        nota = _pedir("POST", f"/agentes/{_agente(args.agente)}/memoria",
                      {"ambito": args.ambito, "tema": args.tema, "texto": args.texto, "fuente": args.fuente})
        print(f"Anotada la nota {nota.get('id')}: {nota.get('tema')}")
    elif args.orden == "retirar":
        _pedir("POST", f"/agentes/{_agente(args.agente)}/memoria/{args.id}/retirar")
        print(f"Retirada la nota {args.id}.")
    elif args.orden == "revisadas":
        r = _pedir("POST", f"/agentes/{_agente(args.agente)}/senales/revisadas", {"ids": args.ids})
        print(f"Revisadas: {r.get('revisadas', 0)}.")
        # Las que la persona cambió mientras se leían (una marca de RRSS): la nueva llega la próxima vuelta.
        if r.get("ya_no_estan"):
            print("Ya no están (la persona las cambió mientras las leías): "
                  + " ".join(str(i) for i in r["ya_no_estan"]) + ". Si sacaste una nota de alguna, revisala.")


if __name__ == "__main__":
    main(sys.argv[1:])
