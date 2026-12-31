"""La historia al Drive de punta a punta con una base de verdad (TEST_DATABASE_URL; sin ella se saltean, el CI las
corre): mover lo viejo de cada tabla (y nada de lo que se tiene que quedar), una sola vez, y que las pantallas que
leen lo viejo muestren LO MISMO antes y después de mover (la lista de un aviso de precios, el uso de IA, la
auditoría, los cambios de precio de «El mes», el Excel de una lista finalizada), o lo de la base con el aviso si el
Drive no contesta. El Drive es el de mentira del almacén (EnMemoria): ninguna prueba sale a Google."""
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.services import almacen, historia

URL = os.environ.get("TEST_DATABASE_URL")
UTC = timezone.utc

if URL:
    from sqlalchemy import func, select

    from app.models.ai_usage_log import AIUsageLog
    from app.models.audit_log import AuditLog
    from app.models.notificacion import Notificacion
    from app.models.salud_plataforma import SaludCorrida
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from app.services import aviso_de_precios, ecosistema_mes, historia_lectores, listas_livianas, relacionados
    from test_tablero_agencia_api import Cliente, correr

_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


def callado(*_a, **_k):
    return None


@pytest.fixture(autouse=True)
def _limpio():
    historia.olvidar()
    yield
    historia.olvidar()


async def _quedan(d, modelo, ids) -> set:
    async with d.Sesion() as s:
        return set((await s.execute(select(modelo.id).where(modelo.id.in_(list(ids))))).scalars())


async def _mover(d, alm, corto):
    return await historia.mover_tabla(alm, historia.POR_NOMBRE[corto], True, sesiones=d.Sesion, avisar=callado)


async def _lista(d, dias_atras: int, productos: int):
    async with d.Sesion() as s:
        w = Watchlist(user_id=d.promo.id, nombre=f"Lista vieja {d.sufijo}", estado="finalizada",
                      created_at=datetime.now(UTC) - timedelta(days=dias_atras))
        s.add(w)
        await s.flush()
        items = [WatchlistItem(watchlist_id=w.id, tienda="Disco", nombre=f"Producto {i} {d.sufijo}", sku=f"S{i}",
                               termino_busqueda="x", url=f"https://x/{i}", moneda="$", precio_actual=100.0 + i)
                 for i in range(productos)]
        s.add_all(items)
        await s.commit()
        return w, [i.id for i in items]


@_con_base
def test_los_avisos_de_precio_viejos_van_al_drive_y_la_lista_del_aviso_muestra_lo_mismo():
    async def prueba(d):
        donde = almacen.EnMemoria()
        alm = almacen.usar(donde)
        viejo = datetime.now(UTC) - timedelta(days=40)
        w, items = await _lista(d, 60, 3)
        async with d.Sesion() as s:
            for n, it in enumerate(items):
                s.add(WatchlistPrecioHistorial(watchlist_item_id=it, precio=90.0, moneda="$",
                                               checked_at=viejo - timedelta(days=1)))
                s.add(WatchlistPrecioHistorial(watchlist_item_id=it, precio=100.0 + n, moneda="$", checked_at=viejo))
            viejos = [Notificacion(user_id=d.promo.id, tipo="precio_sube", mensaje="sube", watchlist_item_id=it,
                                   created_at=viejo, leida=True, mail_pendiente=False) for it in items]
            se_quedan = [
                Notificacion(user_id=d.promo.id, tipo="calendario_tarea", mensaje="tarea", created_at=viejo,
                             mail_pendiente=False, origen_tipo="calendario_tarea", origen_ref=f"x:{d.sufijo}"),
                Notificacion(user_id=d.promo.id, tipo="precio_baja", mensaje="por mail", watchlist_item_id=items[0],
                             created_at=viejo, mail_pendiente=True),
                Notificacion(user_id=d.promo.id, tipo="precio_baja", mensaje="de hoy", watchlist_item_id=items[1],
                             mail_pendiente=False),
            ]
            s.add_all([*viejos, *se_quedan])
            await s.commit()
            de, hasta = min(n.id for n in viejos), max(n.id for n in viejos)
        async with d.Sesion() as s:
            antes = await aviso_de_precios.productos(s, d.promo.id, de, hasta, 1)
        assert antes["total"] == 3 and antes["aviso_historia"] is None

        hecho = await _mover(d, alm, "notificaciones")
        assert hecho["fallaron"] == 0 and hecho["borradas"] >= 3
        assert await _quedan(d, Notificacion, [n.id for n in viejos]) == set()
        assert await _quedan(d, Notificacion, [n.id for n in se_quedan]) == {n.id for n in se_quedan}
        [archivo] = historia.indice_de(donde.listar_por("historia", "notificaciones")).values()
        assert archivo.ok and archivo.filas >= 3 and archivo.mes == historia.mes_de(viejo)

        historia.olvidar()
        alm.memoria.olvidar()
        async with d.Sesion() as s:
            despues = await aviso_de_precios.productos(s, d.promo.id, de, hasta, 1)
        assert despues == antes, "la lista del aviso sale igual del Drive"

        historia.olvidar()
        alm.memoria.olvidar()
        donde.falla = ConnectionError("sin red")
        async with d.Sesion() as s:
            caido = await aviso_de_precios.productos(s, d.promo.id, de, hasta, 1)
        assert caido["total"] == 0 and "no está disponible ahora" in caido["aviso_historia"]

        otra = await _mover(d, alm, "notificaciones")
        assert otra["borradas"] == 0 and len(donde.listar_por("historia", "notificaciones")) == 1, "una sola vez"
    correr(prueba)


