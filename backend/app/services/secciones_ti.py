"""De qué sección de Tienda Inglesa es cada campaña de la competencia.

Ivan (15/12/2026): «la sección de las acciones basada en el análisis de los
productos que pertenecen en esas acciones, no basada en el banner». Y la regla
de oro: el código de barras es un indicio, nunca una confirmación (hay
genéricos: 15 productos distintos con el mismo código).

Cómo:

1. Las secciones son las de Tienda (el feed del e-commerce, `google_product_category`:
   «Almacén > Galletas»; productos_ti.py). Son 14, con ~150 subsecciones.
2. Con los ~53.000 productos de Tienda se aprende qué palabras y qué marcas
   van con cada subsección (`Clasificador`): «pechuga», «pollo» → Frescos >
   Carnes; la marca «Conaprole» → Frescos > Lácteos. Sin IA y sin red.
3. Cada producto de una campaña (las grandes traen hasta 50) va a la
   subsección que más le cuadra por su nombre, su marca y la categoría de la
   cadena si la da (El Dorado; de ella cuentan solo las palabras que Tienda
   usa en 10 productos o más, MINIMO_CATEGORIA). Su código de barras suma
   solo si el producto de Tienda con ese código es de una sección que el
   nombre ya proponía: si no, no cuenta.
4. La campaña es de las secciones que juntan al menos un 20 % de sus
   productos (hasta 3). Si se reparten en 4 o más sin una que mande, es de
   varias secciones: «general».
5. Sin productos (17 de las 22 cadenas no los traen): si el texto dice «toda
   la tienda», general; si la cadena vende una sola línea (Fama, FarmaShop),
   la de la cadena; si no, las palabras claras del texto de la promo («20 %
   en vinos» → Bebidas), solo si nombra una o dos secciones; y si es la pauta
   de una marca, la sección de esa marca en Tienda. Y si Valentina la corrige (lecturas, campo `secciones`), manda la de
   ella (mi_competencia.py).

Todo puro salvo `clasificador_del_catalogo` (lee el catálogo ya cargado).
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable

# Las 14 secciones de Tienda, como están en el feed (15/12/2026), en el orden
# de la tienda: primero lo de comer.
SECCIONES = (
    "Almacén", "Bebidas", "Frescos", "Congelados", "Limpieza", "Perfumería", "Bebés",
    "Electro y Tecnología", "Hogar y Tiempo Libre", "Ferretería", "Textiles", "Juguetería",
    "Papelería", "Deportes y Fitness",
)
GENERAL = "General"

# Las cadenas que venden una sola línea: sin productos, la campaña es de esa
# sección (Valentina, 15/12/2026: en una cadena especializada «en todo» es en
# su línea). Las que venden de todo (El Clon, LOi, Botiga) no están: ahí no se
# sabe sin productos.
LINEA_DE_LA_CADENA: dict[str, tuple[str, ...]] = {
    "AMV": ("Electro y Tecnología",),
    "Cover Company": ("Electro y Tecnología",),
    "DIMM": ("Electro y Tecnología",),
    "Electrohogar": ("Electro y Tecnología",),
    "Fama": ("Electro y Tecnología",),
    "Stienda": ("Electro y Tecnología",),
    "Zona Tecno": ("Electro y Tecnología",),
    "Estación Hogar": ("Electro y Tecnología", "Hogar y Tiempo Libre"),
    "Divino": ("Hogar y Tiempo Libre",),
    "Farmacity": ("Perfumería",),
    "FarmaShop": ("Perfumería",),
    "Pigalle": ("Perfumería",),
    "San Roque": ("Perfumería",),
    "Mosca": ("Papelería", "Juguetería"),
}

# Sin productos, lo que dice el texto de la promo: las palabras claras de cada
# sección («20 % en vinos», «frutas y verduras 30 %»). Solo si dice una o dos
# secciones; si no, no se sabe.
PALABRAS_DE_SECCION: dict[str, tuple[str, ...]] = {
    "Almacén": ("almacen", "galletita", "galleta", "yerba", "cafe", "arroz", "fideo", "aceite", "golosina",
                "chocolate", "copetin", "conserva", "harina", "azucar", "mermelada"),
    "Bebidas": ("bebida", "vino", "cerveza", "refresco", "gaseosa", "agua", "whisky", "espumante", "sidra",
                "fernet", "licor", "aperitivo", "champagne", "vodka", "gin"),
    "Frescos": ("carne", "carnicer", "asado", "pollo", "cerdo", "vacuna", "pescado", "fruta", "verdura",
                "fiambre", "queso", "lacteo", "leche", "yogur", "panader", "rotiser", "feria", "fresco"),
    "Congelados": ("congelado", "helado"),
    "Limpieza": ("limpieza", "detergente", "lavandina", "suavizante"),
    "Perfumería": ("perfumer", "perfume", "shampoo", "maquillaje", "cosmetica", "dermocosmetica", "farmacia",
                   "cuidado personal", "fragancia", "skincare"),
    "Bebés": ("bebe", "panal"),
    "Electro y Tecnología": ("electro", "electrodomestico", "tecnologia", "celular", "smart tv", "televisor",
                             "notebook", "aire acondicionado", "heladera", "lavarropa", "smartphone", "gamer"),
    "Hogar y Tiempo Libre": ("hogar", "bazar", "jardin", "mascota", "mueble", "camping", "piscina", "decoracion"),
    "Ferretería": ("ferreter", "herramienta", "pintura"),
    "Textiles": ("ropa", "indumentaria", "textil", "calzado", "zapatilla", "blanquer"),
    "Juguetería": ("juguete", "jugueter"),
    "Papelería": ("papeler", "utiles", "escolar", "mochila", "libreria"),
    "Deportes y Fitness": ("deporte", "bicicleta", "fitness"),
}

# «En toda la tienda», «en todas tus compras»: la campaña es de todo.
_DE_TODO = re.compile(
    r"tod[ao]s? (?:la tienda|el surtido|los productos|las compras|tus compras|el sitio|la web)|"
    r"en todo\b|toda la web|compras? (?:superiores|mayores|desde)|sobre el total",
    re.IGNORECASE,
)

_VACIAS = frozenset("""
de del la el los las con sin en y a o x para por un una unos unas al su sus mas pack packs unidad unidades
und uni un u ml cc cl lt lts litro litros l kg kgs kilo g gr grs gramos cm mm mt mts m pcs pza pzas cja caja
bolsa botella lata tetra doypack sachet frasco env envase pet vidrio display surtido surtida surtidos
oferta promo nuevo nueva tienda inglesa ti tipo varios varias sabor sabores color colores
""".split())
_CUANTO = re.compile(r"\d")

# Cuánto pesa cada pista: la marca dice mucho; la categoría de la cadena
# («Bebidas > Refrescos»), más que una palabra suelta del nombre.
PESO_MARCA = 2.0
PESO_CATEGORIA = 2.0
# El código de barras: un empujón chico, y solo hacia una sección que el
# nombre ya proponía (es un indicio, no una confirmación).
EMPUJON_CODIGO = 0.15
# Lo mínimo para decir que un producto es de una sección, y de una subsección.
CONFIANZA_SECCION = 0.5
CONFIANZA_MINIMA = 0.35
# Lo mínimo de los productos de una campaña para que sea de esa sección.
PARTE_MINIMA = 0.20
MAXIMO_SECCIONES = 3
_POR_PALABRA = 6  # subsecciones que se guardan por palabra (las demás no pesan)
# De la categoría de la cadena cuentan solo las palabras que Tienda usa en al menos tantos productos.
# Ivan (15/12/2026), «¿por qué tenemos esa promo acá, cuando la descripción del perfil es esta?»: los
# adornos navideños de El Dorado («Temporada Y Festivos > Navidad») le salían a un comercial de Bebidas.
# «temporada» está en dos vinos de Tienda y nada más: era 100 % Bebidas con el idf más alto, y la
# categoría pesa doble (+20 a Bebidas en cada producto de la colección). Con 10 sigue contando lo que
# sí ayuda («fizz», 15 productos, de «Sidra y Fizz»; «isotónica», «reposera»).
MINIMO_CATEGORIA = 10
# La versión de estas reglas. Mi competencia guarda la sección de cada campaña por día
# (campanas/secciones/AAAA-MM-DD.json): la que se guardó con otra versión se vuelve a calcular.
# Súbanla cada vez que cambie cómo se clasifica (2: MINIMO_CATEGORIA, 15/12/2026).
VERSION = 2


def _sin_tildes(texto: str) -> str:
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def palabras(texto: str) -> list[str]:
    """Las palabras que dicen algo del producto: sin tildes, sin números ni
    medidas, sin «de», «pack», «botella»; el plural, al singular simple
    («galletas» → «galleta»). Pura."""
    out = []
    for p in re.split(r"[^a-z0-9]+", _sin_tildes(texto)):
        if len(p) < 3 or p in _VACIAS or _CUANTO.search(p):
            continue
        if len(p) > 4 and p.endswith("s"):
            p = p[:-1]
        out.append(p)
    return out


def clave_de_marca(marca: str | None) -> str | None:
    m = " ".join(re.split(r"[^a-z0-9]+", _sin_tildes(marca or ""))).strip()
    return f"marca:{m}" if len(m) >= 2 else None


def seccion_de(subseccion: str) -> str:
    """«Almacén > Galletas» → «Almacén». Pura."""
    return (subseccion or "").split(" > ")[0].strip()


@dataclass(frozen=True)
class Resultado:
    seccion: str
    confianza: float          # la parte del puntaje que se lleva su sección (0 a 1)
    subseccion: str           # la subsección que más le cuadra, dentro de esa sección
    confianza_sub: float      # la parte del puntaje que se lleva esa subsección


class Clasificador:
    """Qué palabras y qué marcas van con cada subsección, aprendido de los
    productos de Tienda. Liviano: por palabra, las 6 subsecciones donde más
    aparece y qué parte de las veces (unos pocos MB para ~53.000 productos);
    se arma, se usa y se suelta."""

    def __init__(self, productos: Iterable[tuple[str, str | None, str | None]]):
        """`productos`: (nombre, marca, subsección «Almacén > Galletas») de cada producto de Tienda."""
        cuentas: dict[str, Counter] = defaultdict(Counter)
        n = 0
        for nombre, marca, sub in productos:
            if not sub or seccion_de(sub) not in SECCIONES:
                continue
            n += 1
            claves = set(palabras(nombre))
            if (m := clave_de_marca(marca)) is not None:
                claves.add(m)
            for c in claves:
                cuentas[c][sub] += 1
        self.total = n
        # Por palabra: (peso de la palabra, ((subsección, parte), …)).
        self._pistas: dict[str, tuple[float, tuple[tuple[str, float], ...]]] = {}
        self._veces: dict[str, int] = {}   # en cuántos productos de Tienda está cada palabra
        for c, por_sub in cuentas.items():
            veces = sum(por_sub.values())
            if veces < 2:
                continue  # una sola vez no enseña nada
            idf = math.log(1 + n / veces)
            self._veces[c] = veces
            self._pistas[c] = (idf, tuple((s, k / veces) for s, k in por_sub.most_common(_POR_PALABRA)))

    def __len__(self) -> int:
        return len(self._pistas)

    def puntajes(self, nombre: str, marca: str | None = None, categoria: str | None = None) -> Counter:
        puntos: Counter = Counter()
        pistas = [(c, 1.0) for c in dict.fromkeys(palabras(nombre))]
        if (m := clave_de_marca(marca)) is not None:
            pistas.append((m, PESO_MARCA))
        # De la categoría, solo las palabras que Tienda usa en MINIMO_CATEGORIA productos o más (se lee
        # al clasificar: una prueba lo puede bajar).
        ya = dict(pistas)
        pistas += [(c, PESO_CATEGORIA) for c in dict.fromkeys(palabras(categoria or ""))
                   if c not in ya and self._veces.get(c, 0) >= MINIMO_CATEGORIA]
        for c, peso in pistas:
            if (pista := self._pistas.get(c)) is None:
                continue
            idf, subs = pista
            for sub, parte in subs:
                puntos[sub] += peso * idf * parte
        return puntos

    def clasificar(self, nombre: str, marca: str | None = None, categoria: str | None = None,
                   por_codigo: str | None = None) -> Resultado | None:
        """La subsección que más le cuadra a un producto de otra cadena, o None
        si no se sabe. `por_codigo`: la subsección del producto de Tienda con el
        mismo código de barras (un indicio: empuja solo si el nombre ya la
        proponía entre las tres primeras)."""
        puntos = self.puntajes(nombre, marca, categoria)
        total = sum(puntos.values())
        if not total:
            return None
        orden = [s for s, _ in puntos.most_common(3)]
        if por_codigo and por_codigo in orden:
            puntos[por_codigo] += EMPUJON_CODIGO * total
            total = sum(puntos.values())
        por_seccion: Counter = Counter()
        for sub, p in puntos.items():
            por_seccion[seccion_de(sub)] += p
        seccion, ps = por_seccion.most_common(1)[0]
        sub, psub = max(((s, p) for s, p in puntos.items() if seccion_de(s) == seccion), key=lambda x: x[1])
        return Resultado(seccion, ps / total, sub, psub / total)


def clasificador_del_catalogo(catalogo) -> Clasificador:
    """El clasificador armado con el catálogo de Tienda (productos_ti.Catalogo)."""
    return Clasificador((p.nombre, p.marca, p.seccion) for p in catalogo.productos)


def subsecciones_del_catalogo(catalogo) -> list[str]:
    """Las subsecciones de Tienda («Almacén > Galletas»), en el orden de SECCIONES."""
    subs = {p.seccion for p in catalogo.productos if p.seccion and seccion_de(p.seccion) in SECCIONES}
    return sorted(subs, key=lambda s: (SECCIONES.index(seccion_de(s)), s))


def _repartir(votos: Counter, n: int) -> list[str]:
    return [s for s, k in votos.most_common() if k / n >= PARTE_MINIMA][:MAXIMO_SECCIONES]


def de_campana(fila: dict, clasificador: Clasificador | None, por_gtin: dict | None = None) -> dict:
    """La sección de Tienda de una campaña (una fila del JSON del día). Pura.

    Devuelve {secciones, subsecciones, fuente, clasificados, productos}:
    `fuente` es «productos», «toda la tienda», «la cadena», «el texto» o
    «sin datos»; `secciones` puede ser [GENERAL]."""
    productos = [p for p in fila.get("productos") or [] if isinstance(p, dict) and p.get("nombre")]
    texto = " ".join(str(fila.get(k) or "") for k in ("promo", "medio_condicion", "nota"))
    base = {"secciones": [], "subsecciones": [], "fuente": "sin datos", "clasificados": 0,
            "productos": len(productos)}
    if productos and clasificador is not None:
        votos, subvotos, n = Counter(), Counter(), 0
        for p in productos:
            gemelo = (por_gtin or {}).get(str(p.get("codigo") or "")) if por_gtin else None
            r = clasificador.clasificar(p["nombre"], p.get("marca"), p.get("categoria"),
                                        getattr(gemelo, "seccion", None))
            if r is None or r.confianza < CONFIANZA_SECCION:
                continue
            n += 1
            votos[r.seccion] += 1
            if r.confianza_sub >= CONFIANZA_MINIMA:
                subvotos[r.subseccion] += 1
        if n:
            secciones = _repartir(votos, n)
            if len(votos) >= 4 and votos.most_common(1)[0][1] / n < 0.4:
                secciones = [GENERAL]   # se reparte en muchas sin una que mande
            return {**base, "secciones": secciones or [GENERAL], "subsecciones": _repartir(subvotos, n),
                    "fuente": "productos", "clasificados": n}
    if _DE_TODO.search(texto):
        return {**base, "secciones": [GENERAL], "fuente": "toda la tienda"}
    if (linea := LINEA_DE_LA_CADENA.get(str(fila.get("cadena") or ""))):
        return {**base, "secciones": list(linea), "fuente": "la cadena"}
    if (dice := secciones_del_texto(texto)) and len(dice) <= 2:
        return {**base, "secciones": dice, "fuente": "el texto"}
    # La pauta de una marca (lo que leyó Valentina en el banner: «Coca-Cola»).
    anunciante = str(fila.get("anunciante") or "").strip()
    if anunciante and clasificador is not None:
        r = clasificador.clasificar("", marca=anunciante)
        if r is not None and r.confianza >= 0.7:
            return {**base, "secciones": [r.seccion], "fuente": "la marca"}
    return base


def secciones_del_texto(texto: str) -> list[str]:
    """Las secciones que nombra un texto con sus palabras claras
    (PALABRAS_DE_SECCION), en el orden de la tienda. Pura."""
    t = " " + " ".join(re.split(r"[^a-z0-9]+", _sin_tildes(texto))) + " "
    return [sec for sec in SECCIONES
            if any(re.search(r"\b" + re.escape(palabra), t) for palabra in PALABRAS_DE_SECCION.get(sec, ()))]
