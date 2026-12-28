"""El trabajo aparte de la etapa 2 de Clientes VIP, con Postgres (TEST_DATABASE_URL) y procesos de verdad.

De punta a punta (pendiente → corriendo → lista), una corrida sin cambios queda «al día», un corte a la mitad
deja lo anterior entero y se relanza una vez, la memoria (99), un error (1, un reintento), datos que cambian
mientras lee (98) y la base casi llena (97). Datos INVENTADOS (tests/vip_detalle_inventado.py).

Estas pruebas commitean (el trabajo corre en otro proceso y no ve una transacción abierta): vacían las tablas de
Clientes VIP antes y después. Nunca contra producción.
"""
from __future__ import annotations

import asyncio
import gzip
import json
import os
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import vip_detalle_inventado as vi

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

TABLAS = ("vip_resumen", "vip_resumen_corridas", "vip_detalle", "vip_cliente_mes", "vip_mes_dimension", "vip_clientes",
          "vip_informes", "vip_cargas", "vip_cliente_perfil", "vip_cliente_oportunidad")


def _fecha(m: str) -> date:
    return date(int(m[:4]), int(m[5:7]), 1)


async def cargar_en_la_base(conn, cargas: dict, fuente: vi.FuenteEnMemoria) -> None:
    """Las cargas, su detalle, vip_cliente_mes y vip_mes_dimension, como los deja la plataforma."""
    for cid, (archivo, meses, estado, _l) in cargas.items():
        await conn.execute("INSERT INTO vip_cargas (id, archivo, meses, filas_archivo, filas, clientes, venta, estado) "
                           "VALUES ($1, $2, $3::json, 0, 0, 0, 0, $4)", cid, archivo, json.dumps(meses), estado)
    await conn.execute("SELECT setval(pg_get_serial_sequence('vip_cargas', 'id'), (SELECT max(id) FROM vip_cargas))")
    for _i, (cid, nombre, parte, filas, datos) in sorted(fuente.detalle.items()):
        await conn.execute("INSERT INTO vip_detalle (carga_id, nombre, parte, filas, datos) VALUES ($1, $2, $3, $4, $5)",
                           cid, nombre, parte, filas, datos)
    duena = {}
    for cid in sorted(cargas):
        for m in cargas[cid][1]:
            duena[m] = cid
    filas = [(cli, _fecha(m), v, v // 3, 1, t, t, vi.ecommerce_inventado(cli, v), 0, 0, vi.sucursal_inventada(cli, m),
              None, duena[m])
             for m, x in fuente.cm.items() for cli, (v, t) in x.items()]
    await conn.executemany(
        "INSERT INTO vip_cliente_mes (id_cliente, mes, venta, margen, unidades, tickets, dias, venta_ecommerce, "
        "venta_smart, venta_marca_propia, sucursal, categorias, carga_id) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)",
        filas)
    dims = [(_fecha(m), "categoria", c, v, 0, 0, 0, 0) for m, x in fuente.dim.items() for c, v in x.items()]
    await conn.executemany("INSERT INTO vip_mes_dimension (mes, dimension, valor, venta, margen, unidades, tickets, "
                           "clientes) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)", dims)


async def _vaciar(conn) -> None:
    await conn.execute("TRUNCATE " + ", ".join(TABLAS) + " RESTART IDENTITY CASCADE")


