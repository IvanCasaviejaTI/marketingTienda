"""Las listas de monitoreo con la base viva de productos de la competencia (app/services/base_viva.py).

Ivan (31/12/2026): «quiero una plataforma viva e interconectada»: lo que produce una herramienta alimenta a las
otras. El chequeo de precios de las listas (watchlist_service: el de cada mañana y «Actualizar ahora» de una
relación) usa la base y la alimenta:

1. **Usa la base** (pistas_de): antes de buscar, la API mira en la base los productos de los ítems que irían a la
   búsqueda de su cadena (los que la consulta por código en lote no cubre: scraper/por_codigo.py). Si la base tiene
   ese producto (la misma cadena y el mismo código; un ítem viejo sin código, por su link o por su nombre, entre lo
   que la base dio por equivalente a su SKU de Tienda y lo que encuentra por texto) con un link que anda, el chequeo
   va directo a él en vez de buscar: el link en Fenicio, Cover Company y Sodimac (live_search.leer_link) y la página
   del producto en Fama y Estación Hogar (como el scrapeo de los lunes). A un ítem sin código de una cadena que se
   consulta por código le da el código de la base, y va en lote. Lo directo va a la vez que el lote, las cadenas en
   paralelo (de a A_LA_VEZ: watchlist_service.leer_con_la_base) y con la misma cortesía que el catálogo al día
   (app/jobs/catalogo_al_dia.py): de a un pedido por sitio, PAUSA_LINK entre uno y otro, y si el sitio no contesta
   FALLAS_SEGUIDAS veces al hilo, se deja de ir directo. Si la base no tiene nada, el link ya no lleva al producto o
   el sitio no contesta, el chequeo sigue como antes (el link del ítem y la búsqueda).
2. **Alimenta la base** (Lectura y alimentar): cada precio que lee el chequeo pone al día su producto en la base
   (agregar_o_actualizar: precio, cuándo se vio, si se puede comprar y, si lo leyó en la cadena, el link), y lo que
   no tenía se suma. Solo el precio que vale para la base: en las cadenas con sucursales, el de la sucursal de
   referencia (precio_por_sucursal.REFERENCIA_POR_DEFECTO, la misma de la semilla de los lunes). Un link que ya no
   lleva al producto, o un código que la cadena ya no tiene, se marca (marcar_link_muerto).

Las tandas del chequeo de la mañana corren en un proceso aparte (app/core/aparte.py) que no carga la base (serían
unos 175 MB y bajarla del Drive en cada tanda): la API, que la tiene en memoria, le pasa las pistas en la entrada
(pistas_a_json) y la tanda le devuelve lo que leyó (Lectura.a_dict), que la API guarda en la base (alimentar).

Con BASE_VIVA=0 (base_viva.encendida) nada de esto corre: ni pistas, ni lo leído, ni la base; el chequeo es el de
antes. Nada de esto frena ni rompe un chequeo: si la base no contesta a tiempo, sin pistas y sin guardar.
"""
from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from types import SimpleNamespace
from typing import Iterable

from app.services import base_viva as bv
from app.services.base_viva import ProductoBase

log = logging.getLogger(__name__)

# Cómo va el chequeo directo a un producto de la base: su link (live_search.leer_link), su página (Fama y Estación
# Hogar) o su código, en lote (un ítem sin código). MUERTO_EN_LA_BASE: la base sabe que el link del ítem ya no anda
# y el chequeo no lo vuelve a leer antes de buscar.
LINK, PAGINA, CODIGO, MUERTO_EN_LA_BASE = "link", "pagina", "codigo", "muerto_en_la_base"
# Lo que vuelve de ir directo a un link que ya no lleva al producto (404, otra página, ninguno es el suyo), y de
# un sitio que no contestó.
MUERTO, FALLO = "muerto", "fallo"
# Cuántas cadenas a la vez van directo (cada una, de a un pedido: Cortesia).
A_LA_VEZ = 4
# Fama y Estación Hogar: la página del producto (catalogo_competencia.POR_PAGINA_PHP).
POR_PAGINA_PHP = ("Fama", "Estación Hogar")
# Lo que la API espera a la base por tanda, para las pistas y para guardar lo leído (vive en memoria: es mucho).
TOPE_PISTAS_S = 5.0
TOPE_ALIMENTAR_S = 10.0
# Los productos que mira la base por el nombre de un ítem sin código.
TOPE_POR_NOMBRE = 10


