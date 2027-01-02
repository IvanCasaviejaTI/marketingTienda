"""Buscar precios con la base viva de productos de la competencia (app/services/base_viva.py).

Ivan (31/12/2026): «Todos los productos que Valentina va encontrando, que los vaya alojando, para que cuando tenga
que volver a buscar, además de buscar nuevos resultados, pueda contar con la base que ya se fue guardando […] tener
la dirección de dónde debe ir a buscarlo».

Cómo anda una búsqueda desde ese día (la ruta: app/api/routes/precios.py, buscar_vivo_stream):

1. **Al empezar** (al_empezar): lo que la base ya sabe que sirve para lo que se busca (base_viva.conocidos, con la
   clase de clase_de) se manda enseguida, antes que cualquier cadena, marcado «de la base» y con la fecha de su
   precio. Además, los productos de la base que tienen todas las palabras buscadas y nunca se juzgaron para esta
   clase (base_viva.buscar): no se muestran todavía, pero entran a la lista del final.
2. **Mientras busca en vivo** (poner_al_dia): el precio de esos productos se pone al día yendo directo a cada uno,
   con lo que la base guardó: por código, de a muchos (scraper/por_codigo.py, lo del chequeo de las listas), en la
   sucursal de referencia de la cadena (precio_por_sucursal.referencia_de); por link, de a uno con una pausa
   (live_search.leer_link: Fenicio, Cover Company, Sodimac), y la página de Fama y Estación Hogar. Con un tope de
   tiempo (PRESUPUESTO_S), pocas cadenas a la vez (A_LA_VEZ), pocos links por cadena (TOPE_POR_LINK) y sin
   insistirle a un sitio que no contesta (FALLAS_SEGUIDAS). Un link que ya no lleva al producto: se saca de la lista
   y se anota (base_viva.marcar_link_muerto). Lo que no llegó a tiempo queda con su precio guardado y su fecha.
   No toma turnos de la búsqueda en vivo (live_search._Turnos): son pocos pedidos y livianos.
3. **Al terminar** (al_terminar): la lista es la de las cadenas más lo de la base que la búsqueda en vivo no trajo
   (sin repetir: un producto que vino en vivo va con el precio de ahora, en todas sus sucursales). Valentina (la
   IA) revisa solo lo que no tiene veredicto guardado para esta clase (filtrar_con_veredictos); lo que ya se juzgó
   se resuelve con su veredicto, sin preguntarle. Lo nuevo se suma a la base (agregar_o_actualizar), con la marca
   que dijo Valentina si la cadena no la trae, y sus veredictos se guardan (guardar_veredictos).

Cada producto que ve la pantalla lleva: `origen` («base» si ya estaba confirmado para esta búsqueda al empezar, es
decir, si era de los conocidos; «nuevo» si no, aunque la base ya lo tuviera de la semilla o de otra búsqueda: Ivan,
01/01/2027),
`precio_visto` (cuándo se vio ese precio: ahora o la última vez), `precio_desde` (desde qué día no cambia, si se
sabe), `disponible` y `id_base` (base_viva.id_de).

Nada de esto rompe una búsqueda: si la base no contesta, la búsqueda sigue como antes (sin lo de la base y con la
IA revisando todo).

**Las otras búsquedas en vivo** (02/01/2027, sección 5), con lo mismo de arriba:

- **Los chats** (precios_ia.buscar_precios_para_chat: Valentina en Buscar precios, en Listas de monitoreo y en
  Productos Tienda Inglesa, y Don Tino): empezar + terminar_sin_ia + para_el_chat. Lo confirmado va primero y lo
  que ya se juzgó que no sirve no se le pasa al modelo; no suma ninguna llamada a la IA (el chat nunca filtró con
  ella) y lo nuevo se guarda. Si la búsqueda en vivo no termina, el chat igual tiene lo confirmado.
- **Lo que completa Valentina en el chat** (las cadenas que no habían contestado y ya andan:
  app/api/routes/precios.py, _completar_lo_pendiente): completar. La IA, solo con lo que nunca juzgó; sus
  veredictos y lo nuevo se guardan.
- **GET /precios/buscar-vivo** (la de una vez, para scripts y agentes): empezar + terminar_sin_ia. Sin filtro,
  como siempre: nada se saca, pero lo confirmado va primero, lo que no sirve al final y cada producto dice `sirve`.
- **«Solo este producto»** (POST /precios/mismo-producto): sumar_lo_vivo (lo que trae cada búsqueda se suma a la
  base; su «es el mismo producto» no es un veredicto de clase).

Con BASE_VIVA=0 ninguna llama a nada de esto: son las de antes.
"""
from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timezone
from types import SimpleNamespace
from typing import Callable

from app.services import base_viva as bv
from app.services.base_viva import ProductoBase, Veredicto

log = logging.getLogger(__name__)

