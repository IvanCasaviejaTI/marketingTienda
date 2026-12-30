"""El registro de lo que se hace en la Validación de RRSS (29/12/2026).

Abrir, cerrar, marcar una placa y borrar dejan una fila en `audit_logs` con el
prefijo `rrss.`, como Tareas (#284): así el uso por área (`escuadron_uso`) ve
«rrss». Solo la acción, quién, el id y una o dos marcas: nunca el nombre del
archivo, lo legal, la fecha ni «qué estaba mal» (el registro no se purga y la
base tiene 500 MB). Validar cada placa no se anota: serían decenas de filas
por lote.

Con la API y una base de verdad (TEST_DATABASE_URL; sin ella se saltea),
adentro de una transacción que se deshace al final. La fuente no pasa por la
IA: `validador.preparar_mailing` y `preparar_planilla` se reemplazan, como en
test_rrss_reintentar.py.
"""
import asyncio
import os
import uuid
from datetime import datetime, timezone

import pytest

from app.services import escuadron_uso

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

API = "/api/v1/rrss"


@pytest.fixture
def sin_ia(monkeypatch):
    """La fuente sale armada sin llamar a nadie: un mailing sin productos."""
    from app.services.rrss import imagenes, validador

    async def preparado(*_a, **_k):
        return validador.MailingPreparado({"productos": []}, imagenes.Carillas([]), 0, 0)

    monkeypatch.setattr(validador, "preparar_mailing", preparado)
    monkeypatch.setattr(validador, "preparar_planilla", preparado)


def _con_la_app(prueba):
    """Corre `prueba(http, Sesion, ana, beto)` con dos personas que validan."""
    from app.core.security import create_access_token, hash_password
    from app.models.user import User
    from test_rrss_borrar_lo_propio import _correr

    async def con_personas(http, Sesion):
        sufijo = uuid.uuid4().hex[:8]
        async with Sesion() as s:
            def persona(nombre):
                u = User(
                    email=f"{nombre}.{sufijo}@prueba-rrss.test", full_name=nombre.capitalize(),
                    hashed_password=hash_password("Clave-de-prueba-1"), permissions=["rrss.view", "rrss.validate"],
                    mundos=["tienda_inglesa"], is_active=True, is_superuser=False, es_externo=False,
                    must_change_password=False, password_changed_at=datetime.now(timezone.utc),
                )
                s.add(u)
                return u
            ana, beto = persona("ana"), persona("beto")
            await s.commit()
        for u in (ana, beto):
            u.cabeza = {"Authorization": f"Bearer {create_access_token(u.id)}"}
        await prueba(http, Sesion, ana, beto)

    asyncio.run(_correr(con_personas))


async def _registro(Sesion, *, resource=None, resource_id=None, user_id=None) -> list:
    """Las filas de `rrss.` que cumplen el filtro, en orden."""
    from sqlalchemy import select

    from app.models.audit_log import AuditLog

    q = select(AuditLog).where(AuditLog.action.like("rrss.%"))
    if resource is not None:
        q = q.where(AuditLog.resource == resource)
    if resource_id is not None:
        q = q.where(AuditLog.resource_id == str(resource_id))
    if user_id is not None:
        q = q.where(AuditLog.user_id == user_id)
    async with Sesion() as s:
        return (await s.execute(q.order_by(AuditLog.id))).scalars().all()


