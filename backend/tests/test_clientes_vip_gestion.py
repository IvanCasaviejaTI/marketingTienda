"""El informe de gestión de Clientes VIP (etapa 1, 20/12/2026).

Emilia pidió la pantalla como un informe mensual para la gerencia (¿cómo nos
fue?, ¿qué lo explica?, ¿qué podemos hacer?) y Carolina, el glosario, el panel
de calidad de los datos y que la ficha explique el riesgo. Lo puro (LMDI, los
aportes, los grupos, el grupo de control, la calidad) corre siempre; el
endpoint con la base, con TEST_DATABASE_URL, como test_clientes_vip.py. Todos
los datos son inventados.
"""
import os
from datetime import date

import pytest

from app.services import clientes_vip as vip
from app.services import clientes_vip_gestion as g

URL = os.environ.get("TEST_DATABASE_URL")
NOV = date(2026, 11, 1)


# ---------------------------------------------------------------------------
# LMDI: clientes activos × compras por cliente × gasto por compra
# ---------------------------------------------------------------------------

def test_los_tres_efectos_suman_la_variacion_al_peso():
    d = g.lmdi((9_474, 44_812, 209_562_956), (9_665, 53_641.5, 229_719_072.4))
    assert d["total"] == d["venta"] - d["venta_antes"] == 209_562_956 - 229_719_072
    assert sum(f["efecto"] for f in d["factores"]) == d["total"]
    assert [f["factor"] for f in d["factores"]] == ["clientes", "compras_por_cliente", "gasto_por_compra"]
    clientes, compras, gasto = d["factores"]
    assert clientes["efecto"] < 0 and compras["efecto"] < 0 and gasto["efecto"] > 0
    assert clientes["ahora"] == 9_474 and clientes["antes"] == 9_665 and clientes["variacion"] == -2.0
    # Los puntos de los tres suman la variación de la venta (con el redondeo de cada uno).
    assert sum(f["puntos"] for f in d["factores"]) == pytest.approx(d["variacion"], abs=0.05)


def test_lmdi_exacto_con_un_solo_factor_que_cambia():
    # Mismos clientes y mismas compras: toda la variación es gasto por compra.
    d = g.lmdi((100, 400, 1_100_000), (100, 400, 1_000_000))
    assert [f["efecto"] for f in d["factores"]] == [0, 0, 100_000]
    # Cada cliente compra igual pero hay el doble de clientes: todo es «clientes».
    d = g.lmdi((200, 800, 2_000_000), (100, 400, 1_000_000))
    assert [f["efecto"] for f in d["factores"]] == [1_000_000, 0, 0]


def test_sin_venta_o_sin_clientes_no_hay_descomposicion():
    assert g.lmdi((0, 0, 0), (10, 20, 1_000)) is None
    assert g.lmdi((10, 20, 1_000), (10, 0, 1_000)) is None


def test_la_variacion_compara_contra_algo_positivo():
    assert g.variacion(110, 100) == 10.0
    assert g.variacion(90, 100) == -10.0
    assert g.variacion(5, 0) is None and g.variacion(5, None) is None and g.variacion(None, 5) is None


def test_febrero_bisiesto_se_compara_por_dia():
    # 29.000 en 29 días contra 28.000 en 28 días: la misma venta por día.
    factor = g.dias_del_mes(date(2025, 2, 1)) / g.dias_del_mes(date(2024, 2, 1))
    assert factor == pytest.approx(28 / 29)
    filas = g.aportes({"Centro": (28_000, 29_000, 10)}, base=29_000 * factor, factor=factor)
    assert filas[0]["venta_antes"] == 28_000 and filas[0]["diferencia"] == 0 and filas[0]["variacion"] == 0.0


# ---------------------------------------------------------------------------
# Dónde se perdió la venta
# ---------------------------------------------------------------------------

def test_los_aportes_en_puntos_suman_la_variacion_total():
    filas = {"Costa": (12_000, 28_000, 2), "Centro": (10_000, 10_000, 1), "Pocitos": (5_000, 0, 1)}
    a = g.aportes(filas, base=38_000)
    assert [x["valor"] for x in a] == ["Costa", "Centro", "Pocitos"]  # de la que más restó a la que más sumó
    assert [x["diferencia"] for x in a] == [-16_000, 0, 5_000]
    assert a[0]["puntos"] == -42.11 and a[2]["puntos"] == 13.16
    assert sum(x["puntos"] for x in a) == pytest.approx(100 * (27_000 / 38_000 - 1), abs=0.01)
    assert a[2]["variacion"] is None  # no había venta el año anterior: no hay porcentaje


# ---------------------------------------------------------------------------
# Grupos para accionar
# ---------------------------------------------------------------------------

CATEGORIAS = ["ALMACEN", "BEBIDAS", "BEBIDAS CON ALCOHOL", "PERFUMERÍA", "Frutas y verduras"]


def test_lo_que_dejo_un_cliente_se_lee_con_el_nombre_de_los_datos():
    assert g.categorias_dejadas("ALMACEN", CATEGORIAS) == ["ALMACEN"]
    # Sin mirar tildes ni mayúsculas; lo que va entre paréntesis no cuenta.
    assert g.categorias_dejadas("Perfumeria (agosto), almacén", CATEGORIAS) == ["PERFUMERÍA", "ALMACEN"]
    # La más larga gana: «bebidas con alcohol» no es también «bebidas».
    assert g.categorias_dejadas("Dejó Bebidas con alcohol", CATEGORIAS) == ["BEBIDAS CON ALCOHOL"]
    assert g.categorias_dejadas("bebidas y bebidas con alcohol", CATEGORIAS) == ["BEBIDAS", "BEBIDAS CON ALCOHOL"]
    # «y» adentro del nombre de una categoría conocida no la parte.
    assert g.categorias_dejadas("frutas y verduras", CATEGORIAS) == ["Frutas y verduras"]
    # Con el verbo y el cuándo, que no cambian la categoría.
    assert g.categorias_dejadas("Dejó de comprar Perfumería en agosto", CATEGORIAS) == ["PERFUMERÍA"]
    assert g.categorias_dejadas("Ya no compra Almacén desde hace 3 meses", CATEGORIAS) == ["ALMACEN"]
    assert g.categorias_dejadas(None, CATEGORIAS) == [] and g.categorias_dejadas("  ", CATEGORIAS) == []


# La revisión del 21/12/2026: el texto libre de Valentina armaba grupos que no eran (bloqueantes).
LAS_DE_LA_REVISION = ["ALMACEN", "BEBIDAS", "LACTEOS", "PERFUMERIA"]


def test_dejo_no_cuenta_lo_que_el_texto_dice_que_sigue_comprando():
    def lee(texto):
        return g.categorias_dejadas(texto, LAS_DE_LA_REVISION)
    # Lo que viene después de «ahora», «sigue», «pasó a» o una negación no es lo que dejó.
    assert lee("Dejó Perfumería; ahora compra más Almacén") == ["PERFUMERIA"]
    assert lee("Dejó Perfumería en agosto; sigue comprando Almacén y Bebidas") == ["PERFUMERIA"]
    assert lee("Dejó Perfumería pero sigue con Almacén") == ["PERFUMERIA"]
    assert lee("No dejó Almacén") == []
    assert lee("Dejó Perfumería, no Almacén") == ["PERFUMERIA"]
    assert lee("Pasó de Almacén a Bebidas") == []
    # Una subcategoría que lleva el nombre de una categoría no es la categoría entera.
    assert lee("Dejó Bebidas sin alcohol") == []
    assert lee("Lácteos descremados (agosto)") == []
    # Lo que va entre paréntesis no cuenta.
    assert lee("Yogures (Lácteos)") == []
    assert lee("Dejó Vinos (antes los compraba con Almacén)") == []


def test_lo_que_no_es_una_categoria_del_archivo_no_arma_grupo():
    def lee(texto):
        return g.leer_categorias(texto, LAS_DE_LA_REVISION)
    # «Nada», «Sin cambios»… no son categorías ni quedan «sin clasificar».
    for nada in ("Nada", "Sin cambios", "Ninguna en particular", "No dejó ninguna categoría", "N/A", "-"):
        assert lee(nada) == ([], False), nada
    # Lo que nombra algo que no es una categoría del archivo queda sin clasificar (no arma grupo).
    for texto in ("Dejó Vinos en agosto", "Dejó Vinos en setiembre", "Yogures desde julio",
                  "Dejó de comprar los vinos importados de alta gama que llevaba todas las semanas desde la "
                  "sucursal de siempre aunque sigue viniendo seguido a comprar lo de todos los días",
                  "Dejó Bebidas sin alcohol", "ALMACENES"):
        assert lee(texto) == ([], True), texto
    # Si nombra una categoría, el cliente está en ese grupo y no queda «sin clasificar».
    assert lee("Perfumería, Yogures") == (["PERFUMERIA"], False)
    # Lo que descubrió, con sus verbos.
    assert g.leer_categorias("Empezó Bebidas en setiembre", LAS_DE_LA_REVISION, "descubrio") == (["BEBIDAS"], False)
    assert g.leer_categorias("Empezó Lácteos; dejó Almacén", LAS_DE_LA_REVISION, "descubrio") == (["LACTEOS"], False)


def test_el_grupo_de_control_es_de_cada_cliente_y_no_cambia_si_la_lista_cambia():
    # Revisión del 21/12/2026: el corte por puesto hacía que, si la lista cambiaba, algunos cambiaran de lado.
    ids = list(range(1_000, 3_001))  # 2.001 clientes
    control = g.repartir_control(ids, "riesgo")
    assert control <= set(ids) and 0.45 < len(control) / len(ids) < 0.55  # más o menos la mitad
    # Lo mismo en otro orden y con repetidos: el mismo control.
    assert g.repartir_control(list(reversed(ids)) + ids[:10], "riesgo") == control
    # Si la lista cambia (50 más, o 5% menos), ninguno de los que siguen cambia de lado.
    assert g.repartir_control(ids + list(range(9_000, 9_050)), "riesgo") & set(ids) == control
    menos = ids[: int(len(ids) * 0.95)]
    assert g.repartir_control(menos, "riesgo") == control & set(menos)
    # Se puede volver a calcular cliente por cliente (para medir el resultado de la acción).
    assert all(g.en_control("riesgo", i) == (i in control) for i in ids)
    # Otro grupo, otro reparto (un cliente que está en dos grupos no cae siempre del mismo lado).
    assert g.repartir_control(ids, "frecuencia") != control
    # Parejo: no se lleva a los números de cliente más bajos ni a los más altos.
    assert 0.4 < sum(1 for i in control if i < 2_000) / len(control) < 0.6
    assert g.repartir_control([], "riesgo") == set()


def test_la_lista_para_salesforce_lleva_id_grupo_y_control_a_prueba_de_formulas():
    texto = "".join(g.csv_del_grupo("=Dejaron ALMACEN", "dejaron:=ALMACEN", [3, 1, 2, 4]))
    lineas = texto.strip().split("\n")
    assert lineas[0] == "id_cliente;grupo;control"
    assert [x.split(";")[0] for x in lineas[1:]] == ["3", "1", "2", "4"]
    assert all(x.split(";")[1] == "'=Dejaron ALMACEN" for x in lineas[1:])
    assert [x.split(";")[2] for x in lineas[1:]] == [str(int(g.en_control("dejaron:=ALMACEN", i))) for i in (3, 1, 2, 4)]


def test_la_huella_de_una_lista_no_depende_del_orden():
    assert g.huella([3, 1, 2]) == g.huella([1, 2, 3, 3]) != g.huella([1, 2, 4])
    assert len(g.huella([1])) == 16 and g.huella([1]).isalnum()


def test_nombres_de_los_grupos_y_de_sus_archivos():
    assert g.nombre_del_grupo("riesgo") == "Alto riesgo de abandono"
    assert g.nombre_del_grupo("frecuencia") == "Bajaron la frecuencia"
    assert g.nombre_del_grupo("dejaron:PERFUMERÍA") == "Dejaron PERFUMERÍA"
    assert g.nombre_del_grupo("descubrieron:VINOS") == "Descubrieron VINOS"
    for malo in ("dejaron:", "descubrieron:", "otro", ""):
        with pytest.raises(ValueError):
            g.nombre_del_grupo(malo)
    assert g.nombre_de_archivo("Dejaron Frutas y verduras / Almacén") == "vip_grupo_dejaron_frutas_y_verduras_almacen.csv"


def test_la_frecuencia_mira_los_6_meses():
    assert g.meses_para_frecuencia(NOV) == [date(2025, 9, 1), date(2025, 10, 1), date(2025, 11, 1),
                                            date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1)]


# ---------------------------------------------------------------------------
# Lo que explica la variación por categoría, canal y marca propia, y el margen
# ---------------------------------------------------------------------------

def test_cada_categoria_con_sus_tres_efectos():
    # Revisión del 21/12/2026: la descomposición también por categoría (regla general de Emilia).
    ahora, antes = g.Dim(80_000, 20_000, 400, 100), g.Dim(100_000, 25_000, 400, 100)
    efectos = g.efectos_de(ahora, antes)
    assert efectos == {"clientes": 0, "compras_por_cliente": 0, "gasto_por_compra": -20_000}
    # La compraron menos clientes, lo mismo cada uno: todo es «clientes».
    assert g.efectos_de(g.Dim(50_000, 0, 200, 50), g.Dim(100_000, 0, 400, 100)) == {
        "clientes": -50_000, "compras_por_cliente": 0, "gasto_por_compra": 0}
    assert g.efectos_de(ahora, None) is None and g.efectos_de(None, antes) is None


