#!/usr/bin/env python3
"""El cuaderno al día con lo publicado: los «Abiertos» que ya están en `main` pasan a Hechos.

Pizarra #50 (30/12/2026): hallazgos arreglados por PR ya mergeados seguían en «Abiertos» (H-154, H-005, H-159,
H-167 con #198 y #223, por ejemplo) y la noche podía rehacer algo publicado. Antes de elegir qué construir, se corre:

    A=.claude/skills/cuaderno-de-hallazgos/scripts/al_dia.py
    python3 $A revisar --cuaderno $S/cuaderno     # qué «Abiertos» aparecen en main, sin tocar nada
    python3 $A aplicar --cuaderno $S/cuaderno     # los pasa a Hechos o los marca para revisar
    python3 .claude/skills/el-dia-del-escuadron/scripts/equipo.py subir --mensaje "Cuaderno: al día con main"

Qué mira: los commits de `origin/main` (el título y el cuerpo) y los PR mergeados (el título y el cuerpo, con `gh`
o, si no está, con la API pública de GitHub) que nombran cada H-xxx de «Abiertos». Cada mención se lee con sus
palabras: «arreglado», «ya estaba», «lo que quedaba de H-xxx» o el título de un commit «… (H-xxx)» la cuentan como
arreglo; «en parte», «queda para», «falta ver», «no se tocó» o «Hecho en parte», como arreglo a medias; «no se
hizo», como que no se hizo; y una lista de hallazgos nuevos o que siguen, como nada. Manda lo más nuevo: si lo
último que se publicó sobre un hallazgo es un arreglo entero, está entero (un PR posterior que «hizo lo que
quedaba» gana a uno anterior «en parte»); si lo último dice «en parte» o «no se hizo», o solo lo nombra sin decir
si lo arregla (una viñeta «H-xxx …» sin palabras, «Mejora 1 (H-061 + …)»), queda para revisar.

`aplicar`:

- **Entero** → el bloque pasa arriba de Hechos con su **Estado:** (el PR o el commit, y «no visto en pantalla sobre
  main todavía»: si el recorrido de su área lo ve fallar, vuelve a Abiertos).
- **Para revisar** (en parte, dudoso, o sin poder leer los PR) → queda en Abiertos con una línea
  `- **En main (DD/MM, para revisar):** …` que dice qué se publicó. Quien lo revise lo pasa a Hechos o le suma a
  esa línea qué falta. Lo que ya nombra una línea «En main» no se vuelve a marcar: así no se repite cada noche.
- Suma una línea al «Resumen» y un párrafo «Al día con main» arriba de «En curso».

Sin los PR (sin `gh` ni API) no pasa nada a Hechos solo: el título de un commit no dice si fue entero, el cuerpo del
PR sí. Todo lo que escribe es público (títulos de commits y PR): nada privado.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[4]
ARCHIVO = Path("cuaderno") / "CUADERNO.md"
# Montevideo no tiene horario de verano desde 2015: UTC−3 fijo (y así no hace falta tzdata).
MVD = timezone(timedelta(hours=-3))
# Lo que se publica junto (los commits de un «Rebase and merge» y el cuerpo de su PR) cae en el mismo minuto: dentro
# de esta ventana todo cuenta como «lo último», y si una parte dice «en parte», queda para revisar.
JUNTOS = timedelta(minutes=15)
DIAS_DE_PR = 45

ID = re.compile(r"\bH-(\d{3,4})\b")
SECCION = re.compile(r"^## (.+?)\s*$")
BLOQUE = re.compile(r"^### (H-\d{3,4})\b\s*(?:·\s*)?(.*)$")
MARCA = "- **En main"

# Las palabras de cada mención (sin tildes y en minúscula).
FUERTE = re.compile(r"ya estaba|ya estan\b|lo resolvi|ya (?:esta|estaba|quedo|entro) en .?main|ya no pasa")
ARREGLO = re.compile(r"arreglad|lo que quedaba|resuelve|resuelto|solucionad|corregid|\(hecho\)")
PARCIAL = re.compile(r"en parte|\bparte de\b|lo que falta\b|\bfaltan? (?:es|ver|hacer|probar|decidir|el|la|lo|los|las|que)\b"
                     r"|quedan? para\b|a medias|por diseno|queda abierto|sigue abierto")
NEGADO = re.compile(r"no se hizo(?! aca)|no se toco|no lo toque|no se hace\b|sin hacer|no se arreglo")
# En un título de sección o una etiqueta en negrita («**Nuevos hallazgos:**», «Siguen:»): lo de abajo no es arreglo.
NADA = re.compile(r"nuevos?\b|\bsiguen?\b|afuera|descart|frenad|encontr|sin cambios")
# «Algo: lo que cambia (H-012, H-148)»: el estilo de los títulos de commit, también en un renglón del cuerpo.
COMO_TITULO = re.compile(r"\(\s*(?:lo que quedaba de |parte de )?H-\d{3,4}(?:\s*(?:,|\by\b|\be\b|\+)\s*H-\d{3,4})*\s*\)\.?\s*$")
EMPIEZA_CON_ID = re.compile(r"^(?:[-*]\s+|\d+[.)]\s+)?[*_`]*\s*H-\d{3,4}\b")


def _llano(texto: str) -> str:
    sin = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sin if not unicodedata.combining(c)).lower()


def _palabras(texto: str) -> set[str]:
    t = _llano(texto)
    hay = set()
    if FUERTE.search(t):
        hay.add("fuerte")
    if ARREGLO.search(t):
        hay.add("arreglo")
    if PARCIAL.search(t):
        hay.add("parcial")
    if NEGADO.search(t):
        hay.add("negado")
    return hay


def _clasificar(hay: set[str]) -> str | None:
    """arreglo, parcial o no, según las palabras; None si no dicen nada."""
    arregla = hay & {"fuerte", "arreglo"}
    if arregla and hay & {"parcial", "negado"}:
        return "parcial"
    if arregla:
        return "arreglo"
    if "negado" in hay:
        return "no"
    if "parcial" in hay:
        return "parcial"
    return None


def _tipo_del_contexto(contexto: str) -> str | None:
    if not contexto:
        return None
    tipo = _clasificar(_palabras(contexto))
    if tipo:
        return tipo
    return "no" if NADA.search(_llano(contexto)) else None


# ---------------------------------------------------------------------------
# Las menciones: qué dice cada commit y cada PR de cada hallazgo
# ---------------------------------------------------------------------------

@dataclass
class Mencion:
    hid: str
    ref: str          # «#305» o el commit corto
    fecha: str        # ISO, UTC
    titulo: str       # el del commit o el del PR
    texto: str        # lo que dice de este hallazgo
    tipo: str         # arreglo, parcial o no
    refs: list[str] = field(default_factory=list)   # la ref y, si el título la trae, la del PR («(#220)»)
    fuerte: bool = True   # lo dice con palabras o es un título; débil: solo lo nombra en un renglón

    @property
    def cuando(self) -> datetime:
        return datetime.fromisoformat(self.fecha.replace("Z", "+00:00"))


def _utc(fecha: str) -> str:
    d = datetime.fromisoformat(fecha.strip().replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).isoformat(timespec="seconds")


def _unidades(cuerpo: str) -> list[tuple[str, str]]:
    """El cuerpo en renglones con sentido: cada viñeta o párrafo (con sus renglones de continuación), con lo que tiene
    arriba: el título, la etiqueta en negrita o el párrafo que presenta la lista («6 hallazgos nuevos: …»)."""
    unidades: list[tuple[str, str]] = []
    contexto = ""
    actual: list[str] = []

    def cerrar():
        nonlocal contexto
        if actual:
            unidad = " ".join(x.strip() for x in actual)
            unidades.append((contexto, unidad))
            if not re.match(r"^(?:[-*]\s+|\d+[.)]\s+)", unidad):
                contexto = unidad           # un párrafo presenta las viñetas que vienen
            actual.clear()

    for linea in (cuerpo or "").splitlines():
        s = linea.strip()
        if not s or s.startswith("```") or s.startswith("---"):
            cerrar()
            continue
        if s.startswith("#"):
            cerrar()
            contexto = s.lstrip("#").strip()
            if ID.search(contexto):          # «## Mejora 1 · … (H-163 + H-142)»: también dice algo de esos
                unidades.append(("", contexto))
            continue
        if re.fullmatch(r"\*\*[^*]+\*\*:?", s) or re.fullmatch(r"[^*:]{2,60}:", s):
            cerrar()
            contexto = s.strip("*: ")
            continue
        if re.match(r"^(?:[-*]\s+|\d+[.)]\s+)", s):
            cerrar()
        actual.append(s)
    cerrar()
    return unidades


FIN_DE_FRASE = re.compile(r"[.;!?](?:\*\*)?\s+(?=\S)")


def _segmentos(texto: str, todos: bool = False) -> dict[str, tuple[str, bool]]:
    """Para cada hallazgo de un renglón: lo que se dice de él y si el renglón empieza con él.

    Lo que se dice de un hallazgo va desde el comienzo de su frase (así entra la etiqueta de antes: «Nuevos: 8 —
    H-130», «Ya no pasa: H-117») hasta el final de la última frase antes del próximo hallazgo. En una lista sin punto
    en el medio («(H-092, H-093, H-052)») todos comparten la frase. Si el renglón empieza con un hallazgo, habla de
    ese: los otros que nombra son referencias («… y H-195 ya llevan a hoy») y no cuentan, salvo `todos` (un título)."""
    hallados = list(ID.finditer(texto))
    if not hallados:
        return {}
    empieza = bool(EMPIEZA_CON_ID.match(texto))
    if empieza and not todos:
        hallados = [m for m in hallados if m.group(1) == hallados[0].group(1)]
    cortes = [m.end() for m in FIN_DE_FRASE.finditer(texto)]

    def ultimo_corte(desde: int, hasta: int) -> int | None:
        entre = [c for c in cortes if desde <= c <= hasta]
        return entre[-1] if entre else None

    out: dict[str, tuple[str, bool]] = {}
    inicio = ultimo_corte(0, hallados[0].start()) or 0
    for i, m in enumerate(hallados):
        hid = f"H-{m.group(1)}"
        if i > 0:
            inicio = ultimo_corte(hallados[i - 1].start() + 1, m.start()) or inicio
        fin = len(texto)
        for siguiente in hallados[i + 1:]:
            if siguiente.group(1) != m.group(1):
                fin = ultimo_corte(m.end(), siguiente.start()) or siguiente.start()
                break
        if hid in out:
            out[hid] = (out[hid][0] + " " + texto[m.start():fin], out[hid][1])
        else:
            out[hid] = (texto[inicio:fin], empieza and i == 0)
    return out


def menciones_de_un_texto(*, ref: str, fecha: str, titulo: str, cuerpo: str, refs: list[str] | None = None,
                          ids: set[str] | None = None, es_commit: bool = False) -> list[Mencion]:
    """Lo que un commit o un PR dice de cada hallazgo. El título vale como arreglo salvo que diga otra cosa; en el
    cuerpo, cada renglón según sus palabras («arreglado», «en parte», «no se hizo»), si no dicen nada según el título
    de su sección o el párrafo de arriba («Arreglados», «Hecho en parte», «6 hallazgos nuevos:»), y si tampoco, como
    arreglo «débil» si empieza con el hallazgo o termina como un título de commit («… (H-012)»). Lo débil solo no
    alcanza para pasarlo a Hechos. Lo que no dice nada no cuenta."""
    refs = refs or [ref]
    out: list[Mencion] = []

    def sumar(hid: str, texto: str, tipo: str | None, fuerte: bool):
        if tipo and (ids is None or hid in ids):
            out.append(Mencion(hid=hid, ref=ref, fecha=fecha, titulo=titulo.strip(), texto=_corto(texto), tipo=tipo,
                               refs=list(refs), fuerte=fuerte))

    for hid, (pedazo, _) in _segmentos(titulo, todos=True).items():
        sumar(hid, titulo, _clasificar(_palabras(pedazo)) or "arreglo", True)
    for contexto, unidad in _unidades(cuerpo):
        # En el cuerpo de un «squash», cada «* algo (H-xxx)» es el título de un commit.
        es_titulo = es_commit and unidad.startswith("* ") and bool(COMO_TITULO.search(unidad))
        como_titulo = bool(COMO_TITULO.search(unidad))
        tipo_ctx = _tipo_del_contexto(contexto)
        for hid, (pedazo, empieza) in _segmentos(unidad, todos=es_titulo).items():
            propio = _clasificar(_palabras(pedazo))
            fuerte = propio is not None
            if propio is None and es_titulo:
                propio, fuerte = "arreglo", True
            if propio is None and NADA.search(_llano(pedazo.split(hid)[0])):
                propio = "no"               # «Nuevos: 8 — H-130 …», «Siguen: H-005, …»
            if propio is None:
                propio = tipo_ctx
                fuerte = propio in ("arreglo", "parcial")   # «Siguen:» o «Nuevos:» arriba es débil
            if propio is None and (empieza or como_titulo):
                propio = "arreglo"
            if propio == "arreglo" and tipo_ctx == "parcial":
                propio = "parcial"          # «**Hecho en parte**» arriba
            sumar(hid, pedazo, propio, fuerte)
    return out


def _corto(texto: str, largo: int = 220) -> str:
    t = re.sub(r"[*`]+", "", texto)
    t = re.sub(r"\s+", " ", t).strip(" -·")
    return t if len(t) <= largo else t[:largo - 1].rstrip() + "…"


def _git(*args: str, cwd: Path | str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


def menciones_de_commits(repo: Path, rama: str, ids: set[str]) -> list[Mencion]:
    r = _git("log", rama, "--format=%h%x1f%cI%x1f%s%x1f%b%x1e", cwd=repo)
    if r.returncode != 0:
        raise SystemExit(f"No pude leer {rama}: {r.stderr.strip()[:300]}")
    out: list[Mencion] = []
    for registro in r.stdout.split("\x1e"):
        partes = registro.strip("\n").split("\x1f")
        if len(partes) < 4 or not ID.search(partes[2] + partes[3]):
            continue
        corto, fecha, titulo, cuerpo = partes[0][:8], partes[1], partes[2], partes[3]
        pr = re.search(r"\(#(\d+)\)\s*$", titulo)
        refs = [corto] + ([f"#{pr.group(1)}"] if pr else [])
        out += menciones_de_un_texto(ref=corto, fecha=_utc(fecha), titulo=titulo, cuerpo=cuerpo, refs=refs, ids=ids,
                                     es_commit=True)
    return out


def _dueno_y_repo(repo: Path) -> str | None:
    """«dueño/repo» de las dos últimas partes del remoto (en la nube el remoto puede pasar por un proxy)."""
    url = _git("remote", "get-url", "origin", cwd=repo).stdout.strip()
    m = re.search(r"[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", url)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def prs_mergeados(repo: Path, desde: str) -> tuple[list[dict] | None, str]:
    """Los PR mergeados desde esa fecha, con su cuerpo: con `gh` y, si no está, con la API pública de GitHub (el repo
    es público). None si no se pudo, con el porqué."""
    try:
        r = subprocess.run(["gh", "pr", "list", "--state", "merged", "--limit", "300", "--search",
                            f"merged:>={desde}", "--json", "number,title,body,mergedAt"],
                           cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        if r.returncode == 0:
            return json.loads(r.stdout or "[]"), "gh"
        motivo = f"gh: {r.stderr.strip()[:120]}"
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        motivo = f"gh: {e}"
    nombre = _dueno_y_repo(repo)
    if not nombre:
        return None, motivo + "; sin remoto de GitHub"
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    prs: list[dict] = []
    try:
        for pagina in range(1, 6):
            pedido = urllib.request.Request(
                f"https://api.github.com/repos/{nombre}/pulls?state=closed&sort=updated&direction=desc"
                f"&per_page=100&page={pagina}",
                headers={"Accept": "application/vnd.github+json", "User-Agent": "cuaderno-al-dia",
                         **({"Authorization": f"Bearer {token}"} if token else {})})
            with urllib.request.urlopen(pedido, timeout=30) as resp:
                lote = json.loads(resp.read().decode("utf-8"))
            for p in lote:
                if p.get("merged_at") and p["merged_at"][:10] >= desde:
                    prs.append({"number": p["number"], "title": p.get("title") or "", "body": p.get("body") or "",
                                "mergedAt": p["merged_at"]})
            if len(lote) < 100 or all((p.get("updated_at") or "")[:10] < desde for p in lote):
                break
        return prs, "api"
    except Exception as e:  # noqa: BLE001 — sin red, sin API: se sigue sin los PR y se dice
        return None, motivo + f"; api: {e}"


def menciones_de_prs(prs: list[dict], ids: set[str]) -> list[Mencion]:
    out: list[Mencion] = []
    for p in prs:
        if not p.get("mergedAt"):
            continue
        ref = f"#{p['number']}"
        out += menciones_de_un_texto(ref=ref, fecha=_utc(p["mergedAt"]), titulo=p.get("title") or "",
                                     cuerpo=p.get("body") or "", ids=ids)
    return out


# ---------------------------------------------------------------------------
# El cuaderno: los bloques de cada sección
# ---------------------------------------------------------------------------

@dataclass
class Bloque:
    hid: str
    titulo: str
    seccion: str
    inicio: int       # primer renglón (el ###)
    fin: int          # el renglón siguiente al último (sin contar los vacíos del final)


def bloques(lineas: list[str]) -> list[Bloque]:
    out: list[Bloque] = []
    seccion = ""
    abierto: Bloque | None = None

    def cerrar(hasta: int):
        nonlocal abierto
        if abierto:
            fin = hasta
            while fin > abierto.inicio + 1 and not lineas[fin - 1].strip():
                fin -= 1
            abierto.fin = fin
            out.append(abierto)
            abierto = None

    for i, linea in enumerate(lineas):
        m_sec = SECCION.match(linea)
        if m_sec or linea.startswith("### "):
            cerrar(i)
        if m_sec:
            seccion = m_sec.group(1).split(" (")[0].strip()
            continue
        m = BLOQUE.match(linea)
        if m:
            abierto = Bloque(hid=m.group(1), titulo=m.group(2).strip(), seccion=seccion, inicio=i, fin=i + 1)
    cerrar(len(lineas))
    return out


def _ya_marcadas(lineas: list[str], b: Bloque) -> set[str]:
    """Las refs que ya nombra una línea «En main» del bloque: eso ya se miró."""
    refs: set[str] = set()
    for linea in lineas[b.inicio:b.fin]:
        if linea.startswith(MARCA):
            refs |= set(re.findall(r"#\d+", linea))
            refs |= {x[:7] for x in re.findall(r"\b[0-9a-f]{7,40}\b", linea)}
    return refs


def _ya_vista(m: Mencion, marcadas: set[str]) -> bool:
    return any((r if r.startswith("#") else r[:7]) in marcadas for r in m.refs)


@dataclass
class Veredicto:
    hid: str
    titulo: str
    veredicto: str            # entero o revisar
    motivo: str
    menciones: list[Mencion]


def veredictos(texto: str, menciones: list[Mencion], con_prs: bool) -> list[Veredicto]:
    lineas = texto.splitlines()
    por_id: dict[str, list[Mencion]] = {}
    for m in menciones:
        por_id.setdefault(m.hid, []).append(m)
    out: list[Veredicto] = []
    for b in bloques(lineas):
        if b.seccion != "Abiertos" or b.hid not in por_id:
            continue
        marcadas = _ya_marcadas(lineas, b)
        # Lo que ya nombra su línea «En main», y lo que se publicó junto con eso (los commits de ese PR, que en un
        # «Rebase and merge» no traen el número), ya se miró.
        vistas = [m for m in por_id[b.hid] if _ya_vista(m, marcadas)]
        nuevas = [m for m in por_id[b.hid] if not _ya_vista(m, marcadas)
                  and not any(abs(m.cuando - v.cuando) <= JUNTOS for v in vistas)]
        if not any(m.tipo in ("arreglo", "parcial") for m in nuevas):
            continue
        # De más nueva a más vieja; en el mismo momento, primero lo que lo dice con palabras.
        nuevas.sort(key=lambda m: (m.cuando, m.fuerte))
        ultima = nuevas[-1].cuando
        ultimas = [m for m in nuevas if m.cuando >= ultima - JUNTOS]
        # Un «no» débil (una lista de nuevos o de los que siguen, o «(nuevo: H-012)» al nombrar una prueba) no frena
        # a un arreglo dicho con palabras en lo mismo; uno dicho con palabras («no se hizo», «en parte»), sí.
        if any(m.tipo != "arreglo" and m.fuerte for m in ultimas):
            veredicto, motivo = "revisar", "lo último que se publicó dice que fue en parte o que no se hizo"
        elif not any(m.fuerte and m.tipo == "arreglo" for m in ultimas):
            veredicto, motivo = "revisar", "lo último que se publicó lo nombra, pero no dice si lo arregla entero"
        elif not con_prs:
            veredicto, motivo = "revisar", "sin los PR no se sabe si fue entero (solo el título del commit)"
        else:
            veredicto, motivo = "entero", "lo último que se publicó lo arregla"
        out.append(Veredicto(hid=b.hid, titulo=b.titulo, veredicto=veredicto, motivo=motivo,
                             menciones=list(reversed(nuevas))))
    return out


# ---------------------------------------------------------------------------
# Escribir en el cuaderno
# ---------------------------------------------------------------------------

def _dd_mm(cuando: datetime) -> str:
    return cuando.astimezone(MVD).strftime("%d/%m")


def _cita(m: Mencion) -> str:
    otro = [r for r in m.refs if r != m.ref]
    quien = m.ref + (f" ({', '.join(otro)})" if otro else "")
    return f"{quien} «{_corto(m.titulo, 110)}», {_dd_mm(m.cuando)}"


def _evidencia(v: Veredicto, cuantas: int = 3) -> list[Mencion]:
    """Las menciones que se citan: primero las de lo último, de a una por ref (la que lo dice con palabras)."""
    vistas: set[str] = set()
    out: list[Mencion] = []
    for m in sorted(v.menciones, key=lambda m: (m.cuando, m.fuerte), reverse=True):
        if m.ref in vistas or m.tipo not in ("arreglo", "parcial", "no"):
            continue
        vistas.add(m.ref)
        out.append(m)
        if len(out) == cuantas:
            break
    return out


def linea_de_estado(v: Veredicto, hoy: str) -> str:
    citas = "; ".join(_cita(m) for m in _evidencia(v))
    return (f"- **Estado:** Hecho ({hoy}): en main por {citas}. Lo pasó `al_dia.py`; no visto en pantalla sobre main "
            "todavía: si el recorrido de su área lo ve fallar, vuelve a Abiertos.")


def linea_para_revisar(v: Veredicto, hoy: str) -> str:
    citas = " · ".join(f"{_cita(m)}: {m.tipo}{'' if m.fuerte else ' (solo lo nombra)'} («{_corto(m.texto, 160)}»)"
                      for m in _evidencia(v))
    return (f"{MARCA} ({hoy}, para revisar):** {citas}. ¿Lo arregla entero? Sí: pasa a Hechos. No: sumá en esta "
            "línea qué falta.")


def aplicar(texto: str, vs: list[Veredicto], ahora: datetime, sha: str, propias: dict[str, str] | None = None,
            parrafo: str | None = None) -> tuple[str, dict]:
    """Escribe los veredictos en el cuaderno. `propias` cambia la línea que se escribe para un hallazgo (el Estado de
    uno que pasa o la línea «En main» de uno que queda), cuando una persona ya lo revisó; `parrafo`, el de «En
    curso»."""
    hoy = _dd_mm(ahora)
    propias = propias or {}
    lineas = texto.splitlines()
    final = "\n" if texto.endswith("\n") else ""
    por_id = {v.hid: v for v in vs}
    todos = bloques(lineas)
    mover = {b.hid: b for b in todos if b.seccion == "Abiertos" and por_id.get(b.hid, None)
             and por_id[b.hid].veredicto == "entero"}
    marcar = {b.hid: b for b in todos if b.seccion == "Abiertos" and por_id.get(b.hid, None)
              and por_id[b.hid].veredicto == "revisar"}
    if not mover and not marcar:
        return texto, {"a_hechos": [], "para_revisar": []}

    movidos: list[list[str]] = []
    nuevas: list[str] = []
    saltear: set[int] = set()
    marcas_en: dict[int, str] = {}
    for b in mover.values():
        cuerpo = [("- **Estado (antes):**" + x[len("- **Estado:**"):]) if x.startswith("- **Estado:**") else x
                  for x in lineas[b.inicio:b.fin]]
        movidos.append(cuerpo + [propias.get(b.hid) or linea_de_estado(por_id[b.hid], hoy)])
        fin = b.fin
        while fin < len(lineas) and not lineas[fin].strip():
            fin += 1
        saltear |= set(range(b.inicio, fin))
    for b in marcar.values():
        marcas_en[b.fin - 1] = propias.get(b.hid) or linea_para_revisar(por_id[b.hid], hoy)

    for i, linea in enumerate(lineas):
        if i in saltear:
            continue
        nuevas.append(linea)
        if i in marcas_en:
            nuevas.append(marcas_en[i])

    # Arriba de Hechos (lo más nuevo primero), en el orden en que estaban en Abiertos.
    i_hechos = next((i for i, x in enumerate(nuevas) if SECCION.match(x) and x[3:].startswith("Hechos")), None)
    if movidos:
        if i_hechos is None:
            nuevas += ["", "## Hechos", ""]
            i_hechos = len(nuevas) - 2
        j = i_hechos + 1
        while j < len(nuevas) and not nuevas[j].strip():
            j += 1
        if j < len(nuevas) and nuevas[j].strip() == "_Nada todavía._":
            del nuevas[j]
        insertar: list[str] = []
        for cuerpo in movidos:
            insertar += cuerpo + [""]
        nuevas[i_hechos + 1:i_hechos + 1] = [""] + insertar
        # sin dos renglones vacíos seguidos donde se juntó
        k = i_hechos + 1 + len(insertar)
        while k + 1 < len(nuevas) and not nuevas[k].strip() and not nuevas[k + 1].strip():
            del nuevas[k]

    a_hechos = [h for h in por_id if h in mover]
    para_revisar = [h for h in por_id if h in marcar]
    resumen = _resumen(nuevas, hoy, a_hechos, para_revisar)
    nuevas = _con_resumen(nuevas, resumen)
    nuevas = _con_parrafo(nuevas, hoy, sha, a_hechos, para_revisar, parrafo)
    return "\n".join(nuevas) + final, {"a_hechos": a_hechos, "para_revisar": para_revisar}


def _contar(lineas: list[str]) -> dict[str, int]:
    cuenta: dict[str, int] = {}
    for b in bloques(lineas):
        cuenta[b.seccion] = cuenta.get(b.seccion, 0) + 1
    return cuenta


def _lista(ids: list[str]) -> str:
    return ", ".join(ids[:-1]) + f" y {ids[-1]}" if len(ids) > 1 else (ids[0] if ids else "")


def _resumen(lineas: list[str], hoy: str, a_hechos: list[str], para_revisar: list[str]) -> str:
    c = _contar(lineas)
    partes = []
    if a_hechos:
        partes.append(f"{_lista(a_hechos)} a Hechos, ya en `main`")
    if para_revisar:
        partes.append(f"para revisar {_lista(para_revisar)}")
    return (f"**Resumen:** {c.get('Abiertos', 0)} abiertos · {c.get('Hechos', 0)} hechos · "
            f"{c.get('Descartados', 0)} descartados, contados ({hoy}, `al_dia.py`: {'; '.join(partes)})")


def _con_resumen(lineas: list[str], resumen: str) -> list[str]:
    for i, x in enumerate(lineas):
        if x.startswith("**Resumen:**"):
            lineas[i] = resumen + " · antes: " + x[len("**Resumen:**"):].strip()
            return lineas
    return lineas


def _con_parrafo(lineas: list[str], hoy: str, sha: str, a_hechos: list[str], para_revisar: list[str],
                 propio: str | None = None) -> list[str]:
    i = next((i for i, x in enumerate(lineas) if SECCION.match(x) and x[3:].startswith("En curso")), None)
    if i is None:
        return lineas
    partes = []
    if a_hechos:
        partes.append(f"pasan a Hechos {_lista(a_hechos)} (su PR o commit está en `main`; no vistos en pantalla)")
    if para_revisar:
        partes.append(f"para revisar {_lista(para_revisar)}: se publicó algo pero dice «en parte» o no alcanza para "
                      "saber; cada uno tiene su línea «En main» con lo que se publicó")
    texto = propio or (f"**Al día con main ({hoy}, `al_dia.py`, `main` en {sha}):** " + "; ".join(partes) + ".")
    lineas[i + 1:i + 1] = ["", texto]
    return lineas


# ---------------------------------------------------------------------------
# La línea de comandos
# ---------------------------------------------------------------------------

def _archivo(arg: str | None) -> Path:
    if arg:
        p = Path(arg)
    elif os.environ.get("S"):
        p = Path(os.environ["S"]) / "cuaderno"
    else:
        raise SystemExit("¿Dónde está el cuaderno? Pasá --cuaderno o exportá S (skill cuaderno-de-hallazgos).")
    return p if p.is_file() else p / ARCHIVO


def revisar(args) -> tuple[Path, str, list[Veredicto], dict]:
    archivo = _archivo(args.cuaderno)
    texto = archivo.read_text(encoding="utf-8")
    repo = Path(args.repo) if args.repo else RAIZ
    if args.rama.startswith("origin/") and not args.sin_fetch:
        _git("fetch", "-q", "origin", args.rama.split("/", 1)[1], cwd=repo)
    ids = {b.hid for b in bloques(texto.splitlines()) if b.seccion == "Abiertos"}
    menciones = menciones_de_commits(repo, args.rama, ids)
    if args.prs:
        prs, de_donde = json.loads(Path(args.prs).read_text(encoding="utf-8")), "archivo"
    elif args.sin_prs:
        prs, de_donde = None, "sin PR (--sin-prs)"
    else:
        desde = (datetime.now(timezone.utc) - timedelta(days=args.dias_de_pr)).strftime("%Y-%m-%d")
        prs, de_donde = prs_mergeados(repo, desde)
    if prs is not None:
        menciones += menciones_de_prs(prs, ids)
    vs = veredictos(texto, menciones, con_prs=prs is not None)
    sha = _git("rev-parse", "--short=8", args.rama, cwd=repo).stdout.strip() or "?"
    info = {"abiertos": len(ids), "main": sha, "prs": de_donde if prs is not None else f"no ({de_donde})"}
    return archivo, texto, vs, info


def _mostrar(vs: list[Veredicto], info: dict, como_json: bool) -> None:
    if como_json:
        print(json.dumps({**info, "hallazgos": [{**asdict(v), "menciones": [asdict(m) for m in v.menciones]}
                                                for v in vs]}, ensure_ascii=False, indent=1))
        return
    print(f"Al día con main ({info['main']}; PR: {info['prs']}): de {info['abiertos']} abiertos, {len(vs)} aparecen "
          "en main.")
    for tipo, titulo in (("entero", "Pasan a Hechos"), ("revisar", "Para revisar (quedan en Abiertos, marcados)")):
        grupo = [v for v in vs if v.veredicto == tipo]
        if grupo:
            print(f"\n{titulo}: {len(grupo)}")
        for v in grupo:
            print(f"  {v.hid} · {_corto(v.titulo, 90)} — {v.motivo}")
            for m in _evidencia(v):
                print(f"      {m.tipo + ('' if m.fuerte else '~'):9} {_cita(m)}: «{_corto(m.texto, 150)}»")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("orden", choices=("revisar", "aplicar"))
    p.add_argument("--cuaderno", help="la copia del cuaderno ($S/cuaderno) o el CUADERNO.md; por defecto $S/cuaderno")
    p.add_argument("--repo", help="el repo donde mirar main (por defecto, este)")
    p.add_argument("--rama", default="origin/main")
    p.add_argument("--sin-fetch", action="store_true", help="no traer main antes de mirar")
    p.add_argument("--prs", help="los PR mergeados en un JSON (number, title, body, mergedAt) en vez de gh")
    p.add_argument("--sin-prs", action="store_true", help="solo los commits (no pasa nada a Hechos solo)")
    p.add_argument("--dias-de-pr", type=int, default=DIAS_DE_PR, help="cuántos días de PR mergeados mirar")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    archivo, texto, vs, info = revisar(args)
    if args.orden == "revisar":
        _mostrar(vs, info, args.json)
        return 0
    nuevo, hecho = aplicar(texto, vs, datetime.now(timezone.utc), info["main"])
    if nuevo != texto:
        archivo.write_text(nuevo, encoding="utf-8", newline="\n")
    print(json.dumps({**info, **hecho, "cambio": nuevo != texto,
                      "que_sigue": ("subí el cuaderno: equipo.py subir --mensaje \"Cuaderno: al día con main\""
                                    if nuevo != texto else "nada que subir")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
