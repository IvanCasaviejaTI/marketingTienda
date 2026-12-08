"""Campañas de la competencia: lo que se lee del texto (fechas, días, medio de pago, lo que dice la
imagen) y la fecha del OCR que no tiene sentido. Sin red (backend/scripts/campanas/campanas_del_dia.py)."""
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "campanas"))
import campanas_del_dia as cd  # noqa: E402

HOY = dt.date(2026, 12, 7)
D = dt.date


@pytest.mark.parametrize("texto, esperado", [
    ("Válido del 1 al 15 de diciembre de 2026", (D(2026, 12, 1), D(2026, 12, 15))),
    ("hasta el 31/12/2026", (None, D(2026, 12, 31))),
    ("desde el 10/12/2026", (D(2026, 12, 10), None)),
    ("Lunes de diciembre", (D(2026, 12, 1), D(2026, 12, 31))),
    # sin año y pasando de diciembre a enero: el segundo es del año que viene
    ("del 28/12 al 05/01", (D(2026, 12, 28), D(2027, 1, 5))),
    ("Oferta válida los días 7, 14, 21 y 28 de diciembre de 2026", (D(2026, 12, 7), D(2026, 12, 28))),
    ("Sin fechas en el texto", (None, None)),
])
def test_fechas_del_texto(texto, esperado):
    assert cd.rango_fechas(texto, HOY) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("Todos los lunes de diciembre", "Lunes"),
    ("válido martes y jueves", "Martes y jueves"),
    ("de lunes a viernes", "Lunes a viernes"),
    ("todos los días", "Todos los días"),
    ("sábados y domingos", "Sábados y domingos"),
    ("fin de semana", "Fin de semana"),
    ("20% en toda la tienda", ""),
])
def test_dias(texto, esperado):
    assert cd.dias_de(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("15% con tarjetas de crédito Santander y 20% con Hipermas", "Santander / HiperMás"),
    ("Exclusivo online con OCA. Tope de reintegro $ 1.500", "OCA · Online · Tope $1.500"),
    ("Pagando con BROU Recompensa, mínimo de compra $ 2.000", "BROU · Mínimo $2.000"),
    ("Itaú Volar 25%", "Itaú"),
    ("cupón NAVIDAD25 en la web", "Online · Cupón NAVIDAD25"),
    ("2x1 en helados", ""),
])
def test_medio_de_pago_y_condiciones(texto, esperado):
    assert cd.medio_de(texto) == esperado


@pytest.mark.parametrize("ocr, esperado", [
    ("HASTA | 40% | OFF", "Hasta 40% OFF"),
    ("3x2 en vinos", "3x2"),
    ("20 %dto", "20% OFF"),
])
def test_lo_que_dice_la_imagen(ocr, esperado):
    assert cd.oferta_en_imagen(ocr) == esperado


@pytest.mark.parametrize("desde, hasta, dudosa", [
    (D(2027, 1, 10), D(2027, 12, 7), True),     # FarmaShop «Mailing», 07/12/2026: arranca en el futuro y dura casi un año
    (D(2026, 12, 8), D(2026, 12, 14), True),    # arranca mañana: no es de un banner que ya está en la portada
    (D(2026, 1, 1), D(2026, 12, 31), True),     # dura un año entero
    (None, D(2027, 9, 1), True),                # sin comienzo: cuenta desde hoy, y son casi 9 meses
    (D(2026, 12, 1), D(2026, 12, 31), False),
    (None, D(2026, 12, 24), False),
    (D(2026, 12, 7), None, False),
    (D(2026, 7, 1), D(2026, 12, 31), False),    # justo 6 meses
])
def test_fecha_de_la_imagen_dudosa(desde, hasta, dudosa):
    assert cd.fecha_de_imagen_dudosa(desde, hasta, HOY) is dudosa


def _banner(ocr, **kw):
    return cd.item("FarmaShop", "banner", "Mailing", imagen="https://cdn.ejemplo.test/mailing.png",
                   link="https://tienda.ejemplo.test/mailing", posicion="Carrusel principal 3/5", orden=3,
                   fuente="https://tienda.ejemplo.test/", descriptor="Mailing", ocr=ocr, **kw)


def test_la_fecha_dudosa_del_ocr_no_se_usa_y_queda_anotada():
    fila = cd.armar_fila(_banner("MAILING | Válido del 10/01/2027 al 07/12/2027"), HOY)
    assert (fila["desde"], fila["hasta"], fila["vigencia"]) == (None, None, "")
    assert fila["nota"] == "Fecha de la imagen dudosa (el OCR leyó 10/01/2027 – 07/12/2027): no se usa"


def test_la_fecha_del_ocr_que_tiene_sentido_si_se_usa():
    fila = cd.armar_fila(_banner("PROMO | Válido del 05/12/2026 al 15/12/2026"), HOY)
    assert fila["vigencia"] == "05/12/2026 – 15/12/2026 (según la imagen)"
    assert (fila["desde"], fila["hasta"], fila["nota"]) == ("2026-12-05", "2026-12-15", "")


def test_sin_fecha_en_ningun_lado_dice_no_indicada():
    fila = cd.armar_fila(_banner("20% OFF"), HOY)
    assert (fila["vigencia"], fila["nota"]) == ("No indicada", "")
    assert "la imagen dice: 20% OFF" in fila["promo"]
