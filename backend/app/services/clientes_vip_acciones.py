"""Clientes VIP, etapa 4: las acciones de Fidelidad con su grupo de control (Carolina Andreani y Emilia Perdomo,
22/12/2026: «Registrar cada acción con su grupo de control y que la plataforma mida el resultado al mes siguiente»).

- Registrar (`registrar`): desde un grupo para accionar o desde un grupo del filtro general (etapa 3). El servidor
  rearma la lista con los mismos parámetros que «Bajar lista» (gestion_vip.ids_del_grupo, que no se toca: el
  navegador nunca manda ids) y la congela en un gzip (el formato de la etapa 3) con los ids ordenados y, de cada uno,
  si es de control: el mismo sorteo fijo que la lista para Salesforce (gestion_vip.en_control). Si el sorteo
  cambiara algún día, la acción no cambia.
- La previa (`previa`): antes de registrar, la misma cuenta con los últimos meses cargados de esa lista, para avisar
  de entrada cuánto efecto se va a poder ver (con 75 de control, solo uno grande).
- Medir (`medir`, `calcular`): una consulta SQL que agrega por grupo y trae dos filas (unos 55 ms con 10.000
  clientes; la memoria no se mueve), y el riesgo con el perfil del mes siguiente (el que arma el trabajo de la etapa
  2). La cuenta, en app/services/clientes_vip_efecto.py. Se dispara sola después de cada carga, cuando el trabajo de
  la etapa 2 termina «lista» y en la revisión de cada hora (`medir_pendientes`: lo necesario en tres consultas, una por
  acción y los resultados en una sola escritura), y al registrar o corregir una acción cuyo mes ya está cargado. La
  API después sirve lo guardado.
- Lo que sale de acá hacia una respuesta JSON nunca tiene un id de cliente: solo el CSV para Salesforce
  (`csv_de_la_accion`), que queda anotado con quién lo bajó y su huella. A Valentina, solo totales y nada de montos si
  un lado tiene menos de 10 (`resumen_para_valentina`). En el log, solo cantidades.

La 0124 corre en Render con el servidor ya atendiendo: hasta ver las tablas una vez, se miran en un punto de
guardado (`hay_tablas`) y la sección dice que se está preparando; medir nunca rompe una carga.
"""
from __future__ import annotations

import hashlib
import logging
import time
import unicodedata
from array import array
from bisect import bisect_left
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.alcance import hoy_en_uruguay
from app.models.audit_log import AuditLog
from app.models.clientes_vip import VipAccion, VipAccionResultado, VipCarga
from app.models.user import User
from app.services import clientes_vip as vip
from app.services import clientes_vip_efecto as ef
from app.services import clientes_vip_filtro as filtro_vip
from app.services import clientes_vip_gestion as gestion_vip
from app.services.clientes_vip_reglas import nombre_mes, sumar_meses
from app.services.vip_resumenes import perfil as pf
from app.services.vip_resumenes import reglas as reglas2

logger = logging.getLogger(__name__)

# Cuántas acciones lista la sección (las más nuevas) y cuántas le pasa a Valentina.
MAX_LISTA = 200
MAX_PARA_VALENTINA = 10
# Con menos de esto de un lado, Valentina no da montos (como con un grupo del filtro general).
CHICO_PARA_VALENTINA = filtro_vip.GRUPO_CHICO
# Las listas ya leídas para la ficha de un cliente (las listas no cambian después de registrar): hasta tantos ids en
# total, las últimas usadas. Cada id ocupa 5 bytes (4 del número, si entra, y 1 de la marca de control): con el tope,
# unos 6 MB como mucho (100 acciones de 10.000 clientes).
TOPE_IDS_EN_MEMORIA = 1_200_000
DESDE_MINIMO = date(2020, 1, 1)


# ---------------------------------------------------------------------------
# Las tablas (la 0124 puede estar corriendo con el servidor ya atendiendo)
# ---------------------------------------------------------------------------

_HAY_TABLAS = {"vista": False}


async def hay_tablas(db: AsyncSession) -> bool:
    """Si ya están las tablas de la 0124. Hasta verlas una vez, se miran en un punto de guardado (si fallan, el
    pedido sigue); después, sin preguntar."""
    if _HAY_TABLAS["vista"]:
        return True
    try:
        async with db.begin_nested():
            await db.execute(text("SELECT 1 FROM vip_acciones LIMIT 0"))
            await db.execute(text("SELECT 1 FROM vip_accion_resultados LIMIT 0"))
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: todavía no están las tablas de las acciones (%s)", type(exc).__name__)
        return False
    _HAY_TABLAS["vista"] = True
    return True


# ---------------------------------------------------------------------------
# La lista congelada
# ---------------------------------------------------------------------------

def armar_lista(ids, clave_control: str) -> tuple[bytes, list[int], list[int]]:
    """El blob de la lista (ids ordenados y, de cada uno, 1 si es de control), los ids y las marcas. El sorteo es
    el de la lista para Salesforce (gestion_vip.en_control). Pura."""
    orden = sorted({int(i) for i in ids})
    marcas = [1 if gestion_vip.en_control(clave_control, i) else 0 for i in orden]
    blob = pf.empaquetar({"tipo": "accion", "v": 1, "clientes": len(orden)},
                         [("ids", "q", orden), ("control", "B", marcas)])
    return blob, orden, marcas


def leer_lista(blob: bytes) -> tuple[array, array]:
    """(ids ordenados, marcas de control) de una lista guardada."""
    meta, columnas = pf.desempaquetar(bytes(blob))
    if meta.get("tipo") != "accion":
        raise pf.FormatoDesconocido("no es la lista de una acción")
    return columnas["ids"], columnas["control"]


