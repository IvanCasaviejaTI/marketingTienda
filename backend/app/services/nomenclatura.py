"""La nomenclatura de lo que entrega la agencia (31/12/2026).

Pedido de Ivan: «tenemos que formar una nomenclatura de las piezas que se
entregan (…) así la plataforma puede ver todo el tiempo cuánto tiene que medir
realmente y si está midiendo lo que tiene que medir. Por ejemplo, los banners:
sliders, headers, checkout. El nombre de cada banner tendría que ser slider /
la acción / 2026 octubre, algo así (…) Lo mismo con el resto de archivos: el
tipo de material (banner slider, email marketing, POP…). Así la plataforma
puede medir si están bien los tamaños, los pesos, los formatos». Y la guía,
«como una pequeña biblia para la agencia (…) que la sigan sí o sí».

Cada archivo se llama

    <MATERIAL>[-<PIEZA>][-WEB|-MOBILE]_<ACCION>_<AAAA-MM>[_SKU<sku>][_<detalle>].<ext>

«BANNER-HEADER-WEB_Ciberlunes_2026-11.jpg», «DESTACADO_Navidad_2026-12_SKU580735.png».
Los códigos salen del catálogo (`codigo` de cada tipo y de cada opción en
app/services/tipos_de_tarea.py): la tabla, la guía de la agencia y lo que se
controla al subir se arman de ahí, así nunca se separan. Lo que no es un tipo
del catálogo: KV (el key visual o la placa de prueba con que arranca una
acción: «primero un key visual o una placa genérica para probar»).

Al leer un nombre se perdona lo que no cambia el sentido: mayúsculas, tildes,
espacios, guiones o guiones bajos de más, y el mes escrito con letras
(«2026 octubre»). Con el nombre se sabe qué pieza es, y con eso la plataforma
mira si mide lo que tiene que medir, si va en el formato que pide el
catálogo y si el original pesa de más (avisa, nunca frena: Ivan, 31/12/2026). Un archivo cuyo nombre no dice qué pieza es no se manda así: la
agencia elige la pieza y la plataforma le pone el nombre. Con el nombre bien,
lo que se guarda es el nombre de la nomenclatura armado de nuevo, con la
acción y el mes de la tarjeta (así todos quedan iguales).

Es el espejo de frontend/lib/calendario/nomenclatura.ts: la pantalla avisa
mientras se arma el envío y el servidor lo vuelve a mirar con sus medidas
(manda él). Las dos pruebas leen los mismos casos
(frontend/lib/calendario/nomenclatura-casos.json).

Puro (sin base) a propósito: tests/test_nomenclatura.py.
"""
from __future__ import annotations

import functools
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from datetime import date

from app.services import nombres_de_archivos as nombres
from app.services import piezas as reparto
from app.services import tipos_de_tarea as tipos

PATRON = "<MATERIAL>-<PIEZA>[-WEB|-MOBILE]_<ACCION>_<AAAA-MM>[_SKU<sku>][_<detalle>].<ext>"

# Lo que no es un tipo del catálogo y vale en cualquier tarjeta.
KV = "KV"
NOMBRE_KV = "Key visual (KV) o placa de prueba"
# El tipo que no dice nada de la pieza: una tarjeta sin tipo o con «Otro».
GENERICO = "OTRO"
# El código de la pieza escrita a mano en el pedido («Otro…»).
PIEZA_OTRA = "OTRO"

VARIANTES = {"WEB": "web", "DESKTOP": "web", "MOBILE": "mobile", "MOB": "mobile", "MOVIL": "mobile"}
MESES = {
    "ENERO": 1, "ENE": 1, "FEBRERO": 2, "FEB": 2, "MARZO": 3, "MAR": 3, "ABRIL": 4, "ABR": 4, "MAYO": 5, "MAY": 5,
    "JUNIO": 6, "JUN": 6, "JULIO": 7, "JUL": 7, "AGOSTO": 8, "AGO": 8, "SEPTIEMBRE": 9, "SETIEMBRE": 9, "SEP": 9,
    "SET": 9, "OCTUBRE": 10, "OCT": 10, "NOVIEMBRE": 11, "NOV": 11, "DICIEMBRE": 12, "DIC": 12,
}
# Hasta cuántas letras la acción y el detalle dentro del nombre.
LARGO_ACCION = 40
LARGO_DETALLE = 30
SIN_ACCION = "Sin-accion"
# Hasta cuántas palabras puede tener el código de una pieza («MENU-SECUNDARIO»).
_PALABRAS_DE_PIEZA = 4

_MARCAS = re.compile("[̀-ͯ]")
_NO_ALFANUMERICO = re.compile(r"[^A-Za-z0-9]+")
_ANIO = re.compile(r"^(20[0-9]{2})$")
_MES_NUMERO = re.compile(r"^[0-9]{1,2}$")
_SKU_PEGADO = re.compile(r"^SKU([0-9]{4,8})$")
_SKU_SOLO = re.compile(r"^[0-9]{4,8}$")
_FORMATOS_PARA_LEER = {"jpg": "JPG", "png": "PNG", "webp": "WebP", "pdf": "PDF"}


