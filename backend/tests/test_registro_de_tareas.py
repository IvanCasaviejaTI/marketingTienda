"""El registro de lo que se hace en Tareas (28/12/2026).

Crear, tildar, cambiar, borrar y aplicar una plantilla dejan una fila en
`audit_logs` con el prefijo `tareas.`, como ya lo hacen el calendario y
colocación: así el uso por área (`escuadron_uso`) ve «tareas». Solo la
acción, quién y el id: nunca el título ni la descripción (el registro no se
purga y la base tiene 500 MB).

Con la API y una base de verdad (TEST_DATABASE_URL; sin ella se saltea).
"""
import os
import uuid

import pytest

from app.services import escuadron_uso

URL = os.environ.get("TEST_DATABASE_URL")

if URL:
    from sqlalchemy import select

    from app.models.audit_log import AuditLog
    from test_tablero_agencia_api import MUNDO, Cliente, _pedir_banners, correr

_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


async def _registro(d, resource_id) -> list:
    """Las filas de `tareas.` de ese id, en orden (siempre por id: la base de
    pruebas es compartida)."""
    async with d.Sesion() as s:
        return (await s.execute(
            select(AuditLog).where(AuditLog.resource_id == resource_id, AuditLog.action.like("tareas.%"))
            .order_by(AuditLog.id)
        )).scalars().all()


def test_las_tareas_cuentan_como_su_propia_area():
    assert escuadron_uso.area_de("tareas.estado") == "tareas"
    assert escuadron_uso.area_de("tareas.aplicar_plantilla") == "tareas"


@_con_base
def test_crear_una_tarea_y_una_tarjeta_queda_anotado_sin_el_texto():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        tid = f"ta-reg-{uuid.uuid4().hex[:8]}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": tid, "titulo": "Textos secretos", "descripcion": "Nada de esto va al registro"})
        assert r.status_code == 201, r.text
        [fila] = await _registro(d, tid)
        assert (fila.action, fila.user_id, fila.resource) == ("tareas.crear", d.lider.id, "calendario_tarea")
        assert fila.details == {"pieza": False, "sin_accion": False}
        assert "secretos" not in str(fila.details) and "registro" not in str(fila.details)
        assert fila.ip_address is None and fila.user_agent is None

        # Una pieza para la agencia.
        pieza, _ = await _pedir_banners(d, d.lucia)
        [fila] = await _registro(d, pieza)
        assert (fila.action, fila.user_id) == ("tareas.crear", d.lucia.id)
        assert fila.details == {"pieza": True, "sin_accion": False}

        # Una «Nueva tarjeta» de Tableros, sin acción.
        tarjeta = f"ta-reg-{uuid.uuid4().hex[:8]}"
        r = await Cliente(d.http, d.lucia).post("/calendario/tarjetas", json={
            "id": tarjeta, "mundo": MUNDO, "titulo": "Flyer de prueba", "tipo": "banners", "opciones": ["Header"],
            "para": "agencia", "agencia": f"AGENCIA PAMPA {d.sufijo}"})
        assert r.status_code == 201, r.text
        [fila] = await _registro(d, tarjeta)
        assert (fila.action, fila.user_id) == ("tareas.crear", d.lucia.id)
        assert fila.details["sin_accion"] is True and "Flyer" not in str(fila.details)

        # El reintento del mismo alta (`yaExistia`) no anota otra vez.
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={"id": tid, "titulo": "Textos secretos"})
        assert r.json().get("yaExistia") is True
        assert len(await _registro(d, tid)) == 1
    correr(prueba)


@_con_base
def test_tildar_y_cambiar_quedan_anotados_con_los_nombres_de_los_campos():
    async def prueba(d):
        lider, lucia = Cliente(d.http, d.lider), Cliente(d.http, d.lucia)
        tid = f"ta-reg-{uuid.uuid4().hex[:8]}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": tid, "titulo": "Retirar carteles", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text

        # La tilda quien la tiene asignada.
        r = await lucia.patch(f"/calendario/tareas/{tid}", json={"estado": "hecha"})
        assert r.status_code == 200, r.text
        filas = await _registro(d, tid)
        assert [f.action for f in filas] == ["tareas.crear", "tareas.estado"]
        assert (filas[1].user_id, filas[1].details) == (d.lucia.id, {"estado": "hecha"})

        # Título y fecha: los nombres, nunca los valores.
        r = await lider.patch(f"/calendario/tareas/{tid}", json={"titulo": "Título nuevo privado", "vence": "2099-01-15"})
        assert r.status_code == 200, r.text
        fila = (await _registro(d, tid))[-1]
        assert (fila.action, fila.user_id, fila.details) == ("tareas.cambiar", d.lider.id, {"campos": ["titulo", "vence"]})
        assert "privado" not in str(fila.details) and "2099" not in str(fila.details)
    correr(prueba)


