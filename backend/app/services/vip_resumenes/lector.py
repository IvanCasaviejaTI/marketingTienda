"""Leer UNA parte del detalle de Clientes VIP (un gzip completo, de 150.000 filas como mucho) a arrays de numpy.

Lo usa solo el trabajo aparte (app/jobs/vip_resumenes.py): la API no importa numpy. El formato es el que arma
el navegador al cargar (frontend/lib/clientes-vip/resumen.ts, `lineasDeDetalle`, y detalle.ts): separado por
«;», la cabecera solo en la parte 0 y los textos con «;», comillas o saltos de línea entre comillas.

Dos caminos:
- Rápido (casi siempre): la parte no tiene comillas, así que cada campo termina en «;» o en un salto de línea.
  Los separadores se ubican con numpy y los números se arman con numpy, sin un objeto de Python por campo.
  Los textos (id de cliente, categoría, subcategoría, sku) pasan a códigos con un hash de 64 bits (FNV-1a) y
  un diccionario de los textos distintos.
- Seguro: si hay comillas o alguna línea no tiene la cantidad de campos, la parte se lee con el módulo csv, de a
  una fila y directo a arrays de tipos chicos (nunca la lista de todas las filas: con 150.000 filas eran unos
  80 MB más por parte, y basta un nombre con comillas, como «TV 50"», para que todas las partes vayan por acá).
  Quien llama puede contar cuántas partes fueron por este camino (`lentas`).

Las pruebas comparan los dos caminos con las mismas partes (tests/test_vip_resumenes_lector.py).

Las columnas se ubican por su nombre en la cabecera de la parte 0: así sirve igual si un día el navegador
agrega columnas al final. Un mes que no es AAAA-MM (pasa con un sku que tiene «|»: el navegador arma la clave
«sku|mes» y la vuelve a partir) se saltea y se cuenta.
"""
from __future__ import annotations

import csv
import io
import zlib
from array import array

import numpy as np

_FNV_OFFSET = np.uint64(14695981039346656037)
_FNV_PRIMO = np.uint64(1099511628211)

# Lo que se pide de cada columna: "entero", "decimal", "texto" (un código en un diccionario) o "meses" (bits).
TIPOS = ("entero", "decimal", "texto", "meses")

# Bytes de texto por vuelta en el camino rápido: acota lo que se arma de paso (unas 6 veces esto).
TROZO = 1_500_000


class CaminoLento(Exception):
    """La parte no se puede leer por el camino rápido."""


def descomprimir(datos: bytes) -> bytes:
    """Una parte (un gzip completo). Si trae varios miembros pegados, los lee todos."""
    salida = []
    datos = bytes(datos)
    while datos:
        d = zlib.decompressobj(wbits=31)
        salida.append(d.decompress(datos))
        datos = d.unused_data
    return b"".join(salida) if len(salida) != 1 else salida[0]


def cabecera(crudo: bytes) -> list[str]:
    """Los nombres de las columnas (la primera línea de la parte 0)."""
    fin = crudo.find(b"\n")
    linea = (crudo if fin < 0 else crudo[:fin]).decode("utf-8", "replace").strip("\r﻿")
    return [c.strip() for c in next(csv.reader([linea], delimiter=";"))] if linea else []


def es_mes(t: bytes) -> bool:
    return len(t) == 7 and t[4:5] == b"-" and t[:4].isdigit() and t[5:7].isdigit() and 1 <= int(t[5:7]) <= 12


def mes_abs(t: bytes | str) -> int:
    """b'2026-03' → 2026 * 12 + 2."""
    t = t.encode() if isinstance(t, str) else t
    return int(t[:4]) * 12 + int(t[5:7]) - 1


# ---------------------------------------------------------------------------
# Camino rápido
# ---------------------------------------------------------------------------

def _campos(b: np.ndarray, n: int):
    """Inicio y fin de cada campo (int32), en una matriz filas × n. CaminoLento si no se puede."""
    es = (b == 59) | (b == 10)
    pos = np.flatnonzero(es).astype(np.int32)
    del es
    total = len(pos) + 1
    if total % n:
        raise CaminoLento("cantidad de campos")
    filas = total // n
    # Cada n-ésimo separador tiene que ser un salto de línea, y ninguno de los otros.
    if filas > 1:
        saltos = b[pos[n - 1::n]]
        if not np.all(saltos == 10) or np.count_nonzero(b[pos] == 10) != filas - 1:
            raise CaminoLento("cantidad de campos")
    elif np.count_nonzero(b[pos] == 10):
        raise CaminoLento("cantidad de campos")
    ini = np.empty(total, np.int32)
    ini[0] = 0
    ini[1:] = pos + 1
    fin = np.empty(total, np.int32)
    fin[:-1] = pos
    fin[-1] = len(b)
    return b, ini.reshape(filas, n), fin.reshape(filas, n)


