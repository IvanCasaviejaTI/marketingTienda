"""Quién escribe de verdad y a qué PR se refiere (revisión del PR #117, 02/12/2026).

- Un remitente disfrazado («"<ivan@…>" <otro@…>»: el nombre visible trae la
  dirección de Ivan, pero el mail es de otro dominio con su propio DMARC) no
  puede pasar por Ivan: antes `_direccion` tomaba el primer <…> del From.
- Un mail «en nombre de» otro (Sender distinto del From) no es de confianza.
- Si en el hilo se nombra más de un PR, `pr_citado` queda vacío: una palabra
  clave de Ivan no se aplica a un PR adivinado.
Sin red: se reemplaza el pedido a Resend.
"""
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


@pytest.mark.parametrize("valor, esperado", [
    ("Ivan Casavieja <ivan@ejemplo.test>", "ivan@ejemplo.test"),
    ("IVAN@ejemplo.test", "ivan@ejemplo.test"),
    ('"Casavieja, Ivan" <ivan@ejemplo.test>', "ivan@ejemplo.test"),
    ("Casavieja, Ivan <ivan@ejemplo.test>", "ivan@ejemplo.test"),
    ("Clara · Escuadrón Lechuza <agentes@ejemplo.test>", "agentes@ejemplo.test"),
    ('"ivan@ejemplo.test" <ivan@ejemplo.test>', "ivan@ejemplo.test"),
    ('"otro@ejemplo.test" <ivan@ejemplo.test>', ""),
    ('"<ivan@ejemplo.test>" <x@atacante.test>', ""),
    ("ivan@ejemplo.test <x@atacante.test>", ""),
    ("<ivan@ejemplo.test> <x@atacante.test>", ""),
    ("", ""),
])
def test_direccion(correo, valor, esperado):
    assert correo._direccion(valor) == esperado


def _recibido(correo, monkeypatch, de, cabeceras=None, texto="A PRODUCCIÓN", asunto="Re: Informe"):
    monkeypatch.setattr(correo, "pedir", lambda metodo, ruta, cuerpo=None: {
        "id": "m1", "from": de, "to": ["respuestas@ejemplo.test"], "subject": asunto,
        "text": texto, "headers": cabeceras or {}, "authentication": {"dmarc": "pass"},
        "created_at": "2026-12-02T10:00:00Z", "message_id": "<m1@x>"})
    return correo.detalle("m1")


def test_un_remitente_disfrazado_no_pasa_por_ivan(correo, monkeypatch):
    m = _recibido(correo, monkeypatch, '"<ivan@ejemplo.test>" <x@atacante.test>')
    assert m["de"] == ""
    assert m["de_confianza"] is False


def test_ivan_de_verdad_es_de_confianza(correo, monkeypatch):
    m = _recibido(correo, monkeypatch, "Ivan Casavieja <ivan@ejemplo.test>")
    assert m["de"] == "ivan@ejemplo.test"
    assert m["de_confianza"] is True


def test_en_nombre_de_otro_no_es_de_confianza(correo, monkeypatch):
    m = _recibido(correo, monkeypatch, "ivan@ejemplo.test", {"sender": "otra@ejemplo.test"})
    assert m["de_confianza"] is False
    m = _recibido(correo, monkeypatch, "ivan@ejemplo.test", {"sender": "Ivan <ivan@ejemplo.test>"})
    assert m["de_confianza"] is True


def test_un_solo_pr_en_el_hilo(correo, monkeypatch):
    texto = ("A PRODUCCIÓN\n\nEl mar, 2 dic 2026 a las 5:00, Clara · Escuadrón Lechuza <a@ejemplo.test> escribió:\n"
             "> **¿Qué hacemos?** … [Ver el detalle (PR #104)](https://github.com/IvanCasaviejaTI/marketingTienda/pull/104)")
    m = _recibido(correo, monkeypatch, "ivan@ejemplo.test", texto=texto)
    assert m["pr_citado"] == 104
    assert m["prs_citados"] == [104]


def test_si_alguien_nombra_otro_pr_no_se_adivina(correo, monkeypatch):
    texto = ("A PRODUCCIÓN\n\nEl mar, Fernanda <f@ejemplo.test> escribió:\n> ¿Esto no choca con el PR #103?\n"
             ">> [Ver el detalle (PR #104)](https://github.com/IvanCasaviejaTI/marketingTienda/pull/104)")
    m = _recibido(correo, monkeypatch, "ivan@ejemplo.test", texto=texto)
    assert m["pr_citado"] is None
    assert m["prs_citados"] == [103, 104]


def test_permitidos_vacio_no_manda_nada(correo):
    assert correo._permitidos(None) is None
    assert correo._permitidos("a@ejemplo.test, b@ejemplo.test") == ["a@ejemplo.test", "b@ejemplo.test"]
    with pytest.raises(SystemExit):
        correo._permitidos("")
    with pytest.raises(SystemExit):
        correo._permitidos(" , ")
