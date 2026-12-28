"""Clientes VIP, etapa 6: las cargas nuevas (sexo y edad, cédulas, la venta de la tienda, la de todos los clientes,
Loyalty y marca propia), por tipo, con el mismo camino que la carga de un mes:

    POST /clientes-vip/otras-cargas                 empieza una carga (antes pasa por `hay_lugar`)
    POST /clientes-vip/otras-cargas/{id}/filas      una tanda de hasta 5.000 filas
    POST /clientes-vip/otras-cargas/{id}/terminar   la cierra y lanza lo que sigue (el cálculo, la revisión)

El navegador lee el archivo (frontend/lib/clientes-vip/otras-cargas.ts) y manda solo lo necesario: de la fecha de
nacimiento, el año; de la venta de todos los clientes, el resumen por trimestre de los que más compran.

Las tandas se leen del cuerpo crudo (json a mano, con tope): si una fila no se puede leer, el error dice el NÚMERO de
fila y el motivo, nunca el valor (el 422 de FastAPI repetiría lo que vino, y una cédula no puede volver en una
respuesta ni quedar en un registro). `meta` de cada carga guarda solo conteos y opciones.

Lo que espera un dato se construye igual: `estado` («qué falta») dice, de cada pieza, si está, qué falta y quién lo
pasa (el «Acá va»). Las tablas las crea la 0131: hasta verlas, cada consulta va en un punto de guardado y, sin ellas,
la API dice que se está preparando.
"""
from __future__ import annotations

import json
import logging
import math
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.clientes_vip import VipCargaExtra
from app.services import clientes_vip_persona as persona
from app.services.clientes_vip_reglas import desde_hasta, mes_en_palabras

logger = logging.getLogger(__name__)

FILAS_POR_TANDA = 5000
# El cuerpo de una tanda: 5.000 filas cortas entran holgadas (las de «todos» traen 12 trimestres por cliente).
MAX_CUERPO = 6 * 1024 * 1024
PREPARANDO = "Las cargas nuevas de Clientes VIP se están preparando (la base se está actualizando): probá en unos minutos."

# Las piezas de la etapa 6: qué es, quién lo pasa y en qué tarjeta de la pizarra está.
PIEZAS = {
    "persona": {"nombre": "Sexo y edad", "quien": "Fidelidad", "tarjeta": "#14",
                "falta": "falta el sexo y la fecha de nacimiento de cada cliente VIP",
                "columnas": ["id_cliente", "sexo", "fecha_nacimiento (o año)"]},
    "documentos": {"nombre": "Cédulas", "quien": "Fidelidad", "tarjeta": "#16",
                   "falta": "falta la cédula de cada cliente VIP (número de cliente → cédula), para cruzar con Salesforce",
                   "columnas": ["id_cliente", "cedula"]},
    "tienda": {"nombre": "Venta de la tienda", "quien": "Inteligencia comercial", "tarjeta": "#15",
               "falta": "falta la venta total de la tienda por mes y categoría (y sucursal, si viene)",
               "columnas": ["mes", "categoria", "sucursal (opcional)", "venta"]},
    "todos": {"nombre": "Venta de todos los clientes", "quien": "Inteligencia comercial", "tarjeta": "#15",
              "falta": "falta la venta por mes de todos los clientes (no solo los VIP)",
              "columnas": ["id_cliente", "mes", "venta"]},
    "regla": {"nombre": "Regla de selección de los VIP", "quien": "Fidelidad", "tarjeta": "#15",
              "falta": ("falta la regla con que se eligió a los VIP (qué meses se miran, cuántos se eligen o desde qué "
                        "monto, y cuántos meses con compra)"),
              "columnas": []},
    "loyalty": {"nombre": "Loyalty (puntos y canjes)", "quien": "Fidelidad", "tarjeta": "#16",
                "falta": "faltan los puntos y los canjes de Loyalty por cliente y mes",
                "columnas": ["id_cliente", "mes", "puntos_ganados", "puntos_canjeados", "canjes"]},
    "marca_propia": {"nombre": "Catálogo de marca propia", "quien": "Comercial", "tarjeta": "#16",
                     "falta": "falta el catálogo de marca propia por artículo",
                     "columnas": ["sku", "marca_propia (sí o no)", "marca (opcional)"]},
    "salesforce": {"nombre": "Conexión a Salesforce", "quien": "Ivan (las variables en el servidor)", "tarjeta": "#16",
                   "falta": "falta configurar la conexión de solo lectura a Salesforce Marketing Cloud",
                   "columnas": []},
}
# Los tipos que se cargan con un archivo (salesforce y regla no).
TIPOS_DE_ARCHIVO: dict[str, "Tipo"] = {}


# Textos fijos que la pantalla traduce con su código (vip_textos.py, pedido #43).
AVISO_CAMBIO_LA_CLAVE = "Cambió la clave de las cédulas en el servidor: hay que volver a subirlas."
ACA_VA_SIN_SINCRONIZAR = "Acá va: la conexión está configurada pero todavía no se sincronizó (botón «Sincronizar»)."
REGLA_MARCA_PROPIA = ("La marca propia de cada artículo sale de la carga más nueva que no diga «Sin dato»; lo que sigue "
                      "sin dato se completa con el catálogo de marca propia. La cobertura es la parte de la venta VIP por "
                      "artículo del último mes que tiene el dato, antes y después del catálogo.")


def aca_va(pieza: str) -> str:
    """«Acá va: falta X; lo pasa Y». Sin el número de tarjeta de la pizarra: quien mira no la conoce."""
    p = PIEZAS[pieza]
    if pieza == "salesforce":
        from app.services.clientes_vip_salesforce import SIN_CONFIGURAR  # noqa: PLC0415
        return SIN_CONFIGURAR
    return f"Acá va: {p['falta']}; lo pasa {p['quien']}."


class FilaInvalida(ValueError):
    """Una fila que no se puede leer: el número (contando desde 1, la primera de datos del archivo) y el motivo,
    nunca el valor."""

    def __init__(self, numero: int, motivo: str):
        super().__init__(f"La fila {numero} no se pudo leer: {motivo}.")
        self.numero, self.motivo = numero, motivo


class CargaInvalida(ValueError):
    """Lo que vino no sirve (400), con un mensaje sin valores."""


class SinLugar(Exception):
    """La base está casi llena (507)."""


class Preparando(Exception):
    """La tabla todavía no está (la 0131 corriendo): 503."""


class Conflicto(ValueError):
    """409 (la carga ya terminó, falta configurar algo)."""


# ---------------------------------------------------------------------------
# Leer el cuerpo y las filas, sin repetir valores
# ---------------------------------------------------------------------------

class _NoEsJson(ValueError):
    pass


def _sin_nan(_constante: str):
    """json.loads acepta NaN e Infinity (no son JSON): acá no, así ningún número raro llega a un int() de una fila."""
    raise _NoEsJson("NaN o Infinity")


def _finito(texto: str) -> float:
    """Un número con decimales o exponente («1e400» sería infinito): solo si es finito."""
    x = float(texto)
    if not math.isfinite(x):
        raise _NoEsJson("un número infinito")
    return x


def leer_cuerpo(crudo: bytes, con_filas: bool = True) -> dict:
    """El JSON de una tanda o de un cierre, leído a mano (sin el 422 de FastAPI, que repetiría lo que vino). Sin NaN
    ni Infinity."""
    if len(crudo) > MAX_CUERPO:
        raise CargaInvalida(f"La tanda pesa demasiado (hasta {MAX_CUERPO // (1024 * 1024)} MB): mandá menos filas por vez.")
    try:
        cuerpo = json.loads(crudo or b"{}", parse_constant=_sin_nan, parse_float=_finito)
    except _NoEsJson:
        raise CargaInvalida("Lo que llegó no es un JSON válido: NaN e Infinity no son números de JSON") from None
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise CargaInvalida("Lo que llegó no es un JSON") from None
    if not isinstance(cuerpo, dict):
        raise CargaInvalida("Lo que llegó tiene que ser un objeto JSON")
    if con_filas:
        filas = cuerpo.get("filas")
        if not isinstance(filas, list) or not filas:
            raise CargaInvalida("Falta «filas» (una lista con al menos una fila)")
        if len(filas) > FILAS_POR_TANDA:
            raise CargaInvalida(f"Hasta {FILAS_POR_TANDA} filas por tanda")
        desde = cuerpo.get("desde", 0)
        if not isinstance(desde, int) or isinstance(desde, bool) or desde < 0:
            raise CargaInvalida("«desde» tiene que ser el número de la primera fila de la tanda (0 o más)")
    return cuerpo


