"""Clientes VIP, etapa 3: el perfil de cada cliente en cada mes y el cubo del filtro general (21/12/2026).

Emilia y Carolina (Fidelidad) pidieron filtrar todo el tablero a la vez por sucursal principal, canal principal,
estado, quintil de gasto y tipo de cliente. Lo arma el trabajo de la etapa 2 (calculo.py), una vez por mes, y la
API lo lee sin calcular nada pesado:

- El perfil del mes (vip_cliente_perfil, una fila por mes): de cada cliente VIP, cómo estaba ese mes. Tiene ids:
  va en su propia tabla, con seguridad por fila, y nunca en vip_resumen (que no tiene ids).
- El cubo del mes (vip_resumen, «cubo:AAAA-MM»): todo agregado, por celdas de canal × estado × quintil × tipo y,
  aparte, por sucursal. Con él la API arma «Por categoría», la cascada, el tipo y las dejadas y descubiertas de
  un grupo sumando las celdas que cumplen, en milisegundos.

Etapa 6 (22/12/2026, tarjeta #14): el perfil suma el sexo y el tramo de edad de cada cliente en ese mes (columnas
«sexo» y «edad», con `hay_persona`, `sexos` y `tramos` en el meta) y el cubo suma una tajada por persona (sexo × tramo,
como la de sucursal: celdas p_*, filas pf_* y desgloses pd_*). Un perfil de antes (sin esas columnas) se lee igual:
`tiene_persona` es falso y el filtro por sexo o edad dice que se está rearmando.

Los dos van en el mismo formato: gzip de [«VIPT», largo del encabezado (uint32), encabezado JSON, columnas]. Cada
columna es un arreglo de números (little-endian) con su tipo y su largo en el encabezado. Solo la biblioteca
estándar: lo usan el trabajo (que escribe con numpy) y la API (que no importa numpy).
"""
from __future__ import annotations

import gzip
import json
import struct
import sys
from array import array
from bisect import bisect_left

from app.services.clientes_vip_persona import NOMBRES_TRAMO as TRAMOS
from app.services.clientes_vip_persona import SEXOS
from app.services.vip_resumenes import reglas

MAGIA = b"VIPT"
# Nivel 4, como el resto de la etapa 2: con 10.000 clientes, un tercio del tiempo del 6 y apenas 2% más grande.
NIVEL_GZIP = 4
# Los tipos de columna: el código de `array` y su largo en bytes (el mismo en Windows y en Linux).
TIPOS_DE_COLUMNA = {"q": 8, "i": 4, "h": 2, "B": 1}
for _t, _n in TIPOS_DE_COLUMNA.items():  # pragma: no cover  (si una plataforma rara cambia un largo, que no arranque)
    assert array(_t).itemsize == _n, f"array({_t!r}) no tiene {_n} bytes en esta plataforma"

# Los valores de cada dimensión del perfil (los códigos son la posición en la lista).
CANALES = ["Salón", "Ecommerce", "Sin dato"]
SALON, ECOMMERCE, SIN_CANAL = 0, 1, 2
SIN_SUCURSAL = -1
SIN_QUINTIL = 0             # no compró en los 12 meses: «sin compras en 12 meses» (Q0, se puede elegir)
SIN_ONLINE = 255            # la parte online (0 a 100) de quien no compró en los 15 meses (o sin canal en el archivo)

# Las columnas del perfil del mes, en este orden. Sexo y edad (etapa 6): el código de clientes_vip_persona (0: sin dato).
COLUMNAS_PERFIL = (("ids", "q"), ("sucursal", "h"), ("canal", "B"), ("estado", "B"), ("quintil", "B"),
                   ("tipo", "B"), ("online", "B"), ("venta_12m", "q"), ("sexo", "B"), ("edad", "B"))
# Las que puede no traer un perfil de antes de la etapa 6.
COLUMNAS_PERSONA = ("sexo", "edad")
# La tajada por persona del cubo: sexo (4: sin dato, F, M, Otro) × tramo (8: sin dato y los 7 tramos).
N_SEXOS, N_TRAMOS = 4, 8
N_PERSONA = N_SEXOS * N_TRAMOS

