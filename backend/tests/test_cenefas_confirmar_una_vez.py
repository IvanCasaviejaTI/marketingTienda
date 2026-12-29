"""Dos confirmaciones del mismo lote al mismo tiempo generan cada cenefa UNA vez (H-204, Ramiro 29/12/2026).

Doble clic con la red lenta: las dos respondían «confirmadas: 1», las dos encolaban la generación y la segunda, sin
preview que tomar, dejaba la corrida en error y sin archivo. La causa: confirm_lote leía las cenefas en "preview" con un
SELECT y recién después las marcaba "running". Ahora las toma de una, en la base (UPDATE ... WHERE status='preview'
RETURNING), y lo mismo la confirmación de una cenefa suelta (confirm_job).

La prueba de verdad corre contra Postgres (TEST_DATABASE_URL, en el CI); la del código corre siempre.
"""
import asyncio
import os
import pathlib
import uuid
from types import SimpleNamespace

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
RUTA = pathlib.Path(__file__).resolve().parent.parent / "app" / "api" / "routes" / "cenefas_v2.py"


def _cuerpo(fuente: str, firma: str, largo: int = 4000) -> str:
    i = fuente.index(firma)
    return "\n".join(l for l in fuente[i:i + largo].splitlines() if not l.lstrip().startswith("#"))


def test_confirmar_toma_las_cenefas_de_una_en_la_base():
    fuente = RUTA.read_text(encoding="utf-8")
    for firma in ("async def confirm_lote(", "async def confirm_job("):
        cuerpo = _cuerpo(fuente, firma)
        assert "update(CenefaJob)" in cuerpo and '.values(status="running")' in cuerpo, firma
        assert 'CenefaJob.status == "preview"' in cuerpo and ".returning(CenefaJob.id)" in cuerpo, firma
        # Leer y después escribir es lo que dejaba pasar dos confirmaciones juntas.
        assert 'job.status = "running"' not in cuerpo, firma


@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_dos_confirmaciones_juntas_generan_cada_cenefa_una_vez():
    from fastapi import BackgroundTasks, HTTPException
    from sqlalchemy import delete
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.api.routes import cenefas_v2
    from app.core.security import hash_password
    from app.models.cenefa_job import CenefaJob
    from app.models.user import User

    async def prueba():
        motor = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
        sesiones = async_sessionmaker(motor, expire_on_commit=False)
        sufijo = uuid.uuid4().hex[:8]
        lote = uuid.uuid4()
        suelta = uuid.uuid4()
        uid = None
        try:
            async with sesiones() as s:
                u = User(email=f"confirma.{sufijo}@cenefas.test", full_name="Confirma", hashed_password=hash_password("x-123456"),
                         permissions=["cenefas.view", "cenefas.generate"], mundos=["redexpres"], is_active=True,
                         is_superuser=False, es_externo=False, must_change_password=False)
                s.add(u)
                await s.flush()
                uid = u.id
                for i in range(3):
                    s.add(CenefaJob(id=uuid.uuid4(), created_by=uid, status="preview", format="a4", export_type="pptx",
                                    lote_id=lote, excel_nombre=f"excel-{i}.xlsx", template_nombre="Prueba H-204"))
                s.add(CenefaJob(id=suelta, created_by=uid, status="preview", format="a4", export_type="pptx"))
                await s.commit()

            persona = SimpleNamespace(id=uid, is_superuser=False)

            async def confirmar_lote():
                tareas = BackgroundTasks()
                async with sesiones() as s:
                    r = await cenefas_v2.confirm_lote(lote, tareas, None, persona, s)
                return r["confirmadas"], len(tareas.tasks)

            # El doble clic: las dos al mismo tiempo, cada una con su conexión.
            (a, tareas_a), (b, tareas_b) = await asyncio.gather(confirmar_lote(), confirmar_lote())
            assert sorted([a, b]) == [0, 3], (a, b)
            assert tareas_a + tareas_b == 3, "cada cenefa se genera una sola vez"

            async def confirmar_suelta():
                tareas = BackgroundTasks()
                async with sesiones() as s:
                    try:
                        await cenefas_v2.confirm_job(suelta, {}, tareas, persona, s)
                    except HTTPException as e:
                        return e.status_code, len(tareas.tasks)
                return 202, len(tareas.tasks)

            resultados = await asyncio.gather(confirmar_suelta(), confirmar_suelta())
            assert sorted(r[0] for r in resultados) == [202, 409], resultados
            assert sum(r[1] for r in resultados) == 1, "la cenefa suelta tampoco se genera dos veces"
        finally:
            async with sesiones() as s:
                await s.execute(delete(CenefaJob).where((CenefaJob.lote_id == lote) | (CenefaJob.id == suelta)))
                if uid is not None:
                    await s.execute(delete(User).where(User.id == uid))
                await s.commit()
            await motor.dispose()

    asyncio.run(prueba())
