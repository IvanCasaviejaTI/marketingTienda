"""Fija cómo el Convertidor resuelve las mecánicas de oferta.

Regla madre (decisión de Ivan, 2026-08-25/26, ver variables.py):
- tipoOferta (la cocarda) se llena SOLO con mecánicas de verdad: combo,
  M x N, 2da unidad. "Precio fijo"/"PVP"/"% descuento" no anuncian nada.
  (El passthrough directo de OFERTA se probó el 28/08 y se revirtió al día
  siguiente: imprimía "PVP" gigante en la cocarda.)
- precioOferta es SIEMPRE un precio; el literal que tapa al precio va en
  promoOferta.
- unidadMoneda ("$"/"U$S") se escribe SIEMPRE, desde la columna MONEDA.
"""
from app.services.cenefas.convertidor_variables import construir_variables, resolver_mecanica


def _fila(ofertaDet="", oferta="", precio=None, moneda="$", **extra):
    base = {"codigo": "1", "ofertaDet": ofertaDet, "oferta": oferta,
            "precio": precio, "moneda": moneda}
    base.update(extra)
    return base


# ---------------------------------------------------------------------------
# Precio fijo — el caso del 90% de los listados
# ---------------------------------------------------------------------------

def test_precio_fijo_no_llena_la_cocarda():
    out, w = construir_variables(_fila("Precio fijo", "PVP", 1290), "Aspiradora", {})
    assert out["tipoOferta"] == ""          # ni "PVP" ni el precio repetido
    assert out["promoOferta"] == ""
    assert out["mecanica"] == "Precio Final"
    assert out["precioOferta"] == "1.290"
    assert w == []


def test_unidad_moneda_siempre_presente():
    out, _ = construir_variables(_fila("Precio fijo", "PVP", 1290, moneda="$"), "X", {})
    assert out["unidadMoneda"] == "$"
    out, _ = construir_variables(_fila("Precio fijo", "60", 60, moneda="U$S"), "X", {})
    assert out["unidadMoneda"] == "U$S"
    out, _ = construir_variables(_fila("Precio fijo", "", 100, moneda="USD"), "X", {})
    assert out["unidadMoneda"] == "U$S"
    # sin columna MONEDA: pesos por defecto
    out, _ = construir_variables({"codigo": "1", "precio": 100}, "X", {})
    assert out["unidadMoneda"] == "$"


# ---------------------------------------------------------------------------
# Combo ("3x99"): total ÷ cantidad = unitario
# ---------------------------------------------------------------------------

def test_combo_precio_real_en_precio_oferta_y_total_en_promo():
    # Decision de Ivan (2026-09-04): promoOferta se creo para liberar a
    # precioOferta de tener que comunicar una promo -- en un combo ahora se
    # usa igual que en M x N. precioOferta SIEMPRE el precio real (columna
    # PRECIO), promoOferta el TOTAL del combo (299 en "2x$299"), ofertaUno
    # vacia salvo mapeo manual. El unitario (299/2) sigue solo en `mecanica`.
    m, w = resolver_mecanica("Combo", "2x$299", precio=175.0)
    assert m["precioOferta"] == 175.0       # el REAL de la columna PRECIO, no el total
    assert m["promoOferta"] == 299.0        # el TOTAL del combo
    assert m["tipoOferta"] == "2x"          # SOLO la cantidad: el cartel se lee "2x $299"
    assert m["ofertaUno"] == ""             # ya no se autocompleta (2026-09-04)
    assert m["mecanica"] == "Comprando 2, $150 la unidad."  # sin centavos desde el 02/12/2026 (Ivan): ,50 o más sube, ,49 o menos baja
    assert m["tipoOfertaComprando"] == "Comprando 2"
    assert m["unidad"] == "unidad"
    assert w == []


