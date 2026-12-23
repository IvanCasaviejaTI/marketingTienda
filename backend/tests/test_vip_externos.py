"""Clientes VIP, etapa 5: las cargas de lo que no viene en el archivo del mes (/clientes-vip/externos): el costo por
artículo y mes y la billetera (el gasto total con lo de afuera) por cliente y por segmento. Con la API y una base de
verdad (TEST_DATABASE_URL), adentro de una transacción que se deshace. Todos los datos son INVENTADOS.

Un archivo bien armado y uno mal armado de cada tipo, terminar y que se rearme (costos), quedan las 2 últimas cargas de
costos de un mes y anular la última vuelve a la anterior, la billetera en las oportunidades y en la ficha (con su fuente
y el aviso de más de 100%), el freno de espacio, los permisos y el registro (sin números de cliente).
"""
from __future__ import annotations

import gzip
import json
import os

import pytest

import vip_detalle_inventado as vi
from app.services import clientes_vip as vip
from app.services import clientes_vip_etapa5 as e5

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from sqlalchemy import select, text
    from test_tablero_agencia_api import Cliente, _persona, correr
    from test_vip_etapa5_rutas import corrida, sembrar, sin_ids


@pytest.fixture
def entorno(monkeypatch):
    from app.api.routes import clientes_vip as rutas
    from app.api.routes import clientes_vip_etapa5 as rutas5

    monkeypatch.setattr(rutas, "compactar_en_segundo_plano", lambda tablas, xid=None: None)
    monkeypatch.setattr(e5, "_HAY", {"vista": False})
    relanzado: list[str] = []

    async def despues(motivo):
        relanzado.append(motivo)
    monkeypatch.setattr(rutas5.resumenes_vip, "despues_de_una_carga", despues)
    monkeypatch.relanzado = relanzado
    return monkeypatch


async def _subir(c, cuerpo: dict, filas: list[list], tanda: int = 5000) -> dict:
    r = await c.post("/clientes-vip/externos", json={**cuerpo, "filas": max(1, len(filas))})
    assert r.status_code == 200, r.text
    carga = r.json()["id"]
    for i in range(0, len(filas), tanda):
        r = await c.post(f"/clientes-vip/externos/{carga}/filas", json={"filas": filas[i:i + tanda]})
        assert r.status_code == 200, r.text
    r = await c.post(f"/clientes-vip/externos/{carga}/terminar")
    assert r.status_code == 200, r.text
    return {"id": carga, **r.json()}


def _costos_del_ultimo_mes() -> list[list]:
    from test_vip_etapa5_calculo import lineas_con_un_puente

    costos = vi.costos_de(lineas_con_un_puente())
    return [[sku, mes, c] for mes in ("2026-10", "2026-09") for sku, c in sorted(costos[mes].items())]


@_con_base
def test_una_carga_de_costos_entera_y_que_se_rearme(entorno):
    from app.models.audit_log import AuditLog
    from app.services.vip_resumenes import servicio

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Costos", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        filas = _costos_del_ultimo_mes()
        r = await _subir(emi, {"tipo": "costos", "alcance": "articulo", "archivo": "costos inventados.xlsx",
                               "fuente": "Sistema de costos (inventado)", "meses": ["2026-09", "2026-10"]}, filas, tanda=5)
        assert r["estado"] == "lista" and r["filas"] == len(filas) and r["rearma"] and r["meses"] == ["2026-09", "2026-10"]
        assert entorno.relanzado == [f"costos {r['id']}"]
        async with d.Sesion() as s:
            blobs = (await s.execute(text("SELECT datos FROM vip_costo_mes WHERE mes = '2026-10-01' ORDER BY parte"))).scalars().all()
            costos = await servicio.costos_por_mes(s)
            a = (await s.execute(select(AuditLog).where(AuditLog.action == "clientes_vip.externo.terminar"))).scalars().all()[-1]
        # Cada tanda quedó en su gzip por mes (el trabajo las lee todas, en orden).
        lineas = [ln for b in blobs for ln in gzip.decompress(bytes(b)).decode().splitlines()]
        assert len(lineas) == sum(1 for f in filas if f[1] == "2026-10") and lineas[0].count(";") == 1 and len(blobs) > 1
        assert costos == {vi.mes_abs("2026-09"): r["id"], vi.mes_abs("2026-10"): r["id"]}
        assert r["articulos"] == {"2026-09": sum(1 for f in filas if f[1] == "2026-09"), "2026-10": len(lineas)}
        assert a.details["filas"] == len(filas) and len(a.details["huella"]) == 16 and a.details["tipo"] == "costos"
        # La lista, sin datos.
        lista = (await emi.get("/clientes-vip/externos")).json()
        assert lista["cargas"][0]["manda_en"] == ["2026-09", "2026-10"] and lista["costos_por_mes"]["2026-10"] == r["id"]
        assert lista["cargas"][0]["no_se_usa_en"] == []
        # La prueba de Fidelidad: un mes cuyo archivo trae el margen usa el del archivo; ahí la carga no «manda».
        async with d.Sesion() as s:
            await s.execute(text("INSERT INTO vip_mes_dimension (mes, dimension, valor, venta, margen, unidades, tickets, clientes) "
                                 "VALUES ('2026-09-01', 'categoria', 'QUESOS', 1000, 250, 1, 1, 1)"))
            await s.commit()
        lista = (await emi.get("/clientes-vip/externos")).json()
        assert lista["cargas"][0]["manda_en"] == ["2026-10"] and lista["cargas"][0]["no_se_usa_en"] == ["2026-09"]
    correr(prueba)