@pytest.fixture
def base(monkeypatch):
    """La base de prueba con las cargas inventadas, y el servicio apuntando a ella."""
    import asyncpg
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core import aparte
    from app.services import espacio
    from app.services.vip_resumenes import servicio

    url_pg = URL.replace("postgresql+asyncpg://", "postgresql://")
    cargas = vi.cargas_de_prueba(vi.verdad())
    fuente = vi.FuenteEnMemoria(cargas)

    async def preparar():
        conn = await asyncpg.connect(url_pg, statement_cache_size=0)
        try:
            await _vaciar(conn)
            await cargar_en_la_base(conn, cargas, fuente)
        finally:
            await conn.close()
    asyncio.run(preparar())

    engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    Sesion = async_sessionmaker(engine, expire_on_commit=False)
    ajustes = SimpleNamespace(VIP_RESUMENES_AUTO=True, VIP_RESUMENES_TOPE_MB=400, BASE_TOPE_MB=0, DATABASE_URL=URL)
    extra_env: dict[str, str] = {}
    monkeypatch.setattr(servicio, "_sesion", Sesion)
    monkeypatch.setattr(servicio, "_settings", lambda: ajustes)
    monkeypatch.setattr(servicio, "_env", lambda: {**servicio.ENV, "DATABASE_URL": URL, "PYTHONIOENCODING": "utf-8",
                                                   **extra_env})
    compactadas: list = []

    async def compactar(tablas, desde_xid=None):
        compactadas.append(tablas)
    monkeypatch.setattr(espacio, "compactar_en_segundo_plano", compactar)
    monkeypatch.setattr(servicio, "_estado", {"corriendo": False, "otra_vez": False})
    # La «API» acá es el proceso de pytest, que con toda la batería de pruebas pasa los 600 MB: sin esto, cada
    # prueba esperaría 10 minutos a que «baje» (pasó en CI). El caso de la API alta tiene su propia prueba.
    monkeypatch.setattr(servicio, "API_ALTA_MB", 10**6)
    aparte._ocupado.clear()

    async def consultar(sql, *args):
        conn = await asyncpg.connect(url_pg, statement_cache_size=0)
        try:
            return await conn.fetch(sql, *args)
        finally:
            await conn.close()

    def q(sql, *args):
        return asyncio.run(consultar(sql, *args))

    yield SimpleNamespace(cargas=cargas, fuente=fuente, ajustes=ajustes, env=extra_env, q=q, compactadas=compactadas,
                          servicio=servicio, url=url_pg)

    async def limpiar():
        conn = await asyncpg.connect(url_pg, statement_cache_size=0)
        try:
            await _vaciar(conn)
        finally:
            await conn.close()
        await engine.dispose()
    asyncio.run(limpiar())


async def _sin_esperar(_s):
    return None


def _revisar(b, motivo="prueba", **kw):
    return asyncio.run(b.servicio.revisar(motivo, dormir=_sin_esperar, **kw))


def _informes(b) -> dict[str, tuple[str, bytes]]:
    return {r["clave"]: (r["huella"], bytes(r["datos"])) for r in b.q("SELECT clave, huella, datos FROM vip_resumen")}


