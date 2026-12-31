"""El Excel liviano del informe semanal de precios (scripts/scrapeo_liviano.py).

Ivan (01/12/2026): el Escuadrón corre el scrapeo total los lunes y le manda a
pricing un resumen con un Excel adjunto. El de siempre tiene una fila por
producto y sucursal (millones): este, una por producto y cadena.
"""
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import scrapeo_liviano as sl  # noqa: E402


def _reg(cadena, sku, precio, sucursales=1, **extra):
    return {"cadena": cadena, "sku": sku, "barcode": None, "nombre": f"Producto {sku}", "marca": None,
            "categoria": None, "precio": precio, "precio_lista": None, "moneda": "UYU",
            "sucursales": sucursales, "sucursales_detalle": "", "url": f"https://x/{sku}?sc=3", **extra}


def test_un_producto_con_varios_precios_queda_en_una_fila():
    productos = sl.agrupar([
        _reg("Disco", "1", 100, sucursales=20),
        _reg("Disco", "1", 90, sucursales=5),
        _reg("Disco", "1", 120, sucursales=6),
        _reg("Devoto", "1", 95, sucursales=3),   # la misma SKU en otra cadena es otra fila
    ])
    assert len(productos) == 2
    (cadena, sku, _, nombre, _, _, moneda, comun, minimo, maximo, promedio, sucursales, disponible, sin_stock,
     desde, link) = sl.fila(productos[("Disco", "1", "UYU")])
    assert (cadena, sku, nombre, moneda) == ("Disco", "1", "Producto 1", "UYU")
    assert (comun, minimo, maximo, sucursales) == (100, 90, 120, 31)
    assert promedio == round((100 * 20 + 90 * 5 + 120 * 6) / 31, 2)
    assert (disponible, sin_stock) == (None, None)  # sin el dato en ninguna sucursal: vacías, no 0
    assert link == "https://x/1"   # sin la sucursal: es el producto


def test_si_empatan_el_mas_comun_es_el_mas_bajo():
    p = sl.agrupar([_reg("LOi", "9", 50, sucursales=2), _reg("LOi", "9", 40, sucursales=2)])
    assert sl.fila(p[("LOi", "9", "UYU")])[7] == 40


def test_pesos_y_dolares_del_mismo_producto_nunca_se_promedian():
    """Una cotización que no se pudo leer deja el precio en pesos: el mismo
    producto, en unas sucursales en dólares y en otras en pesos. Antes era una
    sola fila con la moneda de la primera: «USD, mínimo 539, máximo 22.099»."""
    p = sl.agrupar([
        _reg("Ta-Ta", "173147", 539, sucursales=10, moneda="USD"),
        _reg("Ta-Ta", "173147", 22099, sucursales=5, moneda="UYU"),
        _reg("Ta-Ta", "173147", 529, sucursales=2, moneda="USD"),
        _reg("Ta-Ta", "271", 111, moneda=None),          # sin moneda: pesos
    ])
    assert set(p) == {("Ta-Ta", "173147", "USD"), ("Ta-Ta", "173147", "UYU"), ("Ta-Ta", "271", "UYU")}
    dolares = sl.fila(p[("Ta-Ta", "173147", "USD")])
    assert (dolares[6], dolares[8], dolares[9], dolares[11]) == ("USD", 529, 539, 12)
    pesos = sl.fila(p[("Ta-Ta", "173147", "UYU")])
    assert (pesos[6], pesos[7], pesos[11]) == ("UYU", 22099, 5)
    # El mail cuenta productos: el de las dos monedas es uno solo.
    resumen = sl.resumen_de(p, {}, {"Ta-Ta"})
    assert resumen["cadenas"][0]["productos"] == 2


