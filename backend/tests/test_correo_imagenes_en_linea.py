"""Las imágenes de los mails del Escuadrón, adentro del mail (31/12/2026).

Ivan: «En el correo, a través de la computadora, no se pueden ver las fotos, únicamente a través del teléfono».
Outlook de escritorio bloquea las imágenes de afuera; las que vienen adentro del mail (multipart/related, con
Content-ID y `cid:` en el HTML) las muestra sin preguntar. Se fija:

- de dónde se bajan (solo este repo en GitHub y la plataforma, por https, sin trucos en la dirección);
- que el HTML cambia solo el `src` (el texto alternativo queda) y que lo que no se pudo meter queda con su dirección
  y un link para abrirla (menos los adornos chicos, como el logo);
- los topes (cuántas, cuánto pesa cada una y todas) y que una imagen grande se achica;
- cómo queda armado el mail (SMTP y SendGrid) y que la ruta las mete y lo anota en el AuditLog.

Sin red: la bajada es falsa (o un httpx.MockTransport). Las direcciones de mail son inventadas.
"""
import asyncio
import io

import httpx
import pytest
from PIL import Image

from app.services import email_service
from app.services import imagenes_del_correo as idc
from app.services.imagenes_del_correo import _bajar as BAJAR_DE_VERDAD  # antes de que conftest la cambie
# El Gmail falso, el SendGrid falso y la ruta de las pruebas del buzón de salida (sus fixtures, también acá).
from test_escuadron_correo_enviar import MAIL, _ClienteFalso, _mandar, gmail, ruta  # noqa: F401

CRUDO = "https://raw.githubusercontent.com/IvanCasaviejaTI/marketingTienda/equipo-nocturno/cuaderno/cuaderno"
CAPTURA = f"{CRUDO}/recorridos/2026-12-30/H-041-antes-despues.jpg"
LOGO = "https://core-tienda.vercel.app/escuadron/logo-mail.png"


def _png(ancho=40, alto=30, color=(200, 30, 30), modo="RGB") -> bytes:
    salida = io.BytesIO()
    Image.new(modo, (ancho, alto), color if modo == "RGB" else (*color, 128)).save(salida, "PNG")
    return salida.getvalue()


def _jpg(ancho=40, alto=30) -> bytes:
    salida = io.BytesIO()
    Image.new("RGB", (ancho, alto), (10, 120, 60)).save(salida, "JPEG")
    return salida.getvalue()


def _html(*imagenes: tuple[str, str, int]) -> str:
    return "".join(f'<p><img src="{u}" alt="{a}" width="{w}" style="display:block"></p>' for u, a, w in imagenes)


def _con_bajada(monkeypatch, archivos: dict[str, bytes]) -> list[str]:
    pedidas: list[str] = []

    async def bajar(_cliente, url):
        pedidas.append(url)
        if url not in archivos:
            raise idc.NoSeBaja("contestó 404")
        return archivos[url]

    monkeypatch.setattr(idc, "_bajar", bajar)
    return pedidas


# --- De dónde ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    CAPTURA,
    CAPTURA.replace("IvanCasaviejaTI/marketingTienda", "ivancasaviejati/MARKETINGTIENDA"),
    "https://github.com/IvanCasaviejaTI/marketingTienda/raw/equipo-nocturno/cuaderno/a.png",
    LOGO,
    "https://core-tienda-api.onrender.com/escuadron/algo.png",
    "https://raw.githubusercontent.com:443/IvanCasaviejaTI/marketingTienda/main/a.png",
])
def test_se_bajan_las_del_repo_y_las_de_la_plataforma(url):
    assert idc.url_permitida(url)


@pytest.mark.parametrize("url", [
    CAPTURA.replace("https://", "http://"),
    "https://raw.githubusercontent.com/IvanCasaviejaTI/marketingTiendaFalso/main/a.png",
    "https://raw.githubusercontent.com/otro/repo/main/a.png",
    "https://raw.githubusercontent.com/IvanCasaviejaTI/marketingTienda/../../otro/repo/a.png",
    "https://raw.githubusercontent.com/IvanCasaviejaTI/marketingTienda/%2e%2e/%2e%2e/otro/a.png",
    "https://raw.githubusercontent.com@malo.example/IvanCasaviejaTI/marketingTienda/a.png",
    "https://usuario:clave@core-tienda.vercel.app/a.png",
    "https://core-tienda.vercel.app:8443/a.png",
    "https://core-tienda.vercel.app.malo.example/a.png",
    "https://malo.example/core-tienda.vercel.app/a.png",
    "https://169.254.169.254/latest/meta-data",
    "data:image/png;base64,AAAA",
    "cid:imagen1@x",
    "",
])
def test_no_se_baja_de_otro_lado(url):
    assert not idc.url_permitida(url)


