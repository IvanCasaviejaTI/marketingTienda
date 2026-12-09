"""la cantidad de cada producto en el surtido de una lista relacionada

Ivan (08/12/2026): «poder ir viendo todos los días en qué lugar es el que me
conviene hacer mi surtido y en qué lugar no me conviene hacerlo… y la
explicación de por qué». Busca UN lugar donde comprar todo, sin dividir la
compra. Para sumar cuánto sale el surtido en Tienda Inglesa y en cada cadena
hace falta saber cuántas unidades lleva de cada producto: cada relación (el
producto de Tienda de una lista relacionada) pasa a tener su `cantidad`. Las
que ya están quedan en 1; la cambia el dueño de la lista en la pestaña
Relacionadas (PUT /relacionados/{id}/cantidad) o el archivo de «Cargar
relaciones (archivo)». La cuenta la hace la pantalla
(frontend/lib/precios/canasta.ts): esta migración solo agrega la columna.

Revision ID: 0109
Revises: 0108
Create Date: 2026-12-08
"""
import sqlalchemy as sa
from alembic import op

revision = "0109"
down_revision = "0108"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("relaciones", sa.Column("cantidad", sa.Float(), nullable=False, server_default=sa.text("1")))


def downgrade() -> None:
    op.drop_column("relaciones", "cantidad")
