"""Finanzas: anular un movimiento y cargar un gasto sin factura

Lo que aprobó Ivan (30/12/2026):

- Anular un movimiento ya confirmado: quien administra Finanzas (facturacion.manage) lo anula con un motivo
  obligatorio. No se borra: queda en la lista tachado («Anulado por X el día Y: motivo»), deja de sumar al
  presupuesto y queda en la auditoría (audit_logs). Se puede deshacer.
  - facturacion_movimientos.anulado_en: cuándo se anuló (vacío = vigente, suma).
  - facturacion_movimientos.anulado_por_id: quién lo anuló.
  - facturacion_movimientos.anulado_motivo: por qué (hasta 300).
- Cargar un gasto a mano, sin archivo: queda marcado «sin comprobante».
  - facturacion_movimientos.sin_comprobante: false para todo lo que ya había (siempre nació de una factura).

Solo columnas nuevas en una tabla que ya existe: los movimientos de hoy quedan vigentes y con comprobante. Sin
permisos nuevos: anular usa el de gestión que ya existía (facturacion.manage, el de Cuentas).

Revision ID: 0136
Revises: 0135
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0136"
down_revision = "0135"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("facturacion_movimientos", sa.Column("anulado_en", sa.DateTime(timezone=True), nullable=True))
    op.add_column("facturacion_movimientos", sa.Column(
        "anulado_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("facturacion_movimientos", sa.Column("anulado_motivo", sa.String(300), nullable=True))
    op.add_column("facturacion_movimientos", sa.Column(
        "sin_comprobante", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("facturacion_movimientos", "sin_comprobante")
    op.drop_column("facturacion_movimientos", "anulado_motivo")
    op.drop_column("facturacion_movimientos", "anulado_por_id")
    op.drop_column("facturacion_movimientos", "anulado_en")
