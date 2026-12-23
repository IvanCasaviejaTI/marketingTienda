"""El cruce de solo lectura con Salesforce de Clientes VIP (app/services/clientes_vip_salesforce.py), con un conector
FALSO (filas inventadas: documentos que no son de nadie) y, la sincronización, con una base de verdad (TEST_DATABASE_URL)
adentro de una transacción que se deshace.

Cruza por documento (también por los números de _ContactKey y de V_ExternalId__c, y dice por qué campo), descarta lo
que no es 1 a 1, cuenta los sin documento y los inválidos, completa el año de nacimiento solo donde el archivo no lo
trae, suma los tickets recientes y la muestra de líneas, y no deja ningún documento en ningún lado.
"""
from __future__ import annotations

import gzip
import json
import os
from datetime import date

import pytest

from app.connectors import sfmc_lectura as sf
from app.services import clientes_vip_documento as doc
from app.services import clientes_vip_salesforce as sfv

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")
if URL:
    from sqlalchemy import text
    from test_tablero_agencia_api import Cliente, _persona, correr

CLAVE = "clave-inventada-del-cruce"


def _cedula(base: str) -> str:
    """Una cédula inventada válida (base de 7 dígitos con su dígito verificador)."""
    return base + str(doc.digito_verificador(base))


# Nuestros clientes (inventados) y su cédula; en Salesforce, los contactos de los socios VIP.
NUESTROS = {9_400_001: _cedula("3000001"), 9_400_002: _cedula("3000002"), 9_400_003: _cedula("3000003"),
            9_400_004: _cedula("3000004"), 9_400_005: _cedula("3000005")}
CONTACTOS = [
    {"Id": "C1", "V_Document__c": "3.000.001-" + NUESTROS[9_400_001][-1], "V_DocumentCountry__c": "UY",
     "_ContactKey": "", "V_ExternalId__c": "", "Birthdate": "1980-05-03T00:00:00"},
    # Sin documento, pero el _ContactKey sale de la cédula.
    {"Id": "C2", "V_Document__c": "", "_ContactKey": "UY-" + NUESTROS[9_400_002], "V_ExternalId__c": "",
     "Birthdate": "1/2/1975 12:00:00 AM"},
    # Dos contactos con el mismo documento: no es 1 a 1, se descarta.
    {"Id": "C3", "V_Document__c": NUESTROS[9_400_003], "_ContactKey": "", "V_ExternalId__c": ""},
    {"Id": "C4", "V_Document__c": NUESTROS[9_400_003], "_ContactKey": "", "V_ExternalId__c": ""},
    # Un documento que no se puede leer y uno sin nada.
    {"Id": "C5", "V_Document__c": "000", "_ContactKey": "", "V_ExternalId__c": ""},
    {"Id": "C6", "V_Document__c": "", "_ContactKey": "abc", "V_ExternalId__c": ""},
    # Por el external id (con el año que el archivo SÍ trae: no se pisa).
    {"Id": "C7", "V_Document__c": "", "_ContactKey": "", "V_ExternalId__c": "EXT" + NUESTROS[9_400_004],
     "Birthdate": "1999-01-01"},
]
SOCIOS = [{"Id": f"S{c['Id'][1:]}", "ContactId": c["Id"], "V_VIPClient__c": "True"} for c in CONTACTOS]


def _nuestros_hash() -> dict[str, set[int]]:
    salida: dict[str, set[int]] = {}
    for i, c in NUESTROS.items():
        for h in doc.hashes(c, CLAVE)[0]:
            salida.setdefault(h, set()).add(i)
    return salida


