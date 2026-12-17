"""La presentación de los lunes con las campañas de GDU (scripts/campanas/presentacion_gdu.py; Ivan,
15/12/2026: «una PPT en la que se ponen los pantallazos de todas las acciones… así tal cual como vos lo
armás en la plataforma… que solo lo mande los lunes»). Sin red: un día inventado, con banners dibujados
con PIL. Lo que se cuida:

- salen solo Disco, Devoto y Géant, de las mismas filas del Excel, y la misma campaña va en una sola
  lámina aunque cada cadena suba su propio recorte o esté en un banner y en unas bases (los casos del
  15/12), sin juntar cosas distintas;
- cuántas láminas, los textos de la tapa, del resumen y de cada campaña (lo de la tarjeta de Mi
  competencia: vigencia, tipo, dónde está en cada cadena, sección, fuerza, productos con su precio y
  el link);
- para proyectar: la letra grande (datos en 18 pt), un solo criterio para «se destaca», la semana
  (lo que arrancó y terminó contra el lunes anterior), los índices que siguen en otra lámina;
- una campaña sin imagen (o con la imagen rota) sale igual, con la tarjeta grande y la cifra de la
  oferta (nunca un mínimo de compra);
- los textos largos se cortan con «…»; los caracteres que no van en un XML se sacan; las imágenes van
  en JPEG y el archivo pesa poco (con 60 campañas, menos de 15 MB);
- solo los lunes (por la fecha del día), y lo que baja de la plataforma y de la cadena para armarla.
"""
import datetime as dt
import http.client
import io
import json
import random
import shutil
import subprocess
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
SKILL = Path(__file__).resolve().parents[2] / ".claude" / "skills" / "campanas-competencia" / "SKILL.md"
PULGADA = 914400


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


def _cadenas_ok(*cadenas):
    return {c: {"filas": 1, "nuevas": 0, "estado": "ok", "detalle": "", "sitio": cd.SITIO[c], "camino": "plataforma"}
            for c in cadenas}


TRES = dict(dias="Martes", medio_condicion="Santander", tipo="Banco o medio de pago", desde="2026-12-15",
            hasta="2026-12-29", imagen_hash=H_TRES, productos_total=48,
            promo="[Banner] Juguetes: 30% de descuento los martes con Santander")
BASE_LUNES = dict(dias="Lunes", medio_condicion="Santander / HiperMás", tipo="Banco o medio de pago",
                  desde="2026-12-01", hasta="2026-12-31", origen="Bases y condiciones")
TEXTO_LUNES = ("Lunes de diciembre: 15% de descuento con tarjetas de crédito Santander y 20% de descuento con "
               "tarjetas de crédito Hipermás.")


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
    tres = {**TRES, "productos": juguetes}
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
        _fila("Disco", "d2", TEXTO_LUNES, fuente="https://www.disco.com.uy/bases-de-promociones", **BASE_LUNES),
        _fila("Devoto", "v2", TEXTO_LUNES, fuente="https://www.devoto.com.uy/bases-de-promociones", **BASE_LUNES),
        _fila("Géant", "g2", TEXTO_LUNES, fuente="https://www.geant.com.uy/bases-de-promociones", **BASE_LUNES),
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


