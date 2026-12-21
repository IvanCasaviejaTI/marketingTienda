"""Una sola casilla del equipo, también para las campañas (Ivan, 21/12/2026: «es cualquiera que haya 3 casillas,
cuando el Escuadrón es el que se encarga de todo»).

- El mail diario de campañas pide la respuesta a la casilla del Escuadrón (también por el buzón de salida de la
  plataforma, CORREO_ENVIO=plataforma).
- Lo que contesten lo lee el turno de correo (`de_campanas`) y lo contesta como Valentina, a todos los del hilo.
  La rutina de campañas ya no lee respuestas: el skill lo dice.
- La casilla vieja de campañas (campanas@ del dominio de recepción) es parte de la del Escuadrón: lo que todavía
  llegue ahí (hilos viejos) el turno de correo lo lee y lo contesta sin ninguna variable, y nunca la suma a una
  respuesta. Ya no es una casilla «compartida» aparte.
- Lo de Clientes VIP sigue igual: si una respuesta a las campañas nombra VIP, la contesta Valentina desde su rutina.

Datos inventados (casillas de prueba). Sin red: se reemplaza el pedido a Resend y a la plataforma."""
import datetime as dt
import importlib
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts"))
SKILL_CAMPANAS = RAIZ / ".claude" / "skills" / "campanas-competencia" / "SKILL.md"
SKILL_CORREO = RAIZ / ".claude" / "skills" / "correo-del-equipo" / "SKILL.md"

ESCUADRON = "agentes@entrada.test"
CAMPANAS = "campanas@entrada.test"  # la casilla vieja de campañas
VALENTINA = "valentina@entrada.test"  # la casilla vieja de Valentina (Clientes VIP)
ASUNTO = "Re: 🏷️ Campañas de la competencia · 21/12"
CITA_GMAIL = ("\n\nEl lun, 21 dic 2026 a las 8:40, Valentina · Escuadrón Lechuza <equipo@manda.test> escribió:\n"
              "> Hoy arrancó el 2x1 de Ta-Ta.\n> 📌 Siguen vigentes\n> - Disco: lunes 15% Santander\n"
              "> ¿Querés ver primero lo tuyo? Entrá a Mi competencia <https://core-tienda.example/mi-competencia>")


def _texto(ruta: Path) -> str:
    return " ".join(ruta.read_text(encoding="utf-8").split())


def _recibido(id_, de, para, cc, asunto, texto, cabeceras, dmarc="pass"):
    ahora = dt.datetime.now(dt.timezone.utc).isoformat()
    return {"id": id_, "from": de, "to": para, "cc": cc, "subject": asunto, "created_at": ahora, "text": texto,
            "headers": cabeceras, "message_id": f"<{id_}@x>", "authentication": {"dmarc": dmarc}}


def _mails():
    """Lucía responde el mail de hoy (a la casilla del Escuadrón) y Pedro uno viejo (a la vieja de campañas); Emilia
    le escribe a la casilla vieja de Valentina; Ana nombra Clientes VIP en una respuesta a las campañas."""
    return [
        _recibido("m1", "Lucía <lucia@ejemplo.test>", [ESCUADRON], None, ASUNTO, "¿Ta-Ta sigue con el 2x1?" + CITA_GMAIL,
                  {"to": ESCUADRON, "cc": "ivan@ejemplo.test, Pedro <pedro@ejemplo.test>"}),
        _recibido("m2", "Pedro <pedro@ejemplo.test>", [CAMPANAS], None, "Re: 🏷️ Campañas de la competencia · 12/12",
                  "¿Esa de Disco terminó?", {"to": CAMPANAS, "cc": "lucia@ejemplo.test, ivan@ejemplo.test"}),
        _recibido("m3", "Emilia <emilia@ejemplo.test>", [VALENTINA], None, "Pedido del tablero", "¿Y lo del tablero?",
                  {"to": VALENTINA}),
        _recibido("m4", "Ana <ana@ejemplo.test>", [ESCUADRON], None, ASUNTO,
                  "¿Se puede bajar a Excel, como en Clientes VIP?" + CITA_GMAIL, {"to": ESCUADRON}),
    ]


