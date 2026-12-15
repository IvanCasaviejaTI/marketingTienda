"""Los precios de la semana en la API (app/api/routes/precios_semana.py y
app/services/precios_semana.py): el permiso de la cuenta de Valentina (y la 0108 que se lo da), lo
que pide cada ruta, que solo acepta una fecha, el horario (los lunes a las 4), la corrida en un
proceso aparte con candado y tope, y que nunca corre junto con la de las campañas.
Sin base ni red: el usuario va por dependency_overrides y el Storage es una carpeta."""
import asyncio
import importlib.util
import os
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES, SOLO_A_MANO
from app.services import campanas_competencia as cc
from app.services import precios_semana as ps


@pytest.fixture(autouse=True)
def _horario_de_las_pruebas(monkeypatch):
    """Las pruebas del horario usan las 4 y 3 horas (más fácil de leer «antes de hora»);
    el default de producción es otro (las 0 y 6 horas), y lo mira su propia prueba."""
    from app.core.config import settings
    monkeypatch.setattr(settings, "PRECIOS_SEMANA_HORA", 4)
    monkeypatch.setattr(settings, "PRECIOS_SEMANA_TOPE_MIN", 180)

UY = ZoneInfo("America/Montevideo")
FECHA = "2026-12-14"  # un lunes
URL = os.environ.get("TEST_DATABASE_URL")


def uy(dia, hora, minuto=0):
    return datetime(2026, 12, dia, hora, minuto, tzinfo=UY)


# ── El permiso ────────────────────────────────────────────────────────────────

def test_el_permiso_existe_y_no_viene_con_ningun_rol_salvo_superadmin():
    assert ps.PERMISO in ALL_PERMISSIONS and ps.PERMISO in SOLO_A_MANO
    for rol in DEFAULT_ROLES:
        assert (ps.PERMISO in rol["permissions"]) == (rol["name"] == "Superadmin"), rol["name"]


