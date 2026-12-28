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
    return {"cargas": cargas, "fuente": f, "plan": plan, "filas": r["filas"], "perfiles": r["perfiles"]}


async def _sembrar(s, armado, sin_informe: tuple[str, ...] = (), sin_perfil: tuple[str, ...] = ()) -> None:
    from app.models.clientes_vip import VipCarga, VipClienteMes, VipClientePerfil, VipDetalle, VipResumen

    await s.execute(text("DELETE FROM vip_resumen"))
    await s.execute(text("DELETE FROM vip_cliente_perfil"))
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
                                venta_ecommerce=vi.ecommerce_inventado(cli, v), sucursal=vi.sucursal_inventada(cli, m),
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
    for mes, datos, _h, n in armado["perfiles"]:
        if mes.strftime("%Y-%m") in sin_perfil:
            continue
        s.add(VipClientePerfil(mes=mes, datos=datos, huella=plan["huellas"].get(mes.year * 12 + mes.month - 1, "x"),
                               version=2, clientes=n, bytes=len(datos)))
    await s.flush()


def _correr_con(armado, prueba, sin_informe=(), sin_perfil=()):
    async def envoltura(d):
        async with d.Sesion() as s:
            await _sembrar(s, armado, sin_informe, sin_perfil)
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


# ---------------------------------------------------------------------------
# Etapa 3: el filtro general
# ---------------------------------------------------------------------------

def _perfil(armado, mes: str):
    from app.services.vip_resumenes import perfil as pf

    return next(pf.leer_perfil(d) for m, d, _h, _n in armado["perfiles"] if m.strftime("%Y-%m") == mes)


def _del_grupo(armado, mes: str, params: dict) -> list[int]:
    from app.services import clientes_vip_filtro as fv

    return fv.elegir(_perfil(armado, mes), fv.leer_filtro(params))


def test_las_rutas_del_filtro_piden_permiso(armado):
    async def prueba(d):
        nadie = Cliente(d.http, await _persona(d, "Sin VIP filtro"))
        externo = Cliente(d.http, await _persona(d, "Agencia VIP filtro", externo=True, empresa="Agencia"))
        for c in (nadie, externo):
            for ruta in ("/clientes-vip/gestion?canal=ecommerce", "/clientes-vip/gestion/comparar?canal=ecommerce",
                         "/clientes-vip/gestion/perfil", "/clientes-vip/clientes?canal=salon",
                         "/clientes-vip/gestion/grupo?clave=segmento&canal=salon",
                         "/clientes-vip/gestion/explicacion?mes=2026-02&canal=salon"):
                assert (await c.get(ruta)).status_code == 403, ruta
    _correr_con(armado, prueba)


def test_la_explicacion_de_un_grupo_sale_del_cubo(armado):
    from app.models.audit_log import AuditLog

    async def prueba(d):
        quien = await _persona(d, "Mira grupo", permisos=(vip.PERMISO_VER,))
        mira = Cliente(d.http, quien)
        r = await mira.get("/clientes-vip/gestion/explicacion?mes=2026-02&canal=ecommerce")
        assert r.status_code == 200, r.text
        x = r.json()
        n = len(_del_grupo(armado, "2026-02", {"canal": "ecommerce"}))
        assert x["panel"]["clientes"] == x["filtro"]["clientes"] == n and 0 < n < 30
        assert x["filtro"]["sobre"].startswith(f"Sobre {n} de 30 clientes VIP")
        assert x["alerta"]["disponible"] is False and "alerta" in x["no_se_puede"]
        assert x["comparaciones"]["anio_anterior"]["articulos"]["disponible"] is False
        etag = r.headers["etag"]
        r = await mira.http.get(API + "/clientes-vip/gestion/explicacion?mes=2026-02&canal=ecommerce",
                                headers={**mira.headers, "If-None-Match": etag})
        assert r.status_code == 304
        otra = await mira.get("/clientes-vip/gestion/explicacion?mes=2026-02&canal=salon")
        assert otra.headers["etag"] != etag
        # Con la sucursal sola, la tabla por sucursal; con la sucursal y otro corte, lo dice: sacá uno.
        r = await mira.get("/clientes-vip/gestion/explicacion?mes=2026-02&sucursal=Atlantico")
        assert r.status_code == 200 and r.json()["panel"]["clientes"] == len(
            _del_grupo(armado, "2026-02", {"sucursal": "Atlántico"}))
        r = await mira.get("/clientes-vip/gestion/explicacion?mes=2026-02&sucursal=Atlantico&canal=salon")
        assert r.json()["estado"] == "no_se_puede" and "sacá uno" in r.json()["mensaje"]
        # 400: un valor que no existe, una sucursal que no es principal de nadie, sexo o edad.
        for q in ("canal=telefono", "quintil=7", "sucursal=Inventada", "sexo=F", "edad=40"):
            assert (await mira.get(f"/clientes-vip/gestion/explicacion?mes=2026-02&{q}")).status_code == 400, q
        async with d.Sesion() as s:
            vistos = (await s.execute(select(AuditLog.details).where(
                AuditLog.user_id == quien.id, AuditLog.action == "clientes_vip.explicacion.ver"))).scalars().all()
        assert {"filtro": "canal=ecommerce"} in vistos
    _correr_con(armado, prueba)