def test_de_punta_a_punta_y_despues_al_dia(base):
    assert _revisar(base) == "lista"
    corridas = base.q("SELECT estado, intento, codigo, meses, pico_mb, segundos, bytes FROM vip_resumen_corridas")
    assert len(corridas) == 1
    c = corridas[0]
    assert (c["estado"], c["intento"], c["codigo"]) == ("lista", 1, 0)
    assert len(json.loads(c["meses"])) == 15 and c["pico_mb"] and c["bytes"] > 0
    filas = base.q("SELECT bloque, count(*) AS n FROM vip_resumen GROUP BY bloque")
    por = {r["bloque"]: r["n"] for r in filas}
    assert por["informe"] == 15 and por["articulos"] == 15 and por["diccionario"] == 1 and por["calidad"] == 1
    assert por["catalogo"] >= 5
    # Todo en gzip y sin ningún id de cliente.
    for r in base.q("SELECT datos FROM vip_resumen"):
        assert bytes(r["datos"])[:2] == b"\x1f\x8b"
    informe = json.loads(gzip.decompress(_informes(base)["informe:2026-02"][1]))
    assert "1000" not in json.dumps(informe)
    assert base.compactadas == [["vip_resumen", "vip_cliente_perfil", "vip_cliente_oportunidad"]]
    # Etapa 3: el cubo de cada mes (agregado, sin ids, en vip_resumen) y el perfil de cada cliente (con ids, en su
    # propia tabla), en la misma transacción.
    from app.services.vip_resumenes import perfil as pf

    assert por["cubo"] == 15
    meta, columnas = pf.leer_cubo(_informes(base)["cubo:2026-02"][1])
    assert "ids" not in columnas and not any(k.startswith("id") for k in meta)
    perfiles = base.q("SELECT mes, huella, clientes, bytes, datos FROM vip_cliente_perfil ORDER BY mes")
    assert len(perfiles) == 15 and all(r["clientes"] == 30 and r["bytes"] == len(r["datos"]) for r in perfiles)
    huellas = {r["clave"].split(":")[1]: r["huella"] for r in base.q("SELECT clave, huella FROM vip_resumen "
                                                                       "WHERE bloque = 'informe'")}
    assert {r["mes"].strftime("%Y-%m"): r["huella"] for r in perfiles} == huellas
    assert list(pf.leer_perfil(bytes(perfiles[-1]["datos"])).ids) == list(range(1000, 1030))
    # Etapa 5: los estados, los días y el margen de cada mes y las oportunidades del último (agregados, en vip_resumen) y
    # lo de cada cliente del último mes (con ids, en vip_cliente_oportunidad), en la misma transacción.
    from app.services.vip_resumenes import oportunidad as op
    from app.services.vip_resumenes import reglas

    assert por["estados"] == 15 and por["dias"] == 15 and por["margen"] == 15 and por["oportunidades"] == 1
    oport = base.q("SELECT mes, huella, clientes, bytes, datos, version FROM vip_cliente_oportunidad")
    assert len(oport) == 1 and oport[0]["mes"].strftime("%Y-%m") == "2026-03" and oport[0]["version"] == reglas.VERSION
    # Con la huella propia del mes (sin la ventana ni los costos), la misma que su bloque.
    bloque_o = base.q("SELECT huella FROM vip_resumen WHERE clave = 'oportunidades:2026-03'")[0]["huella"]
    assert oport[0]["huella"] == bloque_o and oport[0]["bytes"] == len(oport[0]["datos"])
    assert list(op.leer(bytes(oport[0]["datos"])).ids) == list(range(1000, 1030))
    estados = json.loads(gzip.decompress(_informes(base)["estados:2026-03"][1]))
    assert estados["disponible"] and estados["mes"] == "2026-03"
    # Otra vez sin cambios: no hace nada.
    assert _revisar(base) == "al_dia"
    assert len(base.q("SELECT id FROM vip_resumen_corridas")) == 1
    est = asyncio.run(_estado(base))
    assert est["estado"] == "al_dia" and len(est["listos"]) == 15 and est["corrida"]["estado"] == "lista"
    assert est["con_perfil"] == est["listos"]


def test_los_meses_que_ya_no_van_se_borran_con_su_cubo_y_su_perfil(base):
    """Un mes que se queda sin detalle (o sale de los 24) pierde su informe, su cubo y el perfil de sus clientes."""
    assert _revisar(base) == "lista"
    base.q("DELETE FROM vip_detalle WHERE carga_id IN (1, 2)")
    assert _revisar(base) == "lista"
    perfiles = [r["mes"].strftime("%Y-%m") for r in base.q("SELECT mes FROM vip_cliente_perfil ORDER BY mes")]
    assert perfiles == ["2026-01", "2026-02", "2026-03"]
    bloques = base.q("SELECT bloque, count(*) AS n FROM vip_resumen WHERE bloque IN ('informe', 'cubo', 'estados', "
                     "'dias', 'margen') GROUP BY bloque")
    assert {r["bloque"]: r["n"] for r in bloques} == {"informe": 3, "cubo": 3, "estados": 3, "dias": 3, "margen": 3}
    # Las oportunidades: las del último mes (quedan las de los últimos 3 meses armados).
    assert [r["mes"].strftime("%Y-%m") for r in base.q("SELECT mes FROM vip_cliente_oportunidad")] == ["2026-03"]


async def _plan(b):
    async with b.servicio._sesion() as db:
        return await b.servicio.leer_plan(db)