def test_canal_y_marca_propia_contra_el_anio_anterior():
    filas = {"Tienda Inglesa": (g.Dim(80_000, 20_000, 300, 90), g.Dim(90_000, 18_000, 330, 95)),
             "E-commerce": (g.Dim(20_000, 4_000, 40, 20), g.Dim(10_000, 2_500, 20, 10))}
    r = g.reparto(filas)
    assert [x["valor"] for x in r] == ["Tienda Inglesa", "E-commerce"]
    tienda, ecommerce = r
    assert (tienda["venta"], tienda["venta_antes"], tienda["diferencia"], tienda["variacion"]) == (80_000, 90_000, -10_000, -11.1)
    assert (ecommerce["peso"], ecommerce["peso_antes"]) == (20.0, 10.0)
    assert (tienda["margen_pct"], tienda["margen_pct_antes"]) == (25.0, 20.0)
    assert (ecommerce["clientes"], ecommerce["clientes_antes"]) == (20, 10)
    # Sin el año anterior, solo lo de ahora.
    assert g.reparto({"Tienda Inglesa": (g.Dim(1_000, 200, 4, 2), None)})[0]["venta_antes"] is None


def test_el_margen_se_explica_con_volumen_mezcla_y_el_margen_de_cada_categoria():
    # ALMACEN deja 20% y PERFUMERIA 40%. Antes: 100.000 de cada una; ahora se vende menos perfumería y almacén
    # deja menos margen.
    filas = {"ALMACEN": (120_000, 21_600, 100_000, 20_000), "PERFUMERIA": (60_000, 24_000, 100_000, 40_000)}
    m = g.descomponer_margen(filas)
    efectos = {e["efecto"]: e["pesos"] for e in m["efectos"]}
    assert m["total"] == (21_600 + 24_000) - (20_000 + 40_000) == sum(efectos.values())
    assert efectos["volumen"] == -6_000          # 20.000 menos de venta al 30% de antes
    assert efectos["mezcla"] < 0                 # se vendió menos de la que más margen deja
    assert efectos["tasa"] == -2_400             # almacén pasó de 20% a 18% sobre 120.000
    almacen = next(x for x in m["categorias"] if x["valor"] == "ALMACEN")
    assert (almacen["margen_pct"], almacen["margen_pct_antes"], almacen["tasa"]) == (18.0, 20.0, -2_400)
    assert (m["pct"], m["pct_antes"]) == (25.3, 30.0)
    # Una categoría nueva entra en la mezcla con su margen; los tres siguen sumando la diferencia.
    m = g.descomponer_margen({**filas, "VINOS": (20_000, 10_000, 0, 0)})
    assert sum(e["pesos"] for e in m["efectos"]) == m["total"] == (21_600 + 24_000 + 10_000) - 60_000
    assert g.descomponer_margen({"A": (0, 0, 100, 10)}) is None


# ---------------------------------------------------------------------------
# Cuánto acertó la predicción
# ---------------------------------------------------------------------------

def test_cada_mes_con_su_ultima_prediccion_contra_lo_que_se_vendio():
    venta = {date(2026, 9, 1): 100_000, date(2026, 10, 1): 200_000, NOV: 150_000}
    predicciones = [  # de la más nueva a la más vieja, como los informes
        {"mes": "2026-12", "venta": 180_000},                                  # todavía no pasó
        {"mes": "2026-11", "venta": 165_000, "desde": 150_000, "hasta": 170_000},
        {"mes": "2026-10", "venta": 190_000, "desde": 180_000, "hasta": 195_000},
        {"mes": "2026-10", "venta": 1},                                         # una vieja del mismo mes: no cuenta
        {"mes": "2026-08", "venta": 90_000},                                    # ese mes no está cargado
        {"mes": "nada"}, {}, None,
    ]
    a = g.aciertos(predicciones, venta, NOV)
    assert a == [
        {"mes": "2026-10", "predicho": 190_000, "real": 200_000, "error": -5.0, "dentro_del_rango": False},
        {"mes": "2026-11", "predicho": 165_000, "real": 150_000, "error": 10.0, "dentro_del_rango": True},
    ]


# ---------------------------------------------------------------------------
# La calidad de los datos (Carolina)
# ---------------------------------------------------------------------------

def _mes(venta=100_000, clientes=100, **extra) -> dict:
    fila = {"venta": venta, "margen": venta // 4, "clientes": clientes, "tickets": clientes * 4,
            "venta_ecommerce": venta // 10, "venta_smart": venta // 20, "venta_marca_propia": venta // 8,
            "filas": clientes, "con_ecommerce": clientes // 5, "con_smart": clientes // 10,
            "con_marca_propia": clientes, "con_sucursal": clientes, "con_categorias": clientes, "margen_no_positivo": 0}
    fila.update(extra)
    return fila


def _serie_continua(desde: date, hasta: date, **por_mes) -> dict:
    return {vip.sumar_meses(desde, k): por_mes.get(vip.sumar_meses(desde, k).strftime("%Y-%m"), _mes())
            for k in range(vip.meses_entre(desde, hasta) + 1)}


HOY = date(2026, 12, 21)
OCT26, NOV25 = date(2026, 10, 1), date(2025, 11, 1)


def _avisos(serie, ventas=None, mes=NOV, **extra) -> list[dict]:
    return g.avisos_de_calidad(mes=mes, meses=sorted(serie), serie=serie, ventas=ventas or {}, hoy=extra.pop("hoy", HOY),
                               **extra)


def test_sin_problemas_no_hay_avisos():
    serie = _serie_continua(date(2025, 11, 1), NOV)
    ventas = {"categoria": {m: {"ALMACEN": 60_000, "BEBIDAS": 40_000} for m in serie},
              "sucursal": {m: {"Centro": 100_000} for m in serie}}
    assert _avisos(serie, ventas) == []


def test_avisa_lo_que_falta_lo_que_aparece_lo_vacio_y_los_saltos():
    serie = _serie_continua(date(2025, 10, 1), NOV)
    del serie[date(2026, 3, 1)]  # un mes que no se cargó
    serie[NOV] = _mes(clientes=70, con_marca_propia=0, venta_marca_propia=0, venta_ecommerce=20_000, margen_no_positivo=6)
    ventas = {
        "categoria": {NOV: {"ALMACEN": 95_000}, OCT26: {"ALMACEN": 90_000, "FARMACIA": 10_000},
                      NOV25: {"ALMACEN": 90_000, "FARMACIA": 10_000}},
        "sucursal": {NOV: {"Centro": 60_000, "Centro Nuevo": 40_000}, OCT26: {"Centro": 60_000, "Costa": 40_000},
                     NOV25: {"Centro": 60_000, "Costa": 40_000}},
    }
    avisos = _avisos(serie, ventas)
    textos = [a["texto"] for a in avisos]
    assert [a["tipo"] for a in avisos] == ["meses", "categoria", "sucursal", "sucursal", "vacio", "salto", "salto",
                                           "totales", "clientes", "margen"]
    assert textos[0].startswith("Faltan meses en el medio: marzo 2026.")
    assert textos[1] == ("Este mes no vino la categoría FARMACIA, que estaba en octubre 2026 y en noviembre 2025. "
                         "No se cuenta como venta perdida.")
    assert textos[2].startswith("Este mes no vino la sucursal Costa")
    assert textos[3].startswith("Apareció la sucursal Centro Nuevo, que no estaba en octubre 2026 ni en noviembre 2025.")
    assert textos[4] == ("La venta de marca propia vino en cero para todos los clientes en noviembre 2026, "
                         "y otros meses sí vino con datos.")
    assert textos[5].startswith("La parte de e-commerce pasó de 10,0% a 20,0% contra octubre 2026")
    assert textos[6].startswith("La parte de marca propia pasó de 12,5% a 0,0%")
    assert textos[7].startswith("Las categorías de noviembre 2026 suman $ 95.000 y la venta VIP de ese mes es $ 100.000 "
                                "(5,0% de diferencia)")
    assert textos[8].startswith("En noviembre 2026 compraron 70 clientes, 30% menos que en octubre 2026")
    assert textos[9].startswith("6 clientes que compraron (9%) tienen margen cero o negativo")


def test_no_avisa_lo_chiquito_ni_cada_mes_lo_que_el_archivo_nunca_trae():
    # Revisión del 21/12/2026: con datos normales la banda quedaba siempre ámbar.
    serie = {m: _mes(venta=209_000_000, clientes=9_000, con_smart=0, venta_smart=0)
             for m in _serie_continua(NOV25, NOV)}
    # Autoliquidables ($ 5.000 de $ 209 M) un mes no aparece: no es un aviso. Smart no vino nunca: tampoco (va en la cobertura).
    ventas = {"categoria": {NOV25: {"ALMACEN": 208_995_000, "AUTOLIQUIDABLES": 5_000},
                            OCT26: {"ALMACEN": 208_995_000, "AUTOLIQUIDABLES": 5_000}, NOV: {"ALMACEN": 209_000_000}}}
    assert _avisos(serie, ventas) == []
    # Una que pesa (farmacia, 2%) sí; y una chiquita que aparece, no.
    ventas = {"categoria": {NOV25: {"ALMACEN": 204_800_000, "FARMACIA": 4_200_000},
                            OCT26: {"ALMACEN": 204_800_000, "FARMACIA": 4_200_000},
                            NOV: {"ALMACEN": 208_995_000, "AUTOLIQUIDABLES": 5_000}}}
    assert [a["texto"].split(",")[0] for a in _avisos(serie, ventas)] == ["Este mes no vino la categoría FARMACIA"]


# --- La misma sucursal o categoría escrita distinto (Ivan, 21/12/2026) -------------------------------------------
# En producción el panel decía «Este mes no vinieron 4 sucursales…: 192, 414, Atlantico, Punta del Este Shopping» y
# «Aparecieron 5 sucursales…: ATLANTICO, …, Punta Shopping…». Atlantico y ATLANTICO son la misma; «Punta del Este
# Shopping» y «Punta Shopping» no se juntan (no se inventan equivalencias).

def test_la_clave_del_nombre_sin_tildes_mayusculas_ni_espacios_de_mas():
    assert g.clave_de_nombre("Atlantico") == g.clave_de_nombre("ATLANTICO") == g.clave_de_nombre(" Atlántico ")
    assert g.clave_de_nombre("Punta  del Este   Shopping") == g.clave_de_nombre("punta del este shopping")
    assert g.clave_de_nombre("Punta del Este Shopping") != g.clave_de_nombre("Punta Shopping")
    assert g.clave_de_nombre("ALMACÉN") == g.clave_de_nombre("Almacen")
    assert g.clave_de_nombre("192") == "192" and g.clave_de_nombre(None) == ""
    # Sin letras ni números, cada uno queda como vino (no se juntan dos distintos).
    assert g.clave_de_nombre("—") != g.clave_de_nombre("···")


def test_unir_nombres_junta_la_misma_escrita_distinto_con_el_nombre_del_mes_mas_nuevo():
    D = g.Dim
    por_valor = {
        "Atlantico": {NOV25: D(30_000, 9_000, 30, 10), OCT26: D(28_000, 8_000, 28, 9)},
        "ATLANTICO": {NOV: D(31_000, 9_500, 31, 10)},
        "Punta del Este Shopping": {NOV25: D(20_000, 6_000, 20, 7), OCT26: D(19_000, 5_000, 19, 7)},
        "Punta Shopping": {NOV: D(21_000, 6_500, 21, 7)},
        "Centro": {NOV25: D(10_000, 3_000, 10, 4), NOV: D(11_000, 3_000, 11, 4)},
    }
    unidos = g.unir_nombres(por_valor)
    assert set(unidos) == {"ATLANTICO", "Punta del Este Shopping", "Punta Shopping", "Centro"}
    assert unidos["ATLANTICO"] == {NOV25: D(30_000, 9_000, 30, 10), OCT26: D(28_000, 8_000, 28, 9),
                                   NOV: D(31_000, 9_500, 31, 10)}
    assert unidos["Centro"] is por_valor["Centro"]
    # El mismo mes con las dos formas: se suman, y el nombre es el de más venta.
    mismo_mes = g.unir_nombres({"Atlantico": {NOV: D(1_000, 300, 2, 1)}, "ATLÁNTICO": {NOV: D(5_000, 1_500, 6, 3)}})
    assert mismo_mes == {"ATLÁNTICO": {NOV: D(6_000, 1_800, 8, 4)}}
    assert g.unir_nombres({}) == {}


def test_los_avisos_no_dicen_que_no_vino_ni_que_aparecio_la_misma_sucursal_escrita_distinto():
    serie = _serie_continua(NOV25, NOV)
    D = g.Dim
    dims = g.unir_nombres({
        "Atlantico": {NOV25: D(100_000, 0, 0, 0), OCT26: D(96_000, 0, 0, 0)},
        "ATLANTICO": {NOV: D(98_000, 0, 0, 0)},
        "Centro": {NOV25: D(109_700_000, 0, 0, 0), OCT26: D(104_904_000, 0, 0, 0), NOV: D(109_502_000, 0, 0, 0)},
    })
    ventas = {"sucursal": {m: {v: x[m].venta for v, x in dims.items() if m in x} for m in (NOV25, OCT26, NOV)}}
    textos = [a["texto"] for a in _avisos(serie, ventas)]
    assert not any("Atlantico" in x or "ATLANTICO" in x for x in textos), textos


