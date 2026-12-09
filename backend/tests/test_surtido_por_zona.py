"""«Mi surtido» en una zona (Ivan, 09/12/2026: vive en el Centro, trabaja en
Carrasco y prefiere ir a comprar): la sucursal de Disco, Devoto y Géant
cercana a cada zona y el precio de cada producto de la lista ahí, con todo
el surtido en un pedido a GDU. Ver app/services/surtido_por_zona.py.

La API de precios de GDU se reemplaza con respuestas armadas como las de
verdad: nada sale a internet. Los productos y lo que tenía cada sucursal son
los de «Mi surtido» del 09/12/2026 (Express San José, la Devoto más cercana
al Centro, tenía 10 de 17).

Al final, la API con una base Postgres (TEST_DATABASE_URL; sin eso se saltea).
"""
import asyncio
import os
import uuid
from datetime import datetime, timezone

import pytest

from app.services import surtido_por_zona as spz
from app.services.scraper import gdu_rest as gdu

CENTRO, CARRASCO = spz.ZONAS["centro"], spz.ZONAS["carrasco"]


def _registro(sucursal: str, sku: str, precio: float, normal: float | None = None) -> dict:
    """Un registro de la API de precios de GDU (products-prices/active)."""
    return {"priceListId": sucursal, "productId": sku,
            "price": {"currentPrice": precio, "normalPrice": normal if normal is not None else precio}}


@pytest.fixture
def gdu_de_mentira(monkeypatch):
    """La API de precios de GDU, con lo que diga cada prueba en `precios`
    ({sku: [registros]}); anota cada pedido (los SKU que se pidieron)."""
    estado = {"precios": {}, "pedidos": []}

    def precios_batch(session, ids):
        assert len(ids) <= gdu._PRICE_BATCH
        estado["pedidos"].append(list(ids))
        return [r for sku in ids for r in estado["precios"].get(sku, [])]

    monkeypatch.setattr(gdu, "_get_jwt", lambda cache_dir, force_refresh=False: "jwt-de-prueba")
    monkeypatch.setattr(gdu, "_get_prices_batch", precios_batch)
    monkeypatch.setattr(spz, "_cache", spz.OrderedDict())
    return estado


def _item(id_, relacion, tienda, sku, moneda="UYU"):
    return {"id": id_, "relacion_id": relacion, "tienda": tienda, "sku": sku, "moneda": moneda}


# ── Dónde está cada sucursal ─────────────────────────────────────────────────

def test_las_sucursales_salen_del_json_de_gdu_con_su_lugar():
    disco = {s["id"]: s for s in spz.sucursales_de("Disco")}
    assert disco["117"]["nombre"] == "Disco Calle Maldonado"
    assert "199" not in disco   # «Disco 199» viene en 0,0: no tiene lugar
    assert "3099" not in {s["id"] for s in spz.sucursales_de("Devoto")}
    assert {s["id"] for s in spz.sucursales_de("Geant")} == {"1501", "5201"}
    assert spz.sucursales_de("Ta-Ta") == []   # un solo precio en Montevideo


def test_la_distancia_en_km():
    disco = {s["id"]: s for s in spz.sucursales_de("Disco")}
    devoto = {s["id"]: s for s in spz.sucursales_de("Devoto")}
    calle_maldonado = spz.distancia_km(CENTRO.lat, CENTRO.lon, disco["117"]["lat"], disco["117"]["lon"])
    fresh_carrasco = spz.distancia_km(CARRASCO.lat, CARRASCO.lon, devoto["3004"]["lat"], devoto["3004"]["lon"])
    assert round(calle_maldonado, 1) == 0.5 and round(fresh_carrasco, 1) == 1.0
    assert spz.distancia_km(CENTRO.lat, CENTRO.lon, CENTRO.lat, CENTRO.lon) == 0


# ── Qué sucursal ─────────────────────────────────────────────────────────────

