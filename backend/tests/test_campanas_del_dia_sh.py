"""campanas_del_dia.sh: qué corre y en qué orden, sin red ni scrapeo. Un PYTHON falso anota cómo lo
llamaron. Lo que cuida: si el OCR no carga, corre con --sin-ocr y lo dice; sin la clave del Storage,
sigue sin historial y lo dice; con la clave, baja el historial antes (y compara con el último día) y
sube el día después; siempre deja LISTO. Se saltea si no hay bash (el de WSL no sirve)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "campanas" / "campanas_del_dia.sh"

PYTHON_FALSO = r"""#!/usr/bin/env bash
echo "$*" >> "$REGISTRO"
if [ "$1" = "-c" ]; then
  case "$2" in *rapidocr*) [ -n "${OCR_ANDA:-}" ] && exit 0; exit 1 ;; esac
  exit 0
fi
case "$1" in
  *campanas_del_dia.py)
    previo=""; for a in "$@"; do
      [ "$previo" = "--salida" ] && salida="$a"; [ "$previo" = "--fecha" ] && fecha="$a"; previo="$a"
    done
    echo '{"fecha": "'"$fecha"'", "promos": []}' > "$salida/campanas_$fecha.json" ;;
  *historial_campanas.py)
    if [ "$2" = "bajar" ]; then mkdir -p "$4" && echo '{}' > "$4/2026-12-04.json" && echo '{}' > "$4/2026-12-03.json"; fi ;;
  *resumen_del_dia.py) echo '{}' ;;
esac
exit 0
"""

_VARIABLES = ("PYTHON", "SIN_OCR", "FECHA", "SIN_SUBIR", "OCR_ANDA", "PRECIOS_S3_KEY_ID", "PRECIOS_S3_SECRET",
              "PRECIOS_S3_ENDPOINT", "PRECIOS_S3_REGION")


def _bash() -> str | None:
    bash = shutil.which("bash")
    if not bash or "system32" in bash.lower():
        return None
    return bash


necesita_bash = pytest.mark.skipif(_bash() is None, reason="sin bash")


def _correr(tmp_path: Path, **variables):
    copia = tmp_path / "campanas" / "campanas_del_dia.sh"
    copia.parent.mkdir(parents=True, exist_ok=True)
    copia.write_bytes(SCRIPT.read_bytes().replace(b"\r\n", b"\n"))
    falso = tmp_path / "python_falso"
    falso.write_bytes(PYTHON_FALSO.encode("utf-8"))
    falso.chmod(0o755)
    datos, registro = tmp_path / "datos", tmp_path / "registro.txt"
    registro.unlink(missing_ok=True)
    entorno = {k: v for k, v in os.environ.items() if k not in _VARIABLES}
    entorno.update({"PYTHON": falso.as_posix(), "REGISTRO": registro.as_posix(), "FECHA": "2026-12-07", **variables})
    r = subprocess.run([_bash(), copia.as_posix(), datos.as_posix()], env=entorno, capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    llamadas = registro.read_text(encoding="utf-8").splitlines() if registro.exists() else []
    return r, datos, llamadas


def _scrapeo(llamadas):
    return next(x for x in llamadas if "campanas_del_dia.py" in x)


@necesita_bash
def test_sin_ocr_ni_clave_corre_igual_y_lo_dice(tmp_path):
    r, datos, llamadas = _correr(tmp_path)
    assert r.returncode == 0, r.stderr
    assert "=== Sin OCR: no se pudo instalar" in r.stdout
    assert "=== Sin historial: falta la clave del Storage (PRECIOS_S3_*)" in r.stdout
    assert "--sin-ocr" in _scrapeo(llamadas) and "--anterior" not in _scrapeo(llamadas)
    assert f"--salida {datos.as_posix()} --fecha 2026-12-07" in _scrapeo(llamadas)
    assert not any("historial_campanas.py" in x for x in llamadas)
    assert any("resumen_del_dia.py" in x for x in llamadas)  # el resumen sale igual
    assert (datos / "LISTO").exists() and (datos / "resumen.json").exists()


@necesita_bash
def test_con_ocr_y_clave_baja_el_historial_compara_con_el_ultimo_dia_y_sube(tmp_path):
    r, datos, llamadas = _correr(tmp_path, OCR_ANDA="1", PRECIOS_S3_KEY_ID="de-mentira",
                                 PRECIOS_S3_SECRET="de-mentira", PRECIOS_S3_ENDPOINT="https://s3.falso")
    assert r.returncode == 0, r.stderr
    hist = [i for i, x in enumerate(llamadas) if "historial_campanas.py" in x]
    i_scrapeo = llamadas.index(_scrapeo(llamadas))
    assert "bajar" in llamadas[hist[0]] and hist[0] < i_scrapeo  # primero baja
    assert "subir" in llamadas[hist[-1]] and hist[-1] > i_scrapeo  # después sube
    assert f"--anterior {(datos / 'historial' / '2026-12-04.json').as_posix()}" in _scrapeo(llamadas)
    assert "--sin-ocr" not in _scrapeo(llamadas)
    assert "=== «Nuevas hoy» contra 2026-12-04" in r.stdout


@necesita_bash
def test_sin_subir_no_sube(tmp_path):
    r, _, llamadas = _correr(tmp_path, SIN_OCR="1", SIN_SUBIR="1", PRECIOS_S3_KEY_ID="x", PRECIOS_S3_SECRET="x",
                             PRECIOS_S3_ENDPOINT="https://s3.falso")
    assert r.returncode == 0, r.stderr
    assert "=== Sin OCR: SIN_OCR" in r.stdout and "=== Sin subida: SIN_SUBIR" in r.stdout
    assert not any("historial_campanas.py subir" in x for x in llamadas)
