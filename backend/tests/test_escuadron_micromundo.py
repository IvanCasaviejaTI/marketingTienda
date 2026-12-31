"""El micromundo del Escuadrón Lechuza (14/12/2026).

Ivan: «me encantaría lograr de esto un micromundo… que ellos sientan que
tienen vida, que puedan tener su… hora de descanso para poder almorzar algo…
de 1 de la tarde a 2 de la tarde». Y de la biblioteca: «que fuese como una
sección de archivo… se guardan los PR… los correos… los cambios».

Lo que se fija acá, sin base y sin red (las que necesitan Postgres están en
test_escuadron_archivo_db.py):

- el almuerzo, de 13 a 14 en Montevideo, en la oficina y en la charla;
- lo que entrega cada uno (se ve solo ese día), el cartel (tres días; una
  entrega nueva lo saca) y que el enlace sea una ruta de la plataforma;
- la noche: el marcador público del cuaderno (latido viejo, termino, quien y
  haciendo), cuándo se lee y que lo que avisa un agente le gana;
- lo que el servidor cuenta por Valentina (las campañas de las 7:30 y los
  precios de los lunes), y los scripts de sus rutinas;
- la biblioteca: qué PR son del Escuadrón, de quién es cada cosa, el índice
  de informes, las copias de los mails (nunca Clientes VIP), quién ve los
  mails, cómo se pone al día y la migración 0113.
"""
import asyncio
import importlib.util
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import escuadron, escuadron_archivo as ea
from app.services.calendario_consultas import URUGUAY

from test_escuadron import AGENTE, AHORA, ANA, JEFA, SOFIA, VALENTINA, _app, _oficina, _usuario  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
# Las funciones de verdad (el conftest las cambia por unas sin red en cada prueba).
PONERSE_AL_DIA = ea.ponerse_al_dia
NOCHE_DE_HOY = escuadron.noche_de_hoy


def uy(dia, hora, minuto=0):
    """Una hora de Montevideo (UTC-3) de diciembre de 2026."""
    return datetime(2026, 12, dia, hora, minuto, tzinfo=URUGUAY)


def _fila(**campos):
    base = {"estado": "trabajando", "que_hace": "Algo", "desde": AHORA, "hasta": AHORA + timedelta(hours=1),
            "entrega": "", "entrega_enlace": "", "entrega_en": None, "alerta": "", "alerta_en": None}
    return SimpleNamespace(**{**base, **campos})


# ---------------------------------------------------------------------------
# El almuerzo
# ---------------------------------------------------------------------------

def test_almuerzan_de_13_a_14_en_montevideo():
    assert not escuadron.es_almuerzo(uy(14, 12, 59))
    assert escuadron.es_almuerzo(uy(14, 13, 0)) and escuadron.es_almuerzo(uy(14, 13, 59))
    assert not escuadron.es_almuerzo(uy(14, 14, 0))
    # En UTC son las 16: lo que cuenta es la hora de Montevideo.
    assert escuadron.es_almuerzo(datetime(2026, 12, 14, 16, 30, tzinfo=timezone.utc))
    assert escuadron.es_almuerzo(uy(19, 13, 30))  # también el sábado


def test_en_el_almuerzo_la_charla_lo_sabe_y_la_oficina_tambien(monkeypatch):
    estados = {i.clave: escuadron.estado_de(i, None, uy(14, 13, 20)) for i in escuadron.INTEGRANTES}
    texto = escuadron.contexto(SOFIA, ANA, uy(14, 13, 20), None, True, estados)
    assert "Es la hora del almuerzo (de 13 a 14" in texto and "Contestá igual" in texto
    assert "almuerzo" not in escuadron.contexto(SOFIA, ANA, AHORA, None, True, estados)
    assert _oficina(_app(ANA, monkeypatch, ahora=uy(14, 13, 20)))["almuerzo"] is True
    for p in escuadron.SYSTEM_PROMPTS.values():
        assert "Almuerzan de 13 a 14 (hora de Montevideo)" in p
        assert "La biblioteca de la oficina es el archivo del Escuadrón" in p


def test_el_fin_de_semana_almuerzan_sin_correo():
    """Ramiro y Lucía (23/12/2026): el almuerzo es todos los días, pero el correo solo de lunes a viernes:
    el sábado a las 13:30 la charla no dice que el correo se sigue leyendo."""
    lunes = {i.clave: escuadron.estado_de(i, None, uy(14, 13, 30)) for i in escuadron.INTEGRANTES}
    assert "el correo se sigue leyendo" in escuadron.contexto(SOFIA, ANA, uy(14, 13, 30), None, True, lunes)
    sabado = {i.clave: escuadron.estado_de(i, None, uy(26, 13, 30)) for i in escuadron.INTEGRANTES}
    texto = escuadron.contexto(SOFIA, ANA, uy(26, 13, 30), None, True, sabado)
    assert "Es la hora del almuerzo (de 13 a 14" in texto and "Contestá igual" in texto
    assert "el correo se sigue leyendo" not in texto
    assert all(e.estado == "descansando" for e in sabado.values())


# ---------------------------------------------------------------------------
# Lo que entregan y el cartel
# ---------------------------------------------------------------------------

def test_la_entrega_se_ve_solo_el_mismo_dia_de_montevideo():
    a_la_manana = uy(14, 8, 5)
    fila = _fila(entrega="Mandé las campañas a marketing", entrega_enlace="", entrega_en=a_la_manana)
    assert escuadron.entrega_de(fila, uy(14, 23, 59)) == {
        "titulo": "Mandé las campañas a marketing", "enlace": "", "en": a_la_manana.isoformat()}
    # A las 0 de Montevideo (las 3 en UTC) ya es otro día.
    assert escuadron.entrega_de(fila, uy(15, 0, 1)) is None
    assert escuadron.entrega_de(_fila(entrega="", entrega_en=a_la_manana), a_la_manana) is None
    assert escuadron.entrega_de(None, a_la_manana) is None
    # Una de ayer a la noche (en Montevideo) no es de hoy aunque en UTC sí.
    ayer = uy(13, 22, 0)
    assert escuadron.entrega_de(_fila(entrega="x", entrega_en=ayer), uy(14, 1, 0)) is None


def test_el_cartel_dura_tres_dias():
    cuando = uy(14, 7, 50)
    fila = _fila(alerta="No se pudo leer: Ta-Ta", alerta_en=cuando)
    assert escuadron.alerta_de(fila, uy(16, 7, 0)) == {"texto": "No se pudo leer: Ta-Ta", "en": cuando.isoformat()}
    assert escuadron.alerta_de(fila, uy(17, 7, 51)) is None
    assert escuadron.alerta_de(_fila(), cuando) is None
    # Viajan con el estado, avisado o no.
    e = escuadron.estado_de(VALENTINA, _fila(estado="jugando", alerta="x", alerta_en=cuando), uy(14, 22))
    assert (e.estado, e.alerta["texto"]) == ("descansando", "x")


