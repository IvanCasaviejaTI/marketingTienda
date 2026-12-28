"""La etapa 2 de Clientes VIP del lado de la API: cuándo se arman los resúmenes, el estado y «Rearmar».

- Después de cada carga (`despues_de_una_carga`, una tarea de fondo de /terminar): agenda la revisión y vuelve
  enseguida, así el pedido termina apenas termina la compactación.
- La revisión (`revisar`) arma el plan con la base (barato: no lee los datos del detalle). Si hay meses
  pendientes, lanza el trabajo aparte (`pedir`): devuelve memoria, espera si la API está alta, espera su turno
  (nunca junto con los precios, las campañas o el chequeo diario) y corre `python -m app.jobs.vip_resumenes`.
- Cada hora (`run_resumenes_vip_loop`, desde app/main.py) se revisa otra vez: retoma lo pendiente, lo que cortó
  un reinicio, un cambio de reglas o de versión y una carga que terminó mientras la API se reiniciaba.
- Antes de cada revisión (`lista_al_dia`): si la lista de clientes (vip_clientes) no tiene a los mismos clientes que
  lo cargado, se rehace sola. El perfil se rearma solo con un cambio de versión; la lista, hasta el 28/12/2026, solo
  al terminar una carga: así las dos mitades de la pantalla quedan con el mismo total sin un paso a mano al publicar.
- Qué pasa cuando algo falla: error (código 1), un reintento a los 60 s; memoria (99, o lo mató el sistema),
  tiempo (más de 30 minutos) o la base casi llena (97): «falló», sin reintento, hasta que cambien los datos o
  alguien apriete «Rearmar»; cambiaron los datos mientras leía (98): se revisa otra vez sin contar el intento;
  un deploy a la mitad: la revisión al arrancar la marca «cortada» y la relanza una vez (si se corta dos veces
  con los mismos datos, «falló»).
Lo anterior queda siempre entero: el trabajo escribe todo en una sola transacción.
- Las acciones de la etapa 4 (app/services/clientes_vip_acciones.py) se miden cuando el trabajo termina «lista» (el
  riesgo sale del perfil del mes nuevo) y en cada revisión de la hora (`medir_acciones`).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import aparte, memoria
from app.models.clientes_vip import VipResumenCorrida
from app.services.clientes_vip_reglas import EXCLUIDOS, nombre_mes
from app.services.vip_resumenes import plan as pl
from app.services.vip_resumenes import reglas

logger = logging.getLogger(__name__)

NOMBRE = "los resúmenes de Clientes VIP"
MODULO = "app.jobs.vip_resumenes"
TOPE_S = 1800                 # 30 minutos
ESPERA_ARRANQUE_S = 180       # la primera revisión, a los 3 minutos de arrancar
CADA_S = 3600                 # y después, cada hora
ESPERA_REINTENTO_S = 60
API_ALTA_MB = 600             # si la API está más arriba, se espera a que baje (VIP_RESUMENES_API_ALTA_MB lo cambia)
# Cómo empieza el error de una corrida que quedó para después porque la API estaba alta: así el estado lo dice
# («esperan a que baje la memoria del servidor») en vez de «unos minutos».
API_ALTA = "la API estaba en"
ESPERA_API_S = 30
ESPERA_API_MAX_S = 600
CORTES_MAXIMOS = 2
# Una carga «cargando» de menos de estas horas se está subiendo ahora: la lista de clientes la rehace su /terminar.
# Una más vieja se cortó (ya pisó vip_cliente_mes y nadie la va a terminar): no frena a `lista_al_dia`.
HORAS_SUBIENDO = 2
# Cuántos clientes están en lo cargado y no en la lista, o al revés (0: la lista está al día), y si alguien está
# subiendo un archivo ahora. Una pasada por vip_cliente_mes (solo los números) y otra por vip_clientes.
SQL_LISTA_AL_DIA = (
    "SELECT (SELECT count(*) FROM (SELECT DISTINCT id_cliente FROM vip_cliente_mes) m "
    "FULL JOIN vip_clientes c ON c.id_cliente = m.id_cliente WHERE m.id_cliente IS NULL OR c.id_cliente IS NULL), "
    "EXISTS (SELECT 1 FROM vip_cargas WHERE estado = 'cargando' AND created_at > now() - make_interval(hours => :horas))")

# Lo que le llega al proceso por el entorno (además del de la API): menos arenas de malloc y un solo hilo para
# numpy. La base va por el entorno, nunca por la entrada ni por la salida.
ENV = {"MALLOC_ARENA_MAX": "2", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}

_tareas: set[asyncio.Task] = set()
_estado: dict = {"corriendo": False, "otra_vez": False}
# Cuándo arrancó este proceso: lo que quedó «pendiente» o «corriendo» de antes es de un proceso que ya no existe.
_ARRANQUE = datetime.now(timezone.utc)


def _settings():
    from app.core.config import settings  # noqa: PLC0415

    return settings


def _sesion():
    from app.core.database import AsyncSessionLocal  # noqa: PLC0415

    return AsyncSessionLocal()


def _abs(d: date) -> int:
    return d.year * 12 + d.month - 1


# ---------------------------------------------------------------------------
# El plan, con la base
# ---------------------------------------------------------------------------

# Las tablas de la etapa 6 las crea la 0131, que en Render corre con el servidor ya atendiendo: hasta verlas, la
# huella de persona va en un punto de guardado (sin la tabla, no suma nada: la huella queda como antes).
_HAY_PERSONA = {"vista": False}
_HAY_MARCA = {"vista": False}


async def huellas_extra(db: AsyncSession) -> list:
    """Lo que la etapa 6 suma a la base de la huella de cada mes: la de los datos de persona (y, desde la parte 3, la
    del catálogo de marca propia). Vacía si no hay datos (o la tabla todavía no está)."""
    extra = []
    for nombre, sql, vista in (("persona", pl.SQL_HUELLA_PERSONA, _HAY_PERSONA),
                               ("marca_propia", pl.SQL_HUELLA_MARCA, _HAY_MARCA)):
        try:
            if vista["vista"]:
                n, h = (await db.execute(text(sql))).one()
            else:
                async with db.begin_nested():
                    n, h = (await db.execute(text(sql))).one()
                vista["vista"] = True
        except SQLAlchemyError:
            continue
        if n:
            extra.append([nombre, h])
    return extra


async def leer_plan(db: AsyncSession, forzar: bool = False) -> dict:
    """El plan, con lo que hay hoy en la base. No lee los datos del detalle: cuatro consultas chicas."""
    cargas = pl.cargas_de((await db.execute(text("SELECT id, meses, estado FROM vip_cargas"))).all())
    indice = {(int(c), str(n)): (int(p), int(m)) for c, n, p, m in (await db.execute(text(
        "SELECT carga_id, nombre, count(*), max(id) FROM vip_detalle GROUP BY carga_id, nombre"))).all()}
    guardadas = {_abs(m): h for m, h in (await db.execute(text(
        "SELECT mes, huella FROM vip_resumen WHERE bloque = 'informe'"))).all()}
    return pl.armar_plan(cargas, indice, guardadas, EXCLUIDOS, forzar, costos=await costos_por_mes(db),
                         extra=await huellas_extra(db))


_HAY_COSTOS = {"vista": False}


async def costos_por_mes(db: AsyncSession) -> dict[int, int]:
    """La carga de costos que manda en cada mes (etapa 5). Vacío si la tabla todavía no está (la 0130 corriendo con el
    servidor ya atendiendo): en un punto de guardado solo hasta verla una vez."""
    sql = text(pl.SQL_COSTOS)
    if _HAY_COSTOS["vista"]:
        filas = (await db.execute(sql)).all()
    else:
        try:
            async with db.begin_nested():
                filas = (await db.execute(sql)).all()
        except SQLAlchemyError:
            return {}
        _HAY_COSTOS["vista"] = True
    return {_abs(m): int(c) for m, c in filas}


async def _ultima(db: AsyncSession) -> VipResumenCorrida | None:
    return await db.scalar(select(VipResumenCorrida).order_by(VipResumenCorrida.id.desc()).limit(1))


async def _nueva(db: AsyncSession, motivo: str, huella: str | None, meses: list[str], intento: int = 1,
                 cortes: int = 0, pedido_por: int | None = None) -> VipResumenCorrida:
    c = VipResumenCorrida(motivo=motivo[:80], huella=huella, meses=meses, intento=intento, cortes=cortes,
                          pedido_por_id=pedido_por, estado="pendiente")
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def _anotar(corrida_id: int, **campos) -> None:
    async with _sesion() as db:
        c = await db.get(VipResumenCorrida, corrida_id)
        if c is None:
            return
        for k, v in campos.items():
            if k == "error" and v:
                v = str(v)[:400]
            setattr(c, k, v)
        await db.commit()


# ---------------------------------------------------------------------------
# Lanzar el trabajo
# ---------------------------------------------------------------------------

def _entrada(corrida_id: int, forzar: bool) -> dict:
    s = _settings()
    return {"corrida": corrida_id, "forzar": forzar, "tope_mb": int(getattr(s, "VIP_RESUMENES_TOPE_MB", 250)),
            "base_tope_mb": int(getattr(s, "BASE_TOPE_MB", 400)), "excluidos": sorted(EXCLUIDOS)}


def _api_alta_mb() -> int:
    """Hasta cuánta memoria de la API se lanza el trabajo: VIP_RESUMENES_API_ALTA_MB si está en el entorno (se
    cambia en Render sin tocar el código); si no, API_ALTA_MB (se diseña para 1 GB: 600 de la API + el tope del
    trabajo)."""
    valor = getattr(_settings(), "VIP_RESUMENES_API_ALTA_MB", None)
    return API_ALTA_MB if valor is None else int(valor)


def _env() -> dict[str, str]:
    url = _settings().DATABASE_URL
    return {**ENV, "DATABASE_URL": url, "PYTHONIOENCODING": "utf-8"}


async def pedir(corrida_id: int, forzar: bool = False) -> str:
    """Corre el trabajo para la corrida `corrida_id` (ya anotada como «pendiente»). Devuelve cómo terminó:
    «lista», «al_dia», «reintentar» (error, primer intento), «otra_vez» (cambiaron los datos), «fallo» o
    «pendiente» (la API sigue alta: queda para la revisión de cada hora)."""
    await memoria.devolver()
    esperado = 0
    alta = _api_alta_mb()
    while True:
        mb = memoria.memoria_mb()
        if mb is None or mb <= alta:
            break
        if esperado >= ESPERA_API_MAX_S:
            await _anotar(corrida_id, estado="cortada", termino_at=_ahora(),
                          error=f"{API_ALTA} {mb:.0f} MB (se arman con {alta} MB o menos): se vuelve a probar en la "
                                "revisión de cada hora")
            logger.warning("vip_resumenes: la API sigue en %.0f MB: la corrida %d queda pendiente", mb, corrida_id)
            return "pendiente"
        await asyncio.sleep(ESPERA_API_S)
        esperado += ESPERA_API_S
        await memoria.devolver()
    async with aparte.turno(NOMBRE):
        await _anotar(corrida_id, estado="corriendo", empezo_at=_ahora())
        r = await aparte.correr(NOMBRE, MODULO, _entrada(corrida_id, forzar), tope_s=TOPE_S, env=_env())
    codigo, resultado = r["codigo"], r["resultado"] or {}
    pico = resultado.get("pico_mb")
    if r["ok"]:
        estado = resultado.get("resultado") or "lista"
        await _anotar(corrida_id, codigo=0, segundos=float(r["segundos"]),
                      **({"pico_mb": float(pico)} if pico is not None else {}))
        if estado == "lista":
            # Cada corrida reescribe los cortes, el catálogo, los informes y los perfiles que rearmó: se devuelve ese lugar.
            from app.services.espacio import compactar_en_segundo_plano  # noqa: PLC0415

            tarea = asyncio.get_running_loop().create_task(compactar_en_segundo_plano(
                ["vip_resumen", "vip_cliente_perfil", "vip_cliente_oportunidad"]))
            _tareas.add(tarea)
            tarea.add_done_callback(_tareas.discard)
        return estado
    if codigo == 98:
        await _anotar(corrida_id, estado="cortada", codigo=98, termino_at=_ahora(),
                      error="cambiaron los datos mientras se leían: se vuelve a revisar")
        return "otra_vez"
    if codigo in (99, 137) or (codigo is not None and codigo < 0):
        error = "memoria: el trabajo pasó su tope de memoria y se cortó (la API siguió)"
    elif codigo is None:
        error = f"tiempo: pasó de {TOPE_S // 60} minutos y se cortó"
    elif codigo == 97:
        error = "la base está casi llena: no se guardó nada (BASE_TOPE_MB)"
    else:
        error = f"el trabajo terminó con error (código {codigo})"
    if codigo not in (97, 99, 137, None) and not (codigo is not None and codigo < 0):
        c = await _leer(corrida_id)
        if c is not None and c.intento < 2:
            await _anotar(corrida_id, estado="pendiente", codigo=codigo, error=error + ": se reintenta en un minuto")
            return "reintentar"
    await _anotar(corrida_id, estado="fallo", codigo=codigo, termino_at=_ahora(), error=error)
    logger.error("vip_resumenes: la corrida %d falló: %s", corrida_id, error)
    return "fallo"


async def _leer(corrida_id: int) -> VipResumenCorrida | None:
    async with _sesion() as db:
        return await db.get(VipResumenCorrida, corrida_id)


def _ahora():
    from datetime import datetime, timezone  # noqa: PLC0415

    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# La revisión
# ---------------------------------------------------------------------------

async def revisar(motivo: str, forzar: bool = False, corrida_id: int | None = None,
                  dormir=asyncio.sleep) -> str:
    """Mira si hay meses por armar y, si hay, corre el trabajo. Si ya hay una revisión andando en este proceso,
    la anota para «otra vez al terminar» y vuelve. Devuelve cómo quedó."""
    if _estado["corriendo"]:
        _estado["otra_vez"] = True
        if corrida_id is not None:  # un «Rearmar» mientras corre otra: queda pendiente para la vuelta siguiente
            _estado["forzar"] = (_estado.get("forzar") or []) + [corrida_id]
        return "en_cola"
    _estado["corriendo"] = True
    try:
        resultado = await _sin_colgar(motivo, forzar, corrida_id, dormir)
        while _estado["otra_vez"]:
            _estado["otra_vez"] = False
            pendientes = _estado.pop("forzar", None) or []
            if pendientes:
                resultado = await _sin_colgar("rearmar a mano", True, pendientes[-1], dormir)
            else:
                resultado = await _sin_colgar("otra vez al terminar", False, None, dormir)
        return resultado
    finally:
        _estado["corriendo"] = False
        _estado.pop("actual", None)


async def _sin_colgar(motivo: str, forzar: bool, corrida_id: int | None, dormir) -> str:
    """Una revisión; si se rompe en el medio (la base no contesta, no se pudo lanzar el proceso), la corrida en
    curso queda «falló» con el motivo, en vez de quedar «pendiente» o «corriendo» para siempre."""
    try:
        return await _revisar_una_vez(motivo, forzar, corrida_id, dormir)
    except Exception as exc:
        actual = _estado.get("actual") or corrida_id
        logger.error("vip_resumenes: la revisión (%s) no terminó: %s", motivo, type(exc).__name__)
        if actual is not None:
            try:
                await _anotar(actual, estado="fallo", termino_at=_ahora(),
                              error=f"no terminó ({type(exc).__name__})")
            except Exception:  # noqa: BLE001  (si la base no contesta, la marca la revisión al arrancar)
                pass
        return "fallo"


async def _revisar_una_vez(motivo: str, forzar: bool, corrida_id: int | None, dormir) -> str:
    vueltas = 0
    intento = 1
    while True:
        vueltas += 1
        async with _sesion() as db:
            plan = await leer_plan(db, forzar)
            if plan.get("borrar") and (plan["vacio"] or not plan["objetivo"]):
                meses_viejos = {"meses": [date(a // 12, a % 12 + 1, 1) for a in plan["borrar"]]}
                await db.execute(text("DELETE FROM vip_resumen WHERE bloque IN ('informe', 'cubo', 'estados', 'dias', "
                                      "'margen', 'oportunidades') AND mes = ANY(:meses)"), meses_viejos)
                await _borrar_perfiles(db, meses_viejos)
                await db.commit()
            if plan["vacio"] or not plan["objetivo"]:
                if corrida_id is not None:
                    await _anotar(corrida_id, estado="al_dia", termino_at=_ahora(), codigo=0)
                return "al_dia"
            meses = [pl.mes_txt(a) for a in plan["objetivo"]]
            if corrida_id is None:
                ultima = await db.scalar(select(VipResumenCorrida).where(VipResumenCorrida.huella == plan["huella"])
                                         .order_by(VipResumenCorrida.id.desc()).limit(1))
                if ultima is not None and ultima.estado == "fallo" and intento == 1:
                    return "fallo"  # hasta que cambien los datos o alguien apriete «Rearmar»
                if ultima is not None and ultima.estado in ("pendiente", "corriendo"):
                    corrida_id = ultima.id
                else:
                    cortes = ultima.cortes if ultima is not None and ultima.estado == "cortada" else 0
                    if cortes >= CORTES_MAXIMOS:
                        await _anotar(ultima.id, estado="fallo", termino_at=_ahora(),
                                      error="se cortó dos veces con el servidor: no se vuelve a lanzar solo")
                        return "fallo"
                    corrida_id = (await _nueva(db, motivo, plan["huella"], meses, intento, cortes)).id
            else:
                await _anotar(corrida_id, huella=plan["huella"], meses=meses, intento=intento)
        logger.info("vip_resumenes: %s: %d meses a armar (corrida %d)", motivo, len(meses), corrida_id)
        _estado["actual"] = corrida_id
        r = await pedir(corrida_id, forzar)
        if r == "otra_vez" and vueltas < 4:
            corrida_id = None
            continue
        if r == "reintentar":   # la misma corrida, con el intento 2
            await dormir(ESPERA_REINTENTO_S)
            intento = 2
            continue
        return r


async def _borrar_perfiles(db: AsyncSession, params: dict) -> None:
    """Los perfiles de la etapa 3 de esos meses y las oportunidades de la etapa 5 (las tablas son de la 0123 y la 0130:
    mientras la migración corre, no están)."""
    for tabla in ("vip_cliente_perfil", "vip_cliente_oportunidad"):
        try:
            async with db.begin_nested():
                await db.execute(text(f"DELETE FROM {tabla} WHERE mes = ANY(:meses)"), params)
        except SQLAlchemyError as exc:
            logger.warning("vip_resumenes: no se pudo borrar lo viejo de %s (%s)", tabla, type(exc).__name__)


_HAY_PERFILES = {"vista": False}


async def perfiles_guardados(db: AsyncSession) -> dict[str, str]:
    """Los meses con el perfil de cada cliente (etapa 3) → su huella. Vacío si la tabla todavía no está (la 0123
    corriendo con el servidor ya atendiendo): en un punto de guardado solo hasta verla una vez."""
    sql = text("SELECT mes, huella FROM vip_cliente_perfil")
    if _HAY_PERFILES["vista"]:
        filas = (await db.execute(sql)).all()
    else:
        try:
            async with db.begin_nested():
                filas = (await db.execute(sql)).all()
        except SQLAlchemyError:
            return {}
        _HAY_PERFILES["vista"] = True
    return {m.strftime("%Y-%m"): h for m, h in filas}


async def despues_de_una_carga(motivo: str) -> None:
    """La tarea de fondo de /terminar: agenda la revisión y vuelve. Tiene que ser async (en un hilo no hay loop
    para agendar). Guarda la referencia de la tarea, así no se la lleva el recolector."""
    if not getattr(_settings(), "VIP_RESUMENES_AUTO", True):
        return
    tarea = asyncio.get_running_loop().create_task(_revisar_sin_romper(motivo))
    _tareas.add(tarea)
    tarea.add_done_callback(_tareas.discard)


async def _revisar_sin_romper(motivo: str, **kw) -> None:
    try:
        resultado = await revisar(motivo, **kw)
    except Exception as exc:  # noqa: BLE001  (armar los resúmenes nunca rompe nada de la API)
        logger.error("vip_resumenes: la revisión (%s) no terminó: %s", motivo, exc)
        return
    # El trabajo armó perfiles nuevos: el riesgo de las acciones medidas (etapa 4) se completa con el del mes nuevo.
    if resultado == "lista":
        await medir_acciones(motivo)


async def medir_acciones(motivo: str) -> None:
    """Mide las acciones de Clientes VIP (etapa 4) que quedaron listas o cuyos datos cambiaron (una consulta agregada
    por acción, en su propia sesión). Nunca rompe la revisión. Con VIP_ACCIONES_AUTO apagado, no hace nada."""
    try:
        from app.services import clientes_vip_acciones  # noqa: PLC0415

        if clientes_vip_acciones.automatico():
            await clientes_vip_acciones.medir_pendientes(motivo, fabrica=_sesion)
    except Exception as exc:  # noqa: BLE001
        logger.warning("vip_resumenes: no se pudieron medir las acciones (%s): %s", motivo, type(exc).__name__)


async def revisar_etapa6(motivo: str) -> None:
    """La revisión de la etapa 6 (app/services/vip_etapa6/servicio.py). Nunca rompe el ciclo."""
    try:
        from app.services.vip_etapa6 import servicio as etapa6  # noqa: PLC0415

        await etapa6.revisar(motivo)
        from app.services import clientes_vip_salesforce  # noqa: PLC0415

        await clientes_vip_salesforce.revisar_diaria(motivo)
    except Exception as exc:  # noqa: BLE001
        logger.warning("vip_resumenes: la revisión de la etapa 6 no terminó (%s)", type(exc).__name__)


async def lista_al_dia(motivo: str) -> bool:
    """Rehace la lista de clientes (vip_clientes: el tablero y la lista) si no tiene a los mismos clientes que lo
    cargado (vip_cliente_mes). Pasa al publicar un cambio de la regla de quiénes entran (28/12/2026: los que compraron
    solo antes de la ventana) y con una carga que se cortó a la mitad. El perfil y el cubo se rearman solos con la
    versión; sin esto, el tablero y la lista seguían con el total viejo hasta la próxima carga (o un pedido a mano) y
    «Sobre N de M» no hablaba del mismo total. No toca nada si la lista ya está al día, si alguien está subiendo un
    archivo (la rehace su /terminar) o si la API está alta de memoria (se prueba en la revisión siguiente). Devuelve
    si la rehízo. Nunca rompe el ciclo."""
    try:
        from app.services import clientes_vip as vip  # noqa: PLC0415
        from app.services import espacio  # noqa: PLC0415

        async with _sesion() as db:
            distintos, subiendo = (await db.execute(text(SQL_LISTA_AL_DIA), {"horas": HORAS_SUBIENDO})).one()
            if not distintos or subiendo:
                return False
            mb = memoria.memoria_mb()
            if mb is not None and mb > _api_alta_mb():
                logger.warning("vip_resumenes: la lista de clientes no está al día (%d de diferencia) y la API está "
                               "en %.0f MB: se rehace en la próxima revisión", distintos, mb)
                return False
            clientes = await vip.recalcular(db)
            xid = await espacio.transaccion_actual(db)
            await db.commit()
        logger.info("vip_resumenes: la lista de clientes no estaba al día (%d de diferencia, %s): se rehízo con %d",
                    distintos, motivo, clientes)
        # Se rehízo entera: el lugar de las filas viejas se devuelve acá, antes de la revisión (así no se pisan).
        await espacio.compactar_en_segundo_plano(["vip_clientes"], xid)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("vip_resumenes: no se pudo poner al día la lista de clientes (%s): %s", motivo,
                       type(exc).__name__)
        return False


async def marcar_cortadas(antes_de: datetime | None = None) -> int:
    """Al arrancar: lo que quedó «corriendo» o «pendiente» de antes de este arranque es de un proceso que ya no
    existe. «corriendo» cuenta un corte (la relanza la revisión una vez); «pendiente» solo se vuelve a pedir."""
    async with _sesion() as db:
        r = await db.execute(text(
            "UPDATE vip_resumen_corridas SET estado = 'cortada', termino_at = now(), "
            "cortes = cortes + CASE WHEN estado = 'corriendo' THEN 1 ELSE 0 END, "
            "error = CASE WHEN estado = 'corriendo' THEN 'se cortó: el servidor se reinició' ELSE error END "
            "WHERE estado IN ('corriendo', 'pendiente') AND pedida_at < :antes"), {"antes": antes_de or _ARRANQUE})
        await db.commit()
        return r.rowcount or 0


async def rearmar(db: AsyncSession, usuario_id: int | None) -> VipResumenCorrida | None:
    """«Rearmar los bloques»: arma todos los meses otra vez. None si ya hay una corrida pendiente o corriendo."""
    ultima = await _ultima(db)
    if ultima is not None and ultima.estado in ("pendiente", "corriendo"):
        if _estado["corriendo"]:
            return None
        # Nadie la está corriendo (quedó colgada): se da por cortada y se arranca otra.
        ultima.estado, ultima.termino_at = "cortada", _ahora()
        ultima.error = ultima.error or "quedó sin terminar: se volvió a pedir"
    c = await _nueva(db, "rearmar a mano", None, [], 1, 0, usuario_id)
    tarea = asyncio.get_running_loop().create_task(_revisar_sin_romper("rearmar a mano", forzar=True,
                                                                       corrida_id=c.id))
    _tareas.add(tarea)
    tarea.add_done_callback(_tareas.discard)
    return c


async def run_resumenes_vip_loop() -> None:
    """Arranca con la API (después de migrar). A los 3 minutos, marca lo que cortó el reinicio y revisa; después,
    cada hora. Antes de cada revisión, la lista de clientes se pone al día si hace falta (`lista_al_dia`)."""
    try:
        n = await marcar_cortadas()
        if n:
            logger.info("vip_resumenes: %d corridas quedaron cortadas por el reinicio", n)
    except Exception as exc:  # noqa: BLE001
        logger.error("vip_resumenes: no se pudieron marcar las cortadas: %s", exc)
    await asyncio.sleep(ESPERA_ARRANQUE_S)
    motivo = "arranque"
    while True:
        # Primero la lista de clientes (segundos) y después el perfil (el trabajo aparte): las dos mitades de la
        # pantalla quedan con el mismo total en la misma vuelta.
        await lista_al_dia(motivo)
        await _revisar_sin_romper(motivo)
        # Y las acciones (etapa 4), para ponerse al día después de un reinicio o de un mes que terminó.
        await medir_acciones(motivo)
        # Y lo de la etapa 6 (quiénes serían VIP hoy, Loyalty) que quedó desactualizado, y la lectura diaria de
        # Salesforce (solo con VIP_SFMC_AUTO).
        await revisar_etapa6(motivo)
        motivo = "revisión"
        await asyncio.sleep(CADA_S)


# ---------------------------------------------------------------------------
# El estado, para la pantalla
# ---------------------------------------------------------------------------

def _iso(x):
    return x.isoformat() if x is not None else None


def fila_corrida(c: VipResumenCorrida | None) -> dict | None:
    if c is None:
        return None
    return {"id": c.id, "estado": c.estado, "motivo": c.motivo, "intento": c.intento, "pedida": _iso(c.pedida_at),
            "empezo": _iso(c.empezo_at), "termino": _iso(c.termino_at),
            "segundos": round(c.segundos) if c.segundos is not None else None,
            "pico_mb": round(c.pico_mb) if c.pico_mb is not None else None, "error": c.error}


async def estado(db: AsyncSession) -> dict:
    """Qué meses están listos, cuáles se están armando y cómo terminó la última corrida. No tiene datos."""
    plan = await leer_plan(db)
    guardadas = {_abs(m): h for m, h in (await db.execute(text(
        "SELECT mes, huella FROM vip_resumen WHERE bloque = 'informe'"))).all()}
    huellas = plan.get("huellas", {})
    listos = [m for m in plan.get("meses", []) if guardadas.get(m) == huellas.get(m)]
    desactualizados = [m for m in plan.get("meses", []) if m in guardadas and guardadas[m] != huellas.get(m)]
    pendientes = [m for m in plan.get("meses", []) if m not in guardadas]
    ultima = await _ultima(db)
    if ultima is not None and ultima.estado == "corriendo":
        est = "armandose"
    elif ultima is not None and ultima.estado == "pendiente":
        otro = aparte.ocupado()
        est = "esperando_turno" if otro and otro != NOMBRE else "armandose" if otro == NOMBRE else "pendiente"
    elif ultima is not None and ultima.estado == "fallo" and (desactualizados or pendientes):
        est = "fallo"
    elif ultima is not None and ultima.estado == "cortada" and (ultima.error or "").startswith(API_ALTA) \
            and (desactualizados or pendientes):
        # Quedó para después porque la API estaba alta: no es «unos minutos», es cuando baje la memoria.
        est = "esperando_memoria"
    elif desactualizados or pendientes:
        est = "pendiente"
    else:
        est = "al_dia"
    faltan = sorted(set(desactualizados) | set(pendientes))
    aviso = None
    if est in ("armandose", "esperando_turno", "pendiente") and faltan:
        aviso = (f"{nombre_mes(date(faltan[-1] // 12, faltan[-1] % 12 + 1, 1)).capitalize()} se está armando: "
                 "unos minutos." if len(faltan) == 1 else f"Se están armando {len(faltan)} meses: unos minutos.")
    elif est == "esperando_memoria":
        aviso = ("Los productos y las subcategorías esperan a que baje la memoria del servidor: se vuelve a probar en "
                 "la revisión de cada hora.")
    elif est == "fallo":
        aviso = ("No se pudieron armar los productos y las subcategorías. Ya quedó anotado: se vuelven a armar con la "
                 "próxima carga o con «Rearmar los bloques», que puede apretar quien carga los archivos.")
    # Los meses con el perfil de cada cliente al día (el filtro general de la etapa 3 los necesita).
    perfiles = await perfiles_guardados(db)
    con_perfil = [pl.mes_txt(m) for m in plan.get("meses", []) if perfiles.get(pl.mes_txt(m)) == huellas.get(m)]
    return {"estado": est, "version": reglas.VERSION, "con_perfil": con_perfil,
            "listos": [pl.mes_txt(m) for m in listos], "desactualizados": [pl.mes_txt(m) for m in desactualizados],
            "pendientes": [pl.mes_txt(m) for m in pendientes],
            "sin_detalle": [pl.mes_txt(m) for m in plan.get("sin_detalle", [])],
            "corrida": fila_corrida(ultima), "aviso": aviso,
            "meses_con_informe": reglas.MESES_CON_INFORME}