# Las cuentas de cada categoría en cada celda del cubo: venta, clientes que la compraron y compras del mes (0), del
# mes anterior (1) y del mismo mes del año anterior (2), de los MISMOS clientes (los de la celda en el mes); y las
# dejadas y descubiertas: clientes y la suma de lo que compraron (la cuenta de la plata va en lectura.py).
FILA = ("v0", "v1", "v2", "n0", "n1", "n2", "k0", "k1", "k2", "dn", "ds", "en", "es")
TIPO_FILA = {"v0": "q", "v1": "q", "v2": "q", "ds": "q", "es": "q"}  # el resto, "i"
# Lo de cada celda: clientes, la venta (de vip_cliente_mes) del mes, del anterior y del año anterior, y la
# migración de tipo (cuántos de cada tipo eran en el mes anterior y en el año anterior: 6 por celda).
CELDA = ("clientes", "v0", "v1", "v2")


class FormatoDesconocido(ValueError):
    """El blob no es del formato de la etapa 3."""


# ---------------------------------------------------------------------------
# El formato
# ---------------------------------------------------------------------------

def _bytes(valor, tipo: str) -> tuple[bytes, int]:
    """Los bytes (little-endian) y el largo de una columna: bytes ya armados (numpy `.tobytes()` con «<»), un
    array o una lista de números."""
    n = TIPOS_DE_COLUMNA[tipo]
    if isinstance(valor, (bytes, bytearray, memoryview)):
        b = bytes(valor)
        if len(b) % n:
            raise ValueError("una columna no tiene un largo entero")
        return b, len(b) // n
    a = valor if isinstance(valor, array) and valor.typecode == tipo else array(tipo, valor)
    if sys.byteorder != "little":  # pragma: no cover
        a = array(tipo, a)
        a.byteswap()
    return a.tobytes(), len(a)