def numero_de_cliente(valor, n: int) -> int:
    """El número de cliente: un entero positivo (o un texto con solo dígitos)."""
    if isinstance(valor, bool):
        raise FilaInvalida(n, "el número de cliente no es un número")
    if isinstance(valor, int):
        x = valor
    elif isinstance(valor, float) and math.isfinite(valor) and valor == int(valor):
        x = int(valor)
    elif isinstance(valor, str) and valor.strip().isdecimal():
        x = int(valor.strip())
    else:
        raise FilaInvalida(n, "el número de cliente no es un número")
    if x <= 0 or x > 2**62:
        raise FilaInvalida(n, "el número de cliente tiene que ser mayor que cero")
    return x


def numero(valor, n: int, que: str, minimo: float | None = None, vacio=None) -> float | None:
    """Un número (o un texto con un número: «1234,5» o «1.234,5» no; el navegador ya los manda como número)."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        if vacio is not None:
            return vacio
        raise FilaInvalida(n, f"falta {que}")
    if isinstance(valor, bool):
        raise FilaInvalida(n, f"{que} no es un número")
    try:
        x = float(valor)
    except (TypeError, ValueError):
        raise FilaInvalida(n, f"{que} no es un número") from None
    if x != x or x in (float("inf"), float("-inf")):
        raise FilaInvalida(n, f"{que} no es un número")
    if minimo is not None and x < minimo:
        raise FilaInvalida(n, f"{que} no puede ser menor que {minimo:g}")
    return x


def mes_de(valor, n: int) -> str:
    """«AAAA-MM» (también de una fecha AAAA-MM-DD, que se corta al mes)."""
    t = str(valor or "").strip()[:7]
    if len(t) != 7 or t[4] != "-" or not (t[:4].isdecimal() and t[5:].isdecimal()) or not 1 <= int(t[5:]) <= 12:
        raise FilaInvalida(n, "el mes no es AAAA-MM")
    if not 2000 <= int(t[:4]) <= 2100:
        raise FilaInvalida(n, "el mes está fuera de 2000 a 2100")
    return t


def lista(f, n: int, minimo: int, maximo: int | None = None) -> list:
    if not isinstance(f, list):
        raise FilaInvalida(n, "no es una lista de datos")
    if len(f) < minimo or (maximo is not None and len(f) > maximo):
        datos = f"{minimo}" if maximo in (None, minimo) else f"{minimo} a {maximo}"
        raise FilaInvalida(n, f"tiene {len(f)} datos y van {datos}")
    return f


# ---------------------------------------------------------------------------
# Los tipos
# ---------------------------------------------------------------------------

class Tipo:
    """Un tipo de carga: cómo se lee cada fila, dónde se guarda cada tanda y qué se hace al terminar."""
    nombre = ""
    bytes_por_fila = 100

    def leer(self, f, n: int, meta: dict, opciones: dict):  # pragma: no cover  (cada tipo lo suyo)
        raise NotImplementedError

    def validar_opciones(self, opciones: dict) -> dict:
        """Las opciones de POST /otras-cargas, limpias (CargaInvalida si algo no sirve)."""
        return {k: v for k, v in opciones.items() if k in OPCIONES.get(self.nombre, ())}

    async def guardar(self, db: AsyncSession, carga: VipCargaExtra, filas: list) -> None:  # pragma: no cover
        raise NotImplementedError

    async def terminar(self, db: AsyncSession, carga: VipCargaExtra, cierre: dict) -> dict:
        return {}

    def despues(self, carga: VipCargaExtra) -> list:
        """Las tareas de fondo que siguen (funciones async sin argumentos)."""
        return []


class Persona(Tipo):
    """El sexo y el año de nacimiento (Fidelidad): [id, sexo, año]. El navegador manda el año; si viene una fecha, se
    corta al año.

    - Solo se toca el dato que el archivo trae: opciones.columnas dice qué columnas vinieron («sexo», «nacimiento»). Así
      el sexo y la fecha pueden venir en dos archivos sin que el segundo borre lo del primero. Sin opciones.columnas (un
      pedido armado a mano), los dos.
    - Por defecto, el archivo ACTUALIZA a los clientes que trae (uno parcial, por ejemplo solo los nuevos, no borra a
      nadie). Con opciones.reemplazar, el archivo es la lista entera de ese dato: al terminar se borra lo que vino de
      archivos anteriores y no está en este (lo de Salesforce se queda)."""
    nombre = "persona"
    bytes_por_fila = 60

    def validar_opciones(self, opciones):
        o = super().validar_opciones(opciones)
        columnas = o.get("columnas")
        if isinstance(columnas, list):
            nombres = {str(c) for c in columnas}
            # «edad» (28/12/2026): el navegador pasa la edad a año de nacimiento (este año menos la edad).
            trae_sexo, trae_anio = "sexo" in nombres, bool(nombres & {"nacimiento", "fecha_nacimiento", "anio", "edad"})
            if not trae_sexo and not trae_anio:
                raise CargaInvalida("El archivo de sexo y edad tiene que traer el sexo, la fecha de nacimiento o la edad")
        else:
            trae_sexo = trae_anio = True
        return {**o, "trae_sexo": trae_sexo, "trae_anio": trae_anio, "reemplazar": bool(o.get("reemplazar"))}

    @staticmethod
    def _trae(carga) -> tuple[bool, bool, bool]:
        o = (carga.meta or {}).get("opciones") or {}
        return bool(o.get("trae_sexo", True)), bool(o.get("trae_anio", True)), bool(o.get("reemplazar"))

    def leer(self, f, n: int, meta: dict, opciones: dict):
        f = lista(f, n, 3, 3)
        cliente = numero_de_cliente(f[0], n)
        sexo, ok_sexo = persona.leer_sexo(f[1])
        anio, ok_anio = persona.leer_anio(f[2])
        if not ok_sexo:
            meta["sexo_no_reconocido"] = meta.get("sexo_no_reconocido", 0) + 1
        if not ok_anio:
            meta["fecha_no_leida"] = meta.get("fecha_no_leida", 0) + 1
        return cliente, sexo, anio

    async def guardar(self, db, carga, filas):
        por_cliente = {c: (s, a) for c, s, a in filas}   # si un cliente vino dos veces, vale la última
        ahora = datetime.now(timezone.utc)
        trae_sexo, trae_anio, _r = self._trae(carga)
        # Lo que el archivo no trae no se toca (ni en una fila nueva: queda vacío).
        await db.execute(text(_PERSONA_UPSERT), [
            {"id": c, "sexo": s if trae_sexo else None, "anio": a if trae_anio else None,
             "fs": "a" if (s and trae_sexo) else None, "fa": "a" if (a and trae_anio) else None, "carga": carga.id,
             "ahora": ahora, "ts": trae_sexo, "ta": trae_anio} for c, (s, a) in por_cliente.items()])

    async def terminar(self, db, carga, cierre):
        trae_sexo, trae_anio, reemplazar = self._trae(carga)
        if reemplazar:
            # El archivo es la lista entera de lo que trae: lo de ese dato que vino de un archivo anterior y no está en
            # este, se va (lo de Salesforce se queda: el archivo manda solo donde trae el dato).
            if trae_sexo:
                await db.execute(text("UPDATE vip_cliente_persona SET sexo = NULL, fuente_sexo = NULL "
                                      "WHERE fuente_sexo = 'a' AND carga_id IS DISTINCT FROM :c"), {"c": carga.id})
            if trae_anio:
                await db.execute(text("UPDATE vip_cliente_persona SET anio_nacimiento = NULL, fuente_anio = NULL "
                                      "WHERE fuente_anio = 'a' AND carga_id IS DISTINCT FROM :c"), {"c": carga.id})
        await db.execute(text("DELETE FROM vip_cliente_persona WHERE sexo IS NULL AND anio_nacimiento IS NULL"))
        n = (await db.execute(text(_PERSONA_COBERTURA))).one()
        datos = [x for x, si in (("sexo", trae_sexo), ("fecha de nacimiento", trae_anio)) if si]
        return {"clientes_vip": int(n[0] or 0), "con_sexo": int(n[1] or 0), "con_anio": int(n[2] or 0),
                "en_el_archivo": int(n[3] or 0), "no_son_vip": int(n[4] or 0), "datos": datos,
                "reemplazo": reemplazar,
                "aviso": (f"El archivo era la lista entera de {' y '.join(datos)}: lo que no vino, se borró."
                          if reemplazar else
                          f"Se actualizó {' y '.join(datos)} de los clientes del archivo; los demás quedaron como "
                          "estaban.")}

    def despues(self, carga):
        from app.services.vip_resumenes import servicio as resumenes  # noqa: PLC0415

        async def rearmar():
            await resumenes.despues_de_una_carga(f"sexo y edad {carga.id}")
        return [rearmar]


_PERSONA_UPSERT = """
INSERT INTO vip_cliente_persona (id_cliente, sexo, anio_nacimiento, fuente_sexo, fuente_anio, carga_id, actualizado)
VALUES (:id, :sexo, :anio, :fs, :fa, :carga, :ahora)
ON CONFLICT (id_cliente) DO UPDATE SET
    sexo = CASE WHEN CAST(:ts AS boolean) THEN EXCLUDED.sexo ELSE vip_cliente_persona.sexo END,
    fuente_sexo = CASE WHEN CAST(:ts AS boolean) THEN EXCLUDED.fuente_sexo ELSE vip_cliente_persona.fuente_sexo END,
    anio_nacimiento = CASE WHEN NOT CAST(:ta AS boolean) THEN vip_cliente_persona.anio_nacimiento
                           WHEN EXCLUDED.anio_nacimiento IS NOT NULL THEN EXCLUDED.anio_nacimiento
                           WHEN vip_cliente_persona.fuente_anio = 's' THEN vip_cliente_persona.anio_nacimiento END,
    fuente_anio = CASE WHEN NOT CAST(:ta AS boolean) THEN vip_cliente_persona.fuente_anio
                       WHEN EXCLUDED.anio_nacimiento IS NOT NULL THEN 'a'
                       WHEN vip_cliente_persona.fuente_anio = 's' THEN 's' END,
    carga_id = EXCLUDED.carga_id, actualizado = EXCLUDED.actualizado