def _sin_marcas(texto: str | None) -> str:
    """NFKD y sin las marcas U+0300–U+036F (á → a, ñ → n): igual que el navegador."""
    return _MARCAS.sub("", unicodedata.normalize("NFKD", texto or ""))


def clave(texto: str | None) -> str:
    """«Slider fila (normal)» → «SLIDERFILANORMAL»: sin tildes, en mayúscula y
    solo letras y números. Es como se comparan los códigos. Pura."""
    return re.sub(r"[^A-Z0-9]", "", _sin_marcas(texto).upper())


def slug(texto: str | None, largo: int = LARGO_ACCION) -> str:
    """«Día del Niño» → «Dia-del-Nino»: sin tildes, lo que no es letra o
    número pasa a un guion (el guion bajo separa las partes del nombre), sin
    guiones al principio ni al final, hasta `largo` letras. Vacío si no queda
    nada. Pura."""
    limpio = _NO_ALFANUMERICO.sub("-", _sin_marcas(texto)).strip("-")
    return limpio[:largo].strip("-")


def _px(ancho: int, alto: int) -> str:
    return f"{ancho}×{alto}"


def formatos_para_leer(formatos: Sequence[str]) -> str:
    """("jpg", "png", "webp") → «JPG, PNG o WebP». Pura."""
    vistos = [_FORMATOS_PARA_LEER.get(f, f.upper()) for f in formatos]
    if len(vistos) <= 1:
        return "".join(vistos)
    return f"{', '.join(vistos[:-1])} o {vistos[-1]}"


# ---------------------------------------------------------------------------
# La tabla: los materiales y las piezas, armados del catálogo
# ---------------------------------------------------------------------------

def _pieza(material: str, pieza: str | None, variante: str | None, nombre: str, *, claves: Iterable[str] = (),
           ancho: int | None = None, alto: int | None = None, proporcion: bool = False,
           alto_min: int | None = None, alto_max: int | None = None, orientacion: str | None = None,
           formatos: Sequence[str] = (), medida: str | None = None, aviso: tuple[int, str] | None = None) -> dict:
    partes = [material] + ([pieza] if pieza else []) + ([variante.upper()] if variante else [])
    return {
        "codigo": "-".join(partes), "material": material, "pieza": pieza, "variante": variante, "nombre": nombre,
        "claves": sorted(set(claves)), "ancho": ancho, "alto": alto, "proporcion": proporcion,
        "altoMin": alto_min, "altoMax": alto_max, "orientacion": orientacion, "formatos": list(formatos),
        "medida": medida, "pesoAviso": aviso[0] * 1024 if aviso else None, "pesoAvisoPara": aviso[1] if aviso else None,
    }


def _aviso(regla: Mapping | None, variante: str | None = None) -> tuple[int, str] | None:
    """(kb, para qué) del aviso de peso de un tipo u opción; la versión mobile
    de un banner tiene el suyo."""
    if not regla:
        return None
    if variante == "mobile" and regla.get("mobile_kb"):
        return regla["mobile_kb"], regla["mobile_para"]
    return regla["kb"], regla["para"]


def _claves_de_pieza(codigo: str, nombre: str) -> list[str]:
    """Cómo se puede escribir la pieza: su código («SLIDER-FINO» →
    «SLIDERFINO»), en plural y con el nombre del catálogo («SLIDERFILAFINO»)."""
    return [clave(codigo), clave(codigo) + "S", clave(nombre)]


