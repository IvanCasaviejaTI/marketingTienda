"""Ecosistema conectado, etapa 2: qué acciones movieron la compra de los VIP y cuáles no (30/12/2026).

Ivan (28/12/2026, pizarra #56; esta etapa es la #58): «que sepa que este mes hubo X acciones de X cosas y que, al
analizar Clientes VIP, nos dé la respuesta: acá a los VIP les sirvió esa promo porque tenía descuento en productos que
compran normalmente, o acá estuvo flojo contra el período anterior porque hubo tal acción». La etapa 1
(ecosistema_mes.py) junta lo que pasó en el mes; acá se cruza con lo que compraron los VIP. La etapa 3 (#59) usa este
cruce para escribir las frases de «¿Qué lo explica?» y de Valentina: por eso todo el cálculo está acá, puro y probado
(`cruzar`, `cruzar_productos`), y `cruce_del_mes` solo junta los datos de la base.

Con qué datos (los que hay de verdad: mirado en producción el 30/12/2026):
- La venta VIP de cada mes por categoría del archivo (vip_mes_dimension, dimensión «categoria»): es la que hay de todos
  los meses cargados. La de cada día por categoría (vip_dia_categoria) no se cargó nunca, así que el cruce es por mes.
- La venta VIP de cada producto en el mes (los cortes «articulos:AAAA-MM» de vip_resumen; el SKU de cada código, en los
  catálogos «catalogo:<categoría>»), para los productos de las listas con cambios de precio de la competencia.
- El resultado de cada acción de Clientes VIP medida contra su grupo de control (vip_accion_resultados, la cuenta de
  clientes_vip_efecto): cuando lo hay, manda.

Cómo se compara (REGLA, la misma que lee la pantalla):
1. Cada categoría del archivo va a su sección de Tienda (`seccion_de_categoria`: las 14 del e-commerce, las mismas de
   «El mes»), y se compara por sección (la suma de sus categorías: un producto que pasa de BELLEZA a PERFUMERIA no
   mueve nada). Las que no son de productos (envíos, canastas, puntos…), las que no tienen una sección clara y las que
   casi desaparecen o aparecen de un año al otro (un cambio en el archivo, `separar_categorias`) quedan fuera, y se
   dice cuánto pesan.
2. El crecimiento de un grupo de secciones (o de productos) es su venta por día del mes contra la del mismo mes del
   año anterior (por día: así un febrero bisiesto no suma un día de venta).
3. Una acción con secciones: lo que creció la venta VIP de sus secciones contra lo que crecieron las secciones que ese
   mes no tuvieron ninguna acción del mismo lado («nuestras»: las del Calendario y las de Clientes VIP; o «de la
   competencia»). Si de esas quedan menos de MINIMO_SIN_ACCION o pesan menos de PESO_SIN_ACCION, contra el resto de
   las secciones (y se dice). La diferencia en puntos es cuánto creció de más (o de menos); en pesos, lo que vendieron
   de más o de menos contra lo que habrían vendido creciendo como las otras.
4. Se dice que quedó arriba (o abajo) solo si la diferencia es más grande que lo que se separan solas, entre sí, las
   secciones de la comparación (su desvío, pesado por su venta; si la acción toca varias, dividido por la raíz de
   cuántas) y al menos UMBRAL_MINIMO puntos. Si no, «parejo».
5. Con grupo de control (las acciones de Clientes VIP ya medidas): manda su resultado, los que la recibieron contra su
   grupo de control (si un lado tiene menos de GRUPO_CHICO clientes, sin montos, como con Valentina).
6. Los productos: los de las listas de la persona a los que la competencia les bajó (o subió) el precio en el mes,
   contra los de las mismas listas que no cambiaron, con la misma cuenta y solo los que los VIP compraron los dos meses.

Qué no es: todavía no se sabe qué compra se hizo con cada promoción (el ticket no trae la promoción de cada línea): el
cruce es por categoría o producto y por mes, una aproximación (APROXIMACION, en una línea en la pantalla). Una acción de
tres días se mira en la venta del mes entero de sus categorías, y dos acciones de la misma categoría dan el mismo
número (`comparte_con` lo dice). Las acciones que no nombran una categoría (un mailing, un mega evento, «toda la
tienda») no se pueden separar del resto: van aparte, con lo que creció la venta VIP entera (`sin_categoria`).

Etapa 3 (#59, 30/12/2026): el cruce suma `cuantas` (cuántas acciones hubo de cada cosa) y `anio_anterior` (las acciones
del Calendario del mismo mes del año anterior, con si este año se repitieron: el mismo nombre sin números,
`clave_de_accion`). Con eso ecosistema_frases.py lo dice en frases para «¿Qué lo explica?» y Valentina.

Todo es agregado: ningún id ni dato de un cliente; los VIP, solo con clientes_vip.view (la ruta lo pide).
"""
from __future__ import annotations

import asyncio
import gzip
import json
import logging
import math
import re
import time
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import alcance
from app.models.clientes_vip import VipAccionResultado, VipMesDimension
from app.models.relacion import Relacion
from app.models.watchlist_item import WatchlistItem
from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
from app.services import ecosistema_mes as em
from app.services import historia_lectores
from app.services import productos_ti
from app.services import secciones_ti as st
from app.services.clientes_vip_eventos import normal
from app.services.clientes_vip_filtro import GRUPO_CHICO
from app.services.clientes_vip_reglas import nombre_mes, sumar_meses
from app.services.vip_resumenes.lectura import leer_corte

logger = logging.getLogger(__name__)

# El permiso: el cruce muestra la venta VIP (confidencial).
PERMISO = "clientes_vip.view"

# Los dos lados: lo que hizo Tienda (el Calendario y las acciones de Clientes VIP) y lo que hizo la competencia.
LADO_DE_FUENTE = {"calendario": "nuestras", "vip": "nuestras", "competencia": "competencia"}