@_con_base
def test_costos_mal_armados(entorno):
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Costos Malos", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        base = {"tipo": "costos", "alcance": "articulo", "archivo": "x.csv", "fuente": "Sistema (inventado)",
                "meses": ["2026-10"], "filas": 10}
        assert (await emi.post("/clientes-vip/externos", json={**base, "alcance": "cliente"})).status_code == 400
        assert (await emi.post("/clientes-vip/externos", json={**base, "fuente": "   "})).status_code in (400, 422)
        assert (await emi.post("/clientes-vip/externos", json={**base, "meses": ["2030-01"]})).status_code == 400
        carga = (await emi.post("/clientes-vip/externos", json=base)).json()["id"]
        for filas, motivo in (([["A1", "2026-09", 10]], "no es de esta carga"), ([["A1", "2026-10", -3]], "negativo"),
                              ([["A1", "2026-10"]], "3 datos"), ([["A1", "2026-10", 5], ["", "2026-10", 5]], "La fila 2")):
            r = await emi.post(f"/clientes-vip/externos/{carga}/filas", json={"filas": filas})
            assert r.status_code == 400 and motivo in r.json()["detail"], (filas, r.text)
        r = await emi.post(f"/clientes-vip/externos/{carga}/terminar")
        assert r.status_code == 400 and "ninguna fila" in r.json()["detail"]
        assert (await emi.post(f"/clientes-vip/externos/{carga}/filas", json={"filas": [["A1", "2026-10", 5]]})).status_code == 200
        assert (await emi.post(f"/clientes-vip/externos/{carga}/terminar")).status_code == 200
        r = await emi.post(f"/clientes-vip/externos/{carga}/filas", json={"filas": [["A1", "2026-10", 5]]})
        assert r.status_code == 409
        assert (await emi.post("/clientes-vip/externos/99999/terminar")).status_code == 404
    correr(prueba)


@_con_base
def test_quedan_dos_cargas_de_costos_por_mes_y_anular_vuelve_a_la_anterior(entorno):
    from app.services.vip_resumenes import servicio

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Anular", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        cuerpo = {"tipo": "costos", "alcance": "articulo", "archivo": "c.csv", "fuente": "Sistema (inventado)",
                  "meses": ["2026-10"]}
        ids = [(await _subir(emi, cuerpo, [["A1", "2026-10", 10 + k]]))["id"] for k in range(3)]
        async with d.Sesion() as s:
            quedan = sorted((await s.execute(text("SELECT carga_id FROM vip_costo_mes WHERE mes = '2026-10-01'"))).scalars().all())
        assert quedan == ids[1:]
        r = await emi.post(f"/clientes-vip/externos/{ids[2]}/anular", json={"motivo": "Se cargó el costo con IVA"})
        assert r.status_code == 200 and "anterior" in r.json()["aviso"]
        assert entorno.relanzado[-1] == f"costos anulados {ids[2]}"
        async with d.Sesion() as s:
            assert await servicio.costos_por_mes(s) == {vi.mes_abs("2026-10"): ids[1]}
        assert (await emi.post(f"/clientes-vip/externos/{ids[2]}/anular", json={"motivo": "otra vez"})).status_code == 409
        lista = (await emi.get("/clientes-vip/externos")).json()["cargas"]
        anulada = next(c for c in lista if c["id"] == ids[2])
        assert anulada["estado"] == "anulada" and anulada["motivo"] == "Se cargó el costo con IVA"
    correr(prueba)


