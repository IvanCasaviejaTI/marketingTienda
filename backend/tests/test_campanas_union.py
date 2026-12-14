"""Campañas de la competencia: el banner y las bases de la misma campaña van en una sola fila,
«Nuevas hoy» contra la corrida anterior (sin inflarse cuando una cadena no se pudo leer) y las
columnas y hojas del Excel. Sin red (backend/scripts/campanas/campanas_del_dia.py)."""
import datetime as dt
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "campanas"))
import campanas_del_dia as cd  # noqa: E402

HOY = dt.date(2026, 12, 7)
SANTANDER = "https://www.santander.com.uy/bases-y-condiciones-de-promociones"


def _items():
    bases = cd.item("Disco", "bases", "Lunes de diciembre Santander",
                    texto="Todos los lunes de diciembre 15% de descuento con tarjetas de crédito Santander y 20% "
                          "con Hipermas. Válido del 01/12/2026 al 31/12/2026.",
                    resumen="Lunes de diciembre: 15% de descuento con Santander y 20% con Hipermas.",
                    desde=dt.date(2026, 12, 1), hasta=dt.date(2026, 12, 31), vig_origen="texto",
                    fuente=SANTANDER, nota="Bases publicadas por Santander")
    banner = cd.item("Disco", "banner", "Santander lunes", descriptor="Santander lunes",
                     imagen="https://cdn.ejemplo.test/todos_los_lunes.webp",
                     link="https://www.disco.com.uy/productos/landing/GR_COL_1",
                     posicion="Carrusel principal 1/11", orden=1, fuente="https://www.disco.com.uy/")
    otro = cd.item("Disco", "banner", "Juguetes de Navidad", descriptor="Juguetes de Navidad",
                   imagen="https://cdn.ejemplo.test/juguetes.webp", link="https://www.disco.com.uy/landing/juguetes",
                   posicion="Carrusel principal 2/11", orden=2, fuente="https://www.disco.com.uy/")
    # las mismas bases en otra cadena no se unen con el banner de Disco
    tata = cd.item("Ta-Ta", "bases", "Martes BROU", texto="Martes 20% con BROU Recompensa.",
                   resumen="Martes BROU: 20%", fuente="https://www.tata.com.uy/beneficios-y-promociones")
    return [bases, banner, otro, tata]


def test_el_banner_y_las_bases_de_la_misma_campana_van_en_una_fila():
    filas = cd.unir(_items(), HOY)
    disco = [f for f in filas if f["cadena"] == "Disco"]
    assert len(disco) == 2
    lunes = next(f for f in disco if f["origen"].startswith("Bases"))
    assert lunes["origen"] == "Bases y condiciones (publicadas por Santander) + banner"
    assert lunes["posicion"] == "Carrusel principal 1/11"   # la posición sale del banner
    assert lunes["promo"].startswith("Lunes de diciembre: 15%")  # el texto, de las bases
    assert (lunes["dias"], lunes["medio_condicion"]) == ("Lunes", "Santander / HiperMás")
    assert lunes["vigencia"] == "01/12/2026 – 31/12/2026"
    assert lunes["imagen"] == "https://cdn.ejemplo.test/todos_los_lunes.webp"
    assert lunes["otras_fuentes"] == ["https://www.disco.com.uy/", "https://www.disco.com.uy/productos/landing/GR_COL_1"]
    suelto = next(f for f in disco if f is not lunes)
    assert suelto["promo"].startswith("[Banner] Juguetes de Navidad")
    assert suelto["posicion"] == "Carrusel principal 2/11"
    assert [f["cadena"] for f in filas] == ["Disco", "Disco", "Ta-Ta"]  # las cinco grandes primero, en su orden


def test_la_clave_no_cambia_de_un_dia_al_otro():
    """«Nuevas hoy» compara por clave: la misma campaña otro día tiene la misma."""
    a = {f["promo"]: f["clave"] for f in cd.unir(_items(), HOY)}
    b = {f["promo"]: f["clave"] for f in cd.unir(_items(), HOY + dt.timedelta(days=1))}
    assert a == b and len(set(a.values())) == 3


def _fila(cadena, clave):
    return {"cadena": cadena, "clave": clave, "promo": f"promo {clave}", "origen": "Bases y condiciones"}


def test_nuevas_hoy_contra_la_corrida_anterior():
    filas = [_fila("Disco", "a"), _fila("Disco", "b"), _fila("FarmaShop", "c")]
    anterior = {"fecha": "2026-12-04", "promos": [_fila("Disco", "a")],
                "cadenas": {"Disco": {"estado": "ok"}, "FarmaShop": {"estado": cd.NO_SE_PUDO}}}
    nuevas, sin_comparar = cd.nuevas_hoy(filas, anterior)
    # FarmaShop no se pudo leer el viernes: lo suyo no es «nuevo», no se compara
    assert [f["clave"] for f in nuevas] == ["b"]
    assert sin_comparar == ["FarmaShop"]


