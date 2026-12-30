"""Clientes VIP: si cada cliente compró con promoción y cuánto descuento usó (Ecosistema, etapa 4)

La tarjeta #60 de la pizarra (29/12/2026): «cuando llegue la promoción por línea del ticket (en el Excel de noviembre
que manda Fidelidad y después en Marketing Cloud, pedido a Max), medir cliente por cliente si compró con la promo y
cuánto descuento usó». Hoy ese dato no llegó: la carga queda lista para cuando venga y la pantalla dice «Acá va».

- vip_cliente_mes.venta_promo: la venta sin IVA de las líneas con promoción de ese cliente en ese mes. NULL: el archivo
  de ese mes no trae la promoción (ni la columna de la promoción ni la del descuento): «Acá va». 0: la trae y el
  cliente no compró nada con promoción.
- vip_cliente_mes.descuento: el descuento de esas líneas, en pesos enteros. NULL: el archivo no trae el monto del
  descuento (puede traer solo cuál es la promoción, o el % de descuento).

Solo dos columnas que admiten vacío en una tabla que ya existe: Postgres no reescribe la tabla y lo cargado (el
noviembre de producción, entre otros) queda igual, con las dos en NULL. La tabla ya tiene la seguridad por fila de
siempre. Va detrás de la 0138 (Mini Fer).

Revision ID: 0140
Revises: 0138
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0140"
down_revision = "0138"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vip_cliente_mes", sa.Column("venta_promo", sa.Integer(), nullable=True))
    op.add_column("vip_cliente_mes", sa.Column("descuento", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("vip_cliente_mes", "descuento")
    op.drop_column("vip_cliente_mes", "venta_promo")