def test_el_informe_de_un_grupo_y_su_guardado(armado):
    from app.models.audit_log import AuditLog
    from app.services import clientes_vip_gestion as g

    async def prueba(d):
        quien = await _persona(d, "Gerente grupo", permisos=(vip.PERMISO_VER,))
        mira = Cliente(d.http, quien)
        r = await mira.get("/clientes-vip/gestion?canal=ecommerce")
        assert r.status_code == 200, r.text
        x = r.json()
        ids = _del_grupo(armado, "2026-03", {"canal": "ecommerce"})
        cm = armado["fuente"].cm
        assert x["filtro"]["clientes"] == len(ids) and x["filtro"]["de"] == 30
        assert x["resumen"]["venta"]["ahora"] == sum(cm["2026-03"].get(i, (0, 0))[0] for i in ids)
        assert x["resumen"]["venta"]["antes"] == sum(cm["2025-03"].get(i, (0, 0))[0] for i in ids)
        sin = (await mira.get("/clientes-vip/gestion")).json()
        assert [m["mes"] for m in x["serie"]] == [m["mes"] for m in sin["serie"]]
        # Lo que no se filtra va como sin filtro y lo dice; el canal sale de cada cliente (sin margen).
        assert set(g.NO_SE_FILTRA) <= set(x["no_se_puede"])
        assert x["sucursales"] == sin["sucursales"] and x["calidad"] == sin["calidad"]
        assert all(c["margen_pct"] is None for c in x["canales"])
        assert x["predicciones"]["de"] == len(ids) and x["predicciones"]["es_estimacion"]
        assert "filtro" not in sin and "no_se_puede" not in sin
        # Queda guardado por (versión, mes, filtro), en su propia tabla: la segunda vez es el mismo cuerpo. El de sin
        # filtro sigue en vip_gestion_guardada, como en la etapa 2.
        async with d.Sesion() as s:
            filtrados = (await s.execute(text("SELECT filtro FROM vip_gestion_filtrada ORDER BY filtro"))).scalars().all()
            sin_filtro = await s.scalar(text("SELECT count(*) FROM vip_gestion_guardada"))
        assert filtrados == ["canal=ecommerce"] and sin_filtro == 1
        assert (await mira.get("/clientes-vip/gestion?canal=Ecommerce")).content == r.content
        async with d.Sesion() as s:
            n = await s.scalar(select(func.count()).select_from(AuditLog).where(
                AuditLog.user_id == quien.id, AuditLog.action == "clientes_vip.gestion.filtrar"))
        assert n == 2
        assert (await mira.get("/clientes-vip/gestion?quintil=9")).status_code == 400
        assert (await mira.get("/clientes-vip/gestion?mes=2024-01&canal=salon")).status_code == 404
    _correr_con(armado, prueba)


