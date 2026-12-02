"""El servidor del entorno de pruebas fijo (scripts/servidor_de_pruebas.py).

Ivan (01/12/2026): los cambios pasan primero por un entorno de pruebas, con la
IA simulada. Lo que cuidan estas pruebas: que ese arranque no corra sin
ENTORNO_DE_PRUEBAS=true, y que producción siga arrancando como siempre (el CMD
del Dockerfile), sin la IA simulada.
"""
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND / "scripts"))

import servidor_de_pruebas as sp  # noqa: E402


def test_sin_el_entorno_de_pruebas_no_arranca():
    motivo = sp.puede_arrancar(False)
    assert motivo and "ENTORNO_DE_PRUEBAS=true" in motivo


def test_en_el_entorno_de_pruebas_arranca():
    assert sp.puede_arrancar(True) is None


def test_produccion_sigue_arrancando_con_uvicorn_y_sin_la_ia_simulada():
    dockerfile = (BACKEND / "Dockerfile").read_text(encoding="utf-8")
    assert 'CMD ["uvicorn", "app.main:app"' in dockerfile
    assert "servidor_de_pruebas" not in dockerfile and "ia_simulada" not in dockerfile


def test_la_imagen_lleva_la_ia_simulada_y_ninguna_otra_prueba():
    reglas = [l.strip() for l in (BACKEND / ".dockerignore").read_text(encoding="utf-8").splitlines()]
    assert "tests/*" in reglas and "!tests/ia_simulada.py" in reglas
    assert "tests/" not in reglas
