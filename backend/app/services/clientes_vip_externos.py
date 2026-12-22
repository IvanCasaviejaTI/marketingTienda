"""Clientes VIP, etapa 5: las cargas de datos que no vienen en el archivo del mes (vip_cargas_externas, 0125).

Ivan (22/12/2026): «una cosa es una traba por complicaciones técnicas o decisiones mías y otra que no tengas la data».
Lo que espera un dato se construye igual: cada uno tiene su carga, y mientras no llega la API dice qué falta y quién lo
pasa (el «Acá va»).

- Costos («costos», por artículo): el costo unitario sin IVA de cada artículo en cada mes, para separar precio y costo
  en el margen cuando el archivo del mes no trae el margen de cada línea. Filas [sku, mes, costo_unitario]. Al terminar,
  cada mes queda en un gzip (vip_costo_mes) y se rearman los meses afectados (su huella incluye la carga de costos).
  Manda la carga «lista» más nueva de cada mes; quedan las 2 últimas: anular la última vuelve a la anterior.
- Billetera («billetera», por cliente o por segmento): el gasto mensual total del cliente contando lo que gasta afuera,
  de una fuente externa (una encuesta, un estudio de mercado), con su fuente obligatoria. Por cliente: [id_cliente,
  gasto_mensual, período opcional]; por segmento: [dimensión, valor, gasto_mensual, clientes opcional, período
  opcional]. Terminar reemplaza ese período. No dispara el trabajo: la API la cruza al leer.

Cómo se sube (como la carga del mes): POST /externos (empezar, con el freno de espacio), POST /externos/{id}/filas
(tandas de 5.000, validadas: van en gzip a vip_externo_partes) y POST /externos/{id}/terminar. Una carga cortada a la
mitad no pisa nada (todo se escribe al terminar). Nunca un id de cliente en el registro: solo cantidades.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
from datetime import date

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.clientes_vip import (
    VipBilleteraCliente, VipBilleteraSegmento, VipCargaExterna, VipCostoMes, VipExternoParte,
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
    if cliente <= 0:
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


def a_texto(filas: list[tuple]) -> bytes:
    """Las filas de una tanda, en gzip (una por línea, separadas por «;»; vacío es None)."""
    lineas = [";".join("" if x is None else (repr(x) if isinstance(x, float) else str(x)) for x in f) for f in filas]
    return gzip.compress(("\n".join(lineas) + "\n").encode("utf-8"), compresslevel=4, mtime=0)


def de_texto(carga: VipCargaExterna, blob: bytes) -> list[tuple]:
    salida = []
    for linea in gzip.decompress(blob).decode("utf-8").splitlines():
        if not linea:
            continue
        x = linea.split(";")
        if carga.tipo == "costos":
            salida.append((";".join(x[:-2]), x[-2], float(x[-1])))
        elif carga.alcance == "cliente":
            salida.append((int(x[0]), x[1], int(x[2])))
        else:
            salida.append((x[0], ";".join(x[1:-3]), x[-3], int(x[-2]), int(x[-1]) if x[-1] else None))
    return salida


# ---------------------------------------------------------------------------
# Lo de la base
# ---------------------------------------------------------------------------

async def empezar(db: AsyncSession, usuario_id: int | None, tipo: str, alcance: str, archivo: str, fuente: str,
                  meses: list[str], hoy: date) -> VipCargaExterna:
    meses = validar_inicio(tipo, alcance, fuente, meses, hoy)
    carga = VipCargaExterna(tipo=tipo, alcance=alcance, archivo=" ".join(archivo.split())[:255],
                            fuente=" ".join(fuente.split())[:160], meses=meses, subido_por_id=usuario_id,
                            estado="cargando")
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


async def subir_tanda(db: AsyncSession, carga: VipCargaExterna, filas: list[list]) -> int:
    """Valida una tanda y la guarda en gzip hasta terminar. Devuelve las filas que lleva la carga."""
    leidas = leer_filas(carga, filas)
    if carga.filas + len(leidas) > MAX_FILAS[carga.tipo]:
        raise NoSePuede(f"La carga pasa de {MAX_FILAS[carga.tipo]:,} filas".replace(",", "."))
    parte = await db.scalar(select(VipExternoParte.parte).where(VipExternoParte.carga_id == carga.id)
                            .order_by(VipExternoParte.parte.desc()).limit(1))
    db.add(VipExternoParte(carga_id=carga.id, parte=0 if parte is None else parte + 1, filas=len(leidas),
                           datos=a_texto(leidas)))
    carga.filas += len(leidas)
    await db.flush()
    return carga.filas


async def _todas_las_filas(db: AsyncSession, carga: VipCargaExterna) -> list[tuple]:
    partes = (await db.execute(select(VipExternoParte.datos).where(VipExternoParte.carga_id == carga.id)
                               .order_by(VipExternoParte.parte))).scalars().all()
    salida = []
    for blob in partes:
        salida.extend(de_texto(carga, bytes(blob)))
    return salida


def huella(filas: list[tuple]) -> str:
    """Una huella de lo que se cargó (para el registro), sin guardar otra copia."""
    h = hashlib.sha256()
    for f in filas:
        h.update(json.dumps(f, default=str).encode())
    return h.hexdigest()[:16]


def blob_de_costos(costos: dict[str, float]) -> bytes:
    """«sku;costo_unitario» de un mes, en gzip (lo lee el trabajo aparte)."""
    lineas = [f"{s};{round(c, 4):g}" for s, c in sorted(costos.items())]
    return gzip.compress(("\n".join(lineas) + "\n").encode("utf-8"), compresslevel=6, mtime=0)


async def terminar(db: AsyncSession, carga: VipCargaExterna, ahora) -> dict:
    """Escribe lo que se subió: los costos de cada mes (vip_costo_mes) o la billetera de cada período (reemplaza ese
    período). Devuelve las cantidades y la huella (para el registro). NoSePuede si no trae filas."""
    filas = await _todas_las_filas(db, carga)
    if not filas:
        raise NoSePuede("La carga no trae ninguna fila")
    resumen: dict = {"filas": len(filas), "huella": huella(filas)}
    if carga.tipo == "costos":
        por_mes: dict[str, dict[str, float]] = {}
        for sku, mes, costo in filas:
            por_mes.setdefault(mes, {})[sku] = costo
        for mes, costos in sorted(por_mes.items()):
            blob = blob_de_costos(costos)
            db.add(VipCostoMes(mes=mes_de(mes), carga_id=carga.id, datos=blob, filas=len(costos), bytes=len(blob)))
        await db.flush()
        # Quedan las 2 últimas cargas «lista» de cada mes (la vigente y la anterior); las otras se van.
        for mes in por_mes:
            vivas = (await db.execute(text(
                "SELECT c.carga_id FROM vip_costo_mes c JOIN vip_cargas_externas e ON e.id = c.carga_id "
                "WHERE c.mes = :m AND (e.estado = 'lista' OR e.id = :c) ORDER BY c.carga_id DESC"),
                {"m": mes_de(mes), "c": carga.id})).scalars().all()
            await db.execute(delete(VipCostoMes).where(VipCostoMes.mes == mes_de(mes),
                                                       VipCostoMes.carga_id.notin_(list(vivas[:COSTOS_QUE_QUEDAN]))))
        resumen["meses"] = sorted(por_mes)
        resumen["articulos"] = {m: len(x) for m, x in sorted(por_mes.items())}
    elif carga.alcance == "cliente":
        unicos = {(c, p): g for c, p, g in filas}
        periodos = sorted({p for _c, p in unicos})
        await db.execute(delete(VipBilleteraCliente).where(VipBilleteraCliente.periodo.in_([mes_de(p) for p in periodos])))
        valores = [{"id_cliente": c, "periodo": mes_de(p), "gasto_mensual": g, "carga_id": carga.id}
                   for (c, p), g in unicos.items()]
        for i in range(0, len(valores), 5000):
            await db.execute(pg_insert(VipBilleteraCliente.__table__), valores[i:i + 5000])
        resumen["periodos"], resumen["clientes"] = periodos, len({c for c, _p in unicos})
    else:
        unicos = {(d_, v, p): (g, n) for d_, v, p, g, n in filas}
        periodos = sorted({p for _d, _v, p in unicos})
        await db.execute(delete(VipBilleteraSegmento).where(VipBilleteraSegmento.periodo.in_([mes_de(p) for p in periodos])))
        valores = [{"dimension": d_, "valor": v, "periodo": mes_de(p), "gasto_mensual": g, "clientes": n,
                    "carga_id": carga.id} for (d_, v, p), (g, n) in unicos.items()]
        for i in range(0, len(valores), 5000):
            await db.execute(pg_insert(VipBilleteraSegmento.__table__), valores[i:i + 5000])
        resumen["periodos"], resumen["segmentos"] = periodos, len(unicos)
    await db.execute(delete(VipExternoParte).where(VipExternoParte.carga_id == carga.id))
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
    await db.execute(delete(VipExternoParte).where(VipExternoParte.carga_id == carga.id))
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
    manda = {m.strftime("%Y-%m"): int(c) for m, c in (await db.execute(text(
        "SELECT c.mes, max(c.carga_id) FROM vip_costo_mes c JOIN vip_cargas_externas e ON e.id = c.carga_id "
        "WHERE e.estado = 'lista' GROUP BY c.mes"))).all()}
    cargas = []
    for (i, tipo, alcance, archivo, fuente, meses, n, estado, quien, creada, terminada, anulada, motivo) in filas:
        if isinstance(meses, str):
            meses = json.loads(meses)
        cargas.append({"id": i, "tipo": tipo, "alcance": alcance, "archivo": archivo, "fuente": fuente,
                       "meses": meses, "filas": n, "estado": estado, "subida_por": quien, "creada": _iso(creada),
                       "terminada": _iso(terminada), "anulada": _iso(anulada), "motivo": motivo,
                       "manda_en": sorted(m for m, c in manda.items() if c == i) if tipo == "costos" else None})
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
