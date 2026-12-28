"""Datos INVENTADOS para las pruebas de la etapa 2 de Clientes VIP (nada real: el repo es público).

- `tablas(lineas)`: lo que arma el navegador al cargar (frontend/lib/clientes-vip/resumen.ts,
  `lineasDeDetalle`, y detalle.ts, `comprimirDetalle`), en Python y en chico: de líneas de ticket a las cuatro
  tablas del detalle, con la cabecera y las comillas como las escribe el navegador.
- `partes(filas, por_parte)`: cada lote, un gzip completo, como en vip_detalle.
- `verdad()` y `cargas_de_prueba()`: unos meses de compras de 30 clientes, con trampas (una carga vieja que
  sigue «lista», un febrero incompleto que pisa otra carga, «Almacén» con tilde, el pollo que pasa a rotisería,
  una carga cortada).
- `FuenteEnMemoria`: lo que el trabajo lee de la base, sin base (para las pruebas del cálculo).
- La etapa 5 (abajo): el margen de cada línea (venta × una tasa por categoría ± un ruido fijo), el canal de cada línea,
  la venta por día y por día y canal, el costo por artículo y mes y la billetera por cliente y por segmento.
- `persona_inventada(cliente)`: el sexo y el año de nacimiento de la etapa 6 (con trampas: sin dato, una fecha rara y
  alguien que cambia de tramo de un año al otro). La fuente los devuelve si `con_personas`.
- `respuestas_etapa6_inventadas()`: lo que devuelve cada ruta de la etapa 6 (selección, Loyalty, Salesforce, el peso en la
  tienda, «qué falta», la composición de un grupo), con y sin datos, para las capturas de la pantalla.

Una línea: dict con cliente (int), fecha ('AAAA-MM-DD'), ticket, sku ('' si no tiene), producto, categoria,
subcategoria, marca, mp ('si' | 'no' | ''), venta, unidades.
"""
from __future__ import annotations

import calendar
import gzip
from datetime import date

import numpy as np

NOMBRE_MP = ["Marca propia", "Otras marcas", "Sin dato"]


def limpio(t: str) -> str:
    return '"' + t.replace('"', '""') + '"' if any(c in t for c in ';"\n') else t


def _num(x: float) -> str:
    """Como JS escribe Math.round(x * 100) / 100."""
    v = round(x * 100) / 100
    return str(int(v)) if v == int(v) else repr(v)


def _mp(t: str) -> int:
    t = (t or "").strip().lower()
    if t in ("si", "sí", "s", "true", "1"):
        return 0
    if t in ("no", "n", "false", "0"):
        return 1
    return 2


def tablas(lineas: list[dict], sin_dato_mp: bool = False) -> dict[str, list[str]]:
    """Las 4 tablas (cada una: cabecera + filas) de UN archivo, en el orden en que aparecen."""
    cat_idx: dict[str, int] = {}
    categorias: list[str] = []
    meses: list[str] = []
    cm: dict[tuple, dict] = {}
    vistos_cat: dict[tuple, set] = {}
    cs: dict[tuple, dict] = {}
    pm: dict[str, dict] = {}
    vistos_sku: dict[str, set] = {}
    productos: dict[str, list] = {}
    for ln in lineas:
        mes = ln["fecha"][:7]
        cat = (ln["categoria"].strip() or "Sin categoría").replace("=", "-")
        if cat not in cat_idx:
            cat_idx[cat] = len(categorias) if len(categorias) < 63 else 63
            if len(categorias) < 63:
                categorias.append(cat)
        ic = cat_idx[cat]
        compra = (ln["ticket"], ln["fecha"])
        a = cm.setdefault((ln["cliente"], mes), {})
        x = a.setdefault(ic, [np.float32(0), np.float32(0), 0])
        x[0] = np.float32(float(x[0]) + ln["venta"])
        x[1] = np.float32(float(x[1]) + ln["unidades"])
        v = vistos_cat.setdefault((ln["cliente"], mes, ic), set())
        if compra not in v:
            v.add(compra)
            x[2] += 1
        sub = (ln["subcategoria"].strip() or "Sin subcategoría")[:120]
        if mes not in meses:
            meses.append(mes)
        s = cs.setdefault((ln["cliente"], ic, sub), {"meses": 0, "venta": 0.0, "unidades": 0.0})
        s["meses"] |= 1 << meses.index(mes)
        s["venta"] += ln["venta"]
        s["unidades"] += ln["unidades"]
        sku = ln["sku"].strip()
        if sku:
            k = pm.setdefault(f"{sku}|{mes}", {"venta": 0.0, "unidades": 0.0, "tickets": 0})
            k["venta"] += ln["venta"]
            k["unidades"] += ln["unidades"]
            vs = vistos_sku.setdefault(f"{sku}|{mes}", set())
            if (ln["cliente"], compra) not in vs:
                vs.add((ln["cliente"], compra))
                k["tickets"] += 1
            if sku not in productos:
                productos[sku] = [ln["producto"].strip()[:160], categorias[ic] if ic < 63 else "Otras",
                                  ln["subcategoria"].strip()[:160], ln["marca"].strip()[:160],
                                  "Sin dato" if sin_dato_mp else NOMBRE_MP[_mp(ln["mp"])]]
    out = {"cliente_mes_categoria": ["id_cliente;mes;categoria;venta;unidades;tickets"],
           "cliente_subcategoria": ["id_cliente;categoria;subcategoria;meses;venta;unidades"],
           "producto_mes": ["sku;mes;venta;unidades;tickets"],
           "productos": ["sku;producto;categoria;subcategoria;marca;marca_propia"]}

    def nombre(ic):
        return categorias[ic] if ic < 63 else "Otras"
    for (cli, mes), a in cm.items():
        for ic, (v, u, t) in sorted(a.items()):
            if not t and not float(v):
                continue
            out["cliente_mes_categoria"].append(f"{cli};{mes};{limpio(nombre(ic))};{round(float(v))};{_num(float(u))};{t}")
    for (cli, ic, sub), s in cs.items():
        ms = "|".join(sorted(m for i, m in enumerate(meses) if s["meses"] & (1 << i)))
        out["cliente_subcategoria"].append(f"{cli};{limpio(nombre(ic))};{limpio(sub)};{ms};{round(s['venta'])};{_num(s['unidades'])}")
    for clave, k in pm.items():
        sku, mes = clave.rsplit("|", 1)
        out["producto_mes"].append(f"{limpio(sku)};{mes};{round(k['venta'])};{_num(k['unidades'])};{k['tickets']}")
    for sku, p in productos.items():
        out["productos"].append(";".join(limpio(x) for x in [sku, *p]))
    return out


