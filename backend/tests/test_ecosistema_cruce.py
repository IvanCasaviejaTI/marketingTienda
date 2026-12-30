"""Ecosistema conectado, etapa 2: el cruce de las acciones del mes con lo que compraron los VIP
(app/services/ecosistema_cruce.py y GET /ecosistema/cruce).

Las de arriba son puras (las secciones de las categorías del archivo, el crecimiento por día, la comparación con su
vara, las acciones agrupadas, el grupo de control, los productos con cambios de precio y la lectura de los cortes); las
de abajo, con la API y una base de verdad (TEST_DATABASE_URL; sin eso se saltean), adentro de una transacción que se
deshace: un marzo de 2031 contra marzo de 2030. Todos los datos son INVENTADOS (ventas, acciones, campañas, precios,
productos y grupos que no existen); ningún dato de un cliente.
"""
from __future__ import annotations

import gzip
import json
import math
import os
from array import array
from bisect import bisect_left
from datetime import date, datetime, timedelta, timezone

import pytest

from app.services import ecosistema_cruce as ec
from app.services import ecosistema_mes as em

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from sqlalchemy import delete, update

    from app.models.calendario import CalendarioBarra
    from app.models.clientes_vip import VipAccionResultado, VipMesDimension, VipResumen
    from app.models.relacion import Relacion
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from test_ecosistema_mes import _sembrar_el_mes, _storage
    from test_tablero_agencia_api import Cliente, _persona, correr

MARZO = date(2031, 3, 1)
DIAS = (31, 31)


@pytest.fixture(autouse=True)
def _sin_lo_guardado():
    em.olvidar()
    ec.olvidar()
    yield
    em.olvidar()
    ec.olvidar()


def _ev(id_, fuente, desde, hasta=None, titulo=None, categorias=(), **x):
    """Un evento con la forma de los de «El mes» (inventado)."""
    return {"id": f"{fuente}:{id_}", "fuente": fuente, "desde": desde, "hasta": hasta or desde, "titulo": titulo or id_,
            "tipo": x.get("tipo", "Tipo"), "categorias": list(categorias), "canales": x.get("canales", []),
            "quien": x.get("quien"), "numeros": x.get("numeros", {}), "descuento": x.get("descuento")}


# ---------------------------------------------------------------------------
# Las categorías del archivo y las secciones de Tienda
# ---------------------------------------------------------------------------

def test_cada_categoria_del_archivo_va_a_su_seccion_de_tienda():
    assert ec.seccion_de_categoria("ALMACEN") == "Almacén"
    assert ec.seccion_de_categoria("BEBIDAS CON ALCOHOL") == ec.seccion_de_categoria("Bebidas sin alcohol") == "Bebidas"
    assert ec.seccion_de_categoria("FRUTAS Y VERDURAS") == ec.seccion_de_categoria("FRESCOS") == "Frescos"
    assert ec.seccion_de_categoria("PERFUMERÍA") == ec.seccion_de_categoria("SALUD") == "Perfumería"
    assert ec.seccion_de_categoria("ELECTRO HOGAR") == ec.seccion_de_categoria("TECNOLOGIA") == "Electro y Tecnología"
    assert ec.seccion_de_categoria("MASCOTAS") == ec.seccion_de_categoria("BAZAR") == "Hogar y Tiempo Libre"
    assert ec.seccion_de_categoria("DEPORTES & FITNESS") == "Deportes y Fitness"
    assert ec.seccion_de_categoria("LIBRERIA Y PAPELERIA") == "Papelería"
    # Una que no está en la tabla: la que se llama igual o la única que nombra con palabras claras.
    assert ec.seccion_de_categoria("Congelados") == "Congelados"
    assert ec.seccion_de_categoria("VINOS Y ESPUMANTES") == "Bebidas"
    # Las que no son productos o no tienen una sección clara: ninguna.
    for c in ("ENVIOS", "PROMOCIÓN-PUNTOS", "Sin categoría", "No definido", "CANASTAS Y BOLSAS", "INSUMOS Y GASTOS",
              "EVENTOS", "BOUTIQUE", "", None):
        assert ec.seccion_de_categoria(c) is None, c


def test_las_secciones_de_un_evento_sin_general_ni_repetidas():
    assert ec.secciones_del_evento({"categorias": ["Bebidas", "Bebidas > Refrescos", "Frescos"]}) == ["Bebidas", "Frescos"]
    assert ec.secciones_del_evento({"categorias": ["General"]}) == []
    assert ec.secciones_del_evento({"categorias": []}) == []


