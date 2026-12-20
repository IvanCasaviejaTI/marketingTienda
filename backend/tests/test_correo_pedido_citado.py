"""A qué plan responde un mail (20/12/2026): el mail del plan de un pedido de cambio empieza con «Plan del
pedido #N» y viene citado en la respuesta; con eso la rutina aprueba (o rehace) ese plan y no otro.
Sin red: se reemplaza el pedido a Resend."""
import importlib
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts"))


@pytest.fixture
def correo(monkeypatch):
    monkeypatch.setenv("CORREO_RESPONDER_A", "respuestas@ejemplo.test")
    monkeypatch.setenv("CORREO_DOMINIOS", "ejemplo.test")
    monkeypatch.setenv("CORREO_COPIA_SIEMPRE", "ivan@ejemplo.test")
    import correo as modulo
    return importlib.reload(modulo)


def test_el_plan_citado_dice_de_que_pedido_es(correo):
    citado = "Me parece bien.\n\nEl lun, Sofía escribió:\n> Plan del pedido #12 · Rearmar Clientes VIP\n> 1. …"
    assert correo._pedido_citado(citado, "Re: Rearmar Clientes VIP") == 12
    assert correo._pedido_citado("Dale, me gusta", "Re: algo") is None
    # El mismo pedido nombrado dos veces es uno; dos pedidos distintos, ninguno (no se adivina).
    assert correo._pedido_citado("> Plan del pedido #12\n>> Plan del pedido #12", "") == 12
    assert correo._pedido_citado("> Plan del pedido #12\n>> Plan del pedido #13", "") is None
    # «PR #12» no es un plan: no se confunde con el pedido.
    assert correo._pedido_citado("> PR #12", "") is None


def test_leer_trae_el_pedido_citado(correo, monkeypatch):
    def pedir(metodo, ruta, cuerpo=None):
        return {"id": "m1", "from": "Emi <emi@ejemplo.test>", "to": ["respuestas@ejemplo.test"],
                "subject": "Re: Rearmar Clientes VIP", "created_at": "2026-12-21T12:00:00Z",
                "text": "Me parece bien\n\n> Plan del pedido #7 · Rearmar", "headers": {},
                "authentication": {"dmarc": "pass"}}
    monkeypatch.setattr(correo, "pedir", pedir)
    d = correo.detalle("m1")
    assert d["pedido_citado"] == 7 and d["de_confianza"] is True
