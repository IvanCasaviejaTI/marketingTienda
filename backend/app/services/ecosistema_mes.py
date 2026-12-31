"""Ecosistema conectado, etapa 1: «El mes», lo que pasó en un mes en una sola línea de tiempo (29/12/2026).

Ivan (28/12/2026, con su OK el 29/12): «tenemos un core con información de todo tipo, desde acciones hasta clientes
hasta compras; la idea es que la plataforma tenga casi vida propia, que se conecte todo entre sí: que sepa que este
mes hubo X acciones de X cosas y que, al analizar Clientes VIP, nos dé la respuesta: acá a los VIP les sirvió esa promo
porque tenía descuento en productos que compran normalmente, o acá estuvo flojo contra el período anterior porque hubo
tal acción». La etapa 1 junta en un solo lugar qué pasó en un mes, sin cargar nada a mano, con lo que la plataforma ya
tiene (una fuente por cosa, FUENTES):

- «calendario»: las acciones del Calendario de Tienda Inglesa (calendario_barras: las comerciales, las campañas de
  Retail Media, los headers cargados a mano y los envíos sueltos), con el canal de sus piezas (calendario_piezas).
- «competencia»: las campañas de la competencia de la corrida de cada día hábil (el Storage, campanas/AAAA-MM-DD.json:
  las mismas de «Mi competencia»), una por campaña aunque se vea muchos días, con su sección de Tienda (la guardada
  por día en campanas/secciones/, o la que corrigió Valentina en el banner) y qué tan fuerte es (la cuenta del mail).
- «precios»: los cambios de precio de las listas de monitoreo y relacionadas que la persona ve (las suyas y las
  compartidas con ella: watchlist_precio_historial). Un cambio es un precio distinto del anterior del mismo producto y
  sucursal, en la misma moneda (el paso de pesos a dólares del 12/12 no es un cambio). Un evento por día.
- «vip»: las acciones registradas en Clientes VIP (vip_acciones), sin las anuladas. Solo totales: ningún id de cliente.

Cada evento dice sus fechas (recortadas al mes, y si empezó antes o sigue después), su fuente, tipo, canales, título,
quién (la cadena, el grupo), los productos que toca cuando el dato existe (si no existe, ninguno: la pantalla dice «sin
productos», nada inventado) y sus categorías.

Las categorías se normalizan a las secciones de Tienda (las 14 del feed del e-commerce, secciones_ti.SECCIONES, las
mismas de «Mi competencia»), con «Sección > Subsección» cuando se sabe, y cada una con su clave en mayúsculas y sin
tildes (`claves_categoria`, con `normal` de clientes_vip_eventos: la misma que usa Clientes VIP para comparar
categorías). Queda listo para que la etapa 2 cruce cada evento con las categorías de Clientes VIP; el cruce no es de
esta etapa. De dónde sale cada una (`categorias_por`): los productos de la campaña, el texto, Valentina, el nombre de la
acción (las palabras claras de secciones_ti.secciones_del_texto) o el catálogo de Tienda (el SKU de cada producto de
una lista relacionada).

Permisos: cada fuente va solo si la persona la puede ver (FUENTES_Y_PERMISOS: el Calendario además con su alcance y el
mundo de Tienda Inglesa); lo de Clientes VIP, que es confidencial, solo con clientes_vip.view. Sin ninguna, la ruta da
403. Lo que no ve no viaja: ni sus eventos ni su nombre en `fuentes`.

Velocidad: lo de la base son tres consultas (los precios del mes de la lista relacionada grande, ~0,35 s medidos en
producción con diciembre de 2026); las campañas se leen del Storage en un hilo aparte (cuatro días a la vez, y de cada
día solo lo que se usa, así nunca hay un mes entero en memoria) mientras corren las consultas, y quedan guardadas un
rato (CACHE_*): diez minutos el mes en curso, seis horas uno que ya terminó.

Lo que NO entra, y por qué:
- Los precios de los lunes (precios_semana): la corrida guarda la foto de la semana (los Excel por cadena, millones de
  filas) y un resumen con cuántos productos bajó de cada cadena, no los cambios. Compararlos semana contra semana es
  leer esos Excel enteros: no entra en la memoria para la que se diseña. Los cambios salen del chequeo diario de las
  listas, que es la fuente «precios» (la relacionada grande sigue unos 39.000 productos de 22 cadenas).
- Las campañas de Medios (campaign_metrics): en producción son datos de ejemplo y terminan en julio de 2026.
- El Calendario de Redexpres: es otro negocio, y Clientes VIP es de Tienda Inglesa.
"""
from __future__ import annotations

import asyncio
import heapq
import json
import logging
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time as hora, timedelta

from sqlalchemy import Date, Float, cast, exists, func, literal_column, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import alcance
from app.core.externos import es_externo, puede_alguno
from app.core.mundos import puede_abrir
from app.models.calendario import CalendarioBarra, CalendarioPieza
from app.models.clientes_vip import VipAccion, VipAccionResultado
from app.models.relacion import Relacion
from app.models.watchlist import Watchlist
from app.models.watchlist_item import WatchlistItem
from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
from app.models.watchlist_share import WatchlistShare
from app.services import campanas_competencia as cc
from app.services import historia_lectores
from app.services import mi_competencia as mc
from app.services import productos_ti
from app.services import secciones_ti as st
from app.services import sin_accion
from app.services.clientes_vip_eventos import descuento_del_nombre, normal

