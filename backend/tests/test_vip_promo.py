"""Clientes VIP: si cada cliente compró con promoción y cuánto descuento usó (Ecosistema, etapa 4, tarjeta #60).

El dato todavía no llegó (la promoción de cada línea del ticket, en el archivo de Fidelidad y después en Marketing
Cloud): la carga ya lo acepta y lo guarda (0140), la ficha y el Resumen dicen «Acá va» mientras ningún mes lo traiga, y lo
cargado antes (el noviembre de producción) queda igual. Lo puro corre siempre; la carga de punta a punta usa la base de
TEST_DATABASE_URL. Todos los clientes y los números son inventados.
"""
import importlib.util
import os
import pathlib
from datetime import date

import pytest

from app.api.routes import clientes_vip as rutas
from app.services import clientes_vip as vip
from app.services import clientes_vip_promo as promo
from app.services.vip_textos import CLAVES, PREFIJO, con_claves

URL = os.environ.get("TEST_DATABASE_URL")
NOV = date(2026, 11, 1)


def _m(texto: str) -> date:
    return vip.mes_de(texto)


# ---------------------------------------------------------------------------
# La medida de cada cliente y el total del mes (puro)
# ---------------------------------------------------------------------------

def test_sin_ningun_mes_con_el_dato_va_el_aca_va_sin_numeros():
    sin = [(_m("2026-10"), 10_000, None, None), (_m("2026-11"), 12_000, None, None)]
    assert promo.medida_del_cliente(sin, NOV) == {"hay": False, "aca_va": promo.ACA_VA}
    assert promo.medida_del_cliente([], NOV)["hay"] is False
    assert promo.medida_del_cliente([], None)["hay"] is False
    assert promo.ACA_VA.startswith("Acá va") and not any(c.isdigit() for c in promo.ACA_VA)


def test_la_medida_de_un_cliente_con_el_dato():
    filas = [
        (_m("2025-10"), 50_000, 50_000, 9_000),   # hace más de 12 meses: no cuenta
        (_m("2026-09"), 20_000, None, None),      # ese mes no trajo el dato: no cuenta
        (_m("2026-10"), 10_000, 0, 0),            # lo trajo y no compró con promoción
        (_m("2026-11"), 30_000, 6_000, 1_200),
    ]
    m = promo.medida_del_cliente(filas, NOV)
    assert m == {
        "hay": True, "desde": "2026-10", "hasta": "2026-11", "meses_con_dato": 2, "meses_con_promo": 1,
        "compro_con_promo": True, "venta": 40_000, "venta_con_promo": 6_000, "parte_con_promo": 15.0,
        "descuento": 1_200, "meses_con_descuento": 2, "regla": promo.REGLA,
    }
    # Sin «último mes» (no debería pasar), la ventana es hasta su último mes.
    assert promo.medida_del_cliente(filas, None)["desde"] == "2026-10"


def test_sin_el_monto_del_descuento_no_hay_un_cero_inventado():
    solo_cual = [(_m("2026-11"), 30_000, 6_000, None)]
    m = promo.medida_del_cliente(solo_cual, NOV)
    assert m["compro_con_promo"] is True and m["descuento"] is None and m["meses_con_descuento"] == 0
    # El monto en un mes y en otro no: la suma de los que lo traen, y cuántos son.
    mezcla = [(_m("2026-10"), 10_000, 1_000, None), (_m("2026-11"), 30_000, 6_000, 800)]
    m = promo.medida_del_cliente(mezcla, NOV)
    assert (m["descuento"], m["meses_con_descuento"], m["meses_con_dato"]) == (800, 1, 2)
    # Un cliente que no compró nada en los meses con el dato: sin parte (no un 0 % de nada).
    nada = promo.medida_del_cliente([(_m("2026-11"), 0, 0, 0)], NOV)
    assert nada["compro_con_promo"] is False and nada["parte_con_promo"] is None


def test_el_total_del_mes_y_sin_montos_con_menos_de_10():
    assert promo.resumen_del_mes(NOV, (0, 0, 0, 0, 0, 0, 0)) == {"mes": "2026-11", "hay": False, "aca_va": promo.ACA_VA}
    assert promo.resumen_del_mes(NOV, None)["hay"] is False
    r = promo.resumen_del_mes(NOV, (900, 630, 1_000_000, 220_000, 35_000, 900, 905))
    assert r == {"mes": "2026-11", "hay": True, "clientes": 900, "con_promo": 630, "pct_clientes": 70.0,
                 "regla": promo.REGLA, "venta": 1_000_000, "venta_con_promo": 220_000, "parte_con_promo": 22.0,
                 "descuento": 35_000}
    # Sin el monto en ningún cliente: el descuento en None.
    assert promo.resumen_del_mes(NOV, (900, 630, 1_000_000, 220_000, 0, 0, 905))["descuento"] is None
    # Con menos de 10 con promoción: solo cuántos son (sería la compra de una o dos personas).
    chico = promo.resumen_del_mes(NOV, (900, 4, 1_000_000, 2_000, 300, 900, 905))
    assert chico["con_promo"] == 4 and chico["aviso"] == promo.AVISO_GRUPO_CHICO
    assert not {"venta", "venta_con_promo", "parte_con_promo", "descuento"} & chico.keys()


