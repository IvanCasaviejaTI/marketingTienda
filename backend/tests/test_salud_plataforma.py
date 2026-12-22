"""La salud de la plataforma (0129): qué anda y qué no, función por función (22/12/2026).

Se fija:
- lo puro: cómo cambia una función con cada resultado (desde cuándo, fallas seguidas, historial, qué cambió; un «no se
  pudo probar» no borra un «no anda»), cuándo está vencida según cada cuánto se prueba, cuál es su resultado actual
  (producción o la copia), cuándo no corrió la prueba de la mañana y qué capturas sobran;
- que una captura se vuelve a guardar como JPEG chico y que lo que no es una imagen no entra;
- contra Postgres (TEST_DATABASE_URL): quién ve y quién anota (lo de producción, solo la cuenta de pruebas), el 422
  de una clave que no está en el mapa, las
  transiciones de una corrida a otra (nueva falla, sigue, volvió), las cuentas de la corrida, el gasto de IA de
  ai_usage_logs, la captura (en una carpeta, sin el Storage), que solo la ve quien entra a la oficina y que se borra
  cuando la función vuelve a andar (y lo de más de 30 días, al terminar una corrida).
"""
import asyncio
import base64
import io
import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.services import salud_plataforma as S

URL = os.environ.get("TEST_DATABASE_URL")
API = "/api/v1"
UTC = timezone.utc


def _r(estado, cuando, clave="rrss.validar-planilla", ms=1000, error=None):
    return S.Resultado(clave=clave, estado=estado, probado_at=cuando, ms=ms, error=error)


# --------------------------------------------------------------------------- lo puro

def test_una_funcion_que_empieza_a_fallar_sigue_y_vuelve():
    t0 = datetime(2026, 12, 22, 9, 40, tzinfo=UTC)
    fila, cambio = S.aplicar(None, _r("anda", t0))
    assert cambio is None and fila["desde_at"] == t0 and fila["fallas_seguidas"] == 0
    assert fila["ultima_vez_anduvo_at"] == t0

    t1 = t0 + timedelta(days=1)
    fila, cambio = S.aplicar(fila, _r("no_anda", t1, error="502 al validar"))
    assert cambio == "nueva_falla" and fila["desde_at"] == t1 and fila["fallas_seguidas"] == 1
    assert fila["ultima_vez_anduvo_at"] == t0 and fila["error"] == "502 al validar"

    t2 = t1 + timedelta(days=1)
    fila, cambio = S.aplicar(fila, _r("no_anda", t2))
    assert cambio == "sigue" and fila["desde_at"] == t1 and fila["fallas_seguidas"] == 2

    t3 = t2 + timedelta(days=1)
    fila, cambio = S.aplicar(fila, _r("anda", t3))
    assert cambio == "volvio" and fila["desde_at"] == t3 and fila["fallas_seguidas"] == 0
    assert [h["estado"] for h in fila["historial"]] == ["anda", "no_anda", "no_anda", "anda"]


def test_no_se_pudo_nunca_cuenta_como_que_anda_ni_como_falla():
    t0 = datetime(2026, 12, 22, 9, 40, tzinfo=UTC)
    fila, _ = S.aplicar(None, _r("anda", t0))
    fila, cambio = S.aplicar(fila, _r("no_se_pudo", t0 + timedelta(hours=1), error="sin navegador"))
    assert cambio is None and fila["estado"] == "no_se_pudo" and fila["fallas_seguidas"] == 0
    # Después de un «no se pudo» que venía de «anda», fallar es una falla nueva (se avisa).
    _, cambio = S.aplicar(fila, _r("no_anda", t0 + timedelta(hours=2)))
    assert cambio == "nueva_falla"


