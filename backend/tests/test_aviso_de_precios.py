"""El aviso único de los cambios de precio (Ivan, 28/12/2026: «si hay 900
productos que cambiaron de precio, la campanita me muestra una notificación por
cada uno (…) tenés que armar una notificación única que me lleva a una lista de
productos formada por esa notificación»). Ver app/services/aviso_de_precios.py.

Primero sin base: la frase. Después, con Postgres (TEST_DATABASE_URL; sin eso
se saltea), por la API: el número, el aviso, su lista, leerlo y lo que llega
después; y que el contador no vuelva a bajar los avisos de precio.
"""
import os
from datetime import datetime, timedelta, timezone

import pytest

from app.services import aviso_de_precios as adp

HOY = datetime(2026, 12, 28, 11, 0, tzinfo=timezone.utc)


# ── La frase ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("productos, suben, bajan, desde, frase", [
    (420, 232, 188, HOY, "420 productos de tus listas cambiaron de precio: 232 subieron y 188 bajaron."),
    (3221, 1600, 1600, HOY, "3.221 productos de tus listas cambiaron de precio: 1.600 subieron, 1.600 bajaron y 21 cambiaron de moneda."),
    (900, 500, 400, HOY - timedelta(days=3),
     "900 productos de tus listas cambiaron de precio desde el 25/12: 500 subieron y 400 bajaron."),
    (1, 1, 0, HOY, "1 producto de tus listas subió de precio."),
    (1, 0, 1, HOY, "1 producto de tus listas bajó de precio."),
    (1, 0, 0, HOY, "1 producto de tus listas cambió de moneda."),
    (5, 5, 0, HOY, "5 productos de tus listas subieron de precio."),
    (5, 0, 5, HOY, "5 productos de tus listas bajaron de precio."),
    (5, 0, 0, HOY, "5 productos de tus listas cambiaron de moneda."),
    # Las 23 del 27 y las 8 del 28 en Uruguay son dos días; la 1:30 de Greenwich del 28 todavía es el 27.
    (2, 1, 1, datetime(2026, 12, 28, 1, 30, tzinfo=timezone.utc),
     "2 productos de tus listas cambiaron de precio desde el 27/12: 1 subió y 1 bajó."),
])
def test_la_frase(productos, suben, bajan, desde, frase):
    assert adp.mensaje(productos, suben, bajan, desde, HOY) == frase


# ── Con la base ─────────────────────────────────────────────────────────────

con_base = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="Falta TEST_DATABASE_URL")
if os.environ.get("TEST_DATABASE_URL"):
    from sqlalchemy import event, func, select, update

    from app.models.notificacion import Notificacion
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial as Historial
    from tests.test_avisos_a_eleccion import API, Cliente as _Cliente, correr

    class Cliente(_Cliente):
        async def post(self, ruta, **kw):
            return await self.http.post(API + ruta, headers=self.headers, **kw)


async def _cambio(d, quienes, item, precio, cuando, moneda="UYU", tipo=None, veces=1):
    """Lo que deja el chequeo cuando cambia un precio: el historial y un aviso
    por persona, del mismo momento. `veces`: otro servidor hizo lo mismo."""
    async with d.Sesion() as s:
        it = await s.get(WatchlistItem, item.id)
        tipo = tipo or ("precio_sube" if precio > it.precio_actual else "precio_baja")
        for v in range(veces):
            momento = cuando + timedelta(minutes=v)
            s.add(Historial(watchlist_item_id=it.id, precio=precio, moneda=moneda, sucursal_id=it.sucursal_id,
                            checked_at=momento))
            for u in quienes:
                s.add(Notificacion(user_id=u.id, tipo=tipo, mensaje=f"{it.nombre} cambió", watchlist_item_id=it.id,
                                   created_at=momento))
            await s.flush()
        it.precio_actual, it.moneda = precio, moneda
        await s.commit()