@functools.lru_cache(maxsize=1)
def tabla() -> dict:
    """Los materiales y las piezas de la nomenclatura, en el orden del
    catálogo, más el KV. Cada material: {codigo, nombre, tipo (la clave del
    catálogo), claves (cómo se puede escribir), conPiezas, mundos}. Cada
    pieza: {codigo («BANNER-HEADER-WEB»), material, pieza («HEADER»), variante
    ('web', 'mobile' o None), nombre (el de piezas_del_pedido: «Header (web)»,
    «Redes 4:5»; las demás, «Cenefas A4»), claves, ancho, alto, proporcion,
    altoMin, altoMax, orientacion, formatos, medida (para leer), pesoAviso
    (desde cuántos bytes del original se avisa que pesa de más; None, nunca) y
    pesoAvisoPara («un banner web»)}. Pura (y se arma una sola vez)."""
    materiales: list[dict] = []
    piezas: list[dict] = []
    for t in tipos.TIPOS_DE_TAREA:
        mat = t["codigo"]
        formatos = tuple(t.get("formatos") or ())
        materiales.append({
            "codigo": mat, "nombre": t["nombre"], "tipo": t["clave"],
            "claves": sorted({mat, mat + "S", clave(t["nombre"]), *(clave(a) for a in t.get("alias", ()))}),
            "conPiezas": bool(t["opciones"]), "mundos": t.get("mundos"),
        })
        if not t["opciones"]:
            px = t.get("px")
            piezas.append(_pieza(
                mat, None, None, t["nombre"], ancho=px[0] if px else None, alto=px[1] if px else None,
                formatos=formatos, medida=f"{_px(*px)} px" if px else t.get("medida"),
                aviso=_aviso(t.get("aviso_de_peso")),
            ))
            continue
        for o in t["opciones"]:
            cod, claves = o["codigo"], _claves_de_pieza(o["codigo"], o["nombre"])
            regla_de_peso = o.get("aviso_de_peso") or t.get("aviso_de_peso")
            if o.get("web") and o.get("mobile"):
                for variante in ("web", "mobile"):
                    ancho, alto = o[variante]
                    piezas.append(_pieza(mat, cod, variante, f"{o['nombre']} ({variante})", claves=claves,
                                         ancho=ancho, alto=alto, formatos=formatos, medida=f"{_px(ancho, alto)} px",
                                         aviso=_aviso(regla_de_peso, variante)))
            elif o.get("web"):
                ancho, alto = o["web"]
                piezas.append(_pieza(mat, cod, None, o["nombre"], claves=claves, ancho=ancho, alto=alto,
                                     formatos=formatos, medida=f"{_px(ancho, alto)} px", aviso=_aviso(regla_de_peso)))
            elif o.get("proporcion"):
                ancho, alto = o["proporcion"]
                piezas.append(_pieza(mat, cod, None, f"{t.get('corto', t['nombre'])} {o['nombre']}", claves=claves,
                                     ancho=ancho, alto=alto, proporcion=True, formatos=formatos,
                                     medida=f"proporción {ancho}:{alto}", aviso=_aviso(regla_de_peso)))
            else:
                regla = o.get("regla") or {}
                piezas.append(_pieza(
                    mat, cod, None, f"{t['nombre']} {o['nombre']}", claves=claves, ancho=regla.get("ancho"),
                    alto_min=regla.get("alto_min"), alto_max=regla.get("alto_max"),
                    orientacion=regla.get("orientacion"), formatos=formatos,
                    medida=o.get("medida") or (regla.get("orientacion") or None), aviso=_aviso(regla_de_peso),
                ))
        if t["otras"]:
            piezas.append(_pieza(mat, PIEZA_OTRA, None, f"{t['nombre']}: otra pieza",
                                 claves=["OTRO", "OTRA", "OTROS", "OTRAS"], formatos=formatos,
                                 medida="la que se escribió en el pedido", aviso=_aviso(t.get("aviso_de_peso"))))
    materiales.append({"codigo": KV, "nombre": NOMBRE_KV, "tipo": None, "claves": [KV, "KEYVISUAL"],
                       "conPiezas": False, "mundos": None})
    piezas.append(_pieza(KV, None, None, NOMBRE_KV, medida="la que lleve"))
    return {"patron": PATRON, "materiales": materiales, "piezas": piezas}


class Indice:
    """La tabla, lista para leer nombres rápido (se arma una vez por tabla)."""

    def __init__(self, t: Mapping):
        self.materiales: list[dict] = list(t["materiales"])
        self.piezas: list[dict] = list(t["piezas"])
        self.material_por_clave: dict[str, dict] = {}
        for m in self.materiales:
            for c in m["claves"]:
                self.material_por_clave.setdefault(c, m)
        self.por_codigo: dict[str, dict] = {p["codigo"]: p for p in self.piezas}
        self.pieza_por_clave: dict[str, dict[str, str]] = {}
        self.de_la_pieza: dict[tuple[str, str | None], list[dict]] = {}
        for p in self.piezas:
            self.de_la_pieza.setdefault((p["material"], p["pieza"]), []).append(p)
            if p["pieza"]:
                por_clave = self.pieza_por_clave.setdefault(p["material"], {})
                for c in p["claves"]:
                    por_clave.setdefault(c, p["pieza"])
        self.material_por_codigo: dict[str, dict] = {m["codigo"]: m for m in self.materiales}

    def piezas_de(self, material: str) -> list[dict]:
        return [p for p in self.piezas if p["material"] == material]


@functools.lru_cache(maxsize=1)
def indice() -> Indice:
    """El índice de la tabla del catálogo."""
    return Indice(tabla())


# ---------------------------------------------------------------------------
# Leer un nombre
# ---------------------------------------------------------------------------

def _partir(nombre: str) -> tuple[str, str]:
    """La carpeta (con su «/») y el archivo."""
    nombre = (nombre or "").replace("\\", "/")
    corte = nombre.rfind("/") + 1
    return nombre[:corte], nombre[corte:]


def _sin_extension(archivo: str) -> str:
    punto = archivo.rfind(".")
    return archivo if punto <= 0 else archivo[:punto]


