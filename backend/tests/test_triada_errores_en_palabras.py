"""La Triada: el error se dice en palabras de la persona, no con el nombre de una clave (H-102).

Sofía vio «Error al generar análisis — OPENAI_API_KEY no configurado» en el entorno de pruebas (ahí no hay claves:
lo malo era el texto). Lo técnico queda en el registro del servidor.
"""
import pytest

from app.api.routes.analytics import motivo_para_la_persona


@pytest.mark.parametrize("error, quien", [
    ("OPENAI_API_KEY no configurado", "ChatGPT"),
    ("Round 1 · ChatGPT: OPENAI_API_KEY no configurado", "ChatGPT"),
    ("Paquete 'openai' no instalado", "ChatGPT"),
    ("ANTHROPIC_API_KEY no configurado", "Claude"),
    ("GROQ_API_KEY no configurado", "Llama"),
    ("Paquete 'groq' no instalado", "Llama"),
])
def test_si_falta_una_de_las_tres_dice_cual(error, quien):
    texto = motivo_para_la_persona(RuntimeError(error))
    assert texto == f"{quien} no está disponible acá (falta su conexión), así que la Triada no puede responder ahora."
    assert "API_KEY" not in texto


def test_cualquier_otro_error_no_muestra_lo_tecnico():
    texto = motivo_para_la_persona(RuntimeError("Error en Round 2: Connection reset by peer"))
    assert texto == "La Triada no pudo responder esta vez. Probá de nuevo en un rato."
