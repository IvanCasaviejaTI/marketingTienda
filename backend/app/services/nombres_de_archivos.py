"""El nombre de cada archivo que sube la agencia (02/12/2026).

Pedido de Ivan: «en la parte de las tarjetas de Trello, al momento en el que
Publicis sube los archivos, los nombres de los archivos deben ser descriptivos
realmente de lo que son esos banners: automáticamente tenés que crearle las
medidas, asignarlo al tamaño que dé y ponerle el nombre del tipo de banner.
Además, si son una tarea de destacados, OBLIGADAMENTE DEBEN PONER EL SKU del
producto: si no ponen el SKU no pueden avanzar ni hacer el envío. Hartos de que
nos manden con cualquier nombre».

Cada imagen de un envío (suelta o adentro del ZIP) se mide en su tamaño
ORIGINAL, se asigna a una pieza del pedido con el mismo reparto que dice qué
falta (app/services/piezas.py) y se llama

    <pieza> <ancho>x<alto>[ SKU <sku>][ (<n>)].<ext>

«Header (web) 1920x416.png», «Destacados 600x600 SKU 580735.png». Si no es de
ninguna pieza del pedido, o el pedido no tiene piezas con medida, va la base
de la tarjeta (`tipos_de_tarea.base_generica`: «Banners», «Cenefas A4»). Los PDF,
los videos y las imágenes que no se pueden medir conservan su nombre (más el
SKU, si la tarjeta lo pide): renombrarlos por tipo perdería si es la tapa o el
interior de un folleto. Lo demás (fuentes, .psd) no se toca.

Es el espejo de frontend/lib/calendario/nombres.ts: la pantalla muestra los
nombres mientras se arma el envío y el servidor los vuelve a calcular con sus
propias medidas (manda él). Las dos pruebas leen los mismos casos
(frontend/lib/calendario/nombres-casos.json): si una cambia, falla la otra.

Puro (sin base) a propósito: tests/test_nombres_de_archivos.py.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from datetime import date

from app.services import piezas as reparto

# Hasta cuántas letras la base de un nombre («Header (web)», el nombre de un
# PDF) y el nombre del ZIP entero.
LARGO_BASE = 100
LARGO_ZIP = 120
# Si la limpieza deja el texto vacío.
SIN_NOMBRE = "Pieza"

EXTENSIONES_IMAGEN = ("jpg", "jpeg", "png", "webp")
EXTENSIONES_VIDEO = ("mp4", "mov", "m4v", "webm")
# Las clases de archivo que se nombran (y que llevan el SKU si la tarjeta lo pide).
CLASES = ("imagen", "pdf", "video")

_MARCAS = re.compile("[\u0300-\u036f]")
_RAROS = re.compile(r"[^A-Za-z0-9 ().,_+&%-]")
_ESPACIOS = re.compile(" {2,}")
_GUIONES = re.compile("-{2,}")
_BLANCOS = re.compile(r"\s+")
_SKU = re.compile(r"^[0-9]{4,8}$")


def _bordes(texto: str) -> str:
    """Sin espacios, puntos ni guiones al principio ni al final."""
    return texto.strip(" .-")


def sin_caracteres_raros(texto: str | None, largo: int = LARGO_BASE) -> str:
    """El texto en ASCII, para que el nombre sirva en Windows, macOS y
    SharePoint/OneDrive (sin " * : < > ? / \\ |) y el ZIP no se pelee con la
    codificación de los nombres (ver `nombre_real` en materiales.py):

    1. NFKD y sin las marcas U+0300–U+036F (á → a, ñ → n, ü → u). Solo ese
       rango, igual que el navegador: `unicodedata.combining` mira más.
    2. Lo que no sea A-Z, a-z, 0-9, el espacio o ( ) . _ , + & % - pasa a «-»:
       «Búsqueda/Categoría» → «Busqueda-Categoria», «Redes 4:5» → «Redes 4-5».
    3. Espacios seguidos, uno; guiones seguidos, uno; sin espacios, puntos ni
       guiones al principio ni al final.
    4. Hasta `largo` letras (se corta al final y se vuelve a limpiar el
       final). Si queda vacío, «Pieza». Pura."""
    limpio = _MARCAS.sub("", unicodedata.normalize("NFKD", texto or ""))
    limpio = _RAROS.sub("-", limpio)
    limpio = _bordes(_GUIONES.sub("-", _ESPACIOS.sub(" ", limpio)))
    limpio = _bordes(limpio[:largo])
    return limpio or SIN_NOMBRE


def _partir_ruta(nombre: str) -> tuple[str, str]:
    """("Banners/", "Artboard 1.png"): la carpeta (con su «/») y el archivo."""
    corte = nombre.rfind("/") + 1
    return nombre[:corte], nombre[corte:]


def _partir_extension(archivo: str) -> tuple[str, str]:
    """("Artboard 1", "png"): sin la extensión y la extensión tal cual. Un
    punto al principio («.DS_Store») no es una extensión."""
    punto = archivo.rfind(".")
    if punto <= 0:
        return archivo, ""
    return archivo[:punto], archivo[punto + 1:]


def extension_de(nombre: str | None) -> str:
    """La extensión del archivo, en minúscula y sin el punto («jpeg» queda
    «jpg»); vacía si no tiene. Pura."""
    _, ext = _partir_extension(_partir_ruta(nombre or "")[1])
    ext = ext.lower()
    return "jpg" if ext == "jpeg" else ext


def clase_para_nombre(nombre: str | None) -> str:
    """Qué es el archivo para nombrarlo, por su extensión: 'imagen' (JPG, PNG,
    WebP), 'pdf', 'video' (MP4, MOV, M4V, WebM) u 'otro' (no se toca). No es
    la `_clase` de materiales.py, que decide qué mira la IA (para ella un
    video sigue siendo «otro»). Pura."""
    ext = extension_de(nombre)
    if ext in EXTENSIONES_IMAGEN:
        return "imagen"
    if ext == "pdf":
        return "pdf"
    if ext in EXTENSIONES_VIDEO:
        return "video"
    return "otro"


def extension_por_tipo(tipo_mime: str | None) -> str | None:
    """La extensión de una imagen por su tipo real (el de los primeros bytes,
    ver `tipo_de_imagen`): 'jpg', 'png' o 'webp'. Pura."""
    return {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(tipo_mime or "")


def sku_valido(texto: str | None) -> str | None:
    """El SKU del producto, limpio: sin espacios y solo números, de 4 a 8 (en
    la plataforma se ven de 5 y 6: 580735, 17780). Se guarda como texto, con
    los ceros de adelante, y no se compara con ninguna lista (no hay un
    catálogo completo). Vacío: None (no hay). ValueError con el mensaje para
    la persona si no es un SKU. Pura."""
    limpio = _BLANCOS.sub("", texto or "")
    if not limpio:
        return None
    if not _SKU.match(limpio):
        raise ValueError(f"«{limpio}» no es un SKU: son solo números (de 4 a 8)")
    return limpio


def nombre_de_archivo(base: str, ext: str | None, medidas: tuple[int, int] | None = None,
                      sku: str | None = None) -> str:
    """«Header (web) 1920x416.png», «Destacados 600x600 SKU 580735.png»: la
    base limpia, la medida REAL con una «x» minúscula, el SKU si hay y la
    extensión. Sin medidas, solo la base y el SKU («folleto SKU 580735.pdf»).
    El « (2)» de los repetidos lo pone `sin_repetir`. Pura."""
    partes = [sin_caracteres_raros(base, LARGO_BASE)]
    if medidas:
        partes.append(f"{medidas[0]}x{medidas[1]}")
    if sku:
        partes.append(f"SKU {sku}")
    nombre = " ".join(partes)
    return f"{nombre}.{ext}" if ext else nombre


def nombre_conservado(original: str, sku: str | None) -> str:
    """El nombre de un PDF, un video o una imagen que no se pudo medir: sin
    SKU, tal cual llegó (no se toca); con SKU, la base original limpia más
    « SKU <sku>», sin repetirlo si ya lo traía (lo volvieron a subir). La
    carpeta adentro del ZIP se conserva. Pura."""
    if not sku:
        return original
    carpeta, archivo = _partir_ruta(original)
    base, _ = _partir_extension(archivo)
    limpia = sin_caracteres_raros(base, LARGO_BASE)
    ext = extension_de(archivo)
    if limpia.lower() == f"sku {sku}" or limpia.lower().endswith(f" sku {sku}"):
        return carpeta + (f"{limpia}.{ext}" if ext else limpia)
    return carpeta + nombre_de_archivo(limpia, ext, None, sku)


def _con_numero(nombre: str, n: int) -> str:
    """«Header (web) 1920x416 (2).png»: el número antes de la extensión."""
    carpeta, archivo = _partir_ruta(nombre)
    base, ext = _partir_extension(archivo)
    return f"{carpeta}{base} ({n})" + (f".{ext}" if ext else "")


def sin_repetir(nombres: Sequence[str], ocupados: Iterable[str] = ()) -> list[str]:
    """Los nombres, únicos sin mirar mayúsculas (Windows y macOS no las
    distinguen) y por la ruta entera: el que repite lleva « (2)», « (3)»…
    antes de la extensión, en su orden. `ocupados`: los que ya están (los del
    envío al sumar archivos, lo que no se renombra del ZIP). Pura."""
    usados = {n.lower() for n in ocupados}
    salida: list[str] = []
    for nombre in nombres:
        candidato, n = nombre, 2
        while candidato.lower() in usados:
            candidato = _con_numero(nombre, n)
            n += 1
        usados.add(candidato.lower())
        salida.append(candidato)
    return salida


def nombres_del_envio(
    archivos: Sequence[Mapping], piezas: Sequence[Mapping], base: str, pide_sku: bool,
    ocupados: Iterable[str] = (), cubiertas: Iterable[str] = (),
) -> list[dict]:
    """El nombre de cada archivo de un envío, en su orden (primero las
    sueltas, después las del ZIP por su lugar en el índice).

    Cada archivo: {origen: 'suelta' | 'zip', nombre: con el que llegó (en el
    ZIP, la ruta entera), medidas: (ancho, alto) del ORIGINAL o None, ext: la
    del tipo real (por los primeros bytes) o None, sku: lo escrito o None,
    pieza: la elegida en «¿Qué pieza es?» o None}. `piezas`: las del pedido
    (`piezas_del_pedido`). `base`: la de la tarjeta (`base_generica`).
    `ocupados`: nombres que ya están (los del envío al sumar archivos).
    `cubiertas`: las piezas que ya tiene el envío (al sumar): no entran en el
    reparto, pero una imagen que las cubre igual es de esa pieza (con « (2)»).
    La pieza elegida manda siempre que la imagen la cubra, aunque la elija
    otra imagen o ya esté en `cubiertas`: esa imagen no entra en el reparto
    y lleva « (2)».

    Devuelve, por archivo: {nombre, pieza (su nombre o None), coincide (True,
    False si el pedido tiene medidas y no es de ninguna, None si no se puede
    saber), sku (limpio o None), falta_sku, sku_malo (el mensaje, si lo
    escrito no es un SKU), clase}. Pura."""
    pedido = list(piezas)
    por_nombre = {p["nombre"]: i for i, p in enumerate(pedido)}
    ya = {n for n in cubiertas if n in por_nombre}
    libres = [i for i, p in enumerate(pedido) if p["nombre"] not in ya]

    salida: list[dict] = []
    medidas_de: dict[int, tuple[int, int]] = {}  # archivo -> medidas, de las imágenes medidas
    medidas_reparto: list[tuple[int, int]] = []
    elegidas: dict[int, int] = {}
    en_reparto: list[int] = []  # qué archivo es cada imagen del reparto
    pieza_de: dict[int, int | None] = {}  # archivo -> su pieza (su lugar en `pedido`)
    tomadas: set[int] = set()  # las elegidas que ya fueron al reparto
    for a in archivos:
        clase = "imagen" if a.get("origen") == "suelta" else clase_para_nombre(a.get("nombre"))
        sku, sku_malo = None, None
        if clase in CLASES:
            try:
                sku = sku_valido(a.get("sku"))
            except ValueError as exc:
                sku_malo = str(exc)
        salida.append({
            "nombre": a.get("nombre") or "", "pieza": None, "coincide": None, "sku": sku,
            "falta_sku": bool(pide_sku and clase in CLASES and sku is None and sku_malo is None),
            "sku_malo": sku_malo, "clase": clase,
        })
        if clase != "imagen" or not a.get("medidas"):
            continue
        k = len(salida) - 1
        medidas = (int(a["medidas"][0]), int(a["medidas"][1]))
        medidas_de[k] = medidas
        elegida = por_nombre.get(a.get("pieza") or "")
        if elegida is not None and reparto.cubre(medidas, pedido[elegida]):
            if elegida not in libres or elegida in tomadas:
                # Lo elegido manda aunque esa pieza ya la tenga otra imagen
                # (dos variantes del header) o el envío (al sumar): la imagen
                # sale del reparto, así no le saca una pieza libre a nadie, y
                # lleva « (2)». Si fuera al reparto, le tocaría otra pieza de
                # la misma medida y el nombre diría lo contrario de lo que
                # eligió la persona (los nombres cruzados).
                pieza_de[k] = elegida
                continue
            tomadas.add(elegida)
            elegidas[len(medidas_reparto)] = libres.index(elegida)
        medidas_reparto.append(medidas)
        en_reparto.append(k)

    asignadas = reparto.asignar_piezas([pedido[i] for i in libres], medidas_reparto, elegidas)
    for j, k in enumerate(en_reparto):
        if asignadas[j] is not None:
            pieza_de[k] = libres[asignadas[j]]
        else:
            # El reparto no le dio ninguna (otra imagen ya es de esa pieza): la
            # primera que cubre, primero las exactas. Sale con « (2)».
            cand = reparto.candidatas(medidas_de[k], pedido)
            pieza_de[k] = cand[0] if cand else None
    for k, medidas in medidas_de.items():
        a, s, p = archivos[k], salida[k], pieza_de[k]
        if p is not None:
            s["pieza"], s["coincide"] = pedido[p]["nombre"], True
        elif pedido:
            s["coincide"] = False
        ext = a.get("ext") or extension_de(a.get("nombre")) or "jpg"
        carpeta = _partir_ruta(a.get("nombre") or "")[0] if a.get("origen") == "zip" else ""
        s["nombre"] = carpeta + nombre_de_archivo(s["pieza"] or base, ext, medidas, s["sku"])
    for k, s in enumerate(salida):
        if k not in medidas_de and s["clase"] in CLASES:
            s["nombre"] = nombre_conservado(s["nombre"], s["sku"])

    # Únicos. Lo del ZIP que queda como vino no se toca (y nadie más puede
    # llevar su nombre); el resto, en su orden, con « (2)» si repite.
    fijos = {k for k, a in enumerate(archivos) if a.get("origen") == "zip" and salida[k]["nombre"] == a.get("nombre")}
    reservados = [salida[k]["nombre"] for k in sorted(fijos)] + list(ocupados)
    otros = [k for k in range(len(salida)) if k not in fijos]
    for k, nombre in zip(otros, sin_repetir([salida[k]["nombre"] for k in otros], reservados)):
        salida[k]["nombre"] = nombre
    return salida


def nombre_del_zip(base: str, fecha: date) -> str:
    """«Ciberlunes - Banners - 02-12-2026.zip»: la base (la acción y el tipo,
    sin lo tildado; sin tipo, el título), limpia, y el día del envío en
    Montevideo. Hasta 120 letras: si la base es muy larga se corta ella, no
    la fecha. Pura."""
    final = f" - {fecha.strftime('%d-%m-%Y')}.zip"
    return sin_caracteres_raros(base, LARGO_ZIP - len(final)) + final
