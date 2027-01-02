"""Lo aprobado ANTES de «lo aprobado, al Drive» (0143, 01/01/2027), a «Materiales aprobados» del Drive del Escuadrón.

Ivan (31/12/2026): «Cuando nosotros aprobamos una imagen, que se guarde automáticamente en el Drive». Desde la 0143
lo nuevo se guarda solo al aprobarlo (app/services/aprobados_drive.py); esto busca lo que se aprobó antes y todavía no
tiene su fila en calendario_aprobados_drive: imagen por imagen, lo que quedó «Aprobada» en un envío decidido; de la
forma de antes, todo lo de un envío aprobado. Diseño: docs/APROBADOS_AL_DRIVE.md.

Qué se guarda (decisión del diseño):
- Lo que salió de un ZIP guardado: sí (el ZIP es el original).
- Una imagen suelta con su original (entregada desde la 0143): sí.
- Una imagen suelta de antes: solo hay la vista previa de 1600 px (el servidor no recibía el original). NO se guarda:
  se lista (acción, tarjeta, archivo) para pedirle el original a la agencia, y con --aplicar queda anotada «sin el
  original» (la tarjeta lo dice). Una vista previa achicada en la carpeta de lo aprobado se termina publicando por
  error. Con --con-vistas-previas se guarda igual, con « (vista previa)» en el nombre.
- Un envío de antes del 02/12/2026 no tiene sus archivos anotados: no se puede guardar solo (se cuenta).

Por defecto NO cambia nada: dice qué haría. Con --aplicar anota y pasa al Drive (de a un archivo; se puede cortar y
volver a correr: lo anotado no se repite y lo que falta sigue).

    --aplicar              anotar y guardar en el Drive
    --con-vistas-previas   las sueltas de antes, con su vista previa (y las que ya estaban anotadas «sin el original»)
    --reintentar           lo que quedó «fallido» (8 intentos) vuelve a la fila

Uso, desde backend/, en la consola de Render (core-tienda-api → Shell: tiene DATABASE_URL y el permiso del Drive):

    python -m scripts.aprobados_al_drive               # qué haría
    python -m scripts.aprobados_al_drive --aplicar     # lo guarda
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select, update  # noqa: E402

from app.models.aprobados_drive import CalendarioAprobadoDrive  # noqa: E402
from app.models.calendario import CalendarioBarra, CalendarioTarea  # noqa: E402
from app.models.entregas import (  # noqa: E402
    CalendarioVersion, CalendarioVersionArchivo, CalendarioVersionImagen, CalendarioVersionZip,
)
from app.services import aprobados_drive as ap  # noqa: E402
from app.services import almacen, sin_accion  # noqa: E402

SE_GUARDA = "se-guarda"
VISTA_PREVIA = "vista-previa"
SIN_ZIP = "sin-zip"
MOTIVO_SIN_ZIP = "El ZIP de su envío no se guardó (no había lugar): pedíselo a la agencia"
MOSTRAR = 50


class Encontrado(NamedTuple):
    fila: ap.SinAnotar
    clave: str            # la carpeta (calendario_carpetas_drive.clave)
    que: str              # SE_GUARDA | VISTA_PREVIA | SIN_ZIP
    con_vista: bool       # si tiene la vista previa de 1600 px (para --con-vistas-previas)
    donde: str            # «Ciberlunes 2026 · Banners · BANNER-HEADER-WEB_….jpg», para la lista


async def buscar(db) -> tuple[list[Encontrado], int]:
    """Lo aprobado sin anotar, con qué se puede hacer con cada uno, y cuántos envíos aprobados de antes del
    02/12/2026 (sin archivos anotados) hay."""
    filas = await ap.lo_aprobado_sin_anotar(db)
    ids = [f.archivo_id for f in filas]
    datos: dict[str, tuple] = {}
    con_vista: set[str] = set()
    zips: set[str] = set()
    if ids:
        for fila in (await db.execute(
            select(CalendarioVersionArchivo.id, CalendarioVersionArchivo.origen, CalendarioVersionArchivo.indice_zip,
                   CalendarioVersionArchivo.original.isnot(None), CalendarioVersionArchivo.version_id,
                   CalendarioVersionArchivo.nombre, CalendarioTarea.titulo, CalendarioBarra.id, CalendarioBarra.nombre)
            .join(CalendarioTarea, CalendarioTarea.id == CalendarioVersionArchivo.tarea_id)
            .join(CalendarioBarra, CalendarioBarra.id == CalendarioTarea.barra_id)
            .where(CalendarioVersionArchivo.id.in_(ids))
        )).all():
            datos[fila[0]] = fila
        con_vista = set((await db.execute(
            select(CalendarioVersionImagen.archivo_id).where(
                CalendarioVersionImagen.archivo_id.in_(ids), CalendarioVersionImagen.datos.isnot(None))
        )).scalars())
        zips = set((await db.execute(
            select(CalendarioVersionZip.version_id).where(
                CalendarioVersionZip.version_id.in_({d[4] for d in datos.values()}),
                CalendarioVersionZip.datos.isnot(None))
        )).scalars())
    salida: list[Encontrado] = []
    for f in filas:
        d = datos.get(f.archivo_id)
        if d is None:
            continue
        _, origen, indice, tiene_original, version_id, nombre, titulo, barra_id, barra_nombre = d
        if origen == "zip":
            que = SE_GUARDA if indice is not None and version_id in zips else SIN_ZIP
        else:
            que = SE_GUARDA if tiene_original else VISTA_PREVIA
        accion = sin_accion.NOMBRE if sin_accion.es_sin_accion(barra_id) else barra_nombre
        salida.append(Encontrado(f, ap.clave_de_carpeta(barra_id, f.tarea_id), que, f.archivo_id in con_vista,
                                 f"{accion} · {titulo} · {ap.nombre_en_el_drive(nombre)}"))
    sin_archivos = (await db.execute(
        select(func.count()).select_from(CalendarioVersion).where(
            CalendarioVersion.estado == "aprobada",
            ~select(CalendarioVersionArchivo.id).where(CalendarioVersionArchivo.version_id == CalendarioVersion.id)
            .exists())
    )).scalar_one()
    return salida, int(sin_archivos or 0)


async def correr(*, aplicar: bool = False, con_vistas_previas: bool = False, reintentar: bool = False,
                 sesiones=None, drive: ap.DriveDeAprobados | None = None, avisar=print) -> dict:
    sesiones = sesiones or ap._sesiones()
    async with sesiones() as db:
        encontrados, sin_archivos = await buscar(db)
    cuenta = Counter(e.que for e in encontrados)
    tarjetas = len({e.fila.tarea_id for e in encontrados})
    avisar(f"Lo aprobado que todavía no está en el Drive: {len(encontrados)} archivo(s) de {tarjetas} tarjeta(s).")
    avisar(f"  Se guardan (tienen el original: el ZIP o la imagen entera): {cuenta[SE_GUARDA]}")
    vistas = [e for e in encontrados if e.que == VISTA_PREVIA]
    avisar(f"  Solo tienen la vista previa de 1600 px: {len(vistas)}"
           + (" (se guardan con « (vista previa)» en el nombre)" if con_vistas_previas
              else " (no se guardan: pedile el original a la agencia)"))
    for e in vistas[:MOSTRAR]:
        avisar(f"    - {e.donde}")
    if len(vistas) > MOSTRAR:
        avisar(f"    … y {len(vistas) - MOSTRAR} más")
    sin_zip = [e for e in encontrados if e.que == SIN_ZIP]
    if sin_zip:
        avisar(f"  El ZIP de su envío no se guardó: {len(sin_zip)}")
        for e in sin_zip[:MOSTRAR]:
            avisar(f"    - {e.donde}")
    if sin_archivos:
        avisar(f"  Envíos aprobados de antes del 02/12/2026 (sin sus archivos anotados): {sin_archivos}; esos no se "
               "pueden guardar solos")
    resultado = {"encontrados": len(encontrados), **{k: cuenta[k] for k in (SE_GUARDA, VISTA_PREVIA, SIN_ZIP)},
                 "sinArchivos": sin_archivos}
    if not aplicar:
        avisar("Sin --aplicar no se cambia nada.")
        return resultado

    drive = drive or ap.preparar_para_un_script()
    if drive is None:
        avisar("No hay permiso del Drive del Escuadrón (DRIVE_ESCUADRON_REFRESH_TOKEN o el archivo de "
               "autorizar_drive.py): se anota igual y lo pasa la vuelta del servidor.")
    async with sesiones() as db:
        anotados = 0
        for e in encontrados:
            clave = {e.fila.tarea_id: e.clave}
            if e.que == SE_GUARDA:
                anotados += await ap._insertar(db, [e.fila], clave, None)
            elif e.que == VISTA_PREVIA and con_vistas_previas and e.con_vista:
                anotados += await ap._insertar(db, [e.fila], clave, None, de_vista_previa=True)
            else:
                anotados += await ap._insertar(db, [e.fila], clave, None, estado=ap.SIN_ORIGINAL,
                                               error=MOTIVO_SIN_ZIP if e.que == SIN_ZIP else ap.SIN_EL_ORIGINAL)
        if con_vistas_previas:
            # Las que ya estaban «sin el original» y tienen su vista previa: ahora sí, con el nombre que lo dice.
            con_vista = select(CalendarioVersionImagen.archivo_id).where(CalendarioVersionImagen.datos.isnot(None))
            sueltas = select(CalendarioVersionArchivo.id).where(CalendarioVersionArchivo.origen == "suelta",
                                                                CalendarioVersionArchivo.original.is_(None))
            r = await db.execute(update(CalendarioAprobadoDrive).where(
                CalendarioAprobadoDrive.estado == ap.SIN_ORIGINAL, CalendarioAprobadoDrive.archivo_id.in_(con_vista),
                CalendarioAprobadoDrive.archivo_id.in_(sueltas),
            ).values(estado=ap.PENDIENTE, de_vista_previa=True, error=None, intentos=0, proximo_intento_at=None))
            anotados += max(0, r.rowcount or 0)
        if reintentar:
            r = await db.execute(update(CalendarioAprobadoDrive).where(
                CalendarioAprobadoDrive.estado == ap.FALLIDO,
            ).values(estado=ap.PENDIENTE, intentos=0, proximo_intento_at=None))
            avisar(f"  Vuelven a la fila {max(0, r.rowcount or 0)} que habían fallado.")
        await db.commit()
    resultado["anotados"] = anotados
    avisar(f"Anotados: {anotados}.")
    if drive is None:
        return resultado
    hecho: Counter = Counter()
    while True:
        vuelta = await ap.archivar_pendientes(sesiones=sesiones, drive=drive)
        hecho.update({k: v for k, v in vuelta.items() if isinstance(v, int)})
        if not vuelta or vuelta.get(ap.PENDIENTE, 0) == sum(v for v in vuelta.values() if isinstance(v, int)):
            break   # nada más, o lo que queda espera su próximo intento
    resultado["drive"] = dict(hecho)
    avisar(f"En el Drive: {hecho[ap.ARCHIVADO]} guardado(s), {hecho[ap.SIN_ORIGINAL]} sin el original, "
           f"{hecho[ap.PENDIENTE]} para reintentar (la vuelta del servidor los sigue), {hecho[ap.FALLIDO]} fallido(s).")
    return resultado


async def main(argv: list[str] | None = None) -> int:
    args = argparse.ArgumentParser(description="Lo aprobado de antes, a «Materiales aprobados» del Drive.")
    args.add_argument("--aplicar", action="store_true", help="anotar y guardar en el Drive (sin esto, qué haría)")
    args.add_argument("--con-vistas-previas", action="store_true",
                      help="las sueltas de antes se guardan con su vista previa de 1600 px")
    args.add_argument("--reintentar", action="store_true", help="lo fallido vuelve a la fila")
    a = args.parse_args(argv)
    if a.aplicar:
        almacen.preparar_para_un_script()   # para leer los ZIP que ya están en el Drive del almacén
    await correr(aplicar=a.aplicar, con_vistas_previas=a.con_vistas_previas, reintentar=a.reintentar)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
