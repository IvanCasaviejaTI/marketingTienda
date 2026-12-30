"""Ecosistema conectado, etapa 3 (pizarra #59): las frases de «¿Qué lo explica?» y de Valentina
(app/services/ecosistema_frases.py, la herramienta acciones_del_mes de Valentina y `vip_api.py cruce`).

Las frases se arman en código, sin IA: acá se fija el texto exacto de cada caso (con acción, sin acción, la acción del
año anterior que no se repitió, lo que no se nota, los productos y sin datos). Un marzo de 2031 contra marzo de 2030:
todos los datos son INVENTADOS (ventas, acciones, campañas, productos y grupos que no existen); ningún dato de un
cliente.
"""
from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import urllib.error
from datetime import date
from pathlib import Path

import pytest

from app.services import ecosistema_cruce as ec
from app.services import ecosistema_frases as ef
from app.services import valentina_vip as vv
from test_ecosistema_cruce import AHORA, ANTES, MARZO, _ev, _medida

FYV = _ev("a", "calendario", "2031-03-04", titulo="FyV 30%", categorias=["Frescos"], descuento="30%")
VINOS = _ev("7", "vip", "2031-03-10", "2031-03-20", titulo="Vinos para los de riesgo", categorias=["Bebidas"],
            numeros={"estado": "medida"})
DEL_MES = ("En marzo 2031 hubo 1 acción del Calendario y 1 acción de Clientes VIP. La venta VIP de las secciones subió "
           "6,6 % contra marzo 2030.")
FRESCOS = ("Frescos: la venta VIP subió 30,0 % contra marzo 2030, 34,1 puntos más que el resto de las secciones (−4,1 %).")
LIMPIEZA = ("Limpieza: la venta VIP bajó 20,0 % contra marzo 2030, 31,5 puntos menos que el resto de las secciones "
            "(+11,5 %).")


def _por_tipo(frases: list[dict], tipo: str) -> list[dict]:
    return [f for f in frases if f["tipo"] == tipo]


# ---------------------------------------------------------------------------
# Con acción y sin acción
# ---------------------------------------------------------------------------

def test_la_seccion_que_se_separo_con_la_accion_que_coincidio_y_la_que_no_tuvo_ninguna():
    r = ec.cruzar(mes=MARZO, eventos=[FYV, VINOS], ahora=AHORA, antes=ANTES, controles={"vip:7": _medida()})
    frases = ef.frases(r)
    assert [f["tipo"] for f in frases] == ["el_mes", "seccion", "seccion", "accion"]
    assert frases[0]["texto"] == DEL_MES
    # Con acción: Frescos subió y coincidió con «FyV 30%» (que no se repite abajo como acción suelta).
    frescos, limpieza = frases[1], frases[2]
    assert frescos["texto"] == f"{FRESCOS} Coincidió con «FyV 30%»."
    assert (frescos["seccion"], frescos["veredicto"], frescos["acciones"]) == ("Frescos", "arriba", ["FyV 30%"])
    assert frescos["de_donde"] == (
        "Venta VIP por día de Frescos (en el archivo: FRESCOS) en marzo 2031 contra marzo 2030 (+30,0 %), comparada con "
        "el resto de las secciones (−4,1 %): +34,1 puntos, +$ 341 contra lo esperado. Se nombra si se separa más de lo "
        "que se separan solas las otras secciones (8,7 puntos).")
    # Sin acción: Limpieza bajó y no coincidió con nada.
    assert limpieza["texto"] == (f"{LIMPIEZA} No coincidió con ninguna acción del Calendario, de Clientes VIP ni de la "
                                 "competencia.")
    assert (limpieza["veredicto"], limpieza["acciones"]) == ("abajo", [])
    # La acción VIP medida: manda su grupo de control, con el número y de dónde sale.
    vinos = frases[3]
    assert vinos["texto"] == ("«Vinos para los de riesgo» (Clientes VIP) les sirvió: los 400 clientes que la recibieron "
                              "compraron $ 120 más por mes que su grupo de control (entre $ 10 y $ 231).")
    assert vinos["de_donde"].startswith("Los 400 clientes que la recibieron contra los 100 de su grupo de control")
    # Cada frase con su número y de dónde sale; nada de un cliente.
    assert all(f["de_donde"] for f in frases)
    assert "id_cliente" not in json.dumps(frases)


