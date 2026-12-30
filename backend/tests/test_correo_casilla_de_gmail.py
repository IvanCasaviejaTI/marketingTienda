"""correo.py lee y manda todo por la casilla de Gmail del Escuadrón, a través de la plataforma (22/12/2026), y desde
el 30/12/2026 Resend está apagado del todo (Ivan: «¿Por qué no lo apaga ahora? Que lo apague ahora. Si ya no lo
usamos»).

`leer`, `ver`, `responder` y `buscar` (.claude/skills/correo-del-equipo/scripts/correo.py) le piden a la plataforma
lo que llegó a la casilla de Gmail (GET /escuadron/correo/recibidos y POST /escuadron/correo/recibidos/leer, con la
cuenta de agente) y `enviar` le pasa el mail a POST /escuadron/correo/enviar. Se fija, con una plataforma de mentira
(correo_gmail_falso.py, sin red):

- que de Gmail abre solo lo de confianza y lo demás viene sin texto («retenido»);
- que los mails salen sin «responder a» y que las variables de Resend de antes (CORREO_CASILLA_RESEND,
  CORREO_RESPONDER_A, CORREO_ENVIO) ya no prenden nada: no hay de dónde leer ni por dónde mandar por Resend;
- que un id de Resend (un UUID) frena con «contestá el mail nuevo»;
- `ver` y `responder`; CORREO_CASILLA tiene que ser la que lee la plataforma (y no una de Resend);
- que lo mandado por Gmail sin «responder a» (o con el de una casilla de Resend del Escuadrón) no es privado y que
  una casilla *.resend.app nunca va en una respuesta;
- un solo login por corrida.

Las direcciones son inventadas.
"""
import sys

import pytest

from correo_gmail_falso import CASILLA, RAIZ, Plataforma, armar

RESEND = "agentes@recibe.resend.app"
CAMPANAS_VIEJA = "campanas@recibe.resend.app"
VALENTINA_VIEJA = "valentina@recibe.resend.app"
UUID = "4ef2a1c0-9b7d-4c1e-8a2b-1234567890ab"


@pytest.fixture
def todo(monkeypatch):
    def armar_con(**env):
        return armar(monkeypatch, **env)
    return armar_con


# ---------------------------------------------------------------------------
# Leer
# ---------------------------------------------------------------------------

def test_lee_la_casilla_de_gmail(todo, tmp_path):
    correo, plataforma = todo()
    plataforma.agregar("gm-1", "ivan@ejemplo.test", "Re: 🌙 Informe · 21/12",
                       "A PRODUCCIÓN\n\nEl lun, Clara · Escuadrón Lechuza <x> escribió:\n> Ver el detalle (PR #301)\n",
                       message_id="<a@ejemplo.test>", horas=2)
    plataforma.agregar("gm-2", "promo@afuera.test", "Ganaste", "Hacé clic", message_id="<b@afuera.test>",
                       de_confianza=False, horas=1)
    plataforma.agregar("gm-3", "emi@ejemplo.test", "Pedido", "Quiero un filtro", message_id="<c@ejemplo.test>")
    procesados = tmp_path / "procesados.txt"
    procesados.write_text("gm-3\n", encoding="utf-8")
    leidos = correo.leer(str(procesados), 14)
    assert [m["id"] for m in leidos] == ["gm-1", "gm-2"]  # del más viejo al más nuevo, sin lo procesado
    ivan, afuera = leidos
    assert ivan["fuente"] == "gmail" and ivan["de_confianza"] and ivan["verificado"] and ivan["retenido"] is None
    assert ivan["texto_nuevo"] == "A PRODUCCIÓN" and ivan["pr_citado"] == 301 and ivan["responde_a"] == "Clara"
    assert ivan["recibido_en"] == [CASILLA] and ivan["message_id"] == "<a@ejemplo.test>"
    # Lo de afuera viene sin texto y no es de confianza; no se abrió.
    assert not afuera["de_confianza"] and afuera["texto_nuevo"] == "" and afuera["retenido"] == "de afuera"
    abiertos = [c["ids"] for m, r, c in plataforma.pedidos if r == "/escuadron/correo/recibidos/leer"]
    assert abiertos == [["gm-1"]]
    # Un solo login.
    assert plataforma.rutas().count("/auth/login") == 1


