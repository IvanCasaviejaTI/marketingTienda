"""«Salir a preguntar» (22/12/2026; docs/equipo-nocturno/EQUIPO.md, «Hablar con la gente»): el dueño de un área le
escribe a alguien de Tienda que la usa. La revisión del PR #252: casi todos los frenos eran solo texto (ni el script
ni el servidor miraban el dominio, que la dirección fuera de alguien de `contactos` ni la regla de una por semana, y
ninguna vuelta podía saber a quién ya se le había escrito). Ahora:

- `correo.py preguntar` sale solo por la plataforma, a una sola dirección del dominio, sin links ni Clientes VIP;
- POST /escuadron/correo/enviar con `pregunta_de` mira que sea una persona a quien se le puede escribir, sin
  adjuntos, un mail nuevo, y que ni a esa persona ni a ese dueño les haya tocado ya su pregunta de la semana;
- el AuditLog guarda la huella de la dirección (no la dirección) y el dueño.

Con la plataforma y el Gmail falsos de test_correo_por_la_plataforma; lo de la base, con TEST_DATABASE_URL. Las
direcciones son inventadas.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from app.services import escuadron_uso as uso
from test_correo_por_la_plataforma import _el_envio, correo, plataforma  # noqa: F401 (las fixtures)

URL = os.environ.get("TEST_DATABASE_URL")
PREGUNTA = "¿Cuando bajás las cenefas de la semana, usás el filtro por local o las bajás todas?"


@pytest.fixture
def frenos(monkeypatch):
    """La parte del freno que mira la base, falsa: dice lo que diga `no` y anota con qué la llamaron."""
    monkeypatch.setattr(uso.settings, "ESCUADRON_PREGUNTA_DOMINIOS", "ejemplo.test")
    estado = {"no": None, "llamadas": []}

    async def falso(db, direccion, dueno, ahora=None):
        estado["llamadas"].append((direccion, dueno))
        return estado["no"]

    monkeypatch.setattr(uso, "por_que_no_se_puede_preguntar", falso)
    return estado


def test_lo_que_no_es_una_pregunta(monkeypatch):
    monkeypatch.setattr(uso.settings, "ESCUADRON_PREGUNTA_DOMINIOS", "tiendainglesa.com.uy")
    assert uso.problema_de_la_pregunta(["ana@tiendainglesa.com.uy"], ["jefe@tiendainglesa.com.uy"], 0, {}) is None
    assert "una sola persona" in uso.problema_de_la_pregunta(
        ["ana@tiendainglesa.com.uy", "beto@tiendainglesa.com.uy"], [], 0, {})
    assert "nunca" in uso.problema_de_la_pregunta(["alguien@gmail.test"], [], 0, {})
    assert "sin adjuntos" in uso.problema_de_la_pregunta(["ana@tiendainglesa.com.uy"], [], 1, {})
    assert "mail nuevo" in uso.problema_de_la_pregunta(["ana@tiendainglesa.com.uy"], [], 0, {"In-Reply-To": "<m@x>"})
    huella = uso.huella_de_persona(" Ana@TiendaInglesa.com.uy ")
    assert huella == uso.huella_de_persona("ana@tiendainglesa.com.uy") and "@" not in huella and len(huella) == 40


def test_la_pregunta_sale_por_la_plataforma_con_ivan_en_copia_y_queda_su_huella(correo, plataforma, frenos):
    correo.preguntar("Ana@Ejemplo.test", "Una pregunta sobre las cenefas", PREGUNTA, "lucia")
    envio = _el_envio(plataforma)
    assert envio.json["pregunta_de"] == "lucia" and envio.json["para"] == ["ana@ejemplo.test"]
    assert envio.json["cc"] == ["ivan@ejemplo.test"] and envio.json["adjuntos"] == []
    assert envio.json["nombre"].startswith("Lucía")
    assert frenos["llamadas"] == [("ana@ejemplo.test", "lucia")]
    filas = [f for f in plataforma.sesion.agregados if f.action == uso.PREGUNTA]
    assert len(filas) == 1
    assert filas[0].details == {"persona": uso.huella_de_persona("ana@ejemplo.test"), "dueno": "lucia"}
    assert "@" not in json.dumps(filas[0].details)


@pytest.mark.parametrize("codigo, motivo", [
    (429, "A esa persona ya le preguntamos esta semana: una pregunta por semana y por persona."),
    (429, "Ese dueño ya hizo su pregunta de esta semana: una por semana y por dueño."),
    (422, "Esa dirección no es de alguien a quien el dueño de un área le pueda escribir (la da `contactos`)."),
])
def test_si_ya_le_tocaba_o_no_es_de_contactos_no_sale(correo, plataforma, frenos, codigo, motivo):
    frenos["no"] = (codigo, motivo)
    with pytest.raises(SystemExit) as error:
        correo.preguntar("ana@ejemplo.test", "Una pregunta", PREGUNTA, "lucia")
    assert str(codigo) in str(error.value) and motivo in str(error.value)
    assert plataforma.gmail.ultimo is None
    assert not [f for f in plataforma.sesion.agregados if f.action == uso.PREGUNTA]


@pytest.mark.parametrize("para, texto, dueno", [
    ("alguien@gmail.test", PREGUNTA, "lucia"),                                 # de otro dominio
    ("ana@ejemplo.test, beto@ejemplo.test", PREGUNTA, "lucia"),                # a dos
    ("ana@ejemplo.test", "Mirá esto: https://otro.test/x", "lucia"),           # con un link
    ("ana@ejemplo.test", "¿Cómo usás Clientes VIP?", "valentina"),             # Clientes VIP
    ("ana@ejemplo.test", PREGUNTA, "ivan"),                                    # no es del Escuadrón
])
def test_lo_que_el_script_no_manda(correo, plataforma, frenos, para, texto, dueno):
    with pytest.raises(SystemExit):
        correo.preguntar(para, "Una pregunta", texto, dueno)
    assert not plataforma.pedidos and plataforma.gmail.ultimo is None


def test_sin_la_cuenta_de_agente_no_sale(correo, plataforma, frenos, monkeypatch):
    # Sale solo por la plataforma (la que lleva la cuenta de una por semana): sin su cuenta, no sale por ningún lado.
    monkeypatch.delenv("VIP_CLAVE")
    with pytest.raises(SystemExit, match="VIP_CLAVE"):
        correo.preguntar("ana@ejemplo.test", "Una pregunta", PREGUNTA, "lucia")
    assert not plataforma.pedidos


@pytest.mark.parametrize("cambio, detalle", [
    ({"para": ["ana@ejemplo.test", "beto@ejemplo.test"]}, "una sola persona"),
    ({"para": ["alguien@gmail.test"]}, "nunca"),
    ({"cabeceras": {"In-Reply-To": "<m@x.test>"}}, "mail nuevo"),
    ({"pregunta_de": "ivan"}, "no está en el Escuadrón"),
])
def test_el_servidor_frena_aunque_no_pase_por_el_script(plataforma, frenos, cambio, detalle):
    """La ruta, directo (una sesión que arma el pedido a mano): los frenos están en el servidor."""
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from app.api.routes import escuadron as rutas  # noqa: PLC0415

    mail = {"nombre": "Lucía · Escuadrón Lechuza", "para": ["ana@ejemplo.test"], "cc": ["ivan@ejemplo.test"],
            "asunto": "Una pregunta", "texto": PREGUNTA, "reply_to": ["respuestas@buzon.test"], "pregunta_de": "lucia",
            **cambio}
    cliente = TestClient(_app(rutas))
    r = cliente.post(f"{rutas.router.prefix}/correo/enviar", json=mail)
    assert r.status_code == 422, r.text
    assert detalle.lower() in r.json()["detail"].lower()
    assert plataforma.gmail.ultimo is None


def _app(rutas):
    """La misma app de la fixture `plataforma` (la ruta de verdad, la cuenta de agente y la base falsa)."""
    from fastapi import FastAPI  # noqa: PLC0415

    from app.core.database import get_db  # noqa: PLC0415
    from app.core.deps import get_current_user  # noqa: PLC0415
    from test_escuadron_correo_enviar import AGENTE, _Sesion  # noqa: PLC0415

    async def base():
        yield _Sesion()

    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: AGENTE
    return app


@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_una_pregunta_por_semana_por_persona_y_por_dueno_con_la_base(monkeypatch):
    from test_tablero_agencia_api import _persona, correr  # noqa: PLC0415

    from app.models.audit_log import AuditLog  # noqa: PLC0415
    from app.models.user import User  # noqa: PLC0415

    monkeypatch.setattr(uso.settings, "QUIEN_PUBLICA_ID", 0)

    async def prueba(d):
        ana = await _persona(d, "Ana Cenefas", permisos=("cenefas.view",))
        beto = await _persona(d, "Beto Cenefas", permisos=("cenefas.view",))
        agencia = await _persona(d, "Ana Agencia", permisos=("calendario.view",), externo=True, empresa="Agencia")
        correos = {}
        async with d.Sesion() as s:
            for u, nombre in ((ana, "ana"), (beto, "beto"), (agencia, "agencia")):
                correos[nombre] = f"{nombre}.{d.sufijo}@tiendainglesa.com.uy"
                (await s.get(User, u.id)).email = correos[nombre]
            await s.commit()
        ahora = datetime.now(timezone.utc)
        async with d.Sesion() as s:
            assert await uso.por_que_no_se_puede_preguntar(s, correos["ana"], "lucia", ahora) is None
            # Ni una agencia ni alguien que no tiene cuenta: no son de `contactos`.
            assert (await uso.por_que_no_se_puede_preguntar(s, correos["agencia"], "lucia", ahora))[0] == 422
            assert (await uso.por_que_no_se_puede_preguntar(s, f"nadie.{d.sufijo}@tiendainglesa.com.uy", "lucia",
                                                            ahora))[0] == 422
            s.add(AuditLog(user_id=None, action=uso.PREGUNTA, resource="correo",
                           details={"persona": uso.huella_de_persona(correos["ana"]), "dueno": f"lucia{d.sufijo}"}))
            await s.commit()
        async with d.Sesion() as s:
            # A Ana ya le preguntaron esta semana (otro dueño): no.
            assert (await uso.por_que_no_se_puede_preguntar(s, correos["ana"], "bruno", ahora))[0] == 429
            # El mismo dueño, a otra persona: tampoco.
            assert (await uso.por_que_no_se_puede_preguntar(s, correos["beto"], f"lucia{d.sufijo}", ahora))[0] == 429
            # Otro dueño a otra persona, sí; y a la semana siguiente, a Ana también.
            assert await uso.por_que_no_se_puede_preguntar(s, correos["beto"], "bruno", ahora) is None
            assert await uso.por_que_no_se_puede_preguntar(s, correos["ana"], "bruno", ahora + timedelta(days=8)) is None

    correr(prueba)
