"""Clientes VIP, etapa 6 (tarjetas #14, #15 y #16), con la API y una base de verdad (TEST_DATABASE_URL), adentro de una
transacción que se deshace. Todos los datos son INVENTADOS (números de cliente que no existen, cédulas que no son de
nadie, ventas armadas con semilla).

Las cargas de punta a punta (un archivo inventado y uno mal armado: el error dice el número de fila, nunca el valor),
el «qué falta» con su «Acá va», la ficha, el filtro por sexo y edad, los permisos (con y sin VIP, las cuentas
externas), la seguridad por fila de la 0131 y que la API aguanta mientras la 0131 todavía no corrió.
"""
from __future__ import annotations

import json
import os
from datetime import date

import pytest

from app.services import clientes_vip as vip
from app.services import clientes_vip_otras_cargas as otras
from app.services.vip_resumenes import perfil as pf

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from sqlalchemy import text
    from test_tablero_agencia_api import Cliente, _persona, correr

IDS = [9_300_001 + 11 * k for k in range(60)]          # números inventados
MESES = ["2026-09", "2026-10", "2026-11"]


def _fila_vip(i: int, m: str) -> list:
    venta = 10_000 + (i % 97) * 100
    return [i, m, venta, venta // 4, 10, 3, 3, 0, 0, venta // 10, "Sucursal Inventada", f"ALMACEN={venta}"]


async def _cargar_vip(cliente, ids=IDS, meses=MESES) -> None:
    filas = [_fila_vip(i, m) for i in ids for m in meses]
    r = await cliente.post("/clientes-vip/cargas", json={"archivo": "inventado.csv", "meses": meses, "filas": len(filas)})
    assert r.status_code == 200, r.text
    carga = r.json()["id"]
    r = await cliente.post(f"/clientes-vip/cargas/{carga}/filas", json={"filas": filas})
    assert r.status_code == 200, r.text
    # Los totales del mes por categoría y sucursal (los del archivo): todo en «Almacén» y en una sucursal.
    dims = []
    for m in meses:
        total = sum(_fila_vip(i, m)[2] for i in ids)
        for dim, valor in (("categoria", "Almacén"), ("sucursal", "Sucursal Inventada")):
            dims.append({"mes": m, "dimension": dim, "valor": valor, "venta": total, "margen": total // 4,
                         "unidades": 10 * len(ids), "tickets": 3 * len(ids), "clientes": len(ids)})
    r = await cliente.post(f"/clientes-vip/cargas/{carga}/terminar", json={"dimensiones": dims})
    assert r.status_code == 200, r.text


async def _otra_carga(cliente, tipo: str, filas: list, opciones=None, cierre=None, tanda: int = 5000) -> dict:
    r = await cliente.post("/clientes-vip/otras-cargas", json={"tipo": tipo, "archivo": f"{tipo}_inventado.csv",
                                                               "filas_archivo": len(filas), "filas": max(1, len(filas)),
                                                               "opciones": opciones or {}})
    assert r.status_code == 200, r.text
    carga = r.json()["id"]
    for k in range(0, len(filas), tanda):
        r = await cliente.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"desde": k, "filas": filas[k:k + tanda]})
        assert r.status_code == 200, r.text
    r = await cliente.post(f"/clientes-vip/otras-cargas/{carga}/terminar", json=cierre or {})
    assert r.status_code == 200, r.text
    return r.json()


def _persona_inventada(i: int) -> list:
    """[id, sexo, año]: un poco de todo (el navegador ya manda el año; acá también una fecha, por defensa)."""
    k = IDS.index(i)
    sexo = ("F", "M", "Femenino", "x", "", "Z")[k % 6]
    anio = (1980 + k % 40) if k % 7 else ("1975-03-10" if k % 2 else "")
    return [i, sexo, anio]


@pytest.fixture
def entorno(monkeypatch):
    from app.api.routes import clientes_vip as rutas

    monkeypatch.setattr(rutas, "compactar_en_segundo_plano", lambda tablas, xid=None: None)
    monkeypatch.setattr(otras, "_HAY_TABLA", {"vista": False})
    return monkeypatch


# ---------------------------------------------------------------------------
# Parte 1 (#14): sexo y edad
# ---------------------------------------------------------------------------

@_con_base
def test_los_que_compraron_solo_antes_de_la_ventana_estan_en_la_base(entorno):
    """Ivan (28/12/2026): «no los dejes fuera, dejalos adentro». Un cliente que compró solo hace más de 15 meses está
    en la base (Perdido, sin compras en 12 meses, con su última compra) y su sexo y edad se guardan como VIP."""
    viejo = 9_399_999                                    # inventado: compró solo en enero 2025

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Todos", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        await _cargar_vip(emi, ids=[viejo], meses=["2025-01"])
        r = await emi.get(f"/clientes-vip/clientes/{viejo}")
        assert r.status_code == 200, r.text
        c = r.json()["cliente"]
        assert c is not None and c["segmento"] == "Perdido" and c["venta_12m"] == 0 and c["ultimo_mes"] == "2025-01"
        # La carga de sexo y edad lo cuenta como VIP (antes lo descartaba: «no son VIP»).
        res = await _otra_carga(emi, "persona", [[i, "F", 1980] for i in IDS] + [[viejo, "M", 1950]])
        assert res["clientes_vip"] == len(IDS) + 1 and res["no_son_vip"] == 0
        # Rehacer la foto sin volver a cargar un mes: los mismos clientes.
        r = await emi.post("/clientes-vip/clientes/recalcular")
        assert r.status_code == 202 and r.json()["clientes"] == len(IDS) + 1, r.text
        # Sin el permiso de cargar, no.
        solo_ver = Cliente(d.http, await _persona(d, "Solo Ver Todos", permisos=(vip.PERMISO_VER,)))
        assert (await solo_ver.post("/clientes-vip/clientes/recalcular")).status_code == 403
    correr(prueba)


