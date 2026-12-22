"""Clientes VIP, etapa 5: las rutas de /clientes-vip (dias, margen, oportunidades, ofertas, escenarios, estados, la ficha
de un cliente y el resumen para Valentina) con la API y una base de verdad (TEST_DATABASE_URL), adentro de una
transacción que se deshace. Los datos son INVENTADOS: los de la corrida de test_vip_etapa5_calculo.py (400 clientes con
números que no existen y un puente plantado), armados con el trabajo de verdad y puestos en la base como los deja él.

Los permisos (sin VIP y una cuenta externa: 403), el 409 si falta el bloque del mes, el 404 de un mes sin datos, el
400 de un filtro que no existe, el grupo chico sin montos, el CSV que queda registrado con su huella, la ficha registrada,
que el resumen para Valentina y los agregados no traen ningún número de cliente, lo guardado por versión, la 0125
corriendo con el servidor atendiendo (503) y la seguridad por fila de sus tablas.
"""
from __future__ import annotations

import asyncio
import functools
import json
import os
from datetime import date

import pytest

import vip_detalle_inventado as vi
from app.services import clientes_vip as vip
from app.services import clientes_vip_etapa5 as e5

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from sqlalchemy import select, text
    from test_tablero_agencia_api import Cliente, _persona, correr

ULTIMO = "2026-10"


@functools.lru_cache(maxsize=1)
def corrida():
    """La corrida de la etapa 2 a la 5 con los datos inventados (una vez por módulo)."""
    from test_vip_etapa5_calculo import MESES, lineas_con_un_puente

    from app.services.vip_resumenes import calculo, plan as pl

    lineas = lineas_con_un_puente()
    cargas = {1: ("inventada", MESES, "lista", lineas)}
    f = vi.FuenteEnMemoria(cargas, por_parte=5000, con_margen=(1,), dias=True)
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    r = asyncio.run(calculo.calcular(p, f, corrida=None, calculado="2026-12-22T10:00:00-03:00"))
    return r, f, p, MESES


def ids_inventados() -> list[int]:
    from test_vip_etapa5_calculo import IDS
    return IDS


async def sembrar(d, con_bloques: bool = True) -> None:
    """La base como la deja una carga de los meses inventados y el trabajo de la etapa 2 a la 5."""
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.models.calendario import CalendarioBarra
    from app.models.clientes_vip import VipCarga, VipClienteMes, VipClienteOportunidad, VipClientePerfil, VipResumen
    from app.services.vip_resumenes import reglas

    r, f, p, meses = await asyncio.to_thread(corrida)     # la corrida tiene su propio loop: en otro hilo
    async with d.Sesion() as s:
        carga = VipCarga(archivo="inventado.csv", meses=meses, estado="lista", filas=1, clientes=len(ids_inventados()))
        s.add(carga)
        await s.flush()
        filas = [{"id_cliente": c, "mes": vip.mes_de(m), "venta": v, "margen": v // 4, "unidades": 1, "tickets": t,
                  "dias": 1, "venta_ecommerce": vi.ecommerce_inventado(c, v), "venta_smart": 0, "venta_marca_propia": 0,
                  "sucursal": vi.sucursal_inventada(c, m), "categorias": None, "carga_id": carga.id}
                 for m, por in f.cm.items() for c, (v, t) in por.items()]
        for i in range(0, len(filas), 5000):
            await s.execute(pg_insert(VipClienteMes.__table__), filas[i:i + 5000])
        if con_bloques:
            for clave, mes, bloque, datos, huella in r["filas"]:
                s.add(VipResumen(clave=clave, mes=mes, bloque=bloque, datos=datos, huella=huella,
                                 version=reglas.VERSION, bytes=len(datos)))
            for mes, datos, huella, n in r["perfiles"]:
                s.add(VipClientePerfil(mes=mes, datos=datos, huella=huella, version=reglas.VERSION, clientes=n,
                                       bytes=len(datos)))
            for mes, datos, huella, n in r["oportunidades"]:
                s.add(VipClienteOportunidad(mes=mes, datos=datos, huella=huella, version=reglas.VERSION, clientes=n,
                                            bytes=len(datos)))
        s.add(CalendarioBarra(id=f"br-e5-{d.sufijo}", mundo="tienda_inglesa", seccion="comercial",
                              banda="ACTIVIDADES TACTICAS", carril=0, nombre=f"Martes de quesos {d.sufijo}",
                              desde=date(2026, 10, 6), hasta=date(2026, 10, 6), creado_por_id=d.promo.id))
        await s.commit()


