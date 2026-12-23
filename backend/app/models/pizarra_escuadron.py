"""La pizarra de la oficina del Escuadrón Lechuza (0114).

Ivan (15/12/2026): «la pizarra es un pizarrón que yo te pido que armes dentro
de la oficina del escuadrón lechuza». Dos lados: lo que le pidieron al
Escuadrón (quien recibe los informes pide lo que quiere y Valentina lo anota)
y el plan grande. Cada cosa con su estado: anotado, en curso o hecho.

Quién pidió cada cosa (`quien`) lo ven solo los que ven los mails del
Escuadrón (escuadron_archivo.ve_correos); los demás, el pedido sin nombre.
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

LADOS = ("pedido", "plan")
# Un pedido de cambio (0116) pasa por: anotado → plan_listo (el Escuadrón armó el plan) → aprobado
# (lo aprobó quien lo pidió o un admin) → en_curso (lo construye la noche) → para_ivan (está el PR:
# Ivan decide A PRUEBAS / A PRODUCCIÓN / NO) → hecho; o descartado. Lo demás de la pizarra usa
# anotado, en_curso y hecho.
ESTADOS = ("anotado", "plan_listo", "aprobado", "en_curso", "para_ivan", "hecho", "descartado")
# La decisión de Ivan sobre un pedido hecho (0117), con un botón en su tarjeta.
DECISIONES = ("a_pruebas", "a_produccion", "no")


class PizarraEscuadron(Base):
    __tablename__ = "pizarra_escuadron"
    # Un mail, un pedido (0118).
    __table_args__ = (
        Index("ix_pizarra_correo_id", "correo_id", unique=True, postgresql_where=text("correo_id IS NOT NULL")),
    )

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
    # Los pedidos de cambios (0116): quién lo pidió, a qué agente y desde qué pantalla, el plan, el PR,
    # quién aprobó el plan y lo que dijo si quería cambiar algo.
    pedido_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    agente: Mapped[str | None] = mapped_column(String(20), nullable=True)
    pantalla: Mapped[str | None] = mapped_column(String(120), nullable=True)
    plan: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    pr: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    aprobado_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    aprobado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    respuesta: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # La decisión de Ivan (0117): qué decidió, quién (siempre él) y cuándo; cuándo la hizo el
    # Escuadrón y qué pasó («Está en pruebas…», «Publicado…» o por qué no se pudo).
    decision: Mapped[str | None] = mapped_column(String(12), nullable=True)
    decision_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_hecha_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_nota: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    # La decisión por mail (0125, 22/12/2026): cuándo llegó a la pizarra (la rutina del correo la pasa hasta una
    # hora después del mail: la paciencia del publicador se cuenta desde acá) y hasta dónde vio Ivan el PR (la hora
    # del informe al que contestó: lo que llegó al PR después no se publica). Del botón: llegó al decidir, y el
    # corte vacío (vale decision_at).
    decision_llego_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_corte_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Los pedidos que llegan por mail (0118): de qué mail salieron (el id del mail: «gm-…» desde el 22/12/2026, el
    # de Resend antes) y a qué casilla del
    # Escuadrón llegaron, para mandar el plan en ese hilo y que la respuesta vuelva al mismo agente.
    correo_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    correo_casilla: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Cuándo pasó a «en curso» por primera vez (0127, 22/12/2026): el inicio real de la etapa del cronograma que la
    # tiene. Vacío en las de antes de la 0127 y en las que nunca pasaron por «en curso».
    en_curso_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
