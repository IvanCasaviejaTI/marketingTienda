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