@_con_base
def test_cargar_sexo_y_edad_de_punta_a_punta(entorno):
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Persona", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        # Antes de cargar: el «Acá va» con qué falta y quién lo pasa.
        r = await emi.get("/clientes-vip/etapa6/estado")
        assert r.status_code == 200, r.text
        persona = next(p for p in r.json()["piezas"] if p["clave"] == "persona")
        assert persona["estado"] == "falta" and "Fidelidad" in persona["aca_va"]
        assert "#14" not in persona["aca_va"] and "tarjeta" not in persona["aca_va"]   # sin números de la pizarra
        assert {p["clave"] for p in r.json()["piezas"]} >= {"persona", "documentos", "tienda", "todos", "regla",
                                                             "loyalty", "marca_propia", "salesforce"}
        # Un archivo mal armado: el error dice el número de fila y el motivo, nunca el valor.
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "persona", "archivo": "malo.csv", "filas": 3})
        carga = r.json()["id"]
        for malo, motivo in (([[IDS[0], "F", 1980], ["ABC-secreto", "F", 1980]], "número de cliente"),
                             ([[IDS[0], "F"]], "tiene 2 datos"),
                             ([{"id": "valor-secreto"}], "no es una lista")):
            r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"desde": 100, "filas": malo})
            assert r.status_code == 400 and "La fila 10" in r.json()["detail"] and motivo in r.json()["detail"], r.text
            assert "secreto" not in r.text
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", content=b"{no es json")
        assert r.status_code == 400 and "JSON" in r.text
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "inventado", "filas": 3})
        assert r.status_code == 400
        # El bueno: 60 clientes VIP y uno que no es VIP.
        filas = [_persona_inventada(i) for i in IDS] + [[1, "F", 1990]]
        res = await _otra_carga(emi, "persona", filas, tanda=25)
        assert res["clientes_vip"] == len(IDS) and res["no_son_vip"] == 1
        async with d.Sesion() as s:
            guardado = {int(i): (sx, a, fs, fa) for i, sx, a, fs, fa in (await s.execute(text(
                "SELECT id_cliente, sexo, anio_nacimiento, fuente_sexo, fuente_anio FROM vip_cliente_persona"))).all()}
        k1 = IDS[1]                                    # «M», 1981
        assert guardado[k1] == (2, 1981, "a", "a")
        k7 = IDS[7]                                    # «M» y la fecha entera: queda solo el año
        assert guardado[k7][1] == 1975
        assert IDS[4] not in guardado or guardado[IDS[4]][0] is None    # sexo vacío
        assert guardado[IDS[5]][0] is None             # «Z»: sin dato, contado
        r = await emi.get("/clientes-vip/otras-cargas")
        c = next(x for x in r.json()["cargas"] if x["tipo"] == "persona" and x["estado"] == "lista")
        assert c["contadores"]["sexo_no_reconocido"] == sum(1 for i in IDS if _persona_inventada(i)[1] == "Z")
        # El estado: cargado, con sobre cuántos hay dato.
        persona = next(p for p in (await emi.get("/clientes-vip/etapa6/estado")).json()["piezas"]
                       if p["clave"] == "persona")
        assert persona["estado"] == "cargado" and persona["aca_va"] is None
        assert persona["cobertura"]["de"] == len(IDS) and persona["cobertura"]["sexo"].startswith("con dato")
        # La ficha: el sexo, el tramo y la edad como rango; nunca la fecha ni el año.
        r = await emi.get(f"/clientes-vip/clientes/{k7}")
        assert r.status_code == 200, r.text
        x = r.json()["persona"]
        hoy = date.today().year
        assert x["sexo"] == "Masculino" and x["edad_aproximada"]["hasta"] == hoy - 1975
        assert "1975" not in r.text and "anio" not in r.text and x["fuente_edad"] == "el archivo de Fidelidad"
        # Salesforce completó el año de uno que el archivo no trae: el archivo manda solo donde trae el dato.
        async with d.Sesion() as s:
            await s.execute(text("UPDATE vip_cliente_persona SET anio_nacimiento = 1966, fuente_anio = 's' "
                                 "WHERE id_cliente = :i"), {"i": IDS[0]})
            await s.commit()
        # Un archivo nuevo marcado como la lista entera: el que no vino se va (lo de Salesforce se queda).
        nuevo = [[IDS[0], "F", ""]] + [_persona_inventada(i) for i in IDS[2:]]
        res = await _otra_carga(emi, "persona", nuevo, opciones={"reemplazar": True})
        assert res["reemplazo"] and "lista entera" in res["aviso"]
        async with d.Sesion() as s:
            g2 = {int(i): (sx, a, fa) for i, sx, a, fa in (await s.execute(text(
                "SELECT id_cliente, sexo, anio_nacimiento, fuente_anio FROM vip_cliente_persona"))).all()}
        assert IDS[1] not in g2 and 1 not in g2
        assert g2[IDS[0]] == (1, 1966, "s")
    correr(prueba)


@_con_base
def test_sexo_y_fecha_en_dos_archivos_y_un_archivo_parcial_no_borran_nada(entorno):
    """El sexo en un archivo y la fecha en otro: el segundo no borra lo del primero (antes el upsert ponía el sexo en
    NULL y terminar borraba el resto: «sexo: con dato 0 de N»). Y un archivo con solo los clientes nuevos, sin marcar
    «es la lista entera», no borra a los demás."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Dos Archivos", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        res = await _otra_carga(emi, "persona", [[i, "F" if k % 2 else "M", ""] for k, i in enumerate(IDS)],
                                opciones={"columnas": ["id_cliente", "sexo"]})
        assert res["con_sexo"] == len(IDS) and res["datos"] == ["sexo"] and not res["reemplazo"]
        res = await _otra_carga(emi, "persona", [[i, "", 1970 + k % 30] for k, i in enumerate(IDS)],
                                opciones={"columnas": ["id_cliente", "nacimiento"], "reemplazar": True})
        assert res["con_sexo"] == len(IDS) and res["con_anio"] == len(IDS), res
        pieza = next(p for p in (await emi.get("/clientes-vip/etapa6/estado")).json()["piezas"] if p["clave"] == "persona")
        assert pieza["cobertura"]["con_sexo"] == len(IDS)
        # Un archivo parcial (solo 5 clientes, sin marcar la lista entera): los otros quedan como estaban.
        res = await _otra_carga(emi, "persona", [[i, "M", 1990] for i in IDS[:5]],
                                opciones={"columnas": ["id_cliente", "sexo", "nacimiento"]})
        assert res["con_sexo"] == len(IDS) and res["con_anio"] == len(IDS) and "quedaron como estaban" in res["aviso"]
        async with d.Sesion() as s:
            g = {int(i): (sx, a) for i, sx, a in (await s.execute(text(
                "SELECT id_cliente, sexo, anio_nacimiento FROM vip_cliente_persona"))).all()}
        assert g[IDS[0]] == (2, 1990) and g[IDS[9]] == (2 if 9 % 2 == 0 else 1, 1979)
        # Un archivo sin sexo ni fecha no se acepta.
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "persona", "filas": 1,
                                                               "opciones": {"columnas": ["id_cliente", "cedula"]}})
        assert r.status_code == 400
    correr(prueba)


async def _guardar_perfil(d, mes: str, ids, hay_persona=True, columnas_persona=True) -> None:
    from app.models.clientes_vip import VipClientePerfil

    n = len(ids)
    cols = {"ids": ids, "sucursal": [0] * n, "canal": [k % 2 for k in range(n)], "estado": [0] * n,
            "quintil": [1 + k % 5 for k in range(n)], "tipo": [0] * n, "online": [10] * n, "venta_12m": [100_000] * n}
    if columnas_persona:
        cols["sexo"] = [1 + k % 2 for k in range(n)]
        cols["edad"] = [3 if k % 3 else 0 for k in range(n)]
        datos = pf.armar_perfil(mes, ["Sucursal Inventada"], True, cols, "inv", hay_persona)
    else:
        datos = pf.empaquetar({"tipo": "perfil", "v": 1, "mes": mes, "clientes": n, "sucursales": ["Sucursal Inventada"],
                               "hay_canal": True}, [(c, t, cols[c]) for c, t in pf.COLUMNAS_PERFIL if c in cols])
    async with d.Sesion() as s:
        await s.execute(text("DELETE FROM vip_cliente_perfil WHERE mes = :m"), {"m": vip.mes_de(mes)})
        s.add(VipClientePerfil(mes=vip.mes_de(mes), datos=datos, huella="inv", version=4, clientes=n, bytes=len(datos)))
        await s.commit()


@_con_base
def test_el_filtro_por_sexo_y_edad_y_la_composicion_de_un_grupo(entorno):
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Filtro", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        # Sin sexo y edad cargados: 400 con el «Acá va».
        await _guardar_perfil(d, MESES[-1], IDS, hay_persona=False)
        r = await emi.get("/clientes-vip/gestion/perfil", params={"sexo": "femenino"})
        assert r.status_code == 400 and "Acá va" in r.text and "Fidelidad" in r.text, r.text
        # Un perfil de antes (sin las columnas): 409, se está rearmando.
        await _guardar_perfil(d, MESES[-1], IDS, columnas_persona=False)
        r = await emi.get("/clientes-vip/gestion/perfil", params={"edad": "35_44"})
        assert r.status_code == 409 and "rearmando" in r.text, r.text
        assert (await emi.get("/clientes-vip/gestion/perfil", params={"canal": "salon"})).status_code == 200
        # Con el perfil rearmado y los datos: el reparto real y el grupo.
        await _guardar_perfil(d, MESES[-1], IDS)
        r = await emi.get("/clientes-vip/gestion/perfil", params={"sexo": "femenino"})
        assert r.status_code == 200, r.text
        cuerpo = r.json()
        assert cuerpo["filtro"]["clientes"] == len(IDS) // 2 and cuerpo["filtro"]["texto"] == "Femenino"
        assert [v["valor"] for v in cuerpo["perfil"]["sexo"]["valores"]] == ["Femenino"]
        r = await emi.get("/clientes-vip/gestion/perfil")
        assert r.json()["perfil"]["edad"]["con_dato"] == sum(1 for k in range(len(IDS)) if k % 3)
        r = await emi.get("/clientes-vip/clientes", params={"sexo": "masculino", "edad": "35_44"})
        assert r.status_code == 200 and r.json()["filtro"]["clientes"] == sum(
            1 for k in range(len(IDS)) if k % 2 == 1 and k % 3), r.text
        assert (await emi.get("/clientes-vip/gestion/perfil", params={"sexo": "nadie"})).status_code == 400
        # Comparar: mujeres contra hombres.
        r = await emi.get("/clientes-vip/gestion/comparar", params={"sexo": "femenino", "vs_sexo": "masculino"})
        assert r.status_code == 200 and r.json()["a"]["clientes"] + r.json()["b"]["clientes"] == len(IDS), r.text
        # La composición de un grupo para accionar: solo porcentajes y sobre cuántos, nunca un número de cliente.
        r = await emi.get("/clientes-vip/gestion/grupo/composicion", params={"clave": "segmento", "canal": "ecommerce"})
        assert r.status_code == 200, r.text
        comp = r.json()["composicion"]
        assert comp["sexo"]["de"] == len(IDS) // 2 and all("clientes" not in v for v in comp["sexo"]["valores"])
        assert set(comp) == {"sexo", "edad", "quintil", "canal", "tipo"}
        assert not any(str(i) in r.text for i in IDS)
        # Los valores y el «sin dato» van sobre la misma base (todos los del grupo): suman 100%. Antes los valores iban
        # sobre los que tienen dato y el «sin dato» sobre todos (una barra daba 140%).
        edad = comp["edad"]
        assert edad["sin_dato"]["pct"] > 0
        assert abs(sum(v["pct"] for v in edad["valores"]) + edad["sin_dato"]["pct"] - 100) < 0.2
        assert all(v["pct_de_los_con_dato"] >= v["pct"] for v in edad["valores"])
        # Con un grupo chico (menos de 10 en el perfil), solo cuántos son.
        await _guardar_perfil(d, MESES[-1], IDS[:6])
        r = await emi.get("/clientes-vip/gestion/grupo/composicion", params={"clave": "segmento", "canal": "ecommerce"})
        assert r.status_code == 200 and r.json()["composicion"] is None and "menos de 10" in r.json()["aviso"], r.text
        assert r.json()["en_el_perfil"] == 3
        await _guardar_perfil(d, MESES[-1], IDS)
        # Y la lista del grupo con sexo, para Salesforce.
        r = await emi.get("/clientes-vip/gestion/grupo", params={"clave": "segmento", "sexo": "femenino"})
        assert r.status_code == 200 and r.text.count("\n") == 1 + len(IDS) // 2
    correr(prueba)


@_con_base
def test_recien_cargados_sexo_y_edad_el_filtro_dice_que_se_esta_rearmando(entorno):
    """Fidelidad subió sexo y edad y la etapa 2 todavía no rearmó los meses: el perfil ya trae las columnas pero sin el
    dato. Antes contestaba 400 «Acá va: falta… lo pasa Fidelidad», como si no lo hubiera subido."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Rearmando", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        await _guardar_perfil(d, MESES[-1], IDS, hay_persona=False)
        r = await emi.get("/clientes-vip/gestion/perfil", params={"sexo": "femenino"})
        assert r.status_code == 400 and "Acá va" in r.text           # todavía no cargó nadie
        await _otra_carga(emi, "persona", [_persona_inventada(i) for i in IDS])
        for ruta in ("/clientes-vip/gestion/perfil", "/clientes-vip/clientes", "/clientes-vip/gestion/grupo"):
            params = {"sexo": "femenino", **({"clave": "segmento"} if ruta.endswith("grupo") else {})}
            r = await emi.get(ruta, params=params)
            assert r.status_code == 409 and "rearmando" in r.text, (ruta, r.status_code, r.text)
        r = await emi.get("/clientes-vip/gestion/comparar", params={"canal": "salon", "vs_sexo": "femenino"})
        assert r.status_code == 409 and "rearmando" in r.text, r.text
        # El Perfil sin filtro (y «Cómo se compone»): «se están rearmando», con la marca para que la pantalla vuelva a
        # mirar sola. Antes seguía con «Acá va: falta el sexo…; los sube Fidelidad», justo después de subirlos.
        r = await emi.get("/clientes-vip/gestion/perfil")
        sexo = r.json()["perfil"]["sexo"]
        assert r.status_code == 200 and sexo.get("rearmando") is True and "rearmando" in sexo["aca_va"], r.text
        r = await emi.get("/clientes-vip/gestion/grupo/composicion", params={"clave": "segmento"})
        if r.status_code == 200 and r.json().get("composicion"):
            assert r.json()["composicion"]["sexo"].get("rearmando") is True, r.text
    correr(prueba)


