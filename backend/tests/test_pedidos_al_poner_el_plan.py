"""Al poner el plan, los que lo pensaron dejan de estar «Pensando el pedido #N» (la revisión del 21/12/2026).

Antes `pedidos.py plan` solo liberaba a Sofía: Tomás, Lucía y el agente al que se lo pidieron seguían en la oficina
«Pensando el pedido #N» hasta 30 minutos después de que el plan ya estaba. Ahora `plan` recibe `--consultados
tomas,lucia,…` y libera a Sofía (que deja el plan en su escritorio), a esos, a los que nombra el renglón «Lo
pensaron» del plan y al agente al que se lo pidieron (skill pedidos-de-cambios, paso 2). A los que no son Sofía,
solo si siguen «Pensando el pedido #N» de ese N (PUT /escuadron/estado con `si_hace`): reescribir el plan de un
pedido ya pensado (skill correo-del-equipo) no saca a nadie de otro pedido, y «clara» entre paréntesis no es Clara.

Con la plataforma falsa (se reemplaza `_pedir`): sin red y sin base. La oficina falsa decide con la misma regla que
la plataforma (escuadron.sigue_haciendo).
"""
from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import escuadron

RAIZ = Path(__file__).resolve().parents[2]
PEDIDOS = RAIZ / ".claude" / "skills" / "pedidos-de-cambios" / "scripts" / "pedidos.py"
AHORA = datetime(2026, 12, 21, 14, 0, tzinfo=timezone.utc)


@pytest.fixture()
def pedidos(monkeypatch):
    spec = importlib.util.spec_from_file_location("pedidos_al_poner_el_plan", PEDIDOS)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    llamadas: list[tuple[str, str, dict | None]] = []
    modulo.llamadas = llamadas
    modulo.respuesta_del_pedido = {"id": 12, "estado": "plan_listo", "agente": "valentina"}
    # Lo que muestra la oficina de cada uno (como EscuadronEstado): lo cambia cada PUT que la plataforma acepta.
    modulo.oficina = {}

    def _pedir(metodo, ruta, cuerpo=None, timeout=120):
        llamadas.append((metodo, ruta, cuerpo))
        if metodo == "PATCH":
            return dict(modulo.respuesta_del_pedido)
        if metodo == "PUT":
            clave = ruta.rsplit("/", 1)[-1]
            si_hace = cuerpo.get("si_hace")
            if si_hace is not None and not escuadron.sigue_haciendo(modulo.oficina.get(clave), si_hace, AHORA):
                raise SystemExit(f"La plataforma respondió 409 en {ruta}: Ahora no está haciendo eso")
            modulo.oficina[clave] = _fila(cuerpo["estado"], cuerpo["que_hace"], cuerpo["minutos"])
        return {}

    monkeypatch.setattr(modulo, "_pedir", _pedir)
    monkeypatch.setattr(modulo, "_entrar", lambda: None)
    return modulo


def _fila(estado, que_hace, minutos=30):
    return SimpleNamespace(estado=estado, que_hace=que_hace, hasta=AHORA + timedelta(minutes=minutos))


def _pensando(pedidos, n, *claves):
    """Como los cuenta la rutina antes de lanzarlos (skill pedidos-de-cambios, paso 2)."""
    for clave in claves:
        pedidos.oficina[clave] = _fila("trabajando", f"Pensando el pedido #{n}")


def _avisos(llamadas):
    """A quién se le contó qué en la oficina, en orden: (clave, cuerpo)."""
    return [(ruta.rsplit("/", 1)[-1], cuerpo) for metodo, ruta, cuerpo in llamadas if metodo == "PUT"]


def _que_hace(pedidos, clave):
    fila = pedidos.oficina.get(clave)
    return (fila.estado, fila.que_hace) if fila is not None else None


PLAN = ("Lo que entendimos: un filtro por marca.\n\nQué se va a hacer:\n- Un filtro\n\n"
        "Lo pensaron: Sofía (qué necesita), Tomás (técnico y riesgos), Lucía (cómo se ve)")
SOLO_SI = {"si_hace": "Pensando el pedido #12"}


def test_al_poner_el_plan_dejan_de_pensarlo_todos_los_consultados(pedidos, tmp_path, capsys):
    _pensando(pedidos, 12, "sofia", "tomas", "lucia", "ramiro", "valentina")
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
        # Sin tocar lo que dejaron hoy, y solo si siguen pensando este pedido.
        assert cuerpo == {"estado": "descansando", "que_hace": "", "minutos": 1, **SOLO_SI}
    for clave in ("sofia", "tomas", "lucia", "ramiro", "valentina"):
        assert _que_hace(pedidos, clave) == ("descansando", ""), clave
    salida = capsys.readouterr().out
    assert "Plan puesto en el pedido 12" in salida
    assert "dejaron de pensarlo: sofia, tomas, lucia, ramiro, valentina." in salida


def test_lo_que_avisan_al_pensar_es_lo_que_el_plan_saca():
    """El skill les cuenta «Pensando el pedido #N» (a veces con el título después) y el plan saca justo eso."""
    spec = importlib.util.spec_from_file_location("pedidos_pensando", PEDIDOS)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    assert modulo.pensando(12) == "Pensando el pedido #12"
    for que_hace in ("Pensando el pedido #12", "Pensando el pedido #12: un filtro por marca", "pensando el pedido #12."):
        assert escuadron.sigue_haciendo(_fila("trabajando", que_hace), modulo.pensando(12), AHORA), que_hace
    for que_hace in ("Pensando el pedido #123", "Pensando el pedido #1", "Construyendo el pedido #12", ""):
        assert not escuadron.sigue_haciendo(_fila("trabajando", que_hace), modulo.pensando(12), AHORA), que_hace


