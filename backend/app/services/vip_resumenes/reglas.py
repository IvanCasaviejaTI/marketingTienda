"""Las reglas del negocio y los umbrales de la etapa 2 de Clientes VIP.

Son provisorias: las decide Emilia (salvo las de la especificación y el largo de las listas). Entran en la
huella de cada mes (`huella_de_reglas`), así que cambiar cualquiera rearma todos los meses solo, en la próxima
revisión. La pantalla las muestra en Definiciones con estos mismos valores (vienen en el informe, `reglas`).
Puro: sin base, sin configuración y sin numpy.
"""
from __future__ import annotations

import hashlib
import json

from app.services.clientes_vip_persona import EDAD_MAXIMA, EDAD_MINIMA, SEXOS, TRAMOS
from app.services.clientes_vip_reglas import SEGMENTOS, clave

# La versión del cálculo: subirla rearma todos los meses (después de publicar, en la revisión de cada hora).
# 2 (etapa 3, 21/12/2026): el perfil de cada cliente en cada mes y el cubo del filtro general.
# 3 (revisión de la etapa 3, 22/12/2026): el perfil es de los que compraron en los 15 meses (los de la lista) y quien
# no compró en los 12 tiene igual su canal y su sucursal (de los 15): así los grupos suman el total.
# 4 (etapa 5, 22/12/2026): los días, el margen por artículo, los estados mes a mes y las oportunidades de cada cliente.
# 5 (etapa 6, 22/12/2026): el perfil suma el sexo y el tramo de edad de cada cliente, el cubo una tajada por persona
# (sexo × tramo) y la marca propia «Sin dato» se completa con el catálogo de marca propia (vip_articulo_marca).
# 6 (Ivan, 28/12/2026: «no los dejes fuera, dejalos adentro»): el perfil y el cubo de cada mes son de TODOS los clientes
# cargados hasta ese mes (los de la lista de clientes), también quien compró por última vez hace más de 15 meses: queda
# «Perdido» (nunca «Sin datos»), sin compras en 12 meses, con el canal y la sucursal de lo que compró en los 24 meses
# (a quien compró en los 15 no se le mueven: el respaldo va por escalones, 12 → 15 → 24).
VERSION = 6

# El tipo de cliente: el grupo con más venta en 12 meses tiene que pasar este peso; si no, «Mixto». (Emilia)
UMBRAL_TIPO = 0.50
# «Casi todos los meses»: 10 de los últimos 12. (La especificación.)
MESES_REGULAR = 10
# La alerta: subcategorías que compran «casi todos los meses» al menos esta parte de los VIP que compraron. (Emilia)
UMBRAL_ALERTA = 0.30
# Y se enciende con esta caída de compradores contra el mismo mes del año anterior, en %. (Emilia)
CAIDA_ALERTA = -3.0
# La parte de la variación (aporte / variación total) se muestra solo si la variación pasa este peso de la base.
PARTE_MINIMA_DE_LA_VARIACION = 0.005
# Un aviso en la calidad si la barra «Diferencia con el total del mes» pasa este peso de la base.
DIFERENCIA_MAXIMA = 0.005
# «Puede haber cambiado la lista VIP»: si los que entraron o salieron entre los dos años pasan esta parte.
LISTA_DISTINTA = 0.10
# Una categoría que vino en uno solo de los dos archivos que se comparan y pesa esto o más de la venta del mes en
# que vino no es venta perdida ni ganada (faltó en el archivo o cambió de nombre): va aparte en la cascada. Es la
# misma regla y el mismo peso que la etapa 1 (clientes_vip_gestion.PESO_MINIMO, `faltantes` y `sin_comparar`):
# así los aportes de la cascada son los de «Por categoría».
PESO_NO_VINO = 0.005

