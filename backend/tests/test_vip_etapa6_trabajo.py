"""El trabajo aparte de la etapa 6 de Clientes VIP (app/jobs/vip_etapa6.py), con Postgres (TEST_DATABASE_URL) y procesos
de verdad: quiénes serían VIP hoy de punta a punta (pendiente → corriendo → lista, con las listas en vip_por_cliente y
nada de ids en lo agregado), la revisión de cada hora (lo desactualizado se relanza, lo al día no), el tope de memoria
(99: «falló», sin relanzarse hasta que cambien los datos) y la base casi llena (97). Datos INVENTADOS.

Estas pruebas commitean (el trabajo corre en otro proceso y no ve una transacción abierta): vacían las tablas antes y
después. Nunca contra producción.
"""
from __future__ import annotations

import asyncio
import gzip
import json
import os
from types import SimpleNamespace

import numpy as np
import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

TABLAS = ("vip_calculo", "vip_por_cliente", "vip_carga_partes", "vip_cargas_extra", "vip_clientes", "vip_cargas",
          "vip_cliente_mes")
N, NV, Q = 3_000, 300, 12


def _poblacion():
    """3.000 clientes con nivel y ruido, 12 trimestres; los VIP, los 300 que más compraron en el segundo año."""
    rng = np.random.default_rng(11)
    nivel = rng.lognormal(9.0, 1.0, N)
    V = nivel[:, None] * np.exp(0.5 * rng.standard_normal((N, Q)) - 0.125)
    ids = np.arange(8_000_000, 8_000_000 + N)
    vip = ids[np.argsort(-V[:, 4:8].sum(1), kind="stable")[:NV]]
    return ids, V, vip


async def _preparar(conn) -> dict:
    ids, V, vip = _poblacion()
    await conn.execute("TRUNCATE " + ", ".join(TABLAS) + " RESTART IDENTITY CASCADE")
    await conn.execute("INSERT INTO vip_cargas (id, archivo, meses, filas_archivo, filas, clientes, venta, estado) "
                       "VALUES (1, 'inventado', $1::json, 0, 0, 0, 0, 'lista')", json.dumps(["2025-12"]))
    await conn.executemany(
        "INSERT INTO vip_clientes (id_cliente, segmento, riesgo, venta_esperada, venta_12m, venta_3m, venta_3m_antes, "
        "margen_12m, tickets_12m, meses_con_compra, parte_ecommerce) VALUES ($1, 'Estable', 0, 0, 0, 0, 0, 0, 0, 0, 0)",
        [(int(i),) for i in vip])
    trimestres = [{"t": f"{2023 + q // 4}-T{q % 4 + 1}", "completo": True, "meses": []} for q in range(Q)]
    totales = [{"venta": float(V[:, q].sum()), "compradores": N} for q in range(Q)]
    meta = {"opciones": {"trimestres": trimestres, "tope": 50_000}, "cierre": {"totales": totales, "clientes_total": N}}
    carga = await conn.fetchval("INSERT INTO vip_cargas_extra (tipo, archivo, filas, estado, meta, terminada_at) "
                                "VALUES ('todos', 'inventado', $1, 'lista', $2::json, now()) RETURNING id", N,
                                json.dumps(meta))
    filas = [[int(i), [round(float(x), 2) for x in V[k]], [3] * Q] for k, i in enumerate(ids)]
    for p, k in enumerate(range(0, N, 1000)):
        datos = gzip.compress(json.dumps(filas[k:k + 1000]).encode())
        await conn.execute("INSERT INTO vip_carga_partes (carga_id, parte, filas, datos) VALUES ($1, $2, $3, $4)",
                           carga, p, len(filas[k:k + 1000]), datos)
    return {"vip": [int(x) for x in vip], "carga": carga}


