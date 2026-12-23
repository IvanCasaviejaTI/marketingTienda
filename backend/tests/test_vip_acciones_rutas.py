"""Clientes VIP, etapa 4: las acciones con su grupo de control (app/services/clientes_vip_acciones.py y las rutas
/clientes-vip/acciones). Las de arriba son puras; las de abajo, con la API y una base de verdad (TEST_DATABASE_URL),
adentro de una transacción que se deshace. Todos los datos son INVENTADOS: 400 clientes con números que no existen,
un gasto armado con semilla y un efecto que se sabe de antemano (+4.000 por mes a los que recibieron).

Registrar desde «riesgo» y desde un segmento del filtro general, la lista congelada con el mismo sorteo que «Bajar
lista», que ninguna respuesta JSON trae ids, corregir antes del resultado (409 después) y anular, que se mide sola al
cargar el mes siguiente (y no si el mes no terminó), que se vuelve a medir al recargar, que el riesgo llega con el
perfil, los permisos, el registro de accesos, la seguridad por fila y la 0124 corriendo con el servidor atendiendo.
"""
from __future__ import annotations

import math
import os
import random
from datetime import date

import pytest

from app.services import clientes_vip as vip
from app.services import clientes_vip_acciones as acc
from app.services import clientes_vip_efecto as ef
from app.services import clientes_vip_gestion as g
from app.services.vip_resumenes import perfil as pf

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from sqlalchemy import select, text
    from test_tablero_agencia_api import Cliente, _persona, correr

HOY = date(2026, 12, 22)
IDS = [9_100_001 + 7 * k for k in range(400)]           # números inventados
MESES = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
EFECTO = 4_000


# ---------------------------------------------------------------------------
# Lo puro del servicio
# ---------------------------------------------------------------------------

def test_la_lista_congelada_tiene_el_sorteo_de_la_lista_para_salesforce():
    blob, orden, marcas = acc.armar_lista([30, 10, 20, 10], "riesgo")
    assert orden == [10, 20, 30] and marcas == [int(g.en_control("riesgo", i)) for i in orden]
    ids, control = acc.leer_lista(blob)
    assert list(ids) == orden and list(control) == marcas
    assert blob[:2] == b"\x1f\x8b"                      # gzip
    # 10.000 clientes: unos 3 bytes por cliente.
    grande, _o, _m = acc.armar_lista(range(5_000_000, 5_020_000, 2), "riesgo")
    assert len(grande) < 10_000 * 4
    with pytest.raises(pf.FormatoDesconocido):
        acc.leer_lista(pf.empaquetar({"tipo": "perfil"}, [("ids", "q", [1])]))


def test_el_csv_de_una_accion_es_como_el_de_un_grupo():
    ids = [11, 12, 13, 14]
    marcas = [int(g.en_control("dejaron:ALMACEN", i)) for i in ids]
    de_la_accion = "".join(acc.csv_de_la_accion("=Cupón; almacén", ids, marcas)).splitlines()
    del_grupo = "".join(g.csv_del_grupo("=Cupón; almacén", "dejaron:ALMACEN", ids)).splitlines()
    assert de_la_accion == del_grupo
    assert de_la_accion[1].startswith('11;"\'=Cupón; almacén";')     # a prueba de fórmulas
    assert acc.nombre_de_archivo(7, "Cupón de Navidad") == "vip_accion_7_cupon_de_navidad.csv"


def _fila(i, estado="medida", clave="riesgo", desde="2026-10-05", hasta="2026-10-20", control_clave=None,
          diferencia=1_000.0, ee=400.0, r=200, c=200, filtro="", superpuesta=()):
    return {"id": i, "estado": estado, "grupo": {"tipo": ef.tipo_de_grupo(clave), "nombre": "Alto riesgo",
                                                  "filtro": filtro},
            "_control_clave": control_clave or clave,
            "_despues": frozenset(ef.ventanas(date.fromisoformat(desde), date.fromisoformat(hasta)).despues),
            "recibieron": r, "control": c, "superpuesta": list(superpuesta),
            "resultado": {"venta": {"diferencia": diferencia, "ee": ee}} if estado == "medida" else None}


def test_se_pisan_las_del_mismo_sorteo_que_se_miden_con_los_mismos_meses_y_tienen_clientes_en_comun():
    # El mail del 1 al 15/10 y el SMS del 20 al 30/10 al mismo grupo, con el mismo sorteo: las fechas no se pisan, pero
    # las dos se miden con octubre y noviembre (los datos son por mes) y su resultado es el de las dos juntas.
    mail, sms = _fila(1, desde="2026-10-01", hasta="2026-10-15"), _fila(2, desde="2026-10-20", hasta="2026-10-30")
    assert acc.superpuestas([mail, sms]) == {1: [2], 2: [1]}
    # Una de noviembre comparte noviembre con las dos (lo de después de las de octubre).
    nov = _fila(3, desde="2026-11-02", hasta="2026-11-10")
    assert acc.superpuestas([mail, sms, nov]) == {1: [2, 3], 2: [1, 3], 3: [1, 2]}
    # Una de diciembre ya no (se mide con diciembre y enero); una anulada, tampoco.
    dic = _fila(4, desde="2026-12-01", hasta="2026-12-10")
    anulada = _fila(5, estado="anulada", desde="2026-10-01", hasta="2026-10-30")
    pisadas = acc.superpuestas([mail, dic, anulada])
    assert 4 not in pisadas and 5 not in pisadas
    # Otro sorteo (una acción nueva al mismo grupo lleva el suyo): cada una mide lo suyo.
    otro = _fila(6, desde="2026-10-20", hasta="2026-10-30", control_clave="riesgo" + acc.SORTEO + "2")
    assert acc.superpuestas([mail, otro]) == {}
    # «Alto riesgo (Salón)» y «Alto riesgo (Costa)»: mismo sorteo y mismas fechas, pero ningún cliente en común.
    salon, costa = _fila(7), _fila(8)
    assert acc.superpuestas([salon, costa], lambda a, b: False) == {}
    assert acc.superpuestas([salon, costa], lambda a, b: True) == {7: [8], 8: [7]}


def test_lo_que_rindieron_juntas_cuenta_una_vez_la_misma_evidencia():
    # El mail registrado dos veces (las dos superpuestas): el rango es el de una sola, no el de dos (155/√2).
    una = acc.rendimiento([_fila(1, diferencia=1_000.0, ee=155.0)])
    dos = acc.rendimiento([_fila(1, diferencia=1_000.0, ee=155.0, superpuesta=[2]),
                           _fila(2, diferencia=1_000.0, ee=155.0, superpuesta=[1])])
    assert una["por_tipo"]["riesgo"]["ee"] == dos["por_tipo"]["riesgo"]["ee"] == 155.0
    assert dos["todas"]["acciones"] == 1 and dos["medidas"] == 1 and dos["juntas"] == 1
    # Tres encadenadas (1 con 2, 2 con 3) son una sola; una de otro tipo cuenta aparte.
    filas = [_fila(1, superpuesta=[2]), _fila(2, superpuesta=[1, 3]), _fila(3, superpuesta=[2]),
             _fila(4, estado="anulada"), _fila(5, clave="frecuencia", diferencia=500.0, ee=250.0)]
    r = acc.rendimiento(filas)
    assert r["medidas"] == 2 and r["todas"]["acciones"] == 2 and r["juntas"] == 2
    assert set(r["por_tipo"]) == {"riesgo", "frecuencia"} and r["por_tipo"]["riesgo"]["efecto"] == 1_000.0
    assert r["por_tipo"]["frecuencia"] == ef.combinar([(500.0, 250.0)])


def test_lo_que_rindio_un_segmento_no_se_traslada_a_otro():
    filas = [_fila(1, clave="segmento", filtro="sucursal=salon", diferencia=1_800.0, ee=60.0),
             _fila(2, clave="segmento", filtro="estado=perdido", diferencia=100.0, ee=500.0)]
    r = acc.rendimiento(filas)
    assert set(r["por_segmento"]) == {"sucursal=salon", "estado=perdido"}
    assert r["por_segmento"]["sucursal=salon"]["efecto"] == 1_800.0
    assert r["por_segmento"]["estado=perdido"]["efecto"] == 100.0