"""
# Sobre cuántos clientes VIP hay dato (los de la foto de hoy) y cuántos del archivo no son VIP.
_PERSONA_COBERTURA = """
SELECT (SELECT count(*) FROM vip_clientes),
       (SELECT count(*) FROM vip_cliente_persona p JOIN vip_clientes c USING (id_cliente) WHERE p.sexo IS NOT NULL),
       (SELECT count(*) FROM vip_cliente_persona p JOIN vip_clientes c USING (id_cliente)
         WHERE p.anio_nacimiento IS NOT NULL),
       (SELECT count(*) FROM vip_cliente_persona),
       (SELECT count(*) FROM vip_cliente_persona p WHERE NOT EXISTS (
            SELECT 1 FROM vip_clientes c WHERE c.id_cliente = p.id_cliente))
"""

TIPOS_DE_ARCHIVO["persona"] = Persona()


def opcional(valor, n: int, que: str) -> int | None:
    """Un número que puede venir vacío (None)."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    return round(numero(valor, n, que))


def fecha_de_mes(mes: str):
    from datetime import date  # noqa: PLC0415

    return date(int(mes[:4]), int(mes[5:7]), 1)


async def guardar_parte(db: AsyncSession, carga: VipCargaExtra, filas: list) -> None:
    """Una tanda, en gzip, a vip_carga_partes (la parte siguiente de esa carga)."""
    import gzip  # noqa: PLC0415

    parte = (await db.execute(text("SELECT coalesce(max(parte), -1) + 1 FROM vip_carga_partes WHERE carga_id = :c"),
                              {"c": carga.id})).scalar_one()
    datos = gzip.compress(json.dumps(filas, separators=(",", ":")).encode("utf-8"), compresslevel=6, mtime=0)
    await db.execute(text("INSERT INTO vip_carga_partes (carga_id, parte, filas, datos) VALUES (:c, :p, :n, :d)"),
                     {"c": carga.id, "p": parte, "n": len(filas), "d": datos})


async def leer_partes(db: AsyncSession, carga_id: int) -> list:
    """Todas las filas de las partes de una carga chica (la tienda: unos miles de filas), en orden."""
    import gzip  # noqa: PLC0415

    filas: list = []
    for (datos,) in (await db.execute(text("SELECT datos FROM vip_carga_partes WHERE carga_id = :c ORDER BY parte"),
                                      {"c": carga_id})).all():
        filas.extend(json.loads(gzip.decompress(bytes(datos))))
    return filas


class Tienda(Tipo):
    """La venta de la tienda (inteligencia comercial): [mes, categoría, sucursal, venta, margen, unidades, tickets,
    clientes], con '' = todas (el navegador ya sumó por mes y categoría y por mes y sucursal). Cada carga reemplaza los
    meses que trae. Al terminar, se calcula el peso.

    Las tandas van primero a vip_carga_partes y pasan a vip_tienda_mes recién al terminar, todo junto en la misma
    transacción: una carga que se corta a la mitad no deja meses mezclados (el total del archivo nuevo con categorías del
    viejo) que el peso usaría sin avisar."""
    nombre = "tienda"
    bytes_por_fila = 150

    def validar_opciones(self, opciones):
        o = super().validar_opciones(opciones)
        o["con_iva"] = bool(o.get("con_iva"))
        return o

    def leer(self, f, n, meta, opciones):
        f = lista(f, n, 4, 8)
        f = f + [None] * (8 - len(f))
        mes = mes_de(f[0], n)
        cat = str(f[1] or "").strip()[:120]
        suc = str(f[2] or "").strip()[:80]
        venta = round(numero(f[3], n, "la venta"))
        if abs(venta) >= 2**62:
            raise FilaInvalida(n, "la venta es demasiado grande")
        return (mes, cat, suc, venta, opcional(f[4], n, "el margen"), opcional(f[5], n, "las unidades"),
                opcional(f[6], n, "los tickets"), opcional(f[7], n, "los clientes"))

    async def guardar(self, db, carga, filas):
        # A la espera (vip_carga_partes): lo que usa el peso no cambia hasta que la carga termina.
        await guardar_parte(db, carga, [list(f) for f in filas])

    async def terminar(self, db, carga, cierre):
        from app.services import clientes_vip_tienda as tienda  # noqa: PLC0415

        por = {(m, c, s): x for m, c, s, *x in await leer_partes(db, carga.id)}   # si una fila vino dos veces, la última
        if not por:
            raise CargaInvalida("La carga no trajo ninguna fila de venta")
        meses = sorted({fecha_de_mes(m) for m, _c, _s in por})
        con_iva = bool(((carga.meta or {}).get("opciones") or {}).get("con_iva"))
        # Cada carga reemplaza los meses que trae, de una vez (en la transacción del cierre).
        await db.execute(text("DELETE FROM vip_tienda_mes WHERE mes = ANY(:m)"), {"m": meses})
        await db.execute(text(_TIENDA_UPSERT), [
            {"mes": fecha_de_mes(m), "cat": c, "suc": s, "venta": v, "margen": mg, "unidades": u, "tickets": tk,
             "clientes": cl, "iva": con_iva, "carga": carga.id} for (m, c, s), (v, mg, u, tk, cl) in por.items()])
        # Las partes de esta carga ya pasaron; las de una carga de la tienda más vieja que quedó a la mitad, también se van.
        await db.execute(text("DELETE FROM vip_carga_partes WHERE carga_id = :c OR carga_id IN (SELECT id FROM "
                              "vip_cargas_extra WHERE tipo = 'tienda' AND id < :c)"), {"c": carga.id})
        datos = await tienda.recalcular_peso(db)
        con_iva = bool(((carga.meta or {}).get("opciones") or {}).get("con_iva"))
        return {"meses": [m.strftime("%Y-%m") for m in meses], "con_iva": con_iva,
                "cobertura": {"meses": len(meses), "desde": meses[0].strftime("%Y-%m"),
                              "hasta": meses[-1].strftime("%Y-%m"), "meses_con_vip": len(datos["meses"])}}


