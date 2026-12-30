"""Clientes VIP, etapa 6, parte 2 (tarjeta #15): el peso de los VIP en la venta de la tienda, la regla con que se eligió
a los VIP y lo guardado de «quiénes serían VIP hoy». Sin numpy (lo usa la API).

El peso es una cuenta exacta (no una estimación): la venta VIP (vip_cliente_mes, sin las cuentas excluidas) sobre la
venta de la tienda (vip_tienda_mes, de inteligencia comercial), por mes; por categoría y por sucursal, la de
vip_mes_dimension sobre la de la tienda, con los nombres cruzados por `clave_de_nombre` (lo que no cruza se lista, con
lo que pesa). Si la tienda vino CON IVA, hay dos tasas (10% y 22%) y no se puede pasar a sin IVA con una sola: el peso
va como rango [VIP × 1,10 / T ; VIP × 1,22 / T], marcado «Estimación» con la regla al pie.

Se calcula al terminar la carga de la tienda y queda en vip_calculo («tienda:peso») con su huella (las cargas VIP y la
de la tienda). Si cambió la huella, se recalcula la primera vez que se pide: dos consultas chicas.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
from datetime import date, datetime, timezone

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.clientes_vip_reglas import EXCLUIDOS, clave_de_nombre, mes_en_palabras, nombre_mes

logger = logging.getLogger(__name__)

# Con IVA: la venta exenta (frutas y verduras frescas, leche…) va × 1,00, la de tasa mínima × 1,10 y la básica × 1,22.
IVA_MIN, IVA_MAX = 1.00, 1.22
MESES_PESO = 36  # tres años: lo que muestra el gráfico con los años superpuestos (30/12/2026)
REGLA_PESO = ("El peso es la venta de los clientes VIP sobre la venta de la tienda del mismo mes (y de la misma categoría "
              "o sucursal, con los nombres cruzados sin tildes ni mayúsculas). La venta VIP es sin IVA.")
REGLA_IVA = ("Estimación: la venta de la tienda vino con IVA y no se puede pasar a sin IVA con una sola tasa (hay venta "
             "exenta, de tasa mínima, 10%, y de tasa básica, 22%): el peso va como rango, entre la venta VIP × 1,00 y "
             "× 1,22 sobre la de la tienda. La variación contra el año anterior, si los dos meses vinieron con IVA, va "
             "como el rango más ancho (sin suponer la misma mezcla de IVA los dos años).")
NO_SE_COMPARA_IVA = ("No se compara con el mismo mes del año anterior: un mes vino con IVA y el otro sin IVA (son dos "
                     "cargas distintas de la tienda).")
ACA_VA_TIENDA = ("Acá va: falta la venta total de la tienda por mes y categoría (y sucursal, si viene); la pasa "
                 "inteligencia comercial.")
PESO_MINIMO_LISTA = 0.001   # lo que no cruza se lista si pesa 0,1% o más


# Textos fijos que la pantalla traduce con su código (vip_textos.py, pedido #43).
ACA_VA_SIN_MESES_EN_COMUN = ("Acá va: la venta de la tienda no tiene ningún mes en común con los meses VIP cargados; la pasa "
                             "inteligencia comercial.")


def _pct(x: float | None, base: float | None, dec: int = 2) -> float | None:
    if x is None or not base:
        return None
    return round(100 * float(x) / float(base), dec)


def _var(ahora: float | None, antes: float | None) -> float | None:
    if ahora is None or antes is None or antes <= 0:
        return None
    return round(100 * (ahora / antes - 1), 1)


def _menos_un_anio(mes: str) -> str:
    return f"{int(mes[:4]) - 1:04d}{mes[4:]}"


def peso_de(vip: float, tienda: float, con_iva: bool) -> dict:
    """{"pct", "rango"}: el peso exacto o, si la tienda vino con IVA, el rango."""
    if not tienda or tienda <= 0:
        return {"pct": None, "rango": None}
    if con_iva:
        lo, hi = _pct(vip * IVA_MIN, tienda), _pct(vip * IVA_MAX, tienda)
        return {"pct": round((lo + hi) / 2, 2), "rango": [lo, hi]}
    return {"pct": _pct(vip, tienda), "rango": None}


def frase(mes: str, tienda_var: float | None, vip_var: float | None) -> str | None:
    """«La tienda creció X% y los VIP Y%: Y−X puntos es lo propio del grupo»."""
    if tienda_var is None or vip_var is None:
        return None

    def verbo(x):
        return "creció" if x >= 0 else "cayó"

    def n(x):
        return f"{abs(x):.1f}".replace(".", ",")
    dif = vip_var - tienda_var
    return (f"En {nombre_mes(date(int(mes[:4]), int(mes[5:7]), 1))}, contra el mismo mes del año anterior, la tienda "
            f"{verbo(tienda_var)} {n(tienda_var)}% y los VIP {'crecieron' if vip_var >= 0 else 'cayeron'} {n(vip_var)}%: "
            f"{'+' if dif >= 0 else '−'}{n(dif)} puntos es lo propio del grupo.")


def _cruce(vip: dict[str, int], tienda: dict[str, int], con_iva: bool) -> dict:
    """Por categoría o sucursal: el peso de cada una (por su clave) y lo que no cruza de cada lado, con lo que pesa."""
    vk: dict[str, list] = {}
    for nombre, v in vip.items():
        x = vk.setdefault(clave_de_nombre(nombre), [nombre, 0])
        x[1] += v
    tk: dict[str, list] = {}
    for nombre, v in tienda.items():
        x = tk.setdefault(clave_de_nombre(nombre), [nombre, 0])
        x[1] += v
    filas = []
    for k in sorted(set(vk) & set(tk), key=lambda k: -tk[k][1]):
        filas.append({"valor": tk[k][0], "vip": vk[k][1], "tienda": tk[k][1], **peso_de(vk[k][1], tk[k][1], con_iva)})
    total_v, total_t = sum(vip.values()) or 0, sum(tienda.values()) or 0
    no_v = [{"valor": vk[k][0], "venta": vk[k][1], "pct_de_la_venta_vip": _pct(vk[k][1], total_v, 1)}
            for k in sorted(set(vk) - set(tk), key=lambda k: -vk[k][1])
            if total_v and vk[k][1] >= PESO_MINIMO_LISTA * total_v]
    no_t = [{"valor": tk[k][0], "venta": tk[k][1], "pct_de_la_venta_tienda": _pct(tk[k][1], total_t, 1)}
            for k in sorted(set(tk) - set(vk), key=lambda k: -tk[k][1])
            if total_t and tk[k][1] >= PESO_MINIMO_LISTA * total_t]
    return {"filas": filas, "no_cruzan": {"vip": no_v, "tienda": no_t}}


def calcular_peso(vip_mes: dict[str, int], vip_dim: dict[tuple[str, str], dict[str, int]],
                  tienda: list[tuple[str, str, str, int, bool]]) -> dict:
    """El peso, puro. `vip_mes`: mes → venta VIP; `vip_dim`: (mes, «categoria» | «sucursal») → valor → venta;
    `tienda`: (mes, categoría, sucursal, venta, con_iva), con '' = todas."""
    total_t: dict[str, int] = {}
    por_cat: dict[str, dict[str, int]] = {}
    por_suc: dict[str, dict[str, int]] = {}
    con_iva: dict[str, bool] = {}
    sumas_cat: dict[str, int] = {}
    for mes, cat, suc, venta, iva in tienda:
        con_iva[mes] = con_iva.get(mes, False) or bool(iva)
        if cat == "" and suc == "":
            total_t[mes] = venta
        elif suc == "":
            por_cat.setdefault(mes, {})[cat] = venta
            sumas_cat[mes] = sumas_cat.get(mes, 0) + venta
        elif cat == "":
            por_suc.setdefault(mes, {})[suc] = venta
    for mes, s in sumas_cat.items():   # sin la fila del total, la suma de las categorías
        total_t.setdefault(mes, s)
    meses = sorted(m for m in total_t if m in vip_mes)[-MESES_PESO:]
    filas = []
    for mes in meses:
        v, t_ = vip_mes[mes], total_t[mes]
        antes = _menos_un_anio(mes)
        p = peso_de(v, t_, con_iva[mes])
        pa = peso_de(vip_mes[antes], total_t[antes], con_iva[antes]) if antes in vip_mes and antes in total_t else None
        # Un mes con IVA y el otro sin IVA no se comparan (ni el peso ni la tienda): el aviso va en lugar de la
        # variación. Antes iba la variación en puntos con un rango y, al lado, el aviso de que no se comparaba.
        mismo_iva = antes not in con_iva or con_iva[antes] == con_iva[mes]
        puntos = None
        if mismo_iva and pa and pa["pct"] is not None and p["pct"] is not None:
            rango = None
            if p["rango"] or pa["rango"]:
                # La resta de dos rangos, sin suponer la misma mezcla de IVA los dos años: de lo más bajo de este menos
                # lo más alto del anterior a lo más alto de este menos lo más bajo del anterior (siempre en orden).
                bajo, alto = p["rango"] or [p["pct"], p["pct"]], pa["rango"] or [pa["pct"], pa["pct"]]
                rango = [round(bajo[0] - alto[1], 2), round(bajo[1] - alto[0], 2)]
            puntos = {"valor": round(p["pct"] - pa["pct"], 2), "rango": rango}
        # La variación de la tienda, también solo entre dos meses que vinieron igual.
        tv = _var(t_, total_t.get(antes)) if antes in total_t and mismo_iva else None
        vv = _var(v, vip_mes.get(antes)) if antes in vip_mes else None
        filas.append({"mes": mes, "venta_vip": v, "venta_tienda": t_, "con_iva": con_iva[mes], **p,
                      "variacion_puntos": puntos, "tienda_var_pct": tv, "vip_var_pct": vv, "frase": frase(mes, tv, vv),
                      "aviso": None if mismo_iva else NO_SE_COMPARA_IVA})
    detalle = {}
    for mes in meses:
        detalle[mes] = {"categoria": _cruce(vip_dim.get((mes, "categoria"), {}), por_cat.get(mes, {}), con_iva[mes]),
                        "sucursal": (_cruce(vip_dim.get((mes, "sucursal"), {}), por_suc[mes], con_iva[mes])
                                     if mes in por_suc else None)}
    alguno_con_iva = any(con_iva.get(m) for m in meses)
    return {"meses": filas, "detalle": detalle, "con_iva": alguno_con_iva, "es_estimacion": alguno_con_iva,
            "regla": REGLA_PESO + (" " + REGLA_IVA if alguno_con_iva else ""),
            "sin_vip": sorted(m for m in total_t if m not in vip_mes)[-12:]}


# ---------------------------------------------------------------------------
# Con la base
# ---------------------------------------------------------------------------

# La huella: lo que cambia el peso (las cargas VIP y la venta de la tienda). Dos consultas chicas.
_HUELLA = """
SELECT md5(concat_ws('|',
    (SELECT concat_ws(',', count(*), max(id), sum(filas), max(terminada_at)) FROM vip_cargas),
    (SELECT concat_ws(',', count(*), max(carga_id), sum(venta), bool_or(con_iva)) FROM vip_tienda_mes)))