def test_de_confianza_tambien_tiene_que_ser_de_correo_dominios(todo, tmp_path):
    correo, plataforma = todo()
    # La plataforma confía en Ivan (QUIEN_PUBLICA_CORREOS) aunque su dominio no esté en CORREO_DOMINIOS de la rutina.
    plataforma.agregar("gm-1", "ivan@otro.test", "Hola", "texto", message_id="<a@otro.test>")
    (m,) = correo.leer(str(tmp_path / "p.txt"), 14)
    assert m["verificado"] and not m["de_confianza"]


def test_correo_casilla_tiene_que_ser_la_que_lee_la_plataforma(todo, tmp_path):
    correo, plataforma = todo()
    plataforma.casilla = "otra@gmail.test"
    with pytest.raises(SystemExit, match="CORREO_CASILLA no es la casilla que lee la plataforma"):
        correo.leer(str(tmp_path / "p.txt"), 14)
    correo, plataforma = todo(CORREO_CASILLA=None)
    with pytest.raises(SystemExit, match="Falta CORREO_CASILLA"):
        correo.leer(str(tmp_path / "p.txt"), 14)
    correo, plataforma = todo(VIP_API=None)
    with pytest.raises(SystemExit, match="VIP_API"):
        correo.leer(str(tmp_path / "p.txt"), 14)


def test_con_la_casilla_de_resend_de_antes_en_correo_casilla_frena_y_dice_que_poner(todo, tmp_path):
    """Las instrucciones decían «CORREO_CASILLA=<tu casilla>», que hasta el 22/12/2026 era la de Resend. Con Resend
    apagado, esa dirección ya no se lee: frena antes de pedir nada y dice qué poner."""
    correo, plataforma = todo(CORREO_CASILLA=RESEND, CORREO_VE_PRIVADO="1")
    for leer in (lambda: correo.leer(str(tmp_path / "p.txt"), 14), lambda: correo.ver("gm-1")):
        with pytest.raises(SystemExit, match="la dirección de Resend de antes, que ya no se lee"):
            leer()
    assert plataforma.pedidos == []


def test_si_gmail_no_contesta_frena(todo, tmp_path):
    correo, plataforma = todo()
    plataforma.falla = "Gmail no contestó"
    with pytest.raises(SystemExit, match="Gmail no contestó"):
        correo.leer(str(tmp_path / "p.txt"), 14)


def test_un_mail_de_confianza_que_no_se_pudo_abrir_no_vuelve_vacio(todo, tmp_path, capsys):
    """Si uno de confianza no vuelve de /recibidos/leer, `leer` usaba lo de la lista: de_confianza true, sin texto y
    sin `retenido`, y la rutina lo marcaba sin haberlo leído."""
    correo, plataforma = todo()
    plataforma.agregar("gm-1", "emi@ejemplo.test", "Pedido", "Quiero un filtro", message_id="<a@ejemplo.test>")
    plataforma.agregar("gm-2", "emi@ejemplo.test", "Otro", "Hola", message_id="<b@ejemplo.test>")
    plataforma.no_se_abren = {"gm-1"}
    procesados = tmp_path / "p.txt"
    assert [m["id"] for m in correo.leer(str(procesados), 14)] == ["gm-2"]
    assert "no se pudo abrir" in capsys.readouterr().err and not procesados.exists()
    plataforma.no_se_abren = set()
    assert {m["id"] for m in correo.leer(str(procesados), 14)} == {"gm-1", "gm-2"}
    # Lo que viene solo de la lista, de confianza, queda retenido (nunca «de confianza y vacío»).
    solo_lista = Plataforma._liviano(plataforma.mails["gm-1"])
    assert correo._armar(correo._crudo_de_gmail(solo_lista))["retenido"] == "no se pudo abrir"


def test_lo_que_mando_el_propio_equipo_no_vuelve(todo, tmp_path):
    correo, plataforma = todo()
    plataforma.agregar("gm-1", CASILLA, "Re: Pedido", "Una copia propia", message_id="<p@gmail.test>")
    plataforma.agregar("gm-2", f"Clara <{RESEND}>", "Re: Pedido", "Un hilo viejo", message_id="<q@x.test>")
    assert correo.leer(str(tmp_path / "p.txt"), 14) == []


