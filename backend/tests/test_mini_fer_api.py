"""Mini Fer (Ivan, 30/12/2026) de punta a punta, con la API y una base de verdad (TEST_DATABASE_URL).

Lo que se fija acá:
- Quién entra: su dueña y un admin para probar, cada uno con lo suyo. Otra persona, no. Ni el superadmin ve la bandeja
  ni la memoria de ella.
- La rutina: solo la cuenta de agente (clave fija, escuadron.contar, ni admin ni superadmin) lee la bandeja, contesta
  y deja resúmenes y borradores; ni la dueña ni un admin pueden hacer de rutina.
- El correo: un borrador se manda solo con «Mandar» confirmado en la pantalla, y solo el de su dueña (nunca el de una
  cuenta de prueba). Mandado, el texto se borra de la plataforma y queda la auditoría sin el texto.
- La memoria: la ve y la borra ella; otra persona no la ve.
- El superadmin le da y le saca Mini Fer a una persona, sin tocarle los permisos.

Necesita Postgres en la última migración; sin TEST_DATABASE_URL se saltea. Todo corre adentro de una transacción
que se deshace al final. Personas, mails y correos inventados.
"""
import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    import httpx
    from sqlalchemy import select, update
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.audit_log import AuditLog
    from app.models.mini_fer import MiniFerBandeja, MiniFerDuena, MiniFerRecuerdo
    from app.models.user import User
    from app.services import mini_fer as mf

API = "/api/v1"
_HASH: list[str] = []


def _clave() -> str:
    if not _HASH:
        _HASH.append(hash_password("Clave-de-prueba-1"))
    return _HASH[0]


class Datos:
    pass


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


async def _sembrar(s) -> Datos:
    d = Datos()
    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(timezone.utc)

    def persona(nombre, permisos=("calendario.view", "ai.don_tino"), *, superusuario=False, clave_fija=False,
                externo=False, empresa=None):
        u = User(
            email=f"{nombre.lower().replace(' ', '.')}.{sufijo}@prueba-mini-fer.test", full_name=nombre,
            hashed_password=_clave(), permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True,
            is_superuser=superusuario, clave_fija=clave_fija, es_externo=externo, empresa=empresa,
            calendario_alcance="nada" if externo else "todo", must_change_password=False, password_changed_at=ahora,
        )
        s.add(u)
        return u

    d.fer = persona("Fernanda Inventada")
    d.otra = persona("Otra Persona")
    d.admin = persona("Admin Probando", ("platform.admin", "calendario.view"))
    d.jefe = persona("Super Jefe", (), superusuario=True)
    d.agente = persona("Agente Rutina", ("escuadron.contar",), clave_fija=True)
    # Una persona admin con escuadron.contar no es la cuenta de agente.
    d.admin_que_cuenta = persona("Admin Que Cuenta", ("platform.admin", "escuadron.contar"))
    d.externa = persona("Agencia Externa", ("tablero.view",), externo=True, empresa=f"Agencia {sufijo}")
    await s.flush()
    s.add(MiniFerDuena(user_id=d.fer.id))
    await s.flush()
    return d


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
    limite_antes = limiter.enabled
    limiter.enabled = False
    try:
        async with Sesion() as s:
            d = await _sembrar(s)
            await s.commit()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            d.http, d.Sesion = http, Sesion
            for clave in ("fer", "otra", "admin", "jefe", "agente", "admin_que_cuenta", "externa"):
                setattr(d, "c_" + clave, Cliente(http, getattr(d, clave)))
            await prueba(d)
    finally:
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


async def _ok(r, codigo=200):
    assert r.status_code == codigo, r.text
    return r.json()


async def _resumen_y_borrador(d, correo_id="AAMk-inventado-1"):
    """La rutina deja el resumen de un correo y un borrador de respuesta, para Fernanda."""
    res = await _ok(await d.c_agente.post(f"/mini-fer/agente/{d.fer.id}/items", json={
        "tipo": "resumen", "correoId": correo_id, "de": "Ana Proveedora <ana@ejemplo.test>",
        "asunto": "Presupuesto de góndolas", "texto": "Pide confirmar el presupuesto antes del viernes.",
        "importancia": "alta"}), 201)
    bor = await _ok(await d.c_agente.post(f"/mini-fer/agente/{d.fer.id}/items", json={
        "tipo": "borrador", "respondeA": [res["id"]], "para": ["ana@ejemplo.test"],
        "texto": "Hola Ana, confirmamos el presupuesto. Saludos.", "aTodos": True}), 201)
    return res, bor


