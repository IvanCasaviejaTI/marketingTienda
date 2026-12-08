"""Relacionar todos los productos sin la planilla de pricing (Ivan,
07/12/2026: «hacé de cuenta que la biblia no existe»).

Los casos son los errores de verdad de la medición del 07/12/2026 (la crema
de leche que se confundía con el dulce de leche, la Schofferhofer de pomelo
con la de piña…): lo que se contradice no puede ser el mismo producto; con el
mismo puntaje gana el nombre más parecido; el código de barras de verdad de
Ta-Ta; la huella de la foto, que confirma sin Doña Tina; y la ficha que sale
de la corrida (ficha.xlsx y ficha.jsonl). Nada sale a internet.
"""
import io
import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from app.services import relacionados as r
from app.services.scraper import tata_graphql as tata

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cruce_masivo as cm  # noqa: E402
import relacionar_todo as rt  # noqa: E402


# ── Lo que no puede ser el mismo ─────────────────────────────────────────────

def test_lo_que_se_contradice_no_es_el_mismo():
    assert r.choques("Crema de Leche COLONIAL 500 g", "Dulce De Leche Colonial 500 G") == ["tipo"]
    assert r.choques("Cerveza SCHOFFERHOFER Pomelo 500 ml", "Cerveza Schofferhofer Piña 500ml") == ["sabor"]
    assert r.choques("Leche CONAPROLE Descremada 1 L", "Leche Conaprole Entera 1 L") == ["leche"]
    assert r.choques("Agua SALUS con gas 2 L", "Agua Salus sin gas 2 L") == ["gas"]
    assert r.choques("Vino SANTA TERESA Rosado Dulce Tetra 1 L", "Vino Santa Teresa Blanco Tetra 1Lt") == ["color_vino"]
    assert r.choques("Jugo CONAPROLE sabor Naranja 1 L", "Jugo Conaprole Naranja-Zanahoria Slim 1Lt .") == ["sabor"]
    # La cerveza sin alcohol es otra variante.
    assert r.variantes("Cerveza PILSEN Botella 960 ml") != r.variantes("Cerveza Pilsen 0% Sin Alcohol Botella 960 Ml")
    # Lo que es el mismo, aunque se escriba distinto, no choca.
    assert r.choques("Agua SALUS sin gas 6.25 L", "Agua Mineral Salus Sin Gas Bidón 6,25 L") == []
    assert r.choques("COCA-COLA Original Retornable 2 L", "Coca Cola Retornable 2 L - Incluye Envase") == []


def test_si_choca_no_es_la_misma_variante():
    ti = {"nombre": "Crema de Leche COLONIAL 500 g", "marca": "Colonial", "precio": 120}
    otro = {"nombre": "Dulce De Leche Colonial 500 G", "marca": "Colonial", "precio": 118}
    detalle = r.puntaje(ti, otro)["detalle"]
    assert detalle["choca"] == ["tipo"] and detalle["variante"] is False
    # Y no llega a Doña Tina como el mismo.
    assert cm._distintos("Crema de Leche COLONIAL 500 g", "Dulce De Leche Colonial 500 G")


def test_retornable_y_sin_lactosa_como_lo_dice_ta_ta():
    assert r.variantes("Cerveza Corona 330 Ml - Incluye Envase") == r.variantes("Cerveza CORONA Botella Retornable 330 ml")
    assert r.variantes("Leche Conaprole UHT Descremada 0% Lactosa 1 L") == r.variantes(
        "Leche Descremada CONAPROLE Deslactosada 1 L")