def test_una_medida_muy_chica_no_cuenta_como_medida_con_rango():
    r = acc.rendimiento([_fila(1, diferencia=900.0, ee=None, r=9, c=4)])
    assert r["medidas"] == 0 and r["sin_rango"] == 1 and r["sin_rango_por_tipo"] == {"riesgo": 1}
    assert r["todas"] is None and r["por_tipo"] == {}


def test_cada_accion_nueva_a_un_grupo_lleva_su_propio_sorteo():
    base = "riesgo"
    assert acc.siguiente_sorteo(base, []) == "riesgo"
    assert acc.siguiente_sorteo(base, ["riesgo"]) == "riesgo · sorteo 2"
    assert acc.siguiente_sorteo(base, ["riesgo", "riesgo · sorteo 2"]) == "riesgo · sorteo 3"
    # Cuentan también las anuladas (una anulada pudo haberse mandado): nunca repite un sorteo ya usado.
    assert acc.siguiente_sorteo(base, ["riesgo · sorteo 2"]) == "riesgo · sorteo 3"
    # Las de otro grupo no cuentan.
    assert acc.siguiente_sorteo(base, ["riesgo_x", "dejaron:ALMACEN"]) == "riesgo"
    assert acc.ronda_de(base, "riesgo · sorteo 12") == 12 and acc.ronda_de(base, "riesgo · sorteo x") is None
    # Con el sorteo nuevo, cada uno cae de un lado sin importar en qué lado estuvo en la primera: la segunda no
    # arrastra a los que recibieron la primera.
    iguales = sum(g.en_control("riesgo", i) == g.en_control("riesgo · sorteo 2", i) for i in IDS)
    assert 0.4 * len(IDS) < iguales < 0.6 * len(IDS)


def test_el_aviso_de_la_recarga_sigue_en_la_medida_que_rearma_el_perfil():
    from datetime import datetime, timezone

    t0 = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 12, 22, 17, 34, 44, tzinfo=timezone.utc)
    cargas_viejas, cargas_nuevas = {"2026-10": 5, "2026-11": 6}, {"2026-10": 5, "2026-11": 9}
    # Al terminar la recarga de noviembre: cambió la carga de un mes de la medición.
    primera = {"avisos": []}
    acc.avisos_de_la_recarga(primera, cargas_nuevas, acc.Previo("h0", {"cargas": cargas_viejas, "avisos": []}, t0), "h1")
    assert primera["avisos"] == ["recargado"] and primera["medida_antes"] == t0.isoformat()
    # Cinco segundos después, el trabajo de la etapa 2 rearma el perfil de noviembre: se mide otra vez, con las mismas
    # cargas. El aviso sigue, con la medida de antes de la recarga.
    segunda = {"avisos": []}
    acc.avisos_de_la_recarga(segunda, cargas_nuevas, acc.Previo("h1", {**primera, "cargas": cargas_nuevas}, t1), "h2")
    assert segunda["avisos"] == ["recargado"] and segunda["medida_antes"] == t0.isoformat()
    # Sin recarga (llegó el perfil la primera vez): sin aviso.
    sin = {"avisos": []}
    acc.avisos_de_la_recarga(sin, cargas_viejas, acc.Previo("h0", {"cargas": cargas_viejas, "avisos": []}, t0), "h1")
    assert sin["avisos"] == [] and sin["medida_antes"] == t0.isoformat()


def test_un_mes_cargado_antes_de_terminar_o_con_la_carga_cortada_no_sirve_para_medir():
    from datetime import datetime, timedelta, timezone

    nov = date(2026, 11, 1)
    uy = timezone(timedelta(hours=-3))
    assert acc.carga_a_medias(nov, "lista", datetime(2026, 11, 20, 15, 0, tzinfo=uy)) == {"motivo": "antes",
                                                                                        "dia": "2026-11-20"}
    # El 30/11 a las 22 de Montevideo ya es 1/12 en UTC, pero el mes no había terminado.
    assert acc.carga_a_medias(nov, "lista", datetime(2026, 12, 1, 1, 0, tzinfo=timezone.utc))["motivo"] == "antes"
    assert acc.carga_a_medias(nov, "lista", datetime(2026, 12, 2, 9, 0, tzinfo=uy)) is None
    assert acc.carga_a_medias(nov, "cargando", None) == {"motivo": "cargando"}
    assert acc.carga_a_medias(nov, "lista", None) is None             # de antes de anotar la hora de fin
    a_medias = {nov: {"motivo": "antes", "dia": "2026-11-20"}}
    e = acc.espera_de(date(2026, 10, 5), date(2026, 10, 20), {date(2026, 10, 1), nov}, HOY, a_medias)
    assert not e["lista"] and e["a_medias"] == [{"mes": "2026-11", "motivo": "antes", "dia": "2026-11-20"}]
    assert e["texto"] == ("Noviembre 2026 se cargó el 20/11/2026, antes de que terminara el mes (el archivo trae solo "
                          "una parte): se mide cuando se cargue entero.")
    e = acc.espera_de(date(2026, 10, 5), date(2026, 10, 20), {date(2026, 10, 1), nov}, HOY, {nov: {"motivo": "cargando"}})
    assert "no terminó" in e["texto"] and not e["lista"]


def test_la_lista_de_una_accion_vieja_es_la_de_antes_de_su_inicio():
    # La pantalla está en noviembre y la acción fue del 1 al 31/10: la lista se arma con setiembre.
    assert acc.mes_para_la_lista(date(2026, 11, 1), date(2026, 10, 1)) == date(2026, 9, 1)
    assert acc.mes_para_la_lista(date(2026, 11, 1), date(2027, 1, 5)) == date(2026, 11, 1)
    assert acc.mes_para_la_lista(None, date(2026, 10, 1)) == date(2026, 9, 1)
    assert acc.mes_para_la_lista(date(2026, 11, 1), None) == date(2026, 11, 1)
    # Un grupo del análisis de Valentina (siempre el último): si es del mes de inicio o de después, no sirve.
    malo = acc.lista_posterior({"analisis": "2026-11"}, date(2026, 10, 1))
    assert malo["motivo"] == "lista_posterior" and malo["mes"] == "2026-11"
    assert "último análisis de Valentina, de noviembre 2026" in malo["texto"] and "01/10/2026" in malo["texto"]
    assert acc.lista_posterior({"analisis": "2026-10"}, date(2026, 10, 15))["mes"] == "2026-10"
    assert acc.lista_posterior({"analisis": "2026-09", "mes_del_perfil": "2026-09"}, date(2026, 10, 1)) is None


def test_un_grupo_donde_nadie_recibe_o_un_lado_tiene_menos_de_30_no_se_registra():
    assert acc.bloqueo_muy_chico(0, 4)["texto"] == ("Con 4 de control y 0 que reciben no se puede medir: hace falta al "
                                                    "menos 30 de cada lado.")
    assert acc.bloqueo_muy_chico(40, 0)["motivo"] == "muy_chico"
    assert acc.bloqueo_muy_chico(26, 24) is not None and acc.bloqueo_muy_chico(30, 30) is None


def test_el_riesgo_de_un_mes_cargado_sin_el_detalle_dice_que_hay_que_volver_a_cargarlo():
    falta = acc.riesgo_que_falta(date(2026, 11, 1), False)
    assert falta == {"falta": True, "mes": "2026-11", "texto": "Se suma cuando se arme el perfil de noviembre 2026."}
    sin = acc.riesgo_que_falta(date(2026, 11, 1), True)
    assert sin["sin_detalle"] and sin["texto"].startswith("Noviembre 2026 se cargó sin el detalle de productos")
    assert "vuelva a cargar el archivo del mes con el detalle" in sin["texto"]