_TIENDA_UPSERT = """
INSERT INTO vip_tienda_mes (mes, categoria, sucursal, venta, margen, unidades, tickets, clientes, con_iva, carga_id)
VALUES (:mes, :cat, :suc, :venta, :margen, :unidades, :tickets, :clientes, :iva, :carga)
ON CONFLICT (mes, categoria, sucursal) DO UPDATE SET venta = EXCLUDED.venta, margen = EXCLUDED.margen,
    unidades = EXCLUDED.unidades, tickets = EXCLUDED.tickets, clientes = EXCLUDED.clientes,
    con_iva = EXCLUDED.con_iva, carga_id = EXCLUDED.carga_id
"""

TIPOS_DE_ARCHIVO["tienda"] = Tienda()

MAX_TRIMESTRES = 12
TOPE_MAXIMO = 200_000


class EnPartes(Tipo):
    """Lo grande (la venta de todos los clientes, Loyalty): cada tanda va en gzip a vip_carga_partes. Al terminar se
    lanza el cálculo aparte. La venta de todos los clientes se queda solo con la última carga (cada archivo es el
    resumen entero); Loyalty guarda la historia (ver Loyalty)."""
    calculo = ""

    async def guardar(self, db, carga, filas):
        await guardar_parte(db, carga, filas)

    async def _quedarse_con_la_ultima(self, db, carga) -> None:
        await db.execute(text("DELETE FROM vip_carga_partes WHERE carga_id IN (SELECT id FROM vip_cargas_extra "
                              "WHERE tipo = :t AND id <> :c)"), {"t": self.nombre, "c": carga.id})

    def despues(self, carga):
        from app.services.vip_etapa6 import servicio  # noqa: PLC0415

        async def calcular():
            await servicio.despues_de_una_carga(self.calculo, f"{self.nombre} {carga.id}")
        return [calcular]


def _trimestre_valido(t) -> bool:
    import re  # noqa: PLC0415

    return isinstance(t, str) and re.fullmatch(r"\d{4}-T[1-4]", t) is not None


class Todos(EnPartes):
    """La venta de todos los clientes, ya resumida por el navegador: [id, [venta por trimestre], [meses con compra por
    trimestre]] de los que estuvieron entre los que más compraron (el tope) en alguna ventana de 4 trimestres. Las
    opciones dicen los trimestres y el tope; el cierre, los totales de TODOS los clientes por trimestre."""
    nombre = "todos"
    bytes_por_fila = 70
    calculo = "seleccion"

    def validar_opciones(self, opciones):
        o = super().validar_opciones(opciones)
        trimestres = o.get("trimestres")
        if not isinstance(trimestres, list) or not 1 <= len(trimestres) <= MAX_TRIMESTRES:
            raise CargaInvalida(f"«trimestres» va con 1 a {MAX_TRIMESTRES} trimestres")
        limpios = []
        for x in trimestres:
            if not isinstance(x, dict) or not _trimestre_valido(x.get("t")):
                raise CargaInvalida("Cada trimestre va {t: AAAA-Tn, meses, completo}")
            limpios.append({"t": x["t"], "completo": bool(x.get("completo", True)),
                            "meses": [str(m)[:7] for m in (x.get("meses") or [])][:3]})
        if len({x["t"] for x in limpios}) != len(limpios) or [x["t"] for x in limpios] != sorted(x["t"] for x in limpios):
            raise CargaInvalida("Los trimestres van en orden y sin repetir")
        # Seguidos: un trimestre que falta corre los índices (una «ventana de 4 trimestres» abarcaría 5 de calendario y
        # el placebo dejaría de estar a la distancia que dice). Uno sin datos va igual, como incompleto.
        numeros = [int(x["t"][:4]) * 4 + int(x["t"][6]) - 1 for x in limpios]
        if any(b - a != 1 for a, b in zip(numeros, numeros[1:])):
            raise CargaInvalida("Los trimestres van seguidos: uno sin datos va igual, como incompleto")
        tope = o.get("tope", 50_000)
        if not isinstance(tope, int) or isinstance(tope, bool) or not 100 <= tope <= TOPE_MAXIMO:
            raise CargaInvalida(f"«tope» va de 100 a {TOPE_MAXIMO}")
        return {**o, "trimestres": limpios, "tope": tope}

    def leer(self, f, n, meta, opciones):
        Q = len(opciones.get("trimestres") or [])
        f = lista(f, n, 3, 3)
        cliente = numero_de_cliente(f[0], n)
        if not isinstance(f[1], list) or len(f[1]) != Q or not isinstance(f[2], list) or len(f[2]) != Q:
            raise FilaInvalida(n, f"la venta y los meses van con {Q} trimestres")
        venta = [round(numero(x, n, "la venta"), 2) for x in f[1]]
        meses = []
        for x in f[2]:
            if not isinstance(x, int) or isinstance(x, bool) or not 0 <= x <= 3:
                raise FilaInvalida(n, "los meses con compra van de 0 a 3 por trimestre")
            meses.append(x)
        return [cliente, venta, meses]

    async def terminar(self, db, carga, cierre):
        Q = len(((carga.meta or {}).get("opciones") or {}).get("trimestres") or [])
        totales = cierre.get("totales")
        if not isinstance(totales, list) or len(totales) != Q:
            raise CargaInvalida(f"«totales» va con los {Q} trimestres (los de todos los clientes)")
        limpios = []
        for x in totales:
            if not isinstance(x, dict):
                raise CargaInvalida("Cada total va {venta, compradores, p50, p90, p99}")
            fila = {}
            for k in ("venta", "compradores", "p50", "p90", "p99"):
                v = x.get(k)
                if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
                    raise CargaInvalida(f"«{k}» de un total no es un número")
                fila[k] = v
            if fila["venta"] is None:
                raise CargaInvalida("Falta la venta total de un trimestre")
            limpios.append(fila)
        total = cierre.get("clientes_total")
        if total is not None and (not isinstance(total, int) or isinstance(total, bool) or total < 0):
            raise CargaInvalida("«clientes_total» tiene que ser un número de clientes")
        carga.meta = {**(carga.meta or {}), "cierre": {"totales": limpios, "clientes_total": total}}
        await self._quedarse_con_la_ultima(db, carga)
        return {"clientes_en_el_resumen": carga.filas, "clientes_total": total, "trimestres": Q,
                "cobertura": {"trimestres": Q, "clientes_en_el_resumen": carga.filas, "clientes_total": total}}


TIPOS_DE_ARCHIVO["todos"] = Todos()


