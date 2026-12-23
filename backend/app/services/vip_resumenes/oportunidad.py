"""Clientes VIP, etapa 5: el formato de lo que se le puede ofrecer a cada cliente en un mes (vip_cliente_oportunidad).

Una fila por mes con un gzip en el formato de la etapa 3 (perfil.py: «VIPT», encabezado JSON y columnas), con tipo
«oportunidad». Lo arma el trabajo aparte (etapa5.py) para el último mes cargado y lo lee la API sin numpy:

- los ids ordenados y, de cada cliente, en la misma posición: sus 2 ofertas (categoría, subcategoría, tipo, banda de
  confianza, valor en $ por mes y, si es de ese tipo, su subcategoría puente: cada oferta la suya, porque las dos
  pueden ser puentes a categorías distintas), la brecha con sus parecidos ($ por mes), el techo estimado (P75 y P90
  del gasto mensual de los clientes como él) y su gasto mensual;
- aparte, lo que compra de menos (posición del cliente, categoría, brecha y la parte de sus parecidos que la compra):
  así la API arma «compran de menos» por categoría para cualquier grupo del filtro;
- en el encabezado, los nombres de las categorías y subcategorías, el producto representativo de cada subcategoría y la
  confianza de cada tipo y banda (la de la prueba hacia atrás): la confianza de una oferta sale de ahí.

Tiene ids: va en su propia tabla, con seguridad por fila, y nunca en vip_resumen. Puro: lo usan el trabajo y la API.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right

from app.services.vip_resumenes import perfil as pf

TIPOS = ("compra_de_menos", "puente", "volver")
COMPRA_DE_MENOS, PUENTE, VOLVER = 0, 1, 2
SIN = 255          # sin oferta (tipo y banda)
SIN_MEDIR = 255    # la confianza (en %) de una oferta sin la prueba hacia atrás: no hay probabilidad medida
SIN_CAT = -1

COLUMNAS = (("ids", "q"),
            ("o1_cat", "h"), ("o1_sub", "h"), ("o1_tipo", "B"), ("o1_banda", "B"), ("o1_conf", "B"), ("o1_valor", "i"),
            ("o1_puente", "h"),
            ("o2_cat", "h"), ("o2_sub", "h"), ("o2_tipo", "B"), ("o2_banda", "B"), ("o2_conf", "B"), ("o2_valor", "i"),
            ("o2_puente", "h"),
            ("brecha", "i"), ("techo75", "i"), ("techo90", "i"), ("gasto", "i"))
COLUMNAS_MENOS = (("m_pos", "i"), ("m_cat", "h"), ("m_brecha", "i"), ("m_pc", "B"))
NOMBRES_TIPO = {"compra_de_menos": "Compra de menos que sus parecidos", "puente": "Categoría nueva por un puente",
                "volver": "Volver a una categoría que dejó"}


def armar(meta: dict, columnas: dict[str, object], menos: dict[str, object]) -> bytes:
    """El blob de un mes. `columnas`: las de COLUMNAS (bytes de numpy o listas, con los ids ordenados); `menos`: las de
    COLUMNAS_MENOS (ordenadas por posición). ValueError si una columna no tiene el largo de las demás."""
    salida = []
    n = None
    for nombre, tipo in COLUMNAS:
        b, k = pf._bytes(columnas[nombre], tipo)
        if n is not None and k != n:
            raise ValueError(f"la columna {nombre} no tiene el largo de las demás")
        n = k
        salida.append((nombre, tipo, b))
    m = None
    for nombre, tipo in COLUMNAS_MENOS:
        b, k = pf._bytes(menos[nombre], tipo)
        if m is not None and k != m:
            raise ValueError(f"la columna {nombre} no tiene el largo de las demás")
        m = k
        salida.append((nombre, tipo, b))
    return pf.empaquetar({**meta, "tipo": "oportunidad", "v": 2, "clientes": n or 0}, salida)


class Oportunidades:
    """El blob de un mes, leído: los ids ordenados y, en la misma posición, lo de cada cliente."""

    def __init__(self, meta: dict, columnas: dict):
        self.meta = meta
        if "o1_puente" not in columnas and "puente" in columnas:
            # Un blob de antes (v1, con un solo puente por cliente) hasta que el trabajo lo rearma: las dos ofertas con
            # ese puente, como se leía entonces.
            columnas = {**columnas, "o1_puente": columnas["puente"], "o2_puente": columnas["puente"]}
        for nombre, _t in COLUMNAS + COLUMNAS_MENOS:
            setattr(self, nombre, columnas[nombre])
        self._cal = {}
        for tipo, x in (meta.get("calibracion") or {}).items():
            self._cal[TIPOS.index(tipo)] = x

    @property
    def mes(self) -> str:
        return self.meta["mes"]

    def __len__(self) -> int:
        return len(self.ids)

    def posicion(self, id_cliente: int) -> int | None:
        i = bisect_left(self.ids, int(id_cliente))
        return i if i < len(self.ids) and self.ids[i] == int(id_cliente) else None

    def categoria(self, k: int) -> dict | None:
        if k is None or k < 0 or k >= len(self.meta["categorias"]):
            return None
        c = self.meta["categorias"][k]
        return {"clave": c[0], "nombre": c[1]}

    def subcategoria(self, s: int) -> dict | None:
        if s is None or s < 0 or s >= len(self.meta["subcategorias"]):
            return None
        x = self.meta["subcategorias"][s]
        prod = (self.meta.get("productos") or [None] * (s + 1))[s]
        return {"clave": x[1], "nombre": x[2], "producto": {"sku": prod[0], "nombre": prod[1]} if prod else None}

    def confianza(self, tipo: int, banda: int) -> dict | None:
        """La confianza de una oferta de ese tipo y banda: la tasa con la que se compró en la prueba hacia atrás, con
        su rango, y si usa la del tipo (la banda tenía menos de 30)."""
        t = self._cal.get(tipo)
        if not t or tipo == SIN:
            return None
        bandas = t.get("bandas") or []
        b = bandas[banda] if 0 <= banda < len(bandas) else None
        if b is None:
            return None
        return {"tasa": b["tasa"], "desde": b["desde_ic"], "hasta": b["hasta_ic"], "usa_tipo": b["usa_tipo"],
                "n": b["n"], "sin_prueba": bool(t.get("sin_prueba"))}

    def ofertas(self, i: int) -> list[dict]:
        """Las 2 ofertas del cliente en la posición i (las que tiene)."""
        salida = []
        for p in ("o1", "o2"):
            tipo = getattr(self, p + "_tipo")[i]
            if tipo == SIN:
                continue
            banda = getattr(self, p + "_banda")[i]
            k, s = getattr(self, p + "_cat")[i], getattr(self, p + "_sub")[i]
            cal = self.confianza(tipo, banda) or {}
            sin_prueba = bool(self.meta.get("sin_prueba"))
            # La confianza de la oferta: la de su tipo y banda en la prueba hacia atrás, con su rango de Wilson. Sin esa
            # prueba (o si su tipo no tuvo casos), no hay probabilidad medida: tasa None («Sin medir», sin nivel).
            c = getattr(self, p + "_conf")[i]
            medida = not sin_prueba and c != SIN_MEDIR
            confianza = {"tasa": c / 100 if medida else None,
                         "desde": cal.get("desde") if medida else None, "hasta": cal.get("hasta") if medida else None,
                         "usa_tipo": cal.get("usa_tipo") if medida else None, "n": cal.get("n"),
                         "sin_prueba": sin_prueba, "medida": medida}
            # La subcategoría puente de ESTA oferta (-1 si no es un puente): las dos ofertas pueden ser puentes, cada
            # una con el suyo.
            puente = getattr(self, p + "_puente")[i] if tipo == PUENTE else -1
            salida.append({"tipo": TIPOS[tipo], "tipo_cod": tipo, "banda": banda, "categoria": self.categoria(k),
                           "cat": k, "sub": s, "subcategoria": self.subcategoria(s),
                           "valor": getattr(self, p + "_valor")[i], "confianza": confianza, "puente_sub": puente})
        return salida

    def menos_de(self, pos: list[int]) -> list[tuple[int, int, int]]:
        """(categoría, brecha, parte de los parecidos en %) de lo que compran de menos los clientes en esas posiciones.
        La lista va ordenada por posición: búsqueda binaria por cliente (no recorre la lista entera por cada uno)."""
        salida = []
        for i in sorted(set(pos)):
            a, b = bisect_left(self.m_pos, i), bisect_right(self.m_pos, i)
            salida.extend((self.m_cat[j], self.m_brecha[j], self.m_pc[j]) for j in range(a, b))
        return salida


def leer(blob: bytes) -> Oportunidades:
    meta, columnas = pf.desempaquetar(blob)
    if meta.get("tipo") != "oportunidad":
        raise pf.FormatoDesconocido("no es un blob de oportunidades")
    return Oportunidades(meta, columnas)


def nivel(tasa: float | None) -> str | None:
    """Alta (40% o más), Media (20 a 40%) o Baja (menos de 20%): la probabilidad medida en la prueba hacia atrás. Sin
    ella (None: «Sin medir»), ningún nivel."""
    from app.services.vip_resumenes import reglas  # noqa: PLC0415

    if tasa is None:
        return None
    return "Alta" if tasa >= reglas.CONFIANZA_ALTA else "Media" if tasa >= reglas.CONFIANZA_MEDIA else "Baja"


def wilson(k: float, n: float, z: float = 1.96) -> tuple[float | None, float | None, float | None]:
    """(proporción, desde, hasta) del rango de Wilson al 95%. (None, None, None) sin casos. Pura."""
    import math  # noqa: PLC0415

    if not n or n <= 0:
        return None, None, None
    p = k / n
    d = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / d
    e = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, centro - e), min(1.0, centro + e)
