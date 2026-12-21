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
    # Sin mirar tildes ni mayúsculas, con lo que va entre paréntesis.
    assert g.categorias_dejadas("Perfumeria (agosto), almacén", CATEGORIAS) == ["PERFUMERÍA", "ALMACEN"]
    # La más larga gana: «bebidas con alcohol» no es también «bebidas».
    assert g.categorias_dejadas("Dejó Bebidas con alcohol", CATEGORIAS) == ["BEBIDAS CON ALCOHOL"]
    assert g.categorias_dejadas("bebidas y bebidas con alcohol", CATEGORIAS) == ["BEBIDAS", "BEBIDAS CON ALCOHOL"]
    # «y» adentro del nombre de una categoría conocida no la parte.
    assert g.categorias_dejadas("frutas y verduras", CATEGORIAS) == ["Frutas y verduras"]
    # Palabras enteras: «ALMACENES» no es «ALMACEN».
    assert g.categorias_dejadas("ALMACENES", CATEGORIAS) == ["ALMACENES"]
    # Si no nombra ninguna conocida, las partes del texto.
    assert g.categorias_dejadas("Dejó: Yogures, Vinos premium (octubre)", CATEGORIAS) == ["YOGURES", "VINOS PREMIUM"]
    assert g.categorias_dejadas(None, CATEGORIAS) == [] and g.categorias_dejadas("  ", CATEGORIAS) == []


def test_el_grupo_de_control_es_la_mitad_y_sale_siempre_igual():
    ids = list(range(1_000, 2_001))  # 1.001 clientes
    control = g.repartir_control(ids, "riesgo")
    assert len(control) == 500 and control <= set(ids)
    # Lo mismo en otro orden y con repetidos: el mismo control.
    assert g.repartir_control(list(reversed(ids)) + ids[:10], "riesgo") == control
    # Otro grupo, otro reparto (un cliente que está en dos grupos no cae siempre del mismo lado).
    assert g.repartir_control(ids, "frecuencia") != control
    # Parejo: no se lleva a los números de cliente más bajos ni a los más altos.
    assert 0.4 < sum(1 for i in control if i < 1_500) / len(control) < 0.6
    assert g.repartir_control([7], "riesgo") == set() and g.repartir_control([], "riesgo") == set()


def test_la_lista_para_salesforce_lleva_id_grupo_y_control_a_prueba_de_formulas():
    texto = "".join(g.csv_del_grupo("=Dejaron ALMACEN", "dejaron:=ALMACEN", [3, 1, 2, 4]))
    lineas = texto.strip().split("\n")
    assert lineas[0] == "id_cliente;grupo;control"
    assert [x.split(";")[0] for x in lineas[1:]] == ["3", "1", "2", "4"]
    assert all(x.split(";")[1] == "'=Dejaron ALMACEN" for x in lineas[1:])
    assert sorted(x.split(";")[2] for x in lineas[1:]) == ["0", "0", "1", "1"]


def test_nombres_de_los_grupos_y_de_sus_archivos():
    assert g.nombre_del_grupo("riesgo") == "Alto riesgo de abandono"
    assert g.nombre_del_grupo("frecuencia") == "Bajaron la frecuencia"
    assert g.nombre_del_grupo("dejaron:PERFUMERÍA") == "Dejaron PERFUMERÍA"
    for malo in ("dejaron:", "otro", ""):
        with pytest.raises(ValueError):
            g.nombre_del_grupo(malo)
    assert g.nombre_de_archivo("Dejaron Frutas y verduras / Almacén") == "vip_grupo_dejaron_frutas_y_verduras_almacen.csv"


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


def test_sin_problemas_no_hay_avisos():
    serie = _serie_continua(date(2025, 11, 1), NOV)
    presentes = {"categoria": {m: {"ALMACEN", "BEBIDAS"} for m in serie}, "sucursal": {m: {"Centro"} for m in serie}}
    avisos = g.avisos_de_calidad(mes=NOV, meses=sorted(serie), serie=serie, presentes=presentes,
                                 suma_dimension={"categoria": 100_000, "sucursal": 100_000})
    assert avisos == []


