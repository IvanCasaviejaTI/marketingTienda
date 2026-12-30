"""El cuaderno al día con lo publicado (pizarra #50, 30/12/2026).

`al_dia.py` (skill cuaderno-de-hallazgos) cruza los «Abiertos» del cuaderno con los commits de main y los PR
mergeados que los nombran: lo arreglado entero pasa a Hechos con su PR, lo que se arregló en parte queda abierto con
una línea «En main» y lo que solo aparece en una lista de hallazgos nuevos no cuenta. Las frases de las pruebas son
las de los PR de verdad (#225, #298, #304, #305, #307), que es lo que el script tiene que saber leer.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / ".claude" / "skills" / "cuaderno-de-hallazgos" / "scripts" / "al_dia.py"


@pytest.fixture(scope="module")
def al():
    spec = importlib.util.spec_from_file_location("cuaderno_al_dia", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo      # las dataclasses lo buscan ahí
    spec.loader.exec_module(modulo)
    return modulo


def _tipos(al, **kw) -> dict[str, tuple[str, bool]]:
    kw.setdefault("ref", "#1")
    kw.setdefault("fecha", "2026-12-30T12:00:00+00:00")
    kw.setdefault("titulo", "")
    kw.setdefault("cuerpo", "")
    return {m.hid: (m.tipo, m.fuerte) for m in al.menciones_de_un_texto(**kw)}


# ---------------------------------------------------------------------------
# Cómo se lee cada mención
# ---------------------------------------------------------------------------

def test_el_titulo_de_un_commit_cuenta_como_arreglo_de_todos_los_que_nombra(al):
    t = _tipos(al, titulo="Tablero: el menú «Mover» no se corta y en el celular se ven las tarjetas (H-092, H-093, H-052)")
    assert t == {"H-092": ("arreglo", True), "H-093": ("arreglo", True), "H-052": ("arreglo", True)}
    assert _tipos(al, titulo="Mi competencia: las cifras dicen de qué día son (lo que quedaba de H-160)") == {
        "H-160": ("arreglo", True)}


def test_arreglado_ya_estaba_y_en_parte(al):
    cuerpo = """## Hallazgo por hallazgo

- **H-188** (cuenta sin nombre): **arreglado**. Una cuenta en blanco da 422.
- **H-192** (cargar una factura): **arreglado en parte**. En el menú dice «Facturas y presupuesto».
- **H-187** (monto negativo): **arreglado**. El servidor da 422. **No se hizo:** borrar un movimiento ya guardado.
- **H-004** (nombre del mundo): **arreglado en el menú**. El segundo «Cambiar mundo» **no se tocó**: es de otro agente.
- **H-031** (pantallas vacías): **arreglado en Campañas y Conexiones**. Finanzas y Cenefas quedan para sus áreas.
- **H-173** (link pálido): **ya estaba** (violeta subrayado de 14 px).
- **H-054** («Cambiar el pedido»): **no se hizo**. Es un rediseño del formulario.
"""
    t = _tipos(al, cuerpo=cuerpo)
    assert t["H-188"] == ("arreglo", True)
    assert t["H-173"] == ("arreglo", True)
    assert t["H-192"][0] == t["H-187"][0] == t["H-004"][0] == t["H-031"][0] == "parcial"
    assert t["H-054"] == ("no", True)


def test_no_se_hizo_aca_porque_lo_resolvio_otro_pr_es_arreglo(al):
    t = _tipos(al, cuerpo="- **H-201 · no se hizo acá:** lo resolvió la rutina del día en el #299 (ya en `main`).")
    assert t == {"H-201": ("arreglo", True)}


def test_una_seccion_hecho_en_parte_baja_lo_de_abajo(al):
    cuerpo = """**Arreglados**
- **H-195**: al pasar de mes, la grilla arranca en el día 1.

**Hecho en parte**
- **H-051** (calendario en el celular): ya no aparece la tira, y H-177/H-195 ya llevan a hoy. Lo que falta es
  rediseñar la cabecera.
