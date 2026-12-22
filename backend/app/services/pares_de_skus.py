"""
pares_de_skus.py — «Buscar pares de una lista de SKUs» (Ivan, 09/12/2026):
«poner una lista de SKUs de Tienda, buscarlos en nuestro buscador de
productos de Tienda Inglesa, agarrar esa lista y apretar un botón que diga
buscar pares, y que eso nos cree una lista relacionada con los pares desde la
plataforma».

La pantalla (frontend/components/precios/BuscarPares.tsx) manda los SKU de a
UNO por pedido (POST /relacionados/pares): cada uno es su propia transacción,
con el avance en pantalla y «Retomar» si uno falla. «Buscar gemelos» de un
solo SKU ya pide mucho al servidor de producción (512 MB, 0,1 de procesador),
así que nunca se busca más de uno a la vez por pedido. Por cada SKU:

1. Lo que ya se sabe, sin buscar (`pares_conocidos`): los pares confirmados
   de la ficha de cadenas (app/services/fichas.py), con los datos de esa
   publicación que ya tiene alguna lista, y los que la persona ya confirmó en
   otra de sus relacionadas. Se copian: es al instante.
2. Si no se sabe nada, se buscan en vivo los gemelos en todas las cadenas con
   la MISMA búsqueda de «Buscar gemelos» (relacionados.buscar_gemelos) y SIN
   Valentina (Ivan la tiene en pausa por el costo).
3. De lo que trae, por cadena (`elegir`): confirmado solo lo seguro
   (`es_seguro`); lo dudoso, el mejor candidato «para revisar» (`es_dudoso`,
   con los umbrales de la corrida masiva); lo demás, nada. Sin ningún par, el
   producto queda en la lista igual («sin par»), para buscarlo a mano.
4. Se guarda en lote (app/services/carga_de_relaciones.py), como «Cargar
   relaciones (archivo)»: buscar dos veces lo mismo no duplica nada.

Pruebas: tests/test_pares_de_skus.py.
"""
from __future__ import annotations

from collections import Counter

from sqlalchemy import and_, or_, select

from app.models.ficha_cadena import FichaCadena
from app.models.relacion import Relacion
from app.models.watchlist import Watchlist
from app.models.watchlist_item import WatchlistItem
from app.services import fichas, productos_ti
from app.services import relacionados as rel_svc

TOPE_SKUS = 500   # SKUs que se pegan de una vez (la pantalla los manda de a uno)
# El tiempo de cada pedido. La tanda busca con 2 de los 4 turnos de búsqueda
# del servidor (live_search.TANDA_A_LA_VEZ, para no sacárselos a las
# personas): un producto con tres frases son unas 60 búsquedas, y medido el
# 09/12/2026 tardaba de 73 a 182 s (de 62 a 105 s con 4 turnos). Uno con
# frases muy generales («refresco»: cientos de resultados, páginas y páginas
# en FarmaShop y Botiga), con una persona buscando a la vez, se pasaba de
# 240 s y se cortaba entero (504), sin guardar nada. Ahora la búsqueda en una
# cadena que no empezó a los TOPE_BUSQUEDA_SEG no empieza y esa cadena queda
# como «no contestó» (relacionados.como_tanda): se guarda lo que sí contestó
# y la pantalla lo cuenta. TOPE_PEDIDO_SEG es el respaldo del pedido entero:
# lo que empezó a tiempo tiene sus 40 s (relacionados.TOPE_SEGUNDOS), después
# vienen las fotos y guardar. Los dos, en el reloj de la tanda: mientras
# busca una persona la tanda está a un lado y su tiempo no corre
# (relacionados.reloj_de_tanda). Un tope corto corta y lo cortado sigue
# andando y ocupando los turnos del siguiente (con 55 s, de 7 a 26 hilos en
# cinco seguidos).
TOPE_BUSQUEDA_SEG = 200
TOPE_PEDIDO_SEG = 300

