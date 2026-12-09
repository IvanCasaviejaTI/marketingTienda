"""
carga_de_relaciones.py — «Cargar relaciones (archivo)» en lote (Ivan,
09/12/2026: el archivo con todas las relaciones de la corrida masiva, más de
8.000 productos de Tienda, no se podía cargar).

La carga de antes guardaba de a un SKU de Tienda con
relacionados.guardar_relacion, que lee todos los productos de la lista cada
vez: con una lista de 25.000 productos tardaba de 1,1 a 1,7 s por SKU (horas
para el archivo entero, adentro de un solo pedido). Ahora, con el mismo
resultado:

1. `_leer_lista`: de una vez, lo que de la lista le importa a esta carga:
   las relaciones de sus productos de Tienda y los productos de otras
   cadenas que pueden ser el mismo que uno del archivo (con lo justo para
   reconocerlos).
2. `planear`: en memoria y sin tocar la base, qué se crea, qué se cambia y
   qué se borra. SKU por SKU y en el orden del archivo, con las reglas de
   guardar_relacion; después, las de las líneas «quitar» (lo que puso una
   persona no se toca; la relación que se queda sin pares se borra).
3. `_escribir`: en lote, unas pocas sentencias por tabla en vez de una por
   producto.

Todo va en la transacción del pedido. Los archivos grandes la pantalla los
manda en partes (frontend/lib/precios/cargaEnPartes.ts): cada parte es un
pedido corto. tests/test_carga_de_relaciones.py comprueba, con la base, que
deja exactamente lo mismo que guardar_relacion de a uno y el «quitar» de
antes.

Lo único que no es igual: si la lista ya tenía dos productos que son el mismo
(pasa solo en listas armadas a mano), se usa siempre el más viejo; antes
dependía del orden en que la base los devolviera.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from types import SimpleNamespace

from sqlalchemy import Integer, String, bindparam, delete, func, insert, or_, select, text, tuple_
from sqlalchemy.dialects.postgresql import ARRAY

from app.models.ficha_cadena import FichaCadena
from app.models.relacion import Relacion
from app.models.watchlist_item import WatchlistItem
from app.services import fichas, productos_ti
from app.services import relacionados as rel_svc

TANDA = 2000   # filas por sentencia al escribir


# ── Lo que ya tiene la lista ─────────────────────────────────────────────────

@dataclass(slots=True, eq=False)
class _Rel:
    """Una relación de la lista: la que ya estaba (`id`) o la que crea la carga."""
    ti_sku: str
    id: int | None = None
    nueva: bool = False
    ti: dict | None = None           # lo de Tienda, si el archivo trae el producto
    cantidad: float | None = None    # la del archivo; None: queda la que tenía
    borrar: bool = False


@dataclass(slots=True, eq=False)
class _Item:
    """Un producto de otra cadena de la lista. De los que ya estaban se lee
    solo lo que hace falta para reconocerlos (relacionados._mismo_item) y para
    las líneas «quitar». `imagen` y `foto_distinta` son las nuevas: en los que
    ya estaban, None deja la que tenían (como `imagen or ya.imagen`)."""
    tienda: str
    sku: str | None
    sucursal_id: str | None
    nombre: str
    rel: _Rel | None
    como: str | None
    id: int | None = None            # None: lo crea esta carga
    columnas: dict | None = None     # las del producto nuevo
    coincidencia: int | None = None
    imagen: str | None = None
    foto_distinta: bool | None = None
    tocado: bool = False
    borrar: bool = False
    orden: int = 0
    normalizado: str | None = None

    def nombre_normalizado(self) -> str:
        if self.normalizado is None:
            self.normalizado = rel_svc.normalizar(self.nombre)
        return self.normalizado


class _Productos:
    """Los productos de la lista (los que estaban y los que crea la carga),
    para encontrar «el mismo» con la regla de relacionados._mismo_item: la
    misma tienda y, si los dos tienen número, el mismo número y la misma
    sucursal; si no, el mismo link (sin lo que va después de «?») y el mismo
    nombre sin tildes ni mayúsculas. Si sirven varios, el primero: el más
    viejo."""

    def __init__(self) -> None:
        self.todos: list[_Item] = []
        self._por_numero: dict[tuple, list[_Item]] = {}
        self._por_link: dict[tuple, list[_Item]] = {}

    def sumar(self, it: _Item, url: str) -> None:
        it.orden = len(self.todos)
        self.todos.append(it)
        if it.sku:
            self._por_numero.setdefault((it.tienda, it.sku, it.sucursal_id or None), []).append(it)
        self._por_link.setdefault((it.tienda, rel_svc._url_sin_query(url)), []).append(it)

    def el_mismo(self, p: dict) -> _Item | None:
        tienda, sku = p.get("tienda"), p.get("sku")
        por_numero = por_link = None
        if sku:
            por_numero = next(iter(self._por_numero.get((tienda, sku, p.get("sucursal_id") or None), ())), None)
        mismo_link = self._por_link.get((tienda, rel_svc._url_sin_query(p.get("url"))))
        if mismo_link:
            nombre = rel_svc.normalizar(p.get("nombre") or "")
            # Por el link, solo si a alguno de los dos le falta el número.
            por_link = next((it for it in mismo_link if (not sku or not it.sku) and it.nombre_normalizado() == nombre),
                            None)
        return min((it for it in (por_numero, por_link) if it is not None), key=lambda it: it.orden, default=None)


@dataclass
class _Lista:
    relaciones: dict[str, _Rel]
    productos: _Productos


def _entre(columna, valores, tipo=String):
    """`columna IN (SELECT unnest(valores))`: con miles de valores, la base
    arma una tabla hash una vez (con `= ANY(valores)` los recorre por cada
    fila: 2,6 s contra 0,13 s en una lista de 56.000 productos)."""
    return columna.in_(select(func.unnest(bindparam(None, list(valores), type_=ARRAY(tipo)))))


async def _leer_lista(db, lista_id: int, ti_skus: set[str], skus_a_quitar: set[str],
                      numeros: set[str], links: set[str]) -> _Lista:
    """Lo que hace falta de la lista para esta carga, de una vez: las
    relaciones de los productos de Tienda del archivo (`ti_skus`) y los
    productos de otras cadenas que pueden ser «el mismo» que uno del archivo
    (mismo número o mismo link sin lo de después del «?»: _Productos.el_mismo)
    o que están en una relación con líneas «quitar». No la lista entera: una
    de 50.000 productos tardaba 1,4 s en leerse en cada parte."""
    relaciones: dict[str, _Rel] = {}
    por_id: dict[int, _Rel] = {}
    for rid, ti_sku in (await db.execute(
        select(Relacion.id, Relacion.ti_sku)
        .where(Relacion.watchlist_id == lista_id, _entre(Relacion.ti_sku, ti_skus | skus_a_quitar))
    )).all():
        relaciones[ti_sku] = por_id[rid] = _Rel(ti_sku=ti_sku, id=rid)
    a_quitar = [r.id for sku, r in relaciones.items() if sku in skus_a_quitar]
    link = func.rtrim(func.split_part(WatchlistItem.url, "?", 1), "/")   # relacionados._url_sin_query
    productos = _Productos()
    filas = await db.execute(
        select(WatchlistItem.id, WatchlistItem.tienda, WatchlistItem.sku, WatchlistItem.sucursal_id,
               WatchlistItem.url, WatchlistItem.nombre, WatchlistItem.relacion_id, WatchlistItem.como)
        .where(WatchlistItem.watchlist_id == lista_id,
               or_(_entre(WatchlistItem.sku, numeros), _entre(link, links),
                   _entre(WatchlistItem.relacion_id, a_quitar, Integer)))
        .order_by(WatchlistItem.id)
    )
    for iid, tienda, sku, sucursal_id, url, nombre, relacion_id, como in filas:
        productos.sumar(_Item(id=iid, tienda=tienda, sku=sku, sucursal_id=sucursal_id, nombre=nombre,
                              rel=por_id.get(relacion_id), como=como), url)
    return _Lista(relaciones, productos)


# ── Qué se crea, qué se cambia y qué se borra ────────────────────────────────

@dataclass
class Plan:
    """Lo que hace la carga, armado en memoria (planear) antes de escribir."""
    relaciones: int = 0
    productos: int = 0
    para_revisar: int = 0
    no_estan: list[str] = field(default_factory=list)
    quitados: int = 0
    ficha: dict[tuple[str, str], dict] = field(default_factory=dict)
    ficha_a_quitar: list[tuple[str, str, str]] = field(default_factory=list)


def _ti_de(p: productos_ti.Producto) -> dict:
    """Lo de Tienda que guarda la relación (relacionados._ti_a_relacion)."""
    valores = SimpleNamespace()
    rel_svc._ti_a_relacion(valores, p)
    return vars(valores)


def _columnas_nuevo(p: dict) -> dict:
    """Las columnas del producto de otra cadena que entra a la lista, como lo
    crea guardar_relacion (sin la relación ni lo que puede cambiar después)."""
    corto = rel_svc._corto
    return dict(
        tienda=p["tienda"][:50], sku=corto(p.get("sku"), 120), nombre=p["nombre"][:300],
        termino_busqueda=(p.get("termino") or p["nombre"])[:200], url=p["url"][:500],
        precio_actual=p.get("precio"), moneda=(p.get("moneda") or "UYU")[:10],
        sucursal_id=corto(p.get("sucursal_id"), 50), sucursal_nombre=corto(p.get("sucursal_nombre"), 200),
        precio_lista=p.get("precio_lista") if (p.get("precio_lista") or 0) > (p.get("precio") or 0) else None,
        barcode=corto(p.get("barcode"), 40),
    )


def _sumar_a_la_ficha(ficha: dict[tuple[str, str], dict], filas: list[dict | None]) -> None:
    """Como si fichas.anotar se llamara una vez por SKU, en orden: de las
    filas de un SKU queda, por cadena, la primera más firme; y la de una
    llamada después reemplaza a la de antes si es igual o más firme (el
    `where` del upsert, que al final se compara con lo que ya hay)."""
    rango = fichas.RANGO
    de_este: dict[tuple[str, str], dict] = {}
    for f in filas:
        if not f:
            continue
        clave = (f["ti_sku"], f["grupo"])
        if clave not in de_este or rango[f["como"]] > rango[de_este[clave]["como"]]:
            de_este[clave] = f
    for clave, f in de_este.items():
        if clave not in ficha or rango[f["como"]] >= rango[ficha[clave]["como"]]:
            ficha[clave] = f


def _a_quitar_por_sku(a_quitar: dict[str, set[tuple[str, str]]],
                     cat: productos_ti.Catalogo) -> dict[str, set[tuple[str, str]]]:
    """Las líneas «quitar» por el SKU del catálogo («034888» es el 34888)."""
    por_sku: dict[str, set[tuple[str, str]]] = {}
    for sku, pares in a_quitar.items():
        p = cat.por_sku.get(productos_ti.normalizar_sku(sku))
        por_sku.setdefault(p.sku if p else sku, set()).update(pares)
    return por_sku


def planear(lista: _Lista, validos: dict[str, list[dict]], a_quitar: dict[str, set[tuple[str, str]]],
            cat: productos_ti.Catalogo, *, tope_por_relacion: int) -> Plan:
    """Lo que hace la carga, sin tocar la base: guardar_relacion por cada SKU
    de `validos` (en el orden del archivo) y, al final, las líneas «quitar»
    (`a_quitar`, ya por SKU del catálogo). Cambia `lista` (sus relaciones y
    productos quedan como después de la carga) y devuelve los números y la
    ficha."""
    plan = Plan()
    relaciones, productos = lista.relaciones, lista.productos
    for sku, elegidos in validos.items():
        p = cat.por_sku.get(productos_ti.normalizar_sku(sku))
        if not p:
            plan.no_estan.append(sku)
            continue
        cantidad = rel_svc.cantidad_de(elegidos)
        elegidos = elegidos[:tope_por_relacion]
        rel = relaciones.get(p.sku)
        if rel is None:
            rel = relaciones[p.sku] = _Rel(ti_sku=p.sku, nueva=True)
        if cantidad is not None:
            rel.cantidad = cantidad
        rel.ti = _ti_de(p)
        ti = rel_svc.ti_como_dict(p)
        para_ficha = []
        for e in elegidos:
            como = e.get("como") if e.get("como") in rel_svc.COMO_VALIDOS else "a_mano"
            coincidencia = rel_svc.puntaje(ti, {**e, "por_codigo": como == "codigo"})["total"]
            imagen = e.get("imagen") if rel_svc._es_link_web(e.get("imagen")) and len(e["imagen"]) <= 500 else None
            foto = rel_svc._foto_distinta(e.get("foto"))
            para_ficha.append(fichas.fila_de(p.sku, {**e, "coincidencia": coincidencia}, como))
            it = productos.el_mismo(e)
            if it is None:
                columnas = _columnas_nuevo(e)
                it = _Item(tienda=columnas["tienda"], sku=columnas["sku"], sucursal_id=columnas["sucursal_id"],
                           nombre=columnas["nombre"], rel=None, como=None, columnas=columnas)
                productos.sumar(it, columnas["url"])
            it.rel, it.coincidencia, it.como = rel, coincidencia, como
            it.imagen = imagen or it.imagen
            it.foto_distinta = foto if foto is not None else it.foto_distinta
            it.tocado = True
        _sumar_a_la_ficha(plan.ficha, para_ficha)
        plan.relaciones += 1
        plan.productos += len(elegidos)
        plan.para_revisar += sum(1 for e in elegidos if e.get("como") == "revisar")
    _quitar(plan, lista, a_quitar)
    return plan


def _quitar(plan: Plan, lista: _Lista, por_sku: dict[str, set[tuple[str, str]]]) -> None:
    """Las líneas «quitar» (relacionados.pares_a_quitar), después de cargar
    todo: esos pares salen de la lista y de la ficha. Lo que relacionó o
    confirmó una persona no se toca («a_mano» en la lista, «persona» en la
    ficha). La relación que se queda sin ningún par se borra."""
    plan.ficha_a_quitar = [(sku, fichas.grupo_de(cadena), codigo)
                           for sku, pares in por_sku.items() for cadena, codigo in sorted(pares)]
    quedan = {rel: 0 for sku, rel in lista.relaciones.items() if sku in por_sku}
    if not quedan:
        return
    for it in lista.productos.todos:
        if it.rel not in quedan:
            continue
        if (it.tienda, str(it.sku or "")) in por_sku[it.rel.ti_sku] and it.como != "a_mano":
            it.borrar = True
            plan.quitados += 1
        else:
            quedan[it.rel] += 1
    for rel, cuantos in quedan.items():
        rel.borrar = cuantos == 0


# ── Escribir ─────────────────────────────────────────────────────────────────

def _tandas(filas: list, tamano: int = TANDA):
    for desde in range(0, len(filas), tamano):
        yield filas[desde:desde + tamano]


def _columnas(filas: list[dict], nombres: tuple[str, ...]) -> dict[str, list]:
    """De una lista de filas a una lista por columna (para unnest)."""
    return {n: [f[n] for f in filas] for n in nombres}


_CAMBIAR_RELACIONES = text("""
    UPDATE relaciones AS r SET
        ti_nombre = v.ti_nombre, ti_marca = v.ti_marca, ti_moneda = v.ti_moneda, ti_precio = v.ti_precio,
        ti_oferta = v.ti_oferta, ti_foto = v.ti_foto, ti_gtin = v.ti_gtin,
        cantidad = coalesce(v.cantidad, r.cantidad)
    FROM unnest(CAST(:id AS integer[]), CAST(:ti_nombre AS varchar[]), CAST(:ti_marca AS varchar[]),
                CAST(:ti_moneda AS varchar[]), CAST(:ti_precio AS double precision[]),
                CAST(:ti_oferta AS double precision[]), CAST(:ti_foto AS varchar[]), CAST(:ti_gtin AS varchar[]),
                CAST(:cantidad AS double precision[]))
         AS v(id, ti_nombre, ti_marca, ti_moneda, ti_precio, ti_oferta, ti_foto, ti_gtin, cantidad)
    WHERE r.id = v.id
      AND (r.ti_nombre, r.ti_marca, r.ti_moneda, r.ti_precio, r.ti_oferta, r.ti_foto, r.ti_gtin, r.cantidad)
          IS DISTINCT FROM
          (v.ti_nombre, v.ti_marca, v.ti_moneda, v.ti_precio, v.ti_oferta, v.ti_foto, v.ti_gtin,
           coalesce(v.cantidad, r.cantidad))
