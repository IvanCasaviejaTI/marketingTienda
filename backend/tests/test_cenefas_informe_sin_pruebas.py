"""El informe de producción de cenefas no cuenta la cenefa chica de la prueba de cada mañana del Escuadrón (22/12/2026).

La prueba arma una cenefa de Redexpres en producción y la corrida no se puede borrar. El informe es la cifra que se
factura: lo que lleva el Excel de la prueba («ESCUADRÓN-PRUEBA-<día y hora>.xlsx», lo arma solo el script) no entra
nunca, ni en el resumen ni en el detalle. Se reconoce por el nombre y no por los permisos de quien la hizo: una persona
a la que se le tildó escuadron.probar por error sigue contando entera, y lo de la cuenta de pruebas no vuelve a sumar
si un día se le saca el permiso.

Contra Postgres (TEST_DATABASE_URL), adentro de una transacción que se deshace.
"""
import asyncio
import os
import uuid
from datetime import date, datetime, timezone

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


def test_la_cenefa_de_la_prueba_no_cuenta_en_el_informe_y_la_gente_si():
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
                # Una persona de marca a la que se le tildó el permiso de la cuenta de pruebas por error.
                tildada = persona("tildada", ["cenefas.view", "cenefas.generate", "escuadron.probar"])
                pruebas = persona("pruebas", ["cenefas.view", "cenefas.generate", "escuadron.probar"])
                # La cuenta de pruebas un día sin el permiso: lo de la prueba igual no cuenta.
                sin_permiso = persona("sinpermiso", ["cenefas.view", "cenefas.generate"])
                await s.flush()
                plantilla = f"Prueba informe {sufijo}"
                corridas = (
                    (gente, 7, "promo-diciembre.xlsx"),
                    (tildada, 5, "folleto-semana.xlsx"),
                    (pruebas, 2, "ESCUADRÓN-PRUEBA-12220640.xlsx"),
                    (sin_permiso, 2, "ESCUADRÓN-PRUEBA-12230641.xlsx"),
                    (None, 3, None),
                )
                for u, filas, excel in corridas:
                    s.add(CenefaJob(id=uuid.uuid4(), created_by=u.id if u else None, status="done", format="A4",
                                    row_count=filas, error_count=0, template_nombre=plantilla, categoria="redexpres",
                                    excel_nombre=excel,
                                    validation_report={"summary": {"total": filas, "correct": filas,
                                                                   "with_warnings": 0, "critical_errors": 0}}))
                await s.commit()

                r = await informe.resumen(s, desde=date(2000, 1, 1), template=plantilla)
                assert r["total"]["corridas"] == 3, r["total"]
                assert r["total"]["cenefas"] == 15  # 7 + 5 + 3, sin las 4 de la prueba
                filas = await informe.detalle(s, desde=date(2000, 1, 1), template=plantilla)
                assert sorted(str(f["excel"]) for f in filas) == ["(sin registrar)", "folleto-semana.xlsx",
                                                                   "promo-diciembre.xlsx"]
        finally:
            await trans.rollback()
            await conn.close()
            await engine.dispose()

    asyncio.run(prueba())