def test_de_dia_estan_pendientes_del_correo():
    """Ivan (15/12/2026): «aparecen como descansando cuando en realidad el Escuadrón en este horario
    debería estar pendiente de los correos». El correo de día lo lee de lunes a viernes cada hora de 8
    a 18, también a las 13: de 8 a 19 están atentos (los ocho), aunque al mediodía almuercen."""
    for hora, minuto in ((8, 0), (10, 30), (12, 59), (14, 0), (18, 45)):   # el lunes 14/12
        for quien in (SOFIA, VALENTINA):
            e = escuadron.estado_de(quien, None, uy(14, hora, minuto))
            assert (e.estado, e.que_hace) == ("atento", escuadron.ATENTOS_AL_CORREO), (quien.clave, hora, minuto)
    # En el almuerzo (de 13 a 14) almuerzan, pero el correo se sigue leyendo: están atentos.
    for minuto in (0, 30, 59):
        for quien in (SOFIA, VALENTINA):
            e = escuadron.estado_de(quien, None, uy(14, 13, minuto))
            assert (e.estado, e.que_hace) == ("atento", escuadron.ATENTOS_AL_CORREO), (quien.clave, minuto)
        assert escuadron.es_almuerzo(uy(14, 13, minuto))
    # Antes, después y el fin de semana (también el almuerzo del sábado), descansan.
    for dia, hora in ((14, 7), (14, 19), (14, 22), (19, 10), (19, 13), (20, 15)):   # 19 y 20: sábado y domingo
        assert escuadron.estado_de(SOFIA, None, uy(dia, hora, 30)).estado == "descansando", (dia, hora)
    # Lo que avisa gana: si Valentina está armando algo, está trabajando.
    e = escuadron.estado_de(VALENTINA, _fila(estado="trabajando", que_hace="Armando las campañas", desde=uy(14, 9),
                                             hasta=uy(14, 11)), uy(14, 10))
    assert e.estado == "trabajando"
    # Con el marcador de la noche leído (de 1 a 10): si la noche terminó, a las 9 están atentos al correo;
    # si sigue (una noche larga), siguen trabajando.
    assert escuadron.estado_de(SOFIA, None, uy(14, 9), noche=escuadron.Noche(trabajando=False)).estado == "atento"
    assert escuadron.estado_de(SOFIA, None, uy(14, 9), noche=escuadron.Noche(trabajando=True)).estado == "trabajando"
    assert escuadron.estado_de(SOFIA, None, uy(14, 6), noche=escuadron.Noche(trabajando=False)).estado == "descansando"
    assert escuadron.es_hora_del_correo(uy(15, 11)) and escuadron.es_hora_del_correo(uy(15, 13, 30))
    assert not escuadron.es_hora_del_correo(uy(14, 19, 0)) and not escuadron.es_hora_del_correo(uy(14, 7, 59))


@pytest.mark.parametrize("enlace", ["/clientes-vip", "/precios?cadena=tata", "/escuadron#archivo", ""])
def test_el_enlace_es_una_ruta_de_la_plataforma(enlace):
    assert escuadron.enlace_valido(enlace) == enlace
    assert escuadron.enlace_valido(f"  {enlace}  ") == enlace


@pytest.mark.parametrize("enlace", [
    "https://otro.sitio/x", "//otro.sitio/x", "javascript:alert(1)", "clientes-vip", "/a b", "/\\otro",
    "/" + "x" * 300, "/<script>",
])
def test_un_link_de_afuera_no_se_acepta(enlace):
    with pytest.raises(ValueError, match="ruta de la plataforma"):
        escuadron.enlace_valido(enlace)


def test_un_agente_deja_su_entrega_y_su_cartel(monkeypatch):
    filas: dict = {}
    agente = _app(AGENTE, monkeypatch, filas=filas, ahora=uy(14, 7, 55))
    r = agente.cliente.put("/escuadron/estado/valentina", json={
        "estado": "descansando", "minutos": 1, "entrega": " Bajé las campañas\nde hoy ",
        "enlace": "/clientes-vip", "alerta": "No se pudo leer: Ta-Ta"})
    assert r.status_code == 200, r.text
    dicho = r.json()
    assert dicho["entrega"] == {"titulo": "Bajé las campañas de hoy", "enlace": "/clientes-vip",
                                "en": uy(14, 7, 55).isoformat()}
    assert dicho["alerta"] == {"texto": "No se pudo leer: Ta-Ta", "en": uy(14, 7, 55).isoformat()}

    # Un aviso sin entrega ni alerta no las toca.
    agente = _app(AGENTE, monkeypatch, filas=filas, ahora=uy(14, 8, 0))
    assert agente.cliente.put("/escuadron/estado/valentina", json={"estado": "trabajando"}).json()["alerta"]
    # Una entrega nueva saca el cartel.
    agente = _app(AGENTE, monkeypatch, filas=filas, ahora=uy(14, 8, 30))
    dicho = agente.cliente.put("/escuadron/estado/valentina", json={
        "estado": "descansando", "entrega": "Mandé las campañas de hoy a marketing", "enlace": ""}).json()
    assert dicho["alerta"] is None and dicho["entrega"]["titulo"] == "Mandé las campañas de hoy a marketing"
    # «» saca el cartel o la entrega.
    agente.cliente.put("/escuadron/estado/valentina", json={"estado": "descansando", "alerta": "Algo"})
    assert agente.cliente.put("/escuadron/estado/valentina",
                              json={"estado": "descansando", "alerta": ""}).json()["alerta"] is None
    assert agente.cliente.put("/escuadron/estado/valentina",
                              json={"estado": "descansando", "entrega": ""}).json()["entrega"] is None
    assert (filas["valentina"].entrega_en, filas["valentina"].entrega_enlace) == (None, "")

    # Quien entra a la oficina lo ve (mientras sea el mismo día).
    agente.cliente.put("/escuadron/estado/valentina", json={"estado": "descansando", "entrega": "Listo"})
    v = {i["clave"]: i for i in _oficina(_app(ANA, monkeypatch, filas=filas, ahora=uy(14, 18)))["integrantes"]}
    assert v["valentina"]["entrega"]["titulo"] == "Listo" and v["sofia"]["entrega"] is None
    v = {i["clave"]: i for i in _oficina(_app(ANA, monkeypatch, filas=filas, ahora=uy(15, 9)))["integrantes"]}
    assert v["valentina"]["entrega"] is None


@pytest.mark.parametrize("cuerpo, detalle", [
    ({"estado": "descansando", "entrega": "x", "enlace": "https://otro.sitio"}, "ruta de la plataforma"),
    ({"estado": "descansando", "entrega": "x", "enlace": "//otro.sitio/a"}, "ruta de la plataforma"),
    ({"estado": "descansando", "entrega": "x" * 201}, None),
    ({"estado": "descansando", "alerta": "x" * 301}, None),
    ({"estado": "descansando", "enlace": "/" + "a" * 300}, None),
])
def test_lo_que_no_se_acepta_en_la_entrega(monkeypatch, cuerpo, detalle):
    app = _app(AGENTE, monkeypatch)
    r = app.cliente.put("/escuadron/estado/valentina", json=cuerpo)
    assert r.status_code == 422, cuerpo
    if detalle:
        assert detalle in r.json()["detail"]
    assert app.filas == {} and app.orden == []


