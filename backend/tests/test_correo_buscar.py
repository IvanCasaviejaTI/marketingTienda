"""Buscar mails del equipo por asunto (correo.py, 21/12/2026). Ivan: «si yo les digo "chicos, ¿cómo están?
manden un resumen de estos correos" y les pongo los asuntos de los correos, puedan contestar y hablar».

Desde el 30/12/2026 se busca solo en la casilla de Gmail del Escuadrón, por la plataforma (Resend está apagado):

- busca en lo que recibió el equipo de gente de confianza y en lo que mandó por la plataforma, sin importar
  mayúsculas, tildes, «Re:»/«RV:» ni etiquetas; abre solo lo que va;
- nunca devuelve lo recibido de quien no es de confianza (lo cuenta en los avisos) ni lo propio como recibido;
- marca los privados (Clientes VIP, y lo de la casilla vieja de Valentina aunque no diga VIP) y los devuelve
  sin texto, salvo en la rutina de Valentina (CORREO_VE_PRIVADO=1); lo de la casilla del Escuadrón va con texto;
  respeta el tope (los más nuevos) y avisa si la lista quedó corta o hay mails en Spam; si la casilla no se puede
  leer, frena;
- los asuntos llegan en un archivo JSON: no se aceptan en el comando ni con otra forma.
Sin red: la plataforma es de mentira (correo_gmail_falso)."""
import datetime as dt
import json
import sys

import pytest

from correo_gmail_falso import CASILLA, armar

VALENTINA_VIEJA = "valentina@recibe.resend.app"  # la casilla de Resend de antes de Valentina, en hilos viejos
ESCUADRON_EN_RESEND = "agentes@recibe.resend.app"  # la de Resend de antes del Escuadrón


@pytest.fixture
def todo(monkeypatch):
    return armar(monkeypatch)


@pytest.fixture
def correo(todo):
    return todo[0]


def _abiertos(plataforma) -> list[str]:
    """Los ids que se pidieron enteros (POST /escuadron/correo/recibidos/leer), en orden."""
    return [i for _, ruta, cuerpo in plataforma.pedidos if ruta == "/escuadron/correo/recibidos/leer"
            for i in cuerpo["ids"]]


def _el_hilo_de_emilia(correo, plataforma):
    p = plataforma
    # Ivan suma al Escuadrón al hilo y pide el resumen (con la casilla vieja de Valentina en copia).
    p.agregar("gm-3", "ivan@ejemplo.test", "Re: Pedido de cambio – Tablero de Clientes VIP",
              "Chicos, ¿cómo están? Manden un resumen.\n\nEl lun, Valentina · Escuadrón Lechuza "
              "<equipo@manda.test> escribió:\n> Emilia, contesto tus dos mails juntos.",
              para=["Emilia <emilia@ejemplo.test>", CASILLA], cc=[VALENTINA_VIEJA], horas=2.4)
    # Un mail que no es de esos asuntos.
    p.agregar("gm-5", "ana@ejemplo.test", "Otra cosa", "Hola", horas=12)
    # Lo propio que vuelve como recibido: no va (lo mandado va con los mandados).
    p.agregar("gm-6", CASILLA, "Re: Pedido de cambio - Tablero de Clientes VIP", "Copia", horas=21.6)
    # Los dos mails de Emilia, con la casilla vieja de Valentina en el hilo el segundo.
    p.agregar("gm-2", "emilia@ejemplo.test", "RE: [EXTERNO] Informe de noviembre",
              "Gracias.\n\nDe: Valentina · Escuadrón Lechuza <equipo@manda.test>\nAsunto: Informe de noviembre\n\n"
              "El informe de noviembre, con lo que vi.", cc=[VALENTINA_VIEJA], horas=33.6)
    p.agregar("gm-1", "emilia@ejemplo.test", "Pedido de cambio - Tablero de Clientes VIP",
              "Quiero que el tablero muestre la venta.", cc=["ivan@ejemplo.test"], horas=36)
    # Lo que mandó la rutina de Valentina en la transición, con el «responder a» de su casilla vieja.
    p.agregar("gm-11", CASILLA, "Re: Informe de noviembre", "Emilia, contesto tus dos mails juntos." + correo.PIE_SIEMPRE,
              tipo="mandado", de_nombre="Valentina · Escuadrón Lechuza", para=["Emilia <emilia@ejemplo.test>"],
              cc=["ivan@ejemplo.test"], responder_a=[VALENTINA_VIEJA], horas=24)
    p.agregar("gm-13", CASILLA, "🌙 Otra cosa", "Nada", tipo="mandado", de_nombre="Clara · Escuadrón Lechuza",
              para=["ana@ejemplo.test"], horas=28.8)