# Con menos secciones sin acción del mismo lado, o si pesan menos que esto de la venta VIP del año anterior, se compara
# contra el resto de las secciones (dos secciones chicas solas son puro ruido).
MINIMO_SIN_ACCION = 2
PESO_SIN_ACCION = 0.05
# Una categoría del archivo cuya venta por día cae más que esto (en %) de un año al otro, o se multiplica por 10, cambió
# de lugar en el archivo: no se cruza (se dice).
RECLASIFICADA = 90.0
# La diferencia más chica que se nombra (en puntos), aunque las secciones de la comparación se separen menos.
UMBRAL_MINIMO = 3.0
# Con menos de tantos elementos con venta en la comparación, no hay desvío: vale UMBRAL_SIN_DESVIO.
MINIMO_PARA_DESVIO = 3
UMBRAL_SIN_DESVIO = 5.0
# Cuántas campañas de muestra por sección de la competencia.
MUESTRA_CAMPANAS = 3
# Lo guardado de la venta por producto (se lee de los cortes y los catálogos): unas horas, y cambia con la corrida.
CACHE_PRODUCTOS_S = 6 * 3600
CACHE_PRODUCTOS_MAXIMO = 6

ORDEN_DE_VEREDICTO = ("arriba", "abajo", "parejo", "sin_datos")

APROXIMACION = (
    "Es una aproximación: todavía no sabemos qué se compró con cada promoción (el ticket no lo dice), así que se cruza "
    "por categoría o producto y por mes."
)
REGLA = (
    "Para cada acción, lo que creció la venta VIP de sus secciones contra el mismo mes del año anterior, comparado con "
    "lo que crecieron las secciones que ese mes no tuvieron ninguna acción del mismo lado (las nuestras: Calendario y "
    "Clientes VIP; o las de la competencia). Si esas pesan muy poco, contra el resto de las secciones. Se dice que la "
    f"movió solo si la diferencia es más grande que lo que se separan solas las secciones de la comparación (y al menos "
    f"{UMBRAL_MINIMO:.0f} puntos). Con grupo de control, manda el resultado contra el control. Los productos: los de las "
    "listas a los que la competencia les cambió el precio, contra los de las mismas listas que no cambiaron."
)

# ---------------------------------------------------------------------------
# Las categorías del archivo y las secciones de Tienda
# ---------------------------------------------------------------------------

# Las categorías del archivo VIP (las de inteligencia comercial, en mayúsculas y sin tildes) y su sección del
# e-commerce. Las del archivo son más finas en algunos casos (con y sin alcohol, belleza y salud) y otras no son
# productos. BOUTIQUE y BARNYS no tienen una sección clara en la web: quedan fuera hasta que alguien diga cuál es.
SECCION_DE_CATEGORIA: dict[str, str] = {
    "ALMACEN": "Almacén",
    "BEBIDAS": "Bebidas", "BEBIDAS CON ALCOHOL": "Bebidas", "BEBIDAS SIN ALCOHOL": "Bebidas",
    "FRESCOS": "Frescos", "FRUTAS Y VERDURAS": "Frescos", "LACTEOS": "Frescos", "CARNES": "Frescos",
    "CARNICERIA": "Frescos", "FIAMBRERIA": "Frescos", "QUESOS": "Frescos", "PANADERIA": "Frescos",
    "ROTISERIA": "Frescos", "PESCADERIA": "Frescos",
    "CONGELADOS": "Congelados",
    "LIMPIEZA": "Limpieza",
    "PERFUMERIA": "Perfumería", "BELLEZA": "Perfumería", "SALUD": "Perfumería", "FARMACIA": "Perfumería",
    "BEBES": "Bebés",
    "ELECTRO HOGAR": "Electro y Tecnología", "ELECTRO": "Electro y Tecnología", "TECNOLOGIA": "Electro y Tecnología",
    "BAZAR": "Hogar y Tiempo Libre", "TIEMPO LIBRE": "Hogar y Tiempo Libre", "MASCOTAS": "Hogar y Tiempo Libre",
    "HOGAR": "Hogar y Tiempo Libre",
    "FERRETERIA": "Ferretería",
    "TEXTIL": "Textiles", "TEXTILES": "Textiles",
    "JUGUETERIA": "Juguetería",
    "LIBRERIA Y PAPELERIA": "Papelería", "PAPELERIA": "Papelería", "LIBRERIA": "Papelería",
    "DEPORTES & FITNESS": "Deportes y Fitness", "DEPORTES Y FITNESS": "Deportes y Fitness", "DEPORTES": "Deportes y Fitness",
}
# Las que no son productos: nunca se cruzan (ni por las palabras del nombre).
NO_SON_PRODUCTOS = frozenset({
    "AUTOLIQUIDABLES", "CANASTAS Y BOLSAS", "ENVIOS", "EVENTOS", "INSUMOS Y GASTOS", "MIGRACION", "NO DEFINIDO",
    "PROMOCION-PUNTOS", "PROMOCION PUNTOS", "SIN CATEGORIA",
})


def seccion_de_categoria(categoria: str | None) -> str | None:
    """La sección de Tienda de una categoría del archivo VIP, o None si no es de productos o no tiene una clara: la de
    SECCION_DE_CATEGORIA; si no está, la que se llama igual; si no, la única que nombra con palabras claras
    (secciones_ti.secciones_del_texto). Pura."""
    clave = normal(categoria)
    if not clave or clave in NO_SON_PRODUCTOS:
        return None
    if clave in SECCION_DE_CATEGORIA:
        return SECCION_DE_CATEGORIA[clave]
    for s in st.SECCIONES:
        if normal(s) == clave:
            return s
    dice = st.secciones_del_texto(categoria or "")
    return dice[0] if len(dice) == 1 else None


def secciones_del_evento(e: dict) -> list[str]:
    """Las secciones de Tienda de un evento de «El mes» (sus categorías, «Sección > Subsección» → «Sección»), en el orden
    de la tienda. «General» (toda la tienda) no es una sección: no distingue categorías. Pura."""
    dice = {st.seccion_de(c) for c in e.get("categorias") or []}
    return [s for s in st.SECCIONES if s in dice]