def test_las_oportunidades_de_los_meses_anteriores_quedan_en_un_rearmado_entero(base):
    """Revisión: las oportunidades se arman solo para el último mes, pero un rearmado entero (la primera vuelta con
    reglas nuevas, una carga de costos, «Rearmar») borraba las de los 2 anteriores y no las volvía a armar. Ahora se
    quedan si su mes no cambió (su huella propia), y se van si cambió."""
    assert _revisar(base) == "lista"
    propias = asyncio.run(_plan(base))["propias"]
    blob = bytes(base.q("SELECT datos FROM vip_cliente_oportunidad")[0]["datos"])
    bloque = bytes(base.q("SELECT datos FROM vip_resumen WHERE clave = 'oportunidades:2026-03'")[0]["datos"])
    # Las de febrero (armadas cuando era el último, con su huella) y unas de enero de un enero que después cambió.
    for mes, huella in (("2026-02", propias[_fecha("2026-02").year * 12 + 1]), ("2026-01", "de otro enero")):
        base.q("INSERT INTO vip_cliente_oportunidad (mes, datos, huella, version, clientes, bytes) VALUES "
               "($1, $2, $3, 4, 30, $4)", _fecha(mes), blob, huella, len(blob))
        base.q("INSERT INTO vip_resumen (clave, mes, bloque, datos, huella, version, bytes) VALUES "
               "($1, $2, 'oportunidades', $3, $4, 4, $5)", f"oportunidades:{mes}", _fecha(mes), bloque, huella,
               len(bloque))
    assert _revisar(base, forzar=True) == "lista"
    meses = sorted(r["mes"].strftime("%Y-%m") for r in base.q("SELECT mes FROM vip_cliente_oportunidad"))
    assert meses == ["2026-02", "2026-03"]
    claves = sorted(r["clave"] for r in base.q("SELECT clave FROM vip_resumen WHERE bloque = 'oportunidades'"))
    assert claves == ["oportunidades:2026-02", "oportunidades:2026-03"]


async def _estado(b):
    async with b.servicio._sesion() as db:
        return await b.servicio.estado(db)


def test_el_estado_del_ultimo_mes_es_el_de_vip_clientes(base):
    """En el último mes, el estado de cada cliente es el mismo que deja recalcular() en vip_clientes."""
    from app.services import clientes_vip as vip

    async def recalcular():
        async with base.servicio._sesion() as db:
            await vip.recalcular(db)
            await db.commit()
    asyncio.run(recalcular())
    assert _revisar(base) == "lista"
    informe = json.loads(gzip.decompress(_informes(base)["informe:2026-03"][1]))
    t = informe["tipos"]
    por_estado = [sum(fila[j] for fila in t["por_estado"]["clientes"]) for j in range(len(t["estados"]))]
    segmentos = {r["segmento"]: r["n"] for r in base.q("SELECT segmento, count(*) AS n FROM vip_clientes GROUP BY segmento")}
    assert {e: n for e, n in zip(t["estados"], por_estado) if n} == segmentos
    # Y el del perfil de cada cliente (etapa 3), el de su fila en vip_clientes.
    from app.services.vip_resumenes import perfil as pf

    p = pf.leer_perfil(bytes(base.q("SELECT datos FROM vip_cliente_perfil WHERE mes = '2026-03-01'")[0]["datos"]))
    foto = {r["id_cliente"]: r["segmento"] for r in base.q("SELECT id_cliente, segmento FROM vip_clientes")}
    assert foto and all(p.de(c)["estado"] == s for c, s in foto.items())


