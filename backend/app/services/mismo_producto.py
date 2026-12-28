"""«Solo este producto» y «Comparar con Tienda Inglesa», en Buscar precios.

Ivan (03/12/2026): buscar «televisor LG 50 pulgadas», elegir uno de todos esos
y decirle a Valentina «quiero que filtres por este producto»: que lo busque en
todas las cadenas elegidas en ese momento y traiga solo ese. Y «darle la opción
también de compararlo con el de Tienda Inglesa».

Cómo se decide que dos publicaciones son el mismo producto, de lo más seguro a
lo menos:

1. **Código de barras** (codigos_de_barras.py): exacto y sin IA. El Dorado,
   GDU y Farmacity traen el EAN de verdad; Ta-Ta trae un número propio, que
   solo sirve entre sus sucursales, pero encuentra por EAN si se lo busca. Por
   eso, en CADENAS_QUE_BUSCAN_POR_CODIGO, si al buscarles el EAN devuelven un
   solo producto, es ese (comprobado el 03/12/2026: un EAN inventado no trae
   nada; en Farmacity, el 07/12/2026). Super en Casa trae el EAN (el de su
   catálogo o el de la foto, 09/12/2026), pero su buscador no encuentra por
   código: se le busca el nombre, y el código sirve para juntar lo que trae.
2. **Valentina** (Claude) compara marca, modelo y tamaño de lo que el código no
   resolvió, con la lista ya achicada (prefiltrar: hasta TOPE_IA productos).
   Solo si la persona tiene el permiso ai.precios, y solo para las cadenas
   donde el código no encontró nada: si alcanza con el código, no se gasta IA.
3. **El código de modelo** («50UT7300PSA») en el nombre: lo que se usa sin IA
   (sin el permiso, o si Claude falla). En electrodomésticos es casi siempre
   el mismo en todas las cadenas.

Si una cadena elegida no lo trajo en la búsqueda original, se la busca de
nuevo: por código si hay un EAN, y si no aparece, por modelo (y marca).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections import Counter
from typing import Awaitable, Callable

from rapidfuzz import fuzz, process

from app.services import precios_ia as pia
from app.services.codigos_de_barras import codigo_util, es_gtin
from app.services.productos_ti import Catalogo, Producto, normalizar

log = logging.getLogger(__name__)

# «GDU» es una sola fuente que trae tres cadenas.
MIEMBROS_DE_GDU = {"Disco", "Devoto", "Geant"}
# Las que encuentran un producto si se les busca su EAN (ver el punto 1 de arriba).
CADENAS_QUE_BUSCAN_POR_CODIGO = {"Ta-Ta", "ElDorado", "GDU", "Farmacity"}
# Las que mandan un número propio en vez del EAN («Coca Cola Light Retornable
# 2 L» es 1000049917 en Ta-Ta y 7730197003661 en todos lados): sirve para
# reconocer sus sucursales, nunca para buscar en otra cadena.
TIENDAS_CON_CODIGO_PROPIO = {"Ta-Ta"}

TOPE_IA = 60          # productos por pregunta a Valentina (mismo criterio que _REFINAR_MAX)
PARECIDO_MINIMO = 60  # 0-100: menos que esto no se le pregunta a Valentina (lo que es el
                      # mismo producto da 70 o más; «Cartuchera Coca Cola» contra una
                      # Coca Cola de 2 L, 50)
TOPE_TI = 15          # productos de Tienda Inglesa que se le muestran a Valentina
TOPE_SEGUNDOS = 45    # para buscar en las cadenas que faltaban
# Tokens de salida que puede usar Valentina para contestar si es el mismo producto. Con 200
# la respuesta de «Comparar con Tienda Inglesa» llegaba cortada justo en 200 y se perdía
# (prueba de la mañana, 28/12/2026: 3 de 3 leches y aceites). Se paga lo que se usa, no el tope.
TOPE_RESPUESTA_IA = 800

# Un código de modelo tiene letras y números mezclados («50UT7300PSA»,
# «SM-A065M»); un tamaño también («250cc», «1500w»), y ese no cuenta.
_UNIDAD = re.compile(
    r"^\d+(?:[.,]\d+)?(?:ml|cc|cl|l|lt|lts|litros?|kg|kgs|g|gr|grs|mg|gb|tb|mb|mah|w|kw|v|hz|cm|mm|m|mts|"
    r"un|u|unid|unidades|pulgadas|pulg|oz|btu|rpm|p|k|x\d+)$"
)


Publicacion = dict  # {"tienda", "nombre", "marca"?, "barcode"?}
Clave = tuple[str, str]
Buscador = Callable[[str, list[str]], Awaitable[list[dict]]]


def cadena_de(tienda: str) -> str:
    """La fuente que se elige en «Fuentes» para una tienda: Disco → GDU."""
    return "GDU" if tienda in MIEMBROS_DE_GDU else tienda


def clave_de(p: Publicacion) -> Clave:
    return (p["tienda"], p["nombre"])


def modelos_de(nombre: str) -> set[str]:
    """Los códigos de modelo de un nombre, en minúsculas y sin guiones:
    «Televisor LG Smart 50UT7300PSA UHD 4K 50"» → {"50ut7300psa"}."""
    modelos = set()
    for palabra in re.split(r"[\s/()\[\],;:\"'´`]+", (nombre or "").lower()):
        p = re.sub(r"[^a-z0-9]", "", palabra)
        letras = sum(c.isalpha() for c in p)
        digitos = sum(c.isdigit() for c in p)
        if len(p) >= 5 and letras >= 2 and digitos >= 2 and not _UNIDAD.match(p):
            modelos.add(p)
    return modelos


