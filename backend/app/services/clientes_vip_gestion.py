"""Clientes VIP: el informe del mes para la gerencia (etapa 1, 20/12/2026).

Emilia (dueña de Clientes VIP) pidió rearmar la pantalla como un informe
mensual para el gerente de marketing e inteligencia comercial, corto y en tres
preguntas: ¿Cómo nos fue? ¿Qué lo explica? ¿Qué podemos hacer? Carolina sumó
el glosario, el panel de calidad de los datos (en vez de «Lo que no sé
todavía») y que la ficha explique qué mide cada riesgo. Ivan dio el OK.

Todo sale de lo que ya está en la base (vip_cliente_mes, vip_mes_dimension,
vip_clientes, vip_cliente_valentina, vip_informes y vip_cargas), con SQL
agregado: el servidor tiene poca memoria, así que nunca se traen a Python las
filas de cliente × mes (son 230.000). Lo que necesita datos que la base no
tiene (la venta de la tienda, el calendario promocional, la venta por día,
sexo y edad) la pantalla lo muestra como «Acá va», sin inventar números. Los
productos y las subcategorías (el detalle comprimido) llegan después.

Cómo se compara:
- Mismos clientes (la tabla ya es solo de los VIP) contra el mismo mes del año
  anterior. Si los meses tienen distinta cantidad de días (un febrero
  bisiesto), se compara la venta por día: la de antes se lleva a los días de
  ahora.
- Venta y margen sin IVA, como vienen en el archivo.
- La variación de la venta se reparte en clientes activos × compras por
  cliente × gasto por compra con LMDI: los tres efectos suman la variación.
  Lo mismo para cada categoría (vip_mes_dimension trae, por categoría, los
  clientes y las compras que la incluyeron).

Lo que corrigió la revisión del 21/12/2026: los grupos «Dejaron…» y
«Descubrieron…» salen solo de las categorías del archivo que Valentina nombra
(lo que no es una categoría no arma grupo), con clientes distintos y con su
último análisis; una categoría o sucursal que no vino en el archivo del mes no
se cuenta como pérdida; y la calidad avisa lo que pesa (no cada categoría
chiquita), el mes que no terminó, las cargas cortadas y las listas de clientes
distintas entre años.
"""
from __future__ import annotations

import calendar
import hashlib
import math
import re
import unicodedata
from datetime import date
from functools import lru_cache
from typing import NamedTuple

from sqlalchemy import and_, distinct, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.alcance import hoy_en_uruguay
from app.models.clientes_vip import (
    VipCarga,
    VipCliente,
    VipClienteMes,
    VipClienteValentina,
    VipInforme,
    VipMesDimension,
)
from app.services import clientes_vip as vip

# Las reglas de los grupos para accionar y de los avisos de calidad. Se
# muestran en la pantalla (Definiciones) con estos mismos números.
RIESGO_ALTO = 0.30          # probabilidad de abandono (de Valentina) desde la que el cliente está en «Alto riesgo»
MENOS_DIAS_POR_MES = 2      # «Bajaron la frecuencia»: vienen 2 días o más por mes menos que hace un año…
MESES_FRECUENCIA = 3        # …en promedio de los últimos 3 meses
CLIENTES_EXPUESTOS = 50     # los que van en «Clientes con más venta expuesta»
SALTO_PUNTOS = 5.0          # una proporción (e-commerce, marca propia…) que se mueve 5 puntos o más es un salto
CAIDA_DE_CLIENTES = 0.20    # 20% menos clientes que el mes anterior: puede ser un archivo incompleto
DIFERENCIA_DE_TOTALES = 0.01  # las categorías o sucursales no suman la venta del mes (más de 1% de diferencia)
MARGEN_NO_POSITIVO = 0.05   # 5% o más de los clientes con margen cero o negativo
PESO_MINIMO = 0.005         # una categoría o sucursal que falta o aparece se avisa si pesa 0,5% o más de la venta VIP
LISTA_DISTINTA = 0.05       # «mismos clientes»: 5% o más con compras este año y ninguna el anterior…
LISTA_DISTINTA_ANTES = 0.10  # …o 10% o más al revés (ahí también están los que se fueron de verdad)
DIAS_DE_MENOS = 0.15        # el que más días compró en el mes, 15% de los días del mes por debajo de lo de siempre

GRUPO_RIESGO = "riesgo"
GRUPO_FRECUENCIA = "frecuencia"
GRUPO_DEJARON = "dejaron:"            # + el nombre de la categoría, como viene en el archivo
GRUPO_DESCUBRIERON = "descubrieron:"  # + el nombre de la categoría, como viene en el archivo

ACCIONES = {
    GRUPO_RIESGO: "Contacto personal o un beneficio para que se queden (por ejemplo, un cupón de lo que más compran).",
    GRUPO_FRECUENCIA: "Un beneficio por volver en la semana: descuento en la próxima compra o envío sin cargo.",
    GRUPO_DEJARON: "Cupón o recordatorio de {categoria} para que la vuelvan a comprar.",
    GRUPO_DESCUBRIERON: "Un beneficio en {categoria} para que la sigan comprando.",
}


class Dim(NamedTuple):
    """Lo de un mes de una categoría, sucursal, canal o marca (vip_mes_dimension)."""
    venta: int
    margen: int
    tickets: int
    clientes: int


# ---------------------------------------------------------------------------
# Lo puro
# ---------------------------------------------------------------------------

def dias_del_mes(d: date) -> int:
    return calendar.monthrange(d.year, d.month)[1]


def variacion(ahora: float | None, antes: float | None) -> float | None:
    """En %, con un decimal. None si no hay con qué comparar."""
    if ahora is None or not antes or antes <= 0:
        return None
    return round(100 * (ahora / antes - 1), 1)


def _media_log(a: float, b: float) -> float:
    return a if math.isclose(a, b, rel_tol=1e-12) else (a - b) / (math.log(a) - math.log(b))


def _cerrar_al_peso(efectos: dict[str, float], total: int) -> dict[str, int]:
    """Redondea cada efecto a pesos; lo que se pierde al redondear va al más grande, así la suma cierra."""
    redondeados = {k: round(x) for k, x in efectos.items()}
    resto = total - sum(redondeados.values())
    if resto:
        redondeados[max(efectos, key=lambda k: abs(efectos[k]))] += resto
    return redondeados


def lmdi(ahora: tuple[float, float, float], antes: tuple[float, float, float]) -> dict | None:
    """La variación de la venta repartida en tres efectos con LMDI aditivo
    (Ang, 2004): clientes activos × compras por cliente × gasto por compra.

    `ahora` y `antes`: (clientes que compraron, compras, venta). Cada efecto
    es L(V1, V0) × ln(X1 / X0), con L la media logarítmica; los tres suman
    exactamente V1 − V0. Redondeados a pesos, lo que se pierde al redondear va
    al efecto más grande, así la suma cierra al peso. None si falta algo (un
    cero: no hay logaritmo). Pura."""
    c1, t1, v1 = ahora
    c0, t0, v0 = antes
    if min(c1, t1, v1, c0, t0, v0) <= 0:
        return None
    f1, f0 = t1 / c1, t0 / c0
    g1, g0 = v1 / t1, v0 / t0
    peso = _media_log(v1, v0)
    efectos = {
        "clientes": peso * math.log(c1 / c0),
        "compras_por_cliente": peso * math.log(f1 / f0),
        "gasto_por_compra": peso * math.log(g1 / g0),
    }
    total = round(v1) - round(v0)
    redondeados = _cerrar_al_peso(efectos, total)
    valores = {"clientes": (c1, c0, round(c1), round(c0)), "compras_por_cliente": (f1, f0, round(f1, 2), round(f0, 2)),
               "gasto_por_compra": (g1, g0, round(g1), round(g0))}
    return {
        "venta": round(v1), "venta_antes": round(v0), "total": total, "variacion": variacion(v1, v0),
        "factores": [
            {"factor": k, "ahora": valores[k][2], "antes": valores[k][3], "variacion": variacion(valores[k][0], valores[k][1]),
             "efecto": redondeados[k], "puntos": round(100 * redondeados[k] / v0, 2)}
            for k in ("clientes", "compras_por_cliente", "gasto_por_compra")
        ],
    }


def puntos_de_margen(margen: float, venta: float, margen_antes: float, venta_antes: float) -> float | None:
    """Cuánto cambió el margen sobre la venta, en puntos, con un decimal: sale de los pesos (restar dos
    porcentajes ya redondeados le puede errar hasta 0,1 punto). None si falta venta. Pura."""
    if venta <= 0 or venta_antes <= 0:
        return None
    return round(100 * (margen / venta - margen_antes / venta_antes), 1)


def efectos_de(ahora: Dim | None, antes: Dim | None, factor: float = 1.0) -> dict[str, int] | None:
    """Los tres efectos de LMDI (en pesos) de una categoría: cuánto vino de que la compraron más o menos
    clientes, de que la compraron más o menos veces cada uno y de que gastaron más o menos en ella cada vez.
    `antes` se lleva a los días de ahora con `factor`. None si falta un mes. Pura."""
    if not ahora or not antes:
        return None
    d = lmdi((ahora.clientes, ahora.tickets, ahora.venta), (antes.clientes, antes.tickets * factor, antes.venta * factor))
    return {f["factor"]: f["efecto"] for f in d["factores"]} if d else None


def aportes(filas: dict[str, tuple[float, float, int]], base: float, factor: float = 1.0) -> list[dict]:
    """Lo que sumó o restó cada sucursal o categoría contra el mismo mes del
    año anterior: en pesos y en puntos de la variación total (diferencia /
    venta VIP del año anterior × 100: los puntos de todas suman la variación
    de la venta VIP, si las partes suman el total). `filas`: nombre → (venta de
    ahora, venta de antes, clientes de ahora). `factor`: días de este mes /
    días de aquel (la venta de antes se lleva a los días de ahora). De la que
    más restó a la que más sumó. Pura."""
    salida = []
    for valor, (ahora, antes, clientes) in filas.items():
        antes_aj = antes * factor
        diferencia = ahora - antes_aj
        salida.append({
            "valor": valor, "venta": round(ahora), "venta_antes": round(antes_aj), "diferencia": round(diferencia),
            "variacion": variacion(ahora, antes_aj), "puntos": round(100 * diferencia / base, 2) if base > 0 else None,
            "clientes": int(clientes),
        })
    salida.sort(key=lambda x: (x["diferencia"], x["valor"]))
    return salida