def test_cruzar_solo_1_a_1_y_por_que_campo():
    cruces, n = sfv.cruzar(CONTACTOS, _nuestros_hash(), CLAVE)
    assert {i: x["contacto"] for i, x in cruces.items()} == {9_400_001: "C1", 9_400_002: "C2", 9_400_004: "C7"}
    assert n["por_campo"] == {"documento": 1, "contact_key": 1, "external_id": 1}
    assert n["ambiguos"] == 2 and n["documento_invalido"] == 1 and n["sin_documento"] == 3
    # Con otra clave no cruza nada (el hash depende de la clave del servidor).
    assert sfv.cruzar(CONTACTOS, _nuestros_hash(), CLAVE + "x")[0] == {}


def _id_de_salesforce_que_da(cedula: str) -> str:
    """Un Id alfanumérico (inventado, con la forma de uno de Salesforce) cuyos dígitos, juntos, dan esa cédula."""
    letras = "AbCdEfGhIj"
    return "".join(d + letras[k] for k, d in enumerate(cedula)) + "XY"


def test_el_documento_manda_y_un_id_de_salesforce_no_es_una_cedula():
    nuestros = _nuestros_hash()
    # El documento cruza con 9.400.001 y los dígitos de su ContactKey (un Id con letras) dan la cédula de 9.400.002.
    # Antes se juntaban: {A, B}, «ambiguo», y se perdía el cruce bueno.
    bueno = {"Id": "K1", "V_Document__c": NUESTROS[9_400_001], "V_DocumentCountry__c": "UY",
             "_ContactKey": _id_de_salesforce_que_da(NUESTROS[9_400_002]), "V_ExternalId__c": ""}
    cruces, n = sfv.cruzar([bueno], nuestros, CLAVE)
    assert {i: x["campo"] for i, x in cruces.items()} == {9_400_001: "documento"} and n["ambiguos"] == 0
    # Sin documento, un Id alfanumérico cuyos dígitos dan por casualidad la cédula de un VIP: no cruza (antes, ese
    # cliente quedaba como socio con la marca y con el año de nacimiento de otra persona).
    casual = {"Id": "K2", "V_Document__c": "", "_ContactKey": _id_de_salesforce_que_da(NUESTROS[9_400_003]),
              "V_ExternalId__c": "", "Birthdate": "1950-01-01"}
    assert sfv.cruzar([casual], nuestros, CLAVE)[0] == {}
    assert sfv._numero("0035f00000AbCdEFAB") is None
    assert sfv._numero("UY-" + NUESTROS[9_400_002]) == NUESTROS[9_400_002]
    assert sfv._numero("3.000.002-" + NUESTROS[9_400_002][-1]) == NUESTROS[9_400_002]


def test_el_mes_de_un_ticket_es_el_de_montevideo():
    # 23:30 en UTC del 30/11 son las 20:30 en Montevideo: noviembre. La 1 en UTC del 1/12 son las 22 del 30/11: también.
    assert sfv.mes_en_montevideo("2026-11-30T23:30:00.000Z") == "2026-11"
    assert sfv.mes_en_montevideo("2026-12-01T01:00:00Z") == "2026-11"
    assert sfv.mes_en_montevideo("2026-12-01T01:00:00-03:00") == "2026-12"
    assert sfv.mes_en_montevideo("12/1/2026 1:00:00 AM") == "2026-12"
    assert sfv.mes_en_montevideo("") is None
    # Los meses de los tickets son los cerrados: sin el de hoy, que está a medias.
    assert sfv._meses_recientes(2, date(2026, 12, 22)) == [date(2026, 10, 1), date(2026, 11, 1)]
    assert sfv._meses_recientes(1, date(2027, 1, 3)) == [date(2026, 12, 1)]


