"""El perfil de cada comercial (0114).

Ivan (15/12/2026): «que el comercial pueda describir frente al escuadrón
lechuza quién es, qué hace, qué le interesa, que dé toda la información de
sí», y «su algoritmo»: las secciones, las cadenas y las marcas que sigue. Con
eso «Mi competencia» le muestra las campañas de la competencia que le
importan (app/services/mi_competencia.py), y el Escuadrón lo usa para
personalizar cada vez más.

Una fila por persona, liviana (unos pocos KB): lo que cuenta de sí, lo que
sigue, su planificación (el texto y los focos que salieron de él) y lo que
marcó en las campañas («más de esto», «no me interesa»).
"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PerfilComercial(Base):
    __tablename__ = "perfiles_comerciales"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    # Lo que cuenta de sí, en sus palabras: quién es, qué hace, qué le interesa.
    quien_soy: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # Lo que sigue: secciones de Tienda («Almacén» o «Almacén > Galletas»),
    # cadenas (vacío: todas) y marcas.
    secciones: Mapped[list] = mapped_column(JSON, nullable=False, default=list, server_default="[]")
    cadenas: Mapped[list] = mapped_column(JSON, nullable=False, default=list, server_default="[]")
    marcas: Mapped[list] = mapped_column(JSON, nullable=False, default=list, server_default="[]")
    # Su planificación, como la pegó («60 % en carnes la semana que viene»), y
    # los focos que salieron de ella: [{seccion, desde, hasta, detalle}].
    planificacion: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    foco: Mapped[list] = mapped_column(JSON, nullable=False, default=list, server_default="[]")
    # Lo que marcó en cada campaña (por su clave): «mas» o «no».
    reacciones: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")
    actualizado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                     onupdate=func.now())