def test_quien_compro_solo_antes_de_lo_que_se_lee_esta_en_la_lista_y_en_el_perfil(base):
    """Ivan (28/12/2026): «no los dejes fuera, dejalos adentro». Un cliente con una sola compra de antes de los meses
    que lee la corrida (acá, de una carga vieja que se cortó: sus filas quedaron en vip_cliente_mes) está en la lista
    que deja recalcular() y en el perfil de cada mes, con los mismos clientes en los dos lados: «Perdido», sin compras
    en 12 meses y sin canal ni sucursal (no compró en los 24 meses del informe)."""
    from app.services import clientes_vip as vip
    from app.services.vip_resumenes import perfil as pf

    viejo = 9_399_998                                    # inventado: compró solo en junio de 2023
    base.q("INSERT INTO vip_cargas (id, archivo, meses, filas_archivo, filas, clientes, venta, estado) "
           "VALUES (90, 'vieja cortada', '[\"2023-06\"]'::json, 0, 0, 0, 0, 'cargando')")
    base.q("INSERT INTO vip_cliente_mes (id_cliente, mes, venta, margen, unidades, tickets, dias, venta_ecommerce, "
           "venta_smart, venta_marca_propia, sucursal, categorias, carga_id) "
           "VALUES ($1, $2, 900, 300, 1, 1, 1, 0, 0, 0, 'Carrasco', NULL, 90)", viejo, date(2023, 6, 1))

    async def recalcular():
        async with base.servicio._sesion() as db:
            n = await vip.recalcular(db)
            await db.commit()
            return n
    assert asyncio.run(recalcular()) == 31
    assert _revisar(base) == "lista"
    # La corrida lee desde enero de 2025 (el primer mes de las cargas listas): a `viejo` lo conoce solo por su número.
    perfiles = base.q("SELECT mes, clientes, datos FROM vip_cliente_perfil ORDER BY mes")
    assert len(perfiles) == 15 and all(r["clientes"] == 31 for r in perfiles)
    foto = {r["id_cliente"]: r["segmento"] for r in base.q("SELECT id_cliente, segmento FROM vip_clientes")}
    p = pf.leer_perfil(bytes(perfiles[-1]["datos"]))
    assert list(p.ids) == sorted(foto) == [*range(1000, 1030), viejo]
    assert all(p.de(c)["estado"] == s for c, s in foto.items()) and foto[viejo] == "Perdido"
    x = p.de(viejo)
    assert x["venta_12m"] == 0 and x["quintil"] is None and x["tipo"] == "Sin compras"
    assert x["canal"] is None and x["online_pct"] is None and x["sucursal"] is None
    # El cubo del mes (el «de M» de «Sobre N de M clientes VIP») cuenta a los mismos.
    meta, _c = pf.leer_cubo(_informes(base)["cubo:2026-03"][1])
    assert meta["clientes"] == 31


