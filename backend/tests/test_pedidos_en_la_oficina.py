"""El chat de la oficina anota pedidos (Ivan, 21/12/2026: «tenés que tomar a estos 8 agentes del Escuadrón Lechuza
como si fueran un soporte técnico que se encarga de recibir todo cambio, todo pedido… Una vez que hablan con la gente,
cualquier agente, una Clara, lo que sea, y le piden un cambio…»).

El 20/12 una admin pidió cambios en el chat de la oficina y la mandaron a escribir un mail: ese chat no tenía la
herramienta. Ahora:

- A quien puede pedir cambios, el integrante con el que habla le ofrece pedir_cambio_al_escuadron (con la pantalla
  que toca); lo anota en la pizarra como pedido a ese integrante y la respuesta sigue con lo que pasó.
- Un pedido por respuesta: si vuelve a pedirlo, se le dice que ya está.
- A quien no puede, no se le ofrece; si igual llegara a pedirlo, no se anota y lo que vuelve no menciona el mail.
- Si la API rechaza la búsqueda web, se repite sin ella y la herramienta de los pedidos queda.

Sin base y con la API simulada (tests/ia_simulada.py); el circuito con la base, en test_permiso_pedir.py.
"""
import json
from types import SimpleNamespace

from app.services import agentes, escuadron
from app.services import escuadron_pizarra as ep
from test_escuadron import ANA, _app, _cliente_con_manejador, _dicho, _eventos, _usuario

CLARA = "/escuadron/clara/hablar"
PEDIDO = {"mensaje": "Quiero un filtro por marca en Cenefas", "historial": []}
# Entra a la oficina y puede pedir cambios (admin no es: tiene el permiso).
EMI = _usuario("calendario.view", "escuadron.oficina", "escuadron.pedir", uid=30, nombre="Emi Pide")
QUE_PIDE = {"titulo": "Un filtro por marca", "que_pide": "Filtrar las cenefas por marca", "pantalla": "Cenefas"}


def _pizarra_de_mentira(monkeypatch):
    """La sesión propia de la oficina y escuadron_pizarra.pedir_cambio, de mentira: anota con qué se lo llamó.
    La regla de quién puede la mira igual (como la de verdad)."""
    anotados = []
    commits = []

    class Sesion:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def commit(self):
            commits.append(True)

    async def pedir(_db, agente, usuario, titulo, que_pide, por_que="", pantalla=None):
        if not ep.puede_pedir_cambios(usuario):
            raise PermissionError(ep.NO_PUEDE_PEDIR)
        anotados.append({"agente": agente, "quien": usuario.id, "titulo": titulo, "pantalla": pantalla})
        return SimpleNamespace(id=40 + len(anotados), titulo=titulo)

    monkeypatch.setattr(escuadron, "_abrir_sesion", Sesion)
    monkeypatch.setattr(ep, "pedir_cambio", pedir)
    return anotados, commits


def _resultados(pedido: dict) -> list[dict]:
    """Los tool_result que viajaron en el último mensaje de un pedido a la API."""
    ultimo = pedido["messages"][-1]
    return [b for b in ultimo["content"] if isinstance(ultimo["content"], list) and b.get("type") == "tool_result"]