def test_busca_por_asunto_en_lo_recibido_y_lo_mandado(todo, monkeypatch):
    correo, plataforma = todo
    _el_hilo_de_emilia(correo, plataforma)
    r = correo.buscar(["pedido de cambio - tablero de clientes vip", "📈 Informe de Noviembre"])
    assert [(m["id"], m["tipo"]) for m in r["mails"]] == [
        ("gm-1", "recibido"), ("gm-2", "recibido"), ("gm-11", "mandado"), ("gm-3", "recibido")]  # del más viejo
    assert r["encontrados"] == 4 and r["dias"] == 60
    r1, r2, s1, r3 = r["mails"]
    # En la rutina del Escuadrón todo esto es privado: r1 y r3 nombran Clientes VIP; r2 tiene la casilla vieja de
    # Valentina en el hilo y s1 se mandó con su «responder a», aunque no digan VIP (revisión del 21/12/2026).
    assert (r1["privado"], r2["privado"], s1["privado"], r3["privado"]) == (True, True, True, True)
    # Lo privado va solo con la cabecera: lo contesta Valentina.
    assert r1 == {"id": "gm-1", "tipo": "recibido", "fecha": r1["fecha"], "de": "emilia@ejemplo.test", "firma": "",
                  "asunto": "Pedido de cambio - Tablero de Clientes VIP", "privado": True,
                  "aviso": correo.AVISO_PRIVADO}
    assert set(r3) == set(r2) == set(s1) == set(r1) and r3["de"] == "ivan@ejemplo.test" and s1["firma"] == "Valentina"
    assert len(r["avisos"]) == 1 and "Clientes VIP: van sin texto" in r["avisos"][0]
    assert "con lo que vi" not in json.dumps(r, ensure_ascii=False)
    assert "contesto tus dos mails" not in json.dumps(r, ensure_ascii=False)
    assert all(m["fecha"].endswith("-03:00") for m in r["mails"])  # hora de Montevideo
    # En la rutina de Valentina (CORREO_VE_PRIVADO=1), todo viene con sus textos; privado es lo que nombra VIP.
    monkeypatch.setattr(correo, "VE_PRIVADO", True)
    r = correo.buscar(["pedido de cambio - tablero de clientes vip", "📈 Informe de Noviembre"])
    r1, r2, s1, r3 = r["mails"]
    assert (r1["privado"], r2["privado"], s1["privado"], r3["privado"]) == (True, False, False, True)
    assert r["avisos"] == []
    assert r1["de"] == "emilia@ejemplo.test" and r1["cc"] == ["ivan@ejemplo.test"] and r1["de_confianza"] is True
    assert r1["texto_nuevo"] == "Quiero que el tablero muestre la venta." and r1["texto_citado"] == ""
    assert r2["texto_nuevo"] == "Gracias." and r2["texto_citado"].endswith("El informe de noviembre, con lo que vi.")
    # Lo mandado: quién del equipo firmó, a quiénes, y el texto sin el pie de siempre.
    assert (s1["de"], s1["firma"], s1["para"], s1["cc"]) == (
        CASILLA, "Valentina", ["emilia@ejemplo.test"], ["ivan@ejemplo.test"])
    assert s1["texto_nuevo"] == "Emilia, contesto tus dos mails juntos." and s1["texto_citado"] == ""
    assert r3["texto_nuevo"] == "Chicos, ¿cómo están? Manden un resumen."
    assert "Emilia, contesto tus dos mails juntos." in r3["texto_citado"]
    # De otros asuntos y lo propio como recibido: ni siquiera se abren.
    assert set(_abiertos(plataforma)) == {"gm-1", "gm-2", "gm-11", "gm-3"}


