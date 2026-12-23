"""correo.py lee la casilla de Gmail por la plataforma, y la de Resend de antes mientras dure la transición
(22/12/2026).

Ivan: «¿no podemos hacer todo por Gmail? Prescindir de Resend». `leer`, `ver`, `responder` y `buscar`
(.claude/skills/correo-del-equipo/scripts/correo.py) le piden a la plataforma lo que llegó a la casilla de Gmail
(GET /escuadron/correo/recibidos y POST /escuadron/correo/recibidos/leer, con la cuenta de agente). Si la rutina
tiene CORREO_CASILLA_RESEND (o todavía un CORREO_RESPONDER_A de Resend), también lee esa casilla, y junta las dos sin
repetir. Se fija, con una plataforma y un Resend de mentira (sin red):

- que sin CORREO_RESPONDER_A el script arranca y los mails salen sin «responder a» (y con él, se respeta);
- que de Gmail abre solo lo de confianza y lo demás viene sin texto («retenido»), con los mismos campos que Resend;
- el mismo mail en las dos casillas (por Message-ID): queda la copia de Gmail; si una ya se procesó, la otra se marca;
- que se apaga Resend con la variable, que si Resend se cae sigue con Gmail y que si Gmail se cae frena;
- `ver` y `responder` según la forma del id; CORREO_CASILLA tiene que ser la que lee la plataforma;
- que lo mandado por Gmail sin «responder a» no es privado y que una casilla *.resend.app nunca va en una respuesta;
- un solo login por corrida.

Las direcciones son inventadas.
"""
import datetime as dt
import importlib
import sys
import urllib.parse
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts"))

CASILLA = "escuadron.prueba@gmail.test"
RESEND = "agentes@recibe.resend.app"
VALENTINA_VIEJA = "valentina@recibe.resend.app"
AHORA = dt.datetime.now(dt.timezone.utc)
UUID = "4ef2a1c0-9b7d-4c1e-8a2b-1234567890ab"


def hace(horas: float) -> str:
    return (AHORA - dt.timedelta(hours=horas)).isoformat()


def _modulo(monkeypatch, **env):
    base = {"CORREO_CASILLA": CASILLA, "CORREO_DOMINIOS": "ejemplo.test", "CORREO_COPIA_SIEMPRE": "ivan@ejemplo.test",
            "CORREO_ENVIO": "plataforma", "VIP_API": "https://plataforma.test/api/v1",
            "VIP_EMAIL": "agente@ejemplo.test", "VIP_CLAVE": "clave-del-agente"}
    for k in ("CORREO_RESPONDER_A", "CORREO_CASILLA_RESEND", "CORREO_VE_PRIVADO", "CORREO_CASILLA_VIEJA",
              "CORREO_CASILLAS_COMPARTIDAS", "RESEND_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    for k, v in {**base, **env}.items():
        if v is None:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, v)
    for v in ("PRECIOS_S3_ENDPOINT", "PRECIOS_S3_REGION", "PRECIOS_S3_KEY_ID", "PRECIOS_S3_SECRET"):
        monkeypatch.delenv(v, raising=False)
    import correo
    return importlib.reload(correo)