def test_contar_desde_el_servidor_nunca_tira(monkeypatch):
    """El de verdad (el conftest lo cambia por uno que anota): sin base, falla
    callado y la corrida sigue."""
    def sin_base():
        raise ConnectionRefusedError("sin base")

    monkeypatch.setattr(escuadron, "_abrir_sesion", sin_base)
    assert asyncio.run(escuadron._contar_de_verdad("valentina", "trabajando", "Algo")) is False
    assert asyncio.run(escuadron._contar_de_verdad("pepe", "trabajando")) is False


# ---------------------------------------------------------------------------
# La noche
# ---------------------------------------------------------------------------

def _marcador(**datos):
    return "\n".join(f"{k}={v}" for k, v in datos.items())


def test_el_marcador_se_lee_linea_por_linea():
    assert escuadron.leer_marcador("empezo=2026-12-15T05:01Z\nLATIDO = 2026-12-15T05:40Z\nbasura\n\nquien=bruno") == {
        "empezo": "2026-12-15T05:01Z", "latido": "2026-12-15T05:40Z", "quien": "bruno"}


def test_la_noche_trabaja_mientras_late():
    ahora = datetime(2026, 12, 15, 6, 0, tzinfo=timezone.utc)  # las 3 en Montevideo
    late = escuadron.leer_marcador(_marcador(empezo="2026-12-15T05:01Z", latido="2026-12-15T05:40Z",
                                             quien="Bruno", haciendo="  Programando   la mejora de la noche "))
    assert escuadron.noche_de(late, ahora) == escuadron.Noche(True, "bruno", "Programando la mejora de la noche")
    # Un latido de hace 70 minutos o más es una vuelta cortada.
    assert escuadron.noche_de(late, ahora + timedelta(minutes=50)).trabajando is False
    assert escuadron.noche_de(late, ahora + timedelta(minutes=49)).trabajando is True
    # Con termino, terminó.
    assert escuadron.noche_de({**late, "termino": "2026-12-15T07:50Z"}, ahora).trabajando is False
    # Sin latido, o uno que no se entiende, o del futuro: no.
    assert escuadron.noche_de({"empezo": "2026-12-15T05:01Z"}, ahora).trabajando is False
    assert escuadron.noche_de({"latido": "ayer"}, ahora).trabajando is False
    assert escuadron.noche_de({"latido": "2026-12-15T09:00Z"}, ahora).trabajando is False
    # quien solo puede ser del Escuadrón; sin quien, el haciendo no cuenta.
    assert escuadron.noche_de({**late, "quien": "pepe"}, ahora) == escuadron.Noche(True)
    assert escuadron.noche_de({**late, "quien": ""}, ahora) == escuadron.Noche(True)
    assert len(escuadron.noche_de({**late, "haciendo": "x" * 500}, ahora).haciendo) == escuadron.MAX_QUE_HACE


def test_con_la_noche_trabajando_salen_los_siete_y_el_de_quien_con_lo_suyo():
    ahora = uy(15, 3)
    noche = escuadron.Noche(True, "bruno", "Programando la mejora")
    estados = {i.clave: escuadron.estado_de(i, None, ahora, noche) for i in escuadron.INTEGRANTES}
    assert estados["bruno"] == escuadron.Estado("trabajando", "Programando la mejora", noche=True)
    assert estados["sofia"] == escuadron.Estado("trabajando", escuadron.EN_LA_NOCHE, noche=True)
    assert estados["valentina"] == escuadron.Estado("descansando", "")
    # Si quien es Valentina (por ejemplo, revisando números), ella también.
    v = escuadron.estado_de(VALENTINA, None, ahora, escuadron.Noche(True, "valentina", "Revisando los números"))
    assert (v.estado, v.que_hace) == ("trabajando", "Revisando los números")
    # Lo que avisa un agente le gana al marcador.
    avisado = escuadron.estado_de(SOFIA, _fila(estado="buscando", que_hace="Leyendo", desde=ahora,
                                                hasta=ahora + timedelta(hours=1)), ahora, noche)
    assert (avisado.estado, avisado.que_hace, avisado.avisado) == ("buscando", "Leyendo", True)
    # Si el marcador dice que no trabaja (terminó o todavía no empezó), descansan aunque sea de 2 a 5.
    assert escuadron.estado_de(SOFIA, None, ahora, escuadron.Noche(False)) == escuadron.Estado("descansando", "")
    # En la charla lo saben.
    texto = escuadron.contexto(SOFIA, ANA, ahora, None, True, estados)
    assert "Vos ahora: trabajando (En la noche de mejoras)." in texto and "Estás en la noche de mejoras" in texto
    assert "Bruno: trabajando (Programando la mejora)." in texto


def test_el_marcador_se_lee_de_1_a_10_y_cada_3_minutos_como_mucho(monkeypatch):
    bajadas = []
    texto = {"valor": _marcador(empezo="2026-12-15T05:01Z", latido="2026-12-15T05:40Z", quien="sofia",
                                 haciendo="Recorriendo")}

    async def bajar(fecha):
        bajadas.append(fecha)
        if isinstance(texto["valor"], Exception):
            raise texto["valor"]
        return texto["valor"]

    reloj = {"t": 1_000.0}
    monkeypatch.setattr(escuadron, "_bajar_marcador", bajar)
    monkeypatch.setattr(escuadron.time, "monotonic", lambda: reloj["t"])
    noche = escuadron.noche_de_hoy
    assert asyncio.run(noche(uy(15, 2, 50))) == escuadron.Noche(True, "sofia", "Recorriendo")
    assert bajadas == ["2026-12-15"]
    # A los 2 minutos, lo mismo sin volver a bajarlo.
    reloj["t"] += 120
    assert asyncio.run(noche(uy(15, 2, 52))).trabajando and bajadas == ["2026-12-15"]
    # A los 3, otra vez; si falla, sigue con lo último de esa noche.
    reloj["t"] += 61
    texto["valor"] = RuntimeError("caído")
    assert asyncio.run(noche(uy(15, 2, 53))).trabajando and len(bajadas) == 2
    # Afuera de la franja, ni lo mira: lo de siempre.
    assert asyncio.run(noche(uy(15, 0, 30))) is None and asyncio.run(noche(uy(15, 10, 0))) is None
    assert len(bajadas) == 2
    # Otra noche que falla de entrada: None (vale el horario de 2 a 5).
    reloj["t"] += 1_000
    assert asyncio.run(noche(uy(16, 3, 0))) is None
    # Si todavía no hay marcador (404 → «»), la noche no está trabajando.
    reloj["t"] += 1_000
    texto["valor"] = ""
    assert asyncio.run(noche(uy(17, 3, 0))) == escuadron.Noche(False)


def test_la_oficina_usa_el_marcador(monkeypatch):
    async def bajar(fecha):
        return _marcador(empezo="2026-12-15T05:01Z", latido="2026-12-15T05:40Z", quien="lucia",
                         haciendo="Sacando las capturas de antes")

    monkeypatch.setattr(escuadron, "_bajar_marcador", bajar)
    por_clave = {i["clave"]: i for i in _oficina(_app(ANA, monkeypatch, ahora=uy(15, 2, 50)))["integrantes"]}
    assert (por_clave["lucia"]["estado"], por_clave["lucia"]["que_hace"]) == (
        "trabajando", "Sacando las capturas de antes")
    assert (por_clave["tomas"]["estado"], por_clave["tomas"]["que_hace"]) == ("trabajando", "En la noche de mejoras")
    assert por_clave["valentina"]["estado"] == "descansando"