def parecido(a: str, b: str) -> float:
    """0-100: cuánto se parecen dos nombres, sin importar el orden de las palabras."""
    na, nb = normalizar(a), normalizar(b)
    if not na or not nb:
        return 0.0
    puntaje = 0.5 * fuzz.token_set_ratio(na, nb) + 0.5 * fuzz.token_sort_ratio(na, nb)
    if modelos_de(a) & modelos_de(b):
        puntaje += 30
    return min(puntaje, 100.0)


def prefiltrar(elegido: Publicacion, candidatos: list[Publicacion], tope: int = TOPE_IA) -> list[Publicacion]:
    """Los que vale la pena mostrarle a Valentina: los más parecidos al elegido,
    hasta `tope`. Un televisor de 65" se parece bastante a uno de 50" (y por eso
    pasa: lo descarta ella); una gaseosa a un televisor, no."""
    puntuados = [(parecido(elegido["nombre"], c["nombre"]), c) for c in candidatos]
    puntuados = [pc for pc in puntuados if pc[0] >= PARECIDO_MINIMO]
    puntuados.sort(key=lambda pc: -pc[0])
    return [c for _, c in puntuados[:tope]]


def por_modelo(elegido: Publicacion, candidatos: list[Publicacion]) -> list[Publicacion]:
    """Sin IA: los que tienen el mismo código de modelo en el nombre."""
    modelos = modelos_de(elegido["nombre"])
    if not modelos:
        return []
    return [c for c in candidatos if modelos & modelos_de(c["nombre"])]


def _describir(p: Publicacion) -> str:
    marca = f" (marca: {p['marca']})" if p.get("marca") else ""
    return f"[{p['tienda']}] {p['nombre']}{marca}"


_INSTRUCCIONES_MISMO = (
    "Es el MISMO producto solo si coinciden la marca, el modelo o la variante (sabor, versión, "
    "«light», «zero», «retornable»/«descartable»), y el tamaño o la capacidad (2 L no es 2,25 L; "
    "50\" no es 55\"; 128 GB no es 256 GB) y la cantidad de unidades (un pack de 6 no es una "
    "unidad). El color no importa. Un accesorio, un repuesto o un combo con otra cosa NO es el "
    "mismo producto. Cada cadena lo escribe distinto: fijate en lo que es, no en las palabras. "
    "Si dudás, dejalo afuera."
)


class RespuestaIlegible(Exception):
    """Valentina contestó pero no se pudo leer. `motivo` es la clase («cortada» o
    «formato»), lo único que sale para afuera: nunca el texto crudo."""

    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


def leer_respuesta(texto: str, clave: str, salida: int, tope: int) -> dict:
    """El objeto JSON con `clave` dentro de lo que contestó Valentina, aunque venga
    con texto antes o después o entre ```json```. Si no está: «cortada» si gastó
    todo el tope de tokens (la respuesta quedó a la mitad) y si no, «formato»."""
    t = pia._strip_json_fence(texto or "")
    lector = json.JSONDecoder()
    # Se queda con el ÚLTIMO objeto de primer nivel que tenga la clave: si antes
    # escribe un ejemplo («Ejemplo: {"mismo": 3}»), lo que vale es lo que contesta al final.
    ultimo = None
    i = t.find("{")
    while i != -1:
        try:
            obj, fin = lector.raw_decode(t, i)
        except ValueError:
            i = t.find("{", i + 1)
            continue
        if isinstance(obj, dict) and clave in obj:
            ultimo = obj
        i = t.find("{", fin)  # lo de adentro de ese objeto no es de primer nivel
    if ultimo is not None:
        return ultimo
    raise RespuestaIlegible("cortada" if salida >= tope else "formato")


