"""los pedidos de cambios: un admin le pide algo a un agente y sigue el plan

Ivan (15/12/2026): «viene Emi y le pide quiero hacer cambios en la plataforma
(esto solo puede pedirlo un administrador) y ahí Valentina escucha y sugiere;
si no se puede con lo que hay, recomienda desarrollo, le pide al Escuadrón,
se arma un plan y manda mensaje en el chat con el plan a la persona admin que
pidió los cambios… dice che me parece ok y entonces… ese plan me llega a mí y
a la persona que lo pidió y desde ahí yo doy el ok a pruebas o a producción o
el no, como siempre».

En la pizarra de la oficina (pizarra_escuadron), cada pedido de cambio guarda
quién lo pidió (pedido_por_id), a qué agente y desde qué pantalla, el plan que
arma el Escuadrón, el PR cuando está hecho, quién aprobó el plan y cuándo, y
lo que dijo si quería cambiar algo (respuesta). Los estados nuevos (texto, sin
tocar la columna): plan_listo, aprobado, para_ivan y descartado.

Revision ID: 0116
Revises: 0115
Create Date: 2026-12-15
"""
import sqlalchemy as sa
from alembic import op

revision = "0116"
down_revision = "0115"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pizarra_escuadron", sa.Column("pedido_por_id", sa.Integer,
                                                 sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("agente", sa.String(20), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("pantalla", sa.String(120), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("plan", sa.Text, nullable=False, server_default=""))
    op.add_column("pizarra_escuadron", sa.Column("pr", sa.String(300), nullable=False, server_default=""))
    op.add_column("pizarra_escuadron", sa.Column("aprobado_por_id", sa.Integer,
                                                 sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("aprobado_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("respuesta", sa.Text, nullable=False, server_default=""))


def downgrade() -> None:
    for columna in ("respuesta", "aprobado_at", "aprobado_por_id", "pr", "plan", "pantalla", "agente", "pedido_por_id"):
        op.drop_column("pizarra_escuadron", columna)