def test_el_readme_explica_quien_y_haciendo():
    readme = (RAIZ / "docs" / "equipo-nocturno" / "README.md").read_text(encoding="utf-8")
    assert "**`quien=`**" in readme and "**`haciendo=`**" in readme
    assert "cuaderno/noches/AAAA-MM-DD.txt" in readme


# ---------------------------------------------------------------------------
# Lo que el servidor cuenta por Valentina
# ---------------------------------------------------------------------------

def test_lo_que_deja_la_corrida_de_las_campanas():
    from app.services import campanas_competencia as cc

    bien = cc.oficina_al_terminar({"estado": "terminada", "filas": 271, "nuevas": 12, "no_se_pudo_leer": []})
    assert bien == {"estado": "descansando", "que_hace": "", "minutos": 1,
                    "entrega": "Bajé las campañas de la competencia de hoy: 271 promos, 12 nuevas", "enlace": "",
                    "alerta": ""}
    con_faltas = cc.oficina_al_terminar({"estado": "terminada", "filas": 200, "nuevas": 3,
                                         "no_se_pudo_leer": ["Ta-Ta (HTTP 403 en /api/x)", "Botiga"]})
    assert con_faltas["alerta"] == "No se pudo leer: Ta-Ta, Botiga"
    fallo = cc.oficina_al_terminar({"estado": "fallo", "error": "el proceso terminó con código 1"})
    assert fallo == {"estado": "descansando", "que_hace": "", "minutos": 1,
                     "alerta": "Las campañas de hoy no se pudieron bajar: el proceso terminó con código 1"}
    assert "entrega" not in fallo
    assert cc.AL_EMPEZAR["estado"] == "trabajando" and cc.AL_EMPEZAR["minutos"] <= escuadron.MAX_MINUTOS


def test_lo_que_deja_la_corrida_de_los_precios():
    from app.services import precios_semana as ps

    bien = ps.oficina_al_terminar({"estado": "terminada", "total_productos": 123456, "resultados": {
        "Ta-Ta": "COMPLETA", "Devoto": "YA CONOCIDO", "Botiga": "HAY QUE ARREGLAR", "Tienda Mia": "NO CORRIÓ",
        "Farmashop": "LIMITADA", "El Dorado": "NO ES DEL CÓDIGO"}})
    assert bien["entrega"] == "Bajé los precios de la competencia de la semana: 123.456 productos"
    assert bien["alerta"] == "No salieron completas: Botiga, Tienda Mia, El Dorado"
    assert ps.oficina_al_terminar({"estado": "terminada", "resultados": {"Ta-Ta": "COMPLETA"}})["alerta"] == ""
    assert "entrega" not in ps.oficina_al_terminar({"estado": "fallo", "error": "se cortó"})
    empezar = ps.oficina_al_empezar()
    assert empezar["estado"] == "trabajando" and 1 <= empezar["minutos"] <= escuadron.MAX_MINUTOS


def test_valentina_no_queda_trabajando_por_una_corrida_del_servidor_que_no_corre(monkeypatch):
    """15/12/2026: Ivan la vio «Trabajando» a las 22:50 por una corrida de los precios que no
    tenía que estar. Lo que avisa el servidor por una corrida vale solo mientras esa corrida
    corre de verdad en este proceso; lo que avisa un agente (con su cuenta) vale igual que antes."""
    from app.services import campanas_competencia as cc
    from app.services import precios_semana as ps

    precios = _fila(que_hace=ps.QUE_HACE, actualizado_por=None, hasta=AHORA + timedelta(hours=6))
    campanas = _fila(que_hace=cc.AL_EMPEZAR["que_hace"], actualizado_por=None)
    assert escuadron.trabajos_parados() == {ps.QUE_HACE, cc.AL_EMPEZAR["que_hace"]}
    parados = escuadron.trabajos_parados()
    for fila in (precios, campanas):
        assert escuadron.estado_de(VALENTINA, fila, AHORA, parados=parados).estado == "descansando"
        assert escuadron.estado_de(VALENTINA, fila, AHORA).estado == "trabajando"  # sin saber qué corre
    # Si lo avisó ella (con su cuenta), vale aunque el texto sea el mismo.
    suyo = _fila(que_hace=ps.QUE_HACE, actualizado_por=7)
    assert escuadron.estado_de(VALENTINA, suyo, AHORA, parados=parados).estado == "trabajando"

    # Mientras corre de verdad, trabajando; si la corrida está lanzada pero no arrancó, todavía no.
    monkeypatch.setitem(ps._en_curso, "fecha", "2026-12-14")
    assert ps.QUE_HACE in escuadron.trabajos_parados()
    monkeypatch.setitem(ps._en_curso, "arranco", True)
    monkeypatch.setitem(cc._en_curso, "fecha", "2026-12-15")
    assert escuadron.trabajos_parados() == frozenset()
    assert escuadron.estado_de(VALENTINA, precios, AHORA, parados=escuadron.trabajos_parados()).estado == "trabajando"

    # Si no se puede saber, la oficina no se rompe: muestra lo que avisaron.
    monkeypatch.setattr(ps, "corriendo_de_verdad", lambda: 1 / 0)
    assert escuadron.trabajos_parados() == frozenset()


def test_las_corridas_lo_cuentan_en_la_oficina_y_si_falla_contarlo_siguen(monkeypatch, en_la_oficina):
    from app.services import campanas_competencia as cc
    from app.services import precios_semana as ps

    async def bien(fecha, intento=1, **_k):
        return {"fecha": fecha, "estado": "terminada", "filas": 10, "nuevas": 1, "no_se_pudo_leer": ["Botiga"],
                "total_productos": 50, "resultados": {"Botiga": "HAY QUE ARREGLAR"}}

    monkeypatch.setattr(cc, "correr_proceso", bien)
    monkeypatch.setattr(ps, "correr_proceso", bien)
    assert asyncio.run(cc.correr("2026-12-14", "prueba"))["estado"] == "terminada"
    assert [(c["agente"], c["estado"]) for c in en_la_oficina] == [("valentina", "trabajando"),
                                                                   ("valentina", "descansando")]
    assert en_la_oficina[-1]["alerta"] == "No se pudo leer: Botiga"
    en_la_oficina.clear()
    assert asyncio.run(ps.correr("2026-12-14", "prueba"))["estado"] == "terminada"
    assert en_la_oficina[-1]["entrega"].startswith("Bajé los precios") and en_la_oficina[-1]["alerta"]

    # Si no se puede lanzar, el cartel; y si contarlo falla, la corrida sigue igual.
    async def no_arranca(fecha, intento=1, **_k):
        raise OSError("no arranca")

    async def oficina_caida(*_a, **_k):
        raise RuntimeError("la oficina no anda")

    monkeypatch.setattr(cc, "correr_proceso", no_arranca)
    monkeypatch.setattr(cc, "guardar_estado", lambda *_a: None)
    en_la_oficina.clear()
    assert asyncio.run(cc.correr("2026-12-14", "prueba"))["estado"] == "fallo"
    assert "no se pudieron bajar" in en_la_oficina[-1]["alerta"]
    monkeypatch.setattr(escuadron, "contar_desde_el_servidor", oficina_caida)
    monkeypatch.setattr(cc, "correr_proceso", bien)
    assert asyncio.run(cc.correr("2026-12-14", "prueba"))["estado"] == "terminada"
    assert cc.corriendo() is None


