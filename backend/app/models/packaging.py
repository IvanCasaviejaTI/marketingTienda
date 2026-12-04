from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PackagingSolicitud(Base):
    __tablename__ = "packaging_solicitudes"

    id: Mapped[int] = mapped_column(primary_key=True)
    producto: Mapped[str] = mapped_column(String(180), nullable=False)
    tipo_trabajo: Mapped[str] = mapped_column(String(30), nullable=False)
    detalle_trabajo: Mapped[str | None] = mapped_column(Text, nullable=True)
    troquel: Mapped[str | None] = mapped_column(Text, nullable=True)
    legales: Mapped[str | None] = mapped_column(Text, nullable=True)
    tiene_octogonos: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cantidad_octogonos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    codigo_ean: Mapped[str | None] = mapped_column(String(32), nullable=True)
    referencias: Mapped[str | None] = mapped_column(Text, nullable=True)
    manual: Mapped[str] = mapped_column(String(20), nullable=False)
    estado: Mapped[str] = mapped_column(String(32), nullable=False, default="diseno", index=True)
    asignado_a_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    creado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )
