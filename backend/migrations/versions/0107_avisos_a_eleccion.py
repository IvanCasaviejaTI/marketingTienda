"""avisos a elección: cada persona prende o apaga los avisos de cada lista y producto

Ivan (08/12/2026): «no quiero que me llegue siempre que se cambia, quiero
poder marcar cuál quiero notificación y de cuál no quiero». Una campanita
por lista y, en las relacionadas, una por producto de Tienda Inglesa. Es de
cada persona (las listas se comparten). Se guarda solo lo que alguien
cambió: sin fila, avisa como siempre, así que nadie deja de recibir lo que
ya recibe sin decidirlo. Ver app/models/preferencia_de_aviso.py.

Revision ID: 0107
Revises: 0106
Create Date: 2026-12-08
"""
import sqlalchemy as sa
from alembic import op

revision = "0107"
down_revision = "0106"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "preferencias_de_avisos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("watchlist_id", sa.Integer(), sa.ForeignKey("watchlists.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relacion_id", sa.Integer(), sa.ForeignKey("relaciones.id", ondelete="CASCADE"), nullable=True),
        sa.Column("avisos", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "uq_preferencias_de_avisos_lista", "preferencias_de_avisos", ["user_id", "watchlist_id"], unique=True,
        postgresql_where=sa.text("relacion_id IS NULL"),
    )
    op.create_index(
        "uq_preferencias_de_avisos_relacion", "preferencias_de_avisos", ["user_id", "relacion_id"], unique=True,
        postgresql_where=sa.text("relacion_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_preferencias_de_avisos_relacion", table_name="preferencias_de_avisos")
    op.drop_index("uq_preferencias_de_avisos_lista", table_name="preferencias_de_avisos")
    op.drop_table("preferencias_de_avisos")
