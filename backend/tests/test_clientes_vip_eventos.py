"""Los eventos comerciales del Calendario en el informe de Clientes VIP (21/12/2026).

Ivan: «¿esto no podés extraerlo del calendario? Se supone que la aplicación
debe conectarse con todo». Lo puro de app/services/clientes_vip_eventos.py: el
descuento leído del nombre, la categoría de una acción, el cruce de fechas, las
acciones agrupadas por tipo y la estimación con la venta por día; y la lectura
de la venta por día que manda la carga. Los nombres de acciones son como los
del Calendario; todas las ventas son inventadas.
"""
from datetime import date, timedelta

import pytest

from app.services import clientes_vip as vip
from app.services import clientes_vip_eventos as ev

NOV = date(2026, 11, 1)  # empieza un domingo: los martes son 3, 10, 17 y 24


def _d(dia: int, mes: date = NOV) -> date:
    return mes.replace(day=dia)


# ---------------------------------------------------------------------------
# El descuento, leído del nombre
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("nombre, descuento", [
    ("FIESTA DE ESPAÑA hasta 20% + 10% CCC", "hasta 20% +10% CCC"),
    ("FyV 30%", "30%"),
    ("P&C 30%", "30%"),
    ("ROMPE PRECIOS LIMPIEZA +15% SCOTIA", "+15% Scotia"),
    ("ESPECIAL ROMPE PRECIOS CONGELADOS + 15% SCOTIA CCC", "+15% Scotia CCC"),
    ("Mailing Fiesta de Alemania + 15 % CCC", "+15% CCC"),
    ("CATÁLOGO CANASTAS NAVIDEÑAS 44 pag SCOTIA CCC 20%", "20% Scotia CCC"),
    ("TIENDACHECKS - SCOTIA 15% EXTRA", "15% extra Scotia"),
    ("Dias Scotia Club card -Black HASTA 40% OFF CCC", "hasta 40% CCC"),
    ("RPFDS + noquis 29%off", "29%"),
    ("BTS 32 - 25% CCC", "25% CCC"),
    ("Aniversario 2da al 40%/50%/60%/70% 2x1 (Categorías- MARCA) + BANCO", "2da al 40%/50%/60%/70% · 2x1"),
    ("Especial Parrilla y Vinos - 4 PÁGINAS 4x2- (+SCOTIA)", "4x2"),
    ("SEMANA DEL CELÍACO 12,5% en todo", "12,5%"),
])
def test_el_descuento_se_lee_del_nombre(nombre, descuento):
    assert ev.descuento_del_nombre(nombre) == descuento


@pytest.mark.parametrize("nombre", ["RPFDS", "BF", "extension web y fisico", "100% NATURAL", "Pack 6x500 ml", "BTS 32 pag",
                                    "", None])
def test_sin_descuento_en_el_nombre_no_se_inventa(nombre):
    assert ev.descuento_del_nombre(nombre) is None


# ---------------------------------------------------------------------------
# La categoría de una acción
# ---------------------------------------------------------------------------

CATEGORIAS = ["ALMACEN", "BEBIDAS", "BEBIDAS CON ALCOHOL", "FRUTAS Y VERDURAS", "LIMPIEZA", "PERFUMERÍA", "Congelados"]


@pytest.mark.parametrize("nombre, categoria", [
    ("FyV 30%", "FRUTAS Y VERDURAS"),
    ("F y V 30%", "FRUTAS Y VERDURAS"),
    ("Frutas y verduras 25%", "FRUTAS Y VERDURAS"),
    ("ROMPE PRECIOS LIMPIEZA +15% SCOTIA", "LIMPIEZA"),
    ("ESPECIAL ROMPE PRECIOS CUIDADO PERSONAL+15% SCOTIA", "PERFUMERÍA"),
    ("30% CONGELADOS", "Congelados"),
    # Lo que no dice cuál es, o dice algo más amplio que una categoría: sin categoría.
    ("P&C 30%", None),
    ("F & P 30%", None),
    ("P 30%", None),
    ("MEGA PROMO BEBIDAS 15% CCC", None),       # «BEBIDAS» y «BEBIDAS CON ALCOHOL»: no se sabe cuál
    ("RPFDS (CARNE)", None),                    # el rompe precios del fin de semana: es de todo
    ("RPFDS +1 pag limpieza", None),
    ("Mailing DDN NF + 20% ccc TODA LA JUGUETERIA Y DEPORTES", None),
    ("FyV y limpieza 20%", None),               # dos categorías
    ("MASCOTAS: +20% EXTRA SCOTIA", None),      # no hay MASCOTAS en el archivo
])
def test_la_categoria_de_una_accion_solo_si_el_nombre_la_dice_con_seguridad(nombre, categoria):
    assert ev.categoria_del_evento(nombre, CATEGORIAS) == categoria