class Plataforma:
    """Hace de Core Tienda: el login, la casilla de Gmail (la lista sin texto y los mails enteros) y el envío."""

    def __init__(self, casilla: str = CASILLA):
        self.casilla = casilla
        self.mails: dict[str, dict] = {}
        self.pedidos: list[tuple] = []
        self.enviados: list[dict] = []
        self.falla: str | None = None
        self.no_se_abren: set[str] = set()  # están en la lista, pero no vuelven de /recibidos/leer
        self.hay_mas = False
        self.spam = 0

    def agregar(self, id_, de, asunto, texto="", *, message_id, horas=1.0, de_confianza=True, verificado=True,
                tipo="recibido", para=None, cc=None, responder_a=None, de_nombre="", html="", referencias="",
                automatico=False, responde_al_escuadron=False):
        self.mails[id_] = {
            "automatico": automatico, "responde_al_escuadron": responde_al_escuadron,
            "id": id_, "fuente": "gmail", "tipo": tipo, "message_id": message_id, "de": de, "de_nombre": de_nombre,
            "para": para or [self.casilla], "cc": cc or [], "recibido_en": [self.casilla], "asunto": asunto,
            "fecha": hace(horas), "fecha_cabecera": hace(horas), "en_respuesta_a": "", "referencias": referencias,
            "verificado": verificado, "de_confianza": de_confianza and tipo == "recibido", "bytes": 1000,
            "texto": texto if (de_confianza or tipo == "mandado") else "", "html": html, "adjuntos": [],
            "recortado": False, "retenido": None if (de_confianza or tipo == "mandado") else "de afuera",
            **({"responder_a": responder_a or []} if tipo == "mandado" else {}),
        }
        return self

    @staticmethod
    def _liviano(m):
        return {k: v for k, v in m.items() if k not in ("texto", "html", "adjuntos", "recortado", "retenido")}

    def __call__(self, metodo, ruta, cuerpo=None, token=None, timeout=120, que_no=""):
        camino, _, consulta = ruta.partition("?")
        self.pedidos.append((metodo, camino, cuerpo))
        if self.falla:
            raise SystemExit(f"La plataforma respondió 503 en {camino}: {self.falla} {que_no}")
        if camino == "/auth/login":
            assert cuerpo == {"email": "agente@ejemplo.test", "password": "clave-del-agente"}
            return {"access_token": "tok-1"}
        assert token == "tok-1"
        if camino == "/escuadron/correo/recibidos":
            q = urllib.parse.parse_qs(consulta)
            propios = q["propios"] == ["true"]
            assert dt.datetime.fromisoformat(q["desde"][0]).tzinfo is not None
            return {"casilla": self.casilla, "hay_mas": self.hay_mas, "spam_de_confianza": self.spam,
                    "mails": [self._liviano(m) for m in self.mails.values() if propios or m["tipo"] == "recibido"]}
        if camino == "/escuadron/correo/recibidos/leer":
            assert len(cuerpo["ids"]) <= 10
            esta = [self.mails[i] for i in cuerpo["ids"] if i in self.mails and i not in self.no_se_abren
                    and (cuerpo["propios"] or self.mails[i]["tipo"] == "recibido")]
            return {"mails": esta, "no_estan": [i for i in cuerpo["ids"] if i not in {m["id"] for m in esta}]}
        if camino.startswith("/escuadron/correo/recibidos/"):
            id_ = camino.rsplit("/", 1)[1]
            if id_ not in self.mails:
                raise SystemExit(f"La plataforma respondió 404 en {camino}: no está. {que_no}")
            return self.mails[id_]
        if camino == "/escuadron/correo/enviar":
            self.enviados.append(cuerpo)
            return {"id": "nuevo-1"}
        raise AssertionError(f"ruta inesperada {camino}")


class Resend:
    """Hace de la casilla de Resend de antes (la lista y el detalle de lo recibido)."""

    def __init__(self):
        self.mails: dict[str, dict] = {}
        self.pedidos: list[str] = []
        self.falla = False
        self.lista_con_message_id = True

    def agregar(self, id_, de, asunto, texto, *, message_id, horas=1.0, para=RESEND, dmarc="pass"):
        self.mails[id_] = {"id": id_, "from": de, "to": [para], "subject": asunto, "created_at": hace(horas),
                           "text": texto, "headers": {"to": para}, "authentication": {"dmarc": dmarc},
                           "message_id": message_id}
        return self

    def __call__(self, metodo, ruta, cuerpo=None):
        self.pedidos.append(ruta)
        if self.falla:
            raise SystemExit("Resend respondió 401: restricted_api_key")
        if ruta.startswith("/emails?"):
            return {"data": []}  # lo mandado por Resend antes del 21/12/2026: nada, en estas pruebas
        if ruta == "/emails/receiving?limit=100":
            campos = ("id", "from", "to", "subject", "created_at") + (("message_id",) if self.lista_con_message_id
                                                                     else ())
            return {"data": [{k: m[k] for k in campos} for m in self.mails.values()]}
        return self.mails[ruta.rsplit("/", 1)[1]]


