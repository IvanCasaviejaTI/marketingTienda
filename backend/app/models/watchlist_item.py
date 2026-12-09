from datetime import datetime

from sqlalchemy import Boolean, Computed, String, Float, DateTime, ForeignKey, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def sin_tildes_sql(expresion: str) -> str:
    """En SQL, lo mismo que `normalizar` de frontend/lib/precios/relacionados.ts
    (y app/services/listas_livianas.normalizar): sin tildes ni mayúsculas.
    Para las columnas `busqueda` (0110)."""
    return rf"lower(regexp_replace(normalize({expresion}, NFD), '[\u0300-\u036f]', '', 'g'))"


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    watchlist_id: Mapped[int] = mapped_column(ForeignKey("watchlists.id", ondelete="CASCADE"), nullable=False)
    tienda: Mapped[str] = mapped_column(String(50), nullable=False)
    # None solo para DIMM/Stienda — esas dos cadenas no traen sku en el scraper
    # (ver _buscar_dimm_stienda en live_search.py); el chequeo diario cae a
    # matchear por nombre exacto para esos casos.
    sku: Mapped[str | None] = mapped_column(String(120), nullable=True)
    nombre: Mapped[str] = mapped_column(String(300), nullable=False)
    # Ta-Ta/ElDorado/GDU devuelven una fila por (producto × sucursal) con precios
    # distintos por sucursal — sin este dato, el chequeo diario no puede saber
    # cuál de las ~15-17 sucursales con el mismo SKU es la que el usuario siguió
    # (ver chequear_item en watchlist_service.py). None en el resto de las cadenas,
    # que no tienen concepto de sucursal (single listing).
    sucursal_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sucursal_nombre: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Término de búsqueda original — necesario para poder re-invocar el mismo
    # adapter de la cadena y volver a encontrar este producto en el chequeo diario.
    termino_busqueda: Mapped[str] = mapped_column(String(200), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    # None: el producto no está cargado en su sucursal de referencia (Ivan,
    # 03/12/2026): la pantalla dice «No está cargado en esta sucursal».
    precio_actual: Mapped[float | None] = mapped_column(Float, nullable=True)
    moneda: Mapped[str] = mapped_column(String(10), nullable=False)
    ultimo_chequeo: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # El precio de lista (sin oferta), si la cadena lo manda distinto del que
    # se cobra: así se ve si está de oferta. Lo pone al día el chequeo diario.
    precio_lista: Mapped[float | None] = mapped_column(Float, nullable=True)
    # El código de barras que mandó la cadena (puede ser genérico o propio de
    # la cadena: nunca alcanza solo para decir que es el mismo producto).
    barcode: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Productos relacionados (03/12/2026): a qué producto de Tienda Inglesa
    # corresponde (relaciones.id), cuánto coincide (0-100), cómo se encontró
    # («codigo», «ia», «parecido», «a_mano») y la foto de la cadena, para
    # verla al lado de la nuestra. `foto_distinta` la dice Doña Tina al mirar
    # las dos fotos (None: no las miró): si es otra, se le reclama al proveedor.
    relacion_id: Mapped[int | None] = mapped_column(
        ForeignKey("relaciones.id", ondelete="SET NULL"), nullable=True, index=True,
    )
    coincidencia: Mapped[int | None] = mapped_column(Integer, nullable=True)
    como: Mapped[str | None] = mapped_column(String(20), nullable=True)
    imagen: Mapped[str | None] = mapped_column(String(500), nullable=True)
    foto_distinta: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # El próximo cambio de precio no es de la cadena sino nuestro (07/12/2026:
    # los dólares pasaron a la cotización de cada sitio): se guarda sin avisar.
    corregir_sin_aviso: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false", default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # El nombre y la cadena sin tildes ni mayúsculas, para el buscador de la
    # pestaña Relacionadas (0110, Ivan, 09/12/2026: una lista de 25.000
    # productos se busca en el servidor, sin bajarla). La calcula la base al
    # guardar; no se lee nunca en Python (deferred).
    busqueda: Mapped[str] = mapped_column(
        Text, Computed(sin_tildes_sql("nombre || ' ' || tienda"), persisted=True), deferred=True,
    )