async def confirmar_con_ia(
    elegido: Publicacion, candidatos: list[Publicacion], db=None, user_id=None,
) -> tuple[list[Publicacion] | None, list[dict]]:
    """Valentina dice cuáles son el mismo producto que el elegido. Devuelve
    (los que sí, usage) o (None, usage) si no pudo contestar."""
    if not candidatos:
        return [], []
    listado = "\n".join(f"{n}. {_describir(c)}" for n, c in enumerate(candidatos, start=1))
    prompt = (
        f"Una persona eligió este producto en el buscador de precios:\n{_describir(elegido)}\n\n"
        f"Estos son productos de otras cadenas (y de la misma) que se le parecen:\n{listado}\n\n"
        f"{_INSTRUCCIONES_MISMO}\n\n"
        'Devolvé SOLO un JSON: {"mismos": [2, 5]} con los números de los que son el mismo '
        'producto. Si ninguno lo es: {"mismos": []}.'
    )
    usage: list[dict] = []
    try:
        texto, entrada, salida = await pia._ask_claude(pia.VALENTINA_CORTA, prompt, max_tokens=TOPE_RESPUESTA_IA)
        usage.append({"provider": pia._ASK_CLAUDE_META[0], "model": pia._ASK_CLAUDE_META[1],
                      "input_tokens": entrada, "output_tokens": salida})
        await pia._log_uso(db, user_id, pia._ASK_CLAUDE_META, entrada, salida)
        numeros = leer_respuesta(texto, "mismos", salida, TOPE_RESPUESTA_IA).get("mismos") or []
        if not isinstance(numeros, list):
            numeros = []
        # bool es int en Python: un «true» no es el producto 1.
        return [candidatos[n - 1] for n in numeros
                if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(candidatos)], usage
    except Exception as exc:
        log.warning("mismo_producto: Valentina no pudo comparar — %s", exc)
        return None, usage


class _Estado:
    """Lo que se va sabiendo mientras se busca."""

    def __init__(self, elegido: Publicacion, usar_ia: bool, db, user_id):
        self.elegido = elegido
        self.usar_ia = usar_ia
        self.db = db
        self.user_id = user_id
        self.coincidencias: dict[Clave, str] = {clave_de(elegido): "elegido"}
        # Los EAN de lo que ya se sabe que es el mismo producto (cuántas veces
        # apareció cada uno) y los números propios de cadenas como Ta-Ta.
        self.codigos: Counter[str] = Counter()
        self.codigos_propios: set[str] = set()
        codigo = codigo_util(elegido.get("barcode"))
        if codigo and elegido["tienda"] in TIENDAS_CON_CODIGO_PROPIO:
            self.codigos_propios.add(codigo)
        elif codigo:
            self.codigos[codigo] += 100  # el del elegido manda
        self.usage: list[dict] = []
        self.ia = "sin_permiso" if not usar_ia else "no_hizo_falta"

    def conoce(self, codigo: str | None) -> bool:
        return bool(codigo) and (codigo in self.codigos or codigo in self.codigos_propios)

    def cadenas_encontradas(self) -> set[str]:
        return {cadena_de(t) for t, _ in self.coincidencias}

    def sumar(self, publicacion: Publicacion, como: str) -> None:
        self.coincidencias.setdefault(clave_de(publicacion), como)
        codigo = codigo_util(publicacion.get("barcode"))
        # Solo un EAN de verdad sirve para buscar o comparar con otras cadenas.
        if codigo and es_gtin(codigo) and publicacion["tienda"] not in TIENDAS_CON_CODIGO_PROPIO:
            self.codigos[codigo] += 1

    def mejor_gtin(self) -> str | None:
        for codigo, _ in self.codigos.most_common():
            if es_gtin(codigo):
                return codigo
        return None

    async def comparar(self, candidatos: list[Publicacion]) -> None:
        """Valentina (o, sin ella, el código de modelo) sobre lo que el código no resolvió."""
        if not candidatos:
            return
        mismos = None
        # Si Valentina ya falló una vez en este pedido, no se la espera de nuevo.
        if self.usar_ia and self.ia != "fallo":
            elegibles = prefiltrar(self.elegido, candidatos)
            if elegibles:
                mismos, usage = await confirmar_con_ia(self.elegido, elegibles, self.db, self.user_id)
                self.usage += usage
                self.ia = "usada" if mismos is not None else "fallo"
            else:
                mismos = []
        if mismos is None:
            for c in por_modelo(self.elegido, candidatos):
                self.sumar(c, "modelo")
            return
        for c in mismos:
            self.sumar(c, "ia")