@pytest.fixture
def todo(monkeypatch):
    def armar(**env):
        correo = _modulo(monkeypatch, **env)
        plataforma, resend = Plataforma(), Resend()
        monkeypatch.setattr(correo, "pedir_a_la_plataforma", plataforma)
        monkeypatch.setattr(correo, "pedir", resend)
        monkeypatch.setattr(correo.time, "sleep", lambda s: None)
        return correo, plataforma, resend
    return armar


# ---------------------------------------------------------------------------
# Solo Gmail
# ---------------------------------------------------------------------------

def test_sin_responder_a_arranca_y_lee_la_casilla_de_gmail(todo, tmp_path):
    correo, plataforma, resend = todo()
    assert not correo.resend_prendido() and correo.AGENTES_RESPONDER_A == ""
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
    # Los mismos campos que un mail de Resend, más «fuente» y «retenido».
    resend.agregar("r-1", "Emi <emi@ejemplo.test>", "x", "hola", message_id="<r@ejemplo.test>")
    con_resend = correo._armar(correo._crudo_de_resend(resend.mails["r-1"]))
    assert set(con_resend) == set(ivan) and con_resend["fuente"] == "resend"
    # Lo de afuera viene sin texto y no es de confianza; no se abrió.
    assert not afuera["de_confianza"] and afuera["texto_nuevo"] == "" and afuera["retenido"] == "de afuera"
    abiertos = [c["ids"] for m, r, c in plataforma.pedidos if r == "/escuadron/correo/recibidos/leer"]
    assert abiertos == [["gm-1"]]
    # Un solo login; Resend, ni se tocó.
    assert [r for _, r, _ in plataforma.pedidos].count("/auth/login") == 1 and resend.pedidos == []


def test_de_confianza_tambien_tiene_que_ser_de_correo_dominios(todo, tmp_path):
    correo, plataforma, _ = todo()
    # La plataforma confía en Ivan (QUIEN_PUBLICA_CORREOS) aunque su dominio no esté en CORREO_DOMINIOS de la rutina.
    plataforma.agregar("gm-1", "ivan@otro.test", "Hola", "texto", message_id="<a@otro.test>")
    (m,) = correo.leer(str(tmp_path / "p.txt"), 14)
    assert m["verificado"] and not m["de_confianza"]


def test_correo_casilla_tiene_que_ser_la_que_lee_la_plataforma(todo, monkeypatch, tmp_path):
    correo, plataforma, _ = todo()
    plataforma.casilla = "otra@gmail.test"
    with pytest.raises(SystemExit, match="CORREO_CASILLA no es la casilla que lee la plataforma"):
        correo.leer(str(tmp_path / "p.txt"), 14)
    correo, plataforma, _ = todo(CORREO_CASILLA=None)
    with pytest.raises(SystemExit, match="Falta CORREO_CASILLA"):
        correo.leer(str(tmp_path / "p.txt"), 14)
    correo, plataforma, _ = todo(VIP_API=None)
    monkeypatch.setattr(correo, "pedir_a_la_plataforma", plataforma)
    with pytest.raises(SystemExit, match="VIP_API"):
        correo.leer(str(tmp_path / "p.txt"), 14)