# Lo que se muestra al toque (lo que ya se sabe que sirve) y los productos de la base que tienen las palabras
# buscadas pero nunca se juzgaron para esta clase (van a la lista del final y, si no tienen veredicto, a la IA).
TOPE_CONOCIDOS = 300
TOPE_DE_BUSCAR = 100
# La puesta al día directa: cuántos productos como mucho, el tope de tiempo, cuántas cadenas a la vez, cuántos
# links por cadena (de a uno, con una pausa entre uno y otro) y cuántas fallas al hilo antes de dejar a un sitio.
TOPE_AL_DIA = 150
PRESUPUESTO_S = 12.0
A_LA_VEZ = 3
TOPE_POR_LINK = 15
PAUSA_LINK_S = 0.3
FALLAS_SEGUIDAS = 3
TIEMPO_POR_PEDIDO_S = 8.0
# Lo que se espera de más por si un pedido se colgó (el hilo deja de pedir solo al llegar al tope).
MARGEN_S = 2.0
# Cuando las cadenas ya terminaron, la lista del final espera a la puesta al día como mucho esto más (velocidad
# primero: con la búsqueda en el caché de un minuto, las cadenas vuelven al toque). Lo que no llegó, con su precio
# guardado y su fecha.
ESPERA_AL_TERMINAR_S = 3.0
# La base vive en memoria; si un día tarda (recién arrancado el servidor), la búsqueda no la espera más que esto.
ESPERA_BASE_S = 3.0
# Fama y Estación Hogar: su página de producto (como el scrapeo de los lunes y el catálogo al día).
POR_PAGINA_PHP = ("Fama", "Estación Hogar")

BASE, NUEVO = "base", "nuevo"
# Lo que vuelve de ir directo a un producto que ya no está (404, otra página, la cadena ya no lo tiene).
MUERTO = "muerto"
POR_QUE_IA = "Valentina en Buscar precios"


# --------------------------------------------------------------------------- lo puro

def id_del_item(it: dict) -> str | None:
    """El id de la base (base_viva.id_de) de un producto como lo ve la pantalla: su cadena y su código, o la huella
    del link si la cadena no da código. None si no hay cómo identificarlo. Pura."""
    cadena = str(it.get("tienda") or "").strip()
    codigo = str(it.get("sku") or "").strip()
    link = str(it.get("url") or "").strip()
    if not codigo and link:
        codigo = bv.codigo_de_link(link)
    return bv.id_de(cadena, codigo) if cadena and codigo else None


def item_del_record(r) -> dict:
    """Un ProductRecord de la búsqueda en vivo, como lo recibe la pantalla (y lo que leen id_del_item,
    marcar_lo_vivo y productos_de_lo_vivo). Pura."""
    return {
        "tienda":          r.tienda,
        "nombre":          r.nombre,
        "precio":          r.precio,
        "precio_lista":    r.precio_lista,
        "sku":             r.sku,
        "barcode":         r.barcode,
        "marca":           r.marca,
        "url":             r.url,
        "sucursal_id":     r.sucursal_id,
        "sucursal_nombre": r.sucursal_nombre,
        "relevancia":      r.relevancia,
        "moneda":          r.moneda,
        "tienda_real":     r.tienda_real,
        # Si se puede comprar hoy («si», «no» o «sin dato»): la pantalla lo dice en cada producto (31/12/2026).
        "disponible":      getattr(r, "disponible", None),
    }


def _iso(valor: datetime | date | None) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, datetime) and valor.tzinfo is None:
        valor = valor.replace(tzinfo=timezone.utc)
    return valor.isoformat()


def item_de_la_base(p: ProductoBase, termino: str = "") -> dict:
    """Un producto de la base como lo recibe la pantalla (los campos de la búsqueda en vivo, más los de la base).
    Sin sucursal: el precio es el de la sucursal de referencia de la cadena, si tiene. Pura."""
    from app.services.scraper.live_search import score_match

    return {
        "tienda": p.cadena,
        "nombre": p.nombre,
        "precio": p.precio,
        "precio_lista": p.precio_lista,
        "sku": None if p.codigo.startswith("u:") else p.codigo,
        "barcode": p.barcode,
        "marca": p.marca,
        "url": p.link or "",
        "sucursal_id": None,
        "sucursal_nombre": None,
        "relevancia": score_match(p.nombre, termino) if termino else 0.0,
        "moneda": p.moneda or "UYU",
        "tienda_real": None,
        "disponible": p.disponible,
        "origen": BASE,
        "precio_visto": _iso(p.visto_en),
        "precio_desde": _iso(p.precio_sin_cambios_desde),
        "id_base": p.id,
    }


def _mismo_precio(a: float | None, moneda_a: str | None, b: float | None, moneda_b: str | None) -> bool:
    return a is not None and b is not None and (moneda_a or "UYU") == (moneda_b or "UYU") and abs(a - b) < 0.005


def marcar_lo_vivo(items: list[dict], existentes: dict[str, ProductoBase], ahora: datetime,
                   conocidos: set[str] | frozenset[str] = frozenset()) -> list[dict]:
    """Los productos de la búsqueda en vivo con lo de la base: «base» si ya estaba confirmado para esta búsqueda
    (su id está en `conocidos`), «nuevo» si no; su precio visto ahora, y desde cuándo no cambia si es el mismo que
    tenía guardado (eso sí, de cualquier producto de la base: `existentes`; la base lleva el precio de la sucursal de
    referencia: en las otras sucursales, solo si coincide). Copias: no cambia `items`. Pura."""
    salida = []
    for it in items:
        pid = id_del_item(it)
        viejo = existentes.get(pid) if pid else None
        desde = None
        if viejo is not None and _mismo_precio(it.get("precio"), it.get("moneda"), viejo.precio, viejo.moneda):
            desde = viejo.precio_sin_cambios_desde or bv.dia_uy(viejo.visto_en)
        salida.append({**it, "origen": BASE if pid in conocidos else NUEVO, "precio_visto": _iso(ahora),
                       "precio_desde": _iso(desde), "id_base": pid,
                       "disponible": it.get("disponible") or bv.SIN_DATO})
    return salida


