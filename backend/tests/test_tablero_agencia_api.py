"""El tablero de la agencia y el alcance del calendario, de punta a punta con
la API y una base de verdad (0070).

Pedido de Ivan (16/11/2026): la agencia entra a un tablero estilo Trello
(Ingresado, En proceso, Esperando feedback, Finalizado, Archivado) con las
tarjetas que le pide el equipo desde cada acción del calendario; y cada
persona ve del calendario solo lo que un admin le habilitó (No lo ve / 1 mes /
2 meses / 12 meses / Todo).

Necesita una base Postgres en la última migración (TEST_DATABASE_URL); sin
ella se saltea. Todo corre adentro de una transacción que se deshace al final.
"""
import asyncio
import io
import json
import os
import re
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    import httpx
    from sqlalchemy import delete, func, select, update
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.api.routes import entregas as rutas_de_entregas
    from app.core import alcance
    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.calendario import (
        CalendarioAviso, CalendarioBarra, CalendarioPieza, CalendarioPlantilla, CalendarioTarea,
    )
    from app.models.entregas import (
        CalendarioDecision, CalendarioEntrega, CalendarioFase, CalendarioVersion, CalendarioVersionArchivo,
        CalendarioVersionImagen, CalendarioVersionZip,
    )
    from app.models.notificacion import Notificacion
    from app.models.revision_ia import CalendarioRevisionIA
    from app.models.role import ALL_PERMISSIONS
    from app.models.user import User
    from app.services import calendario_consultas as cc
    from permisos_de_hoy import como_hoy
    from app.services import entregas as reglas

API = "/api/v1"
MUNDO = "tienda_inglesa"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200
_HASH: list[str] = []


def _clave() -> str:
    if not _HASH:
        _HASH.append(hash_password("Clave-de-prueba-1"))
    return _HASH[0]


class Datos:
    pass


async def _sembrar(s) -> "Datos":
    d = Datos()
    d.sufijo = sufijo = uuid.uuid4().hex[:8]
    hoy = alcance.hoy_en_uruguay()
    d.hoy = hoy
    ahora = datetime.now(timezone.utc)

    def persona(nombre, *, permisos=("calendario.view",), externo=False, empresa=None, alc=None, superusuario=False):
        u = User(
            email=f"{nombre.lower().replace(' ', '.')}.{sufijo}@prueba-tablero.test", full_name=nombre,
            hashed_password=_clave(), permissions=como_hoy(permisos, externo), mundos=[MUNDO], is_active=True,
            is_superuser=superusuario, es_externo=externo, empresa=empresa,
            calendario_alcance=alc or alcance.por_defecto(externo),
            must_change_password=False, password_changed_at=ahora,
        )
        s.add(u)
        return u

    d.promo = persona("Promo Jefa", permisos=tuple(ALL_PERMISSIONS), superusuario=True)
    # Lucía: del equipo, edita el calendario y pide piezas, pero NO gestiona
    # tareas (rol "Usuario"; calendario.pedidos desde la 0071).
    d.lucia = persona("Lucia Equipo", permisos=("calendario.view", "calendario.edit", "calendario.pedidos"))
    d.lider = persona("Lider Tareas", permisos=("calendario.view", "calendario.edit", "calendario.tareas"))
    d.aprob2 = persona("Marca Aprobadora")
    d.limitado = persona("Interno Limitado", permisos=("calendario.view", "calendario.edit", "calendario.pedidos"), alc="1m")
    d.sin_cal = persona("Interno Sin Calendario", permisos=("calendario.view", "calendario.edit", "calendario.pedidos"), alc="nada")
    d.a1 = persona("Ana Pampa", externo=True, empresa=f"Agencia Pampa {sufijo}")
    d.a2 = persona("Beto Pampa", externo=True, empresa=f"agencia  pampa {sufijo}")
    d.b1 = persona("Bruno Sur", externo=True, empresa=f"Estudio Sur {sufijo}")
    await s.flush()

    def barra(clave, nombre, desde, dias=3):
        b = CalendarioBarra(
            id=f"br-{clave}-{sufijo}", mundo=MUNDO, seccion="comercial", banda="MEGA EVENTO", carril=0,
            nombre=nombre, desde=desde, hasta=desde + timedelta(days=dias), creado_por_id=d.promo.id,
        )
        s.add(b)
        return b

    d.ciber = barra("ciber", f"Ciberlunes {sufijo}", hoy + timedelta(days=60))
    d.ahora = barra("ahora", f"Promo de hoy {sufijo}", hoy)
    d.viejo = barra("viejo", f"Navidad 2025 {sufijo}", hoy.replace(year=2025, month=12, day=20))
    d.lejos = barra("lejos", f"Algo de 2099 {sufijo}", hoy.replace(year=2099))
    await s.flush()
    return d


class Cliente:
    def __init__(self, http, usuario):
        self.http = http
        self.headers = {"Authorization": f"Bearer {create_access_token(usuario.id)}"}

    async def get(self, ruta, **kw):
        return await self.http.get(API + ruta, headers=self.headers, **kw)

    async def post(self, ruta, **kw):
        return await self.http.post(API + ruta, headers=self.headers, **kw)

    async def patch(self, ruta, **kw):
        return await self.http.patch(API + ruta, headers=self.headers, **kw)

    async def put(self, ruta, **kw):
        return await self.http.put(API + ruta, headers=self.headers, **kw)

    async def delete(self, ruta, **kw):
        return await self.http.delete(API + ruta, headers=self.headers, **kw)


def correr(prueba):
    asyncio.run(_correr(prueba))


async def _correr(prueba):
    engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    conn = await engine.connect()
    trans = await conn.begin()
    Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")

    async def get_db_de_prueba():
        async with Sesion() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    app.dependency_overrides[get_db] = get_db_de_prueba
    # El ZIP de una ronda se baja de a partes con su propia sesión
    # (_partes_del_zip, 19/11/2026): que lea de esta misma base de prueba.
    sesiones_antes = rutas_de_entregas.AsyncSessionLocal
    rutas_de_entregas.AsyncSessionLocal = Sesion
    limite_antes = limiter.enabled
    limiter.enabled = False
    try:
        async with Sesion() as s:
            d = await _sembrar(s)
            await s.commit()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            d.http, d.Sesion = http, Sesion
            await prueba(d)
    finally:
        limiter.enabled = limite_antes
        rutas_de_entregas.AsyncSessionLocal = sesiones_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


async def _avisos(d, usuario, tarea_id=None) -> list:
    async with d.Sesion() as s:
        q = select(Notificacion).where(Notificacion.user_id == usuario.id)
        if tarea_id:
            q = q.where(Notificacion.origen_ref.contains(tarea_id))
        return (await s.execute(q.order_by(Notificacion.id))).scalars().all()


async def _tarjeta(cliente, tarea_id):
    r = await cliente.get("/calendario/entregas", params={"mundo": MUNDO})
    assert r.status_code == 200, r.text
    return next((t for t in r.json()["tarjetas"] if t["tareaId"] == tarea_id), None)


async def _persona(d, nombre, *, permisos=("calendario.view",), alc=None, externo=False, empresa=None):
    """Una cuenta más, para la prueba que la necesita (las de _sembrar son de todas)."""
    async with d.Sesion() as s:
        u = User(
            email=f"{nombre.lower().replace(' ', '.')}.{d.sufijo}@prueba-tablero.test", full_name=nombre,
            hashed_password=_clave(), permissions=como_hoy(permisos, externo), mundos=[MUNDO], is_active=True,
            is_superuser=False, es_externo=externo, empresa=empresa,
            calendario_alcance=alc or alcance.por_defecto(externo),
            must_change_password=False, password_changed_at=datetime.now(timezone.utc),
        )
        s.add(u)
        await s.commit()
        return u


async def _estado(d, tarea_id) -> str:
    async with d.Sesion() as s:
        return (await s.get(CalendarioTarea, tarea_id)).estado


async def _entregar_link(cliente, tarea_id, version_id):
    r = await cliente.post(f"/calendario/tareas/{tarea_id}/versiones", data={
        "versionId": version_id, "link": "https://drive.example.com/ronda"})
    return r


async def _pedir_banners(d, quien, *, barra=None, tarea_id=None, **extra):
    tarea_id = tarea_id or f"ta-{uuid.uuid4().hex[:10]}"
    cuerpo = {"id": tarea_id, "tipo": "banners", "opciones": ["header", "Checkout"], "detalles": {"cta": "Ver ofertas"},
              "para": "agencia", "agencia": f"AGENCIA PAMPA {d.sufijo}", "ancla": "inicio", "anclaDias": -3}
    cuerpo.update(extra)
    r = await Cliente(d.http, quien).post(f"/calendario/barras/{(barra or d.ciber).id}/tareas", json=cuerpo)
    assert r.status_code == 201, r.text
    return tarea_id, r.json()


# ---------------------------------------------------------------------------
# El alcance del calendario
# ---------------------------------------------------------------------------

def test_por_defecto_la_agencia_no_ve_el_calendario_y_el_equipo_si():
    async def prueba(d):
        promo = Cliente(d.http, d.promo)
        r = await promo.post("/admin/users", json={
            "email": f"nueva.{d.sufijo}@pampa.uy", "full_name": "Nueva", "password": "Clave-segura-123",
            "es_externo": True, "empresa": "Agencia Nueva"})
        assert r.status_code == 201, r.text
        r2 = await promo.post("/admin/users", json={
            "email": f"interna.{d.sufijo}@ti.uy", "full_name": "Interna", "password": "Clave-segura-123"})
        assert r2.status_code == 201, r2.text
        lista = {u["id"]: u for u in (await promo.get("/admin/users")).json()}
        assert lista[r.json()["id"]]["calendario_alcance"] == "nada"
        assert lista[r2.json()["id"]]["calendario_alcance"] == "todo"
        me = (await Cliente(d.http, d.a1).get("/auth/me")).json()
        assert me["calendario_alcance"] == "nada" and me["ventana"] is None
        # El admin le da 2 meses: lo ve en /me con sus fechas.
        r = await promo.patch(f"/admin/users/{d.a1.id}/alcance", json={"calendario_alcance": "2m"})
        assert r.status_code == 200, r.text
        me = (await Cliente(d.http, d.a1).get("/auth/me")).json()
        v = alcance.ventana_de_alcance(d.hoy, "2m")
        assert me["calendario_alcance"] == "2m" and me["ventana"] == {"desde": v[0].isoformat(), "hasta": v[1].isoformat()}
        # Un alcance que no existe, no.
        assert (await promo.patch(f"/admin/users/{d.a1.id}/alcance", json={"calendario_alcance": "3m"})).status_code == 422
    correr(prueba)


def test_no_lo_ve_queda_afuera_de_todo_el_calendario_pero_ve_su_tablero():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        for usuario in (d.a1, d.sin_cal):
            c = Cliente(d.http, usuario)
            assert (await c.get("/calendario/datos", params={"mundo": MUNDO})).status_code == 403
            assert (await c.get("/calendario/personas", params={"mundo": MUNDO})).status_code == 403
            # Mis tareas: a la agencia no (lo suyo es el tablero); a alguien del
            # equipo sí, siempre: lo que le asignan le tiene que llegar.
            assert (await c.get("/calendario/mis-tareas")).status_code == (403 if usuario.es_externo else 200)
            assert (await c.get(f"/calendario/ubicar/{d.ahora.id}")).status_code == 404
            # Su agenda personal tampoco: es parte del calendario.
            assert (await c.get("/calendario/mi-agenda")).status_code == 403
            async with d.Sesion() as s:
                yo = await s.get(User, usuario.id)
                texto = await cc.ejecutar("calendario_acciones", {}, yo, s)
            assert "error" in texto and d.ahora.nombre not in texto
        # Ni cargar una acción quien edita pero no ve el calendario.
        r = await Cliente(d.http, d.sin_cal).post("/calendario/barras", json={
            "id": f"br-x-{d.sufijo}", "seccion": "comercial", "banda": "X", "nombre": "X",
            "desde": d.hoy.isoformat(), "hasta": d.hoy.isoformat()})
        assert r.status_code == 403
        # Pero su tablero sí: la agencia ve su tarjeta de una campaña de dentro de 2 meses.
        tarjeta = await _tarjeta(Cliente(d.http, d.a1), tarea_id)
        assert tarjeta is not None and tarjeta["columna"] == "ingresado"
        assert set(tarjeta["accion"]) == {"id", "mundo", "nombre", "color", "desde", "hasta"}
    correr(prueba)


def test_un_interno_con_alcance_limitado_tambien_se_filtra():
    async def prueba(d):
        c = Cliente(d.http, d.limitado)
        datos = (await c.get("/calendario/datos", params={"mundo": MUNDO})).json()
        ids = {b["id"] for b in datos["barras"]}
        assert d.ahora.id in ids and not ids & {d.ciber.id, d.viejo.id, d.lejos.id}
        assert datos["opaca"] is True
        assert (await c.get(f"/calendario/ubicar/{d.ciber.id}")).status_code == 404
        # Una tarjeta ajena de afuera de su alcance: no existe (ni en el
        # buscador). Una suya (la aprueba él) aunque la campaña quede fuera de
        # su alcance: sí, entera (abajo).
        ajena, _ = await _pedir_banners(d, d.lucia)
        assert (await c.get(f"/calendario/tareas/{ajena}/entregas")).status_code == 404
        assert await _tarjeta(c, ajena) is None
        r = await c.get("/calendario/entregas/buscar", params={"mundo": MUNDO, "q": f"Ciberlunes {d.sufijo} banners"})
        assert ajena not in [t["tareaId"] for t in r.json()["enTablero"] + r.json()["archivadas"]]
        # No puede pedir piezas en una acción que no ve; en una que ve, sí.
        r = await c.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-l-{d.sufijo}", "tipo": "totem", "para": "agencia", "agencia": f"Agencia Pampa {d.sufijo}"})
        assert r.status_code == 404
        propia, _ = await _pedir_banners(d, d.limitado, barra=d.ahora)
        assert (await c.get(f"/calendario/tareas/{propia}/entregas")).status_code == 200

        # «Navidad - Banners», dentro de dos meses, la aprueba él (1 mes): la
        # ve en su tablero, la abre, ve la imagen, la decide y la finaliza.
        # Revisión del 16/11/2026: antes ninguna prueba lo cubría.
        suya, _ = await _pedir_banners(d, d.lider)
        r = await Cliente(d.http, d.lider).put(f"/calendario/tareas/{suya}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.limitado.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text
        a1 = Cliente(d.http, d.a1)
        archivos = [("imagenes", ("a.jpg", JPEG, "image/jpeg")), ("miniaturas", ("m.jpg", JPEG, "image/jpeg"))]
        r = await a1.post(f"/calendario/tareas/{suya}/versiones", data={"versionId": f"ve-l1-{d.sufijo}"}, files=archivos)
        assert r.status_code == 201, r.text
        tarjeta = await _tarjeta(c, suya)
        assert tarjeta is not None and tarjeta["columna"] == "esperando" and tarjeta["puedo"]["decidir"] is True
        detalle = await c.get(f"/calendario/tareas/{suya}/entregas")
        assert detalle.status_code == 200, detalle.text
        imagen = detalle.json()["fases"][0]["versiones"][0]["imagenes"][0]["id"]
        assert (await c.get(f"/calendario/entregas/imagenes/{imagen}")).status_code == 200
        # Decide (pide cambios): a quien ve una parte no le viaja el contador de todos.
        r = await c.post(f"/calendario/versiones/ve-l1-{d.sufijo}/decision", json={
            "decision": "cambios", "comentario": "El precio más grande"})
        assert r.status_code == 200, r.text
        assert r.json()["rev"] is None
        assert (await _entregar_link(a1, suya, f"ve-l2-{d.sufijo}")).status_code == 201
        r = await c.post(f"/calendario/tareas/{suya}/mover", json={"desde": "esperando", "a": "finalizado"})
        assert r.status_code == 200, r.text
        assert r.json()["columna"] == "finalizado" and r.json()["rev"] is None
        # Ni mover una acción fuera de lo que ve.
        r = await c.patch(f"/calendario/barras/{d.ahora.id}", json={"desde": d.ciber.desde.isoformat(),
                                                                    "hasta": d.ciber.hasta.isoformat()})
        assert r.status_code == 422
    correr(prueba)


def test_todo_es_sin_limite():
    async def prueba(d):
        datos = (await Cliente(d.http, d.promo).get("/calendario/datos", params={"mundo": MUNDO})).json()
        ids = {b["id"] for b in datos["barras"]}
        assert {d.ahora.id, d.ciber.id, d.viejo.id, d.lejos.id} <= ids
        assert "opaca" not in datos
    correr(prueba)


# ---------------------------------------------------------------------------
# Pedir una tarjeta
# ---------------------------------------------------------------------------

def test_lucia_pide_una_tarjeta_para_la_agencia_y_le_llega_a_toda_la_agencia():
    async def prueba(d):
        tarea_id, r = await _pedir_banners(d, d.lucia)
        assert r["titulo"] == f"{d.ciber.nombre} - Banners: Header y Checkout"
        assert r["para"] == "agencia" and r["agencia"] == f"Agencia Pampa {d.sufijo}"
        assert r["vence"] == (d.ciber.desde - timedelta(days=3)).isoformat()
        assert r["entrega"]["columna"] == "ingresado"
        async with d.Sesion() as s:
            t = await s.get(CalendarioTarea, tarea_id)
            e = await s.get(CalendarioEntrega, tarea_id)
            fases = (await s.execute(select(CalendarioFase).where(CalendarioFase.tarea_id == tarea_id))).scalars().all()
        assert t.opciones == ["Header", "Checkout"] and t.detalles == {"cta": "Ver ofertas"}
        assert t.ancla == "inicio" and t.ancla_dias == -3
        # Una sola fase, por dentro y sin número (26/11/2026).
        assert e.aprobadores == [d.lucia.id] and [f.nombre for f in fases] == ["Pedido"]
        assert "Header (web 1920×416 · mobile 640×260)" in e.brief["detalle"]
        # Un aviso a cada cuenta de la agencia, que dice quién pidió qué; a la otra agencia, nada.
        for u in (d.a1, d.a2):
            avisos = await _avisos(d, u, tarea_id)
            assert len(avisos) == 1 and avisos[0].origen_tipo == "calendario_entrega"
            assert avisos[0].mensaje.startswith(f"Lucia Equipo te pidió: {d.ciber.nombre} - Banners: Header y Checkout.")
        assert await _avisos(d, d.b1, tarea_id) == []
        # La agencia lo ve en su campanita aunque no vea el calendario.
        r = await Cliente(d.http, d.a1).get("/notificaciones")
        assert any(tarea_id in (n["origen_ref"] or "") for n in r.json())
        # Una tarea común: Lucía sí, con calendario.pedidos (17/11/2026: las
        # tareas las crea el equipo). Quien solo edita el calendario, no.
        r = await Cliente(d.http, d.lucia).post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-c-{d.sufijo}", "titulo": "Común", "asignadoA": d.aprob2.id})
        assert r.status_code == 201, r.text
        solo_edita = await _persona(d, "Solo Edita", permisos=("calendario.view", "calendario.edit"))
        r = await Cliente(d.http, solo_edita).post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-c2-{d.sufijo}", "titulo": "Común"})
        assert r.status_code == 403 and "calendario.pedidos" in r.json()["detail"]
        r = await Cliente(d.http, solo_edita).post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-c3-{d.sufijo}", "tipo": "banners", "opciones": ["Header"], "asignadoA": d.lucia.id})
        assert r.status_code == 403
        # Una agencia que no tiene cuentas: no.
        r = await Cliente(d.http, d.lucia).post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-n-{d.sufijo}", "tipo": "totem", "para": "agencia", "agencia": "No Existe SA"})
        assert r.status_code == 422
    correr(prueba)


def test_una_plantilla_con_dos_tarjetas_le_manda_un_solo_aviso_a_cada_uno():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        r = await lider.put(f"/calendario/plantillas/pl-{d.sufijo}", json={
            "mundo": MUNDO, "nombre": "Mega", "tareas": [
                {"id": "t1", "titulo": "Banners", "tipo": "banners", "opciones": ["Header"], "para": "agencia",
                 "agencia": f"Agencia Pampa {d.sufijo}", "ancla": "inicio", "dias": -3},
                {"id": "t2", "titulo": "Cenefas", "tipo": "cenefas", "opciones": ["A4"], "para": "agencia",
                 "agencia": f"Agencia Pampa {d.sufijo}", "ancla": "inicio", "dias": -2},
                {"id": "t3", "titulo": "Retirar carteles", "ancla": "fin", "dias": 1, "asignadoA": d.aprob2.id},
            ]})
        assert r.status_code == 200, r.text
        ids = {"t1": f"ta-p1-{d.sufijo}", "t2": f"ta-p2-{d.sufijo}", "t3": f"ta-p3-{d.sufijo}"}
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/plantilla", json={"plantillaId": f"pl-{d.sufijo}", "ids": ids})
        assert r.status_code == 201, r.text
        assert r.json()["tarjetas"] == 2
        # Un reintento de lo mismo no crea ni avisa otra vez.
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/plantilla", json={"plantillaId": f"pl-{d.sufijo}", "ids": ids})
        assert r.json().get("yaExistia") is True
        for u in (d.a1, d.a2):
            async with d.Sesion() as s:
                avisos = (await s.execute(select(Notificacion).where(
                    Notificacion.user_id == u.id, Notificacion.origen_tipo == "calendario_entrega"))).scalars().all()
            assert len(avisos) == 1 and "te pidió 2 tarjetas" in avisos[0].mensaje
        a1 = Cliente(d.http, d.a1)
        tarjetas = {t["tareaId"]: t for t in (await a1.get("/calendario/entregas", params={"mundo": MUNDO})).json()["tarjetas"]}
        assert set(tarjetas) == {ids["t1"], ids["t2"]}
        assert tarjetas[ids["t1"]]["titulo"] == f"{d.ciber.nombre} - Banners: Header"
        # La tarea común de Tienda no es tarjeta y le llegó el aviso de siempre.
        assert len(await _avisos(d, d.aprob2, ids["t3"])) == 1
    correr(prueba)


def test_otra_agencia_fuera_de_la_plataforma_la_carga_alguien_del_equipo():
    async def prueba(d):
        tarea_id = f"ta-f-{d.sufijo}"
        lider = Cliente(d.http, d.lider)
        r = await lider.post(f"/calendario/barras/{d.ahora.id}/tareas", json={
            "id": tarea_id, "tipo": "mailing", "opciones": ["Físico (impreso)"], "detalles": {"paginas": 16},
            "para": "fuera", "agencia": "Estudio Afuera"})
        assert r.status_code == 422  # falta quién carga
        r = await lider.post(f"/calendario/barras/{d.ahora.id}/tareas", json={
            "id": tarea_id, "tipo": "mailing", "opciones": ["Físico (impreso)"], "detalles": {"paginas": 16},
            "para": "fuera", "agencia": "Estudio Afuera", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text
        tarjeta = await _tarjeta(lider, tarea_id)
        assert tarjeta["hace"] == {"tipo": "fuera", "nombre": "Estudio Afuera", "carga": "Lucia Equipo"}
        # Lucía carga lo que mandó la agencia de afuera.
        r = await Cliente(d.http, d.lucia).post(f"/calendario/tareas/{tarea_id}/versiones", data={
            "versionId": f"ve-f-{d.sufijo}", "link": "https://drive.example.com/folleto"})
        assert r.status_code == 201, r.text
        assert (await _tarjeta(lider, tarea_id))["columna"] == "esperando"
    correr(prueba)


# ---------------------------------------------------------------------------
# El recorrido de una tarjeta
# ---------------------------------------------------------------------------

def test_el_recorrido_completo_con_las_reglas_de_cada_uno():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        a1, a2, b1, lucia = (Cliente(d.http, u) for u in (d.a1, d.a2, d.b1, d.lucia))
        mover = lambda c, desde, a, **kw: c.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": desde, "a": a, **kw})  # noqa: E731

        # La otra agencia no la ve por ningún lado.
        assert await _tarjeta(b1, tarea_id) is None
        assert (await b1.get(f"/calendario/tareas/{tarea_id}/entregas")).status_code == 404
        assert (await mover(b1, "ingresado", "en-proceso")).status_code == 404
        r = await b1.get("/calendario/entregas/buscar", params={"mundo": MUNDO, "q": "ciberlunes banners"})
        assert r.json()["enTablero"] == [] and r.json()["archivadas"] == []

        # La agencia la arranca; no puede finalizarla.
        t = await _tarjeta(a1, tarea_id)
        assert t["puedo"]["mover"] == ["en-proceso", "esperando"]
        assert (await mover(a1, "ingresado", "finalizado")).status_code == 403
        r = await mover(a1, "ingresado", "en-proceso")
        assert r.status_code == 200 and r.json()["columna"] == "en-proceso"
        # Si otra cuenta de la agencia la quiere mover desde donde estaba: ya se movió.
        r = await mover(a2, "ingresado", "en-proceso")
        assert r.status_code == 409 and "En proceso" in r.json()["detail"]
        # A Esperando feedback se llega entregando, no arrastrando.
        assert (await mover(a1, "en-proceso", "esperando")).status_code == 409

        # Entrega con imagen; le avisa a quien aprueba (Lucía).
        archivos = [("imagenes", ("a.jpg", JPEG, "image/jpeg")), ("miniaturas", ("m.jpg", JPEG, "image/jpeg"))]
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": f"ve-1-{d.sufijo}"}, files=archivos)
        assert r.status_code == 201, r.text
        assert (await _tarjeta(lucia, tarea_id))["columna"] == "esperando"
        assert len(await _avisos(d, d.lucia, tarea_id)) == 1
        # La agencia no se la devuelve ni la aprueba.
        assert (await mover(a1, "esperando", "en-proceso", comentario="x")).status_code == 403
        assert (await mover(a1, "esperando", "finalizado")).status_code == 403

        # Lucía la devuelve: sin decir qué cambiar, no.
        assert (await mover(lucia, "esperando", "en-proceso")).status_code == 422
        r = await mover(lucia, "esperando", "en-proceso", comentario="El precio más grande")
        assert r.status_code == 200 and r.json()["columna"] == "en-proceso"
        t = await _tarjeta(a1, tarea_id)
        assert t["volvioConCambios"] is True and t["columna"] == "en-proceso"
        for u in (d.a1, d.a2):
            cambios = [n for n in await _avisos(d, u, tarea_id) if n.origen_ref.endswith(":cambios")]
            assert len(cambios) == 1

        # Reentrega (con un link solo) y Lucía la finaliza.
        r = await a2.post(f"/calendario/tareas/{tarea_id}/versiones", data={
            "versionId": f"ve-2-{d.sufijo}", "link": "https://drive.example.com/ronda2"})
        assert r.status_code == 201, r.text
        r = await mover(lucia, "esperando", "finalizado")
        assert r.status_code == 200 and r.json()["columna"] == "finalizado"
        for u in (d.a1, d.a2):
            aprobadas = [n for n in await _avisos(d, u, tarea_id) if n.origen_ref.endswith(":aprobada")]
            assert len(aprobadas) == 1
        # Quien la creó es quien la aprobó: no se avisa a sí misma.
        assert not [n for n in await _avisos(d, d.lucia, tarea_id) if n.origen_ref.endswith(":hecha")]

        # Archivado a mano y de vuelta.
        assert (await mover(a1, "finalizado", "archivado")).status_code == 403
        assert (await mover(lucia, "finalizado", "archivado")).json()["columna"] == "archivado"
        # «Ver más» de Archivado: la ve quien la lleva; ni la otra agencia ni
        # un interno con el alcance limitado al que no le toca (revisión del
        # 16/11/2026: antes solo lo pedía Lucía, que ve todo).
        def ids_de(r):
            assert r.status_code == 200, r.text
            return [t["tareaId"] for t in r.json()["tarjetas"]]
        assert tarea_id in ids_de(await lucia.get("/calendario/entregas/archivadas", params={"mundo": MUNDO}))
        for otro in (b1, Cliente(d.http, d.limitado)):
            assert tarea_id not in ids_de(await otro.get("/calendario/entregas/archivadas", params={"mundo": MUNDO}))
        assert (await mover(lucia, "archivado", "finalizado")).json()["columna"] == "finalizado"

        # 11 días después (fecha simulada: la finalización y el desarchivo,
        # 11 días antes), pasa sola a Archivado; el loop diario lo anota.
        async with d.Sesion() as s:
            e = await s.get(CalendarioEntrega, tarea_id)
            e.finalizada_at = datetime.now(timezone.utc) - timedelta(days=11)
            e.desarchivada_at = datetime.now(timezone.utc) - timedelta(days=11)
            await s.commit()
        assert (await _tarjeta(lucia, tarea_id))["columna"] == "archivado"
        async with d.Sesion() as s:
            assert await reglas.archivar_finalizadas(s) >= 1
            e = await s.get(CalendarioEntrega, tarea_id)
            assert e.archivada_at is not None and e.archivada_por_id is None

        # A los 30 días en Archivado ya ni se carga; el buscador la encuentra aparte.
        async with d.Sesion() as s:
            e = await s.get(CalendarioEntrega, tarea_id)
            e.archivada_at = datetime.now(timezone.utc) - timedelta(days=31)
            await s.commit()
        assert await _tarjeta(lucia, tarea_id) is None
        for q in ("ciberlunes banners", f"Ciberlunes {d.sufijo} - Banners", "CÍBERLUNES   banners"):
            r = await a1.get("/calendario/entregas/buscar", params={"mundo": MUNDO, "q": q})
            assert [t["tareaId"] for t in r.json()["archivadas"]] == [tarea_id], (q, r.text)
        # La otra agencia, tampoco en lo archivado de verdad.
        r = await b1.get("/calendario/entregas/buscar", params={"mundo": MUNDO, "q": "ciberlunes banners"})
        assert r.json()["enTablero"] == [] and r.json()["archivadas"] == []
        # Y se abre, con sus materiales.
        detalle = (await a1.get(f"/calendario/tareas/{tarea_id}/entregas")).json()
        imagen = detalle["fases"][0]["versiones"][0]["imagenes"][0]["id"]
        assert (await lucia.get(f"/calendario/entregas/imagenes/{imagen}")).status_code == 200
    correr(prueba)


def test_con_cadena_de_aprobadores_finaliza_recien_cuando_aprueba_el_ultimo():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lider)
        lider, marca, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.aprob2), Cliente(d.http, d.a1)
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.aprob2.id, d.lucia.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text
        await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={
            "versionId": f"ve-c-{d.sufijo}", "link": "https://drive.example.com/c"})
        lucia = Cliente(d.http, d.lucia)
        # A Lucía todavía no le toca: primero aprueba Marca.
        t = await _tarjeta(lucia, tarea_id)
        assert t["puedo"]["decidir"] is False
        # La agencia no la finaliza. (Lucía sí podría llevarla a mano: el
        # tablero es libre para el equipo desde el 18/11/2026.)
        r = await a1.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": "esperando", "a": "finalizado"})
        assert r.status_code == 403
        r = await marca.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": "esperando", "a": "finalizado"})
        assert r.status_code == 200 and r.json()["columna"] == "esperando"  # sigue esperando a Lucía
        r = await lucia.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": "esperando", "a": "finalizado"})
        assert r.status_code == 200 and r.json()["columna"] == "finalizado"
        # Finalizada: a la agencia y a quien la creó (el líder), una vez.
        assert len([n for n in await _avisos(d, d.lider, tarea_id) if n.origen_ref.endswith(":hecha")]) == 1
    correr(prueba)


def test_el_tablero_carga_poco_y_pagina_lo_archivado():
    async def prueba(d):
        lucia = Cliente(d.http, d.lucia)
        ids = []
        for i in range(25):
            tarea_id, _ = await _pedir_banners(d, d.lucia, barra=d.ahora, tarea_id=f"ta-arch{i}-{d.sufijo}")
            ids.append(tarea_id)
        async with d.Sesion() as s:
            for i, tarea_id in enumerate(ids):
                e = await s.get(CalendarioEntrega, tarea_id)
                e.momento, e.fase_actual_id = "aprobada", None
                e.finalizada_at = datetime.now(timezone.utc) - timedelta(days=12 + i)
            await s.commit()
        r = (await lucia.get("/calendario/entregas", params={"mundo": MUNDO})).json()
        archivadas = [t for t in r["tarjetas"] if t["columna"] == "archivado"]
        # 25 (o más, si la base de prueba ya tenía): viajan las primeras 20 y
        # se dice cuántas hay.
        assert len(archivadas) == 20
        assert r["archivadas"]["total"] >= 25 and r["archivadas"]["mostradas"] == 20
        # Liviana: ni historia ni marcas.
        assert "fases" not in archivadas[0] and "marcas" not in str(archivadas[0])
        # "Ver más", de a 20, hasta traerlas todas.
        vistas = {t["tareaId"] for t in archivadas}
        desde = 20
        while desde < r["archivadas"]["total"]:
            mas = (await lucia.get("/calendario/entregas/archivadas", params={"mundo": MUNDO, "desde": desde})).json()
            assert 0 < len(mas["tarjetas"]) <= 20
            vistas |= {t["tareaId"] for t in mas["tarjetas"]}
            desde = mas["hasta"]
        assert vistas >= set(ids)
    correr(prueba)


# ---------------------------------------------------------------------------
# Lo que encontró la revisión del 16/11/2026
# ---------------------------------------------------------------------------

def test_quien_pide_y_carga_lo_de_una_agencia_de_afuera_lo_puede_aprobar():
    """El camino por defecto del formulario: Lucía pide un mailing a una agencia
    de afuera y lo carga ella. Antes la tarjeta quedaba trabada en Esperando
    feedback: era la única aprobadora y no podía decidir sobre lo que subió."""
    async def prueba(d):
        tarea_id = f"ta-fa-{d.sufijo}"
        lucia = Cliente(d.http, d.lucia)
        r = await lucia.post(f"/calendario/barras/{d.ahora.id}/tareas", json={
            "id": tarea_id, "tipo": "mailing", "opciones": ["Físico (impreso)"], "detalles": {"paginas": 16},
            "para": "fuera", "agencia": "Estudio Afuera", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text
        r = await lucia.post(f"/calendario/tareas/{tarea_id}/versiones", data={
            "versionId": f"ve-fa-{d.sufijo}", "link": "https://drive.example.com/folleto"})
        assert r.status_code == 201, r.text
        tarjeta = await _tarjeta(lucia, tarea_id)
        assert tarjeta["columna"] == "esperando" and tarjeta["puedo"]["decidir"] is True
        # Es la única que decide: ve lo que encontró la IA (antes, no).
        detalle = (await lucia.get(f"/calendario/tareas/{tarea_id}/entregas")).json()
        assert detalle["puedo"]["verRevisionIA"] is True
        assert (await lucia.get(f"/calendario/versiones/ve-fa-{d.sufijo}/revision-ia")).status_code == 200
        # «Configurar» con quien carga entre quienes aprueban: se puede guardar
        # (antes daba 422 y había que sacarla de la cadena). Revisión del 16/11/2026.
        fase = detalle["fases"][0]["id"]
        r = await Cliente(d.http, d.lider).put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "otro", "aprobadores": [d.lucia.id], "fases": [{"id": fase, "nombre": "Entrega"}]})
        assert r.status_code == 200, r.text
        r = await lucia.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": "esperando", "a": "finalizado"})
        assert r.status_code == 200, r.text
        assert (await _tarjeta(lucia, tarea_id))["columna"] == "finalizado"
        # El retrabajo de esa ronda es de la agencia de afuera, no de Lucía.
        r = await Cliente(d.http, d.lider).get("/calendario/entregas/metricas", params={"mundo": MUNDO})
        assert r.status_code == 200, r.text
        grupos = {g["clave"]: g for g in r.json()["porResponsable"]}
        assert d.lucia.id not in grupos
        assert grupos["fuera:estudio afuera"]["nombre"] == "Estudio Afuera (agencia de afuera)"
    correr(prueba)


def test_una_pieza_de_tienda_que_uno_se_pide_a_si_mismo_la_aprueba_otro():
    """Nadie decide sobre lo que subió: si Lucía se pide una pieza a sí misma no
    puede quedar de única aprobadora. Nace sin cadena, al entregar se les avisa
    a quienes pueden aprobar como respaldo, y uno de ellos la finaliza."""
    async def prueba(d):
        tarea_id = f"ta-yo-{d.sufijo}"
        lucia = Cliente(d.http, d.lucia)
        r = await lucia.post(f"/calendario/barras/{d.ahora.id}/tareas", json={
            "id": tarea_id, "tipo": "banners", "opciones": ["Header"], "para": "tienda", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text
        async with d.Sesion() as s:
            assert (await s.get(CalendarioEntrega, tarea_id)).aprobadores == []
        r = await lucia.post(f"/calendario/tareas/{tarea_id}/versiones", data={
            "versionId": f"ve-yo-{d.sufijo}", "link": "https://drive.example.com/banner"})
        assert r.status_code == 201, r.text
        # Les llegó a quienes lideran (y no a ella ni a la agencia).
        assert len(await _avisos(d, d.lider, tarea_id)) == 1
        assert await _avisos(d, d.lucia, tarea_id) == [] and await _avisos(d, d.a1, tarea_id) == []
        # Ella no la aprueba: decide otro.
        assert (await _tarjeta(lucia, tarea_id))["puedo"]["decidir"] is False
        r = await Cliente(d.http, d.lider).post(
            f"/calendario/tareas/{tarea_id}/mover", json={"desde": "esperando", "a": "finalizado"})
        assert r.status_code == 200, r.text
        # Pedida para otra persona, sigue como siempre: la aprueba quien la pidió.
        otra = f"ta-otra-{d.sufijo}"
        r = await lucia.post(f"/calendario/barras/{d.ahora.id}/tareas", json={
            "id": otra, "tipo": "banners", "opciones": ["Header"], "para": "tienda", "asignadoA": d.aprob2.id})
        assert r.status_code == 201, r.text
        async with d.Sesion() as s:
            assert (await s.get(CalendarioEntrega, otra)).aprobadores == [d.lucia.id]
    correr(prueba)


def test_al_renombrar_o_copiar_la_accion_las_tarjetas_llevan_el_nombre_nuevo():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        a_mano = f"ta-mano-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": a_mano, "titulo": "Revisar textos", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text

        r = await lider.patch(f"/calendario/barras/{d.ciber.id}", json={"nombre": f"Ciber Monday {d.sufijo}"})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            assert (await s.get(CalendarioTarea, tarea_id)).titulo == f"Ciber Monday {d.sufijo} - Banners: Header y Checkout"
            assert (await s.get(CalendarioTarea, a_mano)).titulo == "Revisar textos"   # la escrita a mano no se toca

        copia = f"br-copia-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/copiar", json={
            "id": copia, "desde": (d.hoy + timedelta(days=20)).isoformat(), "nombre": f"Hot Sale {d.sufijo}"})
        assert r.status_code == 201, r.text
        tareas = r.json()["barra"]["tareas"]
        pieza = next(x for x in tareas if x.get("tipo") == "banners")
        assert pieza["titulo"] == f"Hot Sale {d.sufijo} - Banners: Header y Checkout"
        # La copia ya trae su tarjeta: la ficha no la muestra como tarea común.
        assert pieza.get("entrega"), pieza
        # Y a la agencia le llegó con el nombre de la acción nueva.
        avisos = await _avisos(d, d.a1, pieza["id"])
        assert avisos and f"Hot Sale {d.sufijo} - Banners" in avisos[0].mensaje
    correr(prueba)


def test_corregir_la_empresa_de_la_agencia_no_le_saca_las_tarjetas_ni_el_calendario():
    async def prueba(d):
        promo = Cliente(d.http, d.promo)
        # Estudio Sur tiene una sola cuenta, con el calendario habilitado a 1 mes.
        assert (await promo.patch(f"/admin/users/{d.b1.id}/alcance", json={"calendario_alcance": "1m"})).status_code == 200
        tarea_id, _ = await _pedir_banners(d, d.lider, agencia=f"Estudio Sur {d.sufijo}")
        assert await _tarjeta(Cliente(d.http, d.b1), tarea_id) is not None

        # «Sí, pasarlas» (desde el 21/11/2026 el panel pregunta antes).
        r = await promo.patch(f"/admin/users/{d.b1.id}/externo", json={
            "es_externo": True, "empresa": f"Estudio del Sur {d.sufijo}", "pasar_tarjetas": True})
        assert r.status_code == 200, r.text
        # La respuesta dice cuántas pasaron al nombre nuevo.
        assert (r.json()["tarjetas_pasadas"], r.json()["plantillas_pasadas"]) == (1, 0)
        # Sigue viendo su tarjeta (pasó al nombre nuevo) y conserva su alcance.
        assert await _tarjeta(Cliente(d.http, d.b1), tarea_id) is not None
        async with d.Sesion() as s:
            assert (await s.get(CalendarioTarea, tarea_id)).agencia == f"Estudio del Sur {d.sufijo}"
            assert (await s.get(User, d.b1.id)).calendario_alcance == "1m"

        # Pampa tiene dos cuentas: si una se va a otra empresa, las tarjetas
        # siguen siendo de la agencia (de la otra cuenta), no se van con ella.
        de_pampa, _ = await _pedir_banners(d, d.lider)
        r = await promo.patch(f"/admin/users/{d.a1.id}/externo", json={
            "es_externo": True, "empresa": f"Otra Agencia {d.sufijo}"})
        assert r.status_code == 200, r.text
        assert (r.json()["tarjetas_pasadas"], r.json()["plantillas_pasadas"]) == (0, 0)
        assert await _tarjeta(Cliente(d.http, d.a2), de_pampa) is not None
        assert await _tarjeta(Cliente(d.http, d.a1), de_pampa) is None
    correr(prueba)


def test_pasar_a_alguien_del_equipo_a_externo_lo_deja_sin_calendario():
    async def prueba(d):
        promo = Cliente(d.http, d.promo)
        r = await promo.patch(f"/admin/users/{d.aprob2.id}/externo", json={"es_externo": True, "empresa": "Agencia X"})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            assert (await s.get(User, d.aprob2.id)).calendario_alcance == "nada"
    correr(prueba)


def test_lo_que_no_se_ve_tampoco_se_borra():
    async def prueba(d):
        # Con alcance de 1 mes, una acción de dentro de dos meses; y sin calendario, cualquiera.
        for usuario, barra in ((d.limitado, d.ciber), (d.sin_cal, d.ahora)):
            r = await d.http.delete(
                f"{API}/calendario/barras/{barra.id}", headers=Cliente(d.http, usuario).headers)
            assert r.status_code == 404, (usuario.full_name, r.status_code)
            async with d.Sesion() as s:
                assert await s.get(CalendarioBarra, barra.id) is not None
        # La que sí ve, la borra.
        r = await d.http.delete(f"{API}/calendario/barras/{d.ahora.id}", headers=Cliente(d.http, d.limitado).headers)
        assert r.status_code == 200, r.text
    correr(prueba)


def test_al_equipo_sus_tareas_le_llegan_aunque_no_vea_la_accion():
    """Un diseñador con el calendario en «1 mes» o «No lo ve»: lo que le asignan
    le aparece igual en Mis tareas y en la campanita (antes vencía sin que se
    enterara). De la acción ve el nombre, sin enlace a una ficha que no abre."""
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        casos = ((d.limitado, d.ciber, f"ta-l-{d.sufijo}"), (d.sin_cal, d.ahora, f"ta-s-{d.sufijo}"))
        for usuario, barra, tarea_id in casos:
            r = await lider.post(f"/calendario/barras/{barra.id}/tareas", json={
                "id": tarea_id, "titulo": "Preparar el brief", "asignadoA": usuario.id})
            assert r.status_code == 201, r.text
            c = Cliente(d.http, usuario)
            mias = (await c.get("/calendario/mis-tareas")).json()
            tarea = next((x for x in mias if x["id"] == tarea_id), None)
            assert tarea is not None, usuario.full_name
            assert tarea["accion"]["nombre"] == barra.nombre and tarea["accion"].get("fueraDeAlcance") is True
            avisos = (await c.get("/notificaciones")).json()
            assert any(tarea_id in (n["origen_ref"] or "") for n in avisos), usuario.full_name
            # La ficha de esa acción sigue cerrada para esa persona.
            assert (await c.get(f"/calendario/ubicar/{barra.id}")).status_code == 404
            # Don Tino, con la misma regla (19/11/2026: "Don Tino debe amoldarse
            # a cada usuario"): «¿qué tengo pendiente?» la nombra, sin link a una
            # ficha que no abre; y la ficha sigue cerrada.
            async with d.Sesion() as s:
                quien = await s.get(User, usuario.id)
                datos = json.loads(await cc.ejecutar("calendario_tareas", {"responsable": "yo"}, quien, s))
                assert [t["titulo"] for t in datos["tareas"]] == ["Preparar el brief"], usuario.full_name
                accion = datos["tareas"][0]["accion"]
                assert accion["nombre"] == barra.nombre and accion["fuera_de_lo_que_ve"] is True
                assert "link" not in accion and "id" not in accion
                cerrada = json.loads(await cc.ejecutar("calendario_accion", {"accion_id": barra.id}, quien, s))
                assert "error" in cerrada
        # Una hecha de una acción fuera de su alcance ya no se le muestra.
        r = await Cliente(d.http, d.limitado).patch(f"/calendario/tareas/{casos[0][2]}", json={"estado": "hecha"})
        assert r.status_code == 200, r.text
        mias = (await Cliente(d.http, d.limitado).get("/calendario/mis-tareas")).json()
        assert all(x["id"] != casos[0][2] for x in mias)
        async with d.Sesion() as s:
            quien = await s.get(User, d.limitado.id)
            texto = await cc.ejecutar("calendario_tareas", {"responsable": "yo", "estados": ["hecha"]}, quien, s)
            assert "Preparar el brief" not in texto
        # Quien ve todo no tiene ninguna marcada como fuera de alcance.
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-t-{d.sufijo}", "titulo": "Otra", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text
        mias = (await Cliente(d.http, d.lucia).get("/calendario/mis-tareas")).json()
        assert all("fueraDeAlcance" not in x["accion"] for x in mias)
    correr(prueba)


def test_colocacion_respeta_el_alcance_del_calendario():
    async def prueba(d):
        # Sin calendario no hay lista de acciones con fotos; con 1 mes, la ficha
        # de fotos de una acción de dentro de dos meses no existe para esa persona.
        assert (await Cliente(d.http, d.sin_cal).get("/colocacion/resumen", params={"mundo": MUNDO})).status_code == 403
        limitado = Cliente(d.http, d.limitado)
        assert (await limitado.get("/colocacion/resumen", params={"mundo": MUNDO})).status_code == 200
        assert (await limitado.get(f"/colocacion/acciones/{d.ciber.id}")).status_code == 404
        assert (await limitado.get(f"/colocacion/acciones/{d.ahora.id}")).status_code == 200
        assert (await Cliente(d.http, d.lucia).get(f"/colocacion/acciones/{d.ciber.id}")).status_code == 200
    correr(prueba)


# ---------------------------------------------------------------------------
# La tanda de arreglos del servidor (revisión del 16/11/2026)
# ---------------------------------------------------------------------------

def test_una_pieza_cancelada_se_archiva_y_se_puede_sacar_del_archivo():
    """Antes una pieza cancelada quedaba para siempre en Ingresado o En
    proceso, en rojo, para la agencia y para el equipo: solo se archivaba una
    finalizada, y cerrar la tarea a mano («hecha») no tocaba la tarjeta. Ahora
    el equipo la archiva desde el tablero (y la tarea se cierra), o quien
    lidera cierra la tarea y la tarjeta se archiva; reabrirla la trae de vuelta."""
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        a1, lucia, lider = Cliente(d.http, d.a1), Cliente(d.http, d.lucia), Cliente(d.http, d.lider)
        mover = lambda c, desde, a, **kw: c.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": desde, "a": a, **kw})  # noqa: E731

        async def con_cambios(c):
            return [t["tareaId"] for t in (await c.get("/calendario/mis-entregas")).json()["conCambios"]]

        # La ficha sigue al tablero: arrancarla la pone en proceso; volverla, en pendiente.
        assert (await mover(a1, "ingresado", "en-proceso")).status_code == 200
        assert await _estado(d, tarea_id) == "en-proceso"
        assert (await mover(a1, "en-proceso", "ingresado")).status_code == 200
        assert await _estado(d, tarea_id) == "pendiente"

        # La agencia no la archiva; el equipo sí, desde Ingresado.
        assert (await mover(a1, "ingresado", "archivado")).status_code == 403
        r = await mover(lucia, "ingresado", "archivado")
        assert r.status_code == 200 and r.json()["columna"] == "archivado", r.text
        assert await _estado(d, tarea_id) == "hecha"
        t = await _tarjeta(a1, tarea_id)
        assert t["columna"] == "archivado" and t["archivadaEl"] is not None
        assert t["puedo"]["entregar"] is False and t["puedo"]["mover"] == []
        assert (await a1.get(f"/calendario/tareas/{tarea_id}/entregas")).json()["puedo"]["entregar"] is False
        assert (await _entregar_link(a1, tarea_id, f"ve-x-{d.sufijo}")).status_code == 409
        # En el calendario también: la tarea lleva su tarjeta en Archivado.
        datos = (await Cliente(d.http, d.promo).get("/calendario/datos", params={"mundo": MUNDO})).json()
        tareas = next(b for b in datos["barras"] if b["id"] == d.ciber.id)["tareas"]
        assert next(x for x in tareas if x["id"] == tarea_id)["entrega"]["columna"] == "archivado"
        # Sale del archivo a su columna, y la tarea se reabre. (El equipo la
        # podría llevar a cualquiera: el tablero es libre desde el 18/11/2026.)
        assert "ingresado" in (await _tarjeta(lucia, tarea_id))["puedo"]["mover"]
        r = await mover(lucia, "archivado", "ingresado")
        assert r.status_code == 200 and r.json()["columna"] == "ingresado", r.text
        assert await _estado(d, tarea_id) == "pendiente"

        # Vuelve con cambios y quien lidera la cierra con el tilde de la ficha:
        # la tarjeta pasa a Archivado y deja de esperar a la agencia.
        assert (await _entregar_link(a1, tarea_id, f"ve-c1-{d.sufijo}")).status_code == 201
        assert (await mover(lucia, "esperando", "en-proceso", comentario="El precio más grande")).status_code == 200
        assert tarea_id in await con_cambios(a1)
        assert (await lider.patch(f"/calendario/tareas/{tarea_id}", json={"estado": "hecha"})).status_code == 200
        assert (await _tarjeta(a1, tarea_id))["columna"] == "archivado"
        assert tarea_id not in await con_cambios(a1)
        assert (await _entregar_link(a1, tarea_id, f"ve-c2-{d.sufijo}")).status_code == 409
        # Si la reabre, la tarjeta vuelve sola a su columna.
        assert (await lider.patch(f"/calendario/tareas/{tarea_id}", json={"estado": "en-proceso"})).status_code == 200
        t = await _tarjeta(a1, tarea_id)
        assert t["columna"] == "en-proceso" and t["volvioConCambios"] is True and t["puedo"]["entregar"] is True
        assert tarea_id in await con_cambios(a1)

        # Cerrada otra vez, a los 30 días en Archivado ya no se carga: la
        # encuentra el buscador, aparte.
        assert (await lider.patch(f"/calendario/tareas/{tarea_id}", json={"estado": "hecha"})).status_code == 200
        async with d.Sesion() as s:
            e = await s.get(CalendarioEntrega, tarea_id)
            e.archivada_at = datetime.now(timezone.utc) - timedelta(days=31)
            await s.commit()
        assert await _tarjeta(lucia, tarea_id) is None
        r = await lucia.get("/calendario/entregas/buscar", params={"mundo": MUNDO, "q": f"Ciberlunes {d.sufijo} banners"})
        assert r.json()["enTablero"] == [] and [t["tareaId"] for t in r.json()["archivadas"]] == [tarea_id]
    correr(prueba)


def test_el_archivado_nocturno_deja_en_paz_lo_que_no_le_toca():
    """La pasada diaria archiva lo finalizado hace 10 días o más y lo que
    quedó sin terminar con la tarea cerrada a mano (de antes de este
    arreglo). No toca una finalizada hace 9 días, una que alguien sacó del
    archivo hace 2, ni una activa con la tarea abierta."""
    async def prueba(d):
        ids = {}
        for clave in ("nueve", "desarchivada", "once", "activa", "cerrada"):
            ids[clave], _ = await _pedir_banners(d, d.lucia, barra=d.ahora, tarea_id=f"ta-n{clave}-{d.sufijo}")
        ahora = datetime.now(timezone.utc)
        async with d.Sesion() as s:
            for clave, (fin, desarchivada) in {"nueve": (9, None), "desarchivada": (20, 2), "once": (11, None)}.items():
                e = await s.get(CalendarioEntrega, ids[clave])
                e.momento, e.fase_actual_id = "aprobada", None
                e.finalizada_at = ahora - timedelta(days=fin)
                e.desarchivada_at = ahora - timedelta(days=desarchivada) if desarchivada else None
            # Cerrada a mano antes de que cerrarla archivara la tarjeta.
            (await s.get(CalendarioTarea, ids["cerrada"])).estado = "hecha"
            await s.commit()
        async with d.Sesion() as s:
            assert await reglas.archivar_finalizadas(s) >= 2
        async with d.Sesion() as s:
            entregas = {clave: await s.get(CalendarioEntrega, tid) for clave, tid in ids.items()}
        assert entregas["once"].archivada_at is not None and entregas["once"].archivada_por_id is None
        assert entregas["cerrada"].archivada_at is not None
        for clave in ("nueve", "desarchivada", "activa"):
            assert entregas[clave].archivada_at is None, clave
        assert (await _tarjeta(Cliente(d.http, d.lucia), ids["cerrada"]))["columna"] == "archivado"
    correr(prueba)


def test_agregarle_una_fase_a_una_finalizada_la_reabre():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lider)
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        mover = lambda desde, a: lider.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": desde, "a": a})  # noqa: E731
        assert (await _entregar_link(a1, tarea_id, f"ve-r1-{d.sufijo}")).status_code == 201
        assert (await mover("esperando", "finalizado")).json()["columna"] == "finalizado"
        assert (await mover("finalizado", "archivado")).json()["columna"] == "archivado"
        assert await _estado(d, tarea_id) == "hecha"
        fase = (await lider.get(f"/calendario/tareas/{tarea_id}/entregas")).json()["fases"][0]["id"]
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.lider.id],
            "fases": [{"id": fase, "nombre": "Entrega"}, {"nombre": "Ajuste final"}]})
        assert r.status_code == 200, r.text
        assert (await _tarjeta(lider, tarea_id))["columna"] == "en-proceso"
        async with d.Sesion() as s:
            e = await s.get(CalendarioEntrega, tarea_id)
            assert e.momento == "produccion" and e.finalizada_at is None and e.archivada_at is None
        assert await _estado(d, tarea_id) == "en-proceso"
        assert (await _entregar_link(a1, tarea_id, f"ve-r2-{d.sufijo}")).status_code == 201
        assert (await mover("esperando", "finalizado")).json()["columna"] == "finalizado"
        assert await _estado(d, tarea_id) == "hecha"
    correr(prueba)


def test_corregir_el_nombre_de_la_agencia_corrige_sus_plantillas():
    """«Publisis» pasa a llamarse «Publicis»: las plantillas que la nombran
    pasan al nombre nuevo, como sus tarjetas. Y si al aplicar una plantilla
    alguna agencia no tiene cuentas, la respuesta lo dice."""
    async def prueba(d):
        lider, promo = Cliente(d.http, d.lider), Cliente(d.http, d.promo)
        plantilla = f"pl-sur-{d.sufijo}"
        r = await lider.put(f"/calendario/plantillas/{plantilla}", json={
            "mundo": MUNDO, "nombre": "Mega", "tareas": [
                {"id": "t1", "titulo": "Banners", "tipo": "banners", "opciones": ["Header"], "para": "agencia",
                 "agencia": f"Estudio Sur {d.sufijo}", "ancla": "inicio", "dias": -3},
                {"id": "t2", "titulo": "Retirar carteles", "ancla": "fin", "dias": 1},
            ]})
        assert r.status_code == 200, r.text
        # «Sí, pasarlas» (desde el 21/11/2026 el panel pregunta antes).
        r = await promo.patch(f"/admin/users/{d.b1.id}/externo", json={
            "es_externo": True, "empresa": f"Estudio del Sur {d.sufijo}", "pasar_tarjetas": True})
        assert r.status_code == 200, r.text
        assert (r.json()["tarjetas_pasadas"], r.json()["plantillas_pasadas"]) == (0, 1)
        async with d.Sesion() as s:
            tareas = (await s.get(CalendarioPlantilla, plantilla)).tareas
        assert tareas[0]["agencia"] == f"Estudio del Sur {d.sufijo}" and tareas[1].get("agencia") is None

        ids = {"t1": f"ta-s1-{d.sufijo}", "t2": f"ta-s2-{d.sufijo}"}
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/plantilla", json={"plantillaId": plantilla, "ids": ids})
        assert r.status_code == 201, r.text
        assert r.json()["agenciasSinCuentas"] == []
        assert await _tarjeta(Cliente(d.http, d.b1), ids["t1"]) is not None
        assert len(await _avisos(d, d.b1, ids["t1"])) == 1

        # El respaldo: una agencia que se quedó sin cuentas. La tarjeta nace
        # igual (la ve el equipo), y la respuesta lo dice para avisarlo.
        async with d.Sesion() as s:
            (await s.get(User, d.b1.id)).is_active = False
            await s.commit()
        ids = {"t1": f"ta-s3-{d.sufijo}", "t2": f"ta-s4-{d.sufijo}"}
        r = await lider.post(f"/calendario/barras/{d.ahora.id}/plantilla", json={"plantillaId": plantilla, "ids": ids})
        assert r.status_code == 201, r.text
        assert r.json()["agenciasSinCuentas"] == [f"Estudio del Sur {d.sufijo}"]
    correr(prueba)


def test_cambiar_de_tablero_a_la_unica_cuenta_no_se_lleva_las_tarjetas():
    """Revisión del 19/11/2026: Fer, la única cuenta de Diseñadores (una
    agencia externa, como Publicis), pasa a Publicis porque se eligió mal, y
    después vuelve. Eso se tomaba como «le corrigieron el nombre a la
    agencia»: se llevaba a Publicis todas las tarjetas y las plantillas de
    Diseñadores, y al volver se traía las de Publicis. Un tablero no se
    renombra: cada tarjeta y cada plantilla se queda en el suyo, aunque se
    pida pasarlas. Corregir el nombre de una agencia que no es un tablero
    («Publisis» -> «Publicis») las sigue pasando si se pide (desde el
    21/11/2026 el panel pregunta antes), y la respuesta dice cuántas."""
    async def prueba(d):
        lider, promo = Cliente(d.http, d.lider), Cliente(d.http, d.promo)
        fer = await _persona(d, "Fer Disenia", externo=True, empresa="Diseñadores")
        de_dis, de_pub = f"ta-vd-{d.sufijo}", f"ta-vp-{d.sufijo}"
        for tarea_id, agencia in ((de_dis, "Diseñadores"), (de_pub, "Publicis")):
            r = await lider.post(f"/calendario/barras/{d.ahora.id}/tareas", json={
                "id": tarea_id, "tipo": "push", "para": "agencia", "agencia": agencia})
            assert r.status_code == 201, r.text
        plantilla = f"pl-vuelta-{d.sufijo}"
        r = await lider.put(f"/calendario/plantillas/{plantilla}", json={
            "mundo": MUNDO, "nombre": "Mega", "tareas": [
                {"id": "t1", "titulo": "Push", "tipo": "push", "para": "agencia", "agencia": "Diseñadores",
                 "ancla": "inicio", "dias": -3},
                {"id": "t2", "titulo": "Banners", "tipo": "banners", "opciones": ["Header"], "para": "agencia",
                 "agencia": "Publicis", "ancla": "inicio", "dias": -2},
            ]})
        assert r.status_code == 200, r.text

        async def cada_una_en_su_tablero():
            async with d.Sesion() as s:
                assert (await s.get(CalendarioTarea, de_dis)).agencia == "Diseñadores"
                assert (await s.get(CalendarioTarea, de_pub)).agencia == "Publicis"
                tareas = (await s.get(CalendarioPlantilla, plantilla)).tareas
            assert [t["agencia"] for t in tareas] == ["Diseñadores", "Publicis"]

        # Ida y vuelta, aunque se pida pasarlas.
        for empresa in ("Publicis", "Diseñadores"):
            r = await promo.patch(f"/admin/users/{fer.id}/externo", json={
                "es_externo": True, "empresa": empresa, "pasar_tarjetas": True})
            assert r.status_code == 200, r.text
            assert r.json()["empresa"] == empresa
            assert (r.json()["tarjetas_pasadas"], r.json()["plantillas_pasadas"]) == (0, 0)
            await cada_una_en_su_tablero()
        # De vuelta en Diseñadores, Fer ve su tarjeta y no la de Publicis.
        c = Cliente(d.http, fer)
        assert await _tarjeta(c, de_dis) is not None
        assert await _tarjeta(c, de_pub) is None
        # Con el tablero escrito de otra forma («DISENADORES», guardado a mano
        # antes del 19/11) es el mismo tablero: tampoco se lleva nada.
        async with d.Sesion() as s:
            (await s.get(User, fer.id)).empresa = "DISENADORES"
            await s.commit()
        r = await promo.patch(f"/admin/users/{fer.id}/externo", json={
            "es_externo": True, "empresa": "Another Monday", "pasar_tarjetas": True})
        assert r.status_code == 200, r.text
        assert (r.json()["tarjetas_pasadas"], r.json()["plantillas_pasadas"]) == (0, 0)
        await cada_una_en_su_tablero()

        # «Publisis» no es un tablero: es Publicis mal escrito. Su única
        # cuenta pasa a Publicis y, si se pide («Sí, pasarlas»), se lleva su
        # tarjeta y su plantilla.
        publisis = await _persona(d, "Pato Publisis", externo=True, empresa=f"Publisis {d.sufijo}")
        mal_escrita = f"ta-vm-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ahora.id}/tareas", json={
            "id": mal_escrita, "tipo": "push", "para": "agencia", "agencia": f"Publisis {d.sufijo}"})
        assert r.status_code == 201, r.text
        r = await lider.put(f"/calendario/plantillas/{plantilla}-m", json={
            "mundo": MUNDO, "nombre": "Mal escrita", "tareas": [
                {"id": "t1", "titulo": "Push", "tipo": "push", "para": "agencia", "agencia": f"Publisis {d.sufijo}",
                 "ancla": "inicio", "dias": -3}]})
        assert r.status_code == 200, r.text
        r = await promo.patch(f"/admin/users/{publisis.id}/externo", json={
            "es_externo": True, "empresa": "Publicis", "pasar_tarjetas": True})
        assert r.status_code == 200, r.text
        assert (r.json()["tarjetas_pasadas"], r.json()["plantillas_pasadas"]) == (1, 1)
        async with d.Sesion() as s:
            assert (await s.get(CalendarioTarea, mal_escrita)).agencia == "Publicis"
            assert (await s.get(CalendarioPlantilla, f"{plantilla}-m")).tareas[0]["agencia"] == "Publicis"
        await cada_una_en_su_tablero()
    correr(prueba)


def test_cambiar_de_agencia_a_la_unica_cuenta_no_se_lleva_nada_si_no_se_pide():
    """Revisión del 19/11/2026: Bruno es la única cuenta de «Estudio Sur» (una
    agencia que no es un tablero) y se lo pasa a Publicis porque se eligió mal
    en la lista. Eso se tomaba como «le corrigieron el nombre a la agencia»:
    se llevaba a Publicis las tarjetas y las plantillas de Estudio Sur sin
    preguntar, y el panel avisaba después. Desde el 21/11/2026 pasan solo si
    el pedido lo dice (`pasar_tarjetas`); el panel pregunta antes, con lo que
    contesta GET /admin/users/{id}/pase-de-agencia. Los tres tableros siguen
    sin pasar nada nunca."""
    async def prueba(d):
        lider, promo = Cliente(d.http, d.lider), Cliente(d.http, d.promo)
        sur = f"Estudio Sur {d.sufijo}"
        tarea_id, _ = await _pedir_banners(d, d.lider, agencia=sur)
        plantilla = f"pl-pase-{d.sufijo}"
        r = await lider.put(f"/calendario/plantillas/{plantilla}", json={
            "mundo": MUNDO, "nombre": "Mega", "tareas": [
                {"id": "t1", "titulo": "Push", "tipo": "push", "para": "agencia", "agencia": sur,
                 "ancla": "inicio", "dias": -3}]})
        assert r.status_code == 200, r.text

        async def de_estudio_sur():
            async with d.Sesion() as s:
                return ((await s.get(CalendarioTarea, tarea_id)).agencia,
                        (await s.get(CalendarioPlantilla, plantilla)).tareas[0]["agencia"])

        # Antes de guardar, el panel pregunta qué se llevaría: «Bruno es la
        # única cuenta de «Estudio Sur», que tiene 1 tarjeta y 1 plantilla».
        r = await promo.get(f"/admin/users/{d.b1.id}/pase-de-agencia", params={"empresa": "publicis"})
        assert r.status_code == 200, r.text
        assert r.json() == {"de": sur, "a": "Publicis", "tarjetas": 1, "plantillas": 1}

        # «No, dejarlas en Estudio Sur»: sin la marca no pasa nada.
        r = await promo.patch(f"/admin/users/{d.b1.id}/externo", json={"es_externo": True, "empresa": "Publicis"})
        assert r.status_code == 200, r.text
        assert r.json()["empresa"] == "Publicis"
        assert (r.json()["tarjetas_pasadas"], r.json()["plantillas_pasadas"]) == (0, 0)
        assert await de_estudio_sur() == (sur, sur)
        assert await _tarjeta(Cliente(d.http, d.b1), tarea_id) is None
        # Fue un error: vuelve a Estudio Sur y lo de ahí sigue siendo suyo. A
        # Publicis (un tablero) no se le lleva nada aunque se pida.
        r = await promo.get(f"/admin/users/{d.b1.id}/pase-de-agencia", params={"empresa": sur})
        assert (r.json()["tarjetas"], r.json()["plantillas"]) == (0, 0)
        r = await promo.patch(f"/admin/users/{d.b1.id}/externo", json={
            "es_externo": True, "empresa": sur, "pasar_tarjetas": True})
        assert r.status_code == 200, r.text
        assert (r.json()["empresa"], r.json()["tarjetas_pasadas"], r.json()["plantillas_pasadas"]) == (sur, 0, 0)
        assert await _tarjeta(Cliente(d.http, d.b1), tarea_id) is not None

        # Cómo se escribe (sin tildes ni mayúsculas) no es otra agencia: nada que preguntar.
        r = await promo.get(f"/admin/users/{d.b1.id}/pase-de-agencia", params={"empresa": f"estudio súr {d.sufijo}"})
        assert (r.json()["tarjetas"], r.json()["plantillas"]) == (0, 0)
        # Pampa tiene dos cuentas: lo suyo se queda con la otra, nada que preguntar.
        r = await promo.get(f"/admin/users/{d.a1.id}/pase-de-agencia", params={"empresa": "Publicis"})
        assert r.status_code == 200, r.text
        assert (r.json()["tarjetas"], r.json()["plantillas"]) == (0, 0)

        # «Sí, pasarlas»: con la marca, pasan, y la respuesta dice cuántas.
        nuevo = f"Estudio del Sur {d.sufijo}"
        r = await promo.get(f"/admin/users/{d.b1.id}/pase-de-agencia", params={"empresa": nuevo})
        assert r.json() == {"de": sur, "a": nuevo, "tarjetas": 1, "plantillas": 1}
        r = await promo.patch(f"/admin/users/{d.b1.id}/externo", json={
            "es_externo": True, "empresa": nuevo, "pasar_tarjetas": True})
        assert r.status_code == 200, r.text
        assert (r.json()["tarjetas_pasadas"], r.json()["plantillas_pasadas"]) == (1, 1)
        assert await de_estudio_sur() == (nuevo, nuevo)
        assert await _tarjeta(Cliente(d.http, d.b1), tarea_id) is not None

        # La única cuenta de un tablero (Diseñadores, una agencia externa):
        # nada que preguntar, y aunque se pida no se lleva nada.
        fer = await _persona(d, "Fer Disenia", externo=True, empresa="Diseñadores")
        de_dis, _ = await _pedir_banners(d, d.lider, agencia="Diseñadores")
        r = await promo.get(f"/admin/users/{fer.id}/pase-de-agencia", params={"empresa": "Another Monday"})
        assert (r.json()["tarjetas"], r.json()["plantillas"]) == (0, 0)
        r = await promo.patch(f"/admin/users/{fer.id}/externo", json={
            "es_externo": True, "empresa": "Another Monday", "pasar_tarjetas": True})
        assert r.status_code == 200, r.text
        assert (r.json()["tarjetas_pasadas"], r.json()["plantillas_pasadas"]) == (0, 0)
        async with d.Sesion() as s:
            assert (await s.get(CalendarioTarea, de_dis)).agencia == "Diseñadores"

        # Solo quien administra usuarios; y una cuenta que no existe, 404.
        r = await Cliente(d.http, d.lucia).get(f"/admin/users/{d.b1.id}/pase-de-agencia", params={"empresa": "Publicis"})
        assert r.status_code == 403
        assert (await promo.get("/admin/users/999999999/pase-de-agencia", params={"empresa": "Publicis"})).status_code == 404
    correr(prueba)


def test_un_gestor_con_el_calendario_limitado_crea_cuentas_y_no_da_mas_de_lo_que_ve():
    """Un Admin (no superadmin) con «1 mes» crea la cuenta de un diseñador
    nuevo desde el panel (que no manda el alcance): nace con «1 mes», no con
    un 403. Pedir más de lo que ve, a propósito, sí da 403, y nadie se sube ni
    le da a otro más de lo que ve."""
    async def prueba(d):
        gestor = await _persona(d, "Gestor Limitado", permisos=("platform.users.manage", "calendario.view"), alc="1m")
        g = Cliente(d.http, gestor)
        r = await g.post("/admin/users", json={
            "email": f"disenador.{d.sufijo}@ti.uy", "full_name": "Diseñador Nuevo", "password": "Clave-segura-123"})
        assert r.status_code == 201, r.text
        async with d.Sesion() as s:
            assert (await s.get(User, r.json()["id"])).calendario_alcance == "1m"
        r = await g.post("/admin/users", json={
            "email": f"otro.{d.sufijo}@ti.uy", "full_name": "Otro", "password": "Clave-segura-123",
            "calendario_alcance": "todo"})
        assert r.status_code == 403
        assert (await g.patch(f"/admin/users/{gestor.id}/alcance", json={"calendario_alcance": "todo"})).status_code == 403
        assert (await g.patch(f"/admin/users/{d.lucia.id}/alcance", json={"calendario_alcance": "todo"})).status_code == 403
        assert (await g.patch(f"/admin/users/{d.lucia.id}/alcance", json={"calendario_alcance": "1m"})).status_code == 200
        # Sin gestión de usuarios, nada.
        r = await Cliente(d.http, d.lucia).patch(f"/admin/users/{d.aprob2.id}/alcance", json={"calendario_alcance": "1m"})
        assert r.status_code == 403
    correr(prueba)


@pytest.mark.parametrize("caso", ["cambiar-pieza", "quitar-pieza", "quitar-aviso", "borrar-tarea", "copiar"])
def test_lo_que_no_se_ve_tampoco_se_toca_por_su_id(caso):
    """Alguien con «1 mes» no cambia ni borra piezas, avisos o tareas de una
    acción de dentro de dos meses usando sus ids (de Outlook o de Don Tino),
    ni copia esa acción a su mes para verla entera."""
    async def prueba(d):
        limitado = Cliente(d.http, d.limitado)
        lider_limitado = await _persona(
            d, "Lider Limitado", permisos=("calendario.view", "calendario.edit", "calendario.tareas"), alc="1m")
        async with d.Sesion() as s:
            s.add(CalendarioPieza(id=f"pz-{d.sufijo}", barra_id=d.ciber.id, area="fisico", formato="Cenefas"))
            s.add(CalendarioAviso(id=f"av-{d.sufijo}", barra_id=d.ciber.id, dias_antes=3, destinatarios=[d.lucia.id]))
            s.add(CalendarioTarea(id=f"ta-{d.sufijo}", barra_id=d.ciber.id, titulo="Brief", creado_por_id=d.promo.id))
            await s.commit()
        modelo, fila_id = {
            "cambiar-pieza": (CalendarioPieza, f"pz-{d.sufijo}"),
            "quitar-pieza": (CalendarioPieza, f"pz-{d.sufijo}"),
            "quitar-aviso": (CalendarioAviso, f"av-{d.sufijo}"),
            "borrar-tarea": (CalendarioTarea, f"ta-{d.sufijo}"),
            "copiar": (CalendarioBarra, f"br-copia-{d.sufijo}"),
        }[caso]
        if caso == "cambiar-pieza":
            r = await limitado.patch(f"/calendario/piezas/{fila_id}", json={"estado": "publicado"})
        elif caso == "quitar-pieza":
            r = await d.http.delete(f"{API}/calendario/piezas/{fila_id}", headers=limitado.headers)
        elif caso == "quitar-aviso":
            r = await d.http.delete(f"{API}/calendario/avisos/{fila_id}", headers=limitado.headers)
        elif caso == "borrar-tarea":
            r = await d.http.delete(f"{API}/calendario/tareas/{fila_id}", headers=Cliente(d.http, lider_limitado).headers)
        else:
            r = await limitado.post(f"/calendario/barras/{d.ciber.id}/copiar", json={
                "id": fila_id, "desde": d.hoy.isoformat(), "nombre": f"Copia {d.sufijo}"})
        assert r.status_code == 404, (caso, r.status_code, r.text)
        async with d.Sesion() as s:
            fila = await s.get(modelo, fila_id)
            if caso == "copiar":
                assert fila is None
            else:
                assert fila is not None
                if caso == "cambiar-pieza":
                    assert fila.estado == "pendiente"
    correr(prueba)


def test_una_entrega_con_un_link_solo_no_pide_lugar_en_la_base(monkeypatch):
    """Con la base llena, una entrega con imágenes se frena (507); una con un
    link solo no ocupa lugar y pasa. Antes las dos recibían «La imagen no se
    guardó»."""
    from fastapi import HTTPException

    from app.api.routes import entregas as rutas_entregas

    async def sin_lugar(db, bytes_nuevos):
        raise HTTPException(status_code=507, detail="La imagen no se guardó: no hay lugar")

    monkeypatch.setattr(rutas_entregas, "exigir_lugar", sin_lugar)

    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        a1 = Cliente(d.http, d.a1)
        archivos = [("imagenes", ("a.jpg", JPEG, "image/jpeg")), ("miniaturas", ("m.jpg", JPEG, "image/jpeg"))]
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": f"ve-i-{d.sufijo}"}, files=archivos)
        assert r.status_code == 507
        assert (await _entregar_link(a1, tarea_id, f"ve-l-{d.sufijo}")).status_code == 201
    correr(prueba)


def test_el_buscador_encuentra_nombres_con_tildes_y_mayusculas():
    async def prueba(d):
        async with d.Sesion() as s:
            s.add(CalendarioBarra(
                id=f"br-nino-{d.sufijo}", mundo=MUNDO, seccion="comercial", banda="MEGA EVENTO", carril=0,
                nombre=f"DÍA DEL NIÑO {d.sufijo}", desde=d.hoy, hasta=d.hoy + timedelta(days=3),
                creado_por_id=d.promo.id,
            ))
            await s.commit()
        barra = await _barra(d, f"br-nino-{d.sufijo}")
        tarea_id, _ = await _pedir_banners(d, d.lucia, barra=barra)
        r = await Cliente(d.http, d.lucia).get("/calendario/entregas/buscar", params={
            "mundo": MUNDO, "q": f"dia del nino {d.sufijo}"})
        assert [t["tareaId"] for t in r.json()["enTablero"]] == [tarea_id], r.text
    correr(prueba)


async def _barra(d, barra_id):
    async with d.Sesion() as s:
        return await s.get(CalendarioBarra, barra_id)


def test_una_pieza_avisa_como_tarjeta_al_copiarla_y_al_reasignarla():
    """A quien hace una pieza de Tienda le llegaba, al copiar la acción, el
    aviso de la tarjeta y además el de «te asignó N tareas»: ahora uno solo.
    Y reasignarle una pieza le avisa como tarjeta (lleva al tablero)."""
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        pieza = f"ta-pz-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": pieza, "tipo": "banners", "opciones": ["Header"], "para": "tienda", "asignadoA": d.aprob2.id})
        assert r.status_code == 201, r.text
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/copiar", json={
            "id": f"br-cp-{d.sufijo}", "desde": (d.hoy + timedelta(days=20)).isoformat(), "nombre": f"Hot Sale {d.sufijo}"})
        assert r.status_code == 201, r.text
        copia = next(x for x in r.json()["barra"]["tareas"] if x.get("tipo") == "banners")
        avisos = await _avisos(d, d.aprob2, copia["id"])
        assert len(avisos) == 1 and avisos[0].origen_tipo == "calendario_entrega", [a.mensaje for a in avisos]

        r = await lider.patch(f"/calendario/tareas/{pieza}", json={"asignadoA": d.lucia.id})
        assert r.status_code == 200, r.text
        avisos = await _avisos(d, d.lucia, pieza)
        assert len(avisos) == 1 and avisos[0].origen_tipo == "calendario_entrega"
        assert "te pidió" in avisos[0].mensaje
    correr(prueba)


def test_quien_gestiona_las_tareas_sin_ver_el_calendario_elige_aprobadores():
    """«Configurar» del tablero pide la lista de personas: quien gestiona las
    tareas la recibe aunque su calendario sea «No lo ve». Quien no gestiona y
    no ve el calendario, no (se prueba arriba)."""
    async def prueba(d):
        gestor = await _persona(d, "Lider Sin Calendario", permisos=("calendario.view", "calendario.tareas"), alc="nada")
        r = await Cliente(d.http, gestor).get("/calendario/personas", params={"mundo": MUNDO})
        assert r.status_code == 200, r.text
        assert d.lucia.id in {p["id"] for p in r.json()}
        assert (await Cliente(d.http, d.sin_cal).get("/calendario/personas", params={"mundo": MUNDO})).status_code == 403
    correr(prueba)


# ---------------------------------------------------------------------------
# El flujo de las tareas de punta a punta (17/11/2026)
# ---------------------------------------------------------------------------
# Pedido de Ivan: la acción la arma quien lidera; el equipo de analistas crea
# las tareas y, debajo de cada una, pide sus materiales. Una pieza se revisa,
# se devuelve con un texto las veces que haga falta y, aunque ya esté
# aprobada, se puede volver para atrás: cada vuelta abre otra fase, sin tope.
# Desde el 26/11/2026, sin números: «Reabierta el 26/11», con el motivo.

async def _detalle(cliente, tarea_id) -> dict:
    r = await cliente.get(f"/calendario/tareas/{tarea_id}/entregas")
    assert r.status_code == 200, r.text
    return r.json()


async def _decidir(cliente, version_id, decision, comentario=None):
    cuerpo = {"decision": decision}
    if comentario:
        cuerpo["comentario"] = comentario
    return await cliente.post(f"/calendario/versiones/{version_id}/decision", json=cuerpo)


def test_la_analista_crea_la_tarea_pide_su_material_y_lo_devuelve_hasta_aprobarlo():
    async def prueba(d):
        nath = await _persona(d, "Nath Analista", permisos=("calendario.view", "calendario.edit", "calendario.pedidos"))
        lucia, nathc = Cliente(d.http, d.lucia), Cliente(d.http, nath)

        # 1 y 2. Una tarea = un pedido (0090): "Nueva tarea", Banners, y la
        # hace Nath. Ya no hay una tarea de afuera con su material adentro.
        pieza = f"ta-ban-{d.sufijo}"
        r = await lucia.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": pieza, "tipo": "banners", "opciones": ["Header"],
            "para": "tienda", "asignadoA": nath.id})
        assert r.status_code == 201, r.text
        async with d.Sesion() as s:
            assert (await s.get(CalendarioTarea, pieza)).parent_id is None
            assert (await s.get(CalendarioEntrega, pieza)).aprobadores == [d.lucia.id]
        assert len(await _avisos(d, nath, pieza)) == 1
        datos = (await lucia.get("/calendario/datos", params={"mundo": MUNDO})).json()
        tareas = next(b for b in datos["barras"] if b["id"] == d.ciber.id)["tareas"]
        assert next(t for t in tareas if t["id"] == pieza)["parentId"] is None

        # 3. Ronda 1: Nath entrega, Lucía la devuelve con un texto.
        assert (await _entregar_link(nathc, pieza, f"ve-1-{d.sufijo}")).status_code == 201
        det = await _detalle(lucia, pieza)
        assert det["puedo"]["decidir"] and not det["puedo"]["devolver"]
        assert not (await _detalle(nathc, pieza))["puedo"]["decidir"]
        r = await _decidir(lucia, f"ve-1-{d.sufijo}", "cambios")
        assert r.status_code == 422  # devolver pide decir qué cambiar
        r = await _decidir(lucia, f"ve-1-{d.sufijo}", "cambios", "El logo más grande")
        assert r.status_code == 200, r.text
        det = await _detalle(nathc, pieza)
        assert det["resumen"]["momento"] == "cambios" and det["puedo"]["entregar"]

        # 4. Ronda 2: la aprueba. Queda hecha, con una sola fase.
        assert (await _entregar_link(nathc, pieza, f"ve-2-{d.sufijo}")).status_code == 201
        assert (await _decidir(lucia, f"ve-2-{d.sufijo}", "aprobada")).status_code == 200
        assert await _estado(d, pieza) == "hecha"
        det = await _detalle(lucia, pieza)
        assert det["resumen"]["momento"] == "aprobada" and len(det["fases"]) == 1
        assert det["fases"][0]["versiones"][0]["decisiones"][0]["comentario"] == "El logo más grande"

        # 5. Ya aprobada, la puede volver para atrás quien la aprueba, con un texto.
        assert det["puedo"]["devolver"]
        assert not (await _detalle(nathc, pieza))["puedo"]["devolver"]
        assert not (await _detalle(Cliente(d.http, d.aprob2), pieza))["puedo"]["devolver"]
        r = await nathc.post(f"/calendario/tareas/{pieza}/devolver", json={"comentario": "Me olvidé algo"})
        assert r.status_code == 403
        r = await lucia.post(f"/calendario/tareas/{pieza}/devolver", json={"comentario": "   "})
        assert r.status_code == 422
        r = await lucia.post(f"/calendario/tareas/{pieza}/devolver", json={"comentario": "Cambió el precio: ahora es 2x1"})
        assert r.status_code == 200, r.text
        reabierta = reglas.nombre_de_reapertura(alcance.hoy_en_uruguay())
        assert r.json()["fase"]["nombre"] == reabierta and r.json()["avisados"] == 1
        assert await _estado(d, pieza) == "en-proceso"
        det = await _detalle(nathc, pieza)
        assert det["resumen"]["momento"] == "produccion" and det["puedo"]["entregar"]
        assert det["fases"][1]["motivo"] == "Cambió el precio: ahora es 2x1"
        # Por dentro: la pantalla no la nombra y muestra el motivo con su fecha.
        assert [f["automatica"] for f in det["fases"]] == [True, True] and det["fases"][1]["abiertaEl"]
        assert [f["automatica"] for f in det["resumen"]["fases"]] == [True, True]
        assert det["fases"][1]["abiertaPor"] == d.lucia.id
        assert det["personas"][str(d.lucia.id)]
        avisos = await _avisos(d, nath, pieza)
        assert avisos[-1].mensaje.startswith("Lucia Equipo reabrió")
        assert "Cambió el precio: ahora es 2x1." in avisos[-1].mensaje and "Entrega" not in avisos[-1].mensaje
        assert avisos[-1].mensaje.endswith("Te toca hacerlo y mandarlo a aprobar.")
        assert (await _tarjeta(lucia, pieza))["columna"] == "en-proceso"

        # 6. Lo reabierto: Nath entrega y Lucía la aprueba. Vuelve a quedar hecha.
        assert (await _entregar_link(nathc, pieza, f"ve-3-{d.sufijo}")).status_code == 201
        assert (await _decidir(lucia, f"ve-3-{d.sufijo}", "aprobada")).status_code == 200
        assert await _estado(d, pieza) == "hecha"
    correr(prueba)


def test_devolver_una_aprobada_no_tiene_tope_de_fases():
    """"No podés tener un límite en las fases de entrega... fase 1, fase 2,
    fase 3": cada devolución suma una fase, más allá de las 8 de antes, y la
    configuración se sigue pudiendo guardar con todas."""
    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        for n in range(1, 11):
            assert (await _entregar_link(a1, tarea_id, f"ve-n{n}-{d.sufijo}")).status_code == 201
            assert (await _decidir(lider, f"ve-n{n}-{d.sufijo}", "aprobada")).status_code == 200
            if n < 10:
                r = await lider.post(f"/calendario/tareas/{tarea_id}/devolver", json={"comentario": f"Vuelta {n}"})
                assert r.status_code == 200, r.text
                assert r.json()["fase"]["nombre"] == reglas.nombre_de_reapertura(alcance.hoy_en_uruguay())
        det = await _detalle(lider, tarea_id)
        # Sin «Entrega 2»...«Entrega 10» (26/11/2026): la de nacer y cada
        # reapertura con su fecha, todas por dentro.
        reabierta = reglas.nombre_de_reapertura(alcance.hoy_en_uruguay())
        assert [f["nombre"] for f in det["fases"]] == ["Pedido"] + [reabierta] * 9
        assert all(f["automatica"] for f in det["fases"])
        assert all(f["estado"] == "aprobada" for f in det["fases"])
        assert det["resumen"]["momento"] == "aprobada"
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "aprobadores": det["aprobadores"],
            "fases": [{"id": f["id"], "nombre": f["nombre"]} for f in det["fases"]]})
        assert r.status_code == 200, r.text
    correr(prueba)


def test_devolver_solo_cuando_esta_aprobada_y_nunca_una_agencia():
    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        r = await lider.post(f"/calendario/tareas/{tarea_id}/devolver", json={"comentario": "x"})
        assert r.status_code == 409  # todavía no entregó nada
        assert (await _entregar_link(a1, tarea_id, f"ve-d1-{d.sufijo}")).status_code == 201
        r = await lider.post(f"/calendario/tareas/{tarea_id}/devolver", json={"comentario": "x"})
        assert r.status_code == 409  # en revisión: los cambios se piden al revisar
        assert (await _decidir(lider, f"ve-d1-{d.sufijo}", "aprobada")).status_code == 200
        r = await a1.post(f"/calendario/tareas/{tarea_id}/devolver", json={"comentario": "x"})
        assert r.status_code == 403
        assert not (await _detalle(a1, tarea_id))["puedo"]["devolver"]
        # Archivada después de terminar, se devuelve igual y sale del archivo.
        r = await lider.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": "finalizado", "a": "archivado"})
        assert r.status_code == 200, r.text
        r = await lider.post(f"/calendario/tareas/{tarea_id}/devolver", json={"comentario": "Faltó el legal"})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            e = await s.get(CalendarioEntrega, tarea_id)
            assert e.archivada_at is None and e.finalizada_at is None and e.momento == "produccion"
        # A toda la agencia le llega el aviso con el texto.
        assert "Faltó el legal" in (await _avisos(d, d.a2, tarea_id))[-1].mensaje
    correr(prueba)


def test_aprobado_con_cambios_ya_no_existe_y_las_decisiones_viejas_siguen_valiendo():
    """Ivan (19/11/2026) sacó «Aprobado con cambios» ("me resulta raro ese
    botón. No creo que sume nada"). Una pantalla vieja que lo mande recibe un
    422 con el porqué; y una decisión de esta semana guardada así se sigue
    leyendo como aprobada: la cadena sigue con el siguiente, la versión se
    aprueba cuando aprueba el último y el retrabajo la cuenta."""
    async def prueba(d):
        lider, lucia, aprob2 = Cliente(d.http, d.lider), Cliente(d.http, d.lucia), Cliente(d.http, d.aprob2)
        a1 = Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.lucia.id, d.aprob2.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text
        version = f"ve-v-{d.sufijo}"
        assert (await _entregar_link(a1, tarea_id, version)).status_code == 201

        # La decisión vieja ya no se acepta, y el mensaje dice qué elegir.
        r = await _decidir(lucia, version, "aprobada-con-cambios", "Una tilde")
        assert r.status_code == 422, r.text
        assert "ya no existe" in r.json()["detail"] and "Pedir cambios" in r.json()["detail"]
        assert (await _decidir(lucia, version, "rechazada")).status_code == 422
        det = await _detalle(lucia, tarea_id)
        assert det["puedo"]["decidir"] and "tildarMarcas" not in det["puedo"]
        # La ruta para tildar ajustes sueltos se fue con la decisión.
        assert (await lider.patch("/calendario/marcas/mk-inventada", json={"corregida": True})).status_code == 404

        # Una decisión de Lucía guardada por el código de antes del 19/11,
        # tal como la dejaba: con el turno ya pasado al segundo de la cadena.
        async with d.Sesion() as s:
            s.add(CalendarioDecision(version_id=version, aprobador_id=d.lucia.id, decidido_por_id=d.lucia.id,
                                     orden=0, decision="aprobada-con-cambios", comentario="Una tilde"))
            (await s.get(CalendarioEntrega, tarea_id)).aprobador_de_turno_id = d.aprob2.id
            await s.commit()
        det = await _detalle(aprob2, tarea_id)
        assert det["puedo"]["decidir"] and det["resumen"]["aprobadorDeTurno"] == d.aprob2.id
        assert det["resumen"]["momento"] == "revision"
        # Se sigue mostrando tal cual se guardó.
        assert det["fases"][0]["versiones"][0]["decisiones"][0]["decision"] == "aprobada-con-cambios"
        # Lucía ya decidió: no le toca otra vez.
        assert (await _decidir(lucia, version, "aprobada")).status_code == 403
        # Aprueba el último: la versión y la fase quedan aprobadas, la tarea hecha.
        assert (await _decidir(aprob2, version, "aprobada")).status_code == 200
        assert await _estado(d, tarea_id) == "hecha"
        det = await _detalle(lider, tarea_id)
        assert det["resumen"]["momento"] == "aprobada"
        assert det["fases"][0]["versiones"][0]["estado"] == "aprobada"
        assert (await _tarjeta(lider, tarea_id))["columna"] == "finalizado"
        aviso = (await _avisos(d, d.a1, tarea_id))[-1].mensaje
        assert "aprobó «" in aviso and "versión" not in aviso and "con cambios" not in aviso and "justes" not in aviso
        # El retrabajo la cuenta: una fase aprobada en la ronda 1.
        r = await lider.get("/calendario/entregas/metricas", params={"mundo": MUNDO})
        assert r.status_code == 200, r.text
        assert r.json()["fases"] >= 1 and r.json()["rondasPromedio"] >= 1
    correr(prueba)


def test_el_analisis_de_entregas_dice_cuanto_tarda_cada_agencia_y_cuantas_se_pasan_de_fecha():
    """Ivan (20/11/2026): «Retrabajo» pasa a ser «Análisis de entregas» ("el
    retrabajo sí sirve, pero sería más un análisis") y suma "cuánto tarda cada
    agencia y cuántas piezas se pasan de fecha". El equipo ve todas las
    agencias; una agencia, solo lo suyo. Las rondas siguen viajando igual."""
    async def prueba(d):
        lider, lucia, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.lucia), Cliente(d.http, d.a1)
        pampa, sur = f"agencia:agencia pampa {d.sufijo}", f"agencia:estudio sur {d.sufijo}"
        # 1. Pampa la entrega a los 3 días de pedida, a tiempo, y se aprueba.
        a_tiempo, _ = await _pedir_banners(d, d.lider)
        r = await lider.put(f"/calendario/tareas/{a_tiempo}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.lucia.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text
        # 2. A Pampa se le pasó otra: vencía ayer y todavía no entregó nada.
        vencida, _ = await _pedir_banners(d, d.lider)
        # 3. Estudio Sur entrega hoy una que vencía hace 3 días (pedida hace 5).
        tarde, _ = await _pedir_banners(d, d.lider, agencia=f"Estudio Sur {d.sufijo}")
        async with d.Sesion() as s:
            for tarea_id, dias in ((a_tiempo, 3), (tarde, 5)):
                await s.execute(update(CalendarioEntrega).where(CalendarioEntrega.tarea_id == tarea_id)
                                .values(created_at=CalendarioEntrega.created_at - timedelta(days=dias)))
            for tarea_id, dias in ((vencida, 1), (tarde, 3)):
                await s.execute(update(CalendarioTarea).where(CalendarioTarea.id == tarea_id)
                                .values(vence=d.hoy - timedelta(days=dias), ancla=None, ancla_dias=None))
            await s.commit()
        version = f"ve-at-{d.sufijo}"
        assert (await _entregar_link(a1, a_tiempo, version)).status_code == 201
        assert (await _decidir(lucia, version, "aprobada")).status_code == 200
        assert (await _entregar_link(Cliente(d.http, d.b1), tarde, f"ve-ta-{d.sufijo}")).status_code == 201

        # El equipo: cada agencia con lo suyo.
        r = await lider.get("/calendario/entregas/metricas", params={"mundo": MUNDO})
        assert r.status_code == 200, r.text
        m = r.json()
        grupos = {g["clave"]: g for g in m["porAgencia"]}
        assert grupos[pampa]["nombre"] == f"Agencia Pampa {d.sufijo}"
        assert grupos[pampa]["entregadas"] == 1 and grupos[pampa]["diasHastaEntregar"] == 3.0
        assert grupos[pampa]["aprobadas"] == 1 and grupos[pampa]["diasHastaAprobar"] == 3.0
        assert grupos[pampa]["aTiempo"] == 100 and grupos[pampa]["entregaronTarde"] == 0
        assert grupos[pampa]["vencidas"] == 1 and grupos[pampa]["sePasaron"] == 1
        assert grupos[sur]["diasHastaEntregar"] == 5.0 and grupos[sur]["aTiempo"] == 0
        assert grupos[sur]["entregaronTarde"] == 1 and grupos[sur]["sePasaron"] == 1
        assert m["tiempos"]["entregadas"] >= 2 and m["tiempos"]["sePasaron"] >= 2
        # Las rondas siguen viajando como antes.
        assert m["fases"] >= 1 and "porResponsable" in m and "porTipo" in m

        # La agencia no lo ve: es solo de Tienda Inglesa (Ivan, 24/11/2026).
        r = await a1.get("/calendario/entregas/metricas", params={"mundo": MUNDO})
        assert r.status_code == 403, r.text
        assert "Estudio Sur" not in r.text

        # Una persona interna con ambos mundos tampoco debe consultar las
        # métricas desde Redexpres: el análisis pertenece solo a Tienda Inglesa.
        multi = await _persona(d, "Interna de ambos mundos", permisos=("calendario.view", "redexpres.view", "tablero.view"))
        async with d.Sesion() as s:
            guardada = await s.get(User, multi.id)
            guardada.mundos = ["tienda_inglesa", "redexpres"]
            await s.commit()
        cliente_multi = Cliente(d.http, multi)
        r = await cliente_multi.get("/calendario/entregas/metricas", params={"mundo": "redexpres"})
        assert r.status_code == 403, r.text
        r = await cliente_multi.get("/calendario/entregas/metricas", params={"mundo": MUNDO})
        assert r.status_code == 200, r.text
    correr(prueba)


def _zip_de_prueba(archivos: dict) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for nombre, datos in archivos.items():
            zf.writestr(nombre, datos)
    return buf.getvalue()


def test_la_entrega_acepta_un_zip_que_la_ia_revisa_en_segundo_plano(monkeypatch):
    """Ivan (19/11/2026): "¿Qué pasaría si en vez de una imagen me hubieran
    pasado una carpeta o un link? (…) vos directamente como plataforma ya
    descargués todas las cosas". El ZIP viaja en el campo `zip` del
    multipart y se le pasa en memoria a la revisión de la IA, que corre
    después de contestar (además se guarda tal cual: ver las pruebas de abajo).
    Acá la revisión es un espía: lo de abrir el ZIP está en test_materiales.py."""
    from app.services import revision_ia

    llamadas = []

    async def espia(version_id, **kw):
        llamadas.append((version_id, kw))

    monkeypatch.setattr(revision_ia, "activa", lambda: True)
    monkeypatch.setattr(revision_ia, "revisar_version", espia)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        det = await _detalle(lider, tarea_id)
        assert det["limites"]["bytesZip"] == 40 * 1024 * 1024
        zip_bueno = _zip_de_prueba({"Cenefas/cenefa 1.jpg": JPEG, "folleto.pdf": b"%PDF-1.4 x", "notas.txt": b"hola"})
        imagen = [("imagenes", ("a.jpg", JPEG, "image/jpeg")), ("miniaturas", ("m.jpg", JPEG, "image/jpeg"))]

        # Un ZIP solo alcanza si de adentro sale al menos una imagen para que
        # quien aprueba vea la pieza. Acá nada se puede abrir (la «cenefa» y el
        # «folleto» son de mentira): se rechaza, diciendo por qué.
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": f"ve-z0-{d.sufijo}"},
                          files=[("zip", ("piezas.zip", zip_bueno, "application/zip"))])
        assert r.status_code == 422, r.text
        assert r.json()["detail"] == (
            "Del ZIP no salió ninguna imagen para mostrar («Cenefas/cenefa 1.jpg»: no se pudo leer la imagen; "
            "«folleto.pdf»: no se pudo leer el PDF (¿está dañado?)): subí una imagen o pegá el link al original, "
            "así quien aprueba ve la pieza"
        )
        # Un ZIP que no es un ZIP, o sin nada para revisar adentro.
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": f"ve-z0-{d.sufijo}"},
                          files=imagen + [("zip", ("piezas.zip", b"esto no es un zip", "application/zip"))])
        assert r.status_code == 422 and "no es un ZIP" in r.json()["detail"], r.text
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": f"ve-z0-{d.sufijo}"},
                          files=imagen + [("zip", ("fuentes.zip", _zip_de_prueba({"a.ttf": b"x"}), "application/zip"))])
        assert r.status_code == 422 and "no trae nada para revisar" in r.json()["detail"], r.text
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": f"ve-z0-{d.sufijo}"},
                          files=imagen + [("zip", ("malo.zip", _zip_de_prueba({"../x.jpg": JPEG}), "application/zip"))])
        assert r.status_code == 422 and "rutas que no van" in r.json()["detail"], r.text
        assert llamadas == []  # nada de eso se entregó

        # Con una imagen y el ZIP: queda la versión, y la IA recibe el ZIP.
        # Desde el 02/12/2026 el ZIP se llama como la tarjeta y el día; de
        # adentro no cambia nada (la «cenefa» no se puede medir y el PDF no
        # lleva SKU en esta tarjeta), así que va tal cual (y `renombrado` en null:
        # no había nada que cambiar).
        del_zip = f"{d.ciber.nombre} - Banners - {d.hoy:%d-%m-%Y}.zip"
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": f"ve-z1-{d.sufijo}"},
                          files=imagen + [("zip", ("piezas.zip", zip_bueno, "application/zip"))])
        assert r.status_code == 201, r.text
        assert r.json()["zip"] == {"nombre": del_zip, "nombreOriginal": "piezas.zip", "renombrado": None,
                                   "tamano": len(zip_bueno), "guardado": True, "sumadas": 0,
                                   "archivos": ["Cenefas/cenefa 1.jpg", "folleto.pdf"], "ignorados": ["notas.txt"]}
        assert llamadas == [(f"ve-z1-{d.sufijo}", {"zip_datos": zip_bueno, "zip_nombre": del_zip,
                                                    "zip_saltar": frozenset(), "zip_paginas": {}})]
        det = await _detalle(lider, tarea_id)
        assert det["resumen"]["momento"] == "revision" and len(det["fases"][0]["versiones"][0]["imagenes"]) == 1
        assert (await _decidir(lider, f"ve-z1-{d.sufijo}", "cambios", "Volvé a mandarla")).status_code == 200

        # Un link solo también se manda a revisar (antes no: la IA lo baja ella).
        assert (await _entregar_link(a1, tarea_id, f"ve-z2-{d.sufijo}")).status_code == 201
        assert llamadas[-1] == (f"ve-z2-{d.sufijo}", {"zip_datos": None, "zip_nombre": None, "zip_saltar": frozenset(),
                                                      "zip_paginas": {}})
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": f"ve-z2-{d.sufijo}"},
                          files=imagen)
        assert r.status_code == 201 and r.json()["yaExistia"] and r.json().get("zip") is None

        # Lo que encontró la IA, con el archivo de cada observación y lo que
        # no se pudo abrir, lo ve quien aprueba (una revisión guardada).
        async with d.Sesion() as s:
            s.add(CalendarioRevisionIA(
                version_id=f"ve-z2-{d.sufijo}", estado="lista", modelo="simulado",
                observaciones=[{"id": "ob-1", "tipo": "legal", "texto": "Faltan los legales", "gravedad": "importante",
                                "imagenId": None, "x": 0.5, "y": 0.9, "archivo": "Cenefas/cenefa 1.jpg", "pagina": None,
                                "origen": "zip", "estado": "nueva", "marcaId": None, "numero": None, "por": None, "fecha": None}],
                materiales={"revisados": [{"nombre": "Cenefas/cenefa 1.jpg", "origen": "zip", "paginas": None}],
                            "noSePudoAbrir": ["No se pudo abrir el link (drive.example.com/ronda): el link devolvió una página web"],
                            "ignorados": ["notas.txt"]},
            ))
            await s.commit()
        r = await lider.get(f"/calendario/versiones/ve-z2-{d.sufijo}/revision-ia")
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["estado"] == "lista" and out["observaciones"][0]["archivo"] == "Cenefas/cenefa 1.jpg"
        assert out["observaciones"][0]["origen"] == "zip" and out["observaciones"][0]["imagenId"] is None
        assert out["revisados"] == [{"nombre": "Cenefas/cenefa 1.jpg", "origen": "zip", "paginas": None}]
        assert out["noSePudoAbrir"][0].startswith("No se pudo abrir el link") and out["ignorados"] == ["notas.txt"]
        # Una revisión sin lo de la ronda anterior (la de antes volvió sin
        # marcas, o es de antes del 19/11/2026): la lista va vacía.
        assert out["cambiosPedidos"] == []
        # La agencia (quien entrega) sigue sin ver nada de esto.
        assert (await a1.get(f"/calendario/versiones/ve-z2-{d.sufijo}/revision-ia")).status_code == 403

        # Las imágenes que el navegador ya sacó del ZIP y subió como imágenes
        # de la ronda (`zipYaSubidas`: su lugar en el índice) la IA no las
        # mira dos veces.
        assert (await _decidir(lider, f"ve-z2-{d.sufijo}", "cambios", "Otra vuelta")).status_code == 200
        for malo in ("no es una lista", '["0"]', "[-1]", "{}"):
            r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones",
                              data={"versionId": f"ve-z3-{d.sufijo}", "zipYaSubidas": malo},
                              files=imagen + [("zip", ("piezas.zip", zip_bueno, "application/zip"))])
            assert r.status_code == 422 and "sacadas del ZIP" in r.json()["detail"], (malo, r.text)
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones",
                          data={"versionId": f"ve-z3-{d.sufijo}", "zipYaSubidas": "[0]"},
                          files=imagen + [("zip", ("piezas.zip", zip_bueno, "application/zip"))])
        assert r.status_code == 201, r.text
        assert r.json()["zip"]["archivos"] == ["folleto.pdf"]
        assert llamadas[-1] == (f"ve-z3-{d.sufijo}", {"zip_datos": zip_bueno, "zip_nombre": del_zip,
                                                    "zip_saltar": frozenset({0}), "zip_paginas": {}})
    correr(prueba)


# ---------------------------------------------------------------------------
# El ZIP original de la ronda y las páginas de los PDF (19/11/2026)
# ---------------------------------------------------------------------------

def _jpeg_de_verdad(ancho=400, alto=300, color="white") -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (ancho, alto), color).save(buf, "JPEG", quality=75)
    return buf.getvalue()


# Desde el 02/12/2026 el ZIP se guarda con los archivos renombrados («Banners
# 400x300.jpg»: la medida y la base de la tarjeta, ver
# test_la_entrega_les_pone_nombre_a_los_archivos). Las pruebas que miden lo que
# pesa lo guardado le ponen a la imagen ese mismo nombre: así no hay nada que
# renombrar y el ZIP guardado es, byte por byte, el que se subió.
_YA_NOMBRADA = "Banners 400x300.jpg"


def _pdf_de_prueba(paginas: int) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    for i in range(paginas):
        doc.new_page().insert_text((72, 72), f"Folleto, página {i + 1}")
    datos = doc.tobytes()
    doc.close()
    return datos


def _espiar_la_ia(monkeypatch) -> list:
    from app.services import revision_ia

    llamadas = []

    async def espia(version_id, **kw):
        llamadas.append((version_id, kw))

    monkeypatch.setattr(revision_ia, "activa", lambda: True)
    monkeypatch.setattr(revision_ia, "revisar_version", espia)
    return llamadas


async def _entregar(cliente, tarea_id, version_id, *, imagenes=0, zip_=None, ya_subidas=None, link=None,
                    color="white"):
    data = {"versionId": version_id}
    if ya_subidas is not None:
        data["zipYaSubidas"] = ya_subidas
    if link:
        data["link"] = link
    files = []
    for i in range(imagenes):
        files += [("imagenes", (f"i{i}.jpg", _jpeg_de_verdad(color=color), "image/jpeg")),
                  ("miniaturas", (f"m{i}.jpg", _jpeg_de_verdad(64, 48, color), "image/jpeg"))]
    if zip_ is not None:
        files.append(("zip", (zip_[0], zip_[1], "application/zip")))
    return await cliente.post(f"/calendario/tareas/{tarea_id}/versiones", data=data, files=files or None)


def test_el_zip_se_guarda_tal_cual_y_lo_bajan_el_equipo_y_su_agencia(monkeypatch, caplog):
    """Ivan (19/11/2026): "no es más fácil guardar el zip en vez de guardar las
    imágenes? (…) cuando lo subís deberías de subir la carpeta comprimida, no
    los archivos sueltos". El ZIP queda guardado como el original de la ronda
    y se baja con las mismas reglas que las imágenes de esa versión: el
    equipo y la agencia de la tarjeta sí; otra agencia, o alguien a quien la
    acción le queda fuera de su alcance, no (el mismo 404 que lo que no existe).

    Se baja de a partes de 1 MB (revisión del 19/11/2026: entero eran unos 80
    MB de memoria por un ZIP de 40): este mide justo 3 partes, y llega igual."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        lider, a1, a2, b1 = (Cliente(d.http, u) for u in (d.lider, d.a1, d.a2, d.b1))
        tarea_id, _ = await _pedir_banners(d, d.lider)
        # Sin comprimir, lo que el ZIP suma alrededor de los archivos no
        # cambia con lo que pesan: se ajusta la fuente para que mida 3 MB justos.
        # La imagen ya trae el nombre que le pone la plataforma (02/12/2026):
        # no hay nada que renombrar y se guarda byte por byte como vino
        # (`renombrado` en null).
        header = _jpeg_de_verdad()
        alrededor = len(_zip_de_prueba({f"Banners/{_YA_NOMBRADA}": header, "fuentes/Gotham.otf": b""}))
        zip_ = _zip_de_prueba({f"Banners/{_YA_NOMBRADA}": header,
                               "fuentes/Gotham.otf": os.urandom(3 * 1024 * 1024 - alrededor)})
        assert len(zip_) == 3 * rutas_de_entregas._PARTE_DEL_ZIP
        version = f"ve-zo-{d.sufijo}"
        r = await _entregar(a1, tarea_id, version, imagenes=1, zip_=("piezas niño.zip", zip_), ya_subidas="[0]")
        assert r.status_code == 201, r.text
        assert r.json()["zip"]["guardado"] is True and r.json()["zip"]["sumadas"] == 0
        # Desde el 02/12/2026 se llama como la tarjeta y el día; el que traía queda anotado.
        del_zip = f"{d.ciber.nombre} - Banners - {d.hoy:%d-%m-%Y}.zip"

        # Queda en su lugar, tal cual, con su nombre, su peso y la fecha.
        async with d.Sesion() as s:
            fila = (await s.execute(select(
                CalendarioVersionZip.nombre, CalendarioVersionZip.tamano, CalendarioVersionZip.datos,
                CalendarioVersionZip.created_at, CalendarioVersionZip.nombre_original,
            ).where(CalendarioVersionZip.version_id == version))).one()
            assert tuple(fila[:3]) == (del_zip, len(zip_), zip_) and fila[3] is not None
            assert fila[4] == "piezas niño.zip"
        # El detalle de la versión lo dice (sin los bytes), al equipo y a la agencia.
        for c in (lider, a1):
            v = (await _detalle(c, tarea_id))["fases"][0]["versiones"][0]
            assert {k: v["zip"][k] for k in ("nombre", "nombreOriginal", "renombrado", "tamano", "guardado")} == {
                "nombre": del_zip, "nombreOriginal": "piezas niño.zip", "renombrado": None, "tamano": len(zip_),
                "guardado": True}
            assert v["zip"]["fecha"]

        # Lo bajan el equipo y las cuentas de la agencia de la tarjeta: tal
        # cual, con su nombre y con lo que pesa (el avance de la bajada).
        for c in (lider, a1, a2):
            r = await c.get(f"/calendario/versiones/{version}/zip")
            assert r.status_code == 200, r.text
            assert r.content == zip_ and r.headers["content-type"] == "application/zip"
            assert r.headers["content-length"] == str(len(zip_))
            assert r.headers["content-disposition"] == (
                f"attachment; filename=\"{del_zip}\"; filename*=UTF-8''{quote(del_zip, safe='')}")
        # Un nombre con tildes y ñ (los ZIP de antes, que se bajan con el que traían).
        assert rutas_de_entregas._adjunto("piezas niño.zip") == (
            "attachment; filename=\"piezas ni_o.zip\"; filename*=UTF-8''piezas%20ni%C3%B1o.zip")
        # Con partes que no lo dividen justo, también; y midiendo justo partes
        # enteras termina sin otra vuelta a la base (no avisa nada).
        for parte in (len(zip_) - 1, 100_000):
            monkeypatch.setattr(rutas_de_entregas, "_PARTE_DEL_ZIP", parte)
            r = await lider.get(f"/calendario/versiones/{version}/zip")
            assert r.content == zip_ and r.headers["content-length"] == str(len(zip_)), parte
        assert "se borró mientras se bajaba" not in caplog.text
        # Las mismas reglas que las imágenes de la versión: otra agencia, y
        # alguien del equipo a quien la acción le queda fuera de su alcance,
        # ni la imagen ni el ZIP (el 404 de lo que no existe).
        imagen = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["imagenes"][0]["id"]
        for u in (d.b1, d.limitado, d.sin_cal):
            c = Cliente(d.http, u)
            assert (await c.get(f"/calendario/entregas/imagenes/{imagen}")).status_code == 404, u.full_name
            r = await c.get(f"/calendario/versiones/{version}/zip")
            assert r.status_code == 404 and r.json()["detail"] == "Ese envío no tiene un ZIP", (u.full_name, r.text)
        assert (await b1.get(f"/calendario/versiones/{version}/zip")).status_code == 404
        # Una ronda sin ZIP, o que no existe: 404.
        assert (await _decidir(lider, version, "cambios", "Otra vuelta")).status_code == 200
        assert (await _entregar_link(a1, tarea_id, f"ve-zl-{d.sufijo}")).status_code == 201
        assert (await _detalle(lider, tarea_id))["fases"][0]["versiones"][-1]["zip"] is None
        assert (await lider.get(f"/calendario/versiones/ve-zl-{d.sufijo}/zip")).status_code == 404
        assert (await lider.get("/calendario/versiones/ve-no-existe/zip")).status_code == 404
    correr(prueba)


def test_el_zip_va_a_la_base_de_a_uno_en_todo_el_proceso(monkeypatch):
    """Revisión del 19/11/2026: mandarle a la base un ZIP de 40 MB arma copias
    en memoria (unos 120 MB más), y dos entregas grandes a la vez no entraban en
    los 512 MB que tenía el servidor. El INSERT del ZIP sale con el semáforo tomado, y
    adentro no pasa nada más (no espera candados de la base: no se traba).
    Desde el 21/11/2026 también va adentro, justo antes, el control del tope
    (ver test_dos_entregas_con_zip_a_la_vez_no_pasan_el_tope_de_los_zip): dos
    lecturas, que tampoco esperan candados."""
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    semaforo = rutas_de_entregas._UN_ZIP_POR_VEZ
    assert isinstance(semaforo, asyncio.Semaphore)

    async def de_a_uno():
        async with semaforo:
            return semaforo.locked()
    assert asyncio.run(de_a_uno())  # con un ZIP adentro, el siguiente espera

    class Espia:
        tomado = False

        async def __aenter__(self):
            Espia.tomado = True

        async def __aexit__(self, *error):
            Espia.tomado = False

    adentro = []

    def anotar(conn, cursor, sentencia, parametros, contexto, varios):
        if Espia.tomado:
            adentro.append(" ".join(sentencia.split()[:3]))

    _espiar_la_ia(monkeypatch)
    monkeypatch.setattr(rutas_de_entregas, "_UN_ZIP_POR_VEZ", Espia())

    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lider)
        zip_ = _zip_de_prueba({_YA_NOMBRADA: _jpeg_de_verdad()})
        r = await _entregar(Cliente(d.http, d.a1), tarea_id, f"ve-uno-{d.sufijo}", imagenes=1,
                            zip_=("pieza.zip", zip_), ya_subidas="[0]")
        assert r.status_code == 201 and r.json()["zip"]["guardado"] is True, r.text

    event.listen(Engine, "before_cursor_execute", anotar)
    try:
        correr(prueba)
    finally:
        event.remove(Engine, "before_cursor_execute", anotar)
    assert adentro == [
        # El tope de los ZIP: desde el 01/01/2027, lo que de verdad está en la
        # base (los ZIP y los originales; lo que está en el Drive no cuenta).
        "SELECT (SELECT coalesce(sum(octet_length(calendario_version_zips.datos)),",
        "SELECT pg_database_size(current_database())",                        # y el de la base
        "INSERT INTO calendario_version_zips",
    ]
    # Lo que reservó la entrega para el tope se soltó al confirmarla.
    assert rutas_de_entregas._zips_sin_confirmar == 0


def test_un_zip_con_solo_un_pdf_alcanza_y_sus_paginas_se_ven_y_se_marcan(monkeypatch):
    """Ivan no entendía por qué un ZIP con solo el PDF del folleto no
    alcanzaba para entregar ("no entendí este punto"): no tenía que pasar. Al
    entregar, el servidor llena los lugares de imagen que quedan con las
    páginas de los PDF (y las imágenes que el navegador no pudo sacar), en el
    orden del ZIP, y quedan como cualquier imagen de la ronda: quien aprueba
    las ve y las marca. La IA no vuelve a mirar lo que ya está en la ronda."""
    from PIL import Image

    llamadas = _espiar_la_ia(monkeypatch)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)

        # Solo el folleto, de dos páginas: alcanza.
        zip_ = _zip_de_prueba({"folleto.pdf": _pdf_de_prueba(2), "leeme.txt": b"hola"})
        v1 = f"ve-pdf1-{d.sufijo}"
        r = await _entregar(a1, tarea_id, v1, zip_=("folleto.zip", zip_))
        assert r.status_code == 201, r.text
        assert r.json()["zip"]["sumadas"] == 2 and r.json()["zip"]["archivos"] == []
        imagenes = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["imagenes"]
        assert [im["orden"] for im in imagenes] == [0, 1]
        for im in imagenes:
            r = await lider.get(f"/calendario/entregas/imagenes/{im['id']}")
            assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
            assert Image.open(io.BytesIO(r.content)).size == (1131, 1600)
            r = await a1.get(f"/calendario/entregas/imagenes/{im['id']}", params={"tam": "mini"})
            assert r.status_code == 200 and max(Image.open(io.BytesIO(r.content)).size) == 320
        # Todo el ZIP ya está en la ronda: la IA mira las imágenes de la ronda
        # y no recibe el ZIP (no queda ocupando memoria esperando su turno).
        assert llamadas[-1] == (v1, {"zip_datos": None, "zip_nombre": None, "zip_saltar": frozenset({0}),
                                     "zip_paginas": {}})
        # Quien aprueba marca sobre una página como sobre cualquier imagen.
        r = await lider.post(f"/calendario/versiones/{v1}/decision", json={
            "decision": "cambios", "marcas": [{"imagenId": imagenes[1]["id"], "x": 0.5, "y": 0.2, "texto": "El precio"}]})
        assert r.status_code == 200, r.text

        # Con una imagen subida y un PDF largo: llena los 9 lugares que quedan
        # (desde el 31/12/2026 entran 10), y la IA mira las páginas que siguen.
        zip_ = _zip_de_prueba({"header.jpg": _jpeg_de_verdad(), "catalogo.pdf": _pdf_de_prueba(12)})
        v2 = f"ve-pdf2-{d.sufijo}"
        # Como la manda la pantalla desde el 02/12/2026: la imagen subida es la
        # del ZIP (parte 0 = índice 0), así no se anota dos veces. Desde el
        # 31/12/2026, con la pieza elegida (sus nombres no siguen la nomenclatura).
        r = await _mandar_archivos(a1, tarea_id, v2, sueltas=[(_jpeg_de_verdad(), None)], zip_=("catalogo.zip", zip_),
                                   ya_subidas="[0]", archivos=[{"parte": 0, "indice": 0, "pieza": "KV"},
                                                               {"indice": 1, "pieza": "KV"}])
        assert r.status_code == 201, r.text
        assert r.json()["zip"]["sumadas"] == 9 and r.json()["zip"]["archivos"] == [f"KV_{_accion(d)}_{_mes(d)}.pdf"]
        assert len((await _detalle(lider, tarea_id))["fases"][0]["versiones"][1]["imagenes"]) == 10
        # La IA recibe el ZIP ya renombrado con la nomenclatura (31/12/2026).
        version, kw = llamadas[-1]
        assert version == v2 and kw["zip_nombre"] == f"BANNER_{_accion(d)}_{_mes(d)}_envio-{d.hoy:%d-%m-%Y}.zip"
        assert (kw["zip_saltar"], kw["zip_paginas"]) == (frozenset({0}), {1: 9})
        with zipfile.ZipFile(io.BytesIO(kw["zip_datos"])) as zf:
            assert [i.filename for i in zf.infolist()] == [f"KV_{_accion(d)}_{_mes(d)}.jpg",
                                                           f"KV_{_accion(d)}_{_mes(d)}.pdf"]
        assert (await _decidir(lider, v2, "cambios", "Otra vuelta")).status_code == 200

        # Una imagen que la persona sacó de la ronda a propósito (va en
        # zipYaSubidas) no vuelve; una que el navegador no pudo sacar, sí.
        zip_ = _zip_de_prueba({"a.jpg": _jpeg_de_verdad(), "b.jpg": _jpeg_de_verdad(), "c.jpg": _jpeg_de_verdad()})
        v3 = f"ve-pdf3-{d.sufijo}"
        r = await _entregar(a1, tarea_id, v3, imagenes=1, zip_=("abc.zip", zip_), ya_subidas="[0, 1]")
        assert r.status_code == 201, r.text
        assert r.json()["zip"]["sumadas"] == 1
        assert len((await _detalle(lider, tarea_id))["fases"][0]["versiones"][2]["imagenes"]) == 2
        assert (await _decidir(lider, v3, "cambios", "Otra más")).status_code == 200

        # Un ZIP del que no sale nada para ver (el PDF pide contraseña) no
        # alcanza solo, y dice por qué; con el link, sí.
        import pymupdf
        doc = pymupdf.open()
        doc.new_page()
        cerrado = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="x")
        doc.close()
        zip_ = _zip_de_prueba({"cerrado.pdf": cerrado})
        r = await _entregar(a1, tarea_id, f"ve-pdf4-{d.sufijo}", zip_=("cerrado.zip", zip_))
        assert r.status_code == 422 and "«cerrado.pdf»: el PDF está protegido con contraseña" in r.json()["detail"], r.text
        r = await _entregar(a1, tarea_id, f"ve-pdf4-{d.sufijo}", zip_=("cerrado.zip", zip_),
                            link="https://we.tl/t-AbCdEf12")
        assert r.status_code == 201, r.text
        assert r.json()["zip"]["sumadas"] == 0 and r.json()["zip"]["guardado"] is True
    correr(prueba)


async def _zips_guardados(d) -> int:
    """Lo que ocupan en la base los ZIP (y, desde el 01/01/2027, los originales
    de las sueltas) guardados con sus bytes: lo mismo que cuenta el tope. Lo
    que está en el Drive (una referencia) no cuenta."""
    async with d.Sesion() as s:
        return await rutas_de_entregas._bytes_en_la_base(s)


def test_con_el_tope_de_los_zip_lleno_no_se_guarda_la_entrega_sigue_y_no_se_borra_nada(monkeypatch, caplog):
    """Revisión del 19/11/2026: los ZIP tienen su propio tope entre todos
    (ZIP_TOPE_MB), aunque la base tenga lugar; antes era una reserva que no
    protegía a las imágenes. Con el tope lleno la entrega se hace igual: la
    versión y sus imágenes, y del ZIP el nombre y el peso, para que la ficha
    diga que no se guardó. NUNCA se borra nada para hacerle lugar. Y con
    lugar se guarda: lo que cuenta es lo que pesan los guardados (uno que no
    se guardó no ocupa nada)."""
    from sqlalchemy import text

    from app.core.config import settings

    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        mb = 1024 * 1024
        async with d.Sesion() as s:
            tamano = (await s.execute(text("SELECT pg_database_size(current_database())"))).scalar_one()
        # La base, con lugar de sobra: lo que frena acá es el tope de los ZIP.
        monkeypatch.setattr(settings, "BASE_TOPE_MB", -(-tamano // mb) + 200)
        primero = _zip_de_prueba({_YA_NOMBRADA: _jpeg_de_verdad()})
        v1, v2, v3 = (f"ve-zt{i}-{d.sufijo}" for i in (1, 2, 3))
        r = await _entregar(a1, tarea_id, v1, imagenes=1, zip_=("r1.zip", primero), ya_subidas="[0]")
        assert r.status_code == 201 and r.json()["zip"]["guardado"] is True, r.text
        assert (await _decidir(lider, v1, "cambios", "Otra vuelta")).status_code == 200

        # El tope, con entre 1 y 2 MB libres: un ZIP de 3 MB no entra.
        ocupado = await _zips_guardados(d)
        assert ocupado >= len(primero)
        monkeypatch.setattr(settings, "ZIP_TOPE_MB", -(-ocupado // mb) + 1)
        segundo = _zip_de_prueba({_YA_NOMBRADA: _jpeg_de_verdad(), "fuente.otf": os.urandom(3 * mb)})
        caplog.clear()
        r = await _entregar(a1, tarea_id, v2, imagenes=1, zip_=("r2.zip", segundo), ya_subidas="[0]")
        assert r.status_code == 201, r.text
        assert r.json()["zip"]["guardado"] is False
        # Lo frenó el tope de los ZIP (queda en el log para quien administra), no la base.
        assert "(ZIP_TOPE_MB)" in caplog.text and "(BASE_TOPE_MB)" not in caplog.text
        det = await _detalle(lider, tarea_id)
        v_1, v_2 = det["fases"][0]["versiones"]
        assert v_2["zip"]["guardado"] is False and v_2["zip"]["tamano"] == len(segundo)
        assert len(v_2["imagenes"]) == 1 and det["resumen"]["momento"] == "revision"
        r = await lider.get(f"/calendario/versiones/{v2}/zip")
        assert r.status_code == 404 and "no se guardó porque no había lugar en la base" in r.json()["detail"]
        # Lo de antes, entero.
        assert v_1["zip"]["guardado"] is True
        assert (await lider.get(f"/calendario/versiones/{v1}/zip")).content == primero
        assert await _zips_guardados(d) == ocupado

        # Con lugar justo para él (el que no se guardó no cuenta), se guarda.
        assert (await _decidir(lider, v2, "cambios", "Otra vuelta más")).status_code == 200
        monkeypatch.setattr(settings, "ZIP_TOPE_MB", -(-(ocupado + len(segundo)) // mb))
        assert (ocupado + len(segundo) + len(segundo)) > settings.ZIP_TOPE_MB * mb
        r = await _entregar(a1, tarea_id, v3, imagenes=1, zip_=("r3.zip", segundo), ya_subidas="[0]")
        assert r.status_code == 201 and r.json()["zip"]["guardado"] is True, r.text
        assert (await lider.get(f"/calendario/versiones/{v3}/zip")).content == segundo
        assert await _zips_guardados(d) == ocupado + len(segundo)
    correr(prueba)


def test_dos_entregas_con_zip_a_la_vez_no_pasan_el_tope_de_los_zip(monkeypatch):
    """Revisión del 19/11/2026: dos entregas con un ZIP grande casi a la vez
    pasaban las dos el control del tope (ZIP_TOPE_MB) antes de que ninguna
    guardara, y lo dejaban pasado por hasta 40 MB. Con lugar para uno solo,
    entra uno solo: el control va adentro del candado con el que se guarda
    el ZIP de a uno, y cuenta también el ZIP que otra entrega ya mandó y
    todavía no confirmó (arreglado el 21/11/2026).

    Esta corre como el servidor: cada pedido con su conexión y su
    transacción, confirmada de verdad (otra entrega no ve lo que esta no
    confirmó). Lo que crea lo borra al final."""
    from sqlalchemy import delete, text

    from app.core.config import settings
    from app.models.audit_log import AuditLog

    _espiar_la_ia(monkeypatch)
    # Que las dos lleguen al control antes de que alguna guarde, si pueden
    # (hasta un segundo): con el control afuera del candado, llegaban las dos
    # y entraban las dos. Adentro, la segunda espera su turno.
    control = rutas_de_entregas._hay_lugar_para_el_zip
    llegaron: list[int] = []

    async def a_la_vez(db, peso, bytes_imagenes):
        llegaron.append(peso)
        for _ in range(100):
            if len(llegaron) >= 2:
                break
            await asyncio.sleep(0.01)
        return await control(db, peso, bytes_imagenes)

    monkeypatch.setattr(rutas_de_entregas, "_hay_lugar_para_el_zip", a_la_vez)

    async def prueba():
        engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
        Sesion = async_sessionmaker(engine, expire_on_commit=False)

        async def get_db_de_prueba():
            async with Sesion() as s:
                try:
                    yield s
                    await s.commit()
                except Exception:
                    await s.rollback()
                    raise

        app.dependency_overrides[get_db] = get_db_de_prueba
        limite_antes = limiter.enabled
        limiter.enabled = False
        d = None
        try:
            async with Sesion() as s:
                d = await _sembrar(s)
                await s.commit()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
                d.http, d.Sesion = http, Sesion
                uno, _ = await _pedir_banners(d, d.lider)
                otro, _ = await _pedir_banners(d, d.lider)
                mb = 1024 * 1024
                async with Sesion() as s:
                    tamano = (await s.execute(text("SELECT pg_database_size(current_database())"))).scalar_one()
                # La base, con lugar de sobra: lo que frena es el tope de los ZIP.
                monkeypatch.setattr(settings, "BASE_TOPE_MB", -(-tamano // mb) + 200)
                zip_ = _zip_de_prueba({_YA_NOMBRADA: _jpeg_de_verdad(), "fuente.otf": os.urandom(3 * mb)})
                ocupado = await _zips_guardados(d)
                # Lugar para uno solo.
                monkeypatch.setattr(settings, "ZIP_TOPE_MB", -(-(ocupado + len(zip_)) // mb))
                assert ocupado + 2 * len(zip_) > settings.ZIP_TOPE_MB * mb

                a1 = Cliente(http, d.a1)
                r1, r2 = await asyncio.gather(
                    _entregar(a1, uno, f"ve-par1-{d.sufijo}", imagenes=1, zip_=("uno.zip", zip_), ya_subidas="[0]"),
                    _entregar(a1, otro, f"ve-par2-{d.sufijo}", imagenes=1, zip_=("otro.zip", zip_), ya_subidas="[0]"),
                )
                assert r1.status_code == 201 and r2.status_code == 201, (r1.text, r2.text)
                assert len(llegaron) == 2
                # Entra uno solo; el otro hace la entrega igual, sin guardar el ZIP.
                assert sorted([r1.json()["zip"]["guardado"], r2.json()["zip"]["guardado"]]) == [False, True]
                assert await _zips_guardados(d) == ocupado + len(zip_) <= settings.ZIP_TOPE_MB * mb
                # Confirmadas las dos, no queda nada reservado.
                assert rutas_de_entregas._zips_sin_confirmar == 0
        finally:
            limiter.enabled = limite_antes
            app.dependency_overrides.pop(get_db, None)
            if d is not None:
                # Lo que se creó: las acciones (con sus tareas, entregas,
                # versiones y ZIP, en cascada) y las cuentas (con sus avisos).
                personas = [u.id for u in (d.promo, d.lucia, d.lider, d.aprob2, d.limitado, d.sin_cal,
                                           d.a1, d.a2, d.b1)]
                async with Sesion() as s:
                    await s.execute(delete(CalendarioBarra).where(
                        CalendarioBarra.id.in_([b.id for b in (d.ciber, d.ahora, d.viejo, d.lejos)])))
                    await s.execute(delete(AuditLog).where(AuditLog.user_id.in_(personas)))
                    await s.execute(delete(User).where(User.id.in_(personas)))
                    await s.commit()
            await engine.dispose()

    asyncio.run(prueba())


def test_si_la_entrega_no_se_confirma_su_zip_deja_de_contar_para_el_tope(monkeypatch):
    """Lo que un ZIP reserva en el tope mientras la entrega no se confirma
    (`_zips_sin_confirmar`) se suelta también si la entrega falla: si no, el
    tope se iría llenando de ZIP que nunca quedaron guardados."""
    class Base:
        def add(self, fila):
            self.fila = fila

        async def flush(self):
            pass

    async def hay_lugar(db, peso, bytes_imagenes):
        return True

    monkeypatch.setattr(rutas_de_entregas, "_hay_lugar_para_el_zip", hay_lugar)

    async def prueba():
        base = Base()
        with pytest.raises(RuntimeError):
            async with rutas_de_entregas._guardar_el_zip(base, "ve-x", "x.zip", b"z" * 10, 0) as guardado:
                assert guardado and rutas_de_entregas._zips_sin_confirmar == 10
                raise RuntimeError("se cortó el commit")
        assert rutas_de_entregas._zips_sin_confirmar == 0
        assert base.fila.datos == b"z" * 10
        # Sin ZIP no reserva nada ni toca la base.
        async with rutas_de_entregas._guardar_el_zip(Base(), "ve-y", None, None, 0) as guardado:
            assert guardado is False and rutas_de_entregas._zips_sin_confirmar == 0

    asyncio.run(prueba())


def test_con_la_base_llena_el_zip_no_se_guarda_la_entrega_sigue_y_no_se_borra_nada(monkeypatch, caplog):
    """Si la base no tiene lugar para el ZIP, aunque entre en el tope de los
    ZIP, la entrega se hace igual: quedan la versión y sus imágenes, y del ZIP
    el nombre y el peso, para que la ficha diga que no se guardó. NUNCA se
    borra nada para hacerle lugar: el ZIP y las imágenes de la ronda anterior
    siguen enteros."""
    from sqlalchemy import text

    from app.core.config import settings

    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        primero = _zip_de_prueba({_YA_NOMBRADA: _jpeg_de_verdad()})
        v1, v2 = f"ve-ll1-{d.sufijo}", f"ve-ll2-{d.sufijo}"
        assert (await _entregar(a1, tarea_id, v1, imagenes=1, zip_=("r1.zip", primero), ya_subidas="[0]")).status_code == 201
        assert (await _decidir(lider, v1, "cambios", "Otra vuelta")).status_code == 200
        async with d.Sesion() as s:
            antes = {
                "zips": (await s.execute(select(func.count()).select_from(CalendarioVersionZip))).scalar_one(),
                "imagenes": (await s.execute(select(func.count()).select_from(CalendarioVersionImagen))).scalar_one(),
            }
            tamano = (await s.execute(text("SELECT pg_database_size(current_database())"))).scalar_one()
        # La base, casi en el tope: entre 1 y 2 MB libres, que alcanzan para
        # las imágenes y no para el ZIP. El tope de los ZIP, con lugar.
        mb = 1024 * 1024
        monkeypatch.setattr(settings, "BASE_TOPE_MB", -(-tamano // mb) + 1)
        monkeypatch.setattr(settings, "ZIP_TOPE_MB", 1000)
        segundo = _zip_de_prueba({_YA_NOMBRADA: _jpeg_de_verdad(), "fuente.otf": os.urandom(3 * mb)})
        caplog.clear()
        r = await _entregar(a1, tarea_id, v2, imagenes=1, zip_=("r2.zip", segundo), ya_subidas="[0]")
        assert r.status_code == 201, r.text
        assert r.json()["zip"]["guardado"] is False
        # Lo frenó la base (el tope de los ZIP tenía lugar).
        assert "(BASE_TOPE_MB)" in caplog.text and "(ZIP_TOPE_MB)" not in caplog.text
        det = await _detalle(lider, tarea_id)
        v_1, v_2 = det["fases"][0]["versiones"]
        assert v_2["zip"]["guardado"] is False and v_2["zip"]["tamano"] == len(segundo)
        assert len(v_2["imagenes"]) == 1 and det["resumen"]["momento"] == "revision"
        r = await lider.get(f"/calendario/versiones/{v2}/zip")
        assert r.status_code == 404 and "no se guardó porque no había lugar en la base" in r.json()["detail"]
        # Lo de antes, entero.
        assert v_1["zip"]["guardado"] is True
        assert (await lider.get(f"/calendario/versiones/{v1}/zip")).content == primero
        assert (await lider.get(f"/calendario/entregas/imagenes/{v_1['imagenes'][0]['id']}")).status_code == 200
        async with d.Sesion() as s:
            assert (await s.execute(select(func.count()).select_from(CalendarioVersionZip))).scalar_one() == antes["zips"] + 1
            assert (await s.execute(select(func.count()).select_from(CalendarioVersionImagen))).scalar_one() == antes["imagenes"] + 1
            assert (await s.execute(
                select(CalendarioVersionZip.datos).where(CalendarioVersionZip.version_id == v2)
            )).scalar_one() is None
    correr(prueba)


def test_la_ia_recibe_lo_que_se_pidio_en_la_ronda_anterior_y_lo_ve_solo_quien_aprueba(monkeypatch):
    """Ivan (19/11/2026), cuando se le contó que la IA no comparaba con la
    ronda anterior: "debería de hacerlo (...) si ves que algo no anda, ¿por
    qué no arreglarlo?". Con la base de verdad: lo que la IA recibe de la
    ronda anterior (cada marca con su imagen por orden y su lugar, y el
    comentario de quien pidió los cambios, no la nota interna) y que lo que
    contestó lo ve quien aprueba, nunca la agencia. Lo que hace la IA con eso
    está en test_revision_ia.py. Desde la revisión del 19/11/2026 recibe
    además las miniaturas de esa ronda, para comparar."""
    from app.services import revision_ia

    # Entregar no dispara la revisión de verdad (acá no hay clave; por las dudas).
    monkeypatch.setattr(revision_ia, "activa", lambda: False)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        # Las miniaturas, de verdad y de distinto tamaño: así se ve su orden.
        dos = [("imagenes", ("a.jpg", JPEG, "image/jpeg")),
               ("miniaturas", ("m.jpg", _jpeg_de_verdad(64, 48), "image/jpeg")),
               ("imagenes", ("b.jpg", JPEG, "image/jpeg")),
               ("miniaturas", ("n.jpg", _jpeg_de_verdad(48, 64), "image/jpeg"))]
        v1, v2, v3 = (f"ve-r{i}-{d.sufijo}" for i in (1, 2, 3))
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": v1}, files=dos)
        assert r.status_code == 201, r.text
        det = await _detalle(lider, tarea_id)
        im1, im2 = [i["id"] for i in det["fases"][0]["versiones"][0]["imagenes"]]
        r = await lider.post(f"/calendario/versiones/{v1}/decision", json={
            "decision": "cambios", "comentario": "Revisen también los legales.",
            "notaInterna": "Ojo: comercial todavía no confirmó el precio",
            "marcas": [{"imagenId": im2, "x": 0.5, "y": 0.9, "texto": "Falta la tilde en «Válido»"},
                       {"imagenId": im1, "x": 0.12, "y": 0.08, "texto": "Agrandar el -40%"}]})
        assert r.status_code == 200, r.text
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": v2}, files=dos)
        assert r.status_code == 201, r.text

        async with d.Sesion() as s:
            contexto, imagenes = await revision_ia.cargar_version(s, v2)
            assert contexto.ronda == 2 and len(imagenes) == 2
            antes = contexto.ronda_anterior
            assert (antes.ronda, antes.imagenes, antes.comentarios) == (1, 2, ("Revisen también los legales.",))
            assert [(m.numero, m.texto, m.imagen, m.x, m.y) for m in antes.marcas] == [
                (1, "Falta la tilde en «Válido»", 2, 0.5, 0.9), (2, "Agrandar el -40%", 1, 0.12, 0.08)]
            marcas = [m.marca_id for m in antes.marcas]
            texto = revision_ia.texto_del_pedido(contexto)
            assert "- Marca 1, en la imagen 2, abajo en el centro (50% del ancho, 90% del alto): Falta la tilde" in texto
            # La nota interna no va: es del equipo, no algo que se le pidió a la agencia.
            assert "comercial" not in texto
            # La primera ronda no tiene ronda antes: desde el 21/11/2026 lo que
            # se controla es el pedido inicial (lo que dice la tarjeta), no
            # una ronda anterior. Antes acá se esperaba None.
            primera = (await revision_ia.cargar_version(s, v1))[0].ronda_anterior
            assert primera.inicial and primera.miniaturas == ()
            # Sin lo tildado con sus medidas (21/11/2026): eso lo controla la
            # plataforma sin IA. El CTA sí.
            assert [(m.marca_id, m.texto) for m in primera.marcas] == [("pedido-1", "CTA: Ver ofertas")]
            # Las miniaturas de la ronda 1, en su orden y con el número de su imagen.
            assert [(m.numero, m.ancho, m.alto) for m in antes.miniaturas] == [(1, 64, 48), (2, 48, 64)]
            # Una que no está (la purga de antes del 19/11/2026 vació algunas)
            # no va, y la otra conserva su número: el que dicen las marcas.
            await s.execute(update(CalendarioVersionImagen).where(CalendarioVersionImagen.id == im1)
                            .values(miniatura=None))
            antes = (await revision_ia.cargar_version(s, v2))[0].ronda_anterior
            assert [(m.numero, m.ancho, m.alto) for m in antes.miniaturas] == [(2, 48, 64)]
            assert [(m.numero, m.imagen) for m in antes.marcas] == [(1, 2), (2, 1)]
            await s.rollback()  # la purga era solo para esta prueba

        # Lo que contestó la IA (una revisión guardada) lo ve quien aprueba;
        # la agencia, nunca.
        async with d.Sesion() as s:
            s.add(CalendarioRevisionIA(
                version_id=v2, estado="lista", modelo="simulado", observaciones=[],
                cambios_pedidos=[
                    {"marcaId": marcas[0], "numero": 1, "veredicto": "falta", "nota": "Sigue sin tilde."},
                    {"marcaId": marcas[1], "numero": 2, "veredicto": "hecho", "nota": "El -40% ahora es más grande."},
                ],
            ))
            await s.commit()
        r = await lider.get(f"/calendario/versiones/{v2}/revision-ia")
        assert r.status_code == 200, r.text
        assert r.json()["cambiosPedidos"] == [
            {"marcaId": marcas[0], "numero": 1, "veredicto": "falta", "nota": "Sigue sin tilde."},
            {"marcaId": marcas[1], "numero": 2, "veredicto": "hecho", "nota": "El -40% ahora es más grande."},
        ]
        assert (await a1.get(f"/calendario/versiones/{v2}/revision-ia")).status_code == 403
        # Sin revisión guardada (la primera ronda), nada.
        r = await lider.get(f"/calendario/versiones/{v1}/revision-ia")
        assert r.status_code == 200 and r.json()["estado"] == "nada" and r.json()["cambiosPedidos"] == []

        # Si vuelve solo con un comentario, sin marcas, el comentario es lo que
        # se pidió (20/11/2026: antes no iba nada y la agencia no veía el
        # control): cada renglón, un pedido sin lugar en la imagen.
        assert (await _decidir(lider, v2, "cambios", "Otra vuelta: todo más grande")).status_code == 200
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": v3}, files=dos)
        assert r.status_code == 201, r.text
        async with d.Sesion() as s:
            anterior = (await revision_ia.cargar_version(s, v3))[0].ronda_anterior
            assert [(m.marca_id, m.texto, m.x) for m in anterior.marcas] == [
                ("comentario-1", "Otra vuelta: todo más grande", None)]
            assert anterior.comentarios == ()
    correr(prueba)


def test_la_ia_le_avisa_a_la_agencia_antes_de_entregar(monkeypatch):
    """Ivan (20/11/2026): "que a la agencia, cuando va a subir los archivos,
    la IA le diga 'che, pará, acá faltan estas cositas de los cambios'".
    Antes de mandar, con las mismas imágenes: a la agencia vuelve el
    veredicto de cada marca pedida y, desde el 24/11/2026, lo que encontró la
    IA en la pieza, lo mismo que ve quien aprueba (Ivan: "la IA sigue
    encontrando cosas del lado de Tienda que no encuentra del lado de la
    agencia"); si entrega exactamente esas, la revisión del aprobador sale de
    ahí (no se paga dos veces); si cambió algo, corre la de siempre. Sin IA,
    'no-disponible' (la pantalla manda igual)."""
    import json

    import ia_simulada as sim

    from app.core.config import settings
    from app.models.revision_ia import CalendarioControlPrevio
    from app.services import ia_cliente, revision_ia

    monkeypatch.setattr(settings, "IA_REVISION_ACTIVA", True)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-simulada")
    monkeypatch.setattr(settings, "MODELO_IA_REVISION", "claude-opus-5-5")
    monkeypatch.setattr(settings, "IA_REVISION_POR_DIA", 10_000)
    en_segundo_plano = []

    async def espia(version_id, **kw):
        en_segundo_plano.append(version_id)

    monkeypatch.setattr(revision_ia, "revisar_version", espia)

    def respuesta(*cambios):
        cuerpo = {
            "observaciones": [{"tipo": "ortografia", "texto": "Dice «Valido»: debería ser «Válido».",
                               "gravedad": "importante", "imagen": 2, "x": 150, "y": 300}],
            "cambios_pedidos": list(cambios),
        }
        return sim.mensaje([sim.pensamiento(), sim.texto(json.dumps(cuerpo))], entrada=5_000, salida=900)

    api = sim.ApiGrabada([respuesta(
        {"numero": 1, "veredicto": "falta", "nota": "Sigue diciendo «Valido», sin tilde."},
        {"numero": 2, "veredicto": "hecho", "nota": "El -40% ahora ocupa más lugar."},
    )])
    monkeypatch.setattr(ia_cliente, "cliente_anthropic", lambda: api.cliente())

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        mini = _jpeg_de_verdad(64, 48)

        def ronda(*colores):
            files = []
            for i, color in enumerate(colores):
                files += [("imagenes", (f"i{i}.jpg", _jpeg_de_verdad(400, 300 + i, color), "image/jpeg")),
                          ("miniaturas", (f"m{i}.jpg", mini, "image/jpeg"))]
            return files

        dos = ronda("white", "black")
        solo_imagenes = [f for f in dos if f[0] == "imagenes"]
        control = f"/calendario/tareas/{tarea_id}/control-previo"
        versiones = f"/calendario/tareas/{tarea_id}/versiones"
        v1, v2, v3 = (f"ve-cp{i}-{d.sufijo}" for i in (1, 2, 3))

        # Primera ronda, sin pasar por el control: corre la revisión de siempre.
        # Hasta el 21/11/2026 acá el control decía 'sin-pedido'; ahora en la
        # primera ronda controla el pedido inicial, y eso se prueba aparte
        # (test_en_la_primera_entrega_la_ia_controla_el_pedido_inicial).
        assert (await a1.post(versiones, data={"versionId": v1}, files=dos)).status_code == 201
        assert en_segundo_plano == [v1]
        det = await _detalle(lider, tarea_id)
        im1, im2 = [i["id"] for i in det["fases"][0]["versiones"][0]["imagenes"]]
        r = await lider.post(f"/calendario/versiones/{v1}/decision", json={
            "decision": "cambios", "comentario": "Dos cositas.",
            "marcas": [{"imagenId": im2, "x": 0.5, "y": 0.9, "texto": "Falta la tilde en «Válido»"},
                       {"imagenId": im1, "x": 0.12, "y": 0.08, "texto": "Agrandar el -40%"}]})
        assert r.status_code == 200, r.text

        # Solo quien entrega la pide.
        assert (await lider.post(control, files=solo_imagenes)).status_code == 403

        # Vuelve: antes de mandar, la IA dice marca por marca, y lo que encontró en la pieza.
        r = await a1.post(control, data={"comentario": "Corregí la tilde"}, files=solo_imagenes)
        assert r.status_code == 200, r.text
        cuerpo = r.json()
        assert cuerpo["estado"] == "listo" and cuerpo["controlId"] and cuerpo["inicial"] is False
        assert cuerpo["cambios"] == [
            {"numero": 1, "texto": "Falta la tilde en «Válido»", "veredicto": "falta",
             "nota": "Sigue diciendo «Valido», sin tilde."},
            {"numero": 2, "texto": "Agrandar el -40%", "veredicto": "hecho", "nota": "El -40% ahora ocupa más lugar."},
        ]
        [para_la_agencia] = cuerpo["observaciones"]
        assert {k: v for k, v in para_la_agencia.items() if k != "id"} == {
            "tipo": "ortografia", "texto": "Dice «Valido»: debería ser «Válido».", "gravedad": "importante",
            "imagen": 2, "x": 0.375, "y": 0.997}
        assert len(api.pedidos) == 1
        texto = api.pedidos[0]["messages"][0]["content"][-1]["text"]
        assert "<cambios_pedidos>" in texto and "Falta la tilde en «Válido»" in texto
        # Lo que se pidió en el envío anterior, sin el número de la ronda
        # (26/11/2026: la IA lo repetía en sus notas, y nadie ve números).
        assert "En el envío anterior (tenía 2 imágenes) se pidieron estos cambios:" in texto
        assert "ronda" not in texto and "Fase:" not in texto

        # Entrega exactamente esas: la revisión sale del control, sin volver a llamar a la IA.
        assert (await a1.post(versiones, data={"versionId": v2}, files=dos)).status_code == 201
        assert en_segundo_plano == [v1] and len(api.pedidos) == 1
        r = await lider.get(f"/calendario/versiones/{v2}/revision-ia")
        assert r.status_code == 200, r.text
        revision = r.json()
        det = await _detalle(lider, tarea_id)
        de_v2 = next(v for v in det["fases"][0]["versiones"] if v["id"] == v2)["imagenes"]
        assert revision["estado"] == "lista"
        [obs] = revision["observaciones"]
        assert obs["imagenId"] == de_v2[1]["id"] and (obs["x"], obs["y"]) == (0.375, 0.997)
        # La misma que vio la agencia antes de mandar, en la misma imagen y el mismo lugar.
        assert (obs["id"], obs["texto"]) == (para_la_agencia["id"], para_la_agencia["texto"])
        assert [(c["numero"], c["veredicto"]) for c in revision["cambiosPedidos"]] == [(1, "falta"), (2, "hecho")]
        # Lo mismo que vio la agencia, marca por marca, al lado de cada una;
        # no hay puntos aparte (eso es del pedido inicial o del comentario).
        assert [(c["numero"], c["veredicto"], c["nota"]) for c in revision["cambiosPedidos"]] == [
            (c["numero"], c["veredicto"], c["nota"]) for c in cuerpo["cambios"]]
        assert revision["puntosPedidos"] is None
        assert (await a1.get(f"/calendario/versiones/{v2}/revision-ia")).status_code == 403
        async with d.Sesion() as s:
            fila = await s.get(CalendarioControlPrevio, cuerpo["controlId"])
            assert fila.usado_en_version_id == v2 and fila.input_tokens == 5_000 and fila.estado == "lista"
            assert (await s.get(CalendarioRevisionIA, v2)).input_tokens == 5_000

        # Otra vuelta, pero entrega imágenes distintas de las del control: corre la de siempre.
        r = await lider.post(f"/calendario/versiones/{v2}/decision", json={
            "decision": "cambios",
            "marcas": [{"imagenId": de_v2[1]["id"], "x": 0.5, "y": 0.9, "texto": "Sigue sin tilde"}]})
        assert r.status_code == 200, r.text
        api.respuestas.append(respuesta({"numero": 1, "veredicto": "dudoso", "nota": "No se lee bien."}))
        r = await a1.post(control, files=solo_imagenes)
        assert r.json()["estado"] == "listo" and r.json()["cambios"][0]["veredicto"] == "dudoso", r.text
        segundo = r.json()["controlId"]
        assert (await a1.post(versiones, data={"versionId": v3}, files=ronda("white", "red"))).status_code == 201
        assert en_segundo_plano == [v1, v3]
        async with d.Sesion() as s:
            assert (await s.get(CalendarioControlPrevio, segundo)).usado_en_version_id is None

        # Sin la IA, 'no-disponible': la pantalla entrega igual.
        r = await lider.post(f"/calendario/versiones/{v3}/decision", json={
            "decision": "cambios", "marcas": [{"x": 0.5, "y": 0.5, "texto": "Una más",
                                               "imagenId": next(v for v in (await _detalle(lider, tarea_id))["fases"][0]["versiones"] if v["id"] == v3)["imagenes"][0]["id"]}]})
        assert r.status_code == 200, r.text
        # Si la IA falla (acá, se niega), 'no-disponible' y queda anotado.
        api.respuestas.append(sim.mensaje([sim.texto("")], stop_reason="refusal", entrada=900, salida=10))
        r = await a1.post(control, files=solo_imagenes)
        # Sin la lista de lo que falta, la lista única va vacía (26/11/2026).
        assert r.status_code == 200 and r.json() == {
            "estado": "no-disponible", "cambios": [], "controlId": None, "inicial": False, "observaciones": [],
            "hallazgos": []}, r.text
        async with d.Sesion() as s:
            # Todo corre en una transacción: created_at es igual en todas; se
            # busca por descarte de los dos de antes.
            ultimo = (await s.execute(select(CalendarioControlPrevio).where(
                CalendarioControlPrevio.tarea_id == tarea_id,
                CalendarioControlPrevio.id.notin_([cuerpo["controlId"], segundo]),
            ))).scalar_one()
            assert ultimo.estado == "error" and "refusal" in ultimo.motivo and ultimo.input_tokens == 900
        # Sin clave, ni se le pregunta.
        monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "")
        r = await a1.post(control, files=solo_imagenes)
        assert r.status_code == 200 and r.json()["estado"] == "no-disponible", r.text
        assert len(api.pedidos) == 3
    correr(prueba)


def test_la_ia_tambien_controla_lo_pedido_solo_en_el_comentario(monkeypatch):
    """Ivan (20/11/2026): "me comenta la agencia que al momento de subir la
    entrega no les apareció la IA para las correcciones". Se habían pedido
    los cambios solo con texto (sin marcas): ahora cada renglón del
    comentario es un pedido que la IA controla antes de entregar. Y si la
    agencia entrega esa misma imagen, quien aprueba ve esos pedidos con lo
    mismo que vio ella (21/11/2026: antes no los veía)."""
    import json

    import ia_simulada as sim

    from app.core.config import settings
    from app.services import ia_cliente, revision_ia

    monkeypatch.setattr(settings, "IA_REVISION_ACTIVA", True)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-simulada")
    monkeypatch.setattr(settings, "IA_REVISION_POR_DIA", 10_000)
    en_segundo_plano = []

    async def espia(version_id, **kw):
        en_segundo_plano.append(version_id)

    monkeypatch.setattr(revision_ia, "revisar_version", espia)
    cuerpo = {"observaciones": [], "cambios_pedidos": [
        {"numero": 1, "veredicto": "falta", "nota": "Sigue diciendo $249."},
        {"numero": 2, "veredicto": "hecho", "nota": "El logo viejo ya no está."},
    ]}
    api = sim.ApiGrabada([sim.mensaje([sim.texto(json.dumps(cuerpo))], entrada=3_000, salida=300)])
    monkeypatch.setattr(ia_cliente, "cliente_anthropic", lambda: api.cliente())

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        imagenes = [("imagenes", ("i.jpg", _jpeg_de_verdad(400, 300, "white"), "image/jpeg")),
                    ("miniaturas", ("m.jpg", _jpeg_de_verdad(64, 48), "image/jpeg"))]
        v1 = f"ve-co1-{d.sufijo}"
        assert (await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": v1}, files=imagenes)).status_code == 201
        # Cambios pedidos solo con texto, como desde el tablero ("¿Qué hay que cambiar?").
        r = await lider.post(f"/calendario/versiones/{v1}/decision", json={
            "decision": "cambios", "comentario": "- Cambiar el precio a $199\n- Sacar el logo viejo"})
        assert r.status_code == 200, r.text

        r = await a1.post(f"/calendario/tareas/{tarea_id}/control-previo", files=[imagenes[0]])
        assert r.status_code == 200, r.text
        agencia = r.json()
        assert agencia["estado"] == "listo" and agencia["inicial"] is False
        assert [(c["numero"], c["texto"], c["veredicto"]) for c in agencia["cambios"]] == [
            (1, "Cambiar el precio a $199", "falta"), (2, "Sacar el logo viejo", "hecho"),
        ]
        texto = api.pedidos[0]["messages"][0]["content"][-1]["text"]
        assert "pedida en el comentario" in texto and "Cambiar el precio a $199" in texto

        # Entrega esa misma imagen: la revisión sale del control, y quien
        # aprueba ve los mismos pedidos con lo que vio la agencia. No son del
        # pedido inicial (`inicial` en False: cambia el título) ni marcas.
        v2 = f"ve-co2-{d.sufijo}"
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": v2}, files=imagenes)
        assert r.status_code == 201, r.text
        assert en_segundo_plano == [v1] and len(api.pedidos) == 1
        r = await lider.get(f"/calendario/versiones/{v2}/revision-ia")
        assert r.status_code == 200, r.text
        assert r.json()["puntosPedidos"] == {"inicial": False, "puntos": agencia["cambios"]}
        assert r.json()["cambiosPedidos"] == []
    correr(prueba)


def test_lo_que_vio_la_agencia_lo_ve_quien_aprueba_y_en_cada_imagen(monkeypatch):
    """Ivan (21/11/2026), con su prueba de Publicis: "Los cambios que la IA
    reconoce en la ronda de revisión no son los mismos que reconoce en ronda
    uno (...) solo aparecen las cosas en la primera imagen y en la segunda no
    aparece nada. La IA debería revisar todos los archivos, no quedarse en uno
    solo". La primera entrega, con dos piezas: a la agencia el control le
    dice dos cosas, una por punto del pedido, y la IA ve el mismo problema en
    las dos imágenes. Entrega esas mismas: la revisión sale del control (sin
    otra llamada), y quien aprueba ve los mismos dos puntos con lo mismo que
    vio la agencia, y la observación en cada imagen, con su lugar en cada
    una."""
    import json

    import ia_simulada as sim

    from app.core.config import settings
    from app.services import ia_cliente, revision_ia

    monkeypatch.setattr(settings, "IA_REVISION_ACTIVA", True)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-simulada")
    monkeypatch.setattr(settings, "IA_REVISION_POR_DIA", 10_000)
    en_segundo_plano = []

    async def espia(version_id, **kw):
        en_segundo_plano.append(version_id)

    monkeypatch.setattr(revision_ia, "revisar_version", espia)
    boton = "El botón dice «Ver oferta»: el pedido dice «Ver ofertas»."
    cuerpo = {
        "observaciones": [
            {"tipo": "otro", "texto": boton, "gravedad": "importante", "imagen": 1, "x": 1400, "y": 300},
            {"tipo": "otro", "texto": boton, "gravedad": "importante", "imagen": 2, "x": 500, "y": 200},
        ],
        "cambios_pedidos": [
            {"numero": 1, "veredicto": "falta", "nota": "En las dos piezas el botón dice «Ver oferta»."},
            {"numero": 2, "veredicto": "falta", "nota": "No se ve ningún banner de menú: son un header y un checkout."},
        ],
    }
    api = sim.ApiGrabada([sim.mensaje([sim.pensamiento(), sim.texto(json.dumps(cuerpo))], entrada=6_000, salida=900)])
    monkeypatch.setattr(ia_cliente, "cliente_anthropic", lambda: api.cliente())

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider, opciones=["Header", "Checkout"],
                                           descripcion="En el banner menú quiero CTA ver más")
        mini = _jpeg_de_verdad(64, 48)
        dos = [("imagenes", ("a.jpg", _jpeg_de_verdad(1600, 347), "image/jpeg")),
               ("miniaturas", ("m.jpg", mini, "image/jpeg")),
               ("imagenes", ("b.jpg", _jpeg_de_verdad(1000, 400, "black"), "image/jpeg")),
               ("miniaturas", ("n.jpg", mini, "image/jpeg"))]

        r = await a1.post(f"/calendario/tareas/{tarea_id}/control-previo", files=[f for f in dos if f[0] == "imagenes"])
        assert r.status_code == 200, r.text
        agencia = r.json()
        assert agencia["estado"] == "listo" and agencia["inicial"] is True
        assert [(c["numero"], c["texto"], c["veredicto"]) for c in agencia["cambios"]] == [
            (1, "CTA: Ver ofertas", "falta"), (2, "En el banner menú quiero CTA ver más", "falta")]
        # Las dos imágenes van a la IA, cada una con su número, y las
        # instrucciones le piden mirarlas todas.
        pedido = api.pedidos[0]
        textos = [b["text"] for b in pedido["messages"][0]["content"] if b["type"] == "text"]
        assert textos[:2] == ["Imagen 1 de 2 (1600 × 347 px):", "Imagen 2 de 2 (1000 × 400 px):"]
        assert "No te quedes en la primera." in pedido["system"]

        v1 = f"ve-iv1-{d.sufijo}"
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": v1}, files=dos)
        assert r.status_code == 201, r.text
        assert en_segundo_plano == [] and len(api.pedidos) == 1
        r = await lider.get(f"/calendario/versiones/{v1}/revision-ia")
        assert r.status_code == 200, r.text
        revision = r.json()
        assert revision["estado"] == "lista"
        assert revision["puntosPedidos"] == {"inicial": True, "puntos": agencia["cambios"]}
        assert revision["cambiosPedidos"] == []
        ids = [i["id"] for i in (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["imagenes"]]
        assert [(o["texto"], o["imagenId"], o["x"], o["y"]) for o in revision["observaciones"]] == [
            (boton, ids[0], 0.875, 0.865), (boton, ids[1], 0.5, 0.5)]
        assert (await a1.get(f"/calendario/versiones/{v1}/revision-ia")).status_code == 403
    correr(prueba)


def test_en_la_primera_entrega_la_ia_controla_el_pedido_inicial(monkeypatch):
    """Ivan (21/11/2026): "No lo hace en la primera entrega, eso está mal. La
    primera entrega debería compararse contra lo pedido inicialmente". Con la
    base de verdad y la IA simulada (la del servidor de prueba: el punto 1
    hecho, el 2 falta, el resto dudoso): antes de mandar la primera ronda, la
    agencia ve punto por punto lo que dice la tarjeta; si entrega esas mismas
    imágenes, la revisión del aprobador sale de ahí sin otra llamada, y quien
    aprueba ve los mismos puntos, con lo mismo que vio la agencia (desde la
    prueba de Ivan del 21/11/2026; antes no los veía, no son marcas). La fase
    que se abre devolviendo la pieza aprobada controla primero lo que se
    pidió cambiar. Con el pedido vacío, hasta el 24/11/2026 era 'sin-pedido'
    y la IA ni se enteraba; ahora mira igual la pieza y a la agencia le
    vuelve lo que encontró, lo mismo que vería quien aprueba.

    Sin ruido (21/11/2026, más tarde): lo tildado con sus medidas no es un
    punto (lo controla la plataforma), un «Gracias!» tampoco, y un plazo
    («Para el viernes», que la IA simulada contesta "no_aplica") queda
    guardado pero no le llega a la agencia."""
    import ia_simulada as sim

    from app.core.config import settings
    from app.models.revision_ia import CalendarioControlPrevio
    from app.services import ia_cliente, revision_ia

    monkeypatch.setattr(settings, "IA_REVISION_ACTIVA", True)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-simulada")
    monkeypatch.setattr(settings, "IA_REVISION_POR_DIA", 10_000)
    en_segundo_plano = []

    async def espia(version_id, **kw):
        en_segundo_plano.append(version_id)

    monkeypatch.setattr(revision_ia, "revisar_version", espia)
    simulador, pedidos = sim.SimuladorDeDonTino(), []

    def responder(cuerpo):
        pedidos.append(cuerpo)
        return simulador(cuerpo)

    monkeypatch.setattr(ia_cliente, "cliente_anthropic", lambda: sim.cliente_con(responder))

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        # Una tarjeta del tablero: lo tildado con sus medidas, el CTA y la descripción.
        tarea_id, _ = await _pedir_banners(d, d.lider, opciones=["Header", "Checkout"],
                                           descripcion="Que se vea bien el logo.\n- Fondo rojo\nPara el viernes\nGracias!")
        imagenes = [("imagenes", ("i.jpg", _jpeg_de_verdad(1600, 347), "image/jpeg")),
                    ("miniaturas", ("m.jpg", _jpeg_de_verdad(64, 14), "image/jpeg"))]
        solo = [imagenes[0]]
        control = f"/calendario/tareas/{tarea_id}/control-previo"
        v1 = f"ve-pi1-{d.sufijo}"
        cabecera = "Banners: Header (web 1920×416 · mobile 640×260), Checkout (web 412×157)"

        # Antes de mandar la primera ronda: punto por punto, lo que dice la
        # tarjeta, sin lo tildado (lo controla la plataforma), sin el
        # «Gracias!» y sin el plazo, que la IA dijo que no aplica.
        r = await a1.post(control, files=solo)
        assert r.status_code == 200, r.text
        cuerpo = r.json()
        assert cuerpo["estado"] == "listo" and cuerpo["inicial"] is True and cuerpo["controlId"]
        assert [(c["numero"], c["texto"], c["veredicto"]) for c in cuerpo["cambios"]] == [
            (1, "CTA: Ver ofertas", "hecho"), (2, "Que se vea bien el logo.", "falta"), (3, "Fondo rojo", "dudoso"),
        ]
        assert cuerpo["cambios"][1]["nota"] == "No se ve en la pieza."
        # Y lo que encontró en la pieza (24/11/2026): la de ortografía, que
        # antes veía solo el equipo.
        assert [(o["tipo"], o["texto"], o["imagen"]) for o in cuerpo["observaciones"]] == [
            ("ortografia", "Dice «OFERAT»: debería ser «OFERTA».", 1)]
        assert len(pedidos) == 1
        texto = pedidos[0]["messages"][0]["content"][-1]["text"]
        assert "Es la primera entrega" in texto and "- Punto 1: CTA: Ver ofertas" in texto and "- Marca" not in texto
        bloque = texto.split("<cambios_pedidos>", 1)[1]
        assert cabecera not in bloque and "Gracias" not in bloque and "- Punto 4: Para el viernes" in bloque

        # Entrega esas mismas: la revisión sale del control, sin otra llamada.
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": v1}, files=imagenes)
        assert r.status_code == 201, r.text
        assert en_segundo_plano == [] and len(pedidos) == 1
        r = await lider.get(f"/calendario/versiones/{v1}/revision-ia")
        assert r.status_code == 200, r.text
        revision = r.json()
        assert revision["estado"] == "lista" and [o["tipo"] for o in revision["observaciones"]] == ["ortografia"]
        # Quien aprueba ve lo mismo que vio la agencia: cada punto con su
        # veredicto y su nota, sin el que no aplica. Aparte de las marcas
        # (que en una primera ronda no hay).
        assert revision["cambiosPedidos"] == []
        assert revision["puntosPedidos"] == {"inicial": True, "puntos": cuerpo["cambios"]}
        assert (await a1.get(f"/calendario/versiones/{v1}/revision-ia")).status_code == 403
        async with d.Sesion() as s:
            # Quedan guardados con la revisión, también el que no aplica.
            assert [(c["marcaId"], c["veredicto"]) for c in (await s.get(CalendarioRevisionIA, v1)).cambios_pedidos] == [
                ("pedido-1", "hecho"), ("pedido-2", "falta"), ("pedido-3", "dudoso"), ("pedido-4", "no_aplica")]
            assert (await s.get(CalendarioControlPrevio, cuerpo["controlId"])).usado_en_version_id == v1
            # La revisión de siempre (si no se hubiera reusado) controla lo mismo.
            contexto, _ = await revision_ia.cargar_version(s, v1)
            assert contexto.ronda_anterior.inicial
            assert [m.texto for m in contexto.ronda_anterior.marcas] == [
                *(c["texto"] for c in cuerpo["cambios"]), "Para el viernes"]

        # Se aprueba y se devuelve con lo que hay que cambiar (17/11/2026): se
        # abre otra fase, y su primera entrega controla primero eso.
        assert (await _decidir(lider, v1, "aprobada")).status_code == 200
        r = await lider.post(f"/calendario/tareas/{tarea_id}/devolver",
                             json={"comentario": "- Fondo verde\n- Sacar el logo viejo"})
        assert r.status_code == 200, r.text
        r = await a1.post(control, files=solo)
        assert r.status_code == 200 and r.json()["estado"] == "listo" and r.json()["inicial"] is True, r.text
        assert [c["texto"] for c in r.json()["cambios"]][:3] == ["Fondo verde", "Sacar el logo viejo", "CTA: Ver ofertas"]
        assert len(pedidos) == 2

        # Con el pedido vacío no hay puntos que controlar, pero la IA mira
        # igual la pieza (24/11/2026): vuelve lo que encontró. El brief vacío
        # va a propósito: sin mandarlo, queda como está (H-054, 30/12/2026).
        otra, _ = await _pedir_banners(d, d.lider)
        r = await lider.put(f"/calendario/tareas/{otra}/entregas", json={
            "tipoPieza": "banner", "brief": {}, "aprobadores": [d.lider.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text
        r = await a1.post(f"/calendario/tareas/{otra}/control-previo", files=solo)
        assert r.status_code == 200, r.text
        sin_pedido = r.json()
        assert (sin_pedido["estado"], sin_pedido["cambios"], sin_pedido["inicial"]) == ("listo", [], False)
        assert sin_pedido["controlId"] and [o["tipo"] for o in sin_pedido["observaciones"]] == ["ortografia"]
        assert len(pedidos) == 3 and "<cambios_pedidos>" not in pedidos[2]["messages"][0]["content"][-1]["text"]
    correr(prueba)


def test_la_ia_mira_lo_que_llego_y_quien_aprueba_ve_una_sola_lista(monkeypatch):
    """Ivan (25-26/11/2026): "la revisión con IA hoy mira todo el pedido aunque
    llegó otra parte: tiene que mirar lo que llegó", y una sola forma de ver
    lo que hay para revisar. Con la base de verdad y la IA simulada:

    - el control previo acepta `faltan` (el mismo JSON que al entregar): a la
      IA le llega qué va y qué no, y a la agencia le vuelve todo junto en
      `hallazgos`;
    - si entrega esas imágenes con esa lista, la revisión sale del control;
      con otra lista, no (la huella lleva lo que falta);
    - quien aprueba ve la misma lista, con lo que dijo quien lo mandó y la
      imagen guardada;
    - después de «Avanzar», lo que llega es otra parte del pedido: ya no se
      controla el pedido inicial entero."""
    import ia_simulada as sim

    from app.core.config import settings
    from app.services import ia_cliente, revision_ia

    monkeypatch.setattr(settings, "IA_REVISION_ACTIVA", True)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-simulada")
    monkeypatch.setattr(settings, "IA_REVISION_POR_DIA", 10_000)
    en_segundo_plano = []

    async def espia(version_id, **kw):
        en_segundo_plano.append(version_id)

    monkeypatch.setattr(revision_ia, "revisar_version", espia)
    simulador, pedidos = sim.SimuladorDeDonTino(), []

    def responder(cuerpo):
        pedidos.append(cuerpo)
        return simulador(cuerpo)

    monkeypatch.setattr(ia_cliente, "cliente_anthropic", lambda: sim.cliente_con(responder))

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider, opciones=["Header", "Checkout"],
                                           descripcion="Que se vea bien el logo.")
        header = _jpeg_de_verdad(1600, 347)
        imagenes = [("imagenes", ("i.jpg", header, "image/jpeg")),
                    ("miniaturas", ("m.jpg", _jpeg_de_verdad(64, 14), "image/jpeg"))]
        control = f"/calendario/tareas/{tarea_id}/control-previo"
        faltan = json.dumps(["Header (mobile)", "Checkout"])
        v1, v2 = f"ve-ll1-{d.sufijo}", f"ve-ll2-{d.sufijo}"

        # La lista de lo que falta, con la forma de siempre (422 si no).
        r = await a1.post(control, data={"faltan": "{"}, files=[imagenes[0]])
        assert r.status_code == 422 and "forma esperada" in r.json()["detail"], r.text
        assert pedidos == []

        # Primero el header web: a la IA le llega qué va y qué no.
        r = await a1.post(control, data={"faltan": faltan}, files=[imagenes[0]])
        assert r.status_code == 200, r.text
        cuerpo = r.json()
        texto = pedidos[-1]["messages"][0]["content"][-1]["text"]
        assert "<este_envio>" in texto and "en este envío llegó: Header (web)." in texto
        assert "No llegó en este envío (va en otro, antes o después): Header (mobile), Checkout. No lo marques" in texto
        assert "Fase:" not in texto and "ronda" not in texto
        # A la agencia, todo junto: lo pedido, lo que no va y lo que encontró la IA.
        assert [(h["de"], h["nivel"], h["texto"]) for h in cuerpo["hallazgos"]] == [
            ("pedido", "bien", "CTA: Ver ofertas"), ("pedido", "corregir", "Que se vea bien el logo."),
            ("pieza", "revisar", "No están en este envío: Header (mobile) y Checkout."),
            ("ia", "corregir", "Dice «OFERAT»: debería ser «OFERTA»."),
        ]
        assert cuerpo["hallazgos"][-1]["imagen"] == 1 and cuerpo["hallazgos"][-1]["imagenId"] is None
        # Las claves de antes siguen, para la pantalla que todavía las lee.
        assert cuerpo["inicial"] is True and len(cuerpo["cambios"]) == 2 and len(cuerpo["observaciones"]) == 1

        # Entrega eso mismo, con el porqué: la revisión sale del control.
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", files=imagenes, data={
            "versionId": v1, "faltan": faltan, "porQueFaltan": "Primero el header, para aprobarlo"})
        assert r.status_code == 201, r.text
        assert en_segundo_plano == [] and len(pedidos) == 1
        r = await lider.get(f"/calendario/versiones/{v1}/revision-ia")
        assert r.status_code == 200, r.text
        revision = r.json()
        imagen_id = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["imagenes"][0]["id"]
        # Quien aprueba ve la misma lista, con la imagen guardada y el porqué.
        assert [(h["de"], h["nivel"], h["texto"]) for h in revision["hallazgos"]] == [
            (h["de"], h["nivel"], h["texto"]) for h in cuerpo["hallazgos"]]
        pieza, ia = revision["hallazgos"][2], revision["hallazgos"][3]
        assert pieza["nota"] == "Quien lo mandó dice: «Primero el header, para aprobarlo»"
        assert (ia["imagenId"], ia["imagen"], ia["observacionId"]) == (imagen_id, 1, revision["observaciones"][0]["id"])
        assert revision["puntosPedidos"]["inicial"] is True  # las claves de antes siguen
        # La agencia no ve la revisión de quien aprueba.
        assert (await a1.get(f"/calendario/versiones/{v1}/revision-ia")).status_code == 403

        # «Avanzar»: lo que llega después es otra parte (el checkout). Ya no
        # se controla el pedido inicial entero, y la IA sabe qué llega.
        assert (await _decidir(lider, v1, "avanzar")).status_code == 200
        checkout = _jpeg_de_verdad(412, 157)
        faltan_2 = json.dumps(["Header (web)", "Header (mobile)"])
        r = await a1.post(control, data={"faltan": faltan_2},
                          files=[("imagenes", ("c.jpg", checkout, "image/jpeg"))])
        assert r.status_code == 200 and r.json()["estado"] == "listo", r.text
        segundo = r.json()
        texto = pedidos[-1]["messages"][0]["content"][-1]["text"]
        assert "<cambios_pedidos>" not in texto and "en este envío llegó: Checkout." in texto
        assert segundo["inicial"] is False and segundo["cambios"] == []
        assert [h["de"] for h in segundo["hallazgos"]] == ["pieza", "ia"]
        # Entrega esa imagen con OTRA lista de lo que falta: el control no
        # sirve (miró otra cosa) y la revisión corre de nuevo.
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": v2, "faltan": "[]"},
                          files=[("imagenes", ("c.jpg", checkout, "image/jpeg")),
                                 ("miniaturas", ("m.jpg", _jpeg_de_verdad(64, 24), "image/jpeg"))])
        assert r.status_code == 201, r.text
        assert en_segundo_plano == [v2]
    correr(prueba)


def test_el_control_de_una_pantalla_de_antes_se_reusa_igual(monkeypatch):
    """Front y servidor se publican por separado: una pantalla de antes del
    26/11/2026 (o una pestaña que quedó abierta) no manda lo que falta al
    control previo, pero sí al entregar. Ese control es el de siempre: se
    reusa igual, en vez de pagarle otra vez a la IA y dejar esperando a
    quien aprueba."""
    import ia_simulada as sim

    from app.core.config import settings
    from app.services import ia_cliente, revision_ia

    monkeypatch.setattr(settings, "IA_REVISION_ACTIVA", True)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-simulada")
    monkeypatch.setattr(settings, "IA_REVISION_POR_DIA", 10_000)
    en_segundo_plano, pedidos = [], []

    async def espia(version_id, **kw):
        en_segundo_plano.append(version_id)

    monkeypatch.setattr(revision_ia, "revisar_version", espia)
    simulador = sim.SimuladorDeDonTino()

    def responder(cuerpo):
        pedidos.append(cuerpo)
        return simulador(cuerpo)

    monkeypatch.setattr(ia_cliente, "cliente_anthropic", lambda: sim.cliente_con(responder))

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider, opciones=["Header", "Checkout"])
        imagenes = [("imagenes", ("i.jpg", _jpeg_de_verdad(1600, 347), "image/jpeg")),
                    ("miniaturas", ("m.jpg", _jpeg_de_verdad(64, 14), "image/jpeg"))]
        r = await a1.post(f"/calendario/tareas/{tarea_id}/control-previo", files=[imagenes[0]])
        assert r.status_code == 200 and r.json()["estado"] == "listo", r.text
        assert "<este_envio>" not in pedidos[0]["messages"][0]["content"][-1]["text"]
        v1 = f"ve-pv-{d.sufijo}"
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", files=imagenes, data={
            "versionId": v1, "faltan": json.dumps(["Header (mobile)", "Checkout"])})
        assert r.status_code == 201, r.text
        # La revisión salió del control: ni otra llamada ni revisión en segundo plano.
        assert en_segundo_plano == [] and len(pedidos) == 1
        revision = (await lider.get(f"/calendario/versiones/{v1}/revision-ia")).json()
        assert revision["estado"] == "lista"
        # Y la lista única dice lo que no vino, que se guardó con la versión.
        assert [h["texto"] for h in revision["hallazgos"] if h["de"] == "pieza"] == [
            "No están en este envío: Header (mobile) y Checkout."]
    correr(prueba)


def test_la_ia_controla_solo_la_ronda_anterior_de_la_misma_fase(monkeypatch):
    """Revisión del 19/11/2026: lo que se pidió cuenta solo dentro de la misma
    fase. El Boceto vuelve con cambios y una marca, su ronda 2 se aprueba y
    arranca el Arte final: su ronda 1 no tiene nada que controlar (lo de antes
    es de otra fase), y su ronda 2 recibe lo que se pidió en su ronda 1, con
    sus miniaturas. Las marcas del Boceto no aparecen nunca."""
    from app.models.entregas import CalendarioMarca
    from app.services import revision_ia

    monkeypatch.setattr(revision_ia, "activa", lambda: False)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        # El pedido se vacía a propósito (`brief: {}`): sin mandarlo, queda
        # como está (H-054, 30/12/2026).
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "brief": {}, "aprobadores": [d.lider.id],
            "fases": [{"nombre": "Boceto"}, {"nombre": "Arte final"}]})
        assert r.status_code == 200, r.text
        b1, b2, f1, f2 = (f"ve-{n}-{d.sufijo}" for n in ("bo1", "bo2", "af1", "af2"))

        # Boceto: la ronda 1 vuelve con cambios y una marca; la 2 se aprueba.
        assert (await _entregar(a1, tarea_id, b1, imagenes=1)).status_code == 201
        imagen = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["imagenes"][0]["id"]
        r = await lider.post(f"/calendario/versiones/{b1}/decision", json={
            "decision": "cambios", "comentario": "Boceto: probemos otra foto",
            "marcas": [{"imagenId": imagen, "x": 0.5, "y": 0.5, "texto": "Boceto: otra foto de fondo"}]})
        assert r.status_code == 200, r.text
        assert (await _entregar(a1, tarea_id, b2, imagenes=1)).status_code == 201
        assert (await _decidir(lider, b2, "aprobada")).status_code == 200

        # Arte final, ronda 1: lo de antes es del Boceto, otra fase. Nada que
        # controlar: el pedido se vació al configurar las fases (con un
        # pedido cargado, sería el pedido inicial, 21/11/2026).
        assert (await _entregar(a1, tarea_id, f1, imagenes=1, color="black")).status_code == 201
        async with d.Sesion() as s:
            contexto, _ = await revision_ia.cargar_version(s, f1)
        assert (contexto.fase, contexto.ronda, contexto.ronda_anterior) == ("Arte final", 1, None)
        assert "Boceto:" not in revision_ia.texto_del_pedido(contexto)

        # Arte final, ronda 2: lo que se pidió en su ronda 1, con sus miniaturas.
        imagen = (await _detalle(lider, tarea_id))["fases"][1]["versiones"][0]["imagenes"][0]["id"]
        r = await lider.post(f"/calendario/versiones/{f1}/decision", json={
            "decision": "cambios", "comentario": "Arte final: falta el legal",
            "marcas": [{"imagenId": imagen, "x": 0.5, "y": 0.9, "texto": "Arte final: agregar el legal"}]})
        assert r.status_code == 200, r.text
        assert (await _entregar(a1, tarea_id, f2, imagenes=1, color="black")).status_code == 201
        async with d.Sesion() as s:
            contexto, _ = await revision_ia.cargar_version(s, f2)
            del_boceto = set((await s.execute(
                select(CalendarioMarca.id).where(CalendarioMarca.version_id.in_([b1, b2]))
            )).scalars())
            miniaturas = dict((await s.execute(
                select(CalendarioVersionImagen.version_id, CalendarioVersionImagen.miniatura)
                .where(CalendarioVersionImagen.version_id.in_([b1, f1]))
            )).all())
        antes = contexto.ronda_anterior
        assert (contexto.fase, contexto.ronda, antes.ronda) == ("Arte final", 2, 1)
        assert [m.texto for m in antes.marcas] == ["Arte final: agregar el legal"]
        assert antes.comentarios == ("Arte final: falta el legal",)
        assert len(del_boceto) == 1 and not del_boceto & {m.marca_id for m in antes.marcas}
        assert "Boceto:" not in revision_ia.texto_del_pedido(contexto)
        # Las miniaturas son las de su ronda 1, no las del Boceto.
        assert miniaturas[f1] != miniaturas[b1]
        assert [m.datos for m in antes.miniaturas] == [miniaturas[f1]]
    correr(prueba)


def test_un_solo_nivel_asignaciones_y_estado_de_las_tareas_comunes():
    async def prueba(d):
        lider, lucia = Cliente(d.http, d.lider), Cliente(d.http, d.lucia)
        madre = f"ta-madre-{d.sufijo}"
        r = await lucia.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": madre, "titulo": "Mailing de Ciberlunes", "asignadoA": d.aprob2.id})
        assert r.status_code == 201, r.text
        assert len(await _avisos(d, d.aprob2, madre)) == 1
        # 0090: una tarea = un pedido. Ya no hay subtareas: una tarea adentro
        # de otra se rechaza, también para quien lidera, y no se guarda nada.
        hija = f"ta-hija-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": hija, "parentId": madre, "titulo": "Textos", "asignadoA": d.lucia.id})
        assert r.status_code == 422 and "primer nivel" in r.json()["detail"]
        async with d.Sesion() as s:
            assert await s.get(CalendarioTarea, hija) is None
        # Va como otra tarea, al lado, con aviso a quien la hace.
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": hija, "titulo": "Textos", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text
        assert len(await _avisos(d, d.lucia, hija)) == 1
        # Reasignar y borrar sigue siendo de quien lidera.
        r = await lucia.patch(f"/calendario/tareas/{madre}", json={"asignadoA": d.lider.id})
        assert r.status_code == 403
        r = await lider.patch(f"/calendario/tareas/{madre}", json={"asignadoA": d.lider.id})
        assert r.status_code == 200, r.text
        # Quien tiene una tarea asignada mueve su estado; otra persona, no.
        r = await lucia.patch(f"/calendario/tareas/{hija}", json={"estado": "en-proceso"})
        assert r.status_code == 200, r.text
        assert await _estado(d, hija) == "en-proceso"
        r = await Cliente(d.http, d.aprob2).patch(f"/calendario/tareas/{hija}", json={"estado": "hecha"})
        assert r.status_code == 403
        assert (await d.http.delete(f"{API}/calendario/tareas/{madre}", headers=lucia.headers)).status_code == 403
        assert (await d.http.delete(f"{API}/calendario/tareas/{madre}", headers=lider.headers)).status_code == 200
        async with d.Sesion() as s:
            assert await s.get(CalendarioTarea, madre) is None
            assert await s.get(CalendarioTarea, hija) is not None  # la otra queda
    correr(prueba)


def test_cambiarle_el_nombre_y_ordenar_las_tareas_arrastrando():
    """Ivan (20/11/2026): "editar el título de una tarea ya creada y ordenar
    las tareas arrastrando". Lo hace quien gestiona las tareas; las que no
    se arrastraron no se mueven."""
    async def prueba(d):
        lider, lucia = Cliente(d.http, d.lider), Cliente(d.http, d.lucia)
        ids = [f"ta-ord{i}-{d.sufijo}" for i in range(3)]
        for i, tid in enumerate(ids):
            r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={"id": tid, "titulo": f"Tarea {i}"})
            assert r.status_code == 201, r.text
        otra = f"ta-ordh-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={"id": otra, "titulo": "Otra"})
        assert r.status_code == 201, r.text

        async def ordenes():
            async with d.Sesion() as s:
                filas = (await s.execute(
                    select(CalendarioTarea).where(CalendarioTarea.barra_id == d.ciber.id)
                    .order_by(CalendarioTarea.orden, CalendarioTarea.created_at, CalendarioTarea.id)
                )).scalars().all()
                return [t.id for t in filas if t.id in ids], {t.id: t.orden for t in filas}

        # Cambiarle el nombre.
        r = await lider.patch(f"/calendario/tareas/{ids[1]}", json={"titulo": "  Mailing final  "})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            assert (await s.get(CalendarioTarea, ids[1])).titulo == "Mailing final"
        assert (await lider.patch(f"/calendario/tareas/{ids[1]}", json={"titulo": "   "})).status_code == 422

        # Ordenar: la última pasa primera. La que no se arrastró no se mueve.
        _, antes = await ordenes()
        nuevo = [ids[2], ids[0], ids[1]]
        r = await lider.put(f"/calendario/barras/{d.ciber.id}/tareas/orden", json={"ids": nuevo})
        assert r.status_code == 200, r.text
        en_orden, despues = await ordenes()
        assert en_orden == nuevo
        assert despues[otra] == antes[otra]
        assert sorted(despues[i] for i in ids) == sorted(antes[i] for i in ids)

        # Quien no gestiona las tareas, no; ni una tarea de otra acción.
        assert (await lucia.put(f"/calendario/barras/{d.ciber.id}/tareas/orden", json={"ids": ids})).status_code == 403
        r = await lider.put(f"/calendario/barras/{d.ciber.id}/tareas/orden", json={"ids": [ids[0], "ta-no-existe"]})
        assert r.status_code == 404
        r = await lider.put(f"/calendario/barras/{d.ciber.id}/tareas/orden", json={"ids": [ids[0], ids[0]]})
        assert r.status_code == 422
        assert (await ordenes())[0] == nuevo
    correr(prueba)


def test_un_aviso_contado_desde_la_fecha_de_un_envio():
    """Ivan (20/11/2026): "que un aviso se pueda programar según la fecha de
    un envío, no solo según el arranque de la acción" (0084). Sale aunque la
    acción ya haya arrancado, se mueve con el envío y se va si se saca."""
    async def prueba(d):
        from app.services import calendario_avisos
        lucia = Cliente(d.http, d.lucia)
        hoy, accion = d.hoy, d.ahora  # arranca hoy
        mail = f"pz-mail-{d.sufijo}"
        r = await lucia.post(f"/calendario/barras/{accion.id}/piezas", json={
            "id": mail, "area": "email", "formato": "Mailing digital", "desde": (hoy + timedelta(days=3)).isoformat()})
        assert r.status_code == 201, r.text
        web = f"pz-web-{d.sufijo}"
        assert (await lucia.post(f"/calendario/barras/{accion.id}/piezas", json={
            "id": web, "area": "web-home", "formato": "Banner"})).status_code == 201

        # Solo desde un envío de la misma acción.
        base = {"diasAntes": 2, "destinatarios": [d.lucia.id]}
        r = await lucia.post(f"/calendario/barras/{accion.id}/avisos", json={**base, "id": f"av-w-{d.sufijo}", "piezaId": web})
        assert r.status_code == 422
        r = await lucia.post(f"/calendario/barras/{d.ciber.id}/avisos", json={**base, "id": f"av-o-{d.sufijo}", "piezaId": mail})
        assert r.status_code == 404

        aviso = f"av-mail-{d.sufijo}"
        r = await lucia.post(f"/calendario/barras/{accion.id}/avisos", json={**base, "id": aviso, "piezaId": mail})
        assert r.status_code == 201, r.text
        assert r.json()["enviadosAhora"] == 0  # el envío sale en 3 días: todavía no
        datos = (await lucia.get("/calendario/datos", params={"mundo": MUNDO})).json()
        ficha = next(b for b in datos["barras"] if b["id"] == accion.id)
        assert next(a for a in ficha["avisos"] if a["id"] == aviso)["piezaId"] == mail

        async def mensajes():
            async with d.Sesion() as s:
                return [n.mensaje for n in (await s.execute(select(Notificacion).where(
                    Notificacion.user_id == d.lucia.id, Notificacion.origen_ref == f"{accion.id}:{aviso}",
                ))).scalars()]

        # Mañana la acción ya arrancó, pero faltan 2 días para el mailing: sale.
        async with d.Sesion() as s:
            await calendario_avisos.revisar_avisos(s, hoy=hoy + timedelta(days=1), barra_id=accion.id)
        assert await mensajes() == [
            f"{accion.nombre} · Mailing digital (Email) sale en 2 días, el {(hoy + timedelta(days=3)).strftime('%d/%m')}."
            " Aviso configurado por Lucia Equipo."
        ]

        # Sacar el envío se lleva el aviso.
        assert (await d.http.delete(f"{API}/calendario/piezas/{mail}", headers=lucia.headers)).status_code == 200
        async with d.Sesion() as s:
            assert await s.get(CalendarioAviso, aviso) is None
    correr(prueba)


def test_se_pide_redes_sociales_en_una_tarea_y_el_nombre_se_puede_cambiar():
    async def prueba(d):
        lucia = Cliente(d.http, d.lucia)
        catalogo = (await lucia.get("/calendario/tipos-de-tarea")).json()
        redes = next(t for t in catalogo if t["clave"] == "redes")
        assert [o["nombre"] for o in redes["opciones"]] == ["1:1", "4:5", "9:16", "16:9"]
        pieza = f"ta-rrss-p-{d.sufijo}"
        r = await lucia.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": pieza, "tipo": "redes", "opciones": ["9:16", "1:1"],
            "para": "tienda", "asignadoA": d.aprob2.id})
        assert r.status_code == 201, r.text
        assert r.json()["titulo"] == f"{d.ciber.nombre} - Redes sociales: 1:1 y 9:16"
        async with d.Sesion() as s:
            t = await s.get(CalendarioTarea, pieza)
            assert t.parent_id is None and t.opciones == ["1:1", "9:16"]
            assert (await s.get(CalendarioEntrega, pieza)).tipo_pieza == "redes"
        r = await lucia.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-rrss-x-{d.sufijo}", "tipo": "redes", "opciones": ["3:2"]})
        assert r.status_code == 422
        # 0090: el nombre se arma solo, pero si se escribió otro al crearla, va ese.
        r = await lucia.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-rrss-n-{d.sufijo}", "titulo": "  Reels del Ciber  ", "tipo": "redes", "opciones": ["9:16"],
            "para": "tienda", "asignadoA": d.aprob2.id})
        assert r.status_code == 201 and r.json()["titulo"] == "Reels del Ciber"
    correr(prueba)


def test_se_pide_una_push_con_titulo_link_y_fecha_y_hora():
    async def prueba(d):
        lucia = Cliente(d.http, d.lucia)
        catalogo = (await lucia.get("/calendario/tipos-de-tarea")).json()
        push = next(t for t in catalogo if t["clave"] == "push")
        assert [(c["clave"], c["tipo"]) for c in push["campos"]] == [
            ("titulo", "texto"), ("link", "link"), ("envio", "fechaHora")]
        pieza = f"ta-push-{d.sufijo}"
        r = await lucia.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": pieza, "tipo": "push", "para": "tienda", "asignadoA": d.aprob2.id,
            "descripcion": "Hasta 50% en tecnología, solo hoy",
            "detalles": {"titulo": "Llegó el Ciberlunes", "link": "https://www.tiendainglesa.com.uy/ciber",
                         "envio": "2026-11-20T18:30"}})
        assert r.status_code == 201, r.text
        async with d.Sesion() as s:
            t = await s.get(CalendarioTarea, pieza)
            assert t.detalles == {"titulo": "Llegó el Ciberlunes", "link": "https://www.tiendainglesa.com.uy/ciber",
                                  "envio": "2026-11-20T18:30"}
        det = (await lucia.get(f"/calendario/tareas/{pieza}/entregas")).json()
        assert "Fecha y hora de envío: 20/11/2026 18:30" in det["tarea"]["pedido"]
        r = await lucia.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-push-x-{d.sufijo}", "tipo": "push", "detalles": {"link": "tiendainglesa.com.uy"}})
        assert r.status_code == 422
    correr(prueba)


def test_la_tarjeta_abierta_se_entera_de_los_cambios():
    """Ivan (20/11/2026): "si se completa una tarea o una entrega y tengo
    abierta la tarjeta, su estado no se actualiza solo". La tarjeta pregunta
    con su huella: si no cambió nada, una línea; si cambió, todo de nuevo."""
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        pieza, _ = await _pedir_banners(d, d.lider)
        r = await lider.put(f"/calendario/tareas/{pieza}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.lider.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text

        async def huella_y_cambio(h):
            r = await lider.get(f"/calendario/tareas/{pieza}/entregas", params={"huella": h})
            assert r.status_code == 200, r.text
            return r.json()["huella"], not r.json().get("sinCambios", False)

        h0 = (await lider.get(f"/calendario/tareas/{pieza}/entregas")).json()["huella"]
        assert await huella_y_cambio(h0) == (h0, False)
        # Sin cambios, la respuesta es solo eso.
        r = await lider.get(f"/calendario/tareas/{pieza}/entregas", params={"huella": h0})
        assert set(r.json()) == {"huella", "sinCambios"}

        # Un comentario la cambia.
        assert (await lider.post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": f"co-h-{d.sufijo}", "texto": "¿Va con precio?"})).status_code == 201
        h1, cambio = await huella_y_cambio(h0)
        assert cambio and h1 != h0

        # Entrega la agencia: cambia; y la respuesta trae la tarjeta entera.
        a1 = Cliente(d.http, d.a1)
        assert (await _entregar_link(a1, pieza, f"ve-h1-{d.sufijo}")).status_code == 201
        r = await lider.get(f"/calendario/tareas/{pieza}/entregas", params={"huella": h1})
        assert r.json()["huella"] != h1 and r.json()["columna"] == "esperando"
        h2 = r.json()["huella"]

        # Se aprueba: cambia otra vez.
        r = await lider.post(f"/calendario/versiones/ve-h1-{d.sufijo}/decision", json={"decision": "aprobada"})
        assert r.status_code == 200, r.text
        h3, cambio = await huella_y_cambio(h2)
        assert cambio and h3 != h2

        # Completar la tarea a mano (quien lidera) también.
        assert (await lider.patch(f"/calendario/tareas/{pieza}", json={"estado": "en-proceso"})).status_code == 200
        _, cambio = await huella_y_cambio(h3)
        assert cambio
    correr(prueba)


def test_los_tres_tableros_y_los_comentarios_de_la_tarjeta():
    """Publicis, Another Monday y Diseñadores (17/11/2026): la pieza va a uno
    de los tres aunque todavía no tenga cuentas; cuando se crean, la ven solo
    ellas; y en la tarjeta se conversa con comentarios, como en Trello."""
    async def prueba(d):
        lucia = Cliente(d.http, d.lucia)
        r = await lucia.get("/calendario/tableros", params={"mundo": MUNDO})
        assert r.status_code == 200, r.text
        # Los tres primero; después, las demás agencias con cuentas (desde el
        # 26/11/2026: test_pedirle_a_cualquier_agencia.py).
        assert [t["nombre"] for t in r.json()][:3] == ["Publicis", "Another Monday", "Diseñadores"]

        # La tarea para Publicis, con su responsable de Tienda (0090: en la
        # misma tarea, ya no en una tarea de afuera). Aprob2 la lleva.
        pieza = f"ta-tab-p-{d.sufijo}"
        r = await lucia.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": pieza, "tipo": "banners", "opciones": ["Header"],
            "para": "agencia", "agencia": "  publicis ", "responsable": d.aprob2.id})
        assert r.status_code == 201, r.text
        assert r.json()["para"] == "agencia" and r.json()["agencia"] == "Publicis"
        assert r.json()["responsable"] == d.aprob2.id
        async with d.Sesion() as s:
            t = await s.get(CalendarioTarea, pieza)
            assert t.asignado_a_id is None and t.parent_id is None and t.responsable_id == d.aprob2.id
        # Al responsable le llega que la lleva, diciendo quién la hace.
        assert any("te dejó de responsable" in n.mensaje and "la hace Publicis" in n.mensaje
                   for n in await _avisos(d, d.aprob2, pieza))

        # Llega Publicis: sus cuentas ven la tarjeta; otra agencia, no.
        p1 = await _persona(d, "Pedro Publicis", externo=True, empresa="Publicis")
        p2 = await _persona(d, "Paula Publicis", externo=True, empresa="PUBLICIS")
        c1 = Cliente(d.http, p1)
        assert (await c1.get(f"/calendario/tareas/{pieza}/entregas")).status_code == 200
        assert await _tarjeta(c1, pieza) is not None
        assert (await Cliente(d.http, d.a1).get(f"/calendario/tareas/{pieza}/entregas")).status_code == 404
        r = await c1.get("/calendario/tableros", params={"mundo": MUNDO})
        assert r.json() == [{"nombre": "Publicis", "cuentas": 2}]

        # Comenta Publicis: le llega a quien la pidió y a quien la lleva por
        # Tienda, no a quien comentó.
        r = await c1.post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": f"co-1-{d.sufijo}", "texto": "  ¿El header lleva el precio? "})
        assert r.status_code == 201, r.text
        assert r.json()["comentario"]["texto"] == "¿El header lleva el precio?"
        assert any("comentó en" in n.mensaje for n in await _avisos(d, d.lucia, pieza))
        assert any("comentó en" in n.mensaje for n in await _avisos(d, d.aprob2, pieza))
        assert not any("comentó en" in n.mensaje for n in await _avisos(d, p1, pieza))
        # Responde Tienda: le llega a todo el tablero de Publicis.
        r = await lucia.post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": f"co-2-{d.sufijo}", "texto": "Sí: 2x1 en tecnología"})
        assert r.status_code == 201, r.text
        for cuenta in (p1, p2):
            assert any("Lucia Equipo comentó" in n.mensaje for n in await _avisos(d, cuenta, pieza))
        # Repetir el mismo id no duplica (un reintento).
        r = await lucia.post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": f"co-2-{d.sufijo}", "texto": "Sí: 2x1 en tecnología"})
        assert r.status_code == 201 and r.json()["avisados"] == 0

        # El detalle trae la conversación en orden, con quién escribió.
        det = (await c1.get(f"/calendario/tareas/{pieza}/entregas")).json()
        assert [c["texto"] for c in det["comentarios"]] == ["¿El header lleva el precio?", "Sí: 2x1 en tecnología"]
        assert det["comentarios"][0]["mio"] is True and det["comentarios"][1]["mio"] is False
        assert det["comentarios"][0]["autorNombre"] == "Pedro Publicis"

        # Otra agencia no comenta, y un comentario vacío no se guarda.
        r = await Cliente(d.http, d.a1).post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": f"co-3-{d.sufijo}", "texto": "hola"})
        assert r.status_code == 404
        r = await lucia.post(f"/calendario/tareas/{pieza}/comentarios", json={"id": f"co-4-{d.sufijo}", "texto": "   "})
        assert r.status_code == 422

        # Diseñadores y Another Monday también valen sin cuentas; otra agencia sin cuentas, no.
        for tablero in ("Diseñadores", "another monday"):
            r = await lucia.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
                "id": f"ta-tab-{tablero[:3]}-{d.sufijo}", "tipo": "push", "para": "agencia", "agencia": tablero})
            assert r.status_code == 201, r.text
        r = await lucia.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-tab-x-{d.sufijo}", "tipo": "push", "para": "agencia", "agencia": "Otra Agencia SA"})
        assert r.status_code == 422
    correr(prueba)


def test_la_agencia_se_elige_y_se_compara_sin_tildes_ni_mayusculas():
    """Ivan (19/11/2026): "¿no debería ser una selección?". La empresa de una
    cuenta externa se escribía a mano, y una cuenta con «Disenadores» (sin ñ)
    no veía las tarjetas de Diseñadores (una agencia externa, como Publicis).
    Ahora se elige de una lista, lo que se guarda queda como ya está escrito,
    y lo que ya estaba guardado se compara sin tildes ni mayúsculas, sin tocar
    los datos."""
    async def prueba(d):
        lider, promo = Cliente(d.http, d.lider), Cliente(d.http, d.promo)
        pieza = f"ta-dis-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ahora.id}/tareas", json={
            "id": pieza, "tipo": "push", "para": "agencia", "agencia": "disenadores "})
        assert r.status_code == 201, r.text
        assert r.json()["agencia"] == "Diseñadores"

        # Una cuenta guardada antes a mano, sin ñ y en mayúsculas: ve su
        # tarjeta, la abre, ve su tablero y le llega lo nuevo.
        vieja = await _persona(d, "Vieja Cuenta", externo=True, empresa="DISENADORES")
        c = Cliente(d.http, vieja)
        assert await _tarjeta(c, pieza) is not None
        assert (await c.get(f"/calendario/tareas/{pieza}/entregas")).status_code == 200
        assert (await c.get("/calendario/tableros", params={"mundo": MUNDO})).json() == [
            {"nombre": "Diseñadores", "cuentas": 1}]
        otra = f"ta-dis2-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ahora.id}/tareas", json={
            "id": otra, "tipo": "push", "para": "agencia", "agencia": "Diseñadores"})
        assert r.status_code == 201, r.text
        assert len(await _avisos(d, vieja, otra)) == 1

        # La lista del panel: cada agencia una vez, los tres tableros primero.
        r = await promo.get("/admin/agencias")
        assert r.status_code == 200, r.text
        lista = r.json()
        assert lista[:3] == ["Publicis", "Another Monday", "Diseñadores"] and "DISENADORES" not in lista
        assert lista.count(f"Agencia Pampa {d.sufijo}") == 1
        assert (await Cliente(d.http, d.lucia).get("/admin/agencias")).status_code == 403

        # Al crear una cuenta, una agencia que ya existe queda como ya está; una nueva, como se escribió.
        for escrita, guardada in (("  diseñadores", "Diseñadores"),
                                  (f"AGENCIA  PAMPA {d.sufijo}", f"Agencia Pampa {d.sufijo}"),
                                  (f"  Estudio   Nuevo {d.sufijo} ", f"Estudio Nuevo {d.sufijo}")):
            r = await promo.post("/admin/users", json={
                "email": f"n{uuid.uuid4().hex[:6]}.{d.sufijo}@agencia-prueba.uy", "full_name": "Cuenta Nueva",
                "password": "Clave-segura-123", "es_externo": True, "empresa": escrita})
            assert r.status_code == 201, r.text
            assert r.json()["empresa"] == guardada
        # Al editarla, igual: la vieja pasa a escribirse como el tablero y sigue viendo su tarjeta.
        r = await promo.patch(f"/admin/users/{vieja.id}/externo", json={"es_externo": True, "empresa": "disenadores"})
        assert r.status_code == 200, r.text
        assert r.json()["empresa"] == "Diseñadores"
        assert await _tarjeta(c, pieza) is not None
        # A la única cuenta de una agencia se le puede corregir cómo se escribe.
        r = await promo.patch(f"/admin/users/{d.b1.id}/externo", json={
            "es_externo": True, "empresa": f"Estudio Súr {d.sufijo}"})
        assert r.status_code == 200 and r.json()["empresa"] == f"Estudio Súr {d.sufijo}"
    correr(prueba)


def test_la_lista_de_agencias_para_editar_una_cuenta_no_la_cuenta_a_ella():
    """Revisión del 19/11/2026: al corregir cómo se escribe la única cuenta de
    una agencia que no es un tablero, el panel decía «Ya existe: se guarda
    como «Estudio Sur»» y el servidor guardaba lo nuevo (no la cuenta a ella
    misma). La lista para editarla, GET /admin/agencias?menos=<id>, tampoco:
    da lo mismo que usa el servidor al guardar."""
    async def prueba(d):
        promo = Cliente(d.http, d.promo)
        sur, pampa = f"Estudio Sur {d.sufijo}", f"Agencia Pampa {d.sufijo}"
        completa = (await promo.get("/admin/agencias")).json()
        assert sur in completa and pampa in completa

        # Bruno es la única cuenta de Estudio Sur: sin él, no existe.
        r = await promo.get("/admin/agencias", params={"menos": d.b1.id})
        assert r.status_code == 200, r.text
        sin_bruno = r.json()
        assert sur not in sin_bruno and pampa in sin_bruno
        assert sin_bruno[:3] == ["Publicis", "Another Monday", "Diseñadores"]
        # Y el servidor guarda lo que se escribe, como dice esa lista.
        r = await promo.patch(f"/admin/users/{d.b1.id}/externo", json={
            "es_externo": True, "empresa": f"estudio súr {d.sufijo}"})
        assert r.status_code == 200 and r.json()["empresa"] == f"estudio súr {d.sufijo}"

        # Pampa tiene dos: sin una de ellas, sigue estando (como la escribió
        # la otra, «agencia  pampa», sin los espacios de más).
        assert f"agencia pampa {d.sufijo}" in (await promo.get("/admin/agencias", params={"menos": d.a1.id})).json()
        assert pampa in (await promo.get("/admin/agencias", params={"menos": d.a2.id})).json()
        # La única cuenta de un tablero: el tablero está siempre.
        fer = await _persona(d, "Fer Disenia", externo=True, empresa="Diseñadores")
        assert "Diseñadores" in (await promo.get("/admin/agencias", params={"menos": fer.id})).json()
        # Quien no administra, tampoco con `menos`; y un `menos` que no es un número no entra.
        assert (await Cliente(d.http, d.lucia).get("/admin/agencias", params={"menos": d.b1.id})).status_code == 403
        assert (await promo.get("/admin/agencias", params={"menos": "x"})).status_code == 422
    correr(prueba)


def test_la_empresa_se_compara_igual_en_la_base_que_en_python():
    """La base (`empresa_en_sql`) y Python (`clave_de_empresa`) tienen que dar
    exactamente lo mismo: si no, el tablero de una agencia y su campanita
    (que buscan en la base) no coincidirían con lo que se decide en Python."""
    from sqlalchemy import literal

    from app.core import externos

    async def prueba(d):
        async with d.Sesion() as s:
            for texto in ("Diseñadores", "  DISEÑADORES  ", "Another\tMonday", "Ñandú   Estudio", "Publicis",
                          "ÁÉÍÓÚ áéíóú Üü Çç Ãã", "agencia  pampa"):
                en_la_base = (await s.execute(select(externos.empresa_en_sql(literal(texto))))).scalar_one()
                assert en_la_base == externos.clave_de_empresa(texto), texto
    correr(prueba)


def test_el_responsable_de_una_tarea_de_tienda_es_alguien_de_tienda():
    """19/11/2026: en «Responsable de Tienda Inglesa» aparecían las cuentas de
    las agencias («Fer (Diseñadores)»), y elegir una convertía la tarea
    interna en una pieza de la agencia, con su tarjeta. Ahora el servidor lo
    rechaza con un mensaje claro y la tarea queda como estaba."""
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        fer = await _persona(d, "Fer Disenia", externo=True, empresa="Diseñadores")
        tarea_id = f"ta-r-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": tarea_id, "titulo": "Brief del Ciberlunes", "asignadoA": fer.id})
        assert r.status_code == 422
        assert r.json()["detail"].startswith("Fer Disenia es de Diseñadores, una agencia externa:")
        async with d.Sesion() as s:
            assert await s.get(CalendarioTarea, tarea_id) is None

        # Con alguien de Tienda, sí; y después pasársela a la agencia, no.
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": tarea_id, "titulo": "Brief del Ciberlunes", "asignadoA": d.aprob2.id})
        assert r.status_code == 201, r.text
        r = await lider.patch(f"/calendario/tareas/{tarea_id}", json={"asignadoA": fer.id})
        assert r.status_code == 422 and "agencia externa" in r.json()["detail"]
        async with d.Sesion() as s:
            t = await s.get(CalendarioTarea, tarea_id)
            assert (t.para, t.agencia, t.asignado_a_id) == ("tienda", None, d.aprob2.id)
            assert await s.get(CalendarioEntrega, tarea_id) is None
        assert await _avisos(d, fer, tarea_id) == []

        # Lo de una agencia de afuera lo carga alguien de Tienda: tampoco.
        fuera = f"ta-rf-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": fuera, "tipo": "mailing", "opciones": ["Físico (impreso)"], "detalles": {"paginas": 16},
            "para": "fuera", "agencia": "Estudio Afuera", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text
        r = await lider.patch(f"/calendario/tareas/{fuera}", json={"asignadoA": fer.id})
        assert r.status_code == 422
        async with d.Sesion() as s:
            t = await s.get(CalendarioTarea, fuera)
            assert (t.para, t.agencia, t.asignado_a_id) == ("fuera", "Estudio Afuera", d.lucia.id)

        # En una plantilla, lo mismo; y una vieja con alguien de la agencia
        # fijo crea esa tarea sin asignar (no una pieza de la agencia).
        r = await lider.put(f"/calendario/plantillas/pl-r-{d.sufijo}", json={
            "mundo": MUNDO, "nombre": "Mega", "tareas": [
                {"id": "t1", "titulo": "Brief", "ancla": "inicio", "dias": -3, "asignadoA": fer.id}]})
        assert r.status_code == 422 and "agencia externa" in r.json()["detail"]
        async with d.Sesion() as s:
            s.add(CalendarioPlantilla(id=f"pl-vieja-{d.sufijo}", mundo=MUNDO, nombre="Vieja", creado_por_id=d.lider.id,
                                      tareas=[{"id": "t1", "titulo": "Brief viejo", "asignadoA": fer.id},
                                              {"id": "t2", "titulo": "Push", "tipo": "push", "para": "agencia",
                                               "agencia": "disenadores"}]))
            await s.commit()
        ids = {"t1": f"ta-pv1-{d.sufijo}", "t2": f"ta-pv2-{d.sufijo}"}
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/plantilla", json={
            "plantillaId": f"pl-vieja-{d.sufijo}", "ids": ids})
        assert r.status_code == 201, r.text
        assert (r.json()["sinAsignar"], r.json()["tarjetas"]) == (1, 1)
        async with d.Sesion() as s:
            t1, t2 = await s.get(CalendarioTarea, ids["t1"]), await s.get(CalendarioTarea, ids["t2"])
            assert (t1.para, t1.agencia, t1.asignado_a_id) == ("tienda", None, None)
            # La pieza, con la agencia como ya está escrita.
            assert (t2.para, t2.agencia) == ("agencia", "Diseñadores")

        # Una pieza de su agencia sí puede quedar a nombre de alguien de ella.
        pieza = f"ta-rp-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": pieza, "tipo": "push", "para": "agencia", "agencia": "Diseñadores"})
        assert r.status_code == 201, r.text
        r = await lider.patch(f"/calendario/tareas/{pieza}", json={"asignadoA": fer.id})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            t = await s.get(CalendarioTarea, pieza)
            assert (t.para, t.agencia, t.asignado_a_id) == ("agencia", "Diseñadores", fer.id)
    correr(prueba)


def test_copiar_la_accion_no_le_deja_una_tarea_de_tienda_a_alguien_de_una_agencia():
    """Revisión del 19/11/2026: la tarea de Tienda la llevaba alguien que
    después pasó a ser de una agencia (Diseñadores, una agencia externa).
    Copiar la acción la hacía nacer a su nombre, con su aviso y su tarjeta,
    como si fuera una pieza de la agencia. Ahora la copia sale sin
    responsable, como al aplicar una plantilla, y la respuesta lo cuenta. La
    pieza de la agencia sí sigue a nombre de alguien de ella."""
    async def prueba(d):
        lider, promo = Cliente(d.http, d.lider), Cliente(d.http, d.promo)
        fer = await _persona(d, "Fer Disenia", externo=True, empresa="Diseñadores")
        ids = {"brief": f"ta-cb-{d.sufijo}", "pieza": f"ta-cp-{d.sufijo}", "fuera": f"ta-cf-{d.sufijo}",
               "agencia": f"ta-ca-{d.sufijo}"}
        for cuerpo in (
            {"id": ids["brief"], "titulo": "Brief del Ciberlunes", "asignadoA": d.aprob2.id},
            {"id": ids["pieza"], "tipo": "banners", "opciones": ["Header"], "para": "tienda", "asignadoA": d.aprob2.id},
            {"id": ids["fuera"], "tipo": "mailing", "opciones": ["Físico (impreso)"], "detalles": {"paginas": 16},
             "para": "fuera", "agencia": "Estudio Afuera", "asignadoA": d.aprob2.id},
            {"id": ids["agencia"], "tipo": "push", "para": "agencia", "agencia": "Diseñadores", "asignadoA": fer.id},
        ):
            r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json=cuerpo)
            assert r.status_code == 201, r.text
        # Quien las llevaba se pasa a Diseñadores.
        r = await promo.patch(f"/admin/users/{d.aprob2.id}/externo", json={"es_externo": True, "empresa": "Diseñadores"})
        assert r.status_code == 200, r.text

        copia = f"br-cx-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/copiar", json={
            "id": copia, "desde": (d.hoy + timedelta(days=20)).isoformat(), "nombre": f"Hot Sale {d.sufijo}"})
        assert r.status_code == 201, r.text
        assert r.json()["sinResponsable"] == 3
        async with d.Sesion() as s:
            copiadas = (await s.execute(select(CalendarioTarea).where(CalendarioTarea.barra_id == copia))).scalars().all()
        por_tipo = {(t.tipo, t.para): t for t in copiadas}
        assert len(por_tipo) == 4
        assert por_tipo[(None, "tienda")].asignado_a_id is None
        assert por_tipo[("banners", "tienda")].asignado_a_id is None and por_tipo[("banners", "tienda")].agencia is None
        assert por_tipo[("mailing", "fuera")].asignado_a_id is None
        assert por_tipo[("mailing", "fuera")].agencia == "Estudio Afuera"
        pieza_de_la_agencia = por_tipo[("push", "agencia")]
        assert (pieza_de_la_agencia.agencia, pieza_de_la_agencia.asignado_a_id) == ("Diseñadores", fer.id)
        # A la cuenta de la agencia no le llegó nada de lo de Tienda, ni lo ve en su tablero.
        de_tienda = [t.id for t in copiadas if t.para != "agencia"]
        for tarea_id in de_tienda:
            assert await _avisos(d, d.aprob2, tarea_id) == []
            assert await _tarjeta(Cliente(d.http, d.aprob2), tarea_id) is None
        # La de la agencia, sí: es suya (de Diseñadores).
        assert await _tarjeta(Cliente(d.http, d.aprob2), pieza_de_la_agencia.id) is not None
    correr(prueba)


def test_copiar_la_accion_saca_de_los_avisos_a_quien_ahora_es_de_una_agencia():
    """Revisión del 19/11/2026: los avisos son internos (al configurarlos no
    se puede elegir una cuenta externa), pero quien estaba en uno y después
    pasó a ser de una agencia (Diseñadores, una agencia externa) seguía
    abriendo el mundo y se copiaba en el aviso de la acción nueva. Ahora sale,
    y la respuesta lo cuenta con los demás que salen de los avisos. El aviso
    que se queda sin nadie no se copia."""
    async def prueba(d):
        lider, promo = Cliente(d.http, d.lider), Cliente(d.http, d.promo)
        for aviso_id, destinatarios in ((f"av-cx1-{d.sufijo}", [d.aprob2.id, d.lucia.id]),
                                        (f"av-cx2-{d.sufijo}", [d.aprob2.id])):
            r = await lider.post(f"/calendario/barras/{d.ciber.id}/avisos", json={
                "id": aviso_id, "diasAntes": 10, "destinatarios": destinatarios})
            assert r.status_code == 201, r.text
        # La persona de los avisos se pasa a Diseñadores: sigue abriendo el mundo.
        r = await promo.patch(f"/admin/users/{d.aprob2.id}/externo", json={"es_externo": True, "empresa": "Diseñadores"})
        assert r.status_code == 200, r.text

        copia = f"br-cav-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/copiar", json={
            "id": copia, "desde": (d.hoy + timedelta(days=20)).isoformat(), "nombre": f"Hot Sale {d.sufijo}"})
        assert r.status_code == 201, r.text
        assert (r.json()["destinatariosQuitados"], r.json()["avisosSinNadie"]) == (2, 1), r.json()
        assert r.json()["copiadas"]["avisos"] == 1
        async with d.Sesion() as s:
            avisos = (await s.execute(select(CalendarioAviso).where(CalendarioAviso.barra_id == copia))).scalars().all()
        assert [a.destinatarios for a in avisos] == [[d.lucia.id]]
        # Los de la acción original quedan como estaban: la copia no los toca.
        async with d.Sesion() as s:
            original = await s.get(CalendarioAviso, f"av-cx1-{d.sufijo}")
        assert original.destinatarios == [d.aprob2.id, d.lucia.id]
    correr(prueba)


# ---------------------------------------------------------------------------
# Mi agenda (0074): el calendario de cada persona, solo para ella
# ---------------------------------------------------------------------------

_ICS_UNO = b"""BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:uno@prueba
DTSTART;TZID=America/Montevideo:%(dia)sT100000
DTEND;TZID=America/Montevideo:%(dia)sT103000
SUMMARY:Daily de marketing
END:VEVENT
END:VCALENDAR
"""


def _ics(d, titulo="Daily de marketing"):
    return (_ICS_UNO % {b"dia": d.hoy.strftime("%Y%m%d").encode()}).replace(b"Daily de marketing", titulo.encode())


def test_mi_agenda_se_conecta_se_ve_y_es_solo_de_su_duenio(monkeypatch):
    from app.core.security import decrypt_token
    from app.models.agenda import AgendaExterna
    from app.services import agenda_externa

    pedidos: list[str] = []
    respuesta = {"datos": b""}

    async def bajar(url):
        pedidos.append(url)
        if isinstance(respuesta["datos"], Exception):
            raise respuesta["datos"]
        return respuesta["datos"]

    monkeypatch.setattr(agenda_externa, "bajar", bajar)

    async def prueba(d):
        respuesta["datos"] = _ics(d)
        lucia, lider = Cliente(d.http, d.lucia), Cliente(d.http, d.lider)
        r = await lucia.get("/calendario/mi-agenda")
        assert r.status_code == 200 and r.json() == {"conectada": False, "leidaEl": None, "error": None, "eventos": []}

        r = await lucia.put("/calendario/mi-agenda", json={"url": " webcal://calendar.google.com/privado/basic.ics "})
        assert r.status_code == 200, r.text
        assert pedidos == ["https://calendar.google.com/privado/basic.ics"]
        cuerpo = r.json()
        assert cuerpo["conectada"] and cuerpo["error"] is None and cuerpo["leidaEl"]
        assert [e["titulo"] for e in cuerpo["eventos"]] == ["Daily de marketing"]
        # El link se guarda cifrado y nunca vuelve al navegador.
        assert "calendar.google.com" not in r.text
        async with d.Sesion() as s:
            fila = await s.get(AgendaExterna, d.lucia.id)
            assert "calendar.google.com" not in fila.url_cifrada
            assert decrypt_token(fila.url_cifrada) == "https://calendar.google.com/privado/basic.ics"

        # Es de ella: otra persona no la ve (no hay forma de pedir la de otro).
        assert (await lider.get("/calendario/mi-agenda")).json()["conectada"] is False

        # Recién leída: mirarla no vuelve a pedir el link.
        assert (await lucia.get("/calendario/mi-agenda")).json()["eventos"] == cuerpo["eventos"]
        assert len(pedidos) == 1

        # Pasaron 15 minutos: al mirarla se relee y trae lo que agregó.
        async def envejecer():
            async with d.Sesion() as s:
                fila = await s.get(AgendaExterna, d.lucia.id)
                fila.leida_at = datetime.now(timezone.utc) - timedelta(minutes=20)
                await s.commit()

        await envejecer()
        respuesta["datos"] = _ics(d, "Comite de precios")
        r = await lucia.get("/calendario/mi-agenda")
        assert len(pedidos) == 2 and [e["titulo"] for e in r.json()["eventos"]] == ["Comite de precios"]

        # Si el link deja de andar, quedan los eventos de antes con el motivo.
        await envejecer()
        respuesta["datos"] = agenda_externa.AgendaInvalida("El calendario no se pudo leer (el servidor contestó 404).")
        r = await lucia.get("/calendario/mi-agenda")
        assert [e["titulo"] for e in r.json()["eventos"]] == ["Comite de precios"]
        assert "404" in r.json()["error"]

        # "Actualizar" relee aunque esté recién leída.
        respuesta["datos"] = _ics(d, "Reunion nueva")
        r = await lucia.post("/calendario/mi-agenda/actualizar")
        assert r.status_code == 200 and r.json()["error"] is None
        assert [e["titulo"] for e in r.json()["eventos"]] == ["Reunion nueva"]

        r = await lucia.delete("/calendario/mi-agenda")
        assert r.status_code == 200 and r.json()["conectada"] is False
        assert (await lucia.get("/calendario/mi-agenda")).json()["conectada"] is False
        async with d.Sesion() as s:
            assert await s.get(AgendaExterna, d.lucia.id) is None
        # Actualizar sin agenda no hace nada.
        assert (await lucia.post("/calendario/mi-agenda/actualizar")).json()["conectada"] is False
    correr(prueba)


def test_mi_agenda_un_link_que_no_sirve_se_avisa_y_no_se_guarda(monkeypatch):
    from app.models.agenda import AgendaExterna
    from app.services import agenda_externa

    async def bajar(url):
        return b"<html><body>Iniciar sesion</body></html>"

    monkeypatch.setattr(agenda_externa, "bajar", bajar)

    async def prueba(d):
        lucia = Cliente(d.http, d.lucia)
        for url, motivo in (("http://calendar.google.com/x.ics", "https"),
                            ("https://outlook.office365.com/owa/calendar/x/calendar.html", "calendario")):
            r = await lucia.put("/calendario/mi-agenda", json={"url": url})
            assert r.status_code == 422, r.text
            assert motivo in r.json()["detail"]
        async with d.Sesion() as s:
            assert await s.get(AgendaExterna, d.lucia.id) is None
    correr(prueba)


def test_el_equipo_mueve_la_tarjeta_libre_como_trello():
    """Ivan (18/11/2026): "¿por qué en el tablero no puedo mover a esperando
    feedback o finalizado?". Eligió "libre, como Trello": el equipo de Tienda
    lleva la tarjeta a cualquier columna; la agencia, con sus reglas. Moverla
    a mano no entrega ni decide nada, y lo próximo que pasa de verdad (una
    entrega) vuelve a mandar."""
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        a1, lucia, marca = Cliente(d.http, d.a1), Cliente(d.http, d.lucia), Cliente(d.http, d.aprob2)
        mover = lambda c, desde, a: c.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": desde, "a": a})  # noqa: E731

        async def entrega():
            async with d.Sesion() as s:
                return await s.get(CalendarioEntrega, tarea_id)

        # El equipo ve todas las columnas para moverla; la agencia, las suyas.
        assert set((await _tarjeta(marca, tarea_id))["puedo"]["mover"]) == {"en-proceso", "esperando", "finalizado", "archivado"}
        assert "finalizado" not in (await _tarjeta(a1, tarea_id))["puedo"]["mover"]

        # A Esperando feedback, a mano: sin entregar nada. La agencia igual entrega.
        r = await mover(marca, "ingresado", "esperando")
        assert r.status_code == 200 and r.json()["columna"] == "esperando" and r.json()["accion"] == "a-mano", r.text
        assert (await entrega()).columna_manual == "esperando"
        assert await _estado(d, tarea_id) == "en-proceso"
        assert (await _tarjeta(a1, tarea_id))["puedo"]["entregar"] is True
        # Entrega de verdad: vuelve a mandar lo que dicen las entregas.
        assert (await _entregar_link(a1, tarea_id, f"ve-l1-{d.sufijo}")).status_code == 201
        assert (await entrega()).columna_manual is None
        assert (await _tarjeta(lucia, tarea_id))["columna"] == "esperando"

        # Quien no decide la vuelve a En proceso a mano (sin pedir cambios)...
        r = await mover(marca, "esperando", "en-proceso")
        assert r.status_code == 200 and r.json()["columna"] == "en-proceso" and r.json()["accion"] == "a-mano", r.text
        # ...y la da por terminada: queda aprobada y la tarea, hecha.
        r = await mover(marca, "en-proceso", "finalizado")
        assert r.status_code == 200 and r.json()["columna"] == "finalizado", r.text
        e = await entrega()
        assert e.momento == "aprobada" and e.finalizada_at is not None and e.columna_manual is None
        assert await _estado(d, tarea_id) == "hecha"
        # De Finalizado a Ingresado: vuelve a lo que dicen sus entregas, en Ingresado.
        r = await mover(lucia, "finalizado", "ingresado")
        assert r.status_code == 200 and r.json()["columna"] == "ingresado", r.text
        e = await entrega()
        assert e.momento == "revision" and e.columna_manual == "ingresado"
        assert await _estado(d, tarea_id) == "pendiente"
        t = await _tarjeta(a1, tarea_id)
        assert t["columna"] == "ingresado"
        # La agencia, con sus reglas: no la finaliza ni la archiva.
        assert (await mover(a1, "ingresado", "finalizado")).status_code == 403
        assert (await mover(a1, "ingresado", "archivado")).status_code == 403
        # Y el equipo la puede volver a dar por terminada desde ahí.
        r = await lucia.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": "ingresado", "a": "finalizado"})
        assert r.status_code == 200 and r.json()["columna"] == "finalizado", r.text
    correr(prueba)


def test_redexpres_nace_con_lanzar_y_le_avisa_a_todo_el_equipo():
    """Ivan (18/11/2026): cada acción de Redexpres nace con la tarea Lanzar (60
    días antes) y sus avisos a todo el equipo del mundo, a los 60 y a los 30.
    Cargada con menos tiempo, el aviso sale en el momento (una vez). Desde el
    20/11/2026 el Cierre es manual: no se crea ni avisa solo."""
    async def prueba(d):
        from app.services import calendario_avisos
        hoy = d.hoy
        async with d.Sesion() as s:
            def persona(nombre, permisos, mundos=("redexpres",)):
                u = User(
                    email=f"{nombre.lower().replace(' ', '.')}.{d.sufijo}@prueba-redex.test", full_name=nombre,
                    hashed_password=_clave(), permissions=como_hoy(permisos), mundos=list(mundos), is_active=True,
                    is_superuser=False, es_externo=False, empresa=None, calendario_alcance=alcance.por_defecto(False),
                    must_change_password=False, password_changed_at=datetime.now(timezone.utc),
                )
                s.add(u)
                return u
            valen = persona("Valen Redex", ("calendario.view", "calendario.edit", "calendario.pedidos"))
            otra = persona("Otra Redex", ("calendario.view", "calendario.edit"))
            mira = persona("Solo Mira Redex", ("calendario.view",))
            de_ti = persona("De Tienda Nomas", ("calendario.view", "calendario.edit"), mundos=("tienda_inglesa",))
            await s.commit()
        cv = Cliente(d.http, valen)

        async def crear(cliente, id_, banda, dias, mundo="redexpres"):
            return await cliente.post("/calendario/barras", json={
                "id": id_, "mundo": mundo, "seccion": "comercial", "banda": banda, "nombre": f"Accion {id_}",
                "desde": (hoy + timedelta(days=dias)).isoformat(), "hasta": (hoy + timedelta(days=dias + 5)).isoformat(),
            })

        async def de(barra_id):
            async with d.Sesion() as s:
                tareas = {t.titulo: t for t in (await s.execute(
                    select(CalendarioTarea).where(CalendarioTarea.barra_id == barra_id))).scalars()}
                avisos = sorted((a.control, a.dias_antes) for a in (await s.execute(
                    select(CalendarioAviso).where(CalendarioAviso.barra_id == barra_id))).scalars())
            return tareas, avisos

        async def avisos_de(usuario, barra_id):
            async with d.Sesion() as s:
                return [n.mensaje for n in (await s.execute(select(Notificacion).where(
                    Notificacion.user_id == usuario.id, Notificacion.origen_ref.startswith(f"{barra_id}:"),
                ).order_by(Notificacion.id))).scalars()]

        # 1. Con tiempo: la tarea anclada y los dos avisos; todavía nadie recibe nada.
        con_tiempo = f"br-rx-t-{d.sufijo}"
        r = await crear(cv, con_tiempo, "ESPECIAL - CM", 100)
        assert r.status_code == 201 and r.json().get("recargar") is True, r.text
        tareas, avisos = await de(con_tiempo)
        assert set(tareas) == {"Lanzar"}  # el Cierre lo crea Valentina a mano
        assert tareas["Lanzar"].vence == hoy + timedelta(days=40) and tareas["Lanzar"].ancla == "inicio"
        assert avisos == [("lanzar", 30), ("lanzar", 60)]
        assert await avisos_de(otra, con_tiempo) == []
        # La ficha los muestra como controles.
        datos = (await cv.get("/calendario/datos", params={"mundo": "redexpres"})).json()
        accion = next(b for b in datos["barras"] if b["id"] == con_tiempo)
        assert sorted(a.get("control") for a in accion["avisos"]) == ["lanzar", "lanzar"]

        # 2. Tarde (faltan 20 días): vence hoy y sale UN Lanzar, a todo el equipo.
        tarde = f"br-rx-l-{d.sufijo}"
        assert (await crear(cv, tarde, "MAILING - 16 PAG EL PAIS", 20)).status_code == 201
        tareas, _ = await de(tarde)
        assert tareas["Lanzar"].vence == hoy and tareas["Lanzar"].ancla is None and "Cierre" not in tareas
        for u in (valen, otra):
            mensajes = await avisos_de(u, tarde)
            assert [m.split(":")[0] for m in mensajes] == ["Lanzar"], mensajes
        assert await avisos_de(mira, tarde) == [] and await avisos_de(de_ti, tarde) == []
        # Otra vuelta del loop ese día: nada más.
        async with d.Sesion() as s:
            await calendario_avisos.revisar_avisos(s, hoy=hoy, barra_id=tarde)
        assert len(await avisos_de(otra, tarde)) == 1

        # 3. Faltan 45: Lanzar ya y, a los 30, el segundo Lanzar. A los 28, nada (sin Cierre).
        medio = f"br-rx-m-{d.sufijo}"
        assert (await crear(cv, medio, "TÁCTICO (x LOCAL) CM", 45)).status_code == 201
        assert [m.split(":")[0] for m in await avisos_de(otra, medio)] == ["Lanzar"]
        desde = hoy + timedelta(days=45)

        async def loop_el_dia(dia):
            """Una vuelta del loop "ese día": lo que sale queda con esa fecha
            (si no, quedaría con la de hoy y la vuelta siguiente lo vería viejo)."""
            async with d.Sesion() as s:
                antes = (await s.execute(select(func.coalesce(func.max(Notificacion.id), 0)))).scalar_one()
                await calendario_avisos.revisar_avisos(s, hoy=dia, barra_id=medio)
            async with d.Sesion() as s:
                await s.execute(update(Notificacion).where(Notificacion.id > antes).values(
                    created_at=datetime(dia.year, dia.month, dia.day, 15, tzinfo=timezone.utc)))
                await s.commit()

        await loop_el_dia(desde - timedelta(days=30))
        assert [m.split(":")[0] for m in await avisos_de(otra, medio)] == ["Lanzar", "Lanzar"]
        await loop_el_dia(desde - timedelta(days=28))
        await loop_el_dia(desde - timedelta(days=10))
        assert [m.split(":")[0] for m in await avisos_de(otra, medio)] == ["Lanzar", "Lanzar"]

        # El Cierre lo carga Valentina a mano, como cualquier tarea, con la fecha que elija.
        r = await cv.post(f"/calendario/barras/{medio}/tareas", json={
            "id": f"ta-cierre-{d.sufijo}", "titulo": "Cierre", "vence": (desde - timedelta(days=20)).isoformat()})
        assert r.status_code == 201, r.text
        tareas, avisos = await de(medio)
        assert tareas["Cierre"].vence == desde - timedelta(days=20) and avisos == [("lanzar", 30), ("lanzar", 60)]

        # 4. Bombas (semanal) y Tienda Inglesa: sin controles.
        bombas = f"br-rx-b-{d.sufijo}"
        r = await crear(cv, bombas, "BOMBAS", 90)
        assert r.status_code == 201 and "recargar" not in r.json()
        assert await de(bombas) == ({}, [])
        ti = f"br-ti-c-{d.sufijo}"
        assert (await crear(Cliente(d.http, d.lider), ti, "MEGA EVENTO", 90, mundo=MUNDO)).status_code == 201
        assert await de(ti) == ({}, [])

        # 5. Las piezas de Valentina, solo en Redexpres.
        r = await cv.post(f"/calendario/barras/{con_tiempo}/tareas", json={
            "id": f"ta-imp-{d.sufijo}", "titulo": "Imprenta", "tipo": "imprenta", "para": "tienda", "asignadoA": valen.id})
        assert r.status_code == 201, r.text
        r = await Cliente(d.http, d.lucia).post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-imp2-{d.sufijo}", "titulo": "Imprenta", "tipo": "imprenta", "para": "tienda", "asignadoA": d.lucia.id})
        assert r.status_code == 422, r.text
    correr(prueba)


def test_un_super_fds_no_lleva_controles():
    """Ivan (20/11/2026): "FDS no va a existir más". Un Super FDS (de los que
    quedaron hasta noviembre) no lleva tareas ni avisos automáticos, ni al
    crearlo ni al moverlo."""
    async def prueba(d):
        async with d.Sesion() as s:
            valen = User(
                email=f"valen.fds.{d.sufijo}@prueba-redex.test", full_name="Valen FDS", hashed_password=_clave(),
                permissions=como_hoy(["calendario.view", "calendario.edit", "calendario.pedidos"]), mundos=["redexpres"],
                is_active=True, is_superuser=False, es_externo=False, empresa=None,
                calendario_alcance=alcance.por_defecto(False), must_change_password=False,
                password_changed_at=datetime.now(timezone.utc),
            )
            s.add(valen)
            await s.commit()
        cv = Cliente(d.http, valen)
        fds = f"br-fds-{d.sufijo}"
        desde = d.hoy + timedelta(days=90)
        r = await cv.post("/calendario/barras", json={
            "id": fds, "mundo": "redexpres", "seccion": "comercial", "banda": "Super FDS", "nombre": "Super FDS",
            "desde": desde.isoformat(), "hasta": (desde + timedelta(days=3)).isoformat()})
        assert r.status_code == 201 and "recargar" not in r.json(), r.text
        r = await cv.patch(f"/calendario/barras/{fds}", json={
            "desde": (desde + timedelta(days=7)).isoformat(), "hasta": (desde + timedelta(days=10)).isoformat()})
        assert r.status_code == 200 and "recargar" not in r.json(), r.text
        async with d.Sesion() as s:
            assert (await s.execute(select(CalendarioTarea).where(CalendarioTarea.barra_id == fds))).first() is None
            assert (await s.execute(select(CalendarioAviso).where(CalendarioAviso.barra_id == fds))).first() is None
    correr(prueba)


def test_eliminar_un_usuario():
    """Ivan (20/11/2026): "necesito que podamos eliminar un usuario creado".
    Se va la cuenta; lo que hizo queda sin su nombre; sale de los avisos; y
    no se puede si aprueba una entrega en curso."""
    async def prueba(d):
        from app.models.audit_log import AuditLog
        promo = Cliente(d.http, d.promo)
        valeria = await _persona(d, "Valeria Borrable", permisos=("calendario.view", "calendario.edit", "calendario.pedidos"))
        otra = await _persona(d, "Otra Que Queda", permisos=("calendario.view",))

        # Tiene historia: creó una tarea y es destinataria de dos avisos.
        tarea = f"ta-val-{d.sufijo}"
        r = await Cliente(d.http, valeria).post(f"/calendario/barras/{d.ciber.id}/tareas", json={"id": tarea, "titulo": "Suya"})
        assert r.status_code == 201, r.text
        async with d.Sesion() as s:
            s.add(CalendarioAviso(id=f"av-sola-{d.sufijo}", barra_id=d.ciber.id, dias_antes=10, destinatarios=[valeria.id]))
            s.add(CalendarioAviso(id=f"av-dos-{d.sufijo}", barra_id=d.ciber.id, dias_antes=10, destinatarios=[valeria.id, otra.id]))
            await s.commit()

        # Aprueba una entrega en curso: no se puede.
        suya, _ = await _pedir_banners(d, d.lider)
        r = await Cliente(d.http, d.lider).put(f"/calendario/tareas/{suya}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [valeria.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text
        r = await d.http.delete(f"{API}/admin/users/{valeria.id}", headers=promo.headers)
        assert r.status_code == 409 and "aprueba 1 entrega" in r.json()["detail"], r.text
        r = await Cliente(d.http, d.lider).put(f"/calendario/tareas/{suya}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.lider.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text

        # Ni a uno mismo, ni quien no administra usuarios.
        assert (await d.http.delete(f"{API}/admin/users/{d.promo.id}", headers=promo.headers)).status_code == 403
        assert (await d.http.delete(f"{API}/admin/users/{valeria.id}", headers=Cliente(d.http, d.lucia).headers)).status_code == 403

        r = await d.http.delete(f"{API}/admin/users/{valeria.id}", headers=promo.headers)
        assert r.status_code == 204, r.text
        assert (await d.http.delete(f"{API}/admin/users/{valeria.id}", headers=promo.headers)).status_code == 404
        async with d.Sesion() as s:
            assert await s.get(User, valeria.id) is None
            t = await s.get(CalendarioTarea, tarea)
            assert t is not None and t.creado_por_id is None  # la tarea queda, sin su nombre
            assert await s.get(CalendarioAviso, f"av-sola-{d.sufijo}") is None  # se quedó sin nadie
            assert (await s.get(CalendarioAviso, f"av-dos-{d.sufijo}")).destinatarios == [otra.id]
            log = (await s.execute(select(AuditLog).where(
                AuditLog.action == "admin.user.delete", AuditLog.resource_id == str(valeria.id)))).scalar_one()
            assert log.user_id == d.promo.id and log.details["nombre"] == "Valeria Borrable"
    correr(prueba)


def test_eliminar_varias_cuentas_de_una_vez():
    """Ivan (20/11/2026): "seleccionar y seleccionar todo en usuarios, para
    poder agarrar a más de uno y volarlos". Cada una con sus reglas: las que
    no se pueden quedan, con su motivo, y las demás se van igual."""
    async def prueba(d):
        promo = Cliente(d.http, d.promo)
        una = await _persona(d, "Una Para Borrar")
        otra = await _persona(d, "Otra Para Borrar")
        aprueba = await _persona(d, "Aprueba Algo", permisos=("calendario.view", "calendario.edit"))
        suya, _ = await _pedir_banners(d, d.lider)
        r = await Cliente(d.http, d.lider).put(f"/calendario/tareas/{suya}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [aprueba.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text

        ids = [una.id, otra.id, aprueba.id, d.promo.id, 999_999_999]
        r = await Cliente(d.http, d.lucia).post("/admin/users/eliminar", json={"ids": ids})
        assert r.status_code == 403
        r = await promo.post("/admin/users/eliminar", json={"ids": ids})
        assert r.status_code == 200, r.text
        assert sorted(r.json()["eliminados"]) == sorted([una.id, otra.id])
        motivos = {n["id"]: n["motivo"] for n in r.json()["noSePudieron"]}
        assert set(motivos) == {aprueba.id, d.promo.id}
        assert "aprueba 1 entrega" in motivos[aprueba.id] and "propia" in motivos[d.promo.id]
        async with d.Sesion() as s:
            assert await s.get(User, una.id) is None and await s.get(User, otra.id) is None
            assert await s.get(User, aprueba.id) is not None
    correr(prueba)


def test_los_avisos_salen_por_mail_a_quien_los_quiere(monkeypatch):
    """Ivan (18/11/2026): los avisos de la campanita también por mail, al
    momento, y cada uno los apaga en su perfil. Menos los del tablero, que
    quedan solo en la campanita (19/11/2026: tope de 3.000 mails por mes)."""
    from app.services import avisos_por_mail as apm
    from app.services import email_service

    monkeypatch.setattr(apm, "_PAUSA_ENTRE_MAILS", 0)
    configurado = {"si": True}
    monkeypatch.setattr(email_service, "email_configurado", lambda: configurado["si"])
    enviados: list[tuple[str, str]] = []
    falla = {"si": False}

    async def enviar(to, subject, html, plain):
        if falla["si"]:
            raise RuntimeError("el proveedor no contesta")
        enviados.append((to, subject))

    async def prueba(d):
        # Un aviso del tablero: pedir una pieza le avisa a la agencia. Queda solo
        # en la campanita: nace sin mail pendiente.
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        async with d.Sesion() as s:
            nuevos = (await s.execute(select(Notificacion).where(Notificacion.origen_ref.contains(tarea_id)))).scalars().all()
            assert nuevos and not any(n.mail_pendiente for n in nuevos)
            # Uno del tablero que hubiera quedado en la cola de antes del cambio: tampoco sale.
            s.add(Notificacion(user_id=d.lucia.id, tipo="calendario_entrega", mensaje="Del tablero", origen_tipo="calendario_entrega",
                               origen_ref=f"{d.ciber.id}:{tarea_id}:ve-x:hecha", mail_pendiente=True))
            # Uno a quien lo apagó, y uno viejo (de hace dos días).
            lider = await s.get(User, d.lider.id)
            lider.avisos_por_mail = False
            s.add(Notificacion(user_id=d.lider.id, tipo="calendario_aviso", mensaje="No le sale", origen_tipo="calendario_aviso", origen_ref=f"{d.ciber.id}:av-x"))
            viejo = Notificacion(user_id=d.lucia.id, tipo="calendario_aviso", mensaje="Viejo", origen_tipo="calendario_aviso", origen_ref=f"{d.ciber.id}:av-y")
            s.add(viejo)
            s.add(Notificacion(user_id=d.lucia.id, tipo="calendario_aviso", mensaje="Lanzar: Ciberlunes arranca en 60 días.", origen_tipo="calendario_aviso", origen_ref=f"{d.ciber.id}:av-z"))
            await s.flush()
            viejo.created_at = datetime.now(timezone.utc) - timedelta(days=2)
            await s.commit()

        async with d.Sesion() as s:
            salieron = await apm.mandar_pendientes(s, enviar=enviar)
        destinatarios = [t for t, _ in enviados]
        assert d.lucia.email in destinatarios and ("Lanzar: Ciberlunes arranca en 60 días.") in [a for _, a in enviados]
        assert d.lider.email not in destinatarios                     # lo apagó
        assert "Viejo" not in [a for _, a in enviados]                # de hace dos días
        assert "Del tablero" not in [a for _, a in enviados]          # el tablero: solo campanita
        assert salieron == len(enviados)
        async with d.Sesion() as s:
            assert (await s.execute(select(func.count()).select_from(Notificacion).where(
                Notificacion.mail_pendiente.is_(True)))).scalar_one() == 0
            enviada = (await s.execute(select(Notificacion).where(Notificacion.mensaje.like("Lanzar: Ciberlunes%")))).scalar_one()
            assert enviada.mail_enviado_at is not None

        # Si el proveedor falla, se reintenta (hasta 5 veces).
        async with d.Sesion() as s:
            s.add(Notificacion(user_id=d.lucia.id, tipo="calendario_aviso", mensaje="Reintento", origen_tipo="calendario_aviso", origen_ref=f"{d.ciber.id}:av-r"))
            await s.commit()
        falla["si"] = True
        for intento in range(1, 6):
            async with d.Sesion() as s:
                assert await apm.mandar_pendientes(s, enviar=enviar) == 0
            async with d.Sesion() as s:
                n = (await s.execute(select(Notificacion).where(Notificacion.mensaje == "Reintento"))).scalar_one()
                assert n.mail_intentos == intento and n.mail_pendiente is (intento < 5)

        # Sin servicio de mail configurado: no sale nada y no se acumula.
        falla["si"], configurado["si"] = False, False
        antes = len(enviados)
        async with d.Sesion() as s:
            s.add(Notificacion(user_id=d.lucia.id, tipo="calendario_aviso", mensaje="Sin mail", origen_tipo="calendario_aviso", origen_ref=f"{d.ciber.id}:av-s"))
            await s.commit()
        async with d.Sesion() as s:
            await apm.mandar_pendientes(s, enviar=enviar)
        assert len(enviados) == antes
        async with d.Sesion() as s:
            assert (await s.execute(select(Notificacion).where(Notificacion.mensaje == "Sin mail"))).scalar_one().mail_pendiente is False

        # Cada uno lo apaga (y lo prende) en su perfil.
        c = Cliente(d.http, d.lucia)
        assert (await c.get("/auth/me")).json()["avisos_por_mail"] is True
        r = await d.http.patch(f"{API}/auth/me/preferencias", json={"avisosPorMail": False}, headers=c.headers)
        assert r.status_code == 200 and r.json() == {"avisosPorMail": False}, r.text
        assert (await c.get("/auth/me")).json()["avisos_por_mail"] is False
    correr(prueba)


def test_cambios_de_precio_se_envian_en_un_unico_resumen(monkeypatch):
    """Ivan, 07/12/2026: «no puede ser que nos manden un mail por cada
    producto que cambia de precio». Un mail por persona, que sale cuando
    termina el chequeo, con cuántos subieron y bajaron y en qué listas, y el
    botón a las listas con esos productos primero."""
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.services import avisos_por_mail as apm
    from app.services import email_service

    monkeypatch.setattr(apm, "_PAUSA_ENTRE_MAILS", 0)
    monkeypatch.setattr(email_service, "email_configurado", lambda: True)
    monkeypatch.setattr(apm, "_chequeo_desde", None)
    enviados: list[tuple[str, str, str, str]] = []

    async def enviar(to, subject, html, plain):
        enviados.append((to, subject, html, plain))

    async def prueba(d):
        ahora = datetime.now(timezone.utc)
        async with d.Sesion() as s:
            piloto = Watchlist(user_id=d.lucia.id, nombre="Piloto relacionados", tipo="relacionada")
            teles = Watchlist(user_id=d.lucia.id, nombre="Teles <promo>")
            s.add_all([piloto, teles])
            await s.flush()
            items = [
                WatchlistItem(watchlist_id=piloto.id if i < 150 else teles.id, tienda="Ta-Ta", nombre=f"Producto {i}",
                              termino_busqueda="x", url="https://x.test", precio_actual=100.0, moneda="UYU")
                for i in range(200)
            ]
            s.add_all(items)
            await s.flush()
            s.add_all([
                Notificacion(
                    user_id=d.lucia.id,
                    tipo="precio_sube" if i % 2 else "precio_baja",
                    mensaje=f"Producto {i} cambió de precio.",
                    watchlist_item_id=items[i].id,
                    created_at=ahora - timedelta(minutes=10),
                    mail_pendiente=True,
                )
                for i in range(200)
            ])
            await s.commit()

        # Todavía se están acumulando cambios: no manda un correo por fila.
        async with d.Sesion() as s:
            assert await apm.mandar_pendientes(s, ahora=ahora, enviar=enviar) == 0
        assert enviados == []

        # Pasada la quietud, pero con el chequeo de la mañana corriendo: espera.
        apm.chequeo_de_precios(True, ahora=ahora)
        async with d.Sesion() as s:
            assert await apm.mandar_pendientes(s, ahora=ahora + timedelta(minutes=21), enviar=enviar) == 0
        assert enviados == []
        apm.chequeo_de_precios(False)

        # Terminó el chequeo: los 200 productos salen en un solo mail, resumido.
        async with d.Sesion() as s:
            assert await apm.mandar_pendientes(s, ahora=ahora + timedelta(minutes=21), enviar=enviar) == 1
        assert len(enviados) == 1
        destinatario, asunto, html, cuerpo = enviados[0]
        assert destinatario == d.lucia.email
        assert asunto == "Cambiaron 200 precios en tus listas"
        assert "Cambiaron 200 precios de los productos que seguís: 100 subieron y 100 bajaron." in cuerpo
        assert "• Piloto relacionados: 150" in cuerpo and "• Teles <promo>: 50" in cuerpo
        assert "Teles &lt;promo&gt;" in html and "Teles <promo>" not in html
        assert "Producto 0" not in cuerpo  # el detalle está en Core Tienda, no en el mail
        assert f"/precios/listas?cambios={apm.dia_uy(ahora - timedelta(minutes=10))}" in cuerpo

        async with d.Sesion() as s:
            pendientes = (await s.execute(select(func.count()).select_from(Notificacion).where(
                Notificacion.tipo.in_(apm.TIPOS_PRECIOS), Notificacion.mail_pendiente.is_(True),
            ))).scalar_one()
            enviadas = (await s.execute(select(func.count()).select_from(Notificacion).where(
                Notificacion.tipo.in_(apm.TIPOS_PRECIOS), Notificacion.mail_enviado_at.is_not(None),
            ))).scalar_one()
            assert pendientes == 0 and enviadas == 200

    correr(prueba)


def test_packaging_separa_permisos_del_pedido_y_del_tablero():
    async def prueba(d):
        from app.api.routes.packaging import (
            PERMISO_CREAR, PERMISO_GESTIONAR, PERMISO_VER_PEDIDO, PERMISO_VER_TABLERO,
        )

        payload = {
            "marca": "TI",
            "producto": "Galletitas de prueba",
            "tipo_trabajo": "otros",
            "detalle_trabajo": "Nuevo diseño de envase",
            "tiene_octogonos": True,
            "cantidad_octogonos": 2,
            "codigo_ean": "1234567890123",
            "manual": "premium",
        }
        sin_acceso = Cliente(d.http, d.lucia)
        assert (await sin_acceso.get("/packaging/solicitudes")).status_code == 403
        assert (await sin_acceso.post("/packaging/solicitudes", json=payload)).status_code == 403

        comercial = await _persona(
            d, "Comercial Packaging", permisos=(PERMISO_VER_PEDIDO, PERMISO_CREAR),
        )
        c_comercial = Cliente(d.http, comercial)
        creado = await c_comercial.post("/packaging/solicitudes", json=payload)
        assert creado.status_code == 201, creado.text
        pedido = creado.json()
        assert pedido["producto"] == payload["producto"]
        assert pedido["estado"] == "diseno" and pedido["creado_por_id"] == comercial.id
        assert pedido["tiene_octogonos"] is True and pedido["cantidad_octogonos"] == 2
        assert (await c_comercial.get("/packaging/solicitudes")).status_code == 403

        lector = await _persona(d, "Lector Packaging", permisos=(PERMISO_VER_TABLERO,))
        c_lector = Cliente(d.http, lector)
        tablero = await c_lector.get("/packaging/solicitudes")
        assert tablero.status_code == 200 and [p["id"] for p in tablero.json()] == [pedido["id"]]
        assert (await c_lector.get("/packaging/usuarios")).status_code == 403
        assert (await c_lector.patch(f"/packaging/solicitudes/{pedido['id']}", json={"estado": "legales"})).status_code == 403

        gestor = await _persona(
            d, "Gestor Packaging", permisos=(PERMISO_VER_TABLERO, PERMISO_GESTIONAR),
        )
        c_gestor = Cliente(d.http, gestor)
        usuarios = await c_gestor.get("/packaging/usuarios")
        assert usuarios.status_code == 200 and all(u["id"] != d.a1.id for u in usuarios.json())
        actualizado = await c_gestor.patch(f"/packaging/solicitudes/{pedido['id']}", json={
            "estado": "legales", "asignado_a_id": d.aprob2.id,
        })
        assert actualizado.status_code == 200, actualizado.text
        assert actualizado.json()["estado"] == "legales"
        assert actualizado.json()["asignado_a_id"] == d.aprob2.id
        externa = await c_gestor.patch(f"/packaging/solicitudes/{pedido['id']}", json={"asignado_a_id": d.a1.id})
        assert externa.status_code == 400
        invalidado = await c_gestor.patch(f"/packaging/solicitudes/{pedido['id']}", json={"estado": "inventado"})
        assert invalidado.status_code == 422

    correr(prueba)



def test_lo_que_falta_del_pedido_viaja_con_la_entrega_y_lo_ven_quien_aprueba_y_la_agencia():
    """Ivan, 21/11/2026: "si yo pido 4 banners y me pasan uno (...) tiene que
    analizar y decir 'che, pará, acá faltan también los banners X o Y'. Y
    quizás estaría bueno que le des el espacio a la agencia ahí de escribir
    por qué no los manda" (0087). La tarjeta trae las piezas del pedido, la
    pantalla ve cuáles faltan y, si se manda igual, viajan con la ronda."""
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)  # Header y Checkout
        a1, lucia = Cliente(d.http, d.a1), Cliente(d.http, d.lucia)
        mover = lambda c, desde, a, **kw: c.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": desde, "a": a, **kw})  # noqa: E731

        # Las piezas del pedido, una por medida, en el detalle de la tarjeta.
        for c in (a1, lucia):
            piezas = (await _detalle(c, tarea_id))["tarea"]["piezas"]
            assert [(p["nombre"], p["ancho"], p["alto"], p["proporcion"]) for p in piezas] == [
                ("Header (web)", 1920, 416, False), ("Header (mobile)", 640, 260, False), ("Checkout", 412, 157, False),
            ]

        url = f"/calendario/tareas/{tarea_id}/versiones"
        archivos = [("imagenes", ("a.jpg", JPEG, "image/jpeg")), ("miniaturas", ("m.jpg", JPEG, "image/jpeg"))]
        # Con algo fuera de los topes no se entrega nada (422, con el mensaje para la persona).
        for datos, dice in (
            ({"faltan": json.dumps([f"Pieza {i}" for i in range(41)])}, "hasta 40"),
            ({"faltan": json.dumps(["x" * 121])}, "demasiado largo"),
            ({"faltan": "{"}, "forma esperada"),
            ({"faltan": json.dumps([3])}, "forma esperada"),
            ({"faltan": json.dumps(["Checkout"]), "porQueFaltan": "a" * 501}, "hasta 500"),
        ):
            r = await a1.post(url, data={"versionId": f"ve-x-{uuid.uuid4().hex[:8]}", **datos}, files=archivos)
            assert r.status_code == 422 and dice in r.json()["detail"], (datos, r.text)
        assert (await _detalle(a1, tarea_id))["fases"][0]["versiones"] == []

        # La agencia manda el KV para aprobarlo antes: faltan dos y dice por qué.
        r = await a1.post(url, data={
            "versionId": f"ve-1-{d.sufijo}", "faltan": json.dumps(["Header (mobile)", "Checkout", "Checkout"]),
            "porQueFaltan": "  Es el KV,  para aprobarlo antes ",
        }, files=archivos)
        assert r.status_code == 201, r.text
        for c in (a1, lucia):
            v = (await _detalle(c, tarea_id))["fases"][0]["versiones"][0]
            assert v["faltan"] == ["Header (mobile)", "Checkout"], v
            assert v["porQueFaltan"] == "Es el KV, para aprobarlo antes"

        # Vuelve con cambios y la ronda 2 trae todo: no falta nada (y un «por
        # qué» sin piezas que falten no se guarda). La pantalla lo midió: manda
        # la lista vacía (H-035).
        assert (await mover(lucia, "esperando", "en-proceso", comentario="Dale, hacé el resto")).status_code == 200
        r = await a1.post(url, data={"versionId": f"ve-2-{d.sufijo}", "faltan": "[]", "porQueFaltan": "nada"},
                          files=archivos)
        assert r.status_code == 201, r.text
        v2 = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][1]
        assert v2["faltan"] == [] and v2["porQueFaltan"] is None
        async with d.Sesion() as s:
            assert (await s.get(CalendarioVersion, f"ve-2-{d.sufijo}")).faltan == []
            v1 = await s.get(CalendarioVersion, f"ve-1-{d.sufijo}")
            assert v1.faltan == ["Header (mobile)", "Checkout"] and v1.por_que_faltan == "Es el KV, para aprobarlo antes"
    correr(prueba)


def test_si_no_se_pudo_medir_lo_que_falta_no_se_dice_que_esta_todo():
    """H-035 (auditoría del 25/11/2026): al revisar decía «Ya están todas las
    piezas del pedido» con el carrito sin venir. «Se midió y no falta nada» y
    «no se pudo medir» (un ZIP que el navegador no lee, uno con el folleto en
    PDF) se guardaban igual, como NULL, y la pantalla leía las dos como «está
    todo». Ahora la pantalla manda la lista siempre que pudo medir, también
    vacía; si no vino, queda NULL y el detalle dice null: no se sabe."""
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)  # Header y Checkout: tres piezas
        a1, lucia = Cliente(d.http, d.a1), Cliente(d.http, d.lucia)
        url = f"/calendario/tareas/{tarea_id}/versiones"
        medida, sin_medir = f"ve-med-{d.sufijo}", f"ve-sin-{d.sufijo}"
        archivos = [("imagenes", ("a.jpg", JPEG, "image/jpeg")), ("miniaturas", ("m.jpg", JPEG, "image/jpeg"))]
        # Medida: no falta nada.
        r = await a1.post(url, data={"versionId": medida, "faltan": "[]"}, files=archivos)
        assert r.status_code == 201, r.text
        # Sin medir, aunque traiga una imagen por pieza (la lista no vino). Va
        # en lugar de la anterior, que esperaba revisión.
        r = await a1.post(url, data={"versionId": sin_medir}, files=archivos * 3)
        assert r.status_code == 201, r.text
        versiones = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"]
        assert [(v["id"], v["faltan"]) for v in versiones] == [(medida, []), (sin_medir, None)], versiones
        async with d.Sesion() as s:
            assert (await s.get(CalendarioVersion, medida)).faltan == []
            # NULL de la base, no el null de JSON.
            assert (await s.execute(select(func.count()).select_from(CalendarioVersion).where(
                CalendarioVersion.id == sin_medir, CalendarioVersion.faltan.is_(None),
            ))).scalar_one() == 1
        # Sumarle una imagen sin medir de nuevo no la da por completa: la
        # respuesta dice null, como el detalle (con `or []` volvía la lista vacía).
        r = await _sumar(a1, sin_medir)
        assert r.status_code == 201 and r.json()["faltan"] is None, r.text
        assert (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][-1]["faltan"] is None
    correr(prueba)


# ---------------------------------------------------------------------------
# «Avanzar» (Ivan, 25/11/2026): "si bien se hizo un pedido de muchos banners,
# ellos primero deben pasarme uno para aprobar y luego trabajar en el resto"
# ---------------------------------------------------------------------------

def test_avanzar_devuelve_la_ronda_con_el_ok_y_la_tarea_sigue_abierta():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        lucia, a1, lider = Cliente(d.http, d.lucia), Cliente(d.http, d.a1), Cliente(d.http, d.lider)
        v1, v2 = f"ve-av1-{d.sufijo}", f"ve-av2-{d.sufijo}"
        assert (await _entregar_link(a1, tarea_id, v1)).status_code == 201
        r = await _decidir(lucia, v1, "avanzar")
        assert r.status_code == 200, r.text
        assert r.json()["resultado"] == "avanzar"
        assert r.json()["entrega"]["momento"] == "produccion" and r.json()["entrega"]["ronda"] == 1

        # A la agencia le toca entregar lo que falta: En proceso, con el aviso.
        t = await _tarjeta(a1, tarea_id)
        assert t["columna"] == "en-proceso" and t["puedo"]["entregar"] is True
        avisos = [n for n in await _avisos(d, d.a1, tarea_id) if n.origen_ref.endswith(":avanzar")]
        assert len(avisos) == 1 and "dio el OK a lo que mandaron" in avisos[0].mensaje
        assert "versión" not in avisos[0].mensaje
        assert "avanzá con lo que falta" in avisos[0].mensaje
        # La tarea no se cerró y a quien la pidió no le llega «hecha».
        assert await _estado(d, tarea_id) == "en-proceso"
        assert not [n for n in await _avisos(d, d.lucia, tarea_id) if n.origen_ref.endswith(":hecha")]
        # En la historia: la ronda con el OK, distinta de aprobada.
        det = await _detalle(lucia, tarea_id)
        version = det["fases"][0]["versiones"][0]
        assert version["estado"] == "avanzar"
        assert [x["decision"] for x in version["decisiones"]] == ["avanzar"]
        assert det["fases"][0]["estado"] == "en-curso"

        # La ronda 2 trae el resto y se aprueba: ahí sí termina.
        assert (await _entregar_link(a1, tarea_id, v2)).status_code == 201
        r = await _decidir(lucia, v2, "aprobada")
        assert r.status_code == 200 and r.json()["entrega"]["momento"] == "aprobada"
        assert await _estado(d, tarea_id) == "hecha"

        # En el análisis, el OK no es retrabajo: aprobada «a la primera».
        m = (await lider.get("/calendario/entregas/metricas", params={"mundo": MUNDO})).json()
        assert m["fases"] == 1 and m["rondasPromedio"] == 1.0 and m["aLaPrimera"] == 100
    correr(prueba)


def test_avanzar_tiene_las_mismas_reglas_que_aprobar():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lider)
        lider, marca, lucia, a1 = (Cliente(d.http, u) for u in (d.lider, d.aprob2, d.lucia, d.a1))
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.aprob2.id, d.lucia.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text
        v1 = f"ve-avr-{d.sufijo}"
        assert (await _entregar(a1, tarea_id, v1, imagenes=1)).status_code == 201
        imagen = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["imagenes"][0]["id"]
        # La agencia no decide.
        assert (await _decidir(a1, v1, "avanzar")).status_code == 403
        # A Lucía todavía no le toca: primero Marca.
        r = await _decidir(lucia, v1, "avanzar")
        assert r.status_code == 403 and "no te toca" in r.text
        # Con marcas, «Avanzar» las perdería: se pide cambios.
        r = await marca.post(f"/calendario/versiones/{v1}/decision", json={
            "decision": "avanzar", "marcas": [{"imagenId": imagen, "x": 0.5, "y": 0.5, "texto": "El logo"}]})
        assert r.status_code == 422 and "Avanzar" in r.text
        # Marca da el OK: la ronda vuelve a la agencia; la cadena no sigue con Lucía.
        r = await _decidir(marca, v1, "avanzar")
        assert r.status_code == 200 and r.json()["resultado"] == "avanzar"
        t = await _tarjeta(lucia, tarea_id)
        assert t["columna"] == "en-proceso" and t["puedo"]["decidir"] is False
        assert not [n for n in await _avisos(d, d.lucia, tarea_id) if "Te toca revisarlo" in n.mensaje]
        # Ya decidida: otro OK llega tarde.
        r = await _decidir(lider, v1, "avanzar")
        assert r.status_code == 409
    correr(prueba)


def test_avanzar_con_todas_las_piezas_pide_decir_que_falta():
    """H-036 (auditoría del 25/11/2026): con todas las piezas en la versión,
    «¿Falta algo? Avanzar» le mandaba a la agencia «Te dieron el OK: entregá
    lo que falta» y no faltaba nada: una ronda de más y una agencia que no
    sabe qué mandar. Si la plataforma midió que vino todo, «Avanzar» va con
    lo que falta escrito en el comentario, y a la agencia le llega."""
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)  # Header y Checkout: tres piezas
        a1, lucia = Cliente(d.http, d.a1), Cliente(d.http, d.lucia)
        url = f"/calendario/tareas/{tarea_id}/versiones"
        v1, v2 = f"ve-kv-{d.sufijo}", f"ve-tod-{d.sufijo}"
        una = [("imagenes", ("a.jpg", JPEG, "image/jpeg")), ("miniaturas", ("m.jpg", JPEG, "image/jpeg"))]
        # El KV solo: lo que falta ya lo dice la plataforma, Avanzar anda sin escribir nada.
        r = await a1.post(url, data={"versionId": v1, "faltan": '["Header (mobile)", "Checkout"]'}, files=una)
        assert r.status_code == 201, r.text
        r = await _decidir(lucia, v1, "avanzar")
        assert r.status_code == 200 and r.json()["resultado"] == "avanzar", r.text

        # La versión 2 trae todo (medido): sin decir qué falta, no.
        r = await a1.post(url, data={"versionId": v2, "faltan": "[]"}, files=una * 3)
        assert r.status_code == 201, r.text
        r = await _decidir(lucia, v2, "avanzar")
        assert r.status_code == 422 and "escribí en el comentario qué falta" in r.json()["detail"], r.text
        # La nota interna no cuenta: la agencia no la ve.
        r = await lucia.post(f"/calendario/versiones/{v2}/decision",
                             json={"decision": "avanzar", "notaInterna": "Falta el PDF"})
        assert r.status_code == 422, r.text
        assert (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][1]["estado"] == "revision"
        # Diciendo qué falta, sí: le llega a la agencia con el aviso.
        r = await _decidir(lucia, v2, "avanzar", comentario="Falta el PDF con las medidas")
        assert r.status_code == 200 and r.json()["resultado"] == "avanzar", r.text
        avisos = [n for n in await _avisos(d, d.a1, tarea_id) if n.origen_ref.endswith(":avanzar")]
        assert len(avisos) == 2 and "Falta el PDF con las medidas" in avisos[-1].mensaje, [n.mensaje for n in avisos]
    correr(prueba)


# ---------------------------------------------------------------------------
# Ir y venir (25/11/2026): la agencia manda sin esperar respuesta
# ---------------------------------------------------------------------------
# Ivan: "Hoy, una vez que la agencia envía una entrega, queda bloqueada hasta
# que nosotros devolvemos la tarjeta... La propuesta es que la agencia pueda
# enviar entregas sin esperar nuestra respuesta, mientras la tarjeta no esté
# aprobada": versiones, sumar archivos, una nota por envío, aviso de cada uno,
# bloqueo solo al aprobar y reabrir.

async def _mandar(cliente, tarea_id, version_id, *, nota=None, imagenes=0):
    data = {"versionId": version_id}
    if nota:
        data["comentario"] = nota
    if not imagenes:
        data["link"] = "https://drive.example.com/version"
    files = []
    for i in range(imagenes):
        files += [("imagenes", (f"i{i}.jpg", _jpeg_de_verdad(), "image/jpeg")),
                  ("miniaturas", (f"m{i}.jpg", _jpeg_de_verdad(64, 48), "image/jpeg"))]
    return await cliente.post(f"/calendario/tareas/{tarea_id}/versiones", data=data, files=files or None)


async def _sumar(cliente, version_id, cuantas=1, nota=None):
    files = []
    for i in range(cuantas):
        files += [("imagenes", (f"s{i}.jpg", _jpeg_de_verdad(color="red"), "image/jpeg")),
                  ("miniaturas", (f"t{i}.jpg", _jpeg_de_verdad(64, 48, "red"), "image/jpeg"))]
    return await cliente.post(f"/calendario/versiones/{version_id}/archivos",
                              data={"nota": nota or ""}, files=files)


def test_la_agencia_manda_otra_version_sin_esperar_y_la_anterior_queda_reemplazada():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        lucia, a1, lider = Cliente(d.http, d.lucia), Cliente(d.http, d.a1), Cliente(d.http, d.lider)
        v1, v2 = f"ve-iv1-{d.sufijo}", f"ve-iv2-{d.sufijo}"
        assert (await _mandar(a1, tarea_id, v1, nota="Va el header")).status_code == 201
        # Esperando feedback, la agencia igual puede mandar (antes: 409).
        t = await _tarjeta(a1, tarea_id)
        assert t["columna"] == "esperando" and t["puedo"]["entregar"] is True
        assert (await _detalle(a1, tarea_id))["puedo"]["entregar"] is True
        r = await _mandar(a1, tarea_id, v2, nota="Ajuste pedido por WhatsApp")
        assert r.status_code == 201, r.text
        assert r.json()["ronda"] == 2 and r.json()["reemplazo"] == 1
        # La anterior, reemplazada en el historial; la nueva, la que se revisa.
        versiones = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"]
        assert [(v["ronda"], v["estado"]) for v in versiones] == [(1, "reemplazada"), (2, "revision")]
        assert versiones[1]["comentario"] == "Ajuste pedido por WhatsApp"
        # Cada envío avisa, con su nota; el segundo dice qué reemplazó.
        avisos = [n.mensaje for n in await _avisos(d, d.lucia, tarea_id) if "Te toca revisarlo" in n.mensaje]
        assert len(avisos) == 2
        assert "«Va el header»" in avisos[0]
        assert "reemplazó lo que había mandado a aprobar" in avisos[1] and "versión" not in avisos[1]
        assert "«Ajuste pedido por WhatsApp»" in avisos[1]
        # Nadie decide sobre la reemplazada.
        r = await _decidir(lucia, v1, "aprobada")
        assert r.status_code == 409 and "volvió a mandar" in r.json()["detail"], r.text
        # Aprobar la última cierra la tarjeta: ahí ya no se manda más.
        r = await _decidir(lucia, v2, "aprobada")
        assert r.status_code == 200 and r.json()["entrega"]["momento"] == "aprobada", r.text
        assert (await _tarjeta(a1, tarea_id))["puedo"]["entregar"] is False
        assert (await _mandar(a1, tarea_id, f"ve-iv3-{d.sufijo}")).status_code == 409
        # La reemplazada no es retrabajo: aprobada «a la primera».
        m = (await lider.get("/calendario/entregas/metricas", params={"mundo": MUNDO})).json()
        assert m["fases"] == 1 and m["rondasPromedio"] == 1.0 and m["aLaPrimera"] == 100
        # Reabrir: otra vuelta, con aviso a la agencia, y la agencia vuelve a mandar.
        r = await lider.post(f"/calendario/tareas/{tarea_id}/devolver", json={"comentario": "Cambió el precio"})
        assert r.status_code == 200, r.text
        assert [n for n in await _avisos(d, d.a1, tarea_id) if "reabrió" in n.mensaje]
        assert (await _mandar(a1, tarea_id, f"ve-iv4-{d.sufijo}")).status_code == 201
    correr(prueba)


def test_otra_agencia_y_quien_no_la_hace_no_mandan_ni_suman():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        a1, b1, lucia = Cliente(d.http, d.a1), Cliente(d.http, d.b1), Cliente(d.http, d.lucia)
        v1 = f"ve-iox-{d.sufijo}"
        assert (await _mandar(a1, tarea_id, v1, imagenes=1)).status_code == 201
        assert (await _mandar(b1, tarea_id, f"ve-ioy-{d.sufijo}")).status_code in (403, 404)
        assert (await _sumar(b1, v1)).status_code in (403, 404)
        r = await _sumar(lucia, v1)
        assert r.status_code == 403, r.text
        assert (await _detalle(lucia, tarea_id))["puedo"]["sumar"] is False
    correr(prueba)


def test_sumar_archivos_a_la_version_que_espera(monkeypatch):
    llamadas = _espiar_la_ia(monkeypatch)

    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        a1, lucia = Cliente(d.http, d.a1), Cliente(d.http, d.lucia)
        v1 = f"ve-sum-{d.sufijo}"
        assert (await _mandar(a1, tarea_id, v1, imagenes=1)).status_code == 201
        assert (await _detalle(a1, tarea_id))["puedo"]["sumar"] is True
        llamadas.clear()
        r = await _sumar(a1, v1, nota="Faltaba el formato historia")
        assert r.status_code == 201, r.text
        assert r.json()["sumadas"] == 1
        det = await _detalle(lucia, tarea_id)
        version = det["fases"][0]["versiones"][0]
        assert len(version["imagenes"]) == 2 and version["estado"] == "revision" and version["ronda"] == 1
        # Queda anotado en la conversación de la tarjeta y le avisa a quien revisa.
        textos = [c["texto"] for c in det["comentarios"]]
        # Nombra el envío por su fecha, no por un número (26/11/2026).
        assert any(re.fullmatch(r"Sumé 1 archivo al envío del \d\d/\d\d: Faltaba el formato historia", t)
                   for t in textos), textos
        avisos = [n.mensaje for n in await _avisos(d, d.lucia, tarea_id) if "sumó 1 archivo" in n.mensaje]
        assert len(avisos) == 1 and "«Faltaba el formato historia»" in avisos[0]
        # La IA la vuelve a mirar, con lo sumado.
        assert [v for v, _ in llamadas] == [v1]
        # Hasta el tope de la versión (10 desde el 31/12/2026): 2 + 9 no entra.
        r = await _sumar(a1, v1, cuantas=9)
        assert r.status_code == 422 and "podés sumar 8 más" in r.json()["detail"], r.text
        # Sin imágenes, no.
        r = await a1.post(f"/calendario/versiones/{v1}/archivos", data={"nota": "x"})
        assert r.status_code == 422
        # Una vez que alguien decidió, lo nuevo va como versión nueva.
        assert (await _decidir(lucia, v1, "avanzar")).status_code == 200
        assert (await _detalle(a1, tarea_id))["puedo"]["sumar"] is False
        r = await _sumar(a1, v1)
        assert r.status_code == 409 and "volvé a mandarlo a aprobar" in r.json()["detail"], r.text
    correr(prueba)


def test_sumar_lo_que_faltaba_lo_saca_de_lo_que_falta():
    """Entregó una pieza de dos (H-042): al sumar la que faltaba, la versión
    deja de decir que falta. Sumar no hace faltar nada nuevo."""
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        a1, lucia = Cliente(d.http, d.a1), Cliente(d.http, d.lucia)
        v1 = f"ve-fal-{d.sufijo}"
        r = await a1.post(
            f"/calendario/tareas/{tarea_id}/versiones",
            data={"versionId": v1, "faltan": '["Story", "Feed"]', "porQueFaltan": "La story va mañana"},
            files=[("imagenes", ("i.jpg", _jpeg_de_verdad(), "image/jpeg")),
                   ("miniaturas", ("m.jpg", _jpeg_de_verdad(64, 48), "image/jpeg"))],
        )
        assert r.status_code == 201, r.text
        # Suma la story: queda faltando el feed (lo que diga de más no cuenta).
        files = [("imagenes", ("s.jpg", _jpeg_de_verdad(color="red"), "image/jpeg")),
                 ("miniaturas", ("t.jpg", _jpeg_de_verdad(64, 48, "red"), "image/jpeg"))]
        r = await a1.post(f"/calendario/versiones/{v1}/archivos",
                          data={"nota": "La story", "faltan": '["Feed", "Otra"]'}, files=files)
        assert r.status_code == 201 and r.json()["faltan"] == ["Feed"], r.text
        version = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][0]
        assert version["faltan"] == ["Feed"] and version["porQueFaltan"] == "La story va mañana"
        # Suma el feed: ya no falta nada, y el porqué tampoco queda.
        r = await a1.post(f"/calendario/versiones/{v1}/archivos", data={"faltan": "[]"}, files=files)
        assert r.status_code == 201 and r.json()["faltan"] == [], r.text
        version = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][0]
        assert version["faltan"] == [] and version["porQueFaltan"] is None
        # Una lista que no tiene la forma esperada, no.
        r = await a1.post(f"/calendario/versiones/{v1}/archivos", data={"faltan": "no es json"}, files=files)
        assert r.status_code == 422, r.text
    correr(prueba)


# ---------------------------------------------------------------------------
# La campanita al día (H-111, 26/11/2026): al abrir la tarjeta, decidir o
# entregar, MIS avisos de esa tarjeta quedan leídos.
# ---------------------------------------------------------------------------

def _sin_leer(avisos) -> list:
    return [n for n in avisos if not n.leida and n.origen_tipo == reglas.ORIGEN]


def test_aprobar_y_entregar_dejan_leidos_tus_avisos_de_la_tarjeta():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        a1, lucia = Cliente(d.http, d.a1), Cliente(d.http, d.lucia)

        # v1: a Lucía le toca revisarla.
        assert (await _entregar_link(a1, tarea_id, f"ve-1-{d.sufijo}")).status_code == 201
        assert [n.origen_ref.split(":")[-1] for n in _sin_leer(await _avisos(d, d.lucia, tarea_id))] == [
            f"revisar-{d.lucia.id}"]

        # Pide cambios: su «Te toca revisarla» queda leído; a la agencia le
        # llega el «pidió cambios» (y sigue el de la tarjeta nueva, que nadie abrió).
        assert (await _decidir(lucia, f"ve-1-{d.sufijo}", "cambios", "El logo más grande")).status_code == 200
        assert _sin_leer(await _avisos(d, d.lucia, tarea_id)) == []
        # (a1, que entregó, ya no tiene el de la tarjeta nueva.)
        for u, esperados in ((d.a1, ["cambios"]), (d.a2, ["nueva", "cambios"])):
            assert [n.origen_ref.split(":")[-1] for n in _sin_leer(await _avisos(d, u, tarea_id))] == esperados

        # v2: quien entrega ya hizo lo que pedía el aviso; la otra cuenta de la
        # agencia, que no hizo nada, lo sigue teniendo sin leer.
        assert (await _entregar_link(a1, tarea_id, f"ve-2-{d.sufijo}")).status_code == 201
        assert _sin_leer(await _avisos(d, d.a1, tarea_id)) == []
        assert len(_sin_leer(await _avisos(d, d.a2, tarea_id))) == 2
        assert [n.origen_ref.split(":")[-1] for n in _sin_leer(await _avisos(d, d.lucia, tarea_id))] == [
            f"revisar-{d.lucia.id}"]

        # Aprueba: a Lucía no le queda nada; a la agencia, el «aprobó», sin leer.
        assert (await _decidir(lucia, f"ve-2-{d.sufijo}", "aprobada")).status_code == 200
        assert _sin_leer(await _avisos(d, d.lucia, tarea_id)) == []
        assert [n.origen_ref.split(":")[-1] for n in _sin_leer(await _avisos(d, d.a1, tarea_id))] == ["aprobada"]
        # Los avisos siguen ahí (leídos), no se borran.
        assert len(await _avisos(d, d.lucia, tarea_id)) == 2
    correr(prueba)


def test_arrastrar_a_finalizado_deja_leidos_tus_avisos_de_la_tarjeta():
    # H-124 (27/11/2026): arrastrar de Esperando feedback a Finalizado es
    # aprobar, y deja leído el «Te toca revisarla». La campanita del menú
    # vuelve a preguntar el número al moverla: tiene que dar lo mismo.
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        a1, lucia = Cliente(d.http, d.a1), Cliente(d.http, d.lucia)
        assert (await _entregar_link(a1, tarea_id, f"ve-1-{d.sufijo}")).status_code == 201
        assert [n.origen_ref.split(":")[-1] for n in _sin_leer(await _avisos(d, d.lucia, tarea_id))] == [
            f"revisar-{d.lucia.id}"]
        antes = (await lucia.get("/notificaciones/no-leidas/count")).json()["count"]

        r = await lucia.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": "esperando", "a": "finalizado"})
        assert r.status_code == 200, r.text
        assert r.json()["columna"] == "finalizado"
        assert _sin_leer(await _avisos(d, d.lucia, tarea_id)) == []
        # El número que pide la campanita bajó exactamente ese aviso.
        no_leidos = len([n for n in await _avisos(d, d.lucia) if not n.leida])
        despues = (await lucia.get("/notificaciones/no-leidas/count")).json()["count"]
        assert despues == no_leidos == antes - 1
        # A quien la hizo le llega el «aprobó», sin leer.
        assert "aprobada" in [n.origen_ref.split(":")[-1] for n in _sin_leer(await _avisos(d, d.a1, tarea_id))]
    correr(prueba)


def test_abrir_la_tarjeta_marca_solo_mis_avisos_de_esa_tarjeta():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        # Otra tarjeta de la misma acción cuyo id empieza igual: no se toca.
        parecida, _ = await _pedir_banners(d, d.lucia, tarea_id=f"{tarea_id}x")
        barra = d.ciber.id
        async with d.Sesion() as s:
            # Arranca de cero: lo que haya dejado el pedido, leído.
            await s.execute(update(Notificacion).where(Notificacion.user_id.in_([d.lucia.id, d.aprob2.id]))
                            .values(leida=True))
            for uid, ref, origen in (
                (d.lucia.id, f"{barra}:{tarea_id}:ve-1:revisar", reglas.ORIGEN),
                (d.lucia.id, f"{barra}:{tarea_id}:co-1:comentario", reglas.ORIGEN),
                (d.lucia.id, f"{barra}:{parecida}:ve-9:revisar", reglas.ORIGEN),
                (d.lucia.id, f"{barra}:{tarea_id}:otra-cosa", "calendario_tarea"),
                (d.aprob2.id, f"{barra}:{tarea_id}:ve-1:revisar", reglas.ORIGEN),
            ):
                s.add(Notificacion(user_id=uid, tipo=origen, mensaje="x", origen_tipo=origen, origen_ref=ref,
                                   mail_pendiente=False))
            await s.commit()

        r = await Cliente(d.http, d.lucia).post(f"/calendario/tareas/{tarea_id}/avisos-leidos")
        assert r.status_code == 200, r.text
        # Los dos de esta tarjeta; le quedan la otra tarjeta y el de otro origen.
        assert r.json() == {"marcados": 2, "noLeidos": 2}
        assert (await Cliente(d.http, d.lucia).get("/notificaciones/no-leidas/count")).json()["count"] == 2
        quedan = sorted(n.origen_ref for n in await _avisos(d, d.lucia) if not n.leida)
        assert quedan == sorted([f"{barra}:{parecida}:ve-9:revisar", f"{barra}:{tarea_id}:otra-cosa"])
        # El de otra persona, intacto.
        assert len([n for n in await _avisos(d, d.aprob2, tarea_id) if not n.leida]) == 1
        # Abrirla otra vez no marca nada.
        r = await Cliente(d.http, d.lucia).post(f"/calendario/tareas/{tarea_id}/avisos-leidos")
        assert r.json() == {"marcados": 0, "noLeidos": 2}
        # El GET de la tarjeta (que se pregunta cada tanto) no marca nada.
        async with d.Sesion() as s:
            await s.execute(update(Notificacion).where(Notificacion.user_id == d.lucia.id,
                                                       Notificacion.origen_ref.startswith(f"{barra}:{tarea_id}:"))
                            .values(leida=False))
            await s.commit()
        await _detalle(Cliente(d.http, d.lucia), tarea_id)
        de_la_tarjeta = [n for n in _sin_leer(await _avisos(d, d.lucia)) if n.origen_ref.startswith(f"{barra}:{tarea_id}:")]
        assert len(de_la_tarjeta) == 2
    correr(prueba)


def test_la_agencia_no_marca_avisos_de_una_tarjeta_ajena():
    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        assert (await _entregar_link(Cliente(d.http, d.a1), tarea_id, f"ve-1-{d.sufijo}")).status_code == 201
        antes = len(_sin_leer(await _avisos(d, d.lucia, tarea_id)))
        assert antes == 1
        # Otra agencia, una cuenta sin el calendario y una tarea que no existe.
        r = await Cliente(d.http, d.b1).post(f"/calendario/tareas/{tarea_id}/avisos-leidos")
        assert r.status_code == 404
        sin_permiso = await _persona(d, "Sin Calendario", permisos=())
        r = await Cliente(d.http, sin_permiso).post(f"/calendario/tareas/{tarea_id}/avisos-leidos")
        assert r.status_code == 403
        r = await Cliente(d.http, d.b1).post("/calendario/tareas/ta-no-existe/avisos-leidos")
        assert r.status_code == 404
        # Nada cambió para nadie.
        assert len(_sin_leer(await _avisos(d, d.lucia, tarea_id))) == antes
        # Su propia agencia sí puede, y solo marca lo suyo.
        r = await Cliente(d.http, d.a2).post(f"/calendario/tareas/{tarea_id}/avisos-leidos")
        assert r.status_code == 200
        assert len(_sin_leer(await _avisos(d, d.lucia, tarea_id))) == antes
    correr(prueba)


# ---------------------------------------------------------------------------
# Con qué comparar (26/11/2026): cuánto mide cada imagen
# ---------------------------------------------------------------------------
# Ivan: «la comparativa termina siendo a trasmano: podés comparar una imagen
# de un triple o de un doble de una categoría con un material genérico». La
# revisión compara cada pieza con la anterior de su misma medida; para eso el
# detalle de la tarjeta dice cuánto mide cada imagen guardada, sin que la
# pantalla tenga que pedir ninguna.

def test_el_detalle_dice_cuanto_mide_cada_imagen_guardada():
    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        # Un triple (390×240) y un slider (1200×179); y una «imagen» que dice
        # ser JPG pero no dice su tamaño (las de prueba de este archivo).
        files = []
        for i, datos in enumerate((_jpeg_de_verdad(390, 240), _jpeg_de_verdad(1200, 179), JPEG)):
            files += [("imagenes", (f"i{i}.jpg", datos, "image/jpeg")), ("miniaturas", (f"m{i}.jpg", JPEG, "image/jpeg"))]
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data={"versionId": f"ve-md-{d.sufijo}"}, files=files)
        assert r.status_code == 201, r.text
        imagenes = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["imagenes"]
        assert [(im.get("ancho"), im.get("alto")) for im in imagenes] == [(390, 240), (1200, 179), (None, None)]
        # La agencia ve lo mismo de lo suyo.
        imagenes = (await _detalle(a1, tarea_id))["fases"][0]["versiones"][0]["imagenes"]
        assert [im.get("ancho") for im in imagenes] == [390, 1200, None]
    correr(prueba)


# ---------------------------------------------------------------------------
# Los nombres de lo que sube la agencia y el SKU (02/12/2026)
# ---------------------------------------------------------------------------
# Ivan: «los nombres de los archivos deben ser descriptivos realmente de lo que
# son esos banners: automáticamente tenés que crearle las medidas, asignarlo al
# tamaño que dé y ponerle el nombre del tipo de banner. Además, si son una
# tarea de destacados, OBLIGADAMENTE DEBEN PONER EL SKU del producto: si no
# ponen el SKU no pueden avanzar ni hacer el envío». Lo puro (los nombres, el
# reparto, el renombrado del ZIP) está en test_nombres_de_archivos.py y
# test_materiales.py; acá, de punta a punta con la API.

def _png_de_verdad(ancho, alto) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (ancho, alto), "navy").save(buf, "PNG")
    return buf.getvalue()


async def _mandar_archivos(cliente, tarea_id, version_id, *, sueltas=(), zip_=None, archivos=None, ya_subidas=None,
                           link=None):
    """Un envío como lo arma la pantalla desde el 02/12/2026: cada suelta con
    la imagen achicada, su miniatura y la cabecera del original (vacía si no
    hay), más la lista `archivos` (si se pasa: una pantalla de antes no la
    manda)."""
    data = {"versionId": version_id}
    if archivos is not None:
        data["archivos"] = json.dumps(archivos)
    if ya_subidas is not None:
        data["zipYaSubidas"] = ya_subidas
    if link:
        data["link"] = link
    files = []
    for i, (grande, cabecera) in enumerate(sueltas):
        files += [("imagenes", (f"imagen-{i + 1}.jpg", grande, "image/jpeg")),
                  ("miniaturas", (f"miniatura-{i + 1}.jpg", _jpeg_de_verdad(64, 48), "image/jpeg")),
                  ("cabeceras", (f"cabecera-{i + 1}", cabecera or b"", "application/octet-stream"))]
    if zip_ is not None:
        files.append(("zip", (zip_[0], zip_[1], "application/zip")))
    return await cliente.post(f"/calendario/tareas/{tarea_id}/versiones", data=data, files=files or None)


async def _sumar_archivos(cliente, version_id, sueltas, archivos=None):
    data = {"nota": ""}
    if archivos is not None:
        data["archivos"] = json.dumps(archivos)
    files = []
    for i, (grande, cabecera) in enumerate(sueltas):
        files += [("imagenes", (f"sumada-{i + 1}.jpg", grande, "image/jpeg")),
                  ("miniaturas", (f"miniatura-{i + 1}.jpg", _jpeg_de_verdad(64, 48), "image/jpeg")),
                  ("cabeceras", (f"cabecera-{i + 1}", cabecera or b"", "application/octet-stream"))]
    return await cliente.post(f"/calendario/versiones/{version_id}/archivos", data=data, files=files)


async def _pedir_destacados(d):
    return await _pedir_banners(d, d.lider, tipo="destacados", opciones=[], detalles={})


async def _configurar(cliente, d, tarea_id, **cambios):
    """«Editar» la tarjeta con lo que ya tiene, más `cambios` (pideSku)."""
    det = await _detalle(Cliente(d.http, d.lider), tarea_id)
    cuerpo = {"tipoPieza": det["tipoPieza"], "brief": det["brief"], "aprobadores": det["aprobadores"] or [d.lider.id],
              "fases": [{"id": f["id"], "nombre": f["nombre"]} for f in det["fases"]], **cambios}
    return await cliente.put(f"/calendario/tareas/{tarea_id}/entregas", json=cuerpo)


def _accion(d) -> str:
    """La acción de las tarjetas de prueba como va en los nombres (31/12/2026):
    «Ciberlunes <sufijo>», limpia."""
    return f"Ciberlunes-{d.sufijo}"


def _mes(d) -> str:
    """El mes de la acción de las tarjetas de prueba, como va en los nombres."""
    return f"{d.ciber.desde:%Y-%m}"


def _del_zip(d, material="BANNER") -> str:
    return f"{material}_{_accion(d)}_{_mes(d)}_envio-{d.hoy:%d-%m-%Y}.zip"


_NO_SEGUIA = "No seguía la nomenclatura: no empieza con el material (BANNER, DESTACADO, EMM…)."


def test_la_entrega_les_pone_nombre_a_los_archivos(monkeypatch):
    """La nomenclatura (31/12/2026, Ivan: «el nombre de cada banner tendría que
    ser slider / la acción / 2026 octubre»). Un pedido de Header y Checkout; un
    ZIP con un archivo de Photoshop, uno con la nomenclatura y una fuente, y una
    suelta con la nomenclatura escrita a su manera y la cabecera de su
    original. Lo que no dice qué pieza es no sale hasta que se elige; con la
    pieza elegida, el ZIP se guarda renombrado (con sus carpetas) y con el
    nombre de la tarjeta; el detalle trae, al equipo y a la agencia, cada
    archivo con su nombre, el original, la medida, la pieza y su control, y
    cada imagen dice de qué archivo es."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        acc, mes = _accion(d), _mes(d)
        assert (await _detalle(a1, tarea_id))["tarea"]["nomenclatura"] == {
            "material": "BANNER", "accion": acc, "mes": mes}
        zip_ = _zip_de_prueba({"Banners/Artboard 1.png": _png_de_verdad(1920, 416),
                               "BANNER-HEADER-MOBILE_Ciberlunes_2026-11.jpg": _jpeg_de_verdad(640, 260),
                               "fuentes/Gotham.otf": b"una fuente"})
        # La suelta: el checkout de 412x157 (no se achica), y la cabecera de su original, un PNG.
        version = f"ve-nom-{d.sufijo}"
        suelta = [(_jpeg_de_verdad(412, 157), _png_de_verdad(412, 157)[:4096])]
        fila = {"parte": 0, "nombre": "banner checkout ciberlunes 2026 octubre.png", "ancho": 412, "alto": 157}

        # El de Photoshop no dice qué pieza es: así no sale, y no queda nada.
        r = await _mandar_archivos(a1, tarea_id, version, sueltas=suelta, zip_=("Archivo final (3).zip", zip_),
                                   ya_subidas="[]", archivos=[fila])
        assert r.status_code == 422 and r.json()["detail"] == (
            "«Artboard 1.png» no sigue la nomenclatura: elegí qué pieza es (o renombralo como dice «Nomenclatura», "
            "en el tablero)."), r.text
        assert (await _detalle(lider, tarea_id))["fases"][0]["versiones"] == []

        # Con la pieza elegida, sale; los que seguían la nomenclatura quedan
        # con la acción y el mes de la tarjeta.
        r = await _mandar_archivos(a1, tarea_id, version, sueltas=suelta, zip_=("Archivo final (3).zip", zip_),
                                   ya_subidas="[]", archivos=[fila, {"indice": 0, "pieza": "BANNER-HEADER-WEB"}])
        assert r.status_code == 201, r.text
        checkout, header = f"BANNER-CHECKOUT_{acc}_{mes}.png", f"Banners/BANNER-HEADER-WEB_{acc}_{mes}.png"
        mobile = f"BANNER-HEADER-MOBILE_{acc}_{mes}.jpg"
        mandados = r.json()["archivos"]
        assert mandados == [
            {"nombre": checkout, "sku": None, "pieza": "Checkout", "coincide": True, "codigo": "BANNER-CHECKOUT",
             "nomenclatura": {"ok": True, "codigo": "BANNER-CHECKOUT", "pieza": "Checkout", "problema": None,
                              "seguia": True, "renombrado": True, "avisoDePeso": None}},
            {"nombre": header, "sku": None, "pieza": "Header (web)", "coincide": True, "codigo": "BANNER-HEADER-WEB",
             "nomenclatura": {"ok": False, "codigo": "BANNER-HEADER-WEB", "pieza": "Header (web)",
                              "problema": _NO_SEGUIA, "seguia": False, "renombrado": True, "avisoDePeso": None}},
            {"nombre": mobile, "sku": None, "pieza": "Header (mobile)", "coincide": True,
             "codigo": "BANNER-HEADER-MOBILE",
             "nomenclatura": {"ok": True, "codigo": "BANNER-HEADER-MOBILE", "pieza": "Header (mobile)",
                              "problema": None, "seguia": True, "renombrado": True, "avisoDePeso": None}},
        ]
        assert {k: r.json()["zip"][k] for k in ("nombre", "nombreOriginal", "renombrado", "sumadas")} == {
            "nombre": _del_zip(d), "nombreOriginal": "Archivo final (3).zip", "renombrado": True, "sumadas": 2}

        # El ZIP guardado (lo que baja «Bajar el ZIP») ya tiene los nombres
        # nuevos, con sus carpetas; la fuente, como vino; el contenido, igual.
        r = await lider.get(f"/calendario/versiones/{version}/zip")
        assert r.status_code == 200 and quote(_del_zip(d), safe="") in r.headers["content-disposition"]
        with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
            assert [i.filename for i in zf.infolist()] == [header, mobile, "fuentes/Gotham.otf"]
            assert zf.testzip() is None
            assert zf.read(mobile) == _jpeg_de_verdad(640, 260)
            assert zf.read("fuentes/Gotham.otf") == b"una fuente"

        # El detalle, al equipo y a la agencia (con las mismas reglas que las
        # imágenes), con el control de cada archivo para quien revisa: lo mismo
        # que se le dijo a la agencia al mandar.
        for c in (lider, a1):
            det = await _detalle(c, tarea_id)
            v = det["fases"][0]["versiones"][0]
            assert [(a["nombre"], a["original"], a["origen"], a["clase"], a["ancho"], a["alto"], a["pieza"],
                     a["coincide"], a["sku"]) for a in v["archivos"]] == [
                (checkout, fila["nombre"], "suelta", "imagen", 412, 157, "Checkout", True, None),
                (header, "Banners/Artboard 1.png", "zip", "imagen", 1920, 416, "Header (web)", True, None),
                (mobile, "BANNER-HEADER-MOBILE_Ciberlunes_2026-11.jpg", "zip", "imagen", 640, 260, "Header (mobile)",
                 True, None),
            ]
            assert [a["nomenclatura"] for a in v["archivos"]] == [m["nomenclatura"] for m in mandados]
            # La suelta y las dos que sacó el servidor del ZIP, cada una con su archivo.
            assert [im["archivo"] for im in v["imagenes"]] == [a["id"] for a in v["archivos"]]
            assert (v["zip"]["nombre"], v["zip"]["nombreOriginal"], v["zip"]["renombrado"]) == (
                _del_zip(d), "Archivo final (3).zip", True)
            assert det["pideSku"] is False and det["pideSkuFijo"] is False
            assert det["tarea"]["nombreBase"] == "Banners"
        # Otra agencia no ve nada de esto (ni la tarjeta).
        assert (await Cliente(d.http, d.b1).get(f"/calendario/tareas/{tarea_id}/entregas")).status_code == 404

        # Los envíos de antes (sin archivos anotados): la lista vacía y las imágenes sin archivo.
        async with d.Sesion() as s:
            await s.execute(delete(CalendarioVersionArchivo).where(CalendarioVersionArchivo.version_id == version))
            await s.commit()
        v = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]
        assert v["archivos"] == [] and [im["archivo"] for im in v["imagenes"]] == [None, None, None]
    correr(prueba)


def test_la_ficha_de_cada_archivo_dice_su_tipo_y_lo_que_pesa_el_original(monkeypatch):
    """Ivan (31/12/2026): «tenemos que ver la información del archivo: si es
    JPG, PNG, SVG, cuánto mide, cuánto pesa. Es información que precisamos sí
    o sí porque muchas veces eso llega mal». Cada archivo guarda lo que pesa el
    ORIGINAL y su tipo: de una suelta, el peso que dice el navegador y el tipo
    real por su cabecera (un JPG que se llama .png es un JPG); sin cabecera
    (un SVG), el que dice el navegador. Del ZIP, el peso de su índice y el
    tipo real o el de la extensión. Lo ven el equipo y la agencia; lo sumado
    también la trae, y los archivos de antes vuelven sin ficha (null)."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        png, pdf = _png_de_verdad(1920, 416), _pdf_de_prueba(1)
        zip_ = _zip_de_prueba({"Banners/Artboard 1.png": png, "folleto.pdf": pdf, "fuente.otf": b"x"})
        version = f"ve-fi-{d.sufijo}"
        checkout = _jpeg_de_verdad(412, 157)
        r = await _mandar_archivos(
            a1, tarea_id, version, sueltas=[(checkout, checkout)], zip_=("final.zip", zip_), ya_subidas="[]",
            archivos=[{"parte": 0, "nombre": "check.png", "ancho": 412, "alto": 157, "peso": 48_213,
                       "tipo": "image/png", "pieza": "BANNER-CHECKOUT"},
                      # Sus nombres no siguen la nomenclatura: van con la pieza elegida.
                      {"indice": 0, "pieza": "BANNER-HEADER-WEB"}, {"indice": 1, "pieza": "KV"}],
        )
        assert r.status_code == 201, r.text
        # Un SVG que les faltó, sumado al mismo envío: sin cabecera, el tipo del navegador.
        r = await _sumar_archivos(a1, version, [(_jpeg_de_verdad(640, 260), None)], [
            {"parte": 0, "nombre": "header mobile.svg", "ancho": 640, "alto": 260, "peso": 3_100,
             "tipo": "image/svg+xml", "pieza": "BANNER-HEADER-MOBILE"}])
        assert r.status_code == 201, r.text
        esperado = [
            ("check.png", "image/jpeg", 48_213, 412, 157),
            ("Banners/Artboard 1.png", "image/png", len(png), 1920, 416),
            ("folleto.pdf", "application/pdf", len(pdf), None, None),
            ("header mobile.svg", "image/svg+xml", 3_100, 640, 260),
        ]
        for c in (lider, a1):
            v = (await _detalle(c, tarea_id))["fases"][0]["versiones"][0]
            assert [(a["original"], a["tipo"], a["peso"], a["ancho"], a["alto"]) for a in v["archivos"]] == esperado

        # Una pantalla de antes no manda ni el peso ni el tipo: el tipo sale
        # igual (de la cabecera o, sin ella, de la extensión) y el peso queda
        # sin saber.
        tarea_2, _ = await _pedir_banners(d, d.lider)
        r = await _mandar_archivos(a1, tarea_2, f"ve-fi2-{d.sufijo}", sueltas=[(checkout, None)],
                                   archivos=[{"parte": 0, "nombre": "checkout.webp", "ancho": 412, "alto": 157,
                                              "pieza": "BANNER-CHECKOUT"}])
        assert r.status_code == 201, r.text
        v = (await _detalle(lider, tarea_2))["fases"][0]["versiones"][0]
        assert [(a["tipo"], a["peso"]) for a in v["archivos"]] == [("image/webp", None)]

        # Los archivos de antes del 31/12/2026: sin peso ni tipo (la tarjeta muestra «—»).
        async with d.Sesion() as s:
            await s.execute(update(CalendarioVersionArchivo).where(CalendarioVersionArchivo.version_id == version)
                            .values(peso=None, tipo_mime=None))
            await s.commit()
        v = (await _detalle(a1, tarea_id))["fases"][0]["versiones"][0]
        assert [(a["tipo"], a["peso"]) for a in v["archivos"]] == [(None, None)] * 4
        assert [a["ancho"] for a in v["archivos"]] == [412, 1920, None, 640]
    correr(prueba)


def test_una_pantalla_de_antes_nombra_como_antes(monkeypatch):
    """Sin la lista `archivos` (una pestaña abierta desde antes del
    31/12/2026) no hay a quién pedirle la pieza: se nombra como antes, por la
    medida («Header (web) 1920x416.png»), y el control de la nomenclatura del
    detalle queda en null (no se sabe)."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lider)
        zip_ = _zip_de_prueba({"Artboard 1.png": _png_de_verdad(1920, 416)})
        r = await _entregar(Cliente(d.http, d.a1), tarea_id, f"ve-ant-{d.sufijo}", zip_=("piezas.zip", zip_))
        assert r.status_code == 201, r.text
        assert r.json()["archivos"] == [
            {"nombre": "Header (web) 1920x416.png", "sku": None, "pieza": "Header (web)", "coincide": True}]
        assert r.json()["zip"]["nombre"] == f"{d.ciber.nombre} - Banners - {d.hoy:%d-%m-%Y}.zip"
        v = (await _detalle(Cliente(d.http, d.lider), tarea_id))["fases"][0]["versiones"][0]
        assert [(a["nombre"], a["nomenclatura"]) for a in v["archivos"]] == [("Header (web) 1920x416.png", None)]
    correr(prueba)


def test_entran_hasta_10_sueltas_y_con_mas_se_pide_un_zip(monkeypatch):
    """Ivan (31/12/2026): «hasta 10 imágenes está bueno que puedan subir. Más
    de 10, una carpeta comprimida». Con 11 no sale y dice que va en un ZIP;
    con 10, sí. El tope viaja a la pantalla."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        a1 = Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        assert (await _detalle(a1, tarea_id))["limites"]["imagenes"] == 10
        r = await _entregar(a1, tarea_id, f"ve-11-{d.sufijo}", imagenes=11)
        assert r.status_code == 422 and r.json()["detail"] == reglas.DEMASIADAS_SUELTAS, r.text
        assert "carpeta comprimida (ZIP)" in reglas.DEMASIADAS_SUELTAS
        assert (await _detalle(a1, tarea_id))["fases"][0]["versiones"] == []
        r = await _entregar(a1, tarea_id, f"ve-10-{d.sufijo}", imagenes=10)
        assert r.status_code == 201, r.text
        assert len((await _detalle(a1, tarea_id))["fases"][0]["versiones"][0]["imagenes"]) == 10
    correr(prueba)


def test_la_guia_de_la_nomenclatura_la_ven_el_equipo_y_la_agencia():
    """«Nomenclatura», en el tablero: la arma el servidor del catálogo, la
    misma tabla con la que controla lo que se sube."""
    from app.services import nomenclatura

    async def prueba(d):
        esperado = json.loads(json.dumps(nomenclatura.para_la_pantalla()))
        for quien in (d.a1, d.lider, d.lucia):
            r = await Cliente(d.http, quien).get("/calendario/nomenclatura")
            assert r.status_code == 200, r.text
            assert r.json() == esperado
        assert esperado["ejemplos"][0]["nombre"] == "BANNER-HEADER-WEB_Ciberlunes_2026-11.jpg"
    correr(prueba)


def test_en_destacados_sin_sku_no_se_manda(monkeypatch):
    """En Destacados cada archivo lleva el SKU del producto: sin él (o mal
    escrito, o con solo un link, o desde una pantalla de antes) no sale. Con
    el SKU, va en el nombre y lo ven el equipo y la agencia. Lo mismo en una
    tarjeta de Banners que el equipo marcó «pide SKU». Desde el 31/12/2026 va
    en el nombre de la nomenclatura («…_SKU580735») y el que ya lo trae en el
    nombre no lo tiene que escribir."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_destacados(d)
        acc, mes = _accion(d), _mes(d)
        det = await _detalle(a1, tarea_id)
        assert det["pideSku"] is True and det["pideSkuFijo"] is True and det["tarea"]["nombreBase"] == "Destacados"
        assert det["tarea"]["nomenclatura"]["material"] == "DESTACADO"
        suelta = [(_jpeg_de_verdad(600, 600), _png_de_verdad(600, 600)[:4096])]
        fila = {"parte": 0, "nombre": "producto.png", "ancho": 600, "alto": 600, "pieza": "DESTACADO"}
        version = f"ve-dst-{d.sufijo}"

        r = await _mandar_archivos(a1, tarea_id, version, sueltas=suelta, archivos=[fila])
        assert r.status_code == 422 and r.json()["detail"] == (
            "Falta el SKU de «producto.png»: en esta tarjeta cada archivo lleva el SKU del producto."), r.text
        r = await _mandar_archivos(a1, tarea_id, version, sueltas=suelta, archivos=[{**fila, "sku": "58O735"}])
        assert r.status_code == 422 and r.json()["detail"] == "«58O735» no es un SKU: son solo números (de 4 a 8)"
        r = await _mandar_archivos(a1, tarea_id, version, link="https://we.tl/t-AbCdEf12", archivos=[])
        assert r.status_code == 422 and r.json()["detail"] == reglas.SKU_SOLO_LINK
        r = await _mandar_archivos(a1, tarea_id, version, sueltas=suelta)
        assert r.status_code == 422 and r.json()["detail"] == reglas.SKU_RECARGAR
        # Del ZIP, todas sus imágenes, PDF y videos (también lo que no pasa a la ronda).
        zip_ = _zip_de_prueba({"a.png": _png_de_verdad(300, 300), "folleto.pdf": _pdf_de_prueba(1),
                               "spot.mov": b"un video", "fuente.otf": b"x"})
        con_sku = [{**fila, "sku": "580735"}, {"indice": 0, "sku": "580736", "pieza": "DESTACADO"}]
        r = await _mandar_archivos(a1, tarea_id, version, sueltas=suelta, zip_=("destacados.zip", zip_),
                                   archivos=con_sku)
        assert r.status_code == 422 and r.json()["detail"] == (
            "Falta el SKU de «folleto.pdf» y «spot.mov»: en esta tarjeta cada archivo lleva el SKU del producto.")
        # Con el SKU pero sin decir qué pieza son, tampoco.
        r = await _mandar_archivos(a1, tarea_id, version, sueltas=suelta, zip_=("destacados.zip", zip_),
                                   archivos=con_sku + [{"indice": 1, "sku": "580737"}, {"indice": 2, "sku": "17780"}])
        assert r.status_code == 422 and r.json()["detail"] == (
            "«folleto.pdf» y «spot.mov» no siguen la nomenclatura: elegí qué pieza es cada uno (o renombralos como "
            "dice «Nomenclatura», en el tablero).")
        assert (await _detalle(lider, tarea_id))["fases"][0]["versiones"] == []
        con_sku += [{"indice": 1, "sku": "580737", "pieza": "DESTACADO"},
                    {"indice": 2, "sku": " 17780 ", "pieza": "DESTACADO"}]
        r = await _mandar_archivos(a1, tarea_id, version, sueltas=suelta, zip_=("destacados.zip", zip_),
                                   archivos=con_sku)
        assert r.status_code == 201, r.text
        esperado = [(f"DESTACADO_{acc}_{mes}_SKU580735.png", "580735"), (f"DESTACADO_{acc}_{mes}_SKU580736.png", "580736"),
                    (f"DESTACADO_{acc}_{mes}_SKU580737.pdf", "580737"), (f"DESTACADO_{acc}_{mes}_SKU17780.mov", "17780")]
        assert [(a["nombre"], a["sku"]) for a in r.json()["archivos"]] == esperado
        for c in (lider, a1):
            v = (await _detalle(c, tarea_id))["fases"][0]["versiones"][0]
            assert [(a["nombre"], a["sku"]) for a in v["archivos"]] == esperado
        r = await lider.get(f"/calendario/versiones/{version}/zip")
        with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
            assert [i.filename for i in zf.infolist()] == [n for n, _ in esperado[1:]] + ["fuente.otf"]

        # Una de Banners que el equipo marcó «pide SKU»: lo mismo. Y el SKU
        # puede venir en el nombre de la nomenclatura.
        banners, _ = await _pedir_banners(d, d.lider)
        assert (await _configurar(lider, d, banners, pideSku=True)).status_code == 200
        otra = f"ve-dst2-{d.sufijo}"
        r = await _mandar_archivos(a1, banners, otra, sueltas=suelta, archivos=[{**fila, "pieza": "KV"}])
        assert r.status_code == 422 and "Falta el SKU de «producto.png»" in r.json()["detail"]
        r = await _mandar_archivos(a1, banners, otra, sueltas=suelta, archivos=[
            {"parte": 0, "nombre": "KV_Ciberlunes_2026-11_SKU063009.png", "ancho": 600, "alto": 600}])
        assert r.status_code == 201, r.text
        assert (r.json()["archivos"][0]["nombre"], r.json()["archivos"][0]["sku"]) == (
            f"KV_{acc}_{mes}_SKU063009.png", "063009")
    correr(prueba)


def test_sumar_archivos_tambien_pide_el_sku_y_no_repite_nombres(monkeypatch):
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_destacados(d)
        acc, mes = _accion(d), _mes(d)
        suelta = [(_jpeg_de_verdad(600, 600), _png_de_verdad(600, 600)[:4096])]
        fila = {"parte": 0, "nombre": "producto.png", "ancho": 600, "alto": 600, "sku": "580735", "pieza": "DESTACADO"}
        version = f"ve-sum-{d.sufijo}"
        assert (await _mandar_archivos(a1, tarea_id, version, sueltas=suelta, archivos=[fila])).status_code == 201

        r = await _sumar_archivos(a1, version, suelta)
        assert r.status_code == 422 and r.json()["detail"] == reglas.SKU_RECARGAR
        r = await _sumar_archivos(a1, version, suelta, [{**fila, "sku": ""}])
        assert r.status_code == 422 and "Falta el SKU de «producto.png»" in r.json()["detail"]
        r = await _sumar_archivos(a1, version, suelta, [{"indice": 0, "sku": "580735"}])
        assert r.status_code == 422 and r.json()["detail"] == reglas.ARCHIVOS_MAL
        # Sin decir qué pieza es, tampoco (31/12/2026, la nomenclatura).
        r = await _sumar_archivos(a1, version, suelta, [{**fila, "pieza": None}])
        assert r.status_code == 422 and r.json()["detail"].startswith("«producto.png» no sigue la nomenclatura")
        # El mismo producto otra vez: no repite el nombre que ya tiene el envío.
        r = await _sumar_archivos(a1, version, suelta, [fila])
        assert r.status_code == 201, r.text
        assert r.json()["archivos"] == [{
            "nombre": f"DESTACADO_{acc}_{mes}_SKU580735_2.png", "sku": "580735", "pieza": "Destacados",
            "coincide": None, "codigo": "DESTACADO",
            "nomenclatura": {"ok": False, "codigo": "DESTACADO", "pieza": "Destacados", "problema": _NO_SEGUIA,
                             "seguia": False, "renombrado": True, "avisoDePeso": None}}]
        v = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]
        assert [a["nombre"] for a in v["archivos"]] == [
            f"DESTACADO_{acc}_{mes}_SKU580735.png", f"DESTACADO_{acc}_{mes}_SKU580735_2.png"]
        assert [im["archivo"] for im in v["imagenes"]] == [a["id"] for a in v["archivos"]]
    correr(prueba)


def test_pide_sku_lo_marca_el_equipo():
    """«Editar» lo prende y lo apaga en una de Banners; en Destacados no se
    apaga (lo pide el tipo); una cuenta externa no llega (el 403 de siempre);
    una pantalla de antes, sin `pideSku`, no lo cambia."""
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        banners, _ = await _pedir_banners(d, d.lider)
        assert (await _detalle(lider, banners))["pideSku"] is False
        assert (await _configurar(lider, d, banners, pideSku=True)).status_code == 200
        assert (await _detalle(lider, banners))["pideSku"] is True
        assert (await _configurar(lider, d, banners)).status_code == 200      # sin pideSku: no cambia
        assert (await _detalle(lider, banners))["pideSku"] is True
        assert (await _configurar(lider, d, banners, pideSku=False)).status_code == 200
        det = await _detalle(lider, banners)
        assert det["pideSku"] is False and det["pideSkuFijo"] is False
        # La agencia no lo toca.
        r = await _configurar(Cliente(d.http, d.a1), d, banners, pideSku=True)
        assert r.status_code == 403
        assert (await _detalle(lider, banners))["pideSku"] is False

        destacados, _ = await _pedir_destacados(d)
        assert (await _configurar(lider, d, destacados, pideSku=False)).status_code == 200
        det = await _detalle(lider, destacados)
        assert det["pideSku"] is True and det["pideSkuFijo"] is True
    correr(prueba)


def test_una_imagen_que_no_mide_ni_pesa_lo_que_debe_avisa_y_no_frena(monkeypatch):
    """El nombre dice que es el Header web, mide 728x90 y el original pesa
    1,4 MB: sale igual (mandar por partes o un boceto es lo normal; el peso no
    tiene tope, Ivan 31/12/2026), avisado a la agencia y a quien revisa, con el
    porqué en palabras."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lider)
        acc, mes = _accion(d), _mes(d)
        r = await _mandar_archivos(
            Cliente(d.http, d.a1), tarea_id, f"ve-728-{d.sufijo}",
            sueltas=[(_jpeg_de_verdad(728, 90), _jpeg_de_verdad(728, 90)[:4096])],
            archivos=[{"parte": 0, "nombre": "BANNER-HEADER-WEB_Ciberlunes_2026-11.jpg", "ancho": 728, "alto": 90,
                       "peso": 1_468_006}],
        )
        assert r.status_code == 201, r.text
        de_peso = "Pesa 1,4 MB; para un banner web lo recomendable es menos de 500 KB. Se puede mandar igual."
        problema = f"Mide 728×90 y BANNER-HEADER-WEB va en 1920×416. {de_peso}"
        assert r.json()["archivos"] == [{
            "nombre": f"BANNER-HEADER-WEB_{acc}_{mes}.jpg", "sku": None, "pieza": "Header (web)", "coincide": False,
            "codigo": "BANNER-HEADER-WEB",
            "nomenclatura": {"ok": False, "codigo": "BANNER-HEADER-WEB", "pieza": "Header (web)", "problema": problema,
                             "seguia": True, "renombrado": True, "avisoDePeso": de_peso}}]
        # Quien revisa ve lo mismo (el peso del original quedó guardado con el archivo).
        v = (await _detalle(Cliente(d.http, d.lider), tarea_id))["fases"][0]["versiones"][0]
        assert v["archivos"][0]["coincide"] is False and v["archivos"][0]["nomenclatura"]["problema"] == problema
        assert v["archivos"][0]["nomenclatura"]["avisoDePeso"] == de_peso and v["archivos"][0]["peso"] == 1_468_006
    correr(prueba)


def test_la_medida_de_una_suelta_sale_del_original(monkeypatch):
    """El servidor no tiene el original de una suelta (se sube achicada): lo
    mide por su cabecera, controlada contra la guardada. Una cabecera que no
    es de esa imagen se ignora y vale lo que midió el navegador, si cierra."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lider)
        acc, mes = _accion(d), _mes(d)
        achicada = _jpeg_de_verdad(1600, 347)
        header = {"pieza": "BANNER-HEADER-WEB"}
        r = await _mandar_archivos(
            Cliente(d.http, d.a1), tarea_id, f"ve-org-{d.sufijo}",
            sueltas=[(achicada, _png_de_verdad(1920, 416)[:4096]), (achicada, _png_de_verdad(1080, 1080)[:4096]),
                     (achicada, None)],
            archivos=[{"parte": 0, "nombre": "header.png", "ancho": 1920, "alto": 416, **header},
                      {"parte": 1, "nombre": "header 2.jpg", "ancho": 1920, "alto": 416, **header},
                      {"parte": 2, "nombre": "header 3.jpg", "ancho": 1080, "alto": 1080, **header}],
        )
        assert r.status_code == 201, r.text
        assert [(a["nombre"], a["pieza"], a["coincide"]) for a in r.json()["archivos"]] == [
            (f"BANNER-HEADER-WEB_{acc}_{mes}.png", "Header (web)", True),
            (f"BANNER-HEADER-WEB_{acc}_{mes}.jpg", "Header (web)", True),
            # Ni cabecera, ni chica, ni lo declarado cierra: sin medir, no se sabe si mide bien.
            (f"BANNER-HEADER-WEB_{acc}_{mes}_2.jpg", "Header (web)", None),
        ]
    correr(prueba)


def _cifrar(datos: bytes, nombre: str) -> bytes:
    """Prende el bit de cifrado de `nombre` (como test_materiales.py)."""
    import struct

    b = bytearray(datos)
    n = nombre.encode("ascii")
    for firma, flags_en, largo_en, nombre_en in ((b"PK\x03\x04", 6, 26, 30), (b"PK\x01\x02", 8, 28, 46)):
        i = b.find(firma)
        while i != -1:
            largo = struct.unpack_from("<H", b, i + largo_en)[0]
            if b[i + nombre_en:i + nombre_en + largo] == n:
                struct.pack_into("<H", b, i + flags_en, struct.unpack_from("<H", b, i + flags_en)[0] | 0x1)
            i = b.find(firma, i + 4)
    return bytes(b)


def test_un_zip_con_contrasena_se_guarda_como_vino(monkeypatch):
    """Si algo del ZIP tiene contraseña no se puede renombrar sin romperlo: se
    guarda como vino, la entrega sale y la tarjeta lo dice (los nombres
    nuevos igual quedan anotados). Sin filas en `archivos` (la pantalla no
    pudo pedir nada) alcanza con que los nombres sigan la nomenclatura."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        acc, mes = _accion(d), _mes(d)
        header, secreto = "BANNER-HEADER-WEB_Ciberlunes_2026-11.png", "KV_Ciberlunes_2026-11_secreto.jpg"
        zip_ = _cifrar(_zip_de_prueba({header: _png_de_verdad(1920, 416), secreto: _jpeg_de_verdad()}), secreto)
        version = f"ve-cif-{d.sufijo}"
        r = await _mandar_archivos(a1, tarea_id, version, zip_=("cerrado.zip", zip_), archivos=[])
        assert r.status_code == 201, r.text
        assert r.json()["zip"]["renombrado"] is False and r.json()["zip"]["sumadas"] == 1
        assert (await lider.get(f"/calendario/versiones/{version}/zip")).content == zip_
        v = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]
        assert v["zip"]["renombrado"] is False
        assert [(a["nombre"], a["original"]) for a in v["archivos"]] == [
            (f"BANNER-HEADER-WEB_{acc}_{mes}.png", header), (f"KV_{acc}_{mes}_secreto.jpg", secreto)]
        # Lo que no dice qué pieza es, sin filas, no sale (y dice cuál es).
        zip_ = _zip_de_prueba({"Artboard 1.png": _png_de_verdad(1920, 416)})
        r = await _mandar_archivos(a1, tarea_id, f"ve-cif2-{d.sufijo}", zip_=("otro.zip", zip_), archivos=[])
        assert r.status_code == 422 and r.json()["detail"].startswith("«Artboard 1.png» no sigue la nomenclatura")
    correr(prueba)


# ---------------------------------------------------------------------------
# Imagen por imagen (0142, 31/12/2026)
# ---------------------------------------------------------------------------
# Ivan: «Podemos tener imágenes que estén bien y otras que estén mal (…)
# Aprobar por imagen y no tanto por tarea entregada (…) Lo que estaba bien se
# sigue arrastrando en los siguientes envíos, y la agencia puede sustituir los
# que estaban mal, pero manteniendo siempre el histórico de esos que estaban
# mal (…) con el botoncito de un reloj, dentro de esa imagen, veo el histórico
# de esa imagen».

def _zip_de_las_tres(color="navy") -> bytes:
    """Las tres piezas de _pedir_banners: Header (web) 1920×416, Header
    (mobile) 640×260 y Checkout 412×157 (el servidor las mide y las nombra)."""
    return _zip_de_prueba({"web.png": _png_de_verdad(1920, 416), "mobile.jpg": _jpeg_de_verdad(640, 260, color),
                           "checkout.jpg": _jpeg_de_verdad(412, 157, color)})


def _por_pieza(version: dict) -> dict:
    """{pieza: archivo} de lo que mandó el envío y de lo arrastrado."""
    return {a["pieza"]: a for a in version["archivos"] + version.get("arrastrados", [])}


def _imagen_de(version: dict, archivo_id: str) -> str:
    imagenes = version["imagenes"] + [im for a in version.get("arrastrados", []) for im in a["imagenes"]]
    return next(im["id"] for im in imagenes if im["archivo"] == archivo_id)


async def _decidir_por_imagen(cliente, version_id, decision, veredictos, *, marcas=(), comentario=None):
    cuerpo = {"decision": decision, "marcas": list(marcas),
              "veredictos": [{"archivoId": a, "veredicto": v, "comentario": c} for a, (v, c) in veredictos.items()]}
    if comentario:
        cuerpo["comentario"] = comentario
    return await cliente.post(f"/calendario/versiones/{version_id}/decision", json=cuerpo)


def test_imagen_por_imagen_lo_aprobado_se_arrastra_y_cada_pieza_guarda_su_historia(monkeypatch):
    """El ejemplo de Ivan con las tres piezas del pedido. Primer envío: el
    Header (web) con una marca, el Header (mobile) con un comentario y el
    Checkout aprobado. A la agencia le llega qué quedó aprobado y qué no; manda
    solo los dos Header y el Checkout pasa solo, aprobado y con su imagen de
    antes. Segundo envío: el web queda aprobado y el mobile vuelve. Tercero:
    solo el mobile; se aprueba todo y termina. La historia de cada pieza tiene
    cada vez que se mandó, con lo que se dijo; la ve también la agencia."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        lucia, a1, b1 = Cliente(d.http, d.lucia), Cliente(d.http, d.a1), Cliente(d.http, d.b1)
        v1, v2, v3 = (f"ve-pi{i}-{d.sufijo}" for i in (1, 2, 3))
        r = await _entregar(a1, tarea_id, v1, zip_=("piezas.zip", _zip_de_las_tres()), ya_subidas="[]")
        assert r.status_code == 201, r.text
        assert r.json()["arrastrados"] == 0
        envio = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][0]
        piezas = _por_pieza(envio)
        assert sorted(piezas) == ["Checkout", "Header (mobile)", "Header (web)"]
        assert all(a["veredicto"] is None and a["anterior"] is None for a in envio["archivos"])
        assert envio["arrastrados"] == []
        web, mobile, checkout = (piezas[p]["id"] for p in ("Header (web)", "Header (mobile)", "Checkout"))
        marca = {"imagenId": _imagen_de(envio, web), "x": 0.3, "y": 0.4, "texto": "El logo más grande"}
        bien = {web: ("cambios", None), mobile: ("cambios", "El precio va en rojo"), checkout: ("aprobada", None)}

        # Las reglas: ninguna sin decir, marcas solo en las que tienen cambios,
        # la decisión que sale de los veredictos y la agencia no decide.
        sin_una = {k: bien[k] for k in (web, mobile)}
        r = await _decidir_por_imagen(lucia, v1, "cambios", sin_una, marcas=[marca])
        assert r.status_code == 422 and "Te falta decir qué pasa con 1 imagen" in r.json()["detail"], r.text
        r = await _decidir_por_imagen(lucia, v1, "cambios", {**bien, web: ("aprobada", None)}, marcas=[marca])
        assert r.status_code == 422 and "que está aprobada" in r.json()["detail"], r.text
        r = await _decidir_por_imagen(lucia, v1, "cambios", {**bien, mobile: ("cambios", " ")}, marcas=[marca])
        assert r.status_code == 422 and "Decí qué hay que cambiar" in r.json()["detail"], r.text
        r = await _decidir_por_imagen(lucia, v1, "avanzar", bien)
        assert r.status_code == 422 and "Hay imágenes con cambios" in r.json()["detail"], r.text
        r = await _decidir_por_imagen(lucia, v1, "cambios", {**bien, "ar-de-otro": ("aprobada", None)}, marcas=[marca])
        assert r.status_code == 422, r.text
        assert (await _decidir_por_imagen(a1, v1, "cambios", bien, marcas=[marca])).status_code == 403
        assert (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][0]["estado"] == "revision"

        r = await _decidir_por_imagen(lucia, v1, "cambios", bien, marcas=[marca])
        assert r.status_code == 200 and r.json()["resultado"] == "cambios", r.text
        # A la agencia: qué quedó aprobado y qué no, con lo que dijo cada uno.
        avisos = [n.mensaje for n in await _avisos(d, d.a1, tarea_id) if n.origen_ref.endswith(":cambios")]
        assert len(avisos) == 1 and avisos[0].startswith("Lucia Equipo revisó «"), avisos
        assert ("de los 3 que mandaste, 1 quedó aprobado y 2 necesitan cambios. "
                "Solo hace falta volver a mandar esos 2: lo aprobado queda como está.") in avisos[0]
        envio = (await _detalle(a1, tarea_id))["fases"][0]["versiones"][0]
        assert {a["pieza"]: (a["veredicto"], a["comentarioVeredicto"], a["veredictoPor"]) for a in envio["archivos"]} == {
            "Header (web)": ("cambios", None, d.lucia.id), "Header (mobile)": ("cambios", "El precio va en rojo", d.lucia.id),
            "Checkout": ("aprobada", None, d.lucia.id)}
        assert [m["texto"] for m in envio["marcas"]] == ["El logo más grande"]

        # Segundo envío: solo los dos Header. El Checkout pasa solo, aprobado,
        # con la imagen del primero (nada se vuelve a subir).
        zip2 = _zip_de_prueba({"web v2.png": _png_de_verdad(1920, 416), "mobile v2.jpg": _jpeg_de_verdad(640, 260, "red")})
        r = await _entregar(a1, tarea_id, v2, zip_=("v2.zip", zip2), ya_subidas="[]")
        assert r.status_code == 201, r.text
        assert r.json()["arrastrados"] == 1
        det = await _detalle(lucia, tarea_id)
        envio1, envio2 = det["fases"][0]["versiones"]
        piezas2 = _por_pieza(envio2)
        web2, mobile2, checkout2 = (piezas2[p]["id"] for p in ("Header (web)", "Header (mobile)", "Checkout"))
        assert (piezas2["Header (web)"]["anterior"], piezas2["Header (mobile)"]["anterior"]) == (web, mobile)
        assert [a["id"] for a in envio2["arrastrados"]] == [checkout2]
        arrastrado = envio2["arrastrados"][0]
        assert (arrastrado["arrastrado"], arrastrado["anterior"], arrastrado["veredicto"], arrastrado["veniaAprobada"],
                arrastrado["veredictoPor"]) == (True, checkout, "aprobada", True, d.lucia.id)
        assert [im["id"] for im in arrastrado["imagenes"]] == [_imagen_de(envio1, checkout)]
        assert len(envio2["imagenes"]) == 2  # las suyas: los dos Header

        # Lo arrastrado está aprobado: una marca encima no va, salvo que se reabra.
        marca_checkout = {"imagenId": _imagen_de(envio2, checkout2), "x": 0.5, "y": 0.5, "texto": "Otro color"}
        todo = {web2: ("aprobada", None), mobile2: ("cambios", "El botón más chico"), checkout2: ("aprobada", None)}
        r = await _decidir_por_imagen(lucia, v2, "cambios", todo, marcas=[marca_checkout])
        assert r.status_code == 422 and "que está aprobada" in r.json()["detail"], r.text
        r = await _decidir_por_imagen(lucia, v2, "cambios", todo)
        assert r.status_code == 200 and r.json()["resultado"] == "cambios", r.text
        avisos = [n.mensaje for n in await _avisos(d, d.a1, tarea_id) if n.origen_ref.endswith(":cambios")]
        assert len(avisos) == 2 and "de los 2 que mandaste, 1 quedó aprobado y 1 necesita cambios" in avisos[-1]
        assert "Ya van 2 de 3 aprobados." in avisos[-1]

        # Tercer envío: solo el mobile. Pasan solos el web (del segundo) y el
        # Checkout (que viene del primero).
        zip3 = _zip_de_prueba({"mobile final.jpg": _jpeg_de_verdad(640, 260, "green")})
        r = await _entregar(a1, tarea_id, v3, zip_=("v3.zip", zip3), ya_subidas="[]")
        assert r.status_code == 201 and r.json()["arrastrados"] == 2, r.text
        envio3 = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][2]
        piezas3 = _por_pieza(envio3)
        assert {p: (a["arrastrado"], a["anterior"]) for p, a in piezas3.items()} == {
            "Header (mobile)": (False, mobile2), "Header (web)": (True, web2), "Checkout": (True, checkout2)}
        assert [im["id"] for im in piezas3["Checkout"]["imagenes"]] == [_imagen_de(envio1, checkout)]
        assert [im["id"] for im in piezas3["Header (web)"]["imagenes"]] == [_imagen_de(envio2, web2)]
        r = await _decidir_por_imagen(lucia, v3, "aprobada", {a["id"]: ("aprobada", None) for a in piezas3.values()})
        assert r.status_code == 200 and r.json()["entrega"]["momento"] == "aprobada", r.text

        # La historia (el reloj): cada vez que se mandó el mobile, con lo que se dijo.
        for c in (lucia, a1):
            r = await c.get(f"/calendario/archivos/{piezas3['Header (mobile)']['id']}/historial")
            assert r.status_code == 200, r.text
            h = r.json()
            assert h["pieza"] == "Header (mobile)"
            assert [(e["envio"]["id"], e["archivo"]["arrastrado"], [x["veredicto"] for x in e["veredictos"]], e["esEste"])
                    for e in h["entradas"]] == [
                (v1, False, ["cambios"], False), (v2, False, ["cambios"], False), (v3, False, ["aprobada"], True)]
            assert [x["comentario"] for e in h["entradas"] for x in e["veredictos"]] == [
                "El precio va en rojo", "El botón más chico", None]
            if c is lucia:
                assert h["personas"][str(d.lucia.id)] == "Lucia Equipo"
        # El web: su marca, en el envío en que se puso; y que siguió aprobado.
        h = (await lucia.get(f"/calendario/archivos/{web}/historial")).json()
        assert [(e["envio"]["id"], e["archivo"]["arrastrado"]) for e in h["entradas"]] == [
            (v1, False), (v2, False), (v3, True)]
        assert [m["texto"] for m in h["entradas"][0]["marcas"]] == ["El logo más grande"]
        assert h["entradas"][1]["marcas"] == [] and len(h["entradas"][1]["imagenes"]) == 1
        # El Checkout: una sola imagen en toda su historia (nunca se volvió a mandar).
        h = (await lucia.get(f"/calendario/archivos/{piezas3['Checkout']['id']}/historial")).json()
        assert [(e["envio"]["id"], [x["venia"] for x in e["veredictos"]]) for e in h["entradas"]] == [
            (v1, [False]), (v2, [True, False]), (v3, [True, False])]
        assert {im["id"] for e in h["entradas"] for im in e["imagenes"]} == {_imagen_de(envio1, checkout)}
        # Otra agencia, ni la historia: el 404 de algo que no existe.
        assert (await b1.get(f"/calendario/archivos/{web}/historial")).status_code == 404
        assert (await lucia.get("/calendario/archivos/ar-no-existe/historial")).status_code == 404
    correr(prueba)


def test_imagen_por_imagen_con_cadena_y_reemplazo_elegido(monkeypatch):
    """Con dos aprobadores, cada uno deja sus veredictos y vale el último:
    Marca aprueba las tres y sigue Lucía, que le pide cambios al web. La
    agencia elige que el Checkout nuevo reemplaza al aprobado (lo vuelve a
    mandar a propósito): ese no se arrastra; el mobile, sí; y el web, que no
    vino, sigue esperando su reemplazo."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lider)
        lider, marca, lucia, a1 = (Cliente(d.http, u) for u in (d.lider, d.aprob2, d.lucia, d.a1))
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.aprob2.id, d.lucia.id], "fases": [{"nombre": "Entrega"}]})
        assert r.status_code == 200, r.text
        v1, v2 = f"ve-pc1-{d.sufijo}", f"ve-pc2-{d.sufijo}"
        assert (await _entregar(a1, tarea_id, v1, zip_=("piezas.zip", _zip_de_las_tres()), ya_subidas="[]")).status_code == 201
        piezas = _por_pieza((await _detalle(lider, tarea_id))["fases"][0]["versiones"][0])
        web, mobile, checkout = (piezas[p]["id"] for p in ("Header (web)", "Header (mobile)", "Checkout"))
        todas = {a: ("aprobada", None) for a in (web, mobile, checkout)}
        # A Lucía todavía no le toca; Marca aprueba todo y sigue la cadena.
        assert (await _decidir_por_imagen(lucia, v1, "aprobada", todas)).status_code == 403
        r = await _decidir_por_imagen(marca, v1, "aprobada", todas)
        assert r.status_code == 200 and r.json()["resultado"] == "revision", r.text
        envio = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][0]
        assert {a["veredictoPor"] for a in envio["archivos"]} == {d.aprob2.id}
        # Lucía le pide cambios al web, con el comentario general.
        r = await _decidir_por_imagen(lucia, v1, "cambios", {**todas, web: ("cambios", None)}, comentario="Falta el legal")
        assert r.status_code == 200 and r.json()["resultado"] == "cambios", r.text
        envio = (await _detalle(a1, tarea_id))["fases"][0]["versiones"][0]
        assert {a["pieza"]: (a["veredicto"], a["veredictoPor"]) for a in envio["archivos"]} == {
            "Header (web)": ("cambios", d.lucia.id), "Header (mobile)": ("aprobada", d.lucia.id),
            "Checkout": ("aprobada", d.lucia.id)}
        avisos = [n.mensaje for n in await _avisos(d, d.a1, tarea_id) if n.origen_ref.endswith(":cambios")]
        assert len(avisos) == 1 and "de los 3 que mandaste, 2 quedaron aprobados y 1 necesita cambios" in avisos[0]

        # La agencia manda un Checkout nuevo y dice que reemplaza al aprobado.
        checkout_nuevo = _jpeg_de_verdad(412, 157, "red")
        r = await _mandar_archivos(a1, tarea_id, v2, sueltas=[(checkout_nuevo, checkout_nuevo)], archivos=[
            {"parte": 0, "nombre": "checkout nuevo.jpg", "ancho": 412, "alto": 157, "pieza": "BANNER-CHECKOUT",
             "reemplaza": checkout}])
        assert r.status_code == 201 and r.json()["arrastrados"] == 1, r.text
        envio2 = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][1]
        assert [(a["pieza"], a["anterior"], a["veredicto"]) for a in envio2["archivos"]] == [("Checkout", checkout, None)]
        assert [(a["pieza"], a["anterior"]) for a in envio2["arrastrados"]] == [("Header (mobile)", mobile)]
        # Un `reemplaza` con otra forma no sale.
        r = await _mandar_archivos(a1, tarea_id, f"ve-pc3-{d.sufijo}", sueltas=[(checkout_nuevo, checkout_nuevo)],
                                   archivos=[{"parte": 0, "nombre": "x.jpg", "reemplaza": "no vale"}])
        assert r.status_code == 422, r.text
    correr(prueba)


def test_imagen_por_imagen_no_cambia_lo_de_antes(monkeypatch):
    """Sin veredictos (una pantalla de antes, o arrastrar la tarjeta) todo
    sigue como siempre: «Avanzar» no deja nada aprobado de a uno y el envío
    siguiente no arrastra nada (aunque lo nuevo igual queda en la historia de
    su pieza). Un envío sin archivos anotados (de antes del 02/12/2026, o solo
    un link) no se puede revisar de a uno."""
    _espiar_la_ia(monkeypatch)

    async def prueba(d):
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        lucia, a1 = Cliente(d.http, d.lucia), Cliente(d.http, d.a1)
        v1, v2 = f"ve-pa1-{d.sufijo}", f"ve-pa2-{d.sufijo}"
        zip_ = _zip_de_prueba({"web.png": _png_de_verdad(1920, 416)})
        assert (await _entregar(a1, tarea_id, v1, zip_=("kv.zip", zip_), ya_subidas="[]")).status_code == 201
        r = await _decidir(lucia, v1, "avanzar")
        assert r.status_code == 200 and r.json()["resultado"] == "avanzar", r.text
        envio = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][0]
        assert [a["veredicto"] for a in envio["archivos"]] == [None]
        avisos = [n.mensaje for n in await _avisos(d, d.a1, tarea_id) if n.origen_ref.endswith(":avanzar")]
        assert len(avisos) == 1 and "dio el OK a lo que mandaron" in avisos[0]
        r = await _entregar(a1, tarea_id, v2, zip_=("todo.zip", _zip_de_las_tres()), ya_subidas="[]")
        assert r.status_code == 201 and r.json()["arrastrados"] == 0, r.text
        envio1, envio2 = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"]
        assert envio2["arrastrados"] == []
        web_antes = envio1["archivos"][0]["id"]
        assert {a["pieza"]: a["anterior"] for a in envio2["archivos"]} == {
            "Header (web)": web_antes, "Header (mobile)": None, "Checkout": None}

        # Un envío con solo un link: los veredictos no tienen sobre qué.
        tarea_2, _ = await _pedir_banners(d, d.lucia)
        v_link = f"ve-pal-{d.sufijo}"
        assert (await _entregar_link(a1, tarea_2, v_link)).status_code == 201
        r = await _decidir_por_imagen(lucia, v_link, "aprobada", {})
        assert r.status_code == 422 and "no trae archivos" in r.json()["detail"], r.text
        r = await _decidir(lucia, v_link, "aprobada")
        assert r.status_code == 200 and r.json()["resultado"] == "aprobada", r.text
    correr(prueba)