# Confirmado sin Valentina: desde acá, como «Relacionar con Tienda» sin ella
# (relacionados.SUGERIDO_SIN_IA).
CONFIRMADO_DESDE = rel_svc.SUGERIDO_SIN_IA
# «Para revisar»: los mismos umbrales de la corrida masiva para mandarle un
# candidato a Valentina (scripts/cruce_masivo.py; la prueba controla que sean
# iguales). Con 70 o más y el nombre parecido, o con el mismo código aunque
# el tamaño o la marca bajen el puntaje (el código dice que puede ser).
DUDOSO_DESDE = 70
DUDOSO_CON_CODIGO_DESDE = 45
NOMBRE_MINIMO = 60

# Cómo quedó un par en otra lista, si está confirmado (fichas.RANGO, 2 o
# más): por el código, por Valentina, por la huella de la foto o por la
# ficha. «a_mano» no alcanza solo: un parecido de «Mi surtido» entra así y no
# es el mismo producto (si lo eligió una persona, igual está en la ficha).
CONFIRMADOS_EN_LISTA = frozenset({"codigo", "ia", "foto", "ficha"})
# Para el resumen: lo que todavía tiene que mirar una persona.
SIN_CONFIRMAR = frozenset({"revisar", "parecido"})


def ordenar_skus(skus: list[str]) -> list[str]:
    """Los SKU como los guarda el catálogo («034888» es el 34888), sin
    vacíos ni repetidos, en el orden en que vinieron."""
    vistos: dict[str, None] = {}
    for s in skus:
        n = productos_ti.normalizar_sku(str(s or ""))
        if n:
            vistos.setdefault(n, None)
    return list(vistos)


# ── Qué se confirma y qué queda para revisar ─────────────────────────────────

def es_seguro(c: dict, ti_nombre: str) -> bool:
    """Si un candidato de «Buscar gemelos» se puede confirmar sin que lo mire
    nadie: el mismo código de barras (o lo encontró la cadena buscando ese
    código), el mismo tamaño (si el de Tienda dice uno, el otro tiene que
    decir el mismo), la misma marca, la misma variante (sabor, color, «zero»,
    «retornable»…), nada que se contradiga ni que le falte, y 85 % o más.
    Ivan (03/12/2026): «el código de barras NUNCA decide solo»; acá decide
    junto con todo lo demás."""
    d = c.get("detalle") or {}
    tamano = d.get("tamano")
    return (
        d.get("codigo") is True
        and (tamano is True or (tamano is None and not rel_svc.tamanos(ti_nombre)))
        and d.get("marca") is True
        and d.get("variante") is True
        and d.get("color") is not False
        and not d.get("choca")
        and not d.get("faltan")
        and (c.get("coincidencia") or 0) >= CONFIRMADO_DESDE
    )


def es_dudoso(c: dict) -> bool:
    """Si vale la pena que una persona lo mire («para revisar»): los
    candidatos que la corrida masiva le manda a Valentina
    (cruce_masivo.clasificar), menos uno que acá no filtra nadie antes de la
    persona (probado con las cadenas en vivo el 09/12/2026): sin el mismo
    código, el que no dice la marca de Tienda («BOTICA Yerba Mate Clásica»
    para la Yerba Canarias). Al que le falta una palabra que distingue al
    producto sí se lo propone: a veces es otro («Obleas Salvaje» para las
    Bridge), pero muchas veces la cadena no la escribe (el detergente NEVEX
    «Hurra» en Disco, Devoto y Géant), y sacar uno de más es un toque."""
    d = c.get("detalle") or {}
    total = c.get("coincidencia") or 0
    if d.get("codigo") is True:
        return total >= DUDOSO_CON_CODIGO_DESDE
    return total >= DUDOSO_DESDE and (d.get("nombre") or 0) >= NOMBRE_MINIMO and d.get("marca") is True


def _de_la_ficha(c: dict) -> bool:
    return fichas.RANGO.get(c.get("ficha"), 0) >= fichas.CONFIRMADA_DESDE


