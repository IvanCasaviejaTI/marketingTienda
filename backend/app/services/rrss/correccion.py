"""Cómo se le cuenta una diferencia al diseñador que tiene que corregir la placa.

Dos cosas distintas, a propósito:
- `instruccion` dice QUÉ HACER en una frase corta ("sobra el punto final"). Va
  por carácter, porque ahí la precisión importa: un espacio es un espacio.
- `diferenciar_palabras` dice DÓNDE está, resaltando la palabra entera. Por
  carácter no se ve: lo que más se repite ("300g" contra "300 g") es un espacio,
  y un espacio resaltado es invisible.

Sin IA y sin base: funciones puras.
"""
import os
import re


def diferenciar(placa: str, mailing: str) -> tuple[list[tuple[str, bool]], list[tuple[str, bool]]]:
    """Diferencia carácter a carácter (LCS). Devuelve los segmentos de cada lado
    como [(texto, distinto)]. Es el mismo criterio que la pantalla (rrssUtils.ts)."""
    a, b = list(placa), list(mailing)
    n, m = len(a), len(b)
    largos = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            largos[i][j] = largos[i + 1][j + 1] + 1 if a[i] == b[j] else max(largos[i + 1][j], largos[i][j + 1])
    seg_a: list[tuple[str, bool]] = []
    seg_b: list[tuple[str, bool]] = []

    def agregar(seg, c, distinto):
        if seg and seg[-1][1] == distinto:
            seg[-1] = (seg[-1][0] + c, distinto)
        else:
            seg.append((c, distinto))

    i = j = 0
    while i < n and j < m:
        if a[i] == b[j]:
            agregar(seg_a, a[i], False)
            agregar(seg_b, b[j], False)
            i += 1
            j += 1
        elif largos[i + 1][j] >= largos[i][j + 1]:
            agregar(seg_a, a[i], True)
            i += 1
        else:
            agregar(seg_b, b[j], True)
            j += 1
    while i < n:
        agregar(seg_a, a[i], True)
        i += 1
    while j < m:
        agregar(seg_b, b[j], True)
        j += 1
    return seg_a, seg_b


def diferenciar_palabras(placa: str, mailing: str) -> tuple[list[tuple[str, bool]], list[tuple[str, bool]]]:
    """Como `diferenciar`, pero marca la PALABRA entera que cambia: **300g** contra
    **300 g**, **Kg** contra **kg**. Es para mostrárselo a una persona; el detalle
    exacto lo da `instruccion`, que sí va por carácter."""
    a, b = placa.split(" "), mailing.split(" ")
    n, m = len(a), len(b)
    largos = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            largos[i][j] = largos[i + 1][j + 1] + 1 if a[i] == b[j] else max(largos[i + 1][j], largos[i][j + 1])
    marca_a, marca_b = [False] * n, [False] * m
    i = j = 0
    while i < n and j < m:
        if a[i] == b[j]:
            i += 1
            j += 1
        elif largos[i + 1][j] >= largos[i][j + 1]:
            marca_a[i] = True
            i += 1
        else:
            marca_b[j] = True
            j += 1
    for k in range(i, n):
        marca_a[k] = True
    for k in range(j, m):
        marca_b[k] = True

    def segmentos(palabras, marcas):
        seg: list[tuple[str, bool]] = []
        for k, (p, d) in enumerate(zip(palabras, marcas)):
            if k > 0:
                # el espacio entre dos palabras marcadas va marcado: "300 g" se lee como una unidad
                espacio = d and marcas[k - 1]
                if seg and seg[-1][1] == espacio:
                    seg[-1] = (seg[-1][0] + " ", espacio)
                else:
                    seg.append((" ", espacio))
            if seg and seg[-1][1] == d:
                seg[-1] = (seg[-1][0] + p, d)
            else:
                seg.append((p, d))
        return seg

    return segmentos(a, marca_a), segmentos(b, marca_b)


# ── La instrucción ────────────────────────────────────────────────────────

_NOMBRE = {".": "el punto", ",": "la coma", ";": "el punto y coma", ":": "los dos puntos"}


def _describir(trozos) -> str:
    """Cómo se nombra en voz alta lo que sobra o falta."""
    partes = []
    for t in trozos:
        if not t:
            continue
        if t.strip() == "":
            partes.append("el espacio")
        elif t.strip() in _NOMBRE:
            partes.append(_NOMBRE[t.strip()])
        else:
            partes.append(f"«{t.strip()}»")
    vistos = list(dict.fromkeys(partes))
    if not vistos:
        return ""
    if len(vistos) == 1:
        return vistos[0]
    return ", ".join(vistos[:-1]) + " y " + vistos[-1]


def _mayuscula_inicial(s: str) -> str:
    """Solo la primera letra. `str.capitalize()` además BAJA todo el resto: eso
    convertía "«Colonia» va en mayúscula" en "«colonia» va en mayúscula", o sea
    la instrucción decía justo lo contrario de lo que hay que hacer."""
    return s[:1].upper() + s[1:] if s else s


