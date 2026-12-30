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
tiene (la venta de la tienda, sexo y edad) la pantalla lo muestra como «Acá
va», sin inventar números. Los productos y las subcategorías (el detalle
comprimido) llegan después.

Los eventos comerciales (21/12/2026, Ivan: «se supone que la aplicación debe
conectarse con todo») salen del Calendario de la plataforma (calendario_barras)
y se miden con la venta por día que la carga guarda desde la 0121 (vip_dia y
vip_dia_categoria): ver app/services/clientes_vip_eventos.py.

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

Rápido (21/12/2026): con la base en Supabase cada consulta es un viaje de ida
y vuelta (25 a 40 ms desde Render), y el informe hacía 17. Ahora lo de la base
sale de una consulta (y otra si hay grupos de Valentina o listas que
comparar), y el informe ya armado queda guardado en la base
(vip_gestion_guardada) hasta que cambian los datos: ver `informe`.

Etapa 3 (21/12/2026, Carolina y Emilia): el filtro general. El informe de un
grupo (por sucursal principal, canal, estado, quintil de gasto y tipo) sale de
la misma consulta con la lista de clientes adentro (_TODO_FILTRADO), las
categorías del cubo del mes y lo que no se puede filtrar, como sin filtro y
dicho en `no_se_puede`. También queda guardado, por filtro: ver
`informe_filtrado` y app/services/clientes_vip_filtro.py.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import and_, distinct, func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.alcance import hoy_en_uruguay
from app.models.clientes_vip import (
    VipCliente,
    VipClienteMes,
    VipClienteValentina,
    VipMesDimension,
)
from app.services import clientes_vip as vip
from app.services import clientes_vip_alertas_reglas as reglas_alertas
from app.services import clientes_vip_eventos as ev
from app.services import clientes_vip_filtro as filtro_vip
from app.services import clientes_vip_reglas as reglas
# El LMDI y lo de los meses viven en clientes_vip_reglas (los usa también el trabajo de la etapa 2): se vuelven a
# exportar acá con el mismo nombre.
from app.services.clientes_vip_reglas import (  # noqa: F401
    _cerrar_al_peso, _media_log, clave_de_nombre, dias_del_mes, lmdi, variacion,
)

logger = logging.getLogger(__name__)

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
GRUPO_SEGMENTO = "segmento"           # el grupo del filtro general (etapa 3); su control va por «segmento:<filtro>»
GRUPO_NO_CALIFICARIAN = "no_calificarian"  # etapa 6 (#15): los VIP que con la regla de selección hoy no calificarían

ACCIONES = {
    GRUPO_RIESGO: "Contacto personal o un beneficio para que se queden (por ejemplo, un cupón de lo que más compran).",
    GRUPO_FRECUENCIA: "Un beneficio por volver en la semana: descuento en la próxima compra o envío sin cargo.",
    GRUPO_DEJARON: "Cupón o recordatorio de {categoria} para que la vuelvan a comprar.",
    GRUPO_DESCUBRIERON: "Un beneficio en {categoria} para que la sigan comprando.",
    GRUPO_NO_CALIFICARIAN: "Un beneficio para que vuelvan a su nivel de compra antes de la próxima selección.",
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
    if clave == GRUPO_SEGMENTO:
        return "Segmento"
    if clave == GRUPO_RIESGO:
        return "Alto riesgo de abandono"
    if clave == GRUPO_FRECUENCIA:
        return "Bajaron la frecuencia"
    if clave == GRUPO_NO_CALIFICARIAN:
        return "No calificarían hoy"
    if clave.startswith(GRUPO_DEJARON) and clave[len(GRUPO_DEJARON):]:
        return f"Dejaron {clave[len(GRUPO_DEJARON):]}"
    if clave.startswith(GRUPO_DESCUBRIERON) and clave[len(GRUPO_DESCUBRIERON):]:
        return f"Descubrieron {clave[len(GRUPO_DESCUBRIERON):]}"
    if (alerta := reglas_alertas.tipo_de_la_clave(clave)) is not None:
        return reglas_alertas.nombre_del_grupo(alerta)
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


def unir_nombres(por_valor: dict[str | None, dict[date, Dim]]) -> dict[str | None, dict[date, Dim]]:
    """Las sucursales o categorías que son la misma escrita distinto en distintos archivos (Ivan, 21/12/2026: el panel
    decía que no vino «Atlantico» y que apareció «ATLANTICO»), juntas: un solo nombre, el del mes más nuevo en que
    vino (si ese mes vinieron las dos formas, la de más venta), con la venta, el margen, las compras y los clientes de
    cada mes sumados (un cliente anotado con las dos formas el mismo mes cuenta dos veces: pasa poco). Las que no
    se repiten quedan tal cual. Pura."""
    grupos: dict[str, list[str | None]] = {}
    for valor in por_valor:
        grupos.setdefault(clave_de_nombre(valor), []).append(valor)
    salida: dict[str | None, dict[date, Dim]] = {}
    for valores in grupos.values():
        if len(valores) == 1:
            salida[valores[0]] = por_valor[valores[0]]
            continue
        nombre = max(valores, key=lambda v: (max(por_valor[v]), por_valor[v][max(por_valor[v])].venta, str(v)))
        juntos: dict[date, Dim] = {}
        for v in valores:
            for m, d in por_valor[v].items():
                a = juntos.get(m)
                juntos[m] = d if a is None else Dim(a.venta + d.venta, a.margen + d.margen, a.tickets + d.tickets,
                                                    a.clientes + d.clientes)
        salida[nombre] = juntos
    return salida


def unir_sucursales_principales(filas) -> list[tuple]:
    """La tabla de la sucursal principal de cada cliente (sucursal, clientes, venta de 12 meses, bajando), con la
    misma sucursal escrita distinto en una sola fila (clave_de_nombre): el nombre de la que más vende, los números
    sumados (cada cliente tiene una sola sucursal principal: no se cuenta dos veces) y de más a menos venta. Pura."""
    juntas: dict[str, list] = {}
    for s, n, v12, b in filas:
        fila = juntas.get(clave_de_nombre(s))
        if fila is None:
            juntas[clave_de_nombre(s)] = [s, int(n or 0), int(v12 or 0), int(b or 0), int(v12 or 0)]
            continue
        if int(v12 or 0) > fila[4]:
            fila[0], fila[4] = s, int(v12 or 0)
        fila[1] += int(n or 0)
        fila[2] += int(v12 or 0)
        fila[3] += int(b or 0)
    return [tuple(f[:4]) for f in sorted(juntas.values(), key=lambda f: -f[2])]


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


def sin_comparar(dimension: str, por_mes: dict[date, dict[str, int]], mes: date, anterior: date, total: int) -> list[str]:
    """Las categorías que vinieron en `mes` (pesando PESO_MINIMO o más) y no en el archivo del mismo mes del año
    anterior, cuando ese archivo sí trae categorías: no hay contra qué compararlas, así que no son venta ganada (como
    una que no vino este mes no es venta perdida). Una que cambió de nombre entre los dos años queda de los dos lados.
    Las sucursales no: una nueva sí suma venta. Pura."""
    if dimension != "categoria" or not por_mes.get(anterior):
        return []
    return aparecidas(por_mes, mes, [anterior], total)


def _cuadra(suma: float, total: float) -> bool:
    return total > 0 and abs(suma - total) <= DIFERENCIA_DE_TOTALES * total


def avisos_de_calidad(*, mes: date, meses: list[date], serie: dict[date, dict],
                      ventas: dict[str, dict[date, dict[str, int]]], hoy: date | None = None,
                      cortadas: list[tuple[date, str]] = (), listas: dict | None = None,
                      margen_de_los_costos: bool = False) -> list[dict]:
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
      como una que falta y otra nueva). Y al revés: las categorías de este mes
      que no vinieron en el archivo del mismo mes del año anterior (no son
      venta ganada, ver `sin_comparar`).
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
        # Una categoría que no vino en el archivo del año anterior tampoco entra en la comparación (`sin_comparar`).
        sin_antes = sin_comparar(dimension, por_mes, mes, anterior, fila["venta"])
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
                + ((" No se cuenta como venta ganada." if len(nuevas) == 1 else " No se cuentan como venta ganada.")
                   if sin_antes else " Si es una que cambió de nombre, las comparaciones la cuentan como nueva.")})
        # Las que estaban el mes anterior y no en el archivo del año anterior: el «Apareció…» no las nombra.
        sin_antes = [v for v in sin_antes if v not in nuevas]
        if sin_antes:
            avisos.append({"tipo": dimension, "texto": (
                f"En el archivo de {vip.nombre_mes(anterior)} no vino {una} {_lista(sin_antes)}, que este mes sí vino. "
                "No se cuenta como venta ganada." if len(sin_antes) == 1 else
                f"En el archivo de {vip.nombre_mes(anterior)} no vinieron {len(sin_antes)} {varias} que este mes sí "
                f"vinieron: {_lista(sin_antes)}. No se cuentan como venta ganada.")})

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
            "tienen margen cero o negativo."
            + (" El archivo no traía el margen: el margen del mes sale del costo por artículo que se cargó (sin "
               "cliente, así que con un filtro no se puede repartir)." if margen_de_los_costos else ""))})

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

# Los totales de cada mes (`serie`), con lo que hace falta para la calidad, en este orden.
_CLAVES_SERIE = ("venta", "margen", "clientes", "tickets", "venta_ecommerce", "venta_smart", "venta_marca_propia",
                 "filas", "con_ecommerce", "con_smart", "con_marca_propia", "con_sucursal", "con_categorias",
                 "margen_no_positivo", "dias_max")

