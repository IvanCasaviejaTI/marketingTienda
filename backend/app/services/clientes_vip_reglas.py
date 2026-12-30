"""Clientes VIP: las reglas puras que usan las dos etapas del informe.

Sin base, sin configuración y sin numpy: solo la biblioteca estándar. Las usan
la API (app/services/clientes_vip.py y clientes_vip_gestion.py, que las
vuelven a exportar con el mismo nombre) y el trabajo aparte de la etapa 2
(app/jobs/vip_resumenes.py), que corre en un proceso propio y no puede cargar
la configuración ni SQLAlchemy (le sumarían memoria). Así la cascada, el LMDI
y el estado de cada cliente salen de la misma cuenta en las dos etapas, y no
de dos copias que con el tiempo se separan.
"""
from __future__ import annotations

import calendar
import math
import re
import unicodedata
from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

# El orden en que se muestran los estados del cliente (microsegmentos).
SEGMENTOS = ["Creciendo", "Estable", "Nuevo", "Bajando", "En riesgo", "Perdido"]
MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
            "octubre", "noviembre", "diciembre"]

# Las cuentas que no entran en «mismos clientes» (las atípicas). Una sola lista para las dos etapas. Hoy
# ninguna: cuando Emilia las nombre, se guardan en la base (el repo es público), no acá.
EXCLUIDOS: frozenset[int] = frozenset()


# ---------------------------------------------------------------------------
# Meses
# ---------------------------------------------------------------------------

@lru_cache(maxsize=8192)  # perfil() la llama 14 veces por cliente: guardada, el trabajo de la etapa 2 tarda la mitad
def sumar_meses(d: date, n: int) -> date:
    i = d.year * 12 + (d.month - 1) + n
    return date(i // 12, i % 12 + 1, 1)


def meses_entre(desde: date, hasta: date) -> int:
    return (hasta.year - desde.year) * 12 + hasta.month - desde.month


def mes_de(texto: str) -> date:
    """'2026-03' → date(2026, 3, 1). ValueError si no es un mes."""
    if not re.fullmatch(r"\d{4}-\d{2}", texto or ""):
        raise ValueError(f"Mes inválido: {texto!r}")
    a, m = int(texto[:4]), int(texto[5:])
    if not (2000 <= a <= 2100 and 1 <= m <= 12):
        raise ValueError(f"Mes inválido: {texto!r}")
    return date(a, m, 1)


def nombre_mes(d: date, con_anio: bool = True) -> str:
    return f"{MESES_ES[d.month - 1]} {d.year}" if con_anio else MESES_ES[d.month - 1]


def mes_en_palabras(mes: str) -> str:
    """«2026-11» → «noviembre 2026» (lo que se le muestra a la gente; las claves siguen AAAA-MM). Si no es un mes, tal
    cual."""
    try:
        return nombre_mes(mes_de(str(mes)[:7]))
    except (ValueError, TypeError):
        return str(mes)


def desde_hasta(desde: str, hasta: str) -> str:
    """«de enero 2026 a noviembre 2026» (o «de noviembre 2026» si es un solo mes)."""
    if desde == hasta:
        return f"de {mes_en_palabras(desde)}"
    return f"de {mes_en_palabras(desde)} a {mes_en_palabras(hasta)}"


def trimestres_en_palabras(etiqueta: str) -> str:
    """«2024-T4 a 2025-T3» → «octubre 2024 a septiembre 2025»; «2024-T4» → «octubre a diciembre 2024». Lo de adentro
    (las claves, las pruebas) sigue con trimestres; esto es lo que se lee. Si no se entiende, tal cual."""
    partes = [x.strip() for x in str(etiqueta).split(" a ")]
    m = [re.fullmatch(r"(\d{4})-T([1-4])", x) for x in partes]
    if not partes or len(partes) > 2 or not all(m):
        return str(etiqueta)
    a0, q0 = int(m[0].group(1)), int(m[0].group(2))
    a1, q1 = int(m[-1].group(1)), int(m[-1].group(2))
    primero, ultimo = MESES_ES[3 * (q0 - 1)], MESES_ES[3 * q1 - 1]
    if a0 == a1:
        return f"{primero} a {ultimo} {a1}"
    return f"{primero} {a0} a {ultimo} {a1}"


def dias_del_mes(d: date) -> int:
    return calendar.monthrange(d.year, d.month)[1]


# ---------------------------------------------------------------------------
# Variación y LMDI
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# El estado de cada cliente (microsegmento)
# ---------------------------------------------------------------------------

def perfil(historial: dict[date, tuple[int, int]], ultimo: date, primer_mes_datos: date,
           estacional: float = 1.0) -> dict:
    """Segmento, riesgo (0-100) y venta esperada del mes que viene de UN
    cliente. `historial`: mes → (venta, tickets). Pura.

    - Perdido: no compra hace 3 meses o más.
    - Nuevo: su primera compra es de los últimos 3 meses y hay al menos 3
      meses de datos antes (si no, no se puede saber si es nuevo).
    - En riesgo: no compró el último mes (o los dos últimos), o sus últimos 3
      meses cayeron más de 40% contra los 3 de antes.
    - Bajando: cayeron entre 10% y 40%. Creciendo: subieron más de 10%.
      Estable: el resto.
    """
    def venta(k: int) -> int:
        return historial.get(sumar_meses(ultimo, -k), (0, 0))[0]

    def tickets(k: int) -> int:
        return historial.get(sumar_meses(ultimo, -k), (0, 0))[1]

    con_compra = sorted(m for m, (v, _) in historial.items() if v > 0 and m <= ultimo)
    if not con_compra:
        return {"segmento": "Perdido", "riesgo": 100, "venta_esperada": 0}
    recencia = meses_entre(con_compra[-1], ultimo)
    v3, v3a = sum(venta(k) for k in range(3)), sum(venta(k) for k in range(3, 6))
    t3, t3a = sum(tickets(k) for k in range(3)), sum(tickets(k) for k in range(3, 6))
    razon = v3 / v3a if v3a > 0 else (2.0 if v3 > 0 else 1.0)
    nuevo = con_compra[0] >= sumar_meses(ultimo, -2) and meses_entre(primer_mes_datos, con_compra[0]) >= 3

    if recencia >= 3:
        segmento = "Perdido"
    elif nuevo:
        segmento = "Nuevo"
    elif recencia >= 1 or (v3a > 0 and razon < 0.6):
        segmento = "En riesgo"
    elif razon < 0.9:
        segmento = "Bajando"
    elif razon > 1.1:
        segmento = "Creciendo"
    else:
        segmento = "Estable"

    if recencia >= 3:
        riesgo = 100
    else:
        caida = max(0.0, min(1.0, 1 - razon))
        caida_frecuencia = max(0.0, min(1.0, 1 - t3 / t3a)) if t3a > 0 else 0.0
        riesgo = round(100 * (0.45 * min(recencia, 3) / 3 + 0.35 * caida + 0.20 * caida_frecuencia))

    base = 0.5 * venta(0) + 0.3 * venta(1) + 0.2 * venta(2)
    return {"segmento": segmento, "riesgo": int(riesgo), "venta_esperada": max(0, round(base * estacional))}


# ---------------------------------------------------------------------------
# Nombres de categoría y subcategoría
# ---------------------------------------------------------------------------

def clave(texto) -> str:
    """La clave de un nombre de categoría o subcategoría, para juntar los que son el mismo escrito distinto
    («Almacén» y «ALMACEN»): «=» por «-» (el navegador lo cambia al cargar), sin acentos, en mayúsculas, con un
    solo espacio entre palabras y sin espacios en los bordes. La misma regla que `claveDeNombre` en
    frontend/lib/clientes-vip/explicacion.ts (las dos se prueban con frontend/lib/clientes-vip/claves.casos.json).
    Pura."""
    if isinstance(texto, bytes):
        texto = texto.decode("utf-8", "replace")
    t = unicodedata.normalize("NFKD", str(texto or "").replace("=", "-"))
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).upper().split())