def reparto(filas: dict[str, tuple[Dim | None, Dim | None]], factor: float = 1.0) -> list[dict]:
    """El canal o la marca propia de este mes contra el mismo mes del año
    anterior: venta, cuánto pesa cada uno en la venta y su margen. `filas`:
    nombre → (este mes, el mismo del año anterior); lo de antes se lleva a los
    días de ahora con `factor`. Del que más vende al que menos. Pura."""
    total = sum(a.venta for a, _ in filas.values() if a)
    total_antes = sum(b.venta for _, b in filas.values() if b) * factor
    salida = []
    for valor, (a, b) in filas.items():
        venta = a.venta if a else 0
        antes = b.venta * factor if b else 0
        salida.append({
            "valor": valor, "venta": venta, "venta_antes": round(antes) if total_antes else None,
            "diferencia": round(venta - antes) if total_antes else None,
            "variacion": variacion(venta, antes) if total_antes else None,
            "peso": round(100 * venta / total, 1) if total else None,
            "peso_antes": round(100 * antes / total_antes, 1) if total_antes else None,
            "margen_pct": round(100 * a.margen / a.venta, 1) if a and a.venta > 0 else None,
            "margen_pct_antes": round(100 * b.margen / b.venta, 1) if b and b.venta > 0 else None,
            "clientes": a.clientes if a else 0, "clientes_antes": b.clientes if b else None,
        })
    salida.sort(key=lambda x: (-x["venta"], -(x["venta_antes"] or 0), x["valor"]))
    return salida


def descomponer_margen(filas: dict[str, tuple[float, float, float, float]], factor: float = 1.0) -> dict | None:
    """Por qué cambió el margen en pesos, con lo que hay por categoría:
    - volumen: se vendió más o menos (con el margen y la mezcla de antes);
    - mezcla: se vendió más de las categorías de más margen o de las de menos;
    - margen de cada categoría: cada una dejó más o menos margen por peso vendido.
    Los tres suman la diferencia del margen (redondeados, cierran al peso).
    Precio, costo y promociones por separado necesitan cada línea del ticket.

    `filas`: categoría → (venta, margen, venta antes, margen antes); lo de
    antes se lleva a los días de ahora con `factor`. Una categoría nueva entra
    en la mezcla con su margen de ahora; una que se dejó de vender, con el de
    antes. None si falta venta en alguno de los dos meses. Pura."""
    v1 = sum(f[0] for f in filas.values())
    m1 = sum(f[1] for f in filas.values())
    v0 = sum(f[2] for f in filas.values()) * factor
    m0 = sum(f[3] for f in filas.values()) * factor
    if v1 <= 0 or v0 <= 0:
        return None
    r_total = m0 / v0
    volumen = mezcla = tasa = 0.0
    por_categoria = []
    for valor, (a_v, a_m, b_v, b_m) in filas.items():
        b_v, b_m = b_v * factor, b_m * factor
        s1, s0 = a_v / v1, b_v / v0
        r0 = b_m / b_v if b_v > 0 else (a_m / a_v if a_v > 0 else r_total)
        r1 = a_m / a_v if a_v > 0 else r0
        efecto = {"volumen": (v1 - v0) * s0 * r0, "mezcla": v1 * (s1 - s0) * (r0 - r_total), "tasa": v1 * s1 * (r1 - r0)}
        volumen += efecto["volumen"]
        mezcla += efecto["mezcla"]
        tasa += efecto["tasa"]
        por_categoria.append({
            "valor": valor, "mezcla": round(efecto["mezcla"]), "tasa": round(efecto["tasa"]),
            "peso": round(100 * s1, 1), "peso_antes": round(100 * s0, 1),
            "margen_pct": round(100 * a_m / a_v, 1) if a_v > 0 else None,
            "margen_pct_antes": round(100 * b_m / b_v, 1) if b_v > 0 else None,
        })
    total = round(m1) - round(m0)
    efectos = _cerrar_al_peso({"volumen": volumen, "mezcla": mezcla, "tasa": tasa}, total)
    por_categoria.sort(key=lambda x: (-abs(x["mezcla"] + x["tasa"]), x["valor"]))
    return {
        "venta": round(v1), "venta_antes": round(v0), "margen": round(m1), "margen_antes": round(m0), "total": total,
        "pct": round(100 * m1 / v1, 1), "pct_antes": round(100 * r_total, 1),
        "efectos": [{"efecto": k, "pesos": efectos[k]} for k in ("volumen", "mezcla", "tasa")],
        "categorias": por_categoria[:8],
    }


# ---------------------------------------------------------------------------
# Lo que Valentina escribe de cada cliente («dejó», «descubrió»), leído con las categorías del archivo
# ---------------------------------------------------------------------------

