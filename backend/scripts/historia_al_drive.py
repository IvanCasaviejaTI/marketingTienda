"""La primera mudanza de la historia al Drive (etapa 2a de «los archivos al Drive», 31/12/2026).

Ivan: «Supabase va a desaparecer. Todo lo que no sea Clientes VIP puede pasar al Drive». Desde esta etapa el servidor
lleva cada noche lo que pasa la ventana de cada tabla (app/services/historia.py); esto hace la primera vez, la grande,
y al final devuelve el lugar a la base. Plan y números: docs/ARCHIVOS_AL_DRIVE.md.

Por defecto NO cambia nada: dice, por tabla, desde cuándo se queda en la base, cuántas filas y cuántos MB se irían y
cuánto ocupa hoy cada tabla. Con --aplicar, mueve (mes por mes: sube el archivo, lo baja y lo comprueba, y recién ahí
borra esas filas de la base). Se puede cortar y volver a correr: sigue desde donde quedó.

    --solo notificaciones,precios     solo esas (notificaciones, precios, uso_de_ia, auditoria, salud)
    --tope 20000                      a lo sumo tantas filas por tabla en esta corrida (para probar con poco)
    --compactar                       al final, VACUUM FULL de las tablas de las que se borró algo (traba cada una
                                      unos segundos, con SKIP_LOCKED: si está en uso, reintenta y si no, la deja)
    --compactar-solo audit_logs,...   solo compacta esas tablas (de las de la historia), sin mover nada

Uso, desde backend/, en la consola de Render (core-tienda-api → Shell: tiene DATABASE_URL y el permiso del Drive):

    python -m scripts.historia_al_drive                          # qué haría
    python -m scripts.historia_al_drive --aplicar --tope 2000    # una prueba chica
    python -m scripts.historia_al_drive --aplicar --compactar    # todo, y devuelve el lugar
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import almacen, historia  # noqa: E402

MB = 1024 * 1024
TABLAS = {h.tabla for h in historia.HISTORIAS}


async def tamanos(tablas: list[str]) -> dict[str, int]:
    """Lo que ocupa cada tabla (con índices y TOAST), en bytes."""
    from sqlalchemy import text  # noqa: PLC0415

    from app.core.database import AsyncSessionLocal  # noqa: PLC0415

    async with AsyncSessionLocal() as db:
        return {t: int((await db.execute(text("SELECT pg_total_relation_size(CAST(:t AS regclass))"),
                                         {"t": t})).scalar_one()) for t in tablas if t in TABLAS}


async def compactar(tablas: list[str], avisar=print) -> dict:
    """VACUUM FULL con SKIP_LOCKED (espacio.compactar_en_segundo_plano: espera a que nadie vea lo borrado y reintenta
    si la tabla está en uso), solo de las tablas de la historia."""
    from app.services import espacio  # noqa: PLC0415

    elegidas = [t for t in tablas if t in TABLAS]
    hecho = await espacio.compactar_en_segundo_plano(elegidas)
    for tabla, r in hecho.items():
        if r is None:
            avisar(f"{tabla}: no se pudo compactar ahora (estaba en uso): volvé a correr --compactar-solo {tabla}")
        else:
            avisar(f"compactada {tabla}: {r[0] / MB:.2f} MB → {r[1] / MB:.2f} MB")
    return hecho


def elegir(solo: str | None) -> list[str]:
    if not solo:
        return [h.corto for h in historia.HISTORIAS]
    nombres = [s.strip() for s in solo.split(",") if s.strip()]
    malos = [n for n in nombres if n not in historia.POR_NOMBRE]
    if malos:
        raise SystemExit(f"No conozco {', '.join(malos)}: son {', '.join(historia.POR_NOMBRE)}")
    return nombres


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Lleva al Drive la historia vieja de las tablas que solo crecen.")
    ap.add_argument("--aplicar", action="store_true", help="mover de verdad")
    ap.add_argument("--solo", help="notificaciones, precios, uso_de_ia, auditoria o salud, separadas por coma")
    ap.add_argument("--tope", type=int, help="a lo sumo tantas filas por tabla")
    ap.add_argument("--compactar", action="store_true", help="al final, VACUUM FULL de las tablas de las que se borró")
    ap.add_argument("--compactar-solo", help="solo compactar esas tablas (sin mover)")
    args = ap.parse_args(argv)

    if args.compactar_solo:
        malas = [t for t in args.compactar_solo.split(",") if t.strip() and t.strip() not in TABLAS]
        if malas:
            raise SystemExit(f"Solo se compactan las de la historia: {', '.join(sorted(TABLAS))}")
        await compactar([t.strip() for t in args.compactar_solo.split(",") if t.strip()])
        return 0

    elegidas = elegir(args.solo)
    antes = await tamanos([historia.POR_NOMBRE[c].tabla for c in elegidas])
    for tabla, n in antes.items():
        print(f"{tabla}: ocupa {n / MB:.2f} MB")
    alm = None
    if args.aplicar:
        if not historia.encendida():
            print("HISTORIA_EN_DRIVE=0: está apagada (sacala o ponela en 1 para mover).")
            return 2
        alm = almacen.preparar_para_un_script()
        if alm is None:
            print("No hay permiso del Drive del Escuadrón (DRIVE_ESCUADRON_REFRESH_TOKEN o el archivo de "
                  "autorizar_drive.py): no se puede mover nada.")
            return 2

    async def trabajo():
        return await historia.mover_todo(alm, solo=elegidas, aplicar=args.aplicar, tope=args.tope, avisar=print)

    resultados = await historia._con_candado(trabajo) if args.aplicar else await trabajo()
    if resultados is None:
        print("Hay otra mudanza corriendo (la de la noche): probá en un rato.")
        return 1
    fallaron = sum(r["fallaron"] for r in resultados)
    if args.aplicar:
        print(f"Listo: {sum(r['borradas'] for r in resultados)} filas al Drive y borradas de la base; "
              f"{fallaron} mes(es) no se pudieron (volvé a correrlo: sigue desde donde quedó).")
        if args.compactar:
            await compactar([r["tabla"] for r in resultados if r["borradas"]])
        despues = await tamanos(list(antes))
        for tabla in antes:
            print(f"{tabla}: {antes[tabla] / MB:.2f} MB → {despues[tabla] / MB:.2f} MB"
                  + ("" if args.compactar else " (sin --compactar el lugar queda adentro de la tabla)"))
    return 1 if fallaron else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
