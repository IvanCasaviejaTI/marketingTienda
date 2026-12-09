"""«Cargar relaciones (archivo)» en lote (Ivan, 09/12/2026: el archivo con
todas las relaciones de la corrida masiva, más de 8.000 productos de Tienda,
no se podía cargar: 1,1 a 1,7 s por SKU con una lista de 25.000 productos).

La carga nueva (app/services/carga_de_relaciones.py) tiene que dejar
exactamente lo mismo que la de antes: guardar_relacion SKU por SKU y, al
final, el «quitar» de antes (copiado acá tal cual). Con una base Postgres
(TEST_DATABASE_URL; sin eso se saltean) se corren las dos sobre la misma lista
y se compara todo lo que queda: las relaciones, los productos de la lista, su
historial, la ficha y los números que ve la pantalla. Primero los casos que
importan (a_mano, quitar, cantidad, revisar, el producto que pasa de un SKU a
otro, el SKU con ceros adelante) y después archivos al azar.

Después, la carga en partes por la API (cada SKU entero en una parte, las
líneas «quitar» en la última): deja lo mismo que el archivo de una vez y
avisa una sola vez.

Al final, la medición con miles de SKU: lenta, solo con MEDIR_CARGA=1.
"""
import asyncio
import io
import json
import os
import random
import time
import uuid
from datetime import datetime, timezone

import pytest

from app.services import productos_ti as ti
from app.services import relacionados as r

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    import httpx
    from pydantic import ValidationError
    from sqlalchemy import delete, insert, or_, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.api.routes.relacionados import TOPE_PRODUCTOS, Elegido
    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.ficha_cadena import FichaCadena
    from app.models.notificacion import Notificacion
    from app.models.relacion import Relacion
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from app.services import carga_de_relaciones as carga
    from app.services import fichas

FOTO = "https://prod-resize.tiendainglesa.com.uy/images/large"
FEED = (
    "id;title;price;sale_price;image_link;gtin;brand\r\n"
    f'306915;"COCA-COLA Original Retornable 2 L";"UYU 142";;"{FOTO}/P306915-1.jpg?1";7730197001377;"Coca-Cola"\r\n'
    f'453094;"COCA-COLA Zero Retornable 2 L";"UYU 141";;"{FOTO}/P453094-1.jpg?1";7730197002428;"Coca-Cola"\r\n'
    f'110364;"COCA-COLA Original 2.25 L";"UYU 197";"UYU 180";"{FOTO}/P110364-1.jpg?1";7730197112967;"Coca-Cola"\r\n'
    f'34888;"Galletas Obleas Bridge Rellenas de Chocolate EL TRIGAL 140 g";"UYU 138";;"{FOTO}/P034888-1.jpg?1";7730116460131;"El Trigal"\r\n'
    f'34899;"Galleta EL TRIGAL Salvaje Chica 140 g";"UYU 131";;"{FOTO}/P034899-1.jpg?1";7730116460117;"El Trigal"\r\n'
    f'620576;"Galletas EL TRIGAL Bañaditas Chocolate 90 g";"UYU 99";;;7730116551000;"El Trigal"\r\n'
    f'370;"Leche Chocolatada COLET 1 L";"UYU 89";;"{FOTO}/P000370-1.jpg?1";7730103001234;"Colet"\r\n'
    f'5003;"Arroz SAMAN Blanco 1 Kg";"UYU 75";;;7730106001111;"Saman"\r\n'
    f'5004;"Detergente NEVEX Limón 1,2 L";"UYU 160";"UYU 140";;7791290002222;"Nevex"\r\n'
    f'5005;"Yerba Mate CANARIAS 1 Kg";"UYU 310";;;7730114003333;"Canarias"\r\n'
    f'5006;"Café Molido BRACAFE 250 g";"UYU 199";;;7730125004444;"Bracafé"\r\n'
    f'5007;"Aceite de Girasol OPTIMO 900 ml";"UYU 120";;;7730133005555;"Optimo"\r\n'
)


def _catalogo() -> "ti.Catalogo":
    return ti.leer_catalogo(io.StringIO(FEED, newline=""), datetime(2026, 12, 9, tzinfo=timezone.utc))


def _pub(tienda, sku, nombre, url, precio=None, sucursal_id=None, **kw) -> dict:
    """Un producto de otra cadena, como lo guarda la lista."""
    return {"tienda": tienda, "sku": sku, "nombre": nombre, "url": url, "precio": precio,
            "sucursal_id": sucursal_id, "moneda": "UYU", **kw}


def _linea(ti_sku, p: dict, **kw) -> str:
    """Una línea del archivo de propuestas (scripts/relacionar_todo.py)."""
    fila = {"ti_sku": ti_sku, "cadena": p["tienda"], "id_cadena": p.get("sku"), "url": p["url"],
            "nombre": p["nombre"], "marca": p.get("marca"), "barcode": p.get("barcode"), "precio": p.get("precio"),
            "precio_lista": p.get("precio_lista"), "moneda": "UYU", "sucursal_id": p.get("sucursal_id"),
            "sucursal_nombre": p.get("sucursal_nombre"), "coincidencia": 90, "como": "ia", "foto": None,
            "imagen": None, "por_que": None}
    return json.dumps({**fila, **kw}, ensure_ascii=False)


def _quitar(ti_sku, tienda, codigo) -> str:
    return json.dumps({"ti_sku": ti_sku, "cadena": tienda, "id_cadena": codigo, "quitar": True})


