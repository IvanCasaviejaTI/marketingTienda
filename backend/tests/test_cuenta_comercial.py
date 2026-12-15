"""La cuenta de un comercial y la pizarra de la oficina (0114, Ivan 15/12/2026), con una base
Postgres (TEST_DATABASE_URL; sin eso se saltea).

- Administración crea la cuenta de comercial: del equipo, sin rol, con «Mi competencia», sin ver
  el calendario; nunca externa a la vez. /auth/me la marca y el panel la lista aparte.
- Una cuenta del equipo se marca y desmarca como de comercial.
- La pizarra: la ven los que entran a la oficina (con el plan y el pedido de la 0114), la escriben
  los agentes y los admins; quién lo pidió, solo el equipo de Tienda.
"""
import os
from datetime import datetime, timezone

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from app.models.user import User
    from test_tablero_agencia_api import API, Cliente, _persona, correr


@_con_base
def test_administracion_crea_la_cuenta_de_un_comercial(monkeypatch, tmp_path):
    from app.services import campanas_competencia as cc
    from app.services import mi_competencia as mc

    alm, _, _ = cc.modulos()
    almacen = alm.AlmacenLocal(tmp_path, hay_historial=True)
    monkeypatch.setattr(cc, "almacen", lambda: almacen)
    mc.olvidar()

    async def prueba(d):
        promo = Cliente(d.http, d.promo)  # superadmin
        email, clave = f"comercial.{d.sufijo}@ti.uy", "Clave-comercial-1"
        r = await promo.post("/admin/users", json={"email": email, "full_name": "Carla Comercial",
                                                   "password": clave, "es_comercial": True})
        assert r.status_code == 201, r.text
        assert r.json()["es_comercial"] is True
        nuevo = r.json()["id"]
        async with d.Sesion() as s:
            u = await s.get(User, nuevo)
            assert u.es_comercial is True and u.es_externo is False and u.role_id is None
            assert u.permissions == ["mi_competencia.view"] and u.calendario_alcance == "nada"
            assert u.mundos == ["tienda_inglesa"] and u.must_change_password is True
            u.must_change_password = False
            u.password_changed_at = datetime.now(timezone.utc)
            await s.commit()
        # Entra: /auth/me lo dice y ve su página (sin corrida todavía).
        r = await d.http.post(API + "/auth/login", json={"email": email, "password": clave})
        token = {"Authorization": f"Bearer {r.json()['access_token']}"}
        me = (await d.http.get(API + "/auth/me", headers=token)).json()
        assert me["es_comercial"] is True and me["es_externo"] is False
        r = await d.http.get(API + "/mi-competencia", headers=token)
        assert r.status_code == 200 and r.json()["sin_corrida"] is True and r.json()["es_comercial"] is True
        # Lo demás, no.
        assert (await d.http.get(API + "/watchlist", headers=token)).status_code == 403
        # El panel la lista como de comercial.
        lista = {x["id"]: x for x in (await promo.get("/admin/users")).json()}
        assert lista[nuevo]["es_comercial"] is True and lista[nuevo]["es_externo"] is False

        # Externa y de comercial a la vez, no; con rol, tampoco.
        r = await promo.post("/admin/users", json={"email": f"x.{d.sufijo}@pampa.uy", "full_name": "X",
                                                   "password": clave, "es_comercial": True, "es_externo": True,
                                                   "empresa": "Agencia X"})
        assert r.status_code == 422
        r = await promo.post("/admin/users", json={"email": f"y.{d.sufijo}@ti.uy", "full_name": "Y",
                                                   "password": clave, "es_comercial": True, "role_id": 1})
        assert r.status_code == 422
    correr(prueba)


@_con_base
def test_una_cuenta_del_equipo_se_marca_como_de_comercial_y_se_desmarca():
    async def prueba(d):
        promo = Cliente(d.http, d.promo)
        de_bebidas = await _persona(d, "Comercial de Bebidas", permisos=("calendario.view",))
        r = await promo.patch(f"/admin/users/{de_bebidas.id}/comercial", json={"es_comercial": True})
        assert r.status_code == 200, r.text
        assert r.json()["es_comercial"] is True and r.json()["permissions"][-1] == "mi_competencia.view"
        assert "calendario.view" in r.json()["permissions"]   # lo que tenía, sigue
        r = await promo.patch(f"/admin/users/{de_bebidas.id}/comercial", json={"es_comercial": False})
        assert r.json()["es_comercial"] is False and "mi_competencia.view" in r.json()["permissions"]  # no se le saca
        # Una externa no.
        ana = await _persona(d, "Ana Agencia", externo=True, empresa=f"Agencia Ana {d.sufijo}")
        assert (await promo.patch(f"/admin/users/{ana.id}/comercial", json={"es_comercial": True})).status_code == 422
        # Pasar a externa a una de comercial le saca lo de comercial.
        await promo.patch(f"/admin/users/{de_bebidas.id}/comercial", json={"es_comercial": True})
        r = await promo.patch(f"/admin/users/{de_bebidas.id}/externo", json={"es_externo": True,
                                                                     "empresa": f"Agencia Bebidas {d.sufijo}"})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            u = await s.get(User, de_bebidas.id)
            assert u.es_externo is True and u.es_comercial is False
    correr(prueba)


@_con_base
def test_la_pizarra_de_la_oficina():
    async def prueba(d):
        quien_mira = Cliente(d.http, await _persona(d, "Lucia Oficina", permisos=("escuadron.oficina",)))
        agente = Cliente(d.http, await _persona(d, "Valentina Agente", permisos=("escuadron.oficina", "escuadron.contar")))
        r = await quien_mira.get("/escuadron/pizarra")
        assert r.status_code == 200, r.text
        pizarra = r.json()
        assert {x["titulo"] for x in pizarra["plan"]} >= {"La sección de cada campaña, por sus productos"}
        assert pizarra["pedido"][0]["titulo"] == "Las campañas por cadena y por categoría"
        # Valentina anota un pedido, con quién lo pidió.
        r = await agente.post("/escuadron/pizarra", json={"lado": "pedido", "titulo": "Los precios de vinos por cadena",
                                                          "detalle": "Cada lunes", "quien": "Comercial de Bebidas"})
        assert r.status_code == 201, r.text
        nuevo = r.json()
        assert nuevo["estado"] == "anotado" and nuevo["quien"] == "Comercial de Bebidas"
        # Lo pasa a en curso: en curso va primero.
        r = await agente.patch(f"/escuadron/pizarra/{nuevo['id']}", json={"estado": "en_curso"})
        assert r.status_code == 200 and r.json()["estado"] == "en_curso"
        assert (await agente.patch("/escuadron/pizarra/999999", json={"estado": "hecho"})).status_code == 404
        assert (await agente.patch(f"/escuadron/pizarra/{nuevo['id']}", json={"estado": "tal vez"})).status_code == 422
        # Quien solo mira, no escribe.
        assert (await quien_mira.post("/escuadron/pizarra", json={"lado": "plan", "titulo": "Algo"})).status_code == 403
        assert (await quien_mira.patch(f"/escuadron/pizarra/{nuevo['id']}", json={"estado": "hecho"})).status_code == 403
        # Sin permiso de la oficina, ni la ve.
        nadie = Cliente(d.http, await _persona(d, "Nadie Oficina", permisos=("calendario.view",)))
        assert (await nadie.get("/escuadron/pizarra")).status_code == 403
    correr(prueba)