""")

_CAMBIAR_PRODUCTOS = text("""
    UPDATE watchlist_items AS w SET
        relacion_id = v.relacion_id, coincidencia = v.coincidencia, como = v.como,
        imagen = coalesce(v.imagen, w.imagen), foto_distinta = coalesce(v.foto_distinta, w.foto_distinta)
    FROM unnest(CAST(:id AS integer[]), CAST(:relacion_id AS integer[]), CAST(:coincidencia AS integer[]),
                CAST(:como AS varchar[]), CAST(:imagen AS varchar[]), CAST(:foto_distinta AS boolean[]))
         AS v(id, relacion_id, coincidencia, como, imagen, foto_distinta)
    WHERE w.id = v.id
      AND (w.relacion_id, w.coincidencia, w.como, w.imagen, w.foto_distinta)
          IS DISTINCT FROM
          (v.relacion_id, v.coincidencia, v.como, coalesce(v.imagen, w.imagen),
           coalesce(v.foto_distinta, w.foto_distinta))
""")

# Los productos nuevos y, de los que tienen precio, el del día en que se
# relacionaron (guardar_relacion: así, desde el primer cambio, se ve de
# cuánto a cuánto pasó). Una sola sentencia: los números de los productos
# nuevos no hacen falta en Python.
_COLUMNAS_NUEVO = ("tienda", "sku", "nombre", "termino_busqueda", "url", "precio_actual", "moneda", "sucursal_id",
                   "sucursal_nombre", "precio_lista", "barcode", "relacion_id", "coincidencia", "como", "imagen",
                   "foto_distinta")
_CREAR_PRODUCTOS = text("""
    WITH nuevos AS (
        INSERT INTO watchlist_items (watchlist_id, tienda, sku, nombre, termino_busqueda, url, precio_actual, moneda,
                                     sucursal_id, sucursal_nombre, precio_lista, barcode, relacion_id, coincidencia,
                                     como, imagen, foto_distinta)
        SELECT CAST(:watchlist_id AS integer), v.* FROM unnest(
            CAST(:tienda AS varchar[]), CAST(:sku AS varchar[]), CAST(:nombre AS varchar[]),
            CAST(:termino_busqueda AS varchar[]), CAST(:url AS varchar[]),
            CAST(:precio_actual AS double precision[]), CAST(:moneda AS varchar[]), CAST(:sucursal_id AS varchar[]),
            CAST(:sucursal_nombre AS varchar[]), CAST(:precio_lista AS double precision[]),
            CAST(:barcode AS varchar[]), CAST(:relacion_id AS integer[]), CAST(:coincidencia AS integer[]),
            CAST(:como AS varchar[]), CAST(:imagen AS varchar[]), CAST(:foto_distinta AS boolean[])) AS v
        RETURNING id, precio_actual, moneda, sucursal_id
    )
    INSERT INTO watchlist_precio_historial (watchlist_item_id, precio, moneda, sucursal_id)
    SELECT id, precio_actual, moneda, sucursal_id FROM nuevos WHERE precio_actual IS NOT NULL