def test_la_lista_de_clientes_se_pone_al_dia_sola(base):
    """Al publicar el cambio del 28/12/2026 el perfil se rearma solo (cambió la versión), pero vip_clientes (el tablero
    y la lista) solo se rehacía al terminar una carga: quedaban con totales distintos hasta que alguien pidiera
    recalcular a mano. Ahora el ciclo de cada hora la rehace si no tiene a los mismos clientes que lo cargado, y no la
    toca si ya está al día ni mientras alguien sube un archivo."""
    s = base.servicio

    def lista():
        return [r["id_cliente"] for r in base.q("SELECT id_cliente FROM vip_clientes ORDER BY id_cliente")]

    # Las cargas de prueba traen una que se cortó: acá es de ayer (una recién creada es alguien subiendo ahora).
    base.q("UPDATE vip_cargas SET created_at = now() - interval '1 day' WHERE estado = 'cargando'")
    # Recién publicado: hay 30 clientes cargados y la lista está vacía (o vieja).
    assert lista() == []
    assert asyncio.run(s.lista_al_dia("arranque")) is True
    assert lista() == list(range(1000, 1030))
    assert base.compactadas == [["vip_clientes"]]
    # Ya está al día: no se toca (ni se compacta otra vez).
    assert asyncio.run(s.lista_al_dia("revisión")) is False and base.compactadas == [["vip_clientes"]]
    # La misma cantidad pero otros clientes tampoco es «al día»: se compara quiénes, no cuántos.
    base.q("UPDATE vip_clientes SET id_cliente = 9399001 WHERE id_cliente = 1000")
    assert asyncio.run(s.lista_al_dia("revisión")) is True and lista() == list(range(1000, 1030))
    # Un cliente con una sola compra de hace mucho (de una carga que alguien está subiendo ahora): no se toca, la
    # rehace su /terminar.
    viejo = 9_399_997                                    # inventado
    base.q("INSERT INTO vip_cargas (id, archivo, meses, filas_archivo, filas, clientes, venta, estado) "
           "VALUES (91, 'subiendo', '[\"2023-06\"]'::json, 0, 0, 0, 0, 'cargando')")
    base.q("INSERT INTO vip_cliente_mes (id_cliente, mes, venta, margen, unidades, tickets, dias, venta_ecommerce, "
           "venta_smart, venta_marca_propia, sucursal, categorias, carga_id) "
           "VALUES ($1, $2, 900, 300, 1, 1, 1, 0, 0, 0, 'Carrasco', NULL, 91)", viejo, date(2023, 6, 1))
    assert asyncio.run(s.lista_al_dia("revisión")) is False and viejo not in lista()
    # Esa carga se cortó (quedó «cargando» hace horas): ya nadie la va a terminar, así que la lista se rehace con lo
    # que quedó cargado. El cliente de hace mucho entra, como «Perdido».
    base.q("UPDATE vip_cargas SET created_at = now() - interval '3 hours' WHERE id = 91")
    assert asyncio.run(s.lista_al_dia("revisión")) is True
    assert lista() == [*range(1000, 1030), viejo]
    assert base.q("SELECT segmento FROM vip_clientes WHERE id_cliente = $1", viejo)[0]["segmento"] == "Perdido"
    # Con la API alta de memoria no se rehace (se prueba en la revisión siguiente) y nada se rompe.
    base.q("DELETE FROM vip_clientes WHERE id_cliente = 1001")
    from app.core import memoria

    real = memoria.memoria_mb
    memoria.memoria_mb = lambda: 10.0**7
    try:
        assert asyncio.run(s.lista_al_dia("revisión")) is False and 1001 not in lista()
    finally:
        memoria.memoria_mb = real
    assert asyncio.run(s.lista_al_dia("revisión")) is True and 1001 in lista()


def test_un_corte_a_la_mitad_deja_lo_anterior_y_se_relanza_una_vez(base):
    from app.core import aparte

    assert _revisar(base) == "lista"
    antes = _informes(base)
    # Llega una carga nueva (marzo de nuevo, otra vez «lista») y el servidor se reinicia en medio del trabajo.
    nueva = {6: ("marzo de nuevo", ["2026-03"], "lista", [dict(x) for x in base.cargas[4][3] if x["fecha"] >= "2026-03"])}
    fuente6 = vi.FuenteEnMemoria(nueva)
    fuente6.cm, fuente6.dim = {}, {}

    async def sumar():
        import asyncpg
        conn = await asyncpg.connect(base.url, statement_cache_size=0)
        try:
            await cargar_en_la_base(conn, nueva, fuente6)
        finally:
            await conn.close()
    asyncio.run(sumar())
    base.env["FALLAR_EN"] = "subcategorias_lectura"

    async def cortado():
        async with base.servicio._sesion() as db:
            plan = await base.servicio.leer_plan(db)
            c = await base.servicio._nueva(db, "carga 6", plan["huella"], [])
        await base.servicio._anotar(c.id, estado="corriendo")
        r = await aparte.correr("prueba", base.servicio.MODULO, base.servicio._entrada(c.id, False),
                                env=base.servicio._env())
        return c.id, r
    corrida, r = asyncio.run(cortado())
    assert r["codigo"] == 137
    assert _informes(base) == antes                         # lo anterior quedó entero
    assert base.q("SELECT estado FROM vip_resumen_corridas WHERE id = $1", corrida)[0]["estado"] == "corriendo"
    # Al arrancar, la revisión la marca cortada y la relanza una vez.
    assert asyncio.run(base.servicio.marcar_cortadas(_despues())) == 1
    assert base.q("SELECT estado, cortes FROM vip_resumen_corridas WHERE id = $1", corrida)[0]["cortes"] == 1
    # La relanza (una vez) y termina bien: marzo cambió, los meses de antes quedan como estaban.
    base.env.clear()
    assert _revisar(base) == "lista"
    ultima = base.q("SELECT estado, cortes, meses FROM vip_resumen_corridas ORDER BY id DESC LIMIT 1")[0]
    assert ultima["estado"] == "lista" and ultima["cortes"] == 1
    assert json.loads(ultima["meses"])[0] == "2026-03"
    despues = _informes(base)
    assert despues["informe:2026-03"] != antes["informe:2026-03"]
    assert despues["informe:2026-02"] == antes["informe:2026-02"]


