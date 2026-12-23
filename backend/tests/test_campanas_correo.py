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

Revisión del 21/12/2026:
- el primer turno de correo no vuelve a contestar lo que ya contestó la rutina de campañas con su lista (el corte
  de la casilla vieja, y `marcar --de` para sumar esa lista una vez);
- con la casilla vieja de campañas en CORREO_RESPONDER_A (instrucciones viejas), `leer` y `responder` frenan.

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
    # Todo por Gmail (22/12/2026): estas pruebas son de la casilla de Resend de antes (la transición); la de Gmail
    # llega vacía (sus pruebas, en test_correo_dos_fuentes.py).
    monkeypatch.setattr(correo, "_gmail_lista", lambda *a, **k: {"casilla": "", "hay_mas": False, "mails": []})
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
    # La de Gmail (CORREO_CASILLA) también es suya (22/12/2026: todo por Gmail).
    assert correo._casillas_compartidas() == set() and correo._mis_casillas() == {ESCUADRON, CAMPANAS,
                                                                                  "equipo@manda.test"}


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
    assert "<casilla de campañas>" not in campanas and campanas.count("CORREO_CASILLA=<casilla del Escuadrón>") == 2
    # Todo por Gmail (22/12/2026): ningún comando pide la respuesta a Resend.
    assert "CORREO_RESPONDER_A=<" not in campanas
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


# --- Revisión del 21/12/2026 ------------------------------------------------------------------------------------

def _respuestas_viejas(antes_del_corte):
    """Respuestas a las campañas de 1, 4, 7 y 11 días antes del corte a la casilla vieja (las contestó la rutina de
    campañas, con SU lista), una de después del corte a la vieja, y una de antes del corte a la del Escuadrón (es de
    la lista del turno de correo, no de la de campañas)."""
    def mail(id_, para, cuando, cc="ivan@ejemplo.test"):
        return {"id": id_, "from": "Lucía <lucia@ejemplo.test>", "to": [para], "cc": [cc],
                "subject": f"Re: 🏷️ Campañas de la competencia · {cuando:%d/%m}", "created_at": cuando.isoformat(),
                "text": "¿Sigue el 2x1?", "headers": {"to": para, "cc": cc}, "message_id": f"<{id_}@x>",
                "authentication": {"dmarc": "pass"}}
    viejas = [mail(f"c{d}", CAMPANAS, antes_del_corte - dt.timedelta(days=d)) for d in (1, 4, 7, 11)]
    return viejas + [mail("hoy", CAMPANAS, antes_del_corte + dt.timedelta(hours=1)),
                     mail("esc", ESCUADRON, antes_del_corte - dt.timedelta(days=2))]


def _con_mails(monkeypatch, correo, mails, sin_copia=False):
    """Resend falso con esos mails. `sin_copia`: la lista no dice a quién llegó (leer abre cada mail)."""
    recibidos = {m["id"]: m for m in mails}
    enviados = []

    def pedir(metodo, ruta, cuerpo=None):
        if ruta.startswith("/emails/receiving?"):
            if sin_copia:
                return {"data": [{"id": m["id"], "from": m["from"], "to": [], "subject": m["subject"],
                                  "created_at": m["created_at"]} for m in recibidos.values()]}
            return {"data": [{k: m[k] for k in ("id", "from", "to", "cc", "subject", "created_at")}
                             for m in recibidos.values()]}
        if ruta.startswith("/emails/receiving/"):
            return recibidos[ruta.rsplit("/", 1)[1]]
        enviados.append(cuerpo)
        return {"id": "nuevo"}

    monkeypatch.setattr(correo, "pedir", pedir)
    return enviados


def test_el_primer_turno_no_vuelve_a_contestar_lo_que_contesto_la_rutina_de_campanas(monkeypatch, tmp_path):
    """El turno de correo usa su lista (cuaderno/correo/procesados.txt), en la que nunca entró nada de la casilla vieja
    de campañas: lo que llegó solo ahí antes de la última vuelta de la rutina de campañas que contestaba (la del
    21/12/2026 a las 8) ya tuvo respuesta y `leer` no lo trae, ni con --dias 3 ni con 14. Lo de después, sí; y lo
    que llegó a la del Escuadrón, como siempre."""
    correo, _ = _correo(monkeypatch)
    assert correo.CAMPANAS_VIEJA_CONTESTADA_HASTA == dt.datetime(2026, 12, 21, 11, 0, tzinfo=dt.timezone.utc)
    corte = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)  # la prueba no depende del día en que corre
    monkeypatch.setattr(correo, "CAMPANAS_VIEJA_CONTESTADA_HASTA", corte)
    _con_mails(monkeypatch, correo, _respuestas_viejas(corte))
    vacia = str(tmp_path / "procesados.txt")
    assert [m["id"] for m in correo.leer(vacia, 3)] == ["esc", "hoy"]
    assert [m["id"] for m in correo.leer(vacia, 14)] == ["esc", "hoy"]
    # La rutina de Clientes VIP, que lee 7 días de la casilla del Escuadrón (y la vieja de campañas), tampoco.
    vip, _ = _correo(monkeypatch, ve_privado=True)
    monkeypatch.setattr(vip, "CAMPANAS_VIEJA_CONTESTADA_HASTA", corte)
    _con_mails(monkeypatch, vip, _respuestas_viejas(corte))
    assert [m["id"] for m in vip.leer(vacia, 7, del_equipo=True)] == ["esc", "hoy"]


