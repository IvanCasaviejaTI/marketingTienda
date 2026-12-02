"""Cenefas sin centavos (Ivan, 02/12/2026).

Los precios oferta, regulares y los de las promos («Comprando 2, $69,50 la unidad»)
salían con coma. De ,00 a ,49 se redondea para abajo; de ,50 a ,99, para arriba.
Solo en las cenefas: la planilla de RRSS sigue con fmt_price, con centavos.
"""
from app.services.cenefas.convertidor_variables import resolver_mecanica
from app.services.cenefas.data_engine import process_row
from app.services.cenefas.formatters import (
    fmt_precio_redondo,
    fmt_price,
    redondear_entero_y_decimal,
    redondear_precios_en_texto,
)


def test_redondeo_a_entero_mitad_para_arriba():
    assert fmt_precio_redondo(39.5) == "40"
    assert fmt_precio_redondo(101.4) == "101"
    assert fmt_precio_redondo(16.33) == "16"
    assert fmt_precio_redondo(19.67) == "20"
    assert fmt_precio_redondo(49.49) == "49"
    assert fmt_precio_redondo(1233.5) == "1.234"
    assert fmt_precio_redondo(735.08) == "735"
    # la de RRSS no cambia
    assert fmt_price(39.5) == "39,50"


def test_entero_y_su_columna_de_decimales():
    assert redondear_entero_y_decimal("39", ",50") == ("40", "")
    assert redondear_entero_y_decimal("101", ",40") == ("101", "")
    assert redondear_entero_y_decimal("1.234", ",50") == ("1.235", "")
    assert redondear_entero_y_decimal("999", ",60") == ("1.000", "")
    assert redondear_entero_y_decimal("150", "") == ("150", "")
    # lo que no es un precio pasa tal cual
    assert redondear_entero_y_decimal("2x1", "") == ("2x1", "")


def test_precios_dentro_de_un_texto():
    assert redondear_precios_en_texto("Comprando 3, $16,33 la unidad.") == "Comprando 3, $16 la unidad."
    assert redondear_precios_en_texto("Comprando 2, $69,50 la unidad.") == "Comprando 2, $70 la unidad."
    assert redondear_precios_en_texto("U$S 269,90 la unidad.") == "U$S 270 la unidad."
    # un volumen no es un precio
    assert redondear_precios_en_texto("Agua SALUS. 2,25 L") == "Agua SALUS. 2,25 L"
    assert redondear_precios_en_texto("Precio Final") == "Precio Final"


def test_el_excel_que_se_sube_sale_sin_centavos():
    cabecera = ["codigo", "descripcion", "mecanica", "unidadMoneda",
                "precioRegular", "decimalPrecioRegular", "precioOferta", "decimalPrecioOferta"]
    h = {v: i for i, v in enumerate(cabecera)}
    fila = ("380952", "Galletas SPANTOO. 80 g", "Comprando 3, $19,67 la unidad.", "$", "178", ",20", "39", ",50")
    r = process_row(fila, h)
    assert (r["precioOferta"], r["decimalPrecioOferta"]) == ("40", "")
    assert (r["precioRegular"], r["decimalPrecioRegular"]) == ("178", "")
    assert r["mecanica"] == "Comprando 3, $20 la unidad."
    assert r["descripcion"] == "Galletas SPANTOO. 80 g"


def test_un_precio_con_coma_en_una_sola_columna_tambien():
    h = {"codigo": 0, "precioOferta": 1}
    r = process_row(("1", "1.234,50"), h)
    assert (r["precioOferta"], r["decimalPrecioOferta"]) == ("1.235", "")


def test_el_combo_calcula_la_unidad_sin_centavos():
    valores, _ = resolver_mecanica("Combo", "2x$99", precio=60.0)
    assert valores["mecanica"] == "Comprando 2, $50 la unidad."  # 99 ÷ 2 = 49,50
    valores, _ = resolver_mecanica("Combo", "3x49", precio=None)
    assert valores["mecanica"] == "Comprando 3, $16 la unidad."  # 49 ÷ 3 = 16,33