@_con_base
def test_la_billetera_por_cliente_en_las_oportunidades_y_en_la_ficha(entorno):
    from app.models.audit_log import AuditLog
    from app.services.vip_resumenes import oportunidad as op

    async def prueba(d):
        await sembrar(d)
        emi = Cliente(d.http, await _persona(d, "Emi Billetera", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        r, *_x = corrida()
        o = op.leer(r["oportunidades"][0][1])
        gasto = {o.ids[i]: o.gasto[i] for i in range(len(o))}
        filas = vi.billetera_cliente(list(gasto)[:300], gasto)
        filas[0][1] = gasto[filas[0][0]] // 2       # uno con más de 100% (la fuente vino con algo de menos)
        c = await _subir(emi, {"tipo": "billetera", "alcance": "cliente", "archivo": "encuesta.csv",
                               "fuente": "Encuesta 2026 (inventada)", "meses": ["2026-10"]}, filas)
        assert c["periodos"] == ["2026-10"] and c["clientes"] == 300 and not c["rearma"]
        assert entorno.relanzado == []
        b = (await emi.get("/clientes-vip/oportunidades")).json()["billetera"]
        pc = b["por_cliente"]
        assert b["disponible"] and pc["fuente"] == "Encuesta 2026 (inventada)" and pc["periodo"] == "2026-10"
        assert pc["clientes_con_dato"] == 300 and pc["mas_de_100"] >= 1 and "más de 100%" in pc["aviso"]
        assert 0 < pc["sow"]["p25"] <= pc["sow"]["mediana"] <= pc["sow"]["p75"]
        assert pc["gasto_afuera"] > 0 and {"quintil", "canal", "tipo", "estado"} == set(pc["por_segmento"])
        assert b["regla"] == e5.REGLA_SOW
        cliente = filas[5][0]
        f = (await emi.get(f"/clientes-vip/clientes/{cliente}/etapa5")).json()["billetera"]
        assert f["fuente"] == "Encuesta 2026 (inventada)" and f["gasto_total_mensual"] == filas[5][1]
        assert f["sow"] == round(100 * gasto[cliente] / filas[5][1], 1)
        # La ficha avisa como Oportunidades cuando da más de 100% (antes, «191,5% · $ 0 afuera» sin aviso).
        assert (f["aviso"] is not None) == (f["sow"] > 100)
        mas = next(c for c, g in filas if g < gasto[c])
        f2 = (await emi.get(f"/clientes-vip/clientes/{mas}/etapa5")).json()["billetera"]
        assert f2["sow"] > 100 and "más de 100%" in f2["aviso"] and f2["gasto_afuera"] == 0
        async with d.Sesion() as s:
            a = (await s.execute(select(AuditLog).where(AuditLog.action == "clientes_vip.externo.terminar"))).scalars().all()[-1]
        sin_ids(json.dumps(a.details))
        # Con filtro, la del grupo.
        g = (await emi.get("/clientes-vip/oportunidades", params={"quintil": 5})).json()["billetera"]["por_cliente"]
        assert g["de"] < 400 and g["clientes_con_dato"] <= g["de"]
        # Anular: el período queda sin dato.
        await emi.post(f"/clientes-vip/externos/{c['id']}/anular", json={"motivo": "Era otra encuesta"})
        b = (await emi.get("/clientes-vip/oportunidades")).json()["billetera"]
        assert not b["disponible"] and b["aca_va"].startswith("Acá va")
    correr(prueba)


@_con_base
def test_las_tandas_se_escriben_al_subir_y_terminar_es_solo_sql(entorno):
    # Revisión: terminar traía la carga entera a la API (hasta 3 millones de filas, ~1 GB y más de un minuto con la API
    # sin contestar). Ahora cada tanda se escribe al subir, con su carga, y nadie la lee hasta que la carga está lista.
    from app.services import clientes_vip_externos as ext

    async def prueba(d):
        await sembrar(d)
        emi = Cliente(d.http, await _persona(d, "Emi Tandas", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        r, *_x = corrida()
        from app.services.vip_resumenes import oportunidad as op
        o = op.leer(r["oportunidades"][0][1])
        gasto = {o.ids[i]: o.gasto[i] for i in range(len(o))}
        filas = vi.billetera_cliente(list(gasto)[:120], gasto)
        cuerpo = {"tipo": "billetera", "alcance": "cliente", "archivo": "encuesta.csv", "fuente": "Encuesta (inventada)",
                  "meses": ["2026-10"], "filas": len(filas)}
        carga = (await emi.post("/clientes-vip/externos", json=cuerpo)).json()["id"]
        for i in range(0, len(filas), 50):
            assert (await emi.post(f"/clientes-vip/externos/{carga}/filas", json={"filas": filas[i:i + 50]})).status_code == 200
        async with d.Sesion() as s:
            n = (await s.execute(text("SELECT count(*) FROM vip_billetera_cliente WHERE carga_id = :c"), {"c": carga})).scalar()
        assert n == 120
        # Mientras está cargando, nadie la lee.
        assert not (await emi.get("/clientes-vip/oportunidades")).json()["billetera"]["disponible"]

        async def no(*_a, **_k):
            raise AssertionError("terminar no relee las tandas")
        entorno.setattr(ext, "leer_filas", no)
        t = await emi.post(f"/clientes-vip/externos/{carga}/terminar")
        assert t.status_code == 200, t.text
        assert t.json()["clientes"] == 120 and t.json()["periodos"] == ["2026-10"] and len(t.json()["huella"]) == 16
        # Todos son clientes VIP (están en algún mes cargado): coinciden los 120.
        assert t.json()["coinciden"] == 120
        b = (await emi.get("/clientes-vip/oportunidades")).json()["billetera"]
        assert b["disponible"] and b["por_cliente"]["clientes_con_dato"] == 120
        # Otra carga del mismo período la reemplaza al terminar (antes, las dos se leen por separado).
        otra = (await emi.post("/clientes-vip/externos", json=cuerpo)).json()["id"]
        entorno.undo()
        entorno.setattr(e5, "_HAY", {"vista": True})
        assert (await emi.post(f"/clientes-vip/externos/{otra}/filas", json={"filas": filas[:30]})).status_code == 200
        assert (await emi.get("/clientes-vip/oportunidades")).json()["billetera"]["por_cliente"]["clientes_con_dato"] == 120
        assert (await emi.post(f"/clientes-vip/externos/{otra}/terminar")).status_code == 200
        b = (await emi.get("/clientes-vip/oportunidades")).json()["billetera"]
        assert b["por_cliente"]["clientes_con_dato"] == 30
        async with d.Sesion() as s:
            quedan = (await s.execute(text("SELECT DISTINCT carga_id FROM vip_billetera_cliente"))).scalars().all()
        assert quedan == [otra]
        # La prueba de Fidelidad: la reemplazada seguía «lista» con sus filas. Ahora dice que la reemplazaron.
        lista = {c["id"]: c for c in (await emi.get("/clientes-vip/externos")).json()["cargas"]}
        assert lista[carga]["estado"] == "reemplazada" and lista[otra]["estado"] == "lista"
        # Un archivo con otra numeración: terminar dice que ninguno coincide (antes, «Listo» y «0 con dato»).
        ajena = (await emi.post("/clientes-vip/externos", json={**cuerpo, "filas": 3})).json()["id"]
        filas_ajenas = [[9_000_000_000 + n, 50_000] for n in range(3)]
        assert (await emi.post(f"/clientes-vip/externos/{ajena}/filas", json={"filas": filas_ajenas})).status_code == 200
        t = (await emi.post(f"/clientes-vip/externos/{ajena}/terminar")).json()
        assert t["clientes"] == 3 and t["coinciden"] == 0
    correr(prueba)


@_con_base
def test_lo_que_no_entra_en_la_base_se_frena_en_la_tanda(entorno):
    # Revisión: «clientes» de 3.000 millones o un número de cliente de más de 2^63−1 pasaban la tanda y terminar daba
    # 500 (con la carga trabada en «cargando»). Ahora la tanda da 400 con el motivo.
    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Topes", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        seg = (await emi.post("/clientes-vip/externos", json={"tipo": "billetera", "alcance": "segmento", "archivo": "x",
                                                               "fuente": "Estudio", "meses": ["2026-09"], "filas": 1})).json()
        r = await emi.post(f"/clientes-vip/externos/{seg['id']}/filas", json={"filas": [["todos", "Todos", 100, 3_000_000_000]]})
        assert r.status_code == 400 and "demasiados" in r.json()["detail"]
        cli = (await emi.post("/clientes-vip/externos", json={"tipo": "billetera", "alcance": "cliente", "archivo": "x",
                                                               "fuente": "Encuesta", "meses": ["2026-09"], "filas": 1})).json()
        r = await emi.post(f"/clientes-vip/externos/{cli['id']}/filas", json={"filas": [[2**63, 100]]})
        assert r.status_code == 400 and "no es válido" in r.json()["detail"]
    correr(prueba)


@_con_base
def test_la_billetera_por_segmento_de_un_grupo_sin_montos_chicos(entorno):
    # Revisión: con un grupo del filtro, un segmento de 1 cliente daba su mediana de SOW y su gasto mensual.
    async def prueba(d):
        await sembrar(d)
        emi = Cliente(d.http, await _persona(d, "Emi Chicos", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        r, *_x = corrida()
        from app.services.vip_resumenes import oportunidad as op
        o = op.leer(r["oportunidades"][0][1])
        gasto = {o.ids[i]: o.gasto[i] for i in range(len(o))}
        await _subir(emi, {"tipo": "billetera", "alcance": "cliente", "archivo": "encuesta.csv",
                           "fuente": "Encuesta 2026 (inventada)", "meses": ["2026-10"]},
                     vi.billetera_cliente(list(gasto), gasto))
        await _subir(emi, {"tipo": "billetera", "alcance": "segmento", "archivo": "estudio.xlsx",
                           "fuente": "Estudio (inventado)", "meses": ["2026-10"]},
                     [["estado", e, 90_000, 5] for e in ("Creciendo", "Estable", "Nuevo", "Bajando", "En riesgo", "Perdido")])
        vistos = 0
        for filtro in ({"quintil": 5}, {"quintil": 5, "canal": "ecommerce"}, {"quintil": 1}):
            g = (await emi.get("/clientes-vip/oportunidades", params=filtro)).json()
            if g.get("grupo_chico"):
                continue
            b = g["billetera"]
            for d_, valores in b["por_cliente"]["por_segmento"].items():
                for v in valores:
                    if v["clientes"] < 10:
                        vistos += 1
                        assert v["mediana"] is None and v["p25"] is None and v.get("pocos_clientes"), (filtro, d_, v)
            for f in b["por_segmento"]["filas"]:
                if 0 < f["clientes_vip"] < 10:
                    vistos += 1
                    assert f["gasto_vip_mensual"] is None and f["sow"] is None and f["gasto_afuera"] is None, f
        assert vistos, "los datos inventados tienen que tener segmentos chicos para que la prueba diga algo"
    correr(prueba)


@_con_base
def test_la_billetera_por_segmento(entorno):
    async def prueba(d):
        await sembrar(d)
        emi = Cliente(d.http, await _persona(d, "Emi Segmento", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        c = await _subir(emi, {"tipo": "billetera", "alcance": "segmento", "archivo": "estudio.xlsx",
                               "fuente": "Estudio de mercado (inventado)", "meses": ["2026-09"]}, vi.BILLETERA_SEGMENTO)
        assert c["segmentos"] == 3
        b = (await emi.get("/clientes-vip/oportunidades")).json()["billetera"]["por_segmento"]
        assert b["fuente"] == "Estudio de mercado (inventado)" and b["periodo"] == "2026-09"
        todos = next(x for x in b["filas"] if x["dimension"] == "todos")
        assert todos["clientes_vip"] == 400 and todos["sow"] == round(100 * todos["gasto_vip_mensual"] / 150_000, 1)
        q5 = next(x for x in b["filas"] if x["dimension"] == "quintil")
        assert q5["clientes_vip"] > 0
        mala = await emi.post("/clientes-vip/externos", json={"tipo": "billetera", "alcance": "segmento", "archivo": "x",
                                                             "fuente": "Estudio", "meses": ["2026-09"], "filas": 1})
        carga = mala.json()["id"]
        r = await emi.post(f"/clientes-vip/externos/{carga}/filas", json={"filas": [["edad", "40 a 50", 100]]})
        assert r.status_code == 400 and "dimensión" in r.json()["detail"]
    correr(prueba)


@_con_base
def test_el_freno_de_espacio_y_los_permisos(entorno):
    from app.api.routes import clientes_vip_etapa5 as rutas5

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Espacio", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        caro = Cliente(d.http, await _persona(d, "Caro Externos", permisos=(vip.PERMISO_VER,)))
        cuerpo = {"tipo": "costos", "alcance": "articulo", "archivo": "c.csv", "fuente": "Sistema", "meses": ["2026-10"],
                  "filas": 1000}
        assert (await caro.post("/clientes-vip/externos", json=cuerpo)).status_code == 403

        async def lleno(_db, _bytes):
            return False
        entorno.setattr(rutas5, "hay_lugar", lleno)
        r = await emi.post("/clientes-vip/externos", json=cuerpo)
        assert r.status_code == 507 and "No se cargó nada" in r.json()["detail"]
        async with d.Sesion() as s:
            assert (await s.execute(text("SELECT count(*) FROM vip_cargas_externas"))).scalar() == 0
    correr(prueba)
