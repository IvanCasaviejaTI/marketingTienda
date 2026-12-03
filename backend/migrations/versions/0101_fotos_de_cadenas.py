"""las fotos de las otras cadenas, guardadas para siempre

Ivan (03/12/2026): las fotos de los productos relacionados, ya achicadas para
la pantalla (unos 3 KB cada una), quedan guardadas sin vencimiento para no
volver a bajarlas cada semana. Ver app/models/foto_de_cadena.py.

Revision ID: 0101
Revises: 0100
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0101"
down_revision = "0100"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fotos_de_cadenas",
        sa.Column("url_hash", sa.String(64), primary_key=True),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("jpeg", sa.LargeBinary(), nullable=False),
        sa.Column("tamano", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("fotos_de_cadenas")
