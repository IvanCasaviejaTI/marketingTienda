"""La biblioteca del Escuadrón contra una base de verdad (14/12/2026).

Guardar (sin perder el cuerpo de un mail ni la hora justa, y con los cambios
de un PR siguiendo su estado), listar de a 20 de lo más nuevo a lo más viejo,
buscar en el título y el texto, el detalle de un PR con sus cambios y sus
mails, y que un local (o cualquiera que no sea del equipo de Tienda Inglesa)
no vea ni cuente los mails.

Necesita Postgres en la última migración (TEST_DATABASE_URL); sin esa
variable se saltea. Toca solo sus propias filas (todas llevan una marca al
azar en el título) y las borra al final.
"""
import asyncio
import os
import secrets
from datetime import datetime, timedelta, timezone

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")


def test_la_biblioteca_guarda_lista_busca_y_esconde_los_mails():
    from sqlalchemy import delete
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.models.escuadron_archivo import EscuadronArchivo as A
    from app.services import escuadron_archivo as ea

    marca = "zq" + secrets.token_hex(4)
    numero = 900_000 + secrets.randbelow(90_000)
    base = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)

    def fila(clave, tipo, titulo, minutos, **extra):
        return {"clave": clave, "tipo": tipo, "titulo": f"{titulo} {marca}", "texto": "", "url": "",
                "autores": "clara", "estado": "", "pr": None, "fecha": base + timedelta(minutes=minutos),
                "actualizado": base + timedelta(minutes=minutos), **extra}

    pr = fila(f"pr:{numero}", "pr", "🌙 La campanita", 0, estado="abierto", pr=numero,
              texto="Bruno lo programó. Ahora dice 100% de los avisos.", autores="bruno")
    commits = [fila(f"commit:{marca}-{i}", "commit", f"Cambio {i}", i, estado="abierto", pr=numero,
                    autores="bruno") for i in range(1, 3)]
    correos = [fila(f"correo:{marca}-{i}", "correo", f"Mail {i}", 10 + i, pr=numero if i < 3 else None,
                    texto=f"Cuerpo del mail {i}") for i in range(22)]

    async def prueba():
        motor = create_async_engine(URL, connect_args={"statement_cache_size": 0})
        sesiones = async_sessionmaker(motor, expire_on_commit=False)
        try:
            async with sesiones() as db:
                antes = (await ea.listar(db, ve=True))["resumen"]
                antes_local = (await ea.listar(db, ve=False))["resumen"]
                assert await ea.guardar(db, [pr, *commits, *correos]) == 25
                await db.commit()

            async with sesiones() as db:
                # De a 20, de lo más nuevo a lo más viejo.
                uno = await ea.listar(db, q=marca, pagina=1, ve=True)
                dos = await ea.listar(db, q=marca, pagina=2, ve=True)
                assert (uno["total"], uno["por_pagina"], len(uno["items"]), len(dos["items"])) == (25, 20, 20, 5)
                assert uno["items"][0]["clave"] == f"correo:{marca}-21"
                assert dos["items"][-1]["clave"] == f"pr:{numero}"
                assert dos["items"][-1]["resumen"] == "Bruno lo programó. Ahora dice 100% de los avisos."
                assert dos["items"][-1]["autores"] == ["bruno"] and dos["items"][-1]["pr"] == numero
                # Por tipo, y buscando en el texto.
                assert (await ea.listar(db, tipo="commit", q=marca, ve=True))["total"] == 2
                assert [i["clave"] for i in (await ea.listar(db, q="cuerpo del mail 7", ve=True))["items"]] == [
                    f"correo:{marca}-7"]
                # Los comodines se buscan como letras: «%» y «_» no reemplazan nada.
                assert (await ea.listar(db, q="programó%avisos", ve=True))["total"] == 0
                assert (await ea.listar(db, q="dice 100% de los", ve=True))["total"] >= 1
                assert (await ea.listar(db, q=f"_{marca}", ve=True))["total"] == 0
                # El resumen suma lo nuevo; un local no ve ni cuenta los mails.
                despues = (await ea.listar(db, ve=True))["resumen"]
                assert (despues["prs"] - antes["prs"], despues["cambios"] - antes["cambios"],
                        despues["correos"] - antes["correos"], despues["publicados"] - antes["publicados"]) == (
                    1, 2, 22, 0)
                local = await ea.listar(db, q=marca, ve=False)
                assert local["total"] == 3 and {i["tipo"] for i in local["items"]} == {"pr", "commit"}
                assert (await ea.listar(db, tipo="correo", q=marca, ve=False))["total"] == 0
                assert (await ea.listar(db, ve=False))["resumen"]["correos"] == antes_local["correos"] == 0
                assert await ea.total(db, False) + 22 <= await ea.total(db, True)

                # El detalle de un PR: sus cambios y sus mails (los mails, solo si los ve).
                detalle = await ea.item(db, f"pr:{numero}", True)
                assert detalle["texto"].startswith("Bruno lo programó")
                assert [c["clave"] for c in detalle["commits"]] == [c["clave"] for c in commits]
                assert [c["clave"] for c in detalle["correos"]] == [f"correo:{marca}-{i}" for i in range(3)]
                assert (await ea.item(db, f"pr:{numero}", False))["correos"] == []
                assert await ea.item(db, f"correo:{marca}-5", False) is None
                assert (await ea.item(db, f"correo:{marca}-5", True))["texto"] == "Cuerpo del mail 5"
                assert await ea.item(db, "pr:0", True) is None

            async with sesiones() as db:
                # La línea del índice de informes no le borra el cuerpo ni la hora justa al mail.
                indice = fila(f"correo:{marca}-5", "correo", "Mail 5 (del índice)", -600, pr=numero)
                await ea.guardar(db, [indice])
                # El PR se publicó: sus cambios también.
                await ea.guardar(db, [{**pr, "estado": "publicado"}])
                await db.commit()
            async with sesiones() as db:
                mail = await ea.item(db, f"correo:{marca}-5", True)
                assert mail["texto"] == "Cuerpo del mail 5"
                assert mail["fecha"] == (base + timedelta(minutes=15)).isoformat()
                assert (mail["titulo"], mail["pr"]) == (f"Mail 5 (del índice) {marca}", numero)
                detalle = await ea.item(db, f"pr:{numero}", True)
                assert detalle["estado"] == "publicado"
                assert {c["estado"] for c in detalle["commits"]} == {"publicado"}
                assert (await ea.listar(db, ve=True))["resumen"]["publicados"] - antes["publicados"] == 1
        finally:
            async with sesiones() as db:
                await db.execute(delete(A).where(A.titulo.like(f"%{marca}%")))
                await db.commit()
            await motor.dispose()

    asyncio.run(prueba())
