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

Nada de un cliente en el registro ni en lo que lee Valentina: solo totales (y sin montos con menos de 10 clientes).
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
from app.services.clientes_vip_reglas import dias_del_mes, mes_de, nombre_mes, sumar_meses
from app.services.vip_resumenes import dias as dias_
from app.services.vip_resumenes import oportunidad as op
from app.services.vip_resumenes import perfil as pf
from app.services.vip_resumenes import reglas

logger = logging.getLogger(__name__)

GRUPO_CHICO = filtro_vip.GRUPO_CHICO
TOPE_GUARDADOS = 24
SECCIONES = ("dias", "margen", "oportunidades", "ofertas", "escenarios", "estados")
PREPARANDO = "La etapa 5 de Clientes VIP se está preparando: probá de nuevo en unos minutos."
COMO_BILLETERA = ("Subir el gasto mensual total (con lo que gastan afuera, sin IVA) por cliente o por segmento en "
                  "Clientes VIP › Cargar billetera, con su fuente (una encuesta, un estudio de mercado).")
GRUPO_CHICO_TEXTO = (f"El grupo tiene menos de {GRUPO_CHICO} clientes: no se dan montos (sería describir a esos "
                     "clientes). Probá con un grupo más grande.")
REGLA_SOW = ("La parte de la billetera (share of wallet) es el gasto VIP mensual (12 meses ÷ 12) sobre el gasto mensual "
             "total de la fuente. «Gasto afuera» es lo que la fuente dice que gastan de más que en Tienda Inglesa. Si "
             "pasa de 100%, puede ser que la fuente venga con IVA o sea anual: se avisa.")
NO_SE_FILTRA = {
    "primera_compra": "No se filtra: las primeras compras y los puentes son de todos los clientes VIP.",
    "puentes": "No se filtra: los puentes se miden con todos los clientes VIP (con un grupo quedan muy pocos casos).",
    "techo_por_quintil": "Con filtro, el techo va sumado para el grupo.",
}


class SinBloque(Exception):
    """Lo que pide no está armado todavía (409, con el motivo)."""

    def __init__(self, estado: str, mensaje: str):
        super().__init__(mensaje)
        self.estado, self.mensaje = estado, mensaje


class Preparando(Exception):
    """Las tablas de la 0125 todavía no están (la migración corre con el servidor ya atendiendo): 503."""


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
    """Si ya están las tablas de la 0125. Hasta verlas una vez, en un punto de guardado (si fallan, el pedido sigue)."""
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
    elif pendiente or texto in est["listos"]:
        cual = est["estado"] if est["estado"] != "al_dia" else "pendiente"
    else:
        cual = "fuera"
    que = _QUE[bloque]
    return SinBloque(cual, _MENSAJES[cual].format(que=que, que_min=que[0].lower() + que[1:], mes=nombre_mes(mes),
                                                  Mes=nombre_mes(mes).capitalize(), n=est["meses_con_informe"]))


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


async def margen(db: AsyncSession, mes: date | None, contra: str, categoria: str | None = None) -> dict:
    """El bloque «margen:» contra el año anterior o el mes anterior. Sin margen por artículo, lo de categoría y el «Acá
    va». Con `categoria` (su clave o su nombre), solo esa categoría y sus artículos."""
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
        nombre = cats[0]["categoria"]
        comp = {**comp, "categorias": cats, "por_precio": [a for a in comp["por_precio"] if a[2] == nombre],
                "por_costo": [a for a in comp["por_costo"] if a[2] == nombre], "categoria": nombre}
    return {**{k: v for k, v in b.items() if k != "comparaciones"}, "ultimo_mes": _texto_mes(ultimo),
            "contra": contra, "comparacion": comp}


# ---------------------------------------------------------------------------
# Oportunidades y ofertas
# ---------------------------------------------------------------------------

# Los blobs ya leídos (por mes, huella y cuándo se guardó): un grupo del filtro no vuelve a bajar y descomprimir el del
# mes (unos 0,8 MB con 10.000 clientes) en cada pedido. Como mucho los 3 meses que quedan (~1 MB cada uno ya leído).
_BLOBS: dict[tuple, op.Oportunidades] = {}
TOPE_BLOBS = 3


