"""La base viva de productos de la competencia: todo lo que Valentina va encontrando, guardado para siempre.

Ivan (31/12/2026): «Todos los productos que Valentina va encontrando, que los vaya alojando, para que cuando tenga
que volver a buscar, además de buscar nuevos resultados, pueda contar con la base que ya se fue guardando en el
Drive. […] Y ya de paso tenés de dónde alimentar las listas relacionadas, porque quiero una plataforma viva e
interconectada. Es más, podés usar para esto la última extracción que ya se hizo.»

Dos cosas, las dos en el Drive del Escuadrón (app/services/almacen.py), nunca en la base de datos:

- **Los productos** (ProductoBase): uno por cadena y código, con su nombre, marca, tamaño, link, foto, el último
  precio que se vio (con moneda y cuándo), si se puede comprar, desde cuándo tiene ese precio y la sección de Tienda.
  Arranca con la última extracción completa de los lunes (el catálogo de la competencia) y crece con cada búsqueda.
- **Los veredictos** (Veredicto): para cada producto y cada cosa que se busca («aceite de girasol»: clase_de), si
  sirve o no y por qué. Lo que ya se juzgó no se le vuelve a preguntar a la IA.

**La interfaz de este módulo es estable** (la usan Buscar precios y Productos relacionados): las funciones de
abajo, ProductoBase, Veredicto, clase_de, id_de y desde_record. Lo de adentro (cómo se guarda, la memoria, el
índice) puede cambiar sin tocarlas. En las pruebas: `base_viva.usar(BaseVivaFalsa())` (tests/base_viva_falsa.py).

Quién la llena y quién la usa:
- Buscar precios: muestra al toque lo conocido (conocidos), pone al día sus precios yendo directo a cada link,
  suma lo nuevo (agregar_o_actualizar), le pregunta a la IA solo por lo que no tiene veredicto (veredictos) y lo
  guarda (guardar_veredictos). Un link que ya no anda: marcar_link_muerto.
- Productos relacionados: lo que una búsqueda atada a un SKU de Tienda (o una persona) dio por equivalente
  (confirmados_para) se propone como par, para que una persona lo confirme. Nunca se arma un par solo.

**El interruptor: `BASE_VIVA=0`** (o false, no, off) en las variables de Render la apaga del todo (encendida): el
servidor no la baja del Drive ni la tiene en memoria, no guarda nada, la corrida de los lunes no la siembra, Buscar
precios busca y filtra como antes (sin adelanto, sin etiquetas y con la IA revisando todo) y Relacionadas no propone
ni aprende nada. Las funciones de abajo contestan vacío (BaseApagada). Sin poner o «1», prendida. Lo que ya está en
el Drive queda como estaba: al volver a prenderla, se sigue desde ahí.
"""
from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timezone
from typing import Iterable, Protocol
from zoneinfo import ZoneInfo

_UY = ZoneInfo("America/Montevideo")

# Si se puede comprar: lo mismo que scraper/adapters.py y el catálogo de la competencia.
SI, NO, SIN_DATO = "si", "no", "sin dato"
DISPONIBLES = (SI, NO, SIN_DATO)

# Quién dio el veredicto. El de una persona le gana al de la IA para el mismo producto, clase y SKU.
IA, PERSONA = "ia", "persona"

LIMITE = 500


# --------------------------------------------------------------------------- los datos