def test_no_se_pudo_probar_no_borra_un_no_anda():
    """RRSS no andaba ayer y hoy la prueba no pudo correr (Render reiniciando): sigue en rojo, desde ayer, con sus
    fallas seguidas y un aviso de que hoy no se pudo volver a probar. No desaparece de «Lo que no anda»."""
    t0 = datetime(2026, 12, 21, 9, 40, tzinfo=UTC)
    fila, _ = S.aplicar(None, _r("no_anda", t0, error="502 al validar"))
    fila, cambio = S.aplicar(fila, _r("no_se_pudo", t0 + timedelta(days=1), error="sin navegador en la nube"))
    assert cambio is None and fila["estado"] == "no_anda" and fila["desde_at"] == t0 and fila["fallas_seguidas"] == 1
    assert fila["error"] == "502 al validar" and fila["probado_at"] == t0
    assert "no se pudo volver a probar" in fila["avisos"][0] and "sin navegador" in fila["avisos"][0]
    assert [h["estado"] for h in fila["historial"]] == ["no_anda", "no_se_pudo"]
    # Al otro día vuelve a fallar: sigue (no es una falla nueva) y suma.
    fila, cambio = S.aplicar(fila, _r("no_anda", t0 + timedelta(days=2)))
    assert cambio == "sigue" and fila["fallas_seguidas"] == 2 and fila["desde_at"] == t0


def test_el_historial_guarda_los_ultimos_20_y_recorta_lo_largo():
    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    fila = None
    for i in range(25):
        fila, _ = S.aplicar(fila, _r("anda", t0 + timedelta(hours=i), ms=i))
    assert len(fila["historial"]) == 20 and fila["historial"][-1]["ms"] == 24
    fila, _ = S.aplicar(fila, S.Resultado("x.y", "no_anda", t0, error="e" * 5000, avisos=["lento"] * 30))
    assert len(fila["error"]) == S.ERROR_MAX and fila["error"].endswith("…")
    assert len(fila["avisos"]) == S.AVISOS_MAX


def test_vencida_segun_cada_cuanto_se_prueba():
    lunes = datetime(2026, 12, 21, 12, tzinfo=UTC)  # lunes 21/12, 9 de Montevideo
    # Lo que la prueba de la mañana prueba todos los días: más de un día hábil.
    assert not S.vencida("alta", lunes - timedelta(days=3), lunes, "diaria")  # el viernes: un día hábil
    assert S.vencida("alta", lunes - timedelta(days=4), lunes, "diaria")      # el jueves: dos días hábiles
    assert S.vencida("baja", lunes - timedelta(days=4), lunes, "diaria")
    # Lo que se prueba una vez por semana (la IA del día, la noche de su área): más de 8 días (14 si se usa poco).
    assert not S.vencida("alta", lunes - timedelta(days=6), lunes, "semanal")
    assert S.vencida("media", lunes - timedelta(days=9), lunes, "semanal")
    assert not S.vencida("baja", lunes - timedelta(days=13), lunes, "semanal")
    assert S.vencida("baja", None, lunes, "semanal")


def test_cada_cuanto_se_prueba_cada_funcion():
    assert S.frecuencia({"humo": ["rrss-planilla"], "ia_rotacion": None}) == "diaria"
    assert S.frecuencia({"humo": ["ia-martes"], "ia_rotacion": "martes"}) == "semanal"
    assert S.frecuencia({"humo": [], "ia_rotacion": None}) == "semanal"
    funciones = S.funciones()
    assert S.frecuencia(funciones["precios.solo-este"]) == "diaria"
    assert S.frecuencia(funciones["tablero.mover"]) == "semanal"


def _res(estado, probado_at="2026-12-22T09:40:00+00:00", vencida=False):
    return {"estado": estado, "probado_at": probado_at, "vencida": vencida}


def test_el_resultado_actual_junta_produccion_y_la_copia():
    # Producción manda si no anda, o si anda y está al día.
    assert S.actual(_res("no_anda"), _res("anda", "2026-12-23T03:00:00+00:00")) == (_res("no_anda"), "produccion")
    assert S.actual(_res("anda"), _res("no_anda", "2026-12-23T03:00:00+00:00"))[1] == "produccion"
    # Lo que solo se prueba en la copia cuenta (antes quedaba «sin probar» para siempre).
    assert S.actual(None, _res("anda")) == (_res("anda"), "copia")
    # Gris «a propósito» en producción y probado en la copia: la copia dice más.
    assert S.actual(_res("no_se_pudo"), _res("anda", "2026-12-22T03:00:00+00:00"))[1] == "copia"
    # Una verde vieja de producción y una al día de la copia: la de la copia.
    assert S.actual(_res("anda", vencida=True), _res("anda", "2026-12-20T03:00:00+00:00"))[1] == "copia"
    assert S.actual(None, None) == (None, None)
    assert S.mostrado(None) == "nunca" and S.mostrado(_res("anda", vencida=True)) == "vencida"
    assert S.mostrado(_res("no_anda", vencida=True)) == "no_anda"


