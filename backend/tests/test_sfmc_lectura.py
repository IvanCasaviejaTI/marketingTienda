"""La conexión a Salesforce Marketing Cloud de Clientes VIP es de SOLO LECTURA (app/connectors/sfmc_lectura.py).

Dos formas de mirarlo: el código (ninguna acción SOAP que escriba, ningún método HTTP que no sea POST al token o al
Service.asmx, SOAPAction solo Retrieve) y con un servidor de mentira (httpx.MockTransport): cada pedido es el token o
un RetrieveRequestMsg, la lista cerrada de tablas y columnas, la paginación, el tope de páginas («parcial») y que una
respuesta con DOCTYPE se rechaza. Sin red y sin credenciales: todo inventado.
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import re

import httpx
import pytest

from app.connectors import sfmc_lectura as sf

CODIGO = pathlib.Path(sf.__file__).read_text(encoding="utf-8")
ESCRIBEN = ("Create", "Update", "Delete", "Upsert", "Perform", "Configure", "Schedule", "Execute", "Extract")


def test_el_codigo_no_tiene_ninguna_llamada_que_escriba():
    # Fuera de los comentarios y el docstring (que dicen justamente que no hay), ninguna palabra de las que escriben.
    sin_comentarios = re.sub(r'""".*?"""', "", CODIGO, flags=re.S)
    sin_comentarios = "\n".join(l.split("#")[0] for l in sin_comentarios.splitlines())
    for palabra in ESCRIBEN:
        assert re.search(rf"{palabra}(Request|Msg|\b)", sin_comentarios) is None, palabra
    # La única acción SOAP y el único verbo HTTP.
    assert re.findall(r'ACCION = "(\w+)"', CODIGO) == ["Retrieve"]
    assert re.findall(r"httpx\.(get|post|put|patch|delete|request|stream)\(", sin_comentarios) == []
    assert re.findall(r"\bcliente\.(\w+)\(", sin_comentarios) == ["post"]
    assert re.findall(r"\b(put|patch|delete)\(", sin_comentarios) == []
    assert "RetrieveRequestMsg" in sin_comentarios and "ContinueRequest" in sin_comentarios
    # Las tablas y columnas de la lista cerrada: ni mail, ni teléfono, ni nombre, ni dirección.
    for tabla, cols in sf.TABLAS.items():
        for c in cols:
            assert not re.search(r"mail|phone|name|street|city|address|whatsapp", c, re.I), (tabla, c)


def test_el_sobre_solo_arma_retrieves_de_la_lista_cerrada():
    sobre = sf.sobre_retrieve("tok", "https://x.soap.marketingcloudapis.com/Service.asmx", "Contact_Salesforce",
                              ("Id", "V_Document__c"), sf.Filtro("Id", "IN", ("a", "b")))
    texto = sobre.decode()
    assert "<RetrieveRequestMsg" in texto and "<a:Action s:mustUnderstand=\"1\">Retrieve</a:Action>" in texto
    assert "DataExtensionObject[Contact_Salesforce]" in texto and "<Value>a</Value><Value>b</Value>" in texto
    for tabla, cols in (("Una_Tabla_Cualquiera", ("Id",)), ("Contact_Salesforce", ("Email",)),
                        ("Contact_Salesforce", ())):
        with pytest.raises(sf.LecturaRechazada):
            sf.sobre_retrieve("tok", "u", tabla, cols)
    with pytest.raises(sf.LecturaRechazada):
        sf.sobre_retrieve("tok", "u", "Contact_Salesforce", ("Id",), sf.Filtro("Email", "equals", ("x",)))
    with pytest.raises(sf.LecturaRechazada):
        sf.sobre_retrieve("tok", "u", "Contact_Salesforce", ("Id",), sf.Filtro("Id", "IN", tuple(range(401))))
    with pytest.raises(sf.LecturaRechazada):
        sf.sobre_retrieve("tok", "u", "Contact_Salesforce", ("Id",), continuar="x'><Delete>")
    # Un valor con < o & va escapado (no se puede meter XML por un valor).
    assert "&lt;Delete&gt;" in sf.sobre_retrieve("t", "u", "Contact_Salesforce", ("Id",),
                                                 sf.Filtro("Id", "equals", ("<Delete>",))).decode()
    # Una Y de dos filtros.
    y = sf.Filtro(y=(sf.Filtro("V_LoyaltyProgramMember__c", "IN", ("s1",)),
                     sf.Filtro("V_Fechahora__c", "greaterThanOrEqual", ("2026-11-01",))))
    texto = sf.sobre_retrieve("t", "u", "VN_Receipt__c_Salesforce", ("Id",), y).decode()
    assert "ComplexFilterPart" in texto and "<LeftOperand" in texto and "<RightOperand" in texto


def _respuesta(filas, estado="OK", pedido="req-1", doctype=False):
    resultados = "".join(
        '<Results xsi:type="DataExtensionObject"><Properties>' + "".join(
            f"<Property><Name>{k}</Name><Value>{v}</Value></Property>" for k, v in f.items())
        + "</Properties></Results>" for f in filas)
    xml = ('<?xml version="1.0"?>' + ('<!DOCTYPE x [<!ENTITY e "boom">]>' if doctype else "")
           + '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
             'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><soap:Body>'
             '<RetrieveResponseMsg xmlns="http://exacttarget.com/wsdl/partnerAPI">'
             f"<OverallStatus>{estado}</OverallStatus><RequestID>{pedido}</RequestID>{resultados}"
             "</RetrieveResponseMsg></soap:Body></soap:Envelope>")
    return xml.encode()


class Servidor:
    """Un Marketing Cloud de mentira: el token y Retrieves de a páginas. Anota cada pedido."""

    def __init__(self, paginas=3, doctype=False):
        self.pedidos = []
        self.paginas = paginas
        self.doctype = doctype

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        self.pedidos.append(pedido)
        if pedido.url.path == "/v2/token":
            return httpx.Response(200, json={"access_token": "token-inventado"})
        cuerpo = pedido.content.decode()
        n = cuerpo.count("<ContinueRequest>")
        pagina = 1 + (int(re.search(r"<ContinueRequest>req-(\d+)<", cuerpo).group(1)) if n else 0)
        estado = "MoreDataAvailable" if pagina < self.paginas else "OK"
        filas = [{"Id": f"id-{pagina}-{k}", "V_Document__c": ""} for k in range(2)]
        return httpx.Response(200, content=_respuesta(filas, estado, f"req-{pagina}", self.doctype))


def _lector(servidor, paginas_max=400):
    return sf.LecturaSFMC("cliente-inventado", "secreto-inventado", "sub-inventado", "1", paginas_max,
                          httpx.MockTransport(servidor))


def test_cada_pedido_es_el_token_o_un_retrieve_y_pagina():
    s = Servidor(paginas=3)
    r = asyncio.run(_lector(s).leer("Contact_Salesforce", ("Id", "V_Document__c")))
    assert len(r.filas) == 6 and r.paginas == 3 and not r.parcial
    assert [p.method for p in s.pedidos] == ["POST"] * 4
    token, *soap = s.pedidos
    assert str(token.url) == "https://sub-inventado.auth.marketingcloudapis.com/v2/token"
    assert json.loads(token.content)["grant_type"] == "client_credentials"
    for p in soap:
        assert str(p.url) == "https://sub-inventado.soap.marketingcloudapis.com/Service.asmx"
        assert p.headers["SOAPAction"] == "Retrieve"
        assert b"<RetrieveRequestMsg" in p.content and not any(w.encode() in p.content for w in ESCRIBEN)
    assert b"<ContinueRequest>req-1</ContinueRequest>" in soap[1].content


def test_con_el_tope_de_paginas_la_lectura_es_parcial():
    r = asyncio.run(_lector(Servidor(paginas=10), paginas_max=2).leer("Contact_Salesforce"))
    assert r.parcial and r.paginas == 2 and len(r.filas) == 4


def test_una_respuesta_con_doctype_se_rechaza():
    with pytest.raises(sf.LecturaRechazada):
        asyncio.run(_lector(Servidor(doctype=True)).leer("Contact_Salesforce"))


def test_el_cliente_no_habla_con_otro_lado_ni_con_otra_accion():
    lector = _lector(Servidor())

    async def probar():
        async with lector._cliente() as c:
            with pytest.raises(sf.LecturaRechazada):
                await lector._post(c, "https://sub-inventado.rest.marketingcloudapis.com/data/v1/async", json={})
            with pytest.raises(sf.LecturaRechazada):
                await lector._post(c, sf.URL_SOAP.format(sub="sub-inventado"), content=b"<RetrieveRequestMsg/>",
                                   headers={"SOAPAction": "Create"})
            with pytest.raises(sf.LecturaRechazada):
                await lector._post(c, sf.URL_SOAP.format(sub="sub-inventado"), content=b"<CreateRequest/>",
                                   headers={"SOAPAction": "Retrieve"})
    asyncio.run(probar())


def test_sin_las_variables_esta_apagada(monkeypatch):
    from app.core.config import settings

    for k in ("SFMC_CLIENT_ID", "SFMC_CLIENT_SECRET", "SFMC_SUBDOMAIN", "SFMC_ACCOUNT_ID"):
        monkeypatch.setattr(settings, k, "")
    assert not sf.configurada()
    with pytest.raises(sf.SinConfigurar):
        sf.LecturaSFMC.desde_la_configuracion()


def test_el_token_es_de_solo_lectura_y_se_renueva_antes_de_vencer():
    """El token se pide con `scope: data_extensions_read` (sin scope trae todos los permisos del paquete: si el paquete
    puede escribir, el token también). Y vence (en Marketing Cloud, ~20 minutos): en una lectura larga se pide otro un
    minuto antes, en lugar de cortar toda la sincronización con un error."""
    ahora = [0.0]

    class ConVencimiento(Servidor):
        def __call__(self, pedido):
            r = super().__call__(pedido)
            ahora[0] += 400                     # cada página tarda 400 «segundos» (el reloj de la prueba)
            if pedido.url.path == "/v2/token":
                return httpx.Response(200, json={"access_token": f"token-{len(self.pedidos)}", "expires_in": 1080})
            return r

    s = ConVencimiento(paginas=6)
    lector = sf.LecturaSFMC("cliente-inventado", "secreto-inventado", "sub-inventado", "1", 400,
                            httpx.MockTransport(s), reloj=lambda: ahora[0])
    r = asyncio.run(lector.leer("Contact_Salesforce", ("Id",)))
    assert r.paginas == 6 and not r.parcial
    tokens = [p for p in s.pedidos if p.url.path == "/v2/token"]
    assert all(json.loads(p.content)["scope"] == "data_extensions_read" for p in tokens)
    # 1.080 s de vida, se renueva a los 1.020: con 400 s por pedido, más de un token en 6 páginas.
    assert len(tokens) >= 2
    usados = {re.search(rb"<fueloauth[^>]*>([^<]+)<", p.content).group(1) for p in s.pedidos if p.url.path != "/v2/token"}
    assert len(usados) >= 2