def test_si_gmail_no_contesta_sigue_con_resend_y_si_no_hay_resend_frena(todo, tmp_path, capsys):
    """La revisión del 22/12/2026: con Gmail caído (un 503 de IMAP, la clave, la casilla ocupada) `leer` cortaba
    entero, también lo de Resend, que andaba. Ahora, con Resend prendido, sigue con Resend y lo dice en stderr."""
    correo, plataforma, resend = todo(CORREO_CASILLA_RESEND=RESEND)
    resend.agregar(UUID, "Emi <emi@ejemplo.test>", "Re: Pedido", "Dale", message_id="<v@ejemplo.test>")
    plataforma.falla = "Gmail no contestó"
    assert [m["id"] for m in correo.leer(str(tmp_path / "p.txt"), 14)] == [UUID]
    assert "No pude leer la casilla de Gmail" in capsys.readouterr().err
    # CORREO_CASILLA que no es la de la plataforma, con Resend prendido: también sigue con Resend.
    plataforma.falla = None
    plataforma.casilla = "otra@gmail.test"
    assert [m["id"] for m in correo.leer(str(tmp_path / "p.txt"), 14)] == [UUID]
    # Sin Resend, frena: no hay de dónde leer.
    correo, plataforma, _ = todo()
    plataforma.falla = "Gmail no contestó"
    with pytest.raises(SystemExit, match="Gmail no contestó"):
        correo.leer(str(tmp_path / "p.txt"), 14)


# ---------------------------------------------------------------------------
# Las dos casillas, mientras dure la transición
# ---------------------------------------------------------------------------

def test_resend_se_prende_con_su_variable_o_con_un_responder_a_viejo(todo):
    correo, *_ = todo()
    assert not correo.resend_prendido() and correo.responder_a() == []
    correo, *_ = todo(CORREO_CASILLA_RESEND=RESEND)
    assert correo.resend_prendido() and correo.responder_a() == [] and RESEND in correo._mis_casillas()
    # Un CORREO_RESPONDER_A viejo de Resend se sigue leyendo, pero nunca se pide como respuesta: la respuesta va al Gmail.
    correo, *_ = todo(CORREO_RESPONDER_A=RESEND)
    assert correo.resend_prendido() and correo.responder_a() == [] and RESEND in correo._mis_casillas()
    # Un CORREO_RESPONDER_A que es la misma casilla de Gmail no prende nada.
    correo, *_ = todo(CORREO_RESPONDER_A=CASILLA)
    assert not correo.resend_prendido() and correo.responder_a() == [CASILLA]


def test_el_mismo_mail_en_las_dos_queda_la_copia_de_gmail(todo, tmp_path):
    correo, plataforma, resend = todo(CORREO_CASILLA_RESEND=RESEND)
    # Ivan contestó a todos un hilo viejo: le llegó a las dos casillas, con el mismo Message-ID.
    plataforma.agregar("gm-10", "ivan@ejemplo.test", "Re: Pedido", "Dale", message_id="<CAivan@ejemplo.test>")
    resend.agregar(UUID, "Ivan <ivan@ejemplo.test>", "Re: Pedido", "Dale", message_id="<CAIVAN@ejemplo.test>")
    resend.agregar("r-solo", "Emi <emi@ejemplo.test>", "Re: Campañas", "Una respuesta vieja",
                   message_id="<emi@ejemplo.test>", horas=3)
    procesados = tmp_path / "procesados.txt"
    leidos = correo.leer(str(procesados), 14)
    assert [(m["id"], m["fuente"]) for m in leidos] == [("r-solo", "resend"), ("gm-10", "gmail")]
    # La copia de Resend no se marca todavía: si la rutina no llega a contestar, el de Gmail vuelve igual.
    assert not procesados.exists()
    # Contestado el de Gmail, la copia de Resend no vuelve y queda marcada.
    procesados.write_text("gm-10\nr-solo\n", encoding="utf-8")
    assert correo.leer(str(procesados), 14) == []
    assert UUID in procesados.read_text(encoding="utf-8").split()