# --------------------------------------------------------------------------- la pista

@dataclass(frozen=True, slots=True)
class Pista:
    """Lo que la base sabe del producto de un ítem: su id en la base, su código, su link y cómo ir directo."""
    id_base: str
    codigo: str
    link: str | None
    como: str

    def a_json(self) -> list:
        return [self.id_base, self.codigo, self.link, self.como]

    @classmethod
    def de_json(cls, valor) -> "Pista | None":
        if not isinstance(valor, (list, tuple)) or len(valor) != 4:
            return None
        id_base, codigo, link, como = valor
        if como not in (LINK, PAGINA, CODIGO, MUERTO_EN_LA_BASE) or not id_base or not codigo:
            return None
        return cls(str(id_base), str(codigo), str(link) if link else None, como)


def pistas_a_json(pistas: dict[int, Pista]) -> dict[str, list]:
    """Para la entrada del proceso aparte. Pura."""
    return {str(i): p.a_json() for i, p in pistas.items()}


def pistas_de_json(datos) -> dict[int, Pista]:
    """Lo de pistas_a_json, de vuelta. Lo que no se entiende, afuera. Pura."""
    salida: dict[int, Pista] = {}
    for clave, valor in (datos or {}).items() if isinstance(datos, dict) else ():
        pista = Pista.de_json(valor)
        if pista is not None and str(clave).isdigit():
            salida[int(clave)] = pista
    return salida


# --------------------------------------------------------------------------- lo puro

def fila_de(item, ti_sku: str | None = None) -> dict:
    """Lo que hace falta de un ítem para buscarle una pista (un WatchlistItem o una fila de la base de datos)."""
    return {"id": item.id, "tienda": item.tienda, "sku": getattr(item, "sku", None), "url": getattr(item, "url", None),
            "nombre": getattr(item, "nombre", None), "sucursal_id": getattr(item, "sucursal_id", None),
            "ti_sku": ti_sku}


def mismo_link(a: str | None, b: str | None) -> bool:
    """Si dos links son el mismo (sin espacios ni la barra del final). Pura."""
    return bool(a) and bool(b) and a.strip().rstrip("/") == b.strip().rstrip("/")


def como_se_lee(tienda: str) -> str | None:
    """LINK, PAGINA o None: cómo se va directo a un producto de esa cadena sin buscarlo."""
    from app.services.scraper.live_search import POR_LINK  # noqa: PLC0415

    if tienda in POR_LINK:
        return LINK
    if tienda in POR_PAGINA_PHP:
        return PAGINA
    return None


def puede_usar_la_base(f: dict) -> bool:
    """Si la base le puede ahorrar la búsqueda a ese ítem: no va en lote por su código y su cadena se lee directo
    (o no tiene código y su cadena se consulta por código). Las cadenas que no dejan entrar al servidor, nunca."""
    from app.services.catalogo_competencia import POR_CODIGO  # noqa: PLC0415
    from app.services.scraper import por_codigo  # noqa: PLC0415
    from app.services.scraper.live_search import DESDE_LA_OFICINA  # noqa: PLC0415

    tienda = f.get("tienda") or ""
    if not tienda or tienda in DESDE_LA_OFICINA or por_codigo.sitio_para(tienda, f.get("sku"), f.get("sucursal_id")):
        return False
    return bool(como_se_lee(tienda)) or (not f.get("sku") and tienda in POR_CODIGO)


def ids_de(f: dict) -> list[str]:
    """Los ids que puede tener en la base el producto de un ítem: el de su código o, sin código, el de su link
    (base_viva.codigo_de_link, como guarda la base lo que la cadena no numera). Pura."""
    tienda = (f.get("tienda") or "").strip()
    codigo = str(f.get("sku") or "").strip()
    link = (f.get("url") or "").strip()
    if codigo:
        return [bv.id_de(tienda, codigo)]
    return [bv.id_de(tienda, bv.codigo_de_link(link))] if link else []