def _correo(monkeypatch, responder_a=ESCUADRON, ve_privado=None):
    monkeypatch.setenv("CORREO_RESPONDER_A", responder_a)
    monkeypatch.setenv("CORREO_CASILLA", "equipo@manda.test")
    monkeypatch.setenv("CORREO_DOMINIOS", "ejemplo.test")
    monkeypatch.setenv("CORREO_COPIA_SIEMPRE", "ivan@ejemplo.test")
    monkeypatch.delenv("CORREO_CASILLAS_COMPARTIDAS", raising=False)
    monkeypatch.delenv("CORREO_CASILLA_VIEJA", raising=False)
    monkeypatch.delenv("CORREO_ENVIO", raising=False)
    if ve_privado:
        monkeypatch.setenv("CORREO_VE_PRIVADO", "1")
    else:
        monkeypatch.delenv("CORREO_VE_PRIVADO", raising=False)
    import correo
    correo = importlib.reload(correo)
    recibidos = {m["id"]: m for m in _mails()}
    enviados = []

    def pedir(metodo, ruta, cuerpo=None):
        if ruta.startswith("/emails/receiving?"):
            return {"data": [{k: m[k] for k in ("id", "from", "to", "cc", "subject", "created_at")}
                             for m in recibidos.values()]}
        if ruta.startswith("/emails/receiving/"):
            return recibidos[ruta.rsplit("/", 1)[1]]
        enviados.append(cuerpo)
        return {"id": "nuevo"}

    monkeypatch.setattr(correo, "pedir", pedir)
    monkeypatch.setattr(correo.time, "sleep", lambda s: None)
    return correo, enviados


def test_el_mail_de_campanas_pide_la_respuesta_a_la_casilla_del_escuadron(monkeypatch):
    correo, enviados = _correo(monkeypatch)
    correo.enviar(["lucia@ejemplo.test"], [], "🏷️ Campañas de la competencia · 21/12", "Hola",
                  nombre="Valentina", permitidos=["lucia@ejemplo.test", "ivan@ejemplo.test"])
    assert enviados[0]["reply_to"] == [ESCUADRON] and enviados[0]["cc"] == ["ivan@ejemplo.test"]
    assert not correo.es_privado(enviados[0]["subject"], enviados[0]["text"])
    # Por el buzón de salida de la plataforma, igual.
    monkeypatch.setattr(correo, "ENVIO", "plataforma")
    plataforma = []
    monkeypatch.setattr(correo, "enviar_por_la_plataforma", lambda cuerpo: plataforma.append(cuerpo) or "p-1")
    correo.enviar(["lucia@ejemplo.test"], [], "🏷️ Campañas de la competencia · 21/12", "Hola",
                  nombre="Valentina", permitidos=["lucia@ejemplo.test", "ivan@ejemplo.test"])
    assert plataforma[0]["reply_to"] == [ESCUADRON] and plataforma[0]["nombre"] == "Valentina · Escuadrón Lechuza"
    # La lista de la rutina sigue cuidando el mail del día.
    with pytest.raises(SystemExit, match="--permitidos"):
        correo.enviar(["otro@ejemplo.test"], [], "🏷️ Campañas", "Hola", nombre="Valentina",
                      permitidos=["lucia@ejemplo.test", "ivan@ejemplo.test"])


def test_el_turno_de_correo_lee_las_respuestas_en_su_casilla_y_en_la_vieja_de_campanas(monkeypatch, tmp_path):
    correo, _ = _correo(monkeypatch)
    leidos = {m["id"]: m for m in correo.leer(str(tmp_path / "procesados.txt"), 14)}
    # La de Valentina no es suya (es de su rutina de Clientes VIP); las dos de campañas sí, sin ninguna variable.
    assert set(leidos) == {"m1", "m2", "m4"}
    for id_ in ("m1", "m2"):
        assert leidos[id_]["de_campanas"] is True and leidos[id_]["privado"] is False
        assert leidos[id_]["otras_casillas"] == []
    assert "2x1 de Ta-Ta" in leidos["m1"]["texto_citado"] and leidos["m1"]["responde_a"] == "Valentina"
    # La que nombra Clientes VIP: privada, la contesta Valentina desde su rutina.
    assert leidos["m4"]["privado"] is True and leidos["m4"]["de_campanas"] is True
    assert correo._casillas_compartidas() == set() and correo._mis_casillas() == {ESCUADRON, CAMPANAS}


def test_lo_contesta_valentina_a_todos_los_del_hilo_sin_la_casilla_vieja(monkeypatch):
    correo, enviados = _correo(monkeypatch)
    correo.responder("m1", "Sí: sigue en el primer lugar del carrusel de Ta-Ta.", "Valentina")
    e = enviados[-1]
    assert e["from"].startswith("Valentina · Escuadrón Lechuza <")
    assert e["to"] == ["lucia@ejemplo.test"] and e["cc"] == ["ivan@ejemplo.test", "pedro@ejemplo.test"]
    assert e["reply_to"] == [ESCUADRON] and e["headers"]["In-Reply-To"] == "<m1@x>"
    assert e["subject"] == ASUNTO
    # Un hilo viejo, a la casilla vieja de campañas: a todos los del hilo, sin ella, y lo que contesten vuelve a la
    # del Escuadrón.
    correo.responder("m2", "Terminó el viernes 19.", "Valentina")
    e = enviados[-1]
    assert e["to"] == ["pedro@ejemplo.test"] and e["cc"] == ["lucia@ejemplo.test", "ivan@ejemplo.test"]
    assert CAMPANAS not in e["to"] + e["cc"] and e["reply_to"] == [ESCUADRON]
    assert correo.ver("m2")["id"] == "m2"
    # Lo de la casilla vieja de Valentina no: es de su rutina.
    with pytest.raises(SystemExit, match="no llegó a tu casilla"):
        correo.responder("m3", "Hola", "Valentina")
    # Lo que nombra Clientes VIP tampoco: lo contesta Valentina desde su rutina, a todos los del hilo.
    with pytest.raises(SystemExit, match="lo contesta Valentina"):
        correo.responder("m4", "Sí, el Excel va adjunto.", "Valentina")


