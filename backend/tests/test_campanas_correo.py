"""Una sola casilla del equipo, también para las campañas (Ivan, 21/12/2026: «es cualquiera que haya 3 casillas,
cuando el Escuadrón es el que se encarga de todo»).

- El mail diario de campañas sale por el buzón de salida de la plataforma, sin «responder a»: lo que contesten
  vuelve a la casilla de Gmail del Escuadrón (Resend está apagado desde el 30/12/2026).
- Lo que contesten lo lee el turno de correo (`de_campanas`) y lo contesta como Valentina, a todos los del hilo.
  La rutina de campañas ya no lee respuestas: el skill lo dice.
- La casilla de Resend de antes del Escuadrón, si sigue en un hilo viejo, no vuelve privado el mail y nunca va en
  una respuesta.
- Lo de Clientes VIP sigue igual: si una respuesta a las campañas nombra VIP, la contesta Valentina desde su rutina.
- `marcar --de` suma otra lista de procesados (lo que ya contestó otra rutina no se vuelve a contestar).

Datos inventados (casillas de prueba). Sin red: la plataforma es de mentira (correo_gmail_falso)."""
import sys
from pathlib import Path

import pytest

from correo_gmail_falso import CASILLA, RAIZ, armar, cargar

SKILL_CAMPANAS = RAIZ / ".claude" / "skills" / "campanas-competencia" / "SKILL.md"
SKILL_CORREO = RAIZ / ".claude" / "skills" / "correo-del-equipo" / "SKILL.md"

ESCUADRON_EN_RESEND = "agentes@entrada.resend.app"  # la casilla de Resend de antes del Escuadrón, en hilos viejos
ASUNTO = "Re: 🏷️ Campañas de la competencia · 21/12"
CITA_GMAIL = ("\n\nEl lun, 21 dic 2026 a las 8:40, Valentina · Escuadrón Lechuza <equipo@manda.test> escribió:\n"
              "> Hoy arrancó el 2x1 de Ta-Ta.\n> 📌 Siguen vigentes\n> - Disco: lunes 15% Santander\n"
              "> ¿Querés ver primero lo tuyo? Entrá a Mi competencia <https://core-tienda.example/mi-competencia>")


def _texto(ruta: Path) -> str:
    return " ".join(ruta.read_text(encoding="utf-8").split())


def _correo(monkeypatch, ve_privado=False):
    """correo.py con la casilla de Gmail y estas respuestas a las campañas: Lucía responde el mail de hoy, Pedro uno
    viejo (con la casilla de Resend de antes del Escuadrón en copia) y Ana nombra Clientes VIP."""
    correo, plataforma = armar(monkeypatch, CORREO_VE_PRIVADO="1" if ve_privado else None)
    plataforma.agregar("gm-1", "lucia@ejemplo.test", ASUNTO, "¿Ta-Ta sigue con el 2x1?" + CITA_GMAIL,
                       message_id="<m1@x>", cc=["ivan@ejemplo.test", "Pedro <pedro@ejemplo.test>"], horas=3)
    plataforma.agregar("gm-2", "pedro@ejemplo.test", "Re: 🏷️ Campañas de la competencia · 12/12",
                       "¿Esa de Disco terminó?", message_id="<m2@x>", para=[ESCUADRON_EN_RESEND, CASILLA],
                       cc=["lucia@ejemplo.test", "ivan@ejemplo.test"], horas=2)
    plataforma.agregar("gm-4", "ana@ejemplo.test", ASUNTO, "¿Se puede bajar a Excel, como en Clientes VIP?" + CITA_GMAIL,
                       message_id="<m4@x>", horas=1)
    return correo, plataforma


def test_el_mail_de_campanas_sale_por_la_plataforma_sin_responder_a(monkeypatch):
    correo, plataforma = _correo(monkeypatch)
    correo.enviar(["lucia@ejemplo.test"], [], "🏷️ Campañas de la competencia · 21/12", "Hola",
                  nombre="Valentina", permitidos=["lucia@ejemplo.test", "ivan@ejemplo.test"])
    (e,) = plataforma.enviados
    assert e["nombre"] == "Valentina · Escuadrón Lechuza" and e["cc"] == ["ivan@ejemplo.test"]
    # Sin «responder a»: lo que contesten vuelve a la casilla de Gmail del Escuadrón.
    assert "reply_to" not in e
    assert not correo.es_privado(e["asunto"], e["texto"])
    # La lista de la rutina sigue cuidando el mail del día.
    with pytest.raises(SystemExit, match="--permitidos"):
        correo.enviar(["otro@ejemplo.test"], [], "🏷️ Campañas", "Hola", nombre="Valentina",
                      permitidos=["lucia@ejemplo.test", "ivan@ejemplo.test"])
    assert len(plataforma.enviados) == 1


