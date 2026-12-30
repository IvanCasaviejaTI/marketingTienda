"""«Ya lo leí» del cartel rojo de La oficina (29/12/2026).

Ivan, del cartel «!» arriba de un escritorio: «ya entendí, una vez lo leo, basta». Al tocar el «!» (o
abrir la conversación de ese agente) se ve el texto con «Ya lo leí»: POST /escuadron/alerta/{agente}/leida
lo saca (un admin o la cuenta de agente), sin tocarle al agente su estado ni lo que está haciendo, y el
mismo texto no vuelve a prenderse ese día (hora de Montevideo); otro texto, o al día siguiente, sí.

Lo puro y la ruta con una base de mentira van siempre; la ruta contra Postgres (TEST_DATABASE_URL), al
final, se saltea sin esa variable.
"""
from __future__ import annotations

import importlib.util
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import escuadron
from app.services.calendario_consultas import URUGUAY

from test_escuadron import AGENTE, ANA, JEFA, _app, _oficina, _usuario  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
CARTEL = "No se pudo leer: Botiga"
ADMIN = _usuario("platform.admin", "escuadron.oficina", uid=30, nombre="Admin")


def uy(dia, hora, minuto=0):
    return datetime(2026, 12, dia, hora, minuto, tzinfo=URUGUAY)


# ── Lo puro ──────────────────────────────────────────────────────────────────

def test_el_mismo_cartel_leido_hoy_no_vuelve_y_otro_o_manana_si():
    fila = SimpleNamespace(alerta_leida=CARTEL, alerta_leida_en=uy(29, 9, 0))
    assert escuadron.alerta_ya_leida(fila, CARTEL, uy(29, 23, 59)) is True
    assert escuadron.alerta_ya_leida(fila, "No se pudo leer: Ta-Ta", uy(29, 10)) is False
    assert escuadron.alerta_ya_leida(fila, CARTEL, uy(30, 0, 1)) is False
    # El día es el de Montevideo: leído a las 23:30 de acá (02:30 en UTC, ya del 30) vale para el 29.
    tarde = SimpleNamespace(alerta_leida=CARTEL, alerta_leida_en=uy(29, 23, 30))
    assert escuadron.alerta_ya_leida(tarde, CARTEL, uy(29, 23, 50)) is True
    assert escuadron.alerta_ya_leida(tarde, CARTEL, datetime(2026, 12, 30, 3, 10, tzinfo=timezone.utc)) is False
    # Sin nada leído, o sin texto, nunca.
    assert escuadron.alerta_ya_leida(None, CARTEL, uy(29, 10)) is False
    assert escuadron.alerta_ya_leida(SimpleNamespace(), CARTEL, uy(29, 10)) is False
    assert escuadron.alerta_ya_leida(fila, "", uy(29, 10)) is False


# ── La ruta, con una base de mentira ─────────────────────────────────────────

def _avisa(filas, monkeypatch, ahora, **cuerpo):
    agente = _app(AGENTE, monkeypatch, filas=filas, ahora=ahora)
    r = agente.cliente.put("/escuadron/estado/valentina", json={"estado": "trabajando", "minutos": 60, **cuerpo})
    assert r.status_code == 200, r.text
    return r.json()