# El perfil de cada cliente en cada mes (etapa 3, el filtro general). Se calcula una sola vez, acá, y la lista, la
# ficha y el filtro leen eso: así un 50,4% online no da Ecommerce en un lado y Salón en el otro.
# Canal principal: Ecommerce si más de esta parte de su compra de 12 meses fue online (más de la mitad). (El plan.)
UMBRAL_ECOMMERCE = 0.50
# Quintil de gasto: por la venta de 12 meses, entre los que compraron en esos 12 meses (5 = el 20% que más gasta).
# Los que no compraron en esos 12 meses van en el 0 («Sin compras en 12 meses»), que también se puede elegir.
QUINTILES = 5
# Quiénes entran en el perfil (y en el filtro) del mes T: todos los clientes cargados hasta T (con alguna fila en
# vip_cliente_mes de T o de antes), menos las cuentas excluidas. Es la misma regla que la lista de clientes
# (`clientes_vip.recalcular`, que arma la foto del último mes con todos los clientes cargados): así «Sobre N de M
# clientes VIP» habla del mismo total que el tablero y la lista. Nadie sale de la lista por dejar de comprar (Ivan,
# 28/12/2026). Ojo con las cuentas excluidas (hoy ninguna): la lista no las saca; cuando haya alguna, los dos totales
# van a diferir en esas cuentas hasta que se decida si también salen de la lista.
# El estado de cada uno se mira con su historia de estos meses hasta T, como en la foto de la lista
# (clientes_vip.VENTANA_MESES; una prueba controla que sean iguales). Quien no tiene filas en esos meses está «Perdido».
VENTANA_ESTADO = 15
# A quien no compró en los 12 meses, el canal, la parte online y la sucursal le salen de lo que compró en estos 15
# (como desde la revisión del 22/12/2026) y, si tampoco compró ahí, de lo que compró en los meses que lee el informe del
# mes (VENTANA_MESES, abajo: 24): así no dependen de qué otros meses leyó la corrida. Si tampoco compró ahí, queda sin
# canal y sin sucursal (su venta del mes, del anterior y de hace un año es 0).

# El largo de las listas. (El equipo.)
TOP_ARTICULOS = 15
TOP_NUEVOS = 30
TOP_ALERTA = 40
TOP_SUBCATEGORIAS_DEJADAS = 30
TOP_DONDE = 200
# «¿Cambio de código?»: un nuevo y un dejado de la misma subcategoría con nombres así de parecidos (rapidfuzz).
PARECIDO_CODIGO = 90

# Los meses que se miran.
VENTANA_MESES = 24          # lo que usa cada mes: la serie de la alerta y el tipo del año anterior
MESES_CON_INFORME = 24      # los meses con informe: los últimos 24 (los del selector)
RETENCION_CORTES = 36       # los meses con «corte» para bajar a artículo
MAX_MESES_SUBCATEGORIA = 31  # el navegador guarda los meses de cliente×subcategoría en 31 bits

GRUPOS = ["Frescos", "Rotisería", "Almacén y limpieza", "Electro y no alimentos"]
SIN_GRUPO = "Sin grupo"
MIXTO, SIN_COMPRAS = "Mixto", "Sin compras"
TIPOS = GRUPOS + [MIXTO, SIN_COMPRAS]
SIN_DATOS = "Sin datos"
ESTADOS = list(SEGMENTOS) + [SIN_DATOS]

# El grupo de cada categoría (Emilia): primero el diccionario exacto (clave de la categoría → grupo), después
# las palabras del nombre (sin tildes, en mayúsculas). La que no entra en ninguno queda «Sin grupo» y se lista.
GRUPO_DE_CATEGORIA: dict[str, str] = {}
PALABRAS_GRUPO: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Rotisería", ("ROTISER", "COMIDAS PREPARADAS", "PLATOS PREPARADOS")),
    ("Frescos", ("FRUTA", "VERDURA", "CARNIC", "CARNE", "POLLO", "PESCAD", "FIAMBR", "QUESO", "LACTEO",
                 "PANADER", "PASTAS FRESCAS", "HUEVO", "FRESCO", "CHARCUT")),
    ("Electro y no alimentos", ("ELECTRO", "BAZAR", "TEXTIL", "HOGAR", "JUGUET", "LIBRER", "JARDIN", "FERRETER",
                                "AUTOMOT", "DEPORT", "TECNOLOG", "ROPA", "CALZADO", "FARMACIA", "OPTICA")),
    ("Almacén y limpieza", ("ALMACEN", "BEBIDA", "LIMPIEZA", "PERFUMER", "CONGELAD", "MASCOTA", "DESAYUNO",
                            "GOLOSINA", "SNACK", "BEBE", "VINO", "DIETETIC", "HELADO", "CERVEZA", "ACEITE",
                            "CONSERVA", "CEREAL", "INFUSION", "HIGIENE", "PAPEL")),
)

