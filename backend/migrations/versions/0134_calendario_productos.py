"""Calendario: la lista de productos de cada acción (su Excel)

Ivan (30/12/2026): «que en el calendario, en las acciones, esté la opción de subir ese Excel (…) con SKU, descripción,
precio de oferta y precio regular», para cruzarlo después, por SKU, con lo que compran los clientes VIP.

Solo suma una tabla: una fila por acción, con los productos adentro (JSON). Se va con su acción, como los adjuntos. Con
seguridad por fila prendida y sin permisos para `anon` ni `authenticated`, como la 0129. No toca ningún dato que ya esté.

La 0133 la usa una rama abierta (la alerta leída del Escuadrón): esta va colgada de la 0132, la última de `main`.

Revision ID: 0134
Revises: 0132
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0134"
down_revision = "0132"
branch_labels = None
depends_on = None

TABLA = "calendario_productos"


def upgrade() -> None:
    op.create_table(
        TABLA,
        sa.Column("barra_id", sa.String(length=64), sa.ForeignKey("calendario_barras.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("archivo", sa.String(length=255), nullable=False),
        sa.Column("cantidad", sa.Integer(), nullable=False),
        # [[sku, descripción, precio de oferta, precio regular], …], con el SKU ya normalizado.
        sa.Column("productos", sa.JSON(), nullable=False),
        sa.Column("subido_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("subido_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.execute(f"ALTER TABLE public.{TABLA} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon')
             AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
            REVOKE ALL ON public.{TABLA} FROM anon, authenticated;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table(TABLA)