def test_el_tamano_ayuda_a_encontrar_candidatos():
    """El bidón Salus de GDU solo compartía «agua» y «salus» con el de
    Tienda: sin el tamaño quedaba atrás de las otras Salus."""
    otras = [{"tienda": "Disco", "sku": str(i), "nombre": f"Agua Mineral Natural SALUS sin Gas {t}",
              "barcode": None, "precio": 50} for i, t in enumerate(["500 ml", "600 ml", "1 L", "1.5 L", "2.25 L"] * 10)]
    bidon = {"tienda": "Disco", "sku": "590674", "nombre": "Agua SALUS bidón 6.25 L", "barcode": None, "precio": 149}
    idx = cm.Indice(otras + [bidon])
    elegidos = idx.candidatos("GDU", "Agua Mineral Natural SALUS sin Gas 6.25 L", "Salus", None, tope=5)
    assert "590674" in {idx.pubs[i]["sku"] for i in elegidos}
    assert cm.tokens_de_tamano("Agua SALUS bidón 6.25 L") == ["#ml6250"]


def test_con_el_mismo_puntaje_gana_el_nombre_mas_parecido():
    def c(total, nombre):
        return {"total": total, "detalle": {"nombre": nombre, "codigo": None, "tamano": True, "faltan": []}}
    estado, cands = cm.clasificar([c(90, 70), c(90, 95)])
    assert estado == "dudoso" and [x["detalle"]["nombre"] for x in cands] == [95, 70]


# ── El código de barras de Ta-Ta ─────────────────────────────────────────────

def test_el_codigo_de_ta_ta_es_el_de_su_catalogo():
    # Su «barcode» es su número propio; el de verdad viene en «ean».
    assert cm.codigo_de({"tienda": "Ta-Ta", "barcode": "1000049010", "ean": "7730197001377"}) == "7730197001377"
    assert cm.codigo_de({"tienda": "Ta-Ta", "barcode": "7730197001377"}) is None
    assert cm.codigo_de({"tienda": "Disco", "barcode": "7730197001377"}) == "7730197001377"
    # Los internos de Ta-Ta (0000…) no cruzan con nadie.
    assert cm.codigo_cruzable("0000000016605") is None


class _Respuesta:
    def __init__(self, datos, estado=200):
        self.datos, self.status_code = datos, estado

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self.datos


class _Sesion:
    def __init__(self):
        self.pedidos = []

    def get(self, url, params=None, timeout=None):
        skus = [v.split(":")[1] for k, v in params if k == "fq"]
        self.pedidos.append(skus)
        return _Respuesta([{"items": [{"itemId": s, "ean": f"77{s.zfill(11)}"} for s in skus if s != "3"]}])


def test_codigos_de_barras_de_ta_ta_de_a_50():
    sesion = _Sesion()
    codigos = tata.codigos_de_barras([str(i) for i in range(1, 121)] + ["1"], pausa=0, sesion=sesion)
    assert [len(p) for p in sesion.pedidos] == [50, 50, 20]
    assert codigos["1"] == "7700000000001"
    assert "3" not in codigos and len(codigos) == 119


# ── La huella de la foto ─────────────────────────────────────────────────────

def _jpeg(semilla, lado=300, margen=0):
    """Una «foto» de producto: formas de colores sobre blanco (siempre las
    mismas para la misma semilla), con el margen blanco que se le pida."""
    rnd = random.Random(semilla)
    img = Image.new("RGB", (lado, lado), "white")
    d = ImageDraw.Draw(img)
    for _ in range(25):
        x0, y0 = rnd.random() * 0.8, rnd.random() * 0.8
        w, h = rnd.random() * 0.3 + 0.05, rnd.random() * 0.3 + 0.05
        d.ellipse([x0 * lado, y0 * lado, (x0 + w) * lado, (y0 + h) * lado],
                  fill=tuple(rnd.randrange(0, 220) for _ in range(3)))
    if margen:
        con_margen = Image.new("RGB", (lado + 2 * margen, lado + 2 * margen), "white")
        con_margen.paste(img, (margen, margen))
        img = con_margen
    salida = io.BytesIO()
    img.save(salida, "JPEG", quality=85)
    return salida.getvalue()


def test_la_misma_foto_aunque_cambie_el_tamano_y_el_margen():
    a = r.huella_de_foto(_jpeg(1))
    b = r.huella_de_foto(_jpeg(1, lado=600, margen=80))
    c = r.huella_de_foto(_jpeg(2))
    assert a is not None and r.misma_foto(a, b) is True
    assert r.misma_foto(a, c) is False
    assert r.huella_de_foto(b"no es una foto") is None and r.misma_foto(a, None) is None