@dataclass(frozen=True, slots=True)
class ProductoBase:
    """Un producto de una cadena, como quedó la última vez que se vio.

    - id: «<cadena>:<codigo>» (id_de). `cadena`, el nombre de las filas de la búsqueda en vivo y del scrapeo
      («Ta-Ta», «Geant», «ElDorado», «Disco»…: el `tienda` de ProductRecord).
    - codigo: el de la cadena (el `sku` de ProductRecord); si la cadena no da ninguno, «u:<huella del link>».
    - precio, precio_lista (sin descuento), moneda («UYU» o «USD») y visto_en (cuándo se vio ese precio, con zona):
      el último que se vio, sea del scrapeo de los lunes, de una búsqueda o de ir directo al link.
    - disponible: SI, NO o SIN_DATO. precio_sin_cambios_desde: desde qué día (de Montevideo) tiene ese precio; lo
      dice la cadena (GDU) o sale de la historia que lleva la base (fusionar).
    - seccion_ti: la sección de Tienda que le cuadra (secciones_ti), si se sabe.
    - link_muerto: el link dejó de andar (marcar_link_muerto); no se usa para poner precios al día hasta que el
      producto vuelva a aparecer en una búsqueda o en un scrapeo.
    - foto_url: la foto en la cadena; foto_clave, la clave de esa foto en fotos_de_cadenas (relacionados).
    """
    id: str
    cadena: str
    codigo: str
    nombre: str
    marca: str | None = None
    tamano: str | None = None
    link: str | None = None
    foto_url: str | None = None
    precio: float | None = None
    precio_lista: float | None = None
    moneda: str = "UYU"
    visto_en: datetime | None = None
    disponible: str = SIN_DATO
    precio_sin_cambios_desde: date | None = None
    seccion_ti: str | None = None
    barcode: str | None = None
    link_muerto: bool = False

    @property
    def foto_clave(self) -> str | None:
        """La clave de la foto en fotos_de_cadenas (el SHA-256 del link de la foto: relacionados.clave_de_foto)."""
        return hashlib.sha256(self.foto_url.encode("utf-8")).hexdigest() if self.foto_url else None


@dataclass(frozen=True, slots=True)
class Veredicto:
    """Si un producto sirve para lo que se busca.

    - clase: lo que se busca, normalizado (clase_de: «Aceite de Girasol » → «aceite de girasol»).
    - sku_ti: el SKU de Tienda si la búsqueda estaba atada a uno (sirve = es el mismo producto o su equivalente
      en esa cadena). Sin SKU, sirve = es de esa clase.
    - quien: IA o PERSONA. La clave es (producto_id, clase, sku_ti): un veredicto nuevo reemplaza al de antes,
      salvo que el de antes sea de una persona y el nuevo de la IA (la persona manda).
    """
    producto_id: str
    clase: str
    sirve: bool
    por_que: str = ""
    fecha: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    quien: str = IA
    sku_ti: str | None = None

    @property
    def clave(self) -> tuple[str, str, str]:
        return self.producto_id, self.clase, self.sku_ti or ""


# --------------------------------------------------------------------------- lo puro

_ARTICULOS = frozenset({"el", "la", "los", "las", "un", "una", "unos", "unas"})
_UNIDADES = {
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg", "kilogramo": "kg", "kilogramos": "kg",
    "g": "g", "gr": "g", "grs": "g", "gramo": "g", "gramos": "g",
    "l": "l", "lt": "l", "lts": "l", "litro": "l", "litros": "l",
    "ml": "ml", "cc": "ml", "cm3": "ml", "mililitro": "ml", "mililitros": "ml",
    "cm": "cm", "mm": "mm", "m": "m", "pulgadas": "pulgadas", "pulgada": "pulgadas", "pulg": "pulgadas",
    "un": "u", "u": "u", "unid": "u", "unidad": "u", "unidades": "u",
}
_NUMERO_PEGADO = re.compile(r"(\d+(?:[.,]\d+)?)([a-z]+)\b")


def sin_tildes(texto: str | None) -> str:
    """minúsculas, sin tildes y sin espacios de sobra. Pura."""
    t = unicodedata.normalize("NFKD", texto or "")
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).lower().split())


def clase_de(consulta: str | None) -> str:
    """Lo que se busca, normalizado, para guardar y encontrar veredictos: minúsculas, sin tildes ni signos, sin
    artículos, los números separados de la unidad y la unidad con un solo nombre («1kg», «1 Kilo» → «1 kg»;
    «Aceite de Girasol!» → «aceite de girasol»; «Televisor 50"» → «televisor 50»). Pura y ESTABLE: si cambia,
    los veredictos guardados dejan de encontrarse."""
    t = sin_tildes(consulta).replace('"', " ").replace("''", " ")
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    t = re.sub(r"[^a-z0-9.ñ ]+", " ", t)
    t = _NUMERO_PEGADO.sub(lambda m: f"{m.group(1)} {m.group(2)}", t)
    palabras = []
    for p in t.split():
        p = p.strip(".")
        if not p or p in _ARTICULOS:
            continue
        if palabras and re.fullmatch(r"\d+(?:\.\d+)?", palabras[-1]) and p in _UNIDADES:
            p = _UNIDADES[p]
        palabras.append(p)
    return " ".join(palabras)