async def _blob(db: AsyncSession, mes: date) -> op.Oportunidades | None:
    marca = (await db.execute(text("SELECT huella, created_at FROM vip_cliente_oportunidad WHERE mes = :m"),
                              {"m": mes})).first()
    if marca is None:
        return None
    clave = (mes, marca[0], marca[1])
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


def por_que(oferta: dict, o: op.Oportunidades, i: int) -> str:
    """El porqué de una oferta, con sus números. Pura."""
    cat = (oferta["categoria"] or {}).get("nombre") or "esa categoría"
    valor = f"$ {oferta['valor']:,}".replace(",", ".")
    if oferta["tipo"] == "compra_de_menos":
        pc = next((x[2] for x in o.menos_de([i]) if x[0] == oferta["cat"]), None)
        parte = f"el {pc}% de sus parecidos" if pc is not None else "la mayoría de sus parecidos"
        return f"Compra {cat} {parte} y él no, o mucho menos: ellos gastan {valor} por mes en {cat}."
    if oferta["tipo"] == "puente":
        puente = o.subcategoria(o.puente[i]) if o.puente[i] >= 0 else None
        tasa = next((t for s_, k, t in o.meta.get("tasas_puente") or [] if s_ == o.puente[i] and k == oferta["cat"]),
                    None)
        nombre_p = puente["nombre"] if puente else "el puente"
        return (f"Compró {nombre_p} el mes pasado: de los que la compran, el {round(100 * tasa, 1)}% empieza con {cat} "
                f"en los 3 meses siguientes." if tasa is not None else
                f"Compró {nombre_p} el mes pasado, que suele venir antes de empezar con {cat}.")
    banda = (o.meta.get("bandas") or {}).get("volver") or []
    cuando = banda[oferta["banda"]] if 0 <= oferta["banda"] < len(banda) else "varios meses"
    return f"Compraba {cat} ({cuando}) y no la compró en los últimos 3 meses: gastaba {valor} por mes."


def _confianza(of: dict) -> tuple[float | None, float | None, float | None]:
    c = of.get("confianza") or {}
    return c.get("tasa"), c.get("desde"), c.get("hasta")


def agregar_ofertas(o: op.Oportunidades, posiciones: list[int]) -> dict:
    """La próxima mejor oferta de un grupo: por categoría (cuántos la tienen primera y segunda, por tipo, el $ esperado
    con su rango y la confianza media), las subcategorías y productos más ofrecidos. Pura."""
    por_cat: dict[int, dict] = {}
    por_sub: dict[int, list] = {}
    tipos = {t: 0 for t in op.TIPOS}
    con_oferta = 0
    for i in posiciones:
        ofertas = o.ofertas(i)
        if ofertas:
            con_oferta += 1
        for lugar, of in enumerate(ofertas, start=1):
            tasa, lo, hi = _confianza(of)
            tasa = tasa or 0.0
            x = por_cat.setdefault(of["cat"], {"primera": 0, "segunda": 0, "por_tipo": {t: 0 for t in op.TIPOS},
                                               "esperado": 0.0, "desde": 0.0, "hasta": 0.0, "conf": 0.0, "n": 0})
            x["primera" if lugar == 1 else "segunda"] += 1
            x["por_tipo"][of["tipo"]] += 1
            tipos[of["tipo"]] += 1
            x["esperado"] += tasa * of["valor"]
            x["desde"] += (lo if lo is not None else tasa) * of["valor"]
            x["hasta"] += (hi if hi is not None else tasa) * of["valor"]
            x["conf"] += tasa
            x["n"] += 1
            if of["sub"] >= 0:
                s = por_sub.setdefault(of["sub"], [0, 0.0])
                s[0] += 1
                s[1] += tasa * of["valor"]
    filas = []
    for k, x in por_cat.items():
        cat = o.categoria(k) or {"clave": None, "nombre": "Sin categoría"}
        principal = max(x["por_tipo"], key=lambda t: x["por_tipo"][t])
        filas.append({"categoria": cat["nombre"], "clave": cat["clave"], "como_primera": x["primera"],
                      "como_segunda": x["segunda"], "por_tipo": x["por_tipo"], "por_que": op.NOMBRES_TIPO[principal],
                      "esperado": round(x["esperado"]), "desde": round(x["desde"]), "hasta": round(x["hasta"]),
                      "confianza_media": _r(100 * x["conf"] / x["n"]), "nivel": op.nivel(x["conf"] / x["n"])})
    filas.sort(key=lambda f: (-f["esperado"], f["categoria"]))
    subs = []
    for s, (n, esperado) in sorted(por_sub.items(), key=lambda kv: (-kv[1][1], kv[0]))[:20]:
        sub = o.subcategoria(s)
        cat = o.categoria(o.meta["subcategorias"][s][0])
        subs.append({"subcategoria": sub["nombre"], "categoria": (cat or {}).get("nombre"), "clientes": n,
                     "esperado": round(esperado), "producto": sub["producto"]})
    return {"clientes": len(posiciones), "con_oferta": con_oferta, "por_tipo": tipos, "categorias": filas,
            "subcategorias": subs, "esperado": sum(f["esperado"] for f in filas),
            "desde": sum(f["desde"] for f in filas), "hasta": sum(f["hasta"] for f in filas)}


