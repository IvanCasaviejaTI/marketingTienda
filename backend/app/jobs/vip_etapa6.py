"""Lo pesado de la etapa 6 de Clientes VIP, en un proceso aparte (app/core/aparte.py), como la etapa 2.

    python -m app.jobs.vip_etapa6   (por la entrada estándar, un JSON)

    {"que": "seleccion" | "loyalty" | "alertas", "tope_mb": 250, "base_tope_mb": 400}

- seleccion (#15): la regla (cargada o deducida), quiénes serían VIP hoy y el control de la caída, con la última carga
  «lista» de la venta de todos los clientes (app/services/vip_etapa6/seleccion.py).
- loyalty (#16): los totales de Loyalty por mes, canje y permanencia y los blobs de cada mes y de cada cliente
  (app/services/vip_etapa6/loyalty.py).
- alertas (30/12/2026): qué clientes están en alerta y por qué, cada uno contra su propia historia, en cada mes cerrado,
  y las categorías de cada uno para la ficha (app/services/vip_etapa6/alertas.py).

La base, por el entorno (DATABASE_URL). Lee con asyncpg, calcula con numpy y guarda TODO en una transacción: en
vip_calculo lo agregado (sin ids) y en vip_por_cliente lo que tiene ids (en el formato de la etapa 3). Termina con:
  0  bien (la última línea de la salida dice cómo le fue y su pico de memoria);
  1  error;
  97 la base está casi llena (no se escribió nada);
  98 cambiaron los datos mientras leía (otra carga terminó): se vuelve a revisar;
  99 pasó su tope de memoria (el vigilante lo corta antes que el sistema).
El registro dice solo cantidades, tiempos y MB: nunca ids ni montos.
"""
from __future__ import annotations

import asyncio
import gzip
import json
import logging
import sys
import time
from datetime import date

from app.core import aparte
from app.jobs.vip_resumenes import CAMBIARON, SIN_LUGAR, SinLugar, _prioridad_baja, _url, _vigilante

log = logging.getLogger("vip_etapa6")


class CambiaronLosDatos(Exception):
    pass


async def _partes(conn, carga: int):
    """Las filas de cada parte, de a una parte por vez (así nunca están todas en objetos de Python a la vez: con
    200.000 clientes serían cientos de MB)."""
    filas = await conn.fetch("SELECT parte FROM vip_carga_partes WHERE carga_id = $1 ORDER BY parte", carga)
    for f in filas:
        datos = await conn.fetchval("SELECT datos FROM vip_carga_partes WHERE carga_id = $1 AND parte = $2", carga, f[0])
        if datos is None:
            raise CambiaronLosDatos("una parte ya no está")
        yield json.loads(gzip.decompress(datos))
        del datos


async def _venta_vip(conn):
    """(ids, mes absoluto, venta) de vip_cliente_mes en arreglos, de a un mes por vez."""
    import numpy as np  # noqa: PLC0415

    ids, meses, ventas = [], [], []
    for (m,) in await conn.fetch("SELECT DISTINCT mes FROM vip_cliente_mes ORDER BY mes"):
        filas = await conn.fetch("SELECT id_cliente, venta FROM vip_cliente_mes WHERE mes = $1", m)
        n = len(filas)
        ids.append(np.fromiter((f[0] for f in filas), np.int64, n))
        ventas.append(np.fromiter((f[1] for f in filas), np.float64, n))
        meses.append(np.full(n, m.year * 12 + m.month - 1, np.int64))
        del filas
    if not ids:
        return np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros(0)
    return np.concatenate(ids), np.concatenate(meses), np.concatenate(ventas)


async def _ultima(conn, tipo: str):
    return await conn.fetchrow("SELECT id, meta FROM vip_cargas_extra WHERE tipo = $1 AND estado = 'lista' "
                               "ORDER BY id DESC LIMIT 1", tipo)