class Documentos(Tipo):
    """Las equivalencias número de cliente → cédula (Fidelidad): [id, cédula, país (opcional)]. La cédula se pasa a HMAC
    al leer la fila (clientes_vip_documento.py) y no se guarda en ningún otro lado; si una no se lee, el error dice el
    número de fila. Sin la clave del servidor (VIP_CEDULA_SAL), 409. Cada archivo reemplaza las cédulas de los clientes
    que trae."""
    nombre = "documentos"
    bytes_por_fila = 200

    def validar_opciones(self, opciones):
        from app.services import clientes_vip_documento as documento  # noqa: PLC0415

        clave = documento.clave_del_servidor()
        if not clave:
            raise Conflicto(documento.SIN_CLAVE)
        return {**super().validar_opciones(opciones), "huella_clave": documento.huella_de_la_clave(clave)}

    def leer(self, f, n, meta, opciones):
        from app.services import clientes_vip_documento as documento  # noqa: PLC0415

        clave = documento.clave_del_servidor()
        if not clave:
            raise Conflicto(documento.SIN_CLAVE)
        f = lista(f, n, 2, 3)
        cliente = numero_de_cliente(f[0], n)
        try:
            hashes, nota = documento.hashes(f[1], clave, f[2] if len(f) > 2 else None)
        except documento.DocumentoInvalido as exc:
            raise FilaInvalida(n, str(exc)) from None
        documento.contar(meta, nota)
        return [cliente, hashes]

    async def guardar(self, db, carga, filas):
        from app.services import clientes_vip_documento as documento  # noqa: PLC0415

        await documento.guardar(db, [(i, hs) for i, hs in filas], "d", carga.id)

    async def terminar(self, db, carga, cierre):
        n = (await db.execute(text(
            "SELECT count(DISTINCT d.id_cliente), (SELECT count(*) FROM vip_clientes) FROM vip_cliente_documento d "
            "JOIN vip_clientes c USING (id_cliente)"))).one()
        cont = (carga.meta or {}).get("contadores") or {}
        return {"clientes_vip_con_cedula": int(n[0] or 0), "clientes_vip": int(n[1] or 0),
                "cobertura": persona.con_dato(int(n[0] or 0), int(n[1] or 0)),
                "ambiguas": cont.get("ambigua", 0), "dv_no_cuadra": cont.get("dv_no_cuadra", 0),
                "extranjeras": cont.get("extranjera", 0)}


TIPOS_DE_ARCHIVO["documentos"] = Documentos()


MAX_MESES_LOYALTY = 120


class Loyalty(EnPartes):
    """Los puntos y canjes de Loyalty (Fidelidad): [id, mes, puntos ganados, puntos canjeados, canjes (opcional)]. Solo
    se guardan los clientes VIP (los demás se cuentan y se descartan). Al terminar, el trabajo aparte arma los totales,
    canje y permanencia y los blobs.

    Se guarda la historia: opciones.meses dice qué meses trae el archivo (cada fila tiene que ser de uno de ellos) y
    cada carga reemplaza SOLO esos meses. Si Fidelidad sube un archivo por mes, los meses de antes se quedan (el trabajo
    lee, de cada mes, la carga más nueva que lo trae). Las partes de una carga cuyos meses ya trajeron cargas más nuevas
    se borran."""
    nombre = "loyalty"
    bytes_por_fila = 25
    calculo = "loyalty"

    def validar_opciones(self, opciones):
        o = super().validar_opciones(opciones)
        meses = o.get("meses")
        if not isinstance(meses, list) or not 1 <= len(meses) <= MAX_MESES_LOYALTY:
            raise CargaInvalida(f"«meses» va con los meses que trae el archivo (AAAA-MM, de 1 a {MAX_MESES_LOYALTY})")
        try:
            limpios = sorted({mes_de(m, 0) for m in meses})
        except FilaInvalida:
            raise CargaInvalida("Cada mes de «meses» va AAAA-MM") from None
        return {**o, "meses": limpios}

    def leer(self, f, n, meta, opciones):
        f = lista(f, n, 4, 5)
        cliente = numero_de_cliente(f[0], n)
        mes = mes_de(f[1], n)
        if opciones.get("meses") is not None and mes not in set(opciones["meses"]):
            raise FilaInvalida(n, "el mes no está entre los que se dijeron al empezar la carga")
        g = round(numero(f[2], n, "los puntos ganados", vacio=0.0))
        c = round(numero(f[3], n, "los puntos canjeados", vacio=0.0))
        k = opcional(f[4], n, "los canjes") if len(f) > 4 else None
        if k is not None and k < 0:
            raise FilaInvalida(n, "los canjes no pueden ser negativos")
        return [cliente, mes, g, c, k]

    async def guardar(self, db, carga, filas):
        ids = sorted({f[0] for f in filas})
        vip = {int(i) for (i,) in (await db.execute(text(
            "SELECT DISTINCT id_cliente FROM vip_cliente_mes WHERE id_cliente = ANY(CAST(:ids AS bigint[]))"),
            {"ids": ids})).all()}
        solo_vip = [f for f in filas if f[0] in vip]
        if solo_vip:
            await super().guardar(db, carga, solo_vip)
        return {"no_son_vip": len(filas) - len(solo_vip)}

    async def terminar(self, db, carga, cierre):
        n = (await db.execute(text("SELECT coalesce(sum(filas), 0) FROM vip_carga_partes WHERE carga_id = :c"),
                              {"c": carga.id})).scalar_one()
        meses_carga = list(((carga.meta or {}).get("opciones") or {}).get("meses") or [])
        en_total = await self._podar(db, carga, meses_carga)
        no_vip = ((carga.meta or {}).get("contadores") or {}).get("no_son_vip", 0)
        return {"filas_vip": int(n), "no_son_vip": no_vip, "meses": meses_carga,
                "cobertura": {"filas_vip": int(n), "descartadas": no_vip, "meses_de_esta_carga": len(meses_carga),
                              "meses_en_total": len(en_total), "desde": en_total[0] if en_total else None,
                              "hasta": en_total[-1] if en_total else None}}

    async def _podar(self, db, carga, meses_carga: list[str]) -> list[str]:
        """Borra las partes de las cargas que ya no aportan nada: las que quedaron a la mitad y las «listas» cuyos meses
        ya trajo una carga más nueva. Devuelve todos los meses que quedan (ordenados)."""
        cubiertos = set(meses_carga)
        sobran = []
        for cid, estado, meta in (await db.execute(text(
                "SELECT id, estado, meta FROM vip_cargas_extra WHERE tipo = 'loyalty' AND id <> :c ORDER BY id DESC"),
                {"c": carga.id})).all():
            meta = json.loads(meta) if isinstance(meta, str) else (meta or {})
            meses = set((meta.get("opciones") or {}).get("meses") or [])
            if cid > carga.id:
                # Una más nueva (terminó antes que esta): manda en sus meses; si se está cargando, no se toca.
                if estado == "lista":
                    cubiertos |= meses
                continue
            if estado != "lista" or not (meses - cubiertos):
                sobran.append(cid)          # quedó a la mitad, o todos sus meses ya los trajo una más nueva
                continue
            cubiertos |= meses
        if sobran:
            await db.execute(text("DELETE FROM vip_carga_partes WHERE carga_id = ANY(CAST(:ids AS bigint[]))"),
                             {"ids": sobran})
        return sorted(cubiertos)


TIPOS_DE_ARCHIVO["loyalty"] = Loyalty()


def _si_o_no(valor, n: int) -> bool:
    if isinstance(valor, bool):
        return valor
    t = str(valor if valor is not None else "").strip().lower()
    if t in ("si", "sí", "s", "true", "1", "verdadero", "x", "mp", "propia", "marca propia"):
        return True
    if t in ("no", "n", "false", "0", "falso", "otras marcas", "otra"):
        return False
    raise FilaInvalida(n, "la marca propia va sí o no")


class MarcaPropia(Tipo):
    """El catálogo de marca propia (comercial): [sku, marca propia (sí o no), marca (opcional)]. Cada archivo es el
    catálogo entero: al terminar se borra lo de cargas anteriores y se rearman los meses (la marca propia «Sin dato» de
    una carga se completa con este catálogo)."""
    nombre = "marca_propia"
    bytes_por_fila = 90

    def leer(self, f, n, meta, opciones):
        f = lista(f, n, 2, 3)
        sku = str(f[0] if f[0] is not None else "").strip()
        if not sku or len(sku) > 40:
            raise FilaInvalida(n, "el código del artículo va de 1 a 40 caracteres")
        marca = str(f[2]).strip()[:80] if len(f) > 2 and f[2] not in (None, "") else None
        return [sku, _si_o_no(f[1], n), marca]

    async def guardar(self, db, carga, filas):
        por = {s: (mp, m) for s, mp, m in filas}
        await db.execute(text(
            "INSERT INTO vip_articulo_marca (sku, marca_propia, marca, carga_id) VALUES (:s, :mp, :m, :c) "
            "ON CONFLICT (sku) DO UPDATE SET marca_propia = EXCLUDED.marca_propia, marca = EXCLUDED.marca, "
            "carga_id = EXCLUDED.carga_id"),
            [{"s": s, "mp": mp, "m": m, "c": carga.id} for s, (mp, m) in por.items()])

    async def terminar(self, db, carga, cierre):
        await db.execute(text("DELETE FROM vip_articulo_marca WHERE carga_id IS DISTINCT FROM :c"), {"c": carga.id})
        n, propias = (await db.execute(text("SELECT count(*), count(*) FILTER (WHERE marca_propia) FROM vip_articulo_marca")
                                       )).one()
        return {"articulos": int(n), "de_marca_propia": int(propias), "cobertura": {"articulos": int(n)}}

    def despues(self, carga):
        from app.services.vip_resumenes import servicio as resumenes  # noqa: PLC0415

        async def rearmar():
            await resumenes.despues_de_una_carga(f"marca propia {carga.id}")
        return [rearmar]