def test_las_que_no_son_productos_y_las_reclasificadas_quedan_fuera():
    ahora = {"ALMACEN": 100, "PERFUMERIA": 90, "SALUD": 1, "ENVIOS": 5, "NUEVA COSA DE LIMPIEZA": 50}
    antes = {"ALMACEN": 100, "PERFUMERIA": 100, "SALUD": 80, "ENVIOS": 5}
    de_seccion, fuera, reclasificadas = ec.separar_categorias(ahora, antes, DIAS)
    assert de_seccion == {"Almacén": ["ALMACEN"], "Perfumería": ["PERFUMERIA"]}
    assert fuera == ["ENVIOS"]
    # SALUD casi desaparece (−98,8 %) y la de limpieza no estaba el año anterior: cambios del archivo, no de compra.
    assert reclasificadas == ["NUEVA COSA DE LIMPIEZA", "SALUD"]
    assert ec.por_seccion(ahora, de_seccion) == {"Almacén": 100, "Perfumería": 90}


# ---------------------------------------------------------------------------
# Las cuentas
# ---------------------------------------------------------------------------

def test_el_crecimiento_es_por_dia():
    assert ec.crecimiento(110, 100, DIAS) == pytest.approx(10)
    # Febrero bisiesto contra uno de 28 días: la misma venta por día es 0 %, no +3,6 %.
    assert ec.crecimiento(2900, 2800, (29, 28)) == pytest.approx(0)
    assert ec.crecimiento(100, 0, DIAS) is None


def test_el_desvio_esta_pesado_por_la_venta():
    ahora, antes = {"a": 110, "b": 90, "c": 300}, {"a": 100, "b": 100, "c": 300}
    # +10, −10 y 0 con pesos 100, 100 y 300: media 0, varianza (100·100 + 100·100) / 500 = 40.
    assert ec.desvio(["a", "b", "c"], ahora, antes, DIAS) == pytest.approx(math.sqrt(40))
    assert ec.desvio(["a", "b"], ahora, antes, DIAS) is None   # con menos de 3, no hay desvío


def test_comparar_dice_arriba_abajo_parejo_o_sin_datos():
    antes = {"Frescos": 1000, "Almacén": 1000, "Limpieza": 500, "Congelados": 200}
    # Los de comparación se separan poco (±2): la vara es la mínima de 3 puntos.
    ahora = {"Frescos": 1100, "Almacén": 1000, "Limpieza": 510, "Congelados": 196}
    x = ec.comparar(["Frescos"], ["Almacén", "Limpieza", "Congelados"], ahora, antes, DIAS)
    assert x["con"] == {"n": 1, "venta": 1100, "venta_antes": 1000, "crecimiento": 10.0}
    assert x["sin"]["crecimiento"] == 0.4   # 1706 / 1700, a un decimal
    assert x["diferencia"] == pytest.approx(9.6, abs=0.1) and x["veredicto"] == "arriba"
    assert x["umbral"] == ec.UMBRAL_MINIMO and x["umbral_por"] == "desvio"
    # Los pesos: lo vendido contra lo que habría vendido creciendo como las otras (1706 / 1700).
    assert x["pesos"] == round(1100 - 1000 * (1 + 6 / 1700))
    # Abajo y parejo.
    assert ec.comparar(["Frescos"], ["Almacén", "Limpieza", "Congelados"], {**ahora, "Frescos": 900}, antes,
                       DIAS)["veredicto"] == "abajo"
    assert ec.comparar(["Frescos"], ["Almacén", "Limpieza", "Congelados"], {**ahora, "Frescos": 1020}, antes,
                       DIAS)["veredicto"] == "parejo"
    # Con menos de 3 para comparar, la vara es fija (5 puntos): +4 queda parejo.
    y = ec.comparar(["Frescos"], ["Almacén"], {"Frescos": 1040, "Almacén": 1000}, antes, DIAS)
    assert (y["umbral"], y["umbral_por"], y["veredicto"]) == (ec.UMBRAL_SIN_DESVIO, "fijo", "parejo")
    # Si los de la comparación se separan mucho entre sí, la vara crece con ellos.
    z = ec.comparar(["Frescos"], ["Almacén", "Limpieza", "Congelados"],
                    {"Frescos": 1100, "Almacén": 1150, "Limpieza": 400, "Congelados": 230}, antes, DIAS)
    assert z["umbral"] > 10 and z["veredicto"] == "parejo"
    # Sin venta el año anterior en alguno de los dos grupos: sin datos.
    assert ec.comparar(["Nuevo"], ["Almacén"], {"Nuevo": 5, "Almacén": 1}, antes, DIAS)["veredicto"] == "sin_datos"