@pytest.fixture
def base(monkeypatch):
    import asyncpg
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core import aparte
    from app.services.vip_etapa6 import servicio
    from app.services.vip_resumenes import servicio as resumenes

    url_pg = URL.replace("postgresql+asyncpg://", "postgresql://")

    async def preparar():
        conn = await asyncpg.connect(url_pg, statement_cache_size=0)
        try:
            return await _preparar(conn)
        finally:
            await conn.close()
    datos = asyncio.run(preparar())
    engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    Sesion = async_sessionmaker(engine, expire_on_commit=False)
    ajustes = SimpleNamespace(VIP_RESUMENES_AUTO=True, VIP_ETAPA6_TOPE_MB=400, BASE_TOPE_MB=0, DATABASE_URL=URL)
    monkeypatch.setattr(servicio, "_sesion", Sesion)
    monkeypatch.setattr(servicio, "_settings", lambda: ajustes)
    monkeypatch.setattr(servicio, "_env", lambda: {**resumenes.ENV, "DATABASE_URL": URL, "PYTHONIOENCODING": "utf-8"})
    monkeypatch.setattr(servicio, "_corriendo", set())
    aparte._ocupado.clear()

    async def consultar(sql, *args):
        conn = await asyncpg.connect(url_pg, statement_cache_size=0)
        try:
            return await conn.fetch(sql, *args)
        finally:
            await conn.close()

    yield SimpleNamespace(q=lambda sql, *a: asyncio.run(consultar(sql, *a)), servicio=servicio, ajustes=ajustes,
                          Sesion=Sesion, **datos)

    async def limpiar():
        conn = await asyncpg.connect(url_pg, statement_cache_size=0)
        try:
            await conn.execute("TRUNCATE " + ", ".join(TABLAS) + " RESTART IDENTITY CASCADE")
        finally:
            await conn.close()
        await engine.dispose()
    asyncio.run(limpiar())


def test_quienes_serian_vip_hoy_de_punta_a_punta_y_despues_al_dia(base):
    # Con las alertas ya guardadas (30/12/2026): sus meses no se mezclan con los de este cálculo.
    base.q("INSERT INTO vip_calculo (clave, datos, huella, estado) VALUES ('alertas', $1, 'x', 'lista')",
           gzip.compress(json.dumps({"meses": [{"mes": "2025-01"}]}).encode()))
    assert asyncio.run(base.servicio.lanzar("seleccion", "prueba")) == "lista"
    fila = base.q("SELECT datos, huella, estado, segundos, pico_mb FROM vip_calculo WHERE clave = 'seleccion'")[0]
    assert fila["estado"] == "lista" and fila["segundos"] is not None and fila["pico_mb"]
    resumen = json.loads(gzip.decompress(fila["datos"]))
    assert resumen["regla"]["origen"] == "deducida" and resumen["regla"]["ventana"] == "2024-T1 a 2024-T4"
    assert resumen["regla"]["coincidencia"] == 1.0 and resumen["caida"]["B"]["valor"] > 0
    assert "meses" not in resumen
    # Lo agregado no tiene ningún número de cliente; las listas sí, en vip_por_cliente.
    texto = json.dumps(resumen)
    assert not any(str(i) in texto for i in base.vip)
    listas = {r["clave"]: r for r in base.q("SELECT clave, clientes, huella FROM vip_por_cliente")}
    assert set(listas) == {"seleccion:entran", "seleccion:salen"}
    assert listas["seleccion:salen"]["clientes"] == resumen["hoy"]["saldrian"]["clientes"] > 0
    assert listas["seleccion:salen"]["huella"] == fila["huella"]
    # Al día: la revisión no relanza nada.

    async def pendientes():
        async with base.Sesion() as s:
            return await base.servicio.pendientes(s)
    assert asyncio.run(pendientes()) == []
    # Una regla nueva cambia la huella: queda pendiente y la revisión lo relanza.
    base.q("INSERT INTO vip_calculo (clave, datos, huella, estado) VALUES ('regla:seleccion', $1, 'otra', 'lista')",
           gzip.compress(json.dumps({"desde": "2024-01", "hasta": "2024-12", "criterio": "top", "n": 300}).encode()))
    assert asyncio.run(pendientes()) == ["seleccion"]
    assert asyncio.run(base.servicio.revisar("prueba")) == ["seleccion"]
    resumen = json.loads(gzip.decompress(base.q("SELECT datos FROM vip_calculo WHERE clave = 'seleccion'")[0]["datos"]))
    assert resumen["regla"]["origen"] == "cargada"

    async def estado():
        async with base.Sesion() as s:
            return await base.servicio.estado(s, "seleccion")
    assert asyncio.run(estado())["estado"] == "lista"


def test_si_pasa_su_tope_de_memoria_queda_fallo_y_no_se_relanza_solo(base):
    base.ajustes.VIP_ETAPA6_TOPE_MB = 5
    assert asyncio.run(base.servicio.lanzar("seleccion", "prueba")) == "fallo"
    fila = base.q("SELECT estado, error FROM vip_calculo WHERE clave = 'seleccion'")[0]
    assert fila["estado"] == "fallo" and "memoria" in fila["error"]

    async def pendientes():
        async with base.Sesion() as s:
            return await base.servicio.pendientes(s)
    assert asyncio.run(pendientes()) == []          # hasta que cambien los datos