def elegir_por_nombre(f: dict, productos: Iterable[ProductoBase]) -> ProductoBase | None:
    """De los productos de la base de la cadena del ítem, el suyo: el del mismo link o, si no, el único que se llama
    igual (base_viva.clase_de). Los de link muerto, no. Pura."""
    de_la_cadena = [p for p in productos if p.cadena == f.get("tienda") and not p.link_muerto]
    for p in de_la_cadena:
        if mismo_link(p.link, f.get("url")):
            return p
    clase = bv.clase_de(f.get("nombre"))
    mismos = {p.codigo: p for p in de_la_cadena if clase and bv.clase_de(p.nombre) == clase}
    return next(iter(mismos.values())) if len(mismos) == 1 else None


def pista_para(f: dict, p: ProductoBase) -> Pista | None:
    """La pista que le sirve a ese ítem con ese producto de la base, o None si no cambia nada. Pura (salvo la
    consulta de por_codigo.sitio_para, que no sale a internet)."""
    from app.services.scraper import por_codigo  # noqa: PLC0415

    como = como_se_lee(f.get("tienda") or "")
    if p.link_muerto:
        # Sirve solo para no leer primero el link del ítem (chequear_item lo hace si tiene código) si es ese.
        if como == LINK and f.get("sku") and mismo_link(p.link, f.get("url")):
            return Pista(p.id, p.codigo, p.link, MUERTO_EN_LA_BASE)
        return None
    if como and p.link:
        return Pista(p.id, p.codigo, p.link, como)
    if (not f.get("sku") and not p.codigo.startswith("u:")
            and por_codigo.sitio_para(f.get("tienda") or "", p.codigo, f.get("sucursal_id"))):
        return Pista(p.id, p.codigo, p.link, CODIGO)
    return None


# --------------------------------------------------------------------------- 1. usar la base

async def _por_nombre(f: dict, confirmados: dict[str, list[ProductoBase]]) -> ProductoBase | None:
    """El producto de la base de un ítem viejo sin código (los de Fenicio de antes del 07/12/2026): entre lo que la
    base dio por equivalente a su SKU de Tienda (confirmados_para) y lo que encuentra con su nombre (buscar), el del
    mismo link o el único del mismo nombre. `confirmados`, lo ya pedido por SKU en este chequeo."""
    candidatos: list[ProductoBase] = []
    if f.get("ti_sku"):
        if f["ti_sku"] not in confirmados:
            confirmados[f["ti_sku"]] = [q for q, _v in await bv.confirmados_para(f["ti_sku"])]
        candidatos += confirmados[f["ti_sku"]]
    candidatos += await bv.buscar(f["nombre"], [f["tienda"]], TOPE_POR_NOMBRE)
    return elegir_por_nombre(f, candidatos)


async def pistas_de(filas: list[dict], tope_s: float = TOPE_PISTAS_S) -> dict[int, Pista]:
    """Las pistas de la base para esos ítems (fila_de): {id del ítem: Pista}, solo los que la base les ahorra algo.
    Primero los de código (un pedido a la memoria para todos) y después, mientras quede tiempo, los viejos sin
    código por su nombre (buscar por texto es lo más caro). Con BASE_VIVA=0, nada. Nunca tira ni espera más que
    `tope_s`: lo que no llegó, sin pista (el chequeo de antes)."""
    if not bv.encendida():
        return {}
    usables = [f for f in filas if puede_usar_la_base(f)]
    if not usables:
        return {}
    hasta = time.monotonic() + tope_s
    try:
        productos = await asyncio.wait_for(bv.obtener({i for f in usables for i in ids_de(f)}), timeout=tope_s)
    except Exception as exc:  # noqa: BLE001
        log.warning("listas_con_la_base: la base no dio las pistas (%s); el chequeo sigue como antes",
                    type(exc).__name__)
        return {}
    salida: dict[int, Pista] = {}
    sin_codigo: list[dict] = []
    for f in usables:
        p = next((productos[i] for i in ids_de(f) if i in productos), None)
        if p is None:
            if not f.get("sku") and f.get("nombre"):
                sin_codigo.append(f)
            continue
        pista = pista_para(f, p)
        if pista is not None:
            salida[int(f["id"])] = pista
    confirmados: dict[str, list[ProductoBase]] = {}
    for n, f in enumerate(sin_codigo):
        queda = hasta - time.monotonic()
        try:
            if queda <= 0:
                raise asyncio.TimeoutError
            p = await asyncio.wait_for(_por_nombre(f, confirmados), timeout=queda)
        except Exception as exc:  # noqa: BLE001
            log.info("listas_con_la_base: %d ítem(s) sin código quedaron sin buscar en la base (%s)",
                     len(sin_codigo) - n, type(exc).__name__)
            break
        pista = pista_para(f, p) if p is not None else None
        if pista is not None:
            salida[int(f["id"])] = pista
    return salida