# Las que no suman al buscar por texto («aceite de girasol» busca «aceite» y «girasol»).
_RELLENO = frozenset({"de", "del", "con", "sin", "para", "por", "y", "en", "a", "x"})
# «GDU» en la búsqueda en vivo son tres cadenas en las filas.
GDU = ("Disco", "Devoto", "Geant")


def palabras_de_busqueda(consulta: str | None) -> list[str]:
    """Las palabras que tienen que estar en el nombre para que buscar lo traiga: las de clase_de sin relleno, y
    las de más de 4 letras sin la «s» o «es» del plural («televisores» → «televisor»), para buscar por comienzo.
    Pura."""
    palabras = []
    for p in clase_de(consulta).split():
        if p in _RELLENO:
            continue
        if len(p) > 4 and not p[-1].isdigit():
            p = p[:-2] if p.endswith("es") and len(p) > 5 else p[:-1] if p.endswith("s") else p
        palabras.append(p)
    return palabras


def palabras_de(nombre: str | None, marca: str | None) -> list[str]:
    """Las palabras de un producto para buscarlo: las de su nombre, normalizadas como clase_de, y las de su marca que
    el nombre no dice. Pura."""
    palabras = clase_de(nombre).split()
    return palabras + [m for m in clase_de(marca).split() if m not in palabras]


def texto_de(producto: ProductoBase) -> list[str]:
    """palabras_de un ProductoBase. Pura."""
    return palabras_de(producto.nombre, producto.marca)


def coincide(palabras: list[str], texto: list[str]) -> bool:
    """Si cada palabra buscada es el comienzo de alguna del producto (los números, enteros). Pura."""
    if not palabras:
        return False
    for p in palabras:
        if p[0].isdigit():
            if p not in texto:
                return False
        elif not any(t.startswith(p) for t in texto):
            return False
    return True


def parecido(palabras: list[str], producto: ProductoBase) -> float:
    """Qué tan cerca está el nombre de lo buscado, para ordenar: más palabras enteras y nombres más cortos
    primero. Pura."""
    texto = texto_de(producto)
    enteras = sum(1 for p in palabras if p in texto)
    return enteras * 10 - len(texto) * 0.1


def cadenas_de(cadenas: list[str] | None) -> set[str] | None:
    """Los nombres de las filas para las cadenas de la búsqueda en vivo («GDU» → Disco, Devoto y Geant). None: todas.
    Pura."""
    if not cadenas:
        return None
    salida: set[str] = set()
    for c in cadenas:
        salida.update(GDU if c == "GDU" else (c,))
    return salida


_TAMANO = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(kgs?|kilos?|grs?|g|lts?|l|litros?|ml|cc|cm3|un|unid|unidades|"
                     r"pulgadas|pulg|\")(?![a-z0-9])", re.I)


def tamano_de(nombre: str | None) -> str | None:
    """El tamaño que dice el nombre, normalizado («Aceite Optimo 900ML» → «900 ml»; «Yerba 1 Kilo» → «1 kg»;
    «TV 50"» → «50 pulgadas»), o None. El último que aparezca (en «Pack 6 x 1,5 L», «1.5 l»). Pura."""
    hallados = list(_TAMANO.finditer(sin_tildes(nombre)))
    if not hallados:
        return None
    numero, unidad = hallados[-1].group(1).replace(",", "."), hallados[-1].group(2).lower()
    unidad = "pulgadas" if unidad == '"' else _UNIDADES.get(unidad, unidad)
    return f"{numero} {unidad}"


def id_de(cadena: str, codigo: str) -> str:
    """«<cadena>:<codigo>». Pura."""
    return f"{cadena}:{codigo}"