def _mes(texto: str) -> int | None:
    if _MES_NUMERO.match(texto):
        n = int(texto)
        return n if 1 <= n <= 12 else None
    return MESES.get(texto)


def leer_nombre(nombre: str | None, ind: Indice) -> dict:
    """Lo que dice el nombre de un archivo según la nomenclatura. Con la
    carpeta y la extensión, que no cuentan.

    Bien: {ok: True, codigo (el de la pieza), accion (como vino, con
    guiones), mes ('2026-10'), sku (o None), detalle (lo que sigue, o None)}.
    Mal: {ok: False, error: el porqué en palabras, para seguir a «No sigue la
    nomenclatura: …»}. Pura."""
    base = _sin_extension(_partir(nombre or "")[1])
    palabras = [p for p in _NO_ALFANUMERICO.split(_sin_marcas(base)) if p]
    mayus = [p.upper() for p in palabras]
    if not palabras:
        return {"ok": False, "error": "no tiene nombre"}
    material = ind.material_por_clave.get(mayus[0])
    if material is None:
        ejemplos = ", ".join(m["codigo"] for m in ind.materiales[:3])
        return {"ok": False, "error": f"no empieza con el material ({ejemplos}…)"}
    mat = material["codigo"]
    i, pieza = 1, None
    if material["conPiezas"]:
        por_clave = ind.pieza_por_clave.get(mat, {})
        for k in range(min(_PALABRAS_DE_PIEZA, len(palabras) - 1), 0, -1):
            pieza = por_clave.get("".join(mayus[1:1 + k]))
            if pieza is not None:
                i += k
                break
        if pieza is None:
            vistas: list[str] = []
            for p in ind.piezas_de(mat):
                if p["pieza"] not in vistas:
                    vistas.append(p["pieza"])
            return {"ok": False, "error": f"después de {mat} falta la pieza ({', '.join(vistas[:3])}…)"}
    variante = None
    if i < len(palabras) and mayus[i] in VARIANTES:
        variante = VARIANTES[mayus[i]]
        i += 1
    opciones = ind.de_la_pieza.get((mat, pieza), [])
    con_variante = [p for p in opciones if p["variante"]]
    if con_variante:
        elegida = next((p for p in con_variante if p["variante"] == variante), None)
        if elegida is None:
            return {"ok": False, "error": f"falta -WEB o -MOBILE: {mat}-{pieza} tiene las dos medidas"}
    else:
        elegida = opciones[0]
        if variante == "mobile":
            return {"ok": False, "error": f"{elegida['codigo']} no tiene versión MOBILE"}
    # El año y el mes: el último par (año, mes) con alguna palabra de acción antes.
    fecha = next((j for j in range(len(palabras) - 2, i, -1)
                  if _ANIO.match(mayus[j]) and _mes(mayus[j + 1]) is not None), None)
    if fecha is None:
        if i >= len(palabras):
            return {"ok": False, "error": "después de la pieza va la acción y el mes (_Navidad_2026-12)"}
        if i + 1 < len(palabras) and _ANIO.match(mayus[i]) and _mes(mayus[i + 1]) is not None:
            return {"ok": False, "error": "falta la acción antes del mes (_Navidad_2026-12)"}
        return {"ok": False, "error": "falta el año y el mes al final (_2026-12)"}
    resto = palabras[fecha + 2:]
    sku = None
    if resto:
        primera = resto[0].upper()
        pegado = _SKU_PEGADO.match(primera)
        if pegado:
            sku, resto = pegado.group(1), resto[1:]
        elif primera == "SKU" and len(resto) > 1 and _SKU_SOLO.match(resto[1]):
            sku, resto = resto[1], resto[2:]
        elif _SKU_SOLO.match(primera):
            sku, resto = resto[0], resto[1:]
    return {
        "ok": True, "codigo": elegida["codigo"], "accion": "-".join(palabras[i:fecha]),
        "mes": f"{mayus[fecha]}-{_mes(mayus[fecha + 1]):02d}", "sku": sku,
        "detalle": slug("-".join(resto), LARGO_DETALLE) or None,
    }


def nombre_con_nomenclatura(codigo: str, accion: str, mes: str, sku: str | None = None, detalle: str | None = None,
                            ext: str | None = None) -> str:
    """«BANNER-HEADER-WEB_Ciberlunes_2026-11_SKU580735_tapa.jpg». La acción y
    el detalle, limpios (sin tildes ni guiones bajos). Pura."""
    partes = [codigo, slug(accion) or SIN_ACCION, mes]
    if sku:
        partes.append(f"SKU{sku}")
    detalle = slug(detalle, LARGO_DETALLE)
    if detalle:
        partes.append(detalle)
    nombre = "_".join(partes)
    return f"{nombre}.{ext}" if ext else nombre