def con_precio_al_dia(p: ProductoBase, rec, ahora: datetime) -> ProductoBase:
    """El producto de la base con el precio que se leyó recién yendo directo a él (un ProductRecord o algo con sus
    campos). La historia del precio (desde cuándo no cambia) la lleva base_viva.fusionar. Pura."""
    disponible = getattr(rec, "disponible", None)
    nuevo = replace(
        p, precio=getattr(rec, "precio", None), precio_lista=getattr(rec, "precio_lista", None),
        moneda=getattr(rec, "moneda", None) or p.moneda, visto_en=ahora,
        disponible=disponible if disponible in bv.DISPONIBLES else bv.SIN_DATO,
        precio_sin_cambios_desde=None, link_muerto=False,
    )
    return bv.fusionar(p, nuevo)


def _el_de_referencia(registros: list[dict]) -> dict:
    """De las filas de un producto (una por sucursal), la que va a la base: la de la sucursal de referencia de la
    cadena; si no vino, la del precio que más se repite (y entre esas, la más barata). Pura."""
    from app.services.precio_por_sucursal import referencia_de

    ref = referencia_de(registros[0].get("tienda") or "")
    if ref is not None:
        for r in registros:
            if str(r.get("sucursal_id") or "") == ref:
                return r
    veces: dict[tuple, int] = {}
    for r in registros:
        clave = (r.get("precio"), r.get("moneda"))
        veces[clave] = veces.get(clave, 0) + 1
    return min(registros, key=lambda r: (-veces[(r.get("precio"), r.get("moneda"))], r.get("precio") or 0))


def productos_de_lo_vivo(items: list[dict], ahora: datetime, marcas: dict[str, str] | None = None) -> list[ProductoBase]:
    """Un ProductoBase por producto de la búsqueda en vivo (base_viva.desde_record con la fila de referencia), con la
    marca que dijo Valentina si la cadena no la trae. Pura."""
    por_id: dict[str, list[dict]] = {}
    for it in items:
        pid = id_del_item(it)
        if pid and it.get("nombre") and it.get("precio") is not None:
            por_id.setdefault(pid, []).append(it)
    salida = []
    for pid, filas in por_id.items():
        fila = _el_de_referencia(filas)
        campos = {k: fila.get(k) for k in ("tienda", "nombre", "sku", "url", "precio", "precio_lista", "moneda",
                                           "marca", "barcode", "disponible")}
        if not campos["marca"] and marcas and marcas.get(pid):
            campos["marca"] = marcas[pid]
        p = bv.desde_record(SimpleNamespace(raw={}, **campos), visto_en=ahora)
        if p is not None:
            salida.append(p)
    return salida


# --------------------------------------------------------------------------- 1. al empezar

@dataclass
class LoDeLaBase:
    """Lo que la base tenía al empezar una búsqueda."""
    clase: str = ""
    conocidos: list[ProductoBase] = field(default_factory=list)   # sirven para esta clase: se muestran al toque
    candidatos: list[ProductoBase] = field(default_factory=list)  # tienen las palabras; nunca se juzgaron
    contesto: bool = False

    @property
    def todos(self) -> list[ProductoBase]:
        return self.conocidos + self.candidatos


async def al_empezar(termino: str, cadenas: list[str] | None) -> LoDeLaBase:
    """Lo conocido y los candidatos de la base para lo que se busca. Nunca tira: si la base no contesta, nada."""
    clase = bv.clase_de(termino)
    if not clase:
        return LoDeLaBase()

    async def preguntar() -> LoDeLaBase:
        conocidos = [p for p, _v in await bv.conocidos(clase, cadenas)][:TOPE_CONOCIDOS]
        ya = {p.id for p in conocidos}
        por_texto = [p for p in await bv.buscar(termino, cadenas, TOPE_DE_BUSCAR + len(ya)) if p.id not in ya]
        juzgados = await bv.veredictos(clase, [p.id for p in por_texto]) if por_texto else {}
        # Los que ya se juzgaron y no sirven no se vuelven a mirar; los que sirven ya están en conocidos.
        candidatos = [p for p in por_texto if p.id not in juzgados][:TOPE_DE_BUSCAR]
        return LoDeLaBase(clase=clase, conocidos=conocidos, candidatos=candidatos, contesto=True)

    try:
        return await asyncio.wait_for(preguntar(), timeout=ESPERA_BASE_S)
    except Exception as exc:  # noqa: BLE001
        log.warning("buscar_con_la_base: la base no contestó al empezar '%s' — %s", termino, type(exc).__name__)
        return LoDeLaBase(clase=clase)


def evento_de_la_base(lo: LoDeLaBase, termino: str) -> dict:
    """El primer evento de la búsqueda: lo que ya se sabe que sirve, para mostrarlo al toque."""
    return {"base": True, "clase": lo.clase, "items": [item_de_la_base(p, termino) for p in lo.conocidos],
            "poniendo_al_dia": sum(1 for p in lo.todos[:TOPE_AL_DIA] if como_se_pone_al_dia(p))}


