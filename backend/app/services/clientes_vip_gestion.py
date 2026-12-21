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
productos y las subcategorías (el detalle comprimido) llegan en la etapa 2.

Cómo se compara:
- Mismos clientes (la tabla ya es solo de los VIP) contra el mismo mes del año
  anterior. Si los meses tienen distinta cantidad de días (un febrero
  bisiesto), se compara la venta por día: la de antes se lleva a los días de
  ahora.
- Venta y margen sin IVA, como vienen en el archivo.
- La variación de la venta se reparte en clientes activos × compras por
  cliente × gasto por compra con LMDI: los tres efectos suman la variación.
"""
from __future__ import annotations

import calendar
import hashlib
import math
import re
import unicodedata
from datetime import date
from functools import lru_cache

from sqlalchemy import distinct, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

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

GRUPO_RIESGO = "riesgo"
GRUPO_FRECUENCIA = "frecuencia"
GRUPO_DEJARON = "dejaron:"  # + el nombre de la categoría

ACCIONES = {
    GRUPO_RIESGO: "Contacto personal o un beneficio para que se queden (por ejemplo, un cupón de lo que más compran).",
    GRUPO_FRECUENCIA: "Un beneficio por volver en la semana: descuento en la próxima compra o envío sin cargo.",
    GRUPO_DEJARON: "Cupón o recordatorio de {categoria} para que la vuelvan a comprar.",
}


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
    redondeados = {k: round(x) for k, x in efectos.items()}
    resto = total - sum(redondeados.values())
    if resto:
        redondeados[max(efectos, key=lambda k: abs(efectos[k]))] += resto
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


def _normal(texto: str) -> str:
    """Sin tildes, en mayúsculas y con un solo espacio entre palabras."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sin_tildes.upper()).strip()


_SEPARADORES = re.compile(r"\s*(?:[,;/+|]|\bY\b)\s*")
_VERBOS = re.compile(r"^(?:DEJO DE COMPRAR|YA NO COMPRA|DEJO|ABANDONO)\b\s*:?\s*")


@lru_cache(maxsize=8)
def _buscador(conocidas: tuple[str, ...]) -> list[tuple[re.Pattern, str]]:
    """Cada categoría conocida como palabra entera, sin tildes ni mayúsculas,
    de la más larga a la más corta. Se arma una vez por lista."""
    canonicas: dict[str, str] = {}
    for nombre in conocidas:
        normal = _normal(nombre or "")
        if normal and normal not in canonicas:
            canonicas[normal] = nombre
    return [(re.compile(rf"(?<![A-Z0-9]){re.escape(n)}(?![A-Z0-9])"), canonicas[n])
            for n in sorted(canonicas, key=len, reverse=True)]


def categorias_dejadas(texto: str | None, conocidas: list[str] | tuple[str, ...]) -> list[str]:
    """Las categorías que nombra lo que dejó un cliente según Valentina
    (`vip_cliente_valentina.dejo`: un texto corto que ella escribe, como
    «ALMACEN» o «Bebidas (octubre), Perfumería»), con el nombre como viene en
    los datos.

    Busca primero las categorías conocidas, sin mirar tildes ni mayúsculas y
    como palabras enteras (si una está adentro de otra más larga, gana la
    larga). Si no encuentra ninguna, usa las partes del texto separadas por
    coma, punto y coma, barra o «y», sin lo que va entre paréntesis. Sin
    repetir, en el orden en que aparecen. Pura."""
    if not texto or not texto.strip():
        return []
    t = _normal(texto)
    encontradas: list[tuple[int, int, str]] = []
    for patron, nombre in _buscador(tuple(conocidas)):
        for m in patron.finditer(t):
            if not any(a < m.end() and m.start() < b for a, b, _ in encontradas):
                encontradas.append((m.start(), m.end(), nombre))
    salida: list[str] = []
    if encontradas:
        for _, _, nombre in sorted(encontradas):
            if nombre not in salida:
                salida.append(nombre)
        return salida
    for parte in _SEPARADORES.split(re.sub(r"\([^)]*\)", " ", t)):
        parte = _VERBOS.sub("", parte.strip()).strip(" .:-")
        if len(parte) >= 3 and parte not in salida:
            salida.append(parte)
    return salida


