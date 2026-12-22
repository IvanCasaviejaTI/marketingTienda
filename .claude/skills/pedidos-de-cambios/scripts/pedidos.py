#!/usr/bin/env python3
"""Los pedidos de cambios de la pizarra de la oficina (15/12/2026).

Un admin le pide un cambio a un agente en su chat de Core Tienda y queda en la pizarra. Acá la
rutina de Valentina (con su cuenta de agente) los lee, les pone el plan del Escuadrón y les cambia
el estado. Las credenciales las pone la rutina, no van en el repo.

    export VIP_API=https://core-tienda-api.onrender.com/api/v1
    export VIP_EMAIL=...  VIP_CLAVE=...

    python3 pedidos.py lista                          # los pedidos de cambios abiertos, por estado (JSON)
    python3 pedidos.py plan 12 --archivo plan.md --consultados tomas,lucia,valentina
        # le pone el plan y lo pasa a «plan listo» (avisa a quien lo pidió); en la oficina, Sofía deja el plan en
        # su escritorio y los que lo pensaron dejan de estar «Pensando el pedido #12»; al que ya está con otra cosa
        # no se lo toca (ver liberar_a_los_que_lo_pensaron)
    python3 pedidos.py estado 12 en_curso              # lo construye la noche
    python3 pedidos.py estado 12 para_ivan --pr https://github.com/IvanCasaviejaTI/marketingTienda/pull/210
    python3 pedidos.py estado 12 hecho                 # (o descartado)
    python3 pedidos.py decisiones                     # lo que Ivan decidió en la pizarra y falta hacer (JSON); lo
                                                      # hace solo el publicador cada 5 minutos (.github/scripts/publicar_decisiones.py)
    python3 pedidos.py contar sofia "Armando el plan del pedido #12" --minutos 30   # que se vea en la oficina
    python3 pedidos.py decidido 12 --resultado hecha --estado hecho --nota "Publicado: ya está en la plataforma."
    python3 pedidos.py decidido 12 --resultado no_se_pudo --nota "No se publicó: hay pruebas en rojo."
        # con --decision-at <el de `decisiones`>: si Ivan la cambió mientras se hacía, la plataforma no marca nada

Los pedidos que llegan por mail (20/12/2026). Lo que sale de un mail (el título, lo que pide, quién escribió) va
en un archivo JSON que escribe la rutina, nunca pegado en el comando: así un apóstrofo o un texto armado no
rompe ni ejecuta nada (revisión del 20/12/2026). El id del mail sale de `correo.py leer` o `correo.py ver`, y la
casilla es la CORREO_RESPONDER_A de la rutina que lo leyó:

    python3 pedidos.py anotar-de-correo --archivo pedido.json
        # {"agente": "valentina", "de": "...", "titulo": "...", "que_pide": "...", "por_que": "...",
        #  "pantalla": "/clientes-vip", "correo_id": "...", "casilla": "..."}
    python3 pedidos.py responder-por-correo 12 --archivo respuesta.json
        # {"de": "...", "ok": true}   o   {"de": "...", "ok": false, "comentario": "También por categoría"}
    python3 pedidos.py vincular-correo 12 --archivo vincular.json    # ya estaba en la pizarra
        # {"de": "...", "correo_id": "...", "casilla": "..."}

La palabra clave de Ivan por mail (22/12/2026: «NO ENTIENDO POR QUÉ no pueden publicar desde el mail»): A
PRODUCCIÓN, A PRUEBAS o NO en la primera línea de su respuesta vale lo mismo que el botón de la tarjeta, para
cualquier PR (los informes de la noche, los pedidos del mail y los de la plataforma). La rutina no publica (su
GitHub es de solo lectura): le pasa a la plataforma el id del mail, la decisión y el PR, la plataforma lee el mail
de Resend y mira ella misma que sea de Ivan, reciente, con esa palabra sola en la primera línea y sobre ese PR, y lo
pone en la tarjeta (si el PR no tiene, la arma). Lo hace el publicador en unos minutos, como lo del botón:

    python3 pedidos.py decidir-por-mail --correo <id del mail> --pr 210 --decision a_produccion [--pedido 12]
        # --decision: a_produccion, a_pruebas o no. Si la plataforma dice que no (422), el motivo va en el error.

Sin dependencias: solo la biblioteca estándar.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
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


def _cronograma():
    """Los comandos del cronograma de proyectos (proyectos.py, al lado de este; 22/12/2026): proyectos,
    cargar-proyectos, etapa y enganchar. main() se los pasa con _pedir y _entrar."""
    import importlib.util  # noqa: PLC0415

    ruta = Path(__file__).resolve().with_name("proyectos.py")
    spec = importlib.util.spec_from_file_location("proyectos_de_la_oficina", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


# Que se vea en la oficina quién está con un pedido (Ivan, 15/12/2026: «eso mientras trabaja debería verse
# laburando en la ofi, ¿no?»). Sofía arma el plan, Bruno lo construye; al terminar, lo deja en su escritorio.
AGENTES = ("sofia", "martina", "lucia", "tomas", "bruno", "ramiro", "clara", "valentina")


def contar(agente: str, que_hace: str, minutos: int = 60, estado: str = "trabajando", entrega: str | None = None,
           enlace: str | None = None, si_hace: str | None = None) -> bool:
    """Le cuenta a la oficina qué está haciendo un agente. Nunca frena el trabajo: si falla, sigue. Con `si_hace`,
    solo si ahora está haciendo eso (si no, la plataforma no toca nada y da False)."""
    cuerpo = {"estado": estado, "que_hace": que_hace[:160], "minutos": max(1, min(int(minutos), 720))}
    if entrega is not None:
        cuerpo["entrega"] = entrega[:200]
    if enlace is not None:
        cuerpo["enlace"] = enlace
    if si_hace is not None:
        cuerpo["si_hace"] = si_hace[:160]
    try:
        _pedir("PUT", f"/escuadron/estado/{agente}", cuerpo, timeout=15)
        return True
    except (SystemExit, Exception):  # noqa: BLE001
        return False


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c)).lower()


def _consultados(texto: str) -> list[str]:
    """`--consultados tomas,lucia,valentina` (con tilde o sin ella, separados por coma o espacio). Un nombre que no
    es del Escuadrón frena antes de poner el plan: así un error de tipeo no deja a nadie «pensando»."""
    claves = [_sin_tildes(c) for c in re.split(r"[,\s]+", texto or "") if c]
    malas = [c for c in claves if c not in AGENTES]
    if malas:
        raise argparse.ArgumentTypeError(f"no son del Escuadrón: {', '.join(malas)} (son {', '.join(AGENTES)})")
    return claves


# El renglón con que termina el plan, `Lo pensaron: Sofía (producto), Tomás (técnico)`: con negrita, viñeta, punto
# final o entre comillas, también. La misma regla que la tarjeta (frontend/lib/escuadron/pizarra.ts, LO_PENSARON).
_LO_PENSARON = re.compile(r"^[-•*_`«»\"“”\s]*lo pensaron[*_`«»\"“”\s]*:[*_`«»\"“”\s]*(.*?)[*_`«»\"“”\s.]*$",
                          re.IGNORECASE)


def quienes_lo_pensaron(plan: str | None) -> list[str]:
    """Las claves de los del Escuadrón que nombra el último renglón «Lo pensaron: …» del plan, en su orden y sin
    repetir (vacío si no hay renglón). Cuenta el nombre con que empieza cada parte (separadas por coma, punto y coma
    o «y»), no lo que va entre paréntesis: en «Lucía (que la tabla quede clara)», «clara» no es Clara (la revisión
    del 21/12/2026). Pura."""
    for renglon in reversed((plan or "").split("\n")):
        marca = _LO_PENSARON.match(renglon.strip())
        if marca is None:
            continue
        # Sin lo que va entre paréntesis (aunque falte el que cierra).
        nombres = re.sub(r"\([^)]*(?:\)|$)", " ", _sin_tildes(marca.group(1)))
        claves: list[str] = []
        for parte in re.split(r"[,;/]|\s+[ye]\s+", nombres):
            primera = re.match(r"[^a-z]*([a-z]+)", parte)
            if primera and primera.group(1) in AGENTES and primera.group(1) not in claves:
                claves.append(primera.group(1))
        return claves
    return []


def pensando(pedido_id: int) -> str:
    """Lo que se cuenta en la oficina mientras uno piensa un pedido (skill pedidos-de-cambios, paso 2)."""
    return f"Pensando el pedido #{pedido_id}"


def liberar_a_los_que_lo_pensaron(pedido_id: int, plan: str, consultados=(), agente: str | None = None) -> list[str]:
    """Con el plan puesto, los que lo pensaron dejan de estar «Pensando el pedido #N» en la oficina (la revisión del
    21/12/2026: solo se liberaba a Sofía y los demás seguían así hasta 30 minutos después). Sofía deja el plan en su
    escritorio, como siempre; los demás vuelven a lo suyo. Son los de `--consultados`, los que nombra el renglón «Lo
    pensaron» y el agente al que se lo pidieron (si la rutina se olvida de uno, lo cubre otro), pero solo si ahora
    están «Pensando el pedido #N» de este N: al que ya está con otra cosa (otro pedido, la noche) la plataforma no lo
    toca. Así reescribir el plan de un pedido ya pensado (con la elección de quien lo pidió, skill correo-del-equipo)
    no saca a nadie de lo suyo. Devuelve a quiénes se liberó (las claves, Sofía primero). Nunca frena: si la oficina
    no contesta, el plan igual quedó."""
    quienes = ["sofia"]
    for clave in [*consultados, *quienes_lo_pensaron(plan), agente or ""]:
        if clave in AGENTES and clave not in quienes:
            quienes.append(clave)
    liberados = []
    for clave in quienes:
        if clave == "sofia":
            ok = contar("sofia", "", 1, "descansando", entrega=f"El plan del pedido #{pedido_id}",
                        enlace=f"/escuadron?pedido={pedido_id}")
        else:
            ok = contar(clave, "", 1, "descansando", si_hace=pensando(pedido_id))
        if ok:
            liberados.append(clave)
    return liberados


def _titulo(pedido_id: int) -> str:
    try:
        for x in _pedir("GET", "/escuadron/pizarra").get("pedido", []):
            if x.get("id") == pedido_id:
                return str(x.get("titulo") or "")[:90]
    except (SystemExit, Exception):  # noqa: BLE001
        pass
    return ""


def decisiones_pendientes() -> list[dict]:
    """Lo que Ivan decidió (con su botón, 0117, o con su palabra clave por mail, 22/12/2026) y todavía no se hizo.
    Solo él puede decidir: la plataforma no deja a nadie más (ni a las cuentas de los agentes; lo de su mail lo
    verifica ella). Lo usan `decisiones` y el publicador (.github/scripts/publicar_decisiones.py). `decision_at` es
    cuándo decidió Ivan (la de un mail, la hora del mail), `decision_llego` cuándo llegó a la pizarra (la espera se
    cuenta desde acá) y `decision_corte` hasta dónde vio el PR (por mail, cuando salió el informe que contestó: lo
    que llegó al PR después no se publica; con el botón, vacío)."""
    return [{k: x.get(k) for k in ("id", "titulo", "pr", "decision", "decision_at", "decision_llego", "decision_corte")}
            for x in _pedir("GET", "/escuadron/pizarra").get("pedido", [])
            if x.get("es_pedido_de_cambio") and x.get("estado") == "para_ivan" and x.get("decision_pendiente")]


DECISIONES = ("a_produccion", "a_pruebas", "no")
_ID_DE_MAIL = re.compile(r"^[A-Za-z0-9-]{1,100}$")
# El link de un PR de este repo (el de la plataforma); el de otro repo no sirve: el número sería de otro PR.
_LINK_DEL_PR = re.compile(r"^https://github\.com/IvanCasaviejaTI/marketingTienda/pull/(\d+)(?:[/?#]\S*)?$", re.I)


def _id_de_mail(texto: str) -> str:
    """El id del mail, como lo da `correo.py leer`: solo letras, números y guiones."""
    t = (texto or "").strip()
    if not _ID_DE_MAIL.fullmatch(t):
        raise argparse.ArgumentTypeError("el id del mail son letras, números y guiones (el de correo.py leer)")
    return t


def _numero_de_pr(texto: str) -> int:
    """El número del PR: «210», «#210» o su link (de este repo)."""
    t = (texto or "").strip()
    m = _LINK_DEL_PR.match(t)
    t = m.group(1) if m else t.removeprefix("#")
    if not (t.isascii() and t.isdigit()) or int(t) < 1:
        raise argparse.ArgumentTypeError("el PR es su número (210, #210) o su link, de este repo")
    return int(t)