def _con_numero(nombre: str, n: int) -> str:
    """«BANNER-HEADER-WEB_Navidad_2026-12_2.png»: el número antes de la extensión."""
    carpeta, archivo = _partir(nombre)
    punto = archivo.rfind(".")
    if punto <= 0:
        return f"{carpeta}{archivo}_{n}"
    return f"{carpeta}{archivo[:punto]}_{n}{archivo[punto:]}"


def sin_repetir(nombres_: Sequence[str], ocupados: Iterable[str] = ()) -> list[str]:
    """Los nombres, únicos sin mirar mayúsculas: el que repite lleva «_2»,
    «_3»… antes de la extensión. Pura."""
    usados = {n.lower() for n in ocupados}
    salida: list[str] = []
    for nombre in nombres_:
        candidato, n = nombre, 2
        while candidato.lower() in usados:
            candidato = _con_numero(nombre, n)
            n += 1
        usados.add(candidato.lower())
        salida.append(candidato)
    return salida


# ---------------------------------------------------------------------------
# Lo que se controla de cada archivo
# ---------------------------------------------------------------------------

def _orientacion(ancho: int, alto: int) -> str:
    return "horizontal" if ancho > alto else "vertical" if alto > ancho else "cuadrada"


def problema_de_medida(pieza: Mapping, medidas: tuple[int, int] | None) -> tuple[bool | None, str | None]:
    """Si mide lo que pide la pieza: (True, None), (False, el porqué) o
    (None, None) si no se sabe (sin medir, o la pieza no tiene medida). Para
    las de ancho×alto vale lo mismo que en lo que falta (piezas.cubre: la
    misma proporción y no más chica; una @2x vale). Pura."""
    if not medidas:
        return None, None
    ancho, alto = int(medidas[0]), int(medidas[1])
    cod = pieza["codigo"]
    if pieza.get("ancho") and pieza.get("alto"):
        if reparto.cubre((ancho, alto), pieza):
            return True, None
        if pieza.get("proporcion"):
            return False, f"Mide {_px(ancho, alto)} y {cod} va en proporción {pieza['ancho']}:{pieza['alto']}."
        return False, f"Mide {_px(ancho, alto)} y {cod} va en {_px(pieza['ancho'], pieza['alto'])}."
    revisado = False
    if pieza.get("ancho"):
        revisado = True
        if abs(ancho - pieza["ancho"]) > reparto.TOLERANCIA_EXACTA:
            return False, f"Mide {ancho} px de ancho y {cod} va en {pieza['ancho']}."
    minimo, maximo = pieza.get("altoMin"), pieza.get("altoMax")
    if minimo is not None or maximo is not None:
        revisado = True
        if (minimo is not None and alto < minimo) or (maximo is not None and alto > maximo):
            rango = (f"de {minimo} a {maximo}" if minimo is not None and maximo is not None
                     else f"hasta {maximo}" if maximo is not None else f"desde {minimo}")
            return False, f"Mide {alto} px de alto y {cod} va {rango}."
    if pieza.get("orientacion"):
        revisado = True
        es = _orientacion(ancho, alto)
        if es != pieza["orientacion"]:
            return False, f"Es {es} y {cod} va {pieza['orientacion']}."
    return (True, None) if revisado else (None, None)


def problema_de_formato(pieza: Mapping, ext: str | None) -> str | None:
    """Si va en un formato que la pieza no acepta: el porqué; si no, None. Pura."""
    formatos = pieza.get("formatos") or []
    ext = "jpg" if (ext or "").lower() == "jpeg" else (ext or "").lower()
    if not formatos or not ext or ext in formatos:
        return None
    return f"Es {_FORMATOS_PARA_LEER.get(ext, ext.upper())} y {pieza['codigo']} va en {formatos_para_leer(formatos)}."


def peso_legible(n: int) -> str:
    """«820 KB», «1,4 MB»: con una coma y redondeando para arriba desde la mitad
    (igual que la pantalla). Pura."""
    if n >= 1024 * 1024:
        valor = int(n / (1024 * 1024) * 10 + 0.5) / 10
        return f"{valor:.1f}".replace(".", ",").removesuffix(",0") + " MB"
    return f"{int(n / 1024 + 0.5)} KB"


def problema_de_peso(pieza: Mapping, peso: int | None) -> str | None:
    """Si el original pesa de más para su pieza: «Pesa 1,4 MB; para un banner
    web lo recomendable es menos de 500 KB. Se puede mandar igual.» Nunca
    frena (Ivan, 31/12/2026). None si no pesa de más, si no se sabe el peso o
    si la pieza no tiene aviso (lo impreso). Pura."""
    umbral = pieza.get("pesoAviso")
    if not umbral or peso is None or peso < umbral:
        return None
    return (f"Pesa {peso_legible(peso)}; para {pieza['pesoAvisoPara']} lo recomendable es menos de "
            f"{peso_legible(umbral)}. Se puede mandar igual.")


