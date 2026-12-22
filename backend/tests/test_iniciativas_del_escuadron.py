"""Las iniciativas del Escuadrón en «El plan» de la pizarra (22/12/2026; Ivan: «quiero un equipo proactivo»).

Lo que el equipo se propone por su cuenta lo anota la sesión después de la reunión del día (skill el-dia-del-escuadron)
con `pedidos.py iniciativa-nueva`, en el lado «plan» de la pizarra, para que se vea en la oficina. No son pedidos de
cambio: nunca pasan a «para_ivan» (los botones de Ivan aparecerían en la tarjeta, pero el publicador hace solo los
pedidos de cambio) y `iniciativa-estado` no mueve un pedido de la gente.

Con la plataforma falsa (se reemplaza `_pedir`): sin red y sin base. Al final, el freno del servidor (la revisión del
22/12/2026: «aprobado» en una propuesta lo pone solo Ivan, también por la API), y con la base si hay TEST_DATABASE_URL.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import escuadron_pizarra as ep

RAIZ = Path(__file__).resolve().parents[2]
URL = os.environ.get("TEST_DATABASE_URL")
PEDIDOS = RAIZ / ".claude" / "skills" / "pedidos-de-cambios" / "scripts" / "pedidos.py"


@pytest.fixture()
def pedidos(monkeypatch):
    spec = importlib.util.spec_from_file_location("pedidos_iniciativas", PEDIDOS)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    llamadas: list[tuple[str, str, dict | None]] = []
    modulo.llamadas = llamadas
    modulo.pizarra = {
        "pedido": [{"id": 12, "lado": "pedido", "titulo": "Un filtro", "estado": "en_curso", "es_pedido_de_cambio": True}],
        "plan": [{"id": 31, "lado": "plan", "titulo": "Cenefas parejas", "estado": "en_curso",
                  "quien": "Lucía, del Escuadrón", "iniciativa_del_escuadron": True},
                 {"id": 32, "lado": "plan", "titulo": "Lo de ayer", "estado": "hecho", "iniciativa_del_escuadron": True},
                 # Lo grande que arman Claude e Ivan también vive en «El plan»: no es del equipo.
                 {"id": 33, "lado": "plan", "titulo": "Clientes VIP, etapa 5", "estado": "en_curso",
                  "quien": "Claude con Ivan", "iniciativa_del_escuadron": False}],
    }

    def _pedir(metodo, ruta, cuerpo=None, timeout=120):
        llamadas.append((metodo, ruta, cuerpo))
        if metodo == "GET":
            return modulo.pizarra
        if metodo == "POST":
            return {"id": 40, **cuerpo}
        return {"id": int(ruta.rsplit("/", 1)[-1]), **(cuerpo or {})}

    monkeypatch.setattr(modulo, "_pedir", _pedir)
    monkeypatch.setattr(modulo, "_entrar", lambda: None)
    return modulo


def _archivo(tmp_path, datos) -> str:
    ruta = tmp_path / "iniciativa.json"
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return str(ruta)


def test_una_iniciativa_va_a_el_plan_a_nombre_de_su_duena(pedidos, tmp_path, capsys):
    pedidos.main(["iniciativa-nueva", "--archivo", _archivo(tmp_path, {
        "quien": "Lucia", "titulo": "  Cenefas:   el mismo botón ", "por_que": "Seis pantallas, tres botones.",
        "que_haremos": "Unificar hacia el de Calendario.", "estado": "en_curso"})])
    metodo, ruta, cuerpo = pedidos.llamadas[-1]
    assert (metodo, ruta) == ("POST", "/escuadron/pizarra")
    assert cuerpo["lado"] == "plan" and cuerpo["estado"] == "en_curso"
    assert cuerpo["titulo"] == "Cenefas: el mismo botón"
    assert cuerpo["quien"] == "Lucía, del Escuadrón"
    assert cuerpo["detalle"] == "Por qué: Seis pantallas, tres botones.\nQué vamos a hacer: Unificar hacia el de Calendario."
    assert json.loads(capsys.readouterr().out)["id"] == 40


def test_sin_estado_arranca_anotada_y_sin_por_que_queda_lo_que_haremos(pedidos, tmp_path):
    pedidos.main(["iniciativa-nueva", "--archivo", _archivo(tmp_path, {
        "quien": "tomas", "titulo": "Dependencias al día", "que_haremos": "Revisar las del front."})])
    cuerpo = pedidos.llamadas[-1][2]
    assert cuerpo["estado"] == "anotado" and cuerpo["detalle"] == "Qué vamos a hacer: Revisar las del front."


@pytest.mark.parametrize("datos", [
    {"quien": "ivan", "titulo": "Algo", "que_haremos": "Algo"},              # no es del Escuadrón
    {"quien": "sofia", "titulo": "Algo", "que_haremos": "Algo", "estado": "para_ivan"},  # nunca con los botones
    {"quien": "sofia", "titulo": "Algo"},                                     # falta qué vamos a hacer
])
def test_lo_que_no_es_una_iniciativa_no_se_anota(pedidos, tmp_path, datos):
    with pytest.raises(SystemExit):
        pedidos.main(["iniciativa-nueva", "--archivo", _archivo(tmp_path, datos)])
    assert not [c for c in pedidos.llamadas if c[0] == "POST"]


def test_iniciativas_trae_solo_lo_abierto_de_el_plan(pedidos, capsys):
    pedidos.main(["iniciativas"])
    abiertas = json.loads(capsys.readouterr().out)
    assert [x["id"] for x in abiertas] == [31]


def test_iniciativa_estado_mueve_solo_las_de_el_plan(pedidos, capsys):
    pedidos.main(["iniciativa-estado", "31", "hecho", "--pr", "https://github.com/IvanCasaviejaTI/marketingTienda/pull/9"])
    metodo, ruta, cuerpo = pedidos.llamadas[-1]
    assert (metodo, ruta) == ("PATCH", "/escuadron/pizarra/31")
    assert cuerpo == {"estado": "hecho", "pr": "https://github.com/IvanCasaviejaTI/marketingTienda/pull/9"}
    # Un pedido de la gente no se mueve por acá (se mueve con `estado`, que avisa a quien lo pidió).
    with pytest.raises(SystemExit):
        pedidos.main(["iniciativa-estado", "12", "hecho"])
    assert pedidos.llamadas[-1][0] == "GET"


def test_una_iniciativa_nunca_pasa_a_para_ivan(pedidos):
    with pytest.raises(SystemExit):
        pedidos.main(["iniciativa-estado", "31", "para_ivan"])
    assert not [c for c in pedidos.llamadas if c[0] == "PATCH"]


def test_al_terminar_deja_lo_que_hizo_en_su_escritorio(pedidos, capsys):
    pedidos.main(["contar", "bruno", "", "--estado", "descansando", "--minutos", "1",
                  "--entrega", "Arreglé el filtro de Entregas", "--enlace", "/entregas"])
    metodo, ruta, cuerpo = pedidos.llamadas[-1]
    assert (metodo, ruta) == ("PUT", "/escuadron/estado/bruno")
    assert cuerpo["entrega"] == "Arreglé el filtro de Entregas" and cuerpo["enlace"] == "/entregas"
    assert cuerpo["estado"] == "descansando"


PROPUESTA = """Qué proponemos: un filtro por local en Entregas.
Para quién y por qué: los 60 locales buscan su pedido a mano.
Qué cuesta: medio día de Bruno y la prueba de Ramiro.
Si no nos decís nada en 5 días hábiles: hacemos solo la versión chica, que no cambia cómo trabaja nadie."""


def test_lo_que_necesita_a_ivan_le_llega_a_su_te_toca_a_vos(pedidos, tmp_path, capsys):
    """Ivan decide con un toque (22/12/2026): la iniciativa pasa a plan_listo con la propuesta y él toca «Me parece
    bien» o «Quiero cambiar algo» en la pizarra. No publica nada."""
    ruta = tmp_path / "propuesta.md"
    ruta.write_text(PROPUESTA, encoding="utf-8")
    pedidos.main(["iniciativa-a-ivan", "31", "--archivo", str(ruta)])
    metodo, destino, cuerpo = pedidos.llamadas[-1]
    assert (metodo, destino) == ("PATCH", "/escuadron/pizarra/31")
    assert cuerpo == {"estado": "plan_listo", "plan": PROPUESTA}
    assert "Te toca a vos" in capsys.readouterr().out


@pytest.mark.parametrize("fila, texto", [
    (31, "Qué proponemos: algo, sin costo ni porqué."),   # le faltan partes: Ivan no decide a ciegas
    (12, PROPUESTA),                                      # un pedido de la gente no es una iniciativa
    (32, PROPUESTA),                                      # ya está hecha
])
def test_a_ivan_no_le_llega_una_propuesta_a_medias_ni_lo_que_no_es_del_plan(pedidos, tmp_path, fila, texto):
    ruta = tmp_path / "propuesta.md"
    ruta.write_text(texto, encoding="utf-8")
    with pytest.raises(SystemExit):
        pedidos.main(["iniciativa-a-ivan", str(fila), "--archivo", str(ruta)])
    assert not [c for c in pedidos.llamadas if c[0] == "PATCH"]


def test_iniciativas_dice_lo_que_dijo_ivan(pedidos, capsys):
    """«dale» solo si el plan lo aprobó la cuenta de Ivan (la revisión del 22/12/2026: cualquier «aprobado» contaba)."""
    del_equipo = {"lado": "plan", "quien": "Bruno, del Escuadrón"}
    pedidos.pizarra["plan"] = [
        {"id": 41, **del_equipo, "titulo": "Espera", "estado": "plan_listo", "plan": PROPUESTA},
        {"id": 42, **del_equipo, "titulo": "Dale", "estado": "aprobado", "plan": PROPUESTA, "aprobado_por_ivan": True},
        {"id": 43, **del_equipo, "titulo": "Cambiar", "estado": "anotado", "plan": PROPUESTA, "respuesta": "Hablemos"},
        {"id": 44, **del_equipo, "titulo": "Nuestra", "estado": "en_curso"},
        {"id": 45, **del_equipo, "titulo": "Aprobada a mano", "estado": "aprobado", "plan": PROPUESTA,
         "aprobado_por_ivan": False},
    ]
    pedidos.main(["iniciativas"])
    dijo = {x["id"]: x["ivan"] for x in json.loads(capsys.readouterr().out)}
    assert dijo == {41: "espera", 42: "dale", 43: "quiere cambiar", 44: None, 45: None}


def test_lo_de_claude_con_ivan_no_es_una_iniciativa_del_equipo(pedidos, capsys, tmp_path):
    """La revisión: `iniciativas`, `iniciativa-estado` e `iniciativa-a-ivan` tomaban cualquier tarjeta de «El plan»."""
    pedidos.main(["iniciativas"])
    assert [x["id"] for x in json.loads(capsys.readouterr().out)] == [31]
    with pytest.raises(SystemExit):
        pedidos.main(["iniciativa-estado", "33", "hecho"])
    ruta = tmp_path / "propuesta.md"
    ruta.write_text(PROPUESTA, encoding="utf-8")
    with pytest.raises(SystemExit):
        pedidos.main(["iniciativa-a-ivan", "33", "--archivo", str(ruta)])
    assert not [c for c in pedidos.llamadas if c[0] == "PATCH"]
    # Sin el campo nuevo (un servidor de antes), se mira «quien».
    assert pedidos.es_iniciativa_del_equipo({"quien": "Sofía, del Escuadrón"})
    assert not pedidos.es_iniciativa_del_equipo({"quien": "Claude con Ivan"})


def test_una_propuesta_que_espera_a_ivan_solo_se_puede_retirar(pedidos):
    pedidos.pizarra["plan"][0]["estado"] = "plan_listo"
    for estado in ("en_curso", "hecho"):
        with pytest.raises(SystemExit):
            pedidos.main(["iniciativa-estado", "31", estado])
    assert not [c for c in pedidos.llamadas if c[0] == "PATCH"]
    pedidos.main(["iniciativa-estado", "31", "descartado"])
    assert pedidos.llamadas[-1] == ("PATCH", "/escuadron/pizarra/31", {"estado": "descartado"})


def test_estado_no_aprueba_ni_manda_a_ivan_una_tarjeta_de_el_plan(pedidos):
    for estado in ("aprobado", "para_ivan"):
        with pytest.raises(SystemExit):
            pedidos.main(["estado", "31", estado])
    assert not [c for c in pedidos.llamadas if c[0] == "PATCH"]
    pedidos.main(["estado", "12", "aprobado"])                  # un pedido de la gente, como siempre
    assert pedidos.llamadas[-1] == ("PATCH", "/escuadron/pizarra/12", {"estado": "aprobado"})
    # Lo de Claude e Ivan en «El plan» (las etapas de los proyectos) sí pasa a «para_ivan» con su PR.
    pedidos.main(["estado", "33", "para_ivan"])
    assert ("PATCH", "/escuadron/pizarra/33", {"estado": "para_ivan"}) in pedidos.llamadas


# ---------------------------------------------------------------------------
# El freno en el servidor: «aprobado» en una propuesta del Escuadrón lo pone solo Ivan
# ---------------------------------------------------------------------------

def _fila(lado="plan", estado="plan_listo", quien="Bruno, del Escuadrón"):
    return SimpleNamespace(lado=lado, estado=estado, quien=quien)


def test_el_servidor_no_deja_aprobar_a_mano_una_propuesta():
    for estado in ("aprobado", "para_ivan"):
        assert ep.cambio_de_una_iniciativa(_fila(), estado) == ep.SOLO_IVAN_APRUEBA
        assert ep.cambio_de_una_iniciativa(_fila(estado="en_curso"), estado) == ep.SOLO_IVAN_APRUEBA
    # Mientras espera a Ivan, el equipo solo la retira.
    assert ep.cambio_de_una_iniciativa(_fila(), "en_curso") == ep.SOLO_IVAN_DECIDE
    assert ep.cambio_de_una_iniciativa(_fila(), "hecho") == ep.SOLO_IVAN_DECIDE
    assert ep.cambio_de_una_iniciativa(_fila(), "anotado") is None
    assert ep.cambio_de_una_iniciativa(_fila(), "descartado") is None
    # Llevársela a Ivan, empezarla después de su «dale» y terminarla, sí.
    assert ep.cambio_de_una_iniciativa(_fila(estado="anotado"), "plan_listo") is None
    assert ep.cambio_de_una_iniciativa(_fila(estado="aprobado"), "en_curso") is None
    assert ep.cambio_de_una_iniciativa(_fila(estado="en_curso"), "hecho") is None
    # Los pedidos de la gente siguen como siempre.
    assert ep.cambio_de_una_iniciativa(_fila("pedido"), "aprobado") is None
    # Y lo de Claude e Ivan en «El plan» (las etapas de los proyectos): en curso y esperando a Ivan con su PR.
    for quien in ("Claude con Ivan", None):
        assert ep.cambio_de_una_iniciativa(_fila(estado="en_curso", quien=quien), "para_ivan") is None
        assert ep.cambio_de_una_iniciativa(_fila(estado="aprobado", quien=quien), "en_curso") is None


@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_con_la_base_la_cuenta_de_agente_no_aprueba_y_ivan_si(monkeypatch):
    """Lo de la revisión, con la API: PATCH {"estado": "aprobado"} con la cuenta de agente sobre una propuesta en
    plan_listo daba 200 y quedaba «aprobado»."""
    from test_tablero_agencia_api import Cliente, _persona, correr  # noqa: PLC0415

    from app.models.user import User  # noqa: PLC0415

    async def prueba(d):
        agente = await _persona(d, "Valentina Agente", permisos=("escuadron.oficina", "escuadron.contar"))
        ivan = await _persona(d, "Ivan Publica", permisos=("escuadron.oficina", "platform.admin"))
        async with d.Sesion() as s:
            (await s.get(User, agente.id)).clave_fija = True
            (await s.get(User, ivan.id)).is_superuser = True
            await s.commit()
        monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", ivan.id)
        c = Cliente(d.http, agente)
        r = await c.post("/escuadron/pizarra", json={"lado": "plan", "titulo": f"Un filtro {d.sufijo}",
                                                     "quien": "Bruno, del Escuadrón", "estado": "anotado"})
        assert r.status_code == 201, r.text
        fila = r.json()["id"]
        assert r.json()["iniciativa_del_escuadron"] is True
        r = await c.patch(f"/escuadron/pizarra/{fila}", json={"estado": "plan_listo", "plan": "Qué proponemos: …"})
        assert r.status_code == 200, r.text
        for estado in ("aprobado", "para_ivan", "en_curso"):
            r = await c.patch(f"/escuadron/pizarra/{fila}", json={"estado": estado})
            assert r.status_code == 403, (estado, r.text)
        r = await Cliente(d.http, ivan).post(f"/escuadron/pizarra/{fila}/respuesta", json={"ok": True})
        assert r.status_code == 200, r.text
        assert r.json()["estado"] == "aprobado" and r.json()["aprobado_por_ivan"] is True
        r = await c.patch(f"/escuadron/pizarra/{fila}", json={"estado": "en_curso"})
        assert r.status_code == 200, r.text

    correr(prueba)