def repartir_control(ids, clave: str) -> set[int]:
    """El grupo de control de una lista: la mitad de los clientes (la mitad
    para abajo si son impares), elegida por un hash del número de cliente y
    del grupo. Para la misma lista sale siempre igual, es pareja y no mira
    ningún dato del cliente. A los de control no se les manda la acción: se
    compara lo que compran unos y otros después, para saber si rindió. Pura."""
    orden = sorted({int(i) for i in ids}, key=lambda i: hashlib.sha256(f"{clave}|{i}".encode()).hexdigest())
    return set(orden[: len(orden) // 2])


def nombre_del_grupo(clave: str) -> str:
    if clave == GRUPO_RIESGO:
        return "Alto riesgo de abandono"
    if clave == GRUPO_FRECUENCIA:
        return "Bajaron la frecuencia"
    if clave.startswith(GRUPO_DEJARON) and clave[len(GRUPO_DEJARON):]:
        return f"Dejaron {clave[len(GRUPO_DEJARON):]}"
    raise ValueError("Ese grupo no existe")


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


def _pct(parte: float, total: float) -> float | None:
    return round(100 * parte / total, 1) if total else None


def _lista(nombres: list[str], n: int = 6) -> str:
    nombres = sorted(nombres)
    return ", ".join(nombres[:n]) + (f" y {len(nombres) - n} más" if len(nombres) > n else "")


# Lo que se mira en cada mes: cuántos clientes traen el dato → qué dice el aviso si no lo trae ninguno.
CAMPOS = {
    "con_marca_propia": "La venta de marca propia vino en cero",
    "con_ecommerce": "La venta online (e-commerce) vino en cero",
    "con_smart": "La venta Smart vino en cero",
    "con_sucursal": "La sucursal donde más compró cada cliente vino vacía",
    "con_categorias": "Las categorías principales de cada cliente vinieron vacías",
}
PROPORCIONES = {
    "venta_ecommerce": "La parte de e-commerce",
    "venta_marca_propia": "La parte de marca propia",
    "venta_smart": "La parte Smart",
    "margen": "El margen",
}


def avisos_de_calidad(*, mes: date, meses: list[date], serie: dict[date, dict],
                      presentes: dict[str, dict[date, set[str]]], suma_dimension: dict[str, int]) -> list[dict]:
    """Los avisos del panel de calidad de los datos (Carolina: que avise
    cuando falta una categoría, cambia una sucursal o algo viene vacío).

    - Meses que faltan entre el primero y el último cargado.
    - Categorías y sucursales que estaban el mes anterior o el mismo mes del
      año anterior y este mes no, y las que aparecen por primera vez (una
      sucursal que cambió de nombre se ve como una que falta y otra nueva).
    - Campos que vienen vacíos para todos este mes (la marca propia en cero…).
    - Saltos de 5 puntos o más en una proporción contra el mes anterior.
    - Categorías o sucursales que no suman la venta del mes.
    - 20% menos clientes que el mes anterior (¿archivo incompleto?) y muchos
      clientes con margen cero o negativo.

    `serie`: mes → los totales de ese mes (ver `_serie`). `presentes`:
    "categoria"/"sucursal" → mes → nombres con venta. `suma_dimension`:
    "categoria"/"sucursal" → lo que suman este mes. Pura."""
    avisos: list[dict] = []
    fila = serie[mes]
    previo, anterior = vip.sumar_meses(mes, -1), vip.sumar_meses(mes, -12)

    if meses:
        faltan = [m for k in range(vip.meses_entre(meses[0], meses[-1]) + 1)
                  if (m := vip.sumar_meses(meses[0], k)) not in serie]
        if faltan:
            avisos.append({"tipo": "meses", "texto": f"Faltan meses en el medio: {', '.join(vip.nombre_mes(m) for m in faltan)}. "
                                                     "Lo que se compare con esos meses no se puede calcular."})

    for dimension, (una, varias) in (("categoria", ("la categoría", "categorías")), ("sucursal", ("la sucursal", "sucursales"))):
        por_mes = presentes.get(dimension, {})
        ahora = por_mes.get(mes, set())
        contra = [m for m in (previo, anterior) if por_mes.get(m)]
        if not ahora or not contra:
            continue
        faltan = set().union(*(por_mes[m] for m in contra)) - ahora
        nuevas = ahora - set().union(*(por_mes[m] for m in contra))
        if faltan:
            donde = " y en ".join(vip.nombre_mes(m) for m in contra if faltan & por_mes[m])
            avisos.append({"tipo": dimension, "texto": (
                f"Este mes no vino {una} {_lista(list(faltan))}, que estaba en {donde}." if len(faltan) == 1 else
                f"Este mes no vinieron {len(faltan)} {varias} que estaban en {donde}: {_lista(list(faltan))}.")})
        if nuevas:
            nunca = " ni en ".join(vip.nombre_mes(m) for m in contra)
            avisos.append({"tipo": dimension, "texto": (
                f"Apareció {una} {_lista(list(nuevas))}, que no estaba en {nunca}." if len(nuevas) == 1 else
                f"Aparecieron {len(nuevas)} {varias} que no estaban en {nunca}: {_lista(list(nuevas))}.")
                + " Si es una que cambió de nombre, las comparaciones la cuentan como nueva."})

    for campo, que in CAMPOS.items():
        if fila["filas"] and not fila[campo]:
            nunca = all(not s[campo] for s in serie.values())
            avisos.append({"tipo": "vacio", "texto": (
                f"{que} para todos los clientes "
                + ("en todos los meses: el archivo no trae ese dato." if nunca
                   else f"en {vip.nombre_mes(mes)}, y otros meses sí vino con datos."))})

    if previo in serie and serie[previo]["venta"] > 0 and fila["venta"] > 0:
        for campo, nombre in PROPORCIONES.items():
            ahora_pct = 100 * fila[campo] / fila["venta"]
            antes_pct = 100 * serie[previo][campo] / serie[previo]["venta"]
            if abs(ahora_pct - antes_pct) >= SALTO_PUNTOS:
                avisos.append({"tipo": "salto", "texto": (
                    f"{nombre} pasó de {_coma(antes_pct)}% a {_coma(ahora_pct)}% contra {vip.nombre_mes(previo)}: "
                    "revisá si cambió cómo viene en el archivo.")})

    for dimension, que in (("categoria", "Las categorías"), ("sucursal", "Las sucursales")):
        suma = suma_dimension.get(dimension)
        if suma and fila["venta"] > 0 and abs(suma - fila["venta"]) > DIFERENCIA_DE_TOTALES * fila["venta"]:
            avisos.append({"tipo": "totales", "texto": (
                f"{que} suman {_plata(suma)} y la venta VIP del mes es {_plata(fila['venta'])} "
                f"({_coma(abs(100 * (suma / fila['venta'] - 1)))}% de diferencia): los aportes de cada una no cierran con el total.")})

    if previo in serie and serie[previo]["clientes"] and fila["clientes"] < (1 - CAIDA_DE_CLIENTES) * serie[previo]["clientes"]:
        caida = 100 * (1 - fila["clientes"] / serie[previo]["clientes"])
        avisos.append({"tipo": "clientes", "texto": (
            f"Compraron {_miles(fila['clientes'])} clientes, {_coma(caida, 0)}% menos que en {vip.nombre_mes(previo)}: "
            "revisá que el archivo del mes esté completo.")})

    if fila["clientes"] and fila["margen_no_positivo"] >= MARGEN_NO_POSITIVO * fila["clientes"]:
        avisos.append({"tipo": "margen", "texto": (
            f"{_miles(fila['margen_no_positivo'])} clientes que compraron ({_coma(100 * fila['margen_no_positivo'] / fila['clientes'], 0)}%) "
            "tienen margen cero o negativo.")})
    return avisos


def _coma(x: float, decimales: int = 1) -> str:
    return f"{x:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _plata(n: float) -> str:
    return f"$ {_coma(n / 1_000_000)} M" if abs(n) >= 1_000_000 else f"$ {_miles(round(n))}"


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
            func.count().filter((m.venta > 0) & (m.margen <= 0)),
        ).group_by(m.mes).order_by(m.mes)
    )
    claves = ("venta", "margen", "clientes", "tickets", "venta_ecommerce", "venta_smart", "venta_marca_propia", "filas",
              "con_ecommerce", "con_smart", "con_marca_propia", "con_sucursal", "con_categorias", "margen_no_positivo")
    return {f[0]: {k: int(v or 0) for k, v in zip(claves, f[1:])} for f in filas.all()}