logger = logging.getLogger(__name__)

# En el orden de la pantalla (el de los carriles de la línea de tiempo y los colores, que siguen a la fuente).
FUENTES = ("calendario", "competencia", "precios", "vip")
FUENTES_Y_PERMISOS: dict[str, tuple[str, ...]] = {
    "calendario": ("calendario.view",),
    # Los comerciales (Mi competencia) y Valentina (la que baja las campañas).
    "competencia": ("mi_competencia.view", "campanas_competencia.leer"),
    "precios": ("precios.listas",),
    "vip": ("clientes_vip.view",),
}
# Alcanza con uno para entrar a la ruta (cada fuente se mira después con lo suyo).
PERMISOS = tuple(dict.fromkeys(p for ps in FUENTES_Y_PERMISOS.values() for p in ps))

# El calendario de Tienda Inglesa (como clientes_vip_eventos): Clientes VIP es de Tienda Inglesa.
MUNDO = "tienda_inglesa"
ZONA = "America/Montevideo"

# Los canales, con una clave fija (la pantalla los nombra en su idioma: clientesVip.elMes.canal.<clave>).
CANALES_DE_PIEZA = ("web-home", "web-landing", "fisico", "email", "whatsapp", "push")
CANALES_DE_ENVIO = ("email", "whatsapp", "push")
CANALES_VIP = ("mail", "sms", "llamada", "cupon", "otro")

# Lo que dice que una acción es más amplia que una sección aunque nombre una (como _AMPLIA de clientes_vip_eventos):
# el rompe precios del fin de semana, un mailing de varias páginas, un catálogo.
_AMPLIA = re.compile(r"\bRPFDS\b|\bPAG(?:S|INAS?)?\b|\bMAILING\b|\bCATALOGO\b")
# «FyV 30%», «F y V», «F&V»: frutas y verduras (secciones_ti no lo lee).
_FYV = re.compile(r"\bF\s*(?:Y|&)\s*V\b", re.IGNORECASE)
_TODA_LA_TIENDA = re.compile(r"\bTODA LA TIENDA\b|\bTODO EL SURTIDO\b|\bTODAS TUS COMPRAS\b")

# Las campañas: cuántos productos de muestra, el largo del texto y cuántos días se leen a la vez del Storage.
MUESTRA_PRODUCTOS = 3
LARGO_PROMO = 240
HILOS_DEL_STORAGE = 4
# Los precios: cuántos productos de muestra por día, cuántas cadenas y cuánto tiene que pesar una sección en los
# cambios del día para nombrarla (las demás quedan en `por_seccion`, con su número).
MAYORES_CAMBIOS = 5
CADENAS_DEL_DIA = 8
PESO_PARA_NOMBRAR = 0.10
SECCIONES_POR_DIA = 4
# Cuánto se espera el catálogo de Tienda si no estaba en memoria (sigue cargándose en segundo plano).
ESPERA_CATALOGO_S = 6.0
# Cuánto vale lo guardado: el mes en curso cambia (las campañas de hoy, los precios de hoy); uno que terminó, no.
CACHE_MES_EN_CURSO_S = 10 * 60
CACHE_MES_CERRADO_S = 6 * 3600
CACHE_MAXIMO = 8

REGLA_CATEGORIAS = (
    "Las categorías son las secciones de Tienda (las del e-commerce, las mismas de «Mi competencia»), con la "
    "subsección cuando se sabe. En una campaña de la competencia, la de sus productos (o la que corrigió Valentina); "
    "en una acción del Calendario o de Clientes VIP, la que nombra con palabras claras (una o dos; si dice algo más "
    "amplio, como un mailing o un catálogo, ninguna); en los cambios de precio, la del producto de Tienda de cada "
    "par, con las que juntan al menos el 10 % de los cambios del día."
)


class MesInvalido(ValueError):
    pass


# ---------------------------------------------------------------------------
# Quién ve qué
# ---------------------------------------------------------------------------

def fuentes_que_ve(usuario) -> list[str]:
    """Las fuentes que la persona puede ver, en el orden de FUENTES. El Calendario, además, con su alcance (quien «no
    lo ve» no lo ve acá tampoco) y el mundo de Tienda Inglesa. Una cuenta externa, ninguna (además no llega a la ruta).
    Pura."""
    if es_externo(usuario):
        return []
    ve = []
    for f in FUENTES:
        if not puede_alguno(usuario, FUENTES_Y_PERMISOS[f]):
            continue
        if f == "calendario" and not (alcance.ve_el_calendario(usuario) and puede_abrir(usuario, MUNDO)):
            continue
        ve.append(f)
    return ve


# ---------------------------------------------------------------------------
# Las fechas
# ---------------------------------------------------------------------------

def leer_mes(texto: str | None) -> date:
    """«2026-11» → el 1/11/2026. MesInvalido si no es un mes de verdad. Pura."""
    m = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])", (texto or "").strip())
    if not m:
        raise MesInvalido("El mes va como AAAA-MM (por ejemplo, 2026-11).")
    mes = date(int(m.group(1)), int(m.group(2)), 1)
    if not 2020 <= mes.year <= 2100:
        raise MesInvalido("Ese mes no parece real: revisá el año.")
    return mes


