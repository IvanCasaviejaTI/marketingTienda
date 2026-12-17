"""Las campañas de la competencia en la API (app/api/routes/campanas.py y
app/services/campanas_competencia.py): el permiso de la cuenta de Valentina (y la 0106 que se lo
da), lo que pide cada ruta, que solo acepta fechas, huellas y los dos archivos de la lista, el
horario (lunes a viernes a las 7:30) y la corrida en un proceso aparte con candado y tope.
Sin base ni red: el usuario va por dependency_overrides y el Storage es una carpeta."""
import asyncio
import importlib.util
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES, SOLO_A_MANO
from app.services import campanas_competencia as cc

UY = ZoneInfo("America/Montevideo")
FECHA = "2026-12-07"
H1 = "a" * 40
URL = os.environ.get("TEST_DATABASE_URL")


def uy(dia, hora, minuto=0):
    return datetime(2026, 12, dia, hora, minuto, tzinfo=UY)


# ── El permiso ────────────────────────────────────────────────────────────────

def test_el_permiso_existe_y_no_viene_con_ningun_rol_salvo_superadmin():
    assert cc.PERMISO in ALL_PERMISSIONS and cc.PERMISO in SOLO_A_MANO
    for rol in DEFAULT_ROLES:
        assert (cc.PERMISO in rol["permissions"]) == (rol["name"] == "Superadmin"), rol["name"]