def test_la_sucursal_principal_escrita_distinto_va_en_una_fila():
    filas = [("Centro", 500, 90_000_000, 40), ("ATLANTICO", 120, 30_000_000, 10), ("Atlantico", 30, 6_000_000, 4),
             ("Punta Shopping", 80, 20_000_000, 6), ("Punta del Este Shopping", 10, 1_000_000, 1)]
    assert g.unir_sucursales_principales(filas) == [
        ("Centro", 500, 90_000_000, 40), ("ATLANTICO", 150, 36_000_000, 14),
        ("Punta Shopping", 80, 20_000_000, 6), ("Punta del Este Shopping", 10, 1_000_000, 1)]
    # Si la forma que vende más viene después, el nombre es el de ella; y queda ordenado por venta.
    assert g.unir_sucursales_principales([("atlantico", 1, 100, 0), ("Centro", 5, 500, 1), ("ATLANTICO", 2, 300, 1)]) == [
        ("Centro", 5, 500, 1), ("ATLANTICO", 3, 400, 1)]
    assert g.unir_sucursales_principales([]) == []


def test_avisa_la_categoria_que_no_vino_en_el_archivo_del_anio_anterior():
    # Revisión final del 21/12/2026 (el bloqueante 8 al revés): FARMACIA vino en octubre y noviembre 2026 y no en el
    # archivo de noviembre 2025. No es venta ganada, y la calidad lo dice aunque haya estado el mes anterior.
    serie = _serie_continua(NOV25, NOV)
    ventas = {"categoria": {NOV25: {"ALMACEN": 100_000}, OCT26: {"ALMACEN": 96_000, "FARMACIA": 4_000},
                            NOV: {"ALMACEN": 92_000, "FARMACIA": 4_000, "MASCOTAS": 4_000}}}
    assert [a["texto"] for a in _avisos(serie, ventas)] == [
        "Apareció la categoría MASCOTAS, que no estaba en octubre 2026 ni en noviembre 2025. "
        "No se cuenta como venta ganada.",
        "En el archivo de noviembre 2025 no vino la categoría FARMACIA, que este mes sí vino. "
        "No se cuenta como venta ganada.",
    ]
    # Una sucursal nueva sí suma venta de verdad: el aviso de siempre.
    ventas = {"sucursal": {NOV25: {"Centro": 100_000}, OCT26: {"Centro": 100_000},
                           NOV: {"Centro": 90_000, "Pocitos": 10_000}}}
    assert [a["texto"] for a in _avisos(serie, ventas)] == [
        "Apareció la sucursal Pocitos, que no estaba en octubre 2026 ni en noviembre 2025. "
        "Si es una que cambió de nombre, las comparaciones la cuentan como nueva."]


def test_avisa_el_mes_que_todavia_no_termino_o_que_vino_corto():
    # Revisión del 21/12/2026: un archivo bajado el 20/12 traía diciembre por la mitad y el informe daba −32%.
    dic = date(2026, 12, 1)
    serie = _serie_continua(NOV25, dic)
    for m in serie:
        serie[m]["dias_max"] = 27
    avisos = _avisos(serie, mes=dic, hoy=date(2026, 12, 20))
    assert [a["tipo"] for a in avisos] == ["mes_incompleto"]
    assert avisos[0]["texto"].startswith("Diciembre 2026 todavía no terminó")
    # Un mes que ya pasó pero vino corto: el que más días compró, 18 de 30 (lo de siempre, 27).
    serie[NOV]["dias_max"] = 18
    avisos = _avisos(serie)
    assert [a["tipo"] for a in avisos] == ["mes_incompleto"] and "18 de 30 días" in avisos[0]["texto"]
    serie[NOV]["dias_max"] = 26
    assert _avisos(serie) == []


def test_avisa_las_cargas_cortadas_y_los_totales_del_mes_con_que_se_compara():
    # Revisión del 21/12/2026: la calidad solo miraba el mes elegido, y la comparación depende del año anterior.
    serie = _serie_continua(date(2025, 10, 1), NOV)
    serie[NOV25] = _mes(venta=71_000)
    ventas = {"categoria": {NOV: {"A": 100_000}, OCT26: {"A": 100_000}, NOV25: {"A": 32_000}}}
    textos = [a["texto"] for a in _avisos(serie, ventas, cortadas=[(NOV25, "2025.csv")])]
    assert any(t.startswith("Hay datos de noviembre 2025 que vienen de una carga que no terminó") and "«2025.csv»" in t
               for t in textos), textos
    assert any(t.startswith("Las categorías de noviembre 2025 suman $ 32.000 y la venta VIP de ese mes es $ 71.000")
               for t in textos), textos


def test_avisa_cuando_los_dos_anios_traen_listas_de_clientes_distintas():
    serie = _serie_continua(NOV25, NOV)
    listas = {"anio": 2026, "anio_antes": 2025, "clientes_ahora": 3, "clientes_antes": 3, "solo_ahora": 1,
              "solo_antes": 1, "meses_ahora": 11, "archivos_ahora": ["A.csv"], "archivos_antes": ["B.csv"]}
    avisos = _avisos(serie, listas=listas)
    assert [a["tipo"] for a in avisos] == ["listas"]
    assert "«Mismos clientes» puede no cumplirse: 1 cliente (33%) tiene compras en 2026 y ninguna en 2025" in avisos[0]["texto"]
    assert "(2025: «B.csv»; 2026: «A.csv»)" in avisos[0]["texto"]
    # Unos pocos que se fueron o son nuevos no son otra lista.
    assert _avisos(serie, listas={**listas, "clientes_ahora": 1_000, "clientes_antes": 1_000, "solo_ahora": 3,
                                  "solo_antes": 40}) == []


def test_los_puntos_del_margen_salen_de_los_pesos_y_no_de_porcentajes_redondeados():
    # 24,96% → 25,04%: son +0,08 puntos (+0,1), no 25,0 − 25,0.
    assert g.puntos_de_margen(25_040, 100_000, 24_960, 100_000) == 0.1
    assert g.puntos_de_margen(1, 0, 1, 10) is None


# ---------------------------------------------------------------------------
# El glosario dice lo que hace perfil()
# ---------------------------------------------------------------------------

def _hist(ventas: dict[int, int]) -> dict:
    return {vip.sumar_meses(NOV, -k): (v, 4 if v else 0) for k, v in ventas.items()}


def test_las_reglas_del_glosario_son_las_de_perfil():
    reglas = dict(vip.REGLAS_DE_SEGMENTO)
    assert list(reglas) == ["Perdido", "Nuevo", "En riesgo", "Bajando", "Creciendo", "Estable"]
    assert set(reglas) == set(vip.SEGMENTOS)
    primero = date(2025, 9, 1)

    def segmento(ventas: dict[int, int]) -> str:
        return vip.perfil(_hist(ventas), NOV, primero)["segmento"]

    # Perdido: hace 3 meses que no compra.
    assert segmento({3: 100, 4: 100, 5: 100}) == "Perdido"
    assert "3 meses o más" in reglas["Perdido"]
    # Nuevo: primera compra en los últimos 3 meses, con datos de antes.
    assert segmento({0: 100, 1: 100}) == "Nuevo"
    assert vip.perfil(_hist({0: 100}), NOV, date(2026, 10, 1))["segmento"] != "Nuevo"
    # En riesgo: no compró el último mes, o cayó más de 40%.
    assert segmento({1: 100, 2: 100, 3: 100, 4: 100, 5: 100}) == "En riesgo"
    assert segmento({0: 59, 1: 59, 2: 59, 3: 100, 4: 100, 5: 100}) == "En riesgo"
    assert "más de 40%" in reglas["En riesgo"]
    # Bajando: entre 10% y 40% (40% justo todavía es Bajando).
    assert segmento({0: 60, 1: 60, 2: 60, 3: 100, 4: 100, 5: 100}) == "Bajando"
    assert segmento({0: 89, 1: 89, 2: 89, 3: 100, 4: 100, 5: 100}) == "Bajando"
    assert "entre 10% y 40%" in reglas["Bajando"]
    # Creciendo: más de 10%; Estable: 10% o menos.
    assert segmento({0: 111, 1: 111, 2: 111, 3: 100, 4: 100, 5: 100}) == "Creciendo"
    assert segmento({0: 110, 1: 110, 2: 110, 3: 100, 4: 100, 5: 100}) == "Estable"
    assert segmento({0: 90, 1: 90, 2: 90, 3: 100, 4: 100, 5: 100}) == "Estable"
    assert "más de 10%" in reglas["Creciendo"] and "10% o menos" in reglas["Estable"]
    assert "45%" in vip.QUE_MIDE_EL_RIESGO and "No es una probabilidad" in vip.QUE_MIDE_EL_RIESGO


# ---------------------------------------------------------------------------
# De punta a punta, con la API y una base de verdad (datos inventados)
# ---------------------------------------------------------------------------

_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from sqlalchemy import select
    from test_tablero_agencia_api import Cliente, _persona, correr


@pytest.fixture
def compactaciones(monkeypatch):
    """Como en test_clientes_vip.py: lo que cada carga deja para compactar no se compacta acá."""
    from app.api.routes import clientes_vip as rutas

    agendadas: list[list[str]] = []
    monkeypatch.setattr(rutas, "compactar_en_segundo_plano", lambda tablas, xid=None: agendadas.append(tablas))
    return agendadas


def _f(cliente: int, mes: str, venta: int, dias: int, sucursal: str, categorias: str | None = None) -> list:
    """[id, mes, venta, margen, unidades, tickets, días, e-commerce, smart, marca propia, sucursal, categorías]"""
    return [cliente, mes, venta, venta // 3, dias * 3, dias, dias, 0, 0, venta // 10, sucursal,
            categorias or f"ALMACEN={venta}"]


def _meses(desde: date, hasta: date) -> list[str]:
    return [vip.sumar_meses(desde, k).strftime("%Y-%m") for k in range(vip.meses_entre(desde, hasta) + 1)]


async def _cargar(cliente, filas: list[list], dims: list[dict]) -> None:
    meses = sorted({f[1] for f in filas})
    r = await cliente.post("/clientes-vip/cargas", json={"archivo": "inventado.csv", "meses": meses, "filas": len(filas)})
    assert r.status_code == 200, r.text
    carga_id = r.json()["id"]
    r = await cliente.post(f"/clientes-vip/cargas/{carga_id}/filas", json={"filas": filas})
    assert r.status_code == 200, r.text
    r = await cliente.post(f"/clientes-vip/cargas/{carga_id}/terminar", json={"dimensiones": dims})
    assert r.status_code == 200, r.text


def _dim(mes: str, dimension: str, valor: str, venta: int, clientes: int = 1) -> dict:
    return {"mes": mes, "dimension": dimension, "valor": valor, "venta": venta, "margen": venta // 3,
            "unidades": 1, "tickets": 1, "clientes": clientes}