def test_cuando_falta_la_prueba_de_la_manana():
    martes_8 = datetime(2026, 12, 22, 11, 0, tzinfo=UTC)   # 8:00 de Montevideo
    assert S.falta_la_de_la_manana(None, martes_8)
    assert not S.falta_la_de_la_manana(martes_8 - timedelta(hours=1, minutes=20), martes_8)
    assert S.falta_la_de_la_manana(martes_8 - timedelta(hours=27), martes_8)
    # Antes de las 7:30 todavía no, y el fin de semana no hay.
    assert not S.falta_la_de_la_manana(None, datetime(2026, 12, 22, 10, 0, tzinfo=UTC))
    assert not S.falta_la_de_la_manana(None, datetime(2026, 12, 26, 15, 0, tzinfo=UTC))


def test_dias_habiles():
    viernes, lunes = datetime(2026, 12, 18).date(), datetime(2026, 12, 21).date()
    assert S.dias_habiles_entre(viernes, lunes) == 1
    assert S.dias_habiles_entre(lunes, lunes) == 0


def test_que_capturas_sobran():
    ahora = datetime(2026, 12, 22, tzinfo=UTC)
    claves = [f"produccion/rrss.excel/2026122{d}T094000.jpg" for d in range(1, 6)] + [
        "produccion/rrss.excel/20261101T094000.jpg"]
    sobran = S.evidencias_a_borrar(claves, ahora)
    assert "produccion/rrss.excel/20261101T094000.jpg" in sobran
    assert len([c for c in claves if c not in sobran]) == 3


def _jpeg(color="red", tam=(64, 48)) -> str:
    from PIL import Image

    salida = io.BytesIO()
    Image.new("RGB", tam, color).save(salida, format="PNG")
    return base64.b64encode(salida.getvalue()).decode()


def test_la_captura_se_vuelve_a_guardar_como_jpeg_y_lo_que_no_es_imagen_no_entra():
    datos = S.preparar_evidencia(_jpeg())
    assert datos[:3] == b"\xff\xd8\xff"
    for malo in ("no-es-base64!!", base64.b64encode(b"<html>hola</html>").decode(),
                 base64.b64encode(b"\x00" * (S.EVIDENCIA_MAX_BYTES + 1)).decode()):
        with pytest.raises(S.EvidenciaInvalida):
            S.preparar_evidencia(malo)


def test_peor_estado_de_un_area():
    assert S.peor(["anda", "no_se_pudo", "anda"]) == "no_se_pudo"
    assert S.peor(["anda", "no_anda", "nunca"]) == "no_anda"
    assert S.peor(["anda", "vencida"]) == "vencida"
    assert S.peor(["vencida", "nunca"]) == "nunca"
    assert S.peor([]) == "nunca"


def test_las_capturas_viejas_se_borran_aunque_no_llegue_una_nueva(tmp_path):
    alm = S._Carpeta(tmp_path)
    ahora = datetime(2026, 12, 22, tzinfo=UTC)
    alm.guardar("produccion/finanzas.tablero/20261101T094000.jpg", b"x")   # de hace más de 30 días, sin otra nueva
    alm.guardar("produccion/rrss.excel/20261221T094000.jpg", b"x")
    alm.guardar("copia/tablero.mover/20261020T030000.jpg", b"x")
    assert S.purgar_evidencias(alm, ahora) == 2
    assert alm.listar("produccion/") == ["produccion/rrss.excel/20261221T094000.jpg"] and alm.listar("copia/") == []
    assert S.borrar_evidencias(alm, "produccion", "rrss.excel") == 1 and alm.listar("produccion/") == []


# --------------------------------------------------------------------------- contra la base

