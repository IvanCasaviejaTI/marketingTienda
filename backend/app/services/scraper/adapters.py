"""
adapters.py — dataclass ProductRecord compartida por los scrapers de precios
(gdu_rest.py, eldorado_rest.py, tata_graphql.py, live_search.py).
"""

from dataclasses import dataclass, field
from typing import Optional

# Si el producto se puede comprar hoy en esa cadena (y sucursal). Santiago, de pricing (30/12/2026):
# «si tomo de referencia algo que hace tiempo ya no se vende y su precio quedó congelado, me guío
# mal». «no» es sin stock o sin botón de compra: el precio puede ser uno viejo. «sin dato», que lo
# que se baja de esa cadena no lo dice (GDU, Super en Casa, Sodimac: ver scrapeo_total.py).
SI, NO, SIN_DATO = "si", "no", "sin dato"

# Los valores de schema.org (offers.availability: «https://schema.org/InStock») que dicen que se puede
# comprar, aunque sea por encargo; y los que dicen que no.
_SCHEMA_SI = {"instock", "limitedavailability", "onlineonly", "instoreonly", "preorder", "presale", "backorder"}
_SCHEMA_NO = {"outofstock", "soldout", "discontinued"}


def disponible_schema(valor: str | None) -> tuple[str, str | None]:
    """(disponible, detalle) de un offers.availability de schema.org (Ta-Ta, Fama, Estación Hogar):
    InStock es «si»; OutOfStock, SoldOut o Discontinued, «no»; otro que también se puede comprar
    (PreOrder, BackOrder…) es «si» con ese valor de detalle. Sin valor o uno que no se conoce, «sin dato»."""
    nombre = str(valor or "").strip().rstrip("/").rsplit("/", 1)[-1]
    clave = nombre.lower()
    if clave in _SCHEMA_NO:
        return NO, None if clave == "outofstock" else nombre
    if clave in _SCHEMA_SI:
        return SI, None if clave == "instock" else nombre
    return SIN_DATO, None


@dataclass
class ProductRecord:
    tienda:          str
    url:             str
    nombre:          Optional[str]   = None
    precio:          Optional[float] = None
    precio_lista:    Optional[float] = None
    sku:             Optional[str]   = None
    barcode:         Optional[str]   = None
    marca:           Optional[str]   = None
    categoria:       Optional[str]   = None
    sucursal_id:     Optional[str]   = None  # branch ID para tiendas multi-sucursal
    sucursal_nombre: Optional[str]   = None  # nombre legible de la sucursal
    relevancia:      float           = 0.0   # score 0-100 respecto al término buscado
    moneda:          str             = "UYU"
    error:           Optional[str]   = None
    raw:             dict            = field(default_factory=dict)
    tienda_real:     Optional[str]   = None  # si difiere de `tienda`, el link redirige a otra cadena (ver FarmaShop/Botiga en live_search.py)
    sucursales:      Optional[int]   = None  # en cuántas sucursales está, si el registro junta varias (live_search.juntar_por_producto)
    disponible:      Optional[str]   = None  # SI, NO o SIN_DATO (None: el parser no lo mira, es «sin dato»)
    disponible_detalle: Optional[str] = None  # el motivo o la cantidad, si la cadena lo da gratis
    # Desde cuándo tiene ese precio, solo donde no se sabe el stock (Ivan, 31/12/2026): «AAAA-MM-DD» de
    # Montevideo si la cadena lo dice (GDU: el lastUpdatedDate de su lista de precios, gdu_rest.fecha_uy).
    # LOi, Sodimac y Super en Casa no lo dicen: sale de nuestros scrapeos (scripts/historia_precios.py).
    precio_desde:    Optional[str]   = None
