"""Lo que la gente corrige o marca de lo que hizo un agente con la API (0115).

Ivan (15/12/2026): «quiero conexión, aprendizaje». Cada vez que alguien
corrige lo que hizo un agente en la plataforma (un gemelo que no es el mismo
producto, una descripción cambiada a mano, una placa que sí estaba bien) queda
una señal. El agente las revisa en su rutina (con la cuenta de Ivan) y, si
enseñan algo, las vuelve una nota de su memoria (agente_memoria), que usa la
próxima vez acá. Ver app/services/agentes.py.
"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AgenteSenal(Base):
    __tablename__ = "agente_senales"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    agente: Mapped[str] = mapped_column(String(40), nullable=False)
    ambito: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    tipo: Mapped[str] = mapped_column(String(40), nullable=False)
    detalle: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # La revisó el agente en su rutina (la volvió nota o no enseñaba nada).
    revisada: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