def csv_de_la_accion(nombre: str, ids, marcas):
    """La lista para Salesforce, como la de un grupo (gestion_vip.csv_del_grupo): id de cliente, el grupo (el nombre
    de la acción) y si es de control (1: no se le manda; 0: sí). Separada por ;, con las celdas de texto a prueba de
    fórmulas."""
    grupo = vip._texto_csv(nombre)
    yield "id_cliente;grupo;control\n"
    for i in range(0, len(ids), 5000):
        yield "".join(f"{x};{grupo};{c}\n" for x, c in zip(ids[i:i + 5000], marcas[i:i + 5000]))


def nombre_de_archivo(accion_id: int, nombre: str) -> str:
    """«Cupón de Navidad» → vip_accion_12_cupon_de_navidad.csv. Pura."""
    return gestion_vip.nombre_de_archivo(nombre).replace("vip_grupo_", f"vip_accion_{accion_id}_", 1)


# ---------------------------------------------------------------------------
# Lo que hay cargado y la huella de un resultado
# ---------------------------------------------------------------------------

_CARGADOS = ("SELECT m FROM unnest(CAST(:meses AS date[])) AS m "
             "WHERE EXISTS (SELECT 1 FROM vip_cliente_mes c WHERE c.mes = m)")


async def cargados(db: AsyncSession, meses) -> set[date]:
    """De esos meses, los que tienen datos (por el índice de vip_cliente_mes.mes: unos milisegundos)."""
    meses = sorted(set(meses))
    if not meses:
        return set()
    return {m for (m,) in (await db.execute(text(_CARGADOS), {"meses": meses})).all()}


@dataclass
class Marcas:
    """Con qué datos se mide: de cada mes cargado, la carga más nueva que lo trajo; de cada mes con perfil (etapa 3),
    su huella y versión. Si cambia algo de lo que usa una acción, cambia la huella de su resultado."""
    cargas: dict[date, int]
    perfiles: dict[date, str]


_PERFILES = "SELECT mes, huella, version FROM vip_cliente_perfil"


async def marcas(db: AsyncSession) -> Marcas:
    """Dos consultas chicas (vip_cargas y la marca de cada perfil, sin los datos)."""
    por_mes: dict[date, int] = {}
    for i, meses in (await db.execute(select(VipCarga.id, VipCarga.meses).where(VipCarga.estado == "lista"))).all():
        for m in meses or []:
            try:
                d = vip.mes_de(str(m))
            except ValueError:
                continue
            por_mes[d] = max(por_mes.get(d, 0), int(i))
    if filtro_vip.hay_tabla_de_perfiles():
        filas = (await db.execute(text(_PERFILES))).all()
    else:
        try:
            async with db.begin_nested():
                filas = (await db.execute(text(_PERFILES))).all()
        except SQLAlchemyError:
            filas = []
    return Marcas(cargas=por_mes, perfiles={m: f"{h}.{v}" for m, h, v in filas})


def huella_del_resultado(desde: date, hasta: date, m: Marcas) -> str:
    """La versión del método, las fechas, la carga de cada mes usado y el perfil del mes de cierre y del de antes del
    inicio. Pura."""
    v = ef.ventanas(desde, hasta)
    partes = [f"v{ef.VERSION}", desde.isoformat(), hasta.isoformat()]
    partes += [f"{x:%Y-%m}={m.cargas.get(x, 0)}" for x in v.antes + v.despues]
    partes += [f"p{x:%Y-%m}={m.perfiles.get(x, '')}" for x in (v.cierre, v.mes_antes)]
    return hashlib.sha256("|".join(partes).encode()).hexdigest()[:32]


# ---------------------------------------------------------------------------
# La cuenta en la base: dos filas
# ---------------------------------------------------------------------------

# De cada cliente de la lista: su venta y sus días con compra promedio por mes después (D: desde el mes de inicio) y
# antes (A: los meses cargados antes del inicio), y si compró en el mes de cierre. Primero se agrega por cliente lo de
# vip_cliente_mes de esos meses y después se cruza con la lista: quien no compró cuenta como 0 (LEFT JOIN). Se topean
# en el percentil 99 de los de la acción y se suman por grupo. Los ids van como parámetro (nunca pegados al SQL).
# Con muchos clientes conviene agregar los meses enteros (por el índice del mes: 55 ms con 10.000 clientes, contra
# 84 cruzando antes); con pocos, cruzar primero (por la clave de cada cliente).
_LISTA = """
WITH l AS (
    SELECT t.id_cliente, t.control
    FROM unnest(CAST(CAST(:ids AS text) AS bigint[]), CAST(CAST(:control AS text) AS boolean[])) AS t(id_cliente, control)
),"""
_POR_CLIENTE = """
m AS (
    SELECT c.id_cliente,
           sum(c.venta) FILTER (WHERE c.mes >= CAST(:inicio AS date)) AS vd,
           sum(c.venta) FILTER (WHERE c.mes < CAST(:inicio AS date)) AS va,
           sum(c.dias) FILTER (WHERE c.mes >= CAST(:inicio AS date)) AS dd,
           sum(c.dias) FILTER (WHERE c.mes < CAST(:inicio AS date)) AS da,
           bool_or(c.mes = CAST(:cierre AS date) AND c.venta > 0) AS siguio
    FROM @@DE@@
    GROUP BY c.id_cliente
),"""
_DE_LOS_MESES = "vip_cliente_mes c WHERE c.mes = ANY(CAST(:meses AS date[]))"
_DE_LA_LISTA = "l JOIN vip_cliente_mes c ON c.id_cliente = l.id_cliente AND c.mes = ANY(CAST(:meses AS date[]))"
_SUMAS_FIN = """
v AS (
    SELECT l.control,
           COALESCE(m.vd, 0)::float8 / CAST(:kd AS float8) AS y, COALESCE(m.va, 0)::float8 / CAST(:ka AS float8) AS x,
           COALESCE(m.dd, 0)::float8 / CAST(:kd AS float8) AS fy, COALESCE(m.da, 0)::float8 / CAST(:ka AS float8) AS fx,
           COALESCE(m.siguio, false) AS siguio
    FROM l LEFT JOIN m ON m.id_cliente = l.id_cliente
),
t AS (
    SELECT percentile_cont(CAST(:p AS float8)) WITHIN GROUP (ORDER BY y) AS ty,
           percentile_cont(CAST(:p AS float8)) WITHIN GROUP (ORDER BY x) AS tx,
           percentile_cont(CAST(:p AS float8)) WITHIN GROUP (ORDER BY fy) AS tfy,
           percentile_cont(CAST(:p AS float8)) WITHIN GROUP (ORDER BY fx) AS tfx
    FROM v
),
c AS (
    SELECT v.control, least(v.y, t.ty) AS y, least(v.x, t.tx) AS x, least(v.fy, t.tfy) AS fy, least(v.fx, t.tfx) AS fx,
           v.siguio
    FROM v CROSS JOIN t
)
SELECT control, count(*), sum(y), sum(y * y), sum(x), sum(x * x), sum(x * y),
       sum(fy), sum(fy * fy), sum(fx), sum(fx * fx), sum(fx * fy), count(*) FILTER (WHERE siguio)
FROM c GROUP BY control
"""
# Desde cuántos clientes conviene agregar los meses enteros.
MUCHOS = 2_000


