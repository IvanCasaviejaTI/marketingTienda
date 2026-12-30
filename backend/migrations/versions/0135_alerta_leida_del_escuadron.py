"""el cartel del Escuadrón, una vez leído, no vuelve a prenderse ese día

Ivan (29/12/2026), del cartel rojo «!» arriba de un escritorio en La oficina: «ya entendí, una vez lo
leo, basta». Desde ahora, quien administra el Escuadrón toca «Ya lo leí» (POST
/escuadron/alerta/{agente}/leida) y el cartel se va; si el agente lo repite con el mismo texto el mismo
día (hora de Montevideo), no se vuelve a prender. Otro texto, o al día siguiente, sí.

- escuadron_estados.alerta_leida: el texto del último cartel que se leyó («» si no hay).
- escuadron_estados.alerta_leida_en: cuándo se leyó.

Solo dos columnas en una tabla que ya existe: sin datos nuevos de nadie y sin cambiar permisos.

Iba a ser la 0133 (la 0134 de main la dejó libre para esta rama), pero la 0134 entró antes colgada de
la 0132: para que quede una sola cabeza, esta es la siguiente, colgada de la 0134. La 0133 no existe.

Revision ID: 0135
Revises: 0134
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0135"
down_revision = "0134"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("escuadron_estados", sa.Column("alerta_leida", sa.String(300), nullable=False, server_default=""))
    op.add_column("escuadron_estados", sa.Column("alerta_leida_en", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("escuadron_estados", "alerta_leida_en")
    op.drop_column("escuadron_estados", "alerta_leida")