def _leer(texto: str) -> tuple[dict, dict, int]:
    """Lo que hace la ruta con el archivo antes de guardar: las propuestas
    válidas por SKU, las líneas «quitar» y cuántas líneas no sirven."""
    por_sku, invalidas = r.propuestas_por_producto(texto)
    validos: dict[str, list[dict]] = {}
    for sku, filas in por_sku.items():
        for fila in filas:
            try:
                elegido = Elegido(**fila).model_dump()
            except ValidationError:
                invalidas += 1
                continue
            validos.setdefault(sku, []).append({**elegido, "cantidad": fila.get("cantidad")})
    return validos, r.pares_a_quitar(texto), invalidas


# ── «El mismo producto», sin base ────────────────────────────────────────────

def test_reconoce_el_mismo_producto_que_guardar_relacion():
    """carga_de_relaciones._Productos busca con índices lo que
    relacionados._mismo_item busca recorriendo toda la lista: la misma tienda
    y, si los dos tienen número, el mismo número y sucursal; si no, el mismo
    link (sin lo que va después del «?») y el mismo nombre sin tildes ni
    mayúsculas. Si sirven varios (pasa en listas armadas a mano), el primero:
    el más viejo. Miles de casos al azar, con choques a propósito."""
    from types import SimpleNamespace

    from app.services.carga_de_relaciones import _Item, _Productos

    azar = random.Random(9)
    tiendas, skus, sucursales = ["Ta-Ta", "Disco"], [None, "", "1", "2"], [None, "", "101", "102"]
    links = ["https://x.uy/a/p", "https://x.uy/a/p?sc=101", "https://x.uy/a/p/", "https://x.uy/b/p"]
    nombres = ["Coca Cola 2 L", "COCA-COLA 2 l", "Cóca Cola 2 L", "Pepsi 2 L"]
    for _ in range(40):
        productos, lista = _Productos(), []
        for _ in range(azar.randint(0, 12)):
            it = SimpleNamespace(tienda=azar.choice(tiendas), sku=azar.choice(skus), sucursal_id=azar.choice(sucursales),
                                 url=azar.choice(links), nombre=azar.choice(nombres))
            lista.append(it)
            productos.sumar(_Item(tienda=it.tienda, sku=it.sku, sucursal_id=it.sucursal_id, nombre=it.nombre,
                                  rel=None, como=None), it.url)
        for _ in range(50):
            p = {"tienda": azar.choice(tiendas), "sku": azar.choice(skus), "sucursal_id": azar.choice(sucursales),
                 "url": azar.choice(links), "nombre": azar.choice(nombres)}
            esperado = next((n for n, it in enumerate(lista) if r._mismo_item(it, p)), None)
            encontrado = productos.el_mismo(p)
            assert (encontrado.orden if encontrado else None) == esperado, (p, lista)


# ── La carga de antes, tal cual ──────────────────────────────────────────────

async def _quitar_pares_de_antes(db, lista, por_sku: dict[str, set[tuple[str, str]]]) -> int:
    """relacionados.quitar_pares hasta el 09/12/2026, sin cambios."""
    if not por_sku:
        return 0
    for sku, pares in por_sku.items():
        await db.execute(delete(FichaCadena).where(
            FichaCadena.ti_sku == sku, FichaCadena.como != "persona",
            or_(*((FichaCadena.grupo == fichas.grupo_de(cadena)) & (FichaCadena.codigo == codigo)
                  for cadena, codigo in pares)),
        ))
    relaciones = (await db.execute(
        select(Relacion).where(Relacion.watchlist_id == lista.id, Relacion.ti_sku.in_(list(por_sku)))
    )).scalars().all()
    quitados = 0
    for rel in relaciones:
        pares = por_sku[rel.ti_sku]
        items = (await db.execute(select(WatchlistItem).where(WatchlistItem.relacion_id == rel.id))).scalars().all()
        quedan = 0
        for it in items:
            if (it.tienda, str(it.sku or "")) in pares and it.como != "a_mano":
                await db.delete(it)
                quitados += 1
            else:
                quedan += 1
        if quedan == 0:
            await db.delete(rel)
    await db.flush()
    return quitados


async def _de_a_uno(db, lista, validos, a_quitar, cat, user_id, tope) -> tuple:
    """La ruta de antes: guardar_relacion por cada SKU y, al final, el «quitar»."""
    relaciones = productos = para_revisar = 0
    no_estan = []
    for sku, elegidos in validos.items():
        p = cat.por_sku.get(ti.normalizar_sku(sku))
        if not p:
            no_estan.append(sku)
            continue
        cantidad = r.cantidad_de(elegidos)
        elegidos = elegidos[:tope]
        await r.guardar_relacion(db, lista, p, productos=elegidos, user_id=user_id, cantidad=cantidad)
        relaciones += 1
        productos += len(elegidos)
        para_revisar += sum(1 for e in elegidos if e.get("como") == "revisar")
    por_sku_real: dict[str, set[tuple[str, str]]] = {}
    for sku, pares in a_quitar.items():
        p = cat.por_sku.get(ti.normalizar_sku(sku))
        por_sku_real.setdefault(p.sku if p else sku, set()).update(pares)
    quitados = await _quitar_pares_de_antes(db, lista, por_sku_real)
    await db.flush()
    return relaciones, productos, para_revisar, no_estan, quitados


async def _en_lote(db, lista, validos, a_quitar, cat, user_id, tope) -> tuple:
    plan = await carga.cargar(db, lista, validos, a_quitar, cat, user_id=user_id, tope_por_relacion=tope)
    await db.flush()
    return plan.relaciones, plan.productos, plan.para_revisar, plan.no_estan, plan.quitados


# ── Lo que queda en la base ──────────────────────────────────────────────────

def _ordenado(filas: list[dict]) -> list[dict]:
    return sorted(filas, key=lambda f: json.dumps(f, default=str, sort_keys=True))


