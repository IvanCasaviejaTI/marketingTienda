"""Pedirle cambios al Escuadrón también en Buscar precios (21/12/2026).

Era el único chat de un agente sin la herramienta (ayudantes.py decía «En Buscar precios no»). Ahora, como en los
demás (valentina_vip, valentina_competencia, valentina_listas_y_tienda):

- Quien puede pedir cambios (un admin o escuadron.pedir: agentes.puede_pedir_cambios) tiene, además de
  buscar_precios, pedir_cambio_al_escuadron; al usarla, el pedido queda en la pizarra a nombre de Valentina y con
  la pantalla /precios. Ve lo último de la conversación, para que un «sí, pedilo» sepa qué pedir.
- Quien no puede no tiene la herramienta: Valentina le dice qué permiso falta, sin mandarlo al mail, y si igual
  llegara un pedido no se anota.
- buscar_precios sigue andando igual.

Con el modelo simulado y sin base; la ruta, de punta a punta, con una base Postgres (TEST_DATABASE_URL). Los
nombres son inventados.
"""
import asyncio
import json
import os
from types import SimpleNamespace

import pytest

from app.services import agentes, escuadron_pizarra as ep, precios_ia

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")

PEDIR = agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]


def _cuenta(*permisos, uid=7, nombre="Carolina Prueba"):
    return SimpleNamespace(id=uid, full_name=nombre, email="carolina@ejemplo.test", permissions=list(permisos),
                           is_superuser=False, clave_fija=False, es_externo=False, empresa=None,
                           mundos=["tienda_inglesa"], is_active=True)


CAROLINA = _cuenta("ai.precios", "escuadron.pedir")
PEPE = _cuenta("ai.precios", uid=10, nombre="Pepe Comun")

ITEMS = [
    {"tienda": "Ta-Ta", "nombre": "Celular Samsung Galaxy A17 128GB", "precio": 9990.0, "moneda": "UYU"},
    {"tienda": "Ta-Ta", "nombre": "Funda para Galaxy A17", "precio": 490.0, "moneda": "UYU"},
]


class _Bloque(SimpleNamespace):
    pass


def _respuesta_ia(*bloques, parar="end_turn"):
    return SimpleNamespace(stop_reason=parar, usage=SimpleNamespace(input_tokens=80, output_tokens=15),
                           content=list(bloques))


def _texto(**json_de_respuesta):
    return _Bloque(type="text", text=json.dumps(json_de_respuesta, ensure_ascii=False))


def _pedir(**entrada):
    return _respuesta_ia(_Bloque(type="tool_use", id="t1", name=PEDIR, input=entrada), parar="tool_use")


class _ApiCaida(Exception):
    """Lo que tira el SDK cuando la API sigue sobrecargada después de sus reintentos."""