def _unicos(publicaciones: list[Publicacion]) -> dict[Clave, Publicacion]:
    """Uno por (tienda, nombre): el mismo producto viene una vez por sucursal."""
    unicos: dict[Clave, Publicacion] = {}
    for p in publicaciones:
        if p.get("tienda") and p.get("nombre"):
            unicos.setdefault(clave_de(p), p)
    return unicos


def _por_codigo(estado: _Estado, candidatos: dict[Clave, Publicacion]) -> None:
    for clave, c in candidatos.items():
        if clave not in estado.coincidencias and estado.conoce(codigo_util(c.get("barcode"))):
            estado.sumar(c, "codigo")


def consultas_de_texto(elegido: Publicacion) -> list[str]:
    """Con qué buscarlo en una cadena que no lo trajo: el modelo solo (GDU busca
    mejor así) y marca + modelo; sin modelo, el nombre."""
    modelos = sorted(modelos_de(elegido["nombre"]), key=len, reverse=True)
    if modelos:
        # El modelo tal cual está escrito en el nombre («50UT7300PSA»).
        original = next(
            (p for p in re.split(r"\s+", elegido["nombre"]) if re.sub(r"[^a-z0-9]", "", p.lower()) == modelos[0]),
            modelos[0],
        )
        original = original.strip("()[],;:\"'")
        consultas = [original]
        if elegido.get("marca"):
            consultas.append(f"{elegido['marca']} {original}")
        return consultas
    palabras = [p for p in normalizar(elegido["nombre"]).split() if len(p) > 1][:6]
    return [" ".join(palabras)] if palabras else []