def test_a_quien_puede_pedir_la_oficina_le_ofrece_la_herramienta_y_lo_anota(monkeypatch):
    import ia_simulada as sim

    anotados, commits = _pizarra_de_mentira(monkeypatch)
    api = sim.ApiGrabada([
        sim.mensaje([sim.texto("Dale, se lo paso al Escuadrón."), sim.herramienta("pedir_cambio_al_escuadron", QUE_PIDE)],
                    "tool_use"),
        sim.mensaje([sim.texto("Listo: quedó como pedido #41.")]),
    ])
    app = _app(EMI, monkeypatch, api)
    r = app.cliente.post(CLARA, json=PEDIDO)
    assert r.status_code == 200, r.text
    eventos = _eventos(r)
    # Lo que dijo antes y después de anotarlo, en dos párrafos.
    assert _dicho(eventos) == "Dale, se lo paso al Escuadrón.\n\nListo: quedó como pedido #41."
    assert eventos[-1]["tipo"] == "fin" and eventos[-1]["motivo"] == "end_turn" and eventos[-1]["cortada"] is False
    # Se anotó una vez, como pedido a Clara (con quien habla), con la pantalla que toca, y se guardó.
    assert anotados == [{"agente": "clara", "quien": EMI.id, "titulo": "Un filtro por marca", "pantalla": "Cenefas"}]
    assert commits == [True]
    primero, segundo = api.pedidos
    # Le ofreció la búsqueda y la herramienta de los pedidos (la de la oficina, con la pantalla).
    assert [t["name"] for t in primero["tools"]] == ["web_search", "pedir_cambio_al_escuadron"]
    assert "pantalla" in primero["tools"][1]["input_schema"]["properties"]
    # Y sabe que acá se anota, sin mandarla al mail.
    contexto = primero["system"][1]["text"]
    assert agentes.INSTRUCCION_PUEDE_PEDIR in contexto and escuadron.EN_LA_OFICINA_SE_ANOTA in contexto
    # La segunda vuelta lleva lo que pasó.
    (resultado,) = _resultados(segundo)
    assert resultado["content"].startswith(agentes.ANOTADO + "41")
    assert segundo["messages"][-2]["role"] == "assistant"


def test_sin_pantalla_queda_la_oficina(monkeypatch):
    import ia_simulada as sim

    anotados, _ = _pizarra_de_mentira(monkeypatch)
    api = sim.ApiGrabada([
        sim.mensaje([sim.herramienta("pedir_cambio_al_escuadron", {"titulo": "Otra cosa", "que_pide": "Algo"})],
                    "tool_use"),
        sim.mensaje([sim.texto("Anotado.")]),
    ])
    app = _app(EMI, monkeypatch, api)
    assert _dicho(_eventos(app.cliente.post(CLARA, json=PEDIDO))) == "Anotado."
    assert anotados[0]["pantalla"] == escuadron.PANTALLA_DE_LA_OFICINA


def test_un_pedido_por_respuesta(monkeypatch):
    import ia_simulada as sim

    anotados, _ = _pizarra_de_mentira(monkeypatch)
    api = sim.ApiGrabada([
        sim.mensaje([sim.herramienta("pedir_cambio_al_escuadron", QUE_PIDE)], "tool_use"),
        sim.mensaje([sim.herramienta("pedir_cambio_al_escuadron", QUE_PIDE)], "tool_use"),
        sim.mensaje([sim.texto("Quedó anotado una vez.")]),
    ])
    app = _app(EMI, monkeypatch, api)
    assert _dicho(_eventos(app.cliente.post(CLARA, json=PEDIDO))) == "Quedó anotado una vez."
    assert len(anotados) == 1
    (resultado,) = _resultados(api.pedidos[2])
    assert resultado["content"] == escuadron.YA_ANOTADO


def test_no_se_anota_mas_alla_del_tope_de_vueltas(monkeypatch):
    import ia_simulada as sim

    anotados, _ = _pizarra_de_mentira(monkeypatch)
    pide = [sim.mensaje([sim.herramienta("pedir_cambio_al_escuadron", QUE_PIDE)], "tool_use")
            for _ in range(escuadron.MAX_VUELTAS_CON_PEDIDO + 1)]
    api = sim.ApiGrabada(pide)
    app = _app(EMI, monkeypatch, api)
    eventos = _eventos(app.cliente.post(CLARA, json=PEDIDO))
    assert len(api.pedidos) == escuadron.MAX_VUELTAS_CON_PEDIDO + 1 and len(anotados) == 1
    assert eventos[-1]["motivo"] == "tool_use" and eventos[-1]["cortada"] is True


