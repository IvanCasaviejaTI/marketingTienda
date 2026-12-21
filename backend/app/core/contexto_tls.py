"""Un solo contexto TLS por proceso para lo que sale a internet.

Por qué (09/12/2026, «Buscar gemelos» tiró el servidor dos veces): requests
arma un contexto TLS nuevo para CADA conexión y httpx uno para cada cliente,
y cada contexto vuelve a leer los ~150 certificados de certifi. Medido en una
PC de la oficina: ~0,7 MB y ~0,7 s de CPU por contexto (en Linux, con OpenSSL
3, unos 20-30 ms; en Render, con la 0,1 de CPU de entonces, ~0,25 s en los
que el servidor no contestaba). Un pedido de gemelos abre unas 200 conexiones (las 15 sucursales
de Ta-Ta, las 17 de El Dorado, las fichas de cada cadena, las fotos…): eran
segundos de CPU sin contestar /health y decenas de MB. requests lo hacía una
sola vez entre la 2.32.0 y la 2.32.2 y lo sacó.

Acá se arma uno para requests y otro para httpx, una sola vez, con los mismos
certificados de siempre (los de certifi) y verificando igual: se verifica el
certificado y el nombre del servidor. Si un pedido pide otra cosa (verify=False,
otro archivo de certificados, un certificado propio), sigue como antes.

- `instalar()`: lo usan todos los pedidos de requests del proceso (lo llama
  app/main.py al arrancar).
- `para_httpx()`: el de los clientes de httpx (materiales.cliente_http).
"""
from __future__ import annotations

import ssl
import threading
from urllib.parse import urlsplit

_lock = threading.Lock()
_de_requests: ssl.SSLContext | None = None
_de_httpx: ssl.SSLContext | None = None


def para_requests() -> ssl.SSLContext:
    """El de requests: el mismo que arma urllib3 para cada conexión, con los
    certificados que usa requests (certifi)."""
    global _de_requests
    if _de_requests is None:
        with _lock:
            if _de_requests is None:
                from requests.utils import DEFAULT_CA_BUNDLE_PATH
                from urllib3.util.ssl_ import create_urllib3_context

                contexto = create_urllib3_context()
                contexto.load_verify_locations(DEFAULT_CA_BUNDLE_PATH)
                _de_requests = contexto
    return _de_requests


def para_httpx() -> ssl.SSLContext:
    """El de httpx: el mismo que arma httpx por defecto para cada cliente."""
    global _de_httpx
    if _de_httpx is None:
        with _lock:
            if _de_httpx is None:
                import httpx

                _de_httpx = httpx.create_ssl_context()
    return _de_httpx


def _usa_el_compartido(esquema: str | None, verify, cert) -> bool:
    """Solo lo de siempre: https, verificando con los certificados de
    requests (verify=True; si hay REQUESTS_CA_BUNDLE, requests ya lo cambió
    por esa ruta) y sin certificado propio."""
    return (esquema or "").lower() == "https" and verify is True and not cert


def instalar() -> None:
    """Que todas las conexiones de requests del proceso usen para_requests()
    en vez de armar uno cada una. Se puede llamar más de una vez."""
    from requests import adapters

    clase = adapters.HTTPAdapter
    if getattr(clase, "_contexto_compartido", False):
        return
    atributos_originales = clase.build_connection_pool_key_attributes
    cert_verify_original = clase.cert_verify

    def build_connection_pool_key_attributes(self, request, verify, cert=None):
        host, pileta = atributos_originales(self, request, verify, cert)
        if _usa_el_compartido(host.get("scheme"), verify, cert):
            pileta["ssl_context"] = para_requests()
        return host, pileta

    def cert_verify(self, conn, url, verify, cert):
        cert_verify_original(self, conn, url, verify, cert)
        # Con el contexto compartido, sin archivo de certificados: si no,
        # urllib3 los vuelve a leer (adentro del compartido) en cada conexión.
        if (_usa_el_compartido(urlsplit(url).scheme, verify, cert)
                and getattr(conn, "conn_kw", {}).get("ssl_context") is para_requests()):
            conn.ca_certs = None
            conn.ca_cert_dir = None

    clase.build_connection_pool_key_attributes = build_connection_pool_key_attributes
    clase.cert_verify = cert_verify
    clase._contexto_compartido = True
