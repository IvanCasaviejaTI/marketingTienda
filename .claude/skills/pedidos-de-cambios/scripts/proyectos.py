#!/usr/bin/env python3
"""El cronograma de los proyectos de la oficina (22/12/2026).

Ivan: «tendríamos que armar un cronograma para ver cómo van los proyectos, cuánto se demora, una línea de tiempo de
progreso de cada proyecto que estamos realizando, todo con seguimiento». Cada proyecto tiene etapas con fechas
estimadas y reales; una etapa enganchada con tarjetas de la pizarra se mueve sola cuando la tarjeta cambia. Estos
comandos son para que las rutinas y Claude carguen y actualicen proyectos, etapas y fechas. Se llaman desde
pedidos.py (las mismas credenciales: VIP_API, VIP_EMAIL y VIP_CLAVE):

    python3 pedidos.py proyectos [--json]
        # una línea por proyecto, lo que espera a Ivan, lo que falta estimar y lo desfasado
    python3 pedidos.py cargar-proyectos --archivo proyectos.json [--en-seco]
        # crea o actualiza por clave; se puede correr de nuevo sin duplicar ni error. Lo que viene null no se toca;
        # si la etapa tiene tarjetas, el estado lo dicen ellas; sin motivo, una fecha que ya estaba no se pisa (dice
        # qué no tocó y por qué).
        # {"proyectos": [{"clave": "clientes-vip", "titulo": "...", "etapas": [
        #     {"clave": "etapa-4", "titulo": "...", "nombre_corto": "Etapa 4", "estado": "en_curso",
        #      "inicio_real": "2026-12-22", "fin_estimado": "2026-12-23", "tarjetas": [13]}]}]}
    python3 pedidos.py etapa clientes-vip etapa-4 --estado en_curso --porcentaje 40 --fin-estimado 2026-12-23
    python3 pedidos.py etapa clientes-vip etapa-4 --fin-estimado 2026-12-26 --motivo-archivo motivo.txt
        # reprogramar (cambiar una fecha que ya estaba o pisar una real) pide el motivo
    python3 pedidos.py etapa otro-proyecto una-etapa --estado frenada --esperando-a-archivo espera.txt
    python3 pedidos.py enganchar clientes-vip etapa-6 --tarjetas 14,15,16

Lo que sale de un mail (un motivo, a quién se espera) va en un archivo, nunca pegado en el comando (la regla del
20/12/2026). Sin dependencias: solo la biblioteca estándar.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from datetime import date
from pathlib import Path

COMANDOS = ("proyectos", "cargar-proyectos", "etapa", "enganchar")
ESTADOS = ("en_fila", "en_curso", "para_ivan", "publicada", "frenada", "en_pausa")
_CLAVE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RUTA = "/escuadron/proyectos"


def _pedidos():
    """pedidos.py (al lado de este), para usar su _pedir y su _entrar cuando se corre este solo."""
    ruta = Path(__file__).resolve().with_name("pedidos.py")
    spec = importlib.util.spec_from_file_location("pedidos_de_la_rutina", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def fecha(texto: str) -> str:
    """AAAA-MM-DD (el día en Montevideo). Para argparse."""
    try:
        return date.fromisoformat(str(texto).strip()).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"«{texto}» no es una fecha AAAA-MM-DD") from None


def clave(texto: str) -> str:
    c = str(texto or "").strip().lower()
    if not _CLAVE.fullmatch(c) or len(c) > 60:
        raise argparse.ArgumentTypeError(f"«{texto}» no es una clave (minúsculas, números y guiones)")
    return c


def tarjetas(texto: str) -> list[int]:
    """«13,19» o «#14 #15 #16»: los números de las tarjetas de la pizarra, sin repetir."""
    ids: list[int] = []
    for parte in re.split(r"[,\s]+", texto or ""):
        parte = parte.strip().lstrip("#")
        if not parte:
            continue
        if not parte.isdigit() or int(parte) < 1:
            raise argparse.ArgumentTypeError(f"«{parte}» no es el número de una tarjeta")
        if int(parte) not in ids:
            ids.append(int(parte))
    return ids


def _leer(ruta: str, tope: int) -> str:
    try:
        return " ".join(Path(ruta).read_text(encoding="utf-8").split())[:tope]
    except OSError as e:
        raise SystemExit(f"No pude leer {ruta}: {e}")