@_con_base
def test_lo_que_no_cambia_nada_o_no_se_deja_no_anota():
    async def prueba(d):
        lider, lucia = Cliente(d.http, d.lider), Cliente(d.http, d.lucia)
        tid = f"ta-reg-{uuid.uuid4().hex[:8]}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": tid, "titulo": "Revisar precios", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text

        # El mismo estado que ya tenía: nada.
        r = await lucia.patch(f"/calendario/tareas/{tid}", json={"estado": "pendiente"})
        assert r.status_code == 200, r.text
        # Lucía no gestiona las tareas: cambiarle el título le da 403, y nada.
        r = await lucia.patch(f"/calendario/tareas/{tid}", json={"titulo": "Otro"})
        assert r.status_code == 403
        assert [f.action for f in await _registro(d, tid)] == ["tareas.crear"]
    correr(prueba)


@_con_base
def test_borrar_y_aplicar_una_plantilla_quedan_anotados():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        tid = f"ta-reg-{uuid.uuid4().hex[:8]}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={"id": tid, "titulo": "Se va"})
        assert r.status_code == 201, r.text
        r = await lider.delete(f"/calendario/tareas/{tid}")
        assert r.status_code == 200, r.text
        filas = await _registro(d, tid)
        assert [f.action for f in filas] == ["tareas.crear", "tareas.borrar"]
        assert (filas[1].user_id, filas[1].details) == (d.lider.id, None)

        # Una plantilla de tres tareas, en otra acción: una sola fila, con la
        # plantilla y cuántas creó (no una por tarea).
        plantilla = f"pl-reg-{d.sufijo}"
        r = await lider.put(f"/calendario/plantillas/{plantilla}", json={
            "mundo": MUNDO, "nombre": "Mega", "tareas": [
                {"id": "t1", "titulo": "Textos", "ancla": "inicio", "dias": -3},
                {"id": "t2", "titulo": "Retirar carteles", "ancla": "fin", "dias": 1},
                {"id": "t3", "titulo": "Fotos", "ancla": "inicio", "dias": 0},
            ]})
        assert r.status_code == 200, r.text
        ids = {k: f"ta-reg-{k}-{d.sufijo}" for k in ("t1", "t2", "t3")}
        r = await lider.post(f"/calendario/barras/{d.ahora.id}/plantilla", json={"plantillaId": plantilla, "ids": ids})
        assert r.status_code == 201, r.text
        [fila] = await _registro(d, d.ahora.id)
        assert (fila.action, fila.user_id, fila.resource) == ("tareas.aplicar_plantilla", d.lider.id, "calendario_barra")
        assert fila.details == {"plantilla": plantilla, "tareas": 3}
        # Las tareas de la plantilla no dejan cada una su «tareas.crear».
        for tarea_id in ids.values():
            assert await _registro(d, tarea_id) == []
        # Y el reintento de lo mismo no anota otra vez.
        r = await lider.post(f"/calendario/barras/{d.ahora.id}/plantilla", json={"plantillaId": plantilla, "ids": ids})
        assert r.json().get("yaExistia") is True
        assert len(await _registro(d, d.ahora.id)) == 1
    correr(prueba)


@_con_base
def test_borrar_lo_que_ya_no_esta_no_anota():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        tid = f"ta-reg-{uuid.uuid4().hex[:8]}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={"id": tid, "titulo": "Se va"})
        assert r.status_code == 201, r.text
        # Borrar dos veces (un doble clic, un reintento) anota una sola vez.
        for _ in range(2):
            r = await lider.delete(f"/calendario/tareas/{tid}")
            assert r.status_code == 200, r.text
        assert [f.action for f in await _registro(d, tid)] == ["tareas.crear", "tareas.borrar"]

        # Un id que no existe, también uno más largo que la columna del
        # registro (255): responde como siempre y no deja fila.
        for inventado in (f"ta-no-existe-{uuid.uuid4().hex[:8]}", "x" * 300):
            r = await lider.delete(f"/calendario/tareas/{inventado}")
            assert r.status_code == 200, r.text
            async with d.Sesion() as s:
                filas = (await s.execute(select(AuditLog).where(
                    AuditLog.user_id == d.lider.id, AuditLog.action == "tareas.borrar",
                    AuditLog.resource_id == inventado[:255],
                ))).scalars().all()
            assert filas == []
    correr(prueba)
