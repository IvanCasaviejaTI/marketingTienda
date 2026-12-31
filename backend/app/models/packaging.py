"""Los pedidos de Packaging (0103) y, desde la 0132 (29/12/2026), sus archivos y
las entregas de cada área.

Pedido de quien coordina Packaging (reenviado por Ivan el 29/12/2026):

- «Troquel (molde) o enlace al archivo» e «Información legal»: «tengo que poder
  adjuntar archivo, NO LO PONGAS OBLIGATORIO». Son los archivos del pedido
  (`PackagingArchivo` con `campo` y sin entrega): los ve todo el que entra al
  tablero desde el principio.
- «Que diga Marca ahí (TI, VDS, etc.) (lo escribo yo, no me des opciones) y en
  el nuevo rectángulo el producto»: `marca`, texto libre. Los pedidos de antes
  no la tienen (NULL) y su «producto o marca» sigue en `producto`.
- «¿Dónde me mandan ellos el archivo y comentarios? Todos deberían tener eso,
  pero que solo vean lo que yo apruebo»: `PackagingEntrega`, lo que sube cada
  área (comentario y archivos) en una etapa. Hasta que quien coordina la
  aprueba, la ven solo quien la subió y quien coordina.

Los bytes de los archivos NO van en la base (Supabase gratis, 500 MB para todo):
van al Storage (bucket privado «packaging-archivos», ver
app/services/packaging_archivos.py) y acá queda dónde están (`clave`).
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PackagingSolicitud(Base):
    __tablename__ = "packaging_solicitudes"

    id: Mapped[int] = mapped_column(primary_key=True)
    # La marca, como la escribe quien pide («TI», «VDS»…), sin lista de opciones
    # (0132). Los pedidos de antes de la 0132 no la tienen: su «producto o
    # marca» quedó en `producto`, tal cual.
    marca: Mapped[str | None] = mapped_column(String(80), nullable=True)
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


class PackagingEntrega(Base):
    """Lo que entrega un área (Diseño, Legales, Mia, Comercial, Ings…) en una
    etapa del pedido: un comentario y/o archivos. Queda «pendiente» hasta que
    quien coordina (packaging.tablero.manage) la aprueba o la rechaza con un
    motivo.

    Lo que escribe quien coordina no es una entrega: es un comentario (estado
    «comentario», desde el 31/12/2026; antes quedaba «aprobada» por ella
    misma). No se aprueba ni se rechaza y lo ven todos los del tablero. Ver
    app/services/packaging_comentarios.py."""
    __tablename__ = "packaging_entregas"

    id: Mapped[int] = mapped_column(primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(
        ForeignKey("packaging_solicitudes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # La etapa del pedido a la que corresponde (diseno, legales, mia…).
    etapa: Mapped[str] = mapped_column(String(32), nullable=False)
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    # pendiente | aprobada | rechazada (las entregas de las áreas) | comentario (lo de quien coordina, 31/12/2026)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    # Por qué se rechazó (obligatorio al rechazar).
    motivo: Mapped[str | None] = mapped_column(Text, nullable=True)
    subido_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revisado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revisado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PackagingArchivo(Base):
    """Un archivo de un pedido: del pedido mismo (`campo`: troquel o legales, sin
    entrega) o de una entrega de un área (`entrega_id`). Los bytes están en el
    Storage, en `clave`; acá, solo lo que hace falta para listarlo."""
    __tablename__ = "packaging_archivos"

    # Lo genera el servidor (pa-...).
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(
        ForeignKey("packaging_solicitudes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entrega_id: Mapped[int | None] = mapped_column(
        ForeignKey("packaging_entregas.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # «troquel» o «legales» en los archivos del pedido; NULL en los de una entrega.
    campo: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # El nombre con el que se subió, sin la carpeta.
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    # El tipo, según la extensión Y lo que tiene adentro.
    tipo_mime: Mapped[str] = mapped_column(String(100), nullable=False)
    # Lo que pesa, en bytes.
    tamano: Mapped[int] = mapped_column(Integer, nullable=False)
    # Dónde está en el bucket del Storage.
    clave: Mapped[str] = mapped_column(String(400), nullable=False)
    subido_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