def problema_de_material(pieza: Mapping, contexto: Mapping, ind: Indice) -> str | None:
    """Si es de otro material que la tarjeta (un RRSS en una de Banners). El
    KV y lo genérico valen en cualquiera. Pura."""
    de_la_tarjeta = contexto.get("material")
    if not de_la_tarjeta or pieza["material"] in (de_la_tarjeta, KV, GENERICO):
        return None
    suyo = ind.material_por_codigo.get(pieza["material"], {}).get("nombre", pieza["material"])
    tarjeta = ind.material_por_codigo.get(de_la_tarjeta, {}).get("nombre", de_la_tarjeta)
    return f"Es de {suyo} y esta tarjeta es de {tarjeta}."


def no_seguia(error: str) -> str:
    return f"No seguía la nomenclatura: {error}."


def revisar_archivo(pieza: Mapping, medidas: tuple[int, int] | None, ext: str | None, contexto: Mapping,
                    ind: Indice, *, error_del_nombre: str | None = None,
                    peso: int | None = None) -> tuple[bool | None, list[str]]:
    """(coincide, problemas) de un archivo que ya se sabe qué pieza es:
    primero si el nombre no seguía la nomenclatura, después la medida, el
    formato, el peso del original y el material. Pura."""
    problemas: list[str] = []
    if error_del_nombre:
        problemas.append(no_seguia(error_del_nombre))
    coincide, de_medida = problema_de_medida(pieza, medidas)
    for p in (de_medida, problema_de_formato(pieza, ext), problema_de_peso(pieza, peso),
              problema_de_material(pieza, contexto, ind)):
        if p:
            problemas.append(p)
    return coincide, problemas


# ---------------------------------------------------------------------------
# Un envío entero
# ---------------------------------------------------------------------------

def pieza_elegida(valor: str | None, ind: Indice, material: str | None = None) -> dict | None:
    """La pieza que eligió la persona en «¿Qué pieza es?»: su código
    («BANNER-HEADER-MOBILE», sin mirar mayúsculas) o, de una pantalla de
    antes, el nombre de la pieza del pedido («Header (mobile)», primero del
    material de la tarjeta). None si no es ninguna. Pura."""
    if not valor:
        return None
    por_codigo = ind.por_codigo.get(valor.strip().upper())
    if por_codigo is not None:
        return por_codigo
    con_nombre = [p for p in ind.piezas if p["nombre"] == valor.strip()]
    return next((p for p in con_nombre if p["material"] == material), con_nombre[0] if con_nombre else None)


def contexto_de(tipo: str | None, titulo: str | None, accion: str | None, desde: date | None, hoy: date) -> dict:
    """Lo que la tarjeta le pone al nombre: {material (su código; None si no
    tiene tipo o es «Otro»), accion (el nombre de la acción, limpio; sin
    acción, el título de la tarjeta), mes ('AAAA-MM': el de la acción; sin
    acción, el de hoy)}. Pura."""
    t = tipos.tipo_de(tipo) if tipo != tipos.GENERICO else None
    if accion:
        texto, cuando = accion, desde or hoy
    else:
        texto, cuando = titulo or "", hoy
    return {"material": t["codigo"] if t else None, "accion": slug(texto) or SIN_ACCION,
            "mes": f"{cuando:%Y-%m}"}


def nombre_del_zip(contexto: Mapping, fecha: date) -> str:
    """«BANNER_Ciberlunes_2026-11_envio-02-12-2026.zip»: el material de la
    tarjeta, la acción, el mes y el día del envío. Pura."""
    return f"{contexto.get('material') or GENERICO}_{contexto['accion']}_{contexto['mes']}_envio-{fecha:%d-%m-%Y}.zip"


def _lo_que_dice(a: Mapping, ind: Indice, material: str | None) -> tuple[dict | None, dict, bool]:
    """(la pieza, lo leído del nombre, si la eligió la persona) de un archivo."""
    leido = leer_nombre(a.get("nombre"), ind)
    if leido["ok"]:
        return ind.por_codigo[leido["codigo"]], leido, False
    elegida = pieza_elegida(a.get("pieza"), ind, material)
    return elegida, leido, elegida is not None


def les_falta_la_pieza(archivos: Sequence[Mapping], ind: Indice, material: str | None) -> list[str]:
    """Los nombres (sin la carpeta) de los archivos que se nombran (imágenes,
    PDF y videos) que no dicen qué pieza son ni por su nombre ni por lo
    elegido: así no se mandan. Liviano: no mide nada. Pura."""
    faltan: list[str] = []
    for a in archivos:
        clase = "imagen" if a.get("origen") == "suelta" else nombres.clase_para_nombre(a.get("nombre"))
        if clase not in nombres.CLASES:
            continue
        pieza, _, _ = _lo_que_dice(a, ind, material)
        if pieza is None:
            faltan.append(_partir(a.get("nombre") or "")[1] or "un archivo")
    return faltan