@_con_base
def test_el_informe_del_mes_con_la_base_y_la_lista_de_un_grupo(compactaciones):
    from app.models.audit_log import AuditLog

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Gestion", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        gerente = await _persona(d, "Gerente Gestion", permisos=(vip.PERMISO_VER,))
        mira = Cliente(d.http, gerente)
        nadie = Cliente(d.http, await _persona(d, "Sin Gestion"))

        # Setiembre 2025 a noviembre 2026. El 1 compra igual siempre; el 2 baja de 20.000 a 12.000 y de
        # 6 a 2 días por mes desde setiembre 2026; el 3 compraba perfumería y almacén y dejó en julio 2026;
        # el 4 es nuevo en noviembre 2026, en una sucursal que no estaba.
        todos = _meses(date(2025, 9, 1), NOV)
        filas = [_f(1, m, 10_000, 4, "Centro") for m in todos]
        filas += [_f(2, m, 20_000 if m < "2026-09" else 12_000, 6 if m < "2026-09" else 2, "Costa") for m in todos]
        filas += [_f(3, m, 8_000, 2, "Costa", "PERFUMERIA=5000;ALMACEN=3000") for m in todos if m <= "2026-07"]
        filas += [_f(4, "2026-11", 5_000, 1, "Pocitos")]
        dims = [
            _dim("2025-11", "sucursal", "Centro", 10_000), _dim("2025-11", "sucursal", "Costa", 28_000, 2),
            _dim("2026-10", "sucursal", "Centro", 10_000), _dim("2026-10", "sucursal", "Costa", 12_000),
            _dim("2026-11", "sucursal", "Centro", 10_000), _dim("2026-11", "sucursal", "Costa", 12_000),
            _dim("2026-11", "sucursal", "Pocitos", 5_000),
            _dim("2025-11", "categoria", "ALMACEN", 33_000, 3), _dim("2025-11", "categoria", "PERFUMERIA", 5_000),
            _dim("2026-10", "categoria", "ALMACEN", 22_000, 2), _dim("2026-11", "categoria", "ALMACEN", 27_000, 3),
        ]
        await _cargar(emi, filas, dims)

        # Antes de que Valentina publique: los grupos que dependen de ella dicen qué falta.
        r = await mira.get("/clientes-vip/gestion")
        assert r.status_code == 200, r.text
        x = r.json()
        faltan = {gr["clave"]: gr["falta"] for gr in x["grupos"] if gr["falta"]}
        assert set(faltan) == {"riesgo", "dejaron:", "descubrieron:"} and "probabilidad de abandono" in faltan["riesgo"]
        assert x["expuestos"] == []

        r = await emi.post("/clientes-vip/valentina/clientes", json={"mes": "2026-11", "filas": [
            {"id_cliente": 1, "riesgo_abandono": 0.05},
            {"id_cliente": 2, "riesgo_abandono": 0.45, "dejo": "Perfumería (agosto)", "accion": "Llamarlo",
             "proxima_categoria": "BEBIDAS", "probabilidad_proxima": 0.5, "potencial_mensual": 3_000},
            {"id_cliente": 3, "riesgo_abandono": 0.9, "dejo": "PERFUMERIA, Almacén"},
        ]})
        assert r.status_code == 200, r.text
        r = await emi.post("/clientes-vip/informes", json={
            "mes": "2026-10", "analisis": "### ✅ Qué haría\n- Llamar a los que más bajaron (texto inventado de prueba).",
            "prediccion": {"mes": "2026-11", "venta": 30_000, "desde": 26_000, "hasta": 31_000}})
        assert r.status_code == 200, r.text

        x = (await mira.get("/clientes-vip/gestion")).json()
        assert (x["mes"], x["anterior"], x["ultimo_mes"], x["primer_mes"]) == ("2026-11", "2025-11", "2026-11", "2025-09")
        assert x["hay_anterior"] and not x["por_dia"]
        # ¿Cómo nos fue? 27.000 contra 38.000.
        assert x["resumen"]["venta"] == {"ahora": 27_000, "antes": 38_000, "diferencia": -11_000, "variacion": -28.9}
        assert x["resumen"]["clientes"] == {"ahora": 3, "antes": 3, "variacion": 0.0}
        acum = x["resumen"]["acumulado"]
        assert (acum["meses"], acum["meses_comparados"]) == (11, 3)  # 2025 arranca en setiembre: se comparan 3 meses
        assert (acum["venta_comparable"], acum["venta_antes"], acum["variacion"]) == (71_000, 114_000, -37.7)
        # Dónde se perdió: Costa restó 16.000 (42 puntos); Pocitos sumó 5.000.
        assert [(s["valor"], s["diferencia"], s["puntos"]) for s in x["sucursales"]] == [
            ("Costa", -16_000, -42.11), ("Centro", 0, 0.0), ("Pocitos", 5_000, 13.16)]
        # PERFUMERIA no vino en el archivo de noviembre 2026: va aparte, no como venta perdida.
        assert [(c["valor"], c["diferencia"]) for c in x["categorias"]] == [("ALMACEN", -6_000)]
        assert x["ausentes"] == {"categoria": [{"valor": "PERFUMERIA", "falta_en": "2026-11", "venta_antes": 5_000,
                                                "venta": None}], "sucursal": []}
        assert x["cuadra"] == {"categoria": False, "sucursal": True}
        # Cada categoría con sus tres efectos (en los totales de prueba, una compra por categoría y mes).
        almacen = x["categorias"][0]["factores"]
        assert almacen == {"clientes": 0, "compras_por_cliente": 0, "gasto_por_compra": -6_000}
        # El margen: volumen, mezcla y margen de cada categoría suman la diferencia.
        margen = x["margen_por_categoria"]
        assert sum(e["pesos"] for e in margen["efectos"]) == margen["total"] == 9_000 - 11_000
        assert x["resumen"]["margen"]["puntos"] == g.puntos_de_margen(8_999, 27_000, 12_665, 38_000)
        # ¿Qué lo explica? Los mismos clientes vinieron menos veces; los tres efectos suman la variación.
        desc = x["descomposicion"]
        assert desc["total"] == -11_000 and sum(f["efecto"] for f in desc["factores"]) == -11_000
        assert [f["efecto"] < 0 for f in desc["factores"]] == [False, True, False] and desc["factores"][0]["efecto"] == 0
        por_segmento = {s["segmento"]: s["diferencia"] for s in x["segmentos"]}
        assert por_segmento == {"Estable": 0, "Nuevo": 5_000, "Bajando": -8_000, "Perdido": -8_000}
        assert [s["segmento"] for s in x["segmentos"]] == ["Estable", "Nuevo", "Bajando", "Perdido"]
        # ¿Qué podemos hacer? Los grupos, con su regla y su acción.
        grupos = {gr["clave"]: (gr["clientes"], gr["venta_en_juego"]) for gr in x["grupos"]}
        assert grupos == {"riesgo": (2, 36_000), "frecuencia": (2, 48_000),
                          "dejaron:PERFUMERIA": (2, 13_750), "dejaron:ALMACEN": (1, 8_250), "descubrieron:": (None, None)}
        assert all(gr["regla"] and gr["accion"] for gr in x["grupos"])
        assert [gr["clave"] for gr in x["grupos"] if gr["falta"]] == ["descubrieron:"]
        assert next(gr for gr in x["grupos"] if gr["clave"] == "dejaron:ALMACEN")["accion"].startswith(
            "Cupón o recordatorio de ALMACEN")
        assert x["valentina"]["dejaron"] == {"clientes": 2, "sin_clasificar": 0}
        # Los de más venta expuesta: lo que compraban por trimestre × la probabilidad de abandono.
        assert [(e["id_cliente"], e["venta_expuesta"]) for e in x["expuestos"]] == [(2, 27_000), (3, 14_400), (1, 1_500)]
        assert x["expuestos"][0]["accion"] == "Llamarlo"
        assert x["valentina"]["riesgo_alto"] == {"clientes": 2, "venta_3m": 36_000}
        assert x["valentina"]["proxima"] == [{"categoria": "BEBIDAS", "clientes": 1, "potencial_mensual": 3_000,
                                              "probabilidad": 0.5}]
        assert x["aciertos"] == [{"mes": "2026-11", "predicho": 30_000, "real": 27_000, "error": 11.1,
                                  "dentro_del_rango": True}]
        assert x["recuperar"] == {"clientes": 1, "venta": 24_000}
        # La calidad: falta perfumería y apareció Pocitos. E-commerce y Smart no vinieron nunca: van en la cobertura.
        assert [a["tipo"] for a in x["calidad"]["avisos"]] == ["categoria", "sucursal"]
        assert "PERFUMERIA, que estaba en noviembre 2025" in x["calidad"]["avisos"][0]["texto"]
        assert x["calidad"]["ultima_carga"]["archivo"] == "inventado.csv"
        cobertura = {c["campo"]: (c["con_dato"], c["nota"]) for c in x["calidad"]["cobertura"]}
        assert list(cobertura) == ["Sucursal donde más compró", "Sus 3 categorías principales", "Venta online (e-commerce)",
                                   "Venta Smart", "Sexo", "Fecha de nacimiento", "Promoción en cada línea del ticket"]
        assert cobertura["Sucursal donde más compró"] == (3, None) and cobertura["Venta Smart"][0] is None
        # Lo que hicieron los clientes no es cobertura del dato: va en los controles del mes.
        assert [(c["control"], c["clientes"], c["de"]) for c in x["calidad"]["controles"]] == [
            ("Compraron marca propia", 3, 3), ("Compraron con margen cero o negativo", 0, 3)]
        assert "cargas_cortadas" not in x["calidad"]
        assert [s["segmento"] for s in x["definiciones"]["segmentos"]] == [s for s, _ in vip.REGLAS_DE_SEGMENTO]

        # Otro mes, y los que no van.
        oct26 = (await mira.get("/clientes-vip/gestion", params={"mes": "2026-10"})).json()
        assert oct26["mes"] == "2026-10" and oct26["resumen"]["venta"]["antes"] == 38_000
        assert (await mira.get("/clientes-vip/gestion", params={"mes": "2024-01"})).status_code == 404
        assert (await mira.get("/clientes-vip/gestion", params={"mes": "enero"})).status_code == 400

        # La lista de un grupo para Salesforce: id, grupo y control (la mitad), y queda anotado quién la bajó.
        r = await mira.get("/clientes-vip/gestion/grupo", params={"clave": "dejaron:PERFUMERIA"})
        assert r.status_code == 200, r.text
        assert 'filename="vip_grupo_dejaron_perfumeria.csv"' in r.headers["content-disposition"]
        lineas = r.text.strip().split("\n")
        assert lineas[0] == "id_cliente;grupo;control"
        assert [linea.split(";")[:2] for linea in lineas[1:]] == [["2", "Dejaron PERFUMERIA"], ["3", "Dejaron PERFUMERIA"]]
        assert [linea.split(";")[2] for linea in lineas[1:]] == [str(int(g.en_control("dejaron:PERFUMERIA", i))) for i in (2, 3)]
        assert (await mira.get("/clientes-vip/gestion/grupo", params={"clave": "frecuencia", "mes": "2026-11"})).text.count("\n") == 3
        # El mes que no usa (riesgo) no se anota; el de la frecuencia, normalizado (dígitos de ancho completo).
        assert (await mira.get("/clientes-vip/gestion/grupo", params={"clave": "riesgo", "mes": "2030-01"})).status_code == 200
        assert (await mira.get("/clientes-vip/gestion/grupo", params={"clave": "frecuencia", "mes": "２０２６-１１"})).status_code == 200
        for malo in ("dejaron:FARMACIA", "otro"):
            assert (await mira.get("/clientes-vip/gestion/grupo", params={"clave": malo})).status_code == 404
        async with d.Sesion() as s:
            registro = (await s.execute(select(AuditLog).where(AuditLog.user_id == gerente.id).order_by(AuditLog.id))).scalars().all()
        # Revisión del 21/12/2026: el registro alcanza para saber qué lista se bajó (el análisis o el mes que se usó y una
        # huella de los clientes), sin guardar otra copia de los números de cliente.
        assert [(a.action, a.resource_id, a.details) for a in registro] == [
            ("clientes_vip.grupo.bajar", "dejaron:PERFUMERIA", {"clientes": 2, "analisis": "2026-11", "huella": g.huella([2, 3])}),
            ("clientes_vip.grupo.bajar", "frecuencia", {"clientes": 2, "mes": "2026-11", "huella": g.huella([2, 3])}),
            ("clientes_vip.grupo.bajar", "riesgo", {"clientes": 2, "analisis": "2026-11", "huella": g.huella([2, 3])}),
            ("clientes_vip.grupo.bajar", "frecuencia", {"clientes": 2, "mes": "2026-11", "huella": g.huella([2, 3])}),
        ]
        assert all(a.user_agent for a in registro)

        # Sin el permiso, nada; la agencia, tampoco.
        for c in (nadie, Cliente(d.http, d.a1)):
            assert (await c.get("/clientes-vip/gestion")).status_code in (403, 404)
            assert (await c.get("/clientes-vip/gestion/grupo", params={"clave": "riesgo"})).status_code in (403, 404)
    correr(prueba)


