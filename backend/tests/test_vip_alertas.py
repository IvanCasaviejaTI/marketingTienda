"""Las alertas de Clientes VIP (30/12/2026), lo puro: qué cliente entra en cada una, qué no entra, qué dice el motivo y
cómo se sale. Clientes INVENTADOS, sin base."""
from __future__ import annotations

import numpy as np
import pytest

from app.services import clientes_vip_alertas_reglas as r
from app.services.vip_etapa6 import alertas as a
from app.services.vip_resumenes import perfil as pf

M = 24                      # enero 2025 a diciembre 2026
BASE = 2025 * 12
CATS = ["Almacén", "Pollo", "Carnes", "Limpieza"]


def _entrada(clientes: list[dict], *, hay=None, cerrados: int = M, meses: int = M, cats=CATS, sub=None) -> a.Entrada:
    """Cada cliente: `v`, su venta por mes; `d`, sus días por mes; `c`, {categoría: venta por mes} (sin eso, todo Almacén).
    Se le suman 40 clientes parejos para que cada categoría tenga un «normal»."""
    parejos = [{"v": [400] * meses, "d": [6] * meses, "c": {k: [100] * meses for k in cats}} for _ in range(40)]
    todos = clientes + parejos
    V = np.zeros((len(todos), meses), np.int32)
    D = np.zeros((len(todos), meses), np.int16)
    C = np.zeros((len(todos), len(cats), meses), np.int32)
    for i, x in enumerate(todos):
        V[i], D[i] = x["v"], x.get("d", [8 if v else 0 for v in x["v"]])
        for k, v in (x.get("c") or {cats[0]: x["v"]}).items():
            C[i, cats.index(k)] = v
    return a.Entrada(ids=np.arange(900_001, 900_001 + len(todos)), base=BASE, V=V, D=D, C=C, categorias=list(cats),
                     hay=np.ones(meses, bool) if hay is None else np.array(hay, bool), cerrados=cerrados, **(sub or {}))


def _mirar(cliente: dict, **k) -> dict:
    """Lo del primer cliente en el último mes cerrado."""
    e = _entrada([cliente], **k)
    x = a.del_mes(e, e.cerrados - 1, a.pausas(e))
    return {c: x[c][0] for c in ("tipos", "estado", "plata", "pausa", "pausa_antes", "promedio", "dias_ahora", "dias_antes",
                                 "cat", "cat_antes", "cat_ahora")} | {"que": r.tipos_de(int(x["tipos"][0])),
                                                                     "como": r.ESTADOS[int(x["estado"][0])]}


def test_el_que_compra_siempre_y_deja_de_venir():
    x = _mirar({"v": [1000] * 21 + [0] * 3})
    assert x["que"][0] == "pausa" and x["como"] == "alerta"
    assert x["pausa"] == 3 and x["pausa_antes"] == 0
    assert x["plata"] == x["promedio"] == 833                            # compró 10 de los 12 meses de antes de diciembre
    assert _mirar({"v": [1000] * 23 + [0]})["que"][0] == "pausa"


def test_el_surtido_grande_cada_tanto_no_salta_por_su_pausa():
    # «Hizo un surtido grande y tiene comida en el freezer»: compra un mes sí y dos no, desde siempre.
    cada_tres = [3000 if m % 3 == 0 else 0 for m in range(M)]
    x = _mirar({"v": cada_tres})
    assert "pausa" not in x["que"] and x["pausa"] == 2 and x["pausa_antes"] == 2
    assert x["como"] == "su_pausa"
    # …pero si la pausa se pasa de la más larga suya, sí.
    x = _mirar({"v": cada_tres[:21] + [0, 0, 0]})
    assert x["que"][0] == "pausa" and (x["pausa"], x["pausa_antes"]) == (5, 2)


def test_mucho_menos_que_el_mismo_mes_del_anio_anterior():
    x = _mirar({"v": [1000] * 23 + [300]})
    assert x["que"] == ["mes"] and x["plata"] == 700
    # La mitad justa no es «menos de la mitad», y uno que ya había comprado poco ese mes del año pasado tampoco salta.
    assert _mirar({"v": [1000] * 23 + [500]})["que"] == []
    flojo = [1000] * 24
    flojo[11] = flojo[23] = 300                                          # todos los diciembres afloja
    assert _mirar({"v": flojo})["que"] == []


