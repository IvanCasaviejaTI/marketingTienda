"""Productos relacionados alimentados por la base viva (Ivan, 31/12/2026; ver app/services/base_viva.py).

«Todos los productos que Valentina va encontrando, que los vaya alojando… y ya de paso tenés de dónde alimentar las
listas relacionadas, porque quiero una plataforma viva e interconectada.» Va en los dos sentidos:

1. **De la base a Relacionadas** (`sugerencias`). Lo que la base dio por el mismo producto que un SKU de Tienda
   (base_viva.confirmados_para: una búsqueda atada a ese SKU que Valentina juzgó, o una persona) se propone en la
   tarjeta de esa relación, con de dónde salió («salió de una búsqueda del 30/12»), la foto, el precio, si está
   disponible y desde cuándo no cambia el precio. **Nunca entra sola a la lista**: la persona toca «Es el mismo»
   (se guarda con POST /relacionados, igual que lo que elige en «Buscar gemelos») o «No es».
   Quedan afuera: lo que la relación ya tiene (el mismo producto, o ya hay un par en esa cadena), lo que una persona
   dijo que no es, los links muertos y lo que no tiene link (no se podría seguir). Uno por cadena: primero lo que
   dijo una persona y, entre iguales, lo más nuevo.
   Lo mismo, para un solo producto de Tienda (`para_un_sku`, 02/01/2027): «Buscar gemelos» lo ofrece antes de ir a
   las cadenas (GET /relacionados/de-la-base) y «Buscar pares» al lado de lo que encontró (sin lo que ya sumó). Ahí
   tampoco entra solo: la persona lo tilda y guarda, o toca «Es el mismo».
2. **De Relacionadas a la base** (`aprender_de_lo_guardado`, `aprender_de_lo_sacado`, `no_es`). Lo que una persona
   confirma (guarda un par, o «Es el mismo» en un par «para revisar») o rechaza («No es», sacar un par que Valentina
   había dado por el mismo, destildar uno que ella proponía en «Buscar gemelos») queda en la base como veredicto de persona con ese SKU, para que Buscar
   precios lo sepa. La persona le gana a la IA (base_viva.le_gana).

**La clase de esos veredictos** (base_viva.clase_de): la del nombre del producto de Tienda (`clase_del_par`). Con
eso, un «No es» se encuentra al proponer (sugerencias lo mira ahí). Como un veredicto vale para su clase, el de la
persona se guarda además en cada clase en la que ese producto ya estaba dado por bueno para ese SKU (las búsquedas
de Buscar precios con otras palabras): así un «No es» tapa todos los «sí» de la IA. Y lo confirmado se guarda
también sin SKU en la clase del nombre de Tienda (es de esa clase: Buscar precios lo puede mostrar al buscarlo).

Nada de esto escribe en la base de datos: la base viva vive en el Drive (app/services/base_viva_drive.py). Si no
contesta a tiempo, Relacionadas anda igual (sin sugerencias) y lo que se iba a aprender se pierde con un aviso en el
log: nunca rompe ni demora lo que hace la persona (lo que se aprende va después de contestarle).

Pruebas: tests/test_relacionadas_de_la_base.py (con la base de mentira, tests/base_viva_falsa.py).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from urllib.parse import urlsplit

from app.services import base_viva as bv
from app.services.base_viva import ProductoBase, Veredicto

log = logging.getLogger(__name__)

TOPE_RELACIONES = 50     # relaciones por pedido (la pantalla pide las de la página que se ve: 10)
TOPE_POR_RELACION = 8    # sugerencias por producto de Tienda (una por cadena)
ESPERA_SUGERENCIAS = 3.0  # s: lo que se espera a la base para proponer; si no contesta, sin sugerencias
ESPERA_APRENDER = 10.0    # s: lo que se espera a la base para guardar lo que dijo la persona (ya se le contestó)

POR_QUE_SI = "Lo confirmó una persona en Productos relacionados"
POR_QUE_NO = "Una persona dijo que no es el mismo producto en Productos relacionados"


# ── Lo puro ──────────────────────────────────────────────────────────────────

def clase_del_par(ti_nombre: str | None) -> str:
    """La clase de los veredictos de Relacionadas: la del nombre del producto de Tienda. Pura."""
    return bv.clase_de(ti_nombre)


def _sin_query(url: str | None) -> str:
    if not url:
        return ""
    partes = urlsplit(url.strip())
    return f"{partes.scheme.lower()}://{partes.netloc.lower()}{partes.path.rstrip('/')}"


def codigo_de(tienda: str | None, sku: str | None, url: str | None) -> str | None:
    """El código con que la base conoce a una publicación: el de la cadena o, si no da ninguno, la huella del link
    (base_viva.codigo_de_link). None si no hay ninguno de los dos. Pura."""
    if not (tienda or "").strip():
        return None
    codigo = str(sku or "").strip()
    if codigo:
        return codigo
    return bv.codigo_de_link(url) if (url or "").strip() else None


def id_de_publicacion(tienda: str | None, sku: str | None, url: str | None) -> str | None:
    """El id en la base («<cadena>:<código>», base_viva.id_de) de una publicación de una lista o de «Buscar
    gemelos». Pura."""
    codigo = codigo_de(tienda, sku, url)
    return bv.id_de(tienda.strip(), codigo) if codigo else None


def ya_esta(producto: ProductoBase, pares: list[dict]) -> bool:
    """Si la relación ya tiene ese producto: la misma cadena y el mismo código, o el mismo link (sin lo que va
    después de «?»). La sucursal no cuenta: es el mismo producto en otra sucursal. Pura."""
    link = _sin_query(producto.link)
    for par in pares:
        if par.get("tienda") != producto.cadena:
            continue
        if par.get("sku") and str(par["sku"]).strip() == producto.codigo:
            return True
        if link and _sin_query(par.get("url")) == link:
            return True
    return False


def _orden(v: Veredicto) -> tuple:
    """Primero lo que dijo una persona y, entre iguales, lo más nuevo."""
    return (v.quien == bv.PERSONA, v.fecha)


def posibles(confirmados: list[tuple[ProductoBase, Veredicto]],
             pares: list[dict]) -> list[tuple[ProductoBase, Veredicto]]:
    """De lo que la base confirmó para un SKU, lo que se podría proponer en su relación: sin lo que la relación ya
    tiene (ni nada de una cadena donde ya tiene un par), sin links muertos ni productos sin link. Pura."""
    con_par = {par.get("tienda") for par in pares}
    return [(p, v) for p, v in confirmados
            if v.sirve and not p.link_muerto and (p.link or "").lower().startswith(("http://", "https://"))
            and p.cadena not in con_par and not ya_esta(p, pares)]


def sigue_rechazado(v: Veredicto, rechazo: Veredicto | None) -> bool:
    """Si el «no es» de una persona (`rechazo`, en la clase de la relación) tapa el veredicto `v` que lo da por
    bueno: sí, salvo que `v` sea de una persona y más nuevo (lo volvió a confirmar alguien). Pura."""
    return rechazo is not None and not (v.quien == bv.PERSONA and v.fecha > rechazo.fecha)


def elegir(confirmados: list[tuple[ProductoBase, Veredicto]], pares: list[dict],
           rechazos: dict[str, Veredicto] | None = None,
           tope: int = TOPE_POR_RELACION) -> list[tuple[ProductoBase, Veredicto]]:
    """Lo que se propone para una relación: lo `posibles`, sin lo que una persona dijo que no es (`rechazos`, por
    id: sigue_rechazado), uno por cadena (primero lo de una persona, después lo más nuevo), hasta `tope`. Pura."""
    rechazos = rechazos or {}
    mejor: dict[str, tuple[ProductoBase, Veredicto]] = {}
    for p, v in posibles(confirmados, pares):
        if sigue_rechazado(v, rechazos.get(p.id)):
            continue
        if p.cadena not in mejor or _orden(v) > _orden(mejor[p.cadena][1]):
            mejor[p.cadena] = (p, v)
    return sorted(mejor.values(), key=lambda pv: _orden(pv[1]), reverse=True)[:tope]


def _iso(valor) -> str | None:
    return valor.isoformat() if valor is not None else None


def sugerencia_como_json(p: ProductoBase, v: Veredicto) -> dict:
    """Una sugerencia como la lee la pantalla. Trae lo que pide POST /relacionados para guardarla (la publicación,
    con `como`: «ia» si la dio Valentina, «a_mano» si una persona) y lo que se muestra: de dónde salió (`quien`,
    `fecha`, `por_que`), si está disponible y desde cuándo no cambia el precio. Pura."""
    return {
        "id": p.id,
        "tienda": p.cadena,
        "nombre": p.nombre,
        "marca": p.marca,
        # El de la cadena; uno inventado con la huella del link («u:…») no es de la cadena.
        "sku": None if p.codigo.startswith("u:") else p.codigo,
        "barcode": p.barcode,
        "url": p.link,
        "imagen": p.foto_url,
        "precio": p.precio if (p.precio or 0) > 0 else None,
        "precio_lista": p.precio_lista,
        "moneda": p.moneda or "UYU",
        "visto_en": _iso(p.visto_en),
        "disponible": p.disponible,
        "precio_sin_cambios_desde": _iso(p.precio_sin_cambios_desde),
        "quien": v.quien,
        "fecha": _iso(v.fecha),
        "por_que": v.por_que or None,
        "como": "ia" if v.quien == bv.IA else "a_mano",
    }


def producto_de(pub: dict, cuando: datetime) -> ProductoBase | None:
    """Un ProductoBase de una publicación de una lista o de «Buscar gemelos» (tienda, sku, url, nombre, precio…),
    para sumarlo a la base si no estaba. None si no se puede identificar. Pura."""
    tienda = (pub.get("tienda") or "").strip()
    nombre = (pub.get("nombre") or "").strip()
    codigo = codigo_de(tienda, pub.get("sku"), pub.get("url"))
    if not (tienda and nombre and codigo):
        return None
    foto = pub.get("imagen")
    precio = pub.get("precio")
    return ProductoBase(
        id=bv.id_de(tienda, codigo), cadena=tienda, codigo=codigo, nombre=nombre,
        marca=pub.get("marca") or None, link=pub.get("url") or None,
        foto_url=foto if isinstance(foto, str) and foto.lower().startswith(("http://", "https://")) else None,
        precio=precio if (precio or 0) > 0 else None, precio_lista=pub.get("precio_lista") or None,
        moneda=pub.get("moneda") or "UYU", visto_en=cuando if precio else None, barcode=pub.get("barcode") or None,
    )


def veredictos_de_persona(ti_sku: str, ti_nombre: str | None, *, si: list[str] = (), no: list[str] = (),
                          clases_previas: dict[str, set[str]] | None = None, cuando: datetime | None = None,
                          por_que_si: str = POR_QUE_SI, por_que_no: str = POR_QUE_NO) -> list[Veredicto]:
    """Los veredictos de persona de lo que confirmó (`si`) y rechazó (`no`), ids de la base, para ese SKU: en la
    clase del nombre de Tienda y en cada clase donde ya estaba dado por bueno (`clases_previas`, por id). Lo
    confirmado, además, sin SKU en la clase del nombre (es de esa clase). Si un id está en los dos, vale el sí.
    Pura."""
    clase = clase_del_par(ti_nombre)
    cuando = cuando or bv.ahora()
    previas = clases_previas or {}
    salida: list[Veredicto] = []
    if not clase:
        return salida
    for pid in dict.fromkeys(si):
        for c in sorted({clase} | previas.get(pid, set())):
            salida.append(Veredicto(pid, c, True, por_que_si, cuando, bv.PERSONA, ti_sku))
        salida.append(Veredicto(pid, clase, True, por_que_si, cuando, bv.PERSONA, None))
    for pid in dict.fromkeys(no):
        if pid in si:
            continue
        for c in sorted({clase} | previas.get(pid, set())):
            salida.append(Veredicto(pid, c, False, por_que_no, cuando, bv.PERSONA, ti_sku))
    return salida


# ── De la base a Relacionadas ────────────────────────────────────────────────

async def _de_una(rel: dict) -> tuple[int, list[dict]]:
    pares = rel.get("pares") or []
    hay = posibles(await bv.confirmados_para(rel["ti_sku"]), pares)
    if not hay:
        return rel["id"], []
    # Lo que una persona dijo que no es, en la clase de la relación (no_es y aprender lo guardan ahí).
    dichos = await bv.veredictos(clase_del_par(rel.get("ti_nombre")), {p.id for p, _ in hay}, rel["ti_sku"])
    rechazos = {pid: v for pid, v in dichos.items() if not v.sirve and v.quien == bv.PERSONA}
    return rel["id"], [sugerencia_como_json(p, v) for p, v in elegir(hay, pares, rechazos)]


async def sugerencias(relaciones: list[dict], *, espera: float = ESPERA_SUGERENCIAS) -> dict[int, list[dict]]:
    """Lo que la base propone para cada relación: {id de la relación: [sugerencia_como_json…]} (solo las que tienen
    algo). Cada relación: {"id", "ti_sku", "ti_nombre", "pares": [{"tienda", "sku", "url"}…]}. Si la base no
    contesta en `espera` segundos, o falla, {}: la pantalla sigue sin sugerencias."""
    if not relaciones:
        return {}
    try:
        hechas = await asyncio.wait_for(asyncio.gather(*(_de_una(r) for r in relaciones[:TOPE_RELACIONES])), espera)
    except Exception as exc:   # también el tiempo: Relacionadas no se queda esperando a la base
        log.warning("relacionadas_de_la_base: sin sugerencias — %s", type(exc).__name__)
        return {}
    return {rid: lista for rid, lista in hechas if lista}


async def para_un_sku(ti_sku: str, ti_nombre: str | None, pares: list[dict] = (), *,
                      espera: float = ESPERA_SUGERENCIAS) -> list[dict]:
    """Lo que la base ya conoce de un producto de Tienda, para ofrecerlo antes de ir a las cadenas («Buscar
    gemelos») o al lado de lo que encontró la búsqueda («Buscar pares»): lo mismo que `sugerencias` para una
    relación con esos `pares` (sin lo que ya tiene, sin lo que una persona dijo que no es, uno por cadena,
    primero lo de una persona). [] si no hay nada, si la base no contesta en `espera` segundos o si falla.
    Nunca escribe: entra a una lista solo si la persona lo elige."""
    if not (ti_sku or "").strip():
        return []
    return (await sugerencias([{"id": 0, "ti_sku": ti_sku, "ti_nombre": ti_nombre, "pares": list(pares)}],
                              espera=espera)).get(0, [])


# ── De Relacionadas a la base ────────────────────────────────────────────────

async def _guardar(ti_sku: str, ti_nombre: str | None, *, si: dict[str, dict], no: dict[str, dict]) -> int:
    """Suma a la base los productos que no tenía (nunca pisa los que tiene: sus precios los pone al día Buscar
    precios y el scrapeo) y guarda los veredictos de persona. Devuelve cuántos veredictos quedaron."""
    if not ti_sku or not (si or no):
        return 0
    cuando = bv.ahora()
    ids = list(dict.fromkeys([*si, *no]))
    hay = await bv.obtener(ids)
    faltan = [p for pid, pub in {**no, **si}.items() if pid not in hay and (p := producto_de(pub, cuando))]
    if faltan:
        await bv.agregar_o_actualizar(faltan)
    clases: dict[str, set[str]] = {}
    for p, v in await bv.confirmados_para(ti_sku):
        clases.setdefault(p.id, set()).add(v.clase)
    vs = veredictos_de_persona(ti_sku, ti_nombre, si=list(si), no=list(no), clases_previas=clases, cuando=cuando)
    return await bv.guardar_veredictos(vs) if vs else 0


async def _sin_romper(que: str, hacer, espera: float) -> int:
    try:
        return await asyncio.wait_for(hacer, espera)
    except Exception as exc:
        log.warning("relacionadas_de_la_base: no se guardó en la base viva lo de %s — %s", que, type(exc).__name__)
        return 0


def _por_id(publicaciones) -> dict[str, dict]:
    salida: dict[str, dict] = {}
    for pub in publicaciones or ():
        pid = id_de_publicacion(pub.get("tienda"), pub.get("sku"), pub.get("url"))
        if pid:
            salida.setdefault(pid, pub)
    return salida


async def aprender_de_lo_guardado(ti_sku: str, ti_nombre: str | None, productos: list[dict],
                                  descartados: list[dict] = (), *, espera: float = ESPERA_APRENDER) -> int:
    """Una persona guardó pares (POST /relacionados, no un parecido): los `productos` son el mismo que el SKU de
    Tienda; los `descartados` (los que Valentina proponía y destildó), no. Los descartados vienen sin link: solo
    cuentan los que traen el número de la cadena. Nunca tira."""
    return await _sin_romper(f"lo guardado de {ti_sku}",
                             _guardar(ti_sku, ti_nombre, si=_por_id(productos), no=_por_id(descartados)), espera)


async def aprender_de_lo_sacado(ti_sku: str, ti_nombre: str | None, item: dict, *,
                                espera: float = ESPERA_APRENDER) -> int:
    """Una persona sacó de una relación un par que Valentina había dado por el mismo («ia» o «revisar»): no es
    (como relacionados.senal_al_sacar). `item`: tienda, sku, url, nombre. Nunca tira."""
    return await _sin_romper(f"lo sacado de {ti_sku}", _guardar(ti_sku, ti_nombre, si={}, no=_por_id([item])), espera)


async def no_es(ti_sku: str, ti_nombre: str | None, producto_id: str, *,
                espera: float = ESPERA_APRENDER) -> tuple[ProductoBase, Veredicto | None] | None:
    """«No es» en una sugerencia: guarda que no es el mismo y devuelve el producto con el veredicto que lo proponía
    (None si ya no lo proponía nadie), para la señal a Valentina. None si la base no tiene ese producto. Este sí
    tira si la base no contesta: la persona tiene que saber que no quedó."""
    async def hacer():
        propuesto = next(((p, v) for p, v in sorted(await bv.confirmados_para(ti_sku), key=lambda pv: _orden(pv[1]),
                                                    reverse=True) if p.id == producto_id), None)
        if propuesto is None:
            p = (await bv.obtener([producto_id])).get(producto_id)
            if p is None:
                return None
            propuesto = (p, None)
        await _guardar(ti_sku, ti_nombre, si={}, no={producto_id: {}})
        return propuesto
    return await asyncio.wait_for(hacer(), espera)
