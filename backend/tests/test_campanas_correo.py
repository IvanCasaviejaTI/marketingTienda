"""El hilo de campañas no se mezcla con el de Clientes VIP. Los mails de campañas salen con su propia
dirección de respuesta (campanas@ del mismo dominio de recepción de Resend) y `leer` le da a cada
rutina solo lo que le escribieron a la suya: la de Clientes VIP no ve (ni marca como atendidas) las
respuestas de marketing a las campañas, y al revés. Sin red: se reemplaza el pedido a Resend."""
import datetime as dt
import importlib
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts"))

CAMPANAS = "campanas@entrada.test"
VALENTINA = "valentina@entrada.test"


def _correo(monkeypatch, responder_a):
    monkeypatch.setenv("CORREO_RESPONDER_A", responder_a)
    monkeypatch.setenv("CORREO_DOMINIOS", "ejemplo.test")
    monkeypatch.setenv("CORREO_COPIA_SIEMPRE", "ivan@ejemplo.test")
    import correo
    correo = importlib.reload(correo)
    ahora = dt.datetime.now(dt.timezone.utc).isoformat()
    recibidos = [
        {"id": "m1", "from": "Lucía <lucia@ejemplo.test>", "to": [CAMPANAS], "created_at": ahora},
        {"id": "m2", "from": "Emilia <emilia@ejemplo.test>", "to": [VALENTINA], "created_at": ahora},
    ]
    enviados = []

    def pedir(metodo, ruta, cuerpo=None):
        if ruta.startswith("/emails/receiving?"):
            return {"data": recibidos}
        if ruta.startswith("/emails/receiving/"):
            m = next(x for x in recibidos if x["id"] == ruta.rsplit("/", 1)[1])
            return {**m, "subject": "Re: 🏷️ Campañas", "text": "Gracias", "authentication": {"dmarc": "pass"}}
        enviados.append(cuerpo)
        return {"id": "nuevo"}

    monkeypatch.setattr(correo, "pedir", pedir)
    return correo, enviados


def test_la_rutina_de_campanas_lee_solo_lo_de_campanas(monkeypatch, tmp_path):
    correo, _ = _correo(monkeypatch, CAMPANAS)
    assert [m["id"] for m in correo.leer(str(tmp_path / "procesados.txt"), 14)] == ["m1"]


def test_la_rutina_de_clientes_vip_no_ve_las_respuestas_de_campanas(monkeypatch, tmp_path):
    correo, _ = _correo(monkeypatch, VALENTINA)
    assert [m["id"] for m in correo.leer(str(tmp_path / "procesados.txt"), 14)] == ["m2"]


def test_el_mail_de_campanas_pide_la_respuesta_a_su_casilla(monkeypatch):
    correo, enviados = _correo(monkeypatch, CAMPANAS)
    correo.enviar(["lucia@ejemplo.test"], [], "🏷️ Campañas de la competencia · 08/12", "Hola",
                  nombre="Valentina", permitidos=["lucia@ejemplo.test", "ivan@ejemplo.test"])
    assert enviados[0]["reply_to"] == [CAMPANAS]
    assert enviados[0]["cc"] == ["ivan@ejemplo.test"]
