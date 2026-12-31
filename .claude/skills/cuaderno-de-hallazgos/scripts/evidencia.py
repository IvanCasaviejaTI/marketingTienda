#!/usr/bin/env python3
"""Prepara una captura para el cuaderno: la achica, la pasa a JPG y marca el problema.

    python evidencia.py captura.png --salida $S/cuaderno/cuaderno/recorridos/2026-11-25/H-012.jpg
    python evidencia.py captura.png --salida .../H-012.jpg --marco 120,80,300,60   # x,y,ancho,alto
    python evidencia.py antes.png despues.png --salida .../H-012-antes-despues.jpg  # antes y ahora
    python evidencia.py antes.png despues.png --salida ... --antes "decía Guardado con 6" --ahora "avisa que no se guardó"

- Máximo 1000 px de ancho y calidad 70: el cuaderno vive en el repo y no
  tiene que pesar (una captura queda en ~60-120 KB).
- --marco dibuja un recuadro rojo (coordenadas de la captura original, las
  mismas de click-xy) para que se vea de una dónde está el problema.
- Con dos capturas arma una sola imagen con «ANTES» (franja roja) y «AHORA»
  (franja verde), en letra grande. Las de celular (más altas que anchas) van
  lado a lado; las de notebook, una arriba de la otra, para que en el mail
  del celular se lean (Ivan, 25/11/2026: el mail "no se entiende", y el
  rótulo salía «Despu?s»: la letra que trae Pillow por defecto no tiene tildes
  y es diminuta). --antes y --ahora suman a cada franja qué cambió, en pocas
  palabras («ANTES: decía Guardado con 6»).

El antes y ahora tiene que mostrar el cambio (Ivan, 31/12/2026: «te mandan
pantallazos que son idénticos»). Por eso, con dos capturas del mismo tamaño:

- **Si son casi iguales** (menos de MIN_DISTINTOS píxeles distintos, o del
  PARTE_MINIMA de la imagen), no arma nada, lo dice y termina con el código 3:
  ese antes y ahora no va al mail; el cambio se cuenta con palabras (o se
  saca la captura de la pantalla donde sí se ve).
- **Si lo que cambia es una parte chica,** recorta las dos a esa zona, con
  aire alrededor, y la marca con el recuadro rojo (salvo que vengan --marco:
  entonces marca esos). --sin-recorte deja la pantalla entera.

Necesita Pillow.
"""
from __future__ import annotations

import argparse
import pathlib
import sys
from dataclasses import dataclass

ROJO = "#C81E1E"
VERDE = "#0F7B3F"
MARCA = "#F6323E"
# Letras con tildes, de la más común en Linux a la de Windows. Si no hay
# ninguna, la que trae Pillow (desde la 10.1 se puede agrandar).
LETRAS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
)

# Cuándo dos capturas son «la misma»: un píxel cuenta como distinto si algún canal cambia más que TOLERANCIA (así
# un gris un poco más oscuro, el cambio de contraste típico, cuenta). Son casi iguales si los distintos no llegan a
# MIN_DISTINTOS ni a PARTE_MINIMA de la imagen (el cursor que titila, un píxel de borde): un número que cambia de
# «200» a «2» ya los pasa.
TOLERANCIA = 24
MIN_DISTINTOS = 30
PARTE_MINIMA = 0.00003
# Se recorta si la zona que cambia ocupa menos que esto de la captura; con aire alrededor y un tamaño mínimo, para
# que se entienda dónde está.
RECORTAR_SI_OCUPA = 0.5
AIRE_MIN = 60
AIRE_PARTE = 0.25
RECORTE_MIN = (640, 260)   # lo bastante para ver de qué parte de la pantalla es
AIRE_DE_LA_MARCA = 8         # el recuadro, un poco afuera de lo que cambia: que no tape el texto
SALE_CASI_IGUALES = 3


def letra(tam: int):
    from PIL import ImageFont

    for ruta in LETRAS:
        if pathlib.Path(ruta).exists():
            return ImageFont.truetype(ruta, tam)
    try:
        return ImageFont.load_default(size=tam)
    except TypeError:  # Pillow viejo
        return ImageFont.load_default()


