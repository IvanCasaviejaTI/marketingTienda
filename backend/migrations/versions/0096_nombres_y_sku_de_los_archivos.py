"""los nombres de lo que sube la agencia y el SKU obligatorio en Destacados

Ivan (02/12/2026): «en la parte de las tarjetas de Trello, al momento en el que
Publicis sube los archivos, los nombres de los archivos deben ser descriptivos
realmente de lo que son esos banners: automáticamente tenés que crearle las
medidas, asignarlo al tamaño que dé y ponerle el nombre del tipo de banner.
Además, si son una tarea de destacados, OBLIGADAMENTE DEBEN PONER EL SKU del
producto: si no ponen el SKU no pueden avanzar ni hacer el envío».

Una tabla nueva y cuatro columnas, livianas: la base es Supabase gratis, con
500 MB para todo, y esto es una fila chica por archivo.

`calendario_version_archivos`: cada imagen, PDF o video de un envío (suelta o
adentro del ZIP), con el nombre que le puso la plataforma («Header (web)
1920x416.png»), el nombre con el que llegó, el tamaño ORIGINAL, la pieza del
pedido que es, si coincide con alguna medida del pedido y el SKU del producto.
Una tabla y no columnas en las imágenes: un archivo del ZIP puede no tener
imagen en la ronda (pasan hasta 4) o tener varias (las páginas de un PDF), y la
tarjeta los lista todos. Una tarjeta borrada se lleva sus archivos (CASCADE),
como sus imágenes.

En `calendario_version_imagenes`:
- `archivo_id`: de qué archivo es cada imagen de la ronda (varias páginas de un
  PDF, el mismo). Si el archivo se borra, la imagen queda (SET NULL). Con
  índice: si no, cada archivo borrado recorre entera la tabla de imágenes.

En `calendario_version_zips` (la 0081):
- `nombre_original`: el nombre con el que subió el ZIP la agencia. Desde ahora
  `nombre` es el que le pone la plataforma («Ciberlunes - Banners -
  02-12-2026.zip»).
- `renombrado`: si los archivos de adentro quedaron con los nombres nuevos.
  False si hacía falta y no se pudo (un ZIP con contraseña, o con un formato
  raro): se guardó como vino y la tarjeta lo dice. NULL si no había nada que
  cambiar.

En `calendario_entregas`:
- `pide_sku`: cada archivo que se entrega lleva el SKU del producto. Las de
  Destacados lo piden siempre (lo dice el tipo de tarea); esto es para marcar
  a mano cualquier otra desde «Editar».

No se llena nada: lo de antes queda sin archivos (la tarjeta lo muestra como
antes), sus ZIP con los nombres que traían y ninguna tarjeta pide el SKU hasta
que alguien la marque. Las tarjetas de destacados que ya existen las marca, con
el OK de Ivan, backend/scripts/marcar_destacados.py (que primero muestra la
lista): no va acá.

Revision ID: 0096
Revises: 0095
Create Date: 2026-12-02
"""
import sqlalchemy as sa
from alembic import op

revision = "0096"
down_revision = "0095"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calendario_version_archivos",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("version_id", sa.String(64), nullable=False, index=True),
        sa.Column("tarea_id", sa.String(64), nullable=False, index=True),
        sa.Column("orden", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("origen", sa.String(10), nullable=False),       # 'suelta' | 'zip'
        sa.Column("indice_zip", sa.Integer(), nullable=True),      # su lugar en el índice del ZIP
        sa.Column("clase", sa.String(10), nullable=False),        # 'imagen' | 'pdf' | 'video'
        sa.Column("nombre", sa.Text(), nullable=False),            # el nuevo (con su carpeta, en el ZIP)
        sa.Column("nombre_original", sa.Text(), nullable=False),   # con el que llegó
        sa.Column("ancho", sa.Integer(), nullable=True),           # el tamaño ORIGINAL; NULL sin medir
        sa.Column("alto", sa.Integer(), nullable=True),
        sa.Column("pieza", sa.String(120), nullable=True),         # «Header (web)»; NULL: de ninguna
        sa.Column("coincide", sa.Boolean(), nullable=True),        # NULL: el pedido no tiene medidas
        sa.Column("sku", sa.String(16), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_foreign_key("calendario_version_archivos_version_id_fkey", "calendario_version_archivos",
                          "calendario_versiones", ["version_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key("calendario_version_archivos_tarea_id_fkey", "calendario_version_archivos",
                          "calendario_tareas", ["tarea_id"], ["id"], ondelete="CASCADE")
    op.add_column("calendario_version_imagenes", sa.Column("archivo_id", sa.String(64), nullable=True))
    op.create_foreign_key("calendario_version_imagenes_archivo_id_fkey", "calendario_version_imagenes",
                          "calendario_version_archivos", ["archivo_id"], ["id"], ondelete="SET NULL")
    # Sin índice, cada archivo que se borra (en cascada, con la tarjeta o la
    # versión) obligaba a recorrer entera la tabla de imágenes para el NULL.
    op.create_index("ix_calendario_version_imagenes_archivo_id", "calendario_version_imagenes", ["archivo_id"])
    op.add_column("calendario_version_zips", sa.Column("nombre_original", sa.String(255), nullable=True))
    op.add_column("calendario_version_zips", sa.Column("renombrado", sa.Boolean(), nullable=True))
    op.add_column("calendario_entregas",
                  sa.Column("pide_sku", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    # Los nombres de los archivos se pierden; los ZIP guardados ya renombrados
    # quedan así (el código de antes los baja tal cual, con el nombre nuevo).
    op.drop_column("calendario_entregas", "pide_sku")
    op.drop_column("calendario_version_zips", "renombrado")
    op.drop_column("calendario_version_zips", "nombre_original")
    op.drop_index("ix_calendario_version_imagenes_archivo_id", table_name="calendario_version_imagenes")
    op.drop_constraint("calendario_version_imagenes_archivo_id_fkey", "calendario_version_imagenes",
                       type_="foreignkey")
    op.drop_column("calendario_version_imagenes", "archivo_id")
    op.drop_table("calendario_version_archivos")