def test_la_rutina_de_campanas_entrega_despues_del_mail():
    from test_valentina_en_la_oficina import AVISO as RUTA, _avisos, _cliente, pc

    p, falsa = _cliente(pc.Plataforma, {RUTA: {}})
    assert pc.main(["entregar"], plataforma=p) == 0
    assert pc.main(["entregar", "Mandé las campañas", "--alerta", "No se pudo leer Ta-Ta"], plataforma=p) == 0
    assert [c for c, _ in _avisos(falsa)] == [
        {"estado": "descansando", "que_hace": "", "minutos": 1, "entrega": pc.ENTREGA, "enlace": ""},
        {"estado": "descansando", "que_hace": "", "minutos": 1, "entrega": "Mandé las campañas", "enlace": "",
         "alerta": "No se pudo leer Ta-Ta"},
    ]
    # Sin la oficina, sale igual con 0.
    p, falsa = _cliente(pc.Plataforma, {})
    assert pc.main(["entregar"], plataforma=p) == 0
    assert set(pc.EN_LA_OFICINA) == {"esperar", "bajar", "subir-dia"}
    skill = (RAIZ / ".claude" / "skills" / "campanas-competencia" / "SKILL.md").read_text(encoding="utf-8")
    assert "$P entregar" in skill


def test_clientes_vip_entrega_el_informe_al_publicarlo(monkeypatch, tmp_path):
    from test_valentina_en_la_oficina import _vip

    vip = _vip()
    pedidos = []

    def pedir(metodo, ruta, cuerpo=None, **_k):
        pedidos.append((metodo, ruta, cuerpo))
        return {"id": 1}

    informe = tmp_path / "informe.md"
    informe.write_text("# El informe", encoding="utf-8")
    monkeypatch.setattr(vip, "_pedir", pedir)
    monkeypatch.setattr(vip, "entrar", lambda: None)
    monkeypatch.setattr(sys, "argv", ["vip_api.py", "publicar", "--mes", "2026-11", "--informe", str(informe)])
    vip.main()
    avisos = [c for m, r, c in pedidos if (m, r) == ("PUT", "/escuadron/estado/valentina")]
    assert avisos[-1] == {"estado": "descansando", "que_hace": "", "minutos": 1,
                          "entrega": "El informe de Clientes VIP", "enlace": "/clientes-vip"}
    assert escuadron.enlace_valido(vip.ENTREGA[1]) == "/clientes-vip"
    assert set(vip.EN_LA_OFICINA) == {"procesados", "bajar", "publicar"}
    skill = (RAIZ / ".claude" / "skills" / "clientes-vip-analisis" / "SKILL.md").read_text(encoding="utf-8")
    assert skill.count("--privado") >= 2


# ---------------------------------------------------------------------------
# La biblioteca: lo puro
# ---------------------------------------------------------------------------

def _pr(numero, titulo, rama="nocturno/2026-12-14", **extra):
    return {"number": numero, "title": titulo, "head": {"ref": rama}, "state": "open", "merged_at": None,
            "author_association": "COLLABORATOR",
            "created_at": "2026-12-14T08:10:00Z", "updated_at": "2026-12-14T09:00:00Z",
            "html_url": f"https://github.com/IvanCasaviejaTI/marketingTienda/pull/{numero}", "body": "", **extra}


def test_que_pr_son_del_escuadron():
    assert ea.es_del_escuadron(_pr(1, "🌙 Campanita al día · 26/11", rama="otra"))
    assert ea.es_del_escuadron(_pr(2, "🔧 Ta-Ta vuelve a salir", rama="otra"))
    assert ea.es_del_escuadron(_pr(3, "[Nocturno] Algo de antes", rama="otra"))
    assert ea.es_del_escuadron(_pr(4, "Una mejora", rama="nocturno/2026-12-01"))
    assert ea.es_del_escuadron(_pr(5, "Una mejora", rama="soporte/2026-12-04-electrohogar"))
    assert not ea.es_del_escuadron(_pr(6, "La oficina del Escuadrón en pixel art", rama="feat/oficina"))
    assert not ea.es_del_escuadron(_pr(7, "Arreglo 🌙 en el medio", rama="fix/x"))
    assert not ea.es_del_escuadron({"title": None, "head": None})


def test_un_pr_de_un_desconocido_no_entra_al_archivo():
    # El repo es público: cualquiera puede abrir un PR con 🌙 y sus links.
    assert ea.es_del_escuadron(_pr(1, "🌙 Algo", author_association="OWNER"))
    assert not ea.es_del_escuadron(_pr(1, "🌙 Mirá esta oferta", author_association="NONE"))
    assert not ea.es_del_escuadron(_pr(1, "🔧 Arreglo", rama="soporte/x", author_association="CONTRIBUTOR"))
    assert not ea.es_del_escuadron(_pr(1, "🌙 Sin decir quién", author_association=None))


def test_el_estado_de_cada_pr():
    assert ea.estado_del_pr(_pr(1, "🌙", merged_at="2026-12-15T10:00:00Z", state="closed")) == "publicado"
    assert ea.estado_del_pr(_pr(1, "🌙", state="closed")) == "cerrado"
    assert ea.estado_del_pr(_pr(1, "🌙")) == "abierto"


def test_de_quien_es_cada_cosa():
    assert ea.autores_de("🌙 Algo", "Tomás lo revisó, Bruno lo programó y Lucia hizo el diseño. Sofía lo eligió.") == [
        "sofia", "lucia", "tomas", "bruno"]
    assert ea.autores_de("Lo de Valentina y Ramiro, con Tomas") == ["tomas", "ramiro", "valentina"]
    # Con minúscula no es un nombre («más clara»); y sin nombres, según el título.
    assert ea.autores_de("🌙 Una pantalla más clara", "nada") == ["clara"]
    assert ea.autores_de("🔧 Ta-Ta vuelve", "") == ["bruno"]
    assert ea.autores_de("🦉 Escuadrón Lechuza · Cada proceso") == ["clara"]
    assert ea.autores_de("Otra cosa", "con la clara del huevo") == []
    assert ea.autores_de("Arreglo", si_no="bruno") == ["bruno"]


def test_el_resumen_es_texto_plano_y_corto():
    md = ("## ✨ Qué cambia\n\n![antes](https://x/a.png)\n**La campanita** ya no muestra avisos viejos: "
          "[ver](https://github.com/x/pull/9).\n\n```python\nprint('x')\n```\n- Uno\n- Dos <b>tres</b>\n"
          "Más en https://ejemplo.test/a")
    r = ea.resumen_de(md)
    assert r == "✨ Qué cambia La campanita ya no muestra avisos viejos: ver. Uno Dos tres Más en"
    largo = ea.resumen_de("palabra " * 200)
    assert len(largo) <= ea.LARGO_RESUMEN + 1 and largo.endswith("…") and not largo.endswith(" …")
    assert ea.resumen_de(None) == "" and ea.resumen_de("") == ""


