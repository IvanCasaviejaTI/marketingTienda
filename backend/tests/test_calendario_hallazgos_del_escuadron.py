"""Lo que encontró el Escuadrón al romper Calendario y Mis tareas (28/12/2026).

- H-198: un carácter nulo o un id de persona enorme llegaban hasta la base y
  volvían un 500; una pieza aceptaba un «hasta» antes del «desde». Ahora es
  un 422 que dice qué pasa.
- H-196: tildar, deshacer y volver a tildar le mandaba un «terminó la tarea»
  por vez a quien la creó.
- H-194: la campanita decía «te asignó una tarea» de una tarea que ya se
  había borrado o pasado a otra persona, y Mis tareas decía que no tenía nada.

Las de las reglas (los esquemas, las funciones puras) corren siempre; las de
la API con una base de verdad necesitan TEST_DATABASE_URL (sin ella se
saltean, como las demás del calendario).
"""
import asyncio
import os
import uuid
from datetime import date

import httpx
import pytest
from pydantic import ValidationError

from app.api.routes import calendario as cal
from app.main import app

URL = os.environ.get("TEST_DATABASE_URL")

if URL:
    from sqlalchemy import select

    from app.models.notificacion import Notificacion
    from test_tablero_agencia_api import Cliente, correr

_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


# ---------------------------------------------------------------------------
# H-198: los datos raros dan 422, no 500
# ---------------------------------------------------------------------------

def test_encuentra_el_nulo_en_cualquier_nivel():
    assert cal.tiene_nulo("a\x00b")
    assert cal.tiene_nulo({"titulo": "ok", "detalles": {"cta": "Ver\x00"}})
    assert cal.tiene_nulo({"tareas": [{"titulo": "bien"}, {"titulo": "mal\x00"}]})
    assert cal.tiene_nulo({"cla\x00ve": "valor"})
    assert not cal.tiene_nulo({"titulo": "Ciberlunes", "asignadoA": 3, "opciones": ["Header"], "vence": None})
    assert not cal.tiene_nulo("Navidad 2026 ✨")


@pytest.mark.parametrize("modelo, datos", [
    (cal.TareaNueva, {"id": "ta-1", "titulo": "Banner\x00"}),
    (cal.TareaCambios, {"descripcion": "Texto con \x00 adentro"}),
    (cal.BarraNueva, {"id": "br-1", "seccion": "comercial", "banda": "MEGA EVENTO", "nombre": "Ciber\x00",
                      "desde": "2026-12-01", "hasta": "2026-12-02"}),
    (cal.BarraCambios, {"nombre": "Otro\x00nombre"}),
    (cal.PiezaNueva, {"id": "pz-1", "area": "email", "formato": "Mail\x00"}),
    (cal.CopiaDeBarra, {"id": "br-2", "desde": "2027-12-01", "nombre": "Copia\x00"}),
    (cal.PlantillaDatos, {"nombre": "Mega", "tareas": [{"id": "t1", "titulo": "Textos\x00"}]}),
])
def test_un_nulo_en_lo_que_se_manda_es_un_error_que_se_entiende(modelo, datos):
    with pytest.raises(ValidationError) as error:
        modelo(**datos)
    assert "carácter que no se puede guardar" in str(error.value)


@pytest.mark.parametrize("datos", [
    {"id": "ta-1", "titulo": "Banner", "asignadoA": 10**20},
    {"id": "ta-1", "titulo": "Banner", "responsable": 10**20},
    {"id": "ta-1", "titulo": "Banner", "asignadoA": 0},
    {"id": "ta-1", "titulo": "Banner", "asignadoA": -5},
])
def test_un_id_de_persona_fuera_de_rango_no_llega_a_la_base(datos):
    with pytest.raises(ValidationError):
        cal.TareaNueva(**datos)


