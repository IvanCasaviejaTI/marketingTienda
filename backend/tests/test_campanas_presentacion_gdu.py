"""La presentación de los lunes con las campañas de GDU (scripts/campanas/presentacion_gdu.py; Ivan,
15/12/2026: «una PPT en la que se ponen los pantallazos de todas las acciones… así tal cual como vos lo
armás en la plataforma… que solo lo mande los lunes»). Sin red: un día inventado, con banners dibujados
con PIL. Lo que se cuida:

- salen solo Disco, Devoto y Géant, de las mismas filas del Excel, y la misma campaña en varias
  cadenas va en una sola lámina (con dónde está en cada una);
- cuántas láminas, los textos de la tapa, del resumen y de cada campaña (lo de la tarjeta de Mi
  competencia: vigencia, tipo, dónde está, sección, fuerza, productos con su precio y el link);
- una campaña sin imagen (o con la imagen rota) sale igual, con «Sin imagen» y el link;
- los textos largos se cortan con «…»; las imágenes van en JPEG y el archivo pesa poco (con 60
  campañas, menos de 15 MB); si se pasa del tope se rehace más liviano;
- solo los lunes (por la fecha del día), y lo que baja de la plataforma y de la cadena para armarla.
"""
import datetime as dt
import io
import json
import random
import sys
import urllib.error
import zipfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from pptx import Presentation

CAMPANAS = Path(__file__).resolve().parents[1] / "scripts" / "campanas"
sys.path.insert(0, str(CAMPANAS))
import campanas_del_dia as cd  # noqa: E402
import plataforma_campanas as pc  # noqa: E402
import presentacion_gdu as pg  # noqa: E402

LUNES, VIERNES = "2026-12-21", "2026-12-18"
H_TRES, H_COCA, H_VINO, H_TELE, H_TEXTIL, H_CANASTA, H_LARGO, H_SIN_ARCHIVO, H_TATA = (
    f"{i:x}" * 40 for i in range(1, 10))
TOPE_DE_LA_PRUEBA = 15.0


# ── Un día inventado ──────────────────────────────────────────────────────────

