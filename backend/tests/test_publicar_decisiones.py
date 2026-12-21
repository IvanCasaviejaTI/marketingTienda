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
        self.lecturas = 0
        self.al_leer = None          # (pizarra, número de lectura) -> None: para cambiar algo en el medio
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
            if pizarra.falla_al_marcar:
                return self._responder(*pizarra.falla_al_marcar)
            p = next(x for x in pizarra.pedidos if x["id"] == int(m.group(1)))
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

    def pr(self, n=12, **extra):
        datos = {"state": "OPEN", "isDraft": False, "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN",
                 "headRefOid": "cabeza1", "headRefName": "dia/2026-12-21-pedido-7", "isCrossRepository": False,
                 "statusCheckRollup": VERDE, "labels": [], "title": "☀️ Pedido #7: Un filtro por local",
                 "archivos": ["frontend/app/precios/page.tsx"], "commits": [_commit("cabeza1")]}
        datos.update(extra)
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
            return ok(json.dumps({k: v for k, v in p.items() if k not in ("archivos", "commits")}))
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
        if m := re.fullmatch(r"compare/([^.]+)\.\.\.pruebas", resto):
            return ok("ahead\n" if m.group(1) in self.pruebas else "diverged\n")
        if re.fullmatch(r"compare/main\.\.\.\w+", resto):
            return ok("base0\n")
        if m := re.fullmatch(r"git/commits/(\w+)", resto):
            return ok(f"arbol-{m.group(1)}\n")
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


def _vuelta(gh: GhFalso, autor=None):
    reloj = Reloj()
    v = pub.Vuelta(plataforma=pub.Plataforma(), gh=pub.GitHub(REPO, correr=gh),
                   autor=autor if autor is not None else pub.Autor(email=IVAN, logins={"ivan-cuenta"}),
                   ahora=AHORA, dormir=reloj.dormir, reloj=reloj.ahora, ahora_real=lambda: AHORA)
    return pub.vuelta(v)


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


def test_a_produccion_de_claude_sin_autor_configurado_no_se_publica(pizarra):
    pizarra.decision()
    gh = GhFalso().pr(commits=[_commit("cabeza1", email="noreply@anthropic.com", login="claude")])
    _vuelta(gh, autor=pub.Autor())
    assert not gh.hizo("pr", "merge") and not gh.creados
    assert pizarra.marcas[0]["decision_resultado"] == "no_se_pudo"
    assert "AUTOR_PUBLICA" in pizarra.marcas[0]["decision_nota"]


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