# ---------------------------------------------------------------------------
# Las acciones agrupadas
# ---------------------------------------------------------------------------

def test_las_acciones_del_mes_quedan_agrupadas_para_cruzar():
    eventos = [
        _ev("a", "calendario", "2031-03-04", titulo="FyV 30%", categorias=["Frescos"], descuento="30%"),
        _ev("b", "calendario", "2031-03-11", titulo="FYV 30%", categorias=["Frescos"], descuento="30%"),
        _ev("c", "calendario", "2031-03-05", "2031-03-08", titulo="Mailing general"),
        _ev("d", "calendario", "2031-03-12", titulo="Toda la tienda 10%", categorias=["General"]),
        _ev("disco", "competencia", "2031-03-01", "2031-03-09", titulo="Bebidas y limpieza", quien="Disco",
            categorias=["Bebidas", "Bebidas > Refrescos", "Limpieza"], numeros={"fuerza": {"nivel": "fuerte", "puntos": 9}}),
        _ev("geant", "competencia", "2031-03-02", titulo="Limpieza 20%", quien="Géant", categorias=["Limpieza"],
            numeros={"fuerza": {"nivel": "suave", "puntos": 1}}),
        _ev("2031-03-03", "precios", "2031-03-03", categorias=["Bebidas"]),
        _ev("7", "vip", "2031-03-10", "2031-03-20", titulo="Para los de riesgo", numeros={"estado": "esperando"}),
    ]
    con, sin = ec.grupos_de_acciones(eventos)
    por_id = {f["id"]: f for f in con}
    # La misma acción del Calendario que se repite va en una fila, con sus días.
    fyv = por_id["calendario:a"]
    assert (fyv["eventos"], fyv["dias"], fyv["desde"], fyv["hasta"]) == (2, 2, "2031-03-04", "2031-03-11")
    assert fyv["secciones"] == ["Frescos"] and fyv["lado"] == "nuestras" and fyv["descuento"] == "30%"
    # La competencia, por sección (la campaña de dos secciones va en las dos), las más fuertes primero.
    limpieza = por_id["competencia:limpieza"]
    assert (limpieza["eventos"], limpieza["cadenas"], limpieza["fuertes"]) == (2, ["Disco", "Géant"], 1)
    assert [m["quien"] for m in limpieza["muestra"]] == ["Disco", "Géant"] and limpieza["lado"] == "competencia"
    assert por_id["competencia:bebidas"]["eventos"] == 1
    # Una acción de Clientes VIP va sola, aunque no nombre una sección (puede tener grupo de control).
    assert por_id["vip:7"]["secciones"] == [] and por_id["vip:7"]["lado"] == "nuestras"
    # Los precios no van acá; un mailing y «toda la tienda» van aparte (sin sección).
    assert not any(f["fuente"] == "precios" for f in con + sin)
    assert [f["titulo"] for f in sin] == ["Mailing general", "Toda la tienda 10%"]


# ---------------------------------------------------------------------------
# El grupo de control
# ---------------------------------------------------------------------------

def _medida(veredicto="rindio", recibieron=400, control=100):
    return {"mes": "2031-04", "recibieron": recibieron, "control": control,
            "venta": {"veredicto": veredicto, "diferencia": 120.5, "desde": 10.0, "hasta": 231.0, "chico": False,
                      "total": {"total": 96400, "desde": 8000, "hasta": 184800}}}


def test_el_resultado_contra_el_grupo_de_control():
    c = ec.del_control(_medida())
    assert c == {"veredicto": "arriba", "mes": "2031-04", "recibieron": 400, "control": 100, "sin_montos": False,
                 "chico": False, "diferencia": 120.5, "desde": 10.0, "hasta": 231.0, "total": 96400}
    assert ec.del_control(_medida("menos"))["veredicto"] == "abajo"
    assert ec.del_control(_medida("sin_efecto"))["veredicto"] == "parejo"
    assert ec.del_control(_medida("muy_chico"))["veredicto"] == "sin_datos"
    # Un lado con menos de 10: sin montos (como con Valentina).
    chico = ec.del_control(_medida(control=8))
    assert chico["sin_montos"] and chico["diferencia"] is None and chico["total"] is None
    assert ec.del_control({}) is None and ec.del_control(None) is None


# ---------------------------------------------------------------------------
# El cruce del mes
# ---------------------------------------------------------------------------

