"""Salesforce Marketing Cloud, SOLO LECTURA (Clientes VIP, etapa 6, tarjeta #16).

Lee por SOAP (Retrieve de DataExtensionObject[nombre]) las tablas que Marketing Cloud sincroniza con Salesforce:
los socios de Loyalty (con la marca VIP), los contactos (el documento y la fecha de nacimiento) y los tickets con sus
líneas. Nada más:

- Ninguna llamada que escriba: el sobre SOAP se arma solo con RetrieveRequestMsg (y su ContinueRequest), el
  encabezado es siempre SOAPAction: Retrieve y el cliente manda POST solo a dos lugares: el token (v2/token) y el
  Service.asmx. Una prueba lo mira en el código (tests/test_sfmc_lectura.py): ni Create, ni Update, ni Delete, ni Upsert,
  ni Perform, ni Configure, ni Schedule, ni Execute, ni Extract.
- Una lista cerrada de tablas y de columnas: nunca el mail, el teléfono, el nombre ni la dirección.
- Una respuesta con DOCTYPE (o una entidad) se rechaza antes de leerla.
- Apagada mientras no estén sus variables de entorno (SFMC_CLIENT_ID, SFMC_CLIENT_SECRET, SFMC_SUBDOMAIN y
  SFMC_ACCOUNT_ID; los valores nunca van al repo). `configurada()` dice si están, sin mostrar ningún valor.
- Un tope de páginas por lectura (VIP_SFMC_PAGINAS_MAX): si se llega, la lectura dice «parcial».
- Solo lectura también del lado de Salesforce: el token se pide con `scope: data_extensions_read` (sin scope, el token
  trae todos los permisos del paquete instalado; si las variables son las de un paquete con escritura, el token podría
  escribir aunque ninguna llamada de acá lo haga).
- El token vence (en Marketing Cloud, a los ~20 minutos): se guarda con su vencimiento y se pide otro un minuto antes
  (una sincronización larga, con cientos de páginas, no se corta a la mitad por un token vencido).
"""
from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

import httpx

NS = {"s": "http://schemas.xmlsoap.org/soap/envelope/", "p": "http://exacttarget.com/wsdl/partnerAPI"}
ACCION = "Retrieve"            # la única acción SOAP que existe acá
ALCANCE = "data_extensions_read"   # el único permiso que se pide para el token
URL_TOKEN = "https://{sub}.auth.marketingcloudapis.com/v2/token"
URL_SOAP = "https://{sub}.soap.marketingcloudapis.com/Service.asmx"
MAX_IN = 400                   # valores por filtro IN (los contactos se leen de a 400)
TIEMPO_S = 60
VENCE_POR_DEFECTO_S = 1080     # si la respuesta no dice cuándo vence: 18 minutos
MARGEN_S = 60                  # se pide otro token un minuto antes de que venza

# La lista cerrada: las tablas y las columnas que se pueden leer (nunca mail, teléfono, nombre ni dirección).
TABLAS: dict[str, tuple[str, ...]] = {
    "LoyaltyProgramMember_Salesforce": ("Id", "ContactId", "V_VIPClient__c", "MemberStatus"),
    "Contact_Salesforce": ("Id", "_ContactKey", "V_Document__c", "V_DocumentCountry__c", "V_ExternalId__c", "Birthdate"),
    "VN_Receipt__c_Salesforce": ("Id", "V_LoyaltyProgramMember__c", "V_Fechahora__c", "V_TotalAmount__c", "V_Puntos__c",
                                 "V_Revertido__c"),
    "VN_ReceiptItem__c_Salesforce": ("V_Receipt__c", "V_Articulo__c", "V_Price__c", "V_Quantity__c"),
}
OPERADORES = ("equals", "IN", "greaterThanOrEqual", "lessThan")


class SinConfigurar(RuntimeError):
    """Faltan las variables de entorno de Marketing Cloud."""


class LecturaRechazada(RuntimeError):
    """Algo que no es una lectura permitida (una tabla o una columna fuera de la lista, una acción que no es Retrieve,
    una respuesta con DOCTYPE)."""


