"""Nada del repo apunta al servidor viejo (Ivan, 28/12/2026): producción es core-tienda-api, el pago de Render. El monitor
miraba el gratis de antes, así que una caída del pago no avisaba."""
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
PRODUCCION = "https://core-tienda-api.onrender.com"
# Partido en dos para que esta prueba no se encuentre a sí misma.
VIEJO = "marketingtienda" + ".onrender.com"


def test_nada_apunta_al_servidor_viejo():
    if not (RAIZ / ".git").exists():
        pytest.skip("sin el repo completo")
    r = subprocess.run(["git", "grep", "-l", "-i", "-F", VIEJO], cwd=RAIZ, capture_output=True, text=True)
    # git grep: 1 es «no encontré nada»; más de 1, que no pudo buscar.
    assert r.returncode in (0, 1), r.stderr
    assert r.stdout.split("\n")[:-1] == []


@pytest.mark.parametrize("workflow, direccion", [
    ("monitor.yml", f"{PRODUCCION}/health"),
    ("pedidos-de-la-plataforma.yml", f"{PRODUCCION}/api/v1/soporte/cadenas"),
    # A la vista y no en un secreto: así se ve a qué servidor le habla.
    ("publicar-decisiones.yml", f"VIP_API: {PRODUCCION}/api/v1"),
])
def test_los_workflows_miran_produccion(workflow, direccion):
    assert direccion in (RAIZ / ".github" / "workflows" / workflow).read_text(encoding="utf-8")
