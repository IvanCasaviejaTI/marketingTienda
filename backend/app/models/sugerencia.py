"""Las sugerencias (0137): lo que proponen las agencias y el equipo, con su estado a la vista.

Ivan (25/11/2026, H-082 del cuaderno; OK el 30/12/2026): «una sección o botón de Sugerencias donde las agencias
puedan dejar comentarios. Cada sugerencia tendría un estado visible (Recibida, En evaluación, Implementada), así
ven que su aporte se tiene en cuenta. Sirve para priorizar con información real de quienes la usan».

- La deja cualquiera con sesión (la agencia, el equipo, un local), sin permiso: título corto, detalle y, si
  quiere, de qué pantalla habla (`pantalla`, una clave corta como «tablero»; la lista está en
  frontend/lib/sugerencias.ts).
- `estado`: recibida → en_evaluacion → implementada, o no_por_ahora con el motivo en `respuesta`. Lo cambia quien
  tiene `sugerencias.gestionar` (app/services/sugerencias.py) y a quien la dejó le llega el aviso.
- `empresa`: la agencia de quien la dejó, al dejarla (la de su cuenta externa; NULL si es del equipo). Así la ven
  las otras cuentas de su agencia y quien las administra filtra por agencia aunque la cuenta cambie después.

Solo texto y con topes (Supabase gratis, 500 MB para todo).
"""
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Sugerencia(Base):
    __tablename__ = "sugerencias"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('recibida', 'en_evaluacion', 'implementada', 'no_por_ahora')", name="ck_sugerencias_estado",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(120), nullable=False)
    detalle: Mapped[str] = mapped_column(Text, nullable=False)
    # De qué pantalla habla (opcional): una clave corta («tablero», «calendario»…).
    pantalla: Mapped[str | None] = mapped_column(String(40), nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="recibida", server_default="recibida")
    # Lo que contesta el equipo; con «No por ahora», el motivo (obligatorio). Lo ve quien la dejó.
    respuesta: Mapped[str | None] = mapped_column(Text, nullable=True)
    creada_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    empresa: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Quién le cambió el estado o la respuesta por última vez (solo lo ve quien las administra).
    cambiada_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    estado_cambiado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)
