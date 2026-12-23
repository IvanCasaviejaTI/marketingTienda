"""Buscar mails del equipo por asunto (correo.py, 21/12/2026). Ivan: «si yo les digo "chicos, ¿cómo están?
manden un resumen de estos correos" y les pongo los asuntos de los correos, puedan contestar y hablar».

- busca en lo que recibió el equipo (cualquiera de sus casillas, del dominio de recepción) y en lo que mandó
  desde su casilla, sin importar mayúsculas, tildes, «Re:»/«RV:» ni etiquetas;
- nunca devuelve mails de afuera (otras casillas, otros remitentes de la cuenta de Resend);
- marca los privados (Clientes VIP, y todo lo de la casilla de Valentina aunque no diga VIP) y los devuelve
  sin texto, salvo en la rutina de Valentina (CORREO_VE_PRIVADO=1); lo de la casilla de la rutina y lo de la de
  campañas va con texto; respeta el tope (los más nuevos) y espera entre pedido y pedido (Resend deja 2 por
  segundo);
- los asuntos llegan en un archivo JSON: no se aceptan en el comando ni con otra forma.
Sin red: se reemplaza Resend."""
import datetime as dt
import importlib
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts"))

AHORA = dt.datetime.now(dt.timezone.utc)


def hace(dias: float) -> str:
    return (AHORA - dt.timedelta(days=dias)).isoformat().replace("+00:00", "Z")


@pytest.fixture
def correo(monkeypatch):
    monkeypatch.setenv("CORREO_RESPONDER_A", "agentes@recibe.test")
    monkeypatch.setenv("CORREO_CASILLA", "equipo@manda.test")
    monkeypatch.setenv("CORREO_DOMINIOS", "ejemplo.test")
    monkeypatch.setenv("CORREO_COPIA_SIEMPRE", "ivan@ejemplo.test")
    import correo as modulo
    modulo = importlib.reload(modulo)
    # Todo por Gmail (22/12/2026): estas pruebas son de la casilla de Resend de antes (la transición); la de Gmail
    # llega vacía (sus pruebas, en test_correo_dos_fuentes.py).
    monkeypatch.setattr(modulo, "_gmail_lista", lambda *a, **k: {"casilla": "", "hay_mas": False, "mails": []})
    return modulo


def _recibido(id_, de, para, asunto, dias, texto="", cabeceras=None):
    return {"id": id_, "from": de, "to": para, "subject": asunto, "created_at": hace(dias), "text": texto,
            "headers": cabeceras or {}, "authentication": {"dmarc": "pass"}}


def _resend(correo, monkeypatch, paginas_recibidos, paginas_mandados, detalles, falla=()):
    """Resend falso: las listas por página (ruta → respuesta) y el detalle de cada mail. Anota los pedidos y
    las pausas."""
    pedidos, pausas = [], []

    def pedir(metodo, ruta, cuerpo=None):
        assert metodo == "GET"
        pedidos.append(ruta)
        if any(ruta.startswith(f) for f in falla):
            raise SystemExit("Resend respondió 401: restricted_api_key")
        if ruta in paginas_recibidos:
            return paginas_recibidos[ruta]
        if ruta in paginas_mandados:
            return paginas_mandados[ruta]
        return detalles[ruta]

    monkeypatch.setattr(correo, "pedir", pedir)
    monkeypatch.setattr(correo.time, "sleep", pausas.append)
    return pedidos, pausas