def recorte(desde: date, hasta: date, mes: date) -> tuple[date, date] | None:
    """La parte de [desde, hasta] (los dos días incluidos) que cae en el mes, o None si no se tocan. Una con las fechas
    al revés se toma como de un solo día. Pura."""
    if hasta < desde:
        hasta = desde
    a, b = max(desde, mes), min(hasta, alcance.fin_de_mes(mes))
    return (a, b) if a <= b else None


def _fecha(texto) -> date | None:
    try:
        return date.fromisoformat(str(texto)[:10]) if texto else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Las categorías
# ---------------------------------------------------------------------------

def categorias_de(secciones, subsecciones=()) -> tuple[list[str], list[str]]:
    """(las categorías como se leen, sus claves para cruzar): primero las secciones y después las subsecciones
    («Almacén > Galletas»), sin repetir; cada subsección suma también la clave de su sección. Pura."""
    legibles = [s for s in dict.fromkeys([*(secciones or []), *(subsecciones or [])]) if s and str(s).strip()]
    claves: list[str] = []
    for s in legibles:
        claves.append(normal(s))
        if " > " in s:
            claves.append(normal(st.seccion_de(s)))
    return legibles, list(dict.fromkeys(c for c in claves if c))


def secciones_del_nombre(texto: str | None) -> tuple[list[str], str | None]:
    """Las secciones de Tienda que nombra el nombre de una acción con palabras claras (secciones_ti.secciones_del_texto,
    más «FyV»), solo si son una o dos; «toda la tienda» es General; si es algo más amplio (un mailing, un catálogo, el
    rompe precios del fin de semana), ninguna. Devuelve (secciones, de dónde salió). Pura."""
    t = normal(texto)
    if not t:
        return [], None
    if _TODA_LA_TIENDA.search(t):
        return [st.GENERAL], "toda la tienda"
    if _AMPLIA.search(t):
        return [], None
    dice = st.secciones_del_texto(_FYV.sub(" frutas verduras ", texto or ""))
    return (dice, "el nombre") if 0 < len(dice) <= 2 else ([], None)


# ---------------------------------------------------------------------------
# El evento
# ---------------------------------------------------------------------------

def evento(*, fuente: str, id_: str, mes: date, desde: date, hasta: date, titulo: str, tipo: str,
           canales=(), quien: str | None = None, detalle: str | None = None, productos=(), productos_total: int = 0,
           secciones=(), subsecciones=(), categorias_por: str | None = None, descuento: str | None = None,
           numeros: dict | None = None, link: str | None = None) -> dict | None:
    """Un evento con la forma de todos (None si no toca el mes). Pura."""
    r = recorte(desde, hasta, mes)
    if r is None:
        return None
    legibles, claves = categorias_de(secciones, subsecciones)
    return {
        "id": f"{fuente}:{id_}", "fuente": fuente,
        "desde": r[0].isoformat(), "hasta": r[1].isoformat(),
        "empieza_antes": desde < mes, "sigue_despues": max(desde, hasta) > alcance.fin_de_mes(mes),
        "inicio": desde.isoformat(), "fin": max(desde, hasta).isoformat(),
        "titulo": " ".join(str(titulo or "").split()) or "Sin nombre", "tipo": tipo,
        "canales": list(dict.fromkeys(canales)), "quien": quien, "detalle": detalle or None,
        "productos": list(productos), "productos_total": int(productos_total or 0),
        "categorias": legibles, "claves_categoria": claves, "categorias_por": categorias_por if legibles else None,
        "descuento": descuento, "numeros": numeros or {}, "link": link,
    }


def _orden(e: dict) -> tuple:
    return (e["desde"], FUENTES.index(e["fuente"]), e["hasta"], e["titulo"].lower(), e["id"])


# ---------------------------------------------------------------------------
# El Calendario
# ---------------------------------------------------------------------------

def evento_del_calendario(b: dict, areas, mes: date) -> dict | None:
    """Una acción del Calendario (`b`: id, seccion, banda, nombre, desde, hasta, formato, hora) con las áreas de sus
    piezas. Las comerciales llevan el canal de sus piezas (sin piezas, ninguno: no se inventa); Retail Media, los
    headers y los envíos sueltos, el suyo. El descuento y la sección salen del nombre. Pura."""
    seccion, banda, nombre = b["seccion"], (b.get("banda") or "").strip(), b.get("nombre") or ""
    if seccion == "retail":
        tipo, canales = (f"Retail Media · {banda}" if banda else "Retail Media"), ["retail-media"]
    elif seccion == "header":
        tipo, canales = "Header de la home", ["web-home"]
    elif seccion == "envio":
        tipo = "Envío suelto" + (f" · {b['formato']}" if b.get("formato") else "")
        canales = [banda if banda in CANALES_DE_ENVIO else "otro"]
    else:
        tipo = banda or "Sin tipo"
        canales = [a for a in CANALES_DE_PIEZA if a in set(areas or ())]
    secciones, por = secciones_del_nombre(nombre)
    return evento(
        fuente="calendario", id_=b["id"], mes=mes, desde=b["desde"], hasta=b["hasta"], titulo=nombre, tipo=tipo,
        canales=canales, detalle=(f"Sale a las {b['hora']}" if seccion == "envio" and b.get("hora") else None),
        secciones=secciones, categorias_por=por, descuento=descuento_del_nombre(nombre),
        numeros={"seccion": seccion, "piezas": len(areas or ())},
    )


