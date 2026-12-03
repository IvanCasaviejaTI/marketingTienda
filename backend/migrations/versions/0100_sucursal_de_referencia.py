"""sucursal de referencia por lista, y «No está cargado en esta sucursal»

Ivan (03/12/2026): cada cadena tiene UNA sucursal de referencia fija de
Montevideo. Si el producto no está cargado en esa sucursal (falta de stock,
no lo venden ahí o no llegó), la relación queda igual, sin precio, y la
pantalla dice «No está cargado en esta sucursal». En el chequeo diario,
igual: si un día no aparece en su sucursal, se marca así; no es un error ni
se borra.

La sucursal de referencia de cada cadena se puede cambiar por lista
(`watchlists.sucursales_referencia`, {"Disco": "103", ...}; la que no está
va con la de Montevideo por defecto). Al cambiarla, los ítems de esa cadena
pasan a la nueva con su precio, y como un cambio de sucursal no es un cambio
de precio, cada precio del historial dice de qué sucursal es
(`watchlist_precio_historial.sucursal_id`): el «antes» compara solo precios
de la misma sucursal. Los que ya están se completan con la sucursal de su
ítem (hasta hoy ningún ítem cambió de sucursal).

La vuelta atrás vuelve a pedir el precio: los ítems sin precio quedan en 0
para poder hacerlo (no se borra ninguno).

Revision ID: 0100
Revises: 0099
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0100"
down_revision = "0099"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("watchlist_items", "precio_actual", existing_type=sa.Float(), nullable=True)
    op.add_column("watchlists", sa.Column("sucursales_referencia", sa.JSON(), nullable=True))
    op.add_column("watchlist_precio_historial", sa.Column("sucursal_id", sa.String(50), nullable=True))
    op.execute(
        "UPDATE watchlist_precio_historial h SET sucursal_id = i.sucursal_id "
        "FROM watchlist_items i WHERE i.id = h.watchlist_item_id AND i.sucursal_id IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_column("watchlist_precio_historial", "sucursal_id")
    op.drop_column("watchlists", "sucursales_referencia")
    op.execute("UPDATE watchlist_items SET precio_actual = 0 WHERE precio_actual IS NULL")
    op.alter_column("watchlist_items", "precio_actual", existing_type=sa.Float(), nullable=False)
