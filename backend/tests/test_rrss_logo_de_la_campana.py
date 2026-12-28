"""El logo de la campaña (y el isotipo) sin falsas alarmas.

En la validación de «Hola 2027» (28/12/2026, 51 placas) Ramiro marcó «Logo de
la campaña: no está — debe estar» en 16 placas que SÍ lo tenían: la misma pieza
salía bien en 4:5 y sin logo en 9:16. El logo es el título grande «Hola 2027 ·
Un verano Bien Tienda». La regla está bien (el logo va siempre); la lectura no.
Ivan dio el OK a tres arreglos, y cada uno tiene sus pruebas acá:

a) «Falta el logo» y «falta el isotipo» solo quedan si una segunda lectura lo
   repite, igual que los textos y el tachado. Sin alarma no hay lectura extra.
b) La lectura describe el logo sin el ejemplo de otra campaña, y si el mailing
   ya leído trae cómo se llama la campaña, se lo pasa como referencia.
c) Al cerrar el lote, si la mayoría de las placas tiene el logo, el «falta» de
   una pasa a revisar con una nota, y la placa, el resumen, la pantalla y el
   Excel quedan de acuerdo.

Todas son puras salvo la última, que necesita la base (la corre el CI).
"""
import asyncio
import json

from PIL import Image

from app.services.rrss import comparador as c
from app.services.rrss import correccion, lectura_ia, validador

from test_rrss_excel import VALIDACION, _abrir, _placa
from test_rrss_lectura_ia import _lectura, _mailing, _placa_jpeg
from test_ramiro_aprende_de_las_marcas import API, MAILING, _cab, _correr, _personas, _resultado, con_base

# Como queda guardado el nombre de la promoción: la lectura del mailing saca el
# punto medio de «Hola 2027 · Un verano Bien Tienda» (es un adorno, ver
# lectura_ia.limpiar_texto).
HOLA = "Hola 2027 Un verano Bien Tienda"


def _por_campo(filas):
    return {f["campo"]: f for f in filas}


# ---------------------------------------------------------------- a) la segunda lectura

def test_el_logo_y_el_isotipo_se_confirman_con_la_segunda_lectura():
    assert {"logo_campana", "isotipo"} <= c.CAMPOS_CONFIRMABLES
    leidos = c.campos_leidos(_lectura("$1090"))
    assert (leidos["logo_campana"], leidos["isotipo"]) == ("está", "está")
    sin_logo = {**_lectura("$1090"), "logo_campana_presente": False}
    assert c.campos_leidos(sin_logo)["logo_campana"] == "no está"


def test_un_logo_que_la_segunda_lectura_si_ve_no_acusa_a_la_placa():
    """Mismo patrón que un texto o un tachado desmentido: no se acusa, se pide
    mirar (aviso, «Revisar»)."""
    primera = {**_lectura("$1090"), "logo_campana_presente": False}
    idx, _, filas = c.comparar_placa(primera, _mailing("$1090"), validador.CONFIG_DEFECTO)
    assert _por_campo(filas)["logo_campana"]["severidad"] == "error"
    filas = c.confirmar_con_segunda_lectura(filas, c.campos_leidos(_lectura("$1090")))
    logo = _por_campo(filas)["logo_campana"]
    assert (logo["estado"], logo["severidad"]) == ("revisar", "aviso")
    assert "no vio el logo de la campaña" in logo["nota"] and "en la otra sí" in logo["nota"]
    assert c.estado_de_la_placa(filas, idx) == "avisos"


def test_un_logo_que_tampoco_ve_la_segunda_lectura_sigue_faltando():
    primera = {**_lectura("$1090"), "logo_campana_presente": False}
    idx, _, filas = c.comparar_placa(primera, _mailing("$1090"), validador.CONFIG_DEFECTO)
    filas = c.confirmar_con_segunda_lectura(filas, c.campos_leidos(primera))
    assert _por_campo(filas)["logo_campana"]["severidad"] == "error"
    assert c.estado_de_la_placa(filas, idx) == "diferencias"
    # si la segunda lectura no trae el dato, tampoco se toca
    _, _, filas = c.comparar_placa(primera, _mailing("$1090"), validador.CONFIG_DEFECTO)
    filas = c.confirmar_con_segunda_lectura(filas, {})
    assert _por_campo(filas)["logo_campana"]["severidad"] == "error"