def test_reescribir_el_plan_no_saca_a_nadie_de_otro_pedido(pedidos, capsys):
    """El caso de la revisión: Tomás piensa el #8 cuando el correo reescribe el plan del #5 con la elección de quien
    lo pidió (skill correo-del-equipo). El plan del #5 nombra a Tomás, pero en la oficina él sigue con el #8."""
    pedidos.oficina["tomas"] = _fila("trabajando", "Pensando el pedido #8: un aviso por mail")
    pedidos.oficina["bruno"] = _fila("trabajando", "Construyendo el pedido #3", 150)
    pedidos.respuesta_del_pedido = {"id": 5, "estado": "plan_listo", "agente": "bruno"}
    plan = "Con tu elección: en la 3, la B.\n\n1. Un filtro\n\nLo pensaron: Sofía (qué necesita), Tomás (técnico)"
    pedidos.main(["plan", "5", "--texto", plan])
    avisos = _avisos(pedidos.llamadas)
    assert [clave for clave, _ in avisos] == ["sofia", "tomas", "bruno"]
    assert all(cuerpo["si_hace"] == "Pensando el pedido #5" for _, cuerpo in avisos[1:])
    assert _que_hace(pedidos, "tomas") == ("trabajando", "Pensando el pedido #8: un aviso por mail")
    assert _que_hace(pedidos, "bruno") == ("trabajando", "Construyendo el pedido #3")
    assert "dejaron de pensarlo: sofia." in capsys.readouterr().out


def test_el_que_ya_termino_de_pensarlo_no_se_toca(pedidos, capsys):
    """Si lo que avisó ya venció (pensó más de 30 minutos), la oficina ya no lo muestra pensando: no hace falta."""
    pedidos.oficina["tomas"] = SimpleNamespace(estado="trabajando", que_hace="Pensando el pedido #12",
                                               hasta=AHORA - timedelta(minutes=1))
    _pensando(pedidos, 12, "valentina")
    pedidos.main(["plan", "12", "--texto", "1. Un filtro", "--consultados", "tomas"])
    assert "dejaron de pensarlo: sofia, valentina." in capsys.readouterr().out


def test_clara_entre_parentesis_no_es_clara(pedidos, capsys):
    """El caso de la revisión: «clara» es un adjetivo y «tomás» un verbo. Clara, que no lo pensó, sigue con lo suyo
    aunque se cuele un nombre: la plataforma solo saca a quien piensa este pedido."""
    q = pedidos.quienes_lo_pensaron
    plan = "Paso 1\nLo pensaron: Sofía (qué necesita), Lucía (que la tabla quede clara), Tomás (técnico)"
    assert q(plan) == ["sofia", "lucia", "tomas"]
    assert q("Paso 1\nLo pensaron: Lucía (si tomás el filtro, que quede clara la tabla), Ramiro") == ["lucia", "ramiro"]
    # Un paréntesis sin cerrar tampoco cuenta.
    assert q("Paso 1\nLo pensaron: Sofía (producto, Clara") == ["sofia"]
    # Con «y» o punto y coma, cada uno.
    assert q("Paso 1\nLo pensaron: Sofía, Tomás y Lucía") == ["sofia", "tomas", "lucia"]
    assert q("Paso 1\nLo pensaron: Sofía: producto; Tomás: técnico") == ["sofia", "tomas"]
    pedidos.oficina["clara"] = _fila("atento", "Contestando el hilo de campañas", 60)
    _pensando(pedidos, 12, "lucia", "tomas")
    pedidos.respuesta_del_pedido = {"id": 12, "estado": "plan_listo", "agente": "lucia"}
    pedidos.main(["plan", "12", "--texto", plan])
    assert [clave for clave, _ in _avisos(pedidos.llamadas)] == ["sofia", "lucia", "tomas"]
    assert _que_hace(pedidos, "clara") == ("atento", "Contestando el hilo de campañas")
    assert "dejaron de pensarlo: sofia, lucia, tomas." in capsys.readouterr().out


def test_sin_consultados_alcanza_el_renglon_lo_pensaron_y_el_agente_del_pedido(pedidos):
    """Si la rutina se olvida de --consultados, el renglón «Lo pensaron» (aunque venga entre comillas y en negrita,
    como lo mostraba el skill) y el agente al que se lo pidieron igual los liberan."""
    _pensando(pedidos, 7, "sofia", "tomas", "bruno", "lucia")
    plan = "Qué se va a hacer:\n- Un filtro\n\n**«Lo pensaron: Sofía (producto), Tomás (técnico), Bruno (cómo)»**"
    pedidos.respuesta_del_pedido = {"id": 7, "estado": "plan_listo", "agente": "lucia"}
    pedidos.main(["plan", "7", "--texto", plan])
    assert [clave for clave, _ in _avisos(pedidos.llamadas)] == ["sofia", "tomas", "bruno", "lucia"]
    assert all(_que_hace(pedidos, c) == ("descansando", "") for c in ("sofia", "tomas", "bruno", "lucia"))


def test_sin_nada_libera_a_sofia_como_antes(pedidos, capsys):
    """Sofía deja el plan en su escritorio aunque nadie la haya contado pensándolo."""
    pedidos.respuesta_del_pedido = {"id": 3, "estado": "plan_listo", "agente": None}
    pedidos.main(["plan", "3", "--texto", "1. Un filtro"])
    avisos = _avisos(pedidos.llamadas)
    assert [clave for clave, _ in avisos] == ["sofia"] and avisos[0][1]["entrega"] == "El plan del pedido #3"
    assert "si_hace" not in avisos[0][1]
    assert "dejaron de pensarlo: sofia." in capsys.readouterr().out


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
