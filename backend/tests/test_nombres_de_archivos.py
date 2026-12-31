"""Los nombres de lo que sube la agencia y el SKU obligatorio (02/12/2026).

Pedido de Ivan: «los nombres de los archivos deben ser descriptivos realmente
de lo que son esos banners: automáticamente tenés que crearle las medidas,
asignarlo al tamaño que dé y ponerle el nombre del tipo de banner. Además, si
son una tarea de destacados, OBLIGADAMENTE DEBEN PONER EL SKU del producto».

Los casos de los nombres viven en frontend/lib/calendario/nombres-casos.json y
los lee también lib/calendario/nombres.test.ts: la pantalla y el servidor
tienen que dar lo mismo (como test_reglas_tamano_paridad.py, que lee el espejo
del front). Además: el reparto de las piezas (app/services/piezas.py, el
espejo de piezas.ts), la base de los nombres, la regla del SKU y la lista de
archivos que manda la pantalla. Todo puro: sin base ni red.
"""
from __future__ import annotations

import json
import pathlib
from datetime import date

import pytest

from app.services import entregas as reglas
from app.services import nombres_de_archivos as n
from app.services import piezas as p
from app.services import tipos_de_tarea as tipos

_CASOS = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "lib" / "calendario" / "nombres-casos.json"


def _casos() -> dict:
    assert _CASOS.exists(), f"se movieron los casos compartidos con la pantalla: {_CASOS}"
    return json.loads(_CASOS.read_text(encoding="utf-8"))


CASOS = _casos()


# ---------------------------------------------------------------------------
# Los casos compartidos con la pantalla
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("caso", CASOS["caracteres"], ids=lambda c: repr(c["texto"])[:40])
def test_sin_caracteres_raros(caso):
    assert n.sin_caracteres_raros(caso["texto"], caso["largo"]) == caso["esperado"]


@pytest.mark.parametrize("caso", CASOS["sku"], ids=lambda c: repr(c["texto"]))
def test_el_sku(caso):
    if "error" in caso:
        with pytest.raises(ValueError) as exc:
            n.sku_valido(caso["texto"])
        assert str(exc.value) == caso["error"]
    else:
        assert n.sku_valido(caso["texto"]) == caso["sku"]


@pytest.mark.parametrize("caso", CASOS["extensiones"], ids=lambda c: c["nombre"])
def test_la_extension_y_la_clase(caso):
    assert n.extension_de(caso["nombre"]) == caso["ext"]
    assert n.clase_para_nombre(caso["nombre"]) == caso["clase"]


@pytest.mark.parametrize("caso", CASOS["repetidos"], ids=lambda c: "|".join(c["nombres"]))
def test_sin_repetir(caso):
    assert n.sin_repetir(caso["nombres"], caso["ocupados"]) == caso["esperado"]


@pytest.mark.parametrize("caso", CASOS["zips"], ids=lambda c: c["esperado"][:40])
def test_el_nombre_del_zip(caso):
    nombre = n.nombre_del_zip(caso["base"], date.fromisoformat(caso["fecha"]))
    assert nombre == caso["esperado"]
    assert len(nombre) <= n.LARGO_ZIP


def _archivos(caso) -> list[dict]:
    return [{**a, "medidas": tuple(a["medidas"]) if a.get("medidas") else None} for a in caso["archivos"]]


@pytest.mark.parametrize("caso", CASOS["envios"], ids=lambda c: c["caso"])
def test_los_nombres_de_un_envio(caso):
    piezas = CASOS["piezas"][caso["piezas"]]
    salida = n.nombres_del_envio(
        _archivos(caso), piezas, caso["base"], caso["pideSku"], ocupados=caso.get("ocupados", ()),
        cubiertas=caso.get("cubiertas", ()),
    )
    obtenido = [
        {"nombre": s["nombre"], "pieza": s["pieza"], "coincide": s["coincide"], "sku": s["sku"],
         "faltaSku": s["falta_sku"], "skuMalo": s["sku_malo"]}
        for s in salida
    ]
    assert obtenido == caso["esperado"]


# ---------------------------------------------------------------------------
# Lo que no está en los casos compartidos
# ---------------------------------------------------------------------------