def test_sin_corrida_anterior_todo_es_nuevo_y_un_json_viejo_sin_cadenas_compara_todo():
    filas = [_fila("Disco", "a"), _fila("Ta-Ta", "b")]
    assert cd.nuevas_hoy(filas, None) == (filas, [])
    nuevas, sin = cd.nuevas_hoy(filas, {"promos": [_fila("Ta-Ta", "b")]})
    assert [f["clave"] for f in nuevas] == ["a"] and sin == []


def test_la_anterior_es_la_de_anterior_o_la_ultima_de_la_carpeta(tmp_path):
    for fecha in ("2026-12-03", "2026-12-04", "2026-12-07"):
        (tmp_path / f"campanas_{fecha}.json").write_text(json.dumps({"fecha": fecha, "promos": []}), encoding="utf-8")
    assert cd.leer_anterior(None, tmp_path, "2026-12-07")["fecha"] == "2026-12-04"  # nunca la de hoy
    assert cd.leer_anterior(tmp_path / "campanas_2026-12-03.json", tmp_path, "2026-12-07")["fecha"] == "2026-12-03"
    assert cd.leer_anterior(tmp_path / "no-esta.json", tmp_path, "2026-12-07") is None
    assert cd.leer_anterior(None, tmp_path, "2026-12-03") is None


class _Web:
    def __init__(self, hosts):
        self.hosts = hosts

    estado_sitio = cd.Web.estado_sitio


def test_una_cadena_cuyo_sitio_no_contesta_sale_como_no_se_pudo_leer():
    web = _Web({"tienda.farmashop.com.uy": {"ok": 0, "fallas": 2, "bloqueos": 2, "error": "HTTP 403"},
                "www.disco.com.uy": {"ok": 3, "fallas": 1, "bloqueos": 0, "error": "HTTP 404"}})
    filas = [_fila("Disco", "a"), _fila("FarmaShop", "c")]  # lo de FarmaShop, de la página de Santander
    cadenas = cd.estado_de_cadenas(filas, {"Disco": "www.disco.com.uy", "FarmaShop": "tienda.farmashop.com.uy",
                                           "LOi": "loi.com.uy"}, web, {"LOi": "error del programa: KeyError"},
                                   [filas[0]])
    assert cadenas["Disco"] == {"filas": 1, "nuevas": 1, "estado": "ok", "detalle": "", "sitio": "www.disco.com.uy",
                                "camino": "directo"}
    assert (cadenas["FarmaShop"]["estado"], cadenas["FarmaShop"]["detalle"]) == (cd.NO_SE_PUDO, "HTTP 403")
    assert (cadenas["LOi"]["estado"], cadenas["LOi"]["filas"]) == (cd.NO_SE_PUDO, 0)
    assert list(cadenas) == ["Disco", "FarmaShop", "LOi"]


def test_el_excel_tiene_sus_hojas_columnas_y_el_aviso_de_la_cadena_que_falto(tmp_path):
    filas = cd.unir(_items(), HOY)
    cadenas = {"Disco": {"estado": "ok", "detalle": "", "sitio": "www.disco.com.uy"},
               "Ta-Ta": {"estado": "ok", "detalle": "", "sitio": "www.tata.com.uy"},
               "FarmaShop": {"estado": cd.NO_SE_PUDO, "detalle": "HTTP 403", "sitio": "tienda.farmashop.com.uy"}}
    ruta = tmp_path / "campanas_2026-12-07.xlsx"
    cd.escribir_excel(ruta, filas, [], ["Línea de cómo se armó"], cadenas)
    wb = load_workbook(ruta)
    assert wb.sheetnames == ["Promos de hoy", "Nuevas hoy", cd.HOJA_PRODUCTOS, "Cómo se armó"]
    encabezado = [c.value for c in wb["Promos de hoy"][1]]
    assert encabezado == ["Cadena", "Promo (texto claro)", "Tipo", "Días", "Medio de pago / condición",
                          "Vigencia (desde–hasta)", "Posición en portada", "Fuente (link)", "Imagen (link)",
                          "Origen del dato", "Notas", "Texto leído en la imagen (OCR)"]
    assert [c.value for c in wb["Nuevas hoy"][1]] == encabezado
    hoja = [[c.value for c in r] for r in wb["Promos de hoy"].iter_rows(min_row=2)]
    assert [r[0] for r in hoja] == ["Disco", "Disco", "Ta-Ta", "FarmaShop"]
    assert hoja[-1][1] == "⚠️ No se pudo leer hoy (HTTP 403): su sitio no contestó."
    assert hoja[-1][7] == "https://tienda.farmashop.com.uy/"
    assert wb["Promos de hoy"].cell(row=2, column=8).hyperlink.target == SANTANDER
    # «Tipo»: las bases publicadas por Santander son del banco; el banner suelto, en blanco (lo lee Valentina)
    assert hoja[0][2] == cd.TIPO_BANCO and hoja[1][2] is None
    assert wb["Nuevas hoy"].cell(row=2, column=2).value == "Nada nuevo respecto de la corrida anterior."
    assert wb["Cómo se armó"]["A1"].value == "Línea de cómo se armó"