def sin_ids(texto: str) -> None:
    for i in ids_inventados():
        assert str(i) not in texto, "una respuesta trae un número de cliente"


@pytest.fixture
def entorno(monkeypatch):
    from app.api.routes import clientes_vip as rutas

    monkeypatch.setattr(rutas, "compactar_en_segundo_plano", lambda tablas, xid=None: None)
    monkeypatch.setattr(e5, "_HAY", {"vista": False})
    return monkeypatch


async def personas(d):
    emi = Cliente(d.http, await _persona(d, "Emi Etapa5", permisos=(vip.PERMISO_VER, vip.PERMISO_CARGAR)))
    caro = Cliente(d.http, await _persona(d, "Caro Etapa5", permisos=(vip.PERMISO_VER,)))
    nadie = Cliente(d.http, await _persona(d, "Sin VIP Etapa5"))
    externo = Cliente(d.http, d.a1)
    return emi, caro, nadie, externo


RUTAS_VER = ["/clientes-vip/dias", "/clientes-vip/margen", "/clientes-vip/oportunidades",
             "/clientes-vip/oportunidades/categoria?categoria=QUESOS", "/clientes-vip/ofertas",
             "/clientes-vip/ofertas/lista", f"/clientes-vip/clientes/{7_301_337}/etapa5", "/clientes-vip/escenarios",
             "/clientes-vip/estados", "/clientes-vip/etapa5/resumen"]


@_con_base
def test_permisos_con_y_sin_vip(entorno):
    async def prueba(d):
        await sembrar(d)
        emi, caro, nadie, externo = await personas(d)
        for c in (nadie, externo):
            for ruta in RUTAS_VER:
                assert (await c.get(ruta)).status_code == 403, ruta
            assert (await c.get("/clientes-vip/externos")).status_code == 403
            assert (await c.post("/clientes-vip/externos", json={})).status_code in (403, 422)
        for ruta in RUTAS_VER:
            r = await caro.get(ruta)
            assert r.status_code == 200, (ruta, r.text[:300])
        # Ver no alcanza para las cargas externas: hace falta cargar.
        assert (await caro.get("/clientes-vip/externos")).status_code == 403
        assert (await emi.get("/clientes-vip/externos")).status_code == 200
    correr(prueba)


@_con_base
def test_sin_datos_404_y_sin_el_bloque_409(entorno):
    async def prueba(d):
        emi, *_ = await personas(d)
        r = await emi.get("/clientes-vip/dias")
        assert r.status_code == 404 and "Todavía no hay datos" in r.json()["detail"]
        await sembrar(d, con_bloques=False)
        for ruta in ("/clientes-vip/dias", "/clientes-vip/margen", "/clientes-vip/oportunidades", "/clientes-vip/estados"):
            r = await emi.get(ruta)
            assert r.status_code == 409, (ruta, r.text)
            assert "2026" in r.json()["detail"]
        assert (await emi.get("/clientes-vip/dias", params={"mes": "2024-01"})).status_code == 404
        assert (await emi.get("/clientes-vip/dias", params={"mes": "enero"})).status_code == 400
        assert (await emi.get("/clientes-vip/margen", params={"contra": "otro"})).status_code == 400
    correr(prueba)