def el_de_la_pista(registros: list, pista: Pista, item):
    """De lo que muestra el link de un producto, el suyo: el del código de la base, el del código del ítem, el único
    con el nombre del ítem, o (el link es el del producto) uno solo o varios con el mismo precio. None si ninguno.
    Pura."""
    from app.jobs.catalogo_al_dia import el_suyo  # noqa: PLC0415

    for codigo in (pista.codigo, getattr(item, "sku", None)):
        for r in registros:
            if codigo and str(r.sku or "") == str(codigo):
                return r
    nombre = " ".join(str(getattr(item, "nombre", "") or "").lower().split())
    mismos = [r for r in registros if nombre and " ".join(str(r.nombre or "").lower().split()) == nombre]
    if mismos and len({r.sku for r in mismos}) == 1:
        return mismos[0]
    return el_suyo(registros, pista.codigo)


def leer_directo(item, pista: Pista):
    """Va directo al producto de la base (bloqueante: va en un hilo). Devuelve el ProductRecord (con su precio, o sin
    precio si la cadena no lo muestra) o MUERTO (el link ya no lleva al producto); None si esa cadena no se lee así.
    Levanta si el sitio no contestó."""
    from app.services.scraper import live_search as ls  # noqa: PLC0415
    from app.services.scraper.adapters import ProductRecord  # noqa: PLC0415

    if not pista.link:
        return None
    if pista.como == PAGINA:
        from app.jobs.catalogo_al_dia import _pagina_php  # noqa: PLC0415
        from app.services.catalogo_competencia import NO_APARECE  # noqa: PLC0415

        p = _pagina_php(pista.link)
        if p == NO_APARECE:
            return MUERTO
        codigo = str(p.get("sku") or "")
        if codigo and codigo not in (pista.codigo, str(getattr(item, "sku", None) or "")):
            return MUERTO   # el link lleva a otro producto
        return ProductRecord(tienda=item.tienda, url=pista.link, nombre=p.get("nombre") or item.nombre,
                             precio=p.get("precio"), precio_lista=p.get("precio_lista"),
                             moneda=p.get("moneda") or "UYU", sku=codigo or pista.codigo, marca=p.get("marca"),
                             disponible=p.get("disponible"))
    if pista.como != LINK:
        return None
    registros = ls.leer_link(item.tienda, pista.link)
    if registros is None:   # el link no es de esa cadena
        return None
    suyo = el_de_la_pista(registros, pista, item) if registros else None
    return suyo if suyo is not None else MUERTO