# ---------------------------------------------------------------------------
# Las cuentas
# ---------------------------------------------------------------------------

def _r(x: float | None, d: int = 1) -> float | None:
    return None if x is None or not math.isfinite(x) else round(x, d)


def crecimiento(ahora: float, antes: float, dias: tuple[int, int]) -> float | None:
    """Cuánto creció la venta por día (en %): `dias` = (los del mes, los del mismo mes del año anterior). None si antes
    no hubo venta. Pura."""
    if antes <= 0 or not dias[0] or not dias[1]:
        return None
    return 100 * ((ahora / dias[0]) / (antes / dias[1]) - 1)


def desvio(claves, ahora: dict, antes: dict, dias: tuple[int, int]) -> float | None:
    """Lo que se separan entre sí los crecimientos de esas secciones (o productos): el desvío pesado por la venta del
    año anterior, en puntos. None con menos de MINIMO_PARA_DESVIO con venta antes. Pura."""
    pares = [(antes[k], g) for k in claves if antes.get(k, 0) > 0
             and (g := crecimiento(ahora.get(k, 0), antes[k], dias)) is not None]
    if len(pares) < MINIMO_PARA_DESVIO:
        return None
    peso = sum(p for p, _ in pares)
    media = sum(p * g for p, g in pares) / peso
    return math.sqrt(sum(p * (g - media) ** 2 for p, g in pares) / peso)


def _grupo(claves, ahora: dict, antes: dict, dias: tuple[int, int]) -> dict:
    claves = sorted(set(claves))
    v1, v0 = sum(ahora.get(k, 0) for k in claves), sum(antes.get(k, 0) for k in claves)
    return {"n": len(claves), "venta": round(v1), "venta_antes": round(v0), "crecimiento": _r(crecimiento(v1, v0, dias))}


def comparar(con, sin, ahora: dict, antes: dict, dias: tuple[int, int]) -> dict:
    """Las de una acción (`con`) contra las de la comparación (`sin`): el crecimiento de cada grupo, la diferencia en
    puntos, los pesos de más o de menos (la venta de `con` contra la que habría tenido creciendo como `sin`), la vara
    (`umbral`) y el veredicto: «arriba», «abajo», «parejo» o «sin_datos» (alguno de los dos sin venta el año anterior).
    `ahora` y `antes`: clave → venta. Pura."""
    a, b = _grupo(con, ahora, antes, dias), _grupo(sin, ahora, antes, dias)
    salida = {"con": a, "sin": b, "diferencia": None, "pesos": None, "umbral": None, "umbral_por": None,
              "veredicto": "sin_datos"}
    if a["crecimiento"] is None or b["crecimiento"] is None:
        return salida
    ga, gb = crecimiento(a["venta"], a["venta_antes"], dias), crecimiento(b["venta"], b["venta_antes"], dias)
    diferencia = ga - gb
    esperada = a["venta_antes"] * dias[0] / dias[1] * (1 + gb / 100)
    d = desvio(sin, ahora, antes, dias)
    con_venta = sum(1 for k in set(con) if antes.get(k, 0) > 0)
    if d is None:
        umbral, por = UMBRAL_SIN_DESVIO, "fijo"
    else:
        umbral, por = max(UMBRAL_MINIMO, d / math.sqrt(max(1, con_venta))), "desvio"
    veredicto = "arriba" if diferencia >= umbral else "abajo" if diferencia <= -umbral else "parejo"
    salida.update(diferencia=_r(diferencia), pesos=round(a["venta"] - esperada), umbral=_r(umbral), umbral_por=por,
                  veredicto=veredicto)
    return salida


# ---------------------------------------------------------------------------
# Las acciones del mes, agrupadas
# ---------------------------------------------------------------------------

def _dias_del_evento(e: dict) -> set[date]:
    a, b = date.fromisoformat(e["desde"]), date.fromisoformat(e["hasta"])
    return {a + timedelta(days=k) for k in range((b - a).days + 1)}


def _union(filas: list[dict], clave: str) -> list:
    return list(dict.fromkeys(x for f in filas for x in f.get(clave) or []))


def grupos_de_acciones(eventos: list[dict]) -> tuple[list[dict], list[dict]]:
    """Los eventos de «El mes» vueltos filas para cruzar: las del Calendario por nombre y secciones (la misma acción
    que se repite, como «FyV 30%» cada martes, va en una fila con sus días), cada acción de Clientes VIP sola y las
    campañas de la competencia por sección (una campaña de dos secciones va en las dos). Devuelve (las que tienen
    sección, las nuestras sin sección: un mailing, un mega evento, «toda la tienda»). Los precios no van acá (sus
    productos se cruzan aparte). Pura."""
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for e in eventos:
        f = e.get("fuente")
        if f not in LADO_DE_FUENTE:
            continue
        secciones = secciones_del_evento(e)
        if f == "competencia":
            for s in secciones:
                grupos[("competencia", s)].append(e)
        elif f == "vip":
            grupos[("vip", e["id"])].append(e)
        else:
            grupos[("calendario", normal(e.get("titulo")), tuple(secciones))].append(e)
    con, sin = [], []
    for clave, evs in grupos.items():
        fuente = clave[0]
        dias = set().union(*(_dias_del_evento(e) for e in evs))
        primero = min(evs, key=lambda e: (e["desde"], e["id"]))
        fila = {
            "id": primero["id"] if fuente != "competencia" else f"competencia:{normal(clave[1]).lower().replace(' ', '-')}",
            "fuente": fuente, "lado": LADO_DE_FUENTE[fuente], "eventos": len(evs), "dias": len(dias),
            "desde": min(e["desde"] for e in evs), "hasta": max(e["hasta"] for e in evs),
            "ids": [e["id"] for e in evs],
        }
        if fuente == "competencia":
            fuertes = sorted(evs, key=lambda e: (-((e.get("numeros") or {}).get("fuerza") or {}).get("puntos", 0),
                                                  e["desde"], e["id"]))
            fila.update(titulo=clave[1], tipo="Campañas de la competencia", secciones=[clave[1]],
                        cadenas=sorted({e["quien"] for e in evs if e.get("quien")}),
                        fuertes=sum(1 for e in evs if ((e.get("numeros") or {}).get("fuerza") or {}).get("nivel") == "fuerte"),
                        muestra=[{"titulo": e["titulo"], "quien": e.get("quien")} for e in fuertes[:MUESTRA_CAMPANAS]],
                        descuento=None)
        else:
            fila.update(titulo=primero["titulo"], tipo=primero.get("tipo"), secciones=secciones_del_evento(primero),
                        canales=_union(evs, "canales"), descuento=primero.get("descuento"))
            if fuente == "vip":
                fila.update(quien=primero.get("quien"), numeros=primero.get("numeros") or {})
        (con if fila["secciones"] or fuente == "vip" else sin).append(fila)
    con.sort(key=lambda f: (f["desde"], em.FUENTES.index(f["fuente"]), f["titulo"].lower()))
    sin.sort(key=lambda f: (f["desde"], f["titulo"].lower()))
    return con, sin


