"""Clientes VIP, etapa 5: las cargas de datos que no vienen en el archivo del mes (vip_cargas_externas, 0130).

Ivan (22/12/2026): «una cosa es una traba por complicaciones técnicas o decisiones mías y otra que no tengas la data».
Lo que espera un dato se construye igual: cada uno tiene su carga, y mientras no llega la API dice qué falta y quién lo
pasa (el «Acá va»).

- Costos («costos», por artículo): el costo unitario sin IVA de cada artículo en cada mes, para separar precio y costo
  en el margen cuando el archivo del mes no trae el margen de cada línea. Filas [sku, mes, costo_unitario]. Cada tanda
  queda en un gzip por mes (vip_costo_mes, con su número de tanda) y, al terminar, se rearman los meses afectados (el
  mes, el siguiente y el del año siguiente: los que comparan con él). Manda la carga «lista» más nueva de cada mes;
  quedan las 2 últimas: anular la última vuelve a la anterior.
- Billetera («billetera», por cliente o por segmento): el gasto mensual total del cliente contando lo que gasta afuera,
  de una fuente externa (una encuesta, un estudio de mercado), con su fuente obligatoria. Por cliente: [id_cliente,
  gasto_mensual, período opcional]; por segmento: [dimensión, valor, gasto_mensual, clientes opcional, período
  opcional]. Terminar reemplaza ese período. No dispara el trabajo: la API la cruza al leer.

Cómo se sube (como la carga del mes): POST /externos (empezar, con el freno de espacio), POST /externos/{id}/filas
(tandas de 5.000, validadas, que se escriben ya donde van, con su carga) y POST /externos/{id}/terminar. Una carga
cortada a la mitad no pisa nada: mientras está «cargando», nadie lee lo suyo, y terminar solo cambia en SQL qué carga
manda (no trae la carga a Python: la API sigue atendiendo con 1 CPU). Nunca un id de cliente en el registro: solo
cantidades.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
from datetime import date

from sqlalchemy import delete, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.clientes_vip import (
    VipBilleteraCliente, VipBilleteraSegmento, VipCargaExterna, VipCostoMes,
)
from app.services.clientes_vip_reglas import mes_de, nombre_mes

TIPOS = {"costos": ("articulo",), "billetera": ("cliente", "segmento")}
DIMENSIONES = ("todos", "quintil", "tipo", "canal", "sucursal", "estado")
FILAS_POR_TANDA = 5000
MAX_FILAS = {"costos": 3_000_000, "billetera": 2_000_000}
MAX_MESES = 36
# Lo que ocupa cada fila en la base (para el freno de espacio): el costo va en gzip por mes (unos 10 bytes por fila);
# la billetera de clientes, como filas con su índice.
BYTES_POR_FILA = {"costos": 16, "billetera": 80}
# Las cargas de costos de un mes que quedan (la vigente y la anterior: anular la vigente vuelve a la anterior).
COSTOS_QUE_QUEDAN = 2
MAX_SKU = 60
MAX_GASTO = 10**12
# Lo que entra en las columnas de la base (si no, la tanda pasaba y terminar daba 500): el número de cliente es un
# BigInteger y la cantidad de clientes de un segmento, un Integer.
MAX_ID_CLIENTE = 2**63 - 1
MAX_CLIENTES = 2**31 - 1


class NoSePuede(ValueError):
    """Lo que no se puede hacer con una carga externa (400 o 409, con el motivo)."""


def _mes(texto, meses: set[str] | None = None) -> str:
    """«2026-11» o una fecha «2026-11-15» → «2026-11». NoSePuede si no es un mes o no es de la carga."""
    t = str(texto or "").strip()[:10]
    if len(t) == 10:
        try:
            t = date.fromisoformat(t).strftime("%Y-%m")
        except ValueError:
            raise NoSePuede(f"la fecha {t!r} no es AAAA-MM-DD") from None
    try:
        mes_de(t)
    except ValueError:
        raise NoSePuede(f"el mes {str(texto)[:20]!r} no es AAAA-MM") from None
    if meses is not None and t not in meses:
        raise NoSePuede(f"el mes {t} no es de esta carga")
    return t


def _numero(x, nombre: str) -> float:
    try:
        n = float(x)
    except (TypeError, ValueError):
        raise NoSePuede(f"{nombre} no es un número: {str(x)[:20]!r}") from None
    if not math.isfinite(n):
        raise NoSePuede(f"{nombre} no es un número")
    return n


def validar_inicio(tipo: str, alcance: str, fuente: str, meses: list[str], hoy: date) -> list[str]:
    """Los meses de la carga, ordenados. NoSePuede con el motivo si el tipo, el alcance, la fuente o los meses no van."""
    if tipo not in TIPOS:
        raise NoSePuede("El tipo va «costos» o «billetera»")
    if alcance not in TIPOS[tipo]:
        raise NoSePuede("El costo va por artículo; la billetera, por cliente o por segmento")
    if len(" ".join(str(fuente or "").split())) < 3:
        raise NoSePuede("Falta la fuente del dato (por ejemplo «encuesta 2026» o «sistema de costos»)")
    if not meses or len(meses) > MAX_MESES:
        raise NoSePuede(f"La carga lleva de 1 a {MAX_MESES} meses")
    salida = sorted({_mes(m) for m in meses})
    actual = hoy.strftime("%Y-%m")
    if any(m > actual for m in salida):
        raise NoSePuede("Hay un mes que todavía no llegó")
    return salida


def fila_de_costo(f: list, meses: set[str]) -> tuple[str, str, float]:
    """[sku, mes, costo_unitario] → (sku, mes, costo). NoSePuede con el motivo. Pura."""
    if len(f) != 3:
        raise NoSePuede("cada fila de costos tiene 3 datos: sku, mes y costo unitario")
    sku = str(f[0] if f[0] is not None else "").strip()
    if not sku or len(sku) > MAX_SKU or any(c in sku for c in ";\n\r\""):
        raise NoSePuede(f"el sku {sku[:20]!r} no sirve")
    costo = _numero(f[2], "el costo")
    if costo < 0:
        raise NoSePuede(f"el costo del sku {sku} es negativo")
    return sku, _mes(f[1], meses), costo


def fila_de_billetera_cliente(f: list, meses: set[str]) -> tuple[int, str, int]:
    """[id_cliente, gasto_mensual, período opcional] → (id, período, gasto). Sin período, el de la carga (si trae uno
    solo). NoSePuede con el motivo. Pura."""
    if len(f) not in (2, 3):
        raise NoSePuede("cada fila de la billetera por cliente tiene 2 o 3 datos: cliente, gasto mensual y período")
    try:
        cliente = int(str(f[0]).strip())
    except (TypeError, ValueError):
        raise NoSePuede("un número de cliente no es un número") from None
    if cliente <= 0 or cliente > MAX_ID_CLIENTE:
        raise NoSePuede("un número de cliente no es válido")
    gasto = _numero(f[1], "el gasto mensual")
    if gasto < 0 or gasto > MAX_GASTO:
        raise NoSePuede("un gasto mensual no es válido")
    periodo = f[2] if len(f) == 3 and f[2] not in (None, "") else None
    if periodo is None:
        if len(meses) != 1:
            raise NoSePuede("con varios períodos en la carga, cada fila lleva el suyo")
        periodo = next(iter(meses))
    return cliente, _mes(periodo, meses), round(gasto)


def fila_de_billetera_segmento(f: list, meses: set[str]) -> tuple[str, str, str, int, int | None]:
    """[dimensión, valor, gasto_mensual, clientes opcional, período opcional] → (dimensión, valor, período, gasto,
    clientes). NoSePuede con el motivo. Pura."""
    if len(f) not in (3, 4, 5):
        raise NoSePuede("cada fila de la billetera por segmento tiene de 3 a 5 datos: dimensión, valor, gasto mensual, "
                        "clientes y período")
    dimension = str(f[0] or "").strip().lower()
    if dimension not in DIMENSIONES:
        raise NoSePuede("la dimensión va " + ", ".join(DIMENSIONES))
    valor = " ".join(str(f[1] if f[1] is not None else "").split())[:120] or ("Todos" if dimension == "todos" else "")
    if not valor:
        raise NoSePuede("falta el valor del segmento")
    gasto = _numero(f[2], "el gasto mensual")
    if gasto < 0 or gasto > MAX_GASTO:
        raise NoSePuede("un gasto mensual no es válido")
    clientes = None
    if len(f) >= 4 and f[3] not in (None, ""):
        clientes = int(_numero(f[3], "los clientes"))
        if clientes < 0:
            raise NoSePuede("los clientes no pueden ser negativos")
        if clientes > MAX_CLIENTES:
            raise NoSePuede("los clientes de un segmento son demasiados (¿vino otro dato en esa columna?)")
    periodo = f[4] if len(f) == 5 and f[4] not in (None, "") else None
    if periodo is None:
        if len(meses) != 1:
            raise NoSePuede("con varios períodos en la carga, cada fila lleva el suyo")
        periodo = next(iter(meses))
    return dimension, valor, _mes(periodo, meses), round(gasto), clientes


def leer_filas(carga: VipCargaExterna, filas: list[list]) -> list[tuple]:
    """Las filas de una tanda, validadas según el tipo de la carga. NoSePuede con la fila y el motivo."""
    meses = set(carga.meses or [])
    hacer = (fila_de_costo if carga.tipo == "costos" else
             fila_de_billetera_cliente if carga.alcance == "cliente" else fila_de_billetera_segmento)
    salida = []
    for n, f in enumerate(filas, start=1):
        try:
            salida.append(hacer(list(f), meses))
        except NoSePuede as exc:
            raise NoSePuede(f"La fila {n} de la tanda no se pudo leer: {exc}") from None
    return salida


# ---------------------------------------------------------------------------
# Lo de la base
# ---------------------------------------------------------------------------

async def empezar(db: AsyncSession, usuario_id: int | None, tipo: str, alcance: str, archivo: str, fuente: str,
                  meses: list[str], hoy: date) -> VipCargaExterna:
    meses = validar_inicio(tipo, alcance, fuente, meses, hoy)
    carga = VipCargaExterna(tipo=tipo, alcance=alcance, archivo=" ".join(archivo.split())[:255],
                            fuente=" ".join(fuente.split())[:160], meses=meses, subido_por_id=usuario_id,
                            estado="cargando", tandas=0)
    db.add(carga)
    await db.flush()
    return carga


async def abierta(db: AsyncSession, carga_id: int) -> VipCargaExterna:
    carga = await db.get(VipCargaExterna, carga_id)
    if carga is None:
        raise LookupError("Esa carga no existe")
    if carga.estado != "cargando":
        raise NoSePuede("Esa carga ya terminó o se anuló: empezá una nueva")
    return carga


def _texto(filas: list[tuple]) -> bytes:
    """Las filas, una por línea y separadas por «;» (vacío es None): lo que entra en la huella."""
    lineas = [";".join("" if x is None else (repr(x) if isinstance(x, float) else str(x)) for x in f) for f in filas]
    return ("\n".join(lineas) + "\n").encode("utf-8")


def a_texto(filas: list[tuple]) -> bytes:
    """Las filas de una tanda, en gzip (una por línea, separadas por «;»; vacío es None)."""
    return gzip.compress(_texto(filas), compresslevel=4, mtime=0)


def seguir_huella(anterior: str | None, filas: list[tuple]) -> str:
    """La huella de una carga después de una tanda más: la de antes con la de esta tanda (sin guardar otra copia ni
    volver a leer las tandas al terminar)."""
    h = hashlib.sha256((anterior or "").encode())
    h.update(hashlib.sha256(_texto(filas)).digest())
    return h.hexdigest()


def blob_de_costos(costos: dict[str, float]) -> bytes:
    """«sku;costo_unitario» de un mes, en gzip (lo lee el trabajo aparte)."""
    lineas = [f"{s};{round(c, 4):g}" for s, c in sorted(costos.items())]
    return gzip.compress(("\n".join(lineas) + "\n").encode("utf-8"), compresslevel=6, mtime=0)


async def subir_tanda(db: AsyncSession, carga: VipCargaExterna, filas: list[list]) -> int:
    """Valida una tanda y la escribe ya donde va (sin pasar a la billetera ni al trabajo hasta terminar: la carga está
    «cargando» y nadie lee lo de una carga así). Los costos van en un gzip por mes y tanda (vip_costo_mes, con su número
    de tanda); la billetera, como filas con su carga (si un cliente o un segmento viene dos veces, vale la última).
    Así terminar no tiene que leer ni recorrer nada en Python: cada tanda es de 5.000 filas como mucho. Devuelve las
    filas que lleva la carga."""
    leidas = leer_filas(carga, filas)
    if carga.filas + len(leidas) > MAX_FILAS[carga.tipo]:
        raise NoSePuede(f"La carga pasa de {MAX_FILAS[carga.tipo]:,} filas".replace(",", "."))
    parte = carga.tandas or 0
    if carga.tipo == "costos":
        por_mes: dict[str, dict[str, float]] = {}
        for sku, mes, costo in leidas:
            por_mes.setdefault(mes, {})[sku] = costo
        for mes, costos in sorted(por_mes.items()):
            blob = blob_de_costos(costos)
            db.add(VipCostoMes(mes=mes_de(mes), carga_id=carga.id, parte=parte, datos=blob, filas=len(costos),
                               bytes=len(blob)))
    elif carga.alcance == "cliente":
        unicos = {(c, p): g for c, p, g in leidas}
        valores = [{"id_cliente": c, "periodo": mes_de(p), "gasto_mensual": g, "carga_id": carga.id}
                   for (c, p), g in unicos.items()]
        q = pg_insert(VipBilleteraCliente.__table__)
        await db.execute(q.on_conflict_do_update(index_elements=["periodo", "id_cliente", "carga_id"],
                                                 set_={"gasto_mensual": q.excluded.gasto_mensual}), valores)
    else:
        unicos_s = {(d_, v, p): (g, n) for d_, v, p, g, n in leidas}
        valores = [{"dimension": d_, "valor": v, "periodo": mes_de(p), "gasto_mensual": g, "clientes": n,
                    "carga_id": carga.id} for (d_, v, p), (g, n) in unicos_s.items()]
        q = pg_insert(VipBilleteraSegmento.__table__)
        await db.execute(q.on_conflict_do_update(index_elements=["periodo", "dimension", "valor", "carga_id"],
                                                 set_={"gasto_mensual": q.excluded.gasto_mensual,
                                                       "clientes": q.excluded.clientes}), valores)
    carga.huella = seguir_huella(carga.huella, leidas)
    carga.tandas = parte + 1
    carga.filas += len(leidas)
    await db.flush()
    return carga.filas


def huella(filas: list[tuple]) -> str:
    """La huella de unas filas en una sola tanda (la de una carga entera es la de sus tandas, ver seguir_huella)."""
    return seguir_huella(None, filas)[:16]


# Lo que se cambia en la base al terminar, todo en SQL (nada de la carga pasa por Python).
_LISTAS = "SELECT id FROM vip_cargas_externas WHERE estado = 'lista' AND tipo = :tipo AND alcance = :alcance"
_COSTOS_DE_LA_CARGA = "SELECT mes, sum(filas) FROM vip_costo_mes WHERE carga_id = :c GROUP BY mes ORDER BY mes"
# Quedan las 2 últimas cargas «lista» de cada mes (con esta); las otras «lista» se van. Las que están cargando no se tocan.
_COSTOS_QUE_SE_VAN = f"""
DELETE FROM vip_costo_mes v
WHERE v.mes = ANY(CAST(:meses AS date[])) AND v.carga_id IN ({_LISTAS}) AND v.carga_id NOT IN (
    SELECT x.carga_id FROM (
        SELECT DISTINCT c.carga_id, c.mes FROM vip_costo_mes c
        WHERE c.mes = v.mes AND (c.carga_id = :c OR c.carga_id IN ({_LISTAS}))
    ) x ORDER BY x.carga_id DESC LIMIT {COSTOS_QUE_QUEDAN})
