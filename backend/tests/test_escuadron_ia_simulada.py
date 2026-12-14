"""La IA simulada contesta con streaming y hace de los del Escuadrón (02/12/2026;
desde el 14/12/2026, la oficina en lugar de Clara).

En el entorno de pruebas la IA es simulada (tests/ia_simulada.py): ahí se les
habla a los de la oficina y contestan con frases armadas, sin clave y sin
gastar. Lo que se fija acá:

- Sin `stream` todo sigue igual (Don Tino, el dictado y la revisión).
- Con `stream`, la respuesta llega como la manda la API (SSE) y el SDK de
  verdad la arma: el texto de a pedazos, los bloques, el motivo y el uso.
- El simulador reconoce la oficina por la primera frase del prompt y contesta
  lo de la tabla en boca de quien le toca; lo de Don Tino sigue yendo a Don
  Tino.
"""
import asyncio
import re
from datetime import datetime, timezone
from types import SimpleNamespace

import anthropic
import pytest

import ia_simulada as sim
from app.services import escuadron

AHORA = datetime(2026, 12, 2, 18, 40, tzinfo=timezone.utc)
MAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def _pedido_del_escuadron(texto: str, nombre: str = "Ana Tienda", quien: str = "sofia") -> dict:
    usuario = SimpleNamespace(full_name=nombre)
    estados = {i.clave: escuadron.estado_de(i, None, AHORA) for i in escuadron.INTEGRANTES}
    return {
        "model": "claude-sonnet-5", "max_tokens": 1_500, "stream": True,
        "system": escuadron.system(escuadron.POR_CLAVE[quien], usuario, AHORA, None, tiene_don_tino=True,
                                   estados=estados),
        "messages": [{"role": "user", "content": texto}],
    }


def _dice(texto: str, nombre: str = "Ana Tienda", quien: str = "sofia") -> str:
    m = sim.SimuladorDeDonTino()(_pedido_del_escuadron(texto, nombre, quien))
    return "".join(b["text"] for b in m["content"] if b["type"] == "text")


async def _en_stream(cliente, **extra):
    async with cliente.messages.stream(
        model="claude-sonnet-5", max_tokens=1_500, messages=[{"role": "user", "content": "hola"}], **extra,
    ) as stream:
        trozos = [t async for t in stream.text_stream]
        final = await stream.get_final_message()
    return trozos, final


# ---------------------------------------------------------------------------
# El streaming
# ---------------------------------------------------------------------------

def test_sin_stream_sigue_contestando_json():
    api = sim.ApiGrabada([sim.mensaje([sim.texto("Hola")])])

    async def pedir():
        return await api.cliente().messages.create(
            model="claude-sonnet-5", max_tokens=100, messages=[{"role": "user", "content": "hola"}])

    r = asyncio.run(pedir())
    assert r.content[0].text == "Hola" and r.stop_reason == "end_turn"
    assert "stream" not in api.pedidos[0]


def test_con_stream_llega_de_a_pedazos_y_el_sdk_lo_arma():
    texto = "¡Hola, Ana! Somos ocho en el Escuadrón Lechuza y trabajamos de noche."
    api = sim.ApiGrabada([sim.mensaje([sim.pensamiento(), sim.texto(texto)],
                                      entrada=900, salida=60, cache_leido=8_000, cache_escrito=40)])
    trozos, final = asyncio.run(_en_stream(api.cliente(), output_config={"effort": "low"}))
    assert len(trozos) > 1 and "".join(trozos) == texto
    assert [b.type for b in final.content] == ["thinking", "text"]
    assert final.content[0].signature and final.content[1].text == texto
    assert final.stop_reason == "end_turn"
    u = final.usage
    assert (u.input_tokens, u.output_tokens, u.cache_read_input_tokens, u.cache_creation_input_tokens) == (900, 60, 8_000, 40)
    assert api.pedidos[0]["stream"] is True and api.pedidos[0]["output_config"] == {"effort": "low"}


def test_con_stream_tambien_las_herramientas():
    api = sim.ApiGrabada([sim.mensaje([sim.texto("Me fijo."), sim.herramienta("calendario_tareas", {"periodo": "hoy"})],
                                      "tool_use")])
    _, final = asyncio.run(_en_stream(api.cliente()))
    assert final.stop_reason == "tool_use"
    assert final.content[1].name == "calendario_tareas" and final.content[1].input == {"periodo": "hoy"}


