#!/usr/bin/env python3
"""Pasa al Drive las lecciones que quedaron en la base (31/12/2026, una vez).

Ivan: «me gustaría que no la estés guardando en Supabase. Guardala directamente en el drive y utilizá la del drive.
No utilices Supabase, porque Supabase va a desaparecer». Desde ese día la biblioteca del Escuadrón vive solo en el
Drive de las lechuzas (app/services/biblioteca.py) y la plataforma no mira las filas de tipo «leccion» de
escuadron_archivo. Las que se guardaron entre el 30 y el 31/12 (PR #320) se pasan con esto, con el mismo código que
usa el servidor (biblioteca.guardar_en): un archivo por lección en «Biblioteca del Escuadrón/<Nombre>/» (si ya estaba
la copia de antes, se usa esa) y el índice. Se puede correr cuantas veces haga falta: la misma clave se pisa.

    python scripts/lecciones_al_drive.py                     # solo mira: qué hay en la base y qué falta en el Drive
    python scripts/lecciones_al_drive.py --aplicar           # las copia al Drive
    python scripts/lecciones_al_drive.py --aplicar --borrar-de-la-base
                                                             # y borra de la base las que quedaron en el Drive
    python scripts/lecciones_al_drive.py --medir             # cuánto tarda leer el índice del Drive (solo lee)

Lee la base de DATABASE_URL (o del .env del backend) y el permiso del Drive de las variables DRIVE_ESCUADRON_* o, en
una PC, del archivo que deja autorizar_drive.py (--credenciales). Sin --aplicar no escribe nada en ningún lado. El
servidor ve lo copiado en un minuto (biblioteca.CACHE_S) o al toque si se reinicia.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))
import drive_escuadron as de  # noqa: E402

TANDA = 20   # cuántas por vez (el índice se escribe después de cada tanda: si algo se corta, lo hecho queda)

_CONSULTA = """
select clave, titulo, texto, url, autores, estado, fecha, actualizado
from escuadron_archivo where tipo = 'leccion' order by fecha
"""


def _cargar_entorno() -> str:
    try:
        from dotenv import load_dotenv
        load_dotenv(BACKEND / ".env")
    except ImportError:
        pass
    # Lo que pide la configuración de la app para importarse (no se usa: el script no levanta el servidor).
    for clave in ("APP_SECRET_KEY", "ENCRYPTION_KEY"):
        os.environ.setdefault(clave, "sin-usar-en-este-script")
    return re.sub(r"^postgresql\+\w+://", "postgresql://", os.getenv("DATABASE_URL", "")).split("?")[0]


def separar(filas: list[dict], biblioteca) -> tuple[list[dict], list[str]]:
    """Las que se pueden pasar y el porqué de las que no (una clave que no es de lección o alguien que no es del
    Escuadrón). Pura."""
    from app.services import escuadron

    buenas, malas = [], []
    for f in filas:
        partes = biblioteca.partes_de_la_clave(f.get("clave"))
        if not partes:
            malas.append(f"{f.get('clave')}: la clave no es de una lección")
        elif (f.get("autores") or partes[0]) not in escuadron.POR_CLAVE:
            malas.append(f"{f.get('clave')}: «{f.get('autores')}» no es del Escuadrón")
        else:
            buenas.append({**f, "autores": f.get("autores") or partes[0], "estado": f.get("estado") or "estudio"})
    return buenas, malas


def _conectar(credenciales: str):
    try:
        return de.Drive.conectar(Path(credenciales))
    except de.SinConectar as e:
        print(f"Sin el permiso del Drive: {e}")
        return None


def medir(drive, biblioteca, veces: int = 5) -> int:
    """Cuánto tarda leer el índice: la primera vez (el permiso, la carpeta, el índice y lo que tiene) y las demás
    (solo lo que tiene, como el servidor cuando ya sabe dónde está). Solo lee."""
    biblioteca.olvidar_estante()
    t0 = time.perf_counter()
    raiz, archivo, datos = biblioteca._bajar(drive)
    primera = (time.perf_counter() - t0) * 1000
    if not archivo:
        print(f"Todavía no hay índice en el Drive (la carpeta {'está' if raiz else 'no está'}). Leerlo: {primera:.0f} ms.")
        return 0
    lecciones = biblioteca.leer_indice(datos)["lecciones"]
    tiempos = []
    for _ in range(veces):
        t = time.perf_counter()
        biblioteca.leer_indice(drive.leer(archivo))
        tiempos.append((time.perf_counter() - t) * 1000)
    tiempos.sort()
    print(f"El índice: {len(lecciones)} lecciones, {len(datos) / 1024:.1f} KB.")
    print(f"Leerlo la primera vez (permiso + carpeta + índice): {primera:.0f} ms.")
    print(f"Leerlo de nuevo ({veces} veces): mediana {tiempos[len(tiempos) // 2]:.0f} ms, "
          f"la mejor {tiempos[0]:.0f} ms, la peor {tiempos[-1]:.0f} ms.")
    t = time.perf_counter()
    for _ in range(1000):
        biblioteca.filtrar(lecciones, agente="ramiro", q="foco")
    print(f"Filtrar en memoria (lo que hace cada pedido mientras dura la memoria): "
          f"{(time.perf_counter() - t):.3f} ms por pedido.")
    return 0


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Pasa al Drive las lecciones que quedaron en la base")
    ap.add_argument("--aplicar", action="store_true", help="copiarlas de verdad (si no, solo mira)")
    ap.add_argument("--borrar-de-la-base", action="store_true",
                    help="con --aplicar: borrar de la base las que ya están en el índice del Drive")
    ap.add_argument("--medir", action="store_true", help="solo medir cuánto tarda leer el índice del Drive")
    ap.add_argument("--credenciales", default=str(de.CREDENCIALES),
                    help="el archivo que deja autorizar_drive.py (si no están las variables DRIVE_ESCUADRON_*)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if a.borrar_de_la_base and not a.aplicar:
        print("--borrar-de-la-base va con --aplicar (primero se copian).")
        return 2
    dsn = _cargar_entorno()
    from app.services import biblioteca

    if a.medir:
        drive = _conectar(a.credenciales)
        return medir(drive, biblioteca) if drive else 1
    if not dsn:
        print("ERROR: falta DATABASE_URL")
        return 1

    import asyncpg

    conn = await asyncpg.connect(dsn, timeout=30, statement_cache_size=0)  # el pooler de Supabase no acepta sentencias preparadas
    try:
        filas = [dict(f) for f in await conn.fetch(_CONSULTA)]
        buenas, malas = separar(filas, biblioteca)
        print(f"En la base hay {len(filas)} lección(es) de antes del 31/12.")
        for m in malas:
            print(f"  no se pasa: {m}")
        drive = _conectar(a.credenciales)
        en_el_drive: set[str] = set()
        if drive:
            _, _, datos = biblioteca._bajar(drive)
            en_el_drive = {e["clave"] for e in biblioteca.leer_indice(datos)["lecciones"]}
        for f in buenas:
            print(f"  {'ya está' if f['clave'] in en_el_drive else 'falta  '}  {f['clave']}  «{f['titulo']}»")
        faltan = [f for f in buenas if f["clave"] not in en_el_drive]
        if not a.aplicar:
            print(f"\nNo se tocó nada. Faltan {len(faltan)} en el Drive"
                  + ("" if drive else " (sin el permiso del Drive no sé cuáles ya están)")
                  + ". Para copiarlas: --aplicar")
            return 0
        if not drive:
            return 1
        # Se pasan todas (las que ya están se pisan con lo de la base, que es lo mismo): así queda la copia de antes
        # con sus propiedades y en el índice.
        for i in range(0, len(buenas), TANDA):
            tanda = buenas[i:i + TANDA]
            r = biblioteca.guardar_en(drive, tanda)
            print(f"Copiadas {i + len(tanda)} de {len(buenas)} ({r['carpeta']})")
        _, _, datos = biblioteca._bajar(drive)
        en_el_drive = {e["clave"] for e in biblioteca.leer_indice(datos)["lecciones"]}
        quedaron = [f["clave"] for f in buenas if f["clave"] in en_el_drive]
        print(f"En el índice del Drive: {len(quedaron)} de {len(buenas)}.")
        if a.borrar_de_la_base and quedaron:
            r = await conn.execute("delete from escuadron_archivo where tipo = 'leccion' and clave = any($1::varchar[])",
                                   quedaron)
            print(f"Borradas de la base: {r.split()[-1]} (solo las que quedaron en el Drive).")
        return 0 if len(quedaron) == len(buenas) else 1
    finally:
        await conn.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