def cuerpo_de_etapa(args) -> dict:
    """Lo que cambia de la etapa: solo lo que se dijo en el comando. El motivo y a quién se espera, de un archivo."""
    cuerpo: dict = {}
    if args.estado:
        cuerpo["estado"] = args.estado
    if args.porcentaje is not None:
        if not 0 <= args.porcentaje <= 100:
            raise SystemExit("El porcentaje va de 0 a 100.")
        cuerpo["porcentaje"] = args.porcentaje
    for campo in ("inicio_estimado", "fin_estimado", "inicio_real", "fin_real"):
        valor = getattr(args, campo)
        if valor is not None:
            cuerpo[campo] = valor
    if args.pr is not None:
        if args.pr and not args.pr.startswith("https://github.com/"):
            raise SystemExit("El PR es un link de GitHub.")
        cuerpo["pr"] = args.pr
    if args.esperando_a_archivo:
        cuerpo["esperando_a"] = _leer(args.esperando_a_archivo, 200)
    motivo = _leer(args.motivo_archivo, 300) if args.motivo_archivo else " ".join((args.motivo or "").split())[:300]
    if motivo:
        cuerpo["motivo"] = motivo
    if not cuerpo or set(cuerpo) == {"motivo"}:
        raise SystemExit("No dijiste qué cambiar de la etapa (--estado, --porcentaje, una fecha, --pr…).")
    return cuerpo


def buscar_etapa(datos: dict, proyecto: str, etapa: str) -> dict:
    """La etapa de ese proyecto (por clave), en lo que trae GET /escuadron/proyectos (con los archivados)."""
    p = next((x for x in datos.get("proyectos", []) if x.get("clave") == proyecto), None)
    if p is None:
        claves = ", ".join(x.get("clave", "") for x in datos.get("proyectos", [])) or "ninguno"
        raise SystemExit(f"No hay un proyecto «{proyecto}» (hay: {claves}).")
    e = next((x for x in p.get("etapas", []) if x.get("clave") == etapa), None)
    if e is None:
        claves = ", ".join(x.get("clave", "") for x in p.get("etapas", [])) or "ninguna"
        raise SystemExit(f"El proyecto «{proyecto}» no tiene la etapa «{etapa}» (tiene: {claves}).")
    return e


def lineas(datos: dict) -> list[str]:
    """Una línea por proyecto (el resumen del servidor), lo que espera a Ivan y lo que le toca a la rutina: las etapas
    abiertas sin fecha estimada (sin ella no hay atrasos ni «cuánto se demora») y las desfasadas con sus tarjetas."""
    proyectos = datos.get("proyectos", [])
    salida = [p.get("resumen") or p.get("titulo", "") for p in proyectos]
    espera = datos.get("esperando_a_ivan") or []
    if espera:
        salida += ["", "Esperando a Ivan:"]
        for x in espera:
            donde = f"tarjeta #{x['tarjeta_id']}" if x.get("tarjeta_id") else (x.get("pr") or "sin tarjeta ni PR")
            parte = ", una parte" if x.get("parte") else ""
            salida.append(f"- {x.get('proyecto')}: {x.get('etapa')} ({donde}{parte})")
    falta = [(p, e) for p in proyectos for e in p.get("etapas", []) if e.get("sin_estimar")]
    if falta:
        salida += ["", "Falta estimar (cargá --fin-estimado; sin fecha no se ven los atrasos):"]
        salida += [f"- {p.get('clave')} {e.get('clave')}: {e.get('nombre_corto') or e.get('titulo')} ({e.get('estado')})"
                   for p, e in falta]
    desfasadas = [(p, e) for p in proyectos for e in p.get("etapas", []) if e.get("desfasada")]
    if desfasadas:
        salida += ["", "Desfasadas (sus tarjetas dicen otra cosa; se ponen al día al próximo cambio de la tarjeta):"]
        salida += [f"- {p.get('clave')} {e.get('clave')}: dice {e.get('estado')}, las tarjetas dicen {e.get('desfasada')}"
                   for p, e in desfasadas]
    return salida or ["Todavía no hay proyectos cargados."]