def test_una_accion_vip_con_control_en_la_seccion_que_se_separo_dice_igual_su_resultado():
    frescos_vip = _ev("8", "vip", "2031-03-12", titulo="Frescos para los VIP", categorias=["Frescos"],
                      numeros={"estado": "medida"})
    chica = _ev("9", "vip", "2031-03-14", titulo="Cupón chico", numeros={"estado": "medida"})
    pareja = _ev("10", "vip", "2031-03-15", titulo="Mail de vinos", numeros={"estado": "medida"})
    sin_efecto = _medida("sin_efecto")
    sin_efecto["venta"] = {**sin_efecto["venta"], "diferencia": 20.0, "desde": -50.0, "hasta": 90.0}
    r = ec.cruzar(mes=MARZO, eventos=[FYV, frescos_vip, chica, pareja], ahora=AHORA, antes=ANTES,
                  controles={"vip:8": _medida(), "vip:9": _medida("menos", control=8), "vip:10": sin_efecto})
    frases = ef.frases(r)
    assert next(f for f in frases if f["seccion"] == "Frescos" and f["tipo"] == "seccion")["texto"] == (
        f"{FRESCOS} Coincidió con «FyV 30%» y «Frescos para los VIP».")
    # La sección la nombra, pero su resultado contra el control (lo más firme) va igual en su frase.
    acciones = {f["acciones"][0]: f for f in _por_tipo(frases, "accion")}
    assert acciones["Frescos para los VIP"]["texto"].startswith("«Frescos para los VIP» (Clientes VIP) les sirvió: los "
                                                               "400 clientes que la recibieron compraron $ 120 más")
    # Con un grupo de menos de 10: sin montos (como con Valentina).
    assert acciones["Cupón chico"]["texto"] == ("«Cupón chico» (Clientes VIP) quedó abajo contra su grupo de control (sin "
                                                "montos: uno de los dos grupos tiene menos de 10 clientes).")
    # Medida y sin efecto: «no se nota», con su rango.
    (nota,) = _por_tipo(frases, "no_se_nota")
    assert nota["texto"] == ("«Mail de vinos» (Clientes VIP) no se nota: los 400 clientes que la recibieron compraron "
                             "parecido a su grupo de control (la diferencia por mes va de −$ 50 a $ 90: puede ser cero).")


def test_la_competencia_en_la_seccion_que_bajo():
    geant = _ev("geant", "competencia", "2031-03-01", "2031-03-09", titulo="Limpieza 30%", quien="Géant",
                categorias=["Limpieza"], numeros={"fuerza": {"nivel": "fuerte", "puntos": 5}})
    frases = ef.frases(ec.cruzar(mes=MARZO, eventos=[FYV, geant], ahora=AHORA, antes=ANTES))
    assert frases[0]["texto"].startswith("En marzo 2031 hubo 1 acción del Calendario y 1 campaña de la competencia en 1 "
                                         "sección.")
    limpieza = next(f for f in frases if f["seccion"] == "Limpieza")
    assert limpieza["texto"] == f"{LIMPIEZA} La competencia tuvo 1 campaña en Limpieza (1 fuerte)."
    # La campaña ya está dicha en la sección: no vuelve como acción suelta.
    assert _por_tipo(frases, "accion") == []