# ---------------------------------------------------------------------------
# Parte 2 (#15): la tienda, la regla y quiénes serían VIP hoy
# ---------------------------------------------------------------------------

def _tienda_inventada(con_iva=False) -> list:
    """[mes, categoría, sucursal, venta, margen, unidades, tickets, clientes]: la tienda vende 10 veces lo de los VIP."""
    filas = []
    for m in MESES:
        vip_mes = sum(_fila_vip(i, m)[2] for i in IDS)
        filas += [[m, "", "", vip_mes * 10, None, None, None, None], [m, "ALMACEN", "", vip_mes * 8, None, None, 900, None],
                  [m, "Bebidas", "", vip_mes * 2, None, None, None, None], [m, "", "Sucursal Inventada", vip_mes * 4,
                                                                            None, None, None, None]]
    return filas


@_con_base
def test_la_tienda_el_peso_y_el_rango_con_iva(entorno):
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Tienda", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        r = await emi.get("/clientes-vip/tienda/peso")
        assert r.status_code == 200 and "inteligencia comercial" in r.json()["aca_va"].lower(), r.text
        # Una fila mal armada: el número de fila, nunca el valor.
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "tienda", "filas": 2})
        carga = r.json()["id"]
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas",
                           json={"desde": 0, "filas": [["2026-11", "X", "", "monto-secreto"]]})
        assert r.status_code == 400 and "La fila 1" in r.text and "secreto" not in r.text
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"filas": [["noviembre", "X", "", 1]]})
        assert r.status_code == 400 and "AAAA-MM" in r.text
        # La buena: sin IVA, el peso exacto.
        res = await _otra_carga(emi, "tienda", _tienda_inventada())
        assert res["meses"] == MESES and res["cobertura"]["meses_con_vip"] == 3
        r = await emi.get("/clientes-vip/tienda/peso")
        p = r.json()
        assert p["mes"] == "2026-11" and all(x["pct"] == 10.0 for x in p["meses"]) and not p["es_estimacion"]
        cats = {f["valor"]: f["pct"] for f in p["detalle"]["categoria"]["filas"]}
        assert cats == {"ALMACEN": 12.5}                  # «Almacén» de los VIP cruza con «ALMACEN» de la tienda
        assert {f["valor"]: f["pct"] for f in p["detalle"]["sucursal"]["filas"]} == {"Sucursal Inventada": 25.0}
        assert [x["valor"] for x in p["detalle"]["categoria"]["no_cruzan"]["tienda"]] == ["Bebidas"]
        assert (await emi.get("/clientes-vip/tienda/peso", params={"mes": "2026-09"})).json()["mes"] == "2026-09"
        assert (await emi.get("/clientes-vip/tienda/peso", params={"mes": "2026-99"})).status_code == 400
        # Con IVA (otra carga de los mismos meses los reemplaza): rango y «Estimación».
        await _otra_carga(emi, "tienda", _tienda_inventada(), opciones={"con_iva": True})
        p = (await emi.get("/clientes-vip/tienda/peso")).json()
        assert p["es_estimacion"] and p["meses"][-1]["rango"] == [10.0, 12.2] and "Estimación" in p["regla"]
        async with d.Sesion() as s:
            n = (await s.execute(text("SELECT count(*) FROM vip_tienda_mes"))).scalar()
        assert n == 4 * len(MESES)
        pieza = next(x for x in (await emi.get("/clientes-vip/etapa6/estado")).json()["piezas"] if x["clave"] == "tienda")
        assert pieza["estado"] == "cargado" and pieza["cobertura"]["con_iva"]
    correr(prueba)


