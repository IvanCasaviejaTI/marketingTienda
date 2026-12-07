"""El cruce de la corrida masiva de productos relacionados: lo puro, sin red
ni base, para poder probarlo (tests/test_cruce_masivo.py). Lo usa
relacionar_todo.py.

Un producto de Tienda contra el catálogo entero de cada cadena:

1. **Código de barras**, salvo los genéricos (`codigos_genericos`): los de
   balanza o de circulación interna (empiezan con 2), los que no son un GTIN
   de verdad, los propios de la cadena (Ta-Ta) y los que en una misma cadena
   (o en Tienda) llevan productos distintos: El Dorado le pone «7771» a la
   Coca-Cola retornable y un mismo EAN a sabores distintos.
2. **Candidatos por palabras** (`Indice.candidatos`): las publicaciones que
   comparten las palabras más raras del nombre (o la marca), para no
   comparar 53.000 contra 67.000.
3. **El puntaje** de la pestaña Relacionadas (relacionados.puntaje): nombre,
   marca, tamaño, variante (también el color), código y precio, con sus topes.
4. **Clasificar** (`clasificar`), por cadena: «dudoso» va a Doña Tina con sus
   mejores candidatos; «nada», nada. Nada se relaciona solo: Ivan
   (03/12/2026), «el código de barras NUNCA decide solo», porque muchas
   veces es genérico o está mal. El código sirve para encontrar al candidato
   y suma al puntaje; quien confirma es Doña Tina mirando las fotos, y sin
   las dos fotos su «sí» queda «para revisar» por una persona.

GDU (Disco, Devoto, Géant) es un solo catálogo: se cruza una vez por su
número de producto y la relación sale para cada cadena que lo vende.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

from app.services import relacionados as rel
from app.services.codigos_de_barras import codigo_util, es_gtin
from app.services.mismo_producto import MIEMBROS_DE_GDU, TIENDAS_CON_CODIGO_PROPIO, parecido
from app.services.productos_ti import normalizar

# Desde acá le pregunta a Doña Tina. En el piloto, de 60 a 69 casi todo era
# otro producto (otra variedad de la misma marca). Y ni con 92 o más se
# relaciona solo: de 68 así, unas 7 eran otro sabor, fragancia o color
# (Sauvignon Blanc por Pinot Noir, Poett Bebé por Poett Lavanda).
DUDOSO_DESDE = 70
# Con el mismo código pero tamaño o marca distintos (el puntaje queda topeado
# en 45 o 55): también lo mira Doña Tina, porque el código dice que puede ser.
DUDOSO_CON_CODIGO_DESDE = 45
# Sin el mismo código, el nombre tiene que parecerse al menos esto: con la
# marca y el precio iguales se llega a 70 con un nombre que no tiene nada
# que ver («Vestido … Celeste» y la botella de la marca Celeste).
NOMBRE_MINIMO = 60
CANDIDATOS = 40          # publicaciones por cadena que se puntúan
DUDOSOS_POR_CADENA = 2   # las que ve Doña Tina de cada cadena
LISTA_LARGA = 3000       # una palabra en más publicaciones que esto no sirve para encontrar


def tokens_de_tamano(nombre: str) -> list[str]:
    """El tamaño como una palabra más para buscar candidatos («#ml6250»): el
    bidón Salus de 6,25 L de GDU («Agua SALUS bidón 6.25 L») no compartía
    con el de Tienda («Agua Mineral Natural SALUS sin Gas 6.25 L») más que
    «agua» y «salus», y quedaba atrás de las otras Salus (07/12/2026)."""
    return [f"#{unidad}{valor:g}" for unidad, valor in rel.tamanos(nombre).items()]


def grupo_de(tienda: str) -> str:
    return "GDU" if tienda in MIEMBROS_DE_GDU else tienda


# ── Los códigos que no sirven ────────────────────────────────────────────────

def codigo_cruzable(codigo, tienda: str | None = None) -> str | None:
    """El código de barras si sirve para cruzar cadenas: un GTIN de verdad,
    que no sea de balanza ni de circulación interna (EAN-13 que empieza con
    2 o con cuatro ceros, como los internos de Ta-Ta: «0000247796000») y que
    no sea un número propio de la cadena (el «barcode» que trae el buscador
    de Ta-Ta; su código de barras de verdad viene aparte, ver codigo_de)."""
    if tienda in TIENDAS_CON_CODIGO_PROPIO:
        return None
    crudo = "".join(ch for ch in str(codigo or "") if ch.isdigit())
    if len(crudo) == 13 and crudo.startswith("0000"):
        return None
    n = codigo_util(codigo)
    if not n or not es_gtin(n):
        return None
    if len(n) == 13 and n.startswith("2"):
        return None
    return n


def codigo_de(pub: dict) -> str | None:
    """El código de barras de una publicación para cruzar. El de Ta-Ta viene
    en «ean» (de su catálogo, tata_graphql.codigos_de_barras): su «barcode»
    es su número propio."""
    if pub.get("ean"):
        return codigo_cruzable(pub["ean"])
    return codigo_cruzable(pub.get("barcode"), pub.get("tienda"))


def _distintos(a: str, b: str) -> bool:
    """Si dos nombres son productos distintos (otro tamaño, otro sabor u otro
    producto), no la misma cosa escrita de otra forma."""
    if (rel.mismo_tamano(a, b) is False or rel.variantes(a) != rel.variantes(b) or rel.mismo_color(a, b) is False
            or rel.choques(a, b)):
        return True
    return parecido(a, b) < 70


def codigos_genericos(publicaciones: list[dict]) -> set[str]:
    """Los códigos que en un mismo catálogo llevan productos distintos.
    `publicaciones`: {"nombre", "barcode", "tienda"?, "ean"?}."""
    por_codigo: dict[str, list[str]] = defaultdict(list)
    for p in publicaciones:
        c = codigo_de(p)
        if c:
            por_codigo[c].append(p["nombre"])
    genericos = set()
    for c, nombres in por_codigo.items():
        unicos = list(dict.fromkeys(normalizar(n) for n in nombres))
        if len(unicos) < 2:
            continue
        if any(_distintos(unicos[0], otro) for otro in unicos[1:]):
            genericos.add(c)
    return genericos


# ── Las publicaciones de las cadenas ─────────────────────────────────────────

def unir_gdu(publicaciones: list[dict]) -> list[dict]:
    """Una publicación por producto: las de Disco, Devoto y Géant con el mismo
    número de producto van juntas, con lo de cada una en `miembros`."""
    salida, de_gdu = [], {}
    for p in publicaciones:
        if p["tienda"] in MIEMBROS_DE_GDU and p.get("sku"):
            g = de_gdu.get(p["sku"])
            if g is None:
                g = de_gdu[p["sku"]] = {**p, "grupo": "GDU", "miembros": []}
                salida.append(g)
            g["miembros"].append({k: p.get(k) for k in (
                "tienda", "precio", "precio_lista", "moneda", "url", "sucursal_id", "sucursal_nombre", "sucursales")})
        else:
            salida.append({**p, "grupo": grupo_de(p["tienda"])})
    return salida


class Indice:
    """Las publicaciones de todas las cadenas, listas para cruzar: por
    código de barras (sin los genéricos) y por palabra."""

    def __init__(self, publicaciones: list[dict], cat=None):
        self.pubs = unir_gdu(publicaciones)
        self.grupos = sorted({p["grupo"] for p in self.pubs})
        self.genericos: dict[str, set[str]] = {}
        por_grupo: dict[str, list[int]] = defaultdict(list)
        for i, p in enumerate(self.pubs):
            por_grupo[p["grupo"]].append(i)
        self.por_codigo: dict[str, dict[str, list[int]]] = {}
        self.por_palabra: dict[str, dict[str, list[int]]] = {}
        for g, idxs in por_grupo.items():
            self.genericos[g] = codigos_genericos([self.pubs[i] for i in idxs])
            codigos: dict[str, list[int]] = defaultdict(list)
            palabras: dict[str, list[int]] = defaultdict(list)
            for i in idxs:
                p = self.pubs[i]
                c = codigo_de(p)
                if c and c not in self.genericos[g]:
                    codigos[c].append(i)
                for w in set(rel._palabras(p["nombre"]) + rel._palabras(p.get("marca") or "") + tokens_de_tamano(p["nombre"])):
                    palabras[w].append(i)
            self.por_codigo[g] = codigos
            self.por_palabra[g] = palabras
        self.n_por_grupo = {g: len(v) for g, v in por_grupo.items()}
        # Los genéricos de Tienda: un mismo código en productos distintos.
        self.genericos_ti: set[str] = set()
        if cat is not None:
            self.genericos_ti = codigos_genericos(
                [{"nombre": p.nombre, "barcode": p.gtin} for p in cat.productos])
        self.frec = rel.frecuencias(cat) if cat is not None else None

    def candidatos(self, grupo: str, nombre: str, marca: str | None, codigo: str | None,
                   tope: int = CANDIDATOS) -> list[int]:
        """Las publicaciones de `grupo` que vale la pena puntuar: las del mismo
        código y las que más palabras raras comparten con el nombre."""
        elegidos: list[int] = []
        if codigo:
            elegidos += self.por_codigo.get(grupo, {}).get(codigo, [])
        palabras = self.por_palabra.get(grupo, {})
        total = max(1, self.n_por_grupo.get(grupo, 1))
        puntos: Counter = Counter()
        de_la_marca = set(rel._palabras(marca or ""))
        for w in set(rel._palabras(nombre) + tokens_de_tamano(nombre)) | de_la_marca:
            lista = palabras.get(w)
            if not lista or len(lista) > LISTA_LARGA:
                continue
            peso = math.log(total / len(lista)) + (1.0 if w in de_la_marca else 0.0)
            for i in lista:
                puntos[i] += peso
        for i, _ in puntos.most_common(tope):
            if i not in elegidos:
                elegidos.append(i)
        return elegidos


# ── Clasificar ───────────────────────────────────────────────────────────────

def clasificar(puntuados: list[dict]) -> tuple[str, list[dict]]:
    """«dudoso» (los mejores candidatos, para Doña Tina) o «nada» (con el
    mejor descartado, para revisar lo que se pierde). El del mismo código va
    primero: es el que más chances tiene, pero también lo mira Doña Tina.
    `puntuados`: cada uno con «total» y «detalle» (relacionados.puntaje)."""
    if not puntuados:
        return "nada", []
    orden = sorted(puntuados, key=lambda c: (c["detalle"].get("codigo") is not True, -c["total"],
                                             -rel.parecido_del_nombre(c)))
    dudosos = [c for c in orden
               if (c["total"] >= DUDOSO_DESDE and (c["detalle"].get("nombre") or 0) >= NOMBRE_MINIMO)
               or (c["detalle"].get("codigo") is True and c["total"] >= DUDOSO_CON_CODIGO_DESDE)]
    if dudosos:
        return "dudoso", dudosos[:DUDOSOS_POR_CADENA]
    return "nada", sorted(orden, key=lambda c: (-c["total"], -rel.parecido_del_nombre(c)))[:1]


def _como_ti(p, marca_feed: str | None, frec) -> dict:
    ti = rel.ti_como_dict(p)
    ti["marca"] = ti.get("marca") or marca_feed
    ti["distintivas"] = rel.distintivas(p.nombre, ti["marca"], frec)
    return ti


def cruzar_uno(indice: Indice, p, marca_feed: str | None = None) -> dict:
    """Un producto de Tienda contra todas las cadenas del índice."""
    ti = _como_ti(p, marca_feed, indice.frec)
    codigo_ti = codigo_cruzable(p.gtin)
    if codigo_ti in indice.genericos_ti:
        codigo_ti = None
    ti_para_puntaje = {**ti, "barcode": codigo_ti}
    cadenas = {}
    for g in indice.grupos:
        puntuados = []
        for i in indice.candidatos(g, p.nombre, ti["marca"], codigo_ti):
            pub = indice.pubs[i]
            codigo = codigo_de(pub)
            if codigo in indice.genericos.get(g, ()):
                codigo = None
            otro = {**pub, "barcode": codigo, "ean": codigo if pub.get("ean") else None,
                    "distintivas": rel.distintivas(pub["nombre"], pub.get("marca"), indice.frec)}
            r = rel.puntaje(ti_para_puntaje, otro)
            if r["total"] >= DUDOSO_CON_CODIGO_DESDE:
                puntuados.append({**_publicacion(pub, i), "total": r["total"], "detalle": r["detalle"]})
        estado, cands = clasificar(puntuados)
        if cands:  # de «nada» queda el mejor descartado, para revisar lo que se pierde
            cadenas[g] = {"estado": estado, "candidatos": cands}
    return {
        "sku": p.sku, "nombre": p.nombre, "marca": ti["marca"], "gtin": p.gtin, "gtin_cruzable": codigo_ti,
        "precio": p.precio, "oferta": p.oferta, "moneda": p.moneda, "foto": p.foto, "cadenas": cadenas,
    }


def ref_de(pub: dict) -> str:
    """Cómo se reconoce una publicación entre una bajada y otra: su grupo
    (GDU junta Disco, Devoto y Géant) y su número de producto en la cadena."""
    return f"{pub['grupo']}:{pub.get('sku') or pub['nombre']}"


def _publicacion(pub: dict, i: int) -> dict:
    return {
        "clave": i, "ref": ref_de(pub), "grupo": pub["grupo"], "tienda": pub["tienda"], "sku": pub.get("sku"),
        "nombre": pub["nombre"], "marca": pub.get("marca"), "barcode": pub.get("barcode"), "ean": pub.get("ean"),
        "precio": pub.get("precio"), "precio_lista": pub.get("precio_lista"), "moneda": pub.get("moneda"),
        "url": pub.get("url"), "sucursal_id": pub.get("sucursal_id"), "sucursal_nombre": pub.get("sucursal_nombre"),
        "sucursales": pub.get("sucursales"), "miembros": pub.get("miembros"),
    }


# ── La huella de la foto (sin Doña Tina) ─────────────────────────────────────

def se_confirma_con_huella(c: dict) -> bool:
    """Si un candidato puede confirmarse con la huella de la foto, sin Doña
    Tina: el mismo código de barras (que no es genérico), el mismo tamaño (o
    uno no lo dice), la misma variante y nada que se contradiga. Ivan
    (03/12/2026): «el código de barras nunca decide solo»; acá decide junto
    con la foto, que es lo que mira Doña Tina."""
    d = c.get("detalle") or {}
    return (d.get("codigo") is True and d.get("tamano") is not False and d.get("variante") is True
            and d.get("color") is not False and not d.get("choca"))


def confirmar_con_huella(candidatos: list[dict], huella_ti: int | None, huellas: list[int | None]) -> dict[int, dict]:
    """{índice: veredicto} de los candidatos que la huella confirma (ver
    se_confirma_con_huella y relacionados.misma_foto)."""
    salida = {}
    for i, (c, h) in enumerate(zip(candidatos, huellas)):
        if se_confirma_con_huella(c) and rel.misma_foto(huella_ti, h):
            salida[i] = {"mismo": True, "foto": "igual", "huella": True,
                         "por_que": "Mismo código de barras, tamaño y variante, y la misma foto."}
    return salida


# ── Lo que se propone relacionar ─────────────────────────────────────────────

def _con_las_dos_fotos(v: dict) -> bool:
    """Si Doña Tina vio la foto de Tienda y la de la cadena."""
    return v.get("foto") in ("igual", "distinta") and v.get("foto_ti", True) and v.get("foto_cadena", True)


def relaciones_de(fila: dict, ia: dict | None) -> list[dict]:
    """Las relaciones propuestas de un producto, una por cadena (y una por
    cada cadena de GDU que lo vende):

    - «ia»: Doña Tina dijo que es el mismo viendo las dos fotos (si dijo que
      sí a dos, la de más puntaje).
    - «revisar»: sin las dos fotos su respuesta no es definitiva, diga que sí
      o que no: el mejor candidato de esa cadena queda para que lo mire una
      persona, si el puntaje da para dudar (el queso Old Amsterdam sin foto
      en Disco). Con las fotos y un «no», no se propone."""
    veredictos = {}
    if ia and not ia.get("fallo"):
        veredictos = {v["ref"]: v for v in ia.get("veredictos") or [] if v.get("ref")}
    salida = []
    for g, cadena in fila["cadenas"].items():
        if cadena["estado"] != "dudoso":
            continue
        mirados = [(c, veredictos[c["ref"]]) for c in cadena["candidatos"] if c["ref"] in veredictos]
        con_fotos = [(c, v) for c, v in mirados if v.get("mismo") and _con_las_dos_fotos(v)]
        sin_fotos = [(c, v) for c, v in mirados if not _con_las_dos_fotos(v)
                     and (v.get("mismo") or (c["total"] >= DUDOSO_DESDE
                                             and (c["detalle"].get("nombre") or 0) >= NOMBRE_MINIMO))]
        if con_fotos:
            elegido, v = max(con_fotos, key=lambda cv: (cv[0]["total"], rel.parecido_del_nombre(cv[0])))
            # «foto»: mismo código, tamaño y variante, y la misma foto (la
            # huella, sin Doña Tina: confirmar_con_huella).
            como = "foto" if v.get("huella") else "ia"
        elif sin_fotos:
            elegido, v = max(sin_fotos, key=lambda cv: (bool(cv[1].get("mismo")), cv[0]["total"]))
            como = "revisar"
        else:
            continue
        for m in elegido.get("miembros") or [elegido]:
            salida.append({
                "ti_sku": fila["sku"], "ti_nombre": fila["nombre"], "grupo": g, "cadena": m["tienda"],
                "id_cadena": elegido.get("sku"), "url": m.get("url"), "nombre": elegido["nombre"],
                "marca": elegido.get("marca"), "barcode": elegido.get("ean") or elegido.get("barcode"),
                "precio": m.get("precio"),
                "precio_lista": m.get("precio_lista"), "moneda": m.get("moneda"),
                "sucursal_id": m.get("sucursal_id"), "sucursal_nombre": m.get("sucursal_nombre"),
                "coincidencia": elegido["total"], "mismo_codigo": elegido["detalle"].get("codigo") is True,
                "como": como, "foto": v.get("foto"), "imagen": v.get("imagen"), "por_que": v.get("por_que"),
            })
    return salida