def publicacion(c: dict, como: str) -> dict:
    """Un producto de otra cadena como lo recibe la carga (los campos de
    routes/relacionados.Elegido), con cómo quedó."""
    return {
        "tienda": c["tienda"], "nombre": c.get("nombre"), "precio": c.get("precio"),
        "precio_lista": c.get("precio_lista"), "moneda": c.get("moneda") or "UYU", "sku": c.get("sku"),
        "barcode": c.get("barcode"), "marca": c.get("marca"), "url": c.get("url"),
        "sucursal_id": c.get("sucursal_id"), "sucursal_nombre": c.get("sucursal_nombre"),
        "termino": c.get("termino"), "imagen": c.get("imagen"), "foto": c.get("foto"), "como": como,
    }


def elegir(candidatos: list[dict], ti_nombre: str, *, codigo_unico: bool = True) -> list[dict]:
    """De los candidatos de «Buscar gemelos» (relacionados.buscar_gemelos, sin
    Valentina), uno por cadena: el que dice la ficha; si no, el más seguro
    (confirmado, «codigo»); si no, el mejor de los dudosos («revisar»); si no
    hay, ninguno. Si el código de barras de Tienda lo comparten dos productos
    de Tienda (`codigo_unico` falso), el código no confirma nada."""
    por_tienda: dict[str, list[dict]] = {}
    for c in candidatos:
        if c.get("tienda") and c.get("nombre") and c.get("url"):
            por_tienda.setdefault(c["tienda"], []).append(c)
    salida = []
    for lista in por_tienda.values():
        ficha = [c for c in lista if _de_la_ficha(c)]
        seguros = [c for c in lista if codigo_unico and es_seguro(c, ti_nombre)]
        if ficha:
            salida.append(publicacion(ficha[0], "ficha"))
        elif seguros:
            salida.append(publicacion(max(seguros, key=lambda c: (c["coincidencia"], rel_svc.parecido_del_nombre(c))),
                                      "codigo"))
        else:
            dudosos = [c for c in lista if es_dudoso(c)]
            if dudosos:
                mejor = max(dudosos, key=lambda c: (c["coincidencia"], (c.get("detalle") or {}).get("codigo") is True,
                                                    rel_svc.parecido_del_nombre(c)))
                salida.append(publicacion(mejor, "revisar"))
    return salida


def contar(comos: list[str | None]) -> dict:
    """Para el resumen: cuántos pares quedaron confirmados y cuántos para
    revisar, y si el producto quedó sin par."""
    revisar = sum(1 for c in comos if c in SIN_CONFIRMAR)
    return {"confirmados": len(comos) - revisar, "revisar": revisar, "sin_par": not comos}


_codigos: tuple[int, float, Counter] | None = None


def veces_del_codigo(cat: productos_ti.Catalogo, gtin: str | None) -> int:
    """En cuántos productos de Tienda está ese código de barras (los combos
    pueden repetir el de un producto). Se cuenta una vez por catálogo."""
    global _codigos
    if not gtin:
        return 0
    if not (_codigos and _codigos[0] == id(cat) and _codigos[1] == cat.cargado_en):
        _codigos = (id(cat), cat.cargado_en, Counter(p.gtin for p in cat.productos if p.gtin))
    return _codigos[2].get(gtin, 0)


# ── Lo que ya se sabe ────────────────────────────────────────────────────────

async def ficha_de(db, ti_sku: str) -> list[FichaCadena]:
    return list((await db.execute(select(FichaCadena).where(FichaCadena.ti_sku == ti_sku))).scalars().all())


async def lo_que_ya_tiene(db, lista_id: int, ti_sku: str) -> tuple[int, list[str | None]] | None:
    """Si la lista ya tiene ese producto de Tienda: su relación y cómo quedó
    cada uno de sus pares. None si no lo tiene."""
    rel_id = (await db.execute(
        select(Relacion.id).where(Relacion.watchlist_id == lista_id, Relacion.ti_sku == ti_sku)
    )).scalar_one_or_none()
    if rel_id is None:
        return None
    comos = (await db.execute(select(WatchlistItem.como).where(WatchlistItem.relacion_id == rel_id))).scalars().all()
    return rel_id, list(comos)