def test_viene_menos_dias():
    x = _mirar({"v": [1000] * M, "d": [13] * 21 + [5] * 3})
    assert x["que"] == ["dias"] and x["dias_antes"] == 13 and x["dias_ahora"] == 5
    # De 3 días a poco más de uno no es una alerta: hacen falta 2 días menos.
    assert _mirar({"v": [1000] * M, "d": [3] * 21 + [2, 1, 1]})["que"] == []


def test_se_le_cayo_el_pollo():
    # El ejemplo de Ivan: compraba mucho pollo y ahora lleva la mitad.
    pollo, almacen = [1000] * 21 + [400] * 3, [1500] * M
    x = _mirar({"v": [p + q for p, q in zip(pollo, almacen)], "c": {"Pollo": pollo, "Almacén": almacen}})
    assert x["que"] == ["categoria"] and CATS[x["cat"]] == "Pollo"
    assert (x["cat_antes"], x["cat_ahora"], x["plata"]) == (1000, 400, 600)
    # Una categoría chica (menos del 10% de lo suyo) no alarma.
    chica = [50] * 21 + [0] * 3
    assert _mirar({"v": [1500 + c for c in chica], "c": {"Limpieza": chica, "Almacén": almacen}})["que"] == []
    # …ni una que compra solo en verano: los mismos 3 meses del año anterior tampoco la llevaba.
    verano = [900 if m % 12 in (0, 1, 2) else 0 for m in range(M)]
    assert _mirar({"v": [1500 + c for c in verano], "c": {"Carnes": verano, "Almacén": almacen}})["que"] == []


def test_una_categoria_que_no_vino_en_el_archivo_no_es_una_caida():
    e = _entrada([{"v": [2000] * M, "c": {"Pollo": [1000] * M, "Almacén": [1000] * M}}])
    e.C[:, CATS.index("Pollo"), 21:] = 0                                 # los tres últimos archivos vinieron sin pollo
    x = a.del_mes(e, M - 1, a.pausas(e))
    assert not (x["tipos"] & r.BIT["categoria"]).any()


def test_compro_en_el_mes_de_hoy_y_sale_solo():
    # «Si esa persona estaba en riesgo y ahora me cayó un ticket de esa persona, ya no está más en riesgo.»
    v = [1000] * 20 + [0, 0, 0]
    assert _mirar({"v": v + [0]}, cerrados=23)["que"][0] == "pausa"
    x = _mirar({"v": v + [650]}, cerrados=23)
    assert "pausa" not in x["que"] and "mes" not in x["que"]
    # Un mes a medias nunca hace entrar a nadie.
    assert _mirar({"v": [1000] * 23 + [10]}, cerrados=23)["que"] == []


def test_al_nuevo_no_se_lo_compara_y_al_que_empezo_hace_poco_no_se_le_cuentan_meses_de_mas():
    assert _mirar({"v": [0] * 22 + [900, 0]})["como"] == "nuevo"
    x = _mirar({"v": [0] * 18 + [1000] * 5 + [0]})
    assert x["promedio"] == 1000 and x["que"] == ["pausa"]
    assert _mirar({"v": [0] * M})["como"] == "sin_compras"
    assert _mirar({"v": [1000] * 6 + [0] * 18})["como"] == "sin_compras"  # 12 meses sin nada: ya no hay qué comparar


def test_un_mes_sin_cargar_no_es_un_mes_sin_compras():
    hay = [True] * M
    hay[15] = False
    e = _entrada([{"v": [1000] * 15 + [0] + [1000] * 8}], hay=hay)
    assert a.meses_que_se_pueden(e) == [12, 13, 14]
    lleva, antes, _ = a.pausas(e)
    assert lleva[0].max() == 0 and antes[0].max() == 0