@_con_base
def test_los_dias_con_los_eventos_del_calendario_y_guardados(entorno):
    async def prueba(d):
        await sembrar(d)
        emi, *_ = await personas(d)
        r = await emi.get("/clientes-vip/dias", params={"mes": ULTIMO})
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["sin_filtrar"] and b["aviso"] and b["semana"]["disponible"] and b["ultimo_mes"] == ULTIMO
        nombres = [e["nombre"] for g in b["eventos"]["grupos"] for e in g["eventos"]]
        assert f"Martes de quesos {d.sufijo}" in nombres
        dia6 = next(f for f in b["diaria"]["filas"] if f[0] == "2026-10-06")
        assert dia6[8] == [f"Martes de quesos {d.sufijo}"] and dia6[6] is not None
        assert b["diaria"]["columnas"][-3:] == ["base", "contra_base_pct", "eventos"]
        async with d.Sesion() as s:
            n = (await s.execute(text("SELECT count(*) FROM vip_etapa5_guardada WHERE clave = 'dias:2026-10'"))).scalar()
        assert n == 1
        assert (await emi.get("/clientes-vip/dias", params={"mes": ULTIMO})).json() == b
        sin_ids(json.dumps(b))
    correr(prueba)


@_con_base
def test_el_margen_contra_el_año_y_el_mes_anterior(entorno):
    async def prueba(d):
        await sembrar(d)
        emi, *_ = await personas(d)
        r = (await emi.get("/clientes-vip/margen", params={"mes": ULTIMO})).json()
        c = r["comparacion"]
        assert r["contra"] == "anio_anterior" and c["disponible"] and c["mes"] == "2025-10"
        assert sum(e["pesos"] for e in c["efectos"]) == c["total"] and r["sin_filtrar"]
        q = (await emi.get("/clientes-vip/margen", params={"mes": ULTIMO, "contra": "mes_anterior",
                                                         "categoria": "quesos"})).json()["comparacion"]
        assert q["categoria"] == "QUESOS" and [x["categoria"] for x in q["categorias"]] == ["QUESOS"]
        assert all(a[2] == "QUESOS" for a in q["por_precio"] + q["por_costo"])
        assert (await emi.get("/clientes-vip/margen", params={"categoria": "NO EXISTE"})).status_code == 404
        # El primer mes no tiene contra qué: dice por qué.
        primero = (await emi.get("/clientes-vip/margen", params={"mes": "2025-01"})).json()["comparacion"]
        assert not primero["disponible"] and "motivo" in primero
    correr(prueba)


@_con_base
def test_las_oportunidades_con_y_sin_filtro(entorno):
    async def prueba(d):
        await sembrar(d)
        emi, caro, *_ = await personas(d)
        r = (await caro.get("/clientes-vip/oportunidades")).json()
        assert r["filtro"] is None and r["compran_de_menos"]["filas"] and r["techo"]["estimacion"]
        b = r["billetera"]
        assert not b["disponible"] and b["quien"] == "Fidelidad" and b["techo"]["podrian_75"] >= 0
        sin_ids(json.dumps(r))
        g = await caro.get("/clientes-vip/oportunidades", params={"quintil": 5})
        assert g.status_code == 200, g.text
        g = g.json()
        assert g["filtro"]["clave"] == "quintil=5" and g["no_se_filtra"]["primera_compra"]
        assert g["techo"]["clientes"] <= g["filtro"]["clientes"]
        sin_ids(json.dumps(g))
        assert (await caro.get("/clientes-vip/oportunidades", params={"quintil": 9})).status_code == 400
        assert (await caro.get("/clientes-vip/oportunidades", params={"sexo": "f"})).status_code == 400
        # El de un grupo con filtro queda registrado (sin los números de cliente).
        from app.models.audit_log import AuditLog
        async with d.Sesion() as s:
            filas = (await s.execute(select(AuditLog).where(AuditLog.action == "clientes_vip.oportunidades.filtrar"))).scalars().all()
        assert filas and filas[-1].details["filtro"] == "quintil=5"
        # Una categoría.
        c = (await caro.get("/clientes-vip/oportunidades/categoria", params={"categoria": "Quesos"})).json()
        assert c["categoria"] == "QUESOS" and any(p["clave"] == "TINTOS" for p in c["puentes"]["puentes"])
        assert (await caro.get("/clientes-vip/oportunidades/categoria", params={"categoria": "NADA"})).status_code == 404
        # Un mes viejo no tiene oportunidades (se arman para el último): 409 con el motivo.
        r = await caro.get("/clientes-vip/oportunidades", params={"mes": "2026-01"})
        assert r.status_code == 409 and "último mes" in r.json()["detail"]
    correr(prueba)


