"""la venta VIP por día (y por día y categoría), para medir los eventos

Ivan (21/12/2026), sobre «Eventos comerciales: ¿valieron la pena?» del informe
de Clientes VIP: «¿esto no podés extraerlo del calendario? Se supone que la
aplicación debe conectarse con todo». Los eventos salen del Calendario
(calendario_barras); para medir cada uno hace falta la venta por día, que el
archivo trae (una fila por línea de ticket, con su fecha) pero la carga
guardaba solo por mes. Desde esta migración, la carga guarda también:

- vip_dia: los totales de cada día (venta, margen, compras y clientes
  distintos que compraron ese día);
- vip_dia_categoria: los de cada día y categoría (venta, margen y compras que
  la incluyeron), sin clientes.

Sin ningún dato de un cliente: son totales. Igual son un derivado de los datos
VIP: como en la 0102 y la 0120, con seguridad por fila prendida y sin permisos
para `anon` ni `authenticated` (la API de datos de Supabase). Son chicas: un
año son unas 365 filas y unas 15.000.

Revision ID: 0121
Revises: 0120
Create Date: 2026-12-21
"""
import sqlalchemy as sa
from alembic import op

revision = "0121"
down_revision = "0120"
branch_labels = None
depends_on = None

_TABLAS = ("vip_dia", "vip_dia_categoria")


def upgrade() -> None:
    op.create_table(
        "vip_dia",
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("venta", sa.BigInteger(), nullable=False),
        sa.Column("margen", sa.BigInteger(), nullable=False),
        sa.Column("tickets", sa.Integer(), nullable=False),
        sa.Column("clientes", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("fecha"),
    )
    op.create_table(
        "vip_dia_categoria",
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("categoria", sa.String(120), nullable=False),
        sa.Column("venta", sa.BigInteger(), nullable=False),
        sa.Column("margen", sa.BigInteger(), nullable=False),
        sa.Column("tickets", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("fecha", "categoria"),
    )
    for tabla in _TABLAS:
        op.execute(f"ALTER TABLE public.{tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon')
                 AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE ALL ON public.{tabla} FROM anon, authenticated;
              END IF;
            END $$;
            """
        )


def downgrade() -> None:
    op.drop_table("vip_dia_categoria")
    op.drop_table("vip_dia")
