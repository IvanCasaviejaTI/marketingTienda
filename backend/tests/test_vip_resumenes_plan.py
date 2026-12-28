"""Qué carga manda en cada mes y la huella de cada mes (app/services/vip_resumenes/plan.py). Puro."""
import os
import subprocess
import sys
from pathlib import Path

from app.services.vip_resumenes import plan as pl
from app.services.vip_resumenes import reglas

BACKEND = Path(__file__).resolve().parents[1]
TODAS = (pl.CMC, pl.CS, pl.PM, pl.PRODUCTOS)


def _meses(desde: str, hasta: str) -> list[str]:
    return [pl.mes_txt(a) for a in range(pl.mes_abs(desde), pl.mes_abs(hasta) + 1)]


def _indice(cargas, sin=()) -> dict:
    """Cada carga con sus cuatro tablas (salvo las de `sin`: (carga, tabla))."""
    return {(c.id, t): (3, c.id * 10 + k) for c in cargas for k, t in enumerate(TODAS) if (c.id, t) not in sin}


C1 = pl.Carga(1, tuple(_meses("2025-01", "2025-12")), "lista")
C2 = pl.Carga(2, tuple(_meses("2026-01", "2026-10")), "lista")
C3 = pl.Carga(3, tuple(_meses("2025-01", "2025-12")), "lista")      # 2025 de nuevo: tapa a la 1
C4 = pl.Carga(4, tuple(_meses("2026-01", "2026-10")), "lista")      # 2026 de nuevo: tapa a la 2
C5 = pl.Carga(5, ("2026-11",), "lista")
CORTADA = pl.Carga(6, ("2026-11",), "cargando")


def test_la_carga_repetida_no_manda_y_la_cortada_tampoco():
    cargas = [C1, C2, C3, C4, C5, CORTADA]
    dn = pl.duenos(cargas, _indice(cargas))
    assert dn[pl.CMC][pl.mes_abs("2025-06")] == 3
    assert dn[pl.CMC][pl.mes_abs("2026-03")] == 4
    assert dn[pl.CMC][pl.mes_abs("2026-11")] == 5     # la 6 está «cargando»: no manda


def test_la_que_pisa_en_parte_manda_solo_en_sus_meses():
    pisa = pl.Carga(7, ("2026-10", "2026-11"), "lista")
    cargas = [C3, C4, C5, pisa]
    dn = pl.duenos(cargas, _indice(cargas))
    assert dn[pl.PM][pl.mes_abs("2026-09")] == 4
    assert dn[pl.PM][pl.mes_abs("2026-10")] == 7 and dn[pl.PM][pl.mes_abs("2026-11")] == 7


def test_una_carga_sin_sku_no_manda_en_producto_mes():
    sin_sku = pl.Carga(7, ("2026-11",), "lista")
    cargas = [C3, C4, C5, sin_sku]
    indice = _indice(cargas, sin={(7, pl.PM), (7, pl.PRODUCTOS)})
    dn = pl.duenos(cargas, indice)
    assert dn[pl.CMC][pl.mes_abs("2026-11")] == 7
    assert dn[pl.PM][pl.mes_abs("2026-11")] == 5     # el producto_mes sigue siendo el de la 5


def test_una_carga_de_mas_de_31_meses_no_manda_en_cliente_subcategoria():
    larga = pl.Carga(8, tuple(_meses("2024-01", "2026-11")), "lista")
    assert len(larga.meses) > reglas.MAX_MESES_SUBCATEGORIA
    dn = pl.duenos([larga], _indice([larga]))
    assert pl.mes_abs("2025-01") in dn[pl.CMC] and not dn[pl.CS]
    p = pl.armar_plan([larga], _indice([larga]), {})
    assert p["largas"] == [8]


def _huellas(cargas, indice=None, guardadas=None, excluidos=(), reglas_h=None):
    p = pl.armar_plan(cargas, indice or _indice(cargas), guardadas or {}, excluidos, huella_reglas=reglas_h)
    return p, p["huellas"]