@_con_base
def test_un_grupo_chico_no_da_montos(entorno):
    async def prueba(d):
        await sembrar(d)
        entorno.setattr(e5, "GRUPO_CHICO", 10_000)
        emi, *_ = await personas(d)
        for ruta in ("/clientes-vip/oportunidades", "/clientes-vip/ofertas", "/clientes-vip/estados"):
            r = (await emi.get(ruta, params={"quintil": 5})).json()
            assert r["grupo_chico"] and "menos de" in r["aviso"] and "esperado" not in r and "compran_de_menos" not in r
            assert "matriz" not in r
    correr(prueba)


@_con_base
def test_las_ofertas_y_su_lista_registrada(entorno):
    from app.models.audit_log import AuditLog

    async def prueba(d):
        await sembrar(d)
        emi, caro, *_ = await personas(d)
        r = (await caro.get("/clientes-vip/ofertas")).json()
        assert r["con_oferta"] > 0 and r["categorias"] and r["estimacion"] and r["calibracion"]["volver"]["n"] > 0
        assert r["esperado"] == sum(c["esperado"] for c in r["categorias"])
        assert {c["nivel"] for c in r["categorias"]} <= {"Alta", "Media", "Baja"}
        sin_ids(json.dumps(r))
        g = (await caro.get("/clientes-vip/ofertas", params={"canal": "ecommerce"})).json()
        assert g["filtro"]["clave"] == "canal=ecommerce" and g["clientes"] == g["filtro"]["clientes"]
        # La lista para accionar: con los números de cliente (es para cargar en Salesforce), registrada.
        lista = await caro.get("/clientes-vip/ofertas/lista", params={"canal": "ecommerce"})
        assert lista.status_code == 200 and lista.headers["content-type"].startswith("text/csv")
        assert "vip_ofertas_2026_10_canal_ecommerce.csv" in lista.headers["content-disposition"]
        lineas = lista.text.strip().splitlines()
        assert lineas[0] == "id_cliente;ofrecer;subcategoria;producto;por_que;confianza"
        assert len(lineas) - 1 <= g["con_oferta"] and int(lineas[1].split(";")[0]) in set(ids_inventados())
        async with d.Sesion() as s:
            a = (await s.execute(select(AuditLog).where(AuditLog.action == "clientes_vip.ofertas.bajar"))).scalars().all()[-1]
        assert a.details["clientes"] == len(lineas) - 1 and len(a.details["huella"]) == 16
        assert a.details["filtro"] == "canal=ecommerce"
        sin_ids(json.dumps(a.details))
    correr(prueba)


@_con_base
def test_la_ficha_de_un_cliente_registrada(entorno):
    from app.models.audit_log import AuditLog

    async def prueba(d):
        await sembrar(d)
        emi, *_ = await personas(d)
        r, *_x = corrida()
        from app.services.vip_resumenes import oportunidad as op
        o = op.leer(r["oportunidades"][0][1])
        i = next(j for j in range(len(o)) if o.ofertas(j))
        cliente = o.ids[i]
        f = (await emi.get(f"/clientes-vip/clientes/{cliente}/etapa5")).json()
        oport = f["oportunidades"]
        assert oport["en_la_lista"] and oport["mes"] == ULTIMO and oport["ofertas"]
        assert all(x["por_que"] and x["nivel"] in ("Alta", "Media", "Baja") for x in oport["ofertas"])
        assert oport["techo"]["estimacion"] and len(f["estados"]) == 13
        assert f["billetera"]["disponible"] is False and f["valentina"] is None
        async with d.Sesion() as s:
            a = (await s.execute(select(AuditLog).where(AuditLog.action == "clientes_vip.cliente.etapa5"))).scalars().all()
        assert a[-1].resource_id == str(cliente)
        otro = (await emi.get("/clientes-vip/clientes/999/etapa5")).json()
        assert otro["oportunidades"]["en_la_lista"] is False
    correr(prueba)