def test_la_web_configurada_tambien_vale(monkeypatch):
    monkeypatch.setattr(idc.settings, "FRONTEND_URL", "https://web-de-prueba.example")
    assert idc.url_permitida("https://web-de-prueba.example/escuadron/logo-mail.png")
    monkeypatch.setattr(idc.settings, "FRONTEND_URL", "http://web-de-prueba.example")
    assert not idc.url_permitida("https://web-de-prueba.example/escuadron/logo-mail.png")


# --- El HTML ---------------------------------------------------------------------------------------------------

def test_encuentra_las_imagenes_sin_repetir_y_sin_amp():
    html = (f"<img src='{LOGO}' alt='Escuadrón Lechuza'>"
            f'<IMG SRC="{CAPTURA}?a=1&amp;b=2" alt="x"><img src="{LOGO}">'
            '<img src="cid:imagen1@x"><img src="data:image/png;base64,AA"><img alt="sin src">')
    assert idc.imagenes_del_html(html) == [LOGO, f"{CAPTURA}?a=1&b=2"]
    assert idc.imagenes_del_html(None) == [] and idc.imagenes_del_html("<p>Hola</p>") == []


def test_cambia_solo_el_src_y_deja_el_texto_alternativo():
    html = _html((CAPTURA, "Antes: decía «Guardado» con 6. Ahora: avisa «No se guardó»", 600))
    nuevo = idc.con_imagenes_en_linea(html, {CAPTURA: "imagen1.abc@escuadron.core-tienda"})
    assert 'src="cid:imagen1.abc@escuadron.core-tienda"' in nuevo
    assert 'alt="Antes: decía «Guardado» con 6. Ahora: avisa «No se guardó»"' in nuevo
    assert 'width="600"' in nuevo and CAPTURA not in nuevo and "Abrir la imagen" not in nuevo


def test_la_que_no_entro_queda_con_su_direccion_y_un_link_menos_el_logo():
    html = _html((CAPTURA + "?a=1&amp;b=2", "Antes y ahora de Mi pedido", 600), (LOGO, "Escuadrón Lechuza", 120))
    nuevo = idc.con_imagenes_en_linea(html, {})
    assert nuevo.count("<img") == 2 and f'src="{CAPTURA}?a=1&amp;b=2"' in nuevo
    assert f'<a href="{CAPTURA}?a=1&amp;b=2"' in nuevo and "Abrir la imagen: Antes y ahora de Mi pedido" in nuevo
    assert nuevo.count("Abrir la imagen") == 1  # el logo (120 px) es un adorno: sin link


# --- Preparar cada imagen ---------------------------------------------------------------------------------------

def test_una_chica_va_tal_cual():
    png, jpg = _png(), _jpg()
    assert idc.preparar(png) == (png, "png")
    assert idc.preparar(jpg) == (jpg, "jpeg")


def test_una_ancha_se_achica():
    datos, subtipo = idc.preparar(_png(3000, 1500))
    with Image.open(io.BytesIO(datos)) as im:
        assert im.size == (idc.MAX_ANCHO, 600)
    assert subtipo == "jpeg"  # sin transparencia: JPG, que pesa menos


def test_con_transparencia_sigue_en_png():
    datos, subtipo = idc.preparar(_png(1600, 400, modo="RGBA"))
    assert subtipo == "png" and Image.open(io.BytesIO(datos)).width == idc.MAX_ANCHO


def test_una_pesada_baja_de_calidad_hasta_entrar():
    ruido = Image.effect_noise((900, 900), 120).convert("RGB")
    salida = io.BytesIO()
    ruido.save(salida, "PNG")
    tope = 150_000
    assert len(salida.getvalue()) > tope
    datos, subtipo = idc.preparar(salida.getvalue(), tope)
    assert subtipo == "jpeg" and len(datos) <= tope