def test_sin_categorias_del_archivo_no_hay_categoria():
    assert ev.categoria_del_evento("FyV 30%", []) is None


# ---------------------------------------------------------------------------
# Las fechas
# ---------------------------------------------------------------------------

def test_el_cruce_de_una_accion_con_el_mes():
    assert ev.fin_de_mes(NOV) == date(2026, 11, 30)
    assert ev.fin_de_mes(date(2026, 12, 1)) == date(2026, 12, 31)
    assert ev.fin_de_mes(date(2028, 2, 1)) == date(2028, 2, 29)
    # Las dos puntas se incluyen, como en el Calendario.
    assert ev.cruce(date(2026, 10, 28), _d(9), NOV) == (NOV, _d(9))
    assert ev.cruce(_d(25), date(2026, 12, 5), NOV) == (_d(25), _d(30))
    assert ev.cruce(date(2026, 10, 1), date(2026, 10, 31), NOV) is None
    assert ev.cruce(_d(30), _d(30), NOV) == (_d(30), _d(30))
    assert ev.cruce(date(2026, 12, 1), date(2026, 12, 1), NOV) is None
    # Los días del mes de varios tramos, sin repetir.
    assert ev.dias_en_el_mes([(date(2026, 10, 30), _d(2)), (_d(2), _d(3))], NOV) == {_d(1), _d(2), _d(3)}


# ---------------------------------------------------------------------------
# Las acciones del mes, agrupadas por tipo
# ---------------------------------------------------------------------------

BARRAS = [
    ("ACTIVIDADES TACTICAS", "FyV 30%", _d(3), _d(3)),
    ("ACTIVIDADES TACTICAS", "FyV 30%", _d(10), _d(10)),
    ("ACTIVIDADES TACTICAS", "FyV  30%", _d(17), _d(17)),          # escrito con dos espacios: la misma
    ("ACTIVIDADES TACTICAS", "RPFDS", _d(5), _d(8)),
    ("Mailing GRAL", "FIESTA INVENTADA + 15% CCC", date(2026, 10, 28), _d(9)),
    ("MEGA EVENTO", "Gran evento inventado", _d(10), _d(14)),
    ("Seasonal 1", "Exhibición inventada", _d(20), _d(29)),
    ("Una banda nueva", "Algo inventado", _d(30), date(2026, 12, 4)),
    ("MEGA EVENTO", "De octubre", date(2026, 10, 1), date(2026, 10, 3)),  # no toca noviembre
]


