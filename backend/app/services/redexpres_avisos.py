"""Al local le llega un aviso cuando marketing abre el pedido del mes (H-099).

Ivan, 01/12/2026, eligió arreglarlo: el encargado no se enteraba de que ya
podía pedir y tenía que entrar a «Mi pedido» cada tanto a mirar. Ahora, cuando
quien gestiona Redexpres abre el mes (POST /redexpres/meses, desde las
pastillas de los meses o desde «Nuevo mes»), a cada login activo de un local
de Redexpres le llega un aviso a la campanita que lo lleva a «Mi pedido».

Sale también por mail, como los demás avisos (app/services/avisos_por_mail.py),
salvo a quien los apagó en «Mi perfil»: es uno por mes y por persona, unos 60
mails al mes de los 3.000 del tope.

Lo puro (el texto y la referencia) se prueba sin base.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.local_asignacion import LocalAsignacion
from app.models.notificacion import Notificacion
from app.models.user import User

ORIGEN = "redexpres_mes_abierto"
# Al local cuyo pedido confirmado vuelve a abrir quien gestiona (H-086): ya
# lo puede cambiar y lo tiene que confirmar de nuevo.
ORIGEN_REABIERTO = "redexpres_pedido_reabierto"
ORIGENES = (ORIGEN, ORIGEN_REABIERTO)
# El tipo de local_asignaciones de los locales de Redexpres (ver
# app/services/colocacion.py, TIPO_DE_LOCAL_POR_MUNDO).
TIPO_DE_LOCAL = "redex"

_MESES = ("", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
          "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre")


def referencia(year: int, month: int) -> str:
    """«2026-12»: un aviso por mes. Pura."""
    return f"{year}-{month:02d}"


def mensaje(year: int, month: int) -> str:
    """Lo que lee el encargado en la campanita, y el asunto del mail. Pura."""
    return f"Ya podés hacer el pedido de materiales de {_MESES[month]} {year}. Cargalo en «Mi pedido»."


def mensaje_reabierto(year: int, month: int) -> str:
    """Al local, cuando le vuelven a abrir el pedido que había confirmado. Pura."""
    return (f"Marketing volvió a abrir tu pedido de materiales de {_MESES[month]} {year}: ya lo podés cambiar. "
            "Cuando termines, confirmalo de nuevo.")


def destino(origen_ref: str | None) -> str:
    """A dónde lleva el aviso: Mi pedido, en ese mes («2026-12» o
    «2026-12:Nativo Florida»). Pura."""
    mes = (origen_ref or "").split(":")[0]
    return f"/redexpres/mi-pedido?mes={mes}" if mes else "/redexpres/mi-pedido"


async def destinatarios(db: AsyncSession, locales) -> list[int]:
    """Los logins activos de esos locales de Redexpres, una vez cada uno
    aunque tengan más de un local."""
    locales = list(locales)
    if not locales:
        return []
    ids = (await db.execute(
        select(LocalAsignacion.user_id)
        .join(User, User.id == LocalAsignacion.user_id)
        .where(
            LocalAsignacion.tipo == TIPO_DE_LOCAL,
            LocalAsignacion.local_nombre.in_(locales),
            User.is_active == True,  # noqa: E712
        )
        .distinct()
    )).scalars().all()
    return sorted(set(ids))


def _a_cada_uno(db: AsyncSession, user_ids, origen: str, texto: str, ref: str) -> int:
    vistos: set[int] = set()
    for uid in user_ids:
        if uid in vistos:
            continue
        vistos.add(uid)
        db.add(Notificacion(user_id=uid, tipo=origen, mensaje=texto, origen_tipo=origen, origen_ref=ref))
    return len(vistos)


def avisar(db: AsyncSession, user_ids, year: int, month: int) -> int:
    """El mes se abrió: un aviso a cada uno. Devuelve a cuántos."""
    return _a_cada_uno(db, user_ids, ORIGEN, mensaje(year, month), referencia(year, month))


def avisar_reabierto(db: AsyncSession, user_ids, year: int, month: int, local: str) -> int:
    """Le volvieron a abrir el pedido a ese local: un aviso a cada login suyo."""
    return _a_cada_uno(db, user_ids, ORIGEN_REABIERTO, mensaje_reabierto(year, month),
                       f"{referencia(year, month)}:{local}")