def carga(ruta: str) -> dict:
    """El archivo de cargar-proyectos: {"proyectos": [...]}, cada proyecto con su clave, su título y sus etapas."""
    try:
        d = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"No pude leer {ruta} como JSON: {e}")
    if not isinstance(d, dict) or not isinstance(d.get("proyectos"), list):
        raise SystemExit(f"{ruta} tiene que ser {{\"proyectos\": [...]}}.")
    for p in d["proyectos"]:
        if not isinstance(p, dict) or not p.get("clave") or not p.get("titulo"):
            raise SystemExit(f"En {ruta}, cada proyecto lleva clave y título.")
        for e in p.get("etapas") or []:
            if not isinstance(e, dict) or not e.get("clave") or not e.get("titulo"):
                raise SystemExit(f"En {ruta}, cada etapa de «{p['clave']}» lleva clave y título.")
    return {"proyectos": d["proyectos"], **({"origen": d["origen"]} if d.get("origen") == "precarga" else {})}


def _cambio(c: dict) -> str:
    donde = c.get("proyecto") or ""
    if c.get("etapa"):
        donde += f" / {c['etapa']}"
    return f"- {donde}: {c.get('campo')} {c.get('antes') or '—'} → {c.get('despues') or '—'}"


def main(argv: list[str], pedir=None, entrar=None) -> None:
    if pedir is None or entrar is None:
        base = _pedidos()
        pedir, entrar = base._pedir, base._entrar
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="orden", required=True)
    ver = sub.add_parser("proyectos"); ver.add_argument("--json", action="store_true")
    cp = sub.add_parser("cargar-proyectos"); cp.add_argument("--archivo", required=True)
    cp.add_argument("--en-seco", action="store_true", help="dice qué cambiaría, sin guardar nada")
    et = sub.add_parser("etapa"); et.add_argument("proyecto", type=clave); et.add_argument("etapa", type=clave)
    et.add_argument("--estado", choices=ESTADOS); et.add_argument("--porcentaje", type=int)
    for campo in ("inicio-estimado", "fin-estimado", "inicio-real", "fin-real"):
        et.add_argument(f"--{campo}", type=fecha)
    et.add_argument("--pr"); et.add_argument("--esperando-a-archivo")
    g = et.add_mutually_exclusive_group(); g.add_argument("--motivo-archivo"); g.add_argument("--motivo")
    en = sub.add_parser("enganchar"); en.add_argument("proyecto", type=clave); en.add_argument("etapa", type=clave)
    en.add_argument("--tarjetas", type=tarjetas, required=True, help="13,19 (vacío: las desengancha)")
    args = p.parse_args(argv)
    if args.orden == "cargar-proyectos":
        cuerpo = {**carga(args.archivo), "en_seco": args.en_seco}
    elif args.orden == "etapa":
        cuerpo = cuerpo_de_etapa(args)
    entrar()
    if args.orden == "proyectos":
        datos = pedir("GET", RUTA)
        print(json.dumps(datos, ensure_ascii=False, indent=1) if args.json else "\n".join(lineas(datos)))
    elif args.orden == "cargar-proyectos":
        r = pedir("POST", f"{RUTA}/cargar", cuerpo)
        cambios = r.get("cambios") or []
        print(("En seco (no se guardó nada): " if r.get("en_seco") else "Cargado: ")
              + f"{len(r.get('proyectos') or [])} proyectos, {len(cambios)} cambios.")
        for c in cambios:
            print(_cambio(c))
        for x in r.get("sin_tocar") or []:
            print(f"- no se tocó {x.get('proyecto')} / {x.get('etapa')}: {x.get('campo')}, {x.get('por_que')}")
    elif args.orden in ("etapa", "enganchar"):
        e = buscar_etapa(pedir("GET", RUTA + "?archivados=true"), args.proyecto, args.etapa)
        if args.orden == "etapa":
            r = pedir("PATCH", f"{RUTA}/etapas/{e['id']}", cuerpo)
        else:
            r = pedir("PUT", f"{RUTA}/etapas/{e['id']}/tarjetas", {"tarjetas": args.tarjetas})
        x = r.get("etapa", {})
        print(f"{args.proyecto} / {args.etapa}: {x.get('estado')}, {x.get('porcentaje')}%"
              + (f", estimado hasta {x['fin_estimado']}" if x.get("fin_estimado") else "")
              + (f", tarjetas {', '.join('#' + str(t['id']) for t in x.get('tarjetas', []))}" if x.get("tarjetas") else "")
              + ".")


if __name__ == "__main__":
    main(sys.argv[1:])