async def _dimensiones(db: AsyncSession, meses: list[date]) -> dict[str, dict[str, dict[date, tuple[int, int]]]]:
    """categoria/sucursal → nombre → mes → (venta, clientes). Son pocas filas."""
    d = VipMesDimension
    filas = await db.execute(
        select(d.dimension, d.valor, d.mes, d.venta, d.clientes)
        .where(d.mes.in_(meses), d.dimension.in_(("categoria", "sucursal")))
    )
    salida: dict[str, dict[str, dict[date, tuple[int, int]]]] = {"categoria": {}, "sucursal": {}}
    for dimension, valor, mes, venta, clientes in filas.all():
        salida[dimension].setdefault(valor, {})[mes] = (int(venta or 0), int(clientes or 0))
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


def _ventana_frecuencia(mes: date) -> tuple[date, date, date, date]:
    anterior = vip.sumar_meses(mes, -12)
    return (vip.sumar_meses(mes, -(MESES_FRECUENCIA - 1)), mes,
            vip.sumar_meses(anterior, -(MESES_FRECUENCIA - 1)), anterior)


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
    desde, hasta, desde_antes, hasta_antes = _ventana_frecuencia(mes)
    return {"desde": desde, "hasta": hasta, "desde_antes": desde_antes, "hasta_antes": hasta_antes,
            "menos_dias": MENOS_DIAS_POR_MES * MESES_FRECUENCIA}


