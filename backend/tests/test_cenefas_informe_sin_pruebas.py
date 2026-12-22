"""El informe de producción de cenefas no cuenta las corridas de la cuenta de pruebas del Escuadrón (22/12/2026).

La prueba de cada mañana arma una cenefa chica de Redexpres en producción y la corrida no se puede borrar. El informe
es la cifra que se factura: lo que hace una cuenta con `escuadron.probar` (sin ser superusuario) no entra nunca, ni en
el resumen ni en el detalle. Un superusuario, que tiene todos los permisos en su lista, sigue contando.

Contra Postgres (TEST_DATABASE_URL), adentro de una transacción que se deshace.
"""
import asyncio
import os
import uuid
from datetime import date, datetime, timezone

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


def test_las_corridas_de_la_cuenta_de_pruebas_no_cuentan_en_el_informe():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.security import hash_password
    from app.models.cenefa_job import CenefaJob
    from app.models.user import User
    from app.services.cenefas import informe

    async def prueba():
        engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
        conn = await engine.connect()
        trans = await conn.begin()
        Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
        try:
            async with Sesion() as s:
                sufijo = uuid.uuid4().hex[:8]
                ahora = datetime.now(timezone.utc)

                def persona(nombre, permisos, superusuario=False):
                    u = User(email=f"{nombre}.{sufijo}@informe.test", full_name=nombre, hashed_password=hash_password("x-123456"),
                             permissions=permisos, mundos=["redexpres"], is_active=True, is_superuser=superusuario,
                             es_externo=False, must_change_password=False, password_changed_at=ahora)
                    s.add(u)
                    return u

                gente = persona("gente", ["cenefas.view", "cenefas.generate"])
                pruebas = persona("pruebas", ["cenefas.view", "cenefas.generate", "escuadron.probar"])
                jefe = persona("jefe", ["escuadron.probar", "cenefas.view"], superusuario=True)
                await s.flush()
                plantilla = f"Prueba informe {sufijo}"
                for u, filas in ((gente, 7), (pruebas, 2), (jefe, 5), (None, 3)):
                    s.add(CenefaJob(id=uuid.uuid4(), created_by=u.id if u else None, status="done", format="A4",
                                    row_count=filas, error_count=0, template_nombre=plantilla, categoria="redexpres",
                                    excel_nombre=f"{u.full_name if u else 'nadie'}.xlsx",
                                    validation_report={"summary": {"total": filas, "correct": filas,
                                                                   "with_warnings": 0, "critical_errors": 0}}))
                await s.commit()

                r = await informe.resumen(s, desde=date(2000, 1, 1), template=plantilla)
                assert r["total"]["corridas"] == 3, r["total"]
                assert r["total"]["cenefas"] == 15  # 7 + 5 + 3, sin las 2 de la prueba
                filas = await informe.detalle(s, desde=date(2000, 1, 1), template=plantilla)
                assert sorted(f["excel"] for f in filas) == ["gente.xlsx", "jefe.xlsx", "nadie.xlsx"]
        finally:
            await trans.rollback()
            await conn.close()
            await engine.dispose()

    asyncio.run(prueba())
