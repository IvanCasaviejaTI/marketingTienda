"""«Solo este producto» y «Comparar con Tienda Inglesa», en Buscar precios
(Ivan, 03/12/2026). Ver app/services/mismo_producto.py.

Valentina (Claude) y las cadenas están simuladas: la IA contesta con una regla
fija y «buscar» devuelve lo que trae cada cadena en estas pruebas.
"""

import asyncio
import io
import json
import re
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services import precios_ia as pia
from app.services import mismo_producto as mp
from app.services import productos_ti as ti
from app.services.codigos_de_barras import codigo_util, es_gtin, normalizar_codigo


# ── Valentina y las cadenas, simuladas ────────────────────────────────────────

class ValentinaSimulada:
    """Dice que es el mismo producto todo lo que cumple `regla(nombre)`."""

    def __init__(self, regla=None, falla=False):
        self.regla = regla or (lambda nombre: False)
        self.falla = falla
        self.preguntas: list[list[str]] = []

    async def __call__(self, system, prompt, max_tokens=800, effort=None):
        assert "Valentina" in system
        listado = re.findall(r"^(\d+)\. (?:\[[^\]]*\] )?(.+?)(?: \(marca: .*\))?(?: \(SKU \d+\))?$", prompt, re.M)
        self.preguntas.append([nombre for _, nombre in listado])
        if self.falla:
            raise RuntimeError("Claude no responde")
        si = [int(n) for n, nombre in listado if self.regla(nombre)]
        if '"mismo"' in prompt:
            return json.dumps({"mismo": si[0] if si else None}), 300, 10
        return json.dumps({"mismos": si}), 300, 10


@pytest.fixture
def valentina(monkeypatch):
    def poner(regla=None, falla=False):
        simulada = ValentinaSimulada(regla, falla)
        monkeypatch.setattr(pia, "_ask_claude", simulada)
        return simulada

    # Por defecto, si alguien le pregunta sin querer, la prueba falla.
    def no_se_pregunta(*_a, **_k):
        raise AssertionError("No se tenía que usar la IA")

    monkeypatch.setattr(pia, "_ask_claude", no_se_pregunta)
    return poner


def item(tienda, nombre, precio=100.0, barcode=None, marca=None, sucursal=None, moneda="UYU"):
    return {
        "tienda": tienda, "nombre": nombre, "precio": precio, "precio_lista": None, "sku": None,
        "barcode": barcode, "marca": marca, "url": f"https://{tienda}.example/{sucursal or 'x'}",
        "sucursal_id": sucursal, "sucursal_nombre": sucursal, "relevancia": 100.0, "moneda": moneda,
        "tienda_real": None,
    }


class Cadenas:
    """`buscar(termino, cadenas)` de mentira: {(termino, cadena): [items]}."""

    def __init__(self, catalogo=None, demora=0.0):
        self.catalogo = catalogo or {}
        self.demora = demora
        self.busquedas: list[tuple[str, tuple[str, ...]]] = []

    async def __call__(self, termino, cadenas):
        self.busquedas.append((termino, tuple(cadenas)))
        if self.demora:
            await asyncio.sleep(self.demora)
        return [it for c in cadenas for it in self.catalogo.get((termino, c), [])]


def correr(elegido, candidatos, cadenas, buscar, usar_ia=True, **kw):
    return asyncio.run(mp.buscar_mismo_producto(
        elegido, candidatos, cadenas, usar_ia=usar_ia, buscar=buscar, **kw,
    ))


def coincidencias(resultado):
    return {(c["tienda"], c["nombre"]): c["como"] for c in resultado["coincidencias"]}


# ── Códigos de barras ─────────────────────────────────────────────────────────

def test_el_mismo_codigo_escrito_de_distintas_formas():
    ean = "7730197003661"
    assert normalizar_codigo("07730197003661") == ean       # GTIN-14 / con cero adelante
    assert normalizar_codigo(" 7730197 003661 ") == ean     # con espacios
    assert normalizar_codigo(7730197003661) == ean
    assert normalizar_codigo(None) == ""
    # Un UPC de 12 dígitos, el mismo como EAN-13 y como GTIN-14.
    assert normalizar_codigo("012345678905") == normalizar_codigo("0012345678905") == normalizar_codigo("00012345678905")