def test_una_accion_de_varias_secciones_que_quedo_abajo():
    # Bebidas y Perfumería no están entre las secciones que más se separaron del resto: la acción va sola, con su número.
    antes = {"FRESCOS": 1000, "ALMACEN": 1000, "LIMPIEZA": 500, "CONGELADOS": 200, "BEBIDAS CON ALCOHOL": 300,
             "PERFUMERIA": 200}
    ahora = {"FRESCOS": 1400, "ALMACEN": 1350, "LIMPIEZA": 500, "CONGELADOS": 200, "BEBIDAS CON ALCOHOL": 345,
             "PERFUMERIA": 230}
    eventos = [_ev("b", "calendario", "2031-03-06", titulo="Brindis y perfumes", categorias=["Bebidas", "Perfumería"],
                   descuento="20%"),
               _ev("c", "calendario", "2031-03-07", titulo="Brindis en casa", categorias=["Bebidas"])]
    frases = ef.frases(ec.cruzar(mes=MARZO, eventos=eventos, ahora=ahora, antes=antes))
    assert [f["seccion"] for f in _por_tipo(frases, "seccion")] == ["Frescos", "Limpieza", "Congelados"]
    (accion,) = _por_tipo(frases, "accion")
    assert accion["veredicto"] == "abajo" and accion["seccion"] is None
    # Con el descuento entre paréntesis (el nombre no lo dice) y avisando que comparte las secciones con otra acción.
    assert accion["texto"] == ("«Brindis y perfumes» (Bebidas, Perfumería, 20%) quedó abajo: la venta VIP de Bebidas y "
                               "Perfumería subió 15,0 % contra marzo 2030, 12,8 puntos menos que las secciones sin acciones "
                               "nuestras (+27,8 %). En Bebidas y Perfumería hubo 1 acción nuestra más: el número es de "
                               "todas juntas.")
    assert accion["de_donde"] == ("Venta VIP de Bebidas, Perfumería en marzo 2031 contra marzo 2030 (+15,0 %), comparada "
                                  "con las secciones sin acciones de ese lado (+27,8 %): −12,8 puntos, −$ 64 contra lo "
                                  "esperado.")
    # «Brindis en casa» no se separó y no tenía descuento: no se nombra.
    assert not any("Brindis en casa" in f["texto"] for f in frases)


# ---------------------------------------------------------------------------
# La acción del año anterior que este año no se repitió
# ---------------------------------------------------------------------------

ANTES_EVENTOS = [
    _ev("x", "calendario", "2030-03-02", titulo="Limpieza 2x1", categorias=["Limpieza"]),
    _ev("y", "calendario", "2030-03-05", titulo="Congelados 25% 2030", categorias=["Congelados"]),
    _ev("w", "calendario", "2030-03-04", titulo="FyV 25%", categorias=["Frescos"]),   # este año está, con otro número
    _ev("z", "calendario", "2030-03-09", titulo="Mega evento"),
]


def test_la_accion_del_anio_anterior_que_no_se_repitio():
    r = ec.cruzar(mes=MARZO, eventos=[FYV], ahora=AHORA, antes=ANTES, eventos_antes=ANTES_EVENTOS)
    por_titulo = {a["titulo"]: a for a in r["anio_anterior"]}
    assert not por_titulo["Limpieza 2x1"]["se_repitio"] and por_titulo["FyV 25%"]["se_repitio"]
    assert por_titulo["FyV 25%"]["este_anio_en_sus_secciones"] == ["FyV 30%"]
    frases = ef.frases(r)
    # En la sección que bajó: «en marzo 2030 hubo X y este año no».
    limpieza = next(f for f in frases if f["seccion"] == "Limpieza" and f["tipo"] == "seccion")
    assert limpieza["texto"] == f"{LIMPIEZA} En marzo 2030 hubo «Limpieza 2x1» y este año no."
    assert limpieza["acciones"] == ["Limpieza 2x1"]
    # La de una sección que no se separó: sola, con cómo vino su sección («no se nota que haya faltado»).
    congelados, mega = _por_tipo(frases, "no_se_repitio")
    assert congelados["texto"] == ("En marzo 2030 hubo «Congelados 25% 2030» en Congelados y este año no: la venta VIP de "
                                   "Congelados subió 5,0 %, como el resto de las secciones (+6,7 %): no se nota que haya "
                                   "faltado.")
    assert congelados["veredicto"] == "parejo"
    assert congelados["de_donde"].startswith("El Calendario de marzo 2030 y el de marzo 2031: «Congelados 25% 2030» no "
                                             "aparece este año (se compara el nombre sin números). Venta VIP por día de "
                                             "Congelados en marzo 2031")
    # La que no nombra una sección: no se puede separar del resto (y lo dice).
    assert mega["texto"] == ("En marzo 2030 también hubo «Mega evento» sin una sección (toda la tienda o un envío) y este "
                             "año no: no se pueden separar del resto de la venta.")
    # «FyV 25%» se repitió este año (como «FyV 30%»): no se nombra como que faltó.
    assert not any("FyV 25%" in f["texto"] for f in frases)