@_con_base
def test_dejaron_solo_con_categorias_del_archivo_y_clientes_distintos(compactaciones):
    """Los bloqueantes de la revisión del 21/12/2026: el texto libre armaba grupos que no eran, el Resumen
    contaba dos veces a quien dejó dos categorías y una clave larga daba un botón que siempre fallaba."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Dejaron", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        todos = _meses(date(2025, 9, 1), NOV)
        filas = [_f(k, m, 10_000, 4, "Centro", "ALMACEN=6000;BEBIDAS=3000;PERFUMERIA=1000") for k in range(1, 9) for m in todos]
        dims = [_dim(m, "categoria", cat, v, 8) for m in ("2025-11", "2026-10", "2026-11")
                for cat, v in (("ALMACEN", 48_000), ("BEBIDAS", 24_000), ("PERFUMERIA", 8_000))]
        await _cargar(emi, filas, dims)
        largo = ("Dejó de comprar los vinos importados de alta gama que llevaba todas las semanas desde la sucursal "
                 "de siempre aunque sigue viniendo seguido a comprar lo de todos los días")
        r = await emi.post("/clientes-vip/valentina/clientes", json={"mes": "2026-11", "filas": [
            {"id_cliente": 1, "dejo": "Perfumería, Bebidas (octubre)"},                       # dos categorías: un cliente
            {"id_cliente": 2, "dejo": "Dejó Perfumería en agosto; sigue comprando Almacén y Bebidas"},
            {"id_cliente": 3, "dejo": "No dejó ninguna categoría"},
            {"id_cliente": 4, "dejo": "Yogures (Lácteos)"},                                   # sin clasificar
            {"id_cliente": 5, "dejo": largo},                                                  # sin clasificar
            {"id_cliente": 6, "dejo": "Ninguna"},
            {"id_cliente": 7, "dejo": "Dejó Vinos en setiembre"},                              # sin clasificar
        ]})
        assert r.status_code == 200, r.text
        x = (await emi.get("/clientes-vip/gestion")).json()
        dejaron = {gr["clave"]: gr["clientes"] for gr in x["grupos"] if gr["clave"].startswith("dejaron:")}
        # Solo categorías del archivo; ni «NINGUNA», ni «VINOS EN SETIEMBRE», ni la oración larga.
        assert dejaron == {"dejaron:PERFUMERIA": 2, "dejaron:BEBIDAS": 1}
        # Clientes distintos: el 1 dejó dos categorías y cuenta una vez.
        assert x["valentina"]["dejaron"] == {"clientes": 2, "sin_clasificar": 3}
        # La lista de BEBIDAS no trae al 2, que la sigue comprando; ALMACEN no es un grupo.
        r = await emi.get("/clientes-vip/gestion/grupo", params={"clave": "dejaron:BEBIDAS"})
        assert [linea.split(";")[0] for linea in r.text.strip().split("\n")[1:]] == ["1"]
        assert (await emi.get("/clientes-vip/gestion/grupo", params={"clave": "dejaron:ALMACEN"})).status_code == 404
        # Lo que no es una categoría no se puede bajar (404, no 422) y ninguna clave pasa del largo que acepta el servidor.
        for clave in ("dejaron:NINGUNA", "dejaron:VINOS EN SETIEMBRE", "dejaron:" + "X" * 120):
            assert (await emi.get("/clientes-vip/gestion/grupo", params={"clave": clave})).status_code == 404, clave
        assert all(len(gr["clave"]) <= 140 for gr in x["grupos"])
    correr(prueba)


@_con_base
def test_una_categoria_que_no_vino_en_el_archivo_no_es_lo_que_mas_resto(compactaciones):
    """Bloqueante de la revisión del 21/12/2026: una categoría que no vino este mes salía primera en «lo que
    más restó» con toda su venta de antes como pérdida."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Ausente", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        todos = _meses(date(2025, 9, 1), NOV)
        filas = [_f(k, m, 10_000 if m < "2026-01" else 9_000, 4, "Centro") for k in range(1, 5) for m in todos]
        dims = []
        for m in ("2025-11", "2026-10", "2026-11"):
            venta = 40_000 if m < "2026-01" else 36_000
            dims += [_dim(m, "sucursal", "Centro", venta, 4), _dim(m, "categoria", "ALMACEN", venta - 6_000, 4),
                     _dim(m, "categoria", "BEBIDAS", 3_000 if m < "2026-01" else 2_000, 2)]
            if m != "2026-11":  # MASCOTAS no vino en el archivo de noviembre 2026
                dims.append(_dim(m, "categoria", "MASCOTAS", 3_000 if m < "2026-01" else 4_000, 2))
        await _cargar(emi, filas, dims)
        x = (await emi.get("/clientes-vip/gestion")).json()
        # MASCOTAS no está entre los aportes: está aparte, como «no vino», con lo que vendió antes.
        assert [c["valor"] for c in x["categorias"]] == ["ALMACEN", "BEBIDAS"]
        assert x["ausentes"]["categoria"] == [{"valor": "MASCOTAS", "falta_en": "2026-11", "venta_antes": 3_000, "venta": None}]
        assert x["ausentes"]["sucursal"] == []
        # Las categorías no cuadran con el total del mes: la pantalla no puede decir que los puntos suman la variación.
        assert x["cuadra"] == {"categoria": False, "sucursal": True}
        assert any("MASCOTAS" in a["texto"] for a in x["calidad"]["avisos"])
    correr(prueba)


@_con_base
def test_una_categoria_que_no_vino_el_anio_anterior_no_es_venta_ganada(compactaciones):
    """Revisión final del 21/12/2026 (el bloqueante 8 al revés): FARMACIA no vino en el archivo de noviembre 2025 y sí
    en octubre y noviembre 2026. Contaba toda su venta de ahora como lo que sumó y encabezaba «¿Dónde se ganó la
    venta? Por categoría», sin que nada dijera que faltó en el archivo."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Espejo", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        filas = [_f(k, m, 10_000 if m < "2026-01" else 11_000, 4, "Centro")
                 for k in range(1, 5) for m in _meses(date(2025, 9, 1), NOV)]
        dims = [_dim("2025-11", "sucursal", "Centro", 40_000, 4),
                _dim("2025-11", "categoria", "ALMACEN", 34_000, 4), _dim("2025-11", "categoria", "BEBIDAS", 3_000, 2)]
        for m in ("2026-10", "2026-11"):
            dims += [_dim(m, "sucursal", "Centro", 44_000, 4), _dim(m, "categoria", "ALMACEN", 36_000, 4),
                     _dim(m, "categoria", "BEBIDAS", 4_000, 2), _dim(m, "categoria", "FARMACIA", 4_000, 2)]
        await _cargar(emi, filas, dims)
        x = (await emi.get("/clientes-vip/gestion")).json()
        assert x["resumen"]["venta"]["diferencia"] == 4_000
        # FARMACIA no está entre los aportes ni en el margen: va aparte, con lo que vendió este mes y de qué archivo faltó.
        assert [(c["valor"], c["diferencia"]) for c in x["categorias"]] == [("BEBIDAS", 1_000), ("ALMACEN", 2_000)]
        assert x["ausentes"]["categoria"] == [{"valor": "FARMACIA", "falta_en": "2025-11", "venta_antes": None,
                                               "venta": 4_000}]
        assert "FARMACIA" not in [c["valor"] for c in x["margen_por_categoria"]["categorias"]]
        assert x["cuadra"] == {"categoria": False, "sucursal": True}
        assert any(a["texto"].startswith("En el archivo de noviembre 2025 no vino la categoría FARMACIA")
                   for a in x["calidad"]["avisos"])
    correr(prueba)


@_con_base
def test_los_grupos_de_valentina_son_de_su_ultimo_analisis_y_de_clientes_que_estan(compactaciones):
    """Revisión del 21/12/2026: cada análisis pisa cliente por cliente y nada borra lo viejo; las listas mezclaban
    el análisis de octubre con el de noviembre y clientes que no están en los datos."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Analisis", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        todos = _meses(date(2025, 9, 1), NOV)
        await _cargar(emi, [_f(k, m, 10_000, 4, "Centro", "PERFUMERIA=4000;ALMACEN=6000") for k in (1, 2, 3) for m in todos],
                      [_dim(m, "categoria", c, v, 3) for m in ("2025-11", "2026-11") for c, v in (("ALMACEN", 18_000), ("PERFUMERIA", 12_000))])
        octubre = [{"id_cliente": 1, "riesgo_abandono": 0.9, "dejo": "Perfumería"},
                   {"id_cliente": 999, "riesgo_abandono": 0.8, "dejo": "Perfumería"}]  # el 999 no está en los datos
        noviembre = [{"id_cliente": 2, "riesgo_abandono": 0.5}, {"id_cliente": 3, "riesgo_abandono": 0.1}]
        for mes, filas in (("2026-10", octubre), ("2026-11", noviembre)):
            assert (await emi.post("/clientes-vip/valentina/clientes", json={"mes": mes, "filas": filas})).status_code == 200
        x = (await emi.get("/clientes-vip/gestion")).json()
        assert x["valentina"]["mes"] == "2026-11"
        assert (x["valentina"]["clientes"], x["valentina"]["con_probabilidad"]) == (2, 2)
        assert x["valentina"]["riesgo_alto"]["clientes"] == 1
        assert [e["id_cliente"] for e in x["expuestos"]] == [2, 3]
        # Ni el 1 (octubre) ni el 999 (no está): «dejaron» es del análisis de noviembre, que no dice nada de eso.
        assert [gr["clave"] for gr in x["grupos"] if gr["clave"].startswith("dejaron:")] == ["dejaron:"]
        r = await emi.get("/clientes-vip/gestion/grupo", params={"clave": "riesgo"})
        assert [linea.split(";")[0] for linea in r.text.strip().split("\n")[1:]] == ["2"]
        assert (await emi.get("/clientes-vip/gestion/grupo", params={"clave": "dejaron:PERFUMERIA"})).status_code == 404
    correr(prueba)


@_con_base
def test_las_categorias_que_descubrieron(compactaciones):
    """Revisión del 21/12/2026: faltaba la mitad del bloque («y categorías que descubrieron»), aunque Valentina lo
    publica y el glosario lo define."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Descubrieron", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        todos = _meses(date(2025, 9, 1), NOV)
        filas = [_f(k, m, 10_000, 4, "Centro", "ALMACEN=6000;BEBIDAS=3000;PERFUMERIA=1000") for k in (1, 2, 3) for m in todos]
        dims = [_dim(m, "categoria", c, v, 3) for m in ("2025-11", "2026-11")
                for c, v in (("ALMACEN", 18_000), ("BEBIDAS", 9_000), ("PERFUMERIA", 3_000), ("MASCOTAS", 900))]
        await _cargar(emi, filas, dims)
        r = await emi.post("/clientes-vip/valentina/clientes", json={"mes": "2026-11", "filas": [
            {"id_cliente": 1, "descubrio": "Empezó Bebidas en setiembre"},
            {"id_cliente": 2, "descubrio": "Bebidas, Perfumería, Mascotas"},
            {"id_cliente": 3, "descubrio": "Vinos premium"},  # no es una categoría del archivo
        ]})
        assert r.status_code == 200, r.text
        x = (await emi.get("/clientes-vip/gestion")).json()
        descubrieron = {gr["clave"]: (gr["clientes"], gr["venta_en_juego"]) for gr in x["grupos"]
                        if gr["clave"].startswith("descubrieron:")}
        # Lo que compran de la categoría por trimestre, en los últimos 3 meses (un piso).
        # MASCOTAS no está entre sus 3 categorías principales de ningún mes: sin dato, no $ 0.
        assert descubrieron == {"descubrieron:BEBIDAS": (2, 18_000), "descubrieron:PERFUMERIA": (1, 3_000),
                                "descubrieron:MASCOTAS": (1, None)}
        assert x["valentina"]["descubrieron"] == {"clientes": 2, "sin_clasificar": 1}
        bebidas = next(gr for gr in x["grupos"] if gr["clave"] == "descubrieron:BEBIDAS")
        assert bebidas["nombre"] == "Descubrieron BEBIDAS" and "sigan comprando" in bebidas["accion"]
        r = await emi.get("/clientes-vip/gestion/grupo", params={"clave": "descubrieron:BEBIDAS"})
        assert r.status_code == 200 and 'filename="vip_grupo_descubrieron_bebidas.csv"' in r.headers["content-disposition"]
        assert [linea.split(";")[:2] for linea in r.text.strip().split("\n")[1:]] == [["1", "Descubrieron BEBIDAS"],
                                                                                       ["2", "Descubrieron BEBIDAS"]]
    correr(prueba)


@_con_base
def test_dos_cargas_del_mismo_anio_con_listas_distintas_y_una_cortada(compactaciones):
    """Revisión del 21/12/2026: una carga del mismo 2025 con otra lista de clientes se comparaba como «mismos
    clientes» sin aviso, y una carga cortada era solo una nota al pie que además contaba para siempre."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Cargas", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        a = [_f(k, m, 10_000, 4, "Centro") for k in (1, 2, 3) for m in _meses(date(2025, 1, 1), NOV)]
        await _cargar(emi, a, [])
        x = (await emi.get("/clientes-vip/gestion")).json()
        assert [av["tipo"] for av in x["calidad"]["avisos"]] == []  # un solo archivo: una sola lista
        # Sin totales por categoría ni sucursal en el archivo, no hay «no cuadra» que avisar.
        assert x["cuadra"] == {"categoria": True, "sucursal": True}
        # Otra carga de 2025 con otra lista (1, 2 y 9).
        b = [_f(k, m, 10_000, 4, "Centro") for k in (1, 2, 9) for m in _meses(date(2025, 1, 1), date(2025, 12, 1))]
        r = await emi.post("/clientes-vip/cargas", json={"archivo": "2025 otra lista.csv", "meses": sorted({f[1] for f in b}),
                                                         "filas": len(b)})
        carga = r.json()["id"]
        assert (await emi.post(f"/clientes-vip/cargas/{carga}/filas", json={"filas": b})).status_code == 200
        assert (await emi.post(f"/clientes-vip/cargas/{carga}/terminar", json={"dimensiones": []})).status_code == 200
        x = (await emi.get("/clientes-vip/gestion")).json()
        listas = [av["texto"] for av in x["calidad"]["avisos"] if av["tipo"] == "listas"]
        assert len(listas) == 1 and "1 cliente (33%) tiene compras en 2026 y ninguna en 2025" in listas[0]
        assert "2025: «2025 otra lista.csv»" in listas[0] and "2026: «inventado.csv»" in listas[0]
        # Una carga de noviembre 2025 que se corta después de subir un cliente.
        r = await emi.post("/clientes-vip/cargas", json={"archivo": "nov 2025 cortado.csv", "meses": ["2025-11"], "filas": 3})
        cortada = r.json()["id"]
        assert (await emi.post(f"/clientes-vip/cargas/{cortada}/filas",
                               json={"filas": [_f(1, "2025-11", 99_000, 4, "Centro")]})).status_code == 200
        x = (await emi.get("/clientes-vip/gestion")).json()
        cortes = [av["texto"] for av in x["calidad"]["avisos"] if av["tipo"] == "carga_cortada"]
        assert len(cortes) == 1 and cortes[0].startswith("Hay datos de noviembre 2025 que vienen de una carga que no terminó")
        assert "«nov 2025 cortado.csv»" in cortes[0]
        # Mirando un mes que no toca, no avisa.
        x = (await emi.get("/clientes-vip/gestion", params={"mes": "2026-06"})).json()
        assert not [av for av in x["calidad"]["avisos"] if av["tipo"] == "carga_cortada"]
    correr(prueba)