def test_lo_que_no_es_imagen_o_es_trampa_no_entra(monkeypatch):
    assert idc.preparar(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>") is None
    assert idc.preparar(b"<html>no</html>") is None
    assert idc.preparar(b"\x89PNG\r\n\x1a\nroto") is None
    assert idc.preparar(_png(), tope=0) is None
    monkeypatch.setattr(idc, "MAX_PIXELES", 100)
    assert idc.preparar(_png(40, 30)) is None


def test_webp_se_convierte():
    salida = io.BytesIO()
    try:
        Image.new("RGB", (50, 20), (1, 2, 3)).save(salida, "WEBP")
    except (KeyError, OSError):
        pytest.skip("este Pillow no trae WebP")
    datos, subtipo = idc.preparar(salida.getvalue())
    assert subtipo in ("png", "jpeg") and idc.tipo_por_los_bytes(datos) == subtipo


# --- Incrustar (con una bajada falsa) -----------------------------------------------------------------------------

def test_mete_las_permitidas_y_no_pide_las_demas(monkeypatch):
    otra = "https://malo.example/rastreo.png"
    pedidas = _con_bajada(monkeypatch, {CAPTURA: _jpg(), LOGO: _png(), otra: _png()})
    html = _html((CAPTURA, "Antes y ahora", 600), (LOGO, "Escuadrón Lechuza", 120), (otra, "Otra", 600),
                 (CAPTURA, "La misma otra vez", 600))
    r = asyncio.run(idc.incrustar(html))
    assert sorted(pedidas) == sorted([CAPTURA, LOGO])  # la de otro lado ni se pide
    assert [i.subtipo for i in r.imagenes] == ["jpeg", "png"]
    assert r.resumen == {"en_linea": 2, "como_link": 1}
    for i in r.imagenes:
        assert f'src="cid:{i.cid}"' in r.html
    assert r.html.count(f"cid:{r.imagenes[0].cid}") == 2  # la repetida usa la misma
    assert f'src="{otra}"' in r.html and "Abrir la imagen: Otra" in r.html


def test_si_no_baja_queda_como_link_y_el_mail_sale_igual(monkeypatch):
    _con_bajada(monkeypatch, {})
    html = _html((CAPTURA, "Antes y ahora", 600))
    r = asyncio.run(idc.incrustar(html))
    assert r.imagenes == [] and r.resumen == {"en_linea": 0, "como_link": 1}
    assert f'src="{CAPTURA}"' in r.html and "Abrir la imagen: Antes y ahora" in r.html


def test_sin_imagenes_no_toca_nada(monkeypatch):
    pedidas = _con_bajada(monkeypatch, {})
    for html in (None, "", "<p>Hola</p>"):
        r = asyncio.run(idc.incrustar(html))
        assert (r.html, r.imagenes, r.como_link) == (html, [], 0)
    assert pedidas == []


def test_respeta_cuantas_y_cuanto_pesan_entre_todas(monkeypatch):
    urls = [f"{CRUDO}/recorridos/2026-12-30/{n}.png" for n in range(idc.MAX_IMAGENES + 2)]
    pedidas = _con_bajada(monkeypatch, {u: _png(30 + n, 20) for n, u in enumerate(urls)})
    r = asyncio.run(idc.incrustar(_html(*[(u, f"Captura {n}", 600) for n, u in enumerate(urls)])))
    assert len(pedidas) == idc.MAX_IMAGENES and len(r.imagenes) == idc.MAX_IMAGENES and r.como_link == 2

    pesada = Image.effect_noise((700, 700), 120).convert("RGB")
    salida = io.BytesIO()
    pesada.save(salida, "PNG")
    monkeypatch.setattr(idc, "MAX_TOTAL", len(_png()) + 1000)
    idc.olvidar()
    _con_bajada(monkeypatch, {urls[0]: _png(), urls[1]: salida.getvalue()})
    r = asyncio.run(idc.incrustar(_html((urls[0], "Chica", 600), (urls[1], "Pesada", 600))))
    assert len(r.imagenes) == 1 and "Abrir la imagen: Pesada" in r.html


def test_el_logo_no_se_baja_en_cada_mail(monkeypatch):
    # Las chicas se guardan un rato: el logo va en todos los mails. Las grandes (las capturas) se bajan cada vez.
    grande = Image.effect_noise((600, 600), 120).convert("RGB")
    salida = io.BytesIO()
    grande.save(salida, "PNG")
    assert len(salida.getvalue()) > idc.GUARDAR_HASTA
    pedidas = _con_bajada(monkeypatch, {LOGO: _png(), CAPTURA: salida.getvalue()})
    html = _html((LOGO, "Escuadrón Lechuza", 120), (CAPTURA, "Antes y ahora", 600))
    for _ in range(3):
        r = asyncio.run(idc.incrustar(html))
        assert len(r.imagenes) == 2
    assert pedidas.count(LOGO) == 1 and pedidas.count(CAPTURA) == 3
    # Pasado el rato, se baja de nuevo; y las que fallan no se guardan.
    monkeypatch.setattr(idc, "GUARDAR_S", 0.0)
    asyncio.run(idc.incrustar(html))
    assert pedidas.count(LOGO) == 2
    idc.olvidar()
    pedidas = _con_bajada(monkeypatch, {})
    for _ in range(2):
        asyncio.run(idc.incrustar(_html((LOGO, "Escuadrón Lechuza", 120))))
    assert pedidas.count(LOGO) == 2


# --- La bajada de verdad, con un servidor falso --------------------------------------------------------------------

def _cliente(respuestas: dict[str, httpx.Response]) -> httpx.AsyncClient:
    def responder(pedido: httpx.Request) -> httpx.Response:
        return respuestas.get(str(pedido.url), httpx.Response(404))
    return httpx.AsyncClient(transport=httpx.MockTransport(responder), follow_redirects=False)


async def _bajar_con(respuestas, url):
    async with _cliente(respuestas) as cliente:
        return await BAJAR_DE_VERDAD(cliente, url)


def test_sigue_la_redireccion_de_github_a_raw():
    desde = "https://github.com/IvanCasaviejaTI/marketingTienda/raw/main/a.png"
    hasta = "https://raw.githubusercontent.com/IvanCasaviejaTI/marketingTienda/main/a.png"
    png = _png()
    datos = asyncio.run(_bajar_con({
        desde: httpx.Response(302, headers={"location": hasta}),
        hasta: httpx.Response(200, content=png, headers={"content-type": "image/png"}),
    }, desde))
    assert datos == png


@pytest.mark.parametrize("respuestas,motivo", [
    ({CAPTURA: httpx.Response(302, headers={"location": "https://malo.example/a.png"})}, "no está permitido"),
    ({CAPTURA: httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"})}, "no es una imagen"),
    ({CAPTURA: httpx.Response(200, content=b"x", headers={"content-type": "image/png",
                                                          "content-length": str(idc.MAX_BAJADA + 1)})}, "pesa"),
    ({CAPTURA: httpx.Response(500)}, "500"),
    ({CAPTURA: httpx.Response(302, headers={"location": CAPTURA})}, "redirecciones"),
])
def test_la_bajada_dice_que_no(respuestas, motivo):
    with pytest.raises(idc.NoSeBaja, match=motivo):
        asyncio.run(_bajar_con(respuestas, CAPTURA))


def test_corta_si_baja_de_mas_sin_avisar_el_largo(monkeypatch):
    monkeypatch.setattr(idc, "MAX_BAJADA", 1000)

    def responder(_pedido):
        return httpx.Response(200, content=b"\x89PNG" + b"0" * 5000, headers={"content-type": "image/png"})

    async def bajar():
        async with httpx.AsyncClient(transport=httpx.MockTransport(responder)) as cliente:
            return await BAJAR_DE_VERDAD(cliente, CAPTURA)

    with pytest.raises(idc.NoSeBaja, match="pesa"):
        asyncio.run(bajar())


# --- El mail armado ----------------------------------------------------------------------------------------------

def _imagen(n=1, subtipo="png", contenido=None):
    contenido = contenido or (_png() if subtipo == "png" else _jpg())
    return idc.ImagenEnLinea(f"imagen{n}.abc@escuadron.core-tienda", contenido, subtipo, f"imagen-{n}.png")


def test_por_smtp_las_imagenes_van_con_el_html(gmail):
    a, b = _imagen(1), _imagen(2, "jpeg")
    html = f'<p><img src="cid:{a.cid}" alt="Antes y ahora"></p><p><img src="cid:{b.cid}" alt="Otra"></p>'
    _mandar(html=html, imagenes=[a, b], adjuntos=[email_service.Adjunto("precios.xlsx", b"PK")])
    m = gmail.ultimo.mensaje
    assert [p.get_content_type() for p in m.walk()] == [
        "multipart/mixed", "multipart/alternative", "text/plain", "multipart/related", "text/html",
        "image/png", "image/jpeg", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"]
    imagenes = [p for p in m.walk() if p.get_content_maintype() == "image"]
    assert [p["Content-ID"] for p in imagenes] == [f"<{a.cid}>", f"<{b.cid}>"]
    assert all(p.get_content_disposition() == "inline" for p in imagenes)
    assert imagenes[0].get_content() == a.contenido
    assert [x.get_filename() for x in m.iter_attachments()] == ["precios.xlsx"]


def test_por_sendgrid_van_como_adjuntos_en_linea(gmail, monkeypatch):
    monkeypatch.setattr(email_service.settings, "EMAIL_PROVIDER", "sendgrid")
    monkeypatch.setattr(email_service.settings, "SENDGRID_API_KEY", "SG.x")
    monkeypatch.setattr(email_service.httpx, "AsyncClient", _ClienteFalso)
    _ClienteFalso.responde = (202, "", {"X-Message-Id": "sg-1"})
    a = _imagen(1)
    _mandar(html=f'<img src="cid:{a.cid}" alt="x">', imagenes=[a])
    adjunto = _ClienteFalso.ultimo.json["attachments"][0]
    assert adjunto["disposition"] == "inline" and adjunto["content_id"] == a.cid
    assert adjunto["type"] == "image/png"


@pytest.mark.parametrize("cambio", [
    {"html": None},                                                           # sin HTML
    {"imagenes": [_imagen(n) for n in range(email_service.MAX_IMAGENES_EN_LINEA + 1)]},
    {"imagenes": [idc.ImagenEnLinea("imagen1.abc@escuadron.core-tienda", b"x", "svg+xml", "a.svg")]},
    {"imagenes": [idc.ImagenEnLinea("otra@x", _png(), "png", "a.png")]},     # el HTML no la nombra
    {"imagenes": [idc.ImagenEnLinea("a b\r\n@x", _png(), "png", "a.png")]},
    {"imagenes": [_imagen(1, contenido=b"x" * (email_service.TOPE_IMAGENES_BYTES + 1))]},
])
def test_imagenes_que_no_sirven(cambio):
    a = _imagen(1)
    html = "".join(f'<img src="cid:imagen{n}.abc@escuadron.core-tienda">' for n in range(12)) + "<img src='cid:otra@y'>"
    campos = {"html": html, "imagenes": [a], **cambio}
    with pytest.raises(email_service.MailInvalido):
        email_service._imagenes_validas(campos["imagenes"], campos["html"])


# --- La ruta -----------------------------------------------------------------------------------------------------

def test_la_ruta_mete_las_imagenes_y_lo_anota(monkeypatch, ruta):
    _con_bajada(monkeypatch, {CAPTURA: _jpg(), LOGO: _png()})
    html = (f'<img src="{LOGO}" width="120" alt="Escuadrón Lechuza">'
            f'<p><img src="{CAPTURA}" alt="Antes y ahora de Mi pedido" width="600"></p>'
            '<p><a href="https://github.com/IvanCasaviejaTI/marketingTienda/pull/301">Ver el detalle (PR #301)</a></p>')
    texto = "Hola\n\n[Ver el detalle (PR #301)](https://github.com/IvanCasaviejaTI/marketingTienda/pull/301)"
    r = ruta.c.post(ruta.url, json={**MAIL, "html": html, "texto": texto})
    assert r.status_code == 200, r.text
    m = ruta.gmail.ultimo.mensaje
    cuerpo = m.get_body(preferencelist=("html",)).get_content()
    assert CAPTURA not in cuerpo and LOGO not in cuerpo and cuerpo.count('src="cid:') == 2
    assert 'alt="Antes y ahora de Mi pedido"' in cuerpo
    assert sum(p.get_content_maintype() == "image" for p in m.walk()) == 2
    detalles = ruta.estado["sesion"].agregados[0].details
    assert detalles["imagenes"] == {"en_linea": 2, "como_link": 0}
    assert detalles["pr"] == 301  # el PR del pie sale del HTML de antes, igual que siempre


def test_la_ruta_sin_internet_manda_igual_con_los_links(ruta):
    # conftest: la bajada falla. El mail sale igual, con la dirección de siempre y el link.
    html = f'<p><img src="{CAPTURA}" alt="Antes y ahora" width="600"></p>'
    r = ruta.c.post(ruta.url, json={**MAIL, "html": html})
    assert r.status_code == 200, r.text
    m = ruta.gmail.ultimo.mensaje
    assert [p.get_content_type() for p in m.walk()][:4] == [
        "multipart/mixed", "multipart/alternative", "text/plain", "text/html"]
    assert "Abrir la imagen: Antes y ahora" in m.get_body(preferencelist=("html",)).get_content()
    assert ruta.estado["sesion"].agregados[0].details["imagenes"] == {"en_linea": 0, "como_link": 1}


def test_si_meter_las_imagenes_falla_el_mail_sale_como_venia(ruta, monkeypatch):
    async def rota(_html):
        raise RuntimeError("un error que no esperábamos")

    monkeypatch.setattr(idc, "incrustar", rota)
    html = f'<p><img src="{CAPTURA}" alt="Antes y ahora" width="600"></p>'
    r = ruta.c.post(ruta.url, json={**MAIL, "html": html})
    assert r.status_code == 200, r.text
    assert f'src="{CAPTURA}"' in ruta.gmail.ultimo.mensaje.get_body(preferencelist=("html",)).get_content()