class Cortesia:
    """La cortesía con cada sitio al ir directo (la misma del catálogo al día, app/jobs/catalogo_al_dia.py): de a un
    pedido por vez, PAUSA_LINK entre uno y otro, y si no contesta FALLAS_SEGUIDAS veces al hilo, se deja de ir
    directo (el chequeo sigue como antes). Una por chequeo (por tanda o por «Actualizar ahora»)."""

    def __init__(self, pausa: float | None = None, fallas_seguidas: int | None = None,
                 reloj=time.monotonic):
        from app.jobs import catalogo_al_dia as cad  # noqa: PLC0415

        self.pausa = cad.PAUSA_LINK if pausa is None else pausa
        self.fallas_seguidas = cad.FALLAS_SEGUIDAS if fallas_seguidas is None else fallas_seguidas
        self.reloj = reloj
        self._candados: dict[str, asyncio.Lock] = {}
        self._ultimo: dict[str, float] = {}
        self._fallas: dict[str, int] = {}

    def puede(self, sitio: str) -> bool:
        return self._fallas.get(sitio, 0) < self.fallas_seguidas

    @asynccontextmanager
    async def turno(self, sitio: str):
        candado = self._candados.setdefault(sitio, asyncio.Lock())
        async with candado:
            falta = self._ultimo.get(sitio, float("-inf")) + self.pausa - self.reloj()
            if falta > 0:
                await asyncio.sleep(falta)
            try:
                yield
            finally:
                self._ultimo[sitio] = self.reloj()

    def anduvo(self, sitio: str) -> None:
        self._fallas[sitio] = 0

    def fallo(self, sitio: str) -> None:
        self._fallas[sitio] = self._fallas.get(sitio, 0) + 1
        if self._fallas[sitio] == self.fallas_seguidas:
            log.warning("listas_con_la_base: %s no contesta: se deja de ir directo (sigue la búsqueda)", sitio)


# --------------------------------------------------------------------------- 2. alimentar la base

def es_de_referencia(tienda: str, sucursal_id: str | None) -> bool:
    """Si el precio de un ítem es el que guarda la base: en las cadenas con sucursales, el de la sucursal de
    referencia; en las de un solo precio, el del ítem sin sucursal. Pura."""
    from app.services.precio_por_sucursal import referencia_de  # noqa: PLC0415

    return str(sucursal_id or "") == (referencia_de(tienda) or "")


@dataclass
class Lectura:
    """Lo que leyó un chequeo, para la base: los productos con su precio (por id de la base), los links que ya no
    llevan al producto y cuántos se leyeron yendo directo con una pista."""
    productos: dict[str, dict] = field(default_factory=dict)
    muertos: dict[str, str | None] = field(default_factory=dict)
    directos: int = 0

    def leido(self, item, encontrado, en_la_cadena: bool) -> None:
        """El precio que se leyó para un ítem. `en_la_cadena`: el link y el nombre vienen de la cadena (la búsqueda,
        el link o la página) y no del ítem (el lote de Ta-Ta y El Dorado no los manda)."""
        from app.services.scraper.adapters import ProductRecord  # noqa: PLC0415

        if not isinstance(encontrado, ProductRecord) or encontrado.precio is None:
            return
        if not es_de_referencia(item.tienda, getattr(item, "sucursal_id", None)):
            return
        fila = {
            "tienda": item.tienda, "sku": str(encontrado.sku or getattr(item, "sku", None) or "").strip() or None,
            "url": encontrado.url or getattr(item, "url", None), "nombre": encontrado.nombre or item.nombre,
            "precio": encontrado.precio, "precio_lista": encontrado.precio_lista, "moneda": encontrado.moneda,
            "marca": encontrado.marca, "barcode": encontrado.barcode, "disponible": encontrado.disponible,
            "precio_desde": encontrado.precio_desde, "visto": bv.ahora().isoformat(), "en_la_cadena": en_la_cadena,
        }
        # El id como lo arma base_viva.desde_record: el código o, sin código, la huella del link.
        codigo = fila["sku"] or (bv.codigo_de_link(fila["url"]) if fila["url"] else None)
        if item.tienda and codigo and fila["nombre"]:
            self.productos[bv.id_de(item.tienda, codigo)] = {k: v for k, v in fila.items() if v is not None}

    def no_esta(self, item, codigo: str | None = None) -> None:
        """La consulta por código dice que la cadena ya no tiene ese código (en ninguna sucursal)."""
        codigo = str(codigo or getattr(item, "sku", None) or "").strip()
        if codigo:
            self.muertos[bv.id_de(item.tienda, codigo)] = None

    def muerto(self, id_base: str, link: str | None) -> None:
        """Ese link del producto de la base ya no lleva a él."""
        self.muertos[id_base] = link

    def a_dict(self) -> dict:
        """Para el resultado de la tanda (JSON). Lo que se leyó con precio no va como muerto (apareció en otro
        link)."""
        return {"para_la_base": list(self.productos.values()),
                "muertos": [[i, link] for i, link in self.muertos.items() if i not in self.productos],
                "por_la_base": self.directos}


