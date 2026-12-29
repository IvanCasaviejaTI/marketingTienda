"""La revisión avisa que los precios se redondean sin centavos (H-207, Martina 29/12/2026).

En el Excel de ejemplo la copa vale 74,50 y la cenefa dice «$ 75» (también «$74,50 la unidad» → «$75 la unidad»). El
redondeo es a propósito (Ivan, 02/12/2026: sin centavos; ver test_cenefas_sin_centavos.py), pero ningún aviso lo decía
y quien lo veía por primera vez creía que era un error. Ahora la revisión previa lo dice, con un ejemplo de la corrida.
"""
from app.services.cenefas.data_engine import generate_template_bytes, load_products_con_headers, process_row
from app.services.cenefas.formatters import primer_redondeo_en_texto
from app.services.cenefas.revision_previa import revisar

CABECERA = ["codigo", "descripcion", "mecanica", "precioRegular", "decimalPrecioRegular",
            "precioOferta", "decimalPrecioOferta"]
H = {v: i for i, v in enumerate(CABECERA)}


def _fila(*valores):
    return process_row(tuple(valores), H)


def test_la_fila_anota_el_primer_precio_que_se_redondea():
    r = _fila("599059", "COPA DE VIDRIO 500 ML", "$74,50 la unidad.", "149", "", "74", ",50")
    assert (r["precioOferta"], r["decimalPrecioOferta"]) == ("75", "")
    assert r["precioRedondeado"] == "74,50 → 75"


def test_tambien_un_precio_adentro_de_un_texto():
    r = _fila("1", "Galletas", "Comprando 3, $19,67 la unidad.", "178", "", "59", "")
    assert r["mecanica"] == "Comprando 3, $20 la unidad."
    assert r["precioRedondeado"] == "19,67 → 20"


def test_sin_centavos_no_hay_nada_que_avisar():
    assert "precioRedondeado" not in _fila("1", "Alfombras", "Precio Final", "960", "", "899", "")
    assert "precioRedondeado" not in _fila("1", "Alfombras", "", "960", ",00", "899", "")
    # una mecánica en el cuadro del precio no es un precio
    assert "precioRedondeado" not in _fila("1", "Cerveza", "", "113", "", "6x4", "")


def test_el_ejemplo_dentro_de_un_texto():
    assert primer_redondeo_en_texto("Comprando 2, $69,50 la unidad.") == "69,50 → 70"
    assert primer_redondeo_en_texto("U$S 269,9 la unidad.") == "269,90 → 270"
    assert primer_redondeo_en_texto("Agua SALUS. 2,25 L") is None
    assert primer_redondeo_en_texto("$899,00") is None


def test_la_revision_lo_dice_con_un_ejemplo_y_sin_alarmar():
    productos = [
        _fila("1", "Copa", "", "149", "", "74", ",50"),
        _fila("2", "Alfombras", "", "960", "", "899", ""),
    ]
    aviso = next(h for h in revisar(CABECERA, productos) if h["tipo"] == "precios_sin_centavos")
    assert aviso["nivel"] == "info"
    assert aviso["titulo"] == "Los precios se redondean sin centavos"
    assert aviso["detalle"] == "1 de 2 filas traen centavos, por ejemplo 74,50 → 75."
    assert "No hace falta cambiar nada" in aviso["sugerencia"]


def test_sin_centavos_la_revision_no_dice_nada():
    productos = [_fila("2", "Alfombras", "", "960", "", "899", "")]
    assert not [h for h in revisar(CABECERA, productos) if h["tipo"] == "precios_sin_centavos"]


def test_el_excel_de_ejemplo_trae_el_aviso():
    """El caso de Martina: bajar el Excel de ejemplo y generar."""
    productos, headers = load_products_con_headers(generate_template_bytes())
    aviso = next(h for h in revisar(headers, productos) if h["tipo"] == "precios_sin_centavos")
    assert "74,50 → 75" in aviso["detalle"]


def test_el_boton_no_promete_descargar_y_generar_queda_a_la_vista():
    """Lo otro que vio Martina: «Generar y descargar PPTX» no descargaba (abre la revisión) y «Generar la cenefa»
    quedaba fuera de la vista, debajo de la hoja."""
    import json
    import pathlib

    front = pathlib.Path(__file__).resolve().parents[2] / "frontend"
    for idioma, palabra in (("es", "descargar"), ("en", "download"), ("pt", "baixar")):
        textos = json.loads((front / "lib" / "locales" / f"{idioma}.json").read_text(encoding="utf-8"))
        assert palabra not in textos["cenefas"]["generate"].lower(), idioma
    revision = (front / "components" / "cenefas" / "LotePreviewStep.tsx").read_text(encoding="utf-8")
    assert "sticky bottom-0" in revision
