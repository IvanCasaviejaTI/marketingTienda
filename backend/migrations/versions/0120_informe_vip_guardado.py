"""el informe de Clientes VIP ya armado, guardado hasta que cambian los datos

Revisión de rendimiento del 21/12/2026: armar el informe del mes para la
gerencia (GET /clientes-vip/gestion) lleva 1 a 2 segundos con la base en
Supabase, y se volvía a armar en cada pedido aunque los datos cambian una vez
por mes. Ahora el JSON ya armado queda acá, por versión de los datos y mes
(ver app/services/clientes_vip_gestion.py, `informe`): traerlo es una
consulta chica. Se guardan a lo sumo 12 (unos 50 KB cada uno) y se borran los
de versiones viejas.

Es un derivado de las tablas de Clientes VIP: igual de confidencial. Como en
la 0102, con seguridad por fila prendida y sin permisos para `anon` ni
`authenticated` (la API de datos de Supabase), aunque los permisos por
defecto ya no se los dan.

Revision ID: 0120
Revises: 0119
Create Date: 2026-12-21
"""
import sqlalchemy as sa
from alembic import op

revision = "0120"
down_revision = "0119"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vip_gestion_guardada",
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("mes", sa.Date(), nullable=False),
        sa.Column("cuerpo", sa.LargeBinary(), nullable=False),
        sa.Column("creado", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("version", "mes"),
    )
    op.execute("ALTER TABLE public.vip_gestion_guardada ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon')
             AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
            REVOKE ALL ON public.vip_gestion_guardada FROM anon, authenticated;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table("vip_gestion_guardada")