# --------------------------------------------------------------------------- 2. poner al día

def como_se_pone_al_dia(p: ProductoBase) -> str | None:
    """«codigo», «link», «pagina» o None (esa cadena no se lee directo: queda con su precio guardado)."""
    from app.services.precio_por_sucursal import referencia_de
    from app.services.scraper import por_codigo
    from app.services.scraper.live_search import DESDE_LA_OFICINA, POR_LINK

    if p.link_muerto or p.cadena in DESDE_LA_OFICINA:
        return None
    if not p.codigo.startswith("u:") and por_codigo.sitio_para(p.cadena, p.codigo, referencia_de(p.cadena)):
        return "codigo"
    if p.link and p.cadena in POR_LINK:
        return "link"
    if p.link and p.cadena in POR_PAGINA_PHP:
        return "pagina"
    return None


def _leer_pagina_php(url: str, tienda: str, timeout: float):
    """La página de un producto de Fama o Estación Hogar: un registro, MUERTO (404, 410 o ya no es la página de un
    producto). Levanta si no contestó."""
    import requests

    from app.services.scraper import live_search as ls
    from app.services.scraper.adapters import ProductRecord

    r = requests.get(url, headers=ls._UA_HEADERS, timeout=timeout)
    if r.status_code in (404, 410):
        return MUERTO
    r.raise_for_status()
    p = ls.producto_php(r.text)
    if not p:
        return MUERTO
    return ProductRecord(tienda=tienda, url=url, nombre=p.get("nombre"), precio=p.get("precio"),
                         precio_lista=p.get("precio_lista"), moneda=p.get("moneda") or "UYU",
                         disponible=p.get("disponible"))


def _el_suyo(registros: list, codigo: str):
    """De lo que muestra el link de un producto, el suyo (app/jobs/catalogo_al_dia.el_suyo)."""
    from app.jobs.catalogo_al_dia import el_suyo

    return el_suyo(registros, codigo)


def poner_al_dia_bloqueante(
    productos: list[ProductoBase],
    hasta: float,
    *,
    consultar: Callable | None = None,
    leer_link: Callable | None = None,
    leer_pagina: Callable | None = None,
    pausa: float = PAUSA_LINK_S,
    reloj: Callable[[], float] = time.monotonic,
) -> dict[str, object]:
    """Lee el precio de ahora de cada producto, yendo directo a él (ver el principio del módulo). Bloqueante: va en
    un hilo. Devuelve {id: ProductRecord | MUERTO}; los que no contestaron, no se pudieron preguntar o no se leen
    directo no están. `consultar`, `leer_link` y `leer_pagina`, para las pruebas."""
    from app.services.precio_por_sucursal import referencia_de
    from app.services.scraper import por_codigo
    from app.services.scraper.adapters import ProductRecord
    from app.services.scraper.live_search import _DATA_DIR
    from app.services.scraper.live_search import leer_link as _leer_link

    consultar = consultar or (lambda sitio, pares: por_codigo.consultar(sitio, pares, _DATA_DIR))
    leer_link = leer_link or _leer_link
    leer_pagina = leer_pagina or _leer_pagina_php

    # Una tarea por sitio de la consulta por código y una por cadena de las que van de a uno.
    por_codigo_sitio: dict[str, list[ProductoBase]] = {}
    de_a_uno: dict[tuple[str, str], list[ProductoBase]] = {}
    for p in productos[:TOPE_AL_DIA]:
        como = como_se_pone_al_dia(p)
        if como == "codigo":
            sitio = por_codigo.sitio_para(p.cadena, p.codigo, referencia_de(p.cadena))
            por_codigo_sitio.setdefault(sitio, []).append(p)
        elif como in ("link", "pagina"):
            de_a_uno.setdefault((como, p.cadena), []).append(p)

    salida: dict[str, object] = {}

    def de_un_sitio(sitio: str, ps: list[ProductoBase]) -> None:
        if reloj() >= hasta:
            return
        pares = {(p.codigo, referencia_de(p.cadena)): p for p in ps}
        try:
            respuesta = consultar(sitio, list(pares))
        except Exception as exc:  # noqa: BLE001
            log.info("buscar_con_la_base: %s no contestó por código (%s)", sitio, type(exc).__name__)
            return
        if reloj() >= hasta:
            return   # llegó tarde: la búsqueda ya siguió con los precios guardados
        for par, valor in respuesta.items():
            p = pares.get(par)
            if p is None:
                continue
            if isinstance(valor, ProductRecord) and valor.precio is not None:
                salida[p.id] = valor
            elif valor is None:
                salida[p.id] = MUERTO   # no está en ninguna sucursal: la cadena ya no lo tiene
            # EN_OTRA_SUCURSAL: está, pero no en la de referencia; queda con su precio guardado.

    def de_una_cadena(como: str, cadena: str, ps: list[ProductoBase]) -> None:
        fallas = 0
        for n, p in enumerate(ps[:TOPE_POR_LINK]):
            if reloj() >= hasta or fallas >= FALLAS_SEGUIDAS:
                return
            if n and pausa:
                time.sleep(pausa)
            try:
                if como == "pagina":
                    valor = leer_pagina(p.link, cadena, min(TIEMPO_POR_PEDIDO_S, max(1.0, hasta - reloj())))
                else:
                    registros = leer_link(cadena, p.link)
                    if registros is None:   # el link no es de esa cadena
                        continue
                    valor = _el_suyo(registros, p.codigo) if registros else None
                    valor = valor if valor is not None else MUERTO
            except Exception as exc:  # noqa: BLE001
                fallas += 1
                log.info("buscar_con_la_base: un producto de %s no contestó (%s)", cadena, type(exc).__name__)
                continue
            fallas = 0
            if reloj() >= hasta:
                return
            if valor == MUERTO or getattr(valor, "precio", None) is not None:
                salida[p.id] = valor

    tareas = [(de_un_sitio, (s, ps)) for s, ps in por_codigo_sitio.items()]
    tareas += [(de_una_cadena, (como, c, ps)) for (como, c), ps in de_a_uno.items()]
    if not tareas:
        return salida
    with ThreadPoolExecutor(max_workers=min(A_LA_VEZ, len(tareas))) as ex:
        for fut in [ex.submit(fn, *args) for fn, args in tareas]:
            fut.result()
    return dict(salida)