@_con_base
def test_la_frecuencia_pide_los_6_meses_y_nombra_solo_los_que_faltan(compactaciones):
    """Revisión del 21/12/2026: sin octubre 2026 el grupo se inflaba (y su CSV también); con un mes que no está
    la lista salía vacía con 200; y el «falta» nombraba un mes que estaba cargado."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Frecuencia", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        meses = [m for m in _meses(date(2025, 1, 1), NOV) if m != "2026-10"]
        filas = [_f(k, m, 10_000, 6 if m < "2026-01" else 4, "Centro") for k in (1, 2) for m in meses]
        await _cargar(emi, filas, [])
        x = (await emi.get("/clientes-vip/gestion")).json()
        frecuencia = next(gr for gr in x["grupos"] if gr["clave"] == "frecuencia")
        assert (frecuencia["clientes"], frecuencia["falta"]) == (None, "Hace falta cargar octubre 2026 para comparar.")
        for mes in ("2026-11", "2030-01"):
            assert (await emi.get("/clientes-vip/gestion/grupo", params={"clave": "frecuencia", "mes": mes})).status_code == 404
        # Enero 2026: falta noviembre y diciembre 2024 (enero 2025 sí está).
        x = (await emi.get("/clientes-vip/gestion", params={"mes": "2026-01"})).json()
        frecuencia = next(gr for gr in x["grupos"] if gr["clave"] == "frecuencia")
        assert frecuencia["falta"] == "Hace falta cargar noviembre 2024 y diciembre 2024 para comparar."
        # Con los 6 meses, sí.
        x = (await emi.get("/clientes-vip/gestion", params={"mes": "2026-09"})).json()
        frecuencia = next(gr for gr in x["grupos"] if gr["clave"] == "frecuencia")
        assert (frecuencia["clientes"], frecuencia["falta"]) == (2, None)
    correr(prueba)


@_con_base
def test_la_frecuencia_no_se_mide_con_el_mes_que_todavia_no_termino(compactaciones, monkeypatch):
    """Revisión final del 21/12/2026: con el mes en curso (un archivo bajado a mitad de mes) sus días salen de menos,
    los que vienen seguido pasaban la regla sin haber bajado y esa lista se podía bajar para Salesforce."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Mes En Curso", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        # El 1 y el 2 vienen 8 días por mes; de noviembre 2026 el archivo trae hasta el 20: 2 días.
        await _cargar(emi, [_f(k, m, 10_000, 2 if m == "2026-11" else 8, "Centro")
                            for k in (1, 2) for m in _meses(date(2025, 8, 1), NOV)], [])
        monkeypatch.setattr(g, "hoy_en_uruguay", lambda: date(2026, 11, 20))
        x = (await emi.get("/clientes-vip/gestion")).json()
        frecuencia = next(gr for gr in x["grupos"] if gr["clave"] == "frecuencia")
        assert (frecuencia["clientes"], frecuencia["venta_en_juego"]) == (None, None)
        assert frecuencia["falta"] == ("Noviembre 2026 todavía no terminó: la frecuencia se compara con meses enteros "
                                       "(elegí un mes que ya terminó).")
        for params in ({"clave": "frecuencia"}, {"clave": "frecuencia", "mes": "2026-11"}):
            r = await emi.get("/clientes-vip/gestion/grupo", params=params)
            assert r.status_code == 404 and "todavía no terminó" in r.json()["detail"], r.text
        # Octubre ya terminó: se mide, y nadie vino menos.
        x = (await emi.get("/clientes-vip/gestion", params={"mes": "2026-10"})).json()
        frecuencia = next(gr for gr in x["grupos"] if gr["clave"] == "frecuencia")
        assert (frecuencia["clientes"], frecuencia["falta"]) == (0, None)
        assert (await emi.get("/clientes-vip/gestion/grupo", params={"clave": "frecuencia", "mes": "2026-10"})).status_code == 200
        # Con noviembre terminado, esos 2 días son de verdad: los dos bajaron.
        monkeypatch.setattr(g, "hoy_en_uruguay", lambda: date(2026, 12, 21))
        x = (await emi.get("/clientes-vip/gestion")).json()
        frecuencia = next(gr for gr in x["grupos"] if gr["clave"] == "frecuencia")
        assert (frecuencia["clientes"], frecuencia["falta"]) == (2, None)
        r = await emi.get("/clientes-vip/gestion/grupo", params={"clave": "frecuencia"})
        assert r.status_code == 200 and r.text.count("\n") == 3
    correr(prueba)