AHORA = {"FRESCOS": 1300, "ALMACEN": 1000, "LIMPIEZA": 400, "BEBIDAS CON ALCOHOL": 300, "PERFUMERIA": 200,
         "CONGELADOS": 210, "ENVIOS": 5, "SALUD": 1}
ANTES = {"FRESCOS": 1000, "ALMACEN": 1000, "LIMPIEZA": 500, "BEBIDAS CON ALCOHOL": 300, "PERFUMERIA": 200,
         "CONGELADOS": 200, "ENVIOS": 5, "SALUD": 100}


def _eventos_de_marzo():
    return [
        _ev("a", "calendario", "2031-03-04", titulo="FyV 30%", categorias=["Frescos"], descuento="30%"),
        _ev("b", "calendario", "2031-03-11", titulo="FyV 30%", categorias=["Frescos"], descuento="30%"),
        _ev("c", "calendario", "2031-03-05", "2031-03-08", titulo="Mailing general"),
        _ev("geant", "competencia", "2031-03-01", "2031-03-09", titulo="Limpieza 30%", quien="Géant",
            categorias=["Limpieza"], numeros={"fuerza": {"nivel": "fuerte", "puntos": 5}}),
        _ev("7", "vip", "2031-03-10", "2031-03-20", titulo="Vinos para los de riesgo", categorias=["Bebidas"],
            numeros={"estado": "medida", "recibieron": 400, "control": 100}),
    ]


def test_el_cruce_de_un_mes_inventado():
    r = ec.cruzar(mes=MARZO, eventos=_eventos_de_marzo(), ahora=AHORA, antes=ANTES, controles={"vip:7": _medida()},
                  eventos_antes=[_ev("x", "calendario", "2030-03-02", titulo="Carnes 20%", categorias=["Frescos"])])
    assert (r["mes"], r["anterior"], r["dias"]) == ("2031-03", "2030-03", [31, 31])
    por_id = {f["id"]: f for f in r["acciones"]}
    # FyV: Frescos creció 30 % contra −4,7 % de las secciones sin acciones nuestras: la movió.
    fyv = por_id["calendario:a"]
    assert fyv["veredicto"] == "arriba" and fyv["por"] == "categorias" and fyv["categorias"] == ["FRESCOS"]
    x = fyv["comparacion"]
    assert (x["con"]["crecimiento"], x["sin"]["crecimiento"], x["diferencia"]) == (30.0, -4.7, 34.7)
    assert x["contra"] == "sin_accion" and x["secciones_contra"] == ["Almacén", "Congelados", "Limpieza", "Perfumería"]
    assert fyv["antes_tambien"] == 1 and fyv["comparte_con"] == 0
    assert fyv["de_donde"] == ("Venta VIP de Frescos en marzo 2031 contra marzo 2030 (+30,0 %), comparada con las "
                               "secciones sin acciones de ese lado (−4,7 %): +34,7 puntos, +$ 347 contra lo esperado.")
    # La acción VIP medida: manda su grupo de control (aunque sus categorías den parejo).
    vip = por_id["vip:7"]
    assert vip["por"] == "control" and vip["veredicto"] == "arriba" and vip["comparacion"]["veredicto"] == "parejo"
    assert vip["de_donde"].startswith("Los 400 clientes que la recibieron contra los 100 de su grupo de control")
    # La competencia en Limpieza: los VIP compraron menos ahí que en las secciones sin campañas.
    limpieza = por_id["competencia:limpieza"]
    assert limpieza["veredicto"] == "abajo" and limpieza["comparacion"]["diferencia"] < 0
    # El orden: arriba, abajo, parejo, sin datos.
    assert [f["veredicto"] for f in r["acciones"]] == ["arriba", "arriba", "abajo"]
    # El mailing no nombra una sección: va aparte, sin número.
    assert [f["titulo"] for f in r["sin_categoria"]] == ["Mailing general"]
    assert r["sin_categoria"][0]["comparacion"] is None
    # El total, las secciones y lo que queda fuera (ENVIOS no es producto; SALUD casi desaparece).
    assert r["total"]["venta"] == sum(AHORA.values()) and r["total"]["venta_antes"] == sum(ANTES.values())
    frescos = next(s for s in r["secciones"] if s["seccion"] == "Frescos")
    assert frescos == {"seccion": "Frescos", "categorias": ["FRESCOS"], "venta": 1300, "venta_antes": 1000,
                       "crecimiento": 30.0, "nuestras": ["FyV 30%"], "competencia": 0}
    assert r["fuera"] == {"categorias": ["ENVIOS"], "parte": round(100 * 5 / sum(ANTES.values()), 1),
                          "reclasificadas": ["SALUD"], "parte_reclasificadas": round(100 * 100 / sum(ANTES.values()), 1)}
    # Etapa 3: cuántas hubo de cada cosa (FyV cuenta una vez) y la del año anterior, que este año no se repitió.
    assert r["cuantas"] == {"calendario": 2, "vip": 1, "competencia": 1, "secciones_competencia": 1}
    assert [(a["titulo"], a["secciones"], a["se_repitio"], a["este_anio_en_sus_secciones"]) for a in r["anio_anterior"]] == [
        ("Carnes 20%", ["Frescos"], False, ["FyV 30%"])]
    # Nada de ids internos ni de clientes.
    assert "ids" not in json.dumps(r) and "id_cliente" not in json.dumps(r)


