#!/usr/bin/env python3
"""La hora de estudio del Escuadrón y la memoria de cada uno (Ivan, 30/12/2026: «El Escuadrón que aprende»).

Usa la cuenta de agente de las rutinas: las credenciales las pone la rutina, no van en el repo.

    export VIP_API=https://core-tienda-api.onrender.com/api/v1
    export VIP_EMAIL=...  VIP_CLAVE=...

    python3 estudio.py a-quien-le-toca [--agente valentina]   # la consigna de esta hora (sale 10 si ya estudiaron los ocho)
    python3 estudio.py lo-que-sabe ramiro                     # lo que lee antes de trabajar (si falla, lo dice y sale 0)
    python3 estudio.py empezar ramiro --tema "WCAG 2.2"       # que se lo vea estudiando en la oficina
    python3 estudio.py revisar leccion.json                   # mira la lección sin mandarla (sin red)
    python3 estudio.py guardar ramiro --archivo leccion.json  # a su biblioteca, en el Drive de las lechuzas
    python3 estudio.py anotar ramiro --tema "..." --texto "..." --fuente "mail de Ivan del 30/12"
    python3 estudio.py para-estudiar ramiro --tema "..." --por-que "no supe contestar si…"
    python3 estudio.py estudiado ramiro 41                    # saca un tema de «para estudiar» (ya lo estudió)
    python3 estudio.py retirar ramiro 12                      # una nota que dejó de valer (queda en el historial)
    python3 estudio.py memoria ramiro [--ambito oficio|para_estudiar]
    python3 estudio.py temario [ramiro]                       # lo que tiene para estudiar cada uno (sin red)

La lección (leccion.json):

    {"tema": "...", "resumen": "...", "como_se_aplica": "...",
     "fuentes": [{"titulo": "...", "url": "https://..."}],
     "origen": "estudio" | "investigacion", "motivo": "...", "tema_id": "ramiro-wcag-22"}

Sin dependencias: solo la biblioteca estándar.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = os.environ.get("VIP_API", "https://core-tienda-api.onrender.com/api/v1").rstrip("/")
AGENTES = ("sofia", "martina", "lucia", "tomas", "bruno", "ramiro", "clara", "valentina")
TEMARIO = Path(__file__).resolve().parents[1] / "temario.json"
NADIE = 10   # a-quien-le-toca: ya estudiaron los ocho esta semana
MAL = 2      # revisar / guardar: la lección tiene algo para arreglar
_token: str | None = None

# Lo mismo que pide la plataforma (app/api/routes/agentes.py, LeccionNueva, y app/services/biblioteca.py).
LARGOS = {"tema": (3, 200), "resumen": (40, 4000), "como_se_aplica": (20, 2500), "motivo": (0, 600)}
MAX_FUENTES = 8
TEMA_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,59}$")


# --------------------------------------------------------------------------- lo puro

def cargar_temario(ruta: Path = TEMARIO) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8"))


def fuente_valida(url: str) -> bool:
    """Un link https a una página pública (como biblioteca.fuente_valida). Pura."""
    url = (url or "").strip()
    if not url or len(url) > 500 or any(c.isspace() for c in url):
        return False
    try:
        partes = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (partes.hostname or "").lower()
    if partes.scheme != "https" or not host or partes.username or partes.password or host == "localhost":
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        return "." in host and not host.endswith((".local", ".internal", ".localhost"))


def revisar_leccion(d: dict) -> list[str]:
    """Lo que hay que arreglar antes de mandarla (lo mismo que mira la plataforma), en castellano. Pura."""
    if not isinstance(d, dict):
        return ["La lección tiene que ser un objeto JSON con tema, resumen, como_se_aplica y fuentes."]
    problemas = []
    for campo, (minimo, maximo) in LARGOS.items():
        largo = len(str(d.get(campo) or "").strip())
        if largo < minimo:
            problemas.append(f"«{campo}» es muy corto ({largo} letras; como mínimo {minimo}).")
        elif largo > maximo:
            problemas.append(f"«{campo}» es muy largo ({largo} letras; como mucho {maximo}).")
    fuentes = d.get("fuentes")
    if not isinstance(fuentes, list) or not fuentes:
        problemas.append("Falta de dónde salió: «fuentes» con al menos una {\"titulo\", \"url\"}.")
    else:
        if len(fuentes) > MAX_FUENTES:
            problemas.append(f"Son {len(fuentes)} fuentes: como mucho {MAX_FUENTES} (las que más usaste).")
        for f in fuentes:
            url = str((f or {}).get("url") or "") if isinstance(f, dict) else ""
            if not fuente_valida(url):
                problemas.append(f"La fuente «{url or f}» no es un link https público.")
    if d.get("origen", "estudio") not in ("estudio", "investigacion"):
        problemas.append("«origen» es «estudio» o «investigacion».")
    if d.get("tema_id") and not TEMA_ID.match(str(d["tema_id"])):
        problemas.append("«tema_id» va en minúsculas, con guiones (el «id» del temario).")
    junto = " ".join(str(d.get(c) or "") for c in ("tema", "resumen", "como_se_aplica", "motivo")).lower()
    if "clientes vip" in junto or re.search(r"\bvip\b", junto):
        problemas.append("Nombra Clientes VIP: eso es confidencial y no va a la biblioteca.")
    return problemas


def siguiente_del_temario(agente: str, hechos: set[str], temario: dict) -> dict | None:
    """El primer tema del temario de ese agente que todavía no estudió. Pura."""
    for t in (temario.get("agentes", {}).get(agente) or {}).get("temas", []):
        if t["id"] not in hechos:
            return t
    return None


def consigna(info: dict, temario: dict, recientes: list[dict]) -> dict:
    """Lo que necesita el integrante para su hora de estudio: su área, lo que dejó para estudiar, lo siguiente de su
    temario y lo que ya estudió (para no repetir). Pura."""
    agente = info["agente"]
    suyo = temario.get("agentes", {}).get(agente) or {}
    pendientes = info.get("para_estudiar") or []
    siguiente = siguiente_del_temario(agente, set(info.get("temas") or []), temario)
    if pendientes:
        primero = f"Lo que dejaste para estudiar (#{pendientes[0]['id']}: {pendientes[0]['tema']})"
    elif siguiente:
        primero = f"Lo siguiente de tu temario ({siguiente['id']}: {siguiente['tema']})"
    else:
        primero = "Algo de tu área que pasó esta semana (tu temario ya está hecho): decí por qué lo elegiste"
    return {
        "agente": agente, "nombre": info.get("nombre", agente),
        "area": suyo.get("area", ""), "para_que": suyo.get("para_que", ""),
        "empezar_por": primero,
        "para_estudiar": pendientes,
        "siguiente_del_temario": siguiente,
        "fuentes_de_confianza": suyo.get("fuentes", []),
        "ya_estudio": [{"fecha": r.get("fecha"), "tema": r.get("tema"), "tema_id": r.get("tema_id")} for r in recientes],
        "lecciones": info.get("lecciones", 0),
    }


# --------------------------------------------------------------------------- la plataforma

def _pedir(metodo: str, ruta: str, cuerpo=None, timeout: int = 90, intentos: int = 3):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(API + ruta, data=datos, method=metodo)
    req.add_header("User-Agent", "escuadron-lechuza-estudio")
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
            texto = e.read().decode(errors="replace")[:400]
            if e.code >= 500 and intento < intentos - 1:
                continue
            try:
                texto = json.loads(texto).get("detail", texto)
            except (ValueError, AttributeError):
                pass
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


def contar(agente: str, que_hace: str, minutos: int = 60, estado: str = "buscando", entrega: str | None = None,
           enlace: str | None = None) -> bool:
    """Le cuenta a la oficina qué está haciendo. Nunca frena el trabajo: si falla, sigue."""
    cuerpo = {"estado": estado, "que_hace": que_hace[:160], "minutos": max(1, min(int(minutos), 720))}
    if entrega is not None:
        cuerpo["entrega"] = entrega[:200]
    if enlace is not None:
        cuerpo["enlace"] = enlace
    try:
        _pedir("PUT", f"/escuadron/estado/{agente}", cuerpo, timeout=15, intentos=1)
        return True
    except (SystemExit, Exception):  # noqa: BLE001
        return False


def _leer_json(ruta: str) -> dict:
    texto = sys.stdin.read() if ruta == "-" else Path(ruta).read_text(encoding="utf-8")
    try:
        return json.loads(texto)
    except ValueError as e:
        raise SystemExit(f"La lección no es un JSON que se entienda ({e}).")


def _imprimir(datos) -> None:
    print(json.dumps(datos, ensure_ascii=False, indent=1))


# --------------------------------------------------------------------------- las órdenes

def a_quien_le_toca(forzado: str | None) -> int:
    _entrar()
    semana = _pedir("GET", "/agentes/biblioteca/semana")
    por_clave = {a["agente"]: a for a in semana.get("agentes", [])}
    agente = forzado or next(iter(semana.get("le_toca") or []), None)
    if not agente:
        print(f"Esta semana (desde el {semana.get('desde')}) ya estudiaron los ocho. Nada que hacer.")
        return NADIE
    if agente not in por_clave:
        raise SystemExit(f"Agente desconocido: {agente}. Son: {', '.join(AGENTES)}.")
    recientes = _pedir("GET", f"/agentes/{agente}/lecciones?limite=20")
    _imprimir(consigna(por_clave[agente], cargar_temario(), recientes))
    return 0


def lo_que_sabe(agente: str) -> int:
    """Nunca frena a quien lo pide: si la plataforma no contesta, lo dice y sigue."""
    try:
        _entrar()
        print(_pedir("GET", f"/agentes/{agente}/lo-que-sabe", timeout=30, intentos=2).get("texto", ""))
    except SystemExit as e:
        print(f"(No pude traer lo que sabe {agente}: {e}. Seguí sin eso.)")
    return 0


def guardar(agente: str, ruta: str, entregar: bool) -> int:
    leccion = _leer_json(ruta)
    problemas = revisar_leccion(leccion)
    if problemas:
        print("La lección todavía no está para guardar:\n- " + "\n- ".join(problemas))
        return MAL
    _entrar()
    # Si el Drive no contesta, la plataforma dice 503 («La biblioteca del Drive no contesta ahora»): _pedir lo
    # reintenta y, si sigue, sale con eso. La lección no quedó: se vuelve a correr guardar (se pisa, no se duplica).
    r = _pedir("POST", f"/agentes/{agente}/lecciones", leccion, timeout=120)
    drive = r.get("drive") or {}
    print(f"Guardada en su biblioteca del Drive: «{r.get('tema')}» ({r.get('clave')}).")
    if drive.get("archivos"):
        print(f"Archivo: Biblioteca del Escuadrón/…/{drive['archivos'][0]}")
    # Lo que estudió queda en su escritorio de la oficina, con el link a su biblioteca. Una investigación no: pasa en
    # medio de otro trabajo y no se le pisa lo que está haciendo.
    if entregar and leccion.get("origen", "estudio") == "estudio":
        contar(agente, "", 1, "descansando", entrega=f"Estudié: {r.get('tema')}", enlace=f"/escuadron?biblioteca={agente}")
    return 0


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="orden", required=True)
    t = sub.add_parser("a-quien-le-toca"); t.add_argument("--agente", choices=AGENTES)
    s = sub.add_parser("lo-que-sabe"); s.add_argument("agente", choices=AGENTES)
    e = sub.add_parser("empezar"); e.add_argument("agente", choices=AGENTES); e.add_argument("--tema", required=True)
    e.add_argument("--minutos", type=int, default=60)
    r = sub.add_parser("revisar"); r.add_argument("archivo")
    g = sub.add_parser("guardar"); g.add_argument("agente", choices=AGENTES); g.add_argument("--archivo", required=True)
    g.add_argument("--sin-oficina", action="store_true", help="no dejar «Estudié: …» en su escritorio")
    a = sub.add_parser("anotar"); a.add_argument("agente", choices=AGENTES)
    a.add_argument("--tema", required=True); a.add_argument("--texto", required=True); a.add_argument("--fuente", default="")
    a.add_argument("--ambito", choices=("oficio", "para_estudiar"), default="oficio")
    pe = sub.add_parser("para-estudiar"); pe.add_argument("agente", choices=AGENTES)
    pe.add_argument("--tema", required=True); pe.add_argument("--por-que", required=True)
    for nombre in ("estudiado", "retirar"):
        x = sub.add_parser(nombre); x.add_argument("agente", choices=AGENTES); x.add_argument("id", type=int)
    m = sub.add_parser("memoria"); m.add_argument("agente", choices=AGENTES)
    m.add_argument("--ambito", choices=("oficio", "para_estudiar"), default="oficio")
    te = sub.add_parser("temario"); te.add_argument("agente", nargs="?", choices=AGENTES)
    args = p.parse_args(argv)

    if args.orden == "temario":
        temario = cargar_temario()
        _imprimir(temario["agentes"][args.agente] if args.agente else
                  {k: [x["tema"] for x in v["temas"]] for k, v in temario["agentes"].items()})
        return 0
    if args.orden == "revisar":
        problemas = revisar_leccion(_leer_json(args.archivo))
        print("Está para guardar." if not problemas else "Para arreglar:\n- " + "\n- ".join(problemas))
        return MAL if problemas else 0
    if args.orden == "a-quien-le-toca":
        return a_quien_le_toca(args.agente)
    if args.orden == "lo-que-sabe":
        return lo_que_sabe(args.agente)
    if args.orden == "guardar":
        return guardar(args.agente, args.archivo, not args.sin_oficina)

    _entrar()
    if args.orden == "empezar":
        ok = contar(args.agente, f"Hora de estudio: {args.tema}", args.minutos)
        print("Contado en la oficina." if ok else "No se pudo contar en la oficina (el estudio sigue igual).")
    elif args.orden in ("anotar", "para-estudiar"):
        ambito = "para_estudiar" if args.orden == "para-estudiar" else args.ambito
        texto = args.por_que if args.orden == "para-estudiar" else args.texto
        nota = _pedir("POST", f"/agentes/{args.agente}/memoria",
                      {"ambito": ambito, "tema": args.tema, "texto": texto,
                       "fuente": getattr(args, "fuente", "") or ""})
        print(f"Anotada la nota {nota.get('id')} ({ambito}): {nota.get('tema')}")
    elif args.orden in ("estudiado", "retirar"):
        _pedir("POST", f"/agentes/{args.agente}/memoria/{args.id}/retirar")
        print(f"{'Sacado de «para estudiar»' if args.orden == 'estudiado' else 'Retirada'}: la nota {args.id}.")
    elif args.orden == "memoria":
        _imprimir(_pedir("GET", f"/agentes/{args.agente}/memoria?ambito={args.ambito}"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