def test_que_es_un_codigo_de_barras_de_verdad():
    assert es_gtin("7730197003661") and es_gtin("07730197003661") and es_gtin("012345678905")
    assert not es_gtin("7730197003662")   # dígito verificador mal
    assert not es_gtin("7771")            # código de balanza de El Dorado
    assert not es_gtin("1")               # lo que pone el feed cuando no tiene el código
    assert not es_gtin("")
    # Muy corto para comparar, aunque sea un número.
    assert codigo_util("7771") is None and codigo_util("1") is None
    assert codigo_util("0007730197003661") == "7730197003661"


# ── Parecido y modelo ─────────────────────────────────────────────────────────

TV = 'Televisor LG Smart 50UT7300PSA UHD 4K 50"'


def test_el_codigo_de_modelo_y_no_el_tamano():
    assert mp.modelos_de(TV) == {"50ut7300psa"}
    assert mp.modelos_de("Celular Samsung Galaxy A06 SM-A065M 128GB") == {"sma065m"}
    # Tamaños y cantidades no son modelos.
    assert mp.modelos_de("Refresco Coca Cola Zero 250Cc") == set()
    assert mp.modelos_de("Refresco COCA-COLA funda 2.25 L 6 un.") == set()
    assert mp.modelos_de("Lavarropas 1200rpm 8kg") == set()


def test_prefiltrar_deja_lo_parecido_y_tiene_tope():
    elegido = {"tienda": "FarmaShop", "nombre": TV}
    candidatos = [
        {"tienda": "Fama", "nombre": 'LG Televisor LED Smart 50" 50UT7300PSA 4K'},
        {"tienda": "Botiga", "nombre": 'Televisor LG Smart 65UT7300PSA UHD 4K 65"'},
        {"tienda": "Ta-Ta", "nombre": "Refresco Coca Cola 3L"},
    ]
    nombres = [c["nombre"] for c in mp.prefiltrar(elegido, candidatos)]
    assert nombres[0].startswith("LG Televisor")      # el del mismo modelo, primero
    assert "Refresco Coca Cola 3L" not in nombres      # una gaseosa no se le pregunta
    muchos = [{"tienda": "Fama", "nombre": f'Televisor LG Smart 50UT73{i:02d}PSA 50"'} for i in range(90)]
    assert len(mp.prefiltrar(elegido, muchos)) == mp.TOPE_IA


def test_con_que_se_lo_busca_en_otra_cadena():
    assert mp.consultas_de_texto({"tienda": "FarmaShop", "nombre": TV}) == ["50UT7300PSA"]
    assert mp.consultas_de_texto({"tienda": "Fama", "nombre": TV, "marca": "LG"}) == ["50UT7300PSA", "LG 50UT7300PSA"]
    assert mp.consultas_de_texto({"tienda": "ElDorado", "nombre": "Refresco Coca Cola Retornable 2Lt ."}) == \
        ["refresco coca cola retornable 2lt"]


# ── Solo este producto ────────────────────────────────────────────────────────

COCA_LIGHT = "7730197003661"