def test_llega_un_mes_nuevo_y_cambia_solo_su_huella():
    _p, antes = _huellas([C3, C4])
    p, ahora = _huellas([C3, C4, pl.Carga(5, ("2026-11",), "lista")], guardadas=None)
    assert all(ahora[m] == antes[m] for m in antes)
    assert pl.mes_abs("2026-11") in ahora and pl.mes_abs("2026-11") not in antes
    # Con los otros ya guardados, solo se rearma el nuevo.
    p = pl.armar_plan([C3, C4, C5], _indice([C3, C4, C5]), dict(antes))
    assert p["objetivo"] == [pl.mes_abs("2026-11")]
    # Y para eso se leen 23 meses antes en las tablas por cliente y los últimos 36 en los artículos.
    assert p["rangos"][pl.CMC] == (pl.mes_abs("2025-01"), pl.mes_abs("2026-11"))
    assert p["usadas"][pl.PM] == [3, 4, 5]


def test_recargar_un_mes_cambia_ese_mes_y_los_23_siguientes():
    base = [C3, C4, C5]
    _p, antes = _huellas(base)
    marzo = pl.Carga(9, ("2025-03",), "lista")
    _p, ahora = _huellas(base + [marzo])
    cambiaron = sorted(m for m in ahora if ahora[m] != antes.get(m))
    assert cambiaron == [m for m in ahora if pl.mes_abs("2025-03") <= m <= pl.mes_abs("2025-03") + 23]


def test_recargar_un_mes_de_antes_de_la_ventana_cambia_los_meses_que_lo_tienen_atras():
    """El perfil de T es de todos los clientes cargados hasta T (28/12/2026), no solo de los que compraron en sus 24
    meses: volver a cargar un mes de antes de T−23 puede sumar o sacar a alguien de la lista, así que cambia la huella
    de T. Un mes nuevo sigue cambiando solo la suya."""
    vieja = pl.Carga(1, tuple(_meses("2023-01", "2024-12")), "lista")
    base = [vieja, C3, C4, C5]
    _p, antes = _huellas(base)
    marzo_23 = pl.Carga(9, ("2023-03",), "lista")
    _p, ahora = _huellas(base + [marzo_23])
    # Los 24 meses con informe (2024-12 a 2026-11): 2023-03 está en la ventana de 2024-12 a 2025-02 y antes de la del
    # resto. Cambian todos.
    assert sorted(ahora) == sorted(antes) and len(ahora) == reglas.MESES_CON_INFORME
    assert all(ahora[m] != antes[m] for m in antes)
    # Una carga cortada de un mes viejo también (ya pisó vip_cliente_mes).
    _p, cortada = _huellas(base + [pl.Carga(9, ("2023-03",), "cargando")])
    assert all(cortada[m] != antes[m] for m in antes)
    # Y un mes nuevo no toca las de los demás: las cargas de antes de sus ventanas son las mismas.
    _p, con_nuevo = _huellas(base + [pl.Carga(9, ("2026-12",), "lista")])
    assert all(con_nuevo[m] == antes[m] for m in con_nuevo if m in antes)
    assert pl.mes_abs("2026-12") in con_nuevo and pl.mes_abs("2024-12") not in con_nuevo


