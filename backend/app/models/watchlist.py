from datetime import date, datetime

from sqlalchemy import String, DateTime, Date, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class Watchlist(Base):
    __tablename__ = "watchlists"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # None = sin límite de tiempo. Cuando fecha_fin queda en el pasado, el
    # loop diario (watchlist_service._execute_check) pasa la lista a
    # estado="finalizada" automáticamente.
    fecha_inicio: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_fin: Mapped[date | None] = mapped_column(Date, nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, server_default="activa")
    # «monitoreo» (la de siempre) o «relacionada» (03/12/2026): una lista de
    # productos de Tienda Inglesa con sus pares de las otras cadenas (ver
    # app/models/relacion.py). Las dos se chequean y avisan igual.
    tipo: Mapped[str] = mapped_column(String(20), nullable=False, server_default="monitoreo")
