"""productos relacionados: un producto de Tienda Inglesa con sus pares en las otras cadenas

Ivan (03/12/2026), por lo que pidió Santiago de pricing: relacionar, por
ejemplo, la Coca-Cola de 2 L de Tienda Inglesa con la de Ta-Ta, El Dorado,
GDU y FarmaShop, y tenerlas juntas en una lista de monitoreo para ver los
cambios sin buscar cada vez.

- `relaciones`: el producto de Tienda Inglesa de cada relación, adentro de
  una lista. Su id es el código interno de Core Tienda (R-000123).
- `watchlists.tipo`: «monitoreo» (todas las que ya existen) o «relacionada».
- `watchlist_items`: los productos de las otras cadenas siguen siendo ítems
  de la lista (así se chequean y avisan como siempre), con a qué relación
  pertenecen, cuánto coinciden, cómo se encontraron, su foto y si Doña Tina
  vio que la foto es otra. Además, para todas las listas, el precio de lista
  (para saber si está de oferta) y el código de barras que mandó la cadena.

Ocupa poco: ninguna imagen, solo links y números. La vuelta atrás borra las
relaciones y las columnas nuevas; los ítems y las listas quedan.

Revision ID: 0099
Revises: 0097
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0099"
down_revision = "0098"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("watchlists", sa.Column("tipo", sa.String(20), nullable=False, server_default="monitoreo"))
    op.create_table(
        "relaciones",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("watchlist_id", sa.Integer(), sa.ForeignKey("watchlists.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ti_sku", sa.String(40), nullable=False),
        sa.Column("ti_nombre", sa.String(300), nullable=False),
        sa.Column("ti_marca", sa.String(120), nullable=True),
        sa.Column("ti_moneda", sa.String(10), nullable=True),
        sa.Column("ti_precio", sa.Float(), nullable=True),
        sa.Column("ti_oferta", sa.Float(), nullable=True),
        sa.Column("ti_foto", sa.String(200), nullable=True),
        sa.Column("ti_gtin", sa.String(20), nullable=True),
        sa.Column("creado_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("ultimo_chequeo", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("watchlist_id", "ti_sku", name="uq_relaciones_lista_sku"),
    )
    op.create_index("ix_relaciones_watchlist_id", "relaciones", ["watchlist_id"])
    op.add_column("watchlist_items", sa.Column("precio_lista", sa.Float(), nullable=True))
    op.add_column("watchlist_items", sa.Column("barcode", sa.String(40), nullable=True))
    op.add_column("watchlist_items", sa.Column(
        "relacion_id", sa.Integer(), sa.ForeignKey("relaciones.id", ondelete="SET NULL"), nullable=True,
    ))
    op.create_index("ix_watchlist_items_relacion_id", "watchlist_items", ["relacion_id"])
    op.add_column("watchlist_items", sa.Column("coincidencia", sa.Integer(), nullable=True))
    op.add_column("watchlist_items", sa.Column("como", sa.String(20), nullable=True))
    op.add_column("watchlist_items", sa.Column("imagen", sa.String(500), nullable=True))
    op.add_column("watchlist_items", sa.Column("foto_distinta", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("watchlist_items", "foto_distinta")
    op.drop_column("watchlist_items", "imagen")
    op.drop_column("watchlist_items", "como")
    op.drop_column("watchlist_items", "coincidencia")
    op.drop_index("ix_watchlist_items_relacion_id", table_name="watchlist_items")
    op.drop_column("watchlist_items", "relacion_id")
    op.drop_column("watchlist_items", "barcode")
    op.drop_column("watchlist_items", "precio_lista")
    op.drop_index("ix_relaciones_watchlist_id", table_name="relaciones")
    op.drop_table("relaciones")
    op.drop_column("watchlists", "tipo")