def _migracion():
    ruta = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0108_permiso_precios_semana.py"
    spec = importlib.util.spec_from_file_location("m0108", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_la_0108_se_lo_da_solo_a_la_cuenta_de_valentina():
    m = _migracion()
    assert m.revision == "0108" and m.down_revision == "0107" and m.PERMISO == ps.PERMISO
    valentina = ["clientes_vip.view", "clientes_vip.cargar", "campanas_competencia.leer"]
    assert m.con_el_permiso(valentina, clave_fija=True) == valentina + [ps.PERMISO]
    assert m.con_el_permiso(valentina + [ps.PERMISO], clave_fija=True) == valentina + [ps.PERMISO]  # no se repite
    assert m.con_el_permiso(valentina, clave_fija=False) == valentina  # quien carga VIP pero no es la cuenta de agente
    assert m.con_el_permiso(["calendario.view"], clave_fija=True) == ["calendario.view"]  # otra cuenta de agente
    assert m.con_el_permiso(valentina, clave_fija=True, externo=True) == valentina
    assert m.con_el_permiso(None, clave_fija=True) == []


def test_la_0108_es_la_que_sigue_y_no_hay_otra_con_su_numero():
    # Sigue a la 0107; las que vengan después (la 0109, la cantidad del surtido) no la mueven.
    versiones = Path(__file__).resolve().parents[1] / "migrations" / "versions"
    numeros = sorted(p.name[:4] for p in versiones.glob("0*.py"))
    assert numeros.count("0108") == 1 and numeros[numeros.index("0108") - 1] == "0107"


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
                if "/precios-semana/" in r.path:
                    for metodo in r.methods:
                        tabla[(metodo, r.path.split("/api/v1", 1)[-1])] = (_permisos_de(r.dependant), r)
            elif getattr(r, "original_router", None) is not None:
                recorrer(r.original_router.routes)
            elif getattr(r, "routes", None):
                recorrer(r.routes)
    recorrer(app.routes)
    return tabla


def test_cada_ruta_pide_el_permiso_de_valentina_menos_correr_y_el_estado(rutas):
    assert sorted(rutas) == sorted([("GET", "/precios-semana/estado"), ("POST", "/precios-semana/correr"),
                                    ("GET", "/precios-semana/resumen"), ("GET", "/precios-semana/veredicto"),
                                    ("GET", "/precios-semana/links"), ("GET", "/precios-semana/archivos"),
                                    ("GET", "/precios-semana/liviano")])
    for (metodo, ruta), (permisos, _) in rutas.items():
        if ruta.endswith("/correr"):
            assert permisos == {"platform.admin"}
        elif ruta.endswith("/estado"):
            assert permisos == {ps.PERMISO, "platform.admin"}
        else:
            assert permisos == {ps.PERMISO}, (metodo, ruta)


def test_ninguna_ruta_recibe_direcciones_ni_rutas_de_archivo(rutas):
    """Solo lectura y solo una fecha: nada de nombres de archivo, direcciones ni cuerpos."""
    for (metodo, ruta), (_, r) in rutas.items():
        assert "{" not in ruta, ruta  # nada en la ruta
        parametros = [p.name for p in r.dependant.query_params]
        assert parametros in ([], ["fecha"]), (ruta, parametros)
        assert not r.dependant.body_params, ruta
        assert metodo == "GET" or ruta.endswith("/correr")


# ── La API, con el Storage en una carpeta ─────────────────────────────────────

@pytest.fixture
def storage(monkeypatch, tmp_path):
    alm = ps.almacen_modulo()
    a = alm.AlmacenLocal(tmp_path)
    monkeypatch.setattr(ps, "almacen", lambda: a)
    monkeypatch.setattr(ps, "hoy_uy", lambda ahora=None: FECHA)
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


def test_sin_el_permiso_no_se_ve_nada(storage):
    async def prueba(app):
        async with _cliente(app, ["calendario.view", "precios.search", cc.PERMISO]) as c:
            for que in ("estado", "resumen", "veredicto", "links", "archivos", "liviano"):
                assert (await c.get(f"/precios-semana/{que}?fecha={FECHA}")).status_code == 403, que
            assert (await c.post("/precios-semana/correr")).status_code == 403
    _correr_api(prueba)


def test_valentina_baja_el_resumen_el_veredicto_los_links_el_bloque_y_el_liviano(storage):
    alm = ps.almacen_modulo()

    async def prueba(app):
        async with _cliente(app, [ps.PERMISO]) as c:
            for que in ("resumen", "veredicto", "links", "archivos", "liviano"):
                assert (await c.get(f"/precios-semana/{que}?fecha={FECHA}")).status_code == 404, que
            assert (await c.get("/precios-semana/estado")).json()["estado"] == "sin corrida"
            storage.guardar_json(alm.clave(FECHA, "resumen"), {"total_productos": 3})
            storage.guardar_json(alm.clave(FECHA, "veredicto"), {"codigo": 0, "cadenas": []})
            storage.guardar_json(alm.clave(FECHA, "links"), {"archivos": [{"url": "https://firmado"}]})
            storage.guardar(alm.clave(FECHA, "archivos"), "### 📥 Los archivos\n".encode("utf-8"))
            storage.guardar(alm.clave(FECHA, "liviano"), b"PK\x03\x04liviano")
            storage.guardar_json(alm.clave(FECHA, "estado"), {"fecha": FECHA, "estado": "terminada"})
            assert (await c.get("/precios-semana/resumen")).json() == {"total_productos": 3}  # hoy, por defecto
            assert (await c.get(f"/precios-semana/veredicto?fecha={FECHA}")).json()["codigo"] == 0
            assert (await c.get(f"/precios-semana/links?fecha={FECHA}")).json()["archivos"][0]["url"] == "https://firmado"
            assert (await c.get(f"/precios-semana/archivos?fecha={FECHA}")).text.startswith("### 📥 Los archivos")
            x = await c.get(f"/precios-semana/liviano?fecha={FECHA}")
            assert x.status_code == 200 and x.content.startswith(b"PK")
            assert "Precios competencia 2026-12-14 (resumen).xlsx" in x.headers["content-disposition"]
            e = (await c.get(f"/precios-semana/estado?fecha={FECHA}")).json()
            assert e["estado"] == "terminada" and e["storage"] == "sin storage"
            # Solo fechas: nada de rutas armadas desde afuera.
            assert (await c.get("/precios-semana/resumen?fecha=../../etc")).status_code == 422
            assert (await c.get("/precios-semana/resumen?fecha=2026-13-40")).status_code == 400
    _correr_api(prueba)


def test_correr_ahora_es_de_un_admin_y_una_por_vez(storage, monkeypatch):
    lanzadas = []
    monkeypatch.setattr(ps, "iniciar", lambda fecha, por: lanzadas.append((fecha, por)))

    async def prueba(app):
        async with _cliente(app, ["platform.admin"], email="admin@prueba.test") as c:
            r = await c.post("/precios-semana/correr")
            assert r.status_code == 202 and r.json() == {"fecha": FECHA, "estado": "corriendo"}
            assert lanzadas == [(FECHA, "a pedido de admin@prueba.test")]
            assert (await c.get("/precios-semana/estado")).status_code == 200  # el admin ve el estado
            assert (await c.get(f"/precios-semana/resumen?fecha={FECHA}")).status_code == 403  # pero no los datos

            def ocupado(fecha, por):
                raise ps.YaHayUnaCorrida("la de las campañas de la competencia")
            monkeypatch.setattr(ps, "iniciar", ocupado)
            r = await c.post("/precios-semana/correr")
            assert r.status_code == 409 and "campañas" in r.json()["detail"]
    _correr_api(prueba)


# ── El horario ────────────────────────────────────────────────────────────────

def test_los_lunes_a_las_4_y_si_no_corrio_apenas_se_pueda_ese_lunes():
    assert ps.cuando_correr(uy(14, 3, 0), hecho_hoy=False) == uy(14, 4, 0)  # lunes antes de hora
    assert ps.cuando_correr(uy(14, 6, 0), hecho_hoy=False) == uy(14, 6, 0)  # el servidor no estaba: ya
    assert ps.cuando_correr(uy(14, 6, 0), hecho_hoy=True) == uy(21, 4, 0)  # hecha: el lunes que viene
    assert ps.cuando_correr(uy(15, 9, 0), hecho_hoy=False) == uy(21, 4, 0)  # martes: no se recupera
    assert ps.cuando_correr(uy(20, 23, 0), hecho_hoy=False) == uy(21, 4, 0)  # domingo
    assert ps.hoy_uy(datetime(2026, 12, 14, 2, 30, tzinfo=ZoneInfo("UTC"))) == "2026-12-13"  # 23:30 del domingo en Uruguay


def test_la_hora_y_el_tope_se_cambian_desde_render_sin_tocar_el_codigo(monkeypatch):
    from app.core.config import settings

    from app.core.config import Settings
    defaults = Settings.model_fields
    # A las 0 y 6 horas (08/12/2026): con 0,1 CPU, a las 4 y 3 horas podía no llegar al mail de las 7.
    assert (defaults["PRECIOS_SEMANA_HORA"].default, defaults["PRECIOS_SEMANA_TOPE_MIN"].default) == (0, 360)
    monkeypatch.setattr(settings, "PRECIOS_SEMANA_HORA", 1)
    monkeypatch.setattr(settings, "PRECIOS_SEMANA_TOPE_MIN", 360)
    assert ps.cuando_correr(uy(14, 0, 30), hecho_hoy=False) == uy(14, 1, 0)
    assert ps.tope_s() == 360 * 60

    pedidos = []

    async def lanzar(*args, **kw):
        pedidos.append((args, kw))
        return SimpleNamespace(pid=None)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", lanzar)

    async def lanzado():
        _, salida = await ps._proceso(FECHA, 2, 360)
        salida.close()
    asyncio.run(lanzado())
    args, kw = pedidos[0]
    # El script se ordena para terminar 10 minutos antes (para guardar), y en su propio grupo de procesos.
    assert list(args[1:]) == [str(ps.SCRIPT), "--fecha", FECHA, "--intento", "2", "--tope-min", "350"]
    assert kw["start_new_session"] == (os.name == "posix")


# ── La corrida en un proceso aparte ───────────────────────────────────────────

class _Proceso:
    def __init__(self, codigo=0, demora=0.0):
        self.codigo, self.demora, self.matado, self.pid = codigo, demora, False, None

    async def wait(self):
        if self.matado:
            return -9
        await asyncio.sleep(self.demora)
        return self.codigo

    def kill(self):
        self.matado = True


def _con_proceso(monkeypatch, proceso, al_terminar=None):
    async def falso(fecha, intento=1, tope_min=180):
        if al_terminar:
            al_terminar(fecha)
        return proceso, open(os.devnull, "wb")
    monkeypatch.setattr(ps, "_proceso", falso)


def test_la_corrida_que_termina_bien_devuelve_su_estado(storage, monkeypatch):
    _con_proceso(monkeypatch, _Proceso(0), lambda f: ps.guardar_estado(f, {"fecha": f, "estado": "terminada",
                                                                           "total_productos": 420000}))
    r = asyncio.run(ps.correr(FECHA, "prueba"))
    assert r["estado"] == "terminada" and r["total_productos"] == 420000 and ps.corriendo() is None


def test_si_el_proceso_falla_o_se_pasa_del_tope_queda_fallo(storage, monkeypatch):
    _con_proceso(monkeypatch, _Proceso(1), lambda f: ps.guardar_estado(f, {"fecha": f, "estado": "corriendo"}))
    r = asyncio.run(ps.correr(FECHA, "prueba"))
    assert r["estado"] == "fallo" and "código 1" in r["error"]
    assert ps.estado_guardado(FECHA)["estado"] == "fallo"

    lento = _Proceso(0, demora=5)
    _con_proceso(monkeypatch, lento)
    r = asyncio.run(ps.correr_proceso(FECHA, tope=0.05))
    assert lento.matado and r["estado"] == "fallo" and "tope" in r["error"]


def test_una_por_vez_y_nunca_junto_con_la_de_las_campanas(storage, monkeypatch):
    _con_proceso(monkeypatch, _Proceso(0, demora=0.2),
                 lambda f: ps.guardar_estado(f, {"fecha": f, "estado": "terminada"}))

    async def dos():
        primera = asyncio.create_task(ps.correr(FECHA, "una"))
        await asyncio.sleep(0.05)
        assert ps.corriendo()["fecha"] == FECHA
        assert ps.estado(FECHA)["estado"] == "corriendo"
        with pytest.raises(ps.YaHayUnaCorrida):
            await ps.correr(FECHA, "otra")
        with pytest.raises(ps.YaHayUnaCorrida):
            ps.iniciar(FECHA, "otra")
        # Mientras corren los precios, las campañas no arrancan (ni a pedido ni solas).
        with pytest.raises(cc.YaHayUnaCorrida):
            cc.iniciar("2026-12-14", "un admin")
        return await primera
    assert asyncio.run(dos())["estado"] == "terminada"

    # Y al revés: si están corriendo las campañas, los precios esperan.
    storage.borrar(ps.almacen_modulo().clave(FECHA, "estado"))  # la de este lunes todavía no corrió
    monkeypatch.setitem(cc._en_curso, "fecha", "2026-12-14")
    with pytest.raises(ps.YaHayUnaCorrida, match="campañas"):
        ps.iniciar(FECHA, "un admin")
    lanzadas, dormidas = [], []

    async def correr(fecha, por, intento=1):
        lanzadas.append(fecha)

    async def dormir(s):
        dormidas.append(s)
    monkeypatch.setattr(ps, "correr", correr)
    asyncio.run(ps._una_vuelta(uy(14, 4, 0), dormir))
    assert lanzadas == [] and dormidas == [ps.ESPERA_OTRA_S]
    cc._en_curso.clear()
    asyncio.run(ps._una_vuelta(uy(14, 4, 0), dormir))
    assert lanzadas == [FECHA]


def test_la_de_las_campanas_espera_si_corren_los_precios(monkeypatch, tmp_path):
    alm, _, _ = cc.modulos()
    a = alm.AlmacenLocal(tmp_path, hay_historial=True)
    monkeypatch.setattr(cc, "almacen", lambda: a)
    monkeypatch.setitem(ps._en_curso, "fecha", FECHA)
    lanzadas, dormidas = [], []

    async def correr(fecha, por, intento=1):
        lanzadas.append(fecha)

    async def dormir(s):
        dormidas.append(s)
    monkeypatch.setattr(cc, "correr", correr)
    asyncio.run(cc._una_vuelta(uy(14, 7, 30), dormir))
    assert lanzadas == [] and dormidas == [300]
    ps._en_curso.clear()
    asyncio.run(cc._una_vuelta(uy(14, 7, 30), dormir))
    assert lanzadas == ["2026-12-14"]


def test_una_que_quedo_corriendo_de_un_reinicio_se_ve_como_fallo(storage):
    # Sin el loop de los lunes en este proceso (el entorno de pruebas), nadie la vuelve a correr.
    ps.guardar_estado(FECHA, {"fecha": FECHA, "estado": "corriendo", "inicio": "2026-12-14T04:00:00-03:00"})
    e = ps.estado(FECHA, ahora=uy(14, 6, 0))
    assert e["estado"] == "fallo" and "reinició" in e["error"]


def test_una_cortada_por_un_reinicio_vuelve_a_correr_una_sola_vez(storage, monkeypatch):
    cortada = {"fecha": FECHA, "estado": "corriendo", "intento": 1}
    assert ps.que_toca(uy(14, 6, 0), cortada, en_curso=False) == (uy(14, 6, 0), 2)
    assert ps.que_toca(uy(14, 6, 0), cortada, en_curso=True) == (uy(14, 6, 0), 1)  # es la de este proceso
    assert ps.que_toca(uy(14, 6, 0), {**cortada, "intento": 2}, en_curso=False) == (uy(21, 4, 0), 3)
    assert ps.que_toca(uy(14, 6, 0), {"estado": "terminada"}, en_curso=False) == (uy(21, 4, 0), 1)

    # Con el loop andando, Valentina la ve «esperando» (y espera) en vez de «fallo».
    monkeypatch.setitem(ps._automatica, "activa", True)
    ps.guardar_estado(FECHA, cortada)
    e = ps.estado(FECHA, ahora=uy(14, 6, 0))
    assert e["estado"] == "esperando" and "vuelve a correr" in e["aviso"]
    ps.guardar_estado(FECHA, {**cortada, "intento": 2})
    assert ps.estado(FECHA, ahora=uy(14, 6, 0))["estado"] == "fallo"

    lanzadas, dormidas = [], []

    async def correr(fecha, por, intento=1):
        lanzadas.append((fecha, intento))

    async def dormir(s):
        dormidas.append(s)
    monkeypatch.setattr(ps, "correr", correr)
    ps.guardar_estado(FECHA, cortada)
    asyncio.run(ps._una_vuelta(uy(14, 6, 0), dormir))
    assert lanzadas == [(FECHA, 2)]  # la vuelve a correr, con el intento 2
    ps.guardar_estado(FECHA, {**cortada, "intento": 2})
    asyncio.run(ps._una_vuelta(uy(14, 6, 0), dormir))  # se cortó otra vez: no insiste
    assert lanzadas == [(FECHA, 2)] and ps.estado_guardado(FECHA)["estado"] == "fallo"
    asyncio.run(ps._una_vuelta(uy(14, 6, 0), dormir))  # y espera al lunes que viene, mirando cada hora
    assert lanzadas == [(FECHA, 2)] and dormidas == [3600]


def test_fuera_de_su_turno_no_arranca_sola_ni_despues_de_un_reinicio(storage, monkeypatch):
    """15/12/2026: el deploy de las 22:48 del lunes reinició el servidor y a las 22:50 la de los
    precios volvió a arrancar, cuando Valentina ya había mandado los precios a las 7. Sola arranca
    solo dentro de su turno: de la hora hasta que se cumple el tope (acá, de 4 a 7)."""
    assert ps.cuando_correr(uy(14, 6, 59), hecho_hoy=False) == uy(14, 6, 59)
    assert ps.cuando_correr(uy(14, 7, 0), hecho_hoy=False) == uy(21, 4, 0)
    assert ps.cuando_correr(uy(14, 22, 50), hecho_hoy=False) == uy(21, 4, 0)
    cortada = {"fecha": FECHA, "estado": "corriendo", "intento": 1}
    assert ps.que_toca(uy(14, 22, 50), cortada, en_curso=False) == (uy(21, 4, 0), 2)

    # Valentina la ve como lo que es: cortada (y sin corrida si no hubo ninguna), no «esperando».
    monkeypatch.setitem(ps._automatica, "activa", True)
    ps.guardar_estado(FECHA, cortada)
    e = ps.estado(FECHA, ahora=uy(14, 22, 50))
    assert e["estado"] == "fallo" and "reinició" in e["error"]
    storage.borrar(ps.almacen_modulo().clave(FECHA, "estado"))
    assert ps.estado(FECHA, ahora=uy(14, 22, 50))["estado"] == "sin corrida"

    lanzadas, dormidas = [], []

    async def correr(fecha, por, intento=1):
        lanzadas.append((fecha, intento))

    async def dormir(s):
        dormidas.append(s)
    monkeypatch.setattr(ps, "correr", correr)
    for guardado in (None, cortada):
        if guardado:
            ps.guardar_estado(FECHA, guardado)
        asyncio.run(ps._una_vuelta(uy(14, 22, 50), dormir))
    assert lanzadas == [] and dormidas == [3600, 3600]

    # Con el horario de producción (a las 0, tope de 6 horas): de 0 a 6.
    from app.core.config import settings
    monkeypatch.setattr(settings, "PRECIOS_SEMANA_HORA", 0)
    monkeypatch.setattr(settings, "PRECIOS_SEMANA_TOPE_MIN", 360)
    assert ps.cuando_correr(uy(14, 5, 59), hecho_hoy=False) == uy(14, 5, 59)
    assert ps.cuando_correr(uy(14, 6, 0), hecho_hoy=False) == uy(21, 0, 0)


class _Script(_Proceso):
    """Como el script: anota «corriendo» (con su inicio) al arrancar y «terminada» al terminar."""

    def __init__(self, demora=0.0):
        super().__init__(0, demora)
        self.inicio = None

    def arrancar(self, fecha):
        self.inicio = datetime.now(UY).isoformat(timespec="seconds")
        ps.guardar_estado(fecha, {"fecha": fecha, "estado": "corriendo", "intento": 1, "inicio": self.inicio})

    async def wait(self):
        codigo = await super().wait()
        if not self.matado:
            ps.guardar_estado(FECHA, {"fecha": FECHA, "estado": "terminada", "inicio": self.inicio,
                                      "total_productos": 7, "resultados": {}})
        return codigo


def test_valentina_figura_trabajando_recien_cuando_el_script_anoto_que_arranco(storage, monkeypatch):
    from app.services import escuadron

    oficina = []

    async def contar(agente, **datos):
        oficina.append((agente, datos["estado"], ps.corriendo_de_verdad()))
    monkeypatch.setattr(escuadron, "contar_desde_el_servidor", contar)
    monkeypatch.setattr(ps, "MIRAR_ARRANQUE_S", 0.01)
    script = _Script(demora=0.2)
    _con_proceso(monkeypatch, script, script.arrancar)
    r = asyncio.run(ps.correr(FECHA, "la corrida de los lunes"))
    assert r["estado"] == "terminada" and r["total_productos"] == 7
    assert [(a, e) for a, e, _ in oficina] == [("valentina", "trabajando"), ("valentina", "descansando")]
    assert oficina[0][2]  # cuando la cuenta trabajando, ya arrancó de verdad
    assert ps.corriendo() is None and not ps.corriendo_de_verdad()


def test_si_no_anota_que_arranco_se_corta_y_valentina_no_figura_trabajando(storage, monkeypatch):
    """15/12/2026: una quedó abierta sin escribir nada en el Storage, con Valentina «trabajando»
    hasta el tope de 6 horas. Ahora, si en ARRANQUE_S no anotó que arrancó, se corta."""
    from app.services import escuadron

    oficina = []

    async def contar(agente, **datos):
        oficina.append(datos)
    monkeypatch.setattr(escuadron, "contar_desde_el_servidor", contar)
    assert ps.ARRANQUE_S == 300
    trabado = _Proceso(0, demora=5)  # no anota nada
    _con_proceso(monkeypatch, trabado)
    arranco = []

    async def al_arrancar():
        arranco.append(True)
    r = asyncio.run(ps.correr_proceso(FECHA, tope=60, al_arrancar=al_arrancar, plazo_arranque=0.05))
    assert trabado.matado and arranco == []
    assert r["estado"] == "fallo" and "no arrancó" in r["error"] and "Storage" in r["error"]
    assert ps.estado_guardado(FECHA)["estado"] == "fallo"

    # Por la corrida entera: la oficina solo recibe el cartel del final, nunca «trabajando».
    otro = _Proceso(0, demora=5)
    _con_proceso(monkeypatch, otro)
    monkeypatch.setattr(ps, "ARRANQUE_S", 0.05)
    r = asyncio.run(ps.correr(FECHA, "la corrida de los lunes"))
    assert otro.matado and r["estado"] == "fallo"
    assert [d["estado"] for d in oficina] == ["descansando"] and "no arrancó" in oficina[0]["alerta"]

    # Una vieja de antes de esta corrida no cuenta como arrancada.
    desde = datetime(2026, 12, 14, 22, 50, tzinfo=UY)
    assert not ps.ya_arranco({"estado": "corriendo", "inicio": "2026-12-14T00:32:05-03:00"}, desde)
    assert ps.ya_arranco({"estado": "corriendo", "inicio": "2026-12-14T22:50:00-03:00"}, desde)
    assert not ps.ya_arranco({"estado": "fallo"}, desde) and not ps.ya_arranco({"inicio": "ayer"}, desde)


def test_el_estado_dice_quien_la_lanzo_sin_el_mail_del_admin():
    assert ps.lanzada_por("a pedido de admin@prueba.test") == "a pedido de un admin"
    assert ps.lanzada_por("la corrida de los lunes") == "sola (la de los lunes)"
    assert ps.lanzada_por("otra vez: la anterior se cortó") == "sola (la de los lunes)"


def test_el_script_de_la_corrida_va_en_la_imagen_del_servidor():
    assert ps.SCRIPT.is_file() and ps.SCRIPT.parent.name == "scripts"
    ignorado = (Path(__file__).resolve().parents[1] / ".dockerignore").read_text(encoding="utf-8")
    reglas = [x.strip() for x in ignorado.splitlines() if x.strip() and not x.strip().startswith("#")]
    assert not any(r.lstrip("/").startswith("scripts") for r in reglas), reglas
    requisitos = (Path(__file__).resolve().parents[1] / "requirements.txt").read_text(encoding="utf-8")
    for paquete in ("boto3", "requests", "openpyxl", "XlsxWriter"):
        assert paquete in requisitos, paquete


def test_en_el_entorno_de_pruebas_no_corre_sola():
    texto = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert "settings.PRECIOS_SEMANA_AUTO and not settings.ENTORNO_DE_PRUEBAS" in texto
    from app.core.config import Settings
    assert Settings.model_fields["PRECIOS_SEMANA_AUTO"].default is True


# ── Con la base de verdad: la cuenta de Valentina entra y ve lo suyo ──────────

@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_con_la_base_la_cuenta_con_el_permiso_ve_el_estado_y_otra_no(storage):
    from test_tablero_agencia_api import Cliente, _persona, correr

    async def prueba(d):
        valentina = Cliente(d.http, await _persona(d, "Valentina Precios", permisos=(ps.PERMISO,)))
        otra = Cliente(d.http, await _persona(d, "Sin Precios", permisos=("precios.search",)))
        assert (await valentina.get("/precios-semana/estado")).status_code == 200
        assert (await valentina.get("/precios-semana/resumen")).status_code == 404  # puede, pero no hay
        assert (await otra.get("/precios-semana/estado")).status_code == 403
        assert (await otra.get("/precios-semana/resumen")).status_code == 403
        assert (await Cliente(d.http, d.a1).get("/precios-semana/resumen")).status_code in (403, 404)  # la agencia
    correr(prueba)