async def buscar_mismo_producto(
    elegido: Publicacion,
    candidatos: list[Publicacion],
    cadenas: list[str],
    *,
    usar_ia: bool,
    buscar: Buscador,
    db=None,
    user_id=None,
    tope_segundos: float = TOPE_SEGUNDOS,
) -> dict:
    """El elegido en todas las `cadenas` (las de «Fuentes»).

    `candidatos`: lo que trajo la búsqueda original (uno por tienda y nombre
    alcanza). `buscar(termino, cadenas)` busca en vivo en esas cadenas y
    devuelve los productos como dicts (uno por sucursal).

    Devuelve las coincidencias que ya estaban en la lista, los productos
    nuevos que encontró buscando de nuevo (con todas sus sucursales) y las
    cadenas donde no está."""
    estado = _Estado(elegido, usar_ia, db, user_id)
    # Solo cuenta lo de las cadenas elegidas ahora (se pueden haber cambiado
    # las «Fuentes» después de buscar).
    originales = {k: c for k, c in _unicos(candidatos).items() if cadena_de(c["tienda"]) in cadenas}
    originales.pop(clave_de(elegido), None)
    nuevos: dict[Clave, list[dict]] = {}
    sin_tiempo: set[str] = set()
    codigos_buscados: set[str] = set()
    reloj = asyncio.get_running_loop()
    fin = reloj.time() + tope_segundos

    def faltan() -> list[str]:
        encontradas = estado.cadenas_encontradas()
        return [c for c in cadenas if c not in encontradas]

    async def buscar_con_tope(termino: str, en: list[str]) -> list[dict]:
        restante = fin - reloj.time()
        if restante <= 0:
            sin_tiempo.update(en)
            return []
        try:
            return await asyncio.wait_for(buscar(termino, en), timeout=restante)
        except asyncio.TimeoutError:
            log.warning("mismo_producto: se cortó la búsqueda de '%s' en %s", termino, en)
            sin_tiempo.update(en)
        except Exception as exc:
            log.warning("mismo_producto: falló la búsqueda de '%s' — %s", termino, exc)
        return []

    def anotar(items: list[dict]) -> tuple[dict[Clave, Publicacion], dict[Clave, Publicacion]]:
        """Lo que trajo una búsqueda, uno por tienda y nombre: (lo que ya estaba
        en la lista, lo nuevo). Lo nuevo se guarda con todas sus sucursales."""
        ya_estaban: dict[Clave, Publicacion] = {}
        hallados: dict[Clave, Publicacion] = {}
        for it in items:
            if not (it.get("tienda") and it.get("nombre")):
                continue
            clave = clave_de(it)
            if clave == clave_de(elegido):
                continue
            if clave in originales:
                ya_estaban.setdefault(clave, originales[clave])
                continue
            sucursales = nuevos.setdefault(clave, [])
            # Dos búsquedas pueden traer la misma sucursal.
            if not any(s.get("sucursal_id") == it.get("sucursal_id") and s.get("url") == it.get("url") for s in sucursales):
                sucursales.append(it)
            hallados.setdefault(clave, it)
        return ya_estaban, hallados

    async def por_codigo_en_las_que_faltan() -> None:
        """El EAN en las cadenas que todavía no lo tienen. Ta-Ta no muestra el
        EAN, pero lo encuentra: si una de CADENAS_QUE_BUSCAN_POR_CODIGO
        devuelve un solo producto, es ese."""
        gtin = estado.mejor_gtin()
        en = faltan()
        if not gtin or gtin in codigos_buscados or not en:
            return
        codigos_buscados.add(gtin)
        ya_estaban, hallados = anotar(await buscar_con_tope(gtin, en))
        todos = {**ya_estaban, **hallados}
        _por_codigo(estado, todos)
        por_cadena: dict[str, dict[Clave, Publicacion]] = {}
        for clave, p in todos.items():
            if clave not in estado.coincidencias:
                por_cadena.setdefault(cadena_de(p["tienda"]), {})[clave] = p
        a_comparar: list[Publicacion] = []
        for cadena, publicaciones in por_cadena.items():
            if cadena in estado.cadenas_encontradas():
                continue
            if cadena in CADENAS_QUE_BUSCAN_POR_CODIGO and len({n for _, n in publicaciones}) == 1:
                for p in publicaciones.values():
                    estado.sumar(p, "codigo")
            else:
                # Lo que ya estaba en la lista lo mira Valentina en el paso siguiente.
                a_comparar += [p for clave, p in publicaciones.items() if clave not in originales]
        await estado.comparar(a_comparar)

    # 1) El código de barras, en lo que ya estaba en la lista.
    _por_codigo(estado, originales)
    # 2) El EAN, en las cadenas elegidas que no lo mostraron.
    await por_codigo_en_las_que_faltan()
    # 3) Valentina, con lo que había en la lista de las cadenas que siguen sin él.
    encontradas = estado.cadenas_encontradas()
    await estado.comparar([c for c in originales.values() if cadena_de(c["tienda"]) not in encontradas])
    # Lo que confirmó trae códigos: con ellos, el resto de la lista y otra
    # búsqueda por EAN si antes no había ninguno.
    _por_codigo(estado, originales)
    await por_codigo_en_las_que_faltan()
    # 4) Por modelo (o por nombre) en las que siguen faltando.
    en = faltan()
    consultas = consultas_de_texto(elegido)
    if en and consultas:
        hallados: dict[Clave, Publicacion] = {}
        for items in await asyncio.gather(*(buscar_con_tope(q, en) for q in consultas)):
            for clave, p in anotar(items)[1].items():
                hallados.setdefault(clave, p)
        _por_codigo(estado, hallados)
        encontradas = estado.cadenas_encontradas()
        await estado.comparar([
            p for clave, p in hallados.items()
            if clave not in estado.coincidencias and cadena_de(p["tienda"]) not in encontradas
        ])

    encontradas = estado.cadenas_encontradas()
    return {
        "codigo": estado.mejor_gtin(),
        "coincidencias": [
            {"tienda": t, "nombre": n, "como": como}
            for (t, n), como in estado.coincidencias.items() if (t, n) not in nuevos
        ],
        "nuevos": [
            {**it, "como": estado.coincidencias[clave]}
            for clave, sucursales in nuevos.items() if clave in estado.coincidencias
            for it in sucursales
        ],
        "sin_encontrar": [c for c in cadenas if c not in encontradas and c not in sin_tiempo],
        "sin_tiempo": [c for c in cadenas if c not in encontradas and c in sin_tiempo],
        "ia": estado.ia,
        "usage_items": estado.usage,
    }


# ── Comparar con Tienda Inglesa ───────────────────────────────────────────────

