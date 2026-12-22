"""Las rutas de la etapa 2 de Clientes VIP (app/api/routes/clientes_vip.py), con la API y una base de verdad
(TEST_DATABASE_URL), adentro de una transacción que se deshace. Lo guardado sale del cálculo con datos
INVENTADOS (tests/vip_detalle_inventado.py), sin el proceso aparte.

Permisos y cuentas externas, el acceso anotado, 404 y 400, «se está armando» y «sin detalle», el gzip tal cual
(sin comprimir dos veces) con ETag y 304, bajar a artículo (suma exacto la subcategoría), «Dónde compraron» por
producto y el 409 de «Rearmar».
"""
from __future__ import annotations

import asyncio
import gzip
import json
import os
from datetime import date

import pytest

import vip_detalle_inventado as vi
from app.services import clientes_vip as vip

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from sqlalchemy import func, select, text
    from test_tablero_agencia_api import API, Cliente, _persona, correr


def _fecha(m: str) -> date:
    return date(int(m[:4]), int(m[5:7]), 1)


@pytest.fixture(scope="module")
def armado():
    """El cálculo con las cargas inventadas (sin base): lo que guardaría el trabajo."""
    from app.services.vip_resumenes import calculo
    from app.services.vip_resumenes import plan as pl

    cargas = vi.cargas_de_prueba(vi.verdad())
    f = vi.FuenteEnMemoria(cargas)
    plan = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    r = asyncio.run(calculo.calcular(plan, f, corrida=1, calculado="2026-12-21T10:00:00-03:00"))
    return {"cargas": cargas, "fuente": f, "plan": plan, "filas": r["filas"]}


async def _sembrar(s, armado, sin_informe: tuple[str, ...] = ()) -> None:
    from app.models.clientes_vip import VipCarga, VipClienteMes, VipDetalle, VipResumen

    await s.execute(text("DELETE FROM vip_resumen"))
    await s.execute(text("DELETE FROM vip_resumen_corridas"))
    ids = {}
    for cid, (archivo, meses, estado, _l) in sorted(armado["cargas"].items()):
        c = VipCarga(archivo=archivo, meses=meses, estado=estado)
        s.add(c)
        await s.flush()
        ids[cid] = c.id
    for _i, (cid, nombre, parte, filas, datos) in sorted(armado["fuente"].detalle.items()):
        s.add(VipDetalle(carga_id=ids[cid], nombre=nombre, parte=parte, filas=filas, datos=datos))
    for m, x in armado["fuente"].cm.items():
        for cli, (v, t) in x.items():
            s.add(VipClienteMes(id_cliente=cli, mes=_fecha(m), venta=v, margen=0, unidades=0, tickets=t, dias=t,
                                carga_id=0))
    # Lo que guardaría el trabajo. Las huellas, con los ids de esta base (así «estado» las ve al día).
    from app.services.vip_resumenes import servicio

    await s.flush()
    plan = await servicio.leer_plan(s)
    for clave, mes, bloque, datos, _h in armado["filas"]:
        if bloque == "informe" and clave.split(":")[1] in sin_informe:
            continue
        huella = plan["huellas"].get(mes.year * 12 + mes.month - 1, "x") if bloque == "informe" else "x"
        s.add(VipResumen(clave=clave, mes=mes, bloque=bloque, datos=datos, huella=huella, version=1, bytes=len(datos)))
    await s.flush()


def _correr_con(armado, prueba, sin_informe=()):
    async def envoltura(d):
        async with d.Sesion() as s:
            await _sembrar(s, armado, sin_informe)
            await s.commit()
        await prueba(d)
    correr(envoltura)


def _informe(armado, mes: str) -> dict:
    return next(json.loads(gzip.decompress(f[3])) for f in armado["filas"] if f[0] == f"informe:{mes}")


