"""Conectar el Drive del Escuadrón (autorizar_drive.py) y subir una carpeta a mano (subir_a_drive.py), sin red:
Google, Render y la API de Drive son falsos. Nunca se imprime el permiso ni las claves."""
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import autorizar_drive as ad  # noqa: E402
import drive_escuadron as de  # noqa: E402
import subir_a_drive as sd  # noqa: E402
from drive_falso import Respuesta, drive_de_prueba  # noqa: E402

PERMISO = "1//permiso-duradero-de-prueba"


@pytest.fixture(autouse=True)
def _sin_entorno(monkeypatch):
    for v in ("DRIVE_ESCUADRON_REFRESH_TOKEN", "DRIVE_ESCUADRON_CLIENT_ID", "DRIVE_ESCUADRON_CLIENT_SECRET",
              "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "DRIVE_ESCUADRON_CUENTA", "SMTP_USER",
              "RENDER_API_KEY", "RENDER_SERVICE_ID", "PRECIOS_DRIVE_SEMANAS"):
        monkeypatch.delenv(v, raising=False)


class Google:
    """El canje del código y Render, falsos: anotan lo que reciben."""

    def __init__(self, respuesta=None):
        """`respuesta`: lo que contesta el canje (vacía: Google lo rechaza)."""
        self.respuesta = {"access_token": "a", "refresh_token": PERMISO, "scope": de.SCOPE} if respuesta is None \
            else respuesta
        self.recibido: list = []

    def post(self, url, data=None, timeout=None):
        self.recibido.append(("POST", url, data))
        return Respuesta(200, self.respuesta) if self.respuesta else Respuesta(400, {"error": "invalid_grant"})

    def put(self, url, json=None, headers=None, timeout=None):
        self.recibido.append(("PUT", url, json, headers))
        return Respuesta(200, {"key": url.rsplit("/", 1)[-1]})


# ── autorizar_drive.py ────────────────────────────────────────────────────────

def test_el_cliente_sale_del_json_de_la_consola_o_del_entorno():
    assert ad.cliente_de_json({"installed": {"client_id": "i", "client_secret": "s"}}) == ("i", "s")
    assert ad.cliente_de_json({"web": {"client_id": "w", "client_secret": "s"}}) == ("w", "s")
    assert ad.cliente_de_json({"web": {"client_id": "w"}}) is None
    assert ad.cliente_del_entorno({"GOOGLE_CLIENT_ID": "g", "GOOGLE_CLIENT_SECRET": "gs"}) == ("g", "gs")
    assert ad.cliente_del_entorno({"DRIVE_ESCUADRON_CLIENT_ID": "d", "DRIVE_ESCUADRON_CLIENT_SECRET": "ds",
                                   "GOOGLE_CLIENT_ID": "g", "GOOGLE_CLIENT_SECRET": "gs"}) == ("d", "ds")


def test_el_link_pide_solo_drive_file_y_el_permiso_duradero():
    link = ad.link_de_permiso("cliente.apps", "http://localhost:8765/", "estado", "escuadron@prueba.uy")
    u = urlparse(link)
    qs = {k: v[0] for k, v in parse_qs(u.query).items()}
    assert f"{u.scheme}://{u.netloc}{u.path}" == de.AUTH_URL
    assert qs == {"client_id": "cliente.apps", "redirect_uri": "http://localhost:8765/", "response_type": "code",
                  "scope": "https://www.googleapis.com/auth/drive.file", "access_type": "offline",
                  "prompt": "consent", "state": "estado", "login_hint": "escuadron@prueba.uy"}


def test_el_codigo_sale_de_la_direccion_a_la_que_volvio_y_tiene_que_ser_de_este_pedido():
    assert ad.codigo_de("http://localhost:8765/?state=abc&code=4/xyz&scope=x", "abc") == "4/xyz"
    assert ad.codigo_de("  4/solo-el-codigo ", "abc") == "4/solo-el-codigo"
    with pytest.raises(SystemExit, match="no es de este pedido"):
        ad.codigo_de("http://localhost:8765/?state=otro&code=4/xyz", "abc")
    with pytest.raises(SystemExit, match="Cancelar"):
        ad.codigo_de("http://localhost:8765/?error=access_denied&state=abc", "abc")