@_con_base
def test_una_carga_de_la_tienda_cortada_a_la_mitad_no_mezcla_meses(entorno):
    """Las tandas de la tienda van a la espera y pasan todas juntas al terminar. Antes se escribían en vip_tienda_mes a
    medida que llegaban: una carga cortada dejaba el total nuevo con las categorías viejas, y el peso los mezclaba sin
    avisar."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Tienda Cortada", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        await _otra_carga(emi, "tienda", _tienda_inventada())
        antes = (await emi.get("/clientes-vip/tienda/peso")).json()
        assert all(x["pct"] == 10.0 for x in antes["meses"])
        # Una carga nueva (la tienda vende el doble) que se corta después de la primera tanda.
        nueva = [[m, c, s_, v * 2, *rest] for m, c, s_, v, *rest in _tienda_inventada()]
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "tienda", "filas": len(nueva)})
        carga = r.json()["id"]
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"desde": 0, "filas": nueva[:3]})
        assert r.status_code == 200, r.text
        # Lo que se ve no cambió: ni el total ni las categorías del mes.
        despues = (await emi.get("/clientes-vip/tienda/peso")).json()
        assert [x["pct"] for x in despues["meses"]] == [x["pct"] for x in antes["meses"]]
        assert despues["detalle"] == antes["detalle"]
        # Al terminar, todo junto.
        for k in range(3, len(nueva), 3):
            await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"desde": k, "filas": nueva[k:k + 3]})
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/terminar", json={})
        assert r.status_code == 200, r.text
        assert all(x["pct"] == 5.0 for x in (await emi.get("/clientes-vip/tienda/peso")).json()["meses"])
        async with d.Sesion() as s:
            partes = (await s.execute(text("SELECT count(*) FROM vip_carga_partes WHERE carga_id = :c"),
                                      {"c": carga})).scalar()
        assert partes == 0
    correr(prueba)


@_con_base
def test_nan_o_infinito_en_una_tanda_es_400_y_no_500(entorno):
    """json.loads acepta NaN e Infinity: antes llegaban a un int() y el pedido terminaba en 500."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi NaN", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "persona", "filas": 2})
        carga = r.json()["id"]
        for cuerpo in (b'{"filas":[[NaN,"F",1980]]}', b'{"filas":[[1,"F",NaN]]}', b'{"filas":[[1,"F",Infinity]]}',
                       b'{"filas":[[1e400,"F",1980]]}'):
            r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", content=cuerpo)
            assert r.status_code == 400 and "JSON" in r.text, (cuerpo, r.status_code, r.text)
        r = await emi.post("/clientes-vip/cargas", json={"archivo": "x.csv", "meses": ["2026-12"], "filas": 1})
        carga_vip = r.json()["id"]
        fila = _fila_vip(IDS[0], "2026-12")
        cuerpo = json.dumps({"filas": [fila]}).replace("]]", ', "NAN_AQUI"]]').replace('"NAN_AQUI"', "NaN").encode()
        r = await emi.post(f"/clientes-vip/cargas/{carga_vip}/filas", content=cuerpo)
        assert r.status_code == 400, r.text
        # Y las lecturas de cada dato, por si un número raro llegara igual: el error de la fila, nunca un 500.
        with pytest.raises(otras.FilaInvalida):
            otras.numero_de_cliente(float("nan"), 3)
        with pytest.raises(otras.FilaInvalida):
            otras.numero_de_cliente(float("inf"), 3)
        from app.services import clientes_vip_documento as documento
        from app.services import clientes_vip_persona as persona_svc
        assert persona_svc.leer_anio(float("nan")) == (None, False)
        with pytest.raises(documento.DocumentoInvalido):
            documento.formas(float("nan"))
    correr(prueba)


@_con_base
def test_la_regla_y_quienes_serian_vip_hoy_en_la_api(entorno):
    from app.services import clientes_vip_tienda as ti
    from app.services.vip_etapa6 import servicio as e6

    lanzados = []

    async def no_lanzar(que, motivo):
        lanzados.append(que)
    entorno.setattr(e6, "despues_de_una_carga", no_lanzar)

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Seleccion", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        caro = Cliente(d.http, await _persona(d, "Caro Seleccion", permisos=(vip.PERMISO_VER,)))
        await _cargar_vip(emi)
        r = await emi.get("/clientes-vip/tienda/seleccion")
        assert r.status_code == 200 and "inteligencia comercial" in r.json()["aca_va"].lower(), r.text
        # La regla: la valida y la guarda; solo quien carga.
        regla = {"desde": "2025-01", "hasta": "2025-12", "criterio": "top", "n": 50, "meses_min": 3}
        assert (await caro.put("/clientes-vip/tienda/regla", json=regla)).status_code == 403
        r = await emi.put("/clientes-vip/tienda/regla", json={**regla, "criterio": "otro"})
        assert r.status_code == 400
        r = await emi.put("/clientes-vip/tienda/regla", json=regla)
        assert r.status_code == 200 and r.json()["regla"]["n"] == 50, r.text
        # La venta de todos los clientes: se guarda en partes y se lanza el cálculo.
        trimestres = [{"t": f"{2024 + q // 4}-T{q % 4 + 1}", "completo": True, "meses": []} for q in range(8)]
        filas = [[i, [1000.0 + k] * 8, [3] * 8] for k, i in enumerate(IDS)] + [[1, [5.0] * 8, [1] * 8]]
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "todos", "filas": len(filas),
                                                               "opciones": {"trimestres": trimestres, "tope": 50_000}})
        assert r.status_code == 200, r.text
        carga = r.json()["id"]
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"filas": [[IDS[0], [1] * 7, [3] * 8]]})
        assert r.status_code == 400 and "8 trimestres" in r.text
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"filas": [[IDS[0], [1] * 8, [4] * 8]]})
        assert r.status_code == 400 and "0 a 3" in r.text
        for k in range(0, len(filas), 20):
            r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"desde": k, "filas": filas[k:k + 20]})
            assert r.status_code == 200, r.text
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/terminar", json={"totales": [{"venta": 1}] * 7})
        assert r.status_code == 400 and "8 trimestres" in r.text
        totales = [{"venta": 10 ** 7, "compradores": 1000, "p50": 100, "p90": 900, "p99": 5000}] * 8
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/terminar", json={"totales": totales, "clientes_total": 1000})
        assert r.status_code == 200 and r.json()["clientes_en_el_resumen"] == len(filas), r.text
        assert [q for q in lanzados if q != "alertas"] == ["seleccion", "seleccion"]   # la regla y la carga
        async with d.Sesion() as s:
            partes = (await s.execute(text("SELECT count(*), sum(filas) FROM vip_carga_partes WHERE carga_id = :c"),
                                      {"c": carga})).one()
        assert partes[0] == 4 and partes[1] == len(filas)
        # Mientras se calcula: lo dice.
        r = await emi.get("/clientes-vip/tienda/seleccion")
        assert r.json()["calculando"] and r.json()["regla_cargada"]["n"] == 50
        # Lo que deja el trabajo (acá, a mano): el resumen sin ids y las listas.
        from app.jobs import vip_etapa6 as job
        from app.services.vip_etapa6 import seleccion as se
        import numpy as np

        t = se.Todos(ids=np.array([f[0] for f in filas]), V=np.array([f[1] for f in filas]),
                     M=np.array([f[2] for f in filas]), trimestres=trimestres, totales=totales)
        resumen, entran, salen = se.calcular(t, IDS[:40] + IDS[50:])
        async with d.Sesion() as s:
            h = await e6.huella_actual(s, "seleccion")
            await s.execute(text("INSERT INTO vip_calculo (clave, datos, huella, estado) VALUES ('seleccion', :d, :h, "
                                 "'lista')"), {"d": ti.gz(resumen), "h": h})
            for quien, ids in (("entran", entran), ("salen", salen)):
                await s.execute(text("INSERT INTO vip_por_cliente (clave, datos, huella, clientes) VALUES (:c, :d, :h, :n)"),
                                {"c": f"seleccion:{quien}", "d": job._lista(np.asarray(ids), quien, h), "h": h,
                                 "n": len(ids)})
            await s.commit()
        r = await caro.get("/clientes-vip/tienda/seleccion")
        cuerpo = r.json()
        assert r.status_code == 200 and cuerpo["estado"]["estado"] == "lista" and cuerpo["hoy"]["saldrian"]["clientes"]
        assert not any(str(i) in r.text for i in IDS)        # solo totales
        # Las listas para Salesforce: con su registro de quién las bajó.
        r = await caro.get("/clientes-vip/tienda/seleccion/lista", params={"quien": "salen"})
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
        assert r.text.count("\n") == 1 + len(salen) and str(salen[0]) in r.text
        assert (await caro.get("/clientes-vip/tienda/seleccion/lista", params={"quien": "otros"})).status_code == 422
        from app.models.audit_log import AuditLog
        from sqlalchemy import select
        async with d.Sesion() as s:
            acc = (await s.execute(select(AuditLog).where(AuditLog.action == "clientes_vip.seleccion.bajar"))).scalars().all()
        assert acc and acc[-1].details["clientes"] == len(salen) and "huella" in acc[-1].details
        # «No calificarían» es un grupo para accionar: se baja y se registra como los demás.
        r = await emi.get("/clientes-vip/gestion/grupo", params={"clave": "no_calificarian"})
        assert r.status_code == 200 and r.text.count("\n") == 1 + len(salen), r.text
        # Otra carga de todos los clientes deja solo las partes de la última.
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "todos", "filas": 1,
                                                               "opciones": {"trimestres": trimestres}})
        otra = r.json()["id"]
        await emi.post(f"/clientes-vip/otras-cargas/{otra}/filas", json={"filas": filas[:1]})
        assert (await emi.post(f"/clientes-vip/otras-cargas/{otra}/terminar", json={"totales": totales})).status_code == 200
        async with d.Sesion() as s:
            quedan = (await s.execute(text("SELECT DISTINCT carga_id FROM vip_carga_partes"))).scalars().all()
        assert quedan == [otra]
        r = await emi.get("/clientes-vip/tienda/seleccion")
        assert r.json()["desactualizado"]
        # La lista guardada es de antes de esa carga: se baja igual, pero dice que está desactualizada.
        r = await caro.get("/clientes-vip/tienda/seleccion/lista", params={"quien": "salen"})
        assert r.status_code == 200 and r.headers["x-lista-desactualizada"] == "1"
        assert "X-Lista-Desactualizada" in r.headers["access-control-expose-headers"]
    correr(prueba)