"""
    t = _tipos(al, cuerpo=cuerpo)
    assert t["H-195"] == ("arreglo", True)
    # H-195 dentro de la viñeta de H-051 es una referencia: no le cambia nada.
    assert t["H-051"][0] == "parcial"


def test_las_listas_de_hallazgos_nuevos_no_cuentan_como_arreglo(al):
    cuerpo = """**Qué vio el recorrido:** ciclo completo.
6 hallazgos nuevos (🔴 0 · 🟠 2 · 🟡 3 · ⚪ 1): H-111..H-116.
- H-114 🟡 Miniaturas de la entrega muestran solo la medida, no qué pieza es.
- H-116 🟡 Dos estilos de botón apagado.

**Nuevos hallazgos (6):**
- H-171 ⚪ Conectar mi calendario no cierra con Escape.
- H-176 🟡 La ficha dice «Todavía no hay archivos» aunque la agencia mandó 3 (arreglado acá).

Sofía: ciclo completo. Nuevos: 8 (🔴 0 · 🟠 1) — H-130 🟡 (lista de usuarios apretada). Ya no pasa: H-117.
"""
    t = _tipos(al, cuerpo=cuerpo)
    assert t["H-114"] == ("no", False) and t["H-116"] == ("no", False) and t["H-171"] == ("no", False)
    assert t["H-176"] == ("arreglo", True)       # la que dice «(arreglado acá)», sí
    assert t["H-130"] == ("no", False)
    assert t["H-117"] == ("arreglo", True)


def test_nombrar_un_hallazgo_sin_palabras_es_debil(al):
    t = _tipos(al, cuerpo="## Mejora 2 · Dar de baja a alguien sin sorpresas (H-049 + H-061 + H-011)\n\n"
                          "Backend: tests/test_entrada.py (nuevo: H-012, H-148).")
    assert t["H-061"] == ("arreglo", False)
    assert t["H-012"] == ("no", False)


def test_en_el_cuerpo_de_un_squash_cada_viñeta_es_el_titulo_de_un_commit(al):
    cuerpo = "* Cenefas: volver a bajar las de las últimas 24 horas (H-201)\n* Cenefas: lo que encontró Ramiro (H-201)"
    assert _tipos(al, cuerpo=cuerpo, es_commit=True) == {"H-201": ("arreglo", True)}


# ---------------------------------------------------------------------------
# El veredicto: manda lo último que se publicó
# ---------------------------------------------------------------------------

CUADERNO_CHICO = """# Cuaderno

**Resumen:** 2 abiertos · 0 hechos.

## En curso

_Nada._

## Abiertos (de más a menos importante)

### H-001 · Uno
- **Qué ve una persona:** algo.

### H-002 · Dos
- **Qué ve una persona:** otra cosa.

## Hechos

