"""listas livianas: buscar en el servidor y contar sin bajar los productos

Ivan (09/12/2026): se va a cargar una lista relacionada con más de 10.000
productos de Tienda Inglesa y unos 25.000 de otras cadenas, y lo primero es
la velocidad («velocidad primero»). La pantalla de las listas pasa a bajar
cada lista sin sus productos (GET /watchlist?livianas=true) y los productos
de una lista recién al abrirla (GET /watchlist/{id}); el buscador de la
pestaña Relacionadas busca en el servidor (GET /watchlist/buscar).

- `busqueda` en `relaciones` y en `watchlist_items`: el nombre (y la cadena,
  en los ítems) sin tildes ni mayúsculas, como `normalizar` de
  frontend/lib/precios/relacionados.ts (NFD y sin las marcas U+0300-U+036F).
  La calcula la base al guardar: buscar «cafe» en 25.000 productos pasó de
  ~480 ms (calculándolo en cada búsqueda) a ~20 ms. Pesa unos 60 bytes por
  fila. Necesita Postgres 13 o más y la base en UTF8 (Supabase lo es).
- `ix_watchlist_items_lista_relacion`: contar los productos de cada lista y
  los que no tienen producto de Tienda sin leer la tabla (de ~17 a ~5 ms con
  27.000 productos).
- `ix_watchlist_precio_historial_fecha`: los precios guardados desde el día
  del link del mail (?cambios=), sin recorrer todo el historial.

La vuelta atrás saca las dos columnas y los dos índices.

Revision ID: 0110
Revises: 0109
Create Date: 2026-12-09
"""
import sqlalchemy as sa
from alembic import op

revision = "0110"
down_revision = "0109"
branch_labels = None
depends_on = None


def _sin_tildes(expresion: str) -> str:
    # Copia de app.models.watchlist_item.sin_tildes_sql: la migración queda
    # como estaba aunque el código cambie.
    return rf"lower(regexp_replace(normalize({expresion}, NFD), '[\u0300-\u036f]', '', 'g'))"


def upgrade() -> None:
    op.add_column("relaciones", sa.Column(
        "busqueda", sa.Text(), sa.Computed(_sin_tildes("ti_nombre"), persisted=True),
    ))
    op.add_column("watchlist_items", sa.Column(
        "busqueda", sa.Text(), sa.Computed(_sin_tildes("nombre || ' ' || tienda"), persisted=True),
    ))
    op.create_index("ix_watchlist_items_lista_relacion", "watchlist_items", ["watchlist_id", "relacion_id"])
    op.create_index("ix_watchlist_precio_historial_fecha", "watchlist_precio_historial", ["checked_at"])


def downgrade() -> None:
    op.drop_index("ix_watchlist_precio_historial_fecha", table_name="watchlist_precio_historial")
    op.drop_index("ix_watchlist_items_lista_relacion", table_name="watchlist_items")
    op.drop_column("watchlist_items", "busqueda")
    op.drop_column("relaciones", "busqueda")