async def _grupo_frecuencia(db: AsyncSession, mes: date) -> tuple[int, int]:
    fila = (await db.execute(text(
        f"SELECT COUNT(*), COALESCE(SUM(GREATEST(perdida, 0)), 0) FROM ({_FRECUENCIA}) g"
    ), _params_frecuencia(mes))).one()
    return int(fila[0]), int(fila[1])


async def _categorias_conocidas(db: AsyncSession) -> list[str]:
    d = VipMesDimension
    de_meses = (await db.execute(select(distinct(d.valor)).where(d.dimension == "categoria"))).scalars().all()
    de_clientes = (await db.execute(select(distinct(VipCliente.categoria)).where(VipCliente.categoria.is_not(None)))).scalars().all()
    return [*de_meses, *(c for c in de_clientes if c not in set(de_meses))]


async def _dejaron(db: AsyncSession) -> tuple[dict[str, set[int]], date | None]:
    """categoría → clientes que la dejaron, según Valentina. Lee solo
    (cliente, texto) de quienes tienen algo en `dejo`: a lo sumo uno por cliente VIP."""
    v = VipClienteValentina
    filas = (await db.execute(select(v.id_cliente, v.dejo, v.mes).where(v.dejo.is_not(None), v.dejo != ""))).all()
    if not filas:
        return {}, None
    conocidas = await _categorias_conocidas(db)
    por_categoria: dict[str, set[int]] = {}
    conocidas = tuple(conocidas)
    for id_cliente, dejo, _ in filas:
        for categoria in categorias_dejadas(dejo, conocidas):
            por_categoria.setdefault(categoria, set()).add(int(id_cliente))
    return por_categoria, max(f[2] for f in filas)


