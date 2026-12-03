"""La corrida masiva de productos relacionados (Ivan, 03/12/2026: «hace
todo el cruce. Doña Tina solo con los dudosos»): lo puro del cruce, sin red
ni base. Los códigos que no sirven, los candidatos, cómo se clasifica cada
cadena (seguro, dudoso o nada) y qué se propone relacionar."""
import io
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.services import productos_ti as ti
from app.services import relacionados as r

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cruce_masivo as cm  # noqa: E402

FOTO = "https://prod-resize.tiendainglesa.com.uy/images/large"
FEED = (
    "id;title;price;sale_price;image_link;gtin;brand\r\n"
    f'306915;"COCA-COLA Original Retornable 2 L";"UYU 142";;"{FOTO}/P306915-1.jpg?1";7730197001377;"Coca-Cola"\r\n'
    f'453094;"COCA-COLA Zero Retornable 2 L";"UYU 141";;"{FOTO}/P453094-1.jpg?1";7730197002428;"Coca-Cola"\r\n'
    f'34888;"Galletas Obleas Bridge Rellenas de Chocolate EL TRIGAL 140 g";"UYU 138";;"{FOTO}/P034888-1.jpg?1";7730116460131;"El Trigal"\r\n'
    f'34899;"Galleta EL TRIGAL Salvaje Chica 140 g";"UYU 131";;"{FOTO}/P034899-1.jpg?1";7730116460117;"El Trigal"\r\n'
)
FREC = Counter({
    "azucar": 359, "banaditas": 1, "bridge": 30, "chica": 74, "chocolate": 1270, "coca": 56, "cola": 77,
    "galleta": 324, "galletas": 299, "oblea": 39, "obleas": 11, "original": 214, "refresco": 147,
    "rellenas": 81, "retornable": 25, "salvaje": 9, "trigal": 58, "zero": 80,
})


@pytest.fixture(autouse=True)
def frecuencias_de_verdad(monkeypatch):
    monkeypatch.setattr(r, "frecuencias", lambda cat: FREC)


def _catalogo() -> ti.Catalogo:
    return ti.leer_catalogo(io.StringIO(FEED, newline=""), datetime(2026, 12, 3, tzinfo=timezone.utc))


def _pub(tienda, sku, nombre, barcode=None, precio=100.0, marca=None):
    return {"tienda": tienda, "sku": sku, "nombre": nombre, "barcode": barcode, "precio": precio,
            "precio_lista": None, "moneda": "UYU", "marca": marca, "url": f"https://{tienda}/{sku}",
            "sucursal_id": f"{tienda}-1", "sucursal_nombre": "Montevideo", "sucursales": 1}


# ── Los códigos que no sirven ────────────────────────────────────────────────

def test_codigo_cruzable_descarta_balanza_internos_y_ta_ta():
    assert cm.codigo_cruzable("7771") is None                 # el de la Coca-Cola en El Dorado
    assert cm.codigo_cruzable("2000000000008") is None        # de balanza / circulación interna
    assert cm.codigo_cruzable("7730197001377", "Ta-Ta") is None
    assert cm.codigo_cruzable("1000049010") is None           # no es un GTIN
    assert cm.codigo_cruzable("07730197001377") == "7730197001377"


def test_codigo_generico_si_lo_comparten_productos_distintos():
    pubs = [
        _pub("ElDorado", "1", "Refresco Coca Cola Retornable 2L", "7730197001377"),
        _pub("ElDorado", "2", "Refresco Coca Cola Zero Retornable 2L", "7730197001377"),
        _pub("ElDorado", "3", "Galleta El Trigal Bridge Chocolate Oblea 140gr", "7730116460131"),
        _pub("ElDorado", "4", "Galletas Obleas Bridge El Trigal 140 g", "7730116460131"),
        _pub("ElDorado", "5", "Galletas Bridge El Trigal Pack X6", "7730116460148"),
        _pub("ElDorado", "6", "Galletas Bridge El Trigal 140 g", "7730116460148"),
        _pub("ElDorado", "7", "Mate Stanley Acero Inoxidable Rosa 236 ml", "7898400000002"),
        _pub("ElDorado", "8", "Mate Stanley Acero Inoxidable Negro 236 ml", "7898400000002"),
    ]
    # Zero y común con el mismo código: genérico. La misma galleta escrita de
    # dos formas: no. Un paquete y la unidad con el mismo código: genérico.
    # Dos colores con el mismo código: genérico.
    assert cm.codigos_genericos(pubs) == {"7730197001377", "7730116460148", "7898400000002"}


# ── Las publicaciones y los candidatos ───────────────────────────────────────