@_con_base
def test_los_escenarios_sin_acciones_medidas(entorno):
    async def prueba(d):
        await sembrar(d)
        emi, *_ = await personas(d)
        r = (await emi.get("/clientes-vip/escenarios")).json()
        assert r["anio"] == 2026 and r["ultimo_mes"] == ULTIMO and r["estimacion"]
        assert r["sin_acciones"]["meses_proyectados"] == 2 and r["con_acciones"] is None
        assert r["acciones"]["aviso"] == "Todavía no hay acciones medidas: el escenario con acciones sale cuando se mida la primera."
        assert (await emi.get("/clientes-vip/escenarios", params={"alcance": 500})).status_code == 200
        async with d.Sesion() as s:
            claves = (await s.execute(text("SELECT clave FROM vip_etapa5_guardada"))).scalars().all()
        assert {"escenarios:ritmo", "escenarios:500"} <= set(claves)
        assert (await emi.get("/clientes-vip/escenarios", params={"alcance": -1})).status_code == 422
    correr(prueba)


@_con_base
def test_los_estados_de_todos_y_de_un_grupo(entorno):
    async def prueba(d):
        await sembrar(d)
        emi, *_ = await personas(d)
        r = (await emi.get("/clientes-vip/estados")).json()
        assert r["disponible"] and r["filtro"] is None and len(r["matriz"]["clientes"]) == 7
        assert r["prueba_hacia_atras"]["errores"] and r["estimacion"]
        g = (await emi.get("/clientes-vip/estados", params={"quintil": 1})).json()
        assert g["filtro"]["clave"] == "quintil=1" and sum(g["matriz"]["en_el_mes"]) <= g["filtro"]["clientes"]
        assert sum(sum(x) for x in g["matriz"]["clientes"]) == sum(g["matriz"]["en_el_mes"])
        assert "matriz de todos" in g["esperado"]["aviso"]
        sin_ids(json.dumps(g))
    correr(prueba)


@_con_base
def test_el_resumen_para_valentina_no_trae_ningun_id(entorno):
    async def prueba(d):
        await sembrar(d)
        emi, *_ = await personas(d)
        r = await emi.get("/clientes-vip/etapa5/resumen")
        assert r.status_code == 200
        s = r.json()["secciones"]
        assert set(s) == set(e5.SECCIONES)
        assert s["ofertas"]["con_oferta"] > 0 and s["escenarios"]["sin_acciones"] and "semana_12_meses" in s["dias"]
        assert "por_precio" not in s["margen"]
        sin_ids(r.text)
        g = await emi.get("/clientes-vip/etapa5/resumen", params={"tipo": "mixto"})
        assert g.status_code == 200
        sin_ids(g.text)
    correr(prueba)


@_con_base
def test_la_herramienta_de_valentina_solo_da_totales(entorno):
    from app.services import valentina_vip as vv

    async def prueba(d):
        await sembrar(d)
        anotado = []

        async def anotar(accion, que):
            anotado.append((accion, que))
        async with d.Sesion() as s:
            r = await vv._herramienta(s, "etapa5", {"que": "ofertas", "canal": "ecommerce"}, anotar, {}, None, [ULTIMO])
            assert json.loads(r)["con_oferta"] >= 0
            sin_ids(r)
            entorno.setattr(e5, "GRUPO_CHICO", 10_000)
            chico = json.loads(await vv._herramienta(s, "etapa5", {"que": "oportunidades", "quintil": 5}, anotar, {},
                                                    None, [ULTIMO]))
            assert chico["grupo_chico"] and "compran_de_menos" not in chico
            mal = json.loads(await vv._herramienta(s, "etapa5", {"que": "otra"}, anotar, {}, None, [ULTIMO]))
            assert "error" in mal
        assert anotado[0] == ("clientes_vip.valentina.etapa5", "ofertas:canal=ecommerce")
        assert "etapa5" in {h["name"] for h in vv.HERRAMIENTAS}
    correr(prueba)