def test_con_el_codigo_de_barras_alcanza_y_no_se_usa_la_ia(valentina):
    elegido = item("ElDorado", "Refresco Coca Cola Light Retornable 2Lt", 160, COCA_LIGHT, "COCA COLA")
    candidatos = [
        elegido,
        item("Disco", "Refresco COCA COLA Light 2 L Retornable", 158, "07730197003661"),
        item("Devoto", "Refresco COCA COLA Light 2 L Retornable", 158, COCA_LIGHT),
        item("Geant", "Refresco COCA COLA Light 2 L Retornable", 150, COCA_LIGHT),
        item("Disco", "Refresco COCA COLA Zero 2 L Retornable", 158, "7730197002428"),
        # Ta-Ta manda un número propio: el código no lo encuentra en la lista…
        item("Ta-Ta", "Coca Cola Light Retornable 2 L - Incluye Envase", 165, "1000049917"),
        item("Ta-Ta", "Coca Cola Zero Azúcar Retornable 2 L - Incluye Envase", 165, "1000049884"),
    ]
    # …pero buscándole el EAN, Ta-Ta devuelve solo ese.
    cadenas = Cadenas({(COCA_LIGHT, "Ta-Ta"): [candidatos[5], {**candidatos[5], "sucursal_id": "melo"}]})
    r = correr(elegido, candidatos, ["Ta-Ta", "ElDorado", "GDU"], cadenas)

    assert coincidencias(r) == {
        ("ElDorado", "Refresco Coca Cola Light Retornable 2Lt"): "elegido",
        ("Disco", "Refresco COCA COLA Light 2 L Retornable"): "codigo",
        ("Devoto", "Refresco COCA COLA Light 2 L Retornable"): "codigo",
        ("Geant", "Refresco COCA COLA Light 2 L Retornable"): "codigo",
        ("Ta-Ta", "Coca Cola Light Retornable 2 L - Incluye Envase"): "codigo",
    }
    assert r["nuevos"] == [] and r["sin_encontrar"] == [] and r["sin_tiempo"] == []
    assert r["codigo"] == COCA_LIGHT and r["ia"] == "no_hizo_falta" and r["usage_items"] == []
    assert cadenas.busquedas == [(COCA_LIGHT, ("Ta-Ta",))]


def test_sin_codigo_valentina_compara_marca_modelo_y_tamano(valentina):
    ia = valentina(lambda nombre: "50UT7300PSA" in nombre and "Soporte" not in nombre)
    elegido = item("FarmaShop", TV, 25039)
    candidatos = [
        elegido,
        item("Botiga", TV, 25039),
        item("Botiga", 'Televisor LG Smart 65UT7300PSA UHD 4K 65"', 35071),
        item("Fama", 'LG Televisor LED Smart 50" 50UT7300PSA 4K', 449, moneda="USD"),
        item("Fama", 'LG Televisor QNED Smart 50" 50QNED73ASA', 599, moneda="USD"),
        item("Ta-Ta", "Refresco Coca Cola 3L", 230),
    ]
    amv = item("AMV", "Smart Tv LG 50' UHD 4K 50UT7300PSA WebOS Con Control Remoto", 655, moneda="USD")
    soporte = item("Estación Hogar", "Soporte de pared para TV 50UT7300PSA", 900)
    cadenas = Cadenas({("50UT7300PSA", "AMV"): [amv], ("50UT7300PSA", "Estación Hogar"): [soporte]})
    r = correr(elegido, candidatos, ["FarmaShop", "Botiga", "Fama", "AMV", "Estación Hogar"], cadenas)

    assert coincidencias(r) == {
        ("FarmaShop", TV): "elegido",
        ("Botiga", TV): "ia",
        ("Fama", 'LG Televisor LED Smart 50" 50UT7300PSA 4K'): "ia",
    }
    assert r["nuevos"] == [{**amv, "como": "ia"}]
    assert r["sin_encontrar"] == ["Estación Hogar"]
    assert r["ia"] == "usada" and r["codigo"] is None
    assert len(r["usage_items"]) == 2  # la lista y lo que trajo la búsqueda nueva
    # A Valentina no se le pregunta por una gaseosa, sí por el de 65".
    assert "Refresco Coca Cola 3L" not in ia.preguntas[0]
    assert 'Televisor LG Smart 65UT7300PSA UHD 4K 65"' in ia.preguntas[0]
    assert ia.preguntas[1] == [amv["nombre"], soporte["nombre"]]
    # Sin EAN no se busca por código: solo por modelo.
    assert cadenas.busquedas == [("50UT7300PSA", ("AMV", "Estación Hogar"))]


