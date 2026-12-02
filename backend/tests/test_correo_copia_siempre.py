"""El correo del Escuadrón copia siempre a Ivan y lleva el pie con las palabras clave.

Ivan (01/12/2026): «el escuadrón lechuza debería de copiarme a mí
automáticamente con las cosas» y que todos los mails le recuerden las dos
palabras clave (A PRUEBAS / A PRODUCCIÓN). Lo hace el propio script
(.claude/skills/correo-del-equipo/scripts/correo.py), no la memoria de cada
agente. Sin red: se reemplaza el pedido a Resend.
"""
import importlib
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts"))


def _correo(monkeypatch, copia="ivan@ejemplo.test"):
    monkeypatch.setenv("CORREO_RESPONDER_A", "respuestas@ejemplo.test")
    if copia is None:
        monkeypatch.delenv("CORREO_COPIA_SIEMPRE", raising=False)
    else:
        monkeypatch.setenv("CORREO_COPIA_SIEMPRE", copia)
    import correo
    correo = importlib.reload(correo)
    enviados = []
    monkeypatch.setattr(correo, "pedir", lambda metodo, ruta, cuerpo=None: enviados.append(cuerpo) or {"id": "x"})
    return correo, enviados


def test_ivan_va_en_copia_aunque_nadie_lo_ponga(monkeypatch):
    correo, enviados = _correo(monkeypatch)
    correo.enviar(["santiago@ejemplo.test"], [], "Precios", "Hola", nombre="Valentina")
    assert enviados[0]["to"] == ["santiago@ejemplo.test"]
    assert enviados[0]["cc"] == ["ivan@ejemplo.test"]


def test_no_lo_repite_si_ya_va(monkeypatch):
    correo, enviados = _correo(monkeypatch)
    correo.enviar(["IVAN@ejemplo.test"], ["otra@ejemplo.test"], "a", "b")
    assert enviados[0]["cc"] == ["otra@ejemplo.test"]
    correo.enviar(["x@ejemplo.test"], ["ivan@ejemplo.test"], "a", "b")
    assert enviados[1]["cc"] == ["ivan@ejemplo.test"]


def test_sin_la_direccion_de_ivan_no_manda_nada(monkeypatch):
    correo, enviados = _correo(monkeypatch, copia=None)
    with pytest.raises(SystemExit) as e:
        correo.enviar(["santiago@ejemplo.test"], [], "a", "b")
    assert "CORREO_COPIA_SIEMPRE" in str(e.value)
    assert enviados == []


def test_todo_mail_lleva_el_pie_con_las_palabras_clave_una_sola_vez(monkeypatch):
    correo, enviados = _correo(monkeypatch)
    correo.enviar(["a@ejemplo.test"], [], "a", "Cuerpo del mail")
    texto = enviados[0]["text"]
    assert texto.startswith("Cuerpo del mail")
    assert "copia siempre a Ivan" in texto
    assert "**A PRUEBAS**" in texto and "**A PRODUCCIÓN**" in texto and "**NO**" in texto
    assert "A PRUEBAS" in enviados[0]["html"]
    # Si el cuerpo ya lo traía (un reenvío), no se duplica.
    correo.enviar(["a@ejemplo.test"], [], "a", texto)
    assert enviados[1]["text"].count("copia siempre a Ivan") == 1


def test_las_respuestas_tambien_copian_a_ivan(monkeypatch):
    correo, enviados = _correo(monkeypatch)
    monkeypatch.setattr(correo, "detalle", lambda _id: {
        "de": "fernanda@ejemplo.test", "para": ["respuestas@ejemplo.test"], "cc": [],
        "asunto": "Un pedido", "message_id": "<m1>", "references": ""})
    correo.responder("abc", "Lo anotamos.", nombre="Clara")
    assert enviados[0]["to"] == ["fernanda@ejemplo.test"]
    assert enviados[0]["cc"] == ["ivan@ejemplo.test"]
    assert "A PRODUCCIÓN" in enviados[0]["text"]
