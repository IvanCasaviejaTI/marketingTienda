"""la ficha de cada archivo que sube la agencia: su peso y su tipo originales

Ivan (31/12/2026): «En la preview de las imágenes donde las comparamos o
aprobamos o marcamos cambios, tenemos que ver la información del archivo: si es
JPG, PNG, SVG, cuánto mide, cuánto pesa. Es información que precisamos sí o sí
porque muchas veces eso llega mal».

La medida original ya estaba (`ancho` y `alto`, 0096). Faltaban dos columnas en
`calendario_version_archivos`:

- `peso`: lo que pesa el archivo ORIGINAL, en bytes. De una suelta lo dice el
  navegador (el servidor recibe la imagen achicada a 1600 px, no el original);
  de una del ZIP, el que declara el índice del ZIP. BIGINT: un video puede
  pasar de los 2 GB que entran en un INTEGER.
- `tipo_mime`: su tipo («image/png», «image/svg+xml», «application/pdf»). El
  real, por los primeros bytes, cuando se puede leer (JPG, PNG y WebP); si no,
  el que dice el navegador o el de la extensión.

Las dos admiten vacío: los archivos de antes quedan en NULL y la tarjeta
muestra «—». Postgres no reescribe la tabla (es agregar columnas sin valor por
defecto), y la tabla ya tiene la seguridad por fila de siempre. Es poco: dos
datos chicos por archivo en la base de 500 MB. Va detrás de la 0140.

Revision ID: 0141
Revises: 0140
Create Date: 2026-12-31
"""
import sqlalchemy as sa
from alembic import op

revision = "0141"
down_revision = "0140"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("calendario_version_archivos", sa.Column("peso", sa.BigInteger(), nullable=True))
    op.add_column("calendario_version_archivos", sa.Column("tipo_mime", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("calendario_version_archivos", "tipo_mime")
    op.drop_column("calendario_version_archivos", "peso")
