"""la pizarra recuerda cuándo cada tarjeta pasó a «en curso»

El cronograma de proyectos (0126) toma el inicio real de cada etapa de sus
tarjetas. La revisión del 22/12/2026 vio que casi nunca lo encontraba: solo
cuando la tarjeta pasaba a «en curso» después de engancharla. Las que se
crean ya en curso, o que se enganchan andando, quedaban sin inicio.

pizarra_escuadron.en_curso_at: la primera vez que la tarjeta pasó a «en
curso» (escuadron_pizarra.anotar y cambiar lo ponen). Vacío en las de antes
de esta migración: no se inventa; para esas el cronograma usa cuándo se
aprobó el plan o cuándo se creó la tarjeta, y lo dice en el historial.

Revision ID: 0127
Revises: 0126
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = "0127"
down_revision = "0126"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pizarra_escuadron", sa.Column("en_curso_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("pizarra_escuadron", "en_curso_at")
