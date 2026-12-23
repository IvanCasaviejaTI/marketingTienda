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
- Lo que encontraron la prueba en la plataforma y la revisión (22/12/2026):
  - Cada acción nueva a un grupo lleva su propio sorteo del control (`sorteo_del_grupo`, que usa también «Bajar lista»
    del grupo): con el mismo, la segunda arrancaba con los lados desparejos y arrastraba el efecto de la primera. Se
    avisa si los lados igual quedan desparejos (`ef.desparejos`).
  - La lista de una acción vieja se arma con el mes de antes de su inicio (`mes_para_la_lista`) y no se registra si
    sale de datos de después (`lista_posterior`) o si un lado queda con menos de 30 (`bloqueo_muy_chico`).
  - Una medida se corrige registrándola de nuevo con la misma lista (`registrar_de_nuevo`), no con el grupo de hoy.
  - No se mide con un mes de después cargado a medias (antes de que terminara o con una carga que no terminó:
    `carga_a_medias`); el aviso de una recarga sigue en la medida que rearma el perfil (`avisos_de_la_recarga`); el
    riesgo de un mes sin el detalle de productos dice que hay que volver a cargarlo (`riesgo_que_falta`).
  - Se pisan las del mismo sorteo que se miden con algún mes en común y tienen clientes en común (`superpuestas`), y
    en lo que rindieron juntas cuentan una vez; los segmentos van cada uno por su filtro (`rendimiento`).
  - A Valentina, hasta 10 vigentes (las anuladas solo se cuentan), primero las medidas.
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
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from sqlalchemy import func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.alcance import URUGUAY, hoy_en_uruguay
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