def _migracion():
    ruta = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0106_permiso_campanas_competencia.py"
    spec = importlib.util.spec_from_file_location("m0106", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_la_0106_se_lo_da_solo_a_la_cuenta_de_valentina():
    m = _migracion()
    assert m.revision == "0106" and m.down_revision == "0105" and m.PERMISO == cc.PERMISO
    valentina = ["clientes_vip.view", "clientes_vip.cargar"]
    assert m.con_el_permiso(valentina, clave_fija=True) == valentina + [cc.PERMISO]
    assert m.con_el_permiso(valentina + [cc.PERMISO], clave_fija=True) == valentina + [cc.PERMISO]  # no se repite
    assert m.con_el_permiso(valentina, clave_fija=False) == valentina  # Emi carga VIP, pero no es la cuenta de agente
    assert m.con_el_permiso(["calendario.view"], clave_fija=True) == ["calendario.view"]  # otra cuenta de agente
    assert m.con_el_permiso(valentina, clave_fija=True, externo=True) == valentina
    assert m.con_el_permiso(None, clave_fija=True) == []


# ── Lo que pide cada ruta ─────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def rutas():
    from fastapi.routing import APIRoute

    from app.main import app
    from test_permisos_por_pantalla import _permisos_de

    tabla = {}

    def recorrer(rs):
        for r in rs:
            if isinstance(r, APIRoute):
                if "/campanas/" in r.path:
                    for metodo in r.methods:
                        tabla[(metodo, r.path.split("/api/v1", 1)[-1])] = _permisos_de(r.dependant)
            elif getattr(r, "original_router", None) is not None:
                recorrer(r.original_router.routes)
            elif getattr(r, "routes", None):
                recorrer(r.routes)
    recorrer(app.routes)
    return tabla


def test_cada_ruta_pide_el_permiso_de_valentina_menos_correr_y_el_estado(rutas):
    assert len(rutas) == 14
    assert ("GET", "/campanas/secciones") in rutas  # la de la presentación de GDU de los lunes (15/12/2026)
    for (metodo, ruta), permisos in rutas.items():
        if ruta.endswith("/correr"):
            assert permisos == {"platform.admin"}
        elif ruta.endswith("/estado"):
            assert permisos == {cc.PERMISO, "platform.admin"}
        else:
            assert permisos == {cc.PERMISO}, (metodo, ruta)


# ── La API, con el Storage en una carpeta ─────────────────────────────────────

@pytest.fixture
def storage(monkeypatch, tmp_path):
    alm, _, _ = cc.modulos()
    a = alm.AlmacenLocal(tmp_path, hay_historial=True)
    monkeypatch.setattr(cc, "almacen", lambda: a)
    monkeypatch.setattr(cc, "hoy_uy", lambda ahora=None: FECHA)
    return a


def _cliente(app, permisos, email="agente@prueba.test"):
    from app.core.deps import get_current_user

    usuario = SimpleNamespace(id=1, email=email, is_superuser=False, es_externo=False, permissions=list(permisos))
    app.dependency_overrides[get_current_user] = lambda: usuario
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba/api/v1")


def _correr_api(prueba):
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter
    from app.main import app

    antes = limiter.enabled
    limiter.enabled = False
    try:
        asyncio.run(prueba(app))
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        limiter.enabled = antes


def _dia(promos=None):
    promos = promos if promos is not None else [
        {"cadena": "Disco", "clave": "c1", "promo": "[Banner] Destacado", "imagen_hash": H1, "orden": 1,
         "posicion": "Carrusel principal 1/5", "tipo": "", "origen": "Banner de portada"},
        {"cadena": "Ta-Ta", "clave": "c2", "promo": "Martes BROU", "imagen_hash": "", "orden": 999,
         "tipo": "Campaña de la cadena", "origen": "Bases y condiciones"}]
    return {"fecha": FECHA, "promos": promos, "nuevas_hoy": ["c1"], "info": ["Cómo"], "avisos": [],
            "cadenas": {"Disco": {"estado": "ok", "filas": 1, "camino": "plataforma"},
                        "Ta-Ta": {"estado": "ok", "filas": 1, "camino": "plataforma"}}}


def test_sin_el_permiso_no_se_ve_nada(storage):
    async def prueba(app):
        async with _cliente(app, ["calendario.view", "precios.search"]) as c:
            for ruta in ("/campanas/estado", "/campanas/dias", f"/campanas/dia?fecha={FECHA}", "/campanas/lecturas",
                         f"/campanas/banners?fecha={FECHA}", f"/campanas/banners/{H1}", "/campanas/archivos/aprendizajes.md",
                         f"/campanas/excel?fecha={FECHA}", f"/campanas/resumen?fecha={FECHA}",
                         f"/campanas/secciones?fecha={FECHA}"):
                assert (await c.get(ruta)).status_code == 403, ruta
            assert (await c.put(f"/campanas/dia?fecha={FECHA}", json={"dia": _dia()})).status_code == 403
            assert (await c.put("/campanas/lecturas", json={})).status_code == 403
            assert (await c.post("/campanas/correr")).status_code == 403
    _correr_api(prueba)


def test_valentina_sube_el_dia_baja_el_excel_los_banners_y_guarda_lecturas_y_archivos(storage):
    alm, _, _ = cc.modulos()
    storage.guardar(alm.clave_banner(H1), b"\xff\xd8jpg")

    async def prueba(app):
        async with _cliente(app, [cc.PERMISO]) as c:
            assert (await c.get(f"/campanas/dia?fecha={FECHA}")).status_code == 404
            assert (await c.get("/campanas/estado", params={"fecha": FECHA})).json()["estado"] in ("esperando", "sin corrida")
            # Sube el día enriquecido: el Excel se rehace en el servidor.
            r = await c.put(f"/campanas/dia?fecha={FECHA}", json={"dia": _dia(), "resumen": {"fecha": FECHA}})
            assert r.status_code == 200 and r.json() == {"fecha": FECHA, "filas": 2, "resumen": True}
            assert (await c.get(f"/campanas/dia?fecha={FECHA}")).json()["promos"][0]["clave"] == "c1"
            assert (await c.get("/campanas/dias")).json() == [FECHA]
            assert (await c.get(f"/campanas/resumen?fecha={FECHA}")).json() == {"fecha": FECHA}
            x = await c.get(f"/campanas/excel?fecha={FECHA}")
            assert x.status_code == 200 and x.content[:2] == b"PK" and "campanas_2026-12-07.xlsx" in x.headers["content-disposition"]
            # Las secciones que guardó Mi competencia (para la presentación de GDU de los lunes).
            assert (await c.get(f"/campanas/secciones?fecha={FECHA}")).status_code == 404
            storage.guardar(alm.clave_dia(FECHA, "secciones"),
                            json.dumps({"c1": {"secciones": ["Bebidas"], "fuente": "productos"}}).encode())
            assert (await c.get(f"/campanas/secciones?fecha={FECHA}")).json() == {
                "c1": {"secciones": ["Bebidas"], "fuente": "productos"}}
            assert (await c.get("/campanas/secciones?fecha=../x")).status_code == 422
            # Los banners del día: con su fila, si está guardado y si ya lo leyó.
            b = (await c.get(f"/campanas/banners?fecha={FECHA}")).json()
            assert b == [{"huella": H1, "cadena": "Disco", "posicion": "Carrusel principal 1/5", "orden": 1,
                          "filas": ["c1"], "promo": "[Banner] Destacado", "leida": False, "guardada": True}]
            assert (await c.get(f"/campanas/banners/{H1}")).content == b"\xff\xd8jpg"
            assert (await c.get(f"/campanas/banners/{'b' * 40}")).status_code == 404
            assert (await c.get("/campanas/banners/..%2F..%2Fetc")).status_code in (400, 404)
            # Sus lecturas, validadas.
            r = await c.put("/campanas/lecturas", json={H1: {"promo": "Coca-Cola 2x1", "tipo": "marca", "anunciante": "Coca-Cola"}})
            assert r.status_code == 200 and r.json() == {"guardadas": 1}
            lecturas = (await c.get("/campanas/lecturas")).json()
            assert lecturas[H1]["leida"] == FECHA and lecturas[H1]["anunciante"] == "Coca-Cola"
            assert (await c.get(f"/campanas/banners?fecha={FECHA}")).json()[0]["leida"] is True
            assert (await c.put("/campanas/lecturas", json={"no-es-huella": {"promo": "x"}})).status_code == 400
            # Aprendizajes y procesados, y nada más.
            assert (await c.get("/campanas/archivos/aprendizajes.md")).status_code == 404
            assert (await c.put("/campanas/archivos/aprendizajes.md", content="## Semana\n- Ta-Ta: martes BROU".encode())).status_code == 200
            assert (await c.get("/campanas/archivos/aprendizajes.md")).text.startswith("## Semana")
            assert (await c.put("/campanas/archivos/.env", content=b"x")).status_code == 404
            assert (await c.get("/campanas/archivos/lecturas.json")).status_code == 404
    _correr_api(prueba)


def test_el_dia_que_se_sube_tiene_que_cerrar(storage):
    async def prueba(app):
        async with _cliente(app, [cc.PERMISO]) as c:
            otro = dict(_dia(), fecha="2026-12-08")
            assert (await c.put(f"/campanas/dia?fecha={FECHA}", json={"dia": otro})).status_code == 400
            assert (await c.put(f"/campanas/dia?fecha={FECHA}", json={"dia": _dia([{"cadena": "Disco"}])})).status_code == 400
            assert (await c.put(f"/campanas/dia?fecha={FECHA}", json=[1, 2])).status_code == 400
            assert (await c.put(f"/campanas/dia?fecha={FECHA}", content=b"no es json")).status_code == 400
            assert (await c.put("/campanas/dia?fecha=../x", json={"dia": _dia()})).status_code == 422
            grande = b"x" * (11 * 1024 * 1024)
            assert (await c.put("/campanas/archivos/procesados.txt", content=grande)).status_code == 413
    _correr_api(prueba)


def test_correr_ahora_es_de_un_admin_y_una_por_vez(storage, monkeypatch):
    lanzadas = []
    monkeypatch.setattr(cc, "iniciar", lambda fecha, por: lanzadas.append((fecha, por)))

    async def prueba(app):
        async with _cliente(app, ["platform.admin"], email="admin@prueba.test") as c:
            r = await c.post("/campanas/correr")
            assert r.status_code == 202 and r.json() == {"fecha": FECHA, "estado": "corriendo"}
            assert lanzadas == [(FECHA, "a pedido de admin@prueba.test")]
            assert (await c.get("/campanas/estado")).status_code == 200  # el admin ve el estado
            assert (await c.get(f"/campanas/dia?fecha={FECHA}")).status_code == 403  # pero no los datos

            def ocupado(fecha, por):
                raise cc.YaHayUnaCorrida(fecha)
            monkeypatch.setattr(cc, "iniciar", ocupado)
            assert (await c.post("/campanas/correr")).status_code == 409
    _correr_api(prueba)


# ── El horario ────────────────────────────────────────────────────────────────

def test_de_lunes_a_viernes_a_las_7_30_y_si_no_corrio_apenas_se_pueda():
    assert cc.cuando_correr(uy(7, 6, 0), hecho_hoy=False) == uy(7, 7, 30)  # lunes antes de hora
    assert cc.cuando_correr(uy(7, 9, 0), hecho_hoy=False) == uy(7, 9, 0)  # el servidor no estaba: ya
    assert cc.cuando_correr(uy(7, 9, 0), hecho_hoy=True) == uy(8, 7, 30)  # hecha: mañana
    assert cc.cuando_correr(uy(11, 8, 0), hecho_hoy=True) == uy(14, 7, 30)  # viernes hecha: el lunes
    assert cc.cuando_correr(uy(12, 9, 0), hecho_hoy=False) == uy(14, 7, 30)  # sábado: nada hasta el lunes
    assert cc.cuando_correr(uy(13, 23, 0), hecho_hoy=False) == uy(14, 7, 30)  # domingo
    # Solo dentro de su turno: de 7:30 a 12; a la tarde o a la noche, aunque no haya corrido, no
    # (15/12/2026: un reinicio a las 22:50 había lanzado la de los precios).
    assert cc.cuando_correr(uy(7, 11, 59), hecho_hoy=False) == uy(7, 11, 59)
    assert cc.cuando_correr(uy(7, 12, 0), hecho_hoy=False) == uy(8, 7, 30)
    assert cc.cuando_correr(uy(7, 22, 50), hecho_hoy=False) == uy(8, 7, 30)
    assert cc.cuando_correr(uy(11, 22, 50), hecho_hoy=False) == uy(14, 7, 30)  # viernes a la noche: el lunes
    assert not cc.en_su_turno(uy(7, 22, 50)) and cc.en_su_turno(uy(7, 6, 0)) and not cc.en_su_turno(uy(12, 9, 0))


# ── La corrida en un proceso aparte ───────────────────────────────────────────

class _Proceso:
    def __init__(self, codigo=0, demora=0.0):
        self.codigo, self.demora, self.matado = codigo, demora, False

    async def wait(self):
        if self.matado:
            return -9
        await asyncio.sleep(self.demora)
        return self.codigo

    def kill(self):
        self.matado = True


def _con_proceso(monkeypatch, proceso, al_terminar=None):
    async def falso(fecha, intento=1):
        if al_terminar:
            al_terminar(fecha)
        return proceso, open(os.devnull, "wb")
    monkeypatch.setattr(cc, "_proceso", falso)


def test_la_corrida_que_termina_bien_devuelve_su_estado(storage, monkeypatch):
    _con_proceso(monkeypatch, _Proceso(0), lambda f: cc.guardar_estado(f, {"fecha": f, "estado": "terminada", "filas": 271}))
    r = asyncio.run(cc.correr(FECHA, "prueba"))
    assert r["estado"] == "terminada" and r["filas"] == 271 and cc.corriendo() is None


def test_si_el_proceso_falla_o_se_pasa_del_tope_queda_fallo(storage, monkeypatch):
    _con_proceso(monkeypatch, _Proceso(1), lambda f: cc.guardar_estado(f, {"fecha": f, "estado": "corriendo"}))
    r = asyncio.run(cc.correr(FECHA, "prueba"))
    assert r["estado"] == "fallo" and "código 1" in r["error"]
    assert cc.estado_guardado(FECHA)["estado"] == "fallo"

    lento = _Proceso(0, demora=5)
    _con_proceso(monkeypatch, lento)
    r = asyncio.run(cc.correr_proceso(FECHA, tope_s=0.05))
    assert lento.matado and r["estado"] == "fallo" and "tope" in r["error"]


def test_una_por_vez(storage, monkeypatch):
    _con_proceso(monkeypatch, _Proceso(0, demora=0.2),
                 lambda f: cc.guardar_estado(f, {"fecha": f, "estado": "terminada"}))

    async def dos():
        primera = asyncio.create_task(cc.correr(FECHA, "una"))
        await asyncio.sleep(0.05)
        assert cc.corriendo()["fecha"] == FECHA
        assert cc.estado(FECHA)["estado"] == "corriendo"
        with pytest.raises(cc.YaHayUnaCorrida):
            await cc.correr(FECHA, "otra")
        with pytest.raises(cc.YaHayUnaCorrida):
            cc.iniciar(FECHA, "otra")
        return await primera
    assert asyncio.run(dos())["estado"] == "terminada"


def test_una_que_quedo_corriendo_de_un_reinicio_se_ve_como_fallo(storage):
    # Sin el loop de las 7:30 en este proceso (el entorno de pruebas), nadie la vuelve a correr.
    cc.guardar_estado(FECHA, {"fecha": FECHA, "estado": "corriendo", "inicio": "2026-12-07T07:30:00-03:00"})
    e = cc.estado(FECHA, ahora=uy(7, 9, 0))
    assert e["estado"] == "fallo" and "reinició" in e["error"] and e["historial"] == "ok"


def test_una_cortada_por_un_reinicio_vuelve_a_correr_una_sola_vez(storage, monkeypatch):
    cortada = {"fecha": FECHA, "estado": "corriendo", "intento": 1}
    assert cc.que_toca(uy(7, 9, 0), cortada, en_curso=False) == (uy(7, 9, 0), 2)
    assert cc.que_toca(uy(7, 9, 0), cortada, en_curso=True) == (uy(7, 9, 0), 1)  # es la de este proceso
    assert cc.que_toca(uy(7, 9, 0), {**cortada, "intento": 2}, en_curso=False) == (uy(8, 7, 30), 3)
    assert cc.que_toca(uy(7, 9, 0), {"estado": "terminada"}, en_curso=False) == (uy(8, 7, 30), 1)

    # Con el loop andando, Valentina la ve «esperando» (y espera) en vez de «fallo».
    monkeypatch.setitem(cc._automatica, "activa", True)
    cc.guardar_estado(FECHA, cortada)
    e = cc.estado(FECHA, ahora=uy(7, 9, 0))
    assert e["estado"] == "esperando" and "vuelve a correr" in e["aviso"]
    cc.guardar_estado(FECHA, {**cortada, "intento": 2})
    assert cc.estado(FECHA, ahora=uy(7, 9, 0))["estado"] == "fallo"

    lanzadas, dormidas = [], []

    async def correr(fecha, por, intento=1):
        lanzadas.append((fecha, intento))

    async def dormir(s):
        dormidas.append(s)
    monkeypatch.setattr(cc, "correr", correr)
    cc.guardar_estado(FECHA, cortada)
    asyncio.run(cc._una_vuelta(uy(7, 9, 0), dormir))
    assert lanzadas == [(FECHA, 2)]  # la vuelve a correr, con el intento 2
    cc.guardar_estado(FECHA, {**cortada, "intento": 2})
    asyncio.run(cc._una_vuelta(uy(7, 9, 0), dormir))  # se cortó otra vez: no insiste
    assert lanzadas == [(FECHA, 2)] and cc.estado_guardado(FECHA)["estado"] == "fallo"
    asyncio.run(cc._una_vuelta(uy(7, 9, 0), dormir))  # y espera a mañana, mirando cada hora
    assert lanzadas == [(FECHA, 2)] and dormidas == [3600]


def test_el_script_de_la_corrida_va_en_la_imagen_del_servidor():
    assert cc.SCRIPT.is_file() and cc.SCRIPT.parent.name == "campanas"
    ignorado = (Path(__file__).resolve().parents[1] / ".dockerignore").read_text(encoding="utf-8")
    reglas = [x.strip() for x in ignorado.splitlines() if x.strip() and not x.strip().startswith("#")]
    assert not any(r.lstrip("/").startswith("scripts") for r in reglas), reglas
    requisitos = (Path(__file__).resolve().parents[1] / "requirements.txt").read_text(encoding="utf-8")
    for paquete in ("boto3", "requests", "beautifulsoup4", "lxml", "openpyxl", "Pillow"):
        assert paquete in requisitos, paquete


# ── Con la base de verdad: la cuenta de Valentina entra y ve lo suyo ──────────

@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_con_la_base_la_cuenta_con_el_permiso_ve_el_estado_y_otra_no(storage):
    from test_tablero_agencia_api import Cliente, _persona, correr

    async def prueba(d):
        valentina = Cliente(d.http, await _persona(d, "Valentina Campanas", permisos=(cc.PERMISO,)))
        otra = Cliente(d.http, await _persona(d, "Sin Campanas", permisos=("precios.search",)))
        assert (await valentina.get("/campanas/estado")).status_code == 200
        assert (await valentina.get("/campanas/lecturas")).status_code == 200
        assert (await otra.get("/campanas/estado")).status_code == 403
        assert (await otra.get("/campanas/lecturas")).status_code == 403
        assert (await Cliente(d.http, d.a1).get("/campanas/lecturas")).status_code in (403, 404)  # la agencia
    correr(prueba)