@dataclass
class AlDia:
    """Lo que trajo la puesta al día directa."""
    productos: dict[str, ProductoBase] = field(default_factory=dict)   # id → con el precio de ahora
    muertos: set[str] = field(default_factory=set)
    pedidos: int = 0
    segundos: float = 0.0
    a_tiempo: bool = True


async def poner_al_dia(productos: list[ProductoBase], presupuesto: float = PRESUPUESTO_S,
                       leer: Callable | None = None) -> AlDia:
    """La puesta al día directa, en un hilo y con el tope de tiempo. Nunca tira. `leer`, para las pruebas (en vez
    de poner_al_dia_bloqueante)."""
    candidatos = [p for p in productos[:TOPE_AL_DIA] if como_se_pone_al_dia(p)]
    if not candidatos:
        return AlDia()
    t0 = time.monotonic()
    hasta = t0 + presupuesto
    leer = leer or poner_al_dia_bloqueante
    try:
        crudo = await asyncio.wait_for(asyncio.to_thread(leer, candidatos, hasta), timeout=presupuesto + MARGEN_S)
        a_tiempo = True
    except asyncio.TimeoutError:
        crudo, a_tiempo = {}, False
    except Exception as exc:  # noqa: BLE001
        log.warning("buscar_con_la_base: la puesta al día falló — %s", exc)
        crudo, a_tiempo = {}, True
    ahora = bv.ahora()
    por_id = {p.id: p for p in candidatos}
    al_dia = AlDia(pedidos=len(candidatos), segundos=round(time.monotonic() - t0, 2), a_tiempo=a_tiempo)
    for pid, valor in crudo.items():
        if pid not in por_id:
            continue
        if valor == MUERTO:
            al_dia.muertos.add(pid)
        else:
            al_dia.productos[pid] = con_precio_al_dia(por_id[pid], valor, ahora)
    return al_dia


async def esperar_al_dia(tarea: asyncio.Task | None, hasta: float, al_terminar: bool = False) -> AlDia:
    """Lo que trajo la puesta al día, esperándola como mucho hasta `hasta` (reloj del loop) y, `al_terminar` (las
    cadenas ya contestaron), no más de ESPERA_AL_TERMINAR_S. Si no llegó, nada: la búsqueda sigue con los precios
    guardados."""
    if tarea is None:
        return AlDia()
    loop = asyncio.get_running_loop()
    if al_terminar:
        hasta = min(hasta, loop.time() + ESPERA_AL_TERMINAR_S)
    try:
        return await asyncio.wait_for(asyncio.shield(tarea), timeout=max(0.0, hasta - loop.time()))
    except (asyncio.TimeoutError, asyncio.CancelledError):
        return AlDia(a_tiempo=False)
    except Exception as exc:  # noqa: BLE001
        log.warning("buscar_con_la_base: no se pudo esperar la puesta al día — %s", exc)
        return AlDia()


def evento_al_dia(al_dia: AlDia, termino: str) -> dict:
    """Lo que se puso al día, para la pantalla: los precios nuevos y los que ya no están."""
    return {"base_al_dia": True, "items": [item_de_la_base(p, termino) for p in al_dia.productos.values()],
            "muertos": sorted(al_dia.muertos), "segundos": al_dia.segundos}


# --------------------------------------------------------------------------- 3. la IA, solo con lo que no se juzgó