# Qué hacer con los que dejaron o descubrieron una categoría: un texto por grupo y, si Emilia lo escribe, uno
# por categoría (clave de la categoría → texto). {categoria} se cambia por el nombre.
ACCION_POR_GRUPO = {
    "Frescos": "Degustación o cupón de {categoria} en la próxima compra.",
    "Rotisería": "Combo o cupón de {categoria} para el fin de semana.",
    "Almacén y limpieza": "Cupón de {categoria} o recordatorio en la próxima compra online.",
    "Electro y no alimentos": "Oferta puntual de {categoria} con financiación o envío sin cargo.",
    SIN_GRUPO: "Recordatorio de {categoria} en la próxima compra.",
}
ACCION_POR_CATEGORIA: dict[str, str] = {}


# ---------------------------------------------------------------------------
# La etapa 5 (22/12/2026): días y canal, margen por artículo, oportunidades, ofertas y estados
# ---------------------------------------------------------------------------
# Quien pasa lo que falta y dónde se sube (el «Acá va» de cada bloque).
QUIEN = "Fidelidad"
# Los tramos del mes (día desde, día hasta; 31 es «hasta fin de mes»).
TRAMOS = ((1, 5), (6, 10), (11, 15), (16, 20), (21, 25), (26, 31))
# Un precio por unidad que salta más que esto entre los dos meses: posible cambio de presentación (se marca).
SALTO_DE_PRECIO = 0.50
# Los artículos que más sumaron o restaron por precio y por costo.
TOP_MARGEN = 15
# Vecinos por perfil de compra: cuántos, y el tamaño de los bloques en que se calcula la distancia.
VECINOS = 30
BLOQUE_VECINOS = 256
# «Compra de menos»: la categoría la compra al menos esta parte de sus parecidos…
PARTE_PARECIDOS = 0.50
# …y el cliente no la compró o compró menos que esta parte de la mediana de los parecidos que la compran.
PARTE_DE_LA_MEDIANA = 0.25
# El techo: P75 y P90 del gasto mensual de la celda tipo × canal × sucursal (si tiene menos de esto, sube).
TECHO_MINIMO_CELDA = 30
TECHO_PERCENTILES = (75, 90)
# Primera compra en una categoría: ya compraba en al menos estos meses de los 12 anteriores (no es un cliente nuevo).
MESES_ESTABLECIDO = 6
# Se vuelve a comprar en los 3 meses siguientes.
MESES_RETENCION = 3
# Puentes: mínimo de clientes que entraron con esa subcategoría, lift mínimo y cuántos por categoría.
PUENTE_MINIMO = 20
PUENTE_LIFT = 1.3
TOP_PUENTES = 5
# «Volver»: la compró en al menos estos meses de T−11..T−3 y nada en T−2..T.
MESES_PARA_VOLVER = 3
# La confianza: se prueba hacia atrás desde este mes antes, y una banda con menos de esto usa la tasa del tipo.
MESES_PRUEBA_ATRAS = 3
MINIMO_BANDA = 30
CONFIANZA_ALTA = 0.40
CONFIANZA_MEDIA = 0.20
# Estados mes a mes: cuántas matrices mensuales forman P y cuántos meses se prueban hacia atrás.
MATRICES = 12
PRUEBA_ESTADOS = 6
# Oportunidades: se arman para el último mes; quedan el último y los 2 anteriores.
MESES_OPORTUNIDAD = 3


def aca_va(texto: str, falta: str, como: str) -> dict:
    """Lo que espera un dato: qué falta, quién lo pasa y dónde se sube (la pantalla lo muestra como «Acá va»)."""
    return {"aca_va": texto, "falta": falta, "quien": QUIEN, "como": como}