# ---------------------------------------------------------------------------
# Quién entra
# ---------------------------------------------------------------------------

def test_ella_le_escribe_y_la_rutina_le_contesta():
    async def prueba(d):
        m = await _ok(await d.c_fer.post("/mini-fer/mensajes", json={"texto": "¿Qué tengo hoy?"}), 201)
        assert (m["tipo"], m["estado"]) == ("mensaje", "pendiente")
        b = await _ok(await d.c_fer.get("/mini-fer/bandeja"))
        assert b["nombre"] == "Mini Fer" and b["conCorreo"] is True and [i["id"] for i in b["items"]] == [m["id"]]

        p = await _ok(await d.c_agente.get("/mini-fer/agente/pendiente"))
        suya = next(x for x in p["personas"] if x["id"] == d.fer.id)
        assert suya["mensajesPendientes"] == 1 and suya["conCorreo"] is True and p["hayTrabajo"] is True
        t = await _ok(await d.c_agente.get(f"/mini-fer/agente/{d.fer.id}/trabajo"))
        assert [x["texto"] for x in t["pendientes"]] == ["¿Qué tengo hoy?"]

        r = await _ok(await d.c_agente.post(f"/mini-fer/agente/{d.fer.id}/items", json={
            "tipo": "respuesta", "texto": "Hoy tenés dos tareas.", "respondeA": [m["id"]],
            "fuentes": [{"titulo": "Una página", "url": "https://ejemplo.test/a"}, {"url": "javascript:alert(1)"}]}), 201)
        assert r["respondeA"] == m["id"] and r["fuentes"] == [{"titulo": "Una página", "url": "https://ejemplo.test/a"}]
        b = await _ok(await d.c_fer.get("/mini-fer/bandeja"))
        assert [(i["tipo"], i["estado"]) for i in b["items"]] == [("mensaje", "contestado"), ("respuesta", "lista")]
        assert b["rutinaVista"] is not None
        t = await _ok(await d.c_agente.get(f"/mini-fer/agente/{d.fer.id}/trabajo"))
        assert t["pendientes"] == [] and len(t["conversacion"]) == 2
    correr(prueba)


def test_otra_persona_no_entra_y_nadie_ve_lo_de_ella():
    async def prueba(d):
        m = await _ok(await d.c_fer.post("/mini-fer/mensajes", json={"texto": "Algo mío"}), 201)
        for c in (d.c_otra, d.c_externa, d.c_agente):
            assert (await c.get("/mini-fer/bandeja")).status_code == 403
            assert (await c.post("/mini-fer/mensajes", json={"texto": "hola"})).status_code == 403
            assert (await c.get("/mini-fer/memoria")).status_code == 403
        # Un admin y el superadmin entran para probar, pero ven solo lo suyo.
        for c in (d.c_admin, d.c_jefe):
            b = await _ok(await c.get("/mini-fer/bandeja"))
            assert b["items"] == [] and b["conCorreo"] is False
            assert (await c.post(f"/mini-fer/bandeja/{m['id']}/visto")).status_code == 404
    correr(prueba)


def test_solo_la_cuenta_de_agente_hace_de_rutina():
    async def prueba(d):
        for c in (d.c_fer, d.c_otra, d.c_admin, d.c_jefe, d.c_admin_que_cuenta):
            assert (await c.get("/mini-fer/agente/pendiente")).status_code == 403
            assert (await c.get(f"/mini-fer/agente/{d.fer.id}/trabajo")).status_code == 403
            assert (await c.post(f"/mini-fer/agente/{d.fer.id}/items",
                                 json={"tipo": "respuesta", "texto": "trucho"})).status_code == 403
        await _ok(await d.c_agente.get("/mini-fer/agente/pendiente"))
        # La rutina no trabaja para quien no tiene Mini Fer.
        assert (await d.c_agente.get(f"/mini-fer/agente/{d.otra.id}/trabajo")).status_code == 404
    correr(prueba)


def test_la_rutina_conoce_la_plataforma_por_la_guia_de_don_tino_y_consulta_con_los_permisos_de_ella():
    async def prueba(d):
        c = await _ok(await d.c_agente.get(f"/mini-fer/agente/{d.fer.id}/contexto"))
        assert "Cómo moverte por la plataforma" in c["guia"] and "Fernanda Inventada" in c["hoy"]
        nombres = [x["nombre"] for x in c["consultas"]]
        assert "calendario_tareas" in nombres and "buscar_precio" not in nombres
        # Lo que ella no tiene, tampoco lo consulta Mini Fer.
        r = await _ok(await d.c_agente.post(f"/mini-fer/agente/{d.fer.id}/consultar",
                                            json={"herramienta": "buscar_precio", "entrada": {"termino": "café"}}))
        assert "error" in r["resultado"]
    correr(prueba)


# ---------------------------------------------------------------------------
# El correo
# ---------------------------------------------------------------------------

def test_un_borrador_se_manda_solo_con_su_ok_confirmado_y_queda_mandado_sin_el_texto():
    async def prueba(d):
        res, bor = await _resumen_y_borrador(d)
        assert (bor["estado"], bor["asunto"], bor["correoId"], bor["aTodos"]) == (
            "propuesto", "RE: Presupuesto de góndolas", "AAMk-inventado-1", True)
        # Sin aprobar, la rutina no lo ve para mandar.
        t = await _ok(await d.c_agente.get(f"/mini-fer/agente/{d.fer.id}/trabajo"))
        assert t["aprobados"] == [] and [x["id"] for x in t["propuestos"]] == [bor["id"]]
        # «Mandar» sin confirmar no pasa; la rutina tampoco puede aprobar.
        assert (await d.c_fer.post(f"/mini-fer/bandeja/{bor['id']}/decidir", json={"decision": "mandar"})).status_code == 422
        assert (await d.c_agente.post(f"/mini-fer/bandeja/{bor['id']}/decidir",
                                      json={"decision": "mandar", "confirmo": True})).status_code == 403
        assert (await d.c_agente.post(f"/mini-fer/agente/items/{bor['id']}/resultado",
                                      json={"resultado": "enviado"})).status_code == 409
        a = await _ok(await d.c_fer.post(f"/mini-fer/bandeja/{bor['id']}/decidir",
                                         json={"decision": "mandar", "confirmo": True}))
        assert (a["estado"], a["como"]) == ("aprobado", "enviar")
        assert (await d.c_fer.post(f"/mini-fer/bandeja/{bor['id']}/decidir",
                                   json={"decision": "descartar"})).status_code == 409

        t = await _ok(await d.c_agente.get(f"/mini-fer/agente/{d.fer.id}/trabajo"))
        assert [(x["id"], x["texto"], x["como"]) for x in t["aprobados"]] == [
            (bor["id"], "Hola Ana, confirmamos el presupuesto. Saludos.", "enviar")]
        p = await _ok(await d.c_agente.get("/mini-fer/agente/pendiente"))
        assert next(x for x in p["personas"] if x["id"] == d.fer.id)["aprobados"] == 1

        e = await _ok(await d.c_agente.post(f"/mini-fer/agente/items/{bor['id']}/resultado", json={"resultado": "enviado"}))
        assert (e["estado"], e["texto"]) == ("enviado", "") and e["resuelto"]
        assert (await d.c_agente.post(f"/mini-fer/agente/items/{bor['id']}/resultado",
                                      json={"resultado": "enviado"})).status_code == 409
        async with d.Sesion() as s:
            filas = (await s.execute(select(AuditLog).where(AuditLog.resource == "mini_fer_bandeja",
                                                           AuditLog.resource_id == str(bor["id"])))).scalars().all()
        assert sorted(f.action for f in filas) == ["mini_fer.correo_aprobado", "mini_fer.correo_enviado"]
        for f in filas:
            assert "Hola Ana" not in str(f.details) and "ana@ejemplo.test" not in str(f.details)
            assert f.user_id == d.fer.id and f.details["destinatarios"] == 1
    correr(prueba)