def test_los_tickets_con_pocos_clientes_y_la_parte_de_la_venta_es_estimacion():
    por_mes = {"2026-10": {"tickets": 40, "total": 122_000.0, "puntos": 400.0, "clientes": set(range(12))},
               "2026-11": {"tickets": 5, "total": 9_000.0, "puntos": 50.0, "clientes": {1, 2, None}}}
    t = {x["mes"]: x for x in sfv.tickets_por_mes(por_mes, {"2026-10": 100_000, "2026-11": 8_000})}
    # Con menos de 10 clientes en el mes, solo cuántos son (sería la compra de una o dos personas).
    assert t["2026-11"] == {"mes": "2026-11", "clientes": 2, "aviso": "Menos de 10 clientes en el mes: solo cuántos son."}
    # Con más: la parte de la venta VIP como rango (el total puede venir con IVA), con «Estimación» y su regla.
    p = t["2026-10"]["pct_de_la_venta_vip"]
    assert p["es_estimacion"] and p["rango"] == [100.0, 122.0] and "Estimación" in p["regla"]
    assert t["2026-10"]["total"] == 122_000 and t["2026-10"]["clientes"] == 12


class Falso:
    """El conector de solo lectura, de mentira: devuelve filas inventadas según la tabla y el filtro."""

    def __init__(self):
        self.lecturas: list[tuple[str, tuple]] = []

    async def leer(self, tabla, columnas=None, filtro=None, paginas_max=None):
        self.lecturas.append((tabla, filtro.valores if filtro and not filtro.y else ()))
        if tabla == "LoyaltyProgramMember_Salesforce":
            return sf.Lectura(SOCIOS, 1, False)
        if tabla == "Contact_Salesforce":
            return sf.Lectura([c for c in CONTACTOS if c["Id"] in filtro.valores], 1, False)
        if tabla == "VN_Receipt__c_Salesforce":
            socios = set(filtro.y[0].valores)
            filas = [{"Id": f"T{k}", "V_LoyaltyProgramMember__c": s, "V_Fechahora__c": f"2026-1{1 + k % 2}-05T10:00:00",
                      "V_TotalAmount__c": "1000", "V_Puntos__c": "10", "V_Revertido__c": "false"}
                     for k, s in enumerate(sorted(socios))]
            filas.append({"Id": "TR", "V_LoyaltyProgramMember__c": "S1", "V_Fechahora__c": "2026-12-01T10:00:00",
                          "V_TotalAmount__c": "999999", "V_Revertido__c": "true"})        # revertido: no cuenta
            return sf.Lectura(filas, 1, True)                                             # y llegó al tope: parcial
        if tabla == "VN_ReceiptItem__c_Salesforce":
            return sf.Lectura([{"V_Receipt__c": "T0", "V_Articulo__c": "000123"}, {"V_Receipt__c": "T1", "V_Articulo__c": ""}],
                              1, False)
        raise AssertionError(tabla)