def test_las_acciones_del_mes_por_tipo_y_las_que_se_repiten_juntas():
    a = ev.agrupar(BARRAS, NOV, CATEGORIAS)
    assert a["acciones"] == 8                       # cada barra del Calendario que toca el mes
    assert a["dias"] == 30
    # 1-14 (mailing, tácticas y el mega), 17, 20-29 y 30.
    assert a["dias_con_accion"] == 14 + 1 + 10 + 1
    # De lo más grande a lo de todos los días; lo desconocido al final.
    assert [g["banda"] for g in a["grupos"]] == ["MEGA EVENTO", "Mailing GRAL", "Seasonal 1", "ACTIVIDADES TACTICAS",
                                                 "Una banda nueva"]
    tacticas = a["grupos"][3]
    assert (tacticas["acciones"], tacticas["dias"]) == (4, 7)
    fyv, rpfds = tacticas["eventos"]
    assert fyv["nombre"] == "FyV 30%" and fyv["dias"] == 3
    assert fyv["tramos"] == [["2026-11-03", "2026-11-03"], ["2026-11-10", "2026-11-10"], ["2026-11-17", "2026-11-17"]]
    assert (fyv["descuento"], fyv["categoria"]) == ("30%", "FRUTAS Y VERDURAS")
    assert (rpfds["descuento"], rpfds["categoria"], rpfds["dias"]) == (None, None, 4)
    mailing = a["grupos"][1]["eventos"][0]
    # Las fechas de verdad (cruza de mes) y los días que caen en este.
    assert mailing["tramos"] == [["2026-10-28", "2026-11-09"]] and mailing["dias"] == 9
    assert mailing["descuento"] == "+15% CCC"
    assert a["grupos"][4]["eventos"][0]["dias"] == 1


def test_un_mes_sin_acciones():
    a = ev.agrupar(BARRAS, date(2026, 8, 1))
    assert a == {"acciones": 0, "dias_con_accion": 0, "dias": 31, "grupos": []}


# ---------------------------------------------------------------------------
# La estimación con la venta por día
# ---------------------------------------------------------------------------

def _mes_parejo(venta: float = 1000, dias: int = 30, mes: date = NOV) -> dict[date, float]:
    return {mes + timedelta(days=k): venta for k in range(dias)}


def test_la_venta_de_los_dias_de_la_accion_contra_los_dias_sin_ella_del_mismo_dia_de_la_semana():
    venta = _mes_parejo()
    # Los sábados venden el doble: el evento de un sábado se compara con los otros sábados, no con el promedio.
    for dia in (7, 14, 21, 28):
        venta[_d(dia)] = 2000
    venta[_d(14)] = 3000                                      # el sábado del evento vendió 50% más que los otros
    m = ev.estimar_venta(venta, {_d(13), _d(14)}, set())       # viernes y sábado
    assert m == {"dias": 2, "dias_base": 28, "venta_dia": 2000, "esperada_dia": 1500, "diferencia": 1000,
                 "variacion": 33.3}
    # Sin el día de la semana en la base (una acción de todos los lunes), no se compara con los otros días: no se
    # estima.
    lunes = {d for d in venta if d.weekday() == 0}
    assert ev.estimar_venta(venta, lunes, set()) is None


# Ventas inventadas que dependen solo del día de la semana (de lunes a domingo): ninguna acción cambia nada.
POR_DIA_DE_LA_SEMANA = (900, 1000, 1025, 1050, 1100, 1800, 1400)
LUNES = {_d(k) for k in (2, 9, 16, 23, 30)}
MARTES = {_d(k) for k in (3, 10, 17, 24)}


def _segun_el_dia() -> dict[date, float]:
    return {d: POR_DIA_DE_LA_SEMANA[d.weekday()] for d in _mes_parejo()}


def test_una_accion_de_todos_los_lunes_no_se_compara_con_otros_dias_de_la_semana():
    """«P&C 30%» cae los 5 lunes de noviembre en el Calendario. Comparada con el promedio de martes a domingo
    (sábados incluidos) daba «$ 900 por día contra $ 1.239 esperados (-27,4%)», que era solo el efecto del lunes."""
    venta = _segun_el_dia()
    assert ev.dias_de_la_semana_sin_base(venta, LUNES, set()) == [0]
    assert ev.estimar_venta(venta, LUNES, set()) is None
    a = ev.agrupar([("ACTIVIDADES TACTICAS", "P&C 30%", d, d) for d in sorted(LUNES)], NOV, CATEGORIAS)
    ev.medir(a, venta, {})
    pyc = a["grupos"][0]["eventos"][0]
    assert pyc["dias"] == 5 and pyc["medicion"] is None
    assert pyc["sin_medir"] == "Se repite todos los lunes del mes: no quedan lunes sin ella para comparar."
    # Con lunes sin la acción para comparar, la misma venta da 0%: el número es de la acción, no del día.
    m = ev.estimar_venta(venta, {_d(2), _d(9)}, set())
    assert (m["venta_dia"], m["esperada_dia"], m["diferencia"], m["variacion"]) == (900, 900, 0, 0.0)
    m = ev.estimar_venta(venta, {_d(k) for k in range(5, 9)}, set())          # de jueves a domingo
    assert (m["diferencia"], m["variacion"]) == (0, 0.0)