def test_sin_perfil_del_mes_el_filtro_dice_por_que(armado):
    async def prueba(d):
        mira = Cliente(d.http, await _persona(d, "Mira sin perfil", permisos=(vip.PERMISO_VER,)))
        for ruta in ("/clientes-vip/gestion?canal=salon", "/clientes-vip/clientes?canal=salon",
                     "/clientes-vip/gestion/perfil?canal=salon",
                     "/clientes-vip/gestion/comparar?canal=salon&vs_canal=ecommerce",
                     "/clientes-vip/gestion/comparar?vs_canal=salon"):
            r = await mira.get(ruta)
            assert r.status_code == 409 and "filtro de marzo 2026" in r.json()["detail"], (ruta, r.text)
        # Sin ningún filtro puesto (el Perfil, «Comparar» con los dos grupos vacíos), el motivo no habla del filtro:
        # lo que falta es el perfil de los clientes, y el informe del mes ya está.
        for ruta in ("/clientes-vip/gestion/perfil", "/clientes-vip/gestion/comparar"):
            r = await mira.get(ruta)
            detalle = r.json()["detail"]
            assert r.status_code == 409 and "perfil de los clientes de marzo 2026" in detalle, (ruta, r.text)
            assert "filtro" not in detalle.split(":")[0].lower() and "El informe del mes ya está" in detalle
        # Sin filtro, todo sigue igual.
        assert (await mira.get("/clientes-vip/gestion")).status_code == 200
        assert (await mira.get("/clientes-vip/clientes")).status_code == 200
    _correr_con(armado, prueba, sin_perfil=("2026-03",))


def test_la_lista_trae_el_quintil_y_el_canal_y_filtra(armado):
    async def prueba(d):
        mira = Cliente(d.http, await _persona(d, "Mira lista", permisos=(vip.PERMISO_VER,)))
        async with d.Sesion() as s:   # la foto de cada cliente (la lista sin mes es la de vip_clientes)
            await vip.recalcular(s)
            await s.commit()
        r = (await mira.get("/clientes-vip/clientes?por_pagina=50")).json()
        assert r["total"] == 30
        p = _perfil(armado, "2026-03")
        assert r["perfil_mes"] == "2026-03" and r["filtro"] is None
        for fila in r["filas"]:
            assert fila["perfil"] == p.de(fila["id_cliente"])
        ids = _del_grupo(armado, "2026-03", {"canal": "ecommerce", "quintil": 5})
        r = (await mira.get("/clientes-vip/clientes?canal=ecommerce&quintil=5&orden=cliente")).json()
        assert r["total"] == len(ids) and [f["id_cliente"] for f in r["filas"]] == ids
        assert all(f["perfil"]["canal"] == "Ecommerce" and f["perfil"]["quintil"] == 5 for f in r["filas"])
        assert r["filtro"]["clientes"] == len(ids)
        # De un mes: los que compraron ese mes, del grupo de cómo estaban en ese mes.
        ids_feb = _del_grupo(armado, "2026-02", {"canal": "salon"})
        r = (await mira.get("/clientes-vip/clientes?mes=2026-02&canal=salon&por_pagina=50")).json()
        compraron = {c for c, (v, _t) in armado["fuente"].cm["2026-02"].items() if v > 0}
        assert {f["id_cliente"] for f in r["filas"]} == set(ids_feb) & compraron
        assert all(f["perfil"]["mes"] == "2026-02" for f in r["filas"])
        # La ficha: el perfil del último mes.
        ficha = (await mira.get(f"/clientes-vip/clientes/{ids[0]}")).json()
        assert ficha["perfil"] == p.de(ids[0])
    _correr_con(armado, prueba)