def como_arreglo(valores) -> str:
    """Una lista de números como un arreglo de Postgres en texto («{1,2,3}»): se manda como un solo texto y la base lo
    lee en C (como lista, el driver revisaba cada elemento: 20 ms con 10.000). Solo números: nada que escapar."""
    return "{" + ",".join(str(int(x)) for x in valores) + "}"
_SUMAS_MUCHOS = _LISTA + _POR_CLIENTE.replace("@@DE@@", _DE_LOS_MESES) + _SUMAS_FIN
_SUMAS_POCOS = _LISTA + _POR_CLIENTE.replace("@@DE@@", _DE_LA_LISTA) + _SUMAS_FIN


@dataclass
class Grupos:
    venta: tuple[ef.Sumas, ef.Sumas]        # (recibieron, control)
    frecuencia: tuple[ef.Sumas, ef.Sumas]
    siguieron: tuple[int, int]               # (recibieron, control) que compraron en el mes de cierre


async def sumas(db: AsyncSession, ids, marcas_control, despues: list[date], antes: list[date],
                cierre: date) -> Grupos:
    """Las sumas de cada grupo, en una consulta. `despues` (D) y `antes` (A, solo los cargados) van seguidos: D
    empieza en el mes de inicio y A son meses anteriores."""
    params = {"ids": como_arreglo(ids), "control": como_arreglo(marcas_control), "inicio": min(despues),
              "meses": sorted(set(despues) | set(antes)), "cierre": cierre,
              "kd": float(max(1, len(despues))), "ka": float(max(1, len(antes))), "p": ef.PERCENTIL_TOPE}
    sql = _SUMAS_MUCHOS if len(ids) >= MUCHOS else _SUMAS_POCOS
    por = {bool(f[0]): f for f in (await db.execute(text(sql), params)).all()}

    def de(control: bool, desde: int) -> ef.Sumas:
        f = por.get(control)
        if f is None:
            return ef.Sumas()
        return ef.Sumas(int(f[1]), *(float(x or 0) for x in f[desde:desde + 5]))

    return Grupos(venta=(de(False, 2), de(True, 2)), frecuencia=(de(False, 7), de(True, 7)),
                  siguieron=(int(por[False][12]) if False in por else 0, int(por[True][12]) if True in por else 0))


# ---------------------------------------------------------------------------
# Medir una acción
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PerfilParaRiesgo:
    """De un perfil del mes, los que están y los que están En riesgo o Perdido (como filtro_vip.riesgo_del_grupo,
    pero con conjuntos: se arma una vez por vuelta y cada acción cuenta en milisegundos)."""
    todos: frozenset
    en_riesgo: frozenset


_EN_RIESGO = frozenset(reglas2.ESTADOS.index(x) for x in filtro_vip.EN_RIESGO)


def para_riesgo(perfil: pf.Perfil | None) -> PerfilParaRiesgo | None:
    if perfil is None:
        return None
    return PerfilParaRiesgo(frozenset(perfil.ids),
                            frozenset(i for i, e in zip(perfil.ids, perfil.estado) if e in _EN_RIESGO))


def riesgo_de(p: PerfilParaRiesgo | None, ids) -> dict | None:
    """La parte del grupo En riesgo o Perdido, sobre los del grupo que están en el perfil (lo mismo que
    filtro_vip.riesgo_del_grupo). None sin perfil o si no está ninguno."""
    if p is None:
        return None
    con = len(p.todos.intersection(ids))
    riesgo = len(p.en_riesgo.intersection(ids))
    return {"pct": round(100 * riesgo / con, 1), "clientes": riesgo, "de": con} if con else None


def _riesgo(p: PerfilParaRiesgo | None, ids_r: list[int], ids_c: list[int]) -> tuple[dict | None, dict | None]:
    return riesgo_de(p, ids_r), riesgo_de(p, ids_c)


def armar_datos(v: ef.Ventanas, antes: list[date], g: Grupos, riesgo: dict, cargas: dict[str, int]) -> dict:
    """El resultado que se guarda: solo promedios y totales por grupo. Pura."""
    ajustar = bool(antes)
    venta = ef.comparar(*g.venta, ajustar=ajustar)
    frecuencia = ef.comparar(*g.frecuencia, ajustar=ajustar)
    nr, nc = g.venta[0].n, g.venta[1].n
    avisos = []
    if not antes:
        avisos.append("sin_antes")
    elif len(antes) < v.k:
        avisos.append("antes_en_parte")
    if venta.get("dispar"):
        avisos.append("dispar")
    return {"v": ef.VERSION, "mes": f"{v.cierre:%Y-%m}", "k": v.k,
            "despues": [f"{m:%Y-%m}" for m in v.despues], "antes": [f"{m:%Y-%m}" for m in v.antes],
            "antes_cargados": [f"{m:%Y-%m}" for m in antes], "recibieron": nr, "control": nc,
            "venta": {**venta, "total": ef.total(venta, nr, v.k)}, "frecuencia": frecuencia,
            "siguieron": ef.proporciones(g.siguieron[0], nr, g.siguieron[1], nc), "riesgo": riesgo,
            "avisos": avisos, "cargas": cargas, "texto": ef.texto_del_veredicto(venta)}