def test_la_misma_accion_con_otro_numero_es_la_misma():
    assert ec.clave_de_accion("FyV 25% 2030") == ec.clave_de_accion("FYV 30%") == "FYV"
    assert ec.clave_de_accion("ROMPE PRECIOS LIMPIEZA +15% SCOTIA") == "ROMPE PRECIOS LIMPIEZA SCOTIA"
    assert ec.clave_de_accion("Aniversario 2da al 40%/50% 2x1") == "ANIVERSARIO AL"
    assert ec.clave_de_accion("2x1") == "2X1"


# ---------------------------------------------------------------------------
# Lo que no se nota, los productos y las cuentas que no ven el Calendario
# ---------------------------------------------------------------------------

def test_lo_que_no_se_nota_solo_si_tenia_descuento():
    eventos = [_ev("r", "calendario", "2031-03-10", titulo="Rompe precios almacén +15% Scotia", categorias=["Almacén"],
                   descuento="+15% Scotia"),
               _ev("s", "calendario", "2031-03-11", titulo="Semana del vino", categorias=["Bebidas"])]
    frases = ef.frases(ec.cruzar(mes=MARZO, eventos=eventos, ahora=AHORA, antes=ANTES))
    (nota,) = _por_tipo(frases, "no_se_nota")
    # El descuento ya está en el nombre: no se repite entre paréntesis.
    assert nota["texto"] == ("«Rompe precios almacén +15% Scotia» (Almacén) no se nota: la venta VIP de Almacén quedó "
                             "igual contra marzo 2030, −11,1 puntos contra las secciones sin acciones nuestras (+11,1 %): "
                             "menos de lo que se separan solas las secciones (21,4 puntos).")
    assert nota["veredicto"] == "parejo" and nota["de_donde"]
    # «Semana del vino» no tenía descuento: que no se note no dice nada, no se nombra.
    assert not any("Semana del vino" in f["texto"] for f in frases)


def test_si_ninguna_seccion_se_separo_lo_dice_con_la_que_mas_se_movio():
    ahora = {"FRESCOS": 1030, "ALMACEN": 1000, "LIMPIEZA": 505, "BEBIDAS CON ALCOHOL": 300, "PERFUMERIA": 200,
             "CONGELADOS": 200}
    antes = {"FRESCOS": 1000, "ALMACEN": 1000, "LIMPIEZA": 500, "BEBIDAS CON ALCOHOL": 300, "PERFUMERIA": 200,
             "CONGELADOS": 200}
    frases = ef.frases(ec.cruzar(mes=MARZO, eventos=[], ahora=ahora, antes=antes))
    assert [f["texto"] for f in frases] == [
        "En marzo 2031 no hubo acciones para cruzar. La venta VIP de las secciones subió 1,1 % contra marzo 2030.",
        "Ninguna sección se separó del resto más de lo normal: la que más, Frescos, +2,8 puntos contra el resto de las "
        "secciones (su venta VIP subió 3,0 % contra marzo 2030).",
    ]