def test_si_se_contesto_la_copia_de_resend_no_vuelve_la_de_gmail(todo, tmp_path):
    correo, plataforma, resend = todo(CORREO_CASILLA_RESEND=RESEND)
    plataforma.agregar("gm-10", "ivan@ejemplo.test", "Re: Pedido", "Dale", message_id="<CAivan@ejemplo.test>")
    resend.agregar(UUID, "Ivan <ivan@ejemplo.test>", "Re: Pedido", "Dale", message_id="<CAivan@ejemplo.test>")
    procesados = tmp_path / "procesados.txt"
    procesados.write_text(UUID + "\n", encoding="utf-8")
    assert correo.leer(str(procesados), 14) == []
    assert "gm-10" in procesados.read_text(encoding="utf-8").split()


def test_si_resend_se_cae_sigue_con_gmail(todo, tmp_path, capsys):
    correo, plataforma, resend = todo(CORREO_CASILLA_RESEND=RESEND)
    plataforma.agregar("gm-1", "emi@ejemplo.test", "Pedido", "Hola", message_id="<a@ejemplo.test>")
    resend.falla = True
    assert [m["id"] for m in correo.leer(str(tmp_path / "p.txt"), 14)] == ["gm-1"]
    assert "No pude leer la casilla de Resend de antes" in capsys.readouterr().err


def test_sin_la_variable_resend_queda_apagado(todo, tmp_path):
    correo, plataforma, resend = todo()
    plataforma.agregar("gm-1", "emi@ejemplo.test", "Pedido", "Hola", message_id="<a@ejemplo.test>")
    resend.agregar(UUID, "Ivan <ivan@ejemplo.test>", "Re: Pedido", "Dale", message_id="<x@ejemplo.test>")
    assert [m["id"] for m in correo.leer(str(tmp_path / "p.txt"), 14)] == ["gm-1"]
    assert resend.pedidos == []
    with pytest.raises(SystemExit, match="Resend, la casilla de antes, que ya no se lee"):
        correo.ver(UUID)


# ---------------------------------------------------------------------------
# ver, responder, enviar y buscar
# ---------------------------------------------------------------------------

def test_ver_y_responder_segun_la_forma_del_id(todo, tmp_path):
    correo, plataforma, resend = todo(CORREO_CASILLA_RESEND=RESEND)
    plataforma.agregar("gm-7", "emi@ejemplo.test", "Pedido", "Hola equipo", message_id="<p@ejemplo.test>",
                       cc=["ivan@ejemplo.test", CASILLA], referencias="<antes@x.test>")
    resend.agregar(UUID, "Emi <emi@ejemplo.test>", "Pedido viejo", "Hola", message_id="<v@ejemplo.test>")
    assert correo.ver("gm-7")["fuente"] == "gmail" and correo.ver(UUID)["fuente"] == "resend"
    with pytest.raises(SystemExit, match="404"):
        correo.ver("gm-404")
    cuerpo = tmp_path / "r.md"
    cuerpo.write_text("Gracias, lo vemos.", encoding="utf-8")
    correo.responder("gm-7", cuerpo.read_text(encoding="utf-8"), nombre="Clara")
    enviado = plataforma.enviados[-1]
    # A todos los del hilo, sin la casilla de Gmail; en el mismo hilo; sin «responder a».
    assert enviado["para"] == ["emi@ejemplo.test"] and enviado["cc"] == ["ivan@ejemplo.test"]
    assert enviado["reply_to"] == []
    assert enviado["cabeceras"] == {"In-Reply-To": "<p@ejemplo.test>", "References": "<antes@x.test> <p@ejemplo.test>"}
    # Con la casilla vieja de Valentina en el hilo, en su rutina (VE_PRIVADO, la única que lo contesta): a todos menos
    # a la casilla de Resend, que nunca va en una respuesta.
    correo, plataforma, _ = todo(CORREO_VE_PRIVADO="1")
    plataforma.agregar("gm-8", "emi@ejemplo.test", "Pedido del tablero", "Hola", message_id="<t@ejemplo.test>",
                       cc=["ivan@ejemplo.test", VALENTINA_VIEJA, "beto@ejemplo.test"])
    correo.responder("gm-8", "Te contesto.", nombre="Valentina")
    assert plataforma.enviados[-1]["cc"] == ["ivan@ejemplo.test", "beto@ejemplo.test"]
    # Con un CORREO_RESPONDER_A viejo de Resend todavía en la rutina, no se pide: la respuesta va al Gmail.
    correo, plataforma, _ = todo(CORREO_RESPONDER_A=RESEND)
    correo.enviar(["emi@ejemplo.test"], [], "Hola", "Texto")
    assert plataforma.enviados[-1]["reply_to"] == []
    # Uno que no es de Resend (otra casilla del equipo), sí.
    correo, plataforma, _ = todo(CORREO_RESPONDER_A="equipo@ejemplo.test")
    correo.enviar(["emi@ejemplo.test"], [], "Hola", "Texto")
    assert plataforma.enviados[-1]["reply_to"] == ["equipo@ejemplo.test"]


