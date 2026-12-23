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

    def agregar(self, id_, de, asunto, texto="", *, message_id, horas=1.0, de_confianza=True, verificado=True,
                tipo="recibido", para=None, cc=None, responder_a=None, de_nombre="", html="", referencias=""):
        self.mails[id_] = {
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
            return {"casilla": self.casilla, "hay_mas": False,
                    "mails": [self._liviano(m) for m in self.mails.values() if propios or m["tipo"] == "recibido"]}
        if camino == "/escuadron/correo/recibidos/leer":
            assert len(cuerpo["ids"]) <= 10
            esta = [self.mails[i] for i in cuerpo["ids"] if i in self.mails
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

    def agregar(self, id_, de, asunto, texto, *, message_id, horas=1.0, para=RESEND):
        self.mails[id_] = {"id": id_, "from": de, "to": [para], "subject": asunto, "created_at": hace(horas),
                           "text": texto, "headers": {"to": para}, "authentication": {"dmarc": "pass"},
                           "message_id": message_id}
        return self

    def __call__(self, metodo, ruta, cuerpo=None):
        self.pedidos.append(ruta)
        if self.falla:
            raise SystemExit("Resend respondió 401: restricted_api_key")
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


def test_si_gmail_no_contesta_leer_frena(todo, tmp_path):
    correo, plataforma, _ = todo(CORREO_CASILLA_RESEND=RESEND)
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
    correo, *_ = todo(CORREO_RESPONDER_A=RESEND)
    assert correo.resend_prendido() and correo.responder_a() == [RESEND]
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
    # Con un CORREO_RESPONDER_A viejo todavía en la rutina, se respeta.
    correo, plataforma, _ = todo(CORREO_RESPONDER_A=RESEND)
    correo.enviar(["emi@ejemplo.test"], [], "Hola", "Texto")
    assert plataforma.enviados[-1]["reply_to"] == [RESEND]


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
