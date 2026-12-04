"""Pedidos de packaging con flujo propio.

Revision ID: 0102
Revises: 0101
Create Date: 2026-12-04
"""
import sqlalchemy as sa
from alembic import op

revision = "0102"
down_revision = "0101"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "packaging_solicitudes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("producto", sa.String(length=180), nullable=False),
        sa.Column("tipo_trabajo", sa.String(length=30), nullable=False),
        sa.Column("detalle_trabajo", sa.Text(), nullable=True),
        sa.Column("troquel", sa.Text(), nullable=True),
        sa.Column("legales", sa.Text(), nullable=True),
        sa.Column("tiene_octogonos", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("cantidad_octogonos", sa.Integer(), nullable=True),
        sa.Column("codigo_ean", sa.String(length=32), nullable=True),
        sa.Column("referencias", sa.Text(), nullable=True),
        sa.Column("manual", sa.String(length=20), nullable=False),
        sa.Column("estado", sa.String(length=32), nullable=False, server_default="diseno"),
        sa.Column("asignado_a_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("creado_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_packaging_solicitudes_estado", "packaging_solicitudes", ["estado"])
    op.create_index("ix_packaging_solicitudes_asignado_a_id", "packaging_solicitudes", ["asignado_a_id"])


def downgrade() -> None:
    op.drop_index("ix_packaging_solicitudes_asignado_a_id", table_name="packaging_solicitudes")
    op.drop_index("ix_packaging_solicitudes_estado", table_name="packaging_solicitudes")
    op.drop_table("packaging_solicitudes")