async def _seleccion_y_loyalty_a_mano(d, seleccion: dict | None, estado_sel: str, estado_loy: str) -> None:
    """Lo que dejaría el trabajo: las cargas «listas» de todos los clientes y de Loyalty y su cálculo (sin el trabajo)."""
    from app.services import clientes_vip_tienda as ti

    async with d.Sesion() as s:
        for tipo, meta in (("todos", {"opciones": {"trimestres": [{"t": "2025-T1", "completo": True}]}}),
                           ("loyalty", {"opciones": {"meses": ["2026-11"]}})):
            await s.execute(text("INSERT INTO vip_cargas_extra (tipo, archivo, filas, estado, meta, terminada_at) "
                                 "VALUES (:t, 'inventado', 1, 'lista', CAST(:m AS json), now())"),
                            {"t": tipo, "m": json.dumps(meta)})
        await s.execute(text("INSERT INTO vip_calculo (clave, datos, estado, error) VALUES ('seleccion', :d, :e, :err)"),
                        {"d": ti.gz(seleccion) if seleccion else None, "e": estado_sel,
                         "err": "memoria: el trabajo pasó su tope de memoria" if estado_sel == "fallo" else None})
        await s.execute(text("INSERT INTO vip_calculo (clave, estado, error) VALUES ('loyalty', :e, :err)"),
                        {"e": estado_loy, "err": "memoria: el trabajo pasó su tope de memoria"
                         if estado_loy == "fallo" else None})
        await s.commit()


@_con_base
def test_si_la_seleccion_no_se_pudo_calcular_las_listas_dicen_el_aca_va(entorno):
    """Si el número de cliente no cruza (o la regla no llega), el trabajo guarda el «Acá va» y ninguna lista. Antes
    guardaba listas vacías: «No calificarían hoy» daba 0 clientes y el CSV, solo el encabezado."""
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi No Cruza", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        no_cruza = {"calidad": {"vip": 60, "vip_en_el_archivo": 0, "pct": 0.0},
                    "aca_va": "El número de cliente no cruza: solo 0.0% de los VIP de hoy están en el archivo."}
        await _seleccion_y_loyalty_a_mano(d, no_cruza, "lista", "lista")
        r = await emi.get("/clientes-vip/tienda/seleccion/lista", params={"quien": "salen"})
        assert r.status_code == 409 and "no cruza" in r.json()["detail"], r.text
        r = await emi.get("/clientes-vip/gestion/grupo", params={"clave": "no_calificarian"})
        assert r.status_code == 404 and "no cruza" in r.json()["detail"], r.text
        assert "no cruza" in (await emi.get("/clientes-vip/tienda/seleccion")).json()["aca_va"]
    correr(prueba)


@_con_base
def test_un_recalculo_que_falla_encima_de_uno_anterior_se_ve(entorno):
    """Con Selección y Loyalty ya calculados, un recálculo que falla (memoria, 15 minutos, base llena) dejaba lo de
    antes como si fuera lo de ahora: sin aviso, sin rojo, y «Otros datos» en «Cargado» en verde."""
    from app.services import clientes_vip_tienda as ti

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Fallo Encima", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        anterior = {"calidad": {"vip": 60, "vip_en_el_archivo": 60, "pct": 100.0, "trimestres": ["2025-T1"]},
                    "regla": {"origen": "deducida", "texto": "Los 60 que más compraron de enero a marzo 2025."},
                    "hoy": {"seguirian": {"clientes": 50}, "saldrian": {"clientes": 10}, "entrarian": {"clientes": 10}}}
        await _seleccion_y_loyalty_a_mano(d, anterior, "fallo", "fallo")
        async with d.Sesion() as s:
            await s.execute(text("UPDATE vip_calculo SET datos = :d WHERE clave = 'loyalty'"),
                            {"d": ti.gz({"meses": [{"mes": "2026-11", "canjes": 3}], "T": "2026-11"})})
            await s.commit()
        sel = (await emi.get("/clientes-vip/tienda/seleccion")).json()
        assert sel["fallo"] is True and sel["hoy"]["saldrian"]["clientes"] == 10, sel
        assert "memoria" in sel["mensaje"] and "cálculo anterior" in sel["mensaje"]
        loy = (await emi.get("/clientes-vip/loyalty/resumen")).json()
        assert loy["fallo"] is True and loy["meses"][0]["canjes"] == 3 and "cálculo anterior" in loy["mensaje"], loy
        piezas = {p["clave"]: p for p in (await emi.get("/clientes-vip/etapa6/estado")).json()["piezas"]}
        assert piezas["todos"]["estado"] == "fallo" and piezas["loyalty"]["estado"] == "fallo", piezas
        assert "memoria" in piezas["todos"]["calculo"]["error"]
    correr(prueba)