@_con_base
def test_el_uso_de_ia_y_la_auditoria_viejos_se_ven_igual_y_lo_de_clientes_vip_no_se_mueve():
    async def prueba(d):
        donde = almacen.EnMemoria()
        alm = almacen.usar(donde)
        promo = Cliente(d.http, d.promo)
        viejo = datetime.now(UTC) - timedelta(days=220)
        async with d.Sesion() as s:
            usos = [AIUsageLog(user_id=d.promo.id, feature="don_tino_precios", provider="anthropic", model="claude",
                               input_tokens=100 + i, output_tokens=10, estimated_cost_usd=Decimal("0.5"),
                               created_at=viejo + timedelta(minutes=i)) for i in range(3)]
            uso_vip = AIUsageLog(user_id=d.promo.id, feature="clientes_vip_valentina", provider="anthropic",
                                 model="claude", input_tokens=5, output_tokens=5, estimated_cost_usd=Decimal("0.1"),
                                 created_at=viejo)
            auditadas = [AuditLog(user_id=d.promo.id, action="cenefas.generar", resource="cenefa",
                                  resource_id=str(i), details={"n": i}, created_at=viejo + timedelta(minutes=i))
                         for i in range(4)]
            quedan = [AuditLog(user_id=d.promo.id, action="user.login", created_at=viejo + timedelta(minutes=10)),
                      AuditLog(user_id=d.promo.id, action="clientes_vip.grupo.bajar",
                               created_at=viejo + timedelta(minutes=11)),
                      AuditLog(user_id=d.promo.id, action="cenefas.generar")]
            s.add_all([*usos, uso_vip, *auditadas, *quedan])
            await s.commit()
        periodo = {"date_from": (viejo - timedelta(days=2)).date().isoformat(),
                   "date_to": datetime.now(UTC).date().isoformat(), "user_id": d.promo.id}

        async def auditoria_entera(limit):
            todas, offset = [], 0
            while True:
                r = await promo.get("/admin/audit-log", params={"limit": limit, "offset": offset, "user_id": d.promo.id})
                assert r.status_code == 200, r.text
                todas += r.json()
                if len(r.json()) < limit:
                    return todas, r.headers.get("x-historia-aviso")
                offset += limit

        r = await promo.get("/admin/ai-usage/summary", params=periodo)
        assert r.status_code == 200, r.text
        uso_antes = r.json()
        aud_antes, _ = await auditoria_entera(200)

        assert (await _mover(d, alm, "uso_de_ia"))["fallaron"] == 0
        assert (await _mover(d, alm, "auditoria"))["fallaron"] == 0
        assert await _quedan(d, AIUsageLog, [u.id for u in usos]) == set()
        assert await _quedan(d, AIUsageLog, [uso_vip.id]) == {uso_vip.id}, "lo de Clientes VIP no va al Drive"
        assert await _quedan(d, AuditLog, [a.id for a in auditadas]) == set()
        assert await _quedan(d, AuditLog, [a.id for a in quedan]) == {a.id for a in quedan}
        for f in donde.archivos.values():
            assert b"clientes_vip" not in historia.sacar(f["datos"]).__repr__().encode()

        historia.olvidar()
        alm.memoria.olvidar()
        r = await promo.get("/admin/ai-usage/summary", params=periodo)
        uso_despues = r.json()
        assert uso_despues.pop("aviso_historia") is None
        uso_antes.pop("aviso_historia", None)
        assert uso_despues["total_cost_usd"] == pytest.approx(uso_antes["total_cost_usd"])
        assert uso_despues["total_input_tokens"] == uso_antes["total_input_tokens"]
        assert {x["date"]: round(x["cost_usd"], 6) for x in uso_despues["daily"]} == {
            x["date"]: round(x["cost_usd"], 6) for x in uso_antes["daily"]}

        aud_despues, aviso = await auditoria_entera(200)
        assert aviso is None
        assert [e["id"] for e in aud_despues] == [e["id"] for e in aud_antes]
        assert [e["details"] for e in aud_despues] == [e["details"] for e in aud_antes]
        de_a_dos, _ = await auditoria_entera(2)
        assert [e["id"] for e in de_a_dos] == [e["id"] for e in aud_antes], "pasando de página, el mismo orden"

        historia.olvidar()
        alm.memoria.olvidar()
        donde.falla = ConnectionError("sin red")
        r = await promo.get("/admin/ai-usage/summary", params=periodo)
        assert "no está disponible ahora" in r.json()["aviso_historia"]
    correr(prueba)


