"""los comentarios de las tarjetas: responder, mencionar con @ y adjuntar

Ivan (01/12/2026): «la parte de las tarjetas le falta la opción de poder
responder a los comentarios y eso arrobe a la persona respondida, y la opción
de poder arrobar también debe de estar». Y el mismo día, mostrando el cuadro
«Comentarios y actividad»: «acá tendrías que poner adjunto también».

Tres columnas, livianas: la base es Supabase gratis, con 500 MB para todo.

En `calendario_comentarios` (la 0073):
- `respuesta_a_id`: a qué comentario de la misma tarjeta responde. Si algún
  día ese comentario se borra, la respuesta queda, sin la referencia (SET
  NULL). No lleva índice: los comentarios se leen siempre por tarjeta.
- `menciones`: los ids de las personas mencionadas con @ que el servidor dio
  por buenas (las que pueden ver la tarjeta). Una lista y no una tabla, como
  los aprobadores de `calendario_entregas`: se lee siempre con el comentario
  y nadie consulta «las menciones de tal persona» (el aviso ya le llegó).

En `calendario_adjuntos` (la 0089, los archivos del pedido):
- `comentario_id`: el comentario al que va el archivo. Es el mismo sistema de
  adjuntos (los mismos tipos, los 10 MB por archivo y el tope de todos los
  adjuntos, ADJUNTOS_TOPE_MB), no uno nuevo: NULL es un archivo del pedido,
  como hasta ahora; con un comentario, es de ese comentario y se va con él.
  Sin índice: se leen por tarea (`tarea_id` ya lo tiene).

Todas aceptan NULL: lo de antes no responde, no menciona y no es de ningún
comentario, y no hay nada que llenar.

Revision ID: 0095
Revises: 0094
Create Date: 2026-12-01
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0095"
down_revision = "0094"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("calendario_comentarios", sa.Column("respuesta_a_id", sa.String(64), nullable=True))
    op.create_foreign_key(
        "calendario_comentarios_respuesta_a_id_fkey", "calendario_comentarios", "calendario_comentarios",
        ["respuesta_a_id"], ["id"], ondelete="SET NULL",
    )
    op.add_column("calendario_comentarios", sa.Column("menciones", postgresql.JSONB(), nullable=True))
    op.add_column("calendario_adjuntos", sa.Column("comentario_id", sa.String(64), nullable=True))
    op.create_foreign_key(
        "calendario_adjuntos_comentario_id_fkey", "calendario_adjuntos", "calendario_comentarios",
        ["comentario_id"], ["id"], ondelete="CASCADE",
    )


def downgrade() -> None:
    # Lo adjuntado a los comentarios se borra: el código de antes lo
    # mostraría como archivos del pedido, y nadie los subió ahí.
    op.execute("DELETE FROM calendario_adjuntos WHERE comentario_id IS NOT NULL")
    op.drop_constraint("calendario_adjuntos_comentario_id_fkey", "calendario_adjuntos", type_="foreignkey")
    op.drop_column("calendario_adjuntos", "comentario_id")
    # Los comentarios quedan como texto: «@Lucía» sigue escrito, pero ya no se
    # sabe a quién mencionaba ni a qué respondía.
    op.drop_column("calendario_comentarios", "menciones")
    op.drop_constraint("calendario_comentarios_respuesta_a_id_fkey", "calendario_comentarios", type_="foreignkey")
    op.drop_column("calendario_comentarios", "respuesta_a_id")