def test_la_huella_confirma_solo_con_el_mismo_codigo_tamano_y_variante():
    def cand(**detalle):
        return {"detalle": {"codigo": True, "tamano": True, "variante": True, "choca": [], **detalle}}
    huella = r.huella_de_foto(_jpeg(1))
    otra = r.huella_de_foto(_jpeg(2))
    candidatos = [cand(), cand(codigo=None), cand(tamano=False), cand(choca=["sabor"]), cand()]
    confirmados = cm.confirmar_con_huella(candidatos, huella, [huella, huella, huella, huella, otra])
    assert list(confirmados) == [0] and confirmados[0]["huella"] is True
    # En las propuestas va como «foto».
    fila = {"sku": "306915", "nombre": "Coca", "cadenas": {"Ta-Ta": {"estado": "dudoso", "candidatos": [{
        "ref": "Ta-Ta:6087", "tienda": "Ta-Ta", "sku": "6087", "nombre": "Coca Cola", "total": 95,
        "detalle": {"codigo": True}, "url": "https://x/p", "ean": "7730197001377"}]}}}
    ia = {"veredictos": [{"ref": "Ta-Ta:6087", **confirmados[0]}]}
    (prop,) = cm.relaciones_de(fila, ia)
    assert (prop["como"], prop["id_cadena"], prop["barcode"]) == ("foto", "6087", "7730197001377")


# ── La ficha de la corrida ───────────────────────────────────────────────────

def test_la_ficha_de_la_corrida(tmp_path, monkeypatch):
    from openpyxl import load_workbook

    from app.services import productos_ti as ti

    feed = ('id;title;price;sale_price;image_link;gtin;brand\r\n'
            '306915;"COCA-COLA Original Retornable 2 L";"UYU 142";;;7730197001377;"Coca-Cola"\r\n')
    cat = ti.leer_catalogo(io.StringIO(feed, newline=""))
    monkeypatch.setattr(rt, "leer_tienda", lambda carpeta: (cat, {}))
    props = [
        {"ti_sku": "306915", "ti_nombre": "COCA-COLA", "grupo": "GDU", "cadena": t, "id_cadena": "590674",
         "nombre": "Coca-Cola 2 L", "url": f"https://{t}/p", "barcode": None, "como": "ia", "coincidencia": 95}
        for t in ("Disco", "Devoto", "Geant")
    ] + [{"ti_sku": "306915", "ti_nombre": "COCA-COLA", "grupo": "Ta-Ta", "cadena": "Ta-Ta", "id_cadena": "6087",
          "nombre": "Coca Cola", "url": "https://tata/p", "barcode": "7730197001377", "como": "foto",
          "coincidencia": 97}]
    (tmp_path / "propuestas.jsonl").write_text("\n".join(json.dumps(p) for p in props), encoding="utf-8")
    assert rt.ficha(tmp_path) == 0
    hoja = list(load_workbook(tmp_path / "ficha.xlsx")["Ficha"].iter_rows(values_only=True))
    assert hoja[0][:5] == ("SKU Tienda Inglesa", "Producto", "Código de barras", "GDU (Disco, Devoto, Géant)", "Ta-Ta")
    assert hoja[1][:5] == ("306915", "COCA-COLA", "7730197001377", "590674", "6087")
    # ficha.jsonl: lo que se carga en Core Tienda, GDU una sola vez.
    lineas = [json.loads(x) for x in (tmp_path / "ficha.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(x["cadena"], x["id_cadena"], x["como"]) for x in lineas] == [("Disco", "590674", "ia"), ("Ta-Ta", "6087", "foto")]
    por_sku, malas = r.propuestas_por_producto((tmp_path / "ficha.jsonl").read_text(encoding="utf-8"))
    assert malas == 0 and len(por_sku["306915"]) == 2