async def eventos_del_calendario(db: AsyncSession, usuario, mes: date) -> tuple[list[dict], dict]:
    """Las acciones de Tienda Inglesa que tocan el mes y caen en lo que la persona ve del Calendario (su alcance)."""
    fin = alcance.fin_de_mes(mes)
    barras = (await db.execute(
        select(CalendarioBarra.id, CalendarioBarra.seccion, CalendarioBarra.banda, CalendarioBarra.nombre,
               CalendarioBarra.desde, CalendarioBarra.hasta, CalendarioBarra.formato, CalendarioBarra.hora)
        .where(CalendarioBarra.mundo == MUNDO, CalendarioBarra.desde <= fin, CalendarioBarra.hasta >= mes,
               CalendarioBarra.id.notin_(sin_accion.IDS),
               alcance.condicion(CalendarioBarra, alcance.ventana_de(usuario)))
        .order_by(CalendarioBarra.desde, CalendarioBarra.id)
    )).mappings().all()
    areas: dict[str, list[str]] = defaultdict(list)
    if barras:
        for barra_id, area in (await db.execute(
            select(CalendarioPieza.barra_id, CalendarioPieza.area)
            .where(CalendarioPieza.barra_id.in_([b["id"] for b in barras]))
        )).all():
            areas[barra_id].append(area)
    eventos = [e for b in barras if (e := evento_del_calendario(dict(b), areas.get(b["id"], []), mes))]
    return eventos, {"limitado": alcance.es_limitado(usuario)}


# ---------------------------------------------------------------------------
# Las campañas de la competencia
# ---------------------------------------------------------------------------

def _plata(moneda, valor) -> str | None:
    """«$ 1.234» o «U$S 12,50», como se escribe en Uruguay. Pura."""
    if not isinstance(valor, (int, float)) or valor <= 0:
        return None
    entero = float(valor).is_integer()
    texto = f"{valor:,.0f}" if entero else f"{valor:,.2f}"
    texto = texto.replace(",", "\0").replace(".", ",").replace("\0", ".")
    return f"{(moneda or '$').strip() or '$'} {texto}"


def producto_de_campana(p: dict) -> dict:
    """Un producto de muestra de una campaña: su nombre y, si se sabe, de cuánto a cuánto. Pura."""
    precio, antes = _plata(p.get("moneda"), p.get("precio")), _plata(p.get("moneda"), p.get("precio_antes"))
    nota = f"{antes} → {precio}" if antes and precio and antes != precio else precio
    return {"nombre": " ".join(str(p.get("nombre") or "").split())[:160], "nota": nota}


def fila_compacta(f: dict, secciones: dict, lecturas: dict, fuerza=None) -> dict | None:
    """De una campaña del JSON del día, solo lo que usa «El mes» (así no queda el día entero en memoria). Su sección
    es la de «Mi competencia»: la que corrigió Valentina en el banner o la guardada del día. Pura."""
    clave = str(f.get("clave") or "")
    if not clave:
        return None
    # La misma regla de «Mi competencia» (la corrección de Valentina manda sobre la guardada).
    sec = mc._seccion_de_la_fila(f, secciones or {}, lecturas or {})
    productos = [p for p in f.get("productos") or [] if isinstance(p, dict) and p.get("nombre")]
    puntos, por_que = 0, []
    if fuerza is not None:
        try:
            puntos, por_que = fuerza(f)
        except Exception:  # noqa: BLE001  (una fila rara no tira el mes)
            puntos, por_que = 0, []
    promo = re.sub(r"^\[Banner\]\s*", "", " ".join(str(f.get("promo") or "").split()))
    return {
        "clave": clave, "cadena": str(f.get("cadena") or "").strip(), "promo": promo[:LARGO_PROMO],
        "origen": str(f.get("origen") or "").strip(), "tipo": str(f.get("tipo") or "").strip(),
        "desde": f.get("desde") or None, "hasta": f.get("hasta") or None, "link": mc.a_donde_lleva(f) or None,
        "productos": [producto_de_campana(p) for p in productos[:MUESTRA_PRODUCTOS]],
        "productos_total": int(f.get("productos_total") or len(productos) or 0),
        "secciones": list(sec.get("secciones") or []), "subsecciones": list(sec.get("subsecciones") or []),
        "seccion_por": sec.get("fuente") if sec.get("fuente") != "sin datos" else None,
        "fuerza": {"nivel": mc.nivel(puntos), "puntos": puntos, "por_que": ", ".join(por_que)},
        "medio": str(f.get("medio_condicion") or "").strip(), "dias": str(f.get("dias") or "").strip(),
    }


def rango_de_campana(declarado: tuple[date | None, date | None], visto: tuple[date, date], mes: date) -> tuple[date, date]:
    """Las fechas de una campaña: las que declara (las bases, la imagen) si tocan el mes; si declara solo una punta,
    la otra es el día que se vio por primera o última vez; si no declara o lo declarado no toca el mes, del primer al
    último día en que se vio. Pura."""
    d, h = declarado
    if d or h:
        desde, hasta = d or visto[0], h or visto[1]
        if hasta >= desde and recorte(desde, hasta, mes):
            return desde, hasta
    return visto


