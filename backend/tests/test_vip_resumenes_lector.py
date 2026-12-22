"""El lector del detalle de Clientes VIP (app/services/vip_resumenes/lector.py), con partes INVENTADAS.

El camino rápido (numpy) tiene que dar lo mismo que el seguro (el módulo csv) con números con signo y
decimales, «Ñ» y acentos, cortes de trozo, campos con «;», comillas y saltos de línea y partes vacías. El sku
con ceros adelante y el EAN de 13 dígitos quedan como texto, las columnas se ubican por nombre y un mes raro se
saltea y se cuenta.
"""
import gzip
import json
from pathlib import Path

import numpy as np

from app.services.clientes_vip_reglas import clave
from app.services.vip_resumenes import lector

CMC = ["id_cliente", "mes", "categoria", "venta", "unidades", "tickets"]
PEDIDAS = {"id_cliente": "texto", "mes": "texto", "categoria": "texto", "venta": "entero", "unidades": "decimal",
           "tickets": "entero"}


def _parte(filas: list[str], cabecera: list[str] | None = CMC) -> bytes:
    lineas = ([";".join(cabecera)] if cabecera else []) + filas
    return ("\n".join(lineas) + "\n").encode("utf-8")


def _dics():
    return {"id_cliente": {}, "mes": {}, "categoria": {}}


def _textos(cod: np.ndarray, dic: dict) -> list[str]:
    inv = {v: k for k, v in dic.items()}
    return [inv[x].decode("utf-8") for x in cod.tolist()]


def test_el_camino_rapido_da_lo_mismo_que_el_seguro(monkeypatch):
    rng = np.random.default_rng(3)
    filas = [f"{rng.integers(1, 10**10)};2026-{int(rng.integers(1, 13)):02d};CAT{int(rng.integers(0, 40))} Ñandú;"
             f"{int(rng.integers(-10**6, 10**7))};{float(rng.integers(-10**5, 10**5)) / 100:g};{int(rng.integers(0, 60000))}"
             for _ in range(5000)]
    crudo = _parte(filas)
    d1, d2 = _dics(), _dics()
    seguro = lector._leer_lento(crudo[crudo.index(b"\n") + 1:-1], lector.posiciones(CMC, PEDIDAS),
                                dict(enumerate(CMC)), d2, 0, {}, [0])

    def no(*_a, **_k):
        raise AssertionError("tenía que ir por el camino rápido")
    monkeypatch.setattr(lector, "_leer_lento", no)
    rapido = lector.leer_parte(crudo, True, CMC, PEDIDAS, d1, trozo=7000)   # trozos chicos: prueba los cortes
    for k in ("venta", "tickets"):
        assert np.array_equal(rapido[k], seguro[k])
    assert np.allclose(rapido["unidades"], seguro["unidades"])
    for k in ("id_cliente", "mes", "categoria"):
        assert _textos(rapido[k], d1[k]) == _textos(seguro[k], d2[k])
    assert "Ñandú" in _textos(rapido["categoria"][:1], d1["categoria"])[0]


def test_con_comillas_va_por_el_camino_seguro_y_entiende_punto_y_coma_y_saltos():
    nombres = ["sku", "producto", "categoria", "subcategoria", "marca", "marca_propia"]
    crudo = ('sku;producto;categoria;subcategoria;marca;marca_propia\n'
             '000123;"TV 32""";ELECTRO;TV;M;Otras marcas\n'
             '7730000000017;"ACEITE; 1 L";ALMACEN;"ACEITES\nY GRASAS";M;Marca propia\n').encode("utf-8")
    d = {"sku": {}, "producto": {}}
    r = lector.leer_parte(crudo, True, nombres, {"sku": "texto", "producto": "texto"}, d)
    assert _textos(r["producto"], d["producto"]) == ['TV 32"', "ACEITE; 1 L"]
    # El cero de adelante y el EAN quedan como texto.
    assert _textos(r["sku"], d["sku"]) == ["000123", "7730000000017"]


