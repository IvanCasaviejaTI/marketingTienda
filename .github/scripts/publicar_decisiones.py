#!/usr/bin/env python3
"""El publicador: hace lo que Ivan decidió en la pizarra de la oficina (21/12/2026).

Ivan (21/12/2026): «doy OK a producción, confirmo y no se hace nada… vuelve el mismo botón». Hasta hoy la
decisión (A pruebas, A producción o No) solo se guardaba y la hacía la rutina de los pedidos, una vez por hora y
solo de día. Ahora la hace este script cada 5 minutos (.github/workflows/publicar-decisiones.yml), con el
GITHUB_TOKEN del workflow y la cuenta de agente de la plataforma (VIP_API, VIP_EMAIL, VIP_CLAVE). Desde el
22/12/2026 también lo que Ivan decide por mail (su palabra clave en la primera línea de la respuesta): las rutinas
no pueden publicar (su GitHub es de solo lectura), así que la del correo lo pasa a la pizarra (`pedidos.py
decidir-por-mail`; la plataforma verifica el mail) y acá se hace igual que lo del botón. Las reglas son las del
paso 6 del skill pedidos-de-cambios:

- **A producción**: el PR abierto, con las pruebas en verde y sin choques con main, se publica (`gh pr merge
  --rebase`). Si es borrador, lo pasa a listo y sigue. Si las pruebas siguen corriendo, espera a la próxima vuelta
  (hasta 40 minutos desde que la decisión llegó a la pizarra). Si están en rojo, choca con main, cambia los
  workflows, viene de otro repositorio o el PR cambió después de lo que vio Ivan (con el botón, cuando lo tocó; por
  mail, cuando salió el informe que contestó: `decision_corte`), no lo publica y lo cuenta. Tampoco lo publica si
  cambia las reglas del Escuadrón (LAS_REGLAS: este publicador, los perfiles, los límites, los pasos de las rutinas;
  desde el 22/12/2026) y lo abrió o le subió algo a esas reglas alguien que no puede cambiarlas
  (QUIEN_CAMBIA_LAS_REGLAS; si no está, el dueño del repo): un PR del Escuadrón que toca sus reglas lo publica Ivan
  en GitHub. Los que arma Ivan con Claude sí salen de acá, y la tarjeta avisa «Cambia cómo trabaja el Escuadrón».
- **A pruebas**: le pone la etiqueta `a-pruebas`, lanza «Armar pruebas» (lo que hace el GITHUB_TOKEN no dispara
  otros workflows) y espera a que entre a la rama `pruebas`.
- **No**: le saca la etiqueta, cierra el PR con un comentario y lo marca descartado.

Después cuenta qué pasó con `decidido` (pedidos.py), con el `decision_at` de la decisión que hizo: si Ivan la
cambió en el medio («Cambiar mi decisión»), no marca nada y la vuelta siguiente hace la nueva. A Ivan le llega a la
campanita y la tarjeta cambia sola.

**A nombre de Ivan.** Vercel publica la web solo si el commit que queda arriba de main es de la cuenta de Ivan
(desde el 14/12/2026; el skill lo resolvía con `--author-email`). El GITHUB_TOKEN no puede firmar a nombre de
otro, pero «rebase» conserva el autor de cada commit. Si el último commit del PR no es de Ivan (los que arman
las rutinas son de Claude) o el PR trae merges, antes de publicarlo lo junta en un solo commit con el mismo
contenido exacto (el mismo árbol que pasó las pruebas) a nombre de AUTOR_PUBLICA, como hacía el squash del
skill, y publica ese.

Sin dependencias: solo la biblioteca estándar y `gh`. Nunca imprime los secretos.

**Quién puede cambiar las reglas.** Los logins de QUIEN_CAMBIA_LAS_REGLAS (separados por coma); si está vacía, el
dueño del repo (GITHUB_REPOSITORY_OWNER, que pone Actions). Las rutinas abren sus PR con otra cuenta; los que arma
Ivan con Claude en su PC salen a nombre del dueño. El nombre y el mail de un commit se ponen a mano, y GitHub saca de
ese mail el autor (author.login): los commits de las rutinas y los de Ivan traen el mismo. Por eso, para cada PR que
toca LAS_REGLAS se mira quién SUBIÓ cada cosa a la rama (la actividad del repo: la cuenta que hizo cada push, que
no se puede poner a mano). Si una subida de otro cambió algo de LAS_REGLAS que el PR lleva, no se publica. Las
subidas que no cambian el contenido (el publicador juntándolo a nombre de Ivan) no cuentan.

    GITHUB_REPOSITORY=IvanCasaviejaTI/marketingTienda GH_TOKEN=... VIP_API=... VIP_EMAIL=... VIP_CLAVE=... \\
      AUTOR_PUBLICA=... [QUIEN_CAMBIA_LAS_REGLAS=...] python3 .github/scripts/publicar_decisiones.py [--en-seco]

`--en-seco` mira todo y dice qué haría, sin tocar GitHub ni la pizarra.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

RAIZ = Path(__file__).resolve().parents[2]
PEDIDOS = RAIZ / ".claude" / "skills" / "pedidos-de-cambios" / "scripts" / "pedidos.py"

# Los checks de «Armar pruebas» (armar, soltar) y del aviso por GitHub (avisar, cerrar) no prueban el PR.
NO_SON_PRUEBAS = {"armar", "soltar", "avisar", "cerrar"}
ETIQUETA = "a-pruebas"
# Cuánto se espera a que terminen las pruebas (o el armado de pruebas) antes de decir que no se pudo.
PACIENCIA_MIN = 40
# GitHub contesta UNKNOWN («todavía no vi si choca con main») mientras calcula, y suele resolverlo en segundos: en la
# misma vuelta se vuelve a preguntar hasta 6 veces, cada 10 segundos (tope de un minuto por decisión, bien abajo de los
# 15 del workflow). Antes eso esperaba a la vuelta siguiente y, pasado el plazo, volvía como «no se pudo».
REINTENTOS_UNKNOWN = 6
ESPERA_UNKNOWN_S = 10
# Dentro de una vuelta, cuánto se espera a que el PR entre a la rama pruebas.
ESPERA_PRUEBAS_S = 240
CADA_S = 15

NOTA_PUBLICADO = "Publicado: ya está en la plataforma (Render y Vercel tardan unos minutos)."
NOTA_YA_PUBLICADO = "Ya estaba publicado."
NOTA_EN_PRUEBAS = ("Está en el entorno de pruebas: https://core-tienda-pruebas.vercel.app (Render y Vercel tardan "
                   "unos minutos más). Después decidí A producción o No.")
NOTA_DESCARTADO = "Descartado: no se publica."
NOTA_CAMBIO = "No se publicó: el PR cambió después de tu decisión. Miralo y decidí de nuevo."
NOTA_FORK = "No se publicó: el PR viene de otro repositorio. Ese lo publicás vos en GitHub."
FALTA_AUTOR = ("Falta el secreto AUTOR_PUBLICA (la cuenta de Ivan a cuyo nombre se publica): sin él no se publica "
               "ningún PR armado por las rutinas. Cargalo con `gh secret set AUTOR_PUBLICA`.")
COMENTARIO_NO = ("Ivan dijo **No** (en la pizarra de la oficina o contestando el mail): este cambio no se publica. La "
                 "rama queda, así se sabe que ya se propuso.")


# ---------------------------------------------------------------------------
# Lo que pasó con cada decisión
# ---------------------------------------------------------------------------

@dataclass
class Hecha:
    nota: str
    estado: str | None = None  # «hecho» o «descartado»; None: sigue para Ivan (A pruebas)


@dataclass
class NoSePudo:
    nota: str


@dataclass
class Esperar:
    """Todavía no: queda para la próxima vuelta (no se marca nada). Pasados PACIENCIA_MIN desde que Ivan decidió, se
    cuenta como «no se pudo» con el motivo (así nada queda «Publicando…» para siempre), salvo que Ivan haya cambiado
    la decisión (esa ya no es la suya) o falte configurar el publicador: eso no es del PR (`sin_plazo`)."""
    motivo: str
    sin_plazo: bool = False
    # Falta configurar el publicador (AUTOR_PUBLICA): la corrida queda en rojo, para que se vea.
    por_configuracion: bool = False


class ErrorDeGitHub(Exception):
    pass


class EnSeco(Exception):
    """En seco: acá tocaría GitHub (o la pizarra), y no lo hace."""


class DecisionCambiada(Exception):
    """La plataforma no la marcó (409): Ivan la cambió mientras se hacía, o ya estaba contada."""


# ---------------------------------------------------------------------------
# La pizarra (con pedidos.py)
# ---------------------------------------------------------------------------

def _cargar_pedidos():
    # Un VIP_API vacío (el secreto sin cargar) no pisa la dirección de siempre.
    if not os.environ.get("VIP_API", "").strip():
        os.environ.pop("VIP_API", None)
    spec = importlib.util.spec_from_file_location("pedidos", PEDIDOS)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class Plataforma:
    """La pizarra de la oficina, con la cuenta de agente: las decisiones pendientes y contar qué pasó."""

    def __init__(self, pedidos=None, seco: bool = False):
        self.p = pedidos or _cargar_pedidos()
        self.seco = seco
        self.p._entrar()

    def decisiones(self) -> list[dict]:
        return self.p.decisiones_pendientes()

    def sigue_pendiente(self, dec: dict) -> bool:
        """Justo antes de tocar GitHub, y otra vez antes de contarlo: que Ivan no la haya cambiado («Cambiar mi
        decisión») y que la tarjeta siga con el mismo PR."""
        return any(x.get("id") == dec.get("id") and x.get("decision") == dec.get("decision")
                   and x.get("decision_at") == dec.get("decision_at") and x.get("pr") == dec.get("pr")
                   for x in self.decisiones())

    def decidido(self, dec: dict, resultado: str, nota: str, estado: str | None = None) -> None:
        """Lo cuenta en la pizarra, con el `decision_at` de la decisión que hizo: si ya no es la vigente, la
        plataforma responde 409 y no marca nada (DecisionCambiada)."""
        if self.seco:
            raise EnSeco(f"marcaría el pedido #{dec['id']} como {resultado}: {nota}")
        try:
            self.p.marcar_decidido(dec["id"], resultado, nota, estado, dec.get("decision_at"))
        except SystemExit as e:
            if re.search(r"respondió 409", str(e)):
                raise DecisionCambiada() from None
            raise


# ---------------------------------------------------------------------------
# GitHub (con gh y el GITHUB_TOKEN)
# ---------------------------------------------------------------------------

def _correr_gh(args: list[str], entrada: str | None = None) -> tuple[int, str, str]:
    # gh habla UTF-8: así también en una PC con Windows (si no, los títulos llegan con «Ã³»).
    r = subprocess.run(["gh", *args], input=entrada, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=180)
    return r.returncode, r.stdout, r.stderr


def _valores_json(texto: str) -> list:
    """Los valores JSON de una salida de gh: uno solo, o uno por página (con --paginate)."""
    texto = texto.strip()
    valores, i, dec = [], 0, json.JSONDecoder()
    while i < len(texto):
        valor, fin = dec.raw_decode(texto, i)
        valores.append(valor)
        i = fin
        while i < len(texto) and texto[i].isspace():
            i += 1
    return valores


class GitHub:
    def __init__(self, repo: str, correr=None, seco: bool = False):
        self.repo = repo
        self.correr = correr or _correr_gh
        self.seco = seco

    def _gh(self, *args: str, entrada: str | None = None) -> str:
        codigo, salida, error = self.correr(list(args), entrada)
        if codigo != 0:
            raise ErrorDeGitHub(" ".join((error or salida or f"gh salió con {codigo}").split())[:200])
        return salida

    def _cambia(self, que: str, *args: str, entrada: str | None = None) -> str:
        """Lo que cambia algo en GitHub: en seco, no se hace."""
        if self.seco:
            raise EnSeco(que)
        return self._gh(*args, entrada=entrada)

    # Lo que se mira
    def pr(self, n: int) -> dict:
        return json.loads(self._gh("pr", "view", str(n), "--repo", self.repo, "--json",
                                   "state,isDraft,mergeable,mergeStateStatus,headRefOid,headRefName,"
                                   "isCrossRepository,statusCheckRollup,labels,title,author,baseRefName"))

    def archivos(self, n: int) -> list[str]:
        # Con el nombre de antes de un archivo movido: sacar algo de LAS_REGLAS moviéndolo también la toca.
        salida = self._gh("api", f"repos/{self.repo}/pulls/{n}/files", "--paginate", "--jq",
                          ".[] | .filename, (.previous_filename // empty)")
        return [x for x in salida.splitlines() if x.strip()]

    def subidas(self, rama: str) -> list[dict]:
        """Cada subida a la rama (la actividad del repo): quién la hizo (la cuenta que hizo el push, no el nombre ni
        el mail del commit, que se ponen a mano), de qué commit a qué commit y cuándo."""
        ruta = f"repos/{self.repo}/activity?ref={quote('refs/heads/' + rama, safe='/')}&per_page=100"
        salida = self._gh("api", ruta, "--paginate", "--jq",
                          "[.[] | {tipo: .activity_type, quien: (.actor.login // \"\"), antes: .before, "
                          "despues: .after, cuando: .timestamp}]")
        subidas: list[dict] = []
        for pagina in _valores_json(salida):
            subidas.extend(pagina if isinstance(pagina, list) else [pagina])
        return subidas

    def archivos_entre(self, antes: str, despues: str) -> list[str]:
        """Lo que cambia `despues` contra donde se separó de `antes` (GitHub da hasta 300 archivos)."""
        salida = self._gh("api", f"repos/{self.repo}/compare/{antes}...{despues}", "--jq",
                          "[.files[]? | .filename, (.previous_filename // empty)]")
        return json.loads(salida or "[]")

    def commits(self, n: int) -> list[dict]:
        salida = self._gh("api", f"repos/{self.repo}/pulls/{n}/commits", "--paginate", "--jq",
                          "[.[] | {sha, padres: [.parents[].sha], email: .commit.author.email, "
                          "nombre: .commit.author.name, login: (.author.login // \"\"), mensaje: .commit.message}]")
        commits: list[dict] = []
        for pagina in _valores_json(salida):
            commits.extend(pagina if isinstance(pagina, list) else [pagina])
        return commits

    def llegada(self, sha: str) -> str:
        """Cuándo llegó ese commit: el primer workflow que lanzó (GitHub lo crea al recibirlo). Vacío si ninguno."""
        return self._gh("api", f"repos/{self.repo}/actions/runs?head_sha={sha}&per_page=100", "--jq",
                        "[.workflow_runs[].created_at] | min // empty").strip()

    def esta_en_pruebas(self, sha: str) -> bool:
        """Si la rama pruebas ya tiene ese commit («ahead» o «identical»)."""
        try:
            estado = self._gh("api", f"repos/{self.repo}/compare/{sha}...pruebas", "--jq", ".status").strip()
        except ErrorDeGitHub:
            return False
        return estado in ("ahead", "identical")

    def armados_de_pruebas(self) -> list[dict]:
        return json.loads(self._gh("run", "list", "--repo", self.repo, "--workflow", "armar-pruebas.yml",
                                   "--limit", "5", "--json", "status,conclusion,createdAt") or "[]")

    def base_comun(self, sha: str) -> str:
        return self._gh("api", f"repos/{self.repo}/compare/main...{sha}", "--jq", ".merge_base_commit.sha").strip()

    def arbol(self, sha: str) -> str:
        return self._gh("api", f"repos/{self.repo}/git/commits/{sha}", "--jq", ".tree.sha").strip()

    def rama_apunta_a(self, rama: str) -> str:
        return self._gh("api", f"repos/{self.repo}/git/ref/heads/{quote(rama, safe='/')}", "--jq", ".object.sha").strip()

    # Lo que cambia algo
    def listo(self, n: int) -> None:
        self._cambia(f"pasaría el PR #{n} de borrador a listo", "pr", "ready", str(n), "--repo", self.repo)

    def etiquetar(self, n: int) -> None:
        self._cambia("crearía la etiqueta a-pruebas", "label", "create", ETIQUETA, "--repo", self.repo, "--force",
                     "--color", "f9d65c", "--description", "Ivan lo mandó al entorno de pruebas")
        self._cambia(f"le pondría la etiqueta a-pruebas al PR #{n}", "pr", "edit", str(n), "--repo", self.repo,
                     "--add-label", ETIQUETA)

    def desetiquetar(self, n: int) -> None:
        self._cambia(f"le sacaría la etiqueta a-pruebas al PR #{n}", "pr", "edit", str(n), "--repo", self.repo,
                     "--remove-label", ETIQUETA)

    def cerrar(self, n: int) -> None:
        self._cambia(f"cerraría el PR #{n}", "pr", "close", str(n), "--repo", self.repo, "--comment", COMENTARIO_NO)

    def armar_pruebas(self) -> None:
        self._cambia("lanzaría «Armar pruebas»", "workflow", "run", "armar-pruebas.yml", "--repo", self.repo,
                     "--ref", "main")

    def lanzar_ci(self) -> None:
        self._cambia("lanzaría el CI en main", "workflow", "run", "ci.yml", "--repo", self.repo, "--ref", "main")

    def crear_commit(self, arbol: str, padre: str, mensaje: str, nombre: str, email: str) -> str:
        cuerpo = json.dumps({"message": mensaje, "tree": arbol, "parents": [padre],
                             "author": {"name": nombre, "email": email}})
        return self._cambia("juntaría el PR en un commit a nombre de Ivan", "api", "-X", "POST",
                            f"repos/{self.repo}/git/commits", "--input", "-", "--jq", ".sha", entrada=cuerpo).strip()

    def mover_rama(self, rama: str, sha: str) -> None:
        self._cambia(f"movería la rama {rama}", "api", "-X", "PATCH",
                     f"repos/{self.repo}/git/refs/heads/{quote(rama, safe='/')}", "-f", f"sha={sha}", "-F", "force=true")

    def mergear(self, n: int, sha: str) -> None:
        self._cambia(f"publicaría el PR #{n}", "pr", "merge", str(n), "--repo", self.repo, "--rebase",
                     "--match-head-commit", sha)


# ---------------------------------------------------------------------------
# Las reglas (puras)
# ---------------------------------------------------------------------------

def numero_de_pr(url: str | None, repo: str) -> int | None:
    """El número del PR, solo si el link es de ESTE repo (el repo es público: nada de PR de otro lado)."""
    m = re.match(r"^https://github\.com/([^/\s]+/[^/\s]+)/pull/(\d+)(?:/[a-z]+)?/?(?:[?#]\S*)?$", (url or "").strip())
    if not m or m.group(1).lower() != repo.lower():
        return None
    return int(m.group(2))


def mirar_pruebas(rollup: list[dict] | None) -> tuple[list[str], list[str], int]:
    """Las pruebas del PR: (las rojas, las que siguen corriendo, cuántas en verde). Como ok-por-mail.yml."""
    rojas, corriendo, verdes = [], [], 0
    for c in rollup or []:
        if c.get("__typename") == "StatusContext" or ("context" in c and "state" in c):
            nombre, estado = c.get("context") or "?", (c.get("state") or "").upper()
            if estado in ("FAILURE", "ERROR"):
                rojas.append(nombre)
            elif estado in ("PENDING", "EXPECTED", ""):
                corriendo.append(nombre)
            elif estado == "SUCCESS":
                verdes += 1
            continue
        nombre = c.get("name") or "?"
        if nombre in NO_SON_PRUEBAS:
            continue
        if (c.get("status") or "").upper() != "COMPLETED":
            corriendo.append(nombre)
        elif (c.get("conclusion") or "").upper() == "SUCCESS":
            verdes += 1
        elif (c.get("conclusion") or "").upper() not in ("SKIPPED", "NEUTRAL"):
            rojas.append(nombre)
    return rojas, corriendo, verdes


def cambia_workflows(archivos: list[str]) -> bool:
    return any(a.startswith(".github/workflows/") for a in archivos)


# Lo que decide qué se publica y qué puede hacer el Escuadrón (la revisión del 22/12/2026): este publicador y su
# pedidos.py (que dice qué se mergea), el CI, los perfiles, las herramientas de los candados, del presupuesto y del
# correo, los límites (EQUIPO.md, la regla de oro del README, CRITERIO.md), los pasos de las rutinas y lo del servidor
# que dice quién decide. Un PR que toca algo de esto no lo publica el publicador aunque Ivan diga A PRODUCCIÓN: lo
# publica él en GitHub, como los workflows. Así el equipo no puede cambiar su propio control dentro de «Lo del día».
LAS_REGLAS = (
    ".github/",
    ".claude/agents/",
    ".claude/skills/pedidos-de-cambios/",
    ".claude/skills/el-dia-del-escuadron/",
    ".claude/skills/correo-del-equipo/",
    "docs/equipo-nocturno/EQUIPO.md",
    "docs/equipo-nocturno/README.md",
    "docs/equipo-nocturno/CRITERIO.md",
    "docs/equipo-nocturno/rutinas/",
    "backend/app/services/escuadron_pizarra.py",
    "backend/app/services/decision_por_correo.py",
    "backend/app/api/routes/escuadron.py",
)


def cambia_las_reglas(archivos: list[str]) -> list[str]:
    """Los archivos del PR que tocan las reglas del Escuadrón o el control de lo que se publica (LAS_REGLAS). Pura."""
    return [a for a in archivos if any(a == r or (r.endswith("/") and a.startswith(r)) for r in LAS_REGLAS)]


def quienes_cambian_las_reglas(entorno) -> set[str]:
    """Las cuentas de GitHub que pueden cambiar las reglas con un PR que sale por la pizarra o el mail (22/12/2026):
    QUIEN_CAMBIA_LAS_REGLAS (logins separados por coma) o, si está vacía, el dueño del repo (GITHUB_REPOSITORY_OWNER,
    que pone Actions; fuera de Actions, el dueño de GITHUB_REPOSITORY). Sin nadie, nadie: lo que toca las reglas lo
    publica Ivan en GitHub. En minúsculas (GitHub no distingue). Pura."""
    lista = {x.strip().lstrip("@").lower() for x in (entorno.get("QUIEN_CAMBIA_LAS_REGLAS") or "").split(",")}
    lista.discard("")
    if lista:
        return lista
    dueno = ((entorno.get("GITHUB_REPOSITORY_OWNER") or "").strip()
             or (entorno.get("GITHUB_REPOSITORY") or "").partition("/")[0].strip())
    return {dueno.lower()} if dueno else set()


SIN_COMMIT = "0" * 40
# Lo que sube contenido a una rama. «branch_deletion» no sube nada; «pr_merge» es de la rama de destino.
SUBEN = {"push", "force_push", "branch_creation"}


def subidas_de_otros(subidas: list[dict], pueden: set[str]) -> list[dict]:
    """Las subidas a la rama del PR que hizo alguien que no puede cambiar las reglas, desde la última vez que se creó
    la rama (lo de antes era otra rama con el mismo nombre). Todas, aunque después alguien las haya pisado: así lo
    que subió otro no se «lava» rehaciendo la rama. De la más vieja a la más nueva. Pura."""
    suben = sorted((s for s in subidas if s.get("tipo") in SUBEN), key=lambda s: s.get("cuando") or "")
    desde = max((i for i, s in enumerate(suben) if s.get("tipo") == "branch_creation"), default=0)
    return [s for s in suben[desde:] if (s.get("quien") or "").lower() not in pueden]


def reglas_que_toco(tocados: list[str] | None, reglas: list[str]) -> list[str]:
    """De las reglas que cambia el PR, las que tocó una subida. Si GitHub no dio la lista entera (300 archivos o
    más), todas: mejor que lo mire Ivan. Pura."""
    if tocados is None or len(tocados) >= 300:
        return list(reglas)
    return [a for a in reglas if a in set(tocados)]


def quien_puede(login: str, pueden: set[str]) -> bool:
    return bool(login) and login.lower() in pueden


def _fecha(iso: str | None) -> datetime | None:
    if not iso:
        return None
    try:
        t = datetime.fromisoformat(str(iso).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo is not None else t.replace(tzinfo=timezone.utc)


def minutos_desde(iso: str | None, ahora: datetime) -> float:
    t = _fecha(iso)
    return 0.0 if t is None else (ahora - t).total_seconds() / 60


def minutos_esperando(dec: dict, ahora: datetime) -> float:
    """Cuánto hace que la decisión espera en la pizarra: desde que llegó (`decision_llego`). La palabra clave de un
    mail (22/12/2026) tiene la hora del mail, que la rutina del correo pasa a la pizarra hasta una hora después (o a
    la mañana siguiente): los 40 minutos se cuentan desde que llegó, no desde el mail. Sin ese dato (una decisión de
    antes de la 0125), desde que Ivan decidió (`decision_at`). Nunca desde `actualizado`, que cambia con cualquier
    cosa que se le toque a la tarjeta y estiraba la espera sin fin (la revisión del 22/12/2026). Pura."""
    return minutos_desde(dec.get("decision_llego") or dec.get("decision_at"), ahora)


def corte(dec: dict) -> str | None:
    """Hasta dónde vio Ivan el PR: lo que llegó después no se publica. Por mail, cuando salió el informe que contestó
    (`decision_corte`: lo que vio es el informe, que salió horas antes que su respuesta); con el botón, cuando lo
    tocó (`decision_at`). Pura."""
    return dec.get("decision_corte") or dec.get("decision_at")


def llego_despues(decision_at: str | None, rollup: list[dict] | None, llegada: str | None) -> bool:
    """Si la cabeza del PR llegó después de que Ivan decidió (la revisión del 21/12/2026: una rutina sube un commit
    mientras las pruebas corren y, sin esto, se publicaba eso, que Ivan nunca vio). Lo más temprano que se sabe de
    ese commit: el primer workflow que lanzó o la primera prueba que arrancó (un commit no se prueba antes de
    llegar). Sin datos, no se sabe: False (sin pruebas en verde, igual no se publica). gh da «0001-01-01» a lo que
    todavía no arrancó: no cuenta. Pura."""
    decidio = _fecha(decision_at)
    if decidio is None:
        return False
    momentos = [_fecha(llegada)] + [_fecha(c.get("startedAt") or c.get("createdAt")) for c in rollup or []
                                    if (c.get("name") or c.get("context")) not in NO_SON_PRUEBAS]
    momentos = [m for m in momentos if m is not None and m.year >= 2000]
    return bool(momentos) and min(momentos) > decidio


@dataclass
class Autor:
    """A nombre de quién queda lo que se publica (AUTOR_PUBLICA): la cuenta de Ivan que Vercel publica."""
    email: str = ""
    nombre: str = "Ivan"
    logins: set[str] = field(default_factory=set)

    @classmethod
    def del_entorno(cls) -> "Autor":
        email = os.environ.get("AUTOR_PUBLICA", "").strip()
        logins = {x.strip().lower() for x in os.environ.get("PUBLICA_COMO", "").split(",") if x.strip()}
        # La dirección de GitHub sin el mail («123+usuario@users.noreply.github.com») dice cuál es la cuenta.
        m = re.match(r"^(?:\d+\+)?([A-Za-z0-9-]+)@users\.noreply\.github\.com$", email, re.I)
        if m:
            logins.add(m.group(1).lower())
        return cls(email=email, nombre=os.environ.get("AUTOR_PUBLICA_NOMBRE", "").strip() or "Ivan", logins=logins)

    def es_suyo(self, commit: dict) -> bool:
        email = (commit.get("email") or "").lower()
        return (bool(self.email) and email == self.email.lower()) or (commit.get("login") or "").lower() in self.logins


def hay_que_firmar(commits: list[dict], autor: Autor) -> bool:
    """Si hay que juntar el PR en un commit a nombre de Ivan antes de publicarlo: el último commit no es suyo
    (Vercel no publicaría la web) o el PR trae merges (el rebase de GitHub no los lleva bien)."""
    if not commits:
        return False
    return any(len(c.get("padres") or []) > 1 for c in commits) or not autor.es_suyo(commits[-1])


def mensaje_del_commit(titulo: str, n: int, commits: list[dict], autor: Autor) -> str:
    """Como el squash de GitHub: el título del PR con su número, lo que traía cada commit y quiénes lo hicieron."""
    renglones = [f"{titulo.strip() or 'Pedido de la pizarra'} (#{n})", ""]
    for c in commits:
        if len(c.get("padres") or []) > 1:
            continue
        primera = (c.get("mensaje") or "").strip().splitlines()
        if primera:
            renglones.append(f"* {primera[0][:120]}")
    renglones += ["", "Publicado por el publicador: Ivan decidió «A producción» (en la pizarra o por mail)."]
    coautores: dict[str, str] = {}
    for c in commits:
        if c.get("email") and not autor.es_suyo(c):
            coautores.setdefault(c["email"].lower(), f"{c.get('nombre') or c['email']} <{c['email']}>")
        for m in re.finditer(r"^Co-Authored-By:\s*(.+?<([^>]+)>)\s*$", c.get("mensaje") or "", re.I | re.M):
            if m.group(2).lower() != autor.email.lower():
                coautores.setdefault(m.group(2).lower(), m.group(1).strip())
    if coautores:
        renglones.append("")
        renglones += [f"Co-Authored-By: {x}" for x in coautores.values()]
    return "\n".join(renglones)


def _corto(texto: str, tope: int = 120) -> str:
    texto = " ".join(str(texto).split())
    return texto if len(texto) <= tope else texto[: tope - 1] + "…"


# ---------------------------------------------------------------------------
# Cada decisión
# ---------------------------------------------------------------------------

@dataclass
class Vuelta:
    plataforma: Plataforma
    gh: GitHub
    autor: Autor
    ahora: datetime
    dormir: object = time.sleep
    reloj: object = time.monotonic
    ahora_real: object = lambda: datetime.now(timezone.utc)  # noqa: E731
    # Las decisiones que quedaron esperando porque falta configurar el publicador (la corrida queda en rojo).
    trabadas_por_configuracion: int = 0
    # Las cuentas que pueden cambiar las reglas (quienes_cambian_las_reglas). Vacío: nadie, lo publica Ivan en GitHub.
    pueden_cambiar_reglas: set[str] = field(default_factory=set)


def subidas_que_cambian_reglas(gh: GitHub, subidas: list[dict], base: str, reglas: list[str],
                               pueden: set[str]) -> list[tuple[str, list[str]]]:
    """Quién, sin poder cambiar las reglas, subió a la rama del PR algo de las reglas que el PR lleva:
    [(cuenta, archivos)]."""
    encontradas: list[tuple[str, list[str]]] = []
    for s in subidas_de_otros(subidas, pueden):
        antes, despues = s.get("antes") or SIN_COMMIT, s.get("despues") or SIN_COMMIT
        if despues == SIN_COMMIT:
            continue
        # El mismo contenido con otra historia (el publicador juntándolo a nombre de Ivan, o dejándolo como estaba):
        # no cambia nada.
        if antes != SIN_COMMIT and gh.arbol(antes) == gh.arbol(despues):
            continue
        tocadas = reglas_que_toco(gh.archivos_entre(base if antes == SIN_COMMIT else antes, despues), reglas)
        if tocadas:
            encontradas.append((s.get("quien") or "alguien sin cuenta", tocadas))
    return encontradas


def freno_de_las_reglas(pr: dict, reglas: list[str], v: Vuelta) -> NoSePudo | Esperar | None:
    """Si un PR que toca LAS_REGLAS no se publica desde acá (22/12/2026), con el porqué en palabras para la tarjeta.
    Lo abrió alguien que no puede cambiar las reglas (las rutinas del Escuadrón): lo publica Ivan en GitHub. Lo abrió
    alguien que sí, pero otro le subió algo de esas reglas: tampoco."""
    lista = _corto(", ".join(reglas))
    autor = ((pr.get("author") or {}).get("login") or "").strip()
    if not quien_puede(autor, v.pueden_cambiar_reglas):
        return NoSePudo("Este lo publicás vos en GitHub: es un PR del Escuadrón y cambia cómo trabaja el Escuadrón o "
                        f"lo que controla qué se publica ({lista}). Miralo y, si va, mergealo vos.")
    subidas = [s for s in v.gh.subidas(pr["headRefName"]) if s.get("tipo") in SUBEN]
    if not subidas:
        return NoSePudo("Este lo publicás vos en GitHub: cambia cómo trabaja el Escuadrón y GitHub no muestra quién "
                        f"subió cada cosa a la rama ({lista}). Miralo y, si va, mergealo vos.")
    # Lo último que muestra GitHub tiene que ser lo que se va a publicar: si no, todavía no se sabe quién lo subió.
    if max(subidas, key=lambda s: s.get("cuando") or "").get("despues") != pr.get("headRefOid"):
        return Esperar("GitHub todavía no muestra quién subió lo último a la rama")
    otros = subidas_que_cambian_reglas(v.gh, subidas, pr.get("baseRefName") or "main", reglas,
                                       v.pueden_cambiar_reglas)
    if otros:
        quienes = list(dict.fromkeys(q for q, _ in otros))
        subio = f"{', '.join(quienes)} le subieron" if len(quienes) > 1 else f"{quienes[0]} le subió"
        tocadas = _corto(", ".join(dict.fromkeys(a for _, archivos in otros for a in archivos)))
        return NoSePudo(f"No se publicó: el PR es tuyo, pero {subio} cambios a cómo trabaja el Escuadrón "
                        f"({tocadas}), y eso solo lo cambia quien puede cambiar las reglas. Miralo en GitHub y, si "
                        "va, mergealo vos.")
    return None


def _con_aviso(r: Hecha | NoSePudo | Esperar, reglas: list[str]) -> Hecha | NoSePudo | Esperar:
    """Lo publicado que toca LAS_REGLAS lo dice en la tarjeta (y en la campanita)."""
    if reglas and isinstance(r, Hecha):
        return Hecha(f"{r.nota} Cambia cómo trabaja el Escuadrón ({_corto(', '.join(reglas))}).", r.estado)
    return r


def a_produccion(dec: dict, n: int, v: Vuelta) -> Hecha | NoSePudo | Esperar:
    pr = v.gh.pr(n)
    if pr.get("state") == "MERGED":
        return Hecha(NOTA_YA_PUBLICADO, "hecho")
    if pr.get("state") != "OPEN":
        return NoSePudo("No se publicó: el PR está cerrado. Si va, hay que reabrirlo (pedíselo a Claude).")
    # De otro repositorio, nunca (como A pruebas): lo que su dueño suba después de la decisión se publicaría.
    if pr.get("isCrossRepository"):
        return NoSePudo(NOTA_FORK)
    archivos = v.gh.archivos(n)
    if cambia_workflows(archivos):
        return NoSePudo("Este lo publicás vos en GitHub: cambia los workflows y el publicador no tiene permiso para eso.")
    # Lo que toca las reglas del Escuadrón sale de acá solo si lo abrió y lo subió quien puede cambiarlas.
    reglas = cambia_las_reglas(archivos)
    if reglas and (freno := freno_de_las_reglas(pr, reglas, v)):
        return freno
    return _con_aviso(_publicar(dec, n, pr, v), reglas)


def _publicar(dec: dict, n: int, pr: dict, v: Vuelta) -> Hecha | NoSePudo | Esperar:
    # Se publica lo que Ivan vio: si la cabeza llegó después de su decisión, que lo mire y decida de nuevo.
    if llego_despues(corte(dec), pr.get("statusCheckRollup"), v.gh.llegada(pr["headRefOid"])):
        return NoSePudo(NOTA_CAMBIO)
    if pr.get("isDraft"):
        v.gh.listo(n)
    rojas, corriendo, verdes = mirar_pruebas(pr.get("statusCheckRollup"))
    # Con las pruebas en verde y solo falta que GitHub diga si choca con main: se le vuelve a preguntar en un rato.
    sha_visto = pr["headRefOid"]
    for _ in range(REINTENTOS_UNKNOWN):
        if pr.get("mergeable") != "UNKNOWN" or rojas or corriendo or not verdes:
            break
        v.dormir(ESPERA_UNKNOWN_S)
        pr = v.gh.pr(n)
        if pr.get("state") != "OPEN":
            # Lo mergearon (o cerraron) a mano mientras se miraba: la próxima vuelta lo ve y lo cuenta como corresponde.
            return Esperar("el PR dejó de estar abierto mientras se miraba", sin_plazo=True)
        if pr.get("headRefOid") != sha_visto:
            return Esperar("la rama del PR cambió mientras se miraba")
        rojas, corriendo, verdes = mirar_pruebas(pr.get("statusCheckRollup"))
    if rojas:
        return NoSePudo(f"No se publicó: las pruebas del PR están en rojo ({_corto(', '.join(rojas))}). "
                        "Hay que arreglarlas; después decidí de nuevo.")
    if pr.get("mergeable") == "CONFLICTING" or pr.get("mergeStateStatus") == "DIRTY":
        return NoSePudo("No se publicó: el PR choca con main. Hay que actualizarlo; después decidí de nuevo.")
    if corriendo or not verdes or pr.get("mergeable") != "MERGEABLE":
        return Esperar(f"las pruebas siguen corriendo ({_corto(', '.join(corriendo))})" if corriendo
                       else "no terminó ninguna prueba del PR" if not verdes
                       else "GitHub no terminó de ver si choca con main")

    sha = pr["headRefOid"]
    commits = v.gh.commits(n)
    firmar = hay_que_firmar(commits, v.autor)
    if firmar and not v.autor.email:
        # Es de la configuración, no del PR: no se marca «no se pudo» (la corrida queda en rojo, con un solo aviso).
        return Esperar("falta configurar el publicador (AUTOR_PUBLICA)", sin_plazo=True, por_configuracion=True)
    if not v.plataforma.sigue_pendiente(dec):
        return Esperar("Ivan cambió la decisión", sin_plazo=True)
    if not firmar:
        return _mergear(n, sha, v)

    # Un solo commit a nombre de Ivan, con el mismo árbol que pasó las pruebas, sobre la base del PR.
    rama = pr["headRefName"]
    base = v.gh.base_comun(sha)
    nuevo = v.gh.crear_commit(v.gh.arbol(sha), base, mensaje_del_commit(pr.get("title") or "", n, commits, v.autor),
                              v.autor.nombre, v.autor.email)
    if v.gh.rama_apunta_a(rama) != sha:
        return Esperar("la rama del PR cambió mientras se publicaba")
    v.gh.mover_rama(rama, nuevo)
    resultado = _mergear(n, nuevo, v)
    if not isinstance(resultado, Hecha):
        # No entró: la rama vuelve a como estaba (con sus commits y sus pruebas), para la próxima vuelta.
        try:
            if v.gh.pr(n).get("state") == "MERGED":
                return Hecha(NOTA_PUBLICADO, "hecho")
            if v.gh.rama_apunta_a(rama) == nuevo:
                v.gh.mover_rama(rama, sha)
        except ErrorDeGitHub as e:
            print(f"  No pude dejar la rama {rama} como estaba: {e}")
    return resultado


# Lo que GitHub dice mientras todavía no vio el commit nuevo de la rama: se reintenta.
_REINTENTAR = re.compile(r"head branch was modified|not mergeable|base branch was modified|try again|"
                         r"timed? ?out|502|503|something went wrong|expected head", re.I)


def _mergear(n: int, sha: str, v: Vuelta) -> Hecha | NoSePudo | Esperar:
    ultimo = ""
    for intento in range(6):
        try:
            v.gh.mergear(n, sha)
            break
        except ErrorDeGitHub as e:
            ultimo = str(e)
            if not _REINTENTAR.search(ultimo):
                return NoSePudo(f"No se publicó: GitHub dijo «{_corto(ultimo)}». Decidí de nuevo o avisale a Claude.")
            v.dormir(10)
    else:
        return Esperar(f"GitHub no lo dejó publicar ({_corto(ultimo)})")
    # Lo que hace el GITHUB_TOKEN no dispara otros workflows: el entorno de pruebas se rearma a mano y el CI de main
    # también se lanza a mano (si no, main queda sin pruebas corridas sobre lo publicado). Si alguno falla, ya está
    # publicado: solo se avisa en la corrida.
    try:
        v.gh.armar_pruebas()
    except ErrorDeGitHub as e:
        print(f"  Publicado, pero no pude rearmar pruebas: {e}")
    try:
        v.gh.lanzar_ci()
    except ErrorDeGitHub as e:
        print(f"  Publicado, pero no pude lanzar el CI en main: {e}")
    return Hecha(NOTA_PUBLICADO, "hecho")


def a_pruebas(dec: dict, n: int, v: Vuelta) -> Hecha | NoSePudo | Esperar:
    pr = v.gh.pr(n)
    if pr.get("state") == "MERGED":
        return Hecha("Ya estaba publicado en la plataforma (y por eso también en pruebas).", "hecho")
    if pr.get("state") != "OPEN":
        return NoSePudo("No se subió a pruebas: el PR está cerrado.")
    if pr.get("isCrossRepository"):
        return NoSePudo("No se subió a pruebas: el PR viene de otro repositorio y a pruebas solo entra lo de este.")
    if cambia_workflows(v.gh.archivos(n)):
        return NoSePudo("No se subió a pruebas: cambia los workflows de GitHub y el entorno de pruebas no lo puede "
                        "armar. Miralo en el PR; si va, lo publicás vos en GitHub.")
    sha = pr["headRefOid"]
    tiene = any((x or {}).get("name") == ETIQUETA for x in pr.get("labels") or [])
    if tiene and v.gh.esta_en_pruebas(sha):
        return Hecha(NOTA_EN_PRUEBAS)
    if not v.plataforma.sigue_pendiente(dec):
        return Esperar("Ivan cambió la decisión", sin_plazo=True)
    if pr.get("isDraft"):
        v.gh.listo(n)  # «Armar pruebas» no junta borradores
    if not tiene:
        v.gh.etiquetar(n)
    # Siempre se lanza: «Armar pruebas» cancela el armado que estaba corriendo y arma con las etiquetas de ahora.
    lanzado = v.ahora_real()
    v.gh.armar_pruebas()
    empezo = v.reloj()
    while v.reloj() - empezo < ESPERA_PRUEBAS_S:
        v.dormir(CADA_S)
        if v.gh.esta_en_pruebas(sha):
            return Hecha(NOTA_EN_PRUEBAS)
        if armado_termino(v.gh.armados_de_pruebas(), lanzado):
            break
    if v.gh.esta_en_pruebas(sha):
        return Hecha(NOTA_EN_PRUEBAS)
    if armado_termino(v.gh.armados_de_pruebas(), lanzado):
        return NoSePudo("No entró a pruebas: choca con otro PR que ya está en pruebas o su migración se cruza con la "
                        "de otro. El resumen de «Armar pruebas» dice por qué: "
                        f"https://github.com/{v.gh.repo}/actions/workflows/armar-pruebas.yml")
    return Esperar("el entorno de pruebas no terminó de armarse")


def armado_termino(armados: list[dict], lanzado: datetime) -> bool:
    """Si ya terminó (sin que lo cancelara otro) un «Armar pruebas» lanzado desde que se puso la etiqueta, y no hay
    otro corriendo. Con 30 segundos de margen por la diferencia de relojes."""
    if any(r.get("status") != "completed" for r in armados):
        return False
    return any(r.get("conclusion") != "cancelled" and minutos_desde(r.get("createdAt"), lanzado) < 0.5
               for r in armados)


def no(dec: dict, n: int, v: Vuelta) -> Hecha | NoSePudo | Esperar:
    pr = v.gh.pr(n)
    if pr.get("state") == "MERGED":
        return NoSePudo("Ya estaba publicado: para sacarlo hay que revertirlo, pedíselo a Claude.")
    if pr.get("state") != "OPEN":
        return Hecha(NOTA_DESCARTADO, "descartado")
    if not v.plataforma.sigue_pendiente(dec):
        return Esperar("Ivan cambió la decisión", sin_plazo=True)
    tenia = any((x or {}).get("name") == ETIQUETA for x in pr.get("labels") or [])
    if tenia:
        try:
            v.gh.desetiquetar(n)
        except ErrorDeGitHub as e:
            print(f"  No pude sacarle la etiqueta: {e}")
    v.gh.cerrar(n)
    if tenia:
        try:
            v.gh.armar_pruebas()  # que salga del entorno de pruebas
        except ErrorDeGitHub as e:
            print(f"  Descartado, pero no pude rearmar pruebas: {e}")
    return Hecha(NOTA_DESCARTADO, "descartado")


HACER = {"a_produccion": a_produccion, "a_pruebas": a_pruebas, "no": no}
NO_SE = {"a_produccion": "No se publicó", "a_pruebas": "No entró a pruebas", "no": "No se descartó"}


def procesar(dec: dict, v: Vuelta) -> Hecha | NoSePudo | Esperar:
    n = numero_de_pr(dec.get("pr"), v.gh.repo)
    if n is None:
        return NoSePudo("No se hizo nada: el link del cambio no es un PR de este repositorio. Avisale a Claude.")
    hacer = HACER.get(dec.get("decision") or "")
    if hacer is None:
        return Esperar(f"no conozco la decisión «{dec.get('decision')}»", sin_plazo=True)
    try:
        r = hacer(dec, n, v)
    except EnSeco:
        raise
    except ErrorDeGitHub as e:
        r = Esperar(f"GitHub respondió con un error ({_corto(str(e))})")
    except Exception as e:  # noqa: BLE001 — una respuesta rara de GitHub no frena las demás decisiones
        r = Esperar(f"algo falló ({type(e).__name__}: {_corto(str(e), 80)})")
    if isinstance(r, Esperar) and not r.sin_plazo and minutos_esperando(dec, v.ahora) > PACIENCIA_MIN:
        return NoSePudo(f"{NO_SE[dec['decision']]}: en {PACIENCIA_MIN} minutos {r.motivo}. Decidí de nuevo en un rato "
                        "o avisale a Claude.")
    return r


CAMBIADA = "Ivan cambió la decisión mientras se hacía: no se marca nada; la vuelta siguiente hace la nueva."


def vuelta(v: Vuelta) -> int:
    """Una vuelta: cada decisión pendiente, una vez. Devuelve cuántas se marcaron."""
    pendientes = v.plataforma.decisiones()
    if not pendientes:
        print("Nada que publicar: no hay decisiones de Ivan pendientes.")
        return 0
    marcadas = 0
    for dec in pendientes:
        cabeza = f"Pedido #{dec.get('id')} · {dec.get('decision')}"
        try:
            r = procesar(dec, v)
        except EnSeco as e:
            print(f"{cabeza}: en seco, acá {e}.")
            continue
        try:
            if isinstance(r, Esperar):
                v.trabadas_por_configuracion += int(r.por_configuracion)
                print(f"{cabeza}: queda para la próxima vuelta ({r.motivo}).")
                continue
            # Lo que se hizo (puede llevar minutos, como el armado de pruebas) era lo que Ivan decidió: si en el
            # medio la cambió («Cambiar mi decisión»), no se marca la nueva como hecha. La plataforma lo vuelve a
            # mirar (409), por si cambia entre esta lectura y la marca.
            if not v.plataforma.sigue_pendiente(dec):
                print(f"{cabeza}: {CAMBIADA}")
                continue
            if isinstance(r, Hecha):
                v.plataforma.decidido(dec, "hecha", r.nota, r.estado)
                marcadas += 1
                print(f"{cabeza}: hecho. {r.nota}")
            else:
                v.plataforma.decidido(dec, "no_se_pudo", r.nota)
                marcadas += 1
                print(f"{cabeza}: no se pudo. {r.nota}")
        except DecisionCambiada:
            print(f"{cabeza}: {CAMBIADA}")
        except EnSeco as e:
            print(f"{cabeza}: en seco, acá {e}.")
        except SystemExit as e:
            # La pizarra no contestó: la decisión sigue pendiente y la próxima vuelta la vuelve a ver (lo ya hecho en
            # GitHub se reconoce: el PR publicado, cerrado o en pruebas).
            print(f"{cabeza}: no lo pude contar en la pizarra ({e}); lo cuenta la próxima vuelta.")
    return marcadas


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--en-seco", action="store_true", help="mira todo y dice qué haría, sin tocar GitHub ni la pizarra")
    args = p.parse_args(argv)
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if not repo:
        print("Falta GITHUB_REPOSITORY (dueño/repo).", file=sys.stderr)
        return 2
    if not os.environ.get("VIP_EMAIL", "").strip() or not os.environ.get("VIP_CLAVE", "").strip():
        # Sin la cuenta de agente cargada no hay nada que hacer (no es una falla de cada 5 minutos).
        print("::warning::Faltan los secretos VIP_EMAIL y VIP_CLAVE: el publicador no puede leer la pizarra.")
        return 0
    try:
        plataforma = Plataforma(seco=args.en_seco)
    except SystemExit as e:
        texto = str(e)
        if re.search(r"respondió (401|403)", texto):
            print(f"::error::La plataforma no dejó entrar a la cuenta de agente: {texto}")
            return 1
        # Una caída de la plataforma la avisa el monitor: acá no se hace nada y se reintenta en 5 minutos.
        print(f"::warning::No llegué a la plataforma: {texto}")
        return 0
    autor = Autor.del_entorno()
    if not autor.email:
        # Un solo aviso por corrida, no un «no se pudo» en cada decisión (es de la configuración, no del PR).
        print(f"::error::{FALTA_AUTOR}")
    pueden = quienes_cambian_las_reglas(os.environ)
    print(f"Pueden cambiar las reglas del Escuadrón con un PR: {', '.join(sorted(pueden)) or 'nadie'}.")
    v = Vuelta(plataforma=plataforma, gh=GitHub(repo, seco=args.en_seco), autor=autor,
               ahora=datetime.now(timezone.utc), pueden_cambiar_reglas=pueden)
    try:
        vuelta(v)
    except SystemExit as e:
        print(f"::warning::La pizarra no contestó: {e}")
    # En rojo solo si una decisión de Ivan quedó trabada por eso: lo que no la necesita se hizo igual.
    return 1 if v.trabadas_por_configuracion else 0


if __name__ == "__main__":
    sys.exit(main())
