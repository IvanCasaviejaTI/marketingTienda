"""El Historial de cenefas dice por qué falló una corrida y deja retomar una «Esperando confirmación» (H-202).

Lo que vio Ramiro el 29/12/2026 (y la salud de la plataforma marcaba «No anda» en /materiales/cenefas/v2/jobs): las
corridas en «Error» decían «Problemas 0», sin qué Excel era ni el motivo; las «Esperando confirmación» no se podían
retomar, y recargar a mitad de la revisión volvía al principio (el lote vivía solo en el estado de CenefaPanel).

Ahora GET /jobs manda el motivo, los nombres y el lote con su tipo de cenefa; el lote va en la dirección (?lote=) y el
Historial lleva ahí con «Retomar». Además una cuenta común ve por API solo sus corridas, como en el detalle.
"""
import asyncio
import os
import pathlib
import uuid
from types import SimpleNamespace

import pytest

from app.api.routes import cenefas_v2

URL = os.environ.get("TEST_DATABASE_URL")
RAIZ = pathlib.Path(__file__).resolve().parents[2]


def _job(**kw):
    base = dict(status="done", validation_report=None, excel_nombre="promo.xlsx", template_nombre="Rompe A4",
                lote_id=None, categoria="redexpres", created_by=7)
    return SimpleNamespace(**{**base, **kw})


YO = SimpleNamespace(id=7, is_superuser=False)


def test_una_corrida_en_error_dice_el_motivo_y_que_excel_era():
    d = cenefas_v2._para_el_historial(
        _job(status="error", validation_report={"error": "Ese archivo no es un Excel (.xlsx) o está vacío."}), YO)
    assert d["motivo"] == "Ese archivo no es un Excel (.xlsx) o está vacío."
    assert (d["excel"], d["template"]) == ("promo.xlsx", "Rompe A4")


def test_sin_motivo_guardado_lo_dice():
    assert cenefas_v2._para_el_historial(_job(status="error", validation_report={}), YO)["motivo"] \
        == "Falló sin motivo registrado"
    assert cenefas_v2._para_el_historial(_job(status="done"), YO)["motivo"] is None


def test_una_esperando_confirmacion_trae_lo_necesario_para_retomarla():
    lote = uuid.uuid4()
    d = cenefas_v2._para_el_historial(_job(status="preview", lote_id=lote), YO)
    assert d["lote_id"] == str(lote) and d["categoria"] == "redexpres" and d["es_mia"] is True
    assert cenefas_v2._para_el_historial(_job(status="preview", lote_id=lote, created_by=99), YO)["es_mia"] is False


def test_una_cuenta_comun_ve_solo_sus_corridas():
    fuente = (RAIZ / "backend" / "app" / "api" / "routes" / "cenefas_v2.py").read_text(encoding="utf-8")
    i = fuente.index("async def list_jobs(")
    cuerpo = fuente[i:i + 2500]
    assert "if not current_user.is_superuser:" in cuerpo
    assert "CenefaJob.created_by == current_user.id" in cuerpo
    assert "_para_el_historial(j, current_user)" in cuerpo


def test_las_pantallas_usan_el_motivo_el_retomar_y_el_lote_en_la_direccion():
    front = RAIZ / "frontend"
    historial = (front / "app" / "(dashboard)" / "materiales" / "cenefas" / "v2" / "jobs" / "page.tsx").read_text(encoding="utf-8")
    assert "motivoDelHistorial(job)" in historial and "dondeRetomar(job)" in historial
    assert "se borran a los 7 días" not in historial, "el archivo se borra a las 24 horas, no a los 7 días"
    cenefas = (front / "app" / "(dashboard)" / "materiales" / "cenefas" / "page.tsx").read_text(encoding="utf-8")
    assert 'loteInicial={searchParams.get("lote")}' in cenefas and "direccionDelLote(" in cenefas
    panel = (front / "components" / "cenefas" / "CenefaPanel.tsx").read_text(encoding="utf-8")
    assert "useState<string | null>(loteInicial ?? null)" in panel and "onCambiarLote?.(id)" in panel
    generar = (front / "app" / "(dashboard)" / "materiales" / "cenefas" / "v2" / "generar" / "page.tsx").read_text(encoding="utf-8")
    assert '.get("job")' in generar and "useState<string | null>(jobInicial)" in generar


@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_el_listado_por_api():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.security import hash_password
    from app.models.cenefa_job import CenefaJob
    from app.models.user import User

    async def prueba():
        engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
        conn = await engine.connect()
        trans = await conn.begin()
        Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
        try:
            async with Sesion() as s:
                sufijo = uuid.uuid4().hex[:8]

                def persona(nombre, superusuario=False):
                    u = User(email=f"{nombre}.{sufijo}@historial.test", full_name=nombre,
                             hashed_password=hash_password("x-123456"), permissions=["cenefas.view"],
                             mundos=["redexpres"], is_active=True, is_superuser=superusuario, es_externo=False,
                             must_change_password=False)
                    s.add(u)
                    return u

                yo, otra, admin = persona("yo"), persona("otra"), persona("admin", superusuario=True)
                await s.flush()
                lote = uuid.uuid4()
                mia = CenefaJob(id=uuid.uuid4(), created_by=yo.id, status="error", format="a4", export_type="pptx",
                                excel_nombre=f"mio-{sufijo}.xlsx", validation_report={"error": "Excel vacío"})
                esperando = CenefaJob(id=uuid.uuid4(), created_by=yo.id, status="preview", format="a4",
                                      export_type="pptx", lote_id=lote, categoria="redexpres",
                                      excel_nombre=f"lote-{sufijo}.xlsx")
                ajena = CenefaJob(id=uuid.uuid4(), created_by=otra.id, status="done", format="a4", export_type="pptx",
                                  excel_nombre=f"ajeno-{sufijo}.xlsx")
                s.add_all([mia, esperando, ajena])
                await s.commit()

                mias = {j["id"]: j for j in await cenefas_v2.list_jobs(current_user=yo, db=s)}
                assert str(ajena.id) not in mias, "una cuenta común no ve las corridas de otra persona"
                assert mias[str(mia.id)]["motivo"] == "Excel vacío"
                assert mias[str(esperando.id)]["lote_id"] == str(lote) and mias[str(esperando.id)]["es_mia"]

                de_todos = {j["id"]: j for j in await cenefas_v2.list_jobs(current_user=admin, db=s)}
                assert str(ajena.id) in de_todos, "el superusuario ve las de todos"
                assert de_todos[str(esperando.id)]["es_mia"] is False, "pero no retoma la de otra persona"
        finally:
            await trans.rollback()
            await conn.close()
            await engine.dispose()

    asyncio.run(prueba())