def test_la_de_todos_los_martes_sin_venta_de_su_categoria_y_la_de_dos_dias_de_la_semana():
    venta = _segun_el_dia()
    barras = [("ACTIVIDADES TACTICAS", "FyV 30%", d, d) for d in sorted(MARTES)]
    barras += [("ACTIVIDADES TACTICAS", "Lunes y martes inventado", d, d) for d in sorted(LUNES | MARTES)]
    a = ev.agrupar(barras, NOV, CATEGORIAS)
    # Sin la venta por día de Frutas y verduras se mediría con la venta VIP: no quedan martes sin ella.
    ev.medir(a, venta, {})
    por_nombre = {e["nombre"]: e for e in a["grupos"][0]["eventos"]}
    assert por_nombre["FyV 30%"]["medicion"] is None
    assert por_nombre["FyV 30%"]["sin_medir"] == "Se repite todos los martes del mes: no quedan martes sin ella para comparar."
    assert por_nombre["Lunes y martes inventado"]["sin_medir"] == (
        "Se repite todos los lunes y martes del mes: no quedan lunes ni martes sin ella para comparar.")
    # Con la venta por día de la categoría, se mide por su peso (no depende del día de la semana).
    fyv = {d: 0.10 * v for d, v in venta.items()}
    ev.medir(a, venta, {"FRUTAS Y VERDURAS": fyv})
    por_nombre = {e["nombre"]: e for e in a["grupos"][0]["eventos"]}
    assert (por_nombre["FyV 30%"]["medicion"]["de"], por_nombre["FyV 30%"]["medicion"]["variacion"]) == ("categoria", 0.0)


def test_sin_lunes_para_comparar_porque_los_otros_son_de_un_mega_evento_o_no_tienen_venta():
    venta = _segun_el_dia()
    cuatro = LUNES - {_d(30)}
    # El último lunes es de un Mega evento.
    assert ev.estimar_venta(venta, cuatro, {_d(28), _d(29), _d(30)}) is None
    motivo = ("No quedan lunes sin esta acción (ni un Mega evento) con venta cargada para comparar: contra otros días "
              "de la semana, la diferencia sería del día y no de la acción.")
    assert ev.motivo_sin_medir(venta, cuatro, {_d(28), _d(29), _d(30)}) == motivo
    # El último lunes no tiene venta cargada.
    del venta[_d(30)]
    assert ev.estimar_venta(venta, cuatro, set()) is None
    assert ev.motivo_sin_medir(venta, cuatro, set()) == motivo
    a = ev.agrupar([("MEGA EVENTO", "Mega inventado", _d(28), _d(30))]
                   + [("ACTIVIDADES TACTICAS", "Lunes inventado", d, d) for d in sorted(cuatro)], NOV)
    ev.medir(a, _segun_el_dia(), {})
    lunes = a["grupos"][1]["eventos"][0]
    assert lunes["medicion"] is None and lunes["sin_medir"] == motivo


def test_los_dias_de_un_mega_evento_no_entran_en_la_base_y_los_dias_sin_dato_no_son_cero():
    venta = _mes_parejo()
    for dia in range(10, 15):
        venta[_d(dia)] = 5000                                 # el mega evento
    del venta[_d(30)]                                         # un día sin venta cargada
    mega = {_d(dia) for dia in range(10, 15)}
    m = ev.estimar_venta(venta, {_d(3)}, mega)
    assert (m["esperada_dia"], m["variacion"], m["dias_base"]) == (1000, 0.0, 23)
    # La acción solo tiene días sin dato: nada que estimar.
    assert ev.estimar_venta(venta, {_d(30)}, mega) is None