_FRECUENCIA = """
    SELECT id_cliente, v_antes - v_ahora AS perdida FROM (
        SELECT id_cliente,
               COALESCE(SUM(dias) FILTER (WHERE mes BETWEEN :desde AND :hasta), 0) AS d_ahora,
               COALESCE(SUM(dias) FILTER (WHERE mes BETWEEN :desde_antes AND :hasta_antes), 0) AS d_antes,
               COALESCE(SUM(venta) FILTER (WHERE mes BETWEEN :desde AND :hasta), 0) AS v_ahora,
               COALESCE(SUM(venta) FILTER (WHERE mes BETWEEN :desde_antes AND :hasta_antes), 0) AS v_antes
        FROM vip_cliente_mes @@J_CM@@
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


def _falta_para_frecuencia(mes: date, cargados, hoy: date) -> str | None:
    """Por qué no se puede comparar la frecuencia de `mes`, o None: el mes todavía no terminó (revisión final del
    21/12/2026: sus días salen de menos y los que vienen seguido pasaban la regla sin haber bajado; el mismo control
    que el aviso «todavía no terminó»), o falta cargar alguno de los 6 meses de la regla."""
    if mes == hoy.replace(day=1):
        return (f"{vip.nombre_mes(mes).capitalize()} todavía no terminó: la frecuencia se compara con meses enteros "
                "(elegí un mes que ya terminó).")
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
    return _por_categoria(filas, conocidas)


def _por_categoria(filas, conocidas: list[str]) -> dict[str, tuple[dict[str, set[int]], int]]:
    """Lo de `_de_valentina` con las filas (id_cliente, dejo, descubrio) ya traídas. Pura."""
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
                                                        from '^\s*(-?[0-9]+)') AS bigint)) FILTER (WHERE strpos(cats, clave) > 0), 0) AS venta
    FROM meses GROUP BY campo, categoria
"""


def _ventanas(ref: date) -> dict[str, tuple[date, date]]:
    """Dónde se mira lo que compraban de la categoría: si la dejaron, en los 12 meses antes de los últimos 3;
    si la descubrieron, en los últimos 3."""
    return {"dejo": (vip.sumar_meses(ref, -14), vip.sumar_meses(ref, -3)),
            "descubrio": (vip.sumar_meses(ref, -(MESES_FRECUENCIA - 1)), ref)}


def _pares_de_venta(grupos: dict[str, dict[str, set[int]]], ref: date) -> dict | None:
    """Los parámetros de _VENTA_POR_CATEGORIA: cada cliente de cada grupo con la ventana de su campo (ver
    `_ventanas`). None si no hay ningún cliente."""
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
    return {"ids": ids, "cats": cats, "campos": campos, "desdes": desdes, "hastas": hastas} if ids else None


def _venta_por_trimestre(filas, grupos: dict[str, dict[str, set[int]]], ref: date,
                         meses_cargados: set[date]) -> dict[str, dict[str, int]]:
    """Lo que esos clientes compraban (o compran) de la categoría por
    trimestre, en la ventana de cada campo (ver `_ventanas`), de sus 3
    categorías principales de cada mes, que es lo que trae vip_cliente_mes:
    es un piso. `filas`: (campo, categoría, venta) de _VENTA_POR_CATEGORIA,
    que lo suma en la base. Pura."""
    ventanas = _ventanas(ref)
    salida: dict[str, dict[str, int]] = {campo: {} for campo in grupos}
    trimestres = {}
    for campo, (desde, hasta) in ventanas.items():
        meses = sum(1 for k in range(vip.meses_entre(desde, hasta) + 1) if vip.sumar_meses(desde, k) in meses_cargados)
        trimestres[campo] = meses / 3
    for campo, categoria, venta in filas:
        salida[campo][categoria] = round(int(venta) / trimestres[campo]) if trimestres.get(campo) else 0
    return salida


def _cortadas(abiertas_con_filas, cargas: list[dict], meses: list[date]) -> list[tuple[date, str]]:
    """(mes, archivo) de los meses mirados que tienen filas de una carga que no terminó (casi nunca: una carga
    que después se rehízo entera ya no tiene filas). `abiertas_con_filas`: (mes, carga) de las filas de esos
    meses que son de una carga «cargando». Pura."""
    textos = {m.strftime("%Y-%m") for m in meses}
    abiertas = {c["id"]: c["archivo"] for c in cargas if c["estado"] == "cargando" and textos & set(c["meses"])}
    return [(m, abiertas[i]) for m, i in abiertas_con_filas if i in abiertas and m in meses]


_LISTAS = """
    SELECT COUNT(*) FILTER (WHERE a0) AS c0, COUNT(*) FILTER (WHERE a1) AS c1,
           COUNT(*) FILTER (WHERE a0 AND NOT a1) AS solo0, COUNT(*) FILTER (WHERE a1 AND NOT a0) AS solo1
    FROM (SELECT id_cliente, bool_or(mes < :corte) AS a0, bool_or(mes >= :corte) AS a1
          FROM vip_cliente_mes WHERE mes >= :desde AND mes < :hasta GROUP BY id_cliente) x
"""


def _para_listas(mes: date, serie: dict[date, dict], fuentes: dict[date, tuple[int, str]]) -> dict | None:
    """Para «mismos clientes»: qué hay que contar (los parámetros de _LISTAS y lo que va en el aviso), o None
    si no hace falta. Solo si los dos años vienen de cargas distintas (un mismo archivo con los dos años trae
    una sola lista): en producción, dos cargas del mismo 2025. Pura."""
    a1, a0 = mes.year, mes.year - 1
    meses1 = [m for m in serie if m.year == a1]
    meses0 = [m for m in serie if m.year == a0]
    if not meses1 or not meses0:
        return None
    de1, de0 = {fuentes.get(m) for m in meses1}, {fuentes.get(m) for m in meses0}
    if de1 == de0 and len(de1) == 1 and None not in de1:
        return None
    return {"params": {"desde": date(a0, 1, 1), "corte": date(a1, 1, 1), "hasta": date(a1 + 1, 1, 1)},
            "anio": a1, "anio_antes": a0, "meses_ahora": len(meses1),
            "archivos_ahora": sorted({f[1] for f in de1 if f}), "archivos_antes": sorted({f[1] for f in de0 if f})}


def _listas(para: dict, contadas) -> dict:
    """Lo que va en el aviso de «mismos clientes», con lo que contó _LISTAS: (c0, c1, solo0, solo1). Pura."""
    c0, c1, solo0, solo1 = contadas
    return {"anio": para["anio"], "anio_antes": para["anio_antes"], "clientes_ahora": int(c1), "clientes_antes": int(c0),
            "solo_ahora": int(solo1), "solo_antes": int(solo0), "meses_ahora": para["meses_ahora"],
            "archivos_ahora": para["archivos_ahora"], "archivos_antes": para["archivos_antes"]}