# ---------------------------------------------------------------------------
# Resend, apagado
# ---------------------------------------------------------------------------

def test_resend_esta_apagado_aunque_la_rutina_tenga_las_variables_de_antes(todo, tmp_path):
    """Las variables de Resend de antes ya no prenden nada: ni se lee una casilla de Resend, ni se pide la respuesta
    ahí, ni se manda por otro lado que la plataforma (también con CORREO_ENVIO vacío o «resend»)."""
    for env in ({}, {"CORREO_CASILLA_RESEND": RESEND, "CORREO_RESPONDER_A": RESEND, "CORREO_ENVIO": "resend"},
                {"CORREO_RESPONDER_A": "equipo@ejemplo.test", "CORREO_ENVIO": ""}):
        correo, plataforma = todo(**env)
        assert not hasattr(correo, "pedir") and not hasattr(correo, "API")
        plataforma.agregar("gm-1", "emi@ejemplo.test", "Pedido", "Hola", message_id="<a@ejemplo.test>")
        assert [m["id"] for m in correo.leer(str(tmp_path / "p.txt"), 14)] == ["gm-1"]
        correo.enviar(["emi@ejemplo.test"], [], "Hola", "Texto")
        enviado = plataforma.enviados[-1]
        assert "reply_to" not in enviado and enviado["para"] == ["emi@ejemplo.test"]
        assert set(plataforma.rutas()) <= {"/auth/login", "/escuadron/correo/recibidos",
                                          "/escuadron/correo/recibidos/leer", "/escuadron/correo/enviar"}


def test_un_id_de_resend_frena_y_dice_que_contesten_el_mail_nuevo(todo):
    correo, plataforma = todo()
    for hacer in (lambda: correo.ver(UUID), lambda: correo.detalle(UUID),
                  lambda: correo.responder(UUID, "Hola", nombre="Clara")):
        with pytest.raises(SystemExit, match="Resend, la casilla de antes, que ya no se lee") as e:
            hacer()
        assert "conteste el mail nuevo" in str(e.value)
    assert plataforma.pedidos == [] and plataforma.enviados == []