def test_sin_el_permiso_de_ia_igual_encuentra_por_modelo(valentina):
    elegido = item("FarmaShop", TV)
    candidatos = [elegido, item("Fama", 'LG Televisor LED Smart 50" 50UT7300PSA 4K'),
                  item("Fama", 'LG Televisor QNED Smart 50" 50QNED73ASA')]
    amv = item("AMV", "Smart Tv LG 50' UHD 4K 50UT7300PSA WebOS")
    r = correr(elegido, candidatos, ["FarmaShop", "Fama", "AMV"], Cadenas({("50UT7300PSA", "AMV"): [amv]}), usar_ia=False)
    assert coincidencias(r)[("Fama", 'LG Televisor LED Smart 50" 50UT7300PSA 4K')] == "modelo"
    assert ("Fama", 'LG Televisor QNED Smart 50" 50QNED73ASA') not in coincidencias(r)
    assert r["nuevos"] == [{**amv, "como": "modelo"}]
    assert r["ia"] == "sin_permiso"


def test_si_valentina_falla_sigue_por_modelo_y_no_la_espera_de_nuevo(valentina):
    ia = valentina(falla=True)
    elegido = item("FarmaShop", TV)
    candidatos = [elegido, item("Fama", 'LG Televisor LED Smart 50" 50UT7300PSA 4K')]
    amv = item("AMV", "Smart Tv LG 50' UHD 4K 50UT7300PSA WebOS")
    r = correr(elegido, candidatos, ["FarmaShop", "Fama", "AMV"], Cadenas({("50UT7300PSA", "AMV"): [amv]}))
    assert r["ia"] == "fallo"
    assert set(coincidencias(r).values()) == {"elegido", "modelo"}
    assert len(r["nuevos"]) == 1
    assert len(ia.preguntas) == 1


def test_el_ean_que_confirma_valentina_sirve_para_buscar_en_las_que_faltan(valentina):
    original = "7730197001377"  # Coca Cola Original Retornable 2 L
    valentina(lambda nombre: "COCA COLA 2 L Retornable" in nombre)
    # El Dorado la tiene con un código de balanza, que no sirve.
    elegido = item("ElDorado", "Refresco Coca Cola Retornable 2Lt .", 155, "7771", "COCA COLA")
    disco = item("Disco", "Refresco COCA COLA 2 L Retornable", 150, original)
    candidatos = [elegido, disco, item("Disco", "Refresco COCA COLA 1 L Retornable", 100, "7730197000806")]
    tata = [item("Ta-Ta", "Coca Cola Retornable 2 L - Incluye Envase", 165, "1000049915", sucursal=s)
            for s in ("montevideo", "salto")]
    cadenas = Cadenas({(original, "Ta-Ta"): tata})
    r = correr(elegido, candidatos, ["ElDorado", "GDU", "Ta-Ta"], cadenas)

    assert coincidencias(r) == {
        ("ElDorado", "Refresco Coca Cola Retornable 2Lt ."): "elegido",
        ("Disco", "Refresco COCA COLA 2 L Retornable"): "ia",
    }
    assert r["nuevos"] == [{**t, "como": "codigo"} for t in tata]  # con sus dos sucursales
    assert r["codigo"] == original and r["sin_encontrar"] == []
    assert cadenas.busquedas == [(original, ("Ta-Ta",))]


def test_cuenta_solo_lo_de_las_cadenas_elegidas(valentina):
    elegido = item("ElDorado", "Refresco Coca Cola Light Retornable 2Lt", barcode=COCA_LIGHT)
    candidatos = [elegido, item("Disco", "Refresco COCA COLA Light 2 L Retornable", barcode=COCA_LIGHT)]
    r = correr(elegido, candidatos, ["ElDorado"], Cadenas())
    assert coincidencias(r) == {("ElDorado", "Refresco Coca Cola Light Retornable 2Lt"): "elegido"}