def test_todo_junto_los_totales_la_historia_y_las_listas():
    clientes = [{"v": [1000] * 21 + [0] * 3}, {"v": [1000] * 23 + [300]}, {"v": [1000] * 22 + [100, 1000]}]
    resumen, blobs = a.calcular(_entrada(clientes))
    assert [m["mes"] for m in resumen["meses"]] == [f"2026-{m:02d}" for m in range(1, 13)]
    ultimo = resumen["meses"][-1]
    # Lo agregado no tiene ningún número de cliente.
    assert "90000" not in str(resumen)
    claves = [k for k, _, _ in blobs]
    assert "alertas:2026-12" in claves and "alertas:2026-01" in claves and "alertas:categorias" in claves
    meta, col = pf.desempaquetar(dict((k, b) for k, b, _ in blobs)["alertas:2026-12"])
    tipos, desde = list(col["tipos"]), list(col["desde"])
    assert [r.tipos_de(t) for t in tipos[:3]] == [["pausa", "mes"], ["mes"], []]
    assert r.mes_de_abs(desde[0]) == "2026-10" and r.mes_de_abs(desde[1]) == "2026-12" and desde[2] == 0
    assert meta["mes"] == "2026-12" and ultimo["mes"] == "2026-12"
    # El tercero estuvo en noviembre y en diciembre volvió a lo suyo.
    _, nov = pf.desempaquetar(dict((k, b) for k, b, _ in blobs)["alertas:2026-11"])
    assert r.tipos_de(nov["tipos"][2]) == ["mes"]


def test_un_anio_justo_de_datos_no_alcanza():
    resumen, blobs = a.calcular(_entrada([{"v": [1000] * 12, "d": [5] * 12}], meses=12, cerrados=12))
    assert not resumen.get("meses") and blobs == []


@pytest.mark.parametrize("tipo, datos, dice", [
    ("pausa", {"pausa": 3, "pausa_antes": 0, "promedio": 57820.4},
     "No compra hace 3 meses y hasta ahora compraba todos los meses. Gastaba $ 57.820 por mes."),
    ("pausa", {"pausa": 2, "pausa_antes": 1, "promedio": 1000},
     "No compra hace 2 meses y su pausa más larga había sido de un mes. Gastaba $ 1.000 por mes."),
    ("mes", {"mes": 2026 * 12 + 10, "ahora": 9659, "anio_antes": 77459},
     "En noviembre 2026 compró $ 9.659 y en noviembre 2025 había comprado $ 77.459."),
    ("mes", {"mes": 2026 * 12, "ahora": 0, "anio_antes": 500},
     "En enero 2026 no compró nada y en enero 2025 había comprado $ 500."),
    ("dias", {"dias_ahora": 50, "dias_antes": 134}, "Viene 5 días por mes y venía 13,4."),
    ("categoria", {"categoria": "Pollo", "cat_antes": 200_000, "cat_ahora": 100_000},
     "De Pollo compraba $ 200.000 por mes y ahora compra $ 100.000."),
    ("categoria", {"categoria": "Pollo", "cat_antes": 900, "cat_ahora": 0},
     "De Pollo compraba $ 900 por mes y ahora ya no compra nada."),
])
def test_el_motivo_se_lee_con_sus_numeros(tipo, datos, dice):
    assert r.frase(tipo, datos) == dice


def test_que_hacer_y_los_grupos():
    assert r.que_hacer("categoria", {"categoria": "Pollo"}) == "Un cupón de Pollo, que es lo que dejó de llevar."
    assert "(Carnes)" in r.que_hacer("pausa", {}, "Carnes") and "(" not in r.que_hacer("mes", {})
    assert [r.tipo_de_la_clave(c) for c in ("alerta:pausa", "alerta:todas", "alerta:otra", "riesgo")] == ["pausa", "todas", None, None]
    with pytest.raises(ValueError):
        r.frase("otra", {})


def test_que_parte_de_la_compra_eran_productos_de_una_accion():
    # «En diciembre, el 70% de lo que compró era de Navidad»: para cuando lleguen los tickets con el SKU.
    x = r.parte_en_acciones([("1", 700), ("2", 200), ("3", 100)], {7: {"1"}, 8: {"1", "3"}, 9: {"x"}})
    assert x["total"] == 1000 and x["en_alguna"] == 800 and x["pct"] == 80.0
    assert {y["accion"]: y["pct"] for y in x["acciones"]}[7] == 70.0
    assert r.parte_en_acciones([], {7: {"1"}})["pct"] is None
