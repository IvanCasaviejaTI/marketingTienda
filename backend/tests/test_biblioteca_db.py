"""El Escuadrón que aprende contra una base de verdad (30/12/2026; las lecciones, solo en el Drive desde el 31/12).

Las lecciones van al Drive de las lechuzas (acá, la API de Drive falsa) y ni una fila a la base; desde el 01/01/2027
la memoria de cada uno también (memoria_agentes), menos la de Clientes VIP, que sigue en la base y nunca se lee acá. La
biblioteca de cada uno se ve en el archivo de la oficina con su filtro y mezclada con lo
de la base en «Todo»; una lección vieja que haya quedado en la base no se ve; la semana dice quién ya estudió y qué
dejó para estudiar, y lo que sabe cada uno trae su memoria del oficio, lo de sus tareas con la API (sin Clientes VIP)
y lo último que estudió. Si el Drive no contesta, el archivo lo dice y muestra lo demás.

Necesita Postgres en la última migración (TEST_DATABASE_URL); sin esa variable se saltea. Toca solo sus propias filas
(llevan una marca al azar) y las borra al final.
"""
import asyncio
import os
import secrets
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _leccion(marca: str, tema: str, **extra) -> dict:
    return {
        "tema": f"{tema} {marca}",
        "resumen": f"Lo que aprendió sobre {tema}, con sus palabras y con números de la fuente. {marca}",
        "como_se_aplica": f"En Core Tienda sirve para {tema}. {marca}",
        "fuentes": [{"titulo": f"La guía de {tema}", "url": f"https://support.google.com/{marca}/{len(tema)}"}],
        "origen": "estudio", "motivo": "Hora de estudio", "tema_id": None, **extra,
    }