def test_comparar_dos_grupos_y_el_perfil(armado):
    from app.models.audit_log import AuditLog

    async def prueba(d):
        quien = await _persona(d, "Compara VIP", permisos=(vip.PERMISO_VER,))
        mira = Cliente(d.http, quien)
        r = await mira.get("/clientes-vip/gestion/comparar?mes=2026-02&canal=ecommerce&vs_canal=salon")
        assert r.status_code == 200, r.text
        x = r.json()
        cm = armado["fuente"].cm
        for lado, params in (("A", {"canal": "ecommerce"}), ("B", {"canal": "salon"})):
            ids = _del_grupo(armado, "2026-02", params)
            v = x["lados"][lado]
            assert v["clientes_del_grupo"] == len(ids)
            assert v["venta"]["ahora"] == sum(cm["2026-02"].get(i, (0, 0))[0] for i in ids)
            assert v["venta"]["antes"] == sum(cm["2025-02"].get(i, (0, 0))[0] for i in ids)
            assert v["riesgo"]["ahora"]["de"] == len(ids) and v["riesgo"]["valentina"]["es_estimacion"]
        assert x["comparten"] == 0 and x["aviso_comparten"] is None
        # La venta esperada de los grupos no suma la predicción de todos: lo dicen las definiciones.
        assert "no da esa predicción" in x["definiciones"]["esperada"]
        # Dos grupos que se pisan: lo dice.
        x = (await mira.get("/clientes-vip/gestion/comparar?mes=2026-02&canal=ecommerce&vs_quintil=5")).json()
        comparten = set(_del_grupo(armado, "2026-02", {"canal": "ecommerce"})) & set(
            _del_grupo(armado, "2026-02", {"quintil": 5}))
        assert x["comparten"] == len(comparten) > 0 and "comparten" in x["aviso_comparten"]
        assert x["lados"]["A"]["venta_esperada"] is None      # febrero no es el último mes
        assert "1000" not in json.dumps(x)                     # sin ids
        # El perfil: cómo se reparten, sobre cuántos hay dato; sexo y edad «Acá va».
        pr = (await mira.get("/clientes-vip/gestion/perfil?mes=2026-02")).json()
        assert pr["perfil"]["clientes"] == 30 and "Acá va" in pr["perfil"]["sexo"]["aca_va"]
        assert sum(v["clientes"] for v in pr["perfil"]["quintil"]["valores"]) == pr["perfil"]["quintil"]["con_dato"]
        pr = (await mira.get("/clientes-vip/gestion/perfil?mes=2026-02&canal=salon")).json()
        assert pr["filtro"]["clientes"] == len(_del_grupo(armado, "2026-02", {"canal": "salon"}))
        assert [v["valor"] for v in pr["perfil"]["canal"]["valores"]] == ["Salón"]
        async with d.Sesion() as s:
            acciones = (await s.execute(select(AuditLog.action).where(AuditLog.user_id == quien.id))).scalars().all()
        assert acciones.count("clientes_vip.gestion.comparar") == 2 and "clientes_vip.gestion.perfil" in acciones
    _correr_con(armado, prueba)


def test_la_lista_de_un_segmento_para_salesforce(armado):
    from app.models.audit_log import AuditLog
    from app.services import clientes_vip_gestion as g

    async def prueba(d):
        quien = await _persona(d, "Baja segmento", permisos=(vip.PERMISO_VER,))
        mira = Cliente(d.http, quien)
        r = await mira.get("/clientes-vip/gestion/grupo?clave=segmento&canal=ecommerce&quintil=5")
        assert r.status_code == 200, r.text
        # La web está en otro dominio: el nombre del archivo solo se puede leer si la respuesta lo expone (si no,
        # todas las listas bajaban como «vip_grupo.csv»).
        assert r.headers["access-control-expose-headers"] == "Content-Disposition"
        assert 'filename="vip_grupo_' in r.headers["content-disposition"]
        lineas = r.text.strip().split("\n")
        ids = _del_grupo(armado, "2026-03", {"canal": "ecommerce", "quintil": 5})
        assert lineas[0] == "id_cliente;grupo;control" and len(lineas) == len(ids) + 1
        # El control: sorteo fijo con la clave del segmento (cada cliente cae siempre del mismo lado).
        clave = "segmento:canal=ecommerce;quintil=5"
        for linea in lineas[1:]:
            i, grupo, control = linea.split(";")
            assert grupo.startswith("Segmento Ecommerce") and control == ("1" if g.en_control(clave, int(i)) else "0")
        async with d.Sesion() as s:
            det = (await s.execute(select(AuditLog.details).where(
                AuditLog.user_id == quien.id, AuditLog.action == "clientes_vip.grupo.bajar"))).scalars().one()
        assert det["filtro"] == "canal=ecommerce;quintil=5" and det["control"] == clave and det["huella"] == g.huella(ids)
        assert str(ids[0]) not in json.dumps(det)
        assert (await mira.get("/clientes-vip/gestion/grupo?clave=segmento")).status_code == 404
    _correr_con(armado, prueba)


