"""El veredicto del scrapeo de los lunes: qué pasó con cada cadena, con números.

Ivan (02/12/2026): «que pueda ser el equipo técnico de apoyo de Valentina por si
el scrapeo falla, para que ellos puedan reparar, programar la solución y
probarla». Para eso alguien tiene que decir, sin opinar, qué cadena salió
completa y cuál no. Lo dice este script, con los números de la corrida: lo usan
Valentina los lunes (y deja los pedidos técnicos) y el soporte del scrapeo para
probar un arreglo (skill soporte-scrapeo).

Solo biblioteca estándar: corre con el python3 de la nube, sin venv.

    python3 backend/scripts/veredicto_scrapeo.py --dir DIR [--cadenas Ta-Ta ElDorado]
            [--json SALIDA.json] [--comparar PEDIDO.md] [--pedidos CARPETA]
            [--fecha AAAA-MM-DD] [--sin-calidad]

Lee de DIR lo que deja precios_de_la_semana.sh: cadenas.tsv, resumen.json,
corrida.log (partido por los «=== <cadena>» de cada tramo), pip.log y lo de la
entrega (liviano.log, por_sucursal.log, excel/indice.json, excel/links.json,
subir.log).

El resultado de cada cadena (vale el primero que aplica):
  LIMITADA          corrió con LIMITE_PAGINAS: no se juzga.
  NO CORRIÓ         no está en cadenas.tsv (la corrida se cortó antes).
  YA CONOCIDO       no salió completa por algo que ya sabemos (CONOCIDOS).
  NO ES DEL CÓDIGO  la red del entorno no deja pasar un dominio, o el sitio está caído.
  HAY QUE ARREGLAR  todo lo demás que no salió completo, con sus motivos.
  COMPLETA          al menos el 99 % de lo que el sitio dice que publica, en la
                    cadena y en cada sucursal, sin pedidos que quedaran fallando,
                    con filas y sin cortes de calidad.
Si todas las que corrieron fallan igual, o no se pudieron instalar las
dependencias, el resultado es uno solo (PREPARACIÓN) y un solo pedido («todas»).

Código de salida: 0 todas COMPLETAS · 1 alguna HAY QUE ARREGLAR · 2 ninguna para
arreglar pero alguna YA CONOCIDO, NO ES DEL CÓDIGO o NO CORRIÓ · 3 no se puede
juzgar (falta cadenas.tsv, o todo es LIMITADA).

La decisión es la del script: si clasifica mal, se arregla el script, con su
prueba (tests/test_veredicto_scrapeo.py). Nunca escribe precios, productos ni
direcciones: solo conteos, nombres de sucursales y de categorías, y líneas del log.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# ── Las constantes, en un solo lugar (las importan scrapeo_total, scrapeo_excel
#    y scrapeo_liviano) ────────────────────────────────────────────────────

# Lo visto contra lo que el sitio dice que publica, en la cadena y en cada sucursal.
UMBRAL = 0.99
# Lo que tiene precio contra lo visto. En las corridas del 02/12/2026 rondaba el
# 99 % (Ta-Ta en Tacuarembó, 8.505 de 8.603; FarmaShop, 18.099 de 18.140): el 80 %
# solo salta con una rotura de verdad («¿cambió el campo del precio?»).
MINIMO_CON_PRECIO = 0.80
# Una sucursal con menos que el lunes, por más de esto, en la prueba de un arreglo.
TOLERANCIA_CONTRA_EL_LUNES = 0.01
# Las cadenas de los lunes: la misma lista que precios_de_la_semana.sh (TODAS) y
# que el liviano (lo controla tests/test_precios_de_la_semana_sh.py).
CADENAS = ["GDU", "Ta-Ta", "ElDorado", "LOi", "FarmaShop", "Pigalle", "BlackDog", "Electrohogar", "CoverCompany"]
# Un pedido sin cerrar de una cadena vale por estas semanas: si la cadena vuelve a
# fallar, se le suma la fecha en vez de abrir otro.
SEMANAS_DE_UN_PEDIDO = 4

# Lo que ya sabemos que desde la nube no se puede. Sumar uno es un cambio de
# código, con su prueba.
CONOCIDOS = [
    {"cadena": "FarmaShop", "dominio": "tienda.farmashop.com.uy", "tipo": "403",
     "texto": "403 desde la nube (bloqueo por país)",
     "nota": "bloquea la nube por país; desde una PC en Uruguay anda (01/12/2026)"},
    {"cadena": "BlackDog", "dominio": "www.bde.com.uy", "tipo": "no resuelve",
     "texto": "su dominio no existe (caído para todo el mundo)",
     "nota": "el dominio está caído para todo el mundo desde el 01/12/2026"},
]

# Los dominios de cada cadena. Los secundarios no son el sitio: si solo esos
# están bloqueados, explican solo algunos motivos (el BROU, la cotización del dólar
# de GDU; la lista de sucursales en vivo, las sucursales desconocidas).
DOMINIOS = {
    "GDU": ["oauth.disco.com.uy", "gdu-products.azurewebsites.net", "gdu-productsprices.azurewebsites.net",
            "gdu-branchoffices.azurewebsites.net", "www.brou.com.uy"],
    "Ta-Ta": ["www.tata.com.uy"],
    "ElDorado": ["www.eldorado.com.uy"],
    "LOi": ["90i0mrelm2-dsn.algolia.net", "loi.com.uy"],
    "FarmaShop": ["tienda.farmashop.com.uy"],
    "Botiga": ["botiga.farmashop.com.uy"],
    "Pigalle": ["www.pigalle.com.uy"],
    "BlackDog": ["www.bde.com.uy"],
    "Electrohogar": ["electrohogar.uy"],
    "CoverCompany": ["covercompany.com.uy"],
}
SECUNDARIOS = {
    "www.brou.com.uy": {"cotizacion"},
    "gdu-branchoffices.azurewebsites.net": {"desconocidas"},
    "loi.com.uy": set(),  # la key de Algolia: si Algolia contesta, no explica nada
}
# Las que no dicen cuántos productos tienen: completas si la lista terminó sola.
SIN_REFERENCIA = {"CoverCompany"}
NOMBRES = {"ElDorado": "El Dorado", "todas": "Todas las cadenas"}

COMPLETA = "COMPLETA"
YA_CONOCIDO = "YA CONOCIDO"
NO_ES_DEL_CODIGO = "NO ES DEL CÓDIGO"
HAY_QUE_ARREGLAR = "HAY QUE ARREGLAR"
NO_CORRIO = "NO CORRIÓ"
LIMITADA = "LIMITADA"

# Montevideo es UTC-3 todo el año (no tiene horario de verano desde 2015).
MONTEVIDEO = timezone(timedelta(hours=-3))

# ── Lo que se busca en el log ────────────────────────────────────────────

_CABECERA = re.compile(r"^=== (\S+) (\d\d:\d\d:\d\d) \(tope ([^)]+)\)\s*$")
_RED = re.compile(r"no rule or network setting allows this host|Tunnel connection failed: 403", re.I)
_RED_PIP = re.compile(r"no rule or network setting allows this host|Tunnel connection failed|Cannot connect to proxy|"
                      r"ProxyError|Failed to establish a new connection|NameResolutionError|"
                      r"Temporary failure in name resolution|Network is unreachable", re.I)
_NO_RESUELVE = re.compile(r"NameResolutionError|Failed to resolve|Name or service not known|getaddrinfo|"
                          r"nodename nor servname|Temporary failure in name resolution|"
                          r"No address associated with hostname", re.I)
_RECHAZADA = re.compile(r"Connection refused|ConnectionRefusedError|\[Errno 111\]|WinError 10061|actively refused", re.I)
_TUNEL_5XX = re.compile(r"Tunnel connection failed: 5\d\d", re.I)
_HTTP = re.compile(r"\b([1-5]\d\d) (?:Client|Server) Error|\bHTTP ([1-5]\d\d)\b")
_HOST = re.compile(r"host='([^']+)'")
_RESUELVE = re.compile(r"Failed to resolve '([^']+)'")
_URL = re.compile(r"https?://([A-Za-z0-9.-]+)")
_IMPORTANTE = re.compile(r"\b(WARNING|ERROR|CRITICAL)\b|^!!!")
_FECHA_HORA = re.compile(r"^\d{4}-\d\d-\d\d (\d\d:\d\d:\d\d),\d+ ")
_MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


# ── Números ──────────────────────────────────────────────────────────────

def miles(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def porcentaje(parte, total) -> str:
    """«99,9 %»: con un decimal y para abajo (un 99,96 no se muestra como 100)."""
    if not total:
        return "—"
    p = parte / total * 100
    if p >= 100:
        return "100 %"
    if p <= 0:
        return "0 %"
    return f"{math.floor(p * 10) / 10:.1f}".replace(".", ",") + " %"


def _proporcion(parte, total) -> float | None:
    return None if not total else parte / total


def _sin_tildes(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")


def _n_sucursales(n: int) -> str:
    return f"{n} sucursal" if n == 1 else f"{n} sucursales"


def _sobran(lista: list[str], cuantos: int = 3) -> str:
    """«a, b, c… (y 9 más)»."""
    texto = ", ".join(lista[:cuantos])
    return texto + (f"… (y {len(lista) - cuantos} más)" if len(lista) > cuantos else "")


# ── Leer la corrida ──────────────────────────────────────────────────────

def _leer_lineas(ruta: Path) -> list[str]:
    if not ruta.exists():
        return []
    return ruta.read_text(encoding="utf-8", errors="replace").splitlines()


def _leer_json(ruta: Path):
    if not ruta.exists():
        return None
    try:
        return json.loads(ruta.read_text(encoding="utf-8", errors="replace"))
    except ValueError:
        return None


def leer_tsv(ruta: Path) -> dict | None:
    """cadenas.tsv: {cadena: {"rc", "inicio", "fin"}}; None si no existe."""
    if not ruta.exists():
        return None
    filas: dict = {}
    for linea in _leer_lineas(ruta):
        partes = linea.split("\t")
        if len(partes) < 2 or not partes[0].strip():
            continue

        def entero(i):
            try:
                return int(partes[i])
            except (IndexError, ValueError):
                return None

        filas[partes[0].strip()] = {"rc": entero(1), "inicio": entero(2), "fin": entero(3)}
    return filas


def partir_log(lineas: list[str]) -> tuple[dict, dict, list[str], list[str]]:
    """El corrida.log en tramos: {cadena: líneas}, {cadena: tope}, lo de antes de
    la primera cadena (la instalación) y lo de después de la última (la entrega)."""
    tramos: dict[str, list[str]] = {}
    topes: dict[str, str] = {}
    antes: list[str] = []
    despues: list[str] = []
    actual: list[str] | None = None
    vista_una = False
    for linea in lineas:
        m = _CABECERA.match(linea)
        if m:
            actual = tramos[m.group(1)] = []
            topes[m.group(1)] = m.group(3)
            vista_una = True
            continue
        if linea.startswith("=== ") or actual is None:
            actual = None
            (despues if vista_una else antes).append(linea)
            continue
        actual.append(linea)
    return tramos, topes, antes, despues


class Corrida:
    """Lo que dejó precios_de_la_semana.sh en una carpeta."""

    def __init__(self, carpeta: Path):
        self.carpeta = carpeta
        self.tsv = leer_tsv(carpeta / "cadenas.tsv")
        resumen = _leer_json(carpeta / "resumen.json")
        self.resumen: dict = resumen if isinstance(resumen, dict) else {}
        self.tramos, self.topes, self.antes, self.despues = partir_log(_leer_lineas(carpeta / "corrida.log"))
        self.pip = _leer_lineas(carpeta / "pip.log")
        self.limitada = any(x.startswith("=== Con LIMITE_PAGINAS=") for x in self.antes)


# ── El log ───────────────────────────────────────────────────────────────

def _dominio_de(lineas: list[str], i: int) -> str | None:
    """El dominio de una línea: host='…', «Failed to resolve '…'» o la URL; si no
    está, el de las 3 de arriba."""
    for j in range(i, max(-1, i - 4), -1):
        m = _HOST.search(lineas[j]) or _RESUELVE.search(lineas[j]) or _URL.search(lineas[j])
        if m:
            return m.group(1).lower()
    return None


def dominios_en(lineas: list[str], patron: re.Pattern) -> list[str]:
    encontrados: list[str] = []
    for i, linea in enumerate(lineas):
        if patron.search(linea):
            d = _dominio_de(lineas, i) or "?"
            if d not in encontrados:
                encontrados.append(d)
    return encontrados


def lineas_del_log(tramo: list[str], cuantas: int = 30) -> list[str]:
    """Hasta 30 líneas del tramo: los WARNING, ERROR y !!!, sin repetidas, de hasta
    300 caracteres. Si son más, las 10 primeras (la causa) y las 20 últimas (cómo
    terminó). Sin direcciones de mail."""
    vistas: set[str] = set()
    salida: list[str] = []
    for linea in tramo:
        if not _IMPORTANTE.search(linea):
            continue
        texto = _MAIL.sub("<dirección>", _FECHA_HORA.sub(r"\1 ", linea.strip()))[:300]
        clave = _FECHA_HORA.sub("", linea.strip())[:300]
        if clave in vistas:
            continue
        vistas.add(clave)
        salida.append(texto)
    if len(salida) > cuantas:
        salida = salida[:10] + [f"… ({len(salida) - cuantas} líneas más)"] + salida[-(cuantas - 10):]
    return salida


def _ultima_de_error(lineas: list[str]) -> str | None:
    for linea in reversed(lineas):
        if linea.startswith("!!!"):
            continue
        if re.search(r"\bERROR\b|Error\b|Exception|No module named|Traceback", linea):
            return linea.strip()
    return None


def _normalizar(texto: str) -> str:
    """Lo que tiene un error sin lo propio de cada cadena: para ver si todas
    fallaron igual."""
    t = re.sub(r"^\d{4}-\d\d-\d\d \S+ (ERROR|WARNING|INFO) ", "", texto)
    t = re.sub(r"https?://\S+", "<url>", t)
    t = re.sub(r"host='[^']*'", "host=<h>", t)
    t = re.sub(r"'[^']*'", "<x>", t)
    t = re.sub(r"0x[0-9a-fA-F]+", "<hex>", t)
    t = re.sub(r"\d+", "<n>", t)
    for c in sorted(set(CADENAS) | {"Botiga"}, key=len, reverse=True):
        t = t.replace(c, "<cadena>")
    return t.strip()


# ── La calidad (del JSONL de la cadena) ──────────────────────────────────

def calcular_calidad(ruta: Path) -> dict | None:
    """Conteos, nunca precios ni nombres. GDU (~5 millones de filas) tarda alrededor
    de un minuto y medio."""
    if not ruta.exists():
        return None
    filas = invalidos = repetidos = lista_menor = rotas = 0
    monedas: Counter = Counter()
    por_sucursal: Counter = Counter()
    por_cadena: dict[str, Counter] = defaultdict(Counter)
    vistos: set[int] = set()  # hash de (sucursal, SKU): GDU son ~5 millones
    with ruta.open(encoding="utf-8", errors="replace") as f:
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue
            try:
                reg = json.loads(linea)
            except ValueError:
                rotas += 1
                continue
            filas += 1
            precio = reg.get("precio")
            valido = (isinstance(precio, (int, float)) and not isinstance(precio, bool)
                      and math.isfinite(precio) and precio > 0)
            if not valido:
                invalidos += 1
            moneda = reg.get("moneda") or "(vacía)"
            monedas[moneda] += 1
            sucursal = reg.get("sucursal") or ""
            por_sucursal[sucursal] += 1
            por_cadena[reg.get("cadena") or ""][moneda] += 1
            clave = hash((sucursal, str(reg.get("sku"))))
            if clave in vistos:
                repetidos += 1
            else:
                vistos.add(clave)
            lista = reg.get("precio_lista")
            if valido and isinstance(lista, (int, float)) and not isinstance(lista, bool) and lista <= precio:
                lista_menor += 1
    cortes = []
    if invalidos:
        cortes.append(f"{miles(invalidos)} filas con precio inválido (vacío, cero, negativo o que no es un número)")
    raras = {m: n for m, n in monedas.items() if m not in ("UYU", "USD")}
    if raras:
        cortes.append("monedas que no son UYU ni USD: " + ", ".join(f"{m} ({miles(n)})" for m, n in raras.items()))
    if repetidos:
        cortes.append(f"{miles(repetidos)} filas repetidas (misma sucursal y SKU)")
    if rotas:
        cortes.append(f"{miles(rotas)} líneas del JSONL que no se pueden leer")
    avisos = []
    if lista_menor:
        avisos.append(f"{miles(lista_menor)} filas con el precio sin descuento menor o igual al precio")
    calidad = {"filas": filas, "precio_invalido": invalidos, "monedas": dict(monedas), "repetidos": repetidos,
               "lista_menor": lista_menor, "lineas_rotas": rotas, "filas_por_sucursal": dict(por_sucursal),
               "cortes": cortes, "avisos": avisos}
    if len(por_cadena) > 1:  # GDU: Disco, Devoto y Géant (cuántas filas en dólares tiene cada una)
        calidad["monedas_por_cadena"] = {c: dict(m) for c, m in por_cadena.items()}
    return calidad


# ── Los motivos ──────────────────────────────────────────────────────────

def _motivo(tipo: str, texto: str, detalle: list[str] | None = None) -> dict:
    return {"tipo": tipo, "texto": texto, "detalle": detalle if detalle is not None else [texto]}


def motivos_de_cobertura(cadena: str, entrada: dict) -> list[dict]:
    """Lo que dice resumen.json de la cobertura: lo visto contra lo que el sitio dice
    que publica (cadena y sucursales), las sucursales que faltan, lo que no se pudo
    medir, los pedidos que quedaron fallando y, sin referencia, cómo terminó la lista.
    La usa también la hoja Cobertura del Excel: los dos dicen lo mismo."""
    motivos: list[dict] = []
    cob = entrada.get("cobertura") or {}
    unidad = cob.get("unidad") or "productos"
    publica, vistos = cob.get("publica"), cob.get("vistos") or 0
    sucursales: dict = entrada.get("sucursales") or {}
    con_referencia = cadena not in SIN_REFERENCIA
    medidas = {n: s for n, s in sucursales.items() if s.get("vistos") is not None}

    if con_referencia and publica is None and not medidas:
        motivos.append(_motivo("sin_medir", "no se pudo medir lo que publica"))
    elif con_referencia and publica and _proporcion(vistos, publica) < UMBRAL and not medidas:
        motivos.append(_motivo("cobertura", f"{miles(vistos)} de {miles(publica)} {unidad} ({porcentaje(vistos, publica)})"))

    bajas, sin_medir, en_cero = [], [], []
    for nombre, s in medidas.items():
        p, v = s.get("publica"), s.get("vistos") or 0
        if p is None:
            sin_medir.append(nombre)
        elif p == 0:
            en_cero.append(nombre)
        elif v < p * UMBRAL:
            bajas.append((v / p, nombre, v, p))
    bajas.sort()
    if bajas:
        detalle = [f"{n}: {miles(v)} de {miles(p)} ({porcentaje(v, p)})" for _, n, v, p in bajas]
        if len(bajas) <= 2:
            texto = "; ".join(f"{n} {miles(v)} de {miles(p)} ({porcentaje(v, p)})" for _, n, v, p in bajas)
        else:
            _, n, v, p = bajas[0]
            texto = (f"{_n_sucursales(len(bajas))} debajo del {UMBRAL * 100:g} % (la más baja, {n}, "
                     f"{miles(v)} de {miles(p)}, {porcentaje(v, p)})")
        motivos.append(_motivo("cobertura", texto, detalle))
    if sin_medir:
        motivos.append(_motivo("sin_medir", f"no se pudo medir lo que publica{'n' if len(sin_medir) > 1 else ''} "
                                            f"{_sobran(sin_medir)}",
                               [f"{n}: no se pudo medir lo que publica" for n in sin_medir]))
    if en_cero:
        motivos.append(_motivo("sucursal_cero", f"el sitio dice que no publica nada en {_sobran(en_cero)}",
                               [f"{n}: el sitio dice que publica 0" for n in en_cero]))
    faltan = [n for n in cob.get("sucursales_esperadas") or [] if n not in sucursales]
    if faltan:
        motivos.append(_motivo("falta_sucursal", f"falta{'n' if len(faltan) > 1 else ''} {_sobran(faltan)}",
                               [f"{n}: no está en el resumen" for n in faltan]))

    total_fallidos = entrada.get("fallidos_total") or 0
    if total_fallidos:
        lista = entrada.get("fallidos") or []
        texto = ("1 pedido no salió ni reintentando" if total_fallidos == 1 else
                 f"{miles(total_fallidos)} pedidos no salieron ni reintentando")
        detalle = f"No salieron: {_sobran(lista, 10)}"
        if total_fallidos > len(lista):
            detalle += f" (en total, {miles(total_fallidos)})"
        motivos.append(_motivo("fallidos", texto, [detalle]))
    if not con_referencia and entrada.get("fin") != "natural":
        motivos.append(_motivo("fin", f"la lista no terminó sola (fin: {entrada.get('fin') or 'no se sabe'})"))
    return motivos


def cobertura_completa(cadena: str, entrada: dict) -> bool:
    """¿La cobertura de esta entrada de resumen.json está completa? (para el Excel)."""
    return bool(entrada.get("cobertura")) and not motivos_de_cobertura(cadena, entrada)


def motivos_de_precio(entrada: dict) -> list[dict]:
    motivos = []
    cob = entrada.get("cobertura") or {}
    if cob.get("vistos") and (cob.get("con_precio") or 0) < cob["vistos"] * MINIMO_CON_PRECIO:
        motivos.append(_motivo("sin_precio", f"casi todo vino sin precio: {miles(cob.get('con_precio') or 0)} de "
                                             f"{miles(cob['vistos'])} ({porcentaje(cob.get('con_precio') or 0, cob['vistos'])}): "
                                             "¿cambió el campo?"))
    bajas = [(n, s) for n, s in (entrada.get("sucursales") or {}).items()
             if s.get("vistos") and s.get("con_precio") is not None and s["con_precio"] < s["vistos"] * MINIMO_CON_PRECIO]
    if bajas:
        motivos.append(_motivo("sin_precio", f"casi todo sin precio en {_sobran([n for n, _ in bajas])}",
                               [f"{n}: {miles(s['con_precio'])} con precio de {miles(s['vistos'])} vistos" for n, s in bajas]))
    return motivos


def motivos_de_gdu(entrada: dict) -> list[dict]:
    motivos = []
    extra = entrada.get("extra") or {}
    desconocidas = extra.get("sucursales_desconocidas") or {}
    if desconocidas:
        motivos.append(_motivo("desconocidas", "hay precios de listas que no son ninguna sucursal conocida: "
                               + _sobran([f"{pl} ({miles(n)} productos)" for pl, n in desconocidas.items()])))
    fuente = extra.get("cotizacion")
    if fuente and fuente not in ("BROU", "cache"):
        valor = extra.get("cotizacion_valor")
        motivos.append(_motivo("cotizacion", f"los productos en dólares van con la cotización «{fuente}»"
                                             + (f" ({str(valor).replace('.', ',')})" if valor is not None else "")
                                             + ", no con la del BROU de hoy"))
    return motivos


def motivos_contra_el_lunes(cadena: str, entrada: dict, lunes: dict) -> list[dict]:
    """La prueba de un arreglo no puede traer menos que el lunes (por más de 1 %)."""
    campo = "filas" if cadena == "GDU" else "vistos"
    detalle = []
    hoy_suc = entrada.get("sucursales") or {}
    for nombre, antes in (lunes.get("sucursales") or {}).items():
        a = antes.get(campo)
        if not a:
            continue
        h = (hoy_suc.get(nombre) or {}).get(campo)
        if h is None:
            detalle.append(f"{nombre}: no está hoy (el lunes, {miles(a)})")
        elif h < a * (1 - TOLERANCIA_CONTRA_EL_LUNES):
            detalle.append(f"{nombre}: {miles(h)} contra {miles(a)} el lunes")
    if not lunes.get("sucursales"):
        a, h = lunes.get("vistos"), (entrada.get("cobertura") or {}).get("vistos")
        if a and (h is None or h < a * (1 - TOLERANCIA_CONTRA_EL_LUNES)):
            detalle.append(f"{miles(h or 0)} vistos contra {miles(a)} el lunes")
    if not detalle:
        return []
    texto = (detalle[0] if len(detalle) == 1 else
             f"{len(detalle)} sucursales con menos que el lunes ({detalle[0]})")
    return [_motivo("contra_el_lunes", texto, detalle)]


def motivos_de_calidad(calidad: dict | None) -> list[dict]:
    return [_motivo("calidad", c) for c in (calidad or {}).get("cortes") or []]


def buscar_conocido(cadena: str, tramo: list[str]) -> dict | None:
    for k in CONOCIDOS:
        if k["cadena"] != cadena:
            continue
        for linea in tramo:
            if k["dominio"] not in linea.lower():
                continue
            if k["tipo"] == "403" and re.search(r"\b403\b", linea) and not _RED.search(linea):
                return k
            if k["tipo"] == "no resuelve" and (_NO_RESUELVE.search(linea) or _TUNEL_5XX.search(linea)):
                return k
    return None


def _principales(cadena: str) -> list[str]:
    return [d for d in DOMINIOS.get(cadena, []) if d not in SECUNDARIOS]


def causa_externa(cadena: str, tramo: list[str], motivos: list[dict], filas: int) -> dict | None:
    """¿Lo explica algo de afuera? La red del entorno que no deja pasar un dominio, o
    el sitio caído (su dominio no resuelve, rechaza la conexión, o solo da 5xx), sin
    filas. Un 403 suelto no: puede ser un bloqueo o que cambió algo (LOi contesta 403
    cuando rota su key), y eso lo decide el diagnóstico."""
    bloqueados = dominios_en(tramo, _RED)
    if bloqueados:
        if any(d not in SECUNDARIOS for d in bloqueados):
            return {"tipo": "red", "dominios": bloqueados}
        explicados = set().union(*(SECUNDARIOS[d] for d in bloqueados))
        if all(m["tipo"] in explicados for m in motivos):
            return {"tipo": "red", "dominios": bloqueados}
    if filas:
        return None
    principales = _principales(cadena) or ["su sitio"]
    for patron, como in ((_NO_RESUELVE, "no resuelve"), (_RECHAZADA, "rechaza la conexión"),
                         (_TUNEL_5XX, "no se puede llegar")):
        hosts = [h for h in dominios_en(tramo, patron) if h in principales or h == "?"]
        if hosts:
            return {"tipo": "caído", "dominios": [h if h != "?" else principales[0] for h in hosts], "como": como}
    codigos = [int(a or b) for linea in tramo for a, b in _HTTP.findall(linea)]
    errores = [c for c in codigos if c >= 400]
    if errores and all(500 <= c < 600 for c in errores):
        return {"tipo": "caído", "dominios": principales[:1], "como": "solo contesta errores 5xx"}
    return None


def _texto_externo(externo: dict) -> str:
    dominios = ", ".join(externo["dominios"])
    if externo["tipo"] == "red":
        plural = len(externo["dominios"]) > 1
        return (f"la red del entorno no deja pasar {dominios} "
                f"(hay que agregarlo{'s' if plural else ''} en Allowed domains)")
    return f"el sitio está caído: {dominios} {externo['como']}"


# ── Juzgar una cadena ────────────────────────────────────────────────────

def _tope_legible(tope: str | None) -> str | None:
    if not tope:
        return None
    m = re.fullmatch(r"(\d+)([smhd]?)", tope.strip())
    if not m:
        return tope
    return f"{m.group(1)} {({'s': 's', 'm': 'min', 'h': 'h', 'd': 'días', '': 's'})[m.group(2)]}"


def reproducir(cadena: str, pedido: str = "<pedido.md>") -> str:
    if cadena == "todas":
        return ("# No se pudo preparar, o todas fallaron igual: el script arma su propio Python\n"
                "mkdir -p /tmp/soporte/repro && CADENAS=\"Ta-Ta\" SOLO_BAJAR=1 nohup bash "
                "backend/scripts/precios_de_la_semana.sh /tmp/soporte/repro > /tmp/soporte/repro/corrida.log 2>&1 &\n"
                "python3 backend/scripts/veredicto_scrapeo.py --dir /tmp/soporte/repro --cadenas Ta-Ta\n"
                "# Y las demás con LIMITE_PAGINAS=1, que terminen sin error (el veredicto dice LIMITADA)\n"
                "mkdir -p /tmp/soporte/repro-todas && LIMITE_PAGINAS=1 SOLO_BAJAR=1 nohup bash "
                "backend/scripts/precios_de_la_semana.sh /tmp/soporte/repro-todas > /tmp/soporte/repro-todas/corrida.log 2>&1 &")
    nota = ("# FarmaShop no le contesta a la nube (403 por país): el código de Magento se prueba con Pigalle\n"
            if cadena == "FarmaShop" else "")
    return (f"{nota}mkdir -p /tmp/soporte/repro && CADENAS=\"{cadena}\" SOLO_BAJAR=1 PYTHON=/tmp/venv/bin/python "
            "nohup bash backend/scripts/precios_de_la_semana.sh /tmp/soporte/repro > /tmp/soporte/repro/corrida.log 2>&1 &\n"
            f"python3 backend/scripts/veredicto_scrapeo.py --dir /tmp/soporte/repro --cadenas {cadena} --comparar {pedido}")


def _sucursales_con_porcentaje(entrada: dict) -> dict:
    salida = {}
    for nombre, s in (entrada.get("sucursales") or {}).items():
        s = dict(s)
        if s.get("publica") and s.get("vistos") is not None:
            s["porcentaje"] = round(s["vistos"] / s["publica"] * 100, 2)
        salida[nombre] = s
    return salida


def _linea_completa(cadena: str, entrada: dict) -> str:
    cob = entrada.get("cobertura") or {}
    unidad = cob.get("unidad") or "productos"
    publica, vistos = cob.get("publica"), cob.get("vistos") or 0
    medidas = {n: s for n, s in (entrada.get("sucursales") or {}).items() if s.get("publica")}
    if cadena == "GDU":
        extra = entrada.get("extra") or {}
        total = len(entrada.get("sucursales") or {})
        sin = len(extra.get("sucursales_sin_filas") or [])
        texto = f"{miles(vistos)} de {miles(publica or 0)} {unidad} ({porcentaje(vistos, publica)}); {_n_sucursales(total)}"
        texto += f", {sin} sin filas" if sin else ""
        return texto + (f"; dólares con la cotización {extra['cotizacion']}" if extra.get("cotizacion") else "")
    if medidas:
        nombre, s = min(medidas.items(), key=lambda kv: (kv[1].get("vistos") or 0) / kv[1]["publica"])
        return (f"{_n_sucursales(len(entrada.get('sucursales') or {}))}; la más baja, {nombre}, "
                f"{porcentaje(s.get('vistos') or 0, s['publica'])} ({miles(s.get('vistos') or 0)} de {miles(s['publica'])})")
    if publica:
        return f"{miles(vistos)} de {miles(publica)} {unidad} ({porcentaje(vistos, publica)})"
    return f"{miles(vistos)} {unidad}, {miles(cob.get('con_precio') or 0)} con precio; la lista terminó sola"


def juzgar(cadena: str, corrida: Corrida, lunes: dict | None = None, con_calidad: bool = True) -> dict:
    entrada = corrida.resumen.get(cadena) if isinstance(corrida.resumen.get(cadena), dict) else None
    fila = (corrida.tsv or {}).get(cadena)
    tramo = corrida.tramos.get(cadena, [])
    segundos = (entrada or {}).get("segundos")
    if segundos is None and fila and fila.get("fin") is not None and fila.get("inicio") is not None:
        segundos = fila["fin"] - fila["inicio"]
    r: dict = {
        "cadena": cadena, "resultado": None, "linea": "", "motivos": [], "externo": None, "conocido": None,
        "rc": (fila or {}).get("rc"), "tope": corrida.topes.get(cadena), "segundos": segundos,
        "estado": (entrada or {}).get("estado"), "error": (entrada or {}).get("error"),
        "filas": (entrada or {}).get("filas"), "cobertura": (entrada or {}).get("cobertura"),
        "sucursales": _sucursales_con_porcentaje(entrada or {}),
        "fallidos": (entrada or {}).get("fallidos") or [], "fallidos_total": (entrada or {}).get("fallidos_total") or 0,
        "fin": (entrada or {}).get("fin"), "extra": (entrada or {}).get("extra") or {},
        "calidad": None, "log": lineas_del_log(tramo), "reproducir": reproducir(cadena),
    }
    if (entrada or {}).get("limitada") or (corrida.limitada and fila is not None):
        r["resultado"] = LIMITADA
        r["linea"] = f"corrió con LIMITE_PAGINAS: no se juzga ({miles(r['filas'] or 0)} filas)"
        return r
    if fila is None:
        r["resultado"] = NO_CORRIO
        r["linea"] = "no está en cadenas.tsv (la corrida se cortó antes)"
        return r

    motivos: list[dict] = []
    rc = fila.get("rc")
    if rc == 124:
        motivos.append(_motivo("tope", f"pasó su tope ({_tope_legible(corrida.topes.get(cadena)) or 'el tope'})"))
    elif entrada is not None and entrada.get("estado") == "error":
        motivos.append(_motivo("corte", f"se cortó: {entrada.get('error') or 'sin el texto del error'}"))
    elif rc is None:
        motivos.append(_motivo("corte", "no se sabe cómo terminó (cadenas.tsv no tiene su código)"))
    elif rc != 0:
        ultima = _ultima_de_error(tramo)
        motivos.append(_motivo("corte", f"terminó con código {rc}" + (f": {ultima[:200]}" if ultima else "")))
    elif entrada is None:
        motivos.append(_motivo("sin_resumen", "terminó sin resumen"))

    if entrada is not None and entrada.get("estado") != "error":
        if not entrada.get("filas"):
            motivos.append(_motivo("sin_filas", "0 filas"))
        if not entrada.get("cobertura"):
            motivos.append(_motivo("sin_cobertura", "el resumen no trae la cobertura (¿lo bajó una versión vieja?)"))
        else:
            motivos += motivos_de_cobertura(cadena, entrada)
            motivos += motivos_de_precio(entrada)
        if cadena == "GDU":
            motivos += motivos_de_gdu(entrada)
        if lunes and lunes.get("cadena") == cadena:
            motivos += motivos_contra_el_lunes(cadena, entrada, lunes)
        if con_calidad:
            r["calidad"] = calcular_calidad(corrida.carpeta / f"{cadena}.jsonl")
            motivos += motivos_de_calidad(r["calidad"])
    r["motivos"] = motivos

    if not motivos:
        r["resultado"] = COMPLETA
        r["linea"] = _linea_completa(cadena, entrada or {})
        return r
    conocido = buscar_conocido(cadena, tramo)
    if conocido:
        r["resultado"], r["conocido"] = YA_CONOCIDO, conocido
        r["linea"] = conocido["texto"]
        return r
    externo = causa_externa(cadena, tramo, motivos, (entrada or {}).get("filas") or 0)
    if externo:
        r["resultado"], r["externo"] = NO_ES_DEL_CODIGO, externo
        r["linea"] = _texto_externo(externo)
        return r
    r["resultado"] = HAY_QUE_ARREGLAR
    r["linea"] = "; ".join(m["texto"] for m in motivos)
    return r


# ── Todas a la vez: no se pudo preparar, o todas fallaron igual ──────────

def preparacion(corrida: Corrida, pedidas: list[str]) -> dict | None:
    corrieron = [c for c in pedidas if c in (corrida.tsv or {})]
    if not corrieron:
        return None

    def fallo(c: str) -> bool:
        e = corrida.resumen.get(c)
        return (corrida.tsv[c].get("rc") != 0 or not isinstance(e, dict) or e.get("estado") == "error"
                or not e.get("filas"))

    if not all(fallo(c) for c in corrieron):
        return None
    pip_mal = (any(x.startswith("!!! no se pudieron instalar las dependencias") for x in corrida.antes)
               or any(x.startswith("ERROR:") for x in corrida.pip))
    # Las que fallaron por algo ya conocido no cuentan para «todas fallaron igual».
    comparables = [c for c in corrieron if not buscar_conocido(c, corrida.tramos.get(c, []))]

    def firma(c: str) -> str:
        e = corrida.resumen.get(c) if isinstance(corrida.resumen.get(c), dict) else {}
        texto = e.get("error") or _ultima_de_error(corrida.tramos.get(c, [])) or f"código {corrida.tsv[c].get('rc')}"
        return _normalizar(texto)

    firmas = {c: firma(c) for c in comparables}
    mismo = len(comparables) >= 2 and len(set(firmas.values())) == 1
    if not (pip_mal or mismo):
        return None
    if pip_mal:
        lineas = corrida.pip + corrida.antes
        red = [x for x in lineas if _RED_PIP.search(x)]
        externo = None
        if red:
            hosts = [h for h in dominios_en(lineas, _RED_PIP) if h != "?"]
            externo = {"tipo": "red", "dominios": hosts or ["pypi.org", "files.pythonhosted.org"]}
            texto = "no se pudieron instalar las dependencias: " + _texto_externo(externo)
        else:
            ultima = next((x for x in reversed(corrida.pip) if x.startswith("ERROR:")), None)
            texto = "no se pudieron instalar las dependencias" + (f": {ultima[:200]}" if ultima else " (ver pip.log)")
    else:
        bloqueados: list[str] = []
        for c in comparables:
            for d in dominios_en(corrida.tramos.get(c, []), _RED):
                if d not in bloqueados:
                    bloqueados.append(d)
        externo = {"tipo": "red", "dominios": bloqueados} if bloqueados else None
        ejemplo = corrida.resumen.get(comparables[0], {}).get("error") if isinstance(
            corrida.resumen.get(comparables[0]), dict) else None
        ejemplo = ejemplo or _ultima_de_error(corrida.tramos.get(comparables[0], [])) or firmas[comparables[0]]
        texto = (_texto_externo(externo) if externo else
                 f"las {len(comparables)} cadenas fallaron con el mismo error: {ejemplo[:200]}")
    log = lineas_del_log(corrida.antes + [x for x in corrida.pip if x.startswith(("ERROR", "WARNING"))]
                         + ([] if pip_mal else corrida.tramos.get(comparables[0], [])))
    return {"resultado": NO_ES_DEL_CODIGO if externo else HAY_QUE_ARREGLAR, "linea": texto, "externo": externo,
            "cadenas": corrieron, "log": log, "reproducir": reproducir("todas")}


# ── La entrega (para el mail aparte a Ivan) ──────────────────────────────

def _ultima_linea(ruta: Path, patron: str = r"Error|ERROR|Traceback|Exception|SystemExit|Falta") -> str | None:
    lineas = [x for x in _leer_lineas(ruta) if x.strip()]
    for linea in reversed(lineas):
        if re.search(patron, linea):
            return _MAIL.sub("<dirección>", linea.strip())[:300]
    return _MAIL.sub("<dirección>", lineas[-1].strip())[:300] if lineas else None


def entrega(corrida: Corrida) -> dict:
    d = corrida.despues
    carpeta = corrida.carpeta

    def hay(prefijo: str) -> bool:
        return any(x.startswith(prefijo) for x in d)

    if hay("=== Sin Excel ni subida"):
        return {"liviano": {"estado": "no se armó (solo bajar)"},
                "excel_por_sucursal": {"estado": "no se armó (solo bajar)"},
                "subida": {"estado": "no se hizo (solo bajar)"}}
    salida: dict = {}
    if hay("!!! no se pudo armar el Excel liviano"):
        salida["liviano"] = {"estado": "falló", "error": _ultima_linea(carpeta / "liviano.log")}
    else:
        salida["liviano"] = {"estado": "ok" if hay("=== Excel liviano") else "no se sabe"}
    indice = _leer_json(carpeta / "excel" / "indice.json") or {}
    if hay("!!! no se pudo armar el Excel por sucursal"):
        salida["excel_por_sucursal"] = {"estado": "falló", "error": _ultima_linea(carpeta / "por_sucursal.log"),
                                        "faltan": indice.get("faltan") or []}
    else:
        salida["excel_por_sucursal"] = {"estado": "ok" if hay("=== Excel por sucursal") else "no se sabe",
                                        "archivos": len(indice.get("archivos") or []),
                                        "faltan": indice.get("faltan") or []}
    links = _leer_json(carpeta / "excel" / "links.json") or {}
    if hay("=== Sin subida: corrida parcial"):
        subida = {"estado": "parcial, no se sube"}
    elif hay("=== Sin subida: no hay clave del Storage"):
        subida = {"estado": "sin clave"}
    elif hay("=== Subida al Storage"):
        if hay("!!! no se pudo instalar boto3") or hay("!!! no se pudieron subir") or not links.get("archivos"):
            log = carpeta / ("boto3.log" if hay("!!! no se pudo instalar boto3") else "subir.log")
            subida = {"estado": "falló", "error": _ultima_linea(log)}
            red = dominios_en(_leer_lineas(log), _RED_PIP)
            if red:
                subida["dominios"] = red
        else:
            subida = {"estado": "ok", "links": len(links["archivos"])}
    else:
        subida = {"estado": "no se sabe (el log no lo dice)"}
    salida["subida"] = subida
    return salida


def _linea_entrega(e: dict) -> str:
    partes = []
    por = e.get("excel_por_sucursal") or {}
    texto = f"Excel por sucursal: {por.get('estado')}"
    if por.get("archivos"):
        texto += f" ({por['archivos']} archivos)"
    if por.get("faltan"):
        texto += f"; faltan {', '.join(por['faltan'])}"
    partes.append(texto)
    sub = e.get("subida") or {}
    texto = f"subida: {sub.get('estado')}"
    if sub.get("links"):
        texto += f" ({sub['links']} links)"
    if sub.get("dominios"):
        texto += f" (la red no deja pasar {', '.join(sub['dominios'])})"
    partes.append(texto)
    return "Entrega: " + "; ".join(partes)


# ── Los pedidos técnicos (cuaderno/soporte/) ─────────────────────────────

def slug(cadena: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _sin_tildes(cadena).lower()).strip("-")


_CERRADOS = ("cerrado", "descartado", "no es del código")


def _estado_del_pedido(texto: str) -> str:
    m = re.search(r"^- \*\*Estado:\*\* *(.*)$", texto, re.M)
    return m.group(1).strip() if m else ""


def numeros_del_lunes(r: dict, fecha: date) -> dict:
    cob = r.get("cobertura") or {}
    return {"cadena": r["cadena"], "fecha": fecha.strftime("%d/%m/%Y"),
            "publica": cob.get("publica"), "vistos": cob.get("vistos"), "con_precio": cob.get("con_precio"),
            "filas": r.get("filas"),
            "sucursales": {n: {k: s.get(k) for k in ("publica", "vistos", "con_precio", "filas")}
                           for n, s in (r.get("sucursales") or {}).items()}}


def texto_del_pedido(r: dict, fecha: date, ruta_pedido: str) -> str:
    nombre = NOMBRES.get(r["cadena"], r["cadena"])
    detalle = [d for m in r.get("motivos") or [] for d in m["detalle"]] if r.get("motivos") else []
    lineas = [f"# 🔧 {nombre} · {fecha:%d/%m/%Y}", "",
              "- **Estado:** abierto", "- **Vueltas:** 0 de 3", "- **Rama:** —", "- **PR:** —",
              f"- **Lo abrió:** Valentina, con el veredicto de la corrida del {fecha:%d/%m/%Y}",
              f"- **Visto:** {fecha:%d/%m}", "",
              "## Qué dio el veredicto", f"{HAY_QUE_ARREGLAR} — {r['linea']}."]
    lineas += [f"- {d}" for d in detalle if d != r["linea"]]
    lineas += ["", "## Del log (sin precios ni productos)", "```"]
    lineas += r.get("log") or ["(el tramo de la cadena no tiene avisos)"]
    lineas += ["```", "", "## Cómo reproducirlo", "```bash", r["reproducir"].replace("<pedido.md>", ruta_pedido),
               "```", "", "## Los números del lunes",
               f"<!-- numeros-del-lunes: {json.dumps(numeros_del_lunes(r, fecha), ensure_ascii=False)} -->", "",
               "## Vueltas", ""]
    return "\n".join(lineas)


def escribir_pedidos(carpeta: Path, resultados: list[dict], prep: dict | None, fecha: date) -> list[str]:
    """Un pedido por cadena HAY QUE ARREGLAR (o uno solo, «todas»), sin duplicar: si
    la cadena ya tiene uno sin cerrar de las últimas 4 semanas, se le suma la fecha
    en «Visto». Un pedido «publicado» cuya cadena salió COMPLETA pasa a «cerrado»; si
    volvió a fallar, se cierra diciéndolo y se abre uno nuevo (el arreglo no alcanzó).
    Devuelve qué tocó."""
    carpeta.mkdir(parents=True, exist_ok=True)
    tocados: list[str] = []
    existentes: dict[str, list[tuple[date, Path]]] = defaultdict(list)
    for ruta in sorted(carpeta.glob("*.md")):
        m = re.match(r"^(\d{4}-\d{2}-\d{2})-(.+)\.md$", ruta.name)
        if m:
            try:
                existentes[m.group(2)].append((date.fromisoformat(m.group(1)), ruta))
            except ValueError:
                continue
    desde = fecha - timedelta(weeks=SEMANAS_DE_UN_PEDIDO)

    def cambiar_estado(ruta: Path, nuevo: str) -> None:
        texto = ruta.read_text(encoding="utf-8")
        texto = re.sub(r"^- \*\*Estado:\*\* *.*$", f"- **Estado:** {nuevo}", texto, count=1, flags=re.M)
        ruta.write_text(texto, encoding="utf-8")
        tocados.append(f"{ruta.name}: {nuevo}")

    a_arreglar = ([{"cadena": "todas", "linea": prep["linea"], "motivos": [], "log": prep.get("log") or [],
                    "reproducir": prep["reproducir"], "cobertura": {}, "sucursales": {}, "filas": None}]
                  if prep and prep["resultado"] == HAY_QUE_ARREGLAR else
                  [] if prep else [r for r in resultados if r["resultado"] == HAY_QUE_ARREGLAR])
    for r in a_arreglar:
        s = slug(r["cadena"])
        abierto = None
        for f, ruta in sorted(existentes.get(s, []), reverse=True):
            estado = _estado_del_pedido(ruta.read_text(encoding="utf-8"))
            if f >= desde and not estado.startswith(_CERRADOS):
                abierto = (ruta, estado)
                break
        if abierto and not abierto[1].startswith("publicado"):
            ruta = abierto[0]
            texto = ruta.read_text(encoding="utf-8")
            m = re.search(r"^(- \*\*Visto:\*\* *)(.*)$", texto, re.M)
            if m and fecha.strftime("%d/%m") not in m.group(2):
                texto = texto[:m.end()] + f", {fecha:%d/%m}" + texto[m.end():]
                ruta.write_text(texto, encoding="utf-8")
                tocados.append(f"{ruta.name}: Visto {fecha:%d/%m}")
            continue
        nuevo = carpeta / f"{fecha.isoformat()}-{s}.md"
        if abierto:  # «publicado» y volvió a fallar: el arreglo no alcanzó
            cambiar_estado(abierto[0], f"cerrado (el {fecha:%d/%m/%Y} volvió a fallar: sigue en {nuevo.name})")
        nuevo.write_text(texto_del_pedido(r, fecha, f"{carpeta.as_posix()}/{nuevo.name}"), encoding="utf-8")
        tocados.append(f"{nuevo.name}: nuevo")
    completas = {slug(r["cadena"]) for r in resultados if r["resultado"] == COMPLETA}
    for s in completas:
        for _, ruta in existentes.get(s, []):
            if _estado_del_pedido(ruta.read_text(encoding="utf-8")).startswith("publicado"):
                cambiar_estado(ruta, f"cerrado (salió completa el {fecha:%d/%m/%Y})")
    return tocados


def leer_numeros(ruta: Path) -> dict:
    """Los números del lunes de un pedido (la línea <!-- numeros-del-lunes: {…} -->)."""
    m = re.search(r"<!-- numeros-del-lunes: (.*?) -->", ruta.read_text(encoding="utf-8"))
    if not m:
        raise SystemExit(f"{ruta} no tiene la línea <!-- numeros-del-lunes: … -->")
    return json.loads(m.group(1))


# ── El programa ──────────────────────────────────────────────────────────

def codigo_de_salida(resultados: list[dict], prep: dict | None) -> int:
    if prep:
        return 1 if prep["resultado"] == HAY_QUE_ARREGLAR else 2
    juzgadas = [r for r in resultados if r["resultado"] != LIMITADA]
    if not juzgadas:
        return 3
    if any(r["resultado"] == HAY_QUE_ARREGLAR for r in juzgadas):
        return 1
    if all(r["resultado"] == COMPLETA for r in juzgadas):
        return 0
    return 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="El veredicto del scrapeo: qué pasó con cada cadena, con números")
    ap.add_argument("--dir", required=True, help="la carpeta de la corrida (la de precios_de_la_semana.sh)")
    ap.add_argument("--cadenas", nargs="*", help=f"por defecto, las de los lunes: {' '.join(CADENAS)}")
    ap.add_argument("--json", help="deja ahí todo, con los números por sucursal")
    ap.add_argument("--comparar", help="un pedido: compara con sus números del lunes")
    ap.add_argument("--pedidos", help="la carpeta de los pedidos técnicos (cuaderno/soporte)")
    ap.add_argument("--fecha", help="AAAA-MM-DD de la corrida (por defecto, hoy en Montevideo)")
    ap.add_argument("--sin-calidad", action="store_true", help="no lee los JSONL (GDU tarda ~1 minuto y medio)")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

    carpeta = Path(args.dir)
    pedidas = args.cadenas or list(CADENAS)
    fecha = date.fromisoformat(args.fecha) if args.fecha else datetime.now(MONTEVIDEO).date()
    corrida = Corrida(carpeta)
    if corrida.tsv is None:
        print(f"No se puede juzgar: falta {carpeta / 'cadenas.tsv'} (¿la corrida no arrancó, o no es una carpeta "
              "de precios_de_la_semana.sh?)")
        if args.json:
            Path(args.json).write_text(json.dumps({"dir": str(carpeta), "codigo": 3, "cadenas": []},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
        return 3
    lunes = leer_numeros(Path(args.comparar)) if args.comparar else None

    resultados = [juzgar(c, corrida, lunes, not args.sin_calidad) for c in pedidas]
    prep = preparacion(corrida, pedidas)
    ent = entrega(corrida)
    codigo = codigo_de_salida(resultados, prep)

    lineas = ([f"Todas: {prep['resultado']} — {prep['linea']}"] if prep else
              [f"{r['cadena']}: {r['resultado']} — {r['linea']}" for r in resultados])
    lineas.append(_linea_entrega(ent))
    for linea in lineas:
        print(linea)

    if args.json:
        Path(args.json).write_text(json.dumps({
            "dir": str(carpeta), "fecha": fecha.isoformat(), "codigo": codigo, "lineas": lineas,
            "preparacion": prep, "cadenas": resultados, "entrega": ent,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.pedidos:
        tocados = escribir_pedidos(Path(args.pedidos), resultados, prep, fecha)
        print("Pedidos: " + ("; ".join(tocados) if tocados else "ninguno que tocar"))
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
