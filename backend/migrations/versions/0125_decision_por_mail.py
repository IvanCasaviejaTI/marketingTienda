"""la decisión de Ivan por mail: cuándo llegó a la pizarra y hasta dónde vio el PR

Ivan (22/12/2026): «NO ENTIENDO POR QUÉ no pueden publicar desde el mail, me parece cualquiera». Su palabra
clave por mail (A PRODUCCIÓN, A PRUEBAS, NO) vale lo mismo que el botón de la tarjeta y la hace el publicador
(app/services/decision_por_correo.py). Una decisión por mail tiene tres horas distintas, y con una sola columna
(decision_at) se mezclaban (la revisión del 22/12/2026):

- decision_at: cuándo decidió Ivan (la hora de su mail). Con ella se ve cuál vale si decidió dos veces.
- decision_llego_at (nueva): cuándo llegó a la pizarra. La rutina del correo pasa el mail hasta una hora
  después (o a la mañana siguiente): los 40 minutos de paciencia del publicador y el «Está tardando más de lo
  normal» de la tarjeta se cuentan desde acá. Antes se usaba `actualizado`, que cambia con cualquier cosa que
  se le toque a la tarjeta.
- decision_corte_at (nueva): hasta dónde vio el PR. Ivan decide sobre el informe que le llegó, que salió horas
  antes que su respuesta: el publicador no publica lo que llegó al PR después de esta hora. Vacía (el botón),
  vale decision_at.

Las dos son nulas y no se llenan para atrás: sin ellas, todo sigue como antes (vale decision_at).

Revision ID: 0125
Revises: 0124
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = "0125"
down_revision = "0124"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pizarra_escuadron", sa.Column("decision_llego_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("pizarra_escuadron", sa.Column("decision_corte_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("pizarra_escuadron", "decision_corte_at")
    op.drop_column("pizarra_escuadron", "decision_llego_at")