def test_cambiar_dejar_en_borradores_y_si_falla_el_texto_queda_para_copiar():
    async def prueba(d):
        _res, bor = await _resumen_y_borrador(d)
        assert (await d.c_fer.patch(f"/mini-fer/bandeja/{bor['id']}", json={"para": ["no-es-un-mail"]})).status_code == 422
        c = await _ok(await d.c_fer.patch(f"/mini-fer/bandeja/{bor['id']}", json={
            "para": ["ana@ejemplo.test"], "cc": ["beto@ejemplo.test"], "texto": "Hola Ana, mejor el lunes."}))
        assert (c["texto"], c["cc"]) == ("Hola Ana, mejor el lunes.", ["beto@ejemplo.test"])
        a = await _ok(await d.c_fer.post(f"/mini-fer/bandeja/{bor['id']}/decidir", json={"decision": "borrador"}))
        assert (a["estado"], a["como"]) == ("aprobado", "borrador")
        assert (await d.c_fer.patch(f"/mini-fer/bandeja/{bor['id']}", json={"texto": "otra"})).status_code == 409
        f = await _ok(await d.c_agente.post(f"/mini-fer/agente/items/{bor['id']}/resultado",
                                            json={"resultado": "fallo", "nota": "El conector no tiene permiso para escribir."}))
        assert (f["estado"], f["texto"], f["nota"]) == ("fallo", "Hola Ana, mejor el lunes.",
                                                        "El conector no tiene permiso para escribir.")
        # Lo puede volver a mandar (o descartar).
        a = await _ok(await d.c_fer.post(f"/mini-fer/bandeja/{bor['id']}/decidir",
                                         json={"decision": "mandar", "confirmo": True}))
        assert a["estado"] == "aprobado"
        e = await _ok(await d.c_agente.post(f"/mini-fer/agente/items/{bor['id']}/resultado",
                                            json={"resultado": "en_borradores", "nota": "Adjuntá la planilla y mandalo."}))
        assert (e["estado"], e["texto"]) == ("en_borradores", "")
    correr(prueba)


def test_descartar_borra_el_texto_y_el_correo_es_solo_de_su_duena():
    async def prueba(d):
        _res, bor = await _resumen_y_borrador(d)
        x = await _ok(await d.c_fer.post(f"/mini-fer/bandeja/{bor['id']}/decidir", json={"decision": "descartar"}))
        assert (x["estado"], x["texto"]) == ("descartado", "")
        # A quien prueba (un admin) la rutina no le deja correos: no van a ningún Outlook.
        for tipo in ("resumen", "borrador"):
            r = await d.c_agente.post(f"/mini-fer/agente/{d.admin.id}/items", json={
                "tipo": tipo, "correoId": "AAMk-x", "texto": "algo", "para": ["ana@ejemplo.test"]})
            assert r.status_code == 409, tipo
        # Pero el chat sí.
        await _ok(await d.c_admin.post("/mini-fer/mensajes", json={"texto": "probando"}), 201)
        p = await _ok(await d.c_agente.get("/mini-fer/agente/pendiente"))
        prueba_admin = next(x for x in p["personas"] if x["id"] == d.admin.id)
        assert prueba_admin["conCorreo"] is False and prueba_admin["mensajesPendientes"] == 1
    correr(prueba)


def test_un_correo_se_resume_una_vez_y_un_borrador_sin_decidir_se_reemplaza():
    async def prueba(d):
        res, bor = await _resumen_y_borrador(d)
        otra = await _ok(await d.c_agente.post(f"/mini-fer/agente/{d.fer.id}/items", json={
            "tipo": "resumen", "correoId": "AAMk-inventado-1", "texto": "Resumen corregido.", "asunto": "Presupuesto"}), 201)
        assert otra["id"] == res["id"] and otra["yaEstaba"] is True and otra["texto"] == "Resumen corregido."
        bor2 = await _ok(await d.c_agente.post(f"/mini-fer/agente/{d.fer.id}/items", json={
            "tipo": "borrador", "respondeA": [res["id"]], "texto": "Hola Ana, versión dos."}), 201)
        assert bor2["id"] == bor["id"] and bor2["texto"] == "Hola Ana, versión dos."
        b = await _ok(await d.c_fer.get("/mini-fer/bandeja"))
        assert [i["tipo"] for i in b["items"]] == ["resumen", "borrador"]
        await _ok(await d.c_fer.post(f"/mini-fer/bandeja/{res['id']}/visto"))
        assert (await _ok(await d.c_fer.get("/mini-fer/bandeja")))["items"][0]["estado"] == "visto"
    correr(prueba)


