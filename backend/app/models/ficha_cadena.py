"""La ficha de cada producto de Tienda Inglesa en las otras cadenas (Ivan,
07/12/2026).

«La idea es que vos encuentres el número que tenga cada uno de los lugares…
para distinguir sus propios productos y nosotros utilizando ese número poder
relacionarlo con el SKU que tenemos de tienda inglesa». Una fila por SKU de
Tienda y cadena con el número propio de la cadena:

- GDU (Disco, Devoto y Géant): el número de producto, el mismo en las tres.
- Ta-Ta: el de la variante (skuId, el del final del link).
- El Dorado: su referencia (RefId).
- FarmaShop y las demás: su SKU.

No guarda precios: es el «quién es quién». La llenan la corrida masiva
(scripts/relacionar_todo.py, cargada desde la pestaña Relacionadas) y las
relaciones que guarda la gente (app/services/fichas.py). Pesa poco: una fila
de ~300 bytes por producto y cadena.
"""
from datetime import datetime

from sqlalchemy import DateTime, Float, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FichaCadena(Base):
    __tablename__ = "fichas_cadenas"
    __table_args__ = (
        UniqueConstraint("ti_sku", "grupo", name="uq_fichas_cadenas_sku_grupo"),
        Index("ix_fichas_cadenas_grupo_codigo", "grupo", "codigo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ti_sku: Mapped[str] = mapped_column(String(40), nullable=False)
    # «GDU» para Disco, Devoto y Géant; si no, la cadena («Ta-Ta», «ElDorado»…).
    grupo: Mapped[str] = mapped_column(String(50), nullable=False)
    codigo: Mapped[str] = mapped_column(String(120), nullable=False)
    nombre: Mapped[str] = mapped_column(String(300), nullable=False)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    barcode: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Cómo se confirmó (fichas.COMO_FICHA): «persona», «ia», «foto», «codigo»,
    # «revisar» o «parecido».
    como: Mapped[str] = mapped_column(String(20), nullable=False)
    coincidencia: Mapped[float | None] = mapped_column(Float, nullable=True)
    actualizado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                     onupdate=func.now())