@_con_base
def test_volver_a_calcular_lo_pide_quien_carga(entorno):
    """«Volver a calcular» de un cálculo que falló: la revisión de cada hora no lo relanza con los mismos datos."""
    from app.services.vip_etapa6 import servicio

    pedidos: list[tuple[str, str]] = []

    async def agendar(que, motivo):
        pedidos.append((que, motivo))
    entorno.setattr(servicio, "despues_de_una_carga", agendar)

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Recalcula", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        ve = Cliente(d.http, await _persona(d, "Vera Solo Mira", permisos=(vip.PERMISO_VER,)))
        await _cargar_vip(emi)
        r = await emi.post("/clientes-vip/etapa6/recalcular", params={"que": "seleccion"})
        assert r.status_code == 409 and "Acá va" in r.json()["detail"], r.text       # sin la venta de todos
        await _seleccion_y_loyalty_a_mano(d, None, "fallo", "fallo")
        r = await ve.post("/clientes-vip/etapa6/recalcular", params={"que": "seleccion"})
        assert r.status_code == 403, r.text
        r = await emi.post("/clientes-vip/etapa6/recalcular", params={"que": "otra"})
        assert r.status_code == 422, r.text
        for que in ("seleccion", "loyalty"):
            r = await emi.post("/clientes-vip/etapa6/recalcular", params={"que": que})
            assert r.status_code == 202 and r.json()["calculando"] is True, r.text
        assert [q for q, _m in pedidos if q != "alertas"] == ["seleccion", "loyalty"]
    correr(prueba)


@_con_base
def test_valentina_dice_si_la_seleccion_o_loyalty_fallaron(entorno):
    """Sin datos guardados, Valentina decía siempre «falta la venta de todos los clientes», aunque estuviera cargada y
    el cálculo hubiera fallado; de Loyalty perdía «fallo» y «mensaje» y recibía solo meses: []."""
    from app.services import valentina_vip

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Fallo", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        await _seleccion_y_loyalty_a_mano(d, None, "fallo", "fallo")
        async with d.Sesion() as s:
            t = await valentina_vip.tienda_y_seleccion(s)
            lo_ = await valentina_vip.loyalty_y_salesforce(s)
        assert t["seleccion"]["fallo"] and "memoria" in t["seleccion"]["mensaje"], t
        assert "inteligencia comercial" not in json.dumps(t["seleccion"])
        assert lo_["loyalty"]["fallo"] and "memoria" in lo_["loyalty"]["mensaje"], lo_
    correr(prueba)


def test_valentina_no_recibe_el_sexo_ni_la_edad_de_un_cliente(monkeypatch):
    """buscar_clientes sin filtro general devuelve las filas al modelo: con sexo y edad cargados, el perfil de cada fila
    traía «sexo» y «edad» de ese cliente. Ahora se sacan (en la pantalla siguen, para quien tiene el permiso)."""
    import asyncio

    from app.services import clientes_vip as vip_svc
    from app.services import valentina_vip

    async def lista_falsa(db, **kw):
        assert kw.get("traer_perfil")
        return {"total": 1, "filas": [{"id_cliente": 9_300_001, "perfil": {"quintil": 5, "tipo": "Almacén",
                                                                            "sexo": "Femenino", "edad": "35 a 44"}}]}
    monkeypatch.setattr(vip_svc, "lista_de_clientes", lista_falsa)

    async def sin_alertas(*a):
        return None
    monkeypatch.setattr(valentina_vip, "_en_orden", sin_alertas)

    async def anotar(*a):
        return None
    salida = asyncio.run(valentina_vip._herramienta(None, "buscar_clientes", {"texto": "9300001"}, anotar, {}, None,
                                                    ["2026-11"]))
    datos = json.loads(salida)
    assert datos["clientes"][0]["perfil"] == {"quintil": 5, "tipo": "Almacén"}
    assert "Femenino" not in salida and "35 a 44" not in salida


# ---------------------------------------------------------------------------
# Parte 3 (#16): las cédulas, Loyalty, marca propia y Salesforce
# ---------------------------------------------------------------------------

CLAVE = "clave-inventada-de-las-rutas"


def _cedula(k: int) -> str:
    from app.services import clientes_vip_documento as doc

    base = str(4_100_000 + k)
    return base + str(doc.digito_verificador(base))


@_con_base
def test_las_cedulas_solo_como_hmac_y_nunca_en_una_respuesta(entorno):
    from app.core.config import settings
    from app.services import clientes_vip_documento as doc

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Cedulas", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        # Sin la clave en el servidor: 409, con qué falta.
        entorno.setattr(settings, "VIP_CEDULA_SAL", "")
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "documentos", "filas": 2})
        assert r.status_code == 409 and "VIP_CEDULA_SAL" in r.text
        pieza = next(p for p in (await emi.get("/clientes-vip/etapa6/estado")).json()["piezas"] if p["clave"] == "documentos")
        assert pieza["estado"] == "falta" and "VIP_CEDULA_SAL" in pieza["aca_va"]
        entorno.setattr(settings, "VIP_CEDULA_SAL", CLAVE)
        # Una fila mal armada: el número de fila, nunca el valor.
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "documentos", "filas": 2})
        carga = r.json()["id"]
        mala = "998877665544332211009988"
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"desde": 40, "filas": [[IDS[0], mala]]})
        assert r.status_code == 400 and "La fila 41" in r.text and mala not in r.text
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"filas": [[IDS[0], {"cedula": mala}]]})
        assert r.status_code == 400 and mala not in r.text
        # La buena.
        filas = [[i, _cedula(k)] for k, i in enumerate(IDS[:40])]
        res = await _otra_carga(emi, "documentos", filas)
        assert res["clientes_vip_con_cedula"] == 40 and res["cobertura"].startswith("con dato 40")
        async with d.Sesion() as s:
            guardado = (await s.execute(text("SELECT id_cliente, doc_hash, fuente FROM vip_cliente_documento"))).all()
        assert len(guardado) >= 40 and all(len(h) == 64 and f == "d" for _i, h, f in guardado)
        todo = " ".join(h for _i, h, _f in guardado)
        for k in range(40):
            assert _cedula(k) not in todo and _cedula(k)[:7] not in todo
        assert (IDS[0], doc.hash_de(_cedula(0), CLAVE), "d") in [(int(i), h, f) for i, h, f in guardado]
        # La carga VIP de siempre con el 13.º dato: la cédula va a HMAC, no a vip_cliente_mes.
        filas_vip = [_fila_vip(i, "2026-12") + ([_cedula(100 + k)] if k < 5 else []) for k, i in enumerate(IDS[40:])]
        r = await emi.post("/clientes-vip/cargas", json={"archivo": "con_cedula.csv", "meses": ["2026-12"],
                                                         "filas": len(filas_vip)})
        carga_vip = r.json()["id"]
        r = await emi.post(f"/clientes-vip/cargas/{carga_vip}/filas", json={"filas": filas_vip})
        assert r.status_code == 200 and r.json()["cedulas"]["guardadas"] == 5, r.text
        assert not any(_cedula(100 + k) in r.text for k in range(5))
        r = await emi.post(f"/clientes-vip/cargas/{carga_vip}/filas", json={"filas": [_fila_vip(IDS[0], "2026-12") + [[1]]]})
        assert r.status_code == 400
        async with d.Sesion() as s:
            n_v = (await s.execute(text("SELECT count(*) FROM vip_cliente_documento WHERE fuente = 'v'"))).scalar()
            texto_mes = " ".join(str(x) for x in (await s.execute(text(
                "SELECT sucursal, categorias FROM vip_cliente_mes WHERE mes = '2026-12-01'"))).all())
        assert n_v >= 5 and not any(_cedula(100 + k) in texto_mes for k in range(5))
        # Del registro de accesos y de las respuestas, ninguna cédula.
        from app.models.audit_log import AuditLog
        from sqlalchemy import select
        async with d.Sesion() as s:
            registro = " ".join(str(a.details) for a in (await s.execute(select(AuditLog))).scalars())
        assert not any(_cedula(k) in registro for k in range(40))
        pieza = next(p for p in (await emi.get("/clientes-vip/etapa6/estado")).json()["piezas"] if p["clave"] == "documentos")
        assert pieza["estado"] == "cargado" and pieza["clave_configurada"]
        # Si cambia la clave, lo dice: hay que volver a subirlas.
        entorno.setattr(settings, "VIP_CEDULA_SAL", CLAVE + "-otra")
        pieza = next(p for p in (await emi.get("/clientes-vip/etapa6/estado")).json()["piezas"] if p["clave"] == "documentos")
        assert pieza["estado"] == "falta" and "volver a subirlas" in pieza["aviso"]
    correr(prueba)


