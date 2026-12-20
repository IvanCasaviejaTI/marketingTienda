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
    python3 pedidos.py decisiones                     # lo que Ivan decidió en la pizarra y falta hacer (JSON)
    python3 pedidos.py contar sofia "Armando el plan del pedido #12" --minutos 30   # que se vea en la oficina
    python3 pedidos.py decidido 12 --resultado hecha --estado hecho --nota "Publicado: ya está en la plataforma."
    python3 pedidos.py decidido 12 --resultado no_se_pudo --nota "No se publicó: hay pruebas en rojo."

Los pedidos que llegan por mail (20/12/2026), con el id del mail que da `correo.py leer` y la casilla que
lo recibió (CORREO_RESPONDER_A de la rutina):

    python3 pedidos.py anotar-de-correo --agente valentina --de <mail de quien escribió> --titulo "..."
        --archivo que_pide.md [--por-que "..."] [--pantalla /clientes-vip] --correo-id <id> --casilla <casilla>
    python3 pedidos.py responder-por-correo 12 --de <mail de quien contestó> --ok
    python3 pedidos.py responder-por-correo 12 --de <mail de quien contestó> --cambiar "También por categoría"
    python3 pedidos.py vincular-correo 12 --correo-id <id> --casilla <casilla>   # ya estaba en la pizarra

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


# Que se vea en la oficina quién está con un pedido (Ivan, 15/12/2026: «eso mientras trabaja debería verse
# laburando en la ofi, ¿no?»). Sofía arma el plan, Bruno lo construye; al terminar, lo deja en su escritorio.
AGENTES = ("sofia", "martina", "lucia", "tomas", "bruno", "ramiro", "clara", "valentina")


def contar(agente: str, que_hace: str, minutos: int = 60, estado: str = "trabajando", entrega: str | None = None,
           enlace: str | None = None) -> bool:
    """Le cuenta a la oficina qué está haciendo un agente. Nunca frena el trabajo: si falla, sigue."""
    cuerpo = {"estado": estado, "que_hace": que_hace[:160], "minutos": max(1, min(int(minutos), 720))}
    if entrega is not None:
        cuerpo["entrega"] = entrega[:200]
    if enlace is not None:
        cuerpo["enlace"] = enlace
    try:
        _pedir("PUT", f"/escuadron/estado/{agente}", cuerpo, timeout=15)
        return True
    except (SystemExit, Exception):  # noqa: BLE001
        return False


def _titulo(pedido_id: int) -> str:
    try:
        for x in _pedir("GET", "/escuadron/pizarra").get("pedido", []):
            if x.get("id") == pedido_id:
                return str(x.get("titulo") or "")[:90]
    except (SystemExit, Exception):  # noqa: BLE001
        pass
    return ""