async def _abrir(http, u, nombre="campaña-secreta.pdf", tipo="application/pdf", datos=b"%PDF-1.4 prueba") -> int:
    r = await http.post(f"{API}/validaciones", headers=u.cabeza, files={"mailing": (nombre, datos, tipo)},
                        data={"legal_bases": "Bases privadas", "fecha": "31/12/2099"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


async def _con_una_placa(Sesion, vid) -> int:
    """Una placa ya validada por Ramiro («ok»), puesta directo en la base."""
    from app.models.rrss_validacion import RrssValidacionImagen

    async with Sesion() as s:
        img = RrssValidacionImagen(validacion_id=vid, orden=0, nombre_archivo="placa-privada.jpg",
                                   estado="ok", resultado={"filas": []})
        s.add(img)
        await s.commit()
        return img.id


def test_rrss_cuenta_como_su_propia_area():
    assert escuadron_uso.area_de("rrss.marcar") == "rrss"
    assert escuadron_uso.area_de("rrss.crear") == "rrss"


@_con_base
def test_abrir_una_validacion_queda_anotado_con_la_fuente_y_nada_mas(sin_ia):
    async def prueba(http, Sesion, ana, _beto):
        vid = await _abrir(http, ana)
        [fila] = await _registro(Sesion, resource="rrss_validacion", resource_id=vid)
        assert (fila.action, fila.user_id) == ("rrss.crear", ana.id)
        assert fila.details == {"fuente": "mailing"}
        assert "secreta" not in str(fila.details) and "privadas" not in str(fila.details)
        assert "2099" not in str(fila.details)
        assert fila.ip_address is None and fila.user_agent is None

        # Con la planilla de la campaña, la fuente dice «planilla».
        vid = await _abrir(http, ana, "listado.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", b"PK\x03\x04")
        [fila] = await _registro(Sesion, resource="rrss_validacion", resource_id=vid)
        assert fila.details == {"fuente": "planilla"}
    _con_la_app(prueba)


@_con_base
def test_cerrar_dos_veces_y_marcar_igual_dos_veces_dejan_una_fila(sin_ia):
    async def prueba(http, Sesion, ana, _beto):
        vid = await _abrir(http, ana)
        img = await _con_una_placa(Sesion, vid)

        # «Reintentar las que fallaron» vuelve a cerrar: sigue siendo un cierre.
        for _ in range(2):
            r = await http.post(f"{API}/validaciones/{vid}/cerrar", headers=ana.cabeza)
            assert r.status_code == 200, r.text
        filas = await _registro(Sesion, resource="rrss_validacion", resource_id=vid)
        assert [f.action for f in filas] == ["rrss.crear", "rrss.cerrar"]
        assert filas[1].details == {"placas": 1}

        marca = f"{API}/validaciones/{vid}/imagenes/{img}/marca"
        for _ in range(2):
            r = await http.put(marca, headers=ana.cabeza, json={"correcta": True})
            assert r.status_code == 200, r.text
        [fila] = await _registro(Sesion, resource="rrss_placa", resource_id=img)
        assert (fila.action, fila.user_id) == ("rrss.marcar", ana.id)
        assert fila.details == {"correcta": True, "validacion": vid}

        # Cambiar la marca sí es otra fila, y lo que escribió no va.
        r = await http.put(marca, headers=ana.cabeza, json={"correcta": False, "que_estaba_mal": "precio confidencial"})
        assert r.status_code == 200, r.text
        filas = await _registro(Sesion, resource="rrss_placa", resource_id=img)
        assert [f.details for f in filas] == [{"correcta": True, "validacion": vid},
                                              {"correcta": False, "validacion": vid}]
        assert "confidencial" not in str(filas[1].details)
    _con_la_app(prueba)


@_con_base
def test_borrar_dos_veces_deja_una_fila(sin_ia):
    async def prueba(http, Sesion, ana, _beto):
        vid = await _abrir(http, ana)
        r = await http.delete(f"{API}/validaciones/{vid}", headers=ana.cabeza)
        assert r.status_code == 200, r.text
        r = await http.delete(f"{API}/validaciones/{vid}", headers=ana.cabeza)
        assert r.status_code == 404
        filas = await _registro(Sesion, resource="rrss_validacion", resource_id=vid)
        assert [f.action for f in filas] == ["rrss.crear", "rrss.borrar"]
        assert (filas[1].user_id, filas[1].details) == (ana.id, None)
    _con_la_app(prueba)


@_con_base
def test_lo_que_no_existe_o_no_es_suyo_no_anota(sin_ia):
    async def prueba(http, Sesion, ana, beto):
        vid = await _abrir(http, ana)
        img = await _con_una_placa(Sesion, vid)
        r = await http.post(f"{API}/validaciones/{vid}/cerrar", headers=ana.cabeza)
        assert r.status_code == 200, r.text

        # La de Ana, en manos de Beto: 403 y nada.
        assert (await http.post(f"{API}/validaciones/{vid}/cerrar", headers=beto.cabeza)).status_code == 403
        r = await http.put(f"{API}/validaciones/{vid}/imagenes/{img}/marca", headers=beto.cabeza,
                           json={"correcta": True})
        assert r.status_code == 403
        assert (await http.delete(f"{API}/validaciones/{vid}", headers=beto.cabeza)).status_code == 403

        # Un id que no existe: 404. Uno más largo que la columna: 422, nunca 500.
        assert (await http.delete(f"{API}/validaciones/2147483000", headers=beto.cabeza)).status_code == 404
        for url in (f"{API}/validaciones/99999999999999999999",
                    f"{API}/validaciones/2147483648/cerrar"):
            r = await (http.delete(url, headers=beto.cabeza) if not url.endswith("cerrar")
                       else http.post(url, headers=beto.cabeza))
            assert r.status_code in (404, 422), (url, r.status_code)
        r = await http.put(f"{API}/validaciones/{vid}/imagenes/99999999999999999999/marca", headers=beto.cabeza,
                           json={"correcta": True})
        assert r.status_code in (404, 422), r.status_code

        assert await _registro(Sesion, user_id=beto.id) == []
        assert [f.action for f in await _registro(Sesion, user_id=ana.id)] == ["rrss.crear", "rrss.cerrar"]
    _con_la_app(prueba)