def _unir(frases: list[str]) -> str:
    frases = [f for f in frases if f]
    if len(frases) <= 1:
        return frases[0] if frases else ""
    return frases[0] + ", y " + ". ".join(frases[1:])


def _palabra_antes(texto: str, pos: int) -> str:
    """La última palabra completa antes de `pos`: para decir DÓNDE va algo."""
    izq = texto[:pos].rstrip(" .,;:")
    return izq.split(" ")[-1].strip(" .,;:") if izq else ""


def _posiciones(segmentos) -> list[tuple[str, int]]:
    """[(texto_distinto, posición_donde_empieza)] de un lado del diff."""
    salida, pos = [], 0
    for texto, distinto in segmentos:
        if distinto:
            salida.append((texto, pos))
        pos += len(texto)
    return salida


def _cambios_de_caja(placa: str, mailing: str) -> list[str]:
    """Palabras del mailing que en la placa están escritas con otra caja."""
    sueltas = set(placa.split(" "))
    minusculas = {p.lower() for p in sueltas}
    return [p for p in mailing.split(" ") if p and p not in sueltas and p.lower() in minusculas]


def _espacios_faltantes(placa: str, mailing: str) -> list[str]:
    """Pares de palabras del mailing que en la placa vienen pegadas ("100 g")."""
    palabras = mailing.split(" ")
    return [f"{a} {b}" for a, b in zip(palabras, palabras[1:]) if a and b and (a + b) in placa]


def instruccion(estado: str, placa: str, mailing: str, origen: str = "mailing") -> str:
    """Qué hacer, en una frase que se pueda decir en voz alta en dos segundos.

    `origen` es solo para nombrar la fuente: mandar a alguien a mirar "el
    mailing" cuando se validó contra una planilla es mandarlo a buscar un
    archivo que no existe."""
    placa, mailing = placa or "", mailing or ""
    if estado == "falta_en_placa":
        return f"Falta {_describir([mailing])}: agregalo"
    if estado == "sobra_en_placa":
        return f"Sobra {_describir([placa])}: sacalo"
    if estado == "revisar":
        return f"Miralo a mano contra {nombre_de_la_fuente(origen)}"
    if estado != "diferente" or placa == mailing:
        return ""

    seg_p, seg_m = diferenciar(placa, mailing)
    pos_sobra, pos_falta = _posiciones(seg_p), _posiciones(seg_m)
    sobra = [t for t, _ in pos_sobra]
    falta = [t for t, _ in pos_falta]
    sin_espacios = (placa.replace(" ", ""), mailing.replace(" ", ""))

    # Solo cambian mayúsculas/minúsculas
    if placa.lower() == mailing.lower():
        cambios = _cambios_de_caja(placa, mailing)
        if cambios:
            caja = "minúscula" if cambios[0].islower() else "mayúscula"
            return f"Va en {caja}: «{cambios[0]}»"
        return f"Es cuestión de mayúsculas: tiene que decir «{mailing}»"

    # Solo cambian espacios, o espacios y mayúsculas
    if sin_espacios[0] == sin_espacios[1] or sin_espacios[0].lower() == sin_espacios[1].lower():
        frases = [f"falta el espacio: «{par}»" for par in _espacios_faltantes(placa, mailing)[:2]]
        if not frases:
            frases.append("sobra un espacio" if len(placa) > len(mailing) else "falta un espacio")
        for palabra in _cambios_de_caja(placa, mailing)[:1]:
            caja = "minúscula" if palabra.islower() else "mayúscula"
            frases.append(f"«{palabra}» va en {caja}")
        return _mayuscula_inicial(_unir(frases))

    # Lo mismo, pero en otro lugar (el clásico: el punto se corrió)
    if sobra and falta and "".join(sobra).strip() == "".join(falta).strip():
        que = _describir(sobra)
        donde_va = _palabra_antes(mailing, pos_falta[0][1])
        donde_esta = _palabra_antes(placa, pos_sobra[0][1])
        if donde_va and donde_esta:
            return f"{_mayuscula_inicial(que)} va después de «{donde_va}», no de «{donde_esta}»"
        return f"{_mayuscula_inicial(que)} está en otro lugar"

    if sobra and not falta:
        return f"Sobra {_describir(sobra)}: sacalo"
    if falta and not sobra:
        return f"Falta {_describir(falta)}: agregalo"

    # Las dos cosas: si es poco se dice; si no, se da el texto final
    if sum(len(t.strip()) for t in sobra + falta) <= 12:
        return f"Sacá {_describir(sobra)} y agregá {_describir(falta)}"
    return f"Escribilo así: «{mailing}»"


# Lo que se marca por presencia (está / no está), no por texto.
_PRESENCIA = {"logo_campana", "isotipo", "imagen_producto"}