def partes(filas: list[str], por_parte: int) -> list[tuple[int, int, bytes]]:
    """Como comprimirDetalle: lotes de `por_parte` líneas (la cabecera cuenta en el primero), cada uno un gzip."""
    salida = []
    for n, i in enumerate(range(0, len(filas), por_parte)):
        lote = filas[i:i + por_parte]
        salida.append((n, len(lote) - (1 if n == 0 else 0), gzip.compress(("\n".join(lote) + "\n").encode("utf-8"), mtime=0)))
    return salida


# ---------------------------------------------------------------------------
# Las compras inventadas
# ---------------------------------------------------------------------------

MESES = [f"2025-{m:02d}" for m in range(1, 13)] + ["2026-01", "2026-02", "2026-03"]
CATALOGO = [  # sku, producto, categoría, subcategoría, marca, marca propia
    ("000123", 'ARROZ "FINO" 1KG', "ALMACEN", "ARROZ", "M1", "si"),
    ("7730000000017", "FIDEOS; MOÑITA", "ALMACEN", "PASTAS SECAS", "M2", "no"),
    ("555", "ASADO", "CARNICERIA", "VACUNO", "", ""),
    ("556", "POLLO", "CARNICERIA", "AVES", "", ""),
    ("700", "MILANESA", "ROTISERIA", "", "", "no"),
    ("800", 'TV 32"', "ELECTRO", "TELEVISORES", "M3", "no"),
    ("900", "AGUA", "BEBIDAS", "AGUAS " + "X" * 130, "M4", "no"),
    ("901", "JABON", "LIMPIEZA; HOGAR", "JABONES", "M5", "si"),
]


def verdad(semilla: int = 11, meses: list[str] = MESES) -> dict[str, list[dict]]:
    """Las líneas de cada mes (la «realidad»), inventadas."""
    rng = np.random.default_rng(semilla)
    por_mes: dict[str, list[dict]] = {m: [] for m in meses}
    for im, mes in enumerate(meses):
        dias = calendar.monthrange(int(mes[:4]), int(mes[5:]))[1]
        for cli in range(1000, 1030):
            if cli == 1025 and mes >= "2026-01":
                continue                            # 1025 deja de venir en 2026
            for nt in range(int(rng.integers(1, 4))):
                dia = int(rng.integers(1, dias + 1))
                fecha = f"{mes}-{dia:02d}"
                ticket = f"T{cli}{im:02d}{nt}"
                items = list(rng.choice(len(CATALOGO), size=int(rng.integers(1, 4)), replace=False))
                if cli < 1010 and 0 not in items:
                    items.append(0)                 # los regulares: arroz todos los meses
                if cli == 1020 and mes == "2026-02" and 5 not in items:
                    items.append(5)                 # el que descubre electro
                for i in items:
                    sku, prod, cat, sub, marca, mp = CATALOGO[i]
                    if sku == "700" and cli == 1015 and im > 8:
                        continue                    # 1015 deja la rotisería en octubre de 2025
                    if sku == "800" and cli == 1020 and mes != "2026-02":
                        continue                    # 1020 descubre electro en febrero de 2026
                    if sku == "800" and cli != 1020 and rng.random() < 0.7:
                        continue
                    venta = int(rng.integers(50, 3000)) * (5 if cli < 1005 or cli == 1020 else 1)
                    if rng.random() < 0.03:
                        venta = -venta // 3         # devolución
                    por_mes[mes].append({"cliente": cli, "fecha": fecha, "ticket": ticket, "sku": sku, "producto": prod,
                                         "categoria": cat, "subcategoria": sub, "marca": marca, "mp": mp,
                                         "venta": float(venta), "unidades": float(rng.integers(1, 9)) / 2})
                if rng.random() < 0.3:              # una línea sin código de artículo
                    por_mes[mes].append({"cliente": cli, "fecha": fecha, "ticket": ticket, "sku": "", "producto": "",
                                         "categoria": "CARNICERIA", "subcategoria": "VACUNO", "marca": "", "mp": "",
                                         "venta": float(rng.integers(100, 900)), "unidades": 1.0})
    return por_mes