def clave_de_nombre(valor) -> str:
    """El nombre de una sucursal o categoría para comparar entre meses: sin tildes, sin mayúsculas y sin espacios de
    más («Atlántico», «ATLANTICO» y «Atlantico » son la misma). Nada más: no se inventan equivalencias («Punta del
    Este Shopping» y «Punta Shopping» siguen siendo dos). Un nombre que no tiene letras ni números se queda como
    vino, así dos distintos no se juntan. La usan la etapa 1 (clientes_vip_gestion, que la vuelve a exportar) y el
    perfil de cada cliente de la etapa 3 (la sucursal principal). Pura."""
    texto = str(valor if valor is not None else "")
    simple = " ".join(unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().casefold().split())
    return simple if any(ch.isalnum() for ch in simple) else texto


def carga_a_medias(mes: date, estado: str, terminada: datetime | None) -> dict | None:
    """Si la última carga de un mes no sirve para medir: no terminó (se cortó o todavía sube: «cargando») o terminó
    antes de que el mes terminara, en hora de Montevideo («antes»: el archivo trae solo una parte del mes, como avisa
    gestion_vip). None si sirve. Una carga «lista» sin hora de fin (de antes de anotarla) se toma como entera. Pura."""
    if estado != "lista":
        return {"motivo": "cargando"}
    if terminada is None:
        return None
    dia = terminada.astimezone(ZoneInfo("America/Montevideo")).date() if terminada.tzinfo else terminada.date()
    if dia < sumar_meses(mes, 1):
        return {"motivo": "antes", "dia": dia.isoformat()}
    return None
