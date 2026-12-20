"""los pedidos de cambios que llegan por mail: de qué mail salieron

Ivan (20/12/2026): «lo ideal es que si a Valentina le llega algo así, o a quien le llegue algo así, lo
sumen al tablero… que puedan armar los pedidos que le pide la gente». Un pedido que entra por mail queda
en la pizarra como los del chat, y además guarda de qué mail salió (el id de Resend) y a qué casilla del
Escuadrón llegó, para que el plan se mande en ese mismo hilo y la respuesta («me parece bien») vuelva al
agente que lo recibió.

Revision ID: 0118
Revises: 0117
Create Date: 2026-12-20
"""
import sqlalchemy as sa
from alembic import op

revision = "0118"
down_revision = "0117"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pizarra_escuadron", sa.Column("correo_id", sa.String(100), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("correo_casilla", sa.String(200), nullable=True))
    # Un mail, un pedido: si la rutina lo vuelve a leer, no se anota dos veces.
    op.create_index("ix_pizarra_correo_id", "pizarra_escuadron", ["correo_id"], unique=True,
                    postgresql_where=sa.text("correo_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("ix_pizarra_correo_id", table_name="pizarra_escuadron")
    op.drop_column("pizarra_escuadron", "correo_casilla")
    op.drop_column("pizarra_escuadron", "correo_id")
