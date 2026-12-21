"""Clientes VIP: los eventos comerciales del mes, desde el Calendario (21/12/2026).

Ivan, sobre el bloque «Eventos comerciales: ¿valieron la pena?» del informe del
mes, que decía «Acá va… falta el calendario promocional»: «¿esto no podés
extraerlo del calendario? Se supone que la aplicación debe conectarse con
todo». El Calendario de la plataforma (calendario_barras) tiene cada acción
comercial de Tienda Inglesa con su tipo (la banda: Mega evento, Actividades
tácticas, Mailing GRAL…), su nombre (que trae el descuento: «FIESTA DE ESPAÑA
hasta 20% + 10% CCC», «FyV 30%») y sus fechas. Acá se leen las del mes del
informe y las del mismo mes del año anterior, sin ningún dato de clientes.

Para medir si cada una valió la pena hace falta la venta por día, que la carga
guarda desde la migración 0121 (vip_dia y vip_dia_categoria). Con eso, cada
acción va con una estimación (`estimar_venta`, `estimar_categoria`), con la
regla escrita en la pantalla (REGLA_VENTA y REGLA_CATEGORIA).

Todo lo de acá es puro: lo de la base lo trae `clientes_vip_gestion._leer` en
la misma consulta que el resto del informe. Este archivo cuenta para la huella
del informe guardado (ver `clientes_vip_gestion._huella_del_codigo`).
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from datetime import date, timedelta

from app.services.clientes_vip import nombre_mes

# De qué calendario y qué sección: las acciones comerciales de Tienda Inglesa (no Retail Media, ni los headers,
# ni los envíos sueltos, ni otro negocio).
MUNDO = "tienda_inglesa"
SECCION = "comercial"
# El tipo de acción que no entra en la base de comparación de las demás (sus días son muy distintos).
BANDA_MEGA = "MEGA EVENTO"
# Con menos días para comparar, no se estima.
MINIMO_DIAS_BASE = 3

# El orden de los tipos en la pantalla: de lo más grande a lo de todos los días. Los que no están, después.
ORDEN_DE_BANDAS = ("MEGA EVENTO", "EVENTO NF", "ESPECIALES", "MAILING GRAL", "MAILING NF", "SIN MAILING", "ECOMMERCE TI",
                   "SEASONAL 1", "SEASONAL 2", "ACTIVIDADES TACTICAS")

REGLA_VENTA = (
    "La venta VIP de cada día de la acción contra el promedio de los días del mismo mes sin esa acción (ni un Mega "
    "evento) del mismo día de la semana. Si a un día de la acción no le queda ninguno de su día de la semana (una "
    "acción de todos los lunes), no se estima: contra otros días de la semana, la diferencia sería del día y no de la "
    f"acción. Con menos de {MINIMO_DIAS_BASE} días para comparar tampoco se estima. Es un orden de magnitud: no separa "
    "lo que hicieron las otras acciones de esos días ni lo que se adelantó de los días siguientes."
)
# Los días de la semana (0 = lunes), en plural, para decir por qué una acción no se midió.
DIAS_DE_LA_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos")
REGLA_CATEGORIA = (
    "En las acciones de una categoría (por ejemplo, «FyV 30%» → Frutas y verduras), la venta VIP de esa categoría esos "
    "días contra la que tendría con el peso que tiene en la venta VIP los días del mes sin una acción de esa categoría. "
    "Va con categoría solo si el nombre nombra una sola categoría del archivo; si no, sin categoría."
)


def normal(texto: str | None) -> str:
    """Mayúsculas, sin tildes y con un espacio entre palabras. Pura."""
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().upper()


def _variacion(ahora: float, antes: float) -> float | None:
    return round(100 * (ahora / antes - 1), 1) if antes > 0 else None


# ---------------------------------------------------------------------------
# El descuento, leído del nombre
# ---------------------------------------------------------------------------

# Con qué se paga (el descuento extra de un banco o una tarjeta): como se escribe en la pantalla.
_PAGOS = {
    "CCC": "CCC", "SCOTIA": "Scotia", "SCOTIABANK": "Scotia", "ITAU": "Itaú", "BBVA": "BBVA", "SANTANDER": "Santander",
    "BROU": "BROU", "HSBC": "HSBC", "OCA": "OCA", "VISA": "Visa", "MASTER": "Master", "MASTERCARD": "Mastercard",
    "AMEX": "Amex", "DINERS": "Diners", "CABAL": "Cabal", "ANDA": "Anda", "CREDITEL": "Creditel", "PREX": "Prex",
    "MIDINERO": "Midinero",
}
# «2da al 50%», «2da al 40%/50%/60%».
_SEGUNDA = re.compile(r"(?<![\d.,])(\d)\s*(?:DA|DO|RA|TA|º|°)?\s*(?:UNIDAD\s+)?AL\s+(\d{1,2}\s*%(?:\s*/\s*\d{1,2}\s*%)*)")
# «2x1», «3x2», «4x2» (no «6x500 ml»: un número de un dígito, el primero más grande, sin unidad después).
_LLEVA_PAGA = re.compile(r"(?<![\d.,])([2-9])\s*X\s*([1-8])(?![\d.,])(?!\s*(?:ML|CC|G|GR|GRS|KG|L|LT|LTS|CM|MM|M|UN|U)\b)")
# «30%», «hasta 20%», «+ 15 %», «29%off», «15% EXTRA».
_PORCENTAJE = re.compile(r"(HASTA\s+)?(\+\s*)?(?<![\d.,])(\d{1,2}(?:[.,]\d)?)\s*%(\s*(?:OFF|EXTRA)\b)?")
_PALABRA = re.compile(r"[A-Z0-9]+")


def _pagos_cerca(t: str, desde: int, hasta: int) -> list[str]:
    """Los medios de pago escritos justo después del porcentaje («15% SCOTIA CCC») o, si no hay, justo antes
    («SCOTIA CCC 20%»): solo palabras seguidas, sin nada en el medio más que espacios, guiones o paréntesis."""
    despues = []
    for m in _PALABRA.finditer(t, hasta):
        if t[hasta:m.start()].strip(" -()") or m.group() not in _PAGOS:
            break
        despues.append(_PAGOS[m.group()])
        hasta = m.end()
    if despues:
        return despues
    antes = []
    for palabra in reversed(re.findall(r"[A-Z0-9]+|[^A-Z0-9\s\-()]", t[:desde])):
        if palabra not in _PAGOS:
            break
        antes.insert(0, _PAGOS[palabra])
    return antes


def descuento_del_nombre(nombre: str | None) -> str | None:
    """El descuento que dice el nombre de una acción del Calendario, para leerlo de un vistazo, o None si no dice
    ninguno. «FIESTA DE ESPAÑA hasta 20% + 10% CCC» → «hasta 20% +10% CCC»; «FyV 30%» → «30%»; «ROMPE PRECIOS
    LIMPIEZA +15% SCOTIA» → «+15% Scotia»; «Aniversario 2da al 40%/50% 2x1» → «2da al 40%/50% · 2x1». Las piezas van
    en el orden del nombre; un «+» se pega a la anterior. Pura."""
    t = normal(nombre)
    if not t:
        return None
    piezas: list[tuple[int, str]] = []
    usado: list[tuple[int, int]] = []
    for m in _SEGUNDA.finditer(t):
        # Sin «\» adentro de la f-string: el servidor corre Python 3.11, que no lo acepta.
        porcentajes = re.sub(r"\s+", "", m.group(2))
        piezas.append((m.start(), f"{m.group(1)}da al {porcentajes}"))
        usado.append(m.span())
    for m in _LLEVA_PAGA.finditer(t):
        if int(m.group(1)) > int(m.group(2)):
            piezas.append((m.start(), f"{m.group(1)}x{m.group(2)}"))
    for m in _PORCENTAJE.finditer(t):
        if any(a <= m.start() < b for a, b in usado):
            continue
        hasta_, mas, numero, extra = m.groups()
        texto = f"{'hasta ' if hasta_ else ''}{'+' if mas and not hasta_ else ''}{numero.replace('.', ',')}%"
        if extra and "EXTRA" in extra:
            texto += " extra"
        pagos = _pagos_cerca(t, m.start(), m.end())
        if pagos:
            texto += " " + " ".join(dict.fromkeys(pagos))
        piezas.append((m.start(), texto))
    if not piezas:
        return None
    piezas.sort()
    salida = piezas[0][1]
    for _, texto in piezas[1:]:
        salida += (" " if texto.startswith("+") else " · ") + texto
    return salida


# ---------------------------------------------------------------------------
# La categoría de una acción, si el nombre la dice con seguridad
# ---------------------------------------------------------------------------

# Cada idea de categoría: cómo se escribe en el nombre de una acción y qué tiene que decir el nombre de la categoría
# del archivo (todas las raíces de alguna de las opciones). «P&C 30%», «P 30%» o «F & P 30%» no dicen cuál es: sin
# categoría.
_CATEGORIAS: tuple[tuple[re.Pattern, tuple[tuple[str, ...], ...]], ...] = tuple(
    (re.compile(patron), raices) for patron, raices in (
        (r"\bF\s*Y\s*V\b|\bFRUTAS?\b|\bVERDURAS?\b|\bFRUTERIA\b|\bVERDULERIA\b", (("FRUTA", "VERDUR"),)),
        (r"\bLIMPIEZA\b", (("LIMPIEZA",),)),
        (r"\bCONGELADOS?\b", (("CONGELAD",),)),
        (r"\bPERFUMERIA\b|\bCUIDADO PERSONAL\b", (("PERFUMER",), ("CUIDADO PERSONAL",))),
        (r"\bBEBIDAS?\b", (("BEBIDA",),)),
        (r"\bVINOS?\b|\bMALBEC\b|\bALBARINO\b|\bTANNAT\b", (("VINO",),)),
        (r"\bCERVEZAS?\b|\bCERVECERIA\b", (("CERVEZA",),)),
        (r"\bCARNES?\b|\bCARNICERIA\b", (("CARNE",), ("CARNIC",))),
        (r"\bPESCADOS?\b|\bPESCADERIA\b", (("PESCAD",),)),
        (r"\bPANADERIA\b", (("PANADER",),)),
        (r"\bFIAMBRES?\b|\bFIAMBRERIA\b", (("FIAMBR",),)),
        (r"\bQUESOS?\b", (("QUESO",),)),
        (r"\bROTISERIA\b", (("ROTISER",),)),
        (r"\bLACTEOS?\b", (("LACTEO",),)),
        (r"\bMASCOTAS?\b", (("MASCOTA",),)),
        (r"\bJUE?GUETERIA\b|\bJUGUETES?\b", (("JUGUET",),)),
        (r"\bBEBES?\b", (("BEBE",),)),
        (r"\bELECTRO(?:DOMESTICOS?)?\b|\bTECNOLOGIA\b", (("ELECTRO",), ("TECNOLOG",))),
        (r"\bBAZAR\b", (("BAZAR",),)),
        (r"\bTEXTILES?\b|\bROPA\b", (("TEXTIL",), ("ROPA",))),
        (r"\bALMACEN\b", (("ALMACEN",),)),
    )
)
# Lo que dice que la acción es más amplia que una categoría (el rompe precios del fin de semana, un mailing de
# varias páginas, un catálogo, «toda la tienda»): sin categoría aunque nombre una.
_AMPLIA = re.compile(r"\bRPFDS\b|\bPAG(?:S|INAS?)?\b|\bMAILING\b|\bCATALOGO\b|\bTOD[OA]S?\b")


def categoria_del_evento(nombre: str | None, categorias) -> str | None:
    """La categoría del archivo de la que es la acción, como viene en el archivo, o None si no se puede saber con
    seguridad: el nombre tiene que nombrar una sola categoría del archivo («FyV 30%» → «Frutas y verduras»; «MEGA
    PROMO BEBIDAS» con «BEBIDAS» y «BEBIDAS CON ALCOHOL» en el archivo: ninguna) y no ser de algo más amplio (un
    rompe precios del fin de semana, un mailing de varias páginas). Pura."""
    t = normal(nombre)
    if not t or _AMPLIA.search(t):
        return None
    del_archivo = [(c, normal(c)) for c in dict.fromkeys(categorias or []) if c]
    elegidas: set[str] = set()
    for patron, raices in _CATEGORIAS:
        if patron.search(t):
            elegidas |= {c for c, n in del_archivo if any(all(r in n for r in opcion) for opcion in raices)}
    return next(iter(elegidas)) if len(elegidas) == 1 else None


# ---------------------------------------------------------------------------
# Las fechas
# ---------------------------------------------------------------------------

def fin_de_mes(mes: date) -> date:
    """El último día del mes (`mes`: su día 1). Pura."""
    siguiente = date(mes.year + (mes.month == 12), mes.month % 12 + 1, 1)
    return siguiente - timedelta(days=1)


def cruce(desde: date, hasta: date, mes: date) -> tuple[date, date] | None:
    """La parte de [desde, hasta] (los dos días incluidos, como en el Calendario) que cae en el mes, o None si
    no se tocan. Pura."""
    a, b = max(desde, mes), min(hasta, fin_de_mes(mes))
    return (a, b) if a <= b else None


def dias_en_el_mes(tramos, mes: date) -> set[date]:
    """Los días del mes que cubre alguno de los tramos [desde, hasta]. Pura."""
    dias: set[date] = set()
    for desde, hasta in tramos:
        c = cruce(desde, hasta, mes)
        if c:
            dias.update(c[0] + timedelta(days=k) for k in range((c[1] - c[0]).days + 1))
    return dias


# ---------------------------------------------------------------------------
# Las acciones del mes, agrupadas por tipo
# ---------------------------------------------------------------------------

def _orden_de_banda(clave: str) -> tuple[int, str]:
    for i, b in enumerate(ORDEN_DE_BANDAS):
        if clave == b or clave.startswith(b + " "):
            return i, clave
    return len(ORDEN_DE_BANDAS), clave


def agrupar(barras, mes: date, categorias=()) -> dict:
    """Las acciones del Calendario que tocan el mes, agrupadas por tipo (la banda) y, adentro, por nombre (la
    misma acción que se repite, como «FyV 30%» cada martes, va en una fila con sus días). `barras`: (banda,
    nombre, desde, hasta) de calendario_barras. Cada acción con su descuento (`descuento_del_nombre`) y su
    categoría (`categoria_del_evento`). Cuenta las acciones (cada barra del Calendario) y los días del mes que
    tuvieron alguna. Pura."""
    grupos: dict[str, dict] = {}
    todos: set[date] = set()
    acciones = 0
    for banda, nombre, desde, hasta in barras:
        if not cruce(desde, hasta, mes):
            continue
        acciones += 1
        clave = normal(banda) or "SIN TIPO"
        g = grupos.setdefault(clave, {"banda": (banda or "").strip() or "Sin tipo", "acciones": 0, "eventos": {}})
        g["acciones"] += 1
        e = g["eventos"].setdefault(normal(nombre), {"nombre": (nombre or "").strip(), "tramos": set()})
        e["tramos"].add((desde, hasta))
    salida = []
    for clave in sorted(grupos, key=_orden_de_banda):
        g = grupos[clave]
        eventos, del_grupo = [], set()
        for e in g["eventos"].values():
            tramos = sorted(e["tramos"])
            dias = dias_en_el_mes(tramos, mes)
            del_grupo |= dias
            eventos.append({
                "nombre": e["nombre"], "tramos": [[d.isoformat(), h.isoformat()] for d, h in tramos], "dias": len(dias),
                "descuento": descuento_del_nombre(e["nombre"]), "categoria": categoria_del_evento(e["nombre"], categorias),
                "_dias": dias,
            })
        eventos.sort(key=lambda x: (x["tramos"][0][0], x["nombre"]))
        todos |= del_grupo
        salida.append({"clave": clave, "banda": g["banda"], "acciones": g["acciones"], "dias": len(del_grupo),
                       "eventos": eventos})
    return {"acciones": acciones, "dias_con_accion": len(todos), "dias": fin_de_mes(mes).day, "grupos": salida}


# ---------------------------------------------------------------------------
# Lo que vendieron los VIP esos días (con la venta por día de la carga)
# ---------------------------------------------------------------------------

def _dias_y_base(venta: dict[date, float], dias_evento: set[date], fuera: set[date]) -> tuple[list[date], list[date]]:
    """Los días de la acción con dato y los días con dato para comparar (sin la acción ni los de `fuera`). Pura."""
    con_dato = set(venta)
    return sorted(dias_evento & con_dato), sorted(con_dato - dias_evento - fuera)


def dias_de_la_semana_sin_base(venta: dict[date, float], dias_evento: set[date], fuera: set[date]) -> list[int]:
    """Los días de la semana (0 = lunes) de los días de la acción con dato a los que no les queda ningún día del mismo
    día de la semana para comparar: los de una acción de todos los lunes del mes (o cuyos otros lunes son de un Mega
    evento o no tienen venta cargada). Pura."""
    en_evento, base = _dias_y_base(venta, dias_evento, fuera)
    return sorted({d.weekday() for d in en_evento} - {d.weekday() for d in base})


def estimar_venta(venta: dict[date, float], dias_evento: set[date], fuera: set[date]) -> dict | None:
    """La venta VIP de los días de una acción contra la esperada (REGLA_VENTA): para cada día, el promedio de los
    días del mes con dato, sin la acción y sin los de `fuera` (los de un Mega evento), del mismo día de la semana.
    Solo cuentan los días con dato (uno sin venta cargada no es un cero). None si la acción no tiene días con dato,
    si quedan menos de MINIMO_DIAS_BASE para comparar o si a algún día de la acción no le queda ninguno de su día de
    la semana (`dias_de_la_semana_sin_base`): contra otros días de la semana, la diferencia sería del día (un lunes
    contra un sábado) y no de la acción. Pura."""
    en_evento, base = _dias_y_base(venta, dias_evento, fuera)
    if not en_evento or len(base) < MINIMO_DIAS_BASE:
        return None
    por_dia_de_semana: dict[int, list[float]] = defaultdict(list)
    for d in base:
        por_dia_de_semana[d.weekday()].append(venta[d])
    if any(d.weekday() not in por_dia_de_semana for d in en_evento):
        return None
    esperada = sum(sum(x) / len(x) for x in (por_dia_de_semana[d.weekday()] for d in en_evento))
    real = sum(venta[d] for d in en_evento)
    n = len(en_evento)
    return {"dias": n, "dias_base": len(base), "venta_dia": round(real / n), "esperada_dia": round(esperada / n),
            "diferencia": round(real - esperada), "variacion": _variacion(real, esperada)}


def _lista(palabras: list[str], conector: str) -> str:
    return palabras[0] if len(palabras) == 1 else f"{', '.join(palabras[:-1])} {conector} {palabras[-1]}"


def motivo_sin_medir(venta: dict[date, float], dias_evento: set[date], fuera: set[date]) -> str:
    """Por qué `estimar_venta` no estimó una acción, para decirlo en la pantalla. Pura."""
    en_evento, base = _dias_y_base(venta, dias_evento, fuera)
    if not en_evento:
        return "Sin venta cargada de esos días."
    if len(base) < MINIMO_DIAS_BASE:
        return f"Quedan menos de {MINIMO_DIAS_BASE} días del mes sin esta acción para comparar."
    faltan = dias_de_la_semana_sin_base(venta, dias_evento, fuera)
    nombres = [DIAS_DE_LA_SEMANA[w] for w in faltan]
    mes = en_evento[0].replace(day=1)
    del_mes = [mes + timedelta(days=k) for k in range(fin_de_mes(mes).day)]
    if all({d for d in del_mes if d.weekday() == w} <= dias_evento for w in faltan):
        return (f"Se repite todos los {_lista(nombres, 'y')} del mes: no quedan {_lista(nombres, 'ni')} sin ella para "
                f"comparar.")
    return (f"No quedan {_lista(nombres, 'ni')} sin esta acción (ni un Mega evento) con venta cargada para comparar: "
            f"contra otros días de la semana, la diferencia sería del día y no de la acción.")


def estimar_categoria(total: dict[date, float], categoria: dict[date, float], dias_evento: set[date],
                      fuera: set[date]) -> dict | None:
    """La venta VIP de la categoría los días de la acción contra la que tendría con su peso de los otros días
    (REGLA_CATEGORIA): esperada(d) = venta VIP del día × (lo que pesó la categoría en la venta VIP de los días del
    mes con dato, sin la acción y sin otra acción de la categoría, `fuera`). Así no confunde un martes con un sábado:
    compara el peso. None si no hay con qué. Pura."""
    con_dato = {d for d, v in total.items() if v > 0}
    en_evento = sorted(dias_evento & con_dato)
    base = sorted(con_dato - dias_evento - fuera)
    if not en_evento or len(base) < MINIMO_DIAS_BASE:
        return None
    total_base = sum(total[d] for d in base)
    peso_base = sum(categoria.get(d, 0) for d in base) / total_base
    if peso_base <= 0:
        return None
    total_evento = sum(total[d] for d in en_evento)
    esperada = total_evento * peso_base
    real = sum(categoria.get(d, 0) for d in en_evento)
    n = len(en_evento)
    return {"dias": n, "dias_base": len(base), "venta_dia": round(real / n), "esperada_dia": round(esperada / n),
            "diferencia": round(real - esperada), "variacion": _variacion(real, esperada),
            "peso": round(100 * real / total_evento, 1), "peso_base": round(100 * peso_base, 1)}


def medir(agrupado: dict, venta: dict[date, float], por_categoria: dict[str, dict[date, float]]) -> None:
    """Le pone a cada acción de `agrupado` (ver `agrupar`) su estimación: con categoría, la de la categoría
    (`estimar_categoria`) si hay venta por día de esa categoría; si no, la de la venta VIP (`estimar_venta`).
    `medicion` None y `sin_medir` con el motivo si no se puede. Cambia `agrupado`. Pura."""
    mega = set().union(*(e["_dias"] for g in agrupado["grupos"] if g["clave"] == BANDA_MEGA for e in g["eventos"]))
    de_la_categoria: dict[str, set[date]] = defaultdict(set)
    for g in agrupado["grupos"]:
        for e in g["eventos"]:
            if e["categoria"]:
                de_la_categoria[e["categoria"]] |= e["_dias"]
    for g in agrupado["grupos"]:
        for e in g["eventos"]:
            e["medicion"], e["sin_medir"] = None, None
            if not venta:
                continue
            cat = e["categoria"]
            if cat and por_categoria.get(cat):
                m = estimar_categoria(venta, por_categoria[cat], e["_dias"], de_la_categoria[cat])
                if m:
                    e["medicion"] = {"de": "categoria", **m}
                    continue
            m = estimar_venta(venta, e["_dias"], mega)
            if m:
                e["medicion"] = {"de": "venta", **m}
            else:
                e["sin_medir"] = motivo_sin_medir(venta, e["_dias"], mega)


def sin_internos(agrupado: dict) -> dict:
    """Lo agrupado sin lo que se usa solo para medir (los días de cada acción como fechas)."""
    for g in agrupado["grupos"]:
        for e in g["eventos"]:
            e.pop("_dias", None)
    return agrupado


def eventos_del_informe(*, barras, mes: date, anterior: date, categorias, venta: dict[date, float],
                        por_categoria: dict[str, dict[date, float]], venta_del_mes: int) -> dict:
    """El bloque «Eventos comerciales» del informe de `mes`: las acciones del mes agrupadas y medidas, lo mismo
    contado del mismo mes del año anterior (cuántas y cuántos días) y, si falta la venta por día, qué falta.
    `barras`: (banda, nombre, desde, hasta) de las acciones que tocan uno de los dos meses. `venta`: la venta VIP
    de cada día del mes (de vip_dia); `por_categoria`: categoría → día → venta (de vip_dia_categoria);
    `venta_del_mes`: la venta VIP del mes (para ver cuánto cubren los días). Pura."""
    ahora = agrupar(barras, mes, list(por_categoria) or categorias)
    antes = agrupar(barras, anterior)
    medir(ahora, venta, por_categoria)
    por_banda_antes = {g["clave"]: g for g in antes["grupos"]}
    for g in ahora["grupos"]:
        previo = por_banda_antes.pop(g["clave"], None)
        g["acciones_antes"], g["dias_antes"] = (previo["acciones"], previo["dias"]) if previo else (0, 0)
    # Los tipos que hubo el año anterior y este mes no: con cero, al final.
    for clave, previo in por_banda_antes.items():
        ahora["grupos"].append({"clave": clave, "banda": previo["banda"], "acciones": 0, "dias": 0, "eventos": [],
                                "acciones_antes": previo["acciones"], "dias_antes": previo["dias"]})
    sin_internos(ahora)
    total_dias = sum(venta.values())
    hay_dias = bool(venta)
    return {
        "mes": mes.strftime("%Y-%m"), **{k: ahora[k] for k in ("acciones", "dias_con_accion", "dias")},
        "anterior": {"mes": anterior.strftime("%Y-%m"), "acciones": antes["acciones"],
                     "dias_con_accion": antes["dias_con_accion"], "dias": antes["dias"]},
        "grupos": ahora["grupos"],
        "venta_por_dia": {"dias": len(venta), "venta": round(total_dias),
                          "cubre": round(100 * total_dias / venta_del_mes, 1) if venta_del_mes > 0 else None,
                          "con_categoria": bool(por_categoria)} if hay_dias else None,
        "regla": REGLA_VENTA, "regla_categoria": REGLA_CATEGORIA,
        "falta": None if hay_dias else (
            f"Para medir si cada evento valió la pena falta la venta por día de {nombre_mes(mes)}: la carga la guarda "
            f"desde el 21/12/2026, si el archivo trae la fecha de cada compra con el día. Hay que volver a cargar el "
            f"archivo de {nombre_mes(mes)}."),
    }