# ---------------------------------------------------------------------------
# Revisión del 22/12/2026: el mismo total de clientes VIP en toda la pantalla
# ---------------------------------------------------------------------------

MESES_21 = [f"2024-{m:02d}" for m in range(7, 13)] + vi.MESES


@pytest.fixture(scope="module")
def se_fueron():
    """21 meses inventados: 1026 compra hasta 2025-03 y no vuelve; 1027 solo compró en 2024-08 (fuera de los 15
    meses con los que se mira el estado, dentro de los 24 del informe). Los dos siguen en la lista (28/12/2026)."""
    from app.services.vip_resumenes import calculo
    from app.services.vip_resumenes import plan as pl

    por_mes = vi.verdad(meses=MESES_21)
    for m in MESES_21:
        por_mes[m] = [ln for ln in por_mes[m] if not (ln["cliente"] == 1026 and m > "2025-03")
                      and not (ln["cliente"] == 1027 and m != "2024-08")]
    cargas = {1: ("21 meses", MESES_21, "lista", [ln for m in MESES_21 for ln in por_mes[m]])}
    f = vi.FuenteEnMemoria(cargas)
    plan = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    r = asyncio.run(calculo.calcular(plan, f, corrida=1, calculado="2026-12-22T10:00:00-03:00"))
    return {"cargas": cargas, "fuente": f, "plan": plan, "filas": r["filas"], "perfiles": r["perfiles"]}