TIPOS_DE_ARCHIVO["marca_propia"] = MarcaPropia()


# ---------------------------------------------------------------------------
# Empezar, tandas, terminar
# ---------------------------------------------------------------------------

_HAY_TABLA = {"vista": False}


async def _con_tabla(db: AsyncSession, sql: str, params: dict | None = None):
    """Una consulta a las tablas de la 0131: hasta verlas una vez, en un punto de guardado. Preparando si no están."""
    if _HAY_TABLA["vista"]:
        return (await db.execute(text(sql), params or {})).all()
    try:
        async with db.begin_nested():
            filas = (await db.execute(text(sql), params or {})).all()
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: todavía no están las tablas de la etapa 6 (%s)", type(exc).__name__)
        raise Preparando(PREPARANDO) from None
    _HAY_TABLA["vista"] = True
    return filas


async def hay_tablas(db: AsyncSession) -> bool:
    try:
        await _con_tabla(db, "SELECT 1 FROM vip_cargas_extra LIMIT 1")
    except Preparando:
        return False
    return True


def _tipo(tipo: str) -> Tipo:
    t = TIPOS_DE_ARCHIVO.get(tipo)
    if t is None:
        raise CargaInvalida("Ese tipo de carga no existe. Hay: " + ", ".join(sorted(TIPOS_DE_ARCHIVO)))
    return t


async def empezar(db: AsyncSession, tipo: str, archivo: str, filas_archivo: int, filas: int, opciones: dict,
                  usuario_id: int | None) -> VipCargaExtra:
    """Una carga nueva («cargando»), después de ver que hay lugar en la base."""
    from app.services.espacio import hay_lugar  # noqa: PLC0415

    t = _tipo(tipo)
    if not await hay_tablas(db):
        raise Preparando(PREPARANDO)
    if not isinstance(filas, int) or filas < 1 or filas > 5_000_000:
        raise CargaInvalida("«filas» va de 1 a 5.000.000")
    if not await hay_lugar(db, filas * t.bytes_por_fila):
        raise SinLugar("La base está casi llena y este archivo no entra: avisale a quien administra Core Tienda. "
                       "No se cargó nada.")
    meta = {"opciones": t.validar_opciones(opciones or {})}
    carga = VipCargaExtra(tipo=tipo, archivo=(archivo or "").strip()[:255], filas_archivo=max(0, int(filas_archivo or 0)),
                          filas=0, estado="cargando", meta=meta, subido_por_id=usuario_id)
    db.add(carga)
    await db.commit()
    await db.refresh(carga)
    return carga


# Las opciones que acepta cada tipo al empezar (lo demás se descarta).
OPCIONES = {"tienda": ("con_iva", "columnas", "meses"), "persona": ("columnas", "reemplazar"),
            "documentos": ("columnas",), "todos": ("columnas", "tope", "trimestres"),
            "loyalty": ("columnas", "meses"), "marca_propia": ("columnas",)}


async def carga_abierta(db: AsyncSession, carga_id: int) -> VipCargaExtra:
    if not await hay_tablas(db):
        raise Preparando(PREPARANDO)
    carga = await db.get(VipCargaExtra, carga_id)
    if carga is None:
        raise LookupError("Esa carga no existe")
    if carga.estado != "cargando":
        raise Conflicto("Esa carga ya terminó: empezá una nueva")
    return carga


async def tanda(db: AsyncSession, carga: VipCargaExtra, cuerpo: dict) -> dict:
    """Una tanda: cada fila leída (FilaInvalida con el número de fila si una no se puede) y guardada."""
    t = _tipo(carga.tipo)
    desde = int(cuerpo.get("desde") or 0)
    meta = dict(carga.meta or {})
    contadores = dict(meta.get("contadores") or {})
    opciones = meta.get("opciones") or {}
    filas = [t.leer(f, desde + i + 1, contadores, opciones) for i, f in enumerate(cuerpo["filas"])]
    filas = [f for f in filas if f is not None]
    if filas:
        # Lo que cuenta el tipo al guardar (por ejemplo, Loyalty: los que no son VIP), a los contadores.
        for k, v in (await t.guardar(db, carga, filas) or {}).items():
            contadores[k] = contadores.get(k, 0) + v
    carga.filas += len(cuerpo["filas"])
    meta["contadores"] = contadores
    carga.meta = meta
    await db.commit()
    return {"filas": carga.filas, "contadores": contadores}


async def terminar(db: AsyncSession, carga: VipCargaExtra, cierre: dict) -> tuple[dict, list]:
    """Cierra la carga: lo propio de cada tipo y la carga «lista». Devuelve (lo que se contesta, tareas de fondo)."""
    t = _tipo(carga.tipo)
    resultado = await t.terminar(db, carga, cierre)
    carga.estado = "lista"
    carga.terminada_at = datetime.now(timezone.utc)
    carga.meta = {**(carga.meta or {}), "resultado": resultado}
    await db.commit()
    return {"id": carga.id, "tipo": carga.tipo, "filas": carga.filas, **resultado}, t.despues(carga)


def fila_carga(c: VipCargaExtra) -> dict:
    """Una carga para la lista: sin datos de clientes (meta solo tiene conteos y opciones)."""
    return {"id": c.id, "tipo": c.tipo, "archivo": c.archivo, "filas": c.filas, "filas_archivo": c.filas_archivo,
            "estado": c.estado, "creada": c.created_at.isoformat() if c.created_at else None,
            "terminada": c.terminada_at.isoformat() if c.terminada_at else None,
            "contadores": (c.meta or {}).get("contadores") or {}, "resultado": (c.meta or {}).get("resultado") or {},
            "opciones": (c.meta or {}).get("opciones") or {}}


async def listar(db: AsyncSession, limite: int = 50) -> list[dict]:
    if not await hay_tablas(db):
        raise Preparando(PREPARANDO)
    from sqlalchemy import select  # noqa: PLC0415

    filas = (await db.execute(select(VipCargaExtra).order_by(VipCargaExtra.id.desc()).limit(limite))).scalars().all()
    return [fila_carga(c) for c in filas]


async def ultimas_listas(db: AsyncSession) -> dict[str, VipCargaExtra]:
    """La última carga «lista» de cada tipo."""
    from sqlalchemy import select  # noqa: PLC0415

    filas = (await db.execute(select(VipCargaExtra).where(VipCargaExtra.estado == "lista")
                              .order_by(VipCargaExtra.id.desc()))).scalars().all()
    salida: dict[str, VipCargaExtra] = {}
    for c in filas:
        salida.setdefault(c.tipo, c)
    return salida


# ---------------------------------------------------------------------------
# «Qué falta»
# ---------------------------------------------------------------------------

def _ultima(c: VipCargaExtra | None) -> dict | None:
    if c is None:
        return None
    r = (c.meta or {}).get("resultado") or {}
    return {"id": c.id, "fecha": c.terminada_at.isoformat() if c.terminada_at else None, "filas": c.filas,
            "archivo": c.archivo, "cobertura": r.get("cobertura"), "resultado": r}


def pieza(clave: str, estado: str, ultima: dict | None = None, **extra) -> dict:
    p = PIEZAS[clave]
    return {"clave": clave, "nombre": p["nombre"], "estado": estado, "quien": p["quien"], "tarjeta": p["tarjeta"],
            "columnas": p["columnas"], "aca_va": aca_va(clave) if estado == "falta" else None,
            "ultima": ultima, **extra}


