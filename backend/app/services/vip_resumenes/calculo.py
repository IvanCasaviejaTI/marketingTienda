"""Las cuentas de la etapa 2 de Clientes VIP: del detalle (vip_detalle) a los informes de cada mes, los cortes
para bajar a artículo, el catálogo y el diccionario. Lo corre solo el trabajo aparte (numpy).

Va en fases que sueltan su memoria antes de la siguiente, con tipos chicos y de a una parte por vez:
0. vip_cliente_mes: la venta y las compras de cada cliente en cada mes (la de las tarjetas de la etapa 1), su
   venta online y su sucursal (para el perfil de la etapa 3) y el estado de cada cliente en cada mes a rearmar, con
   la `perfil()` de la etapa 1.
1. cliente_mes_categoria: venta, compras y clientes por mes y categoría (la cascada y el LMDI), el tipo de
   cliente, los meses en que cada cliente compró cada categoría (en bits), las dejadas y las descubiertas. Y, con
   las filas todavía en memoria, lo de la etapa 3 (el filtro general, ver perfil.py): el perfil de cada cliente en
   cada mes (sucursal principal, canal principal, estado, quintil de gasto y tipo) y el cubo del mes (las mismas
   cuentas por celdas de canal × estado × quintil × tipo y por sucursal). Van a un archivo temporal hasta guardar.
2. cliente_subcategoria: los meses en que cada cliente compró cada subcategoría, en bits y en bloques de 64
   subcategorías: clientes por subcategoría, la alerta temprana y las dejadas por subcategoría. De las cargas
   de un solo mes, también la venta de cada cliente (la subcategoría «exacta»).
3. productos y producto_mes: el catálogo de cada carga y la venta de cada artículo en cada mes (matrices
   artículo × mes): subcategorías «estimadas», los 15 y 15, nuevos y dejados, la alerta por artículo y los cortes.
   Desde la etapa 5, también el margen de cada artículo (la columna «margen» del archivo o, si no viene, el costo por
   artículo que se carga aparte) para el bloque «margen:AAAA-MM».
5. La etapa 5 (etapa5.py), con los arreglos grandes ya soltados y lo justo guardado en el archivo temporal: los
   parecidos, lo que compran de menos, el techo y la próxima mejor oferta de cada cliente del último mes
   (vip_cliente_oportunidad, con ids, en su propia tabla) y su bloque agregado («oportunidades:AAAA-MM»). Los estados
   mes a mes («estados:AAAA-MM») salen después de la fase 1 y los días («dias:AAAA-MM»), de vip_dia y vip_dia_canal.

Las reglas comunes (qué carga manda, «mismos clientes», venta por día, redondeo y cierre) están en el diseño
y, resumidas, en el docstring de app/services/vip_resumenes/__init__.py. Todo es agregado: no sale ningún id
de cliente, salvo en el perfil de cada mes de la etapa 3, que va en su propia tabla (vip_cliente_perfil).

Etapa 6 (22/12/2026, tarjeta #14): el perfil de cada mes suma el sexo y el tramo de edad de cada cliente (el tramo,
con la edad que cumple en el año de ese mes) y el cubo una tajada por persona (sexo × tramo), con los datos de
vip_cliente_persona (`fuente.personas()`). Y (tarjeta #16) la marca propia que una carga trae «Sin dato» se completa
con el catálogo de marca propia (vip_articulo_marca, `fuente.marca_propia()`); la calidad dice qué parte de la venta VIP
por artículo tiene el dato, antes y después del catálogo.
"""
from __future__ import annotations

import calendar
import gc
import gzip
import json
import os
import tempfile
import time
from array import array
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from app.services import clientes_vip_persona as persona_vip
from app.services.clientes_vip_reglas import MESES_ES, clave, clave_de_nombre, lmdi, perfil
from app.services.vip_resumenes import dias as dias_
from app.services.vip_resumenes import etapa5 as e5
from app.services.vip_resumenes import lector, reglas
from app.services.vip_resumenes import perfil as pf_
from app.services.vip_resumenes.plan import CMC, CS, PM, PRODUCTOS, mes_txt

SIN_SUB = "SIN SUBCATEGORIA"
MP_NOMBRE = ["Marca propia", "Otras marcas", "Sin dato"]
_MP_COD = {"marca propia": 0, "otras marcas": 1}
FORMATO_CORTE = 1
# Nivel 4: un tercio del tiempo del 6 y apenas 4% más grande (medido con datos inventados de tamaño real).
NIVEL_GZIP = 4

# Por si una carga no tiene la parte 0 (la de la cabecera): la cabecera que arma hoy el navegador.
CABECERAS = {
    CMC: ["id_cliente", "mes", "categoria", "venta", "unidades", "tickets"],
    CS: ["id_cliente", "categoria", "subcategoria", "meses", "venta", "unidades"],
    PM: ["sku", "mes", "venta", "unidades", "tickets"],
    PRODUCTOS: ["sku", "producto", "categoria", "subcategoria", "marca", "marca_propia"],
}


# Textos fijos que la pantalla traduce con su código (vip_textos.py, pedido #43).
REGLA_PANEL = ("Todos los clientes VIP de los datos cargados, con 0 en los meses en que no compraron, menos las "
               "cuentas excluidas.")
AVISO_MARGEN_SIN_CLIENTE = ("El margen por artículo viene sin cliente (producto × mes): estos números son de todos los clientes "
                            "VIP, no del grupo del filtro.")


class CambiaronLosDatos(Exception):
    """Una parte que estaba en el plan ya no está (otra carga tapó la que se leía): código 98."""


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def gz(datos: bytes) -> bytes:
    return gzip.compress(datos, compresslevel=NIVEL_GZIP, mtime=0)


def _numpy_a_python(x):
    if hasattr(x, "item"):
        return x.item()
    raise TypeError(f"no se puede pasar a JSON: {type(x).__name__}")


def a_json(x) -> bytes:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
                      default=_numpy_a_python).encode("utf-8")