def test_ya_lo_lei_saca_el_cartel_sin_tocar_lo_que_esta_haciendo(monkeypatch):
    filas: dict = {}
    dicho = _avisa(filas, monkeypatch, uy(29, 7, 55), que_hace="Bajando las campañas", alerta=CARTEL, minutos=180)
    assert dicho["alerta"]["texto"] == CARTEL
    antes = {k: getattr(filas["valentina"], k) for k in ("estado", "que_hace", "desde", "hasta", "actualizado_por")}

    jefa = _app(JEFA, monkeypatch, filas=filas, ahora=uy(29, 9, 0))
    r = jefa.cliente.post("/escuadron/alerta/valentina/leida")
    assert r.status_code == 200, r.text
    assert r.json()["alerta"] is None and r.json()["estado"] == "trabajando"
    assert r.json()["que_hace"] == "Bajando las campañas"
    fila = filas["valentina"]
    assert {k: getattr(fila, k) for k in antes} == antes  # ni su estado ni lo que hace
    assert (fila.alerta, fila.alerta_en, fila.alerta_leida, fila.alerta_leida_en) == ("", None, CARTEL, uy(29, 9, 0))
    v = {i["clave"]: i for i in _oficina(_app(ANA, monkeypatch, filas=filas, ahora=uy(29, 9, 5)))["integrantes"]}
    assert v["valentina"]["alerta"] is None

    # Ya no tiene cartel: 404 y no cambia nada.
    assert jefa.cliente.post("/escuadron/alerta/valentina/leida").status_code == 404


def test_si_lo_repite_el_mismo_dia_no_vuelve_otro_o_al_dia_siguiente_si(monkeypatch):
    filas: dict = {}
    _avisa(filas, monkeypatch, uy(29, 7, 55), alerta=CARTEL)
    assert _app(ADMIN, monkeypatch, filas=filas, ahora=uy(29, 9)).cliente.post(
        "/escuadron/alerta/valentina/leida").status_code == 200

    # La corrida de la tarde repite lo mismo: no se prende.
    assert _avisa(filas, monkeypatch, uy(29, 11, 30), alerta=CARTEL)["alerta"] is None
    assert filas["valentina"].alerta == ""
    # Otro cartel, sí.
    assert _avisa(filas, monkeypatch, uy(29, 12), alerta="No se pudo leer: Ta-Ta")["alerta"]["texto"] == \
        "No se pudo leer: Ta-Ta"
    # Y si después vuelve a decir el que ya se leyó, ese es el de ahora: sin cartel.
    assert _avisa(filas, monkeypatch, uy(29, 12, 30), alerta=CARTEL)["alerta"] is None
    # Al día siguiente, el mismo texto vuelve a prenderse.
    assert _avisa(filas, monkeypatch, uy(30, 7, 55), alerta=CARTEL)["alerta"]["texto"] == CARTEL


def test_quien_puede_sacarlo(monkeypatch):
    filas: dict = {}
    _avisa(filas, monkeypatch, uy(29, 7, 55), alerta=CARTEL)
    # Con solo la oficina, no.
    r = _app(ANA, monkeypatch, filas=filas, ahora=uy(29, 9)).cliente.post("/escuadron/alerta/valentina/leida")
    assert r.status_code == 403 and filas["valentina"].alerta == CARTEL
    # Un integrante que no existe.
    assert _app(JEFA, monkeypatch, filas=filas).cliente.post("/escuadron/alerta/nadie/leida").status_code == 404
    # La cuenta de agente sí (ya lo podía sacar con el PUT).
    assert _app(AGENTE, monkeypatch, filas=filas, ahora=uy(29, 9)).cliente.post(
        "/escuadron/alerta/valentina/leida").status_code == 200


def test_un_cartel_vencido_no_se_lee():
    """Más viejo que ALERTA_DIAS ya no se ve: no hay nada que leer."""
    import asyncio

    viejo = SimpleNamespace(alerta=CARTEL, alerta_en=uy(20, 8), alerta_leida="", alerta_leida_en=None)

    class Sesion:
        async def get(self, *_a, **_k):
            return viejo

        async def commit(self):
            raise AssertionError("no tiene que guardar nada")

    assert asyncio.run(escuadron.leer_alerta(Sesion(), escuadron.POR_CLAVE["valentina"], uy(29, 9))) is False
    assert viejo.alerta == CARTEL


# ── La migración 0135 ────────────────────────────────────────────────────────