def semana_inventada(carpeta: Path) -> None:
    """El historial de la semana (carpeta/historial, como lo baja plataforma_campanas.py): el lunes anterior
    (14/12), el miércoles y el viernes. Hace una semana ya estaban los juguetes en Géant, las bases de los
    lunes, el vino, la tele, el distintivo y el catálogo; las canastas aparecieron el miércoles y la
    Coca-Cola el viernes. «Black Week» (Disco y Devoto) se vio hasta el miércoles y «Cyber Lunes» (Géant)
    solo el 14/12: terminaron en la semana."""
    hoy = {f["clave"]: f for f in dia_inventado(carpeta / "_hoy")["promos"]}
    shutil.rmtree(carpeta / "_hoy")
    black = [_fila("Disco", "bw-d", "[Banner] Black Week: hasta 40% en tecnología", imagen_hash="c1" * 20,
                   posicion="Carrusel principal 1/8", orden=1),
             _fila("Devoto", "bw-v", "[Banner] Black Week: hasta 40% en tecnología", imagen_hash="c1" * 20,
                   posicion="Carrusel principal 1/9", orden=1)]
    cyber = [_fila("Géant", "cl-g", "[Banner] Cyber Lunes en Géant", imagen_hash="c2" * 20,
                   posicion="Carrusel principal 2/12", orden=2)]
    dias = {"2026-12-14": ["g1", "d2", "v2", "g2", "v3", "g3", "g8", "g9", "t1"], "2026-12-16": ["g1", "d1", "d5", "v5"],
            "2026-12-18": ["g1", "d1", "v1", "d3", "d5", "v5"]}
    extra = {"2026-12-14": black + cyber, "2026-12-16": black, "2026-12-18": []}
    (carpeta / "historial").mkdir(exist_ok=True)
    for fecha, claves in dias.items():
        d = {"fecha": fecha, "promos": [hoy[k] for k in claves] + extra[fecha],
             "cadenas": _cadenas_ok("Disco", "Devoto", "Géant", "Ta-Ta")}
        (carpeta / "historial" / f"{fecha}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def armar(tmp_path, datos=None, **kw):
    datos = datos or dia_inventado(tmp_path)
    ruta = tmp_path / f"campanas_gdu_{datos['fecha']}.pptx"
    r = pg.presentacion_desde_datos(
        datos, ruta, banners=[tmp_path / "banners_gdu", tmp_path / "banners_para_leer"],
        lecturas=json.loads((tmp_path / "lecturas.json").read_text(encoding="utf-8")) if (tmp_path / "lecturas.json").exists() else {},
        secciones=json.loads((tmp_path / "secciones.json").read_text(encoding="utf-8")) if (tmp_path / "secciones.json").exists() else {},
        historial=pg.leer_historial(tmp_path / "historial"), **kw)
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


def lamina_de(ruta: Path, texto: str):
    """La lámina (de python-pptx) de la campaña que dice `texto`."""
    for s in Presentation(str(ruta)).slides:
        todo = " ".join(f.text_frame.text for f in s.shapes if f.has_text_frame)
        if "Qué tan fuerte" in todo and texto in todo.replace("\v", " ").replace("\n", " "):
            return s
    raise AssertionError(texto)


def corridas(s) -> list[tuple[str, float, bool]]:
    """(texto, tamaño en pt, negrita) de cada pedazo de texto de la lámina."""
    out = []
    for f in s.shapes:
        if f.has_text_frame:
            for p in f.text_frame.paragraphs:
                for r in p.runs:
                    if r.text.strip():
                        out.append((r.text, r.font.size.pt, bool(r.font.bold)))
    return out


def notas(ruta: Path) -> list[str]:
    return [s.notes_slide.notes_text_frame.text if s.has_notes_slide else "" for s in Presentation(str(ruta)).slides]


# ── La presentación ───────────────────────────────────────────────────────────

def test_arma_la_presentacion_de_gdu_con_las_filas_del_excel(tmp_path):
    r, ruta = armar(tmp_path)
    assert r["filas"] == 16  # las de Disco, Devoto y Géant; Ta-Ta y El Dorado no
    # El banner de las tres cadenas, las bases de las tres y las canastas de Disco y Devoto: una lámina cada una.
    assert r["campanas"] == 11 and r["con_banner"] == 7 and r["sin_banner"] == 4
    laminas = textos(ruta)
    # Tapa, resumen de la semana, lo que más se destaca y 5 partes (las tres, Disco y Devoto, y cada una):
    # solo Géant (4 campañas) lleva índice; las de una o dos van directo a sus láminas.
    assert r["laminas"] == len(laminas) == 3 + 1 + 11
    assert "Campañas de GDU · lunes 21/12/2026" in laminas[0]
    # Sin el historial de la semana, contra la corrida anterior: los juguetes ya estaban en Géant el viernes,
    # pero en Disco y Devoto son nuevos (la corrida los puso en nuevas_hoy): también arrancaron.
    assert "11 campañas, 7 con banner · 3 nuevas desde el viernes 18/12" in laminas[0]
    todo = " ".join(laminas)
    assert "Ta-Ta" not in todo and "El Dorado" not in todo and "BROU" not in todo
    resumen, destaca = laminas[1], laminas[2]
    for texto in ("Resumen de la semana", "Sin el historial de la semana", "corrida del viernes 18/12/2026",
                  "Nuevas desde el viernes 18/12", "Coca-Cola: 2,25 L a $129", "Terminaron en la semana",
                  "no se sabe qué terminó", "En las tres | 2"):
        assert texto in resumen, texto
    for texto in ("Lo que más se destaca", "Las que más se destacan", "Terminan esta semana", "Termina hoy",
                  "Termina mañana", "Juguetes: 30% de descuento"):
        assert texto in destaca, texto
    # Primero la parte de las tres cadenas (dos campañas: sin índice, la cabecera dice de qué parte son); la
    # más fuerte primero. Al lado de «Nueva en Disco y Devoto», la fecha y el botón no entra: no va cortada
    # (las tres pastillas ya lo dicen).
    assert "Juguetes: 30%" in laminas[3] and "La misma campaña en…" not in laminas[3] and "En las…" not in laminas[3]
    assert "Lunes de diciembre" in laminas[4] and "La misma campaña en las tres cadenas" in laminas[4]
    assert not any("Solo en Géant | 4 campañas" in x for x in laminas[:5])
    juguetes = laminas[3]
    assert juguetes == campana(laminas, "Juguetes: 30% de descuento los martes con Santander")
    for texto in ("| Disco | Devoto | Géant | Nueva en Disco y Devoto | Ir a la promo en Disco  › | Hasta el 29/12 |",
                  "Juguetes: 30% de descuento los martes con Santander", "15/12 – 29/12", "Martes · con Santander",
                  "Banco o medio de pago", "Disco: Carrusel principal, lugar 1 de 8",
                  "Devoto: Carrusel principal, lugar 2 de 9 y banner de portada 3",
                  "Géant: Carrusel principal, lugar 1 de 12", "Sección | Juguetes (Juguetería)",
                  "Fuerte", "carrusel principal, lugar 1", "Productos en Disco (", "de 48)",
                  "$ 1.990", "$ 2.490", "-20%", "Ir a la promo en Disco"):
        assert texto in juguetes, texto
    # En Géant ya estaba: no es «Nueva» a secas; se sumaron Disco y Devoto y la insignia lo dice.
    assert "| Nueva |" not in juguetes and "Nueva en Disco y Devoto" in juguetes
    # El botón lleva a la promo (el link entero, en las notas).
    s = lamina_de(ruta, "Juguetes: 30% de descuento los martes")
    assert "https://www.disco.com.uy/productos/landing/GR_COL_1" in [
        f.click_action.hyperlink.address for f in s.shapes if f.click_action.hyperlink.address]
    # Las bases de las tres, sin imagen: la tarjeta, la cifra y el botón a las bases.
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
    # Sin imagen, con productos: van igual, a la derecha.
    assert "Refresco Coca-Cola Sabor Original 2,25 L" in campana(laminas, "Coca-Cola: 2,25 L a $129")


def test_sin_imagen_la_tarjeta_ocupa_la_lamina(tmp_path):
    """Las láminas sin imagen no quedan a media lámina: la tarjeta va de arriba hasta el botón y la cifra
    es grande."""
    r, ruta = armar(tmp_path)
    s = lamina_de(ruta, "Lunes de diciembre")
    tarjetas = [f for f in s.shapes if f.shape_type == 1 and f.height / PULGADA >= 4.5 and f.width / PULGADA >= 5.5]
    assert tarjetas, "la tarjeta «Sin imagen» tendría que ir de arriba hasta el botón"
    assert max(t for x, t, _ in corridas(s) if x == "20%") >= 80


def test_los_textos_largos_se_cortan_y_entran(tmp_path):
    r, ruta = armar(tmp_path)
    largo = campana(textos(ruta), "Black Friday extendido")
    # El título es lo de antes de los dos puntos; lo demás va en «Detalle», cortado con «…» donde no entra
    # (el texto entero queda en las notas de la lámina).
    assert "| Black Friday extendido |" in largo and "Detalle" in largo
    assert "hasta 50% de descuento en electrodomésticos" in largo
    assert "…" in largo and "48 horas hábiles" not in largo
    assert any("48 horas hábiles" in n for n in notas(ruta))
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


def test_si_el_titulo_se_corta_por_largo_el_detalle_no_lo_repite():
    """Sin dos puntos donde cortar, el título se corta por largo y el detalle sigue desde ahí (con «…»), sin
    repetir lo que ya dice el título."""
    texto = ("Promoción de retiro en sucursal válida solo para retiro en Géant Parque Roosevelt y Nuevocentro "
             "con compras web realizadas entre el lunes y el viernes de cada semana del mes de diciembre con "
             "cualquier medio de pago habilitado en el sitio")
    titulo, _, completo = pg.titulo_de(texto)
    detalle = pg.detalle_de(texto)
    assert not completo and titulo.endswith("…") and detalle.startswith("…")
    assert titulo[:30] not in detalle
    assert f"{titulo[:-1]} {detalle[1:]}" == texto  # entre los dos, el texto entero, una sola vez


def test_en_la_lamina_el_detalle_sigue_donde_se_corto_el_titulo(tmp_path):
    """Un título de más de 140 caracteres sin dos puntos: la lámina muestra lo que entra (unos 100) y el
    Detalle sigue desde ahí; antes arrancaba en el carácter 140 y lo del medio no aparecía en la lámina."""
    texto = ("Promoción de retiro en sucursal válida solo para retiro en Géant Parque Roosevelt y Nuevocentro "
             "con compras web realizadas entre el lunes y el viernes de cada semana del mes de diciembre con "
             "cualquier medio de pago habilitado en el sitio")
    datos = {"fecha": LUNES, "comparado_con": None, "cadenas": _cadenas_ok("Géant"),
             "promos": [_fila("Géant", "r", texto, origen="Bases y condiciones", tipo="Campaña de la cadena",
                              fuente="https://www.geant.com.uy/bases-de-promociones")]}
    r, ruta = armar(tmp_path, datos)
    s = lamina_de(ruta, "Promoción de retiro")

    def plano(f):
        return " ".join(f.text_frame.text.replace("\v", " ").replace("\n", " ").split())
    formas = [f for f in s.shapes if f.has_text_frame and f.text_frame.text.strip()]
    titulo = next(plano(f) for f in formas if any(r.font.size and r.font.size.pt == pg.TAM_TITULO
                                                  for p in f.text_frame.paragraphs for r in p.runs))
    k = next(i for i, f in enumerate(formas) if plano(f) == "Detalle")
    detalle = plano(formas[k + 1])
    assert titulo.endswith("…") and detalle.startswith("…")
    junto = f"{titulo[:-1].rstrip()} {detalle[1:].rstrip('…').rstrip()}"
    assert texto.startswith(junto) and len(junto) > pg.LARGO_TITULO  # sin saltear nada
    # recortar_y_resto: lo que se ve y lo que queda son el texto entero.
    corto, n, resto = pg.recortar_y_resto(texto, 5.0, 28, 3, negrita=True)
    assert n == 3 and corto.endswith("…") and " ".join(f"{corto[:-1]} {resto}".split()) == texto
    assert pg.recortar_y_resto("Corto", 5.0, 28, 3) == ("Corto", 1, "")
    # Si entero entra en cinco renglones, va entero (mejor que un detalle de dos palabras).
    corto = ("Retiro Pickup 10% OFF: Promoción de retiro Pick up valido solo para retiro en Géant Parque Roosevelt "
             "y Nuevocentro")
    datos["promos"][0]["promo"] = corto
    r, ruta = armar(tmp_path, datos)
    lamina = campana(textos(ruta), "Retiro Pickup")
    assert "y Nuevocentro" in lamina and "Detalle" not in lamina and "…" not in lamina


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
    datos["comparado_con"] = None  # y sin comparar: no hay «Nueva» ni «Arrancaron»
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    assert "No se pudo leer hoy: Devoto (su sitio no contestó)" in laminas[1]
    assert "Sin corridas anteriores para comparar" in laminas[1]
    assert "Sin una corrida anterior no se sabe qué arrancó" in laminas[1]
    assert all("Nueva" not in x for x in laminas[2:])
    assert "arrancaron" not in laminas[0] and "nuevas" not in laminas[0]


# ── La misma campaña, en una sola lámina ──────────────────────────────────────

def dia_como_el_15(fecha: str = LUNES) -> dict:
    """Los casos del 15/12/2026, cuando cada cadena subió su propio recorte o la promo estaba en un banner y
    en unas bases: Juguetes y regalos (dos banners en Disco, uno en Devoto, otro en Géant), el 3x2 de vinos
    (banner y bases), Comidas de fin de año (otra colección en Géant, los mismos productos), Canastas
    navideñas (otro recorte en Devoto), Imprecionantes y Plan UTE (otro recorte, la misma colección), el
    envío gratis con Mastercard (banner y bases) y el catálogo con su banner. Y lo que NO es lo mismo: el
    envío gratis de Santander, «mujer» y «hombre» que llevan a «Novedades Verano», y dos «Martes» de Disco
    que llevan a lugares distintos."""
    def h(x):
        return (x * 40)[:40]

    gdu = "https://www.{}.com.uy"
    sitio = {"Disco": gdu.format("disco"), "Devoto": gdu.format("devoto"), "Géant": gdu.format("geant")}
    juguetes = [_prod("Calendario de Adviento Squishies + Slimes Sorpresa", 1290), _prod("Squishy Manteca", 699),
                _prod("Squishy Pato", 899)]
    bicis = [_prod("Bicicleta BMD R 26 Acero 21 Vel Gris/Azul", 3990), _prod("Monitor Gamer 25 GIGABYTE", 109, None, "U$S")]
    comidas = [_prod("Pavita SADIA al vacío x 3,5 kg", 209, 249), _prod("Pulpa de bondiola x 500g aprox.", 159, 229),
               _prod("Lechón medio x 6 kg aprox.", 399, 559)]
    vinos = "Vinos y Espumantes: 3x2 con tarjetas de crédito Hipermas en Vinos y Espumantes."
    mastercard = ("Envio Gratis con Mastercard: Envío gratis en compras web realizadas con pago online y contra entrega "
                  "utilizando tarjetas Mastercard (crédito, débito e HiperMás). Mínimo de compra: $600. El beneficio se "
                  "aplicará automáticamente al momento de la compra.")
    santander = ("Envio Gratis con Santander HiperMás Visa: Envío gratis en compras web realizadas con pago online y pagos "
                 "contra entrega con tarjetas Santander HiperMás Visa. Mínimo de compra: $450. El beneficio se aplicará "
                 "automáticamente.")
    jug = dict(desde="2026-12-07", hasta="2027-01-06")
    com = dict(desde="2026-12-11", hasta="2026-12-31")
    can = dict(desde="2026-11-09", hasta="2027-01-06")
    imp = dict(desde="2026-11-01", hasta="2027-01-03")
    vin = dict(desde="2026-12-07", hasta="2026-12-28", tipo="Banco o medio de pago", medio_condicion="Santander / HiperMás")
    env = dict(desde="2026-11-13", hasta="2026-12-31", tipo="Campaña de la cadena", medio_condicion="Mastercard",
               dias="Todos los días", origen="Bases y condiciones + banco")
    san = dict(desde="2026-11-17", hasta="2026-12-31", tipo="Campaña de la cadena", origen="Bases y condiciones")

    def col(cadena, n):
        return f"{sitio[cadena]}/productos/landing/GR_COL_{n}"

    promos = [
        _fila("Disco", "j1", "[Banner] Juguetes y Regalos", posicion="Carrusel principal 1/9", orden=1, imagen_hash=h("a"),
              link=col("Disco", 12607), productos_de=[col("Disco", 12607)], productos=juguetes, productos_total=22, **jug),
        _fila("Devoto", "j2", "[Banner] Juguetes y regalos", posicion="Carrusel principal 1/10; Banner de portada 2",
              orden=1, imagen_hash=h("a"), link=col("Devoto", 12607), **jug),
        _fila("Géant", "j3", "[Banner] Juguetes y regalos", posicion="Carrusel principal 1/13; Banner de portada 1",
              orden=1, imagen_hash=h("b"), link=sitio["Géant"] + "/landing/juguetes-y-regalos?utmi_cp=interno"),
        _fila("Disco", "j4", "[Banner] Juguetes y regalos", posicion="Banner de portada 2", orden=102, imagen_hash=h("c"),
              link=col("Disco", 12692), productos=bicis),
        _fila("Disco", "v1", vinos, posicion="Carrusel principal 2/9", orden=2, imagen_hash=h("d"), link=col("Disco", 12666),
              origen="Bases y condiciones (publicadas por Santander) + banner", **vin),
        _fila("Devoto", "v2", vinos, posicion="Carrusel principal 2/10", orden=2, imagen_hash=h("d"),
              link=col("Devoto", 12666), origen="Bases y condiciones (publicadas por Santander) + banner", **vin),
        _fila("Géant", "v3", "[Banner] 3x2 (lleva a: 3x2 Hipermas)", posicion="Carrusel principal 2/13", orden=2,
              imagen_hash=h("d"), link=col("Géant", 12666)),
        _fila("Géant", "v4", vinos, origen="Bases y condiciones (publicadas por Santander)", **vin),
        _fila("Disco", "c1", "[Banner] Comidas de Fin de año", posicion="Banner de portada 1", orden=101,
              imagen_hash=h("e"), link=col("Disco", 12667), productos=comidas, **com),
        _fila("Devoto", "c2", "[Banner] Comidas de fin de año", posicion="Banner de portada 1", orden=101,
              imagen_hash=h("e"), link=col("Devoto", 12667), productos=comidas, **com),
        _fila("Géant", "c3", "[Banner] Comidas de Fin de año", posicion="Carrusel principal 4/13; Banner de portada 6",
              orden=4, imagen_hash=h("f"), link=col("Géant", 12613), productos=comidas),
        _fila("Disco", "k1", "[Banner] Canastas Navideñas", posicion="Banner de portada 6", orden=106, imagen_hash=h("ab"),
              link=sitio["Disco"] + "/landing/canastas-navidenas?utmi_cp=interno", **can),
        _fila("Géant", "k2", "[Banner] Canastas Navideñas", posicion="Banner de portada 8", orden=108, imagen_hash=h("ab"),
              link=sitio["Géant"] + "/landing/canastas-navidenas?utmi_cp=interno", **can),
        _fila("Devoto", "k3", "[Banner] Canastas Navideñas", posicion="Banner de portada 3", orden=103, imagen_hash=h("ac"),
              link=sitio["Devoto"] + "/landing/canastas-navidenas?utmi_cp=interno", **can),
        _fila("Disco", "i1", "[Banner] Imprecionantes Noviembre - Enero (lleva a: Precios ImPRECIOnantes)",
              posicion="Banner de portada 3", orden=103, imagen_hash=h("ad"), link=col("Disco", 12311), **imp),
        _fila("Devoto", "i2", "[Banner] Imprecionantes Noviembre (lleva a: Precios ImPRECIOnantes)",
              posicion="Carrusel principal 4/10; Banner de portada 4", orden=4, imagen_hash=h("ae"),
              link=col("Devoto", 12311), **imp),
        _fila("Géant", "i3", "[Banner] Imprecionantes Noviembre (lleva a: Precios ImPRECIOnantes)",
              posicion="Carrusel principal 9/13; Banner de portada 7", orden=9, imagen_hash=h("ae"),
              link=col("Géant", 12311), **imp),
        _fila("Disco", "u1", "[Banner] Plan UTE (lleva a: Plan UTE 2026 / 2027)", posicion="Carrusel principal 7/9",
              orden=7, imagen_hash=h("af"), link=col("Disco", 12038)),
        _fila("Devoto", "u2", "[Banner] Plan UTE (lleva a: Plan UTE 2026 / 2027)", posicion="Carrusel principal 6/10",
              orden=6, imagen_hash=h("af"), link=col("Devoto", 12038)),
        _fila("Géant", "u3", "[Banner] UTE (lleva a: Plan UTE 2026 / 2027)", posicion="Banner de portada 14", orden=114,
              imagen_hash=h("ba"), link=col("Géant", 12038)),
        *[_fila(c, f"m{i}", "[Banner] Mastercard", posicion=p, orden=o, imagen_hash=h("bc"))
          for i, (c, p, o) in enumerate((("Disco", "Carrusel principal 3/9", 3), ("Devoto", "Carrusel principal 3/10", 3),
                                         ("Géant", "Carrusel principal 5/13", 5)))],
        *[_fila(c, f"me{i}", mastercard, fuente=sitio[c] + "/bases-de-promociones", **env)
          for i, c in enumerate(pg.GDU)],
        *[_fila(c, f"s{i}", santander, fuente=sitio[c] + "/bases-de-promociones", **san) for i, c in enumerate(pg.GDU)],
        _fila("Géant", "h1", "[Banner] mujer (lleva a: Novedades Verano)", posicion="Banner de portada 4", orden=104,
              imagen_hash=h("bd"), link=sitio["Géant"] + "/textiles/productos/landing/GR_COL_12441",
              productos=[_prod("Camiseta Manga Corta ARKITECT", 299), _prod("Camiseta Estampada ARKITECT Rosado", 299)]),
        _fila("Géant", "h2", "[Banner] hombre (lleva a: Novedades Verano)", posicion="Banner de portada 5", orden=105,
              imagen_hash=h("be"), link=sitio["Géant"] + "/textiles/productos/landing/GR_COL_12446",
              productos=[_prod("Short Deportivo Modal BRONZINI", 499), _prod("Camiseta Textura ARKITECT", 299)]),
        _fila("Disco", "t1", "[Banner] Martes (lleva a: Mercado de Carnes)", posicion="Banner de portada 8", orden=108,
              imagen_hash=h("bf"), link=col("Disco", 10056)),
        _fila("Disco", "t2", "[Banner] Martes (lleva a: Frutas y verduras)", posicion="Banner de portada 9", orden=109,
              imagen_hash=h("ca"), link=col("Disco", 10099)),
        _fila("Géant", "g1", "[Banner] catalogo (lleva a: /index.html)", posicion="Banner de portada 2", orden=102,
              imagen_hash=h("cb"), link="https://player.flipsnack.com/index.html?hash=MUNDO"),
        _fila("Géant", "g2", "Catálogo «Un mundo de regalos»", tipo="Campaña de la cadena", desde="2026-11-30",
              hasta="2027-01-06", origen="Catálogo / folleto", fuente="https://player.flipsnack.com/?hash=MUNDO"),
    ]
    return {"fecha": fecha, "comparado_con": None, "promos": promos, "nuevas_hoy": [],
            "cadenas": _cadenas_ok("Disco", "Devoto", "Géant")}


def _grupos(filas) -> set[frozenset]:
    return {frozenset(filas[i]["clave"] for i in idx) for idx in pg.juntar(filas)}


def test_la_misma_campana_va_en_una_sola_lamina():
    """Los casos del 15/12: cada uno, una sola campaña con todas sus cadenas."""
    grupos = _grupos(pg.filas_de_gdu(dia_como_el_15()))
    for juntas in ({"j1", "j2", "j3", "j4"},           # juguetes: el mismo nombre (dos en Disco, otro recorte en Géant)
                   {"v1", "v2", "v3", "v4"},           # 3x2: el mismo banner y las mismas bases en Géant
                   {"c1", "c2", "c3"},                 # comidas: otra colección en Géant, el mismo nombre y productos
                   {"k1", "k2", "k3"},                 # canastas: otro recorte en Devoto, el mismo destino
                   {"i1", "i2", "i3"},                 # imprecionantes: la misma colección
                   {"u1", "u2", "u3"},                 # Plan UTE: la misma colección
                   {"m0", "m1", "m2", "me0", "me1", "me2"},  # el banner de Mastercard y sus bases
                   {"g1", "g2"}):                      # el banner «catalogo» y el catálogo al que lleva
        assert frozenset(juntas) in grupos, juntas


def test_no_junta_cosas_distintas():
    grupos = _grupos(pg.filas_de_gdu(dia_como_el_15()))
    assert frozenset({"s0", "s1", "s2"}) in grupos      # el envío gratis de Santander no es el de Mastercard
    for sola in ("h1", "h2", "t1", "t2"):               # «mujer» y «hombre»; dos «Martes» a lugares distintos
        assert frozenset({sola}) in grupos, sola
    # El mismo nombre con fechas que no coinciden: dos campañas.
    a = _fila("Disco", "a", "[Banner] Super Sale", imagen_hash="1a" * 20, desde="2026-12-07", hasta="2026-12-20")
    b = _fila("Géant", "b", "[Banner] Super Sale", imagen_hash="1b" * 20, desde="2027-01-05", hasta="2027-01-20")
    assert _grupos([a, b]) == {frozenset({"a"}), frozenset({"b"})}
    # Un banner que nombran dos bases distintas: no se sabe de cuál es, queda solo.
    m = _fila("Disco", "m", "[Banner] Mastercard", imagen_hash="1c" * 20)
    e1 = _fila("Disco", "e1", "Envío gratis con Mastercard", origen="Bases y condiciones")
    e2 = _fila("Disco", "e2", "Jueves 20% con Mastercard", origen="Bases y condiciones")
    assert frozenset({"m"}) in _grupos([m, e1, e2])
    # Las únicas bases que lo nombran, pero solo de otra cadena: no es esa promo (antes, «Disco y Géant»).
    jueves = _fila("Géant", "j", "Jueves Mastercard: 20% en carnes", origen="Bases y condiciones")
    assert _grupos([m, jueves]) == {frozenset({"m"}), frozenset({"j"})}
    # Con las de su cadena, sí (el caso del 15/12: las mismas bases en las tres).
    assert _grupos([m, e1]) == {frozenset({"m", "e1"})}
    # Un nombre que no dice cuál es («Visa», cuatro letras): no se junta con las únicas bases que lo nombran
    # (antes quedaba adentro de «Envio Gratis con Santander HiperMás Visa», de las tres cadenas).
    filas = pg.filas_de_gdu(dia_como_el_15())
    visa = _fila("Devoto", "visa", "[Banner] Visa", imagen_hash="1f" * 20, posicion="Banner de portada 9", orden=109)
    assert frozenset({"visa"}) in _grupos(filas + [visa])
    assert frozenset({"s0", "s1", "s2"}) in _grupos(filas + [visa])
    # Productos en común sin nada del nombre en común (la cepa del mes y el 3x2 de vinos): separadas.
    vinos = [_prod(f"Vino Blanco Chardonnay {x} 750 ml", 390) for x in ("Singular", "Doña Paula", "Reserva", "Roble")]
    cepa = _fila("Disco", "cepa", "[Banner] Cepa del mes Chardonnay", imagen_hash="1d" * 20, productos=vinos)
    tres = _fila("Disco", "3x2", "[Banner] 3x2 en vinos y espumantes", imagen_hash="1e" * 20, productos=vinos)
    assert _grupos([cepa, tres]) == {frozenset({"cepa"}), frozenset({"3x2"})}


def _catalogo(cadena, clave, nombre, h, desde, hasta):
    return _fila(cadena, clave, f"Catálogo «{nombre}»", tipo="Campaña de la cadena", desde=desde, hasta=hasta,
                 origen="Catálogo / folleto", fuente=f"https://player.flipsnack.com/index.html?hash={h}")


def _banner_de_catalogo(cadena, clave, h, imagen, lugar=2):
    """Como los escribe GDU: todos «catalogo» y todos a /index.html; cambia el ?hash= del catálogo."""
    return _fila(cadena, clave, "[Banner] catalogo (lleva a: /index.html)", posicion=f"Banner de portada {lugar}",
                 orden=100 + lugar, imagen_hash=imagen, link=f"https://player.flipsnack.com/index.html?hash={h}")


def test_dos_banners_de_catalogo_que_llevan_a_catalogos_distintos_no_se_juntan(tmp_path):
    """El mismo texto no junta dos banners «catalogo» que llevan a catálogos distintos: cada uno va con el
    suyo (antes quedaban juntos, uno de los catálogos se llevaba el banner del otro y el otro salía «Sin
    imagen · No está en la portada»)."""
    puntaje = [_catalogo(c, f"p{i}", "Puntaje Extra", "PUNTAJE", "2026-11-02", "2027-01-31") for i, c in enumerate(pg.GDU)]
    mundo = _catalogo("Géant", "mundo", "Un mundo de regalos", "MUNDO", "2026-11-30", "2027-06-01")
    disco = _banner_de_catalogo("Disco", "bd", "PUNTAJE", "d1" * 20, lugar=12)
    geant = _banner_de_catalogo("Géant", "bg", "MUNDO", "e1" * 20)
    assert _grupos([disco, geant, *puntaje, mundo]) == {frozenset({"bd", "p0", "p1", "p2"}), frozenset({"bg", "mundo"})}
    # Los dos banners solos, sin las filas de los catálogos: dos campañas.
    assert _grupos([disco, geant]) == {frozenset({"bd"}), frozenset({"bg"})}
    # Y en la misma cadena (Géant tenía cuatro catálogos activos el 15/12).
    otro = _banner_de_catalogo("Géant", "bg2", "FIESTAS", "e2" * 20, lugar=3)
    fiestas = _catalogo("Géant", "fiestas", "Compartí el sabor de las fiestas", "FIESTAS", "2026-12-11", "2026-12-31")
    assert _grupos([geant, otro]) == {frozenset({"bg"}), frozenset({"bg2"})}
    assert _grupos([geant, otro, mundo, fiestas]) == {frozenset({"bg", "mundo"}), frozenset({"bg2", "fiestas"})}
    # En la presentación: cada catálogo con su banner y su lugar.
    for h in ("d1" * 20, "e1" * 20):
        banner(tmp_path / "banners_gdu" / f"{h}.jpg", 1280, 267, (0, 120, 200), "catalogo")
    datos = {"fecha": LUNES, "comparado_con": None, "promos": [disco, geant, *puntaje, mundo],
             "cadenas": _cadenas_ok(*pg.GDU)}
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    assert r["campanas"] == 2
    lamina_mundo = campana(laminas, "Un mundo de regalos")
    assert "Sin imagen" not in lamina_mundo and "Banner de portada 2" in lamina_mundo and "Disco" not in lamina_mundo
    lamina_puntaje = campana(laminas, "Puntaje Extra")
    assert "Disco: Banner de portada 12" in lamina_puntaje and "Géant: Banner" not in lamina_puntaje


def _juntas(filas, lecturas=None) -> set[frozenset]:
    return {frozenset(filas[i]["clave"] for i in idx) for idx in pg.juntar(filas, lecturas)}


def test_el_catalogo_va_con_el_banner_de_su_cadena(tmp_path):
    """El 15/12, «Comidas de fin de año» estaba en las tres cadenas. En Disco y Devoto la corrida ya le había
    sumado su catálogo del 11 al 31 de diciembre; en Géant el banner no traía fechas y el catálogo
    «Compartí el sabor de las fiestas» (del 11 al 31 de diciembre, lo que dice el banner) quedaba aparte: la
    misma campaña en dos láminas y Géant con una de más."""
    comidas = [_prod("Pavita SADIA al vacío x 3,5 kg", 209, 249), _prod("Pulpa de bondiola x 500g aprox.", 159, 229),
               _prod("Lechón medio x 6 kg aprox.", 399, 559)]
    con_su_catalogo = dict(desde="2026-12-11", hasta="2026-12-31", origen="Banner de portada + catálogo",
                           productos=comidas)
    filas = [
        _fila("Disco", "c1", "[Banner] Comidas de Fin de año", imagen_hash="f1" * 20, posicion="Banner de portada 1",
              link="https://www.disco.com.uy/productos/landing/GR_COL_12667", **con_su_catalogo),
        _fila("Devoto", "c2", "[Banner] Comidas de fin de año", imagen_hash="f1" * 20, posicion="Banner de portada 1",
              link="https://www.devoto.com.uy/productos/landing/GR_COL_12667", **con_su_catalogo),
        _fila("Géant", "c3", "[Banner] Comidas de Fin de año", imagen_hash="f2" * 20, origen="Banner de portada + banner",
              posicion="Carrusel principal 4/13", orden=4, productos=comidas,
              link="https://www.geant.com.uy/productos/landing/GR_COL_12613"),
        _catalogo("Géant", "k", "Compartí el sabor de las fiestas", "FIESTAS", "2026-12-11", "2026-12-31"),
    ]
    assert _juntas(filas) == {frozenset({"c1", "c2", "c3", "k"})}
    r, ruta = armar(tmp_path, {"fecha": LUNES, "comparado_con": None, "promos": filas, "cadenas": _cadenas_ok(*pg.GDU)})
    assert r["campanas"] == 1  # una sola lámina, en las tres cadenas
    # Con otra vigencia, no: no son las mismas fechas.
    otras_fechas = _catalogo("Géant", "k", "Compartí el sabor de las fiestas", "FIESTAS", "2026-12-11", "2027-01-06")
    assert frozenset({"k"}) in _juntas(filas[:3] + [otras_fechas])
    # Super Look y Super Sale (del 07/12 al 20/12) comparten catálogo: la corrida se lo sumó a Super Look en
    # Disco y Devoto y a Super Sale en Géant. No se juntan entre ellas, y un catálogo suelto de Géant con
    # esas fechas no sabe a cuál de las dos va: queda solo.
    sl = dict(desde="2026-12-07", hasta="2026-12-20", origen="Banner de portada + catálogo",
              otras_fuentes=["https://player.flipsnack.com/index.html?hash=SUPER"])
    look = [_fila(c, f"l{i}", "[Banner] Super Look", imagen_hash="a7" * 20,
                  link=f"https://www.{c.lower().replace('é', 'e')}.com.uy/productos/landing/GR_COL_12604",
                  **(sl if c != "Géant" else {})) for i, c in enumerate(pg.GDU)]
    sale = [_fila(c, f"s{i}", "[Banner] Super Sale", imagen_hash="a8" * 20,
                  link=f"https://www.{c.lower().replace('é', 'e')}.com.uy/productos/landing/GR_COL_12649",
                  **(sl if c == "Géant" else {})) for i, c in enumerate(pg.GDU)]
    suelto = _catalogo("Géant", "kv", "Ofertas de verano", "VERANO", "2026-12-07", "2026-12-20")
    assert _juntas(look + sale + [suelto]) == {frozenset({"l0", "l1", "l2"}), frozenset({"s0", "s1", "s2"}),
                                               frozenset({"kv"})}
    assert _juntas(look + sale) == {frozenset({"l0", "l1", "l2"}), frozenset({"s0", "s1", "s2"})}
    # Solo en Géant, sin las otras cadenas: lo junta lo que leyó Valentina en el banner (el nombre del
    # catálogo), con las mismas fechas. Sin la lectura no se sabe: quedan separadas.
    solo = _fila("Géant", "b", "[Banner] Comidas de Fin de año", imagen_hash="f3" * 20, desde="2026-12-11",
                 hasta="2026-12-31", link="https://www.geant.com.uy/productos/landing/GR_COL_12613")
    catalogo = filas[3]
    leyo = {"f3" * 20: {"promo": "Compartí el sabor de las fiestas · Del 11 al 31 de diciembre"}}
    assert _juntas([solo, catalogo], leyo) == {frozenset({"b", "k"})}
    assert _juntas([solo, catalogo]) == {frozenset({"b"}), frozenset({"k"})}
    otra = {"f3" * 20: {"promo": "Comidas de fin de año · Del 11 al 31 de diciembre"}}
    assert _juntas([solo, catalogo], otra) == {frozenset({"b"}), frozenset({"k"})}


def test_el_catalogo_que_se_sumo_se_nombra_en_donde_esta(tmp_path):
    """Las mismas fechas y que las otras cadenas ya traigan su catálogo no prueban que sea ESE catálogo: con
    otro de Géant de las mismas fechas («Navidad tecnológica») en lugar de «Compartí el sabor de las
    fiestas», también se junta, y antes su nombre no aparecía en ningún lado de la lámina (solo en las
    notas). Ahora «Dónde está» lo nombra en su cadena: si se juntó mal, se ve."""
    comidas = [_prod("Pavita SADIA al vacío x 3,5 kg", 209, 249), _prod("Lechón medio x 6 kg aprox.", 399, 559)]
    con_su_catalogo = dict(desde="2026-12-11", hasta="2026-12-31", origen="Banner de portada + catálogo",
                           productos=comidas)
    filas = [
        _fila("Disco", "c1", "[Banner] Comidas de Fin de año", imagen_hash="f1" * 20, posicion="Banner de portada 1",
              link="https://www.disco.com.uy/productos/landing/GR_COL_12667", **con_su_catalogo),
        _fila("Devoto", "c2", "[Banner] Comidas de fin de año", imagen_hash="f1" * 20, posicion="Banner de portada 1",
              link="https://www.devoto.com.uy/productos/landing/GR_COL_12667", **con_su_catalogo),
        _fila("Géant", "c3", "[Banner] Comidas de Fin de año", imagen_hash="f2" * 20, productos=comidas,
              posicion="Carrusel principal 4/13; Banner de portada 6", orden=4,
              link="https://www.geant.com.uy/productos/landing/GR_COL_12613"),
    ]
    for nombre in ("Compartí el sabor de las fiestas", "Navidad tecnológica"):
        catalogo = _catalogo("Géant", "k", nombre, "X", "2026-12-11", "2026-12-31")
        r, ruta = armar(tmp_path, {"fecha": LUNES, "comparado_con": None, "promos": filas + [catalogo],
                                   "cadenas": _cadenas_ok(*pg.GDU)})
        lamina = campana(textos(ruta), "Comidas de Fin de año")
        # En su propio renglón de «Dónde está» (al costado, la columna es angosta: no se corta con el lugar).
        assert ("Disco: Banner de portada 1 Devoto: Banner de portada 1 Géant: Carrusel principal, lugar 4 de 13 "
                f"y banner de portada 6 Géant: catálogo «{nombre}»") in lamina, nombre
    # El catálogo que le da el nombre a la campaña no se repite («Un mundo de regalos» con su banner).
    datos = dia_como_el_15()
    datos["promos"] = [f for f in datos["promos"] if f["clave"] in ("g1", "g2")]
    r, ruta = armar(tmp_path, datos)
    assert "catálogo «" not in campana(textos(ruta), "Un mundo de regalos")
    # Una sola cadena: el lugar y, abajo, el catálogo.
    c = {"cadenas": ["Géant"], "donde": {"Géant": "Banner de portada 6"}, "origen": {"Géant": "Banner de portada"},
         "catalogos": {"Géant": ["Navidad tecnológica"]}}
    assert pg._Mazo._donde(c) == ["Banner de portada 6", "Catálogo «Navidad tecnológica»"]
    assert pg.donde_dicho("Carrusel principal 1/9; Banner de portada 2", junto=True) == \
        "Carrusel principal, lugar 1 de 9 y banner de portada 2"
    assert pg.donde_dicho("", junto=True) == ""


def test_en_la_lamina_estan_todas_sus_cadenas_y_el_resumen_cuenta_bien(tmp_path):
    datos = dia_como_el_15()
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    # 8 en las tres (juguetes, vinos, comidas, canastas, imprecionantes, UTE, Mastercard y Santander),
    # mujer, hombre y el catálogo en Géant, los dos «Martes» en Disco.
    assert r["campanas"] == 13
    assert "En las tres | 8" in laminas[1].replace("  ", " ") or "En las tres | 8 campañas" in laminas[1]
    jug = campana(laminas, "Juguetes y Regalos")
    for texto in ("| Disco | Devoto | Géant |", "Disco: Carrusel principal, lugar 1 de 9 y banner de portada 2",
                  "Devoto: Carrusel principal, lugar 1 de 10 y banner de portada 2",
                  "Géant: Carrusel principal, lugar 1 de 13 y banner de portada 1", "07/12/2026 – 06/01/2027"):
        assert texto in jug, texto
    vinos = campana(laminas, "Vinos y Espumantes: 3x2")
    assert "Géant: Carrusel principal, lugar 2 de 13" in vinos and "Santander / HiperMás" in vinos
    # El banner de Mastercard con sus bases: el título de las bases, la vigencia de las bases y el lugar del banner.
    master = campana(laminas, "Envio Gratis con Mastercard")
    for texto in ("13/11 – 31/12", "Todos los días", "Disco: Carrusel principal, lugar 3 de 9",
                  "Géant: Carrusel principal, lugar 5 de 13"):
        assert texto in master, texto
    catalogo = campana(laminas, "Un mundo de regalos")
    assert "| Géant |" in catalogo and "Ver el catálogo" in catalogo
    # Ninguna campaña aparece dos veces.
    titulos = [x for x in laminas if "Qué tan fuerte" in x]
    assert len(titulos) == 13
    assert sum("Juguetes y" in x for x in titulos) == 1 and sum("Mastercard" in x for x in titulos) == 1


# ── Para proyectar ────────────────────────────────────────────────────────────

def test_el_resumen_cuenta_con_un_solo_criterio(tmp_path):
    """«Se destaca» es lo mismo en la cifra de cada cadena, en la lista y en el índice: fuerza media o
    fuerte (mi_competencia.MEDIA). Nunca «0 fuertes» al lado de una lista de «las más fuertes»."""
    from app.services import mi_competencia as mc

    assert pg.DESTACA == mc.MEDIA
    datos = dia_inventado(tmp_path)
    filas = pg.filas_de_gdu(datos)
    tarjetas = pg.tarjetas_de_gdu(datos, filas, {}, {}, set())
    campanas = pg.agrupar(tarjetas, filas)
    r = pg.resumen_de_gdu(datos, campanas)
    for c in pg.GDU:
        assert r["por_cadena"][c]["destacan"] == sum(c in x["cadenas"] for x in r["destacan"])
    assert all(x["puntos"] >= pg.DESTACA for x in r["destacan"])
    _, ruta = armar(tmp_path, datos)
    todo = " ".join(textos(ruta))
    assert "fuertes" not in todo and "Las más fuertes" not in todo
    assert "Las que más se destacan" in todo and "se destacan" in textos(ruta)[1]


def test_la_letra_se_lee_desde_el_fondo_de_la_sala(tmp_path):
    """Los datos en 18 pt, sus nombres en 14, el título en 28, los productos en 16; nada de letra chica
    (lo más chico, el pie y el precio de antes tachado)."""
    r, ruta = armar(tmp_path)
    s = lamina_de(ruta, "Juguetes: 30% de descuento los martes")
    tam = {}
    for texto, t, _ in corridas(s):
        tam.setdefault(texto, t)
    assert tam["15/12 – 29/12"] == 18 and tam["Vigencia"] == 14 and tam["Martes · con Santander"] == 18
    assert any(t == 28 and x.startswith("Juguetes: 30%") for x, t, _ in corridas(s))  # el título
    assert tam["$ 1.990"] == 16 and any(t == 16 and "Bicicleta" in x for x, t, _ in corridas(s))
    # El precio de antes y el descuento se comentan en la reunión: casi del tamaño del precio.
    assert tam["$ 2.490"] == pg.TAM_ANTES >= 15 and tam[" -20%"] == pg.TAM_DESCUENTO == 16
    assert min(t for _, t, _ in corridas(s)) >= 11
    # A lo sumo 4 productos por lámina.
    assert sum("Bicicleta" in x or "Muñeca" in x or "Pista" in x or "Peluche" in x or "Pelota" in x
               for x, _, _ in corridas(s)) <= 4
    for i, x in enumerate(Presentation(str(ruta)).slides):
        assert min((t for _, t, _ in corridas(x)), default=11) >= 11, i
    # En las listas del resumen, el dato de abajo («Hasta el 22/12», «Media · …») también se comenta: en 16.
    destaca = Presentation(str(ruta)).slides[2]
    assert pg.TAM_LISTA_2 == 16
    assert any(t == 16 and x.startswith(("Fuerte", "Media")) for x, t, _ in corridas(destaca))
    assert all(t >= 16 for x, t, _ in corridas(destaca) if x.startswith(("Hasta el", "Termina")))


def test_el_interlineado_es_el_del_archivo_unico_de_reglas(tmp_path):
    """El alto de un renglón es la regla de PowerPoint que vive en app/data/reglas_de_medicion.json
    (test_factor_voladita.py no deja escribirla a mano): las cuentas y el interlineado de cada párrafo."""
    from app.services.cenefas.reglas_medicion import REGLAS

    assert pg.ALTO_DE_LINEA == REGLAS.alto_de_linea
    assert pg.alto_linea(18) == pytest.approx(18 * REGLAS.alto_de_linea / 72)
    r, ruta = armar(tmp_path)
    s = lamina_de(ruta, "Juguetes: 30% de descuento los martes")
    for f in s.shapes:
        if f.has_text_frame:
            for p in f.text_frame.paragraphs:
                if p.runs:
                    assert p.line_spacing.pt == pytest.approx(max(x.font.size.pt for x in p.runs) * REGLAS.alto_de_linea)


def test_sin_nada_con_que_comparar_el_resumen_lleva_lo_que_se_destaca(tmp_path):
    """El 15/12 real, sin historial: la lámina del resumen tenía media lámina vacía con dos «no se sabe».
    Sin nada con qué comparar, el resumen del día lleva lo que más se destaca y lo que termina esta semana
    (una lámina menos), si entra entero; si no, va aparte, como siempre."""
    datos = dia_como_el_15()
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    resumen = laminas[1]
    for texto in ("Resumen del día", "Sin corridas anteriores para comparar", "Se destacan las de fuerza media",
                  "Las que más se destacan", "Terminan esta semana"):
        assert texto in resumen, texto
    assert "Sin una corrida anterior no se sabe qué arrancó" not in resumen and "Arrancaron" not in resumen
    assert not any("Lo que más se destaca" in x for x in laminas)
    assert r["laminas"] == len(laminas) == 2 + sum(pg.paginas_del_indice(len(p["lista"])) for p in pg.partes_de_la_presentacion(
        pg.agrupar(pg.tarjetas_de_gdu(datos, pg.filas_de_gdu(datos), {}, {}, set()), pg.filas_de_gdu(datos)))) + 13
    # Cada renglón lleva a su lámina (los números del índice también corren uno).
    prs = Presentation(str(ruta))
    for f in prs.slides[1].shapes:
        if f.has_text_frame and f.click_action.target_slide is not None:
            destino = " ".join(x.text_frame.text for x in f.click_action.target_slide.shapes if x.has_text_frame)
            assert "Qué tan fuerte" in destino
    # Con muchas que se destacan, no entran abajo de las tarjetas: la lámina aparte, como siempre.
    muchas = {**datos, "promos": [_fila("Disco", f"x{i}", f"[Banner] Campaña fuerte {i}", posicion=f"Carrusel principal {1 + i % 2}/9",
                                        orden=1 + i % 2, hasta="2026-12-24") for i in range(9)]}
    r, ruta = armar(tmp_path, muchas)
    laminas = textos(ruta)
    assert "Resumen de la semana" in laminas[1] and "Lo que más se destaca" in laminas[2]


def test_en_las_listas_el_titulo_va_en_dos_renglones_si_entra(tmp_path):
    """«Lunes de diciembre: 15% de…», «Vinos y Espumantes: 3x2 con tarjetas…»: si hay lugar, el título que no
    entra en un renglón sigue en otro; si se corta, no corta en una palabra que no dice nada («de», «los»)."""
    texto, _ = pg.recortar("Lunes de diciembre: 15% de descuento con tarjetas", 3.2, 18, 1)
    assert texto.endswith("15%…") or not texto.endswith(("de…", "con…", "los…")), texto
    for largo in ("Juguetes: 30% de descuento los martes con Santander", "Lunes de diciembre: 15% de descuento con"):
        for ancho in (2.5, 3.0, 3.5, 4.0, 5.0):
            corto, n = pg.recortar(largo, ancho, 18, 1)
            ultima = corto.split("\n")[-1].rstrip("…").split()[-1]
            assert pg._norm(ultima) not in pg.VACIAS or len(corto.split()) == 1, (ancho, corto)
    datos = dia_como_el_15()
    r, ruta = armar(tmp_path, datos)
    resumen = textos(ruta)[1]
    # Entran enteros (en dos renglones) en la lista de lo que se destaca.
    assert "Vinos y Espumantes: 3x2 con tarjetas de crédito Hipermas en Vinos y Espumantes." in resumen
    s = Presentation(str(ruta)).slides[1]
    dobles = [f for f in s.shapes if f.has_text_frame and "Vinos y Espumantes: 3x2" in f.text_frame.text.replace("\v", " ")]
    assert dobles and "\v" in dobles[0].text_frame.paragraphs[0].text  # partido donde se contó
    # renglones_de_la_lista / elegir_renglones: si no entran todos, ninguno en dos.
    camps = pg.agrupar(pg.tarjetas_de_gdu(datos, pg.filas_de_gdu(datos), {}, {}, set()), pg.filas_de_gdu(datos))
    renglones = pg.renglones_de_la_lista(camps, 5.9, "fuerza", LUNES)
    assert any(x["dos"] for x in renglones)
    dobles, entran = pg.elegir_renglones(renglones, 2.0)
    assert not any(dobles) and entran < len(renglones)
    dobles, entran = pg.elegir_renglones(renglones, 99)
    assert entran == len(renglones) and dobles == [bool(x["dos"]) for x in renglones]


def test_en_el_banner_ancho_los_productos_no_quedan_iguales(tmp_path):
    """Los nombres de los productos usan dos renglones si hace falta: los que solo cambian al final
    («… Yellow 75+80 ml», «… Purple 75+80 ml») no quedan iguales."""
    banner(tmp_path / "banners_gdu" / f"{'7' * 40}.jpg", 1920, 400, (220, 80, 140), "Super Look")
    packs = [_prod(f"Pack CASAPUEBLO Wild Edt + Deo Splash {color} 75+80 ml", 769, 799)
             for color in ("Yellow", "Purple", "Pink", "Black")]
    promos = [_fila(c, f"sl{i}", "[Banner] Super Look", imagen_hash="7" * 40, posicion=f"Banner de portada {i + 4}",
                    orden=104 + i, desde="2026-12-07", hasta="2026-12-20", productos=packs, productos_total=16,
                    link=f"https://www.disco.com.uy/productos/landing/GR_COL_12604")
              for i, c in enumerate(pg.GDU)]
    datos = {"fecha": LUNES, "comparado_con": None, "promos": promos, "cadenas": {}}
    r, ruta = armar(tmp_path, datos)
    s = lamina_de(ruta, "Super Look")
    nombres = [f.text_frame.text.replace("\v", " ").replace("\n", " ") for f in s.shapes
               if f.has_text_frame and "CASAPUEBLO" in f.text_frame.text]
    assert len(nombres) >= 2 and len(set(nombres)) == len(nombres)
    assert "Yellow" in " ".join(nombres) and "Purple" in " ".join(nombres)
    assert all(not x.endswith("…") for x in nombres)  # enteros, en dos renglones


def test_los_productos_que_solo_cambian_al_final_se_distinguen(tmp_path):
    """Black Label (15/12): «Whisky Escocés JOHNNIE WALKER Negro +…» y «… Negro + Termo»: lo que los
    distingue era justo lo que se cortaba. Al nombre que no entra se le saca lo del medio, y la columna de
    los productos usa el lugar que los datos de la izquierda no necesitan."""
    texto, n = pg.recortar_al_medio("Whisky Escocés JOHNNIE WALKER Negro + Tumbler 100 ml", 2.6, 16, 2)
    assert n == 2 and "…" in texto and texto.replace("\n", " ").endswith("Tumbler 100 ml")
    assert texto.startswith("Whisky Escocés")
    assert pg.recortar_al_medio("Squishy Manteca", 2.6, 16, 2) == ("Squishy Manteca", 1)
    banner(tmp_path / "banners_gdu" / f"{'b' * 40}.jpg", 1920, 400, (240, 180, 0), "Black Label")
    whisky = [_prod("Whisky Escocés JOHNNIE WALKER Negro + Tumbler 100 ml", 1890, 2599),
              _prod("Whisky Escocés JOHNNIE WALKER Negro + Termo", 1890, 2599)]
    promos = [_fila(c, f"bl{i}", "[Banner] Black Label Walker (lleva a: REGALÁ UN ÍCONO DE GRAN SABOR)",
                    imagen_hash="b" * 40, posicion=f"Carrusel principal {5 + i}/13", orden=5 + i, productos=whisky,
                    link="https://www.disco.com.uy/productos/landing/GR_COL_12700") for i, c in enumerate(pg.GDU)]
    r, ruta = armar(tmp_path, {"fecha": LUNES, "comparado_con": None, "promos": promos, "cadenas": _cadenas_ok(*pg.GDU)})
    s = lamina_de(ruta, "Black Label Walker")
    nombres = [" ".join(f.text_frame.text.split()) for f in s.shapes if f.has_text_frame and "Whisky" in f.text_frame.text]
    assert len(nombres) == 2 and nombres[0] != nombres[1]
    assert nombres[0].endswith("Tumbler 100 ml") and nombres[1].endswith("Termo")


def test_el_banner_mediano_con_productos_no_deja_la_columna_vacia(tmp_path):
    """Super Look y Super Sale (528x220) iban al costado con los cuatro productos a la derecha y el 40% de
    la columna de la izquierda vacío abajo del banner. Ahora: el banner arriba a la izquierda, el título y
    los datos al lado, y los productos abajo, de a dos, a todo el ancho (el botón, en la cabecera)."""
    banner(tmp_path / "banners_gdu" / f"{'8' * 40}.jpg", 528, 220, (220, 80, 140), "Super Look")
    packs = [_prod(f"Pack CASAPUEBLO Wild Edt + Deo Splash {color} 75+80 ml", 769, 799)
             for color in ("Yellow", "Purple", "Pink", "Black")]
    promos = [_fila(c, f"sl{i}", "[Banner] Super Look", imagen_hash="8" * 40, posicion=f"Banner de portada {i + 4}",
                    orden=104 + i, desde="2026-12-07", hasta="2026-12-20", productos=packs, productos_total=16,
                    link="https://www.disco.com.uy/productos/landing/GR_COL_12604") for i, c in enumerate(pg.GDU)]
    r, ruta = armar(tmp_path, {"fecha": LUNES, "comparado_con": None, "promos": promos, "cadenas": _cadenas_ok(*pg.GDU)})
    s = lamina_de(ruta, "Super Look")
    imagen = next(f for f in s.shapes if f.shape_type == 13)
    prods = [f for f in s.shapes if f.has_text_frame and "CASAPUEBLO" in f.text_frame.text]
    assert len(prods) == 4
    assert all(f.top >= imagen.top + imagen.height for f in prods)  # abajo del banner
    assert len({f.left for f in prods}) == 2 and len({f.top for f in prods}) == 2  # de a dos
    datos = [f for f in s.shapes if f.has_text_frame and "Banner de portada 4" in f.text_frame.text]
    assert datos and datos[0].left > imagen.left + imagen.width  # los datos, al lado del banner
    boton = next(f for f in s.shapes if f.click_action.hyperlink.address)
    assert boton.top < imagen.top  # el botón, en la cabecera
    assert "Productos en Disco (4 de 16)" in campana(textos(ruta), "Super Look")


def test_el_titulo_sin_la_ruta_de_la_web():
    assert pg.titulo_de("[Banner] Stella Artois (lleva a: /product/cerveza-stella-artois-pure-gold-330-ml/750183)")[0] \
        == "Stella Artois"
    assert pg.titulo_de("[Banner] Textil (lleva a: /textiles)")[0] == "Textil"
    assert pg.titulo_de("[Banner] Catalogo (lleva a: https://player.flipsnack.com/index.html?hash=x)")[0] == "Catalogo"
    # Cuando es un nombre, queda: dice a qué colección lleva.
    assert pg.titulo_de("[Banner] Martes (lleva a: Mercado de Carnes)")[0] == "Martes (lleva a: Mercado de Carnes)"
    # GDU ya le puso «Catálogo» al nombre: «Catálogo de Fidelidad», no «Catálogo «Catálogo de Fidelidad»».
    assert pg.titulo_de("Catálogo «Catálogo de Fidelidad»")[0] == "Catálogo de Fidelidad"
    assert pg.titulo_de("Catálogo «Un mundo de regalos»")[0] == "Catálogo «Un mundo de regalos»"
    assert pg.nombre_del_catalogo({"promo": "Catálogo «Compartí el sabor de las fiestas»"}) == \
        "Compartí el sabor de las fiestas"


def test_en_el_indice_y_las_listas_alcanza_con_el_nombre(tmp_path):
    """El «(lleva a: …)» se comía el lugar en el índice («Black Label Walker (lleva a: REGALÁ UN…»): ahí y
    en las listas del resumen va el nombre; el «lleva a» queda en el título de la lámina de la campaña."""
    assert pg.titulo_corto("Black Label Walker (lleva a: REGALÁ UN ÍCONO DE GRAN SABOR)") == "Black Label Walker"
    assert pg.titulo_corto("Proovedor Schweppes 9 al 20-12 (lleva a: Ahora a $45)") == "Proovedor Schweppes 9 al 20-12"
    assert pg.titulo_corto("Imprecionantes Noviembre (lleva a: Precios ImPRE…") == "Imprecionantes Noviembre"
    # Si el nombre solo no dice nada, entero.
    assert pg.titulo_corto("Martes (lleva a: Mercado de Carnes)") == "Martes (lleva a: Mercado de Carnes)"
    assert pg.titulo_corto("Juguetes y Regalos") == "Juguetes y Regalos"
    r, ruta = armar(tmp_path, dia_como_el_15())
    laminas = textos(ruta)
    indice = next(x for x in laminas if "La misma campaña en las tres cadenas" in x and "Qué tan fuerte" not in x)
    assert "Imprecionantes Noviembre" in indice and "Plan UTE" in indice and "(lleva a" not in indice
    assert "(lleva a: Precios ImPRECIOnantes)" in campana(laminas, "Imprecionantes Noviembre")
    geant = next(x for x in laminas if "Solo en Géant" in x and "Qué tan fuerte" not in x)
    assert "Mujer" in geant and "Hombre" in geant and "(lleva a" not in geant


def test_la_cifra_grande_es_la_oferta_y_nunca_un_minimo_de_compra(tmp_path):
    assert pg.cifra_de("Envío gratis en compras web con Mastercard. Mínimo de compra: $600.") == "Envío gratis"
    assert pg.cifra_de("Envío gratis en compras mayores a $ 2.500") == "Envío gratis"
    assert pg.cifra_de("Sorteo de una moto en compras superiores a $1.000") == "Sorteo"
    assert pg.cifra_de("Canastas desde $990") == "$ 990" and pg.cifra_de("Coca-Cola 2,25 L a $129") == "$ 129"
    # «A partir de» es un mínimo solo si habla de la compra (o de lo que se gasta); si no, es el precio.
    assert pg.cifra_de("Canastas navideñas a partir de $ 990") == "$ 990"
    for texto in ("Regalo en compras a partir de $ 1.000", "Envío a domicilio en compras web a partir de $2.000",
                  "Un vaso de regalo gastando a partir de $ 1.500"):
        assert pg.cifra_de(texto) is None, texto
    # Otras formas comunes de escribir un mínimo de compra: no son la oferta.
    assert pg.cifra_de("Por cada compra de $ 1.000 o más participás del sorteo de una moto") == "Sorteo"
    for texto in ("Regalo en compras desde $1.000", "Un regalo en compras que superen los $ 2.000",
                  "Bonificación en compras superiores o iguales a $ 3.000", "Compra mínima de $ 1.200 para el regalo",
                  "Por cada compra de $ 1.000 sumás puntos", "Te llevás un vaso con tu compra de $ 1.500 o más",
                  "Puntos dobles en compras de $ 900 en adelante"):
        assert pg.cifra_de(texto) is None, texto
    assert pg.cifra_de("Kit parrillero a $ 1.290 en compras desde $ 3.000") == "$ 1.290"  # el precio sí
    datos = dia_como_el_15()
    datos["promos"] = [f for f in datos["promos"] if f["clave"].startswith("s")]  # el de Santander: sin banner
    r, ruta = armar(tmp_path, datos)
    s = lamina_de(ruta, "Envio Gratis con Santander")
    grandes = [x for x, t, _ in corridas(s) if t >= 40]
    assert grandes == ["Envío gratis"]


def test_hasta_cuando_con_el_anio_si_es_de_otro_anio():
    """Una fecha de otro año lleva el año, aunque falten pocos días («Hasta el 31/01» en diciembre no dice
    de qué año es); las de este año, no."""
    # El catálogo del 01/06/2026 al 01/06/2027: la cabecera no puede decir «Hasta el 01/06».
    assert pg.hasta_dicho("2027-06-01", "2026-12-15", "2026-06-01") == ("Hasta el 01/06/2027", False)
    assert pg.hasta_dicho("2027-06-01", "2026-12-15") == ("Hasta el 01/06/2027", False)
    assert pg.vigencia_dicha({"desde": "2026-11-30", "hasta": "2027-06-01"}, "2026-12-15") == "30/11/2026 – 01/06/2027"
    # Las de enero, en diciembre: con el año (Puntaje Extra, Juguetes y regalos del 15/12).
    assert pg.hasta_dicho("2027-01-31", "2026-12-15", "2026-11-02") == ("Hasta el 31/01/2027", False)
    assert pg.hasta_dicho("2027-01-06", LUNES) == ("Hasta el 06/01/2027", False)
    assert pg.vigencia_dicha({"desde": "2026-12-07", "hasta": "2027-01-06"}, LUNES) == "07/12/2026 – 06/01/2027"
    assert pg.vigencia_dicha({"hasta": "2027-01-06"}, LUNES) == "hasta el 06/01/2027"
    # Las de este año, sin el año, aunque estén lejos.
    assert pg.hasta_dicho("2026-12-31", LUNES) == ("Hasta el 31/12", False)
    assert pg.hasta_dicho("2026-11-30", "2026-01-15") == ("Hasta el 30/11", False)
    assert pg.vigencia_dicha({"desde": "2026-12-07", "hasta": "2026-12-20"}, LUNES) == "07/12 – 20/12"
    # El 4/1 se habla de lo que arrancó en diciembre: también con el año.
    assert pg.vigencia_dicha({"desde": "2026-12-28", "hasta": "2027-01-10"}, "2027-01-04") == "28/12/2026 – 10/01/2027"


def test_sin_la_palabra_banner_suelta(tmp_path):
    r, ruta = armar(tmp_path)
    for s in Presentation(str(ruta)).slides:
        assert all(f.text_frame.text.strip() != "Banner" for f in s.shapes if f.has_text_frame)


# ── La semana ─────────────────────────────────────────────────────────────────

def test_lo_que_arranco_y_termino_en_la_semana(tmp_path):
    """La reunión es semanal: «Nueva», lo que arrancó y lo que terminó son contra el lunes anterior (del
    historial), no contra el viernes."""
    datos = dia_inventado(tmp_path)
    semana_inventada(tmp_path)
    r, ruta = armar(tmp_path, datos)
    assert r["comparacion"] == "semana" and r["comparado_con"] == "2026-12-14"
    laminas = textos(ruta)
    assert "· 6 arrancaron en la semana" in laminas[0]
    resumen = laminas[1]
    assert "contra la corrida del lunes 14/12/2026 (hace una semana)" in resumen
    for texto in ("Arrancaron en la semana", "Coca-Cola: 2,25 L a $129", "Canastas navideñas desde $990",
                  "Textil verano: 40% en remeras", "Terminaron en la semana", "Disco y Devoto · Black Week",
                  "Géant · Cyber Lunes en Géant"):
        assert texto in resumen, texto
    # Desde y hasta qué día: al lado, si entra sin cortar el título; siempre en las notas de la lámina.
    nota = notas(ruta)[1]
    for texto in ("Coca-Cola: 2,25 L a $129 (desde el viernes 18/12)", "Canastas navideñas desde $990 (desde el "
                  "miércoles 16/12)", "Textil verano: 40% en remeras (desde hoy)",
                  "Black Week: hasta 40% en tecnología (hasta el miércoles 16/12)",
                  "Cyber Lunes en Géant (hasta el lunes 14/12)"):
        assert texto in nota, texto
    # La insignia, con el mismo criterio: la Coca-Cola arrancó en la semana; el vino ya estaba.
    assert "| Nueva |" in campana(laminas, "Coca-Cola: 2,25 L a $129")
    assert "Nueva" not in campana(laminas, "Vinos de la semana")


def test_lo_que_llega_a_otra_cadena_tambien_arranco(tmp_path):
    """Juguetes (la única «Fuerte», lugar 1 del carrusel) estaba en Géant hace una semana y llegó a Disco el
    16/12 y a Devoto el 18/12. Antes no aparecía en «Arrancaron» y Disco decía «3 nuevas» cuando, para
    Disco, eran 4: lo que GDU extiende de una cadena a otra también arrancó, en esas cadenas."""
    datos = dia_inventado(tmp_path)
    semana_inventada(tmp_path)
    r, ruta = armar(tmp_path, datos)
    laminas, nota = textos(ruta), notas(ruta)[1]
    resumen = laminas[1]
    # Disco: Juguetes, Coca-Cola, Canastas y Black Friday; Devoto: Juguetes, Canastas y Mercado de carnes;
    # Géant: Textil.
    for texto in ("4 nuevas en la semana", "3 nuevas en la semana", "1 nueva en la semana",
                  "Disco y Devoto · Juguetes"):
        assert texto in resumen, texto
    assert "Las tres · Juguetes" not in resumen  # en Géant no arrancó: ya estaba
    assert "Juguetes: 30% de descuento los martes con Santander (desde el miércoles 16/12; ya estaba en Géant)" in nota
    juguetes = campana(laminas, "Juguetes: 30% de descuento")
    assert "Nueva en Disco y Devoto" in juguetes and "| Nueva |" not in juguetes
    # La insignia (y la marca del índice): «Nueva» si arrancó en todas sus cadenas; si no, en cuáles.
    assert pg.insignia_nueva({"nueva_en": ["Disco", "Devoto"], "nueva": False}) == "Nueva en Disco y Devoto"
    assert pg.insignia_nueva({"nueva_en": ["Géant"], "nueva": True}) == "Nueva"
    assert pg.insignia_nueva({"nueva_en": [], "nueva": False}) == ""
    # Por cadena: lo que Géant ya tenía no hace viejo lo de Disco.
    comp = pg.comparacion(datos, pg.leer_historial(tmp_path / "historial"))
    estado = pg.estado_en_la_semana(comp, datos)
    filas = {f["clave"]: f for f in pg.filas_de_gdu(datos)}
    assert [estado(filas[k]) for k in ("d1", "v1", "g1")] == ["nueva", "nueva", "estaba"]
    # Y al revés: lo que se fue de una cadena terminó en esa cadena, aunque siga en otra.
    hoy = [f for f in pg.filas_de_gdu(datos) if f["clave"] != "v5"]  # las canastas, hoy solo en Disco
    ref14 = json.loads((tmp_path / "historial" / "2026-12-14.json").read_text(encoding="utf-8"))
    ref14["promos"] += [filas["d5"], filas["v5"]]
    comp = {**comp, "ref": ref14}
    idas = pg.terminaron(comp, {**datos, "promos": hoy}, hoy)
    canastas = next(x for x in idas if "Canastas" in x["titulo"])
    assert canastas["cadenas"] == ["Devoto"]


def test_sin_la_corrida_de_hace_una_semana_lo_dice_y_usa_la_mas_cercana(tmp_path):
    datos = dia_inventado(tmp_path)
    semana_inventada(tmp_path)
    (tmp_path / "historial" / "2026-12-14.json").unlink()
    r, ruta = armar(tmp_path, datos)
    assert r["comparado_con"] == "2026-12-16"
    resumen = textos(ruta)[1]
    assert "No está la corrida de hace una semana (lunes 14/12/2026)" in resumen
    assert "la del miércoles 16/12/2026, la más cercana que hay" in resumen
    # Cyber Lunes no estaba el miércoles: no aparece como que terminó; Black Week sí.
    assert "Black Week" in resumen and "Cyber Lunes" not in resumen


def _dia_leido(fecha, *cadenas_en_error):
    """Un día del historial con una fila de cada cadena de GDU; las de `cadenas_en_error` no se pudieron
    leer (sin filas y en error)."""
    bien = [c for c in pg.GDU if c not in cadenas_en_error]
    estados = _cadenas_ok(*pg.GDU)
    for c in cadenas_en_error:
        estados[c].update(estado=cd.NO_SE_PUDO, detalle="su sitio no contestó")
    return {"fecha": fecha, "cadenas": estados,
            "promos": [_fila(c, f"{fecha}-{c}", f"[Banner] Algo de {c}", imagen_hash="9" * 40) for c in bien]}


def test_contra_que_corrida_se_compara():
    hoy = {"fecha": LUNES, "comparado_con": VIERNES}
    dias = [_dia_leido(f) for f in ("2026-12-11", "2026-12-15", "2026-12-18", "2026-12-21")]
    c = pg.comparacion(hoy, dias)
    assert c["como"] == "semana" and c["fecha"] == "2026-12-15" and not c["exacta"]  # la más cercana al 14
    assert [d["fecha"] for d in c["dias"]] == ["2026-12-18"]  # el de hoy no cuenta
    c = pg.comparacion(hoy, dias + [_dia_leido("2026-12-14")])
    assert c["fecha"] == "2026-12-14" and c["exacta"] and c["sin_comparar"] == []
    assert pg.comparacion(hoy, [_dia_leido("2026-12-13"), _dia_leido("2026-12-15")])["fecha"] == "2026-12-13"  # a igual distancia, la de antes
    assert pg.comparacion(hoy, [])["como"] == "dia"
    assert pg.comparacion({"fecha": LUNES}, None)["como"] is None


def test_un_dia_en_que_no_se_leyo_gdu_no_sirve_para_comparar(tmp_path):
    """Si el lunes anterior las tres de GDU estaban en error, la lámina no puede decir «Nada nuevo en
    Disco, Devoto ni Géant» ni «No se fue ninguna»: se compara con el día más cercano en el que se leyó GDU,
    y lo dice. Un día del historial vacío o roto tampoco sirve."""
    hoy = {"fecha": LUNES, "comparado_con": VIERNES}
    caido = _dia_leido("2026-12-14", *pg.GDU)
    c = pg.comparacion(hoy, [caido, _dia_leido("2026-12-16")])
    assert c["fecha"] == "2026-12-16" and c["descartada"] and not c["exacta"] and c["sin_comparar"] == []
    assert ("La corrida de hace una semana (lunes 14/12/2026) no leyó todo GDU: «Nueva», lo que arrancó y lo que "
            "terminó son contra la del miércoles 16/12/2026, la más cercana en la que se leyó.") == pg.nota_de_la_comparacion(c)
    # Solo ese día: no hay semana; la corrida anterior del día.
    assert pg.comparacion(hoy, [caido])["como"] == "dia"
    for roto in ({"fecha": "2026-12-14", "promos": None, "cadenas": []},
                 {"fecha": "2026-12-14", "promos": [], "cadenas": {}},
                 {"fecha": "2026-12-14", "promos": [{"cadena": "Disco"}], "cadenas": ["Disco"]}):
        assert pg.comparacion(hoy, [roto])["como"] == "dia", roto
    # Si hay un día con las tres, ese; si no, el más cercano con alguna (y la que falta no se compara).
    c = pg.comparacion(hoy, [_dia_leido("2026-12-14", "Géant"), _dia_leido("2026-12-17")])
    assert c["fecha"] == "2026-12-17" and c["sin_comparar"] == []
    c = pg.comparacion(hoy, [_dia_leido("2026-12-14", "Géant"), _dia_leido("2026-12-17", "Disco", "Géant")])
    assert c["fecha"] == "2026-12-14" and c["exacta"] and c["sin_comparar"] == ["Géant"]
    c = pg.comparacion(hoy, [_dia_leido("2026-12-14", "Disco", "Géant")])
    assert c["sin_comparar"] == ["Disco", "Géant"]
    assert pg.nota_de_la_comparacion(c).endswith(
        "Ese día no se pudieron leer Disco y Géant: lo de esas cadenas no se compara.")
    semana = pg.textos_de_la_semana(c)
    assert semana["vacio_arranco"] == "Nada nuevo en Devoto (Disco y Géant no se pudieron comparar)."
    assert semana["vacio_termino"] == "No se fue ninguna (Disco y Géant no se pudieron comparar)."
    # Con las tres caídas en la corrida anterior del día (sin historial): no se sabe nada de la semana.
    datos = dia_inventado(tmp_path)
    datos["sin_comparar"] = list(pg.GDU)
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    assert r["comparacion"] is None and r["comparado_con"] is None
    assert "GDU no se pudo comparar con la corrida del viernes 18/12: no se sabe qué arrancó." in laminas[1]
    assert "Disco, Devoto y Géant no se pudieron comparar con esa corrida." in laminas[1]
    assert "Nada nuevo" not in laminas[1] and "No se fue ninguna" not in laminas[1]
    assert all("Nueva" not in x for x in laminas[2:]) and "nuevas" not in laminas[0]


def test_la_cadena_que_no_se_leyo_ese_dia_no_se_compara(tmp_path, capsys):
    """Una sola cadena caída el lunes anterior (y ningún día con las tres): su tarjeta no dice «1 nueva en
    la semana», lo suyo no arrancó ni terminó y la lámina dice que no se pudo comparar."""
    dia_inventado(tmp_path)
    semana_inventada(tmp_path)
    for ruta in (tmp_path / "historial").glob("*.json"):
        d = json.loads(ruta.read_text(encoding="utf-8"))
        d["promos"] = [f for f in d["promos"] if f["cadena"] != "Géant"]
        d["cadenas"]["Géant"].update(estado=cd.NO_SE_PUDO, detalle="su sitio no contestó")
        ruta.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert pg.main(["--dia", str(tmp_path / f"campanas_{LUNES}.json"), "--sin-red"]) == 0
    assert "comparada con el 2026-12-14 (sin comparar: Géant)" in capsys.readouterr().out
    ruta = tmp_path / f"campanas_gdu_{LUNES}.pptx"
    laminas = textos(ruta)
    assert "(sin contar Géant, que no se pudo comparar)" in laminas[0]
    resumen = laminas[1]
    assert "Ese día no se pudo leer Géant: lo de esa cadena no se compara." in resumen
    assert "Géant | 6 campañas | no se pudo comparar" in resumen.replace("  ", " ")
    assert "Cyber Lunes" not in resumen and "Textil verano" not in resumen
    assert "Black Week" in resumen  # Disco y Devoto sí se comparan
    assert "Nueva" not in campana(laminas, "Textil verano") and "Nueva" in campana(laminas, "Coca-Cola: 2,25 L a $129")
    # Juguetes llegó a Disco y Devoto; en Géant ya estaba hace una semana (no se pudo comparar): la lista
    # nombra solo las cadenas donde se vio que arrancó, no «Las tres».
    assert "Disco y Devoto · Juguetes" in resumen and "Las tres · Juguetes" not in resumen
    assert "Nueva en Disco y Devoto" in campana(laminas, "Juguetes: 30% de descuento")


def test_con_dos_cadenas_sin_comparar_no_dice_las_tres(tmp_path):
    """Devoto y Géant caídas el día de referencia (rev_v4/semana/devoto_y_geant_caidas_el_14): Juguetes es
    nueva solo en Disco. Antes salía «Las tres · Juguetes…» con la insignia «Nueva», aunque en Géant ya
    estaba (con el historial completo no es nueva)."""
    datos = dia_inventado(tmp_path)
    semana_inventada(tmp_path)
    for fecha in ("2026-12-14", "2026-12-16", "2026-12-18"):
        ruta = tmp_path / "historial" / f"{fecha}.json"
        d = json.loads(ruta.read_text(encoding="utf-8"))
        d["promos"] = [f for f in d["promos"] if f["cadena"] not in ("Devoto", "Géant")]
        for c in ("Devoto", "Géant"):
            d["cadenas"][c].update(estado=cd.NO_SE_PUDO, detalle="su sitio no contestó")
        ruta.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    assert "(sin contar Devoto y Géant, que no se pudieron comparar)" in laminas[0]
    resumen = laminas[1]
    assert "Disco · Juguetes" in resumen and "Las tres · Juguetes" not in resumen
    juguetes = campana(laminas, "Juguetes: 30% de descuento")
    assert "Nueva en Disco" in juguetes and "| Nueva |" not in juguetes
    # Las bases de los lunes (las tres) estaban en Disco: no arrancaron en ningún lado.
    assert "Lunes de diciembre" not in resumen


def test_la_cadena_que_no_se_leyo_hoy_no_cuenta_cero_nuevas(tmp_path):
    """Si la que no se pudo leer es la de HOY (no la de referencia), su tarjeta no dice «0 nuevas en la
    semana» y «No se fue ninguna» / «Nada nuevo» la nombran: lo suyo sale de las otras fuentes."""
    datos = dia_inventado(tmp_path)
    semana_inventada(tmp_path)
    datos["promos"] = [f for f in datos["promos"] if f["cadena"] != "Géant" or "Bases" in f.get("origen", "")]
    datos["cadenas"]["Géant"].update(estado=cd.NO_SE_PUDO, detalle="su sitio no contestó")
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    resumen = laminas[1].replace("  ", " ")
    assert "Géant | 1 campaña | no se pudo leer hoy" in resumen  # (las bases de los lunes, de las tres)
    assert "0 nuevas" not in resumen
    assert "(sin contar Géant, que no se pudo leer hoy)" in laminas[0]
    assert "No se pudo leer hoy: Géant (su sitio no contestó)" in resumen
    comp = pg.comparacion(datos, pg.leer_historial(tmp_path / "historial"))
    semana = pg.textos_de_la_semana(comp, ["Géant"])
    assert semana["vacio_arranco"] == "Nada nuevo en Disco ni Devoto (Géant no se pudo leer hoy)."
    assert semana["vacio_termino"] == "No se fue ninguna (Géant no se pudo leer hoy)."
    semana = pg.textos_de_la_semana({**comp, "sin_comparar": ["Devoto"]}, ["Géant"])
    assert semana["vacio_termino"] == "No se fue ninguna (Devoto no se pudo comparar; Géant no se pudo leer hoy)."
    semana = pg.textos_de_la_semana(comp, list(pg.GDU))
    assert semana["nada"] and semana["sin_arranco"] == (
        "Disco, Devoto y Géant no se pudieron leer hoy: no se sabe qué arrancó.")


def test_lejos_de_la_semana_lo_dice_la_lista(tmp_path):
    """Con el 14/12 sin Géant y el 07/12 completo, se compara con el 14/12 (Disco y Devoto contra hace una
    semana, mejor que las tres contra hace dos). Si igual se compara con otro día, la lista no se llama «en
    la semana»: dice desde cuándo."""
    hoy = {"fecha": LUNES, "comparado_con": VIERNES}
    c = pg.comparacion(hoy, [_dia_leido("2026-12-07"), _dia_leido("2026-12-14", "Géant")])
    assert c["fecha"] == "2026-12-14" and c["exacta"] and c["sin_comparar"] == ["Géant"]
    # Cerca (hasta tres días), el día con las tres gana; lejos, el más cercano.
    c = pg.comparacion(hoy, [_dia_leido("2026-12-12"), _dia_leido("2026-12-14", "Géant")])
    assert c["fecha"] == "2026-12-12" and c["sin_comparar"] == []
    c = pg.comparacion(hoy, [_dia_leido("2026-12-04"), _dia_leido("2026-12-09", "Géant")])
    assert c["fecha"] == "2026-12-09"
    assert pg.en_que_lapso(c) == " desde el miércoles 09/12" and pg.en_que_lapso(c, corto=True) == " desde el 09/12"
    assert pg.en_que_lapso({"como": "semana", "exacta": True, "fecha": "2026-12-14"}) == " en la semana"
    datos = dia_inventado(tmp_path)
    semana_inventada(tmp_path)
    (tmp_path / "historial" / "2026-12-14.json").unlink()
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    assert "arrancaron desde el miércoles 16/12" in laminas[0]
    for texto in ("Arrancaron desde el miércoles 16/12", "Terminaron desde el miércoles 16/12", "nuevas desde el 16/12"):
        assert texto in laminas[1], texto
    assert "en la semana" not in laminas[1]


def test_lo_que_termino_lleva_el_titulo_de_su_lamina(tmp_path):
    """En «Terminaron en la semana», el banner de Mastercard con sus bases dice «Envio Gratis con
    Mastercard» (como decía su lámina), no «Mastercard»."""
    datos = dia_inventado(tmp_path)
    semana_inventada(tmp_path)
    ruta14 = tmp_path / "historial" / "2026-12-14.json"
    d = json.loads(ruta14.read_text(encoding="utf-8"))
    d["promos"] += [
        _fila("Disco", "mc-b", "[Banner] Mastercard", imagen_hash="c3" * 20, posicion="Carrusel principal 1/8", orden=1),
        _fila("Disco", "mc-e", "Envio Gratis con Mastercard: Envío gratis en compras web realizadas con pago online "
              "utilizando tarjetas Mastercard. Mínimo de compra: $600. El beneficio se aplicará automáticamente.",
              origen="Bases y condiciones", desde="2026-11-13", hasta="2026-12-20")]
    ruta14.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    r, ruta = armar(tmp_path, datos)
    resumen = textos(ruta)[1]
    assert "Disco · Envio Gratis con Mastercard" in resumen and "Disco · Mastercard" not in resumen


# ── Los índices ───────────────────────────────────────────────────────────────

def test_una_parte_de_una_o_dos_campanas_va_sin_indice(tmp_path):
    """Una lámina de índice para una sola campaña (Canasta del Ahorro, en Devoto) es un salto vacío al
    proyectar: la parte de una o dos campañas va directo a sus láminas, y la cabecera dice de qué parte son."""
    assert [pg.paginas_del_indice(n) for n in (1, 2, 3, 16, 17)] == [0, 0, 1, 1, 2]
    promos = [_fila("Devoto", "d1", "[Banner] Canasta del Ahorro", posicion="Banner de portada 5", orden=105),
              *[_fila("Géant", f"g{i}", f"[Banner] Campaña de Géant {i}", posicion=f"Banner de portada {i}", orden=100 + i)
                for i in range(1, 4)]]
    r, ruta = armar(tmp_path, {"fecha": LUNES, "comparado_con": None, "promos": promos, "cadenas": _cadenas_ok(*pg.GDU)})
    laminas = textos(ruta)
    # (Sin nada con qué comparar, el resumen y lo que se destaca van en una sola lámina: la tapa y esa.)
    assert r["laminas"] == len(laminas) == 2 + 1 + 4  # el índice de Géant, ninguno de Devoto
    assert "Solo en Devoto" in laminas[2] and "Canasta del Ahorro" in laminas[2] and "Qué tan fuerte" in laminas[2]
    assert "Solo en Géant" in laminas[3] and "Qué tan fuerte" not in laminas[3]  # el índice de Géant
    assert "Solo en Géant" not in laminas[4]  # con índice, la cabecera no lo repite


def test_un_indice_largo_sigue_en_otra_lamina(tmp_path):
    """Nunca «y N más» sin dónde verlas: las que no entran siguen en otra lámina de índice, y cada renglón
    lleva a la lámina de su campaña."""
    promos = [_fila("Géant", f"g{i}", f"[Banner] Campaña número {i:02d}", posicion=f"Banner de portada {i + 1}",
                    orden=100 + i, imagen_hash=f"{i + 1:040x}") for i in range(40)]
    datos = {"fecha": LUNES, "comparado_con": None, "promos": promos, "cadenas": {}}
    r, ruta = armar(tmp_path, datos)
    laminas = textos(ruta)
    paginas = pg.paginas_del_indice(40)
    # (Sin nada con qué comparar: la tapa y el resumen del día, con lo que se destaca.)
    assert paginas == 3 and r["laminas"] == len(laminas) == 2 + paginas + 40
    indices = laminas[2:2 + paginas]
    assert "Géant · sigue el índice (2 de 3)" in indices[1] and "Géant · sigue el índice (3 de 3)" in indices[2]
    for i in range(40):
        assert sum(f"Campaña número {i:02d}" in x for x in indices) == 1, i
    assert not any("más" in x for x in indices)
    prs = Presentation(str(ruta))
    for s in list(prs.slides)[2:2 + paginas]:
        for f in s.shapes:
            if f.has_text_frame and "Campaña número" in f.text_frame.text:
                destino = f.click_action.target_slide
                assert f.text_frame.text.strip() in " ".join(x.text_frame.text for x in destino.shapes if x.has_text_frame)


# ── Textos raros ──────────────────────────────────────────────────────────────

def test_los_caracteres_que_no_van_en_un_xml_no_tiran_la_presentacion(tmp_path):
    """U+FFFE, U+FFFF y un surrogate suelto (un JSON con «\\ud83c» sin su pareja) no van en un XML: antes
    tiraban la presentación entera. Se sacan y la lámina sale igual."""
    datos = dia_inventado(tmp_path)
    datos["promos"][0]["promo"] = "[Banner] Juguetes\ufffe: 30%\uffff de descuento \ud83c los martes"
    datos["promos"][0]["productos"][0]["nombre"] = "Bicicleta \ud83c\ufffe rodado 12"
    datos["promos"][6]["tipo"] = "Pauta \uffff de una marca"
    r, ruta = armar(tmp_path, datos)
    with zipfile.ZipFile(ruta) as z:
        for n in z.namelist():
            if n.endswith(".xml"):
                texto = z.read(n).decode("utf-8")
                assert "\ufffe" not in texto and "\uffff" not in texto
    todo = " ".join(textos(ruta))
    assert "Juguetes: 30% de descuento los martes" in todo and "Bicicleta rodado 12" in todo
    assert "Pauta de una marca" in todo


def test_un_caracter_de_control_en_un_link_no_tira_la_presentacion(tmp_path):
    """Un carácter de control (U+0000–U+001F, menos el tab y los saltos de línea) en un link tiraba la
    presentación entera («All strings must be XML compatible»): python-pptx no lo escapa en un link."""
    datos = dia_inventado(tmp_path)
    datos["promos"][0]["link"] = "https://www.disco.com.uy/productos/landing/GR_COL_1\x01?utm=\x1finterno"
    datos["promos"][6]["productos"][0]["nombre"] = "Refresco\x0b Coca-Cola\x00 Sabor Original 2,25 L"
    datos["promos"][6]["tipo"] = "Pauta\x07 de una marca: Coca-Cola"
    r, ruta = armar(tmp_path, datos)
    s = lamina_de(ruta, "Juguetes: 30% de descuento los martes")
    assert "https://www.disco.com.uy/productos/landing/GR_COL_1?utm=interno" in [
        f.click_action.hyperlink.address for f in s.shapes if f.click_action.hyperlink.address]
    todo = " ".join(textos(ruta))
    assert "Refresco Coca-Cola Sabor Original 2,25 L" in todo and "Pauta de una marca: Coca-Cola" in todo
    with zipfile.ZipFile(ruta) as z:
        assert not any("\x01" in z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".rels"))


