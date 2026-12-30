"""Las alertas de Clientes VIP (30/12/2026) en la API y de punta a punta, con una base de verdad (TEST_DATABASE_URL).

Primero, el trabajo aparte de verdad (otro proceso) sobre 260 clientes INVENTADOS con historias armadas: cada uno cae en
la alerta que tiene que caer, los totales son los mismos por los dos caminos (el trabajo y la API), lo que quedó
guardado de meses anteriores no se borra y una compra nueva saca al cliente de la alerta. Después, las rutas: permisos,
la lista en orden, la ficha y cada número con sus clientes. Nunca contra producción."""
from __future__ import annotations

import asyncio
import gzip
import json
import os
from datetime import date
from types import SimpleNamespace

import pytest

from app.services import clientes_vip as vip
from app.services import clientes_vip_alertas as alertas
from app.services import clientes_vip_alertas_reglas as reglas

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from sqlalchemy import text
    from test_tablero_agencia_api import Cliente, _persona, correr

TABLAS = ("vip_calculo", "vip_por_cliente", "vip_detalle", "vip_clientes", "vip_cliente_mes", "vip_mes_dimension", "vip_cargas")
N, M, PRIMERO = 260, 23, 9_600_001
CATS = ("ALMACEN", "POLLO", "CARNES")
SUBS = {"ALMACEN": "Fideos", "POLLO": "Pollo entero", "CARNES": "Asado"}
MESES = [date(2025 + k // 12, k % 12 + 1, 1) for k in range(M)]      # enero 2025 a noviembre 2026
# Las historias: el que dejó de venir, el del pollo, el que viene menos días, el de noviembre y el del freezer.
PAUSA, POLLO, DIAS, NOVIEMBRE, FREEZER, VOLVIO = (PRIMERO + k for k in range(6))


def _historias() -> dict[tuple[int, int], tuple[list[int], int]]:
    """(cliente, posición del mes) → (venta por categoría, días)."""
    x = {}
    for k in range(N):
        i = PRIMERO + k
        for m in range(M):
            v, dias = [6000 + 10 * k, 3000, 2000], 8
            if i == PAUSA and m >= 20:
                continue
            if i == POLLO and m >= 20:
                v[1] = 1000
            if i == DIAS and m >= 20:
                dias = 3
            if i == NOVIEMBRE and m == 22:
                v = [2000, 700, 400]
            if i == FREEZER and m % 3 == 1:                          # un mes de cada tres vive de la heladera
                continue
            if i == VOLVIO and m == 21:
                continue
            x[(i, m)] = (v, dias)
    return x


async def _sembrar(ejecutar, historias, desde: int = 0) -> None:
    """Lo que dejan tres cargas de verdad: la venta por mes, los totales por categoría y el detalle comprimido."""
    cargas = [(1, range(desde, 12)), (2, range(12, 22)), (3, range(22, M))]
    for carga, ks in cargas:
        await ejecutar("INSERT INTO vip_cargas (id, archivo, meses, filas_archivo, filas, clientes, venta, estado, terminada_at) "
                       "VALUES ($1, 'inventado', $2::json, 1, 1, 1, 1, 'lista', now())", carga,
                       json.dumps([f"{MESES[k]:%Y-%m}" for k in ks]))
        por_cat, sub = ["id_cliente;mes;categoria;venta;unidades;tickets"], {}
        for (i, m), (v, dias) in historias.items():
            if m not in ks:
                continue
            await ejecutar("INSERT INTO vip_cliente_mes (id_cliente, mes, venta, margen, unidades, tickets, dias, venta_ecommerce, "
                           "venta_smart, venta_marca_propia, sucursal, categorias, carga_id) VALUES ($1, $2, $3, $4, 9, 9, $5, 0, 0, "
                           "0, $6, 'ALMACEN=1', $7)", i, MESES[m], sum(v), sum(v) // 4, dias, f"Sucursal {1 + i % 2}", carga)
            for c, vc in zip(CATS, v):
                por_cat.append(f"{i};{MESES[m]:%Y-%m};{c};{vc};3;2")
                if not (c == "POLLO" and vc == 1000):                 # el del pollo dejó de llevar el pollo entero
                    sub.setdefault((i, c), []).append((f"{MESES[m]:%Y-%m}", vc))
        lineas = ["id_cliente;categoria;subcategoria;meses;venta;unidades"] + [
            f"{i};{c};{SUBS[c]};{'|'.join(a for a, _ in x)};{sum(b for _, b in x)};9" for (i, c), x in sub.items()]
        for tabla, filas in (("cliente_mes_categoria", por_cat), ("cliente_subcategoria", lineas)):
            await ejecutar("INSERT INTO vip_detalle (carga_id, nombre, parte, filas, datos) VALUES ($1, $2, 0, $3, $4)", carga,
                           tabla, len(filas) - 1, gzip.compress(("\n".join(filas) + "\n").encode()))
        for k in ks:
            for n, c in enumerate(CATS):
                t = sum(v[n] for (_, m), (v, _d) in historias.items() if m == k)
                await ejecutar("INSERT INTO vip_mes_dimension (mes, dimension, valor, venta, margen, unidades, tickets, clientes) "
                               "VALUES ($1, 'categoria', $2, $3, 1, 1, 1, 1)", MESES[k], c, t)


@pytest.fixture
def base(monkeypatch):
    """La base con las historias, el trabajo aparte apuntado a ella y, al final, todo vacío otra vez."""
    import asyncpg
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core import aparte
    from app.services.vip_etapa6 import servicio
    from app.services.vip_resumenes import servicio as resumenes

    url_pg = URL.replace("postgresql+asyncpg://", "postgresql://")
    engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    Sesion = async_sessionmaker(engine, expire_on_commit=False)

    async def con_la_base(hacer):
        conn = await asyncpg.connect(url_pg, statement_cache_size=0)
        try:
            return await hacer(conn)
        finally:
            await conn.close()

    async def vaciar(conn):
        await conn.execute("TRUNCATE " + ", ".join(TABLAS) + " RESTART IDENTITY CASCADE")

    async def armar(conn):
        await vaciar(conn)
        async with conn.transaction():
            await _sembrar(conn.execute, _historias())

    async def foto():
        async with Sesion() as s:
            await vip.recalcular(s)
            await s.commit()
    monkeypatch.setattr(servicio, "_sesion", Sesion)
    monkeypatch.setattr(servicio, "_settings", lambda: SimpleNamespace(
        VIP_RESUMENES_AUTO=True, VIP_ETAPA6_TOPE_MB=400, BASE_TOPE_MB=0, DATABASE_URL=URL))
    monkeypatch.setattr(servicio, "_env", lambda: {**resumenes.ENV, "DATABASE_URL": URL, "PYTHONIOENCODING": "utf-8"})
    monkeypatch.setattr(servicio, "_corriendo", set())
    aparte._ocupado.clear()
    alertas._cache.clear()
    asyncio.run(con_la_base(armar))
    asyncio.run(foto())

    async def en(hacer):
        async with Sesion() as s:
            return await hacer(s)
    yield SimpleNamespace(servicio=servicio, con=lambda f: asyncio.run(con_la_base(f)), en=lambda f: asyncio.run(en(f)), foto=foto,
                          calcular=lambda: asyncio.run(servicio.lanzar("alertas", "prueba")))
    asyncio.run(con_la_base(vaciar))
    asyncio.run(engine.dispose())
    alertas._cache.clear()


def test_de_punta_a_punta_cada_historia_en_su_alerta(base):
    assert base.calcular() == "lista"
    r = base.en(lambda s: alertas.resumen(s))
    assert r["mes"] == r["ultimo"] == "2026-11" and not r["filtrado"]
    assert [m["mes"] for m in r["historia"]] == [f"2026-{m:02d}" for m in range(1, 12)]
    tot = r["totales"]
    assert {t: tot["tipos"][t]["clientes"] for t in reglas.TIPOS} == {"pausa": 1, "mes": 2, "dias": 1, "categoria": 1}, tot
    assert tot["alerta"]["clientes"] == 4
    # Lo agregado, sin ningún número de cliente.
    assert str(PRIMERO)[:4] not in json.dumps(r)

    fichas = {i: base.en(lambda s, i=i: alertas.de_un_cliente(s, i)) for i in (PAUSA, POLLO, DIAS, NOVIEMBRE, FREEZER, VOLVIO)}
    que = {i: [a["tipo"] for a in f["alertas"]] for i, f in fichas.items()}
    assert que == {PAUSA: ["pausa", "mes"], POLLO: ["categoria"], DIAS: ["dias"], NOVIEMBRE: ["mes"], FREEZER: [],
                   VOLVIO: []}, que
    assert fichas[PAUSA]["desde"] == "2026-09" and "No compra hace 3 meses" in fichas[PAUSA]["alertas"][0]["motivo"]
    pollo = fichas[POLLO]
    assert pollo["alertas"][0]["motivo"] == "De POLLO compraba $ 3.000 por mes y ahora compra $ 1.000."
    assert pollo["plata"] == 2000 and [d["nombre"] for d in pollo["dejo_de_comprar"]] == ["Pollo entero"]
    assert pollo["dejo_de_comprar"][0]["ultimo"] == "2026-08"
    assert {c["nombre"]: c["que"] for c in pollo["categorias"]}["POLLO"] == "bajo"
    assert fichas[FREEZER]["pausa_antes"] >= 1 and fichas[FREEZER]["estado"] != "alerta"
    # El que faltó un mes y volvió: estuvo en alerta en octubre, ya no.
    assert {h["mes"]: h["tipos"] for h in fichas[VOLVIO]["historia"]}["2026-10"][0] == "pausa"
    assert fichas[VOLVIO]["estado"] != "alerta"


def test_los_totales_son_los_mismos_por_los_dos_caminos_y_cada_numero_tiene_sus_clientes(base):
    assert base.calcular() == "lista"
    todos = [PRIMERO + k for k in range(N)]
    sin, con = base.en(lambda s: alertas.resumen(s)), base.en(lambda s: alertas.resumen(s, None, todos))
    assert con["totales"] == sin["totales"] and con["filtrado"] and con["categorias"] is None

    async def listas(s):
        return {q: (await alertas.ids_de(s, q))[1] for q in ("todas", *reglas.TIPOS, "entraron", "salieron", "recuperados", "siguen",
                                                             "cat:POLLO", "suc:Sucursal 1", "suc:Sucursal 2")}
    ids = base.en(listas)
    tot = sin["totales"]
    assert len(ids["todas"]) == tot["alerta"]["clientes"] == 4
    assert ids["todas"][0] == PAUSA                                      # el de más plata, primero
    for t in reglas.TIPOS:
        assert len(ids[t]) == tot["tipos"][t]["clientes"], t
    for q in ("entraron", "salieron", "recuperados", "siguen"):
        assert len(ids[q]) == tot["movimiento"][q]["clientes"], q
    assert ids["salieron"] == [VOLVIO] and ids["cat:POLLO"] == [POLLO]
    assert sorted(ids["suc:Sucursal 1"] + ids["suc:Sucursal 2"]) == sorted(ids["todas"])
    # Un grupo chico va sin plata.
    chico = base.en(lambda s: alertas.resumen(s, None, [PAUSA, POLLO]))
    assert chico["totales"]["alerta"]["clientes"] == 2 and "plata\": 2000" not in json.dumps(chico["totales"])

    async def no_hay(s):
        for q in ("otra", "cat:Perfumería", "est:raro"):
            with pytest.raises(alertas.NoHay):
                await alertas.ids_de(s, q)
    base.en(no_hay)


def test_con_datos_nuevos_se_rehace_solo_y_lo_guardado_no_se_pierde(base):
    assert base.calcular() == "lista"
    assert base.en(lambda s: base.servicio.pendientes(s)) == []

    async def claves(conn):
        return {f["clave"] for f in await conn.fetch("SELECT clave FROM vip_por_cliente")}
    antes = base.con(claves)
    assert {f"alertas:2026-{m:02d}" for m in range(1, 12)} | {"alertas:categorias"} <= antes

    # «Si ahora me cayó un ticket de esa persona, ya no está más en riesgo»: la carga de noviembre se corrige con su compra.
    async def compra(conn):
        await conn.execute("INSERT INTO vip_cliente_mes (id_cliente, mes, venta, margen, unidades, tickets, dias, venta_ecommerce, "
                           "venta_smart, venta_marca_propia, sucursal, categorias, carga_id) "
                           "VALUES ($1, '2026-11-01', 11000, 2750, 9, 8, 8, 0, 0, 0, 'Sucursal 2', 'ALMACEN=1', 3)", PAUSA)
        await conn.execute("UPDATE vip_cargas SET terminada_at = now() + interval '1 second' WHERE id = 3")
    base.con(compra)
    assert "alertas" in base.en(lambda s: base.servicio.pendientes(s))
    assert base.calcular() == "lista"
    f = base.en(lambda s: alertas.de_un_cliente(s, PAUSA))
    assert "pausa" not in [a["tipo"] for a in f["alertas"]]
    assert PAUSA in base.en(lambda s: alertas.ids_de(s, "todas", "2026-10"))[1]      # cómo estaba octubre no cambió

    # Un día queda cargado menos historia: los meses ya calculados siguen, con sus totales y sus listas.
    async def menos(conn):
        await conn.execute("DELETE FROM vip_cliente_mes WHERE mes < '2025-06-01'")
        await conn.execute("DELETE FROM vip_mes_dimension WHERE mes < '2025-06-01'")
        await conn.execute("UPDATE vip_cargas SET meses = $1::json, terminada_at = now() + interval '2 second' WHERE id = 1",
                           json.dumps([f"{m:%Y-%m}" for m in MESES[5:12]]))
    base.con(menos)
    assert base.calcular() == "lista"
    assert base.con(claves) >= antes
    r = base.en(lambda s: alertas.resumen(s))
    assert [m["mes"] for m in r["historia"]] == [f"2026-{m:02d}" for m in range(1, 12)]
    assert base.en(lambda s: alertas.resumen(s, "2026-02"))["mes"] == "2026-02"


def test_un_mes_cargado_a_medias_no_es_un_mes_cerrado(base):
    """Un archivo de noviembre subido a mitad de noviembre: comparar medio mes contra uno entero hacía entrar en alerta a
    casi todos (lo encontró la revisión del 30/12/2026)."""
    async def a_mitad(conn):
        await conn.execute("UPDATE vip_cargas SET terminada_at = '2026-11-15 15:00+00' WHERE id = 3")
        await conn.execute("UPDATE vip_cliente_mes SET venta = venta / 3 WHERE mes = '2026-11-01'")
    base.con(a_mitad)
    assert base.calcular() == "lista"
    r = base.en(lambda s: alertas.resumen(s))
    assert r["mes"] == "2026-10" and r["mes_abierto"] == "2026-11", (r["mes"], r["mes_abierto"])
    assert r["totales"]["alerta"]["clientes"] < 10

    # Uno de antes que quedó a medias, como si no estuviera: no se compara contra él.
    async def octubre(conn):
        await conn.execute("UPDATE vip_cargas SET terminada_at = '2026-12-02' WHERE id = 3")
        await conn.execute("UPDATE vip_cargas SET terminada_at = '2026-10-15 15:00+00' WHERE id = 2")
    base.con(octubre)
    assert base.calcular() == "lista"
    assert base.en(lambda s: alertas.resumen(s))["mes"] == "2026-09"


def test_con_un_archivo_a_medio_subir_no_se_calcula_y_queda_lo_de_antes(base):
    assert base.calcular() == "lista"
    antes = base.en(lambda s: alertas.resumen(s))

    async def cortado(conn):
        await conn.execute("INSERT INTO vip_cargas (id, archivo, meses, filas_archivo, filas, clientes, venta, estado, created_at) VALUES "
                           "(4, 'cortado', '[\"2026-11\"]'::json, 1, 1, 1, 1, 'cargando', now() - interval '5 hours')")
        await conn.execute("DELETE FROM vip_cliente_mes WHERE mes = '2026-11-01' AND id_cliente % 3 > 0")
    base.con(cortado)
    assert base.en(lambda s: base.servicio.pendientes(s)) == []
    assert base.calcular() == "otra_vez"                                  # /terminar de otra carga: tampoco
    despues = base.en(lambda s: alertas.resumen(s))
    assert despues["totales"] == antes["totales"] and despues["mes"] == "2026-11"

    # Cuando alguien lo vuelve a subir entero, sigue solo.
    async def de_nuevo(conn):
        await conn.execute("INSERT INTO vip_cargas (id, archivo, meses, filas_archivo, filas, clientes, venta, estado, terminada_at) "
                           "VALUES (5, 'entero', '[\"2026-11\"]'::json, 1, 1, 1, 1, 'lista', now())")
    base.con(de_nuevo)
    assert "alertas" in base.en(lambda s: base.servicio.pendientes(s))
    assert base.calcular() == "lista"


# ---------------------------------------------------------------------------
# Las rutas
# ---------------------------------------------------------------------------

async def _con_alertas(d) -> None:
    """Las historias y sus alertas calculadas adentro de la transacción de la prueba (sin el proceso aparte)."""
    import numpy as np

    from app.services.clientes_vip_tienda import gz
    from app.services.vip_etapa6 import alertas as calculo

    historias = _historias()
    V, D = np.zeros((N, M), np.int32), np.zeros((N, M), np.int16)
    C = np.zeros((N, len(CATS), M), np.int32)
    for (i, m), (v, dias) in historias.items():
        V[i - PRIMERO, m], D[i - PRIMERO, m], C[i - PRIMERO, :, m] = sum(v), dias, v
    e = calculo.Entrada(ids=np.arange(PRIMERO, PRIMERO + N), base=2025 * 12, hay=np.ones(M, bool), V=V, D=D, C=C,
                        categorias=["Almacén", "Pollo", "Carnes"], cerrados=M,
                        sucursal=np.arange(PRIMERO, PRIMERO + N) % 2, sucursales=["Sucursal 1", "Sucursal 2"])
    resumen, blobs = calculo.calcular(e)
    alertas._cache.clear()
    async with d.Sesion() as s:
        await s.execute(text("INSERT INTO vip_cargas (archivo, meses, filas_archivo, filas, clientes, venta, estado, terminada_at) "
                             "VALUES ('inventado', CAST(:m AS json), 1, 1, 1, 1, 'lista', now())"),
                        {"m": json.dumps([f"{m:%Y-%m}" for m in MESES])})
        carga = await s.scalar(text("SELECT max(id) FROM vip_cargas"))
        await s.execute(text("INSERT INTO vip_cliente_mes (id_cliente, mes, venta, margen, unidades, tickets, dias, venta_ecommerce, "
                             "venta_smart, venta_marca_propia, sucursal, categorias, carga_id) VALUES (:i, :mes, :v, 1, 1, 1, :d, 0, 0, "
                             "0, :s, 'ALMACEN=1', :c)"),
                        [{"i": i, "mes": MESES[m], "v": sum(v), "d": dias, "s": f"Sucursal {1 + i % 2}", "c": carga}
                         for (i, m), (v, dias) in historias.items()])
        await vip.recalcular(s)
        await s.execute(text("INSERT INTO vip_calculo (clave, datos, estado) VALUES ('alertas', :d, 'lista')"), {"d": gz(resumen)})
        for clave, blob, n in blobs:
            await s.execute(text("INSERT INTO vip_por_cliente (clave, datos, huella, bytes, clientes) VALUES (:k, :d, 'inventada', :b, :n)"),
                            {"k": clave, "d": blob, "b": len(blob), "n": n})
        await s.commit()


def test_las_rutas_de_las_alertas(monkeypatch):
    async def prueba(d):
        ve = Cliente(d.http, await _persona(d, "Vera Alertas", permisos=(vip.PERMISO_VER,)))
        nadie = Cliente(d.http, await _persona(d, "Nadie Alertas", permisos=()))
        assert (await nadie.get("/clientes-vip/alertas")).status_code == 403
        # Sin calcular: lo dice, no rompe, y la lista sigue andando.
        r = await ve.get("/clientes-vip/alertas")
        assert r.status_code == 200 and r.json()["aca_va"] == alertas.SIN_CALCULAR, r.text
        assert (await ve.get("/clientes-vip/clientes")).status_code == 200
        await _con_alertas(d)
        r = (await ve.get("/clientes-vip/alertas")).json()
        assert r["totales"]["alerta"]["clientes"] == 4 and r["mes"] == "2026-11", r
        assert {g["clave"] for g in r["grupos"]} == {"alerta:todas", *(f"alerta:{t}" for t in reglas.TIPOS)}

        # La lista: en el orden de las alertas, con el motivo en cada fila; y cada alerta con los suyos.
        r = (await ve.get("/clientes-vip/clientes", params={"orden": "alerta"})).json()
        assert r["total"] == N and r["alertas_mes"] == "2026-11"
        assert r["filas"][0]["id_cliente"] == PAUSA and "No compra hace 3 meses" in json.dumps(r["filas"][0]["alerta"], ensure_ascii=False)
        for que, cuantos in (("todas", 4), ("pausa", 1), ("mes", 2), ("dias", 1), ("categoria", 1), ("salieron", 1), ("cat:Pollo", 1)):
            r = (await ve.get("/clientes-vip/clientes", params={"alerta": que, "orden": "alerta"})).json()
            assert r["total"] == cuantos == len(r["filas"]), que
        r = await ve.get("/clientes-vip/clientes", params={"alerta": "inventada"})
        assert r.status_code in (404, 409, 422), r.text

        # La ficha, con todo lo del cliente.
        f = (await ve.get(f"/clientes-vip/clientes/{POLLO}")).json()
        assert f["alertas"]["estado"] == "alerta" and f["alertas"]["alertas"][0]["datos"]["categoria"] == "Pollo"
        assert len(f["meses"]) == M

        # El grupo para accionar: los mismos clientes que la alerta.
        r = await ve.get("/clientes-vip/gestion/grupo", params={"clave": "alerta:mes"})
        assert r.status_code == 200, r.text
        assert str(PAUSA) in r.text and str(NOVIEMBRE) in r.text and str(FREEZER) not in r.text
    correr(prueba)


def test_despues_de_una_carga_se_vuelven_a_calcular(monkeypatch):
    from app.api.routes import clientes_vip as rutas
    from app.services.vip_etapa6 import servicio
    from test_vip_etapa6_rutas import _cargar_vip

    lanzados = []

    async def agendar(que, motivo):
        lanzados.append(que)
    monkeypatch.setattr(servicio, "despues_de_una_carga", agendar)
    monkeypatch.setattr(rutas, "compactar_en_segundo_plano", lambda tablas, xid=None: None)

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi Alertas", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        await _cargar_vip(emi)
        assert "alertas" in lanzados
        lanzados.clear()
        r = await emi.post("/clientes-vip/etapa6/recalcular", params={"que": "alertas"})
        assert r.status_code == 202 and lanzados == ["alertas"], r.text
    correr(prueba)


def test_valentina_contesta_con_las_mismas_alertas():
    from app.services import valentina_vip as vv

    async def prueba(d):
        await _con_alertas(d)

        async def nada(*_a):
            return None
        async with d.Sesion() as s:
            t = json.loads(await vv._herramienta(s, "alertas", {}, nada, {}, None, ["2026-11"]))
            c = json.loads(await vv._herramienta(s, "ficha_cliente", {"id_cliente": POLLO}, nada, {}, None, ["2026-11"]))
        assert str(PRIMERO)[:4] not in json.dumps(t) and t["mes"] == "2026-11"
        # Completo: antes se cortaba y perdía las sucursales y la prueba hacia atrás.
        assert t["sucursales_que_mas_pierden"] and t["prueba_hacia_atras"] and len(t["mes_a_mes"]) == 11
        # Un número de menos de 10 clientes va sin plata, también en un grupo grande.
        assert t["totales"]["tipos"]["pausa"] == {"clientes": 1, "plata": None}
        assert "De Pollo compraba $ 3.000 por mes y ahora compra $ 1.000." in json.dumps(c, ensure_ascii=False)
    correr(prueba)