"""
_PERIODOS = {"cliente": "SELECT DISTINCT periodo FROM vip_billetera_cliente WHERE carga_id = :c ORDER BY periodo",
             "segmento": "SELECT DISTINCT periodo FROM vip_billetera_segmento WHERE carga_id = :c ORDER BY periodo"}
_CUANTOS = {"cliente": "SELECT count(DISTINCT id_cliente) FROM vip_billetera_cliente WHERE carga_id = :c",
            "segmento": "SELECT count(*) FROM vip_billetera_segmento WHERE carga_id = :c"}
# Cuántos números de cliente de la carga son clientes VIP (están en algún mes cargado): si ninguno coincide, el archivo
# viene con otra numeración y la carga no sirve (antes decía «Listo» y Oportunidades quedaba en «0 con dato»).
_COINCIDEN = ("SELECT count(DISTINCT b.id_cliente) FROM vip_billetera_cliente b WHERE b.carga_id = :c AND EXISTS "
              "(SELECT 1 FROM vip_cliente_mes m WHERE m.id_cliente = b.id_cliente)")
# Terminar una billetera reemplaza esos períodos: se van los de las otras cargas «lista».
_REEMPLAZAR = {
    "cliente": f"DELETE FROM vip_billetera_cliente WHERE periodo = ANY(CAST(:p AS date[])) AND carga_id IN ({_LISTAS})",
    "segmento": f"DELETE FROM vip_billetera_segmento WHERE periodo = ANY(CAST(:p AS date[])) AND carga_id IN ({_LISTAS})",
}


async def terminar(db: AsyncSession, carga: VipCargaExterna, ahora) -> dict:
    """Deja lista lo que se subió: los costos de cada mes (quedan las 2 últimas cargas de cada mes) o la billetera de
    cada período (reemplaza ese período). Todo en SQL, sin traer la carga a Python: con 3 millones de filas tarda lo
    mismo que con 10. Devuelve las cantidades y la huella (para el registro). NoSePuede si no trae filas."""
    if not carga.filas:
        raise NoSePuede("La carga no trae ninguna fila")
    resumen: dict = {"filas": carga.filas, "huella": (carga.huella or "")[:16]}
    params = {"c": carga.id, "tipo": carga.tipo, "alcance": carga.alcance}
    if carga.tipo == "costos":
        por_mes = [(m, int(n)) for m, n in (await db.execute(text(_COSTOS_DE_LA_CARGA), {"c": carga.id})).all()]
        await db.execute(text(_COSTOS_QUE_SE_VAN), {**params, "meses": [m for m, _n in por_mes]})
        resumen["meses"] = [m.strftime("%Y-%m") for m, _n in por_mes]
        resumen["articulos"] = {m.strftime("%Y-%m"): n for m, n in por_mes}
    else:
        periodos = list((await db.execute(text(_PERIODOS[carga.alcance]), {"c": carga.id})).scalars().all())
        await db.execute(text(_REEMPLAZAR[carga.alcance]), {**params, "p": periodos})
        cuantos = int((await db.execute(text(_CUANTOS[carga.alcance]), {"c": carga.id})).scalar() or 0)
        resumen["periodos"] = [p.strftime("%Y-%m") for p in periodos]
        resumen["clientes" if carga.alcance == "cliente" else "segmentos"] = cuantos
        if carga.alcance == "cliente":
            resumen["coinciden"] = int((await db.execute(text(_COINCIDEN), {"c": carga.id})).scalar() or 0)
    carga.estado, carga.terminada_at = "lista", ahora
    if carga.tipo == "billetera":
        carga.meses = resumen["periodos"]
    await db.flush()
    return resumen


async def anular(db: AsyncSession, carga_id: int, usuario_id: int | None, motivo: str, ahora) -> VipCargaExterna:
    """Anula una carga (también una que quedó «cargando»): sus datos se van. En costos vuelve a mandar la carga anterior
    de cada mes (si la hay); en la billetera, ese período queda sin dato hasta otra carga."""
    carga = await db.get(VipCargaExterna, carga_id)
    if carga is None:
        raise LookupError("Esa carga no existe")
    if carga.estado == "anulada":
        raise NoSePuede("Esa carga ya está anulada")
    carga.estado, carga.anulada_at, carga.anulada_por_id = "anulada", ahora, usuario_id
    carga.motivo = " ".join(motivo.split())[:300]
    await db.execute(delete(VipCostoMes).where(VipCostoMes.carga_id == carga.id))
    await db.execute(delete(VipBilleteraCliente).where(VipBilleteraCliente.carga_id == carga.id))
    await db.execute(delete(VipBilleteraSegmento).where(VipBilleteraSegmento.carga_id == carga.id))
    await db.flush()
    return carga


def _iso(x):
    return x.isoformat() if x is not None else None


async def listar(db: AsyncSession) -> dict:
    """Las cargas externas, sin datos: tipo, alcance, meses o período, filas, fuente, quién y cuándo; y qué carga de
    costos manda en cada mes."""
    filas = (await db.execute(text(
        "SELECT e.id, e.tipo, e.alcance, e.archivo, e.fuente, e.meses, e.filas, e.estado, u.full_name, e.created_at, "
        "e.terminada_at, e.anulada_at, e.motivo FROM vip_cargas_externas e LEFT JOIN users u ON u.id = e.subido_por_id "
        "ORDER BY e.id DESC LIMIT 200"))).all()
    vigente = {m.strftime("%Y-%m"): int(c) for m, c in (await db.execute(text(
        "SELECT c.mes, max(c.carga_id) FROM vip_costo_mes c JOIN vip_cargas_externas e ON e.id = c.carga_id "
        "WHERE e.estado = 'lista' GROUP BY c.mes"))).all()}
    # Un mes cuyo archivo trae el margen usa ese (el costo cargado no se usa): la carga no «manda» ahí. El margen del
    # archivo de cada mes, por categoría (vip_mes_dimension, unas filas por mes).
    con_margen = {m.strftime("%Y-%m") for (m,) in (await db.execute(text(
        "SELECT mes FROM vip_mes_dimension WHERE dimension = 'categoria' GROUP BY mes HAVING sum(margen) <> 0"))).all()}
    manda = {m: c for m, c in vigente.items() if m not in con_margen}
    # Las billeteras «lista» que otra más nueva reemplazó entera (ya no tienen filas).
    con_filas = {int(c) for (c,) in (await db.execute(text(
        "SELECT DISTINCT carga_id FROM vip_billetera_cliente WHERE carga_id = ANY(CAST(:ids AS int[])) UNION "
        "SELECT DISTINCT carga_id FROM vip_billetera_segmento WHERE carga_id = ANY(CAST(:ids AS int[]))"),
        {"ids": [int(f[0]) for f in filas if f[1] == "billetera" and f[7] == "lista"]})).all()}
    cargas = []
    for (i, tipo, alcance, archivo, fuente, meses, n, estado, quien, creada, terminada, anulada, motivo) in filas:
        if isinstance(meses, str):
            meses = json.loads(meses)
        if tipo == "billetera" and estado == "lista" and i not in con_filas:
            estado = "reemplazada"
        cargas.append({"id": i, "tipo": tipo, "alcance": alcance, "archivo": archivo, "fuente": fuente,
                       "meses": meses, "filas": n, "estado": estado, "subida_por": quien, "creada": _iso(creada),
                       "terminada": _iso(terminada), "anulada": _iso(anulada), "motivo": motivo,
                       "manda_en": sorted(m for m, c in manda.items() if c == i) if tipo == "costos" else None,
                       "no_se_usa_en": (sorted(m for m, c in vigente.items() if c == i and m in con_margen)
                                        if tipo == "costos" else None)})
    return {"cargas": cargas, "costos_por_mes": manda,
            "como": {
                "costos": ("Un archivo con sku, mes (AAAA-MM o una fecha) y costo unitario sin IVA (o costo total y "
                           "unidades). Se usa en los meses cuyo archivo no trae el margen de cada línea."),
                "billetera": ("El gasto mensual total del cliente, sin IVA, contando lo que gasta afuera, de una fuente "
                              "que se dice (una encuesta, un estudio de mercado): por cliente (número de cliente y gasto) "
                              "o por segmento (dimensión, valor y gasto)."),
            }}


def texto_de_meses(meses: list[str]) -> str:
    return ", ".join(nombre_mes(mes_de(m)) for m in meses[:4]) + (" y otros" if len(meses) > 4 else "")