def test_la_mas_cercana_de_las_que_tienen_mas_productos():
    # En el Centro: Express San José (0,36 km) tiene 10; Express Canelones (0,38 km) y Devoto Express 9 (0,48 km), 17.
    elegida = spz.elegir_sucursal("Devoto", CENTRO, {"3132": 10, "3121": 17, "3109": 17})
    assert (elegida["id"], elegida["nombre"], round(elegida["km"], 1)) == ("3121", "Express Canelones", 0.4)
    # Sin Express Canelones, la siguiente con todo: Devoto Express 9 (no la que está más cerca con menos).
    assert spz.elegir_sucursal("Devoto", CENTRO, {"3132": 10, "3109": 17})["nombre"] == "Devoto Express 9"
    # A igual cantidad, la más cercana.
    assert spz.elegir_sucursal("Disco", CENTRO, {"117": 17, "121": 17, "103": 17})["nombre"] == "Disco Calle Maldonado"


def test_las_que_no_tienen_precio_no_cuentan_y_lejos_tampoco():
    # Una sucursal sin ningún producto con precio (Disco Fernández Crespo, a 1,5 km) no se elige.
    assert spz.elegir_sucursal("Disco", CENTRO, {"106": 0, "103": 3})["id"] == "103"
    # Géant Parque Roosevelt queda a 16 km del Centro: se elige Nuevocentro (4,6 km) aunque tenga uno menos.
    assert spz.elegir_sucursal("Geant", CENTRO, {"1501": 16, "5201": 17})["nombre"] == "Géant Nuevocentro"
    # Si no hay ninguna a menos de RADIO_KM, la más cercana.
    assert spz.elegir_sucursal("Geant", CENTRO, {"5201": 17})["nombre"] == "Géant Parque Roosevelt"
    assert spz.elegir_sucursal("Disco", CENTRO, {}) is None


# ── El surtido en la zona ────────────────────────────────────────────────────

LECHE, ARROZ, HUEVOS = "240512", "123456", "777001"
ITEMS = [
    _item(1, 10, "Disco", LECHE), _item(2, 11, "Disco", ARROZ), _item(3, 12, "Disco", HUEVOS),
    _item(4, 10, "Devoto", LECHE), _item(5, 11, "Devoto", ARROZ), _item(6, 12, "Devoto", HUEVOS),
    _item(7, 10, "Geant", LECHE), _item(8, 11, "Geant", ARROZ),
    _item(9, 10, "Ta-Ta", "1000049917"),   # Ta-Ta: un solo precio en Montevideo, no se pide
    _item(10, None, "Disco", "999"),       # sin producto de Tienda: no es del surtido
]
PRECIOS = {
    LECHE: [_registro("117", LECHE, 33), _registro("121", LECHE, 34), _registro("3132", LECHE, 35),
            _registro("3121", LECHE, 36), _registro("3006", LECHE, 37), _registro("3004", LECHE, 37),
            _registro("1501", LECHE, 32), _registro("5201", LECHE, 31), _registro("104", LECHE, 38)],
    ARROZ: [_registro("117", ARROZ, 42, 45), _registro("121", ARROZ, 42), _registro("3121", ARROZ, 44),
            _registro("3006", ARROZ, 41), _registro("3004", ARROZ, 41), _registro("1501", ARROZ, 40),
            _registro("5201", ARROZ, 39), _registro("104", ARROZ, 43)],
    # Los huevos no están en Express San José ni en Calle Maldonado.
    HUEVOS: [_registro("121", HUEVOS, 169), _registro("3121", HUEVOS, 175), _registro("3006", HUEVOS, 172),
             _registro("104", HUEVOS, 171)],
}


