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
    cadena, sku, _, nombre, _, _, moneda, comun, minimo, maximo, promedio, sucursales, link = sl.fila(productos[("Disco", "1", "UYU")])
    assert (cadena, sku, nombre, moneda) == ("Disco", "1", "Producto 1", "UYU")
    assert (comun, minimo, maximo, sucursales) == (100, 90, 120, 31)
    assert promedio == round((100 * 20 + 90 * 5 + 120 * 6) / 31, 2)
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
    sl.armar(tmp_path, tmp_path / "liviano.xlsx")
    [fila] = list(load_workbook(tmp_path / "liviano.xlsx", read_only=True)["Productos"].iter_rows(min_row=2, values_only=True))
    _, _, _, _, _, _, _, comun, minimo, maximo, promedio, sucursales, _ = fila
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
    resumen = sl.armar(tmp_path, destino)

    assert resumen["total_productos"] == 3
    assert {c["cadena"]: c["productos"] for c in resumen["cadenas"]} == {"Disco": 1, "Devoto": 1, "Pigalle": 1}
    assert next(c for c in resumen["cadenas"] if c["cadena"] == "Pigalle")["alcance"].startswith("PARCIAL")
    # Las que no dejaron su archivo fallaron esta vez, y se dice.
    assert resumen["fallaron"] == ["Ta-Ta", "ElDorado", "LOi", "FarmaShop", "Electrohogar", "CoverCompany",
                                   "Farmacity", "SanRoque", "ElClon", "Mosca", "Divino", "Botiga", "DIMM",
                                   "Stienda", "ZonaTecno", "AMV", "Fama", "EstacionHogar", "SuperEnCasa", "Sodimac"]
    assert json.loads((tmp_path / "resumen_semana.json").read_text(encoding="utf-8"))["total_productos"] == 3

    wb = load_workbook(destino, read_only=True)
    assert wb.sheetnames == ["Resumen", "Productos", "Cobertura"]
    filas_productos = list(wb["Productos"].iter_rows(values_only=True))
    assert filas_productos[0][0] == "Cadena" and len(filas_productos) == 4
    assert any("No se pudieron bajar" in str(c) for fila in wb["Resumen"].iter_rows(values_only=True) for c in fila if c)