# El rango de Wilson con los 30 parecidos: hay 31 valores posibles.
_WILSON_30 = [op.wilson(k, reglas.VECINOS)[1:] for k in range(reglas.VECINOS + 1)]


def compran_de_menos_del_grupo(o: op.Oportunidades, posiciones: list[int]) -> dict:
    """«Compran de menos» por categoría para un grupo, con la lista del blob (la brecha y la parte de los parecidos de
    cada cliente y categoría). Pura."""
    por: dict[int, list] = {}
    for k, brecha, pc in o.menos_de(sorted(posiciones)):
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
            "hasta": sum(f["hasta"] for f in filas)}


def techo_del_grupo(o: op.Oportunidades, posiciones: list[int]) -> dict:
    gasto = sum(o.gasto[i] for i in posiciones)
    p75 = sum(max(0, o.techo75[i] - o.gasto[i]) for i in posiciones if o.techo75[i] > 0)
    p90 = sum(max(0, o.techo90[i] - o.gasto[i]) for i in posiciones if o.techo90[i] > 0)
    return {"estimacion": True, "clientes": sum(1 for i in posiciones if o.techo75[i] > 0), "gasto": gasto,
            "podrian_75": p75, "podrian_90": p90}


# La billetera: el período más nuevo hasta el mes (o el más nuevo de todos si no hay hasta el mes).
_BILLETERA = """
WITH p AS (SELECT coalesce((SELECT max(periodo) FROM vip_billetera_cliente WHERE periodo <= :mes),
                           (SELECT max(periodo) FROM vip_billetera_cliente)) AS cliente,
                  coalesce((SELECT max(periodo) FROM vip_billetera_segmento WHERE periodo <= :mes),
                           (SELECT max(periodo) FROM vip_billetera_segmento)) AS segmento)
SELECT p.cliente, p.segmento,
       (SELECT json_build_array(e.fuente, e.archivo, e.terminada_at) FROM vip_billetera_cliente b
          JOIN vip_cargas_externas e ON e.id = b.carga_id WHERE b.periodo = p.cliente LIMIT 1),
       (SELECT json_build_array(e.fuente, e.archivo, e.terminada_at) FROM vip_billetera_segmento b
          JOIN vip_cargas_externas e ON e.id = b.carga_id WHERE b.periodo = p.segmento LIMIT 1)
FROM p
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


def _valor_de(perfil: pf.Perfil, i: int, dimension: str) -> str | None:
    if dimension == "quintil":
        q = perfil.quintil[i]
        return f"Q{q}" if q else filtro_vip.SIN_COMPRAS_12M
    if dimension == "canal":
        c = perfil.canal[i]
        return pf.CANALES[c] if perfil.hay_canal and c != pf.SIN_CANAL else None
    if dimension == "tipo":
        return reglas.TIPOS[perfil.tipo[i]]
    if dimension == "estado":
        return reglas.ESTADOS[perfil.estado[i]]
    if dimension == "sucursal":
        s = perfil.sucursal[i]
        return perfil.sucursales[s] if s >= 0 else None
    return "Todos"


def _coincide(dimension: str, valor: str, del_perfil: str | None) -> bool:
    if del_perfil is None:
        return False
    a, b = filtro_vip._slug(valor), filtro_vip._slug(del_perfil)
    return a == b or (dimension == "quintil" and a.lstrip("q") == b.lstrip("q"))


async def billetera(db: AsyncSession, mes: date, perfil: pf.Perfil | None, pos: list[int] | None,
                    techo: dict | None) -> dict:
    """Cuánto de la billetera de cada cliente se lleva Tienda Inglesa (share of wallet), con la fuente; por cliente si
    hay ese dato (y entonces para el grupo), y si no, por segmento. Sin dato: «Acá va» y el techo estimado."""
    fila = (await db.execute(text(_BILLETERA), {"mes": mes})).first()
    p_cli, p_seg, f_cli, f_seg = fila if fila else (None, None, None, None)
    if p_cli is None and p_seg is None:
        return {"disponible": False, **reglas.aca_va(
            "Acá va: cuánto gastan afuera (el gasto total de cada cliente, de una fuente externa). Mientras tanto, el "
            "techo estimado: lo que gastan en Tienda Inglesa los que más gastan entre los clientes como ellos.",
            "el gasto total de los clientes contando lo de afuera", COMO_BILLETERA),
            "techo": techo, "regla": REGLA_SOW}
    salida: dict = {"disponible": True, "regla": REGLA_SOW, "estimacion": False}

    def fuente(f):
        if isinstance(f, str):
            f = json.loads(f)
        return {"fuente": f[0], "archivo": f[1], "cargada": f[2]} if f else None
    if p_cli is not None and perfil is not None:
        externos = dict((await db.execute(text("SELECT id_cliente, gasto_mensual FROM vip_billetera_cliente WHERE "
                                               "periodo = :p"), {"p": p_cli})).all())
        sel = pos if pos is not None else range(len(perfil))
        filas = []
        afuera = 0.0
        mas_de_100 = 0
        for i in sel:
            g = externos.get(perfil.ids[i])
            if g is None or g <= 0:
                continue
            vip_mes = perfil.venta_12m[i] / 12
            s = vip_mes / g
            mas_de_100 += s > 1
            afuera += max(0.0, g - vip_mes)
            filas.append((i, 100 * s))
        por_dim = {}
        for d in _DIMS_SOW:
            grupos: dict[str, list[float]] = {}
            for i, s in filas:
                v = _valor_de(perfil, i, d)
                if v is not None:
                    grupos.setdefault(v, []).append(s)
            por_dim[d] = [{"valor": v, "clientes": len(xs), **_cuantiles(xs)} for v, xs in sorted(grupos.items())]
        salida["por_cliente"] = {
            "periodo": _texto_mes(p_cli), **(fuente(f_cli) or {}), "clientes_con_dato": len(filas),
            "de": len(list(sel)), "sow": _cuantiles([s for _i, s in filas]), "gasto_afuera": round(afuera),
            "por_segmento": por_dim, "mas_de_100": mas_de_100,
            "aviso": (f"{mas_de_100} clientes dan más de 100%: puede ser que la fuente venga con IVA o sea anual."
                      if mas_de_100 else None)}
    if p_seg is not None:
        segs = (await db.execute(text("SELECT dimension, valor, gasto_mensual, clientes FROM vip_billetera_segmento WHERE "
                                      "periodo = :p ORDER BY dimension, valor"), {"p": p_seg})).all()
        filas_s = []
        for d, v, g, n in segs:
            vip_mes, cuantos = None, 0
            if perfil is not None:
                sel = [i for i in (pos if pos is not None else range(len(perfil)))
                       if d == "todos" or _coincide(d, v, _valor_de(perfil, i, d))]
                cuantos = len(sel)
                vip_mes = sum(perfil.venta_12m[i] for i in sel) / 12 / cuantos if cuantos else None
            s = 100 * vip_mes / g if vip_mes is not None and g else None
            filas_s.append({"dimension": d, "valor": v, "gasto_mensual_fuente": g, "clientes_fuente": n,
                            "clientes_vip": cuantos, "gasto_vip_mensual": _r(vip_mes, 0), "sow": _r(s),
                            "gasto_afuera": round(max(0.0, g - vip_mes) * cuantos) if vip_mes is not None else None,
                            "mas_de_100": bool(s and s > 100)})
        salida["por_segmento"] = {"periodo": _texto_mes(p_seg), **(fuente(f_seg) or {}), "filas": filas_s,
                                  "aviso": ("Algún segmento da más de 100%: puede ser que la fuente venga con IVA o sea "
                                            "anual." if any(f["mas_de_100"] for f in filas_s) else None)}
    salida["techo"] = techo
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


async def oportunidades(db: AsyncSession, mes: date | None, filtro: filtro_vip.Filtro, puede_cargar: bool = False) -> dict:
    """El bloque «oportunidades:» del mes: la billetera (SOW con su fuente, o «Acá va» con el techo), lo que compran de
    menos por categoría, el techo y, por categoría, la primera compra y los puentes. Con filtro, lo de ese grupo (la
    primera compra y los puentes son de todos y lo dice)."""
    mes, ultimo, b, _marca = await leer_bloque(db, mes, "oportunidades")
    salida = {**b, "ultimo_mes": _texto_mes(ultimo)}
    if filtro.vacio():
        try:
            _m, _u, perfil, _pos = await filtro_vip.grupo(db, mes, filtro, puede_cargar, filtrado=False)
        except filtro_vip.SinPerfil:
            perfil = None      # sin el perfil del mes, la billetera va sin cruzar con cada cliente
        salida["billetera"] = await billetera(db, mes, perfil, None, b.get("techo"))
        salida["filtro"] = None
        return salida
    perfil, pos, o, pos_o, describir = await _grupo_y_blob(db, mes, filtro, puede_cargar)
    salida["filtro"] = describir
    salida["no_se_filtra"] = NO_SE_FILTRA
    if len(pos) < GRUPO_CHICO:
        return {**{k: salida[k] for k in ("v", "mes", "ultimo_mes", "filtro", "reglas")}, "grupo_chico": True,
                "aviso": GRUPO_CHICO_TEXTO, "clientes": len(pos)}
    techo = techo_del_grupo(o, pos_o)
    salida["compran_de_menos"] = compran_de_menos_del_grupo(o, pos_o)
    salida["techo"] = techo
    salida["billetera"] = await billetera(db, mes, perfil, pos, techo)
    return salida


async def oportunidad_categoria(db: AsyncSession, mes: date | None, categoria: str) -> dict:
    """El detalle de una categoría: compran de menos, la primera compra (entradas, gasto del primer mes y cuántos
    vuelven), los puentes (lift, rango y producto representativo) y las ofertas."""
    from app.services.clientes_vip_reglas import clave as clave_de  # noqa: PLC0415

    mes, ultimo, b, _marca = await leer_bloque(db, mes, "oportunidades")
    k = clave_de(categoria)

    def de(lista, campo="clave"):
        return next((x for x in lista or [] if clave_de(x.get(campo) or "") == k or clave_de(x.get("categoria") or "") == k),
                    None)
    primera = de(b.get("primera_compra"))
    puentes = de(b.get("puentes"))
    menos = de((b.get("compran_de_menos") or {}).get("filas"))
    ofertas = de((b.get("ofertas") or {}).get("filas"))
    if not any((primera, puentes, menos, ofertas)):
        raise LookupError("Esa categoría no está en las oportunidades de ese mes")
    nombre = next(x.get("categoria") for x in (primera, puentes, menos, ofertas) if x)
    return {"mes": _texto_mes(mes), "ultimo_mes": _texto_mes(ultimo), "categoria": nombre, "primera_compra": primera,
            "puentes": puentes, "compran_de_menos": menos, "ofertas": ofertas, "reglas": b.get("reglas"),
            "estimacion": True}


async def ofertas(db: AsyncSession, mes: date | None, filtro: filtro_vip.Filtro, puede_cargar: bool = False) -> dict:
    """La próxima mejor oferta del grupo (o de todos): qué categoría, subcategoría y producto, a cuántos, por qué, la
    confianza y el $ esperado con su rango; y la confianza de cada tipo y banda. Guardado por versión."""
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
    salida = {**base, **agregar_ofertas(o, pos_o), "grupo_chico": False}
    await _guardar(db, version, clave, salida)
    return salida


def _csv(v) -> str:
    return vip._celda(v)


async def ofertas_lista(db: AsyncSession, mes: date | None, filtro: filtro_vip.Filtro, puede_cargar: bool = False):
    """(nombre del archivo, cantidad, huella, las líneas del CSV) para accionar: id_cliente; ofrecer; subcategoría;
    producto; por qué; confianza (la primera oferta de cada cliente del grupo que tiene una)."""
    mes, _ultimo, _b, _marca = await leer_bloque(db, mes, "oportunidades")
    perfil, pos, o, pos_o, describir = await _grupo_y_blob(db, mes, filtro, puede_cargar)
    lineas = ["id_cliente;ofrecer;subcategoria;producto;por_que;confianza\n"]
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


async def cliente(db: AsyncSession, id_cliente: int) -> dict:
    """Lo de un cliente: sus 2 ofertas con el porqué, la brecha, el techo, lo que compra de menos, la parte de su
    billetera si hay dato, su estado mes a mes (de los perfiles) y la próxima categoría de Valentina al lado."""
    fila = (await db.execute(text("SELECT mes, datos FROM vip_cliente_oportunidad ORDER BY mes DESC LIMIT 1"))).first()
    salida: dict = {"id_cliente": id_cliente, "estimacion": True}
    if fila is None:
        salida["oportunidades"] = None
        salida["aviso"] = "Las oportunidades de cada cliente todavía no están armadas."
    else:
        o = op.leer(bytes(fila[1]))
        i = o.posicion(id_cliente)
        if i is None:
            salida["oportunidades"] = {"mes": o.mes, "en_la_lista": False}
        else:
            ofs = o.ofertas(i)
            for of in ofs:
                of["por_que"] = por_que(of, o, i)
                of["nivel"] = op.nivel((of.get("confianza") or {}).get("tasa"))
                for k in ("cat", "sub", "tipo_cod"):
                    of.pop(k, None)
            menos = [{"categoria": (o.categoria(k) or {}).get("nombre"), "brecha": b, "parte_parecidos": pc}
                     for k, b, pc in o.menos_de([i])]
            menos.sort(key=lambda x: -x["brecha"])
            puente = o.subcategoria(o.puente[i]) if o.puente[i] >= 0 else None
            salida["oportunidades"] = {
                "mes": o.mes, "en_la_lista": True, "ofertas": ofs, "gasto_mensual": o.gasto[i],
                "brecha": o.brecha[i], "compra_de_menos": menos,
                "techo": {"p75": o.techo75[i], "p90": o.techo90[i], "podria_75": max(0, o.techo75[i] - o.gasto[i]),
                          "podria_90": max(0, o.techo90[i] - o.gasto[i]), "estimacion": True},
                "puente": puente, "reglas": None}
    # El estado mes a mes (los últimos 13 perfiles).
    estados = []
    for m, datos in (await db.execute(text("SELECT mes, datos FROM vip_cliente_perfil ORDER BY mes DESC LIMIT 13"))).all():
        p = pf.leer_perfil(bytes(datos))
        j = p.posicion(id_cliente)
        estados.append({"mes": _texto_mes(m), "estado": reglas.ESTADOS[p.estado[j]] if j is not None else None})
    salida["estados"] = sorted(estados, key=lambda x: x["mes"])
    # La billetera, si hay dato.
    b = (await db.execute(text("SELECT b.periodo, b.gasto_mensual, e.fuente FROM vip_billetera_cliente b JOIN "
                               "vip_cargas_externas e ON e.id = b.carga_id WHERE b.id_cliente = :i ORDER BY b.periodo DESC "
                               "LIMIT 1"), {"i": id_cliente})).first()
    if b is not None and salida.get("oportunidades") and salida["oportunidades"].get("en_la_lista"):
        g = salida["oportunidades"]["gasto_mensual"]
        salida["billetera"] = {"periodo": _texto_mes(b[0]), "gasto_total_mensual": int(b[1]), "fuente": b[2],
                               "sow": _r(100 * g / b[1]) if b[1] else None,
                               "gasto_afuera": max(0, int(b[1]) - g)}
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
    lista = await acciones_vip.listar(db)
    salida = esc.escenarios(serie, ultimo, pred, lista.get("rendimiento"), lista.get("acciones") or [], alcance)
    salida["prediccion_de_valentina"] = bool(pred)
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
    de este mes; «Salió de la lista» no aplica: el grupo se arma con los de este mes) y lo esperado con la P de todos."""
    mes, ultimo, b, _marca = await leer_bloque(db, mes, "estados")
    salida = {**b, "ultimo_mes": _texto_mes(ultimo), "filtro": None}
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
    P = [[(x or 0) / 100 for x in fila] for fila in b["P"]["proporciones"]]
    esperado = [sum(n_T[i] * P[i][j] for i in range(6)) for j in range(7)]
    malos = [reglas.ESTADOS.index("En riesgo"), reglas.ESTADOS.index("Perdido")]
    en_juego = [{"estado": reglas.ESTADOS[i], "clientes": n_T[i], "gasto_mensual": round(gasto[i]),
                 "probabilidad": _r(100 * sum(P[i][j] for j in malos)),
                 "venta_en_juego": round(gasto[i] * sum(P[i][j] for j in malos))} for i in range(6) if i not in malos]
    salida.update({
        "matriz": {"clientes": m, "delta_venta": delta, "en_el_mes": n_T,
                   "aviso": ("Del grupo de este mes: la fila «Entró a la lista» son los del grupo que no estaban en la "
                             "lista el mes anterior. «Salió de la lista» no aplica (el grupo se arma con los de este mes).")},
        "esperado": {"mes": _texto_mes(sumar_meses(mes_, 1)),
                     "estados": [{"estado": b["columnas"][j], "clientes": round(esperado[j])} for j in range(7)],
                     "aviso": ("Con la matriz de todos los clientes VIP (P), sin las entradas a la lista y sin rango: un "
                               "grupo tiene muy pocos casos para armar la suya.")},
        "prueba_hacia_atras": None,
        "en_juego": {"filas": en_juego, "total": sum(x["venta_en_juego"] for x in en_juego)},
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
    """Lo que Valentina lee de cada sección: totales, nunca un cliente. Pura."""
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
        return {"mes": datos.get("mes"), "filtro": (datos.get("filtro") or {}).get("texto"),
                "compran_de_menos": {k: (datos.get("compran_de_menos") or {}).get(k) for k in ("total", "desde", "hasta")}
                | {"categorias": ((datos.get("compran_de_menos") or {}).get("filas") or [])[:8]},
                "techo": {k: (datos.get("techo") or {}).get(k) for k in ("clientes", "gasto", "podrian_75", "podrian_90")},
                "billetera": {k: v for k, v in (datos.get("billetera") or {}).items() if k != "techo"},
                "primera_compra": (datos.get("primera_compra") or [])[:6], "puentes": (datos.get("puentes") or [])[:6],
                "estimacion": True}
    if que == "ofertas":
        return {"mes": datos.get("mes"), "filtro": (datos.get("filtro") or {}).get("texto"),
                **{k: datos.get(k) for k in ("clientes", "con_oferta", "por_tipo", "esperado", "desde", "hasta")},
                "categorias": (datos.get("categorias") or [])[:8], "estimacion": True}
    if que == "escenarios":
        return {k: datos.get(k) for k in ("anio", "ultimo_mes", "sin_acciones", "con_acciones", "acciones", "aviso",
                                          "error_medio_pct", "tendencia")} | {"estimacion": True}
    if que == "estados":
        return {k: datos.get(k) for k in ("mes", "filtro", "esperado", "en_juego", "P")} | {
            "errores_prueba_hacia_atras": (datos.get("prueba_hacia_atras") or {}).get("errores"), "estimacion": True}
    return datos


async def resumen_para_valentina(db: AsyncSession, mes: date | None, filtro: filtro_vip.Filtro | None = None,
                                 secciones=SECCIONES) -> dict:
    """Las 6 partes de la etapa 5 en totales, para Valentina (su cuenta de agente o el chat): nunca un id, y sin montos
    de un grupo de menos de 10."""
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