def _enteros(b, ini, fin) -> np.ndarray:
    ini = ini.astype(np.int64)
    if len(ini) == 0:
        return np.zeros(0, np.int64)
    neg = b[np.minimum(ini, len(b) - 1)] == 45
    ini = ini + neg
    largo = fin - ini
    if largo.min() < 1 or largo.max() > 15:
        raise CaminoLento("número raro")
    v = np.zeros(len(ini), np.int64)
    tope = len(b) - 1
    for k in range(int(largo.max())):
        activo = largo > k
        d = b[np.minimum(ini + k, tope)].astype(np.int64) - 48
        if np.any(activo & ((d < 0) | (d > 9))):
            raise CaminoLento("no es un entero")
        v = np.where(activo, v * 10 + d, v)
    return np.where(neg, -v, v)


def _decimales(b, ini, fin) -> np.ndarray:
    """Números con punto decimal (las unidades: «1.67», «5», «-0.5»)."""
    ini = ini.astype(np.int64)
    if len(ini) == 0:
        return np.zeros(0, np.float64)
    neg = b[np.minimum(ini, len(b) - 1)] == 45
    ini = ini + neg
    largo = fin - ini
    if largo.min() < 1 or largo.max() > 18:
        raise CaminoLento("número raro")
    v = np.zeros(len(ini), np.int64)
    dec = np.zeros(len(ini), np.int64)
    punto = np.zeros(len(ini), bool)
    tope = len(b) - 1
    for k in range(int(largo.max())):
        activo = largo > k
        c = b[np.minimum(ini + k, tope)]
        es_punto = activo & (c == 46)
        es_digito = activo & ~es_punto
        d = c.astype(np.int64) - 48
        if np.any(es_digito & ((d < 0) | (d > 9))) or np.any(es_punto & punto):
            raise CaminoLento("no es un número")
        v = np.where(es_digito, v * 10 + d, v)
        dec += es_digito & punto
        punto |= es_punto
    x = v / np.power(10.0, dec)
    return np.where(neg, -x, x)


def _codigos(b, ini, fin, dic: dict[bytes, int]) -> np.ndarray:
    """Cada texto a su código en `dic` (que crece con los textos nuevos). Hash FNV-1a de 64 bits más el largo:
    el trabajo es proporcional a la cantidad de letras, no a filas × el texto más largo."""
    n = len(ini)
    if n == 0:
        return np.zeros(0, np.int32)
    largo = (fin - ini).astype(np.int64)
    # Ordenadas de la más larga a la más corta (así cada vuelta toma las primeras). Si todas tienen el mismo largo
    # (los meses, muchos ids), no hace falta ordenar.
    orden = np.arange(n) if largo.min() == largo.max() else np.argsort(-largo, kind="stable")
    l_ord = largo[orden]
    i_ord = ini.astype(np.int64)[orden]
    h = np.full(n, _FNV_OFFSET, np.uint64)
    menos = -l_ord
    with np.errstate(over="ignore"):
        for k in range(int(l_ord[0])):
            c = int(np.searchsorted(menos, -k, side="left"))  # filas con largo > k
            seg = h[:c]
            seg ^= b[i_ord[:c] + k].astype(np.uint64)
            seg *= _FNV_PRIMO
        h ^= l_ord.astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15)
    u, primero, inv = np.unique(h, return_index=True, return_inverse=True)
    tabla = np.empty(len(u), np.int32)
    for j, p in enumerate(primero.tolist()):
        s = int(i_ord[p])
        texto = bytes(b[s:s + int(l_ord[p])])
        tabla[j] = dic.setdefault(texto, len(dic))
    salida = np.empty(n, np.int32)
    salida[orden] = tabla[inv.ravel()]
    return salida


def _bits_de_un_texto(texto: bytes, base: int, raros: list[int]) -> int:
    m = 0
    for t in texto.split(b"|"):
        if not es_mes(t):
            raros[0] += 1
            continue
        k = mes_abs(t) - base
        if 0 <= k < 64:
            m |= 1 << k
    return m


def _bits_de_meses(b, ini, fin, base: int, cache: dict[bytes, int], raros: list[int]) -> np.ndarray:
    """«2025-01|2025-03» → bits (bit 0 = el mes `base`, contado como año*12+mes-1). Los meses fuera de 0..63
    no entran. Con los textos distintos en un diccionario: se repiten muchísimo."""
    codigos: dict[bytes, int] = {}
    cod = _codigos(b, ini, fin, codigos)
    tabla = np.zeros(len(codigos), np.uint64)
    for texto, i in codigos.items():
        m = cache.get(texto)
        if m is None:
            m = cache[texto] = _bits_de_un_texto(texto, base, raros)
        tabla[i] = m
    return tabla[cod]


# ---------------------------------------------------------------------------
# Lo que se pide
# ---------------------------------------------------------------------------

def posiciones(nombres: list[str], pedidas: dict[str, str]) -> list[str | None]:
    """De {nombre de columna: tipo} a la lista por posición (None: no se lee). KeyError si falta una."""
    sobran = set(pedidas) - set(nombres)
    if sobran:
        raise KeyError(f"faltan columnas en el detalle: {', '.join(sorted(sobran))}")
    return [pedidas.get(n) for n in nombres]