def test_los_ids_de_siempre_pasan():
    t = cal.TareaNueva(id="ta-1", titulo="Banner", asignadoA=12, responsable=2_147_483_647)
    assert (t.asignadoA, t.responsable) == (12, 2_147_483_647)
    assert cal.TareaCambios(asignadoA=None).asignadoA is None
    with pytest.raises(ValidationError):
        cal.TareaCambios(asignadoA=10**20)
    with pytest.raises(ValidationError):
        cal.AvisoNuevo(id="av-1", diasAntes=10, destinatarios=[3, 10**20])


def test_una_pieza_no_termina_antes_de_empezar():
    with pytest.raises(ValidationError) as error:
        cal.PiezaNueva(id="pz-1", area="email", formato="Mail", desde="2026-12-10", hasta="2026-12-09")
    assert "termina antes de empezar" in str(error.value)
    with pytest.raises(ValidationError):
        cal.PiezaCambios(desde="2026-12-10", hasta="2026-12-01")
    # El mismo día, o una sola fecha, o ninguna (va con la acción): bien.
    assert cal.PiezaNueva(id="pz-1", area="email", formato="Mail", desde="2026-12-10", hasta="2026-12-10")
    assert cal.PiezaCambios(desde="2026-12-10").hasta is None
    assert cal.PiezaCambios(desde=None, hasta=None)
    cal.revisar_fechas_de_pieza(date(2026, 12, 1), None)
    with pytest.raises(ValueError):
        cal.revisar_fechas_de_pieza(date(2026, 12, 2), date(2026, 12, 1))


def test_un_nulo_en_la_direccion_es_422_antes_de_ir_a_la_base():
    """`/calendario/ubicar/a%00b` daba 500: el id llegaba a la consulta. El
    chequeo va antes que todo lo demás de la ruta (también antes de mirar
    quién es), así que no hace falta base para probarlo."""
    async def pedir():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            return [
                await http.get("/api/v1/calendario/ubicar/a%00b"),
                await http.patch("/api/v1/calendario/tareas/ta%00x", json={"estado": "hecha"}),
                await http.get("/api/v1/calendario/datos", params={"mundo": "tienda\x00inglesa"}),
            ]
    for r in asyncio.run(pedir()):
        assert r.status_code == 422, r.text
        assert "carácter que no se puede guardar" in r.json()["detail"]


@_con_base
def test_por_la_api_los_datos_raros_dan_422():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-raro-{d.sufijo}", "titulo": "Banner", "asignadoA": 10**20})
        assert r.status_code == 422, r.text
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": f"ta-raro-{d.sufijo}", "titulo": "Ban\x00ner"})
        assert r.status_code == 422, r.text
        r = await lider.get("/calendario/ubicar/a%00b")
        assert r.status_code == 422, r.text

        # Una pieza con el «hasta» antes del «desde», al crearla y al cambiarle una sola fecha.
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/piezas", json={
            "id": f"pz-{d.sufijo}", "area": "email", "formato": "Mail", "desde": "2099-01-10", "hasta": "2099-01-05"})
        assert r.status_code == 422, r.text
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/piezas", json={
            "id": f"pz-{d.sufijo}", "area": "email", "formato": "Mail", "desde": "2099-01-10", "hasta": "2099-01-10"})
        assert r.status_code == 201, r.text
        r = await lider.patch(f"/calendario/piezas/pz-{d.sufijo}", json={"hasta": "2099-01-01"})
        assert r.status_code == 422, r.text
        assert "termina antes de empezar" in r.json()["detail"]
        r = await lider.patch(f"/calendario/piezas/pz-{d.sufijo}", json={"desde": "2099-01-12", "hasta": "2099-01-12"})
        assert r.status_code == 200, r.text
    correr(prueba)


# ---------------------------------------------------------------------------
# H-196 y H-194: los avisos de una tarea dicen lo que de verdad pasa
# ---------------------------------------------------------------------------

async def _avisos_de(d, usuario, tarea_id) -> list:
    async with d.Sesion() as s:
        return (await s.execute(
            select(Notificacion).where(
                Notificacion.user_id == usuario.id, Notificacion.origen_ref.contains(tarea_id),
            ).order_by(Notificacion.id)
        )).scalars().all()