def test_dos_cortes_seguidos_del_servidor_quedan_fallo(base):
    async def cortadas_dos_veces():
        async with base.servicio._sesion() as db:
            plan = await base.servicio.leer_plan(db)
            c = await base.servicio._nueva(db, "carga", plan["huella"], [], cortes=1)
        await base.servicio._anotar(c.id, estado="corriendo")
        await base.servicio.marcar_cortadas(_despues())
        return c.id
    corrida = asyncio.run(cortadas_dos_veces())
    assert base.q("SELECT cortes FROM vip_resumen_corridas WHERE id = $1", corrida)[0]["cortes"] == 2
    assert _revisar(base) == "fallo"
    assert "dos veces" in base.q("SELECT error FROM vip_resumen_corridas WHERE id = $1", corrida)[0]["error"]
    assert not _informes(base)


def test_si_pasa_su_tope_de_memoria_lo_corta_el_vigilante_y_no_se_reintenta(base):
    # 1 MB: el vigilante lo corta en su primera mirada (en Linux, con datos chicos, el trabajo termina antes de la
    # segunda, a los 0,5 s).
    base.ajustes.VIP_RESUMENES_TOPE_MB = 1
    assert _revisar(base) == "fallo"
    corridas = base.q("SELECT estado, codigo, error FROM vip_resumen_corridas")
    assert len(corridas) == 1 and corridas[0]["codigo"] == 99 and corridas[0]["error"].startswith("memoria")
    # Queda «falló» hasta que cambien los datos o alguien apriete «Rearmar».
    assert _revisar(base) == "fallo" and len(base.q("SELECT id FROM vip_resumen_corridas")) == 1
    assert asyncio.run(_estado(base))["estado"] == "fallo"


def test_un_error_se_reintenta_una_vez_y_si_cambiaron_los_datos_se_vuelve_a_revisar(base, monkeypatch):
    from app.core import aparte

    llamadas = []
    respuestas = [{"ok": False, "codigo": 98, "resultado": None, "segundos": 1},
                  {"ok": False, "codigo": 1, "resultado": None, "segundos": 1},
                  {"ok": False, "codigo": 1, "resultado": None, "segundos": 1}]

    async def correr(nombre, modulo, entrada=None, tope_s=1800, env=None):
        llamadas.append(entrada)
        return respuestas.pop(0)
    monkeypatch.setattr(aparte, "correr", correr)
    assert _revisar(base) == "fallo"
    corridas = base.q("SELECT estado, intento, codigo, error FROM vip_resumen_corridas ORDER BY id")
    # El primer error no queda «falló»: la misma corrida se reintenta (intento 2) y recién ahí falla.
    assert [(c["estado"], c["intento"], c["codigo"]) for c in corridas] == [("cortada", 1, 98), ("fallo", 2, 1)]
    assert len(llamadas) == 3 and llamadas[1]["corrida"] == llamadas[2]["corrida"]