def cargas_de_prueba(por_mes):
    """id → (archivo, meses, estado, líneas). Trampas: la 1 es 2025 con otros números (vieja, sigue «lista» y
    con detalle), la 3 trae febrero incompleto (lo pisa la 4), la 4 escribe «Almacén» con tilde y pasa el
    pollo a rotisería, la 5 se cortó («cargando»)."""
    def con(meses, f=lambda ln: ln):
        return [f(dict(ln)) for m in meses for ln in por_mes[m]]

    def doble(ln):
        ln["venta"] *= 2
        return ln

    def nueva(ln):
        if ln["categoria"] == "ALMACEN":
            ln["categoria"] = "Almacén"
        if ln["sku"] == "556":
            ln["categoria"], ln["subcategoria"] = "ROTISERIA", "POLLO ASADO"
        return ln
    feb_incompleto = [ln for i, ln in enumerate(por_mes["2026-02"]) if i % 3]
    return {
        1: ("2025 v1", MESES[:12], "lista", con(MESES[:12], doble)),
        2: ("2025 v2", MESES[:12], "lista", con(MESES[:12])),
        3: ("ene-feb 2026", ["2026-01", "2026-02"], "lista", con(["2026-01"]) + [dict(x) for x in feb_incompleto]),
        4: ("feb-mar 2026", ["2026-02", "2026-03"], "lista", con(["2026-02", "2026-03"], nueva)),
        5: ("mar 2026 cortada", ["2026-03"], "cargando", con(["2026-03"], doble)),
    }


def cliente_mes(cargas) -> dict[str, dict[int, tuple[int, int]]]:
    """vip_cliente_mes como lo deja la plataforma: cada mes, lo de la última carga que lo subió (aunque se haya
    cortado: ya pisó las filas). mes → cliente → (venta, compras)."""
    salida: dict[str, dict[int, tuple[int, int]]] = {}
    for cid in sorted(cargas):
        _a, meses, _e, lineas = cargas[cid]
        por: dict[str, dict[int, list]] = {}
        for ln in lineas:
            x = por.setdefault(ln["fecha"][:7], {}).setdefault(ln["cliente"], [0.0, set()])
            x[0] += ln["venta"]
            x[1].add((ln["ticket"], ln["fecha"]))
        for m in meses:
            salida[m] = {c: (round(v), len(t)) for c, (v, t) in por.get(m, {}).items()}
    return salida


def mes_abs(t: str) -> int:
    return int(t[:4]) * 12 + int(t[5:7]) - 1


def sucursal_inventada(cli: int, mes: str) -> str | None:
    """La sucursal donde más compró cada cliente en el mes (inventada, para el perfil de la etapa 3). Trampas: la
    misma escrita distinto según el año («ATLANTICO» y «Atlántico»), clientes sin sucursal y uno que un mes compra
    en otra."""
    if cli % 5 == 2:
        return None
    if cli % 3 == 0:
        return "Carrasco" if mes[5:] != "06" else "Punta Carretas"
    if cli % 3 == 1:
        return "ATLANTICO" if mes < "2026-01" else "Atlántico"
    return "Punta Carretas"


def ecommerce_inventado(cli: int, venta: int) -> int:
    """La venta online de cada cliente en el mes (inventada): uno de cada cuatro compra casi todo online, otro,
    exactamente la mitad (no pasa la mitad: es de Salón) y el resto, un poco."""
    if cli % 4 == 0:
        return int(venta * 0.8)
    if cli == 1001:
        return venta // 2 if venta % 2 == 0 else (venta - 1) // 2
    return int(venta * 0.1)