def test_la_biblioteca_y_la_memoria_en_el_drive_y_clientes_vip_en_la_base(monkeypatch):
    from sqlalchemy import delete, func, or_, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from drive_falso import drive_de_prueba
    from app.models.agente_memoria import AgenteMemoria as M
    from app.models.escuadron_archivo import EscuadronArchivo as A
    from app.services import biblioteca as b
    from app.services import escuadron_archivo as ea
    from app.services import memoria_agentes as mem

    b.olvidar_estante()
    mem.olvidar()
    drive, api, _ = drive_de_prueba(tramo=256 * 1024)
    de = b.drive_modulo()
    monkeypatch.setattr(de, "hay_drive", lambda env=None: True)
    monkeypatch.setattr(de.Drive, "conectar", classmethod(lambda cls, *a, **k: drive))

    marca = "zq" + secrets.token_hex(4)
    numero = 900_000 + secrets.randbelow(90_000)
    # Un sábado de enero a las 11 de Montevideo, y el lunes de esa semana.
    sabado = datetime(2027, 1, 2, 14, 0, tzinfo=timezone.utc)
    lunes = date(2026, 12, 28)

    async def prueba():
        motor = create_async_engine(URL, connect_args={"statement_cache_size": 0})
        sesiones = async_sessionmaker(motor, expire_on_commit=False)
        try:
            async with sesiones() as db:
                filas_antes = int(await db.scalar(select(func.count(A.id)).where(A.tipo == "leccion")) or 0)
                # Ramiro estudia el sábado; la rutina se corta y lo vuelve a guardar: queda una sola.
                primera, _ = await b.guardar_leccion("ramiro", _leccion(marca, "foco visible"), sabado)
                otra_vez, drive_dice = await b.guardar_leccion(
                    "ramiro", _leccion(marca, "foco visible", resumen=f"La versión corregida, más clara y completa. {marca}"),
                    sabado + timedelta(minutes=5))
                assert primera["clave"] == otra_vez["clave"] and drive_dice["estado"] == "guardada"
                # Valentina, una investigación (no cuenta como hora de estudio) y una lección vieja de antes del lunes.
                await b.guardar_leccion("valentina", _leccion(marca, "ipc", origen="investigacion"), sabado)
                await b.guardar_leccion("valentina", _leccion(marca, "elasticidad", tema_id=f"valentina-{marca}"),
                                        sabado - timedelta(days=10))
                # Su memoria, en el Drive: el oficio, lo de RRSS y lo que dejó para estudiar. Clientes VIP, en la base
                # (y no se lee acá).
                await mem.anotar("ramiro", "oficio", f"Foco {marca}", "Probar que el foco no quede tapado.",
                                 "mail de Ivan del 30/12")
                vieja = await mem.anotar("ramiro", "oficio", f"Vieja {marca}", "Ya no vale.")
                await mem.retirar("ramiro", vieja["id"])
                await mem.anotar("ramiro", "rrss", f"Placas {marca}", "Leer los centavos aparte.")
                await mem.anotar("ramiro", "para_estudiar", f"Contraste {marca}", "No supe medirlo.")
                db.add(M(agente="valentina", ambito="clientes_vip", tema=f"Clientes {marca}", texto="Confidencial."))
                # Lo de la base del archivo: un PR del Escuadrón y una lección vieja (de antes del 31/12) que quedó ahí.
                await ea.guardar(db, [
                    {"clave": f"pr:{numero}", "tipo": "pr", "titulo": f"🌙 La campanita {marca}", "texto": "",
                     "url": "", "autores": "bruno", "estado": "abierto", "pr": numero,
                     "fecha": sabado - timedelta(days=1), "actualizado": sabado - timedelta(days=1)},
                    {"clave": f"leccion:clara:2026-12-30:vieja-{marca}", "tipo": "leccion",
                     "titulo": f"Una lección vieja {marca}", "texto": "", "url": "", "autores": "clara",
                     "estado": "estudio", "pr": None, "fecha": sabado, "actualizado": sabado},
                ])
                await db.commit()

            async with sesiones() as db:
                # Ninguna lección nueva fue a la base: están en el Drive (la vieja, sí, la que se puso a mano).
                assert int(await db.scalar(select(func.count(A.id)).where(A.tipo == "leccion")) or 0) == filas_antes + 1
                assert len(b._estante["indice"]["lecciones"]) == 3
                sus = await b.lecciones("ramiro", 200)
                assert len(sus) == 1 and sus[0]["texto"].startswith("La versión corregida")
                assert b.como_leccion(sus[0])["fuentes"][0]["url"].startswith("https://support.google.com/")

                # La semana: Ramiro ya estudió; Valentina solo investigó (y lo de antes del lunes no cuenta).
                semana = {a["agente"]: a for a in await b.semana(lunes)}
                assert (semana["ramiro"]["estudios_semana"], semana["valentina"]["estudios_semana"]) == (1, 0)
                assert semana["valentina"]["lecciones"] == 2 and f"valentina-{marca}" in semana["valentina"]["temas"]
                assert any(n["tema"] == f"Contraste {marca}" for n in semana["ramiro"]["para_estudiar"])
                assert semana["ramiro"]["ultima"] == "2027-01-02"

                # Lo que sabe Ramiro: el oficio y lo de RRSS, lo último que estudió, y no lo retirado.
                sabe = await b.lo_que_sabe("ramiro", date(2027, 1, 2))
                assert f"Foco {marca}" in sabe["texto"] and f"Placas {marca}" in sabe["texto"]
                assert f"Vieja {marca}" not in sabe["texto"] and sabe["aviso"] is None
                assert f"foco visible {marca}" in sabe["texto"] and "(fuente: support.google.com)" in sabe["texto"]
                assert sabe["para_estudiar"] >= 1
                # Lo de Valentina nunca trae Clientes VIP, que sigue en la base (y ni una nota del resto quedó ahí).
                assert f"Clientes {marca}" not in (await b.lo_que_sabe("valentina"))["texto"]
                assert int(await db.scalar(select(func.count(M.id)).where(M.tema.like(f"%{marca}%"))) or 0) == 1
                assert f"Clientes {marca}" not in str(await mem.leer())

                # En la oficina: el filtro de lecciones, la biblioteca de cada uno y cuántas tiene.
                todas = await ea.listar(db, tipo="leccion", q=marca, ve=True)
                assert todas["total"] == 3 and {i["tipo"] for i in todas["items"]} == {"leccion"}
                assert todas["aviso"] is None
                de_ramiro = await ea.listar(db, tipo="leccion", q=marca, ve=True, agente="ramiro")
                assert [i["autores"] for i in de_ramiro["items"]] == [["ramiro"]]
                assert de_ramiro["items"][0]["estado"] == "estudio" and de_ramiro["items"][0]["url"].startswith("https://")
                # Un local (que no ve los mails) sí ve la biblioteca.
                assert (await ea.listar(db, tipo="leccion", q=marca, ve=False))["total"] == 3
                resumen = (await ea.listar(db, ve=True))["resumen"]
                assert resumen["lecciones"] == 3
                por_agente = {d["clave"]: d["n"] for d in resumen["lecciones_por_agente"]}
                assert (por_agente["valentina"], por_agente["ramiro"], por_agente["clara"]) == (2, 1, 0)
                assert [d["clave"] for d in resumen["lecciones_por_agente"]][:2] == ["sofia", "martina"]
                # «Todo»: el PR de la base entre las lecciones del Drive, por fecha; la lección vieja de la base, no.
                junto = await ea.listar(db, q=marca, ve=True)
                assert [i["tipo"] for i in junto["items"]] == ["leccion", "leccion", "pr", "leccion"]
                assert junto["total"] == 4 and f"vieja-{marca}" not in str(junto["items"])
                assert await ea.item(db, f"leccion:clara:2026-12-30:vieja-{marca}", True) is None
                detalle = await ea.item(db, sus[0]["clave"], False)
                assert "### Fuentes" in detalle["texto"] and "### Cómo se aplica en Tienda Inglesa" in detalle["texto"]

                # Si el Drive no contesta (y no hay nada en memoria): el archivo lo dice y muestra lo de la base.
                b.olvidar_estante()
                api.caido = True
                caido = await ea.listar(db, q=marca, ve=True)
                assert caido["aviso"] == b.NO_CONTESTA and [i["tipo"] for i in caido["items"]] == ["pr"]
                with pytest.raises(b.SinBiblioteca):
                    await ea.item(db, sus[0]["clave"], True)
                # La memoria quedó en memoria (se leyó hace un rato): sigue con ella y dice que falta la biblioteca.
                caido_sabe = await b.lo_que_sabe("ramiro")
                assert caido_sabe["aviso"] == b.NO_CONTESTA and f"Foco {marca}" in caido_sabe["texto"]
        finally:
            b.olvidar_estante()
            mem.olvidar()
            async with sesiones() as db:
                await db.execute(delete(A).where(A.titulo.like(f"%{marca}%")))
                await db.execute(delete(M).where(or_(M.tema.like(f"%{marca}%"))))
                await db.commit()
            await motor.dispose()

    asyncio.run(prueba())