def test_permisos_y_cuentas_externas(armado):
    async def prueba(d):
        nadie = Cliente(d.http, await _persona(d, "Sin VIP"))
        externo = Cliente(d.http, await _persona(d, "Agencia VIP", externo=True,
                                                 empresa="Agencia"))
        mira = Cliente(d.http, await _persona(d, "Mira VIP", permisos=(vip.PERMISO_VER,)))
        for c in (nadie, externo):
            for ruta in ("/clientes-vip/gestion/explicacion?mes=2026-02", "/clientes-vip/gestion/explicacion/estado",
                         "/clientes-vip/gestion/articulos?mes=2026-02&categoria=ALMACEN",
                         "/clientes-vip/gestion/donde?mes=2026-02&categoria=ALMACEN&subcategoria=ARROZ"):
                assert (await c.get(ruta)).status_code == 403, ruta
        assert (await mira.post("/clientes-vip/gestion/explicacion/rearmar")).status_code == 403
    _correr_con(armado, prueba)


def test_el_informe_va_en_gzip_tal_cual_con_etag_y_queda_anotado(armado):
    from app.models.audit_log import AuditLog

    async def prueba(d):
        quien = await _persona(d, "Gerente VIP", permisos=(vip.PERMISO_VER,))
        mira = Cliente(d.http, quien)
        r = await mira.get("/clientes-vip/gestion/explicacion?mes=2026-02")
        assert r.status_code == 200, r.text
        assert r.headers["content-encoding"] == "gzip" and r.headers["cache-control"] == "private, no-cache"
        assert r.json() == _informe(armado, "2026-02")   # se descomprime una sola vez: el middleware no lo repite
        etag = r.headers["etag"]
        r = await mira.http.get(API + "/clientes-vip/gestion/explicacion?mes=2026-02",
                                headers={**mira.headers, "If-None-Match": etag})
        assert r.status_code == 304
        async with d.Sesion() as s:
            n = await s.scalar(select(func.count()).select_from(AuditLog).where(
                AuditLog.user_id == quien.id, AuditLog.action == "clientes_vip.explicacion.ver"))
        assert n == 1     # el 304 no anota
        r = await mira.get("/clientes-vip/gestion/explicacion/estado")
        assert r.status_code == 200 and r.json()["estado"] == "al_dia" and "2026-02" in r.json()["listos"], r.json()
    _correr_con(armado, prueba)


def test_errores_400_y_404(armado):
    async def prueba(d):
        mira = Cliente(d.http, await _persona(d, "Mira 404", permisos=(vip.PERMISO_VER,)))
        assert (await mira.get("/clientes-vip/gestion/explicacion?mes=2026-13")).status_code == 400
        assert (await mira.get("/clientes-vip/gestion/explicacion?mes=2024-05")).status_code == 404
        r = await mira.get("/clientes-vip/gestion/articulos?mes=2026-02&contra=semana&categoria=ALMACEN")
        assert r.status_code == 400
        r = await mira.get("/clientes-vip/gestion/articulos?mes=2026-02&categoria=NO EXISTE")
        assert r.status_code == 404
        r = await mira.get("/clientes-vip/gestion/donde?mes=2026-02&categoria=ALMACEN&subcategoria=NO EXISTE")
        assert r.status_code == 404
        assert (await mira.get("/clientes-vip/gestion/donde?mes=2024-02&categoria=ALMACEN&subcategoria=ARROZ")).status_code == 404
    _correr_con(armado, prueba)


def test_mientras_se_arma_lo_dice_y_un_mes_sin_detalle_tambien(armado):
    from app.models.clientes_vip import VipCarga, VipClienteMes, VipResumenCorrida

    async def prueba(d):
        mira = Cliente(d.http, await _persona(d, "Mira arma", permisos=(vip.PERMISO_VER,)))
        r = await mira.get("/clientes-vip/gestion/explicacion?mes=2026-03")
        assert r.status_code == 200 and r.json()["estado"] == "pendiente" and "headers" not in r.json()
        async with d.Sesion() as s:
            s.add(VipResumenCorrida(estado="corriendo", motivo="carga 9"))
            # Abril: una carga «lista» sin el detalle (un archivo sin sku ni subcategoría).
            s.add(VipCarga(archivo="abril", meses=["2026-04"], estado="lista"))
            s.add(VipClienteMes(id_cliente=1000, mes=date(2026, 4, 1), venta=10, margen=0, unidades=0, tickets=1,
                                dias=1, carga_id=0))
            await s.commit()
        r = await mira.get("/clientes-vip/gestion/explicacion?mes=2026-03")
        assert r.json()["estado"] == "armandose" and "se están armando" in r.json()["mensaje"]
        r = await mira.get("/clientes-vip/gestion/explicacion?mes=2026-04")
        assert r.json()["estado"] == "sin_detalle" and "volver a cargar" in r.json()["mensaje"]
        est = (await mira.get("/clientes-vip/gestion/explicacion/estado")).json()
        assert est["estado"] == "armandose" and est["sin_detalle"] == ["2026-04"] and "2026-03" in est["pendientes"]
    _correr_con(armado, prueba, sin_informe=("2026-03",))