# ---------------------------------------------------------------------------
# El grupo de control de las acciones de Clientes VIP
# ---------------------------------------------------------------------------

_DE_CONTROL = {"rindio": "arriba", "menos": "abajo", "sin_efecto": "parejo", "muy_chico": "sin_datos"}


def del_control(datos: dict | None) -> dict | None:
    """El resultado de una acción de Clientes VIP medida contra su grupo de control (lo que guarda
    clientes_vip_acciones.armar_datos), en la forma del cruce: el veredicto, la diferencia por cliente por mes con su
    rango y el total. Si un lado tiene menos de GRUPO_CHICO clientes, sin montos (como con Valentina). None sin
    resultado. Pura."""
    if not datos or not isinstance(datos.get("venta"), dict):
        return None
    venta = datos["venta"]
    recibieron, control = int(datos.get("recibieron") or 0), int(datos.get("control") or 0)
    salida = {"veredicto": _DE_CONTROL.get(venta.get("veredicto"), "sin_datos"), "mes": datos.get("mes"),
              "recibieron": recibieron, "control": control, "sin_montos": min(recibieron, control) < GRUPO_CHICO,
              "chico": bool(venta.get("chico")), "diferencia": None, "desde": None, "hasta": None, "total": None}
    if not salida["sin_montos"]:
        total = venta.get("total") if isinstance(venta.get("total"), dict) else None
        salida.update(diferencia=venta.get("diferencia"), desde=venta.get("desde"), hasta=venta.get("hasta"),
                      total=total.get("total") if total else None)
    return salida


# ---------------------------------------------------------------------------
# El cruce del mes (puro)
# ---------------------------------------------------------------------------

def separar_categorias(ahora: dict[str, float], antes: dict[str, float],
                       dias: tuple[int, int]) -> tuple[dict[str, list[str]], list[str], list[str]]:
    """(las categorías del archivo de cada sección de Tienda, las que no son de productos o no tienen sección, las que
    cambiaron de lugar en el archivo). Una categoría que casi desaparece o aparece de un año al otro (su venta por día
    cambia más de RECLASIFICADA: SALUD y BELLEZA, en noviembre de 2026) es un cambio en cómo se clasifica, no en lo que
    se compró: no se cruza. Pura."""
    por: dict[str, list[str]] = defaultdict(list)
    fuera, reclasificadas = [], []
    for c in sorted(set(ahora) | set(antes)):
        s = seccion_de_categoria(c)
        if not s:
            fuera.append(c)
            continue
        g = crecimiento(ahora.get(c, 0), antes.get(c, 0), dias)
        if antes.get(c, 0) <= 0 or g is None or g <= -RECLASIFICADA or g >= RECLASIFICADA * 10:
            reclasificadas.append(c)
            continue
        por[s].append(c)
    return {s: por[s] for s in st.SECCIONES if s in por}, fuera, reclasificadas


def por_seccion(ventas: dict[str, float], secciones: dict[str, list[str]]) -> dict[str, float]:
    """La venta de cada sección: la suma de sus categorías del archivo. Pura."""
    return {s: sum(ventas.get(c, 0) for c in cs) for s, cs in secciones.items()}