async def filtrar_con_veredictos(termino: str, items: list[dict], db=None, user_id=None,
                                 marcas_conocidas: dict[str, str] | None = None) -> dict:
    """Como precios_ia.filtrar_relevancia_automatica (mismo resultado, mismos índices sobre `items`), pero lo que ya
    tiene veredicto para esta clase (base_viva.veredictos) se resuelve con él, sin preguntarle a la IA: solo lo que
    nunca se juzgó va a Valentina. Lo que revisó vuelve en `veredictos_nuevos` (para guardar) y la marca que dijo
    de cada producto, en `marcas`. Si la IA falla, lo suyo queda sin filtrar (fail-open) y no se guarda nada de eso.

    Además de lo de siempre: `ya_juzgados` (filas resueltas con un veredicto guardado), `a_la_ia` (filas que
    revisó Valentina), `productos_a_la_ia` (productos distintos: lo que paga tokens) y `ya_sirven` (los ids que ya
    tenían guardado que sirven: lo confirmado para esta búsqueda)."""
    from app.services import precios_ia

    clase = bv.clase_de(termino)
    ids = [id_del_item(it) for it in items]
    guardados = await _veredictos_guardados(clase, ids)

    ya = [i for i, pid in enumerate(ids) if pid in guardados]
    falta = [i for i, pid in enumerate(ids) if pid not in guardados]
    mantener = {i for i in ya if guardados[ids[i]].sirve}

    conteo: dict[str, int] = {}
    nombre_de_marca: dict[str, str] = {}

    def contar(marca: str | None, veces: int = 1) -> None:
        if not marca:
            return
        clave = precios_ia._norm_marca(marca)
        nombre_de_marca.setdefault(clave, marca)
        conteo[clave] = conteo.get(clave, 0) + veces

    for i in sorted(mantener):
        contar(items[i].get("marca") or (marcas_conocidas or {}).get(ids[i] or ""))

    fallo_parcial = False
    sin_revisar = 0
    decisiones: dict[tuple[str, str], dict] = {}
    if falta:
        sub = [items[i] for i in falta]
        try:
            filtro = await precios_ia.filtrar_relevancia_automatica(termino, sub, db, user_id, decisiones=decisiones)
            mantener.update(falta[j] for j in filtro["indices_mantener"])
            for marca, veces in (filtro.get("conteo_por_marca") or {}).items():
                contar(marca, veces)
            fallo_parcial = bool(filtro.get("fallo_parcial"))
            # «sin_revisar» lo cuenta el filtro arreglado (H-168, 31/12/2026); uno de antes no lo trae.
            sin_revisar = int(filtro.get("sin_revisar") or 0)
        except Exception as exc:  # noqa: BLE001
            log.error("buscar_con_la_base: falló el filtro de Valentina para '%s' — %s", termino, exc, exc_info=True)
            mantener.update(falta)
            fallo_parcial = True
            sin_revisar = len(falta)
            decisiones = {}

    nuevos: dict[str, Veredicto] = {}
    marcas: dict[str, str] = {}
    for i in falta:
        pid = ids[i]
        d = decisiones.get((items[i].get("tienda"), items[i].get("nombre")))
        if not pid or not clase or not isinstance(d, dict):
            continue   # sin id o sin clase no se puede guardar; sin decisión, Valentina no lo revisó
        nuevos[pid] = Veredicto(producto_id=pid, clase=clase, sirve=bool(d.get("mantener")), por_que=POR_QUE_IA,
                                quien=bv.IA)
        if d.get("marca"):
            marcas[pid] = d["marca"]

    return {
        "indices_mantener": sorted(mantener),
        "conteo_por_marca": {nombre_de_marca[k]: v for k, v in conteo.items()},
        "fallo_parcial": fallo_parcial,
        "sin_revisar": sin_revisar,
        "veredictos_nuevos": list(nuevos.values()),
        "marcas": marcas,
        "ya_juzgados": len(ya),
        "a_la_ia": len(falta),
        "productos_a_la_ia": len({(items[i].get("tienda"), items[i].get("nombre")) for i in falta}),
        "ya_sirven": sorted({pid for pid, v in guardados.items() if v.sirve}),
    }


async def _veredictos_guardados(clase: str, ids) -> dict[str, Veredicto]:
    """Los veredictos guardados para esta clase de esos ids (los None no cuentan). Nunca tira: si la base no
    contesta, ninguno (todo queda como nunca juzgado)."""
    try:
        return (await asyncio.wait_for(bv.veredictos(clase, {i for i in ids if i}), timeout=ESPERA_BASE_S)
                if clase else {})
    except Exception as exc:  # noqa: BLE001
        log.warning("buscar_con_la_base: no se pudieron leer los veredictos de '%s' — %s", clase, type(exc).__name__)
        return {}


# --------------------------------------------------------------------------- 4. al terminar

@dataclass
class _Junta:
    """La lista del final (lo vivo marcado más lo de la base que no vino en vivo) y lo que se leyó para armarla."""
    items: list[dict]
    existentes: dict[str, ProductoBase]
    ids_vivos: set[str]
    ahora: datetime


async def _juntar(termino: str, items_vivos: list[dict], lo: LoDeLaBase, al_dia: AlDia) -> _Junta:
    """Lo vivo con lo de la base (marcar_lo_vivo) y, después, lo de la base que la búsqueda en vivo no trajo, con el
    precio de ahora si se pudo leer y sin los links muertos. El orden de lo vivo no cambia. Nunca tira."""
    ahora = bv.ahora()
    ids_vivos = {id_del_item(it) for it in items_vivos} - {None}
    try:
        existentes = (await asyncio.wait_for(bv.obtener(ids_vivos | {p.id for p in lo.todos}), timeout=ESPERA_BASE_S)
                      if (ids_vivos or lo.todos) else {})
    except Exception as exc:  # noqa: BLE001
        log.warning("buscar_con_la_base: la base no contestó al terminar '%s' — %s", termino, type(exc).__name__)
        existentes = {}

    # «De la base» es solo lo que ya estaba confirmado para esta búsqueda (Ivan, 01/01/2027); lo demás, «nuevo».
    conocidos = {p.id for p in lo.conocidos}
    vivos = marcar_lo_vivo(items_vivos, existentes, ahora, conocidos)
    extras: list[dict] = []
    for p in lo.todos:
        if p.id in ids_vivos or p.id in al_dia.muertos:
            continue
        extras.append({**item_de_la_base(al_dia.productos.get(p.id, p), termino),
                       "origen": BASE if p.id in conocidos else NUEVO})
    return _Junta(vivos + extras, existentes, ids_vivos, ahora)


