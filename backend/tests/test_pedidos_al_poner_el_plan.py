"""Al poner el plan, los que lo pensaron dejan de estar «Pensando el pedido #N» (la revisión del 21/12/2026).

Antes `pedidos.py plan` solo liberaba a Sofía: Tomás, Lucía y el agente al que se lo pidieron seguían en la oficina
«Pensando el pedido #N» hasta 30 minutos después de que el plan ya estaba. Ahora `plan` recibe `--consultados
tomas,lucia,…` y libera a Sofía (que deja el plan en su escritorio), a esos, a los que nombra el renglón «Lo
pensaron» del plan y al agente al que se lo pidieron (skill pedidos-de-cambios, paso 2).

Con la plataforma falsa (se reemplaza `_pedir`): sin red y sin base.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
PEDIDOS = RAIZ / ".claude" / "skills" / "pedidos-de-cambios" / "scripts" / "pedidos.py"


@pytest.fixture()
def pedidos(monkeypatch):
    spec = importlib.util.spec_from_file_location("pedidos_al_poner_el_plan", PEDIDOS)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    llamadas: list[tuple[str, str, dict | None]] = []
    modulo.llamadas = llamadas
    modulo.respuesta_del_pedido = {"id": 12, "estado": "plan_listo", "agente": "valentina"}

    def _pedir(metodo, ruta, cuerpo=None, timeout=120):
        llamadas.append((metodo, ruta, cuerpo))
        if metodo == "PATCH":
            return dict(modulo.respuesta_del_pedido)
        return {}

    monkeypatch.setattr(modulo, "_pedir", _pedir)
    monkeypatch.setattr(modulo, "_entrar", lambda: None)
    return modulo


def _avisos(llamadas):
    """A quién se le contó qué en la oficina, en orden: (clave, cuerpo)."""
    return [(ruta.rsplit("/", 1)[-1], cuerpo) for metodo, ruta, cuerpo in llamadas if metodo == "PUT"]


PLAN = ("Lo que entendimos: un filtro por marca.\n\nQué se va a hacer:\n- Un filtro\n\n"
        "Lo pensaron: Sofía (qué necesita), Tomás (técnico y riesgos), Lucía (cómo se ve)")


def test_al_poner_el_plan_dejan_de_pensarlo_todos_los_consultados(pedidos, tmp_path, capsys):
    plan = tmp_path / "plan.md"
    plan.write_text(PLAN, encoding="utf-8")
    pedidos.main(["plan", "12", "--archivo", str(plan), "--consultados", "tomas,lucía,ramiro"])
    metodo, ruta, cuerpo = pedidos.llamadas[0]
    assert (metodo, ruta) == ("PATCH", "/escuadron/pizarra/12")
    assert cuerpo == {"plan": PLAN, "estado": "plan_listo"}
    avisos = _avisos(pedidos.llamadas)
    # Sofía primero, con el plan en su escritorio; después los consultados y, por si faltaba, el agente del pedido.
    assert [clave for clave, _ in avisos] == ["sofia", "tomas", "lucia", "ramiro", "valentina"]
    assert avisos[0][1] == {"estado": "descansando", "que_hace": "", "minutos": 1,
                            "entrega": "El plan del pedido #12", "enlace": "/escuadron?pedido=12"}
    for _, cuerpo in avisos[1:]:
        assert cuerpo == {"estado": "descansando", "que_hace": "", "minutos": 1}   # sin tocar lo que dejaron hoy
    salida = capsys.readouterr().out
    assert "Plan puesto en el pedido 12" in salida
    assert "dejaron de pensarlo: sofia, tomas, lucia, ramiro, valentina." in salida


def test_sin_consultados_alcanza_el_renglon_lo_pensaron_y_el_agente_del_pedido(pedidos):
    """Si la rutina se olvida de --consultados, el renglón «Lo pensaron» (aunque venga entre comillas y en negrita,
    como lo mostraba el skill) y el agente al que se lo pidieron igual los liberan."""
    plan = "Qué se va a hacer:\n- Un filtro\n\n**«Lo pensaron: Sofía (producto), Tomás (técnico), Bruno (cómo)»**"
    pedidos.respuesta_del_pedido = {"id": 7, "estado": "plan_listo", "agente": "lucia"}
    pedidos.main(["plan", "7", "--texto", plan])
    assert [clave for clave, _ in _avisos(pedidos.llamadas)] == ["sofia", "tomas", "bruno", "lucia"]


def test_sin_nada_libera_a_sofia_como_antes(pedidos):
    pedidos.respuesta_del_pedido = {"id": 3, "estado": "plan_listo", "agente": None}
    pedidos.main(["plan", "3", "--texto", "1. Un filtro"])
    avisos = _avisos(pedidos.llamadas)
    assert [clave for clave, _ in avisos] == ["sofia"] and avisos[0][1]["entrega"] == "El plan del pedido #3"


def test_un_nombre_que_no_es_del_escuadron_frena_antes_de_poner_el_plan(pedidos, capsys):
    with pytest.raises(SystemExit) as salida:
        pedidos.main(["plan", "12", "--texto", "1. Un filtro", "--consultados", "tomas,tomaz"])
    assert salida.value.code == 2
    assert pedidos.llamadas == []   # ni el plan ni la oficina
    assert "no son del Escuadrón: tomaz" in capsys.readouterr().err


def test_si_la_oficina_no_contesta_el_plan_igual_queda(pedidos, monkeypatch, capsys):
    def _pedir(metodo, ruta, cuerpo=None, timeout=120):
        pedidos.llamadas.append((metodo, ruta, cuerpo))
        if metodo == "PUT":
            raise SystemExit("La plataforma respondió 502 en /escuadron/estado")
        return {"id": 12, "estado": "plan_listo", "agente": "tomas"}

    monkeypatch.setattr(pedidos, "_pedir", _pedir)
    pedidos.main(["plan", "12", "--texto", "1. Un filtro", "--consultados", "lucia"])
    assert pedidos.llamadas[0][0] == "PATCH"
    assert [clave for clave, _ in _avisos(pedidos.llamadas)] == ["sofia", "lucia", "tomas"]
    assert "dejaron de pensarlo: nadie (la oficina no contestó)." in capsys.readouterr().out


def test_los_consultados_se_escriben_con_tilde_o_sin_ella_y_con_coma_o_espacio(pedidos):
    assert pedidos._consultados("tomas,lucía, Valentina") == ["tomas", "lucia", "valentina"]
    assert pedidos._consultados("Tomás Sofía") == ["tomas", "sofia"]
    assert pedidos._consultados("") == []


def test_quienes_lo_pensaron_lee_el_renglon_como_la_tarjeta(pedidos):
    q = pedidos.quienes_lo_pensaron
    assert q(PLAN) == ["sofia", "tomas", "lucia"]
    # Con comillas, negrita, viñeta o comillas de código (frontend/lib/escuadron/pizarra.ts, LO_PENSARON).
    for renglon in ("**«Lo pensaron: Sofía, Tomás»**", "«Lo pensaron: Sofía, Tomás».", '"Lo pensaron: Sofía, Tomás"',
                    "“Lo pensaron: Sofía, Tomás”", "_Lo pensaron: Sofía, Tomás_", "- **Lo pensaron:** Sofía, Tomás",
                    "`Lo pensaron: Sofía, Tomás`", "LO PENSARON : Sofía, Tomás\r"):
        assert q("Paso 1\n" + renglon) == ["sofia", "tomas"], renglon
    # Vale el último renglón, sin repetir; una frase que lo menciona en el medio no es el renglón.
    assert q("Lo pensaron: Ramiro\nPaso 1\nLo pensaron: Tomás, Tomás (otra vez), Clara") == ["tomas", "clara"]
    assert q("Paso 1: lo pensaron: Sofía y Tomás") == []
    assert q("") == [] and q(None) == [] and q("Paso 1\nLo pensaron:") == []