def test_la_fila_de_un_pr_y_de_sus_cambios():
    pr = _pr(190, "🌙 Agencia, copias y vencimientos · 07/12", body="Bruno y Ramiro.\n" + "x" * 30_000,
             merged_at="2026-12-08T12:00:00Z", state="closed")
    fila = ea.item_de_pr(pr)
    assert fila["clave"] == "pr:190" and fila["tipo"] == "pr" and fila["pr"] == 190
    assert (fila["estado"], fila["autores"]) == ("publicado", "bruno,ramiro")
    assert len(fila["texto"]) == ea.MAX_TEXTO
    assert fila["fecha"] == datetime(2026, 12, 14, 8, 10, tzinfo=timezone.utc)
    assert fila["actualizado"] == datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc)
    assert ea.item_de_pr({"number": "x"}) is None

    commit = {"sha": "a" * 40, "html_url": "https://github.com/x/commit/aaa", "parents": [{"sha": "b"}],
              "commit": {"message": "La campanita sin avisos viejos\n\nLucía ajustó el color.\n\n"
                                    "Co-Authored-By: Claude <noreply@anthropic.com>",
                         "author": {"date": "2026-12-14T07:30:00Z"}}}
    c = ea.item_de_commit(commit, pr)
    assert (c["clave"], c["tipo"], c["titulo"], c["texto"]) == (
        f"commit:{'a' * 40}", "commit", "La campanita sin avisos viejos", "Lucía ajustó el color.")
    assert (c["autores"], c["estado"], c["pr"]) == ("lucia", "publicado", 190)
    assert ea.item_de_commit({**commit, "commit": {"message": "Sin nombres", "author": {"date": "2026-12-14"}}},
                             pr)["autores"] == "bruno"
    # Los merge no cuentan.
    assert ea.item_de_commit({**commit, "parents": [{}, {}]}, pr) is None
    assert ea.item_de_commit({**commit, "sha": "no-es-un-sha"}, pr) is None


def test_el_indice_de_informes_del_cuaderno():
    linea = ("2026-12-07\t01a2500c-dc2a-78d0-85d8-e8d0078e3771\t147\tnocturno/2026-12-07\t"
             "🌙 Agencia, copias y vencimientos · 07/12")
    f = ea.item_de_informe(linea + "\r\n")
    assert (f["clave"], f["tipo"], f["titulo"], f["pr"], f["autores"], f["texto"]) == (
        "correo:01a2500c-dc2a-78d0-85d8-e8d0078e3771", "correo", "🌙 Agencia, copias y vencimientos · 07/12",
        147, "clara", "")
    assert f["fecha"] == uy(7, 0)
    sin_pr = ea.item_de_informe("2026-12-04\tabc-1\t-\tsoporte/x\t🔧 Electrohogar no aparece · 04/12")
    assert (sin_pr["pr"], sin_pr["autores"]) == (None, "bruno")
    # Un asunto con tabulador entra entero.
    assert ea.item_de_informe("2026-12-04\tabc-2\t-\tx\tuno\tdos")["titulo"] == "uno dos"
    for mala in ("", "2026-12-04\tabc\t-\tx", "ayer\tabc\t-\tx\tAsunto", "2026-12-04\t<script>\t-\tx\tAsunto",
                 "2026-12-04\tabc\t-\tx\t📈 Clientes VIP · noviembre", "2026-12-04\tabc\t-\tx\t   "):
        assert ea.item_de_informe(mala) is None, mala


def test_la_copia_de_un_mail_y_nunca_clientes_vip():
    datos = {"id": "abc-1", "fecha": "2026-12-14T11:05:00Z", "firma": "Valentina",
             "asunto": "🏷️ Campañas de la competencia · 14/12", "texto": "### Hoy\nArrancó Ta-Ta.", "pr": None}
    f = ea.item_de_copia(datos, "abc-1")
    assert (f["clave"], f["autores"], f["texto"], f["pr"]) == ("correo:abc-1", "valentina", datos["texto"], None)
    assert f["fecha"] == datetime(2026, 12, 14, 11, 5, tzinfo=timezone.utc)
    assert ea.item_de_copia({**datos, "pr": 190}, "abc-1")["pr"] == 190
    assert ea.item_de_copia(datos, "otro") is None          # el nombre del archivo no coincide
    assert ea.item_de_copia({**datos, "asunto": "📈 Clientes VIP · noviembre"}) is None
    assert ea.item_de_copia({**datos, "texto": "Lo de clientes   VIP del mes"}) is None
    assert ea.item_de_copia({**datos, "fecha": "ayer"}) is None
    assert ea.item_de_copia("no es un dict") is None
    sin_firma = ea.item_de_copia({**datos, "firma": "", "asunto": "🌙 Algo · 14/12"})
    assert sin_firma["autores"] == "clara"


def test_los_mails_los_ve_solo_el_equipo_de_tienda_inglesa():
    local = _usuario("escuadron.oficina", "ai.don_tino", uid=30, nombre="Local Centro", mundos=("redexpres",))
    agencia = _usuario("calendario.view", "escuadron.oficina", uid=10, externo=True)
    assert ea.ve_correos(ANA) and ea.ve_correos(JEFA)
    assert not ea.ve_correos(local) and not ea.ve_correos(agencia)
    assert not ea.ve_correos(_usuario("redexpres.ver", "escuadron.oficina"))


def test_lo_que_se_busca_no_tiene_comodines():
    assert ea._escapar("100%_!x") == "100!%!_!!x"
    assert ea._escapar("campanita") == "campanita"


def test_como_se_ve_una_cosa_del_archivo():
    fila = SimpleNamespace(clave="pr:9", tipo="pr", titulo="🌙 Algo", fecha=uy(14, 8), url="https://x/pull/9",
                           autores="clara,bruno", estado="abierto", pr=9, texto="**Hola** mundo")
    assert ea.como_json(fila) == {"clave": "pr:9", "tipo": "pr", "titulo": "🌙 Algo", "fecha": uy(14, 8).isoformat(),
                                  "url": "https://x/pull/9", "autores": ["clara", "bruno"], "estado": "abierto",
                                  "pr": 9, "resumen": "Hola mundo"}
    assert ea.como_json(fila, con_texto=True)["texto"] == "**Hola** mundo"
    assert ea.como_json(SimpleNamespace(**{**vars(fila), "autores": ""}))["autores"] == []


# ---------------------------------------------------------------------------
# La biblioteca: cómo se pone al día (sin red)
# ---------------------------------------------------------------------------

class _GithubFalso:
    """Contesta la lista de PR y los commits de cada uno; anota los pedidos."""

    def __init__(self, prs, commits=None, cortar_en=None):
        self.prs, self.commits, self.cortar_en, self.pedidos = prs, commits or {}, cortar_en, []

    async def get(self, ruta, **params):
        self.pedidos.append(ruta)
        if self.cortar_en is not None and len(self.pedidos) > self.cortar_en:
            raise ea._SinPedidos(por_tiempo=True)
        if ruta.endswith("/pulls"):
            return self.prs if params.get("page") == 1 else []
        return self.commits.get(int(ruta.split("/")[-2]), [])


