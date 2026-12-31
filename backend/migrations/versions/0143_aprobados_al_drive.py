"""lo aprobado, al Drive: el original de cada suelta y lo que va a «Materiales aprobados»

Ivan (31/12/2026): «Cuando nosotros aprobamos una imagen, que se guarde
automáticamente en el Drive. Se debe crear la carpeta con el nombre de la
acción si no está creada ya (…) Adentro de esa carpeta ordenaríamos con
subcarpetas: Banners, RRSS, etc.» El diseño: docs/APROBADOS_AL_DRIVE.md.

- `calendario_version_archivos.original`: el original de una suelta (el
  servidor recibía solo la vista previa de 1600 px): la referencia al Drive
  del almacén o, si el Drive no anduvo, los bytes. Admite vacío: Postgres no
  reescribe la tabla.
- `calendario_aprobados_drive`: cada archivo aprobado que va (o está) en
  «Materiales aprobados/<Acción> <año>/<Subcarpeta>/». La anota la decisión,
  en su misma transacción; el Drive trabaja después y se reintenta.
- `calendario_carpetas_drive`: la carpeta de cada acción (o tarjeta sin
  acción) en el Drive, con su link.

Las tablas nuevas, con la seguridad por fila prendida y sin permisos para
`anon` ni `authenticated`, como la 0142.

Revision ID: 0143
Revises: 0142
Create Date: 2026-12-31
"""
import sqlalchemy as sa
from alembic import op

revision = "0143"
down_revision = "0142"
branch_labels = None
depends_on = None

_TABLAS = ("calendario_aprobados_drive", "calendario_carpetas_drive")


def upgrade() -> None:
    op.add_column("calendario_version_archivos", sa.Column("original", sa.LargeBinary(), nullable=True))

    op.create_table(
        "calendario_aprobados_drive",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("archivo_id", sa.String(64),
                  sa.ForeignKey("calendario_version_archivos.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("tarea_id", sa.String(64),
                  sa.ForeignKey("calendario_tareas.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("version_id", sa.String(64),
                  sa.ForeignKey("calendario_versiones.id", ondelete="CASCADE"), nullable=False),
        sa.Column("carpeta_clave", sa.String(80), nullable=False, index=True),
        sa.Column("estado", sa.String(12), nullable=False, server_default="pendiente", index=True),
        sa.Column("subcarpeta", sa.String(160), nullable=True),
        sa.Column("nombre", sa.Text(), nullable=True),
        sa.Column("drive_id", sa.String(128), nullable=True),
        sa.Column("de_vista_previa", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("intentos", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("proximo_intento_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("aprobado_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("archivado_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("movido_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "calendario_carpetas_drive",
        sa.Column("clave", sa.String(80), primary_key=True),
        sa.Column("barra_id", sa.String(64),
                  sa.ForeignKey("calendario_barras.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.Column("drive_id", sa.String(128), nullable=False),
        sa.Column("link", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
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
    # Lo anotado se pierde (lo que ya está en el Drive queda allá); los originales guardados como referencia
    # siguen en el Drive del almacén y los encuentra el barrido de huérfanos.
    op.drop_table("calendario_carpetas_drive")
    op.drop_table("calendario_aprobados_drive")
    op.drop_column("calendario_version_archivos", "original")