def falta_la_pieza(nombres_: Sequence[str]) -> str:
    """Lo que frena el envío: «Artboard 1.png» no sigue la nomenclatura (…). Pura."""
    entre = [f"«{n}»" for n in nombres_]
    if len(entre) == 1:
        return (f"{entre[0]} no sigue la nomenclatura: elegí qué pieza es (o renombralo como dice «Nomenclatura», "
                "en el tablero).")
    lista = (f"{', '.join(entre[:-1])} y {entre[-1]}" if len(entre) <= 3
             else f"{entre[0]}, {entre[1]} y {len(entre) - 2} más")
    return (f"{lista} no siguen la nomenclatura: elegí qué pieza es cada uno (o renombralos como dice "
            "«Nomenclatura», en el tablero).")


def nombres_con_nomenclatura(
    archivos: Sequence[Mapping], piezas_del_pedido: Sequence[Mapping], base: str, pide_sku: bool, ind: Indice,
    contexto: Mapping, ocupados: Iterable[str] = (), cubiertas: Iterable[str] = (),
) -> list[dict]:
    """El nombre de cada archivo de un envío con la nomenclatura, en su orden.

    `archivos`, `piezas_del_pedido`, `base`, `pide_sku`, `ocupados` y
    `cubiertas`: como en nombres_de_archivos.nombres_del_envio (que se usa
    para el SKU y para sugerir la pieza por la medida); la `pieza` de cada
    archivo es lo elegido en «¿Qué pieza es?» (un código de la tabla).
    `contexto`: el de la tarjeta (`contexto_de`).

    De cada archivo que se nombra: la pieza sale de su nombre si sigue la
    nomenclatura; si no, de lo elegido (y se renombra); si no hay ninguna de
    las dos, `falta_pieza` (no se manda) y conserva su nombre. Lo demás del
    ZIP (fuentes, .psd) no se toca.

    Devuelve, por archivo, lo de nombres_del_envio {nombre, pieza (el nombre
    de la pieza: «Header (web)»), coincide (si mide lo que pide la pieza),
    sku, falta_sku, sku_malo, clase} más {codigo, falta_pieza, sugerida (el
    código de la pieza que dice la medida, para la que no lo dice),
    nomenclatura: {ok, codigo, pieza, problema, seguia, renombrado,
    avisoDePeso} (None en lo que no se nombra)}. `peso` de cada archivo: lo
    que pesa el original, si se sabe. Pura."""
    material = contexto.get("material")
    dichos = [_lo_que_dice(a, ind, material) for a in archivos]
    # Al reparto por la medida (para sugerir y para el SKU) va lo que ya se
    # sabe que es: así no le sugiere a otra imagen una pieza que ya tiene dueña.
    para_el_reparto = [{**a, "pieza": p["nombre"] if p else None} for a, (p, _, _) in zip(archivos, dichos)]
    por_medida = nombres.nombres_del_envio(para_el_reparto, piezas_del_pedido, base, pide_sku, ocupados, cubiertas)
    por_nombre = {}
    for p in ind.piezas:
        if p["material"] == material:
            por_nombre.setdefault(p["nombre"], p["codigo"])

    salida: list[dict] = []
    for a, (pieza, leido, _), n in zip(archivos, dichos, por_medida):
        s = {**n, "codigo": None, "falta_pieza": False, "sugerida": None, "nomenclatura": None}
        salida.append(s)
        if n["clase"] not in nombres.CLASES:
            continue
        original = a.get("nombre") or ""
        carpeta, archivo = _partir(original) if a.get("origen") == "zip" else ("", _partir(original)[1])
        if s["sku"] is None and s["sku_malo"] is None and leido.get("sku"):
            s["sku"], s["falta_sku"] = leido["sku"], False
        if pieza is None:
            s["nombre"], s["pieza"], s["coincide"] = original, None, None
            s["falta_pieza"] = True
            s["sugerida"] = por_nombre.get(n["pieza"]) if n["pieza"] else None
            s["nomenclatura"] = {"ok": False, "codigo": None, "pieza": None, "problema": no_seguia(leido["error"]),
                                 "seguia": False, "renombrado": False, "avisoDePeso": None}
            continue
        ext = a.get("ext") or nombres.extension_de(original) or None
        medidas = tuple(a["medidas"]) if n["clase"] == "imagen" and a.get("medidas") else None
        peso = a.get("peso")
        coincide, problemas = revisar_archivo(pieza, medidas, ext, contexto, ind,
                                              error_del_nombre=None if leido["ok"] else leido["error"], peso=peso)
        s["nombre"] = carpeta + nombre_con_nomenclatura(pieza["codigo"], contexto["accion"], contexto["mes"],
                                                        s["sku"], leido.get("detalle") if leido["ok"] else None, ext)
        s["pieza"], s["coincide"], s["codigo"] = pieza["nombre"], coincide, pieza["codigo"]
        s["nomenclatura"] = {"ok": not problemas, "codigo": pieza["codigo"], "pieza": pieza["nombre"],
                             "problema": " ".join(problemas) or None, "seguia": bool(leido["ok"]),
                             "renombrado": None, "avisoDePeso": problema_de_peso(pieza, peso)}

    # Únicos. Lo del ZIP que queda como vino (y lo que no se pudo nombrar) no
    # se toca y nadie más lleva su nombre; el resto, en su orden, con «_2».
    fijos = {k for k, a in enumerate(archivos)
             if salida[k]["falta_pieza"] or (a.get("origen") == "zip" and salida[k]["nombre"] == a.get("nombre"))
             or salida[k]["nomenclatura"] is None}
    reservados = [salida[k]["nombre"] for k in sorted(fijos)] + list(ocupados)
    otros = [k for k in range(len(salida)) if k not in fijos]
    for k, nombre in zip(otros, sin_repetir([salida[k]["nombre"] for k in otros], reservados)):
        salida[k]["nombre"] = nombre
    for k, a in enumerate(archivos):
        nom = salida[k]["nomenclatura"]
        if nom is not None and nom["renombrado"] is None:
            nom["renombrado"] = _partir(salida[k]["nombre"])[1] != _partir(a.get("nombre") or "")[1]
    return salida