def test_avisa_lo_que_falta_lo_que_aparece_lo_vacio_y_los_saltos():
    serie = _serie_continua(date(2025, 10, 1), NOV)
    del serie[date(2026, 3, 1)]  # un mes que no se cargó
    serie[NOV] = _mes(clientes=70, con_marca_propia=0, venta_marca_propia=0, venta_ecommerce=20_000, margen_no_positivo=6)
    oct26, nov25 = date(2026, 10, 1), date(2025, 11, 1)
    presentes = {
        "categoria": {NOV: {"ALMACEN"}, oct26: {"ALMACEN", "FARMACIA"}, nov25: {"ALMACEN", "FARMACIA"}},
        "sucursal": {NOV: {"Centro", "Centro Nuevo"}, oct26: {"Centro", "Costa"}, nov25: {"Centro", "Costa"}},
    }
    avisos = g.avisos_de_calidad(mes=NOV, meses=sorted(serie), serie=serie, presentes=presentes,
                                 suma_dimension={"categoria": 95_000, "sucursal": 100_000})
    textos = [a["texto"] for a in avisos]
    assert [a["tipo"] for a in avisos] == ["meses", "categoria", "sucursal", "sucursal", "vacio", "salto", "salto",
                                           "totales", "clientes", "margen"]
    assert textos[0].startswith("Faltan meses en el medio: marzo 2026.")
    assert textos[1] == "Este mes no vino la categoría FARMACIA, que estaba en octubre 2026 y en noviembre 2025."
    assert textos[2].startswith("Este mes no vino la sucursal Costa")
    assert textos[3].startswith("Apareció la sucursal Centro Nuevo, que no estaba en octubre 2026 ni en noviembre 2025.")
    assert textos[4] == ("La venta de marca propia vino en cero para todos los clientes en noviembre 2026, "
                         "y otros meses sí vino con datos.")
    assert textos[5].startswith("La parte de e-commerce pasó de 10,0% a 20,0% contra octubre 2026")
    assert textos[6].startswith("La parte de marca propia pasó de 12,5% a 0,0%")
    assert "suman $ 95.000 y la venta VIP del mes es $ 100.000 (5,0% de diferencia)" in textos[7]
    assert textos[8].startswith("Compraron 70 clientes, 30% menos que en octubre 2026")
    assert textos[9].startswith("6 clientes que compraron (9%) tienen margen cero o negativo")


def test_un_campo_que_nunca_vino_lo_dice_una_vez():
    serie = {m: _mes(con_smart=0, venta_smart=0) for m in (date(2026, 10, 1), NOV)}
    avisos = g.avisos_de_calidad(mes=NOV, meses=sorted(serie), serie=serie, presentes={}, suma_dimension={})
    assert [a["texto"] for a in avisos] == [
        "La venta Smart vino en cero para todos los clientes en todos los meses: el archivo no trae ese dato."]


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
        assert set(faltan) == {"riesgo", "dejaron:"} and "probabilidad de abandono" in faltan["riesgo"]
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
        assert [(c["valor"], c["diferencia"]) for c in x["categorias"]] == [("ALMACEN", -6_000), ("PERFUMERIA", -5_000)]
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
                          "dejaron:PERFUMERIA": (2, 13_750), "dejaron:ALMACEN": (1, 8_250)}
        assert all(gr["regla"] and gr["accion"] and gr["falta"] is None for gr in x["grupos"])
        assert next(gr for gr in x["grupos"] if gr["clave"] == "dejaron:ALMACEN")["accion"].startswith(
            "Cupón o recordatorio de ALMACEN")
        # Los de más venta expuesta: lo que compraban por trimestre × la probabilidad de abandono.
        assert [(e["id_cliente"], e["venta_expuesta"]) for e in x["expuestos"]] == [(2, 27_000), (3, 14_400), (1, 1_500)]
        assert x["expuestos"][0]["accion"] == "Llamarlo"
        assert x["valentina"]["riesgo_alto"] == {"clientes": 2, "venta_3m": 36_000}
        assert x["valentina"]["proxima"] == [{"categoria": "BEBIDAS", "clientes": 1, "potencial_mensual": 3_000,
                                              "probabilidad": 0.5}]
        assert x["aciertos"] == [{"mes": "2026-11", "predicho": 30_000, "real": 27_000, "error": 11.1,
                                  "dentro_del_rango": True}]
        assert x["recuperar"] == {"clientes": 1, "venta": 24_000}
        # La calidad: falta perfumería, apareció Pocitos, e-commerce y Smart nunca vinieron.
        assert [a["tipo"] for a in x["calidad"]["avisos"]] == ["categoria", "sucursal", "vacio", "vacio"]
        assert "PERFUMERIA, que estaba en noviembre 2025" in x["calidad"]["avisos"][0]["texto"]
        assert x["calidad"]["ultima_carga"]["archivo"] == "inventado.csv"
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
        assert sorted(linea.split(";")[2] for linea in lineas[1:]) == ["0", "1"]
        assert (await mira.get("/clientes-vip/gestion/grupo", params={"clave": "frecuencia", "mes": "2026-11"})).text.count("\n") == 3
        for malo in ("dejaron:FARMACIA", "otro"):
            assert (await mira.get("/clientes-vip/gestion/grupo", params={"clave": malo})).status_code == 404
        async with d.Sesion() as s:
            registro = (await s.execute(select(AuditLog).where(AuditLog.user_id == gerente.id).order_by(AuditLog.id))).scalars().all()
        assert [(a.action, a.resource_id, a.details) for a in registro] == [
            ("clientes_vip.grupo.bajar", "dejaron:PERFUMERIA", {"clientes": 2}),
            ("clientes_vip.grupo.bajar", "frecuencia", {"clientes": 2, "mes": "2026-11"}),
        ]

        # Sin el permiso, nada; la agencia, tampoco.
        for c in (nadie, Cliente(d.http, d.a1)):
            assert (await c.get("/clientes-vip/gestion")).status_code in (403, 404)
            assert (await c.get("/clientes-vip/gestion/grupo", params={"clave": "riesgo"})).status_code in (403, 404)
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
    correr(prueba)
