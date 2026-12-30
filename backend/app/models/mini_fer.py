"""Mini Fer, el asistente personal (0138, Ivan 30/12/2026).

Mini Fer no llama a ninguna IA desde la plataforma (sin clave API): la plataforma guarda y muestra; quien piensa y
contesta es una rutina en la nube de Claude, como las del Escuadrón, que entra con la cuenta de agente cada pocos
minutos (skill `mini-fer-correo`). Tres tablas, todas de una sola persona y que solo ve ella:

- `mini_fer_duenas`: quién tiene Mini Fer (con su correo de Outlook, por la rutina) en lugar de Don Tino. La marca
  el superadmin en Administración (nada de mails en el repo). `rutina_vista_at`: la última vez que la rutina miró la
  bandeja (la pantalla lo cuenta).
- `mini_fer_memoria`: lo que Mini Fer aprendió de su dueña (preferencias, cómo le gusta que le escriba, personas y
  temas frecuentes, correcciones) y lo que ella le contó a mano. Ella lo ve, lo corrige y lo borra en «Qué recuerdo de
  vos»; la rutina lo lee al arrancar y lo actualiza al terminar.
- `mini_fer_bandeja`: la conversación y el correo, en una sola línea de tiempo. Lo que ella le escribe (`mensaje`),
  lo que contesta Mini Fer (`respuesta`), los resúmenes de sus correos nuevos importantes (`resumen`) y los
  borradores para mandar (`borrador`). Un borrador se manda solo con el OK de ella en la pantalla; la rutina, en su
  próxima vuelta, lo manda (o lo deja en sus Borradores de Outlook) y cuenta cómo terminó. Lo resuelto queda sin el
  texto, y lo viejo se va solo (app/services/mini_fer.py, `limpiar`).
"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MiniFerDuena(Base):
    __tablename__ = "mini_fer_duenas"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    asignada_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    asignada_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    rutina_vista_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MiniFerRecuerdo(Base):
    __tablename__ = "mini_fer_memoria"
    __table_args__ = (Index("ix_mini_fer_memoria_user", "user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # preferencia | estilo | persona | tema | correccion | dato (mini_fer.TIPOS_DE_RECUERDO)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    texto: Mapped[str] = mapped_column(String(400), nullable=False)
    # Quién lo anotó: «mini_fer» (la rutina, de lo que aprendió) o «usuaria» (lo escribió ella).
    origen: Mapped[str] = mapped_column(String(12), nullable=False, default="mini_fer")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)


class MiniFerBandeja(Base):
    __tablename__ = "mini_fer_bandeja"
    __table_args__ = (Index("ix_mini_fer_bandeja_user_estado", "user_id", "estado"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # De quién es: solo ella lo ve y lo decide.
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # mensaje | respuesta | resumen | borrador (mini_fer.TIPOS)
    tipo: Mapped[str] = mapped_column(String(10), nullable=False)
    # mensaje: pendiente | contestado. respuesta: lista. resumen: nuevo | visto.
    # borrador: propuesto | aprobado | enviado | en_borradores | fallo | descartado.
    estado: Mapped[str] = mapped_column(String(16), nullable=False)
    # Lo que escribió ella, lo que contestó Mini Fer, el resumen del correo (nunca el correo entero) o el texto del
    # borrador. El de un borrador mandado o dejado en Outlook se vacía.
    texto: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # La respuesta: a qué mensaje. El borrador: a qué resumen responde.
    responde_a_id: Mapped[int | None] = mapped_column(ForeignKey("mini_fer_bandeja.id", ondelete="SET NULL"), nullable=True)
    # El id del correo en su Outlook (el que se resume o al que se responde), para que la rutina lo encuentre.
    correo_id: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    de: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    asunto: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    importancia: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    recibido_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    para: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    cc: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # Si la respuesta va a todos los del hilo.
    a_todos: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Lo que hay que adjuntarle (el conector no adjunta: queda en sus Borradores para que lo adjunte ella).
    adjuntos: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    # Lo que eligió ella al aprobar: «enviar» (que la rutina lo mande) o «borrador» (que lo deje en su Outlook).
    como: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    # Las páginas de donde sacó algo una respuesta: [{"titulo", "url"}].
    fuentes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    decidido_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resuelto_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Lo que contó la rutina al resolverlo (si falló, por qué), en una línea.
    nota: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)
