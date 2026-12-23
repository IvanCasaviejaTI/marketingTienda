"""Clientes VIP, etapa 5, del lado de la API (Carolina Andreani y Emilia Perdomo, tarjeta #19). Sin numpy.

Lo pesado lo arma el trabajo aparte (vip_resumenes/calculo.py y etapa5.py) y queda en vip_resumen («dias:», «margen:»,
«oportunidades:» y «estados:» de cada mes, sin ids) y en vip_cliente_oportunidad (lo de cada cliente del último mes,
con ids). Acá se lee eso y, a lo sumo, se cruza con algo vivo, en milisegundos:

- los días: los eventos del Calendario sobre la venta diaria (clientes_vip_eventos: la base de cada día sin los días
  de evento) — guardado por versión hasta que cambia el bloque o el Calendario de ese mes;
- el margen: el del bloque; sin margen por artículo, lo que hay por categoría (volumen, mezcla y tasa) y el «Acá va»;
- las oportunidades y las ofertas de un grupo del filtro general: el perfil del mes (etapa 3) con el blob de cada
  cliente; la billetera (cuánto gastan afuera) si alguien la cargó, y si no, el «Acá va» con el techo estimado;
- los escenarios del cierre del año (clientes_vip_escenarios, puro) con las acciones medidas de la etapa 4;
- los estados mes a mes de un grupo (la matriz de sus clientes; lo esperado, con la P de todos).

Nada de un cliente en el registro ni en lo que lee Valentina: solo totales, y sin montos de un grupo ni de una parte
de un grupo (una categoría, un estado, un segmento) con menos de 10 clientes (tapar_chicas).
Todo lo estimado sale con «estimacion: true» y su regla. Sin promociones.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import clientes_vip as vip
from app.services import clientes_vip_escenarios as esc
from app.services import clientes_vip_eventos as ev
from app.services import clientes_vip_filtro as filtro_vip
from app.services.clientes_vip_reglas import dias_del_mes, nombre_mes, sumar_meses
from app.services.vip_resumenes import dias as dias_
from app.services.vip_resumenes import oportunidad as op
from app.services.vip_resumenes import perfil as pf
from app.services.vip_resumenes import reglas

logger = logging.getLogger(__name__)

GRUPO_CHICO = filtro_vip.GRUPO_CHICO
TOPE_GUARDADOS = 24
SECCIONES = ("dias", "margen", "oportunidades", "ofertas", "escenarios", "estados")
PREPARANDO = "La etapa 5 de Clientes VIP se está preparando: probá de nuevo en unos minutos."
# El camino real en la pantalla (23/12/2026): «Cargar archivo» (en Datos y arriba de cada herramienta) pregunta qué se
# va a cargar; los nombres de cada opción son los de clientesVip.carga.que en frontend/lib/locales/es.json.
COMO_BILLETERA = ("Subir el gasto mensual total (con lo que gastan afuera, sin IVA) por cliente o por segmento en "
                  "Clientes VIP › Datos › Cargar archivo › El gasto total, con lo de afuera, con su fuente (una encuesta, "
                  "un estudio de mercado).")
GRUPO_CHICO_TEXTO = (f"El grupo tiene menos de {GRUPO_CHICO} clientes: no se dan montos (sería describir a esos "
                     "clientes). Probá con un grupo más grande.")
# La de antes del 22/12/2026 (la de abajo la reemplazó): la traen los resúmenes guardados antes y la pantalla la
# traduce igual (vip_textos.py).
REGLA_SOW_DE_ANTES = ("La parte de la billetera (share of wallet) es el gasto VIP mensual (12 meses ÷ 12) sobre el gasto mensual "
                      "total de la fuente. «Gasto afuera» es lo que la fuente dice que gastan de más que en Tienda "
                      "Inglesa. Si pasa de 100%, puede ser que la fuente venga con IVA o sea anual: se avisa.")
NO_SE_FILTRA = {
    "primera_compra": "No se filtra: las primeras compras y los puentes son de todos los clientes VIP.",
    "puentes": "No se filtra: los puentes se miden con todos los clientes VIP (con un grupo quedan muy pocos casos).",
    "techo_por_quintil": "Con filtro, el techo va sumado para el grupo.",
}


# Textos fijos que la pantalla traduce con su código (vip_textos.py, pedido #43).
AVISO_CASCADA_DE_LA_CATEGORIA = ("La cascada es la de esta categoría sola (su volumen y su mezcla, los de sus artículos). El índice "
                                 "de cantidades, la cobertura y los saltos de precio son del mes entero: no van acá.")
AVISO_CELDAS_CHICAS = "Las celdas con menos de 10 clientes van sin Δventa."
AVISO_SEGMENTO_MAS_DE_100 = "Algún segmento da más de 100%: puede ser que la fuente venga con IVA o sea anual."
AVISO_OPORTUNIDADES_SIN_ARMAR = "Las oportunidades de cada cliente todavía no están armadas."
AVISO_CLIENTE_MAS_DE_100 = ("Da más de 100%: gasta más en Tienda Inglesa que el total que dice la fuente. Puede ser que la "
                            "fuente venga con IVA, sea anual o sea de otro período.")
AVISO_ENTRO_A_LA_LISTA = ("Del grupo de este mes: la fila «Entró a la lista» son los del grupo que no estaban en la lista el "
                          "mes anterior. «Salió de la lista» no aplica (el grupo se arma con los de este mes).")
AVISO_MATRIZ_DE_TODOS = ("Con la matriz de todos los clientes VIP (P), sin las entradas a la lista y sin rango: un grupo "
                         "tiene muy pocos casos para armar la suya.")


class SinBloque(Exception):
    """Lo que pide no está armado todavía (409, con el motivo)."""

    def __init__(self, estado: str, mensaje: str):
        super().__init__(mensaje)
        self.estado, self.mensaje = estado, mensaje


class Preparando(Exception):
    """Las tablas de la 0130 todavía no están (la migración corre con el servidor ya atendiendo): 503."""


def _huella_del_codigo() -> str:
    h = hashlib.sha256()
    for archivo in (__file__, esc.__file__, ev.__file__, dias_.__file__, op.__file__):
        try:
            h.update(Path(archivo).read_bytes())
        except OSError:
            h.update(datetime.now(timezone.utc).isoformat().encode())
    return h.hexdigest()[:16]


CODIGO = _huella_del_codigo()


def _r(x, d: int = 1):
    return None if x is None else round(x, d)


def _texto_mes(m: date) -> str:
    return m.strftime("%Y-%m")


# ---------------------------------------------------------------------------
# Las tablas y lo guardado
# ---------------------------------------------------------------------------

_HAY = {"vista": False}


async def hay_tablas(db: AsyncSession) -> bool:
    """Si ya están las tablas de la 0130. Hasta verlas una vez, en un punto de guardado (si fallan, el pedido sigue)."""
    if _HAY["vista"]:
        return True
    try:
        async with db.begin_nested():
            for tabla in ("vip_etapa5_guardada", "vip_cliente_oportunidad", "vip_billetera_cliente",
                          "vip_billetera_segmento", "vip_cargas_externas", "vip_dia_canal", "vip_costo_mes"):
                await db.execute(text(f"SELECT 1 FROM {tabla} LIMIT 0"))
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: todavía no están las tablas de la etapa 5 (%s)", type(exc).__name__)
        return False
    _HAY["vista"] = True
    return True


async def con_tablas(db: AsyncSession) -> None:
    if not await hay_tablas(db):
        raise Preparando(PREPARANDO)


def _comprimir(datos: dict) -> bytes:
    return gzip.compress(json.dumps(datos, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8"),
                         compresslevel=4, mtime=0)


async def _guardado(db: AsyncSession, version: str, clave: str) -> dict | None:
    cuerpo = (await db.execute(text("SELECT cuerpo FROM vip_etapa5_guardada WHERE version = :v AND clave = :c"),
                               {"v": version, "c": clave})).scalar()
    return None if cuerpo is None else json.loads(gzip.decompress(bytes(cuerpo)))


_GUARDAR = """
WITH viejos AS (
    DELETE FROM vip_etapa5_guardada
    WHERE (clave = :clave AND version <> :version)
       OR (version, clave) NOT IN (SELECT version, clave FROM vip_etapa5_guardada ORDER BY creado DESC LIMIT :quedan)
)
INSERT INTO vip_etapa5_guardada (version, clave, cuerpo, creado) VALUES (:version, :clave, :cuerpo, clock_timestamp())
ON CONFLICT (version, clave) DO NOTHING
"""


async def _guardar(db: AsyncSession, version: str, clave: str, datos: dict) -> None:
    """Lo guarda (y borra lo de otras versiones de esa clave y lo que pasa del tope). Si no se puede, sigue."""
    try:
        async with db.begin_nested():
            await db.execute(text(_GUARDAR), {"version": version, "clave": clave[:200], "cuerpo": _comprimir(datos),
                                              "quedan": TOPE_GUARDADOS - 1})
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: no se pudo guardar lo de la etapa 5 (%s)", type(exc).__name__)


def _version(*partes) -> str:
    return hashlib.md5("|".join(str(p) for p in (CODIGO, *partes)).encode()).hexdigest()


# ---------------------------------------------------------------------------
# Leer un bloque del mes
# ---------------------------------------------------------------------------

_BLOQUE = """
SELECT u.ultimo, COALESCE(CAST(:mes AS date), u.ultimo),
       EXISTS (SELECT 1 FROM vip_cliente_mes WHERE mes = COALESCE(CAST(:mes AS date), u.ultimo)),
       r.datos, r.huella, r.created_at