pytestmark_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


async def _correr(prueba):
    import httpx
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.main import app

    engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    conn = await engine.connect()
    trans = await conn.begin()
    Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")

    async def get_db_de_prueba():
        async with Sesion() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    app.dependency_overrides[get_db] = get_db_de_prueba
    limite_antes = limiter.enabled
    limiter.enabled = False
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            await prueba(http, Sesion)
    finally:
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


async def _personas(Sesion):
    from app.core.security import create_access_token, hash_password
    from app.models.user import User

    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(UTC)
    clave = hash_password("Clave-de-prueba-1")
    async with Sesion() as s:
        def persona(nombre, permisos, superusuario=False, clave_fija=False):
            u = User(email=f"{nombre}.{sufijo}@salud.test", full_name=nombre.capitalize(), hashed_password=clave,
                     permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True, is_superuser=superusuario,
                     es_externo=False, must_change_password=False, password_changed_at=ahora, clave_fija=clave_fija)
            s.add(u)
            return u

        gente = {
            "pruebas": persona("pruebas", S.PERMISOS_DE_LA_CUENTA_DE_PRUEBAS, clave_fija=True),
            "agente": persona("agente", ("escuadron.contar",), clave_fija=True),
            "oficina": persona("oficina", ("escuadron.oficina",)),
            "comun": persona("comun", ("rrss.view",)),
        }
        await s.commit()
    return {k: {"Authorization": f"Bearer {create_access_token(u.id)}"} for k, u in gente.items()}, gente


def _corrida(id_, termino=True, entorno="produccion", origen="humo"):
    ahora = datetime.now(UTC)
    c = {"id": id_, "origen": origen, "entorno": entorno, "empezo_at": (ahora - timedelta(minutes=14)).isoformat(),
         "commit": "a791b4b"}
    if termino:
        c["termino_at"] = ahora.isoformat()
    return c


@pytestmark_base
def test_quien_ve_y_quien_anota():
    async def prueba(http, Sesion):
        cab, _ = await _personas(Sesion)
        for quien in ("pruebas", "agente", "oficina"):
            r = await http.get(f"{API}/escuadron/salud", headers=cab[quien])
            assert r.status_code == 200, (quien, r.text)
        assert (await http.get(f"{API}/escuadron/salud", headers=cab["comun"])).status_code == 403
        cuerpo = {"corrida": _corrida("humo-prueba-permisos"), "resultados": [{"clave": "general.salud", "estado": "anda"}]}
        assert (await http.post(f"{API}/escuadron/salud/resultados", json=cuerpo, headers=cab["oficina"])).status_code == 403
        assert (await http.post(f"{API}/escuadron/salud/resultados", json=cuerpo, headers=cab["comun"])).status_code == 403
        # Lo de producción lo anota solo la cuenta de pruebas: la de agente (la de la noche) no puede pisar la mañana.
        r = await http.post(f"{API}/escuadron/salud/resultados", json=cuerpo, headers=cab["agente"])
        assert r.status_code == 403 and "cuenta de pruebas" in r.json()["detail"]
        assert (await http.post(f"{API}/escuadron/salud/resultados", json=cuerpo, headers=cab["pruebas"])).status_code == 200
        noche = {"corrida": _corrida("noche-prueba-permisos", entorno="copia", origen="exploratoria"),
                 "resultados": [{"clave": "tablero.mover", "estado": "anda"}]}
        assert (await http.post(f"{API}/escuadron/salud/resultados", json=noche, headers=cab["agente"])).status_code == 200
        # Ni haciéndose pasar por la prueba de la mañana en la copia.
        noche["corrida"] = _corrida("humo-copia-agente", entorno="copia", origen="humo")
        assert (await http.post(f"{API}/escuadron/salud/resultados", json=noche, headers=cab["agente"])).status_code == 403
        # Sin Authorization (solo la cookie no alcanza para escribir).
        assert (await http.post(f"{API}/escuadron/salud/resultados", json=cuerpo)).status_code == 401

    asyncio.run(_correr(prueba))