async def _de_antes(d, *items):
    async with d.Sesion() as s:
        for it in items:
            s.add(Historial(watchlist_item_id=it.id, precio=it.precio_actual, moneda="UYU", sucursal_id=it.sucursal_id,
                            checked_at=HOY - timedelta(days=9)))
        await s.commit()


async def _numero(c):
    return (await c.get("/notificaciones/no-leidas/count")).json()["count"]


async def _lista(c, aviso, **mas):
    de, hasta = aviso["origen_ref"].split("-")
    r = await c.get("/watchlist/cambios/productos", params={"de": de, "hasta": hasta, **mas})
    assert r.status_code == 200, r.text
    return r.json()


@con_base
def test_muchos_productos_son_un_aviso_y_abre_su_lista():
    async def prueba(d):
        santi, lucia, tomas = Cliente(d.http, d.santi), Cliente(d.http, d.lucia), Cliente(d.http, d.tomas)
        await _de_antes(d, d.item_coca, d.item_pepsi, d.item_galletitas)
        # Ayer cambió la Coca; hoy, la Coca otra vez (y otro servidor lo repitió), la Pepsi y las galletitas.
        await _cambio(d, [d.santi, d.lucia], d.item_coca, 90, HOY - timedelta(days=1))
        await _cambio(d, [d.santi, d.lucia], d.item_coca, 95, HOY, veces=2)
        await _cambio(d, [d.santi, d.lucia], d.item_pepsi, 80, HOY)
        await _cambio(d, [d.santi], d.item_galletitas, 3, HOY, moneda="USD", tipo="precio_cambio")

        assert await _numero(santi) == 1
        assert await _numero(lucia) == 1
        assert await _numero(tomas) == 0
        assert (await tomas.get("/notificaciones")).json() == []

        (aviso,) = (await santi.get("/notificaciones")).json()
        assert aviso["tipo"] == aviso["origen_tipo"] == "precios_cambiaron" and aviso["leida"] is False
        assert aviso["mensaje"] == ("3 productos de tus listas cambiaron de precio desde el 27/12: "
                                    "1 subió, 1 bajó y 1 cambió de moneda.")

        lista = await _lista(santi, aviso)
        assert (lista["total"], lista["suben"], lista["bajan"], lista["otros"]) == (3, 1, 1, 1)
        assert (lista["desde"], lista["ultimo"], lista["paginas"]) == ("2026-12-27", "2026-12-28", 1)
        como = {p["nombre"]: (p["antes"], p["precio"], p["moneda"], p["precio_hoy"]) for p in lista["productos"]}
        assert como == {
            # De 90 a 95, aunque el historial tenga el 95 dos veces.
            "Coca-Cola 2 L Ta-Ta": ({"precio": 90.0, "moneda": "UYU"}, 95.0, "UYU", None),
            "Pepsi 2 L Ta-Ta": ({"precio": 100.0, "moneda": "UYU"}, 80.0, "UYU", None),
            "Galletitas Maria": ({"precio": 100.0, "moneda": "UYU"}, 3.0, "USD", None),
        }
        assert [p["nombre"] for p in lista["productos"]] == sorted(como)
        # A Lucía le compartieron una sola lista: las galletitas no están.
        (de_lucia,) = (await lucia.get("/notificaciones")).json()
        assert {p["nombre"] for p in (await _lista(lucia, de_lucia))["productos"]} == {
            "Coca-Cola 2 L Ta-Ta", "Pepsi 2 L Ta-Ta"}
        # El aviso de otro no muestra nada.
        assert (await _lista(tomas, aviso))["total"] == 0

    correr(prueba)


