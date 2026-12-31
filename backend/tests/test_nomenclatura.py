"""La nomenclatura de lo que entrega la agencia (31/12/2026).

Pedido de Ivan: «tenemos que formar una nomenclatura de las piezas que se
entregan (…) así la plataforma puede ver todo el tiempo cuánto tiene que medir
realmente y si está midiendo lo que tiene que medir (…) El nombre de cada
banner tendría que ser slider / la acción / 2026 octubre, algo así».

Los casos de leer nombres, armarlos y controlar cada archivo viven en
frontend/lib/calendario/nomenclatura-casos.json y los lee también
lib/calendario/nomenclatura.test.ts: la pantalla y el servidor tienen que dar
lo mismo. Además: que la tabla salga del catálogo sin códigos repetidos, que el
recorte de los casos sea igual a la tabla de verdad, la guía y lo que frena un
envío. Todo puro: sin base ni red.
"""
from __future__ import annotations

import json
import pathlib
from collections import Counter
from datetime import date

import pytest

from app.services import nomenclatura as n
from app.services import tipos_de_tarea as tipos

_CASOS = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "lib" / "calendario" / "nomenclatura-casos.json"


def _casos() -> dict:
    assert _CASOS.exists(), f"se movieron los casos compartidos con la pantalla: {_CASOS}"
    return json.loads(_CASOS.read_text(encoding="utf-8"))


CASOS = _casos()
IND = n.Indice(CASOS["tabla"])


# ---------------------------------------------------------------------------
# Los casos compartidos con la pantalla
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("caso", CASOS["leer"], ids=lambda c: c["nombre"] or "(vacío)")
def test_leer_un_nombre(caso):
    assert n.leer_nombre(caso["nombre"], IND) == caso["esperado"]


@pytest.mark.parametrize("caso", CASOS["slug"], ids=lambda c: repr(c["texto"])[:40])
def test_la_accion_y_el_detalle_limpios(caso):
    assert n.slug(caso["texto"], caso["largo"]) == caso["esperado"]


@pytest.mark.parametrize("caso", CASOS["nombres"], ids=lambda c: c["esperado"])
def test_el_nombre_con_la_nomenclatura(caso):
    assert n.nombre_con_nomenclatura(caso["codigo"], caso["accion"], caso["mes"], caso["sku"], caso["detalle"],
                                     caso["ext"]) == caso["esperado"]
    # Lo que arma la plataforma se vuelve a leer igual.
    leido = n.leer_nombre(caso["esperado"], IND)
    assert leido["ok"] and leido["codigo"] == caso["codigo"] and leido["mes"] == caso["mes"]


@pytest.mark.parametrize("caso", CASOS["repetidos"], ids=lambda c: "|".join(c["nombres"]))
def test_sin_repetir(caso):
    assert n.sin_repetir(caso["nombres"], caso["ocupados"]) == caso["esperado"]


@pytest.mark.parametrize("caso", CASOS["medidas"], ids=lambda c: f"{c['codigo']} {c['medidas']} {c['ext']}")
def test_la_medida_y_el_formato(caso):
    pieza = IND.por_codigo[caso["codigo"]]
    coincide, problema = n.problema_de_medida(pieza, tuple(caso["medidas"]) if caso["medidas"] else None)
    problemas = [p for p in (problema, n.problema_de_formato(pieza, caso["ext"])) if p]
    assert (coincide, problemas) == (caso["coincide"], caso["problemas"])


