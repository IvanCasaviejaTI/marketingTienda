"""Una plataforma de mentira para las pruebas de correo.py (.claude/skills/correo-del-equipo/scripts/correo.py).

Desde el 30/12/2026 el correo del Escuadrón va solo por la casilla de Gmail, a través de la plataforma (Resend está
apagado): `leer`, `ver`, `responder` y `buscar` le piden la casilla a GET /escuadron/correo/recibidos y POST
/escuadron/correo/recibidos/leer, y `enviar` le pasa el mail a POST /escuadron/correo/enviar. `Plataforma` hace de
esas rutas y del login (sin red): se la pone en lugar de `correo.pedir_a_la_plataforma`.

    correo, plataforma = armar(monkeypatch, CORREO_VE_PRIVADO="1")
    plataforma.agregar("gm-1", "ivan@ejemplo.test", "Re: Pedido", "Dale", message_id="<a@ejemplo.test>")
    correo.leer(str(tmp_path / "p.txt"), 14)
    plataforma.enviados[-1]["para"]

Las direcciones son inventadas.
"""
import datetime as dt
import importlib
import sys
import urllib.parse
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts"))

CASILLA = "escuadron.prueba@gmail.test"
AHORA = dt.datetime.now(dt.timezone.utc)
VARIABLES_DE_ANTES = ("CORREO_RESPONDER_A", "CORREO_CASILLA_RESEND", "CORREO_CASILLA_VIEJA",
                      "CORREO_CASILLAS_COMPARTIDAS", "CORREO_ENVIO", "RESEND_API_KEY")
STORAGE = ("PRECIOS_S3_ENDPOINT", "PRECIOS_S3_REGION", "PRECIOS_S3_KEY_ID", "PRECIOS_S3_SECRET")


def hace(horas: float) -> str:
    return (AHORA - dt.timedelta(hours=horas)).isoformat()


def cargar(monkeypatch, **env):
    """correo.py recién cargado, con las variables de una rutina (las de `env` pisan las de siempre; None la saca)."""
    base = {"CORREO_CASILLA": CASILLA, "CORREO_DOMINIOS": "ejemplo.test", "CORREO_COPIA_SIEMPRE": "ivan@ejemplo.test",
            "VIP_API": "https://plataforma.test/api/v1", "VIP_EMAIL": "agente@ejemplo.test",
            "VIP_CLAVE": "clave-del-agente", "CORREO_VE_PRIVADO": None}
    for k in VARIABLES_DE_ANTES + STORAGE:
        monkeypatch.delenv(k, raising=False)
    for k, v in {**base, **env}.items():
        if v is None:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, v)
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

    def agregar(self, id_, de, asunto, texto="", *, message_id=None, horas=1.0, de_confianza=True, verificado=True,
                tipo="recibido", para=None, cc=None, responder_a=None, de_nombre="", html="", referencias="",
                automatico=False, responde_al_escuadron=False, recibido_en=None):
        """Un mail en la casilla. `de_confianza` como lo diría la plataforma (verificado y de un dominio o una persona
        de confianza): si no, viene sin texto («de afuera»)."""
        self.mails[id_] = {
            "automatico": automatico, "responde_al_escuadron": responde_al_escuadron,
            "id": id_, "fuente": "gmail", "tipo": tipo, "message_id": message_id or f"<{id_}@x.test>", "de": de,
            "de_nombre": de_nombre, "para": [self.casilla] if para is None else para, "cc": cc or [],
            "recibido_en": [self.casilla] if recibido_en is None else recibido_en, "asunto": asunto,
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

    def rutas(self) -> list[str]:
        return [r for _, r, _ in self.pedidos]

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
            return {"id": f"nuevo-{len(self.enviados)}"}
        raise AssertionError(f"ruta inesperada {camino}")


def armar(monkeypatch, **env):
    """correo.py con una Plataforma de mentira en lugar de la red: (correo, plataforma)."""
    correo = cargar(monkeypatch, **env)
    plataforma = Plataforma()
    monkeypatch.setattr(correo, "pedir_a_la_plataforma", plataforma)
    return correo, plataforma