def decidir_por_mail(correo_id: str, pr: int, decision: str, pedido_id: int | None = None) -> dict:
    """La palabra clave de Ivan de ese mail, a la pizarra (POST /escuadron/pizarra/decision-por-mail): la
    plataforma verifica el mail y la pone en la tarjeta del PR (o la arma). La hace el publicador."""
    if decision not in DECISIONES:
        raise SystemExit(f"La decisión es {', '.join(DECISIONES)}.")
    cuerpo = {"correo_id": correo_id, "pr": int(pr), "decision": decision}
    if pedido_id is not None:
        cuerpo["pedido_id"] = int(pedido_id)
    return _pedir("POST", "/escuadron/pizarra/decision-por-mail", cuerpo)


def marcar_decidido(pedido_id: int, resultado: str, nota: str, estado: str | None = None,
                    decision_at: str | None = None) -> dict:
    """Cuenta qué pasó con la decisión de Ivan: «hecha» (y el estado que sigue) o «no_se_pudo» (la decisión se
    borra y vuelven los botones, con el porqué). A Ivan le llega a la campanita. Con `decision_at` (el de la
    decisión que se hizo, como lo trae `decisiones`): si Ivan la cambió en el medio, la plataforma responde 409 y
    no marca nada."""
    cuerpo = {"decision_resultado": resultado, "decision_nota": nota.strip()[:300]}
    if estado:
        cuerpo["estado"] = estado
    if decision_at:
        cuerpo["decision_at"] = decision_at
    return _pedir("PATCH", f"/escuadron/pizarra/{pedido_id}", cuerpo)