def test_un_pdf_o_un_video_sin_sku_no_se_tocan_y_con_sku_no_lo_repiten():
    assert n.nombre_conservado("Folleto/tapa FINAL.PDF", None) == "Folleto/tapa FINAL.PDF"
    assert n.nombre_conservado("Folleto/tapa FINAL.PDF", "580735") == "Folleto/tapa FINAL SKU 580735.pdf"
    assert n.nombre_conservado("tapa SKU 580735.pdf", "580735") == "tapa SKU 580735.pdf"
    # Con otro SKU sí se suma (es otro producto).
    assert n.nombre_conservado("tapa SKU 580735.pdf", "504891") == "tapa SKU 580735 SKU 504891.pdf"
    assert n.nombre_conservado("spot.mov", "17780") == "spot SKU 17780.mov"


def test_los_nombres_quedan_en_ascii_y_sin_lo_que_rompe_windows():
    for texto in ("Búsqueda/Categoría", 'a:b*c?d<e>f|g"h\\i', "Ñandú 🎄 ½"):
        limpio = n.sin_caracteres_raros(texto)
        assert limpio.isascii() and not any(c in limpio for c in '\\/:*?"<>|')


def test_el_nombre_de_un_archivo():
    assert n.nombre_de_archivo("Header (web)", "png", (1920, 416)) == "Header (web) 1920x416.png"
    assert n.nombre_de_archivo("Destacados", "png", (600, 600), "580735") == "Destacados 600x600 SKU 580735.png"
    assert n.nombre_de_archivo("Búsqueda/Categoría", "jpg", (1390, 207)) == "Busqueda-Categoria 1390x207.jpg"
    assert n.nombre_de_archivo("folleto", "pdf", None, "580735") == "folleto SKU 580735.pdf"


def test_la_base_generica_de_los_nombres():
    # Con tipo y una sola opción sin medida: el tipo y la opción.
    assert tipos.base_generica("material", ["Stopper"], "Ciber - Cartelería: Stopper", "Ciber") == "Cartelería Stopper"
    assert tipos.base_generica("cenefas", ["A4"], None, None) == "Cenefas A4"
    assert tipos.base_generica("pantallas", ["Vertical"], None, None) == "Pantallas Vertical"
    assert tipos.base_generica("banners", ["Banner home"], None, None) == "Banners Banner home"
    # Con tipo: el nombre del tipo (una opción con medida, varias o ninguna).
    assert tipos.base_generica("banners", ["Header"], None, None) == "Banners"
    assert tipos.base_generica("banners", ["Header", "Checkout"], None, None) == "Banners"
    assert tipos.base_generica("destacados", [], None, None) == "Destacados"
    assert tipos.base_generica("emm", ["Una sola imagen", "En bloques"], None, None) == "Email marketing (EMM)"
    assert tipos.base_generica("redes", ["4:5"], None, None) == "Redes sociales"
    assert tipos.base_generica("whatsapp", [], None, None) == "Envío WhatsApp"
    # Sin tipo («Otra cosa»): el título sin la acción adelante, hasta 60.
    assert tipos.base_generica(None, [], "Ciberlunes - Video para pantallas", "Ciberlunes") == "Video para pantallas"
    assert tipos.base_generica(None, [], "Video para pantallas", "Ciberlunes") == "Video para pantallas"
    assert tipos.base_generica(None, [], "x" * 80, None) == "x" * 60
    assert tipos.base_generica(None, [], "Ciberlunes - ", "Ciberlunes") == "Pieza"
    assert tipos.base_generica(None, [], None, None) == "Pieza"
    # Un tipo que ya no está en el catálogo: como sin tipo.
    assert tipos.base_generica("viejo", ["x"], "Algo viejo", None) == "Algo viejo"
    # «Otro» (lo que guarda «Otra cosa» sin acción) cuenta como sin tipo: el
    # nombre de la tarjeta, no «Otro» (H-182). En una acción, «Navidad - Otro»
    # sigue dando «Otro».
    assert tipos.base_generica("otro", [], "Placa redes Año Nuevo", None) == "Placa redes Año Nuevo"
    assert tipos.base_generica("otro", [], "Navidad - Otro", "Navidad") == "Otro"
    assert tipos.base_generica("otro", [], None, None) == "Pieza"
    # El ZIP: con un tipo del catálogo, la acción y el tipo; con «Otro», el título.
    assert tipos.base_del_zip("banners", "Navidad - Banners: Header", "Navidad") == "Navidad - Banners"
    assert tipos.base_del_zip("otro", "Placa redes Año Nuevo", None) == "Placa redes Año Nuevo"
    assert tipos.base_del_zip(None, "Video para pantallas", "Ciberlunes") == "Video para pantallas"


