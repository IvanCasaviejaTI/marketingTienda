"""La ficha: el número propio de cada cadena para cada SKU de Tienda Inglesa
(Ivan, 07/12/2026: «encontrar el número que tenga cada uno de los lugares…
para distinguir sus propios productos y… relacionarlo con el SKU que tenemos
de tienda inglesa»).

Sin base: cómo se arma una fila, la búsqueda exacta por número y Buscar
gemelos con la ficha. Con base (TEST_DATABASE_URL): lo que guarda una
persona queda en la ficha, la carga del archivo de la corrida (solo admin,
sin pisar lo de una persona), la consulta, el Excel y Relacionar con Tienda
directo por la ficha. Nada sale a internet.
"""
import asyncio
import io
import json

import pytest

from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.services import fichas
from app.services import relacionados as r
from app.services.scraper.adapters import ProductRecord
from app.services.scraper.live_search import solo_el_del_numero
from test_relacionados import (
    DORADO_COCA, TATA_COCA, TATA_ZERO, Cliente, _buscador, _catalogo, _doña_tina, _mira_como_doña_tina, con_base,
    correr, frecuencias_de_verdad, sin_internet,  # noqa: F401 (fixtures)
)


# ── Sin base ─────────────────────────────────────────────────────────────────

def test_una_fila_de_la_ficha():
    f = fichas.fila_de("306915", {"tienda": "Devoto", "sku": " 590674 ", "nombre": "Coca", "url": "https://x/p"}, "ia")
    assert (f["grupo"], f["codigo"], f["como"]) == ("GDU", "590674", "ia")
    assert fichas.fila_de("306915", {"tienda": "Ta-Ta", "sku": None, "nombre": "Coca"}, "ia") is None
    assert fichas.fila_de("306915", {"tienda": "Ta-Ta", "sku": "6087", "nombre": "Coca"}, "a_mano") is None
    assert fichas.fila_de("306915", {"tienda": "Ta-Ta", "sku": "6087", "nombre": "Coca"}, "ficha") is None
    assert fichas.tiendas_de("GDU") == ("Disco", "Devoto", "Geant") and fichas.tiendas_de("Ta-Ta") == ("Ta-Ta",)
    # GDU una sola vez aunque la corrida la proponga en Disco, Devoto y Géant.
    filas = fichas.filas_de_propuestas({"306915": [
        {"tienda": t, "sku": "1", "nombre": "Coca", "como": "ia"} for t in ("Disco", "Devoto", "Geant")]})
    assert len({(f["ti_sku"], f["grupo"]) for f in filas}) == 1


def _registro(sku, barcode=None):
    return ProductRecord(tienda="Ta-Ta", nombre=f"Producto {sku}", precio=10, precio_lista=None, moneda="UYU",
                         sku=sku, barcode=barcode, marca=None, categoria=None, url=f"https://x/{sku}/p",
                         sucursal_id="tatauymontevideo", sucursal_nombre="Montevideo", relevancia=100)


def test_buscar_un_numero_trae_solo_ese():
    """El buscador de Ta-Ta trae para «166» también el 165735, el 166864…
    (eran 300, todos con relevancia 100)."""
    registros = [_registro("165735"), _registro("166"), _registro("166864")]
    assert [x.sku for x in solo_el_del_numero("166", registros)] == ["166"]
    assert [x.sku for x in solo_el_del_numero("7790001", [_registro("9", "7790001"), _registro("10")])] == ["9"]
    # Sin ninguno justo, queda como estaba; con palabras, no se toca.
    assert len(solo_el_del_numero("999", registros)) == 3
    assert len(solo_el_del_numero("coca 166", registros)) == 3


