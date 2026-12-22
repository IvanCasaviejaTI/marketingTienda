"""el perfil de cada cliente VIP en cada mes y el informe filtrado (etapa 3)

Carolina Andreani y Emilia Perdomo (Fidelidad de Clientes, 21/12/2026) pidieron
filtrar todo el tablero de Clientes VIP a la vez: por sucursal principal, canal
principal (Salón o Ecommerce), estado, quintil de gasto y tipo de cliente;
comparar dos grupos; el perfil de los VIP; y las predicciones de un grupo.

- vip_cliente_perfil: una fila por mes, con un gzip de cómo estaba cada cliente
  ese mes (los ids ordenados y, de cada uno, la sucursal principal, el canal,
  el estado, el quintil, el tipo, la parte online y la venta de 12 meses). Unos
  70 KB por mes. Tiene ids de cliente: por eso va en su propia tabla y no en
  vip_resumen (que es todo agregado). La arma el trabajo de la etapa 2
  (app/jobs/vip_resumenes.py) y queda vacía hasta su primera corrida después
  de publicar (la versión 2 del cálculo rearma todos los meses una vez). El
  cubo del filtro, que es agregado, va en vip_resumen («cubo:AAAA-MM»).
- vip_gestion_filtrada: el informe de un grupo ya armado (versión, mes y
  filtro), como vip_gestion_guardada lo es del informe sin filtro. Hasta 24
  (unos 1,2 MB). Va en su propia tabla y vip_gestion_guardada no se toca: así,
  si se vuelve al código de la etapa 2 sin bajar esta migración, ese código
  sigue guardando su informe (con la clave de antes) y esta tabla queda sin
  uso (revisión de producción del 22/12/2026).

Mientras corre con el servidor ya atendiendo, el código nuevo la aguanta: sin
la tabla de los informes filtrados, el informe de un grupo se arma sin
guardarse; sin la del perfil, el filtro dice que se está armando.

Es un derivado de los datos VIP: como en la 0102, la 0120, la 0121 y la 0122,
con seguridad por fila prendida y sin permisos para `anon` ni `authenticated`
(la API de datos de Supabase).

Revision ID: 0123
Revises: 0122
Create Date: 2026-12-21
"""
import sqlalchemy as sa
from alembic import op

revision = "0123"
down_revision = "0122"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vip_cliente_perfil",
        sa.Column("mes", sa.Date(), nullable=False),
        sa.Column("datos", sa.LargeBinary(), nullable=False),
        sa.Column("huella", sa.String(16), nullable=False),
        sa.Column("version", sa.SmallInteger(), nullable=False),
        sa.Column("corrida_id", sa.Integer(), nullable=True),
        sa.Column("clientes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("mes"),
    )
    op.create_table(
        "vip_gestion_filtrada",
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("mes", sa.Date(), nullable=False),
        sa.Column("filtro", sa.String(200), nullable=False),
        sa.Column("cuerpo", sa.LargeBinary(), nullable=False),
        sa.Column("creado", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("version", "mes", "filtro"),
    )
    for tabla in ("vip_cliente_perfil", "vip_gestion_filtrada"):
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
    op.drop_table("vip_gestion_filtrada")
    op.drop_table("vip_cliente_perfil")
