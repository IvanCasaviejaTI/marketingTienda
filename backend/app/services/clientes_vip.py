"""Clientes VIP: el tablero y lo que necesita Valentina, la economista del Escuadrón Lechuza.

Ivan (25/11/2026): "vamos a hacer nosotros el dashboard… voy a pasarte un
montón de excels que vamos a ir actualizando todos los meses… un agente que
analice… prever el comportamiento futuro de los clientes VIP… un agente de
nuestro equipo se dedique a también mandar estos correos… y debemos crear a
un agente de predicción". Y: "la idea es que esto lo pueda tener en línea todo
el mundo" (quien tenga el permiso), sin subir archivos de 500 MB.

Cómo anda:

1. **Carga** (frontend: lib/clientes-vip/lector.worker.ts). El navegador de
   quien carga lee el CSV (o el zip) de a pedazos y arma una fila por cliente
   y por mes; sube eso en tandas (`/clientes-vip/cargas`). El archivo nunca
   sale de la PC. Cargar de nuevo un mes lo reemplaza.
2. **Foto de cada cliente** (`recalcular`): con los últimos 15 meses, a cada
   cliente se le calcula el segmento, el riesgo de dejar de comprar (0 a 100)
   y lo que se espera que compre el mes que viene (`perfil`). Es estadística
   simple y explicable, sin IA: los números tienen que dar siempre lo mismo.
   Están todos los clientes cargados (28/12/2026): quien compró solo antes de
   esos 15 meses queda «Perdido», con su última compra. Es la misma regla que
   el perfil de cada mes de la etapa 2 (vip_resumenes/calculo.panel_del_perfil:
   todos los cargados hasta ese mes), así toda la pantalla cuenta el mismo total.
   (El perfil saca además las cuentas excluidas, que hoy no hay; acá no se sacan.)
   Si la foto no tiene a los mismos clientes que lo cargado (al publicar un
   cambio de esta regla, o con una carga cortada), se rehace sola en la revisión
   de cada hora (vip_resumenes/servicio.lista_al_dia).
3. **Informe**: lo escribe Valentina, la economista y estadística del
   Escuadrón Lechuza, que corre en la nube (no acá). Baja los datos con su
   cuenta (`/clientes-vip/datos`, `/numeros`), investiga, modela, publica el
   informe (`POST /clientes-vip/informes`), guarda lo que aprende en su
   memoria (`/clientes-vip/memoria`) y manda el mail. La plataforma no escribe
   informes ni manda mails de Clientes VIP. `prediccion_global` queda como el
   cálculo rápido que se ve hasta que ella publica el suyo.

Los datos son confidenciales: viven acá, los ve quien tiene el permiso y
nunca van al repo.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import date, datetime, timezone
from functools import lru_cache

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.clientes_vip import VipCarga, VipCliente, VipClienteMes, VipInforme, VipMesDimension
from app.models.user import User
# Lo puro que comparten las dos etapas (y el trabajo aparte de la etapa 2): vive en clientes_vip_reglas y se
# vuelve a exportar acá con el mismo nombre, así el resto del código y las pruebas siguen iguales.
from app.services.clientes_vip_reglas import (  # noqa: F401
    MESES_ES, SEGMENTOS, dias_del_mes, mes_de, meses_entre, nombre_mes, perfil, sumar_meses,
)

logger = logging.getLogger(__name__)

PERMISO_VER = "clientes_vip.view"
PERMISO_CARGAR = "clientes_vip.cargar"

DIMENSIONES = ("categoria", "sucursal", "canal", "marca_propia")

# Lo que se trae para la foto de cada cliente: 12 meses + 3 para ver hace
# cuánto que no compra quien dejó.
VENTANA_MESES = 15
FILAS_POR_TANDA = 5000
_INT32 = 2_147_483_647


# ---------------------------------------------------------------------------
# Meses
# ---------------------------------------------------------------------------

def meses_de_carga(textos: list[str], hoy: date) -> list[date]:
    """Los meses que trae un archivo, ordenados. Pura.

    Un mes que todavía no llegó es un error de tipeo en el archivo (un año
    2062): si entrara, pasaría a ser «el último mes» y cambiaría el segmento
    de todos los clientes (H-088, 26/11/2026). El navegador ya deja afuera
    esas filas y dice cuáles son (`problemaDelMes` en
    frontend/lib/clientes-vip/resumen.ts); esto frena lo que llegue igual.
    """
    meses = sorted({mes_de(t) for t in textos})
    if meses and meses[-1] > hoy.replace(day=1):
        raise ValueError(f"El archivo trae compras de {nombre_mes(meses[-1])}, un mes que todavía no llegó: "
                         "revisá las fechas del archivo. No se cargó nada.")
    return meses


# La venta por día (0121): [fecha, venta, margen, compras, clientes] y [fecha, categoría, venta, margen, compras],
# como los arma el navegador (`dias` y `diasCategoria` en frontend/lib/clientes-vip/resumen.ts). Un año de 365
# días son unas 365 filas y, con 40 categorías, unas 15.000: entran en el cierre de la carga.
DIAS_POR_CARGA = 36 * 31
DIAS_CATEGORIA_POR_CARGA = 36 * 31 * 64
# La venta por día y canal (etapa 5, 0130): [fecha, canal, venta, margen, compras], como la arma el navegador
# (`diasCanal` en frontend/lib/clientes-vip/resumen.ts). Los canales son los de la carga del mes.
CANALES_DIA = ("Tienda Inglesa", "E-commerce", "Smart", "Sin clasificar")
DIAS_CANAL_POR_CARGA = 36 * 31 * len(CANALES_DIA)


def _fecha_de_la_carga(texto, meses: dict[str, date]) -> date:
    try:
        fecha = date.fromisoformat(str(texto))
    except ValueError:
        raise ValueError(f"la fecha {texto!r} no es AAAA-MM-DD") from None
    if fecha.strftime("%Y-%m") not in meses:
        raise ValueError(f"el día {texto} no es de un mes de esta carga")
    return fecha


def fila_de_dia(f: list, meses: dict[str, date]) -> dict:
    """[fecha, venta, margen, compras, clientes] → la fila de vip_dia. ValueError con el motivo. Pura."""
    if len(f) != 5:
        raise ValueError("cada día tiene 5 datos")
    return {"fecha": _fecha_de_la_carga(f[0], meses), "venta": entero(f[1], -2**62, 2**62),
            "margen": entero(f[2], -2**62, 2**62), "tickets": entero(f[3], 0), "clientes": entero(f[4], 0)}


def fila_de_dia_categoria(f: list, meses: dict[str, date]) -> dict:
    """[fecha, categoría, venta, margen, compras] → la fila de vip_dia_categoria. ValueError con el motivo. Pura."""
    if len(f) != 5:
        raise ValueError("cada día y categoría tiene 5 datos")
    categoria = str(f[1] or "").strip()[:120]
    if not categoria:
        raise ValueError("falta la categoría de un día")
    return {"fecha": _fecha_de_la_carga(f[0], meses), "categoria": categoria, "venta": entero(f[2], -2**62, 2**62),
            "margen": entero(f[3], -2**62, 2**62), "tickets": entero(f[4], 0)}


def fila_de_dia_canal(f: list, meses: dict[str, date]) -> dict:
    """[fecha, canal, venta, margen, compras] → la fila de vip_dia_canal (etapa 5). ValueError con el motivo. Pura."""
    if len(f) != 5:
        raise ValueError("cada día y canal tiene 5 datos")
    canal = str(f[1] or "").strip()
    if canal not in CANALES_DIA:
        raise ValueError(f"el canal {canal[:30]!r} no es uno de " + ", ".join(CANALES_DIA))
    return {"fecha": _fecha_de_la_carga(f[0], meses), "canal": canal, "venta": entero(f[2], -2**62, 2**62),
            "margen": entero(f[3], -2**62, 2**62), "tickets": entero(f[4], 0)}


def entero(valor, minimo: int = -_INT32, maximo: int = _INT32) -> int:
    try:
        n = int(round(float(valor)))
    except (TypeError, ValueError):
        return 0
    return max(minimo, min(maximo, n))


# ---------------------------------------------------------------------------
# La foto de cada cliente (puro)
# ---------------------------------------------------------------------------

def factor_estacional(serie: dict[date, int], ultimo: date) -> float:
    """Cuánto cambia el mes que viene respecto de los últimos tres, según lo
    que pasó el año anterior. 1.0 si no hay un año de historia. Con tope, para
    que un mes raro no dispare todo."""
    objetivo = serie.get(sumar_meses(ultimo, -11))
    base = [serie.get(sumar_meses(ultimo, -12 - k)) for k in range(3)]
    if not objetivo or any(not b for b in base):
        return 1.0
    ponderado = 0.5 * base[0] + 0.3 * base[1] + 0.2 * base[2]
    return max(0.7, min(1.4, objetivo / ponderado)) if ponderado > 0 else 1.0


# Las reglas de `perfil`, dichas como las aplica (el glosario del informe de
# gestión, pedido de Carolina, 20/12/2026). Se miran en este orden: la primera
# que se cumple decide. Si cambia `perfil`, cambian acá (las cuida
# test_las_reglas_del_glosario_son_las_de_perfil).
REGLAS_DE_SEGMENTO = [
    ("Perdido", "No compra hace 3 meses o más (o no compró nada en los últimos 15)."),
    ("Nuevo", ("Su primera compra es de los últimos 3 meses y hay al menos 3 meses de datos antes de esa compra "
               "(sin esos meses no se puede saber si es nuevo).")),
    ("En riesgo", "No compró el último mes, o lo que compró en los últimos 3 meses cayó más de 40% contra los 3 de antes."),
    ("Bajando", "Lo que compró en los últimos 3 meses cayó entre 10% y 40% contra los 3 de antes."),
    ("Creciendo", ("Lo que compró en los últimos 3 meses subió más de 10% contra los 3 de antes "
                   "(o no había comprado en los 3 de antes).")),
    ("Estable", "El resto: lo que compró en los últimos 3 meses cambió 10% o menos contra los 3 de antes."),
]

# Qué mide el «riesgo» de la plataforma (la cuenta de `perfil`), en una línea.
QUE_MIDE_EL_RIESGO = ("Lo arma la plataforma, de 0 a 100, con los últimos 6 meses del cliente: cuánto hace que "
                      "no compra (pesa 45%), cuánto bajó lo que gasta (35%) y cuánto bajó la cantidad de compras (20%). "
                      "No es una probabilidad.")


def _sumar_categorias(textos: list[str | None]) -> dict[str, int]:
    total: dict[str, int] = defaultdict(int)
    for t in textos:
        for parte in (t or "").split(";"):
            nombre, _, monto = parte.rpartition("=")
            if nombre:
                total[nombre] += entero(monto)
    return total


def ficha(id_cliente: int, filas: list[tuple], ultimo: date, primer_mes_datos: date, estacional: float) -> dict:
    """La fila de vip_clientes de un cliente. `filas`: (mes, venta, margen,
    tickets, venta_ecommerce, sucursal, categorias) de sus últimos meses."""
    desde12 = sumar_meses(ultimo, -11)
    historial = {f[0]: (f[1], f[3]) for f in filas}
    ult12 = [f for f in filas if f[0] >= desde12]
    venta_12m = sum(f[1] for f in ult12)
    por_sucursal: dict[str, int] = defaultdict(int)
    for f in ult12:
        if f[5]:
            por_sucursal[f[5]] += f[1]
    categorias = _sumar_categorias([f[6] for f in ult12])
    con_compra = [f[0] for f in filas if f[1] > 0]
    p = perfil(historial, ultimo, primer_mes_datos, estacional)
    return {
        "id_cliente": id_cliente,
        **p,
        "venta_12m": venta_12m,
        "venta_3m": entero(sum(historial.get(sumar_meses(ultimo, -k), (0, 0))[0] for k in range(3))),
        "venta_3m_antes": entero(sum(historial.get(sumar_meses(ultimo, -k), (0, 0))[0] for k in range(3, 6))),
        "margen_12m": sum(f[2] for f in ult12),
        "tickets_12m": entero(sum(f[3] for f in ult12)),
        "meses_con_compra": sum(1 for f in ult12 if f[1] > 0),
        "ultimo_mes": max(con_compra) if con_compra else None,
        "sucursal": max(por_sucursal, key=por_sucursal.get) if por_sucursal else None,
        "categoria": max(categorias, key=categorias.get)[:120] if categorias else None,
        "parte_ecommerce": entero(100 * sum(f[4] for f in ult12) / venta_12m, 0, 100) if venta_12m > 0 else 0,
    }


# ---------------------------------------------------------------------------
# Valentina: la venta del mes que viene (puro)
# ---------------------------------------------------------------------------

def _por_anio_anterior(serie: dict[date, int], objetivo: date) -> float | None:
    """La venta del mismo mes del año anterior, con la tendencia de los
    últimos 3 meses contra los mismos 3 del año anterior."""
    anterior = serie.get(sumar_meses(objetivo, -12))
    ahora = [serie.get(sumar_meses(objetivo, -k)) for k in (1, 2, 3)]
    antes = [serie.get(sumar_meses(objetivo, -12 - k)) for k in (1, 2, 3)]
    if not anterior or any(not x for x in ahora + antes):
        return None
    return anterior * sum(ahora) / sum(antes)


def prediccion_global(serie: dict[date, int], ultimo: date, suma_esperadas: int) -> dict:
    """Lo que Valentina espera que se venda el mes que viene a los clientes
    VIP, con su margen de error. Dos caminos: el mismo mes del año anterior
    con la tendencia de hoy, y la suma de lo que se espera de cada cliente.
    Si están los dos, el promedio. El margen sale de probar el primer camino
    con los meses que ya pasaron (si no hay con qué, 10%). Pura."""
    objetivo = sumar_meses(ultimo, 1)
    anio = _por_anio_anterior(serie, objetivo)
    caminos = [c for c in (anio, float(suma_esperadas) if suma_esperadas > 0 else None) if c]
    venta = round(sum(caminos) / len(caminos)) if caminos else 0

    errores = []
    for mes, real in serie.items():
        estimado = _por_anio_anterior(serie, mes)
        if estimado and real > 0 and mes <= ultimo:
            errores.append(abs(estimado - real) / real)
    margen = sum(errores) / len(errores) if len(errores) >= 2 else 0.10
    margen = max(0.03, min(0.30, margen))
    actual = serie.get(ultimo, 0)
    anterior = serie.get(sumar_meses(objetivo, -12))
    return {
        "mes": objetivo.strftime("%Y-%m"),
        "venta": venta,
        "desde": round(venta * (1 - margen)),
        "hasta": round(venta * (1 + margen)),
        "margen_error": round(margen * 100, 1),
        "contra_este_mes": round(100 * (venta / actual - 1), 1) if actual else None,
        "contra_anio_anterior": round(100 * (venta / anterior - 1), 1) if anterior else None,
        "como": ("el mismo mes del año pasado con la tendencia de hoy, y lo que se espera de cada cliente"
                 if anio and suma_esperadas > 0 else
                 "el mismo mes del año pasado con la tendencia de hoy" if anio else
                 "lo que se espera de cada cliente según sus últimos meses"),
    }


# ---------------------------------------------------------------------------
# Base: carga, foto, tablero
# ---------------------------------------------------------------------------

async def serie_mensual(db: AsyncSession) -> dict[date, int]:
    filas = await db.execute(select(VipClienteMes.mes, func.sum(VipClienteMes.venta)).group_by(VipClienteMes.mes))
    return {m: int(v or 0) for m, v in filas.all()}


def tandas_de(ids: list[int], de_a: int = FILAS_POR_TANDA) -> list[list[int]]:
    """Una lista de números en tandas (una consulta con «IN» no lleva más de 32.767 valores). Pura."""
    return [ids[i:i + de_a] for i in range(0, len(ids), de_a)]


async def solo_de_antes(db: AsyncSession, desde: date, en_la_ventana) -> list[int]:
    """Los clientes con alguna fila en vip_cliente_mes de antes de `desde` y ninguna en la ventana (`en_la_ventana`:
    los que ya se leyeron de `desde` en adelante), ordenados. Solo sus números: la resta se hace acá."""
    de_antes = await db.execute(select(VipClienteMes.id_cliente).where(VipClienteMes.mes < desde).distinct())
    return sorted({int(c) for c, in de_antes.all()} - set(en_la_ventana))


async def recalcular(db: AsyncSession) -> int:
    """Rehace vip_clientes con los últimos meses cargados (y los que compraron solo antes, con su historia: todos
    los clientes cargados). Devuelve cuántos clientes quedaron. No commitea."""
    ultimo = await db.scalar(select(func.max(VipClienteMes.mes)))
    await db.execute(delete(VipCliente))
    if not ultimo:
        return 0
    primero = await db.scalar(select(func.min(VipClienteMes.mes)))
    estacional = factor_estacional(await serie_mensual(db), ultimo)
    desde = sumar_meses(ultimo, -(VENTANA_MESES - 1))
    columnas = (VipClienteMes.id_cliente, VipClienteMes.mes, VipClienteMes.venta, VipClienteMes.margen,
                VipClienteMes.tickets, VipClienteMes.venta_ecommerce, VipClienteMes.sucursal, VipClienteMes.categorias)
    filas = await db.execute(
        select(*columnas).where(VipClienteMes.mes >= desde).order_by(VipClienteMes.id_cliente, VipClienteMes.mes)
    )
    por_cliente: dict[int, list[tuple]] = defaultdict(list)
    for f in filas.all():
        por_cliente[f[0]].append(tuple(f[1:]))
    # Los que compraron solo antes de la ventana (Ivan, 28/12/2026: «no los dejes fuera, dejalos adentro»): son clientes
    # VIP de la lista que dejaron de comprar. Entran con su historia (sin compras en 12 meses: «Perdido», con su última
    # compra), así la base tiene a todos los clientes cargados y su sexo, edad y documento se guardan.
    # En dos pasos y sin «NOT IN (subconsulta)»: con la tabla de producción (más de 200.000 filas) Postgres no llega a
    # armar la tabla de la subconsulta en su memoria de trabajo y la recorre una vez por fila (no termina en 25 s).
    # Primero quiénes son (solo números, por el índice del mes) y después sus filas, por la clave primaria.
    for tanda in tandas_de(await solo_de_antes(db, desde, por_cliente.keys())):
        antes = await db.execute(
            select(*columnas).where(VipClienteMes.id_cliente.in_(tanda))
            .order_by(VipClienteMes.id_cliente, VipClienteMes.mes)
        )
        for f in antes.all():
            por_cliente[f[0]].append(tuple(f[1:]))
    fichas = [ficha(c, fs, ultimo, primero, estacional) for c, fs in por_cliente.items()]
    for i in range(0, len(fichas), FILAS_POR_TANDA):
        await db.execute(VipCliente.__table__.insert(), fichas[i:i + FILAS_POR_TANDA])
    return len(fichas)


def _variacion(ahora: float, antes: float) -> float | None:
    return round(100 * (ahora / antes - 1), 1) if antes else None


async def kpis_por_mes(db: AsyncSession) -> list[dict]:
    m = VipClienteMes
    filas = await db.execute(
        select(m.mes, func.sum(m.venta), func.sum(m.margen), func.count().filter(m.venta > 0), func.sum(m.tickets),
               func.sum(m.unidades), func.sum(m.venta_ecommerce), func.sum(m.venta_smart),
               func.sum(m.venta_marca_propia))
        .group_by(m.mes).order_by(m.mes)
    )
    salida = []
    for mes, venta, margen, clientes, tickets, unidades, ecom, smart, mp in filas.all():
        venta, tickets, clientes = int(venta or 0), int(tickets or 0), int(clientes or 0)
        salida.append({
            "mes": mes.strftime("%Y-%m"), "venta": venta, "margen": int(margen or 0), "clientes": clientes,
            "tickets": tickets, "unidades": int(unidades or 0), "venta_ecommerce": int(ecom or 0),
            "venta_smart": int(smart or 0), "venta_marca_propia": int(mp or 0),
            "ticket_promedio": round(venta / tickets) if tickets else 0,
            "frecuencia": round(tickets / clientes, 2) if clientes else 0,
        })
    return salida


def variacion_por_dia(ahora: float, dias_ahora: int, antes: float, dias_antes: int) -> float | None:
    """La variación de la venta por día, en %, con un decimal (dos ventanas con distinta cantidad de días: los 3
    meses hasta el último contra los 3 de antes). None si no hay con qué comparar. Pura."""
    if not antes or antes <= 0 or not dias_ahora or not dias_antes:
        return None
    return round(100 * ((ahora / dias_ahora) / (antes / dias_antes) - 1), 1)


async def dimensiones(db: AsyncSession, ultimo: date) -> dict[str, list[dict]]:
    """Por categoría, sucursal, canal y marca propia: la venta del último mes y
    de los últimos 3, cómo cambió contra los 3 de antes (por día: las dos
    ventanas pueden tener distinta cantidad de días) y contra el año
    anterior, y el margen."""
    dias_3m = sum(dias_del_mes(sumar_meses(ultimo, -k)) for k in range(3))
    dias_3m_antes = sum(dias_del_mes(sumar_meses(ultimo, -k)) for k in range(3, 6))
    desde = sumar_meses(ultimo, -14)
    filas = await db.execute(select(VipMesDimension).where(VipMesDimension.mes >= desde))
    acum: dict[tuple[str, str], dict] = {}
    for d in filas.scalars():
        a = acum.setdefault((d.dimension, d.valor), defaultdict(int))
        k = meses_entre(d.mes, ultimo)
        if k == 0:
            a["venta_mes"] += d.venta
            a["clientes_mes"] += d.clientes
        if 0 <= k <= 2:
            a["venta_3m"] += d.venta
            a["margen_3m"] += d.margen
        elif 3 <= k <= 5:
            a["venta_3m_antes"] += d.venta
        elif 12 <= k <= 14:
            a["venta_3m_anio_anterior"] += d.venta
    salida: dict[str, list[dict]] = {dim: [] for dim in DIMENSIONES}
    for (dim, valor), a in acum.items():
        if dim not in salida or not (a["venta_3m"] or a["venta_3m_antes"]):
            continue
        salida[dim].append({
            "valor": valor, "venta_mes": a["venta_mes"], "clientes_mes": a["clientes_mes"],
            "venta_3m": a["venta_3m"], "venta_3m_antes": a["venta_3m_antes"],
            "margen_3m": round(100 * a["margen_3m"] / a["venta_3m"], 1) if a["venta_3m"] else None,
            "contra_3m_antes": variacion_por_dia(a["venta_3m"], dias_3m, a["venta_3m_antes"], dias_3m_antes),
            "contra_anio_anterior": _variacion(a["venta_3m"], a["venta_3m_anio_anterior"]),
        })
    for lista in salida.values():
        lista.sort(key=lambda x: -x["venta_3m"])
    return salida


async def segmentos(db: AsyncSession) -> list[dict]:
    c = VipCliente
    filas = await db.execute(
        select(c.segmento, func.count(), func.sum(c.venta_3m), func.sum(c.venta_3m_antes), func.sum(c.venta_esperada))
        .group_by(c.segmento)
    )
    por = {s: (n, int(v3 or 0), int(v3a or 0), int(e or 0)) for s, n, v3, v3a, e in filas.all()}
    return [
        {"segmento": s, "clientes": por[s][0], "venta_3m": por[s][1], "venta_3m_antes": por[s][2],
         "venta_esperada": por[s][3]}
        for s in SEGMENTOS if s in por
    ]


def fila_carga(c: VipCarga, nombre: str | None) -> dict:
    return {
        "id": c.id, "archivo": c.archivo, "meses": c.meses, "filas_archivo": c.filas_archivo, "filas": c.filas,
        "clientes": c.clientes, "venta": c.venta, "estado": c.estado, "subido_por": nombre,
        "fecha": c.created_at.isoformat() if c.created_at else None,
    }


def fila_informe(i: VipInforme | None) -> dict | None:
    if not i:
        return None
    return {"id": i.id, "mes": i.mes.strftime("%Y-%m"), "analisis": i.analisis, "prediccion": i.prediccion,
            "con_ia": i.con_ia, "enviado_a": i.enviado_a, "autor": i.autor,
            "fecha": i.created_at.isoformat() if i.created_at else None}


async def tablero(db: AsyncSession) -> dict:
    """Todo lo que muestra la pantalla de una vez."""
    ultimo = await db.scalar(select(func.max(VipClienteMes.mes)))
    cargas = await db.execute(
        select(VipCarga, User.full_name).outerjoin(User, User.id == VipCarga.subido_por_id)
        .order_by(VipCarga.id.desc()).limit(12)
    )
    lista_cargas = [fila_carga(c, n) for c, n in cargas.all()]
    if not ultimo:
        return {"ultimo_mes": None, "meses": [], "dimensiones": {d: [] for d in DIMENSIONES}, "segmentos": [],
                "prediccion": None, "prediccion_valentina": None, "informe": None, "cargas": lista_cargas,
                "clientes": 0, "memoria": 0}
    segs = await segmentos(db)
    serie = await serie_mensual(db)
    informe = await db.scalar(select(VipInforme).order_by(VipInforme.id.desc()).limit(1))
    # La predicción de Valentina, si ya analizó el último mes cargado.
    suya = informe.prediccion if informe and informe.mes == ultimo and (informe.prediccion or {}).get("venta") else None
    return {
        "ultimo_mes": ultimo.strftime("%Y-%m"),
        "meses": await kpis_por_mes(db),
        "dimensiones": await dimensiones(db, ultimo),
        "segmentos": segs,
        "prediccion": prediccion_global(serie, ultimo, sum(s["venta_esperada"] for s in segs)),
        "prediccion_valentina": suya,
        "memoria": sum(1 for m in await memoria(db) if not m["tema"].startswith("_")),
        "informe": fila_informe(informe),
        "cargas": lista_cargas,
        "clientes": sum(s["clientes"] for s in segs),
    }


# ---------------------------------------------------------------------------
# El informe del mes: lo escribe Valentina (análisis y predicción)
# ---------------------------------------------------------------------------

def _kpi(meses: dict[str, dict], clave: date) -> dict | None:
    k = meses.get(clave.strftime("%Y-%m"))
    if not k:
        return None
    venta = k["venta"]
    return {
        "venta": venta, "margen_pct": round(100 * k["margen"] / venta, 1) if venta else None,
        "clientes_que_compraron": k["clientes"], "tickets": k["tickets"], "ticket_promedio": k["ticket_promedio"],
        "compras_por_cliente": k["frecuencia"],
        "parte_ecommerce_pct": round(100 * k["venta_ecommerce"] / venta, 1) if venta else None,
        "parte_marca_propia_pct": round(100 * k["venta_marca_propia"] / venta, 1) if venta else None,
    }


async def numeros_del_informe(db: AsyncSession) -> dict | None:
    """Los números que lee Valentina. Solo agregados y hasta 10
    números de cliente (sin nombres: la base no los tiene)."""
    datos = await tablero(db)
    if not datos["ultimo_mes"]:
        return None
    ultimo = mes_de(datos["ultimo_mes"])
    meses = {k["mes"]: k for k in datos["meses"]}
    dims = datos["dimensiones"]

    def movimientos(lista: list[dict], n: int) -> dict:
        # Solo lo que pesa (1% de la venta o más): una categoría de $ 5.000 que
        # cae 99% no es noticia (pasó con AUTOLIQUIDABLES, 25/11/2026).
        total = sum(x["venta_3m"] for x in lista) or 1
        con = [x for x in lista if x["contra_3m_antes"] is not None and x["venta_3m"] > 0
               and max(x["venta_3m"], x["venta_3m_antes"]) >= 0.01 * total]
        con.sort(key=lambda x: x["contra_3m_antes"])
        return {"los_que_mas_bajan": con[:n], "los_que_mas_suben": list(reversed(con[-n:]))}

    c = VipCliente
    mirar = await db.execute(
        select(c.id_cliente, c.segmento, c.riesgo, c.venta_3m, c.venta_3m_antes, c.categoria, c.sucursal)
        .where(c.segmento.in_(["En riesgo", "Bajando"]))
        .order_by((c.venta_3m_antes - c.venta_3m).desc()).limit(10)
    )
    return {
        "ultimo_mes": nombre_mes(ultimo),
        "meses_cargados": f"{nombre_mes(mes_de(datos['meses'][0]['mes']))} a {nombre_mes(ultimo)}",
        "clientes_vip": datos["clientes"],
        "el_mes": _kpi(meses, ultimo),
        "el_mes_anterior": _kpi(meses, sumar_meses(ultimo, -1)),
        "el_mismo_mes_del_anio_anterior": _kpi(meses, sumar_meses(ultimo, -12)),
        "venta_por_mes": {k["mes"]: k["venta"] for k in datos["meses"][-13:]},
        "categorias_ultimos_3_meses": dims["categoria"][:10],
        "categorias_movimientos": movimientos(dims["categoria"], 3),
        "sucursales_movimientos": movimientos(dims["sucursal"], 3),
        "canales": dims["canal"],
        "segmentos": datos["segmentos"],
        "clientes_a_mirar": [
            {"cliente": f[0], "segmento": f[1], "riesgo": f[2], "venta_ultimos_3_meses": f[3],
             "venta_3_meses_antes": f[4], "compra_mas": f[5], "sucursal": f[6]}
            for f in mirar.all()
        ],
        "prediccion_de_valentina": datos["prediccion"],
    }


# ---------------------------------------------------------------------------
# Lo que necesita Valentina, que trabaja desde la nube del Escuadrón Lechuza
# ---------------------------------------------------------------------------
#
# Ivan (25/11/2026): "los agentes no deben de estar alojados dentro de nuestra
# plataforma… necesito que sean agentes reales… que cuestionen nuestras
# decisiones… que investiguen". La plataforma no escribe informes ni manda
# mails: guarda los datos, se los da a Valentina (con su propia cuenta y el
# permiso de Clientes VIP), guarda lo que ella aprende (su memoria: datos de
# clientes y del negocio, por eso acá y no en el repo público) y muestra lo
# que publica. Ella: .claude/agents/valentina-economista.md.

AGENTE_VIP = "valentina"
AMBITO_VIP = "clientes_vip"


def fila_memoria(m) -> dict:
    return {"id": m.id, "tema": m.tema, "texto": m.texto, "fuente": m.fuente, "activo": m.activo,
            "fecha": m.created_at.isoformat() if m.created_at else None,
            "actualizado": m.updated_at.isoformat() if m.updated_at else None}


async def memoria(db: AsyncSession, incluir_retiradas: bool = False) -> list[dict]:
    from app.models.agente_memoria import AgenteMemoria

    q = select(AgenteMemoria).where(AgenteMemoria.ambito == AMBITO_VIP)
    if not incluir_retiradas:
        q = q.where(AgenteMemoria.activo.is_(True))
    filas = await db.execute(q.order_by(AgenteMemoria.tema, AgenteMemoria.id))
    return [fila_memoria(m) for m in filas.scalars()]


async def publicar_informe(db: AsyncSession, mes: date, analisis: str, prediccion: dict, autor: str) -> VipInforme:
    """Guarda el informe que escribió Valentina (o quien sea del Escuadrón). Commitea."""
    informe = VipInforme(mes=mes, analisis=analisis, prediccion=prediccion or {}, con_ia=True, autor=autor)
    db.add(informe)
    await db.commit()
    await db.refresh(informe)
    return informe


COLUMNAS_CLIENTES_MES = ("id_cliente", "mes", "venta", "margen", "unidades", "tickets", "dias", "venta_ecommerce",
                         "venta_smart", "venta_marca_propia", "sucursal", "categorias")
COLUMNAS_DIMENSIONES = ("mes", "dimension", "valor", "venta", "margen", "unidades", "tickets", "clientes")
COLUMNAS_CLIENTES = ("id_cliente", "segmento", "riesgo", "venta_esperada", "venta_12m", "venta_3m", "venta_3m_antes",
                     "margen_12m", "tickets_12m", "meses_con_compra", "ultimo_mes", "sucursal", "categoria",
                     "parte_ecommerce")
TABLAS_CSV = {
    "clientes_mes": (VipClienteMes, COLUMNAS_CLIENTES_MES, (VipClienteMes.mes, VipClienteMes.id_cliente)),
    "dimensiones": (VipMesDimension, COLUMNAS_DIMENSIONES, (VipMesDimension.mes, VipMesDimension.dimension)),
    "clientes": (VipCliente, COLUMNAS_CLIENTES, (VipCliente.id_cliente,)),
}
# Las tablas con mes, que «desde» y «hasta» filtran. La foto de cada cliente
# (vip_clientes) no tiene fecha: va siempre entera.
MES_DE_TABLA = {"clientes_mes": VipClienteMes.mes, "dimensiones": VipMesDimension.mes}


def filtro_de_meses(desde: str | None, hasta: str | None) -> tuple[date | None, date | None]:
    """«desde» y «hasta» de /clientes-vip/datos (AAAA-MM), como meses. Pura.

    «desde» se incluye y «hasta» no: hasta=2026-01 trae de lo primero que haya
    a diciembre de 2025 (Ivan, 09/12/2026: «desde el inicio hasta el primero
    de enero de 2026»). Vacíos, no filtran. ValueError con el motivo si un mes
    no se entiende o si «desde» no es anterior a «hasta» (no traería nada).
    """
    def leer(nombre: str, texto: str | None) -> date | None:
        if not texto:
            return None
        try:
            return mes_de(texto)
        except ValueError:
            raise ValueError(f"«{nombre}» tiene que ser un mes con la forma AAAA-MM, por ejemplo 2026-01") from None

    d, h = leer("desde", desde), leer("hasta", hasta)
    if d and h and d >= h:
        raise ValueError("«desde» tiene que ser anterior a «hasta», que no se incluye: así no trae ningún mes")
    return d, h


_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _celda(v) -> str:
    if v is None:
        return ""
    if isinstance(v, date):
        return v.strftime("%Y-%m") if v.day == 1 else v.isoformat()
    t = str(v)
    # Un texto que empieza con = + - @ Excel lo toma como fórmula al abrir el
    # CSV: se le antepone un apóstrofo (revisión de seguridad, 03/12/2026).
    # Solo a textos: los números negativos quedan como están.
    if isinstance(v, str) and t[:1] in _FORMULA:
        t = "'" + t
    return '"' + t.replace('"', '""') + '"' if any(c in t for c in (";", '"', "\n")) else t


# Lo mismo que _celda, elegido una vez por columna y no preguntado en cada
# celda (09/12/2026). El servidor tenía 0,1 de CPU (1 desde el 14/12/2026): 1,5 millones de filas de
# clientes_mes eran ~60 s de CPU (unos 10 minutos allá); así, ~15 s. Lo cuida
# test_el_csv_rapido_es_igual_al_de_siempre.

def _entero_csv(v) -> str:
    return "" if v is None else str(v)


def _texto_csv(v) -> str:
    if v is None:
        return ""
    if v[:1] in _FORMULA:
        v = "'" + v
    if ";" in v or '"' in v or "\n" in v:
        return '"' + v.replace('"', '""') + '"'
    return v


@lru_cache(maxsize=512)
def _fecha_csv(v) -> str:
    # Son meses: unos pocos distintos en toda la tabla.
    return _celda(v)


def _formato_de(columna) -> Callable[[object], str]:
    try:
        tipo = columna.type.python_type
    except NotImplementedError:
        return _celda
    return {int: _entero_csv, str: _texto_csv, date: _fecha_csv}.get(tipo, _celda)


async def csv_de(db: AsyncSession, tabla: str, desde: date | None = None, hasta: date | None = None):
    """Una tabla entera en CSV (separado por ;), de a pedazos para no llenar la
    memoria. Con «desde» (incluido) o «hasta» (sin incluir), solo esos meses en
    las tablas que tienen mes (MES_DE_TABLA): la foto va entera."""
    modelo, columnas, orden = TABLAS_CSV[tabla]
    salto = "\n"
    yield ";".join(columnas) + salto
    cols = [modelo.__table__.c[c] for c in columnas]
    formatos = [_formato_de(c) for c in cols]
    consulta = select(*cols).order_by(*orden)
    mes = MES_DE_TABLA.get(tabla)
    if mes is not None and desde is not None:
        consulta = consulta.where(mes >= desde)
    if mes is not None and hasta is not None:
        consulta = consulta.where(mes < hasta)
    resultado = await db.stream(consulta.execution_options(yield_per=5000))
    # De a tandas de 5.000 (yield_per), no fila por fila: cada fila pedida
    # suelta es un salto de greenlet, y eso solo era la mitad del tiempo.
    async for tanda in resultado.partitions():
        yield salto.join([";".join([f(v) for f, v in zip(formatos, fila)]) for fila in tanda]) + salto


def ahora() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# La lista de clientes, de todo o de un mes (Ivan, 15/12/2026: «quiero ver en
# la página los datos de enero nomás de 2026»; pedido #7 de la pizarra). La
# usan la pantalla y Valentina en su chat.
# ---------------------------------------------------------------------------

ORDENES_LISTA = ("riesgo", "alerta", "venta", "esperada", "caida", "cliente")


def fila_cliente(c: VipCliente) -> dict:
    return {
        "id_cliente": c.id_cliente, "segmento": c.segmento, "riesgo": c.riesgo, "venta_esperada": c.venta_esperada,
        "venta_12m": c.venta_12m, "venta_3m": c.venta_3m, "venta_3m_antes": c.venta_3m_antes,
        "margen_12m": c.margen_12m, "tickets_12m": c.tickets_12m, "meses_con_compra": c.meses_con_compra,
        "ultimo_mes": c.ultimo_mes.strftime("%Y-%m") if c.ultimo_mes else None, "sucursal": c.sucursal,
        "categoria": c.categoria, "parte_ecommerce": c.parte_ecommerce,
    }


def _orden_de_la_lista(orden: str, con_mes: bool) -> tuple:
    c, m = VipCliente, VipClienteMes
    if not con_mes:
        return {
            "riesgo": (c.riesgo.desc(), c.venta_3m_antes.desc()),
            "venta": (c.venta_12m.desc(),),
            "esperada": (c.venta_esperada.desc(),),
            "caida": ((c.venta_3m_antes - c.venta_3m).desc(),),
            "cliente": (c.id_cliente,),
        }.get(orden) or (c.riesgo.desc(), c.venta_3m_antes.desc())
    # Con un mes: «los que más compran» es lo que compraron ESE mes.
    return {
        "riesgo": (c.riesgo.desc().nullslast(), m.venta.desc()),
        "venta": (m.venta.desc(),),
        "esperada": (c.venta_esperada.desc().nullslast(), m.venta.desc()),
        "caida": ((c.venta_3m_antes - c.venta_3m).desc().nullslast(), m.venta.desc()),
        "cliente": (m.id_cliente,),
    }.get(orden) or (c.riesgo.desc().nullslast(), m.venta.desc())


def perfil_de_la_fila(perfil, id_cliente: int) -> dict | None:
    """El perfil del mes de un cliente (etapa 3): quintil de gasto, canal principal (y la parte online), tipo,
    sucursal principal y estado de ese mes, como los calculó el trabajo (no se recalculan: un 50,4% online no puede
    dar Ecommerce en un lado y Salón en el otro). None si no hay perfil o el cliente no está."""
    if perfil is None:
        return None
    return perfil.de(id_cliente)


async def lista_de_clientes(db: AsyncSession, *, segmento: str | None = None, texto: str | None = None,
                            orden: str = "riesgo", mes: date | None = None, pagina: int = 1,
                            por_pagina: int = 50, ids: list[int] | None = None, perfil=None,
                            traer_perfil: bool = False, en_orden: list[int] | None = None) -> dict:
    """{total, pagina, por_pagina, filas}. Sin `mes`, la foto de hoy de cada cliente (como siempre). Con
    `mes`, solo los que compraron ese mes, cada uno con lo de ese mes en `mes` (venta, margen, unidades,
    compras y días con compra) además de su foto de hoy.

    Etapa 3: con `ids` (los del grupo del filtro general), solo esos: la lista va a Postgres como bigint[] y se une
    por el número de cliente. Con `perfil` (el del mes, o el del último), cada fila trae `perfil`: su quintil, canal,
    tipo y sucursal principal. Con `traer_perfil` (y sin `perfil`), lo trae en la misma consulta que cuenta (el del
    mes, o el del último): sin un viaje más a la base. Devuelve también `perfil_mes`.

    Con orden «alerta» y `en_orden` (los clientes en alerta, el de más plata primero), van primero esos y en ese orden."""
    from sqlalchemy import BigInteger, bindparam, or_  # noqa: PLC0415
    from sqlalchemy.dialects.postgresql import ARRAY  # noqa: PLC0415

    from app.models.clientes_vip import VipClientePerfil  # noqa: PLC0415
    from app.services import clientes_vip_filtro as filtro_vip  # noqa: PLC0415
    from app.services.vip_resumenes import perfil as pf  # noqa: PLC0415
    c, m = VipCliente, VipClienteMes
    extra = []
    if perfil is None and traer_perfil:
        if filtro_vip.hay_tabla_de_perfiles():
            del_mes = mes if mes is not None else select(func.max(VipClienteMes.mes)).scalar_subquery()
            extra = [select(VipClientePerfil.datos).where(VipClientePerfil.mes == del_mes).scalar_subquery()]
        else:  # la 0123 todavía corriendo (o la primera vez): aparte, en un punto de guardado
            perfil = (await filtro_vip.del_mes(db, mes))[3]
    filtro = []
    grupo = None
    if ids is not None:
        grupo = (func.unnest(bindparam("ids_del_grupo", list(ids), type_=ARRAY(BigInteger)))
                 .table_valued("id_cliente").render_derived(name="grupo"))
    if segmento:
        filtro.append(c.segmento == segmento)
    t = (texto or "").strip()
    if t:
        condiciones = [c.sucursal.ilike(f"%{t}%"), c.categoria.ilike(f"%{t}%")]
        if mes is not None:
            condiciones.append(m.sucursal.ilike(f"%{t}%"))
        if t.isdigit():
            condiciones.append((m.id_cliente if mes is not None else c.id_cliente) == int(t))
        filtro.append(or_(*condiciones))
    desde = (pagina - 1) * por_pagina
    orden_de_alertas = None
    if orden == "alerta" and en_orden:
        orden_de_alertas = (func.unnest(bindparam("en_orden", list(en_orden), type_=ARRAY(BigInteger)))
                            .table_valued("id_cliente", with_ordinality="puesto").render_derived(name="orden_alertas"))

    def ordenar(consulta, id_cliente, con_mes: bool):
        if orden_de_alertas is None:
            return consulta.order_by(*_orden_de_la_lista(orden, con_mes))
        return (consulta.outerjoin(orden_de_alertas, orden_de_alertas.c.id_cliente == id_cliente)
                .order_by(orden_de_alertas.c.puesto.nullslast(), *_orden_de_la_lista("venta", con_mes)))
    if mes is None:
        base = select(c) if grupo is None else select(c).join(grupo, grupo.c.id_cliente == c.id_cliente)
        cuenta = select(func.count()).select_from(c)
        if grupo is not None:
            cuenta = cuenta.join(grupo, grupo.c.id_cliente == c.id_cliente)
        total, perfil = await _contar(db, cuenta.where(*filtro), extra, perfil, pf)
        filas = (await db.execute(ordenar(base.where(*filtro), c.id_cliente, False)
                                  .offset(desde).limit(por_pagina))).scalars().all()
        salida = [fila_cliente(x) for x in filas]
        for fila in salida:
            fila["perfil"] = perfil_de_la_fila(perfil, fila["id_cliente"])
        return {"total": total or 0, "pagina": pagina, "por_pagina": por_pagina, "filas": salida,
                "perfil_mes": perfil.mes if perfil is not None else None}
    del_mes = [m.mes == mes, m.venta > 0, *filtro]
    cuenta = select(func.count()).select_from(m).outerjoin(c, c.id_cliente == m.id_cliente)
    consulta = select(m, c).outerjoin(c, c.id_cliente == m.id_cliente)
    if grupo is not None:
        cuenta = cuenta.join(grupo, grupo.c.id_cliente == m.id_cliente)
        consulta = consulta.join(grupo, grupo.c.id_cliente == m.id_cliente)
    total, perfil = await _contar(db, cuenta.where(*del_mes), extra, perfil, pf)
    filas = (await db.execute(
        ordenar(consulta.where(*del_mes), m.id_cliente, True).offset(desde).limit(por_pagina)
    )).all()
    salida = []
    for de_mes, cliente in filas:
        fila = fila_cliente(cliente) if cliente is not None else {
            "id_cliente": de_mes.id_cliente, "segmento": None, "riesgo": None, "venta_esperada": None, "venta_12m": None,
            "venta_3m": None, "venta_3m_antes": None, "margen_12m": None, "tickets_12m": None, "meses_con_compra": None,
            "ultimo_mes": None, "sucursal": de_mes.sucursal, "categoria": None, "parte_ecommerce": None,
        }
        fila["mes"] = {"mes": de_mes.mes.strftime("%Y-%m"), "venta": de_mes.venta, "margen": de_mes.margen,
                       "unidades": de_mes.unidades, "tickets": de_mes.tickets, "dias": de_mes.dias,
                       "sucursal": de_mes.sucursal}
        fila["perfil"] = perfil_de_la_fila(perfil, de_mes.id_cliente)
        salida.append(fila)
    return {"total": total or 0, "pagina": pagina, "por_pagina": por_pagina, "filas": salida,
            "perfil_mes": perfil.mes if perfil is not None else None}


async def _contar(db: AsyncSession, cuenta, extra: list, perfil, pf):
    """(total, perfil): cuántos hay y, si `extra` trae la consulta del perfil, el perfil (en la misma consulta)."""
    if not extra:
        return await db.scalar(cuenta), perfil
    total, datos = (await db.execute(cuenta.add_columns(*extra))).one()
    return total, pf.leer_perfil(bytes(datos)) if datos is not None else perfil