def test_con_menos_de_tres_dias_para_comparar_no_se_estima():
    venta = {_d(k): 1000 for k in (1, 2, 3, 8)}               # domingo, lunes, martes y el domingo siguiente
    assert ev.estimar_venta(venta, {_d(1), _d(2)}, set()) is None
    assert ev.estimar_venta(venta, {_d(1)}, set())["dias_base"] == 3


def test_la_categoria_contra_el_peso_que_tiene_los_otros_dias():
    total = _mes_parejo()
    total[_d(10)] = 2000                                      # un martes de mega evento
    fyv = {d: 0.10 * v for d, v in total.items()}             # 10% de la venta los días sin la acción…
    martes = {_d(3), _d(10), _d(17), _d(24)}
    for d in martes:
        fyv[d] = 0.20 * total[d]                              # …y 20% los días de «FyV 30%»
    m = ev.estimar_categoria(total, fyv, martes, martes)
    assert m == {"dias": 4, "dias_base": 26, "venta_dia": 250, "esperada_dia": 125, "diferencia": 500,
                 "variacion": 100.0, "peso": 20.0, "peso_base": 10.0}
    # Sin venta de la categoría los otros días, no hay peso con qué comparar.
    assert ev.estimar_categoria(total, {d: fyv[d] for d in martes}, martes, martes) is None


def test_medir_cada_accion_y_decir_por_que_no_se_pudo():
    total = _mes_parejo()
    for dia in range(10, 15):
        total[_d(dia)] = 2000
    fyv = {d: 0.10 * v for d, v in total.items()}
    for dia in (3, 10, 17):
        fyv[_d(dia)] = 0.20 * total[_d(dia)]
    del total[_d(30)]
    a = ev.agrupar(BARRAS, NOV, CATEGORIAS)
    ev.medir(a, total, {"FRUTAS Y VERDURAS": fyv})
    por_nombre = {e["nombre"]: e for g in a["grupos"] for e in g["eventos"]}
    mega = por_nombre["Gran evento inventado"]["medicion"]
    assert (mega["de"], mega["venta_dia"], mega["esperada_dia"], mega["variacion"]) == ("venta", 2000, 1000, 100.0)
    fyv_m = por_nombre["FyV 30%"]["medicion"]
    assert (fyv_m["de"], fyv_m["peso"], fyv_m["peso_base"], fyv_m["variacion"]) == ("categoria", 20.0, 10.0, 100.0)
    # Las de los otros días, contra la base sin el mega evento.
    assert por_nombre["RPFDS"]["medicion"]["esperada_dia"] == 1000
    # El 30 no tiene venta cargada: la acción de ese solo día no se mide, y se dice por qué.
    nueva = por_nombre["Algo inventado"]
    assert nueva["medicion"] is None and nueva["sin_medir"] == "Sin venta cargada de esos días."
    # Sin venta por día, nada se mide y no hay motivo por acción (el bloque dice lo que falta).
    b = ev.agrupar(BARRAS, NOV, CATEGORIAS)
    ev.medir(b, {}, {})
    assert all(e["medicion"] is None and e["sin_medir"] is None for g in b["grupos"] for e in g["eventos"])


def test_una_accion_que_cubre_casi_todo_el_mes_no_tiene_con_que_compararse():
    a = ev.agrupar([("Mailing GRAL", "Todo el mes", _d(1), _d(29))], NOV)
    ev.medir(a, _mes_parejo(), {})
    e = a["grupos"][0]["eventos"][0]
    assert e["medicion"] is None and "menos de 3 días" in e["sin_medir"]


