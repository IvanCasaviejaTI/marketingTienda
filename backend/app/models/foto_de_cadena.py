"""Las fotos de los productos de las otras cadenas, ya achicadas para la
pantalla (productos relacionados; Ivan, 03/12/2026).

Cada una pesa unos 3 KB (128 px, calidad 55: relacionados.foto_para_pantalla)
y se guarda para siempre, sin vencimiento: la foto de un producto casi nunca
cambia, y volver a bajarla cada semana es trabajo repetido («guardalas, que
queden ahí siempre, no las borres»). Las 547 fotos distintas del piloto de
416 productos ocupan menos de 2 MB. Se guarda solo si entra en la base
(espacio.hay_lugar, BASE_TOPE_MB); si no, se muestra igual y no se borra nada.

La clave es el SHA-256 del link de la foto en la cadena.
"""
from datetime import datetime

from sqlalchemy import DateTime, Integer, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FotoDeCadena(Base):
    __tablename__ = "fotos_de_cadenas"

    url_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    jpeg: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    tamano: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