class FuenteEnMemoria:
    """Lo que el trabajo lee de la base, en memoria: vip_cargas, vip_detalle, vip_cliente_mes y vip_mes_dimension. Con
    `con_margen`, esas cargas traen la columna «margen» en producto_mes (etapa 5); `dias` pone la venta por día y por
    día y canal de cada mes (de la última carga que lo trae); `costos`: (mes absoluto, carga) → gzip de costos;
    `perfiles`: mes absoluto → el perfil guardado de ese mes."""

    def __init__(self, cargas: dict, por_parte: int = 40, sin_dato_mp: tuple[int, ...] = (), con_margen: tuple[int, ...] = (),
                 dias: bool = False, sin_costo: frozenset = frozenset()):
        self.cargas = cargas
        self.detalle: dict[int, tuple[int, str, int, int, bytes]] = {}
        self.costos_guardados: dict[tuple[int, int], bytes] = {}
        self.perfiles_guardados: dict[int, bytes] = {}
        n = 0
        for cid, (_a, _m, _e, lineas) in cargas.items():
            de_la_carga = (tablas_con_margen(lineas, sin_costo) if cid in con_margen else
                           tablas(lineas, sin_dato_mp=cid in sin_dato_mp))
            for nombre, filas in de_la_carga.items():
                for parte, f, datos in partes(filas, por_parte):
                    n += 1
                    self.detalle[n] = (cid, nombre, parte, f, datos)
        self.cm = cliente_mes(cargas)
        self.dim: dict[str, dict[str, int]] = {}
        for cid in sorted(cargas):
            _a, meses, _e, lineas = cargas[cid]
            por: dict[str, dict[str, float]] = {}
            for ln in lineas:
                cat = (ln["categoria"].strip() or "Sin categoría").replace("=", "-")
                d = por.setdefault(ln["fecha"][:7], {})
                d[cat] = d.get(cat, 0.0) + ln["venta"]
            for m in meses:
                self.dim[m] = {c: round(v) for c, v in por.get(m, {}).items()}
        # La etapa 5: la venta por día y por día y canal, la del mes por canal y el margen del mes, de cada mes según la
        # última carga que lo trae.
        self.dias_l: list[tuple] = []
        self.canal_l: list[tuple] = []
        self.canal_mes: dict[int, dict[str, tuple]] = {}
        self.margen_mes: dict[int, tuple[int, int]] = {}
        dueno: dict[str, int] = {}
        for cid in sorted(cargas):
            for m in cargas[cid][1]:
                dueno[m] = cid
        for m, cid in sorted(dueno.items()):
            lineas = [ln for ln in cargas[cid][3] if ln["fecha"][:7] == m]
            if dias:
                d, c = dias_de(lineas)
                self.dias_l += d
                self.canal_l += c
            por_c: dict[str, list] = {}
            for ln in lineas:
                x = por_c.setdefault(canal_de_linea(ln), [0.0, 0.0, set(), set()])
                x[0] += ln["venta"]
                x[1] += margen_de_linea(ln)
                x[2].add((ln["cliente"], ln["ticket"]))
                x[3].add(ln["cliente"])
            self.canal_mes[mes_abs(m)] = {c: (round(v), round(mg), len(t), len(cl)) for c, (v, mg, t, cl) in por_c.items()}
            self.margen_mes[mes_abs(m)] = (round(sum(ln["venta"] for ln in lineas)),
                                           round(sum(margen_de_linea(ln) for ln in lineas)))

    # Lo que usa el plan.
    def filas_cargas(self):
        return [(cid, list(m), e) for cid, (_a, m, e, _l) in self.cargas.items()]

    def indice(self) -> dict[tuple[int, str], tuple[int, int]]:
        salida: dict[tuple[int, str], list[int]] = {}
        for i, (cid, nombre, _p, _f, _d) in self.detalle.items():
            x = salida.setdefault((cid, nombre), [0, 0])
            x[0] += 1
            x[1] = max(x[1], i)
        return {k: (v[0], v[1]) for k, v in salida.items()}

    # Lo que usa el cálculo.
    async def partes(self, carga: int, nombre: str):
        return sorted(((i, p, f) for i, (c, n, p, f, _d) in self.detalle.items() if c == carga and n == nombre),
                      key=lambda x: x[1])

    async def datos(self, id_parte: int):
        if id_parte in getattr(self, "borradas", ()):   # otra carga la tapó mientras se leía
            return None
        x = self.detalle.get(id_parte)
        return None if x is None else x[4]

    async def cliente_mes(self, mes: date):
        texto = f"{mes.year:04d}-{mes.month:02d}"
        filas = self.cm.get(texto, {})
        ids = sorted(filas)
        if getattr(self, "sin_canal", False):
            ecom = [0 for i in ids]
        else:
            ecom = [ecommerce_inventado(i, filas[i][0]) for i in ids]
        return (ids, [filas[i][0] for i in ids], [filas[i][1] for i in ids], ecom,
                [sucursal_inventada(i, texto) for i in ids])

    async def clientes_de_antes(self, mes: date):
        """Los clientes con alguna fila de antes de `mes` (lo que la corrida no lee): solo sus números."""
        texto = f"{mes.year:04d}-{mes.month:02d}"
        return sorted({c for m, filas in self.cm.items() if m < texto for c in filas})

    async def totales_por_mes(self, excluidos=()):
        return {mes_abs(m): sum(v for c, (v, _t) in f.items() if c not in excluidos) for m, f in self.cm.items()}

    async def dimension_categoria(self, meses):
        return {a: dict(self.dim.get(f"{a // 12:04d}-{a % 12 + 1:02d}", {})) for a in meses}

    async def primer_mes(self):
        return min(mes_abs(m) for m in self.cm) if self.cm else None

    # La etapa 5.
    async def dias(self, desde: date, hasta: date):
        return [x for x in self.dias_l if desde <= x[0] < hasta]

    async def dias_canal(self, desde: date, hasta: date):
        return [x for x in self.canal_l if desde <= x[0] < hasta]

    async def canal_por_mes(self, meses):
        return {a: dict(self.canal_mes.get(a, {})) for a in meses if a in self.canal_mes}

    async def margen_por_mes(self, meses):
        return {a: self.margen_mes[a] for a in meses if a in self.margen_mes}

    async def perfiles(self, meses):
        return {a: self.perfiles_guardados[a] for a in meses if a in self.perfiles_guardados}

    async def costos(self, mes: int, carga: int):
        return self.costos_guardados.get((mes, carga))

    async def marca_propia(self):
        """El catálogo de marca propia (etapa 6, #16): sku → si es de marca propia; vacío si no hay `catalogo_mp`."""
        return dict(getattr(self, "catalogo_mp", {}))

    async def personas(self):
        """(ids, sexo, año) de vip_cliente_persona (etapa 6), inventados; vacío si no `con_personas`."""
        if not getattr(self, "con_personas", False):
            return [], [], []
        ids = sorted({c for f in self.cm.values() for c in f} | {999_999})   # uno que no es VIP: no molesta
        datos = [persona_inventada(c) for c in ids]
        filas = [(c, s or 0, a or 0) for c, (s, a) in zip(ids, datos) if s or a]
        return [f[0] for f in filas], [f[1] for f in filas], [f[2] for f in filas]


# ---------------------------------------------------------------------------
# La etapa 5: margen por línea, días por canal, costos por artículo y billetera (todo INVENTADO)
# ---------------------------------------------------------------------------

# La tasa de margen de cada categoría (inventada) y un ruido fijo por sku: así el margen de cada línea es venta × tasa
# ± algo, siempre el mismo para la misma línea.
TASA_MARGEN = {"ALMACEN": 0.22, "Almacén": 0.22, "CARNICERIA": 0.18, "ROTISERIA": 0.30, "ELECTRO": 0.12,
               "BEBIDAS": 0.25, "LIMPIEZA; HOGAR": 0.27}
