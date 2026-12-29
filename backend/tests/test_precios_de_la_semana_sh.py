"""precios_de_la_semana.sh: qué corre, qué anota y qué no hace nunca.

Sin red y sin scrapear: un PYTHON falso anota cómo lo llamaron y sale con 0 (o
con lo que pida la prueba). Lo que cuida (soporte del scrapeo, 02/12/2026):
- una corrida de una sola cadena nunca sube al Storage: subir_precios.py deja en
  el bucket solo lo que subió y dejaría a pricing con los archivos de esa sola cadena;
- cadenas.tsv dice cómo terminó cada cadena (124 = pasó su tope);
- lo de una corrida anterior en la misma carpeta pasa a anterior/;
- la lista de cadenas es la misma que la del veredicto (y el adjunto, lo de pricing).
Lo que corre el script se saltea si no hay bash (el de WSL no sirve: no entiende
las rutas de Windows).
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "precios_de_la_semana.sh"
sys.path.insert(0, str(SCRIPT.parent))
import scrapeo_liviano  # noqa: E402
import veredicto_scrapeo  # noqa: E402


def test_la_lista_de_cadenas_es_la_misma_que_la_del_veredicto_y_la_del_liviano():
    texto = SCRIPT.read_text(encoding="utf-8")
    todas = re.search(r'^TODAS="([^"]+)"', texto, re.M).group(1).split()
    lunes = re.search(r'^LUNES="([^"]+)"', texto, re.M).group(1).split()
    assert todas == veredicto_scrapeo.CADENAS
    # Desde el 29/12/2026, los lunes el scrapeo total: todas menos las que no dejan entrar al
    # servidor (Super en Casa y, desde el mismo día, Electrohogar). El adjunto (el liviano) sigue
    # siendo lo de pricing.
    assert lunes == veredicto_scrapeo.DEL_LUNES == [c for c in todas if c not in ("SuperEnCasa", "Electrohogar")]
    assert len(lunes) == 20 and set(lunes) <= set(todas)
    assert scrapeo_liviano.ESPERADAS == veredicto_scrapeo.DEL_ADJUNTO == ["GDU", "Ta-Ta", "ElDorado"]


def _bash() -> str | None:
    bash = shutil.which("bash")
    if not bash or "system32" in bash.lower():
        return None
    return bash


necesita_bash = pytest.mark.skipif(_bash() is None, reason="sin bash")

PYTHON_FALSO = """#!/usr/bin/env bash
# Un Python de mentira: anota cómo lo llamaron y sale con 0, salvo que la prueba
# pida que una cadena falle (FALLA) o se cuelgue (CUELGA).
echo "$* [sin búfer: ${PYTHONUNBUFFERED:-no}]" >> "$REGISTRO"
cadena=""; previo=""
for a in "$@"; do
  if [ "$previo" = "--cadenas" ]; then cadena="$a"; fi
  previo="$a"
