"""La copia de la memoria de los agentes de la base al Drive (scripts/memoria_al_drive.py, 01/01/2027), contra una base
de verdad y la API de Drive falsa.

Sin --aplicar no escribe nada; con --aplicar copia cada nota con su número (también las retiradas), deja Clientes VIP
en la base sin tocarlo (ni su ámbito ni una nota de otro ámbito que hable de eso) y se puede volver a correr: lo que
ya está en el Drive no se pisa. Las filas quedan en la base.

Necesita Postgres en la última migración (TEST_DATABASE_URL); sin esa variable se saltea. Toca solo sus propias filas
(llevan una marca al azar) y las borra al final.
"""
import asyncio
import importlib.util
import json
import os
import secrets
import sys
from pathlib import Path

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))


def _script():
    spec = importlib.util.spec_from_file_location("memoria_al_drive", RAIZ / "backend" / "scripts" / "memoria_al_drive.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_la_copia_de_la_base_al_drive(monkeypatch, capsys):
    from sqlalchemy import delete, func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from drive_falso import drive_de_prueba
    from app.models.agente_memoria import AgenteMemoria as M
    from app.services import biblioteca
    from app.services import memoria_agentes as mem

    mem.olvidar()
    drive, api, _ = drive_de_prueba(tramo=256 * 1024)
    de = biblioteca.drive_modulo()
    monkeypatch.setattr(de, "hay_drive", lambda env=None: True)
    monkeypatch.setattr(de.Drive, "conectar", classmethod(lambda cls, *a, **k: drive))
    monkeypatch.setenv("DATABASE_URL", URL)
    script = _script()
    marca = "zq" + secrets.token_hex(4)

    def en_el_drive() -> dict[int, dict]:
        archivo = api.buscar(mem.ARCHIVO, api.buscar(mem.RAIZ_DRIVE)["id"])
        return {n["id"]: n for n in json.loads(archivo["datos"])["notas"]}

    async def prueba():
        motor = create_async_engine(URL, connect_args={"statement_cache_size": 0})
        sesiones = async_sessionmaker(motor, expire_on_commit=False)
        try:
            async with sesiones() as db:
                filas = [
                    M(agente="bruno", ambito="oficio", tema=f"Build {marca}", texto="Correr el build antes.",
                      fuente="mail de Ivan del 30/12"),
                    M(agente="ramiro", ambito="rrss", tema=f"Placas {marca}", texto="Leer los centavos.", activo=False),
                    M(agente="valentina", ambito="clientes_vip", tema=f"Recencia {marca}", texto="Confidencial."),
                    M(agente="valentina", ambito="oficio", tema=f"Informe VIP {marca}", texto="Sin edades."),
                ]
                db.add_all(filas)
                await db.commit()
                ids = {f.tema.split()[0]: f.id for f in filas}

            # Sin --aplicar: dice qué falta y no escribe nada.
            assert await script.main([]) == 0
            salida = capsys.readouterr().out
            assert f"falta    #{ids['Build']}  bruno · oficio" in salida and "(retirada)" in salida
            assert f"no se copia: #{ids['Informe']}" in salida and f"Recencia {marca}" not in salida
            assert api.buscar(mem.RAIZ_DRIVE) is None

            # Con --aplicar: cada una con su número; Clientes VIP, no.
            mem.olvidar()
            assert await script.main(["--aplicar"]) == 0
            hay = en_el_drive()
            assert hay[ids["Build"]]["tema"] == f"Build {marca}" and hay[ids["Build"]]["activo"] is True
            assert hay[ids["Build"]]["fuente"] == "mail de Ivan del 30/12" and hay[ids["Build"]]["creada"]
            assert hay[ids["Placas"]]["activo"] is False
            assert ids["Recencia"] not in hay and ids["Informe"] not in hay and marca not in json.dumps(
                [n for n in hay.values() if n["agente"] == "valentina"])

            # La rutina retira una en el Drive; correrla de nuevo no la revive ni duplica nada.
            assert (await mem.retirar("bruno", ids["Build"]))["activo"] is False
            mem.olvidar()
            assert await script.main(["--aplicar"]) == 0
            assert en_el_drive()[ids["Build"]]["activo"] is False and len(en_el_drive()) == len(hay)
            # Las nuevas del Drive siguen después de ID_DESDE, así no chocan con ninguna de la base.
            assert (await mem.anotar("bruno", "oficio", f"Otra {marca}", "Algo nuevo."))["id"] >= mem.ID_DESDE

            # La base quedó como estaba (las filas son el respaldo hasta que se vaya Supabase).
            async with sesiones() as db:
                assert int(await db.scalar(select(func.count(M.id)).where(M.tema.like(f"%{marca}%"))) or 0) == 4
        finally:
            mem.olvidar()
            async with sesiones() as db:
                await db.execute(delete(M).where(M.tema.like(f"%{marca}%")))
                await db.commit()
            await motor.dispose()

    asyncio.run(prueba())