def _normal(texto: str) -> str:
    """Sin tildes, en mayúsculas y con un solo espacio entre palabras."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sin_tildes.upper()).strip()


def _palabras(*textos: str) -> frozenset[str]:
    return frozenset(w for t in textos for w in t.split())


def _verbos(*frases: str) -> tuple[tuple[str, ...], ...]:
    return tuple(sorted((tuple(f.split()) for f in frases), key=len, reverse=True))


_PARENTESIS = re.compile(r"\([^()]*\)")
_PIEZA = re.compile(r"[,;/|+.:]|[A-Z0-9]+")
_SEPARADORES = frozenset(",;/|+.:")
# Lo que no cambia de qué categoría se habla: conectores, artículos y cuándo («en agosto», «hace 3 meses»).
_RELLENO = _palabras(
    "Y E O U YA EL LA LOS LAS LO DE DEL AL A CON",
    "EN DESDE HASTA DURANTE HACE PARTIR ULTIMO ULTIMOS ULTIMA ULTIMAS MES MESES SEMANA SEMANAS DIA DIAS ANO ANOS",
    "TRIMESTRE CASI TOTALMENTE COMPLETO COMPLETA POR TAMBIEN TODO TODA TODOS TODAS MAS",
    "UNO UNA DOS TRES CUATRO CINCO SEIS SIETE OCHO NUEVE DIEZ ONCE DOCE",
    "ENERO FEBRERO MARZO ABRIL MAYO JUNIO JULIO AGOSTO SETIEMBRE SEPTIEMBRE OCTUBRE NOVIEMBRE DICIEMBRE",
)
# Lo que dice que no hay nada: «Ninguna», «Sin cambios», «No dejó nada», «N/A».
_NADA = _palabras("NADA NINGUNA NINGUNO NINGUN NINGUNAS NINGUNOS SIN NO NI N NA")
# Desde acá ya no habla de lo que dejó (o descubrió): lo que sigue comprando, lo de ahora, una negación.
_CORTES = _palabras("NO NI SIGUE SIGUEN SIGUIO SEGUIA AHORA PASO PASARON VOLVIO VOLVIERON PERO AUNQUE MIENTRAS",
                    "SALVO EXCEPTO MANTIENE MANTUVO CONTINUA CAMBIO")
_VERBOS_DEJO = _verbos("DEJO DE COMPRAR", "DEJO DE LLEVAR", "DEJO", "DEJARON", "ABANDONO", "NO COMPRA MAS",
                       "NO LLEVA MAS", "NO COMPRA", "NO LLEVA")
_VERBOS_DESCUBRIO = _verbos("EMPEZO A COMPRAR", "EMPEZO A LLEVAR", "COMENZO A COMPRAR", "EMPEZO CON", "EMPEZO",
                            "COMENZO", "DESCUBRIO", "INCORPORO", "SUMO", "COMPRA", "COMPRO", "NUEVA", "NUEVO",
                            "NUEVAS", "NUEVOS")
# Cada campo, con sus verbos y lo que lo corta (en «dejó», lo que empezó a comprar; en «descubrió», lo que dejó).
_LECTURA = {
    "dejo": (_VERBOS_DEJO, _CORTES | _palabras("EMPEZO COMENZO DESCUBRIO INCORPORO SUMO")),
    "descubrio": (_VERBOS_DESCUBRIO, _CORTES | _palabras("DEJO DEJARON ABANDONO")),
}


@lru_cache(maxsize=8)
def _buscador(conocidas: tuple[str, ...]) -> tuple[re.Pattern | None, dict[str, str]]:
    """Las categorías del archivo como palabras enteras, sin tildes ni mayúsculas (si una está adentro de
    otra más larga, gana la larga), y el nombre de cada una como viene en los datos. Se arma una vez por lista."""
    canonicas: dict[str, str] = {}
    for nombre in conocidas:
        normal = _normal(nombre or "")
        if normal and normal not in canonicas:
            canonicas[normal] = nombre
    if not canonicas:
        return None, {}
    alternativas = "|".join(re.escape(n) for n in sorted(canonicas, key=len, reverse=True))
    return re.compile(rf"(?<![A-Z0-9])(?:{alternativas})(?![A-Z0-9])"), canonicas


def _piezas(t: str, patron: re.Pattern | None, canonicas: dict[str, str]) -> list[tuple[str, str]]:
    """El texto en piezas: ("cat", nombre del archivo), ("sep", ",") o ("palabra", "EN"). Lo que va entre
    paréntesis no cuenta (salvo que sea parte del nombre de una categoría)."""
    parentesis = [(m.start(), m.end()) for m in _PARENTESIS.finditer(t)]
    categorias = []
    if patron:
        for m in patron.finditer(t):
            if not any(a < m.start() and m.end() < b for a, b in parentesis):
                categorias.append((m.start(), m.end(), canonicas[m.group()]))
    piezas: list[tuple[str, str]] = []
    i = 0
    for a, b, nombre in [*categorias, (len(t), len(t), None)]:
        for m in _PIEZA.finditer(_PARENTESIS.sub(" ", t[i:a])):
            x = m.group()
            piezas.append(("sep", x) if x in _SEPARADORES else ("palabra", x))
        if nombre is not None:
            piezas.append(("cat", nombre))
        i = b
    return piezas


def _es_relleno(pieza: tuple[str, str]) -> bool:
    return pieza[0] == "palabra" and (pieza[1] in _RELLENO or pieza[1].isdigit())


def _clausula(piezas: list[tuple[str, str]], verbos, cortes) -> tuple[list[str], str]:
    """Una parte del texto (entre comas, punto y coma…): sus categorías y cómo se leyó: "ok", "vacia",
    "nada" (dice que no hay, o habla de lo que sigue comprando) o "sin_clasificar" (nombra algo que no es
    una categoría del archivo, como una subcategoría)."""
    i = 0
    while i < len(piezas) and _es_relleno(piezas[i]):
        i += 1
    for verbo in verbos:
        if piezas[i:i + len(verbo)] == [("palabra", w) for w in verbo]:
            i += len(verbo)
            break
    while i < len(piezas) and _es_relleno(piezas[i]):
        i += 1
    resto = piezas[i:]
    if not resto:
        return [], "vacia"
    if resto[0][0] == "palabra" and resto[0][1] in _NADA:
        return [], "nada"
    for k, (tipo, x) in enumerate(resto):
        if tipo == "palabra" and x in cortes:
            resto = resto[:k]
            break
    if not resto:
        return [], "nada"
    if any(tipo == "palabra" and not _es_relleno((tipo, x)) for tipo, x in resto):
        return [], "sin_clasificar"
    categorias = [x for tipo, x in resto if tipo == "cat"]
    return categorias, ("ok" if categorias else "vacia")


def leer_categorias(texto: str | None, conocidas, campo: str = "dejo") -> tuple[list[str], bool]:
    """Las categorías del archivo que nombra lo que Valentina escribió de un
    cliente en `dejo` o en `descubrio` («Perfumería (agosto), Bebidas», «Dejó
    Almacén en setiembre»), con el nombre como viene en los datos, y si el
    texto nombra algo que no es una categoría del archivo y ninguna lo es
    («sin clasificar»: una subcategoría, un producto, una frase).

    Cuenta una categoría solo cuando el texto la nombra entera, como lo que
    dejó (o descubrió), con su verbo y su cuándo («en agosto», «hace 3
    meses»): no lo que va entre paréntesis, ni lo que viene después de una
    negación, de «sigue», «ahora», «pasó a» o «pero», ni una subcategoría que
    lleva el nombre de una categoría («Bebidas sin alcohol» no es «Bebidas»).
    «Nada», «Ninguna» o «Sin cambios» no son nada. Sin tildes ni mayúsculas,
    sin repetir y en el orden en que aparecen. Pura."""
    if not texto or not texto.strip():
        return [], False
    patron, canonicas = _buscador(tuple(sorted({c for c in conocidas if c})))
    verbos, cortes = _LECTURA[campo]
    salida: list[str] = []
    sin_clasificar = False
    clausula: list[tuple[str, str]] = []
    for pieza in [*_piezas(_normal(texto), patron, canonicas), ("sep", ";")]:
        if pieza[0] != "sep":
            clausula.append(pieza)
            continue
        categorias, como = _clausula(clausula, verbos, cortes)
        clausula = []
        sin_clasificar |= como == "sin_clasificar"
        for categoria in categorias:
            if categoria not in salida:
                salida.append(categoria)
    return salida, sin_clasificar and not salida


def categorias_dejadas(texto: str | None, conocidas) -> list[str]:
    """Las categorías del archivo que un cliente dejó según Valentina (ver `leer_categorias`). Pura."""
    return leer_categorias(texto, conocidas, "dejo")[0]


# ---------------------------------------------------------------------------
# Los grupos para accionar
# ---------------------------------------------------------------------------

def en_control(clave: str, id_cliente: int) -> bool:
    """Si un cliente queda en el grupo de control de una lista: un sorteo fijo con el hash del grupo y de su
    número. No depende de quién más está en la lista (si la lista cambia, nadie cambia de lado) y se puede
    volver a calcular para cada cliente al medir el resultado. Pura."""
    return int(hashlib.sha256(f"{clave}|{int(id_cliente)}".encode()).hexdigest(), 16) % 2 == 0


def repartir_control(ids, clave: str) -> set[int]:
    """El grupo de control de una lista: más o menos la mitad, cada cliente por su sorteo fijo (`en_control`).
    A los de control no se les manda la acción: se compara lo que compran unos y otros después, para saber si
    rindió. No mira ningún dato del cliente. Pura."""
    return {int(i) for i in ids if en_control(clave, int(i))}


def huella(ids) -> str:
    """Una huella de la lista (para el registro de descargas, sin copiar los números de cliente): los
    primeros 16 caracteres del sha256 de los números ordenados. Pura."""
    return hashlib.sha256(",".join(str(i) for i in sorted({int(x) for x in ids})).encode()).hexdigest()[:16]


def nombre_del_grupo(clave: str) -> str:
    if clave == GRUPO_RIESGO:
        return "Alto riesgo de abandono"
    if clave == GRUPO_FRECUENCIA:
        return "Bajaron la frecuencia"
    if clave.startswith(GRUPO_DEJARON) and clave[len(GRUPO_DEJARON):]:
        return f"Dejaron {clave[len(GRUPO_DEJARON):]}"
    if clave.startswith(GRUPO_DESCUBRIERON) and clave[len(GRUPO_DESCUBRIERON):]:
        return f"Descubrieron {clave[len(GRUPO_DESCUBRIERON):]}"
    raise ValueError("Ese grupo no existe")


def meses_para_frecuencia(mes: date) -> list[date]:
    """Los 6 meses que compara «Bajaron la frecuencia»: los últimos 3 hasta `mes` y los mismos del año anterior."""
    anterior = vip.sumar_meses(mes, -12)
    return sorted(vip.sumar_meses(m, -k) for m in (mes, anterior) for k in range(MESES_FRECUENCIA))


def aciertos(predicciones: list[dict], venta_por_mes: dict[date, int], ultimo: date) -> list[dict]:
    """Cuánto acertó cada predicción de Valentina que ya se puede comparar:
    lo predicho para un mes contra lo que se vendió (si ese mes ya está
    cargado). De cada mes, la predicción más nueva. `predicciones`: de la más
    nueva a la más vieja (lo que guarda cada informe). Pura."""
    vistas: dict[date, dict] = {}
    for p in predicciones:
        try:
            mes = vip.mes_de(str((p or {}).get("mes") or ""))
        except ValueError:
            continue
        venta = p.get("venta")
        real = venta_por_mes.get(mes)
        if mes in vistas or mes > ultimo or not isinstance(venta, (int, float)) or venta <= 0 or not real:
            continue
        desde, hasta = p.get("desde"), p.get("hasta")
        vistas[mes] = {
            "mes": mes.strftime("%Y-%m"), "predicho": round(venta), "real": real,
            "error": round(100 * (venta - real) / real, 1),
            "dentro_del_rango": (desde <= real <= hasta) if isinstance(desde, (int, float))
            and isinstance(hasta, (int, float)) else None,
        }
    return [vistas[m] for m in sorted(vistas)][-12:]


# ---------------------------------------------------------------------------
# La calidad de los datos (Carolina)
# ---------------------------------------------------------------------------

def _pct(parte: float, total: float) -> float | None:
    return round(100 * parte / total, 1) if total else None


def _lista(nombres: list[str], n: int = 6) -> str:
    nombres = sorted(nombres)
    return ", ".join(nombres[:n]) + (f" y {len(nombres) - n} más" if len(nombres) > n else "")


def _meses_en_palabras(meses: list[date]) -> str:
    nombres = [vip.nombre_mes(m) for m in sorted(meses)]
    return nombres[0] if len(nombres) == 1 else ", ".join(nombres[:-1]) + " y " + nombres[-1]


# Lo que se mira en cada mes: cuántos clientes traen el dato → qué dice el aviso si no lo trae ninguno.
CAMPOS = {
    "con_marca_propia": "La venta de marca propia vino en cero",
    "con_ecommerce": "La venta online (e-commerce) vino en cero",
    "con_smart": "La venta Smart vino en cero",
    "con_sucursal": "La sucursal donde más compró cada cliente vino vacía",
    "con_categorias": "Las categorías principales de cada cliente vinieron vacías",
}
# Los que, si no vinieron en ningún mes, van en la cobertura («no viene en el archivo»), no como aviso del mes.
NOMBRE_DEL_CAMPO = {
    "con_marca_propia": "Venta de marca propia", "con_ecommerce": "Venta online (e-commerce)", "con_smart": "Venta Smart",
    "con_sucursal": "Sucursal donde más compró", "con_categorias": "Sus 3 categorías principales",
}
PROPORCIONES = {
    "venta_ecommerce": "La parte de e-commerce",
    "venta_marca_propia": "La parte de marca propia",
    "venta_smart": "La parte Smart",
    "margen": "El margen",
}


def faltantes(por_mes: dict[date, dict[str, int]], mes: date, contra: list[date],
              totales: dict[date, int]) -> dict[str, list[date]]:
    """Las sucursales o categorías que tenían venta en alguno de los meses
    `contra`, pesando PESO_MINIMO o más de la venta VIP de ese mes, y en `mes`
    no tienen: nombre → en qué meses estaban. Una chiquita que un mes no
    aparece (los autoliquidables) no cuenta. Pura."""
    ahora = {v for v, x in por_mes.get(mes, {}).items() if x > 0}
    salida: dict[str, list[date]] = {}
    for m in contra:
        total = totales.get(m) or 0
        for v, x in por_mes.get(m, {}).items():
            if x > 0 and v not in ahora and total > 0 and x >= PESO_MINIMO * total:
                salida.setdefault(v, []).append(m)
    return salida


def aparecidas(por_mes: dict[date, dict[str, int]], mes: date, contra: list[date], total: int) -> list[str]:
    """Las que tienen venta en `mes` (pesando PESO_MINIMO o más) y no estaban en ninguno de `contra`. Pura."""
    antes = {v for m in contra for v, x in por_mes.get(m, {}).items() if x > 0}
    return sorted(v for v, x in por_mes.get(mes, {}).items()
                  if x > 0 and v not in antes and total > 0 and x >= PESO_MINIMO * total)


def _cuadra(suma: float, total: float) -> bool:
    return total > 0 and abs(suma - total) <= DIFERENCIA_DE_TOTALES * total


def avisos_de_calidad(*, mes: date, meses: list[date], serie: dict[date, dict],
                      ventas: dict[str, dict[date, dict[str, int]]], hoy: date | None = None,
                      cortadas: list[tuple[date, str]] = (), listas: dict | None = None) -> list[dict]:
    """Los avisos del panel de calidad de los datos (Carolina: que avise
    cuando falta una categoría, cambia una sucursal, hay días sin venta o algo
    viene vacío). Cada aviso dice de qué mes es.

    - Meses que faltan entre el primero y el último cargado.
    - El mes que todavía no terminó, o que vino corto (el cliente que más días
      compró, muy por debajo de lo de siempre): «días sin venta», hasta tener
      la venta por día.
    - Filas del mes, del anterior o del mismo del año anterior que vienen de
      una carga que no terminó (`cortadas`: (mes, archivo)).
    - Categorías y sucursales que pesaban algo y este mes no vinieron, y las
      que aparecen por primera vez (una sucursal que cambió de nombre se ve
      como una que falta y otra nueva).
    - Campos que este mes vienen vacíos para todos y otros meses no (lo que
      no vino nunca va en la cobertura, no acá).
    - Saltos de 5 puntos o más en una proporción contra el mes anterior.
    - Categorías o sucursales que no suman la venta del mes, del anterior o
      del mismo del año anterior, y 20% menos clientes que el mes anterior a
      cada uno (¿archivo incompleto?).
    - Muchos clientes con margen cero o negativo.
    - «Mismos clientes»: listas de clientes distintas entre los dos años
      (`listas`, ver `_listas`).

    `serie`: mes → los totales de ese mes (ver `_serie`). `ventas`:
    "categoria"/"sucursal" → mes → nombre → venta. Pura."""
    avisos: list[dict] = []
    fila = serie[mes]
    previo, anterior = vip.sumar_meses(mes, -1), vip.sumar_meses(mes, -12)
    totales = {m: s["venta"] for m, s in serie.items()}

    if meses:
        faltan = [m for k in range(vip.meses_entre(meses[0], meses[-1]) + 1)
                  if (m := vip.sumar_meses(meses[0], k)) not in serie]
        if faltan:
            avisos.append({"tipo": "meses", "texto": f"Faltan meses en el medio: {', '.join(vip.nombre_mes(m) for m in faltan)}. "
                                                     "Lo que se compare con esos meses no se puede calcular."})

    if hoy and mes == hoy.replace(day=1):
        avisos.append({"tipo": "mes_incompleto", "texto": (
            f"{vip.nombre_mes(mes).capitalize()} todavía no terminó: el archivo trae solo una parte del mes y, contra "
            "el mes entero del año anterior, la venta da de menos.")})
    elif fila.get("dias_max"):
        referencias = [(m, serie[m]["dias_max"]) for m in (previo, anterior) if serie.get(m, {}).get("dias_max")]
        if referencias:
            m_ref, d_ref = max(referencias, key=lambda x: x[1] / dias_del_mes(x[0]))
            if fila["dias_max"] / dias_del_mes(mes) < d_ref / dias_del_mes(m_ref) - DIAS_DE_MENOS:
                avisos.append({"tipo": "mes_incompleto", "texto": (
                    f"En {vip.nombre_mes(mes)} el cliente que más días compró lo hizo {fila['dias_max']} de "
                    f"{dias_del_mes(mes)} días (en {vip.nombre_mes(m_ref)}, {d_ref} de {dias_del_mes(m_ref)}): "
                    "puede que el archivo no traiga el mes entero.")})

    for m in sorted({c[0] for c in cortadas}):
        archivos = sorted({c[1] for c in cortadas if c[0] == m})
        avisos.append({"tipo": "carga_cortada", "texto": (
            f"Hay datos de {vip.nombre_mes(m)} que vienen de una carga que no terminó (se cortó a la mitad o todavía "
            f"está subiendo: {', '.join(f'«{a}»' for a in archivos)}): pueden estar mezclados con los de antes. "
            "Si se cortó, volvé a cargar ese archivo.")})

    for dimension, (una, varias) in (("categoria", ("la categoría", "categorías")), ("sucursal", ("la sucursal", "sucursales"))):
        por_mes = ventas.get(dimension, {})
        contra = [m for m in (previo, anterior) if por_mes.get(m)]
        if not por_mes.get(mes) or not contra:
            continue
        faltan = faltantes(por_mes, mes, contra, totales)
        nuevas = aparecidas(por_mes, mes, contra, fila["venta"])
        if faltan:
            donde = " y en ".join(vip.nombre_mes(m) for m in contra if any(m in ms for ms in faltan.values()))
            avisos.append({"tipo": dimension, "texto": (
                f"Este mes no vino {una} {_lista(list(faltan))}, que estaba en {donde}." if len(faltan) == 1 else
                f"Este mes no vinieron {len(faltan)} {varias} que estaban en {donde}: {_lista(list(faltan))}.")
                + (" No se cuenta como venta perdida." if dimension == "categoria" else "")})
        if nuevas:
            nunca = " ni en ".join(vip.nombre_mes(m) for m in contra)
            avisos.append({"tipo": dimension, "texto": (
                f"Apareció {una} {_lista(nuevas)}, que no estaba en {nunca}." if len(nuevas) == 1 else
                f"Aparecieron {len(nuevas)} {varias} que no estaban en {nunca}: {_lista(nuevas)}.")
                + " Si es una que cambió de nombre, las comparaciones la cuentan como nueva."})

    for campo, que in CAMPOS.items():
        if fila["filas"] and not fila[campo] and any(s[campo] for s in serie.values()):
            avisos.append({"tipo": "vacio", "texto": (
                f"{que} para todos los clientes en {vip.nombre_mes(mes)}, y otros meses sí vino con datos.")})

    if previo in serie and serie[previo]["venta"] > 0 and fila["venta"] > 0:
        for campo, nombre in PROPORCIONES.items():
            ahora_pct = 100 * fila[campo] / fila["venta"]
            antes_pct = 100 * serie[previo][campo] / serie[previo]["venta"]
            if abs(ahora_pct - antes_pct) >= SALTO_PUNTOS:
                avisos.append({"tipo": "salto", "texto": (
                    f"{nombre} pasó de {_coma(antes_pct)}% a {_coma(ahora_pct)}% contra {vip.nombre_mes(previo)}: "
                    "revisá si cambió cómo viene en el archivo.")})

    for m in (mes, previo, anterior):
        if m not in serie or serie[m]["venta"] <= 0:
            continue
        venta = serie[m]["venta"]
        for dimension, que in (("categoria", "Las categorías"), ("sucursal", "Las sucursales")):
            suma = sum(ventas.get(dimension, {}).get(m, {}).values())
            if suma and not _cuadra(suma, venta):
                avisos.append({"tipo": "totales", "texto": (
                    f"{que} de {vip.nombre_mes(m)} suman {_plata(suma)} y la venta VIP de ese mes es {_plata(venta)} "
                    f"({_coma(abs(100 * (suma / venta - 1)))}% de diferencia): "
                    + ("los aportes de cada una no cierran con el total." if m in (mes, anterior)
                       else "lo que se compare con ese mes puede no cerrar."))})

    for m in (mes, previo, anterior):
        antes_de_m = vip.sumar_meses(m, -1)
        if m in serie and antes_de_m in serie and serie[antes_de_m]["clientes"] \
                and serie[m]["clientes"] < (1 - CAIDA_DE_CLIENTES) * serie[antes_de_m]["clientes"]:
            caida = 100 * (1 - serie[m]["clientes"] / serie[antes_de_m]["clientes"])
            avisos.append({"tipo": "clientes", "texto": (
                f"En {vip.nombre_mes(m)} compraron {_miles(serie[m]['clientes'])} clientes, {_coma(caida, 0)}% menos que en "
                f"{vip.nombre_mes(antes_de_m)}: revisá que el archivo de {vip.nombre_mes(m)} esté completo.")})

    if fila["clientes"] and fila["margen_no_positivo"] >= MARGEN_NO_POSITIVO * fila["clientes"]:
        avisos.append({"tipo": "margen", "texto": (
            f"{_miles(fila['margen_no_positivo'])} clientes que compraron ({_coma(100 * fila['margen_no_positivo'] / fila['clientes'], 0)}%) "
            "tienen margen cero o negativo.")})

    if listas:
        a1, a0 = listas["anio"], listas["anio_antes"]
        solo1, solo0 = listas["solo_ahora"], listas["solo_antes"]
        p1 = solo1 / listas["clientes_ahora"] if listas["clientes_ahora"] else 0
        p0 = solo0 / listas["clientes_antes"] if listas["clientes_antes"] else 0
        if p1 >= LISTA_DISTINTA or (p0 >= LISTA_DISTINTA_ANTES and listas.get("meses_ahora", 12) >= 3):
            archivos = "; ".join(f"{anio}: {', '.join(f'«{x}»' for x in nombres)}"
                                 for anio, nombres in ((a0, listas.get("archivos_antes") or []),
                                                       (a1, listas.get("archivos_ahora") or [])) if nombres)
            avisos.append({"tipo": "listas", "texto": (
                f"«Mismos clientes» puede no cumplirse: {_miles(solo1)} {'cliente' if solo1 == 1 else 'clientes'} "
                f"({_coma(100 * p1, 0)}%) {'tiene' if solo1 == 1 else 'tienen'} compras en {a1} y ninguna en {a0}, "
                f"y {_miles(solo0)} ({_coma(100 * p0, 0)}%) al revés. Puede que las "
                f"cargas de cada año traigan listas distintas de clientes VIP{f' ({archivos})' if archivos else ''}: "
                "si es así, la comparación contra el año anterior mezcla listas.")})
    return avisos


def _coma(x: float, decimales: int = 1) -> str:
    return f"{x:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _plata(n: float) -> str:
    return f"$ {_coma(n / 1_000_000)} M" if abs(n) >= 1_000_000 else f"$ {_miles(round(n))}"


def fuentes_por_mes(cargas: list[dict]) -> dict[date, tuple[int, str]]:
    """De qué carga vienen los datos de cada mes: la última que terminó con ese mes (una carga nueva
    reemplaza los meses que trae). `cargas`: de vip_cargas, en el orden en que se hicieron. Pura."""
    fuentes: dict[date, tuple[int, str]] = {}
    for c in cargas:
        if c["estado"] != "lista":
            continue
        for texto in c["meses"] or []:
            try:
                fuentes[vip.mes_de(texto)] = (c["id"], c["archivo"])
            except ValueError:
                continue
    return fuentes


# ---------------------------------------------------------------------------
# Lo de la base (todo agregado en Postgres)
# ---------------------------------------------------------------------------

async def _serie(db: AsyncSession) -> dict[date, dict]:
    """Los totales de cada mes, con lo que hace falta para la calidad. Una sola
    pasada por vip_cliente_mes, agrupada en la base."""
    m = VipClienteMes
    filas = await db.execute(
        select(
            m.mes, func.sum(m.venta), func.sum(m.margen), func.count().filter(m.venta > 0), func.sum(m.tickets),
            func.sum(m.venta_ecommerce), func.sum(m.venta_smart), func.sum(m.venta_marca_propia), func.count(),
            func.count().filter(m.venta_ecommerce > 0), func.count().filter(m.venta_smart > 0),
            func.count().filter(m.venta_marca_propia > 0), func.count(m.sucursal), func.count(m.categorias),
            func.count().filter((m.venta > 0) & (m.margen <= 0)), func.max(m.dias),
        ).group_by(m.mes).order_by(m.mes)
    )
    claves = ("venta", "margen", "clientes", "tickets", "venta_ecommerce", "venta_smart", "venta_marca_propia", "filas",
              "con_ecommerce", "con_smart", "con_marca_propia", "con_sucursal", "con_categorias", "margen_no_positivo",
              "dias_max")
    return {f[0]: {k: int(v or 0) for k, v in zip(claves, f[1:])} for f in filas.all()}


async def _dimensiones(db: AsyncSession, meses: list[date]) -> dict[str, dict[str, dict[date, Dim]]]:
    """categoria/sucursal/canal/marca_propia → nombre → mes → Dim. Son pocas filas."""
    d = VipMesDimension
    filas = await db.execute(select(d.dimension, d.valor, d.mes, d.venta, d.margen, d.tickets, d.clientes)
                             .where(d.mes.in_(meses)))
    salida: dict[str, dict[str, dict[date, Dim]]] = {dim: {} for dim in vip.DIMENSIONES}
    for dimension, valor, mes, venta, margen, tickets, clientes in filas.all():
        if dimension in salida:
            salida[dimension].setdefault(valor, {})[mes] = Dim(int(venta or 0), int(margen or 0), int(tickets or 0),
                                                               int(clientes or 0))
    return salida


async def _segmentos(db: AsyncSession, mes: date, anterior: date) -> list[dict]:
    """La venta de este mes y la del mismo mes del año anterior, por estado de
    hoy de cada cliente (el que tiene en la foto del último mes cargado)."""
    m, c = VipClienteMes, VipCliente
    filas = await db.execute(
        select(c.segmento,
               func.count().filter((m.mes == mes) & (m.venta > 0)), func.count().filter((m.mes == anterior) & (m.venta > 0)),
               func.sum(m.venta).filter(m.mes == mes), func.sum(m.venta).filter(m.mes == anterior))
        .select_from(m).outerjoin(c, c.id_cliente == m.id_cliente)
        .where(m.mes.in_([mes, anterior])).group_by(c.segmento)
    )
    return [{"segmento": s or "Sin estado", "clientes": int(n1), "clientes_antes": int(n0), "venta": int(v1 or 0),
             "venta_antes": int(v0 or 0)} for s, n1, n0, v1, v0 in filas.all()]


_FRECUENCIA = """
    SELECT id_cliente, v_antes - v_ahora AS perdida FROM (
        SELECT id_cliente,
               COALESCE(SUM(dias) FILTER (WHERE mes BETWEEN :desde AND :hasta), 0) AS d_ahora,
               COALESCE(SUM(dias) FILTER (WHERE mes BETWEEN :desde_antes AND :hasta_antes), 0) AS d_antes,
               COALESCE(SUM(venta) FILTER (WHERE mes BETWEEN :desde AND :hasta), 0) AS v_ahora,
               COALESCE(SUM(venta) FILTER (WHERE mes BETWEEN :desde_antes AND :hasta_antes), 0) AS v_antes
        FROM vip_cliente_mes
        WHERE mes BETWEEN :desde AND :hasta OR mes BETWEEN :desde_antes AND :hasta_antes
        GROUP BY id_cliente
    ) x
    WHERE d_antes - d_ahora >= :menos_dias