def test_buscar_ve_lo_que_mando_el_escuadron_por_gmail(todo):
    correo, plataforma, _ = todo()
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
    assert not any("No pude leer la casilla de Gmail" in a for a in r["avisos"])
    lista = next(r for m, r, c in plataforma.pedidos if r == "/escuadron/correo/recibidos")
    assert lista == "/escuadron/correo/recibidos"


def test_lo_mandado_por_gmail_sin_responder_a_no_es_privado(todo):
    correo, *_ = todo()
    assert correo._responde_a_otra_casilla([], vacio_es_la_casilla=True) is False
    assert correo._responde_a_otra_casilla([]) is True  # en Resend, vacío quería decir «no se sabe»
    assert correo._responde_a_otra_casilla([CASILLA]) is False
    assert correo._responde_a_otra_casilla([VALENTINA_VIEJA], vacio_es_la_casilla=True) is True
    # Una casilla *.resend.app es «otra casilla del equipo» aunque Resend esté apagado, y nunca va en una respuesta.
    assert correo._otras_casillas([VALENTINA_VIEJA, CASILLA, "emi@ejemplo.test"]) == [VALENTINA_VIEJA]
    assert correo._es_propia(VALENTINA_VIEJA) and correo._es_propia(CASILLA)
    assert correo.a_quienes({"de": "emi@ejemplo.test", "para": [VALENTINA_VIEJA, CASILLA], "cc": []}) == [
        "emi@ejemplo.test"]


# ---------------------------------------------------------------------------
# La revisión del 22/12/2026
# ---------------------------------------------------------------------------

def test_un_message_id_copiado_no_tapa_la_respuesta_de_verdad(todo, tmp_path):
    """Alguien que vio el Message-ID de una respuesta de Ivan que fue a Resend (estaba en copia) manda a la casilla de
    Gmail un mail con ese mismo Message-ID. Antes la copia de Gmail ganaba siempre: la rutina veía solo ese mail
    (retenido) y, marcado, la respuesta de Ivan en Resend se marcaba sin que nadie la leyera."""
    correo, plataforma, resend = todo(CORREO_CASILLA_RESEND=RESEND)
    resend.agregar(UUID, "Ivan <ivan@ejemplo.test>", "Re: Pedido", "A PRODUCCIÓN", message_id="<CAivan@ejemplo.test>")
    plataforma.agregar("gm-66", "malo@afuera.test", "Re: Pedido", "", message_id="<CAivan@ejemplo.test>",
                       de_confianza=False)
    procesados = tmp_path / "procesados.txt"
    assert {m["id"] for m in correo.leer(str(procesados), 14)} == {"gm-66", UUID}
    # Marcado el de afuera, la respuesta de Ivan sigue viniendo (no se marca sola).
    procesados.write_text("gm-66\n", encoding="utf-8")
    assert [m["id"] for m in correo.leer(str(procesados), 14)] == [UUID]
    assert UUID not in procesados.read_text(encoding="utf-8").split()
    # Con el mismo remitente, pero la copia de Gmail sin verificar (un From falso): tampoco la tapa.
    correo, plataforma, resend = todo(CORREO_CASILLA_RESEND=RESEND)
    resend.agregar(UUID, "Ivan <ivan@ejemplo.test>", "Re: Pedido", "A PRODUCCIÓN", message_id="<CAivan@ejemplo.test>")
    plataforma.agregar("gm-67", "ivan@ejemplo.test", "Re: Pedido", "", message_id="<CAivan@ejemplo.test>",
                       de_confianza=False, verificado=False)
    procesados.write_text("gm-67\n", encoding="utf-8")
    assert [m["id"] for m in correo.leer(str(procesados), 14)] == [UUID]