@_con_base
def test_buscar_un_cliente_por_su_documento(entorno):
    """Pedido de Fidelidad (22/12/2026, punto 4): el documento lleva al número de cliente (y la pantalla abre su ficha).
    La cédula viaja en el cuerpo, se busca por HMAC y no vuelve en ninguna respuesta, error ni registro."""
    from app.core.config import settings
    from app.models.audit_log import AuditLog
    from sqlalchemy import select

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Documento", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        entorno.setattr(settings, "VIP_CEDULA_SAL", CLAVE)
        # Diez cédulas y un documento de más de 8 cifras (va como extranjero: 28/12/2026).
        await _otra_carga(emi, "documentos", [[i, _cedula(k)] for k, i in enumerate(IDS[:10])] + [[IDS[10], "412345678"]])
        r = await emi.post("/clientes-vip/clientes/por-documento", json={"documento": "412.345.678"})
        assert r.status_code == 200 and r.json() == {"id_cliente": IDS[10], "otros": []}, r.text
        # Con el número tal cual, con puntos y guion, y sin el dígito verificador: el mismo cliente.
        c3 = _cedula(3)
        for forma in (c3, f"{c3[0]}.{c3[1:4]}.{c3[4:7]}-{c3[7]}", c3[:7]):
            r = await emi.post("/clientes-vip/clientes/por-documento", json={"documento": forma})
            assert r.status_code == 200, r.text
            assert r.json() == {"id_cliente": IDS[3], "otros": []}
            assert c3 not in r.text
        # Uno que ningún VIP tiene: 404, sin repetir el número.
        otra = _cedula(500)
        r = await emi.post("/clientes-vip/clientes/por-documento", json={"documento": otra})
        assert r.status_code == 404 and "Ningún cliente VIP" in r.text and otra not in r.text
        # Lo que no se puede leer: 422, sin repetir lo que vino (ni el 422 de FastAPI con el valor).
        for malo in ("123456789012345678901234", "abc", "", True, ["secreto-123"], {"x": "secreto-123"}):
            r = await emi.post("/clientes-vip/clientes/por-documento", json={"documento": malo})
            assert r.status_code == 422 and "secreto" not in r.text and "123456789012345678901234" not in r.text, r.text
        # Con el tipo de contenido propio (Cliente.post ya manda sus cabeceras: se llama a http directo).
        from test_tablero_agencia_api import API
        ruta = API + "/clientes-vip/clientes/por-documento"
        r = await emi.http.post(ruta, content=b"{no es json", headers={**emi.headers, "content-type": "application/json"})
        assert r.status_code == 422
        # Solo JSON: un text/plain (lo que puede mandar un sitio ajeno sin permiso del navegador) no se atiende.
        r = await emi.http.post(ruta, content=json.dumps({"documento": c3}).encode(),
                                headers={**emi.headers, "content-type": "text/plain"})
        assert r.status_code == 415 and c3 not in r.text
        # Sin la clave en el servidor: 409, con qué falta.
        entorno.setattr(settings, "VIP_CEDULA_SAL", "")
        r = await emi.post("/clientes-vip/clientes/por-documento", json={"documento": c3})
        assert r.status_code == 409 and "VIP_CEDULA_SAL" in r.text
        entorno.setattr(settings, "VIP_CEDULA_SAL", CLAVE)
        # Sin el permiso de Clientes VIP: 403.
        sin = Cliente(d.http, await _persona(d, "Sin VIP Documento", permisos=()))
        r = await sin.post("/clientes-vip/clientes/por-documento", json={"documento": c3})
        assert r.status_code == 403
        # Queda anotado quién buscó y qué encontró; nunca el documento.
        async with d.Sesion() as s:
            filas = (await s.execute(select(AuditLog).where(AuditLog.action == "clientes_vip.cliente.por_documento"))).scalars().all()
        # Las 4 que encontraron y la que no (lo que se corta antes, sin anotar: 422, 415, 409 y 403).
        assert len(filas) == 5
        assert any(a.resource_id == str(IDS[3]) and a.details == {"encontrados": 1} for a in filas)
        texto = " ".join(f"{a.resource_id} {a.details}" for a in filas)
        assert c3 not in texto and otra not in texto
    correr(prueba)


@_con_base
def test_loyalty_marca_propia_y_salesforce_en_la_api(entorno):
    import numpy as np

    from app.jobs import vip_etapa6 as job
    from app.services import clientes_vip_tienda as ti
    from app.services.vip_etapa6 import loyalty as lo
    from app.services.vip_etapa6 import servicio as e6

    lanzados = []

    async def no_lanzar(que, motivo):
        lanzados.append(que)
    entorno.setattr(e6, "despues_de_una_carga", no_lanzar)

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Loyalty", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        assert "Fidelidad" in (await emi.get("/clientes-vip/loyalty/resumen")).json()["aca_va"]
        # Loyalty: solo los VIP se guardan; los demás se cuentan.
        filas = [[i, m, 100, 500 if k % 4 == 0 and m == "2026-10" else 0, 1 if k % 4 == 0 and m == "2026-10" else 0]
                 for k, i in enumerate(IDS) for m in MESES] + [[1, "2026-11", 10, 0, 0]]
        # Sin decir qué meses trae, no (cada carga reemplaza solo sus meses: la historia se queda).
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "loyalty", "filas": len(filas)})
        assert r.status_code == 400 and "meses" in r.text
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "loyalty", "filas": len(filas),
                                                               "opciones": {"meses": MESES}})
        carga = r.json()["id"]
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"filas": [[IDS[0], "2026-13", 1, 1]]})
        assert r.status_code == 400 and "AAAA-MM" in r.text
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"filas": [[IDS[0], "2026-05", 1, 1]]})
        assert r.status_code == 400 and "al empezar la carga" in r.text
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"filas": filas})
        assert r.status_code == 200 and r.json()["contadores"]["no_son_vip"] == 1, r.text
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/terminar", json={})
        assert r.status_code == 200 and r.json()["filas_vip"] == len(filas) - 1 and lanzados[-1:] == ["loyalty"]
        assert r.json()["meses"] == MESES and r.json()["cobertura"]["meses_en_total"] == 3
        assert (await emi.get("/clientes-vip/loyalty/resumen")).json()["calculando"]
        # Lo que deja el trabajo (acá, a mano).
        dl = lo.Datos(filas[:-1], [f[0] for f in filas[:-1]], [lo.mes_abs(f[1]) for f in filas[:-1]], [1000] * (len(filas) - 1))
        resumen = lo.calcular(dl)
        _meses, cli = lo.blobs(dl, lo.mes_abs(resumen["T"]))
        async with d.Sesion() as s:
            h = await e6.huella_actual(s, "loyalty")
            await s.execute(text("INSERT INTO vip_calculo (clave, datos, huella, estado) VALUES ('loyalty', :d, :h, 'lista')"),
                            {"d": ti.gz(resumen), "h": h})
            await s.execute(text("INSERT INTO vip_por_cliente (clave, datos, huella, clientes) VALUES "
                                 "('loyalty:clientes', :d, :h, :n)"),
                            {"d": job._blob_loyalty("loyalty:clientes", cli["ids"], cli["cols"], h,
                                                    {"desde": cli["desde"], "hasta": cli["hasta"]}),
                             "h": h, "n": len(cli["ids"])})
            await s.commit()
        r = await emi.get("/clientes-vip/loyalty/resumen", params={"mes": "2026-10"})
        cuerpo = r.json()
        assert cuerpo["mes_pedido"]["canjes"] == len(IDS) // 4 and cuerpo["estado"]["estado"] == "lista"
        assert not any(str(i) in r.text for i in IDS)
        # Con el filtro general: lo del grupo (perfil inventado del último mes).
        await _guardar_perfil(d, MESES[-1], IDS)
        r = await emi.get("/clientes-vip/loyalty/resumen", params={"canal": "salon"})
        g = r.json()["grupo"]
        assert g["clientes"] == len(IDS) // 2 and g["canjes"] == len(IDS) // 4 and g["pct_que_canjeo"] == 50.0, r.text
        # Al lado, lo MISMO de todos los VIP (los mismos meses, sobre todos): antes el grupo solo se podía comparar con
        # el % de un mes del total, sobre los que compraron ese mes.
        todos = r.json()["todos_los_vip"]
        assert todos["clientes"] == len(IDS) and todos["pct_que_canjeo"] == 25.0
        assert (todos["desde"], todos["hasta"]) == (g["desde"], g["hasta"]) and "todos los VIP" in g["regla"]
        # El grupo sale del perfil del mes pedido (antes, siempre del último).
        await _guardar_perfil(d, MESES[0], IDS[:20])
        r = await emi.get("/clientes-vip/loyalty/resumen", params={"canal": "salon", "mes": MESES[0]})
        assert r.json()["grupo"]["clientes"] == 10 and r.json()["grupo"]["mes_del_grupo"] == MESES[0], r.text
        assert r.json()["todos_los_vip"]["clientes"] == 20
        # La ficha: Loyalty de 12 meses.
        f = (await emi.get(f"/clientes-vip/clientes/{IDS[0]}")).json()
        assert f["loyalty"]["canjes"] == 1 and f["loyalty"]["ultimo_canje"] == "2026-10" and f["salesforce"] is None
        # Marca propia: un archivo mal armado y uno bueno.
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "marca_propia", "filas": 3})
        carga = r.json()["id"]
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"filas": [["000123", "quizás"]]})
        assert r.status_code == 400 and "sí o no" in r.text
        res = await _otra_carga(emi, "marca_propia", [["000123", "sí", "TIENDA"], ["555", False, None], ["556", "no"]])
        assert res["articulos"] == 3 and res["de_marca_propia"] == 1
        e = (await emi.get("/clientes-vip/marca-propia/estado")).json()
        assert e["articulos"] == 3 and "catálogo" in e["regla"]
        # Salesforce sin configurar: el «Acá va» y 409 al sincronizar.
        e = (await emi.get("/clientes-vip/salesforce/estado")).json()
        assert e["configurada"] is False and "Acá va" in e["aca_va"]
        assert (await emi.post("/clientes-vip/salesforce/sincronizar")).status_code == 409
        # El «qué falta» y el resumen de la etapa 6 (lo que baja Valentina): solo agregados.
        piezas = {p["clave"]: p for p in (await emi.get("/clientes-vip/etapa6/estado")).json()["piezas"]}
        assert piezas["loyalty"]["estado"] == "cargado" and piezas["marca_propia"]["estado"] == "cargado"
        assert piezas["salesforce"]["estado"] == "falta" and "Ivan" in piezas["salesforce"]["aca_va"]
        r = await emi.get("/clientes-vip/etapa6/resumen")
        assert r.status_code == 200 and {"estado", "peso", "seleccion", "loyalty", "salesforce"} <= set(r.json())
        assert not any(str(i) in r.text for i in IDS)
    correr(prueba)


