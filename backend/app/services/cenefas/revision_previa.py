"""Revision del Excel ANTES de generar la cenefa.

`validation_engine` mira fila por fila: a este producto le falta el precio, a
aquel la descripcion. Esto mira el ARCHIVO ENTERO contra la plantilla elegida,
que es donde estan los errores que arruinan una corrida completa y que fila
por fila no se ven.

El caso que motivo esto: un listado con la columna llamada "Precio Anterior"
en vez de "precioRegular". Fila por fila no hay nada raro --ninguna tiene el
dato-- y sin embargo las 10 cenefas salen sin precio. Visto desde arriba es
obvio: hay una columna que el motor no reconocio y una variable que quedo
vacia en el 100% de las filas.

NUNCA bloquea. Avisa y la persona decide: hay casos donde el que sabe es el
que esta mirando y la revision se equivoca (una campana donde el precio
regular no va a proposito, por ejemplo).

Cada hallazgo trae:
    nivel      "alto" (va a salir roto) | "medio" (revisar) | "info"
    titulo     una linea, lo que pasa
    detalle    el dato concreto: que columna, cuantas filas
    sugerencia que hacer, en imperativo y concreto
"""
from __future__ import annotations

import difflib
from typing import Any

from app.services.cenefas.variables import (
    CANONICAL_VARS,
    DECIMAL_OF,
    INTERNAL_SET,
    PRICE_VARS,
    resolve,
)

# Variables sin las que una cenefa no se sostiene. Si alguna queda vacia en
# TODAS las filas, es casi seguro un problema de la columna y no del dato.
_IMPRESCINDIBLES = ("codigo", "descripcion", "precioOferta")

# Columnas del export de gestion que se ignoran a proposito: no son variables,
# el Convertidor ya las interpreta, y avisar por ellas seria solo ruido.
_IGNORADAS = {
    "moneda", "seccion", "nrooferta", "nombrearticulo", "proveedor", "usuario",
    "rol", "comprador", "oferta", "ofertadet", "descuentoprov", "descuentoprovdet",
    "forecastuni", "exhibicion", "objetivo", "destacadomailing", "aporte",
    "descripcionweb", "comentarios", "comentarios2", "categoria", "subcategoria",
}

# Como suele llamarse cada variable cuando NO se llama como debe. Se consulta
# antes que el parecido por letras, que se equivoca feo: "Precio Anterior" se
# parece tanto a "precioRegular" como a "precioBanco", y difflib elegia el
# segundo. Esto no hace que la columna funcione --para eso hay que renombrarla
# igual-- solo sirve para sugerir bien.
_SINONIMOS: dict[str, str] = {
    "precioanterior":   "precioRegular",
    "preciosanterior":  "precioRegular",
    "precioant":        "precioRegular",
    "precioregular":    "precioRegular",
    "pvpregular":       "precioRegular",
    "regular":          "precioRegular",
    "anterior":         "precioRegular",
    "precio":           "precioOferta",
    "preciooferta":     "precioOferta",
    "pvpoferta":        "precioOferta",
    "preciofinal":      "precioOferta",
    "oferta":           "precioOferta",
    "sku":              "codigo",
    "codigoarticulo":   "codigo",
    "codigosku":        "codigo",
    "articulo":         "descripcion",
    "producto":         "descripcion",
    "nombre":           "descripcion",
    "detalle":          "descripcion",
    "vigencia":         "vigencia",
    "validez":          "vigencia",
    "periodo":          "vigencia",
    "legal":            "legales",
    "legales":          "legales",
    "aclaracion":       "aclaracionUno",
    "mecanica":         "mecanica",
    "tipooferta":       "tipoOferta",
    "banco":            "banco",
}