# Todo lo que el informe necesita de la base y no depende de leer los textos de Valentina, en UNA consulta (antes
# eran 15, y cada una era un viaje de ida y vuelta a Supabase). Cada parte es la misma consulta de antes, para que
# los números no cambien. Lo que lleva decimales (la probabilidad de abandono, la venta expuesta y la probabilidad
# de la próxima categoría) viene aparte, en listas de la base, sin pasar por texto.
_ULTIMO_ANALISIS = "(SELECT max(vip_cliente_valentina.mes) FROM vip_cliente_valentina)"
_EN_ORDEN_EXPUESTOS = "ORDER BY expuesta DESC, id_cliente"
_EN_ORDEN_PROXIMA = "ORDER BY n DESC, categoria"
_TODO_CON_LUGAR = f"""
WITH @@FILTRO@@serie AS (
    SELECT mes, sum(venta) AS venta, sum(margen) AS margen, count(*) FILTER (WHERE venta > 0) AS clientes,
           sum(tickets) AS tickets, sum(venta_ecommerce) AS venta_ecommerce, sum(venta_smart) AS venta_smart,
           sum(venta_marca_propia) AS venta_marca_propia, count(*) AS filas,
           count(*) FILTER (WHERE venta_ecommerce > 0) AS con_ecommerce, count(*) FILTER (WHERE venta_smart > 0) AS con_smart,
           count(*) FILTER (WHERE venta_marca_propia > 0) AS con_marca_propia, count(sucursal) AS con_sucursal,
           count(categorias) AS con_categorias, count(*) FILTER (WHERE venta > 0 AND margen <= 0) AS margen_no_positivo,
           max(dias) AS dias_max
    FROM vip_cliente_mes @@J_CM@@ GROUP BY mes
), expuestos AS (
    SELECT c.id_cliente, c.segmento, c.riesgo, v.riesgo_abandono, greatest(c.venta_3m, c.venta_3m_antes) AS trimestral,
           greatest(c.venta_3m, c.venta_3m_antes) * v.riesgo_abandono AS expuesta, v.accion
    FROM vip_clientes c JOIN vip_cliente_valentina v ON v.id_cliente = c.id_cliente @@J_C@@
    WHERE v.mes = {_ULTIMO_ANALISIS} AND v.riesgo_abandono IS NOT NULL
    ORDER BY greatest(c.venta_3m, c.venta_3m_antes) * v.riesgo_abandono DESC, c.id_cliente LIMIT :expuestos
), proxima AS (
    SELECT v.proxima_categoria AS categoria, count(*) AS n, coalesce(sum(v.potencial_mensual), 0) AS potencial,
           avg(v.probabilidad_proxima) AS probabilidad
    FROM vip_cliente_valentina v JOIN vip_clientes c ON c.id_cliente = v.id_cliente @@J_C@@
    WHERE v.mes = {_ULTIMO_ANALISIS} AND v.proxima_categoria IS NOT NULL AND v.proxima_categoria != ''
    GROUP BY v.proxima_categoria ORDER BY count(*) DESC, v.proxima_categoria LIMIT 6
)
SELECT json_build_object(
  'serie', (SELECT json_agg(json_build_array(mes, venta, margen, clientes, tickets, venta_ecommerce, venta_smart,
                                             venta_marca_propia, filas, con_ecommerce, con_smart, con_marca_propia,
                                             con_sucursal, con_categorias, margen_no_positivo, dias_max) ORDER BY mes)
            FROM serie),
  'dims', (SELECT json_agg(json_build_array(d.dimension, d.valor, d.mes, d.venta, d.margen, d.tickets, d.clientes))
           FROM (SELECT dimension, valor, mes, venta, margen, tickets, clientes FROM vip_mes_dimension
                 WHERE mes IN (:mes, :previo, :anterior)) d),
  'segmentos', (SELECT json_agg(json_build_array(x.segmento, x.n1, x.n0, x.v1, x.v0)) FROM (
        SELECT c.segmento, count(*) FILTER (WHERE m.mes = :mes AND m.venta > 0) AS n1,
               count(*) FILTER (WHERE m.mes = :anterior AND m.venta > 0) AS n0,
               sum(m.venta) FILTER (WHERE m.mes = :mes) AS v1, sum(m.venta) FILTER (WHERE m.mes = :anterior) AS v0
        FROM vip_cliente_mes m LEFT OUTER JOIN vip_clientes c ON c.id_cliente = m.id_cliente @@J_M@@
        WHERE m.mes IN (:mes, :anterior) GROUP BY c.segmento) x),
  'valentina', (SELECT json_build_array(count(*), max(v.mes), count(v.riesgo_abandono),
                                        count(*) FILTER (WHERE v.potencial_mensual > 0), coalesce(sum(v.potencial_mensual), 0))
                FROM vip_cliente_valentina v JOIN vip_clientes c ON c.id_cliente = v.id_cliente @@J_C@@
                WHERE v.mes = {_ULTIMO_ANALISIS}),
  'alto', (SELECT json_build_array(count(*), coalesce(sum(c.venta_3m), 0))
           FROM vip_cliente_valentina v JOIN vip_clientes c ON c.id_cliente = v.id_cliente @@J_C@@
           WHERE v.mes = {_ULTIMO_ANALISIS} AND v.riesgo_abandono >= :riesgo_alto),
  'frecuencia', CASE WHEN @@COND_FREC@@
                THEN (SELECT json_build_array(COUNT(*), COALESCE(SUM(GREATEST(perdida, 0)), 0)) FROM ({_FRECUENCIA}) g) END,
  'eventos', (SELECT json_agg(json_build_array(banda, nombre, desde, hasta) ORDER BY desde, hasta, banda, nombre, id)
              FROM calendario_barras WHERE mundo = :mundo AND seccion = :seccion
                AND ((desde < :fin_mes AND hasta >= :mes) OR (desde < :fin_anterior AND hasta >= :anterior))),
@@DIAS@@  'cat_meses', (SELECT json_agg(DISTINCT valor) FROM vip_mes_dimension WHERE dimension = 'categoria'),
  'cat_clientes', (SELECT json_agg(DISTINCT categoria) FROM vip_clientes WHERE categoria IS NOT NULL),
  'de_valentina', (SELECT json_agg(json_build_array(v.id_cliente, v.dejo, v.descubrio))
                   FROM vip_cliente_valentina v JOIN vip_clientes c ON c.id_cliente = v.id_cliente @@J_C@@
                   WHERE v.mes = {_ULTIMO_ANALISIS}
                     AND (v.dejo IS NOT NULL AND v.dejo != '' OR v.descubrio IS NOT NULL AND v.descubrio != '')),
  'recuperar', (SELECT json_build_array(count(*), coalesce(sum(greatest(c.venta_3m_antes - c.venta_3m, 0)), 0))
                FROM vip_clientes c @@J_C@@ WHERE c.segmento IN ('Bajando', 'En riesgo')),
  'sucursal_principal', (SELECT json_agg(json_build_array(s.sucursal, s.n, s.v12, s.b)) FROM (
        SELECT c.sucursal, count(*) AS n, coalesce(sum(c.venta_12m), 0) AS v12,
               count(*) FILTER (WHERE c.segmento IN ('Bajando', 'En riesgo', 'Perdido')) AS b
        FROM vip_clientes c @@J_C@@ GROUP BY c.sucursal ORDER BY coalesce(sum(c.venta_12m), 0) DESC) s),
  'informes', (SELECT json_agg(i.prediccion ORDER BY i.id DESC) FROM (
        SELECT id, prediccion FROM vip_informes ORDER BY id DESC LIMIT 24) i),
  'cargas', (SELECT json_agg(json_build_array(id, archivo, meses, estado,
                                              to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'),
                                              to_char(terminada_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'))
                             ORDER BY id) FROM vip_cargas),
  'abiertas', CASE WHEN EXISTS (SELECT 1 FROM vip_cargas WHERE estado = 'cargando')
              THEN (SELECT json_agg(json_build_array(x.mes, x.carga_id)) FROM (
                    SELECT DISTINCT mes, carga_id FROM vip_cliente_mes
                    WHERE carga_id IN (SELECT id FROM vip_cargas WHERE estado = 'cargando')
                      AND mes IN (:mes, :previo, :anterior)) x) END@@EXTRA@@
),
  (SELECT array_agg(id_cliente {_EN_ORDEN_EXPUESTOS}) FROM expuestos),
  (SELECT array_agg(segmento {_EN_ORDEN_EXPUESTOS}) FROM expuestos),
  (SELECT array_agg(riesgo {_EN_ORDEN_EXPUESTOS}) FROM expuestos),
  (SELECT array_agg(riesgo_abandono {_EN_ORDEN_EXPUESTOS}) FROM expuestos),
  (SELECT array_agg(trimestral {_EN_ORDEN_EXPUESTOS}) FROM expuestos),
  (SELECT array_agg(expuesta {_EN_ORDEN_EXPUESTOS}) FROM expuestos),
  (SELECT array_agg(accion {_EN_ORDEN_EXPUESTOS}) FROM expuestos),
  (SELECT array_agg(categoria {_EN_ORDEN_PROXIMA}) FROM proxima),
  (SELECT array_agg(n {_EN_ORDEN_PROXIMA}) FROM proxima),
  (SELECT array_agg(potencial {_EN_ORDEN_PROXIMA}) FROM proxima),
  (SELECT array_agg(probabilidad {_EN_ORDEN_PROXIMA}) FROM proxima)@@CUBO@@
"""
# La venta por día del mes (0121), para medir los eventos. La tabla la crea la 0121, que en Render corre con el
# servidor ya atendiendo: hasta ver que existe, el informe se arma también sin ella (ver `_todo`).
_DIAS = """  'dias', (SELECT json_agg(json_build_array(fecha, venta) ORDER BY fecha) FROM vip_dia
           WHERE fecha >= :mes AND fecha < :fin_mes),
  'dias_cat', (SELECT json_agg(json_build_array(fecha, categoria, venta) ORDER BY fecha, categoria)
               FROM vip_dia_categoria WHERE fecha >= :mes AND fecha < :fin_mes),
"""
# Con el filtro general (etapa 3): la lista de clientes del grupo va como parámetro (:ids, nunca pegada al SQL) y
# entra en cada parte que es por cliente; lo que es del archivo entero (dims, eventos, días, cargas, informes de
# Valentina) queda igual: la pantalla lo muestra «sin filtrar» con su aviso. Suma las predicciones del grupo y el
# cubo del mes (las categorías del grupo, ver vip_resumenes/lectura.py).
_FILTRO = "filtro AS (SELECT DISTINCT x AS id_cliente FROM unnest(CAST(:ids AS bigint[])) AS x), "
_EXTRA = f""",
  'predicciones', (SELECT json_build_array(count(v.riesgo_abandono), avg(v.riesgo_abandono),
                                           count(*) FILTER (WHERE v.riesgo_abandono >= :riesgo_alto))
                   FROM vip_cliente_valentina v JOIN vip_clientes c ON c.id_cliente = v.id_cliente
                   JOIN filtro f ON f.id_cliente = c.id_cliente
                   WHERE v.mes = {_ULTIMO_ANALISIS}),
  'esperada', (SELECT json_build_array(count(*), coalesce(sum(c.venta_esperada), 0))
               FROM vip_clientes c JOIN filtro f ON f.id_cliente = c.id_cliente)"""
_SIN_FILTRO = {"@@FILTRO@@": "", "@@J_CM@@": "", "@@J_C@@": "", "@@J_M@@": "", "@@EXTRA@@": "", "@@CUBO@@": "",
               "@@COND_FREC@@": "(SELECT count(*) FROM serie WHERE mes = ANY(CAST(:meses_frecuencia AS date[]))) "
                                "= :cuantos_frecuencia"}
_CON_FILTRO = {"@@FILTRO@@": _FILTRO, "@@J_CM@@": "JOIN filtro USING (id_cliente)",
               "@@J_C@@": "JOIN filtro f ON f.id_cliente = c.id_cliente",
               "@@J_M@@": "JOIN filtro f ON f.id_cliente = m.id_cliente", "@@EXTRA@@": _EXTRA,
               "@@CUBO@@": ",\n  (SELECT datos FROM vip_resumen WHERE clave = :cubo)",
               # Si están los 6 meses de la regla se mira con todos los clientes (la serie del grupo puede no tenerlos).
               "@@COND_FREC@@": "CAST(:hay_frecuencia AS boolean)"}


def _armar_todo(filtrado: bool, dias: bool) -> str:
    sql = _TODO_CON_LUGAR.replace("@@DIAS@@", _DIAS if dias else "")
    for lugar, valor in (_CON_FILTRO if filtrado else _SIN_FILTRO).items():
        sql = sql.replace(lugar, valor)
    return sql


_TODO = _armar_todo(False, True)
_TODO_SIN_DIAS = _armar_todo(False, False)
_TODO_FILTRADO = _armar_todo(True, True)
_TODO_FILTRADO_SIN_DIAS = _armar_todo(True, False)
_HAY_DIAS = {"vista": False}


async def _todo(db: AsyncSession, params: dict, filtrado: bool = False):
    """_TODO (o _TODO_FILTRADO); mientras la tabla de la venta por día no exista (la migración corriendo), sin ella."""
    con, sin = (_TODO_FILTRADO, _TODO_FILTRADO_SIN_DIAS) if filtrado else (_TODO, _TODO_SIN_DIAS)
    if _HAY_DIAS["vista"]:
        return (await db.execute(text(con), params)).one()
    try:
        async with db.begin_nested():
            fila = (await db.execute(text(con), params)).one()
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: todavía no está la venta por día (%s); el informe sale sin ella", type(exc).__name__)
        return (await db.execute(text(sin), params)).one()
    _HAY_DIAS["vista"] = True
    return fila