@_con_base
def test_canal_y_marca_propia_salen_de_los_totales_del_mes(compactaciones):
    """Revisión del 21/12/2026: vip_mes_dimension trae canal y marca propia y el informe no los usaba."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Canal", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        filas = [_f(1, m, 10_000, 4, "Centro") for m in ("2025-11", "2026-11")]
        dims = [_dim("2025-11", "canal", "Tienda Inglesa", 9_000, 1), _dim("2025-11", "canal", "E-commerce", 1_000, 1),
                _dim("2026-11", "canal", "Tienda Inglesa", 7_000, 1), _dim("2026-11", "canal", "E-commerce", 3_000, 1),
                _dim("2025-11", "marca_propia", "Marca propia", 2_000, 1), _dim("2025-11", "marca_propia", "Otras marcas", 8_000, 1),
                _dim("2026-11", "marca_propia", "Marca propia", 3_000, 1), _dim("2026-11", "marca_propia", "Otras marcas", 7_000, 1)]
        await _cargar(emi, filas, dims)
        x = (await emi.get("/clientes-vip/gestion")).json()
        assert [(c["valor"], c["venta"], c["venta_antes"], c["peso"], c["peso_antes"]) for c in x["canales"]] == [
            ("Tienda Inglesa", 7_000, 9_000, 70.0, 90.0), ("E-commerce", 3_000, 1_000, 30.0, 10.0)]
        assert [(c["valor"], c["peso"], c["peso_antes"]) for c in x["marca_propia"]] == [
            ("Otras marcas", 70.0, 80.0), ("Marca propia", 30.0, 20.0)]
    correr(prueba)


@_con_base
def test_febrero_bisiesto_contra_uno_comun_compara_la_venta_por_dia(compactaciones):
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Bisiesto", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar(emi, [_f(1, "2024-02", 29_000, 29, "Centro"), _f(1, "2025-02", 28_000, 28, "Centro")],
                      [_dim("2024-02", "sucursal", "Centro", 29_000), _dim("2025-02", "sucursal", "Centro", 28_000)])
        x = (await emi.get("/clientes-vip/gestion", params={"mes": "2025-02"})).json()
        assert x["por_dia"] and x["dias"] == {"mes": 28, "anterior": 29}
        # Mil pesos por día en los dos: no cambió (sin el ajuste parecería que cayó 3,4%).
        assert x["resumen"]["venta"] == {"ahora": 28_000, "antes": 28_000, "diferencia": 0, "variacion": 0.0}
        assert x["sucursales"][0]["diferencia"] == 0
        assert x["descomposicion"]["total"] == 0
        # Revisión del 21/12/2026: sin el año anterior no hay comparación «por día» (febrero 2024 no tiene 2023).
        x = (await emi.get("/clientes-vip/gestion", params={"mes": "2024-02"})).json()
        assert not x["hay_anterior"] and not x["por_dia"]
    correr(prueba)


# ---------------------------------------------------------------------------
# Rápido (revisión de rendimiento del 21/12/2026): pocas consultas y el informe guardado ya armado
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Etapa 3: el informe de un grupo del filtro general
# ---------------------------------------------------------------------------

# Lo que el informe de un grupo tiene que calcular para el grupo (lo demás o es del archivo entero o va en
# no_se_puede). Si se suma un bloque al informe, esta prueba obliga a decir de qué lado va.
_FILTRADOS = {"serie", "resumen", "descomposicion", "categorias", "canales", "marca_propia", "segmentos", "grupos",
              "expuestos", "valentina", "recuperar", "sucursal_principal", "predicciones", "cuadra"}
_DEL_ARCHIVO = {"mes", "ultimo_mes", "primer_mes", "anterior", "hay_anterior", "dias", "por_dia", "ausentes",
                "definiciones", "notas", "filtro", "no_se_puede"}


async def _con_un_grupo(d, emi, gerente):
    """Los datos de la prueba de punta a punta, lo de Valentina y el perfil de noviembre 2026 (INVENTADO: el 1 y el
    4 de Ecommerce, el 2 y el 3 de Salón). Sin cubo: las categorías del grupo «se están armando»."""
    from app.models.clientes_vip import VipClientePerfil
    from app.services.vip_resumenes import perfil as pf

    todos = _meses(date(2025, 9, 1), NOV)
    filas = [_f(1, m, 10_000, 4, "Centro") for m in todos]
    filas += [_f(2, m, 20_000 if m < "2026-09" else 12_000, 6 if m < "2026-09" else 2, "Costa") for m in todos]
    filas += [_f(3, m, 8_000, 2, "Costa", "PERFUMERIA=5000;ALMACEN=3000") for m in todos if m <= "2026-07"]
    filas += [_f(4, "2026-11", 5_000, 1, "Pocitos")]
    dims = [_dim("2025-11", "categoria", "ALMACEN", 33_000, 3), _dim("2026-11", "categoria", "ALMACEN", 27_000, 3),
            _dim("2025-11", "canal", "E-commerce", 1_000), _dim("2026-11", "canal", "E-commerce", 2_000),
            _dim("2025-11", "marca_propia", "Marca propia", 3_800), _dim("2026-11", "marca_propia", "Marca propia", 2_700)]
    await _cargar(emi, filas, dims)
    r = await emi.post("/clientes-vip/valentina/clientes", json={"mes": "2026-11", "filas": [
        {"id_cliente": 1, "riesgo_abandono": 0.05}, {"id_cliente": 2, "riesgo_abandono": 0.45, "dejo": "PERFUMERIA"},
        {"id_cliente": 3, "riesgo_abandono": 0.9, "dejo": "PERFUMERIA, Almacén", "proxima_categoria": "BEBIDAS",
         "probabilidad_proxima": 0.5, "potencial_mensual": 3_000}]})
    assert r.status_code == 200, r.text
    blob = pf.armar_perfil("2026-11", ["Centro", "Costa", "Pocitos"], True, {
        "ids": [1, 2, 3, 4], "sucursal": [0, 1, 1, 2], "canal": [1, 0, 0, 1], "estado": [1, 3, 5, 2],
        "quintil": [2, 5, 1, 3], "tipo": [2, 2, 2, 2], "online": [60, 10, 0, 90], "venta_12m": [1, 2, 3, 4]})
    async with d.Sesion() as s:
        s.add(VipClientePerfil(mes=NOV, datos=blob, huella="inventada", version=2, clientes=4, bytes=len(blob)))
        await s.commit()


@_con_base
def test_un_grupo_con_todos_da_lo_mismo_que_sin_filtro(compactaciones):
    """El informe de un grupo que tiene a todos los clientes da, en lo que se filtra, lo mismo que sin filtro: la
    misma consulta, con el filtro adentro."""
    import json as json_

    from app.core.alcance import hoy_en_uruguay

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Grupo", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        gerente = await _persona(d, "Gerente Grupo", permisos=(vip.PERMISO_VER,))
        await _con_un_grupo(d, emi, gerente)
        async with d.Sesion() as s:
            hoy = hoy_en_uruguay()
            sin = await g.gestion(s, NOV, hoy)
            base = json_.loads(g.a_json(sin))
            grupo = g.Grupo(ids=[1, 2, 3, 4], base=base, cod={}, info={"clave": "todos"},
                            meses=[vip.mes_de(x["mes"]) for x in base["serie"]])
            con = json_.loads(g.a_json(await g.gestion(s, NOV, hoy, grupo)))
        for k in ("serie", "resumen", "descomposicion", "segmentos", "grupos", "expuestos", "valentina", "recuperar",
                  "sucursal_principal", "hay_anterior", "dias", "por_dia", "definiciones"):
            assert con[k] == base[k], k
        # El canal y la marca propia del grupo salen de la venta de cada cliente: los pesos, pero sin margen.
        assert {c["valor"]: c["venta"] for c in con["canales"]}["E-commerce"] == 0
        assert all(c["margen_pct"] is None for c in con["canales"] + con["marca_propia"])
        assert con["predicciones"]["de"] == 4 and con["predicciones"]["con_analisis"] == 3
        assert con["predicciones"]["alto_riesgo"] == 2 and con["predicciones"]["venta_esperada"]["mes"] == "2026-12"
    correr(prueba)


@_con_base
def test_cada_bloque_del_informe_de_un_grupo_esta_filtrado_o_lo_dice(compactaciones):
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Bloques", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        gerente = await _persona(d, "Gerente Bloques", permisos=(vip.PERMISO_VER,))
        await _con_un_grupo(d, emi, gerente)
        mira = Cliente(d.http, gerente)
        r = await mira.get("/clientes-vip/gestion?canal=ecommerce")
        assert r.status_code == 200, r.text
        x = r.json()
        for k in x:
            assert k in _FILTRADOS or k in _DEL_ARCHIVO or k in x["no_se_puede"], k
        assert set(x["no_se_puede"]) == set(g.NO_SE_FILTRA) | {"categorias"}
        assert "se están armando" in x["no_se_puede"]["categorias"]          # sin cubo todavía
        # Ecommerce: el 1 y el 4. Noviembre 2026: 10.000 + 5.000; un año antes, solo el 1.
        assert x["resumen"]["venta"] == {"ahora": 15_000, "antes": 10_000, "diferencia": 5_000, "variacion": 50.0}
        assert x["filtro"]["sobre"] == "Sobre 2 de 4 clientes VIP (50,0%), como estaban en noviembre 2026"
        assert [s["segmento"] for s in x["segmentos"]] and all(gr["clientes"] in (None, 0, 1) for gr in x["grupos"]
                                                                if gr["clave"] != "frecuencia")
        assert {e["id_cliente"] for e in x["expuestos"]} <= {1, 4}
        # Salón: el 2 y el 3, los de Valentina en riesgo.
        y = (await mira.get("/clientes-vip/gestion?canal=salon")).json()
        assert y["predicciones"]["alto_riesgo"] == 2 and y["predicciones"]["proximas"][0]["categoria"] == "BEBIDAS"
        # Con la sucursal y otro corte, la etapa 1 se filtra igual; las categorías (del cubo) dicen qué hacer.
        z = (await mira.get("/clientes-vip/gestion?canal=salon&sucursal=Costa")).json()
        assert z["filtro"]["clientes"] == 2 and "sacá uno" in z["no_se_puede"]["categorias"]
    correr(prueba)


def test_la_0120_engancha_despues_de_la_0119_y_cierra_la_tabla_por_fuera():
    import importlib.util
    import pathlib

    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0120_informe_vip_guardado.py"
    spec = importlib.util.spec_from_file_location("m0120", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert (m.revision, m.down_revision) == ("0120", "0119")
    texto = ruta.read_text(encoding="utf-8")
    # Es un derivado de los datos VIP: como en la 0102, nada para la API de datos de Supabase.
    assert "ENABLE ROW LEVEL SECURITY" in texto and "REVOKE ALL ON public.vip_gestion_guardada FROM anon, authenticated" in texto
    from app.models.clientes_vip import VipGestionFiltrada, VipGestionGuardada
    # La 0123 (etapa 3) no la toca: el informe de un grupo va en su propia tabla, así volver al código de la etapa 2
    # sin bajar la migración no rompe su guardado (ON CONFLICT (version, mes)).
    assert [c.name for c in VipGestionGuardada.__table__.primary_key] == ["version", "mes"]
    assert [c.name for c in VipGestionFiltrada.__table__.primary_key] == ["version", "mes", "filtro"]
    texto_0123 = (ruta.parent / "0123_perfil_vip_y_filtro.py").read_text(encoding="utf-8")
    assert "vip_gestion_guardada" not in texto_0123.split("def upgrade")[1]
    assert "REVOKE ALL ON public.{tabla} FROM anon, authenticated" in texto_0123


class _Consultas:
    """Cuenta las consultas a las tablas de Clientes VIP mientras está prendido (las de la sesión no cuentan)."""

    def __init__(self):
        self.vistas: list[str] = []

    def _ver(self, conn, cursor, statement, *_):
        if "vip_" in statement:
            self.vistas.append(statement)

    def __enter__(self):
        from sqlalchemy import event
        from sqlalchemy.engine import Engine
        event.listen(Engine, "before_cursor_execute", self._ver)
        return self

    def __exit__(self, *_):
        from sqlalchemy import event
        from sqlalchemy.engine import Engine
        event.remove(Engine, "before_cursor_execute", self._ver)


def _ayudas(d, cliente):
    """Para las pruebas del informe guardado: pedirlo (cuerpo y cuántas consultas VIP), armarlo de nuevo sin lo
    guardado y ver qué quedó guardado."""
    from sqlalchemy import text

    async def pedir(params=None):
        with _Consultas() as c:
            r = await cliente.get("/clientes-vip/gestion", params=params)
        assert r.status_code == 200, r.text
        return r.content, len(c.vistas)

    async def armado_de_nuevo(mes=None):
        async with d.Sesion() as s:
            return g.a_json(await g.gestion(s, mes))

    async def guardados():
        async with d.Sesion() as s:
            return [m.strftime("%Y-%m") for m in (await s.execute(
                text("SELECT mes FROM vip_gestion_guardada ORDER BY creado"))).scalars().all()]

    return pedir, armado_de_nuevo, guardados


@_con_base
def test_el_informe_armado_queda_guardado_hasta_que_cambian_los_datos(compactaciones, monkeypatch):
    """Revisión de rendimiento del 21/12/2026: el informe se armaba en cada pedido con 17 consultas (1,5 a 2,3 s
    con la base en Supabase). Ahora se arma con 2 o 3 y queda guardado: mientras los datos no cambian, traerlo es
    una consulta. Lo guardado es lo mismo, byte por byte, que armarlo de nuevo, y deja de valer con cada cosa
    que cambia el informe: una carga (al empezar, en cada tanda y al terminar), lo que publica Valentina, el mes
    de hoy y otra versión del código."""
    import json

    from sqlalchemy import text

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Guardado", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        todos = _meses(date(2025, 9, 1), NOV)
        filas = [_f(k, m, 10_000 * k, 6 if m < "2026-09" else 2, "Centro", "PERFUMERIA=4000;ALMACEN=6000")
                 for k in (1, 2, 3) for m in todos]
        dims = [_dim(m, "categoria", c, v, 3) for m in ("2025-11", "2026-10", "2026-11")
                for c, v in (("ALMACEN", 36_000), ("PERFUMERIA", 24_000))]
        await _cargar(emi, filas, dims)
        pedir, armado_de_nuevo, guardados = _ayudas(d, emi)

        # La primera vez se arma con pocas consultas (buscarlo, todo junto y guardarlo; antes eran 17) y queda guardado.
        primero, consultas = await pedir()
        assert consultas <= 4
        assert primero == await armado_de_nuevo()
        assert await guardados() == ["2026-11"]
        # Las siguientes: una consulta y lo mismo byte por byte. Pedir el último mes por su nombre es el mismo informe.
        assert await pedir() == (primero, 1)
        assert await pedir({"mes": "2026-11"}) == (primero, 1)
        octubre, consultas = await pedir({"mes": "2026-10"})
        assert consultas > 1 and octubre == await armado_de_nuevo(date(2026, 10, 1))
        assert await pedir({"mes": "2026-10"}) == (octubre, 1)
        assert await guardados() == ["2026-11", "2026-10"]
        async with d.Sesion() as s:  # derivado de los datos VIP: cerrada para la API de datos de Supabase
            assert (await s.execute(text("SELECT relrowsecurity FROM pg_class WHERE relname = 'vip_gestion_guardada'"))).scalar()

        # Valentina publica lo de cada cliente: se arma de nuevo y lo de antes se borra.
        r = await emi.post("/clientes-vip/valentina/clientes", json={"mes": "2026-11", "filas": [
            {"id_cliente": 3, "riesgo_abandono": 0.6, "dejo": "Perfumería"}]})
        assert r.status_code == 200, r.text
        con_valentina, consultas = await pedir()
        assert consultas > 1 and con_valentina == await armado_de_nuevo()
        assert json.loads(con_valentina)["valentina"]["riesgo_alto"]["clientes"] == 1
        assert await guardados() == ["2026-11"]
        # Su informe (con la predicción que se compara con lo que se vendió).
        r = await emi.post("/clientes-vip/informes", json={
            "mes": "2026-10", "analisis": "### Qué haría\n- Llamar a los que más bajaron (texto inventado de prueba).",
            "prediccion": {"mes": "2026-11", "venta": 50_000, "desde": 40_000, "hasta": 70_000}})
        assert r.status_code == 200, r.text
        con_informe, consultas = await pedir()
        assert consultas > 1 and json.loads(con_informe)["aciertos"][0]["predicho"] == 50_000

        # Una carga: al empezarla, con cada tanda (lo de una carga que no terminó se avisa) y al terminarla.
        r = await emi.post("/clientes-vip/cargas", json={"archivo": "noviembre otra vez.csv", "meses": ["2026-11"], "filas": 3})
        carga = r.json()["id"]
        assert (await pedir())[1] > 1
        r = await emi.post(f"/clientes-vip/cargas/{carga}/filas", json={"filas": [_f(1, "2026-11", 90_000, 6, "Centro")]})
        assert r.status_code == 200, r.text
        x = json.loads((await pedir())[0])
        assert x["resumen"]["venta"]["ahora"] == 90_000 + 20_000 + 30_000
        assert [a["tipo"] for a in x["calidad"]["avisos"]].count("carga_cortada") == 1
        nov = [_f(k, "2026-11", 10_000 * k, 2, "Centro", "PERFUMERIA=4000;ALMACEN=6000") for k in (2, 3)]
        assert (await emi.post(f"/clientes-vip/cargas/{carga}/filas", json={"filas": nov})).status_code == 200
        r = await emi.post(f"/clientes-vip/cargas/{carga}/terminar",
                           json={"dimensiones": [_dim("2026-11", "categoria", "ALMACEN", 80_000, 3)]})
        assert r.status_code == 200, r.text
        terminada, consultas = await pedir()
        assert consultas > 1 and terminada == await armado_de_nuevo()
        assert "carga_cortada" not in [a["tipo"] for a in json.loads(terminada)["calidad"]["avisos"]]

        # El mes de hoy: si el último mes cargado es el de hoy, avisa que no terminó, aunque los datos sean los mismos.
        hoy = g.hoy_en_uruguay
        monkeypatch.setattr(g, "hoy_en_uruguay", lambda: date(2026, 11, 20))
        x = json.loads((await pedir())[0])
        assert "mes_incompleto" in [a["tipo"] for a in x["calidad"]["avisos"]]
        monkeypatch.setattr(g, "hoy_en_uruguay", hoy)
        assert (await pedir())[0] == terminada  # (el de noviembre borró al de hoy: era de otra versión)
        assert await pedir() == (terminada, 1)
        # Otra versión del código que arma el informe: lo guardado no vale.
        monkeypatch.setattr(g, "HUELLA_DEL_CODIGO", "otra-version")
        assert (await pedir())[1] > 1

        # Con tope: quedan los últimos que se armaron.
        monkeypatch.setattr(g, "TOPE_GUARDADOS", 2)
        for mes in ("2026-07", "2026-08", "2026-09"):
            await pedir({"mes": mes})
        assert await guardados() == ["2026-08", "2026-09"]
        # Un mes que no está no arma nada ni se guarda.
        assert (await emi.get("/clientes-vip/gestion", params={"mes": "2024-01"})).status_code == 404
        assert await guardados() == ["2026-08", "2026-09"]
    correr(prueba)


@_con_base
def test_si_no_se_puede_guardar_o_buscar_el_informe_sale_igual(compactaciones, monkeypatch):
    """Lo guardado es para ir más rápido: si guardar falla (por ejemplo, la base llena y en solo lectura) o si la
    tabla todavía no existe (la migración corre con el servidor ya atendiendo), el informe sale igual, armado en el
    momento."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Sin Guardar", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar(emi, [_f(k, m, 10_000, 4, "Centro") for k in (1, 2) for m in _meses(date(2025, 9, 1), NOV)],
                      [_dim("2026-11", "sucursal", "Centro", 20_000, 2)])
        pedir, armado_de_nuevo, guardados = _ayudas(d, emi)
        esperado = await armado_de_nuevo()
        assert (await pedir())[0] == esperado
        assert await guardados() == ["2026-11"]
        assert await pedir() == (esperado, 1)

        # Guardar falla: sale igual, y el pedido sigue sano (lo que viene después en la misma sesión anda).
        monkeypatch.setattr(g, "HUELLA_DEL_CODIGO", "otra-version")
        monkeypatch.setattr(g, "_GUARDAR", g._GUARDAR.replace("INSERT INTO vip_gestion_guardada", "INSERT INTO vip_no_existe"))
        assert (await pedir())[0] == esperado
        assert (await pedir({"mes": "2026-10"}))[0] == await armado_de_nuevo(date(2026, 10, 1))
        assert await guardados() == ["2026-11"]  # el de la versión anterior: nada lo reemplazó

        # Todavía no está la tabla: se arma sin guardar, y lo que no está sigue siendo un 404.
        monkeypatch.setattr(g, "_HAY_TABLA", {"vista": False})
        monkeypatch.setattr(g, "_BUSCAR", g._BUSCAR.replace("vip_gestion_guardada", "vip_no_existe"))
        assert (await pedir())[0] == esperado
        assert (await emi.get("/clientes-vip/gestion", params={"mes": "2024-01"})).status_code == 404
    correr(prueba)