def test_gemelos_con_la_ficha(monkeypatch, sin_internet):
    """Con la ficha, en Ta-Ta se busca primero por su número y ese es el
    sugerido, sin preguntarle a Doña Tina (que mira solo El Dorado)."""
    cat = _catalogo()
    coca = cat.por_sku["306915"]
    llamadas = []
    buscar = _buscador({
        ("6087", "Ta-Ta"): [TATA_COCA, {**TATA_ZERO, "sku": "60871"}],
        ("coca cola retornable", "Ta-Ta"): [TATA_ZERO],
        ("coca cola retornable", "ElDorado"): [DORADO_COCA],
    }, llamadas=llamadas)
    _doña_tina(monkeypatch, sin_internet, _mira_como_doña_tina)
    ficha = [{"grupo": "Ta-Ta", "codigo": "6087", "como": "ia"}, {"grupo": "GDU", "codigo": "1", "como": "ia"}]
    res = asyncio.run(r.buscar_gemelos(coca, ["Ta-Ta", "ElDorado"], usar_ia=True, cat=cat, buscar=buscar,
                                       ficha=ficha))
    assert ("6087", "Ta-Ta") in llamadas and not any(c in ("Disco", "Devoto", "Geant") for _, c in llamadas)
    sugeridos = {c["tienda"]: c for c in res["candidatos"] if c["sugerido"]}
    assert sugeridos["Ta-Ta"]["sku"] == "6087" and sugeridos["Ta-Ta"]["como"] == "ficha"
    assert "60871" not in {c["sku"] for c in res["candidatos"]}
    # A Doña Tina le llegó solo El Dorado.
    textos = " ".join(b["text"] for b in sin_internet[0] if b["type"] == "text")
    assert "ElDorado" in textos and "Ta-Ta" not in textos
    # Lo «para revisar» de la ficha se busca, pero no decide.
    res = asyncio.run(r.buscar_gemelos(coca, ["Ta-Ta"], usar_ia=False, cat=cat, buscar=buscar,
                                       ficha=[{"grupo": "Ta-Ta", "codigo": "6087", "como": "revisar"}]))
    coca_tata = next(c for c in res["candidatos"] if c["sku"] == "6087")
    assert coca_tata["ficha"] == "revisar" and coca_tata["como"] != "ficha"


# ── Con base ─────────────────────────────────────────────────────────────────

def _linea(**kw):
    base = {"ti_sku": "306915", "cadena": "Ta-Ta", "id_cadena": "6087", "nombre": TATA_COCA["nombre"],
            "url": TATA_COCA["url"], "barcode": "7730197001377", "como": "ia", "coincidencia": 92}
    return json.dumps({**base, **kw}, ensure_ascii=False)