FROM (SELECT max(mes) AS ultimo FROM vip_cliente_mes) u
LEFT JOIN vip_resumen r ON r.clave = :prefijo || to_char(COALESCE(CAST(:mes AS date), u.ultimo), 'YYYY-MM')
"""
_QUE = {"dias": "La venta por día", "margen": "El margen por artículo", "oportunidades": "Las oportunidades",
        "estados": "Los estados mes a mes"}
_MENSAJES = {
    "armandose": "{que} de {mes} se está armando (unos minutos).",
    "esperando_turno": "{que} de {mes} espera su turno (corre otro trabajo pesado): unos minutos.",
    "pendiente": "{que} de {mes} todavía no está armado: se arma solo en unos minutos (o en la revisión de cada hora).",
    "esperando_memoria": "{que} de {mes} espera a que baje la memoria del servidor: se vuelve a probar en la revisión "
                         "de cada hora.",
    "fallo": "No se pudo armar: {que_min} de {mes}. Ya quedó anotado: se vuelve a armar con la próxima carga o con "
             "«Rearmar los bloques».",
    "sin_detalle": "{Mes} se cargó sin el detalle de productos, que es de donde sale esto: hay que volver a cargar el "
                   "archivo del mes para tenerlo.",
    "fuera": "{que} se arma para los últimos {n} meses cargados: {mes} quedó afuera.",
    "solo_ultimos": "{que} se arman para el último mes cargado y quedan los 2 anteriores: {mes} no las tiene.",
    "no_armadas": ("{que} de {mes} no se armaron: se arman cuando un mes es el último cargado y quedan mientras sea uno "
                   "de los 3 últimos, salvo que ese mes se vuelva a cargar o cambien las reglas. {Mes} ya no era el "
                   "último cuando se armaron las primeras (o se volvió a cargar después): tiene las de {ultimo}."),
}


async def _sin_bloque(db: AsyncSession, mes: date, bloque: str, ultimo: date | None) -> SinBloque:
    from app.services.vip_resumenes import servicio  # noqa: PLC0415

    est = await servicio.estado(db)
    texto = _texto_mes(mes)
    pendiente = texto in est["pendientes"] or texto in est["desactualizados"]
    if bloque == "oportunidades" and ultimo is not None and mes < sumar_meses(ultimo, -(reglas.MESES_OPORTUNIDAD - 1)):
        cual = "solo_ultimos"
    elif texto in est["sin_detalle"]:
        cual = "sin_detalle"
    elif bloque == "oportunidades" and ultimo is not None and mes < ultimo:
        # Las de los 2 meses anteriores al último no se rearman: si no están, no van a aparecer solas.
        cual = "no_armadas"
    elif pendiente or texto in est["listos"]:
        cual = est["estado"] if est["estado"] != "al_dia" else "pendiente"
    else:
        cual = "fuera"
    que = _QUE[bloque]
    return SinBloque(cual, _MENSAJES[cual].format(que=que, que_min=que[0].lower() + que[1:], mes=nombre_mes(mes),
                                                  Mes=nombre_mes(mes).capitalize(), n=est["meses_con_informe"],
                                                  ultimo=nombre_mes(ultimo) if ultimo is not None else ""))


async def leer_bloque(db: AsyncSession, mes: date | None, bloque: str) -> tuple[date, date, dict, str]:
    """(mes, último mes cargado, el bloque, su marca). ValueError (404) si no hay datos o el mes no está cargado;
    SinBloque (409) si el bloque de ese mes todavía no está."""
    fila = (await db.execute(text(_BLOQUE), {"mes": mes, "prefijo": bloque + ":"})).first()
    ultimo, mes_, cargado, datos, huella, creado = fila
    if ultimo is None:
        raise ValueError("Todavía no hay datos cargados")
    if not cargado:
        raise ValueError(f"No hay datos de {nombre_mes(mes_)}")
    if datos is None:
        raise await _sin_bloque(db, mes_, bloque, ultimo)
    return mes_, ultimo, json.loads(gzip.decompress(bytes(datos))), f"{huella},{creado}"


# ---------------------------------------------------------------------------
# Días y canal, con los eventos del Calendario
# ---------------------------------------------------------------------------

_CALENDARIO = f"""
SELECT md5(coalesce(string_agg(concat_ws('~', id, banda, nombre, desde, hasta), '|' ORDER BY id), ''))
FROM calendario_barras WHERE mundo = '{ev.MUNDO}' AND seccion = '{ev.SECCION}' AND desde < :fin AND hasta >= :mes
"""
_BARRAS = f"""
SELECT banda, nombre, desde, hasta FROM calendario_barras
WHERE mundo = '{ev.MUNDO}' AND seccion = '{ev.SECCION}' AND desde < :fin AND hasta >= :mes
ORDER BY desde, hasta, banda, nombre, id
"""


def eventos_sobre_la_venta(b: dict, barras: list, mes: date) -> dict:
    """La venta de cada día con su base (el promedio de su mismo día de la semana en el mes, sin los días con una acción
    del Calendario ni un Mega evento) y las acciones de ese día, y las acciones del mes medidas (clientes_vip_eventos).
    Pura."""
    filas = b["diaria"]["filas"]
    venta = {date.fromisoformat(f[0]): float(f[2]) for f in filas}
    agrupado = ev.agrupar(barras, mes)
    ev.medir(agrupado, venta, {})
    del_dia: dict[date, list[str]] = {}
    con_evento: set[date] = set()
    for g in agrupado["grupos"]:
        for e in g["eventos"]:
            for d in e["_dias"]:
                del_dia.setdefault(d, []).append(e["nombre"])
                con_evento.add(d)
    base_dias: dict[int, list[float]] = {}
    for d, v in venta.items():
        if d not in con_evento:
            base_dias.setdefault(d.weekday(), []).append(v)
    salida = []
    for f in filas:
        d = date.fromisoformat(f[0])
        xs = base_dias.get(d.weekday())
        base = sum(xs) / len(xs) if xs else None
        salida.append([*f, round(base) if base is not None else None,
                       round(100 * (f[2] / base - 1), 1) if base else None, sorted(del_dia.get(d, []))])
    ev.sin_internos(agrupado)
    return {"diaria": {**b["diaria"], "columnas": [*b["diaria"]["columnas"], "base", "contra_base_pct", "eventos"],
                       "filas": salida, "dias_sin_evento": sum(len(x) for x in base_dias.values())},
            "eventos": {**agrupado, "regla": ev.REGLA_VENTA, "estimacion": True}}


async def dias(db: AsyncSession, mes: date | None) -> dict:
    """El bloque «dias:» del mes con los eventos del Calendario sobre la venta diaria. Guardado por versión (cambia con
    el bloque y con el Calendario de ese mes)."""
    mes, ultimo, b, marca = await leer_bloque(db, mes, "dias")
    b = {**b, "ultimo_mes": _texto_mes(ultimo)}
    if not (b.get("diaria") or {}).get("disponible"):
        return {**b, "eventos": None}
    fin = sumar_meses(mes, 1)
    cal = (await db.execute(text(_CALENDARIO), {"mes": mes, "fin": fin})).scalar()
    version = _version("dias", marca, cal)
    clave = f"dias:{_texto_mes(mes)}"
    guardado = await _guardado(db, version, clave)
    if guardado is not None:
        return guardado
    barras = [tuple(f) for f in (await db.execute(text(_BARRAS), {"mes": mes, "fin": fin})).all()]
    salida = {**b, **eventos_sobre_la_venta(b, barras, mes)}
    await _guardar(db, version, clave, salida)
    return salida


# ---------------------------------------------------------------------------
# Margen
# ---------------------------------------------------------------------------

async def _margen_por_categoria(db: AsyncSession, mes: date, comp: date) -> dict | None:
    """Lo que hay sin margen por artículo: la descomposición por categoría (volumen, mezcla y tasa) de la etapa 1."""
    from app.services.clientes_vip_gestion import descomponer_margen  # noqa: PLC0415

    filas = (await db.execute(text("SELECT mes, valor, venta, margen FROM vip_mes_dimension WHERE dimension = "
                                   "'categoria' AND mes IN (:a, :b)"), {"a": mes, "b": comp})).all()
    por: dict[str, list[float]] = {}
    for m, valor, v, mg in filas:
        x = por.setdefault(valor, [0.0, 0.0, 0.0, 0.0])
        if m == mes:
            x[0], x[1] = float(v), float(mg)
        else:
            x[2], x[3] = float(v), float(mg)
    if not por:
        return None
    return descomponer_margen({k: tuple(x) for k, x in por.items()}, dias_del_mes(mes) / dias_del_mes(comp))


EFECTOS = ("precio", "costo", "volumen", "mezcla", "nuevos", "dejados", "sin_unidades")


def margen_de_una_categoria(comp: dict, cat: dict) -> dict:
    """La comparación del margen de UNA categoría: su total, su cascada (precio, costo, volumen, mezcla, nuevos,
    dejados y sin unidades, que suman su total al peso) y sus artículos; lo que es de todo el mes (el índice de
    cantidades, la cobertura y los saltos de precio) no va. Pura."""
    nombre = cat["categoria"]
    return {
        **{k: comp.get(k) for k in ("disponible", "mes", "factor_dias", "fuente", "columnas_articulos")},
        "categoria": nombre, "total": cat["total"], "margen": cat["margen"], "margen_antes": cat["margen_antes"],
        "margen_pct": cat.get("margen_pct"), "margen_pct_antes": cat.get("margen_pct_antes"),
        "efectos": [{"efecto": k, "pesos": cat.get(k, 0), "rango": None} for k in EFECTOS],
        "categorias": [cat],
        "por_precio": [a for a in comp.get("por_precio") or [] if a[2] == nombre],
        "por_costo": [a for a in comp.get("por_costo") or [] if a[2] == nombre],
        "aviso_categoria": AVISO_CASCADA_DE_LA_CATEGORIA,
    }


async def margen(db: AsyncSession, mes: date | None, contra: str, categoria: str | None = None) -> dict:
    """El bloque «margen:» contra el año anterior o el mes anterior. Sin margen por artículo, lo de categoría y el «Acá
    va». Con `categoria` (su clave o su nombre), la comparación entera es la de esa categoría: su total, su cascada y
    sus artículos."""
    mes, ultimo, b, _marca = await leer_bloque(db, mes, "margen")
    comp = dict((b.get("comparaciones") or {}).get(contra) or {"disponible": False})
    if not comp.get("disponible") and comp.get("aca_va"):
        c = sumar_meses(mes, -12 if contra == "anio_anterior" else -1)
        comp["por_categoria"] = await _margen_por_categoria(db, mes, c)
        comp["por_categoria_regla"] = ("Con lo que hay por categoría: volumen (se vendió más o menos), mezcla (más de las "
                                       "categorías de más margen) y tasa (cada categoría dejó más o menos margen por "
                                       "peso). Precio y costo por separado necesitan el margen o el costo de cada artículo.")
    if categoria and comp.get("disponible"):
        clave = categoria.strip().upper()
        cats = [x for x in comp.get("categorias") or [] if x["categoria"].upper() == clave
                or reglas.grupo_de(x["categoria"].upper()) == clave]
        if not cats:
            from app.services.clientes_vip_reglas import clave as clave_de  # noqa: PLC0415

            cats = [x for x in comp.get("categorias") or [] if clave_de(x["categoria"]) == clave_de(categoria)]
        if not cats:
            raise LookupError("Esa categoría no está en el margen de ese mes")
        comp = margen_de_una_categoria(comp, cats[0])
    return {**{k: v for k, v in b.items() if k != "comparaciones"}, "ultimo_mes": _texto_mes(ultimo),
            "contra": contra, "comparacion": comp}


# ---------------------------------------------------------------------------
# Celdas chicas: sin montos con menos de 10 clientes
# ---------------------------------------------------------------------------

POCOS_TEXTO = (f"Las filas con menos de {GRUPO_CHICO} clientes van sin montos (solo cuántos son: describirían a esos "
               "clientes) y no entran en el total.")


def tapar_chicas(filas: list[dict], cuantos, montos: tuple[str, ...]) -> int:
    """Les saca los montos a las filas con menos de 10 clientes (de 1 a 9): quedan cuántos son y «pocos_clientes».
    Devuelve cuántas tapó. Pura."""
    tapadas = 0
    for f in filas or []:
        n = cuantos(f)
        if n is not None and 0 < n < GRUPO_CHICO:
            for k in montos:
                if k in f:
                    f[k] = None
            f["pocos_clientes"] = True
            tapadas += 1
    return tapadas


def _total_de_las_que_se_ven(filas: list[dict], clave: str):
    vistas = [f[clave] for f in filas if f.get(clave) is not None]
    return sum(vistas) if vistas else None


def tapar_compran_de_menos(x: dict | None) -> dict | None:
    """«Compran de menos» sin montos en las categorías de menos de 10 clientes; el total, de las que se ven."""
    if not x:
        return x
    x = {**x, "filas": [dict(f) for f in x.get("filas") or []]}
    if tapar_chicas(x["filas"], lambda f: f.get("clientes"), ("brecha", "desde", "hasta")):
        x["aviso_pocos"] = POCOS_TEXTO
        for k, c in (("total", "brecha"), ("desde", "desde"), ("hasta", "hasta")):
            x[k] = _total_de_las_que_se_ven(x["filas"], c) or 0
    if x.get("clientes") is not None and 0 < x["clientes"] < GRUPO_CHICO:
        x.update({"total": None, "desde": None, "hasta": None, "aviso_pocos": POCOS_TEXTO})
    return x


MONTOS_OFERTA = ("valor_mensual", "sin_oferta", "sin_oferta_desde", "sin_oferta_hasta", "esperado")


def tapar_ofertas(x: dict) -> dict:
    """Las ofertas por categoría y por subcategoría sin montos donde hay menos de 10 clientes; los totales, de las que se
    ven."""
    x = {**x, "categorias": [dict(f) for f in x.get("categorias") or []],
         "subcategorias": [dict(f) for f in x.get("subcategorias") or []]}
    a = tapar_chicas(x["categorias"], lambda f: f.get("clientes", f.get("como_primera", 0) + f.get("como_segunda", 0)),
                     MONTOS_OFERTA)
    b = tapar_chicas(x["subcategorias"], lambda f: f.get("clientes"), MONTOS_OFERTA)
    for f in x["categorias"]:
        if f.get("subcategorias"):
            f["subcategorias"] = [dict(s) for s in f["subcategorias"]]
            b += tapar_chicas(f["subcategorias"], lambda s: s.get("clientes"), MONTOS_OFERTA)
    if a or b:
        x["aviso_pocos"] = POCOS_TEXTO
    if a:
        for k in ("valor_mensual", "sin_oferta", "sin_oferta_desde", "sin_oferta_hasta"):
            if k in x:
                x[k] = _total_de_las_que_se_ven(x["categorias"], k)
    return x


def tapar_en_juego(en_juego: dict | None) -> dict | None:
    """La venta en juego sin montos en los estados con menos de 10 clientes; el total, de los que se ven."""
    if not en_juego:
        return en_juego
    x = {**en_juego, "filas": [dict(f) for f in en_juego.get("filas") or []]}
    if tapar_chicas(x["filas"], lambda f: f.get("clientes"), ("gasto_mensual", "venta_en_juego")):
        x["total"] = _total_de_las_que_se_ven(x["filas"], "venta_en_juego") or 0
        x["aviso_pocos"] = POCOS_TEXTO
    return x


def tapar_matriz(matriz: dict | None) -> dict | None:
    """La matriz de estados con el Δventa de las celdas de menos de 10 clientes sin el monto (solo cuántos son)."""
    if not matriz or not matriz.get("delta_venta"):
        return matriz
    cl = matriz["clientes"]
    dv = [list(f) for f in matriz["delta_venta"]]
    tapadas = 0
    for f in range(len(cl)):
        for c in range(len(cl[f])):
            if 0 < cl[f][c] < GRUPO_CHICO and dv[f][c] is not None:
                dv[f][c] = None
                tapadas += 1
    return {**matriz, "delta_venta": dv, **({"aviso_pocos": AVISO_CELDAS_CHICAS}
                                            if tapadas else {})}


def tapar_primeras(filas: list[dict] | None) -> list[dict] | None:
    """La primera compra de una categoría con menos de 10 entradas, sin el gasto del primer mes."""
    if filas is None:
        return None
    filas = [dict(f) for f in filas]
    tapar_chicas(filas, lambda f: f.get("entradas"), ("gasto_primer_mes",))
    return filas


# ---------------------------------------------------------------------------
# Oportunidades y ofertas
# ---------------------------------------------------------------------------

# Los blobs ya leídos (por mes, huella y cuándo se guardó): un grupo del filtro (o una ficha) no vuelve a bajar y
# descomprimir el del mes (unos 0,8 MB con 10.000 clientes) en cada pedido. Como mucho los 3 meses que quedan (~1 MB
# cada uno ya leído).
_BLOBS: dict[tuple, op.Oportunidades] = {}
TOPE_BLOBS = 3


async def _blob(db: AsyncSession, mes: date | None) -> op.Oportunidades | None:
    """El blob de oportunidades de ese mes (sin mes: el más nuevo), desde lo ya leído si no cambió."""
    if mes is None:
        marca = (await db.execute(text("SELECT mes, huella, created_at FROM vip_cliente_oportunidad ORDER BY mes DESC "
                                       "LIMIT 1"))).first()
    else:
        marca = (await db.execute(text("SELECT mes, huella, created_at FROM vip_cliente_oportunidad WHERE mes = :m"),
                                  {"m": mes})).first()
    if marca is None:
        return None
    mes = marca[0]
    clave = (mes, marca[1], marca[2])
    if clave not in _BLOBS:
        datos = (await db.execute(text("SELECT datos FROM vip_cliente_oportunidad WHERE mes = :m"), {"m": mes})).scalar()
        if datos is None:
            return None
        for k in [k for k in _BLOBS if k[0] == mes]:
            _BLOBS.pop(k)
        _BLOBS[clave] = op.leer(bytes(datos))
        while len(_BLOBS) > TOPE_BLOBS:
            _BLOBS.pop(next(iter(_BLOBS)))
    return _BLOBS[clave]


def posiciones_en_el_blob(o: op.Oportunidades, perfil: pf.Perfil, pos: list[int]) -> list[int]:
    """Dónde están, en el blob de oportunidades, los clientes del grupo (en las posiciones `pos` del perfil del mes).
    Si los dos son de la misma corrida, los ids son los mismos y van en el mismo lugar."""
    if len(o) == len(perfil) and (not len(o) or (o.ids[0] == perfil.ids[0] and o.ids[-1] == perfil.ids[-1])):
        return list(pos)
    salida = []
    for i in pos:
        j = o.posicion(perfil.ids[i])
        if j is not None:
            salida.append(j)
    return salida


def _pesos(x: int) -> str:
    return f"$ {x:,}".replace(",", ".")


def por_que(oferta: dict, o: op.Oportunidades, i: int) -> str:
    """El porqué de una oferta, con sus números. Pura."""
    cat = (oferta["categoria"] or {}).get("nombre") or "esa categoría"
    valor = _pesos(oferta["valor"])
    if oferta["tipo"] == "compra_de_menos":
        pc = next((x[2] for x in o.menos_de([i]) if x[0] == oferta["cat"]), None)
        parte = f"el {pc}% de sus parecidos" if pc is not None else "la mayoría de sus parecidos"
        return (f"Compra {cat} {parte} y él no, o mucho menos: le faltan unos {valor} por mes para gastar en {cat} como "
                "ellos.")
    if oferta["tipo"] == "puente":
        # El puente de esta oferta (no el de la otra: las dos pueden ser puentes a categorías distintas).
        s = oferta.get("puente_sub", -1)
        puente = o.subcategoria(s) if s is not None and s >= 0 else None
        tasa = next((t for s_, k, t in o.meta.get("tasas_puente") or [] if s_ == s and k == oferta["cat"]), None)
        nombre_p = puente["nombre"] if puente else "el puente"
        return (f"Compró {nombre_p} el mes pasado: de los que la compran, el {round(100 * tasa, 1)}% empieza con {cat} "
                f"en los 3 meses siguientes (sus parecidos gastan {valor} por mes en {cat})." if tasa is not None else
                f"Compró {nombre_p} el mes pasado, que suele venir antes de empezar con {cat}.")
    banda = (o.meta.get("bandas") or {}).get("volver") or []
    cuando = banda[oferta["banda"]] if 0 <= oferta["banda"] < len(banda) else "varios meses"
    return (f"Compraba {cat} ({cuando}) y no la compró en los últimos 3 meses: en los meses que la compraba, gastaba "
            f"{valor} por mes en {cat}.")


def _confianza(of: dict) -> tuple[float | None, float | None, float | None]:
    c = of.get("confianza") or {}
    return c.get("tasa"), c.get("desde"), c.get("hasta")


REGLA_SIN_OFERTA = (
    "«Valor» es lo que sumarían por mes si la compran (en «compra de menos», lo que les falta para gastar como sus "
    "parecidos). «Sin oferta» es la probabilidad de que la compren sin ofrecérsela × el valor: lo que se espera que "
    "compren de eso aunque no se les ofrezca nada, NO lo que suma ofrecerlo (eso lo mide Acciones con su grupo de "
    "control). Las ofertas sin esa probabilidad medida no entran en «sin oferta»: se cuentan aparte, como «sin medir».")


def agregar_ofertas(o: op.Oportunidades, posiciones: list[int]) -> dict:
    """La próxima mejor oferta de un grupo: por categoría (cuántos la tienen primera y segunda, por tipo, el valor
    mensual, lo que se espera sin ofrecer nada con su rango, la confianza media y su nivel) y las subcategorías y
    productos más ofrecidos. Pura."""
    por_cat: dict[int, dict] = {}
    por_sub: dict[int, list] = {}
    tipos = {t: 0 for t in op.TIPOS}
    con_oferta = 0
    for i in posiciones:
        ofertas = o.ofertas(i)
        if ofertas:
            con_oferta += 1
        # Por tipo se cuentan CLIENTES (con alguna oferta de ese tipo), no ofertas: las dos de un cliente pueden ser del
        # mismo tipo en categorías distintas, y contarlas dos veces daba un tipo con más clientes que el total.
        for tipo_ in {of["tipo"] for of in ofertas}:
            tipos[tipo_] += 1
        for lugar, of in enumerate(ofertas, start=1):
            tasa, lo, hi = _confianza(of)
            x = por_cat.setdefault(of["cat"], {"primera": 0, "segunda": 0, "por_tipo": {t: 0 for t in op.TIPOS},
                                               "valor": 0.0, "sin": 0.0, "desde": 0.0, "hasta": 0.0, "conf": 0.0,
                                               "medidas": 0})
            x["primera" if lugar == 1 else "segunda"] += 1
            x["por_tipo"][of["tipo"]] += 1
            x["valor"] += of["valor"]
            if tasa is not None:
                x["sin"] += tasa * of["valor"]
                x["desde"] += (lo if lo is not None else tasa) * of["valor"]
                x["hasta"] += (hi if hi is not None else tasa) * of["valor"]
                x["conf"] += tasa
                x["medidas"] += 1
            if of["sub"] >= 0:
                s = por_sub.setdefault(of["sub"], [0, 0.0])
                s[0] += 1
                s[1] += of["valor"]
    filas = []
    for k, x in por_cat.items():
        cat = o.categoria(k) or {"clave": None, "nombre": "Sin categoría"}
        principal = max(x["por_tipo"], key=lambda t: x["por_tipo"][t])
        n, m = x["primera"] + x["segunda"], x["medidas"]
        media = x["conf"] / m if m else None
        filas.append({"categoria": cat["nombre"], "clave": cat["clave"], "como_primera": x["primera"],
                      "como_segunda": x["segunda"], "clientes": n, "por_tipo": x["por_tipo"],
                      "por_que": op.NOMBRES_TIPO[principal], "valor_mensual": round(x["valor"]),
                      "sin_oferta": round(x["sin"]) if m else None,
                      "sin_oferta_desde": round(x["desde"]) if m else None,
                      "sin_oferta_hasta": round(x["hasta"]) if m else None,
                      "confianza_media": _r(100 * media) if media is not None else None, "nivel": op.nivel(media),
                      "sin_medir": n - m})
    filas.sort(key=lambda f: (-f["valor_mensual"], f["categoria"]))
    subs = []
    por_cat_sub: dict[int, list[dict]] = {}
    for s, (n, valor) in sorted(por_sub.items(), key=lambda kv: (-kv[1][1], kv[0])):
        sub = o.subcategoria(s)
        k_cat = o.meta["subcategorias"][s][0]
        cat = o.categoria(k_cat)
        x = {"subcategoria": sub["nombre"], "categoria": (cat or {}).get("nombre"), "clientes": n,
             "valor_mensual": round(valor), "producto": sub["producto"]}
        if len(subs) < 20:
            subs.append(x)
        # Las de cada categoría (las 5 de más valor): lo que se le ofrece adentro de esa categoría, para su ventana.
        if len(por_cat_sub.setdefault(k_cat, [])) < 5:
            por_cat_sub[k_cat].append(x)
    clave_a_k = {(o.categoria(k) or {}).get("clave"): k for k in por_cat}
    for f in filas:
        f["subcategorias"] = [dict(x) for x in por_cat_sub.get(clave_a_k.get(f["clave"]), [])]
    medidas = [f for f in filas if f["sin_oferta"] is not None]
    return {"clientes": len(posiciones), "con_oferta": con_oferta, "por_tipo": tipos, "categorias": filas,
            "subcategorias": subs, "valor_mensual": sum(f["valor_mensual"] for f in filas),
            "sin_oferta": sum(f["sin_oferta"] for f in medidas) if medidas else None,
            "sin_oferta_desde": sum(f["sin_oferta_desde"] for f in medidas) if medidas else None,
            "sin_oferta_hasta": sum(f["sin_oferta_hasta"] for f in medidas) if medidas else None,
            "sin_medir": sum(f["sin_medir"] for f in filas), "regla_valor": REGLA_SIN_OFERTA}


# El rango de Wilson con los 30 parecidos: hay 31 valores posibles.
_WILSON_30 = [op.wilson(k, reglas.VECINOS)[1:] for k in range(reglas.VECINOS + 1)]


def compran_de_menos_del_grupo(o: op.Oportunidades, posiciones: list[int]) -> dict:
    """«Compran de menos» por categoría para un grupo, con la lista del blob (la brecha y la parte de los parecidos de
    cada cliente y categoría). Pura."""
    por: dict[int, list] = {}
    clientes = set()
    for i in sorted(set(posiciones)):
        menos = o.menos_de([i])
        if menos:
            clientes.add(i)
        for k, brecha, pc in menos:
            x = por.setdefault(k, [0, 0.0, 0.0, 0.0])
            lo, hi = _WILSON_30[round(pc * reglas.VECINOS / 100)]
            base = brecha / (pc / 100) if pc else 0.0
            x[0] += 1
            x[1] += brecha
            x[2] += base * (lo or 0)
            x[3] += base * (hi or 0)
    filas = [{"categoria": (o.categoria(k) or {}).get("nombre"), "clave": (o.categoria(k) or {}).get("clave"),
              "clientes": x[0], "brecha": round(x[1]), "desde": round(x[2]), "hasta": round(x[3])}
             for k, x in por.items()]
    filas.sort(key=lambda f: (-f["brecha"], f["categoria"] or ""))
    return {"filas": filas, "total": sum(f["brecha"] for f in filas), "desde": sum(f["desde"] for f in filas),
            "hasta": sum(f["hasta"] for f in filas), "clientes": len(clientes)}


def techo_del_grupo(o: op.Oportunidades, posiciones: list[int]) -> dict:
    gasto = sum(o.gasto[i] for i in posiciones)
    p75 = sum(max(0, o.techo75[i] - o.gasto[i]) for i in posiciones if o.techo75[i] > 0)
    p90 = sum(max(0, o.techo90[i] - o.gasto[i]) for i in posiciones if o.techo90[i] > 0)
    return {"estimacion": True, "clientes": sum(1 for i in posiciones if o.techo75[i] > 0), "gasto": gasto,
            "podrian_75": p75, "podrian_90": p90}


# La billetera: el período más nuevo hasta el mes (o el más nuevo de todos si no hay hasta el mes), de las cargas «lista»
# (las que están cargando ya escriben sus filas, pero nadie las lee hasta terminar).
_BILLETERA = """
WITH c AS (SELECT b.periodo, b.carga_id, e.fuente, e.archivo, e.terminada_at FROM vip_billetera_cliente b
           JOIN vip_cargas_externas e ON e.id = b.carga_id AND e.estado = 'lista'
           WHERE b.periodo = coalesce(
               (SELECT max(x.periodo) FROM vip_billetera_cliente x JOIN vip_cargas_externas y ON y.id = x.carga_id
                  AND y.estado = 'lista' WHERE x.periodo <= :mes),
               (SELECT max(x.periodo) FROM vip_billetera_cliente x JOIN vip_cargas_externas y ON y.id = x.carga_id
                  AND y.estado = 'lista'))
           LIMIT 1),
     s AS (SELECT b.periodo, b.carga_id, e.fuente, e.archivo, e.terminada_at FROM vip_billetera_segmento b
           JOIN vip_cargas_externas e ON e.id = b.carga_id AND e.estado = 'lista'
           WHERE b.periodo = coalesce(
               (SELECT max(x.periodo) FROM vip_billetera_segmento x JOIN vip_cargas_externas y ON y.id = x.carga_id
                  AND y.estado = 'lista' WHERE x.periodo <= :mes),
               (SELECT max(x.periodo) FROM vip_billetera_segmento x JOIN vip_cargas_externas y ON y.id = x.carga_id
                  AND y.estado = 'lista'))
           LIMIT 1)