def candidatos_ti(cat: Catalogo, nombre: str, marca: str | None = None, tope: int = TOPE_TI) -> list[Producto]:
    """Los productos de Tienda Inglesa que se parecen a `nombre`: primero los
    que tienen el mismo código de modelo; si no hay, los de nombre más
    parecido (de la marca, si se sabe)."""
    modelos = modelos_de(nombre)
    if modelos:
        con_modelo = [p for p in cat.productos if any(m in p.clave.replace(" ", "") for m in modelos)]
        if con_modelo:
            return con_modelo[:tope]
    consulta = normalizar(nombre)
    if not consulta:
        return []
    universo = cat.productos
    marca_n = normalizar(marca or "")
    if marca_n:
        de_la_marca = [p for p in cat.productos if marca_n in p.clave]
        if de_la_marca:
            universo = de_la_marca
    # Primero los 200 más parecidos (rápido), después se ordenan con más cuidado.
    gruesos = process.extract(consulta, [p.clave for p in universo], scorer=fuzz.token_set_ratio, limit=200)
    finos = sorted(
        ((parecido(nombre, universo[i].nombre), universo[i]) for _, _, i in gruesos),
        key=lambda pp: -pp[0],
    )
    return [p for puntaje, p in finos if puntaje >= PARECIDO_MINIMO][:tope]


async def equivalente_ti(
    cat: Catalogo,
    nombre: str,
    marca: str | None,
    codigos: list[str],
    *,
    usar_ia: bool,
    db=None,
    user_id=None,
) -> dict:
    """El mismo producto en el catálogo de Tienda Inglesa: por código de barras
    y, si no, el que Valentina confirme entre los más parecidos."""
    for codigo in codigos:
        n = codigo_util(codigo)
        if n and n in cat.por_gtin:
            return {"producto": cat.por_gtin[n], "como": "codigo", "ia": "no_hizo_falta", "usage_items": []}

    candidatos = candidatos_ti(cat, nombre, marca)
    if not candidatos:
        return {"producto": None, "como": None, "ia": "no_hizo_falta" if usar_ia else "sin_permiso", "usage_items": []}

    usage: list[dict] = []
    if usar_ia:
        listado ="\n".join(f"{n}. {p.nombre} (SKU {p.sku})" for n, p in enumerate(candidatos, start=1))
        marca_txt = f" (marca: {marca})" if marca else ""
        prompt = (
            f"Este producto es de la competencia:\n{nombre}{marca_txt}\n\n"
            f"Estos son productos de Tienda Inglesa que se le parecen:\n{listado}\n\n"
            f"{_INSTRUCCIONES_MISMO}\n\n"
            'Devolvé SOLO un JSON: {"mismo": 3} con el número del que es el mismo producto, '
            'o {"mismo": null} si ninguno lo es.'
        )
        motivo = None
        try:
            texto, entrada, salida = await pia._ask_claude(pia.VALENTINA_CORTA, prompt, max_tokens=TOPE_RESPUESTA_IA)
        except Exception as exc:
            log.warning("mismo_producto: no se pudo preguntarle a Valentina por Tienda Inglesa — %s", exc)
            motivo = "llamada"
        if motivo is None:
            usage.append({"provider": pia._ASK_CLAUDE_META[0], "model": pia._ASK_CLAUDE_META[1],
                          "input_tokens": entrada, "output_tokens": salida})
            await pia._log_uso(db, user_id, pia._ASK_CLAUDE_META, entrada, salida)
            try:
                n = leer_respuesta(texto, "mismo", salida, TOPE_RESPUESTA_IA).get("mismo")
                # bool es int en Python: un «true» no es el producto 1.
                es_numero = isinstance(n, int) and not isinstance(n, bool)
                elegido = candidatos[n - 1] if es_numero and 1 <= n <= len(candidatos) else None
                return {"producto": elegido, "como": "ia" if elegido else None, "ia": "usada", "usage_items": usage}
            except RespuestaIlegible as exc:
                motivo = exc.motivo
                log.warning("mismo_producto: la respuesta de Valentina sobre Tienda Inglesa no se pudo leer "
                            "(%s, %s tokens de salida)", motivo, salida)
        ia = "fallo"
    else:
        ia = "sin_permiso"
        motivo = None

    # Sin IA: solo si hay un único producto con el mismo código de modelo.
    modelos = modelos_de(nombre)
    con_modelo = [p for p in candidatos if modelos & modelos_de(p.nombre)] if modelos else []
    if len(con_modelo) == 1:
        return {"producto": con_modelo[0], "como": "modelo", "ia": ia, "ia_motivo": motivo, "usage_items": usage}
    return {"producto": None, "como": None, "ia": ia, "ia_motivo": motivo, "usage_items": usage}