def test_la_carga_de_un_mes_viejo_que_termina_cambia_los_meses_que_lo_tienen_atras():
    """Las filas de una carga entran a vip_cliente_mes tanda por tanda mientras está «cargando», y /terminar saca las
    que sobran. Si una revisión arma el perfil de T a mitad de la carga de un mes de antes de T−23, lo arma con los
    clientes que había hasta ahí: cuando la carga pasa a «lista» la huella de T tiene que cambiar, o el perfil queda
    con menos (o más) clientes que la lista. Dentro de la ventana ya cambiaba (pasa a mandar en sus tablas)."""
    vieja = pl.Carga(1, tuple(_meses("2023-01", "2024-12")), "lista")
    base = [vieja, C3, C4, C5]
    _p, cargando = _huellas(base + [pl.Carga(9, ("2023-03",), "cargando")])
    _p, lista = _huellas(base + [pl.Carga(9, ("2023-03",), "lista")])
    assert len(lista) == reglas.MESES_CON_INFORME
    assert all(cargando[m] != lista[m] for m in lista)
    # También si esa carga no trae detalle (no manda en ninguna tabla): los clientes de vip_cliente_mes son otros.
    sin = {(9, t) for t in TODAS}
    indice = _indice(base + [pl.Carga(9, ("2023-03",), "lista")], sin=sin)
    _p, cargando = _huellas(base + [pl.Carga(9, ("2023-03",), "cargando")], indice=indice)
    _p, lista = _huellas(base + [pl.Carga(9, ("2023-03",), "lista")], indice=indice)
    fuera = [m for m in lista if m - reglas.VENTANA_MESES >= pl.mes_abs("2023-03")]
    assert fuera and all(cargando[m] != lista[m] for m in fuera)
    # Y el estado de una carga de la ventana o de un mes nuevo no toca a los demás (cambia solo lo suyo, como siempre).
    _p, antes = _huellas(base)
    _p, con_cortada = _huellas(base + [CORTADA])
    assert [m for m in antes if antes[m] != con_cortada[m]] == [pl.mes_abs("2026-11")]


def test_una_carga_cortada_cambia_la_huella_de_sus_meses_aunque_no_mande():
    _p, antes = _huellas([C3, C4, C5])
    _p, ahora = _huellas([C3, C4, C5, CORTADA])
    assert ahora[pl.mes_abs("2026-11")] != antes[pl.mes_abs("2026-11")]
    assert ahora[pl.mes_abs("2026-10")] == antes[pl.mes_abs("2026-10")]


def test_las_reglas_y_los_excluidos_cambian_todas():
    cargas = [C3, C4, C5]
    _p, a = _huellas(cargas)
    _p, b = _huellas(cargas, excluidos=(123,))
    _p, c = _huellas(cargas, reglas_h="otra")
    assert all(a[m] != b[m] and a[m] != c[m] for m in a)


def test_la_huella_es_la_misma_en_otro_proceso():
    _p, a = _huellas([C3, C4, C5])
    codigo = ("from app.services.vip_resumenes import plan as pl; from tests.test_vip_resumenes_plan import _huellas, "
              "C3, C4, C5; print(_huellas([C3, C4, C5])[1][pl.mes_abs('2026-11')])")
    for semilla in ("1", "999"):
        env = {**os.environ, "PYTHONHASHSEED": semilla, "PYTHONPATH": str(BACKEND)}
        r = subprocess.run([sys.executable, "-c", codigo], cwd=BACKEND, env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        assert r.stdout.strip() == a[pl.mes_abs("2026-11")]


def test_solo_los_ultimos_24_meses_tienen_informe_y_lo_viejo_se_borra():
    vieja = pl.Carga(1, tuple(_meses("2023-01", "2024-12")), "lista")
    cargas = [vieja, C3, C4, C5]
    p = pl.armar_plan(cargas, _indice(cargas), {pl.mes_abs("2023-05"): "x"})
    assert p["meses"][0] == pl.mes_abs("2026-11") - reglas.MESES_CON_INFORME + 1
    assert p["borrar"] == [pl.mes_abs("2023-05")]
    assert p["M"] <= 64  # entra en los bits de 64


def test_un_mes_cargado_sin_detalle_queda_sin_detalle():
    sin_detalle = pl.Carga(10, ("2026-12",), "lista")
    cargas = [C3, C4, C5, sin_detalle]
    indice = _indice(cargas, sin={(10, t) for t in TODAS})
    p = pl.armar_plan(cargas, indice, {})
    assert p["sin_detalle"] == [pl.mes_abs("2026-12")] and p["ultimo"] == pl.mes_abs("2026-11")


def test_sin_detalle_no_hay_nada_que_armar():
    p = pl.armar_plan([C3], {}, {})
    assert p["vacio"] and p["objetivo"] == []