SELECT (SELECT json_build_array(periodo, carga_id, fuente, archivo, terminada_at) FROM c),
       (SELECT json_build_array(periodo, carga_id, fuente, archivo, terminada_at) FROM s)
"""


def _cuantiles(xs: list[float]) -> dict:
    xs = sorted(xs)
    n = len(xs)

    def q(p):
        if not n:
            return None
        k = (n - 1) * p
        a, b = int(k), min(int(k) + 1, n - 1)
        return xs[a] + (xs[b] - xs[a]) * (k - a)
    return {"mediana": _r(q(0.5)), "p25": _r(q(0.25)), "p75": _r(q(0.75))}


_DIMS_SOW = ("quintil", "canal", "tipo", "estado")
_DIMS_SEGMENTO = ("quintil", "canal", "tipo", "estado", "sucursal")


def _nombre_del_codigo(perfil: pf.Perfil, dimension: str, codigo: int) -> str | None:
    """El valor de una dimensión del perfil por su código (sin recorrer los clientes)."""
    if dimension == "quintil":
        return f"Q{codigo}" if codigo else filtro_vip.SIN_COMPRAS_12M
    if dimension == "canal":
        return pf.CANALES[codigo] if perfil.hay_canal and codigo != pf.SIN_CANAL else None
    if dimension == "tipo":
        return reglas.TIPOS[codigo]
    if dimension == "estado":
        return reglas.ESTADOS[codigo]
    if dimension == "sucursal":
        return perfil.sucursales[codigo] if codigo >= 0 else None
    return "Todos"


def _valor_de(perfil: pf.Perfil, i: int, dimension: str) -> str | None:
    return _nombre_del_codigo(perfil, dimension, getattr(perfil, dimension)[i]) if dimension != "todos" else "Todos"


def _clave_segmento(dimension: str, valor: str) -> str:
    """Cómo se compara un valor de segmento del archivo con uno del perfil (sin mayúsculas, tildes ni la «q» del
    quintil)."""
    s = filtro_vip._slug(valor)
    return s.lstrip("q") if dimension == "quintil" else s


def _coincide(dimension: str, valor: str, del_perfil: str | None) -> bool:
    if del_perfil is None:
        return False
    return _clave_segmento(dimension, valor) == _clave_segmento(dimension, del_perfil)


def grupos_por_segmento(perfil: pf.Perfil, sel, gasto, dims=_DIMS_SEGMENTO) -> dict[str, dict[str, list]]:
    """Por dimensión, para cada valor (ya como se compara, `_clave_segmento`): [clientes, gasto VIP mensual sumado].
    Recorre los clientes una vez por dimensión (por código, sin textos) y pasa cada valor distinto a texto una sola vez:
    con 10.000 clientes y 46 segmentos son milisegundos, no 1,5 s. `gasto(i)`: el gasto mensual de la posición i."""
    salida: dict[str, dict[str, list]] = {"todos": {}}
    total = [0, 0.0]
    por_codigo = {d: {} for d in dims}
    columnas = {d: getattr(perfil, d) for d in dims}
    for i in sel:
        g = gasto(i)
        total[0] += 1
        total[1] += g
        for d in dims:
            x = por_codigo[d].setdefault(columnas[d][i], [0, 0.0])
            x[0] += 1
            x[1] += g
    salida["todos"][_clave_segmento("todos", "Todos")] = total
    for d in dims:
        salida[d] = {}
        for codigo, (n, g) in por_codigo[d].items():
            nombre = _nombre_del_codigo(perfil, d, codigo)
            if nombre is None:
                continue
            x = salida[d].setdefault(_clave_segmento(d, nombre), [0, 0.0])
            x[0] += n
            x[1] += g
    return salida


REGLA_SOW = ("La parte de la billetera (share of wallet) es el gasto VIP mensual (lo de 12 meses ÷ los meses que lleva "
             "comprando cada cliente, hasta 12) sobre el gasto mensual total de la fuente. «Gasto afuera» es lo que la "
             "fuente dice que gastan de más que en Tienda Inglesa. Si pasa de 100%, puede ser que la fuente venga con "
             "IVA o sea anual: se avisa. Con menos de 10 clientes, un segmento va sin números (solo cuántos son).")


def _gasto_mensual(perfil: pf.Perfil, o: op.Oportunidades | None):
    """El gasto VIP mensual de cada posición del perfil: el del blob de oportunidades (sobre los meses que lleva
    comprando) o, sin él, lo de 12 meses ÷ 12."""
    if o is not None:
        mismo = len(o) == len(perfil) and (not len(o) or (o.ids[0] == perfil.ids[0] and o.ids[-1] == perfil.ids[-1]))

        def gasto(i):
            j = i if mismo else o.posicion(perfil.ids[i])
            return float(o.gasto[j]) if j is not None else perfil.venta_12m[i] / 12
        return gasto
    return lambda i: perfil.venta_12m[i] / 12


async def billetera(db: AsyncSession, mes: date, perfil: pf.Perfil | None, pos: list[int] | None,
                    techo: dict | None, o: op.Oportunidades | None = None, filtro_clave: str = "") -> dict:
    """Cuánto de la billetera de cada cliente se lleva Tienda Inglesa (share of wallet), con la fuente; por cliente si
    hay ese dato (y entonces para el grupo), y si no, por segmento. Sin dato: «Acá va» y el techo estimado. Guardado
    por versión (cambia con la carga de la billetera, el perfil, el blob y el grupo): no se recalcula en cada pedido."""
    fila = (await db.execute(text(_BILLETERA), {"mes": mes})).first()
    f_cli, f_seg = (json.loads(x) if isinstance(x, str) else x for x in (fila if fila else (None, None)))
    if f_cli is None and f_seg is None:
        return {"disponible": False, **reglas.aca_va(
            "Acá va: cuánto gastan afuera (el gasto total de cada cliente, de una fuente externa). Mientras tanto, el "
            "techo estimado: lo que gastan en Tienda Inglesa los que más gastan entre los clientes como ellos.",
            "el gasto total de los clientes contando lo de afuera", COMO_BILLETERA),
            "techo": techo, "regla": REGLA_SOW}
    version = _version("billetera", mes, filtro_clave, f_cli, f_seg, perfil.meta.get("huella") if perfil else None,
                       perfil.mes if perfil else None, len(perfil) if perfil else 0,
                       (o.meta.get("huella"), o.mes) if o is not None else None, json.dumps(techo, sort_keys=True))
    clave = f"billetera:{_texto_mes(mes)}:{filtro_clave}"
    guardado = await _guardado(db, version, clave)
    if guardado is not None:
        return guardado
    salida: dict = {"disponible": True, "regla": REGLA_SOW, "estimacion": False}

    def fuente(f):
        return {"fuente": f[2], "archivo": f[3], "cargada": f[4]}
    sel = list(pos) if pos is not None else (list(range(len(perfil))) if perfil is not None else [])
    gasto = _gasto_mensual(perfil, o) if perfil is not None else None
    if f_cli is not None and perfil is not None:
        ids_sel = [perfil.ids[i] for i in sel]
        # Solo los del grupo (o del perfil): no toda la carga a un dict en cada pedido.
        externos = dict((await db.execute(text(
            "SELECT id_cliente, gasto_mensual FROM vip_billetera_cliente WHERE periodo = :p AND carga_id = :c AND "
            "id_cliente = ANY(CAST(:ids AS bigint[]))"), {"p": date.fromisoformat(str(f_cli[0])[:10]), "c": f_cli[1],
                                                          "ids": ids_sel})).all())
        filas = []
        afuera = 0.0
        mas_de_100 = 0
        for i in sel:
            g = externos.get(perfil.ids[i])
            if g is None or g <= 0:
                continue
            vip_mes = gasto(i)
            s = vip_mes / g
            mas_de_100 += s > 1
            afuera += max(0.0, g - vip_mes)
            filas.append((i, 100 * s))
        por_dim = {}
        for d in _DIMS_SOW:
            col = getattr(perfil, d)
            grupos: dict = {}
            for i, s in filas:
                grupos.setdefault(col[i], []).append(s)
            lista = []
            for codigo, xs in grupos.items():
                nombre = _nombre_del_codigo(perfil, d, codigo)
                if nombre is None:
                    continue
                lista.append({"valor": nombre, "clientes": len(xs),
                              **(_cuantiles(xs) if len(xs) >= GRUPO_CHICO else
                                 {"mediana": None, "p25": None, "p75": None, "pocos_clientes": True})})
            por_dim[d] = sorted(lista, key=lambda x: x["valor"])
        n = len(filas)
        chico = 0 < n < GRUPO_CHICO
        salida["por_cliente"] = {
            "periodo": str(f_cli[0])[:7], **fuente(f_cli), "clientes_con_dato": n, "de": len(sel),
            "sow": _cuantiles([s for _i, s in filas]) if not chico else {"mediana": None, "p25": None, "p75": None},
            "gasto_afuera": round(afuera) if not chico else None, "por_segmento": por_dim, "mas_de_100": mas_de_100,
            "aviso": (f"{mas_de_100} clientes dan más de 100%: puede ser que la fuente venga con IVA o sea anual."
                      if mas_de_100 else None),
            "aviso_pocos": POCOS_TEXTO if chico or any(x.get("pocos_clientes") for v in por_dim.values() for x in v)
            else None}
    if f_seg is not None:
        segs = (await db.execute(text("SELECT dimension, valor, gasto_mensual, clientes FROM vip_billetera_segmento WHERE "
                                      "periodo = :p AND carga_id = :c ORDER BY dimension, valor"),
                                 {"p": date.fromisoformat(str(f_seg[0])[:10]), "c": f_seg[1]})).all()
        grupos_s = grupos_por_segmento(perfil, sel, gasto) if perfil is not None else {}
        filas_s = []
        for d, v, g, n in segs:
            cuantos, vip_mes = 0, None
            if perfil is not None:
                x = (grupos_s.get(d) or {}).get(_clave_segmento(d, v))
                if x and x[0]:
                    cuantos, vip_mes = x[0], x[1] / x[0]
            pocos = 0 < cuantos < GRUPO_CHICO
            if pocos:
                vip_mes = None
            s = 100 * vip_mes / g if vip_mes is not None and g else None
            filas_s.append({"dimension": d, "valor": v, "gasto_mensual_fuente": g, "clientes_fuente": n,
                            "clientes_vip": cuantos, "gasto_vip_mensual": _r(vip_mes, 0), "sow": _r(s),
                            "gasto_afuera": round(max(0.0, g - vip_mes) * cuantos) if vip_mes is not None else None,
                            "mas_de_100": bool(s and s > 100), **({"pocos_clientes": True} if pocos else {})})
        salida["por_segmento"] = {"periodo": str(f_seg[0])[:7], **fuente(f_seg), "filas": filas_s,
                                  "aviso": (AVISO_SEGMENTO_MAS_DE_100 if any(f["mas_de_100"] for f in filas_s) else None),
                                  "aviso_pocos": POCOS_TEXTO if any(f.get("pocos_clientes") for f in filas_s) else None}
    salida["techo"] = techo
    await _guardar(db, version, clave, salida)
    return salida


async def _grupo_y_blob(db: AsyncSession, mes: date, filtro: filtro_vip.Filtro, puede_cargar: bool):
    """(perfil, posiciones del grupo en el perfil, blob, posiciones en el blob, lo que va en `filtro`)."""
    mes_, ultimo, perfil, pos = await filtro_vip.grupo(db, mes, filtro, puede_cargar)
    o = await _blob(db, mes_)
    if o is None:
        raise await _sin_bloque(db, mes_, "oportunidades", ultimo)
    pos_o = posiciones_en_el_blob(o, perfil, pos)
    describir = (filtro_vip.describir(filtro, perfil, len(pos), mes_, ultimo) if not filtro.vacio() else
                 {"clave": "", "texto": "Todos los clientes VIP", "clientes": len(perfil), "de": len(perfil),
                  "sobre": filtro_vip.sobre_cuantos(len(perfil), len(perfil), mes_, False)})
    return perfil, pos, o, pos_o, describir


def _bloque_tapado(b: dict) -> dict:
    """Lo del bloque del mes (de todos) con las celdas de menos de 10 clientes sin montos."""
    salida = {**b}
    salida["compran_de_menos"] = tapar_compran_de_menos(b.get("compran_de_menos"))
    salida["primera_compra"] = tapar_primeras(b.get("primera_compra"))
    of = b.get("ofertas")
    if of:
        t = tapar_ofertas({**of, "categorias": of.get("filas") or [], "subcategorias": []})
        salida["ofertas"] = {**{k: v for k, v in t.items() if k not in ("categorias", "subcategorias")},
                             "filas": t["categorias"]}
    return salida


async def oportunidades(db: AsyncSession, mes: date | None, filtro: filtro_vip.Filtro, puede_cargar: bool = False) -> dict:
    """El bloque «oportunidades:» del mes: la billetera (SOW con su fuente, o «Acá va» con el techo), lo que compran de
    menos por categoría, el techo y, por categoría, la primera compra y los puentes. Con filtro, lo de ese grupo (la
    primera compra y los puentes son de todos y lo dice). Sin montos en las celdas de menos de 10 clientes."""
    mes, ultimo, b, _marca = await leer_bloque(db, mes, "oportunidades")
    salida = {**_bloque_tapado(b), "ultimo_mes": _texto_mes(ultimo)}
    if filtro.vacio():
        try:
            _m, _u, perfil, _pos = await filtro_vip.grupo(db, mes, filtro, puede_cargar, filtrado=False)
        except filtro_vip.SinPerfil:
            perfil = None      # sin el perfil del mes, la billetera va sin cruzar con cada cliente
        o = await _blob(db, mes) if perfil is not None else None
        salida["billetera"] = await billetera(db, mes, perfil, None, b.get("techo"), o)
        salida["filtro"] = None
        return salida
    perfil, pos, o, pos_o, describir = await _grupo_y_blob(db, mes, filtro, puede_cargar)
    salida["filtro"] = describir
    salida["no_se_filtra"] = NO_SE_FILTRA
    if len(pos) < GRUPO_CHICO:
        return {**{k: salida[k] for k in ("v", "mes", "ultimo_mes", "filtro", "reglas")}, "grupo_chico": True,
                "aviso": GRUPO_CHICO_TEXTO, "clientes": len(pos)}
    techo = techo_del_grupo(o, pos_o)
    salida["compran_de_menos"] = tapar_compran_de_menos(compran_de_menos_del_grupo(o, pos_o))
    salida["techo"] = techo
    salida["billetera"] = await billetera(db, mes, perfil, pos, techo, o, filtro.clave())
    return salida


async def oportunidad_categoria(db: AsyncSession, mes: date | None, categoria: str) -> dict:
    """El detalle de una categoría: compran de menos, la primera compra (entradas, gasto del primer mes y cuántos
    vuelven), los puentes (lift, rango y producto representativo) y las ofertas."""
    from app.services.clientes_vip_reglas import clave as clave_de  # noqa: PLC0415

    mes, ultimo, b, _marca = await leer_bloque(db, mes, "oportunidades")
    b = _bloque_tapado(b)
    k = clave_de(categoria)

    def de(lista, campo="clave"):
        return next((x for x in lista or [] if clave_de(x.get(campo) or "") == k or clave_de(x.get("categoria") or "") == k),
                    None)
    primera = de(b.get("primera_compra"))
    puentes = de(b.get("puentes"))
    if puentes is not None and not puentes.get("puentes"):
        puentes = None
    menos = de((b.get("compran_de_menos") or {}).get("filas"))
    ofertas_ = de((b.get("ofertas") or {}).get("filas"))
    # Lo que se le ofrece adentro de la categoría (las subcategorías y su producto representativo): de las ofertas de
    # todos los clientes del mes, ya guardadas (no se recorre el blob otra vez si ya se pidió Oportunidades).
    if ofertas_ is not None:
        try:
            todas = await ofertas(db, mes, filtro_vip.Filtro())
            fila = next((x for x in todas.get("categorias") or [] if clave_de(x.get("clave") or "") == k), None)
            if fila is not None:
                ofertas_ = {**ofertas_, "subcategorias": fila.get("subcategorias") or [],
                            "por_tipo": fila.get("por_tipo")}
        except (SinBloque, ValueError, LookupError, filtro_vip.SinPerfil):
            pass
    if not any((primera, puentes, menos, ofertas_)):
        raise LookupError("Esa categoría no está en las oportunidades de ese mes")
    nombre = next(x.get("categoria") for x in (primera, puentes, menos, ofertas_) if x)
    # Lo que no tiene, dicho (antes venía en null y la ventana no decía nada), y solo las reglas de lo que se muestra.
    no_tiene = {}
    if ofertas_ is None:
        no_tiene["ofertas"] = "No es la oferta de ningún cliente este mes."
    if menos is None:
        no_tiene["compra_de_menos"] = "Ningún cliente la compra de menos que sus parecidos."
    if primera is None:
        no_tiene["primera_compra"] = ("No hubo primeras compras medibles: nadie que ya compraba empezó a comprarla en "
                                      "los meses medidos (o fueron muy pocos).")
    if puentes is None:
        no_tiene["puentes"] = ("No tiene productos puente: ninguna subcategoría de otra categoría aparece antes de "
                               "empezar a comprarla con la fuerza suficiente (20 casos y un lift de 1,3).")
    reglas_b = b.get("reglas") or {}
    muestra = [p for p, x in (("ofertas", ofertas_), ("compra_de_menos", menos), ("primera_compra", primera),
                              ("puentes", puentes)) if x is not None]
    return {"mes": _texto_mes(mes), "ultimo_mes": _texto_mes(ultimo), "categoria": nombre, "primera_compra": primera,
            "puentes": puentes, "compran_de_menos": menos, "ofertas": ofertas_,
            "reglas": {p: reglas_b[p] for p in muestra if p in reglas_b}, "no_tiene": no_tiene, "estimacion": True}


async def ofertas(db: AsyncSession, mes: date | None, filtro: filtro_vip.Filtro, puede_cargar: bool = False) -> dict:
    """La próxima mejor oferta del grupo (o de todos): qué categoría, subcategoría y producto, a cuántos, por qué, la
    confianza, el valor mensual y lo que se espera sin ofrecer nada con su rango; y la confianza de cada tipo y banda.
    Guardado por versión."""
    mes, ultimo, b, marca = await leer_bloque(db, mes, "oportunidades")
    version = _version("ofertas", marca, filtro.clave())
    clave = f"ofertas:{_texto_mes(mes)}:{filtro.clave()}"
    guardado = await _guardado(db, version, clave)
    if guardado is not None:
        return guardado
    perfil, pos, o, pos_o, describir = await _grupo_y_blob(db, mes, filtro, puede_cargar)
    base = {"mes": _texto_mes(mes), "ultimo_mes": _texto_mes(ultimo), "filtro": describir if not filtro.vacio() else None,
            "regla": (b.get("reglas") or {}).get("ofertas"), "estimacion": True,
            "calibracion": (b.get("ofertas") or {}).get("calibracion"), "bandas": (b.get("ofertas") or {}).get("bandas"),
            "sin_prueba": (b.get("ofertas") or {}).get("sin_prueba"),
            "niveles": {"alta": reglas.CONFIANZA_ALTA, "media": reglas.CONFIANZA_MEDIA}}
    if not filtro.vacio() and len(pos) < GRUPO_CHICO:
        return {**base, "grupo_chico": True, "aviso": GRUPO_CHICO_TEXTO, "clientes": len(pos)}
    salida = {**base, **tapar_ofertas(agregar_ofertas(o, pos_o)), "grupo_chico": False}
    if salida.get("sin_prueba"):
        salida["aviso_sin_prueba"] = SIN_PRUEBA_TEXTO
    await _guardar(db, version, clave, salida)
    return salida


SIN_PRUEBA_TEXTO = ("Sin prueba hacia atrás (hacen falta 18 meses seguidos con el detalle de productos): la confianza de "
                    "las ofertas no está medida, así que van «Sin medir», sin nivel ni «sin oferta». El orden sale de la "
                    "parte de los parecidos, la tasa del puente o los meses que la compró.")


def _csv(v) -> str:
    return vip._celda(v)


async def ofertas_lista(db: AsyncSession, mes: date | None, filtro: filtro_vip.Filtro, puede_cargar: bool = False):
    """(nombre del archivo, cantidad, huella, las líneas del CSV) para accionar: id_cliente; ofrecer; subcategoría;
    producto; por qué; la probabilidad de que la compre sin oferta (la primera oferta de cada cliente del grupo que tiene
    una)."""
    mes, _ultimo, _b, _marca = await leer_bloque(db, mes, "oportunidades")
    perfil, pos, o, pos_o, describir = await _grupo_y_blob(db, mes, filtro, puede_cargar)
    # «la_compraria_igual»: la probabilidad de que la compre SIN oferta (antes «confianza», que se leía como cuán buena
    # es la oferta: es al revés, una «Baja» es la que más puede sumar si se ofrece).
    lineas = ["id_cliente;ofrecer;subcategoria;producto;por_que;la_compraria_igual\n"]
    ids = []
    for i in pos_o:
        ofs = o.ofertas(i)
        if not ofs:
            continue
        of = ofs[0]
        tasa = (of.get("confianza") or {}).get("tasa")
        conf = f"{op.nivel(tasa)} ({round(100 * tasa)}%)" if tasa is not None else "Sin medir"
        sub = of.get("subcategoria") or {}
        prod = (sub.get("producto") or {}).get("nombre") if sub else None
        lineas.append(";".join([str(o.ids[i]), _csv((of.get("categoria") or {}).get("nombre")), _csv(sub.get("nombre")),
                                _csv(prod), _csv(por_que(of, o, i)), _csv(conf)]) + "\n")
        ids.append(o.ids[i])
    from app.services.clientes_vip_gestion import huella  # noqa: PLC0415

    nombre = "vip_ofertas_" + _texto_mes(mes).replace("-", "_") + ("_" + filtro_vip._slug(filtro.clave()) if not filtro.vacio()
                                                                   else "") + ".csv"
    return nombre, len(ids), huella(ids), lineas, describir


# Los estados de cada mes (ids y estado, lo único que usa la ficha), por mes y cuándo se guardó el perfil: abrir otra
# ficha no vuelve a bajar los 13 perfiles enteros (unos 2 MB) desde la base.
_ESTADOS_DEL_MES: dict[tuple, tuple] = {}
TOPE_ESTADOS = 15


async def _estados_de_los_perfiles(db: AsyncSession, meses: int = 13) -> list[tuple[date, tuple]]:
    marcas = (await db.execute(text("SELECT mes, created_at FROM vip_cliente_perfil ORDER BY mes DESC LIMIT :n"),
                               {"n": meses})).all()
    faltan = [m for m, c in marcas if (m, c) not in _ESTADOS_DEL_MES]
    if faltan:
        for m, c, datos in (await db.execute(text("SELECT mes, created_at, datos FROM vip_cliente_perfil WHERE mes = "
                                                  "ANY(CAST(:m AS date[]))"), {"m": faltan})).all():
            p = pf.leer_perfil(bytes(datos))
            for k in [k for k in _ESTADOS_DEL_MES if k[0] == m]:
                _ESTADOS_DEL_MES.pop(k)
            _ESTADOS_DEL_MES[(m, c)] = (p.ids, p.estado)
            del p
        while len(_ESTADOS_DEL_MES) > TOPE_ESTADOS:
            _ESTADOS_DEL_MES.pop(next(iter(_ESTADOS_DEL_MES)))
    return [(m, _ESTADOS_DEL_MES[(m, c)]) for m, c in marcas if (m, c) in _ESTADOS_DEL_MES]


async def cliente(db: AsyncSession, id_cliente: int) -> dict:
    """Lo de un cliente: sus 2 ofertas con el porqué, la brecha, el techo, lo que compra de menos, la parte de su
    billetera si hay dato, su estado mes a mes (de los perfiles) y la próxima categoría de Valentina al lado. El blob y
    los estados salen de lo ya leído (no se bajan en cada ficha)."""
    from bisect import bisect_left  # noqa: PLC0415

    o = await _blob(db, None)
    salida: dict = {"id_cliente": id_cliente, "estimacion": True}
    if o is None:
        salida["oportunidades"] = None
        salida["aviso"] = AVISO_OPORTUNIDADES_SIN_ARMAR
    else:
        i = o.posicion(id_cliente)
        if i is None:
            salida["oportunidades"] = {"mes": o.mes, "en_la_lista": False}
        else:
            ofs = o.ofertas(i)
            for of in ofs:
                of["por_que"] = por_que(of, o, i)
                of["nivel"] = op.nivel((of.get("confianza") or {}).get("tasa"))
                # El puente de cada oferta, el suyo (None si no es un puente).
                of["puente"] = o.subcategoria(of["puente_sub"]) if of.get("puente_sub", -1) >= 0 else None
                for k in ("cat", "sub", "tipo_cod", "puente_sub"):
                    of.pop(k, None)
            menos = [{"categoria": (o.categoria(k) or {}).get("nombre"), "brecha": b, "parte_parecidos": pc}
                     for k, b, pc in o.menos_de([i])]
            menos.sort(key=lambda x: -x["brecha"])
            puente = next((of["puente"] for of in ofs if of.get("puente")), None)
            salida["oportunidades"] = {
                "mes": o.mes, "en_la_lista": True, "ofertas": ofs, "gasto_mensual": o.gasto[i],
                "brecha": o.brecha[i], "compra_de_menos": menos,
                "techo": {"p75": o.techo75[i], "p90": o.techo90[i], "podria_75": max(0, o.techo75[i] - o.gasto[i]),
                          "podria_90": max(0, o.techo90[i] - o.gasto[i]), "estimacion": True},
                "puente": puente, "reglas": None,
                "sin_prueba": bool(o.meta.get("sin_prueba")),
                "aviso_sin_prueba": SIN_PRUEBA_TEXTO if o.meta.get("sin_prueba") else None}
    # El estado mes a mes (los últimos 13 perfiles).
    estados_ = []
    for m, (ids, est) in await _estados_de_los_perfiles(db):
        j = bisect_left(ids, int(id_cliente))
        esta = j < len(ids) and ids[j] == int(id_cliente)
        estados_.append({"mes": _texto_mes(m), "estado": reglas.ESTADOS[est[j]] if esta else None})
    salida["estados"] = sorted(estados_, key=lambda x: x["mes"])
    # La billetera, si hay dato (de una carga «lista»).
    b = (await db.execute(text("SELECT b.periodo, b.gasto_mensual, e.fuente FROM vip_billetera_cliente b JOIN "
                               "vip_cargas_externas e ON e.id = b.carga_id AND e.estado = 'lista' WHERE b.id_cliente = :i "
                               "ORDER BY b.periodo DESC LIMIT 1"), {"i": id_cliente})).first()
    if b is not None and salida.get("oportunidades") and salida["oportunidades"].get("en_la_lista"):
        g = salida["oportunidades"]["gasto_mensual"]
        sow = _r(100 * g / b[1]) if b[1] else None
        salida["billetera"] = {"periodo": _texto_mes(b[0]), "gasto_total_mensual": int(b[1]), "fuente": b[2],
                               "sow": sow, "gasto_afuera": max(0, int(b[1]) - g),
                               # Lo mismo que en Oportunidades: más de 100% no cierra (gasta más acá que en total).
                               "aviso": (AVISO_CLIENTE_MAS_DE_100
                                         if sow is not None and sow > 100 else None)}
    else:
        salida["billetera"] = {"disponible": False, **reglas.aca_va(
            "Acá va: cuánto gasta afuera (su gasto total, de una fuente externa).",
            "el gasto total de los clientes contando lo de afuera", COMO_BILLETERA)}
    v = (await db.execute(text("SELECT proxima_categoria, probabilidad_proxima, potencial_mensual, mes FROM "
                               "vip_cliente_valentina WHERE id_cliente = :i"), {"i": id_cliente})).first()
    salida["valentina"] = ({"proxima_categoria": v[0], "probabilidad": v[1], "potencial_mensual": v[2],
                            "mes": _texto_mes(v[3]) if v[3] else None, "estimacion": True} if v and v[0] else None)
    return salida


# ---------------------------------------------------------------------------
# Escenarios
# ---------------------------------------------------------------------------

_VERSION_ESCENARIOS = """
SELECT md5(concat_ws('|',
    (SELECT concat_ws(',', count(*), max(id), sum(filas), max(terminada_at)) FROM vip_cargas),
    (SELECT concat_ws(',', count(*), max(id), max(editada_at), max(anulada_at)) FROM vip_acciones),
    (SELECT concat_ws(',', count(*), max(medida_at)) FROM vip_accion_resultados),
    (SELECT concat_ws(',', count(*), max(id)) FROM vip_informes)))