def test_la_migracion_0135_suma_las_dos_columnas_y_las_saca():
    ruta = RAIZ / "backend" / "migrations" / "versions" / "0135_alerta_leida_del_escuadron.py"
    spec = importlib.util.spec_from_file_location("migracion_0135", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    # Colgada de la 0134 (la de main): una sola cabeza (test_cabezas_de_migraciones.py).
    assert (m.revision, m.down_revision) == ("0135", "0134")
    fuente = ruta.read_text(encoding="utf-8")
    for c in ("alerta_leida", "alerta_leida_en"):
        assert f'"escuadron_estados", sa.Column("{c}"' in fuente, c
        assert f'op.drop_column("escuadron_estados", "{c}")' in fuente.split("def downgrade")[1], c
    from app.models.escuadron_estado import EscuadronEstado

    columnas = EscuadronEstado.__table__.columns
    assert columnas["alerta_leida"].type.length == 300 and not columnas["alerta_leida"].nullable
    assert columnas["alerta_leida_en"].nullable


# ── La ruta contra una base de verdad ────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")


@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_con_la_base_ya_lo_lei_y_no_vuelve_el_mismo_dia():
    from test_tablero_agencia_api import Cliente, _persona, correr

    from app.models.escuadron_estado import EscuadronEstado

    async def prueba(d):
        agente = await _persona(d, "Agente Lechuza", permisos=("escuadron.contar",))
        admin = await _persona(d, "Admin Lechuza", permisos=("platform.admin", "escuadron.oficina"))
        mira = await _persona(d, "Mira Lechuza", permisos=("escuadron.oficina",))
        r = await Cliente(d.http, agente).put("/escuadron/estado/valentina", json={
            "estado": "trabajando", "que_hace": "Bajando las campañas", "minutos": 60, "alerta": CARTEL})
        assert r.status_code == 200, r.text
        assert r.json()["alerta"]["texto"] == CARTEL

        # Con solo la oficina, no lo puede sacar.
        assert (await Cliente(d.http, mira).post("/escuadron/alerta/valentina/leida")).status_code == 403

        r = await Cliente(d.http, admin).post("/escuadron/alerta/valentina/leida")
        assert r.status_code == 200, r.text
        assert r.json()["alerta"] is None
        assert (r.json()["estado"], r.json()["que_hace"]) == ("trabajando", "Bajando las campañas")
        async with d.Sesion() as s:
            fila = await s.get(EscuadronEstado, "valentina")
            assert (fila.alerta, fila.alerta_en, fila.alerta_leida) == ("", None, CARTEL)
            assert fila.alerta_leida_en is not None and fila.actualizado_por == agente.id
        oficina = (await Cliente(d.http, mira).get("/escuadron")).json()
        assert next(i for i in oficina["integrantes"] if i["clave"] == "valentina")["alerta"] is None
        assert (await Cliente(d.http, admin).post("/escuadron/alerta/valentina/leida")).status_code == 404

        # El mismo cartel, el mismo día: no vuelve. Otro, sí.
        r = await Cliente(d.http, agente).put("/escuadron/estado/valentina", json={
            "estado": "descansando", "minutos": 1, "alerta": CARTEL})
        assert r.status_code == 200 and r.json()["alerta"] is None
        r = await Cliente(d.http, agente).put("/escuadron/estado/valentina", json={
            "estado": "descansando", "minutos": 1, "alerta": "No se pudo leer: Ta-Ta"})
        assert r.json()["alerta"]["texto"] == "No se pudo leer: Ta-Ta"

        # Al día siguiente, el mismo vuelve (lo leído quedó de ayer).
        async with d.Sesion() as s:
            fila = await s.get(EscuadronEstado, "valentina")
            fila.alerta_leida_en = fila.alerta_leida_en - timedelta(days=1)
            await s.commit()
        r = await Cliente(d.http, agente).put("/escuadron/estado/valentina", json={
            "estado": "descansando", "minutos": 1, "alerta": CARTEL})
        assert r.json()["alerta"]["texto"] == CARTEL
    correr(prueba)