def _el_hilo_de_emilia(correo):
    recibidos = {
        "/emails/receiving?limit=100": {"has_more": True, "data": [
            # Ivan suma al Escuadrón al hilo y pide el resumen (a la casilla del Escuadrón).
            {"id": "r3", "from": "Ivan <ivan@ejemplo.test>", "to": ["agentes@recibe.test"],
             "subject": "Re: Pedido de cambio – Tablero de Clientes VIP", "created_at": hace(0.1)},
            # Un mail que no es de esos asuntos.
            {"id": "r5", "from": "Ana <ana@ejemplo.test>", "to": ["agentes@recibe.test"], "subject": "Otra cosa",
             "created_at": hace(0.5)},
            # Uno que no llegó a ninguna casilla del equipo: de afuera.
            {"id": "r4", "from": "Beto <beto@ejemplo.test>", "to": ["alguien@otro-dominio.test"],
             "subject": "Pedido de cambio - Tablero de Clientes VIP", "created_at": hace(0.7)},
            # Lo que mandó el propio equipo vuelve como recibido: va con los mandados, no dos veces.
            {"id": "r6", "from": "Clara · Escuadrón Lechuza <equipo@manda.test>", "to": ["agentes@recibe.test"],
             "subject": "Re: Pedido de cambio - Tablero de Clientes VIP", "created_at": hace(0.9)},
            # Los dos mails de Emilia, a la casilla de Valentina (otra casilla del equipo, mismo dominio).
            {"id": "r2", "from": "Emilia <emilia@ejemplo.test>", "to": ["valentina@recibe.test"],
             "subject": "RE: [EXTERNO] Informe de noviembre", "created_at": hace(1.4)},
            {"id": "r1", "from": "Emilia <emilia@ejemplo.test>", "to": ["valentina@recibe.test"],
             "subject": "Pedido de cambio - Tablero de Clientes VIP", "created_at": hace(1.5)},
        ]},
        "/emails/receiving?limit=100&after=r1": {"has_more": True, "data": [
            # Más viejo que los días pedidos: no va, y no se sigue paginando.
            {"id": "r7", "from": "Emilia <emilia@ejemplo.test>", "to": ["valentina@recibe.test"],
             "subject": "Pedido de cambio - Tablero de Clientes VIP", "created_at": hace(90)},
        ]},
    }
    mandados = {
        "/emails?limit=100": {"has_more": False, "data": [
            {"id": "s1", "from": "Valentina · Escuadrón Lechuza <equipo@manda.test>",
             "subject": "Re: Informe de noviembre", "created_at": hace(1)},
            # Otro remitente de la misma cuenta de Resend (los avisos de la plataforma): de afuera.
            {"id": "s2", "from": "Core Tienda <avisos@plataforma.test>",
             "subject": "Pedido de cambio - Tablero de Clientes VIP", "created_at": hace(1.1)},
            {"id": "s3", "from": "Clara · Escuadrón Lechuza <equipo@manda.test>", "subject": "🌙 Otra cosa",
             "created_at": hace(1.2)},
        ]},
    }
    detalles = {
        "/emails/receiving/r1": _recibido(
            "r1", "Emilia <emilia@ejemplo.test>", ["valentina@recibe.test"],
            "Pedido de cambio - Tablero de Clientes VIP", 1.5, "Quiero que el tablero muestre la venta.",
            {"to": "Valentina <valentina@recibe.test>", "cc": "Ivan <ivan@ejemplo.test>"}),
        "/emails/receiving/r2": _recibido(
            "r2", "Emilia <emilia@ejemplo.test>", ["valentina@recibe.test"], "RE: [EXTERNO] Informe de noviembre",
            1.4, "Gracias.\n\nDe: Valentina · Escuadrón Lechuza <equipo@manda.test>\nAsunto: Informe de noviembre\n\n"
                 "El informe de noviembre, con lo que vi.",
            {"to": "valentina@recibe.test"}),
        "/emails/receiving/r3": _recibido(
            "r3", "Ivan <ivan@ejemplo.test>", ["agentes@recibe.test"],
            "Re: Pedido de cambio – Tablero de Clientes VIP", 0.1,
            "Chicos, ¿cómo están? Manden un resumen.\n\nEl lun, Valentina · Escuadrón Lechuza "
            "<equipo@manda.test> escribió:\n> Emilia, contesto tus dos mails juntos.",
            {"to": "Emilia <emilia@ejemplo.test>, agentes@recibe.test", "cc": "valentina@recibe.test"}),
        "/emails/s1": {"id": "s1", "from": "Valentina · Escuadrón Lechuza <equipo@manda.test>",
                       "to": ["Emilia <emilia@ejemplo.test>"], "cc": ["ivan@ejemplo.test"],
                       "reply_to": ["valentina@recibe.test"], "subject": "Re: Informe de noviembre",
                       "text": "Emilia, contesto tus dos mails juntos." + correo.PIE_SIEMPRE},
    }
    return recibidos, mandados, detalles