def test_en_el_centro_cada_cadena_con_su_sucursal_y_un_solo_pedido(gdu_de_mentira):
    gdu_de_mentira["precios"] = PRECIOS
    r = spz.surtido_en_zona("centro", ITEMS)
    assert r["zona"] == "centro" and r["zona_nombre"] == "Centro"
    cadenas = {c["tienda"]: c for c in r["cadenas"]}
    assert list(cadenas) == ["Disco", "Devoto", "Geant"]   # Ta-Ta queda como está en la lista
    # Disco: Calle Maldonado no tiene los huevos; Ejido, 30 metros más allá, tiene los tres.
    assert (cadenas["Disco"]["sucursal_nombre"], cadenas["Disco"]["km"]) == ("Disco Ejido", 0.55)
    assert [(p["item_id"], p["precio"]) for p in cadenas["Disco"]["items"]] == [(1, 34), (2, 42), (3, 169)]
    # Devoto: Express Canelones (Express San José, más cerca, no tiene arroz ni huevos).
    assert cadenas["Devoto"]["sucursal_nombre"] == "Express Canelones"
    assert (cadenas["Devoto"]["productos"], cadenas["Devoto"]["con_precio"]) == (3, 3)
    # Géant: Nuevocentro, con la oferta (y el precio de antes).
    assert cadenas["Geant"]["sucursal_nombre"] == "Géant Nuevocentro"
    assert [(p["precio"], p["moneda"]) for p in cadenas["Geant"]["items"]] == [(32, "UYU"), (40, "UYU")]
    # Un pedido para todo el surtido: los tres productos (sin repetir, sin el de Ta-Ta ni el suelto).
    assert [sorted(p) for p in gdu_de_mentira["pedidos"]] == [sorted([LECHE, ARROZ, HUEVOS])]


def test_en_carrasco_lo_que_no_venden_ahi_va_sin_precio_y_no_se_vuelve_a_pedir(gdu_de_mentira):
    gdu_de_mentira["precios"] = PRECIOS
    spz.surtido_en_zona("centro", ITEMS)
    r = spz.surtido_en_zona("carrasco", ITEMS)
    cadenas = {c["tienda"]: c for c in r["cadenas"]}
    assert cadenas["Devoto"]["sucursal_nombre"] == "Devoto Santa Mónica"
    assert cadenas["Disco"]["sucursal_nombre"] == "Disco Fresh Market Legrand"
    assert cadenas["Geant"]["sucursal_nombre"] == "Géant Parque Roosevelt"
    assert [p["precio"] for p in cadenas["Geant"]["items"]] == [31, 39]
    assert len(gdu_de_mentira["pedidos"]) == 1   # pasar de Centro a Carrasco sale del caché


def test_una_cadena_sin_ningun_precio_le_falta_todo(gdu_de_mentira):
    gdu_de_mentira["precios"] = {}
    r = spz.surtido_en_zona("centro", [_item(1, 10, "Disco", LECHE)])
    disco = r["cadenas"][0]
    assert (disco["sucursal_nombre"], disco["con_precio"]) == ("Disco Calle Maldonado", 0)
    assert disco["items"] == [{"item_id": 1, "precio": None, "precio_lista": None, "moneda": "UYU"}]


def test_mas_de_cien_productos_van_de_a_cien(gdu_de_mentira):
    skus = [str(500000 + i) for i in range(150)]
    gdu_de_mentira["precios"] = {s: [_registro("117", s, 10)] for s in skus}
    r = spz.surtido_en_zona("centro", [_item(i, i, "Disco", s) for i, s in enumerate(skus)])
    assert [len(p) for p in gdu_de_mentira["pedidos"]] == [100, 50]
    assert r["cadenas"][0]["con_precio"] == 150


def test_lo_que_gdu_vende_en_dolares_va_en_dolares(gdu_de_mentira, monkeypatch):
    tele = "888001"
    gdu_de_mentira["precios"] = {tele: [_registro("117", tele, 29123.55)]}
    monkeypatch.setattr(gdu, "tasas_gdu", lambda cache_dir: gdu.TasasGdu({"117": 39.95}, {"Disco": 39.95, "*": 39.95}))
    r = spz.surtido_en_zona("centro", [_item(1, 10, "Disco", tele, moneda="USD")])
    p = r["cadenas"][0]["items"][0]
    assert (p["precio"], p["moneda"]) == (729.0, "USD")