def _resumen(lo: LoDeLaBase, junta: _Junta, al_dia: AlDia, filtro: dict) -> dict:
    """Lo que hizo la base en una búsqueda (el `base` del final). `guardado` lo pone quien guarda. Pura."""
    return {
        "conocidos": len(lo.conocidos),
        "de_la_base": sum(1 for it in junta.items if it["origen"] == BASE),   # filas ya confirmadas para esta búsqueda
        "nuevos": len(junta.ids_vivos - set(junta.existentes)),               # productos que la base no tenía
        "al_dia": len(al_dia.productos),
        "links_muertos": len(al_dia.muertos),
        "al_dia_segundos": al_dia.segundos,
        "ya_juzgados": filtro.get("ya_juzgados", 0),
        "a_la_ia": filtro.get("a_la_ia", 0),
        "productos_a_la_ia": filtro.get("productos_a_la_ia", 0),
        "guardado": False,
    }


async def _guardar_sin_trabar(termino: str, items_vivos: list[dict], al_dia: AlDia, filtro: dict,
                              ahora: datetime) -> bool:
    """guardar con su tope de tiempo. Nunca tira: si la base no contesta, False y la búsqueda sigue."""
    try:
        await asyncio.wait_for(guardar(items_vivos, al_dia, filtro, ahora), timeout=2 * ESPERA_BASE_S)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("buscar_con_la_base: no se pudo guardar lo de '%s' en la base — %s", termino, type(exc).__name__)
        return False


async def al_terminar(termino: str, items_vivos: list[dict], lo: LoDeLaBase, al_dia: AlDia,
                      db=None, user_id=None) -> tuple[list[dict], dict]:
    """La lista del final y el filtro de Valentina sobre ella: (items, filtro). `filtro` es el de
    filtrar_con_veredictos (los índices, sobre `items`), con `base`: el resumen de lo que hizo la base. Guarda lo
    nuevo en la base. Si algo de la base falla, la búsqueda sigue como antes."""
    junta = await _juntar(termino, items_vivos, lo, al_dia)
    marcas_conocidas = {pid: p.marca for pid, p in junta.existentes.items() if p.marca}
    filtro = await filtrar_con_veredictos(termino, junta.items, db, user_id, marcas_conocidas=marcas_conocidas)
    resumen = _resumen(lo, junta, al_dia, filtro)
    resumen["guardado"] = await _guardar_sin_trabar(termino, items_vivos, al_dia, filtro, junta.ahora)
    filtro["base"] = resumen
    return junta.items, filtro


async def guardar(items_vivos: list[dict], al_dia: AlDia, filtro: dict, ahora: datetime) -> None:
    """Lo que deja la búsqueda en la base: los productos que trajo (nuevos o con el precio de ahora), los que se
    pusieron al día, los links muertos y los veredictos nuevos de Valentina."""
    productos = productos_de_lo_vivo(items_vivos, ahora, filtro.get("marcas"))
    vivos = {p.id for p in productos}
    productos += [p for pid, p in al_dia.productos.items() if pid not in vivos]
    if productos:
        await bv.agregar_o_actualizar(productos)
    for pid in sorted(al_dia.muertos - vivos):
        await bv.marcar_link_muerto(pid)
    if filtro.get("veredictos_nuevos"):
        await bv.guardar_veredictos(filtro["veredictos_nuevos"])


# --------------------------------------------------------------------------- 5. las otras búsquedas en vivo

# Lo que Valentina lee de cada búsqueda en un chat (como antes de la base).
TOPE_PARA_EL_CHAT = 12
# Hasta acá el precio es «de ahora» (como la pantalla: frontend/lib/precios/deLaBase.ts, AHORA_MIN).
AHORA_MIN = 15
_ORDEN_SIRVE = {True: 0, None: 1, False: 2}


@dataclass
class DeUnaVez:
    """Una búsqueda en vivo sin stream, con la base: lo que la base tenía al empezar y su puesta al día, que corre
    mientras se busca en vivo (empezar → terminar_sin_ia)."""
    termino: str
    lo: LoDeLaBase = field(default_factory=LoDeLaBase)
    tarea: asyncio.Task | None = None
    hasta: float = 0.0


async def empezar(termino: str, cadenas: list[str] | None = None) -> DeUnaVez:
    """Lo de la base para lo que se busca (al_empezar; sin `cadenas`, las de siempre: live_search._CADENAS_DEFAULT)
    y su puesta al día, ya andando. Conviene largar la búsqueda en vivo antes: esto espera a la base (poco). Nunca
    tira."""
    from app.services.scraper.live_search import _CADENAS_DEFAULT

    lo = await al_empezar(termino, cadenas or list(_CADENAS_DEFAULT))
    tarea = asyncio.create_task(poner_al_dia(lo.todos)) if lo.todos else None
    return DeUnaVez(termino, lo, tarea, asyncio.get_running_loop().time() + PRESUPUESTO_S)