def test_busca_por_asunto_en_lo_recibido_y_lo_mandado(correo, monkeypatch):
    pedidos, _ = _resend(correo, monkeypatch, *_el_hilo_de_emilia(correo))
    r = correo.buscar(["pedido de cambio - tablero de clientes vip", "📈 Informe de Noviembre"])
    assert [(m["id"], m["tipo"]) for m in r["mails"]] == [
        ("r1", "recibido"), ("r2", "recibido"), ("s1", "mandado"), ("r3", "recibido")]  # del más viejo al más nuevo
    assert r["encontrados"] == 4 and r["dias"] == 60
    r1, r2, s1, r3 = r["mails"]
    # En la rutina del Escuadrón todo esto es privado: r1 y r3 nombran Clientes VIP; r2 llegó a la casilla de
    # Valentina y s1 se mandó con su «responder a», aunque no digan VIP (revisión del 21/12/2026).
    assert (r1["privado"], r2["privado"], s1["privado"], r3["privado"]) == (True, True, True, True)
    # Lo privado va solo con la cabecera: lo contesta Valentina.
    assert r1 == {"id": "r1", "tipo": "recibido", "fecha": r1["fecha"], "de": "emilia@ejemplo.test", "firma": "",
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
        "equipo@manda.test", "Valentina", ["emilia@ejemplo.test"], ["ivan@ejemplo.test"])
    assert s1["texto_nuevo"] == "Emilia, contesto tus dos mails juntos." and s1["texto_citado"] == ""
    assert r3["texto_nuevo"] == "Chicos, ¿cómo están? Manden un resumen."
    assert "Emilia, contesto tus dos mails juntos." in r3["texto_citado"]
    # De afuera, de otros asuntos, lo propio y lo viejo: ni siquiera se abren.
    for id_ in ("receiving/r4", "receiving/r5", "receiving/r6", "receiving/r7", "s2", "s3"):
        assert f"/emails/{id_}" not in pedidos
    assert json.dumps(r, ensure_ascii=False).count("plataforma.test") == 0


def test_lo_de_la_casilla_de_la_rutina_y_lo_de_campanas_va_con_texto(correo, monkeypatch):
    """Lo que llegó a la casilla de la rutina o a la vieja de campañas (desde el 21/12/2026, parte de la casilla de la
    rutina), y lo que se mandó pidiendo la
    respuesta a una de esas dos, va con su texto. Lo mandado sin decir a qué casilla se responde, no: no se sabe de
    qué rutina es (revisión del 21/12/2026)."""
    asunto = "Campañas de la competencia"
    recibidos = {"/emails/receiving?limit=100": {"has_more": False, "data": [
        {"id": "c1", "from": "Lucía <lucia@ejemplo.test>", "to": ["campanas@recibe.test"],
         "subject": "Re: 🏷️ " + asunto + " · 21/12", "created_at": hace(0.5)},
        {"id": "a1", "from": "Ana <ana@ejemplo.test>", "to": ["agentes@recibe.test"],
         "subject": asunto + " en Cenefas", "created_at": hace(0.4)},
    ]}}
    clara = "Clara · Escuadrón Lechuza <equipo@manda.test>"
    mandados = {"/emails?limit=100": {"has_more": False, "data": [
        {"id": "s1", "from": "Valentina · Escuadrón Lechuza <equipo@manda.test>",
         "subject": "🏷️ " + asunto + " · 21/12", "created_at": hace(0.9)},
        {"id": "s2", "from": clara, "subject": "Re: " + asunto + " en Cenefas", "created_at": hace(0.3)},
        {"id": "s3", "from": clara, "subject": "Re: " + asunto + " en Cenefas", "created_at": hace(0.2)},
    ]}}
    detalles = {
        "/emails/receiving/c1": _recibido("c1", "Lucía <lucia@ejemplo.test>", ["campanas@recibe.test"],
                                          "Re: 🏷️ " + asunto + " · 21/12", 0.5, "¿Ta-Ta sigue con el 2x1?",
                                          {"to": "campanas@recibe.test"}),
        "/emails/receiving/a1": _recibido("a1", "Ana <ana@ejemplo.test>", ["agentes@recibe.test"],
                                          asunto + " en Cenefas", 0.4, "¿Se pueden ver en Cenefas?",
                                          {"to": "agentes@recibe.test"}),
        "/emails/s1": {"id": "s1", "from": "Valentina · Escuadrón Lechuza <equipo@manda.test>",
                       "to": ["lucia@ejemplo.test"], "reply_to": ["campanas@recibe.test"],
                       "subject": "🏷️ " + asunto + " · 21/12", "text": "Hoy arrancaron 3 campañas."},
        "/emails/s2": {"id": "s2", "from": clara, "to": ["ana@ejemplo.test"], "reply_to": "agentes@recibe.test",
                       "subject": "Re: " + asunto + " en Cenefas", "text": "Lo anotamos."},
        "/emails/s3": {"id": "s3", "from": clara, "to": ["ana@ejemplo.test"],
                       "subject": "Re: " + asunto + " en Cenefas", "text": "Sin «responder a»."},
    }
    _resend(correo, monkeypatch, recibidos, mandados, detalles)
    r = correo.buscar([asunto])
    assert [(m["id"], m["privado"]) for m in r["mails"]] == [
        ("s1", False), ("c1", False), ("a1", False), ("s2", False), ("s3", True)]
    textos = {m["id"]: m.get("texto_nuevo") for m in r["mails"]}
    assert textos == {"s1": "Hoy arrancaron 3 campañas.", "c1": "¿Ta-Ta sigue con el 2x1?",
                      "a1": "¿Se pueden ver en Cenefas?", "s2": "Lo anotamos.", "s3": None}