def test_el_script_reconoce_las_tarjetas_de_destacados_de_antes():
    """scripts/marcar_destacados.py: las que se pidieron antes como Banners,
    Otro u «Otra cosa» con una palabra que empieza con «destacad»."""
    import sys

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
    import marcar_destacados as md

    assert md.es_de_destacados("Navidad - Banners: Destacados home", [])
    assert md.es_de_destacados("Ciber - Banners", ["Destacado 1"])
    assert md.es_de_destacados("PRODUCTOS DESTACADOS", None)
    assert md.es_de_destacados("Ciber - Otro", '["Destacadas"]')
    assert md.es_de_destacados("Ciber - Banners", ["Header", "destácados (a mano)"])
    assert not md.es_de_destacados("Ciber - Banners", ["Header"])
    assert not md.es_de_destacados("Lo predestacado", [])  # adentro de otra palabra, no


def test_destacados_esta_en_el_catalogo_y_pide_el_sku():
    d = tipos.tipo_de("destacados")
    assert d["nombre"] == "Destacados" and d["pieza"] == "banner" and d["otras"] is True
    assert tipos.pide_sku("destacados") is True
    assert not any(tipos.pide_sku(t["clave"]) for t in tipos.TIPOS_DE_TAREA if t["clave"] != "destacados")
    assert tipos.pide_sku(None) is False and tipos.pide_sku("no-existe") is False
    pantalla = {t["clave"]: t for t in tipos.para_la_pantalla()}
    assert pantalla["destacados"]["sku"] is True and pantalla["banners"]["sku"] is False
    # Entra en calendario_tareas.tipo (String(20)) y nace con un tipo de pieza de las entregas.
    assert len("destacados") <= 20 and d["pieza"] in reglas.TIPOS_DE_PIEZA
    # Sin medidas en el catálogo (hasta que Ivan las pase): no se controla si falta alguna.
    assert tipos.piezas_del_pedido("destacados", ["Home"]) == []
    assert tipos.nombre_de_tarjeta("Navidad", "destacados") == "Navidad - Destacados"


# ---------------------------------------------------------------------------
# Qué pieza es cada imagen (el espejo de piezas.ts)
# ---------------------------------------------------------------------------

def _px(nombre, ancho, alto):
    return {"nombre": nombre, "ancho": ancho, "alto": alto, "proporcion": False}


HEADER_WEB = _px("Header (web)", 1920, 416)
HEADER_MOBILE = _px("Header (mobile)", 640, 260)
CHECKOUT = _px("Checkout", 412, 157)
CARRITO = _px("Carrito", 368, 140)
RECETA = _px("Foto receta", 1200, 900)
PRODUCTO = _px("Foto producto", 1200, 900)
OCTUPLES = _px("Óctuples", 140, 140)
QUINTUPLES = _px("Quíntuples", 230, 230)


def _nombres(piezas):
    return [x["nombre"] for x in piezas]


def test_el_reparto_da_la_pieza_de_cada_imagen():
    pedido = [HEADER_WEB, HEADER_MOBILE, CHECKOUT]
    assert p.asignar_piezas(pedido, [(412, 157), (1920, 416), (640, 260)]) == [2, 0, 1]
    # La que mide exacto se queda con la pieza, aunque la otra esté más arriba.
    assert p.asignar_piezas([CARRITO, CHECKOUT], [(412, 157)]) == [1]
    assert p.asignar_piezas([CHECKOUT, CARRITO], [(412, 157)]) == [0]
    # Foto receta y Foto producto miden lo mismo: una para cada una.
    assert p.asignar_piezas([RECETA, PRODUCTO], [(1200, 900), (2400, 1800)]) == [0, 1]
    # @2x sí; achicada no; sin medir, nada.
    assert p.asignar_piezas([HEADER_WEB], [(3840, 832)]) == [0]
    assert p.asignar_piezas([HEADER_WEB], [(1600, 347)]) == [None]
    assert p.asignar_piezas([HEADER_WEB], [None, (1920, 416)]) == [None, 0]
    # La grande se deja para la que la chica no alcanza.
    assert p.asignar_piezas([OCTUPLES, QUINTUPLES], [(300, 300), (140, 140)]) == [1, 0]