@dataclass
class Previo:
    """El resultado que ya tenía una acción (para avisar si se recargó un mes)."""
    huella: str
    datos: dict | None
    medida_at: datetime | None


async def _perfiles_para(db: AsyncSession, meses, perfiles: dict) -> None:
    """Lee (una vez) los perfiles de esos meses que todavía no están en `perfiles`."""
    faltan = [x for x in meses if x not in perfiles]
    if faltan:
        leidos = await filtro_vip.perfiles(db, faltan)
        for x in faltan:
            perfiles[x] = para_riesgo(leidos.get(x))


async def calcular(db: AsyncSession, accion_id: int, desde: date, hasta: date, blob: bytes, hoy: date, m: Marcas,
                   hay: set[date], previo: Previo | None, perfiles: dict) -> dict | None:
    """El resultado de una acción, sin guardarlo: una consulta (y los perfiles que falten). None si todavía no se
    puede medir (falta un mes de después o el de cierre no terminó)."""
    v = ef.ventanas(desde, hasta)
    if hoy < v.termina or any(x not in hay for x in v.despues):
        return None
    antes = [x for x in v.antes if x in hay]
    ids, control = leer_lista(blob)
    g = await sumas(db, ids, control, list(v.despues), antes, v.cierre)
    # El riesgo: el % En riesgo o Perdido en el perfil del mes de cierre (y, de referencia, en el de antes del inicio).
    await _perfiles_para(db, (v.cierre, v.mes_antes), perfiles)
    ids_r = [i for i, c in zip(ids, control) if not c]
    ids_c = [i for i, c in zip(ids, control) if c]
    rr, rc = _riesgo(perfiles.get(v.cierre), ids_r, ids_c)
    if rr is not None and rc is not None:
        riesgo = {**ef.proporciones(rr["clientes"], rr["de"], rc["clientes"], rc["de"]), "mes": f"{v.cierre:%Y-%m}",
                  "falta": False}
        ar, ac = _riesgo(perfiles.get(v.mes_antes), ids_r, ids_c)
        riesgo["antes"] = ({"mes": f"{v.mes_antes:%Y-%m}", "r": ar["pct"], "c": ac["pct"]}
                           if ar is not None and ac is not None else None)
    else:
        riesgo = {"falta": True, "mes": f"{v.cierre:%Y-%m}",
                  "texto": f"Se suma cuando se arme el perfil de {nombre_mes(v.cierre)}."}
    cargas = {f"{x:%Y-%m}": m.cargas.get(x, 0) for x in sorted(set(v.despues) | set(antes))}
    datos = armar_datos(v, antes, g, riesgo, cargas)
    huella = huella_del_resultado(desde, hasta, m)
    if previo is not None and previo.huella != huella:
        if (previo.datos or {}).get("cargas") not in (None, cargas):
            datos["avisos"].append("recargado")
        datos["medida_antes"] = previo.medida_at.isoformat() if previo.medida_at else None
    logger.info("clientes_vip: acción %d medida (%d y %d clientes)", accion_id, len(ids_r), len(ids_c))
    return {"accion_id": accion_id, "mes": v.cierre, "datos": datos, "huella": huella, "con_riesgo": not riesgo["falta"]}


async def guardar(db: AsyncSession, filas: list[dict]) -> None:
    """Guarda (o reemplaza) los resultados en una sola escritura. No commitea."""
    if not filas:
        return
    tabla = VipAccionResultado.__table__
    stmt = pg_insert(tabla).values(filas)
    stmt = stmt.on_conflict_do_update(index_elements=[tabla.c.accion_id],
                                      set_={"mes": stmt.excluded.mes, "datos": stmt.excluded.datos,
                                            "huella": stmt.excluded.huella, "con_riesgo": stmt.excluded.con_riesgo,
                                            "medida_at": func.now()})
    await db.execute(stmt)


async def _previos(db: AsyncSession, ids: list[int]) -> dict[int, Previo]:
    filas = (await db.execute(select(VipAccionResultado.accion_id, VipAccionResultado.huella, VipAccionResultado.datos,
                                     VipAccionResultado.medida_at).where(VipAccionResultado.accion_id.in_(ids)))).all()
    return {i: Previo(h, d, t) for i, h, d, t in filas}


async def medir(db: AsyncSession, a: VipAccion, hoy: date | None = None, m: Marcas | None = None) -> dict | None:
    """Mide una acción y guarda (o reemplaza) su resultado, si se puede: todos los meses de después cargados y el mes
    de cierre terminado. None si todavía no. No commitea."""
    hoy = hoy or hoy_en_uruguay()
    v = ef.ventanas(a.desde, a.hasta)
    if hoy < v.termina:
        return None
    hay = await cargados(db, v.antes + v.despues)
    if any(x not in hay for x in v.despues):
        return None
    m = m or await marcas(db)
    blob = await db.scalar(select(VipAccion.lista).where(VipAccion.id == a.id))
    fila = await calcular(db, a.id, a.desde, a.hasta, blob, hoy, m, hay, (await _previos(db, [a.id])).get(a.id), {})
    if fila is None:
        return None
    await guardar(db, [fila])
    return fila["datos"]


# ---------------------------------------------------------------------------
# Medir lo pendiente (después de una carga, del trabajo de la etapa 2 y cada hora)
# ---------------------------------------------------------------------------

_estado = {"corriendo": False, "otra_vez": False}
# La sesión de la base (las pruebas ponen la suya).
_fabrica = None


