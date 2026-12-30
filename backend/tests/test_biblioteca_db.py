"""El Escuadrón que aprende contra una base de verdad (30/12/2026).

La lección se guarda en el archivo de la oficina (y la misma del mismo día no se duplica), la biblioteca de cada uno
se ve en el archivo con su filtro, la semana dice quién ya estudió y qué dejó para estudiar, y lo que sabe cada uno
trae su memoria del oficio, lo de sus tareas con la API (sin Clientes VIP) y lo último que estudió.

Necesita Postgres en la última migración (TEST_DATABASE_URL); sin esa variable se saltea. Toca solo sus propias filas
(llevan una marca al azar) y las borra al final.
"""
import asyncio
import os
import secrets
from datetime import date, datetime, timedelta, timezone

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")


def _leccion(marca: str, tema: str, **extra) -> dict:
    return {
        "tema": f"{tema} {marca}",
        "resumen": f"Lo que aprendió sobre {tema}, con sus palabras y con números de la fuente. {marca}",
        "como_se_aplica": f"En Core Tienda sirve para {tema}. {marca}",
        "fuentes": [{"titulo": f"La guía de {tema}", "url": f"https://support.google.com/{marca}/{len(tema)}"}],
        "origen": "estudio", "motivo": "Hora de estudio", "tema_id": None, **extra,
    }


def test_la_biblioteca_y_la_memoria_de_cada_uno():
    from sqlalchemy import delete, or_
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.models.agente_memoria import AgenteMemoria as M
    from app.models.escuadron_archivo import EscuadronArchivo as A
    from app.services import biblioteca as b
    from app.services import escuadron_archivo as ea

    marca = "zq" + secrets.token_hex(4)
    # Un sábado de enero a las 11 de Montevideo, y el lunes de esa semana.
    sabado = datetime(2027, 1, 2, 14, 0, tzinfo=timezone.utc)
    lunes = date(2026, 12, 28)

    async def prueba():
        motor = create_async_engine(URL, connect_args={"statement_cache_size": 0})
        sesiones = async_sessionmaker(motor, expire_on_commit=False)
        try:
            async with sesiones() as db:
                antes = {a["agente"]: a for a in await b.semana(db, lunes)}
                resumen_antes = (await ea.listar(db, ve=True))["resumen"]
                # Ramiro estudia el sábado; la rutina se corta y lo vuelve a guardar: queda una sola.
                primera = await b.guardar_leccion(db, "ramiro", _leccion(marca, "foco visible"), sabado)
                await db.commit()
                otra_vez = await b.guardar_leccion(
                    db, "ramiro", _leccion(marca, "foco visible", resumen=f"La versión corregida, más clara y completa. {marca}"),
                    sabado + timedelta(minutes=5))
                await db.commit()
                assert primera["clave"] == otra_vez["clave"]
                # Valentina, una investigación (no cuenta como hora de estudio) y una lección vieja de antes del lunes.
                await b.guardar_leccion(db, "valentina", _leccion(marca, "ipc", origen="investigacion"), sabado)
                await b.guardar_leccion(db, "valentina", _leccion(marca, "elasticidad", tema_id=f"valentina-{marca}"),
                                        sabado - timedelta(days=10))
                # Su memoria: el oficio, lo de Precios, lo que dejó para estudiar y Clientes VIP (que no se lee acá).
                db.add_all([
                    M(agente="ramiro", ambito="oficio", tema=f"Foco {marca}", texto="Probar que el foco no quede tapado.",
                      fuente="mail de Ivan del 30/12"),
                    M(agente="ramiro", ambito="oficio", tema=f"Vieja {marca}", texto="Ya no vale.", activo=False),
                    M(agente="ramiro", ambito="rrss", tema=f"Placas {marca}", texto="Leer los centavos aparte."),
                    M(agente="ramiro", ambito="para_estudiar", tema=f"Contraste {marca}", texto="No supe medirlo."),
                    M(agente="valentina", ambito="clientes_vip", tema=f"VIP {marca}", texto="Confidencial."),
                ])
                await db.commit()

            async with sesiones() as db:
                sus = await b.lecciones(db, "ramiro", 200)
                mias = [f for f in sus if marca in f.titulo]
                assert len(mias) == 1 and mias[0].texto.startswith("La versión corregida")
                assert b.como_leccion(mias[0])["fuentes"][0]["url"].startswith("https://support.google.com/")

                # La semana: Ramiro ya estudió; Valentina solo investigó (y lo de antes del lunes no cuenta).
                semana = {a["agente"]: a for a in await b.semana(db, lunes)}
                assert semana["ramiro"]["estudios_semana"] - antes["ramiro"]["estudios_semana"] == 1
                assert semana["valentina"]["estudios_semana"] == antes["valentina"]["estudios_semana"]
                assert semana["valentina"]["lecciones"] - antes["valentina"]["lecciones"] == 2
                assert f"valentina-{marca}" in semana["valentina"]["temas"]
                assert any(n["tema"] == f"Contraste {marca}" for n in semana["ramiro"]["para_estudiar"])
                assert semana["ramiro"]["ultima"] is not None

                # Lo que sabe Ramiro: el oficio y lo de RRSS, lo último que estudió, y no lo retirado.
                sabe = await b.lo_que_sabe(db, "ramiro", date(2027, 1, 2))
                assert f"Foco {marca}" in sabe["texto"] and f"Placas {marca}" in sabe["texto"]
                assert f"Vieja {marca}" not in sabe["texto"]
                assert f"foco visible {marca}" in sabe["texto"] and "(fuente: support.google.com)" in sabe["texto"]
                assert sabe["para_estudiar"] >= 1
                # Lo de Valentina nunca trae Clientes VIP.
                assert f"VIP {marca}" not in (await b.lo_que_sabe(db, "valentina"))["texto"]

                # En la oficina: el filtro de lecciones, la biblioteca de cada uno y cuántas tiene.
                todas = await ea.listar(db, tipo="leccion", q=marca, ve=True)
                assert todas["total"] == 3 and {i["tipo"] for i in todas["items"]} == {"leccion"}
                de_ramiro = await ea.listar(db, tipo="leccion", q=marca, ve=True, agente="ramiro")
                assert [i["autores"] for i in de_ramiro["items"]] == [["ramiro"]]
                assert de_ramiro["items"][0]["estado"] == "estudio" and de_ramiro["items"][0]["url"].startswith("https://")
                # Un local (que no ve los mails) sí ve la biblioteca.
                assert (await ea.listar(db, tipo="leccion", q=marca, ve=False))["total"] == 3
                resumen = (await ea.listar(db, ve=True))["resumen"]
                assert resumen["lecciones"] - resumen_antes["lecciones"] == 3
                por_agente = {d["clave"]: d["n"] for d in resumen["lecciones_por_agente"]}
                antes_por_agente = {d["clave"]: d["n"] for d in resumen_antes["lecciones_por_agente"]}
                assert por_agente["valentina"] - antes_por_agente["valentina"] == 2
                assert [d["clave"] for d in resumen["lecciones_por_agente"]][:2] == ["sofia", "martina"]
                detalle = await ea.item(db, mias[0].clave, False)
                assert "### Fuentes" in detalle["texto"] and "### Cómo se aplica en Tienda Inglesa" in detalle["texto"]
        finally:
            async with sesiones() as db:
                await db.execute(delete(A).where(A.titulo.like(f"%{marca}%")))
                await db.execute(delete(M).where(or_(M.tema.like(f"%{marca}%"))))
                await db.commit()
            await motor.dispose()

    asyncio.run(prueba())
