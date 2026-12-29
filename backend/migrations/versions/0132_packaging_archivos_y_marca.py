"""Packaging: la marca aparte del producto, los archivos del pedido y las entregas de cada área

Pedido de quien coordina Packaging (reenviado por Ivan el 29/12/2026, con capturas del formulario, el tablero y la
ficha del pedido):

- «Que diga Marca ahí (TI, VDS, etc.) (lo escribo yo, no me des opciones) y en el nuevo rectángulo el producto»:
  `packaging_solicitudes.marca`, texto libre y NULL en los pedidos de antes. Lo que tenían en «producto o marca» se
  queda en `producto`, tal cual: no se mueve ni se parte nada (no hay forma segura de saber qué parte era la marca).
- «Tengo que poder adjuntar archivo» en el troquel y en la información legal, y «¿dónde me mandan ellos el archivo y
  comentarios? (…) que solo vean lo que yo apruebo»:
  - packaging_entregas: lo que entrega cada área en una etapa (comentario), con su estado (pendiente, aprobada o
    rechazada con motivo), quién la subió y quién la revisó.
  - packaging_archivos: cada archivo, del pedido (`campo`: troquel o legales) o de una entrega. Solo lo que hace
    falta para listarlo y dónde está en el Storage (`clave`): los bytes van al bucket privado «packaging-archivos»
    del Storage de Supabase, no a la base.

Las dos tablas nuevas, con seguridad por fila prendida y sin permisos para `anon` ni `authenticated`, como la 0129.
No cambia ningún permiso: subir entregas es de quien entra al tablero (packaging.tablero.view) y aprobarlas, de quien
lo gestiona (packaging.tablero.manage).

Revision ID: 0132
Revises: 0131
Create Date: 2026-12-29
"""
import sqlalchemy as sa
from alembic import op

revision = "0132"
down_revision = "0131"
branch_labels = None
depends_on = None

TABLAS = ("packaging_entregas", "packaging_archivos")


def upgrade() -> None:
    op.add_column("packaging_solicitudes", sa.Column("marca", sa.String(length=80), nullable=True))
    op.create_table(
        "packaging_entregas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("solicitud_id", sa.Integer(),
                  sa.ForeignKey("packaging_solicitudes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("etapa", sa.String(length=32), nullable=False),
        sa.Column("comentario", sa.Text(), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=False, server_default="pendiente"),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.Column("subido_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("revisado_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("revisado_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_packaging_entregas_solicitud_id", "packaging_entregas", ["solicitud_id"])
    op.create_table(
        "packaging_archivos",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("solicitud_id", sa.Integer(),
                  sa.ForeignKey("packaging_solicitudes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entrega_id", sa.Integer(),
                  sa.ForeignKey("packaging_entregas.id", ondelete="CASCADE"), nullable=True),
        sa.Column("campo", sa.String(length=20), nullable=True),
        sa.Column("nombre", sa.String(length=255), nullable=False),
        sa.Column("tipo_mime", sa.String(length=100), nullable=False),
        sa.Column("tamano", sa.Integer(), nullable=False),
        sa.Column("clave", sa.String(length=400), nullable=False),
        sa.Column("subido_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_packaging_archivos_solicitud_id", "packaging_archivos", ["solicitud_id"])
    op.create_index("ix_packaging_archivos_entrega_id", "packaging_archivos", ["entrega_id"])
    for tabla in TABLAS:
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
    op.drop_index("ix_packaging_archivos_entrega_id", table_name="packaging_archivos")
    op.drop_index("ix_packaging_archivos_solicitud_id", table_name="packaging_archivos")
    op.drop_table("packaging_archivos")
    op.drop_index("ix_packaging_entregas_solicitud_id", table_name="packaging_entregas")
    op.drop_table("packaging_entregas")
    op.drop_column("packaging_solicitudes", "marca")