_EN_JUEGO_DEJARON = r"""
    WITH pares AS (
        SELECT * FROM unnest(CAST(:ids AS bigint[]), CAST(:cats AS text[])) AS p(id_cliente, categoria)
    ), meses AS (
        SELECT p.categoria, ';' || lower(m.categorias) AS cats, ';' || lower(left(p.categoria, 60)) || '=' AS clave
        FROM pares p
        JOIN vip_cliente_mes m ON m.id_cliente = p.id_cliente AND m.mes BETWEEN :desde AND :hasta
        WHERE m.categorias IS NOT NULL
    )
    SELECT categoria, COALESCE(SUM(CAST(substring(split_part(substr(cats, strpos(cats, clave) + length(clave)), ';', 1)
                                                  from '^\s*(-?[0-9]+)') AS bigint)) FILTER (WHERE strpos(cats, clave) > 0), 0)
    FROM meses GROUP BY categoria
"""


async def _venta_en_juego_dejaron(db: AsyncSession, por_categoria: dict[str, set[int]], ref: date,
                                  meses_cargados: set[date]) -> dict[str, int]:
    """Lo que esos clientes compraban de la categoría por trimestre en los 12
    meses antes de los últimos 3 (de sus 3 categorías principales de cada mes,
    que es lo que trae vip_cliente_mes: es un piso). En la base, de una vez."""
    if not por_categoria:
        return {}
    desde, hasta = vip.sumar_meses(ref, -14), vip.sumar_meses(ref, -3)
    ids, cats = [], []
    for categoria, clientes in por_categoria.items():
        for i in clientes:
            ids.append(i)
            cats.append(categoria)
    filas = (await db.execute(text(_EN_JUEGO_DEJARON),
                              {"ids": ids, "cats": cats, "desde": desde, "hasta": hasta})).all()
    meses = sum(1 for k in range(12) if vip.sumar_meses(desde, k) in meses_cargados)
    trimestres = meses / 3 if meses else 0
    return {c: (round(int(v) / trimestres) if trimestres else 0) for c, v in filas}