def test_la_rutina_de_clientes_vip_ve_lo_de_campanas_y_contesta_solo_lo_de_vip(monkeypatch, tmp_path):
    correo, enviados = _correo(monkeypatch, ESCUADRON, ve_privado=True)
    leidos = {m["id"]: m for m in correo.leer(str(tmp_path / "procesados.txt"), 14, del_equipo=True)}
    # Le llega todo lo de la casilla del Escuadrón (también la vieja de campañas): lo que no es de VIP no es suyo en
    # esa rutina (lo dice su skill); lo de VIP sí.
    assert leidos["m1"]["privado"] is False and leidos["m2"]["privado"] is False
    assert leidos["m4"]["privado"] is True and "2x1 de Ta-Ta" in leidos["m4"]["texto_citado"]
    correo.responder("m4", "Sí: el Excel va adjunto todos los días.", "Valentina", privado=True)
    assert enviados[-1]["to"] == ["ana@ejemplo.test"] and enviados[-1]["reply_to"] == [ESCUADRON]


@pytest.mark.parametrize("asunto, texto", [
    ("Re: 🏷️ Campañas de la competencia · 08/12", "Gracias"),
    ("RV: [EXTERNO] 🏷️ Campañas de la competencia · 15/12 · con la presentación de GDU", ""),
    ("RE: ⚠️ Campañas · 08/12: falta algo", "¿Qué pasó con Mosca?"),
    ("Una consulta", "¿Y esto?\n\n________________________________\nDe: Valentina · Escuadrón Lechuza\n"
                     "Asunto: 🏷️ Campañas de la competencia · 08/12\n\nHoy arrancaron 3."),
    ("Una consulta", "¿Y Ta-Ta?" + CITA_GMAIL),
])
def test_se_reconoce_la_respuesta_a_las_campanas(monkeypatch, asunto, texto):
    correo, _ = _correo(monkeypatch)
    assert correo.es_de_campanas(asunto, texto) is True


@pytest.mark.parametrize("asunto, texto", [
    ("Re: 🌙 Filtros al día · 21/12", "Arreglamos Mi competencia. PR #230"),
    ("Campañas de Navidad para Cenefas", "¿Se puede armar la cenefa?"),
    ("Re: 📊 Precios de la competencia · 15/12", "Gracias, ¿y Ta-Ta?"),
    ("Pedido del tablero", "Sumen la frecuencia de compra."),
])
def test_no_marca_lo_que_no_es_de_campanas(monkeypatch, asunto, texto):
    correo, _ = _correo(monkeypatch)
    assert correo.es_de_campanas(asunto, texto) is False


def test_los_skills_dicen_que_las_contesta_el_turno_de_correo():
    campanas, correo = _texto(SKILL_CAMPANAS), _texto(SKILL_CORREO)
    # La rutina de campañas solo manda, con la casilla del Escuadrón.
    assert "**Esta rutina no lee ni contesta respuestas: solo manda el mail del día**" in campanas
    assert "<casilla de campañas>" not in campanas and campanas.count("CORREO_RESPONDER_A=<casilla del Escuadrón>") == 2
    assert "$C leer" not in campanas and "CORREO_CASILLAS_COMPARTIDAS" not in campanas
    # El turno de correo contesta como Valentina, con lo que dice el skill de campañas.
    assert "$PC bajar --destino $CA --tope 0 --sin-oficina" in campanas
    assert "--nombre Valentina --procesados $P" in campanas
    assert "## Las respuestas a las campañas" in correo and "| `de_campanas` |" in correo
    assert "**Contesta Valentina** (`--nombre Valentina`), con el skill `campanas-competencia`, paso 5" in correo
    assert "**La de campañas también se unificó**" in correo
    for ruta in (SKILL_CAMPANAS, SKILL_CORREO, RAIZ / ".claude" / "agents" / "valentina-economista.md",
                 RAIZ / "docs" / "equipo-nocturno" / "CONTEXTO.md", RAIZ / "docs" / "equipo-nocturno" / "README.md"):
        assert "se va a unificar" not in _texto(ruta), ruta.name