@pytest.mark.parametrize("caso", CASOS["envios"], ids=lambda c: c["caso"])
def test_un_envio_entero(caso):
    archivos = [{**a, "medidas": tuple(a["medidas"]) if a.get("medidas") else None} for a in caso["archivos"]]
    salida = n.nombres_con_nomenclatura(
        archivos, CASOS["pedidos"][caso["piezas"]], caso["base"], caso["pideSku"], IND,
        CASOS["contextos"][caso["contexto"]], caso.get("ocupados", []), caso.get("cubiertas", []),
    )
    assert [{"nombre": s["nombre"], "pieza": s["pieza"], "coincide": s["coincide"], "sku": s["sku"],
             "faltaSku": s["falta_sku"], "codigo": s["codigo"], "faltaPieza": s["falta_pieza"],
             "sugerida": s["sugerida"], "nomenclatura": s["nomenclatura"]} for s in salida] == caso["esperado"]
    # Lo liviano (sin medir) frena los mismos que el envío entero.
    faltan = n.les_falta_la_pieza(archivos, IND, CASOS["contextos"][caso["contexto"]]["material"])
    assert faltan == [a["nombre"].rsplit("/", 1)[-1] for a, s in zip(archivos, salida) if s["falta_pieza"]]


@pytest.mark.parametrize("caso", CASOS["guardados"], ids=lambda c: f"{c['nombre']} <- {c['original']}")
def test_el_control_de_lo_guardado(caso):
    assert n.de_lo_guardado(caso["nombre"], caso["original"], caso["ancho"], caso["alto"],
                            CASOS["contextos"][caso["contexto"]], IND, peso=caso.get("peso")) == caso["esperado"]


@pytest.mark.parametrize("caso", CASOS["pesoLegible"], ids=lambda c: str(c["bytes"]))
def test_el_peso_para_leer(caso):
    assert n.peso_legible(caso["bytes"]) == caso["esperado"]


@pytest.mark.parametrize("caso", CASOS["pesos"], ids=lambda c: f"{c['codigo']} {c['peso']}")
def test_el_aviso_de_peso(caso):
    assert n.problema_de_peso(IND.por_codigo[caso["codigo"]], caso["peso"]) == caso["esperado"]