async def gestion(db: AsyncSession, mes: date | None = None) -> dict | None:
    """El informe del mes (por defecto, el último cargado). None si no hay
    datos; ValueError si ese mes no está cargado."""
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
    resumen = {
        "venta": {"ahora": fila["venta"], "antes": round(venta_antes_aj) if fila_ant else None,
                  "diferencia": round(fila["venta"] - venta_antes_aj) if fila_ant else None,
                  "variacion": variacion(fila["venta"], venta_antes_aj)},
        "margen": {"ahora": fila["margen"], "antes": round(fila_ant["margen"] * factor) if fila_ant else None,
                   "variacion": variacion(fila["margen"], fila_ant["margen"] * factor) if fila_ant else None,
                   "pct": pct(fila, "margen"), "pct_antes": pct(fila_ant, "margen")},
        "clientes": {"ahora": fila["clientes"], "antes": fila_ant["clientes"] if fila_ant else None,
                     "variacion": variacion(fila["clientes"], fila_ant["clientes"] if fila_ant else None)},
        "acumulado": acumulado,
    }
    descomposicion = lmdi(
        (fila["clientes"], fila["tickets"], fila["venta"]),
        (fila_ant["clientes"], fila_ant["tickets"] * factor, fila_ant["venta"] * factor),
    ) if fila_ant else None

    # Sucursales y categorías: este mes, el anterior y el del año anterior.
    dims = await _dimensiones(db, [mes, previo, anterior])
    base = venta_antes_aj or 0
    por_dimension = {}
    for dimension in ("sucursal", "categoria"):
        filas = {valor: (meses_.get(mes, (0, 0))[0], meses_.get(anterior, (0, 0))[0], meses_.get(mes, (0, 0))[1])
                 for valor, meses_ in dims[dimension].items()
                 if meses_.get(mes, (0, 0))[0] or meses_.get(anterior, (0, 0))[0]}
        por_dimension[dimension] = aportes(filas, base, factor) if hay_anterior else [
            {"valor": v, "venta": a, "venta_antes": None, "diferencia": None, "variacion": None, "puntos": None,
             "clientes": n} for v, (a, _, n) in sorted(filas.items(), key=lambda x: -x[1][0])]

    segmentos = []
    for s in await _segmentos(db, mes, anterior):
        antes = s["venta_antes"] * factor
        segmentos.append({**s, "venta_antes": round(antes) if hay_anterior else None,
                          "diferencia": round(s["venta"] - antes) if hay_anterior else None,
                          "variacion": variacion(s["venta"], antes) if hay_anterior else None,
                          "puntos": round(100 * (s["venta"] - antes) / base, 2) if hay_anterior and base else None})
    orden_seg = {s: i for i, s in enumerate(vip.SEGMENTOS)}
    segmentos.sort(key=lambda s: orden_seg.get(s["segmento"], 99))

    # Lo de Valentina: su análisis de cada cliente.
    v, c = VipClienteValentina, VipCliente
    resumen_val = (await db.execute(select(
        func.count(), func.max(v.mes), func.count(v.riesgo_abandono),
        func.count().filter(v.potencial_mensual > 0), func.coalesce(func.sum(v.potencial_mensual), 0),
    ))).one()
    alto = (await db.execute(
        select(func.count(), func.coalesce(func.sum(c.venta_3m), 0))
        .select_from(v).outerjoin(c, c.id_cliente == v.id_cliente).where(v.riesgo_abandono >= RIESGO_ALTO)
    )).one()
    proxima = (await db.execute(
        select(v.proxima_categoria, func.count(), func.coalesce(func.sum(v.potencial_mensual), 0), func.avg(v.probabilidad_proxima))
        .where(v.proxima_categoria.is_not(None), v.proxima_categoria != "")
        .group_by(v.proxima_categoria).order_by(func.count().desc(), v.proxima_categoria).limit(6)
    )).all()

    # Grupos para accionar.
    grupos: list[dict] = []
    if resumen_val[2]:
        grupos.append({"clave": GRUPO_RIESGO, "clientes": int(alto[0]), "venta_en_juego": int(alto[1])})
    else:
        grupos.append({"clave": GRUPO_RIESGO, "clientes": None, "venta_en_juego": None,
                       "falta": "Valentina todavía no publicó la probabilidad de abandono de cada cliente."})
    _, _, desde_antes_f, _ = _ventana_frecuencia(mes)
    ventana_antes = {vip.sumar_meses(desde_antes_f, k) for k in range(MESES_FRECUENCIA)}
    if ventana_antes <= set(serie):
        n, en_juego = await _grupo_frecuencia(db, mes)
        grupos.append({"clave": GRUPO_FRECUENCIA, "clientes": n, "venta_en_juego": en_juego})
    else:
        grupos.append({"clave": GRUPO_FRECUENCIA, "clientes": None, "venta_en_juego": None,
                       "falta": f"Hace falta cargar {vip.nombre_mes(desde_antes_f)} a {vip.nombre_mes(anterior)} para comparar."})
    por_categoria, ref = await _dejaron(db)
    if por_categoria and ref:
        en_juego = await _venta_en_juego_dejaron(db, por_categoria, ref, set(serie))
        dejaron = [{"clave": GRUPO_DEJARON + cat, "clientes": len(ids), "venta_en_juego": en_juego.get(cat, 0),
                    "categoria": cat} for cat, ids in por_categoria.items()]
        dejaron.sort(key=lambda g: (-g["venta_en_juego"], -g["clientes"], g["categoria"]))
        grupos.extend(dejaron)
    else:
        grupos.append({"clave": GRUPO_DEJARON, "clientes": None, "venta_en_juego": None,
                       "falta": "Valentina todavía no publicó qué categorías dejó cada cliente."})
    for g in grupos:
        g.setdefault("falta", None)
        cat = g.pop("categoria", None)
        de_categoria = g["clave"].startswith(GRUPO_DEJARON)
        g["nombre"] = nombre_del_grupo(g["clave"]) if g["clave"] != GRUPO_DEJARON else "Dejaron una categoría"
        g["accion"] = (ACCIONES[GRUPO_DEJARON].format(categoria=cat or "la categoría que dejaron") if de_categoria
                       else ACCIONES[g["clave"]])
        g["regla"] = _regla_del_grupo(g["clave"])

    # Los clientes con más venta expuesta: lo que compraban por trimestre × su probabilidad de abandono.
    trimestral = func.greatest(c.venta_3m, c.venta_3m_antes)
    expuesta = trimestral * v.riesgo_abandono
    expuestos = (await db.execute(
        select(c.id_cliente, c.segmento, c.riesgo, v.riesgo_abandono, trimestral, expuesta, v.accion)
        .join(v, v.id_cliente == c.id_cliente).where(v.riesgo_abandono.is_not(None))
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
    presentes = {dim: {m: {valor for valor, meses_ in dims[dim].items() if meses_.get(m, (0, 0))[0]}
                       for m in (mes, previo, anterior)} for dim in ("categoria", "sucursal")}
    suma_dimension = {dim: sum(meses_.get(mes, (0, 0))[0] for meses_ in dims[dim].values()) for dim in ("categoria", "sucursal")}
    lista = await db.scalar(select(VipCarga).where(VipCarga.estado == "lista").order_by(VipCarga.id.desc()).limit(1))
    cortadas = await db.scalar(select(func.count()).select_from(VipCarga).where(VipCarga.estado == "cargando"))
    total_filas = fila["filas"]

    return {
        "mes": mes.strftime("%Y-%m"), "ultimo_mes": ultimo.strftime("%Y-%m"), "primer_mes": meses[0].strftime("%Y-%m"),
        "anterior": anterior.strftime("%Y-%m"), "hay_anterior": hay_anterior,
        "dias": {"mes": dias_del_mes(mes), "anterior": dias_del_mes(anterior)}, "por_dia": abs(factor - 1) > 1e-9,
        "serie": [{"mes": m.strftime("%Y-%m"), "venta": s["venta"], "margen": s["margen"], "clientes": s["clientes"],
                   "tickets": s["tickets"]} for m, s in serie.items()],
        "resumen": resumen,
        "descomposicion": descomposicion,
        "sucursales": por_dimension["sucursal"],
        "categorias": por_dimension["categoria"],
        "segmentos": segmentos,
        "grupos": grupos,
        "expuestos": [
            {"id_cliente": int(i), "segmento": s, "riesgo": int(r), "riesgo_abandono": round(float(p), 3),
             "venta_trimestral": int(t), "venta_expuesta": round(float(e)), "accion": a}
            for i, s, r, p, t, e, a in expuestos
        ],
        "valentina": {
            "mes": resumen_val[1].strftime("%Y-%m") if resumen_val[1] else None, "clientes": int(resumen_val[0]),
            "con_probabilidad": int(resumen_val[2]),
            "riesgo_alto": {"clientes": int(alto[0]), "venta_3m": int(alto[1])},
            "potencial": {"clientes": int(resumen_val[3]), "mensual": int(resumen_val[4])},
            "proxima": [{"categoria": cat, "clientes": int(n), "potencial_mensual": int(pot),
                         "probabilidad": round(float(prob), 3) if prob is not None else None}
                        for cat, n, pot, prob in proxima],
        },
        "aciertos": aciertos(list(informes), {m: s["venta"] for m, s in serie.items()}, ultimo),
        "recuperar": {"clientes": int(recuperar[0]), "venta": int(recuperar[1])},
        "sucursal_principal": [{"sucursal": s, "clientes": int(n), "venta_12m": int(v12), "bajando": int(b)}
                               for s, n, v12, b in sucursal_principal],
        "calidad": {
            "ultima_carga": {"archivo": lista.archivo, "meses": lista.meses,
                             "fecha": (lista.terminada_at or lista.created_at).isoformat()
                             if (lista.terminada_at or lista.created_at) else None} if lista else None,
            "cargas_cortadas": int(cortadas or 0),
            "avisos": avisos_de_calidad(mes=mes, meses=meses, serie=serie, presentes=presentes, suma_dimension=suma_dimension),
            "cobertura": [
                {"campo": "Sucursal donde más compró", "con_dato": fila["con_sucursal"], "total": total_filas},
                {"campo": "Sus 3 categorías principales", "con_dato": fila["con_categorias"], "total": total_filas},
                {"campo": "Compró online (e-commerce)", "con_dato": fila["con_ecommerce"], "total": total_filas},
                {"campo": "Compró marca propia", "con_dato": fila["con_marca_propia"], "total": total_filas},
                {"campo": "Margen mayor que cero", "con_dato": fila["clientes"] - fila["margen_no_positivo"],
                 "total": fila["clientes"]},
                {"campo": "Sexo", "con_dato": None, "total": total_filas},
                {"campo": "Fecha de nacimiento", "con_dato": None, "total": total_filas},
                {"campo": "Promoción en cada línea del ticket", "con_dato": None, "total": total_filas},
            ],
        },
        "definiciones": {
            "segmentos": [{"segmento": s, "regla": r} for s, r in vip.REGLAS_DE_SEGMENTO],
            "riesgo": vip.QUE_MIDE_EL_RIESGO,
            "riesgo_alto": RIESGO_ALTO, "menos_dias_por_mes": MENOS_DIAS_POR_MES, "meses_frecuencia": MESES_FRECUENCIA,
            "salto_puntos": SALTO_PUNTOS,
        },
    }


def _regla_del_grupo(clave: str) -> str:
    if clave == GRUPO_RIESGO:
        return (f"Valentina les da {round(100 * RIESGO_ALTO)}% o más de probabilidad de dejar de comprar. "
                "En juego: lo que compraron en los últimos 3 meses.")
    if clave == GRUPO_FRECUENCIA:
        return (f"Vienen {MENOS_DIAS_POR_MES} días o más por mes menos que hace un año (promedio de los últimos "
                f"{MESES_FRECUENCIA} meses contra los mismos del año anterior). En juego: lo que compran de menos en esos meses.")
    return ("Valentina vio que dejaron de comprar esa categoría (la compraban y hace 3 meses que no). En juego: lo que "
            "compraban de ella por trimestre en el año anterior a esos 3 meses (cuenta sus 3 categorías principales de "
            "cada mes, así que es un piso).")


async def ids_del_grupo(db: AsyncSession, clave: str, mes: date | None = None) -> tuple[str, list[int]]:
    """El nombre y los clientes de un grupo para accionar, ordenados. ValueError
    si el grupo no existe o no se puede armar."""
    nombre = nombre_del_grupo(clave)
    if clave == GRUPO_RIESGO:
        ids = (await db.execute(select(VipClienteValentina.id_cliente)
                                .where(VipClienteValentina.riesgo_abandono >= RIESGO_ALTO))).scalars().all()
    elif clave == GRUPO_FRECUENCIA:
        mes = mes or await db.scalar(select(func.max(VipClienteMes.mes)))
        if not mes:
            raise ValueError("Todavía no hay datos cargados")
        ids = (await db.execute(text(f"SELECT id_cliente FROM ({_FRECUENCIA}) g"), _params_frecuencia(mes))).scalars().all()
    else:
        por_categoria, _ = await _dejaron(db)
        categoria = clave[len(GRUPO_DEJARON):]
        if categoria not in por_categoria:
            raise ValueError("Nadie dejó esa categoría según el último análisis de Valentina")
        ids = list(por_categoria[categoria])
    return nombre, sorted(int(i) for i in ids)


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