def _commit(sha, msg="Un cambio"):
    return {"sha": sha * 40, "parents": [{}], "html_url": "u",
            "commit": {"message": msg, "author": {"date": "2026-12-14T07:00:00Z"}}}


def test_baja_los_pr_del_escuadron_del_mas_viejo_al_mas_nuevo():
    prs = [_pr(3, "🌙 Nuevo", updated_at="2026-12-14T10:00:00Z"),
           _pr(2, "Otra cosa", rama="feat/x", updated_at="2026-12-14T09:30:00Z"),
           _pr(1, "🔧 Viejo", rama="soporte/x", updated_at="2026-12-14T09:00:00Z", state="closed")]
    gh = _GithubFalso(prs, {3: [_commit("a")], 1: [_commit("b"), _commit("c")]})
    filas, como = asyncio.run(ea._bajar_github(gh, None, {}, set()))
    assert como == "completo"
    assert [f["clave"] for f in filas] == ["commit:" + "b" * 40, "commit:" + "c" * 40, "pr:1",
                                           "commit:" + "a" * 40, "pr:3"]
    # Desde la última vez: solo lo que cambió después.
    desde = datetime(2026, 12, 14, 9, 45, tzinfo=timezone.utc)
    gh = _GithubFalso(prs, {3: [_commit("a")]})
    filas, _ = asyncio.run(ea._bajar_github(gh, desde, {}, set()))
    assert [f["clave"] for f in filas] == ["commit:" + "a" * 40, "pr:3"]
    # Un PR cerrado que ya tiene sus cambios y no cambió de estado no los vuelve a pedir.
    gh = _GithubFalso(prs[2:])
    filas, _ = asyncio.run(ea._bajar_github(gh, None, {1: "cerrado"}, {1}))
    assert [f["clave"] for f in filas] == ["pr:1"] and len(gh.pedidos) == 1
    # Si se publicó desde la última vez, sí.
    gh = _GithubFalso([_pr(1, "🔧 Viejo", merged_at="2026-12-14T09:00:00Z", state="closed")], {1: [_commit("b")]})
    filas, _ = asyncio.run(ea._bajar_github(gh, None, {1: "abierto"}, {1}))
    assert [f["estado"] for f in filas] == ["publicado", "publicado"]


def test_si_se_corta_guarda_lo_que_llego_y_sigue_desde_ahi():
    prs = [_pr(3, "🌙 Nuevo", updated_at="2026-12-14T10:00:00Z"), _pr(1, "🌙 Viejo", updated_at="2026-12-14T09:00:00Z")]
    gh = _GithubFalso(prs, {1: [_commit("b")], 3: [_commit("a")]}, cortar_en=2)
    filas, como = asyncio.run(ea._bajar_github(gh, None, {}, set()))
    # Llegó el viejo entero; el nuevo, no (su PR queda para la próxima).
    assert como == "tiempo" and [f["clave"] for f in filas] == ["commit:" + "b" * 40, "pr:1"]

    class _Caido(_GithubFalso):
        async def get(self, ruta, **params):
            raise ConnectionError("caído")

    assert asyncio.run(ea._bajar_github(_Caido([]), None, {}, set())) == ([], "cortado")


def test_github_corta_por_el_tope_de_pedidos_o_el_tiempo(monkeypatch):
    class _Respuesta:
        def __init__(self, codigo, restantes="10"):
            self.status_code, self.headers = codigo, {"x-ratelimit-remaining": restantes}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(self.status_code)

        def json(self):
            return []

    class _Cliente:
        def __init__(self, respuesta):
            self.respuesta, self.cabeceras = respuesta, []

        async def get(self, url, params=None, headers=None, timeout=None):
            self.cabeceras.append(headers)
            return self.respuesta

    reloj = {"t": 0.0}
    monkeypatch.setattr(ea.time, "monotonic", lambda: reloj["t"])
    from app.core.config import settings

    monkeypatch.setattr(settings, "ESCUADRON_GITHUB_TOKEN", "")
    gh = ea._Github(_Cliente(_Respuesta(403, "0")), limite=15)
    with pytest.raises(ea._SinPedidos) as corte:
        asyncio.run(gh.get("/x"))
    assert corte.value.por_tiempo is False
    gh = ea._Github(_Cliente(_Respuesta(429)), limite=15)
    with pytest.raises(ea._SinPedidos):
        asyncio.run(gh.get("/x"))
    cliente = _Cliente(_Respuesta(200))
    gh = ea._Github(cliente, limite=15)
    assert asyncio.run(gh.get("/x")) == [] and "Authorization" not in cliente.cabeceras[0]
    reloj["t"] = 14.8
    with pytest.raises(ea._SinPedidos) as corte:
        asyncio.run(gh.get("/x"))
    assert corte.value.por_tiempo is True
    gh = ea._Github(cliente, limite=1e9)
    gh.pedidos = ea.MAX_PEDIDOS_GITHUB
    with pytest.raises(ea._SinPedidos):
        asyncio.run(gh.get("/x"))
    monkeypatch.setattr(settings, "ESCUADRON_GITHUB_TOKEN", "tok-de-prueba")
    asyncio.run(ea._Github(cliente, limite=1e9).get("/x"))
    assert cliente.cabeceras[-1]["Authorization"] == "Bearer tok-de-prueba"


def test_ponerse_al_dia_una_vez_cada_media_hora_y_nunca_tira(monkeypatch):
    guardado: list = []
    reloj = {"t": 10_000.0}
    monkeypatch.setattr(ea.time, "monotonic", lambda: reloj["t"])

    async def lo_que_hay():
        return None, {}, set(), set()

    async def github(gh, desde, estados, con_cambios):
        return [{"clave": "pr:1"}], github.como

    github.como = "completo"

    async def informes(cliente, limite):
        raise ConnectionError("el cuaderno no contesta")

    class _Sesion:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def commit(self):
            guardado.append("commit")

    async def guardar(db, filas):
        guardado.append([f["clave"] for f in filas])

    monkeypatch.setattr(ea, "_leer_lo_que_hay", lo_que_hay)
    monkeypatch.setattr(ea, "_bajar_github", github)
    monkeypatch.setattr(ea, "_bajar_informes", informes)
    monkeypatch.setattr(ea, "_bajar_copias", lambda ya: [{"clave": "correo:a"}])
    monkeypatch.setattr(ea, "_abrir_sesion", _Sesion)
    monkeypatch.setattr(ea, "guardar", guardar)

    # El índice no contestó: guarda lo demás, pero no queda «al día».
    assert asyncio.run(PONERSE_AL_DIA()) is False
    assert guardado == [["pr:1", "correo:a"], "commit"] and ea.al_dia() is None
    # Antes de la media hora no vuelve (salvo que se fuerce).
    reloj["t"] += 60
    assert asyncio.run(PONERSE_AL_DIA()) is False and len(guardado) == 2
    monkeypatch.setattr(ea, "_bajar_informes", lambda cliente, limite: asyncio.sleep(0, result=[]))
    assert asyncio.run(PONERSE_AL_DIA(forzar=True)) is True and ea.al_dia() is not None
    # Si se cortó por el tiempo, sigue al minuto.
    github.como = "tiempo"
    reloj["t"] += ea.CADA_S
    assert asyncio.run(PONERSE_AL_DIA()) is False
    reloj["t"] += ea.SEGUIR_EN_S
    assert ea.toca_ponerse_al_dia()
    # Si la base falla, no tira.
    monkeypatch.setattr(ea, "_leer_lo_que_hay", lambda: (_ for _ in ()).throw(RuntimeError("sin base")))
    reloj["t"] += ea.CADA_S
    assert asyncio.run(PONERSE_AL_DIA()) is False