@_con_base
def test_sincronizar_de_punta_a_punta(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "VIP_CEDULA_SAL", CLAVE)

    async def prueba(d):
        async with d.Sesion() as s:
            for i, c in NUESTROS.items():
                await s.execute(text(
                    "INSERT INTO vip_clientes (id_cliente, segmento, riesgo, venta_esperada, venta_12m, venta_3m, "
                    "venta_3m_antes, margen_12m, tickets_12m, meses_con_compra, parte_ecommerce) "
                    "VALUES (:i, 'Estable', 0, 0, 0, 0, 0, 0, 0, 0, 0)"), {"i": i})
                await doc.guardar(s, [(i, doc.hashes(c, CLAVE)[0])], "d", None)
                for mes in (date(2026, 11, 1), date(2026, 12, 1)):
                    await s.execute(text(
                        "INSERT INTO vip_cliente_mes (id_cliente, mes, venta, margen, unidades, tickets, dias, carga_id) "
                        "VALUES (:i, :m, 2000, 0, 1, 1, 1, 1)"), {"i": i, "m": mes})
            # Un VIP sin la cédula cargada.
            await s.execute(text(
                "INSERT INTO vip_clientes (id_cliente, segmento, riesgo, venta_esperada, venta_12m, venta_3m, "
                "venta_3m_antes, margen_12m, tickets_12m, meses_con_compra, parte_ecommerce) "
                "VALUES (9400009, 'Estable', 0, 0, 0, 0, 0, 0, 0, 0, 0)"))
            # El archivo de Fidelidad ya trae el año de 9.400.004: Salesforce no lo pisa.
            await s.execute(text("INSERT INTO vip_cliente_persona (id_cliente, sexo, anio_nacimiento, fuente_sexo, "
                                 "fuente_anio) VALUES (9400004, 1, 1970, 'a', 'a')"))
            await s.execute(text("INSERT INTO vip_articulo_marca (sku, marca_propia) VALUES ('000123', true)"))
            await s.commit()
        falso = Falso()
        r = await sfv.sincronizar(fabrica=d.Sesion, conector=falso, hoy=date(2026, 12, 22), motivo="prueba")
        assert r == {"estado": "lista", "error": None}
        async with d.Sesion() as s:
            cruce = {int(i): (sid, mv) for i, sid, mv in (await s.execute(text(
                "SELECT id_cliente, socio_id, marca_vip FROM vip_cliente_salesforce"))).all()}
            anios = {int(i): (a, f) for i, a, f in (await s.execute(text(
                "SELECT id_cliente, anio_nacimiento, fuente_anio FROM vip_cliente_persona"))).all()}
            datos = (await s.execute(text("SELECT datos FROM vip_calculo WHERE clave = 'salesforce:cruce'"))).scalar()
        assert cruce == {9_400_001: ("S1", True), 9_400_002: ("S2", True), 9_400_004: ("S7", True)}
        assert anios[9_400_001] == (1980, "s") and anios[9_400_002] == (1975, "s") and anios[9_400_004] == (1970, "a")
        resumen = json.loads(gzip.decompress(datos))
        assert resumen["cruzan"] == 3 and resumen["ambiguos"] == 2 and resumen["parcial"]
        # De los nuestros: 3 cruzaron (con la marca), 1 no tiene la cédula cargada y 2 la tienen y no cruzaron (no se
        # sabe si son socios sin la marca o contactos sin el documento). Antes: «3 sin la marca».
        assert resumen["nuestros_vip"] == 6 and resumen["nuestros_con_la_marca"] == 3
        assert resumen["nuestros_sin_cedula"] == 1 and resumen["nuestros_con_cedula_sin_cruce"] == 2
        assert "nuestros_sin_la_marca" not in resumen and "Solo se leen" in resumen["regla_marca"]
        assert resumen["socios_vip_en_salesforce"] == 7 and resumen["anios_completados"] == 2
        # Los tickets: solo meses cerrados (diciembre está a medias: afuera) y, con menos de 10 clientes en el mes,
        # solo cuántos son.
        assert resumen["meses_de_tickets"] == ["2026-10", "2026-11"]
        assert resumen["tickets"] == [{"mes": "2026-11", "clientes": 2,
                                       "aviso": "Menos de 10 clientes en el mes: solo cuántos son."}]
        assert resumen["muestra_de_lineas"] == {"tickets_de_la_muestra": 2, "lineas": 2, "con_articulo": 1,
                                                "en_el_catalogo": 1}
        # Ningún documento en lo guardado (ni una parte), ni el número de ningún cliente.
        texto = json.dumps(resumen)
        for i, c in NUESTROS.items():
            assert c not in texto and c[:7] not in texto and str(i) not in texto
        # Los contactos se leyeron de a 400 como mucho, y solo los de los socios VIP.
        contactos = [v for t, v in falso.lecturas if t == "Contact_Salesforce"]
        assert len(contactos) == 1 and set(contactos[0]) == {c["Id"] for c in CONTACTOS}
        # El estado y la ficha.
        async with d.Sesion() as s:
            e = await sfv.estado(s)
            assert e["cruce"]["cruzan"] == 3 and e["clave_de_cedulas"] and e["ultima"]["estado"] == "lista"
            assert (await sfv.de_un_cliente(s, 9_400_001))["marca_vip"] is True
            # Con la cédula y sin cruce: no se sabe (antes decía «no es socio»).
            x = await sfv.de_un_cliente(s, 9_400_005)
            assert x["socio"] is None and x["marca_vip"] is None and "socio sin la marca" in x["texto"]
            # Sin la cédula: el «Acá va».
            x = await sfv.de_un_cliente(s, 9_400_009)
            assert x["socio"] is None and "Acá va" in x["aca_va"] and "Fidelidad" in x["aca_va"]
        # Si cambia la clave, lo avisa.
        monkeypatch.setattr(settings, "VIP_CEDULA_SAL", CLAVE + "-nueva")
        async with d.Sesion() as s:
            assert "volver a subir" in (await sfv.estado(s))["aviso"]
    correr(prueba)