def codigo_de_link(link: str) -> str:
    """El código de un producto que la cadena no numera: «u:» y los primeros 16 de la huella del link. Pura."""
    return "u:" + hashlib.sha1((link or "").strip().encode("utf-8")).hexdigest()[:16]


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def dia_uy(cuando: datetime | None) -> date | None:
    """El día de Montevideo de un momento (nunca el día UTC). Pura."""
    if cuando is None:
        return None
    if cuando.tzinfo is None:
        cuando = cuando.replace(tzinfo=timezone.utc)
    return cuando.astimezone(_UY).date()


_DMA = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")


def fecha_desde(valor) -> date | None:
    """La fecha de un «precio sin cambios desde» en cualquiera de sus formas: date o datetime (el día de
    Montevideo), «AAAA-MM-DD», «<AAAA-MM-DD» o «antes del DD/MM/AAAA» (historia_precios: no se sabe desde cuándo,
    pero ese día ya lo tenía; acá cuenta como ese día). None si no es una fecha. Pura."""
    if valor is None or isinstance(valor, date) and not isinstance(valor, datetime):
        return valor
    if isinstance(valor, datetime):
        return dia_uy(valor) if valor.tzinfo else valor.date()
    texto = str(valor).strip().lstrip("<").strip()
    m = _DMA.search(texto)
    try:
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        return date.fromisoformat(texto[:10])
    except ValueError:
        return None


def desde_record(r, visto_en: datetime | None = None, seccion_ti: str | None = None) -> ProductoBase | None:
    """Un ProductoBase a partir de un ProductRecord de la búsqueda en vivo (o del scrapeo). None si no tiene nombre
    o no se puede identificar (ni código ni link). En las cadenas con sucursales, el precio que se guarda es el del
    registro que se pase (el que llama elige la sucursal de referencia). Pura."""
    nombre = (getattr(r, "nombre", None) or "").strip()
    cadena = (getattr(r, "tienda", None) or "").strip()
    link = (getattr(r, "url", None) or "").strip() or None
    codigo = str(getattr(r, "sku", None) or "").strip() or (codigo_de_link(link) if link else "")
    if not nombre or not cadena or not codigo:
        return None
    raw = getattr(r, "raw", None) or {}
    foto = raw.get("imagen") or raw.get("image") or raw.get("foto") if isinstance(raw, dict) else None
    disponible = getattr(r, "disponible", None)
    return ProductoBase(
        id=id_de(cadena, codigo), cadena=cadena, codigo=codigo, nombre=nombre,
        marca=(getattr(r, "marca", None) or None), tamano=tamano_de(nombre), link=link,
        foto_url=foto if isinstance(foto, str) and foto.startswith("http") else None,
        precio=getattr(r, "precio", None), precio_lista=getattr(r, "precio_lista", None),
        moneda=getattr(r, "moneda", None) or "UYU", visto_en=visto_en or ahora(),
        disponible=disponible if disponible in DISPONIBLES else SIN_DATO,
        precio_sin_cambios_desde=fecha_desde(getattr(r, "precio_desde", None)),
        seccion_ti=seccion_ti, barcode=(getattr(r, "barcode", None) or None),
    )


_MISMO_PRECIO = 0.005