# ---------------------------------------------------------------------------
# La biblioteca: las rutas
# ---------------------------------------------------------------------------

def _con_biblioteca(monkeypatch, app_kwargs=None, *, usuario=ANA, toca=False):
    llamadas: dict = {"listar": [], "item": [], "al_dia": [], "de_fondo": 0}

    async def listar(db, **k):
        llamadas["listar"].append(k)
        return {"items": [], "total": 0, "pagina": k["pagina"], "por_pagina": 20, "al_dia": None,
                "resumen": {"prs": 0, "publicados": 0, "correos": 0, "cambios": 0}}

    async def item(db, clave, ve):
        llamadas["item"].append((clave, ve))
        if clave.startswith("leccion:caido"):      # una lección, con el Drive sin contestar (31/12/2026)
            from app.services import biblioteca

            raise biblioteca.SinBiblioteca("ConnectionError")
        return None if clave == "pr:404" else {"clave": clave}

    async def al_dia(forzar=False):
        llamadas["al_dia"].append(forzar)
        return True

    def de_fondo():
        llamadas["de_fondo"] += 1

    monkeypatch.setattr(ea, "listar", listar)
    monkeypatch.setattr(ea, "item", item)
    monkeypatch.setattr(ea, "ponerse_al_dia", al_dia)
    monkeypatch.setattr(ea, "ponerse_al_dia_de_fondo", de_fondo)
    monkeypatch.setattr(ea, "toca_ponerse_al_dia", lambda: toca)
    return _app(usuario, monkeypatch, **(app_kwargs or {})), llamadas


def test_la_biblioteca_con_sus_filtros_y_quien_ve_los_mails(monkeypatch):
    app, llamadas = _con_biblioteca(monkeypatch)
    r = app.cliente.get("/escuadron/archivo", params={"tipo": "pr", "q": "campanita", "pagina": 2})
    assert r.status_code == 200 and r.json()["pagina"] == 2
    assert llamadas["listar"] == [{"tipo": "pr", "q": "campanita", "pagina": 2, "ve": True, "agente": ""}]
    # La biblioteca de uno (30/12/2026): sus lecciones.
    app.cliente.get("/escuadron/archivo", params={"tipo": "leccion", "agente": "valentina"})
    assert llamadas["listar"][-1] == {"tipo": "leccion", "q": "", "pagina": 1, "ve": True, "agente": "valentina"}
    assert app.cliente.get("/escuadron/archivo/item", params={"clave": "pr:190"}).json() == {"clave": "pr:190"}
    assert app.cliente.get("/escuadron/archivo/item", params={"clave": "pr:404"}).status_code == 404
    # Las lecciones viven en el Drive: si no contesta, 503 con lo que pasa (nunca un 500).
    caido = app.cliente.get("/escuadron/archivo/item", params={"clave": "leccion:caido:2026-12-31:x"})
    assert caido.status_code == 503 and caido.json()["detail"].startswith("La biblioteca del Drive no contesta ahora")
    for malo in ({"tipo": "vip"}, {"pagina": 0}, {"q": "x" * 101}, {"agente": "dona_tina"}, {"agente": "x" * 21}):
        assert app.cliente.get("/escuadron/archivo", params=malo).status_code == 422, malo
    # Un local de Redexpres con la oficina: entra, pero sin los mails (ni contados).
    local = _usuario("escuadron.oficina", "ai.don_tino", uid=30, nombre="Local", mundos=("redexpres",))
    app, llamadas = _con_biblioteca(monkeypatch, usuario=local)
    app.cliente.get("/escuadron/archivo", params={"tipo": "correo"})
    app.cliente.get("/escuadron/archivo/item", params={"clave": "correo:abc"})
    assert llamadas["listar"][0]["ve"] is False and llamadas["item"] == [("correo:abc", False)]
    assert _oficina(app)["archivo_total"] == 3
    # Sin el permiso, nada.
    from test_escuadron import SIN_PERMISO

    app, _ = _con_biblioteca(monkeypatch, usuario=SIN_PERMISO)
    assert app.cliente.get("/escuadron/archivo").status_code == 403
    assert app.cliente.get("/escuadron/archivo/item", params={"clave": "pr:1"}).status_code == 403


def test_la_biblioteca_se_pone_al_dia_al_abrirla(monkeypatch):
    # Vacía: espera a ponerse al día (y suelta la conexión antes).
    app, llamadas = _con_biblioteca(monkeypatch, {"archivo": (0, 0)}, toca=True)
    app.cliente.get("/escuadron/archivo")
    assert llamadas["al_dia"] == [False] and llamadas["de_fondo"] == 0 and app.orden == ["commit"]
    # Con cosas: de fondo, sin hacer esperar.
    app, llamadas = _con_biblioteca(monkeypatch, toca=True)
    app.cliente.get("/escuadron/archivo")
    assert llamadas["al_dia"] == [] and llamadas["de_fondo"] == 1
    # Si no toca, nada.
    app, llamadas = _con_biblioteca(monkeypatch)
    app.cliente.get("/escuadron/archivo")
    assert llamadas["al_dia"] == [] and llamadas["de_fondo"] == 0


# ---------------------------------------------------------------------------
# La migración 0113
# ---------------------------------------------------------------------------

def test_la_migracion_0113_sube_y_baja_todo():
    ruta = RAIZ / "backend" / "migrations" / "versions" / "0113_micromundo_del_escuadron.py"
    spec = importlib.util.spec_from_file_location("migracion_0113", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert (m.revision, m.down_revision) == ("0113", "0112")
    fuente = ruta.read_text(encoding="utf-8")
    columnas = ("entrega", "entrega_enlace", "entrega_en", "alerta", "alerta_en")
    for c in columnas:
        assert f'"escuadron_estados", sa.Column("{c}"' in fuente, c
    baja = fuente.split("def downgrade")[1]
    assert all(f'"{c}"' in baja for c in columnas)
    assert 'op.drop_table("escuadron_archivo")' in baja
    assert "ix_escuadron_archivo_tipo_fecha" in baja and "ix_escuadron_archivo_pr" in baja

    # Lo mismo que el modelo.
    from app.models.escuadron_archivo import EscuadronArchivo
    from app.models.escuadron_estado import EscuadronEstado

    for c in columnas:
        assert c in EscuadronEstado.__table__.columns, c
    t = EscuadronArchivo.__table__
    assert {c.name for c in t.columns} == {"id", "clave", "tipo", "titulo", "texto", "url", "autores", "estado",
                                           "pr", "fecha", "actualizado"}
    assert t.columns["clave"].unique and {i.name for i in t.indexes} == {
        "ix_escuadron_archivo_tipo_fecha", "ix_escuadron_archivo_pr"}