def test_el_turno_de_correo_lee_las_respuestas_en_su_casilla(monkeypatch, tmp_path):
    correo, _ = _correo(monkeypatch)
    leidos = {m["id"]: m for m in correo.leer(str(tmp_path / "procesados.txt"), 14)}
    assert set(leidos) == {"gm-1", "gm-2", "gm-4"}
    for id_ in ("gm-1", "gm-2"):
        assert leidos[id_]["de_campanas"] is True and leidos[id_]["privado"] is False
        # La casilla de Resend de antes del Escuadrón no es «otra casilla del equipo»: no lo vuelve privado.
        assert leidos[id_]["otras_casillas"] == []
    assert "2x1 de Ta-Ta" in leidos["gm-1"]["texto_citado"] and leidos["gm-1"]["responde_a"] == "Valentina"
    # La que nombra Clientes VIP: privada, la contesta Valentina desde su rutina.
    assert leidos["gm-4"]["privado"] is True and leidos["gm-4"]["de_campanas"] is True
    assert correo._mis_casillas() == {CASILLA}


def test_lo_contesta_valentina_a_todos_los_del_hilo(monkeypatch):
    correo, plataforma = _correo(monkeypatch)
    correo.responder("gm-1", "Sí: sigue en el primer lugar del carrusel de Ta-Ta.", "Valentina")
    e = plataforma.enviados[-1]
    assert e["nombre"] == "Valentina · Escuadrón Lechuza"
    assert e["para"] == ["lucia@ejemplo.test"] and e["cc"] == ["ivan@ejemplo.test", "pedro@ejemplo.test"]
    assert "reply_to" not in e and e["cabeceras"]["In-Reply-To"] == "<m1@x>"
    assert e["asunto"] == ASUNTO
    # Un hilo viejo con la casilla de Resend de antes: a todos los del hilo, sin ella ni la de Gmail.
    correo.responder("gm-2", "Terminó el viernes 19.", "Valentina")
    e = plataforma.enviados[-1]
    assert e["para"] == ["pedro@ejemplo.test"] and e["cc"] == ["lucia@ejemplo.test", "ivan@ejemplo.test"]
    assert ESCUADRON_EN_RESEND not in e["para"] + e["cc"] and CASILLA not in e["para"] + e["cc"]
    assert correo.ver("gm-2")["id"] == "gm-2"
    # Lo que nombra Clientes VIP no: lo contesta Valentina desde su rutina, a todos los del hilo.
    with pytest.raises(SystemExit, match="lo contesta Valentina"):
        correo.responder("gm-4", "Sí, el Excel va adjunto.", "Valentina")
    assert len(plataforma.enviados) == 2


def test_la_rutina_de_clientes_vip_ve_lo_de_campanas_y_contesta_solo_lo_de_vip(monkeypatch, tmp_path):
    correo, plataforma = _correo(monkeypatch, ve_privado=True)
    leidos = {m["id"]: m for m in correo.leer(str(tmp_path / "procesados.txt"), 14)}
    # Le llega todo lo de la casilla del Escuadrón: lo que no es de VIP no es suyo en esa rutina (lo dice su skill);
    # lo de VIP sí, con lo citado.
    assert leidos["gm-1"]["privado"] is False and leidos["gm-2"]["privado"] is False
    assert leidos["gm-4"]["privado"] is True and "2x1 de Ta-Ta" in leidos["gm-4"]["texto_citado"]
    correo.responder("gm-4", "Sí: el Excel va adjunto todos los días.", "Valentina", privado=True)
    e = plataforma.enviados[-1]
    assert e["para"] == ["ana@ejemplo.test"] and e["cc"] == ["ivan@ejemplo.test"] and "reply_to" not in e
    assert correo.PIE_PRIVADO in e["texto"]