def _json(ruta: str, obligatorios: tuple[str, ...]) -> dict:
    """Lo que sale de un mail, desde un archivo JSON (nunca pegado en el comando)."""
    try:
        d = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"No pude leer {ruta} como JSON: {e}")
    if not isinstance(d, dict):
        raise SystemExit(f"{ruta} tiene que ser un objeto JSON.")
    faltan = [k for k in obligatorios if d.get(k) in (None, "")]
    if faltan:
        raise SystemExit(f"En {ruta} faltan: {', '.join(faltan)}.")
    return d


def main(argv: list[str]) -> None:
    # El cronograma de proyectos: proyectos, cargar-proyectos, etapa y enganchar (proyectos.COMANDOS).
    if argv and argv[0] in ("proyectos", "cargar-proyectos", "etapa", "enganchar"):
        return _cronograma().main(argv, _pedir, _entrar)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="orden", required=True)
    sub.add_parser("lista")
    pl = sub.add_parser("plan"); pl.add_argument("id", type=int)
    g = pl.add_mutually_exclusive_group(required=True); g.add_argument("--texto"); g.add_argument("--archivo")
    pl.add_argument("--consultados", type=_consultados, default=[],
                    help="los que consultaste para el plan (tomas,lucia,valentina): dejan de estar pensándolo")
    e = sub.add_parser("estado"); e.add_argument("id", type=int)
    e.add_argument("estado", choices=("en_curso", "para_ivan", "hecho", "descartado", "anotado", "aprobado"))
    e.add_argument("--pr")
    sub.add_parser("decisiones")
    dd = sub.add_parser("decidido"); dd.add_argument("id", type=int)
    dd.add_argument("--resultado", required=True, choices=("hecha", "no_se_pudo"))
    dd.add_argument("--nota", required=True)
    dd.add_argument("--estado", choices=("hecho", "descartado"))
    dd.add_argument("--decision-at", help="el decision_at que trajo `decisiones`: si Ivan la cambió, no se marca")
    ct = sub.add_parser("contar"); ct.add_argument("agente", choices=AGENTES); ct.add_argument("que_hace")
    ct.add_argument("--minutos", type=int, default=60)
    ct.add_argument("--estado", choices=("trabajando", "buscando", "atento", "descansando"), default="trabajando")
    ac = sub.add_parser("anotar-de-correo"); ac.add_argument("--archivo", required=True, help="pedido.json")
    rc = sub.add_parser("responder-por-correo"); rc.add_argument("id", type=int)
    rc.add_argument("--archivo", required=True, help="respuesta.json")
    vc = sub.add_parser("vincular-correo"); vc.add_argument("id", type=int)
    vc.add_argument("--archivo", required=True, help="vincular.json")
    dm = sub.add_parser("decidir-por-mail", help="la palabra clave de Ivan de un mail, a la pizarra (la hace el publicador)")
    dm.add_argument("--correo", required=True, type=_id_de_mail, help="el id del mail, el de correo.py leer")
    dm.add_argument("--pr", required=True, type=_numero_de_pr, help="el número del PR (o su link)")
    dm.add_argument("--decision", required=True, choices=DECISIONES)
    dm.add_argument("--pedido", type=int, help="la tarjeta de la pizarra, si ya sabés cuál es")
    args = p.parse_args(argv)
    _entrar()
    if args.orden == "lista":
        pedidos = [x for x in _pedir("GET", "/escuadron/pizarra").get("pedido", [])
                   if x.get("es_pedido_de_cambio") and x.get("estado") in ABIERTOS]
        por_estado: dict[str, list] = {}
        for x in pedidos:
            por_estado.setdefault(x["estado"], []).append(
                {k: x.get(k) for k in ("id", "titulo", "detalle", "agente", "pantalla", "plan", "respuesta", "pr",
                                       "decision", "decision_pendiente", "decision_nota", "creado", "actualizado",
                                       "llego_por_correo", "correo_id", "correo_casilla")})
        print(json.dumps(por_estado, ensure_ascii=False, indent=1))
    elif args.orden == "decisiones":
        print(json.dumps(decisiones_pendientes(), ensure_ascii=False, indent=1))
    elif args.orden == "decidido":
        r = marcar_decidido(args.id, args.resultado, args.nota, args.estado, args.decision_at)
        print(f"Pedido {r.get('id')}: {r.get('estado')} · {r.get('decision_nota')}")
    elif args.orden == "contar":
        print("Contado en la oficina." if contar(args.agente, args.que_hace, args.minutos, args.estado)
              else "No se pudo contar en la oficina (el trabajo sigue igual).")
    elif args.orden == "anotar-de-correo":
        d = _json(args.archivo, ("agente", "de", "titulo", "que_pide", "correo_id", "casilla"))
        por_que = str(d.get("por_que") or "").strip()[:1000]
        # Lo que pide y el porqué entran juntos en las 2.000 letras del detalle de la pizarra.
        que_pide = str(d["que_pide"]).strip()[:max(200, 2000 - len(por_que) - 12)]
        cuerpo = {"agente": str(d["agente"]).strip().lower(), "de": str(d["de"]).strip(),
                  "titulo": " ".join(str(d["titulo"]).split())[:200], "que_pide": que_pide, "por_que": por_que,
                  "pantalla": (str(d.get("pantalla") or "").strip()[:120] or None),
                  "correo_id": str(d["correo_id"]).strip(), "casilla": str(d["casilla"]).strip()}
        r = _pedir("POST", "/escuadron/pizarra/pedidos-por-correo", cuerpo)
        print(json.dumps({"id": r.get("id"), "nuevo": r.get("nuevo"), "estado": r.get("estado"),
                          "titulo": r.get("titulo")}, ensure_ascii=False))
    elif args.orden == "responder-por-correo":
        d = _json(args.archivo, ("de", "ok"))
        if not isinstance(d["ok"], bool):
            raise SystemExit("En respuesta.json, «ok» es true o false.")
        cuerpo = {"de": str(d["de"]).strip(), "ok": d["ok"],
                  "comentario": str(d.get("comentario") or "").strip()[:1000]}
        r = _pedir("POST", f"/escuadron/pizarra/{args.id}/respuesta-por-correo", cuerpo)
        print(f"Pedido {r.get('id')}: {r.get('estado')}.")
    elif args.orden == "vincular-correo":
        d = _json(args.archivo, ("de", "correo_id", "casilla"))
        r = _pedir("POST", f"/escuadron/pizarra/{args.id}/vincular-correo",
                   {"de": str(d["de"]).strip(), "correo_id": str(d["correo_id"]).strip(),
                    "casilla": str(d["casilla"]).strip()})
        print(f"Pedido {r.get('id')}: ahora tiene enganchado ese mail (el plan le llega a quien lo escribió).")
    elif args.orden == "decidir-por-mail":
        r = decidir_por_mail(args.correo, args.pr, args.decision, args.pedido)
        print(json.dumps({"pedido": r.get("id"), "pr": args.pr, "decision": r.get("decision"),
                          "decision_pendiente": r.get("decision_pendiente"), "estado": r.get("estado"),
                          "nueva": r.get("nueva"), "tarjeta_nueva": r.get("tarjeta_nueva")}, ensure_ascii=False))
    elif args.orden == "plan":
        texto = args.texto if args.texto is not None else Path(args.archivo).read_text(encoding="utf-8")
        r = _pedir("PATCH", f"/escuadron/pizarra/{args.id}", {"plan": texto.strip(), "estado": "plan_listo"})
        print(f"Plan puesto en el pedido {r.get('id')}: le llega a quien lo pidió.")
        liberados = liberar_a_los_que_lo_pensaron(args.id, texto, args.consultados, r.get("agente"))
        print("En la oficina dejaron de pensarlo: " + (", ".join(liberados) or "nadie (la oficina no contestó)") + ".")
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
