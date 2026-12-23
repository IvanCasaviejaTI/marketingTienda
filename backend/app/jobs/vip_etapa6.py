"""Lo pesado de la etapa 6 de Clientes VIP, en un proceso aparte (app/core/aparte.py), como la etapa 2.

    python -m app.jobs.vip_etapa6   (por la entrada estándar, un JSON)

    {"que": "seleccion" | "loyalty", "tope_mb": 250, "base_tope_mb": 400}

- seleccion (#15): la regla (cargada o deducida), quiénes serían VIP hoy y el control de la caída, con la última carga
  «lista» de la venta de todos los clientes (app/services/vip_etapa6/seleccion.py).
- loyalty (#16): los totales de Loyalty por mes, canje y permanencia y los blobs de cada mes y de cada cliente
  (app/services/vip_etapa6/loyalty.py).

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


async def _guardar(conn, base_tope_mb: int, calculos: list[tuple], por_cliente: list[tuple], borrar_prefijo: str,
                   med: dict) -> None:
    """En una transacción: lo agregado (vip_calculo) y lo que tiene ids (vip_por_cliente), borrando lo anterior de ese
    cálculo. `calculos`: [(clave, datos gzip, huella)]; `por_cliente`: [(clave, datos gzip, huella, clientes)]."""
    nuevos = sum(len(x[1]) for x in calculos) + sum(len(x[1]) for x in por_cliente)
    if base_tope_mb > 0:
        tamano = await conn.fetchval("SELECT pg_database_size(current_database())")
        if tamano + 2 * nuevos > base_tope_mb * 1024 * 1024:
            raise SinLugar(f"la base ocupa {tamano / 2**20:.0f} MB y el tope es {base_tope_mb} MB")
    async with conn.transaction():
        await conn.execute("DELETE FROM vip_por_cliente WHERE clave LIKE $1", borrar_prefijo + "%")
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
        else:
            raise ValueError("«que» va seleccion o loyalty")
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