def _sesion():
    if _fabrica is not None:
        return _fabrica()
    from app.core.database import AsyncSessionLocal  # noqa: PLC0415

    return AsyncSessionLocal()


def automatico() -> bool:
    from app.core.config import settings  # noqa: PLC0415

    return bool(getattr(settings, "VIP_ACCIONES_AUTO", True))


async def medir_pendientes(motivo: str = "", fabrica=None) -> dict:
    """Mide las acciones que ya se pueden medir y no tienen resultado, o cuyo resultado se armó con otros datos (se
    recargó un mes, llegó el perfil del riesgo, cambió el método). Idempotente: las que están al día no se tocan. Una
    sola a la vez en este proceso (si la llaman mientras corre, da otra vuelta al terminar). Nunca rompe."""
    if _estado["corriendo"]:
        _estado["otra_vez"] = True
        return {"en_cola": True}
    _estado["corriendo"] = True
    total = {"medidas": 0, "revisadas": 0}
    try:
        for _ in range(3):
            _estado["otra_vez"] = False
            r = await _una_vuelta(fabrica or _sesion)
            total["medidas"] += r.get("medidas", 0)
            total["revisadas"] = r.get("revisadas", 0)
            if r.get("preparando"):
                total["preparando"] = True
            if not _estado["otra_vez"]:
                break
        if total["medidas"]:
            logger.info("clientes_vip: %s: %d acciones medidas", motivo or "revisión", total["medidas"])
        return total
    except Exception as exc:  # noqa: BLE001  (medir nunca rompe una carga ni la revisión)
        logger.warning("clientes_vip: no se pudieron medir las acciones (%s): %s", motivo or "revisión",
                       type(exc).__name__)
        return {**total, "error": type(exc).__name__}
    finally:
        _estado["corriendo"] = False


async def _una_vuelta(fabrica) -> dict:
    async with fabrica() as db:
        if not await hay_tablas(db):
            return {"preparando": True}
        hoy = hoy_en_uruguay()
        m = await marcas(db)
        filas = (await db.execute(
            select(VipAccion.id, VipAccion.desde, VipAccion.hasta, VipAccionResultado.huella)
            .outerjoin(VipAccionResultado, VipAccionResultado.accion_id == VipAccion.id)
            .where(VipAccion.anulada_at.is_(None), VipAccion.hasta < hoy)
        )).all()
        cargados_ = set(m.cargas)
        pendientes = []
        for i, desde, hasta, h in filas:
            try:
                v = ef.ventanas(desde, hasta)
            except ValueError:
                continue
            if ef.se_puede_medir(v, cargados_, hoy) and huella_del_resultado(desde, hasta, m) != h:
                pendientes.append(i)
        if not pendientes:
            await db.commit()
            return {"medidas": 0, "revisadas": len(filas)}
        # Lo que hace falta, junto: los meses cargados, las listas y los resultados de antes (tres consultas). Y se
        # miden en orden de fin, así los perfiles que se leen sirven para las que siguen (y se sueltan los viejos).
        fechas = {i: (desde, hasta) for i, desde, hasta, _h in filas}
        pendientes.sort(key=lambda i: fechas[i][1])
        meses = {x for i in pendientes for x in ef.ventanas(*fechas[i]).antes + ef.ventanas(*fechas[i]).despues}
        hay = await cargados(db, meses)
        listas = dict((await db.execute(select(VipAccion.id, VipAccion.lista).where(
            VipAccion.id.in_(pendientes), VipAccion.anulada_at.is_(None)))).all())
        previos = await _previos(db, pendientes)
        resultados = []
        perfiles: dict = {}
        # Las lecturas no quedan abiertas mucho tiempo (no frenan la compactación de las tablas): se cierran cada medio
        # segundo.
        ultimo_cierre = time.monotonic()
        for i in pendientes:
            if i not in listas:
                continue
            if time.monotonic() - ultimo_cierre > 0.5:
                await db.commit()
                ultimo_cierre = time.monotonic()
            v = ef.ventanas(*fechas[i])
            for viejo in [x for x in perfiles if x < v.mes_antes]:
                del perfiles[viejo]
            try:
                fila = await calcular(db, i, *fechas[i], listas.pop(i), hoy, m, hay, previos.get(i), perfiles)
            except Exception as exc:  # noqa: BLE001  (una que falla no frena a las demás)
                await db.rollback()
                logger.warning("clientes_vip: no se pudo medir la acción %d: %s", i, type(exc).__name__)
                continue
            if fila is not None:
                resultados.append(fila)
        await guardar(db, resultados)
        await db.commit()
        return {"medidas": len(resultados), "revisadas": len(filas)}


async def medir_si_se_puede(db: AsyncSession, a: VipAccion) -> bool:
    """Al registrar o editar: si su mes ya está cargado (una acción vieja registrada tarde), la mide en el acto."""
    try:
        async with db.begin_nested():
            return await medir(db, a) is not None
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: no se pudo medir la acción %d al registrarla: %s", a.id, type(exc).__name__)
        return False


# ---------------------------------------------------------------------------
# Registrar, la previa y la última descarga del grupo
# ---------------------------------------------------------------------------

class NoSePuede(ValueError):
    """Un pedido que no se puede hacer (400)."""


@dataclass
class QueSeHizo:
    nombre: str
    que: str
    canal: str
    desde: date
    hasta: date


def validar(q: QueSeHizo) -> ef.Ventanas:
    if q.canal not in ef.CANALES:
        raise NoSePuede("El canal va " + ", ".join(ef.CANALES))
    if q.desde < DESDE_MINIMO:
        raise NoSePuede("Esa fecha de inicio es muy vieja")
    try:
        return ef.ventanas(q.desde, q.hasta)
    except ValueError as exc:
        raise NoSePuede(str(exc)) from exc


def _mes_del_grupo(usado: dict) -> date | None:
    for clave in ("mes_del_perfil", "mes", "analisis"):
        try:
            return vip.mes_de(str(usado[clave]))
        except (KeyError, ValueError):
            continue
    return None