CANALES_DIA = ("Tienda Inglesa", "E-commerce", "Smart", "Sin clasificar")


def margen_de_linea(ln: dict) -> float:
    """El margen inventado de una línea: venta × la tasa de su categoría ± un ruido fijo por sku y mes."""
    tasa = TASA_MARGEN.get(ln["categoria"], 0.2)
    ruido = ((sum(map(ord, ln["sku"] or "x")) * 7 + int(ln["fecha"][5:7]) * 3) % 9 - 4) / 100
    return round(ln["venta"] * (tasa + ruido))


def canal_de_linea(ln: dict) -> str:
    """El canal inventado de una línea: por cliente (uno de cada cuatro compra online; el 1003, en Smart)."""
    if ln["cliente"] == 1003:
        return "Smart"
    return "E-commerce" if ln["cliente"] % 4 == 0 else "Tienda Inglesa"


def tablas_con_margen(lineas: list[dict], sin_costo: frozenset = frozenset()) -> dict[str, list[str]]:
    """Las tablas de `tablas` con la columna «margen» al final de producto_mes (como la arma el navegador desde la
    etapa 5). `sin_costo`: (sku, mes) que vinieron con alguna línea sin costo: su margen va en 0 y, al final, la columna
    «margen_sabe» en 0 (como cuando el navegador saca el margen del costo de la línea)."""
    out = tablas(lineas)
    margen: dict[str, float] = {}
    for ln in lineas:
        sku = ln["sku"].strip()
        if sku:
            clave = f"{sku}|{ln['fecha'][:7]}"
            margen[clave] = margen.get(clave, 0.0) + margen_de_linea(ln)
    filas = [out["producto_mes"][0] + (";margen;margen_sabe" if sin_costo else ";margen")]
    for f in out["producto_mes"][1:]:
        sku, mes = f.split(";")[0], f.split(";")[1]
        sku = sku[1:-1].replace('""', '"') if sku.startswith('"') else sku
        if sin_costo:
            no = (sku, mes) in sin_costo
            filas.append(f"{f};{0 if no else round(margen[f'{sku}|{mes}'])};{0 if no else 1}")
        else:
            filas.append(f"{f};{round(margen[f'{sku}|{mes}'])}")
    out["producto_mes"] = filas
    return out


def dias_de(lineas: list[dict]) -> tuple[list[tuple], list[tuple]]:
    """vip_dia y vip_dia_canal de unas líneas: (fecha, venta, margen, compras, clientes) y (fecha, canal, venta,
    margen, compras)."""
    por_dia: dict[str, list] = {}
    por_canal: dict[tuple[str, str], list] = {}
    for ln in lineas:
        x = por_dia.setdefault(ln["fecha"], [0.0, 0.0, set(), set()])
        x[0] += ln["venta"]
        x[1] += margen_de_linea(ln)
        x[2].add((ln["cliente"], ln["ticket"]))
        x[3].add(ln["cliente"])
        c = por_canal.setdefault((ln["fecha"], canal_de_linea(ln)), [0.0, 0.0, set()])
        c[0] += ln["venta"]
        c[1] += margen_de_linea(ln)
        c[2].add((ln["cliente"], ln["ticket"]))
    dias = [(date.fromisoformat(f), round(v), round(m), len(t), len(cl)) for f, (v, m, t, cl) in sorted(por_dia.items())]
    canal = [(date.fromisoformat(f), c, round(v), round(m), len(t)) for (f, c), (v, m, t) in sorted(por_canal.items())]
    return dias, canal


def costos_de(lineas: list[dict]) -> dict[str, dict[str, float]]:
    """El costo unitario inventado de cada sku en cada mes: (venta − margen) ÷ unidades de sus líneas."""
    acum: dict[tuple[str, str], list[float]] = {}
    for ln in lineas:
        if not ln["sku"]:
            continue
        x = acum.setdefault((ln["fecha"][:7], ln["sku"]), [0.0, 0.0])
        x[0] += ln["venta"] - margen_de_linea(ln)
        x[1] += ln["unidades"]
    salida: dict[str, dict[str, float]] = {}
    for (mes, sku), (costo, unidades) in acum.items():
        if unidades > 0 and costo > 0:
            salida.setdefault(mes, {})[sku] = round(costo / unidades, 4)
    return salida


def billetera_cliente(clientes, gasto_vip: dict[int, float]) -> list[list]:
    """[id_cliente, gasto_mensual] inventado: el gasto VIP mensual × un factor fijo por cliente (de 1,2 a 3)."""
    return [[c, round(gasto_vip.get(c, 1000) * (1.2 + (c % 10) / 5.5))] for c in clientes]


BILLETERA_SEGMENTO = [["todos", "Todos", 150_000, 30], ["quintil", "Q5", 400_000, 6], ["canal", "Ecommerce", 120_000, 8]]


def persona_inventada(cli: int) -> tuple[int | None, int | None]:
    """(sexo 1 F, 2 M, 3 Otro o None; año de nacimiento o None), inventados. Trampas: 1003 sin nada, 1004 sin sexo,
    1007 sin año, 1008 nació en 2015 (una fecha rara: menos de 16 años), 1011 nació en 1990 (34 en 2024, 35 en 2025:
    cambia de «25 a 34» a «35 a 44») y 1012 en 1950 (75 en 2025: «75 o más»)."""
    especiales = {1003: (None, None), 1004: (None, 1980), 1007: (2, None), 1008: (1, 2015), 1011: (1, 1990),
                  1012: (2, 1950)}
    if cli in especiales:
        return especiales[cli]
    sexo = (1, 2, 1, 3, 2)[cli % 5]
    return sexo, 1945 + (cli * 7) % 60