"""


def _params_frecuencia(mes: date) -> dict:
    anterior = vip.sumar_meses(mes, -12)
    return {"desde": vip.sumar_meses(mes, -(MESES_FRECUENCIA - 1)), "hasta": mes,
            "desde_antes": vip.sumar_meses(anterior, -(MESES_FRECUENCIA - 1)), "hasta_antes": anterior,
            "menos_dias": MENOS_DIAS_POR_MES * MESES_FRECUENCIA}


async def _grupo_frecuencia(db: AsyncSession, mes: date) -> tuple[int, int]:
    fila = (await db.execute(text(
        f"SELECT COUNT(*), COALESCE(SUM(GREATEST(perdida, 0)), 0) FROM ({_FRECUENCIA}) g"
    ), _params_frecuencia(mes))).one()
    return int(fila[0]), int(fila[1])


def _falta_para_frecuencia(mes: date, cargados) -> str | None:
    """Qué falta cargar para comparar la frecuencia de `mes` (los 6 meses de la regla), o None."""
    faltan = [m for m in meses_para_frecuencia(mes) if m not in cargados]
    if not faltan:
        return None
    return f"Hace falta cargar {_meses_en_palabras(faltan)} para comparar."


async def _categorias_conocidas(db: AsyncSession) -> list[str]:
    """Las categorías que vinieron en los archivos: las de los totales de cada mes y las principales de cada cliente."""
    d = VipMesDimension
    de_meses = (await db.execute(select(distinct(d.valor)).where(d.dimension == "categoria"))).scalars().all()
    de_clientes = (await db.execute(select(distinct(VipCliente.categoria)).where(VipCliente.categoria.is_not(None)))).scalars().all()
    return [*de_meses, *(c for c in de_clientes if c not in set(de_meses))]


def _del_ultimo_analisis():
    """Lo del último análisis de Valentina (cada análisis pisa cliente por cliente y nada borra a los que no
    vinieron: un análisis viejo no se mezcla con el nuevo)."""
    return VipClienteValentina.mes == select(func.max(VipClienteValentina.mes)).scalar_subquery()


async def _de_valentina(db: AsyncSession, conocidas: list[str]) -> dict[str, tuple[dict[str, set[int]], int]]:
    """"dejo"/"descubrio" → (categoría del archivo → clientes, cuántos tienen algo que no es una categoría).
    Solo el último análisis de Valentina y solo clientes que están en los datos."""
    v, c = VipClienteValentina, VipCliente
    filas = (await db.execute(
        select(v.id_cliente, v.dejo, v.descubrio).join(c, c.id_cliente == v.id_cliente)
        .where(_del_ultimo_analisis(), or_(and_(v.dejo.is_not(None), v.dejo != ""),
                                           and_(v.descubrio.is_not(None), v.descubrio != "")))
    )).all()
    salida: dict[str, tuple[dict[str, set[int]], int]] = {}
    for k, campo in enumerate(("dejo", "descubrio")):
        por_categoria: dict[str, set[int]] = {}
        sin_clasificar = 0
        for fila in filas:
            categorias, raro = leer_categorias(fila[1 + k], conocidas, campo)
            sin_clasificar += raro
            for categoria in categorias:
                por_categoria.setdefault(categoria, set()).add(int(fila[0]))
        salida[campo] = (por_categoria, sin_clasificar)
    return salida


_VENTA_POR_CATEGORIA = r"""
    WITH pares AS (
        SELECT * FROM unnest(CAST(:ids AS bigint[]), CAST(:cats AS text[]), CAST(:campos AS text[]),
                             CAST(:desdes AS date[]), CAST(:hastas AS date[])) AS p(id_cliente, categoria, campo, desde, hasta)
    ), meses AS (
        SELECT p.campo, p.categoria, ';' || lower(m.categorias) AS cats, ';' || lower(left(p.categoria, 60)) || '=' AS clave
        FROM pares p
        JOIN vip_cliente_mes m ON m.id_cliente = p.id_cliente AND m.mes BETWEEN p.desde AND p.hasta
        WHERE m.categorias IS NOT NULL
    )
    SELECT campo, categoria, COALESCE(SUM(CAST(substring(split_part(substr(cats, strpos(cats, clave) + length(clave)), ';', 1)
                                                        from '^\s*(-?[0-9]+)') AS bigint)) FILTER (WHERE strpos(cats, clave) > 0), 0)
    FROM meses GROUP BY campo, categoria