def test_el_camino_seguro_no_arma_la_lista_de_todas_las_filas():
    """Basta una comilla en un nombre (una subcategoría «TV 50"») para que la parte entera vaya por el camino
    seguro. Con 150.000 filas, lo que trae una parte, leerla tiene que costar poco más que lo que devuelve: antes
    armaba la lista de todas las filas (unos 80 MB más por parte, y el primer armado quedaba pegado al tope del
    trabajo). Y se cuenta, así el registro dice que se tomó ese camino."""
    import tracemalloc

    filas = [f"{10**9 + i % 20000};2026-{i % 12 + 1:02d};CAT{i % 40};{i * 7 - 50000};{i % 9}.5;{i % 5}"
             for i in range(150_000)]
    filas[7] = '1000000007;2026-08;"TV 50""";-7;7.5;2'
    crudo = _parte(filas)
    del filas
    lentas = [0]
    d = _dics()
    tracemalloc.start()
    try:
        r = lector.leer_parte(crudo, True, CMC, PEDIDAS, d, lentas=lentas)
        _ahora, pico = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert lentas[0] == 1 and len(r["venta"]) == 150_000
    assert pico < 25 * 2**20, f"leer una parte por el camino seguro usó {pico / 2**20:.0f} MB"
    # Y lee lo mismo que antes.
    assert r["venta"][:3].tolist() == [-50000, -49993, -49986] and r["venta"].dtype == np.int64
    assert r["unidades"][1] == 1.5 and r["tickets"][4] == 4
    assert _textos(r["categoria"][6:9], d["categoria"]) == ["CAT6", 'TV 50"', "CAT8"]
    assert _textos(r["mes"][:2], d["mes"]) == ["2026-01", "2026-02"]


def test_una_parte_vacia_o_solo_con_la_cabecera():
    for crudo in (_parte([]), b"", _parte([], cabecera=None)):
        r = lector.leer_parte(crudo, True, CMC, PEDIDAS, _dics())
        assert all(len(v) == 0 for v in r.values())


def test_las_columnas_se_ubican_por_nombre_y_una_agregada_al_final_no_molesta():
    cab = ["id_cliente", "mes", "categoria", "venta", "unidades", "tickets", "clientes", "margen"]
    crudo = _parte(["7;2026-01;ALMACEN;100;1.5;2;9;33", "8;2026-02;BEBIDAS;-5;0;1;1;-2"], cab)
    assert lector.cabecera(crudo) == cab
    d = _dics()
    r = lector.leer_parte(crudo, True, cab, {"venta": "entero", "margen": "entero", "id_cliente": "texto"}, d)
    assert r["venta"].tolist() == [100, -5] and r["margen"].tolist() == [33, -2]
    # Las partes 1 en adelante no traen cabecera: se leen con la de la parte 0.
    r = lector.leer_parte(b"9;2026-03;ALMACEN;7;1;1;0;5\n", False, cab, {"margen": "entero"}, {})
    assert r["margen"].tolist() == [5]


def test_un_mes_raro_se_saltea_y_se_cuenta():
    # Un sku con «|» desarma la clave «sku|mes» del navegador: el mes que queda no es AAAA-MM.
    assert lector.es_mes(b"2026-11") and not lector.es_mes(b"C") and not lector.es_mes(b"2026-13")
    raros = [0]
    cab = ["id_cliente", "categoria", "subcategoria", "meses", "venta", "unidades"]
    crudo = _parte(["1;A;B;2025-01|2025-03;1;1", "2;A;B;2026-02|XX;1;1"], cab)
    r = lector.leer_parte(crudo, True, cab, {"meses": "meses"}, {}, base_mes=2025 * 12, raros=raros)
    assert r["meses"].tolist() == [0b101, 1 << 13]
    assert raros[0] == 1


def test_los_gzip_de_varios_miembros_se_leen_enteros():
    a, b = gzip.compress(b"hola;"), gzip.compress(b"chau\n")
    assert lector.descomprimir(a + b) == b"hola;chau\n"


def test_la_clave_de_un_nombre_es_la_misma_que_en_la_pantalla():
    """La misma lista de casos que frontend/lib/clientes-vip/explicacion.test.ts (claveDeNombre)."""
    casos = json.loads((Path(__file__).resolve().parents[2] / "frontend/lib/clientes-vip/claves.casos.json")
                       .read_text(encoding="utf-8"))
    assert casos and all(clave(entrada) == esperada for entrada, esperada in casos)