## Descartados (no volver a proponer)
"""


def _m(al, hid, tipo, cuando, ref="#1", fuerte=True):
    return al.Mencion(hid=hid, ref=ref, fecha=cuando, titulo="t", texto="x", tipo=tipo, refs=[ref], fuerte=fuerte)


def test_un_pr_posterior_que_hizo_lo_que_quedaba_gana_al_de_antes_en_parte(al):
    ms = [_m(al, "H-001", "parcial", "2026-12-28T12:00:00+00:00", "#10"),
          _m(al, "H-001", "arreglo", "2026-12-30T12:00:00+00:00", "#20"),
          _m(al, "H-002", "arreglo", "2026-12-28T12:00:00+00:00", "#10"),
          _m(al, "H-002", "parcial", "2026-12-30T12:00:00+00:00", "#20")]
    v = {x.hid: x.veredicto for x in al.veredictos(CUADERNO_CHICO, ms, con_prs=True)}
    assert v == {"H-001": "entero", "H-002": "revisar"}


def test_lo_publicado_junto_que_dice_en_parte_frena(al):
    # El commit dice «(H-001)» y su PR, mergeado en el mismo minuto, «arreglado en parte».
    ms = [_m(al, "H-001", "arreglo", "2026-12-30T12:00:00+00:00", "abc1234"),
          _m(al, "H-001", "parcial", "2026-12-30T12:00:40+00:00", "#20")]
    assert al.veredictos(CUADERNO_CHICO, ms, con_prs=True)[0].veredicto == "revisar"


def test_solo_debil_o_sin_los_pr_no_pasa_solo(al):
    debil = [_m(al, "H-001", "arreglo", "2026-12-30T12:00:00+00:00", fuerte=False)]
    assert al.veredictos(CUADERNO_CHICO, debil, con_prs=True)[0].veredicto == "revisar"
    fuerte = [_m(al, "H-001", "arreglo", "2026-12-30T12:00:00+00:00")]
    assert al.veredictos(CUADERNO_CHICO, fuerte, con_prs=False)[0].veredicto == "revisar"
    # Un «no» débil (una lista de nuevos) junto a un arreglo dicho con palabras no lo frena.
    junto = fuerte + [_m(al, "H-001", "no", "2026-12-30T12:01:00+00:00", "#21", fuerte=False)]
    assert al.veredictos(CUADERNO_CHICO, junto, con_prs=True)[0].veredicto == "entero"


def test_lo_que_ya_nombra_su_linea_en_main_no_se_vuelve_a_marcar(al):
    texto = CUADERNO_CHICO.replace("- **Qué ve una persona:** algo.",
                                   "- **Qué ve una persona:** algo.\n- **En main (29/12):** #12. **Queda:** el otro botón.")
    # El PR ya está nombrado; su commit (sin número, publicado en el mismo minuto) también se da por visto.
    ms = [_m(al, "H-001", "parcial", "2026-12-29T13:00:00+00:00", "#12"),
          _m(al, "H-001", "arreglo", "2026-12-29T13:00:30+00:00", "abc1234")]
    assert al.veredictos(texto, ms, con_prs=True) == []
    # Lo que se publica después, sí.
    ms.append(_m(al, "H-001", "arreglo", "2026-12-30T15:00:00+00:00", "#30"))
    assert [v.veredicto for v in al.veredictos(texto, ms, con_prs=True)] == ["entero"]


def test_lo_que_solo_dice_no_se_hizo_no_aparece(al):
    ms = [_m(al, "H-001", "no", "2026-12-30T12:00:00+00:00")]
    assert al.veredictos(CUADERNO_CHICO, ms, con_prs=True) == []


# ---------------------------------------------------------------------------
# De punta a punta: un repo con commits, los PR y el cuaderno
# ---------------------------------------------------------------------------

CUADERNO = """# Cuaderno del Equipo nocturno de Core Tienda

**Resumen:** 5 abiertos · 1 hecho · 0 descartados (29/12).

## En curso

**Puesta al día (29/12):** nada en curso.

## Abiertos (de más a menos importante)

### H-201 · En el celular no se encuentra cómo volver a bajar las cenefas
- **Gravedad:** 🟠 Traba · **Quién:** equipo
- **Qué ve una persona:** no encuentra dónde volver a bajarlas.
- **Estado:** En curso (29/12), rama `equipo/2026-12-29`.

### H-192 · Cargar una factura: Finanzas no se encuentra
- **Qué ve una persona:** nada dice «factura».

### H-193 · Quien solo puede mirar no ve ningún aviso
- **Qué ve una persona:** busca «Nueva acción» y no está.

### H-004 · El nombre del mundo se corta
- **Qué ve una persona:** «Tienda In…».
- **En main (29/12):** #12 ({sha_004}): arreglado en el menú. **Queda:** el «Cambiar mundo» del calendario.

### H-116 · Dos estilos de botón apagado
- **Qué ve una persona:** lila lavado.

## Hechos

### H-200 · Un lote con un Excel malo
- **Estado:** Hecho (29/12): en main por #287.

## Descartados (no volver a proponer)