@pytest.mark.parametrize("asunto, texto", [
    ("Re: 🏷️ Campañas de la competencia · 08/12", "Gracias"),
    ("RV: [EXTERNO] 🏷️ Campañas de la competencia · 15/12 · con la presentación de GDU", ""),
    ("RE: ⚠️ Campañas · 08/12: falta algo", "¿Qué pasó con Mosca?"),
    ("Una consulta", "¿Y esto?\n\n________________________________\nDe: Valentina · Escuadrón Lechuza\n"
                     "Asunto: 🏷️ Campañas de la competencia · 08/12\n\nHoy arrancaron 3."),
    ("Una consulta", "¿Y Ta-Ta?" + CITA_GMAIL),
])
def test_se_reconoce_la_respuesta_a_las_campanas(monkeypatch, asunto, texto):
    correo = cargar(monkeypatch)
    assert correo.es_de_campanas(asunto, texto) is True


@pytest.mark.parametrize("asunto, texto", [
    ("Re: 🌙 Filtros al día · 21/12", "Arreglamos Mi competencia. PR #230"),
    ("Campañas de Navidad para Cenefas", "¿Se puede armar la cenefa?"),
    ("Re: 📊 Precios de la competencia · 15/12", "Gracias, ¿y Ta-Ta?"),
    ("Pedido del tablero", "Sumen la frecuencia de compra."),
])
def test_no_marca_lo_que_no_es_de_campanas(monkeypatch, asunto, texto):
    correo = cargar(monkeypatch)
    assert correo.es_de_campanas(asunto, texto) is False


def test_los_skills_dicen_que_las_contesta_el_turno_de_correo():
    campanas, correo = _texto(SKILL_CAMPANAS), _texto(SKILL_CORREO)
    # La rutina de campañas solo manda, con la casilla del Escuadrón.
    assert "**Esta rutina no lee ni contesta respuestas: solo manda el mail del día**" in campanas
    assert "<casilla de campañas>" not in campanas and campanas.count("CORREO_CASILLA=<casilla del Escuadrón>") == 2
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


def test_marcar_de_suma_otra_lista_de_procesados(monkeypatch, tmp_path, capsys):
    """Lo que ya contestó otra rutina no se vuelve a contestar: `marcar --de` suma su lista a la de esta rutina (el
    21/12/2026, la de la rutina de campañas a la del turno de correo y a la de Clientes VIP). Sin repetir, solo ids de
    mail; si la lista no está, no toca nada."""
    correo, plataforma = armar(monkeypatch)
    for i, horas in ((1, 30), (4, 100), (7, 170), (11, 260), (20, 1), (30, 50)):
        plataforma.agregar(f"gm-{i}", "lucia@ejemplo.test", "Re: 🏷️ Campañas de la competencia · 12/12",
                           "¿Sigue el 2x1?", cc=["ivan@ejemplo.test"], horas=horas)
    de_campanas = tmp_path / "procesados_campanas.txt"
    de_campanas.write_text("gm-1\ngm-4\ngm-7 gm-11\n\ngm-4\n../no-es-un-id\n", encoding="utf-8")
    cuaderno = tmp_path / "cuaderno" / "procesados.txt"
    cuaderno.parent.mkdir()
    cuaderno.write_text("gm-30\ngm-7\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["correo.py", "marcar", "--de", str(de_campanas), "--procesados", str(cuaderno)])
    correo.main()
    assert "Sumé 3 ids a la lista (1 ya estaban)." in capsys.readouterr().out
    assert cuaderno.read_text(encoding="utf-8").split() == ["gm-30", "gm-7", "gm-1", "gm-4", "gm-11"]
    assert [m["id"] for m in correo.leer(str(cuaderno), 14)] == ["gm-20"]
    # Otra vez: no repite nada.
    assert correo.unir_procesados(str(cuaderno), [str(de_campanas)]) == (0, 4)
    # Si una lista no está (no se bajó), frena antes de tocar la del cuaderno.
    with pytest.raises(SystemExit, match="No está la lista"):
        correo.unir_procesados(str(cuaderno), [str(de_campanas), str(tmp_path / "no-esta.txt")])
    assert cuaderno.read_text(encoding="utf-8").split() == ["gm-30", "gm-7", "gm-1", "gm-4", "gm-11"]
    # Sin ids ni --de, no hace nada.
    monkeypatch.setattr(sys, "argv", ["correo.py", "marcar", "--procesados", str(cuaderno)])
    with pytest.raises(SystemExit):
        correo.main()