done
if [ -n "$cadena" ] && [ "$cadena" = "${CUELGA:-}" ]; then sleep 10; fi
if [ -n "$cadena" ] && [ "$cadena" = "${FALLA:-}" ]; then exit 3; fi
exit 0
"""

_VARIABLES = ("CADENAS", "SOLO_BAJAR", "LIMITE_PAGINAS", "TOPE_POR_CADENA", "PRECIOS_S3_KEY_ID", "PYTHON")


def _correr(tmp_path: Path, **variables) -> tuple[subprocess.CompletedProcess, Path, list[str]]:
    # El script, con finales de línea LF (en Windows git lo deja con CRLF), en una
    # copia del árbol: el falso no necesita nada de backend/.
    copia = tmp_path / "backend" / "scripts" / "precios_de_la_semana.sh"
    copia.parent.mkdir(parents=True, exist_ok=True)
    copia.write_bytes(SCRIPT.read_bytes().replace(b"\r\n", b"\n"))
    falso = tmp_path / "python_falso"
    falso.write_bytes(PYTHON_FALSO.encode("utf-8"))
    falso.chmod(0o755)
    datos = tmp_path / "datos"
    registro = tmp_path / "registro.txt"
    registro.unlink(missing_ok=True)
    entorno = {k: v for k, v in os.environ.items() if k not in _VARIABLES}
    entorno.update({"PYTHON": falso.as_posix(), "REGISTRO": registro.as_posix(), **variables})
    r = subprocess.run([_bash(), copia.as_posix(), datos.as_posix()], env=entorno,
                       capture_output=True, text=True, encoding="utf-8", timeout=180)
    llamadas = registro.read_text(encoding="utf-8").splitlines() if registro.exists() else []
    return r, datos, llamadas


def _tsv(datos: Path) -> dict[str, str]:
    return {linea.split("\t")[0]: linea.split("\t")[1]
            for linea in (datos / "cadenas.tsv").read_text(encoding="utf-8").splitlines()}


@necesita_bash
def test_con_cadenas_nunca_sube_aunque_haya_clave(tmp_path):
    r, datos, llamadas = _correr(tmp_path, CADENAS="Ta-Ta LOi", PRECIOS_S3_KEY_ID="de-mentira")
    assert r.returncode == 0, r.stderr
    assert not any("subir_precios.py" in x for x in llamadas)
    assert "=== Sin subida: corrida parcial (la subida reemplaza los archivos de toda la semana)" in r.stdout
    assert "=== Subida al Storage" not in r.stdout
    # Bajó solo esas dos, y los Excel se arman igual (no es SOLO_BAJAR).
    assert [x.split("--cadenas ")[1].split()[0] for x in llamadas if "scrapeo_total.py" in x] == ["Ta-Ta", "LOi"]
    assert any("scrapeo_por_sucursal.py" in x for x in llamadas)
    assert (datos / "LISTO").exists()


@necesita_bash
def test_la_corrida_completa_con_clave_si_sube(tmp_path):
    """La otra mitad: sin CADENAS y con la clave, sube (con el Python falso no sube nada de verdad)."""
    r, _, llamadas = _correr(tmp_path, PRECIOS_S3_KEY_ID="de-mentira", TOPE_POR_CADENA="20s")
    assert r.returncode == 0, r.stderr
    assert sum("scrapeo_total.py" in x for x in llamadas) == len(veredicto_scrapeo.DEL_LUNES) == 20
    assert any("subir_precios.py" in x for x in llamadas)
    assert "=== Subida al Storage" in r.stdout


@necesita_bash
def test_sin_clave_lo_dice_y_solo_bajar_no_arma_ni_sube(tmp_path):
    r, _, llamadas = _correr(tmp_path, CADENAS="Pigalle")
    assert "=== Sin subida: corrida parcial" in r.stdout
    r, _, llamadas = _correr(tmp_path, TOPE_POR_CADENA="20s")
    assert "=== Sin subida: no hay clave del Storage" in r.stdout
    assert not any("subir_precios.py" in x for x in llamadas)
    r, _, llamadas = _correr(tmp_path, CADENAS="Pigalle", SOLO_BAJAR="1", PRECIOS_S3_KEY_ID="de-mentira")
    assert "=== Sin Excel ni subida: SOLO_BAJAR (solo se baja)" in r.stdout
    # Solo baja: el scrapeo y su control de precios.
    assert [x.split()[0] for x in llamadas] == ["scripts/scrapeo_total.py", "scripts/verificar_precios.py"]


@necesita_bash
def test_el_control_de_precios_va_despues_de_bajar_con_las_mismas_cadenas(tmp_path):
    """Ivan, 09/12/2026: «que los precios correspondan realmente a los precios que se muestran en la
    web». También con SOLO_BAJAR: es lo que usa la reproducción del soporte, y sin el control el
    veredicto de una prueba no puede decir si los precios quedaron bien."""
    r, datos, llamadas = _correr(tmp_path, CADENAS="Ta-Ta SanRoque", SOLO_BAJAR="1")
    assert r.returncode == 0, r.stderr
    control = [x for x in llamadas if "verificar_precios.py" in x]
    assert len(control) == 1 and llamadas.index(control[0]) == len(llamadas) - 1
    assert f"--dir {datos.as_posix()} --cadenas Ta-Ta SanRoque" in control[0]
    assert "=== Control de precios" in r.stdout
    # Si no se pudo, lo dice (y el veredicto lo cuenta en la entrega).
    r, _, _ = _correr(tmp_path, CADENAS="Ta-Ta", SOLO_BAJAR="1", FALLA="Ta-Ta")
    assert "!!! no se pudo hacer el control de precios (ver control_de_precios.log)" in r.stdout


@necesita_bash
def test_cadenas_tsv_anota_como_termino_cada_una(tmp_path):
    r, datos, llamadas = _correr(tmp_path, CADENAS="Ta-Ta LOi ElDorado", SOLO_BAJAR="1",
                          FALLA="LOi", CUELGA="ElDorado", TOPE_POR_CADENA="2s")
    assert _tsv(datos) == {"Ta-Ta": "0", "LOi": "3", "ElDorado": "124"}
    linea = (datos / "cadenas.tsv").read_text(encoding="utf-8").splitlines()[0].split("\t")
    assert len(linea) == 4 and int(linea[2]) <= int(linea[3])   # inicio y fin, en segundos
    assert "!!! LOi terminó con error (código 3)" in r.stdout
    assert "!!! ElDorado pasó su tope (2s)" in r.stdout
    # Sin búfer: si una cadena pasa su tope, el log tiene lo que hizo hasta ahí.
    assert all(x.endswith("[sin búfer: 1]") for x in llamadas)


@necesita_bash
def test_lo_de_la_corrida_anterior_pasa_a_anterior(tmp_path):
    datos = tmp_path / "datos"
    (datos / "excel").mkdir(parents=True)
    (datos / "cache").mkdir()
    for nombre in ("GDU.jsonl", "resumen.json", "cadenas.tsv", "pip.log", "corrida.log", "excel/indice.json",
                   "cache/gdu_jwt_cache.json"):
        (datos / nombre).write_text("de la semana pasada", encoding="utf-8")
    (datos / "anterior").mkdir()
    (datos / "anterior" / "Viejo.jsonl").write_text("de hace dos semanas", encoding="utf-8")

    r, datos, _ = _correr(tmp_path, CADENAS="Ta-Ta", SOLO_BAJAR="1")
    assert r.returncode == 0, r.stderr
    for nombre in ("GDU.jsonl", "resumen.json", "cadenas.tsv", "pip.log", "excel/indice.json"):
        assert (datos / "anterior" / nombre).read_text(encoding="utf-8") == "de la semana pasada"
    assert not (datos / "GDU.jsonl").exists() and not (datos / "excel").exists()
    assert not (datos / "anterior" / "Viejo.jsonl").exists()          # pisa la anterior
    assert (datos / "corrida.log").read_text(encoding="utf-8") == "de la semana pasada"
    assert (datos / "cache" / "gdu_jwt_cache.json").exists()
    assert _tsv(datos) == {"Ta-Ta": "0"}                              # cadenas.tsv es de esta corrida
