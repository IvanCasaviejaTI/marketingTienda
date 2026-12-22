"""La salud de la plataforma (0126): qué anda, qué no anda y qué no se pudo probar, función por función.

Ivan (22/12/2026): «tienen que probar toda la app… y tener la seguridad de qué anda y qué no anda». Cada función del
mapa de pruebas (app/data/mapa_de_pruebas.json) tiene una fila por entorno con su último resultado: el de la prueba
de la mañana en producción (con la cuenta de pruebas del Escuadrón) o el de la sesión de cada noche en la copia. Lo
escriben las rutinas (POST /escuadron/salud/resultados) y lo muestra el panel «Salud de la plataforma» de la oficina.

- salud_plataforma: una fila por (clave, entorno), con desde cuándo está así, cuánto tardó, el error, la evidencia
  (la clave de la captura en el Storage, nunca la imagen) y los últimos 20 resultados. Unas 600 filas como mucho.
- salud_corridas: cada corrida (la de la mañana, una sesión de la noche), con su versión, sus cuentas y lo que gastó
  de IA (de ai_usage_logs).
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SaludPlataforma(Base):
    __tablename__ = "salud_plataforma"
    __table_args__ = (UniqueConstraint("clave", "entorno", name="uq_salud_plataforma_clave_entorno"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # La clave del mapa («rrss.validar-planilla»); nunca se renombra.
    clave: Mapped[str] = mapped_column(String(80), nullable=False)
    # «produccion» o «copia».
    entorno: Mapped[str] = mapped_column(String(12), nullable=False)
    # «anda», «no_anda» o «no_se_pudo» (con su motivo en error).
    estado: Mapped[str] = mapped_column(String(12), nullable=False)
    # Desde cuándo está en este estado (el primer resultado igual de la racha).
    desde_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    probado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Lo que no cambia el color: «lento», «falló una vez y a la segunda anduvo», «en el celular desborda».
    avisos: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    detalle: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    # La clave de la captura en el Storage privado (bucket «salud-plataforma»).
    evidencia: Mapped[str | None] = mapped_column(String(300), nullable=True)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # «humo» (la prueba de la mañana), «exploratoria», «noche» o «manual».
    origen: Mapped[str] = mapped_column(String(16), nullable=False)
    # Quién del Escuadrón lo probó: «ramiro», «martina»…
    quien: Mapped[str | None] = mapped_column(String(30), nullable=True)
    corrida: Mapped[str | None] = mapped_column(String(64), nullable=True)
    probado_por_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    ultima_vez_anduvo_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fallas_seguidas: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # Los últimos 20 resultados: [{"at": iso, "estado": ..., "ms": ...}], del más viejo al más nuevo.
    historial: Mapped[list] = mapped_column(JSON, nullable=False, default=list)


class SaludCorrida(Base):
    __tablename__ = "salud_corridas"

    # Lo arma el script: «humo-produccion-2026-12-22T09:40Z», por ejemplo.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    origen: Mapped[str] = mapped_column(String(16), nullable=False)
    entorno: Mapped[str] = mapped_column(String(12), nullable=False)
    empezo_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    termino_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # El commit que estaba desplegado (de /health).
    commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    andan: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    no_andan: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    no_se_pudo: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    costo_ia_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    notas: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    quien: Mapped[str | None] = mapped_column(String(30), nullable=True)
    probado_por_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
