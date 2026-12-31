"""revisar imagen por imagen: lo aprobado se arrastra y cada pieza tiene su historia

Ivan (31/12/2026): «Podemos tener imágenes que estén bien y otras que estén
mal. Nos pueden entregar 40 banners y 10 están bien y 30 mal. Aprobar por
imagen y no tanto por tarea entregada (…) Lo que estaba bien se sigue
arrastrando en los siguientes envíos, y la agencia puede sustituir los que
estaban mal, pero manteniendo siempre el histórico de esos que estaban mal (…)
con el botoncito de un reloj, dentro de esa imagen, veo el histórico de esa
imagen».

- `calendario_veredictos` (nueva): lo que se dijo de cada archivo de un envío
  al revisarlo, «Aprobada» o «Con cambios», con el comentario para ese archivo
  y quién lo dijo. Una fila por archivo y por decisión (con una cadena de
  aprobadores, cada uno deja las suyas); lo que vale es la última. La de un
  archivo arrastrado (aprobado en un envío anterior) nace sin decisión
  (`decision_id` NULL): «venía aprobada».
- `calendario_version_archivos.anterior_id`: el archivo del envío anterior que
  este sigue: el que reemplaza (la agencia lo volvió a mandar) o, si es
  arrastrado, el mismo de antes. Con eso se arma la historia de cada pieza.
  SET NULL: si se borrara el de antes, este queda sin historia, no se borra.
- `calendario_version_archivos.arrastrado`: el archivo no se volvió a mandar,
  viene aprobado de antes; sus imágenes son las del original (no se copia
  ningún byte: nada nuevo en la base de 500 MB).

Los envíos de antes no tienen veredictos ni historia: se revisan y se ven como
siempre. Postgres no reescribe la tabla de archivos (una columna que admite
vacío y una con valor por defecto constante). La tabla nueva, con la seguridad
por fila prendida y sin permisos para `anon` ni `authenticated`, como la 0138.
Va detrás de la 0141 (la ficha de cada archivo, #331).

Revision ID: 0142
Revises: 0141
Create Date: 2026-12-31
"""
import sqlalchemy as sa
from alembic import op

revision = "0142"
down_revision = "0141"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("calendario_version_archivos", sa.Column("anterior_id", sa.String(64), nullable=True))
    op.create_foreign_key("calendario_version_archivos_anterior_id_fkey", "calendario_version_archivos",
                          "calendario_version_archivos", ["anterior_id"], ["id"], ondelete="SET NULL")
    # Sin índice, borrar un archivo (en cascada, con la tarjeta) recorría la
    # tabla entera para poner los NULL; y la historia busca por acá.
    op.create_index("ix_calendario_version_archivos_anterior_id", "calendario_version_archivos", ["anterior_id"])
    op.add_column("calendario_version_archivos",
                  sa.Column("arrastrado", sa.Boolean(), nullable=False, server_default=sa.false()))

    op.create_table(
        "calendario_veredictos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version_id", sa.String(64),
                  sa.ForeignKey("calendario_versiones.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("archivo_id", sa.String(64),
                  sa.ForeignKey("calendario_version_archivos.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("decision_id", sa.Integer(),
                  sa.ForeignKey("calendario_decisiones.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("veredicto", sa.String(10), nullable=False),     # 'aprobada' | 'cambios'
        sa.Column("comentario", sa.Text(), nullable=True),         # para la agencia, de este archivo
        sa.Column("decidido_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.execute("ALTER TABLE public.calendario_veredictos ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon')
             AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
            REVOKE ALL ON public.calendario_veredictos FROM anon, authenticated;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    # Los veredictos y la historia se pierden; los archivos arrastrados quedan
    # como archivos más del envío (el código de antes los lista sin imagen).
    op.drop_table("calendario_veredictos")
    op.drop_column("calendario_version_archivos", "arrastrado")
    op.drop_index("ix_calendario_version_archivos_anterior_id", table_name="calendario_version_archivos")
    op.drop_constraint("calendario_version_archivos_anterior_id_fkey", "calendario_version_archivos",
                       type_="foreignkey")
    op.drop_column("calendario_version_archivos", "anterior_id")
