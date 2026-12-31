"""El antes y ahora de `evidencia.py` (skill cuaderno-de-hallazgos) muestra el cambio (31/12/2026).

Ivan: «Muchas veces ni siquiera se entienden los cambios del antes y el después, aun cuando te mandan pantallazos,
porque te mandan pantallazos que son idénticos». Se fija que:

- dos capturas casi iguales no arman imagen (CasiIguales; por la línea de comandos, código 3 y sin archivo);
- un cambio chico (un número, un gris un poco más oscuro) no cuenta como «igual»;
- si lo que cambia es una parte chica, recorta las dos a esa zona, con aire, y la marca; con --sin-recorte, la
  pantalla entera y marcada;
- las franjas llevan «ANTES: …» y «AHORA: …» si se les pasa qué cambió.

Sin red: imágenes armadas con Pillow.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / ".claude" / "skills" / "cuaderno-de-hallazgos" / "scripts" / "evidencia.py"
UTF8 = {**os.environ, "PYTHONIOENCODING": "utf-8"}  # en Windows, el mensaje con tildes


@pytest.fixture(scope="module")
def ev():
    spec = importlib.util.spec_from_file_location("cuaderno_evidencia", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo      # las dataclasses lo buscan ahí
    spec.loader.exec_module(modulo)
    return modulo


def _pantalla(ancho=1366, alto=768, texto="Mi pedido: 50", gris=(119, 119, 119)) -> Image.Image:
    """Una «pantalla» de notebook: fondo claro, una barra arriba y un texto."""
    im = Image.new("RGB", (ancho, alto), (248, 250, 252))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, ancho, 56), fill=(15, 23, 42))
    d.rectangle((40, 120, 640, 400), outline=gris, width=2)
    d.text((60, 140), texto, fill=(30, 41, 59))
    return im


def test_iguales_no_arma_nada(ev):
    a = _pantalla()
    with pytest.raises(ev.CasiIguales, match="casi iguales"):
        ev.antes_y_ahora(a, a.copy())


def test_un_pixel_suelto_tampoco_es_un_cambio(ev):
    a, b = _pantalla(), _pantalla()
    b.putpixel((700, 500), (0, 0, 0))   # el cursor, un borde
    assert ev.comparar(a, b).casi_iguales


def test_un_numero_que_cambia_si_es_un_cambio(ev):
    c = ev.comparar(_pantalla(texto="Mi pedido: 200"), _pantalla(texto="Mi pedido: 2"))
    assert not c.casi_iguales and c.caja is not None


def test_un_gris_un_poco_mas_oscuro_tambien(ev):
    c = ev.comparar(_pantalla(gris=(119, 119, 119)), _pantalla(gris=(85, 85, 85)))
    assert not c.casi_iguales


def test_otro_tamano_no_es_igual_y_no_se_recorta(ev):
    c = ev.comparar(_pantalla(alto=768), _pantalla(alto=900))
    assert not c.casi_iguales and c.caja is None and not c.mismo_tamano
    im = ev.antes_y_ahora(_pantalla(alto=768), _pantalla(alto=900))
    assert im.width == 1000  # las dos enteras, achicadas al ancho


def test_un_cambio_chico_se_recorta_y_se_marca(ev):
    antes, ahora = _pantalla(texto="Mi pedido: 200"), _pantalla(texto="Mi pedido: 2")
    caja = ev.comparar(antes, ahora).caja
    zona = ev.zona_a_recortar(caja, antes.size)
    assert zona is not None
    x0, y0, x1, y1 = zona
    assert x0 <= caja[0] and y0 <= caja[1] and x1 >= caja[2] and y1 >= caja[3]
    assert (x1 - x0) >= ev.RECORTE_MIN[0] and (y1 - y0) >= ev.RECORTE_MIN[1]
    assert (x1 - x0) * (y1 - y0) < 0.25 * antes.width * antes.height   # mucho más chica que la pantalla
    im = ev.antes_y_ahora(antes, ahora)
    # Dos recortes, uno arriba del otro (más anchos que altos), con sus franjas: mucho más bajo que dos pantallas.
    assert im.height < 768
    rojos = sum(1 for p in im.getdata() if p[0] > 200 and p[1] < 90 and p[2] < 90)
    assert rojos > 100   # el recuadro del cambio (y la franja de ANTES)


def test_sin_recorte_queda_la_pantalla_entera_y_marcada(ev):
    antes, ahora = _pantalla(texto="Mi pedido: 200"), _pantalla(texto="Mi pedido: 2")
    im = ev.antes_y_ahora(antes, ahora, recortar=False)
    assert im.width == 1000 and im.height > 2 * 768 * 1000 / 1366


def test_si_cambia_casi_todo_no_recorta(ev):
    assert ev.zona_a_recortar((0, 0, 1300, 700), (1366, 768)) is None
    assert ev.zona_a_recortar(None, (1366, 768)) is None


def test_el_recorte_no_se_sale_de_la_pantalla(ev):
    for caja in [(0, 0, 10, 10), (1360, 760, 1366, 768), (600, 0, 610, 4)]:
        x0, y0, x1, y1 = ev.zona_a_recortar(caja, (1366, 768))
        assert 0 <= x0 < x1 <= 1366 and 0 <= y0 < y1 <= 768
        assert x1 - x0 >= ev.RECORTE_MIN[0] and y1 - y0 >= ev.RECORTE_MIN[1]


def test_las_franjas_dicen_que_cambio(ev, monkeypatch):
    textos = []
    original = ev.con_rotulo

    def anotar(im, texto, color):
        textos.append(texto)
        return original(im, texto, color)

    monkeypatch.setattr(ev, "con_rotulo", anotar)
    ev.antes_y_ahora(_pantalla(texto="200"), _pantalla(texto="2"), texto_antes="confirmaba 200",
                     texto_ahora="queda 2")
    assert textos == ["ANTES: confirmaba 200", "AHORA: queda 2"]
    textos.clear()
    ev.antes_y_ahora(_pantalla(texto="200"), _pantalla(texto="2"))
    assert textos == ["ANTES", "AHORA"]


def test_un_rotulo_largo_entra_igual(ev):
    im = ev.con_rotulo(Image.new("RGB", (400, 300), "white"), "ANTES: " + "una explicación muy larga " * 10, "#C81E1E")
    assert im.size == (400, 344)


def test_por_la_linea_de_comandos_las_iguales_no_dejan_archivo(tmp_path):
    a = tmp_path / "antes.png"
    _pantalla().save(a)
    salida = tmp_path / "antes-ahora.jpg"
    r = subprocess.run([sys.executable, str(SCRIPT), str(a), str(a), "--salida", str(salida)],
                       capture_output=True, text=True, encoding="utf-8", env=UTF8)
    assert r.returncode == 3 and not salida.exists()
    assert "no va al mail" in r.stderr


def test_por_la_linea_de_comandos_arma_el_antes_y_ahora(tmp_path):
    a, b = tmp_path / "antes.png", tmp_path / "ahora.png"
    _pantalla(texto="Mi pedido: 200").save(a)
    _pantalla(texto="Mi pedido: 2").save(b)
    salida = tmp_path / "antes-ahora.jpg"
    r = subprocess.run([sys.executable, str(SCRIPT), str(a), str(b), "--salida", str(salida), "--antes", "200",
                        "--ahora", "2"], capture_output=True, text=True, encoding="utf-8", env=UTF8)
    assert r.returncode == 0, r.stderr
    assert salida.exists() and Image.open(salida).format == "JPEG"


def test_una_sola_captura_sigue_igual(tmp_path):
    a = tmp_path / "captura.png"
    _pantalla(ancho=2000, alto=1000).save(a)
    salida = tmp_path / "H-001.jpg"
    r = subprocess.run([sys.executable, str(SCRIPT), str(a), "--salida", str(salida), "--marco", "40,120,600,280"],
                       capture_output=True, text=True, encoding="utf-8", env=UTF8)
    assert r.returncode == 0, r.stderr
    assert Image.open(salida).size == (1000, 500)
