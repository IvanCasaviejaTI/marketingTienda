"""Los proyectos de la oficina del Escuadrón y su cronograma (0126).

Ivan (22/12/2026): «tendríamos que armar un cronograma para ver cómo van los
proyectos, cuánto se demora, una línea de tiempo de progreso de cada proyecto
que estamos realizando, todo con seguimiento».

Un proyecto tiene etapas; cada etapa, fechas estimadas y reales, estado,
porcentaje y peso, y se engancha con una o más tarjetas de la pizarra
(pizarra_escuadron): cuando la tarjeta cambia de estado, la etapa se mueve
sola. Cada cambio queda en el historial. Las reglas, en
app/services/escuadron_proyectos.py.
"""
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

# en_fila: todavía no arrancó · en_curso: se está construyendo · para_ivan: hecha, espera que Ivan decida ·
# publicada: en la plataforma · frenada: espera a otros (esperando_a) · en_pausa: no cuenta por ahora.
ESTADOS_DE_ETAPA = ("en_fila", "en_curso", "para_ivan", "publicada", "frenada", "en_pausa")
# Las que cuentan para el total y el porcentaje del proyecto: todas menos las en pausa.
CUENTAN = tuple(e for e in ESTADOS_DE_ETAPA if e != "en_pausa")
# De dónde vino cada cambio del historial.
ORIGENES = ("pizarra", "persona", "rutina", "precarga")


# Las restricciones y los índices, con los nombres de la 0126 (así `alembic check` no propone borrarlos).
class Proyecto(Base):
    __tablename__ = "proyectos"
    __table_args__ = (UniqueConstraint("clave", name="uq_proyectos_clave"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Corta y única («clientes-vip»): con ella se carga y se actualiza sin duplicar.
    clave: Mapped[str] = mapped_column(String(60), nullable=False)
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    detalle: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    archivado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    creado_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    creado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actualizado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                     onupdate=func.now())


class ProyectoEtapa(Base):
    __tablename__ = "proyecto_etapas"
    __table_args__ = (UniqueConstraint("proyecto_id", "clave", name="uq_proyecto_etapas_clave"),
                      Index("ix_proyecto_etapas_proyecto", "proyecto_id", "orden"))

    id: Mapped[int] = mapped_column(primary_key=True)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey("proyectos.id", ondelete="CASCADE"), nullable=False)
    clave: Mapped[str] = mapped_column(String(60), nullable=False)
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    # «Etapa 4», «Calendario»: la columna de la línea de tiempo y el resumen.
    nombre_corto: Mapped[str | None] = mapped_column(String(40), nullable=True)
    detalle: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    estado: Mapped[str] = mapped_column(String(12), nullable=False, default="en_fila", server_default="en_fila")
    porcentaje: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0, server_default="0")
    peso: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1, server_default="1")
    # El día en Montevideo. Lo que no se sabe queda vacío: nunca se inventa.
    inicio_estimado: Mapped[date | None] = mapped_column(Date, nullable=True)
    fin_estimado: Mapped[date | None] = mapped_column(Date, nullable=True)
    inicio_real: Mapped[date | None] = mapped_column(Date, nullable=True)
    fin_real: Mapped[date | None] = mapped_column(Date, nullable=True)
    # A quién o qué espera una etapa frenada.
    esperando_a: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # El link de GitHub de una etapa sin tarjeta (las que tienen tarjeta toman el de la tarjeta).
    pr: Mapped[str | None] = mapped_column(String(300), nullable=True)
    creado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actualizado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                     onupdate=func.now())


class ProyectoEtapaTarjeta(Base):
    __tablename__ = "proyecto_etapa_tarjetas"
    __table_args__ = (Index("ix_proyecto_etapa_tarjetas_tarjeta", "tarjeta_id"),)

    etapa_id: Mapped[int] = mapped_column(ForeignKey("proyecto_etapas.id", ondelete="CASCADE"), primary_key=True)
    tarjeta_id: Mapped[int] = mapped_column(ForeignKey("pizarra_escuadron.id", ondelete="CASCADE"), primary_key=True)


class ProyectoHistorial(Base):
    __tablename__ = "proyecto_historial"
    __table_args__ = (Index("ix_proyecto_historial_proyecto", "proyecto_id", text("cuando DESC")),
                      Index("ix_proyecto_historial_etapa", "etapa_id"))

    id: Mapped[int] = mapped_column(primary_key=True)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey("proyectos.id", ondelete="CASCADE"), nullable=False)
    # Vacío: un cambio del proyecto (creado, título, archivado).
    etapa_id: Mapped[int | None] = mapped_column(ForeignKey("proyecto_etapas.id", ondelete="CASCADE"), nullable=True)
    cuando: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # creada, estado, inicio_estimado, fin_estimado, inicio_real, fin_real, porcentaje, tarjetas, titulo, peso o
    # esperando_a. `antes` y `despues` van como claves y fechas ISO: la pantalla los dice con palabras.
    campo: Mapped[str] = mapped_column(String(20), nullable=False)
    antes: Mapped[str | None] = mapped_column(String(200), nullable=True)
    despues: Mapped[str | None] = mapped_column(String(200), nullable=True)
    motivo: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    origen: Mapped[str] = mapped_column(String(10), nullable=False)
    quien_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    tarjeta_id: Mapped[int | None] = mapped_column(ForeignKey("pizarra_escuadron.id", ondelete="SET NULL"),
                                                   nullable=True)
