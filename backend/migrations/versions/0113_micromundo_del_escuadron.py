"""el micromundo del Escuadrón: lo que entrega cada uno, su cartel y el archivo

Ivan (14/12/2026): «me encantaría lograr de esto un micromundo… que realmente
funcione como un microsistema dentro de nuestro sistema». Y de la biblioteca:
«que fuese como una sección de archivo… ahí se guardan los PR que hizo el
escuadrón lechuza… se guardan los correos, se guardan los cambios».

- escuadron_estados: lo último que entregó cada uno hoy (`entrega`, con su
  enlace a una pantalla de la plataforma) y el cartel de algo que se trabó
  (`alerta`). Ver app/models/escuadron_estado.py.
- escuadron_archivo: una fila por PR, commit o mail del Escuadrón, liviana
  (ver app/models/escuadron_archivo.py). Se llena sola: no trae datos.

Revision ID: 0113
Revises: 0112
Create Date: 2026-12-14
"""
import sqlalchemy as sa
from alembic import op

revision = "0113"
down_revision = "0112"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("escuadron_estados", sa.Column("entrega", sa.String(200), nullable=False, server_default=""))
    op.add_column("escuadron_estados", sa.Column("entrega_enlace", sa.String(300), nullable=False, server_default=""))
    op.add_column("escuadron_estados", sa.Column("entrega_en", sa.DateTime(timezone=True), nullable=True))
    op.add_column("escuadron_estados", sa.Column("alerta", sa.String(300), nullable=False, server_default=""))
    op.add_column("escuadron_estados", sa.Column("alerta_en", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "escuadron_archivo",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("clave", sa.String(120), nullable=False, unique=True),
        sa.Column("tipo", sa.String(12), nullable=False),
        sa.Column("titulo", sa.String(300), nullable=False, server_default=""),
        sa.Column("texto", sa.Text, nullable=False, server_default=""),
        sa.Column("url", sa.String(500), nullable=False, server_default=""),
        sa.Column("autores", sa.String(200), nullable=False, server_default=""),
        sa.Column("estado", sa.String(20), nullable=False, server_default=""),
        sa.Column("pr", sa.Integer, nullable=True),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("actualizado", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_escuadron_archivo_tipo_fecha", "escuadron_archivo", ["tipo", "fecha"])
    op.create_index("ix_escuadron_archivo_pr", "escuadron_archivo", ["pr"])


def downgrade() -> None:
    op.drop_index("ix_escuadron_archivo_pr", table_name="escuadron_archivo")
    op.drop_index("ix_escuadron_archivo_tipo_fecha", table_name="escuadron_archivo")
    op.drop_table("escuadron_archivo")
    for columna in ("alerta_en", "alerta", "entrega_en", "entrega_enlace", "entrega"):
        op.drop_column("escuadron_estados", columna)