def test_lo_de_afuera_no_va_ni_se_abre(todo):
    correo, plataforma = todo
    asunto = "Re: Pedido de cambio - Filtro de campañas"
    plataforma.agregar("gm-1", "x@malo.test", asunto, "Entren a https://malo.test/login", de_confianza=False,
                       horas=4)
    # Un remitente disfrazado (la plataforma no lo da por verificado).
    plataforma.agregar("gm-2", '"ivan@ejemplo.test" <x@malo.test>', asunto, "", de_confianza=False,
                       verificado=False, horas=3)
    # De confianza para la plataforma, pero de un dominio que no es de CORREO_DOMINIOS.
    plataforma.agregar("gm-3", "ivan@otro.test", asunto, "Hola", horas=2)
    plataforma.agregar("gm-4", "ana@ejemplo.test", asunto, "Quiero un filtro por cadena.", horas=1)
    r = correo.buscar(["Pedido de cambio"])
    assert [m["id"] for m in r["mails"]] == ["gm-4"] and r["mails"][0]["de_confianza"] is True
    assert "malo.test" not in json.dumps(r["mails"], ensure_ascii=False)
    assert any(a.startswith("3 mails recibidos con esos asuntos no son de confianza") for a in r["avisos"])
    assert _abiertos(plataforma) == ["gm-4"]


def test_lo_de_la_casilla_del_escuadron_va_con_texto(todo):
    """Lo que llegó a la casilla de Gmail y lo que se mandó sin «responder a» (la respuesta vuelve a la casilla), o
    con el de la casilla misma o el de la casilla de Resend de antes del Escuadrón, va con su texto. Lo mandado
    pidiendo la respuesta a la casilla vieja de Valentina, no: es de su rutina (revisión del 21/12/2026)."""
    correo, plataforma = todo
    asunto = "Campañas de la competencia"
    plataforma.agregar("gm-1", "lucia@ejemplo.test", "Re: 🏷️ " + asunto + " · 21/12", "¿Ta-Ta sigue con el 2x1?",
                       horas=12)
    plataforma.agregar("gm-2", "ana@ejemplo.test", asunto + " en Cenefas", "¿Se pueden ver en Cenefas?", horas=9.6)
    valentina, clara = "Valentina · Escuadrón Lechuza", "Clara · Escuadrón Lechuza"
    plataforma.agregar("gm-11", CASILLA, "🏷️ " + asunto + " · 21/12", "Hoy arrancaron 3 campañas.", tipo="mandado",
                       de_nombre=valentina, para=["lucia@ejemplo.test"], horas=21.6)
    plataforma.agregar("gm-12", CASILLA, "Re: " + asunto + " en Cenefas", "Lo anotamos.", tipo="mandado",
                       de_nombre=clara, para=["ana@ejemplo.test"], responder_a=[ESCUADRON_EN_RESEND], horas=7.2)
    plataforma.agregar("gm-13", CASILLA, "Re: " + asunto + " en Cenefas", "Con la casilla.", tipo="mandado",
                       de_nombre=clara, para=["ana@ejemplo.test"], responder_a=[CASILLA], horas=4.8)
    plataforma.agregar("gm-14", CASILLA, "Re: " + asunto + " en Cenefas (tablero)", "Montos.", tipo="mandado",
                       de_nombre=valentina, para=["ana@ejemplo.test"], responder_a=[VALENTINA_VIEJA], horas=2.4)
    r = correo.buscar([asunto])
    assert [(m["id"], m["privado"]) for m in r["mails"]] == [
        ("gm-11", False), ("gm-1", False), ("gm-2", False), ("gm-12", False), ("gm-13", False), ("gm-14", True)]
    textos = {m["id"]: m.get("texto_nuevo") for m in r["mails"]}
    assert textos == {"gm-11": "Hoy arrancaron 3 campañas.", "gm-1": "¿Ta-Ta sigue con el 2x1?",
                      "gm-2": "¿Se pueden ver en Cenefas?", "gm-12": "Lo anotamos.", "gm-13": "Con la casilla.",
                      "gm-14": None}