# Textos fijos que la pantalla traduce con su código (vip_textos.py, pedido #43).
AVISO_GRUPO_VACIO = "Ese grupo no tiene clientes."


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
    su huella y versión. Si cambia algo de lo que usa una acción, cambia la huella de su resultado. `a_medias`: los
    meses cuya última carga no sirve para medir (ver `carga_a_medias`)."""
    cargas: dict[date, int]
    perfiles: dict[date, str]
    a_medias: dict[date, dict] = field(default_factory=dict)


_PERFILES = "SELECT mes, huella, version FROM vip_cliente_perfil"


def carga_a_medias(mes: date, estado: str, terminada: datetime | None) -> dict | None:
    """Si la última carga de un mes no sirve para medir: no terminó (se cortó o todavía sube: «cargando») o terminó
    antes de que el mes terminara, en hora de Montevideo («antes»: el archivo trae solo una parte del mes, como avisa
    gestion_vip). None si sirve. Una carga «lista» sin hora de fin (de antes de anotarla) se toma como entera. Pura."""
    if estado != "lista":
        return {"motivo": "cargando"}
    if terminada is None:
        return None
    dia = terminada.astimezone(URUGUAY).date() if terminada.tzinfo else terminada.date()
    if dia < sumar_meses(mes, 1):
        return {"motivo": "antes", "dia": dia.isoformat()}
    return None


async def marcas(db: AsyncSession) -> Marcas:
    """Dos consultas chicas (vip_cargas y la marca de cada perfil, sin los datos)."""
    por_mes: dict[date, int] = {}
    ultima: dict[date, tuple] = {}
    for i, meses, estado, terminada in (await db.execute(
            select(VipCarga.id, VipCarga.meses, VipCarga.estado, VipCarga.terminada_at))).all():
        for m in meses or []:
            try:
                d = vip.mes_de(str(m))
            except ValueError:
                continue
            if estado == "lista":
                por_mes[d] = max(por_mes.get(d, 0), int(i))
            if d not in ultima or int(i) > ultima[d][0]:
                ultima[d] = (int(i), estado, terminada)
    a_medias = {d: x for d, (_i, estado, terminada) in ultima.items()
                if (x := carga_a_medias(d, estado, terminada)) is not None}
    if filtro_vip.hay_tabla_de_perfiles():
        filas = (await db.execute(text(_PERFILES))).all()
    else:
        try:
            async with db.begin_nested():
                filas = (await db.execute(text(_PERFILES))).all()
        except SQLAlchemyError:
            filas = []
    return Marcas(cargas=por_mes, perfiles={m: f"{h}.{v}" for m, h, v in filas}, a_medias=a_medias)


def a_medias_en(v: ef.Ventanas, m: Marcas) -> list[date]:
    """Los meses de D (lo de después) cuya última carga no sirve para medir. Pura."""
    return [x for x in v.despues if x in m.a_medias]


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
    if ef.desparejos(nr, nc):
        avisos.append("desparejos")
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


async def sin_detalle(db: AsyncSession, cache: dict) -> set[str]:
    """Los meses («2026-11») cargados sin el detalle de productos: su perfil no se arma nunca (el trabajo de la etapa 2
    sale de ahí). Una vez por vuelta (en `cache`) y solo si falta un perfil; si no se puede saber, ninguno."""
    if "sin_detalle" not in cache:
        from app.services.vip_resumenes import servicio  # noqa: PLC0415

        try:
            async with db.begin_nested():
                cache["sin_detalle"] = set((await servicio.estado(db)).get("sin_detalle") or [])
        except Exception as exc:  # noqa: BLE001  (el aviso no frena la medida)
            logger.warning("clientes_vip: no se pudo ver qué meses no tienen detalle: %s", type(exc).__name__)
            cache["sin_detalle"] = set()
    return cache["sin_detalle"]


def riesgo_que_falta(cierre: date, sin_detalle_: bool) -> dict:
    """El riesgo cuando no hay perfil del mes de cierre: llega solo cuando se arme o, si el mes se cargó sin el detalle
    de productos, cuando se vuelva a cargar con el detalle (si no, nunca llega). Pura."""
    if sin_detalle_:
        return {"falta": True, "sin_detalle": True, "mes": f"{cierre:%Y-%m}",
                "texto": (f"{nombre_mes(cierre).capitalize()} se cargó sin el detalle de productos: el riesgo sale del "
                          "perfil, que se arma con ese detalle, así que se suma cuando se vuelva a cargar el archivo "
                          "del mes con el detalle.")}
    return {"falta": True, "mes": f"{cierre:%Y-%m}", "texto": f"Se suma cuando se arme el perfil de {nombre_mes(cierre)}."}


def avisos_de_la_recarga(datos: dict, cargas: dict, previo: Previo | None, huella: str) -> None:
    """«recargado»: se volvió a cargar un mes de la medición y se midió de nuevo, con la fecha de la medida de antes.
    Después de cada carga, una acción se mide dos veces (al terminar la carga y cuando el trabajo de la etapa 2
    rearma el perfil del mes): la segunda ya ve las cargas nuevas, así que el aviso (y la fecha de la medida de antes de
    la recarga) siguen de la medida anterior. Pura."""
    if previo is None:
        return
    antes = previo.datos or {}
    if antes.get("cargas") not in (None, cargas):
        datos["avisos"].append("recargado")
        datos["medida_antes"] = previo.medida_at.isoformat() if previo.medida_at else None
    elif "recargado" in (antes.get("avisos") or []):
        datos["avisos"].append("recargado")
        datos["medida_antes"] = antes.get("medida_antes")
    elif previo.huella != huella:
        datos["medida_antes"] = previo.medida_at.isoformat() if previo.medida_at else None
    elif antes.get("medida_antes"):
        datos["medida_antes"] = antes["medida_antes"]


async def calcular(db: AsyncSession, accion_id: int, desde: date, hasta: date, blob: bytes, hoy: date, m: Marcas,
                   hay: set[date], previo: Previo | None, perfiles: dict, cache: dict | None = None) -> dict | None:
    """El resultado de una acción, sin guardarlo: una consulta (y los perfiles que falten). None si todavía no se
    puede medir (falta un mes de después, el de cierre no terminó o un mes de después tiene una carga a medias)."""
    v = ef.ventanas(desde, hasta)
    if hoy < v.termina or any(x not in hay for x in v.despues) or a_medias_en(v, m):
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
        riesgo = riesgo_que_falta(v.cierre, f"{v.cierre:%Y-%m}" in await sin_detalle(db, {} if cache is None else cache))
    cargas = {f"{x:%Y-%m}": m.cargas.get(x, 0) for x in sorted(set(v.despues) | set(antes))}
    datos = armar_datos(v, antes, g, riesgo, cargas)
    huella = huella_del_resultado(desde, hasta, m)
    avisos_de_la_recarga(datos, cargas, previo, huella)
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
            if (ef.se_puede_medir(v, cargados_, hoy) and not a_medias_en(v, m)
                    and huella_del_resultado(desde, hasta, m) != h):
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
        cache: dict = {}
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
                fila = await calcular(db, i, *fechas[i], listas.pop(i), hoy, m, hay, previos.get(i), perfiles, cache)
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


def mes_para_la_lista(mes: date | None, desde: date | None) -> date | None:
    """El mes con que se arma la lista de una acción: el que se pidió (el de la pantalla) si es de antes del mes de
    inicio; si no, el mes justo antes del inicio. Así una acción vieja registrada tarde se arma con los datos de cuando
    empezó y no con los de hoy, que ya pueden traer su efecto. Sin fechas, el que se pidió. Pura."""
    if desde is None:
        return mes
    tope = sumar_meses(desde.replace(day=1), -1)
    return tope if mes is None or mes > tope else mes


_DE_QUE = {"analisis": "el último análisis de Valentina", "mes_del_perfil": "el perfil de los clientes",
           "mes": "los datos"}


def lista_posterior(usado: dict, desde: date) -> dict | None:
    """Si la lista sale de datos del mes de inicio de la acción o de después: los que la recibieron ya pudieron cambiar
    (el grupo se arma con lo que hicieron), así que no sirve para medirla. Pasa con los grupos del análisis de Valentina
    (riesgo, dejaron y descubrieron: siempre con el último, que no se guarda mes a mes) o al corregir las fechas de una
    acción a antes de su lista. None si sirve. Pura."""
    inicio = desde.replace(day=1)
    peor = None
    for clave in ("analisis", "mes_del_perfil", "mes"):
        try:
            m = vip.mes_de(str(usado[clave]))
        except (KeyError, ValueError):
            continue
        if m >= inicio and (peor is None or m > peor[1]):
            peor = (clave, m)
    if peor is None:
        return None
    clave, m = peor
    como = ("Una acción a este grupo se registra antes de que Valentina publique el análisis del mes en que empieza."
            if clave == "analisis" else
            "Para una acción que empezó antes, registrala desde el grupo: la lista se arma con el mes de antes del "
            "inicio.")
    return {"motivo": "lista_posterior", "mes": f"{m:%Y-%m}", "de": clave,
            "texto": (f"La lista de este grupo sale de {_DE_QUE[clave]}, de {nombre_mes(m)}: es de cuando la acción ya "
                      f"había empezado (el {desde:%d/%m/%Y}), así que los que la recibieron ya pudieron cambiar y no "
                      f"sirve para medirla. {como}")}


def bloqueo_muy_chico(recibirian: int, control: int) -> dict | None:
    """Con menos de 30 de un lado (o nadie que reciba, o nadie de control) no se puede medir: no se registra. Pura."""
    if min(recibirian, control) >= ef.MINIMO_POR_LADO:
        return None
    return {"motivo": "muy_chico",
            "texto": (f"Con {control} de control y {recibirian} que reciben no se puede medir: hace falta al menos "
                      f"{ef.MINIMO_POR_LADO} de cada lado.")}


# ---------------------------------------------------------------------------
# El sorteo de cada acción
# ---------------------------------------------------------------------------

SORTEO = " · sorteo "


def ronda_de(base: str, clave: str) -> int | None:
    """De qué sorteo es la clave del control de una acción a ese grupo: 1 si es la del grupo, n si es «<grupo> · sorteo
    n» y None si es de otro grupo. Pura."""
    if clave == base:
        return 1
    resto = clave[len(base) + len(SORTEO):]
    if clave.startswith(base + SORTEO) and resto.isdigit():
        return int(resto)
    return None


def siguiente_sorteo(base: str, claves) -> str:
    """La clave del sorteo del control para la próxima acción a un grupo, de las claves de las acciones que ya tuvo
    (también las anuladas: una anulada pudo haberse mandado): la del grupo si no tuvo ninguna; si no, un sorteo nuevo
    (el siguiente al más alto). Con el mismo sorteo, una segunda acción al grupo arrancaba con los lados desparejos (la
    primera ya cambió quién está en el grupo: a los que la recibieron, por ejemplo, los sacó del riesgo) y medía
    también el efecto de la primera. Pura."""
    rondas = [r for c in claves if (r := ronda_de(base, c)) is not None]
    n = max(rondas) + 1 if rondas else 1
    return base if n == 1 else f"{base}{SORTEO}{n}"


async def acciones_al_grupo(db: AsyncSession, base: str) -> list[tuple]:
    """Las acciones a un grupo, de cualquier sorteo (también las anuladas), las más nuevas primero: (id, nombre, desde,
    hasta, clave del control, anulada). Una consulta chica (sin las listas)."""
    if not await hay_tablas(db):
        return []
    return [tuple(f[:5]) + (f[5] is not None,) for f in (await db.execute(
        select(VipAccion.id, VipAccion.nombre, VipAccion.desde, VipAccion.hasta, VipAccion.control_clave,
               VipAccion.anulada_at)
        .where(or_(VipAccion.control_clave == base, VipAccion.control_clave.startswith(base + SORTEO, autoescape=True)))
        .order_by(VipAccion.desde.desc(), VipAccion.id.desc())
    )).all()]


async def sorteo_del_grupo(db: AsyncSession, base: str) -> str:
    """La clave del sorteo del control para la próxima acción a ese grupo. La usa también «Bajar lista» del grupo: la
    lista que se baja es la que va a quedar guardada al registrar."""
    return siguiente_sorteo(base, [f[4] for f in await acciones_al_grupo(db, base)])


# ---------------------------------------------------------------------------
# Registrar, corregir una medida, la previa y la última descarga
# ---------------------------------------------------------------------------

async def registrar(db: AsyncSession, usuario_id: int | None, q: QueSeHizo, clave: str, mes: date | None,
                    filtro: filtro_vip.Filtro | None) -> VipAccion:
    """Registra una acción: rearma la lista del grupo como «Bajar lista» (con el mes de antes del inicio, si el que se
    pidió es posterior) y la congela con su grupo de control. No commitea. NoSePuede si un dato no va, si la lista es
    de después del inicio o si un lado queda con menos de 30; ValueError, FiltroInvalido o SinPerfil como
    ids_del_grupo."""
    validar(q)
    nombre_grupo, ids, usado = await gestion_vip.ids_del_grupo(db, clave, mes_para_la_lista(mes, q.desde), filtro)
    if not ids:
        raise NoSePuede("Ese grupo no tiene clientes")
    usado = dict(usado)
    base = usado.pop("control", None) or clave
    malo = lista_posterior(usado, q.desde)
    if malo is not None:
        raise NoSePuede(malo["texto"])
    control_clave = await sorteo_del_grupo(db, base)
    blob, orden, marcas_ = armar_lista(ids, control_clave)
    n_control = sum(marcas_)
    chico = bloqueo_muy_chico(len(orden) - n_control, n_control)
    if chico is not None:
        raise NoSePuede(chico["texto"])
    a = VipAccion(nombre=q.nombre, que=q.que, canal=q.canal, desde=q.desde, hasta=q.hasta, grupo_clave=clave,
                  filtro=filtro.clave() if filtro is not None and not filtro.vacio() else "",
                  grupo_nombre=nombre_grupo[:240], mes_grupo=_mes_del_grupo(usado), usado=usado,
                  control_clave=control_clave[:260], lista=blob, huella_lista=gestion_vip.huella(orden),
                  recibieron=len(orden) - n_control, control=n_control, creada_por_id=usuario_id)
    db.add(a)
    await db.flush()
    _recordar(a.id, orden, marcas_)
    return a


async def registrar_de_nuevo(db: AsyncSession, usuario_id: int | None, a: VipAccion, q: QueSeHizo) -> VipAccion:
    """Corregir una acción ya medida: otra acción con lo corregido y la misma lista (los mismos clientes y el mismo
    sorteo: la que se bajó y se cargó en Salesforce), no la del grupo de hoy. La de antes se anula aparte. No
    commitea. NoSePuede si un dato no va o si con las fechas nuevas la lista es de después del inicio."""
    validar(q)
    malo = lista_posterior(a.usado or {}, q.desde)
    if malo is not None:
        raise NoSePuede(malo["texto"])
    blob = await db.scalar(select(VipAccion.lista).where(VipAccion.id == a.id))
    nueva = VipAccion(nombre=q.nombre, que=q.que, canal=q.canal, desde=q.desde, hasta=q.hasta, grupo_clave=a.grupo_clave,
                      filtro=a.filtro, grupo_nombre=a.grupo_nombre, mes_grupo=a.mes_grupo,
                      usado={**(a.usado or {}), "de_accion": a.id}, control_clave=a.control_clave, lista=blob,
                      huella_lista=a.huella_lista, recibieron=a.recibieron, control=a.control, creada_por_id=usuario_id)
    db.add(nueva)
    await db.flush()
    _recordar(nueva.id, *leer_lista(blob))
    return nueva


async def ultima_descarga(db: AsyncSession, usuario_id: int, clave: str, filtro_clave: str) -> dict | None:
    """La última vez que esta persona bajó la lista de ese grupo (con ese filtro), del registro de descargas: la del
    grupo («Bajar lista») o la de una acción a ese grupo (si la anuló y la registra de nuevo desde el grupo, la lista
    nueva puede ser otra). Con la huella de la lista y la clave del sorteo con que se bajó."""
    mejor = None
    filas = (await db.execute(
        select(AuditLog.id, AuditLog.details, AuditLog.created_at)
        .where(AuditLog.user_id == usuario_id, AuditLog.action == "clientes_vip.grupo.bajar",
               AuditLog.resource_id == clave)
        .order_by(AuditLog.id.desc()).limit(10)
    )).all()
    for i, detalles, cuando in filas:
        detalles = detalles or {}
        if (detalles.get("filtro") or "") == filtro_clave and detalles.get("huella"):
            mejor = (i, {"huella": detalles["huella"], "clientes": detalles.get("clientes"), "cuando": _iso(cuando),
                         "control": detalles.get("control") or clave, "accion": None})
            break
    if await hay_tablas(db):
        bajadas = (await db.execute(
            select(AuditLog.id, AuditLog.resource_id, AuditLog.details, AuditLog.created_at)
            .where(AuditLog.user_id == usuario_id, AuditLog.action == "clientes_vip.accion.bajar")
            .order_by(AuditLog.id.desc()).limit(10)
        )).all()
        ids = {int(r) for _i, r, _d, _c in bajadas if str(r or "").isdigit()}
        de = {i: (g, f, cc, n) for i, g, f, cc, n in (await db.execute(
            select(VipAccion.id, VipAccion.grupo_clave, VipAccion.filtro, VipAccion.control_clave, VipAccion.nombre)
            .where(VipAccion.id.in_(ids)))).all()} if ids else {}
        for i, r, detalles, cuando in bajadas:
            x = de.get(int(r)) if str(r or "").isdigit() else None
            if x is None or x[0] != clave or (x[1] or "") != filtro_clave or not (detalles or {}).get("huella"):
                continue
            if mejor is None or i > mejor[0]:
                mejor = (i, {"huella": detalles["huella"], "clientes": detalles.get("clientes"), "cuando": _iso(cuando),
                             "control": x[2], "accion": x[3]})
            break
    return mejor[1] if mejor else None


async def previa(db: AsyncSession, usuario_id: int, clave: str, mes: date | None, filtro: filtro_vip.Filtro | None,
                 desde: date | None = None, hasta: date | None = None) -> dict:
    """Antes de registrar: cuántos recibirían y cuántos son de control (con el sorteo que le va a tocar) y, con los
    últimos meses cargados de esa lista (tantos como dura la medición), el efecto mínimo que se va a poder ver y cuántos
    harían falta por grupo para ver uno de 5%. Si no se va a poder registrar (`bloqueo`: la lista es de después del
    inicio o un lado queda con menos de 30), si los lados quedaron desparejos, las otras acciones a este grupo que se
    miden con los mismos meses y si la lista o el sorteo cambiaron desde la última vez que esta persona la bajó. Sin
    ids."""
    nombre_grupo, ids, usado = await gestion_vip.ids_del_grupo(db, clave, mes_para_la_lista(mes, desde), filtro)
    usado = dict(usado)
    base = usado.pop("control", None) or clave
    filtro_clave = filtro.clave() if filtro is not None and not filtro.vacio() else ""
    salida = {"grupo": {"clave": clave, "nombre": nombre_grupo, "tipo": ef.tipo_de_grupo(clave), "filtro": filtro_clave,
                        "mes": usado.get("mes_del_perfil") or usado.get("mes") or usado.get("analisis")},
              "recibirian": 0, "control": 0, "meses": [], "venta": None, "para_5": None, "aviso": None,
              "cambio": None, "huella": gestion_vip.huella(ids) if ids else None, "bloqueo": None,
              "desparejos": False, "sorteo": 1, "anteriores": [], "otras": []}
    if not ids:
        salida["aviso"] = AVISO_GRUPO_VACIO
        return salida
    if desde is not None:
        salida["bloqueo"] = lista_posterior(usado, desde)
    todas = await acciones_al_grupo(db, base)
    control_clave = siguiente_sorteo(base, [f[4] for f in todas])
    anteriores = [f for f in todas if not f[5]]
    salida["sorteo"] = ronda_de(base, control_clave) or 1
    salida["anteriores"] = [{"nombre": n, "desde": d.isoformat(), "hasta": h.isoformat()}
                            for _i, n, d, h, _c, _a in anteriores[:3]]
    if desde is not None and hasta is not None:
        try:
            mios = set(ef.ventanas(desde, hasta).despues)
        except ValueError:
            mios = set()
        salida["otras"] = [{"nombre": n, "desde": d.isoformat(), "hasta": h.isoformat()}
                           for _i, n, d, h, _c, _a in anteriores if mios & set(ef.ventanas(d, h).despues)][:3]
    _blob, orden, marcas_ = armar_lista(ids, control_clave)
    salida["control"] = sum(marcas_)
    salida["recibirian"] = len(orden) - salida["control"]
    salida["desparejos"] = ef.desparejos(salida["recibirian"], salida["control"])
    if salida["bloqueo"] is None:
        salida["bloqueo"] = bloqueo_muy_chico(salida["recibirian"], salida["control"])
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
    if ultima is not None and (ultima["huella"] != salida["huella"] or ultima["control"] != control_clave):
        salida["cambio"] = {"cuando": ultima["cuando"], "clientes": ultima["clientes"], "accion": ultima["accion"],
                            "sorteo": ultima["huella"] == salida["huella"]}
    return salida


# ---------------------------------------------------------------------------
# La lista de acciones (sin ids) y lo que rindieron juntas
# ---------------------------------------------------------------------------

def _iso(x) -> str | None:
    return x.isoformat() if x is not None else None


def estado_de(anulada: bool, medida: bool) -> str:
    return "anulada" if anulada else "medida" if medida else "esperando"


def texto_a_medias(meses: list[date], a_medias: dict) -> str:
    """Por qué espera una cuyo mes ya está cargado, pero a medias. Pura."""
    partes = []
    for x in meses:
        d = a_medias[x]
        if d.get("motivo") == "antes" and d.get("dia"):
            dia = date.fromisoformat(d["dia"])
            partes.append(f"{nombre_mes(x).capitalize()} se cargó el {dia.day}/{dia.month}/{dia.year}, antes de que "
                          "terminara el mes (el archivo trae solo una parte): se mide cuando se cargue entero.")
        else:
            partes.append(f"La carga de {nombre_mes(x)} no terminó (se cortó o todavía está subiendo): se mide cuando "
                          "termine.")
    return " ".join(partes)


def espera_de(desde: date, hasta: date, cargados_: set[date], hoy: date, a_medias: dict | None = None) -> dict:
    """En qué está una que todavía no se midió: el mes que la cierra, si ya terminó, qué meses faltan cargar y cuáles
    se cargaron a medias (antes de que terminara el mes o con una carga que no terminó)."""
    v = ef.ventanas(desde, hasta)
    termino, faltan = ef.lo_que_falta(v, cargados_, hoy)
    a_medias = a_medias or {}
    medias = [x for x in v.despues if x in a_medias and x not in faltan]
    lista = termino and not faltan and not medias
    if lista:
        texto = "Ya se puede medir: se mide sola en unos minutos."
    elif termino and not faltan:
        texto = texto_a_medias(medias, a_medias)
    else:
        texto = ef.texto_de_espera(v, faltan, termino)
    return {"mes": f"{v.cierre:%Y-%m}", "termino": termino, "faltan": [f"{x:%Y-%m}" for x in faltan],
            "a_medias": [{"mes": f"{x:%Y-%m}", **a_medias[x]} for x in medias], "lista": lista, "texto": texto}


def superpuestas(filas: list[dict], comparten=None) -> dict[int, list[int]]:
    """Las acciones (no anuladas) con el mismo sorteo (la misma clave del control), algún mes de la medición en común
    (lo de después: los datos son por mes, así que no importan las fechas exactas) y clientes en común: los que
    recibieron una recibieron la otra, así que el resultado de cada una es el de las dos juntas. `comparten(a, b)`: si
    las listas de a y b tienen algún cliente en común (sin él, se supone que sí). Pura."""
    por: dict[str, list[dict]] = {}
    for f in filas:
        if f["estado"] != "anulada":
            por.setdefault(f["_control_clave"], []).append(f)
    salida: dict[int, list[int]] = {}
    for grupo in por.values():
        for k, a in enumerate(grupo):
            for b in grupo[k + 1:]:
                if a["_despues"] & b["_despues"] and (comparten is None or comparten(a["id"], b["id"])):
                    salida.setdefault(a["id"], []).append(b["id"])
                    salida.setdefault(b["id"], []).append(a["id"])
    return {i: sorted(x) for i, x in salida.items()}


def _venta(f: dict) -> tuple:
    v = f["resultado"]["venta"]
    return v.get("diferencia"), v.get("ee")


def rendimiento(filas: list[dict]) -> dict:
    """Lo que rindieron las acciones medidas y no anuladas, todas juntas y por tipo de grupo (DerSimonian-Laird),
    sobre la venta por cliente por mes. Las que se midieron juntas (`superpuesta`: el mismo sorteo, los mismos meses y
    clientes en común) son la misma evidencia: cuentan una vez (la primera registrada), si no el rango quedaba más
    angosto de lo que es. Los segmentos del filtro van además uno por uno (`por_segmento`, por la clave del filtro):
    lo que rindió en un segmento no dice nada de otro. `medidas`: las que entran (con rango); `sin_rango`: las medidas
    muy chicas para medir. Pura."""
    medidas = sorted((f for f in filas if f["estado"] == "medida" and f.get("resultado")), key=lambda f: f["id"])
    por_id = {f["id"]: f for f in medidas}
    vistas: set[int] = set()
    unicas = []
    for f in medidas:
        if f["id"] in vistas:
            continue
        pila = [f["id"]]
        while pila:
            i = pila.pop()
            if i not in vistas:
                vistas.add(i)
                pila.extend(j for j in (por_id[i].get("superpuesta") or []) if j in por_id)
        unicas.append(f)
    con_rango = [f for f in unicas if _venta(f)[0] is not None and (_venta(f)[1] or 0) > 0]
    sin_rango = [f for f in unicas if f not in con_rango]
    por_tipo = {}
    for tipo in ef.TIPOS:
        x = ef.combinar([_venta(f) for f in con_rango if f["grupo"]["tipo"] == tipo])
        if x is not None:
            por_tipo[tipo] = x
    por_segmento = {}
    for clave in sorted({f["grupo"].get("filtro") or "" for f in con_rango if f["grupo"]["tipo"] == "segmento"}):
        x = ef.combinar([_venta(f) for f in con_rango
                         if f["grupo"]["tipo"] == "segmento" and (f["grupo"].get("filtro") or "") == clave])
        if x is not None:
            por_segmento[clave] = x
    sin_rango_por_tipo = {}
    for f in sin_rango:
        sin_rango_por_tipo[f["grupo"]["tipo"]] = sin_rango_por_tipo.get(f["grupo"]["tipo"], 0) + 1
    return {"todas": ef.combinar([_venta(f) for f in con_rango]), "por_tipo": por_tipo, "por_segmento": por_segmento,
            "medidas": len(con_rango), "sin_rango": len(sin_rango), "sin_rango_por_tipo": sin_rango_por_tipo,
            "juntas": len(medidas) - len(unicas)}


RENDIMIENTO_VACIO = {"todas": None, "por_tipo": {}, "por_segmento": {}, "medidas": 0, "sin_rango": 0,
                     "sin_rango_por_tipo": {}, "juntas": 0}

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


# Si dos listas tienen clientes en común: las listas no cambian después de registrar, así que se mira una vez por par
# (un bool por par: hasta 10.000 pares, unos 1,5 MB).
_COMPARTEN: "OrderedDict[tuple[int, int], bool]" = OrderedDict()
TOPE_PARES = 10_000


async def _superpuestas(db: AsyncSession, filas: list[dict]) -> dict[int, list[int]]:
    """Las que se pisan, mirando los clientes en común solo de las candidatas (mismo sorteo y algún mes en común: casi
    nunca hay, porque cada acción nueva a un grupo lleva su propio sorteo) y una sola vez por par: después, de memoria
    (con 100 acciones, la lista sigue en unos 7 ms)."""
    candidatas = superpuestas(filas)
    if not candidatas:
        return {}
    pares = {(min(a, b), max(a, b)) for a, otras in candidatas.items() for b in otras}
    faltan = sorted({i for par in pares if par not in _COMPARTEN for i in par})
    if faltan:
        listas = await _listas(db, faltan)
        conjuntos: dict[int, set] = {}
        for a, b in sorted(pares):
            if (a, b) in _COMPARTEN or a not in listas or b not in listas:
                continue
            if a not in conjuntos:
                conjuntos[a] = set(listas[a][0])
            _COMPARTEN[(a, b)] = not conjuntos[a].isdisjoint(listas[b][0])
        while len(_COMPARTEN) > TOPE_PARES:
            _COMPARTEN.popitem(last=False)
    return superpuestas(filas, lambda a, b: _COMPARTEN.get((min(a, b), max(a, b)), True))


async def listar(db: AsyncSession, usuario_id: int | None = None, puede_cargar: bool = False) -> dict:
    """La sección «Acciones»: cada una con lo que se hizo, el grupo, cuántos recibieron y cuántos de control, el
    estado (esperando el mes, medida o anulada) y el resultado; y lo que rindieron todas juntas. Sin ningún id de
    cliente, en dos consultas más la de los meses cargados (y, si dos se pisan, sus listas)."""
    if not await hay_tablas(db):
        return {"preparando": True, "acciones": [], "rendimiento": dict(RENDIMIENTO_VACIO), "regla": ef.REGLA,
                "hay_para_medir": False}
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
            "espera": espera_de(desde, hasta, cargados_, hoy, m.a_medias) if estado == "esperando" else None,
            "anulada": {"cuando": _iso(anulada), "motivo": motivo} if anulada is not None else None,
            "resultado": {**datos, "medida": _iso(medida)} if datos is not None else None,
            "puede_editar": estado == "esperando" and (propia or puede_cargar),
            # Ya medida: se corrige registrándola de nuevo con la misma lista (/acciones/{id}/rehacer).
            "puede_rehacer": estado == "medida" and (propia or puede_cargar),
            "puede_anular": estado != "anulada" and (propia or puede_cargar),
            "_control_clave": control_clave, "_despues": frozenset(ef.ventanas(desde, hasta).despues),
        })
    pisadas = await _superpuestas(db, salida)
    for a in salida:
        a["superpuesta"] = pisadas.get(a["id"], [])
        for k in ("_control_clave", "_despues"):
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


AVISO_SUPERPUESTA = ("Hubo otra acción al mismo grupo, con el mismo sorteo y algún mes de la medición en común: el "
                     "resultado es el de las dos juntas.")


def para_valentina(a: dict) -> dict:
    """Una acción como la ve Valentina. Una anulada, sin su resultado (no cuenta). Pura."""
    salida = {k: a[k] for k in ("nombre", "que", "canal", "desde", "hasta", "estado", "recibieron", "control")}
    salida["grupo"] = a["grupo"]["nombre"]
    if a.get("espera"):
        salida["espera"] = a["espera"]["texto"]
    if a.get("anulada"):
        salida["anulada"] = a["anulada"].get("motivo")
        return salida
    if a.get("superpuesta"):
        salida["aviso"] = AVISO_SUPERPUESTA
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
    """Las acciones y sus resultados para Valentina (su herramienta en el chat y su cuenta de agente): hasta 10 de las
    vigentes (las anuladas no ocupan lugar: solo se cuentan), primero las medidas y las más nuevas; con `buscar`, las
    que coinciden por nombre o grupo. Solo totales."""
    datos = await listar(db)
    if datos["preparando"]:
        return {"preparando": True, "acciones": [], "nota": "La sección de acciones se está preparando."}
    acciones = datos["acciones"]
    if buscar and buscar.strip():
        b = _normal(buscar)
        acciones = [a for a in acciones if b in _normal(a["nombre"]) or b in _normal(a["grupo"]["nombre"])]
    vigentes = [a for a in acciones if a["estado"] != "anulada"]
    orden = [a for a in vigentes if a["estado"] == "medida"] + [a for a in vigentes if a["estado"] != "medida"]
    salida = {"total": len(vigentes), "medidas": sum(a["estado"] == "medida" for a in vigentes),
              "anuladas": len(acciones) - len(vigentes),
              "acciones": [para_valentina(a) for a in orden[:MAX_PARA_VALENTINA]],
              "rendimiento": datos["rendimiento"], "regla": ef.REGLA}
    if len(orden) > MAX_PARA_VALENTINA:
        salida["nota"] = (f"Hay {len(orden)} acciones vigentes: van {MAX_PARA_VALENTINA}, primero las medidas y las "
                          "más nuevas. Para otra, buscala por su nombre o su grupo.")
    return salida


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


async def _listas(db: AsyncSession, ids) -> dict[int, tuple[array, array]]:
    """Las listas de esas acciones: las ya leídas, de memoria; las demás, de la base en una consulta (y quedan)."""
    listas = {i: _LISTAS[i] for i in ids if i in _LISTAS}
    for i in listas:
        _LISTAS.move_to_end(i)
    faltan = [i for i in ids if i not in listas]
    if faltan:
        for i, blob in (await db.execute(select(VipAccion.id, VipAccion.lista).where(VipAccion.id.in_(faltan)))).all():
            listas[i] = _recordar(i, *leer_lista(blob))
    return listas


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
    listas = await _listas(db, [f[0] for f in filas])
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
