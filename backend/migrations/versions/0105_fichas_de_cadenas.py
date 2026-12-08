"""la ficha: el número de cada cadena para cada SKU de Tienda Inglesa

Ivan (07/12/2026): «la idea es que vos encuentres el número que tenga cada
uno de los lugares… para distinguir sus propios productos y nosotros
utilizando ese número poder relacionarlo con el SKU que tenemos de tienda
inglesa». Una fila por SKU y cadena. Ver app/models/ficha_cadena.py.

Revision ID: 0105
Revises: 0104
Create Date: 2026-12-07
"""
import sqlalchemy as sa
from alembic import op

revision = "0105"
down_revision = "0104"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fichas_cadenas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ti_sku", sa.String(40), nullable=False),
        sa.Column("grupo", sa.String(50), nullable=False),
        sa.Column("codigo", sa.String(120), nullable=False),
        sa.Column("nombre", sa.String(300), nullable=False),
        sa.Column("url", sa.String(500), nullable=True),
        sa.Column("barcode", sa.String(40), nullable=True),
        sa.Column("como", sa.String(20), nullable=False),
        sa.Column("coincidencia", sa.Float(), nullable=True),
        sa.Column("actualizado_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("ti_sku", "grupo", name="uq_fichas_cadenas_sku_grupo"),
    )
    op.create_index("ix_fichas_cadenas_grupo_codigo", "fichas_cadenas", ["grupo", "codigo"])


def downgrade() -> None:
    op.drop_index("ix_fichas_cadenas_grupo_codigo", table_name="fichas_cadenas")
    op.drop_table("fichas_cadenas")
