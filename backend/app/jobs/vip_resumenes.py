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
(vip_cliente_perfil, una fila por mes: con ids, por eso en su propia tabla). Termina con:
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


async def leer_plan(conn, excluidos, forzar: bool) -> dict:
    from app.services.vip_resumenes import plan as pl  # noqa: PLC0415

    cargas = pl.cargas_de(await conn.fetch("SELECT id, meses, estado FROM vip_cargas"))
    indice = {(c, n): (int(p), int(m)) for c, n, p, m in await conn.fetch(
        "SELECT carga_id, nombre, count(*), max(id) FROM vip_detalle GROUP BY carga_id, nombre")}
    guardadas = {_abs(m): h for m, h in await conn.fetch("SELECT mes, huella FROM vip_resumen WHERE bloque = 'informe'")}
    return pl.armar_plan(cargas, indice, guardadas, excluidos, forzar)


# Los bloques que van por mes y se rehacen solo en los meses rearmados (el resto se rehace en cada corrida).
POR_MES = "('informe', 'cubo')"


async def borrar_meses(conn, meses: list[date]) -> None:
    """Lo de esos meses: el informe, el cubo y el perfil de cada cliente (etapa 3)."""
    await conn.execute(f"DELETE FROM vip_resumen WHERE bloque IN {POR_MES} AND mes = ANY($1::date[])", meses)
    await conn.execute("DELETE FROM vip_cliente_perfil WHERE mes = ANY($1::date[])", meses)


async def guardar(conn, plan: dict, filas: list, corrida: int | None, base_tope_mb: int, resumen: dict,
                  med, perfiles: list | None = None) -> None:
    """Todo en una transacción: los informes, los cubos y los perfiles de los meses rearmados, los cortes, el
    catálogo, el diccionario y la calidad (que se rehacen siempre) y la corrida «lista»."""
    from app.services.vip_resumenes import reglas  # noqa: PLC0415

    perfiles = perfiles or []
    nuevos = sum(len(f[3]) for f in filas) + sum(len(x[1]) for x in perfiles)
    if base_tope_mb > 0:
        tamano = await conn.fetchval("SELECT pg_database_size(current_database())")
        if tamano + 2 * nuevos > base_tope_mb * 1024 * 1024:
            raise SinLugar(f"la base ocupa {tamano / 2**20:.0f} MB y el tope es {base_tope_mb} MB")
    meses = [_fecha(a) for a in plan["objetivo"]] + [_fecha(a) for a in plan.get("borrar", [])]
    async with conn.transaction():
        await borrar_meses(conn, meses)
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
                      r.get("perfiles"))
        med.fase("guardado")
        for f in med.fases:
            log.info("vip_resumenes: fase %s, %.2f s de CPU, %s MB", f["fase"], f["cpu_s"], f["rss_mb"])
        avisos = r["resumen"].get("avisos_de_lectura") or {}
        if any(avisos.values()):
            # partes_camino_seguro: las partes con comillas, «;» o saltos en un nombre (se leen con el módulo csv).
            log.info("vip_resumenes: al leer: %s", ", ".join(f"{k} {v}" for k, v in avisos.items()))
        return {"resultado": "lista", "meses": r["resumen"]["meses"], "bytes": r["resumen"]["bytes"],
                "bytes_cubos": r["resumen"].get("bytes_cubos"), "bytes_perfiles": r["resumen"].get("bytes_perfiles"),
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