def test_contra_el_resto_si_las_secciones_sin_accion_pesan_poco():
    # Acciones nuestras en todo menos Congelados (que pesa poco): se compara contra el resto.
    eventos = [_ev(s, "calendario", "2031-03-04", titulo=f"Promo {s}", categorias=[s])
               for s in ("Frescos", "Almacén", "Limpieza", "Bebidas", "Perfumería")]
    r = ec.cruzar(mes=MARZO, eventos=eventos, ahora=AHORA, antes=ANTES)
    frescos = next(f for f in r["acciones"] if f["titulo"] == "Promo Frescos")
    assert frescos["comparacion"]["contra"] == "resto"
    assert frescos["comparacion"]["secciones_contra"] == ["Almacén", "Bebidas", "Congelados", "Limpieza", "Perfumería"]
    assert "el resto de las secciones" in frescos["de_donde"]


def test_dos_acciones_de_la_misma_seccion_lo_dicen():
    eventos = [_ev("a", "calendario", "2031-03-04", titulo="FyV 30%", categorias=["Frescos"]),
               _ev("b", "calendario", "2031-03-06", titulo="Carnes 20%", categorias=["Frescos"])]
    r = ec.cruzar(mes=MARZO, eventos=eventos, ahora=AHORA, antes=ANTES)
    assert [f["comparte_con"] for f in r["acciones"]] == [1, 1]
    assert r["acciones"][0]["comparacion"]["diferencia"] == r["acciones"][1]["comparacion"]["diferencia"]


def test_una_accion_vip_sin_medir_ni_seccion_queda_sin_datos():
    eventos = [_ev("9", "vip", "2031-03-10", titulo="Para los de riesgo", numeros={"estado": "esperando"})]
    r = ec.cruzar(mes=MARZO, eventos=eventos, ahora=AHORA, antes=ANTES)
    assert [(f["id"], f["veredicto"], f["por"], f["de_donde"]) for f in r["acciones"]] == [("vip:9", "sin_datos", None, None)]


def test_sin_la_venta_de_alguno_de_los_dos_meses_lo_dice():
    r = ec.no_disponible(MARZO, MARZO, ["vip"])
    assert (r["disponible"], r["falta"], r["fuentes"]) == (False, {"que": "mes", "mes": "2031-03"}, ["vip"])
    assert r["motivo"] == "Todavía no está cargada la venta VIP de marzo 2031."
    r = ec.no_disponible(MARZO, date(2030, 3, 1), [])
    assert r["falta"] == {"que": "anterior", "mes": "2030-03"} and r["motivo"].startswith("No está cargada la venta VIP de marzo 2030")
    assert r["aproximacion"] == ec.APROXIMACION


# ---------------------------------------------------------------------------
# Los productos con cambios de precio de la competencia
# ---------------------------------------------------------------------------

def test_el_grupo_de_un_producto_por_sus_cambios():
    assert ec.grupo_de_cambio(0, 2) == "bajo"
    assert ec.grupo_de_cambio(3, 1) == "subio"
    assert ec.grupo_de_cambio(1, 1) is None


