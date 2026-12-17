"""campanas_del_dia.sh (el lado de Valentina): qué corre y en qué orden, sin red ni scrapeo. Un PYTHON
falso anota cómo lo llamaron. Lo que cuida: con la cuenta de la plataforma, espera la corrida del
servidor y baja el día; lo que no salió ahí (o todo, sin la cuenta) lo corre desde la nube y lo
suma; dice si el historial anduvo; siempre deja LISTO. Se saltea si no hay bash (el de WSL no sirve)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "campanas" / "campanas_del_dia.sh"

PYTHON_FALSO = r"""#!/usr/bin/env bash
if [ "$1" = "-c" ]; then exec "$PYTHON_DE_VERDAD" "$@"; fi
echo "$*" >> "$REGISTRO"
previo=""; for a in "$@"; do
  [ "$previo" = "--salida" ] && salida="$a"; [ "$previo" = "--fecha" ] && fecha="$a"
  [ "$previo" = "--destino" ] && destino="$a"; previo="$a"
done
case "$1" in
  *plataforma_campanas.py)
    case "$2" in
      esperar) echo '{"estado": "terminada"}'; exit "${ESPERA_RC:-0}" ;;
      bajar)
        [ -n "${SIN_DIA:-}" ] || echo '{"fecha": "'"$fecha"'", "promos": []}' > "$destino/campanas_$fecha.json"
        mkdir -p "$destino/historial" && echo '{}' > "$destino/historial/2026-12-04.json"
        echo '{"historial": "'"${HISTORIAL_FALSO:-ok}"'"}' > "$destino/plataforma.json"
        echo '{"dia": true}' ;;
    esac ;;
  *completar_desde_la_nube.py)
    if [ "$2" = "faltan" ]; then
      "$PYTHON_DE_VERDAD" -c 'import json,os; print(json.dumps({"correr": [c for c in os.environ.get("FALTAN","").split(",") if c]}))'
    fi ;;
  *campanas_del_dia.py)
    mkdir -p "$salida" && echo '{"fecha": "'"$fecha"'", "promos": []}' > "$salida/campanas_$fecha.json" ;;
  *resumen_del_dia.py|*lecturas_valentina.py) echo '{}' ;;