async def _guardar(conn, base_tope_mb: int, calculos: list[tuple], por_cliente: list[tuple], borrar_prefijo: str | None,
                   med: dict) -> None:
    """En una transacción: lo agregado (vip_calculo) y lo que tiene ids (vip_por_cliente), borrando lo anterior de ese
    cálculo (sin `borrar_prefijo`, solo lo que se vuelve a guardar). `calculos`: [(clave, datos gzip, huella)];
    `por_cliente`: [(clave, datos gzip, huella, clientes)]."""
    nuevos = sum(len(x[1]) for x in calculos) + sum(len(x[1]) for x in por_cliente)
    if base_tope_mb > 0:
        tamano = await conn.fetchval("SELECT pg_database_size(current_database())")
        if tamano + 2 * nuevos > base_tope_mb * 1024 * 1024:
            raise SinLugar(f"la base ocupa {tamano / 2**20:.0f} MB y el tope es {base_tope_mb} MB")
    async with conn.transaction():
        if borrar_prefijo is not None:
            await conn.execute("DELETE FROM vip_por_cliente WHERE clave LIKE $1", borrar_prefijo + "%")
        else:
            await conn.execute("DELETE FROM vip_por_cliente WHERE clave = ANY($1)", [x[0] for x in por_cliente])
        for clave, datos, huella, n in por_cliente:
            await conn.execute("INSERT INTO vip_por_cliente (clave, datos, huella, clientes, bytes, created_at) "
                               "VALUES ($1, $2, $3, $4, $5, now())", clave, datos, huella, n, len(datos))
        for clave, datos, huella in calculos:
            await conn.execute(
                "INSERT INTO vip_calculo (clave, datos, huella, version, estado, error, segundos, pico_mb, terminado_at) "
                "VALUES ($1, $2, $3, 1, 'lista', NULL, $4, $5, now()) ON CONFLICT (clave) DO UPDATE SET "
                "datos = EXCLUDED.datos, huella = EXCLUDED.huella, estado = 'lista', error = NULL, "
                "segundos = EXCLUDED.segundos, pico_mb = EXCLUDED.pico_mb, terminado_at = now()",
                clave, datos, huella, med["segundos"](), aparte.pico_mb())


def _gz(datos) -> bytes:
    return gzip.compress(json.dumps(datos, ensure_ascii=False, separators=(",", ":"), default=float).encode("utf-8"),
                         compresslevel=6, mtime=0)


def _lista(ids, que: str, huella: str) -> bytes:
    """Una lista de ids en el formato de la etapa 3 (perfil.py): ordenados, int64."""
    from app.services.vip_resumenes import perfil as pf  # noqa: PLC0415

    return pf.empaquetar({"tipo": "lista", "que": que, "huella": huella, "clientes": len(ids)},
                         [("ids", "q", bytes(memoryview(ids.astype("<i8"))))])