def test_los_umbrales_de_peso_son_los_que_pidio_ivan():
    """Ivan (31/12/2026): sin tope, pero avisar cuando pesa mucho. Banners web
    (y Destacados) desde 500 KB, la versión mobile desde 300 KB, las imágenes
    de mail desde 1 MB, redes y WhatsApp desde 5 MB; lo impreso no avisa."""
    kb = {p["codigo"]: (p["pesoAviso"] // 1024 if p["pesoAviso"] else None) for p in n.tabla()["piezas"]}
    for codigo in ("BANNER-HEADER-WEB", "BANNER-SLIDER-WEB", "BANNER-CARRITO", "BANNER-CHECKOUT", "DESTACADO",
                   "BANNER-DOBLE-WEB", "BANNER-OTRO"):
        assert kb[codigo] == 500, codigo
    for codigo in ("BANNER-HEADER-MOBILE", "BANNER-SLIDER-MOBILE", "BANNER-SLIDER-FINO-MOBILE", "BANNER-DOBLE-MOBILE"):
        assert kb[codigo] == 300, codigo
    assert kb["EMM-UNICA"] == kb["EMM-BLOQUE"] == kb["MAILING-DIGITAL"] == 1024
    assert all(kb[c] == 5 * 1024 for c in ("RRSS-1X1", "RRSS-4X5", "RRSS-9X16", "RRSS-16X9", "WHATSAPP"))
    for codigo, valor in kb.items():
        if codigo.split("-")[0] in ("CENEFA", "POP", "ESCRIBANA") or codigo == "MAILING-IMPRESO":
            assert valor is None, codigo
    # Todas las versiones mobile tienen el suyo, más bajo que el de web.
    for p in n.tabla()["piezas"]:
        if p["variante"] == "mobile":
            assert kb[p["codigo"]] == 300 and p["pesoAvisoPara"] == "un banner mobile"


def test_los_pedidos_de_los_casos_son_los_del_catalogo():
    assert CASOS["pedidos"]["banners"] == tipos.piezas_del_pedido("banners", ["Header", "Checkout"])
    assert CASOS["pedidos"]["mobile"] == tipos.piezas_del_pedido("banners", ["Header", "Slider fila (normal)"])
    assert CASOS["pedidos"]["redes"] == tipos.piezas_del_pedido("redes", ["4:5"])


# ---------------------------------------------------------------------------
# La tabla sale del catálogo
# ---------------------------------------------------------------------------

def test_el_recorte_de_los_casos_es_igual_a_la_tabla_de_verdad():
    """Lo que prueban la pantalla y el servidor es lo que de verdad controla
    la plataforma: si cambia una medida o un código del catálogo, hay que
    cambiar también los casos."""
    t = n.tabla()
    de_verdad = {m["codigo"]: m for m in t["materiales"]}
    for m in CASOS["tabla"]["materiales"]:
        assert de_verdad[m["codigo"]] == m, m["codigo"]
    piezas = {p["codigo"]: p for p in t["piezas"]}
    for p in CASOS["tabla"]["piezas"]:
        assert piezas[p["codigo"]] == p, p["codigo"]
    assert CASOS["tabla"]["patron"] == t["patron"] == n.PATRON


def test_cada_tipo_y_cada_opcion_del_catalogo_tiene_su_codigo_sin_repetir():
    codigos = [t["codigo"] for t in tipos.TIPOS_DE_TAREA]
    assert len(codigos) == len(set(codigos)) and n.KV not in codigos
    for t in tipos.TIPOS_DE_TAREA:
        opciones = [o["codigo"] for o in t["opciones"]]
        assert len(opciones) == len(set(opciones)), t["clave"]
        assert n.PIEZA_OTRA not in opciones, t["clave"]
        for c in [t["codigo"], *opciones]:
            # Solo mayúsculas, números y guiones: así se escriben en el nombre.
            assert c == c.upper() and n.slug(c) == c, c


def test_ninguna_forma_de_escribir_un_codigo_se_confunde_con_otra():
    t = n.tabla()
    claves = Counter(c for m in t["materiales"] for c in m["claves"])
    assert [c for c, k in claves.items() if k > 1] == []
    ind = n.indice()
    for m in t["materiales"]:
        de_cada_pieza: dict[str, set[str]] = {}
        for p in ind.piezas_de(m["codigo"]):
            for c in p["claves"]:
                de_cada_pieza.setdefault(c, set()).add(p["pieza"])
        assert {c: v for c, v in de_cada_pieza.items() if len(v) > 1} == {}, m["codigo"]
    # Una variante o un mes no son un material.
    assert not (set(claves) & (set(n.VARIANTES) | set(n.MESES)))


def test_cada_pieza_de_la_tabla_se_lee_por_su_nombre():
    """El nombre que arma la plataforma para cada pieza del catálogo se lee
    de vuelta como esa misma pieza (con cualquier acción y mes)."""
    ind = n.indice()
    for p in n.tabla()["piezas"]:
        nombre = n.nombre_con_nomenclatura(p["codigo"], "Día del Padre 2026", "2026-06", "580735", "tapa", "jpg")
        leido = n.leer_nombre(nombre, ind)
        assert leido == {"ok": True, "codigo": p["codigo"], "accion": "Dia-del-Padre-2026", "mes": "2026-06",
                         "sku": "580735", "detalle": "tapa"}, nombre


def test_las_piezas_con_medida_son_las_de_lo_pedido():
    """Las piezas con ancho×alto se llaman como en lo pedido («Header (web)»):
    con eso la pantalla sabe qué falta y la revisión qué pieza es cada imagen."""
    ind = n.indice()
    for t in tipos.TIPOS_DE_TAREA:
        pedidas = tipos.piezas_del_pedido(t["clave"], [o["nombre"] for o in t["opciones"]])
        for pp in pedidas:
            de_la_tabla = [p for p in ind.piezas_de(t["codigo"]) if p["nombre"] == pp["nombre"]]
            assert len(de_la_tabla) == 1, pp["nombre"]
            assert (de_la_tabla[0]["ancho"], de_la_tabla[0]["alto"], de_la_tabla[0]["proporcion"]) == (
                pp["ancho"], pp["alto"], pp["proporcion"])


def test_la_guia_se_arma_de_la_tabla():
    guia = n.para_la_pantalla()
    assert guia["materiales"] == n.tabla()["materiales"] and guia["piezas"] == n.tabla()["piezas"]
    assert [e["nombre"] for e in guia["ejemplos"]] == [
        "BANNER-HEADER-WEB_Ciberlunes_2026-11.jpg", "BANNER-SLIDER-MOBILE_Ciberlunes_2026-11.png",
        "DESTACADO_Navidad_2026-12_SKU580735.png", "CENEFA-A4_Navidad_2026-12_carnes.pdf"]
    assert guia["ejemplos"][0]["explica"] == "Banners: Header (web) · 1920×416 px · en JPG, PNG o WebP · menos de 500 KB"
    for e in guia["ejemplos"]:
        assert n.leer_nombre(e["nombre"], n.indice())["codigo"] == e["codigo"]


# ---------------------------------------------------------------------------
# La tarjeta, el ZIP y lo que frena un envío
# ---------------------------------------------------------------------------

def test_lo_que_la_tarjeta_le_pone_al_nombre():
    hoy = date(2026, 12, 31)
    assert n.contexto_de("banners", "Ciberlunes - Banners: Header", "Ciberlunes", date(2026, 11, 30), hoy) == {
        "material": "BANNER", "accion": "Ciberlunes", "mes": "2026-11"}
    assert n.contexto_de("cenefas", "x", "Día del Niño", date(2026, 8, 9), hoy) == {
        "material": "CENEFA", "accion": "Dia-del-Nino", "mes": "2026-08"}
    # Sin acción: el título y el mes de hoy. Sin tipo o con «Otro»: sin material.
    assert n.contexto_de("otro", "Placa redes Año Nuevo", None, None, hoy) == {
        "material": None, "accion": "Placa-redes-Ano-Nuevo", "mes": "2026-12"}
    assert n.contexto_de(None, "", None, None, hoy)["accion"] == n.SIN_ACCION


def test_el_nombre_del_zip():
    contexto = {"material": "BANNER", "accion": "Ciberlunes", "mes": "2026-11"}
    assert n.nombre_del_zip(contexto, date(2026, 12, 2)) == "BANNER_Ciberlunes_2026-11_envio-02-12-2026.zip"
    assert n.nombre_del_zip({**contexto, "material": None}, date(2026, 12, 2)).startswith("OTRO_Ciberlunes_")


def test_el_mensaje_cuando_no_dicen_que_pieza_son():
    assert n.falta_la_pieza(["Artboard 1.png"]) == (
        "«Artboard 1.png» no sigue la nomenclatura: elegí qué pieza es (o renombralo como dice «Nomenclatura», "
        "en el tablero).")
    assert n.falta_la_pieza(["a.png", "b.png"]).startswith("«a.png» y «b.png» no siguen la nomenclatura")
    assert n.falta_la_pieza(["a", "b", "c", "d", "e"]).startswith("«a», «b» y 3 más no siguen")


def test_lo_que_no_se_nombra_no_frena():
    """Lo del ZIP que no es imagen, PDF ni video (fuentes, .psd) no lleva
    nomenclatura y no frena el envío; una suelta siempre es imagen."""
    archivos = [{"origen": "zip", "nombre": "fuentes/Gotham.otf"}, {"origen": "zip", "nombre": "pieza.psd"},
                {"origen": "suelta", "nombre": "sin extension"}]
    assert n.les_falta_la_pieza(archivos, IND, "BANNER") == ["sin extension"]


def test_lo_elegido_puede_ser_un_codigo_o_el_nombre_de_una_pieza():
    assert n.pieza_elegida("banner-header-mobile", IND)["codigo"] == "BANNER-HEADER-MOBILE"
    assert n.pieza_elegida("Header (mobile)", IND, "BANNER")["codigo"] == "BANNER-HEADER-MOBILE"
    assert n.pieza_elegida("cualquier cosa", IND) is None and n.pieza_elegida(None, IND) is None
