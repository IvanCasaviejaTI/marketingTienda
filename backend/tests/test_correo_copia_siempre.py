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


def _correo(monkeypatch, copia="ivan@ejemplo.test", ve_privado=False):
    monkeypatch.setenv("CORREO_RESPONDER_A", "respuestas@ejemplo.test")
    monkeypatch.setenv("CORREO_DOMINIOS", "ejemplo.test")
    if ve_privado:
        monkeypatch.setenv("CORREO_VE_PRIVADO", "1")
    else:
        monkeypatch.delenv("CORREO_VE_PRIVADO", raising=False)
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


def test_la_copia_con_nombre_se_limpia_y_no_se_repite(monkeypatch):
    correo, enviados = _correo(monkeypatch, copia="Ivan <IVAN@ejemplo.test>")
    correo.enviar(["ivan@ejemplo.test"], [], "a", "b")
    assert "cc" not in enviados[0]
    correo.enviar(["otra@ejemplo.test"], [], "a", "b")
    assert enviados[1]["cc"] == ["ivan@ejemplo.test"]


@pytest.mark.parametrize("copia", [
    "Casavieja, Ivan <ivan@ejemplo.test>",  # la coma la parte en dos
    "ivan@otro-dominio.test",               # fuera de CORREO_DOMINIOS
    "ivan en ejemplo.test",                 # no es una dirección
])
def test_una_copia_que_no_sirve_no_manda_nada_y_dice_por_que(monkeypatch, copia):
    correo, enviados = _correo(monkeypatch, copia=copia)
    with pytest.raises(SystemExit) as e:
        correo.enviar(["santiago@ejemplo.test"], [], "a", "b")
    assert "CORREO_COPIA_SIEMPRE" in str(e.value)
    assert enviados == []


def test_con_permitidos_la_copia_no_sale_a_quien_no_tiene_acceso(monkeypatch):
    # Clientes VIP: si la copia de siempre no está entre los permitidos, no sale nada. Es la rutina de Valentina:
    # fuera de ella un mail de VIP no se contesta, con --permitidos o sin él (revisión del 21/12/2026).
    correo, enviados = _correo(monkeypatch, ve_privado=True)
    monkeypatch.setattr(correo, "detalle", lambda _id: {
        "de": "emilia@ejemplo.test", "para": ["respuestas@ejemplo.test"], "cc": [],
        "asunto": "VIP", "message_id": "<m1>", "references": ""})
    with pytest.raises(SystemExit):
        correo.responder("abc", "Datos VIP", nombre="Valentina", permitidos=["emilia@ejemplo.test"])
    assert enviados == []
    correo.responder("abc", "Datos VIP", nombre="Valentina",
                     permitidos=["emilia@ejemplo.test", "ivan@ejemplo.test"])
    assert enviados[0]["to"] == ["emilia@ejemplo.test"]
    assert enviados[0]["cc"] == ["ivan@ejemplo.test"]


def test_enviar_con_permitidos_frena_a_cualquiera_de_afuera(monkeypatch):
    correo, enviados = _correo(monkeypatch)
    with pytest.raises(SystemExit):
        correo.enviar(["emilia@ejemplo.test"], ["otro@ejemplo.test"], "VIP", "b",
                      permitidos=["emilia@ejemplo.test", "ivan@ejemplo.test"])
    with pytest.raises(SystemExit):
        correo.enviar(["emilia@ejemplo.test"], [], "VIP", "b", permitidos=["emilia@ejemplo.test"])
    assert enviados == []
    correo.enviar(["emilia@ejemplo.test", "ivan@ejemplo.test"], [], "VIP", "b",
                  permitidos=["emilia@ejemplo.test", "ivan@ejemplo.test"])
    assert len(enviados) == 1