def cruzar(*, mes: date, eventos: list[dict], ahora: dict[str, float], antes: dict[str, float],
           eventos_antes: list[dict] | None = None, controles: dict[str, dict] | None = None) -> dict:
    """El cruce de las acciones de un mes con la venta VIP (REGLA). `eventos`: los de «El mes» (ecosistema_mes.el_mes)
    de ese mes; `ahora` y `antes`: categoría del archivo → venta VIP del mes y del mismo mes del año anterior
    (vip_mes_dimension); `eventos_antes`: los del Calendario del mismo mes del año anterior (para decir si sus secciones
    también tuvieron acción); `controles`: id del evento VIP («vip:12») → lo que guardó su medición. Se compara por
    sección de Tienda (la suma de sus categorías del archivo: así un producto que pasa de una categoría a otra de la
    misma sección no mueve nada). Pura: la etapa 3 la puede llamar con lo que ya tenga."""
    anterior = sumar_meses(mes, -12)
    dias = (alcance.fin_de_mes(mes).day, alcance.fin_de_mes(anterior).day)
    controles = controles or {}
    de_seccion, fuera, reclasificadas = separar_categorias(ahora, antes, dias)
    s_ahora, s_antes = por_seccion(ahora, de_seccion), por_seccion(antes, de_seccion)
    secciones = list(de_seccion)
    total_secciones = sum(s_antes.values())
    filas, sin_categoria = grupos_de_acciones(eventos)

    # Qué secciones tuvieron alguna acción de cada lado (y el año anterior, del Calendario).
    tocadas: dict[str, set[str]] = defaultdict(set)
    for f in filas:
        tocadas[f["lado"]].update(f["secciones"])
    antes_por_seccion: dict[str, set[str]] = defaultdict(set)
    for e in eventos_antes or []:
        for s in secciones_del_evento(e):
            antes_por_seccion[s].add(normal(e.get("titulo")))

    for f in filas:
        con = [s for s in f["secciones"] if s in de_seccion]
        sin_accion = [s for s in secciones if s not in tocadas[f["lado"]]]
        peso_sin = sum(s_antes.get(s, 0) for s in sin_accion)
        if len(sin_accion) >= MINIMO_SIN_ACCION and total_secciones > 0 and peso_sin / total_secciones >= PESO_SIN_ACCION:
            sin, contra = sin_accion, "sin_accion"
        else:
            sin, contra = [s for s in secciones if s not in con], "resto"
        f["categorias"] = [c for s in con for c in de_seccion[s]]
        f["comparacion"] = ({**comparar(con, sin, s_ahora, s_antes, dias), "contra": contra, "secciones_con": con,
                             "secciones_contra": sin} if con else None)
        f["control"] = del_control(controles.get(f["id"])) if f["fuente"] == "vip" else None
        f["antes_tambien"] = len(set().union(*(antes_por_seccion.get(s, set()) for s in f["secciones"]))) \
            if f["secciones"] else 0
        f["comparte_con"] = sum(1 for g in filas if g is not f and g["lado"] == f["lado"]
                                and set(g["secciones"]) & set(f["secciones"]))
        if f["control"] and f["control"]["veredicto"] != "sin_datos":
            f["por"], f["veredicto"] = "control", f["control"]["veredicto"]
        elif f["comparacion"]:
            f["por"], f["veredicto"] = "categorias", f["comparacion"]["veredicto"]
        else:
            f["por"], f["veredicto"] = None, "sin_datos"
        f["de_donde"] = de_donde(f, mes, anterior)
        del f["ids"]
    filas.sort(key=lambda f: (ORDEN_DE_VEREDICTO.index(f["veredicto"]),
                              -abs((f.get("comparacion") or {}).get("diferencia") or 0), f["desde"], f["titulo"].lower()))
    for f in sin_categoria:
        f.update(categorias=[], comparacion=None, control=None, por=None, veredicto="sin_datos", antes_tambien=0,
                 comparte_con=0, de_donde=None)
        del f["ids"]

    total = _grupo(list(set(ahora) | set(antes)), ahora, antes, dias)

    def parte(cats: list[str]) -> float | None:
        return _r(100 * sum(antes.get(c, 0) for c in cats) / total["venta_antes"]) if total["venta_antes"] > 0 else None
    return {
        "mes": mes.strftime("%Y-%m"), "anterior": anterior.strftime("%Y-%m"), "dias": list(dias),
        "total": total, "acciones": filas, "sin_categoria": sin_categoria,
        # Etapa 3 (#59): cuántas hubo de cada cosa y las del Calendario del año anterior (cuál no se repitió).
        "cuantas": cuantas_del_mes(eventos, filas, sin_categoria),
        "anio_anterior": del_anio_anterior(eventos_antes or [], filas, sin_categoria),
        "secciones": [fila_de_seccion(s, de_seccion[s], s_ahora, s_antes, dias, filas) for s in secciones],
        # Lo que no se cruza y cuánto pesa en la venta VIP del año anterior.
        "fuera": {"categorias": fuera, "parte": parte(fuera), "reclasificadas": reclasificadas,
                  "parte_reclasificadas": parte(reclasificadas)},
    }


def clave_de_accion(titulo: str | None) -> str:
    """El nombre de una acción sin números (años, porcentajes, «2x1», «2da») ni signos: así «Carnes 20% 2030» y
    «CARNES 25%» son la misma acción que se repite, con otro descuento. Si el nombre es solo números, el nombre entero.
    Pura."""
    t = normal(titulo)
    palabras = [p for p in re.split(r"[^A-Z0-9]+", t) if p and not any(c.isdigit() for c in p)]
    return " ".join(palabras) or t


def cuantas_del_mes(eventos: list[dict], filas: list[dict], sin_categoria: list[dict]) -> dict:
    """Cuántas acciones hubo de cada cosa (lo que la persona ve): las del Calendario (una acción que se repite, como «FyV
    30%» cada martes, cuenta una vez), las de Clientes VIP, las campañas de la competencia (cada una una vez, aunque toque
    dos secciones) y en cuántas secciones. Pura."""
    nuestras = filas + sin_categoria
    return {"calendario": sum(1 for f in nuestras if f["fuente"] == "calendario"),
            "vip": sum(1 for f in nuestras if f["fuente"] == "vip"),
            "competencia": len({e["id"] for e in eventos if e.get("fuente") == "competencia"}),
            "secciones_competencia": sum(1 for f in filas if f["fuente"] == "competencia")}


def del_anio_anterior(eventos_antes: list[dict], filas: list[dict], sin_categoria: list[dict]) -> list[dict]:
    """Las acciones del Calendario del mismo mes del año anterior, agrupadas como las del mes, cada una con si este año se
    repitió (una del Calendario con el mismo nombre sin números: clave_de_accion) y qué acciones nuestras hubo este año
    en sus secciones. Para la etapa 3: «en noviembre 2025 hubo X y este año no». Pura."""
    con, sin = grupos_de_acciones([e for e in eventos_antes if e.get("fuente") == "calendario"])
    este_anio = {clave_de_accion(f["titulo"]) for f in filas + sin_categoria if f["fuente"] == "calendario"}
    return [{"titulo": f["titulo"], "secciones": f["secciones"], "dias": f["dias"], "eventos": f["eventos"],
             "desde": f["desde"], "hasta": f["hasta"], "descuento": f.get("descuento"),
             "se_repitio": clave_de_accion(f["titulo"]) in este_anio,
             "este_anio_en_sus_secciones": [g["titulo"] for g in filas
                                            if g["lado"] == "nuestras" and set(g["secciones"]) & set(f["secciones"])]}
            for f in con + sin]