def test_si_una_cadena_tarda_demasiado_se_corta_y_lo_dice(valentina):
    elegido = item("FarmaShop", TV)
    r = correr(elegido, [elegido], ["FarmaShop", "AMV", "Fama"], Cadenas(demora=5), usar_ia=False, tope_segundos=0.2)
    assert r["sin_tiempo"] == ["AMV", "Fama"] and r["sin_encontrar"] == []


# ── Comparar con Tienda Inglesa ───────────────────────────────────────────────

FOTO = "https://prod-resize.tiendainglesa.com.uy/images/large"
FEED = (
    "id;title;price;image_link;sale_price;brand;gtin\r\n"
    f'453094;"COCA-COLA Zero Retornable 2 L";"UYU 141";"{FOTO}/P453094-1.jpg?1";;Coca-Cola;07730197002428\r\n'
    f'330287;"COCA-COLA Light Retornable 2 L";"UYU 142";"{FOTO}/P330287-1.jpg?1";"UYU 129";Coca-Cola;7730197003661\r\n'
    f'306915;"COCA-COLA Original Retornable 2 L";"UYU 142";"{FOTO}/P306915-1.jpg?1";;Coca-Cola;1\r\n'
    f'161;"Leche CONAPROLE Fresca Entera Sachet 1 L";"UYU 45,20";"{FOTO}/P000161-3.jpg?1";;Conaprole;\r\n'
    f'900100;"Smart TV LG 50"" UHD 4K 50UT7300PSA";"USD 429";"{FOTO}/P900100-1.jpg?1";;LG;1\r\n'
    f'900101;"Smart TV LG 65"" UHD 4K 65UT7300PSA";"USD 649";"{FOTO}/P900101-1.jpg?1";;LG;1\r\n'
)


def _catalogo():
    return ti.leer_catalogo(io.StringIO(FEED, newline=""), datetime(2026, 12, 3, tzinfo=timezone.utc))


def test_el_catalogo_guarda_el_gtin_normalizado_y_lo_indexa():
    cat = _catalogo()
    assert cat.por_sku["453094"].gtin == "7730197002428"   # sin el cero de adelante
    assert cat.por_sku["306915"].gtin is None               # «1» no es un código
    assert cat.por_sku["161"].gtin is None                  # vacío
    assert set(cat.por_gtin) == {"7730197002428", "7730197003661"}
    assert ti.como_json(cat.por_sku["330287"])["gtin"] == "7730197003661"
    # Un feed sin la columna gtin se sigue leyendo.
    sin = ti.leer_catalogo(io.StringIO("id;title;price;image_link;sale_price\r\n1;Algo;UYU 1;;\r\n", newline=""))
    assert sin.por_sku["1"].gtin is None and sin.por_gtin == {}


def equivalente(nombre, marca=None, codigos=(), usar_ia=True):
    return asyncio.run(mp.equivalente_ti(_catalogo(), nombre, marca, list(codigos), usar_ia=usar_ia))


def test_el_equivalente_por_codigo_de_barras_no_usa_ia(valentina):
    r = equivalente("Refresco Coca Cola Light Retornable 2Lt", "COCA COLA", ["1000049917", "07730197003661"])
    assert (r["producto"].sku, r["como"], r["ia"]) == ("330287", "codigo", "no_hizo_falta")


def test_el_equivalente_por_nombre_lo_confirma_valentina(valentina):
    ia = valentina(lambda nombre: nombre == "COCA-COLA Original Retornable 2 L")
    r = equivalente("Refresco Coca Cola Retornable 2Lt .", "COCA COLA", ["7771"])
    assert (r["producto"].sku, r["como"], r["ia"]) == ("306915", "ia", "usada")
    # Le mostró los de la marca, no la leche.
    assert "COCA-COLA Original Retornable 2 L" in ia.preguntas[0]
    assert all("CONAPROLE" not in n for n in ia.preguntas[0])
    assert len(r["usage_items"]) == 1


def test_si_valentina_dice_que_no_hay_no_se_inventa(valentina):
    valentina(lambda nombre: False)
    r = equivalente("Refresco Coca Cola Retornable 2Lt .", "COCA COLA")
    assert r["producto"] is None and r["ia"] == "usada"


