from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, UniqueConstraint, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FacturacionMovimiento(Base):
    """Ledger de presupuesto -- una fila por entrada/salida confirmada desde
    el flujo de revisión de una factura, siempre asociada a una cuenta
    (FacturacionCuenta).

    documento_id es nullable a propósito: un gasto cargado a mano, sin
    factura (30/12/2026), no tiene documento y queda con sin_comprobante.
    Numeric (no Float) para el monto -- es dinero real, no debe acumular
    error de redondeo.

    Anular (0136, Ivan 30/12/2026): un movimiento confirmado no se borra.
    Quien administra Finanzas lo anula con un motivo (anulado_en,
    anulado_por_id, anulado_motivo): sigue en la lista, tachado, pero deja
    de sumar al presupuesto, y queda en audit_logs. Deshacer la anulación
    vacía las tres columnas (lo de antes queda en audit_logs).

    cuenta_id es nullable a nivel de columna (para no romper filas viejas
    de antes de que existiera el concepto de cuenta), pero el flujo de
    confirmación exige elegir una cuenta para cualquier movimiento nuevo --
    ver ConfirmarDocumentoRequest en la ruta. ondelete=RESTRICT porque
    "eliminar" una cuenta desde el panel de administración nunca hace un
    DELETE de verdad (solo la marca inactiva, ver FacturacionCuenta) -- este
    RESTRICT es una red de seguridad extra para que ni por error se pueda
    borrar una cuenta con movimientos asociados."""

    __tablename__ = "facturacion_movimientos"
    __table_args__ = (
        UniqueConstraint("documento_id", name="uq_facturacion_movimientos_documento_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10), nullable=False)  # entrada | salida
    monto: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)  # siempre positivo, el signo lo da `tipo`
    moneda: Mapped[str] = mapped_column(String(10), nullable=False, default="UYU")
    concepto: Mapped[str] = mapped_column(String(300), nullable=False)
    proveedor_marca: Mapped[str | None] = mapped_column(String(200), nullable=True)
    numero_factura: Mapped[str | None] = mapped_column(String(100), nullable=True)  # informativo, no numeración fiscal
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    cuenta_id: Mapped[int | None] = mapped_column(
        ForeignKey("facturacion_cuentas.id", ondelete="RESTRICT"), nullable=True
    )
    documento_id: Mapped[int | None] = mapped_column(
        ForeignKey("facturacion_documentos.id", ondelete="SET NULL"), nullable=True
    )
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Cargado a mano, sin factura ni foto («Cargar un gasto sin factura», 0136).
    sin_comprobante: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    # Vacío = vigente (suma). Con fecha = anulado: no suma, pero sigue en la lista (0136).
    anulado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    anulado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    anulado_motivo: Mapped[str | None] = mapped_column(String(300), nullable=True)