async def terminar_sin_ia(busqueda: DeUnaVez, items_vivos: list[dict]) -> tuple[list[dict], dict]:
    """La lista del final de una búsqueda de una vez, sin preguntarle nada a la IA: lo vivo más lo de la base que no
    vino (con el precio de ahora si la puesta al día llegó), cada producto con `sirve` (su veredicto guardado para
    esta clase: True, False o None si nunca se juzgó); lo que sirve primero, lo no juzgado después y lo que no sirve
    al final (no se saca nada: cada uno elige). Guarda lo nuevo, los precios puestos al día y los links muertos; no
    hay veredictos nuevos (nadie juzgó). (items, resumen). Nunca tira."""
    al_dia = await esperar_al_dia(busqueda.tarea, busqueda.hasta, al_terminar=True)
    lo = busqueda.lo
    junta = await _juntar(busqueda.termino, items_vivos, lo, al_dia)
    guardados = await _veredictos_guardados(lo.clase or bv.clase_de(busqueda.termino),
                                            [it.get("id_base") for it in junta.items])
    items = []
    for it in junta.items:
        v = guardados.get(it.get("id_base") or "")
        items.append({**it, "sirve": v.sirve if v is not None else None})
    items.sort(key=lambda it: _ORDEN_SIRVE[it["sirve"]])   # estable: dentro de cada grupo, el orden de siempre
    resumen = _resumen(lo, junta, al_dia, {"ya_juzgados": sum(1 for it in items if it["sirve"] is not None)})
    resumen["guardado"] = await _guardar_sin_trabar(busqueda.termino, items_vivos, al_dia, {}, junta.ahora)
    return items, resumen


def precio_de_otro_momento(it: dict, ahora: datetime) -> str | None:
    """«28/12/2026» (el día de Montevideo) si el precio de ese producto no es de ahora (se vio hace más de AHORA_MIN
    minutos: lo guardado que no se pudo poner al día). None si es de ahora o no se sabe. Pura."""
    texto = it.get("precio_visto")
    if not texto:
        return None
    try:
        visto = datetime.fromisoformat(str(texto))
    except ValueError:
        return None
    if visto.tzinfo is None:
        visto = visto.replace(tzinfo=timezone.utc)
    if (ahora - visto).total_seconds() <= AHORA_MIN * 60:
        return None
    dia = bv.dia_uy(visto)
    return dia.strftime("%d/%m/%Y") if dia else None


def para_el_chat(items: list[dict], ahora: datetime | None = None, tope: int = TOPE_PARA_EL_CHAT) -> list[dict]:
    """Lo de terminar_sin_ia como lo lee Valentina en un chat (los campos de siempre: tienda, nombre, precio,
    moneda, marca, sucursal, relevancia): sin lo que ya se juzgó que no sirve; primero lo confirmado (con el precio
    de ahora antes que el guardado) y después lo demás, cada grupo por relevancia; hasta `tope`. Lo confirmado lleva
    `confirmado` y un precio que no es de ahora, `precio_del` (precio_de_otro_momento). Pura."""
    ahora = ahora or bv.ahora()
    filas = []
    for it in items:
        if it.get("sirve") is False or not it.get("nombre") or it.get("precio") is None:
            continue
        fila = {"tienda": it.get("tienda"), "nombre": it.get("nombre"), "precio": it.get("precio"),
                "moneda": it.get("moneda"), "marca": it.get("marca"), "sucursal": it.get("sucursal_nombre"),
                "relevancia": it.get("relevancia") or 0.0}
        if it.get("sirve") is True:
            fila["confirmado"] = True
        del_dia = precio_de_otro_momento(it, ahora)
        if del_dia:
            fila["precio_del"] = del_dia
        filas.append(fila)
    filas.sort(key=lambda f: (not f.get("confirmado"), "precio_del" in f, -f["relevancia"]))
    return filas[:tope]


async def completar(termino: str, items_vivos: list[dict], db=None, user_id=None) -> tuple[list[dict], dict]:
    """Lo que trae una búsqueda en vivo que no empezó con la base: en el chat de Buscar precios, las cadenas que no
    habían contestado y ya andan (la pantalla ya mostró lo que la base tenía de ellas). Como al_terminar sin lo de
    la base: cada producto marcado (con `id_base`, para que la pantalla cambie lo guardado por lo de ahora), «base»
    si ya tenía guardado que sirve, Valentina revisa solo lo que nunca juzgó y lo nuevo y sus veredictos se
    guardan. (items, filtro): `items` en el mismo orden que `items_vivos` y los índices del filtro, sobre ellos."""
    items, filtro = await al_terminar(termino, items_vivos, LoDeLaBase(clase=bv.clase_de(termino)), AlDia(), db,
                                      user_id)
    ya = set(filtro.get("ya_sirven") or ())
    if ya:
        items = [{**it, "origen": BASE} if it.get("id_base") in ya else it for it in items]
    return items, filtro


async def sumar_lo_vivo(items_vivos: list[dict]) -> bool:
    """Lo que trajo una búsqueda en vivo que no juzga por clase («Solo este producto»), sumado a la base: los
    productos nuevos y el precio de ahora de los que ya estaban. Nunca tira."""
    return await _guardar_sin_trabar("(solo este producto)", items_vivos, AlDia(), {}, bv.ahora())
