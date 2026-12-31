"""Revisar imagen por imagen, arrastrar lo aprobado y la historia de cada pieza (0142).

Pedido de Ivan (31/12/2026): «Podemos tener imágenes que estén bien y otras
que estén mal. Nos pueden entregar 40 banners y 10 están bien y 30 mal.
Aprobar por imagen y no tanto por tarea entregada: ir dejándolas como
aprobadas o en verde, y después hacer clic en avanzar o en pedir cambios, y
que a la agencia le llegue lo que estaba bien y lo que estaba mal. Lo que
estaba bien se sigue arrastrando en los siguientes envíos, y la agencia puede
sustituir los que estaban mal, pero manteniendo siempre el histórico de esos
que estaban mal». Con el ejemplo de Tienda Checks: cuatro imágenes, la 1 y la
2 con cambios, la 3 y la 4 aprobadas; «Avanzar»; a la agencia le llega «de
los 4 que mandaste, 2 quedaron aprobados y 2 necesitan cambios», no toca los
aprobados, cambia los otros 2 y la plataforma guarda la historia de cada uno
(el reloj de cada imagen).

Cómo se arma:

- **El conjunto de un envío**: los archivos que mandó (CalendarioVersionArchivo)
  más los que vienen aprobados de antes (los arrastrados). Cada uno lleva su
  veredicto: «Aprobada», «Con cambios» o todavía nada.
- **Mandar los veredictos**: va todo junto con la decisión de siempre. La
  decisión sale de los veredictos (la arma la pantalla y el servidor la
  controla con `controlar`): con alguna «Con cambios», 'cambios' (la pieza
  vuelve a la agencia con lo que está bien y lo que no); sin ninguna, 'avanzar'
  (falta algo) o 'aprobada' (está todo). Ninguna puede quedar sin decir: la
  pantalla pregunta antes de mandar.
- **Arrastrar**: al entregar de nuevo, lo aprobado del último envío decidido
  pasa solo al envío nuevo (`para_arrastrar`), sin volver a subirlo y sin
  copiar ningún byte: el archivo nuevo apunta al de antes (`anterior_id`) y
  sus imágenes son las del original (`origen`).
- **Reemplazar**: lo que manda la agencia se empareja con lo de antes
  (`emparejar`): primero lo que eligió en la pantalla, después por la pieza
  del pedido (o la medida), empezando por lo que tenía cambios. El nuevo queda
  como el siguiente de esa pieza: la historia (`linaje`) es la cadena entera.

Los envíos de antes (sin archivos anotados, o revisados de la forma de antes)
no tienen veredictos: se revisan y se ven como siempre. Todo lo de acá es puro.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import NamedTuple

APROBADA = "aprobada"
CAMBIOS = "cambios"
VEREDICTOS = (APROBADA, CAMBIOS)
# Lo que se escribe para un archivo (la agencia lo lee con sus marcas).
LARGO_COMENTARIO = 2000
# Uno por archivo del conjunto: un ZIP entra con hasta 60 (materiales) y el
# envío anota hasta 100 (reglas.MAX_FILAS_DE_ARCHIVOS), más lo arrastrado.
MAX_VEREDICTOS = 200
# Lo que manda la pantalla en `reemplaza` cuando la agencia dijo que un
# archivo nuevo no reemplaza a ninguno de antes: así no se empareja solo.
NINGUNO = "-"
# Una cadena de archivos más larga que esto es un error en la base (un ciclo):
# se corta en vez de colgarse.
_MAX_ESLABONES = 1000


def _cuantas(n: int, una: str, varias: str) -> str:
    return f"1 {una}" if n == 1 else f"{n} {varias}"


# ---------------------------------------------------------------------------
# Mandar los veredictos
# ---------------------------------------------------------------------------

def controlar(
    decision: str,
    veredictos: Mapping[str, tuple[str, str | None]],
    conjunto: Iterable[str],
    marcas_por_archivo: Mapping[str | None, int],
    hay_comentario: bool,
    nombres: Mapping[str, str] | None = None,
) -> None:
    """Si los veredictos de una decisión están bien; si no, ValueError con el
    mensaje para la persona. Las reglas son las de siempre, por archivo:

    - Cada archivo del conjunto (lo que se mandó y lo arrastrado) tiene que
      tener el suyo: no se manda nada a medias (la pantalla pregunta antes).
      Y ninguno de otro envío.
    - Las marcas van solo en imágenes de archivos «Con cambios»: una marca en
      una aprobada se perdería.
    - Cada «Con cambios» dice qué cambiar: una marca en alguna de sus
      imágenes, su propio comentario o el comentario general.
    - La decisión sale de los veredictos: 'cambios' si alguno tiene cambios;
      'avanzar' o 'aprobada' si ninguno; 'aprobada', además, con todos
      aprobados.

    `veredictos`: {archivo: (veredicto, comentario)}. `marcas_por_archivo`:
    cuántas marcas nuevas cayeron en imágenes de cada archivo (None: en una
    imagen que no es de ningún archivo del conjunto). `nombres`, para decir
    cuál. Pura."""
    nombres = nombres or {}
    del_conjunto = list(dict.fromkeys(conjunto))
    ajenos = [a for a in veredictos if a not in set(del_conjunto)]
    if ajenos:
        raise ValueError("Uno de los archivos no es de este envío: recargá para ver lo último")
    if any(v not in VEREDICTOS for v, _ in veredictos.values()):
        raise ValueError("Cada imagen va «Aprobada» o «Con cambios»")
    sin_decir = [a for a in del_conjunto if a not in veredictos]
    if sin_decir:
        cuantas = _cuantas(len(sin_decir), "imagen", "imágenes")
        raise ValueError(f"Te falta decir qué pasa con {cuantas}: aprobalas o pedí cambios en cada una")
    con_cambios = sum(1 for v, _ in veredictos.values() if v == CAMBIOS)
    if decision == CAMBIOS and not con_cambios:
        raise ValueError("Ninguna imagen tiene cambios: «Avanzar» o «Aprobar y terminar»")
    if decision != CAMBIOS and con_cambios:
        raise ValueError("Hay imágenes con cambios: «Avanzar» se las devuelve a la agencia con lo que está bien")
    for archivo, marcas in marcas_por_archivo.items():
        if not marcas:
            continue
        if archivo is None or archivo not in veredictos:
            raise ValueError("Una marca está sobre una imagen que no es de este envío")
        if veredictos[archivo][0] != CAMBIOS:
            cual = nombres.get(archivo)
            raise ValueError(
                f"Hay marcas en {'«' + cual + '»' if cual else 'una imagen'}, que está aprobada: "
                "si hay algo para cambiar, pedí cambios en esa imagen"
            )
    for archivo, (veredicto, comentario) in veredictos.items():
        if veredicto == CAMBIOS and not marcas_por_archivo.get(archivo) and not (comentario or "").strip() \
                and not hay_comentario:
            cual = nombres.get(archivo)
            raise ValueError(
                f"Decí qué hay que cambiar en {'«' + cual + '»' if cual else 'cada imagen con cambios'}: "
                "una marca sobre la imagen o un comentario"
            )


def decision_de(veredictos: Iterable[str], vino_todo: bool) -> str:
    """La decisión que corresponde a unos veredictos (todos dichos): con
    alguno «Con cambios», 'cambios'; si no, 'aprobada' si vino todo lo pedido
    y 'avanzar' si falta algo. La pantalla hace lo mismo
    (frontend/lib/calendario/veredictos.ts: decisionDelEnvio). Pura."""
    lista = list(veredictos)
    if any(v == CAMBIOS for v in lista):
        return CAMBIOS
    return APROBADA if vino_todo else "avanzar"


# ---------------------------------------------------------------------------
# Arrastrar y reemplazar
# ---------------------------------------------------------------------------

def clave(pieza: str | None, sku: str | None, ancho: int | None, alto: int | None, clase: str | None):
    """Con qué se reconoce que un archivo nuevo es la misma pieza que uno de
    antes: la pieza del pedido (con su SKU, en Destacados) o, si no es de
    ninguna, la medida y la clase. Sin nada de eso (un PDF sin pieza), None:
    no se empareja solo. Pura."""
    if pieza and pieza.strip():
        return ("pieza", " ".join(pieza.split()).casefold(), (sku or "").strip())
    if ancho and alto:
        return ("medida", int(ancho), int(alto), clase or "")
    return None


class DeAntes(NamedTuple):
    """Un archivo del último envío decidido, para emparejar y arrastrar."""
    id: str
    clave: tuple | None
    veredicto: str | None


def emparejar(nuevos: list[tuple | None], base: list[DeAntes], elegidos: Mapping[int, str] | None = None) -> dict[int, str]:
    """Qué archivo de antes reemplaza cada archivo nuevo: {lugar en `nuevos`:
    id de antes}. `nuevos`: la clave de cada uno (ver `clave`).

    1. Lo que eligió la agencia en la pantalla (`elegidos`), si es de antes y
       nadie lo reemplazó ya. Puede ser uno aprobado: lo volvió a mandar a
       propósito y vuelve a revisión.
    2. Si no, por la clave, en orden: primero lo que tenía cambios (lo que se
       espera que mande), después lo que quedó sin decir y por último lo
       aprobado (si volvió a mandar una aprobada, es la siguiente de esa pieza
       y no un duplicado). Con varias de la misma pieza (tres cenefas A4), por
       el orden del envío.

    Cada archivo de antes se reemplaza una sola vez. `NINGUNO` en `elegidos`:
    la agencia dijo que ese no reemplaza a nada (no se empareja solo). Pura."""
    usados: set[str] = set()
    salida: dict[int, str] = {}
    salteados: set[int] = set()
    de_antes = {b.id for b in base}
    for lugar, elegido in (elegidos or {}).items():
        if elegido == NINGUNO:
            salteados.add(lugar)
        elif 0 <= lugar < len(nuevos) and elegido in de_antes and elegido not in usados:
            salida[lugar] = elegido
            usados.add(elegido)
    orden = (CAMBIOS, None, APROBADA)
    for lugar, k in enumerate(nuevos):
        if lugar in salida or lugar in salteados or k is None:
            continue
        for veredicto in orden:
            cand = next((b for b in base if b.id not in usados and b.clave == k and b.veredicto == veredicto), None)
            if cand is not None:
                salida[lugar] = cand.id
                usados.add(cand.id)
                break
    return salida


def para_arrastrar(base: list[DeAntes], reemplazados: Iterable[str]) -> list[str]:
    """Lo que pasa solo al envío nuevo: lo aprobado del último envío decidido
    que la agencia no volvió a mandar, en su orden. Lo que tenía cambios y no
    vino no se arrastra: sigue esperando su reemplazo (ver
    `esperan_reemplazo`). Pura."""
    fuera = set(reemplazados)
    return [b.id for b in base if b.veredicto == APROBADA and b.id not in fuera]


def esperan_reemplazo(base: list[DeAntes], reemplazados: Iterable[str]) -> list[str]:
    """Lo que tenía cambios y la agencia todavía no volvió a mandar. Pura."""
    fuera = set(reemplazados)
    return [b.id for b in base if b.veredicto == CAMBIOS and b.id not in fuera]


def origen(archivo_id: str, anterior_de: Mapping[str, str | None], arrastrado: Mapping[str, bool]) -> str:
    """El archivo que de verdad se subió: un arrastrado no tiene imágenes
    propias; se sigue su `anterior` hasta el que no es arrastrado. Pura."""
    actual = archivo_id
    for _ in range(_MAX_ESLABONES):
        if not arrastrado.get(actual):
            return actual
        siguiente = anterior_de.get(actual)
        if siguiente is None:
            return actual
        actual = siguiente
    return actual


def linaje(archivo_id: str, anterior_de: Mapping[str, str | None]) -> list[str]:
    """Todos los archivos de la misma pieza, del primero al último: se sube
    hasta el primero por `anterior` y se baja por todos los que lo siguen
    (también los de un envío que la agencia reemplazó antes de que lo
    revisaran, que cuelgan del mismo de antes). En el orden en que aparecen en
    `anterior_de` (el que trae quien llama: por fecha). Pura."""
    raiz = archivo_id
    for _ in range(_MAX_ESLABONES):
        arriba = anterior_de.get(raiz)
        if arriba is None or arriba not in anterior_de:
            break
        raiz = arriba
    hijos: dict[str, list[str]] = {}
    for hijo, padre in anterior_de.items():
        if padre is not None:
            hijos.setdefault(padre, []).append(hijo)
    vistos = {raiz}
    pendientes = [raiz]
    while pendientes and len(vistos) < _MAX_ESLABONES:
        for hijo in hijos.get(pendientes.pop(), []):
            if hijo not in vistos:
                vistos.add(hijo)
                pendientes.append(hijo)
    return [a for a in anterior_de if a in vistos]


def ultimo_veredicto(filas: Iterable[tuple[str, str]]) -> dict[str, str]:
    """{archivo: veredicto} con el último de cada uno (las filas, en orden). Pura."""
    salida: dict[str, str] = {}
    for archivo, veredicto in filas:
        salida[archivo] = veredicto
    return salida


# ---------------------------------------------------------------------------
# Lo que le llega a la agencia
# ---------------------------------------------------------------------------

class Resumen(NamedTuple):
    """Cómo quedó un envío revisado imagen por imagen."""
    mandados: int          # los que mandó en este envío
    aprobados: int         # de esos, aprobados
    cambios: int           # de esos, con cambios
    reabiertos: int        # de lo que venía aprobado, ahora con cambios
    aprobados_en_total: int
    total: int


def resumen(conjunto: Iterable[tuple[str, bool]], veredicto_de: Mapping[str, str]) -> Resumen:
    """`conjunto`: (archivo, arrastrado) de cada archivo del envío. Pura."""
    mandados = aprobados = cambios = reabiertos = aprobados_en_total = total = 0
    for archivo, arrastrado in conjunto:
        v = veredicto_de.get(archivo)
        total += 1
        if v == APROBADA:
            aprobados_en_total += 1
        if arrastrado:
            reabiertos += v == CAMBIOS
            continue
        mandados += 1
        aprobados += v == APROBADA
        cambios += v == CAMBIOS
    return Resumen(mandados, aprobados, cambios, reabiertos, aprobados_en_total, total)


def frase_del_resumen(r: Resumen) -> str:
    """«De los 4 que mandaste, 2 quedaron aprobados y 2 necesitan cambios.»,
    con lo que sigue para la agencia. La misma frase que la tarjeta
    (frontend/lib/calendario/veredictos.ts: fraseDelResumen). Pura."""
    def aprobados(n: int) -> str:
        return "quedó aprobado" if n == 1 else "quedaron aprobados"

    def necesitan(n: int) -> str:
        return "necesita cambios" if n == 1 else "necesitan cambios"

    n, a, c = r.mandados, r.aprobados, r.cambios
    partes: list[str] = []
    if n == 0:
        pass
    elif c == 0:
        partes.append("Lo que mandaste quedó aprobado." if n == 1 else f"Los {n} que mandaste quedaron aprobados.")
    elif a == 0:
        partes.append("Lo que mandaste necesita cambios." if n == 1 else f"Los {n} que mandaste necesitan cambios.")
    else:
        partes.append(f"De los {n} que mandaste, {a} {aprobados(a)} y {c} {necesitan(c)}.")
    if r.reabiertos:
        partes.append(f"De lo que ya estaba aprobado, {r.reabiertos} {necesitan(r.reabiertos)}.")
    por_mandar = c + r.reabiertos
    if por_mandar:
        if r.aprobados_en_total:
            partes.append("Solo hace falta volver a mandar " + ("ese" if por_mandar == 1 else f"esos {por_mandar}")
                          + ": lo aprobado queda como está.")
        else:
            partes.append("Te toca corregir" + ("lo" if por_mandar == 1 else "los") + " y volver a mandar"
                          + ("lo." if por_mandar == 1 else "los."))
    if r.total > r.mandados and r.aprobados_en_total:
        partes.append(f"Por ahora hay 1 aprobado de {r.total}." if r.aprobados_en_total == 1
                      else f"Ya van {r.aprobados_en_total} de {r.total} aprobados.")
    return " ".join(partes)


def mensaje_de_veredictos(quien: str, tarea: str, r: Resumen, *, sigue: str | None = None) -> str:
    """El aviso a quienes la hacen cuando la revisaron imagen por imagen:
    «Lucía revisó «Tienda Checks»: de los 4 que mandaste, 2 quedaron
    aprobados y 2 necesitan cambios. Solo hace falta volver a mandar esos 2:
    lo aprobado queda como está.» `sigue`: lo que va después («Seguí con lo
    que falta.»). Pura."""
    frase = frase_del_resumen(r)
    if frase:
        frase = frase[0].lower() + frase[1:]
    texto = f"{quien} revisó «{tarea}»: {frase}" if frase else f"{quien} revisó «{tarea}»."
    if sigue:
        texto += f" {sigue}"
    return texto if len(texto) <= 700 else texto[:699].rstrip() + "…"