def test_los_productos_con_cambios_de_precio_y_una_cuenta_sin_calendario():
    productos = ec.cruzar_productos(
        mes=MARZO, cambios={"1": (0, 2), "2": (0, 1), "3": (2, 0), "4": (1, 1), "9": (0, 3)},
        seguidos={"1", "2", "3", "4", "5", "6", "7", "8"},
        ahora={"1": 80, "2": 85, "3": 100, "4": 50, "5": 100, "6": 104, "7": 96, "8": 100, "9": 10},
        antes={"1": 100, "2": 100, "3": 100, "4": 50, "5": 100, "6": 100, "7": 100, "8": 0, "9": 20})
    r = {**ec.cruzar(mes=MARZO, eventos=[], ahora=AHORA, antes=ANTES), "fuentes": ["competencia", "precios", "vip"],
         "productos": {"disponible": True, **productos}}
    frases = ef.frases(r)
    (p,) = _por_tipo(frases, "productos")
    assert p["texto"] == ("La competencia bajó el precio de 3 productos de las listas: la venta VIP de esos productos bajó "
                          "20,5 % contra marzo 2030, 20,5 puntos menos que la de los que no cambiaron (+0,0 %).")
    assert p["de_donde"].startswith("Venta VIP por día de los 3 productos con cambios que los VIP compraron los dos meses, "
                                    "contra los 3 de las mismas listas sin cambios")
    # Sin el Calendario (la cuenta no lo ve): lo dice, y «ninguna acción» nombra solo lo que entró.
    assert frases[0]["de_donde"].endswith("El Calendario no entra: esta cuenta no lo ve.")
    assert next(f for f in frases if f["seccion"] == "Limpieza")["texto"].endswith(
        "No coincidió con ninguna acción de Clientes VIP ni de la competencia.")
    # Productos sin cruce (sin listas, sin cambios): ninguna frase de productos.
    assert _por_tipo(ef.frases({**r, "productos": {"disponible": False, "motivo": "sin_cambios"}}), "productos") == []


# ---------------------------------------------------------------------------
# Sin datos
# ---------------------------------------------------------------------------

def test_sin_la_venta_de_alguno_de_los_dos_meses_una_sola_frase_con_el_motivo():
    for falta, texto in ((MARZO, "Todavía no está cargada la venta VIP de marzo 2031."),
                         (date(2030, 3, 1), "No está cargada la venta VIP de marzo 2030: sin el mismo mes del año "
                                            "anterior no hay con qué comparar.")):
        frases = ef.frases(ec.no_disponible(MARZO, falta, ["vip"]))
        assert frases == [{"tipo": "sin_datos", "texto": texto, "de_donde": ef.SIN_DATOS_DE_DONDE, "seccion": None,
                           "acciones": [], "veredicto": None}]


def test_un_mes_sin_secciones_dice_solo_cuantas_acciones_hubo():
    r = ec.cruzar(mes=MARZO, eventos=[FYV], ahora={"ENVIOS": 5}, antes={"ENVIOS": 5})
    frases = ef.frases(r)
    assert [f["texto"] for f in frases] == ["En marzo 2031 hubo 1 acción del Calendario."]


def test_los_numeros_como_en_uruguay():
    assert ef.cambio(12.34) == "subió 12,3 %" and ef.cambio(-4.75) == "bajó 4,8 %" and ef.cambio(0.01) == "quedó igual"
    assert ef.titulos(["A", "B", "C", "D"]) == "«A», «B» y 2 más" and ef.titulos(["A", "B"]) == "«A» y «B»"
    assert ef.enumerar(["a", "b", "c"]) == "a, b y c"
    assert ef.cuantas(1, "acción", "acciones") == "1 acción" and ef.cuantas(1200, "acción", "acciones") == "1.200 acciones"


# ---------------------------------------------------------------------------
# La ruta trae las frases
# ---------------------------------------------------------------------------

def test_la_ruta_del_cruce_trae_las_frases(monkeypatch):
    async def cruce(db, usuario, mes):
        return ec.no_disponible(mes, mes, ["vip"])
    monkeypatch.setattr(ec, "cruce_del_mes", cruce)
    datos = asyncio.run(ef.cruce_con_frases(object(), object(), MARZO))
    assert datos["disponible"] is False and datos["frases"][0]["tipo"] == "sin_datos"
    from app.api.routes import ecosistema
    assert "ef.cruce_con_frases" in Path(ecosistema.__file__).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Valentina en el chat de Clientes VIP: la herramienta acciones_del_mes
# ---------------------------------------------------------------------------

class _Base:
    """Una base de mentira: solo el savepoint."""

    def begin_nested(self):
        base = self

        class _Savepoint:
            async def __aenter__(self):
                return base

            async def __aexit__(self, *a):
                return False
        return _Savepoint()