def test_cuenta_sucursales_y_no_precios_distintos(tmp_path: Path):
    """Desde el 02/12/2026 el JSONL trae una fila por producto y sucursal, sin «sucursales». Las
    repetidas se sacaban sin mirar la sucursal: un producto de Disco en 26 sucursales al mismo precio
    salía «Sucursales: 1» y el precio más común era el mínimo (08/12/2026)."""
    filas = [{"cadena": "Disco", "sucursal": f"Disco {s}", "sku": "1", "nombre": "Arroz", "precio": precio,
              "moneda": "UYU", "url": "https://x/1?sc=3"}
             for s, precio in (("A", 100), ("B", 100), ("C", 100), ("D", 90))]
    filas.append(dict(filas[0]))  # la misma fila otra vez, en la misma sucursal: una
    (tmp_path / "GDU.jsonl").write_text("\n".join(json.dumps(f) for f in filas) + "\n", encoding="utf-8")
    sl.armar(tmp_path, tmp_path / "liviano.xlsx", recorte=None)  # todo lo bajado: acá no hay sucursal_id
    [fila] = list(load_workbook(tmp_path / "liviano.xlsx", read_only=True)["Productos"].iter_rows(min_row=2, values_only=True))
    _, _, _, _, _, _, _, comun, minimo, maximo, promedio, sucursales, _, _, _, _ = fila
    assert (comun, minimo, maximo, promedio, sucursales) == (100, 90, 100, 97.5, 4)


def test_sin_precio_no_cuenta():
    assert sl.agrupar([_reg("LOi", "9", None), _reg("LOi", "8", "no")]) == {}


def _tata_con_cobertura(vistos: int, fallidos: int = 0) -> dict:
    salto = {"publica": 1000, "vistos": vistos, "con_precio": 940, "filas": 940, "fallidos": []}
    return {"Ta-Ta": {"filas": 940, "total_reportado": 1000,
                      "cobertura": {"unidad": "productos", "referencia": "totalCount", "publica": 1000,
                                    "vistos": vistos, "con_precio": 940, "sucursales_esperadas": ["Salto"]},
                      "sucursales": {"Salto": salto}, "fallidos": ["categoría x (Salto)"] * fallidos,
                      "fallidos_total": fallidos, "fin": None, "extra": {}}}


def test_alcance_con_cobertura_cuenta_tambien_lo_que_no_tiene_precio():
    """Ta-Ta tiene productos sin precio en cada sucursal. Contando solo lo que tiene
    precio (94 %), la hoja Cobertura decía PARCIAL con la cadena completa. Con la
    cobertura de resumen.json dice lo mismo que el veredicto."""
    productos = {"Ta-Ta": {str(i) for i in range(940)}}
    assert sl._alcance("Ta-Ta", productos, _tata_con_cobertura(995)) == \
        "Catálogo completo: 1 sucursal; la más baja, Salto, 995 de 1.000 (99,5 %)"
    # Con un resumen.json viejo, sin cobertura, sigue como antes (solo lo que tiene precio).
    assert sl._alcance("Ta-Ta", productos, {"Ta-Ta": {"filas": 940, "total_reportado": 1000}}).startswith("PARCIAL")
    # Debajo del 99 %, o con un pedido que quedó fallando, PARCIAL, como en el veredicto.
    assert sl._alcance("Ta-Ta", productos, _tata_con_cobertura(980)).startswith("PARCIAL")
    assert sl._alcance("Ta-Ta", productos, _tata_con_cobertura(995, fallidos=1)).startswith("PARCIAL")


def test_armar_deja_el_excel_y_dice_que_cadenas_fallaron(tmp_path: Path):
    filas = {
        "GDU": [_reg("Disco", "1", 100, sucursales=2), _reg("Devoto", "2", 80)],
        "Pigalle": [_reg("Pigalle", "7", 300)],
    }
    for archivo, regs in filas.items():
        (tmp_path / f"{archivo}.jsonl").write_text("\n".join(json.dumps(r) for r in regs) + "\n", encoding="utf-8")
    (tmp_path / "resumen.json").write_text(json.dumps({"Pigalle": {"filas": 1, "total_reportado": 7000}}), encoding="utf-8")

    destino = tmp_path / "liviano.xlsx"
    resumen = sl.armar(tmp_path, destino, recorte=None)  # todo lo bajado (el adjunto, más abajo)

    assert resumen["total_productos"] == 3
    assert {c["cadena"]: c["productos"] for c in resumen["cadenas"]} == {"Disco": 1, "Devoto": 1, "Pigalle": 1}
    assert next(c for c in resumen["cadenas"] if c["cadena"] == "Pigalle")["alcance"].startswith("PARCIAL")
    # Las que no dejaron su archivo fallaron esta vez, y se dice: las del adjunto (lo de pricing).
    assert resumen["fallaron"] == ["Ta-Ta", "ElDorado"] and resumen["solo_pricing"] is False
    assert json.loads((tmp_path / "resumen_semana.json").read_text(encoding="utf-8"))["total_productos"] == 3

    wb = load_workbook(destino, read_only=True)
    assert wb.sheetnames == ["Resumen", "Productos", "Cobertura"]
    filas_productos = list(wb["Productos"].iter_rows(values_only=True))
    assert filas_productos[0][0] == "Cadena" and len(filas_productos) == 4
    assert any("No se pudieron bajar" in str(c) for fila in wb["Resumen"].iter_rows(values_only=True) for c in fila if c)