def test_gdu_es_un_solo_catalogo_con_sus_miembros():
    idx = cm.Indice([
        _pub("Disco", "100", "Galleta El Trigal Bridge Chocolate Oblea 140gr", "7730116460131", 135),
        _pub("Devoto", "100", "Galleta El Trigal Bridge Chocolate Oblea 140gr", "7730116460131", 139),
        _pub("ElDorado", "9", "Galleta Bridge 140 g", "7730116460131"),
    ])
    assert idx.grupos == ["ElDorado", "GDU"]
    gdu = [p for p in idx.pubs if p["grupo"] == "GDU"]
    assert len(gdu) == 1
    assert [(m["tienda"], m["precio"]) for m in gdu[0]["miembros"]] == [("Disco", 135), ("Devoto", 139)]


def test_candidatos_por_codigo_y_por_palabras_raras():
    pubs = [_pub("ElDorado", str(i), f"Galletitas Surtidas Marca{i} 200 g") for i in range(30)]
    pubs += [
        _pub("ElDorado", "bridge", "Galleta El Trigal Bridge Chocolate Oblea 140gr"),
        _pub("ElDorado", "codigo", "Producto sin nombre parecido", "7730116460131"),
    ]
    idx = cm.Indice(pubs)
    cands = [idx.pubs[i]["sku"] for i in idx.candidatos(
        "ElDorado", "Galletas Obleas Bridge Rellenas de Chocolate EL TRIGAL 140 g", "El Trigal", "7730116460131", tope=3)]
    assert cands[0] == "codigo"
    assert "bridge" in cands[:2]


# ── Clasificar ───────────────────────────────────────────────────────────────

def _c(total, **detalle):
    base = {"nombre": 80, "codigo": None, "tamano": True, "marca": True, "variante": True, "faltan": []}
    return {"total": total, "detalle": {**base, **detalle}}


def test_clasificar_nada_se_relaciona_solo():
    """Ivan (03/12/2026): «el código de barras NUNCA decide solo». Con el
    mismo código y 100 de puntaje, igual lo mira Doña Tina."""
    assert cm.clasificar([])[0] == "nada"
    estado, cands = cm.clasificar([_c(60), _c(100, codigo=True)])
    assert (estado, [c["total"] for c in cands]) == ("dudoso", [100])
    assert cm.clasificar([_c(100)])[0] == "dudoso"
    # El del código va primero aunque otro tenga más puntaje, y los dos los mira.
    estado, cands = cm.clasificar([_c(95), _c(72, codigo=True)])
    assert (estado, [c["total"] for c in cands]) == ("dudoso", [72, 95])
    estado, cands = cm.clasificar([_c(75), _c(61), _c(80)])
    assert estado == "dudoso" and [c["total"] for c in cands] == [80, 75]
    # Mismo código pero otro tamaño (topeado en 45): que lo mire.
    assert cm.clasificar([_c(45, codigo=True, tamano=False)])[0] == "dudoso"
    assert cm.clasificar([_c(50), _c(30)])[0] == "nada"
    # Marca y precio iguales pero el nombre no tiene nada que ver: nada.
    assert cm.clasificar([_c(70, nombre=49, faltan=["asa"])])[0] == "nada"


# ── Un producto contra todo ──────────────────────────────────────────────────

def test_cruzar_uno_y_las_relaciones():
    cat = _catalogo()
    idx = cm.Indice([
        _pub("Disco", "100", "Galleta El Trigal Bridge Chocolate Oblea 140gr", "7730116460131", 135, "El Trigal"),
        _pub("Devoto", "100", "Galleta El Trigal Bridge Chocolate Oblea 140gr", "7730116460131", 139, "El Trigal"),
        _pub("Disco", "200", "Galleta El Trigal Salvaje 140gr", "7730116460117", 129, "El Trigal"),
        # El Dorado le pone el mismo código de balanza a la retornable y a la Zero.
        _pub("ElDorado", "1", "Refresco Coca Cola Retornable 2L", "7771", 140, "Coca Cola"),
        _pub("ElDorado", "2", "Refresco Coca Cola Zero Retornable 2L", "7771", 139, "Coca Cola"),
        _pub("Ta-Ta", "7", "Galletas Obleas Bridge El Trigal Chocolate 140 g", "1000049010", 140, "El Trigal"),
    ], cat)
    bridge = cm.cruzar_uno(idx, cat.por_sku["34888"])
    gdu = bridge["cadenas"]["GDU"]
    assert gdu["estado"] == "dudoso" and gdu["candidatos"][0]["sku"] == "100"
    assert gdu["candidatos"][0]["detalle"]["codigo"] is True
    assert bridge["cadenas"]["Ta-Ta"]["estado"] == "dudoso"
    # Sin Doña Tina, ni con el mismo código se relaciona.
    assert cm.relaciones_de(bridge, None) == []
    ia = {"veredictos": [{"tienda": "Disco", "clave": gdu["candidatos"][0]["clave"], "mismo": True, "foto": "igual"}]}
    rels = cm.relaciones_de(bridge, ia)
    assert [(x["cadena"], x["precio"], x["como"], x["mismo_codigo"]) for x in rels] == [
        ("Disco", 135, "ia", True), ("Devoto", 139, "ia", True)]

    coca = cm.cruzar_uno(idx, cat.por_sku["306915"])
    ed = coca["cadenas"]["ElDorado"]
    # Sin código que sirva: va por el puntaje y nunca elige la Zero.
    assert all(c["sku"] == "1" for c in ed["candidatos"])