# Las funciones que suman cada pieza al «qué falta» (cada parte suma las suyas). Reciben (db, últimas) y devuelven
# la pieza.
ESTADOS: dict[str, object] = {}


async def _estado_persona(db: AsyncSession, ultimas: dict) -> dict:
    c = ultimas.get("persona")
    n = (await db.execute(text(_PERSONA_COBERTURA))).one()
    vip, con_sexo, con_anio = int(n[0] or 0), int(n[1] or 0), int(n[2] or 0)
    cobertura = {"sexo": persona.con_dato(con_sexo, vip), "edad": persona.con_dato(con_anio, vip),
                 "con_sexo": con_sexo, "con_anio": con_anio, "de": vip}
    hay = con_sexo or con_anio
    return pieza("persona", "cargado" if c and hay else "parcial" if hay else "falta", _ultima(c), cobertura=cobertura)

ESTADOS["persona"] = _estado_persona


async def _estado_tienda(db: AsyncSession, ultimas: dict) -> dict:
    c = ultimas.get("tienda")
    n, desde, hasta, iva = (await db.execute(text(
        "SELECT count(DISTINCT mes), min(mes), max(mes), bool_or(con_iva) FROM vip_tienda_mes"))).one()
    cobertura = {"meses": int(n or 0), "desde": desde.strftime("%Y-%m") if desde else None,
                 "hasta": hasta.strftime("%Y-%m") if hasta else None, "con_iva": bool(iva)}
    return pieza("tienda", "cargado" if n else "falta", _ultima(c), cobertura=cobertura)


def estado_del_calculo(calc: dict) -> str:
    """La palabra de una pieza con cálculo aparte: calculando, falló (con lo anterior a la vista) o cargado."""
    if calc.get("estado") in ("pendiente", "corriendo", "desactualizado"):
        return "calculando"
    return "fallo" if calc.get("estado") == "fallo" else "cargado"


async def _estado_todos(db: AsyncSession, ultimas: dict) -> dict:
    from app.services.vip_etapa6 import servicio  # noqa: PLC0415

    c = ultimas.get("todos")
    if c is None:
        return pieza("todos", "falta", None)
    calc = await servicio.estado(db, "seleccion")
    return pieza("todos", estado_del_calculo(calc), _ultima(c), calculo=calc)


async def _estado_regla(db: AsyncSession, ultimas: dict) -> dict:
    from app.services import clientes_vip_tienda as tienda  # noqa: PLC0415

    cargada = await tienda.leer_calculo(db, "regla:seleccion")
    if cargada and cargada["datos"]:
        return pieza("regla", "cargado", None, regla=cargada["datos"])
    sel = await tienda.leer_calculo(db, "seleccion")
    deducida = ((sel or {}).get("datos") or {}).get("regla")
    if deducida and not deducida.get("aca_va"):
        # Deducida de la venta de todos los clientes: sirve, pero la que vale es la de Fidelidad.
        return {**pieza("regla", "parcial", None, regla=deducida), "aca_va": aca_va("regla")}
    return pieza("regla", "falta", None)

ESTADOS["tienda"] = _estado_tienda
ESTADOS["todos"] = _estado_todos
ESTADOS["regla"] = _estado_regla


async def _estado_documentos(db: AsyncSession, ultimas: dict) -> dict:
    from app.services import clientes_vip_documento as documento  # noqa: PLC0415

    c = ultimas.get("documentos")
    n, vip = (await db.execute(text(
        "SELECT (SELECT count(DISTINCT d.id_cliente) FROM vip_cliente_documento d JOIN vip_clientes v USING (id_cliente)), "
        "(SELECT count(*) FROM vip_clientes)"))).one()
    clave = documento.clave_del_servidor()
    extra = {"cobertura": {"con_cedula": int(n or 0), "de": int(vip or 0), "texto": persona.con_dato(int(n or 0), int(vip or 0))},
             "clave_configurada": bool(clave)}
    huella = (((c.meta or {}).get("opciones") or {}).get("huella_clave")) if c else None
    if clave and huella and huella != documento.huella_de_la_clave(clave):
        extra["aviso"] = AVISO_CAMBIO_LA_CLAVE
        return pieza("documentos", "falta", _ultima(c), **extra)
    if not clave:
        return {**pieza("documentos", "falta", _ultima(c), **extra), "aca_va": documento.ACA_VA_SIN_CLAVE}
    return pieza("documentos", "cargado" if n else "falta", _ultima(c), **extra)


async def _estado_loyalty(db: AsyncSession, ultimas: dict) -> dict:
    from app.services.vip_etapa6 import servicio  # noqa: PLC0415

    c = ultimas.get("loyalty")
    if c is None:
        return pieza("loyalty", "falta", None)
    calc = await servicio.estado(db, "loyalty")
    return pieza("loyalty", estado_del_calculo(calc), _ultima(c), calculo=calc)


async def _estado_marca(db: AsyncSession, ultimas: dict) -> dict:
    c = ultimas.get("marca_propia")
    n = (await db.execute(text("SELECT count(*) FROM vip_articulo_marca"))).scalar_one()
    return pieza("marca_propia", "cargado" if n else "falta", _ultima(c), cobertura={"articulos": int(n)})


async def _estado_salesforce(db: AsyncSession, ultimas: dict) -> dict:
    from app.services import clientes_vip_salesforce as salesforce  # noqa: PLC0415

    e = await salesforce.estado(db)
    if not e["configurada"]:
        return {**pieza("salesforce", "falta", _ultima(ultimas.get("salesforce"))), "aca_va": e.get("aca_va"),
                "configurada": False}
    est = ("calculando" if e["corriendo"] else "parcial" if (e.get("cruce") or {}).get("parcial")
           else "cargado" if e.get("cruce") else "falta")
    salida = pieza("salesforce", est, _ultima(ultimas.get("salesforce")), configurada=True,
                   cruce=e.get("cruce"), ultima_sincronizacion=e.get("ultima"))
    if e.get("aca_va"):
        salida["aca_va"] = e["aca_va"]
    elif est == "falta":
        salida["aca_va"] = ACA_VA_SIN_SINCRONIZAR
    return salida

ESTADOS["documentos"] = _estado_documentos
ESTADOS["loyalty"] = _estado_loyalty
ESTADOS["marca_propia"] = _estado_marca
ESTADOS["salesforce"] = _estado_salesforce


async def estado(db: AsyncSession) -> dict:
    """De cada pieza de la etapa 6: falta, cargado, parcial o calculando; qué falta y quién lo pasa; la última carga
    (fecha, filas y cobertura). Sin datos de clientes."""
    if not await hay_tablas(db):
        raise Preparando(PREPARANDO)
    ultimas = await ultimas_listas(db)
    piezas = []
    for clave in PIEZAS:
        f = ESTADOS.get(clave)
        if f is None:
            piezas.append(pieza(clave, "cargado" if clave in ultimas else "falta", _ultima(ultimas.get(clave))))
            continue
        try:
            piezas.append(await f(db, ultimas))
        except SQLAlchemyError as exc:   # una tabla de una parte que todavía no está
            logger.warning("clientes_vip: el estado de %s no se pudo leer (%s)", clave, type(exc).__name__)
            piezas.append(pieza(clave, "falta", _ultima(ultimas.get(clave))))
    return {"piezas": piezas, "faltan": [p["clave"] for p in piezas if p["estado"] == "falta"]}


# ---------------------------------------------------------------------------
# La ficha
# ---------------------------------------------------------------------------

GRUPO_CHICO = 10
# El aviso del grupo chico en la ficha de Loyalty (con código en vip_textos: la pantalla lo traduce).
AVISO_GRUPO_CHICO = f"El grupo tiene menos de {GRUPO_CHICO} clientes: solo cuántos son."


