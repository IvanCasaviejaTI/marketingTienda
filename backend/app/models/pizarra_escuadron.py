"""La pizarra de la oficina del Escuadrón Lechuza (0114).

Ivan (15/12/2026): «la pizarra es un pizarrón que yo te pido que armes dentro
de la oficina del escuadrón lechuza». Dos lados: lo que le pidieron al
Escuadrón (quien recibe los informes pide lo que quiere y Valentina lo anota)
y el plan grande. Cada cosa con su estado: anotado, en curso o hecho.

Quién pidió cada cosa (`quien`) lo ven solo los que ven los mails del
Escuadrón (escuadron_archivo.ve_correos); los demás, el pedido sin nombre.
"""
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

LADOS = ("pedido", "plan")
ESTADOS = ("anotado", "en_curso", "hecho")


class PizarraEscuadron(Base):
    __tablename__ = "pizarra_escuadron"

    id: Mapped[int] = mapped_column(primary_key=True)
    # «pedido» (lo que nos pidieron) o «plan» (el plan grande).
    lado: Mapped[str] = mapped_column(String(10), nullable=False)
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    detalle: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    quien: Mapped[str | None] = mapped_column(String(120), nullable=True)
    estado: Mapped[str] = mapped_column(String(12), nullable=False, default="anotado", server_default="anotado")
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    creado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actualizado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                     onupdate=func.now())