def test_tampoco_cuando_la_lista_no_dice_a_quien_llego(monkeypatch, tmp_path):
    """Si la lista de Resend no trae a quién llegó, `leer` abre el mail: lo de la vieja de campañas de antes del corte
    tampoco entra por ahí (ni como «lo privado del equipo» en la rutina de Clientes VIP)."""
    corte = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)
    mails = _respuestas_viejas(corte)
    for m in mails:
        m["text"] = "¿Va también para Clientes VIP?"  # privado: la rutina de Valentina lo miraría
    for ve_privado, opciones in ((False, {}), (True, {"del_equipo": True})):
        correo, _ = _correo(monkeypatch, ve_privado=ve_privado)
        monkeypatch.setattr(correo, "CAMPANAS_VIEJA_CONTESTADA_HASTA", corte)
        _con_mails(monkeypatch, correo, mails, sin_copia=True)
        assert [m["id"] for m in correo.leer(str(tmp_path / "p.txt"), 14, **opciones)] == ["esc", "hoy"]


def test_marcar_de_suma_la_lista_de_la_rutina_de_campanas(monkeypatch, tmp_path, capsys):
    """Lo exacto: sumar una vez la lista de la rutina de campañas a la del turno de correo (y a la de Clientes VIP),
    con `marcar --de`. Sin repetir, solo ids de mail; si la lista no está, no toca nada."""
    correo, _ = _correo(monkeypatch)
    # Sin el corte (como si el cambio entrara otro día): la lista sola alcanza.
    monkeypatch.setattr(correo, "CAMPANAS_VIEJA_CONTESTADA_HASTA", dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc))
    corte = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)
    _con_mails(monkeypatch, correo, _respuestas_viejas(corte))
    de_campanas = tmp_path / "procesados_campanas.txt"
    de_campanas.write_text("c1\nc4\nc7 c11\n\nc4\n../no-es-un-id\n", encoding="utf-8")
    cuaderno = tmp_path / "cuaderno" / "procesados.txt"
    cuaderno.parent.mkdir()
    cuaderno.write_text("esc\nc7\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["correo.py", "marcar", "--de", str(de_campanas), "--procesados", str(cuaderno)])
    correo.main()
    assert "Sumé 3 ids a la lista (1 ya estaban)." in capsys.readouterr().out
    assert cuaderno.read_text(encoding="utf-8").split() == ["esc", "c7", "c1", "c4", "c11"]
    assert [m["id"] for m in correo.leer(str(cuaderno), 14)] == ["hoy"]
    # Otra vez: no repite nada.
    assert correo.unir_procesados(str(cuaderno), [str(de_campanas)]) == (0, 4)
    # Si una lista no está (no se bajó), frena antes de tocar la del cuaderno.
    with pytest.raises(SystemExit, match="No está la lista"):
        correo.unir_procesados(str(cuaderno), [str(de_campanas), str(tmp_path / "no-esta.txt")])
    assert cuaderno.read_text(encoding="utf-8").split() == ["esc", "c7", "c1", "c4", "c11"]
    # Sin ids ni --de, no hace nada.
    monkeypatch.setattr(sys, "argv", ["correo.py", "marcar", "--procesados", str(cuaderno)])
    with pytest.raises(SystemExit):
        correo.main()


def test_la_casilla_vieja_de_campanas_ya_no_lee_ni_contesta(monkeypatch, tmp_path):
    """Si las instrucciones de la rutina de campañas siguen dando la casilla vieja para CORREO_RESPONDER_A (o pidiendo
    contestar las respuestas) cuando esto ya está en main, `leer` y `responder` frenan: si no, esa rutina contestaba
    con su lista lo mismo que el turno de correo (dos respuestas). El mail del día sale igual."""
    correo, enviados = _correo(monkeypatch, responder_a=CAMPANAS)
    with pytest.raises(SystemExit, match="ya no lee ni contesta"):
        correo.leer(str(tmp_path / "procesados.txt"), 14)
    with pytest.raises(SystemExit, match="ya no lee ni contesta"):
        correo.responder("m2", "Terminó el viernes 19.", "Valentina")
    assert enviados == [] and not (tmp_path / "procesados.txt").exists()
    correo.enviar(["lucia@ejemplo.test"], [], "🏷️ Campañas de la competencia · 22/12", "Hola", nombre="Valentina",
                  permitidos=["lucia@ejemplo.test", "ivan@ejemplo.test"])
    assert len(enviados) == 1
    # Con la del Escuadrón, como dicen las instrucciones nuevas, todo anda.
    correo, enviados = _correo(monkeypatch)
    correo.responder("m2", "Terminó el viernes 19.", "Valentina")
    assert enviados[-1]["reply_to"] == [ESCUADRON]


def test_el_skill_de_campanas_dice_que_la_casilla_vieja_ya_no_lee():
    campanas = _texto(SKILL_CAMPANAS)
    assert "Con la casilla vieja de campañas en `CORREO_RESPONDER_A`, `leer` y `responder` frenan" in campanas