def con_rotulo(im, texto: str, color: str):
    """La captura con una franja de color arriba y el rótulo en blanco (más chico si no entra; si igual no entra,
    cortado con «…»)."""
    from PIL import Image, ImageDraw

    franja = max(44, im.width // 18)
    lienzo = Image.new("RGB", (im.width, im.height + franja), color)
    lienzo.paste(im, (0, franja))
    dibujo = ImageDraw.Draw(lienzo)
    lugar = im.width - 32
    tam = int(franja * 0.6)
    while tam > int(franja * 0.32) and dibujo.textlength(texto, font=letra(tam)) > lugar:
        tam -= 2
    while len(texto) > 6 and dibujo.textlength(texto, font=letra(tam)) > lugar:
        texto = texto[:-2].rstrip() + "…"
    dibujo.text((16, franja // 2), texto, fill="white", font=letra(tam), anchor="lm")
    return lienzo


@dataclass(frozen=True)
class Comparacion:
    distintos: int                            # píxeles que cambian
    total: int                                # píxeles de la captura
    caja: tuple[int, int, int, int] | None    # (x0, y0, x1, y1) de lo que cambia; None si nada o si no se compara
    mismo_tamano: bool

    @property
    def casi_iguales(self) -> bool:
        return self.mismo_tamano and self.distintos < max(MIN_DISTINTOS, self.total * PARTE_MINIMA)


def comparar(antes, ahora, tolerancia: int = TOLERANCIA) -> Comparacion:
    """Cuánto y dónde cambia de una captura a la otra. Si no tienen el mismo tamaño, cambió el armado de la pantalla:
    no se compara píxel a píxel (no son iguales y no se recorta). Pura."""
    from PIL import ImageChops

    total = antes.width * antes.height
    if antes.size != ahora.size:
        return Comparacion(total, total, None, False)
    r, g, b = ImageChops.difference(antes.convert("RGB"), ahora.convert("RGB")).split()
    mayor = ImageChops.lighter(ImageChops.lighter(r, g), b)
    distintos = mayor.point(lambda v: 255 if v > tolerancia else 0)
    cuantos = distintos.histogram()[255]
    return Comparacion(cuantos, total, distintos.getbbox() if cuantos else None, True)


def zona_a_recortar(caja, tamano: tuple[int, int]) -> tuple[int, int, int, int] | None:
    """La zona de la captura que conviene mostrar: lo que cambia con aire alrededor (AIRE_PARTE de su tamaño, por lo
    menos AIRE_MIN) y de por lo menos RECORTE_MIN, sin salirse. None si lo que cambia ya ocupa casi toda la captura
    (no vale la pena recortar). Pura."""
    if caja is None:
        return None
    ancho, alto = tamano
    x0, y0, x1, y1 = caja
    if (x1 - x0) * (y1 - y0) >= RECORTAR_SI_OCUPA * ancho * alto:
        return None
    aire = max(AIRE_MIN, int(max(x1 - x0, y1 - y0) * AIRE_PARTE))
    x0, y0, x1, y1 = x0 - aire, y0 - aire, x1 + aire, y1 + aire

    def estirar(a: int, b: int, minimo: int, largo: int) -> tuple[int, int]:
        minimo = min(minimo, largo)
        if b - a < minimo:
            centro = (a + b) // 2
            a, b = centro - minimo // 2, centro - minimo // 2 + minimo
        if a < 0:
            a, b = 0, b - a
        if b > largo:
            a, b = a - (b - largo), largo
        return max(0, a), min(largo, b)

    x0, x1 = estirar(x0, x1, RECORTE_MIN[0], ancho)
    y0, y1 = estirar(y0, y1, RECORTE_MIN[1], alto)
    return x0, y0, x1, y1


def unir(cajas):
    """La caja que encierra a todas (las que no son None). Pura."""
    cajas = [c for c in cajas if c]
    if not cajas:
        return None
    return (min(c[0] for c in cajas), min(c[1] for c in cajas), max(c[2] for c in cajas), max(c[3] for c in cajas))


def marcar(im, cajas) -> None:
    from PIL import ImageDraw

    d = ImageDraw.Draw(im)
    for x0, y0, x1, y1 in cajas:
        for g in range(4):
            d.rectangle((x0 - g, y0 - g, x1 + g, y1 + g), outline=MARCA)


def _marcos(textos: list[str]) -> list[tuple[int, int, int, int]]:
    cajas = []
    for m in textos:
        x, y, w, h = (int(float(v)) for v in m.split(","))
        cajas.append((x, y, x + w, y + h))
    return cajas


class CasiIguales(Exception):
    """El antes y el ahora se ven casi iguales: no se arma la imagen."""


def antes_y_ahora(antes, ahora, ancho: int = 1000, marcos: list[tuple[int, int, int, int]] | None = None,
                  recortar: bool = True, texto_antes: str = "", texto_ahora: str = ""):
    """La imagen del antes y ahora (PIL), o CasiIguales. Recorta y marca lo que cambia si es una parte chica (ver el
    docstring del módulo)."""
    from PIL import Image

    antes, ahora = antes.convert("RGB"), ahora.convert("RGB")
    c = comparar(antes, ahora)
    if c.casi_iguales:
        raise CasiIguales(f"ANTES y AHORA se ven casi iguales ({c.distintos} píxeles distintos de {c.total}).")
    marcos = list(marcos or [])
    # Lo que cambia es una parte chica si da para recortar: entonces se marca (aunque se pida la pantalla entera).
    zona = zona_a_recortar(unir([c.caja, *marcos]), antes.size) if c.mismo_tamano else None
    if marcos:
        a_marcar = marcos
    elif zona and c.caja:
        x0, y0, x1, y1 = c.caja
        a_marcar = [(x0 - AIRE_DE_LA_MARCA, y0 - AIRE_DE_LA_MARCA, x1 + AIRE_DE_LA_MARCA, y1 + AIRE_DE_LA_MARCA)]
    else:
        a_marcar = []
    zona = zona if recortar else None
    for im in (antes, ahora):
        marcar(im, a_marcar)
    if zona:
        antes, ahora = antes.crop(zona), ahora.crop(zona)

    de_celular = all(i.height > i.width for i in (antes, ahora))
    # Cada una a su ancho final ANTES de rotular: así la letra queda del mismo tamaño en las dos y no se achica con la
    # imagen.
    a_cada_una = ancho // 2 if de_celular else ancho

    def a_lo_ancho(im):
        return im if im.width <= a_cada_una else im.resize((a_cada_una, int(im.height * a_cada_una / im.width)))

    rotulo_antes = f"ANTES: {texto_antes.strip()}" if texto_antes.strip() else "ANTES"
    rotulo_ahora = f"AHORA: {texto_ahora.strip()}" if texto_ahora.strip() else "AHORA"
    antes = con_rotulo(a_lo_ancho(antes), rotulo_antes, ROJO)
    ahora = con_rotulo(a_lo_ancho(ahora), rotulo_ahora, VERDE)
    hueco = 16
    if de_celular:
        lienzo = Image.new("RGB", (antes.width + ahora.width + hueco, max(antes.height, ahora.height)), "white")
        lienzo.paste(antes, (0, 0))
        lienzo.paste(ahora, (antes.width + hueco, 0))
    else:
        lienzo = Image.new("RGB", (max(antes.width, ahora.width), antes.height + ahora.height + hueco), "white")
        lienzo.paste(antes, (0, 0))
        lienzo.paste(ahora, (0, antes.height + hueco))
    return lienzo


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("capturas", nargs="+")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--marco", action="append", default=[], help="x,y,ancho,alto (repetible)")
    ap.add_argument("--ancho", type=int, default=1000)
    ap.add_argument("--antes", default="", help="qué se veía antes, en pocas palabras (va en la franja roja)")
    ap.add_argument("--ahora", default="", help="qué se ve ahora, en pocas palabras (va en la franja verde)")
    ap.add_argument("--sin-recorte", action="store_true", help="la pantalla entera, aunque cambie una parte chica")
    a = ap.parse_args()

    from PIL import Image

    imgs = [Image.open(p).convert("RGB") for p in a.capturas[:2]]
    if len(imgs) == 2:
        try:
            im = antes_y_ahora(imgs[0], imgs[1], a.ancho, _marcos(a.marco), not a.sin_recorte, a.antes, a.ahora)
        except CasiIguales as exc:
            print(f"{exc} No armé la imagen: ese antes y ahora no va al mail. Contá el cambio con palabras, o sacá "
                  "la captura de la pantalla donde se ve.", file=sys.stderr)
            raise SystemExit(SALE_CASI_IGUALES) from None
    else:
        im = imgs[0]
        marcar(im, _marcos(a.marco))
        im = im if im.width <= a.ancho else im.resize((a.ancho, int(im.height * a.ancho / im.width)))
    salida = pathlib.Path(a.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    im.save(salida, "JPEG", quality=70, optimize=True)
    print(f"{salida} ({salida.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