@con_base
def test_la_ficha_de_punta_a_punta(sin_internet, monkeypatch):
    from openpyxl import load_workbook

    async def prueba(d):
        santi, admin = Cliente(d.http, d.santi), Cliente(d.http, d.admin)
        # Santiago guarda a mano la Coca-Cola de El Dorado: queda en la ficha como suya.
        res = await santi.post("/relacionados", json={"ti_sku": "306915", "nueva_lista": "Gaseosas relacionadas",
                                                       "productos": [{**DORADO_COCA, "como": "codigo"}]})
        assert res.status_code == 201, res.text
        res = await santi.get("/fichas", params={"skus": "306915"})
        assert res.status_code == 200, res.text
        assert [(f["grupo"], f["codigo"], f["como"]) for f in res.json()["fichas"]["306915"]] == [
            ("ElDorado", "27540", "persona")]

        # La corrida: Ta-Ta por Doña Tina, GDU en sus tres cadenas, una que
        # quiere pisar lo de Santiago y una que no se puede leer.
        archivo = "\n".join([
            _linea(),
            *(_linea(cadena=t, id_cadena="590001", nombre="Coca-Cola 2 L", url=f"https://{t}/p") for t in
              ("Disco", "Devoto", "Geant")),
            _linea(cadena="ElDorado", id_cadena="99999", como="ia"),
            _linea(ti_sku="34888", cadena="Ta-Ta", id_cadena="555", nombre="Bridge", como="revisar"),
            "no es json",
        ]) + "\n"
        archivos = {"archivo": ("ficha.jsonl", archivo.encode("utf-8"), "application/json")}
        assert (await santi.post("/fichas/cargar", files=archivos)).status_code == 403
        res = await admin.post("/fichas/cargar", files=archivos)
        assert res.status_code == 201, res.text
        assert res.json()["invalidas"] == 1 and res.json()["skus"] == 2
        # Dos veces no duplica; lo «para revisar» no pisa lo confirmado.
        assert (await admin.post("/fichas/cargar", files=archivos)).status_code == 201
        peor = _linea(id_cadena="7", como="revisar")
        res = await admin.post("/fichas/cargar", files={"archivo": ("f.jsonl", peor.encode(), "application/json")})
        assert res.status_code == 201
        res = await santi.get("/fichas", params={"skus": "306915,34888,no-existe"})
        coca = {f["grupo"]: f for f in res.json()["fichas"]["306915"]}
        assert [f["grupo"] for f in res.json()["fichas"]["306915"]] == ["GDU", "Ta-Ta", "ElDorado"]
        assert coca["Ta-Ta"]["codigo"] == "6087" and coca["Ta-Ta"]["confirmada"]
        assert coca["ElDorado"]["codigo"] == "27540" and coca["ElDorado"]["como"] == "persona"
        assert coca["GDU"]["tiendas"] == ["Disco", "Devoto", "Geant"]
        assert res.json()["fichas"]["34888"][0]["confirmada"] is False
        resumen = (await santi.get("/fichas/resumen")).json()
        assert resumen["skus"] == 2 and [c["grupo"] for c in resumen["cadenas"]] == ["GDU", "Ta-Ta", "ElDorado"]

        # El Excel, como la planilla de pricing: la ficha entera es lo de Tienda,
        # con su permiso aparte (las listas no alcanzan), y queda anotado quién la bajó.
        assert (await santi.get("/fichas/excel")).status_code == 403
        res = await Cliente(d.http, d.de_tienda).get("/fichas/excel")
        assert res.status_code == 200
        async with d.Sesion() as s:
            bajadas = (await s.execute(select(AuditLog.user_id).where(AuditLog.action == "fichas.excel"))).scalars().all()
        assert d.de_tienda.id in bajadas and d.santi.id not in bajadas
        libro = load_workbook(io.BytesIO(res.content))
        filas = list(libro["Ficha"].iter_rows(values_only=True))
        assert filas[0] == ("SKU Tienda Inglesa", "Producto", "Código de barras", "GDU (Disco, Devoto, Géant)",
                            "Ta-Ta", "El Dorado")
        assert filas[2] == ("306915", "COCA-COLA Original Retornable 2 L", "7730197001377", "590001", "6087", "27540")
        assert len(list(libro["Detalle"].iter_rows())) == 1 + 4

        # Relacionar con Tienda: el de Ta-Ta va directo por la ficha.
        res = await santi.post("/relacionados/ti-para", json={"producto": {**TATA_COCA, "barcode": None}})
        assert res.status_code == 200, res.text
        assert res.json()["como"] == "ficha" and res.json()["elegido"]["sku"] == "306915"
        assert sin_internet == []

        # Sin ninguno de los dos permisos, no.
        assert (await Cliente(d.http, d.sin_listas).get("/fichas", params={"skus": "1"})).status_code == 403
    correr(prueba)


@con_base
def test_relacionar_la_lista_usa_la_ficha(sin_internet, monkeypatch):
    """Los productos de la lista cuyo número ya está en la ficha van directo,
    sin preguntarle a Doña Tina."""
    _doña_tina(monkeypatch, sin_internet, lambda bloques: json.dumps({"elegidos": {}}))

    async def prueba(d):
        async with d.Sesion() as s:
            await fichas.anotar(s, [fichas.fila_de("306915", TATA_COCA, "ia"), fichas.fila_de("306915", DORADO_COCA, "foto")])
            await s.commit()
        res = await Cliente(d.http, d.santi).post(f"/relacionados/lista/{d.monitoreo.id}")
        assert res.status_code == 200, res.text
        assert res.json()["relacionados"] >= 2
        lista = (await Cliente(d.http, d.santi).get(f"/watchlist/{d.monitoreo.id}")).json()
        por_tienda = {it["tienda"]: it for it in lista["items"] if it["sku"] in ("6087", "27540")}
        assert {it["como"] for it in por_tienda.values()} == {"ficha"}
        # La pregunta a Doña Tina (si hubo) no llevó la Coca-Cola.
        for bloques in sin_internet:
            assert "Coca Cola Retornable 2 L - Incluye Envase" not in " ".join(
                b["text"] for b in bloques if b["type"] == "text")
    correr(prueba)