def test_el_canje_revisa_que_venga_el_permiso_duradero_y_el_drive():
    g = Google()
    assert ad.canjear("4/xyz", "c", "s", "http://localhost:8765/", g)["refresh_token"] == PERMISO
    assert g.recibido[0][2] == {"code": "4/xyz", "client_id": "c", "client_secret": "s",
                                "redirect_uri": "http://localhost:8765/", "grant_type": "authorization_code"}
    with pytest.raises(SystemExit, match="refresh token"):
        ad.canjear("4/xyz", "c", "s", "r", Google({"access_token": "a", "scope": de.SCOPE}))
    with pytest.raises(SystemExit, match="dejar tildado"):
        ad.canjear("4/xyz", "c", "s", "r", Google({"access_token": "a", "refresh_token": "x", "scope": "openid"}))
    with pytest.raises(SystemExit, match="invalid_grant"):
        ad.canjear("4/xyz", "c", "s", "r", Google(respuesta={}))


def test_render_recibe_el_permiso_y_su_cliente_sin_imprimirlos(capsys):
    g = Google()
    cred = {"client_id": "c", "client_secret": "s", "refresh_token": PERMISO}
    cargadas = ad.cargar_en_render(cred, "rnd_clave", "srv-prueba", g)
    assert cargadas == ["DRIVE_ESCUADRON_REFRESH_TOKEN", "DRIVE_ESCUADRON_CLIENT_ID", "DRIVE_ESCUADRON_CLIENT_SECRET"]
    assert [(x[1], x[2]) for x in g.recibido] == [
        ("https://api.render.com/v1/services/srv-prueba/env-vars/DRIVE_ESCUADRON_REFRESH_TOKEN", {"value": PERMISO}),
        ("https://api.render.com/v1/services/srv-prueba/env-vars/DRIVE_ESCUADRON_CLIENT_ID", {"value": "c"}),
        ("https://api.render.com/v1/services/srv-prueba/env-vars/DRIVE_ESCUADRON_CLIENT_SECRET", {"value": "s"})]
    assert PERMISO not in capsys.readouterr().out


def _pedido_abierto(tmp_path: Path) -> Path:
    ruta = tmp_path / "drive_escuadron.json"
    (tmp_path / "drive_escuadron.pendiente.json").write_text(json.dumps(
        {"client_id": "c", "client_secret": "s", "redirect": "http://localhost:8765/", "state": "abc"}))
    return ruta


def test_con_el_codigo_del_celular_guarda_el_permiso_en_la_pc_sin_imprimirlo(tmp_path, monkeypatch, capsys):
    ruta = _pedido_abierto(tmp_path)
    monkeypatch.setattr(ad, "canjear", lambda codigo, cid, sec, red: {"refresh_token": PERMISO} if codigo == "4/x" else {})
    monkeypatch.setattr(de.Drive, "espacio", lambda self, estricto=False: {
        "cuenta": "escuadron@prueba.uy", "usado_gb": 1.5, "total_gb": 15.0})
    rc = ad.main(["--codigo", "http://localhost:8765/?state=abc&code=4/x", "--credenciales", str(ruta),
                  "--cuenta", "Escuadron@prueba.uy"])
    assert rc == 0
    guardado = json.loads(ruta.read_text(encoding="utf-8"))
    assert {k: guardado[k] for k in ("client_id", "client_secret", "refresh_token", "cuenta")} == {
        "client_id": "c", "client_secret": "s", "refresh_token": PERMISO, "cuenta": "escuadron@prueba.uy"}
    assert not (tmp_path / "drive_escuadron.pendiente.json").exists()
    salida = capsys.readouterr().out
    assert "quedó conectado (13.5 GB libres de 15.0)" in salida and PERMISO not in salida
    # Y subir_a_drive.py lo encuentra.
    assert de.credenciales(ruta, env={})["refresh_token"] == PERMISO


def test_si_se_entro_con_otra_cuenta_no_guarda_nada(tmp_path, monkeypatch):
    ruta = _pedido_abierto(tmp_path)
    monkeypatch.setattr(ad, "canjear", lambda *a: {"refresh_token": PERMISO})
    monkeypatch.setattr(de.Drive, "espacio", lambda self, estricto=False: {"cuenta": "otra@gmail.com"})
    monkeypatch.setenv("SMTP_USER", "escuadron@prueba.uy")
    assert ad.main(["--codigo", "4/x", "--credenciales", str(ruta)]) == 5
    assert not ruta.exists()


