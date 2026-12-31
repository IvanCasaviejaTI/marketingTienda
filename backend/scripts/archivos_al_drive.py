"""Copia al Drive los archivos que todavía están en la base (etapa 1 de «los archivos al Drive», 31/12/2026).

Ivan: «Supabase va a desaparecer. Todo lo que no sea Clientes VIP puede pasar al Drive sin problemas». Desde esta
etapa lo nuevo ya sube solo (app/services/almacen.py); esto lleva lo de antes. Plan: docs/ARCHIVOS_AL_DRIVE.md.

Para cada tabla de TABLAS, las filas cuya columna todavía tiene los bytes (no una referencia):

1. se suben al Drive con una clave fija (la de la fila: «Facturación/2026-11/facturacion-12-Factura.pdf»);
2. se bajan de nuevo y se comparan con lo de la base (tamaño y SHA-256);
3. recién ahí la columna pasa a guardar la referencia, si la fila no cambió mientras tanto (md5).

Una fila por vez, cada una en su transacción: se puede cortar y volver a correr. Lo ya copiado es una referencia y
no se vuelve a tocar; si una corrida se cortó entre subir y anotar, la clave fija encuentra el archivo que ya estaba
en el Drive y no sube otro. Entre fila y fila hay una pausa (--pausa, 0,35 s): el Drive aguanta unas 3 escrituras
por segundo sostenidas por cuenta.

Por defecto NO cambia nada: dice cuántas filas y cuántos MB copiaría. Con --aplicar, copia.

    --solo facturacion,fotos      solo esas tablas (facturacion, fotos, plantillas, adjuntos, colocacion)
    --tope 100                    a lo sumo tantas filas por tabla en esta corrida
    --compactar                   al final, VACUUM FULL de las tablas tocadas (el lugar vuelve a la base;
                                  traba cada tabla unos segundos, con SKIP_LOCKED: si está en uso, la deja)
    --huerfanos                   en vez de copiar: lo que está en el Drive y ninguna fila nombra (lo que se fue en
                                  cascada con su tarea, o una subida que no llegó a anotarse), de más de una hora;
                                  con --aplicar, lo borra

Los resultados de las cenefas no se copian: se borran solos a las 24 horas (CENEFAS_RETENCION_HORAS).

Uso, desde backend/, en la consola de Render (tiene DATABASE_URL y el permiso del Drive) o en una PC con el permiso
de autorizar_drive.py:

    python -m scripts.archivos_al_drive                       # qué haría
    python -m scripts.archivos_al_drive --aplicar             # copia todo
    python -m scripts.archivos_al_drive --aplicar --compactar # y devuelve el lugar
    python -m scripts.archivos_al_drive --huerfanos           # qué sobra en el Drive
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import almacen  # noqa: E402

PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


@dataclass(frozen=True)
class Tabla:
    corto: str
    tabla: str
    pk: str
    columna: str
    area: str
    nombre_sql: str      # el nombre del archivo, en SQL
    tipo_sql: str        # el tipo, en SQL
    fecha_sql: str = "created_at"


# Por nombre fijo, nunca algo que venga de afuera (van tal cual en el SQL).
TABLAS = (
    Tabla("facturacion", "facturacion_documentos", "id", "file_bytes", almacen.FACTURACION,
          "filename", "content_type"),
    Tabla("fotos", "fotos_de_cadenas", "url_hash", "jpeg", almacen.FOTOS_DE_CADENAS,
          "url_hash || '.jpg'", "'image/jpeg'"),
    Tabla("plantillas", "cenefa_templates_v2", "id", "source_pptx", almacen.CENEFAS_PLANTILLAS,
          "name || '.pptx'", f"'{PPTX}'"),
    Tabla("adjuntos", "calendario_adjuntos", "id", "datos", almacen.CALENDARIO_ADJUNTOS,
          "nombre", "tipo_mime"),
    Tabla("colocacion", "colocacion_fotos", "id", "datos", almacen.COLOCACION,
          "'local-' || local_id", "tipo"),
)
# Donde también puede haber referencias (para los huérfanos): las de TABLAS y los resultados de las cenefas.
# Desde la 0143 (lo aprobado al Drive), también los originales de las entregas: el de cada suelta y el ZIP. Sin
# estas dos, el barrido los daría por huérfanos y los borraría.
CON_REFERENCIAS = [(t.tabla, t.columna) for t in TABLAS] + [
    ("cenefa_jobs", "result_bytes"), ("calendario_version_archivos", "original"), ("calendario_version_zips", "datos"),
]
POR_NOMBRE = {t.corto: t for t in TABLAS}
MB = 1024 * 1024


def clave_fija(t: Tabla, pk: str, nombre: str | None, fecha: datetime | None) -> str:
    """La misma clave para la misma fila en cada corrida (el mes es el de la fila). Pura."""
    unico = f"{t.corto}-{pk}"[:72]
    return almacen.armar_clave(t.area, unico, nombre, cuando=fecha or datetime(2026, 1, 1, tzinfo=timezone.utc))


def md5(datos: bytes) -> str:
    return hashlib.md5(datos).hexdigest()  # noqa: S324  (para ver si la fila cambió, no para seguridad)


# --------------------------------------------------------------------------- la base

async def plan(db, t: Tabla) -> dict:
    """Cuántas filas tiene la tabla, cuántas ya son referencias y cuáles faltan (sin leer los archivos)."""
    from sqlalchemy import text  # noqa: PLC0415

    filas = (await db.execute(text(
        f"SELECT CAST({t.pk} AS text), octet_length({t.columna}) FROM {t.tabla} "
        f"WHERE {t.columna} IS NOT NULL ORDER BY 1"
    ))).all()
    chicas = [pk for pk, n in filas if n < almacen.TOPE_REFERENCIA]
    ya: set[str] = set()
    if chicas:
        for pk, valor in (await db.execute(text(
            f"SELECT CAST({t.pk} AS text), {t.columna} FROM {t.tabla} "
            f"WHERE octet_length({t.columna}) < {almacen.TOPE_REFERENCIA}"
        ))).all():
            if almacen.es_referencia(valor):
                ya.add(pk)
    faltan = [(pk, n) for pk, n in filas if pk not in ya]
    return {"filas": len(filas), "ya": len(ya), "faltan": faltan, "mb": sum(n for _, n in faltan) / MB}


async def una_fila(db, t: Tabla, pk: str):
    from sqlalchemy import text  # noqa: PLC0415

    return (await db.execute(text(
        f"SELECT {t.columna}, {t.nombre_sql}, {t.tipo_sql}, {t.fecha_sql} FROM {t.tabla} "
        f"WHERE CAST({t.pk} AS text) = :pk"
    ), {"pk": pk})).first()


async def anotar(db, t: Tabla, pk: str, referencia: bytes, huella_md5: str) -> bool:
    """La columna pasa a la referencia si la fila sigue igual que cuando se leyó. True si quedó."""
    from sqlalchemy import text  # noqa: PLC0415

    r = await db.execute(text(
        f"UPDATE {t.tabla} SET {t.columna} = :ref WHERE CAST({t.pk} AS text) = :pk AND md5({t.columna}) = :md5"
    ), {"ref": referencia, "pk": pk, "md5": huella_md5})
    await db.commit()
    return (r.rowcount or 0) == 1


# --------------------------------------------------------------------------- copiar

async def copiar_tabla(alm: almacen.Almacen, t: Tabla, aplicar: bool, tope: int | None, pausa: float,
                       avisar=print) -> dict:
    from app.core.database import AsyncSessionLocal  # noqa: PLC0415

    async with AsyncSessionLocal() as db:
        p = await plan(db, t)
    pendientes = p["faltan"][:tope] if tope else p["faltan"]
    avisar(f"{t.tabla}: {p['filas']} filas con archivo, {p['ya']} ya en el Drive, {len(p['faltan'])} por copiar "
           f"({p['mb']:.2f} MB)" + ("" if aplicar else " — sin --aplicar no se copia nada"))
    hecho = {"tabla": t.tabla, "copiadas": 0, "ya_estaban_en_el_drive": 0, "cambiaron": 0, "fallaron": 0,
             "mb": 0.0, "segundos": 0.0}
    if not aplicar:
        return hecho
    inicio = time.monotonic()
    for i, (pk, _) in enumerate(pendientes):
        try:
            async with AsyncSessionLocal() as db:
                fila = await una_fila(db, t, pk)
                if fila is None or fila[0] is None or almacen.es_referencia(fila[0]):
                    continue
                datos, nombre, tipo, fecha = bytes(fila[0]), fila[1], fila[2], fila[3]
                clave = clave_fija(t, pk, nombre, fecha)
                referencia, subio = await asyncio.to_thread(alm.copiar, clave, datos, tipo or "application/octet-stream")
                # Se baja de verdad del Drive (sin la memoria) y se compara: bajar tira si no coincide.
                await asyncio.to_thread(alm.bajar, almacen.referencia_de(referencia))
                if await anotar(db, t, pk, referencia, md5(datos)):
                    hecho["copiadas"] += 1
                    hecho["ya_estaban_en_el_drive"] += 0 if subio else 1
                    hecho["mb"] += len(datos) / MB
                else:
                    hecho["cambiaron"] += 1
        except Exception as exc:  # noqa: BLE001  (sigue con la próxima; la corrida que viene la reintenta)
            hecho["fallaron"] += 1
            avisar(f"  {t.tabla} {pk}: no se copió ({almacen._motivo(exc)})")
        if (i + 1) % 50 == 0:
            avisar(f"  {t.tabla}: {i + 1} de {len(pendientes)}")
        if pausa:
            await asyncio.sleep(pausa)
    hecho["mb"] = round(hecho["mb"], 2)
    hecho["segundos"] = round(time.monotonic() - inicio, 1)
    avisar(f"  {t.tabla}: {hecho}")
    return hecho


async def compactar(tablas: list[str], avisar=print) -> None:
    """VACUUM FULL con SKIP_LOCKED, como espacio.compactar, para las tablas de TABLAS (nombres fijos)."""
    from sqlalchemy import text  # noqa: PLC0415

    from app.core.database import engine  # noqa: PLC0415

    medir = text("SELECT pg_total_relation_size(CAST(:t AS regclass))")
    for tabla in tablas:
        if tabla not in {t.tabla for t in TABLAS}:
            continue
        async with engine.connect() as conn:
            conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
            antes = (await conn.execute(medir, {"t": tabla})).scalar_one()
            await conn.execute(text(f'VACUUM (FULL, SKIP_LOCKED) "{tabla}"'))
            despues = (await conn.execute(medir, {"t": tabla})).scalar_one()
        avisar(f"compactada {tabla}: {antes / MB:.2f} MB → {despues / MB:.2f} MB")


# --------------------------------------------------------------------------- huérfanos

def huerfanos(en_el_drive: list[dict], nombrados: set[str], ahora: datetime,
              margen: timedelta = timedelta(hours=1)) -> list[dict]:
    """Lo del Drive que ninguna fila nombra y tiene más de `margen` (una subida de recién puede no estar anotada
    todavía). Pura."""
    out = []
    for f in en_el_drive:
        if f["id"] in nombrados:
            continue
        try:
            creado = datetime.fromisoformat(str(f.get("creado") or "").replace("Z", "+00:00"))
        except ValueError:
            creado = None
        if creado is not None and ahora - creado < margen:
            continue
        out.append(f)
    return out


async def ids_nombrados() -> set[str]:
    from sqlalchemy import text  # noqa: PLC0415

    from app.core.database import AsyncSessionLocal  # noqa: PLC0415

    ids: set[str] = set()
    async with AsyncSessionLocal() as db:
        for tabla, columna in CON_REFERENCIAS:
            for (valor,) in (await db.execute(text(
                f"SELECT {columna} FROM {tabla} WHERE octet_length({columna}) < {almacen.TOPE_REFERENCIA}"
            ))).all():
                ref = almacen.referencia_de(valor)
                if ref is not None:
                    ids.add(ref.id)
    return ids


async def barrer(alm: almacen.Almacen, aplicar: bool, avisar=print) -> dict:
    nombrados = await ids_nombrados()
    en_el_drive = await asyncio.to_thread(alm.donde.todos)
    sobran = huerfanos(en_el_drive, nombrados, datetime.now(timezone.utc))
    mb = sum(f.get("n") or 0 for f in sobran) / MB
    avisar(f"En el Drive: {len(en_el_drive)} archivos del almacén; nombrados en la base: {len(nombrados)}; "
           f"huérfanos de más de una hora: {len(sobran)} ({mb:.2f} MB)" + ("" if aplicar else " — sin --aplicar no se borra nada"))
    borrados = 0
    if aplicar:
        for f in sobran:
            try:
                await asyncio.to_thread(alm.donde.borrar, f["id"])
                borrados += 1
            except Exception as exc:  # noqa: BLE001
                avisar(f"  no se borró {f.get('nombre')}: {almacen._motivo(exc)}")
    return {"en_el_drive": len(en_el_drive), "nombrados": len(nombrados), "huerfanos": len(sobran),
            "borrados": borrados, "mb": round(mb, 2)}


# --------------------------------------------------------------------------- main

def elegir(solo: str | None) -> list[Tabla]:
    if not solo:
        return list(TABLAS)
    nombres = [s.strip() for s in solo.split(",") if s.strip()]
    malos = [n for n in nombres if n not in POR_NOMBRE]
    if malos:
        raise SystemExit(f"No conozco {', '.join(malos)}: las tablas son {', '.join(POR_NOMBRE)}")
    return [POR_NOMBRE[n] for n in nombres]


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Copia al Drive los archivos que todavía están en la base.")
    ap.add_argument("--aplicar", action="store_true", help="copiar (o, con --huerfanos, borrar) de verdad")
    ap.add_argument("--solo", help="facturacion, fotos, plantillas, adjuntos o colocacion, separadas por coma")
    ap.add_argument("--tope", type=int, help="a lo sumo tantas filas por tabla")
    ap.add_argument("--pausa", type=float, default=0.35, help="segundos entre fila y fila (0,35)")
    ap.add_argument("--compactar", action="store_true", help="al final, VACUUM FULL de las tablas tocadas")
    ap.add_argument("--huerfanos", action="store_true", help="lo que sobra en el Drive (con --aplicar, lo borra)")
    args = ap.parse_args(argv)

    alm = almacen.preparar_para_un_script()
    if alm is None:
        print("No hay permiso del Drive del Escuadrón (DRIVE_ESCUADRON_REFRESH_TOKEN o el archivo de "
              "autorizar_drive.py): no se puede copiar ni barrer.")
        return 2
    if args.huerfanos:
        print(await barrer(alm, args.aplicar))
        return 0
    resultados = [await copiar_tabla(alm, t, args.aplicar, args.tope, args.pausa) for t in elegir(args.solo)]
    if args.aplicar and args.compactar:
        await compactar([r["tabla"] for r in resultados if r["copiadas"]])
    fallaron = sum(r["fallaron"] for r in resultados)
    if args.aplicar:
        print(f"Listo: {sum(r['copiadas'] for r in resultados)} copiadas "
              f"({sum(r['mb'] for r in resultados):.2f} MB), {sum(r['cambiaron'] for r in resultados)} cambiaron "
              f"mientras tanto, {fallaron} no se pudieron (volvé a correrlo: sigue desde donde quedó).")
    return 1 if fallaron else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