async def _seleccion(conn, entrada: dict, med: dict) -> dict:
    import numpy as np  # noqa: PLC0415

    from app.services.vip_etapa6 import seleccion  # noqa: PLC0415
    from app.services.vip_etapa6.servicio import SQL_HUELLA  # noqa: PLC0415

    huella = (await conn.fetchval(SQL_HUELLA["seleccion"]))[:32]
    carga = await _ultima(conn, "todos")
    if carga is None:
        return {"resultado": "sin_datos"}
    meta = json.loads(carga["meta"]) if isinstance(carga["meta"], str) else (carga["meta"] or {})
    opciones, cierre = meta.get("opciones") or {}, meta.get("cierre") or {}
    trimestres = opciones.get("trimestres") or []
    Q = len(trimestres)
    trozos_i, trozos_v, trozos_m = [], [], []
    async for filas in _partes(conn, carga["id"]):
        n = len(filas)
        trozos_i.append(np.fromiter((f[0] for f in filas), np.int64, n))
        trozos_v.append(np.array([f[1] for f in filas], np.float64).reshape(n, Q))
        trozos_m.append(np.array([f[2] for f in filas], np.int8).reshape(n, Q))
        del filas
    ids = np.concatenate(trozos_i) if trozos_i else np.zeros(0, np.int64)
    V = np.concatenate(trozos_v) if trozos_v else np.zeros((0, Q))
    M = np.concatenate(trozos_m) if trozos_m else np.zeros((0, Q), np.int8)
    del trozos_i, trozos_v, trozos_m
    vip = [r[0] for r in await conn.fetch("SELECT id_cliente FROM vip_clientes")]
    fila_regla = await conn.fetchval("SELECT datos FROM vip_calculo WHERE clave = 'regla:seleccion'")
    regla = json.loads(gzip.decompress(fila_regla)) if fila_regla is not None else None
    t = seleccion.Todos(ids=ids, V=V, M=M, trimestres=trimestres, totales=cierre.get("totales") or [],
                        tope=int(opciones.get("tope") or seleccion.TOPE_POR_DEFECTO),
                        clientes_total=cierre.get("clientes_total"))
    resumen, entran, salen = seleccion.calcular(t, vip, regla)
    resumen["carga"] = carga["id"]
    resumen["calculado"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    log.info("vip_etapa6: selección con %d clientes del resumen y %d trimestres: %d entrarían, %d saldrían",
             len(t.ids), Q, len(entran), len(salen))
    if await conn.fetchval("SELECT max(id) FROM vip_cargas_extra WHERE tipo = 'todos' AND estado = 'lista'") != carga["id"]:
        raise CambiaronLosDatos("terminó otra carga de todos los clientes mientras se calculaba")
    # Si no se pudo calcular (el número de cliente no cruza, la regla no llega), no se guardan listas: unas vacías
    # dirían «0 clientes» (y _guardar borra las de antes). La API contesta el «Acá va» del resumen.
    listas = [] if resumen.get("aca_va") else [
        ("seleccion:entran", _lista(entran, "entran", huella), huella, len(entran)),
        ("seleccion:salen", _lista(salen, "salen", huella), huella, len(salen))]
    await _guardar(conn, int(entrada.get("base_tope_mb") or 0), [("seleccion", _gz(resumen), huella)], listas,
                   "seleccion:", med)
    return {"resultado": "lista", "clientes": int(len(t.ids)), "entran": int(len(entran)), "salen": int(len(salen))}


def _blob_loyalty(clave: str, ids, cols: dict, huella: str, extra: dict | None = None) -> bytes:
    """Un blob de Loyalty en el formato de la etapa 3: los ids ordenados y, de cada uno, sus puntos y canjes."""
    from app.services.vip_resumenes import perfil as pf  # noqa: PLC0415

    columnas = [("ids", "q", bytes(memoryview(ids.astype("<i8"))))]
    for nombre in ("ganados", "canjeados", "canjes", "ultimo_canje"):
        if nombre in cols:
            columnas.append((nombre, "q", bytes(memoryview(cols[nombre].round().astype("<i8")))))
    return pf.empaquetar({"tipo": "loyalty", "clave": clave, "huella": huella, "clientes": int(len(ids)),
                          **(extra or {})}, columnas)


async def _loyalty(conn, entrada: dict, med: dict) -> dict:
    from app.services.vip_etapa6 import loyalty  # noqa: PLC0415
    from app.services.vip_etapa6.servicio import SQL_HUELLA  # noqa: PLC0415

    huella = (await conn.fetchval(SQL_HUELLA["loyalty"]))[:32]
    carga = await _ultima(conn, "loyalty")
    if carga is None:
        return {"resultado": "sin_datos"}
    # La historia: de cada mes, la carga más nueva que lo trae (Fidelidad puede subir un archivo por mes). Las cargas,
    # de la más nueva a la más vieja; de cada una, solo los meses que ninguna más nueva trajo.
    trozos, cubiertos = [], set()
    for c in await conn.fetch("SELECT id, meta FROM vip_cargas_extra WHERE tipo = 'loyalty' AND estado = 'lista' "
                              "ORDER BY id DESC"):
        meta = json.loads(c["meta"]) if isinstance(c["meta"], str) else (c["meta"] or {})
        meses = {loyalty.mes_abs(m) for m in ((meta.get("opciones") or {}).get("meses") or [])}
        propios = meses - cubiertos
        if c["id"] != carga["id"] and not propios:
            continue
        async for filas in _partes(conn, c["id"]):
            t_ = loyalty.arreglos(filas)
            trozos.append(loyalty.de_esos_meses(t_, propios) if meses else t_)
            del filas, t_
        cubiertos |= meses
    d = loyalty.Datos.de_arreglos(trozos, *(await _venta_vip(conn)))
    d.meses_cargados = cubiertos or None
    del trozos
    resumen = loyalty.calcular(d)
    resumen["carga"] = carga["id"]
    resumen["calculado"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    por_cliente = []
    if not resumen.get("aca_va"):
        meses, cli = loyalty.blobs(d, loyalty.mes_abs(resumen["T"]))
        for clave, ids, cols in meses:
            por_cliente.append((clave, _blob_loyalty(clave, ids, cols, huella), huella, int(len(ids))))
        por_cliente.append((cli["clave"], _blob_loyalty(cli["clave"], cli["ids"], cli["cols"], huella,
                                                        {"desde": cli["desde"], "hasta": cli["hasta"]}),
                            huella, int(len(cli["ids"]))))
    log.info("vip_etapa6: Loyalty con %d filas: %d blobs", len(d.l_id), len(por_cliente))
    if await conn.fetchval("SELECT max(id) FROM vip_cargas_extra WHERE tipo = 'loyalty' AND estado = 'lista'") != carga["id"]:
        raise CambiaronLosDatos("terminó otra carga de Loyalty mientras se calculaba")
    await _guardar(conn, int(entrada.get("base_tope_mb") or 0), [("loyalty", _gz(resumen), huella)], por_cliente,
                   "loyalty:", med)
    return {"resultado": "lista", "filas": int(len(d.l_id)), "blobs": len(por_cliente)}


async def _detalle(conn, dn: dict, indice: dict, tabla: str, columnas: dict[str, str], base: int, dics: dict):
    """Las filas del detalle (vip_detalle) de cada carga que manda en algún mes, de a una parte: (carga, columnas)."""
    from app.services.vip_resumenes import lector  # noqa: PLC0415

    cache: dict = {}
    for carga in sorted(set(dn[tabla].values())):
        nombres: list[str] = []
        for f in await conn.fetch("SELECT id FROM vip_detalle WHERE carga_id = $1 AND nombre = $2 ORDER BY parte",
                                  carga, tabla):
            datos = await conn.fetchval("SELECT datos FROM vip_detalle WHERE id = $1", f[0])
            if datos is None:
                raise CambiaronLosDatos("una parte del detalle ya no está")
            crudo = lector.descomprimir(datos)
            primera = not nombres
            nombres = nombres or lector.cabecera(crudo)
            yield carga, lector.leer_parte(crudo, primera, nombres, columnas, dics, base, cache)
            del datos, crudo


def _tabla_de_nombres(dic: dict[bytes, int], unicos: dict[str, int], nombres: list[str]):
    """El código de cada texto leído → el de su nombre, juntando los que son el mismo escrito distinto (reglas.clave)."""
    import numpy as np  # noqa: PLC0415

    from app.services.clientes_vip_reglas import clave  # noqa: PLC0415

    salida = np.zeros(max(len(dic), 1), np.int32)
    for texto, i in dic.items():
        t = " ".join(texto.decode("utf-8", "replace").split())
        k = clave(t)
        if k not in unicos:
            unicos[k] = len(nombres)
            nombres.append(t or "Sin categoría")
        salida[i] = unicos[k]
    return salida


CLIENTES_POR_BLOQUE = 1_500


async def _meses_a_medias(conn) -> list[int]:
    """Los meses (año*12 + mes − 1) cuyo último archivo se cargó antes de que el mes terminara: la misma regla con la que no
    se mide una acción (clientes_vip_reglas.carga_a_medias). Si alguno se está subiendo o se cortó a la mitad, mezcla dos
    archivos: no se calcula nada y queda lo de antes."""
    from app.services.clientes_vip_reglas import carga_a_medias  # noqa: PLC0415
    from app.services.vip_resumenes import plan as pl  # noqa: PLC0415

    filas = await conn.fetch("SELECT id, meses, estado, terminada_at FROM vip_cargas ORDER BY id")
    terminada = {f["id"]: f["terminada_at"] for f in filas}
    ultima = {}
    for c in pl.cargas_de([(f["id"], f["meses"], f["estado"]) for f in filas]):
        for m in c.meses:
            ultima[pl.mes_abs(m)] = c
    salida = []
    for a, c in ultima.items():
        x = carga_a_medias(date(a // 12, a % 12 + 1, 1), c.estado, terminada[c.id])
        if x is not None and x["motivo"] == "cargando":
            raise CambiaronLosDatos("hay un archivo a medio subir: se calcula cuando termine")
        if x is not None:
            salida.append(a)
    return salida


async def _entrada_de_alertas(conn):
    """Lo que hace falta para las alertas (alertas.Entrada), o None si no hay nada cargado."""
    import numpy as np  # noqa: PLC0415

    from app.services.vip_etapa6 import alertas  # noqa: PLC0415
    from app.services.vip_resumenes import plan as pl  # noqa: PLC0415

    meses = [f[0] for f in await conn.fetch("SELECT DISTINCT mes FROM vip_cliente_mes ORDER BY mes")]
    if not meses:
        return None
    absolutos = [m.year * 12 + m.month - 1 for m in meses]
    base, M = absolutos[0], absolutos[-1] - absolutos[0] + 1
    if M > 64:                                  # más de 5 años: los últimos 64 meses (los bits de cada subcategoría)
        base, M = absolutos[-1] - 63, 64
    ids = np.array([f[0] for f in await conn.fetch("SELECT DISTINCT id_cliente FROM vip_cliente_mes ORDER BY 1")], np.int64)
    hay = np.zeros(M, bool)
    V, D = np.zeros((len(ids), M), np.int64), np.zeros((len(ids), M), np.int16)
    for m, a in zip(meses, absolutos):
        if a < base:
            continue
        filas = await conn.fetch("SELECT id_cliente, venta, dias FROM vip_cliente_mes WHERE mes = $1", m)
        i = np.searchsorted(ids, np.fromiter((f[0] for f in filas), np.int64, len(filas)))
        # Un mes en negativo (devolvió más de lo que compró) es un mes sin compras.
        V[i, a - base] = np.maximum(np.fromiter((f[1] for f in filas), np.int64, len(filas)), 0)
        D[i, a - base] = np.fromiter((f[2] or 0 for f in filas), np.int64, len(filas))
        hay[a - base] = True
        del filas
    de_hoy = await conn.fetchval("SELECT extract(year FROM h)::int * 12 + extract(month FROM h)::int - 1 "
                                 "FROM (SELECT now() AT TIME ZONE 'America/Montevideo' AS h) x")
    cerrados = max(0, min(M, de_hoy - base))
    # Un mes cargado a medias no es un mes cerrado: compararía medio mes contra uno entero y todos parecerían caer. Si es el
    # último, cuenta como el mes abierto (sus compras sirven para salir de la alerta, no para entrar); si es uno de antes,
    # como si no estuviera, hasta que se cargue entero.
    for a in await _meses_a_medias(conn):
        if base <= a < base + M:
            if a == base + M - 1:
                cerrados = min(cerrados, a - base)
            else:
                hay[a - base] = False

    cargas = pl.cargas_de(await conn.fetch("SELECT id, meses, estado FROM vip_cargas"))
    indice = {(c, n): (int(p), int(x)) for c, n, p, x in await conn.fetch(
        "SELECT carga_id, nombre, count(*), max(id) FROM vip_detalle GROUP BY carga_id, nombre")}
    dn = pl.duenos(cargas, indice)
    unicos: dict[str, int] = {}
    nombres: list[str] = []

    def de_los_ids(dic):
        """El código de cada id leído → su posición (−1: no está)."""
        x = np.fromiter((int(t) if t.strip().isdigit() else -1 for t in dic), np.int64, len(dic))
        i = np.minimum(np.searchsorted(ids, x), len(ids) - 1)
        return np.where(ids[i] == x, i, -1) if len(x) else np.zeros(1, np.int64)

    dics: dict[str, dict] = {"id_cliente": {}, "mes": {}, "categoria": {}}
    C = np.zeros((len(ids), 0, M), np.int32)
    async for carga, x in _detalle(conn, dn, indice, pl.CMC, {"id_cliente": "texto", "mes": "texto", "categoria": "texto",
                                                              "venta": "entero"}, base, dics):
        cli = de_los_ids(dics["id_cliente"])[x["id_cliente"]]
        cat = _tabla_de_nombres(dics["categoria"], unicos, nombres)[x["categoria"]]
        t_mes = np.full(max(len(dics["mes"]), 1), -1, np.int64)
        for texto, i in dics["mes"].items():
            # De cada mes, solo la carga que manda en ese mes.
            if len(texto) == 7 and dn[pl.CMC].get(pl.mes_abs(texto.decode())) == carga:
                t_mes[i] = pl.mes_abs(texto.decode()) - base
        mes = t_mes[x["mes"]]
        if len(nombres) > C.shape[1]:
            C = np.concatenate([C, np.zeros((len(ids), len(nombres) - C.shape[1], M), np.int32)], axis=1)
        bien = (cli >= 0) & (mes >= 0) & (mes < M)
        np.add.at(C, (cli[bien], cat[bien], mes[bien]), np.clip(x["venta"][bien], -2**30, 2**30))
        del x, cli, cat, mes, bien
    np.maximum(C, 0, out=C)

    dics = {"id_cliente": {}, "categoria": {}, "subcategoria": {}}
    subs: dict[tuple[int, str], int] = {}
    lista_subs: list[tuple[str, int]] = []
    trozos = []
    async for carga, x in _detalle(conn, dn, indice, pl.CS, {"id_cliente": "texto", "categoria": "texto",
                                                             "subcategoria": "texto", "meses": "meses", "venta": "entero"},
                                   base, dics):
        from app.services.clientes_vip_reglas import clave  # noqa: PLC0415

        mascara = sum(1 << (m - base) for m, c in dn[pl.CS].items() if c == carga and 0 <= m - base < 64)
        cli = de_los_ids(dics["id_cliente"])[x["id_cliente"]]
        cat = _tabla_de_nombres(dics["categoria"], unicos, nombres)[x["categoria"]]
        par = cat.astype(np.int64) * max(len(dics["subcategoria"]), 1) + x["subcategoria"]
        textos = list(dics["subcategoria"])
        u, inv = np.unique(par, return_inverse=True)
        tabla = np.empty(len(u), np.int32)
        for j, p in enumerate(u.tolist()):
            k, s = divmod(p, max(len(textos), 1))
            nombre = " ".join(textos[s].decode("utf-8", "replace").split())
            llave = (k, clave(nombre))
            if llave not in subs:
                subs[llave] = len(lista_subs)
                lista_subs.append((nombre, k))
            tabla[j] = subs[llave]
        bits = x["meses"] & np.uint64(mascara)
        todos = np.bitwise_count(x["meses"]).astype(np.int64)
        bien = (cli >= 0) & (bits > 0)
        # La venta de la carga, solo por los meses que manda.
        parte = (x["venta"] * np.bitwise_count(bits) / np.maximum(todos, 1)).astype(np.float32)
        trozos.append((cli[bien].astype(np.int32), tabla[inv.ravel()][bien], bits[bien], parte[bien]))
        del x, cli, cat, par, inv, bits, bien, parte
    sub = {}
    if trozos:
        # De a una columna y soltando cada trozo: con casi 2 millones de filas, juntar las cuatro a la vez pasaba el tope.
        columnas = [list(t) for t in trozos]
        del trozos

        def juntar(j: int):
            y = np.concatenate([t[j] for t in columnas])
            for t in columnas:
                t[j] = None
            return y
        cli, sid, bits, venta = juntar(0), juntar(1), juntar(2), juntar(3)
        # Lo mismo en dos cargas (o escrito de dos formas), una sola fila. De a un bloque de clientes: ordenar todo junto
        # llevaba más memoria que los datos.
        listas = []
        for a in range(0, len(ids), CLIENTES_POR_BLOQUE):
            i = np.flatnonzero((cli >= a) & (cli < a + CLIENTES_POR_BLOQUE))
            if not len(i):
                continue
            llave = cli[i].astype(np.int64) * max(len(lista_subs), 1) + sid[i]
            o = np.argsort(llave, kind="stable")
            llave, i = llave[o], i[o]
            corte = np.flatnonzero(np.concatenate([[True], np.diff(llave) != 0]))
            b = np.bitwise_or.reduceat(bits[i], corte)
            v = np.add.reduceat(venta[i], corte) / np.maximum(np.bitwise_count(b), 1)
            listas.append((cli[i][corte], sid[i][corte], b, v.astype(np.float32)))
        del cli, sid, bits, venta
        if listas:
            sub = {**{c: np.concatenate([t[j] for t in listas]) for j, c in
                      enumerate(("sub_cli", "sub_id", "sub_bits", "sub_venta"))}, "subcategorias": lista_subs}
        del listas
    if len(nombres) > C.shape[1]:
        C = np.concatenate([C, np.zeros((len(ids), len(nombres) - C.shape[1], M), np.int32)], axis=1)
    suc = dict(await conn.fetch("SELECT id_cliente, sucursal FROM vip_clientes WHERE sucursal IS NOT NULL"))
    sucursales = sorted(set(suc.values()))
    donde = {s: i for i, s in enumerate(sucursales)}
    return alertas.Entrada(
        ids=ids, base=base, hay=hay, V=V, D=D, C=C, categorias=nombres, cerrados=cerrados,
        sucursal=np.fromiter((donde.get(suc.get(int(i)), -1) for i in ids), np.int32, len(ids)), sucursales=sucursales, **sub)


async def _alertas(conn, entrada: dict, med: dict) -> dict:
    from app.services.vip_etapa6 import alertas  # noqa: PLC0415
    from app.services.vip_etapa6.servicio import SQL_HUELLA  # noqa: PLC0415

    huella = (await conn.fetchval(SQL_HUELLA["alertas"]))[:32]
    e = await _entrada_de_alertas(conn)
    if e is None:
        return {"resultado": "sin_datos"}
    resumen, blobs = alertas.calcular(e)
    # Los meses ya guardados de antes de lo que hay cargado hoy se quedan como estaban (30/12/2026: «lo guardado no se
    # pierde»): si un día se carga solo lo nuevo, la historia sigue.
    antes = await conn.fetchval("SELECT datos FROM vip_calculo WHERE clave = 'alertas'")
    if antes is not None:
        guardados = json.loads(gzip.decompress(antes)).get("meses") or []
        desde = resumen["meses"][0]["mes"] if resumen.get("meses") else "9999-99"
        resumen["meses"] = [m for m in guardados if m["mes"] < desde] + (resumen.get("meses") or [])
    resumen["calculado"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    # Otra carga terminó mientras se leía: lo leído mezcla las dos.
    if (await conn.fetchval(SQL_HUELLA["alertas"]))[:32] != huella:
        raise CambiaronLosDatos("cambiaron los datos de los clientes mientras se calculaban las alertas")
    log.info("vip_etapa6: alertas de %d clientes en %d meses", len(e.ids), len(resumen.get("meses") or []))
    await _guardar(conn, int(entrada.get("base_tope_mb") or 0), [("alertas", _gz(resumen), huella)],
                   [(k, b, huella, n) for k, b, n in blobs], None, med)
    return {"resultado": "lista", "clientes": int(len(e.ids)), "blobs": len(blobs)}


async def _hacer(entrada: dict) -> dict:
    import asyncpg  # noqa: PLC0415

    t0 = time.perf_counter()
    med = {"segundos": lambda: round(time.perf_counter() - t0, 2)}
    conn = await asyncpg.connect(_url(), statement_cache_size=0)
    try:
        que = entrada.get("que")
        if que == "seleccion":
            r = await _seleccion(conn, entrada, med)
        elif que == "loyalty":
            r = await _loyalty(conn, entrada, med)
        elif que == "alertas":
            r = await _alertas(conn, entrada, med)
        else:
            raise ValueError("«que» va seleccion, loyalty o alertas")
        return {**r, "segundos": med["segundos"](), "cpu_s": round(time.process_time(), 2)}
    finally:
        await conn.close()


def main() -> int:
    aparte.preparar_registro("etapa 6 de Clientes VIP")
    _prioridad_baja()
    try:
        entrada = aparte.leer_entrada()
    except Exception:  # noqa: BLE001
        log.exception("vip_etapa6: la entrada no se pudo leer")
        return 1
    _vigilante(float(entrada.get("tope_mb") or 250))
    try:
        resultado = asyncio.run(_hacer(entrada))
    except CambiaronLosDatos as exc:
        log.warning("vip_etapa6: cambiaron los datos mientras leía (%s): se vuelve a revisar", exc)
        return CAMBIARON
    except SinLugar as exc:
        log.error("vip_etapa6: no se guardó nada: %s (BASE_TOPE_MB)", exc)
        return SIN_LUGAR
    except Exception:  # noqa: BLE001
        log.exception("vip_etapa6: el trabajo no terminó")
        return 1
    aparte.responder({"ok": True, **resultado})
    return 0


if __name__ == "__main__":
    sys.exit(main())