def fila_de_seccion(s: str, categorias: list[str], ahora: dict, antes: dict, dias: tuple[int, int],
                    filas: list[dict]) -> dict:
    """Una sección con sus categorías del archivo, su venta, su crecimiento y las acciones de cada lado que la tocaron
    (las nuestras por nombre; las de la competencia, cuántas campañas). Pura."""
    nuestras = [f["titulo"] for f in filas if f["lado"] == "nuestras" and s in f["secciones"]]
    campanas = sum(f["eventos"] for f in filas if f["lado"] == "competencia" and s in f["secciones"])
    return {"seccion": s, "categorias": categorias, "venta": round(ahora.get(s, 0)), "venta_antes": round(antes.get(s, 0)),
            "crecimiento": _r(crecimiento(ahora.get(s, 0), antes.get(s, 0), dias)), "nuestras": nuestras,
            "competencia": campanas}


def _miles(n: float) -> str:
    return f"{abs(round(n)):,}".replace(",", ".")


def _plata(n: float) -> str:
    return ("−" if n < 0 else "+") + "$ " + _miles(n)


def _puntos(x: float) -> str:
    """«+12,3» o «−4,0», como se escribe en Uruguay. Pura."""
    return ("+" if x >= 0 else "−") + f"{abs(x):.1f}".replace(".", ",")


def de_donde(f: dict, mes: date, anterior: date) -> str | None:
    """De dónde sale el número de una fila, en una línea (para Valentina y la etapa 3; la pantalla arma el suyo en su
    idioma con los mismos datos). None si no hay número. Pura."""
    if f.get("por") == "control":
        c = f["control"]
        return (f"Los {_miles(c['recibieron'])} clientes que la recibieron contra los {_miles(c['control'])} de su grupo "
                f"de control, en la venta por cliente por mes (medida al cerrar {mes_en_texto(c.get('mes'))}).")
    x = f.get("comparacion")
    if not x or x["veredicto"] == "sin_datos":
        return None
    contra = "las secciones sin acciones de ese lado" if x["contra"] == "sin_accion" else "el resto de las secciones"
    return (f"Venta VIP de {', '.join(x['secciones_con'])} en {nombre_mes(mes)} contra {nombre_mes(anterior)} "
            f"({_puntos(x['con']['crecimiento'])} %), comparada con {contra} ({_puntos(x['sin']['crecimiento'])} %): "
            f"{_puntos(x['diferencia'])} puntos, {_plata(x['pesos'])} contra lo esperado.")


def mes_en_texto(aaaa_mm: str | None) -> str:
    """«2031-04» → «abril 2031»; sin mes, «el mes siguiente». Pura."""
    try:
        return nombre_mes(date.fromisoformat(f"{aaaa_mm}-01"))
    except (TypeError, ValueError):
        return "el mes siguiente"


# ---------------------------------------------------------------------------
# Los productos con cambios de precio de la competencia (puro)
# ---------------------------------------------------------------------------

GRUPOS_DE_PRODUCTOS = ("bajo", "subio")


def grupo_de_cambio(suben: int, bajan: int) -> str | None:
    """«bajo» si la competencia bajó el precio más veces de las que lo subió, «subio» al revés; None si empatan. Pura."""
    if bajan > suben:
        return "bajo"
    if suben > bajan:
        return "subio"
    return None


def cruzar_productos(*, mes: date, cambios: dict[str, tuple[int, int]], seguidos, ahora: dict[str, float],
                     antes: dict[str, float]) -> dict:
    """Los productos de Tienda de las listas a los que la competencia les bajó o subió el precio en el mes, contra los
    de las mismas listas sin cambios (`seguidos` menos `cambios`), con la venta VIP de cada SKU del mes y del mismo mes
    del año anterior (`ahora`, `antes`). Solo los que los VIP compraron los dos meses (el mismo producto contra sí
    mismo). `cambios`: SKU → (veces que subió, veces que bajó). Pura."""
    anterior = sumar_meses(mes, -12)
    dias = (alcance.fin_de_mes(mes).day, alcance.fin_de_mes(anterior).day)
    los_dos = {k for k in set(ahora) & set(antes) if ahora[k] > 0 and antes[k] > 0}
    por_grupo: dict[str, list[str]] = {g: [] for g in GRUPOS_DE_PRODUCTOS}
    for sku, (suben, bajan) in cambios.items():
        g = grupo_de_cambio(suben, bajan)
        if g and sku in los_dos:
            por_grupo[g].append(sku)
    sin_cambio = [k for k in set(seguidos) - set(cambios) if k in los_dos]
    grupos = []
    for g in GRUPOS_DE_PRODUCTOS:
        x = comparar(por_grupo[g], sin_cambio, ahora, antes, dias) if por_grupo[g] else None
        grupos.append({"grupo": g, "con_cambio": sum(1 for s, c in cambios.items() if grupo_de_cambio(*c) == g),
                       "comparacion": x, "veredicto": x["veredicto"] if x else "sin_datos"})
    return {"mes": mes.strftime("%Y-%m"), "anterior": anterior.strftime("%Y-%m"), "seguidos": len(set(seguidos)),
            "con_cambio": len(cambios), "comprados_los_dos": len(los_dos & (set(seguidos) | set(cambios))),
            "sin_cambio": len(sin_cambio), "grupos": grupos}


# ---------------------------------------------------------------------------
# De la base
# ---------------------------------------------------------------------------

async def ventas_por_categoria(db: AsyncSession, meses: list[date]) -> dict[date, dict[str, float]]:
    """La venta VIP de cada categoría del archivo en esos meses (vip_mes_dimension). Un mes sin cargar no está."""
    filas = (await db.execute(
        select(VipMesDimension.mes, VipMesDimension.valor, VipMesDimension.venta)
        .where(VipMesDimension.dimension == "categoria", VipMesDimension.mes.in_(meses))
    )).all()
    salida: dict[date, dict[str, float]] = {}
    for m, valor, venta in filas:
        salida.setdefault(m, {})[valor] = float(venta or 0)
    return salida