def fusionar(viejo: ProductoBase | None, nuevo: ProductoBase) -> ProductoBase:
    """Cómo queda un producto cuando se lo vuelve a ver. Pura.

    - Lo que el nuevo no trae (marca, tamaño, link, foto, sección, código de barras) se queda como estaba.
    - Si el nuevo es más viejo que lo guardado (un scrapeo del lunes después de una búsqueda del martes), el precio,
      la moneda, la disponibilidad y visto_en de lo guardado no se pisan.
    - precio_sin_cambios_desde: el que dice la cadena, si lo dice; si no, si el precio es el mismo que el guardado,
      el de antes (o el día en que se vio el de antes); si cambió, el día en que se vio el nuevo.
    - Volver a verlo revive un link muerto (si el link es el mismo, es que volvió a aparecer en la cadena).
    """
    if viejo is None:
        return nuevo
    minimo = datetime.min.replace(tzinfo=timezone.utc)
    t_nuevo, t_viejo = nuevo.visto_en or minimo, viejo.visto_en or minimo
    mas_nuevo = t_nuevo >= t_viejo
    base, otro = (nuevo, viejo) if mas_nuevo else (viejo, nuevo)
    if base.precio is None and otro.precio is not None:   # se vio sin precio: el precio sigue siendo el otro
        base = replace(base, precio=otro.precio, precio_lista=otro.precio_lista, moneda=otro.moneda)
    desde = base.precio_sin_cambios_desde
    if desde is None:
        if t_nuevo > t_viejo and nuevo.precio is not None:
            mismo = (viejo.precio is not None and nuevo.moneda == viejo.moneda
                     and abs(nuevo.precio - viejo.precio) < _MISMO_PRECIO)
            desde = (viejo.precio_sin_cambios_desde or dia_uy(viejo.visto_en)) if mismo else dia_uy(nuevo.visto_en)
        else:   # lo mismo de nuevo, uno más viejo o sin precio: no se sabe nada nuevo
            desde = otro.precio_sin_cambios_desde
    return replace(
        base,
        nombre=nuevo.nombre or viejo.nombre,
        marca=nuevo.marca or viejo.marca,
        tamano=nuevo.tamano or viejo.tamano,
        link=nuevo.link or viejo.link,
        foto_url=nuevo.foto_url or viejo.foto_url,
        seccion_ti=nuevo.seccion_ti or viejo.seccion_ti,
        barcode=nuevo.barcode or viejo.barcode,
        precio_sin_cambios_desde=desde,
        link_muerto=(viejo.link_muerto and not mas_nuevo) or (nuevo.link_muerto and mas_nuevo),
    )


def le_gana(nuevo: Veredicto, viejo: Veredicto | None) -> bool:
    """Si el veredicto nuevo reemplaza al guardado: siempre, salvo que el guardado sea de una persona y el nuevo de
    la IA. Pura."""
    return viejo is None or not (viejo.quien == PERSONA and nuevo.quien != PERSONA)


# --------------------------------------------------------------------------- lo que guarda la base

class Base(Protocol):
    """Lo que tiene que saber hacer quien guarda la base (la de verdad o BaseVivaFalsa). Mismos significados que
    las funciones del módulo, que solo le pasan el pedido."""

    async def buscar(self, consulta: str, cadenas: list[str] | None, limite: int) -> list[ProductoBase]: ...
    async def obtener(self, ids: Iterable[str]) -> dict[str, ProductoBase]: ...
    async def agregar_o_actualizar(self, productos: Iterable[ProductoBase]) -> int: ...
    async def veredictos(self, clase: str, ids: Iterable[str] | None, sku_ti: str | None) -> dict[str, Veredicto]: ...
    async def conocidos(self, clase: str, cadenas: list[str] | None,
                        sku_ti: str | None) -> list[tuple[ProductoBase, Veredicto]]: ...
    async def guardar_veredictos(self, vs: Iterable[Veredicto]) -> int: ...
    async def marcar_link_muerto(self, id_: str) -> bool: ...
    async def confirmados_para(self, sku_ti: str) -> list[tuple[ProductoBase, Veredicto]]: ...
    async def estado(self) -> dict: ...


def encendida(env=None) -> bool:
    """BASE_VIVA: «0» (o false, no, off) apaga la base viva del todo (ver el principio del módulo); sin poner o «1»,
    prendida."""
    env = os.environ if env is None else env
    return (env.get("BASE_VIVA") or "1").strip().lower() not in ("0", "false", "no", "off")


class BaseApagada:
    """La base con BASE_VIVA=0: contesta vacío al toque, no guarda nada y no ocupa memoria."""

    async def buscar(self, consulta, cadenas=None, limite=LIMITE):
        return []

    async def obtener(self, ids):
        return {}

    async def agregar_o_actualizar(self, productos):
        return 0

    async def veredictos(self, clase, ids=None, sku_ti=None):
        return {}

    async def conocidos(self, clase, cadenas=None, sku_ti=None):
        return []

    async def guardar_veredictos(self, vs):
        return 0

    async def marcar_link_muerto(self, id_):
        return False

    async def confirmados_para(self, sku_ti):
        return []

    async def estado(self):
        return {"lista": False, "apagada": True, "con_drive": False, "error": None, "productos": 0, "por_cadena": {},
                "veredictos": 0, "semilla": None, "bytes_en_drive": 0, "cargada_en_s": None, "ultimo_guardado": None,
                "sin_guardar": 0}