def _de_json(x):
    """El json de la base: el conector ya lo trae leído (con json.loads); por las dudas, también en texto."""
    return json.loads(x) if isinstance(x, (str, bytes)) else x


def _fecha_hora(texto: str | None) -> datetime | None:
    return datetime.fromisoformat(texto).replace(tzinfo=timezone.utc) if texto else None


async def _leer(db: AsyncSession, mes: date, previo: date, anterior: date, grupo: "Grupo | None" = None) -> dict:
    """Lo del informe de `mes` que está en la base, de una vez (_TODO), con la misma forma que tenía cuando
    salía de una consulta por cosa. Con un `grupo` del filtro general, lo que es por cliente es solo de esos
    clientes (_TODO_FILTRADO) y viene además el cubo del mes y lo de Valentina del grupo."""
    para_frecuencia = meses_para_frecuencia(mes)
    params = {
        "mes": mes, "previo": previo, "anterior": anterior, "riesgo_alto": RIESGO_ALTO, "expuestos": CLIENTES_EXPUESTOS,
        **_params_frecuencia(mes), "mundo": ev.MUNDO, "seccion": ev.SECCION, "fin_mes": vip.sumar_meses(mes, 1),
        "fin_anterior": vip.sumar_meses(anterior, 1),
    }
    if grupo is None:
        params.update({"meses_frecuencia": para_frecuencia, "cuantos_frecuencia": len(set(para_frecuencia))})
    else:
        params.update({"ids": grupo.ids, "cubo": f"cubo:{mes:%Y-%m}",
                       "hay_frecuencia": set(para_frecuencia) <= set(grupo.meses)})
    fila = await _todo(db, params, grupo is not None)
    t = _de_json(fila[0])
    serie = {date.fromisoformat(s[0]): {k: int(v or 0) for k, v in zip(_CLAVES_SERIE, s[1:])} for s in t["serie"] or []}
    dims: dict[str, dict[str, dict[date, Dim]]] = {dim: {} for dim in vip.DIMENSIONES}
    for dimension, valor, m, venta, margen, tickets, clientes in t["dims"] or []:
        if dimension in dims:
            dims[dimension].setdefault(valor, {})[date.fromisoformat(m)] = Dim(
                int(venta or 0), int(margen or 0), int(tickets or 0), int(clientes or 0))
    # La misma sucursal o categoría escrita distinto en distintos archivos va junta (unir_nombres): si no, el panel
    # dice que una no vino y otra apareció, y la comparación cuenta toda su venta de los dos lados.
    dims = {dimension: unir_nombres(por_valor) for dimension, por_valor in dims.items()}
    valentina = t["valentina"]
    valentina[1] = date.fromisoformat(valentina[1]) if valentina[1] else None
    cat_meses = t["cat_meses"] or []
    return {
        "serie": serie,
        "dims": dims,
        "segmentos": [{"segmento": s or "Sin estado", "clientes": int(n1), "clientes_antes": int(n0), "venta": int(v1 or 0),
                       "venta_antes": int(v0 or 0)} for s, n1, n0, v1, v0 in t["segmentos"] or []],
        "valentina": valentina,
        "alto": t["alto"],
        "frecuencia": t["frecuencia"],
        "conocidas": [*cat_meses, *(c for c in t["cat_clientes"] or [] if c not in set(cat_meses))],
        "de_valentina": t["de_valentina"] or [],
        "recuperar": t["recuperar"],
        "sucursal_principal": t["sucursal_principal"] or [],
        "informes": t["informes"] or [],
        "cargas": [{"id": i, "archivo": a, "meses": ms or [], "estado": e, "creada": _fecha_hora(cr),
                    "terminada": _fecha_hora(te)} for i, a, ms, e, cr, te in t["cargas"] or []],
        "abiertas": [(date.fromisoformat(m), i) for m, i in t["abiertas"] or []],
        "expuestos": list(zip(*(x or [] for x in fila[1:8]))),
        "eventos": [(b, n, date.fromisoformat(d), date.fromisoformat(h)) for b, n, d, h in t["eventos"] or []],
        "dias": {date.fromisoformat(f): int(v or 0) for f, v in t.get("dias") or []},
        "dias_cat": _por_dia_y_categoria(t.get("dias_cat") or []),
        "proxima": list(zip(*(x or [] for x in fila[8:12]))),
        **({"predicciones": t.get("predicciones"), "esperada": t.get("esperada"),
            "cubo": bytes(fila[12]) if fila[12] is not None else None} if grupo is not None else {}),
    }


def _por_dia_y_categoria(filas) -> dict[str, dict[date, int]]:
    salida: dict[str, dict[date, int]] = {}
    for f, categoria, venta in filas:
        salida.setdefault(categoria, {})[date.fromisoformat(f)] = int(venta or 0)
    return salida


async def _lo_que_sigue(db: AsyncSession, venta: dict | None, listas: dict | None) -> tuple[list, list | None]:
    """Lo que depende de leer los textos de Valentina (la venta de cada grupo, _VENTA_POR_CATEGORIA) y de qué
    carga vino cada año (_LISTAS), juntos en una consulta; ninguna si no hace falta ninguna de las dos."""
    partes, params = [], {}
    if venta:
        partes.append(f"'venta', (SELECT json_agg(json_build_array(x.campo, x.categoria, x.venta)) "
                      f"FROM ({_VENTA_POR_CATEGORIA}) x)")
        params.update(venta)
    if listas:
        partes.append(f"'listas', (SELECT json_build_array(y.c0, y.c1, y.solo0, y.solo1) FROM ({_LISTAS}) y)")
        params.update(listas["params"])
    if not partes:
        return [], None
    t = _de_json((await db.execute(text(f"SELECT json_build_object({', '.join(partes)})"), params)).scalar_one())
    return t.get("venta") or [], t.get("listas")


async def _margen_de_los_costos(db: AsyncSession, meses: list[date]) -> dict[date, dict]:
    """Etapa 5 (23/12/2026): el margen de los meses cuyo archivo no traía el margen, sacado del costo por artículo que
    se cargó (el «del_mes» del bloque «margen:» que arma el trabajo aparte). Solo los que salen de los costos. Si la
    tabla o el bloque no están, nada (el informe sigue con el margen del archivo)."""
    if not meses:
        return {}
    try:
        async with db.begin_nested():
            filas = (await db.execute(text("SELECT clave, datos FROM vip_resumen WHERE clave = ANY(CAST(:c AS text[]))"),
                                      {"c": [f"margen:{m:%Y-%m}" for m in meses]})).all()
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: no se pudo leer el margen de los costos (%s)", type(exc).__name__)
        return {}
    import gzip  # noqa: PLC0415

    salida = {}
    for clave, datos in filas:
        try:
            del_mes = json.loads(gzip.decompress(bytes(datos))).get("del_mes") or {}
        except (OSError, ValueError):
            continue
        if del_mes.get("fuente") == "costos" and del_mes.get("margen") is not None:
            salida[date.fromisoformat(clave.split(":", 1)[1] + "-01")] = del_mes
    return salida