def test_el_bloque_del_informe_con_el_anio_anterior_y_lo_que_falta():
    anterior = date(2025, 11, 1)
    barras = BARRAS + [("MEGA EVENTO", "Evento viejo", date(2025, 11, 11), date(2025, 11, 16)),
                       ("Evento NF", "Solo el año pasado", date(2025, 11, 20), date(2025, 11, 20))]
    e = ev.eventos_del_informe(barras=barras, mes=NOV, anterior=anterior, categorias=CATEGORIAS, venta={},
                               por_categoria={}, venta_del_mes=100_000)
    assert e["mes"] == "2026-11" and e["acciones"] == 8
    assert e["anterior"] == {"mes": "2025-11", "acciones": 2, "dias_con_accion": 7, "dias": 30}
    grupos = {g["banda"]: g for g in e["grupos"]}
    assert (grupos["MEGA EVENTO"]["acciones_antes"], grupos["MEGA EVENTO"]["dias_antes"]) == (1, 6)
    assert grupos["Mailing GRAL"]["acciones_antes"] == 0
    # El tipo que hubo el año anterior y este mes no: con cero, al final.
    assert e["grupos"][-1]["banda"] == "Evento NF" and e["grupos"][-1]["acciones"] == 0
    assert e["grupos"][-1]["eventos"] == []
    # Sin venta por día: qué falta, sin datos de clientes ni fechas internas.
    assert e["venta_por_dia"] is None
    assert e["falta"].startswith("Para medir si cada evento valió la pena falta la venta por día de noviembre 2026")
    assert "_dias" not in str(e)
    # Con la venta por día: cuánto cubre de la del mes y la regla escrita.
    e = ev.eventos_del_informe(barras=barras, mes=NOV, anterior=anterior, categorias=CATEGORIAS,
                               venta=_mes_parejo(), por_categoria={}, venta_del_mes=40_000)
    assert e["falta"] is None
    assert e["venta_por_dia"] == {"dias": 30, "venta": 30_000, "cubre": 75.0, "con_categoria": False}
    assert e["regla"] == ev.REGLA_VENTA and "Mega evento" in e["regla"] and "día de la semana" in e["regla"]
    # La regla no promete comparar contra otros días de la semana.
    assert "todos esos días" not in e["regla"] and "todos los lunes), no se estima" in e["regla"]


# ---------------------------------------------------------------------------
# La venta por día que manda la carga
# ---------------------------------------------------------------------------

def test_la_venta_de_cada_dia_que_manda_la_carga():
    meses = {"2026-11": NOV}
    assert vip.fila_de_dia(["2026-11-03", 1000.4, 300, 12, 9], meses) == {
        "fecha": _d(3), "venta": 1000, "margen": 300, "tickets": 12, "clientes": 9}
    assert vip.fila_de_dia_categoria(["2026-11-03", " FRUTAS Y VERDURAS ", 120, 30, 4], meses) == {
        "fecha": _d(3), "categoria": "FRUTAS Y VERDURAS", "venta": 120, "margen": 30, "tickets": 4}
    with pytest.raises(ValueError, match="no es de un mes de esta carga"):
        vip.fila_de_dia(["2026-12-01", 1, 1, 1, 1], meses)
    with pytest.raises(ValueError, match="no es AAAA-MM-DD"):
        vip.fila_de_dia(["03/11/2026", 1, 1, 1, 1], meses)
    with pytest.raises(ValueError, match="5 datos"):
        vip.fila_de_dia(["2026-11-03", 1, 1, 1], meses)
    with pytest.raises(ValueError, match="falta la categoría"):
        vip.fila_de_dia_categoria(["2026-11-03", "", 1, 1, 1], meses)


def test_la_0121_engancha_despues_de_la_0120_y_cierra_las_tablas_por_fuera():
    import importlib.util
    import pathlib

    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0121_venta_vip_por_dia.py"
    spec = importlib.util.spec_from_file_location("m0121", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert (m.revision, m.down_revision) == ("0121", "0120")
    texto = ruta.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in texto and "REVOKE ALL ON public.{tabla} FROM anon, authenticated" in texto
    assert m._TABLAS == ("vip_dia", "vip_dia_categoria")
    from app.models.clientes_vip import VipDia, VipDiaCategoria
    assert [c.name for c in VipDia.__table__.primary_key] == ["fecha"]
    assert [c.name for c in VipDiaCategoria.__table__.primary_key] == ["fecha", "categoria"]
    # Sin un dato de un cliente.
    assert "id_cliente" not in VipDia.__table__.c and "id_cliente" not in VipDiaCategoria.__table__.c