"""


def _ventanas(ref: date) -> dict[str, tuple[date, date]]:
    """Dónde se mira lo que compraban de la categoría: si la dejaron, en los 12 meses antes de los últimos 3;
    si la descubrieron, en los últimos 3."""
    return {"dejo": (vip.sumar_meses(ref, -14), vip.sumar_meses(ref, -3)),
            "descubrio": (vip.sumar_meses(ref, -(MESES_FRECUENCIA - 1)), ref)}


async def _venta_por_trimestre(db: AsyncSession, grupos: dict[str, dict[str, set[int]]], ref: date,
                               meses_cargados: set[date]) -> dict[str, dict[str, int]]:
    """Lo que esos clientes compraban (o compran) de la categoría por
    trimestre, en la ventana de cada campo (ver `_ventanas`), de sus 3
    categorías principales de cada mes, que es lo que trae vip_cliente_mes:
    es un piso. En la base, de una vez."""
    ventanas = _ventanas(ref)
    ids, cats, campos, desdes, hastas = [], [], [], [], []
    for campo, por_categoria in grupos.items():
        for categoria, clientes in por_categoria.items():
            for i in clientes:
                ids.append(i)
                cats.append(categoria)
                campos.append(campo)
                desdes.append(ventanas[campo][0])
                hastas.append(ventanas[campo][1])
    salida: dict[str, dict[str, int]] = {campo: {} for campo in grupos}
    if not ids:
        return salida
    filas = (await db.execute(text(_VENTA_POR_CATEGORIA), {"ids": ids, "cats": cats, "campos": campos,
                                                            "desdes": desdes, "hastas": hastas})).all()
    trimestres = {}
    for campo, (desde, hasta) in ventanas.items():
        meses = sum(1 for k in range(vip.meses_entre(desde, hasta) + 1) if vip.sumar_meses(desde, k) in meses_cargados)
        trimestres[campo] = meses / 3
    for campo, categoria, venta in filas:
        salida[campo][categoria] = round(int(venta) / trimestres[campo]) if trimestres.get(campo) else 0
    return salida


async def _cargas(db: AsyncSession) -> list[dict]:
    """Las cargas, en el orden en que se hicieron (son pocas)."""
    c = VipCarga
    filas = await db.execute(select(c.id, c.archivo, c.meses, c.estado, c.created_at, c.terminada_at).order_by(c.id))
    return [{"id": i, "archivo": a, "meses": ms or [], "estado": e, "creada": cr, "terminada": t}
            for i, a, ms, e, cr, t in filas.all()]


async def _cortadas(db: AsyncSession, cargas: list[dict], meses: list[date]) -> list[tuple[date, str]]:
    """(mes, archivo) de los meses mirados que tienen filas de una carga que no terminó. Solo si hay alguna
    carga así con esos meses (casi nunca): una carga que después se rehízo entera ya no tiene filas."""
    textos = {m.strftime("%Y-%m") for m in meses}
    abiertas = {c["id"]: c["archivo"] for c in cargas if c["estado"] == "cargando" and textos & set(c["meses"])}
    if not abiertas:
        return []
    filas = await db.execute(select(distinct(VipClienteMes.mes), VipClienteMes.carga_id)
                             .where(VipClienteMes.carga_id.in_(list(abiertas)), VipClienteMes.mes.in_(meses)))
    return [(m, abiertas[i]) for m, i in filas.all()]


_LISTAS = """
    SELECT COUNT(*) FILTER (WHERE a0), COUNT(*) FILTER (WHERE a1),
           COUNT(*) FILTER (WHERE a0 AND NOT a1), COUNT(*) FILTER (WHERE a1 AND NOT a0)
    FROM (SELECT id_cliente, bool_or(mes < :corte) AS a0, bool_or(mes >= :corte) AS a1
          FROM vip_cliente_mes WHERE mes >= :desde AND mes < :hasta GROUP BY id_cliente) x