def test_la_zona_tiene_que_existir():
    with pytest.raises(KeyError):
        spz.surtido_en_zona("punta-del-este", [])


# ── La API ───────────────────────────────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


@con_base
def test_la_api_de_la_zona(gdu_de_mentira):
    import httpx
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.relacion import Relacion
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_share import WatchlistShare

    gdu_de_mentira["precios"] = PRECIOS

    async def correr():
        engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
        conn = await engine.connect()
        trans = await conn.begin()
        Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")

        async def get_db_de_prueba():
            async with Sesion() as s:
                yield s
                await s.commit()

        app.dependency_overrides[get_db] = get_db_de_prueba
        limite_antes, limiter.enabled = limiter.enabled, False
        try:
            async with Sesion() as s:
                sufijo, ahora = uuid.uuid4().hex[:8], datetime.now(timezone.utc)

                def persona(nombre, permisos):
                    u = User(email=f"{nombre}.{sufijo}@prueba-zona.test", full_name=nombre,
                             hashed_password=hash_password("Clave-de-prueba-1"), permissions=permisos,
                             mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                             must_change_password=False, password_changed_at=ahora)
                    s.add(u)
                    return u

                ivan, compartida, otra, sin_permiso = (persona("ivan", ["precios.listas"]), persona("santi", ["precios.listas"]),
                                                       persona("otra", ["precios.listas"]), persona("nadie", []))
                await s.flush()
                lista = Watchlist(user_id=ivan.id, nombre="Mi surtido", fecha_inicio=ahora.date(), tipo="relacionada")
                s.add(lista)
                await s.flush()
                s.add(WatchlistShare(watchlist_id=lista.id, user_id=compartida.id))
                ids = {}
                for n, sku, nombre in ((10, LECHE, "Leche"), (11, ARROZ, "Arroz"), (12, HUEVOS, "Huevos")):
                    rel = Relacion(watchlist_id=lista.id, ti_sku=f"{n}{sufijo[:4]}", ti_nombre=nombre, creado_por_id=ivan.id)
                    s.add(rel)
                    await s.flush()
                    for tienda in ("Disco", "Devoto", "Ta-Ta"):
                        it = WatchlistItem(watchlist_id=lista.id, tienda=tienda, sku=sku, nombre=f"{nombre} {tienda}",
                                           termino_busqueda=sku, url="https://www.disco.com.uy/product/p/1",
                                           precio_actual=1, moneda="UYU", relacion_id=rel.id)
                        s.add(it)
                        await s.flush()
                        ids[(tienda, nombre)] = it.id
                await s.commit()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
                def como(u):
                    return {"Authorization": f"Bearer {create_access_token(u.id)}"}

                ruta = f"/api/v1/relacionados/lista/{lista.id}/zona/centro"
                r = await http.get(ruta, headers=como(ivan))
                assert r.status_code == 200, r.text
                cadenas = {c["tienda"]: c for c in r.json()["cadenas"]}
                assert set(cadenas) == {"Disco", "Devoto"}   # Ta-Ta no se pide
                assert cadenas["Disco"]["sucursal_nombre"] == "Disco Ejido"
                assert {p["item_id"]: p["precio"] for p in cadenas["Disco"]["items"]} == {
                    ids[("Disco", "Leche")]: 34, ids[("Disco", "Arroz")]: 42, ids[("Disco", "Huevos")]: 169}
                assert (await http.get(ruta, headers=como(compartida))).status_code == 200   # compartida: la ve
                assert (await http.get(ruta, headers=como(otra))).status_code == 404       # ajena: no existe
                assert (await http.get(ruta, headers=como(sin_permiso))).status_code == 403
                assert (await http.get(f"/api/v1/relacionados/lista/{lista.id}/zona/pocitos",
                                       headers=como(ivan))).status_code == 404
        finally:
            limiter.enabled = limite_antes
            app.dependency_overrides.pop(get_db, None)
            await trans.rollback()
            await conn.close()
            await engine.dispose()

    asyncio.run(correr())