def test_un_link_con_espacios_va_escapado(tmp_path):
    """Géant publica «…?utmi_pc=mujer -textil_b4»: el link del botón va con el espacio escapado («%20»), que
    algún visor no abre un link con un espacio. En las notas, tal cual."""
    assert pg.url_para_link("https://www.geant.com.uy/textiles?utmi_pc=mujer -textil_b4") == \
        "https://www.geant.com.uy/textiles?utmi_pc=mujer%20-textil_b4"
    ya = "https://www.geant.com.uy/a%20b?x=1&y=2#z"
    assert pg.url_para_link(ya) == ya  # lo que ya viene escapado, igual
    datos = dia_inventado(tmp_path)
    datos["promos"][0]["link"] = "https://www.disco.com.uy/productos/landing/GR_COL_1?utmi_pc=mujer -textil_b4"
    r, ruta = armar(tmp_path, datos)
    s = lamina_de(ruta, "Juguetes: 30% de descuento los martes")
    links = [f.click_action.hyperlink.address for f in s.shapes if f.click_action.hyperlink.address]
    assert "https://www.disco.com.uy/productos/landing/GR_COL_1?utmi_pc=mujer%20-textil_b4" in links
    assert not any(" " in x for x in links)
    assert "utmi_pc=mujer -textil_b4" in s.notes_slide.notes_text_frame.text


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