def _loyalty_de_un_grupo(cols, ids) -> dict:
    """Lo de Loyalty de esos clientes en los meses del blob (todos juntos): cuántos tuvieron movimientos, cuántos
    canjearon (y qué parte del grupo), los puntos y los canjes. Solo totales."""
    from bisect import bisect_left  # noqa: PLC0415

    g = c = k = socios = con_canje = 0
    for x in ids:
        i = bisect_left(cols["ids"], x)
        if i < len(cols["ids"]) and cols["ids"][i] == x:
            socios += 1
            g += cols["ganados"][i]
            c += cols["canjeados"][i]
            k += cols["canjes"][i]
            con_canje += cols["canjes"][i] > 0 or cols["canjeados"][i] > 0
    return {"clientes": len(ids), "con_movimientos": socios, "puntos_ganados": int(g), "puntos_canjeados": int(c),
            "canjes": int(k), "canjearon": con_canje,
            "pct_que_canjeo": round(100 * con_canje / len(ids), 1) if ids else None}


async def resumen_de_loyalty(db: AsyncSession, mes: str | None, filtro) -> dict:
    """Lo guardado de Loyalty (vip_calculo, «loyalty») y, con el filtro general, lo del grupo en los meses del blob
    «loyalty:clientes» (hasta 12) junto a lo MISMO de todos los VIP del perfil (la misma medida, los mismos meses y la
    misma base: así se comparan). El grupo sale del perfil del mes pedido (o del último). Solo totales; con menos de
    10 clientes, solo cuántos son."""
    from app.services import clientes_vip_filtro as filtro_vip  # noqa: PLC0415
    from app.services import clientes_vip_tienda as tienda  # noqa: PLC0415
    from app.services.clientes_vip_reglas import mes_de as fecha_del_mes  # noqa: PLC0415
    from app.services.vip_etapa6 import servicio  # noqa: PLC0415
    from app.services.vip_resumenes import perfil as pf  # noqa: PLC0415

    ultimas = await ultimas_listas(db)
    calc = await servicio.estado(db, "loyalty")
    if "loyalty" not in ultimas:
        return {"aca_va": aca_va("loyalty"), "estado": calc}
    guardado = await tienda.leer_calculo(db, "loyalty")
    datos = (guardado or {}).get("datos")
    if not datos:
        if calc.get("estado") == "fallo":
            return {"fallo": True, "estado": calc,
                    "mensaje": ("No se pudo calcular Loyalty: " + (calc.get("error") or "error")
                                + ". Se vuelve a calcular con la próxima carga.")}
        return {"calculando": True, "estado": calc, "mensaje": "Se está calculando Loyalty (unos minutos después de la carga)."}
    salida = {**datos, "estado": calc,
              "desactualizado": calc.get("estado") in ("desactualizado", "pendiente", "corriendo")}
    if calc.get("estado") == "fallo":
        # Lo anterior queda, más tenue y con el aviso (antes se veía como si fuera de la carga nueva).
        salida.update({"fallo": True, "desactualizado": True,
                       "mensaje": tienda.FALLO_CON_ANTERIOR.format(que="Loyalty", error=calc.get("error") or "error")})
    if mes:
        salida["mes_pedido"] = next((x for x in datos.get("meses") or [] if x["mes"] == mes), None)
    if filtro is None or filtro.vacio():
        return salida
    m, _ultimo, perfil, pos = await filtro_vip.grupo(db, fecha_del_mes(mes) if mes else None, filtro)
    ids = [perfil.ids[i] for i in pos]
    filas = await _con_tabla(db, "SELECT datos FROM vip_por_cliente WHERE clave = 'loyalty:clientes'")
    grupo = {"texto": filtro_vip.texto(filtro, perfil.sucursales), "clientes": len(ids), "mes_del_grupo": perfil.mes,
             "sobre": filtro_vip.sobre_cuantos(len(ids), len(perfil), m)}
    if len(ids) < GRUPO_CHICO:
        grupo["aviso"] = AVISO_GRUPO_CHICO
    elif filas:
        meta, cols = pf.desempaquetar(bytes(filas[0][0]))
        grupo.update({"desde": meta.get("desde"), "hasta": meta.get("hasta"), **_loyalty_de_un_grupo(cols, ids)})
        # Lo mismo de todos los VIP del perfil de ese mes: la misma medida (los meses del blob, sobre todos los del
        # grupo), para comparar el grupo con algo que se mide igual (no con el % de un solo mes del total).
        salida["todos_los_vip"] = {"desde": meta.get("desde"), "hasta": meta.get("hasta"),
                                   **_loyalty_de_un_grupo(cols, list(perfil.ids))}
        grupo["regla"] = (f"{desde_hasta(str(meta.get('desde')), str(meta.get('hasta'))).capitalize()}: qué parte del "
                          "grupo canjeó al menos una vez (sobre todos los del grupo), al lado de lo mismo de todos los VIP "
                          f"del perfil de {mes_en_palabras(str(perfil.mes))}.")
    salida["grupo"] = grupo
    return salida


async def estado_marca_propia(db: AsyncSession) -> dict:
    """El catálogo y la cobertura de la venta VIP por artículo (lo calcula la etapa 2 al armar los meses)."""
    import gzip as gz_  # noqa: PLC0415

    n, propias = (await db.execute(text("SELECT count(*), count(*) FILTER (WHERE marca_propia) FROM vip_articulo_marca")
                                   )).one()
    fila = (await db.execute(text("SELECT datos FROM vip_resumen WHERE clave = 'calidad'"))).first()
    cobertura = json.loads(gz_.decompress(bytes(fila[0]))).get("marca_propia") if fila else None
    salida = {"articulos": int(n), "de_marca_propia": int(propias), "cobertura": cobertura,
              "regla": REGLA_MARCA_PROPIA}
    if not n:
        salida["aca_va"] = aca_va("marca_propia")
    return salida


async def loyalty_de(db: AsyncSession, id_cliente: int) -> dict | None:
    """Lo de Loyalty de 12 meses de un cliente (ganados, canjeados, canjes, último canje), del blob «loyalty:clientes».
    None si no hay Loyalty cargado (o la tabla todavía no está)."""
    from bisect import bisect_left  # noqa: PLC0415

    from app.services.vip_resumenes import perfil as pf  # noqa: PLC0415

    try:
        filas = await _con_tabla(db, "SELECT datos FROM vip_por_cliente WHERE clave = 'loyalty:clientes'")
    except Preparando:
        return None
    if not filas:
        return None
    meta, cols = pf.desempaquetar(bytes(filas[0][0]))
    i = bisect_left(cols["ids"], int(id_cliente))
    base = {"desde": meta.get("desde"), "hasta": meta.get("hasta")}
    if i >= len(cols["ids"]) or cols["ids"][i] != int(id_cliente):
        return {**base, "socio": False,
                "texto": (f"Sin movimientos de Loyalty {desde_hasta(str(base['desde']), str(base['hasta']))} (lo que "
                          "trajo Loyalty).")}
    u = int(cols["ultimo_canje"][i])
    return {**base, "socio": True, "puntos_ganados": int(cols["ganados"][i]), "puntos_canjeados": int(cols["canjeados"][i]),
            "canjes": int(cols["canjes"][i]), "ultimo_canje": f"{u // 100:04d}-{u % 100:02d}" if u else None}


async def persona_de(db: AsyncSession, id_cliente: int, anio: int) -> dict | None:
    """Lo de la persona para la ficha: el sexo, el tramo de hoy, la edad aproximada como rango (n−1 o n) y de dónde
    vino cada uno. Nunca la fecha. None si no hay dato (o la tabla todavía no está)."""
    try:
        filas = await _con_tabla(db, "SELECT sexo, anio_nacimiento, fuente_sexo, fuente_anio FROM vip_cliente_persona "
                                     "WHERE id_cliente = :i", {"i": int(id_cliente)})
    except Preparando:
        return None
    if not filas:
        return None
    sexo, anio_nac, fs, fa = filas[0]
    edad = persona.edad_aproximada(anio_nac, anio)
    return {"sexo": persona.SEXOS[sexo] if sexo else None, "tramo": edad["tramo"] if edad else None,
            "edad_aproximada": {"desde": edad["desde"], "hasta": edad["hasta"], "texto": edad["texto"]} if edad else None,
            "fecha_rara": persona.es_rara(anio_nac, anio),
            "fuente_sexo": persona.nombre_fuente(fs), "fuente_edad": persona.nombre_fuente(fa),
            "regla": persona.REGLA_EDAD}