def test_a_valentina_no_le_llegan_las_anuladas_y_el_tope_es_de_las_vigentes(monkeypatch):
    import asyncio

    def una(i, nombre, estado, desde):
        return {"id": i, "nombre": nombre, "que": "x", "canal": "mail", "desde": desde, "hasta": desde,
                "estado": estado, "recibieron": 200, "control": 200, "grupo": {"nombre": "Alto riesgo"}, "espera": None,
                "anulada": {"cuando": None, "motivo": "Se mandó mal"} if estado == "anulada" else None,
                "superpuesta": [],
                "resultado": {"mes": "2026-11", "texto": "Rindió", "avisos": [],
                              "venta": {"veredicto": "rindio", "diferencia": 900.0, "desde": 100.0, "hasta": 1_700.0},
                              "frecuencia": {}, "siguieron": {}, "riesgo": {"falta": True, "texto": "x"}}
                if estado != "esperando" else None}

    anuladas = [una(100 + k, f"Anulada {k} (inventada)", "anulada", "2026-11-20") for k in range(12)]
    vieja = una(1, "Mail de agosto (inventado)", "medida", "2026-08-03")
    nuevas = [una(200 + k, f"Esperando {k} (inventada)", "esperando", "2026-12-10") for k in range(10)]

    async def listar(_db, *_a, **_k):
        return {"preparando": False, "acciones": nuevas + anuladas + [vieja],
                "rendimiento": dict(acc.RENDIMIENTO_VACIO)}

    monkeypatch.setattr(acc, "listar", listar)
    r = asyncio.run(acc.resumen_para_valentina(object()))
    assert r["total"] == 11 and r["anuladas"] == 12 and r["medidas"] == 1 and len(r["acciones"]) == 10
    assert r["acciones"][0]["nombre"] == "Mail de agosto (inventado)"           # las medidas, primero
    assert all(a["estado"] != "anulada" for a in r["acciones"]) and "buscala por su nombre" in r["nota"]
    # Una anulada que ya estaba medida: sin su resultado.
    assert "resultado" not in acc.para_valentina(anuladas[0]) and acc.para_valentina(anuladas[0])["anulada"]


def test_valentina_no_recibe_montos_de_un_grupo_chico():
    base = {"nombre": "Mail inventado", "que": "Un mail", "canal": "mail", "desde": "2026-10-05", "hasta": "2026-10-20",
            "estado": "medida", "grupo": {"nombre": "Alto riesgo"}, "espera": None, "anulada": None, "superpuesta": [],
            "resultado": {"mes": "2026-11", "texto": "Rindió", "venta": {"veredicto": "rindio", "diferencia": 900.0,
                                                                         "desde": 100.0, "hasta": 1_700.0, "chico": False},
                          "frecuencia": {}, "siguieron": {}, "riesgo": {"falta": True, "texto": "Se suma"}}}
    chica = acc.para_valentina({**base, "recibieron": 40, "control": 8})
    assert chica["resultado"] == {"nota": "Un lado tiene menos de 10 clientes: no doy montos."}
    grande = acc.para_valentina({**base, "recibieron": 40, "control": 30})
    assert grande["resultado"]["venta_por_cliente_por_mes"]["diferencia"] == 900.0
    assert grande["resultado"]["riesgo_pct"] == {"falta": "Se suma"}
    assert "id" not in grande and "huella_lista" not in grande


def test_la_huella_del_resultado_cambia_con_la_carga_o_el_perfil_de_sus_meses():
    m = acc.Marcas(cargas={date(2026, x, 1): 5 for x in range(6, 12)}, perfiles={})
    h = acc.huella_del_resultado(date(2026, 10, 5), date(2026, 10, 20), m)
    assert len(h) == 32
    # Un mes que no usa (junio), no; noviembre (D), sí; el perfil de noviembre (el del riesgo), sí.
    assert acc.huella_del_resultado(date(2026, 10, 5), date(2026, 10, 20),
                                    acc.Marcas({**m.cargas, date(2026, 6, 1): 9}, {})) == h
    assert acc.huella_del_resultado(date(2026, 10, 5), date(2026, 10, 20),
                                    acc.Marcas({**m.cargas, date(2026, 11, 1): 9}, {})) != h
    assert acc.huella_del_resultado(date(2026, 10, 5), date(2026, 10, 20),
                                    acc.Marcas(m.cargas, {date(2026, 11, 1): "abc.2"})) != h


def test_en_que_esta_una_que_todavia_no_se_midio():
    cargados = {date(2026, 10, 1)}
    e = acc.espera_de(date(2026, 10, 5), date(2026, 10, 20), cargados, HOY)
    assert e == {"mes": "2026-11", "termino": True, "faltan": ["2026-11"], "a_medias": [], "lista": False,
                 "texto": "Falta cargar noviembre 2026."}
    e = acc.espera_de(date(2026, 11, 10), date(2026, 11, 20), cargados | {date(2026, 11, 1)}, HOY)
    assert not e["termino"] and e["texto"].startswith("Esperando diciembre 2026")
    assert acc.espera_de(date(2026, 10, 5), date(2026, 10, 20), cargados | {date(2026, 11, 1)}, HOY)["lista"]


# ---------------------------------------------------------------------------
# Los datos inventados
# ---------------------------------------------------------------------------

_B, _C = math.sqrt(math.log(1.7)), math.sqrt(math.log(2) - math.log(1.7))
_A = math.log(10_000) - math.log(2) / 2