def test_el_catalogo_sin_banner_lleva_su_tapa(tmp_path):
    """«Catálogo de Fidelidad» y «Puntaje Extra» (15/12) salían con el recuadro vacío, aunque la fila trae la
    URL de la tapa (en el CDN de GDU): no tiene huella porque no es un banner de la portada, y la plataforma
    no la guarda. Se baja de la cadena como un banner que falta y va en la lámina."""
    tapa = "https://admincms.blob.core.windows.net/strapi-uploads-gdu/assets/catalogo_fidelidad_2026_6a78ef68eb.jpg"
    filas = [_fila(c, f"f{i}", "Catálogo «Catálogo de Fidelidad»", tipo="Campaña de la cadena", desde="2026-06-01",
                   hasta="2027-06-01", origen="Catálogo / folleto", imagen=tapa,
                   fuente="https://player.flipsnack.com/?hash=FIDELIDAD") for i, c in enumerate(pg.GDU)]
    clave = pg.clave_de_tapa(filas[0])
    assert clave.startswith("tapa-") and not pg.HUELLA.match(clave) and pg.clave_de_imagen(filas[0]) == clave
    assert pg.clave_de_tapa({**filas[0], "imagen": "https://otro.sitio.test/x.jpg"}) == ""  # solo del CDN de GDU
    assert pg.clave_de_tapa(_fila("Disco", "b", "[Banner] X", imagen=tapa)) == ""            # un banner, su huella
    pedidos = []

    class _R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def abrir(req, timeout=None):
        pedidos.append(req.full_url)
        buf = io.BytesIO()
        Image.new("RGB", (419, 595), (30, 60, 140)).save(buf, "JPEG")
        return _R(buf.getvalue())

    datos = {"fecha": LUNES, "comparado_con": None, "promos": filas, "cadenas": _cadenas_ok(*pg.GDU)}
    r, ruta = armar(tmp_path, datos, bajar=lambda f, c, ya: pg.bajar_de_la_cadena(f, c, ya, abrir=abrir))
    assert pedidos == [tapa]  # una vez: es la misma tapa en las tres
    lamina = campana(textos(ruta), "Catálogo de Fidelidad")
    assert "Sin imagen" not in lamina and "Catálogo «Catálogo" not in lamina
    s = lamina_de(ruta, "Catálogo de Fidelidad")
    fotos = [f for f in s.shapes if f.shape_type == 13]
    assert len(fotos) == 1 and fotos[0].height > fotos[0].width  # la tapa, vertical, a lo alto
    # La tapa no es un banner: la tapa no cuenta en «con banner».
    assert r["con_banner"] == 0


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
    semana_inventada(tmp_path)
    assert pg.es_lunes(LUNES) and not pg.es_lunes(VIERNES)
    assert pg.main(["--dia", str(tmp_path / f"campanas_{LUNES}.json"), "--sin-red"]) == 0
    salida = capsys.readouterr().out
    assert salida.startswith("=== Presentación de GDU: 11 campañas (7 con banner, 16 filas del Excel) en 15 láminas")
    assert "comparada con el 2026-12-14" in salida  # leyó historial/ de la carpeta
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
    assert pg.hasta_dicho(None, LUNES) == (None, False)
    assert pg.fecha_dicha(LUNES) == "lunes 21/12/2026"
    assert pg.titulo_de("[Banner] mujer (lleva a: Novedades Verano)")[0] == "Mujer (lleva a: Novedades Verano)"
    # En la misma cadena, «y»; el « · » queda para separar una cadena de otra.
    assert pg.donde_dicho("Carrusel principal 2/9; Banner de portada 3", junto=True) == \
        "Carrusel principal, lugar 2 de 9 y banner de portada 3"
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