async def gestion(db: AsyncSession, mes: date | None = None, hoy: date | None = None,
                  grupo: "Grupo | None" = None) -> dict | None:
    """El informe del mes (por defecto, el último cargado). None si no hay
    datos; ValueError si ese mes no está cargado. `hoy`: para saber si el mes
    todavía no terminó (por defecto, hoy en Montevideo).

    Lo de la base sale de `_leer` (una consulta) y, si hace falta, de
    `_lo_que_sigue` (otra): ver `informe` para el informe ya armado."""
    if mes is None:
        mes = await db.scalar(select(func.max(VipClienteMes.mes)))
        if mes is None:
            return None
    hoy = hoy or hoy_en_uruguay()
    anterior, previo = vip.sumar_meses(mes, -12), vip.sumar_meses(mes, -1)
    leido = await _leer(db, mes, previo, anterior, grupo)
    serie = leido["serie"]
    if grupo is not None:
        # La serie del grupo tiene todos los meses cargados (en cero los que no compró): contra el año anterior se
        # compara con los mismos clientes aunque ese mes no hayan comprado.
        for m in grupo.meses:
            serie.setdefault(m, dict.fromkeys(_CLAVES_SERIE, 0))
        serie = leido["serie"] = dict(sorted(serie.items()))
    if not serie:
        return None
    meses = sorted(serie)
    ultimo = meses[-1]
    if mes not in serie:
        raise ValueError(f"No hay datos de {vip.nombre_mes(mes)}")
    hay_anterior = anterior in serie
    factor = dias_del_mes(mes) / dias_del_mes(anterior)
    # Un mes cuyo archivo no traía el margen (todo en cero) y tiene el costo por artículo cargado: su margen sale de los
    # costos (el mismo de Análisis › Margen). Solo sin filtro: el costo es por artículo, sin cliente.
    de_los_costos = {} if grupo is not None else await _margen_de_los_costos(
        db, [m for m, s in serie.items() if s["venta"] > 0 and s["margen"] == 0])
    for m, x in de_los_costos.items():
        serie[m]["margen"] = int(x["margen"])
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
                   "pct": pct(fila, "margen"), "pct_antes": pct(fila_ant, "margen"), "puntos": margen_puntos,
                   # De dónde sale: «costos» si el archivo no traía el margen y se usó el costo por artículo cargado.
                   "fuente": "costos" if mes in de_los_costos else "archivo",
                   "fuente_antes": ("costos" if anterior in de_los_costos else "archivo") if fila_ant else None,
                   "cobertura_pct": (de_los_costos.get(mes) or {}).get("cobertura_pct")},
        "clientes": {"ahora": fila["clientes"], "antes": fila_ant["clientes"] if fila_ant else None,
                     "variacion": variacion(fila["clientes"], fila_ant["clientes"] if fila_ant else None)},
        "acumulado": acumulado,
    }
    descomposicion = lmdi(
        (fila["clientes"], fila["tickets"], fila["venta"]),
        (fila_ant["clientes"], fila_ant["tickets"] * factor, fila_ant["venta"] * factor),
    ) if fila_ant else None

    # Sucursales y categorías: este mes, el anterior y el del año anterior. Las que pesaban algo el año
    # anterior y este mes no vinieron en el archivo van aparte («no vino»), no como venta perdida. Y al revés
    # (revisión final del 21/12/2026): una categoría que vino este mes y no en el archivo del año anterior tampoco
    # es venta ganada (`sin_comparar`). Una sucursal nueva, sí: suma venta de verdad.
    dims = leido["dims"]
    ventas = {dim: {m: {valor: x[m].venta for valor, x in dims[dim].items() if m in x} for m in (mes, previo, anterior)}
              for dim in ("categoria", "sucursal")}
    totales = {m: serie[m]["venta"] for m in (mes, previo, anterior) if m in serie}
    base = venta_antes_aj or 0
    por_dimension, ausentes, cuadra = {}, {}, {}
    for dimension in ("sucursal", "categoria"):
        no_vino = faltantes(ventas[dimension], mes, [anterior], totales) if hay_anterior else {}
        no_vino_antes = sin_comparar(dimension, ventas[dimension], mes, anterior, fila["venta"]) if hay_anterior else []
        # `falta_en`: el mes de cuyo archivo faltó; la venta, la del otro mes (la del año anterior, llevada a estos días).
        ausentes[dimension] = sorted(
            [{"valor": v, "falta_en": mes.strftime("%Y-%m"), "venta_antes": round(dims[dimension][v][anterior].venta * factor),
              "venta": None} for v in no_vino]
            + [{"valor": v, "falta_en": anterior.strftime("%Y-%m"), "venta_antes": None,
                "venta": dims[dimension][v][mes].venta} for v in no_vino_antes],
            key=lambda x: (-(x["venta_antes"] if x["venta"] is None else x["venta"]), x["valor"]))
        afuera = set(no_vino) | set(no_vino_antes)
        filas = {}
        for valor, por_mes in dims[dimension].items():
            ahora, antes = por_mes.get(mes), por_mes.get(anterior)
            if valor not in afuera and ((ahora and ahora.venta) or (antes and antes.venta)):
                filas[valor] = (ahora.venta if ahora else 0, antes.venta if antes else 0, ahora.clientes if ahora else 0)
        por_dimension[dimension] = aportes(filas, base, factor) if hay_anterior else [
            {"valor": v, "venta": a, "venta_antes": None, "diferencia": None, "variacion": None, "puntos": None,
             "clientes": n} for v, (a, _, n) in sorted(filas.items(), key=lambda x: -x[1][0])]
        # Si no vino ninguna (un archivo sin esa columna), no hay puntos que digan nada: no se avisa.
        cuadra[dimension] = not ventas[dimension][mes] or (
            not afuera and _cuadra(sum(ventas[dimension][mes].values()), fila["venta"])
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
    for s in leido["segmentos"]:
        antes = s["venta_antes"] * factor
        segmentos.append({**s, "venta_antes": round(antes) if hay_anterior else None,
                          "diferencia": round(s["venta"] - antes) if hay_anterior else None,
                          "variacion": variacion(s["venta"], antes) if hay_anterior else None,
                          "puntos": round(100 * (s["venta"] - antes) / base, 2) if hay_anterior and base else None})
    orden_seg = {s: i for i, s in enumerate(vip.SEGMENTOS)}
    segmentos.sort(key=lambda s: orden_seg.get(s["segmento"], 99))

    # Lo de Valentina: su último análisis de cada cliente, solo de los clientes que están en los datos.
    resumen_val = leido["valentina"]
    mes_val = resumen_val[1]
    alto = leido["alto"]
    proxima = leido["proxima"]

    # La calidad de los datos: de qué carga viene cada mes (también para la venta de los grupos de Valentina y
    # para «mismos clientes», que se cuentan en la misma consulta).
    cargas = leido["cargas"]
    # «Mismos clientes» es de la calidad, que es del archivo entero: con filtro no se cuenta.
    para_listas = _para_listas(mes, serie, fuentes_por_mes(cargas)) if hay_anterior and grupo is None else None

    # Grupos para accionar.
    grupos: list[dict] = []
    if resumen_val[2]:
        grupos.append({"clave": GRUPO_RIESGO, "clientes": int(alto[0]), "venta_en_juego": int(alto[1])})
    else:
        grupos.append({"clave": GRUPO_RIESGO, "clientes": None, "venta_en_juego": None,
                       "falta": "Valentina todavía no publicó la probabilidad de abandono de cada cliente."})
    falta_frecuencia = _falta_para_frecuencia(mes, serie, hoy)
    if falta_frecuencia:
        grupos.append({"clave": GRUPO_FRECUENCIA, "clientes": None, "venta_en_juego": None, "falta": falta_frecuencia})
    else:
        n, en_juego = leido["frecuencia"]
        grupos.append({"clave": GRUPO_FRECUENCIA, "clientes": int(n), "venta_en_juego": int(en_juego)})
    leidos = _por_categoria(leido["de_valentina"], leido["conocidas"]) if mes_val else {}
    (dejaron, sin_dejaron), (descubrieron, sin_descubrieron) = leidos.get("dejo", ({}, 0)), leidos.get("descubrio", ({}, 0))
    de_valentina = {"dejo": dejaron, "descubrio": descubrieron}
    venta_val, contadas = await _lo_que_sigue(
        db, _pares_de_venta(de_valentina, mes_val) if dejaron or descubrieron else None, para_listas)
    plata_val = _venta_por_trimestre(venta_val, de_valentina, mes_val, set(serie)) \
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
    expuestos = leido["expuestos"]
    recuperar = leido["recuperar"]
    sucursal_principal = leido["sucursal_principal"]
    informes = leido["informes"]

    # La calidad de los datos.
    lista = next((x for x in reversed(cargas) if x["estado"] == "lista"), None)
    cortadas = _cortadas(leido["abiertas"], cargas, [m for m in (mes, previo, anterior) if m in serie])
    listas = _listas(para_listas, contadas) if para_listas else None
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

    # Los eventos comerciales del Calendario que tocan el mes, medidos con la venta por día (si se cargó).
    eventos = ev.eventos_del_informe(
        barras=leido["eventos"], mes=mes, anterior=anterior,
        categorias=[v for v, x in dims["categoria"].items() if mes in x],
        venta=leido["dias"], por_categoria=leido["dias_cat"], venta_del_mes=fila["venta"])

    salida = {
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
        "eventos": eventos,
        "sucursal_principal": [{"sucursal": s, "clientes": n, "venta_12m": v12, "bajando": b}
                               for s, n, v12, b in unir_sucursales_principales(sucursal_principal)],
        "calidad": {
            "ultima_carga": {"archivo": lista["archivo"], "meses": lista["meses"],
                             "fecha": (lista["terminada"] or lista["creada"]).isoformat()
                             if (lista["terminada"] or lista["creada"]) else None} if lista else None,
            "avisos": avisos_de_calidad(mes=mes, meses=meses, serie=serie, ventas=ventas,
                                        hoy=hoy, cortadas=cortadas, listas=listas,
                                        margen_de_los_costos=mes in de_los_costos),
            "cobertura": cobertura,
            "controles": controles,
        },
        "definiciones": {
            "segmentos": [{"segmento": s, "regla": r} for s, r in vip.REGLAS_DE_SEGMENTO],
            "riesgo": vip.QUE_MIDE_EL_RIESGO,
            "riesgo_alto": RIESGO_ALTO, "menos_dias_por_mes": MENOS_DIAS_POR_MES, "meses_frecuencia": MESES_FRECUENCIA,
            "salto_puntos": SALTO_PUNTOS, "peso_minimo": PESO_MINIMO,
            "filtro": DEFINICIONES_DEL_FILTRO,
        },
    }
    if grupo is not None:
        _con_el_filtro(salida, grupo, leido, mes, anterior, ultimo, factor, venta_antes_aj, hay_anterior)
    return salida


# ---------------------------------------------------------------------------
# El informe de un grupo (el filtro general, etapa 3)
# ---------------------------------------------------------------------------

DEFINICIONES_DEL_FILTRO = {
    "como_se_lee": ("El grupo se arma con cómo estaba cada cliente en el mes que se mira (para el último mes, la foto "
                    "de hoy). La comparación contra el año anterior es con esos mismos clientes. En un mes viejo, el "
                    "estado de la lista y de la ficha es el de hoy."),
    "quienes": ("Entran todos los clientes VIP cargados hasta el mes que se mira: los mismos de la lista. Quien dejó "
                "de comprar sigue adentro, como «Perdido» y en «Sin compras en 12 meses» (Q0). Cada uno cae en un "
                "valor del estado, del quintil (Q0 a Q5) y del tipo, así los grupos de esos cortes suman el total, "
                "también contra el año anterior. Salón y Ecommerce y las sucursales juntan a los que compraron en los "
                "24 meses hasta el mes: quien no compró en esos 24 queda sin canal y sin sucursal («Sin compras en 24 "
                "meses»), y su venta en los meses que se comparan es 0."),
    "estado": ("El estado sale de cómo viene comprando cada uno, así que un grupo por estado ya dice algo de su venta: "
               "«Perdido» (no compra hace 3 meses o más) vende 0 en el mes; «En riesgo» casi no compra en el mes; "
               "«Nuevo» no compraba un año antes; «Creciendo» crece y «Bajando» baja por cómo se definen."),
    "sucursal": ("La de más venta en los 12 meses hasta ese mes (los nombres escritos distinto van juntos); si no "
                 "compró en esos 12, la de los 15; y si tampoco, la de los 24."),
    "canal": ("Ecommerce si más de la mitad de su compra de 12 meses fue online; Salón si no (tienda, Smart y sin "
              "clasificar). Si no compró en esos 12, por lo que compró en los 15; y si tampoco, en los 24."),
    "quintil": ("Por la venta de 12 meses, entre los VIP que compraron en esos 12 meses: Q5 es el 20% que más gasta "
                "(los empates, por número de cliente). Los que no compraron en esos 12 van en «Sin compras en 12 "
                "meses» (Q0), que también se puede elegir."),
    "tipo": "El de la etapa 2: el grupo de categorías que pasa la mitad de su venta de 12 meses (si no, Mixto).",
    "esperada": filtro_vip.DEFINICION_ESPERADA,
    "categorias": ("Con filtro, las categorías salen del detalle de cada cliente y no de los totales del mes: pueden "
                   "diferir unas décimas de «Por categoría» sin filtro."),
    "sexo_y_edad": ("El sexo y el año de nacimiento los sube Fidelidad («Sexo y edad», en Cargar archivo); si falta un "
                    "dato, el cliente va en «Sin dato» y se dice sobre cuántos hay. " + filtro_vip.persona_vip.REGLA_EDAD),
}
# Lo que no se puede filtrar: se manda lo de todos (como sin filtro) y la pantalla pone en su lugar este aviso.
NO_SE_FILTRA = {
    "sucursales": "No se puede filtrar: la venta por sucursal del mes viene en totales, sin cliente.",
    "margen_por_categoria": "No se puede filtrar: el detalle por categoría no trae el margen.",
    "eventos": "No se puede filtrar: la venta por día viene sin cliente.",
    "aciertos": "No se puede filtrar: la predicción de Valentina es del total de los clientes VIP.",
    "calidad": "La calidad de los datos es del archivo entero: no cambia con el filtro.",
}
NOTA_CANALES = ("Con filtro, el canal sale de la venta online y Smart de cada cliente («Tienda Inglesa» incluye lo sin "
                "clasificar) y el margen por canal va «—»: el archivo trae el margen de cada cliente, no por canal.")
NOTA_MARCA_PROPIA = ("Con filtro, la marca propia sale de la venta de marca propia de cada cliente («Otras marcas» "
                     "incluye lo sin dato) y el margen va «—»: el archivo no lo trae por marca para cada cliente.")


class Grupo(NamedTuple):
    """Un grupo del filtro general, listo para armar su informe."""
    ids: list[int]
    base: dict                 # el informe sin filtro (lo que no se filtra se copia de acá)
    cod: dict | None           # los códigos del cubo; None con la sucursal (o el sexo o la edad) y otro corte
    info: dict                 # lo que va en `filtro` (el texto, sobre cuántos)
    meses: list[date]          # los meses cargados
    motivo: str | None = None  # por qué no se pueden las categorías (SUCURSAL_Y_OTRO o PERSONA_Y_OTRO)


def _sin_margen(filas: list[dict], sin_clientes: str | None) -> list[dict]:
    for x in filas:
        x["margen_pct"] = x["margen_pct_antes"] = None
        if x["valor"] == sin_clientes:
            x["clientes"] = x["clientes_antes"] = None
    return filas


def _repartos_del_grupo(serie: dict, mes: date, anterior: date, hay_anterior: bool, factor: float,
                        base: dict) -> tuple[list, list]:
    """El canal y la marca propia del grupo, de la venta online, Smart y de marca propia de cada cliente (la de
    vip_cliente_mes): sin margen. Solo si el informe sin filtro los trae (si el archivo no tiene canal, tampoco)."""
    def canal(f):
        if f is None:
            return None
        e, sm = f["venta_ecommerce"], f["venta_smart"]
        return {"E-commerce": Dim(e, 0, 0, f["con_ecommerce"]), "Smart": Dim(sm, 0, 0, f["con_smart"]),
                "Tienda Inglesa": Dim(f["venta"] - e - sm, 0, 0, 0)}

    def marca(f):
        if f is None:
            return None
        mp = f["venta_marca_propia"]
        return {"Marca propia": Dim(mp, 0, 0, f["con_marca_propia"]), "Otras marcas": Dim(f["venta"] - mp, 0, 0, 0)}
    a, b = serie[mes], serie.get(anterior) if hay_anterior else None
    canales = marca_propia = []
    if base.get("canales"):
        ca, cb = canal(a), canal(b)
        canales = _sin_margen(reparto({k: (ca[k], cb[k] if cb else None) for k in ca}, factor), "Tienda Inglesa")
    if base.get("marca_propia"):
        ma, mb = marca(a), marca(b)
        marca_propia = _sin_margen(reparto({k: (ma[k], mb[k] if mb else None) for k in ma}, factor), "Otras marcas")
    return canales, marca_propia


def _categorias_del_grupo(grupo: Grupo, cubo: bytes | None, fila: dict, fila_ant: dict | None, factor: float,
                          base_venta: float, hay_anterior: bool) -> tuple[list | None, str | None, bool]:
    """«Por categoría» del grupo, del cubo del mes (las mismas reglas que sin filtro: lo que no vino en el archivo
    del año anterior, o este mes, va aparte y no suma). (filas, motivo si no se puede, cuadra)."""
    from app.services.vip_resumenes import lectura as lectura2  # noqa: PLC0415

    if grupo.cod is None:
        return None, grupo.motivo or filtro_vip.SUCURSAL_Y_OTRO, True
    armandose = ("Las categorías del grupo todavía se están armando (salen del detalle de cada cliente): unos "
                 "minutos.")
    if cubo is None:
        return None, armandose, True
    try:
        por_clave, _v0, _v2 = lectura2.categorias_del_grupo(cubo, grupo.cod)
    except lectura2.SinTajadaPersona:   # un cubo de antes de la etapa 6: se está rearmando
        return None, armandose, True
    nombres = {reglas.clave(x["valor"]): x["valor"] for x in grupo.base.get("categorias") or []}
    afuera = {reglas.clave(x["valor"]) for x in (grupo.base.get("ausentes") or {}).get("categoria") or []}
    filas, clave_de = {}, {}
    for k, x in por_clave.items():
        if k in afuera or not (x[0] or x[2]):
            continue
        nombre = nombres.get(k, k)
        filas[nombre] = (x[0], x[2], x[3])
        clave_de[nombre] = k
    if hay_anterior:
        salida = aportes(filas, base_venta, factor)
    else:
        salida = [{"valor": v, "venta": a, "venta_antes": None, "diferencia": None, "variacion": None, "puntos": None,
                   "clientes": n} for v, (a, _, n) in sorted(filas.items(), key=lambda x: -x[1][0])]
    for f_ in salida:
        x = por_clave[clave_de[f_["valor"]]]
        f_["factores"] = efectos_de(Dim(x[0], 0, x[6], x[3]), Dim(x[2], 0, x[8], x[5]), factor) if hay_anterior else None
    suma = sum(x[0] for k, x in por_clave.items() if k not in afuera)
    suma_ant = sum(x[2] for k, x in por_clave.items() if k not in afuera)
    # Un grupo sin venta (por ejemplo, uno que no compró ese mes) no tiene nada que cuadrar.
    cuadra = fila["venta"] <= 0 or (not afuera and _cuadra(suma, fila["venta"]) and (
        not hay_anterior or not fila_ant or fila_ant["venta"] <= 0 or _cuadra(suma_ant, fila_ant["venta"])))
    return salida, None, cuadra


def _con_el_filtro(salida: dict, grupo: Grupo, leido: dict, mes: date, anterior: date, ultimo: date, factor: float,
                   base_venta: float | None, hay_anterior: bool) -> None:
    """Lo que cambia en el informe de un grupo: lo que no se puede filtrar va como sin filtro y en `no_se_puede`
    (la pantalla pone el aviso en su lugar); el canal y la marca propia salen de la venta de cada cliente; «Por
    categoría», del cubo; y se suman las predicciones del grupo y `filtro` (sobre cuántos se calcula)."""
    b = grupo.base
    no_se_puede = {}
    for k, motivo in NO_SE_FILTRA.items():
        salida[k] = b.get(k)
        no_se_puede[k] = motivo
    salida["ausentes"] = b.get("ausentes")
    serie = leido["serie"]
    salida["canales"], salida["marca_propia"] = _repartos_del_grupo(serie, mes, anterior, hay_anterior, factor, b)
    salida["notas"] = {"canales": NOTA_CANALES, "marca_propia": NOTA_MARCA_PROPIA}
    filas, motivo, cuadra = _categorias_del_grupo(grupo, leido.get("cubo"), serie[mes], serie.get(anterior), factor,
                                                  base_venta or 0, hay_anterior)
    if motivo:
        salida["categorias"] = b.get("categorias")
        no_se_puede["categorias"] = motivo
    else:
        salida["categorias"] = filas
    salida["cuadra"] = {"sucursal": (b.get("cuadra") or {}).get("sucursal", True), "categoria": cuadra}
    pred = leido.get("predicciones") or [0, None, 0]
    esp = leido.get("esperada") or [0, 0]
    salida["predicciones"] = {
        "analisis": salida["valentina"]["mes"], "de": len(grupo.ids), "con_analisis": int(pred[0] or 0),
        "probabilidad_promedio": round(float(pred[1]), 3) if pred[1] is not None else None,
        "alto_riesgo": int(pred[2] or 0), "umbral_alto": RIESGO_ALTO,
        "venta_esperada": ({"mes": vip.sumar_meses(mes, 1).strftime("%Y-%m"), "total": int(esp[1] or 0),
                            "clientes": int(esp[0] or 0)} if mes == ultimo else None),
        "venta_esperada_motivo": (None if mes == ultimo else
                                  "La venta esperada es la del mes que viene: se muestra con el último mes cargado."),
        "proximas": salida["valentina"]["proxima"],
        "es_estimacion": True,
    }
    salida["filtro"] = grupo.info
    salida["no_se_puede"] = no_se_puede


# ---------------------------------------------------------------------------
# El informe ya armado, guardado en la base hasta que cambian los datos
# ---------------------------------------------------------------------------
# Armarlo lleva 1 a 2 segundos (dos o tres consultas pesadas a Supabase); traerlo
# ya armado, una consulta chica. Se guarda en la base y no en la memoria del
# servidor porque así sobrevive a cada publicación de la API (se reinicia) y no
# ocupa la memoria, que es poca. Es un derivado de las tablas VIP: igual de
# confidencial (vip_gestion_guardada, migración 0120).

# Cuántos informes armados se guardan de los datos de hoy (cada uno, unos 50 KB): los últimos que se armaron.
TOPE_GUARDADOS = 12


def _huella_del_codigo() -> str:
    """El código que arma el informe: con otra versión de este archivo, de clientes_vip.py, de
    clientes_vip_eventos.py, de clientes_vip_reglas.py o de lo del filtro general (clientes_vip_filtro.py y, de la
    etapa 2, lectura.py y perfil.py), lo guardado antes no vale (se vuelve a armar)."""
    from app.services.vip_resumenes import lectura as lectura2  # noqa: PLC0415
    from app.services.vip_resumenes import perfil as perfil2  # noqa: PLC0415

    h = hashlib.sha256()
    for archivo in (__file__, vip.__file__, ev.__file__, reglas.__file__, filtro_vip.__file__, lectura2.__file__,
                    perfil2.__file__):
        try:
            h.update(Path(archivo).read_bytes())
        except OSError:  # sin el código a mano, que no valga nada de lo guardado antes de este arranque
            h.update(datetime.now(timezone.utc).isoformat().encode())
    return h.hexdigest()[:16]


HUELLA_DEL_CODIGO = _huella_del_codigo()

# La versión de los datos cambia con todo lo que cambia el informe:
# - vip_cargas: al empezar una carga (una fila más), con cada tanda (`filas`) y al terminarla (`estado`,
#   `terminada_at`: ahí se rehacen vip_mes_dimension y vip_clientes);
# - vip_cliente_valentina: cuando Valentina publica lo de cada cliente (`actualizado`);
# - vip_informes: cuando publica su informe (la predicción);
# - alembic_version: una migración que toque los datos;
# - vip_resumen «margen:» (solo si alguna vez se cargó el costo por artículo): el margen de un mes cuyo archivo no lo
#   traía sale de ahí, y se rearma en el trabajo aparte después de cargar o anular costos;
# - calendario_barras: las acciones comerciales de Tienda Inglesa hasta el último mes cargado (el bloque «Eventos
#   comerciales»), con su tipo, nombre y fechas: cualquier cambio, una nueva o una borrada cambia la versión (lo que
#   se planifica para después del último mes cargado, no). Son unas 1.000 filas: unos milisegundos.
# Y en :codigo, el código (HUELLA_DEL_CODIGO) y el mes de hoy (el aviso «todavía no terminó»).
_VERSION = f"""md5(concat_ws('|', CAST(:codigo AS text),
    (SELECT max(version_num) FROM alembic_version),
    (SELECT concat_ws(',', count(*), max(id), count(*) FILTER (WHERE estado = 'cargando'), sum(filas), max(terminada_at))
       FROM vip_cargas),
    (SELECT concat_ws(',', count(*), max(actualizado)) FROM vip_cliente_valentina),
    (SELECT concat_ws(',', count(*), max(id)) FROM vip_informes),
    (SELECT string_agg(concat_ws(',', r.clave, r.created_at), '|' ORDER BY r.clave) FROM vip_resumen r
       WHERE r.clave LIKE 'margen:%' AND EXISTS (SELECT 1 FROM vip_cargas_externas e WHERE e.tipo = 'costos')),
    (SELECT md5(coalesce(string_agg(concat_ws('~', id, banda, nombre, desde, hasta), '|' ORDER BY id), ''))
       FROM calendario_barras WHERE mundo = '{ev.MUNDO}' AND seccion = '{ev.SECCION}'
         AND desde < (SELECT max(mes) FROM vip_cliente_mes) + interval '1 month')))"""
# En una consulta: la versión, el último mes cargado, si el mes pedido está y el informe guardado (si hay).
_BUSCAR = f"""
SELECT v.version, v.ultimo, EXISTS (SELECT 1 FROM vip_cliente_mes WHERE mes = COALESCE(CAST(:mes AS date), v.ultimo)),
       g.cuerpo
FROM (SELECT {_VERSION} AS version, (SELECT max(mes) FROM vip_cliente_mes) AS ultimo) v
LEFT JOIN vip_gestion_guardada g ON g.version = v.version AND g.mes = COALESCE(CAST(:mes AS date), v.ultimo)
"""
# Lo mismo para un grupo del filtro general (etapa 3), en una consulta, en su propia tabla (vip_gestion_filtrada, de
# la 0123): vip_gestion_guardada queda como en la etapa 2, así volver a ese código no rompe su guardado. Su versión
# suma la marca del perfil y del cubo del mes (lo que arma el trabajo de la etapa 2), así el informe sin filtro no se
# invalida con cada corrida del trabajo: los primeros 16 caracteres son los de la versión sin filtro (así se sabe de
# qué datos es). Si no está guardado, trae el perfil del mes (para elegir los clientes sin otra consulta).
_BUSCAR_FILTRADO = f"""
WITH v AS (SELECT {_VERSION} AS version, (SELECT max(mes) FROM vip_cliente_mes) AS ultimo),
     m AS (SELECT COALESCE(CAST(:mes AS date), v.ultimo) AS mes, v.version, v.ultimo FROM v),
     p AS (SELECT p.datos, concat_ws(',', p.huella, p.corrida_id, p.created_at) AS marca
           FROM vip_cliente_perfil p JOIN m ON p.mes = m.mes),
     c AS (SELECT concat_ws(',', r.huella, r.corrida_id, r.created_at) AS marca
           FROM vip_resumen r JOIN m ON r.clave = 'cubo:' || to_char(m.mes, 'YYYY-MM')),
     f AS (SELECT left(m.version, 16) || left(md5(concat_ws('|', m.version, (SELECT marca FROM p),
                                                            (SELECT marca FROM c))), 16) AS version FROM m)
SELECT m.version, m.ultimo, EXISTS (SELECT 1 FROM vip_cliente_mes WHERE mes = m.mes), f.version, g.cuerpo,
       CASE WHEN g.cuerpo IS NULL THEN (SELECT datos FROM p) END, m.mes
FROM m CROSS JOIN f
LEFT JOIN vip_gestion_filtrada g ON g.version = f.version AND g.mes = m.mes AND g.filtro = :filtro
"""
# Guarda uno y borra lo de otras versiones y, de esta, lo que pasa del tope (los más viejos): la tabla nunca pasa de
# TOPE_GUARDADOS informes (unos 600 KB), así que no mira el freno de espacio (`espacio.hay_lugar`: medir la base
# entera tarda más que armar el informe). Si otro lo guardó a la vez, queda el suyo.
_GUARDAR = """
WITH viejos AS (
    DELETE FROM vip_gestion_guardada
    WHERE version <> :version
       OR mes NOT IN (SELECT mes FROM vip_gestion_guardada WHERE version = :version ORDER BY creado DESC LIMIT :quedan)
)
INSERT INTO vip_gestion_guardada (version, mes, cuerpo, creado) VALUES (:version, :mes, :cuerpo, clock_timestamp())
ON CONFLICT (version, mes) DO NOTHING
"""
# Lo mismo para un grupo: borra los de otros datos (los primeros 16 caracteres de la versión), el de ese grupo y mes
# de otra versión y lo que pasa del tope (los más viejos).
_GUARDAR_FILTRADO = """
WITH viejos AS (
    DELETE FROM vip_gestion_filtrada
    WHERE left(version, 16) <> left(:version, 16)
       OR (filtro = :filtro AND mes = :mes AND version <> :version)
       OR (version, mes, filtro) NOT IN (
              SELECT version, mes, filtro FROM vip_gestion_filtrada ORDER BY creado DESC LIMIT :quedan_filtrados)
)
INSERT INTO vip_gestion_filtrada (version, mes, filtro, cuerpo, creado)
VALUES (:version, :mes, :filtro, :cuerpo, clock_timestamp())
ON CONFLICT (version, mes, filtro) DO NOTHING
"""
# Los informes de grupos que se guardan (los últimos que se armaron).
TOPE_FILTRADOS = 24
# La tabla la crea la migración 0120, que en Render corre con el servidor ya atendiendo: hasta ver que existe, la
# búsqueda va en un punto de guardado, así si falla el pedido sigue (armándolo sin guardar).
_HAY_TABLA = {"vista": False}


def a_json(datos: dict) -> bytes:
    """El informe como lo manda la API: lo mismo que arma FastAPI cuando una ruta devuelve el diccionario."""
    return JSONResponse(jsonable_encoder(datos)).body


async def _buscar(db: AsyncSession, codigo: str, mes: date | None):
    params = {"codigo": codigo, "mes": mes}
    if _HAY_TABLA["vista"]:
        return (await db.execute(text(_BUSCAR), params)).one()
    try:
        async with db.begin_nested():
            fila = (await db.execute(text(_BUSCAR), params)).one()
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: no se pudo buscar el informe guardado (%s); se arma sin guardar", type(exc).__name__)
        return None
    _HAY_TABLA["vista"] = True
    return fila


async def _guardar(db: AsyncSession, version: str, mes: date, cuerpo: bytes, filtro: str = "") -> None:
    if filtro:
        sql, params = _GUARDAR_FILTRADO, {"version": version, "mes": mes, "cuerpo": cuerpo, "filtro": filtro,
                                          "quedan_filtrados": TOPE_FILTRADOS - 1}
    else:
        sql, params = _GUARDAR, {"version": version, "mes": mes, "cuerpo": cuerpo, "quedan": TOPE_GUARDADOS - 1}
    try:
        async with db.begin_nested():
            await db.execute(text(sql), params)
    except SQLAlchemyError as exc:  # sin guardar (por ejemplo, la base llena y en solo lectura), el informe sale igual
        logger.warning("clientes_vip: no se pudo guardar el informe armado (%s)", type(exc).__name__)


_HAY_FILTRO = {"vista": False}


async def _buscar_filtrado(db: AsyncSession, codigo: str, mes: date | None, filtro: str):
    """La versión, el informe guardado del grupo y, si no está, el perfil del mes. None si todavía no está la tabla
    del perfil o la columna del filtro (la 0123 corriendo con el servidor ya atendiendo): se arma sin guardar. Como
    `_buscar`: en un punto de guardado solo hasta verlas una vez."""
    params = {"codigo": codigo, "mes": mes, "filtro": filtro}
    if _HAY_FILTRO["vista"]:
        return (await db.execute(text(_BUSCAR_FILTRADO), params)).one()
    try:
        async with db.begin_nested():
            fila = (await db.execute(text(_BUSCAR_FILTRADO), params)).one()
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: no se pudo buscar el informe del grupo (%s); se arma sin guardar", type(exc).__name__)
        return None
    _HAY_FILTRO["vista"] = True
    return fila


async def informe_filtrado(db: AsyncSession, mes: date | None, filtro: "filtro_vip.Filtro",
                           puede_cargar: bool = False) -> bytes | None:
    """El informe de un grupo del filtro general (etapa 3), en JSON: el guardado si nada cambió (una consulta); si
    no, lo arma con el perfil del mes (`gestion` con el grupo) y lo guarda. None si no hay datos; ValueError si ese
    mes no está cargado; filtro_vip.SinPerfil si todavía no hay perfil de ese mes (409, con el motivo);
    filtro_vip.FiltroInvalido si un valor no existe ese mes (400)."""
    hoy = hoy_en_uruguay()
    clave_filtro = filtro.clave()
    fila = await _buscar_filtrado(db, f"{HUELLA_DEL_CODIGO}|{hoy:%Y-%m}", mes, clave_filtro)
    perfil = None
    version_f = None
    if fila is None:
        ultimo = await filtro_vip.ultimo_mes(db)
        if ultimo is None:
            return None
        m = mes or ultimo
        if not await _mes_cargado(db, m):
            raise ValueError(f"No hay datos de {vip.nombre_mes(m)}")
        perfil = (await filtro_vip.perfiles(db, [m])).get(m)
    else:
        _version, ultimo, esta, version_f, cuerpo, blob, m = fila
        if ultimo is None:
            return None
        if not esta:
            raise ValueError(f"No hay datos de {vip.nombre_mes(mes)}")
        if cuerpo is not None:
            return bytes(cuerpo)
        perfil = filtro_vip.pf.leer_perfil(bytes(blob)) if blob is not None else None
    if perfil is None:
        raise await filtro_vip.sin_perfil(db, m, puede_cargar)
    pos = await filtro_vip.posiciones_en_la_base(db, perfil, filtro)
    ids = [perfil.ids[i] for i in pos]
    base_bytes = await informe(db, m)
    if base_bytes is None:  # se borró todo entre una consulta y la otra
        return None
    base = json.loads(base_bytes)
    motivo = filtro.motivo_sin_categorias()
    cod = None if motivo else filtro_vip.codigos(filtro, perfil.sucursales, perfil.hay_canal, perfil.hay_persona)
    grupo = Grupo(ids=ids, base=base, cod=cod, info=filtro_vip.describir(filtro, perfil, len(ids), m, ultimo),
                  meses=[vip.mes_de(x["mes"]) for x in base.get("serie") or []], motivo=motivo)
    datos = await gestion(db, m, hoy, grupo)
    if datos is None:
        return None
    cuerpo = a_json(datos)
    if version_f:
        await _guardar(db, version_f, m, cuerpo, clave_filtro)
    return cuerpo


async def _mes_cargado(db: AsyncSession, mes: date) -> bool:
    return (await db.execute(text("SELECT 1 FROM vip_cliente_mes WHERE mes = :m LIMIT 1"), {"m": mes})).first() is not None


async def informe(db: AsyncSession, mes: date | None = None, filtro: "filtro_vip.Filtro | None" = None,
                  puede_cargar: bool = False) -> bytes | None:
    """El informe del mes (por defecto, el último cargado) en JSON, listo para
    mandar: el guardado si los datos no cambiaron desde que se armó; si no, lo
    arma (`gestion`) y lo guarda. Lo mismo que `gestion`, byte por byte. None si
    no hay datos; ValueError si ese mes no está cargado. Con un `filtro` (etapa
    3), el de ese grupo (`informe_filtrado`)."""
    if filtro is not None and not filtro.vacio():
        return await informe_filtrado(db, mes, filtro, puede_cargar)
    hoy = hoy_en_uruguay()
    fila = await _buscar(db, f"{HUELLA_DEL_CODIGO}|{hoy:%Y-%m}", mes)
    if fila is None:
        datos = await gestion(db, mes, hoy)
        return None if datos is None else a_json(datos)
    version, ultimo, esta, cuerpo = fila
    if ultimo is None:
        return None
    if not esta:
        raise ValueError(f"No hay datos de {vip.nombre_mes(mes)}")
    if cuerpo is not None:
        return bytes(cuerpo)
    datos = await gestion(db, mes or ultimo, hoy)
    if datos is None:  # se borró todo entre una consulta y la otra
        return None
    cuerpo = a_json(datos)
    await _guardar(db, version, mes or ultimo, cuerpo)
    return cuerpo


def _regla_del_grupo(clave: str) -> str:
    if clave == GRUPO_NO_CALIFICARIAN:
        return ("Son VIP y, con la regla de selección (la cargada por Fidelidad o la deducida), con su compra de la "
                "última ventana completa hoy no calificarían.")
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


async def ids_del_grupo(db: AsyncSession, clave: str, mes: date | None = None,
                        filtro: "filtro_vip.Filtro | None" = None) -> tuple[str, list[int], dict]:
    """El nombre y los clientes de un grupo para accionar, ordenados, y qué se
    usó para armarla (el mes, para «Bajaron la frecuencia»; el análisis de
    Valentina, para los demás), para el registro. Las mismas reglas que
    `gestion`: ValueError si el grupo no existe o no se puede armar.

    Con un `filtro` (etapa 3), solo los de ese grupo (como estaban en `mes`, o
    en el último mes); y «segmento» es el grupo del filtro entero. Devuelve
    también, en lo usado, la clave del control: la del grupo (así cada cliente
    cae siempre del mismo lado de esa acción) o «segmento:<filtro>»."""
    if filtro is not None and not filtro.vacio():
        m, _ultimo, perfil, pos = await filtro_vip.grupo(db, mes, filtro)
        del_filtro = [perfil.ids[i] for i in pos]
        texto_filtro = filtro_vip.texto(filtro, perfil.sucursales)
        usado_filtro = {"filtro": filtro.clave(), "mes_del_perfil": perfil.mes}
        if clave == GRUPO_SEGMENTO:
            return (f"Segmento {texto_filtro}", del_filtro,
                    {**usado_filtro, "control": f"{GRUPO_SEGMENTO}:{filtro.clave()}"})
        nombre, ids, usado = await ids_del_grupo(db, clave, mes, None)
        elegidos = set(del_filtro)
        return (f"{nombre} ({texto_filtro})", [i for i in ids if i in elegidos],
                {**usado, **usado_filtro, "control": clave})
    if clave == GRUPO_SEGMENTO:
        raise ValueError("El grupo «segmento» es el del filtro general: elegí al menos un corte")
    if clave == GRUPO_NO_CALIFICARIAN:
        # Etapa 6 (#15): los VIP que con la regla de selección hoy no calificarían (lo calcula el trabajo aparte).
        from app.services import clientes_vip_tienda  # noqa: PLC0415

        ids, huella_calc, aviso = await clientes_vip_tienda.lista(db, "salen")
        if ids is None:
            # Si el cálculo no se pudo hacer (el número de cliente no cruza, la regla no llega), su «Acá va»: nunca un
            # grupo de 0 clientes que parezca «nadie dejaría de calificar».
            raise ValueError(aviso or ("Todavía no está calculado quiénes no calificarían hoy (hace falta la venta de "
                                       "todos los clientes; la pasa inteligencia comercial)"))
        return nombre_del_grupo(clave), ids, {"seleccion": huella_calc, "control": clave,
                                              **({"desactualizada": True} if aviso else {})}
    nombre = nombre_del_grupo(clave)
    alerta = reglas_alertas.tipo_de_la_clave(clave)
    if alerta is not None:
        # Las alertas de cada cliente contra su propia historia (30/12/2026), del último mes cerrado (o del pedido).
        from app.services import clientes_vip_alertas  # noqa: PLC0415

        x, ids = await clientes_vip_alertas.ids_de(db, alerta, mes.strftime("%Y-%m") if mes else None)
        return nombre, sorted(ids), {"mes": x.mes, "control": clave}
    v, c = VipClienteValentina, VipCliente
    if clave == GRUPO_FRECUENCIA:
        cargados = set((await db.execute(select(distinct(VipClienteMes.mes)))).scalars().all())
        if not cargados:
            raise ValueError("Todavía no hay datos cargados")
        mes = mes or max(cargados)
        if mes not in cargados:
            raise ValueError(f"No hay datos de {vip.nombre_mes(mes)}")
        falta = _falta_para_frecuencia(mes, cargados, hoy_en_uruguay())
        if falta:
            raise ValueError(falta)
        ids = (await db.execute(text(f"SELECT id_cliente FROM ({_FRECUENCIA.replace('@@J_CM@@', '')}) g"),
                                _params_frecuencia(mes))).scalars().all()
        return nombre, sorted(int(i) for i in ids), {"mes": mes.strftime("%Y-%m"), "control": clave}
    mes_val = await db.scalar(select(func.max(v.mes)))
    if not mes_val:
        raise ValueError("Valentina todavía no publicó su análisis de cada cliente")
    usado = {"analisis": mes_val.strftime("%Y-%m"), "control": clave}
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