def test_lo_elegido_manda_solo_si_la_imagen_cubre_esa_pieza():
    assert p.asignar_piezas([RECETA, PRODUCTO], [(1200, 900), (1200, 900)], {0: 1}) == [1, 0]
    assert p.asignar_piezas([RECETA, PRODUCTO], [(1200, 900), (1200, 900)], {1: 0}) == [1, 0]
    # Una que no cubre la elegida (640×260 no es 1200×900): se ignora y se reparte.
    assert p.asignar_piezas([HEADER_MOBILE, RECETA], [(640, 260)], {0: 1}) == [0]
    # Dos que eligen la misma: la primera; la otra, al reparto (que no tiene otra para darle).
    assert p.asignar_piezas([RECETA, PRODUCTO], [(1200, 900), (1200, 900)], {0: 0, 1: 0}) == [0, 1]
    assert p.asignar_piezas([RECETA], [(1200, 900), (1200, 900)], {1: 0}) == [None, 0]
    # Elecciones fuera de rango: nada.
    assert p.asignar_piezas([RECETA], [(1200, 900)], {5: 0, 0: 9}) == [0]


def test_las_candidatas_de_una_imagen():
    mobile = [HEADER_WEB, HEADER_MOBILE, _px("Slider fila (normal) (mobile)", 640, 260)]
    # Dos piezas miden 640×260: es ambigua y la persona elige.
    assert p.candidatas((640, 260), mobile) == [1, 2]
    # Una @2x de las dos también.
    assert p.candidatas((1280, 520), mobile) == [1, 2]
    # La que mide exacto una sola no es ambigua, aunque cubra otra (412×157: el Carrito también).
    assert p.candidatas((412, 157), [CARRITO, CHECKOUT]) == [1]
    assert p.candidatas((824, 314), [CARRITO, CHECKOUT]) == [0, 1]
    assert p.candidatas((728, 90), mobile) == [] and p.candidatas(None, mobile) == []


@pytest.mark.parametrize("pedido,imagenes,faltan", [
    ([HEADER_WEB, HEADER_MOBILE, CHECKOUT], [(1920, 416)], ["Header (mobile)", "Checkout"]),
    ([HEADER_WEB, HEADER_MOBILE, CHECKOUT], [], ["Header (web)", "Header (mobile)", "Checkout"]),
    ([CARRITO, CHECKOUT], [(412, 157)], ["Carrito"]),
    ([CARRITO, CHECKOUT], [(415, 158)], ["Checkout"]),
    ([CARRITO, CHECKOUT], [(824, 314), (368, 140)], []),
    ([CHECKOUT, CARRITO], [(412, 157), (1030, 400)], []),
    ([OCTUPLES, QUINTUPLES], [(230, 230)], ["Óctuples"]),
    ([OCTUPLES, QUINTUPLES], [(300, 300)], ["Quíntuples"]),
    ([RECETA, PRODUCTO], [(1200, 900)], ["Foto producto"]),
    ([_px("Dobles (mobile)", 315, 405), _px("Triples (mobile)", 206, 265), _px("Cuádruples (mobile)", 155, 200)],
     [(206, 265), (315, 405)], ["Cuádruples (mobile)"]),
])
def test_lo_que_falta_da_lo_mismo_que_en_la_pantalla(pedido, imagenes, faltan):
    """Los casos de piezas.test.ts: el mismo reparto en los dos lados."""
    assert _nombres(p.piezas_que_faltan(pedido, imagenes)) == faltan


# ---------------------------------------------------------------------------
# El SKU y la lista de archivos que manda la pantalla
# ---------------------------------------------------------------------------