def test_los_textos_fijos_llevan_su_codigo_para_traducirlos():
    assert CLAVES[promo.ACA_VA] == PREFIJO + "acaVa.promo"
    assert CLAVES[promo.REGLA] == PREFIJO + "reglaPromo"
    assert CLAVES[promo.AVISO_GRUPO_CHICO] == PREFIJO + "aviso.grupoChicoPromo"
    salida = con_claves({"promo": promo.medida_del_cliente([], NOV)})
    assert salida["promo"]["aca_va_clave"] == PREFIJO + "acaVa.promo"


# ---------------------------------------------------------------------------
# La tanda: 12, 13 o 15 datos
# ---------------------------------------------------------------------------

MESES = {"2026-11": NOV}


def _base(cliente: int = 7) -> list:
    return [cliente, "2026-11", 30_000, 9_000, 10, 3, 3, 0, 0, 0, "Sucursal Inventada", "ALMACEN=30000"]


def test_la_fila_con_la_promocion_y_sin_ella():
    sin = rutas._fila(_base(), MESES, 1)
    assert sin["venta_promo"] is None and sin["descuento"] is None
    assert rutas._fila(_base() + ["12345672"], MESES, 1)["venta_promo"] is None
    con = rutas._fila(_base() + [None, 6_000, 1_200], MESES, 1)
    assert (con["venta_promo"], con["descuento"]) == (6_000, 1_200)
    sin_monto = rutas._fila(_base() + [None, 6_000, None], MESES, 1)
    assert (sin_monto["venta_promo"], sin_monto["descuento"]) == (6_000, None)
    # Lo demás, igual que siempre.
    assert {k: v for k, v in con.items() if k not in ("venta_promo", "descuento")} == \
           {k: v for k, v in sin.items() if k not in ("venta_promo", "descuento")}
    with pytest.raises(ValueError):
        rutas._fila(_base() + [None, 6_000], MESES, 1)


def test_la_cedula_sigue_siendo_el_13_dato_con_la_promocion(monkeypatch):
    from app.services import clientes_vip_documento as documento

    monkeypatch.setattr(documento, "clave_del_servidor", lambda: None)
    filas = [_base(1) + [None, 6_000, 1_200], _base(2) + ["12345672", 0, 0], _base(3)]
    pares, cuenta = rutas._cedulas_de_la_tanda(filas)
    # Sin la clave del servidor no se guarda ninguna, pero se cuenta la que vino (solo la del cliente 2).
    assert pares == [] and cuenta["sin_clave"] == 1