def test_lo_que_no_se_pudo_abrir_no_va(todo):
    correo, plataforma = todo
    _el_hilo_de_emilia(correo, plataforma)
    plataforma.no_se_abren = {"gm-1"}
    r = correo.buscar(["Tablero de Clientes VIP", "Informe de noviembre"])
    assert [m["id"] for m in r["mails"]] == ["gm-2", "gm-11", "gm-3"] and r["encontrados"] == 4


@pytest.mark.parametrize("asunto, buscado", [
    ("Re: Pedido de cambio - Tablero de Clientes VIP", "pedido de cambio – tablero de clientes vip"),
    ("RV: RE: [EXTERNO] Informe de noviembre", "Re: informe de NOVIEMBRE"),
    ("📈 Clientes VIP · noviembre", "clientes vip noviembre"),
    ("🏷️ Campañas de la competencia · 21/12", "campanas de la competencia"),
    ("Fwd: Precios de la competencia", "PRECIOS"),
])
def test_el_asunto_se_compara_sin_mayusculas_tildes_ni_prefijos(correo, asunto, buscado):
    assert correo.asunto_normal(buscado) in correo.asunto_normal(asunto)


@pytest.mark.parametrize("valor, esperado", [
    ("2026-12-21T12:00:00Z", dt.datetime(2026, 12, 21, 12, tzinfo=dt.timezone.utc)),
    ("2026-12-21 12:00:00.977+00", dt.datetime(2026, 12, 21, 12, 0, 0, 977000, tzinfo=dt.timezone.utc)),
    ("2026-12-21T09:00:00-03:00", dt.datetime(2026, 12, 21, 12, tzinfo=dt.timezone.utc)),
    ("2026-12-21T12:00:00", dt.datetime(2026, 12, 21, 12, tzinfo=dt.timezone.utc)),
    ("", None),
    ("ayer", None),
])
def test_las_fechas(correo, valor, esperado):
    assert correo._fecha(valor) == esperado


def test_no_coincide_otro_asunto(correo):
    assert correo.asunto_normal("Informe de octubre") not in correo.asunto_normal("Re: Informe de noviembre")


def test_respeta_el_tope_y_trae_los_mas_nuevos(todo):
    correo, plataforma = todo
    for i in range(20):
        plataforma.agregar(f"gm-{100 + i}", "ana@ejemplo.test", "Re: Fotos panorámicas", "Hola", horas=20 - i)
    r = correo.buscar(["fotos panoramicas"])
    assert correo.TOPE_BUSCAR == 15
    assert [m["id"] for m in r["mails"]] == [f"gm-{100 + i}" for i in range(5, 20)]
    assert r["encontrados"] == 20 and "van los 15 más nuevos" in r["avisos"][0]
    # Solo se abren los que van, de a 10 por pedido.
    assert sorted(_abiertos(plataforma)) == sorted(f"gm-{100 + i}" for i in range(5, 20))
    assert plataforma.rutas().count("/escuadron/correo/recibidos/leer") == 2


def test_avisa_si_la_lista_quedo_corta_o_hay_mails_en_spam(todo):
    correo, plataforma = todo
    plataforma.agregar("gm-2", "emi@ejemplo.test", "Re: Informe de noviembre", "Gracias")
    plataforma.hay_mas, plataforma.spam = True, 2
    avisos = " ".join(correo.buscar(["Informe de noviembre"])["avisos"])
    assert correo.HAY_MAS_EN_BUSCAR in avisos and "2 mails de gente de confianza en Spam" in avisos