@_con_base
def test_los_precios_viejos_van_al_drive_menos_los_dos_ultimos_y_el_mes_y_el_excel_salen_igual():
    async def prueba(d):
        donde = almacen.EnMemoria()
        alm = almacen.usar(donde)
        w, items = await _lista(d, 400, 2)
        base_dia = datetime.now(UTC) - timedelta(days=200)
        mes = historia.limites_del_mes(historia.mes_de(base_dia))[0]
        mes_d = mes.astimezone(historia.URUGUAY).date()
        filas = []
        async with d.Sesion() as s:
            for k, it in enumerate(items):
                precios = [100.0, 100.0, 110.0, 99.0, 120.0, 120.0 + k]
                for j, p in enumerate(precios):
                    h = WatchlistPrecioHistorial(watchlist_item_id=it, precio=p, moneda="$",
                                                 checked_at=mes - timedelta(days=10) + timedelta(days=3 * j, hours=k))
                    s.add(h)
                    filas.append(h)
            await s.commit()
        async with d.Sesion() as s:
            mes_antes = sorted(map(tuple, (await s.execute(ecosistema_mes.consulta_de_cambios([w.id], mes_d))).all()))
            excel_antes = json.loads("[" + ",".join([p async for p in listas_livianas.historial_por_partes(s, w.id)]) + "]")
            dos_antes = await relacionados.ultimos_dos_precios(s, WatchlistItem.id.in_(items))
        assert mes_antes and len(excel_antes) == 12

        assert (await _mover(d, alm, "precios"))["fallaron"] == 0
        async with d.Sesion() as s:
            por_item = dict((await s.execute(
                select(WatchlistPrecioHistorial.watchlist_item_id, func.count())
                .where(WatchlistPrecioHistorial.watchlist_item_id.in_(items))
                .group_by(WatchlistPrecioHistorial.watchlist_item_id))).all())
            dos_despues = await relacionados.ultimos_dos_precios(s, WatchlistItem.id.in_(items))
        assert por_item == {it: 2 for it in items}, "quedan los dos últimos de cada producto"
        assert dos_despues == dos_antes, "el precio de antes no cambia"

        historia.olvidar()
        alm.memoria.olvidar()
        async with d.Sesion() as s:
            filas_mes, aviso = await historia_lectores.cambios_de_precio(s, [w.id], mes_d, "dia")
            partes, aviso_excel = await historia_lectores.historial_con_el_drive(s, w)
            excel_despues = json.loads("[" + ",".join([p async for p in partes]) + "]")
        assert aviso is None and aviso_excel is None

        def normal(f):
            return (*f[:7], round(f[7], 6) if f[7] is not None else None, round(f[8], 6) if f[8] is not None else None)
        assert sorted(map(normal, filas_mes)) == sorted(map(normal, mes_antes))
        assert excel_despues == excel_antes

        historia.olvidar()
        alm.memoria.olvidar()
        donde.falla = ConnectionError("sin red")
        async with d.Sesion() as s:
            partes, aviso_excel = await historia_lectores.historial_con_el_drive(s, w)
        assert partes is None and "no está disponible ahora" in aviso_excel
    correr(prueba)


@_con_base
def test_de_las_corridas_de_la_salud_queda_siempre_la_ultima():
    async def prueba(d):
        alm = almacen.usar(almacen.EnMemoria())
        viejo = datetime.now(UTC) - timedelta(days=300)
        async with d.Sesion() as s:
            corridas = [SaludCorrida(id=f"humo-{d.sufijo}-{i}", origen="humo", entorno=f"prueba-{d.sufijo}"[:12],
                                     empezo_at=viejo + timedelta(days=i), created_at=viejo + timedelta(days=i))
                        for i in range(3)]
            s.add_all(corridas)
            await s.commit()
        assert (await _mover(d, alm, "salud"))["fallaron"] == 0
        async with d.Sesion() as s:
            quedan = set((await s.execute(select(SaludCorrida.id).where(
                SaludCorrida.id.in_([c.id for c in corridas])))).scalars())
        assert quedan == {corridas[-1].id}
    correr(prueba)