esac
exit 0
"""

_VARIABLES = ("PYTHON", "FECHA", "VIP_API", "VIP_EMAIL", "VIP_CLAVE", "ESPERA_RC", "SIN_DIA", "HISTORIAL_FALSO", "FALTAN")
CUENTA = {"VIP_API": "https://plataforma.falsa/api/v1", "VIP_EMAIL": "agente@falso.test", "VIP_CLAVE": "de-mentira"}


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
    entorno.update({"PYTHON": falso.as_posix(), "REGISTRO": registro.as_posix(), "FECHA": "2026-12-07",
                    "PYTHON_DE_VERDAD": Path(sys.executable).as_posix(), **variables})
    r = subprocess.run([_bash(), copia.as_posix(), datos.as_posix()], env=entorno, capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    llamadas = registro.read_text(encoding="utf-8").splitlines() if registro.exists() else []
    return r, datos, llamadas


def _indice(llamadas, que):
    return next(i for i, x in enumerate(llamadas) if que in x)


@necesita_bash
def test_con_la_cuenta_espera_la_plataforma_baja_el_dia_y_no_scrapea(tmp_path):
    r, datos, llamadas = _correr(tmp_path, **CUENTA)
    assert r.returncode == 0, r.stderr
    orden = [_indice(llamadas, x) for x in ("plataforma_campanas.py esperar", "plataforma_campanas.py bajar",
                                            "completar_desde_la_nube.py faltan", "resumen_del_dia.py",
                                            "lecturas_valentina.py pendientes")]
    assert orden == sorted(orden)
    assert not any("campanas_del_dia.py" in x for x in llamadas)  # nada que completar desde la nube
    assert "=== No hace falta completar nada desde la nube" in r.stdout
    assert (datos / "historial.estado").read_text(encoding="utf-8").strip() == "ok"
    assert (datos / "LISTO").exists()
    assert "de-mentira" not in r.stdout + r.stderr  # la clave no se muestra nunca


@necesita_bash
def test_lo_que_falto_en_la_plataforma_se_corre_desde_la_nube_y_se_suma(tmp_path):
    r, datos, llamadas = _correr(tmp_path, FALTAN="Fama,LOi", **CUENTA)
    assert r.returncode == 0, r.stderr
    scrapeo = llamadas[_indice(llamadas, "campanas_del_dia.py")]
    assert "--solo-cadenas Fama,LOi" in scrapeo and "--camino Valentina directo" in scrapeo
    assert f"--anterior {(datos / 'historial' / '2026-12-04.json').as_posix()}" in scrapeo
    assert _indice(llamadas, "completar_desde_la_nube.py unir") > _indice(llamadas, "campanas_del_dia.py")
    assert _indice(llamadas, "resumen_del_dia.py") > _indice(llamadas, "completar_desde_la_nube.py unir")
    assert "=== Desde la nube: Fama,LOi" in r.stdout


@necesita_bash
def test_sin_la_cuenta_todo_sale_desde_la_nube_y_lo_dice(tmp_path):
    todas = "Disco,Devoto,Géant,Ta-Ta,El Dorado,Fama"
    r, datos, llamadas = _correr(tmp_path, FALTAN=todas)
    assert r.returncode == 0, r.stderr
    assert "!!! Faltan VIP_API, VIP_EMAIL y VIP_CLAVE" in r.stdout
    assert not any("plataforma_campanas.py" in x for x in llamadas)
    assert f"--solo-cadenas {todas}" in llamadas[_indice(llamadas, "campanas_del_dia.py")]
    assert (datos / "historial.estado").read_text(encoding="utf-8").strip() == "sin la cuenta de la plataforma"
    assert (datos / "LISTO").exists()


@necesita_bash
def test_si_el_historial_no_anduvo_lo_dice_y_lo_deja_anotado(tmp_path):
    r, datos, _ = _correr(tmp_path, HISTORIAL_FALSO="fallo: la lista de dias no respondio", **CUENTA)
    assert r.returncode == 0, r.stderr
    assert "!!! Historial: fallo: la lista de dias no respondio" in r.stdout
    assert (datos / "historial.estado").read_text(encoding="utf-8").startswith("fallo")


@necesita_bash
def test_si_la_corrida_de_la_plataforma_fallo_lo_dice_y_sigue(tmp_path):
    r, datos, _ = _correr(tmp_path, ESPERA_RC="3", SIN_DIA="1", FALTAN="Fama", **CUENTA)
    assert r.returncode == 0, r.stderr
    assert "!!! La corrida de la plataforma no terminó bien" in r.stdout
    assert "=== Desde la nube: Fama" in r.stdout and (datos / "LISTO").exists()


@necesita_bash
def test_los_lunes_baja_lo_de_la_presentacion_de_gdu_y_los_otros_dias_no(tmp_path):
    """Ivan (15/12/2026): la presentación de GDU va solo en el mail de los lunes. El lunes (por FECHA),
    después de dejar todo lo demás, baja las secciones y todos los banners de GDU; otro día, nada."""
    r, datos, llamadas = _correr(tmp_path, **CUENTA)  # el 07/12/2026 es lunes
    assert r.returncode == 0, r.stderr
    (pres,) = [x for x in llamadas if "plataforma_campanas.py presentacion" in x]
    assert "--fecha 2026-12-07" in pres and f"--destino {datos.as_posix()}" in pres
    assert _indice(llamadas, "plataforma_campanas.py presentacion") > _indice(llamadas, "lecturas_valentina.py pendientes")
    assert "=== Para la presentación de GDU" in r.stdout and (datos / "LISTO").exists()
    r, _, llamadas = _correr(tmp_path, FECHA="2026-12-08", **CUENTA)  # martes
    assert r.returncode == 0 and not any("presentacion" in x for x in llamadas)
    # Sin la cuenta de la plataforma no hay de dónde bajarlos: la presentación sale con lo de la nube.
    r, _, llamadas = _correr(tmp_path, FALTAN="Disco,Devoto")
    assert r.returncode == 0 and not any("presentacion" in x for x in llamadas)