def test_una_copia_de_resend_armada_no_marca_la_de_gmail(todo, tmp_path):
    """Al revés: una copia procesada en Resend con el Message-ID de un mail de Ivan en Gmail marca la de Gmail solo
    si es del mismo remitente y, abierta, de confianza."""
    procesados = tmp_path / "procesados.txt"
    for de, dmarc in (("Malo <malo@afuera.test>", "pass"), ("Ivan <ivan@ejemplo.test>", "fail")):
        correo, plataforma, resend = todo(CORREO_CASILLA_RESEND=RESEND)
        plataforma.agregar("gm-10", "ivan@ejemplo.test", "Re: Pedido", "NO", message_id="<CAivan@ejemplo.test>")
        resend.agregar(UUID, de, "Re: Pedido", "x", message_id="<CAivan@ejemplo.test>", dmarc=dmarc)
        procesados.write_text(UUID + "\n", encoding="utf-8")
        assert [m["id"] for m in correo.leer(str(procesados), 14)] == ["gm-10"], de
        assert "gm-10" not in procesados.read_text(encoding="utf-8").split()


def test_buscar_no_saca_la_copia_de_resend_por_un_message_id_copiado(todo):
    correo, plataforma, resend = todo(CORREO_CASILLA_RESEND=RESEND)
    resend.agregar(UUID, "Ivan <ivan@ejemplo.test>", "Re: Informe de noviembre", "Va bien",
                   message_id="<CAivan@ejemplo.test>")
    plataforma.agregar("gm-66", "malo@afuera.test", "Re: Informe de noviembre", "", message_id="<CAivan@ejemplo.test>",
                       de_confianza=False)
    r = correo.buscar(["Informe de noviembre"], pausa_s=0)
    assert [m["id"] for m in r["mails"]] == [UUID] and r["mails"][0]["texto_nuevo"] == "Va bien"
    # La copia de confianza del mismo remitente en Gmail sí reemplaza a la de Resend (sin repetir).
    correo, plataforma, resend = todo(CORREO_CASILLA_RESEND=RESEND)
    resend.agregar(UUID, "Ivan <ivan@ejemplo.test>", "Re: Informe de noviembre", "Va bien",
                   message_id="<CAivan@ejemplo.test>")
    plataforma.agregar("gm-10", "ivan@ejemplo.test", "Re: Informe de noviembre", "Va bien",
                       message_id="<CAivan@ejemplo.test>")
    assert [m["id"] for m in correo.buscar(["Informe de noviembre"], pausa_s=0)["mails"]] == ["gm-10"]