@pytestmark_base
def test_una_clave_que_no_esta_en_el_mapa_no_se_anota():
    async def prueba(http, Sesion):
        cab, _ = await _personas(Sesion)
        cuerpo = {"corrida": _corrida("humo-prueba-422"), "resultados": [
            {"clave": "rrss.validar-planilla", "estado": "anda"}, {"clave": "rrss.inventada", "estado": "anda"}]}
        r = await http.post(f"{API}/escuadron/salud/resultados", json=cuerpo, headers=cab["pruebas"])
        assert r.status_code == 422 and r.json()["detail"]["claves"] == ["rrss.inventada"]
        cuerpo["resultados"] = [{"clave": "general.salud", "estado": "anda"}] * 2
        assert (await http.post(f"{API}/escuadron/salud/resultados", json=cuerpo, headers=cab["pruebas"])).status_code == 422
        cuerpo["resultados"] = [{"clave": "general.salud", "estado": "tal vez"}]
        assert (await http.post(f"{API}/escuadron/salud/resultados", json=cuerpo, headers=cab["pruebas"])).status_code == 422
        cuerpo["resultados"] = [{"clave": "general.salud", "estado": "no_anda", "evidencia": "bm8gZXMgdW5hIGltYWdlbg=="}]
        r = await http.post(f"{API}/escuadron/salud/resultados", json=cuerpo, headers=cab["pruebas"])
        assert r.status_code == 422 and "imagen" in r.json()["detail"]

    asyncio.run(_correr(prueba))


@pytestmark_base
def test_de_una_corrida_a_otra_dice_que_empezo_a_fallar_que_sigue_y_que_volvio(tmp_path, monkeypatch):
    from app.models.ai_usage_log import AIUsageLog

    monkeypatch.setattr(S, "almacen", lambda: S._Carpeta(tmp_path))

    async def prueba(http, Sesion):
        cab, gente = await _personas(Sesion)
        async with Sesion() as s:
            s.add(AIUsageLog(user_id=gente["pruebas"].id, feature="rrss_catti", provider="anthropic", model="x",
                             input_tokens=1, output_tokens=1, estimated_cost_usd=Decimal("0.0712")))
            await s.commit()

        def publicar(id_, resultados, termino=True):
            return http.post(f"{API}/escuadron/salud/resultados", headers=cab["pruebas"],
                             json={"corrida": _corrida(id_, termino), "resultados": resultados})

        r = await publicar("humo-dia-1", [
            {"clave": "rrss.validar-planilla", "estado": "anda", "ms": 21000},
            {"clave": "cenefas.generar-lote", "estado": "no_anda", "ms": 61000, "error": "Tardó más de 60 s",
             "evidencia": _jpeg(), "url": "/materiales/cenefas"},
            {"clave": "clientes-vip.pantalla", "estado": "no_se_pudo", "error": "sin clientes_vip.view (a propósito)"},
        ])
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["nuevas_fallas"] == ["cenefas.generar-lote"] and d["siguen"] == [] and d["volvieron"] == []
        assert d["evidencias"]["guardadas"] == 1 and d["evidencias"]["sin_storage"] is False
        assert d["corrida"]["andan"] == 1 and d["corrida"]["no_andan"] == 1 and d["corrida"]["no_se_pudo"] == 1
        assert d["costo_ia_usd"] == pytest.approx(0.0712)

        r = await publicar("humo-dia-2", [
            {"clave": "rrss.validar-planilla", "estado": "no_anda", "error": "502"},
            {"clave": "cenefas.generar-lote", "estado": "no_anda", "error": "Tardó más de 60 s"},
        ])
        d = r.json()
        assert d["nuevas_fallas"] == ["rrss.validar-planilla"] and d["siguen"] == ["cenefas.generar-lote"]

        assert list((tmp_path / "produccion" / "cenefas.generar-lote").glob("*.jpg"))
        vieja = tmp_path / "produccion" / "finanzas.tablero" / "20251101T094000.jpg"
        vieja.parent.mkdir(parents=True)
        vieja.write_bytes(b"x")
        r = await publicar("humo-dia-3", [{"clave": "cenefas.generar-lote", "estado": "anda", "ms": 30000}])
        assert r.json()["volvieron"] == ["cenefas.generar-lote"]
        # Volvió a andar: su captura (con datos reales) se borra; y al terminar la corrida, lo de más de 30 días.
        assert not list((tmp_path / "produccion" / "cenefas.generar-lote").glob("*.jpg")) and not vieja.exists()

        # El panel
        r = await http.get(f"{API}/escuadron/salud", headers=cab["oficina"])
        p = r.json()
        assert p["corridas"]["humo-produccion"]["id"] == "humo-dia-3"
        por = {f["clave"]: f for f in p["funciones"]}
        rrss = por["rrss.validar-planilla"]["produccion"]
        assert rrss["estado"] == "no_anda" and rrss["fallas_seguidas"] == 1
        assert por["cenefas.generar-lote"]["produccion"]["estado"] == "anda"
        assert por["clientes-vip.pantalla"]["produccion"]["estado"] == "no_se_pudo"
        assert por["general.salud"]["produccion"] is None and por["general.salud"]["actual"] is None
        assert por["rrss.validar-planilla"]["actual"]["entorno"] == "produccion"
        assert p["resumen"]["no_anda"] >= 1 and p["resumen"]["nunca"] >= 200
        assert p["resumen"]["probadas_en_produccion_hoy"] == 3
        r = p["resumen"]
        assert r["anda"] + r["no_anda"] + r["no_se_pudo"] + r["nunca"] + r["vencidas"] == r["total"]
        assert p["resumen"]["cobertura_7_dias"]["probadas"] == 3
        rrss_area = next(a for a in p["areas"] if a["clave"] == "rrss")
        assert rrss_area["peor"] == "no_anda"

        # La captura: solo quien entra a la oficina (y se guardó en la carpeta, no en la base).
        r = await http.get(f"{API}/escuadron/salud/evidencia/cenefas.generar-lote", headers=cab["oficina"])
        assert r.status_code == 404  # volvió a andar: la captura vieja ya no se muestra
        await publicar("humo-dia-4", [{"clave": "rrss.validar-planilla", "estado": "no_anda", "evidencia": _jpeg("blue")}])
        r = await http.get(f"{API}/escuadron/salud/evidencia/rrss.validar-planilla", headers=cab["oficina"])
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
        assert r.headers["x-content-type-options"] == "nosniff"
        r = await http.get(f"{API}/escuadron/salud/evidencia/rrss.validar-planilla", headers=cab["pruebas"])
        assert r.status_code == 403
        r = await http.get(f"{API}/escuadron/salud/evidencia/rrss.inventada", headers=cab["oficina"])
        assert r.status_code == 404

    asyncio.run(_correr(prueba))