@_con_base
def test_permisos_de_la_etapa_6(entorno):
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Permisos6", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        caro = Cliente(d.http, await _persona(d, "Caro Ve6", permisos=(vip.PERMISO_VER,)))
        nadie = Cliente(d.http, await _persona(d, "Sin VIP6"))
        externo = Cliente(d.http, d.a1)
        await _cargar_vip(emi)
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "persona", "filas": 1})
        carga = r.json()["id"]
        for c in (nadie, externo):
            for ruta in ("/clientes-vip/etapa6/estado", "/clientes-vip/otras-cargas",
                         "/clientes-vip/gestion/grupo/composicion?clave=segmento&canal=salon",
                         "/clientes-vip/tienda/peso", "/clientes-vip/tienda/seleccion",
                         "/clientes-vip/tienda/seleccion/lista?quien=salen", "/clientes-vip/loyalty/resumen",
                         "/clientes-vip/marca-propia/estado", "/clientes-vip/salesforce/estado",
                         "/clientes-vip/etapa6/resumen"):
                assert (await c.get(ruta)).status_code == 403, ruta
        for c in (nadie, externo, caro):
            assert (await c.put("/clientes-vip/tienda/regla", json={})).status_code == 403
            assert (await c.post("/clientes-vip/salesforce/sincronizar")).status_code == 403
            assert (await c.post("/clientes-vip/otras-cargas", json={"tipo": "persona", "filas": 1})).status_code == 403
            assert (await c.post(f"/clientes-vip/otras-cargas/{carga}/filas",
                                 json={"filas": [[IDS[0], "F", 1980]]})).status_code == 403
            assert (await c.post(f"/clientes-vip/otras-cargas/{carga}/terminar", json={})).status_code == 403
        # Quien ve: el estado y la lista de cargas, sí.
        assert (await caro.get("/clientes-vip/etapa6/estado")).status_code == 200
        assert (await caro.get("/clientes-vip/otras-cargas")).status_code == 200
        # Una carga terminada no se puede seguir.
        assert (await emi.post(f"/clientes-vip/otras-cargas/{carga}/terminar", json={})).status_code == 200
        r = await emi.post(f"/clientes-vip/otras-cargas/{carga}/filas", json={"filas": [[IDS[0], "F", 1980]]})
        assert r.status_code == 409
        assert (await emi.post("/clientes-vip/otras-cargas/999999/terminar", json={})).status_code == 404
    correr(prueba)


@_con_base
def test_mientras_corre_la_0131_se_esta_preparando(entorno):
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Preparando6", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        async with d.Sesion() as s:
            # Mientras corre la 0131 no está ninguna de sus tablas (se crean todas en la misma transacción).
            for tabla in ("vip_cargas_extra", "vip_cliente_persona", "vip_por_cliente", "vip_calculo",
                          "vip_cliente_salesforce"):
                await s.execute(text(f"ALTER TABLE {tabla} RENAME TO {tabla}_todavia_no"))
            await s.commit()
        for ruta in ("/clientes-vip/etapa6/estado", "/clientes-vip/otras-cargas"):
            r = await emi.get(ruta)
            assert r.status_code == 503 and "preparando" in r.text, ruta
        r = await emi.post("/clientes-vip/otras-cargas", json={"tipo": "persona", "filas": 1})
        assert r.status_code == 503
        # Lo de antes sigue andando: la ficha sale sin «persona».
        r = await emi.get(f"/clientes-vip/clientes/{IDS[0]}")
        assert r.status_code == 200 and r.json()["persona"] is None and r.json()["loyalty"] is None
        assert r.json()["salesforce"] is None
        assert otras._HAY_TABLA == {"vista": False}
    correr(prueba)


@_con_base
def test_seguridad_por_fila_y_la_0131():
    import importlib.util
    import pathlib

    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0131_vip_etapa6.py"
    spec = importlib.util.spec_from_file_location("m0131", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.revision == "0131" and m.down_revision == "0130"
    assert set(m.TIPOS) == set(otras.PIEZAS) - {"regla"}
    texto = ruta.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in texto and "REVOKE ALL ON public.{tabla} FROM anon, authenticated" in texto

    async def prueba(d):
        async with d.Sesion() as s:
            assert len(m.TABLAS) == 9
            for tabla in m.TABLAS:
                assert (await s.execute(text("SELECT relrowsecurity FROM pg_class WHERE relname = :t"),
                                        {"t": tabla})).scalar(), tabla
            # Ninguna columna con la cédula: la tabla de documentos solo tiene el hash.
            columnas = {c for (c,) in (await s.execute(text(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'vip_cliente_documento'"))).all()}
            assert columnas == {"id_cliente", "doc_hash", "fuente", "carga_id"}
            for malo in ("INSERT INTO vip_cargas_extra (tipo) VALUES ('inventado')",
                         "INSERT INTO vip_cliente_persona (id_cliente, sexo) VALUES (1, 7)",
                         "INSERT INTO vip_cliente_persona (id_cliente, fuente_sexo) VALUES (1, 'z')",
                         "INSERT INTO vip_calculo (clave, estado) VALUES ('x', 'otro')",
                         "INSERT INTO vip_cliente_documento (id_cliente, doc_hash) VALUES (1, '12345672')"):
                with pytest.raises(Exception):
                    async with s.begin_nested():
                        await s.execute(text(malo))
    correr(prueba)