"""


async def _listas(db: AsyncSession, mes: date, serie: dict[date, dict], fuentes: dict[date, tuple[int, str]]) -> dict | None:
    """Para «mismos clientes»: cuántos clientes tienen compras en el año del mes y ninguna en el anterior, y al
    revés. Solo si los dos años vienen de cargas distintas (un mismo archivo con los dos años trae una sola
    lista): en producción, dos cargas del mismo 2025."""
    a1, a0 = mes.year, mes.year - 1
    meses1 = [m for m in serie if m.year == a1]
    meses0 = [m for m in serie if m.year == a0]
    if not meses1 or not meses0:
        return None
    de1, de0 = {fuentes.get(m) for m in meses1}, {fuentes.get(m) for m in meses0}
    if de1 == de0 and len(de1) == 1 and None not in de1:
        return None
    c0, c1, solo0, solo1 = (await db.execute(text(_LISTAS), {
        "desde": date(a0, 1, 1), "corte": date(a1, 1, 1), "hasta": date(a1 + 1, 1, 1)})).one()
    return {"anio": a1, "anio_antes": a0, "clientes_ahora": int(c1), "clientes_antes": int(c0),
            "solo_ahora": int(solo1), "solo_antes": int(solo0), "meses_ahora": len(meses1),
            "archivos_ahora": sorted({f[1] for f in de1 if f}), "archivos_antes": sorted({f[1] for f in de0 if f})}


async def gestion(db: AsyncSession, mes: date | None = None, hoy: date | None = None) -> dict | None:
    """El informe del mes (por defecto, el último cargado). None si no hay
    datos; ValueError si ese mes no está cargado. `hoy`: para saber si el mes
    todavía no terminó (por defecto, hoy en Montevideo)."""
    serie = await _serie(db)
    if not serie:
        return None
    meses = sorted(serie)
    ultimo = meses[-1]
    mes = mes or ultimo
    if mes not in serie:
        raise ValueError(f"No hay datos de {vip.nombre_mes(mes)}")
    anterior, previo = vip.sumar_meses(mes, -12), vip.sumar_meses(mes, -1)
    hay_anterior = anterior in serie
    factor = dias_del_mes(mes) / dias_del_mes(anterior)
    fila, fila_ant = serie[mes], serie.get(anterior)

    # El año hasta este mes contra los mismos meses del año anterior (solo los que están en los dos).
    del_anio = [m for m in (date(mes.year, k, 1) for k in range(1, mes.month + 1)) if m in serie]
    pares = [(m, vip.sumar_meses(m, -12)) for m in del_anio if vip.sumar_meses(m, -12) in serie]
    dias_ahora = sum(dias_del_mes(a) for a, _ in pares)
    factor_anio = dias_ahora / sum(dias_del_mes(b) for _, b in pares) if pares else 1.0
    comp = {k: sum(serie[a][k] for a, _ in pares) for k in ("venta", "margen")}
    comp_antes = {k: sum(serie[b][k] for _, b in pares) * factor_anio for k in ("venta", "margen")}
    acumulado = {
        "desde": del_anio[0].strftime("%Y-%m") if del_anio else None, "hasta": mes.strftime("%Y-%m"),
        "meses": len(del_anio), "meses_comparados": len(pares),
        "venta": sum(serie[m]["venta"] for m in del_anio), "margen": sum(serie[m]["margen"] for m in del_anio),
        "venta_comparable": comp["venta"], "venta_antes": round(comp_antes["venta"]) if pares else None,
        "margen_comparable": comp["margen"], "margen_antes": round(comp_antes["margen"]) if pares else None,
        "variacion": variacion(comp["venta"], comp_antes["venta"]) if pares else None,
        "variacion_margen": variacion(comp["margen"], comp_antes["margen"]) if pares else None,
        "por_dia": bool(pares) and abs(factor_anio - 1) > 1e-9,
    }

    def pct(f: dict | None, k: str) -> float | None:
        return _pct(f[k], f["venta"]) if f and f["venta"] > 0 else None

    venta_antes_aj = fila_ant["venta"] * factor if fila_ant else None
    margen_puntos = puntos_de_margen(fila["margen"], fila["venta"], fila_ant["margen"], fila_ant["venta"]) if fila_ant else None
    resumen = {
        "venta": {"ahora": fila["venta"], "antes": round(venta_antes_aj) if fila_ant else None,
                  "diferencia": round(fila["venta"] - venta_antes_aj) if fila_ant else None,
                  "variacion": variacion(fila["venta"], venta_antes_aj)},
        "margen": {"ahora": fila["margen"], "antes": round(fila_ant["margen"] * factor) if fila_ant else None,
                   "variacion": variacion(fila["margen"], fila_ant["margen"] * factor) if fila_ant else None,
                   "pct": pct(fila, "margen"), "pct_antes": pct(fila_ant, "margen"), "puntos": margen_puntos},
        "clientes": {"ahora": fila["clientes"], "antes": fila_ant["clientes"] if fila_ant else None,
                     "variacion": variacion(fila["clientes"], fila_ant["clientes"] if fila_ant else None)},
        "acumulado": acumulado,
    }
    descomposicion = lmdi(
        (fila["clientes"], fila["tickets"], fila["venta"]),
        (fila_ant["clientes"], fila_ant["tickets"] * factor, fila_ant["venta"] * factor),
    ) if fila_ant else None

    # Sucursales y categorías: este mes, el anterior y el del año anterior. Las que pesaban algo el año
    # anterior y este mes no vinieron en el archivo van aparte («no vino»), no como venta perdida.
    dims = await _dimensiones(db, [mes, previo, anterior])
    ventas = {dim: {m: {valor: x[m].venta for valor, x in dims[dim].items() if m in x} for m in (mes, previo, anterior)}
              for dim in ("categoria", "sucursal")}
    totales = {m: serie[m]["venta"] for m in (mes, previo, anterior) if m in serie}
    base = venta_antes_aj or 0
    por_dimension, ausentes, cuadra = {}, {}, {}
    for dimension in ("sucursal", "categoria"):
        no_vino = faltantes(ventas[dimension], mes, [anterior], totales) if hay_anterior else {}
        ausentes[dimension] = sorted(
            ({"valor": v, "venta_antes": round(dims[dimension][v][anterior].venta * factor)} for v in no_vino),
            key=lambda x: (-x["venta_antes"], x["valor"]))
        filas = {}
        for valor, por_mes in dims[dimension].items():
            ahora, antes = por_mes.get(mes), por_mes.get(anterior)
            if valor not in no_vino and ((ahora and ahora.venta) or (antes and antes.venta)):
                filas[valor] = (ahora.venta if ahora else 0, antes.venta if antes else 0, ahora.clientes if ahora else 0)
        por_dimension[dimension] = aportes(filas, base, factor) if hay_anterior else [
            {"valor": v, "venta": a, "venta_antes": None, "diferencia": None, "variacion": None, "puntos": None,
             "clientes": n} for v, (a, _, n) in sorted(filas.items(), key=lambda x: -x[1][0])]
        # Si no vino ninguna (un archivo sin esa columna), no hay puntos que digan nada: no se avisa.
        cuadra[dimension] = not ventas[dimension][mes] or (
            not no_vino and _cuadra(sum(ventas[dimension][mes].values()), fila["venta"])
            and (not hay_anterior or _cuadra(sum(ventas[dimension][anterior].values()), fila_ant["venta"])))
    # Cada categoría, también repartida en clientes × compras por cliente × gasto por compra.
    for fila_cat in por_dimension["categoria"]:
        por_mes = dims["categoria"].get(fila_cat["valor"], {})
        fila_cat["factores"] = efectos_de(por_mes.get(mes), por_mes.get(anterior), factor) if hay_anterior else None
    sin_venir = {a["valor"] for a in ausentes["categoria"]}
    ceros = Dim(0, 0, 0, 0)
    margen_por_categoria = descomponer_margen({
        valor: (x.get(mes, ceros).venta, x.get(mes, ceros).margen, x.get(anterior, ceros).venta, x.get(anterior, ceros).margen)
        for valor, x in dims["categoria"].items()
        if valor not in sin_venir and (x.get(mes, ceros).venta or x.get(anterior, ceros).venta)
    }, factor) if hay_anterior else None
    canales = reparto({v: (x.get(mes), x.get(anterior) if hay_anterior else None) for v, x in dims["canal"].items()
                       if mes in x or (hay_anterior and anterior in x)}, factor)
    marca_propia = reparto({v: (x.get(mes), x.get(anterior) if hay_anterior else None)
                            for v, x in dims["marca_propia"].items() if mes in x or (hay_anterior and anterior in x)}, factor)

    segmentos = []
    for s in await _segmentos(db, mes, anterior):
        antes = s["venta_antes"] * factor
        segmentos.append({**s, "venta_antes": round(antes) if hay_anterior else None,
                          "diferencia": round(s["venta"] - antes) if hay_anterior else None,
                          "variacion": variacion(s["venta"], antes) if hay_anterior else None,
                          "puntos": round(100 * (s["venta"] - antes) / base, 2) if hay_anterior and base else None})
    orden_seg = {s: i for i, s in enumerate(vip.SEGMENTOS)}
    segmentos.sort(key=lambda s: orden_seg.get(s["segmento"], 99))

    # Lo de Valentina: su último análisis de cada cliente, solo de los clientes que están en los datos.
    v, c = VipClienteValentina, VipCliente
    vigente = _del_ultimo_analisis()
    resumen_val = (await db.execute(
        select(func.count(), func.max(v.mes), func.count(v.riesgo_abandono),
               func.count().filter(v.potencial_mensual > 0), func.coalesce(func.sum(v.potencial_mensual), 0))
        .select_from(v).join(c, c.id_cliente == v.id_cliente).where(vigente)
    )).one()
    mes_val = resumen_val[1]
    alto = (await db.execute(
        select(func.count(), func.coalesce(func.sum(c.venta_3m), 0))
        .select_from(v).join(c, c.id_cliente == v.id_cliente).where(vigente, v.riesgo_abandono >= RIESGO_ALTO)
    )).one()
    proxima = (await db.execute(
        select(v.proxima_categoria, func.count(), func.coalesce(func.sum(v.potencial_mensual), 0), func.avg(v.probabilidad_proxima))
        .select_from(v).join(c, c.id_cliente == v.id_cliente)
        .where(vigente, v.proxima_categoria.is_not(None), v.proxima_categoria != "")
        .group_by(v.proxima_categoria).order_by(func.count().desc(), v.proxima_categoria).limit(6)
    )).all()

    # Grupos para accionar.
    grupos: list[dict] = []
    if resumen_val[2]:
        grupos.append({"clave": GRUPO_RIESGO, "clientes": int(alto[0]), "venta_en_juego": int(alto[1])})
    else:
        grupos.append({"clave": GRUPO_RIESGO, "clientes": None, "venta_en_juego": None,
                       "falta": "Valentina todavía no publicó la probabilidad de abandono de cada cliente."})
    falta_frecuencia = _falta_para_frecuencia(mes, serie)
    if falta_frecuencia:
        grupos.append({"clave": GRUPO_FRECUENCIA, "clientes": None, "venta_en_juego": None, "falta": falta_frecuencia})
    else:
        n, en_juego = await _grupo_frecuencia(db, mes)
        grupos.append({"clave": GRUPO_FRECUENCIA, "clientes": n, "venta_en_juego": en_juego})
    leidos = await _de_valentina(db, await _categorias_conocidas(db)) if mes_val else {}
    (dejaron, sin_dejaron), (descubrieron, sin_descubrieron) = leidos.get("dejo", ({}, 0)), leidos.get("descubrio", ({}, 0))
    plata_val = await _venta_por_trimestre(db, {"dejo": dejaron, "descubrio": descubrieron}, mes_val, set(serie)) \
        if dejaron or descubrieron else {"dejo": {}, "descubrio": {}}
    for prefijo, por_categoria, sin_clasificar, campo, que in (
            (GRUPO_DEJARON, dejaron, sin_dejaron, "dejo", "dejó"),
            (GRUPO_DESCUBRIERON, descubrieron, sin_descubrieron, "descubrio", "empezó a comprar")):
        if por_categoria:
            # Si la categoría no está entre sus 3 principales de ningún mes, no hay con qué estimarla: sin dato, no $ 0.
            filas_g = [{"clave": prefijo + cat, "clientes": len(ids), "venta_en_juego": plata_val[campo].get(cat) or None,
                        "categoria": cat} for cat, ids in por_categoria.items()]
            filas_g.sort(key=lambda gr: (-(gr["venta_en_juego"] or 0), -gr["clientes"], gr["categoria"]))
            grupos.extend(filas_g)
        else:
            grupos.append({"clave": prefijo, "clientes": None, "venta_en_juego": None, "falta": (
                f"Lo que Valentina escribió que {que} {_miles(sin_clasificar)} "
                f"{'cliente' if sin_clasificar == 1 else 'clientes'} no nombra ninguna categoría del archivo: no arma grupo."
                if sin_clasificar else f"Valentina todavía no publicó qué categorías {que} cada cliente.")})
    for gr in grupos:
        gr.setdefault("falta", None)
        cat = gr.pop("categoria", None)
        prefijo = GRUPO_DEJARON if gr["clave"].startswith(GRUPO_DEJARON) else (
            GRUPO_DESCUBRIERON if gr["clave"].startswith(GRUPO_DESCUBRIERON) else None)
        if gr["clave"] == GRUPO_DEJARON:
            gr["nombre"] = "Dejaron una categoría"
        elif gr["clave"] == GRUPO_DESCUBRIERON:
            gr["nombre"] = "Descubrieron una categoría"
        else:
            gr["nombre"] = nombre_del_grupo(gr["clave"])
        gr["accion"] = (ACCIONES[prefijo].format(categoria=cat or "la categoría") if prefijo else ACCIONES[gr["clave"]])
        gr["regla"] = _regla_del_grupo(gr["clave"])

    # Los clientes con más venta expuesta: lo que compraban por trimestre × su probabilidad de abandono.
    trimestral = func.greatest(c.venta_3m, c.venta_3m_antes)
    expuesta = trimestral * v.riesgo_abandono
    expuestos = (await db.execute(
        select(c.id_cliente, c.segmento, c.riesgo, v.riesgo_abandono, trimestral, expuesta, v.accion)
        .join(v, v.id_cliente == c.id_cliente).where(vigente, v.riesgo_abandono.is_not(None))
        .order_by(expuesta.desc(), c.id_cliente).limit(CLIENTES_EXPUESTOS)
    )).all()

    recuperar = (await db.execute(
        select(func.count(), func.coalesce(func.sum(func.greatest(c.venta_3m_antes - c.venta_3m, 0)), 0))
        .where(c.segmento.in_(("Bajando", "En riesgo")))
    )).one()
    sucursal_principal = (await db.execute(
        select(c.sucursal, func.count(), func.coalesce(func.sum(c.venta_12m), 0),
               func.count().filter(c.segmento.in_(("Bajando", "En riesgo", "Perdido"))))
        .group_by(c.sucursal).order_by(func.coalesce(func.sum(c.venta_12m), 0).desc())
    )).all()

    informes = (await db.execute(select(VipInforme.prediccion).order_by(VipInforme.id.desc()).limit(24))).scalars().all()

    # La calidad de los datos.
    cargas = await _cargas(db)
    lista = next((x for x in reversed(cargas) if x["estado"] == "lista"), None)
    cortadas = await _cortadas(db, cargas, [m for m in (mes, previo, anterior) if m in serie])
    listas = await _listas(db, mes, serie, fuentes_por_mes(cargas)) if hay_anterior else None
    total_filas = fila["filas"]
    nunca = [campo for campo in ("con_ecommerce", "con_marca_propia", "con_smart") if not any(s[campo] for s in serie.values())]
    cobertura = [
        {"campo": "Sucursal donde más compró", "con_dato": fila["con_sucursal"], "total": total_filas, "nota": None},
        {"campo": "Sus 3 categorías principales", "con_dato": fila["con_categorias"], "total": total_filas, "nota": None},
        *({"campo": NOMBRE_DEL_CAMPO[campo], "con_dato": None, "total": total_filas,
           "nota": "en cero en todos los meses: el archivo no la trae"} for campo in nunca),
        {"campo": "Sexo", "con_dato": None, "total": total_filas, "nota": None},
        {"campo": "Fecha de nacimiento", "con_dato": None, "total": total_filas, "nota": None},
        {"campo": "Promoción en cada línea del ticket", "con_dato": None, "total": total_filas, "nota": None},
    ]
    # Lo que hicieron los clientes este mes (conductas, no datos que faltan).
    controles = []
    if "con_ecommerce" not in nunca:
        controles.append({"control": "Compraron online (e-commerce)", "clientes": fila["con_ecommerce"], "de": total_filas})
    if "con_marca_propia" not in nunca:
        controles.append({"control": "Compraron marca propia", "clientes": fila["con_marca_propia"], "de": total_filas})
    controles.append({"control": "Compraron con margen cero o negativo", "clientes": fila["margen_no_positivo"],
                      "de": fila["clientes"]})

    return {
        "mes": mes.strftime("%Y-%m"), "ultimo_mes": ultimo.strftime("%Y-%m"), "primer_mes": meses[0].strftime("%Y-%m"),
        "anterior": anterior.strftime("%Y-%m"), "hay_anterior": hay_anterior,
        "dias": {"mes": dias_del_mes(mes), "anterior": dias_del_mes(anterior)},
        "por_dia": hay_anterior and abs(factor - 1) > 1e-9,
        "serie": [{"mes": m.strftime("%Y-%m"), "venta": s["venta"], "margen": s["margen"], "clientes": s["clientes"],
                   "tickets": s["tickets"]} for m, s in serie.items()],
        "resumen": resumen,
        "descomposicion": descomposicion,
        "sucursales": por_dimension["sucursal"],
        "categorias": por_dimension["categoria"],
        "ausentes": ausentes,
        "cuadra": cuadra,
        "canales": canales,
        "marca_propia": marca_propia,
        "margen_por_categoria": margen_por_categoria,
        "segmentos": segmentos,
        "grupos": grupos,
        "expuestos": [
            {"id_cliente": int(i), "segmento": s, "riesgo": int(r), "riesgo_abandono": round(float(p), 3),
             "venta_trimestral": int(t), "venta_expuesta": round(float(e)), "accion": a}
            for i, s, r, p, t, e, a in expuestos
        ],
        "valentina": {
            "mes": mes_val.strftime("%Y-%m") if mes_val else None, "clientes": int(resumen_val[0]),
            "con_probabilidad": int(resumen_val[2]),
            "riesgo_alto": {"clientes": int(alto[0]), "venta_3m": int(alto[1])},
            "potencial": {"clientes": int(resumen_val[3]), "mensual": int(resumen_val[4])},
            "proxima": [{"categoria": cat, "clientes": int(n), "potencial_mensual": int(pot),
                         "probabilidad": round(float(prob), 3) if prob is not None else None}
                        for cat, n, pot, prob in proxima],
            # Clientes distintos (uno que dejó dos categorías cuenta una vez) y los que escribió algo que no es una categoría.
            "dejaron": {"clientes": len(set().union(*dejaron.values())) if dejaron else 0, "sin_clasificar": sin_dejaron},
            "descubrieron": {"clientes": len(set().union(*descubrieron.values())) if descubrieron else 0,
                             "sin_clasificar": sin_descubrieron},
        },
        "aciertos": aciertos(list(informes), {m: s["venta"] for m, s in serie.items()}, ultimo),
        "recuperar": {"clientes": int(recuperar[0]), "venta": int(recuperar[1])},
        "sucursal_principal": [{"sucursal": s, "clientes": int(n), "venta_12m": int(v12), "bajando": int(b)}
                               for s, n, v12, b in sucursal_principal],
        "calidad": {
            "ultima_carga": {"archivo": lista["archivo"], "meses": lista["meses"],
                             "fecha": (lista["terminada"] or lista["creada"]).isoformat()
                             if (lista["terminada"] or lista["creada"]) else None} if lista else None,
            "avisos": avisos_de_calidad(mes=mes, meses=meses, serie=serie, ventas=ventas,
                                        hoy=hoy or hoy_en_uruguay(), cortadas=cortadas, listas=listas),
            "cobertura": cobertura,
            "controles": controles,
        },
        "definiciones": {
            "segmentos": [{"segmento": s, "regla": r} for s, r in vip.REGLAS_DE_SEGMENTO],
            "riesgo": vip.QUE_MIDE_EL_RIESGO,
            "riesgo_alto": RIESGO_ALTO, "menos_dias_por_mes": MENOS_DIAS_POR_MES, "meses_frecuencia": MESES_FRECUENCIA,
            "salto_puntos": SALTO_PUNTOS, "peso_minimo": PESO_MINIMO,
        },
    }


def _regla_del_grupo(clave: str) -> str:
    if clave == GRUPO_RIESGO:
        return (f"Valentina les da {round(100 * RIESGO_ALTO)}% o más de probabilidad de dejar de comprar. "
                "En juego: lo que compraron en los últimos 3 meses.")
    if clave == GRUPO_FRECUENCIA:
        return (f"Vienen {MENOS_DIAS_POR_MES} días o más por mes menos que hace un año (promedio de los últimos "
                f"{MESES_FRECUENCIA} meses contra los mismos del año anterior). En juego: lo que compran de menos en esos meses.")
    if clave.startswith(GRUPO_DESCUBRIERON):
        return ("Valentina vio que empezaron a comprar esa categoría (antes no la compraban); cuenta solo si nombra una "
                "categoría del archivo. Ganado: lo que compran de ella por trimestre en los últimos 3 meses (cuenta sus 3 "
                "categorías principales de cada mes, así que es un piso; si no está entre ellas, queda sin dato).")
    return ("Valentina vio que dejaron de comprar esa categoría (la compraban y hace 3 meses que no); cuenta solo si "
            "nombra una categoría del archivo. En juego: lo que compraban de ella por trimestre en el año anterior a esos "
            "3 meses (cuenta sus 3 categorías principales de cada mes, así que es un piso; si no está entre ellas, queda "
            "sin dato).")


async def ids_del_grupo(db: AsyncSession, clave: str, mes: date | None = None) -> tuple[str, list[int], dict]:
    """El nombre y los clientes de un grupo para accionar, ordenados, y qué se
    usó para armarla (el mes, para «Bajaron la frecuencia»; el análisis de
    Valentina, para los demás), para el registro. Las mismas reglas que
    `gestion`: ValueError si el grupo no existe o no se puede armar."""
    nombre = nombre_del_grupo(clave)
    v, c = VipClienteValentina, VipCliente
    if clave == GRUPO_FRECUENCIA:
        cargados = set((await db.execute(select(distinct(VipClienteMes.mes)))).scalars().all())
        if not cargados:
            raise ValueError("Todavía no hay datos cargados")
        mes = mes or max(cargados)
        if mes not in cargados:
            raise ValueError(f"No hay datos de {vip.nombre_mes(mes)}")
        falta = _falta_para_frecuencia(mes, cargados)
        if falta:
            raise ValueError(falta)
        ids = (await db.execute(text(f"SELECT id_cliente FROM ({_FRECUENCIA}) g"), _params_frecuencia(mes))).scalars().all()
        return nombre, sorted(int(i) for i in ids), {"mes": mes.strftime("%Y-%m")}
    mes_val = await db.scalar(select(func.max(v.mes)))
    if not mes_val:
        raise ValueError("Valentina todavía no publicó su análisis de cada cliente")
    usado = {"analisis": mes_val.strftime("%Y-%m")}
    if clave == GRUPO_RIESGO:
        ids = (await db.execute(select(v.id_cliente).join(c, c.id_cliente == v.id_cliente)
                                .where(v.mes == mes_val, v.riesgo_abandono >= RIESGO_ALTO))).scalars().all()
        return nombre, sorted(int(i) for i in ids), usado
    campo, prefijo = ("dejo", GRUPO_DEJARON) if clave.startswith(GRUPO_DEJARON) else ("descubrio", GRUPO_DESCUBRIERON)
    por_categoria, _ = (await _de_valentina(db, await _categorias_conocidas(db)))[campo]
    categoria = clave[len(prefijo):]
    if categoria not in por_categoria:
        raise ValueError(f"Nadie {'dejó' if campo == 'dejo' else 'empezó a comprar'} esa categoría según el último "
                         "análisis de Valentina")
    return nombre, sorted(int(i) for i in por_categoria[categoria]), usado


def nombre_de_archivo(nombre: str) -> str:
    """«Dejaron Almacén» → vip_grupo_dejaron_almacen.csv. Pura."""
    return "vip_grupo_" + (re.sub(r"[^a-z0-9]+", "_", _normal(nombre).lower()).strip("_") or "lista") + ".csv"


def csv_del_grupo(nombre: str, clave: str, ids: list[int]):
    """La lista para cargar en Salesforce: id de cliente, el grupo y si es de
    control (1: no se le manda la acción; 0: sí). Separada por ;, con las
    celdas de texto a prueba de fórmulas como las otras descargas."""
    control = repartir_control(ids, clave)
    grupo = vip._texto_csv(nombre)
    yield "id_cliente;grupo;control\n"
    for i in range(0, len(ids), 5000):
        yield "".join(f"{x};{grupo};{1 if x in control else 0}\n" for x in ids[i:i + 5000])
