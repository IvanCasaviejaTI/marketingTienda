"""Electrohogar y Super en Casa en la búsqueda en vivo (10/12/2026).

Ivan vio en el chat de Precios «Electrohogar no respondió: cambió cómo muestra los
productos» y «Super en Casa no respondió: no nos dejó entrar. Ya quedó anotado
para el equipo técnico». Ninguno de los dos era un cambio del sitio:

- Electrohogar (en SiteGround) a veces le contesta al servidor de la plataforma
  con su verificación anti-robots (un 202 con una página) en vez de los
  productos: es un bloqueo («no deja entrar al servidor de la plataforma», desde
  el 29/12/2026), y el detalle dice qué llegó. Desde el 21/12/2026 se lo contesta
  siempre: sale de la búsqueda en vivo como Super en Casa
  (test_electrohogar_desde_la_oficina.py), pero su búsqueda se sigue probando acá.
- Super en Casa no deja entrar a servidores de fuera de Uruguay (403 de Apache
  desde 14 países, 200 desde Uruguay): es de afuera; Valentina no promete un
  arreglo. Y su buscador estaba caído para todos (30 s hasta el error): con los
  8 s de la búsqueda en vivo nunca llegaba al listado de antes.

Sitios de mentira: ninguna prueba sale a internet.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.models.soporte import CadenaConFalla
from app.services import soporte_cadenas as sc
from app.services.scraper import live_search as ls

DATOS = Path(__file__).resolve().parent / "data"


def _json(nombre: str):
    return json.loads((DATOS / nombre).read_text(encoding="utf-8"))


class _Resp:
    def __init__(self, datos=None, status=200, text=None, tipo="application/json"):
        self._datos, self.status_code = datos, status
        self.text = text if text is not None else json.dumps(datos if datos is not None else {})
        self.headers = {"Content-Type": tipo}

    def json(self):
        if self._datos is None:
            # Como requests: el cuerpo no es JSON.
            return json.loads(self.text)
        return self._datos

    def raise_for_status(self):
        if self.status_code >= 400:
            raise ls._requests.exceptions.HTTPError(f"{self.status_code} Client Error", response=self)


@pytest.fixture(autouse=True)
def _sin_cache(monkeypatch):
    monkeypatch.setattr(ls, "_superencasa_locales", {})
    ls._cache.clear()


# ── Electrohogar ─────────────────────────────────────────────────────────────

_SGCAPTCHA = ('<html><head><link rel="icon" href="data:;"><meta http-equiv="refresh" '
              'content="0;/.well-known/sgcaptcha/?r=%2Fwp-json%2Fwc%2Fstore%2Fproducts"></head></html>')


def test_la_verificacion_anti_robots_de_electrohogar_es_un_bloqueo(monkeypatch):
    """Lo que veía la plataforma: un 2xx que no es JSON («JSONDecodeError … char 0»)."""
    monkeypatch.setattr(ls._requests, "get",
                        lambda url, **kw: _Resp(status=202, text=_SGCAPTCHA, tipo="text/html"))
    r = ls.probar_cadena("Electrohogar", "aire acondicionado")
    assert r["anda"] is False
    assert r["tipo"] == "bloqueo" and r["motivo"] == "no deja entrar al servidor de la plataforma"
    assert r["de_afuera"] is False
    assert "202" in r["detalle"] and "text/html" in r["detalle"] and "anti-robots" in r["detalle"]
    assert "aire" not in r["detalle"]  # nunca lo que se buscó


def test_otra_pagina_en_vez_de_los_productos_sigue_siendo_un_cambio_con_lo_que_llego(monkeypatch):
    monkeypatch.setattr(ls._requests, "get",
                        lambda url, **kw: _Resp(status=200, text="<html><body>Hola</body></html>", tipo="text/html"))
    r = ls.probar_cadena("Electrohogar", "tv")
    assert r["tipo"] == "cambio" and r["detalle"] == "HTTP 200 text/html: no vino JSON"


def test_electrohogar_con_sus_productos_anda(monkeypatch):
    item = {"id": 12, "name": "Televisor Producto 12", "sku": "", "permalink": "https://electrohogar.uy/p/12",
            "prices": {"price": "29900", "regular_price": "29900", "currency_minor_unit": 2,
                       "currency_code": "USD"}}
    monkeypatch.setattr(ls._requests, "get", lambda url, **kw: _Resp([item]))
    r = ls.probar_cadena("Electrohogar", "televisor")
    assert r == {"cadena": "Electrohogar", "anda": True, "productos": 1}


# ── Super en Casa ────────────────────────────────────────────────────────────

_APACHE_403 = ("<!DOCTYPE HTML PUBLIC \"-//IETF//DTD HTML 2.0//EN\"><html><head><title>403 Forbidden</title>"
               "</head><body><h1>Forbidden</h1><p>You don't have permission to access this resource.</p>"
               "</body></html>")


def test_super_en_casa_desde_fuera_de_uruguay_es_de_afuera(monkeypatch):
    """Todo da 403 de Apache, hasta la lista de locales: los 6 locales, «pais»."""
    pedidos = []

    def get(url, **kw):
        pedidos.append(url)
        return _Resp(status=403, text=_APACHE_403, tipo="text/html")
    monkeypatch.setattr(ls._requests, "get", get)
    r = ls.probar_cadena(ls.SUPERENCASA)
    assert r["anda"] is False and r["tipo"] == "pais" and r["de_afuera"] is True
    assert r["motivo"] == "no deja entrar a servidores de fuera de Uruguay, como el de la plataforma"
    assert len(pedidos) == 7  # la lista de locales y una búsqueda por local, como siempre: no insiste
    # Valentina no promete un arreglo ni dice que se lo pasó a Bruno.
    frase = sc.frase_de_la_busqueda(["Ta-Ta"], {ls.SUPERENCASA: {k: r[k] for k in ("tipo", "motivo", "de_afuera")}})
    assert "Super en Casa no está: no deja entrar a servidores de fuera de Uruguay" in frase
    assert "Bruno" not in frase and "no se arregla de nuestro lado" in frase


def test_un_403_cualquiera_de_super_en_casa_sigue_siendo_un_bloqueo(monkeypatch):
    monkeypatch.setattr(ls._requests, "get", lambda url, **kw: _Resp(status=403, text="Access denied"))
    r = ls.probar_cadena(ls.SUPERENCASA)
    assert r["tipo"] == "bloqueo" and r["de_afuera"] is False


def test_si_el_buscador_de_super_en_casa_no_contesta_a_tiempo_va_por_el_listado_de_antes(monkeypatch):
    """El 10/12/2026 la búsqueda (Elastic) tardaba 30 s en dar un 500: con los 8 s de la
    búsqueda en vivo se cortaba antes, y los 6 locales daban «no contestó a tiempo»."""
    pedidos = []

    def get(url, params=None, **kw):
        pedidos.append(url.rsplit("super-en-casa/", 1)[-1])
        if url.endswith("locales/entrega-local"):
            return _Resp(_json("superencasa_locales.json"))
        if url.endswith("articulos/search"):
            raise ls._requests.exceptions.ReadTimeout("Read timed out. (read timeout=8)")
        if url.endswith("/articulos"):
            return _Resp(_json("superencasa_listado.json"))
        return _Resp({}, 404)
    monkeypatch.setattr(ls._requests, "get", get)
    r = ls.probar_cadena(ls.SUPERENCASA, "yerba canarias")
    assert r["anda"] is True and r["productos"] > 0
    assert pedidos.count("articulos") == pedidos.count("articulos/search") > 0


def test_si_tampoco_contesta_el_listado_es_una_falla_de_tiempo(monkeypatch):
    def get(url, params=None, **kw):
        if url.endswith("locales/entrega-local"):
            return _Resp(_json("superencasa_locales.json"))
        raise ls._requests.exceptions.ReadTimeout("Read timed out.")
    monkeypatch.setattr(ls._requests, "get", get)
    r = ls.probar_cadena(ls.SUPERENCASA, "leche")
    assert r["anda"] is False and r["tipo"] == "tiempo"


def test_si_el_listado_de_antes_da_error_despues_del_corte_es_una_falla(monkeypatch):
    def get(url, params=None, **kw):
        if url.endswith("locales/entrega-local"):
            return _Resp(_json("superencasa_locales.json"))
        if url.endswith("articulos/search"):
            raise ls._requests.exceptions.ReadTimeout("Read timed out.")
        return _Resp({}, 503)
    monkeypatch.setattr(ls._requests, "get", get)
    r = ls.probar_cadena(ls.SUPERENCASA, "leche")
    assert r["anda"] is False and r["tipo"] == "caido"


# ── El soporte: lo de afuera no va al Escuadrón ni se promete ────────────────

def _falla(tipo: str, minutos: int = 60) -> CadenaConFalla:
    desde = datetime.now(timezone.utc) - timedelta(minutes=minutos)
    return CadenaConFalla(cadena=ls.SUPERENCASA, estado=sc.ABIERTA, tipo=tipo, detalle="HTTP 403",
                          desde=desde, ultima=desde, veces=1)


def test_fuera_de_uruguay_no_le_llega_al_escuadron():
    assert sc.para_el_escuadron(_falla("pais")) is False
    otra = _falla("bloqueo")
    otra.cadena = "FarmaShop"  # Electrohogar ya no se busca en vivo (29/12/2026)
    assert sc.para_el_escuadron(otra) is True


def test_super_en_casa_no_se_busca_en_vivo_pero_se_puede_probar(monkeypatch):
    """Ivan, 10/12/2026: sale de la búsqueda en vivo (el servidor no puede entrar) y la
    plataforma deja de probarla; su búsqueda queda para probarla a mano."""
    assert ls.SUPERENCASA not in ls._CADENAS_DEFAULT and ls.SUPERENCASA not in ls._CADENAS_TODAS
    assert sc._se_busca(ls.SUPERENCASA) is False and sc.para_el_escuadron(_falla("bloqueo")) is False
    llamadas = []
    monkeypatch.setattr(ls, "_tareas_disponibles", lambda term, cache_dir: {
        c: ((lambda *a, c=c: llamadas.append(c) or []), (term,)) for c in ls._CADENAS_TODAS + [ls.SUPERENCASA]})
    ls.buscar_todas_con_fallas("leche", Path("."))
    assert ls.SUPERENCASA not in llamadas and "Sodimac" in llamadas


def test_al_volver_a_la_conversacion_no_promete_un_arreglo():
    frase = sc.frase_de_lo_completado({}, {ls.SUPERENCASA: _falla("pais")})
    assert frase.startswith("Super en Casa sigue sin estar desde el ")
    assert "no deja entrar a servidores de fuera de Uruguay" in frase and "Bruno" not in frase