def test_la_0140_solo_suma_dos_columnas_que_admiten_vacio():
    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0140_vip_promocion_por_cliente.py"
    spec = importlib.util.spec_from_file_location("m0140", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.revision == "0140" and m.down_revision == "0138"
    texto = ruta.read_text(encoding="utf-8")
    assert texto.count("op.add_column(") == 2 and texto.count("nullable=True") == 2
    for malo in ("UPDATE", "DELETE", "server_default", "drop_table", "op.execute"):
        assert malo not in texto.split("def downgrade")[0], malo


def test_el_modelo_no_pide_las_columnas_nuevas_en_un_select_del_cliente_mes():
    """Diferidas: mientras la 0140 corre al publicar, lo de antes (la ficha, Valentina) sigue andando."""
    from sqlalchemy import select

    from app.models.clientes_vip import VipClienteMes

    sql = str(select(VipClienteMes))
    assert "venta_promo" not in sql and "descuento" not in sql
    assert {"venta_promo", "descuento"} <= set(VipClienteMes.__table__.columns.keys())


# ---------------------------------------------------------------------------
# De punta a punta, con la API y una base de verdad
# ---------------------------------------------------------------------------

if URL:
    from sqlalchemy import text

    from test_tablero_agencia_api import Cliente, _persona, correr

_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")
IDS = list(range(810_001, 810_031))  # 30 clientes inventados


@pytest.fixture
def entorno(monkeypatch):
    monkeypatch.setattr(rutas, "compactar_en_segundo_plano", lambda tablas, xid=None: None)
    monkeypatch.setattr(rutas, "_HAY_PROMO", {"vista": False})
    return monkeypatch


async def _cargar(cliente, meses: list[str], fila) -> None:
    filas = [fila(i, m) for i in IDS for m in meses]
    r = await cliente.post("/clientes-vip/cargas", json={"archivo": "inventado.csv", "meses": meses, "filas": len(filas)})
    assert r.status_code == 200, r.text
    carga = r.json()["id"]
    for k in range(0, len(filas), 25):
        r = await cliente.post(f"/clientes-vip/cargas/{carga}/filas", json={"filas": filas[k:k + 25]})
        assert r.status_code == 200, r.text
    r = await cliente.post(f"/clientes-vip/cargas/{carga}/terminar", json={"dimensiones": []})
    assert r.status_code == 200, r.text


def _sin_promo(i: int, m: str) -> list:
    return [i, m, 10_000 + i % 7 * 100, 2_500, 10, 3, 3, 0, 0, 0, "Sucursal Inventada", "ALMACEN=10000"]


def _con_promo(i: int, m: str) -> list:
    # Uno de cada tres compró con promoción: $ 1.000 con $ 150 de descuento; los demás, nada.
    con = i % 3 == 0
    return _sin_promo(i, m) + [None, 1_000 if con else 0, 150 if con else 0]


@_con_base
def test_sin_el_dato_aca_va_y_con_el_dato_la_ficha_y_el_resumen(entorno):
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Promo", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        mira = Cliente(d.http, await _persona(d, "Mira Promo", permisos=(vip.PERMISO_VER,)))
        nadie = Cliente(d.http, await _persona(d, "Sin VIP Promo"))

        # Lo de siempre (como el noviembre de producción): sin la promoción, todo en «Acá va».
        await _cargar(emi, ["2026-10", "2026-11"], _sin_promo)
        ficha = (await mira.get(f"/clientes-vip/clientes/{IDS[0]}")).json()
        assert ficha["promo"] == {"hay": False, "aca_va": promo.ACA_VA, "aca_va_clave": PREFIJO + "acaVa.promo"}
        assert len(ficha["meses"]) == 2 and "venta_promo" not in ficha["meses"][0]
        r = (await mira.get("/clientes-vip/promo", params={"mes": "2026-11"})).json()
        assert r["hay"] is False and r["aca_va_clave"] == PREFIJO + "acaVa.promo"
        assert (await mira.get("/clientes-vip/promo")).json()["mes"] == "2026-11"   # sin mes, el último

        # Llega noviembre con la promoción: se reemplaza noviembre y octubre queda como estaba.
        await _cargar(emi, ["2026-11"], _con_promo)
        con = next(i for i in IDS if i % 3 == 0)
        f = (await mira.get(f"/clientes-vip/clientes/{con}")).json()["promo"]
        assert (f["hay"], f["desde"], f["hasta"], f["compro_con_promo"], f["venta_con_promo"], f["descuento"]) == \
               (True, "2026-11", "2026-11", True, 1_000, 150)
        assert f["regla_clave"] == PREFIJO + "reglaPromo"
        sin = next(i for i in IDS if i % 3)
        g = (await mira.get(f"/clientes-vip/clientes/{sin}")).json()["promo"]
        assert (g["hay"], g["compro_con_promo"], g["descuento"]) == (True, False, 0)
        r = (await mira.get("/clientes-vip/promo", params={"mes": "2026-11"})).json()
        assert (r["hay"], r["clientes"], r["con_promo"], r["venta_con_promo"], r["descuento"]) == (True, 30, 10, 10_000, 1_500)
        assert "id_cliente" not in str(r)
        assert (await mira.get("/clientes-vip/promo", params={"mes": "2026-10"})).json()["hay"] is False
        async with d.Sesion() as s:
            octubre = (await s.execute(text(
                "SELECT count(*), count(venta_promo) FROM vip_cliente_mes WHERE mes = '2026-10-01'"))).one()
            assert tuple(octubre) == (30, 0)

        # Volver a cargar noviembre sin la promoción: vuelve el «Acá va» (no quedan números de antes).
        await _cargar(emi, ["2026-11"], _sin_promo)
        assert (await mira.get(f"/clientes-vip/clientes/{con}")).json()["promo"]["hay"] is False
        assert (await mira.get("/clientes-vip/promo", params={"mes": "2026-11"})).json()["hay"] is False

        # Sin permiso, nada; un mes que no es un mes, 400.
        assert (await nadie.get("/clientes-vip/promo", params={"mes": "2026-11"})).status_code in (403, 404)
        assert (await mira.get("/clientes-vip/promo", params={"mes": "noviembre"})).status_code == 400
    correr(prueba)


@_con_base
def test_mientras_corre_la_0140_la_carga_y_la_ficha_siguen_andando(entorno):
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Promo0140", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        async with d.Sesion() as s:
            # Antes de la 0140 no están las columnas.
            await s.execute(text("ALTER TABLE vip_cliente_mes DROP COLUMN venta_promo, DROP COLUMN descuento"))
            await s.commit()
        await _cargar(emi, ["2026-11"], _con_promo)   # la tanda va sin la promoción
        r = await emi.get(f"/clientes-vip/clientes/{IDS[0]}")
        assert r.status_code == 200 and r.json()["promo"]["hay"] is False and len(r.json()["meses"]) == 1
        r = await emi.get("/clientes-vip/promo", params={"mes": "2026-11"})
        assert r.status_code == 200 and r.json()["hay"] is False
        assert rutas._HAY_PROMO == {"vista": False}
    correr(prueba)