""")


async def _escribir(db, lista_id: int, lista: _Lista, plan: Plan, user_id: int | None) -> None:
    relaciones = list(lista.relaciones.values())
    productos = lista.productos.todos

    # Las relaciones nuevas (menos las que las líneas «quitar» dejaron sin pares).
    nuevas = [r for r in relaciones if r.nueva and not r.borrar]
    for tanda in _tandas(nuevas):
        filas = (await db.execute(insert(Relacion.__table__).returning(Relacion.id, Relacion.ti_sku), [
            {"watchlist_id": lista_id, "ti_sku": r.ti_sku, "cantidad": 1.0 if r.cantidad is None else r.cantidad,
             "creado_por_id": user_id, **r.ti} for r in tanda
        ])).all()
        ids = dict((ti_sku, rid) for rid, ti_sku in filas)
        for r in tanda:
            r.id = ids[r.ti_sku]

    # Las que ya estaban: lo de Tienda al día y la cantidad, si el archivo la trae.
    cambiadas = [{"id": r.id, **r.ti, "cantidad": r.cantidad}
                 for r in relaciones if not r.nueva and r.ti is not None and not r.borrar]
    for tanda in _tandas(cambiadas):
        await db.execute(_CAMBIAR_RELACIONES, _columnas(tanda, (
            "id", "ti_nombre", "ti_marca", "ti_moneda", "ti_precio", "ti_oferta", "ti_foto", "ti_gtin", "cantidad")))

    # Los productos que ya estaban y el archivo vuelve a traer.
    cambiados = [{"id": it.id, "relacion_id": it.rel.id, "coincidencia": it.coincidencia, "como": it.como,
                  "imagen": it.imagen, "foto_distinta": it.foto_distinta}
                 for it in productos if it.id is not None and it.tocado and not it.borrar]
    for tanda in _tandas(cambiados):
        await db.execute(_CAMBIAR_PRODUCTOS, _columnas(tanda, (
            "id", "relacion_id", "coincidencia", "como", "imagen", "foto_distinta")))

    # Los nuevos, con el precio del día.
    nuevos = [{**it.columnas, "relacion_id": it.rel.id, "coincidencia": it.coincidencia, "como": it.como,
               "imagen": it.imagen, "foto_distinta": it.foto_distinta}
              for it in productos if it.id is None and not it.borrar]
    for tanda in _tandas(nuevos):
        await db.execute(_CREAR_PRODUCTOS, {"watchlist_id": lista_id, **_columnas(tanda, _COLUMNAS_NUEVO)})

    # Lo que sacan las líneas «quitar» (el historial se va con cada producto).
    for tanda in _tandas([it.id for it in productos if it.id is not None and it.borrar]):
        await db.execute(delete(WatchlistItem.__table__).where(WatchlistItem.id.in_(tanda)))
    for tanda in _tandas([r.id for r in relaciones if not r.nueva and r.borrar]):
        await db.execute(delete(Relacion.__table__).where(Relacion.id.in_(tanda)))

    # La ficha: lo que se cargó y, después, lo que dicen las líneas «quitar».
    await fichas.anotar(db, list(plan.ficha.values()))
    for tanda in _tandas(plan.ficha_a_quitar):
        await db.execute(delete(FichaCadena.__table__).where(
            FichaCadena.como != "persona",
            tuple_(FichaCadena.ti_sku, FichaCadena.grupo, FichaCadena.codigo).in_(tanda),
        ))


async def cargar(db, lista, validos: dict[str, list[dict]], a_quitar: dict[str, set[tuple[str, str]]],
                 cat: productos_ti.Catalogo, *, user_id: int | None, tope_por_relacion: int) -> Plan:
    """Carga las propuestas `validos` ({SKU de Tienda: productos de otras
    cadenas, ya validados}) en la `lista` y aplica las líneas «quitar»
    (`a_quitar`, relacionados.pares_a_quitar). Lo mismo que hacía
    guardar_relacion SKU por SKU, en lote. No hace commit."""
    a_quitar = _a_quitar_por_sku(a_quitar, cat)
    ti_skus = {p.sku for sku in validos if (p := cat.por_sku.get(productos_ti.normalizar_sku(sku)))}
    publicaciones = [e for elegidos in validos.values() for e in elegidos]
    actual = await _leer_lista(db, lista.id, ti_skus, set(a_quitar), {e["sku"] for e in publicaciones if e.get("sku")},
                               {rel_svc._url_sin_query(e.get("url")) for e in publicaciones})
    # El porcentaje de cada producto es lo que más tarda: en otro hilo, para
    # que la API siga contestando mientras tanto.
    plan = await asyncio.to_thread(planear, actual, validos, a_quitar, cat, tope_por_relacion=tope_por_relacion)
    await _escribir(db, lista.id, actual, plan, user_id)
    if plan.relaciones:
        lista.tipo = "relacionada"
    return plan