def campanas_del_mes(dias, mes: date) -> list[dict]:
    """Las campañas de los días del mes (`dias`: (AAAA-MM-DD, filas compactas)), una por campaña (su clave) aunque se
    haya visto muchos días: con lo último que se leyó de ella y del primer al último día en que se vio. Pura."""
    por_clave: dict[str, dict] = {}
    for fecha, filas in sorted(dias, key=lambda x: x[0]):
        dia = _fecha(fecha)
        if dia is None:
            continue
        for f in filas:
            x = por_clave.get(f["clave"])
            if x is None:
                por_clave[f["clave"]] = {**f, "_visto": [dia, dia], "_dias": 1}
                continue
            # Lo último que se leyó, menos lo vacío (un día sin productos o sin sección no borra lo de antes).
            x.update({k: v for k, v in f.items() if v})
            x["_visto"][1] = max(x["_visto"][1], dia)
            x["_dias"] += 1
    eventos = []
    for clave, x in por_clave.items():
        visto = (x["_visto"][0], x["_visto"][1])
        desde, hasta = rango_de_campana((_fecha(x.get("desde")), _fecha(x.get("hasta"))), visto, mes)
        e = evento(
            fuente="competencia", id_=clave, mes=mes, desde=desde, hasta=hasta, titulo=x["promo"] or x["origen"],
            tipo=x["origen"] or x["tipo"] or "Campaña", canales=["web-cadena"], quien=x["cadena"] or None,
            detalle=" · ".join(p for p in (x["medio"], x["dias"]) if p) or None,
            productos=x["productos"], productos_total=x["productos_total"],
            secciones=x["secciones"], subsecciones=x["subsecciones"], categorias_por=x["seccion_por"],
            numeros={"fuerza": x["fuerza"], "visto": [visto[0].isoformat(), visto[1].isoformat()],
                     "dias_visto": x["_dias"], "de_quien": x["tipo"] or None},
            link=x["link"],
        )
        if e:
            eventos.append(e)
    return eventos