@_con_base
def test_mientras_corre_la_0125_dice_que_se_esta_preparando(entorno):
    async def prueba(d):
        await sembrar(d)
        emi, *_ = await personas(d)
        async with d.Sesion() as s:
            await s.execute(text("ALTER TABLE vip_etapa5_guardada RENAME TO vip_etapa5_guardada_todavia_no"))
            await s.commit()
        entorno.setattr(e5, "_HAY", {"vista": False})
        for ruta in ("/clientes-vip/dias", "/clientes-vip/ofertas", "/clientes-vip/externos"):
            r = await emi.get(ruta)
            assert r.status_code == 503 and "preparando" in r.json()["detail"], ruta
        assert e5._HAY == {"vista": False}
        # La carga del mes sigue sin la tabla de la venta por día y canal.
        from app.api.routes import clientes_vip as rutas
        entorno.setattr(rutas, "_HAY_DIA_CANAL", {"vista": False})
        async with d.Sesion() as s:
            await s.execute(text("ALTER TABLE vip_dia_canal RENAME TO vip_dia_canal_todavia_no"))
            await s.commit()
        r = await emi.post("/clientes-vip/cargas", json={"archivo": "x.csv", "meses": ["2026-11"], "filas": 1})
        carga = r.json()["id"]
        fila = [7_301_337, "2026-11", 100, 25, 1, 1, 1, 0, 0, 0, None, None]
        assert (await emi.post(f"/clientes-vip/cargas/{carga}/filas", json={"filas": [fila]})).status_code == 200
        r = await emi.post(f"/clientes-vip/cargas/{carga}/terminar",
                           json={"dias_canal": [["2026-11-03", "E-commerce", 100, 25, 1]]})
        assert r.status_code == 200, r.text
    correr(prueba)


@_con_base
def test_la_carga_del_mes_guarda_la_venta_por_dia_y_canal(entorno):
    async def prueba(d):
        emi, *_ = await personas(d)
        r = await emi.post("/clientes-vip/cargas", json={"archivo": "x.csv", "meses": ["2026-11"], "filas": 1})
        carga = r.json()["id"]
        fila = [7_301_337, "2026-11", 100, 25, 1, 1, 1, 0, 0, 0, None, None]
        assert (await emi.post(f"/clientes-vip/cargas/{carga}/filas", json={"filas": [fila]})).status_code == 200
        mala = await emi.post(f"/clientes-vip/cargas/{carga}/terminar",
                              json={"dias_canal": [["2026-11-03", "Paloma", 100, 25, 1]]})
        assert mala.status_code == 400 and "canal" in mala.json()["detail"]
        mala = await emi.post(f"/clientes-vip/cargas/{carga}/terminar",
                              json={"dias_canal": [["2026-10-03", "Smart", 100, 25, 1]]})
        assert mala.status_code == 400
        r = await emi.post(f"/clientes-vip/cargas/{carga}/terminar", json={"dias_canal": [
            ["2026-11-03", "E-commerce", 100, 25, 1], ["2026-11-03", "Tienda Inglesa", 300, 70, 2]]})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            filas = (await s.execute(text("SELECT fecha, canal, venta, margen, tickets FROM vip_dia_canal "
                                          "ORDER BY canal"))).all()
        assert [tuple(f) for f in filas] == [(date(2026, 11, 3), "E-commerce", 100, 25, 1),
                                             (date(2026, 11, 3), "Tienda Inglesa", 300, 70, 2)]
    correr(prueba)


@_con_base
def test_seguridad_por_fila_y_la_0125():
    import importlib.util
    import pathlib

    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0125_etapa5_vip.py"
    spec = importlib.util.spec_from_file_location("m0125", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert (m.revision, m.down_revision) == ("0125", "0124")
    assert m.CANALES == vip.CANALES_DIA
    texto = ruta.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in texto and "REVOKE ALL ON public.{tabla} FROM anon, authenticated" in texto

    async def prueba(d):
        async with d.Sesion() as s:
            for tabla in m.TABLAS:
                assert (await s.execute(text("SELECT relrowsecurity FROM pg_class WHERE relname = :t"),
                                        {"t": tabla})).scalar(), tabla
            with pytest.raises(Exception):
                async with s.begin_nested():
                    await s.execute(text("INSERT INTO vip_dia_canal VALUES ('2026-11-01', 'Paloma', 1, 1, 1)"))
            with pytest.raises(Exception):
                async with s.begin_nested():
                    await s.execute(text("INSERT INTO vip_cargas_externas (tipo, alcance, archivo, fuente, meses) "
                                         "VALUES ('costos', 'cliente', 'x', 'y', '[]')"))
    correr(prueba)