@_con_base
def test_tildar_deshacer_y_volver_a_tildar_avisa_una_sola_vez():
    async def prueba(d):
        lider, lucia = Cliente(d.http, d.lider), Cliente(d.http, d.lucia)
        tid = f"ta-tilde-{uuid.uuid4().hex[:8]}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": tid, "titulo": "Retirar carteles", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text

        for _ in range(3):
            r = await lucia.patch(f"/calendario/tareas/{tid}", json={"estado": "hecha"})
            assert r.status_code == 200, r.text
            r = await lucia.patch(f"/calendario/tareas/{tid}", json={"estado": "pendiente"})
            assert r.status_code == 200, r.text
        # Deshecha: el «terminó» sin leer ya no es cierto y no queda.
        assert [a for a in await _avisos_de(d, d.lider, tid) if "terminó" in a.mensaje] == []

        r = await lucia.patch(f"/calendario/tareas/{tid}", json={"estado": "hecha"})
        assert r.status_code == 200, r.text
        terminadas = [a for a in await _avisos_de(d, d.lider, tid) if "terminó" in a.mensaje]
        assert len(terminadas) == 1 and not terminadas[0].leida

        # Ya lo leyó, y se deshace y se vuelve a tildar enseguida: no le llega otro.
        async with d.Sesion() as s:
            (await s.get(Notificacion, terminadas[0].id)).leida = True
            await s.commit()
        await lucia.patch(f"/calendario/tareas/{tid}", json={"estado": "pendiente"})
        r = await lucia.patch(f"/calendario/tareas/{tid}", json={"estado": "hecha"})
        assert r.json()["avisados"] == 0
        assert len([a for a in await _avisos_de(d, d.lider, tid) if "terminó" in a.mensaje]) == 1
    correr(prueba)


@_con_base
def test_el_aviso_de_una_tarea_que_paso_a_otro_o_se_borro_lo_dice():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        tid = f"ta-ya-no-{uuid.uuid4().hex[:8]}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": tid, "titulo": "Textos del mailing", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text
        [aviso] = await _avisos_de(d, d.lucia, tid)
        assert "te asignó una tarea" in aviso.mensaje and not aviso.leida

        # Se la pasan a otra persona: el aviso de Lucía lo dice y deja de contar como nuevo.
        r = await lider.patch(f"/calendario/tareas/{tid}", json={"asignadoA": d.aprob2.id})
        assert r.status_code == 200, r.text
        [aviso] = await _avisos_de(d, d.lucia, tid)
        assert aviso.mensaje.endswith(cal.NOTA_YA_NO_ES_TUYA) and aviso.leida and not aviso.mail_pendiente
        [nuevo] = await _avisos_de(d, d.aprob2, tid)
        assert not nuevo.mensaje.endswith(cal.NOTA_YA_NO_ES_TUYA) and not nuevo.leida

        # La borran: el de quien la tenía lo dice; el de Lucía no se toca otra vez.
        r = await lider.delete(f"/calendario/tareas/{tid}")
        assert r.status_code == 200, r.text
        [nuevo] = await _avisos_de(d, d.aprob2, tid)
        assert nuevo.mensaje.endswith(cal.NOTA_TAREA_BORRADA) and nuevo.leida
        [aviso] = await _avisos_de(d, d.lucia, tid)
        assert aviso.mensaje.endswith(cal.NOTA_YA_NO_ES_TUYA)
        assert cal.NOTA_TAREA_BORRADA not in aviso.mensaje
    correr(prueba)


@_con_base
def test_borrar_la_accion_corrige_los_avisos_de_sus_tareas():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        tid = f"ta-accion-{uuid.uuid4().hex[:8]}"
        r = await lider.post(f"/calendario/barras/{d.ahora.id}/tareas", json={
            "id": tid, "titulo": "Fotos de góndola", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text
        r = await lider.delete(f"/calendario/barras/{d.ahora.id}")
        assert r.status_code == 200, r.text
        [aviso] = await _avisos_de(d, d.lucia, tid)
        assert aviso.mensaje.endswith(cal.NOTA_TAREA_BORRADA) and aviso.leida
    correr(prueba)
