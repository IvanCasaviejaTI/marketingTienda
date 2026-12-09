"""Productos relacionados (Ivan, 03/12/2026, pedido de Santiago de pricing).

Una relación junta un producto de Tienda Inglesa con el mismo producto en
las otras cadenas (la Coca-Cola de 2 L de Tienda con la de Ta-Ta, El Dorado,
Disco…). Vive adentro de una lista de monitoreo de tipo «relacionada»: los
productos de las otras cadenas son ítems de esa lista (`watchlist_items` con
`relacion_id`), así que el chequeo diario, los avisos de la campanita, el
compartir y el Excel de las listas les sirven igual.

El código interno de Core Tienda de cada relación es «R-» y su número con
seis cifras (R-000123): sirve para buscarla en la pestaña Relacionadas.

Cada relación lleva también cuántas unidades de ese producto van en el
surtido de la lista (`cantidad`, 1 si nadie la cambió): con eso la pestaña
dice dónde conviene comprar la lista entera (Ivan, 08/12/2026; ver
frontend/lib/precios/canasta.ts).

De Tienda Inglesa se guarda lo mínimo para mostrarla aunque el catálogo no
esté en memoria (ver app/services/productos_ti.py): el chequeo diario lo
pone al día.
"""
from datetime import datetime

from sqlalchemy import Computed, DateTime, Float, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.watchlist_item import sin_tildes_sql


def codigo_de_relacion(relacion_id: int) -> str:
    return f"R-{relacion_id:06d}"


class Relacion(Base):
    __tablename__ = "relaciones"
    __table_args__ = (UniqueConstraint("watchlist_id", "ti_sku", name="uq_relaciones_lista_sku"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    watchlist_id: Mapped[int] = mapped_column(ForeignKey("watchlists.id", ondelete="CASCADE"), nullable=False, index=True)
    ti_sku: Mapped[str] = mapped_column(String(40), nullable=False)
    ti_nombre: Mapped[str] = mapped_column(String(300), nullable=False)
    ti_marca: Mapped[str | None] = mapped_column(String(120), nullable=True)
    ti_moneda: Mapped[str | None] = mapped_column(String(10), nullable=True)
    ti_precio: Mapped[float | None] = mapped_column(Float, nullable=True)
    ti_oferta: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Solo el archivo de la foto («P034888-1.jpg?2022…»), como en el catálogo:
    # la URL se arma siempre contra el servidor de fotos de Tienda Inglesa.
    ti_foto: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ti_gtin: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Unidades de este producto en el surtido de la lista (0109): «¿Dónde
    # conviene comprar esta lista?» suma cantidad × precio en cada lugar.
    cantidad: Mapped[float] = mapped_column(Float, nullable=False, server_default="1", default=1.0)
    creado_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ultimo_chequeo: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # El nombre de Tienda sin tildes ni mayúsculas, para buscar en el servidor
    # (0110; ver WatchlistItem.busqueda). No se lee nunca en Python.
    busqueda: Mapped[str] = mapped_column(Text, Computed(sin_tildes_sql("ti_nombre"), persisted=True), deferred=True)

    @property
    def codigo(self) -> str:
        return codigo_de_relacion(self.id)