async def controles_de(db: AsyncSession, eventos: list[dict]) -> dict[str, dict]:
    """Lo que guardó la medición de las acciones de Clientes VIP del mes, por id del evento («vip:12»)."""
    ids = [int(e["id"].split(":", 1)[1]) for e in eventos if e.get("fuente") == "vip"
           and (e.get("numeros") or {}).get("estado") == "medida"]
    if not ids:
        return {}
    filas = (await db.execute(
        select(VipAccionResultado.accion_id, VipAccionResultado.datos).where(VipAccionResultado.accion_id.in_(ids))
    )).all()
    return {f"vip:{i}": datos for i, datos in filas if isinstance(datos, dict)}


def consulta_de_cambios_por_sku(listas: list[int], mes: date):
    """Los cambios de precio del mes en esas listas por producto de Tienda: cuántas veces subió y cuántas bajó (la
    misma regla de ecosistema_mes.consulta_de_cambios: contra el precio anterior del mismo producto y sucursal, en la
    misma moneda)."""
    H = WatchlistPrecioHistorial
    inicio = em._inicio_del_dia(mes)
    fin = em._inicio_del_dia(alcance.fin_de_mes(mes) + timedelta(days=1))
    del_mes = select(H.watchlist_item_id).where(H.checked_at >= inicio, H.checked_at < fin)
    ventana = {"partition_by": (H.watchlist_item_id, H.sucursal_id), "order_by": (H.checked_at, H.id)}
    c = (
        select(H.watchlist_item_id.label("item"), H.precio.label("precio"), H.moneda.label("moneda"),
               H.checked_at.label("cuando"), func.lag(H.precio).over(**ventana).label("antes"),
               func.lag(H.moneda).over(**ventana).label("moneda_antes"))
        .where(H.watchlist_item_id.in_(del_mes), H.checked_at < fin)
    ).subquery()
    return (
        select(Relacion.ti_sku, func.count().filter(c.c.precio > c.c.antes).label("suben"),
               func.count().filter(c.c.precio < c.c.antes).label("bajan"))
        .select_from(c)
        .join(WatchlistItem, WatchlistItem.id == c.c.item)
        .join(Relacion, Relacion.id == WatchlistItem.relacion_id)
        .where(WatchlistItem.watchlist_id.in_(listas), Relacion.ti_sku.is_not(None), c.c.cuando >= inicio,
               c.c.antes.is_not(None), c.c.moneda == c.c.moneda_antes, c.c.precio != c.c.antes)
        .group_by(Relacion.ti_sku)
    )


async def cambios_y_seguidos(db: AsyncSession, listas: list[int], mes: date) -> tuple[dict[str, tuple[int, int]], set[str]]:
    """(SKU → (suben, bajan) en el mes, los SKU de Tienda que siguen esas listas), con el SKU normalizado."""
    cambios: dict[str, list[int]] = {}
    # Un mes de antes de las 12 semanas: con lo que se fue al Drive (historia.py, 31/12/2026). Si el Drive no
    # contesta, lo de la base (el cruce no lleva aviso propio: lo dice «El mes»).
    filas, _aviso = await historia_lectores.cambios_de_precio(db, listas, mes, "sku")
    if filas is None:
        filas = (await db.execute(consulta_de_cambios_por_sku(listas, mes))).all()
    for sku, suben, bajan in filas:
        x = cambios.setdefault(productos_ti.normalizar_sku(str(sku)), [0, 0])
        x[0] += int(suben or 0)
        x[1] += int(bajan or 0)
    seguidos = {productos_ti.normalizar_sku(str(s)) for (s,) in (await db.execute(
        select(Relacion.ti_sku).distinct().join(WatchlistItem, WatchlistItem.relacion_id == Relacion.id)
        .where(WatchlistItem.watchlist_id.in_(listas), Relacion.ti_sku.is_not(None))
    )).all() if s}
    return {k: (a, b) for k, (a, b) in cambios.items() if a or b}, seguidos


def venta_de_skus(cortes: dict[str, bytes | None], catalogos: list[bytes], skus: set[str]) -> dict[str, dict[str, float]]:
    """La venta VIP de esos SKU en cada mes de `cortes` («AAAA-MM» → el corte de vip_resumen): el SKU de cada código
    sale de los catálogos (de a uno, así nunca están todos en memoria). Un código de un SKU que no se pidió no se
    guarda. Bloqueante (va en un hilo)."""
    codigo_a_sku: dict[int, str] = {}
    for blob in catalogos:
        try:
            filas = json.loads(gzip.decompress(blob))
        except (OSError, ValueError):
            continue
        for fila in filas:
            if len(fila) > 1 and (sku := productos_ti.normalizar_sku(str(fila[1]))) in skus:
                codigo_a_sku[int(fila[0])] = sku
        del filas
    salida: dict[str, dict[str, float]] = {}
    for mes, blob in cortes.items():
        venta: dict[str, float] = defaultdict(float)
        if blob:
            for cod, (v, _compras, _unid, _ranura) in leer_corte(blob).items():
                if (sku := codigo_a_sku.get(cod)) is not None:
                    venta[sku] += v
        salida[mes] = dict(venta)
    return salida


_cache_productos: dict[tuple, tuple[float, dict]] = {}