def test_el_isotipo_va_igual():
    primera = {**_lectura("$1090"), "isotipo_presente": False}
    _, _, filas = c.comparar_placa(primera, _mailing("$1090"), validador.CONFIG_DEFECTO)
    filas = c.confirmar_con_segunda_lectura(filas, c.campos_leidos(_lectura("$1090")))
    iso = _por_campo(filas)["isotipo"]
    assert iso["severidad"] == "aviso" and "el isotipo de la tienda" in iso["nota"]


def _validar(monkeypatch, logos, mailing=None):
    """validar_placa con el modelo reemplazado: la lectura n-ésima ve el logo
    según `logos[n]`. Devuelve (resultado, cuántas lecturas, la referencia del
    logo que recibió cada una)."""
    vistos = iter(logos)
    referencias: list[str] = []

    async def leer_placa(prep):
        referencias.append(prep.logo)
        lectura = _lectura("$1090")
        lectura["logo_campana_presente"] = next(vistos)
        return lectura, 1, 1

    async def localizar(datos, lectura):
        return {}, 0, 0

    monkeypatch.setattr(lectura_ia, "leer_placa", leer_placa)
    monkeypatch.setattr(lectura_ia, "localizar_placa", localizar)

    async def paginas():
        return [Image.new("RGB", (400, 600), "white")]

    r = asyncio.run(validador.validar_placa(
        _placa_jpeg(), "hola_2027_9x16.jpg", mailing or _mailing("$1090"), paginas, validador.CONFIG_DEFECTO))
    return r, len(referencias), referencias


def test_la_placa_de_hola_2027_ya_no_sale_para_corregir(monkeypatch):
    """La 9:16: la primera lectura no vio el logo y la segunda sí."""
    r, lecturas, _ = _validar(monkeypatch, [False, True])
    assert lecturas == 2 and "segunda_lectura" in r.resultado["tiempos_ms"]
    assert r.estado == "avisos"
    assert _por_campo(r.resultado["filas"])["logo_campana"]["severidad"] == "aviso"


def test_si_las_dos_lecturas_no_lo_ven_falta(monkeypatch):
    r, lecturas, _ = _validar(monkeypatch, [False, False])
    assert lecturas == 2 and r.estado == "diferencias"


def test_sin_alarma_no_hay_lectura_extra(monkeypatch):
    """La velocidad está bien como está: una placa con su logo se lee una vez."""
    r, lecturas, _ = _validar(monkeypatch, [True])
    assert lecturas == 1 and r.estado == "ok"
    assert "segunda_lectura" not in r.resultado["tiempos_ms"]


# ---------------------------------------------------------------- b) cómo se describe el logo

def test_la_lectura_de_la_placa_no_nombra_otra_campana():
    """El logo se describía con el de «Los Rompe del finde»: un logo que es solo
    un título grande se tomaba por un encabezado."""
    texto = json.dumps(lectura_ia._TOOL_PLACA, ensure_ascii=False) + lectura_ia._INSTRUCCION_PLACA
    assert "Rompe" not in texto and "finde" not in texto.lower()
    logo = lectura_ia._TOOL_PLACA["input_schema"]["properties"]["logo_campana_presente"]["description"]
    for palabra in ("título", "grande", "arriba", "bajada", "tipografía"):
        assert palabra in logo.lower(), palabra
    assert "tipografía" in lectura_ia._INSTRUCCION_PLACA and "encabezado" in lectura_ia._INSTRUCCION_PLACA


def test_la_referencia_sale_del_nombre_de_la_campana_en_el_mailing():
    mailing = {**_mailing("$1090"), "promociones": [
        {"nombre": HOLA, "vigencia": "", "carillas": [0, 1]},
        {"nombre": "hola 2027  un verano bien tienda", "vigencia": "", "carillas": [2]},  # la misma, otra caja
        {"nombre": "Rompe Precios", "vigencia": "Del 2 al 5", "carillas": [3]},
        {"nombre": "", "vigencia": "", "carillas": [4]},
    ]}
    assert lectura_ia.referencia_del_logo(mailing) == f"«{HOLA}» / «Rompe Precios»"
    # sin nombres (un mailing leído antes de la pasada de promociones) o con una planilla: nada
    assert lectura_ia.referencia_del_logo(_mailing("$1090")) == ""
    assert lectura_ia.referencia_del_logo({**mailing, "origen": "planilla"}) == ""