@_con_base
def test_la_misma_sucursal_escrita_distinto_no_es_una_que_falta_y_otra_nueva(compactaciones):
    """Ivan (21/12/2026): en el archivo de noviembre 2026 la sucursal vino como «ATLANTICO» y antes como «Atlantico».
    El panel decía que no vino una y que apareció otra, y la comparación contaba toda su venta de los dos lados."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Nombres", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        todos = _meses(date(2025, 9, 1), NOV)
        filas = [_f(k, m, 10_000, 4, "Centro") for k in (1, 2) for m in todos]
        filas += [_f(k, m, 10_000, 4, "Atlantico" if m < "2026-11" else "ATLANTICO") for k in (3, 4) for m in todos]
        dims = []
        for m in ("2025-11", "2026-10", "2026-11"):
            atl = "Atlantico" if m < "2026-11" else "ATLANTICO"
            dims += [_dim(m, "sucursal", "Centro", 20_000, 2), _dim(m, "sucursal", atl, 20_000, 2),
                     _dim(m, "categoria", "ALMACEN", 40_000, 4)]
        await _cargar(emi, filas, dims)
        x = (await emi.get("/clientes-vip/gestion")).json()
        # Una sola sucursal, con el nombre de noviembre 2026, comparada contra noviembre 2025: no cambió.
        assert sorted((s["valor"], s["diferencia"]) for s in x["sucursales"]) == [("ATLANTICO", 0), ("Centro", 0)]
        assert x["ausentes"]["sucursal"] == []
        assert not any("Atlantico" in a["texto"] or "ATLANTICO" in a["texto"] for a in x["calidad"]["avisos"])
        assert x["cuadra"]["sucursal"] is True
    correr(prueba)


# ---------------------------------------------------------------------------
# Los eventos comerciales del Calendario, medidos con la venta por día (21/12/2026)
# ---------------------------------------------------------------------------

def _venta_por_dia_de_noviembre() -> tuple[list[list], list[list]]:
    """Noviembre 2026 inventado (empieza un domingo): $ 1.000 por día y $ 2.000 los días del mega evento (10 al 14).
    FRUTAS Y VERDURAS es 10% de la venta del día, y 20% los martes de «FyV 30%» (3, 10, 17 y 24)."""
    dias, por_categoria = [], []
    for k in range(1, 31):
        fecha = f"2026-11-{k:02d}"
        total = 2000 if 10 <= k <= 14 else 1000
        fyv = total * (20 if k in (3, 10, 17, 24) else 10) // 100
        dias.append([fecha, total, total // 4, 10, 8])
        por_categoria += [[fecha, "FRUTAS Y VERDURAS", fyv, fyv // 4, 5], [fecha, "ALMACEN", total - fyv, 0, 9]]
    return dias, por_categoria


async def _cargar_con_dias(cliente, filas: list[list], dims: list[dict], dias: list[list], dias_cat: list[list]) -> None:
    meses = sorted({f[1] for f in filas})
    r = await cliente.post("/clientes-vip/cargas", json={"archivo": "con dias inventado.csv", "meses": meses, "filas": len(filas)})
    assert r.status_code == 200, r.text
    carga_id = r.json()["id"]
    assert (await cliente.post(f"/clientes-vip/cargas/{carga_id}/filas", json={"filas": filas})).status_code == 200
    r = await cliente.post(f"/clientes-vip/cargas/{carga_id}/terminar",
                           json={"dimensiones": dims, "dias": dias, "dias_categoria": dias_cat})
    assert r.status_code == 200, r.text


@_con_base
def test_los_eventos_del_mes_salen_del_calendario_y_se_miden_con_la_venta_por_dia(compactaciones):
    """Ivan: «¿esto no podés extraerlo del calendario? Se supone que la aplicación debe conectarse con todo». El
    bloque «Eventos comerciales» lista las acciones comerciales de Tienda Inglesa del Calendario que tocan el mes (no
    las de otro negocio ni las de Retail Media), con el descuento del nombre, agrupadas por tipo, con el mismo mes del
    año anterior; con la venta por día de la carga, cada una medida. Un cambio en el Calendario de esos meses vuelve a
    armar el informe guardado; lo que se planifica para después del último mes cargado, no."""
    import json

    from sqlalchemy import delete as borrar, func, text, update

    from app.models.calendario import CalendarioBarra
    from app.models.clientes_vip import VipDia, VipDiaCategoria

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Eventos", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        todos = _meses(date(2025, 9, 1), NOV)
        filas = [_f(k, m, 10_000 + 5_000 * k if m == "2026-11" else 10_000, 4, "Centro",
                    "FRUTAS Y VERDURAS=3000;ALMACEN=7000") for k in (1, 2) for m in todos]
        dims = [_dim(m, "categoria", c, v, 2) for m in ("2025-11", "2026-10", "2026-11")
                for c, v in (("ALMACEN", 30_000), ("FRUTAS Y VERDURAS", 5_000))]
        dias, dias_cat = _venta_por_dia_de_noviembre()
        await _cargar_con_dias(emi, filas, dims, dias, dias_cat)
        async with d.Sesion() as s:
            assert await s.scalar(select(func.count()).select_from(VipDia)) == 30
            assert await s.scalar(select(func.count()).select_from(VipDiaCategoria)) == 60

        def barra(clave, banda, nombre, desde, hasta, mundo="tienda_inglesa", seccion="comercial"):
            return CalendarioBarra(id=f"br-vip-{clave}", mundo=mundo, seccion=seccion, banda=banda, carril=0, nombre=nombre,
                                   desde=desde, hasta=hasta)

        async with d.Sesion() as s:
            s.add_all([
                barra("mega", "MEGA EVENTO", "Gran evento inventado hasta 20% + 10% CCC", date(2026, 11, 10), date(2026, 11, 14)),
                *(barra(f"fyv{k}", "ACTIVIDADES TACTICAS", "FyV 30%", date(2026, 11, k), date(2026, 11, k)) for k in (3, 10, 17, 24)),
                barra("mailing", "Mailing GRAL", "Mailing inventado + 15% CCC", date(2026, 10, 28), date(2026, 11, 9)),
                # Lo que no es una acción comercial de Tienda Inglesa no va.
                barra("otro", "MEGA EVENTO", "De otro negocio", date(2026, 11, 5), date(2026, 11, 6), mundo="redexpres"),
                barra("retail", "CARRUSEL", "Campaña de Retail Media", date(2026, 11, 5), date(2026, 11, 6), seccion="retail"),
                # El mismo mes del año anterior.
                barra("viejo", "MEGA EVENTO", "Evento viejo inventado", date(2025, 11, 11), date(2025, 11, 16)),
                barra("fyv-viejo", "ACTIVIDADES TACTICAS", "FyV 30%", date(2025, 11, 4), date(2025, 11, 4)),
            ])
            await s.commit()
        pedir, armado_de_nuevo, _ = _ayudas(d, emi)

        cuerpo, _ = await pedir()
        assert cuerpo == await armado_de_nuevo()
        e = json.loads(cuerpo)["eventos"]
        assert (e["mes"], e["acciones"], e["dias"]) == ("2026-11", 6, 30)
        assert e["dias_con_accion"] == 14 + 2                   # del 1 al 14 (mailing, mega y martes) y los martes 17 y 24
        assert e["anterior"] == {"mes": "2025-11", "acciones": 2, "dias_con_accion": 7, "dias": 30}
        assert [gr["banda"] for gr in e["grupos"]] == ["MEGA EVENTO", "Mailing GRAL", "ACTIVIDADES TACTICAS"]
        assert "De otro negocio" not in cuerpo.decode() and "Retail Media" not in cuerpo.decode()
        mega, mailing, tacticas = e["grupos"]
        assert (mega["acciones"], mega["acciones_antes"], mega["dias"], mega["dias_antes"]) == (1, 1, 5, 6)
        gran = mega["eventos"][0]
        assert gran["tramos"] == [["2026-11-10", "2026-11-14"]] and gran["descuento"] == "hasta 20% +10% CCC"
        assert gran["medicion"] == {"de": "venta", "dias": 5, "dias_base": 25, "venta_dia": 2000, "esperada_dia": 1000,
                                    "diferencia": 5000, "variacion": 100.0}
        assert mailing["eventos"][0]["tramos"] == [["2026-10-28", "2026-11-09"]]
        assert mailing["eventos"][0]["medicion"]["variacion"] == 0.0     # contra los días sin mailing ni mega evento
        fyv = tacticas["eventos"][0]
        assert (fyv["nombre"], fyv["dias"], fyv["descuento"], fyv["categoria"]) == ("FyV 30%", 4, "30%", "FRUTAS Y VERDURAS")
        assert (tacticas["acciones"], tacticas["acciones_antes"]) == (4, 1)
        assert fyv["medicion"] == {"de": "categoria", "dias": 4, "dias_base": 26, "venta_dia": 250, "esperada_dia": 125,
                                   "diferencia": 500, "variacion": 100.0, "peso": 20.0, "peso_base": 10.0}
        assert e["falta"] is None
        assert e["venta_por_dia"] == {"dias": 30, "venta": 35_000, "cubre": 100.0, "con_categoria": True}
        assert "Mega evento" in e["regla"] and "categoría" in e["regla_categoria"]
        # Sin un dato de un cliente.
        assert "id_cliente" not in json.dumps(e)

        # Lo guardado: mientras el Calendario no cambie, una consulta.
        assert await pedir() == (cuerpo, 1)
        # Lo que se planifica para después del último mes cargado no lo cambia.
        async with d.Sesion() as s:
            s.add(barra("diciembre", "MEGA EVENTO", "Navidad inventada", date(2026, 12, 5), date(2026, 12, 8)))
            await s.commit()
        assert await pedir() == (cuerpo, 1)
        # Cambiar una acción del mes (el nombre, las fechas), agregar una o borrarla vuelve a armar el informe.
        async with d.Sesion() as s:
            await s.execute(update(CalendarioBarra).where(CalendarioBarra.id == "br-vip-mega")
                            .values(nombre="Gran evento inventado 2x1"))
            await s.commit()
        cambiado, consultas = await pedir()
        assert consultas > 1 and cambiado == await armado_de_nuevo()
        assert json.loads(cambiado)["eventos"]["grupos"][0]["eventos"][0]["descuento"] == "2x1"
        async with d.Sesion() as s:
            await s.execute(update(CalendarioBarra).where(CalendarioBarra.id == "br-vip-viejo")
                            .values(hasta=date(2025, 11, 12)))
            await s.commit()
        x, consultas = await pedir()
        assert consultas > 1 and json.loads(x)["eventos"]["anterior"]["dias_con_accion"] == 3
        async with d.Sesion() as s:
            await s.execute(borrar(CalendarioBarra).where(CalendarioBarra.id == "br-vip-fyv24"))
            await s.commit()
        x, consultas = await pedir()
        assert consultas > 1 and json.loads(x)["eventos"]["acciones"] == 5
        assert await pedir() == (x, 1)

        # Un día que no es de un mes de la carga: no se carga nada.
        r = await emi.post("/clientes-vip/cargas", json={"archivo": "mal.csv", "meses": ["2026-11"], "filas": 1})
        carga = r.json()["id"]
        r = await emi.post(f"/clientes-vip/cargas/{carga}/terminar", json={"dias": [["2026-10-31", 1, 1, 1, 1]]})
        assert r.status_code == 400 and "no es de un mes de esta carga" in r.json()["detail"]

        # Volver a cargar noviembre con un archivo sin el día de cada compra: los días de antes se van (no se mezclan
        # con los del archivo nuevo) y el bloque dice qué falta.
        nov = [f for f in filas if f[1] == "2026-11"]
        r = await emi.post(f"/clientes-vip/cargas/{carga}/filas", json={"filas": nov})
        assert r.status_code == 200, r.text
        solo_nov = [x for x in dims if x["mes"] == "2026-11"]
        r = await emi.post(f"/clientes-vip/cargas/{carga}/terminar", json={"dimensiones": solo_nov})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            assert await s.scalar(select(func.count()).select_from(VipDia)) == 0
            assert await s.scalar(select(func.count()).select_from(VipDiaCategoria)) == 0
        e = json.loads((await pedir())[0])["eventos"]
        assert e["venta_por_dia"] is None and e["acciones"] == 5
        assert e["falta"].startswith("Para medir si cada evento valió la pena falta la venta por día de noviembre 2026")
        assert all(a["medicion"] is None for gr in e["grupos"] for a in gr["eventos"])
        async with d.Sesion() as s:  # derivado de los datos VIP: cerrado para la API de datos de Supabase
            for tabla in ("vip_dia", "vip_dia_categoria"):
                assert (await s.execute(text("SELECT relrowsecurity FROM pg_class WHERE relname = :t"), {"t": tabla})).scalar()
    correr(prueba)


@_con_base
def test_sin_la_tabla_de_la_venta_por_dia_el_informe_sale_igual(compactaciones, monkeypatch):
    """La 0121 corre en Render con el servidor ya atendiendo: mientras la tabla no existe, el informe se arma sin la
    venta por día (y dice que falta), en vez de fallar."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Sin Dias", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar(emi, [_f(k, m, 10_000, 4, "Centro") for k in (1, 2) for m in _meses(date(2025, 9, 1), NOV)],
                      [_dim("2026-11", "sucursal", "Centro", 20_000, 2)])
        monkeypatch.setattr(g, "_HAY_DIAS", {"vista": False})
        monkeypatch.setattr(g, "_TODO", g._TODO.replace("FROM vip_dia\n", "FROM vip_dia_que_no_existe\n"))
        monkeypatch.setattr(g, "HUELLA_DEL_CODIGO", "sin-la-tabla")
        r = await emi.get("/clientes-vip/gestion")
        assert r.status_code == 200, r.text
        e = r.json()["eventos"]
        assert e["venta_por_dia"] is None and e["falta"]
        assert g._HAY_DIAS == {"vista": False}
        # Y el pedido sigue sano: otro mes, en la misma sesión.
        assert (await emi.get("/clientes-vip/gestion", params={"mes": "2026-10"})).status_code == 200
    correr(prueba)