@pytestmark_base
def test_sin_storage_en_el_servidor_desplegado_no_se_guarda_la_captura(monkeypatch):
    monkeypatch.setattr(S, "almacen", lambda: None)

    async def prueba(http, Sesion):
        cab, _ = await _personas(Sesion)
        r = await http.post(f"{API}/escuadron/salud/resultados", headers=cab["agente"], json={
            "corrida": _corrida("noche-copia-1", entorno="copia", origen="exploratoria"),
            "resultados": [{"clave": "tablero.mover", "estado": "no_anda", "evidencia": _jpeg()}]})
        assert r.status_code == 200 and r.json()["evidencias"]["guardadas"] == 0
        assert r.json()["evidencias"]["sin_storage"] is True
        p = (await http.get(f"{API}/escuadron/salud", headers=cab["oficina"])).json()
        tablero = next(f for f in p["funciones"] if f["clave"] == "tablero.mover")
        assert tablero["produccion"] is None and tablero["copia"]["estado"] == "no_anda"
        # Lo que solo se probó en la copia cuenta en el panel (no queda «sin probar»).
        assert tablero["actual"] == {"entorno": "copia", "estado": "no_anda", "vencida": False,
                                     "probado_at": tablero["copia"]["probado_at"]}
        assert next(a for a in p["areas"] if a["clave"] == "tablero")["peor"] == "no_anda"
        assert p["corridas"]["exploratoria-copia"]["id"] == "noche-copia-1"

    asyncio.run(_correr(prueba))