def test_relaciones_con_dona_tina():
    fila = {"sku": "306915", "nombre": "COCA-COLA Original Retornable 2 L", "cadenas": {
        "ElDorado": {"estado": "dudoso", "candidatos": [
            {**_pub("ElDorado", "1", "Refresco Coca Cola Retornable 2L"), "clave": 4, "total": 80, "detalle": {}},
            {**_pub("ElDorado", "5", "Coca Cola 2.25 L"), "clave": 9, "total": 70, "detalle": {}},
        ]},
        "Pigalle": {"estado": "dudoso", "candidatos": [
            {**_pub("Pigalle", "3", "Coca Cola"), "clave": 2, "total": 65, "detalle": {}},
        ]},
    }}
    ia = {"veredictos": [
        {"tienda": "ElDorado", "clave": 4, "mismo": True, "foto": "igual", "imagen": "x.jpg"},
        {"tienda": "ElDorado", "clave": 9, "mismo": False, "foto": "igual"},
        {"tienda": "Pigalle", "clave": 2, "mismo": False, "foto": "igual"},
    ]}
    rels = cm.relaciones_de(fila, ia)
    assert [(x["cadena"], x["id_cadena"], x["como"]) for x in rels] == [("ElDorado", "1", "ia")]
    # Sin la foto de alguno de los dos, el «sí» queda para que lo revise una persona.
    sin_foto = {"veredictos": [
        {"tienda": "ElDorado", "clave": 4, "mismo": True, "foto": "sin_foto"},
        {"tienda": "Pigalle", "clave": 2, "mismo": True, "foto": "igual", "foto_cadena": False},
    ]}
    assert [(x["cadena"], x["como"]) for x in cm.relaciones_de(fila, sin_foto)] == [
        ("ElDorado", "revisar"), ("Pigalle", "revisar")]
    # Si dijo que sí a dos, gana el que vio con las dos fotos.
    dos = {"veredictos": [
        {"tienda": "ElDorado", "clave": 4, "mismo": True, "foto": "sin_foto"},
        {"tienda": "ElDorado", "clave": 9, "mismo": True, "foto": "distinta"},
    ]}
    assert [(x["id_cadena"], x["como"]) for x in cm.relaciones_de(fila, dos)] == [("5", "ia")]
    assert cm.relaciones_de(fila, None) == []
    assert cm.relaciones_de(fila, {"fallo": "sin saldo", "veredictos": ia["veredictos"]}) == []


# ── La bajada: una fila por producto ─────────────────────────────────────────

def test_bajada_de_referencia_una_fila_por_producto(tmp_path):
    """GDU da cada producto en todas sus sucursales: queda una fila por
    producto y cadena, con el precio más repetido. Y `n` cuenta productos
    desde el principio: el aviso de Pigalle decía «0 con precio» con los
    7.037 con precio, porque contaba recién al cerrar."""
    import relacionar_todo as rt

    salida = rt._salida_de_referencia()(tmp_path, "GDU")
    for suc, precio in (("12", 135), ("3", 139), ("7", 135)):
        salida.fila(cadena="Disco", sku="100", nombre="Galleta Bridge 140gr", precio=precio, sucursal_id=suc)
    salida.fila(cadena="Géant", sku="100", nombre="Galleta Bridge 140gr", precio=129, sucursal_id="40")
    assert salida.n == 2
    salida.cerrar()
    filas = [json.loads(linea) for linea in (tmp_path / "GDU.jsonl").read_text(encoding="utf-8").splitlines()]
    assert salida.n == 2
    assert [(f["cadena"], f["precio"], f["sucursal_id"], f["sucursales"]) for f in filas] == [
        ("Disco", 135, "12", 3), ("Geant", 129, "40", 1)]