def test_un_banner_lento_o_cortado_no_corta_la_bajada(tmp_path):
    """urllib no envuelve en URLError un TimeoutError, un RemoteDisconnected o un IncompleteRead: cada uno
    cuenta como una falla y la bajada sigue (hasta tres seguidas)."""
    from test_campanas_plataforma import _cliente

    dia_inventado(tmp_path)
    for h in (H_TRES, H_COCA, H_VINO, H_TELE, H_CANASTA, H_LARGO):
        (tmp_path / "banners_gdu" / f"{h}.jpg").unlink()
    p, falsa = _cliente({
        ("GET", f"/campanas/secciones?fecha={LUNES}"): TimeoutError("lento"),
        ("GET", f"/campanas/banners/{H_TRES}"): TimeoutError("lento"),
        ("GET", f"/campanas/banners/{H_COCA}"): b"coca",
        ("GET", f"/campanas/banners/{H_VINO}"): http.client.RemoteDisconnected("cortó"),
        ("GET", f"/campanas/banners/{H_TELE}"): ConnectionResetError("cortó"),
        ("GET", f"/campanas/banners/{H_CANASTA}"): http.client.IncompleteRead(b"")})
    r = p.para_la_presentacion(LUNES, tmp_path / f"campanas_{LUNES}.json", tmp_path)
    assert r["secciones"] is False and r["banners_bajados"] == 1 and r["fallaron"] == 6
    assert (tmp_path / "banners_gdu" / f"{H_COCA}.jpg").read_bytes() == b"coca"
    banners = [x[1] for x in falsa.pedidos if x[1].startswith("/campanas/banners/")]
    assert len(banners) == 5 and f"/campanas/banners/{H_LARGO}" not in banners  # tres seguidas: no insiste