_Nada todavía._
"""

PRS = [
    {"number": 12, "title": "Hallazgos: lo general (H-004)", "mergedAt": "2026-12-29T13:00:00Z",
     "body": "- **H-004** (nombre del mundo): **arreglado en el menú**. El otro **no se tocó**."},
    {"number": 20, "title": "Hallazgos del Escuadrón: Finanzas (H-192)", "mergedAt": "2026-12-30T12:51:00Z",
     "body": "## Por hallazgo\n\n- **H-192** (cargar una factura): **arreglado en parte**. El menú dice «Facturas»."},
    {"number": 21, "title": "Hallazgos del Escuadrón: Calendario (H-193)", "mergedAt": "2026-12-30T12:52:00Z",
     "body": "**Arreglados**\n- **H-193**: quien solo puede mirar lee «Podés mirar el calendario»."},
    {"number": 22, "title": "Lo del día · 29/12: volver a bajar cenefas", "mergedAt": "2026-12-30T12:31:00Z",
     "body": "## 1. Cenefas: volver a bajar las de las últimas 24 horas\n\n**Control:** VERDE de Ramiro."},
    {"number": 23, "title": "Hallazgos del Escuadrón: Cenefas", "mergedAt": "2026-12-30T13:33:00Z",
     "body": "- **H-201 · no se hizo acá:** lo resolvió la rutina del día en el #22 (ya en `main`)."},
    {"number": 9, "title": "🌙 Campanita sin avisos viejos · 26/11", "mergedAt": "2026-11-26T10:00:00Z",
     "body": "6 hallazgos nuevos (🔴 0 · 🟠 2): H-111..H-116.\n- H-116 🟡 Dos estilos de botón apagado."},
]


def _git(repo: Path, *args: str, fecha: str | None = None) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "Prueba", "GIT_AUTHOR_EMAIL": "prueba@example.invalid",
           "GIT_COMMITTER_NAME": "Prueba", "GIT_COMMITTER_EMAIL": "prueba@example.invalid"}
    if fecha:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = fecha
    r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env=env, check=True)
    return r.stdout.strip()


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "commit", "-q", "--allow-empty", "-m", "Arranque", fecha="2026-11-20T10:00:00+00:00")
    _git(r, "commit", "-q", "--allow-empty", "-m", "La margarita como logo y el mundo entero en el menú (H-004)",
         fecha="2026-12-29T13:00:00+00:00")
    _git(r, "commit", "-q", "--allow-empty", "-m", "Finanzas: se encuentra desde el menú (H-192)",
         fecha="2026-12-30T12:51:00+00:00")
    _git(r, "commit", "-q", "--allow-empty", "-m", "Calendario: quien solo mira lo sabe (H-193)",
         fecha="2026-12-30T12:52:00+00:00")
    _git(r, "commit", "-q", "--allow-empty", "-m", "Lo del día · 29/12: volver a bajar cenefas (#22)",
         "-m", "* Cenefas: volver a bajar las de las últimas 24 horas (H-201)", fecha="2026-12-30T12:31:00+00:00")
    return r


@pytest.fixture()
def cuaderno(tmp_path, repo):
    c = tmp_path / "cuaderno"
    (c / "cuaderno").mkdir(parents=True)
    sha_004 = _git(repo, "log", "-1", "--format=%h", "--grep", "H-004")
    (c / "cuaderno" / "CUADERNO.md").write_text(CUADERNO.replace("{sha_004}", sha_004), encoding="utf-8")
    (tmp_path / "prs.json").write_text(json.dumps(PRS, ensure_ascii=False), encoding="utf-8")
    return c


def _correr(al, cuaderno: Path, repo: Path, *extra: str) -> None:
    args = ["aplicar", "--cuaderno", str(cuaderno), "--repo", str(repo), "--rama", "main", "--sin-fetch", *extra]
    if "--sin-prs" not in extra:
        args += ["--prs", str(cuaderno.parent / "prs.json")]
    assert al.main(args) == 0


def _secciones(al, texto: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for b in al.bloques(texto.splitlines()):
        out.setdefault(b.seccion, []).append(b.hid)
    return out


def test_aplicar_pasa_lo_entero_marca_lo_de_a_medias_y_no_repite(al, repo, cuaderno, capsys):
    _correr(al, cuaderno, repo)
    salida = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert salida["a_hechos"] == ["H-201", "H-193"] and salida["para_revisar"] == ["H-192"] and salida["cambio"]

    texto = (cuaderno / "cuaderno" / "CUADERNO.md").read_text(encoding="utf-8")
    s = _secciones(al, texto)
    assert s["Abiertos"] == ["H-192", "H-004", "H-116"]
    # Arriba de Hechos, en el orden en que estaban, antes de lo que ya había.
    assert s["Hechos"] == ["H-201", "H-193", "H-200"]

    lineas = texto.splitlines()
    estado_201 = next(x for x in lineas if x.startswith("- **Estado:** Hecho") and "#23" in x)
    assert "#22" in estado_201 or "(#22)" in estado_201
    assert "no visto en pantalla sobre main" in estado_201
    assert "- **Estado (antes):** En curso (29/12), rama `equipo/2026-12-29`." in lineas
    assert any(x.startswith("- **Estado:** Hecho") and "#21" in x for x in lineas)

    # H-192: queda, con su línea «En main» y lo que dijo el PR.
    i = lineas.index("### H-192 · Cargar una factura: Finanzas no se encuentra")
    marca = lineas[i + 2]
    assert marca.startswith("- **En main (") and "para revisar" in marca and "#20" in marca and "en parte" in marca
    # H-004 ya tenía su línea «En main» con #12: no se vuelve a marcar. H-116 solo estaba en una lista de nuevos.
    assert sum(1 for x in lineas if x.startswith("- **En main")) == 2

    assert lineas[2].startswith("**Resumen:** 3 abiertos · 3 hechos · 0 descartados, contados (")
    assert lineas[2].endswith("· antes: 5 abiertos · 1 hecho · 0 descartados (29/12).")
    assert any(x.startswith("**Al día con main (") and "H-201 y H-193" in x and "H-192" in x for x in lineas)

    # La segunda vez no hay nada nuevo: no cambia nada.
    _correr(al, cuaderno, repo)
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["cambio"] is False
    assert (cuaderno / "cuaderno" / "CUADERNO.md").read_text(encoding="utf-8") == texto


def test_sin_los_pr_no_pasa_nada_a_hechos_solo(al, repo, cuaderno, capsys):
    _correr(al, cuaderno, repo, "--sin-prs")
    salida = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert salida["a_hechos"] == []
    assert set(salida["para_revisar"]) == {"H-201", "H-192", "H-193"}
    texto = (cuaderno / "cuaderno" / "CUADERNO.md").read_text(encoding="utf-8")
    assert "sin los PR no se sabe" not in texto        # el motivo va en la salida, la línea dice lo publicado
    assert _secciones(al, texto)["Hechos"] == ["H-200"]


def test_revisar_no_toca_el_cuaderno(al, repo, cuaderno, capsys):
    antes = (cuaderno / "cuaderno" / "CUADERNO.md").read_text(encoding="utf-8")
    al.main(["revisar", "--cuaderno", str(cuaderno), "--repo", str(repo), "--rama", "main", "--sin-fetch",
             "--prs", str(cuaderno.parent / "prs.json")])
    salida = capsys.readouterr().out
    assert "de 5 abiertos, 3 aparecen en main" in salida
    assert "Pasan a Hechos: 2" in salida and "Para revisar (quedan en Abiertos, marcados): 1" in salida
    assert (cuaderno / "cuaderno" / "CUADERNO.md").read_text(encoding="utf-8") == antes


def test_las_lineas_propias_reemplazan_las_que_arma(al):
    ms = [_m(al, "H-001", "arreglo", "2026-12-30T12:00:00+00:00", "#20"),
          _m(al, "H-002", "parcial", "2026-12-30T12:00:00+00:00", "#20")]
    vs = al.veredictos(CUADERNO_CHICO, ms, con_prs=True)
    nuevo, hecho = al.aplicar(CUADERNO_CHICO, vs, datetime(2026, 12, 30, 19, tzinfo=timezone.utc), "abcd1234",
                              propias={"H-001": "- **Estado:** Hecho (30/12): a mano.",
                                       "H-002": "- **En main (30/12):** #20. **Queda:** algo."},
                              parrafo="**Puesta al día:** a mano.")
    assert hecho == {"a_hechos": ["H-001"], "para_revisar": ["H-002"]}
    assert "- **Estado:** Hecho (30/12): a mano." in nuevo
    assert "- **En main (30/12):** #20. **Queda:** algo." in nuevo
    assert "**Puesta al día:** a mano." in nuevo