# ── Cuando la respuesta de Valentina no se puede leer (prueba de la mañana, 28/12/2026) ──

def _contesta(monkeypatch, texto, salida=40, falla=False):
    """Valentina devuelve `texto` tal cual (con `salida` tokens), o la llamada revienta."""
    pedidos = []

    async def simulada(system, prompt, max_tokens=800, effort=None):
        pedidos.append(max_tokens)
        if falla:
            raise RuntimeError("detalle del proveedor que no tiene que salir")
        return texto, 300, salida

    monkeypatch.setattr(pia, "_ask_claude", simulada)
    return pedidos


COCA = ("Refresco Coca Cola Retornable 2Lt .", "COCA COLA")


def test_el_tope_de_tokens_alcanza_para_contestar(monkeypatch):
    # Con 200 la respuesta llegaba cortada justo en 200 (3 de 3 en producción).
    pedidos = _contesta(monkeypatch, '{"mismo": null}')
    equivalente(*COCA)
    assert pedidos and pedidos[0] >= 400


def test_lee_el_json_aunque_venga_con_texto_alrededor(monkeypatch):
    _contesta(monkeypatch, 'Miro la lista: el {1} no, el "Original" sí.\n```json\n{"mismo": 1}\n```\nListo.')
    r = equivalente(*COCA)
    assert r["ia"] == "usada" and r["producto"] is not None and r["como"] == "ia"
    assert r.get("ia_motivo") is None


def test_el_json_limpio_sigue_andando(monkeypatch):
    _contesta(monkeypatch, '{"mismo": null}')
    r = equivalente(*COCA)
    assert (r["producto"], r["ia"], r.get("ia_motivo")) == (None, "usada", None)


def test_respuesta_cortada_dice_cortada_y_cuenta_el_gasto(monkeypatch):
    tope = mp.TOPE_RESPUESTA_IA
    _contesta(monkeypatch, 'Voy a comparar uno por uno. El 1 es Coca-Cola Original Retornable 2 L, que', salida=tope)
    r = equivalente(*COCA)
    assert (r["producto"], r["ia"], r["ia_motivo"]) == (None, "fallo", "cortada")
    assert r["usage_items"][0]["output_tokens"] == tope   # lo que se gastó se cuenta igual


def test_respuesta_sin_json_dice_formato(monkeypatch):
    _contesta(monkeypatch, "No sé cuál es.", salida=6)
    r = equivalente(*COCA)
    assert (r["ia"], r["ia_motivo"]) == ("fallo", "formato")


def test_si_la_llamada_falla_dice_llamada_y_no_reintenta(monkeypatch):
    pedidos = _contesta(monkeypatch, "", falla=True)
    r = equivalente(*COCA)
    assert (r["producto"], r["ia"], r["ia_motivo"], r["usage_items"]) == (None, "fallo", "llamada", [])
    assert len(pedidos) == 1


def test_vale_el_ultimo_json_y_no_el_ejemplo(monkeypatch):
    # Ramiro, 28/12/2026: con el primero mostraba el producto del ejemplo.
    _contesta(monkeypatch, 'Ejemplo: {"mismo": 3} Respuesta: {"mismo": null}')
    r = equivalente(*COCA)
    assert (r["producto"], r["ia"]) == (None, "usada")
    _contesta(monkeypatch, 'Ejemplo: {"mismos": [1]} Respuesta: {"mismos": []}')
    elegido = {"tienda": "Disco", "nombre": "Refresco Coca Cola 2 L"}
    mismos, _ = asyncio.run(mp.confirmar_con_ia(elegido, [{"tienda": "Fama", "nombre": "Coca Cola Original 2 L"}]))
    assert mismos == []
    # Un objeto anidado no cuenta como de primer nivel.
    assert mp.leer_respuesta('{"mismo": 2, "otro": {"mismo": 5}}', "mismo", 10, 800)["mismo"] == 2