def test_si_falta_habilitar_la_api_de_drive_lo_dice_y_no_guarda_nada(tmp_path, monkeypatch, capsys):
    ruta = _pedido_abierto(tmp_path)
    monkeypatch.setattr(ad, "canjear", lambda *a: {"refresh_token": PERMISO})

    def sin_api(self, estricto=False):
        raise de.ErrorDeDrive(403, "accessNotConfigured")
    monkeypatch.setattr(de.Drive, "espacio", sin_api)
    assert ad.main(["--codigo", "4/x", "--credenciales", str(ruta)]) == 6
    assert "habilitar la Google Drive API" in capsys.readouterr().out and not ruta.exists()


def test_sin_cliente_dice_que_falta(tmp_path, capsys):
    assert ad.main(["--credenciales", str(tmp_path / "x.json")]) == 2
    assert "Falta el cliente OAuth" in capsys.readouterr().out


def test_con_link_solo_imprime_el_link_y_deja_el_pedido_abierto(tmp_path, capsys):
    cliente = tmp_path / "client_secret.json"
    cliente.write_text(json.dumps({"installed": {"client_id": "c.apps", "client_secret": "s"}}))
    ruta = tmp_path / "drive_escuadron.json"
    assert ad.main(["--cliente", str(cliente), "--link", "--credenciales", str(ruta)]) == 0
    salida = capsys.readouterr().out
    assert "https://accounts.google.com/o/oauth2/v2/auth?client_id=c.apps" in salida
    pendiente = json.loads((tmp_path / "drive_escuadron.pendiente.json").read_text(encoding="utf-8"))
    assert pendiente["state"] in salida and not ruta.exists()


# ── subir_a_drive.py ──────────────────────────────────────────────────────────

def _carpeta(tmp_path: Path) -> Path:
    carpeta = tmp_path / "Scrapeo total 29-12"
    (carpeta / "sub").mkdir(parents=True)
    for nombre in ("Precios Disco 2026-12-29 (parte 1 de 2).xlsx", "Precios Géant 2026-12-29.xlsx",
                   "Precios AMV 2026-12-29.xlsx"):
        (carpeta / nombre).write_bytes(nombre.encode("utf-8"))
    (carpeta / "~$Precios AMV 2026-12-29.xlsx").write_bytes(b"lock de Excel")
    (carpeta / "notas.txt").write_text("no")
    (carpeta / "sub" / "Precios Ta-Ta 2026-12-29.xlsx").write_bytes(b"no")
    return carpeta


def test_sube_los_excel_de_la_carpeta_como_una_semana(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    assert [p.name for p in sd.archivos_de(carpeta)] == [
        "Precios AMV 2026-12-29.xlsx", "Precios Disco 2026-12-29 (parte 1 de 2).xlsx", "Precios Géant 2026-12-29.xlsx"]
    drive, api, _ = drive_de_prueba()
    assert sd.main(["--carpeta", str(carpeta), "--semana", "2026-12-29"], drive=drive) == 0
    semana = api.buscar("2026-12-29", api.buscar(de.RAIZ)["id"])
    assert sorted(f["name"] for f in api.hijos(semana["id"])) == [p.name for p in sd.archivos_de(carpeta)]
    assert semana["permisos"][0]["type"] == "anyone"
    assert f"https://drive.google.com/drive/folders/{semana['id']}" in capsys.readouterr().out


def test_sin_permiso_o_con_la_semana_mal_escrita_no_sube_nada(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    assert sd.main(["--carpeta", str(carpeta), "--semana", "2026-12-29",
                    "--credenciales", str(tmp_path / "no-esta.json")]) == 3
    assert "autorizar_drive.py" in capsys.readouterr().out
    drive, api, _ = drive_de_prueba()
    assert sd.main(["--carpeta", str(carpeta), "--semana", "29-12"], drive=drive) == 2
    assert sd.main(["--carpeta", str(tmp_path / "no-esta"), "--semana", "2026-12-29"], drive=drive) == 2
    assert api.pedidos == []


def test_si_drive_falla_lo_dice_sin_la_direccion_de_la_subida(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    drive, api, _ = drive_de_prueba(lleno_en="Precios Géant 2026-12-29.xlsx")
    assert sd.main(["--carpeta", str(carpeta), "--semana", "2026-12-29"], drive=drive) == 1
    salida = capsys.readouterr().out
    assert "storageQuotaExceeded" in salida and "upload_id" not in salida
    assert api.buscar("2026-12-29", api.buscar(de.RAIZ)["id"]) is None