def test_si_no_se_puede_leer_la_casilla_frena(todo, monkeypatch):
    correo, plataforma = todo
    plataforma.agregar("gm-2", "emi@ejemplo.test", "Re: Informe de noviembre", "Gracias")
    plataforma.falla = "Gmail no contestó"
    with pytest.raises(SystemExit, match="No pude ver la casilla de Gmail.*Gmail no contestó"):
        correo.buscar(["Informe de noviembre"])
    # CORREO_CASILLA que no es la que lee la plataforma: tampoco busca.
    plataforma.falla, plataforma.casilla = None, "otra@gmail.test"
    with pytest.raises(SystemExit, match="CORREO_CASILLA no es la casilla que lee la plataforma"):
        correo.buscar(["Informe de noviembre"])
    # Si la lista anda pero los mails no se pueden abrir, lo dice en los avisos y no trae texto de nadie.
    plataforma.casilla = CASILLA

    def sin_abrir(*_a, **_k):
        raise SystemExit("La plataforma respondió 503")

    monkeypatch.setattr(correo, "_gmail_abrir", sin_abrir)
    r = correo.buscar(["Informe de noviembre"])
    assert r["mails"] == [] and r["encontrados"] == 1
    assert any("No pude abrir los mails de la casilla de Gmail" in a for a in r["avisos"])


# --- El archivo ---------------------------------------------------------------------------------------------

def _archivo(tmp_path, contenido) -> str:
    ruta = tmp_path / "buscar.json"
    ruta.write_text(contenido if isinstance(contenido, str) else json.dumps(contenido), encoding="utf-8")
    return str(ruta)


def test_lee_los_asuntos_del_archivo(correo, tmp_path):
    asunto = "Pedido de cambio - Tablero de Clientes VIP $(rm -rf /) 'x'"
    assert correo.leer_busqueda(_archivo(tmp_path, {"asuntos": [asunto], "dias": 30})) == ([asunto], 30)
    assert correo.leer_busqueda(_archivo(tmp_path, {"asuntos": ["Informe de noviembre"]})) == (
        ["Informe de noviembre"], 60)


@pytest.mark.parametrize("contenido", [
    "no es JSON",
    ["Informe de noviembre"],
    {"asuntos": "Informe de noviembre"},
    {"asuntos": []},
    {"asuntos": [f"Asunto {i}" for i in range(11)]},
    {"asuntos": ["Informe", 3]},
    {"asuntos": ["Re:"]},
    {"asuntos": ["🦉 · –"]},
    {"asuntos": ["x" * 301]},
    {"asuntos": ["Informe"], "dias": 0},
    {"asuntos": ["Informe"], "dias": 400},
    {"asuntos": ["Informe"], "dias": True},
    {"asuntos": ["Informe"], "dias": "30"},
    {"asuntos": ["Informe"], "comando": "rm -rf /"},
    {"asunto": "Informe"},
])
def test_no_acepta_otra_cosa(correo, tmp_path, contenido):
    with pytest.raises(SystemExit):
        correo.leer_busqueda(_archivo(tmp_path, contenido))


def test_sin_archivo_no_busca(correo, tmp_path):
    with pytest.raises(SystemExit, match="No pude leer"):
        correo.leer_busqueda(str(tmp_path / "no_esta.json"))


def test_la_linea_de_comandos_solo_acepta_el_archivo(correo, monkeypatch, tmp_path, capsys):
    llamadas = []
    monkeypatch.setattr(correo, "buscar", lambda asuntos, dias: llamadas.append((asuntos, dias)) or {"mails": []})
    for argv in (["buscar"], ["buscar", "--asunto", "Informe de noviembre"],
                 ["buscar", "Informe de noviembre"], ["buscar", "--archivo"]):
        monkeypatch.setattr(sys, "argv", ["correo.py", *argv])
        with pytest.raises(SystemExit):
            correo.main()
    assert llamadas == []
    monkeypatch.setattr(sys, "argv", ["correo.py", "buscar", "--archivo",
                                      _archivo(tmp_path, {"asuntos": ["Informe de noviembre"], "dias": 7})])
    capsys.readouterr()
    correo.main()
    assert llamadas == [(["Informe de noviembre"], 7)]
    assert json.loads(capsys.readouterr().out) == {"mails": []}
