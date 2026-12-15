"""la decisión de Ivan en la pizarra: A PRUEBAS, A PRODUCCIÓN o NO, con un botón

Ivan (15/12/2026): «no di el ok del filtro y me decís que ya está en produ,
tendría que haber un lugar para que yo dé el ok o no». Un pedido de cambio
hecho (para_ivan, con su PR) espera la decisión de Ivan en su tarjeta de la
pizarra: decision (a_pruebas, a_produccion o no), quién y cuándo. La hace el
Escuadrón (la rutina de los pedidos) y deja cuándo la hizo y qué pasó
(decision_hecha_at, decision_nota).

Revision ID: 0117
Revises: 0116
Create Date: 2026-12-15
"""
import sqlalchemy as sa
from alembic import op

revision = "0117"
down_revision = "0116"
branch_labels = None
depends_on = None

DECISIONES = ("a_pruebas", "a_produccion", "no")


def _regla() -> str:
    return "decision IS NULL OR decision IN (" + ", ".join(f"'{d}'" for d in DECISIONES) + ")"


def upgrade() -> None:
    op.add_column("pizarra_escuadron", sa.Column("decision", sa.String(12), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("decision_por_id", sa.Integer,
                                                 sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("decision_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("decision_hecha_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("decision_nota", sa.String(300), nullable=False, server_default=""))
    op.create_check_constraint("ck_pizarra_decision", "pizarra_escuadron", _regla())


def downgrade() -> None:
    op.drop_constraint("ck_pizarra_decision", "pizarra_escuadron", type_="check")
    for columna in ("decision_nota", "decision_hecha_at", "decision_at", "decision_por_id", "decision"):
        op.drop_column("pizarra_escuadron", columna)