def test_la_referencia_llega_a_la_lectura_de_la_placa(monkeypatch):
    pedidos = []

    async def llamar(tool, instruccion, bloques, texto, max_tokens):
        pedidos.append((tool["name"], instruccion, texto))
        return {}, 1, 1

    monkeypatch.setattr(lectura_ia, "_llamar", llamar)
    asyncio.run(lectura_ia.leer_placa(lectura_ia.PlacaPreparada([], 10, 10, logo=f"«{HOLA}»")))
    asyncio.run(lectura_ia.leer_placa(lectura_ia.PlacaPreparada([], 10, 10)))
    asyncio.run(lectura_ia.leer_placa(lectura_ia.PlacaPreparada([], 10, 10, logo=f"«{HOLA}» / «Rompe Precios»")))
    (tool, instruccion, con_logo), (_, _, sin_logo), (_, _, con_dos) = pedidos
    assert tool == "registrar_placa" and instruccion == lectura_ia._INSTRUCCION_PLACA  # el sistema no cambia: caché
    assert f"el logo de esta campaña dice «{HOLA}» (" in con_logo
    assert "SOLO para decidir logo_campana_presente" in con_logo
    assert sin_logo == "Registrá esta placa."
    assert f"dice alguno de estos: «{HOLA}» / «Rompe Precios»" in con_dos


def test_el_validador_le_pasa_el_nombre_de_la_campana_a_cada_lectura(monkeypatch):
    mailing = {**_mailing("$1090"), "promociones": [{"nombre": HOLA, "vigencia": "", "carillas": [0]}]}
    _, _, referencias = _validar(monkeypatch, [False, True], mailing)
    assert referencias == [f"«{HOLA}»", f"«{HOLA}»"]
    _, _, referencias = _validar(monkeypatch, [True])
    assert referencias == [""]


# ---------------------------------------------------------------- c) el lote

def _filas(logo=True, isotipo=True):
    return [
        c._fila("descripcion", "Descripción", "producto", "x", "x", "ok", None),
        c._presencia("logo_campana", "Logo de la campaña", logo),
        c._presencia("isotipo", "Isotipo de la tienda", isotipo),
    ]


def test_si_la_mayoria_tiene_el_logo_el_que_falta_pasa_a_revisar():
    lote = {1: _filas(), 2: _filas(), 3: _filas(logo=False)}
    antes = json.dumps(lote, sort_keys=True)
    salida = c.con_coherencia_del_lote(lote)
    logo = _por_campo(salida[3])["logo_campana"]
    assert (logo["estado"], logo["severidad"]) == ("revisar", "aviso")
    assert logo["nota"] == (
        "Ramiro no vio el logo de la campaña, pero está en 2 de 3 placas de la campaña: confirmalo mirando la placa"
    )
    assert c.estado_de_la_placa(salida[3], 0) == "avisos"
    assert salida[1] == lote[1] and salida[2] == lote[2]
    assert json.dumps(lote, sort_keys=True) == antes, "no modifica lo que recibe"


def test_sin_mayoria_lo_que_falta_falta():
    for lote in ({1: _filas(), 2: _filas(logo=False)},
                 {1: _filas(), 2: _filas(), 3: _filas(logo=False), 4: _filas(logo=False)},
                 {1: _filas(logo=False), 2: _filas(logo=False), 3: _filas()}):
        salida = c.con_coherencia_del_lote(lote)
        assert salida == lote


def test_el_isotipo_tambien():
    salida = c.con_coherencia_del_lote({1: _filas(), 2: _filas(), 3: _filas(isotipo=False)})
    iso = _por_campo(salida[3])["isotipo"]
    assert iso["severidad"] == "aviso" and iso["nota"].startswith("Ramiro no vio el isotipo de la tienda")