async def _foto(s, lista_id: int, links_de_antes: set[str], user_id: int) -> dict:
    """Todo lo que deja la carga, sin los números internos: los productos que
    ya estaban se reconocen por su link y los nuevos por lo que tienen; la
    relación de cada uno, por su SKU de Tienda."""
    tipo = (await s.execute(select(Watchlist.tipo).where(Watchlist.id == lista_id))).scalar_one()
    columnas_rel = ("ti_sku", "ti_nombre", "ti_marca", "ti_moneda", "ti_precio", "ti_oferta", "ti_foto", "ti_gtin",
                    "cantidad", "creado_por_id")
    rels = (await s.execute(select(Relacion.id, *(getattr(Relacion, c) for c in columnas_rel))
                            .where(Relacion.watchlist_id == lista_id))).all()
    sku_de = {f[0]: f[1] for f in rels}
    columnas_item = ("url", "tienda", "sku", "nombre", "termino_busqueda", "precio_actual", "moneda", "sucursal_id",
                     "sucursal_nombre", "precio_lista", "barcode", "relacion_id", "coincidencia", "como", "imagen",
                     "foto_distinta", "corregir_sin_aviso", "ultimo_chequeo")
    items = (await s.execute(select(WatchlistItem.id, *(getattr(WatchlistItem, c) for c in columnas_item))
                             .where(WatchlistItem.watchlist_id == lista_id))).all()
    productos = {}
    for f in items:
        it = dict(zip(columnas_item, f[1:]))
        it["ya_estaba"] = it["url"] in links_de_antes
        it["relacion_id"] = sku_de.get(it["relacion_id"], it["relacion_id"] and "de otra lista")
        productos[f[0]] = it
    historial = (await s.execute(select(
        WatchlistPrecioHistorial.watchlist_item_id, WatchlistPrecioHistorial.precio, WatchlistPrecioHistorial.moneda,
        WatchlistPrecioHistorial.sucursal_id,
    ).where(WatchlistPrecioHistorial.watchlist_item_id.in_(list(productos))))).all()
    columnas_ficha = ("ti_sku", "grupo", "codigo", "nombre", "url", "barcode", "como", "coincidencia")
    ficha = (await s.execute(select(*(getattr(FichaCadena, c) for c in columnas_ficha)))).all()

    def relacion(f):
        rel = dict(zip(columnas_rel, f[1:]))
        rel["creado_por_id"] = "quien cargó" if rel["creado_por_id"] == user_id else rel["creado_por_id"]
        return rel

    return {
        "tipo": tipo,
        "relaciones": _ordenado([relacion(f) for f in rels]),
        "productos": _ordenado(list(productos.values())),
        "historial": _ordenado([{"producto": [productos[f[0]][c] for c in ("tienda", "sku", "sucursal_id", "url")],
                                 "precio": f[1], "moneda": f[2], "sucursal_id": f[3]} for f in historial]),
        "ficha": _ordenado([dict(zip(columnas_ficha, f)) for f in ficha]),
    }


async def _las_dos(Sesion, lista_id, user_id, texto, cat, links_de_antes, tope=None) -> tuple:
    """La carga de antes y la nueva sobre la misma lista: cada una en su
    sesión, que no confirma (al cerrarse, la base vuelve a como estaba)."""
    tope = tope or TOPE_PRODUCTOS
    validos, a_quitar, _ = _leer(texto)
    salida = []
    for cargar in (_de_a_uno, _en_lote):
        async with Sesion() as s:
            lista = await s.get(Watchlist, lista_id)
            numeros = await cargar(s, lista, validos, a_quitar, cat, user_id, tope)
            salida.append((numeros, await _foto(s, lista_id, links_de_antes, user_id)))
            await s.rollback()
    return salida[0], salida[1]


def correr(prueba):
    asyncio.run(_correr(prueba))


async def _correr(prueba):
    engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    conn = await engine.connect()
    trans = await conn.begin()
    Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
    try:
        await prueba(Sesion)
    finally:
        await trans.rollback()
        await conn.close()
        await engine.dispose()


async def _persona(s, permisos=("platform.admin", "precios.listas")) -> "User":
    u = User(email=f"admin.{uuid.uuid4().hex[:8]}@prueba-carga.test", full_name="Admin", is_active=True,
             hashed_password=hash_password("Clave-de-prueba-1"), permissions=list(permisos), mundos=["tienda_inglesa"],
             is_superuser=False, must_change_password=False, password_changed_at=datetime.now(timezone.utc))
    s.add(u)
    await s.flush()
    return u


def _item(lista_id, p: dict, relacion_id=None, **kw) -> "WatchlistItem":
    return WatchlistItem(watchlist_id=lista_id, tienda=p["tienda"], sku=p.get("sku"), nombre=p["nombre"],
                         termino_busqueda=p["nombre"][:200], url=p["url"], precio_actual=p.get("precio"),
                         moneda="UYU", sucursal_id=p.get("sucursal_id"), barcode=p.get("barcode"),
                         relacion_id=relacion_id, **kw)


# ── Los casos que importan ───────────────────────────────────────────────────

TATA_COCA = _pub("Ta-Ta", "6087", "Refresco COCA COLA 2 L retornable", "https://www.tata.com.uy/coca-cola-2-l-6087/p",
                 165, "tatauymontevideo", barcode="7730197001377", marca="Coca-Cola")
DORADO_COCA = _pub("ElDorado", "27540", "Refresco Coca-Cola Retornable 2 Lt",
                   "https://www.eldorado.com.uy/coca-cola-retornable-2-lt/p", 160, "eldoradouy2099", marca="COCA COLA",
                   precio_lista=170)
