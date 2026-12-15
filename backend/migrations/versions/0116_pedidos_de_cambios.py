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
lo que dijo si quería cambiar algo (respuesta). Los estados nuevos: plan_listo,
aprobado, para_ivan y descartado; la regla de la base (ck_pizarra_estado, de la
0114) se cambia para aceptarlos (las pruebas con base lo encontraron: sin esto,
el primer plan daba error).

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

ESTADOS_DE_ANTES = ("anotado", "en_curso", "hecho")
ESTADOS = ("anotado", "plan_listo", "aprobado", "en_curso", "para_ivan", "hecho", "descartado")


def _regla(estados) -> str:
    return "estado IN (" + ", ".join(f"'{e}'" for e in estados) + ")"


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
    op.drop_constraint("ck_pizarra_estado", "pizarra_escuadron", type_="check")
    op.create_check_constraint("ck_pizarra_estado", "pizarra_escuadron", _regla(ESTADOS))


def downgrade() -> None:
    # Lo que quedó en un estado nuevo vuelve al más parecido de los de antes.
    op.execute("UPDATE pizarra_escuadron SET estado = 'anotado' WHERE estado IN ('plan_listo', 'aprobado')")
    op.execute("UPDATE pizarra_escuadron SET estado = 'en_curso' WHERE estado = 'para_ivan'")
    op.execute("UPDATE pizarra_escuadron SET estado = 'hecho' WHERE estado = 'descartado'")
    op.drop_constraint("ck_pizarra_estado", "pizarra_escuadron", type_="check")
    op.create_check_constraint("ck_pizarra_estado", "pizarra_escuadron", _regla(ESTADOS_DE_ANTES))
    for columna in ("respuesta", "aprobado_at", "aprobado_por_id", "pr", "plan", "pantalla", "agente", "pedido_por_id"):
        op.drop_column("pizarra_escuadron", columna)