# ── El adjunto: solo lo de pricing (Ivan, 29/12/2026) ─────────────────────────
# Desde ese día el lunes baja el scrapeo total (todas las cadenas y todas las sucursales, que van en
# los links del mail); el adjunto sigue siendo lo mismo que antes: GDU en Maldonado y sus dos Géant,
# Ta-Ta y El Dorado.

def _fila_total(cadena, sucursal_id, sucursal, sku, precio):
    """Una fila como la escribe scrapeo_total (cadena primero, sucursal_id segundo)."""
    return {"cadena": cadena, "sucursal_id": sucursal_id, "sucursal": sucursal, "sku": sku, "barcode": None,
            "nombre": f"Producto {sku}", "marca": None, "categoria": None, "precio": precio,
            "precio_lista": None, "moneda": "UYU", "url": f"https://x/{sku}", "bajado": "2026-12-28T01:00:00"}


def _carpeta_del_total(tmp_path: Path) -> None:
    import gzip

    archivos = {
        "GDU.jsonl": [
            _fila_total("Disco", "105", "Disco Fresh Market Parada 5", "1", 100),     # Maldonado: va
            _fila_total("Disco", "101", "Disco Centro", "1", 90),                      # Montevideo: no
            _fila_total("Disco", "101", "Disco Centro", "2", 50),                      # solo en Montevideo
            _fila_total("Devoto", "3031", "Géant Maldonado", "3", 70),                 # Devoto en GDU: va
            _fila_total("Devoto", "3500", "Devoto Carrasco", "3", 60),                 # no
            _fila_total("Geant", "1501", "Géant Nuevocentro", "4", 40),                # gran superficie: va
            _fila_total("Geant", "5201", "Géant Parque Roosevelt", "4", 42),           # va
        ],
        "Ta-Ta.jsonl": [_fila_total("Ta-Ta", f"tata{s}", s, "5", 10) for s in ("Salto", "Maldonado")],
        "Pigalle.jsonl": [_fila_total("Pigalle", None, None, "7", 300)],               # del total: no va
    }
    for nombre, filas in archivos.items():
        (tmp_path / nombre).write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in filas),
                                       encoding="utf-8")
    with gzip.open(tmp_path / "ElDorado.jsonl.gz", "wt", encoding="utf-8") as f:       # comprimido, como en el servidor
        f.write(json.dumps(_fila_total("ElDorado", "eld1", "Maldonado", "6", 20)) + "\n")
    with gzip.open(tmp_path / "FarmaShop.jsonl.gz", "wt", encoding="utf-8") as f:
        f.write(json.dumps(_fila_total("FarmaShop", None, None, "8", 99)) + "\n")


def test_el_adjunto_trae_solo_las_sucursales_de_pricing(tmp_path: Path):
    _carpeta_del_total(tmp_path)
    resumen = sl.armar(tmp_path, tmp_path / "adjunto.xlsx")   # por defecto, el adjunto

    assert {c["cadena"]: c["productos"] for c in resumen["cadenas"]} == {
        "Disco": 1, "Devoto": 1, "Geant": 1, "Ta-Ta": 1, "ElDorado": 1}   # ni Pigalle ni FarmaShop
    assert resumen["total_productos"] == 5 and resumen["fallaron"] == [] and resumen["solo_pricing"] is True
    # Cuántas sucursales trae cada cadena (lo dice el mail): de Disco, solo la de Maldonado.
    assert resumen["sucursales"] == {"Disco": 1, "Devoto": 1, "Geant": 2, "Ta-Ta": 2, "ElDorado": 1}
    filas = {f[0]: f for f in load_workbook(tmp_path / "adjunto.xlsx", read_only=True)["Productos"].iter_rows(
        min_row=2, values_only=True)}
    # El precio y las sucursales, solo de las de pricing: Disco 100 en una (no el 90 de Montevideo).
    assert (filas["Disco"][7], filas["Disco"][8], filas["Disco"][11]) == (100, 100, 1)
    assert (filas["Devoto"][7], filas["Devoto"][11]) == (70, 1)
    assert (filas["Geant"][8], filas["Geant"][9], filas["Geant"][11]) == (40, 42, 2)
    textos = [c for fila in load_workbook(tmp_path / "adjunto.xlsx", read_only=True)["Resumen"].iter_rows(
        values_only=True) for c in fila if c]
    assert sl.SOLO_PRICING in textos