DISCO_COCA = _pub("Disco", "100", "Refresco Coca Cola Retornable 2 L",
                  "https://www.disco.com.uy/coca-cola-retornable/p/100?sc=101", 158, "101",
                  sucursal_nombre="Disco Fresh Market Scoseria")
TATA_ZERO = _pub("Ta-Ta", "6088", "Refresco COCA COLA Zero 2 L retornable",
                 "https://www.tata.com.uy/coca-cola-zero-2-l-6088/p", 165, "tatauymontevideo")
DIMM_COCA = _pub("DIMM", None, "Coca Cola 2 L retornable", "https://dimm.com.uy/coca-cola-2l?ref=1", 150)
TATA_SIN_NUMERO = _pub("Ta-Ta", None, "Coca Cola Zero Retornable 2 L", "https://www.tata.com.uy/zero-retornable/p", 166)
FARMA_ARROZ = _pub("FarmaShop", "F1", "Arroz Saman Blanco 1 Kg", "https://tienda.farmashop.com.uy/arroz-saman", 80)
TATA_NEVEX = _pub("Ta-Ta", "8001", "Detergente Nevex Limón 1.2 L", "https://www.tata.com.uy/nevex-8001/p", 150,
                  "tatauymontevideo")
DISCO_BRIDGE = _pub("Disco", "200", "Galleta El Trigal Bridge Chocolate Oblea 140gr",
                    "https://www.disco.com.uy/bridge/p/200?sc=101", 140, "101")
TATA_BRIDGE = _pub("Ta-Ta", "999", "Galletas Bridge Oblea El Trigal 140 G", "https://www.tata.com.uy/bridge-999/p", 141,
                   "tatauymontevideo")
TATA_4662 = _pub("Ta-Ta", "4662", "Refresco Coca Cola 2.25 L", "https://www.tata.com.uy/coca-225-4662/p", 190,
                 "tatauymontevideo")
DORADO_225 = _pub("ElDorado", "31000", "Coca-Cola Original 2,25 Lt", "https://www.eldorado.com.uy/coca-225/p", 185,
                  "eldoradouy2099")
TATA_SALVAJE = _pub("Ta-Ta", "7777", "Galleta Salvaje El Trigal 140 g", "https://www.tata.com.uy/salvaje-7777/p", 130,
                    "tatauymontevideo")
DEVOTO_YERBA = _pub("Devoto", "300", "Yerba Canarias 1 Kg", "https://www.devoto.com.uy/yerba/p/300?sc=3001", 305, "3001")
TATA_LECHE = _pub("Ta-Ta", "4444", "Leche Chocolatada Colet 1 L", "https://www.tata.com.uy/colet-4444/p", 90,
                  "tatauymontevideo")


async def _sembrar_casos(s) -> tuple[int, int, set[str]]:
    """Una lista «Piloto relacionados» de monitoreo que ya tiene relaciones,
    productos (con y sin relación, uno a mano, dos sin número), historial y
    una ficha con filas de una persona."""
    admin = await _persona(s)
    lista = Watchlist(user_id=admin.id, nombre="Piloto relacionados", tipo="monitoreo",
                      fecha_inicio=datetime(2026, 12, 1).date())
    s.add(lista)
    await s.flush()

    def relacion(ti_sku, cantidad=1.0):
        rel = Relacion(watchlist_id=lista.id, ti_sku=ti_sku, ti_nombre="Nombre viejo", ti_precio=1.0,
                       cantidad=cantidad, creado_por_id=admin.id)
        s.add(rel)
        return rel

    coca, bridge, arroz, nevex = relacion("306915", 3.0), relacion("34888"), relacion("5003"), relacion("5004", 2.0)
    await s.flush()
    tata_coca = _item(lista.id, TATA_COCA, coca.id, como="ia", imagen="https://img.test/tata-coca.jpg",
                      foto_distinta=False, coincidencia=88)
    s.add_all([
        tata_coca,
        _item(lista.id, DORADO_COCA, coca.id, como="a_mano", coincidencia=70),
        _item(lista.id, TATA_ZERO),                                   # de monitoreo, sin relación
        _item(lista.id, DIMM_COCA),                                   # sin número: por el link y el nombre
        _item(lista.id, TATA_SIN_NUMERO),
        _item(lista.id, FARMA_ARROZ, arroz.id, como="codigo"),
        _item(lista.id, TATA_NEVEX, nevex.id, como="a_mano"),
        _item(lista.id, DISCO_BRIDGE, bridge.id, como="revisar", imagen="https://img.test/disco-bridge.jpg",
              foto_distinta=True),
    ])
    await s.flush()
    s.add(WatchlistPrecioHistorial(watchlist_item_id=tata_coca.id, precio=150, moneda="UYU",
                                   sucursal_id="tatauymontevideo"))
    await fichas.anotar(s, [
        fichas.fila_de("306915", TATA_COCA, "persona"),               # la confirmó una persona: no se toca
        fichas.fila_de("34888", DISCO_BRIDGE, "revisar"),             # la carga, más firme, la reemplaza
        fichas.fila_de("5003", FARMA_ARROZ, "codigo"),
        fichas.fila_de("620576", TATA_4662, "ia"),
    ])
    links = {p["url"] for p in (TATA_COCA, DORADO_COCA, TATA_ZERO, DIMM_COCA, TATA_SIN_NUMERO, FARMA_ARROZ, TATA_NEVEX,
                                DISCO_BRIDGE)}
    return lista.id, admin.id, links


