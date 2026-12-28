"""Qué carga manda en cada mes, la huella de cada mes y qué hay que rearmar. Puro: lo usan la API (el estado,
la revisión de cada hora) y el trabajo (que vuelve a armar el plan: el que manda es el suyo).

Qué carga manda (`duenos`): para cada mes y cada tabla del detalle, la carga en estado «lista» de id más alto
que trae ese mes y tiene partes de esa tabla. Así:
- de dos cargas «lista» con los mismos meses (la 1 y la 3) manda la más nueva y la vieja no se lee;
- de una carga que pisa en parte a otra, se toman solo los meses en los que manda;
- una carga «cargando» (cortada) no manda nunca, pero entra en la huella de sus meses: ya pisó vip_cliente_mes;
- una carga sin sku o sin subcategoría no tiene esa tabla: no manda en ella;
- una carga de más de 31 meses no manda en cliente_subcategoria (el navegador guarda los meses en 31 bits).
`productos` va con `producto_mes`: el catálogo de un mes es el de la carga que manda en su producto_mes.

La huella del mes T (`huella_del_mes`) cambia con todo lo que cambia su informe: la versión y las reglas, las
cuentas excluidas, el primer mes con datos (el estado «Nuevo» lo usa) y, para cada mes de T−23 a T, el dueño de
cada tabla (con su cantidad de partes y la última parte) y todas las cargas, en cualquier estado, que traen ese
mes. Llega un mes nuevo: cambia solo la suya. Se vuelve a cargar el mes m: cambian m a m+23. Cambia una regla:
cambian todas. Desde el 28/12/2026 (el perfil de T es de todos los clientes cargados hasta T, no solo de los que
compraron en la ventana), también entran las cargas que traen meses de antes de T−23: volver a cargar un mes así de
viejo cambia la huella de todos los meses que lo tienen antes de su ventana (puede sumar o sacar a alguien de la
lista); un mes nuevo sigue cambiando solo la suya. De esas cargas entra también el estado: sus filas llegan a
vip_cliente_mes tanda por tanda mientras está «cargando» y /terminar saca las que sobran, así que un perfil armado a
mitad de la carga se rearma cuando pasa a «lista» (dentro de la ventana eso ya lo hace el dueño de cada tabla). Desde
la etapa 5, también la carga de costos por artículo que
manda en cada mes (vip_costo_mes, la «lista» más nueva): subir o anular el costo del mes m cambia m a m+23, como
recargar el mes. Sin costos, la huella es la de antes.

Etapa 6 (22/12/2026): la base de la huella suma la de los datos de persona (el sexo y el año de cada cliente,
`SQL_HUELLA_PERSONA`): si Fidelidad sube el archivo o Salesforce completa un año, se rearman los meses solos. Es un md5
de los valores, así que solo cambia si cambia un dato. También la del catálogo de marca propia (`SQL_HUELLA_MARCA`).
El SQL lo comparten la API (servicio.leer_plan) y el trabajo. No entra en la huella propia de las oportunidades de la
etapa 5 (`huella_propia`): como una carga de costos, rearma los meses pero no borra las de los 2 meses anteriores.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from app.services.vip_resumenes import reglas

CMC, CS, PM, PRODUCTOS = "cliente_mes_categoria", "cliente_subcategoria", "producto_mes", "productos"
TABLAS = (CMC, CS, PM)

# La huella de los datos de persona (etapa 6): un md5 de (id, sexo, año) ordenados. Unas 10.000 filas: milisegundos.
SQL_HUELLA_PERSONA = ("SELECT count(*), md5(coalesce(string_agg(concat_ws(':', id_cliente, coalesce(sexo, 0), "
                      "coalesce(anio_nacimiento, 0)), ',' ORDER BY id_cliente), '')) FROM vip_cliente_persona")
# La del catálogo de marca propia (etapa 6, #16): hasta unos 50.000 artículos, unas decenas de milisegundos.
SQL_HUELLA_MARCA = ("SELECT count(*), md5(coalesce(string_agg(concat_ws(':', sku, marca_propia), ',' ORDER BY sku), "
                    "'')) FROM vip_articulo_marca")


def mes_abs(t: str) -> int:
    """'2026-03' → 2026 * 12 + 2."""
    return int(t[:4]) * 12 + int(t[5:7]) - 1


def mes_txt(a: int) -> str:
    return f"{a // 12:04d}-{a % 12 + 1:02d}"


@dataclass(frozen=True)
class Carga:
    id: int
    meses: tuple[str, ...]
    estado: str


def cargas_de(filas) -> list[Carga]:
    """De las filas de vip_cargas (id, meses, estado) a Cargas. `meses` puede venir como lista o como JSON."""
    salida = []
    for i, meses, estado in filas:
        if isinstance(meses, (bytes, str)):
            meses = json.loads(meses)
        salida.append(Carga(int(i), tuple(str(m) for m in (meses or [])), str(estado)))
    return salida


def duenos(cargas: list[Carga], indice: dict[tuple[int, str], tuple[int, int]]) -> dict[str, dict[int, int]]:
    """{tabla: {mes: carga que manda}} para cliente_mes_categoria, cliente_subcategoria y producto_mes.
    `indice`: (carga, tabla) → (cantidad de partes, id de la última parte), sin los datos."""
    salida: dict[str, dict[int, int]] = {t: {} for t in TABLAS}
    for c in sorted((c for c in cargas if c.estado == "lista"), key=lambda c: c.id):
        for tabla in TABLAS:
            if (c.id, tabla) not in indice:
                continue
            if tabla == CS and len(c.meses) > reglas.MAX_MESES_SUBCATEGORIA:
                continue
            for m in c.meses:
                salida[tabla][mes_abs(m)] = c.id
    return salida


def cargas_por_mes(cargas: list[Carga]) -> dict[int, list[int]]:
    """Todas las cargas, en cualquier estado, que traen cada mes."""
    salida: dict[int, list[int]] = {}
    for c in cargas:
        for m in c.meses:
            salida.setdefault(mes_abs(m), []).append(c.id)
    return {m: sorted(v) for m, v in salida.items()}


def huella_del_mes(T: int, dn: dict[str, dict[int, int]], indice: dict, por_mes: dict[int, list[int]],
                   base: list, costos: dict[int, int] | None = None, estados: dict[int, str] | None = None) -> str:
    """16 hexadecimales. `base`: [huella de las reglas, excluidos, primer mes]. `costos`: mes → la carga de costos que
    manda en ese mes (etapa 5): entra solo la de T, la de T−1 y la de T−12 (las de los meses con los que se compara su
    margen; una carga de costos rearma esos 3 meses, no los 24 siguientes). `estados`: carga → su estado (para las que
    traen meses de antes de la ventana). Es la misma en cualquier proceso (no usa el hash de Python)."""
    estados = estados or {}
    costos = costos or {}
    meses = []
    for m in range(T - reglas.VENTANA_MESES + 1, T + 1):
        meses.append([m, _tablas_del_mes(m, dn, indice), por_mes.get(m, [])]
                     + ([["costos", costos[m]]] if m in costos and m in (T, T - 1, T - 12) else []))
    # Las cargas (en cualquier estado) que traen meses de antes de la ventana: el perfil de T es de todos los clientes
    # cargados hasta T (28/12/2026), así que volver a cargar un mes viejo puede sumar o sacar a alguien de la lista.
    # Con su estado: mientras está «cargando» sus filas van entrando de a tandas, y al terminar cambia quiénes están.
    antes = [[c, estados.get(c, "")]
             for c in sorted({c for m, cs in por_mes.items() if m <= T - reglas.VENTANA_MESES for c in cs})]
    texto = json.dumps([base, meses, antes], separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def _tablas_del_mes(m: int, dn: dict[str, dict[int, int]], indice: dict) -> list:
    tablas = []
    for tabla in TABLAS:
        c = dn[tabla].get(m)
        tablas.append(None if c is None else [c, *indice[(c, tabla)]])
    c = dn[PM].get(m)
    tablas.append(None if c is None or (c, PRODUCTOS) not in indice else [c, *indice[(c, PRODUCTOS)]])
    return tablas


def huella_propia(T: int, dn: dict[str, dict[int, int]], indice: dict, por_mes: dict[int, list[int]], base: list) -> str:
    """La huella de lo de T solo (sus tablas y sus cargas, con las reglas), sin la ventana ni los costos: la de las
    oportunidades de T (etapa 5), que se arman cuando T es el último mes y se quedan mientras T no se vuelva a cargar
    (un rearmado por las reglas de siempre, por costos o por otro mes no las borra). 16 hexadecimales."""
    texto = json.dumps([base, T, _tablas_del_mes(T, dn, indice), por_mes.get(T, [])], separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def armar_plan(cargas: list[Carga], indice: dict[tuple[int, str], tuple[int, int]], guardadas: dict[int, str],
               excluidos=(), forzar: bool = False, huella_reglas: str | None = None,
               costos: dict[int, int] | None = None, extra: list | None = None) -> dict:
    """Qué hay que rearmar y qué hay que leer para eso.

    `guardadas`: mes → huella del informe guardado. Devuelve un dict con:
    - vacio: no hay ningún mes con detalle;
    - ultimo: el último mes con cliente_mes_categoria; meses: los meses con informe (los últimos 24 con detalle);
    - huellas: mes → huella; objetivo: los que hay que (re)armar; borrar: informes guardados que ya no van
      (un mes sin detalle o que quedó fuera de los últimos 24);
    - sin_detalle: meses cargados (en una carga «lista») sin cliente_mes_categoria;
    - si hay objetivo: base y M (los meses que se leen, de base a ultimo), fuente (tabla → mes → carga, solo
      los meses que se leen), usadas (tabla → cargas a leer) y huella (la de la corrida)."""
    dn = duenos(cargas, indice)
    con_detalle = sorted(dn[CMC])
    listas = [c for c in cargas if c.estado == "lista"]
    cargados = sorted({mes_abs(m) for c in listas for m in c.meses})
    if not con_detalle:
        return {"vacio": True, "objetivo": [], "borrar": sorted(guardadas), "huellas": {}, "meses": [],
                "sin_detalle": cargados, "duenos": dn, "ultimo": None}
    ultimo = con_detalle[-1]
    primero = min(cargados) if cargados else con_detalle[0]
    base_huella = [huella_reglas or reglas.huella_de_reglas(), sorted(int(x) for x in excluidos), primero]
    # La huella propia de las oportunidades (etapa 5) no lleva lo de la etapa 6: subir sexo y edad o el catálogo de
    # marca propia rearma los meses, pero no borra las oportunidades de los 2 meses anteriores al último.
    base_propia = list(base_huella)
    # Etapa 6: la huella de los datos de persona (y, desde la parte 3, la del catálogo de marca propia). Sin datos,
    # no suma nada: la huella de cada mes queda como antes.
    if extra:
        base_huella.append(list(extra))
    por_mes = cargas_por_mes(cargas)
    desde_informes = ultimo - reglas.MESES_CON_INFORME + 1
    meses = [m for m in con_detalle if m >= desde_informes]
    costos = {int(m): int(c) for m, c in (costos or {}).items()}
    estados = {c.id: c.estado for c in cargas}
    huellas = {T: huella_del_mes(T, dn, indice, por_mes, base_huella, costos, estados) for T in meses}
    propias = {T: huella_propia(T, dn, indice, por_mes, base_propia) for T in meses}
    objetivo = [T for T in meses if forzar or guardadas.get(T) != huellas[T]]
    borrar = sorted(m for m in guardadas if m not in huellas)
    sin_detalle = [m for m in cargados if m not in dn[CMC] and m >= desde_informes]
    plan = {"vacio": False, "ultimo": ultimo, "primero": primero, "meses": meses, "huellas": huellas,
            "propias": propias, "objetivo": objetivo, "borrar": borrar, "sin_detalle": sin_detalle, "duenos": dn,
            "al_dia": not objetivo}
    if not objetivo:
        return plan
    # Lo que se lee: las tablas por cliente desde 23 meses antes del primer mes a rearmar hasta el último a
    # rearmar; los artículos, además, los últimos 36 meses (los cortes se rehacen en cada corrida). De antes de
    # `desde_clientes` el cálculo solo pide quiénes tienen alguna fila (`fuente.clientes_de_antes`: están en la lista).
    desde_clientes = max(primero, min(objetivo) - reglas.VENTANA_MESES + 1)
    hasta_clientes = max(objetivo)
    desde_articulos = max(primero, min(desde_clientes, ultimo - reglas.RETENCION_CORTES + 1))
    base = min(desde_clientes, desde_articulos)
    rangos = {CMC: (desde_clientes, hasta_clientes), CS: (desde_clientes, hasta_clientes),
              PM: (desde_articulos, ultimo)}
    fuente = {t: {m: c for m, c in dn[t].items() if rangos[t][0] <= m <= rangos[t][1]} for t in TABLAS}
    usadas = {t: sorted(set(fuente[t].values())) for t in TABLAS}
    usadas[PRODUCTOS] = [c for c in usadas[PM] if (c, PRODUCTOS) in indice]
    # Las partes que vio el plan (cantidad y la última): si al leer no son esas, cambiaron los datos (código 98).
    partes = {f"{c}|{t}": list(indice[(c, t)]) for t in (*TABLAS, PRODUCTOS) for c in usadas[t] if (c, t) in indice}
    plan.update({
        "base": base, "M": ultimo - base + 1, "rangos": rangos, "fuente": fuente, "usadas": usadas, "partes": partes,
        "cargas": {c.id: {"meses": list(c.meses), "estado": c.estado} for c in cargas},
        "cortadas": sorted(c.id for c in cargas if c.estado != "lista"
                           and any(base <= mes_abs(m) <= ultimo for m in c.meses)),
        "largas": sorted(c.id for c in listas if len(c.meses) > reglas.MAX_MESES_SUBCATEGORIA),
        # La carga de costos de cada mes que se lee (etapa 5): el margen de los meses sin la columna en el archivo.
        "costos": {m: c for m, c in costos.items() if rangos[PM][0] <= m <= rangos[PM][1]},
        "huella": hashlib.sha256(json.dumps(sorted(huellas[T] for T in objetivo)).encode()).hexdigest()[:16],
    })
    return plan


def para_el_trabajo(plan: dict) -> dict:
    """El plan con las claves en texto (para mandarlo como JSON y para la calidad)."""
    return {**{k: v for k, v in plan.items() if k not in ("duenos", "fuente", "huellas", "rangos", "costos", "propias")},
            "duenos": {t: {mes_txt(m): c for m, c in sorted(d.items())} for t, d in plan["duenos"].items()}}


# La carga de costos que manda en cada mes (etapa 5): la «lista» más nueva (anular la última vuelve a la anterior). La
# usan el trabajo y la API (la tabla es de la 0130: quien la lee mira antes que exista).
SQL_COSTOS = ("SELECT c.mes, max(c.carga_id) FROM vip_costo_mes c JOIN vip_cargas_externas e ON e.id = c.carga_id "
              "WHERE e.estado = 'lista' GROUP BY c.mes")
