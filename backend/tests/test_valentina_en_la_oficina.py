"""Valentina le cuenta a la oficina del Escuadrón qué está haciendo (14/12/2026).

Ivan: «Hoy los 7 pausados aparecerían descansando y Valentina trabajando».
Sus tres clientes de la plataforma (las campañas, los precios de los lunes y
Clientes VIP) avisan en los pasos largos con PUT /escuadron/estado/valentina,
por un rato; después vuelve a descansar sola. Lo que se fija acá, sin red:

- lo que mandan cabe en lo que acepta la ruta (estado, frase y minutos);
- cada comando largo avisa antes de trabajar;
- si la plataforma no lo acepta (sin permiso, caída, sin red), el trabajo
  sigue igual: un solo intento y nunca tira.
"""
import importlib.util
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

from app.services import escuadron

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
for carpeta in (SCRIPTS, SCRIPTS / "campanas"):
    if str(carpeta) not in sys.path:
        sys.path.insert(0, str(carpeta))
import plataforma_campanas as pc  # noqa: E402
import plataforma_precios as pp  # noqa: E402

VIP_API = Path(__file__).resolve().parents[2] / ".claude" / "skills" / "clientes-vip-analisis" / "scripts" / "vip_api.py"
FECHA = "2026-12-14"
AVISO = ("PUT", "/escuadron/estado/valentina")


def _vip():
    if not VIP_API.is_file():
        pytest.skip("No está el cliente de Clientes VIP (.claude/skills)")
    spec = importlib.util.spec_from_file_location("vip_api_de_valentina", VIP_API)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class _Respuesta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Plataforma:
    """Una plataforma falsa: contesta según el método y la ruta, y anota los pedidos."""

    def __init__(self, rutas):
        self.rutas, self.pedidos = rutas, []

    def __call__(self, req, timeout=None):
        ruta = req.full_url.split("/api/v1", 1)[1]
        cuerpo = json.loads(req.data) if req.data else None
        self.pedidos.append((req.get_method(), ruta, cuerpo, timeout))
        r = self.rutas.get((req.get_method(), ruta))
        if r is None:
            raise urllib.error.HTTPError(req.full_url, 404, "no", {}, io.BytesIO(b"{}"))
        if isinstance(r, Exception):
            raise r
        return _Respuesta(r if isinstance(r, bytes) else json.dumps(r).encode())


def _cliente(clase, rutas):
    falsa = _Plataforma({("POST", "/auth/login"): {"access_token": "tok"}, **rutas})
    return clase("https://plataforma.falsa/api/v1", "agente@falso.test", "clave-de-mentira", falsa), falsa


def _avisos(falsa):
    return [(p[2], p[3]) for p in falsa.pedidos if p[:2] == AVISO]


def test_lo_que_cuentan_cabe_en_lo_que_acepta_la_oficina():
    vip = _vip()
    for tabla in (pc.EN_LA_OFICINA, pp.EN_LA_OFICINA, vip.EN_LA_OFICINA):
        for que_hace, minutos in tabla.values():
            assert 0 < len(que_hace) <= escuadron.MAX_QUE_HACE, que_hace
            assert 1 <= minutos <= escuadron.MAX_MINUTOS, que_hace
    # Solo comandos que existen (y ningún dato de los clientes en la frase).
    assert set(pc.EN_LA_OFICINA) == {"esperar", "bajar", "subir-dia"}
    assert set(pp.EN_LA_OFICINA) == {"esperar", "bajar"}
    assert set(vip.EN_LA_OFICINA) == {"procesados", "bajar", "publicar"}


def test_contar_manda_lo_que_hace_una_sola_vez_y_con_poco_plazo():
    p, falsa = _cliente(pc.Plataforma, {AVISO: {"clave": "valentina", "estado": "trabajando"}})
    assert p.contar("Leyendo las campañas de la competencia de hoy", 90) is True
    assert _avisos(falsa) == [({"estado": "trabajando", "que_hace": "Leyendo las campañas de la competencia de hoy",
                                "minutos": 90}, 15)]


@pytest.mark.parametrize("falla", [
    urllib.error.HTTPError("x", 403, "no", {}, io.BytesIO(b"Permiso requerido")),
    urllib.error.HTTPError("x", 503, "no", {}, io.BytesIO(b"caida")),
    urllib.error.URLError(ConnectionRefusedError()),
    None,  # la ruta todavía no está (404)
])
def test_si_la_oficina_no_lo_acepta_el_trabajo_sigue(falla, tmp_path):
    rutas = {("GET", f"/campanas/estado?fecha={FECHA}"): {"estado": "terminada"},
             ("GET", "/campanas/lecturas"): {}}
    if falla is not None:
        rutas[AVISO] = falla
    p, falsa = _cliente(pc.Plataforma, rutas)
    assert p.contar("Algo", 10) is False
    assert len(_avisos(falsa)) == 1  # un solo intento, sin esperar
    # Y el comando hace lo suyo igual.
    assert pc.main(["bajar", "--destino", str(tmp_path), "--fecha", FECHA], plataforma=p) == 0
    assert json.loads((tmp_path / "plataforma.json").read_text(encoding="utf-8"))["fecha"] == FECHA


