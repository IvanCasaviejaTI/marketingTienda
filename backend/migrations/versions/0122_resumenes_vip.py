"""los productos y las subcategorías de Clientes VIP (etapa 2), ya armados

Emilia y Carolina (Fidelidad de Clientes, 21/12/2026) pidieron la etapa 2 del
informe de Clientes VIP: qué categoría, subcategoría y artículo sumó o restó,
clientes, visitas y gasto por categoría, los artículos nuevos y dejados, la
alerta temprana, el tipo de cliente y las categorías dejadas y descubiertas.
Sale del detalle que el navegador ya sube con cada carga (vip_detalle): un
trabajo aparte lo lee de a una parte y guarda acá lo que la pantalla muestra
(ver app/services/vip_resumenes/). La API sirve lo guardado y no calcula.

- vip_resumen: el informe de cada mes, los cortes para bajar a artículo, el
  catálogo de cada categoría, el diccionario y la calidad, siempre en gzip.
  Todo agregado: sin ningún id de cliente. Unos 6 a 9 MB.
- vip_resumen_corridas: cada vez que se arman (cuándo, por qué, cómo terminó,
  cuánto tardó y cuánta memoria usó). Las últimas 100.

Queda vacía: la primera revisión después de publicar (a los 3 minutos de
arrancar) arma todos los meses con el detalle que ya está, sin volver a cargar
archivos. No toca vip_detalle ni lo que baja Valentina.

Es un derivado de los datos VIP: como en la 0102, la 0120 y la 0121, con
seguridad por fila prendida y sin permisos para `anon` ni `authenticated` (la
API de datos de Supabase).

Revision ID: 0122
Revises: 0121
Create Date: 2026-12-21
"""
import sqlalchemy as sa
from alembic import op

revision = "0122"
down_revision = "0121"
branch_labels = None
depends_on = None

_TABLAS = ("vip_resumen", "vip_resumen_corridas")


def upgrade() -> None:
    op.create_table(
        "vip_resumen",
        sa.Column("clave", sa.String(200), nullable=False),
        sa.Column("mes", sa.Date(), nullable=True),
        sa.Column("bloque", sa.String(20), nullable=False),
        sa.Column("datos", sa.LargeBinary(), nullable=False),
        sa.Column("huella", sa.String(16), nullable=False),
        sa.Column("version", sa.SmallInteger(), nullable=False),
        sa.Column("corrida_id", sa.Integer(), nullable=True),
        sa.Column("bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("clave"),
    )
    op.create_index("ix_vip_resumen_mes", "vip_resumen", ["mes"])
    op.create_table(
        "vip_resumen_corridas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("huella", sa.String(16), nullable=True),
        sa.Column("estado", sa.String(20), nullable=False, server_default="pendiente"),
        sa.Column("motivo", sa.String(80), nullable=False, server_default=""),
        sa.Column("intento", sa.SmallInteger(), nullable=False, server_default="1"),
        sa.Column("cortes", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("meses", sa.JSON(), nullable=True),
        sa.Column("pedido_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("pedida_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("empezo_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("termino_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("segundos", sa.Float(), nullable=True),
        sa.Column("cpu_s", sa.Float(), nullable=True),
        sa.Column("pico_mb", sa.Float(), nullable=True),
        sa.Column("bytes", sa.Integer(), nullable=True),
        sa.Column("codigo", sa.SmallInteger(), nullable=True),
        sa.Column("error", sa.String(400), nullable=True),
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
    op.drop_table("vip_resumen_corridas")
    op.drop_index("ix_vip_resumen_mes", table_name="vip_resumen")
    op.drop_table("vip_resumen")