def dias(a: int) -> int:
    return calendar.monthrange(a // 12, a % 12 + 1)[1]


def fecha(a: int) -> date:
    return date(a // 12, a % 12 + 1, 1)


def nombre_mes(a: int) -> str:
    return f"{MESES_ES[a % 12]} {a // 12}"


def entero(x) -> int | None:
    return None if x is None else int(round(float(x)))


def pct(x: float | None, base: float | None, decimales: int = 1) -> float | None:
    if x is None or not base:
        return None
    return round(100 * float(x) / float(base), decimales)


def variacion_pct(ahora: float | None, antes: float | None) -> float | None:
    if ahora is None or antes is None or antes <= 0:
        return None
    return round(100 * (float(ahora) / float(antes) - 1), 1)


def popcount(x: np.ndarray) -> np.ndarray:
    if hasattr(np, "bitwise_count"):
        return np.bitwise_count(x)
    tabla = np.array([bin(i).count("1") for i in range(256)], np.uint8)
    return tabla[x.view(np.uint8)].reshape(*x.shape, x.itemsize).sum(-1)


def bits(desde: int, hasta: int, M: int) -> int:
    """Máscara con los meses desde..hasta (índices desde la base), recortada a 0..M-1."""
    desde, hasta = max(desde, 0), min(hasta, M - 1)
    return 0 if hasta < desde else ((1 << (hasta + 1)) - 1) ^ ((1 << desde) - 1)


def _mp(texto: str) -> int:
    return _MP_COD.get((texto or "").strip().lower(), 2)


def quizas_fallar(donde: str) -> None:
    """Para probar un corte a la mitad (como un reinicio del servidor): FALLAR_EN=<fase> mata el proceso."""
    if os.environ.get("FALLAR_EN") == donde:
        os._exit(137)


class Apartado:
    """Los blobs de la etapa 3 (el perfil y el cubo de cada mes) se arman en la fase 1 y se guardan al final: mientras
    tanto van a un archivo temporal, así no suman memoria en las fases que más usan (unos 5 MB con 10.000 clientes y
    24 meses). Se leen de vuelta al final, con los arreglos grandes ya soltados."""

    def __init__(self):
        self.f = tempfile.TemporaryFile()
        self.lugares: dict = {}

    def poner(self, clave, blob: bytes) -> None:
        pos = self.f.seek(0, 2)
        self.f.write(blob)
        self.lugares[clave] = (pos, len(blob))

    def sacar(self, clave) -> bytes:
        pos, n = self.lugares.pop(clave)
        self.f.seek(pos)
        return self.f.read(n)

    def poner_arreglo(self, clave, x: np.ndarray) -> tuple:
        """Un arreglo de numpy al archivo temporal; devuelve lo que hace falta para sacarlo (forma y tipo)."""
        self.poner(clave, np.ascontiguousarray(x).tobytes())
        return ("arreglo", clave, x.shape, x.dtype.str)

    def sacar_arreglo(self, guardado: tuple) -> np.ndarray:
        _a, clave, forma, tipo = guardado
        return np.frombuffer(self.sacar(clave), dtype=np.dtype(tipo)).reshape(forma).copy()

    def cerrar(self) -> None:
        self.f.close()


class Medidor:
    """CPU y memoria de cada fase (para el registro y la medición de la sección 11)."""

    def __init__(self, rss=None, soltar=None):
        self.rss = rss or (lambda: None)
        self.soltar = soltar or gc.collect
        self.t0, self.c0 = time.perf_counter(), time.process_time()
        self.ultimo = self.c0
        self.fases: list[dict] = []

    def fase(self, nombre: str) -> None:
        self.soltar()
        c = time.process_time()
        r = self.rss()
        self.fases.append({"fase": nombre, "cpu_s": round(c - self.ultimo, 2),
                           "rss_mb": None if r is None else round(r, 1)})
        self.ultimo = c

    def cpu(self) -> float:
        return round(time.process_time() - self.c0, 2)

    def segundos(self) -> float:
        return round(time.perf_counter() - self.t0, 2)


@dataclass
class Nombres:
    """Las categorías y subcategorías por clave, con cada nombre crudo y las cargas en que vino."""
    cat_idx: dict[str, int] = field(default_factory=dict)
    cat_clave: list[str] = field(default_factory=list)
    cat_crudos: list[dict[str, set]] = field(default_factory=list)
    sub_idx: dict[tuple[str, str], int] = field(default_factory=dict)
    sub_cat: list[int] = field(default_factory=list)
    sub_clave: list[str] = field(default_factory=list)
    sub_crudos: list[dict[str, set]] = field(default_factory=list)
    # Los nombres crudos que ya vinieron: sacar la clave (sin acentos, en mayúsculas) es lo caro.
    vistos_cat: dict[str, int] = field(default_factory=dict)
    vistos_sub: dict[tuple[str, str], tuple[int, int, str]] = field(default_factory=dict)

    def categoria(self, crudo: str, carga: int | None = None) -> int:
        i = self.vistos_cat.get(crudo)
        if i is None:
            k = clave(crudo) or "SIN CATEGORIA"
            i = self.cat_idx.get(k)
            if i is None:
                i = self.cat_idx[k] = len(self.cat_clave)
                self.cat_clave.append(k)
                self.cat_crudos.append({})
            self.vistos_cat[crudo] = i
        if carga is not None:
            self.cat_crudos[i].setdefault(crudo, set()).add(carga)
        return i

    def subcategoria(self, cat_crudo: str, sub_crudo: str, carga: int | None = None) -> int:
        x = self.vistos_sub.get((cat_crudo, sub_crudo))
        if x is None:
            c = self.categoria(cat_crudo)
            sk = clave(sub_crudo[:120]) or SIN_SUB
            par = (self.cat_clave[c], sk)
            i = self.sub_idx.get(par)
            if i is None:
                i = self.sub_idx[par] = len(self.sub_clave)
                self.sub_cat.append(c)
                self.sub_clave.append(sk)
                self.sub_crudos.append({})
            x = self.vistos_sub[(cat_crudo, sub_crudo)] = (c, i, sub_crudo.strip() or "Sin subcategoría")
        c, i, nombre = x
        if carga is not None:
            self.cat_crudos[c].setdefault(cat_crudo, set()).add(carga)
            self.sub_crudos[i].setdefault(nombre, set()).add(carga)
        return i

    @staticmethod
    def elegir(crudos: dict[str, set], elegibles: set | None) -> str:
        """El nombre de la carga más nueva entre `elegibles` (si ninguna, la más nueva de todas)."""
        if not crudos:
            return ""
        def mejor(cargas):
            return max(cargas) if cargas else -1
        con = {n: {c for c in cs if elegibles is None or c in elegibles} for n, cs in crudos.items()}
        if any(con.values()):
            return max(con, key=lambda n: (mejor(con[n]), n))
        return max(crudos, key=lambda n: (mejor(crudos[n]), n))


@dataclass
class Datos:
    """Lo que dejan las fases para armar los informes."""
    plan: dict
    B0: int
    M: int
    nombres: Nombres = field(default_factory=Nombres)
    # partes_camino_seguro: las partes que se leyeron con el módulo csv (comillas, «;» o saltos en un nombre).
    avisos_lectura: dict = field(default_factory=lambda: {"meses_raros": 0, "filas_sin_cliente": 0,
                                                          "partes_camino_seguro": 0})
    lentas: list = field(default_factory=lambda: [0])


# ---------------------------------------------------------------------------
# Leer las partes de una tabla de una carga
# ---------------------------------------------------------------------------

async def _listar(d: "Datos", fuente, carga: int, nombre: str) -> list:
    """Las partes de una tabla de una carga. Si no son las que vio el plan (otra carga terminó y tapó esta, o la
    reemplazó), cambiaron los datos: el trabajo termina con 98 y se vuelve a revisar con el plan nuevo."""
    partes = await fuente.partes(carga, nombre)
    esperado = (d.plan.get("partes") or {}).get(f"{carga}|{nombre}")
    if esperado is not None and [len(partes), max((x[0] for x in partes), default=0)] != list(esperado):
        raise CambiaronLosDatos(f"las partes de {nombre} de la carga {carga} cambiaron mientras se leía")
    return partes


async def _partes(d: "Datos", fuente, carga: int, nombre: str):
    """(parte, crudo, cabecera) de cada parte, en orden. La cabecera sale de la parte 0."""
    cab = None
    for id_parte, parte, _filas in await _listar(d, fuente, carga, nombre):
        datos = await fuente.datos(id_parte)
        if datos is None:
            raise CambiaronLosDatos(f"la parte {parte} de {nombre} de la carga {carga} ya no está")
        crudo = lector.descomprimir(datos)
        del datos
        if parte == 0:
            cab = lector.cabecera(crudo)
        yield parte, crudo, (cab or CABECERAS[nombre])


def _tabla_de_meses(d_mes: dict[bytes, int], carga: int, fuente: dict[int, int], B0: int) -> np.ndarray:
    """Código de mes (del diccionario de la tabla) → índice desde la base, o 255 si ese mes no es de esta carga
    (lo manda otra) o no es un mes."""
    t = np.full(max(len(d_mes), 1), 255, np.uint8)
    for texto, k in d_mes.items():
        if lector.es_mes(texto):
            a = lector.mes_abs(texto)
            if fuente.get(a) == carga:
                t[k] = a - B0
    return t


# ---------------------------------------------------------------------------
# 0. vip_cliente_mes y el estado de cada cliente
# ---------------------------------------------------------------------------

async def fase_cliente_mes(d: Datos, fuente, excluidos) -> dict:
    """vip_cliente_mes de los meses que se leen: venta, compras, venta online y sucursal de cada cliente y mes (la
    venta online y la sucursal, para el perfil de la etapa 3). Las sucursales van por su clave (`clave_de_nombre`:
    «Atlántico» y «ATLANTICO» son una), con códigos en orden de clave: así no dependen del orden de las filas."""
    p = d.plan
    desde, hasta = p["rangos"][CMC]
    B0, M = d.B0, d.M
    por_mes = {}
    todos = []
    crudas: dict[str, int] = {}                  # nombre como vino → código provisorio
    venta_cruda: dict[tuple[int, int], int] = {}  # (código provisorio, mes) → venta de ese mes con ese nombre
    for a in range(desde, hasta + 1):
        x = await fuente.cliente_mes(fecha(a))
        ids, venta, tickets = x[0], x[1], x[2]
        n = len(ids)
        ecom = np.asarray(x[3] if len(x) > 3 else [0] * n, np.int64)
        sucursales = x[4] if len(x) > 4 else [None] * n
        cod = np.fromiter((crudas.setdefault(t, len(crudas)) if t else -1 for t in sucursales), np.int32, n)
        v = np.asarray(venta, np.int64)
        con = cod >= 0
        if con.any():
            sumas = np.bincount(cod[con], weights=v[con], minlength=len(crudas))
            for c_ in np.unique(cod[con]).tolist():
                venta_cruda[(c_, a)] = int(sumas[c_])
        por_mes[a] = (np.asarray(ids, np.int64), v, np.asarray(tickets, np.int64), ecom, cod)
        todos.append(por_mes[a][0])
        del x
    # Los que tienen alguna fila de antes de lo que se lee (solo quiénes son: unos pocos miles de números): están en la
    # lista de clientes aunque hayan dejado de comprar (Ivan, 28/12/2026), así que van en el perfil de cada mes. Con
    # esto la lista de un mes no depende de cuántos meses leyó la corrida.
    de_antes = np.unique(np.asarray(await fuente.clientes_de_antes(fecha(desde)), np.int64))
    todos.append(de_antes)
    ids = np.unique(np.concatenate(todos)) if todos else np.zeros(0, np.int64)
    del todos
    # Las sucursales por clave, en orden de clave.
    nombres = list(crudas)
    claves = sorted({clave_de_nombre(t) for t in nombres})
    codigo_de_clave = {k: i for i, k in enumerate(claves)}
    a_final = np.asarray([codigo_de_clave[clave_de_nombre(t)] for t in nombres] + [-1], np.int16)
    NC = len(ids)
    vcm = np.zeros((NC, M), np.int64)
    tcm = np.zeros((NC, M), np.int32)
    pres = np.zeros((NC, M), bool)
    ecm = np.zeros((NC, M), np.int64)
    scm = np.full((NC, M), -1, np.int16)
    for a, (i, v, t, e, c_) in por_mes.items():
        k = np.searchsorted(ids, i)
        vcm[k, a - B0] = v
        tcm[k, a - B0] = np.minimum(t, 2**31 - 1)
        pres[k, a - B0] = True
        ecm[k, a - B0] = e
        scm[k, a - B0] = a_final[c_]            # −1 (sin sucursal) va al último lugar de a_final, que es −1
    del por_mes
    excl = np.isin(ids, np.asarray(sorted(int(x) for x in excluidos), np.int64)) if excluidos else np.zeros(NC, bool)
    sucursales = {"claves": claves, "crudas": nombres, "clave_de_cruda": a_final[:-1].tolist(), "venta": venta_cruda}
    return {"ids": ids, "vcm": vcm, "tcm": tcm, "pres": pres, "excl": excl, "ecm": ecm, "scm": scm,
            "sucursales": sucursales, "antes": np.isin(ids, de_antes)}


def cargados_hasta(cm: dict, T: int) -> np.ndarray:
    """Quiénes tienen alguna fila en vip_cliente_mes de T (índice desde la base) o de antes: los de lo que se leyó y
    los que la tienen antes de lo que se lee (`fuente.clientes_de_antes`). Es la regla de la lista de clientes
    (`clientes_vip.recalcular`: todos los clientes cargados), dicha para cada mes."""
    return cm["antes"] | cm["pres"][:, :T + 1].any(1)


def estados_del_mes(T: int, B0: int, vcm, tcm, pres, primer_mes: int, cargados: np.ndarray | None = None) -> np.ndarray:
    """El estado de cada cliente en T (índice de reglas.ESTADOS), con la `perfil()` de la etapa 1 y lo mismo que
    usa `recalcular()`: su historial de vip_cliente_mes de los reglas.VENTANA_ESTADO meses hasta T, `ultimo` = T y el
    primer mes de la tabla. Sin filas en esa ventana: «Perdido» si es un cliente cargado de antes (`cargados`: compró
    por última vez hace más que eso, como en la lista de clientes); si no (todavía no estaba en T), «Sin datos»."""
    lo = max(T - reglas.VENTANA_ESTADO + 1 - B0, 0)
    hi = T - B0
    fechas = [fecha(B0 + j) for j in range(lo, hi + 1)]
    ultimo, primero = fecha(T), fecha(primer_mes)
    cod = {s: i for i, s in enumerate(reglas.ESTADOS)}
    sin = cod[reglas.SIN_DATOS]
    v_l = vcm[:, lo:hi + 1].tolist()
    t_l = tcm[:, lo:hi + 1].tolist()
    p_l = pres[:, lo:hi + 1].tolist()
    salida = np.full(len(v_l), sin, np.uint8)
    if cargados is not None:
        salida[cargados] = cod[perfil({}, ultimo, primero)["segmento"]]      # sin compras en la ventana: «Perdido»
    for c, (vs, ts, ps) in enumerate(zip(v_l, t_l, p_l)):
        if not any(ps):
            continue
        hist = {f: (v, t) for f, v, t, x in zip(fechas, vs, ts, ps) if x}
        salida[c] = cod[perfil(hist, ultimo, primero)["segmento"]]
    return salida


# ---------------------------------------------------------------------------
# La etapa 3: el perfil de cada cliente en cada mes y el cubo del filtro general (ver perfil.py)
# ---------------------------------------------------------------------------

def sucursal_principal(scm: np.ndarray, vcm: np.ndarray, S: int) -> np.ndarray:
    """La sucursal principal de cada cliente (código, o −1): la de más venta en las columnas dadas (12 meses), como
    `clientes_vip.ficha()`, pero con los nombres escritos distinto juntos (los códigos ya son por clave). Si dos
    empatan, la de clave menor. Sin ninguna fila con sucursal: −1."""
    NC = scm.shape[0]
    if not S or not NC:
        return np.full(NC, -1, np.int16)
    ok = scm >= 0
    llave = (np.arange(NC, dtype=np.int64)[:, None] * S + scm)[ok]
    # En float siempre: sin ninguna fila, bincount devuelve enteros y no acepta el −inf de abajo.
    suma = np.bincount(llave, weights=vcm[ok], minlength=NC * S).astype(np.float64).reshape(NC, S)
    vista = np.bincount(llave, minlength=NC * S).reshape(NC, S) > 0
    suma[~vista] = -np.inf
    return np.where(vista.any(1), suma.argmax(1), -1).astype(np.int16)


def panel_del_perfil(cm: dict, T: int) -> np.ndarray:
    """Quiénes van en el perfil y en el cubo de T (índice desde la base): todos los clientes cargados hasta T
    (`cargados_hasta`), menos las cuentas excluidas. Son los mismos de la lista de clientes (`clientes_vip.recalcular`;
    la lista no saca las cuentas excluidas, que hoy no hay: ver reglas.VENTANA_ESTADO),
    también quien compró por última vez hace más de 15 meses (Ivan, 28/12/2026: «no los dejes fuera, dejalos adentro»):
    así «Sobre N de M clientes VIP» es sobre el mismo total que el tablero y la lista, y nadie queda en el filtro con
    estado «Sin datos» (quien dejó de comprar está «Perdido»). Los que están solo en el detalle (sin fila en
    vip_cliente_mes) no entran: tampoco están en la lista."""
    return cargados_hasta(cm, T) & ~cm["excl"]


def perfil_del_mes(cm: dict, T: int, B0: int, panel: np.ndarray) -> dict:
    """Cómo estaba cada cliente en T (índice desde la base), con los 12 meses hasta T: la venta, el canal principal
    (Ecommerce si más de reglas.UMBRAL_ECOMMERCE de su compra fue online; Salón si no), la parte online, el quintil
    de gasto (entre los del panel que compraron; empates por número de cliente; 0 si no compró) y la sucursal
    principal. Quien no compró en esos 12 meses tiene igual su canal, su parte online y su sucursal, de lo que compró
    en los reglas.VENTANA_ESTADO meses hasta T (15: como desde la revisión del 22/12/2026); y quien tampoco compró ahí
    (dejó de comprar hace más y sigue en la lista: 28/12/2026), de lo que compró en los reglas.VENTANA_MESES meses hasta
    T (los 24 que lee el informe de T, así no dependen de qué otros meses leyó la corrida). Va por escalones, y no con
    los 24 para todos, para no moverle el canal ni la sucursal a quien ya los tenía de los 15. Si no, ningún grupo del
    filtro lo elegiría y su venta de hace un año quedaría solo en el total (los grupos no sumarían el total contra el
    año anterior). Quien tampoco compró en esos 24 queda sin canal y sin sucursal (su venta de T, de T−1 y de T−12 es
    0: no le falta a ningún grupo). Si nadie del panel trae venta online en los 15 meses, el archivo no trae el canal:
    queda todo sin dato (`hay_canal` falso) y la pantalla lo dice («Acá va»), no que son todos de Salón."""
    lo = max(T - 11, 0)
    lo_e = max(T - reglas.VENTANA_ESTADO + 1, 0)
    lo_p = max(T - reglas.VENTANA_MESES + 1, 0)
    vcm, ecm = cm["vcm"][:, lo:T + 1], cm["ecm"][:, lo:T + 1]
    NC = vcm.shape[0]
    v12 = vcm.sum(1)
    e12 = ecm.sum(1)
    compro = v12 > 0
    # A los que no compraron en los 12, lo de los 15; a los que tampoco, lo de los 24 (los demás van con lo de 12).
    # De a un escalón y solo las filas de los que faltan: no se arma ninguna matriz nueva del tamaño de la de todos.
    v_canal, e_canal = v12.copy(), e12.copy()
    for desde in (lo_e, lo_p):
        falta = v_canal <= 0
        if desde < lo and falta.any():
            v_canal[falta] = cm["vcm"][falta, desde:T + 1].sum(1)
            e_canal[falta] = cm["ecm"][falta, desde:T + 1].sum(1)
    con_venta = v_canal > 0
    hay_canal = bool((cm["ecm"][:, lo_e:T + 1][panel] != 0).any())
    canal = np.full(NC, pf_.SIN_CANAL, np.uint8)
    online = np.full(NC, pf_.SIN_ONLINE, np.uint8)
    if hay_canal:
        canal[con_venta] = np.where(e_canal[con_venta] > reglas.UMBRAL_ECOMMERCE * v_canal[con_venta], pf_.ECOMMERCE,
                                    pf_.SALON)
        online[con_venta] = np.clip(np.rint(100 * e_canal[con_venta] / v_canal[con_venta]), 0, 100).astype(np.uint8)
    del v_canal, e_canal, con_venta
    quintil = np.zeros(NC, np.uint8)
    cand = np.flatnonzero(panel & compro)
    if len(cand):
        orden = cand[np.lexsort((cm["ids"][cand], v12[cand]))]
        quintil[orden] = 1 + (np.arange(len(orden)) * reglas.QUINTILES) // len(orden)
    info = cm["sucursales"]
    S = len(info["claves"])
    suc = sucursal_principal(cm["scm"][:, lo:T + 1], vcm, S)
    for desde in (lo_e, lo_p):                 # sin sucursal en los 12: la de los 15; y si tampoco, la de los 24
        sin = suc < 0
        if desde < lo and sin.any():
            suc[sin] = sucursal_principal(cm["scm"][sin, desde:T + 1], cm["vcm"][sin, desde:T + 1], S)
    # Los nombres de las sucursales de este mes: las que son principales de alguien, en orden de clave, cada una
    # con el nombre del mes más nuevo (de los 24) en que vino escrita así (si ese mes vino de dos formas, la de más
    # venta). Así el perfil de un mes no depende de qué otros meses leyó la corrida.
    usadas = np.unique(suc[panel & (suc >= 0)]).tolist()
    nuevo = np.full(S + 1, -1, np.int16)
    nombres = []
    for i, c_ in enumerate(usadas):
        nuevo[c_] = i
        mejor = None
        for r, cf in enumerate(info["clave_de_cruda"]):
            if cf != c_:
                continue
            for m in range(lo_p, T + 1):
                v = info["venta"].get((r, m + B0))
                if v is not None and (mejor is None or (m, v, info["crudas"][r]) > mejor):
                    mejor = (m, v, info["crudas"][r])
        nombres.append(mejor[2] if mejor else info["claves"][c_])
    suc = np.where(suc >= 0, nuevo[np.maximum(suc, 0)], -1).astype(np.int16)
    return {"v12": v12, "canal": canal, "online": online, "quintil": quintil, "sucursal": suc,
            "sucursales": nombres, "hay_canal": hay_canal}


def alinear_personas(ids: np.ndarray, personas) -> dict:
    """El sexo y el año de nacimiento de cada cliente de `ids` (en su orden; 0 sin dato), de lo que devuelve
    `fuente.personas()`: (ids, sexo, año). `hay`: si hay algún dato cargado."""
    NC = len(ids)
    sexo = np.zeros(NC, np.uint8)
    anio = np.zeros(NC, np.int16)
    p_ids, p_sexo, p_anio = (personas or ([], [], []))[:3]
    if len(p_ids) and NC:
        p_ids = np.asarray(p_ids, np.int64)
        orden = np.argsort(ids, kind="stable")
        pos = np.searchsorted(ids[orden], p_ids)
        ok = pos < NC
        ok[ok] = ids[orden[pos[ok]]] == p_ids[ok]
        donde = orden[pos[ok]]
        sexo[donde] = np.clip(np.asarray(p_sexo, np.int64)[ok], 0, pf_.N_SEXOS - 1)
        anio[donde] = np.asarray(p_anio, np.int64)[ok]
    return {"sexo": sexo, "anio": anio, "hay": bool(len(p_ids))}


# Desde qué edad empieza cada tramo después del primero (25, 35, ... 75).
_CORTES_TRAMO = np.asarray([t[2] for t in persona_vip.TRAMOS[1:]], np.int64)


def tramo_del_mes(anio_nac: np.ndarray, a: int) -> np.ndarray:
    """El código del tramo de edad de cada cliente en el mes `a` (clientes_vip_persona.tramo, con numpy): la edad
    que cumple en el año de ese mes; 0 sin año o con una edad de menos de 16 o de más de 105."""
    edad = (a // 12) - anio_nac.astype(np.int64)
    cod = 1 + np.searchsorted(_CORTES_TRAMO, edad, side="right")
    ok = (anio_nac > 0) & (edad >= persona_vip.EDAD_MINIMA) & (edad <= persona_vip.EDAD_MAXIMA)
    return np.where(ok, cod, 0).astype(np.uint8)


def blob_del_perfil(cm: dict, a: int, panel: np.ndarray, pf: dict, estado: np.ndarray, tipo: np.ndarray,
                    huella: str, persona: dict | None = None) -> tuple[bytes, int]:
    """El perfil del mes en el formato de perfil.py: los clientes del panel, ordenados por número. Con `persona`
    (etapa 6): el sexo y el tramo de edad de ese mes."""
    sel = np.flatnonzero(panel)
    o = sel[np.argsort(cm["ids"][sel], kind="stable")]
    cols = {"ids": cm["ids"][o].astype("<i8").tobytes(), "sucursal": pf["sucursal"][o].astype("<i2").tobytes(),
            "canal": pf["canal"][o].tobytes(), "estado": estado[o].astype(np.uint8).tobytes(),
            "quintil": pf["quintil"][o].tobytes(), "tipo": tipo[o].astype(np.uint8).tobytes(),
            "online": pf["online"][o].tobytes(), "venta_12m": pf["v12"][o].astype("<i8").tobytes()}
    hay_persona = bool(persona and persona["hay"])
    if persona is not None:
        cols["sexo"] = persona["sexo"][o].astype(np.uint8).tobytes()
        cols["edad"] = persona["edad"][o].astype(np.uint8).tobytes()
    return pf_.armar_perfil(mes_txt(a), pf["sucursales"], pf["hay_canal"], cols, huella, hay_persona), len(o)


class _Cubo:
    """Las cuentas del cubo de un mes, mientras se arman (ver perfil.py). Cada cliente del panel cae en una celda
    (canal × estado × quintil × tipo) y en una sucursal; los que no son del panel, en una de descarte."""

    def __init__(self, K: int, panel: np.ndarray, pf: dict, estado: np.ndarray, tipo: np.ndarray,
                 persona: np.ndarray | None = None):
        NE, NQ, NT = len(reglas.ESTADOS), reglas.QUINTILES + 1, len(reglas.TIPOS)
        self.NE, self.NQ, self.NT, self.K = NE, NQ, NT, K
        self.G = len(pf_.CANALES) * NE * NQ * NT
        estado, tipo = estado.astype(np.int64), tipo.astype(np.int64)
        celda = ((pf["canal"].astype(np.int64) * NE + estado) * NQ + pf["quintil"]) * NT + tipo
        self.g = np.where(panel, celda, self.G)
        S = len(pf["sucursales"])
        self.GS = S + 1                       # la última: sin sucursal
        sidx = np.where(pf["sucursal"] >= 0, pf["sucursal"], S).astype(np.int64)
        self.gs = np.where(panel, sidx, self.GS)
        self.g3 = np.where(panel, (sidx * NE + estado) * NT + tipo, self.GS * NE * NT)
        self.tipo, self.estado = tipo, estado
        L, LS = (self.G + 1) * K, (self.GS + 1) * K
        self.f = {k: np.zeros(L) for k in pf_.FILA}
        self.sf = {k: np.zeros(LS) for k in pf_.FILA}
        self.sd = {"dt": np.zeros(LS * NT), "de": np.zeros(LS * NE), "et": np.zeros(LS * NT), "ee": np.zeros(LS * NE)}
        self.c: dict = {}
        self.s: dict = {}
        # Etapa 6: la tajada por persona (sexo × tramo: el código de cada cliente, 0 a 31), igual a la de sucursal.
        # Sin datos de persona no se arma (el cubo queda como antes y el filtro por sexo o edad dice «Acá va»).
        self.hay_persona = persona is not None
        self.GP = pf_.N_PERSONA
        per = (persona if persona is not None else np.zeros(len(panel))).astype(np.int64)
        self.gp = np.where(panel, per, self.GP)
        self.g3p = np.where(panel, (per * NE + estado) * NT + tipo, self.GP * NE * NT)
        LP = (self.GP + 1) * K if self.hay_persona else 0
        self.pf = {k: np.zeros(LP) for k in pf_.FILA}
        self.pd = {"dt": np.zeros(LP * NT), "de": np.zeros(LP * NE), "et": np.zeros(LP * NT), "ee": np.zeros(LP * NE)}
        self.p: dict = {}

    def _tajadas(self):
        """Los grupos de cada cliente y dónde se suman: las celdas, las sucursales y (si hay) las personas."""
        salida = [(self.g, self.f), (self.gs, self.sf)]
        if self.hay_persona:
            salida.append((self.gp, self.pf))
        return salida

    def mes(self, j: int, c_: np.ndarray, k_: np.ndarray, vs: np.ndarray, ts: np.ndarray) -> None:
        """Venta, clientes con venta y compras de cada cliente y categoría en el mes j (0: T, 1: T−1, 2: T−12)."""
        positivo = (vs > 0).astype(np.float64)
        for grupo, dest in self._tajadas():
            llave = grupo[c_] * self.K + k_
            n = len(dest["v0"])
            dest[f"v{j}"] += np.bincount(llave, weights=vs, minlength=n)
            dest[f"n{j}"] += np.bincount(llave, weights=positivo, minlength=n)
            dest[f"k{j}"] += np.bincount(llave, weights=ts, minlength=n)

    def plata(self, que: str, clis: np.ndarray, cats: np.ndarray, pesos: np.ndarray) -> None:
        """La suma de lo que compraron las dejadas («d») o descubiertas («e»), sin la cuenta por trimestre."""
        for grupo, dest in self._tajadas():
            dest[que + "s"] += np.bincount(grupo[clis] * self.K + cats, weights=pesos, minlength=len(dest["v0"]))

    def dejadas_descubiertas(self, que: str, es: np.ndarray) -> None:
        K, NT, NE = self.K, self.NT, self.NE
        nz = np.flatnonzero(es.ravel())
        c_, k_ = nz // K, nz % K
        for grupo, dest in self._tajadas():
            dest[que + "n"] += np.bincount(grupo[c_] * K + k_, minlength=len(dest["v0"]))
        desgloses = [(self.gs, self.sf, self.sd)] + ([(self.gp, self.pf, self.pd)] if self.hay_persona else [])
        for grupo, filas, dest in desgloses:
            llave = grupo[c_] * K + k_
            L = len(filas["v0"])
            dest[que + "t"] += np.bincount(llave * NT + self.tipo[c_], minlength=L * NT)
            dest[que + "e"] += np.bincount(llave * NE + self.estado[c_], minlength=L * NE)

    def totales(self, vcm: np.ndarray, tipo: np.ndarray, T: int, M: int) -> None:
        """Por celda: clientes, la venta de vip_cliente_mes de T, T−1 y T−12 y la migración de tipo (cuántos
        eran de cada tipo en T−1 y en T−12)."""
        NT = self.NT
        grupos = [(self.g, self.G, self.c), (self.g3, self.GS * self.NE * NT, self.s)]
        if self.hay_persona:
            grupos.append((self.g3p, self.GP * self.NE * NT, self.p))
        for grupo, G, dest in grupos:
            dest["clientes"] = np.bincount(grupo, minlength=G + 1)[:G]
            for j, m in enumerate((T, T - 1, T - 12)):
                dest[f"v{j}"] = (np.bincount(grupo, weights=vcm[:, m], minlength=G + 1)[:G] if 0 <= m < M
                                 else np.zeros(G))
            for j, m in ((1, T - 1), (2, T - 12)):
                dest[f"mig{j}"] = (np.bincount(grupo * NT + tipo[:, m], minlength=(G + 1) * NT)[:G * NT].reshape(G, NT)
                                   if 0 <= m < M else np.zeros((G, NT)))

    def blob(self, a: int, cat_clave: list[str], sucursales: list[str], hay_canal: bool, huella: str) -> bytes:
        K, NE, NQ, NT, G, GS = self.K, self.NE, self.NQ, self.NT, self.G, self.GS

        def filas(dest: dict, n_grupos: int) -> np.ndarray:
            hay = np.zeros(n_grupos * K, bool)
            for k in pf_.FILA:
                hay |= dest[k][:n_grupos * K] != 0
            return np.flatnonzero(hay)

        def enteros(x: np.ndarray, tipo: str = "i") -> bytes:
            return np.rint(x).astype("<i8" if tipo == "q" else "<i4").tobytes()

        def sin_sucursal(x: np.ndarray) -> bytes:
            return np.where(x == GS - 1, -1, x).astype("<i2").tobytes()

        # Las categorías que usa el cubo, en orden de clave (así el cubo de un mes no depende de la corrida).
        rf, rs = filas(self.f, G), filas(self.sf, GS)
        rp = filas(self.pf, self.GP) if self.hay_persona else np.zeros(0, np.int64)
        usadas = sorted(set((rf % K).tolist()) | set((rs % K).tolist()) | set((rp % K).tolist()),
                        key=lambda k: cat_clave[k])
        nueva = np.full(max(K, 1), -1, np.int64)
        nueva[usadas] = np.arange(len(usadas))
        cols: list[tuple[str, str, object]] = []
        # Las celdas con clientes (y, por las dudas, las que tienen alguna fila), sus filas por categoría en orden.
        presentes = np.flatnonzero((self.c["clientes"] > 0) | np.isin(np.arange(G), rf // K))
        cols += [("c_canal", "B", (presentes // (NE * NQ * NT)).astype(np.uint8).tobytes()),
                 ("c_estado", "B", ((presentes // (NQ * NT)) % NE).astype(np.uint8).tobytes()),
                 ("c_quintil", "B", ((presentes // NT) % NQ).astype(np.uint8).tobytes()),
                 ("c_tipo", "B", (presentes % NT).astype(np.uint8).tobytes()),
                 ("c_clientes", "i", enteros(self.c["clientes"][presentes]))]
        cols += [(f"c_v{j}", "q", enteros(self.c[f"v{j}"][presentes], "q")) for j in range(3)]
        cols += [(f"c_mig{j}", "i", enteros(self.c[f"mig{j}"][presentes].ravel())) for j in (1, 2)]
        pos = np.full(G, -1, np.int64)
        pos[presentes] = np.arange(len(presentes))
        cols += [("c_ini", "i", np.searchsorted(pos[rf // K], np.arange(len(presentes) + 1)).astype("<i4").tobytes()),
                 ("f_cat", "h", nueva[rf % K].astype("<i2").tobytes())]
        cols += [("f_" + k, pf_.TIPO_FILA.get(k, "i"), enteros(self.f[k][rf], pf_.TIPO_FILA.get(k, "i")))
                 for k in pf_.FILA]
        # Por sucursal: las celdas (sucursal × estado × tipo), las filas (sucursal × categoría) y, de las dejadas y
        # descubiertas, cuántos de cada tipo y de cada estado.
        p3 = np.flatnonzero(self.s["clientes"] > 0)
        cols += [("s_suc", "h", sin_sucursal(p3 // (NE * NT))),
                 ("s_estado", "B", ((p3 // NT) % NE).astype(np.uint8).tobytes()),
                 ("s_tipo", "B", (p3 % NT).astype(np.uint8).tobytes()),
                 ("s_clientes", "i", enteros(self.s["clientes"][p3]))]
        cols += [(f"s_v{j}", "q", enteros(self.s[f"v{j}"][p3], "q")) for j in range(3)]
        cols += [(f"s_mig{j}", "i", enteros(self.s[f"mig{j}"][p3].ravel())) for j in (1, 2)]
        cols += [("sf_suc", "h", sin_sucursal(rs // K)), ("sf_cat", "h", nueva[rs % K].astype("<i2").tobytes())]
        cols += [("sf_" + k, pf_.TIPO_FILA.get(k, "i"), enteros(self.sf[k][rs], pf_.TIPO_FILA.get(k, "i")))
                 for k in pf_.FILA]
        rd = np.flatnonzero((self.sf["dn"][:GS * K] != 0) | (self.sf["en"][:GS * K] != 0))
        cols += [("sd_suc", "h", sin_sucursal(rd // K)), ("sd_cat", "h", nueva[rd % K].astype("<i2").tobytes())]
        for k, n in (("dt", NT), ("de", NE), ("et", NT), ("ee", NE)):
            cols.append(("sd_" + k, "i", enteros(self.sd[k].reshape(-1, n)[rd].ravel())))
        # Etapa 6, por persona (sexo × tramo: el código va de 0 a 31): las celdas (persona × estado × tipo), las filas
        # (persona × categoría) y los desgloses de las dejadas y descubiertas, como por sucursal.
        if self.hay_persona:
            GP = self.GP
            p3 = np.flatnonzero(self.p["clientes"] > 0)
            cols += [("p_per", "B", (p3 // (NE * NT)).astype(np.uint8).tobytes()),
                     ("p_estado", "B", ((p3 // NT) % NE).astype(np.uint8).tobytes()),
                     ("p_tipo", "B", (p3 % NT).astype(np.uint8).tobytes()),
                     ("p_clientes", "i", enteros(self.p["clientes"][p3]))]
            cols += [(f"p_v{j}", "q", enteros(self.p[f"v{j}"][p3], "q")) for j in range(3)]
            cols += [(f"p_mig{j}", "i", enteros(self.p[f"mig{j}"][p3].ravel())) for j in (1, 2)]
            cols += [("pf_per", "B", (rp // K).astype(np.uint8).tobytes()),
                     ("pf_cat", "h", nueva[rp % K].astype("<i2").tobytes())]
            cols += [("pf_" + k, pf_.TIPO_FILA.get(k, "i"), enteros(self.pf[k][rp], pf_.TIPO_FILA.get(k, "i")))
                     for k in pf_.FILA]
            rdp = np.flatnonzero((self.pf["dn"][:GP * K] != 0) | (self.pf["en"][:GP * K] != 0))
            cols += [("pd_per", "B", (rdp // K).astype(np.uint8).tobytes()),
                     ("pd_cat", "h", nueva[rdp % K].astype("<i2").tobytes())]
            for k, n in (("dt", NT), ("de", NE), ("et", NT), ("ee", NE)):
                cols.append(("pd_" + k, "i", enteros(self.pd[k].reshape(-1, n)[rdp].ravel())))
        # `clientes`: los del perfil del mes (el «de M» de «Sobre N de M» en la explicación con filtro).
        meta = {"tipo": "cubo", "v": 1, "mes": mes_txt(a), "huella": huella,
                "clientes": int(self.c["clientes"].sum()),
                "categorias": [cat_clave[k] for k in usadas], "sucursales": list(sucursales), "hay_canal": hay_canal,
                "hay_persona": self.hay_persona, "persona": {"sexos": pf_.N_SEXOS, "tramos": pf_.N_TRAMOS},
                "comparaciones": {"mes_anterior": mes_txt(a - 1), "anio_anterior": mes_txt(a - 12)}}
        return pf_.empaquetar(meta, cols)


# ---------------------------------------------------------------------------
# 1. cliente_mes_categoria
# ---------------------------------------------------------------------------

async def fase_categorias(d: Datos, fuente, cm: dict, med: Medidor, primer_mes: int) -> dict:
    p = d.plan
    B0, M = d.B0, d.M
    fte = p["fuente"][CMC]
    usadas = p["usadas"][CMC]
    metas = {c: await _listar(d, fuente, c, CMC) for c in usadas}
    n = sum(f for c in usadas for _i, _p, f in metas[c])
    cli_raw = np.empty(n, np.int32)
    mes = np.empty(n, np.uint8)
    cat = np.empty(n, np.uint16)
    venta = np.empty(n, np.int32)
    tk = np.empty(n, np.uint16)
    d_cli: dict[bytes, int] = {}
    d_mes: dict[bytes, int] = {}
    d_cat: dict[bytes, int] = {}
    crudo_a_cat: list[int] = []
    i = 0
    pedidas = {"id_cliente": "texto", "mes": "texto", "categoria": "texto", "venta": "entero", "tickets": "entero"}
    for carga in usadas:
        async for _parte, crudo, cab in _partes(d, fuente, carga, CMC):
            cols = lector.leer_parte(crudo, _parte == 0, cab, pedidas,
                                     {"id_cliente": d_cli, "mes": d_mes, "categoria": d_cat}, lentas=d.lentas)
            del crudo
            for texto, k in list(d_cat.items())[len(crudo_a_cat):]:
                crudo_a_cat.append(d.nombres.categoria(texto.decode("utf-8", "replace")))
            tabla = _tabla_de_meses(d_mes, carga, fte, B0)
            m = tabla[cols["mes"]]
            ok = m != 255
            raros = [k for t, k in d_mes.items() if not lector.es_mes(t)]
            if raros:
                d.avisos_lectura["meses_raros"] += int(np.isin(cols["mes"], raros).sum())
            k = int(ok.sum())
            if i + k > len(cli_raw):  # más filas que las anotadas en vip_detalle.filas
                extra = i + k - len(cli_raw)
                cli_raw, mes, cat, venta, tk = (np.concatenate([x, np.empty(extra, x.dtype)])
                                                for x in (cli_raw, mes, cat, venta, tk))
            cli_raw[i:i + k] = cols["id_cliente"][ok]
            mes[i:i + k] = m[ok]
            crudo_cat = np.asarray(crudo_a_cat, np.int32)
            cat[i:i + k] = crudo_cat[cols["categoria"][ok]]
            usados_cat = np.unique(cols["categoria"][ok]).tolist()
            inv = {x: t for t, x in d_cat.items()}
            for kc in usados_cat:
                d.nombres.categoria(inv[kc].decode("utf-8", "replace"), carga)
            venta[i:i + k] = np.clip(cols["venta"][ok], -2**31, 2**31 - 1)
            tk[i:i + k] = np.clip(cols["tickets"][ok], 0, 65535)
            i += k
            del cols, m, ok
            quizas_fallar("categorias_lectura")
    cli_raw, mes, cat, venta, tk = cli_raw[:i], mes[:i], cat[:i], venta[:i], tk[:i]

    # Los clientes del detalle, a los de vip_cliente_mes (por número). Los que no están ahí se suman al final.
    ids = cm["ids"]
    raw_ids = np.array([_id(t) for t in d_cli], np.int64)
    pos = np.searchsorted(ids, raw_ids)
    pos_ok = (pos < len(ids)) & (ids[np.minimum(pos, max(len(ids) - 1, 0))] == raw_ids) if len(ids) else np.zeros(len(raw_ids), bool)
    nuevos = np.unique(raw_ids[~pos_ok])
    if len(nuevos):
        cm["ids"] = ids = np.concatenate([ids, nuevos])
        extra = len(nuevos)
        cm["vcm"] = np.vstack([cm["vcm"], np.zeros((extra, M), np.int64)])
        cm["tcm"] = np.vstack([cm["tcm"], np.zeros((extra, M), np.int32)])
        cm["pres"] = np.vstack([cm["pres"], np.zeros((extra, M), bool)])
        cm["excl"] = np.concatenate([cm["excl"], np.zeros(extra, bool)])
        cm["antes"] = np.concatenate([cm["antes"], np.zeros(extra, bool)])   # solo en el detalle: no están en la lista
        cm["ecm"] = np.vstack([cm["ecm"], np.zeros((extra, M), np.int64)])
        cm["scm"] = np.vstack([cm["scm"], np.full((extra, M), -1, np.int16)])
    orden = np.argsort(ids, kind="stable")
    raw_a_cli = orden[np.searchsorted(ids[orden], raw_ids)].astype(np.int32)
    cli = raw_a_cli[cli_raw] if len(cli_raw) else np.zeros(0, np.int32)
    del cli_raw
    NC = len(ids)
    K = len(d.nombres.cat_clave)
    panel = ~cm["excl"]
    # Etapa 6: el sexo y el año de nacimiento de cada cliente (ya con los que se sumaron recién).
    pers = alinear_personas(ids, cm.pop("personas", None))
    med.fase("1a cliente_mes_categoria leída")

    grupos = [reglas.grupo_de(k) for k in d.nombres.cat_clave]
    G = len(reglas.GRUPOS)
    grupo_cat = np.array([reglas.GRUPOS.index(g) if g in reglas.GRUPOS else G for g in grupos], np.int64)
    uno = np.zeros((max(K, 1), G + 1))
    uno[np.arange(K), grupo_cat] = 1.0
    tipo_bits = np.uint32 if M <= 32 else np.uint64
    hay = np.zeros(M, bool)
    for a in fte:
        hay[a - B0] = True
    V = np.zeros((M, K))
    KK = np.zeros((M, K))
    N = np.zeros((M, K))
    Bm = np.zeros(NC * K, tipo_bits)
    Gm = np.zeros((M, NC, G + 1), np.float32)
    otras: list[int] = []
    k_otras = d.nombres.cat_idx.get("OTRAS")
    for m in range(M):
        if not hay[m]:
            continue
        ix = np.flatnonzero(mes == m)
        llave = cli[ix].astype(np.int64) * K + cat[ix]
        vc = np.bincount(llave, weights=venta[ix], minlength=NC * K).reshape(NC, K)
        tc = np.bincount(llave, weights=tk[ix], minlength=NC * K).reshape(NC, K)
        V[m] = vc[panel].sum(0)
        KK[m] = tc[panel].sum(0)
        pos_v = vc > 0
        N[m] = pos_v[panel].sum(0)
        Bm[pos_v.ravel()] |= tipo_bits(1 << m)
        Gm[m] = vc @ uno
        if k_otras is not None and V[m, k_otras] != 0:
            otras.append(B0 + m)
        del ix, llave, vc, tc, pos_v
    # El tipo de cliente en cada mes: 12 meses de venta por grupo (los que estén cargados).
    tipo = np.full((NC, M), reglas.TIPOS.index(reglas.SIN_COMPRAS), np.uint8)
    meses_tipo = np.zeros(M, np.int64)
    for T in range(M):
        lo = max(T - 11, 0)
        meses_tipo[T] = int(hay[lo:T + 1].sum())
        g = np.maximum(Gm[lo:T + 1].sum(0, dtype=np.float64), 0.0)
        total = g.sum(1)
        with np.errstate(divide="ignore", invalid="ignore"):
            parte = g[:, :G] / total[:, None]
        mejor = parte.argmax(1) if G else np.zeros(NC, np.int64)
        tipo[:, T] = np.where(total <= 0, reglas.TIPOS.index(reglas.SIN_COMPRAS),
                              np.where(np.nan_to_num(parte[np.arange(NC), mejor]) >= reglas.UMBRAL_TIPO, mejor,
                                       reglas.TIPOS.index(reglas.MIXTO)))
    del Gm
    gc.collect()
    med.fase("1b totales por categoría, bits y tipo de cliente")

    # El estado de cada cliente en cada mes a rearmar (la perfil() de la etapa 1). Quien ya estaba cargado y no tiene
    # filas en la ventana del estado dejó de comprar: «Perdido», como en la lista de clientes.
    cm["estados"] = {a: estados_del_mes(a, B0, cm["vcm"], cm["tcm"], cm["pres"], primer_mes, cargados_hasta(cm, a - B0))
                     for a in p["objetivo"]}
    med.fase("1c estado de cada cliente")

    # Las dejadas y las descubiertas de cada mes a rearmar (por categoría), y la base de la alerta. De cada una
    # queda lo que se muestra (clientes, plata y cuántos de cada tipo y estado), no quién es quién.
    nt, ne = len(reglas.TIPOS), len(reglas.ESTADOS)

    def contar(es: np.ndarray, plata: np.ndarray, T: int, a: int) -> dict:
        tipo_T, estado_T = tipo[:, T], cm["estados"][a]
        return {"clientes": es.sum(0), "plata": plata,
                "por_tipo": np.stack([(es & (tipo_T == t)[:, None]).sum(0) for t in range(nt)], 1),
                "por_estado": np.stack([(es & (estado_T == e)[:, None]).sum(0) for e in range(ne)], 1)}
    celdas = Bm.reshape(NC, K)
    dd: dict[int, dict] = {}
    base_alerta: dict[int, int] = {}
    activos: dict[int, np.ndarray] = {}
    # La etapa 3: el perfil de cada cliente en el mes y el cubo del filtro general (ver perfil.py). Se arman acá,
    # con las filas todavía en memoria: no se lee el detalle dos veces. Quedan en gzip hasta guardar.
    apartado = Apartado()
    perfiles: dict[int, int] = {}
    # La etapa 5: quiénes están en la lista de cada mes rearmado (los estados mes a mes) y el perfil del último mes
    # (los parecidos y el techo de las oportunidades).
    paneles_p: dict[int, np.ndarray] = {}
    pf_ult = None
    for a in p["objetivo"]:
        T = a - B0
        # Los clientes con alguna compra de T−23 a T (con los de vip_cliente_mes, el panel del informe de T): así
        # el informe de un mes no depende de cuántos meses leyó la corrida.
        activos[a] = ((celdas & tipo_bits(bits(T - 23, T, M))) != 0).any(1)
        base_alerta[a] = (int(((celdas & tipo_bits(bits(T - 11, T, M))) != 0).any(1)[panel].sum())
                          if hay[max(T - 11, 0):T + 1].all() and T >= 11 else None)
        # El perfil y el cubo: todos los clientes cargados hasta T (los de la lista de clientes), también los que
        # compraron por última vez antes de la ventana del estado o de los 24 meses del informe.
        panel_p = panel_del_perfil(cm, T)
        pf = perfil_del_mes(cm, T, B0, panel_p)
        estado_T = cm["estados"][a]
        # Etapa 6: el sexo y el tramo de edad de ese mes (la edad que cumple en el año del mes).
        persona_T = {"hay": pers["hay"], "sexo": pers["sexo"], "edad": tramo_del_mes(pers["anio"], a)}
        if a == max(p["objetivo"]):
            cm["calidad_persona"] = {
                "hay_persona": pers["hay"], "de": int(panel_p.sum()),
                "con_sexo": int((panel_p & (pers["sexo"] > 0)).sum()),
                "con_anio": int((panel_p & (pers["anio"] > 0)).sum()),
                "con_edad": int((panel_p & (persona_T["edad"] > 0)).sum()),
                "fechas_raras": int((panel_p & (pers["anio"] > 0) & (persona_T["edad"] == 0)).sum())}
        blob, perfiles[a] = blob_del_perfil(cm, a, panel_p, pf, estado_T, tipo[:, T], p["huellas"][a], persona_T)
        apartado.poner(("perfil", a), blob)
        del blob
        codigo_persona = (pers["sexo"].astype(np.int64) * pf_.N_TRAMOS + persona_T["edad"]) if pers["hay"] else None
        cub = _Cubo(K, panel_p, pf, estado_T, tipo[:, T], codigo_persona)
        dd[a] = {"dejadas": None, "descubiertas": None}
        falta_dej = [B0 + m for m in range(T - 11, T + 1) if m < 0 or not hay[m]]
        falta_desc = [B0 + m for m in range(T - 12, T + 1) if m < 0 or not hay[m]]
        if falta_dej:
            dd[a]["dejadas"] = {"falta": falta_dej}
        else:
            es = (((celdas & tipo_bits(bits(T - 11, T - 3, M))) != 0) & ((celdas & tipo_bits(bits(T - 2, T, M))) == 0)
                  & panel[:, None])
            # La plata en juego, de a un mes (así no se arman índices sobre todas las filas de una vez).
            plata = np.zeros(K)
            for m in range(T - 11, T - 2):
                sel = np.flatnonzero(mes == m)
                w = es.ravel()[cli[sel].astype(np.int64) * K + cat[sel]]
                plata += np.bincount(cat[sel], weights=venta[sel] * w, minlength=K)
                cub.plata("d", cli[sel], cat[sel], venta[sel] * w)
                del sel, w
            plata = plata * 3 / 9
            dd[a]["dejadas"] = contar(es, plata, T, a)
            cub.dejadas_descubiertas("d", es)
            del es
        filas_T = np.flatnonzero(mes == T) if hay[T] else None
        if falta_desc:
            dd[a]["descubiertas"] = {"falta": falta_desc}
        else:
            es = (((celdas & tipo_bits(1 << T)) != 0) & ((celdas & tipo_bits(bits(T - 12, T - 1, M))) == 0)
                  & panel[:, None])
            sel = filas_T
            w = es.ravel()[cli[sel].astype(np.int64) * K + cat[sel]]
            plata = np.bincount(cat[sel], weights=venta[sel] * w, minlength=K) * 3
            dd[a]["descubiertas"] = contar(es, plata, T, a)
            cub.plata("e", cli[sel], cat[sel], venta[sel] * w)
            cub.dejadas_descubiertas("e", es)
            del es, sel, w
        # Venta, clientes y compras de cada categoría en el mes, el anterior y el del año anterior (los mismos
        # clientes: los de cada celda en T).
        for j, m in enumerate((T, T - 1, T - 12)):
            if 0 <= m < M and hay[m]:
                ix = filas_T if j == 0 else np.flatnonzero(mes == m)
                llave = cli[ix].astype(np.int64) * K + cat[ix]
                vs = np.bincount(llave, weights=venta[ix], minlength=NC * K)
                ts = np.bincount(llave, weights=tk[ix], minlength=NC * K)
                nz = np.flatnonzero((vs != 0) | (ts != 0))
                cub.mes(j, nz // K, nz % K, vs[nz], ts[nz])
                del ix, llave, vs, ts, nz
        del filas_T
        cub.totales(cm["vcm"], tipo, T, M)
        apartado.poner(("cubo", a), cub.blob(a, d.nombres.cat_clave, pf["sucursales"], pf["hay_canal"],
                                             p["huellas"][a]))
        paneles_p[a] = panel_p
        if a == p["ultimo"]:
            pf_ult = {"quintil": pf["quintil"], "canal": pf["canal"], "sucursal": pf["sucursal"], "v12": pf["v12"],
                      "tipo": tipo[:, T].copy(), "panel": panel_p}
        del cub, pf, panel_p
    med.fase("1d dejadas y descubiertas, perfil y cubo de cada mes")
    # La etapa 5: lo de cada cliente para las oportunidades del último mes, con las filas todavía en memoria.
    opo = None
    if pf_ult is not None:
        opo = preparar_oportunidades(cm, p["ultimo"] - B0, B0, M, K, NC, cli, mes, cat, venta, celdas, hay, pf_ult)
        # Las ventas de 12 y 9 meses no se usan hasta la fase 5: al archivo temporal ya (unos 4 MB menos en la fase 2).
        for k in ("V12", "V9", "V12b"):
            opo[k] = apartado.poner_arreglo(("opo", k), opo[k])
    del cli, mes, cat, venta, tk, Bm, celdas, pf_ult
    # Lo de la etapa 3 ya está armado: la venta online y la sucursal de cada mes ya no hacen falta.
    del cm["ecm"], cm["scm"]
    gc.collect()
    med.fase("1e lo de cada cliente para las oportunidades")
    quizas_fallar("categorias_calculo")
    cm["perfiles"] = perfiles
    return {"d_cli": d_cli, "raw_a_cli": raw_a_cli, "NC": NC, "K": K, "V": V, "KK": KK, "N": N, "hay": hay,
            "tipo": tipo, "meses_tipo": meses_tipo, "grupos": grupos, "dd": dd, "base_alerta": base_alerta,
            "otras": otras, "activos": activos, "apartado": apartado, "paneles_p": paneles_p, "opo": opo}


def preparar_oportunidades(cm: dict, T: int, B0: int, M: int, K: int, NC: int, cli, mes, cat, venta, celdas,
                           hay: np.ndarray, pf_ult: dict) -> dict:
    """Lo que la fase 5 necesita de la fase 1 (etapa 5): la venta de cada cliente en cada categoría en los 12 meses
    hasta T, en los 9 hasta T−3 y en los 12 hasta T−3 (la prueba hacia atrás), los meses en que compró cada categoría
    (bits), las primeras compras en una categoría con su gasto del primer mes y el quintil y el canal de cada cliente
    en T−3. `T`: el último mes (índice desde la base)."""
    Tb = T - reglas.MESES_PRUEBA_ATRAS
    activos_meses = (cm["vcm"] > 0) & cm["pres"]
    # Desde Tb−11: los puentes de la prueba hacia atrás se arman con las entradas de Tb−11..Tb (lo que se sabía).
    ev = e5.primeras_compras(celdas.reshape(NC, K), activos_meses, T, hay, desde=Tb - 11)
    # Los meses que lleva comprando cada uno (desde su primera compra de lo leído): un cliente que entró hace 2 meses
    # gasta por mes lo de esos 2 meses, no lo de 12 ÷ 12. Los que empezaron adentro de la ventana son «nuevos».
    alguna = activos_meses.any(1)
    primera = np.where(alguna, activos_meses.argmax(1), M).astype(np.int64)
    del activos_meses, alguna
    meses_cli = np.clip(T - primera + 1, 1, 12)
    meses_cli_b = np.clip(Tb - primera + 1, 1, 12)
    # De a un mes (como la fase 1b): sumar las ventanas sobre todas las filas juntas armaba unos 60 MB de paso.
    V12, V9, V12b = (np.zeros(NC * K, np.float64) for _ in range(3))
    gasto = np.zeros(len(ev["cli"]))
    meses_ev = set(np.unique(ev["mes"]).tolist())
    for m in range(max(Tb - 11, 0), T + 1):
        ix = np.flatnonzero(mes == m)
        if not len(ix):
            continue
        vc = np.bincount(cli[ix].astype(np.int64) * K + cat[ix], weights=venta[ix], minlength=NC * K)
        del ix
        if m >= T - 11:
            V12 += vc
            if m <= T - 3:
                V9 += vc
        if Tb - 11 <= m <= Tb:
            V12b += vc
        if m in meses_ev:
            en = ev["mes"] == m
            gasto[en] = vc[ev["cli"][en].astype(np.int64) * K + ev["cat"][en]]
        del vc
    o = {"T": T, "V12": V12.reshape(NC, K).astype(np.float32), "V9": V9.reshape(NC, K).astype(np.float32),
         "V12b": V12b.reshape(NC, K).astype(np.float32), "B": celdas.reshape(NC, K), "hay": hay.copy(),
         "quintil": pf_ult["quintil"], "canal": pf_ult["canal"], "sucursal": pf_ult["sucursal"], "tipo": pf_ult["tipo"],
         "gasto": pf_ult["v12"] / meses_cli, "panel": pf_ult["panel"].copy(), "ids": cm["ids"].copy(),
         "meses_cli": meses_cli.astype(np.uint8), "nuevo": meses_cli < min(12, T + 1),
         "meses_cli_b": meses_cli_b.astype(np.uint8), "nuevo_b": meses_cli_b < min(12, Tb + 1),
         "meses_v9": np.clip(T - 2 - primera, 1, 9).astype(np.uint8)}
    del primera, meses_cli, meses_cli_b
    del V12, V9, V12b
    o["eventos"], o["gasto_eventos"] = ev, gasto
    if Tb >= 0:
        pfb = perfil_del_mes(cm, Tb, B0, panel_del_perfil(cm, Tb))
        o["quintil_b"], o["canal_b"] = pfb["quintil"], pfb["canal"]
    else:
        o["quintil_b"], o["canal_b"] = np.zeros(NC, np.uint8), np.full(NC, pf_.SIN_CANAL, np.uint8)
    return o


def _id(t: bytes) -> int:
    try:
        return int(t)
    except ValueError:
        return -1


# ---------------------------------------------------------------------------
# 2. cliente_subcategoria
# ---------------------------------------------------------------------------

BLOQUE_SUB = 64


async def fase_subcategorias(d: Datos, fuente, cm: dict, ca: dict, med: Medidor) -> dict:
    p = d.plan
    B0, M = d.B0, d.M
    fte = p["fuente"][CS]
    NC = ca["NC"]
    d_cli, raw_a_cli = ca["d_cli"], list(ca["raw_a_cli"].tolist())
    por_numero = {int(x): k for k, x in enumerate(cm["ids"].tolist())}
    panel = ~cm["excl"]
    tipo_bits = np.uint32 if M <= 32 else np.uint64
    d_cat: dict[bytes, int] = {}
    d_sub: dict[bytes, int] = {}
    bloques: list[np.ndarray] = []
    cache_meses: dict = {}
    raros = [0]
    hay = np.zeros(M, bool)
    for a in fte:
        hay[a - B0] = True
    # La venta de las cargas de un solo mes (la subcategoría «exacta»): mes → (venta, clientes con venta > 0).
    exacta: dict[int, tuple[dict[int, float], dict[int, int]]] = {}
    for carga in p["usadas"][CS]:
        meses_carga = p["cargas"][carga]["meses"]
        de_un_mes = len(meses_carga) == 1
        mascara = sum(1 << (a - B0) for a, c in fte.items() if c == carga)
        pedidas = {"id_cliente": "texto", "categoria": "texto", "subcategoria": "texto", "meses": "meses"}
        if de_un_mes:
            # Sus meses son ese mes: no hace falta leerlos (es la tabla más grande de una carga mensual).
            del pedidas["meses"]
            pedidas["venta"] = "entero"
        acum_v: dict[int, float] = {}
        acum_n: dict[int, int] = {}
        async for parte, crudo, cab in _partes(d, fuente, carga, CS):
            cols = lector.leer_parte(crudo, parte == 0, cab, pedidas,
                                     {"id_cliente": d_cli, "categoria": d_cat, "subcategoria": d_sub},
                                     base_mes=B0, cache_meses=cache_meses, raros=raros, lentas=d.lentas)
            del crudo
            # Los clientes nuevos en el diccionario: a su número en vip_cliente_mes (si no está, la fila no cuenta).
            for texto, k in list(d_cli.items())[len(raw_a_cli):]:
                raw_a_cli.append(por_numero.get(_id(texto), -1))
            tabla_cli = np.asarray(raw_a_cli, np.int64)
            c = tabla_cli[cols["id_cliente"]]
            ok = c >= 0
            d.avisos_lectura["filas_sin_cliente"] += int((~ok).sum())
            # (categoría, subcategoría) a su código, con los nombres por clave.
            par = cols["categoria"].astype(np.int64) * 1_000_000 + cols["subcategoria"]
            u, inv = np.unique(par, return_inverse=True)
            inv_cat = {v: k for k, v in d_cat.items()}
            inv_sub = {v: k for k, v in d_sub.items()}
            tabla = np.empty(len(u), np.int64)
            for j, x in enumerate(u.tolist()):
                tabla[j] = d.nombres.subcategoria(inv_cat[x // 1_000_000].decode("utf-8", "replace"),
                                                  inv_sub[x % 1_000_000].decode("utf-8", "replace"), carga)
            s_cod = tabla[inv.ravel()]
            if de_un_mes:
                b = np.full(len(s_cod), mascara, tipo_bits)
            else:
                b = (cols["meses"] & np.uint64(mascara)).astype(tipo_bits)
            sel = ok & (b != 0)
            S_ahora = len(d.nombres.sub_clave)
            while len(bloques) * BLOQUE_SUB < S_ahora:
                bloques.append(np.zeros((NC, BLOQUE_SUB), tipo_bits))
            cs_, ss_, bs_ = c[sel], s_cod[sel], b[sel]
            nb = ss_ // BLOQUE_SUB
            for blq in np.unique(nb).tolist():
                f = nb == blq
                np.bitwise_or.at(bloques[blq].ravel(), cs_[f] * BLOQUE_SUB + ss_[f] % BLOQUE_SUB, bs_[f])
            if de_un_mes and mascara:
                en_panel = sel & panel[np.maximum(c, 0)]
                v = cols["venta"][en_panel].astype(np.float64)
                ss = s_cod[en_panel]
                sumas = np.bincount(ss, weights=v, minlength=S_ahora)
                positivos = np.bincount(ss, weights=(v > 0), minlength=S_ahora)
                for s_ in np.flatnonzero(sumas != 0).tolist():
                    acum_v[s_] = acum_v.get(s_, 0.0) + float(sumas[s_])
                for s_ in np.flatnonzero(positivos).tolist():
                    acum_n[s_] = acum_n.get(s_, 0) + int(positivos[s_])
            del cols, par, u, inv, s_cod, b, c, ok, sel, cs_, ss_, bs_, nb
            quizas_fallar("subcategorias_lectura")
        if de_un_mes and mascara:
            exacta[lector.mes_abs(meses_carga[0])] = (acum_v, acum_n)
    d.avisos_lectura["meses_raros"] += raros[0]
    S = len(d.nombres.sub_clave)
    med.fase("2a cliente_subcategoria leída (bits por cliente y subcategoría)")

    # De las matrices a una lista de (subcategoría, meses) de los clientes del panel que la compraron: son
    # muchas menos celdas que cliente × subcategoría y las cuentas de cada mes van más rápido.
    # Con las oportunidades (etapa 5), también el cliente de cada par: para los puentes y las subcategorías de cada
    # cliente (unos 4 MB más).
    opo = ca.get("opo")
    subs_l, bits_l, cli_l = [], [], []
    for blq in range(len(bloques)):
        X = bloques[blq]
        bloques[blq] = None
        X[~panel] = 0
        nz = np.flatnonzero(X.ravel())
        subs_l.append((blq * BLOQUE_SUB + nz % BLOQUE_SUB).astype(np.int32))
        bits_l.append(X.ravel()[nz])
        if opo is not None:
            # El cliente de cada par: en 2 bytes si los clientes entran (unos 6 MB menos con 3 millones de pares).
            cli_l.append((nz // BLOQUE_SUB).astype(np.uint16 if NC < 65_536 else np.int32))
        del X, nz
    del bloques
    sub_de = np.concatenate(subs_l) if subs_l else np.zeros(0, np.int32)
    bits_de = np.concatenate(bits_l) if bits_l else np.zeros(0, tipo_bits)
    del subs_l, bits_l
    if opo is not None:
        cli_de = np.concatenate(cli_l) if cli_l else np.zeros(0, np.uint16 if NC < 65_536 else np.int32)
        del cli_l
        subcategorias_para_oportunidades(opo, d, cm, (cli_de, sub_de, bits_de), S, NC, ca["K"], hay, ca["apartado"])
        del cli_de
        med.fase("2c puentes y subcategorías de cada cliente (oportunidades)")
    gc.collect()

    def contar(cuales: np.ndarray) -> np.ndarray:
        return np.bincount(sub_de[cuales], minlength=S).astype(np.int32)

    compradores = np.zeros((M, S), np.int32)
    for m in range(M):
        if hay[m]:
            compradores[m] = contar((bits_de & tipo_bits(1 << m)) != 0)
    objetivo = [a - B0 for a in p["objetivo"]]
    vacio = np.zeros(S, np.int32)
    por_T = {}
    for T in objetivo:
        r = por_T[T] = {"regulares": vacio, "habituales": vacio, "dejadas": vacio, "descubiertas": vacio,
                        "clientes_3m": contar((bits_de & tipo_bits(bits(T - 2, T, M))) != 0)}
        if T >= 11:
            r["regulares"] = contar(popcount(bits_de & tipo_bits(bits(T - 11, T, M))) >= reglas.MESES_REGULAR)
            r["dejadas"] = contar(((bits_de & tipo_bits(bits(T - 11, T - 3, M))) != 0)
                                  & ((bits_de & tipo_bits(bits(T - 2, T, M))) == 0))
        if T >= 12:
            r["habituales"] = contar((popcount(bits_de & tipo_bits(bits(T - 12, T - 1, M))) >= reglas.MESES_REGULAR)
                                     & ((bits_de & tipo_bits(1 << T)) == 0))
            r["descubiertas"] = contar(((bits_de & tipo_bits(1 << T)) != 0)
                                       & ((bits_de & tipo_bits(bits(T - 12, T - 1, M))) == 0))
    gc.collect()
    med.fase("2b clientes por subcategoría, alerta y dejadas")
    return {"compradores": compradores, "por_T": por_T, "hay": hay, "exacta": exacta}


def subcategorias_para_oportunidades(o: dict, d: Datos, cm: dict, pares: tuple, S: int, NC: int, K: int,
                                     hay_cs: np.ndarray, apartado: Apartado) -> None:
    """Lo de la fase 2 para las oportunidades (etapa 5): qué subcategorías compró cada cliente en los 12 meses hasta
    T, en T y en T−3 (empacadas en bits), los puentes de cada categoría y su tasa. Después, lo grande de las
    oportunidades va al archivo temporal hasta la fase 5."""
    cli_de, sub_de, bits_de = pares
    T, M = o["T"], d.M
    Tb = T - reglas.MESES_PRUEBA_ATRAS

    def compradas(desde: int, hasta: int) -> np.ndarray:
        X = np.zeros((NC, S), bool)
        if hasta >= 0 and hasta >= desde:
            sel = (bits_de & bits_de.dtype.type(bits(desde, hasta, M))) != 0
            X[cli_de[sel], sub_de[sel]] = True
        return np.packbits(X, axis=1)
    o["SB12p"], o["SBTp"], o["SBbp"] = compradas(T - 11, T), compradas(T, T), compradas(Tb, Tb)
    o["S2"] = S
    o["sub_cat"] = np.asarray(d.nombres.sub_cat[:S], np.int64)
    hay = o["hay"] & hay_cs
    activos_meses = (cm["vcm"] > 0) & cm["pres"]
    # Una pasada por los meses: los puentes de ahora (T−11..T) y los de la prueba hacia atrás (Tb−11..Tb), que se
    # arman solo con lo que se sabía en Tb (sus tasas, también: tasas_de_puente con T = Tb).
    Tb = T - reglas.MESES_PRUEBA_ATRAS
    cp = e5.contar_puentes(o["eventos"], o["B"], activos_meses, pares, S, K, T, hay, o["sub_cat"], atras=Tb)
    o["puentes"] = e5.elegir_puentes(cp, K)
    o["puentes_b"] = e5.elegir_puentes(cp["atras"], K) if Tb >= 0 else []
    # Las tasas de los dos cortes (ahora y la prueba hacia atrás) en una sola pasada: comparten 9 de sus meses.
    tasas = e5.tasas_de_puentes([(T, o["puentes"])] + ([(Tb, o["puentes_b"])] if Tb >= 0 else []), o["B"], pares, hay)
    o["tasas"], o["tasas_b"] = tasas[0], (tasas[1] if Tb >= 0 else {})
    del cp
    o["primeras"] = e5.bloque_primeras(o["eventos"], o["B"], o["gasto_eventos"], T, K,
                                       [d.nombres.cat_clave[k] for k in range(K)])
    del o["eventos"], o["gasto_eventos"]
    for k in ("B", "SB12p", "SBTp", "SBbp"):
        o[k] = apartado.poner_arreglo(("opo", k), o[k])


# ---------------------------------------------------------------------------
# 3. productos y producto_mes
# ---------------------------------------------------------------------------

async def fase_articulos(d: Datos, fuente, med: Medidor) -> dict:
    import csv  # noqa: PLC0415
    import io  # noqa: PLC0415

    p = d.plan
    B0, M = d.B0, d.M
    d_sku: dict[bytes, int] = {}
    nombre: list[str] = []
    marca: list[str] = []
    # De cada carga, su catálogo en tres arrays chicos (sku, subcategoría y marca propia), no listas de Python:
    # con muchas cargas mensuales, las listas eran decenas de MB.
    catalogos: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    for carga in sorted(p["usadas"][PRODUCTOS], reverse=True):  # de la más nueva a la más vieja: la nueva pone el nombre
        cods, subs, mps = array("i"), array("i"), array("b")
        async for parte, crudo, cab in _partes(d, fuente, carga, PRODUCTOS):
            texto = crudo.decode("utf-8", "replace")
            del crudo
            filas = csv.reader(io.StringIO(texto, newline=""), delimiter=";")
            if parte == 0:
                next(filas, None)
            pos = {n: j for j, n in enumerate(cab)}
            try:
                js = [pos[x] for x in CABECERAS[PRODUCTOS]]
            except KeyError:
                js = list(range(6))
            for fila in filas:
                if len(fila) < len(cab):
                    continue
                sku, prod, cat, sub, mar, mp = (fila[j] for j in js)
                kb = sku.encode("utf-8")
                k = d_sku.get(kb)
                if k is None:
                    k = d_sku[kb] = len(nombre)
                    nombre.append(prod)
                    marca.append(mar)
                cods.append(k)
                subs.append(d.nombres.subcategoria(cat, sub, carga))
                mps.append(_mp(mp))
            del texto, filas
        catalogos[carga] = (np.frombuffer(cods, np.int32).copy(), np.frombuffer(subs, np.int32).copy(),
                            np.frombuffer(mps, np.int8).copy())
        del cods, subs, mps
    n_catalogo = len(nombre)
    med.fase("3a catálogos de productos")

    fte = p["fuente"][PM]
    usadas = p["usadas"][PM]
    metas = {c: await _listar(d, fuente, c, PM) for c in usadas}
    n = sum(f for c in usadas for _i, _p, f in metas[c])
    p_sku = np.empty(n, np.int32)
    p_mes = np.empty(n, np.uint8)
    p_venta = np.empty(n, np.int64)
    p_un = np.empty(n, np.float32)
    p_tk = np.empty(n, np.int32)
    # El margen de cada línea (etapa 5): la columna «margen» que suma el navegador desde la etapa 5; una carga de
    # antes no la tiene (se ubican las columnas por nombre) y sus meses quedan «sin margen por artículo».
    p_mg = np.zeros(n, np.int32)
    # Si el margen salió del costo de la línea, «margen_sabe» dice de qué artículos se sabe (0: alguna línea vino sin
    # costo; su margen va en 0 en el archivo y acá queda «sin margen por artículo»).
    p_sabe = np.ones(n, np.int8)
    con_margen: dict[int, bool] = {}
    d_mes: dict[bytes, int] = {}
    i = 0
    pedidas = {"sku": "texto", "mes": "texto", "venta": "entero", "unidades": "decimal", "tickets": "entero"}
    for carga in usadas:
        async for parte, crudo, cab in _partes(d, fuente, carga, PM):
            con_margen[carga] = "margen" in cab
            sabe = con_margen[carga] and "margen_sabe" in cab
            ped = {**pedidas, "margen": "entero"} if con_margen[carga] else pedidas
            if sabe:
                ped = {**ped, "margen_sabe": "entero"}
            cols = lector.leer_parte(crudo, parte == 0, cab, ped, {"sku": d_sku, "mes": d_mes}, lentas=d.lentas)
            del crudo
            tabla = _tabla_de_meses(d_mes, carga, fte, B0)
            m = tabla[cols["mes"]]
            ok = m != 255
            raros = [k for t, k in d_mes.items() if not lector.es_mes(t)]
            if raros:
                d.avisos_lectura["meses_raros"] += int(np.isin(cols["mes"], raros).sum())
            k = int(ok.sum())
            if i + k > len(p_sku):
                extra = i + k - len(p_sku)
                p_sku, p_mes, p_venta, p_un, p_tk, p_mg = (np.concatenate([x, np.zeros(extra, x.dtype)])
                                                           for x in (p_sku, p_mes, p_venta, p_un, p_tk, p_mg))
                p_sabe = np.concatenate([p_sabe, np.ones(extra, np.int8)])
            p_sku[i:i + k], p_mes[i:i + k] = cols["sku"][ok], m[ok]
            p_venta[i:i + k] = cols["venta"][ok]
            p_un[i:i + k] = cols["unidades"][ok]
            p_tk[i:i + k] = np.clip(cols["tickets"][ok], 0, 2**31 - 1)
            if con_margen[carga]:
                p_mg[i:i + k] = np.clip(cols["margen"][ok], -2**31, 2**31 - 1)
            if sabe:
                p_sabe[i:i + k] = cols["margen_sabe"][ok] != 0
            i += k
            del cols, m, ok
            quizas_fallar("articulos_lectura")
    NS = len(d_sku)
    skus = [b"" for _ in range(NS)]
    for kb, k in d_sku.items():
        skus[k] = kb
    skus = [x.decode("utf-8", "replace") for x in skus]
    while len(nombre) < NS:   # artículos que no están en ningún catálogo
        nombre.append("")
        marca.append("")
    venta = np.zeros((NS, M), np.int64)
    np.add.at(venta, (p_sku[:i], p_mes[:i]), p_venta[:i])
    compras = np.zeros((NS, M), np.int32)
    np.add.at(compras, (p_sku[:i], p_mes[:i]), p_tk[:i])
    unid = np.zeros((NS, M), np.float32)
    np.add.at(unid, (p_sku[:i], p_mes[:i]), p_un[:i])
    # El margen (etapa 5): el del archivo del mes; si no lo trae, el del costo por artículo que se cargó aparte (margen
    # = venta − costo unitario × unidades, solo de los artículos con costo); si no, «Acá va». `okm`: se sabe el margen.
    margen = np.zeros((NS, M), np.int32)
    okm = np.zeros((NS, M), bool)
    fuente_margen: dict[int, str] = {}
    if any(con_margen.values()):
        np.add.at(margen, (p_sku[:i], p_mes[:i]), p_mg[:i])
    no_sabe = np.flatnonzero(p_sabe[:i] == 0)
    no_sabe_sku, no_sabe_mes = p_sku[no_sabe], p_mes[no_sabe]
    del p_sku, p_mes, p_venta, p_un, p_tk, p_mg, p_sabe, no_sabe
    hay = np.zeros(M, bool)
    for a in fte:
        hay[a - B0] = True
        if con_margen.get(fte[a]):
            okm[:, a - B0] = True
            fuente_margen[a] = "archivo"
    okm[no_sabe_sku, no_sabe_mes] = False
    del no_sabe_sku, no_sabe_mes
    costos = p.get("costos") or {}
    for a, carga_costo in sorted(costos.items()):
        m = a - B0
        if not (0 <= m < M) or not hay[m] or fuente_margen.get(a) == "archivo":
            continue
        blobs = await fuente.costos(a, carga_costo) if hasattr(fuente, "costos") else None
        if not blobs:
            continue
        ks, cs = costos_del_mes(blobs if isinstance(blobs, (list, tuple)) else [blobs], d_sku)
        del blobs
        if len(ks):
            # De una vez para todos los artículos del mes (y no un np.clip por cada uno).
            margen[ks, m] = np.clip(np.rint(venta[ks, m].astype(np.float64) - cs * unid[ks, m].astype(np.float64)),
                                    -2**31, 2**31 - 1).astype(np.int32)
            okm[ks, m] = True
        fuente_margen[a] = "costos"
        del ks, cs
    del d_sku
    med.fase("3b producto_mes leída (venta, margen por artículo y mes)")
    return {"skus": skus, "nombre": nombre, "marca": marca, "venta": venta, "compras": compras, "unid": unid,
            "hay": hay, "catalogos": catalogos, "NS": NS, "n_catalogo": n_catalogo, "margen": margen, "okm": okm,
            "fuente_margen": fuente_margen}


def costos_del_mes(blobs: list[bytes], d_sku: dict[bytes, int]) -> tuple[np.ndarray, np.ndarray]:
    """(artículos, costo unitario) de las tandas «sku;costo» de un mes (cada una en gzip). Si un sku viene dos veces,
    vale el último; los que no son de ningún artículo leído o no tienen un número, no entran."""
    ks: list[int] = []
    cs: list[bytes] = []
    get = d_sku.get
    for blob in blobs:
        # En bytes, como las claves de d_sku: sin pasar cada línea a texto y de vuelta.
        for linea in lector.descomprimir(blob).splitlines():
            sku, _, costo = linea.rpartition(b";")
            k = get(sku)
            if k is not None and costo:
                ks.append(k)
                cs.append(costo)
    if not ks:
        return np.zeros(0, np.int64), np.zeros(0, np.float64)
    try:
        c = np.array(cs).astype(np.float64)
    except ValueError:
        c = np.array([_float_o_nan(x) for x in cs], np.float64)
    k = np.array(ks, np.int64)
    del ks, cs
    _u, ultimo = np.unique(k[::-1], return_index=True)
    sel = len(k) - 1 - ultimo
    ok = np.isfinite(c[sel]) & (c[sel] >= 0)
    return k[sel][ok], c[sel][ok]


def _float_o_nan(x: bytes) -> float:
    try:
        return float(x)
    except ValueError:
        return float("nan")


def _de_la_carga(ar: dict, c: int, cual: int, vacio) -> np.ndarray:
    """El catálogo de la carga `c` en un array por artículo: la subcategoría (cual=1) o la marca propia (cual=2),
    con `vacio` donde el artículo no está en ese catálogo (si un sku vino dos veces, vale la última)."""
    cods, *datos = ar["catalogos"][c]
    x = np.full(ar["NS"], vacio, np.int32 if cual == 1 else np.int8)
    x[cods] = datos[cual - 1]
    return x


def catalogo_del_mes(a: int, ar: dict, fte_pm: dict[int, int], cache: dict) -> np.ndarray:
    """La subcategoría de cada artículo en el mes `a`: la del catálogo de la carga que manda en su producto_mes;
    si no está ahí, la del catálogo más nuevo, dentro de los 24 meses hasta `a`, que lo tenga; si no, −1."""
    candidatas = sorted({c for m, c in fte_pm.items() if a - reglas.VENTANA_MESES < m <= a and c in ar["catalogos"]},
                        reverse=True)
    duena = fte_pm.get(a)
    orden = ([duena] if duena in ar["catalogos"] else []) + [c for c in candidatas if c != duena]
    llave = tuple(orden)
    if llave not in cache:
        s = np.full(ar["NS"], -1, np.int32)
        for c in orden:
            falta = s < 0
            s[falta] = _de_la_carga(ar, c, 1, -1)[falta]
        _guardar_poco(cache, llave, s)
    return cache[llave]


def _guardar_poco(cache: dict, llave, valor, tope: int = 8) -> None:
    """Guarda en `cache` y, si pasa de `tope`, suelta lo más viejo (con muchas cargas mensuales, cada mes tiene
    su combinación de catálogos: guardarlas todas son decenas de MB)."""
    cache[llave] = valor
    while len(cache) > tope:
        cache.pop(next(iter(cache)))


def marca_propia_del_mes(a: int, ar: dict, fte_pm: dict[int, int], cache: dict, catalogo: bool = True) -> np.ndarray:
    """La marca propia de cada artículo (0 propia, 1 otras, 2 sin dato): la de la carga más nueva, dentro de los
    24 meses hasta `a`, que no diga «Sin dato» (la carga de noviembre 2026 dice «Sin dato» en todo). Etapa 6: lo que
    sigue sin dato se completa con el catálogo de marca propia (`ar["mp_catalogo"]`), salvo con `catalogo` falso."""
    candidatas = sorted({c for m, c in fte_pm.items() if a - reglas.VENTANA_MESES < m <= a and c in ar["catalogos"]},
                        reverse=True)
    del_catalogo = ar.get("mp_catalogo") if catalogo else None
    llave = ("mp", tuple(candidatas), del_catalogo is not None)
    if llave not in cache:
        x = np.full(ar["NS"], 2, np.int8)
        listo = np.zeros(ar["NS"], bool)
        for c in candidatas:
            v = _de_la_carga(ar, c, 2, -1)
            toma = ~listo & (v >= 0) & (v != 2)
            x[toma] = v[toma]
            listo |= toma
        if del_catalogo is not None:
            completa = (x == 2) & (del_catalogo >= 0)
            x[completa] = del_catalogo[completa]
        _guardar_poco(cache, llave, x)
    return cache[llave]


def cobertura_marca_propia(cx: "Contexto", a: int, articulos_del_catalogo: int) -> dict | None:
    """Qué parte de la venta VIP por artículo del mes `a` tiene el dato de marca propia, antes y después del catálogo."""
    ar, B0 = cx.ar, cx.d.B0
    T = a - B0
    if not (0 <= T < ar["venta"].shape[1]) or not ar["hay"][T]:
        return None
    fte_pm = cx.d.plan["fuente"][PM]
    venta = ar["venta"][:, T].astype(np.float64)
    total = float(venta.sum())
    if total <= 0:
        return None
    antes = marca_propia_del_mes(a, ar, fte_pm, {}, catalogo=False)
    despues = marca_propia_del_mes(a, ar, fte_pm, {})
    return {"mes": mes_txt(a), "antes_pct": pct(float(venta[antes != 2].sum()), total),
            "despues_pct": pct(float(venta[despues != 2].sum()), total),
            "articulos_del_catalogo": articulos_del_catalogo,
            "completados": int(((antes == 2) & (despues != 2) & (venta != 0)).sum())}


# ---------------------------------------------------------------------------
# Los informes
# ---------------------------------------------------------------------------

def _elegibles(p: dict, T: int) -> set[int]:
    """Las cargas que mandan en algún mes de T−23 a T (para elegir los nombres del informe de T)."""
    return {c for d in p["duenos"].values() for m, c in d.items() if T - reglas.VENTANA_MESES < m <= T}


@dataclass
class Contexto:
    d: Datos
    cm: dict
    ca: dict
    cs: dict
    ar: dict
    VT: dict[int, int]
    dims: dict[int, dict[str, int]]
    primer_mes: int
    calculado: str
    corrida: int
    excluidos: int
    cache_cat: dict = field(default_factory=dict)
    estados: dict = field(default_factory=dict)
    paneles: dict = field(default_factory=dict)


def _hay_vt(cx: Contexto, a: int) -> bool:
    return a in cx.VT


class _C:
    """Una categoría dentro de un informe, mientras se arma: al final pasa a su índice en la lista del informe."""
    __slots__ = ("i",)

    def __init__(self, i):
        self.i = int(i)

    def __eq__(self, otro):
        return type(otro) is type(self) and otro.i == self.i

    def __hash__(self):
        return hash((type(self).__name__, self.i))


class _S(_C):
    """Una subcategoría dentro de un informe (ver _C)."""
    __slots__ = ()


def panel_del_mes(cx: Contexto, a: int) -> np.ndarray:
    """Los clientes del panel del informe de `a`: los que tienen datos (en vip_cliente_mes o en el detalle) de
    a−23 a `a`, menos los excluidos. Quien no compró en un mes cuenta 0 ese mes."""
    if a not in cx.paneles:
        T = a - cx.d.B0
        lo = max(T - reglas.VENTANA_MESES + 1, 0)
        cx.paneles[a] = (cx.cm["pres"][:, lo:T + 1].any(1) | cx.ca["activos"][a]) & ~cx.cm["excl"]
    return cx.paneles[a]


def _reindexar(inf: dict, nombres: Nombres, nombres_cat: list[str], nombres_sub: list[str]) -> None:
    """Las categorías y subcategorías que usa el informe, ordenadas por clave, y cada marca a su índice: así el
    informe de un mes es el mismo aunque la corrida haya leído más o menos meses."""
    cats: set[int] = set()
    subs: set[int] = set()

    def de_numeros(x: list) -> bool:
        # Una serie o una fila de conteos (empieza con un número o un vacío): no tiene marcas.
        return bool(x) and (x[0] is None or type(x[0]) in (int, float, bool))

    def juntar(x):
        if isinstance(x, _S):
            subs.add(x.i)
        elif isinstance(x, _C):
            cats.add(x.i)
        elif isinstance(x, dict):
            for v in x.values():
                juntar(v)
        elif isinstance(x, list) and not de_numeros(x):
            for v in x:
                juntar(v)
    juntar(inf)
    cats |= {nombres.sub_cat[s] for s in subs}
    orden_cat = sorted(cats, key=lambda k: nombres.cat_clave[k])
    nuevo_cat = {k: i for i, k in enumerate(orden_cat)}
    orden_sub = sorted(subs, key=lambda s: (nombres.cat_clave[nombres.sub_cat[s]], nombres.sub_clave[s]))
    nuevo_sub = {s: i for i, s in enumerate(orden_sub)}

    def cambiar(x):
        if isinstance(x, _S):
            return nuevo_sub[x.i]
        if isinstance(x, _C):
            return nuevo_cat[x.i]
        if isinstance(x, dict):
            return {k: cambiar(v) for k, v in x.items()}
        if isinstance(x, list):
            return x if de_numeros(x) else [cambiar(v) for v in x]
        return x
    for k in list(inf):
        inf[k] = cambiar(inf[k])
    inf["categorias"] = [[nombres.cat_clave[k], nombres_cat[k], reglas.grupo_de(nombres.cat_clave[k])]
                         for k in orden_cat]
    inf["subcategorias"] = [[nuevo_cat[nombres.sub_cat[s]], nombres.sub_clave[s], nombres_sub[s]] for s in orden_sub]


def comparacion(cx: Contexto, a: int, c: int, sub_T: np.ndarray, sub_C: np.ndarray, mp_T: np.ndarray,
                cat_de_sub: np.ndarray, nombre_de_mes: str) -> dict:
    d, p, ca, cs, ar = cx.d, cx.d.plan, cx.ca, cx.cs, cx.ar
    B0 = d.B0
    T, C = a - B0, c - B0
    if C < 0 or not ca["hay"][C] or not _hay_vt(cx, c):
        primero = mes_txt(min(p["duenos"][CMC]))
        return {"disponible": False, "mes": mes_txt(c),
                "motivo": f"No hay datos de {nombre_mes(c)} (los datos con productos y subcategorías empiezan en "
                          f"{nombre_mes(lector.mes_abs(primero))})."}
    f = dias(a) / dias(c)
    vt_tot, vc_tot = cx.VT[a], cx.VT[c]
    base = round(f * vc_tot)
    llegada = round(vt_tot)
    delta = llegada - base
    parte_ok = base > 0 and abs(delta) >= reglas.PARTE_MINIMA_DE_LA_VARIACION * base and delta != 0

    def puntos(x):
        return round(100 * x / base, 2) if base > 0 else None

    def parte(x):
        return round(100 * x / delta, 1) if parte_ok else None

    V, KK, N = ca["V"], ca["KK"], ca["N"]
    K = ca["K"]
    filas_cat = []
    no_vino = []
    aporte_cat = np.zeros(K, np.int64)
    con_categorias_C = bool((V[C] != 0).any())
    for k in range(K):
        vt, vc = V[T, k], V[C, k]
        if not (vt or vc or N[T, k] or N[C, k] or KK[T, k] or KK[C, k]):
            continue
        vc_aj = round(f * vc)
        ap = round(vt) - vc_aj
        aporte_cat[k] = ap
        # Vino en uno solo de los dos archivos, pesando reglas.PESO_NO_VINO o más de la venta del mes en que vino:
        # no es venta perdida ni ganada (faltó en el archivo o cambió de nombre). Va aparte, en su propia barra,
        # como en la etapa 1 (clientes_vip_gestion.faltantes y sin_comparar).
        falta_en = None
        if vc > 0 and vt <= 0 and vc_tot > 0 and vc >= reglas.PESO_NO_VINO * vc_tot:
            falta_en = mes_txt(a)
        elif vt > 0 and vc <= 0 and con_categorias_C and vt_tot > 0 and vt >= reglas.PESO_NO_VINO * vt_tot:
            falta_en = mes_txt(c)
        if falta_en is not None:
            no_vino.append([_C(k), falta_en, round(vt), round(vc), vc_aj, ap, puntos(ap)])
            continue
        efectos = lmdi((N[T, k], KK[T, k], vt), (N[C, k], f * KK[C, k], f * vc))
        ef = {x["factor"]: x["efecto"] for x in efectos["factores"]} if efectos else None
        filas_cat.append([
            _C(k), round(vt), round(vc), vc_aj, ap, puntos(ap), parte(ap), int(N[T, k]), int(N[C, k]),
            int(round(KK[T, k])), round(f * KK[C, k]),
            ef["clientes"] if ef else None, ef["compras_por_cliente"] if ef else None,
            ef["gasto_por_compra"] if ef else None,
            round(KK[T, k] / N[T, k], 2) if N[T, k] else None, round(f * KK[C, k] / N[C, k], 2) if N[C, k] else None,
            round(vt / KK[T, k]) if KK[T, k] else None, round(vc / KK[C, k]) if KK[C, k] else None,
        ])
    filas_cat.sort(key=lambda x: (x[4], d.nombres.cat_clave[x[0].i]))
    no_vino.sort(key=lambda x: (-abs(x[5]), d.nombres.cat_clave[x[0].i]))
    diferencia = int(llegada - base - aporte_cat.sum())

    # Subcategorías: «exacta» (mismos clientes) si las dos cargas que mandan en cliente_subcategoria son de un mes;
    # si no, «estimada» (la venta de producto_mes, de todos los VIP del archivo; los clientes, los del panel).
    S = len(d.nombres.sub_clave)
    dueno_cs = p["duenos"][CS]
    ex_T, ex_C = cs["exacta"].get(a), cs["exacta"].get(c)
    exacta = (ex_T is not None and ex_C is not None and dueno_cs.get(a) is not None and dueno_cs.get(c) is not None
              and len(p["cargas"][dueno_cs[a]]["meses"]) == 1 and len(p["cargas"][dueno_cs[c]]["meses"]) == 1)
    hay_pm = ar["hay"][T] and C >= 0 and ar["hay"][C]
    hay_cs = cs["hay"][T] and cs["hay"][C]
    subcats: dict
    if exacta or hay_pm:
        if exacta:
            VS_T = np.zeros(S)
            VS_C = np.zeros(S)
            NS_T = np.zeros(S)
            NS_C = np.zeros(S)
            for s, v in ex_T[0].items():
                VS_T[s] = v
            for s, v in ex_C[0].items():
                VS_C[s] = v
            for s, v in ex_T[1].items():
                NS_T[s] = v
            for s, v in ex_C[1].items():
                NS_C[s] = v
            VSC_aj = np.round(f * VS_C)
        else:
            vT, vC = ar["venta"][:, T], ar["venta"][:, C]
            okT, okC = sub_T >= 0, sub_C >= 0
            VS_T = np.bincount(sub_T[okT], weights=vT[okT], minlength=S).astype(np.float64)
            VS_C = np.bincount(sub_C[okC], weights=vC[okC], minlength=S).astype(np.float64)
            # Lo de antes, llevado a los días de ahora artículo por artículo: así bajar a artículo suma exacto.
            VSC_aj = np.bincount(sub_C[okC], weights=np.round(f * vC[okC]), minlength=S)
            NS_T = cs["compradores"][T].astype(np.float64) if hay_cs else None
            NS_C = cs["compradores"][C].astype(np.float64) if hay_cs else None
        filas_sub = []
        aporte_sub_por_cat = np.zeros(K + 1)
        venta_sub_por_cat = np.zeros(K + 1)
        comp_sub_por_cat = np.zeros(K + 1)
        for s in range(S):
            vt, vc_aj = VS_T[s], VSC_aj[s]
            nt = NS_T[s] if NS_T is not None else None
            nc = NS_C[s] if NS_C is not None else None
            if not (vt or VS_C[s] or nt or nc):
                continue
            ap = int(round(vt) - vc_aj)
            kcat = int(cat_de_sub[s])
            aporte_sub_por_cat[kcat] += ap
            venta_sub_por_cat[kcat] += round(vt)
            comp_sub_por_cat[kcat] += vc_aj
            ef = None
            if nt is not None and nc is not None:
                e = lmdi((nt, nt, vt), (nc, nc, vc_aj))
                if e:
                    x = {y["factor"]: y["efecto"] for y in e["factores"]}
                    ef = (x["clientes"], x["gasto_por_compra"] + x["compras_por_cliente"])
            filas_sub.append([_S(s), round(vt), int(vc_aj), ap, puntos(ap), parte(ap),
                              None if nt is None else int(nt), None if nc is None else int(nc),
                              ef[0] if ef else None, ef[1] if ef else None])
        filas_sub.sort(key=lambda x: (x[3], d.nombres.sub_clave[x[0].i]))
        sin_asignar = []
        for k in range(K):
            if not (V[T, k] or V[C, k]):
                continue
            sin_asignar.append([_C(k), int(round(V[T, k]) - venta_sub_por_cat[k]),
                                int(round(f * V[C, k]) - comp_sub_por_cat[k]), int(aporte_cat[k] - aporte_sub_por_cat[k])])
        subcats = {"disponible": True, "fuente": "exacta" if exacta else "estimada",
                   "clientes": "mismos" if exacta else ("panel" if hay_cs else None),
                   "columnas": ["sub", "venta", "venta_comp_por_dia", "aporte", "puntos", "parte", "clientes",
                                "clientes_comp", "ef_clientes", "ef_venta_por_cliente"],
                   "filas": filas_sub,
                   "sin_asignar": {"columnas": ["cat", "venta", "venta_comp_por_dia", "aporte"], "filas": sin_asignar}}
    else:
        falta = c if not (C >= 0 and ar["hay"][C]) else a
        subcats = {"disponible": False,
                   "motivo": f"no disponible: {nombre_mes(falta)} se cargó sin código de artículo"}

    # Artículos: los 15 que más sumaron y los 15 que más restaron, nuevos y dejados (todos los VIP del archivo).
    if hay_pm:
        vT = ar["venta"][:, T]
        vC = ar["venta"][:, C]
        vC_aj = np.round(f * vC).astype(np.int64)
        ap = vT - vC_aj
        mp_C = mp_T

        def art(k, *extra):
            s = int(sub_T[k]) if sub_T[k] >= 0 else int(sub_C[k])
            return [ar["skus"][k], ar["nombre"][k], _C(cat_de_sub[s]) if s >= 0 else None, _S(s) if s >= 0 else None,
                    ar["marca"][k], MP_NOMBRE[int(mp_C[k])], *extra]

        def reclas(k):
            return bool(sub_T[k] >= 0 and sub_C[k] >= 0 and sub_T[k] != sub_C[k])

        def fila_art(k):
            a_ = int(ap[k])
            return art(k, int(vT[k]), int(vC[k]), int(vC_aj[k]), a_, puntos(a_), parte(a_), int(ar["compras"][k, T]),
                       int(ar["compras"][k, C]), None, None, reclas(k))
        skus_arr = np.asarray(ar["skus"], dtype=object)
        movidos = np.flatnonzero(ap != 0)
        orden = movidos[np.lexsort((skus_arr[movidos].astype(str), ap[movidos]))]
        restan = [fila_art(k) for k in orden[:reglas.TOP_ARTICULOS].tolist() if ap[k] < 0]
        orden_s = movidos[np.lexsort((skus_arr[movidos].astype(str), -ap[movidos]))]
        suman = [fila_art(k) for k in orden_s[:reglas.TOP_ARTICULOS].tolist() if ap[k] > 0]
        cobertura = pct(float(vT.sum()), cx.VT[a], 1)
        articulos = {"disponible": True, "cobertura_pct": cobertura,
                     "columnas": ["sku", "producto", "cat", "sub", "marca", "marca_propia", "venta", "venta_comp",
                                  "venta_comp_por_dia", "aporte", "puntos", "parte", "compras", "compras_comp",
                                  "clientes", "clientes_comp", "reclasificado"],
                     "suman": suman, "restan": restan}
        nuevos_ix = np.flatnonzero((vT > 0) & (vC <= 0))
        dejados_ix = np.flatnonzero((vC > 0) & (vT <= 0))
        nuevos_ix = nuevos_ix[np.lexsort((skus_arr[nuevos_ix].astype(str), -vT[nuevos_ix]))]
        dejados_ix = dejados_ix[np.lexsort((skus_arr[dejados_ix].astype(str), -vC[dejados_ix]))]
        meses_12 = list(range(T - 12, T))
        hay_12 = all(m >= 0 and ar["hay"][m] for m in meses_12)
        antes_12 = (ar["venta"][:, max(T - 12, 0):T] > 0).any(1) if hay_12 else None
        nuevos = {"cantidad": int(len(nuevos_ix)), "venta": int(vT[nuevos_ix].sum()),
                  "columnas": ["sku", "producto", "cat", "sub", "marca", "marca_propia", "venta", "compras", "clientes",
                               "sin_venta_12m_antes"],
                  "lista": [art(k, int(vT[k]), int(ar["compras"][k, T]), None,
                                None if antes_12 is None else not bool(antes_12[k]))
                            for k in nuevos_ix[:reglas.TOP_NUEVOS].tolist()]}
        dejados = {"cantidad": int(len(dejados_ix)), "venta_comp": int(vC[dejados_ix].sum()),
                   "venta_comp_por_dia": int(vC_aj[dejados_ix].sum()),
                   "columnas": ["sku", "producto", "cat", "sub", "marca", "marca_propia", "venta_comp", "compras_comp",
                                "clientes_comp"],
                   "lista": [art(k, int(vC[k]), int(ar["compras"][k, C]), None)
                             for k in dejados_ix[:reglas.TOP_NUEVOS].tolist()]}
        cambios = posibles_cambios(nuevos["lista"], dejados["lista"])
        reclasificados = int(((sub_T >= 0) & (sub_C >= 0) & (sub_T != sub_C) & ((vT != 0) | (vC != 0))).sum())
    else:
        motivo = {"disponible": False, "motivo": subcats.get("motivo") or "no disponible: falta el código de artículo"}
        articulos = nuevos = dejados = motivo
        cambios = []
        reclasificados = None

    # El tipo de cliente: los mismos clientes, agrupados por su tipo en T.
    tipo = ca["tipo"]
    panel = panel_del_mes(cx, a)
    vcm = cx.cm["vcm"]
    filas_tipo = []
    for t, nombre_t in enumerate(reglas.TIPOS):
        es = panel & (tipo[:, T] == t)
        v_t, v_c = int(vcm[es, T].sum()), int(vcm[es, C].sum())
        v_c_aj = round(f * v_c)
        filas_tipo.append([nombre_t, int(es.sum()), v_t, v_c_aj, v_t - v_c_aj, variacion_pct(v_t, f * v_c),
                           puntos(v_t - v_c_aj)])
    migracion = np.zeros((len(reglas.TIPOS), len(reglas.TIPOS)), np.int64)
    np.add.at(migracion, (tipo[panel, C], tipo[panel, T]), 1)
    return {
        "disponible": True, "mes": mes_txt(c), "dias": dias(c), "factor_dias": round(f, 4),
        "total": {"venta": llegada, "venta_comp": round(vc_tot), "base": base, "variacion": delta,
                  "variacion_pct": variacion_pct(vt_tot, f * vc_tot), "diferencia_con_el_total": diferencia,
                  "no_vino": int(sum(x[5] for x in no_vino)), "parte_disponible": parte_ok},
        "categorias": {"columnas": ["cat", "venta", "venta_comp", "venta_comp_por_dia", "aporte", "puntos", "parte",
                                    "clientes", "clientes_comp", "compras", "compras_comp_por_dia", "ef_clientes",
                                    "ef_compras_por_cliente", "ef_gasto_por_compra", "compras_por_cliente",
                                    "compras_por_cliente_comp", "gasto_por_compra", "gasto_por_compra_comp"],
                       "filas": filas_cat},
        # Las que vinieron en uno solo de los dos archivos: la cascada las junta en «Vino en un solo archivo»
        # (base + aportes de `categorias` + no_vino + diferencia = la venta del mes).
        "no_vino": {"columnas": ["cat", "falta_en", "venta", "venta_comp", "venta_comp_por_dia", "aporte", "puntos"],
                    "filas": no_vino},
        "subcategorias": subcats,
        "articulos": articulos, "nuevos": nuevos, "dejados": dejados,
        "posibles_cambios_de_codigo": cambios,
        "reclasificados": reclasificados,
        "tipos": {"columnas": ["tipo", "clientes", "venta", "venta_comp_por_dia", "aporte", "variacion_pct", "puntos"],
                  "filas": filas_tipo, "migracion": migracion.tolist()},
    }


def posibles_cambios(nuevos: list, dejados: list) -> list[list[str]]:
    """Pares (nuevo, dejado) de la misma subcategoría con nombres casi iguales: puede ser un cambio de código."""
    try:
        from rapidfuzz import fuzz  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        return []
    pares = []
    for n in nuevos:
        for d in dejados:
            if n[3] is not None and n[3] == d[3] and n[1] and d[1] \
                    and fuzz.token_sort_ratio(n[1], d[1]) >= reglas.PARECIDO_CODIGO:
                pares.append([n[0], d[0]])
    return pares


def dejadas_descubiertas(cx: Contexto, a: int, nombre_cat, que: str) -> dict:
    ca = cx.ca
    x = ca["dd"][a][que]
    if x is None or "falta" in x:
        falta = (x or {}).get("falta") or []
        return {"disponible": False, "motivo": "no disponible: falta " + ", ".join(nombre_mes(m) for m in falta[:3])
                + (" y otros" if len(falta) > 3 else "") if falta else "no disponible"}
    T = a - cx.d.B0
    plata, clientes = x["plata"], x["clientes"]
    filas = []
    for k in np.argsort(-clientes, kind="stable").tolist():
        if not clientes[k]:
            continue
        por_tipo = x["por_tipo"][k].tolist()
        por_estado = x["por_estado"][k].tolist()
        filas.append([_C(k), int(clientes[k]), round(float(plata[k])), por_tipo, por_estado,
                      reglas.accion_de(cx.d.nombres.cat_clave[k], nombre_cat(k))])
    r = cx.cs["por_T"].get(T)
    clave_sub = "dejadas" if que == "dejadas" else "descubiertas"
    hay_cs = cx.cs["hay"]
    ventana = range(T - 11, T + 1) if que == "dejadas" else range(T - 12, T + 1)
    if r is not None and all(m >= 0 and hay_cs[m] for m in ventana):
        v = r[clave_sub]
        top = [s for s in np.argsort(-v, kind="stable").tolist()[:reglas.TOP_SUBCATEGORIAS_DEJADAS] if v[s]]
        subs = {"disponible": True, "columnas": ["sub", "clientes"], "filas": [[_S(s), int(v[s])] for s in top]}
    else:
        subs = {"disponible": False, "motivo": "no disponible: faltan meses de subcategorías"}
    if que == "dejadas":
        regla = (f"Compraron la categoría entre {nombre_mes(a - 11)} y {nombre_mes(a - 3)} y no la compraron de "
                 f"{nombre_mes(a - 2)} a {nombre_mes(a)}.")
        columnas = ["cat", "clientes", "venta_trimestral", "por_tipo", "por_estado", "accion"]
    else:
        regla = (f"Compraron la categoría en {nombre_mes(a)} y no la habían comprado de {nombre_mes(a - 12)} a "
                 f"{nombre_mes(a - 1)}.")
        columnas = ["cat", "clientes", "venta_trimestral_estimada", "por_tipo", "por_estado", "accion"]
    return {"disponible": True, "regla": regla, "columnas": columnas, "filas": filas, "subcategorias": subs}


def alerta(cx: Contexto, a: int, sub_T, cat_de_sub) -> dict:
    d, cs, ar = cx.d, cx.cs, cx.ar
    T = a - d.B0
    hay_cs = cs["hay"]
    if T < 11 or not all(hay_cs[m] for m in range(T - 11, T + 1)):
        falta = [d.B0 + m for m in range(T - 11, T + 1) if m < 0 or not hay_cs[m]]
        return {"disponible": False, "motivo": "no disponible: hacen falta los 12 meses de subcategorías hasta este"
                + (f" (falta {nombre_mes(falta[0])})" if falta else "")}
    base = cx.ca["base_alerta"].get(a)
    r = cs["por_T"][T]
    comp = cs["compradores"]
    desde = max(T - 23, 0)
    hay_12 = T >= 12 and hay_cs[T - 12]
    hay_hab = T >= 12 and all(hay_cs[m] for m in range(T - 12, T))
    filas = []
    for s in range(len(r["regulares"])):
        reg = int(r["regulares"][s])
        if not reg or not base:
            continue
        parte = reg / base
        if parte < reglas.UMBRAL_ALERTA:
            continue
        ahora = int(comp[T, s])
        antes = int(comp[T - 12, s]) if hay_12 else None
        # La compran casi todos todos los meses y este mes nadie: no vino en el archivo del mes (o vino con otro
        # nombre, de categoría o de subcategoría). No es una caída de 100%: no se marca la alerta y se avisa.
        no_vino = ahora == 0
        var = None if no_vino else variacion_pct(ahora, antes)
        serie = [int(comp[m, s]) if m >= 0 and hay_cs[m] else None for m in range(T - 23, T + 1)]
        filas.append([_S(s), reg, round(parte, 4), ahora, antes, var, int(r["habituales"][s]) if hay_hab else None,
                      bool(var is not None and var <= reglas.CAIDA_ALERTA), serie, no_vino])
    filas.sort(key=lambda x: (-x[2], d.nombres.cat_clave[d.nombres.sub_cat[x[0].i]], d.nombres.sub_clave[x[0].i]))
    filas = filas[:reglas.TOP_ALERTA]
    # Por artículo (parcial: compras, no clientes).
    hay_pm = ar["hay"]
    if all(m >= 0 and hay_pm[m] for m in range(T - 11, T + 1)):
        meses_con = (ar["venta"][:, T - 11:T + 1] > 0).sum(1)
        cand = np.flatnonzero(meses_con >= reglas.MESES_REGULAR)
        skus_arr = np.asarray(ar["skus"], dtype=object)
        cand = cand[np.lexsort((skus_arr[cand].astype(str), -ar["compras"][cand, T]))][:reglas.TOP_ALERTA]
        arts = []
        for k in cand.tolist():
            s = int(sub_T[k])
            ahora = int(ar["compras"][k, T])
            antes = int(ar["compras"][k, T - 12]) if T >= 12 and hay_pm[T - 12] else None
            arts.append([ar["skus"][k], ar["nombre"][k], _C(cat_de_sub[s]) if s >= 0 else None, _S(s) if s >= 0 else None,
                         int(meses_con[k]), ahora, antes, variacion_pct(ahora, antes),
                         [int(ar["compras"][k, m]) if m >= 0 and hay_pm[m] else None for m in range(T - 23, T + 1)]])
        articulos = {"disponible": True, "medida": "compras",
                     "columnas": ["sku", "producto", "cat", "sub", "meses_con_venta", "compras", "compras_anio_anterior",
                                  "variacion_pct", "serie"], "filas": arts}
    else:
        articulos = {"disponible": False, "motivo": "no disponible: hacen falta los 12 meses con código de artículo"}
    return {"disponible": True, "desde": mes_txt(d.B0 + desde), "serie_desde": mes_txt(a - 23), "base_clientes": base,
            "subcategorias": {"columnas": ["sub", "regulares", "parte", "compradores", "compradores_anio_anterior",
                                           "variacion_pct", "habituales_sin_compra", "alerta", "serie", "no_vino"],
                              "filas": filas},
            "articulos": articulos}


def donde(cx: Contexto, a: int, cache_cat: dict, cat_de_sub) -> dict:
    d, cs, ar = cx.d, cx.cs, cx.ar
    B0 = d.B0
    T = a - B0
    if not ar["hay"][T]:
        return {"disponible": False, "motivo": f"no disponible: {nombre_mes(a)} se cargó sin código de artículo"}
    S = len(d.nombres.sub_clave)
    K = len(d.nombres.cat_clave)
    fte_pm = d.plan["fuente"][PM]

    def venta_sub(m):
        s = catalogo_del_mes(B0 + m, ar, fte_pm, cache_cat)
        ok = s >= 0
        return np.bincount(s[ok], weights=ar["venta"][ok, m], minlength=S)

    def ventana(lo, hi):
        if lo < 0 or not all(ar["hay"][m] for m in range(lo, hi + 1)):
            return None
        return sum(venta_sub(m) for m in range(lo, hi + 1))

    vm = venta_sub(T)
    v3, v3a = ventana(T - 2, T), ventana(T - 5, T - 3)
    hay_cs = cs["hay"]
    con_cs_3 = T >= 2 and all(hay_cs[m] for m in range(T - 2, T + 1))
    dias3 = sum(dias(a - j) for j in range(3))
    dias3a = sum(dias(a - j) for j in range(3, 6))
    dim: dict[str, int] = {}
    for v, x in cx.dims.get(a, {}).items():
        dim[clave(v)] = dim.get(clave(v), 0) + x
    venta_cat = np.array([dim.get(d.nombres.cat_clave[k], cx.ca["V"][T, k] if k < cx.ca["K"] else 0) for k in range(K)],
                         np.float64)
    filas = []
    for s in range(S):
        if not (vm[s] or (v3 is not None and v3[s])):
            continue
        k = int(cat_de_sub[s])
        contra = None
        if v3 is not None and v3a is not None and v3a[s] > 0:
            contra = round(100 * ((v3[s] / dias3) / (v3a[s] / dias3a) - 1), 1)
        filas.append([_S(s), round(vm[s]), pct(vm[s], venta_cat[k]) if venta_cat[k] > 0 else None,
                      int(cs["compradores"][T, s]) if hay_cs[T] else None,
                      round(v3[s]) if v3 is not None else None,
                      None,  # se completa abajo (clientes_3m)
                      round(v3a[s]) if v3a is not None else None, contra])
    r = cs["por_T"].get(T)
    for f_ in filas:
        f_[5] = int(r["clientes_3m"][f_[0].i]) if (r is not None and con_cs_3) else None
    filas.sort(key=lambda x: (d.nombres.cat_clave[int(cat_de_sub[x[0].i])], -x[1], d.nombres.sub_clave[x[0].i]))
    suma = np.bincount(np.asarray(cat_de_sub, np.int64), weights=vm, minlength=K)
    categorias = [[_C(k), round(venta_cat[k]), round(venta_cat[k] - suma[k])] for k in range(K)
                  if venta_cat[k] or suma[k]]
    categorias.sort(key=lambda x: d.nombres.cat_clave[x[0].i])
    motivo = None
    if v3 is None or v3a is None:
        motivo = "Sin los 3 meses enteros con código de artículo, la ventana no se suma (no se muestra una ventana a medias)."
    return {"disponible": True, "ventanas": {"3m": v3 is not None, "3m_antes": v3a is not None},
            "motivo_ventanas": motivo,
            "categorias": {"columnas": ["cat", "venta_mes", "sin_subcategoria_mes"], "filas": categorias},
            "columnas": ["sub", "venta_mes", "parte", "clientes_mes", "venta_3m", "clientes_3m", "venta_3m_antes",
                         "contra_3m_antes"],
            "filas": filas}


def tipos_del_mes(cx: Contexto, a: int) -> dict:
    T = a - cx.d.B0
    tipo = cx.ca["tipo"][:, T]
    panel = panel_del_mes(cx, a)
    vT = cx.cm["vcm"][:, T]
    estado = cx.estados[a]
    total_cli = int(panel.sum())
    VT = cx.VT.get(a) or 0
    filas = []
    for t, nombre_t in enumerate(reglas.TIPOS):
        es = panel & (tipo == t)
        v = int(vT[es].sum())
        filas.append([nombre_t, int(es.sum()), pct(int(es.sum()), total_cli), v, pct(v, VT)])
    nt, ne = len(reglas.TIPOS) - 1, len(reglas.ESTADOS)
    cli = np.zeros((nt, ne), np.int64)
    ven = np.zeros((nt, ne), np.int64)
    sel = panel & (tipo < nt)
    np.add.at(cli, (tipo[sel], estado[sel]), 1)
    np.add.at(ven, (tipo[sel], estado[sel]), vT[sel])
    return {"disponible": True, "meses_de_la_ventana": int(cx.ca["meses_tipo"][T]), "tipos": reglas.TIPOS,
            "columnas": ["tipo", "clientes", "parte_de_los_clientes", "venta", "peso_en_la_venta"], "filas": filas,
            "estados": reglas.ESTADOS, "por_estado": {"clientes": cli.tolist(), "venta": ven.tolist()}}


def informe_del_mes(cx: Contexto, a: int) -> dict:
    d, p, ca, ar = cx.d, cx.d.plan, cx.ca, cx.ar
    B0 = d.B0
    T = a - B0
    elegibles = _elegibles(p, a)
    K, S = len(d.nombres.cat_clave), len(d.nombres.sub_clave)
    nombres_cat = [Nombres.elegir(d.nombres.cat_crudos[k], elegibles) or d.nombres.cat_clave[k] for k in range(K)]
    nombres_sub = [Nombres.elegir(d.nombres.sub_crudos[s], elegibles) or d.nombres.sub_clave[s] for s in range(S)]
    grupos = [reglas.grupo_de(k) for k in d.nombres.cat_clave]
    cat_de_sub = np.asarray(d.nombres.sub_cat, np.int64)
    fte_pm = p["fuente"][PM]
    vacio = np.full(ar["NS"], -1, np.int32)
    sub_T = catalogo_del_mes(a, ar, fte_pm, cx.cache_cat) if ar["hay"][T] else vacio
    mp_T = marca_propia_del_mes(a, ar, fte_pm, cx.cache_cat)
    comparaciones = {}
    for nombre, c in (("mes_anterior", a - 1), ("anio_anterior", a - 12)):
        C = c - B0
        sub_C = catalogo_del_mes(c, ar, fte_pm, cx.cache_cat) if C >= 0 and ar["hay"][C] else vacio
        comparaciones[nombre] = comparacion(cx, a, c, sub_T, sub_C, mp_T, cat_de_sub, nombre)

    def nombre_cat(k):
        return nombres_cat[k]

    dejadas = dejadas_descubiertas(cx, a, nombre_cat, "dejadas")
    descubiertas = dejadas_descubiertas(cx, a, nombre_cat, "descubiertas")
    # La calidad de este mes.
    juntadas = [sorted({n for n, cs_ in d.nombres.cat_crudos[k].items() if cs_ & elegibles})
                for k in range(K)]
    juntadas = [x for x in juntadas if len(x) > 1]
    cobertura = pct(float(ar["venta"][:, T].sum()), cx.VT.get(a), 1) if ar["hay"][T] else None
    sin_cat = (sub_T < 0) & (ar["venta"][:, T] != 0) if ar["hay"][T] else np.zeros(ar["NS"], bool)
    dn = p["duenos"]
    distintas = sorted(mes_txt(m) for m in {a, a - 1, a - 12}
                       if m in dn[CMC] and len({dn[t].get(m) for t in (CMC, CS, PM) if dn[t].get(m) is not None}) > 1)
    dim_total = sum(cx.dims.get(a, {}).values())
    diferencia_dim = round(100 * (float(ca["V"][T].sum()) - dim_total) / dim_total, 2) if dim_total else None
    # Los que entraron y salieron entre los dos años (para «puede haber cambiado la lista VIP»).
    vcm, pres = cx.cm["vcm"], cx.cm["pres"]
    entraron = salieron = None
    if T >= 23:
        compro_ahora = ((vcm[:, T - 11:T + 1] > 0) & pres[:, T - 11:T + 1]).any(1)
        compro_antes = ((vcm[:, T - 23:T - 11] > 0) & pres[:, T - 23:T - 11]).any(1)
        panel = panel_del_mes(cx, a)
        entraron = int((compro_ahora & ~compro_antes & panel).sum())
        salieron = int((~compro_ahora & compro_antes & panel).sum())
    cortadas = [c for c in p.get("cortadas", []) if any(a - 23 <= lector.mes_abs(m) <= a
                                                         for m in p["cargas"][c]["meses"])]
    al = alerta(cx, a, sub_T, cat_de_sub)
    # Lo que la compran casi todos y no vino en el archivo del mes (puede haber cambiado de nombre).
    no_vinieron = [f"{nombres_cat[d.nombres.sub_cat[x[0].i]]} › {nombres_sub[x[0].i]}"
                   for x in (al["subcategorias"]["filas"] if al.get("disponible") else []) if x[-1]]
    calidad = {
        "cobertura_articulos_pct": cobertura,
        "sin_catalogo": {"articulos": int(sin_cat.sum()), "venta": int(ar["venta"][sin_cat, T].sum()) if ar["hay"][T] else 0},
        "reclasificados": {n: comparaciones[n].get("reclasificados") for n in comparaciones},
        "categorias_juntadas": juntadas,
        "otras_en": [mes_txt(m) for m in ca["otras"] if a - 23 <= m <= a],
        "cargas_cortadas": cortadas, "tablas_de_distinta_carga": distintas,
        "diferencia_con_dimension_pct": diferencia_dim,
        "clientes_que_entraron": entraron, "clientes_que_salieron": salieron,
        "alerta_no_vinieron": no_vinieron,
    }
    panel_n = int(panel_del_mes(cx, a).sum())
    avisos = []
    for nombre in ("anio_anterior", "mes_anterior"):
        comp = comparaciones[nombre]
        if comp.get("disponible") and comp["total"]["base"] > 0 and \
                abs(comp["total"]["diferencia_con_el_total"]) > reglas.DIFERENCIA_MAXIMA * comp["total"]["base"]:
            avisos.append(f"Contra {nombre_mes(lector.mes_abs(comp['mes']))}, las categorías del detalle no suman la venta "
                          f"del mes: la diferencia es de $ {abs(comp['total']['diferencia_con_el_total']):,}".replace(",", ".")
                          + " (barra «Diferencia con el total del mes»).")
        if comp.get("disponible") and comp["no_vino"]["filas"]:
            solas = [f"{nombres_cat[x[0].i]} (no vino en el de {nombre_mes(lector.mes_abs(x[1]))})"
                     for x in comp["no_vino"]["filas"]]
            avisos.append(f"Contra {nombre_mes(lector.mes_abs(comp['mes']))}, vinieron en un solo archivo (puede ser un "
                          f"cambio de nombre): {'; '.join(solas[:4])}{' y otras' if len(solas) > 4 else ''}. No se "
                          "cuentan como venta perdida ni ganada: van aparte en la cascada.")
    if no_vinieron:
        avisos.append(f"No vinieron en el archivo de {nombre_mes(a)} (puede ser un cambio de nombre) y casi todos los VIP "
                      f"las compran todos los meses: {'; '.join(no_vinieron[:4])}{' y otras' if len(no_vinieron) > 4 else ''}."
                      " No se marcan como alerta.")
    if diferencia_dim is not None and abs(diferencia_dim) > 100 * reglas.DIFERENCIA_MAXIMA:
        avisos.append(f"Las categorías del detalle difieren {abs(diferencia_dim):.1f}% de las del resumen del mes.".replace(".", ","))
    if calidad["otras_en"]:
        avisos.append("Hay meses con la categoría «Otras» (archivos de más de 63 categorías): cambia de contenido "
                      "entre archivos.")
    if cortadas:
        avisos.append("Hay una carga cortada a la mitad en estos meses: lo que llegó a subir pisó la venta de esos meses.")
    if entraron is not None and panel_n and max(entraron, salieron) > reglas.LISTA_DISTINTA * panel_n:
        avisos.append("Puede haber cambiado la lista VIP: la comparación contra el año anterior mezcla listas "
                      f"({entraron} clientes compraron solo en los últimos 12 meses y {salieron} solo en los 12 de antes).")
    if juntadas:
        avisos.append("Algunas categorías vinieron con el nombre escrito distinto y se juntaron: "
                      + "; ".join(" = ".join(x) for x in juntadas[:4]) + ".")
    fuentes = {t: {mes_txt(m): dn[t][m] for m in sorted({a, a - 1, a - 12}) if m in dn[t]} for t in (CMC, CS, PM)}
    inf = {
        "v": 1, "version": reglas.VERSION, "mes": mes_txt(a), "dias": dias(a), "huella": p["huellas"][a],
        "calculado": cx.calculado, "corrida": cx.corrida,
        "panel": {"regla": REGLA_PANEL, "clientes": panel_n, "excluidos": cx.excluidos},
        "fuentes": fuentes,
        "reglas": reglas.reglas_para_la_pantalla([nombres_cat[k] for k in range(K) if grupos[k] == reglas.SIN_GRUPO
                                                  and ca["V"][max(T - 11, 0):T + 1, k].any()] if K <= ca["K"] else []),
        "categorias": [], "subcategorias": [],
        "comparaciones": {n: {k: v for k, v in c.items() if k != "reclasificados"} for n, c in comparaciones.items()},
        "tipos": tipos_del_mes(cx, a), "dejadas": dejadas, "descubiertas": descubiertas,
        "alerta": al, "donde": donde(cx, a, cx.cache_cat, cat_de_sub),
        "avisos": avisos, "calidad": calidad,
    }
    _reindexar(inf, d.nombres, nombres_cat, nombres_sub)
    return inf


# ---------------------------------------------------------------------------
# Los cortes, el catálogo y el diccionario
# ---------------------------------------------------------------------------

def cortes_y_catalogo(cx: Contexto) -> tuple[dict[int, bytes], dict[str, bytes], bytes]:
    d, p, ar = cx.d, cx.d.plan, cx.ar
    B0 = d.B0
    S, K = len(d.nombres.sub_clave), len(d.nombres.cat_clave)
    fte_pm = p["fuente"][PM]
    ultimo = p["ultimo"]
    meses = [a for a in sorted(fte_pm) if a > ultimo - reglas.RETENCION_CORTES]
    # Los códigos de artículo se numeran en cada corrida por (categoría, subcategoría, sku) del catálogo más nuevo:
    # dentro de cada subcategoría quedan seguidos y las diferencias son chicas.
    sub_nuevo = catalogo_del_mes(ultimo, ar, fte_pm, cx.cache_cat) if ar["NS"] else np.zeros(0, np.int32)
    orden_sub = np.argsort(np.array([f"{d.nombres.cat_clave[d.nombres.sub_cat[s]]}\x00{d.nombres.sub_clave[s]}"
                                     for s in range(S)], dtype=object), kind="stable") if S else np.zeros(0, np.int64)
    rango_sub = np.empty(S + 1, np.int64)
    rango_sub[orden_sub] = np.arange(S)
    rango_sub[S] = S
    pos = np.where(sub_nuevo >= 0, sub_nuevo, S)
    skus_arr = np.asarray(ar["skus"], dtype=object).astype(str)
    orden = np.lexsort((skus_arr, rango_sub[pos])) if ar["NS"] else np.zeros(0, np.int64)
    codigo = np.empty(ar["NS"], np.int64)
    codigo[orden] = np.arange(ar["NS"])
    cortes = {}
    en_categoria: dict[int, set[int]] = {}
    for a in meses:
        m = a - B0
        sub_m = catalogo_del_mes(a, ar, fte_pm, cx.cache_cat)
        ix = np.flatnonzero((ar["venta"][:, m] != 0) | (ar["compras"][:, m] != 0))
        ranura = np.where(sub_m[ix] >= 0, sub_m[ix], S).astype(np.int64)
        cod = codigo[ix]
        o = np.lexsort((cod, ranura))
        ix, ranura, cod = ix[o], ranura[o], cod[o]
        comienzos = np.searchsorted(ranura, np.arange(S + 2)).astype(np.int32)
        delta = np.diff(cod, prepend=0)
        primeros = comienzos[:-1][comienzos[:-1] < len(cod)]
        delta[primeros] = cod[primeros]
        cuerpo = b"".join([
            np.array([FORMATO_CORTE, S + 1, len(ix), 0], "<i4").tobytes(), comienzos.astype("<i4").tobytes(),
            delta.astype("<i4").tobytes(), np.clip(ar["venta"][ix, m], -2**31, 2**31 - 1).astype("<i4").tobytes(),
            ar["compras"][ix, m].astype("<i4").tobytes(),
            np.clip(np.round(ar["unid"][ix, m].astype(np.float64) * 100), -2**31, 2**31 - 1).astype("<i4").tobytes()])
        cortes[a] = gz(cuerpo)
        con = ranura < S
        for k_, c_ in zip(np.asarray(d.nombres.sub_cat, np.int64)[ranura[con]].tolist() if S else [], ix[con].tolist()):
            en_categoria.setdefault(k_, set()).add(c_)
    mp_nuevo = marca_propia_del_mes(ultimo, ar, fte_pm, cx.cache_cat)
    catalogos = {}
    for k, arts in en_categoria.items():
        filas = [[int(codigo[c]), ar["skus"][c], ar["nombre"][c], ar["marca"][c], MP_NOMBRE[int(mp_nuevo[c])]]
                 for c in sorted(arts, key=lambda c: int(codigo[c]))]
        catalogos[d.nombres.cat_clave[k]] = gz(a_json(filas))
    todas = {c for d_ in p["duenos"].values() for c in d_.values()}
    nombres_cat = [Nombres.elegir(d.nombres.cat_crudos[k], todas) or d.nombres.cat_clave[k] for k in range(K)]
    nombres_sub = [Nombres.elegir(d.nombres.sub_crudos[s], todas) or d.nombres.sub_clave[s] for s in range(S)]
    diccionario = {
        "categorias": [[d.nombres.cat_clave[k], nombres_cat[k]] for k in range(K)],
        "subcategorias": [[int(d.nombres.sub_cat[s]), d.nombres.sub_clave[s], nombres_sub[s]] for s in range(S)],
        "meses": {mes_txt(a): {"venta_total": int(cx.VT.get(a, 0)), "dias": dias(a)} for a in meses},
        "calculado": cx.calculado, "corrida": cx.corrida,
    }
    return cortes, catalogos, gz(a_json(diccionario))


# ---------------------------------------------------------------------------
# Todo junto
# ---------------------------------------------------------------------------

async def calcular(plan: dict, fuente, *, excluidos=(), corrida: int = 0, calculado: str = "",
                   med: Medidor | None = None) -> dict:
    """Lee el detalle según el plan y devuelve lo que hay que guardar:
    {"filas": [(clave, mes | None, bloque, datos gzip, huella)], "perfiles": [(mes, datos gzip, huella, clientes)],
    "resumen": {...}}. Las filas «informe» y «cubo» son de los meses rearmados; los perfiles, también (etapa 3)."""
    med = med or Medidor()
    d = Datos(plan=plan, B0=plan["base"], M=plan["M"])
    excluidos = tuple(sorted(int(x) for x in excluidos))
    cm = await fase_cliente_mes(d, fuente, excluidos)
    # Etapa 6: el sexo y el año de nacimiento (una fuente de antes, o sin la tabla, no los tiene).
    cm["personas"] = await fuente.personas() if hasattr(fuente, "personas") else None
    primer = await fuente.primer_mes()
    primer_mes = primer if primer is not None else plan["primero"]
    med.fase("0 vip_cliente_mes")
    ca = await fase_categorias(d, fuente, cm, med, primer_mes)
    estados = cm["estados"]
    # La etapa 5: los estados mes a mes y los días de cada mes rearmado (chicos: van ya a la lista de lo que se guarda).
    filas5 = await bloques_de_estados(d, fuente, cm, ca["paneles_p"], primer_mes)
    filas5 += await bloques_de_dias(d, fuente)
    del ca["paneles_p"]
    med.fase("1f estados mes a mes y días (etapa 5)")
    cs = await fase_subcategorias(d, fuente, cm, ca, med)
    ar = await fase_articulos(d, fuente, med)
    # Etapa 6 (#16): el catálogo de marca propia completa lo que las cargas dicen «Sin dato».
    catalogo_mp = await fuente.marca_propia() if hasattr(fuente, "marca_propia") else {}
    ar["mp_catalogo"] = (np.fromiter(({True: 0, False: 1}.get(catalogo_mp.get(s), -1) for s in ar["skus"]), np.int8,
                                     len(ar["skus"])) if catalogo_mp else None)
    VT = await fuente.totales_por_mes(excluidos)
    dims = await fuente.dimension_categoria(plan["objetivo"])
    # El margen del mes (de la etapa 1, por categoría) de cada mes rearmado y de sus dos comparaciones: dice si el
    # archivo de un mes traía el margen aunque no se haya guardado por artículo (una carga de antes de la etapa 5).
    meses_margen = sorted({x for a in plan["objetivo"] for x in (a, a - 1, a - 12)})
    margen_dim = await fuente.margen_por_mes(meses_margen) if hasattr(fuente, "margen_por_mes") else {}
    cx = Contexto(d=d, cm=cm, ca=ca, cs=cs, ar=ar, VT=VT, dims=dims, primer_mes=primer_mes, calculado=calculado,
                  corrida=corrida, excluidos=len(excluidos), estados=estados)
    # Las subcategorías que aparecieron recién en el catálogo (sin clientes en cliente_subcategoria): en cero.
    S = len(d.nombres.sub_clave)
    cs["compradores"] = np.pad(cs["compradores"], ((0, 0), (0, S - cs["compradores"].shape[1])))
    for r in cs["por_T"].values():
        for k in list(r):
            r[k] = np.pad(r[k], (0, S - len(r[k])))
    K = len(d.nombres.cat_clave)
    if K > ca["K"]:  # categorías que están solo en el catálogo
        extra = K - ca["K"]
        for k in ("V", "KK", "N"):
            ca[k] = np.pad(ca[k], ((0, 0), (0, extra)))
        for a, x in ca["dd"].items():
            for q in ("dejadas", "descubiertas"):
                if x[q] and "clientes" in x[q]:
                    for k in ("clientes", "plata"):
                        x[q][k] = np.pad(x[q][k], (0, extra))
                    for k in ("por_tipo", "por_estado"):
                        x[q][k] = np.pad(x[q][k], ((0, extra), (0, 0)))
        ca["K"] = K
    filas = list(filas5)
    del filas5
    apartado = ca.pop("apartado")
    opo = ca.pop("opo", None)
    for a in plan["objetivo"]:
        inf = informe_del_mes(cx, a)
        filas.append((f"informe:{mes_txt(a)}", fecha(a), "informe", gz(a_json(inf)), plan["huellas"][a]))
        filas.append((f"margen:{mes_txt(a)}", fecha(a), "margen", gz(a_json(bloque_de_margen(cx, a, margen_dim))),
                      plan["huellas"][a]))
    if opo is not None:
        nombres_opo(cx, opo)
    del ar["margen"], ar["okm"]
    n_perfiles = cm.pop("perfiles")
    med.fase("4a informes y margen armados")
    cortes, catalogos, diccionario = cortes_y_catalogo(cx)
    for a, blob in cortes.items():
        filas.append((f"articulos:{mes_txt(a)}", fecha(a), "articulos", blob, plan["huella"]))
    for k, blob in catalogos.items():
        filas.append((f"catalogo:{k}", None, "catalogo", blob, plan["huella"]))
    filas.append(("diccionario", None, "diccionario", diccionario, plan["huella"]))
    d.avisos_lectura["partes_camino_seguro"] = d.lentas[0]
    calidad = {
        "huella": plan["huella"], "version": reglas.VERSION, "calculado": calculado, "corrida": corrida,
        "meses_rearmados": [mes_txt(a) for a in plan["objetivo"]],
        "duenos": {t: {mes_txt(m): c for m, c in sorted(x.items())} for t, x in plan["duenos"].items()},
        "cargas_leidas": {t: v for t, v in plan["usadas"].items()},
        "cargas_cortadas": plan.get("cortadas", []), "cargas_largas": plan.get("largas", []),
        "avisos_de_lectura": d.avisos_lectura,
        "categorias": K, "subcategorias": S, "articulos": ar["NS"], "clientes": int((~cm["excl"]).sum()),
        # Etapa 6: sobre cuántos de los clientes del último mes hay sexo y edad, y cuántas fechas raras.
        "persona": cm.get("calidad_persona"),
        # Y qué parte de la venta VIP por artículo del último mes tiene la marca propia, antes y después del catálogo.
        "marca_propia": cobertura_marca_propia(cx, plan["ultimo"], len(catalogo_mp)),
    }
    filas.append(("calidad", None, "calidad", gz(a_json(calidad)), plan["huella"]))
    med.fase("4b cortes, catálogo y diccionario")
    # Lo de la etapa 3, de vuelta del archivo temporal, con los arreglos grandes ya soltados.
    clientes, articulos = int(len(cm["ids"])), ar["NS"]
    del cx, cs, ar
    ca.clear()
    cm.clear()
    gc.collect()
    oportunidades = []
    try:
        perfiles = [(fecha(a), apartado.sacar(("perfil", a)), plan["huellas"][a], n)
                    for a, n in sorted(n_perfiles.items())]
        for a in plan["objetivo"]:
            filas.append((f"cubo:{mes_txt(a)}", fecha(a), "cubo", apartado.sacar(("cubo", a)), plan["huellas"][a]))
        # 5. Las oportunidades del último mes (etapa 5), con lo que quedó en el archivo temporal.
        if opo is not None:
            for k in ("V12", "V9", "V12b", "B", "SB12p", "SBTp", "SBbp"):
                opo[k] = apartado.sacar_arreglo(opo[k])
            a = plan["ultimo"]
            # Con la huella propia del mes (sin la ventana ni los costos): así un rearmado que no cambia el mes no
            # borra las de los 2 meses anteriores (ver jobs/vip_resumenes.guardar).
            propia = (plan.get("propias") or plan["huellas"])[a]
            opo["mes"], opo["huella"] = mes_txt(a), propia
            blob, bloque_o, n_o = e5.oportunidades(opo)
            del opo
            bloque_o["armado"] = calculado
            oportunidades.append((fecha(a), blob, propia, n_o))
            filas.append((f"oportunidades:{mes_txt(a)}", fecha(a), "oportunidades", gz(a_json(bloque_o)), propia))
            del blob, bloque_o
            med.fase("5 oportunidades del último mes")
    finally:
        apartado.cerrar()
    quizas_fallar("antes_de_guardar")
    return {"filas": filas, "perfiles": perfiles, "oportunidades": oportunidades,
            "resumen": {"meses": [mes_txt(a) for a in plan["objetivo"]],
                        "bytes": sum(len(f[3]) for f in filas) + sum(len(x[1]) for x in perfiles)
                        + sum(len(x[1]) for x in oportunidades), "filas": len(filas),
                        "bytes_oportunidades": sum(len(x[1]) for x in oportunidades),
                        "bytes_cubos": sum(len(f[3]) for f in filas if f[2] == "cubo"),
                        "bytes_perfiles": sum(len(x[1]) for x in perfiles),
                        "categorias": K, "subcategorias": S, "articulos": articulos,
                        "clientes": clientes, "avisos_de_lectura": d.avisos_lectura}}


# ---------------------------------------------------------------------------
# La etapa 5: estados mes a mes, días, margen por artículo y los nombres de las oportunidades
# ---------------------------------------------------------------------------

def _del_perfil(blob: bytes) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(ids, estado, venta de 12 meses) del perfil guardado de un mes (vip_cliente_perfil)."""
    p = pf_.leer_perfil(blob)
    return (np.array(p.ids, np.int64), np.array(p.estado, np.uint8), np.array(p.venta_12m, np.int64))


async def bloques_de_estados(d: Datos, fuente, cm: dict, paneles_p: dict[int, np.ndarray],
                             primer_mes: int | None = None) -> list[tuple]:
    """Los bloques «estados:AAAA-MM» de los meses rearmados (etapa5.bloque_estados). Cómo estaba cada cliente: en los
    meses que se rearman, lo de esta corrida (el mismo estado que va al perfil); en los de antes, el perfil guardado
    (vip_cliente_perfil), que se armó con la misma regla (todos los clientes cargados hasta ese mes: desde el
    28/12/2026 nadie «sale de la lista» por dejar de comprar; queda «Perdido»). Las transiciones de los meses sin 6
    meses cargados antes (desde `primer_mes`, el primero de vip_cliente_mes) no entran en P."""
    p, B0 = d.plan, d.B0
    objetivo = list(p["objetivo"])
    if not objetivo:
        return []
    necesarios: set[int] = set()
    for a in objetivo:
        necesarios |= set(range(a - reglas.MATRICES - reglas.PRUEBA_ESTADOS, a + 1))
    ids = cm["ids"]
    orden = np.argsort(ids, kind="stable")
    ids_ord = ids[orden]
    vcm = cm["vcm"]
    por_mes: dict[int, tuple] = {}
    for a in sorted(necesarios & set(objetivo)):
        panel = paneles_p.get(a)
        if panel is None:
            continue
        sel = np.flatnonzero(panel)
        o = sel[np.argsort(ids[sel], kind="stable")]
        T = a - B0
        por_mes[a] = (ids[o].astype(np.int64), cm["estados"][a][o].astype(np.uint8),
                      vcm[o, max(T - 11, 0):T + 1].sum(1).astype(np.int64))
    faltan = sorted(necesarios - set(objetivo))
    if faltan and hasattr(fuente, "perfiles"):
        for a, blob in (await fuente.perfiles(faltan)).items():
            try:
                por_mes[a] = _del_perfil(blob)
            except (pf_.FormatoDesconocido, ValueError, KeyError):
                continue

    def venta(a: int, ids_q: np.ndarray) -> np.ndarray | None:
        m = a - B0
        if not (0 <= m < d.M) or not len(ids_ord):
            return None
        pos = np.minimum(np.searchsorted(ids_ord, ids_q), len(ids_ord) - 1)
        ok = ids_ord[pos] == ids_q
        salida = np.zeros(len(ids_q), np.float64)
        salida[ok] = vcm[orden[pos[ok]], m]
        return salida
    filas = []
    matrices: dict = {}
    for a in objetivo:
        b = e5.bloque_estados(a, por_mes, venta, matrices,
                              desde=None if primer_mes is None else primer_mes + e5.MESES_PARA_EL_ESTADO)
        b["version"] = reglas.VERSION
        filas.append((f"estados:{mes_txt(a)}", fecha(a), "estados", gz(a_json(b)), p["huellas"][a]))
    return filas


async def bloques_de_dias(d: Datos, fuente) -> list[tuple]:
    """Los bloques «dias:AAAA-MM» de los meses rearmados (dias.py), con la venta de cada día (vip_dia), de cada día y
    canal (vip_dia_canal) y la del mes por canal (vip_mes_dimension). Sin esas tablas (una base de antes), «Acá va»."""
    p = d.plan
    objetivo = list(p["objetivo"])
    if not objetivo:
        return []
    desde, hasta = fecha(min(objetivo) - 23), fecha(max(objetivo) + 1)
    todos = await fuente.dias(desde, hasta) if hasattr(fuente, "dias") else []
    por_canal = await fuente.dias_canal(desde, hasta) if hasattr(fuente, "dias_canal") else []
    meses = sorted({a for a in objetivo} | {a - 12 for a in objetivo})
    canal_mes = await fuente.canal_por_mes(meses) if hasattr(fuente, "canal_por_mes") else {}
    filas = []
    for a in objetivo:
        de_a = [x for x in todos if a - 23 <= x[0].year * 12 + x[0].month - 1 <= a]
        canal_a = [x for x in por_canal if a - 11 <= x[0].year * 12 + x[0].month - 1 <= a]
        b = dias_.bloque(a, de_a, canal_a, {m: canal_mes.get(m, {}) for m in (a, a - 12)})
        filas.append((f"dias:{mes_txt(a)}", fecha(a), "dias", gz(a_json(b)), p["huellas"][a]))
    return filas


# El camino real en la pantalla (23/12/2026): «Cargar archivo» (en Datos y arriba de cada herramienta) pregunta qué se
# va a cargar; los nombres de cada opción son los de clientesVip.carga.que en frontend/lib/locales/es.json.
COMO_MARGEN = ("Volver a cargar el archivo del mes con la columna del margen (o del costo) de cada línea, o subir el "
               "costo por artículo y mes en Clientes VIP › Datos › Cargar archivo › El costo por artículo.")
COMO_RECARGAR = ("Volver a cargar el mismo archivo de ese mes en Clientes VIP › Datos › Cargar archivo › El archivo del mes: "
                 "ya traía el margen, pero se cargó antes de la etapa 5, que es desde cuando se guarda el de cada artículo. "
                 "No hace falta otro dato.")
REGLA_MARGEN = (
    "Por artículo, de los que tienen unidades y venta en los dos meses: el precio por unidad (venta ÷ unidades), el "
    "costo por unidad ((venta − margen) ÷ unidades) y el margen por unidad. Precio = Σ unidades de ahora × (precio de "
    "ahora − precio de antes). Costo = − Σ unidades de ahora × (costo de ahora − costo de antes). Volumen = (índice de "
    "cantidades − 1) × el margen de antes, con el índice de Laspeyres (las cantidades de ahora a precios de antes ÷ las "
    "de antes): así no se suman kilos con unidades. Mezcla = lo que cambió por vender más de unos que de otros. Aparte, "
    "los artículos nuevos (su margen de ahora), los dejados (menos su margen de antes) y los sin unidades o con "
    "devoluciones. La suma cierra al peso con la variación del margen. Es una cuenta, no una estimación: el rango es la "
    "misma cuenta con precios de ahora (Paasche). Lo de antes va llevado a los días de ahora. Por categoría, el volumen "
    "y la mezcla son los de adentro de cada categoría. Cada mes es de todos los clientes VIP de su archivo, no de los "
    "mismos clientes: si la lista creció o se achicó, ese cambio cae en volumen (y en mezcla), no es que cada cliente "
    "compró más o menos.")


def bloque_de_margen(cx: Contexto, a: int, margen_dim: dict) -> dict:
    """El bloque «margen:AAAA-MM» (etapa5.descomponer_margen) contra el año anterior y contra el mes anterior. Sin
    margen ni costo por artículo de alguno de los dos meses, «Acá va» (la API pone lo que hay por categoría)."""
    d, ar = cx.d, cx.ar
    B0 = d.B0
    T = a - B0
    K = len(d.nombres.cat_clave)
    elegibles = _elegibles(d.plan, a)
    nombres_cat = [Nombres.elegir(d.nombres.cat_crudos[k], elegibles) or d.nombres.cat_clave[k] for k in range(K)]
    fte_pm = d.plan["fuente"][PM]
    cat_de_sub = np.asarray(d.nombres.sub_cat, np.int64)
    fm = ar["fuente_margen"]
    salida = {"v": 1, "version": reglas.VERSION, "mes": mes_txt(a), "sin_filtrar": True,
              "aviso": AVISO_MARGEN_SIN_CLIENTE,
              "regla": REGLA_MARGEN, "fuente_del_mes": fm.get(a), "comparaciones": {}}
    # El margen del mes entero sacado de cada artículo (del archivo o de los costos cargados), sin comparar con nada:
    # cuando el archivo del mes no traía el margen, el informe del mes (etapa 1) usa este (clientes_vip_gestion,
    # _margen_de_los_costos) y así no hay dos márgenes del mismo mes en la misma pantalla.
    if 0 <= T < ar["hay"].shape[0] and ar["hay"][T] and fm.get(a) is not None:
        okT = ar["okm"][:, T]
        venta_cubierta = int(np.asarray(ar["venta"][okT, T], np.float64).sum())
        salida["del_mes"] = {"fuente": fm.get(a), "margen": int(ar["margen"][okT, T].astype(np.int64).sum()),
                             "venta_con_margen": venta_cubierta, "cobertura_pct": pct(venta_cubierta, cx.VT.get(a))}
    for nombre, c in (("anio_anterior", a - 12), ("mes_anterior", a - 1)):
        C = c - B0
        if c < cx.primer_mes or c not in cx.VT:
            # Un mes que nunca se cargó (antes del primero, o un hueco): no es que se cargó sin código de artículo.
            salida["comparaciones"][nombre] = {
                "disponible": False, "mes": mes_txt(c),
                "motivo": (f"no disponible: no hay datos de {nombre_mes(c)} (el primer mes cargado es "
                           f"{nombre_mes(cx.primer_mes)})" if c < cx.primer_mes else
                           f"no disponible: {nombre_mes(c)} no está cargado")}
            continue
        if C < 0 or not ar["hay"][T] or not ar["hay"][C]:
            falta = a if not ar["hay"][T] else c
            salida["comparaciones"][nombre] = {"disponible": False, "mes": mes_txt(c),
                                              "motivo": f"no disponible: {nombre_mes(falta)} se cargó sin código de artículo"}
            continue
        sin = [x for x in (a, c) if fm.get(x) is None]
        if sin:
            # Si el archivo traía el margen (la etapa 1 lo guardó por categoría) pero se cargó antes de la etapa 5, no
            # falta ningún dato: alcanza con volver a cargar el mismo archivo. Si no lo traía, falta el margen o el costo.
            traia = [x for x in sin if (margen_dim.get(x) or (0, 0))[1]]
            no_traia = [x for x in sin if x not in traia]
            partes = []
            if no_traia:
                partes.append(" y ".join(nombre_mes(x) for x in no_traia) + " (el archivo no traía el margen ni el "
                              "costo de cada línea)")
            if traia:
                partes.append(" y ".join(nombre_mes(x) for x in traia) + " (el archivo traía el margen, pero se cargó "
                              "antes de que se guardara el de cada artículo: hay que volver a cargar el mismo archivo)")
            texto = "Acá va: el margen de cada artículo de " + "; y de ".join(partes) + ", para separar precio y costo."
            salida["comparaciones"][nombre] = {
                "disponible": False, "mes": mes_txt(c), "sin_margen": [mes_txt(x) for x in sin],
                "volver_a_cargar": [mes_txt(x) for x in traia],
                **reglas.aca_va(texto, ("el margen o el costo por artículo" if no_traia else
                                        "volver a cargar el archivo de " + " y ".join(nombre_mes(x) for x in traia)),
                                COMO_MARGEN if no_traia else COMO_RECARGAR)}
            continue
        f = dias(a) / dias(c)
        sub_T = catalogo_del_mes(a, ar, fte_pm, cx.cache_cat)
        sub_C = catalogo_del_mes(c, ar, fte_pm, cx.cache_cat)
        sub = np.where(sub_T >= 0, sub_T, sub_C)
        cat = np.where(sub >= 0, cat_de_sub[np.maximum(sub, 0)], -1) if len(cat_de_sub) else np.full(len(sub), -1)
        r = e5.descomponer_margen(ar["venta"][:, T], ar["unid"][:, T], ar["margen"][:, T], ar["okm"][:, T],
                                  f * ar["venta"][:, C], f * ar["unid"][:, C], f * ar["margen"][:, C].astype(np.float64),
                                  ar["okm"][:, C], cat, nombres_cat, ar["skus"], ar["nombre"])
        margen_art = int(ar["margen"][ar["okm"][:, T], T].astype(np.int64).sum())
        venta_mes, margen_mes = (margen_dim.get(a) or (None, None))
        r.update({"mes": mes_txt(c), "factor_dias": round(f, 4), "fuente": {"mes": fm.get(a), "comparacion": fm.get(c)},
                  "cobertura_pct": pct(r["venta_con_margen"], cx.VT.get(a)),
                  "margen_articulos": margen_art, "margen_del_mes": margen_mes,
                  "diferencia_con_el_mes_pct": (round(100 * (margen_art - margen_mes) / margen_mes, 2)
                                                if margen_mes else None)})
        if r["cobertura_pct"] is not None and r["cobertura_pct"] < 95:
            r["aviso"] = (f"Solo el {r['cobertura_pct']:.1f}% de la venta del mes tiene margen por artículo: lo demás "
                          "no entra en esta cuenta.").replace(".", ",", 1)
        salida["comparaciones"][nombre] = r
    return salida


def _top_por_sub(sub: np.ndarray, compras: np.ndarray, ar: dict, S: int) -> dict[int, list[str]]:
    """El artículo más comprado (por compras) de cada subcategoría: {subcategoría: [sku, nombre]}."""
    ok = (sub >= 0) & (sub < S) & (compras > 0)
    idx = np.flatnonzero(ok)
    if not len(idx):
        return {}
    orden = idx[np.lexsort((-compras[idx], sub[idx]))]
    primero = np.r_[True, sub[orden][1:] != sub[orden][:-1]]
    return {int(sub[k]): [ar["skus"][k], ar["nombre"][k]] for k in orden[primero].tolist()}


def nombres_opo(cx: Contexto, o: dict) -> None:
    """Los nombres de las categorías y subcategorías de las oportunidades, el producto representativo de cada
    subcategoría (el más comprado por los VIP en el mes; el de los puentes, en los 12 meses de antes) y el bloque de
    los puentes y de las primeras compras con esos nombres. Con los catálogos todavía en memoria."""
    d, ar = cx.d, cx.ar
    a = d.plan["ultimo"]
    T = a - d.B0
    elegibles = _elegibles(d.plan, a)
    K1, S2 = o["V12"][2][1], o["S2"]
    o["cat_clave"] = [d.nombres.cat_clave[k] for k in range(K1)]
    o["cat_nombre"] = [Nombres.elegir(d.nombres.cat_crudos[k], elegibles) or d.nombres.cat_clave[k] for k in range(K1)]
    o["sub_clave"] = [d.nombres.sub_clave[s] for s in range(S2)]
    o["sub_nombre"] = [Nombres.elegir(d.nombres.sub_crudos[s], elegibles) or d.nombres.sub_clave[s] for s in range(S2)]
    fte_pm = d.plan["fuente"][PM]
    if ar["NS"] and ar["hay"][T]:
        sub_T = catalogo_del_mes(a, ar, fte_pm, cx.cache_cat)
        o["producto_de_sub"] = _top_por_sub(sub_T, ar["compras"][:, T], ar, S2)
        antes = [m for m in range(max(T - 12, 0), T) if ar["hay"][m]]
        compras12 = ar["compras"][:, antes].sum(1) if antes else np.zeros(ar["NS"], np.int64)
        prod12 = _top_por_sub(sub_T, compras12, ar, S2)
    else:
        o["producto_de_sub"], prod12 = {}, {}
    nombre_cat = dict(zip(o["cat_clave"], o["cat_nombre"]))
    for x in o["primeras"]:
        x["clave"], x["categoria"] = x["categoria"], nombre_cat.get(x["categoria"], x["categoria"])
    puentes = []
    for k, filas in enumerate(o["puentes"]):
        if not filas:
            continue
        sal = []
        for s, e, n_e, p_e, p_b, lift, lift_lo in filas:
            n_pop, n_ent = o["tasas"].get((s, k), (0, 0))
            k_s = int(o["sub_cat"][s])
            sal.append({"subcategoria": o["sub_nombre"][s], "clave": o["sub_clave"][s],
                        "categoria_de_la_subcategoria": o["cat_nombre"][k_s] if 0 <= k_s < K1 else None,
                        "entraron_con": e, "parte_entraron": round(100 * p_e, 1), "parte_base": round(100 * p_b, 1),
                        "lift": round(lift, 2), "lift_desde": round(lift_lo, 2),
                        "tasa_3_meses": round(100 * n_ent / n_pop, 1) if n_pop else None, "compraron_el_puente": n_pop,
                        "producto": ({"sku": prod12[s][0], "nombre": prod12[s][1], "representativo": True}
                                     if s in prod12 else None)})
        puentes.append({"categoria": o["cat_nombre"][k], "clave": o["cat_clave"][k], "entraron": filas[0][2],
                        "puentes": sal})
    o["puentes_bloque"] = puentes