def test_ya_no_queda_nada_de_resend_en_el_script():
    fuente = (RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts" / "correo.py").read_text(encoding="utf-8")
    assert "api.resend.com" not in fuente and "RESEND_API_KEY" not in fuente
    assert "archivar-historial" not in fuente and "CORREO_CASILLA_RESEND" not in fuente
    assert "CORREO_RESPONDER_A" not in fuente and "CORREO_ENVIO" not in fuente


# ---------------------------------------------------------------------------
# ver, responder, enviar y buscar
# ---------------------------------------------------------------------------

def test_ver_y_responder(todo):
    correo, plataforma = todo()
    plataforma.agregar("gm-7", "emi@ejemplo.test", "Pedido", "Hola equipo", message_id="<p@ejemplo.test>",
                       cc=["ivan@ejemplo.test", CASILLA, RESEND], referencias="<antes@x.test>")
    assert correo.ver("gm-7")["fuente"] == "gmail"
    with pytest.raises(SystemExit, match="404"):
        correo.ver("gm-404")
    correo.responder("gm-7", "Gracias, lo vemos.", nombre="Clara")
    enviado = plataforma.enviados[-1]
    # A todos los del hilo, sin la casilla de Gmail ni la de Resend de antes; en el mismo hilo; sin «responder a».
    assert enviado["para"] == ["emi@ejemplo.test"] and enviado["cc"] == ["ivan@ejemplo.test"]
    assert "reply_to" not in enviado and enviado["nombre"] == "Clara · Escuadrón Lechuza"
    assert enviado["cabeceras"] == {"In-Reply-To": "<p@ejemplo.test>", "References": "<antes@x.test> <p@ejemplo.test>"}
    # Con la casilla vieja de Valentina en el hilo, en su rutina (VE_PRIVADO, la única que lo contesta): a todos menos
    # a la casilla de Resend, que nunca va en una respuesta.
    correo, plataforma = todo(CORREO_VE_PRIVADO="1")
    plataforma.agregar("gm-8", "emi@ejemplo.test", "Pedido del tablero", "Hola", message_id="<t@ejemplo.test>",
                       cc=["ivan@ejemplo.test", VALENTINA_VIEJA, "beto@ejemplo.test"])
    correo.responder("gm-8", "Te contesto.", nombre="Valentina")
    assert plataforma.enviados[-1]["cc"] == ["ivan@ejemplo.test", "beto@ejemplo.test"]


def test_buscar_ve_lo_que_mando_el_escuadron_por_gmail(todo):
    correo, plataforma = todo()
    plataforma.agregar("gm-1", CASILLA, "🌙 Informe de noviembre", "Emilia, va el informe." + correo.PIE_SIEMPRE,
                       message_id="<i@gmail.test>", tipo="mandado", de_nombre="Clara · Escuadrón Lechuza",
                       para=["emi@ejemplo.test"], horas=5)
    plataforma.agregar("gm-2", "emi@ejemplo.test", "Re: 🌙 Informe de noviembre", "Gracias", message_id="<r@x.test>",
                       horas=4)
    plataforma.agregar("gm-3", "promo@afuera.test", "Re: Informe de noviembre", "", message_id="<p@x.test>",
                       de_confianza=False, horas=3)
    # Uno que mandó la rutina de Valentina con el «responder a» de su casilla vieja: es de ella (privado).
    plataforma.agregar("gm-4", CASILLA, "Informe de noviembre (tablero)", "Montos", message_id="<v@gmail.test>",
                       tipo="mandado", de_nombre="Valentina · Escuadrón Lechuza", responder_a=[VALENTINA_VIEJA],
                       para=["emi@ejemplo.test"], horas=2)
    r = correo.buscar(["Informe de noviembre"])
    assert [(m["id"], m["tipo"]) for m in r["mails"]] == [("gm-1", "mandado"), ("gm-2", "recibido"),
                                                           ("gm-4", "mandado")]
    informe, respuesta, de_valentina = r["mails"]
    assert informe["firma"] == "Clara" and informe["privado"] is False
    assert informe["texto_nuevo"] == "Emilia, va el informe."
    assert respuesta["texto_nuevo"] == "Gracias" and respuesta["de_confianza"]
    assert de_valentina["privado"] is True and "texto_nuevo" not in de_valentina
    assert any("no son de confianza" in a for a in r["avisos"])
    assert "/escuadron/correo/recibidos" in plataforma.rutas()


def test_si_gmail_no_contesta_buscar_frena(todo):
    correo, plataforma = todo()
    plataforma.falla = "Gmail no contestó"
    with pytest.raises(SystemExit, match="No pude ver la casilla de Gmail"):
        correo.buscar(["Informe de noviembre"])


def test_las_casillas_de_resend_de_antes(todo):
    correo, _ = todo()
    # Sin «responder a», la respuesta vuelve a la casilla de Gmail: lo mandado no es de otra rutina.
    assert correo._responde_a_otra_casilla([]) is False
    assert correo._responde_a_otra_casilla([CASILLA]) is False
    assert correo._responde_a_otra_casilla([VALENTINA_VIEJA]) is True
    # Una casilla *.resend.app que no es del Escuadrón es «otra casilla del equipo», y ninguna va en una respuesta.
    assert correo._otras_casillas([VALENTINA_VIEJA, CASILLA, RESEND, CAMPANAS_VIEJA, "emi@ejemplo.test"]) == [
        VALENTINA_VIEJA]
    assert correo._es_propia(VALENTINA_VIEJA) and correo._es_propia(CASILLA) and correo._es_propia(RESEND)
    destino = correo.a_quienes({"de": "emi@ejemplo.test", "para": [VALENTINA_VIEJA, CASILLA, CAMPANAS_VIEJA], "cc": []})
    assert destino == ["emi@ejemplo.test"]


def test_lo_mandado_en_la_transicion_con_el_responder_a_de_resend_no_es_privado(todo):
    """En la transición todo salió con «responder a» la casilla de Resend del Escuadrón (y el mail de campañas, con
    la vieja de campañas). Sin Resend, esas direcciones ya no son de la rutina, pero siguen siendo del Escuadrón:
    `buscar` no puede mostrar cada informe de esos días como privado."""
    correo, plataforma = todo()
    plataforma.agregar("gm-1", CASILLA, "🌙 Informe de noviembre", "Emilia, va el informe.",
                       message_id="<i@gmail.test>", tipo="mandado", de_nombre="Clara · Escuadrón Lechuza",
                       para=["emi@ejemplo.test"], responder_a=[RESEND], horas=5)
    plataforma.agregar("gm-2", CASILLA, "🏷️ Campañas · Informe de noviembre", "Hoy arrancó el 2x1.",
                       message_id="<c@gmail.test>", tipo="mandado", de_nombre="Valentina · Escuadrón Lechuza",
                       para=["emi@ejemplo.test"], responder_a=[CAMPANAS_VIEJA], horas=4)
    informe, campanas = correo.buscar(["Informe de noviembre"])["mails"]
    assert informe["privado"] is False and informe["texto_nuevo"] == "Emilia, va el informe."
    assert campanas["privado"] is False and campanas["texto_nuevo"] == "Hoy arrancó el 2x1."
    # La de Valentina (otra del mismo dominio) sigue siendo de su rutina.
    assert correo._responde_a_otra_casilla([VALENTINA_VIEJA]) is True
    assert correo._responde_a_otra_casilla([RESEND]) is False


def test_un_hilo_viejo_con_la_casilla_vieja_de_campanas_no_es_privado(todo, tmp_path):
    """Un hilo viejo del mail de campañas, con la casilla vieja de campañas en copia: es del Escuadrón (desde el
    21/12/2026), no de otra rutina. Lo lee y lo contesta el turno de correo, sin esa casilla."""
    correo, plataforma = todo()
    plataforma.agregar("gm-5", "lucia@ejemplo.test", "Re: 🏷️ Campañas de la competencia · 12/12", "¿Sigue?",
                       cc=["ivan@ejemplo.test", CAMPANAS_VIEJA, CASILLA])
    (m,) = correo.leer(str(tmp_path / "p.txt"), 14)
    assert m["privado"] is False and m["otras_casillas"] == [] and m["de_campanas"] is True
    correo.responder("gm-5", "Sí, sigue.", nombre="Valentina")
    assert plataforma.enviados[-1]["para"] == ["lucia@ejemplo.test"]
    assert plataforma.enviados[-1]["cc"] == ["ivan@ejemplo.test"]


def test_buscar_avisa_si_la_lista_quedo_corta_o_hay_mails_en_spam(todo):
    correo, plataforma = todo()
    plataforma.agregar("gm-2", "emi@ejemplo.test", "Re: Informe de noviembre", "Gracias", message_id="<r@x.test>")
    plataforma.hay_mas = True
    plataforma.spam = 2
    avisos = " ".join(correo.buscar(["Informe de noviembre"])["avisos"])
    assert "más mails de esos días de los que entran" in avisos and "2 mails de gente de confianza en Spam" in avisos


def test_responder_no_contesta_una_respuesta_automatica(todo, tmp_path):
    correo, plataforma = todo()
    plataforma.agregar("gm-9", "emi@ejemplo.test", "Respuesta automática: Cambios de precio", "Estoy de vacaciones",
                       message_id="<oof@ejemplo.test>", automatico=True)
    (m,) = correo.leer(str(tmp_path / "p.txt"), 14)
    assert m["automatico"] is True and m["responde_al_escuadron"] is False
    with pytest.raises(SystemExit, match="respuesta automática"):
        correo.responder("gm-9", "Gracias", nombre="Clara")
    assert plataforma.enviados == []


def test_leer_acepta_el_modificador_viejo_de_valentina(todo, tmp_path, monkeypatch, capsys):
    """`--con-lo-privado-del-equipo` era para leer otras casillas del equipo en Resend; desde el 30/12/2026 todo llega
    a la de Gmail. Se acepta y no hace nada: una instrucción vieja de la rutina de Valentina no corta."""
    correo, plataforma = todo(CORREO_VE_PRIVADO="1")
    plataforma.agregar("gm-1", "emi@ejemplo.test", "Clientes VIP: el tablero", "Hola", message_id="<a@ejemplo.test>")
    monkeypatch.setattr(sys, "argv", ["correo.py", "leer", "--procesados", str(tmp_path / "p.txt"),
                                      "--con-lo-privado-del-equipo"])
    correo.main()
    assert '"id": "gm-1"' in capsys.readouterr().out


def _vip_api():
    import importlib.util

    ruta = RAIZ / ".claude" / "skills" / "clientes-vip-analisis" / "scripts" / "vip_api.py"
    spec = importlib.util.spec_from_file_location("vip_api_procesados", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_la_lista_de_valentina_entra_en_sus_notas_y_guarda_lo_mas_nuevo(monkeypatch, tmp_path):
    """La lista de mails ya contestados de Valentina vive en notas de memoria de hasta 4000 caracteres, y se guardaban
    «los últimos 300» en orden alfabético: 300 ids «gm-» son unos 6900 caracteres, el PATCH daba 422 y la lista quedaba
    congelada (en la vuelta siguiente, los mismos mails otra vez). Los ids de Resend de antes (UUID) de las notas
    viejas se siguen leyendo."""
    vip = _vip_api()
    notas: dict[int, dict] = {}
    pedidos: list[tuple] = []

    def pedir(metodo, ruta, cuerpo=None, **_):
        pedidos.append((metodo, ruta))
        if metodo == "GET":
            return [dict(n) for n in notas.values() if n["activo"]]
        texto = (cuerpo or {}).get("texto")
        if texto is not None and not 5 <= len(texto) <= 4000:
            raise SystemExit(f"La plataforma respondió 422 en {ruta}: texto de {len(texto)} caracteres")
        if metodo == "POST":
            nid = len(notas) + 1
            notas[nid] = {"id": nid, "tema": cuerpo["tema"], "texto": texto, "activo": True}
            return notas[nid]
        nid = int(ruta.rsplit("/", 1)[1])
        notas[nid].update({k: v for k, v in cuerpo.items()})
        return notas[nid]

    monkeypatch.setattr(vip, "_pedir", pedir)
    # Una nota de antes (ids sueltos) se sigue leyendo.
    notas[1] = {"id": 1, "tema": vip.TEMA_PROCESADOS, "texto": f"{UUID} r-viejo", "activo": True}
    archivo = tmp_path / "procesados.txt"
    assert vip.procesados(str(archivo)) == 2 and archivo.read_text(encoding="utf-8").split() == [UUID, "r-viejo"]
    # 1200 ids de Gmail, en el orden en que se fueron marcando (el más nuevo al final).
    ids = [f"gm-{1786543210987654321 + i * 7919}" for i in range(1200)]
    archivo.write_text("\n".join([UUID, "r-viejo"] + ids) + "\n", encoding="utf-8")
    guardados = vip.guardar_procesados(str(archivo))
    activas = [n for n in notas.values() if n["activo"]]
    assert all(len(n["texto"]) <= 4000 for n in activas) and len(activas) <= vip.NOTAS_PROCESADOS
    assert guardados >= 900
    # Se guardó lo más nuevo: al bajarla, están los últimos marcados, en su orden.
    vip.procesados(str(archivo))
    bajados = archivo.read_text(encoding="utf-8").split()
    assert bajados == ids[-len(bajados):] and len(bajados) == guardados
    # Con menos ids, las notas que sobran se retiran (no quedan ids viejos colgados).
    archivo.write_text("gm-5\nr-nuevo\n", encoding="utf-8")
    assert vip.guardar_procesados(str(archivo)) == 2
    assert [n["texto"] for n in notas.values() if n["activo"]] == ["#mails gm-5 r-nuevo".replace("gm-5", ".g5")]
    vip.procesados(str(archivo))
    assert archivo.read_text(encoding="utf-8").split() == ["gm-5", "r-nuevo"]
    for i in ("gm-1786543210987654321", UUID, "r-1", "gm-0"):
        assert vip.descomprimir_id(vip.comprimir_id(i)) == i