async def registrar(db: AsyncSession, usuario_id: int | None, q: QueSeHizo, clave: str, mes: date | None,
                    filtro: filtro_vip.Filtro | None) -> VipAccion:
    """Registra una acción: rearma la lista del grupo como «Bajar lista» y la congela con su grupo de control. No
    commitea. NoSePuede si un dato no va; ValueError, FiltroInvalido o SinPerfil como ids_del_grupo."""
    validar(q)
    nombre_grupo, ids, usado = await gestion_vip.ids_del_grupo(db, clave, mes, filtro)
    if not ids:
        raise NoSePuede("Ese grupo no tiene clientes")
    usado = dict(usado)
    control_clave = usado.pop("control", None) or clave
    blob, orden, marcas_ = armar_lista(ids, control_clave)
    n_control = sum(marcas_)
    a = VipAccion(nombre=q.nombre, que=q.que, canal=q.canal, desde=q.desde, hasta=q.hasta, grupo_clave=clave,
                  filtro=filtro.clave() if filtro is not None and not filtro.vacio() else "",
                  grupo_nombre=nombre_grupo[:240], mes_grupo=_mes_del_grupo(usado), usado=usado,
                  control_clave=control_clave[:260], lista=blob, huella_lista=gestion_vip.huella(orden),
                  recibieron=len(orden) - n_control, control=n_control, creada_por_id=usuario_id)
    db.add(a)
    await db.flush()
    _recordar(a.id, orden, marcas_)
    return a


async def ultima_descarga(db: AsyncSession, usuario_id: int, clave: str, filtro_clave: str) -> dict | None:
    """La última vez que esta persona bajó la lista de ese grupo (con ese filtro), del registro de descargas."""
    filas = (await db.execute(
        select(AuditLog.details, AuditLog.created_at)
        .where(AuditLog.user_id == usuario_id, AuditLog.action == "clientes_vip.grupo.bajar",
               AuditLog.resource_id == clave)
        .order_by(AuditLog.id.desc()).limit(10)
    )).all()
    for detalles, cuando in filas:
        detalles = detalles or {}
        if (detalles.get("filtro") or "") == filtro_clave and detalles.get("huella"):
            return {"huella": detalles["huella"], "clientes": detalles.get("clientes"),
                    "cuando": cuando.isoformat() if cuando else None}
    return None


async def previa(db: AsyncSession, usuario_id: int, clave: str, mes: date | None, filtro: filtro_vip.Filtro | None,
                 desde: date | None = None, hasta: date | None = None) -> dict:
    """Antes de registrar: cuántos recibirían y cuántos son de control y, con los últimos meses cargados de esa
    lista (tantos como dura la medición), el efecto mínimo que se va a poder ver y cuántos harían falta por grupo
    para ver uno de 5%. Y si la lista cambió desde la última vez que esta persona la bajó. Sin ids."""
    nombre_grupo, ids, usado = await gestion_vip.ids_del_grupo(db, clave, mes, filtro)
    usado = dict(usado)
    control_clave = usado.pop("control", None) or clave
    filtro_clave = filtro.clave() if filtro is not None and not filtro.vacio() else ""
    salida = {"grupo": {"clave": clave, "nombre": nombre_grupo, "tipo": ef.tipo_de_grupo(clave), "filtro": filtro_clave,
                        "mes": usado.get("mes_del_perfil") or usado.get("mes") or usado.get("analisis")},
              "recibirian": 0, "control": 0, "meses": [], "venta": None, "para_5": None, "aviso": None,
              "cambio": None, "huella": gestion_vip.huella(ids) if ids else None}
    if not ids:
        salida["aviso"] = "Ese grupo no tiene clientes."
        return salida
    _blob, orden, marcas_ = armar_lista(ids, control_clave)
    salida["control"] = sum(marcas_)
    salida["recibirian"] = len(orden) - salida["control"]
    k = 2
    if desde is not None and hasta is not None:
        try:
            k = ef.ventanas(desde, hasta).k
        except ValueError:
            pass
    ultimo = await filtro_vip.ultimo_mes(db)
    if ultimo is not None:
        despues = [sumar_meses(ultimo, i - k + 1) for i in range(k)]
        antes = [sumar_meses(despues[0], i - k) for i in range(k)]
        hay = await cargados(db, despues + antes)
        despues = [x for x in despues if x in hay]
        antes = [x for x in antes if x in hay]
        g = await sumas(db, orden, marcas_, despues, antes, despues[-1])
        r, c = g.venta
        comparado = ef.comparar(r, c, ajustar=bool(antes))
        salida["meses"] = [f"{x:%Y-%m}" for x in despues]
        salida["venta"] = {x: comparado[x] for x in ("r", "c", "minimo", "minimo_pct", "chico", "muy_chico")}
        if c.n and not comparado["muy_chico"]:
            salida["para_5"] = ef.cuantos_por_grupo(ef.varianza_residual(r, c, bool(antes)),
                                                    ef.EFECTO_BUSCADO * c.sy / c.n)
        salida["aviso"] = ef.aviso_de_grupo_chico(salida)
    ultima = await ultima_descarga(db, usuario_id, clave, filtro_clave)
    if ultima is not None and ultima["huella"] != salida["huella"]:
        salida["cambio"] = {"cuando": ultima["cuando"], "clientes": ultima["clientes"]}
    return salida


# ---------------------------------------------------------------------------
# La lista de acciones (sin ids) y lo que rindieron juntas
# ---------------------------------------------------------------------------

def _iso(x) -> str | None:
    return x.isoformat() if x is not None else None


def estado_de(anulada: bool, medida: bool) -> str:
    return "anulada" if anulada else "medida" if medida else "esperando"