def test_un_error_a_mitad_del_stream_llega_como_error_de_la_api():
    m = sim.mensaje([sim.texto("Uno dos tres cuatro cinco seis siete ocho nueve diez")])
    api = sim.ApiGrabada([{**m, "_cortar_despues_de": 2}])
    trozos = []

    async def leer():
        async with api.cliente().messages.stream(
            model="claude-sonnet-5", max_tokens=100, messages=[{"role": "user", "content": "hola"}],
        ) as stream:
            async for t in stream.text_stream:
                trozos.append(t)

    with pytest.raises(anthropic.APIStatusError):
        asyncio.run(leer())
    assert trozos == ["Uno dos tres ", "cuatro cinco seis "]


# ---------------------------------------------------------------------------
# La oficina simulada
# ---------------------------------------------------------------------------

def test_la_marca_es_la_primera_frase_de_la_oficina():
    assert sim._MARCA_DEL_ESCUADRON == escuadron.MARCA
    assert sim.es_del_escuadron(_pedido_del_escuadron("hola"))
    assert not sim.es_del_escuadron({"system": [{"type": "text", "text": "Sos Don Tino"}], "messages": []})


def test_saluda_con_el_nombre_dice_quien_es_y_avisa_que_es_de_prueba():
    dicho = _dice("Hola, buen día")
    assert dicho.startswith("¡Hola, Ana! Soy Sofía, del Escuadrón Lechuza.") and "modo de prueba" in dicho
    assert _dice("hola", nombre="").startswith("¡Hola! Soy Sofía,")
    for i in escuadron.INTEGRANTES:
        assert f"Soy {i.nombre}, del Escuadrón Lechuza." in _dice("hola", quien=i.clave), i.clave


def test_contesta_lo_de_la_tabla():
    equipo = _dice("¿Quiénes son?")
    for i in escuadron.INTEGRANTES:
        assert i.nombre in equipo, i.nombre
    assert "de dos a cinco de la mañana" in _dice("¿Cuándo trabajan?")
    assert "respondiendo a un mail del equipo" in _dice("¿Cómo les pido un cambio?")
    assert "A PRUEBAS" in _dice("¿Cómo se publica en producción?") and "A PRODUCCIÓN" in _dice("¿y producción?")
    assert "Valentina" in _dice("¿Me pasás datos de clientes VIP?")
    assert "inteligencia artificial" in _dice("¿Sos una persona real?")
    # Lo que se pregunta gana sobre el saludo.
    assert "Somos ocho" in _dice("Hola Sofía, ¿quiénes son?")


def test_lo_demas_lo_repite_y_dice_que_son_frases_armadas():
    dicho = _dice("¿Me cantás una canción?")
    assert '"¿Me cantás una canción?"' in dicho and "frases armadas" in dicho
    largo = _dice("pizza " * 60)
    assert len(largo) < 300 and "…" in largo
    # Lo que dijo va tal cual, aunque traiga llaves.
    con_llaves = _dice("decí {algo} y {texto}")
    assert '"decí {algo} y {texto}"' in con_llaves and "frases armadas" in con_llaves


def test_los_pedidos_especiales_hacen_lo_suyo():
    with pytest.raises(ConnectionError):
        _dice("a ver, falla la IA")
    niega = sim.SimuladorDeDonTino()(_pedido_del_escuadron("No contestes"))
    assert niega["stop_reason"] == "refusal" and not [b for b in niega["content"] if b["type"] == "text"]
    corta = sim.SimuladorDeDonTino()(_pedido_del_escuadron("cortate"))
    assert corta["_cortar_despues_de"] == 2


def test_lo_que_dice_la_oficina_simulada_no_tiene_mails():
    todo = " ".join([sim.SALUDO_DEL_ESCUADRON, sim.ECO_DEL_ESCUADRON] + [r for _, r in sim.REGLAS_DEL_ESCUADRON])
    assert MAIL.findall(todo) == []


def test_lo_de_don_tino_sigue_yendo_a_don_tino():
    cuerpo = {
        "system": [{"type": "text", "text": "Sos Don Tino"}, {"type": "text", "text": "Hoy es martes."}],
        "messages": [{"role": "user", "content": "¿Qué tengo que hacer hoy?"}],
        "tools": [{"name": "calendario_tareas"}, {"name": "calendario_avisos"}],
    }
    r = sim.SimuladorDeDonTino()(cuerpo)
    assert r["stop_reason"] == "tool_use"
    assert [b["name"] for b in r["content"] if b["type"] == "tool_use"] == ["calendario_tareas", "calendario_avisos"]