async def venta_por_sku(db: AsyncSession, mes: date, anterior: date, skus: set[str]) -> dict | None:
    """La venta VIP de esos SKU en los dos meses ({«AAAA-MM»: {sku: venta}}), de los cortes y los catálogos que dejó el
    trabajo de la etapa 2 de Clientes VIP. None si falta el corte de alguno de los dos meses. Queda guardada unas horas
    por corrida (la huella del diccionario)."""
    claves = [f"articulos:{mes:%Y-%m}", f"articulos:{anterior:%Y-%m}"]
    filas = (await db.execute(text("SELECT clave, huella FROM vip_resumen WHERE clave = ANY(:c)"),
                              {"c": ["diccionario", *claves]})).all()
    huellas = dict(filas)
    if not all(k in huellas for k in claves) or "diccionario" not in huellas:
        return None
    llave = (mes, anterior, huellas["diccionario"], huellas[claves[0]], huellas[claves[1]], hash(frozenset(skus)))
    x = _cache_productos.get(llave)
    if x and time.monotonic() - x[0] < CACHE_PRODUCTOS_S:
        return x[1]
    cortes = dict((await db.execute(text("SELECT clave, datos FROM vip_resumen WHERE clave = ANY(:c)"),
                                    {"c": claves})).all())
    catalogos = [bytes(d) for (d,) in (await db.execute(
        text("SELECT datos FROM vip_resumen WHERE bloque = 'catalogo' ORDER BY clave"))).all()]
    venta = await asyncio.to_thread(
        venta_de_skus, {k.split(":", 1)[1]: (bytes(cortes[k]) if cortes.get(k) else None) for k in claves},
        catalogos, skus)
    del catalogos, cortes
    _cache_productos[llave] = (time.monotonic(), venta)
    while len(_cache_productos) > CACHE_PRODUCTOS_MAXIMO:
        _cache_productos.pop(min(_cache_productos, key=lambda k: _cache_productos[k][0]))
    return venta


def olvidar() -> None:
    """Para las pruebas: se olvida lo guardado."""
    _cache_productos.clear()


# ---------------------------------------------------------------------------
# El cruce del mes (con la base)
# ---------------------------------------------------------------------------

def no_disponible(mes: date, falta: date, fuentes: list[str]) -> dict:
    """Sin la venta VIP de `falta` (el mes o el mismo mes del año anterior): el motivo en castellano (para Valentina y
    la etapa 3) y qué falta (para que la pantalla lo diga en su idioma). Pura."""
    anterior = sumar_meses(mes, -12)
    motivo = (f"Todavía no está cargada la venta VIP de {nombre_mes(mes)}." if falta == mes else
              f"No está cargada la venta VIP de {nombre_mes(anterior)}: sin el mismo mes del año anterior no hay con "
              f"qué comparar.")
    return {"mes": mes.strftime("%Y-%m"), "anterior": anterior.strftime("%Y-%m"), "disponible": False,
            "motivo": motivo, "falta": {"que": "mes" if falta == mes else "anterior", "mes": falta.strftime("%Y-%m")},
            "fuentes": fuentes, "aproximacion": APROXIMACION, "regla": REGLA}


async def _productos(db: AsyncSession, usuario, mes: date) -> dict:
    """El cruce de los productos con cambios de precio de la competencia, de las listas que ve la persona."""
    anterior = sumar_meses(mes, -12)
    listas = await em._listas_que_ve(db, usuario)
    if not listas:
        return {"disponible": False, "motivo": "sin_listas"}
    cambios, seguidos = await cambios_y_seguidos(db, list(listas), mes)
    if not cambios:
        return {"disponible": False, "motivo": "sin_cambios"}
    venta = await venta_por_sku(db, mes, anterior, set(seguidos) | set(cambios))
    if venta is None:
        return {"disponible": False, "motivo": "sin_articulos"}
    return {"disponible": True, **cruzar_productos(mes=mes, cambios=cambios, seguidos=seguidos,
                                                  ahora=venta.get(f"{mes:%Y-%m}", {}),
                                                  antes=venta.get(f"{anterior:%Y-%m}", {}))}


async def cruce_del_mes(db: AsyncSession, usuario, mes: date) -> dict:
    """Qué acciones del mes movieron la compra de los VIP y cuáles no (REGLA), con lo que la persona ve de cada fuente
    (las de «El mes»). Lo de la base: la venta por categoría de los dos meses, los eventos del mes (ecosistema_mes, con
    lo que ya tenga guardado), los del Calendario del año anterior, los resultados de las acciones VIP medidas y, si ve
    los precios, la venta de los productos de sus listas. Para la etapa 3: con cualquier usuario que tenga
    clientes_vip.view (lo que no ve, no entra)."""
    empezo = time.perf_counter()
    anterior = sumar_meses(mes, -12)
    fuentes = em.fuentes_que_ve(usuario)
    ventas = await ventas_por_categoria(db, [mes, anterior])
    if not ventas.get(mes):
        return no_disponible(mes, mes, fuentes)
    if not ventas.get(anterior):
        return no_disponible(mes, anterior, fuentes)
    del_mes = await em.el_mes(db, usuario, mes)
    eventos = del_mes["eventos"]
    eventos_antes: list[dict] = []
    if "calendario" in fuentes:
        try:
            async with db.begin_nested():
                eventos_antes, _ = await em.eventos_del_calendario(db, usuario, anterior)
        except Exception as exc:  # noqa: BLE001  (sin el año anterior, el cruce va igual)
            logger.warning("ecosistema: sin el Calendario de %s (%s)", anterior.isoformat(), type(exc).__name__)
    controles = await controles_de(db, eventos)
    salida = cruzar(mes=mes, eventos=eventos, ahora=ventas[mes], antes=ventas[anterior], eventos_antes=eventos_antes,
                    controles=controles)
    productos = None
    if "precios" in fuentes:
        try:
            async with db.begin_nested():
                productos = await _productos(db, usuario, mes)
        except Exception as exc:  # noqa: BLE001  (si fallan los productos, las categorías llegan igual)
            logger.error("ecosistema: no se pudieron cruzar los productos de %s: %s", mes.isoformat(), type(exc).__name__)
            productos = {"disponible": False, "motivo": "error"}
    logger.info("ecosistema: el cruce de %s con %d acciones en %.2f s", mes.strftime("%Y-%m"),
                len(salida["acciones"]), time.perf_counter() - empezo)
    return {**salida, "disponible": True, "motivo": None, "falta": None, "fuentes": fuentes,
            "fuentes_con_error": [f for f, i in del_mes["fuentes"].items() if i.get("estado") == "error"],
            "productos": productos, "aproximacion": APROXIMACION, "regla": REGLA}
