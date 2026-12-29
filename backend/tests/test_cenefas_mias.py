"""«Volver a bajar las de antes» (H-201): GET /tools/cenefas/v2/mias.

Cada uno ve SOLO sus cenefas listas de las últimas 24 horas que todavía tienen
el archivo. Nunca las de otro (tampoco el superusuario), nunca las vencidas ni
las purgadas, nunca las que no terminaron, y nunca los bytes ni los datos del
Excel (preview_products, staged_data).

Necesita Postgres en la última migración (TEST_DATABASE_URL); sin eso se
saltea. Corre adentro de una transacción que se deshace al final.
"""
import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

API = "/api/v1/tools/cenefas/v2/mias"

if URL:
    import httpx
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token
    from app.main import app
    from app.models.cenefa_job import CenefaJob
    from app.models.user import User


class Datos:
    pass


def _persona(s, nombre, sufijo, *, permisos=("cenefas.view",), superusuario=False, externo=False):
    u = User(
        email=f"{nombre}.{sufijo}@prueba-mias.test", full_name=nombre, hashed_password="x",
        permissions=list(permisos), mundos=["tienda_inglesa"], is_active=True, is_superuser=superusuario,
        es_externo=externo, empresa="Agencia Prueba" if externo else None,
        must_change_password=False, password_changed_at=datetime.now(timezone.utc),
    )
    s.add(u)
    return u


async def _sembrar(s) -> Datos:
    d = Datos()
    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(timezone.utc)
    d.yo = _persona(s, "yo", sufijo)
    d.otro = _persona(s, "otro", sufijo)
    d.jefe = _persona(s, "jefe", sufijo, permisos=(), superusuario=True)
    d.sin_permiso = _persona(s, "sinpermiso", sufijo, permisos=("calendario.view",))
    d.externo = _persona(s, "externo", sufijo, permisos=("tablero.view",), externo=True)
    await s.flush()

    lote = uuid.uuid4()
    d.lote = lote

    def job(nombre, dueno, *, status="done", horas=1, bytes_=b"PK" * 50, lote_id=None, completed=True):
        cuando = ahora - timedelta(hours=horas)
        j = CenefaJob(
            format="a4", export_type="pptx", status=status, created_by=dueno.id, row_count=3,
            result_bytes=bytes_, result_path="x.pptx" if bytes_ else None, lote_id=lote_id,
            excel_nombre=f"{nombre}.xlsx", template_nombre=f"Plantilla {nombre}",
            created_at=cuando, completed_at=cuando if completed else None,
            staged_data={"preview_products": [{"descripcion": "SECRETO DEL EXCEL", "precio": 99}]},
        )
        s.add(j)
        return j

    d.mia_suelta = job("suelta", d.yo, horas=1)
    d.mia_lote_a = job("lote-a", d.yo, horas=2, lote_id=lote)
    d.mia_lote_b = job("lote-b", d.yo, horas=2, lote_id=lote)
    d.mia_sin_completed = job("sin-completed", d.yo, horas=3, completed=False)
    d.mia_vieja = job("vieja", d.yo, horas=25)
    d.mia_purgada = job("purgada", d.yo, horas=1, bytes_=None)
    d.mia_preview = job("preview", d.yo, status="preview", horas=1, bytes_=None)
    d.mia_error = job("error", d.yo, status="error", horas=1, bytes_=None)
    d.ajena = job("ajena", d.otro, horas=1)
    d.del_externo = job("del-externo", d.externo, horas=1)
    await s.flush()
    return d


def correr(prueba):
    asyncio.run(_correr(prueba))


async def _correr(prueba):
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
        async with Sesion() as s:
            d = await _sembrar(s)
            await s.commit()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:

            async def pedir(usuario):
                return await http.get(API, headers={"Authorization": f"Bearer {create_access_token(usuario.id)}"})

            d.pedir = pedir
            d.Sesion = Sesion
            await prueba(d)
    finally:
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