def test_los_productos_con_cambios_de_precio_contra_los_que_no_cambiaron():
    cambios = {"1": (0, 2), "2": (0, 1), "3": (2, 0), "4": (1, 1), "9": (0, 3)}
    seguidos = {"1", "2", "3", "4", "5", "6", "7", "8"}
    ahora = {"1": 80, "2": 85, "3": 100, "4": 50, "5": 100, "6": 104, "7": 96, "8": 100, "9": 10}
    antes = {"1": 100, "2": 100, "3": 100, "4": 50, "5": 100, "6": 100, "7": 100, "8": 0, "9": 20}
    r = ec.cruzar_productos(mes=MARZO, cambios=cambios, seguidos=seguidos, ahora=ahora, antes=antes)
    assert (r["seguidos"], r["con_cambio"], r["sin_cambio"]) == (8, 5, 3)   # el 8 no se compró el año anterior
    bajo, subio = r["grupos"]
    assert (bajo["grupo"], bajo["con_cambio"]) == ("bajo", 3)
    assert bajo["comparacion"]["con"] == {"n": 3, "venta": 175, "venta_antes": 220, "crecimiento": -20.5}
    assert bajo["comparacion"]["sin"]["crecimiento"] == 0.0 and bajo["veredicto"] == "abajo"
    assert (subio["grupo"], subio["con_cambio"], subio["veredicto"]) == ("subio", 1, "parejo")
    # Sin productos de un grupo comprados los dos meses: sin comparación.
    r = ec.cruzar_productos(mes=MARZO, cambios={"3": (2, 0)}, seguidos={"3", "5"}, ahora={"5": 1}, antes={"5": 1})
    assert [g["veredicto"] for g in r["grupos"]] == ["sin_datos", "sin_datos"]


def _corte(articulos: dict[int, tuple[int, int, float, int]], ranuras: int) -> bytes:
    """Un corte de vip_resumen en su formato (vip_resumenes/lectura.py): código → (venta, compras, unidades, ranura)."""
    filas = sorted(articulos.items(), key=lambda kv: (kv[1][3], kv[0]))
    ranura = [x[3] for _, x in filas]
    comienzos = [bisect_left(ranura, s) for s in range(ranuras + 1)]
    primeros = set(comienzos)
    cods = [c for c, _ in filas]
    delta = [c if i in primeros else c - cods[i - 1] for i, c in enumerate(cods)]
    a = array("i", [1, ranuras, len(filas), 0, *comienzos, *delta, *(x[0] for _, x in filas),
                    *(x[1] for _, x in filas), *(round(x[2] * 100) for _, x in filas)])
    return gzip.compress(a.tobytes())


def _catalogo(filas) -> bytes:
    return gzip.compress(json.dumps(filas).encode())


def test_la_venta_de_los_skus_sale_de_los_cortes_y_los_catalogos():
    marzo = _corte({0: (500, 5, 5.0, 0), 1: (300, 3, 3.0, 0), 2: (70, 1, 1.0, 1), 5: (40, 1, 1.0, 1)}, 3)
    antes = _corte({0: (400, 4, 4.0, 0), 2: (100, 2, 2.0, 1)}, 3)
    catalogos = [_catalogo([[0, "000101", "Refresco inventado", "Marca X", "No"], [1, "202", "Galleta inventada", "", "No"]]),
                 _catalogo([[2, "303", "Yerba inventada", "", "Sí"], [5, "101", "El mismo con otro código", "", "No"]]),
                 b"no es un gzip"]
    venta = ec.venta_de_skus({"2031-03": marzo, "2030-03": antes, "2029-03": None}, catalogos, {"101", "303"})
    # El 000101 y el 101 son el mismo SKU (normalizado); el 202 no se pidió.
    assert venta == {"2031-03": {"101": 540, "303": 70}, "2030-03": {"101": 400, "303": 100}, "2029-03": {}}


# ---------------------------------------------------------------------------
# La ruta
# ---------------------------------------------------------------------------

def test_la_ruta_del_cruce_pide_clientes_vip_view():
    from fastapi.routing import APIRoute

    from app.main import app

    encontradas = []

    def recorrer(rs):
        for r in rs:
            if isinstance(r, APIRoute):
                if r.path.endswith("/ecosistema/cruce"):
                    encontradas.append(r)
            elif getattr(r, "original_router", None) is not None:
                recorrer(r.original_router.routes)
            elif getattr(r, "routes", None):
                recorrer(r.routes)

    recorrer(app.routes)
    assert len(encontradas) == 1 and encontradas[0].methods == {"GET"}
    pedidos = set()
    for dep in encontradas[0].dependant.dependencies:
        for celda in getattr(dep.call, "__closure__", None) or ():
            if isinstance(celda.cell_contents, str):
                pedidos.add(celda.cell_contents)
    assert pedidos == {"clientes_vip.view"}


# ---------------------------------------------------------------------------
# Con la API y una base de verdad
# ---------------------------------------------------------------------------

