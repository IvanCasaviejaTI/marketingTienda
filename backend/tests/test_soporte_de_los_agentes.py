"""Valentina (y los demás agentes) como soporte (Ivan, 03/12/2026).

«Che, mirá, conseguí estos productos… tengo un error y no pude extraerlos, así
que voy a comunicarme con el equipo técnico… volver a entrar a ese chat…».
Lo que se fija acá (Valentina lo nota y lo dice; la cadena la arregla Bruno,
del Escuadrón):

1. Cada cadena dice cómo le fue: trajo productos, no lo tiene (contestó sin
   nada) o no respondió, y por qué (live_search.FallaDeCadena).
2. Valentina lo dice en palabras simples (soporte_cadenas.frase_*).
3. La falla queda anotada (una sola abierta por cadena) y le llega al
   Escuadrón por el estado público, sin datos de nadie; lo de afuera no.
4. El chat queda guardado por persona; cuando la cadena vuelve a andar, la
   campanita lleva de vuelta a la conversación y Valentina completa ahí.
5. FarmaShop ya no es «ya conocido» (ver test_veredicto_scrapeo.py).
6. Don Tino, Tinín, Valentina en Finanzas y Clara tienen la misma regla.

Las que usan la base necesitan TEST_DATABASE_URL (como las del tablero);
sin ella se saltean.
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from app.services import soporte_cadenas as sc
from app.services.scraper import live_search as ls
from app.services.scraper.adapters import ProductRecord

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import pedidos_de_la_plataforma as pp  # noqa: E402


def _producto(tienda: str, n: int = 1) -> ProductRecord:
    return ProductRecord(
        tienda=tienda, nombre=f"Producto {n}", precio=100.0 + n, precio_lista=None, sku=str(n), barcode=None,
        marca=None, categoria=None, url=f"https://ejemplo.test/{n}", sucursal_id=None, sucursal_nombre=None,
        relevancia=90.0,
    )


def _http_error(codigo: int) -> requests.exceptions.HTTPError:
    r = requests.Response()
    r.status_code = codigo
    return requests.exceptions.HTTPError(f"{codigo} Client Error for url: https://x.test/api?q=leche", response=r)


# ── 1. Cómo le fue a cada cadena ─────────────────────────────────────────────

@pytest.mark.parametrize("exc, tipo", [
    (_http_error(403), "bloqueo"),
    (_http_error(429), "bloqueo"),
    (_http_error(503), "caido"),
    (_http_error(404), "cambio"),
    (requests.exceptions.ReadTimeout("Read timed out. (read timeout=5)"), "tiempo"),
    (requests.exceptions.ConnectionError(
        "HTTPSConnectionPool(host='electrohogar.uy', port=443): Max retries exceeded (Caused by "
        "NameResolutionError(\"Failed to resolve 'electrohogar.uy' ([Errno -2] Name or service not known)\"))"),
     "no_existe"),
    (requests.exceptions.ConnectionError("Connection aborted, RemoteDisconnected"), "conexion"),
    (ValueError("Expecting value: line 1 column 1 (char 0)"), "cambio"),
    (KeyError("products"), "cambio"),
    (RuntimeError("algo raro"), "error"),
])
def test_cada_error_dice_por_que_no_respondio(exc, tipo):
    falla = ls.falla_de(exc)
    assert falla.tipo == tipo
    assert falla.motivo == ls.MOTIVOS[tipo]
    assert falla.de_afuera is (tipo == "no_existe")


def test_el_detalle_no_lleva_lo_que_se_busco():
    falla = ls.FallaDeCadena("cambio", "404 for url: https://x.test/wp-json/wc/store/products?search=leche&per_page=30 y /api?ids=1,2")
    assert "leche" not in falla.detalle and "ids=" not in falla.detalle
    assert falla.como_dict("Fama") == {"tipo": "cambio", "motivo": ls.MOTIVOS["cambio"], "de_afuera": False,
                                       "detalle": falla.detalle, "cadena": "Fama"}
    assert len(ls.FallaDeCadena("error", "x" * 500).detalle) == 200


def _tareas_falsas(monkeypatch, **por_cadena):
    """Reemplaza las cadenas: cada valor es una lista de productos o una excepción."""
    def hacer(valor):
        def buscar(*_):
            if isinstance(valor, BaseException):
                raise valor
            return valor
        return buscar
    monkeypatch.setattr(ls, "_tareas_disponibles", lambda term, cache_dir: {c: (hacer(v), (term,)) for c, v in por_cadena.items()})
    ls._cache.clear()


def test_separa_no_lo_tiene_de_no_respondio(monkeypatch):
    _tareas_falsas(monkeypatch, **{"Ta-Ta": [_producto("Ta-Ta")], "ElDorado": [], "FarmaShop": _http_error(403)})
    resultados, fallas = ls.buscar_todas_con_fallas("leche", cadenas=["Ta-Ta", "ElDorado", "FarmaShop"])
    assert set(resultados) == {"Ta-Ta", "ElDorado"}  # El Dorado contestó: no lo tiene
    assert resultados["ElDorado"] == []
    assert set(fallas) == {"FarmaShop"} and fallas["FarmaShop"].tipo == "bloqueo"
    # Lo viejo sigue igual: la que no respondió vuelve vacía.
    assert ls.buscar_todas("leche", cadenas=["Ta-Ta", "ElDorado", "FarmaShop"])["FarmaShop"] == []


def test_el_stream_manda_la_falla_y_no_guarda_en_cache_una_busqueda_con_fallas(monkeypatch):
    _tareas_falsas(monkeypatch, **{"Ta-Ta": [_producto("Ta-Ta")], "FarmaShop": requests.exceptions.ReadTimeout("timed out")})
    vistas = {c: f for c, _, f in ls.buscar_todas_streaming_cached("leche", cadenas=["Ta-Ta", "FarmaShop"])}
    assert vistas["Ta-Ta"] is None and vistas["FarmaShop"].tipo == "tiempo"
    assert not ls._cache  # la próxima la vuelve a probar en vez de repetir la falla un minuto
    _, fallas = ls.buscar_todas_cached_con_fallas("leche", cadenas=["Ta-Ta", "FarmaShop"])
    assert set(fallas) == {"FarmaShop"} and not ls._cache
    # Sin fallas sí se guarda.
    _tareas_falsas(monkeypatch, **{"Ta-Ta": [_producto("Ta-Ta")]})
    ls.buscar_todas_cached_con_fallas("leche", cadenas=["Ta-Ta"])
    assert ls._cache
    ls._cache.clear()


def test_una_cadena_de_varias_sucursales_falla_solo_si_fallan_todas(monkeypatch):
    sucursales = [{"region_id": "a"}, {"region_id": "b"}]
    monkeypatch.setattr(ls.tata, "SUCURSALES", sucursales)

    def una_cae(url):
        if "%22a%22" in url or '"a"' in url:
            raise requests.exceptions.ReadTimeout("timed out")
        return {"data": {"search": {"products": {"edges": []}}}}
    monkeypatch.setattr(ls, "_tata_get", una_cae)
    assert ls.buscar_tata("leche") == []  # contestó una: anduvo (no lo tiene)

    monkeypatch.setattr(ls, "_tata_get", lambda url: (_ for _ in ()).throw(_http_error(403)))
    with pytest.raises(ls.FallaDeCadena) as e:
        ls.buscar_tata("leche")
    assert e.value.tipo == "bloqueo"


def test_probar_una_cadena(monkeypatch):
    _tareas_falsas(monkeypatch, **{"Pigalle": [_producto("Pigalle", 1), _producto("Pigalle", 2)],
                                   "Electrohogar": requests.exceptions.ConnectionError("Failed to resolve 'electrohogar.uy'")})
    assert ls.probar_cadena("Pigalle") == {"cadena": "Pigalle", "anda": True, "productos": 2}
    r = ls.probar_cadena("Electrohogar")
    assert r["anda"] is False and r["tipo"] == "no_existe" and r["de_afuera"] is True
    with pytest.raises(ValueError):
        ls.probar_cadena("NoExiste")


# ── 2. Lo que dice Valentina ─────────────────────────────────────────────────

def test_valentina_dice_que_trajo_que_fallo_y_que_quedo_anotado():
    """El ejemplo de Ivan: «Te traigo Ta-Ta, El Dorado y GDU. FarmaShop falló y
    ya se lo pasé al equipo técnico. Cuando lo arreglen te aviso y lo completo acá»."""
    frase = sc.frase_de_la_busqueda(["Ta-Ta", "ElDorado", "GDU"], {"FarmaShop": ls.FallaDeCadena("bloqueo").como_dict()})
    assert frase.startswith("Te traje lo de Ta-Ta, El Dorado y Disco, Devoto y Géant.")
    # Ivan, 29/12/2026: la que no deja entrar al servidor lo dice así, no «no respondió».
    assert "FarmaShop no deja entrar al servidor de la plataforma." in frase
    assert "Ya se lo pasé a Bruno, del Escuadrón" in frase and "campanita" in frase and "lo completo acá" in frase
    otra = sc.frase_de_la_busqueda([], {"FarmaShop": ls.FallaDeCadena("tiempo").como_dict()})
    assert "FarmaShop no respondió: no contestó a tiempo." in otra


def test_lo_de_afuera_se_explica_y_no_se_promete_un_arreglo():
    frase = sc.frase_de_la_busqueda(["Fama"], {"Electrohogar": ls.FallaDeCadena("no_existe").como_dict()})
    assert "Electrohogar no está: su página no existe" in frase
    assert "no se arregla de nuestro lado" in frase and "Bruno" not in frase


def test_al_volver_dice_que_completo_y_que_sigue_faltando():
    caida = SimpleNamespace(tipo="tiempo", desde=datetime(2026, 12, 3, 17, 5, tzinfo=timezone.utc))
    frase = sc.frase_de_lo_completado({"FarmaShop": 12, "Botiga": 0}, {"ElDorado": caida})
    assert "¡FarmaShop ya anda! Sumé 12 productos a la lista." in frase
    assert "¡Botiga ya anda! Lo busqué y no tiene lo que buscabas." in frase
    assert "El Dorado sigue sin responder desde el 03/12 a las 14:05" in frase  # hora de Montevideo
    assert "Bruno, del Escuadrón, ya lo tiene" in frase


def test_el_aviso_lleva_a_la_conversacion():
    assert sc.destino_del_aviso("42:FarmaShop") == "/precios?conversacion=42"
    assert sc.destino_del_aviso(":FarmaShop") == "/precios"
    assert sc.destino_del_aviso(None) == "/precios"


def test_al_escuadron_le_llega_solo_lo_que_dura_y_es_del_codigo():
    ahora = datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)
    falla = lambda tipo, minutos, cadena="FarmaShop": SimpleNamespace(  # noqa: E731
        cadena=cadena, estado="abierta", tipo=tipo, desde=ahora - timedelta(minutes=minutos))
    assert not sc.para_el_escuadron(falla("tiempo", 10), ahora)  # un corte suelto: la plataforma la reprueba antes
    assert sc.para_el_escuadron(falla("bloqueo", 31), ahora)
    assert not sc.para_el_escuadron(falla("no_existe", 600), ahora)  # de afuera
    assert not sc.para_el_escuadron(falla("tiempo", 600, cadena="CadenaQueCerro"), ahora)  # ya no se busca
    assert not sc.para_el_escuadron(SimpleNamespace(estado="arreglada", tipo="bloqueo", desde=ahora - timedelta(days=1)), ahora)


def test_una_cadena_que_ya_no_se_busca_no_se_vuelve_a_probar(monkeypatch):
    """Una falla abierta de antes, de una cadena que se sacó de la plataforma:
    probar_cadena no la conoce y la anotaría como «no contestó a tiempo» (y a la
    media hora le llegaría al Escuadrón). No se prueba y queda como estaba."""
    ahora = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)

    def falla(cadena, tipo):
        return SimpleNamespace(cadena=cadena, estado="abierta", tipo=tipo, detalle="", desde=ahora - timedelta(days=1),
                               ultima_prueba=None, termino_de_prueba=None)

    vieja, farma = falla("CadenaQueCerro", "no_existe"), falla("FarmaShop", "bloqueo")

    async def abiertas(db, cadenas=None):
        return {"CadenaQueCerro": vieja, "FarmaShop": farma}

    class Base:
        async def commit(self):
            pass

    monkeypatch.setattr(sc, "abiertas", abiertas)
    probadas = []

    def probar(cadena, termino):
        probadas.append(cadena)
        return {"anda": False, "tipo": "bloqueo", "detalle": "HTTP 403"}

    assert asyncio.run(sc.revisar_abiertas(Base(), probar=probar, ahora=ahora)) == []
    assert probadas == ["FarmaShop"]
    assert vieja.tipo == "no_existe" and vieja.ultima_prueba is None
    assert farma.ultima_prueba == ahora



# ── 3 y 6. Los avisos y la misma regla para todos ────────────────────────────

def test_el_aviso_de_que_se_arreglo_sale_solo_por_la_campanita_y_con_buscar_precios():
    from app.api.routes.watchlist import _notif_visible
    from app.services import avisos_por_mail

    assert not avisos_por_mail.va_por_mail(sc.ORIGEN, "7:FarmaShop")
    assert avisos_por_mail.destino(SimpleNamespace(origen_tipo=sc.ORIGEN, origen_ref="7:FarmaShop",
                                                   watchlist_item_id=None)) == "/precios?conversacion=7"
    usuario = lambda *p: SimpleNamespace(is_superuser=False, permissions=list(p))  # noqa: E731
    aviso = SimpleNamespace(origen_tipo=sc.ORIGEN)
    assert _notif_visible(usuario("precios.search"), aviso)
    assert not _notif_visible(usuario("precios.listas"), aviso)


def test_todos_los_agentes_que_conversan_tienen_la_regla_de_soporte():
    from app.api.routes import chat
    from app.services import escuadron
    from app.services.cenefas import chat_cenefas
    from app.services.facturacion import chat_finanzas
    from app.services.tino_personas import REGLA_DE_SOPORTE

    for nombre, prompt in [("Don Tino", chat._SYSTEM_PROMPT), ("Lucía en Cenefas", chat_cenefas._SYSTEM_PROMPT),
                           ("Valentina en Finanzas", chat_finanzas._SYSTEM_PROMPT)]:
        assert REGLA_DE_SOPORTE in prompt, nombre
    for i in escuadron.INTEGRANTES:
        assert "SI ALGO NO ANDA, SOS EL SOPORTE" in escuadron.armar_prompt(i, "(guía)"), i.nombre
    assert "no se pudo consultar" in REGLA_DE_SOPORTE  # no es lo mismo que «no hay»


def test_la_busqueda_de_los_chats_dice_que_no_respondio(monkeypatch):
    from app.services.precios_ia import buscar_precios_para_chat

    _tareas_falsas(monkeypatch, **{"Ta-Ta": [_producto("Ta-Ta")], "ElDorado": [], "FarmaShop": _http_error(403)})
    salida = json.loads(asyncio.run(buscar_precios_para_chat("leche")))
    assert [r["tienda"] for r in salida["resultados"]] == ["Ta-Ta"]
    assert salida["contestaron_sin_productos"] == ["El Dorado"]
    assert salida["no_respondieron"] == [{"cadena": "FarmaShop", "motivo": "no deja entrar al servidor de la plataforma",
                                          "de_afuera": False,
                                          "anotada_para_el_equipo_tecnico": False}]  # sin base, no se anota
    ls._cache.clear()


# ── El pedido para el Escuadrón (backend/scripts/pedidos_de_la_plataforma.py) ─

AHORA = datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc)


def _estado(*cadenas):
    return {"generado": AHORA.isoformat(), "minutos_para_el_escuadron": 30, "cadenas": list(cadenas)}


def _fila(cadena="FarmaShop", estado="abierta", tipo="bloqueo", para=True, desde="2026-12-03T17:00:00+00:00", **extra):
    return {"cadena": cadena, "nombre": sc.nombre_de(cadena), "estado": estado, "tipo": tipo,
            "motivo": ls.MOTIVOS[tipo], "detalle": "HTTP 403 for url: https://tienda.farmashop.com.uy/graphql?q=x",
            "de_afuera": tipo == "no_existe", "desde": desde, "ultima": desde, "veces": 3,
            "ultima_prueba": None, "arreglada": None, "para_el_escuadron": para, **extra}


def test_abre_un_pedido_por_cadena_con_lo_tecnico_y_nada_de_nadie(tmp_path):
    hechos = pp.aplicar(_estado(_fila(), _fila("ElDorado", para=False), _fila("Electrohogar", tipo="no_existe")), tmp_path, AHORA)
    assert hechos == ["2026-12-03-farmashop-en-vivo.md: nuevo"]  # El Dorado todavía no, Electrohogar es de afuera
    texto = (tmp_path / "2026-12-03-farmashop-en-vivo.md").read_text(encoding="utf-8")
    assert "- **Estado:** abierto" in texto and "- **Visto:** 03/12" in texto
    assert "bloqueo — no deja entrar al servidor de la plataforma" in texto
    assert "?q=x" not in texto  # sin la consulta de la URL
    assert "probar_cadena_en_vivo.py FarmaShop" in texto
    # El veredicto de los lunes no lo confunde con su pedido de la cadena.
    assert not (tmp_path / "2026-12-03-farmashop.md").exists()


def test_no_duplica_suma_visto_y_actualiza_como_esta(tmp_path):
    pp.aplicar(_estado(_fila()), tmp_path, AHORA)
    otra = _fila(veces=9)
    assert pp.aplicar(_estado(otra), tmp_path, AHORA + timedelta(days=1)) == ["2026-12-03-farmashop-en-vivo.md: actualizado (abierto)"]
    texto = (tmp_path / "2026-12-03-farmashop-en-vivo.md").read_text(encoding="utf-8")
    assert "- **Visto:** 03/12, 04/12" in texto and "que la vieron fallar: 9" in texto
    assert len(list(tmp_path.glob("*.md"))) == 1
    # El mismo estado otra vez: nada que cambiar.
    assert pp.aplicar(_estado(otra), tmp_path, AHORA + timedelta(days=1)) == []


def test_se_cierra_cuando_vuelve_a_andar_pero_no_si_el_soporte_lo_esta_trabajando(tmp_path):
    pp.aplicar(_estado(_fila()), tmp_path, AHORA)
    arreglada = _fila(estado="arreglada", para=False, arreglada="2026-12-03T19:10:00+00:00")
    assert pp.aplicar(_estado(arreglada), tmp_path, AHORA) == ["2026-12-03-farmashop-en-vivo.md: cerrado, volvió a andar"]
    texto = (tmp_path / "2026-12-03-farmashop-en-vivo.md").read_text(encoding="utf-8")
    assert "- **Estado:** cerrado (volvió a andar en la plataforma el 03/12/2026 16:10; estaba «abierto»)" in texto

    otra = tmp_path / "otra"
    pp.aplicar(_estado(_fila()), otra, AHORA)
    ruta = otra / "2026-12-03-farmashop-en-vivo.md"
    ruta.write_text(ruta.read_text(encoding="utf-8").replace("- **Estado:** abierto", "- **Estado:** esperando a Ivan"), encoding="utf-8")
    assert pp.aplicar(_estado(arreglada), otra, AHORA) == []


def test_un_arreglo_publicado_que_vuelve_a_fallar_abre_otro(tmp_path):
    pp.aplicar(_estado(_fila()), tmp_path, AHORA)
    ruta = tmp_path / "2026-12-03-farmashop-en-vivo.md"
    ruta.write_text(ruta.read_text(encoding="utf-8").replace("- **Estado:** abierto", "- **Estado:** publicado"), encoding="utf-8")
    hechos = pp.aplicar(_estado(_fila(desde="2026-12-05T10:00:00+00:00")), tmp_path, AHORA + timedelta(days=2))
    assert hechos == ["2026-12-03-farmashop-en-vivo.md: cerrado, volvió a fallar", "2026-12-05-farmashop-en-vivo.md: nuevo"]


def test_una_que_se_arreglo_y_volvio_a_caer_no_cierra_el_pedido_nuevo(tmp_path):
    vieja = _fila(estado="arreglada", para=False, desde="2026-12-01T10:00:00+00:00", arreglada="2026-12-02T10:00:00+00:00")
    nueva = _fila(desde="2026-12-03T16:00:00+00:00")
    pp.aplicar(_estado(vieja, nueva), tmp_path, AHORA)
    hechos = pp.aplicar(_estado(vieja, nueva), tmp_path, AHORA + timedelta(hours=1))
    assert hechos == []
    assert "- **Estado:** abierto" in (tmp_path / "2026-12-03-farmashop-en-vivo.md").read_text(encoding="utf-8")


def test_el_script_lee_el_json_y_avisa_si_no_tiene_la_forma(tmp_path):
    estado = tmp_path / "estado.json"
    estado.write_text(json.dumps(_estado(_fila())), encoding="utf-8")
    assert pp.main(["--estado", str(estado), "--carpeta", str(tmp_path / "soporte"), "--ahora", AHORA.isoformat()]) == 0
    assert (tmp_path / "soporte" / "2026-12-03-farmashop-en-vivo.md").exists()
    estado.write_text("<html>dormida</html>", encoding="utf-8")
    assert pp.main(["--estado", str(estado), "--carpeta", str(tmp_path / "soporte")]) == 2


# ── Con base: anotar, avisar, el chat guardado y las rutas ───────────────────

if URL:
    from sqlalchemy import select

    from app.models.notificacion import Notificacion
    from app.models.soporte import CadenaConFalla, CadenaConFallaPersona, ConversacionDePrecios
    from test_tablero_agencia_api import Cliente, _persona, correr


async def _abiertas(d):
    async with d.Sesion() as s:
        return (await s.execute(select(CadenaConFalla).where(CadenaConFalla.estado == "abierta"))).scalars().all()


@_con_base
def test_una_sola_abierta_por_cadena_y_a_quien_avisarle():
    async def prueba(d):
        ana = await _persona(d, "Ana Precios", permisos=("precios.search",))
        async with d.Sesion() as s:
            await sc.registrar_fallas(s, {"FarmaShop": ls.FallaDeCadena("bloqueo", "HTTP 403")},
                                      user_id=ana.id, termino="leche")
            await sc.registrar_fallas(s, {"FarmaShop": ls.FallaDeCadena("tiempo", "timed out")},
                                      user_id=ana.id, termino="yerba")
            await sc.registrar_fallas(s, {"FarmaShop": ls.FallaDeCadena("tiempo")},
                                      user_id=d.lucia.id, termino="arroz")
            await s.commit()
        abiertas = await _abiertas(d)
        assert len(abiertas) == 1
        f = abiertas[0]
        assert (f.cadena, f.tipo, f.veces, f.termino_de_prueba) == ("FarmaShop", "tiempo", 3, "arroz")
        async with d.Sesion() as s:
            personas = (await s.execute(select(CadenaConFallaPersona).where(CadenaConFallaPersona.falla_id == f.id)
                                        .order_by(CadenaConFallaPersona.user_id))).scalars().all()
        assert sorted((p.user_id, p.termino) for p in personas) == sorted([(ana.id, "yerba"), (d.lucia.id, "arroz")])
    correr(prueba)


@_con_base
def test_cuando_vuelve_a_andar_avisa_en_la_campanita_y_lleva_a_la_conversacion():
    async def prueba(d):
        ana = await _persona(d, "Ana Precios", permisos=("precios.search",))
        async with d.Sesion() as s:
            r = await sc.al_terminar_la_busqueda(
                s, user_id=ana.id, termino="leche", cadenas=["Ta-Ta", "FarmaShop"], encontradas=["Ta-Ta"],
                contestaron=["Ta-Ta"], fallas={"FarmaShop": ls.FallaDeCadena("bloqueo", "HTTP 403")},
                conversacion_id=None, items_por_cadena={"Ta-Ta": 5, "FarmaShop": 0})
        conv_id = r["conversacion_id"]
        # Un bloqueo se dice así desde el 29/12/2026 (no «no respondió»).
        assert conv_id and "FarmaShop no deja entrar al servidor de la plataforma" in r["mensaje"]
        async with d.Sesion() as s:
            conv = await s.get(ConversacionDePrecios, conv_id)
            assert conv.pendientes == ["FarmaShop"] and conv.mensajes[-1]["rol"] == sc.ROL_VALENTINA

        # La plataforma la vuelve a probar: todavía no anda, sigue abierta y sin aviso.
        async with d.Sesion() as s:
            assert await sc.revisar_abiertas(s, probar=lambda c, t: {"anda": False, "tipo": "bloqueo", "detalle": "HTTP 403"}) == []
        # A los 15 minutos, anda: se cierra y le avisa.
        async with d.Sesion() as s:
            despues = datetime.now(timezone.utc) + timedelta(minutes=sc.MINUTOS_ENTRE_PRUEBAS + 1)
            assert await sc.revisar_abiertas(s, probar=lambda c, t: {"anda": True, "productos": 7}, ahora=despues) == ["FarmaShop"]
        assert await _abiertas(d) == []
        async with d.Sesion() as s:
            avisos = (await s.execute(select(Notificacion).where(Notificacion.user_id == ana.id))).scalars().all()
        assert len(avisos) == 1
        aviso = avisos[0]
        assert aviso.origen_tipo == sc.ORIGEN and aviso.origen_ref == f"{conv_id}:FarmaShop"
        assert aviso.mail_pendiente is False
        assert aviso.mensaje == ("Bruno, del Escuadrón, arregló FarmaShop: volvé a tu consulta «leche» "
                                 "y Valentina la completa.")

        # Vuelve a la conversación (la pantalla repite la búsqueda con ella): Valentina completa.
        async with d.Sesion() as s:
            r = await sc.al_terminar_la_busqueda(
                s, user_id=ana.id, termino="leche", cadenas=["Ta-Ta", "FarmaShop"], encontradas=["Ta-Ta", "FarmaShop"],
                contestaron=["Ta-Ta", "FarmaShop"], fallas={}, conversacion_id=conv_id,
                items_por_cadena={"Ta-Ta": 5, "FarmaShop": 12})
        assert r == {"conversacion_id": conv_id, "mensaje": "¡FarmaShop ya anda! Sumé 12 productos a la lista."}
        async with d.Sesion() as s:
            assert (await s.get(ConversacionDePrecios, conv_id)).pendientes == []
    correr(prueba)


@_con_base
def test_una_busqueda_de_cualquiera_que_la_trae_bien_tambien_la_cierra():
    async def prueba(d):
        ana = await _persona(d, "Ana Precios", permisos=("precios.search",))
        async with d.Sesion() as s:
            await sc.registrar_fallas(s, {"GDU": ls.FallaDeCadena("caido", "HTTP 502")}, user_id=ana.id, termino="leche")
            await s.commit()
        async with d.Sesion() as s:
            r = await sc.al_terminar_la_busqueda(
                s, user_id=d.lucia.id, termino="arroz", cadenas=None, encontradas=["GDU"], contestaron=["GDU"],
                fallas={}, conversacion_id=None, items_por_cadena={"GDU": 3})
        assert r == {"conversacion_id": None, "mensaje": None}  # sin fallas, Valentina no interrumpe
        assert await _abiertas(d) == []
        async with d.Sesion() as s:
            aviso = (await s.execute(select(Notificacion).where(Notificacion.user_id == ana.id))).scalar_one()
        assert aviso.origen_ref == ":GDU"  # sin conversación (fue desde otro lado): a Buscar precios
    correr(prueba)


@_con_base
def test_el_estado_publico_no_tiene_datos_de_nadie():
    async def prueba(d):
        ana = await _persona(d, "Ana Precios", permisos=("precios.search",))
        async with d.Sesion() as s:
            await sc.registrar_fallas(s, {"FarmaShop": ls.FallaDeCadena("bloqueo", "HTTP 403"),
                                          "Electrohogar": ls.FallaDeCadena("no_existe", "Failed to resolve")},
                                      user_id=ana.id, termino="crema para manos de ana")
            await s.commit()
        # Sin sesión: lo lee el workflow.
        r = await d.http.get("/api/v1/soporte/cadenas")
        assert r.status_code == 200, r.text
        crudo = r.text
        assert "crema" not in crudo and "Ana" not in crudo and "termino" not in crudo
        por_cadena = {c["cadena"]: c for c in r.json()["cadenas"]}
        assert por_cadena["FarmaShop"]["para_el_escuadron"] is False  # recién: todavía no
        assert por_cadena["Electrohogar"]["de_afuera"] is True
        assert set(por_cadena["FarmaShop"]) == {
            "cadena", "nombre", "estado", "tipo", "motivo", "detalle", "de_afuera", "desde", "ultima", "veces",
            "ultima_prueba", "arreglada", "para_el_escuadron"}
        # A la media hora, le toca al Escuadrón (y a lo de afuera, nunca).
        async with d.Sesion() as s:
            estado = await sc.estado_publico(s, ahora=datetime.now(timezone.utc) + timedelta(minutes=31))
        por_cadena = {c["cadena"]: c for c in estado["cadenas"]}
        assert por_cadena["FarmaShop"]["para_el_escuadron"] is True
        assert por_cadena["Electrohogar"]["para_el_escuadron"] is False
    correr(prueba)


@_con_base
def test_el_historial_es_de_cada_uno_y_tiene_tope():
    async def prueba(d):
        ana = await _persona(d, "Ana Precios", permisos=("precios.search",))
        async with d.Sesion() as s:
            for i in range(sc.TOPE_CONVERSACIONES + 2):
                c = await sc.nueva_conversacion(s, ana.id, f"busqueda {i}", ["Ta-Ta"])
                sc.sumar_mensaje(c, "persona", f"hola {i}")
            await s.commit()
        cliente = Cliente(d.http, ana)
        r = await cliente.get("/precios/ia/conversaciones")
        assert r.status_code == 200, r.text
        lista = r.json()["conversaciones"]
        assert len(lista) == sc.TOPE_CONVERSACIONES
        assert lista[0]["termino"] == f"busqueda {sc.TOPE_CONVERSACIONES + 1}" and lista[0]["ultimo"].startswith("hola")
        assert "mensajes" not in lista[0]
        una = await cliente.get(f"/precios/ia/conversaciones/{lista[0]['id']}")
        assert una.status_code == 200 and una.json()["mensajes"][0]["rol"] == "persona"
        # La de otra persona no se ve, y sin la pantalla de Buscar precios tampoco.
        assert (await Cliente(d.http, d.lucia).get(f"/precios/ia/conversaciones/{lista[0]['id']}")).status_code in (403, 404)
        sin_precios = await _persona(d, "Sin Precios", permisos=("calendario.view",))
        assert (await Cliente(d.http, sin_precios).get("/precios/ia/conversaciones")).status_code == 403
        # Un mensaje larguísimo se recorta, y la conversación guarda los últimos TOPE_MENSAJES.
        async with d.Sesion() as s:
            c = await s.get(ConversacionDePrecios, lista[0]["id"])
            for i in range(sc.TOPE_MENSAJES + 5):
                sc.sumar_mensaje(c, sc.ROL_VALENTINA, "x" * (sc.LARGO_DEL_MENSAJE + 10))
            await s.commit()
            await s.refresh(c)
            assert len(c.mensajes) == sc.TOPE_MENSAJES and len(c.mensajes[-1]["texto"]) == sc.LARGO_DEL_MENSAJE
    correr(prueba)


@_con_base
def test_buscar_precios_dice_quien_no_respondio_y_valentina_lo_anota(monkeypatch):
    from app.services import precios_ia

    async def sin_ia_filtro(termino, items, db=None, user_id=None, **_k):
        return {"indices_mantener": list(range(len(items))), "conteo_por_marca": {}, "fallo_parcial": False}

    async def sin_sinonimos(*_a, **_k):
        return []

    monkeypatch.setattr(precios_ia, "filtrar_relevancia_automatica", sin_ia_filtro)
    monkeypatch.setattr(precios_ia, "generar_sinonimos_busqueda", sin_sinonimos)
    _tareas_falsas(monkeypatch, **{"Ta-Ta": [_producto("Ta-Ta")], "ElDorado": [], "FarmaShop": _http_error(403)})

    async def prueba(d):
        ana = await _persona(d, "Ana Precios", permisos=("precios.search",))
        r = await Cliente(d.http, ana).get("/precios/buscar-vivo-stream",
                                          params={"q": "leche", "cadenas": "Ta-Ta,ElDorado,FarmaShop"})
        assert r.status_code == 200
        eventos = [json.loads(l[6:]) for l in r.text.splitlines() if l.startswith("data: ")]
        por_cadena = {e["cadena"]: e for e in eventos if "cadena" in e}
        assert por_cadena["ElDorado"]["items"] == [] and "falla" not in por_cadena["ElDorado"]  # no lo tiene
        assert por_cadena["FarmaShop"]["falla"]["tipo"] == "bloqueo"
        # Ivan, 29/12/2026: «no deja entrar al servidor», nunca «0 resultados» ni «OK».
        assert por_cadena["FarmaShop"]["error"] == "FarmaShop no deja entrar al servidor de la plataforma"
        assert "_falla" not in por_cadena["FarmaShop"]
        fin = eventos[-1]
        assert fin["done"] is True and [c["cadena"] for c in fin["no_respondieron"]] == ["FarmaShop"]
        assert fin["no_respondieron"][0]["frase"] == "FarmaShop no deja entrar al servidor de la plataforma"
        assert fin["conversacion_id"] and fin["mensaje_tina"].startswith("Te traje lo de Ta-Ta.")
        assert [f.cadena for f in await _abiertas(d)] == ["FarmaShop"]

        # «Solo este producto» también separa «no está» de «no respondió».
        r = await Cliente(d.http, ana).post("/precios/mismo-producto", json={
            "producto": {"tienda": "Ta-Ta", "nombre": "Producto 1"}, "candidatos": [],
            "cadenas": ["Ta-Ta", "ElDorado", "FarmaShop"]})
        assert r.status_code == 200, r.text
        cuerpo = r.json()
        assert "FarmaShop" not in cuerpo["sin_encontrar"]
        assert [c["cadena"] for c in cuerpo["no_respondieron"]] == ["FarmaShop"]
    correr(prueba)
    ls._cache.clear()