def test_valentina_contesta_con_las_mismas_frases(monkeypatch):
    pedidos, anotado = [], []

    async def cruce(db, usuario, mes):
        pedidos.append(mes)
        r = ec.cruzar(mes=mes, eventos=[FYV], ahora=AHORA, antes=ANTES)
        return {**r, "disponible": True, "fuentes": ["calendario", "vip"], "aproximacion": ec.APROXIMACION,
                "frases": ef.frases(r)}
    monkeypatch.setattr(ef, "cruce_con_frases", cruce)

    async def anotar(accion, que):
        anotado.append((accion, que))

    meses = ["2031-02", "2031-03"]
    r = json.loads(asyncio.run(vv._herramienta(_Base(), "acciones_del_mes", {"mes": "2031-03"}, anotar, {}, object(), meses)))
    assert pedidos == [MARZO] and anotado == [("clientes_vip.valentina.acciones_del_mes", "2031-03")]
    assert r["frases"][1] == {"texto": f"{FRESCOS} Coincidió con «FyV 30%».", "de_donde": r["frases"][1]["de_donde"]}
    assert all(set(f) == {"texto", "de_donde"} for f in r["frases"]) and r["aproximacion"] == ec.APROXIMACION
    # Sin mes: el último cargado. Un mes que no está: lo dice.
    asyncio.run(vv._herramienta(_Base(), "acciones_del_mes", {}, anotar, {}, object(), meses))
    assert pedidos[-1] == MARZO
    r = json.loads(asyncio.run(vv._herramienta(_Base(), "acciones_del_mes", {"mes": "2020-01"}, anotar, {}, object(), meses)))
    assert "no está cargado" in r["error"]
    # Sin saber quién pregunta, no cruza (cada fuente se mira con lo que ve la persona).
    r = json.loads(asyncio.run(vv._herramienta(_Base(), "acciones_del_mes", {}, anotar, {}, None, meses)))
    assert "error" in r and len(pedidos) == 2

    # Si el cruce falla, lo dice y el chat sigue.
    async def falla(db, usuario, mes):
        raise RuntimeError("se cayó")
    monkeypatch.setattr(ef, "cruce_con_frases", falla)
    r = json.loads(asyncio.run(vv._herramienta(_Base(), "acciones_del_mes", {}, anotar, {}, object(), meses)))
    assert r == {"error": "No pude cruzar las acciones del mes ahora."}
    # La herramienta está y la consigna le dice cuándo usarla.
    assert "acciones_del_mes" in {h["name"] for h in vv.HERRAMIENTAS}
    assert "acciones_del_mes" in vv.sistema({}, [])


# ---------------------------------------------------------------------------
# Valentina en su rutina: vip_api.py cruce
# ---------------------------------------------------------------------------

VIP_API = Path(__file__).resolve().parents[2] / ".claude" / "skills" / "clientes-vip-analisis" / "scripts" / "vip_api.py"


def _vip():
    if not VIP_API.is_file():
        pytest.skip("No está el cliente de Clientes VIP (.claude/skills)")
    spec = importlib.util.spec_from_file_location("vip_api_cruce", VIP_API)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class _Respuesta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_la_rutina_de_valentina_baja_el_cruce_del_ultimo_mes(monkeypatch):
    vip = _vip()
    pedidos = []
    rutas = {"/clientes-vip/tablero": {"ultimo_mes": "2031-03"},
             "/ecosistema/cruce?mes=2031-03": {"mes": "2031-03", "frases": [{"texto": "Una frase", "de_donde": "Un lado"}]}}

    def abrir(req, timeout=None):
        ruta = req.full_url.split("/api/v1", 1)[1]
        pedidos.append(ruta)
        if ruta not in rutas:
            raise urllib.error.HTTPError(req.full_url, 404, "no", {}, io.BytesIO(b"{}"))
        return _Respuesta(json.dumps(rutas[ruta]).encode())

    monkeypatch.setattr(vip.urllib.request, "urlopen", abrir)
    monkeypatch.setattr(vip, "API", "https://plataforma.falsa/api/v1")
    assert vip.cruce()["frases"] == [{"texto": "Una frase", "de_donde": "Un lado"}]
    assert pedidos == ["/clientes-vip/tablero", "/ecosistema/cruce?mes=2031-03"]
    # Otro mes que la plataforma todavía no tiene (o una plataforma de antes, sin la ruta): lo dice y sigue.
    r = vip.cruce("2031-02")
    assert r["frases"] == [] and "2031-02" in r["nota"]