def test_true_no_es_el_producto_1(monkeypatch):
    _contesta(monkeypatch, '{"mismo": true}')
    r = equivalente(*COCA)
    assert (r["producto"], r["ia"]) == (None, "usada")
    _contesta(monkeypatch, '{"mismos": [true]}')
    elegido = {"tienda": "Disco", "nombre": "Refresco Coca Cola 2 L"}
    mismos, _ = asyncio.run(mp.confirmar_con_ia(elegido, [{"tienda": "Fama", "nombre": "Coca Cola Original 2 L"}]))
    assert mismos == []


def test_solo_este_producto_tambien_lee_el_json_con_texto_alrededor(monkeypatch):
    _contesta(monkeypatch, 'Comparando: {"mismos": [1]} es lo que encontré.')
    publicaciones = [{"tienda": "Fama", "nombre": "Coca Cola Original 2 L"}]
    elegido = {"tienda": "Disco", "nombre": "Refresco Coca Cola 2 L"}
    mismos, usage = asyncio.run(mp.confirmar_con_ia(elegido, publicaciones))
    assert mismos == publicaciones and len(usage) == 1


def test_la_api_dice_la_clase_del_error_y_no_el_texto(monkeypatch):
    ti._olvidar()
    monkeypatch.setattr(ti, "_descargar", _catalogo)
    try:
        _contesta(monkeypatch, "", falla=True)
        cliente, _ = _api(monkeypatch, ["precios.search", "precios.productos_ti", "ai.precios"], Cadenas())
        r = cliente.post("/precios/equivalente-ti", json={"nombre": COCA[0], "marca": COCA[1]})
        assert r.status_code == 200, r.text
        assert (r.json()["ia"], r.json()["ia_motivo"]) == ("fallo", "llamada")
        assert "proveedor" not in r.text
        _contesta(monkeypatch, '{"mismo": null}')
        r = cliente.post("/precios/equivalente-ti", json={"nombre": COCA[0], "marca": COCA[1]})
        assert (r.json()["ia"], r.json()["ia_motivo"]) == ("usada", None)
    finally:
        ti._olvidar()


def test_el_equivalente_sin_ia_solo_por_el_mismo_modelo(valentina):
    r = equivalente(TV, usar_ia=False)
    assert (r["producto"].sku, r["como"], r["ia"]) == ("900100", "modelo", "sin_permiso")
    r = equivalente("Refresco Coca Cola Retornable 2Lt .", "COCA COLA", usar_ia=False)
    assert r["producto"] is None and r["ia"] == "sin_permiso"


# ── La API ────────────────────────────────────────────────────────────────────

def _api(monkeypatch, permisos, cadenas: Cadenas):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    from app.api.routes import precios as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    agregados = []

    class SesionFalsa:
        def add(self, fila):
            agregados.append(fila)

        async def commit(self):
            pass

    async def db_falsa():
        yield SesionFalsa()

    usuario = SimpleNamespace(id=7, is_superuser=False, es_externo=False, is_active=True, permissions=list(permisos))
    monkeypatch.setattr(rutas, "_buscar_en_cadenas", cadenas)
    limiter.reset()
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = db_falsa
    app.dependency_overrides[get_current_user] = lambda: usuario
    return TestClient(app), agregados


PEDIDO_TV = {
    "producto": {"tienda": "FarmaShop", "nombre": TV, "marca": None, "barcode": None},
    "candidatos": [
        {"tienda": "FarmaShop", "nombre": TV},
        {"tienda": "Fama", "nombre": 'LG Televisor LED Smart 50" 50UT7300PSA 4K', "marca": None, "barcode": None},
    ],
    "cadenas": ["FarmaShop", "Fama", "AMV", "NoExiste"],
}