class _Algo:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def test_requiere_sku_destacados_siempre_y_las_demas_si_se_marcaron():
    assert reglas.requiere_sku(_Algo(tipo="destacados"), _Algo(pide_sku=False)) is True
    assert reglas.requiere_sku(_Algo(tipo="banners"), _Algo(pide_sku=False)) is False
    assert reglas.requiere_sku(_Algo(tipo="banners"), _Algo(pide_sku=True)) is True
    assert reglas.requiere_sku(_Algo(tipo=None), _Algo(pide_sku=True)) is True
    assert reglas.requiere_sku(_Algo(tipo=None), None) is False


def test_el_mensaje_cuando_falta_el_sku():
    assert reglas.mensaje_de_sku([("a.png", "580735"), ("Banners/b.pdf", " 17780 ")]) is None
    assert reglas.mensaje_de_sku([("a.png", None)]) == (
        "Falta el SKU de «a.png»: en esta tarjeta cada archivo lleva el SKU del producto.")
    assert reglas.mensaje_de_sku([("a.png", ""), ("Banners/b.png", None)]) == (
        "Falta el SKU de «a.png» y «b.png»: en esta tarjeta cada archivo lleva el SKU del producto.")
    assert reglas.mensaje_de_sku([("A", None), ("B", None), ("C", None)]) == (
        "Falta el SKU de «A», «B» y «C»: en esta tarjeta cada archivo lleva el SKU del producto.")
    assert reglas.mensaje_de_sku([(x, None) for x in "ABCDE"]) == (
        "Falta el SKU de «A», «B» y 3 más: en esta tarjeta cada archivo lleva el SKU del producto.")
    # Uno mal escrito frena con su porqué.
    assert reglas.mensaje_de_sku([("a.png", None), ("b.png", "58O735")]) == (
        "«58O735» no es un SKU: son solo números (de 4 a 8)")


def _lista(*filas) -> str:
    return json.dumps(list(filas))


def test_la_lista_de_archivos_que_manda_la_pantalla():
    filas = reglas.archivos_validos(_lista(
        {"parte": 0, "nombre": "Artboard 1.png", "ancho": 1920, "alto": 416, "sku": "580735",
         "peso": 1_234_567, "tipo": "image/png"},
        {"parte": 1, "indice": 3, "sku": "580736", "pieza": "Header (mobile)"},
        {"indice": 5, "sku": "580737"},
    ), 2, [3, 5, 7])
    assert filas == [
        {"parte": 0, "indice": None, "nombre": "Artboard 1.png", "medidas": (1920, 416), "sku": "580735", "pieza": None,
         "peso": 1_234_567, "tipo": "image/png", "reemplaza": None},
        {"parte": 1, "indice": 3, "nombre": None, "medidas": None, "sku": "580736", "pieza": "Header (mobile)",
         "peso": None, "tipo": None, "reemplaza": None},
        {"parte": None, "indice": 5, "nombre": None, "medidas": None, "sku": "580737", "pieza": None,
         "peso": None, "tipo": None, "reemplaza": None},
    ]
    # No vino (una pantalla de antes): None.
    assert reglas.archivos_validos(None, 2) is None and reglas.archivos_validos("  ", 2) is None
    assert reglas.archivos_validos("[]", 0) == []


def test_el_peso_y_el_tipo_del_original_para_la_ficha():
    """31/12/2026, la ficha de cada archivo (Ivan: «si es JPG, PNG, SVG,
    cuánto mide, cuánto pesa»): el tipo que dice el navegador va en
    minúsculas; uno vacío o sin la forma de un tipo, en None (no frena el
    envío). Sin tipo legible, el de la extensión; uno desconocido, None."""
    filas = reglas.archivos_validos(_lista(
        {"parte": 0, "peso": 0, "tipo": " Image/SVG+XML "},
        {"parte": 1, "peso": 52_000, "tipo": ""},
        {"indice": 3, "tipo": "no es un tipo"},
    ), 2, [3])
    assert [(f["peso"], f["tipo"]) for f in filas] == [(0, "image/svg+xml"), (52_000, None), (None, None)]
    assert reglas.tipo_por_extension("Banners/folleto.PDF") == "application/pdf"
    assert reglas.tipo_por_extension("logo.svg") == "image/svg+xml"
    assert reglas.tipo_por_extension("spot.mov") == "video/quicktime"
    assert reglas.tipo_por_extension("foto.jpeg") == "image/jpeg"
    assert reglas.tipo_por_extension("fuente.otf") is None and reglas.tipo_por_extension(None) is None