def test_a_quien_no_puede_no_se_le_ofrece_ni_se_anota_ni_se_lo_manda_al_mail(monkeypatch):
    import ia_simulada as sim

    anotados, _ = _pizarra_de_mentira(monkeypatch)
    # ANA entra a la oficina y no tiene el permiso de pedir.
    assert not ep.puede_pedir_cambios(ANA)
    api = sim.ApiGrabada([
        # Si igual la pidiera (no se le ofreció), no se anota.
        sim.mensaje([sim.herramienta("pedir_cambio_al_escuadron", QUE_PIDE)], "tool_use"),
        sim.mensaje([sim.texto("Para eso hace falta un permiso.")]),
    ])
    app = _app(ANA, monkeypatch, api)
    assert _dicho(_eventos(app.cliente.post(CLARA, json=PEDIDO))) == "Para eso hace falta un permiso."
    assert anotados == []
    primero, segundo = api.pedidos
    assert [t["name"] for t in primero["tools"]] == ["web_search"]
    contexto = primero["system"][1]["text"]
    assert agentes.INSTRUCCION_NO_PUEDE_PEDIR in contexto and escuadron.EN_LA_OFICINA_SE_ANOTA not in contexto
    (resultado,) = _resultados(segundo)
    assert resultado["content"] == ep.NO_PUEDE_PEDIR
    for texto in (resultado["content"], agentes.INSTRUCCION_NO_PUEDE_PEDIR):
        assert "mail" not in texto.lower() and "correo" not in texto.lower()


def test_una_externa_o_una_cuenta_de_agente_no_piden_en_la_oficina():
    agencia = _usuario("calendario.view", "escuadron.oficina", "escuadron.pedir", uid=31, nombre="Agencia",
                       externo=True)
    cuenta_de_agente = SimpleNamespace(**{**vars(_usuario("escuadron.contar", "escuadron.oficina", "escuadron.pedir",
                                                          uid=32, nombre="Valentina")), "clave_fija": True})
    for quien in (agencia, cuenta_de_agente):
        assert escuadron.herramientas_de_cambios(quien) == []
        assert not ep.puede_pedir_cambios(quien)


def test_si_falla_la_plataforma_lo_dice_y_sigue(monkeypatch):
    import ia_simulada as sim

    class SesionRota:
        async def __aenter__(self):
            raise RuntimeError("sin base")

        async def __aexit__(self, *_):
            return False

    monkeypatch.setattr(escuadron, "_abrir_sesion", SesionRota)
    api = sim.ApiGrabada([
        sim.mensaje([sim.herramienta("pedir_cambio_al_escuadron", QUE_PIDE)], "tool_use"),
        sim.mensaje([sim.texto("No pude anotarlo: probá en un rato.")]),
    ])
    app = _app(EMI, monkeypatch, api)
    assert _dicho(_eventos(app.cliente.post(CLARA, json=PEDIDO))) == "No pude anotarlo: probá en un rato."
    (resultado,) = _resultados(api.pedidos[1])
    assert resultado["content"] == escuadron.NO_SE_PUDO_ANOTAR


def test_si_la_api_rechaza_la_busqueda_la_herramienta_de_los_pedidos_queda(monkeypatch):
    import httpx
    import ia_simulada as sim

    pedidos = []

    async def manejar(request):
        cuerpo = json.loads(request.content)
        pedidos.append(cuerpo)
        if any(t.get("name") == "web_search" for t in cuerpo.get("tools") or []):
            return httpx.Response(400, json={"type": "error", "error": {
                "type": "invalid_request_error", "message": "web search is not enabled"}})
        return httpx.Response(200, content=sim.flujo(sim.mensaje([sim.texto("Sin buscar.")])),
                              headers={"content-type": "text/event-stream"})

    class Rechaza:
        def cliente(self):
            return _cliente_con_manejador(manejar)

    app = _app(EMI, monkeypatch, Rechaza())
    assert _dicho(_eventos(app.cliente.post(CLARA, json=PEDIDO))) == "Sin buscar."
    assert [[t["name"] for t in p.get("tools") or []] for p in pedidos] == [
        ["web_search", "pedir_cambio_al_escuadron"], ["pedir_cambio_al_escuadron"]]
    # El contexto sin la búsqueda sigue diciendo cómo se anota.
    assert escuadron.EN_LA_OFICINA_SE_ANOTA in pedidos[1]["system"][1]["text"]
    assert "Ahora no podés buscar en internet" in pedidos[1]["system"][1]["text"]
