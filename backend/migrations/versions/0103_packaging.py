"""Pedidos de packaging con flujo propio.

Revision ID: 0103
Revises: 0102
Create Date: 2026-12-06
"""
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0103"
down_revision = "0102"
branch_labels = None
depends_on = None

_PERMISOS_PACKAGING = (
    "packaging.pedido.view",
    "packaging.pedido.create",
    "packaging.tablero.view",
    "packaging.tablero.manage",
)


def _actualizar_permisos(conn, agregar: bool) -> None:
    filas = conn.execute(text("SELECT id, permissions FROM roles WHERE name IN ('Admin', 'Superadmin')"))
    for role_id, permisos in filas.fetchall():
        permisos = json.loads(permisos) if isinstance(permisos, str) else list(permisos or [])
        nuevos = list(permisos)
        for permiso in _PERMISOS_PACKAGING:
            if agregar and permiso not in nuevos:
                nuevos.append(permiso)
            elif not agregar and permiso in nuevos:
                nuevos.remove(permiso)
        if nuevos != permisos:
            conn.execute(
                text("UPDATE roles SET permissions = CAST(:permisos AS json) WHERE id = :id"),
                {"permisos": json.dumps(nuevos), "id": role_id},
            )

    filas = conn.execute(text(
        "SELECT u.id, u.permissions, u.is_superuser, u.role_id, r.name "
        "FROM users u LEFT JOIN roles r ON r.id = u.role_id"
    ))
    for user_id, permisos, superuser, _role_id, role_name in filas.fetchall():
        permisos = json.loads(permisos) if isinstance(permisos, str) else list(permisos or [])
        administrador = superuser or role_name in {"Admin", "Superadmin"} or any(
            permiso in permisos for permiso in ("platform.admin", "platform.users.manage")
        )
        if not administrador:
            continue
        nuevos = list(permisos)
        for permiso in _PERMISOS_PACKAGING:
            if agregar and permiso not in nuevos:
                nuevos.append(permiso)
            elif not agregar and permiso in nuevos:
                nuevos.remove(permiso)
        if nuevos != permisos:
            conn.execute(
                text("UPDATE users SET permissions = CAST(:permisos AS json) WHERE id = :id"),
                {"permisos": json.dumps(nuevos), "id": user_id},
            )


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
    _actualizar_permisos(op.get_bind(), agregar=True)


def downgrade() -> None:
    _actualizar_permisos(op.get_bind(), agregar=False)
    op.drop_index("ix_packaging_solicitudes_asignado_a_id", table_name="packaging_solicitudes")
    op.drop_index("ix_packaging_solicitudes_estado", table_name="packaging_solicitudes")
    op.drop_table("packaging_solicitudes")