APAGADA = BaseApagada()
_base: Base | None = None


def usar(base: Base | None) -> Base | None:
    """Para las pruebas: pone la base (BaseVivaFalsa). None vuelve a la de verdad."""
    global _base
    _base = base
    return _base


def _la_base() -> Base:
    """La que se puso con usar (las pruebas); si no, con BASE_VIVA=0 la apagada (sin crear la del Drive: nada en
    memoria) y si no, la del servidor."""
    global _base
    if _base is not None:
        return _base
    if not encendida():
        return APAGADA
    from app.services import base_viva_drive  # noqa: PLC0415

    _base = base_viva_drive.base_del_proceso()
    return _base


# --------------------------------------------------------------------------- la interfaz

async def buscar(consulta: str, cadenas: list[str] | None = None, limite: int = LIMITE) -> list[ProductoBase]:
    """Los productos de la base cuyo nombre (y marca) tiene todas las palabras de la consulta, de lo más parecido a
    lo menos, hasta `limite`. Solo texto: no dice si sirven (eso es veredictos/conocidos). Sin los de link muerto.
    `cadenas`, con los nombres de la búsqueda en vivo («GDU» cuenta como Disco, Devoto y Geant). Nunca tira: si
    la base no está lista, devuelve []."""
    return await _la_base().buscar(consulta, cadenas, limite)


async def obtener(ids: Iterable[str]) -> dict[str, ProductoBase]:
    """Los productos de esos ids que están en la base (los que no, no aparecen)."""
    return await _la_base().obtener(ids)


async def agregar_o_actualizar(productos: Iterable[ProductoBase]) -> int:
    """Suma los productos nuevos y pone al día los que ya estaban (fusionar). Devuelve cuántos cambiaron. Lo guarda
    en memoria al toque y en el Drive un rato después (de a tandas, nunca en el medio de una búsqueda)."""
    return await _la_base().agregar_o_actualizar(productos)


async def veredictos(clase: str, ids: Iterable[str] | None = None, sku_ti: str | None = None) -> dict[str, Veredicto]:
    """Los veredictos guardados para esa clase (clase_de) y ese SKU de Tienda (None: los de la búsqueda sin SKU),
    por producto_id. Con `ids`, solo los de esos productos; sin, todos los de la clase. Los productos que no
    aparecen son los que nunca se juzgaron: solo esos van a la IA."""
    return await _la_base().veredictos(clase, ids, sku_ti)


async def conocidos(clase: str, cadenas: list[str] | None = None,
                    sku_ti: str | None = None) -> list[tuple[ProductoBase, Veredicto]]:
    """Lo que ya se sabe que sirve para esa clase (y ese SKU): los productos con veredicto `sirve` y su veredicto,
    sin los de link muerto, de lo visto más recientemente a lo más viejo. Es lo que Buscar precios muestra al toque."""
    return await _la_base().conocidos(clase, cadenas, sku_ti)


async def guardar_veredictos(vs: Iterable[Veredicto]) -> int:
    """Guarda los veredictos (le_gana decide si reemplaza al que había). Devuelve cuántos quedaron guardados."""
    return await _la_base().guardar_veredictos(vs)


async def marcar_link_muerto(id_: str) -> bool:
    """El link de ese producto ya no anda (404, otra página, sin precio): deja de usarse para poner precios al día
    y no aparece en buscar ni en conocidos. Vuelve solo si el producto aparece otra vez. False si no estaba."""
    return await _la_base().marcar_link_muerto(id_)


async def confirmados_para(sku_ti: str) -> list[tuple[ProductoBase, Veredicto]]:
    """Los productos de la competencia que se dieron por equivalentes a ese SKU de Tienda (veredicto `sirve` con
    ese sku_ti, de la IA o de una persona), con su veredicto. Para proponerlos como pares en Productos
    relacionados: los confirma una persona."""
    return await _la_base().confirmados_para(sku_ti)


async def estado() -> dict:
    """Cuánto hay: productos por cadena, veredictos, de qué extracción arrancó, lo que pesa en el Drive y si está
    lista. Para el panel de salud y las pruebas."""
    return await _la_base().estado()