def _norm(t: str) -> str:
    import re
    import unicodedata
    s = unicodedata.normalize("NFD", str(t)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def _parecida(nombre: str) -> str | None:
    """Qué variable quiso ser este encabezado, si se puede saber.

    Primero la tabla de sinónimos, que es la que sabe que "Precio Anterior" es
    precioRegular. Recién si no está ahí se busca por parecido de letras, y con
    un corte alto: una sugerencia equivocada es peor que ninguna.
    """
    objetivo = _norm(nombre)
    if not objetivo:
        return None
    if objetivo in _SINONIMOS:
        return _SINONIMOS[objetivo]
    candidatas = {_norm(v): v for v in CANONICAL_VARS}
    cerca = difflib.get_close_matches(objetivo, candidatas, n=1, cutoff=0.85)
    return candidatas[cerca[0]] if cerca else None


# Columnas que trae el listado de gestión tal como sale (el que lee el
# Convertidor de Excel) y que el generador no usa: NOMBREARTICULO, PRECIO...
_COLUMNAS_DE_GESTION = {"nombrearticulo", "precio", "precioant", "ofertadet", "descripcionweb"}


def listado_sin_convertir(headers: list[str], productos: list[dict[str, Any]]) -> str | None:
    """Si el Excel es el listado de gestión subido directo al generador, sin
    pasar por el Convertidor, el motivo para frenar; None si no.

    Pasó el 24/11/2026 (Valentina, "Listado - mailing diciembre"): el
    generador entendía solo CODIGO y dibujaba 1013 cenefas con el código, el
    "$" y la vigencia, nada más. La revisión avisaba, pero sugería renombrar
    columnas, que no es la solución: el Convertidor es el que arma las
    descripciones y separa los precios. Se frena solo si trae columnas de
    gestión Y ninguna fila tiene ni descripción ni precio de oferta. Pura."""
    if not productos:
        return None
    propias = {_norm(h) for h in headers if h}
    if "nombrearticulo" not in propias or len(propias & _COLUMNAS_DE_GESTION) < 2:
        return None
    if any(str(p.get("descripcion") or "").strip() or str(p.get("precioOferta") or "").strip() for p in productos):
        return None
    n = len(productos)
    return (
        "Este Excel es el listado de gestión, sin pasar por el Convertidor. Así como está, "
        f"{'la cenefa saldría' if n == 1 else f'las {n} cenefas saldrían'} solo con el código. "
        "Primero subilo en Materiales → Convertidor de Excel: ahí se arman las descripciones y los precios. "
        "Después descargá el Excel para cenefas que te da y subí ese acá."
    )


def revisar(
    headers: list[str],
    productos: list[dict[str, Any]],
    variables_plantilla: set[str] | None = None,
) -> list[dict[str, str]]:
    """Revisa el Excel ya leido contra la plantilla elegida.

    `headers` son los encabezados crudos del Excel, `productos` lo que el
    motor entendio, y `variables_plantilla` las variables que la plantilla
    tiene cuadro para imprimir (None si no se sabe cual se va a usar).
    """
    hallazgos: list[dict[str, str]] = []
    n = len(productos)
    if not n:
        return hallazgos

    # ── 1. Columnas que el motor no reconocio ────────────────────────────
    for h in headers:
        crudo = str(h or "").strip()
        if not crudo or resolve(crudo) or _norm(crudo) in _IGNORADAS:
            continue
        parecida = _parecida(crudo)
        hallazgos.append({
            "nivel":      "medio" if not parecida else "alto",
            "tipo":       "columna_no_reconocida",
            "titulo":     f'La columna «{crudo}» no se usa',
            "detalle":    "El motor no la reconoce como ninguna de las variables, "
                          "así que su contenido no llega a la cenefa.",
            "sugerencia": (f'Si es esa, renombrala a «{parecida}».' if parecida
                           else "Si tiene que salir en el cartel, renombrala con el "
                                "nombre exacto de la variable."),
            # Los mismos datos, sin prosa: es de acá que aprende el agente.
            "detalle_datos": {"columna": crudo, "variable": parecida},
        })

    # ── 2. Variables clave vacias en TODAS las filas ─────────────────────
    for var in _IMPRESCINDIBLES:
        con_dato = sum(1 for p in productos if str(p.get(var, "") or "").strip())
        if con_dato:
            continue
        # ¿Hay una columna que se le parece y no se reconocio? Ahí está la causa.
        culpable = next(
            (str(h).strip() for h in headers
             if str(h or "").strip() and not resolve(str(h).strip())
             and _parecida(str(h).strip()) == var),
            None,
        )
        hallazgos.append({
            "nivel":      "alto",
            "tipo":       "variable_vacia",
            "titulo":     f'Las {n} cenefas van a salir sin {var}',
            "detalle":    (f'Ninguna de las {n} filas tiene {var}.'
                           + (f' La columna «{culpable}» parece ser esa.' if culpable else "")),
            "sugerencia": (f'Renombrá la columna «{culpable}» a «{var}».' if culpable
                           else f'Agregá una columna llamada «{var}».'),
            "detalle_datos": {"columna": culpable, "variable": var},
        })

    # ── 3. Datos que la plantilla no tiene donde imprimir ────────────────
    if variables_plantilla is not None:
        for var in CANONICAL_VARS:
            if var in variables_plantilla or var in INTERNAL_SET:
                continue
            con_dato = sum(1 for p in productos if str(p.get(var, "") or "").strip())
            if not con_dato:
                continue
            # El decimal viaja con su precio: si el precio no se imprime, que el
            # decimal tampoco es esperable y avisar por los dos es ruido.
            if var in DECIMAL_OF.values():
                continue
            # unidadMoneda viene llena en el 100% de las filas (el Convertidor
            # la escribe siempre), y varios mundos traen el "$" impreso en el
            # diseño en vez del cuadro <<unidadMoneda>>. Avisar acá sería un
            # aviso permanente en cada corrida de esos mundos.
            if var == "unidadMoneda":
                continue
            hallazgos.append({
                "nivel":      "medio",
                "tipo":       "dato_sin_cuadro",
                "titulo":     f'«{var}» tiene datos pero no se va a imprimir',
                "detalle":    f'{con_dato} de {n} filas traen {var}, y esta plantilla '
                              f'no tiene un cuadro <<{var}>>.',
                "sugerencia": f'Agregá el cuadro <<{var}>> al PPTX, o ignoralo si '
                              f'en esta cenefa no va.',
            })

        # Al revés: cuadros de la plantilla que van a quedar vacíos.
        #
        # Va en UNA sola línea y como "info", no uno por variable: casi todas
        # las plantillas tienen cuadros opcionales que este listado no llena, y
        # eso es lo normal, no un problema. Separados eran cuatro avisos de ocho
        # para un archivo perfecto -- y una revisión que avisa de más se
        # empieza a ignorar entera, incluidos los avisos que sí importan.
        #
        # Lo ya reportado como "las N cenefas van a salir sin X" no se repite:
        # es el mismo problema contado de otra forma.
        ya_dicho = {h["titulo"].rsplit(" ", 1)[-1] for h in hallazgos
                    if h["tipo"] == "variable_vacia"}
        vacios = [
            var for var in sorted(variables_plantilla - INTERNAL_SET)
            if var in CANONICAL_VARS and var not in ya_dicho
            and var not in DECIMAL_OF.values()
            and not any(str(p.get(var, "") or "").strip() for p in productos)
        ]
        if vacios:
            hallazgos.append({
                "nivel":      "info",
                "tipo":       "cuadro_sin_dato",
                "titulo":     (f'{len(vacios)} cuadros de la plantilla van a quedar vacíos'
                               if len(vacios) > 1
                               else f'El cuadro <<{vacios[0]}>> va a quedar vacío'),
                "detalle":    "La plantilla los tiene pero el Excel no trae esas columnas: "
                              + ", ".join(vacios) + ".",
                "sugerencia": "Si alguno tiene que salir, agregá esa columna al Excel. "
                              "Si no, está bien así: ningún cuadro es obligatorio.",
            })

    # ── 4. Precios que quedaron como texto ───────────────────────────────
    # Un precio que no es un numero se imprime tal cual. A veces es correcto
    # --"2x1" en una mecanica M x N ocupa el cuadro del precio a proposito--
    # pero cuando pasa en una sola fila suelta suele ser un dato sucio.
    for var in PRICE_VARS:
        raros = [
            (i, str(p.get(var, "")).strip())
            for i, p in enumerate(productos, 1)
            if str(p.get(var, "") or "").strip()
            and not str(p.get(var, "")).strip().replace(".", "").replace(",", "").isdigit()
        ]
        if not raros or len(raros) == n:
            continue          # ninguna, o todas: es la mecánica del listado
        muestras = ", ".join(f'fila {i}: «{v}»' for i, v in raros[:3])
        hallazgos.append({
            "nivel":      "medio",
            "tipo":       "precio_no_numerico",
            "titulo":     f'{len(raros)} de {n} filas tienen {var} con texto',
            "detalle":    f'Se va a imprimir tal cual en el cuadro del precio. {muestras}.',
            "sugerencia": 'Si es una mecánica (2x1) está bien; si no, dejá solo el número.',
        })

    # ── 5. La vigencia escrita tapó la del Excel ─────────────────────────
    # Lo escrito en la pantalla gana (H-167, 17/12/2026; ver process_row). Si
    # el Excel traía otra, se dice: puede ser justo lo que la persona quería
    # (la plantilla de ejemplo trae una vieja) o puede que se haya olvidado
    # el campo lleno de una tanda anterior. Va primero entre los «medio»: es
    # la consecuencia directa de lo que la persona acaba de escribir, y al
    # final de la fila quedaba noveno de diez, detrás de nueve «Siguiente».
    tapadas = [str(p["vigenciaExcel"]) for p in productos if p.get("vigenciaExcel")]
    if tapadas:
        hallazgos.insert(0, {
            "nivel":      "medio",
            "tipo":       "vigencia_escrita",
            "titulo":     f"Se usa la vigencia que escribiste en las {n} cenefas",
            "detalle":    f"{len(tapadas)} de {n} filas traían otra en el Excel, "
                          f"por ejemplo «{tapadas[0]}».",
            "sugerencia": "Si querés la del Excel, volvé y dejá la vigencia vacía.",
        })

    # ── 6. Los centavos se redondean ─────────────────────────────────────
    # Las cenefas van sin centavos (Ivan, 02/12/2026; ver process_row): un
    # 74,50 se imprime «$ 75». Es a propósito, pero quien lo ve por primera vez
    # cree que es un error, y ningún aviso lo decía: el propio Excel de ejemplo
    # trae una copa de 74,50 (H-207, Martina 29/12/2026). Es «info»: no hay
    # nada que corregir, solo saberlo.
    redondeados = [str(p["precioRedondeado"]) for p in productos if p.get("precioRedondeado")]
    if redondeados:
        hallazgos.append({
            "nivel":      "info",
            "tipo":       "precios_sin_centavos",
            "titulo":     "Los precios se redondean sin centavos",
            "detalle":    (f"{len(redondeados)} de {n} filas traen centavos, por ejemplo "
                           f"{redondeados[0]}."),
            "sugerencia": "No hace falta cambiar nada: las cenefas van sin centavos "
                          "(de ,50 para arriba sube; de ,49 para abajo, baja).",
        })

    # Primero lo grave.
    orden = {"alto": 0, "medio": 1, "info": 2}
    hallazgos.sort(key=lambda h: orden.get(h["nivel"], 9))
    return hallazgos