def test_con_la_base_casi_llena_no_se_guarda_nada(base):
    base.ajustes.BASE_TOPE_MB = 1
    assert asyncio.run(base.servicio.lanzar("seleccion", "prueba")) == "fallo"
    assert "casi llena" in base.q("SELECT error FROM vip_calculo WHERE clave = 'seleccion'")[0]["error"]
    assert base.q("SELECT count(*) AS n FROM vip_por_cliente")[0]["n"] == 0


def test_loyalty_de_punta_a_punta(base):
    """Loyalty (inventado: los 300 VIP, 12 meses) con el trabajo de verdad: lo agregado sin ids y los blobs de cada mes
    y de 12 meses de cada cliente."""
    import asyncpg

    async def cargar():
        conn = await asyncpg.connect(URL.replace("postgresql+asyncpg://", "postgresql://"), statement_cache_size=0)
        try:
            meses = [f"2025-{m:02d}" for m in range(1, 13)]
            ventas = [(i, __import__("datetime").date(2025, int(m[5:]), 1), 1000 + k, 0, 1, 1, 1, 1)
                      for k, i in enumerate(base.vip) for m in meses]
            await conn.copy_records_to_table("vip_cliente_mes", records=ventas, columns=[
                "id_cliente", "mes", "venta", "margen", "unidades", "tickets", "dias", "carga_id"])
            filas = [[i, m, 100, 500 if k % 3 == 0 and m == "2025-03" else 0, 1 if k % 3 == 0 and m == "2025-03" else 0]
                     for k, i in enumerate(base.vip) for m in meses]
            carga = await conn.fetchval("INSERT INTO vip_cargas_extra (tipo, archivo, filas, estado, meta, terminada_at) "
                                        "VALUES ('loyalty', 'inventado', $1, 'lista', '{}'::json, now()) RETURNING id",
                                        len(filas))
            for p, k in enumerate(range(0, len(filas), 1000)):
                await conn.execute("INSERT INTO vip_carga_partes (carga_id, parte, filas, datos) VALUES ($1, $2, $3, $4)",
                                   carga, p, len(filas[k:k + 1000]), gzip.compress(json.dumps(filas[k:k + 1000]).encode()))
        finally:
            await conn.close()
    asyncio.run(cargar())
    assert asyncio.run(base.servicio.lanzar("loyalty", "prueba")) == "lista"
    resumen = json.loads(gzip.decompress(base.q("SELECT datos FROM vip_calculo WHERE clave = 'loyalty'")[0]["datos"]))
    marzo = next(x for x in resumen["meses"] if x["mes"] == "2025-03")
    assert marzo["canjes"] == len(base.vip[::3]) and resumen["cobertura"]["socios_vip"] == len(base.vip)
    assert not any(str(i) in json.dumps(resumen) for i in base.vip)
    claves = {r["clave"] for r in base.q("SELECT clave FROM vip_por_cliente WHERE clave LIKE 'loyalty:%'")}
    assert "loyalty:clientes" in claves and "loyalty:2025-03" in claves and len(claves) == 13


def test_un_calculo_trabado_por_un_reinicio_se_vuelve_a_lanzar(base):
    """Render reinició mientras «seleccion» esperaba su turno: quedó «pendiente» y ningún proceso lo está corriendo.
    Antes, la revisión de cada hora salteaba «pendiente» y «corriendo»: quedaba «calculando» para siempre."""
    base.q("INSERT INTO vip_calculo (clave, estado) VALUES ('seleccion', 'pendiente')")

    async def pendientes_y_estado():
        async with base.Sesion() as s:
            return await base.servicio.pendientes(s), await base.servicio.estado(s, "seleccion")
    pendientes, est = asyncio.run(pendientes_y_estado())
    assert pendientes == ["seleccion"] and est["estado"] == "desactualizado"
    # Mientras este proceso sí lo está corriendo, no se relanza.
    base.servicio._corriendo.add("seleccion")
    try:
        assert asyncio.run(pendientes_y_estado())[0] == []
    finally:
        base.servicio._corriendo.discard("seleccion")
    assert asyncio.run(base.servicio.revisar("prueba")) == ["seleccion"]
    assert base.q("SELECT estado FROM vip_calculo WHERE clave = 'seleccion'")[0]["estado"] == "lista"