# ── La skill ──────────────────────────────────────────────────────────────────

def test_la_skill_arma_la_presentacion_los_lunes_y_manda_el_link_de_mi_competencia():
    skill = SKILL.read_text(encoding="utf-8")
    antes_de_los_dominios = skill.split("## Los dominios de la nube", 1)[0]
    assert "presentacion_gdu.py" in antes_de_los_dominios
    assert "$S/venv/bin/python $D/presentacion_gdu.py" in skill
    assert "campanas_gdu_$F.pptx" in skill and '"${ADJ[@]}"' in skill
    assert "https://core-tienda.vercel.app/mi-competencia" in skill
    assert "marketing-tienda.vercel.app" not in skill
    # El 21/12 es la primera vez: nada de «como todos los lunes».
    assert "Como todos los lunes" not in skill and "como todos los lunes" not in skill
    # La línea de Mi competencia nombra el botón y dice qué hacer si no puede entrar.
    linea = next(x for x in skill.splitlines() if "core-tienda.vercel.app/mi-competencia" in x)
    assert "«Armar mi perfil»" in linea and "pedíselo a Ivan" in linea
    # La línea del mail depende de la misma prueba que el adjunto, y el caso de «sale con 0 sin archivo».
    assert '[ -f $S/campanas_gdu_$F.pptx ] && echo "VA" || echo "NO VA"' in skill
    assert "Hoy no hay campañas de Disco, Devoto ni Géant" in skill and "Sale con 0 sin archivo" in skill
    assert "con la presentación de GDU" in skill
    # La línea de `VA` no promete lo que la presentación no trae: el final depende de con qué se comparó
    # (lo que dice la última línea del script).
    va = skill.split("- `VA`:", 1)[1].split("- `NO VA`", 1)[0]
    for texto in ("comparada con el AAAA-MM-DD", "lo que arrancó y terminó en", "(sin el historial de la semana)",
                  "no se sabe qué terminó", "sin corrida anterior para comparar", "(sin comparar: Géant)"):
        assert texto in va, texto
    # Si los adjuntos pesan mucho, primero se saca el .pptx (si no, el mismo bloque lo vuelve a sumar).
    fila = next(x for x in skill.splitlines() if x.startswith("| `Los adjuntos pesan"))
    assert "mv $S/campanas_gdu_$F.pptx" in fila and fila.index("mv $S/") < fila.index("mismo bloque del mail")
    # El paso nuevo no quedó adentro del bloque de ejemplo de los aprendizajes.
    bloques = antes_de_los_dominios.split("```")
    assert not any("presentacion_gdu.py" in b for b in bloques[1::2] if b.startswith("markdown"))
    sh = (CAMPANAS / "campanas_del_dia.sh").read_text(encoding="utf-8")
    assert "python-pptx" in sh and " presentacion " in sh


