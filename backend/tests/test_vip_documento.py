"""La cédula de los clientes VIP (app/services/clientes_vip_documento.py): el dígito verificador uruguayo, las formas
ambiguas, el HMAC con la clave del servidor, la huella de la clave, que nunca aparece en un registro y que un error no
trae el valor. Cédulas INVENTADAS (los números de abajo no son de nadie: salen del cálculo del dígito). Sin base.
"""
from __future__ import annotations

import hashlib
import hmac
import logging

import pytest

from app.services import clientes_vip_documento as doc
from app.services import clientes_vip_otras_cargas as otras

CLAVE = "clave-inventada-de-prueba"


def test_el_digito_verificador_uruguayo():
    # Pesos 2, 9, 8, 7, 6, 3, 4: 1234567 → 2+18+24+28+30+18+28 = 148 → (10 − 8) % 10 = 2.
    assert doc.digito_verificador("1234567") == 2
    assert doc.digito_verificador("0000000") == 0
    # Con base de 6 dígitos se completa con un 0 adelante.
    assert doc.digito_verificador("123456") == doc.digito_verificador("0123456")
    for base in ("1000005", "4567890", "765432"):
        dv = doc.digito_verificador(base)
        s = sum(int(d) * p for d, p in zip(base.zfill(7), doc.PESOS))
        assert (s + dv) % 10 == 0


def test_las_formas_de_una_cedula():
    # 8 dígitos con el DV que cuadra: una forma. Escrita de cualquier modo, la misma.
    for texto in ("1.234.567-2", "12345672", " 1234567 2 ", 12345672, "012345672"):
        assert doc.formas(texto) == (["12345672"], None), texto
    # 8 dígitos y el DV no cuadra: tal cual, contado.
    assert doc.formas("12345679") == (["12345679"], "dv_no_cuadra")
    # 7 dígitos: la base, con su DV; si además pueden ser una base vieja de 6 y su DV, las dos formas.
    base6 = "765432"
    siete = base6 + str(doc.digito_verificador(base6))
    formas, nota = doc.formas(siete)
    assert nota == "ambigua" and formas == [siete + str(doc.digito_verificador(siete)), siete]
    assert doc.formas("1234560") == (["12345600"], None)          # 123456 + 0 no es su DV (es 1): una sola forma
    assert doc.formas("1234561")[1] == "ambigua"                     # 123456 + 1 sí: las dos
    # 6 dígitos o menos: la base con su DV.
    assert doc.formas("123456") == (["123456" + str(doc.digito_verificador("123456"))], None)
    # Extranjera: con letras, o de otro país.
    assert doc.formas("AB-123.456") == (["X:AB123456"], "extranjera")
    assert doc.formas("12345672", pais="Argentina") == (["X:12345672"], "extranjera")
    assert doc.formas("12345672", pais="UY")[1] is None
    # Más de 8 cifras no es una cédula uruguaya: extranjera (28/12/2026), igual al cargar que al buscar.
    assert doc.formas("123456789") == (["X:123456789"], "extranjera")
    assert doc.formas(123456789) == doc.formas("0123.456.789") == doc.formas("123456789", pais="EXT")
    for malo in ("", "   ", None, "000", "1" * 21, "x", True, 1.5):
        with pytest.raises(doc.DocumentoInvalido):
            doc.formas(malo)


def test_el_hash_es_hmac_con_la_clave_y_no_un_hash_comun():
    h = doc.hash_de("12345672", CLAVE)
    assert h == hmac.new(CLAVE.encode(), b"uy-ci:12345672", hashlib.sha256).hexdigest() and len(h) == 64
    assert h != hashlib.sha256(b"uy-ci:12345672").hexdigest()
    assert h != doc.hash_de("12345672", CLAVE + "x")              # otra clave, otro hash
    # Los dos lados escriben distinto y cruzan igual: nuestro archivo con la base, Salesforce con el DV.
    assert doc.hashes("1234567", CLAVE)[0][0] == doc.hashes("1.234.567-2", CLAVE)[0][0]
    assert "12345672" not in h and "1234567" not in h


def test_la_huella_de_la_clave_cambia_con_la_clave_y_no_la_muestra():
    a, b = doc.huella_de_la_clave(CLAVE), doc.huella_de_la_clave(CLAVE + "!")
    assert len(a) == 8 and a != b and CLAVE not in a


def test_un_error_no_trae_el_valor_y_nada_va_al_registro(caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(doc, "clave_del_servidor", lambda: CLAVE)
    cedula = "987654321098765432109876"                            # inventada y de más (más de 20 cifras)
    with pytest.raises(doc.DocumentoInvalido) as e:
        doc.formas(cedula)
    assert cedula not in str(e.value)
    # La carga de cédulas: una fila mal armada dice el número de fila, nunca el valor.
    t = otras.TIPOS_DE_ARCHIVO["documentos"]
    with pytest.raises(otras.FilaInvalida) as e:
        t.leer([9100001, cedula], 7, {}, {})
    assert "fila 7" in str(e.value) and cedula not in str(e.value)
    with pytest.raises(otras.FilaInvalida) as e:
        t.leer(["no-es-un-cliente-123", "12345672"], 8, {}, {})
    assert "12345672" not in str(e.value) and "no-es-un-cliente" not in str(e.value)
    contadores: dict = {}
    fila = t.leer([9100001, "1.234.567-2"], 9, contadores, {})
    assert fila[0] == 9100001 and fila[1] == [doc.hash_de("12345672", CLAVE)] and "1234567" not in repr(fila)
    assert not any(cedula in r.getMessage() or "1234567" in r.getMessage() for r in caplog.records)


def test_sin_la_clave_en_el_servidor_no_se_guarda_ninguna_cedula(monkeypatch):
    monkeypatch.setattr(doc, "clave_del_servidor", lambda: "")
    with pytest.raises(otras.Conflicto, match="VIP_CEDULA_SAL"):
        otras.TIPOS_DE_ARCHIVO["documentos"].leer([9100001, "12345672"], 1, {}, {})