def test_si_algo_se_rompe_en_el_medio_la_corrida_no_queda_colgada(base, monkeypatch):
    """Si no se pudo lanzar el proceso (o la base no contestó), la corrida queda «falló» con el motivo y
    «Rearmar» no queda trabado."""
    from app.core import aparte

    async def no_arranca(*_a, **_k):
        raise OSError("no se pudo lanzar")
    monkeypatch.setattr(aparte, "correr", no_arranca)
    assert _revisar(base) == "fallo"
    c = base.q("SELECT estado, error FROM vip_resumen_corridas")[0]
    assert c["estado"] == "fallo" and "OSError" in c["error"]
    # El error lo ven todos (en Calidad de los datos): no manda a apretar un botón que solo ve quien carga.
    assert "Rearmar" not in c["error"]
    assert "quien carga los archivos" in asyncio.run(_estado(base))["aviso"]

    async def rearmar():
        async with base.servicio._sesion() as db:
            return await base.servicio.rearmar(db, None)
    monkeypatch.setattr(base.servicio, "_revisar_sin_romper", lambda *a, **k: asyncio.sleep(0))
    assert asyncio.run(rearmar()) is not None


def test_una_corrida_colgada_de_antes_no_traba_rearmar(base, monkeypatch):
    async def prueba():
        async with base.servicio._sesion() as db:
            vieja = await base.servicio._nueva(db, "carga", None, [])
            await base.servicio._anotar(vieja.id, estado="corriendo")
            nueva = await base.servicio.rearmar(db, None)
            return vieja.id, nueva
    monkeypatch.setattr(base.servicio, "_revisar_sin_romper", lambda *a, **k: asyncio.sleep(0))
    vieja, nueva = asyncio.run(prueba())
    assert nueva is not None
    assert base.q("SELECT estado FROM vip_resumen_corridas WHERE id = $1", vieja)[0]["estado"] == "cortada"


def _despues():
    """Un arranque «más tarde»: así las corridas de la prueba cuentan como de un proceso anterior."""
    return datetime.now(timezone.utc) + timedelta(minutes=5)


def test_con_la_api_alta_no_se_lanza_y_queda_para_la_proxima_revision(base, monkeypatch):
    from app.core import aparte

    lanzadas = []

    async def correr(*a, **k):
        lanzadas.append(a)
        return {"ok": True, "codigo": 0, "resultado": {"resultado": "lista"}, "segundos": 1}
    monkeypatch.setattr(aparte, "correr", correr)
    monkeypatch.setattr(base.servicio, "API_ALTA_MB", 0)
    monkeypatch.setattr(base.servicio, "ESPERA_API_MAX_S", 0)
    assert _revisar(base) == "pendiente" and not lanzadas
    c = base.q("SELECT estado, cortes, error FROM vip_resumen_corridas")[0]
    assert c["estado"] == "cortada" and c["cortes"] == 0 and c["error"].startswith(base.servicio.API_ALTA)
    assert "revisión de cada hora" in c["error"]
    # La pantalla no dice «unos minutos»: dice que espera a que baje la memoria del servidor. Y no queda «falló»:
    # cada revisión vuelve a probar, y mientras tanto se sigue diciendo lo mismo.
    est = asyncio.run(_estado(base))
    assert est["estado"] == "esperando_memoria" and "baje la memoria del servidor" in est["aviso"]
    assert "unos minutos" not in est["aviso"]
    assert _revisar(base) == "pendiente" and asyncio.run(_estado(base))["estado"] == "esperando_memoria"
    # El umbral se cambia por el entorno (VIP_RESUMENES_API_ALTA_MB, sin tocar el código): la revisión la arma.
    base.ajustes.VIP_RESUMENES_API_ALTA_MB = 10**6
    assert _revisar(base) == "lista" and len(lanzadas) == 1


def test_con_la_base_casi_llena_no_se_guarda_nada(base):
    base.ajustes.BASE_TOPE_MB = 1
    assert _revisar(base) == "fallo"
    c = base.q("SELECT codigo, error FROM vip_resumen_corridas")[0]
    assert c["codigo"] == 97 and "casi llena" in c["error"]
    assert not _informes(base)