def test_con_todo_trae_lo_bajado_entero(tmp_path: Path):
    """--todo (o recorte=None): todas las cadenas y sucursales, como antes del 14/12/2026."""
    _carpeta_del_total(tmp_path)
    resumen = sl.armar(tmp_path, tmp_path / "todo.xlsx", recorte=None)
    assert {c["cadena"] for c in resumen["cadenas"]} == {
        "Disco", "Devoto", "Geant", "Ta-Ta", "ElDorado", "Pigalle", "FarmaShop"}
    assert resumen["sucursales"]["Disco"] == 2 and resumen["solo_pricing"] is False
    assert resumen["total_productos"] == 8


def test_el_recorte_del_adjunto_es_el_del_veredicto():
    import veredicto_scrapeo as vs

    assert sl.ADJUNTO["cadenas"] == tuple(vs.DEL_ADJUNTO) == ("GDU", "Ta-Ta", "ElDorado")
    assert sl.ADJUNTO["sucursales"] == {"GDU": frozenset(vs.SUCURSALES_GDU_DEL_ADJUNTO)}
    assert sl.ESPERADAS == vs.DEL_ADJUNTO
    rutas = [Path("GDU.jsonl.gz"), Path("Pigalle.jsonl"), Path("Ta-Ta.jsonl")]
    elegidos, filtros = sl.recortar(rutas, sl.ADJUNTO)
    assert elegidos == [Path("GDU.jsonl.gz"), Path("Ta-Ta.jsonl")]
    assert filtros == {Path("GDU.jsonl.gz"): frozenset(vs.SUCURSALES_GDU_DEL_ADJUNTO)}
    assert sl.recortar(rutas, None) == (rutas, {})


def test_la_sucursal_se_lee_del_principio_de_la_linea():
    """Con el total, la mayoría de las filas de GDU no van al adjunto: no se arma su JSON."""
    linea = json.dumps(_fila_total("Disco", "105", "Disco Fresh Market Parada 5", "1", 100), ensure_ascii=False)
    assert sl._sucursal_de(linea) == "105"
    assert sl._sucursal_de('{"cadena": "Ta-Ta", "sucursal_id": null, "sku": "1"}') is sl._ROTA
    assert sl._sucursal_de('{"cadena": "Dis\\"co", "sucursal_id": "105"}') is sl._ROTA
    assert sl._sucursal_de('{"sku": "1", "cadena": "Disco", "sucursal_id": "105"}') is sl._ROTA
    assert sl._sucursal_de('{"cadena": "Disco", "sucursal_id": "1\\"05"}') is sl._ROTA


def test_una_fila_en_otro_orden_se_filtra_igual(tmp_path: Path):
    """Si la línea no tiene la forma de siempre, se lee entera y se filtra por su sucursal_id."""
    filas = [{"sku": "1", "cadena": "Disco", "sucursal_id": "105", "sucursal": "Parada 5", "precio": 10,
              "nombre": "A"},
             {"sku": "2", "cadena": "Disco", "sucursal_id": "101", "sucursal": "Centro", "precio": 10, "nombre": "B"}]
    (tmp_path / "GDU.jsonl").write_text("".join(json.dumps(f) + "\n" for f in filas), encoding="utf-8")
    vistas: set = set()
    regs = list(sl.registros(tmp_path / "GDU.jsonl", "Disco", frozenset({"105"}), vistas))
    assert [r["sku"] for _, r in regs] == ["1"] and vistas == {"Parada 5"}