def test_correo_casilla_con_la_de_resend_sigue_leyendo(todo, tmp_path, capsys):
    """Las instrucciones de Valentina decían «CORREO_CASILLA=<tu casilla>», y su casilla era la de Resend: `leer`
    cortaba en cada vuelta («CORREO_CASILLA no es la casilla que lee la plataforma») y no leía ni Gmail ni Resend.
    Ahora esa dirección cuenta como la de Resend de antes y la de Gmail se toma de la plataforma."""
    correo, plataforma, resend = todo(CORREO_CASILLA=RESEND, CORREO_VE_PRIVADO="1")
    assert correo.resend_prendido() and correo.CASILLA_GMAIL == ""
    plataforma.agregar("gm-1", "emi@ejemplo.test", "Clientes VIP: el tablero", "Hola", message_id="<a@ejemplo.test>",
                       cc=["ivan@ejemplo.test", CASILLA])
    resend.agregar(UUID, "Emi <emi@ejemplo.test>", "Re: VIP", "Hola", message_id="<v@ejemplo.test>")
    assert {m["id"] for m in correo.leer(str(tmp_path / "p.txt"), 14)} == {"gm-1", UUID}
    assert "CORREO_CASILLA tiene la dirección de Resend" in capsys.readouterr().err
    # Contesta desde su rutina, sin sumar a la casilla de Gmail ni a la de Resend.
    correo.responder("gm-1", "Te contesto.", nombre="Valentina")
    assert plataforma.enviados[-1]["para"] == ["emi@ejemplo.test"] and plataforma.enviados[-1]["cc"] == [
        "ivan@ejemplo.test"]
    # `ver` en una vuelta nueva (sin pasar por la lista) también aprende la casilla.
    correo, plataforma, _ = todo(CORREO_CASILLA=RESEND)
    plataforma.agregar("gm-2", "emi@ejemplo.test", "Pedido", "Hola", message_id="<b@ejemplo.test>")
    assert correo.ver("gm-2")["id"] == "gm-2"


def test_un_mail_de_confianza_que_no_se_pudo_abrir_no_vuelve_vacio(todo, tmp_path, capsys):
    """Si uno de confianza no vuelve de /recibidos/leer, `leer` usaba lo de la lista: de_confianza true, sin texto y
    sin `retenido`, y la rutina lo marcaba sin haberlo leído."""
    correo, plataforma, _ = todo()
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


def test_apagado_resend_lo_mandado_en_la_transicion_no_es_privado(todo):
    """En la transición todo salió con «responder a» la casilla de Resend del Escuadrón. Sacada la variable, esa
    dirección ya no era de la rutina y `buscar` mostraba cada informe del Escuadrón de esos días como privado."""
    correo, plataforma, _ = todo()
    assert not correo.resend_prendido()
    plataforma.agregar("gm-1", CASILLA, "🌙 Informe de noviembre", "Emilia, va el informe.",
                       message_id="<i@gmail.test>", tipo="mandado", de_nombre="Clara · Escuadrón Lechuza",
                       para=["emi@ejemplo.test"], responder_a=[RESEND], horas=5)
    (informe,) = correo.buscar(["Informe de noviembre"])["mails"]
    assert informe["privado"] is False and informe["texto_nuevo"] == "Emilia, va el informe."
    # La de Valentina (otra del mismo dominio) sigue siendo de su rutina.
    assert correo._responde_a_otra_casilla([VALENTINA_VIEJA], vacio_es_la_casilla=True) is True
    assert correo._responde_a_otra_casilla([RESEND], vacio_es_la_casilla=True) is False


def test_buscar_avisa_si_la_lista_quedo_corta_o_hay_mails_en_spam(todo):
    correo, plataforma, _ = todo()
    plataforma.agregar("gm-2", "emi@ejemplo.test", "Re: Informe de noviembre", "Gracias", message_id="<r@x.test>")
    plataforma.hay_mas = True
    plataforma.spam = 2
    avisos = " ".join(correo.buscar(["Informe de noviembre"])["avisos"])
    assert "más mails de esos días de los que entran" in avisos and "2 mails de gente de confianza en Spam" in avisos


def test_responder_no_contesta_una_respuesta_automatica(todo, tmp_path):
    correo, plataforma, _ = todo()
    plataforma.agregar("gm-9", "emi@ejemplo.test", "Respuesta automática: Cambios de precio", "Estoy de vacaciones",
                       message_id="<oof@ejemplo.test>", automatico=True)
    (m,) = correo.leer(str(tmp_path / "p.txt"), 14)
    assert m["automatico"] is True and m["responde_al_escuadron"] is False
    with pytest.raises(SystemExit, match="respuesta automática"):
        correo.responder("gm-9", "Gracias", nombre="Clara")
    assert plataforma.enviados == []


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
    congelada (en la vuelta siguiente, los mismos mails otra vez)."""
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
