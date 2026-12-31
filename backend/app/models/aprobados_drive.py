"""BORRADOR, todavía sin registrar en app/models/__init__.py ni con su migración (0143): ver
docs/APROBADOS_AL_DRIVE.md, «Qué falta».

Lo aprobado, al Drive (0143, Ivan, 31/12/2026): «Cuando nosotros aprobamos una imagen, que se guarde
automáticamente en el Drive». Qué se guarda, dónde y cuándo: app/services/aprobados_drive.py.

- `calendario_aprobados_drive`: un archivo aprobado que va (o ya está) en «Materiales aprobados/<Acción> <año>/
  <Subcarpeta>/». Una fila por archivo de verdad (el que se subió: lo arrastrado de 0142 apunta a él). La anota la
  decisión, en su misma transacción, como «pendiente»: así aprobar es instantáneo y nunca se pierde una aprobación
  porque el Drive no anduvo. El trabajo con el Drive va después, en segundo plano, y se reintenta.
- `calendario_carpetas_drive`: la carpeta de cada acción en el Drive (o de cada tarjeta sin acción), con su link de
  «cualquiera con el link puede ver». Se crea con el primer archivo aprobado y se reusa siempre.
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CalendarioAprobadoDrive(Base):
    __tablename__ = "calendario_aprobados_drive"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # El archivo de verdad (no un arrastrado). Uno por archivo: aprobarlo dos veces no lo guarda dos veces.
    archivo_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_version_archivos.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    tarea_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_tareas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # El envío del archivo (el de verdad, no el que lo arrastró).
    version_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_versiones.id", ondelete="CASCADE"), nullable=False
    )
    # La carpeta de la acción: el id de la acción, o «tarea:<id>» si la tarjeta no tiene acción
    # (calendario_carpetas_drive.clave).
    carpeta_clave: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    # 'pendiente' (va o se reintenta) | 'archivado' (está en su carpeta) | 'anterior' (pasó a «Versiones
    # anteriores»: se aprobó la que la reemplaza) | 'sin-original' (no hay original para guardar: no se reintenta)
    # | 'fallido' (se reintentó MAX_INTENTOS veces; el script lo puede volver a poner en la fila).
    estado: Mapped[str] = mapped_column(String(12), nullable=False, default="pendiente", index=True)
    # Dónde quedó: la subcarpeta («Banners»; en «Versiones anteriores/Banners» si es una anterior), el nombre en
    # el Drive y su id. `drive_id` con el estado 'pendiente': se copió y faltó mover las de antes (se sigue de ahí).
    subcarpeta: Mapped[str | None] = mapped_column(String(160), nullable=True)
    nombre: Mapped[str | None] = mapped_column(Text, nullable=True)
    drive_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Solo el script de lo de antes, con --con-vistas-previas: se guardó la vista previa de 1600 px (no hay otra).
    de_vista_previa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    intentos: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # El último error, sin secretos («ErrorDeDrive: Drive contestó 503»), o por qué no hay original.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    proximo_intento_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    aprobado_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    archivado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    movido_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CalendarioCarpetaDrive(Base):
    __tablename__ = "calendario_carpetas_drive"

    # El id de la acción, o «tarea:<id>» para una tarjeta sin acción (cada una tiene su carpeta).
    clave: Mapped[str] = mapped_column(String(80), primary_key=True)
    barra_id: Mapped[str | None] = mapped_column(
        ForeignKey("calendario_barras.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # «Ciberlunes 2026»: con el que se creó (o se encontró). Si la acción cambia de nombre, la carpeta sigue.
    nombre: Mapped[str] = mapped_column(Text, nullable=False)
    drive_id: Mapped[str] = mapped_column(String(128), nullable=False)
    # https://drive.google.com/drive/folders/<id>: cualquiera con el link puede ver. Solo se muestra adentro de la
    # plataforma, al equipo (nunca a una cuenta externa ni en un mail).
    link: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