def test_si_el_detalle_dice_que_no_llego_al_equipo_no_va(correo, monkeypatch):
    recibidos, mandados, detalles = _el_hilo_de_emilia(correo)
    detalles["/emails/receiving/r1"].update(to=["alguien@otro-dominio.test"],
                                            headers={"to": "alguien@otro-dominio.test"})
    detalles["/emails/s1"]["from"] = "Otro <otro@manda.test>"
    _resend(correo, monkeypatch, recibidos, mandados, detalles)
    r = correo.buscar(["Tablero de Clientes VIP", "Informe de noviembre"])
    assert [m["id"] for m in r["mails"]] == ["r2", "r3"]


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
def test_las_fechas_de_resend(correo, valor, esperado):
    assert correo._fecha(valor) == esperado


def test_no_coincide_otro_asunto(correo):
    assert correo.asunto_normal("Informe de octubre") not in correo.asunto_normal("Re: Informe de noviembre")


def test_respeta_el_tope_y_trae_los_mas_nuevos(correo, monkeypatch):
    lista = [{"id": f"m{i:02d}", "from": "Ana <ana@ejemplo.test>", "to": ["agentes@recibe.test"],
              "subject": "Re: Fotos panorámicas", "created_at": hace(20 - i)} for i in range(20)]
    detalles = {f"/emails/receiving/{m['id']}": {**m, "text": "Hola", "headers": {},
                                                 "authentication": {"dmarc": "pass"}} for m in lista}
    pedidos, _ = _resend(correo, monkeypatch, {"/emails/receiving?limit=100": {"has_more": False, "data": lista}},
                         {"/emails?limit=100": {"has_more": False, "data": []}}, detalles)
    r = correo.buscar(["fotos panoramicas"])
    assert correo.TOPE_BUSCAR == 15
    assert [m["id"] for m in r["mails"]] == [f"m{i:02d}" for i in range(5, 20)]
    assert r["encontrados"] == 20 and "van los 15 más nuevos" in r["avisos"][0]
    assert sum(p.startswith("/emails/receiving/") for p in pedidos) == 15  # solo se abren los que van


def test_espera_entre_pedido_y_pedido(correo, monkeypatch):
    pedidos, pausas = _resend(correo, monkeypatch, *_el_hilo_de_emilia(correo))
    correo.buscar(["Tablero de Clientes VIP", "Informe de noviembre"])
    assert len(pedidos) == 7  # 2 páginas de recibidos, 1 de mandados y 4 mails
    assert len(pausas) == len(pedidos) - 1 and all(p >= 0.5 for p in pausas)  # nunca más de 2 por segundo


def test_si_no_deja_ver_lo_mandado_sigue_con_lo_recibido(correo, monkeypatch):
    _resend(correo, monkeypatch, *_el_hilo_de_emilia(correo), falla=("/emails?",))
    r = correo.buscar(["Tablero de Clientes VIP", "Informe de noviembre"])
    assert [m["id"] for m in r["mails"]] == ["r1", "r2", "r3"]
    assert "No pude ver los mails mandados" in r["avisos"][0]
    # Con las dos listas de Resend caídas sigue con la casilla de Gmail (22/12/2026); si tampoco se puede leer Gmail,
    # no hay nada que mirar: frena.
    _resend(correo, monkeypatch, *_el_hilo_de_emilia(correo), falla=("/emails?", "/emails/receiving?"))
    assert correo.buscar(["Informe de noviembre"])["mails"] == []

    def sin_gmail(*_a, **_k):
        raise SystemExit("La plataforma respondió 503")

    monkeypatch.setattr(correo, "_gmail_lista", sin_gmail)
    with pytest.raises(SystemExit, match="Gmail.*recibidos.*mandados"):
        correo.buscar(["Informe de noviembre"])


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


# --- Con la casilla de Gmail (CORREO_ENVIO=plataforma, 21/12/2026) ------------------------------------------
# Revisión del 21/12/2026: lo de antes salió de la casilla vieja y lo nuevo no pasa por Resend. Mirando solo
# CORREO_CASILLA, `buscar` no traía nada de lo que dijo el equipo, y no avisaba.