def test_el_archivo_que_viene_a_reemplazar():
    """31/12/2026, imagen por imagen: la agencia puede decir qué archivo del
    envío anterior viene a reemplazar cada uno (`reemplaza`, su id). Un id con
    otra forma no sale."""
    filas = reglas.archivos_validos(_lista(
        {"parte": 0, "reemplaza": "ar-0123456789abcdef"},
        {"indice": 3},
    ), 1, [3])
    assert [f["reemplaza"] for f in filas] == ["ar-0123456789abcdef", None]
    for malo in ("", "ar 1", "a" * 65, 7, ["ar-1"]):
        with pytest.raises(ValueError):
            reglas.archivos_validos(_lista({"parte": 0, "reemplaza": malo}), 1)


def test_el_nombre_y_la_pieza_llegan_sin_caracteres_de_control():
    """Revisión del 02/12/2026: un NUL en el nombre de una suelta (un pedido
    armado a mano) reventaba al guardar (Postgres no acepta 0x00 en un text)
    y daba 500; un U+202E le daba vuelta el nombre a quien revisa. Se sacan:
    el envío sigue, con el nombre limpio."""
    filas = reglas.archivos_validos(_lista(
        {"parte": 0, "nombre": "a\u0000b\u202egpj.png", "pieza": "Header\u200b (web)\n"},
        {"parte": 1, "nombre": "\u0000\u0007", "pieza": "\ud800"},
        {"indice": 3, "nombre": "familia \U0001F468\u200d\U0001F469.jpg"},
    ), 2, [3])
    assert [(f["nombre"], f["pieza"]) for f in filas] == [
        ("abgpj.png", "Header (web)"),
        (None, None),  # no quedó nada: como si no hubiera venido
        ("familia \U0001F468\U0001F469.jpg", None),
    ]
    assert reglas.sin_caracteres_de_control("Header (web) 1920x416.png") == "Header (web) 1920x416.png"
    assert reglas.sin_caracteres_de_control("Búsqueda/Categoría ñ") == "Búsqueda/Categoría ñ"


@pytest.mark.parametrize("malo", [
    "no es json", "{}", '"x"', "[1]", "[[]]",
    _lista({"sku": "1"}),                                   # ni parte ni índice
    _lista({"parte": 2}),                                   # parte de afuera
    _lista({"parte": -1}),
    _lista({"parte": 0}, {"parte": 0}),                     # parte repetida
    _lista({"parte": True}),                                # un booleano no es un número
    _lista({"parte": "0"}),
    _lista({"indice": 4}),                                  # índice que no es imagen, PDF ni video
    _lista({"indice": 3}, {"indice": 3}),                   # índice repetido
    _lista({"parte": 0, "ancho": 0, "alto": 10}),           # medidas de afuera
    _lista({"parte": 0, "ancho": 100_001, "alto": 10}),
    _lista({"parte": 0, "ancho": 10}),                      # una sola de las dos
    _lista({"parte": 0, "ancho": 10.5, "alto": 10}),
    _lista({"parte": 0, "nombre": "x" * 256}),               # topes de los textos
    _lista({"parte": 0, "sku": "1" * 33}),
    _lista({"parte": 0, "sku": 580735}),
    _lista({"parte": 0, "pieza": "x" * 121}),
    _lista({"parte": 0, "tipo": "image/" + "x" * 95}),     # el tipo, hasta 100 letras
    _lista({"parte": 0, "tipo": 5}),
    _lista({"parte": 0, "peso": -1}),                       # el peso del original: un entero de 0 en adelante
    _lista({"parte": 0, "peso": 1.5}),
    _lista({"parte": 0, "peso": "1200"}),
    _lista({"parte": 0, "peso": True}),
    _lista({"parte": 0, "peso": reglas.MAX_PESO_ORIGINAL + 1}),
    _lista(*({"indice": 3} for _ in range(101))),          # demasiados renglones
])
def test_una_lista_de_archivos_con_otra_forma_no_va(malo):
    with pytest.raises(ValueError) as exc:
        reglas.archivos_validos(malo, 2, [3, 5])
    assert str(exc.value) == reglas.ARCHIVOS_MAL