def test_lo_viejo_se_va_solo_y_lo_que_espera_algo_no():
    async def prueba(d):
        res, _bor = await _resumen_y_borrador(d)
        m = await _ok(await d.c_fer.post("/mini-fer/mensajes", json={"texto": "Viejo sin contestar"}), 201)
        hace_mucho = datetime.now(timezone.utc) - timedelta(days=40)
        async with d.Sesion() as s:
            await s.execute(update(MiniFerBandeja).where(MiniFerBandeja.user_id == d.fer.id).values(created_at=hace_mucho))
            await s.commit()
        await _ok(await d.c_agente.get("/mini-fer/agente/pendiente"))
        quedan = {(i["tipo"], i["id"]) for i in (await _ok(await d.c_fer.get("/mini-fer/bandeja")))["items"]}
        assert ("resumen", res["id"]) not in quedan
        assert ("mensaje", m["id"]) in quedan and any(t == "borrador" for t, _ in quedan)
    correr(prueba)


def test_borrar_la_conversacion_no_corta_lo_que_se_esta_mandando():
    async def prueba(d):
        _res, bor = await _resumen_y_borrador(d)
        await _ok(await d.c_fer.post(f"/mini-fer/bandeja/{bor['id']}/decidir", json={"decision": "mandar", "confirmo": True}))
        await _ok(await d.c_fer.post("/mini-fer/mensajes", json={"texto": "hola"}), 201)
        await _ok(await d.c_fer.delete("/mini-fer/conversacion"))
        b = await _ok(await d.c_fer.get("/mini-fer/bandeja"))
        assert [(i["id"], i["estado"]) for i in b["items"]] == [(bor["id"], "aprobado")]
    correr(prueba)


# ---------------------------------------------------------------------------
# La memoria
# ---------------------------------------------------------------------------

def test_la_memoria_es_de_ella_la_ve_la_corrige_y_la_borra():
    async def prueba(d):
        r1 = await _ok(await d.c_agente.post(f"/mini-fer/agente/{d.fer.id}/memoria", json={
            "tipo": "estilo", "texto": "Le gusta que le escriban corto y sin vueltas."}), 201)
        r2 = await _ok(await d.c_agente.post(f"/mini-fer/agente/{d.fer.id}/memoria", json={
            "tipo": "estilo", "texto": "le gusta que le escriban CORTO y sin vueltas"}), 201)
        assert r2["id"] == r1["id"]
        await _ok(await d.c_agente.post(f"/mini-fer/agente/{d.fer.id}/memoria", json={
            "tipo": "correccion", "texto": "No firmar «Saludos cordiales»: firma «Abrazo, Fer»."}), 201)
        mia = await _ok(await d.c_fer.post("/mini-fer/memoria", json={"tipo": "persona", "texto": "Ana es la proveedora de góndolas."}), 201)
        assert mia["origen"] == "usuaria"

        m = await _ok(await d.c_fer.get("/mini-fer/memoria"))
        assert len(m["recuerdos"]) == 3 and "correccion" in m["tipos"]
        t = await _ok(await d.c_agente.get(f"/mini-fer/agente/{d.fer.id}/trabajo"))
        assert len(t["memoria"]) == 3
        # Nadie más la ve ni la toca.
        assert (await d.c_otra.get("/mini-fer/memoria")).status_code == 403
        assert (await _ok(await d.c_admin.get("/mini-fer/memoria")))["recuerdos"] == []
        assert (await d.c_admin.patch(f"/mini-fer/memoria/{r1['id']}", json={"texto": "trucho"})).status_code == 404
        assert (await d.c_jefe.delete(f"/mini-fer/memoria/{r1['id']}")).status_code == 404

        c = await _ok(await d.c_fer.patch(f"/mini-fer/memoria/{r1['id']}", json={"texto": "Corto, con viñetas."}))
        assert (c["texto"], c["origen"]) == ("Corto, con viñetas.", "usuaria")
        await _ok(await d.c_fer.delete(f"/mini-fer/memoria/{r1['id']}"))
        assert len((await _ok(await d.c_fer.get("/mini-fer/memoria")))["recuerdos"]) == 2
        await _ok(await d.c_fer.delete("/mini-fer/memoria"))
        async with d.Sesion() as s:
            assert (await s.execute(select(MiniFerRecuerdo).where(MiniFerRecuerdo.user_id == d.fer.id))).scalars().all() == []
    correr(prueba)


