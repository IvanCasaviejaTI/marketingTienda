"""Los resúmenes de la etapa 2 de Clientes VIP, en un proceso aparte (app/core/aparte.py).

Lo lanza app/services/vip_resumenes/servicio.py después de cada carga, en la revisión de cada hora y con
«Rearmar». Al terminar, el proceso le devuelve al sistema toda la memoria que usó.

    python -m app.jobs.vip_resumenes   (por la entrada estándar, un JSON)

    {"corrida": 7, "forzar": false, "tope_mb": 250, "base_tope_mb": 400, "excluidos": []}

La base, por el entorno (DATABASE_URL; nunca por la entrada ni por la salida). Para no sumar memoria, no
importa la configuración, SQLAlchemy ni app.services.clientes_vip: solo numpy, asyncpg y lo puro.

Lee el detalle de a una parte, cada una en su propia sentencia (no frena la compactación de vip_detalle),
arma los meses que cambiaron y guarda todo en UNA transacción: hasta el commit, la pantalla ve lo anterior
entero. Desde la etapa 3, también el cubo de cada mes (vip_resumen, «cubo:AAAA-MM») y el perfil de cada cliente
(vip_cliente_perfil, una fila por mes: con ids, por eso en su propia tabla). Desde la etapa 5, los estados mes a mes,
los días, el margen por artículo y las oportunidades de cada mes («estados:», «dias:», «margen:» y «oportunidades:»,
agregados) y lo que se le puede ofrecer a cada cliente del último mes (vip_cliente_oportunidad: con ids, en su propia
tabla; quedan el último mes y los 2 anteriores). Termina con:
  0  bien (la última línea de la salida dice cómo le fue y su pico de memoria);
  1  error;
  97 la base está casi llena (no se escribió nada);
  98 cambiaron los datos mientras leía (otra carga tapó lo que leía): se vuelve a revisar;
  99 pasó su tope de memoria (el vigilante lo corta antes que el sistema).
El registro dice solo cantidades, tiempos y MB: nunca ids ni montos.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path

from app.core import aparte, memoria

log = logging.getLogger("vip_resumenes")

NOMBRE = "los resúmenes de Clientes VIP"
SIN_LUGAR, CAMBIARON, MEMORIA = 97, 98, 99
CORRIDAS_QUE_QUEDAN = 100


class SinLugar(Exception):
    pass


def _prioridad_baja() -> None:
    """La API va primero: si falta CPU o memoria, el sistema corta primero este trabajo, no la API."""
    if hasattr(os, "nice"):
        try:
            os.nice(10)
        except OSError:
            pass
    try:
        Path("/proc/self/oom_score_adj").write_text("1000")
    except OSError:
        pass


def _vigilante(tope_mb: float) -> None:
    """Mira la memoria cada medio segundo; si pasa el tope, lo anota y termina con 99 (la API sigue)."""
    def mirar():
        while True:
            mb = memoria.memoria_mb()
            if mb is not None and mb > tope_mb:
                log.error("vip_resumenes: pasó su tope de memoria (%.0f MB, tope %.0f MB): se corta", mb, tope_mb)
                logging.shutdown()
                os._exit(MEMORIA)
            time.sleep(0.5)
    threading.Thread(target=mirar, name="vigilante", daemon=True).start()


def _url() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError("falta DATABASE_URL en el entorno")
    for prefijo in ("postgresql+asyncpg://", "postgres+asyncpg://", "postgres://"):
        if url.startswith(prefijo):
            return "postgresql://" + url[len(prefijo):]
    return url


def _float(x) -> float | None:
    return None if x is None else float(x)


def _fecha(a: int) -> date:
    return date(a // 12, a % 12 + 1, 1)


def _abs(d: date) -> int:
    return d.year * 12 + d.month - 1


class FuenteAsyncpg:
    """Lo que el cálculo lee de la base: cada parte en su propia sentencia, sin transacción explícita."""

    def __init__(self, conn):
        self.conn = conn
        self._tablas: dict[str, bool] = {}

    async def _hay(self, tabla: str) -> bool:
        """Si la tabla existe (las de la 0130 pueden no estar todavía si la migración corre con el servidor atendiendo)."""
        if tabla not in self._tablas:
            self._tablas[tabla] = bool(await self.conn.fetchval("SELECT to_regclass($1) IS NOT NULL", tabla))
        return self._tablas[tabla]

    # La etapa 5.
    async def dias(self, desde: date, hasta: date):
        """(fecha, venta, margen, compras, clientes) de cada día de [desde, hasta)."""
        filas = await self.conn.fetch("SELECT fecha, venta, margen, tickets, clientes FROM vip_dia WHERE fecha >= $1 "
                                      "AND fecha < $2 ORDER BY fecha", desde, hasta)
        return [(f[0], int(f[1]), int(f[2]), int(f[3]), int(f[4])) for f in filas]

    async def dias_canal(self, desde: date, hasta: date):
        """(fecha, canal, venta, margen, compras) de cada día y canal de [desde, hasta)."""
        if not await self._hay("vip_dia_canal"):
            return []
        filas = await self.conn.fetch("SELECT fecha, canal, venta, margen, tickets FROM vip_dia_canal WHERE fecha >= $1 "
                                      "AND fecha < $2 ORDER BY fecha, canal", desde, hasta)
        return [(f[0], f[1], int(f[2]), int(f[3]), int(f[4])) for f in filas]

    async def canal_por_mes(self, meses):
        """mes → canal → (venta, margen, compras, clientes), de vip_mes_dimension."""
        filas = await self.conn.fetch("SELECT mes, valor, venta, margen, tickets, clientes FROM vip_mes_dimension "
                                      "WHERE dimension = 'canal' AND mes = ANY($1::date[])", [_fecha(a) for a in meses])
        salida: dict[int, dict[str, tuple]] = {}
        for m, v, ve, mg, tk, cl in filas:
            salida.setdefault(_abs(m), {})[v] = (int(ve), int(mg), int(tk), int(cl))
        return salida

    async def margen_por_mes(self, meses):
        """mes → (venta, margen) del mes, de los totales por categoría (para ver si el margen por artículo suma eso)."""
        filas = await self.conn.fetch("SELECT mes, sum(venta), sum(margen) FROM vip_mes_dimension WHERE dimension = "
                                      "'categoria' AND mes = ANY($1::date[]) GROUP BY mes", [_fecha(a) for a in meses])
        return {_abs(m): (int(v or 0), int(mg or 0)) for m, v, mg in filas}

    async def perfiles(self, meses):
        """mes → el perfil guardado de ese mes (para los estados de los meses que no se rearman)."""
        filas = await self.conn.fetch("SELECT mes, datos FROM vip_cliente_perfil WHERE mes = ANY($1::date[])",
                                      [_fecha(a) for a in meses])
        return {_abs(m): bytes(d) for m, d in filas}

    async def costos(self, mes: int, carga: int):
        """El costo por artículo de un mes, de una carga: sus tandas en orden (cada una, gzip de «sku;costo_unitario»)."""
        if not await self._hay("vip_costo_mes"):
            return None
        filas = await self.conn.fetch("SELECT datos FROM vip_costo_mes WHERE mes = $1 AND carga_id = $2 ORDER BY parte",
                                      _fecha(mes), carga)
        return [bytes(f[0]) for f in filas]

    async def partes(self, carga: int, nombre: str):
        filas = await self.conn.fetch("SELECT id, parte, filas FROM vip_detalle WHERE carga_id = $1 AND nombre = $2 "
                                      "ORDER BY parte", carga, nombre)
        return [(f[0], f[1], f[2] or 0) for f in filas]

    async def datos(self, id_parte: int):
        return await self.conn.fetchval("SELECT datos FROM vip_detalle WHERE id = $1", id_parte)

    async def cliente_mes(self, mes: date):
        """(ids, venta, compras, venta online, sucursal) de cada cliente en el mes (la venta online y la sucursal,
        para el perfil de la etapa 3)."""
        filas = await self.conn.fetch("SELECT id_cliente, venta, tickets, venta_ecommerce, sucursal FROM vip_cliente_mes "
                                      "WHERE mes = $1", mes)
        return ([f[0] for f in filas], [f[1] for f in filas], [f[2] for f in filas], [f[3] for f in filas],
                [f[4] for f in filas])

    async def clientes_de_antes(self, mes: date):
        """Los clientes con alguna fila en vip_cliente_mes de antes de `mes` (lo que la corrida no lee): solo sus
        números. Están en la lista de clientes aunque hayan dejado de comprar (28/12/2026), así que el perfil de cada
        mes los cuenta. Una consulta chica (unos miles de números)."""
        filas = await self.conn.fetch("SELECT DISTINCT id_cliente FROM vip_cliente_mes WHERE mes < $1", mes)
        return [f[0] for f in filas]

    async def totales_por_mes(self, excluidos=()):
        filas = await self.conn.fetch("SELECT mes, sum(venta) FROM vip_cliente_mes WHERE NOT (id_cliente = ANY($1::bigint[])) "
                                      "GROUP BY mes", list(excluidos))
        return {_abs(m): int(v or 0) for m, v in filas}

    async def dimension_categoria(self, meses):
        filas = await self.conn.fetch("SELECT mes, valor, venta FROM vip_mes_dimension WHERE dimension = 'categoria' "
                                      "AND mes = ANY($1::date[])", [_fecha(a) for a in meses])
        salida: dict[int, dict[str, int]] = {}
        for m, v, x in filas:
            salida.setdefault(_abs(m), {})[v] = int(x or 0)
        return salida

    async def primer_mes(self):
        m = await self.conn.fetchval("SELECT min(mes) FROM vip_cliente_mes")
        return None if m is None else _abs(m)

    async def marca_propia(self) -> dict[str, bool]:
        """El catálogo de marca propia (etapa 6, #16): sku → si es de marca propia. Sin la tabla, nada."""
        try:
            filas = await self.conn.fetch("SELECT sku, marca_propia FROM vip_articulo_marca")
        except Exception:  # noqa: BLE001  (la 0131 todavía no corrió)
            return {}
        return {f[0]: bool(f[1]) for f in filas}

    async def personas(self):
        """(ids, sexo, año de nacimiento) de cada cliente con algún dato (etapa 6). Sin la tabla, nada."""
        try:
            filas = await self.conn.fetch("SELECT id_cliente, coalesce(sexo, 0), coalesce(anio_nacimiento, 0) "
                                          "FROM vip_cliente_persona ORDER BY id_cliente")
        except Exception:  # noqa: BLE001  (la 0131 todavía no corrió)
            return [], [], []
        return [f[0] for f in filas], [f[1] for f in filas], [f[2] for f in filas]


async def huellas_extra(conn) -> list:
    """Lo mismo que servicio.huellas_extra (la huella de los datos de persona de la etapa 6), con asyncpg. Sin la tabla
    (la 0131 todavía no corrió), nada."""
    from app.services.vip_resumenes import plan as pl  # noqa: PLC0415

    extra = []
    for nombre, sql in (("persona", pl.SQL_HUELLA_PERSONA), ("marca_propia", pl.SQL_HUELLA_MARCA)):
        try:
            n, h = await conn.fetchrow(sql)
        except Exception:  # noqa: BLE001  (la tabla todavía no está)
            continue
        if n:
            extra.append([nombre, h])
    return extra


async def leer_plan(conn, excluidos, forzar: bool) -> dict:
    from app.services.vip_resumenes import plan as pl  # noqa: PLC0415

    cargas = pl.cargas_de(await conn.fetch("SELECT id, meses, estado FROM vip_cargas"))
    indice = {(c, n): (int(p), int(m)) for c, n, p, m in await conn.fetch(
        "SELECT carga_id, nombre, count(*), max(id) FROM vip_detalle GROUP BY carga_id, nombre")}
    guardadas = {_abs(m): h for m, h in await conn.fetch("SELECT mes, huella FROM vip_resumen WHERE bloque = 'informe'")}
    costos = {}
    if await conn.fetchval("SELECT to_regclass('vip_costo_mes') IS NOT NULL"):
        costos = {_abs(m): int(c) for m, c in await conn.fetch(pl.SQL_COSTOS)}
    return pl.armar_plan(cargas, indice, guardadas, excluidos, forzar, costos=costos, extra=await huellas_extra(conn))


# Los bloques que van por mes y se rehacen solo en los meses rearmados (el resto se rehace en cada corrida). Desde la
# etapa 5, también los estados, los días, el margen y las oportunidades de cada mes.
BLOQUES_POR_MES = ("informe", "cubo", "estados", "dias", "margen", "oportunidades")
POR_MES = "(" + ", ".join("'" + b + "'" for b in BLOQUES_POR_MES) + ")"
# Las oportunidades se arman solo para el último mes: las de los 2 anteriores no se rehacen en un rearmado, así que
# se borran aparte (solo si su mes cambió: ver borrar_meses).
SIN_OPORTUNIDADES = "(" + ", ".join("'" + b + "'" for b in BLOQUES_POR_MES if b != "oportunidades") + ")"


async def _hay_oportunidades(conn) -> bool:
    return bool(await conn.fetchval("SELECT to_regclass('vip_cliente_oportunidad') IS NOT NULL"))


async def borrar_meses(conn, meses: list[date], conservar: dict[date, str] | None = None) -> None:
    """Lo de esos meses: el informe, el cubo, el perfil de cada cliente (etapa 3), los bloques de la etapa 5 y lo que
    se le puede ofrecer a cada cliente (vip_cliente_oportunidad). `conservar`: mes → su huella propia (plan.huella_propia):
    las oportunidades de esos meses (el bloque y las de cada cliente) se quedan si son de esa misma huella. Se arman
    solo cuando el mes es el último cargado: un rearmado entero (las reglas de siempre, una carga de costos o la recarga
    de otro mes) no las vuelve a armar, así que si el mes no cambió no se tocan."""
    conservar = conservar or {}
    c_meses, c_huellas = list(conservar), [conservar[m] for m in conservar]
    await conn.execute(f"DELETE FROM vip_resumen WHERE bloque IN {SIN_OPORTUNIDADES} AND mes = ANY($1::date[])", meses)
    await conn.execute("DELETE FROM vip_resumen WHERE bloque = 'oportunidades' AND mes = ANY($1::date[]) AND (mes, huella) "
                       "NOT IN (SELECT * FROM unnest($2::date[], $3::text[]))", meses, c_meses, c_huellas)
    await conn.execute("DELETE FROM vip_cliente_perfil WHERE mes = ANY($1::date[])", meses)
    if await _hay_oportunidades(conn):
        await conn.execute("DELETE FROM vip_cliente_oportunidad WHERE mes = ANY($1::date[]) AND (mes, huella) NOT IN "
                           "(SELECT * FROM unnest($2::date[], $3::text[]))", meses, c_meses, c_huellas)


async def guardar(conn, plan: dict, filas: list, corrida: int | None, base_tope_mb: int, resumen: dict,
                  med, perfiles: list | None = None, oportunidades: list | None = None) -> None:
    """Todo en una transacción: los informes, los cubos y los perfiles de los meses rearmados, los cortes, el
    catálogo, el diccionario y la calidad (que se rehacen siempre), lo de la etapa 5 (los bloques de cada mes y las
    oportunidades de cada cliente del último mes; quedan las de los últimos reglas.MESES_OPORTUNIDAD meses) y la
    corrida «lista»."""
    from app.services.vip_resumenes import reglas  # noqa: PLC0415

    perfiles = perfiles or []
    oportunidades = oportunidades or []
    nuevos = sum(len(f[3]) for f in filas) + sum(len(x[1]) for x in perfiles) + sum(len(x[1]) for x in oportunidades)
    if base_tope_mb > 0:
        tamano = await conn.fetchval("SELECT pg_database_size(current_database())")
        if tamano + 2 * nuevos > base_tope_mb * 1024 * 1024:
            raise SinLugar(f"la base ocupa {tamano / 2**20:.0f} MB y el tope es {base_tope_mb} MB")
    meses = [_fecha(a) for a in plan["objetivo"]] + [_fecha(a) for a in plan.get("borrar", [])]
    # Las oportunidades de los meses rearmados que no son el último: se quedan si su mes no cambió.
    propias = plan.get("propias") or {}
    conservar = {_fecha(a): propias[a] for a in plan["objetivo"] if a != plan.get("ultimo") and a in propias}
    async with conn.transaction():
        await borrar_meses(conn, meses, conservar)
        await conn.execute(f"DELETE FROM vip_resumen WHERE bloque NOT IN {POR_MES}")
        await conn.executemany(
            "INSERT INTO vip_resumen (clave, mes, bloque, datos, huella, version, corrida_id, bytes, created_at) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, now())",
            [(clave, mes, bloque, datos, huella, reglas.VERSION, corrida, len(datos))
             for clave, mes, bloque, datos, huella in filas])
        if perfiles:
            await conn.executemany(
                "INSERT INTO vip_cliente_perfil (mes, datos, huella, version, corrida_id, clientes, bytes, created_at) "
                "VALUES ($1, $2, $3, $4, $5, $6, $7, now())",
                [(mes, datos, huella, reglas.VERSION, corrida, n, len(datos)) for mes, datos, huella, n in perfiles])
        if await _hay_oportunidades(conn):
            if oportunidades:
                await conn.executemany(
                    "INSERT INTO vip_cliente_oportunidad (mes, datos, huella, version, corrida_id, clientes, bytes, "
                    "created_at) VALUES ($1, $2, $3, $4, $5, $6, $7, now())",
                    [(mes, datos, huella, reglas.VERSION, corrida, n, len(datos)) for mes, datos, huella, n in oportunidades])
        if plan.get("ultimo") is not None:
            desde, hasta = _fecha(plan["ultimo"] - reglas.MESES_OPORTUNIDAD + 1), _fecha(plan["ultimo"])
            if await _hay_oportunidades(conn):
                await conn.execute("DELETE FROM vip_cliente_oportunidad WHERE mes < $1 OR mes > $2", desde, hasta)
            # Y su bloque: las oportunidades de un mes van con las de cada cliente (las dos o ninguna).
            await conn.execute("DELETE FROM vip_resumen WHERE bloque = 'oportunidades' AND (mes < $1 OR mes > $2)",
                               desde, hasta)
        if corrida:
            await conn.execute(
                "UPDATE vip_resumen_corridas SET estado = 'lista', termino_at = now(), huella = $2, meses = $3::json, "
                "bytes = $4, cpu_s = $5, segundos = $6, pico_mb = $7, codigo = 0, error = NULL WHERE id = $1",
                corrida, plan["huella"], json.dumps(resumen["meses"]), nuevos, med.cpu(), med.segundos(),
                _float(aparte.pico_mb()))
            await conn.execute(
                "DELETE FROM vip_resumen_corridas WHERE id NOT IN "
                "(SELECT id FROM vip_resumen_corridas ORDER BY id DESC LIMIT $1)", CORRIDAS_QUE_QUEDAN)


async def _hacer(entrada: dict) -> dict:
    import asyncpg  # noqa: PLC0415

    from app.services.vip_resumenes import calculo  # noqa: PLC0415  (numpy: solo acá)
    from app.services.vip_resumenes.plan import mes_txt  # noqa: PLC0415

    med = calculo.Medidor(memoria.memoria_mb, memoria.devolver_ya)
    excluidos = tuple(int(x) for x in entrada.get("excluidos") or ())
    corrida = entrada.get("corrida")
    conn = await asyncpg.connect(_url(), statement_cache_size=0)
    try:
        plan = await leer_plan(conn, excluidos, bool(entrada.get("forzar")))
        med.fase("plan")
        if plan["vacio"] or not plan["objetivo"]:
            if plan.get("borrar"):
                async with conn.transaction():
                    await borrar_meses(conn, [_fecha(a) for a in plan["borrar"]])
            if corrida:
                await conn.execute("UPDATE vip_resumen_corridas SET estado = 'al_dia', termino_at = now(), codigo = 0 "
                                   "WHERE id = $1", corrida)
            return {"resultado": "al_dia", "meses": [], "bytes": 0, "filas": 0, "cpu_s": med.cpu(),
                    "segundos": med.segundos(), "fases": med.fases}
        log.info("vip_resumenes: %d meses a rearmar (%s a %s), leyendo %d meses", len(plan["objetivo"]),
                 mes_txt(min(plan["objetivo"])), mes_txt(max(plan["objetivo"])), plan["M"])
        ahora = datetime.now().astimezone(_zona()).isoformat(timespec="seconds")
        r = await calculo.calcular(plan, FuenteAsyncpg(conn), excluidos=excluidos, corrida=corrida or 0,
                                   calculado=ahora, med=med)
        await guardar(conn, plan, r["filas"], corrida, int(entrada.get("base_tope_mb") or 0), r["resumen"], med,
                      r.get("perfiles"), r.get("oportunidades"))
        med.fase("guardado")
        for f in med.fases:
            log.info("vip_resumenes: fase %s, %.2f s de CPU, %s MB", f["fase"], f["cpu_s"], f["rss_mb"])
        avisos = r["resumen"].get("avisos_de_lectura") or {}
        if any(avisos.values()):
            # partes_camino_seguro: las partes con comillas, «;» o saltos en un nombre (se leen con el módulo csv).
            log.info("vip_resumenes: al leer: %s", ", ".join(f"{k} {v}" for k, v in avisos.items()))
        return {"resultado": "lista", "meses": r["resumen"]["meses"], "bytes": r["resumen"]["bytes"],
                "bytes_cubos": r["resumen"].get("bytes_cubos"), "bytes_perfiles": r["resumen"].get("bytes_perfiles"),
                "bytes_oportunidades": r["resumen"].get("bytes_oportunidades"),
                "filas": r["resumen"]["filas"], "cpu_s": med.cpu(), "segundos": med.segundos(), "fases": med.fases}
    finally:
        await conn.close()


def _zona():
    try:
        from zoneinfo import ZoneInfo  # noqa: PLC0415

        return ZoneInfo("America/Montevideo")
    except Exception:  # noqa: BLE001  (sin la base de zonas: la hora del sistema)
        return None


def main() -> int:
    aparte.preparar_registro("resúmenes de Clientes VIP")
    _prioridad_baja()
    try:
        entrada = aparte.leer_entrada()
    except Exception:  # noqa: BLE001
        log.exception("vip_resumenes: la entrada no se pudo leer")
        return 1
    _vigilante(float(entrada.get("tope_mb") or 250))
    from app.services.vip_resumenes.calculo import CambiaronLosDatos  # noqa: PLC0415

    try:
        resultado = asyncio.run(_hacer(entrada))
    except CambiaronLosDatos as exc:
        log.warning("vip_resumenes: cambiaron los datos mientras leía (%s): se vuelve a revisar", exc)
        return CAMBIARON
    except SinLugar as exc:
        log.error("vip_resumenes: no se guardó nada: %s (BASE_TOPE_MB)", exc)
        return SIN_LUGAR
    except Exception:  # noqa: BLE001
        log.exception("vip_resumenes: el trabajo no terminó")
        return 1
    aparte.responder({"ok": True, **resultado})
    return 0


if __name__ == "__main__":
    sys.exit(main())
