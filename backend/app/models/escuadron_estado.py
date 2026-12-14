"""Qué está haciendo cada integrante del Escuadrón Lechuza (0112).

Ivan (14/12/2026): la oficina del Escuadrón, en pixel art, para «ver cómo
están trabajando, qué están haciendo… si está descansando, si está
trabajando, si está buscando cosas por su cuenta». Los agentes siguen en la
nube de Anthropic; desde ahí avisan acá qué hacen y hasta cuándo (PUT
/escuadron/estado/{agente}, con el permiso escuadron.contar). Una fila por
integrante: la última que avisó. Pasado `hasta`, vuelve a lo de siempre (ver
app/services/escuadron.py, estado_de).
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class EscuadronEstado(Base):
    __tablename__ = "escuadron_estados"

    # La clave del integrante: «sofia», «valentina»… (escuadron.INTEGRANTES).
    agente: Mapped[str] = mapped_column(String(20), primary_key=True)
    # «trabajando», «buscando» (por su cuenta) o «descansando».
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    # En una frase, para la pantalla: «Armando las campañas de la competencia».
    que_hace: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    desde: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # Hasta cuándo vale lo que avisó; después, lo de siempre.
    hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actualizado_por: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