"""
_VIP_MES = "SELECT mes, sum(venta) FROM vip_cliente_mes WHERE NOT (id_cliente = ANY(CAST(:excl AS bigint[]))) GROUP BY mes"
_VIP_DIM = "SELECT mes, dimension, valor, venta FROM vip_mes_dimension WHERE dimension IN ('categoria', 'sucursal')"
_TIENDA = "SELECT mes, categoria, sucursal, venta, con_iva FROM vip_tienda_mes"
_LEER = "SELECT datos, huella, estado, terminado_at FROM vip_calculo WHERE clave = :c"
_GUARDAR = """
INSERT INTO vip_calculo (clave, datos, huella, version, estado, terminado_at, error)
VALUES (:c, :d, :h, 1, 'lista', :ahora, NULL)
ON CONFLICT (clave) DO UPDATE SET datos = EXCLUDED.datos, huella = EXCLUDED.huella, estado = 'lista',
    terminado_at = EXCLUDED.terminado_at, error = NULL
"""


def _mes(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def gz(datos) -> bytes:
    return gzip.compress(json.dumps(datos, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8"),
                         compresslevel=6, mtime=0)


def de_gz(blob) -> dict | None:
    return json.loads(gzip.decompress(bytes(blob))) if blob is not None else None


async def huella_peso(db: AsyncSession) -> str:
    return (await db.execute(text(_HUELLA))).scalar_one()[:32]


async def recalcular_peso(db: AsyncSession, guardar: bool = True) -> dict:
    """Calcula el peso con lo que hay en la base y (si `guardar`) lo guarda, sin commit."""
    h = await huella_peso(db)
    vip_mes = {_mes(m): int(v or 0) for m, v in (await db.execute(text(_VIP_MES), {"excl": sorted(EXCLUIDOS)})).all()}
    vip_dim: dict[tuple[str, str], dict[str, int]] = {}
    for m, dim, valor, venta in (await db.execute(text(_VIP_DIM))).all():
        vip_dim.setdefault((_mes(m), dim), {})[valor] = int(venta or 0)
    tienda = [(_mes(m), c or "", s or "", int(v or 0), bool(i)) for m, c, s, v, i in (await db.execute(text(_TIENDA))).all()]
    datos = calcular_peso(vip_mes, vip_dim, tienda)
    datos["calculado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if guardar:
        await db.execute(text(_GUARDAR), {"c": "tienda:peso", "d": gz(datos), "h": h,
                                          "ahora": datetime.now(timezone.utc)})
    return datos


async def peso(db: AsyncSession, mes: str | None = None, guardar: bool = True) -> dict:
    """El peso guardado (o recalculado si cambió la huella), con el detalle del mes pedido (o el último). Con `guardar`
    falso (el chat de Valentina, que no es dueño de la transacción), lo recalculado no se guarda."""
    hay = (await db.execute(text("SELECT count(*) FROM vip_tienda_mes"))).scalar_one()
    if not hay:
        return {"aca_va": ACA_VA_TIENDA, "meses": []}
    fila = (await db.execute(text(_LEER), {"c": "tienda:peso"})).first()
    h = await huella_peso(db)
    if fila is None or fila[1] != h or fila[0] is None:
        datos = await recalcular_peso(db, guardar)
        if guardar:
            await db.commit()
    else:
        datos = de_gz(fila[0])
    meses = [x["mes"] for x in datos["meses"]]
    if not meses:
        return {"aca_va": ACA_VA_SIN_MESES_EN_COMUN, "meses": [], "sin_vip": datos.get("sin_vip")}
    elegido = mes if mes in meses else meses[-1]
    if mes and mes not in meses:
        aviso = f"No hay venta de la tienda de {mes_en_palabras(mes)}: muestro {mes_en_palabras(elegido)}."
    else:
        aviso = None
    return {"meses": datos["meses"], "mes": elegido, "detalle": datos["detalle"].get(elegido), "con_iva": datos["con_iva"],
            "es_estimacion": datos["es_estimacion"], "regla": datos["regla"], "aviso": aviso,
            "sin_vip": datos.get("sin_vip"), "calculado": datos.get("calculado")}


# ---------------------------------------------------------------------------
# La regla de selección (la carga Fidelidad) y lo guardado de la selección
# ---------------------------------------------------------------------------

TRIMESTRES_DE_MAS = ("Con esos meses la regla toca {n} trimestres y se calcula con 4 como máximo: la venta de todos los "
                     "clientes viene por trimestre. Elegí meses que empiecen en enero, abril, julio u octubre (por "
                     "ejemplo, de octubre a septiembre) o una ventana más corta.")
MESES_MIN_DE_MAS = ("Los meses mínimos con compra ({mm}) no pueden ser más que los meses que se miran ({meses}, con los "
                    "trimestres enteros): nadie calificaría.")


def trimestres_de_la_ventana(desde: str, hasta: str) -> int:
    """Cuántos trimestres cubren la ventana de «desde» a «hasta» (AAAA-MM)."""
    def q(m: str) -> int:
        return int(m[:4]) * 4 + (int(m[5:7]) - 1) // 3
    return q(hasta) - q(desde) + 1


def validar_regla(cuerpo: dict) -> dict:
    """{desde, hasta (AAAA-MM), criterio: top | monto, n | monto_min, meses_min}. ValueError con qué está mal."""
    def mes(x, que):
        t = str(x or "").strip()
        if len(t) != 7 or t[4] != "-" or not (t[:4].isdecimal() and t[5:].isdecimal()) or not 1 <= int(t[5:]) <= 12:
            raise ValueError(f"«{que}» va AAAA-MM")
        return t
    desde, hasta = mes(cuerpo.get("desde"), "desde"), mes(cuerpo.get("hasta"), "hasta")
    if hasta < desde:
        raise ValueError("«hasta» no puede ser antes de «desde»")
    meses = (int(hasta[:4]) * 12 + int(hasta[5:])) - (int(desde[:4]) * 12 + int(desde[5:])) + 1
    if meses > 12:
        raise ValueError("La ventana de la regla va de 1 a 12 meses")
    # La venta de todos los clientes viene por trimestre: la ventana se calcula con los trimestres que la cubren, y no
    # pueden ser más de 4 (12 meses que no empiezan con un trimestre tocan 5). Antes se aceptaba y, minutos después,
    # toda Selección pasaba a «Acá va».
    trimestres = trimestres_de_la_ventana(desde, hasta)
    if trimestres > 4:
        raise ValueError(TRIMESTRES_DE_MAS.format(n=trimestres))
    criterio = cuerpo.get("criterio")
    if criterio not in ("top", "monto"):
        raise ValueError("«criterio» va top (los N que más compraron) o monto (los que compraron un monto mínimo)")
    regla = {"desde": desde, "hasta": hasta, "criterio": criterio}
    if criterio == "top":
        n = cuerpo.get("n")
        if n is not None and (not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 200_000):
            raise ValueError("«n» va de 1 a 200.000 (vacío: la cantidad de VIP de hoy)")
        regla["n"] = n
    else:
        m = cuerpo.get("monto_min")
        if not isinstance(m, (int, float)) or isinstance(m, bool) or m <= 0:
            raise ValueError("«monto_min» tiene que ser un monto mayor que cero")
        regla["monto_min"] = float(m)
    mm = cuerpo.get("meses_min", 0) or 0
    if not isinstance(mm, int) or isinstance(mm, bool) or not 0 <= mm <= 12:
        raise ValueError("«meses_min» va de 0 a 12")
    if mm > 3 * trimestres:
        raise ValueError(MESES_MIN_DE_MAS.format(mm=mm, meses=3 * trimestres))
    regla["meses_min"] = mm
    return regla


async def guardar_regla(db: AsyncSession, regla: dict, usuario_id: int | None) -> dict:
    datos = {**regla, "cargada_por": usuario_id, "cargada": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    h = hashlib.sha256(json.dumps(regla, sort_keys=True).encode()).hexdigest()[:16]
    await db.execute(text(_GUARDAR), {"c": "regla:seleccion", "d": gz(datos), "h": h, "ahora": datetime.now(timezone.utc)})
    await db.commit()
    return datos


async def seleccion_guardada(db: AsyncSession) -> dict:
    """Quiénes serían VIP hoy, como lo contestan GET /tienda/seleccion y Valentina: el «Acá va» si falta la venta de
    todos los clientes; «calculando» o «fallo» (con su motivo) si todavía no hay nada guardado; si no, lo calculado,
    «desactualizado» mientras se recalcula (o si quedó trabado y lo relanza la revisión). Solo totales."""
    from app.services import clientes_vip_otras_cargas as otras  # noqa: PLC0415
    from app.services.vip_etapa6 import servicio as etapa6  # noqa: PLC0415

    calc = await etapa6.estado(db, "seleccion")
    guardado = await leer_calculo(db, "seleccion")
    regla = await leer_calculo(db, "regla:seleccion")
    ultimas = await otras.ultimas_listas(db)
    datos = (guardado or {}).get("datos")
    salida = {"estado": calc, "regla_cargada": (regla or {}).get("datos")}
    if "todos" not in ultimas:
        return {**salida, "aca_va": otras.aca_va("todos")}
    if not datos:
        if calc.get("estado") == "fallo":
            return {**salida, "aca_va": None, "fallo": True,
                    "mensaje": ("No se pudo calcular quiénes serían VIP hoy: " + (calc.get("error") or "error")
                                + ". Se vuelve a calcular con la próxima carga.")}
        return {**salida, "aca_va": None, "calculando": True,
                "mensaje": "Se está calculando quiénes serían VIP hoy (unos minutos después de la carga)."}
    if calc.get("estado") == "fallo":
        return {**salida, **datos, "fallo": True, "desactualizado": True,
                "mensaje": FALLO_CON_ANTERIOR.format(que="quiénes serían VIP hoy", error=calc.get("error") or "error")}
    return {**salida, **datos, "desactualizado": calc.get("estado") in ("desactualizado", "pendiente", "corriendo")}


# Lo calculado antes queda a la vista, más tenue, con esto arriba (sin esto se veía como si fuera de los datos nuevos).
FALLO_CON_ANTERIOR = ("El último cálculo de {que} no terminó ({error}): lo que se ve es del cálculo anterior, con los "
                      "datos de antes.")


LISTA_DESACTUALIZADA = ("La lista es del último cálculo y desde entonces cambiaron los datos (la lista VIP, la venta de "
                        "todos los clientes o la regla): se está recalculando.")


async def lista(db: AsyncSession, quien: str) -> tuple[list[int] | None, str | None, str | None]:
    """(los ids de «seleccion:entran» o «seleccion:salen», ordenados; la huella del cálculo; un aviso):

    - (None, None, el «Acá va») si el cálculo no se pudo hacer (el número de cliente no cruza, la regla no llega al
      60%): una lista vacía diría «0 clientes» y parecería que nadie deja de calificar.
    - (None, None, None) si todavía no está calculado.
    - Los ids con LISTA_DESACTUALIZADA si cambiaron los datos desde el cálculo."""
    from app.services.vip_etapa6 import servicio  # noqa: PLC0415
    from app.services.vip_resumenes import perfil as pf  # noqa: PLC0415

    calc = await leer_calculo(db, "seleccion")
    aca_va = ((calc or {}).get("datos") or {}).get("aca_va")
    if aca_va:
        return None, None, aca_va
    try:
        async with db.begin_nested():
            fila = (await db.execute(text("SELECT datos, huella FROM vip_por_cliente WHERE clave = :c"),
                                     {"c": f"seleccion:{quien}"})).first()
            actual = await servicio.huella_actual(db, "seleccion") if fila is not None else None
    except SQLAlchemyError:
        return None, None, None
    if fila is None:
        return None, None, None
    _meta, cols = pf.desempaquetar(bytes(fila[0]))
    return [int(x) for x in cols["ids"]], fila[1], (None if actual == fila[1] else LISTA_DESACTUALIZADA)


async def leer_calculo(db: AsyncSession, clave: str) -> dict | None:
    """Una fila de vip_calculo: {datos, huella, estado, error, segundos, pico_mb, terminado}. None si no está (o la
    tabla todavía no)."""
    try:
        async with db.begin_nested():
            fila = (await db.execute(text("SELECT datos, huella, estado, error, segundos, pico_mb, terminado_at "
                                          "FROM vip_calculo WHERE clave = :c"), {"c": clave})).first()
    except SQLAlchemyError:
        return None
    if fila is None:
        return None
    return {"datos": de_gz(fila[0]), "huella": fila[1], "estado": fila[2], "error": fila[3],
            "segundos": round(fila[4]) if fila[4] is not None else None,
            "pico_mb": round(fila[5]) if fila[5] is not None else None,
            "terminado": fila[6].isoformat() if fila[6] else None}