ARCHIVO_CASOS = "\n".join([
    # La Coca: la de Ta-Ta vuelve sin foto (queda la que tenía), la de El
    # Dorado estaba a mano y ahora la trae la corrida, la de Disco es nueva y
    # la cantidad es la de la primera línea que trae una válida.
    _linea("306915", TATA_COCA, como="codigo", foto="igual"),
    _linea("306915", DORADO_COCA, como="ia", foto="distinta", imagen="https://img.test/dorado.jpg"),
    _linea("306915", DISCO_COCA, como="revisar", cantidad="1,5"),
    _linea("306915", DISCO_COCA, como="revisar", cantidad=7),
    # La Zero: la de monitoreo pasa a la relación (Ta-Ta le cambió el link:
    # se reconoce por el número); las dos sin número se reconocen por el link
    # y el nombre (aunque el link traiga otra cosa después del «?»); sin
    # «como», a mano.
    _linea("453094", {**TATA_ZERO, "url": "https://www.tata.com.uy/refresco-coca-cola-zero-2-l-6088/p"}, como="foto"),
    _linea("453094", {**TATA_SIN_NUMERO, "sku": "7001"}, como="codigo"),
    _linea("453094", {**DIMM_COCA, "url": "https://dimm.com.uy/coca-cola-2l?ref=2"}, como=None),
    # Las Bridge con y sin el cero adelante: la misma relación, en orden.
    _linea("34888", DISCO_BRIDGE, como="ia"),
    _linea("034888", TATA_BRIDGE, como="parecido", cantidad=2),
    # Un producto de Ta-Ta propuesto para dos SKU: se queda con el segundo.
    _linea("620576", TATA_4662, como="codigo"),
    _linea("110364", TATA_4662, como="ia"),
    _linea("110364", DORADO_225, como="ia", imagen="https://img.test/dorado-225.jpg"),
    _linea("110364", DORADO_225, como="revisar"),
    _linea("34899", TATA_SALVAJE, como="revisar"),
    _linea("999999", TATA_COCA),                                       # no está en el catálogo
    _linea("5005", DEVOTO_YERBA, como="otra cosa"),                    # como desconocido: a mano
    _linea("370", TATA_LECHE, cantidad=0),
    _linea("370", TATA_LECHE, cantidad=1001),                          # ninguna cantidad válida: 1
    _linea("5006", {**TATA_LECHE, "url": "javascript:alert(1)"}),      # línea mala
    # Lo que dice la revisión con las fotos, al final de todo.
    _quitar("306915", "Ta-Ta", "6087"),          # sale de la lista; en la ficha es de una persona: queda
    _quitar("5003", "FarmaShop", "F1"),          # la relación del arroz se queda sin pares: se borra
    _quitar("5004", "Ta-Ta", "8001"),            # a mano: no se toca
    _quitar("620576", "Ta-Ta", "4662"),          # ya es del otro SKU: no sale, pero la relación quedó vacía
    _quitar("34899", "Ta-Ta", "7777"),           # la relación nueva se queda sin pares
    _quitar("5005", "Devoto", "300"),            # a mano: no se toca
    _quitar("034888", "Disco", "200"),           # con el cero adelante también
    _quitar("306915", "Disco", "no-existe"),
]) + "\n"


@con_base
def test_deja_lo_mismo_que_la_carga_de_a_uno():
    """Los casos que importan, uno por uno: a_mano, quitar, cantidad,
    revisar, el producto que pasa de un SKU a otro, la ficha de una persona."""
    async def prueba(Sesion):
        async with Sesion() as s:
            lista_id, user_id, links = await _sembrar_casos(s)
            await s.commit()
        cat = _catalogo()
        (antes, foto_antes), (ahora, foto_ahora) = await _las_dos(Sesion, lista_id, user_id, ARCHIVO_CASOS, cat, links)
        assert ahora == antes
        assert foto_ahora == foto_antes
        # Y lo que dejan las dos es lo esperado (que «igual» no sea «igual de mal»).
        assert ahora == (9, 17, 4, ["999999"], 4)
        assert foto_ahora["tipo"] == "relacionada"
        # Sin la del arroz, ni 620576 ni 34899: se quedaron sin pares.
        assert {x["ti_sku"]: x["cantidad"] for x in foto_ahora["relaciones"]} == {
            "306915": 1.5, "34888": 2.0, "5004": 2.0, "453094": 1.0, "110364": 1.0, "5005": 1.0, "370": 1.0}
        por_link = {x["url"]: x for x in foto_ahora["productos"]}
        assert TATA_COCA["url"] not in por_link and DISCO_BRIDGE["url"] not in por_link    # quitados
        assert por_link[TATA_NEVEX["url"]]["como"] == por_link[DEVOTO_YERBA["url"]]["como"] == "a_mano"  # quedan
        dorado = por_link[DORADO_COCA["url"]]
        assert (dorado["relacion_id"], dorado["como"], dorado["imagen"], dorado["foto_distinta"]) == (
            "306915", "ia", "https://img.test/dorado.jpg", True)
        assert por_link[TATA_4662["url"]]["relacion_id"] == "110364"           # pasó al segundo SKU
        assert (por_link[DORADO_225["url"]]["como"], por_link[DORADO_225["url"]]["imagen"]) == (
            "revisar", "https://img.test/dorado-225.jpg")
        assert (por_link[DIMM_COCA["url"]]["relacion_id"], por_link[DIMM_COCA["url"]]["como"]) == ("453094", "a_mano")
        assert por_link[TATA_SIN_NUMERO["url"]]["relacion_id"] == "453094"
        assert (por_link[TATA_ZERO["url"]]["relacion_id"], por_link[TATA_ZERO["url"]]["como"]) == ("453094", "foto")
        ficha = {(x["ti_sku"], x["grupo"]): x["como"] for x in foto_ahora["ficha"]}
        assert ficha[("306915", "Ta-Ta")] == "persona" and ficha[("34888", "Ta-Ta")] == "parecido"
        assert not {("34888", "GDU"), ("5003", "FarmaShop"), ("620576", "Ta-Ta"), ("34899", "Ta-Ta")} & set(ficha)
    correr(prueba)


