"""Qué está haciendo cada integrante del Escuadrón Lechuza (0112).

Ivan (14/12/2026): la oficina del Escuadrón, en pixel art, para «ver cómo
están trabajando, qué están haciendo… si está descansando, si está
trabajando, si está buscando cosas por su cuenta». Los agentes siguen en la
nube de Anthropic; desde ahí avisan acá qué hacen y hasta cuándo (PUT
/escuadron/estado/{agente}, con el permiso escuadron.contar). Una fila por
integrante: la última que avisó. Pasado `hasta`, vuelve a lo de siempre (ver
app/services/escuadron.py, estado_de).

Desde la 0113 (Ivan, 14/12/2026: «que realmente funcione como un microsistema
dentro de nuestro sistema») cada uno además deja en su escritorio lo último
que entregó hoy (`entrega`, con el enlace a la pantalla donde se ve) y, si
algo se trabó, un cartel (`alerta`): por ejemplo, Valentina con las campañas
del día y el cartel rojo si una cadena no salió completa.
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
    # Lo último que entregó (se ve en su escritorio el mismo día, hora de
    # Montevideo): «Las campañas de hoy de la competencia». El enlace es una
    # ruta de la plataforma («/clientes-vip») o vacío; nunca un link de afuera.
    entrega: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    entrega_enlace: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    entrega_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # El cartel rojo de su escritorio: «No salieron completas: Ta-Ta, El Dorado».
    # Vacío, no hay. Una entrega nueva lo saca.
    alerta: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    alerta_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # El último cartel que alguien leyó («Ya lo leí», 0133; Ivan, 29/12/2026: «una vez lo leo,
    # basta») y cuándo: el mismo texto no vuelve a prenderse ese día (hora de Montevideo).
    alerta_leida: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    alerta_leida_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
