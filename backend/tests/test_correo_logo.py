"""El logo del Escuadrón arriba de cada mail (Ivan, 21/12/2026: «tenés que ponerle un loguito al cuerpo del mail»)."""
import importlib
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts"))
LOGO = RAIZ / "frontend" / "public" / "escuadron" / "logo-mail.png"


def _modulo(monkeypatch, logo=None):
    monkeypatch.setenv("CORREO_RESPONDER_A", "agentes@recibe.test")
    if logo is None:
        monkeypatch.delenv("CORREO_LOGO_URL", raising=False)
    else:
        monkeypatch.setenv("CORREO_LOGO_URL", logo)
    import correo
    return importlib.reload(correo)


def test_el_mail_lleva_el_logo_arriba(monkeypatch):
    c = _modulo(monkeypatch)
    html = c.a_html("Hola, equipo.\n\n- uno\n- dos")
    assert html.index("logo-mail.png") < html.index("Hola, equipo.")
    assert 'alt="Escuadrón Lechuza"' in html and 'width="120"' in html
    assert c.LOGO_URL.startswith("https://") and c.LOGO_URL.endswith("/escuadron/logo-mail.png")


def test_el_logo_va_sin_franja_de_color(monkeypatch):
    # Ivan, 22/12/2026: «¿podrías no ponerle ese fondo marronasi?». El logo va solo, centrado, sobre el fondo
    # del mail: sin background ni bgcolor (en Outlook era una caja marrón) y en una tabla para Outlook viejo.
    c = _modulo(monkeypatch)
    arriba = c._encabezado().lower()
    assert "background" not in arriba and "bgcolor" not in arriba
    assert "#2b1a10" not in c.a_html("Hola")
    assert arriba.startswith("<table") and 'align="center"' in arriba
    assert 'alt="escuadrón lechuza"' in arriba


def test_sin_logo_si_se_apaga(monkeypatch):
    c = _modulo(monkeypatch, logo="")
    assert "<img" not in c.a_html("Hola")


def test_el_logo_esta_en_la_plataforma():
    # La pantalla lo sirve desde frontend/public: PNG chico (Gmail y Outlook no muestran SVG).
    assert LOGO.is_file() and LOGO.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert LOGO.stat().st_size < 50_000


def test_el_logo_no_tiene_el_cuadrado_marron():
    # Ivan, 22/12/2026: sin el cuadrado marrón y con las letras oscuras, para que se lea sobre el blanco del mail.
    from PIL import Image

    im = Image.open(LOGO).convert("RGBA")
    px = im.load()
    assert im.size == (380, 380)
    assert all(px[x, y][3] == 0 for x, y in ((0, 0), (379, 0), (0, 379), (379, 379), (190, 30), (40, 300)))
    assert sum(im.getchannel("A").histogram()[1:255]) == 0  # pixel art: sin bordes a medio transparentar
    assert px[84, 305] == (43, 26, 14, 255)  # la «L» de LECHUZA, en el marrón oscuro del fondo viejo
    assert px[188, 65] == (43, 26, 14, 255)  # los remaches del aro de la lechuza quedan (no tocan el borde)