def espera_de(desde: date, hasta: date, cargados_: set[date], hoy: date) -> dict:
    """En qué está una que todavía no se midió: el mes que la cierra, si ya terminó y qué meses faltan cargar."""
    v = ef.ventanas(desde, hasta)
    termino, faltan = ef.lo_que_falta(v, cargados_, hoy)
    lista = termino and not faltan
    return {"mes": f"{v.cierre:%Y-%m}", "termino": termino, "faltan": [f"{x:%Y-%m}" for x in faltan],
            "lista": lista,
            "texto": ("Ya se puede medir: se mide sola en unos minutos." if lista
                      else ef.texto_de_espera(v, faltan, termino))}


def superpuestas(filas: list[dict]) -> dict[int, list[int]]:
    """Las acciones (no anuladas) con la misma clave de sorteo y fechas que se pisan: su resultado es el de las dos
    juntas. Pura."""
    por: dict[str, list[dict]] = {}
    for f in filas:
        if f["estado"] != "anulada":
            por.setdefault(f["_control_clave"], []).append(f)
    salida: dict[int, list[int]] = {}
    for grupo in por.values():
        for a in grupo:
            otras = [b["id"] for b in grupo
                     if b["id"] != a["id"] and a["_desde"] <= b["_hasta"] and b["_desde"] <= a["_hasta"]]
            if otras:
                salida[a["id"]] = otras
    return salida


def rendimiento(filas: list[dict]) -> dict:
    """Lo que rindieron las acciones medidas y no anuladas, todas juntas y por tipo de grupo (DerSimonian-Laird),
    sobre la venta por cliente por mes. Pura."""
    medidas = [f for f in filas if f["estado"] == "medida" and f.get("resultado")]
    pares = [(f["grupo"]["tipo"], (f["resultado"]["venta"].get("diferencia"), f["resultado"]["venta"].get("ee")))
             for f in medidas]
    por_tipo = {}
    for tipo in ef.TIPOS:
        x = ef.combinar([p for t, p in pares if t == tipo])
        if x is not None:
            por_tipo[tipo] = x
    return {"todas": ef.combinar([p for _t, p in pares]), "por_tipo": por_tipo, "medidas": len(medidas)}


_LISTA = (
    select(VipAccion.id, VipAccion.nombre, VipAccion.que, VipAccion.canal, VipAccion.desde, VipAccion.hasta,
           VipAccion.grupo_clave, VipAccion.filtro, VipAccion.grupo_nombre, VipAccion.mes_grupo,
           VipAccion.control_clave, VipAccion.huella_lista, VipAccion.recibieron, VipAccion.control,
           VipAccion.creada_por_id, VipAccion.creada_at, VipAccion.editada_at, VipAccion.anulada_at,
           VipAccion.motivo_anulacion, User.full_name, VipAccionResultado.datos, VipAccionResultado.medida_at)
    .outerjoin(VipAccionResultado, VipAccionResultado.accion_id == VipAccion.id)
    .outerjoin(User, User.id == VipAccion.creada_por_id)
    .order_by(VipAccion.desde.desc(), VipAccion.id.desc())
)


async def listar(db: AsyncSession, usuario_id: int | None = None, puede_cargar: bool = False) -> dict:
    """La sección «Acciones»: cada una con lo que se hizo, el grupo, cuántos recibieron y cuántos de control, el
    estado (esperando el mes, medida o anulada) y el resultado; y lo que rindieron todas juntas. Sin ningún id de
    cliente, en dos consultas más la de los meses cargados."""
    if not await hay_tablas(db):
        return {"preparando": True, "acciones": [], "rendimiento": {"todas": None, "por_tipo": {}, "medidas": 0},
                "regla": ef.REGLA, "hay_para_medir": False}
    hoy = hoy_en_uruguay()
    filas = (await db.execute(_LISTA.limit(MAX_LISTA))).all()
    m = await marcas(db)
    cargados_ = set(m.cargas)
    salida = []
    for f in filas:
        (i, nombre, que, canal, desde, hasta, clave, filtro, grupo_nombre, mes_grupo, control_clave, huella_lista,
         recibieron, control, creador_id, creada, editada, anulada, motivo, creador, datos, medida) = f
        estado = estado_de(anulada is not None, datos is not None)
        propia = usuario_id is not None and creador_id == usuario_id
        salida.append({
            "id": i, "nombre": nombre, "que": que, "canal": canal, "desde": desde.isoformat(),
            "hasta": hasta.isoformat(),
            "grupo": {"clave": clave, "tipo": ef.tipo_de_grupo(clave), "nombre": grupo_nombre, "filtro": filtro,
                      "mes": f"{mes_grupo:%Y-%m}" if mes_grupo else None},
            "recibieron": recibieron, "control": control, "huella_lista": huella_lista,
            "creada_por": creador, "creada": _iso(creada), "editada": _iso(editada),
            "estado": estado,
            "espera": espera_de(desde, hasta, cargados_, hoy) if estado == "esperando" else None,
            "anulada": {"cuando": _iso(anulada), "motivo": motivo} if anulada is not None else None,
            "resultado": {**datos, "medida": _iso(medida)} if datos is not None else None,
            "puede_editar": estado == "esperando" and (propia or puede_cargar),
            "puede_anular": estado != "anulada" and (propia or puede_cargar),
            "_control_clave": control_clave, "_desde": desde, "_hasta": hasta,
        })
    pisadas = superpuestas(salida)
    for a in salida:
        a["superpuesta"] = pisadas.get(a["id"], [])
        for k in ("_control_clave", "_desde", "_hasta"):
            a.pop(k)
    return {"preparando": False, "acciones": salida, "rendimiento": rendimiento(salida), "regla": ef.REGLA,
            "hay_para_medir": any((a["espera"] or {}).get("lista") for a in salida),
            "ultimo_mes": f"{max(cargados_):%Y-%m}" if cargados_ else None}


# ---------------------------------------------------------------------------
# Para Valentina: solo totales, y sin montos si un lado tiene menos de 10
# ---------------------------------------------------------------------------

def _normal(texto: str) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(t.split())