def test_combo_extrae_el_literal_de_una_frase():
    # Bug real: "Coca Cola Zero 2.25 L 2x$299" anclado con ^...$ no matcheaba
    # y la fila perdía TODO.
    m, _ = resolver_mecanica("Combo", "Coca Cola Zero 2.25 L 2x$299", precio=175.0)
    assert m["tipoOferta"] == "2x"          # la cantidad, extraida de la frase entera
    assert m["precioOferta"] == 175.0
    assert m["promoOferta"] == 299.0


def test_combo_sin_simbolo_tambien():
    m, _ = resolver_mecanica("Combo", "3x99", precio=None)
    assert m["precioOferta"] is None        # sin columna PRECIO, sin precio real que mostrar
    assert m["promoOferta"] == 99.0         # el total; el unitario ($33) va en mecanica
    assert m["ofertaUno"] == ""
    assert m["mecanica"] == "Comprando 3, $33 la unidad."


# ---------------------------------------------------------------------------
# M x N ("2x1"): el unitario viene de la columna PRECIO
# ---------------------------------------------------------------------------

def test_mxn_precio_de_la_columna_y_literal_en_promo():
    m, w = resolver_mecanica("MxN", "2x1", precio=49.5)
    assert m["precioOferta"] == 49.5        # precioOferta ES un precio, SIEMPRE
    assert m["promoOferta"] == "2x1"        # SOLO M x N llena promoOferta
    # La cocarda queda VACIA: el literal ya lo dice promoOferta, que va grande
    # encima del precio. Hasta el 16/09/2026 tipoOferta tambien traia "2x1" y
    # el cartel lo decia dos veces (decision de Ivan).
    assert m["tipoOferta"] == ""
    assert m["mecanica"] == "$50 la unidad."  # sin centavos desde el 02/12/2026 (Ivan): ,50 o más sube, ,49 o menos baja
    assert w == []


# ---------------------------------------------------------------------------
# 2da unidad al X%
# ---------------------------------------------------------------------------

def test_segunda_unidad():
    m, _ = resolver_mecanica("Unidad al", "Sprite 2.25L 2da unidad al 50%", precio=90.0)
    assert m["tipoOferta"] == "2da al 50%"
    assert m["precioOferta"] == 90.0
    assert m["promoOferta"] == ""


def test_ordinal_sin_sufijo_no_inventa_4da():
    # Bug real: "5 unidad al 30%" salía "5da", que no existe en castellano.
    m, _ = resolver_mecanica("Unidad al", "5 unidad al 30%", precio=90.0)
    assert m["tipoOferta"] == "5ta al 30%"


# ---------------------------------------------------------------------------
# Prioridades
# ---------------------------------------------------------------------------

def test_lo_mapeado_pisa_lo_calculado():
    out, _ = construir_variables(
        _fila("Precio fijo", "PVP", 100), "X", {"tipoOferta": "25% OFF"})
    assert out["tipoOferta"] == "25% OFF"


def test_ofertadet_desconocido_avisa():
    # Una mecánica nueva de gestión no puede descartarse en silencio.
    _, w = resolver_mecanica("Invento Nuevo 2027", "3x2", precio=100.0)
    assert "ofertadet_desconocido" in w


# ---------------------------------------------------------------------------
# Export SIN columna OFERTADET (los listados MRP) — inferencia por el literal
# ---------------------------------------------------------------------------
# parsed["ofertaDet"] = None significa "el export no trae la columna". Con la
# columna presente (str, aunque sea ""), OFERTADET decide y la inferencia no
# corre nunca: la regla del 2026-08-25 queda intacta — es lo que protege a
# redexpres y a todo listado tipo mundo hogar.

def test_sin_columna_ofertadet_el_combo_se_infiere_de_oferta():
    # El caso real del agua SALUS ($2 impreso, 2026-08-29): OFERTA="2x$258",
    # sin columna OFERTADET. Sin columna PRECIO en este caso puntual,
    # precioOferta queda vacio (2026-09-04: ya no cae al total del combo) y
    # el total se ve igual, vía promoOferta.
    out, w = construir_variables(
        {"codigo": "113618", "ofertaDet": None, "oferta": "2x$258",
         "precio": None, "moneda": "$"},
        "Agua mineral SALUS sin gas. 6.25 l", {})
    assert out["tipoOferta"] == "2x"
    assert out["precioOferta"] == ""
    assert out["promoOferta"] == "258"           # el TOTAL, nunca el "2"
    assert out["mecanica"] == "Comprando 2, $129 la unidad."
    assert w == []