def test_si_el_numero_de_cliente_no_cruza_no_se_guardan_listas(base):
    """Con una lista VIP que no está en el archivo de todos los clientes: el «Acá va» y ninguna lista. Antes se
    guardaban listas vacías y «No calificarían hoy» decía «0 clientes»."""
    base.q("DELETE FROM vip_clientes")
    base.q("INSERT INTO vip_clientes (id_cliente, segmento, riesgo, venta_esperada, venta_12m, venta_3m, venta_3m_antes, "
           "margen_12m, tickets_12m, meses_con_compra, parte_ecommerce) "
           "SELECT x, 'Estable', 0, 0, 0, 0, 0, 0, 0, 0, 0 FROM generate_series(1, 50) AS x")
    assert asyncio.run(base.servicio.lanzar("seleccion", "prueba")) == "lista"
    resumen = json.loads(gzip.decompress(base.q("SELECT datos FROM vip_calculo WHERE clave = 'seleccion'")[0]["datos"]))
    assert "no cruza" in resumen["aca_va"]
    assert base.q("SELECT count(*) AS n FROM vip_por_cliente WHERE clave LIKE 'seleccion:%'")[0]["n"] == 0
    from app.services import clientes_vip_tienda as ti

    async def lista():
        async with base.Sesion() as s:
            return await ti.lista(s, "salen")
    ids, huella, aviso = asyncio.run(lista())
    assert ids is None and huella is None and "no cruza" in aviso


def test_loyalty_guarda_la_historia_de_las_cargas(base):
    """Fidelidad sube Loyalty de a partes: enero a junio, después julio a diciembre y después junio otra vez (con
    otros canjes). Se usan los 12 meses y, de junio, la carga más nueva. Antes, cada carga borraba las anteriores."""
    import asyncpg

    vip = base.vip[:60]

    async def cargar():
        conn = await asyncpg.connect(URL.replace("postgresql+asyncpg://", "postgresql://"), statement_cache_size=0)
        try:
            meses = [f"2025-{m:02d}" for m in range(1, 13)]
            await conn.copy_records_to_table("vip_cliente_mes", records=[
                (i, __import__("datetime").date(2025, int(m[5:]), 1), 1000, 0, 1, 1, 1, 1) for i in vip for m in meses],
                columns=["id_cliente", "mes", "venta", "margen", "unidades", "tickets", "dias", "carga_id"])
            for de_meses, canje in ((meses[:6], 1), (meses[6:], 1), (["2025-06"], 7)):
                filas = [[i, m, 10, 100 if m in ("2025-02", "2025-06", "2025-09") else 0,
                          canje if m in ("2025-02", "2025-06", "2025-09") else 0] for i in vip for m in de_meses]
                meta = json.dumps({"opciones": {"meses": de_meses}})
                carga = await conn.fetchval("INSERT INTO vip_cargas_extra (tipo, archivo, filas, estado, meta, "
                                            "terminada_at) VALUES ('loyalty', 'inventado', $1, 'lista', $2::json, now()) "
                                            "RETURNING id", len(filas), meta)
                await conn.execute("INSERT INTO vip_carga_partes (carga_id, parte, filas, datos) VALUES ($1, 0, $2, $3)",
                                   carga, len(filas), gzip.compress(json.dumps(filas).encode()))
        finally:
            await conn.close()
    asyncio.run(cargar())
    assert asyncio.run(base.servicio.lanzar("loyalty", "prueba")) == "lista"
    resumen = json.loads(gzip.decompress(base.q("SELECT datos FROM vip_calculo WHERE clave = 'loyalty'")[0]["datos"]))
    por_mes = {x["mes"]: x for x in resumen["meses"]}
    assert sorted(por_mes) == [f"2025-{m:02d}" for m in range(1, 13)]
    assert por_mes["2025-02"]["canjes"] == len(vip) and por_mes["2025-09"]["canjes"] == len(vip)
    assert por_mes["2025-06"]["canjes"] == 7 * len(vip)         # la carga más nueva de junio, una sola vez
    assert resumen["cobertura"]["desde"] == "2025-01" and resumen["cobertura"]["meses"] == 12
    assert "aca_va" not in resumen["canje_y_permanencia"]
