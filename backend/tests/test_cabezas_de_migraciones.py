"""Las cabezas de las migraciones (scripts/cabezas_de_migraciones.py).

El workflow que arma la rama `pruebas` (main + los PR con la etiqueta a-pruebas) lo usa para no
dejar dos cabezas de alembic: con dos, el servidor de pruebas no arranca.
"""
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND / "scripts"))

import cabezas_de_migraciones as cm  # noqa: E402


def _mig(carpeta: Path, nombre: str, rev: str, baja, anotada: bool = False):
    valor = repr(baja)
    linea_rev = f'revision: str = "{rev}"' if anotada else f'revision = "{rev}"'
    linea_baja = f"down_revision: str | None = {valor}" if anotada else f"down_revision = {valor}"
    (carpeta / nombre).write_text(f'"""{nombre}"""\n{linea_rev}\n{linea_baja}\n\ndef upgrade():\n    pass\n',
                                  encoding="utf-8")


def test_las_migraciones_de_main_tienen_una_sola_cabeza():
    assert len(cm.cabezas(cm.revisiones(BACKEND / "migrations" / "versions"))) == 1


def test_dos_pr_colgados_de_la_misma_dan_dos_cabezas(tmp_path: Path):
    _mig(tmp_path, "0094_a.py", "0094", None)
    _mig(tmp_path, "0095_b.py", "0095", "0094")
    _mig(tmp_path, "0096_pr_a.py", "0096", "0095")
    _mig(tmp_path, "0097_pr_b.py", "0097", "0095", anotada=True)
    assert cm.cabezas(cm.revisiones(tmp_path)) == ["0096", "0097"]


def test_una_migracion_que_une_dos_cabezas_deja_una(tmp_path: Path):
    _mig(tmp_path, "0095_b.py", "0095", None)
    _mig(tmp_path, "0096_pr_a.py", "0096", "0095")
    _mig(tmp_path, "0097_pr_b.py", "0097", "0095")
    _mig(tmp_path, "0098_une.py", "0098", ("0096", "0097"))
    assert cm.cabezas(cm.revisiones(tmp_path)) == ["0098"]


def test_lo_que_no_es_una_migracion_no_cuenta(tmp_path: Path):
    _mig(tmp_path, "0095_b.py", "0095", None)
    (tmp_path / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "ayuda.py").write_text("x = 1\n", encoding="utf-8")
    assert cm.cabezas(cm.revisiones(tmp_path)) == ["0095"]