def _json(almacen, clave: str, defecto=None):
    datos = almacen.leer(clave)
    if datos is None:
        return defecto
    try:
        return json.loads(datos.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return defecto


def leer_campanas_del_mes(mes: date, fuerza=None) -> tuple[list[tuple[str, list[dict]]], dict]:
    """Los días guardados del mes, cada uno ya compacto (fila_compacta), de a HILOS_DEL_STORAGE a la vez: nunca hay
    más que unos pocos días enteros en memoria. Bloqueante (va en un hilo)."""
    alm, _, _ = cc.modulos()
    almacen = cc.almacen()
    prefijo = mes.strftime("%Y-%m-")
    fechas = [d for d in alm.dias_guardados(almacen) if d.startswith(prefijo)]
    lecturas = _json(almacen, alm.LECTURAS, {}) if fechas else {}
    lecturas = lecturas if isinstance(lecturas, dict) else {}

    def un_dia(fecha: str) -> tuple[str, list[dict]]:
        dia = _json(almacen, alm.clave_dia(fecha))
        if not isinstance(dia, dict):
            return fecha, []
        secciones = _json(almacen, alm.clave_dia(fecha, "secciones"), {})
        secciones = secciones if isinstance(secciones, dict) else {}
        filas, vistas = [], set()
        for f in dia.get("promos") or []:
            if isinstance(f, dict) and f.get("clave") and f["clave"] not in vistas:
                vistas.add(f["clave"])
                if (c := fila_compacta(f, secciones, lecturas, fuerza)):
                    filas.append(c)
        return fecha, filas

    if not fechas:
        return [], {"dias_leidos": 0, "historial": bool(almacen.hay_historial)}
    with ThreadPoolExecutor(max_workers=HILOS_DEL_STORAGE) as hilos:
        leidos = list(hilos.map(un_dia, fechas))
    return leidos, {"dias_leidos": len(leidos), "historial": bool(almacen.hay_historial)}


def _fuerza():
    try:
        return mc.fuerza_de_valentina()
    except Exception as exc:  # noqa: BLE001  (sin la cuenta del mail, las campañas van igual, sin fuerza)
        logger.info("ecosistema: sin la fuerza de las campañas (%s)", type(exc).__name__)
        return None


async def eventos_de_la_competencia(mes: date) -> tuple[list[dict], dict]:
    """Las campañas de la competencia del mes, guardadas un rato (son las mismas para todos)."""
    clave = ("competencia", mes.isoformat())
    if (guardado := _de_cache(clave)) is not None:
        return guardado
    dias, info = await asyncio.to_thread(leer_campanas_del_mes, mes, _fuerza())
    valor = (campanas_del_mes(dias, mes), info)
    _a_cache(clave, valor, mes)
    return valor


# ---------------------------------------------------------------------------
# Los cambios de precio
# ---------------------------------------------------------------------------

def _inicio_del_dia(d: date) -> datetime:
    return datetime.combine(d, hora(), tzinfo=alcance.URUGUAY)


def consulta_de_cambios(listas: list[int], mes: date):
    """Los cambios de precio del mes en esas listas, sumados por día (de Montevideo), lista, cadena y producto de
    Tienda: cuántos suben, cuántos bajan y la variación más grande de cada lado. El precio de antes es el anterior del
    mismo producto y sucursal (aunque sea de otro mes); los dos en la misma moneda."""
    H = WatchlistPrecioHistorial
    inicio, fin = _inicio_del_dia(mes), _inicio_del_dia(alcance.fin_de_mes(mes) + timedelta(days=1))
    # Las listas se filtran al final (en el JOIN con los productos): con el filtro adentro, Postgres armaba un bucle por
    # cada precio del mes y tardaba el doble (0,76 s contra 0,34 s, medido en producción con diciembre de 2026).
    del_mes = select(H.watchlist_item_id).where(H.checked_at >= inicio, H.checked_at < fin)
    ventana = {"partition_by": (H.watchlist_item_id, H.sucursal_id), "order_by": (H.checked_at, H.id)}
    c = (
        select(H.watchlist_item_id.label("item"), H.precio.label("precio"), H.moneda.label("moneda"),
               H.checked_at.label("cuando"), func.lag(H.precio).over(**ventana).label("antes"),
               func.lag(H.moneda).over(**ventana).label("moneda_antes"))
        .where(H.watchlist_item_id.in_(del_mes), H.checked_at < fin)
    ).subquery()
    # Sin labels en el GROUP BY: «nombre» es también una columna de watchlist_items, y ahí Postgres agrupa por la
    # columna y no por la expresión.
    # La zona va escrita (no como parámetro): así el GROUP BY es la misma expresión que el SELECT.
    dia = cast(func.timezone(literal_column(f"'{ZONA}'"), c.c.cuando), Date)
    nombre = func.coalesce(Relacion.ti_nombre, WatchlistItem.nombre)
    variacion = c.c.precio / func.nullif(c.c.antes, 0, type_=Float) - 1
    return (
        select(dia.label("dia_uy"), WatchlistItem.watchlist_id, WatchlistItem.tienda, Relacion.ti_sku,
               nombre.label("nombre_del_producto"),
               func.count().filter(c.c.precio > c.c.antes).label("suben"),
               func.count().filter(c.c.precio < c.c.antes).label("bajan"),
               func.max(variacion).label("mas_sube"), func.min(variacion).label("mas_baja"))
        .select_from(c)
        .join(WatchlistItem, WatchlistItem.id == c.c.item)
        .outerjoin(Relacion, Relacion.id == WatchlistItem.relacion_id)
        .where(WatchlistItem.watchlist_id.in_(listas), c.c.cuando >= inicio, c.c.antes.is_not(None),
               c.c.moneda == c.c.moneda_antes, c.c.precio != c.c.antes)
        .group_by(dia, WatchlistItem.watchlist_id, WatchlistItem.tienda, Relacion.ti_sku, nombre)
    )


def _pct(v: float) -> str:
    texto = f"{abs(v) * 100:.0f}" if abs(v) >= 0.095 else f"{abs(v) * 100:.1f}".replace(".", ",")
    return f"{'+' if v > 0 else '−'}{texto} %"


def _miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def cambios_por_dia(filas, mes: date, nombres_de_listas: dict[int, str], seccion_de_sku=None) -> list[dict]:
    """Un evento por día con cambios: cuántos suben y bajan, en qué cadenas y listas, los productos que más cambiaron
    y en qué secciones de Tienda (con el catálogo: la subsección del producto de Tienda de cada par). `filas`: las de
    consulta_de_cambios. Sin catálogo, sin secciones (no se inventan). Pura."""
    dias: dict[date, dict] = {}
    for dia, lista, tienda, sku, nombre, suben, bajan, mas_sube, mas_baja in filas:
        suben, bajan = int(suben or 0), int(bajan or 0)
        if not suben and not bajan:
            continue
        d = dias.setdefault(dia, {"suben": 0, "bajan": 0, "productos": 0, "cadenas": defaultdict(lambda: [0, 0]),
                                  "listas": Counter(), "secciones": defaultdict(lambda: [0, 0]), "sin_seccion": 0,
                                  "mayores": []})
        d["suben"] += suben
        d["bajan"] += bajan
        d["productos"] += 1
        d["cadenas"][tienda or "Sin cadena"][0] += suben
        d["cadenas"][tienda or "Sin cadena"][1] += bajan
        d["listas"][lista] += suben + bajan
        sub = seccion_de_sku(sku) if (seccion_de_sku and sku) else None
        if sub and st.seccion_de(sub) in st.SECCIONES:
            d["secciones"][st.seccion_de(sub)][0] += suben
            d["secciones"][st.seccion_de(sub)][1] += bajan
        else:
            d["sin_seccion"] += suben + bajan
        candidatos = [v for v in (mas_sube, mas_baja) if v is not None]
        if candidatos:
            v = max(candidatos, key=abs)
            item = (abs(v), str(nombre or ""), str(tienda or ""), v)
            if len(d["mayores"]) < MAYORES_CAMBIOS:
                heapq.heappush(d["mayores"], item)
            else:
                heapq.heappushpop(d["mayores"], item)
    eventos = []
    for dia, d in sorted(dias.items()):
        cambios = d["suben"] + d["bajan"]
        por_seccion = sorted(
            ({"seccion": s, "clave": normal(s), "suben": sb, "bajan": bj} for s, (sb, bj) in d["secciones"].items()),
            key=lambda x: (-(x["suben"] + x["bajan"]), st.SECCIONES.index(x["seccion"])),
        )
        con_seccion = sum(x["suben"] + x["bajan"] for x in por_seccion)
        nombradas = [x["seccion"] for x in por_seccion
                     if con_seccion and (x["suben"] + x["bajan"]) / con_seccion >= PESO_PARA_NOMBRAR][:SECCIONES_POR_DIA]
        cadenas = sorted(d["cadenas"].items(), key=lambda kv: (-(kv[1][0] + kv[1][1]), kv[0]))
        mayores = sorted(d["mayores"], reverse=True)
        e = evento(
            fuente="precios", id_=dia.isoformat(), mes=mes, desde=dia, hasta=dia,
            titulo=f"{_miles(cambios)} cambios de precio: {_miles(d['suben'])} suben y {_miles(d['bajan'])} bajan",
            tipo="Cambios de precio", canales=["web-cadena"],
            detalle="Más cambios en " + ", ".join(f"{c} ({_miles(a + b)})" for c, (a, b) in cadenas[:3]),
            productos=[{"nombre": n, "nota": f"{t}: {_pct(v)}"} for _a, n, t, v in mayores],
            productos_total=d["productos"], secciones=nombradas,
            categorias_por="el catálogo de Tienda" if nombradas else None,
            numeros={
                "cambios": cambios, "suben": d["suben"], "bajan": d["bajan"], "productos": d["productos"],
                "por_cadena": [{"cadena": c, "suben": a, "bajan": b} for c, (a, b) in cadenas[:CADENAS_DEL_DIA]],
                "cadenas": len(cadenas),
                "por_lista": [{"lista": nombres_de_listas.get(i, f"Lista {i}"), "cambios": n}
                              for i, n in d["listas"].most_common()],
                "por_seccion": por_seccion, "sin_seccion": d["sin_seccion"],
                "con_catalogo": seccion_de_sku is not None,
            },
        )
        if e:
            eventos.append(e)
    return eventos


async def _listas_que_ve(db: AsyncSession, usuario) -> dict[int, str]:
    """Las listas de la persona y las compartidas con ella (las mismas de «Listas de monitoreo»)."""
    compartida = exists().where(WatchlistShare.watchlist_id == Watchlist.id, WatchlistShare.user_id == usuario.id)
    filas = await db.execute(
        select(Watchlist.id, Watchlist.nombre).where(or_(Watchlist.user_id == usuario.id, compartida))
        .order_by(Watchlist.id)
    )
    return {i: n for i, n in filas.all()}


async def _seccion_de_sku():
    """La subsección de Tienda de un SKU, con el catálogo del e-commerce (el que usa «Mi competencia»). Si no estaba en
    memoria se pide y se espera un poco (ESPERA_CATALOGO_S); si tarda más, sigue cargándose en segundo plano y esta
    vez va sin secciones. None si no hay catálogo."""
    cat = productos_ti.catalogo_si_esta()
    if cat is None:
        tarea = asyncio.ensure_future(productos_ti.catalogo())
        tarea.add_done_callback(lambda t: t.cancelled() or t.exception())
        try:
            cat = await asyncio.wait_for(asyncio.shield(tarea), timeout=ESPERA_CATALOGO_S)
        except Exception as exc:  # noqa: BLE001
            logger.info("ecosistema: los precios van sin secciones (catálogo: %s)", type(exc).__name__)
            return None
    por_sku = cat.por_sku

    def seccion(sku: str) -> str | None:
        p = por_sku.get(productos_ti.normalizar_sku(str(sku)))
        return getattr(p, "seccion", None)
    return seccion


async def eventos_de_precios(db: AsyncSession, usuario, mes: date) -> tuple[list[dict], dict]:
    """Los cambios de precio del mes en las listas que ve la persona, un evento por día."""
    listas = await _listas_que_ve(db, usuario)
    if not listas:
        return [], {"listas": 0, "con_catalogo": False}
    clave = ("precios", mes.isoformat(), tuple(listas))
    if (guardado := _de_cache(clave)) is not None:
        return guardado
    # Un mes de antes de las 12 semanas: con lo que se fue al Drive (historia.py, 31/12/2026).
    filas, aviso = await historia_lectores.cambios_de_precio(db, list(listas), mes, "dia")
    if filas is None:
        filas = (await db.execute(consulta_de_cambios(list(listas), mes))).all()
    seccion = await _seccion_de_sku() if filas else None
    info = {"listas": len(listas), "con_catalogo": seccion is not None}
    if aviso:
        info["aviso"] = aviso
    valor = (cambios_por_dia(filas, mes, listas, seccion), info)
    # Sin catálogo no se guarda: la próxima vez puede estar y traer las secciones. Sin el Drive, tampoco.
    if (seccion is not None or not filas) and not aviso:
        _a_cache(clave, valor, mes)
    return valor


# ---------------------------------------------------------------------------
# Las acciones de Clientes VIP
# ---------------------------------------------------------------------------

def evento_vip(a: dict, mes: date) -> dict | None:
    """Una acción registrada en Clientes VIP: qué se hizo, a qué grupo, por qué canal y cuántos la recibieron (solo
    totales: nunca un id). La sección, si el nombre o lo que se hizo la nombra. Pura."""
    texto = f"{a.get('nombre') or ''} {a.get('que') or ''}"
    secciones, por = secciones_del_nombre(texto)
    canal = a.get("canal") if a.get("canal") in CANALES_VIP else "otro"
    return evento(
        fuente="vip", id_=str(a["id"]), mes=mes, desde=a["desde"], hasta=a["hasta"], titulo=a.get("nombre") or "",
        tipo="Acción de Fidelidad", canales=[canal], quien=a.get("grupo_nombre") or None,
        detalle=" ".join(str(a.get("que") or "").split())[:300] or None, secciones=secciones, categorias_por=por,
        descuento=descuento_del_nombre(texto),
        numeros={"recibieron": int(a.get("recibieron") or 0), "control": int(a.get("control") or 0),
                 "estado": "medida" if a.get("medida") else "esperando"},
    )


async def eventos_vip(db: AsyncSession, _usuario, mes: date) -> tuple[list[dict], dict]:
    """Las acciones de Clientes VIP que tocan el mes, sin las anuladas (no se hicieron)."""
    fin = alcance.fin_de_mes(mes)
    medida = exists().where(VipAccionResultado.accion_id == VipAccion.id)
    filas = (await db.execute(
        select(VipAccion.id, VipAccion.nombre, VipAccion.que, VipAccion.canal, VipAccion.desde, VipAccion.hasta,
               VipAccion.grupo_nombre, VipAccion.recibieron, VipAccion.control, medida.label("medida"))
        .where(VipAccion.desde <= fin, VipAccion.hasta >= mes, VipAccion.anulada_at.is_(None))
        .order_by(VipAccion.desde, VipAccion.id)
    )).mappings().all()
    return [e for a in filas if (e := evento_vip(dict(a), mes))], {}


# ---------------------------------------------------------------------------
# Lo guardado un rato
# ---------------------------------------------------------------------------

_cache: dict[tuple, tuple[float, float, object]] = {}


def _vigencia(mes: date, hoy: date | None = None) -> float:
    hoy = hoy or alcance.hoy_en_uruguay()
    return CACHE_MES_EN_CURSO_S if alcance.fin_de_mes(mes) >= hoy - timedelta(days=1) else CACHE_MES_CERRADO_S


def _de_cache(clave: tuple):
    x = _cache.get(clave)
    if x and time.monotonic() - x[0] < x[1]:
        return x[2]
    return None


def _a_cache(clave: tuple, valor, mes: date) -> None:
    _cache[clave] = (time.monotonic(), _vigencia(mes), valor)
    while len(_cache) > CACHE_MAXIMO:
        _cache.pop(min(_cache, key=lambda k: _cache[k][0]))


def olvidar() -> None:
    """Para las pruebas (y si hiciera falta): se olvida lo guardado."""
    _cache.clear()


# ---------------------------------------------------------------------------
# El mes entero
# ---------------------------------------------------------------------------

async def _de_la_base(db: AsyncSession, fuente: str, fn, usuario, mes: date) -> tuple[list[dict], dict]:
    """Una fuente de la base en su propio punto de guardado: si falla, falla sola (las demás llegan igual)."""
    try:
        async with db.begin_nested():
            return await fn(db, usuario, mes)
    except Exception as exc:  # noqa: BLE001
        logger.error("ecosistema: no se pudo leer %s del %s: %s", fuente, mes.isoformat(), type(exc).__name__)
        return [], {"error": f"No se pudo leer ({type(exc).__name__}). Probá de nuevo en un rato."}


async def el_mes(db: AsyncSession, usuario, mes: date) -> dict:
    """Lo que pasó en el mes, de las fuentes que la persona ve: los eventos ordenados por fecha y, de cada fuente,
    cuántos y lo que hay que saber (si falló, si ve una parte). Las campañas se leen del Storage en un hilo mientras
    corren las consultas de la base."""
    empezo = time.perf_counter()
    fuentes = fuentes_que_ve(usuario)
    competencia = asyncio.ensure_future(eventos_de_la_competencia(mes)) if "competencia" in fuentes else None
    resultados: dict[str, tuple[list[dict], dict]] = {}
    for fuente, fn in (("calendario", eventos_del_calendario), ("precios", eventos_de_precios), ("vip", eventos_vip)):
        if fuente in fuentes:
            resultados[fuente] = await _de_la_base(db, fuente, fn, usuario, mes)
    if competencia is not None:
        try:
            resultados["competencia"] = await competencia
        except Exception as exc:  # noqa: BLE001
            logger.error("ecosistema: no se pudieron leer las campañas del %s: %s", mes.isoformat(), type(exc).__name__)
            resultados["competencia"] = ([], {"error": "No se pudieron leer las campañas guardadas. Probá de nuevo en un rato."})
    eventos = sorted((e for f in fuentes for e in resultados[f][0]), key=_orden)
    info = {f: {"eventos": len(resultados[f][0]), "estado": "error" if resultados[f][1].get("error") else "ok",
                **resultados[f][1]} for f in fuentes}
    logger.info("ecosistema: el mes %s con %d eventos en %.2f s", mes.strftime("%Y-%m"), len(eventos),
                time.perf_counter() - empezo)
    return {
        "mes": mes.strftime("%Y-%m"), "desde": mes.isoformat(), "hasta": alcance.fin_de_mes(mes).isoformat(),
        "dias": alcance.fin_de_mes(mes).day, "hoy": alcance.hoy_en_uruguay().isoformat(),
        "fuentes": info, "eventos": eventos,
        "categorias": {"secciones": [*st.SECCIONES, st.GENERAL], "regla": REGLA_CATEGORIAS},
    }