def test_las_campanas_avisan_antes_de_cada_paso_largo(tmp_path):
    p, falsa = _cliente(pc.Plataforma, {AVISO: {}, ("GET", f"/campanas/estado?fecha={FECHA}"): {"estado": "terminada"},
                                        ("GET", "/campanas/lecturas"): {}})
    assert pc.main(["esperar", "--fecha", FECHA], plataforma=p) == 0
    assert pc.main(["bajar", "--destino", str(tmp_path), "--fecha", FECHA], plataforma=p) == 0
    assert pc.main(["estado", "--fecha", FECHA], plataforma=p) == 0  # este no
    assert [c["que_hace"] for c, _ in _avisos(falsa)] == [pc.EN_LA_OFICINA["esperar"][0], pc.EN_LA_OFICINA["bajar"][0]]
    # Avisa antes de ponerse a trabajar.
    rutas = [x[1] for x in falsa.pedidos]
    assert rutas.index(AVISO[1]) < rutas.index(f"/campanas/estado?fecha={FECHA}")


def test_el_turno_de_correo_baja_el_dia_sin_contarle_a_la_oficina(tmp_path):
    """El turno de correo baja el día solo para contestar una respuesta a las campañas (21/12/2026): con
    --sin-oficina no pone a Valentina «Leyendo las campañas de la competencia de hoy» una hora y media, y con
    --tope 0 no baja banners para leer (eso es de la rutina de las 8). Lo demás, igual."""
    p, falsa = _cliente(pc.Plataforma, {
        AVISO: {}, ("GET", f"/campanas/dia?fecha={FECHA}"): {"fecha": FECHA, "promos": []},
        ("GET", "/campanas/dias"): ["2026-12-11", FECHA], ("GET", "/campanas/dia?fecha=2026-12-11"): {"fecha": "2026-12-11"},
        ("GET", "/campanas/lecturas"): {}, ("GET", f"/campanas/estado?fecha={FECHA}"): {"estado": "terminada"},
        ("GET", f"/campanas/banners?fecha={FECHA}"): [{"huella": "a" * 40, "leida": False, "guardada": True}],
        ("GET", f"/campanas/banners/{'a' * 40}"): b"jpg"})
    assert pc.main(["bajar", "--destino", str(tmp_path), "--fecha", FECHA, "--tope", "0", "--sin-oficina"],
                   plataforma=p) == 0
    assert pc.main(["estado", "--fecha", FECHA, "--sin-oficina"], plataforma=p) == 0
    assert pc.main(["esperar", "--fecha", FECHA, "--minutos", "0", "--sin-oficina"], plataforma=p) == 0
    assert _avisos(falsa) == []
    assert not any(r.startswith("/campanas/banners/") for _, r, *_ in falsa.pedidos)  # ningún banner
    assert (tmp_path / f"campanas_{FECHA}.json").is_file() and (tmp_path / "historial" / "2026-12-11.json").is_file()
    # Sin el modificador, como siempre: avisa.
    assert pc.main(["bajar", "--destino", str(tmp_path), "--fecha", FECHA, "--tope", "0"], plataforma=p) == 0
    assert [c["que_hace"] for c, _ in _avisos(falsa)] == [pc.EN_LA_OFICINA["bajar"][0]]


def test_los_precios_de_los_lunes_tambien_avisan(tmp_path):
    p, falsa = _cliente(pp.PlataformaPrecios, {AVISO: {},
                                                ("GET", f"/precios-semana/estado?fecha={FECHA}"): {"estado": "terminada"}})
    pp.main(["bajar", "--destino", str(tmp_path), "--fecha", FECHA], plataforma=p)
    assert [c for c, _ in _avisos(falsa)] == [
        {"estado": "trabajando", "que_hace": pp.EN_LA_OFICINA["bajar"][0], "minutos": pp.EN_LA_OFICINA["bajar"][1]}]


def test_clientes_vip_avisa_y_si_falla_sigue(monkeypatch):
    vip = _vip()
    pedidos = []

    def abrir(req, timeout=None):
        pedidos.append((req.get_method(), req.full_url, json.loads(req.data), timeout))
        return _Respuesta(b"{}")

    monkeypatch.setattr(vip.urllib.request, "urlopen", abrir)
    assert vip.contar("Analizando Clientes VIP", 180) is True
    ((metodo, url, cuerpo, plazo),) = pedidos
    assert (metodo, url.endswith("/escuadron/estado/valentina"), cuerpo, plazo) == (
        "PUT", True, {"estado": "trabajando", "que_hace": "Analizando Clientes VIP", "minutos": 180}, 15)

    def sin_permiso(req, timeout=None):
        pedidos.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 503, "no", {}, io.BytesIO(b"caida"))

    pedidos.clear()
    monkeypatch.setattr(vip.urllib.request, "urlopen", sin_permiso)
    assert vip.contar("Analizando Clientes VIP", 180) is False  # no tira (ni SystemExit)
    assert len(pedidos) == 1  # un solo intento