def _bash() -> str | None:
    bash = shutil.which("bash")
    return None if not bash or "system32" in bash.lower() else bash


@pytest.mark.skipif(_bash() is None, reason="sin bash")
@pytest.mark.parametrize("fecha,archivo,va", [("2026-12-21", True, True), ("2026-12-21", False, False),
                                               ("2026-12-22", True, False)])
def test_el_asunto_y_el_adjunto_salen_de_la_misma_prueba(tmp_path, fecha, archivo, va):
    """El bloque del mail de la skill, corrido tal cual (hasta antes de mandar): el lunes con la
    presentación, el asunto la nombra y va adjunta; sin el archivo o otro día, ninguna de las dos."""
    skill = SKILL.read_text(encoding="utf-8")
    bloque = next(b for b in skill.split("```")[1::2] if "ADJ=(--adjunto" in b)
    lineas = bloque.split("\n")[1:]
    calculo = "\n".join(lineas[:next(i for i, x in enumerate(lineas) if x.strip() == "fi") + 1])
    (tmp_path / "s").mkdir()
    if archivo:
        (tmp_path / "s" / f"campanas_gdu_{fecha}.pptx").write_bytes(b"PK")
    guion = tmp_path / "mail.sh"
    guion.write_text(f'S="{(tmp_path / "s").as_posix()}"; F="{fecha}"\n{calculo}\nprintf "%s\\n" "$ASUNTO" "${{ADJ[@]}}"\n',
                     encoding="utf-8", newline="\n")
    r = subprocess.run([_bash(), str(guion)], capture_output=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    assert ("con la presentación de GDU" in r.stdout) == va
    assert ("campanas_gdu_" in r.stdout) == va
    assert f"campanas_{fecha}.xlsx" in r.stdout