# ---------------------------------------------------------------------------
# Etapa 6, la pantalla (22/12/2026): las respuestas de cada ruta, INVENTADAS, para las capturas de la pantalla
# (Selección, Loyalty, el peso en la tienda, «Otros datos», la composición de un grupo y Salesforce). Tienen la forma de
# lo que devuelven las rutas de clientes_vip_etapa6.py; los números son redondos y no salen de ningún dato.
# ---------------------------------------------------------------------------

def _reparto_inventado(valores: list[tuple[str, int]]) -> dict:
    """Un reparto de la composición (el último valor es el «sin dato»), en porcentajes sobre todos."""
    total = sum(n for _v, n in valores)
    con = total - valores[-1][1]
    return {"con_dato": con, "de": total,
            "sin_dato": {"etiqueta": "Sin dato", "pct": round(100 * valores[-1][1] / total, 1)},
            "valores": [{"valor": v, "pct": round(100 * n / total, 1), "pct_de_los_con_dato": round(100 * n / con, 1)}
                        for v, n in valores[:-1]],
            "base": "pct: sobre todos los del grupo"}


def respuestas_etapa6_inventadas() -> dict[str, dict]:
    """{nombre: respuesta}. Con y sin datos: «seleccion» y «seleccion_aca_va», «loyalty» y «loyalty_aca_va»,
    «salesforce» y «salesforce_sin_conexion», «peso», «estado», «marca_propia», «composicion» y «otras_cargas»."""
    tri = [f"{a}-T{q}" for a in (2024, 2025, 2026) for q in (1, 2, 3, 4)][:11]
    seleccion = {
        "estado": {"estado": "lista", "error": None, "segundos": 42, "pico_mb": 310, "terminado": "2026-12-22T15:10:00+00:00"},
        "regla_cargada": {"desde": "2024-01", "hasta": "2024-12", "criterio": "top", "n": 2000, "meses_min": 6,
                          "cargada": "2026-12-20T13:00:00+00:00"},
        "desactualizado": False,
        "calidad": {"vip": 2000, "vip_en_el_archivo": 1960, "pct": 98.0, "clientes_en_el_resumen": 48_000,
                    "clientes_total": 310_000, "tope": 50_000, "trimestres": tri, "completos": [True] * len(tri),
                    "aviso": "40 de los 2.000 VIP no están en el resumen del archivo: cuentan con venta 0."},
        "regla": {"origen": "cargada",
                  "texto": "Los 2.000 que más compraron de enero a diciembre 2024, con compra en 6 meses o más.",
                  "ventana": "2024-T1 a 2024-T4", "coincidencia": 0.91, "elegidos": 2000, "vip_que_elige_pct": 91.0,
                  "elegidos_que_son_vip_pct": 91.0},
        "hoy": {"ventana_entonces": "2024-T1 a 2024-T4", "ventana_hoy": "2025-T4 a 2026-T3",
                "seguirian": {"clientes": 1620, "venta_hoy": 610_000_000, "venta_entonces": 700_000_000},
                "saldrian": {"clientes": 380, "venta_hoy": 60_000_000, "venta_entonces": 150_000_000},
                "entrarian": {"clientes": 380, "venta_hoy": 140_000_000, "venta_entonces": 55_000_000},
                "umbral_entonces": 180_000, "umbral_hoy": 195_000, "aviso_tope": None,
                "regla": "Aplicar la misma regla a la última ventana completa: no es una estimación."},
        "caida": {"es_estimacion": True, "regla": "Estimación. La caída se reparte en tres partes que suman exacto.",
                  "supuesto": "Supuesto: a los VIP les pasa lo mismo que a los elegidos con la misma regla antes.",
                  "ventanas": {"S": "2024-T1 a 2024-T4", "L": "2025-T4 a 2026-T3", "P": "2022-T2 a 2023-T1"},
                  "horizonte_trimestres": 7, "V_S": 850_000_000, "V_L": 670_000_000, "D": 180_000_000, "g": 0.97,
                  "dejaron": 95, "siguen_menos": 810,
                  "A": {"valor": -20_000_000}, "B": {"valor": 120_000_000, "rango": [100_000_000, 140_000_000]},
                  "C": {"valor": 80_000_000, "rango": [60_000_000, 100_000_000]}, "p": 0.85, "p_rango": [0.83, 0.88]},
    }
    seleccion_aca_va = {"estado": {"estado": "ninguno"}, "regla_cargada": None,
                        "aca_va": ("Acá va: falta la venta por mes de todos los clientes (no solo los VIP); lo pasa "
                                   "Inteligencia comercial.")}
    meses = [f"2026-{m:02d}" for m in range(1, 12)]
    loyalty = {
        "estado": {"estado": "lista", "error": None}, "desactualizado": False, "T": "2026-11",
        "meses": [{"mes": m, "puntos_ganados": 4_000_000 + 50_000 * i, "puntos_canjeados": 1_200_000 + 20_000 * i,
                   "canjes": 900 + 10 * i, "socios_con_canje": 700 + 5 * i, "vip_activos": 1800,
                   "pct_activos_que_canjearon": round(100 * (700 + 5 * i) / 1800, 1)} for i, m in enumerate(meses)],
        "cobertura": {"socios_vip": 1700, "vip": 2000, "pct": 85.0, "desde": "2026-01", "hasta": "2026-11", "meses": 11,
                      "faltan": []},
        "canje_y_permanencia": {
            "mes": "2026-11", "base": "2025-12 a 2026-05", "despues": "2026-09 a 2026-11", "clientes": 1900,
            "canjearon": 760, "es_estimacion": True,
            "regla": "Asociación, no efecto: los que canjean pueden ser los que igual iban a seguir.",
            # Q1 con pocos que canjearon: solo cuántos son (la regla de «menos de 10»), y por eso no hay total.
            "por_quintil": [{"quintil": q, "canjearon": 150, "no_canjearon": 230, "siguieron_canje_pct": 94.0 - q,
                             "siguieron_sin_canje_pct": 88.0 - 2 * q, "diferencia_puntos": 6.0 + q,
                             "rango_puntos": [1.0 + q, 11.0 + q]} for q in (5, 4, 3, 2)]
                           + [{"quintil": 1, "canjearon": 6, "no_canjearon": 370,
                               "pocos": "Menos de 10 de un lado: solo cuántos son."}],
            "ponderada": None,
            "sin_ponderada": "En algún quintil hay menos de 10 de un lado: no hay total (cada quintil va por separado).",
        },
    }
    loyalty_aca_va = {"estado": {"estado": "ninguno"},
                      "aca_va": "Acá va: faltan los puntos y los canjes de Loyalty por cliente y mes; lo pasa Fidelidad."}
    salesforce = {
        "configurada": True, "clave_de_cedulas": True, "corriendo": False, "automatica": False,
        "ultima": {"estado": "lista", "error": None, "terminado": "2026-12-22T14:30:00+00:00"},
        "cruce": {"fecha": "2026-12-22T14:30:00+00:00", "parcial": False, "socios_vip_en_salesforce": 1500,
                  "contactos_leidos": 1500, "cruzan": 1380,
                  "por_campo": {"documento": 1300, "contact_key": 60, "external_id": 20},
                  "ambiguos": 4, "sin_documento": 70, "documento_invalido": 12, "nuestros_vip": 2000,
                  "nuestros_con_la_marca": 1380, "nuestros_sin_cedula": 300, "nuestros_con_cedula_sin_cruce": 320,
                  "regla_marca": "Solo se leen los socios con la marca VIP: si alguien no cruza, no se sabe por qué.",
                  "anios_completados": 1, "meses_de_tickets": ["2026-10", "2026-11"],
                  "regla_tickets": "La parte de la venta VIP que está en los tickets de Loyalty, como rango (con o sin IVA).",
                  "tickets": [{"mes": "2026-10", "tickets": 5200, "total": 41_000_000, "puntos": 410_000, "clientes": 1100,
                               "venta_vip_de_esos_clientes": 52_000_000,
                               "pct_de_la_venta_vip": {"es_estimacion": True, "rango": [61.0, 74.5], "regla": "÷ 1,22 a ÷ 1,00"}},
                              {"mes": "2026-11", "clientes": 8, "aviso": "Menos de 10 clientes en el mes: solo cuántos son."}],
                  "muestra_de_lineas": {"tickets_de_la_muestra": 200, "lineas": 1800, "con_articulo": 1700,
                                        "en_el_catalogo": 1500}},
    }
    salesforce_sin_conexion = {
        "configurada": False, "clave_de_cedulas": False, "corriendo": False, "automatica": False, "ultima": None,
        "cruce": None,
        "aca_va": "Acá va: falta conectar Salesforce (Marketing Cloud), solo para leer; lo conecta Ivan.",
    }
    peso_meses = []
    todos_los_meses = [f"2025-{x:02d}" for x in range(1, 13)] + [f"2026-{x:02d}" for x in range(1, 12)]
    for i, m in enumerate(todos_los_meses):
        pct = round(9.0 + 0.05 * i, 2)
        con_anio = i >= 12
        peso_meses.append({
            "mes": m, "venta_vip": 60_000_000 + 500_000 * i, "venta_tienda": 600_000_000 + 2_000_000 * i, "con_iva": True,
            "pct": pct, "rango": [round(pct - 0.9, 2), round(pct + 0.9, 2)],
            "variacion_puntos": {"valor": 0.6, "rango": [-0.4, 1.6]} if con_anio else None,
            "tienda_var_pct": 4.0 if con_anio else None, "vip_var_pct": 10.9 if con_anio else None,
            "frase": ("Contra el mismo mes del año anterior, la tienda creció 4,0% y los VIP crecieron 10,9%: +6,9 puntos "
                      "es lo propio del grupo.") if con_anio else None,
            "aviso": None})
    categorias = ["Almacén", "Frescos", "Bebidas", "Limpieza"]
    peso = {"meses": peso_meses, "mes": "2026-11", "con_iva": True, "es_estimacion": True,
            "regla": "El peso es la venta VIP sobre la de la tienda. La tienda vino con IVA: va como rango.",
            "aviso": None, "sin_vip": [],
            "detalle": {"categoria": {"filas": [{"valor": n, "vip": 9_000_000 - 1_000_000 * k, "tienda": 90_000_000,
                                                 "pct": 10.0 - k, "rango": [9.2 - k, 11.0 - k]}
                                                for k, n in enumerate(categorias)],
                                      "no_cruzan": {"vip": [{"valor": "Sin categoría", "venta": 400_000,
                                                             "pct_de_la_venta_vip": 0.6}], "tienda": []}},
                        "sucursal": None}}
    falta_cedula = "Acá va: falta la cédula de cada cliente VIP; lo pasa Fidelidad."
    falta_regla = "Acá va: falta la regla con que se eligió a los VIP; lo pasa Fidelidad."
    falta_loyalty = "Acá va: faltan los puntos y los canjes de Loyalty por cliente y mes; lo pasa Fidelidad."
    piezas = [
        {"clave": "persona", "nombre": "Sexo y edad", "estado": "cargado", "quien": "Fidelidad", "tarjeta": "#14",
         "columnas": [], "aca_va": None, "cobertura": {"con_sexo": 1800, "con_anio": 1700, "de": 2000},
         "ultima": {"id": 3, "fecha": "2026-12-22T13:05:00+00:00", "filas": 1900, "archivo": "sexo_y_edad.xlsx",
                    "resultado": {}}},
        {"clave": "documentos", "nombre": "Cédulas", "estado": "falta", "quien": "Fidelidad", "tarjeta": "#16",
         "columnas": [], "aca_va": falta_cedula, "ultima": None, "cobertura": {"con_cedula": 0, "de": 2000}},
        {"clave": "tienda", "nombre": "Venta de la tienda", "estado": "cargado", "quien": "Inteligencia comercial",
         "tarjeta": "#15", "columnas": [], "aca_va": None,
         "cobertura": {"meses": 23, "desde": "2025-01", "hasta": "2026-11", "con_iva": True},
         "ultima": {"id": 4, "fecha": "2026-12-22T13:20:00+00:00", "filas": 900, "archivo": "venta_tienda.csv",
                    "resultado": {}}},
        {"clave": "todos", "nombre": "Venta de todos los clientes", "estado": "calculando",
         "quien": "Inteligencia comercial", "tarjeta": "#15", "columnas": [], "aca_va": None,
         "ultima": {"id": 5, "fecha": "2026-12-22T14:00:00+00:00", "filas": 48_000, "archivo": "todos.zip",
                    "resultado": {}, "cobertura": {"trimestres": 11, "clientes_en_el_resumen": 48_000,
                                                   "clientes_total": 310_000}}},
        {"clave": "regla", "nombre": "Regla de selección", "estado": "parcial", "quien": "Fidelidad", "tarjeta": "#15",
         "columnas": [], "aca_va": falta_regla, "ultima": None},
        {"clave": "loyalty", "nombre": "Loyalty", "estado": "falta", "quien": "Fidelidad", "tarjeta": "#16",
         "columnas": [], "aca_va": falta_loyalty, "ultima": None},
        {"clave": "marca_propia", "nombre": "Catálogo de marca propia", "estado": "cargado", "quien": "Comercial",
         "tarjeta": "#16", "columnas": [], "aca_va": None, "cobertura": {"articulos": 3200},
         "ultima": {"id": 6, "fecha": "2026-12-21T18:00:00+00:00", "filas": 3200, "archivo": "catalogo.xlsx",
                    "resultado": {}}},
        {"clave": "salesforce", "nombre": "Conexión a Salesforce", "estado": "falta", "quien": "Ivan", "tarjeta": "#16",
         "columnas": [], "configurada": False, "ultima": None, "aca_va": salesforce_sin_conexion["aca_va"]},
    ]
    estado = {"piezas": piezas, "faltan": [p["clave"] for p in piezas if p["estado"] == "falta"]}
    marca_propia = {"articulos": 3200, "de_marca_propia": 800,
                    "regla": "La marca propia de cada artículo sale de la carga más nueva.",
                    "cobertura": {"mes": "2026-11", "antes_pct": 82.0, "despues_pct": 97.5, "articulos_del_catalogo": 3200,
                                  "completados": 450}}
    composicion = {
        "grupo": "Bajaron la frecuencia", "clave": "frecuencia", "mes": "2026-11", "clientes_del_grupo": 400,
        "en_el_perfil": 400, "sobre": "Sobre 400 de 400 clientes del grupo (los que están en el perfil de noviembre 2026)",
        "composicion": {
            "sexo": _reparto_inventado([("Femenino", 210), ("Masculino", 150), ("Otro", 4), ("Sin dato", 36)]),
            "edad": _reparto_inventado([("18 a 24", 10), ("25 a 34", 40), ("35 a 44", 90), ("45 a 54", 100),
                                        ("55 a 64", 80), ("65 a 74", 40), ("75 o más", 10), ("Sin dato", 30)]),
            "quintil": _reparto_inventado([("Q5", 90), ("Q4", 85), ("Q3", 80), ("Q2", 75), ("Q1", 70),
                                           ("Sin compras en 12 meses", 0)]),
            "canal": _reparto_inventado([("Salón", 300), ("Ecommerce", 80), ("Sin dato", 20)]),
            "tipo": _reparto_inventado([("Frescos", 120), ("Almacén y limpieza", 160), ("Mixto", 110), ("Sin dato", 10)]),
        }}
    otras_cargas = {"cargas": [{"id": 6, "tipo": "marca_propia", "archivo": "catalogo.xlsx", "filas": 3200,
                                "filas_archivo": 3210, "estado": "lista", "creada": "2026-12-21T17:58:00+00:00",
                                "terminada": "2026-12-21T18:00:00+00:00", "contadores": {}, "resultado": {},
                                "opciones": {}}],
                    "tipos": {}}
    return {"seleccion": seleccion, "seleccion_aca_va": seleccion_aca_va, "loyalty": loyalty,
            "loyalty_aca_va": loyalty_aca_va, "salesforce": salesforce, "salesforce_sin_conexion": salesforce_sin_conexion,
            "peso": peso, "estado": estado, "marca_propia": marca_propia, "composicion": composicion,
            "otras_cargas": otras_cargas}
