"""El publicador de lo que Ivan decide en la pizarra (21/12/2026).

Ivan: «doy OK a producción, confirmo y no se hace nada… vuelve el mismo botón». Ahora lo hace solo, cada 5
minutos, .github/scripts/publicar_decisiones.py (workflow publicar-decisiones.yml). Acá se prueba cada caso del
paso 6 del skill pedidos-de-cambios con una plataforma falsa (un servidor HTTP de verdad, en esta PC, que hace de
la pizarra: entrar, leer y marcar) y un `gh` falso (que hace de GitHub: el PR, sus pruebas, la rama pruebas).
Sin red y sin base.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
REPO = "dueno/repo"
DUENO = "dueno"                 # el dueño del repo: los PR que arma Ivan con Claude en su PC
ESCUADRON = "escuadron-cuenta"  # la cuenta con la que las rutinas abren sus PR
CERO = "0" * 40
AHORA = datetime(2026, 12, 21, 16, 0, tzinfo=timezone.utc)
EMAIL, CLAVE, TOKEN = "agente@ejemplo.test", "clave-secreta-xyz", "token-secreto-123"
IVAN = "100+ivan-cuenta@users.noreply.github.com"


def _cargar_publicador():
    spec = importlib.util.spec_from_file_location("publicar_decisiones", RAIZ / ".github" / "scripts" / "publicar_decisiones.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # las dataclasses lo buscan ahí
    spec.loader.exec_module(modulo)
    return modulo


pub = _cargar_publicador()


# ---------------------------------------------------------------------------
# La plataforma falsa: la pizarra, por HTTP
# ---------------------------------------------------------------------------

class Pizarra:
    def __init__(self):
        self.pedidos: list[dict] = []
        self.marcas: list[dict] = []
        self.intentos = 0            # cuántas veces se intentó marcar (aunque la plataforma dijera que no)
        self.vistas: list = []       # el decision_at que mandó el publicador en cada marca
        self.lecturas = 0
        self.al_leer = None          # (pizarra, número de lectura) -> None: para cambiar algo en el medio
        self.antes_de_marcar = None  # (pizarra) -> None: Ivan cambia la decisión justo antes de que se marque
        self.falla_al_marcar = None  # (código, cuerpo)

    def decision(self, id_=7, decision="a_produccion", pr=f"https://github.com/{REPO}/pull/12", hace_min=2):
        self.pedidos.append({"id": id_, "titulo": "Un filtro por local", "estado": "para_ivan", "es_pedido_de_cambio": True,
                             "pr": pr, "decision": decision, "decision_pendiente": True, "decision_nota": "",
                             "decision_at": (AHORA - timedelta(minutes=hace_min)).isoformat()})
        return self


def _servidor(pizarra: Pizarra):
    class Pedido(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _responder(self, codigo, datos):
            cuerpo = json.dumps(datos).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def _cuerpo(self):
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

        def _con_permiso(self):
            if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                self._responder(401, {"detail": "Sin sesión"})
                return False
            return True

        def do_POST(self):
            if self.path == "/api/v1/auth/login":
                d = self._cuerpo()
                if d.get("email") == EMAIL and d.get("password") == CLAVE:
                    return self._responder(200, {"access_token": TOKEN})
                return self._responder(401, {"detail": "Mail o clave incorrectos"})
            self._responder(404, {})

        def do_GET(self):
            if self.path == "/api/v1/escuadron/pizarra" and self._con_permiso():
                pizarra.lecturas += 1
                if pizarra.al_leer:
                    pizarra.al_leer(pizarra, pizarra.lecturas)
                return self._responder(200, {"pedido": pizarra.pedidos, "plan": []})

        def do_PATCH(self):
            m = re.match(r"^/api/v1/escuadron/pizarra/(\d+)$", self.path)
            if not m or not self._con_permiso():
                return
            d = self._cuerpo()
            pizarra.intentos += 1
            if pizarra.falla_al_marcar:
                return self._responder(*pizarra.falla_al_marcar)
            if pizarra.antes_de_marcar:
                pizarra.antes_de_marcar(pizarra)
            p = next(x for x in pizarra.pedidos if x["id"] == int(m.group(1)))
            # Como la plataforma (escuadron_pizarra.cambiar): con la decisión que hizo, si ya no es la vigente, 409.
            vista = d.pop("decision_at", None)
            pizarra.vistas.append(vista)
            if vista is not None and (vista != p["decision_at"] or not p["decision_pendiente"]):
                return self._responder(409, {"detail": "Ivan cambió la decisión mientras se hacía"})
            pizarra.marcas.append({"id": p["id"], **d})
            p["decision_nota"] = d.get("decision_nota", "")
            if d.get("decision_resultado") == "hecha":
                p["decision_pendiente"] = False
            elif d.get("decision_resultado") == "no_se_pudo":
                p.update(decision=None, decision_at=None, decision_pendiente=False)
            if d.get("estado"):
                p["estado"] = d["estado"]
            self._responder(200, p)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Pedido)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    return srv


@pytest.fixture
def pizarra(monkeypatch):
    p = Pizarra()
    srv = _servidor(p)
    monkeypatch.setenv("VIP_API", f"http://127.0.0.1:{srv.server_address[1]}/api/v1")
    monkeypatch.setenv("VIP_EMAIL", EMAIL)
    monkeypatch.setenv("VIP_CLAVE", CLAVE)
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    yield p
    srv.shutdown()
    srv.server_close()


# ---------------------------------------------------------------------------
# El gh falso: GitHub
# ---------------------------------------------------------------------------

VERDE = [{"__typename": "CheckRun", "name": "Backend (pruebas)", "status": "COMPLETED", "conclusion": "SUCCESS"},
         {"__typename": "CheckRun", "name": "Frontend (pruebas)", "status": "COMPLETED", "conclusion": "SUCCESS"},
         {"__typename": "CheckRun", "name": "armar", "status": "COMPLETED", "conclusion": "FAILURE"}]


def _commit(sha, email=IVAN, login="ivan-cuenta", padres=("p",), mensaje="Un filtro por local"):
    return {"sha": sha, "padres": list(padres), "email": email, "nombre": "Ivan" if login == "ivan-cuenta" else "Claude",
            "login": login, "mensaje": mensaje}


def _subida(tipo, quien, antes, despues, hace_min=60):
    """Una subida a la rama, como la da la actividad del repo después del --jq."""
    return {"tipo": tipo, "quien": quien, "antes": antes, "despues": despues,
            "cuando": (AHORA - timedelta(minutes=hace_min)).strftime("%Y-%m-%dT%H:%M:%SZ")}


class GhFalso:
    def __init__(self):
        self.prs: dict[int, dict] = {}
        self.ramas: dict[str, str] = {}
        self.pruebas: set[str] = set()
        self.armados: list[dict] = []
        self.llamadas: list[list[str]] = []
        self.creados: list[dict] = []
        self.cerrados: dict[int, str] = {}
        self.al_armar = "entra"       # «entra», «no_entra» o «tarda»
        self.falla_merge: str | None = None
        self.al_armar_hook = None     # () -> None: algo que pasa mientras se arma pruebas
        # Cuándo llegó cada commit (el primer workflow que lanzó): por defecto, una hora antes de que Ivan decidiera.
        self.llegadas: dict[str, str] = {}
        # El árbol (el contenido) de cada commit: por defecto, uno distinto por commit.
        self.arboles: dict[str, str] = {}
        # Lo que cambió cada subida (compare antes...después), por (antes, después).
        self.cambios: dict[tuple[str, str], list[str]] = {}
        self.falla_ci: str | None = None  # lo que dice GitHub si no deja lanzar el CI en main
        # Lo que va pasando en el medio de cada lectura del PR (n, número de lectura) -> None: un push, por ejemplo.
        self.al_leer_pr = None

    def pr(self, n=12, mergeables=None, **extra):
        """`mergeables`: lo que contesta GitHub en cada `pr view`, uno por lectura (el último se repite)."""
        datos = {"state": "OPEN", "isDraft": False, "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN",
                 "headRefOid": "cabeza1", "headRefName": "dia/2026-12-21-pedido-7", "isCrossRepository": False,
                 "statusCheckRollup": VERDE, "labels": [], "title": "☀️ Pedido #7: Un filtro por local",
                 "author": {"login": ESCUADRON, "is_bot": False}, "baseRefName": "main",
                 "archivos": ["frontend/app/precios/page.tsx"], "commits": [_commit("cabeza1")]}
        datos.update(extra)
        if mergeables:
            datos["mergeables"] = list(mergeables)
            datos["mergeable"] = mergeables[0]
        self.prs[n] = datos
        self.ramas[datos["headRefName"]] = datos["headRefOid"]
        return self

    def hizo(self, *prefijo: str) -> bool:
        return any(c[: len(prefijo)] == list(prefijo) for c in self.llamadas)

    def __call__(self, args, entrada=None):
        self.llamadas.append(args)
        ok = lambda salida="": (0, salida, "")  # noqa: E731
        if args[:2] == ["pr", "view"]:
            p = self.prs[int(args[2])]
            p["lecturas"] = p.get("lecturas", 0) + 1
            if p.get("mergeables"):
                p["mergeable"] = p["mergeables"].pop(0) if len(p["mergeables"]) > 1 else p["mergeables"][0]
            if self.al_leer_pr:
                self.al_leer_pr(int(args[2]), p["lecturas"])
            return ok(json.dumps({k: v for k, v in p.items()
                                  if k not in ("archivos", "commits", "subidas", "mergeables", "lecturas")}))
        if args[0] == "api":
            return self._api(args, entrada)
        if args[:2] == ["pr", "ready"]:
            self.prs[int(args[2])]["isDraft"] = False
            return ok()
        if args[:2] == ["label", "create"]:
            return ok()
        if args[:2] == ["pr", "edit"]:
            p = self.prs[int(args[2])]
            if "--add-label" in args:
                p["labels"] = p["labels"] + [{"name": "a-pruebas"}]
            if "--remove-label" in args:
                p["labels"] = [x for x in p["labels"] if x["name"] != "a-pruebas"]
            return ok()
        if args[:2] == ["pr", "close"]:
            n = int(args[2])
            self.prs[n]["state"] = "CLOSED"
            self.cerrados[n] = args[args.index("--comment") + 1]
            return ok()
        if args[:3] == ["workflow", "run", "armar-pruebas.yml"]:
            termino = self.al_armar != "tarda"
            self.armados.insert(0, {"status": "completed" if termino else "in_progress",
                                    "conclusion": "success" if termino else "", "createdAt": AHORA.isoformat()})
            if self.al_armar == "entra":
                self.pruebas |= {p["headRefOid"] for p in self.prs.values() if p["state"] == "OPEN" and not p["isDraft"]
                                 and any(x["name"] == "a-pruebas" for x in p["labels"])}
            if self.al_armar_hook:
                self.al_armar_hook()
            return ok()
        if args[:3] == ["workflow", "run", "ci.yml"]:
            if self.falla_ci:
                return 1, "", self.falla_ci
            return ok()
        if args[:2] == ["run", "list"]:
            return ok(json.dumps(self.armados))
        if args[:2] == ["pr", "merge"]:
            p = self.prs[int(args[2])]
            assert "--rebase" in args, "se publica con rebase (conserva el autor de cada commit)"
            if self.falla_merge:
                return 1, "", self.falla_merge
            if args[args.index("--match-head-commit") + 1] != p["headRefOid"]:
                return 1, "", "GraphQL: Head branch was modified. Review and try the merge again."
            p["state"] = "MERGED"
            return ok()
        raise AssertionError(f"gh {args} no está en el gh falso")

    def _api(self, args, entrada):
        ok = lambda salida="": (0, salida, "")  # noqa: E731
        ruta = next(a for a in args[1:] if a.startswith("repos/"))
        assert ruta.startswith(f"repos/{REPO}/"), ruta
        resto = ruta[len(f"repos/{REPO}/"):]
        if m := re.fullmatch(r"pulls/(\d+)/files", resto):
            return ok("\n".join(self.prs[int(m.group(1))]["archivos"]) + "\n")
        if m := re.fullmatch(r"pulls/(\d+)/commits", resto):
            return ok(json.dumps(self.prs[int(m.group(1))]["commits"]) + "\n")
        if m := re.fullmatch(r"actions/runs\?head_sha=(\w+)&per_page=100", resto):
            # Lo que da el --jq: la primera fecha, o nada si ese commit no lanzó ningún workflow.
            llegada = self.llegadas.get(m.group(1), (AHORA - timedelta(hours=1)).isoformat())
            return ok(f"{llegada}\n" if llegada else "")
        if m := re.fullmatch(r"activity\?ref=refs/heads/(.+)&per_page=100", resto):
            # Lo que da el --jq: quién subió cada cosa a la rama. Por defecto, quien abrió el PR la creó con la cabeza.
            p = next(x for x in self.prs.values() if x["headRefName"] == m.group(1))
            subidas = p.get("subidas") or [_subida("branch_creation", p["author"]["login"], CERO, p["headRefOid"])]
            return ok(json.dumps(list(reversed(subidas))) + "\n")  # GitHub da primero lo más nuevo
        jq = args[args.index("--jq") + 1] if "--jq" in args else ""
        if (m := re.fullmatch(r"compare/(\w+)\.\.\.(\w+)", resto)) and ".files" in jq:
            return ok(json.dumps(self.cambios.get((m.group(1), m.group(2)), [])) + "\n")
        if m := re.fullmatch(r"compare/([^.]+)\.\.\.pruebas", resto):
            return ok("ahead\n" if m.group(1) in self.pruebas else "diverged\n")
        if re.fullmatch(r"compare/main\.\.\.\w+", resto):
            return ok("base0\n")
        if m := re.fullmatch(r"git/commits/(\w+)", resto):
            return ok(self.arboles.get(m.group(1), f"arbol-{m.group(1)}") + "\n")
        if resto == "git/commits" and "POST" in args:
            self.creados.append(json.loads(entrada))
            return ok("firmado1\n")
        if m := re.fullmatch(r"git/ref/heads/(.+)", resto):
            return ok(self.ramas[m.group(1)] + "\n")
        if (m := re.fullmatch(r"git/refs/heads/(.+)", resto)) and "PATCH" in args:
            sha = next(a for a in args if a.startswith("sha="))[4:]
            self.ramas[m.group(1)] = sha
            for p in self.prs.values():
                if p["headRefName"] == m.group(1):
                    p["headRefOid"] = sha
            return ok()
        raise AssertionError(f"gh {args} no está en el gh falso")


class Reloj:
    def __init__(self):
        self.t = 0.0

    def dormir(self, s):
        self.t += s

    def ahora(self):
        return self.t


def _vuelta(gh: GhFalso, autor=None, pueden=None, reloj=None):
    return pub.vuelta(_armar_vuelta(gh, reloj or Reloj(), autor, pueden))


def _armar_vuelta(gh: GhFalso, reloj: Reloj, autor=None, pueden=None):
    return pub.Vuelta(plataforma=pub.Plataforma(), gh=pub.GitHub(REPO, correr=gh),
                      autor=autor if autor is not None else pub.Autor(email=IVAN, logins={"ivan-cuenta"}),
                      ahora=AHORA, dormir=reloj.dormir, reloj=reloj.ahora, ahora_real=lambda: AHORA,
                      pueden_cambiar_reglas=pueden if pueden is not None else {DUENO})


# ---------------------------------------------------------------------------
# A producción
# ---------------------------------------------------------------------------

def test_a_produccion_con_todo_en_verde_se_publica_y_la_tarjeta_pasa_a_hecho(pizarra):
    pizarra.decision()
    gh = GhFalso().pr()
    assert _vuelta(gh) == 1
    assert gh.prs[12]["state"] == "MERGED"
    assert ["pr", "merge", "12", "--repo", REPO, "--rebase", "--match-head-commit", "cabeza1"] in gh.llamadas
    assert pizarra.marcas == [{"id": 7, "decision_resultado": "hecha", "estado": "hecho",
                               "decision_nota": "Publicado: ya está en la plataforma (Render y Vercel tardan unos minutos)."}]
    # Lo que hace el GITHUB_TOKEN no dispara otros workflows: el entorno de pruebas se rearma a mano.
    assert gh.hizo("workflow", "run", "armar-pruebas.yml")
    assert not gh.creados, "si el PR ya es de Ivan, no se toca"


def test_lo_ya_marcado_no_se_repite_en_la_vuelta_siguiente(pizarra):
    pizarra.decision()
    gh = GhFalso().pr()
    _vuelta(gh)
    antes = len(gh.llamadas)
    assert _vuelta(gh) == 0
    assert len(gh.llamadas) == antes and len(pizarra.marcas) == 1


def test_a_produccion_ya_mergeado_igual_se_marca_hecho(pizarra):
    pizarra.decision()
    gh = GhFalso().pr(state="MERGED")
    _vuelta(gh)
    assert not gh.hizo("pr", "merge")
    assert pizarra.marcas[0]["decision_resultado"] == "hecha" and pizarra.marcas[0]["estado"] == "hecho"
    assert pizarra.marcas[0]["decision_nota"] == "Ya estaba publicado."


def test_a_produccion_un_borrador_pasa_a_listo_y_se_publica(pizarra):
    pizarra.decision()
    gh = GhFalso().pr(isDraft=True)
    _vuelta(gh)
    assert gh.hizo("pr", "ready", "12") and gh.prs[12]["state"] == "MERGED"
    assert gh.llamadas.index(["pr", "ready", "12", "--repo", REPO]) < next(
        i for i, c in enumerate(gh.llamadas) if c[:2] == ["pr", "merge"])


def test_a_produccion_con_pruebas_en_rojo_no_se_publica_y_dice_cuales(pizarra):
    pizarra.decision()
    rojo = [{"__typename": "CheckRun", "name": "Backend (pruebas)", "status": "COMPLETED", "conclusion": "FAILURE"},
            {"__typename": "CheckRun", "name": "Frontend (pruebas)", "status": "COMPLETED", "conclusion": "SUCCESS"}]
    gh = GhFalso().pr(statusCheckRollup=rojo)
    _vuelta(gh)
    assert not gh.hizo("pr", "merge")
    marca = pizarra.marcas[0]
    assert marca["decision_resultado"] == "no_se_pudo" and "estado" not in marca
    assert marca["decision_nota"].startswith("No se publicó: las pruebas del PR están en rojo (Backend (pruebas))")
    # Los botones vuelven, con el porqué.
    assert pizarra.pedidos[0]["decision"] is None and pizarra.pedidos[0]["estado"] == "para_ivan"


def test_a_produccion_con_las_pruebas_corriendo_espera_a_la_proxima_vuelta(pizarra):
    pizarra.decision(hace_min=3)
    corriendo = [{"__typename": "CheckRun", "name": "Backend (pruebas)", "status": "IN_PROGRESS", "conclusion": ""},
                 {"__typename": "StatusContext", "context": "Vercel", "state": "SUCCESS"}]
    gh = GhFalso().pr(statusCheckRollup=corriendo)
    assert _vuelta(gh) == 0
    assert not gh.hizo("pr", "merge") and pizarra.marcas == []
    assert pizarra.pedidos[0]["decision_pendiente"] is True


def test_a_produccion_si_las_pruebas_no_terminan_en_40_minutos_lo_cuenta(pizarra):
    pizarra.decision(hace_min=45)
    gh = GhFalso().pr(statusCheckRollup=[{"__typename": "CheckRun", "name": "Backend", "status": "QUEUED"}])
    _vuelta(gh)
    assert not gh.hizo("pr", "merge")
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert "40 minutos" in pizarra.marcas[0]["decision_nota"]


def test_lo_que_ivan_decidio_por_mail_espera_desde_que_llego_a_la_pizarra(pizarra):
    """La palabra clave de un mail (22/12/2026) tiene la hora del mail, y la rutina del correo la pasa a la pizarra
    hasta una hora después (o a la mañana siguiente). Los 40 minutos se cuentan desde que llegó (`decision_llego`):
    si no, un mail de anoche con GitHub todavía mirando si choca con main volvía enseguida como «no se pudo»."""
    pizarra.decision(hace_min=12 * 60)
    pizarra.pedidos[0]["decision_llego"] = (AHORA - timedelta(minutes=3)).isoformat()
    gh = GhFalso().pr(mergeable="UNKNOWN")
    gh.llegadas["cabeza1"] = (AHORA - timedelta(hours=13)).isoformat()  # el PR, como lo vio Ivan en el mail
    assert _vuelta(gh) == 0
    assert pizarra.marcas == [] and pizarra.pedidos[0]["decision_pendiente"] is True
    # Pasados los 40 minutos desde que llegó, sí se cuenta.
    pizarra.pedidos[0]["decision_llego"] = (AHORA - timedelta(minutes=41)).isoformat()
    _vuelta(gh)
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo" and "40 minutos" in pizarra.marcas[0]["decision_nota"]


def test_cuanto_hace_que_espera_una_decision():
    dec = {"decision_at": (AHORA - timedelta(minutes=90)).isoformat()}
    assert pub.minutos_esperando(dec, AHORA) == 90
    assert pub.minutos_esperando({**dec, "decision_llego": (AHORA - timedelta(minutes=5)).isoformat()}, AHORA) == 5
    assert pub.minutos_esperando({}, AHORA) == 0 and pub.minutos_esperando({"decision_llego": "x"}, AHORA) == 0
    # La revisión del 22/12/2026: `actualizado` cambia con cualquier cosa que se le toque a la tarjeta (un título,
    # el detalle) y estiraba la espera sin fin. Ya no cuenta.
    assert pub.minutos_esperando({**dec, "actualizado": (AHORA - timedelta(minutes=1)).isoformat()}, AHORA) == 90


def test_tocar_la_tarjeta_no_estira_la_espera(pizarra):
    pizarra.decision(hace_min=41)
    pizarra.pedidos[0]["decision_llego"] = (AHORA - timedelta(minutes=41)).isoformat()
    pizarra.pedidos[0]["actualizado"] = (AHORA - timedelta(minutes=1)).isoformat()  # alguien le cambió el título
    gh = GhFalso().pr(mergeable="UNKNOWN")
    gh.llegadas["cabeza1"] = (AHORA - timedelta(hours=1)).isoformat()
    _vuelta(gh)
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo" and "40 minutos" in pizarra.marcas[0]["decision_nota"]


# ---------------------------------------------------------------------------
# GitHub todavía mirando si choca con main (UNKNOWN): se reintenta en la misma vuelta (28/12/2026)
# ---------------------------------------------------------------------------

def test_unknown_que_se_resuelve_en_segundos_se_publica_aunque_pase_el_plazo(pizarra):
    """Antes, un UNKNOWN esperaba a la vuelta siguiente y, pasados los 40 minutos, la decisión volvía como «no se
    pudo» aunque GitHub lo resolviera a los pocos segundos."""
    pizarra.decision(hace_min=45)
    gh = GhFalso().pr(mergeables=["UNKNOWN", "UNKNOWN", "MERGEABLE"])
    reloj = Reloj()
    assert _vuelta(gh, reloj=reloj) == 1
    assert gh.prs[12]["state"] == "MERGED"
    assert ["pr", "merge", "12", "--repo", REPO, "--rebase", "--match-head-commit", "cabeza1"] in gh.llamadas
    assert pizarra.marcas[0]["decision_resultado"] == "hecha" and pizarra.marcas[0]["estado"] == "hecho"
    assert gh.prs[12]["lecturas"] == 3 and reloj.t == 2 * pub.ESPERA_UNKNOWN_S


def test_unknown_que_pasa_a_choque_dice_que_choca(pizarra):
    pizarra.decision()
    gh = GhFalso().pr(mergeables=["UNKNOWN", "CONFLICTING"])
    _vuelta(gh)
    assert not gh.hizo("pr", "merge") and gh.prs[12]["state"] == "OPEN"
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert "choca con main" in pizarra.marcas[0]["decision_nota"]


def test_unknown_que_no_se_resuelve_espera_sin_colgarse(pizarra):
    pizarra.decision(hace_min=2)
    gh = GhFalso().pr(mergeable="UNKNOWN")
    reloj = Reloj()
    assert _vuelta(gh, reloj=reloj) == 0
    assert not gh.hizo("pr", "merge") and pizarra.marcas == []
    assert pizarra.pedidos[0]["decision_pendiente"] is True
    assert gh.prs[12]["lecturas"] <= 7, "una lectura de entrada y como mucho 6 reintentos"
    assert reloj.t <= 60


def test_unknown_y_la_rama_cambia_en_el_medio_espera_sin_publicar(pizarra):
    pizarra.decision(hace_min=2)
    gh = GhFalso().pr(mergeable="UNKNOWN")

    def push(n, lectura):
        if lectura == 3:  # alguien sube un commit mientras GitHub calcula
            gh.prs[n].update(headRefOid="cabeza2", mergeable="MERGEABLE")
    gh.al_leer_pr = push
    assert _vuelta(gh) == 0
    assert not gh.hizo("pr", "merge") and gh.prs[12]["state"] == "OPEN"
    assert pizarra.marcas == [] and gh.prs[12]["lecturas"] == 3
    # El motivo, mirando la decisión sola: espera (sin plazo propio), no «no se pudo».
    gh.prs[12].update(headRefOid="cabeza1", mergeable="UNKNOWN", lecturas=0)
    r = pub.procesar(pizarra.pedidos[0], _armar_vuelta(gh, Reloj()))
    assert isinstance(r, pub.Esperar) and r.motivo == "la rama del PR cambió mientras se miraba"
    assert not gh.hizo("pr", "merge")


def test_publicar_lanza_el_ci_en_main(pizarra):
    """Lo que publica el GITHUB_TOKEN no dispara el CI de main (push): el publicador lo lanza a mano."""
    pizarra.decision()
    gh = GhFalso().pr()
    assert _vuelta(gh) == 1
    assert gh.hizo("workflow", "run", "ci.yml")
    assert ["workflow", "run", "ci.yml", "--repo", REPO, "--ref", "main"] in gh.llamadas


def test_si_no_puede_lanzar_el_ci_igual_queda_publicado(pizarra, capsys):
    pizarra.decision()
    gh = GhFalso().pr()
    gh.falla_ci = "HTTP 403: Resource not accessible by integration"
    assert _vuelta(gh) == 1
    assert gh.prs[12]["state"] == "MERGED" and gh.hizo("workflow", "run", "ci.yml")
    assert pizarra.marcas[0]["decision_resultado"] == "hecha" and pizarra.marcas[0]["estado"] == "hecho"
    assert "no pude lanzar el CI en main" in capsys.readouterr().out


def test_ci_acepta_workflow_dispatch():
    """Sin `workflow_dispatch` en ci.yml, `gh workflow run ci.yml` da error; sin `actions: write`, el token no puede."""
    ci = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    publicador = (RAIZ / ".github" / "workflows" / "publicar-decisiones.yml").read_text(encoding="utf-8")
    on = ci.split("\njobs:")[0]
    assert re.search(r"^\s+workflow_dispatch:", on, re.M), "ci.yml tiene que aceptar que lo lancen a mano"
    assert re.search(r"^\s+actions:\s*write\b", publicador, re.M)
    crons = re.findall(r'^\s+- cron:\s*"([^"]+)"', publicador, re.M)
    assert len(crons) == 2 and crons[0] == "2-59/5 * * * *"
    # El de respaldo dispara en otros minutos: si cae dentro de la serie del principal, no respalda nada.
    principal = set(range(2, 60, 5))
    respaldo = {int(m) for m in crons[1].split()[0].split(",")}
    assert respaldo and not respaldo & principal, f"el respaldo {sorted(respaldo)} cae en la serie del principal"
    assert crons[1].split()[1:] == ["*", "*", "*", "*"]


def test_unknown_y_lo_mergean_a_mano_en_el_medio_espera_sin_plazo_y_despues_lo_cuenta_hecho(pizarra):
    """Ivan lo mergea en GitHub mientras el publicador espera el UNKNOWN: pasados los 40 minutos no tiene que decir
    «No se publicó»; la vuelta siguiente lo ve mergeado y lo marca hecho."""
    pizarra.decision(hace_min=45)
    gh = GhFalso().pr(mergeable="UNKNOWN")

    def merge_a_mano(n, lectura):
        if lectura == 2:
            gh.prs[n]["state"] = "MERGED"
    gh.al_leer_pr = merge_a_mano
    r = pub.procesar(pizarra.pedidos[0], _armar_vuelta(gh, Reloj()))
    assert isinstance(r, pub.Esperar) and r.sin_plazo and "dejó de estar abierto" in r.motivo
    assert not gh.hizo("pr", "merge") and gh.prs[12]["lecturas"] == 2
    gh.al_leer_pr = None
    assert _vuelta(gh) == 1
    assert pizarra.marcas[0]["decision_resultado"] == "hecha" and pizarra.marcas[0]["estado"] == "hecho"
    assert pizarra.marcas[0]["decision_nota"] == pub.NOTA_YA_PUBLICADO


def test_por_mail_se_publica_lo_que_traia_el_informe_que_contesto(pizarra):
    """La revisión del 22/12/2026: Ivan decide sobre el informe, que salió horas antes que su respuesta. Lo que llegó
    al PR en el medio (una rutina que lo junta con main) no lo vio: no se publica con su «A PRODUCCIÓN»."""
    pizarra.decision(hace_min=10)
    pizarra.pedidos[0]["decision_corte"] = (AHORA - timedelta(hours=8)).isoformat()  # cuando salió el informe
    gh = GhFalso().pr(headRefOid="cabeza2", commits=[_commit("cabeza2")])
    gh.llegadas["cabeza2"] = (AHORA - timedelta(hours=2)).isoformat()  # antes del mail, después del informe
    _vuelta(gh)
    assert not gh.hizo("pr", "merge") and gh.prs[12]["state"] == "OPEN"
    assert pizarra.marcas[0]["decision_nota"].startswith("No se publicó: el PR cambió después de tu decisión")
    # Lo que ya estaba cuando salió el informe, sí.
    assert pub.corte({"decision_at": "b", "decision_corte": "a"}) == "a" and pub.corte({"decision_at": "b"}) == "b"


def test_por_mail_lo_que_ya_estaba_cuando_salio_el_informe_se_publica(pizarra):
    pizarra.decision(hace_min=10)
    pizarra.pedidos[0]["decision_corte"] = (AHORA - timedelta(hours=8)).isoformat()
    antes = (AHORA - timedelta(hours=9)).isoformat()
    gh = GhFalso().pr(statusCheckRollup=[dict(c, startedAt=antes) for c in VERDE])
    gh.llegadas["cabeza1"] = antes
    _vuelta(gh)
    assert gh.prs[12]["state"] == "MERGED"


def test_a_produccion_sin_ninguna_prueba_en_verde_no_se_publica(pizarra):
    pizarra.decision()
    gh = GhFalso().pr(statusCheckRollup=[VERDE[2]])  # solo «armar», que no cuenta
    assert _vuelta(gh) == 0
    assert not gh.hizo("pr", "merge")


def test_a_produccion_si_choca_con_main_no_se_publica(pizarra):
    pizarra.decision()
    gh = GhFalso().pr(mergeable="CONFLICTING", mergeStateStatus="DIRTY")
    _vuelta(gh)
    assert not gh.hizo("pr", "merge")
    assert pizarra.marcas[0]["decision_nota"] == "No se publicó: el PR choca con main. Hay que actualizarlo; después decidí de nuevo."


def test_a_produccion_si_cambia_workflows_lo_publica_ivan(pizarra):
    pizarra.decision()
    gh = GhFalso().pr(archivos=["backend/app/main.py", ".github/workflows/ci.yml"])
    _vuelta(gh)
    assert not gh.hizo("pr", "merge")
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert "cambia los workflows" in pizarra.marcas[0]["decision_nota"]


@pytest.mark.parametrize("archivo", [
    ".claude/skills/pedidos-de-cambios/scripts/pedidos.py",      # su decisiones_pendientes decide qué se mergea
    ".github/scripts/publicar_decisiones.py",                    # este publicador
    "docs/equipo-nocturno/EQUIPO.md",                            # «Libertad y límites»
    "docs/equipo-nocturno/rutinas/el-dia.md",
    ".claude/agents/tomas-logica.md",
    ".claude/skills/el-dia-del-escuadron/scripts/equipo.py",     # los candados y el presupuesto
    "backend/app/services/escuadron_pizarra.py",                 # quién aprueba qué
])
def test_a_produccion_lo_que_cambia_las_reglas_del_escuadron_lo_publica_ivan(pizarra, archivo):
    """La revisión del 22/12/2026: el equipo podía cambiar con un PR su propio control (el publicador corre desde main
    e importa pedidos.py) y sus límites, dentro de «Lo del día», y con A PRODUCCIÓN el publicador lo mergeaba."""
    pizarra.decision()
    gh = GhFalso().pr(archivos=["frontend/app/page.tsx", archivo])
    _vuelta(gh)
    assert not gh.hizo("pr", "merge")
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert "lo publicás vos en GitHub" in pizarra.marcas[0]["decision_nota"]
    assert "es un PR del Escuadrón" in pizarra.marcas[0]["decision_nota"]
    assert archivo in pizarra.marcas[0]["decision_nota"] or "…" in pizarra.marcas[0]["decision_nota"]


def test_las_reglas_son_estos_archivos_y_no_el_resto():
    assert pub.cambia_las_reglas(["backend/app/services/precios.py", "frontend/app/page.tsx",
                                 ".claude/skills/recorrido-humano/SKILL.md", "docs/equipo-nocturno/CONTEXTO.md"]) == []
    assert pub.cambia_las_reglas(["docs/equipo-nocturno/EQUIPO.md", "docs/equipo-nocturno/EQUIPO.md.bak"]) == [
        "docs/equipo-nocturno/EQUIPO.md"]


# ---------------------------------------------------------------------------
# Quién puede cambiar las reglas (22/12/2026)
# ---------------------------------------------------------------------------
# Ivan: los PR que arma con Claude en su PC tocan seguido las reglas (#253 tocó .claude/agents/ramiro-tester.md) y
# quiere que todo salga por la pizarra o el mail. El freno queda para los PR del Escuadrón (las rutinas abren con
# otra cuenta) y para lo que otro le suba a un PR del dueño.

REGLA = ".claude/agents/ramiro-tester.md"


def _pr_del_dueno(gh: GhFalso, **extra) -> GhFalso:
    return gh.pr(author={"login": DUENO, "is_bot": False}, archivos=["frontend/app/page.tsx", REGLA], **extra)


def test_un_pr_del_dueno_que_toca_las_reglas_sale_por_la_pizarra_y_lo_avisa(pizarra):
    pizarra.decision()
    gh = _pr_del_dueno(GhFalso())
    _vuelta(gh)
    assert gh.prs[12]["state"] == "MERGED"
    marca = pizarra.marcas[0]
    assert marca["decision_resultado"] == "hecha" and marca["estado"] == "hecho"
    assert marca["decision_nota"].startswith(pub.NOTA_PUBLICADO)
    assert f"Cambia cómo trabaja el Escuadrón ({REGLA})" in marca["decision_nota"]


def test_lo_que_no_toca_las_reglas_no_lleva_el_aviso_ni_mira_quien_subio(pizarra):
    pizarra.decision()
    gh = GhFalso().pr()  # de las rutinas, sin reglas: se publica como siempre
    _vuelta(gh)
    assert pizarra.marcas[0]["decision_nota"] == pub.NOTA_PUBLICADO
    assert not any("activity" in " ".join(c) for c in gh.llamadas)


def test_el_pr_del_escuadron_que_toca_las_reglas_no_se_publica_aunque_sus_commits_digan_ser_del_dueno(pizarra):
    # El nombre y el mail de un commit se ponen a mano: cuenta quién abrió el PR.
    pizarra.decision()
    gh = GhFalso().pr(archivos=[REGLA], commits=[_commit("cabeza1", login=DUENO)])
    _vuelta(gh)
    assert not gh.hizo("pr", "merge")
    assert pizarra.marcas[0]["decision_nota"].startswith("Este lo publicás vos en GitHub: es un PR del Escuadrón")


def test_los_commits_del_dueno_traen_la_cuenta_de_las_rutinas_y_no_importa(pizarra):
    """Lo que se vio en #251, #252 y #253: los commits que Ivan hace con Claude en su PC llevan su gmail, y GitHub
    los da con la misma cuenta que los de las rutinas (author.login). Por eso no se mira el autor del commit sino
    quién subió cada cosa a la rama: el dueño."""
    pizarra.decision()
    gh = _pr_del_dueno(GhFalso(), commits=[_commit("c1", login=ESCUADRON), _commit("cabeza1", login=ESCUADRON,
                                                                                  padres=("c1",))])
    gh.prs[12]["subidas"] = [_subida("branch_creation", DUENO, CERO, "c1", 90),
                             _subida("push", DUENO, "c1", "cabeza1", 30)]
    _vuelta(gh)
    assert gh.prs[12]["state"] == "MERGED"


def test_un_commit_de_otro_que_cambia_las_reglas_en_un_pr_del_dueno_no_se_publica(pizarra):
    pizarra.decision()
    gh = _pr_del_dueno(GhFalso())
    gh.prs[12]["subidas"] = [_subida("branch_creation", DUENO, CERO, "c1", 90),
                             _subida("push", ESCUADRON, "c1", "cabeza1", 30)]
    gh.cambios[("c1", "cabeza1")] = [REGLA, "frontend/app/page.tsx"]
    _vuelta(gh)
    assert not gh.hizo("pr", "merge") and gh.prs[12]["state"] == "OPEN"
    marca = pizarra.marcas[0]
    assert marca["decision_resultado"] == "no_se_pudo"
    assert marca["decision_nota"] == (
        f"No se publicó: el PR es tuyo, pero {ESCUADRON} le subió cambios a cómo trabaja el Escuadrón ({REGLA}), y "
        "eso solo lo cambia quien puede cambiar las reglas. Miralo en GitHub y, si va, mergealo vos.")


def test_un_commit_de_otro_que_no_toca_las_reglas_no_frena_el_pr_del_dueno(pizarra):
    pizarra.decision()
    gh = _pr_del_dueno(GhFalso())
    gh.prs[12]["subidas"] = [_subida("branch_creation", DUENO, CERO, "c1", 90),
                             _subida("push", ESCUADRON, "c1", "cabeza1", 30)]
    gh.cambios[("c1", "cabeza1")] = ["frontend/app/page.tsx"]
    _vuelta(gh)
    assert gh.prs[12]["state"] == "MERGED"


def test_una_rama_que_creo_otro_cuenta_entera(pizarra):
    # Otro creó la rama con la regla adentro y el dueño abrió el PR: lo de la creación es de quien la creó.
    pizarra.decision()
    gh = _pr_del_dueno(GhFalso())
    gh.prs[12]["subidas"] = [_subida("branch_creation", ESCUADRON, CERO, "cabeza1", 90)]
    gh.cambios[("main", "cabeza1")] = [REGLA]
    _vuelta(gh)
    assert not gh.hizo("pr", "merge")
    assert f"{ESCUADRON} le subió cambios a cómo trabaja el Escuadrón" in pizarra.marcas[0]["decision_nota"]


def test_lo_que_el_publicador_junta_a_nombre_de_ivan_no_cuenta_como_de_otro(pizarra):
    # Lo que se vio en #251: el publicador (github-actions[bot]) junta el PR en un commit con el mismo contenido.
    # Si GitHub después no lo dejó publicar, la rama vuelve a como estaba, también con el bot.
    pizarra.decision()
    gh = _pr_del_dueno(GhFalso())
    gh.prs[12]["subidas"] = [_subida("branch_creation", DUENO, CERO, "cabeza1", 90),
                             _subida("force_push", "github-actions[bot]", "cabeza1", "firmado0", 40),
                             _subida("force_push", "github-actions[bot]", "firmado0", "cabeza1", 39)]
    gh.arboles.update({"cabeza1": "arbol-igual", "firmado0": "arbol-igual"})
    _vuelta(gh)
    assert gh.prs[12]["state"] == "MERGED"


def test_si_github_todavia_no_muestra_la_ultima_subida_espera(pizarra):
    # La cabeza del PR todavía no aparece en la actividad: no se sabe quién la subió.
    pizarra.decision()
    gh = _pr_del_dueno(GhFalso())
    gh.prs[12]["subidas"] = [_subida("branch_creation", DUENO, CERO, "c1", 90)]
    assert _vuelta(gh) == 0
    assert not gh.hizo("pr", "merge") and pizarra.marcas == []


def test_la_lista_sale_de_la_variable_y_si_no_del_dueno_del_repo():
    assert pub.quienes_cambian_las_reglas({"QUIEN_CAMBIA_LAS_REGLAS": " Ana, @Beto ,,",
                                           "GITHUB_REPOSITORY_OWNER": DUENO}) == {"ana", "beto"}
    assert pub.quienes_cambian_las_reglas({"QUIEN_CAMBIA_LAS_REGLAS": " ", "GITHUB_REPOSITORY_OWNER": "Dueno"}) == {
        DUENO}
    assert pub.quienes_cambian_las_reglas({"GITHUB_REPOSITORY": REPO}) == {DUENO}  # fuera de Actions
    assert pub.quienes_cambian_las_reglas({}) == set()
    assert pub.quien_puede("DUENO", {DUENO}) and not pub.quien_puede("", {DUENO})


def test_sin_nadie_en_la_lista_lo_que_toca_las_reglas_lo_publica_ivan(pizarra):
    pizarra.decision()
    gh = _pr_del_dueno(GhFalso())
    _vuelta(gh, pueden=set())
    assert not gh.hizo("pr", "merge")
    assert pizarra.marcas[0]["decision_nota"].startswith("Este lo publicás vos en GitHub")


@pytest.mark.parametrize("variable, autor, publica", [
    ("", DUENO, True),             # sin la variable: el dueño del repo
    ("", ESCUADRON, False),
    ("ana", DUENO, False),         # con la variable, solo los de la lista (el dueño también tiene que estar)
    ("ana, dueno", DUENO, True),
    ("Ana", "ana", True),
])
def test_la_lista_por_variable_en_la_corrida(pizarra, monkeypatch, variable, autor, publica):
    monkeypatch.setenv("GITHUB_REPOSITORY_OWNER", DUENO)
    monkeypatch.setenv("QUIEN_CAMBIA_LAS_REGLAS", variable)
    monkeypatch.setenv("AUTOR_PUBLICA", IVAN)
    pizarra.decision()
    gh = GhFalso().pr(author={"login": autor}, archivos=[REGLA])
    monkeypatch.setattr(pub, "_correr_gh", gh)
    assert pub.main([]) == 0
    assert (gh.prs[12]["state"] == "MERGED") is publica


def test_las_subidas_que_cuentan():
    subidas = [_subida("branch_creation", ESCUADRON, CERO, "a", 300),   # otra rama con el mismo nombre
               _subida("branch_deletion", ESCUADRON, "a", CERO, 200),
               _subida("branch_creation", DUENO, CERO, "b", 100),
               _subida("push", ESCUADRON, "b", "c", 50),
               _subida("force_push", "Dueno", "c", "d", 40),             # pisó lo de otro: igual cuenta
               _subida("pr_merge", ESCUADRON, "x", "y", 10)]
    otras = pub.subidas_de_otros(list(reversed(subidas)), {DUENO})
    assert [(s["quien"], s["despues"]) for s in otras] == [(ESCUADRON, "c")]
    assert pub.subidas_de_otros(subidas, {DUENO, ESCUADRON}) == []


def test_de_las_reglas_del_pr_las_que_toco_una_subida():
    reglas = [REGLA, "docs/equipo-nocturno/EQUIPO.md"]
    assert pub.reglas_que_toco(["frontend/app/page.tsx", REGLA], reglas) == [REGLA]
    assert pub.reglas_que_toco(["docs/equipo-nocturno/CRITERIO.md"], reglas) == []  # no la lleva el PR
    # GitHub da hasta 300 archivos: si llegó al tope, no se sabe; que lo mire Ivan.
    assert pub.reglas_que_toco([f"a/{i}.py" for i in range(300)], reglas) == reglas
    assert pub.reglas_que_toco(None, reglas) == reglas


def test_a_produccion_un_pr_de_claude_se_publica_a_nombre_de_ivan_con_el_mismo_contenido(pizarra):
    pizarra.decision()
    commits = [_commit("c1", email="noreply@anthropic.com", login="claude", mensaje="Precios: el filtro\n\nCo-Authored-By: Claude <noreply@anthropic.com>"),
               _commit("cabeza1", email="noreply@anthropic.com", login="claude", padres=("c1",), mensaje="Precios: la prueba")]
    gh = GhFalso().pr(commits=commits)
    _vuelta(gh)
    creado = gh.creados[0]
    # El mismo árbol que pasó las pruebas, sobre la base del PR, a nombre de Ivan.
    assert creado["tree"] == "arbol-cabeza1" and creado["parents"] == ["base0"]
    assert creado["author"] == {"name": "Ivan", "email": IVAN}
    assert creado["message"].splitlines()[0] == "☀️ Pedido #7: Un filtro por local (#12)"
    assert "* Precios: el filtro" in creado["message"] and "* Precios: la prueba" in creado["message"]
    assert creado["message"].count("Co-Authored-By: Claude <noreply@anthropic.com>") == 1
    # Se publica justo ese commit.
    assert ["pr", "merge", "12", "--repo", REPO, "--rebase", "--match-head-commit", "firmado1"] in gh.llamadas
    assert gh.prs[12]["state"] == "MERGED"
    assert pizarra.marcas[0]["decision_resultado"] == "hecha"


def test_a_produccion_un_pr_con_merges_tambien_se_junta(pizarra):
    pizarra.decision()
    commits = [_commit("c1"), _commit("cabeza1", padres=("c1", "main1"), mensaje="Merge branch 'main'")]
    gh = GhFalso().pr(commits=commits)
    _vuelta(gh)
    assert gh.creados and "Merge branch" not in gh.creados[0]["message"]
    assert gh.prs[12]["state"] == "MERGED"


def test_a_produccion_de_claude_sin_autor_configurado_no_se_publica_ni_se_marca(pizarra):
    # Es de la configuración, no del PR: la decisión de Ivan queda (aunque pasen los 40 minutos) y se publica
    # apenas se carga el secreto. Antes volvían los botones con «Falta configurar el publicador» (21/12/2026).
    pizarra.decision(hace_min=50)
    gh = GhFalso().pr(commits=[_commit("cabeza1", email="noreply@anthropic.com", login="claude")])
    assert _vuelta(gh, autor=pub.Autor()) == 0
    assert not gh.hizo("pr", "merge") and not gh.creados
    assert pizarra.marcas == [] and pizarra.pedidos[0]["decision_pendiente"] is True
    # Con el secreto cargado, la vuelta siguiente lo publica.
    _vuelta(gh)
    assert gh.prs[12]["state"] == "MERGED" and pizarra.marcas[0]["decision_resultado"] == "hecha"


def test_sin_autor_publica_avisa_una_sola_vez_en_rojo_y_lo_demas_se_hace(pizarra, monkeypatch, capsys):
    # El hallazgo del 21/12/2026: el secreto no estaba cargado y cada «A producción» de un PR de las rutinas
    # terminaba en «no se pudo». Ahora: un ::error:: por corrida, en rojo, y lo que no lo necesita se hace igual.
    monkeypatch.delenv("AUTOR_PUBLICA", raising=False)
    monkeypatch.delenv("PUBLICA_COMO", raising=False)
    pizarra.decision(id_=7, pr=f"https://github.com/{REPO}/pull/12")
    pizarra.decision(id_=8, pr=f"https://github.com/{REPO}/pull/13")
    pizarra.decision(id_=9, decision="no", pr=f"https://github.com/{REPO}/pull/14")
    claude = [_commit("cabeza1", email="noreply@anthropic.com", login="claude")]
    gh = (GhFalso().pr(12, commits=claude)
          .pr(13, headRefName="dia/otra", commits=claude)
          .pr(14, headRefName="dia/tercera"))
    monkeypatch.setattr(pub, "_correr_gh", gh)
    assert pub.main([]) == 1
    salida = capsys.readouterr().out
    assert salida.count("::error::") == 1 and "AUTOR_PUBLICA" in salida
    assert not gh.hizo("pr", "merge") and not gh.creados
    assert [m["id"] for m in pizarra.marcas] == [9] and gh.prs[14]["state"] == "CLOSED"
    assert all(p["decision_pendiente"] for p in pizarra.pedidos if p["id"] in (7, 8))


def test_sin_autor_publica_y_nada_trabado_la_corrida_no_queda_en_rojo(pizarra, monkeypatch, capsys):
    monkeypatch.delenv("AUTOR_PUBLICA", raising=False)
    # Un PR que ya es de Ivan (su cuenta, por PUBLICA_COMO): no hace falta juntarlo a su nombre.
    monkeypatch.setenv("PUBLICA_COMO", "ivan-cuenta")
    pizarra.decision()
    gh = GhFalso().pr()
    monkeypatch.setattr(pub, "_correr_gh", gh)
    assert pub.main([]) == 0
    assert gh.prs[12]["state"] == "MERGED"
    assert capsys.readouterr().out.count("::error::") == 1


def test_a_produccion_si_github_no_lo_deja_la_rama_vuelve_a_como_estaba(pizarra):
    pizarra.decision()
    gh = GhFalso().pr(commits=[_commit("cabeza1", email="noreply@anthropic.com", login="claude")])
    gh.falla_merge = "GraphQL: Repository rule violations found"
    _vuelta(gh)
    assert gh.ramas["dia/2026-12-21-pedido-7"] == "cabeza1" and gh.prs[12]["headRefOid"] == "cabeza1"
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert "Repository rule violations" in pizarra.marcas[0]["decision_nota"]


def test_si_ivan_cambio_la_decision_en_el_medio_no_se_toca_nada(pizarra):
    pizarra.decision()

    def cambia(p, lectura):
        if lectura == 2:  # la segunda lectura es la de justo antes de publicar
            p.pedidos[0].update(decision="no", decision_at=AHORA.isoformat())
    pizarra.al_leer = cambia
    gh = GhFalso().pr()
    _vuelta(gh)
    assert not gh.hizo("pr", "merge") and pizarra.marcas == []


def test_una_decision_vieja_que_ivan_cambio_no_se_marca_aunque_pase_el_plazo(pizarra):
    # Sin esto, «no se pudo» de la decisión vieja borraría la nueva.
    pizarra.decision(hace_min=50)

    def cambia(p, lectura):
        if lectura == 2:
            p.pedidos[0].update(decision="a_pruebas", decision_at=AHORA.isoformat())
    pizarra.al_leer = cambia
    gh = GhFalso().pr()
    _vuelta(gh)
    assert pizarra.marcas == [] and pizarra.pedidos[0]["decision"] == "a_pruebas"


@pytest.mark.parametrize("nueva", ["a_produccion", "no"])
@pytest.mark.parametrize("al_armar", ["entra", "no_entra"])
def test_si_ivan_cambia_la_decision_mientras_se_arma_pruebas_no_se_marca_la_nueva(pizarra, nueva, al_armar):
    # La revisión del 21/12/2026: «A pruebas» y, con «Cambiar mi decisión», «A producción» (o «No») mientras el
    # publicador espera el armado (hasta 240 s). Antes se marcaba la nueva como hecha con la nota de pruebas (o
    # el «no se pudo» la borraba), sin publicar ni cerrar nada.
    pizarra.decision(decision="a_pruebas")
    gh = GhFalso().pr()
    gh.al_armar = al_armar
    gh.al_armar_hook = lambda: pizarra.pedidos[0].update(decision=nueva, decision_at=AHORA.isoformat())
    assert _vuelta(gh) == 0
    assert pizarra.intentos == 0 and pizarra.marcas == []
    assert pizarra.pedidos[0]["decision"] == nueva and pizarra.pedidos[0]["decision_pendiente"] is True
    # La vuelta siguiente hace la nueva.
    gh.al_armar_hook = None
    _vuelta(gh)
    marca = pizarra.marcas[0]
    if nueva == "a_produccion":
        assert gh.prs[12]["state"] == "MERGED" and marca["estado"] == "hecho"
    else:
        assert gh.prs[12]["state"] == "CLOSED" and marca["estado"] == "descartado"
    assert pizarra.vistas == [AHORA.isoformat()]


def test_si_ivan_la_cambia_justo_antes_de_marcar_la_plataforma_no_la_marca(pizarra, capsys):
    # Entre la última lectura y la marca: la plataforma compara el decision_at (409) y no marca nada.
    pizarra.decision(id_=7, decision="a_pruebas")
    pizarra.decision(id_=8, decision="no", pr=f"https://github.com/{REPO}/pull/13")
    gh = GhFalso().pr(12).pr(13, headRefName="dia/otra", headRefOid="cabeza2")

    def cambia(p):
        if p.intentos == 1:
            p.pedidos[0].update(decision="a_produccion", decision_at=AHORA.isoformat())
    pizarra.antes_de_marcar = cambia
    assert _vuelta(gh) == 1
    assert [m["id"] for m in pizarra.marcas] == [8]  # la otra se marcó igual
    assert pizarra.pedidos[0]["decision"] == "a_produccion" and pizarra.pedidos[0]["decision_pendiente"] is True
    assert "Ivan cambió la decisión mientras se hacía" in capsys.readouterr().out


def test_marcar_manda_la_decision_que_hizo():
    llamadas = []

    class P:
        def marcar_decidido(self, *args):
            llamadas.append(args)

        def _entrar(self):
            pass

    pub.Plataforma(pedidos=P()).decidido({"id": 7, "decision_at": "2026-12-21T15:58:00+00:00"}, "hecha", "Listo.", "hecho")
    assert llamadas == [(7, "hecha", "Listo.", "hecho", "2026-12-21T15:58:00+00:00")]


# ---------------------------------------------------------------------------
# Se publica lo que Ivan vio
# ---------------------------------------------------------------------------

def test_a_produccion_si_llego_un_commit_despues_de_la_decision_no_se_publica(pizarra):
    # La revisión del 21/12/2026: Ivan decide con la cabeza X y las pruebas corriendo; una rutina sube Y; con Y en
    # verde se publicaba Y, que Ivan nunca vio.
    pizarra.decision(hace_min=10)
    gh = GhFalso().pr(headRefOid="cabeza2", commits=[_commit("cabeza2")])
    gh.llegadas["cabeza2"] = (AHORA - timedelta(minutes=7)).isoformat()
    _vuelta(gh)
    assert not gh.hizo("pr", "merge") and gh.prs[12]["state"] == "OPEN"
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert pizarra.marcas[0]["decision_nota"] == "No se publicó: el PR cambió después de tu decisión. Miralo y decidí de nuevo."


def test_a_produccion_si_las_pruebas_del_commit_arrancaron_despues_de_la_decision_no_se_publica(pizarra):
    # Sin workflows de ese commit a la vista, alcanza con que la primera prueba haya arrancado después.
    pizarra.decision(hace_min=10)
    despues = (AHORA - timedelta(minutes=5)).isoformat()
    verde = [dict(c, startedAt=despues) for c in VERDE]
    gh = GhFalso().pr(statusCheckRollup=verde)
    gh.llegadas["cabeza1"] = ""
    _vuelta(gh)
    assert not gh.hizo("pr", "merge")
    assert pizarra.marcas[0]["decision_nota"].startswith("No se publicó: el PR cambió después de tu decisión")


def test_a_produccion_con_las_pruebas_corriendo_desde_antes_de_la_decision_se_publica_cuando_terminan(pizarra):
    pizarra.decision(hace_min=10)
    antes = (AHORA - timedelta(minutes=12)).isoformat()
    gh = GhFalso().pr(statusCheckRollup=[dict(c, startedAt=antes) for c in VERDE])
    gh.llegadas["cabeza1"] = (AHORA - timedelta(minutes=13)).isoformat()
    _vuelta(gh)
    assert gh.prs[12]["state"] == "MERGED"


def test_cuando_llego_la_cabeza_del_pr():
    decidio = (AHORA - timedelta(minutes=10)).isoformat()
    antes, despues = (AHORA - timedelta(minutes=12)).isoformat(), (AHORA - timedelta(minutes=5)).isoformat()
    assert pub.llego_despues(decidio, [], despues)
    assert not pub.llego_despues(decidio, [], antes)
    # Lo más temprano que se sabe: alcanza con una prueba que arrancó antes.
    assert not pub.llego_despues(decidio, [{"name": "Backend", "startedAt": antes}], despues)
    # «armar» y «soltar» corren por la etiqueta, después: no dicen cuándo llegó el commit.
    assert pub.llego_despues(decidio, [{"name": "soltar", "startedAt": antes}], despues)
    # Lo que gh da a lo que no arrancó («0001-01-01») no cuenta; sin datos, no se sabe.
    assert pub.llego_despues(decidio, [{"name": "Backend", "startedAt": "0001-01-01T00:00:00Z"}], despues)
    assert not pub.llego_despues(decidio, [{"name": "Backend", "startedAt": "0001-01-01T00:00:00Z"}], "")
    assert not pub.llego_despues(None, [], despues)
    assert pub.llego_despues(decidio, [{"__typename": "StatusContext", "context": "Vercel", "createdAt": despues}], "")


def test_si_la_tarjeta_paso_a_otro_pr_no_se_publica_ese(pizarra):
    # La revisión del 21/12/2026: la tarjeta cambia de PR después de la decisión (pedidos.py estado N para_ivan
    # --pr …/pull/99) y se publicaba el 99, que Ivan nunca decidió.
    pizarra.decision()

    def cambia(p, lectura):
        if lectura == 2:
            p.pedidos[0]["pr"] = f"https://github.com/{REPO}/pull/99"
    pizarra.al_leer = cambia
    gh = GhFalso().pr(12).pr(99, headRefName="dia/otro", headRefOid="cabeza9")
    _vuelta(gh)
    assert not gh.hizo("pr", "merge") and pizarra.marcas == []
    assert gh.prs[99]["state"] == "OPEN" and gh.prs[12]["state"] == "OPEN"


def test_a_produccion_un_pr_de_otro_repositorio_nunca_se_publica(pizarra):
    # Aunque sus commits digan ser de Ivan (su mail ya es público en el historial de main): lo que su dueño suba
    # después de la decisión se publicaría. Como A pruebas.
    pizarra.decision()
    gh = GhFalso().pr(isCrossRepository=True)
    _vuelta(gh)
    assert not gh.hizo("pr", "merge") and not gh.creados
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert pizarra.marcas[0]["decision_nota"] == "No se publicó: el PR viene de otro repositorio. Ese lo publicás vos en GitHub."


def test_si_github_no_lo_deja_publicar_por_40_minutos_se_cuenta_y_no_se_reintenta_para_siempre(pizarra):
    pizarra.decision(hace_min=41)
    gh = GhFalso().pr()
    gh.falla_merge = "Pull request is not mergeable: the base branch policy prohibits the merge"
    _vuelta(gh)
    assert sum(1 for c in gh.llamadas if c[:2] == ["pr", "merge"]) == 6  # reintenta un minuto, por si GitHub no lo vio
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert pizarra.marcas[0]["decision_nota"].startswith("No se publicó: en 40 minutos GitHub no lo dejó publicar")


def test_una_respuesta_rara_de_github_no_frena_las_demas_decisiones(pizarra):
    pizarra.decision(id_=7, pr=f"https://github.com/{REPO}/pull/12")
    pizarra.decision(id_=8, decision="no", pr=f"https://github.com/{REPO}/pull/13")
    gh = GhFalso().pr(12).pr(13, headRefName="dia/otra", headRefOid="cabeza2")
    del gh.prs[12]["headRefOid"]  # GitHub contestó sin la cabeza del PR
    _vuelta(gh)
    assert [m["id"] for m in pizarra.marcas] == [8] and gh.prs[13]["state"] == "CLOSED"
    assert pizarra.pedidos[0]["decision_pendiente"] is True


def test_un_link_que_no_es_de_este_repo_no_se_toca(pizarra):
    pizarra.decision(pr="https://github.com/otro/repo/pull/12")
    gh = GhFalso()
    _vuelta(gh)
    assert gh.llamadas == []
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"


# ---------------------------------------------------------------------------
# A pruebas
# ---------------------------------------------------------------------------

def test_a_pruebas_le_pone_la_etiqueta_arma_pruebas_y_queda_para_ivan(pizarra):
    pizarra.decision(decision="a_pruebas")
    gh = GhFalso().pr()
    _vuelta(gh)
    assert gh.hizo("pr", "edit", "12", "--repo", REPO, "--add-label", "a-pruebas")
    assert gh.hizo("workflow", "run", "armar-pruebas.yml")
    marca = pizarra.marcas[0]
    assert marca["decision_resultado"] == "hecha" and "estado" not in marca  # los botones siguen, para decidir después
    assert marca["decision_nota"].startswith("Está en el entorno de pruebas: https://core-tienda-pruebas.vercel.app")
    assert pizarra.pedidos[0]["estado"] == "para_ivan"


def test_a_pruebas_si_ya_estaba_en_pruebas_no_rearma(pizarra):
    pizarra.decision(decision="a_pruebas")
    gh = GhFalso().pr(labels=[{"name": "a-pruebas"}])
    gh.pruebas.add("cabeza1")
    _vuelta(gh)
    assert not gh.hizo("workflow", "run") and not gh.hizo("pr", "edit")
    assert pizarra.marcas[0]["decision_resultado"] == "hecha"


def test_a_pruebas_un_borrador_pasa_a_listo_para_poder_entrar(pizarra):
    pizarra.decision(decision="a_pruebas")
    gh = GhFalso().pr(isDraft=True)
    _vuelta(gh)
    assert gh.hizo("pr", "ready", "12") and "cabeza1" in gh.pruebas
    assert pizarra.marcas[0]["decision_resultado"] == "hecha"


def test_a_pruebas_si_el_armado_termina_y_no_entro_lo_cuenta(pizarra):
    pizarra.decision(decision="a_pruebas")
    gh = GhFalso().pr()
    gh.al_armar = "no_entra"
    _vuelta(gh)
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert pizarra.marcas[0]["decision_nota"].startswith("No entró a pruebas: choca con otro PR")


def test_a_pruebas_si_el_armado_tarda_espera_a_la_proxima_vuelta(pizarra):
    pizarra.decision(decision="a_pruebas")
    gh = GhFalso().pr()
    gh.al_armar = "tarda"
    assert _vuelta(gh) == 0
    assert pizarra.marcas == [] and pizarra.pedidos[0]["decision_pendiente"] is True


def test_a_pruebas_si_el_armado_no_termina_en_40_minutos_lo_cuenta(pizarra):
    pizarra.decision(decision="a_pruebas", hace_min=45)
    gh = GhFalso().pr(labels=[{"name": "a-pruebas"}])
    gh.al_armar = "tarda"
    _vuelta(gh)
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert pizarra.marcas[0]["decision_nota"].startswith("No entró a pruebas: en 40 minutos el entorno de pruebas no terminó")


def test_a_pruebas_si_cambia_workflows_no_entra(pizarra):
    pizarra.decision(decision="a_pruebas")
    gh = GhFalso().pr(archivos=[".github/workflows/ci.yml"])
    _vuelta(gh)
    assert not gh.hizo("pr", "edit")
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"


# ---------------------------------------------------------------------------
# No
# ---------------------------------------------------------------------------

def test_no_cierra_el_pr_con_un_comentario_y_lo_saca_de_pruebas(pizarra):
    pizarra.decision(decision="no")
    gh = GhFalso().pr(labels=[{"name": "a-pruebas"}])
    _vuelta(gh)
    assert gh.prs[12]["state"] == "CLOSED" and "Ivan dijo **No**" in gh.cerrados[12]
    assert gh.hizo("pr", "edit", "12", "--repo", REPO, "--remove-label", "a-pruebas")
    assert gh.hizo("workflow", "run", "armar-pruebas.yml")
    assert pizarra.marcas == [{"id": 7, "decision_resultado": "hecha", "estado": "descartado",
                               "decision_nota": "Descartado: no se publica."}]


def test_no_sin_la_etiqueta_no_rearma_pruebas(pizarra):
    pizarra.decision(decision="no")
    gh = GhFalso().pr()
    _vuelta(gh)
    assert gh.prs[12]["state"] == "CLOSED" and not gh.hizo("workflow", "run")


def test_no_con_el_pr_ya_publicado_no_se_toca(pizarra):
    pizarra.decision(decision="no")
    gh = GhFalso().pr(state="MERGED")
    _vuelta(gh)
    assert not gh.hizo("pr", "close")
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert pizarra.marcas[0]["decision_nota"].startswith("Ya estaba publicado")


# ---------------------------------------------------------------------------
# Lo de afuera: secretos, la plataforma caída, en seco
# ---------------------------------------------------------------------------

def test_sin_los_secretos_no_falla_cada_5_minutos(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.delenv("VIP_EMAIL", raising=False)
    monkeypatch.setenv("VIP_CLAVE", "")
    assert pub.main([]) == 0
    assert "Faltan los secretos" in capsys.readouterr().out


def test_una_clave_mal_cargada_se_ve_en_rojo(pizarra, monkeypatch, capsys):
    monkeypatch.setenv("VIP_CLAVE", "otra")
    assert pub.main([]) == 1
    salida = capsys.readouterr().out
    assert "no dejó entrar" in salida and "otra" not in salida


def test_nunca_imprime_los_secretos_ni_el_token(pizarra, monkeypatch, capsys):
    pizarra.decision(pr="https://github.com/otro/repo/pull/3")
    pizarra.falla_al_marcar = (500, {"detail": "Algo se rompió"})
    monkeypatch.setattr(pub, "_correr_gh", lambda args, entrada=None: (_ for _ in ()).throw(AssertionError("sin gh")))
    assert pub.main([]) == 0
    salida = capsys.readouterr()
    todo = salida.out + salida.err
    assert "500" in todo
    for secreto in (CLAVE, TOKEN, EMAIL):
        assert secreto not in todo


def test_en_seco_no_toca_github_ni_la_pizarra(pizarra, capsys):
    pizarra.decision()
    gh = GhFalso().pr()
    reloj = Reloj()
    v = pub.Vuelta(plataforma=pub.Plataforma(seco=True), gh=pub.GitHub(REPO, correr=gh, seco=True),
                   autor=pub.Autor(email=IVAN, logins={"ivan-cuenta"}), ahora=AHORA, dormir=reloj.dormir, reloj=reloj.ahora)
    pub.vuelta(v)
    assert gh.prs[12]["state"] == "OPEN" and pizarra.marcas == []
    assert "en seco, acá publicaría el PR #12" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Las reglas sueltas
# ---------------------------------------------------------------------------

def test_el_numero_del_pr_sale_del_link_y_solo_de_este_repo():
    assert pub.numero_de_pr(f"https://github.com/{REPO}/pull/210", REPO) == 210
    assert pub.numero_de_pr(f"https://github.com/{REPO.upper()}/pull/210/files", REPO) == 210
    assert pub.numero_de_pr(f"https://github.com/{REPO}/pull/210#issuecomment-1", REPO) == 210
    assert pub.numero_de_pr("https://github.com/otro/repo/pull/210", REPO) is None
    assert pub.numero_de_pr(f"https://github.com/{REPO}/issues/210", REPO) is None
    assert pub.numero_de_pr("", REPO) is None and pub.numero_de_pr(None, REPO) is None


def test_las_pruebas_que_cuentan():
    rollup = VERDE + [{"__typename": "StatusContext", "context": "Vercel", "state": "PENDING"},
                      {"__typename": "CheckRun", "name": "soltar", "status": "IN_PROGRESS"},
                      {"__typename": "CheckRun", "name": "Docker", "status": "COMPLETED", "conclusion": "SKIPPED"},
                      {"__typename": "CheckRun", "name": "Lint", "status": "COMPLETED", "conclusion": "CANCELLED"}]
    assert pub.mirar_pruebas(rollup) == (["Lint"], ["Vercel"], 2)
    assert pub.mirar_pruebas(None) == ([], [], 0)


def test_cuando_hay_que_dejarlo_a_nombre_de_ivan():
    autor = pub.Autor(email=IVAN, logins={"ivan-cuenta"})
    assert not pub.hay_que_firmar([_commit("a", email="noreply@anthropic.com", login="claude"), _commit("b")], autor)
    assert pub.hay_que_firmar([_commit("a"), _commit("b", email="noreply@anthropic.com", login="claude")], autor)
    assert pub.hay_que_firmar([_commit("a"), _commit("b", padres=("a", "m"))], autor)
    # Un mail personal de Ivan, vinculado a su cuenta: GitHub lo reconoce por el usuario.
    assert not pub.hay_que_firmar([_commit("a", email="personal@ejemplo.test", login="Ivan-Cuenta")], autor)
    assert not pub.hay_que_firmar([], autor)


def test_la_cuenta_sale_de_la_direccion_sin_mail_de_github(monkeypatch):
    monkeypatch.setenv("AUTOR_PUBLICA", IVAN)
    monkeypatch.delenv("PUBLICA_COMO", raising=False)
    monkeypatch.delenv("AUTOR_PUBLICA_NOMBRE", raising=False)
    autor = pub.Autor.del_entorno()
    assert autor.email == IVAN and autor.logins == {"ivan-cuenta"} and autor.nombre == "Ivan"
