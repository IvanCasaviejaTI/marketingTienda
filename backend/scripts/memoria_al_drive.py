#!/usr/bin/env python3
"""Pasa al Drive la memoria de los agentes que quedó en la base (01/01/2027, una vez).

Ivan (31/12/2026): «Supabase va a desaparecer; todo lo que no sea Clientes VIP puede pasar al Drive». Desde este
cambio la memoria de los agentes vive en el Drive de las lechuzas («Memoria del Escuadrón/memoria.json»,
app/services/memoria_agentes.py) y la plataforma no lee ni escribe esas filas de agente_memoria. Esto copia las que
había, con el mismo código que usa el servidor (memoria_agentes.copiar_en) y **con su mismo número** (el que usan
las rutinas para retirarlas; las nuevas del Drive empiezan en 10.000, así no chocan).

**Clientes VIP no se toca:** las filas con ámbito «clientes_vip» ni se leen, y una de otro ámbito que hable de
Clientes VIP no se copia (se dice cuál y queda en la base). Se puede correr cuantas veces haga falta: lo que ya está
en el Drive (por número) no se pisa, así una nota que se retiró después no vuelve. Las filas quedan en la base como
respaldo hasta que se vaya Supabase (nadie las lee).

Uso, desde backend/, en la consola de Render (core-tienda-api → Shell: tiene DATABASE_URL y el permiso del Drive) o
como un job de Render con el mismo comando:

    python -m scripts.memoria_al_drive              # solo mira: qué hay en la base y qué falta en el Drive
    python -m scripts.memoria_al_drive --aplicar    # las copia y comprueba que quedaron
    python -m scripts.memoria_al_drive --medir      # cuánto tarda leer la memoria del Drive (solo lee)

En una PC, el permiso del Drive sale del archivo que deja autorizar_drive.py (--credenciales). Sin --aplicar no
escribe nada en ningún lado. El servidor ve lo copiado en un minuto (memoria_agentes.CACHE_S) o al toque si se
reinicia. Mejor fuera de las horas de las rutinas (de 19 a 1): así nadie anota mientras tanto.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import os
import re
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))
import drive_escuadron as de  # noqa: E402

# Clientes VIP ni se lee (se queda en la base, con sus rutas).
_CONSULTA = """
select id, agente, ambito, tema, texto, fuente, activo, created_at, updated_at
from agente_memoria where ambito <> 'clientes_vip' order by id
"""


def _cargar_entorno() -> str:
    try:
        from dotenv import load_dotenv
        load_dotenv(BACKEND / ".env")
    except ImportError:
        pass
    dsn = re.sub(r"^postgresql\+\w+://", "postgresql://", os.getenv("DATABASE_URL", "")).split("?")[0]
    # Lo que pide la configuración de la app para importarse (no se usa: el script no levanta el servidor ni cifra
    # nada). Solo si falta: en Render están las de verdad.
    os.environ.setdefault("APP_SECRET_KEY", "sin-usar-en-este-script")
    os.environ.setdefault("ENCRYPTION_KEY", base64.urlsafe_b64encode(bytes(32)).decode())
    os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://sin-usar@localhost/sin-usar")
    return dsn


def separar(filas: list[dict], memoria) -> tuple[list[dict], list[str]]:
    """Las notas que se copian y el porqué de las que no (Clientes VIP, alguien que no es del Escuadrón). Pura."""
    buenas, malas = [], []
    for f in filas:
        try:
            buenas.append(memoria.nota_de_fila(f))
        except ValueError as exc:
            malas.append(f"#{f.get('id')} ({f.get('agente')}, {f.get('ambito')}): {exc}")
    return buenas, malas


def _conectar(credenciales: str):
    try:
        return de.Drive.conectar(Path(credenciales))
    except de.SinConectar as e:
        print(f"Sin el permiso del Drive: {e}")
        return None


def _en_el_drive(drive, memoria) -> dict[int, dict]:
    """Las notas que ya hay en el Drive, por número (leídas recién, no de memoria). SinMemoria si está rota."""
    _, _, datos = memoria._bajar(drive)
    try:
        return {n["id"]: n for n in memoria.leer_archivo(datos)["notas"]}
    except ValueError:
        raise memoria.SinMemoria(memoria.ROTA) from None


def medir(drive, memoria, veces: int = 5) -> int:
    """Cuánto tarda leer la memoria: la primera vez (el permiso, la carpeta, el archivo y lo que tiene) y las demás
    (solo lo que tiene, como el servidor cuando ya sabe dónde está). Solo lee."""
    memoria.olvidar()
    t0 = time.perf_counter()
    raiz, archivo, datos = memoria._bajar(drive)
    primera = (time.perf_counter() - t0) * 1000
    if not archivo:
        print(f"Todavía no hay memoria en el Drive (la carpeta {'está' if raiz else 'no está'}). Mirar: {primera:.0f} ms.")
        return 0
    notas = memoria.leer_archivo(datos)["notas"]
    tiempos = []
    for _ in range(veces):
        t = time.perf_counter()
        memoria.leer_archivo(drive.leer(archivo))
        tiempos.append((time.perf_counter() - t) * 1000)
    tiempos.sort()
    print(f"La memoria: {len(notas)} notas ({sum(n['activo'] for n in notas)} activas), {len(datos) / 1024:.1f} KB.")
    print(f"Leerla la primera vez (permiso + carpeta + archivo): {primera:.0f} ms.")
    print(f"Leerla de nuevo ({veces} veces): mediana {tiempos[len(tiempos) // 2]:.0f} ms, "
          f"la mejor {tiempos[0]:.0f} ms, la peor {tiempos[-1]:.0f} ms.")
    return 0


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Pasa al Drive la memoria de los agentes que quedó en la base")
    ap.add_argument("--aplicar", action="store_true", help="copiarlas de verdad (si no, solo mira)")
    ap.add_argument("--medir", action="store_true", help="solo medir cuánto tarda leer la memoria del Drive")
    ap.add_argument("--credenciales", default=str(de.CREDENCIALES),
                    help="el archivo que deja autorizar_drive.py (si no están las variables DRIVE_ESCUADRON_*)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    dsn = _cargar_entorno()
    if not dsn and not a.medir:
        print("ERROR: falta DATABASE_URL (en la consola de Render ya está)")
        return 1
    from app.services import memoria_agentes as memoria

    if a.medir:
        drive = _conectar(a.credenciales)
        return medir(drive, memoria) if drive else 1

    import asyncpg

    conn = await asyncpg.connect(dsn, timeout=30, statement_cache_size=0)  # el pooler de Supabase no acepta sentencias preparadas
    try:
        filas = [dict(f) for f in await conn.fetch(_CONSULTA)]
        vip = await conn.fetchval("select count(*) from agente_memoria where ambito = 'clientes_vip'")
    finally:
        await conn.close()
    buenas, malas = separar(filas, memoria)
    print(f"En la base hay {len(filas)} nota(s) de la memoria de los agentes (sin Clientes VIP; esas, {vip}, se "
          "quedan en la base y no se tocan).")
    for m in malas:
        print(f"  no se copia: {m}")
    drive = _conectar(a.credenciales)
    hay: dict[int, dict] = {}
    if drive:
        try:
            hay = _en_el_drive(drive, memoria)
        except memoria.SinMemoria as exc:
            print(f"No se puede seguir: {exc}. Volvé a una versión anterior de memoria.json en el Drive.")
            return 1
    for n in buenas:
        estado = "ya está" if n["id"] in hay else "falta  "
        print(f"  {estado}  #{n['id']}  {n['agente']} · {n['ambito']}{'' if n['activo'] else ' (retirada)'}  "
              f"«{n['tema']}»")
    faltan = [n for n in buenas if n["id"] not in hay]
    if not a.aplicar:
        print(f"\nNo se tocó nada. Faltan {len(faltan)} en el Drive"
              + ("" if drive else " (sin el permiso del Drive no sé cuáles ya están)")
              + ". Para copiarlas: --aplicar")
        return 0
    if not drive:
        return 1
    if faltan:
        r = memoria.copiar_en(drive, buenas)
        print(f"Copiadas {r['copiadas']} (ya estaban {r['ya_estaban']}); en el Drive hay {r['total']} notas.")
    # Se comprueba leyendo de nuevo del Drive: que estén todas, con su número y su texto.
    memoria._olvidar_ids()
    hay = _en_el_drive(drive, memoria)
    quedaron = [n for n in buenas if n["id"] in hay and hay[n["id"]].get("texto") == n["texto"]]
    print(f"En el Drive («{memoria.RAIZ_DRIVE}/{memoria.ARCHIVO}»): {len(quedaron)} de {len(buenas)}.")
    return 0 if len(quedaron) == len(buenas) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