def _datos(efecto: int = EFECTO, semilla: int = 42) -> dict[tuple[int, str], tuple[int, int]]:
    """(cliente, mes) → (venta, días con compra). Los que no son de control de «riesgo» compran +efecto por mes y
    un día más en octubre y noviembre; en noviembre no compran el 15% del control y el 5% de los otros."""
    rnd = random.Random(semilla)
    datos = {}
    for i in IDS:
        z = rnd.gauss(0, 1)
        recibe = not g.en_control("riesgo", i)
        for m in MESES:
            venta = math.exp(_A + _B * z + _C * rnd.gauss(0, 1))
            dias = 1 + min(int(venta // 2_500), 12)
            if m in ("2026-10", "2026-11") and recibe:
                venta += efecto
                dias += 1
            if m == "2026-11" and rnd.random() < (0.05 if recibe else 0.15):
                continue
            datos[(i, m)] = (int(venta), dias)
    return datos


def _esperado(datos, despues, antes, clave="riesgo", ids=IDS) -> tuple[dict, dict]:
    """Lo que tiene que dar la consulta, a mano: promedio por mes (0 si no compró), topes en el percentil 99, sumas."""
    filas = []
    for i in ids:
        y = sum(datos.get((i, m), (0, 0))[0] for m in despues) / len(despues)
        x = sum(datos.get((i, m), (0, 0))[0] for m in antes) / len(antes)
        fy = sum(datos.get((i, m), (0, 0))[1] for m in despues) / len(despues)
        fx = sum(datos.get((i, m), (0, 0))[1] for m in antes) / len(antes)
        filas.append((g.en_control(clave, i), y, x, fy, fx))
    t = [ef.percentil([f[k] for f in filas]) for k in (1, 2, 3, 4)]
    lado = {c: [f for f in filas if f[0] == c] for c in (False, True)}
    venta = ef.comparar(ef.sumas_de([(f[1], f[2]) for f in lado[False]], t[0], t[1]),
                        ef.sumas_de([(f[1], f[2]) for f in lado[True]], t[0], t[1]))
    frec = ef.comparar(ef.sumas_de([(f[3], f[4]) for f in lado[False]], t[2], t[3]),
                       ef.sumas_de([(f[3], f[4]) for f in lado[True]], t[2], t[3]))
    return venta, frec


def _fila_de_carga(i: int, m: str, venta: int, dias: int) -> list:
    """[id, mes, venta, margen, unidades, tickets, días, e-commerce, smart, marca propia, sucursal, categorías]"""
    return [i, m, venta, venta // 4, dias * 3, dias, dias, 0, 0, venta // 10, "Sucursal Inventada", f"ALMACEN={venta}"]


async def _cargar(cliente, datos, meses: list[str]) -> None:
    filas = [_fila_de_carga(i, m, v, d) for (i, m), (v, d) in sorted(datos.items()) if m in meses]
    r = await cliente.post("/clientes-vip/cargas", json={"archivo": "inventado.csv", "meses": meses, "filas": len(filas)})
    assert r.status_code == 200, r.text
    carga = r.json()["id"]
    for k in range(0, len(filas), 5_000):
        r = await cliente.post(f"/clientes-vip/cargas/{carga}/filas", json={"filas": filas[k:k + 5_000]})
        assert r.status_code == 200, r.text
    r = await cliente.post(f"/clientes-vip/cargas/{carga}/terminar", json={"dimensiones": []})
    assert r.status_code == 200, r.text


async def _riesgo_de_valentina(cliente, mes: str = "2026-09", ids=IDS) -> None:
    """El análisis de Valentina de ese mes, con todos en riesgo (o los `ids`). Para una acción de octubre, el de
    setiembre: el que había cuando empezó."""
    filas = [{"id_cliente": i, "riesgo_abandono": 0.6 if i in set(ids) else 0.1} for i in IDS]
    r = await cliente.post("/clientes-vip/valentina/clientes", json={"mes": mes, "filas": filas})
    assert r.status_code == 200, r.text


def _perfil(mes: str, estado_de) -> bytes:
    """Un perfil inventado del mes: canal Ecommerce para los de número par, y el estado que diga `estado_de`."""
    n = len(IDS)
    return pf.armar_perfil(mes, ["Sucursal Inventada"], True, {
        "ids": IDS, "sucursal": [0] * n, "canal": [1 if i % 2 == 0 else 0 for i in IDS],
        "estado": [estado_de(i) for i in IDS], "quintil": [3] * n, "tipo": [4] * n, "online": [60] * n,
        "venta_12m": [100_000] * n})


async def _guardar_perfil(d, mes: str, estado_de) -> None:
    from app.models.clientes_vip import VipClientePerfil

    async with d.Sesion() as s:
        await s.execute(text("DELETE FROM vip_cliente_perfil WHERE mes = :m"), {"m": vip.mes_de(mes)})
        datos = _perfil(mes, estado_de)
        s.add(VipClientePerfil(mes=vip.mes_de(mes), datos=datos, huella=f"inv-{mes}", version=2,
                               clientes=len(IDS), bytes=len(datos)))
        await s.commit()


@pytest.fixture
def entorno(monkeypatch):
    """Hoy es el 22/12/2026 (así no cambia con la fecha en que corran), las acciones se miden solas y no se compacta."""
    from app.api.routes import clientes_vip as rutas
    from app.core.config import settings

    monkeypatch.setattr(rutas, "compactar_en_segundo_plano", lambda tablas, xid=None: None)
    monkeypatch.setattr(acc, "hoy_en_uruguay", lambda: HOY)
    monkeypatch.setattr(settings, "VIP_ACCIONES_AUTO", True)
    monkeypatch.setattr(acc, "_LISTAS", type(acc._LISTAS)())
    monkeypatch.setattr(acc, "_EN_MEMORIA", {"ids": 0})
    monkeypatch.setattr(acc, "_COMPARTEN", type(acc._COMPARTEN)())
    monkeypatch.setattr(acc, "_estado", {"corriendo": False, "otra_vez": False})
    return monkeypatch


def _accion(nombre="Cupón de primavera (inventado)", desde="2026-10-05", hasta="2026-10-20", clave="riesgo", **extra):
    return {"nombre": nombre, "que": "Un cupón de 10% en almacén (texto inventado)", "canal": "cupon", "desde": desde,
            "hasta": hasta, "clave": clave, "mes": "2026-10", **extra}


def _sin_ids(texto: str) -> None:
    for i in IDS:
        assert str(i) not in texto, "una respuesta trae un número de cliente"


# ---------------------------------------------------------------------------
# Con la base
# ---------------------------------------------------------------------------

@_con_base
def test_registrar_esperar_el_mes_medir_sola_recargar_y_el_riesgo(entorno):
    from app.models.audit_log import AuditLog

    datos = _datos()

    async def prueba(d):
        entorno.setattr(acc, "_fabrica", d.Sesion)
        emi = Cliente(d.http, await _persona(d, "Emi Acciones", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        caro_u = await _persona(d, "Caro Acciones", permisos=(vip.PERMISO_VER,))
        caro = Cliente(d.http, caro_u)
        await _cargar(emi, datos, MESES[:5])                 # junio a octubre
        await _riesgo_de_valentina(emi)

        # La previa: cuántos reciben, cuántos de control y el mínimo que se va a ver.
        r = await caro.get("/clientes-vip/acciones/previa",
                           params={"clave": "riesgo", "mes": "2026-10", "desde": "2026-10-05", "hasta": "2026-10-20"})
        assert r.status_code == 200, r.text
        p = r.json()
        _sin_ids(r.text)
        n_control = sum(g.en_control("riesgo", i) for i in IDS)
        assert (p["recibirian"], p["control"]) == (len(IDS) - n_control, n_control)
        assert p["meses"] == ["2026-09", "2026-10"] and p["venta"]["minimo"] > 0 and p["para_5"] > 0
        assert p["grupo"] == {"clave": "riesgo", "nombre": "Alto riesgo de abandono", "tipo": "riesgo", "filtro": "",
                              "mes": "2026-09"}
        assert p["bloqueo"] is None and p["sorteo"] == 1 and p["anteriores"] == [] and not p["desparejos"]
        # La bajó antes y la lista no cambió: sin aviso.
        bajada = await caro.get("/clientes-vip/gestion/grupo", params={"clave": "riesgo"})
        assert bajada.status_code == 200
        assert (await caro.get("/clientes-vip/acciones/previa", params={"clave": "riesgo"})).json()["cambio"] is None

        # Registrar: la acción de octubre espera a noviembre (todavía no está cargado).
        r = await caro.post("/clientes-vip/acciones", json=_accion())
        assert r.status_code == 201, r.text
        nueva = r.json()
        assert (nueva["recibieron"], nueva["control"], nueva["medida"]) == (len(IDS) - n_control, n_control, False)
        assert nueva["huella"] == g.huella(IDS)
        accion = nueva["id"]
        r = await caro.get("/clientes-vip/acciones")
        assert r.status_code == 200, r.text
        _sin_ids(r.text)
        a = next(x for x in r.json()["acciones"] if x["id"] == accion)
        assert a["estado"] == "esperando" and a["espera"]["faltan"] == ["2026-11"] and a["puede_editar"]
        assert a["creada_por"] == "Caro Acciones" and a["grupo"]["tipo"] == "riesgo"
        assert r.json()["rendimiento"]["todas"] is None

        # El CSV de la acción: los mismos clientes y el mismo control que la lista del grupo que bajó antes de
        # registrar (lo que se mandó es lo que queda guardado).
        r = await caro.get(f"/clientes-vip/acciones/{accion}/lista")
        assert r.status_code == 200, r.text
        assert f'filename="vip_accion_{accion}_cupon_de_primavera_inventado.csv"' in r.headers["content-disposition"]
        assert r.headers["access-control-expose-headers"] == "Content-Disposition"
        de_la_accion = [(x.split(";")[0], x.split(";")[2]) for x in r.text.strip().split("\n")[1:]]
        assert de_la_accion == [(x.split(";")[0], x.split(";")[2]) for x in bajada.text.strip().split("\n")[1:]]
        # Después de registrarla, «Bajar lista» del grupo trae el sorteo de la próxima acción: los mismos clientes,
        # otro control.
        grupo = await caro.get("/clientes-vip/gestion/grupo", params={"clave": "riesgo"})
        del_grupo = [(x.split(";")[0], x.split(";")[2]) for x in grupo.text.strip().split("\n")[1:]]
        assert [x for x, _c in del_grupo] == [x for x, _c in de_la_accion] and del_grupo != de_la_accion
        assert [c for _x, c in del_grupo] == [str(int(g.en_control("riesgo · sorteo 2", int(x)))) for x, _c in del_grupo]

        # Corregir antes del resultado: sí.
        r = await caro.patch(f"/clientes-vip/acciones/{accion}", json={"nombre": "Cupón de primavera"})
        assert r.status_code == 200 and r.json() == {"id": accion, "medida": False}, r.text
        assert (await caro.patch(f"/clientes-vip/acciones/{accion}", json={"hasta": "2026-09-01"})).status_code == 400

        # Llega noviembre: se mide sola después de la carga (en segundo plano).
        await _cargar(emi, datos, ["2026-11"])
        r = await caro.get("/clientes-vip/acciones")
        _sin_ids(r.text)
        a = next(x for x in r.json()["acciones"] if x["id"] == accion)
        assert a["estado"] == "medida" and not a["puede_editar"] and a["puede_anular"], a
        res = a["resultado"]
        venta, frec = _esperado(datos, ["2026-10", "2026-11"], ["2026-08", "2026-09"])
        # La consulta da lo mismo que la cuenta a mano (con los topes), y el efecto inventado cae en el rango.
        for k in ("r", "c", "diferencia", "ee", "desde", "hasta", "minimo"):
            assert res["venta"][k] == pytest.approx(venta[k], rel=1e-6, abs=0.01), k
            assert res["frecuencia"][k] == pytest.approx(frec[k], rel=1e-6, abs=0.01), k
        assert res["venta"]["desde"] < EFECTO < res["venta"]["hasta"] and res["venta"]["veredicto"] == "rindio"
        assert res["texto"].startswith("Rindió: los que recibieron compraron $ ")
        assert res["siguieron"]["r"] > res["siguieron"]["c"]            # el 95% contra el 85%
        # Estos datos inventados no traen el detalle de productos: el riesgo dice que hay que volver a cargar el mes.
        assert res["riesgo"]["falta"] and res["riesgo"]["mes"] == "2026-11" and res["riesgo"]["sin_detalle"]
        assert (res["mes"], res["k"], res["antes_cargados"]) == ("2026-11", 2, ["2026-08", "2026-09"])
        assert (res["recibieron"], res["control"]) == (len(IDS) - n_control, n_control)
        assert res["venta"]["total"]["total"] == round(res["venta"]["diferencia"] * (len(IDS) - n_control) * 2)
        rend = r.json()["rendimiento"]
        assert rend["medidas"] == 1 and rend["por_tipo"]["riesgo"]["efecto"] == res["venta"]["diferencia"]

        # Medida: ya no se corrige (se anula y se registra de nuevo).
        assert (await caro.patch(f"/clientes-vip/acciones/{accion}", json={"nombre": "Otro"})).status_code == 409

        # Se recarga noviembre con otros números: se vuelve a medir y lo dice.
        otros = _datos(efecto=EFECTO, semilla=42)
        otros = {k: (v + (500 if k[1] == "2026-11" else 0), dd) for k, (v, dd) in otros.items()}
        await _cargar(emi, otros, ["2026-11"])
        a = next(x for x in (await caro.get("/clientes-vip/acciones")).json()["acciones"] if x["id"] == accion)
        assert "recargado" in a["resultado"]["avisos"] and a["resultado"]["medida_antes"]
        antes_de_recargar = a["resultado"]["medida_antes"]
        venta2, _f = _esperado(otros, ["2026-10", "2026-11"], ["2026-08", "2026-09"])
        assert a["resultado"]["venta"]["diferencia"] == pytest.approx(venta2["diferencia"], abs=0.01)

        # Llega el perfil de noviembre (y el de setiembre, de referencia): se suma el riesgo.
        en_riesgo = lambda i: 4 if i % 5 == 0 else 1                  # noqa: E731
        await _guardar_perfil(d, "2026-11", en_riesgo)
        await _guardar_perfil(d, "2026-09", lambda i: 5 if i % 4 == 0 else 1)
        assert (await acc.medir_pendientes("prueba"))["medidas"] == 1
        assert (await acc.medir_pendientes("prueba"))["medidas"] == 0          # al día: no se toca
        a = next(x for x in (await caro.get("/clientes-vip/acciones")).json()["acciones"] if x["id"] == accion)
        # Se midió de nuevo con el perfil (como cuando el trabajo de la etapa 2 lo rearma después de la recarga): el
        # aviso de la recarga sigue, con la medida de antes de recargar.
        assert "recargado" in a["resultado"]["avisos"] and a["resultado"]["medida_antes"] == antes_de_recargar
        riesgo = a["resultado"]["riesgo"]
        recibe = [i for i in IDS if not g.en_control("riesgo", i)]
        control = [i for i in IDS if g.en_control("riesgo", i)]
        assert not riesgo["falta"] and riesgo["mes"] == "2026-11"
        assert riesgo["r"] == round(100 * sum(i % 5 == 0 for i in recibe) / len(recibe), 1)
        assert riesgo["c"] == round(100 * sum(i % 5 == 0 for i in control) / len(control), 1)
        assert riesgo["antes"]["mes"] == "2026-09"
        assert riesgo["antes"]["c"] == round(100 * sum(i % 4 == 0 for i in control) / len(control), 1)
        async with d.Sesion() as s:
            assert (await s.execute(text("SELECT con_riesgo FROM vip_accion_resultados WHERE accion_id = :a"),
                                    {"a": accion})).scalar()

        # Para Valentina: totales, sin ids.
        r = await caro.get("/clientes-vip/acciones/resumen", params={"buscar": "primavera"})
        assert r.status_code == 200, r.text
        _sin_ids(r.text)
        v = r.json()
        assert v["total"] == 1 and v["acciones"][0]["resultado"]["veredicto"] == "rindio"

        # Anular: queda como anulada, no entra en lo que rindieron y su lista ya no se baja.
        assert (await caro.post(f"/clientes-vip/acciones/{accion}/anular", json={"motivo": "Se mandó dos veces"})).status_code == 200
        x = await caro.get("/clientes-vip/acciones")
        a = next(y for y in x.json()["acciones"] if y["id"] == accion)
        assert a["estado"] == "anulada" and a["anulada"]["motivo"] == "Se mandó dos veces" and not a["puede_anular"]
        assert x.json()["rendimiento"]["todas"] is None
        assert (await caro.get(f"/clientes-vip/acciones/{accion}/lista")).status_code == 409
        assert (await caro.post(f"/clientes-vip/acciones/{accion}/anular", json={"motivo": "otra vez"})).status_code == 409

        # El registro: con qué grupo, cuántos y la huella; nunca la lista de números.
        async with d.Sesion() as s:
            registro = (await s.execute(select(AuditLog).where(AuditLog.user_id == caro_u.id,
                                                               AuditLog.action.like("clientes_vip.accion.%"))
                                        .order_by(AuditLog.id))).scalars().all()
        acciones = [a.action for a in registro]
        assert acciones[:3] == ["clientes_vip.accion.previa", "clientes_vip.accion.previa", "clientes_vip.accion.registrar"]
        assert "clientes_vip.accion.bajar" in acciones and "clientes_vip.accion.anular" in acciones
        reg = next(a for a in registro if a.action == "clientes_vip.accion.registrar")
        assert reg.details == {"grupo": "riesgo", "filtro": None, "clientes": len(IDS), "control": n_control,
                               "huella": g.huella(IDS), "medida": False}
        bajada = next(a for a in registro if a.action == "clientes_vip.accion.bajar")
        assert bajada.details == {"clientes": len(IDS), "control": n_control, "huella": g.huella(IDS)}
        for a in registro:
            _sin_ids(str(a.details))
    correr(prueba)


@_con_base
def test_una_vieja_registrada_tarde_se_mide_en_el_acto_y_la_de_un_mes_que_no_termino_espera(entorno):
    datos = _datos()

    async def prueba(d):
        entorno.setattr(acc, "_fabrica", d.Sesion)
        emi = Cliente(d.http, await _persona(d, "Emi Vieja", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar(emi, datos, MESES)
        # Con el análisis de noviembre, la lista de una acción de agosto saldría de datos de después: no se registra.
        await _riesgo_de_valentina(emi, "2026-11")
        r = await emi.get("/clientes-vip/acciones/previa", params={"clave": "riesgo", "mes": "2026-11",
                                                                    "desde": "2026-08-03", "hasta": "2026-08-25"})
        assert r.status_code == 200 and r.json()["bloqueo"]["motivo"] == "lista_posterior", r.text
        r = await emi.post("/clientes-vip/acciones", json=_accion("Mail de agosto (inventado)", "2026-08-03", "2026-08-25"))
        assert r.status_code == 400 and "noviembre 2026" in r.json()["detail"], r.text
        await _riesgo_de_valentina(emi, "2026-07")
        # Agosto ya está cargado (y setiembre, que la cierra): se mide al registrarla, y ya no se corrige.
        r = await emi.post("/clientes-vip/acciones", json=_accion("Mail de agosto (inventado)", "2026-08-03", "2026-08-25"))
        assert r.status_code == 201 and r.json()["medida"], r.text
        vieja = r.json()["id"]
        assert (await emi.patch(f"/clientes-vip/acciones/{vieja}", json={"nombre": "Otro"})).status_code == 409
        # Agosto no tiene efecto inventado: no se ve nada (y sin julio y junio completos, el ajuste es con lo que hay).
        a = next(x for x in (await emi.get("/clientes-vip/acciones")).json()["acciones"] if x["id"] == vieja)
        assert a["resultado"]["venta"]["veredicto"] in ("sin_efecto", "menos", "rindio")
        assert a["resultado"]["antes_cargados"] == ["2026-06", "2026-07"]

        # Noviembre: su mes de cierre (diciembre) no terminó. Espera, aunque se pida medir.
        await _riesgo_de_valentina(emi, "2026-10")
        r = await emi.post("/clientes-vip/acciones", json=_accion("SMS de noviembre (inventado)", "2026-11-10", "2026-11-20"))
        assert r.status_code == 201 and not r.json()["medida"], r.text
        nueva = r.json()["id"]
        await acc.medir_pendientes("prueba")
        a = next(x for x in (await emi.get("/clientes-vip/acciones")).json()["acciones"] if x["id"] == nueva)
        assert a["estado"] == "esperando" and not a["espera"]["termino"]
        assert a["espera"]["texto"] == "Esperando diciembre 2026: se mide sola cuando termine y se cargue."

        # Otra al mismo grupo que se mide con los mismos meses: la previa la nombra (por si es la misma registrada dos
        # veces) y la nueva lleva su propio sorteo, así que no se mezclan.
        r = await emi.get("/clientes-vip/acciones/previa", params={"clave": "riesgo", "mes": "2026-11",
                                                                    "desde": "2026-11-15", "hasta": "2026-11-30"})
        assert r.json()["otras"] == [{"nombre": "SMS de noviembre (inventado)", "desde": "2026-11-10", "hasta": "2026-11-20"}]
        assert r.json()["sorteo"] == 3                      # la de agosto fue el 1 y el SMS el 2
        r = await emi.post("/clientes-vip/acciones", json=_accion("Otro cupón (inventado)", "2026-11-15", "2026-11-30"))
        otra = r.json()["id"]
        todas = {x["id"]: x for x in (await emi.get("/clientes-vip/acciones")).json()["acciones"]}
        assert todas[nueva]["superpuesta"] == [] and todas[otra]["superpuesta"] == []

        # La ficha de un cliente: las acciones en las que estuvo y de qué lado. Dos veces (la segunda, de memoria).
        uno = IDS[3]
        for _ in range(2):
            r = await emi.get(f"/clientes-vip/clientes/{uno}")
            assert r.status_code == 200, r.text
            suyas = r.json()["acciones"]
            assert {x["id"] for x in suyas} == {vieja, nueva, otra}
            sorteo = {vieja: "riesgo", nueva: "riesgo · sorteo 2", otra: "riesgo · sorteo 3"}
            assert all(x["control"] == g.en_control(sorteo[x["id"]], uno) for x in suyas)

        # Validaciones.
        for malo in (_accion(canal="paloma"), _accion(desde="2026-10-20", hasta="2026-10-05"),
                     _accion(desde="2026-01-01", hasta="2026-06-01"), _accion(desde="2019-05-01", hasta="2019-05-02"),
                     _accion(filtro={"sexo": "z"}), _accion(filtro={"color": "azul"})):
            r = await emi.post("/clientes-vip/acciones", json=malo)
            assert r.status_code == 400, (malo, r.text)
        assert (await emi.post("/clientes-vip/acciones", json=_accion(nombre="x"))).status_code == 422
        assert (await emi.post("/clientes-vip/acciones", json=_accion(clave="dejaron:NADA"))).status_code == 404
    correr(prueba)


@_con_base
def test_registrar_desde_un_segmento_del_filtro_general(entorno):
    datos = _datos()

    async def prueba(d):
        entorno.setattr(acc, "_fabrica", d.Sesion)
        emi = Cliente(d.http, await _persona(d, "Emi Segmento", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar(emi, datos, MESES)
        await _guardar_perfil(d, "2026-11", lambda i: 1)
        cuerpo = {**_accion("Llamada a los de Ecommerce (inventado)", "2026-12-01", "2026-12-10", clave="segmento"),
                  "mes": "2026-11", "filtro": {"canal": "ecommerce"}}
        r = await emi.get("/clientes-vip/acciones/previa", params={"clave": "segmento", "mes": "2026-11",
                                                                    "canal": "ecommerce"})
        assert r.status_code == 200, r.text
        assert r.json()["grupo"]["filtro"] == "canal=ecommerce" and r.json()["grupo"]["tipo"] == "segmento"
        grupo = await emi.get("/clientes-vip/gestion/grupo", params={"clave": "segmento", "mes": "2026-11",
                                                                      "canal": "ecommerce"})
        r = await emi.post("/clientes-vip/acciones", json=cuerpo)
        assert r.status_code == 201, r.text
        accion = r.json()["id"]
        pares = [i for i in IDS if i % 2 == 0]
        clave = "segmento:canal=ecommerce"
        assert r.json()["control"] == sum(g.en_control(clave, i) for i in pares)
        assert r.json()["recibieron"] + r.json()["control"] == len(pares)
        lineas = (await emi.get(f"/clientes-vip/acciones/{accion}/lista")).text.strip().split("\n")[1:]
        assert [int(x.split(";")[0]) for x in lineas] == pares
        assert [x.split(";")[2] for x in lineas] == [str(int(g.en_control(clave, i))) for i in pares]
        # Lo mismo que «Bajar lista» del segmento antes de registrarla.
        assert [(x.split(";")[0], x.split(";")[2]) for x in grupo.text.strip().split("\n")[1:]] == \
            [(x.split(";")[0], x.split(";")[2]) for x in lineas]
        a = next(x for x in (await emi.get("/clientes-vip/acciones")).json()["acciones"] if x["id"] == accion)
        assert a["grupo"]["filtro"] == "canal=ecommerce" and a["grupo"]["mes"] == "2026-11"
        assert a["grupo"]["nombre"].startswith("Segmento")
    correr(prueba)


@_con_base
def test_permisos_y_cuentas_externas(entorno):
    datos = _datos()

    async def prueba(d):
        entorno.setattr(acc, "_fabrica", d.Sesion)
        emi = Cliente(d.http, await _persona(d, "Emi Permisos", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        caro = Cliente(d.http, await _persona(d, "Caro Permisos", permisos=(vip.PERMISO_VER,)))
        otra = Cliente(d.http, await _persona(d, "Otra Permisos", permisos=(vip.PERMISO_VER,)))
        nadie = Cliente(d.http, await _persona(d, "Sin VIP Acciones"))
        externo = Cliente(d.http, d.a1)
        await _cargar(emi, datos, MESES[:5])
        await _riesgo_de_valentina(emi)
        r = await caro.post("/clientes-vip/acciones", json=_accion())
        assert r.status_code == 201, r.text
        accion = r.json()["id"]
        for c in (nadie, externo):
            assert (await c.post(f"/clientes-vip/acciones/{accion}/rehacer", json={"nombre": "x" * 5})).status_code == 403
            assert (await c.get("/clientes-vip/acciones")).status_code == 403
            assert (await c.get("/clientes-vip/acciones/resumen")).status_code == 403
            assert (await c.get("/clientes-vip/acciones/previa", params={"clave": "riesgo"})).status_code == 403
            assert (await c.post("/clientes-vip/acciones", json=_accion())).status_code == 403
            assert (await c.get(f"/clientes-vip/acciones/{accion}/lista")).status_code == 403
            assert (await c.patch(f"/clientes-vip/acciones/{accion}", json={"nombre": "x" * 5})).status_code == 403
            assert (await c.get(f"/clientes-vip/clientes/{IDS[0]}")).status_code == 403
        # Otra persona con «ver»: la ve y baja su lista, pero no la corrige ni la anula.
        a = next(x for x in (await otra.get("/clientes-vip/acciones")).json()["acciones"] if x["id"] == accion)
        assert not a["puede_editar"] and not a["puede_anular"]
        assert (await otra.patch(f"/clientes-vip/acciones/{accion}", json={"nombre": "Ajena"})).status_code == 403
        assert (await otra.post(f"/clientes-vip/acciones/{accion}/anular", json={"motivo": "ajena"})).status_code == 403
        # Quien carga los archivos, sí.
        a = next(x for x in (await emi.get("/clientes-vip/acciones")).json()["acciones"] if x["id"] == accion)
        assert a["puede_editar"] and a["puede_anular"]
        assert (await emi.patch(f"/clientes-vip/acciones/{accion}", json={"nombre": "La corrigió Emi"})).status_code == 200
        assert (await emi.patch("/clientes-vip/acciones/999999", json={"nombre": "No existe"})).status_code == 404
    correr(prueba)


@_con_base
def test_las_dos_formas_de_la_consulta_dan_lo_mismo(entorno):
    """Con muchos clientes se agregan los meses enteros y con pocos se cruza primero la lista: mismas sumas."""
    datos = _datos()

    async def prueba(d):
        entorno.setattr(acc, "_fabrica", d.Sesion)
        emi = Cliente(d.http, await _persona(d, "Emi Consulta", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar(emi, datos, MESES)
        marcas = [int(g.en_control("riesgo", i)) for i in IDS]
        despues, antes = [date(2026, 10, 1), date(2026, 11, 1)], [date(2026, 8, 1), date(2026, 9, 1)]
        async with d.Sesion() as s:
            entorno.setattr(acc, "MUCHOS", 10 ** 9)
            pocos = await acc.sumas(s, IDS, marcas, despues, antes, date(2026, 11, 1))
            entorno.setattr(acc, "MUCHOS", 1)
            muchos = await acc.sumas(s, IDS, marcas, despues, antes, date(2026, 11, 1))
            # Una lista que no es todos los clientes: los demás no entran.
            mitad = await acc.sumas(s, IDS[::2], marcas[::2], despues, antes, date(2026, 11, 1))
        assert pocos.siguieron == muchos.siguieron
        for a, b in ((pocos.venta, muchos.venta), (pocos.frecuencia, muchos.frecuencia)):
            for x, y in zip(a, b):
                assert x.n == y.n and x.sy == pytest.approx(y.sy, rel=1e-12) and x.sxy == pytest.approx(y.sxy, rel=1e-12)
        assert mitad.venta[0].n + mitad.venta[1].n == len(IDS[::2])
        assert acc.como_arreglo([3, 10, 7]) == "{3,10,7}" and acc.como_arreglo([]) == "{}"
    correr(prueba)


@_con_base
def test_mientras_corre_la_0124_la_seccion_se_esta_preparando(entorno):
    async def prueba(d):
        entorno.setattr(acc, "_fabrica", d.Sesion)
        emi = Cliente(d.http, await _persona(d, "Emi Preparando", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar(emi, _datos(), MESES[:2])
        async with d.Sesion() as s:
            await s.execute(text("ALTER TABLE vip_accion_resultados RENAME TO vip_accion_resultados_todavia_no"))
            await s.commit()
        entorno.setattr(acc, "_HAY_TABLAS", {"vista": False})
        r = await emi.get("/clientes-vip/acciones")
        assert r.status_code == 200 and r.json()["preparando"] and r.json()["acciones"] == [], r.text
        assert (await emi.post("/clientes-vip/acciones", json=_accion())).status_code == 503
        r = await emi.get(f"/clientes-vip/clientes/{IDS[0]}")
        assert r.status_code == 200 and r.json()["acciones"] == []
        assert acc._HAY_TABLAS == {"vista": False}
        assert (await acc.medir_pendientes("prueba", fabrica=d.Sesion)).get("preparando")
    correr(prueba)


@_con_base
def test_seguridad_por_fila_y_la_0124():
    import importlib.util
    import pathlib

    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0124_acciones_vip.py"
    spec = importlib.util.spec_from_file_location("m0124", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert (m.revision, m.down_revision) == ("0124", "0123")
    assert m.CANALES == ef.CANALES
    texto = ruta.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in texto and "REVOKE ALL ON public.{tabla} FROM anon, authenticated" in texto

    async def prueba(d):
        async with d.Sesion() as s:
            for tabla in ("vip_acciones", "vip_accion_resultados"):
                assert (await s.execute(text("SELECT relrowsecurity FROM pg_class WHERE relname = :t"),
                                        {"t": tabla})).scalar(), tabla
            # Los CHECK de la base: un canal que no existe o el fin antes del inicio no entran.
            for malo in ("canal = 'paloma'", "hasta = desde - 1"):
                with pytest.raises(Exception):
                    async with s.begin_nested():
                        await s.execute(text(
                            "INSERT INTO vip_acciones (nombre, que, canal, desde, hasta, grupo_clave, grupo_nombre, usado, "
                            "control_clave, lista, huella_lista, recibieron, control) VALUES ('x', 'x', "
                            + ("'paloma'" if "paloma" in malo else "'mail'")
                            + ", DATE '2026-10-02', DATE " + ("'2026-10-01'" if "desde - 1" in malo else "'2026-10-03'")
                            + ", 'riesgo', 'x', '{}', 'riesgo', '\\x00', 'x', 0, 0)"))
    correr(prueba)


@_con_base
def test_una_segunda_accion_al_mismo_grupo_lleva_otro_sorteo_y_arranca_pareja(entorno):
    """El mail de octubre a «Alto riesgo» sacó del riesgo a muchos de los que lo recibieron. Con el mismo sorteo, la
    acción siguiente al grupo de noviembre arrancaba con más de control que de los que reciben y arrastraba el efecto
    del mail. Ahora lleva su propio sorteo: arranca pareja."""
    datos = _datos()

    async def prueba(d):
        entorno.setattr(acc, "_fabrica", d.Sesion)
        emi = Cliente(d.http, await _persona(d, "Emi Segunda", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar(emi, datos, MESES)
        await _riesgo_de_valentina(emi, "2026-09")
        r = await emi.post("/clientes-vip/acciones", json=_accion("Mail de octubre (inventado)", "2026-10-01", "2026-10-15"))
        assert r.status_code == 201, r.text
        # El análisis de noviembre: siguen en riesgo el 40% de los que recibieron el mail y el 80% del control.
        rnd = random.Random(7)
        siguen = [i for i in IDS if rnd.random() < (0.8 if g.en_control("riesgo", i) else 0.4)]
        await _riesgo_de_valentina(emi, "2026-11", siguen)
        con_el_mismo = sum(g.en_control("riesgo", i) for i in siguen)
        assert ef.desparejos(len(siguen) - con_el_mismo, con_el_mismo)        # así arrancaba antes
        params = {"clave": "riesgo", "mes": "2026-11", "desde": "2026-12-01", "hasta": "2026-12-15"}
        p = (await emi.get("/clientes-vip/acciones/previa", params=params)).json()
        assert p["sorteo"] == 2 and not p["desparejos"] and p["bloqueo"] is None
        assert p["anteriores"] == [{"nombre": "Mail de octubre (inventado)", "desde": "2026-10-01", "hasta": "2026-10-15"}]
        assert p["otras"] == []                       # se mide con diciembre y enero: no comparte meses con el mail
        r = await emi.post("/clientes-vip/acciones",
                           json=_accion("Cupón de diciembre (inventado)", "2026-12-01", "2026-12-15", mes="2026-11"))
        assert r.status_code == 201, r.text
        nueva = r.json()
        assert nueva["control"] == sum(g.en_control("riesgo · sorteo 2", i) for i in siguen)
        assert nueva["recibieron"] + nueva["control"] == len(siguen)
        assert not ef.desparejos(nueva["recibieron"], nueva["control"])
    correr(prueba)


@_con_base
def test_corregir_una_medida_la_registra_de_nuevo_con_la_misma_lista(entorno):
    """Registrada tarde con la fecha mal, se midió en el acto. Para corregirla ya no hay que anularla y registrarla
    desde el grupo (que arma la lista de hoy, con otros clientes): «Corregir» la registra de nuevo con la misma lista,
    la que se bajó y se cargó en Salesforce. Y si la registra desde el grupo, la previa avisa que la lista cambió."""
    datos = _datos()

    async def prueba(d):
        entorno.setattr(acc, "_fabrica", d.Sesion)
        caro = Cliente(d.http, await _persona(d, "Caro Rehacer", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar(caro, datos, MESES)
        await _riesgo_de_valentina(caro, "2026-07")
        r = await caro.post("/clientes-vip/acciones",
                            json=_accion("Mail con la fecha mal (inventado)", "2026-08-03", "2026-08-20"))
        assert r.status_code == 201 and r.json()["medida"], r.text
        vieja = r.json()
        bajada = await caro.get(f"/clientes-vip/acciones/{vieja['id']}/lista")
        assert bajada.status_code == 200
        # Valentina publica otro análisis: la mitad deja de estar en riesgo.
        await _riesgo_de_valentina(caro, "2026-08", IDS[::2])
        r = await caro.patch(f"/clientes-vip/acciones/{vieja['id']}", json={"desde": "2026-09-03"})
        assert r.status_code == 409 and "misma lista" in r.json()["detail"], r.text
        # Desde el grupo, la lista sería otra: la previa lo dice, nombrando la acción cuya lista bajó.
        p = (await caro.get("/clientes-vip/acciones/previa", params={
            "clave": "riesgo", "mes": "2026-08", "desde": "2026-09-03", "hasta": "2026-09-20"})).json()
        assert p["cambio"]["accion"] == "Mail con la fecha mal (inventado)" and not p["cambio"]["sorteo"]
        assert p["cambio"]["clientes"] == len(IDS) and p["recibirian"] + p["control"] == len(IDS[::2])
        # Corregir: la misma lista, con las fechas buenas; la de antes queda anulada.
        r = await caro.post(f"/clientes-vip/acciones/{vieja['id']}/rehacer",
                            json={"nombre": "Mail de setiembre (inventado)", "desde": "2026-09-03", "hasta": "2026-09-20"})
        assert r.status_code == 201, r.text
        nueva = r.json()
        assert nueva["anulada"] == vieja["id"] and nueva["medida"]
        assert (nueva["recibieron"], nueva["control"]) == (vieja["recibieron"], vieja["control"])
        otra = await caro.get(f"/clientes-vip/acciones/{nueva['id']}/lista")
        assert [x.split(";")[0::2] for x in otra.text.strip().split("\n")[1:]] == \
            [x.split(";")[0::2] for x in bajada.text.strip().split("\n")[1:]]
        todas = {x["id"]: x for x in (await caro.get("/clientes-vip/acciones")).json()["acciones"]}
        assert todas[vieja["id"]]["estado"] == "anulada" and "misma lista" in todas[vieja["id"]]["anulada"]["motivo"]
        a = todas[nueva["id"]]
        assert a["estado"] == "medida" and a["huella_lista"] == todas[vieja["id"]]["huella_lista"]
        assert a["resultado"]["despues"] == ["2026-09", "2026-10"] and a["puede_rehacer"] and not a["puede_editar"]
        # Con fechas de antes de su lista (del análisis de julio), no; y una que espera se corrige directamente.
        r = await caro.post(f"/clientes-vip/acciones/{nueva['id']}/rehacer", json={"desde": "2026-07-01", "hasta": "2026-07-10"})
        assert r.status_code == 400, r.text
        await _riesgo_de_valentina(caro, "2026-11")
        r = await caro.post("/clientes-vip/acciones", json=_accion("Espera (inventada)", "2026-12-01", "2026-12-10"))
        assert (await caro.post(f"/clientes-vip/acciones/{r.json()['id']}/rehacer", json={"nombre": "Otra"})).status_code == 409
        # Corregir una que espera a antes de su lista, tampoco.
        r = await caro.patch(f"/clientes-vip/acciones/{r.json()['id']}", json={"desde": "2026-11-05"})
        assert r.status_code == 400 and "noviembre 2026" in r.json()["detail"], r.text
    correr(prueba)


@_con_base
def test_no_se_mide_con_un_mes_cargado_antes_de_terminar_ni_con_una_carga_cortada(entorno):
    from app.core.config import settings
    from app.models.clientes_vip import VipCarga
    from app.services.vip_resumenes import servicio

    datos = _datos()

    async def prueba(d):
        entorno.setattr(acc, "_fabrica", d.Sesion)
        emi = Cliente(d.http, await _persona(d, "Emi A Medias", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar(emi, datos, MESES[:5])
        await _riesgo_de_valentina(emi)
        accion = (await emi.post("/clientes-vip/acciones", json=_accion())).json()["id"]

        async def la_accion():
            r = await emi.get("/clientes-vip/acciones")
            return r.json(), next(x for x in r.json()["acciones"] if x["id"] == accion)

        # Noviembre se sube el 20/11 con medio mes (sin medir al terminar, para ponerle la fecha a la carga).
        entorno.setattr(settings, "VIP_ACCIONES_AUTO", False)
        await _cargar(emi, {k: (v // 2, dd) for k, (v, dd) in datos.items()}, ["2026-11"])
        async with d.Sesion() as s:
            await s.execute(text("UPDATE vip_cargas SET terminada_at = CAST('2026-11-20 15:00:00-03' AS timestamptz) "
                                 "WHERE id = (SELECT max(id) FROM vip_cargas)"))
            await s.commit()
        entorno.setattr(settings, "VIP_ACCIONES_AUTO", True)
        assert (await acc.medir_pendientes("prueba"))["medidas"] == 0
        todo, a = await la_accion()
        assert a["estado"] == "esperando" and not todo["hay_para_medir"]
        assert a["espera"]["a_medias"] == [{"mes": "2026-11", "motivo": "antes", "dia": "2026-11-20"}]
        assert a["espera"]["texto"].startswith("Noviembre 2026 se cargó el 20/11/2026, antes de que terminara el mes")

        # Llega noviembre entero, pero después empieza otra carga de noviembre que se corta: tampoco.
        entorno.setattr(settings, "VIP_ACCIONES_AUTO", False)
        await _cargar(emi, datos, ["2026-11"])
        async with d.Sesion() as s:
            s.add(VipCarga(archivo="cortada.csv", meses=["2026-11"], estado="cargando", filas_archivo=0, filas=0,
                           clientes=0, venta=0))
            await s.commit()
        entorno.setattr(settings, "VIP_ACCIONES_AUTO", True)
        assert (await acc.medir_pendientes("prueba"))["medidas"] == 0
        _todo, a = await la_accion()
        assert a["espera"]["a_medias"] == [{"mes": "2026-11", "motivo": "cargando"}] and "no terminó" in a["espera"]["texto"]

        # Noviembre entero (y sin el detalle de productos): se mide, y el riesgo dice que hay que volver a cargarlo.
        real = servicio.estado

        async def estado(db):
            return {**(await real(db)), "sin_detalle": ["2026-11"]}

        entorno.setattr(servicio, "estado", estado)
        await _cargar(emi, datos, ["2026-11"])
        _todo, a = await la_accion()
        assert a["estado"] == "medida", a
        riesgo = a["resultado"]["riesgo"]
        assert riesgo["falta"] and riesgo["sin_detalle"] and "sin el detalle de productos" in riesgo["texto"]
        venta, _f = _esperado(datos, ["2026-10", "2026-11"], ["2026-08", "2026-09"])
        assert a["resultado"]["venta"]["diferencia"] == pytest.approx(venta["diferencia"], abs=0.01)
    correr(prueba)


@_con_base
def test_no_se_registra_un_grupo_donde_nadie_recibe(entorno):
    async def prueba(d):
        entorno.setattr(acc, "_fabrica", d.Sesion)
        emi = Cliente(d.http, await _persona(d, "Emi Chiquito", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        # Un segmento con 4 clientes, todos de control (como Atlántico · Electro · Ecommerce).
        de_control = [i for i in IDS if g.en_control("segmento:canal=ecommerce", i)][:4]

        async def ids_del_grupo(_db, clave, mes=None, filtro=None):
            return "Segmento inventado", de_control, {"mes_del_perfil": "2026-11", "control": "segmento:canal=ecommerce"}

        entorno.setattr(acc.gestion_vip, "ids_del_grupo", ids_del_grupo)
        p = await emi.get("/clientes-vip/acciones/previa", params={"clave": "segmento", "mes": "2026-11", "canal": "ecommerce",
                                                                    "desde": "2026-12-01", "hasta": "2026-12-10"})
        assert p.status_code == 200, p.text
        assert (p.json()["recibirian"], p.json()["control"]) == (0, 4) and p.json()["bloqueo"]["motivo"] == "muy_chico"
        cuerpo = {**_accion("Muestra chiquita (inventada)", "2026-12-01", "2026-12-10", clave="segmento"),
                  "mes": "2026-11", "filtro": {"canal": "ecommerce"}}
        r = await emi.post("/clientes-vip/acciones", json=cuerpo)
        assert r.status_code == 400 and "al menos 30 de cada lado" in r.json()["detail"], r.text
        assert (await emi.get("/clientes-vip/acciones")).json()["acciones"] == []
    correr(prueba)