@dataclass
class Filtro:
    """Un filtro simple (columna, operador, valores) o la Y de dos filtros."""
    columna: str = ""
    operador: str = "equals"
    valores: tuple = ()
    y: tuple["Filtro", ...] = field(default_factory=tuple)

    def xml(self, tabla: str) -> str:
        """El <Filter> del Retrieve (simple, o la Y de dos con LeftOperand y RightOperand)."""
        return self._parte(tabla, "Filter", ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"')

    def _parte(self, tabla: str, etiqueta: str, ns: str) -> str:
        if self.y:
            a, b = self.y
            return (f'<{etiqueta} xsi:type="ComplexFilterPart"{ns}>{a._parte(tabla, "LeftOperand", "")}'
                    f'<LogicalOperator>AND</LogicalOperator>{b._parte(tabla, "RightOperand", "")}</{etiqueta}>')
        if self.columna not in TABLAS[tabla]:
            raise LecturaRechazada("una columna del filtro no está en la lista cerrada")
        if self.operador not in OPERADORES:
            raise LecturaRechazada("un operador del filtro no es de los permitidos")
        if not self.valores or len(self.valores) > MAX_IN:
            raise LecturaRechazada(f"un filtro va con 1 a {MAX_IN} valores")
        valores = "".join(f"<Value>{escape(str(v))}</Value>" for v in self.valores)
        return (f'<{etiqueta} xsi:type="SimpleFilterPart"{ns}><Property>{self.columna}</Property>'
                f"<SimpleOperator>{self.operador}</SimpleOperator>{valores}</{etiqueta}>")


def sobre_retrieve(token: str, url_soap: str, tabla: str, columnas: tuple[str, ...], filtro: Filtro | None = None,
                   continuar: str | None = None) -> bytes:
    """El sobre SOAP de un Retrieve (o de su página siguiente). Solo tablas y columnas de la lista cerrada."""
    if tabla not in TABLAS:
        raise LecturaRechazada("esa tabla no está en la lista cerrada")
    fuera = [c for c in columnas if c not in TABLAS[tabla]]
    if fuera or not columnas:
        raise LecturaRechazada("una columna no está en la lista cerrada")
    if continuar is not None and not re.fullmatch(r"[A-Za-z0-9-]{1,80}", continuar):
        raise LecturaRechazada("el id de la página siguiente no es válido")
    props = "".join(f"<Properties>{c}</Properties>" for c in columnas)
    cuerpo = (f"<ContinueRequest>{continuar}</ContinueRequest>" if continuar else
              f"<ObjectType>DataExtensionObject[{tabla}]</ObjectType>{props}{filtro.xml(tabla) if filtro else ''}")
    sobre = ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
             'xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing">'
             f'<s:Header><a:Action s:mustUnderstand="1">{ACCION}</a:Action>'
             f'<a:To s:mustUnderstand="1">{escape(url_soap)}</a:To>'
             f'<fueloauth xmlns="http://exacttarget.com">{escape(token)}</fueloauth></s:Header>'
             '<s:Body><RetrieveRequestMsg xmlns="http://exacttarget.com/wsdl/partnerAPI">'
             f"<RetrieveRequest>{cuerpo}</RetrieveRequest></RetrieveRequestMsg></s:Body></s:Envelope>")
    return sobre.encode("utf-8")


def leer_respuesta(xml: bytes) -> tuple[str, str | None, list[dict[str, str]]]:
    """(estado general, id de la página siguiente, filas). Rechaza un DOCTYPE o una entidad antes de leer."""
    inicio = xml[:4096].upper()
    if b"<!DOCTYPE" in inicio or b"<!ENTITY" in xml.upper():
        raise LecturaRechazada("la respuesta trae DOCTYPE o entidades: no se lee")
    raiz = ET.fromstring(xml)
    estado = (raiz.findtext(".//p:OverallStatus", default="", namespaces=NS) or "").strip()
    pedido = (raiz.findtext(".//p:RequestID", default="", namespaces=NS) or "").strip() or None
    filas = []
    for r in raiz.findall(".//p:Results", NS):
        fila = {}
        for prop in r.findall(".//p:Property", NS):
            nombre = prop.findtext("p:Name", default="", namespaces=NS)
            fila[nombre] = (prop.findtext("p:Value", default="", namespaces=NS) or "").strip()
        filas.append(fila)
    return estado, pedido, filas


@dataclass
class Lectura:
    filas: list[dict[str, str]]
    paginas: int
    parcial: bool