def que_hacer(fila: dict, origen: str = "mailing", con_detalle: bool = False) -> str:
    """La instrucción de UNA fila de comparación, para el Excel.

    `instruccion` trabaja sobre dos textos y no sabe qué campo compara: para
    un logo que falta recibía placa="no está" / mailing="debe estar" y decía
    «Falta «debe estar»: agregalo». Acá se mira el campo primero y se manda a
    `instruccion` solo lo que es texto contra texto.

    `con_detalle`: en la hoja ancha no hay columnas "dice / tiene que decir",
    así que lo que explica un "sin pareja" (contra qué se pareció) va en la
    misma frase."""
    campo, estado = fila.get("campo"), fila.get("estado") or ""
    placa, mailing, nota = fila.get("placa") or "", fila.get("mailing") or "", fila.get("nota") or ""
    if campo in _PRESENCIA:
        if estado == "falta_en_placa":
            return "Falta: agregalo"
        # Una lectura lo vio y otra no, o el resto del lote lo tiene: la nota
        # dice qué pasó y que se mire la placa (comparador). Sin nota, que se mire.
        if estado == "revisar":
            return nota or "Miralo en la placa"
        return ""
    if campo == "precio_anterior_tachado":
        return f"Tiene que ir {mailing}" if mailing else ""
    if campo in ("sin_match", "lectura"):
        frase = instruccion("revisar", placa, mailing, origen)
        return f"{frase}. {placa}" + (f". {mailing}" if mailing else "") if con_detalle else frase
    if estado == "revisar":
        frase = instruccion("revisar", placa, mailing, origen)
        return f"{frase}: {nota}" if nota else frase
    return instruccion(estado, placa, mailing, origen)


# ── Nombres para una persona ──────────────────────────────────────────────

_CAMPOS = {
    "descripcion": "Descripción",
    "precio_anterior": "Precio anterior (tachado)",
    "precio_anterior_tachado": "El precio anterior va tachado",
    # Sin ejemplo (Ivan, 28/12/2026): un «2x$75, 4x3» acá se confundía con lo
    # que dice o tiene que decir la placa. La mecánica exacta va en las columnas
    # «Dice la placa» / «Tiene que decir».
    "mecanica": "Mecánica",
    "oferta_encabezado": "Texto arriba del precio",
    "oferta_precio": "Precio de oferta",
    "oferta_pie": "Texto abajo del precio",
    "fecha": "Fecha de la campaña",
    "legal_bases": "Legal: bases y condiciones",
    "legal_alcohol": "Legal: alcohol",
    "logo_campana": "Logo de la campaña",
    "isotipo": "Isotipo de la tienda",
    "imagen_producto": "Foto del producto",
    "imagen_coincide": "La foto no parece del producto",
    "cta": "CTA",
    # `sin_match` y `emparejamiento` nombran la fuente, así que los resuelve
    # `nombre_campo` con el origen: escrito acá diría "el mailing" en una
    # validación por planilla, que es mandar a buscar un archivo que no existe.
    "lectura": "No se pudo leer",
}


def nombre_de_la_fuente(origen: str) -> str:
    """Cómo se llama en pantalla la fuente contra la que se validó. Vive acá
    para no tener "el mailing" escrito a mano en cada texto que lo nombra: una
    validación por planilla que dijera "no está en el mailing" haría buscar un
    archivo que no existe.

    OJO al interpolarlo después de "de": se lee "de el mailing". Para eso está
    `de_la_fuente`, que contrae el artículo."""
    return "la planilla" if origen == "planilla" else "el mailing"


def de_la_fuente(origen: str) -> str:
    """"del mailing" / "de la planilla". Existe porque `f"fila de {fuente}"`
    imprimía "fila de el mailing" en el Excel y en la pantalla (22/09/2026): el
    castellano contrae "de el" y un f-string no."""
    return "de la planilla" if origen == "planilla" else "del mailing"


def nombre_campo(campo: str, origen: str = "mailing") -> str:
    if campo == "sin_match":
        return f"No está en {nombre_de_la_fuente(origen)}"
    if campo == "emparejamiento":
        return f"Con qué fila {de_la_fuente(origen)} la emparejé"
    return _CAMPOS.get(campo, campo.replace("_", " ").capitalize())


def etiquetas(nombres: list[str]) -> dict[str, str]:
    """El nombre corto de cada placa: lo que las distingue entre sí.

    Las placas de una campaña suelen compartir un prefijo largo
    ("TI-Los Rompes del Finde-RRSS 17-20_10 copia.jpg"), que no entra debajo de
    una miniatura y no dice nada. Se saca el prefijo común --cortando en un
    separador, para no llevarse un dígito del número-- y la extensión: queda
    "10 copia", que es como el equipo las nombra."""
    tallos = {n: re.sub(r"\.[A-Za-z0-9]+$", "", n) for n in nombres}
    if len(set(tallos.values())) < 2:
        return tallos
    prefijo = os.path.commonprefix(list(tallos.values()))
    corte = max(prefijo.rfind(s) for s in "_- ") + 1
    return {n: (t[corte:].strip() or t) for n, t in tallos.items()}