@con_base
def test_leerlo_lo_vacia_y_lo_que_cambia_despues_arma_otro():
    async def prueba(d):
        santi, lucia = Cliente(d.http, d.santi), Cliente(d.http, d.lucia)
        await _de_antes(d, d.item_coca, d.item_pepsi)
        await _cambio(d, [d.santi, d.lucia], d.item_coca, 90, HOY - timedelta(days=1))
        await _cambio(d, [d.santi, d.lucia], d.item_pepsi, 80, HOY)
        async with d.Sesion() as s:  # un aviso de otra cosa: se cuenta aparte y no se toca
            s.add(Notificacion(user_id=d.santi.id, tipo="relaciones_para_revisar", mensaje="Hay para revisar",
                               origen_tipo="relaciones_para_revisar", origen_ref="1", created_at=HOY))
            await s.commit()
        assert await _numero(santi) == 2
        aviso = next(n for n in (await santi.get("/notificaciones")).json() if n["tipo"] == adp.TIPO)

        # Mientras lo mira entra otro cambio: ese no lo vio, queda para el próximo.
        await _cambio(d, [d.santi, d.lucia], d.item_coca, 70, HOY + timedelta(hours=1))
        assert (await santi.post(f"/notificaciones/{aviso['id']}/marcar-leida")).status_code == 200
        assert await _numero(santi) == 2 and await _numero(lucia) == 1
        de_precios = [n for n in (await santi.get("/notificaciones")).json() if n["tipo"] == adp.TIPO]
        assert [(n["leida"], n["mensaje"]) for n in de_precios] == [
            (False, "1 producto de tus listas bajó de precio."),   # el nuevo
            (True, "1 producto de tus listas bajó de precio."),    # lo leído, uno por día: hoy la Pepsi
            (True, "1 producto de tus listas bajó de precio."),    # y ayer la Coca
        ]
        # El link que abrió sigue mostrando lo mismo: el precio que se avisó y, al lado, el de hoy.
        coca, pepsi = (await _lista(santi, aviso))["productos"]
        assert (coca["antes"]["precio"], coca["precio"], coca["precio_hoy"]) == (100.0, 90.0, 70.0)
        assert (pepsi["precio"], pepsi["precio_hoy"]) == (80.0, None)

        assert (await santi.post("/notificaciones/marcar-todas-leidas")).status_code == 200
        assert await _numero(santi) == 0 and await _numero(lucia) == 1
        # Marcar el de otra persona no existe.
        assert (await santi.post(f"/notificaciones/{(await lucia.get('/notificaciones')).json()[0]['id']}/marcar-leida")
                ).status_code == 404

    correr(prueba)


@con_base
def test_lo_que_ya_no_ve_no_se_cuenta_ni_se_muestra():
    async def prueba(d):
        santi, lucia = Cliente(d.http, d.santi), Cliente(d.http, d.lucia)
        await _cambio(d, [d.santi, d.lucia], d.item_coca, 90, HOY)
        await _cambio(d, [d.santi, d.lucia], d.item_pepsi, 90, HOY)
        (aviso,) = (await lucia.get("/notificaciones")).json()
        # Sin historial de antes, no inventa un «antes».
        assert [p["antes"] for p in (await _lista(lucia, aviso))["productos"]] == [None, None]
        # Se borra un producto de la lista: queda el otro.
        assert (await santi.delete(f"/watchlist/items/{d.item_pepsi.id}")).status_code == 204
        assert (await _lista(lucia, aviso))["total"] == 1
        # Le dejan de compartir la lista: ni aviso, ni número, ni productos.
        assert (await santi.delete(f"/watchlist/{d.relacionada.id}/compartir/{d.lucia.id}")).status_code == 204
        assert await _numero(lucia) == 0
        assert (await lucia.get("/notificaciones")).json() == []
        assert (await _lista(lucia, aviso))["productos"] == []
        # Sin el permiso de las listas, tampoco, y la lista contesta 403.
        async with d.Sesion() as s:
            from app.models.user import User
            await s.execute(update(User).where(User.id == d.santi.id).values(permissions=["precios.search"]))
            await s.commit()
        assert await _numero(santi) == 0
        assert (await santi.get("/notificaciones")).json() == []
        r = await santi.get("/watchlist/cambios/productos", params={"de": 1, "hasta": 9})
        assert r.status_code == 403

    correr(prueba)


