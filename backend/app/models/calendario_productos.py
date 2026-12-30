"""Los productos de cada acción del calendario (0134, 30/12/2026): el Excel que alguien sube en la ficha de la acción, con
el SKU, la descripción, el precio de oferta y el precio regular. Una fila por acción (subir otro reemplaza la lista) y se
va con ella. Lo que se acepta y cómo se lee: app/services/calendario_productos.py."""
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CalendarioProductos(Base):
    __tablename__ = "calendario_productos"

    barra_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("calendario_barras.id", ondelete="CASCADE"), primary_key=True)
    archivo: Mapped[str] = mapped_column(String(255), nullable=False)
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    # [[sku, descripción, precio de oferta, precio regular], …]. `deferred`: saber cuántos son no los trae.
    productos: Mapped[list] = mapped_column(JSON, nullable=False, deferred=True)
    subido_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    subido_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