"""


async def escenarios(db: AsyncSession, alcance: int | None = None) -> dict:
    """El cierre del año con y sin las acciones (clientes_vip_escenarios). Guardado por versión: cambia con las cargas,
    las acciones (medidas, corregidas o anuladas) y las predicciones de Valentina."""
    from app.services import clientes_vip_acciones as acciones_vip  # noqa: PLC0415

    datos = (await db.execute(text(_VERSION_ESCENARIOS))).scalar()
    version = _version("escenarios", datos, alcance)
    clave = f"escenarios:{alcance if alcance is not None else 'ritmo'}"
    guardado = await _guardado(db, version, clave)
    if guardado is not None:
        return guardado
    serie = await vip.serie_mensual(db)
    if not serie:
        raise ValueError("Todavía no hay datos cargados")
    ultimo = max(serie)
    siguiente = sumar_meses(ultimo, 1)
    pred = None
    for (p,) in (await db.execute(text("SELECT prediccion FROM vip_informes ORDER BY id DESC LIMIT 12"))).all():
        p = json.loads(p) if isinstance(p, str) else p
        if isinstance(p, dict) and p.get("mes") == _texto_mes(siguiente) and p.get("venta"):
            pred = p
            break
    de_valentina = pred is not None
    if pred is None:
        # La misma que la tarjeta Predicción de Qué hacer (el cálculo rápido del tablero), con su rango: antes el cierre
        # usaba otro número para el mismo mes.
        segs = await vip.segmentos(db)
        pred = {**vip.prediccion_global(serie, ultimo, sum(s["venta_esperada"] for s in segs)),
                "fuente": "cálculo rápido de la plataforma"}
    lista = await acciones_vip.listar(db)
    salida = esc.escenarios(serie, ultimo, pred, lista.get("rendimiento"), lista.get("acciones") or [], alcance)
    salida["prediccion_de_valentina"] = de_valentina
    await _guardar(db, version, clave, salida)
    return salida


# ---------------------------------------------------------------------------
# Estados mes a mes
# ---------------------------------------------------------------------------

_DELTA = """
SELECT g.celda, coalesce(sum(CASE WHEN m.mes = :mes THEN m.venta ELSE -m.venta END), 0)
FROM unnest(CAST(:ids AS bigint[]), CAST(:celdas AS int[])) AS g(id_cliente, celda)
JOIN vip_cliente_mes m ON m.id_cliente = g.id_cliente AND m.mes IN (:mes, :anterior)
GROUP BY g.celda
"""


async def estados(db: AsyncSession, mes: date | None, filtro: filtro_vip.Filtro, puede_cargar: bool = False) -> dict:
    """El bloque «estados:» del mes; con filtro, la matriz de los clientes del grupo (de su estado del mes anterior al
    de este mes; «Salió de la lista» no aplica: el grupo se arma con los de este mes) y lo esperado con la P de todos.
    La venta en juego, sin montos en los estados con menos de 10 clientes."""
    mes, ultimo, b, _marca = await leer_bloque(db, mes, "estados")
    salida = {**b, "ultimo_mes": _texto_mes(ultimo), "filtro": None}
    if b.get("disponible"):
        salida["en_juego"] = tapar_en_juego(b.get("en_juego"))
        salida["matriz"] = tapar_matriz(b.get("matriz"))
    if filtro.vacio() or not b.get("disponible"):
        return salida
    mes_, _u, perfil, pos = await filtro_vip.grupo(db, mes, filtro, puede_cargar)
    anterior = sumar_meses(mes_, -1)
    salida["filtro"] = filtro_vip.describir(filtro, perfil, len(pos), mes_, ultimo)
    if len(pos) < GRUPO_CHICO:
        return {k: salida[k] for k in ("v", "mes", "ultimo_mes", "filtro", "filas", "columnas")} | {
            "grupo_chico": True, "aviso": GRUPO_CHICO_TEXTO, "clientes": len(pos), "disponible": True}
    previo = (await filtro_vip.perfiles(db, [anterior])).get(anterior)
    m = [[0] * 7 for _ in range(7)]
    ids, celdas = [], []
    n_T = [0] * 6
    gasto = [0.0] * 6
    for i in pos:
        e = perfil.estado[i]
        if e >= 6:
            continue
        n_T[e] += 1
        gasto[e] += perfil.venta_12m[i] / 12
        j = previo.posicion(perfil.ids[i]) if previo is not None else None
        fila = previo.estado[j] if j is not None and previo.estado[j] < 6 else 6
        m[fila][e] += 1
        ids.append(perfil.ids[i])
        celdas.append(fila * 7 + e)
    delta = [[0] * 7 for _ in range(7)]
    if ids:
        for celda, d in (await db.execute(text(_DELTA), {"ids": ids, "celdas": celdas, "mes": mes_,
                                                         "anterior": anterior})).all():
            delta[celda // 7][celda % 7] = int(d)
    # Δventa de una celda con menos de 10 clientes: sin el monto (describiría a esos clientes).
    salida["matriz"] = tapar_matriz({
        "clientes": m, "delta_venta": delta, "en_el_mes": n_T,
        "aviso": AVISO_ENTRO_A_LA_LISTA})
    salida["prueba_hacia_atras"] = None
    if not b.get("P"):
        salida.update({"esperado": None, "en_juego": None})
        return salida
    P = [[(x or 0) / 100 for x in fila] for fila in b["P"]["proporciones"]]
    esperado = [sum(n_T[i] * P[i][j] for i in range(6)) for j in range(7)]
    malos = [reglas.ESTADOS.index("En riesgo"), reglas.ESTADOS.index("Perdido")]
    en_juego = [{"estado": reglas.ESTADOS[i], "clientes": n_T[i], "gasto_mensual": round(gasto[i]),
                 "probabilidad": _r(100 * sum(P[i][j] for j in malos)),
                 "venta_en_juego": round(gasto[i] * sum(P[i][j] for j in malos))} for i in range(6) if i not in malos]
    salida.update({
        "esperado": {"mes": _texto_mes(sumar_meses(mes_, 1)),
                     "estados": [{"estado": b["columnas"][j], "clientes": round(esperado[j])} for j in range(7)],
                     "aviso": AVISO_MATRIZ_DE_TODOS},
        "en_juego": tapar_en_juego({"filas": en_juego, "total": sum(x["venta_en_juego"] for x in en_juego)}),
    })
    return salida


# ---------------------------------------------------------------------------
# Para Valentina: solo totales
# ---------------------------------------------------------------------------

async def _o_motivo(coro):
    try:
        return await coro
    except SinBloque as exc:
        return {"no_esta": exc.mensaje}
    except (ValueError, LookupError, filtro_vip.SinPerfil, filtro_vip.FiltroInvalido) as exc:
        return {"no_esta": getattr(exc, "mensaje", None) or str(exc)}


def _sin_listas_de_articulos(x: dict) -> dict:
    return {k: v for k, v in x.items() if k not in ("por_precio", "por_costo", "saltos_de_precio", "columnas_articulos")}


def resumen_de(que: str, datos: dict) -> dict:
    """Lo que Valentina lee de cada sección: totales, nunca un cliente, y sin montos de una parte con menos de 10
    clientes (ya vienen tapadas de cada sección; acá no se agrega ninguna lista de clientes). Pura."""
    if "no_esta" in datos or datos.get("grupo_chico"):
        return datos
    if que == "dias":
        semana = (datos.get("semana") or {})
        doce = (semana.get("doce_meses") or {}).get("filas") or []
        return {"mes": datos.get("mes"), "sin_filtrar": True,
                "semana_12_meses": [{"dia": f["nombre"], "indice": f["indice"], "desde": f["indice_desde"],
                                     "hasta": f["indice_hasta"]} for f in doce] if semana.get("disponible") else semana,
                "tramos_del_mes": (datos.get("dia_del_mes") or {}).get("tramos"),
                "canal": (datos.get("canal") or {}).get("mes"),
                "eventos": [{"tipo": g["banda"], "acciones": g["acciones"], "dias": g["dias"],
                             "medidas": [{"nombre": e["nombre"], "variacion": (e.get("medicion") or {}).get("variacion")}
                                         for e in g["eventos"][:5]]}
                            for g in ((datos.get("eventos") or {}).get("grupos") or [])][:8]}
    if que == "margen":
        c = datos.get("comparacion") or {}
        return {"mes": datos.get("mes"), "contra": datos.get("contra"), **(_sin_listas_de_articulos(c) if c.get("disponible")
                                                                        else {k: c.get(k) for k in ("aca_va", "falta", "quien",
                                                                                                    "como", "motivo",
                                                                                                    "por_categoria")})}
    if que == "oportunidades":
        cdm = datos.get("compran_de_menos") or {}
        return {"mes": datos.get("mes"), "filtro": (datos.get("filtro") or {}).get("texto"),
                "compran_de_menos": {k: cdm.get(k) for k in ("total", "desde", "hasta", "clientes", "aviso_pocos")}
                | {"categorias": (cdm.get("filas") or [])[:8]},
                "techo": {k: (datos.get("techo") or {}).get(k) for k in ("clientes", "gasto", "podrian_75", "podrian_90")},
                "billetera": {k: v for k, v in (datos.get("billetera") or {}).items() if k != "techo"},
                "primera_compra": (datos.get("primera_compra") or [])[:6], "puentes": (datos.get("puentes") or [])[:6],
                "estimacion": True}
    if que == "ofertas":
        return {"mes": datos.get("mes"), "filtro": (datos.get("filtro") or {}).get("texto"),
                **{k: datos.get(k) for k in ("clientes", "con_oferta", "por_tipo", "valor_mensual", "sin_oferta",
                                             "sin_oferta_desde", "sin_oferta_hasta", "sin_medir", "regla_valor",
                                             "aviso_pocos", "aviso_sin_prueba")},
                "categorias": (datos.get("categorias") or [])[:8], "estimacion": True}
    if que == "escenarios":
        return {k: datos.get(k) for k in ("anio", "ultimo_mes", "sin_acciones", "con_acciones", "acciones", "aviso",
                                          "error_medio_pct", "tendencia", "tendencia_sin_acciones")} | {"estimacion": True}
    if que == "estados":
        return {k: datos.get(k) for k in ("mes", "filtro", "esperado", "en_juego", "P", "motivo")} | {
            "errores_prueba_hacia_atras": (datos.get("prueba_hacia_atras") or {}).get("errores"), "estimacion": True}
    return datos


async def resumen_para_valentina(db: AsyncSession, mes: date | None, filtro: filtro_vip.Filtro | None = None,
                                 secciones=SECCIONES) -> dict:
    """Las 6 partes de la etapa 5 en totales, para Valentina (su cuenta de agente o el chat): nunca un id, y sin montos
    de un grupo de menos de 10 ni de una parte del grupo con menos de 10."""
    filtro = filtro or filtro_vip.Filtro()
    salida = {}
    for que in secciones:
        if que == "dias":
            datos = await _o_motivo(dias(db, mes))
        elif que == "margen":
            datos = await _o_motivo(margen(db, mes, "anio_anterior"))
        elif que == "oportunidades":
            datos = await _o_motivo(oportunidades(db, mes, filtro))
        elif que == "ofertas":
            datos = await _o_motivo(ofertas(db, mes, filtro))
        elif que == "escenarios":
            datos = await _o_motivo(escenarios(db))
        else:
            datos = await _o_motivo(estados(db, mes, filtro))
        salida[que] = resumen_de(que, datos)
    return {"mes": None if mes is None else _texto_mes(mes), "secciones": salida,
            "nota": "Solo totales: nunca un cliente. Lo estimado va con su regla en cada sección de la pantalla."}