def producto_de_fila(fila: dict) -> ProductoBase | None:
    """El ProductoBase de una fila de Lectura. Pura."""
    try:
        visto = datetime.fromisoformat(fila["visto"]) if fila.get("visto") else None
    except (TypeError, ValueError):
        visto = None
    campos = {k: fila.get(k) for k in ("tienda", "sku", "url", "nombre", "precio", "precio_lista", "moneda", "marca",
                                       "barcode", "disponible", "precio_desde")}
    return bv.desde_record(SimpleNamespace(raw={}, **campos), visto_en=visto)


def al_dia(guardado: ProductoBase | None, leido: ProductoBase, en_la_cadena: bool) -> ProductoBase:
    """Cómo va a la base lo que leyó el chequeo. Lo que no tenía, entero. Lo que ya tenía, con el precio de ahora
    (precio, el de lista, moneda, cuándo se vio, si se puede comprar si la cadena lo dice) y vivo; el link y el
    nombre solo si se leyeron en la cadena (el del ítem pudo haber cambiado desde que se sumó a la lista). La
    historia del precio la lleva base_viva.fusionar al guardar. Pura."""
    if guardado is None:
        return leido
    cambios = dict(precio=leido.precio, precio_lista=leido.precio_lista, moneda=leido.moneda,
                   visto_en=leido.visto_en, precio_sin_cambios_desde=leido.precio_sin_cambios_desde, link_muerto=False)
    if leido.disponible != bv.SIN_DATO:
        cambios["disponible"] = leido.disponible
    if en_la_cadena:
        cambios.update(link=leido.link or guardado.link, nombre=leido.nombre or guardado.nombre)
    return replace(guardado, **cambios)


async def alimentar(hecho: dict | None) -> dict:
    """Guarda en la base lo que leyó un chequeo (Lectura.a_dict, el resultado de una tanda): agregar_o_actualizar con
    al_dia, y marcar_link_muerto para los links muertos que la base todavía tenía (los de un código que la cadena
    ya no tiene, siempre; los de un link, si es el que tenía la base). Con BASE_VIVA=0, nada. Nunca tira ni espera
    más que TOPE_ALIMENTAR_S. Devuelve {"a_la_base", "muertos"}: cuántos productos cambiaron y cuántos se
    marcaron."""
    vacio = {"a_la_base": 0, "muertos": 0}
    if not hecho or not bv.encendida():
        return vacio
    filas = [f for f in hecho.get("para_la_base") or [] if isinstance(f, dict)]
    muertos = [m for m in hecho.get("muertos") or [] if isinstance(m, (list, tuple)) and len(m) == 2 and m[0]]
    if not filas and not muertos:
        return vacio

    async def guardar() -> dict:
        if not (await bv.estado()).get("lista"):
            # Recién arrancado el servidor, la base todavía baja del Drive: sin saber qué tenía, el link del ítem
            # podría pisar el suyo. Lo de hoy queda para el próximo chequeo.
            log.info("listas_con_la_base: la base todavía no está lista: lo que leyó el chequeo no se guarda")
            return vacio
        leidos = [(p, bool(f.get("en_la_cadena"))) for f in filas if (p := producto_de_fila(f)) is not None]
        hay = await bv.obtener({p.id for p, _ in leidos} | {str(m[0]) for m in muertos})
        productos = [al_dia(hay.get(p.id), p, en_la_cadena) for p, en_la_cadena in leidos]
        cambiaron = await bv.agregar_o_actualizar(productos) if productos else 0
        vivos = {p.id for p in productos}
        marcados = 0
        for id_, link in muertos:
            p = hay.get(str(id_))
            if p is None or p.link_muerto or str(id_) in vivos or (link and not mismo_link(p.link, link)):
                continue
            marcados += bool(await bv.marcar_link_muerto(str(id_)))
        return {"a_la_base": cambiaron, "muertos": marcados}

    try:
        return await asyncio.wait_for(guardar(), timeout=TOPE_ALIMENTAR_S)
    except Exception as exc:  # noqa: BLE001
        log.warning("listas_con_la_base: lo que leyó el chequeo no se pudo guardar en la base (%s)",
                    type(exc).__name__)
        return vacio