def leer_parte(crudo: bytes, primera: bool, nombres: list[str], pedidas: dict[str, str],
               dics: dict[str, dict[bytes, int]], base_mes: int = 0, cache_meses: dict | None = None,
               raros: list[int] | None = None, trozo: int = TROZO, lentas: list[int] | None = None) -> dict[str, np.ndarray]:
    """Las columnas `pedidas` ({nombre: tipo}) de una parte ya descomprimida, con la cabecera `nombres` (la de
    la parte 0). Devuelve {nombre: array}. Los textos van a códigos de `dics[nombre]`. `raros[0]` suma los
    meses que no son AAAA-MM (en una columna "meses") y `lentas[0]`, las partes que van por el camino seguro.
    Por el camino rápido va de a trozos de `trozo` bytes."""
    columnas = posiciones(nombres, pedidas)
    desde = (crudo.index(b"\n") + 1 if b"\n" in crudo else len(crudo)) if primera else 0
    hasta = len(crudo) - 1 if crudo.endswith(b"\n") else len(crudo)
    n = len(columnas)
    cache_meses = cache_meses if cache_meses is not None else {}
    raros = raros if raros is not None else [0]
    lentas = lentas if lentas is not None else [0]
    nombre_de = {j: nombres[j] for j, t in enumerate(columnas) if t}
    vacio = {"entero": np.int64, "decimal": np.float64, "texto": np.int32, "meses": np.uint64}
    if hasta <= desde:
        return {nombre_de[j]: np.zeros(0, vacio[t]) for j, t in enumerate(columnas) if t}
    if b'"' in crudo or b"\r" in crudo:
        lentas[0] += 1
        return _leer_lento(crudo[desde:hasta], columnas, nombre_de, dics, base_mes, cache_meses, raros)
    todo = np.frombuffer(crudo, np.uint8)
    piezas: dict[int, list[np.ndarray]] = {j: [] for j, t in enumerate(columnas) if t}
    raros_antes = raros[0]
    try:
        a = desde
        while a < hasta:
            z = crudo.find(b"\n", min(a + trozo, hasta), hasta)
            z = hasta if z == -1 else z
            b, ini, fin = _campos(todo[a:z], n)
            for j, tipo in enumerate(columnas):
                if tipo == "entero":
                    piezas[j].append(_enteros(b, ini[:, j], fin[:, j]))
                elif tipo == "decimal":
                    piezas[j].append(_decimales(b, ini[:, j], fin[:, j]))
                elif tipo == "texto":
                    piezas[j].append(_codigos(b, ini[:, j], fin[:, j], dics[nombre_de[j]]))
                elif tipo == "meses":
                    piezas[j].append(_bits_de_meses(b, ini[:, j], fin[:, j], base_mes, cache_meses, raros))
            del b, ini, fin
            a = z + 1
    except CaminoLento:
        raros[0] = raros_antes
        lentas[0] += 1
        return _leer_lento(crudo[desde:hasta], columnas, nombre_de, dics, base_mes, cache_meses, raros)
    return {nombre_de[j]: (p[0] if len(p) == 1 else np.concatenate(p)) for j, p in piezas.items()}


def _numero(x: str, entero: bool):
    try:
        return int(x) if entero else float(x)
    except ValueError:
        try:
            v = float(x)
        except ValueError:
            return 0
        return int(round(v)) if entero else v


# Cada tipo de columna, en el camino seguro: el código del array de Python y el tipo de numpy.
_ARRAYS = {"entero": ("q", np.int64), "decimal": ("d", np.float64), "texto": ("i", np.intc), "meses": ("Q", np.uint64)}


def _leer_lento(cuerpo: bytes, columnas, nombre_de, dics, base_mes, cache_meses, raros) -> dict[str, np.ndarray]:
    """El camino seguro: el módulo csv, de a una fila, directo a un array por columna pedida (8 bytes por número,
    4 por código). El texto se decodifica de a pedazos (TextIOWrapper), sin una copia entera de la parte."""
    n = len(columnas)
    pedidas = [(j, t) for j, t in enumerate(columnas) if t]
    cols = {j: array(_ARRAYS[t][0]) for j, t in pedidas}
    texto = io.TextIOWrapper(io.BytesIO(cuerpo), encoding="utf-8", errors="replace", newline="")
    for f in csv.reader(texto, delimiter=";", quotechar='"'):
        entera = len(f) == n
        for j, tipo in pedidas:
            x = f[j] if entera else ""
            if tipo == "entero":
                cols[j].append(_numero(x, True) if x else 0)
            elif tipo == "decimal":
                cols[j].append(_numero(x, False) if x else 0.0)
            elif tipo == "texto":
                d = dics[nombre_de[j]]
                cols[j].append(d.setdefault(x.encode("utf-8"), len(d)))
            else:
                t = x.encode("utf-8")
                m = cache_meses.get(t)
                if m is None:
                    m = cache_meses[t] = _bits_de_un_texto(t, base_mes, raros)
                cols[j].append(m)
    salida = {}
    for j, tipo in pedidas:
        dtype = _ARRAYS[tipo][1]
        x = np.frombuffer(cols[j], dtype) if len(cols[j]) else np.zeros(0, dtype)
        salida[nombre_de[j]] = x.astype(np.int32, copy=False) if tipo == "texto" else x
    return salida