VIEJA = "agentes.tienda@tenovastudio.com"


@pytest.fixture
def con_gmail(monkeypatch):
    monkeypatch.setenv("CORREO_RESPONDER_A", "agentes@recibe.test")
    monkeypatch.setenv("CORREO_CASILLA", "escuadron@gmail.test")
    monkeypatch.setenv("CORREO_ENVIO", "plataforma")
    monkeypatch.setenv("CORREO_DOMINIOS", "ejemplo.test")
    monkeypatch.setenv("CORREO_COPIA_SIEMPRE", "ivan@ejemplo.test")
    import correo as modulo
    modulo = importlib.reload(modulo)
    # Todo por Gmail (22/12/2026): estas pruebas son de la casilla de Resend de antes (la transición); la de Gmail
    # llega vacía (sus pruebas, en test_correo_dos_fuentes.py).
    monkeypatch.setattr(modulo, "_gmail_lista", lambda *a, **k: {"casilla": "", "hay_mas": False, "mails": []})
    yield modulo
    monkeypatch.delenv("CORREO_ENVIO")
    monkeypatch.delenv("CORREO_CASILLA")
    importlib.reload(modulo)


def _lo_que_mando_la_casilla_vieja(correo):
    asunto = "Informe de noviembre"
    valentina = f"Valentina · Escuadrón Lechuza <{VIEJA}>"
    recibidos = {"/emails/receiving?limit=100": {"has_more": False, "data": []}}
    mandados = {"/emails?limit=100": {"has_more": False, "data": [
        {"id": "s1", "from": valentina, "subject": "Re: " + asunto, "created_at": hace(2)},
        # Otro remitente de la cuenta de Resend (los avisos de la plataforma): sigue sin ir.
        {"id": "s2", "from": "Core Tienda <avisos@plataforma.test>", "subject": asunto, "created_at": hace(1)},
    ]}}
    detalles = {"/emails/s1": {"id": "s1", "from": valentina, "to": ["emilia@ejemplo.test"],
                               "cc": ["ivan@ejemplo.test"], "reply_to": ["agentes@recibe.test"],
                               "subject": "Re: " + asunto, "text": "Emilia, va el informe." + correo.PIE_SIEMPRE}}
    return recibidos, mandados, detalles


def test_con_la_casilla_de_gmail_trae_lo_que_el_equipo_mando_antes(con_gmail, monkeypatch):
    correo = con_gmail
    pedidos, _ = _resend(correo, monkeypatch, *_lo_que_mando_la_casilla_vieja(correo))
    r = correo.buscar(["Informe de noviembre"])
    assert [(m["id"], m["tipo"]) for m in r["mails"]] == [("s1", "mandado")]
    s1 = r["mails"][0]
    assert (s1["de"], s1["firma"], s1["privado"]) == (VIEJA, "Valentina", False)
    assert s1["texto_nuevo"] == "Emilia, va el informe."
    assert "/emails/s2" not in pedidos


def test_si_no_se_pudo_leer_gmail_avisa_que_lo_mandado_despues_no_esta_en_resend(con_gmail, monkeypatch):
    """Desde el 22/12/2026 lo mandado por la plataforma se ve en la casilla de Gmail: el aviso va solo si Gmail no se
    pudo leer."""
    correo = con_gmail
    _resend(correo, monkeypatch, *_lo_que_mando_la_casilla_vieja(correo))
    assert correo.buscar(["Informe de noviembre"])["avisos"] == []

    def sin_gmail(*_a, **_k):
        raise SystemExit("La plataforma respondió 503")

    monkeypatch.setattr(correo, "_gmail_lista", sin_gmail)
    avisos = correo.buscar(["Informe de noviembre"])["avisos"]
    assert len(avisos) == 2 and "casilla de Gmail" in avisos[0]
    assert "21/12/2026" in avisos[1] and "plataforma" in avisos[1]
    assert "texto_citado" in avisos[1]  # dónde está lo que dijo el equipo después: citado en las respuestas


def test_por_resend_no_hay_aviso_de_la_plataforma(correo, monkeypatch):
    _resend(correo, monkeypatch, *_lo_que_mando_la_casilla_vieja(correo))
    r = correo.buscar(["Informe de noviembre"])
    assert [m["id"] for m in r["mails"]] == ["s1"]  # la casilla vieja es del equipo también por Resend
    assert r["avisos"] == []
