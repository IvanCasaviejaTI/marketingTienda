"""Qué avisos de cambio de precio quiere cada persona (Ivan, 08/12/2026).

«No quiero que me llegue siempre que se cambia, quiero poder marcar cuál
quiero notificación y de cuál no quiero.» Con la campanita de cada lista (de
monitoreo o relacionada) y, en una relacionada, con la de cada producto de
Tienda Inglesa (la relación R-000123).

Es de cada persona, no de la lista: las listas se comparten y apagarla uno
no se la apaga a los demás. Se guarda solo lo que alguien cambió: sin fila,
avisa, como siempre. La fila de la lista (sin relación) dice qué pasa con
todos sus productos; la de un producto manda sobre la de la lista (se puede
apagar una lista de 400 productos y dejar prendidos los tres que importan).
Las reglas están en app/services/avisos_de_listas.py.

Lo apagado no genera aviso en la campanita ni renglón en el mail del
resumen; el precio se sigue chequeando y guardando igual. Pesa nada: una
fila chica por cada campanita que alguien tocó.
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PreferenciaDeAviso(Base):
    __tablename__ = "preferencias_de_avisos"
    __table_args__ = (
        # Una por persona y lista, y una por persona y producto de Tienda.
        Index("uq_preferencias_de_avisos_lista", "user_id", "watchlist_id", unique=True,
              postgresql_where=text("relacion_id IS NULL")),
        Index("uq_preferencias_de_avisos_relacion", "user_id", "relacion_id", unique=True,
              postgresql_where=text("relacion_id IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # Siempre la lista (también en la fila de un producto: así el chequeo trae
    # lo de una lista entera en una sola consulta). Si se borra, se va.
    watchlist_id: Mapped[int] = mapped_column(ForeignKey("watchlists.id", ondelete="CASCADE"), nullable=False)
    # Vacío: la campanita de la lista. Con relación: la de ese producto.
    relacion_id: Mapped[int | None] = mapped_column(ForeignKey("relaciones.id", ondelete="CASCADE"), nullable=True)
    avisos: Mapped[bool] = mapped_column(Boolean, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())