VENTAS = {
    # categoría → (marzo de 2031, marzo de 2030), inventadas
    "FRESCOS": (1300, 1000), "ALMACEN": (1000, 1000), "LIMPIEZA": (400, 500), "BEBIDAS CON ALCOHOL": (300, 300),
    "PERFUMERIA": (200, 200), "CONGELADOS": (210, 200), "ENVIOS": (5, 5),
}


async def _sembrar_el_cruce(d, sufijo, accion_id):
    """Lo de Clientes VIP de marzo de 2031 y de 2030 (la venta por categoría, la medición de la acción y los productos)
    y dos productos más en la lista de la etapa 1: el 202 (Disco le baja el precio) y el 303 (no cambia)."""
    async with d.Sesion() as s:
        await s.execute(delete(VipMesDimension).where(VipMesDimension.mes.in_([MARZO, date(2030, 3, 1)])))
        await s.execute(delete(VipResumen).where(VipResumen.bloque.in_(["diccionario", "articulos", "catalogo"])))
        for cat, (v1, v0) in VENTAS.items():
            for mes, v in ((MARZO, v1), (date(2030, 3, 1), v0)):
                s.add(VipMesDimension(mes=mes, dimension="categoria", valor=cat, venta=v, margen=0, unidades=0,
                                      tickets=0, clientes=0))
        await s.execute(update(VipAccionResultado).where(VipAccionResultado.accion_id == accion_id)
                        .values(datos=_medida()))
        s.add(CalendarioBarra(id=f"br-cruce-antes-{sufijo}", mundo="tienda_inglesa", seccion="comercial",
                              banda="ESPECIALES", nombre=f"Carnes 20% {sufijo}", desde=date(2030, 3, 5),
                              hasta=date(2030, 3, 6)))
        lista = (await s.execute(
            Watchlist.__table__.select().where(Watchlist.nombre == f"Relacionada {sufijo}"))).first()
        uy = timezone(timedelta(hours=-3))
        for sku, precios in (("202", (100, 90, 80)), ("303", (50, 50))):
            rel = Relacion(watchlist_id=lista.id, ti_sku=sku, ti_nombre=f"Producto {sku} (inventado)")
            s.add(rel)
            await s.flush()
            item = WatchlistItem(watchlist_id=lista.id, tienda="Disco", sku=f"d-{sku}", nombre=f"Producto {sku} Disco",
                                 termino_busqueda="x", url=f"https://disco.example/{sku}", precio_actual=precios[-1],
                                 moneda="$", relacion_id=rel.id)
            s.add(item)
            await s.flush()
            for i, p in enumerate(precios):
                s.add(WatchlistPrecioHistorial(watchlist_item_id=item.id, precio=p, moneda="$",
                                               checked_at=datetime(2031, 3, 2 + i, 10, tzinfo=uy)))
        # Los productos de los VIP: el 202 (le bajaron el precio) vende menos; el 101 (subió y bajó) y el 303, igual.
        cortes = {"articulos:2031-03": _corte({0: (500, 5, 5.0, 0), 1: (300, 3, 3.0, 0), 2: (1000, 9, 9.0, 1)}, 2),
                  "articulos:2030-03": _corte({0: (500, 5, 5.0, 0), 1: (500, 5, 5.0, 0), 2: (1000, 9, 9.0, 1)}, 2)}
        filas = {"diccionario": (None, "diccionario", gzip.compress(b"{}")), **{
            k: (date.fromisoformat(k.split(":")[1] + "-01"), "articulos", v) for k, v in cortes.items()},
            "catalogo:BEBIDAS": (None, "catalogo", _catalogo([[0, "101", "Refresco", "", "No"], [1, "202", "Otro", "", "No"]])),
            "catalogo:ALMACEN": (None, "catalogo", _catalogo([[2, "303", "Yerba", "", "No"]]))}
        for clave, (mes, bloque, datos) in filas.items():
            s.add(VipResumen(clave=clave, mes=mes, bloque=bloque, datos=datos, huella="h" * 16, version=1,
                             bytes=len(datos)))
        await s.commit()