def main(argv: list[str]) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="orden", required=True)
    sub.add_parser("lista")
    pl = sub.add_parser("plan"); pl.add_argument("id", type=int)
    g = pl.add_mutually_exclusive_group(required=True); g.add_argument("--texto"); g.add_argument("--archivo")
    e = sub.add_parser("estado"); e.add_argument("id", type=int)
    e.add_argument("estado", choices=("en_curso", "para_ivan", "hecho", "descartado", "anotado"))
    e.add_argument("--pr")
    sub.add_parser("decisiones")
    dd = sub.add_parser("decidido"); dd.add_argument("id", type=int)
    dd.add_argument("--resultado", required=True, choices=("hecha", "no_se_pudo"))
    dd.add_argument("--nota", required=True)
    dd.add_argument("--estado", choices=("hecho", "descartado"))
    ct = sub.add_parser("contar"); ct.add_argument("agente", choices=AGENTES); ct.add_argument("que_hace")
    ct.add_argument("--minutos", type=int, default=60)
    ct.add_argument("--estado", choices=("trabajando", "buscando", "atento", "descansando"), default="trabajando")
    ac = sub.add_parser("anotar-de-correo"); ac.add_argument("--agente", required=True, choices=AGENTES)
    ac.add_argument("--de", required=True); ac.add_argument("--titulo", required=True)
    g = ac.add_mutually_exclusive_group(required=True); g.add_argument("--texto"); g.add_argument("--archivo")
    ac.add_argument("--por-que", default=""); ac.add_argument("--pantalla")
    ac.add_argument("--correo-id", required=True); ac.add_argument("--casilla", required=True)
    rc = sub.add_parser("responder-por-correo"); rc.add_argument("id", type=int); rc.add_argument("--de", required=True)
    g = rc.add_mutually_exclusive_group(required=True); g.add_argument("--ok", action="store_true"); g.add_argument("--cambiar")
    vc = sub.add_parser("vincular-correo"); vc.add_argument("id", type=int)
    vc.add_argument("--correo-id", required=True); vc.add_argument("--casilla", required=True)
    args = p.parse_args(argv)
    _entrar()
    if args.orden == "lista":
        pedidos = [x for x in _pedir("GET", "/escuadron/pizarra").get("pedido", [])
                   if x.get("es_pedido_de_cambio") and x.get("estado") in ABIERTOS]
        por_estado: dict[str, list] = {}
        for x in pedidos:
            por_estado.setdefault(x["estado"], []).append(
                {k: x.get(k) for k in ("id", "titulo", "detalle", "agente", "pantalla", "plan", "respuesta", "pr",
                                       "decision", "decision_pendiente", "decision_nota", "creado",
                                       "correo_id", "correo_casilla")})
        print(json.dumps(por_estado, ensure_ascii=False, indent=1))
    elif args.orden == "decisiones":
        # Lo que Ivan decidió con su botón (0117) y todavía no se hizo. Solo él puede decidir: la
        # plataforma no deja a nadie más (ni a las cuentas de los agentes).
        pendientes = [{k: x.get(k) for k in ("id", "titulo", "pr", "decision", "decision_at")}
                      for x in _pedir("GET", "/escuadron/pizarra").get("pedido", [])
                      if x.get("es_pedido_de_cambio") and x.get("estado") == "para_ivan" and x.get("decision_pendiente")]
        print(json.dumps(pendientes, ensure_ascii=False, indent=1))
    elif args.orden == "decidido":
        cuerpo = {"decision_resultado": args.resultado, "decision_nota": args.nota.strip()[:300]}
        if args.estado:
            cuerpo["estado"] = args.estado
        r = _pedir("PATCH", f"/escuadron/pizarra/{args.id}", cuerpo)
        print(f"Pedido {r.get('id')}: {r.get('estado')} · {r.get('decision_nota')}")
    elif args.orden == "contar":
        print("Contado en la oficina." if contar(args.agente, args.que_hace, args.minutos, args.estado)
              else "No se pudo contar en la oficina (el trabajo sigue igual).")
    elif args.orden == "anotar-de-correo":
        texto = args.texto if args.texto is not None else Path(args.archivo).read_text(encoding="utf-8")
        cuerpo = {"agente": args.agente, "de": args.de, "titulo": args.titulo, "que_pide": texto.strip()[:2000],
                  "por_que": args.por_que, "pantalla": args.pantalla, "correo_id": args.correo_id,
                  "casilla": args.casilla}
        r = _pedir("POST", "/escuadron/pizarra/pedidos-por-correo", cuerpo)
        print(json.dumps({"id": r.get("id"), "nuevo": r.get("nuevo"), "estado": r.get("estado"),
                          "titulo": r.get("titulo")}, ensure_ascii=False))
    elif args.orden == "responder-por-correo":
        cuerpo = {"de": args.de, "ok": bool(args.ok), "comentario": (args.cambiar or "").strip()[:1000]}
        r = _pedir("POST", f"/escuadron/pizarra/{args.id}/respuesta-por-correo", cuerpo)
        print(f"Pedido {r.get('id')}: {r.get('estado')}.")
    elif args.orden == "vincular-correo":
        r = _pedir("PATCH", f"/escuadron/pizarra/{args.id}", {"correo_id": args.correo_id,
                                                             "correo_casilla": args.casilla})
        print(f"Pedido {r.get('id')}: ahora sigue en el hilo de ese mail.")
    elif args.orden == "plan":
        texto = args.texto if args.texto is not None else Path(args.archivo).read_text(encoding="utf-8")
        r = _pedir("PATCH", f"/escuadron/pizarra/{args.id}", {"plan": texto.strip(), "estado": "plan_listo"})
        print(f"Plan puesto en el pedido {r.get('id')}: le llega a quien lo pidió.")
        contar("sofia", "", 1, "descansando", entrega=f"El plan del pedido #{args.id}", enlace=f"/escuadron?pedido={args.id}")
    elif args.orden == "estado":
        cuerpo = {"estado": args.estado}
        if args.pr:
            cuerpo["pr"] = args.pr
        r = _pedir("PATCH", f"/escuadron/pizarra/{args.id}", cuerpo)
        print(f"Pedido {r.get('id')}: {r.get('estado')}.")
        if args.estado == "en_curso":
            titulo = r.get("titulo") or _titulo(args.id)
            contar("bruno", f"Construyendo el pedido #{args.id}" + (f": {titulo}" if titulo else ""), 150)
        elif args.estado == "para_ivan":
            contar("bruno", "", 1, "descansando", entrega=f"El pedido #{args.id}, para que decida Ivan",
                   enlace=f"/escuadron?pedido={args.id}")


if __name__ == "__main__":
    main(sys.argv[1:])