def test_sin_columna_ofertadet_mxn_y_pvp():
    out, _ = construir_variables(
        {"codigo": "1", "ofertaDet": None, "oferta": "2x1", "precio": 49.5}, "X", {})
    assert out["promoOferta"] == "2x1" and out["precioOferta"] == "50"  # 49,50 sin centavos (02/12/2026)
    # "PVP" no matchea ninguna forma -> precio fijo, como siempre
    out, _ = construir_variables(
        {"codigo": "2", "ofertaDet": None, "oferta": "PVP", "precio": 1290}, "X", {})
    assert out["tipoOferta"] == "" and out["precioOferta"] == "1.290"


def test_con_columna_ofertadet_la_regla_de_ivan_sigue_mandando():
    # redexpres / mundo hogar: la columna EXISTE y dice "Precio fijo" -> el
    # literal de OFERTA jamas clasifica, aunque parezca un combo.
    out, _ = construir_variables(
        {"codigo": "3", "ofertaDet": "Precio fijo", "oferta": "2x$258", "precio": 1290}, "X", {})
    assert out["tipoOferta"] == "" and out["precioOferta"] == "1.290"
    assert out["mecanica"] == "Precio Final"


# ---------------------------------------------------------------------------
# precioBanco calculado (ConvertidorBancoPreset): multiplicador fijo sobre
# precioOferta, para descuentos bancarios que Tienda Inglesa define como
# porcentaje ("15% extra con Club Card Scotia") en vez de una columna que
# gestión traiga calculada por producto.
# ---------------------------------------------------------------------------

def test_banco_multiplicador_calcula_precio_y_decimal():
    out, _ = construir_variables(
        _fila("Precio fijo", "PVP", 1290), "Aspiradora", {},
        banco_multiplicador=0.85, banco_nombre="Scotia")
    assert out["precioBanco"] == "1.097"          # 1290 * 0.85 = 1096,5: sin centavos, para arriba
    assert out["decimalPrecioBanco"] == ""
    assert out["banco"] == "Scotia"


def test_banco_multiplicador_sin_precio_oferta_no_calcula_nada():
    # Fila sin match / sin precio -> no hay nada que multiplicar, precioBanco
    # queda vacío como hoy (no None, no 0 impreso en el cartel).
    out, _ = construir_variables(
        {"codigo": "1", "ofertaDet": None, "oferta": "", "precio": None}, "X", {},
        banco_multiplicador=0.85, banco_nombre="Scotia")
    assert out["precioBanco"] == ""
    assert out["decimalPrecioBanco"] == ""


def test_banco_mapeado_explicito_gana_sobre_el_multiplicador():
    # Si esta fila puntual SÍ trae una columna real de precioBanco (o un
    # valor fijo cargado a mano), esa gana -- "lo mapeado pisa lo calculado"
    # sigue valiendo igual acá.
    out, _ = construir_variables(
        _fila("Precio fijo", "PVP", 1290), "Aspiradora",
        {"precioBanco": "500", "banco": "Itaú"},
        banco_multiplicador=0.85, banco_nombre="Scotia")
    assert out["precioBanco"] == "500"
    assert out["banco"] == "Itaú"


def test_sin_banco_multiplicador_precio_banco_sigue_vacio():
    # Comportamiento de siempre cuando no se usa este feature: nada nuevo se
    # cuela si no se pasan los parámetros.
    out, _ = construir_variables(_fila("Precio fijo", "PVP", 1290), "Aspiradora", {})
    assert out["precioBanco"] == ""
    assert out["banco"] == ""
