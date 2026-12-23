"""Campañas de la competencia: la portada de Disco, Devoto y Géant (GDU, el foco del scrapeo). El
23/12/2026 GDU cambió el carrusel principal: cada diapositiva pasó de .splide__slide a .cml-slider-item y
las imágenes cargan diferido (src="data:…" y la real en data-lazy-src). Sin red: HTML chicos con los dos
formatos (backend/scripts/campanas/campanas_del_dia.py, recolectar_gdu)."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "campanas"))
import campanas_del_dia as cd  # noqa: E402

HOY = dt.date(2026, 12, 23)
STRAPI = "https://admincms.blob.core.windows.net/strapi-uploads-gdu/assets"
GIF = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"

# Formato nuevo (23/12/2026): la primera diapositiva viene con src, las demás diferidas.
NUEVO = f"""<html><body>
<section class="full-slider-container"><div class="cml-slider">
 <div class="slider-item cml-slider-item"><a href="productos/landing/GR_COL_1"><picture>
  <img alt="Juguetes y Regalos" src="{STRAPI}/juguetes.webp"></picture></a></div>
 <div class="slider-item cml-slider-item"><a href="productos/landing/GR_COL_2?utmi_pc=3x2_s3"><picture>
  <source data-lazy-srcset="{STRAPI}/medium_3x2.webp" media="(max-width: 767.9px)">
  <img alt="Santander Vinos 3x2" src="{GIF}" data-lazy-src="{STRAPI}/3x2.webp"></picture></a></div>
 <div class="slider-item cml-slider-item"><picture>
  <img alt="Mastercard" src="{GIF}" data-lazy-src="{STRAPI}/mastercard.webp"></picture></div>
</div></section>
<a href="/productos/landing/GR_COL_3?utmi_pc=canastas_b8"><img alt="Canastas" src="{STRAPI}/canastas.webp"></a>
<a href="/productos/landing/GR_COL_4"><img alt="UTE" loading="lazy" src="{GIF}" data-lazy-src="{STRAPI}/ute.webp"></a>
</body></html>"""

# Formato de antes: .splide__slide con data-splide-lazy.
VIEJO = f"""<html><body>
<section class="full-slider-container"><ul class="splide__list">
 <li class="splide__slide"><a href="/productos/landing/GR_COL_1"><img alt="Juguetes" src="{STRAPI}/juguetes.webp"></a></li>
 <li class="splide__slide"><a href="/productos/landing/GR_COL_2"><img alt="3x2" data-splide-lazy="{STRAPI}/3x2.webp"></a></li>
</ul></section>
<a href="/productos/landing/GR_COL_3"><img alt="Canastas" src="{STRAPI}/canastas.webp"></a>
</body></html>"""


class _Resp:
    def __init__(self, texto):
        self.text = texto

    def json(self):
        return []


class _Web:
    """Contesta la portada de cada cadena; el CMS de bases y las colecciones, vacíos."""

    def __init__(self, portada: str):
        self.portada = portada

    def pedir(self, metodo, url, **_):
        if metodo == "POST":
            return _Resp("")
        return _Resp(self.portada) if url.rstrip("/").count("/") == 2 else None

    def get(self, url, **kw):
        return self.pedir("GET", url, **kw)


def _banners(portada, cadena="Disco"):
    return [i for i in cd.recolectar_gdu(_Web(portada), HOY, {}) if i["cadena"] == cadena and i["tipo"] == "banner"]


def test_el_carrusel_nuevo_sale_entero_con_sus_imagenes_reales():
    b = _banners(NUEVO)
    carrusel = [i for i in b if i["posicion"].startswith("Carrusel principal")]
    assert [i["posicion"] for i in carrusel] == ["Carrusel principal 1/3", "Carrusel principal 2/3",
                                                 "Carrusel principal 3/3"]
    assert [i["imagen"] for i in carrusel] == [f"{STRAPI}/juguetes.webp", f"{STRAPI}/3x2.webp",
                                               f"{STRAPI}/mastercard.webp"]
    assert carrusel[1]["link"] == "https://www.disco.com.uy/productos/landing/GR_COL_2?utmi_pc=3x2_s3"
    assert carrusel[2]["link"] == ""  # la de Mastercard no lleva a ningún lado y entra igual


def test_los_banners_de_abajo_no_se_duplican_ni_se_pierden_los_diferidos():
    b = _banners(NUEVO)
    abajo = [i for i in b if i["posicion"].startswith("Banner de portada")]
    # las diapositivas no se cuelan como «Banner de portada» y el diferido (UTE) entra con su imagen
    assert [(i["posicion"], i["imagen"]) for i in abajo] == [("Banner de portada 1", f"{STRAPI}/canastas.webp"),
                                                             ("Banner de portada 2", f"{STRAPI}/ute.webp")]
    imagenes = [i["imagen"] for i in b]
    assert len(imagenes) == len(set(imagenes)) and not any(x.startswith("data:") for x in imagenes)


def test_el_carrusel_de_antes_sigue_andando():
    b = _banners(VIEJO, "Géant")
    assert [(i["posicion"], i["imagen"]) for i in b] == [
        ("Carrusel principal 1/2", f"{STRAPI}/juguetes.webp"), ("Carrusel principal 2/2", f"{STRAPI}/3x2.webp"),
        ("Banner de portada 1", f"{STRAPI}/canastas.webp")]


def test_si_las_dos_clases_vienen_anidadas_la_diapositiva_cuenta_una_vez():
    anidado = NUEVO.replace('class="slider-item cml-slider-item"><a href="productos/landing/GR_COL_1">',
                            'class="splide__slide"><div class="cml-slider-item"><a href="productos/landing/GR_COL_1">')
    anidado = anidado.replace("juguetes.webp\"></picture></a></div>", "juguetes.webp\"></picture></a></div></div>")
    carrusel = [i for i in _banners(anidado) if i["posicion"].startswith("Carrusel principal")]
    assert len(carrusel) == 3 and carrusel[0]["posicion"] == "Carrusel principal 1/3"
