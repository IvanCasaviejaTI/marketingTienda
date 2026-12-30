"""Quién escribe de verdad y a qué PR se refiere (revisión del PR #117, 02/12/2026).

- Un remitente disfrazado («"<ivan@…>" <otro@…>»: el nombre visible trae la
  dirección de Ivan, pero el mail es de otro dominio con su propio DMARC) no
  puede pasar por Ivan: antes `_direccion` tomaba el primer <…> del From.
- Un mail «en nombre de» otro (Sender distinto del From) no es de confianza: lo
  mira la plataforma al leer la casilla de Gmail (test_correo_gmail_parseo.py).
- Si en el hilo se nombra más de un PR, `pr_citado` queda vacío: una palabra
  clave de Ivan no se aplica a un PR adivinado.
Sin red: se reemplaza la plataforma (correo_gmail_falso.py).
"""
import pytest

from correo_gmail_falso import armar


@pytest.fixture
def todo(monkeypatch):
    return armar(monkeypatch)


@pytest.fixture
def correo(todo):
    return todo[0]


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


def _recibido(todo, de, texto="A PRODUCCIÓN", asunto="Re: Informe", de_confianza=True):
    correo, plataforma = todo
    # La plataforma dice si es de confianza (el sello de Google, el Sender); correo.py, además, mira el From.
    plataforma.agregar("gm-1", de, asunto, texto, message_id="<m1@x>", de_confianza=de_confianza)
    return correo.detalle("gm-1")


def test_un_remitente_disfrazado_no_pasa_por_ivan(todo):
    # Aunque la plataforma lo diera por bueno, el From disfrazado no tiene una dirección de verdad.
    m = _recibido(todo, '"<ivan@ejemplo.test>" <x@atacante.test>')
    assert m["de"] == ""
    assert m["de_confianza"] is False


def test_ivan_de_verdad_es_de_confianza(todo):
    m = _recibido(todo, "Ivan Casavieja <ivan@ejemplo.test>")
    assert m["de"] == "ivan@ejemplo.test"
    assert m["de_confianza"] is True


def test_si_la_plataforma_no_confia_no_es_de_confianza(todo):
    # Por ejemplo, mandado «en nombre de» otro (un Sender distinto): la plataforma no lo abre.
    m = _recibido(todo, "ivan@ejemplo.test", de_confianza=False)
    assert m["de_confianza"] is False and m["retenido"] == "de afuera"


def test_un_solo_pr_en_el_hilo(todo):
    texto = ("A PRODUCCIÓN\n\nEl mar, 2 dic 2026 a las 5:00, Clara · Escuadrón Lechuza <a@ejemplo.test> escribió:\n"
             "> **¿Qué hacemos?** … [Ver el detalle (PR #104)](https://github.com/IvanCasaviejaTI/marketingTienda/pull/104)")
    m = _recibido(todo, "ivan@ejemplo.test", texto=texto)
    assert m["pr_citado"] == 104
    assert m["prs_citados"] == [104]


def test_si_alguien_nombra_otro_pr_no_se_adivina(todo):
    texto = ("A PRODUCCIÓN\n\nEl mar, Fernanda <f@ejemplo.test> escribió:\n> ¿Esto no choca con el PR #103?\n"
             ">> [Ver el detalle (PR #104)](https://github.com/IvanCasaviejaTI/marketingTienda/pull/104)")
    m = _recibido(todo, "ivan@ejemplo.test", texto=texto)
    assert m["pr_citado"] is None
    assert m["prs_citados"] == [103, 104]


def test_permitidos_vacio_no_manda_nada(correo):
    assert correo._permitidos(None) is None
    assert correo._permitidos("a@ejemplo.test, b@ejemplo.test") == ["a@ejemplo.test", "b@ejemplo.test"]
    with pytest.raises(SystemExit):
        correo._permitidos("")
    with pytest.raises(SystemExit):
        correo._permitidos(" , ")