def banner(ruta: Path, ancho: int, alto: int, color: tuple[int, int, int], texto: str, formato="JPEG") -> Path:
    """Un banner dibujado: un degradé, un recuadro y un texto (se comprime como uno de verdad)."""
    im = Image.new("RGB", (ancho, alto), color)
    d = ImageDraw.Draw(im)
    for x in range(0, ancho, 4):
        tono = tuple(min(255, c + x * 60 // ancho) for c in color)
        d.rectangle([x, 0, x + 3, alto], fill=tono)
    d.rectangle([ancho // 10, alto // 5, ancho // 2, alto * 4 // 5], fill=(255, 255, 255))
    d.ellipse([ancho * 6 // 10, alto // 6, ancho * 6 // 10 + alto * 2 // 3, alto * 5 // 6], fill=(240, 200, 40))
    d.text((ancho // 10 + 12, alto // 5 + 12), texto, fill=(20, 20, 20))
    ruta.parent.mkdir(parents=True, exist_ok=True)
    im.save(ruta, formato, **({"quality": 85} if formato == "JPEG" else {}))
    return ruta


def _prod(nombre, precio, antes=None, moneda="$"):
    return {"nombre": nombre, "marca": "", "moneda": moneda, "precio": precio, "precio_antes": antes,
            "precio_con": None, "condicion": "", "link": f"https://www.disco.com.uy/product/{abs(hash(nombre)) % 10**6}",
            "codigo": ""}


def _fila(cadena, clave, promo, **kw):
    f = {"cadena": cadena, "clave": clave, "promo": promo, "dias": "", "medio_condicion": "", "vigencia": "No indicada",
         "desde": None, "hasta": None, "posicion": "", "orden": 999, "fuente": f"https://{cd.SITIO.get(cadena, 'x.test')}/",
         "otras_fuentes": [], "link": "", "imagen": "", "imagen_local": "", "imagen_hash": "", "tipo": "",
         "origen": "Banner de portada", "nota": "", "ocr": "", "productos": [], "productos_total": None,
         "productos_de": []}
    f.update(kw)
    if f["desde"] or f["hasta"]:
        f["vigencia"] = cd.texto_vigencia(dt.date.fromisoformat(f["desde"]) if f["desde"] else None,
                                          dt.date.fromisoformat(f["hasta"]) if f["hasta"] else None)
    return f


def dia_inventado(carpeta: Path, fecha: str = LUNES) -> dict:
    """Un lunes de GDU con todo lo que se puede ver: un banner en las tres cadenas, unas bases en las tres
    sin imagen, una pauta, banners anchos, uno vertical y uno cuadrado, productos con descuento y en
    dólares, un texto larguísimo, un banner sin su imagen, un distintivo y un catálogo, y filas de Ta-Ta y
    El Dorado (que no van). Deja las imágenes en carpeta/banners_gdu (como las baja la plataforma)."""
    b = carpeta / "banners_gdu"
    banner(b / f"{H_TRES}.jpg", 1280, 267, (200, 30, 60), "Juguetes 30% los martes con Santander")
    banner(b / f"{H_COCA}.jpg", 1240, 220, (180, 0, 0), "Coca-Cola 2,25 L a $129")
    banner(b / f"{H_VINO}.jpg", 420, 540, (90, 20, 60), "Vinos: 25% en la segunda")
    banner(b / f"{H_TELE}.jpg", 600, 600, (20, 40, 120), "12 cuotas en televisores")
    banner(b / f"{H_CANASTA}.jpg", 1280, 266, (20, 110, 60), "Canastas navideñas desde $990")
    banner(b / f"{H_LARGO}.jpg", 1200, 200, (40, 40, 40), "Black Friday extendido")
    # El de textil, de lo completado desde la nube: un PNG con transparencia (imagen_local).
    im = Image.new("RGBA", (528, 220), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle([20, 20, 500, 200], fill=(230, 120, 30, 255))
    textil = carpeta / "directo" / "banners" / fecha / "geant-002-textil.png"
    textil.parent.mkdir(parents=True, exist_ok=True)
    im.save(textil, "PNG")
    banner(b / f"{H_TATA}.jpg", 1280, 300, (0, 0, 200), "Ta-Ta")
    juguetes = [_prod("Bicicleta Rodado 12 con rueditas y canasto", 1990, 2490), _prod("Muñeca articulada", 790, 990),
                _prod("Pista de autos con loop doble y lanzador a pila, incluye dos autos", 2290),
                _prod("Peluche oso 40 cm", 590, 690), _prod("Pelota de fútbol N.º 5", 490),
                _prod("Rompecabezas 1000 piezas", 650), _prod("Auto a control remoto", 1490, 1990)]
    tres = dict(dias="Martes", medio_condicion="Santander", tipo="Banco o medio de pago", desde="2026-12-15",
                hasta="2026-12-29", imagen_hash=H_TRES, productos=juguetes, productos_total=48,
                promo="[Banner] Juguetes: 30% de descuento los martes con Santander")
    base_lunes = dict(dias="Lunes", medio_condicion="Santander / HiperMás", tipo="Banco o medio de pago",
                      desde="2026-12-01", hasta="2026-12-31", origen="Bases y condiciones")
    texto_lunes = ("Lunes de diciembre: 15% de descuento con tarjetas de crédito Santander y 20% de descuento con "
                   "tarjetas de crédito Hipermás.")
    largo = ("[Banner] Black Friday extendido: hasta 50% de descuento en electrodomésticos, tecnología, hogar, "
             "textil y juguetes seleccionados, con todas las tarjetas, en 12 cuotas sin recargo con OCA, Visa y "
             "Mastercard, más envío gratis en compras web de más de $ 2.500 a todo el país y retiro en sucursal; "
             "válido del 1 al 31 de diciembre de 2026 o hasta agotar stock, no acumulable con otras promociones ni "
             "con descuentos de socios, precios con IVA incluido e imágenes ilustrativas, y la entrega es en 48 horas hábiles")
    promos = [
        _fila("Disco", "d1", link="https://www.disco.com.uy/productos/landing/GR_COL_1", posicion="Carrusel principal 1/8",
              orden=1, productos_de=["https://www.disco.com.uy/productos/landing/GR_COL_1"], **tres),
        _fila("Devoto", "v1", link="https://www.devoto.com.uy/productos/landing/GR_COL_1",
              posicion="Carrusel principal 2/9; Banner de portada 3", orden=2, **tres),
        _fila("Géant", "g1", link="https://www.geant.com.uy/productos/landing/GR_COL_1", posicion="Carrusel principal 1/12",
              orden=1, **tres),
        _fila("Disco", "d2", texto_lunes, fuente="https://www.disco.com.uy/bases-de-promociones", **base_lunes),
        _fila("Devoto", "v2", texto_lunes, fuente="https://www.devoto.com.uy/bases-de-promociones", **base_lunes),
        _fila("Géant", "g2", texto_lunes, fuente="https://www.geant.com.uy/bases-de-promociones", **base_lunes),
        _fila("Disco", "d3", "[Banner] Coca-Cola: 2,25 L a $129", tipo="Pauta de una marca: Coca-Cola",
              hasta="2026-12-22", posicion="Banner de portada 2", orden=102, imagen_hash=H_COCA,
              link="https://www.disco.com.uy/productos/landing/GR_COL_2", productos_total=3,
              productos=[_prod("Refresco Coca-Cola Sabor Original 2,25 L", 129, 159),
                         _prod("Refresco Coca-Cola Sin Azúcar 2,25 L", 129, 159), _prod("Coca-Cola lata 354 ml", 59)]),
        _fila("Devoto", "v3", "[Banner] Vinos de la semana: 25% en la segunda unidad", hasta="2026-12-27",
              posicion="Banner de portada 1", orden=101, imagen_hash=H_VINO, tipo="Campaña de la cadena",
              link="https://www.devoto.com.uy/productos/landing/GR_COL_3", productos_total=12,
              productos=[_prod("Vino Tannat Reserva Familia Deicas Preludio Barrel Select 750 ml", 1290, 1490),
                         _prod("Vino Tinto Don Pascual Roble 750 ml", 390), _prod("Espumoso Brut Nature 750 ml", 590, 690)]),
        _fila("Géant", "g3", "[Banner] Hasta 12 cuotas sin recargo en televisores", tipo="Banco o medio de pago",
              medio_condicion="Todas las tarjetas de crédito", posicion="Banner de portada 4", orden=104,
              imagen_hash=H_TELE, link="https://www.geant.com.uy/productos/landing/GR_COL_4", productos_total=7,
              productos=[_prod('Smart TV 55" 4K UHD Samsung', 549, 649, "U$S"), _prod('Smart TV 43" Full HD', 299, None, "U$S")]),
        _fila("Géant", "g4", "[Banner] Textil verano: 40% en remeras", hasta=fecha, posicion="Carrusel principal 3/12",
              orden=3, imagen_hash=H_TEXTIL, imagen_local=str(textil), link="https://www.geant.com.uy/textiles"),
        _fila("Disco", "d5", "[Banner] Canastas navideñas desde $990", posicion="Banner de portada 5", orden=105,
              imagen_hash=H_CANASTA, link="https://www.disco.com.uy/landing/canastas"),
        _fila("Devoto", "v5", "[Banner] Canastas navideñas desde $990", posicion="Banner de portada 6", orden=106,
              imagen_hash=H_CANASTA, link="https://www.devoto.com.uy/landing/canastas"),
        _fila("Disco", "d6", largo, posicion="Carrusel principal 2/8", orden=2, imagen_hash=H_LARGO,
              link="https://www.disco.com.uy/landing/black-friday-extendido-2026-con-todas-las-tarjetas"),
        _fila("Devoto", "v7", "[Banner] Mercado de carnes: todos los martes", dias="Martes", posicion="Carrusel principal 5/9",
              orden=5, imagen_hash=H_SIN_ARCHIVO, link="https://www.devoto.com.uy/productos/landing/GR_COL_9"),
        _fila("Géant", "g8", "Distintivo en productos: «Precio Insuperable»", tipo="Campaña de la cadena",
              origen="Distintivo en productos"),
        _fila("Géant", "g9", "Catálogo «Un mundo de regalos»", tipo="Campaña de la cadena", desde="2026-11-30",
              hasta="2027-01-06", origen="Catálogo / folleto", fuente="https://player.flipsnack.com/?hash=abc"),
        _fila("Ta-Ta", "t1", "[Banner] Martes 20% con BROU", posicion="Carrusel principal 1/6", orden=1,
              imagen_hash=H_TATA, dias="Martes", medio_condicion="BROU"),
        _fila("El Dorado", "e1", "Miércoles con OCA", tipo="Banco o medio de pago", origen="Bases y condiciones"),
    ]
    cadenas = {c: {"filas": sum(f["cadena"] == c for f in promos), "nuevas": 0, "estado": "ok", "detalle": "",
                   "sitio": cd.SITIO[c], "camino": "plataforma"} for c in ("Disco", "Devoto", "Géant", "Ta-Ta", "El Dorado")}
    datos = {"fecha": fecha, "comparado_con": VIERNES, "sin_comparar": [], "promos": promos, "cadenas": cadenas,
             "nuevas_hoy": ["d1", "v1", "d3", "g4", "t1"], "info": ["Cómo"], "avisos": []}
    (carpeta / f"campanas_{fecha}.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    (carpeta / "secciones.json").write_text(json.dumps({
        "d1": {"secciones": ["Juguetería"], "subsecciones": ["Juguetería > Juguetes"], "fuente": "productos"},
        "d3": {"secciones": ["Bebidas"], "subsecciones": ["Bebidas > Refrescos"], "fuente": "productos"},
        "v3": {"secciones": ["Bebidas"], "subsecciones": [], "fuente": "productos"},
    }, ensure_ascii=False), encoding="utf-8")
    (carpeta / "lecturas.json").write_text(json.dumps({
        H_TELE: {"promo": "Hasta 12 cuotas sin recargo en televisores", "tipo": "banco", "secciones": "Electro y Tecnología"},
    }, ensure_ascii=False), encoding="utf-8")
    return datos


def armar(tmp_path, datos=None, **kw):
    datos = datos or dia_inventado(tmp_path)
    ruta = tmp_path / f"campanas_gdu_{datos['fecha']}.pptx"
    r = pg.presentacion_desde_datos(
        datos, ruta, banners=[tmp_path / "banners_gdu", tmp_path / "banners_para_leer"],
        lecturas=json.loads((tmp_path / "lecturas.json").read_text(encoding="utf-8")) if (tmp_path / "lecturas.json").exists() else {},
        secciones=json.loads((tmp_path / "secciones.json").read_text(encoding="utf-8")) if (tmp_path / "secciones.json").exists() else {},
        **kw)
    return r, ruta


def textos(ruta: Path) -> list[str]:
    """El texto de cada lámina (sin las notas): un « | » entre forma y forma y los saltos de línea como
    espacios (recortar parte las líneas donde había un espacio)."""
    out = []
    for s in Presentation(str(ruta)).slides:
        partes = []
        for forma in s.shapes:
            if forma.has_text_frame:
                partes.append(" ".join(p.text.replace("\v", " ").replace("\n", " ") for p in forma.text_frame.paragraphs))
        out.append(" | ".join(x for x in partes if x))
    return out


def campana(laminas: list[str], texto: str) -> str:
    """La lámina de la campaña que dice `texto` (no la del resumen ni la del índice de su parte)."""
    return next(x for x in laminas if "Qué tan fuerte" in x and texto in x)


# ── La presentación ───────────────────────────────────────────────────────────

def test_arma_la_presentacion_de_gdu_con_las_filas_del_excel(tmp_path):
    r, ruta = armar(tmp_path)
    assert r["filas"] == 16  # las de Disco, Devoto y Géant; Ta-Ta y El Dorado no
    # El banner de las tres cadenas, las bases de las tres y las canastas de Disco y Devoto: una lámina cada una.
    assert r["campanas"] == 11 and r["con_banner"] == 7 and r["sin_banner"] == 4
    laminas = textos(ruta)
    assert r["laminas"] == len(laminas) == 2 + 5 + 11  # tapa, resumen, 5 partes (las tres, Disco y Devoto, y cada una)
    assert "Campañas de GDU · lunes 21/12/2026" in laminas[0]
    assert "11 campañas, 7 con banner · 3 arrancaron hoy" in laminas[0]
    todo = " ".join(laminas)
    assert "Ta-Ta" not in todo and "El Dorado" not in todo and "BROU" not in todo
    # El resumen: cuántas por cadena, las que arrancaron, las más fuertes y las que terminan esta semana.
    resumen = laminas[1]
    for texto in ("Resumen del día", "«Nueva» es contra la corrida del viernes 18/12/2026", "Arrancaron hoy",
                  "Las más fuertes", "Terminan esta semana", "Termina hoy", "Termina mañana", "En las tres",
                  "Juguetes: 30% de descuento"):
        assert texto in resumen, texto
    # Primero la parte de las tres cadenas, con su índice; la más fuerte primero.
    assert "Disco, Devoto y Géant" in laminas[2] and "La misma campaña en las tres cadenas" in laminas[2]
    assert laminas[2].index("Juguetes: 30%") < laminas[2].index("Lunes de diciembre")
    juguetes = laminas[3]
    assert juguetes == campana(laminas, "Juguetes: 30% de descuento los martes con Santander")
    for texto in ("| Disco | Devoto | Géant | Nueva | Banner | Hasta el 29/12",
                  "Juguetes: 30% de descuento los martes con Santander", "15/12 – 29/12", "Martes", "Santander",
                  "Banco o medio de pago", "Disco: Carrusel principal, lugar 1 de 8",
                  "Devoto: Carrusel principal, lugar 2 de 9 y banner de portada 3",
                  "Géant: Carrusel principal, lugar 1 de 12", "Juguetes (Juguetería) · según sus productos",
                  "Fuerte", "carrusel principal, lugar 1", "Productos en Disco (", "de 48)",
                  "$ 1.990", "$ 2.490", "-20%", "Ir a la promo en Disco", "disco.com.uy/productos/landing/GR_COL_1"):
        assert texto in juguetes, texto
    # Las bases de las tres, sin imagen: el recuadro, la cifra y el link a las bases.
    lunes = campana(laminas, "Lunes de diciembre")
    assert "| Disco | Devoto | Géant |" in lunes and "Sin imagen" in lunes and "20%" in lunes
    assert "Ver la página en Disco" in lunes and "No está en la portada: sale de bases y condiciones" in lunes


def test_la_misma_tarjeta_que_mi_competencia(tmp_path):
    """La lámina dice lo de la tarjeta de la plataforma (mi_competencia.armar con el perfil vacío): la
    sección corregida por Valentina manda, y la pauta lleva su anunciante en el tipo."""
    r, ruta = armar(tmp_path)
    laminas = textos(ruta)
    tele = campana(laminas, "12 cuotas sin recargo en televisores")
    assert "Electro y Tecnología · la leyó Valentina en el banner" in tele
    assert "U$S 549" in tele and "U$S 649" in tele
    coca = campana(laminas, "Coca-Cola: 2,25 L a $129")
    assert "Pauta de una marca: Coca-Cola" in coca and "Termina mañana" in coca and "Refrescos (Bebidas)" in coca
    assert "| Disco | Nueva |" in coca and "Devoto" not in coca


def test_una_campana_sin_imagen_o_con_la_imagen_rota_sale_igual(tmp_path):
    datos = dia_inventado(tmp_path)
    (tmp_path / "banners_gdu" / f"{H_COCA}.jpg").write_bytes(b"esto no es una imagen")
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    for lamina in (campana(laminas, "Coca-Cola: 2,25 L a $129"), campana(laminas, "Mercado de carnes")):
        assert "Sin imagen" in lamina and "Ir a la promo en" in lamina
    assert r["sin_banner"] == 5  # bases, distintivo, catálogo, carnes (sin archivo) y la Coca-Cola rota
    distintivo = campana(laminas, "Precio Insuperable")
    assert "Sin imagen" in distintivo and "No está en la portada" in distintivo


def test_los_textos_largos_se_cortan_y_entran(tmp_path):
    r, ruta = armar(tmp_path)
    largo = campana(textos(ruta), "Black Friday extendido")
    # El título es lo de antes de los dos puntos; lo demás va en «Detalle», cortado con «…» donde no entra
    # (el texto entero queda en las notas de la lámina).
    assert "| Black Friday extendido |" in largo and "Detalle" in largo
    assert "hasta 50% de descuento en electrodomésticos" in largo
    assert "…" in largo and "48 horas hábiles" not in largo
    notas = next(s.notes_slide.notes_text_frame.text for s in Presentation(str(ruta)).slides
                 if s.has_notes_slide and "Black Friday" in s.notes_slide.notes_text_frame.text)
    assert "48 horas hábiles" in notas
    assert pg.detalle_de("[Banner] Coca-Cola 2x1") == ""
    assert pg.detalle_de("Promo de verano: " + "letra chica " * 30).startswith("letra chica")
    texto, n = pg.recortar("palabra " * 80, 3.0, 12, 2)
    assert n == 2 and texto.endswith("…") and texto.count("\n") == 1
    assert all(pg.ancho_pt(linea, 12) <= 3.0 * 72 for linea in texto.split("\n"))
    assert pg.recortar("Corto", 3.0, 12, 2) == ("Corto", 1)
    # Nunca una palabra sola en la última línea.
    assert pg.lineas("Fuerte · carrusel principal, lugar 2, hasta 50%", 3.0, 12) == [
        "Fuerte · carrusel principal, lugar 2,", "hasta 50%"]
    # Una palabra más larga que la línea (un link) se parte.
    texto, n = pg.recortar("disco.com.uy/" + "x" * 200, 2.0, 10, 1)
    assert n == 1 and texto.endswith("…")


def test_solo_entran_las_cadenas_de_gdu():
    assert pg.GDU == tuple(cd.GDU)  # las mismas que la corrida de campañas
    assert [pg.cadena_gdu(x) for x in ("Disco", "Devoto", "Géant", "Geant", "GÉANT")] == \
        ["Disco", "Devoto", "Géant", "Géant", "Géant"]
    assert [pg.cadena_gdu(x) for x in ("Ta-Ta", "El Dorado", "Geant Maldonado", "Disco Express", "", None)] == [None] * 6
    datos = {"fecha": LUNES, "promos": [{"cadena": "Ta-Ta", "clave": "t"}, {"cadena": "Geant", "clave": "g"},
                                        {"cadena": "Disco"}]}
    assert [f["cadena"] for f in pg.filas_de_gdu(datos)] == ["Géant"]  # sin clave no hay tarjeta


def test_sin_campanas_de_gdu_no_hay_presentacion(tmp_path):
    datos = {"fecha": LUNES, "promos": [{"cadena": "Ta-Ta", "clave": "t", "promo": "x"}], "cadenas": {}}
    assert pg.presentacion_desde_datos(datos, tmp_path / "x.pptx") is None
    assert not (tmp_path / "x.pptx").exists()


def test_una_cadena_que_no_se_pudo_leer_lo_dice_el_resumen(tmp_path):
    datos = dia_inventado(tmp_path)
    datos["cadenas"]["Devoto"].update(estado=cd.NO_SE_PUDO, detalle="su sitio no contestó")
    datos["comparado_con"] = None  # y sin comparar: no hay «Nueva» ni «Arrancaron hoy»
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    assert "No se pudo leer hoy: Devoto (su sitio no contestó)" in laminas[1]
    assert "sin corrida anterior para comparar" in laminas[1]
    assert all("Nueva" not in x for x in laminas[2:])
    assert "arrancaron hoy" not in laminas[0]


# ── Las imágenes y el peso ────────────────────────────────────────────────────

def _imagenes_del_archivo(ruta: Path) -> list[str]:
    with zipfile.ZipFile(ruta) as z:
        return [n for n in z.namelist() if n.startswith("ppt/media/")]


def test_las_imagenes_van_en_jpeg_sin_deformar_y_una_vez_cada_una(tmp_path):
    r, ruta = armar(tmp_path)
    medios = _imagenes_del_archivo(ruta)
    assert medios and all(n.endswith((".jpg", ".jpeg")) for n in medios)  # el PNG transparente también
    assert len(medios) == 7  # 7 banners distintos con imagen (el de las tres cadenas va una sola vez)
    prs = Presentation(str(ruta))
    for s in prs.slides:
        for forma in s.shapes:
            if forma.shape_type == 13:  # una imagen: la proporción de la lámina es la del archivo
                ancho, alto = forma.image.size
                assert abs(forma.width / forma.height - ancho / alto) < 0.01


def test_con_60_campanas_pesa_menos_de_15_mb(tmp_path):
    azar = random.Random(7)
    promos = []
    for i in range(60):
        h = f"{i:040x}"
        im = Image.new("RGB", (1280, 267), (azar.randrange(256), azar.randrange(256), azar.randrange(256)))
        d = ImageDraw.Draw(im)
        for _ in range(40):  # manchas de colores: más difícil de comprimir que un banner de verdad
            x, y = azar.randrange(1280), azar.randrange(267)
            d.ellipse([x, y, x + azar.randrange(20, 200), y + azar.randrange(20, 120)],
                      fill=(azar.randrange(256), azar.randrange(256), azar.randrange(256)))
        (tmp_path / "banners_gdu").mkdir(exist_ok=True)
        im.save(tmp_path / "banners_gdu" / f"{h}.jpg", "JPEG", quality=80)
        promos.append(_fila(pg.GDU[i % 3], f"c{i}", f"[Banner] Campaña número {i}", imagen_hash=h,
                            posicion=f"Banner de portada {i + 1}", orden=100 + i))
    datos = {"fecha": LUNES, "comparado_con": VIERNES, "promos": promos, "nuevas_hoy": [], "cadenas": {}}
    r, ruta = armar(tmp_path, datos)
    assert r["campanas"] == 60 and r["con_banner"] == 60
    assert ruta.stat().st_size < TOPE_DE_LA_PRUEBA * 1e6 and r["mb"] < TOPE_DE_LA_PRUEBA
    # Si se pasa del tope, se rehace con las imágenes más chicas; si igual no entra, no deja archivo.
    chico = r["mb"] * 0.8
    r2, ruta2 = armar(tmp_path, datos, tope_mb=chico)
    assert r2["mb"] <= chico and r2["imagenes"] != r["imagenes"]
    with pytest.raises(pg.ErrorDePresentacion):
        armar(tmp_path, datos, tope_mb=0.05)
    assert not ruta2.exists()


def test_bajar_de_la_cadena_solo_de_gdu_con_poco_plazo_y_sin_insistir(tmp_path):
    pedidos = []

    class _R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def abrir(req, timeout=None):
        pedidos.append((req.full_url, timeout))
        if "rota" in req.full_url:
            raise urllib.error.URLError("no")
        buf = io.BytesIO()
        Image.new("RGB", (100, 20), "red").save(buf, "PNG")
        return _R(buf.getvalue())

    filas = [{"imagen_hash": "a" * 40, "imagen": "https://admincms.blob.core.windows.net/x/a.webp"},
             {"imagen_hash": "b" * 40, "imagen": "https://otro.sitio.test/b.jpg"},          # otro host: no
             {"imagen_hash": "c" * 40, "imagen": "http://admincms.blob.core.windows.net/c"},  # sin https: no
             {"imagen_hash": "d" * 40, "imagen": "https://admincms.blob.core.windows.net/d.png"}]
    out = pg.bajar_de_la_cadena(filas, tmp_path, {"d" * 40: tmp_path / "ya.jpg"}, abrir=abrir)
    assert list(out) == ["a" * 40] and out["a" * 40].read_bytes()[:4] == b"\x89PNG"
    assert pedidos == [("https://admincms.blob.core.windows.net/x/a.webp", 15)]
    # Tres que fallan seguidas: no insiste con las demás.
    rotas = [{"imagen_hash": f"{i}" * 40, "imagen": f"https://admincms.blob.core.windows.net/rota{i}"} for i in range(1, 6)]
    pedidos.clear()
    assert pg.bajar_de_la_cadena(rotas, tmp_path, {}, abrir=abrir) == {}
    assert len(pedidos) == 3


# ── Solo los lunes ────────────────────────────────────────────────────────────

def test_solo_los_lunes_por_la_fecha_del_dia(tmp_path, capsys):
    dia_inventado(tmp_path, fecha="2026-12-22")  # martes
    martes = tmp_path / "campanas_2026-12-22.json"
    assert pg.main(["--dia", str(martes), "--sin-red"]) == 0
    assert "Hoy no es lunes: sin presentación" in capsys.readouterr().out
    assert not list(tmp_path.glob("*.pptx"))
    assert pg.main(["--dia", str(martes), "--sin-red", "--forzar"]) == 0  # para probar a mano
    assert (tmp_path / "campanas_gdu_2026-12-22.pptx").is_file()


def test_el_lunes_la_deja_al_lado_del_dia_con_lo_que_hay_en_la_carpeta(tmp_path, capsys):
    dia_inventado(tmp_path)
    assert pg.es_lunes(LUNES) and not pg.es_lunes(VIERNES)
    assert pg.main(["--dia", str(tmp_path / f"campanas_{LUNES}.json"), "--sin-red"]) == 0
    salida = capsys.readouterr().out
    assert salida.startswith("=== Presentación de GDU: 11 campañas (7 con banner, 16 filas del Excel) en 18 láminas")
    ruta = tmp_path / f"campanas_gdu_{LUNES}.pptx"
    assert ruta.is_file() and not list(tmp_path.glob(".*armando"))
    assert "Electro y Tecnología" in " ".join(textos(ruta))  # leyó lecturas.json de la carpeta


def test_si_falla_lo_dice_sale_con_1_y_no_deja_archivo(tmp_path, capsys, monkeypatch):
    dia_inventado(tmp_path)
    ruta = tmp_path / f"campanas_gdu_{LUNES}.pptx"
    ruta.write_bytes(b"una vieja")

    def rompe(*a, **k):
        raise RuntimeError("algo raro")
    monkeypatch.setattr(pg, "tarjetas_de_gdu", rompe)
    assert pg.main(["--dia", str(tmp_path / f"campanas_{LUNES}.json"), "--sin-red"]) == 1
    assert capsys.readouterr().out.startswith("!!! No se pudo armar la presentación de GDU: RuntimeError")
    assert not ruta.exists()
    (tmp_path / "roto.json").write_text("{", encoding="utf-8")
    assert pg.main(["--dia", str(tmp_path / "roto.json")]) == 1


# ── Como lo escribe la plataforma ─────────────────────────────────────────────

def test_como_lo_escribe_mi_competencia():
    assert pg.titulo_de("[Banner] Coca-Cola 2x1") == ("Coca-Cola 2x1", "Banner", True)
    assert pg.titulo_de("BASES Y CONDICIONES DEL SORTEO")[0] == "Bases y condiciones del sorteo"
    titulo, _, completo = pg.titulo_de("Promo de verano: " + "letra chica " * 30)
    assert titulo == "Promo de verano" and not completo
    assert pg.cifra_de("Lunes 15% y 20% con Hipermás") == "20%"
    assert pg.cifra_de("3x2 en vinos") == "3x2" and pg.cifra_de("Gran sorteo") == "Sorteo"
    assert pg.cifra_de("Canastas desde $990") == "$ 990" and pg.cifra_de("Sin cifras") is None
    assert pg.donde_dicho("Carrusel principal 1/8; Banner de portada 3") == \
        "Carrusel principal, lugar 1 de 8 · Banner de portada 3"
    assert pg.seccion_dicha("Almacén > Copetín") == "Copetín (Almacén)" and pg.seccion_dicha("Bebidas") == "Bebidas"
    assert pg.precio_dicho("$", 1299) == "$ 1.299" and pg.precio_dicho("U$S", 12.5) == "U$S 12,50"
    assert pg.precio_dicho("$", None) == "" and pg.descuento_dicho(75, 100) == "-25%" and pg.descuento_dicho(100, 90) == ""
    assert pg.hasta_dicho("2026-12-21", LUNES) == ("Termina hoy", True)
    assert pg.hasta_dicho("2026-12-22", LUNES) == ("Termina mañana", True)
    assert pg.hasta_dicho("2027-01-06", LUNES) == ("Hasta el 06/01", False)
    assert pg.hasta_dicho(None, LUNES) == (None, False)
    assert pg.fecha_dicha(LUNES) == "lunes 21/12/2026"
    assert pg.titulo_de("[Banner] mujer (lleva a: Novedades Verano)")[0] == "Mujer (lleva a: Novedades Verano)"
    # En la misma cadena, «y»; el « · » queda para separar una cadena de otra.
    assert pg.donde_dicho("Carrusel principal 2/9; Banner de portada 3", junto=True) == \
        "Carrusel principal, lugar 2 de 9 y banner de portada 3"
    # Lo que está a más de medio año va con el año (si no, un catálogo de un año dice «01/06 – 01/06»).
    assert pg.vigencia_dicha({"desde": "2026-12-07", "hasta": "2027-01-06"}, LUNES) == "07/12 – 06/01"
    assert pg.vigencia_dicha({"desde": "2026-06-01", "hasta": "2027-06-01"}, LUNES) == "01/06/2026 – 01/06/2027"
    assert pg.vigencia_dicha({"vigencia": "No indicada"}, LUNES) == "No indicada"


def test_lo_que_esta_en_dos_cadenas_va_en_una_sola_parte():
    """A lo sumo cinco partes (las tres, en dos, Disco, Devoto y Géant): una parte por cada par serían
    láminas de índice con una o dos campañas."""
    def camp(cadenas, puntos, titulo):
        return {"cadenas": cadenas, "puntos": puntos, "nueva": False, "orden": 1, "titulo": titulo}
    campanas = [camp(["Géant"], 1, "g"), camp(["Disco", "Devoto"], 1, "dd"), camp(["Devoto", "Géant"], 3, "dg"),
                camp(["Disco", "Devoto", "Géant"], 0, "tres"), camp(["Disco"], 0, "d1"), camp(["Disco"], 5, "d2")]
    partes = pg.partes_de_la_presentacion(campanas)
    assert [p["nombre"] for p in partes] == ["Disco, Devoto y Géant", "En dos cadenas", "Disco", "Géant"]
    assert [c["titulo"] for c in partes[1]["lista"]] == ["dg", "dd"]  # la más fuerte primero
    assert [c["titulo"] for c in partes[2]["lista"]] == ["d2", "d1"]
    assert partes[1]["con_cadenas"] and not partes[2]["con_cadenas"]
    assert partes[1]["cadenas"] == ("Disco", "Devoto", "Géant")


def test_los_colores_son_los_de_la_marca_de_tienda():
    marcas = json.loads((Path(__file__).resolve().parents[1] / "app" / "data" / "marcas.json").read_text(encoding="utf-8"))
    colores = {c["nombre"]: c["hex"].lstrip("#").upper() for c in marcas["marcas"]["tienda_inglesa"]["colores"]}
    assert (pg.AZUL, pg.ROJO) == (colores["Azul Tienda Inglesa"], colores["Rojo Tienda Inglesa"])


# ── Lo que baja de la plataforma para armarla ─────────────────────────────────

def test_la_plataforma_baja_las_secciones_y_todos_los_banners_de_gdu(tmp_path):
    from test_campanas_plataforma import _cliente

    datos = dia_inventado(tmp_path)
    (tmp_path / "banners_para_leer").mkdir()
    (tmp_path / "banners_para_leer" / f"{H_VINO}.jpg").write_bytes(b"ya estaba")
    for h in (H_TRES, H_COCA, H_VINO):
        (tmp_path / "banners_gdu" / f"{h}.jpg").unlink()
    p, falsa = _cliente({
        ("GET", f"/campanas/secciones?fecha={LUNES}"): {"d1": {"secciones": ["Juguetería"]}},
        ("GET", f"/campanas/banners/{H_TRES}"): b"tres", ("GET", f"/campanas/banners/{H_COCA}"): b"coca"})
    r = p.para_la_presentacion(LUNES, tmp_path / f"campanas_{LUNES}.json", tmp_path)
    assert r["secciones"] is True and r["banners_bajados"] == 2 and r["no_guardados"] == 1  # el de carnes no está
    assert json.loads((tmp_path / "secciones.json").read_text(encoding="utf-8")) == {"d1": {"secciones": ["Juguetería"]}}
    assert (tmp_path / "banners_gdu" / f"{H_TRES}.jpg").read_bytes() == b"tres"
    pedidos = [x[1] for x in falsa.pedidos]
    assert f"/campanas/banners/{H_TATA}" not in pedidos  # Ta-Ta no va
    assert f"/campanas/banners/{H_VINO}" not in pedidos  # ya estaba en banners_para_leer
    assert f"/campanas/banners/{H_TELE}" not in pedidos  # ya estaba en banners_gdu
    assert f"/campanas/banners/{H_TEXTIL}" not in pedidos  # lo completado desde la nube trae su archivo
    assert len(datos["promos"]) == 18


def test_si_la_plataforma_no_contesta_no_insiste(tmp_path):
    from test_campanas_plataforma import _cliente

    dia_inventado(tmp_path)
    for h in (H_TRES, H_COCA, H_VINO, H_TELE, H_CANASTA, H_LARGO):
        (tmp_path / "banners_gdu" / f"{h}.jpg").unlink()
    caida = urllib.error.URLError("caída")
    rutas = {("GET", f"/campanas/banners/{h}"): caida for h in (H_TRES, H_COCA, H_VINO, H_TELE, H_CANASTA, H_LARGO)}
    p, falsa = _cliente(rutas)
    r = p.para_la_presentacion(LUNES, tmp_path / f"campanas_{LUNES}.json", tmp_path)
    assert r["banners_bajados"] == 0 and r["secciones"] is False
    banners = [x for x in falsa.pedidos if x[1].startswith("/campanas/banners/")]
    assert len(banners) == 3  # tres seguidas que fallan y no pide más
    assert pc.main(["presentacion", "--fecha", LUNES, "--dia", str(tmp_path / f"campanas_{LUNES}.json"),
                    "--destino", str(tmp_path)], plataforma=p) == 0


# ── La skill ──────────────────────────────────────────────────────────────────

def test_la_skill_arma_la_presentacion_los_lunes_y_manda_el_link_de_mi_competencia():
    raiz = Path(__file__).resolve().parents[2]
    skill = (raiz / ".claude" / "skills" / "campanas-competencia" / "SKILL.md").read_text(encoding="utf-8")
    antes_de_los_dominios = skill.split("## Los dominios de la nube", 1)[0]
    assert "presentacion_gdu.py" in antes_de_los_dominios
    assert "$S/venv/bin/python $D/presentacion_gdu.py" in skill
    assert "campanas_gdu_$F.pptx" in skill and '"${ADJ[@]}"' in skill
    assert "https://core-tienda.vercel.app/mi-competencia" in skill
    assert "marketing-tienda.vercel.app" not in skill
    # El paso nuevo no quedó adentro del bloque de ejemplo de los aprendizajes.
    bloques = antes_de_los_dominios.split("```")
    assert not any("presentacion_gdu.py" in b for b in bloques[1::2] if b.startswith("markdown"))
    sh = (CAMPANAS / "campanas_del_dia.sh").read_text(encoding="utf-8")
    assert "python-pptx" in sh and " presentacion " in sh