def test_cerrar_dos_veces_no_acumula_y_se_decide_de_nuevo():
    lote = {1: _filas(), 2: _filas(), 3: _filas(logo=False)}
    una = c.con_coherencia_del_lote(lote)
    assert c.con_coherencia_del_lote(una) == una
    # Al reintentar una placa la cuenta cambia: la 2 ahora tampoco lo tiene, y la 3 vuelve a ser un error,
    # exactamente como la dejó la lectura.
    otra = c.con_coherencia_del_lote({1: una[1], 2: _filas(logo=False), 3: una[3]})
    assert _por_campo(otra[3])["logo_campana"] == c._presencia("logo_campana", "Logo de la campaña", False)


def test_el_excel_dice_revisar_y_por_que():
    salida = c.con_coherencia_del_lote({1: _filas(), 2: _filas(), 3: _filas(logo=False)})
    dudosa = _placa("10", "9:16", "avisos", 0, salida[3], 1)
    wb = _abrir({**VALIDACION, "imagenes": [dudosa]})
    rec = wb["Recomendada"]
    assert rec["C4"].value == "Logo de la campaña"
    assert "está en 2 de 3 placas" in rec["F4"].value
    assert "• Logo de la campaña: Ramiro no vio el logo" in wb["Como la pediste"]["J4"].value
    assert wb["Todas las placas"]["D3"].value == "Para revisar"
    assert correccion.que_hacer({"campo": "isotipo", "estado": "revisar", "placa": "no está",
                                 "mailing": "debe estar", "nota": ""}) == "Miralo en la placa"


def _con_logo(resultado, presente):
    return {**resultado, "filas": resultado["filas"] + [c._presencia("logo_campana", "Logo de la campaña", presente)]}


@con_base
def test_al_cerrar_la_placa_el_resumen_y_la_pantalla_quedan_de_acuerdo():
    from app.models.rrss_validacion import RrssValidacion, RrssValidacionImagen

    con, sin = _con_logo(_resultado(), True), _con_logo(_resultado(), False)

    async def prueba(http, Sesion):
        async with Sesion() as s:
            [ana] = await _personas(s, ("ana", ("rrss.view", "rrss.validate")))
            v = RrssValidacion(nombre_mailing="hola-2027.pdf", estado="en_proceso", config={}, mailing=MAILING,
                               creado_por_id=ana.id)
            s.add(v)
            await s.flush()
            placas = [
                RrssValidacionImagen(validacion_id=v.id, orden=0, nombre_archivo="hola_1x1.png", formato="1:1",
                                     estado="ok", resultado=con, vista=b"jpg"),
                RrssValidacionImagen(validacion_id=v.id, orden=1, nombre_archivo="hola_4x5.png", formato="4:5",
                                     estado="ok", resultado=con, vista=b"jpg"),
                RrssValidacionImagen(validacion_id=v.id, orden=2, nombre_archivo="hola_9x16.png", formato="9:16",
                                     estado="diferencias", resultado=sin, vista=b"jpg"),
            ]
            s.add_all(placas)
            await s.commit()
        vertical = placas[2].id

        for _ in range(2):  # cerrar dos veces da lo mismo
            r = await http.post(f"{API}/rrss/validaciones/{v.id}/cerrar", headers=_cab(ana))
            assert r.status_code == 200, r.text
            cuerpo = r.json()
            assert (cuerpo["resumen"]["diferencias"], cuerpo["resumen"]["avisos"], cuerpo["resumen"]["ok"]) == (0, 1, 2)
            cerradas = {p["id"]: p for p in cuerpo["placas"]}
            assert cerradas[vertical]["estado"] == "avisos"
            [logo] = cerradas[vertical]["filas_revisadas"]
            assert logo["severidad"] == "aviso" and "está en 2 de 3 placas" in logo["nota"]

        d = (await http.get(f"{API}/rrss/validaciones/{v.id}", headers=_cab(ana))).json()
        imagen = next(i for i in d["imagenes"] if i["id"] == vertical)
        assert imagen["estado"] == "avisos"
        assert [f["severidad"] for f in imagen["filas"] if f["campo"] == "logo_campana"] == ["aviso"]

    asyncio.run(_correr(prueba))
