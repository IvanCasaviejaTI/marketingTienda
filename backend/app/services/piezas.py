"""Qué pieza del pedido es cada imagen de un envío (02/12/2026).

Es el espejo de frontend/lib/calendario/piezas.ts: el mismo reparto con el que
la pantalla dice, desde el 21/11/2026, qué piezas del pedido no van en un
envío. Desde el 02/12/2026 sirve además para ponerle nombre a cada archivo que
sube la agencia (Ivan: «los nombres de los archivos deben ser descriptivos
realmente de lo que son esos banners: automáticamente tenés que crearle las
medidas, asignarlo al tamaño que dé y ponerle el nombre del tipo de banner»):
la pantalla muestra el nombre mientras se arma el envío, y el servidor lo
vuelve a calcular con sus propias medidas (manda él), con esta copia. Si
cambia una, cambia la otra: las dos pruebas leen los mismos casos
(frontend/lib/calendario/nombres-casos.json).

Las piezas son las de `tipos_de_tarea.piezas_del_pedido`: {nombre, ancho,
alto, proporcion}. Las medidas, (ancho, alto) en px; None en una imagen que no
se pudo medir (no cubre nada).

Puro (sin base) a propósito: se prueba en tests/test_nombres_de_archivos.py.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

Medidas = tuple[int, int]

# Cuánto puede variar la proporción de una imagen para cubrir una pieza: 2 %.
TOLERANCIA_PROPORCION = 0.02
# Cuánto puede diferir, de ancho y de alto, una imagen que mide exacto lo
# pedido: 2 px.
TOLERANCIA_EXACTA = 2


def cubre(imagen: Medidas | None, pieza: Mapping) -> bool:
    """Si una imagen sirve para esa pieza: la misma proporción (±2 %) y no más
    chica que la medida pedida (una @2x vale). De las de proporción (redes),
    solo la proporción. Pura."""
    if imagen is None:
        return False
    ancho, alto = imagen
    if not (ancho > 0 and alto > 0 and pieza["ancho"] > 0 and pieza["alto"] > 0):
        return False
    relacion = (ancho / alto) / (pieza["ancho"] / pieza["alto"])
    if abs(relacion - 1) > TOLERANCIA_PROPORCION:
        return False
    return bool(pieza.get("proporcion")) or (ancho >= pieza["ancho"] and alto >= pieza["alto"])


def es_exacta(imagen: Medidas | None, pieza: Mapping) -> bool:
    """Si una imagen mide exacto lo que pide la pieza (±2 px de ancho y de
    alto). De las de proporción no hay medida exacta. Pura."""
    if imagen is None or pieza.get("proporcion"):
        return False
    return abs(imagen[0] - pieza["ancho"]) <= TOLERANCIA_EXACTA and abs(imagen[1] - pieza["alto"]) <= TOLERANCIA_EXACTA


def _repartir(piezas: Sequence[Mapping], medidas: Sequence[Medidas | None]) -> list[int | None]:
    """El reparto de costo mínimo de piezas.ts (`piezasQueFaltan`), paso por
    paso igual (Bellman-Ford sobre la misma red, en el mismo orden): la pieza
    que le toca a cada imagen, o None. Primero cubrir más piezas, después más
    exactas (±2 px) y después el orden del pedido."""
    n = len(piezas)
    # Los nodos: 0 es la fuente; de 1 a n, las piezas; de n+1 a n+m, las
    # imágenes; el último, el sumidero. Cada arista: [a, lugar, costo, vuelta].
    fuente = 0
    sumidero = n + len(medidas) + 1
    red: list[list[list[int]]] = [[] for _ in range(sumidero + 1)]

    def unir(de: int, a: int, costo: int) -> None:
        red[de].append([a, 1, costo, len(red[a])])
        red[a].append([de, 0, -costo, len(red[de]) - 1])

    # Una exacta vale más que n + (n-1) + … + 1: la suma de las preferencias por el orden.
    exacta = n * (n + 1) // 2 + 1
    for p, pieza in enumerate(piezas):
        unir(fuente, 1 + p, 0)
        for i, imagen in enumerate(medidas):
            if cubre(imagen, pieza):
                unir(1 + p, 1 + n + i, -((exacta if es_exacta(imagen, pieza) else 0) + (n - p)))
    for i in range(len(medidas)):
        unir(1 + n + i, sumidero, 0)

    infinito = float("inf")
    while True:
        costo: list[float] = [infinito] * len(red)
        llega_de: list[tuple[int, int] | None] = [None] * len(red)
        costo[fuente] = 0
        vuelta, cambio = 0, True
        while cambio and vuelta < len(red):
            cambio = False
            for u, aristas in enumerate(red):
                if costo[u] == infinito:
                    continue
                for k, e in enumerate(aristas):
                    if e[1] > 0 and costo[u] + e[2] < costo[e[0]]:
                        costo[e[0]] = costo[u] + e[2]
                        llega_de[e[0]] = (u, k)
                        cambio = True
            vuelta += 1
        if costo[sumidero] == infinito:
            break
        v = sumidero
        while v != fuente:
            u, k = llega_de[v]  # type: ignore[misc]
            e = red[u][k]
            e[1] -= 1
            red[v][e[3]][1] += 1
            v = u

    # De cada pieza, la arista a una imagen que se usó (quedó sin lugar).
    asignadas: list[int | None] = [None] * len(medidas)
    for p in range(n):
        for a, lugar, _, _ in red[1 + p]:
            if n < a <= n + len(medidas) and lugar == 0:
                asignadas[a - 1 - n] = p
    return asignadas


def asignar_piezas(
    piezas: Sequence[Mapping], medidas: Sequence[Medidas | None], elegidas: Mapping[int, int] | None = None,
) -> list[int | None]:
    """La pieza que le toca a cada imagen (su lugar en `piezas`), o None si no
    le toca ninguna: el mismo reparto que dice qué falta.

    `elegidas` (imagen -> pieza) es lo que eligió la persona en «¿Qué pieza
    es?»: se fija primero, solo si la imagen cubre esa pieza y nadie la tomó
    antes (en el orden de las imágenes), y el resto se reparte como siempre.
    Una elección que no cubre se ignora: no es un error. Pura."""
    asignadas: list[int | None] = [None] * len(medidas)
    tomadas: set[int] = set()
    for i, p in sorted((elegidas or {}).items()):
        if 0 <= i < len(medidas) and 0 <= p < len(piezas) and p not in tomadas and cubre(medidas[i], piezas[p]):
            asignadas[i] = p
            tomadas.add(p)
    libres = [p for p in range(len(piezas)) if p not in tomadas]
    sueltas = [i for i in range(len(medidas)) if asignadas[i] is None]
    reparto = _repartir([piezas[p] for p in libres], [medidas[i] for i in sueltas])
    for j, i in enumerate(sueltas):
        if reparto[j] is not None:
            asignadas[i] = libres[reparto[j]]
    return asignadas


def candidatas(imagen: Medidas | None, piezas: Sequence[Mapping]) -> list[int]:
    """Las piezas que puede ser una imagen (su lugar en `piezas`), en el orden
    del pedido: si mide exacto alguna (±2 px), solo esas; si no, todas las que
    cubre. Con dos o más, la imagen es ambigua y la persona elige («¿Qué pieza
    es?»): pasa seguido, porque Header, Slider y Bases y condiciones miden los
    tres 640×260 en mobile, y Foto receta y Foto producto, 1200×900. Una de
    412×157 no lo es: cubre el Carrito, pero mide exacto el Checkout. Pura."""
    cubiertas = [p for p, pieza in enumerate(piezas) if cubre(imagen, pieza)]
    exactas = [p for p in cubiertas if es_exacta(imagen, piezas[p])]
    return exactas or cubiertas


def piezas_que_faltan(piezas: Sequence[Mapping], medidas: Sequence[Medidas | None]) -> list[Mapping]:
    """Las piezas del pedido que no cubre ninguna imagen, en el orden del
    pedido (lo mismo que `piezasQueFaltan` de la pantalla). Pura."""
    usadas = {p for p in asignar_piezas(piezas, medidas) if p is not None}
    return [pieza for p, pieza in enumerate(piezas) if p not in usadas]