# ── Archivos al azar ─────────────────────────────────────────────────────────

_SKUS_TI = ["306915", "453094", "110364", "34888", "34899", "620576", "370", "5003", "5004", "5005", "5006", "5007"]
_CADENAS = [("Ta-Ta", "tatauymontevideo", "https://www.tata.com.uy"), ("Disco", "101", "https://www.disco.com.uy"),
            ("Devoto", "3001", "https://www.devoto.com.uy"), ("Geant", "1501", "https://www.geant.com.uy"),
            ("ElDorado", "eldoradouy2099", "https://www.eldorado.com.uy"),
            ("FarmaShop", None, "https://tienda.farmashop.com.uy"), ("DIMM", None, "https://dimm.com.uy")]
_NOMBRES = ["Refresco Coca Cola 2 L", "Coca-Cola Zero 2 Lt", "Coca Cola 2.25 L", "Galletas Bridge El Trigal 140 g",
            "Galleta Salvaje 140 g", "Bañaditas El Trigal 90 g", "Leche Chocolatada Colet 1 L", "Arroz Saman 1 Kg",
            "Detergente Nevex 1.2 L", "Yerba Canarias 1 Kg", "Café Bracafé 250 g", "Aceite Optimo 900 ml"]


def _surtido(azar: random.Random) -> list[dict]:
    """Productos de otras cadenas: cada uno con su número (los de DIMM, sin
    número y con su propio link) y algunos en dos sucursales."""
    surtido = []
    for n in range(36):
        tienda, sucursal, web = azar.choice(_CADENAS)
        nombre = f"{azar.choice(_NOMBRES)} {azar.choice(['', 'Retornable', 'Pack'])}".strip()
        if tienda == "DIMM":
            surtido.append(_pub(tienda, None, f"{nombre} {n}", f"{web}/sin-numero-{n}", azar.choice([None, 99, 120])))
            continue
        sku = str(1000 + n)
        url = f"{web}/{sku}/p" + (f"?sc={sucursal}" if tienda in ("Disco", "Devoto", "Geant") else "")
        surtido.append(_pub(tienda, sku, nombre, url, azar.choice([None, 80, 150, 210.5]), sucursal,
                            barcode=azar.choice([None, "7730197001377", "123"]), marca=azar.choice([None, "Coca-Cola"])))
        if tienda in ("Disco", "Devoto") and azar.random() < 0.4:   # el mismo número en otra sucursal
            otra = "102" if tienda == "Disco" else "3002"
            surtido.append({**surtido[-1], "sucursal_id": otra, "url": url.replace(f"sc={sucursal}", f"sc={otra}")})
    return surtido


async def _sembrar_al_azar(s, azar: random.Random, surtido: list[dict]) -> tuple[int, int, set[str]]:
    admin = await _persona(s)
    lista = Watchlist(user_id=admin.id, nombre="Al azar", tipo=azar.choice(["monitoreo", "relacionada"]),
                      fecha_inicio=datetime(2026, 12, 1).date())
    s.add(lista)
    await s.flush()
    relaciones = []
    for sku in azar.sample(_SKUS_TI, 5):
        rel = Relacion(watchlist_id=lista.id, ti_sku=sku, ti_nombre="Viejo", cantidad=azar.choice([1.0, 2.5]),
                       creado_por_id=admin.id)
        s.add(rel)
        relaciones.append(rel)
    await s.flush()
    ya = azar.sample(surtido, 14)
    for p in ya:
        rel = azar.choice(relaciones + [None, None])
        it = _item(lista.id, p, rel.id if rel else None,
                   como=azar.choice([None, "a_mano", "a_mano", "ia", "codigo", "revisar", "parecido"]),
                   imagen=azar.choice([None, f"https://img.test/{p['url'][-12:]}.jpg"]),
                   foto_distinta=azar.choice([None, True, False]), coincidencia=azar.choice([None, 60]))
        s.add(it)
        await s.flush()
        if p.get("precio") and azar.random() < 0.5:
            s.add(WatchlistPrecioHistorial(watchlist_item_id=it.id, precio=p["precio"], moneda="UYU",
                                           sucursal_id=p.get("sucursal_id")))
    await fichas.anotar(s, [fichas.fila_de(azar.choice(_SKUS_TI), p, azar.choice(list(fichas.RANGO)))
                            for p in azar.sample([p for p in surtido if p.get("sku")], 8)])
    return lista.id, admin.id, {p["url"] for p in ya}


def _archivo_al_azar(azar: random.Random, surtido: list[dict]) -> str:
    lineas = []
    skus = azar.sample(_SKUS_TI, 7) + ["999999"]
    skus += ["0" + azar.choice(skus[:7])]                     # el mismo SKU con un cero adelante
    for sku in skus:
        for _ in range(azar.randint(1, 5)):
            p = azar.choice(surtido)
            lineas.append(_linea(
                sku, p, como=azar.choice(["codigo", "ia", "foto", "revisar", "parecido", "a_mano", "otra", None]),
                foto=azar.choice([None, "igual", "distinta", "sin_foto"]),
                imagen=azar.choice([None, None, f"https://img.test/nueva-{azar.randint(1, 3)}.jpg"]),
                cantidad=azar.choice([None, None, 2, "1,5", 0, 1001, "dos"]),
            ))
    azar.shuffle(lineas)
    for _ in range(6):
        p = azar.choice(surtido)
        lineas.append(_quitar(azar.choice(skus), p["tienda"], p.get("sku") or "x"))
    return "\n".join(lineas) + "\n"


