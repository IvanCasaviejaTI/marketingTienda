"""los precios en dólares, como los muestra cada sitio: la primera vez sin aviso

Ivan (07/12/2026): los precios en dólares tienen que ser los que muestra el
e-commerce. Desde ahora se pasan con la cotización de cada sitio (GDU, Ta-Ta,
El Dorado, CoverCompany) y no con la del BROU ni dejándolos en pesos. Lo que
ya estaba guardado en las listas cambia en el primer chequeo, pero no porque
la cadena haya cambiado el precio: ese cambio se guarda sin avisar.
`corregir_sin_aviso` marca esos productos y el chequeo la apaga
(watchlist_service.aplicar_chequeo).

Revision ID: 0104
Revises: 0103
Create Date: 2026-12-07
"""
import sqlalchemy as sa
from alembic import op

revision = "0104"
down_revision = "0103"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("watchlist_items", sa.Column("corregir_sin_aviso", sa.Boolean(), nullable=False,
                                               server_default=sa.false()))
    op.execute(
        "UPDATE watchlist_items SET corregir_sin_aviso = true "
        "WHERE (tienda IN ('Disco', 'Devoto', 'Geant') AND moneda = 'USD') "
        "OR tienda IN ('Ta-Ta', 'ElDorado', 'CoverCompany')"
    )


def downgrade() -> None:
    op.drop_column("watchlist_items", "corregir_sin_aviso")