def _modelo(monkeypatch, *respuestas):
    """El modelo simulado: devuelve las respuestas en orden (si una es un error, lo tira) y guarda cada pedido
    que le hacen."""
    pedidos = []
    cola = list(respuestas)

    class Cliente:
        def __init__(self, *a, **k):
            self.messages = self

        async def create(self, **pedido):
            pedidos.append({**pedido, "messages": list(pedido["messages"])})
            siguiente = cola.pop(0)
            if isinstance(siguiente, BaseException):
                raise siguiente
            return siguiente

    async def sin_memoria(_db, _ambito):
        return ""

    monkeypatch.setattr(precios_ia.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(precios_ia.anthropic, "AsyncAnthropic", Cliente)
    monkeypatch.setattr(precios_ia.agentes, "memoria", sin_memoria)
    return pedidos


def _pizarra(monkeypatch):
    """La pizarra sin base: lo que se anota y a quién se avisa."""
    anotados, avisos = [], []

    async def anotar(db, lado, titulo, detalle="", quien=None, estado="anotado"):
        fila = SimpleNamespace(id=31, lado=lado, titulo=titulo, detalle=detalle, quien=quien, estado=estado)
        anotados.append(fila)
        return fila

    async def avisar(_db, mensaje, fila_id, salvo=None):
        avisos.append((mensaje, fila_id, salvo))

    monkeypatch.setattr(ep, "anotar", anotar)
    monkeypatch.setattr(ep, "_avisar_a_los_superadmin", avisar)
    return anotados, avisos


class _Base:
    async def flush(self):
        pass


def _nombres(herramientas):
    return [h["name"] for h in herramientas]


def _devuelto(pedido) -> str:
    """Lo que la herramienta le devolvió al modelo (el tool_result del último mensaje)."""
    return pedido["messages"][-1]["content"][0]["content"]


# ---------------------------------------------------------------------------
# Con el permiso, el pedido se anota
# ---------------------------------------------------------------------------

def test_con_el_permiso_el_pedido_queda_en_la_pizarra_a_nombre_de_valentina(monkeypatch):
    pedidos = _modelo(
        monkeypatch,
        _pedir(titulo="Filtro por marca en Buscar precios", que_pide="Poder filtrar los resultados por marca",
               por_que="Para comparar rápido"),
        _respuesta_ia(_texto(tipo="respuesta", incluir=None, excluir=None,
                             respuesta="Listo: quedó en la pizarra como pedido #31.")),
    )
    anotados, avisos = _pizarra(monkeypatch)
    anteriores = [
        {"rol": "persona", "texto": "¿Se puede filtrar por marca?"},
        {"rol": "tina", "texto": "Hoy no: ¿querés que se lo pida al Escuadrón?"},
    ]
    r = asyncio.run(precios_ia.responder_consulta("celular", ITEMS, "sí, pedilo", _Base(), CAROLINA.id,
                                                  usuario=CAROLINA, anteriores=anteriores))
    assert r["tipo"] == "respuesta" and r["mantener"] is None
    assert r["respuesta"] == "Listo: quedó en la pizarra como pedido #31."
    (fila,) = anotados
    assert (fila.agente, fila.pantalla, fila.pedido_por_id, fila.quien) == ("valentina", "/precios", CAROLINA.id,
                                                                           "Carolina Prueba")
    assert fila.titulo == "Filtro por marca en Buscar precios" and "Por qué: Para comparar rápido" in fila.detalle
    assert avisos == [("Carolina Prueba le pidió un cambio a Valentina: «Filtro por marca en Buscar precios». "
                       "El Escuadrón arma el plan.", 31, CAROLINA.id)]
    # Se le ofreció junto a buscar_precios, con lo que sabe de cómo se pide y lo último que hablaron.
    primero = pedidos[0]
    assert _nombres(primero["tools"]) == ["buscar_precios", PEDIR]
    assert agentes.INSTRUCCION_PUEDE_PEDIR in primero["system"]
    assert agentes.INSTRUCCION_NO_PUEDE_PEDIR not in primero["system"]
    prompt = primero["messages"][0]["content"]
    assert "- Vos: Hoy no: ¿querés que se lo pida al Escuadrón?" in prompt
    assert "- La persona: ¿Se puede filtrar por marca?" in prompt
    assert primero["max_tokens"] > 500  # lugar para escribir el pedido entero
    assert _devuelto(pedidos[1]).startswith(agentes.ANOTADO + "31")


def test_si_despues_de_anotarlo_no_contesta_el_json_igual_dice_que_quedo(monkeypatch):
    """El pedido ya está en la pizarra: «probá reformulándolo» la haría pedirlo de nuevo."""
    _modelo(monkeypatch, _pedir(titulo="Un filtro por marca", que_pide="Filtrar por marca"),
            _respuesta_ia(_Bloque(type="text", text="Listo, lo anoté: te llega el plan a la campanita.")))
    anotados, _ = _pizarra(monkeypatch)
    r = asyncio.run(precios_ia.responder_consulta("celular", ITEMS, "pedilo", _Base(), CAROLINA.id,
                                                  usuario=CAROLINA))
    assert len(anotados) == 1
    assert r == {"tipo": "respuesta", "mantener": None, "usage_items": r["usage_items"],
                 "respuesta": "Listo, lo anoté: te llega el plan a la campanita."}


def test_si_el_modelo_falla_despues_de_anotarlo_dice_que_quedo_y_no_tira_el_error(monkeypatch):
    """Revisión del 21/12/2026: si el error saliera, la ruta guardaría el pedido igual y mostraría «probá de nuevo»,
    y al repetir «sí, pedilo» quedaría anotado dos veces (con dos avisos a Ivan)."""
    pedidos = _modelo(monkeypatch, _pedir(titulo="Un filtro por marca", que_pide="Filtrar por marca"),
                      _ApiCaida("la API está sobrecargada"))
    anotados, avisos = _pizarra(monkeypatch)
    r = asyncio.run(precios_ia.responder_consulta("celular", ITEMS, "sí, pedilo", _Base(), CAROLINA.id,
                                                  usuario=CAROLINA))
    assert len(pedidos) == 2  # la segunda llamada es la que falló
    assert len(anotados) == 1 and len(avisos) == 1
    assert r["tipo"] == "respuesta" and r["mantener"] is None
    assert r["respuesta"].startswith(agentes.ANOTADO + "31: «Un filtro por marca»")
    assert len(r["usage_items"]) == 1


@pytest.mark.parametrize("usuario", [CAROLINA, PEPE], ids=["con-el-permiso", "sin-el-permiso"])
def test_si_el_modelo_falla_sin_haber_anotado_nada_el_error_sigue_saliendo(monkeypatch, usuario):
    """Sin pedido anotado no hay nada a medias: la ruta contesta el error como siempre (502)."""
    _modelo(monkeypatch, _ApiCaida("la API está sobrecargada"))
    anotados, _ = _pizarra(monkeypatch)
    with pytest.raises(_ApiCaida):
        asyncio.run(precios_ia.responder_consulta("celular", ITEMS, "¿cuál es el más barato?", _Base(),
                                                  usuario.id, usuario=usuario))
    assert anotados == []


def test_si_no_lo_anoto_por_el_permiso_y_despues_falla_el_error_sigue_saliendo(monkeypatch):
    """Un pedido que no se anotó (sin el permiso) no cuenta como anotado: el error sale igual."""
    _modelo(monkeypatch, _pedir(titulo="Un filtro por marca", que_pide="Filtrar por marca"),
            _ApiCaida("la API está sobrecargada"))
    anotados, avisos = _pizarra(monkeypatch)
    with pytest.raises(_ApiCaida):
        asyncio.run(precios_ia.responder_consulta("celular", ITEMS, "pedilo", _Base(), PEPE.id, usuario=PEPE))
    assert anotados == [] and avisos == []


# ---------------------------------------------------------------------------
# Sin el permiso, no se anota y no se menciona el mail
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("usuario", [PEPE, None], ids=["sin-el-permiso", "sin-usuario"])
def test_sin_el_permiso_no_se_anota_ni_se_lo_manda_al_mail(monkeypatch, usuario):
    pedidos = _modelo(
        monkeypatch,
        # Aunque llegara un pedido (no se le ofrece la herramienta), no se anota.
        _pedir(titulo="Un filtro por marca", que_pide="Filtrar por marca"),
        _respuesta_ia(_texto(tipo="respuesta", incluir=None, excluir=None, respuesta="Para eso hace falta el "
                             "permiso «Pedirle cambios al Escuadrón Lechuza».")),
    )
    anotados, avisos = _pizarra(monkeypatch)
    r = asyncio.run(precios_ia.responder_consulta(
        "celular", ITEMS, "quiero un filtro por marca", _Base(), 10, usuario=usuario,
        anteriores=[{"rol": "tina", "texto": "¿Querés que se lo pida?"}]))
    assert anotados == [] and avisos == []
    assert r["tipo"] == "respuesta"
    primero = pedidos[0]
    assert _nombres(primero["tools"]) == ["buscar_precios"]
    assert agentes.INSTRUCCION_NO_PUEDE_PEDIR in primero["system"]
    assert agentes.INSTRUCCION_PUEDE_PEDIR not in primero["system"]
    assert primero["max_tokens"] == 500
    # Lo que le dice al modelo: qué permiso falta, sin mandarlo al mail.
    prompt = primero["messages"][0]["content"]
    devuelto = _devuelto(pedidos[1])
    assert devuelto == ep.NO_PUEDE_PEDIR
    for texto in (agentes.INSTRUCCION_NO_PUEDE_PEDIR, devuelto, prompt):
        assert "mail" not in texto.lower() and "correo" not in texto.lower(), texto
    # Lo último de la conversación es solo para un «sí, pedilo»: acá no va.
    assert "Lo último que hablaron" not in prompt


# ---------------------------------------------------------------------------
# buscar_precios sigue andando igual
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("usuario", [PEPE, CAROLINA], ids=["sin-el-permiso", "con-el-permiso"])
def test_buscar_precios_sigue_andando_igual(monkeypatch, usuario):
    pedidos = _modelo(
        monkeypatch,
        _respuesta_ia(_Bloque(type="tool_use", id="t1", name="buscar_precios", input={"termino": "yerba"}),
                      parar="tool_use"),
        _respuesta_ia(_texto(tipo="respuesta", incluir=None, excluir=None, respuesta="En Fama está a $ 250.")),
    )
    anotados, _ = _pizarra(monkeypatch)
    buscadas = []

    async def buscar(termino, db=None, user_id=None, conversacion_id=None, tope=45.0):
        buscadas.append((termino, user_id, conversacion_id))
        return json.dumps({"resultados": [{"tienda": "Fama", "nombre": "Yerba 1kg", "precio": 250}]})

    monkeypatch.setattr(precios_ia, "buscar_precios_para_chat", buscar)
    r = asyncio.run(precios_ia.responder_consulta("celular", ITEMS, "¿y yerba en Fama?", None, usuario.id,
                                                  conversacion_id=12, usuario=usuario))
    assert buscadas == [("yerba", usuario.id, 12)] and anotados == []
    assert r["tipo"] == "respuesta" and r["respuesta"] == "En Fama está a $ 250."
    assert len(r["usage_items"]) == 2
    assert json.loads(_devuelto(pedidos[1]))["resultados"][0]["tienda"] == "Fama"
    assert pedidos[0]["tools"][0] is precios_ia._TOOLS_CONSULTA[0]


def test_filtrar_la_lista_sigue_igual(monkeypatch):
    filtro = _respuesta_ia(_texto(tipo="seleccion", incluir=["a17"], excluir=["funda"],
                                  respuesta="Te dejé solo los celulares A17."))
    _modelo(monkeypatch, filtro, filtro)  # una para cada uno

    async def afinar(termino, mensaje, candidatos, db=None, user_id=None):
        return [i for i, _ in candidatos], []

    monkeypatch.setattr(precios_ia, "_afinar_seleccion", afinar)
    for usuario in (PEPE, CAROLINA):
        r = asyncio.run(precios_ia.responder_consulta("celular", ITEMS, "dejame solo los A17", None, usuario.id,
                                                      usuario=usuario))
        assert (r["tipo"], r["mantener"], r["respuesta"]) == ("seleccion", [1], "Te dejé solo los celulares A17.")


# ---------------------------------------------------------------------------
# La ruta, de punta a punta (con base)
# ---------------------------------------------------------------------------

if URL:
    from sqlalchemy import select

    from app.models.pizarra_escuadron import PizarraEscuadron
    from test_tablero_agencia_api import Cliente, _persona, correr


@_con_base
def test_la_ruta_le_pasa_quien_escribe_y_el_pedido_queda_en_la_pizarra(monkeypatch):
    async def prueba(d):
        sole = await _persona(d, "Sole Precios", permisos=("ai.precios", "escuadron.pedir"))
        pepe = await _persona(d, "Pepe Precios", permisos=("ai.precios",))
        cuerpo = {"termino": "celular", "items": ITEMS, "mensaje": "pedile al Escuadrón un filtro por marca"}
        for quien in (sole, pepe):
            _modelo(monkeypatch, _pedir(titulo=f"Filtro por marca {quien.id}", que_pide="Filtrar por marca"),
                    _respuesta_ia(_texto(tipo="respuesta", incluir=None, excluir=None, respuesta="Listo.")))
            r = await Cliente(d.http, quien).post("/precios/ia/consultar", json=cuerpo)
            assert r.status_code == 200, r.text
            assert r.json()["respuesta"] == "Listo." and r.json()["conversacion_id"]
        async with d.Sesion() as s:
            filas = (await s.execute(select(PizarraEscuadron).where(
                PizarraEscuadron.pedido_por_id.in_((sole.id, pepe.id))))).scalars().all()
        assert [(f.pedido_por_id, f.agente, f.pantalla, f.titulo) for f in filas] == [
            (sole.id, "valentina", "/precios", f"Filtro por marca {sole.id}")]
    correr(prueba)


@_con_base
def test_la_ruta_si_el_modelo_falla_despues_de_anotarlo_contesta_que_quedo_y_queda_uno_solo(monkeypatch):
    """Revisión del 21/12/2026: antes la ruta hacía commit del pedido y devolvía 502; la persona repetía «sí,
    pedilo» y quedaba anotado dos veces. Ahora contesta que quedó anotado y la conversación guarda esa respuesta."""
    from app.models.soporte import ConversacionDePrecios
    from app.services.soporte_cadenas import ROL_PERSONA, ROL_VALENTINA

    async def prueba(d):
        sole = await _persona(d, "Sole Caida", permisos=("ai.precios", "escuadron.pedir"))
        _modelo(monkeypatch, _pedir(titulo=f"Filtro por marca {sole.id}", que_pide="Filtrar por marca"),
                _ApiCaida("la API está sobrecargada"))
        cuerpo = {"termino": "celular", "items": ITEMS, "mensaje": "sí, pedilo"}
        r = await Cliente(d.http, sole).post("/precios/ia/consultar", json=cuerpo)
        assert r.status_code == 200, r.text
        assert r.json()["respuesta"].startswith(agentes.ANOTADO)
        async with d.Sesion() as s:
            filas = (await s.execute(select(PizarraEscuadron).where(
                PizarraEscuadron.pedido_por_id == sole.id))).scalars().all()
            conv = await s.get(ConversacionDePrecios, r.json()["conversacion_id"])
        assert len(filas) == 1 and r.json()["respuesta"].startswith(f"{agentes.ANOTADO}{filas[0].id}:")
        assert [(m["rol"], m["texto"]) for m in conv.mensajes] == [
            (ROL_PERSONA, "sí, pedilo"), (ROL_VALENTINA, r.json()["respuesta"])]
    correr(prueba)