@con_base
@pytest.mark.parametrize("semilla", range(8))
def test_deja_lo_mismo_que_la_carga_de_a_uno_con_archivos_al_azar(semilla):
    """Ocho archivos al azar sobre listas al azar (con un tope chico de
    productos por relación, para que también corte): la carga en lote deja
    exactamente lo mismo que la de a uno."""
    async def prueba(Sesion):
        azar = random.Random(semilla)
        surtido = _surtido(azar)
        async with Sesion() as s:
            lista_id, user_id, links = await _sembrar_al_azar(s, azar, surtido)
            await s.commit()
        texto = _archivo_al_azar(azar, surtido)
        (antes, foto_antes), (ahora, foto_ahora) = await _las_dos(
            Sesion, lista_id, user_id, texto, _catalogo(), links, tope=3)
        assert ahora == antes
        assert foto_ahora == foto_antes
    correr(prueba)


# ── En partes, por la API ────────────────────────────────────────────────────

async def _subir(Sesion, admin_id, archivos: list[tuple[str, dict]]) -> list:
    """Sube los archivos por la API, uno detrás de otro, con sus campos."""
    async def get_db_de_prueba():
        async with Sesion() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    app.dependency_overrides[get_db] = get_db_de_prueba
    limite_antes, catalogo_antes = limiter.enabled, ti._catalogo
    limiter.enabled = False
    ti._catalogo = _catalogo()
    ti._catalogo.cargado_en = ti._reloj()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            salida = []
            for texto, campos in archivos:
                res = await http.post(
                    "/api/v1/relacionados/cargar-archivo", data=campos,
                    files={"archivo": ("parte.jsonl", texto.encode("utf-8"), "application/json")},
                    headers={"Authorization": f"Bearer {create_access_token(admin_id)}"})
                salida.append(res)
            return salida
    finally:
        ti._catalogo = catalogo_antes
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)


def _partir(texto: str, por_parte: int) -> list[str]:
    """Como la pantalla (frontend/lib/precios/cargaEnPartes.ts): cada SKU
    entero en una parte y las líneas «quitar» (y las que no se pueden leer)
    en la última."""
    por_sku: dict[str, list[str]] = {}
    al_final = []
    for linea in texto.splitlines():
        try:
            fila = json.loads(linea)
        except ValueError:
            al_final.append(linea)
            continue
        if fila.get("quitar") is True or not str(fila.get("ti_sku") or "").strip():
            al_final.append(linea)
        else:
            por_sku.setdefault(str(fila["ti_sku"]).strip(), []).append(linea)
    grupos = list(por_sku.values())
    partes = [sum(grupos[i:i + por_parte], []) for i in range(0, len(grupos), por_parte)] or [[]]
    partes[-1] += al_final
    return ["\n".join(p) + "\n" for p in partes]


@con_base
def test_en_partes_deja_lo_mismo_y_avisa_una_vez():
    """El archivo grande llega en partes: queda lo mismo que de una vez, con
    un solo aviso de las «para revisar» (el de la última, con todas)."""
    fotos = []

    async def de_una_vez(Sesion):
        async with Sesion() as s:
            lista_id, admin_id, links = await _sembrar_casos(s)
            await s.commit()
        (res,) = await _subir(Sesion, admin_id, [(ARCHIVO_CASOS, {})])
        assert res.status_code == 201, res.text
        async with Sesion() as s:
            fotos.append((res.json(), await _foto(s, lista_id, links, admin_id), await _avisos(s, admin_id)))

    async def en_partes(Sesion):
        async with Sesion() as s:
            lista_id, admin_id, links = await _sembrar_casos(s)
            await s.commit()
        partes = _partir(ARCHIVO_CASOS, 3)
        assert len(partes) == 4
        respuestas, antes = [], 0
        for n, texto in enumerate(partes, start=1):
            (res,) = await _subir(Sesion, admin_id, [(texto, {"parte": n, "partes": len(partes),
                                                              "para_revisar_antes": antes})])
            assert res.status_code == 201, res.text
            antes += res.json()["para_revisar"]
            respuestas.append(res.json())
        async with Sesion() as s:
            fotos.append((respuestas, await _foto(s, lista_id, links, admin_id), await _avisos(s, admin_id)))
        # Una parte que no existe.
        (res,) = await _subir(Sesion, admin_id, [(partes[0], {"parte": 5, "partes": 4})])
        assert res.status_code == 400

    async def _avisos(s, user_id):
        return [n.mensaje for n in (await s.execute(select(Notificacion).where(
            Notificacion.user_id == user_id, Notificacion.origen_tipo == r.ORIGEN_PARA_REVISAR))).scalars().all()]

    correr(de_una_vez)
    correr(en_partes)
    (entera, foto_entera, avisos_entera), (partes, foto_partes, avisos_partes) = fotos
    assert foto_partes == foto_entera
    assert avisos_partes == avisos_entera == ["«Piloto relacionados»: 4 relaciones quedaron para revisar: Doña Tina "
                                              "no pudo ver las dos fotos. Están marcadas «para revisar» en Listas de "
                                              "monitoreo › Relacionadas."]
    for campo in ("relaciones", "productos", "para_revisar", "invalidas", "cantidad_no_estan", "quitados"):
        assert sum(p[campo] for p in partes) == entera[campo], campo
    assert [x for p in partes for x in p["no_estan"]] == entera["no_estan"]