def huella_de_la_etapa5() -> list:
    """Los umbrales de la etapa 5 (entran en la huella de todos los meses)."""
    return [TRAMOS, SALTO_DE_PRECIO, TOP_MARGEN, VECINOS, BLOQUE_VECINOS, PARTE_PARECIDOS, PARTE_DE_LA_MEDIANA,
            TECHO_MINIMO_CELDA, TECHO_PERCENTILES, MESES_ESTABLECIDO, MESES_RETENCION, PUENTE_MINIMO, PUENTE_LIFT,
            TOP_PUENTES, MESES_PARA_VOLVER, MESES_PRUEBA_ATRAS, MINIMO_BANDA, CONFIANZA_ALTA, CONFIANZA_MEDIA, MATRICES,
            PRUEBA_ESTADOS, MESES_OPORTUNIDAD]


def grupo_de(clave_categoria: str) -> str:
    """El grupo de una categoría, por su clave (`clientes_vip_reglas.clave`)."""
    if clave_categoria in GRUPO_DE_CATEGORIA:
        return GRUPO_DE_CATEGORIA[clave_categoria]
    for grupo, palabras in PALABRAS_GRUPO:
        if any(p in clave_categoria for p in palabras):
            return grupo
    return SIN_GRUPO


def accion_de(clave_categoria: str, nombre: str) -> str:
    texto = ACCION_POR_CATEGORIA.get(clave_categoria) or ACCION_POR_GRUPO[grupo_de(clave_categoria)]
    return texto.replace("{categoria}", nombre)


def reglas_para_la_pantalla(nombres_sin_grupo: list[str]) -> dict:
    """Lo que la pantalla muestra en Definiciones, con estos mismos valores."""
    return {
        "umbral_tipo": UMBRAL_TIPO, "meses_regular": MESES_REGULAR, "umbral_alerta": UMBRAL_ALERTA,
        "caida_alerta": CAIDA_ALERTA, "parte_minima_de_la_variacion": PARTE_MINIMA_DE_LA_VARIACION,
        "peso_no_vino": PESO_NO_VINO,
        "grupos": {k: v for k, v in sorted(GRUPO_DE_CATEGORIA.items())},
        "palabras_grupo": {g: list(p) for g, p in PALABRAS_GRUPO},
        "sin_grupo": sorted(nombres_sin_grupo),
        "acciones": dict(ACCION_POR_GRUPO), "acciones_por_categoria": dict(ACCION_POR_CATEGORIA),
        "top_articulos": TOP_ARTICULOS, "top_nuevos": TOP_NUEVOS, "top_alerta": TOP_ALERTA,
        "parecido_codigo": PARECIDO_CODIGO, "umbral_ecommerce": UMBRAL_ECOMMERCE, "quintiles": QUINTILES,
    }


def huella_de_reglas() -> str:
    """Todo lo de arriba que cambia un informe. Si cambia, cambia la huella de todos los meses."""
    datos = [VERSION, UMBRAL_TIPO, MESES_REGULAR, UMBRAL_ALERTA, CAIDA_ALERTA, PARTE_MINIMA_DE_LA_VARIACION,
             DIFERENCIA_MAXIMA, LISTA_DISTINTA, PESO_NO_VINO, TOP_ARTICULOS, TOP_NUEVOS, TOP_ALERTA, TOP_SUBCATEGORIAS_DEJADAS,
             PARECIDO_CODIGO, VENTANA_MESES, MESES_CON_INFORME, RETENCION_CORTES, MAX_MESES_SUBCATEGORIA,
             UMBRAL_ECOMMERCE, QUINTILES, VENTANA_ESTADO,
             sorted(GRUPO_DE_CATEGORIA.items()), [[g, list(p)] for g, p in PALABRAS_GRUPO],
             sorted(ACCION_POR_GRUPO.items()), sorted(ACCION_POR_CATEGORIA.items()), clave("Prueba Á=b"),
             huella_de_la_etapa5(),
             # Etapa 6: los tramos de edad y los sexos (cambiarlos rearma los perfiles y los cubos).
             [list(t) for t in TRAMOS], SEXOS, EDAD_MINIMA, EDAD_MAXIMA]
    return hashlib.sha256(json.dumps(datos, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
