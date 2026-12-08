"""Qué avisos de cambio de precio quiere cada persona (Ivan, 08/12/2026).

«No quiero que me llegue siempre que se cambia, quiero poder marcar cuál
quiero notificación y de cuál no quiero.» La campanita de cada lista y, en
una lista relacionada, la de cada producto de Tienda Inglesa (la relación).
Lo guarda app/models/preferencia_de_aviso.py.

Las reglas, en `quiere`: lo que eligió la persona para el producto manda; si
no eligió nada para el producto, lo de la lista; si tampoco, avisa (como
siempre). Así se puede apagar una lista entera y dejar prendidos dos
productos, o dejarla prendida y apagar los que no importan.

El chequeo diario (watchlist_service.aplicar_chequeo) le pregunta a
`quienes_quieren` a quién avisarle: a quien lo apagó no le llega ni a la
campanita ni al mail del resumen (que se arma con esos avisos). El precio se
sigue chequeando y guardando igual. Lo mismo la pantalla
(frontend/lib/precios/avisos.ts).
"""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.preferencia_de_aviso import PreferenciaDeAviso as Preferencia


def quiere(de_la_lista: bool | None, del_producto: bool | None) -> bool:
    """Si a la persona le llega el aviso de un producto. Pura.

    None es que no eligió nada ahí."""
    if del_producto is not None:
        return del_producto
    if de_la_lista is not None:
        return de_la_lista
    return True


async def quienes_quieren(db: AsyncSession, watchlist_id: int, relacion_id: int | None,
                          personas: Iterable[int]) -> set[int]:
    """De `personas` (el dueño de la lista y con quienes está compartida), a
    quiénes avisarles que cambió el precio de un producto de la lista (de la
    relación `relacion_id`, si es de una relacionada). Una sola consulta."""
    personas = set(personas)
    if not personas:
        return set()
    de_quien = Preferencia.relacion_id.is_(None)
    if relacion_id is not None:
        de_quien = or_(de_quien, Preferencia.relacion_id == relacion_id)
    filas = (await db.execute(
        select(Preferencia.user_id, Preferencia.relacion_id, Preferencia.avisos)
        .where(Preferencia.watchlist_id == watchlist_id, Preferencia.user_id.in_(sorted(personas)), de_quien)
    )).all()
    de_la_lista: dict[int, bool] = {}
    del_producto: dict[int, bool] = {}
    for user_id, rid, avisos in filas:
        (de_la_lista if rid is None else del_producto)[user_id] = avisos
    return {uid for uid in personas if quiere(de_la_lista.get(uid), del_producto.get(uid))}


async def de_la_persona(db: AsyncSession, user_id: int,
                        watchlist_ids: Iterable[int]) -> tuple[dict[int, bool], dict[int, dict[int, bool]]]:
    """Lo que eligió la persona en esas listas, para la pantalla: ({lista:
    avisos}, {lista: {relación: avisos}}). Lo que no está, no lo eligió."""
    ids = list(watchlist_ids)
    if not ids:
        return {}, {}
    filas = (await db.execute(
        select(Preferencia.watchlist_id, Preferencia.relacion_id, Preferencia.avisos)
        .where(Preferencia.user_id == user_id, Preferencia.watchlist_id.in_(ids))
    )).all()
    listas: dict[int, bool] = {}
    relaciones: dict[int, dict[int, bool]] = {}
    for wid, rid, avisos in filas:
        if rid is None:
            listas[wid] = avisos
        else:
            relaciones.setdefault(wid, {})[rid] = avisos
    return listas, relaciones


def como_json(watchlist_id: int, listas: dict[int, bool], relaciones: dict[int, dict[int, bool]]) -> dict:
    """Lo de una lista como lo lee la pantalla (las claves de las relaciones,
    en texto: así viajan en JSON)."""
    return {
        "avisos": listas.get(watchlist_id, True),
        "avisos_relaciones": {str(rid): v for rid, v in (relaciones.get(watchlist_id) or {}).items()},
    }


async def elegir_lista(db: AsyncSession, user_id: int, watchlist_id: int, avisos: bool) -> None:
    """La campanita de la lista. Prendida es como siempre: se borra la fila.
    Lo que la persona eligió para cada producto queda (manda sobre la lista)."""
    if avisos:
        await db.execute(delete(Preferencia).where(
            Preferencia.user_id == user_id, Preferencia.watchlist_id == watchlist_id, Preferencia.relacion_id.is_(None),
        ))
        return
    nueva = insert(Preferencia).values(user_id=user_id, watchlist_id=watchlist_id, relacion_id=None, avisos=False)
    await db.execute(nueva.on_conflict_do_update(
        index_elements=[Preferencia.user_id, Preferencia.watchlist_id],
        index_where=Preferencia.relacion_id.is_(None),
        set_={"avisos": False, "updated_at": func.now()},
    ))


async def elegir_relacion(db: AsyncSession, user_id: int, watchlist_id: int, relacion_id: int, avisos: bool) -> None:
    """La campanita de un producto de Tienda en una relacionada. Si queda
    igual que la de la lista, se borra la fila: el producto vuelve a seguir a
    la lista. Si no, queda lo que eligió (manda sobre la lista)."""
    de_la_lista = (await db.execute(
        select(Preferencia.avisos).where(
            Preferencia.user_id == user_id, Preferencia.watchlist_id == watchlist_id, Preferencia.relacion_id.is_(None),
        )
    )).scalar_one_or_none()
    if avisos == quiere(de_la_lista, None):
        await db.execute(delete(Preferencia).where(
            Preferencia.user_id == user_id, Preferencia.relacion_id == relacion_id,
        ))
        return
    nueva = insert(Preferencia).values(user_id=user_id, watchlist_id=watchlist_id, relacion_id=relacion_id,
                                       avisos=avisos)
    await db.execute(nueva.on_conflict_do_update(
        index_elements=[Preferencia.user_id, Preferencia.relacion_id],
        index_where=Preferencia.relacion_id.is_not(None),
        set_={"avisos": avisos, "updated_at": func.now()},
    ))


async def olvidar(db: AsyncSession, user_id: int, watchlist_id: int) -> None:
    """Lo que eligió alguien que dejó de ver la lista (le sacaron el acceso o
    se salió): si se la vuelven a compartir, arranca avisando, como cualquiera."""
    await db.execute(delete(Preferencia).where(Preferencia.user_id == user_id, Preferencia.watchlist_id == watchlist_id))