def test_la_api_sin_el_permiso_de_ia_usa_codigo_y_modelo(monkeypatch, valentina):
    amv = item("AMV", "Smart Tv LG 50' UHD 4K 50UT7300PSA WebOS", 655, moneda="USD")
    cadenas = Cadenas({("50UT7300PSA", "AMV"): [amv]})
    cliente, agregados = _api(monkeypatch, ["precios.search"], cadenas)
    r = cliente.post("/precios/mismo-producto", json=PEDIDO_TV)
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["ia"] == "sin_permiso"
    assert {(c["tienda"], c["como"]) for c in datos["coincidencias"]} == {("FarmaShop", "elegido"), ("Fama", "modelo")}
    assert [n["tienda"] for n in datos["nuevos"]] == ["AMV"]
    assert datos["sin_encontrar"] == []   # «NoExiste» se ignora
    assert datos["usage"]["input_tokens"] == 0
    # Queda registrado como una búsqueda de precios.
    assert [a.action for a in agregados] == ["precios.search"]
    assert agregados[0].details["solo_este_producto"] == TV


def test_la_api_con_el_permiso_de_ia_le_pregunta_a_valentina(monkeypatch, valentina):
    ia = valentina(lambda nombre: "50UT7300PSA" in nombre)
    cliente, agregados = _api(monkeypatch, ["precios.search", "ai.precios"], Cadenas())
    r = cliente.post("/precios/mismo-producto", json=PEDIDO_TV)
    assert r.status_code == 200, r.text
    assert r.json()["ia"] == "usada" and r.json()["usage"]["input_tokens"] > 0
    assert len(ia.preguntas) == 1
    # Lo que gastó la IA queda anotado junto con la búsqueda.
    assert sorted(type(a).__name__ for a in agregados) == ["AIUsageLog", "AuditLog"]


def test_la_api_pide_poder_buscar_precios(monkeypatch, valentina):
    cliente, _ = _api(monkeypatch, ["ai.precios"], Cadenas())
    assert cliente.post("/precios/mismo-producto", json=PEDIDO_TV).status_code == 403
    assert cliente.post("/precios/equivalente-ti", json={"nombre": TV}).status_code == 403


def test_comparar_con_tienda_pide_el_permiso_de_los_productos_de_tienda(monkeypatch, valentina):
    # Lo de Tienda no queda a la vista de cualquiera (Ivan, 14/12/2026): poder
    # buscar precios no alcanza para ver el producto de Tienda con su precio.
    cliente, _ = _api(monkeypatch, ["precios.search", "ai.precios", "precios.listas"], Cadenas())
    assert cliente.post("/precios/equivalente-ti", json={"nombre": TV}).status_code == 403


def test_la_api_compara_con_tienda_inglesa(monkeypatch, valentina):
    ti._olvidar()
    monkeypatch.setattr(ti, "_descargar", _catalogo)
    try:
        cliente, _ = _api(monkeypatch, ["precios.search", "precios.productos_ti"], Cadenas())
        r = cliente.post("/precios/equivalente-ti", json={"nombre": "Coca Cola Light 2 L", "codigos": ["7730197003661"]})
        assert r.status_code == 200, r.text
        datos = r.json()
        assert datos["como"] == "codigo" and datos["ia"] == "no_hizo_falta"
        assert datos["producto"]["sku"] == "330287"
        assert (datos["producto"]["precio"], datos["producto"]["oferta"]) == (142.0, 129.0)
        assert datos["producto"]["foto_chica"].endswith("/images/small/P330287-1.jpg?1")
        r = cliente.post("/precios/equivalente-ti", json={"nombre": "Algo que no existe en ningún lado"})
        assert r.status_code == 200 and r.json()["producto"] is None
    finally:
        ti._olvidar()


def test_la_api_avisa_si_el_catalogo_no_responde(monkeypatch, valentina):
    def falla():
        raise ti.ErrorDeCatalogo("no respondió")

    ti._olvidar()
    monkeypatch.setattr(ti, "_descargar", falla)
    try:
        cliente, _ = _api(monkeypatch, ["precios.search", "precios.productos_ti"], Cadenas())
        r = cliente.post("/precios/equivalente-ti", json={"nombre": TV})
        assert r.status_code == 503 and "Probá de nuevo" in r.json()["detail"]
    finally:
        ti._olvidar()