def empaquetar(meta: dict, columnas: list[tuple[str, str, object]], nivel: int = NIVEL_GZIP) -> bytes:
    """El blob: `meta` (un dict que va en JSON) y las columnas [(nombre, tipo, valores)]."""
    cuerpos, desc = [], []
    for nombre, tipo, valor in columnas:
        b, n = _bytes(valor, tipo)
        cuerpos.append(b)
        desc.append([nombre, tipo, n])
    cab = json.dumps({"meta": meta, "columnas": desc}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return gzip.compress(MAGIA + struct.pack("<I", len(cab)) + cab + b"".join(cuerpos), compresslevel=nivel, mtime=0)


def desempaquetar(blob: bytes) -> tuple[dict, dict[str, array]]:
    """(meta, {nombre: array}) de un blob."""
    crudo = gzip.decompress(blob)
    if crudo[:4] != MAGIA:
        raise FormatoDesconocido("no es un blob de la etapa 3")
    (largo,) = struct.unpack_from("<I", crudo, 4)
    cab = json.loads(crudo[8:8 + largo])
    pos = 8 + largo
    columnas: dict[str, array] = {}
    for nombre, tipo, n in cab["columnas"]:
        a = array(tipo)
        fin = pos + n * TIPOS_DE_COLUMNA[tipo]
        a.frombytes(crudo[pos:fin])
        if sys.byteorder != "little":  # pragma: no cover
            a.byteswap()
        columnas[nombre] = a
        pos = fin
    return cab["meta"], columnas


# ---------------------------------------------------------------------------
# El perfil del mes
# ---------------------------------------------------------------------------

class Perfil:
    """El perfil de un mes, leído: los ids ordenados y, en la misma posición, los códigos de cada dimensión."""

    __slots__ = ("meta", "ids", "sucursal", "canal", "estado", "quintil", "tipo", "online", "venta_12m", "sexo", "edad")

    def __init__(self, meta: dict, columnas: dict[str, array]):
        self.meta = meta
        for nombre, _t in COLUMNAS_PERFIL:
            # Un perfil de antes de la etapa 6 no trae sexo ni edad: quedan en None (se está rearmando).
            setattr(self, nombre, columnas.get(nombre) if nombre in COLUMNAS_PERSONA else columnas[nombre])

    @property
    def mes(self) -> str:
        return self.meta["mes"]

    @property
    def sucursales(self) -> list[str]:
        return self.meta["sucursales"]

    @property
    def hay_canal(self) -> bool:
        return bool(self.meta.get("hay_canal"))

    @property
    def tiene_persona(self) -> bool:
        """Si el perfil ya trae las columnas de sexo y edad (los de antes de la etapa 6, no: se está rearmando)."""
        return self.sexo is not None and self.edad is not None

    @property
    def hay_persona(self) -> bool:
        """Si Fidelidad ya cargó el sexo y la fecha de nacimiento (con el perfil ya rearmado)."""
        return self.tiene_persona and bool(self.meta.get("hay_persona"))

    def __len__(self) -> int:
        return len(self.ids)

    def posicion(self, id_cliente: int) -> int | None:
        """Dónde está un cliente (búsqueda binaria: los ids van ordenados), o None."""
        i = bisect_left(self.ids, int(id_cliente))
        return i if i < len(self.ids) and self.ids[i] == int(id_cliente) else None

    def de(self, id_cliente: int) -> dict | None:
        """El perfil de un cliente, con los nombres (para la lista y la ficha), o None si no está."""
        i = self.posicion(id_cliente)
        if i is None:
            return None
        return self.fila(i)

    def fila(self, i: int) -> dict:
        s, c, q, o = self.sucursal[i], self.canal[i], self.quintil[i], self.online[i]
        # `hay_canal`: sin la venta online en el archivo, el canal va «Acá va» (no «0% online», que es Salón).
        return {"mes": self.mes, "hay_canal": self.hay_canal,
                "sucursal": self.sucursales[s] if s >= 0 else None,
                "canal": CANALES[c] if self.hay_canal and c != SIN_CANAL else None,
                "online_pct": o if self.hay_canal and o != SIN_ONLINE else None,
                "estado": reglas.ESTADOS[self.estado[i]],
                "quintil": q if q != SIN_QUINTIL else None,
                "tipo": reglas.TIPOS[self.tipo[i]],
                "venta_12m": self.venta_12m[i],
                # Etapa 6: el sexo y el tramo de edad de ese mes (None si no hay dato o el perfil es de antes).
                "sexo": SEXOS[self.sexo[i]] if self.hay_persona and self.sexo[i] else None,
                "edad": TRAMOS[self.edad[i]] if self.hay_persona and self.edad[i] else None}


def armar_perfil(mes: str, sucursales: list[str], hay_canal: bool, columnas: dict[str, object],
                 huella: str = "", hay_persona: bool = False) -> bytes:
    """El blob del perfil de un mes. `columnas`: las de COLUMNAS_PERFIL (bytes de numpy o listas), con los ids
    ordenados. Sin «sexo» o «edad», van en 0 (sin dato)."""
    n = None
    salida = []
    largo = _bytes(columnas["ids"], "q")[1]
    for nombre, tipo in COLUMNAS_PERFIL:
        valor = columnas.get(nombre)
        if valor is None and nombre in COLUMNAS_PERSONA:
            valor = bytes(largo)
        b, k = _bytes(valor, tipo)
        if n is not None and k != n:
            raise ValueError(f"la columna {nombre} no tiene el largo de las demás")
        n = k
        salida.append((nombre, tipo, b))
    meta = {"tipo": "perfil", "v": 2, "mes": mes, "clientes": n or 0, "sucursales": list(sucursales),
            "hay_canal": bool(hay_canal), "huella": huella, "hay_persona": bool(hay_persona), "sexos": SEXOS,
            "tramos": TRAMOS}
    return empaquetar(meta, salida)


def leer_perfil(blob: bytes) -> Perfil:
    meta, columnas = desempaquetar(blob)
    if meta.get("tipo") != "perfil":
        raise FormatoDesconocido("no es un perfil")
    return Perfil(meta, columnas)


# ---------------------------------------------------------------------------
# El cubo del mes
# ---------------------------------------------------------------------------

def leer_cubo(blob: bytes) -> tuple[dict, dict[str, array]]:
    meta, columnas = desempaquetar(blob)
    if meta.get("tipo") != "cubo":
        raise FormatoDesconocido("no es un cubo")
    return meta, columnas


def columnas_de_filas(prefijo: str, filas: dict[str, object]) -> list[tuple[str, str, object]]:
    """Las 13 cuentas de FILA como columnas del blob, con su prefijo («f_», «sf_»)."""
    return [(prefijo + k, TIPO_FILA.get(k, "i"), filas[k]) for k in FILA]