def para_valentina(a: dict) -> dict:
    """Una acción como la ve Valentina. Pura."""
    salida = {k: a[k] for k in ("nombre", "que", "canal", "desde", "hasta", "estado", "recibieron", "control")}
    salida["grupo"] = a["grupo"]["nombre"]
    if a.get("espera"):
        salida["espera"] = a["espera"]["texto"]
    if a.get("anulada"):
        salida["anulada"] = a["anulada"].get("motivo")
    if a.get("superpuesta"):
        salida["aviso"] = "Hubo otra acción al mismo grupo en fechas que se pisan: el resultado es el de las dos juntas."
    r = a.get("resultado")
    if r is None:
        return salida
    if min(a["recibieron"], a["control"]) < CHICO_PARA_VALENTINA:
        salida["resultado"] = {"nota": f"Un lado tiene menos de {CHICO_PARA_VALENTINA} clientes: no doy montos."}
        return salida
    venta = r["venta"]
    salida["resultado"] = {
        "mes": r["mes"], "texto": r.get("texto"), "veredicto": venta.get("veredicto"),
        "venta_por_cliente_por_mes": {k: venta.get(k) for k in ("r", "c", "diferencia", "desde", "hasta", "minimo",
                                                                 "minimo_pct")},
        "grupo_chico": bool(venta.get("chico")), "total": venta.get("total"),
        "frecuencia_dias_por_mes": {k: r["frecuencia"].get(k) for k in ("r", "c", "diferencia", "desde", "hasta")},
        "siguieron_comprando_pct": {k: r["siguieron"].get(k) for k in ("r", "c", "diferencia", "desde", "hasta")},
        "riesgo_pct": ({"falta": r["riesgo"].get("texto")} if r["riesgo"].get("falta")
                       else {k: r["riesgo"].get(k) for k in ("r", "c", "diferencia", "desde", "hasta")}),
        "avisos": r.get("avisos") or [],
    }
    return salida


async def resumen_para_valentina(db: AsyncSession, buscar: str | None = None) -> dict:
    """Las acciones y sus resultados para Valentina (su herramienta en el chat y su cuenta de agente): hasta 10, las
    que coinciden con `buscar` por nombre o grupo, solo totales."""
    datos = await listar(db)
    if datos["preparando"]:
        return {"preparando": True, "acciones": [], "nota": "La sección de acciones se está preparando."}
    acciones = datos["acciones"]
    if buscar and buscar.strip():
        b = _normal(buscar)
        acciones = [a for a in acciones if b in _normal(a["nombre"]) or b in _normal(a["grupo"]["nombre"])]
    return {"total": len(acciones), "acciones": [para_valentina(a) for a in acciones[:MAX_PARA_VALENTINA]],
            "rendimiento": datos["rendimiento"], "regla": ef.REGLA}


# ---------------------------------------------------------------------------
# La ficha de un cliente: las acciones en las que estuvo
# ---------------------------------------------------------------------------

_LISTAS: "OrderedDict[int, tuple[array, array]]" = OrderedDict()
_EN_MEMORIA = {"ids": 0}


def _compacta(ids, marcas) -> tuple[array, array]:
    """Los ids en 4 bytes si todos entran (si no, en 8), y las marcas de control en 1."""
    n = len(ids)
    tipo = "I" if not n or (ids[0] >= 0 and ids[n - 1] < 2 ** 32) else "q"
    return array(tipo, ids), marcas if isinstance(marcas, array) and marcas.typecode == "B" else array("B", marcas)


def _recordar(i: int, ids, marcas) -> tuple[array, array]:
    lista = _compacta(ids, marcas)
    if len(lista[0]) > TOPE_IDS_EN_MEMORIA:
        return lista
    if i in _LISTAS:
        _EN_MEMORIA["ids"] -= len(_LISTAS.pop(i)[0])
    _LISTAS[i] = lista
    _EN_MEMORIA["ids"] += len(lista[0])
    while _EN_MEMORIA["ids"] > TOPE_IDS_EN_MEMORIA and _LISTAS:
        _viejo, (viejos, _c) = _LISTAS.popitem(last=False)
        _EN_MEMORIA["ids"] -= len(viejos)
    return lista


async def acciones_del_cliente(db: AsyncSession, id_cliente: int) -> list[dict]:
    """Las acciones (no anuladas) en las que estuvo un cliente y de qué lado. Las listas no cambian después de
    registrar, así que las ya leídas quedan en memoria (con tope)."""
    if not await hay_tablas(db):
        return []
    filas = (await db.execute(
        select(VipAccion.id, VipAccion.nombre, VipAccion.canal, VipAccion.desde, VipAccion.hasta,
               VipAccionResultado.accion_id)
        .outerjoin(VipAccionResultado, VipAccionResultado.accion_id == VipAccion.id)
        .where(VipAccion.anulada_at.is_(None)).order_by(VipAccion.desde.desc(), VipAccion.id.desc()).limit(MAX_LISTA)
    )).all()
    listas = {i: _LISTAS[i] for i, *_r in filas if i in _LISTAS}
    for i in listas:
        _LISTAS.move_to_end(i)
    faltan = [f[0] for f in filas if f[0] not in listas]
    if faltan:
        for i, blob in (await db.execute(select(VipAccion.id, VipAccion.lista).where(VipAccion.id.in_(faltan)))).all():
            listas[i] = _recordar(i, *leer_lista(blob))
    salida = []
    x = int(id_cliente)
    for i, nombre, canal, desde, hasta, medida in filas:
        ids, control = listas.get(i, (array("q"), array("B")))
        p = bisect_left(ids, x)
        if p < len(ids) and ids[p] == x:
            salida.append({"id": i, "nombre": nombre, "canal": canal, "desde": desde.isoformat(),
                           "hasta": hasta.isoformat(), "control": bool(control[p]),
                           "estado": "medida" if medida is not None else "esperando"})
    return salida


def ahora() -> datetime:
    return datetime.now(timezone.utc)