def de_lo_guardado(nombre: str | None, original: str | None, ancho: int | None, alto: int | None,
                   contexto: Mapping, ind: Indice, peso: int | None = None) -> dict | None:
    """El control de un archivo ya entregado, para quien revisa: lo mismo que
    se le dijo a la agencia al mandarlo, armado de lo que quedó anotado (el
    nombre que le puso la plataforma, con el que llegó y su medida). None si
    se nombró antes de la nomenclatura (no se sabe). Pura."""
    final = leer_nombre(nombre, ind)
    if not final["ok"]:
        return None
    pieza = ind.por_codigo[final["codigo"]]
    leido = leer_nombre(original, ind)
    _, archivo = _partir(nombre or "")
    ext = nombres.extension_de(archivo) or None
    medidas = (ancho, alto) if ancho and alto else None
    _, problemas = revisar_archivo(pieza, medidas, ext, contexto, ind,
                                   error_del_nombre=None if leido["ok"] else leido["error"], peso=peso)
    return {"ok": not problemas, "codigo": pieza["codigo"], "pieza": pieza["nombre"],
            "problema": " ".join(problemas) or None, "seguia": bool(leido["ok"]),
            "renombrado": archivo != _partir(original or "")[1], "avisoDePeso": problema_de_peso(pieza, peso)}


# ---------------------------------------------------------------------------
# La guía («Nomenclatura», en el tablero)
# ---------------------------------------------------------------------------

# Los ejemplos de la guía: (código, acción, mes, SKU, detalle, extensión).
# Los nombres se arman con la misma función que usa la plataforma.
_EJEMPLOS = (
    ("BANNER-HEADER-WEB", "Ciberlunes", "2026-11", None, None, "jpg"),
    ("BANNER-SLIDER-MOBILE", "Ciberlunes", "2026-11", None, None, "png"),
    ("DESTACADO", "Navidad", "2026-12", "580735", None, "png"),
    ("CENEFA-A4", "Navidad", "2026-12", None, "carnes", "pdf"),
)


def _explicacion(pieza: Mapping, ind: Indice, sku: str | None, detalle: str | None) -> str:
    material = ind.material_por_codigo[pieza["material"]]["nombre"]
    partes = [pieza["nombre"] if pieza["nombre"].startswith(material) else f"{material}: {pieza['nombre']}"]
    if pieza.get("medida"):
        partes.append(pieza["medida"])
    if pieza.get("formatos"):
        partes.append(f"en {formatos_para_leer(pieza['formatos'])}")
    if pieza.get("pesoAviso"):
        partes.append(f"menos de {peso_legible(pieza['pesoAviso'])}")
    if sku:
        partes.append("con el SKU del producto")
    if detalle:
        partes.append(f"«{detalle}» es un detalle para distinguirla")
    return " · ".join(partes)


@functools.lru_cache(maxsize=1)
def para_la_pantalla() -> dict:
    """La tabla y la guía, como las pide la pantalla
    (GET /calendario/nomenclatura): {patron, materiales, piezas, ejemplos:
    [{nombre, codigo, explica}]}. Se arma del catálogo cada vez que arranca
    el servidor: la guía nunca dice otra cosa que lo que controla la
    plataforma."""
    t = tabla()
    ind = indice()
    ejemplos = []
    for codigo, accion, mes, sku, detalle, ext in _EJEMPLOS:
        pieza = ind.por_codigo[codigo]
        ejemplos.append({"nombre": nombre_con_nomenclatura(codigo, accion, mes, sku, detalle, ext), "codigo": codigo,
                         "explica": _explicacion(pieza, ind, sku, detalle)})
    return {**t, "ejemplos": ejemplos}