class LecturaSFMC:
    """La conexión de solo lectura. `transporte`: para las pruebas (httpx.MockTransport)."""

    def __init__(self, client_id: str, client_secret: str, subdominio: str, cuenta: str, paginas_max: int = 400,
                 transporte: httpx.AsyncBaseTransport | None = None, reloj=time.monotonic):
        self._id, self._secreto, self._cuenta = client_id, client_secret, cuenta
        self.sub = subdominio
        self.paginas_max = paginas_max
        self._transporte = transporte
        self._token: str | None = None
        self._vence = 0.0
        self._reloj = reloj               # para las pruebas (el vencimiento del token)
        self.pedidos = 0

    @classmethod
    def desde_la_configuracion(cls, transporte=None) -> "LecturaSFMC":
        from app.core.config import settings  # noqa: PLC0415

        if not configurada():
            raise SinConfigurar("faltan las variables de Marketing Cloud en el servidor")
        return cls(settings.SFMC_CLIENT_ID, settings.SFMC_CLIENT_SECRET, settings.SFMC_SUBDOMAIN,
                   settings.SFMC_ACCOUNT_ID, int(getattr(settings, "VIP_SFMC_PAGINAS_MAX", 400) or 400), transporte)

    def _cliente(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=TIEMPO_S, transport=self._transporte)

    async def _post(self, cliente: httpx.AsyncClient, url: str, **kw) -> httpx.Response:
        """El único método HTTP: POST, y solo al token o al Service.asmx (con SOAPAction: Retrieve)."""
        token, soap = URL_TOKEN.format(sub=self.sub), URL_SOAP.format(sub=self.sub)
        if url not in (token, soap):
            raise LecturaRechazada("solo se habla con el token y con el Service.asmx")
        if url == soap and (kw.get("headers") or {}).get("SOAPAction") != ACCION:
            raise LecturaRechazada("la única acción SOAP es Retrieve")
        if url == soap and b"<RetrieveRequestMsg" not in kw.get("content", b""):
            raise LecturaRechazada("el sobre SOAP no es un Retrieve")
        self.pedidos += 1
        r = await cliente.post(url, **kw)
        r.raise_for_status()
        return r

    async def _token_de(self, cliente: httpx.AsyncClient) -> str:
        """El token, pedido con el único permiso de leer extensiones de datos; otro si al que hay le falta menos de un
        minuto para vencer."""
        if self._token is None or self._reloj() >= self._vence - MARGEN_S:
            r = await self._post(cliente, URL_TOKEN.format(sub=self.sub), json={
                "grant_type": "client_credentials", "client_id": self._id, "client_secret": self._secreto,
                "account_id": self._cuenta, "scope": ALCANCE})
            cuerpo = r.json()
            self._token = cuerpo["access_token"]
            try:
                dura = float(cuerpo.get("expires_in") or VENCE_POR_DEFECTO_S)
            except (TypeError, ValueError):
                dura = VENCE_POR_DEFECTO_S
            self._vence = self._reloj() + dura
        return self._token

    async def leer(self, tabla: str, columnas: tuple[str, ...] | None = None, filtro: Filtro | None = None,
                   paginas_max: int | None = None) -> Lectura:
        """Todas las filas (hasta el tope de páginas) de una tabla de la lista cerrada."""
        columnas = columnas or TABLAS.get(tabla, ())
        tope = paginas_max or self.paginas_max
        soap = URL_SOAP.format(sub=self.sub)
        filas: list[dict[str, str]] = []
        paginas = 0
        continuar = None
        async with self._cliente() as cliente:
            while True:
                token = await self._token_de(cliente)
                sobre = sobre_retrieve(token, soap, tabla, columnas, filtro, continuar)
                r = await self._post(cliente, soap, content=sobre,
                                     headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": ACCION})
                estado, pedido, nuevas = leer_respuesta(r.content)
                paginas += 1
                filas.extend(nuevas)
                if estado == "MoreDataAvailable" and pedido:
                    if paginas >= tope:
                        return Lectura(filas, paginas, True)
                    continuar = pedido
                    continue
                if estado not in ("OK", "MoreDataAvailable"):
                    raise RuntimeError(f"Marketing Cloud contestó {estado[:40] or 'sin estado'}")
                return Lectura(filas, paginas, False)


def configurada() -> bool:
    """Si están las cuatro variables (sin mostrar ningún valor)."""
    from app.core.config import settings  # noqa: PLC0415

    return all((getattr(settings, k, "") or "").strip() for k in
               ("SFMC_CLIENT_ID", "SFMC_CLIENT_SECRET", "SFMC_SUBDOMAIN", "SFMC_ACCOUNT_ID"))
