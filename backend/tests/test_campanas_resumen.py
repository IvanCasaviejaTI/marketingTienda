"""El resumen para el mail de campañas: las nuevas, la más fuerte primero; las que terminan esta
semana; las que se fueron (solo de cadenas leídas los dos días) y los días de banco que se repiten.
Sin red (backend/scripts/campanas/resumen_del_dia.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "campanas"))
import resumen_del_dia as rd  # noqa: E402


def _f(cadena, clave, promo="Promo", posicion="", dias="", medio="", hasta=None):
    return {"cadena": cadena, "clave": clave, "promo": promo, "posicion": posicion, "dias": dias,
            "medio_condicion": medio, "hasta": hasta, "vigencia": "", "fuente": f"https://{clave}.test/"}


def test_la_fuerza_carrusel_1_o_2_dia_de_banco_y_descuento_grande():
    p, por_que = rd.fuerza(_f("Disco", "a", "Lunes 20% con Santander y 40% con HiperMás",
                              posicion="Carrusel principal 1/11; Banner de portada 2", dias="Lunes",
                              medio="Santander / HiperMás"))
    assert p == 7
    assert por_que == ["carrusel principal, lugar 1", "lunes con Santander", "hasta 40%"]
    assert rd.fuerza(_f("Disco", "b", "Vinos 25%", posicion="Carrusel principal 5/11")) == (
        2, ["en el carrusel principal", "hasta 25%"])
    # «Todos los días» con un banco no es un día de banco
    assert rd.fuerza(_f("Fama", "c", "Cuotas", dias="Todos los días", medio="OCA")) == (0, [])


def _cadenas(**estados):
    return {c: {"estado": e, "detalle": "" if e == "ok" else "HTTP 403"} for c, e in estados.items()}


def test_el_resumen_del_dia():
    lunes = _f("Disco", "lunes", "Lunes 15% Santander", "Carrusel principal 1/11", "Lunes", "Santander")
    hoy = {"fecha": "2026-12-07", "comparado_con": "2026-12-04", "ocr": "OCR con rapidocr",
           "cadenas": _cadenas(Disco="ok", **{"Ta-Ta": "ok", "FarmaShop": "no se pudo leer hoy"}),
           "sin_comparar": [],
           "promos": [lunes,
                      _f("Disco", "vinos", "Vinos 10%", "Banner de portada 3", hasta="2026-12-10"),
                      _f("Disco", "navidad", "Navidad 40%", "Carrusel principal 2/11"),
                      _f("Ta-Ta", "martes", "Martes 20% BROU", "Carrusel principal 4/6", "Martes", "BROU")],
           "nuevas_hoy": ["navidad", "martes"]}
    viernes = {"fecha": "2026-12-04", "cadenas": _cadenas(Disco="ok", **{"Ta-Ta": "ok", "FarmaShop": "ok"}),
               "promos": [lunes, _f("Disco", "vinos"), _f("Ta-Ta", "jueves", "Jueves OCA", dias="Jueves", medio="OCA"),
                          _f("FarmaShop", "farma")]}
    jueves = {"fecha": "2026-12-03", "cadenas": viernes["cadenas"], "promos": [lunes]}
    r = rd.resumen(hoy, [viernes, jueves])

    # las nuevas por cadena, la cadena con la campaña más fuerte primero
    assert [g["cadena"] for g in r["arrancaron_hoy"]] == ["Disco", "Ta-Ta"]
    navidad = r["arrancaron_hoy"][0]["campanas"][0]
    assert (navidad["promo"], navidad["fuerza"], navidad["por_que"]) == (
        "Navidad 40%", 5, "carrusel principal, lugar 2, hasta 40%")
    assert (navidad["vista_en"], navidad["desde_cuando"]) == ("1 de 3 días", "2026-12-07")
    # las que siguen: la más fuerte primero, con cuántos días lleva
    assert [x["promo"] for x in r["siguen"][0]["campanas"]] == ["Lunes 15% Santander", "Vinos 10%"]
    assert (r["siguen"][0]["campanas"][0]["vista_en"], r["siguen"][0]["campanas"][0]["desde_cuando"]) == (
        "3 de 3 días", "2026-12-03")
    # termina el jueves
    assert [(x["promo"], x["quedan_dias"]) for x in r["terminan_esta_semana"]] == [("Vinos 10%", 3)]
    # el jueves de OCA de Ta-Ta se fue; lo de FarmaShop no se sabe (hoy no se pudo leer)
    assert [x["promo"] for x in r["se_fueron"]] == ["Jueves OCA"]
    assert r["no_se_pudo_leer"] == ["FarmaShop (HTTP 403)"]
    # el lunes de Santander de Disco, los tres días
    assert {"cadena": "Disco", "dias": "Lunes", "banco": "Santander", "dias_vista": 3, "de": 3} in r["se_repite"]
    assert not any(x["cadena"] == "Ta-Ta" for x in r["se_repite"])  # cada día de banco de Ta-Ta, una sola vez


def test_sin_historial_no_se_rompe():
    hoy = {"fecha": "2026-12-07", "promos": [_f("LOi", "a", "Navidad")], "nuevas_hoy": ["a"]}
    r = rd.resumen(hoy, [])
    assert r["dias_guardados"] == 1 and r["se_fueron"] == [] and r["se_repite"] == []
    assert r["arrancaron_hoy"][0]["campanas"][0]["vista_en"] == "1 de 1 días"