def test_si_fallo_solo_a_quien_carga_se_le_dice_que_apriete_rearmar(armado):
    """«Rearmar los bloques» lo ve solo quien tiene el permiso de carga: a la gerencia (solo ver) no se le dice que lo
    apriete, que busca un botón que no está (y la API le daría 403)."""
    from app.models.clientes_vip import VipResumenCorrida
    from app.services.vip_resumenes import servicio

    async def prueba(d):
        gerente = Cliente(d.http, await _persona(d, "Gerente sin carga", permisos=(vip.PERMISO_VER,)))
        carga = Cliente(d.http, await _persona(d, "Carga VIP", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        async with d.Sesion() as s:
            s.add(VipResumenCorrida(estado="fallo", motivo="carga 9", error="no terminó (MemoryError)"))
            await s.commit()
        r = (await gerente.get("/clientes-vip/gestion/explicacion?mes=2026-03")).json()
        assert r["estado"] == "fallo" and "podés apretar" not in r["mensaje"]
        assert "alguien que carga los archivos" in r["mensaje"]
        r = (await carga.get("/clientes-vip/gestion/explicacion?mes=2026-03")).json()
        assert "podés apretar «Rearmar los bloques» en Calidad de los datos" in r["mensaje"]
        est = (await gerente.get("/clientes-vip/gestion/explicacion/estado")).json()
        assert est["estado"] == "fallo" and "se puede apretar" not in est["aviso"]
        assert "quien carga los archivos" in est["aviso"]
        # Y si quedó para después porque la API estaba alta, lo dice (no «unos minutos»).
        async with d.Sesion() as s:
            s.add(VipResumenCorrida(estado="cortada", motivo="revisión",
                                    error=f"{servicio.API_ALTA} 700 MB (se arman con 600 MB o menos)"))
            await s.commit()
        r = (await gerente.get("/clientes-vip/gestion/explicacion?mes=2026-03")).json()
        assert r["estado"] == "esperando_memoria" and "baje la memoria del servidor" in r["mensaje"]
    _correr_con(armado, prueba, sin_informe=("2026-03",))


def test_bajar_a_articulo_suma_exacto_la_subcategoria(armado):
    from app.models.audit_log import AuditLog

    async def prueba(d):
        quien = await _persona(d, "Baja VIP", permisos=(vip.PERMISO_VER,))
        mira = Cliente(d.http, quien)
        for mes, contra in (("2026-03", "mes_anterior"), ("2026-02", "mes_anterior"), ("2026-02", "anio_anterior")):
            inf = _informe(armado, mes)
            sc = inf["comparaciones"][contra]["subcategorias"]
            for fila in sc["filas"]:
                x = dict(zip(sc["columnas"], fila))
                cat_i, sub, _n = inf["subcategorias"][x["sub"]]
                cat = inf["categorias"][cat_i][0]
                r = await mira.get("/clientes-vip/gestion/articulos",
                                   params={"mes": mes, "contra": contra, "categoria": cat, "subcategoria": sub})
                assert r.status_code == 200, r.text
                a = r.json()
                assert a["disponible"] and a["total"]["aporte"] == x["aporte"], (mes, contra, cat, sub)
                assert a["total"]["venta"] == x["venta"] and a["total"]["venta_comp_por_dia"] == x["venta_comp_por_dia"]
                assert sum(f[8] for f in a["suman"] + a["restan"]) + a["resto"]["aporte"] == a["total"]["aporte"]
            # Una categoría entera: la suma de sus subcategorías (el «Sin asignar» va aparte).
            por_cat: dict[str, int] = {}
            for fila in sc["filas"]:
                x = dict(zip(sc["columnas"], fila))
                cat = inf["categorias"][inf["subcategorias"][x["sub"]][0]][0]
                por_cat[cat] = por_cat.get(cat, 0) + x["aporte"]
            for cat, ap in por_cat.items():
                r = await mira.get("/clientes-vip/gestion/articulos", params={"mes": mes, "contra": contra, "categoria": cat})
                assert r.json()["total"]["aporte"] == ap
        # El pollo cambió de subcategoría entre enero y febrero: queda marcado.
        r = (await mira.get("/clientes-vip/gestion/articulos", params={
            "mes": "2026-02", "contra": "mes_anterior", "categoria": "ROTISERIA", "subcategoria": "POLLO ASADO"})).json()
        pollo = next(f for f in r["suman"] + r["restan"] if f[0] == "556")
        assert pollo[-1] is True
        # Fuera de los cortes (enero 2025 contra enero 2024): no disponible.
        r = await mira.get("/clientes-vip/gestion/articulos", params={"mes": "2025-01", "contra": "anio_anterior",
                                                                      "categoria": "ALMACEN"})
        assert r.status_code == 200 and r.json()["disponible"] is False
        async with d.Sesion() as s:
            n = await s.scalar(select(func.count()).select_from(AuditLog).where(
                AuditLog.user_id == quien.id, AuditLog.action == "clientes_vip.articulos.ver"))
        assert n > 5
    _correr_con(armado, prueba)


def test_donde_compraron_por_producto(armado):
    async def prueba(d):
        mira = Cliente(d.http, await _persona(d, "Donde VIP", permisos=(vip.PERMISO_VER,)))
        r = (await mira.get("/clientes-vip/gestion/donde", params={"mes": "2026-03", "categoria": "ALMACEN",
                                                                   "subcategoria": "ARROZ"})).json()
        assert r["disponible"] and r["ventanas"] == {"3m": True, "3m_antes": True}
        filas = [dict(zip(r["columnas"], f)) for f in r["filas"]]
        inf = _informe(armado, "2026-03")
        fila_sub = next(dict(zip(inf["donde"]["columnas"], f)) for f in inf["donde"]["filas"]
                        if inf["subcategorias"][f[0]][1] == "ARROZ")
        assert sum(f["venta_mes"] for f in filas) == fila_sub["venta_mes"]
        assert sum(f["venta_3m"] for f in filas) == fila_sub["venta_3m"]
        assert sum(f["parte"] for f in filas) == pytest.approx(100, abs=0.2)
        # Al principio de los datos, las ventanas no están enteras: van vacías, no a medias.
        r = (await mira.get("/clientes-vip/gestion/donde", params={"mes": "2025-02", "categoria": "ALMACEN",
                                                                   "subcategoria": "ARROZ"})).json()
        assert r["ventanas"] == {"3m": False, "3m_antes": False} and r["motivo_ventanas"]
        assert all(f[8] is None and f[9] is None for f in r["filas"])
    _correr_con(armado, prueba)


def test_rearmar_arranca_o_dice_que_ya_se_esta_armando(armado, monkeypatch):
    from app.models.clientes_vip import VipResumenCorrida
    from app.services.vip_resumenes import servicio

    lanzadas = []

    async def sin_lanzar(motivo, **kw):
        lanzadas.append((motivo, kw))
        servicio._estado["corriendo"] = True    # como si la revisión siguiera andando
    monkeypatch.setattr(servicio, "_revisar_sin_romper", sin_lanzar)
    monkeypatch.setattr(servicio, "_estado", {"corriendo": False, "otra_vez": False})

    async def prueba(d):
        emi = Cliente(d.http, await _persona(d, "Emi rearma", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
        r = await emi.post("/clientes-vip/gestion/explicacion/rearmar")
        assert r.status_code == 202 and r.json()["estado"] == "pendiente"
        await asyncio.sleep(0)
        assert lanzadas and lanzadas[0][1]["forzar"] is True
        r = await emi.post("/clientes-vip/gestion/explicacion/rearmar")
        assert r.status_code == 409
        async with d.Sesion() as s:
            assert await s.scalar(select(func.count()).select_from(VipResumenCorrida)) == 1
    _correr_con(armado, prueba)