def test_veo_solo_lo_mio_listo_de_las_ultimas_24_horas():
    async def prueba(d):
        r = await d.pedir(d.yo)
        assert r.status_code == 200, r.text
        filas = r.json()
        ids = [f["job_id"] for f in filas]
        assert set(ids) == {str(d.mia_suelta.id), str(d.mia_lote_a.id), str(d.mia_lote_b.id),
                            str(d.mia_sin_completed.id)}
        # La más nueva primero.
        assert ids[0] == str(d.mia_suelta.id)
        assert ids[-1] == str(d.mia_sin_completed.id)
        suelta = next(f for f in filas if f["job_id"] == str(d.mia_suelta.id))
        assert suelta["lote_id"] is None
        assert suelta["plantilla"] == "Plantilla suelta" and suelta["excel"] == "suelta.xlsx"
        assert suelta["formato"] == "a4"
        terminada = datetime.fromisoformat(suelta["completed_at"])
        assert datetime.fromisoformat(suelta["vence_at"]) - terminada == timedelta(hours=24)
        en_lote = [f for f in filas if f["lote_id"] == str(d.lote)]
        assert len(en_lote) == 2
        # La que no tiene completed_at (corridas viejas) se cuenta desde que se creó.
        sin = next(f for f in filas if f["job_id"] == str(d.mia_sin_completed.id))
        assert sin["completed_at"] is not None and sin["vence_at"] is not None

    correr(prueba)


def test_no_manda_bytes_ni_datos_del_excel():
    async def prueba(d):
        r = await d.pedir(d.yo)
        assert r.status_code == 200
        texto = r.text
        assert "SECRETO DEL EXCEL" not in texto
        assert "preview_products" not in texto and "staged_data" not in texto
        assert "result_bytes" not in texto and "PKPK" not in texto
        assert set(r.json()[0]) == {"job_id", "lote_id", "plantilla", "excel", "formato", "completed_at", "vence_at"}

    correr(prueba)


def test_lo_de_otro_no_aparece_ni_para_el_superusuario():
    async def prueba(d):
        r = await d.pedir(d.otro)
        assert r.status_code == 200
        assert [f["job_id"] for f in r.json()] == [str(d.ajena.id)]
        r = await d.pedir(d.jefe)
        assert r.status_code == 200
        assert r.json() == [], "el superusuario ve solo lo suyo, y no generó nada"

    correr(prueba)


def test_sin_permiso_de_cenefas_403():
    async def prueba(d):
        r = await d.pedir(d.sin_permiso)
        assert r.status_code == 403

    correr(prueba)


def test_cuenta_externa_no_entra():
    # Una agencia no puede tener cenefas.view: lo frena la base
    # (ck_users_externo_solo_calendario) y, si igual lo tuviera, puede_tener
    # (app/core/externos.py). Su cenefa tampoco le aparece a nadie más.
    async def prueba(d):
        r = await d.pedir(d.externo)
        assert r.status_code == 403

        from app.core.externos import puede_tener
        assert not puede_tener(User(es_externo=True, permissions=["cenefas.view"]), "cenefas.view")
        r = await d.pedir(d.yo)
        assert str(d.del_externo.id) not in [f["job_id"] for f in r.json()]

    correr(prueba)


def test_la_ruta_no_la_tapa_ninguna_con_parametro():
    # Ninguna ruta GET de cenefas_v2 (que se incluye antes) agarra /mias.
    from app.api.routes import cenefas_v2

    ruta = "/tools/cenefas/v2/mias"
    tapan = [r.path for r in cenefas_v2.router.routes
             if "GET" in getattr(r, "methods", set()) and r.path_regex.match(ruta)]
    assert tapan == []


def test_un_lote_grande_no_se_come_la_lista():
    # Ramiro (29/12/2026): con tope 50, un lote de 60 de hace 1 h dejaba
    # afuera la suelta de hace 2 h y «Bajar todas» contaba 50 de 60.
    async def prueba(d):
        grande = uuid.uuid4()
        hace = datetime.now(timezone.utc) - timedelta(minutes=30)
        async with d.Sesion() as s:
            for k in range(60):
                s.add(CenefaJob(format="a4", export_type="pptx", status="done", created_by=d.yo.id, row_count=1,
                                result_bytes=b"PK", result_path="x.pptx", lote_id=grande,
                                excel_nombre=f"e{k // 5}.xlsx", template_nombre=f"P{k % 5}",
                                created_at=hace, completed_at=hace))
            await s.commit()
        r = await d.pedir(d.yo)
        assert r.status_code == 200
        filas = r.json()
        assert sum(1 for f in filas if f["lote_id"] == str(grande)) == 60
        ids = {f["job_id"] for f in filas}
        assert str(d.mia_suelta.id) in ids and str(d.mia_sin_completed.id) in ids

    correr(prueba)