@con_base
def test_de_a_paginas_y_con_un_rango_raro():
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        cuantos = adp.POR_PAGINA + 30
        async with d.Sesion() as s:
            items = [WatchlistItem(watchlist_id=d.monitoreo.id, tienda="Ta-Ta", nombre=f"Producto {i:03}",
                                   termino_busqueda="x", url="https://x.test", precio_actual=100, moneda="UYU")
                     for i in range(cuantos)]
            s.add_all(items)
            await s.flush()
            s.add_all([Notificacion(user_id=d.santi.id, tipo="precio_sube", mensaje="x", watchlist_item_id=i.id,
                                    created_at=HOY) for i in items])
            await s.commit()
        (aviso,) = (await santi.get("/notificaciones")).json()
        assert aviso["mensaje"] == f"{cuantos} productos de tus listas subieron de precio."
        uno, dos = await _lista(santi, aviso), await _lista(santi, aviso, pagina=2)
        assert (uno["paginas"], len(uno["productos"]), len(dos["productos"])) == (2, adp.POR_PAGINA, 30)
        nombres = [p["nombre"] for p in uno["productos"] + dos["productos"]]
        assert nombres == [f"Producto {i:03}" for i in range(cuantos)]
        assert (await _lista(santi, aviso, pagina=999))["pagina"] == 2  # más allá del final, la última
        for malo in ({"de": 0, "hasta": 5}, {"de": 1}, {"de": "x", "hasta": 5}, {"de": 1, "hasta": 2**31}):
            assert (await santi.get("/watchlist/cambios/productos", params=malo)).status_code == 422
        assert (await santi.get("/watchlist/cambios/productos", params={"de": 9, "hasta": 3})).json()["total"] == 0

    correr(prueba)


@con_base
def test_el_contador_no_baja_los_avisos_de_precio():
    """Lo que más salía de Supabase (28/12/2026): cada minuto y por cada
    pestaña abierta, todas las filas sin leer de la persona."""
    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        async with d.Sesion() as s:
            s.add_all([Notificacion(user_id=d.santi.id, tipo="precio_sube", mensaje="x" * 80,
                                    watchlist_item_id=d.item_coca.id, created_at=HOY) for _ in range(500)])
            await s.commit()
            motor = s.bind.engine.sync_engine
        filas = []

        def anotar(conn, cursor, sentencia, parametros, contexto, muchas):
            if "notificaciones" in sentencia:
                filas.append(cursor.rowcount)

        event.listen(motor, "after_cursor_execute", anotar)
        try:
            assert await _numero(santi) == 1
        finally:
            event.remove(motor, "after_cursor_execute", anotar)
        assert filas and sum(filas) <= 1, filas

    correr(prueba)


@con_base
def test_el_mail_del_resumen_sigue_igual_aunque_ya_lo_haya_leido(monkeypatch):
    from app.services import avisos_por_mail as apm
    monkeypatch.setattr(apm, "_PAUSA_ENTRE_MAILS", 0)
    apm.chequeo_de_precios(False)

    async def prueba(d):
        santi = Cliente(d.http, d.santi)
        ahora = datetime.now(timezone.utc)
        await _cambio(d, [d.santi], d.item_coca, 90, ahora - timedelta(hours=1))
        await _cambio(d, [d.santi], d.item_pepsi, 120, ahora - timedelta(hours=1))
        (aviso,) = (await santi.get("/notificaciones")).json()
        await santi.post(f"/notificaciones/{aviso['id']}/marcar-leida")
        enviados = []

        async def enviar(to, asunto, html, texto):
            enviados.append((to, asunto))

        async with d.Sesion() as s:
            await apm.mandar_resumenes_de_precios(s, ahora, True, enviar)
        assert enviados == [(d.santi.email, "Cambiaron 2 precios en tus listas")]
        async with d.Sesion() as s:  # las filas siguen siendo una por producto
            assert (await s.execute(select(func.count()).select_from(Notificacion).where(
                Notificacion.user_id == d.santi.id))).scalar_one() == 2

    correr(prueba)
