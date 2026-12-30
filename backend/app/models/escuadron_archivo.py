"""El archivo del Escuadrón Lechuza: la biblioteca de la oficina (0113).

Ivan (14/12/2026): «La biblioteca me gustaría que fuese como una sección como
de archivo… ahí se guardan los PR que hizo el escuadrón lechuza, se guarda todo
lo que ha hecho… se guardan los correos, se guardan los cambios, los cambios
comiteados y las cosas que se resolvieron en los commits y en los PR».

Una fila por cosa, liviana (la base tiene 500 MB para todo):
- «pr»: un PR del escuadrón (🌙 la noche, 🔧 el soporte del scrapeo), con su
  descripción y si quedó publicado, cerrado o esperando a Ivan;
- «commit»: cada cambio de ese PR (lo que se resolvió), con su PR;
- «correo»: un mail que mandó el escuadrón, con su cuerpo si está la copia;
- «leccion» (30/12/2026): lo que estudió o investigó uno del Escuadrón, con su
  fuente (app/services/biblioteca.py). En `estado`, «estudio» o «investigacion».

Se llena sola desde GitHub (el repo es público), el índice de informes del
cuaderno y las copias de los mails en el Storage (app/services/escuadron_archivo.py).
"""
from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class EscuadronArchivo(Base):
    __tablename__ = "escuadron_archivo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # «pr:190», «commit:<sha>», «correo:<id del mail>» (el de Resend, el uuid de un Message-ID propio o «gm-…») o
    # «leccion:<agente>:<AAAA-MM-DD>:<tema>».
    clave: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    # «pr», «commit», «correo» o «leccion».
    tipo: Mapped[str] = mapped_column(String(12), nullable=False)
    titulo: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    # La descripción del PR, el resto del mensaje del commit o el cuerpo del mail.
    texto: Mapped[str] = mapped_column(Text, nullable=False, default="")
    url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    # Las claves del escuadrón («clara,bruno»).
    autores: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    # Los PR y sus cambios: «abierto», «publicado» o «cerrado». Las lecciones: «estudio» o «investigacion». Los
    # mails, vacío.
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    # El PR del commit o del mail.
    pr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # De un PR, el updated_at de GitHub (para ponerse al día desde ahí).
    actualizado: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        Index("ix_escuadron_archivo_tipo_fecha", "tipo", "fecha"),
        Index("ix_escuadron_archivo_pr", "pr"),
    )