def _como_item(it: WatchlistItem, como: str) -> dict:
    """Un producto de otra lista, para copiarlo con su precio, su sucursal y
    su foto (cómo lo encuentra el chequeo diario: su término)."""
    return {
        "tienda": it.tienda, "nombre": it.nombre, "precio": it.precio_actual, "precio_lista": it.precio_lista,
        "moneda": it.moneda or "UYU", "sku": it.sku, "barcode": it.barcode, "url": it.url,
        "sucursal_id": it.sucursal_id, "sucursal_nombre": it.sucursal_nombre, "termino": it.termino_busqueda,
        "imagen": it.imagen, "foto": {True: "distinta", False: "igual"}.get(it.foto_distinta), "como": como,
    }


async def pares_conocidos(db, *, user_id: int, ti_sku: str, lista_id: int | None, referencias: dict | None,
                          ficha: list[FichaCadena]) -> list[dict]:
    """Los pares de `ti_sku` que ya están confirmados, uno por cadena, listos
    para copiar sin buscar:

    - Los de la ficha (`ficha`, las filas de ese SKU) que están confirmados:
      la publicación con los datos que ya tiene alguna lista activa (precio,
      sucursal, foto, cómo la sigue el chequeo diario). Quedan «ficha».
    - Los que la persona confirmó en otra de sus relacionadas activas, en las
      cadenas donde la ficha no dice nada: quedan como estaban (CONFIRMADOS_
      EN_LISTA).

    Solo los que están en la sucursal de referencia de la lista de destino
    (`referencias`): así no hay que pedir ningún precio. Si de una cadena hay
    varios, primero el de la persona y el chequeado más hace poco."""
    from app.services import precio_por_sucursal as pps

    confirmadas = {f.grupo: f for f in ficha if fichas.RANGO.get(f.como, 0) >= fichas.CONFIRMADA_DESDE}
    activa = Watchlist.estado == "activa"
    elegidos: dict[str, tuple[tuple, dict]] = {}   # tienda → (orden, publicación)

    def considerar(it: WatchlistItem, como: str, propio: bool) -> None:
        ref = pps.referencia_de(it.tienda, referencias)
        if ref is not None and str(it.sucursal_id or "") != ref:
            return
        if not (it.nombre and rel_svc._es_link_web(it.url)):
            return
        cuando = it.ultimo_chequeo.timestamp() if it.ultimo_chequeo else 0.0
        orden = (propio, cuando, it.id)
        if it.tienda not in elegidos or orden > elegidos[it.tienda][0]:
            elegidos[it.tienda] = (orden, _como_item(it, como))

    propios = select(WatchlistItem).join(Relacion, Relacion.id == WatchlistItem.relacion_id).join(
        Watchlist, Watchlist.id == Relacion.watchlist_id
    ).where(Watchlist.user_id == user_id, Watchlist.tipo == "relacionada", activa, Relacion.ti_sku == ti_sku)
    if lista_id is not None:
        propios = propios.where(Watchlist.id != lista_id)
    for it in (await db.execute(propios)).scalars().all():
        f = confirmadas.get(fichas.grupo_de(it.tienda))
        if f is not None:
            if str(it.sku or "") == f.codigo:
                considerar(it, "ficha", True)
        elif it.como in CONFIRMADOS_EN_LISTA:
            considerar(it, it.como, True)

    if confirmadas:
        de_la_ficha = select(WatchlistItem).join(Watchlist, Watchlist.id == WatchlistItem.watchlist_id).where(
            activa,
            or_(*(and_(WatchlistItem.tienda.in_(fichas.tiendas_de(g)), WatchlistItem.sku == f.codigo)
                  for g, f in confirmadas.items())),
        )
        for it in (await db.execute(de_la_ficha)).scalars().all():
            considerar(it, "ficha", False)
    return [p for _, p in sorted(elegidos.values(), key=lambda op: op[1]["tienda"])]