# ── La medición (lenta: MEDIR_CARGA=1) ───────────────────────────────────────

lenta = pytest.mark.skipif(not (URL and os.environ.get("MEDIR_CARGA")),
                           reason="Medición lenta: correrla con MEDIR_CARGA=1 y TEST_DATABASE_URL")


@lenta
def test_medir_miles_de_skus_sobre_una_lista_de_25000():
    """Una lista de 25.000 productos de otras cadenas (10.000 de Tienda) y un
    archivo con 4.000 SKU (3.000 nuevos y 1.000 que ya estaban) y líneas
    «quitar». La carga de antes se mide con 15 SKU (tarda por SKU); la nueva,
    con el archivo entero. Imprime los tiempos."""
    azar = random.Random(20261209)
    cadenas = [("Ta-Ta", "tatauymontevideo", "https://www.tata.com.uy"), ("Disco", "101", "https://www.disco.com.uy"),
               ("ElDorado", "eldoradouy2099", "https://www.eldorado.com.uy"),
               ("FarmaShop", None, "https://tienda.farmashop.com.uy")]
    marcas = ["Conaprole", "Canarias", "Nevex", "Colgate", "Coca Cola", "Puritas", "Knorr", "Adria"]
    cosas = ["Leche Entera", "Yerba Mate", "Detergente", "Pasta Dental", "Refresco", "Agua", "Caldo", "Fideos"]
    tamanos = ["1 L", "500 g", "1 Kg", "2 L", "90 g", "350 ml"]

    def nombre():
        return f"{azar.choice(cosas)} {azar.choice(marcas)} {azar.choice(tamanos)}"

    filas_feed = ["id;title;price;sale_price;image_link;gtin;brand"]
    for n in range(14_000):
        filas_feed.append(f'{100000 + n};"{nombre()}";"UYU {azar.randint(40, 900)}";;;;"{azar.choice(marcas)}"')
    cat = ti.leer_catalogo(io.StringIO("\r\n".join(filas_feed) + "\r\n", newline=""))

    def par(n):
        tienda, sucursal, web = cadenas[n % len(cadenas)]
        return _pub(tienda, str(n), nombre(), f"{web}/producto-{n}/p", float(azar.randint(40, 900)), sucursal)

    async def prueba(Sesion):
        async with Sesion() as s:
            admin = await _persona(s)
            lista = Watchlist(user_id=admin.id, nombre="Medición", tipo="relacionada",
                              fecha_inicio=datetime(2026, 12, 9).date())
            s.add(lista)
            await s.flush()
            await s.execute(insert(Relacion), [
                {"watchlist_id": lista.id, "ti_sku": str(100000 + n), "ti_nombre": nombre(), "cantidad": 1.0,
                 "creado_por_id": admin.id} for n in range(10_000)])
            rel_de = dict((await s.execute(select(Relacion.ti_sku, Relacion.id)
                                           .where(Relacion.watchlist_id == lista.id))).all())
            items = []
            for k in range(25_000):     # el producto k de las cadenas es del SKU 100000 + k % 10.000
                p = par(k)
                items.append({"watchlist_id": lista.id, "tienda": p["tienda"], "sku": p["sku"], "nombre": p["nombre"],
                              "termino_busqueda": p["nombre"], "url": p["url"], "precio_actual": p["precio"],
                              "moneda": "UYU", "sucursal_id": p["sucursal_id"],
                              "relacion_id": rel_de[str(100000 + k % 10_000)], "como": "codigo", "coincidencia": 90})
            for desde in range(0, len(items), 5000):
                await s.execute(insert(WatchlistItem), items[desde:desde + 5000])
            await s.commit()
            lista_id, admin_id = lista.id, admin.id

        lineas = []
        for n in range(3_000):          # productos de Tienda nuevos, con 2 o 3 pares nuevos
            for k in range(azar.choice([2, 3])):
                lineas.append(_linea(str(110000 + n), par(30_000 + 3 * n + k), como=azar.choice(["codigo", "ia", "foto"])))
        for n in range(1_000):          # productos que ya estaban: se vuelven a traer
            lineas.append(_linea(str(100000 + n), par(n), como="ia", imagen="https://img.test/x.jpg"))
        for n in range(50):
            lineas.append(_quitar(str(100000 + n), cadenas[n % len(cadenas)][0], str(n)))
        texto = "\n".join(lineas) + "\n"
        validos, a_quitar, _ = _leer(texto)

        async with Sesion() as s:
            lista = await s.get(Watchlist, lista_id)
            de_antes = dict(list(validos.items())[:15])
            t = time.perf_counter()
            await _de_a_uno(s, lista, de_antes, {}, cat, admin_id, TOPE_PRODUCTOS)
            por_sku_antes = (time.perf_counter() - t) / len(de_antes)
            await s.rollback()

        async with Sesion() as s:
            lista = await s.get(Watchlist, lista_id)
            t = time.perf_counter()
            plan = await carga.cargar(s, lista, validos, a_quitar, cat, user_id=admin_id,
                                      tope_por_relacion=TOPE_PRODUCTOS)
            await s.commit()
            ahora = time.perf_counter() - t

        print(f"\nCarga de antes: {por_sku_antes:.2f} s por SKU "
              f"(el archivo de {len(validos):,} SKU: ~{por_sku_antes * len(validos) / 60:.0f} min)")
        print(f"Carga en lote: {len(validos):,} SKU, {plan.productos:,} productos, {plan.quitados} quitados, "
              f"en {ahora:.1f} s ({ahora / len(validos) * 1000:.1f} ms por SKU)")
        assert plan.relaciones == 4_000 and plan.quitados == 50
        assert ahora < 60
    correr(prueba)