# ---------------------------------------------------------------------------
# Quién tiene Mini Fer
# ---------------------------------------------------------------------------

def test_el_superadmin_le_da_y_le_saca_mini_fer_sin_tocarle_los_permisos():
    async def prueba(d):
        assert (await d.c_otra.get("/mini-fer/bandeja")).status_code == 403
        assert (await d.c_admin.put(f"/mini-fer/duenas/{d.otra.id}")).status_code == 403
        assert (await d.c_jefe.put(f"/mini-fer/duenas/{d.externa.id}")).status_code == 422
        assert (await d.c_jefe.put(f"/mini-fer/duenas/{d.agente.id}")).status_code == 422
        await _ok(await d.c_jefe.put(f"/mini-fer/duenas/{d.otra.id}"))
        me = await _ok(await d.c_otra.get("/auth/me"))
        assert me["mini_fer"] is True and sorted(me["permissions"]) == ["ai.don_tino", "calendario.view"]
        assert (await _ok(await d.c_fer.get("/auth/me")))["mini_fer"] is True
        assert (await _ok(await d.c_admin.get("/auth/me")))["mini_fer"] is False
        await _ok(await d.c_otra.get("/mini-fer/bandeja"))
        guia = await _ok(await d.c_otra.get("/guia"))
        claves = [s["clave"] for s in guia["secciones"]]
        assert "mini-fer" in claves and "don-tino" not in claves
        # El superadmin (que tiene a Don Tino y no a Mini Fer) sigue con Don Tino.
        assert "don-tino" in [s["clave"] for s in (await _ok(await d.c_jefe.get("/guia")))["secciones"]]
        duenas = await _ok(await d.c_jefe.get("/mini-fer/duenas"))
        assert {x["id"] for x in duenas} >= {d.fer.id, d.otra.id}

        # Al sacárselo, lo que estaba por mandarse se descarta: la rutina ya no manda nada suyo.
        _res, bor = await _resumen_y_borrador(d)
        await _ok(await d.c_fer.post(f"/mini-fer/bandeja/{bor['id']}/decidir", json={"decision": "mandar", "confirmo": True}))
        await _ok(await d.c_jefe.delete(f"/mini-fer/duenas/{d.fer.id}"))
        assert (await d.c_fer.get("/mini-fer/bandeja")).status_code == 403
        async with d.Sesion() as s:
            fila = await s.get(MiniFerBandeja, bor["id"])
            assert (fila.estado, fila.texto) == ("descartado", "")
        p = await _ok(await d.c_agente.get("/mini-fer/agente/pendiente"))
        assert d.fer.id not in [x["id"] for x in p["personas"]]
        assert (await _ok(await d.c_fer.get("/auth/me")))["mini_fer"] is False
    correr(prueba)


def test_los_recuerdos_no_pasan_del_tope():
    async def prueba(d):
        async with d.Sesion() as s:
            for i in range(mf.MAX_RECUERDOS):
                s.add(MiniFerRecuerdo(user_id=d.fer.id, tipo="dato", texto=f"dato inventado {i}", origen="mini_fer"))
            await s.commit()
        await _ok(await d.c_agente.post(f"/mini-fer/agente/{d.fer.id}/memoria", json={"tipo": "tema", "texto": "uno más"}), 201)
        recuerdos = (await _ok(await d.c_fer.get("/mini-fer/memoria")))["recuerdos"]
        assert len(recuerdos) == mf.MAX_RECUERDOS and any(r["texto"] == "uno más" for r in recuerdos)
    correr(prueba)