@_con_base
def test_sin_la_clave_la_sincronizacion_falla_sin_romper_nada(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "VIP_CEDULA_SAL", "")

    async def prueba(d):
        r = await sfv.sincronizar(fabrica=d.Sesion, conector=Falso(), hoy=date(2026, 12, 22))
        assert r["estado"] == "fallo" and "VIP_CEDULA_SAL" in r["error"]
        emi = Cliente(d.http, await _persona(d, "Emi Salesforce", permisos=("clientes_vip.view", "clientes_vip.cargar")))
        r = await emi.post("/clientes-vip/salesforce/sincronizar")
        assert r.status_code == 409 and "Acá va" in r.text
        e = (await emi.get("/clientes-vip/salesforce/estado")).json()
        assert e["configurada"] is False or "aca_va" in e
        assert "SFMC_CLIENT_SECRET" not in json.dumps({k: v for k, v in e.items() if k != "aca_va"})
    correr(prueba)


class _Contacto(dict):
    """Un contacto que cuenta cuántas veces se le pide el Id (para ver que buscar el de cada cruce no es cuadrático)."""
    pedidos_del_id = 0

    def get(self, k, *a):
        if k == "Id":
            _Contacto.pedidos_del_id += 1
        return super().get(k, *a)


@_con_base
def test_el_anio_de_cada_cruce_no_recorre_todos_los_contactos(monkeypatch):
    """Antes, por cada cliente que cruzaba se recorría la lista entera de contactos (sin ningún await: con 20.000
    contactos, 11 segundos con la API sin contestar). Ahora, un diccionario armado una vez."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "VIP_CEDULA_SAL", CLAVE)
    n = 400
    cedulas = {9_500_000 + k: _cedula(str(3_100_000 + k)) for k in range(n)}
    contactos = [_Contacto({"Id": f"N{k}", "V_Document__c": c, "Birthdate": "1980-01-01"})
                 for k, c in enumerate(cedulas.values())]

    class Muchos:
        async def leer(self, tabla, columnas=None, filtro=None, paginas_max=None):
            if tabla == "LoyaltyProgramMember_Salesforce":
                return sf.Lectura([{"Id": f"S{c['Id']}", "ContactId": c["Id"]} for c in contactos], 1, False)
            if tabla == "Contact_Salesforce":
                return sf.Lectura([c for c in contactos if dict.get(c, "Id") in set(filtro.valores)], 1, False)
            return sf.Lectura([], 1, False)

    async def prueba(d):
        async with d.Sesion() as s:
            for i, c in cedulas.items():
                await doc.guardar(s, [(i, doc.hashes(c, CLAVE)[0])], "d", None)
            await s.commit()
        _Contacto.pedidos_del_id = 0
        r = await sfv.sincronizar(fabrica=d.Sesion, conector=Muchos(), hoy=date(2026, 12, 22), motivo="prueba")
        assert r["estado"] == "lista", r
        async with d.Sesion() as s:
            cruzaron = (await s.execute(text("SELECT count(*) FROM vip_cliente_salesforce"))).scalar()
        assert cruzaron == n
        # Lineal: unas pocas veces por contacto (cruzar y el diccionario). Cuadrático serían unas n²/2 = 80.000.
        assert _Contacto.pedidos_del_id <= 3 * n, _Contacto.pedidos_del_id
    correr(prueba)