def test_el_mismo_total_de_clientes_en_toda_la_pantalla(se_fueron):
    """«Sobre N de M clientes VIP» habla del mismo total que el tablero, la lista y Microsegmentos: todos los clientes
    cargados (Ivan, 28/12/2026: «no los dejes fuera, dejalos adentro»). 1027, que compró solo hace 19 meses, está en
    todos lados, como «Perdido» (antes quedaba afuera de todos: eran 29). Con tipo «Sin compras», la lista trae los
    mismos que dice el filtro; y el riesgo de «todos» se cuenta sobre ese mismo total."""
    from app.services.clientes_vip_reglas import EXCLUIDOS

    # Vale mientras no haya cuentas excluidas: el perfil y el filtro las sacan y la lista (recalcular) no. El día que
    # se nombre una, antes hay que decidir si también sale de la lista o si «Sobre N de M» la cuenta.
    assert not EXCLUIDOS, "Hay cuentas excluidas: la lista y el perfil ya no cuentan el mismo total (ver clientes_vip_filtro)"

    async def prueba(d):
        mira = Cliente(d.http, await _persona(d, "Mira total", permisos=(vip.PERMISO_VER,)))
        async with d.Sesion() as s:
            assert await vip.recalcular(s) == 30
            await s.commit()
        tablero = (await mira.get("/clientes-vip/tablero")).json()
        total = tablero["clientes"]
        assert total == 30
        # La lista de clientes: los mismos 30, uno por uno, que el perfil del último mes; 1027 está y es «Perdido».
        todos = (await mira.get("/clientes-vip/clientes?por_pagina=50&orden=cliente")).json()
        assert todos["total"] == total
        assert sorted(f["id_cliente"] for f in todos["filas"]) == list(_perfil(se_fueron, "2026-03").ids)
        viejo = next(f for f in todos["filas"] if f["id_cliente"] == 1027)
        assert viejo["segmento"] == viejo["perfil"]["estado"] == "Perdido" and viejo["venta_12m"] == 0
        assert viejo["ultimo_mes"] == "2024-08" and viejo["perfil"]["quintil"] is None
        pr = (await mira.get("/clientes-vip/gestion/perfil")).json()
        assert pr["filtro"]["de"] == pr["perfil"]["clientes"] == total
        assert pr["filtro"]["sobre"] == f"Sobre los {total} clientes VIP"
        assert all(v["valor"] != "Sin datos" for v in pr["perfil"]["estado"]["valores"])
        assert pr["perfil"]["estado"]["sin_dato"]["clientes"] == 0
        # Los estados del perfil son los segmentos del tablero, estado por estado (1026 y 1027, «Perdido»).
        assert {v["valor"]: v["clientes"] for v in pr["perfil"]["estado"]["valores"]} == {
            s_["segmento"]: s_["clientes"] for s_ in tablero["segmentos"]}
        x = (await mira.get("/clientes-vip/gestion/explicacion?mes=2026-03&canal=salon")).json()
        assert x["filtro"]["de"] == total
        sin = (await mira.get("/clientes-vip/gestion/perfil?tipo=sin_compras")).json()
        lista = (await mira.get("/clientes-vip/clientes?tipo=sin_compras&por_pagina=50")).json()
        assert sin["filtro"]["clientes"] == lista["total"] == 2 and sin["filtro"]["de"] == total
        assert sorted(f["id_cliente"] for f in lista["filas"]) == [1026, 1027]
        assert all(f["segmento"] == "Perdido" and f["perfil"]["estado"] == "Perdido" for f in lista["filas"])
        perdidos = (await mira.get("/clientes-vip/clientes?estado=perdido&por_pagina=50")).json()
        assert {1026, 1027} <= {f["id_cliente"] for f in perdidos["filas"]}
        assert perdidos["filtro"]["de"] == total
        c = (await mira.get("/clientes-vip/gestion/comparar?quintil=5")).json()
        assert c["a"]["de"] == c["b"]["de"] == c["b"]["clientes"] == total
        en_riesgo = sum(s_["clientes"] for s_ in tablero["segmentos"] if s_["segmento"] in ("En riesgo", "Perdido"))
        assert c["lados"]["B"]["riesgo"]["ahora"] == {"pct": round(100 * en_riesgo / total, 1), "clientes": en_riesgo,
                                                       "de": total}
    _correr_con(se_fueron, prueba)


def test_el_codigo_de_la_etapa_2_sigue_guardando_su_informe(armado):
    """Si se vuelve al código de la etapa 2 sin bajar la 0123, su guardado (ON CONFLICT (version, mes)) sigue
    andando: el informe de un grupo va en su propia tabla y vip_gestion_guardada no cambió de clave. Antes la
    0123 le cambiaba la clave y ese código armaba el informe en cada pedido (1 a 2 s)."""
    # El _GUARDAR de la etapa 2 (origin/feat/vip-etapa2, clientes_vip_gestion.py), tal cual.
    guardar_etapa_2 = """
WITH viejos AS (
    DELETE FROM vip_gestion_guardada
    WHERE version <> :version
       OR mes NOT IN (SELECT mes FROM vip_gestion_guardada WHERE version = :version ORDER BY creado DESC LIMIT :quedan)
)
INSERT INTO vip_gestion_guardada (version, mes, cuerpo, creado) VALUES (:version, :mes, :cuerpo, clock_timestamp())
ON CONFLICT (version, mes) DO NOTHING
"""

    async def prueba(d):
        async with d.Sesion() as s:
            await s.execute(text("DELETE FROM vip_gestion_guardada"))
            for _ in range(2):   # la segunda, el mismo: ON CONFLICT DO NOTHING
                await s.execute(text(guardar_etapa_2), {"version": "v-etapa-2", "mes": date(2026, 3, 1),
                                                        "cuerpo": b"{}", "quedan": 11})
            assert await s.scalar(text("SELECT count(*) FROM vip_gestion_guardada")) == 1
            await s.rollback()
    _correr_con(armado, prueba)
