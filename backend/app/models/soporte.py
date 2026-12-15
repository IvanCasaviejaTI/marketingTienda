"""Valentina y los agentes como soporte (Ivan, 03/12/2026: «que se dé cuenta
de que tiene algún problema… que se comunique con el equipo del Escuadrón
Lechuza y que resuelvan el problema… guardar en el historial la
conversación… volver a entrar a ese chat… para que literalmente funcione como
un chat de soporte»). Valentina lo nota en Precios y lo dice en su chat; la
cadena la arregla Bruno, del Escuadrón. Ver app/services/soporte_cadenas.py.

- `fallas_de_cadenas`: una cadena que no contestó en la búsqueda en vivo. Una
  sola abierta por cadena; se cierra sola cuando vuelve a andar.
- `fallas_de_cadenas_personas`: a quién avisarle cuando ande (con qué buscaba
  y desde qué conversación), una fila por persona.
- `dona_tina_conversaciones`: el chat con Valentina en Precios de cada persona,
  solo texto (el nombre de la tabla es de antes de Valentina y queda así).
"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CadenaConFalla(Base):
    __tablename__ = "fallas_de_cadenas"

    id: Mapped[int] = mapped_column(primary_key=True)
    cadena: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    # La última vez que falló: el tipo (live_search.MOTIVOS) y el detalle técnico.
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    detalle: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    # «abierta» mientras no ande; «arreglada» cuando vuelve a contestar.
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="abierta", server_default="abierta")
    desde: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    ultima: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # Cuántas búsquedas de personas la vieron fallar.
    veces: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    # Con qué se vuelve a probar: lo último que se buscó cuando falló (no sale
    # de la plataforma: ni al Escuadrón ni al cuaderno).
    termino_de_prueba: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    ultima_prueba: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arreglada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CadenaConFallaPersona(Base):
    __tablename__ = "fallas_de_cadenas_personas"
    __table_args__ = (UniqueConstraint("falla_id", "user_id", name="uq_falla_persona"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    falla_id: Mapped[int] = mapped_column(ForeignKey("fallas_de_cadenas.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    termino: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    conversacion_id: Mapped[int | None] = mapped_column(
        ForeignKey("dona_tina_conversaciones.id", ondelete="SET NULL"), nullable=True
    )
    avisado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ConversacionDePrecios(Base):
    """El chat con Valentina en Precios. La tabla se llama como antes de Valentina:
    es historia (conversaciones guardadas), no se renombra."""
    __tablename__ = "dona_tina_conversaciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    termino: Mapped[str] = mapped_column(String(200), nullable=False)
    # Las fuentes de esa búsqueda (para repetirla igual al volver).
    cadenas: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # [{"rol": "tina"|"persona", "texto": "...", "en": ISO}], solo texto. «tina» es
    # Valentina (el rol de antes; ver soporte_cadenas.ROL_VALENTINA).
    mensajes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # Las cadenas que no contestaron y todavía no se completaron acá.
    pendientes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