@_con_base
def test_el_cruce_con_la_base_y_quien_lo_ve(monkeypatch, tmp_path):
    _storage(monkeypatch, tmp_path)

    async def catalogo():
        return {"101": "Bebidas > Refrescos"}.get
    monkeypatch.setattr(em, "_seccion_de_sku", catalogo)

    async def prueba(d):
        sufijo = d.sufijo
        d.dueno = await _persona(d, "Dueno Del Cruce", permisos=("calendario.view", "mi_competencia.view",
                                                                 "precios.listas", "clientes_vip.view"))
        accion_id = await _sembrar_el_mes(d, sufijo)
        await _sembrar_el_cruce(d, sufijo, accion_id)
        todo = Cliente(d.http, d.dueno)
        r = await todo.get("/ecosistema/cruce", params={"mes": "2031-03"})
        assert r.status_code == 200, r.text
        c = r.json()
        assert (c["mes"], c["anterior"], c["disponible"]) == ("2031-03", "2030-03", True)
        assert c["fuentes"] == ["calendario", "competencia", "precios", "vip"] and c["fuentes_con_error"] == []
        assert c["aproximacion"] == ec.APROXIMACION and c["regla"] == ec.REGLA
        por_id = {f["id"]: f for f in c["acciones"]}
        # El aniversario (FyV → Frescos) movió la compra de los VIP; el año anterior hubo «Carnes 20%» en Frescos.
        aniversario = por_id[f"calendario:br-eco-1-{sufijo}"]
        assert aniversario["veredicto"] == "arriba" and aniversario["comparacion"]["con"]["crecimiento"] == 30.0
        assert aniversario["antes_tambien"] == 1 and aniversario["categorias"] == ["FRESCOS"]
        # La acción VIP medida: manda su grupo de control.
        vip = por_id[f"vip:{accion_id}"]
        assert vip["por"] == "control" and vip["veredicto"] == "arriba" and vip["control"]["diferencia"] == 120.5
        # La competencia en Limpieza (la corrección de Valentina) y en Bebidas.
        assert por_id["competencia:limpieza"]["veredicto"] == "abajo"
        assert por_id["competencia:bebidas"]["comparacion"]["secciones_con"] == ["Bebidas"]
        # El mailing de vinos no nombra una sección (es un mailing): aparte.
        assert [f["id"] for f in c["sin_categoria"]] == [f"calendario:br-eco-2-{sufijo}"]
        assert c["fuera"]["categorias"] == ["ENVIOS"]
        # Los productos: al 202 Disco le bajó el precio y los VIP compraron menos; el 101 subió y bajó (no cuenta).
        p = c["productos"]
        assert p["disponible"] and (p["seguidos"], p["con_cambio"], p["sin_cambio"]) == (3, 2, 1)
        bajo = next(g for g in p["grupos"] if g["grupo"] == "bajo")
        assert bajo["comparacion"]["con"]["crecimiento"] == -40.0 and bajo["veredicto"] == "abajo"
        assert "inventada" not in r.text and "id_cliente" not in r.text
        # Etapa 3: las frases, con su número y de dónde sale (la primera dice cuántas acciones hubo).
        assert c["frases"][0]["tipo"] == "el_mes" and c["frases"][0]["texto"].startswith("En marzo 2031 hubo ")
        assert all(f["de_donde"] for f in c["frases"]) and any(f["tipo"] == "seccion" for f in c["frases"])

        # Solo con Clientes VIP: se cruzan solo sus acciones (ni Calendario, ni competencia, ni productos).
        solo_vip = Cliente(d.http, await _persona(d, "Solo Fidelidad Cruce", permisos=("clientes_vip.view",)))
        r = await solo_vip.get("/ecosistema/cruce", params={"mes": "2031-03"})
        assert r.status_code == 200 and r.json()["fuentes"] == ["vip"]
        assert {f["fuente"] for f in r.json()["acciones"]} == {"vip"} and r.json()["productos"] is None
        # Sin clientes_vip.view: 403, aunque vea todo lo demás.
        sin_vip = Cliente(d.http, await _persona(d, "Comercial Sin Cruce", permisos=("calendario.view", "precios.listas")))
        assert (await sin_vip.get("/ecosistema/cruce", params={"mes": "2031-03"})).status_code == 403
        # Un mes sin la venta VIP cargada, o sin la del año anterior: lo dice.
        r = await todo.get("/ecosistema/cruce", params={"mes": "2031-04"})
        assert r.json()["disponible"] is False and "abril 2031" in r.json()["motivo"]
        assert r.json()["falta"] == {"que": "mes", "mes": "2031-04"}
        assert [(f["tipo"], f["texto"]) for f in r.json()["frases"]] == [("sin_datos", r.json()["motivo"])]
        r = await todo.get("/ecosistema/cruce", params={"mes": "2030-03"})
        assert r.json()["disponible"] is False and "marzo 2029" in r.json()["motivo"]
        assert r.json()["falta"] == {"que": "anterior", "mes": "2029-03"}
        assert (await todo.get("/ecosistema/cruce", params={"mes": "2031-13"})).status_code == 422
    correr(prueba)
