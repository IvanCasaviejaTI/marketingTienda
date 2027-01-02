import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
import structlog
from app.core.config import commit_desplegado, settings
from app.core.database import engine, Base
from app.core.logging_config import configure_logging
from app.core.rate_limit import limite_general, limiter
from app.core.tenant_migration import migrate_roles
from app.models import User, PlatformConnection, CampaignMetric, AuditLog, AIAnalysis, CenefaTemplate, CenefaTemplateV2, CenefaJob, CenefaConocimiento, PlanillaPedido, LocalAsignacion, Watchlist, WatchlistItem, WatchlistPrecioHistorial, Notificacion, CotizacionDolar, AIUsageLog, PackagingSolicitud  # noqa: F401
from app.models.role import Role  # noqa: F401 — registers with Base.metadata
from app.api import router

configure_logging()
logger = logging.getLogger(__name__)

# Un solo contexto TLS para todos los pedidos de requests (las búsquedas en
# vivo abren cientos de conexiones y cada una armaba el suyo: ver
# app/core/contexto_tls.py).
from app.core import contexto_tls  # noqa: E402

contexto_tls.instalar()
# Armados al arrancar y no en el primer pedido (leen los certificados).
contexto_tls.para_requests()
contexto_tls.para_httpx()

# Cómo terminaron las migraciones de este arranque. /health lo informa: si
# fallaron, el código nuevo corre contra una base vieja y casi todo da 500
# aunque la base conteste (así se vio el 15/11/2026 con la base pausada).
# Con 503 Render no da por bueno el deploy (sigue el anterior) y el monitor
# de .github/workflows/monitor.yml avisa.
migraciones: dict[str, str] = {"estado": "sin-correr"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Marca de este arranque: todo job pending/running creado ANTES es de un
    # proceso que ya no existe (ver recuperar_jobs_huerfanos).
    from datetime import datetime, timezone
    arranque = datetime.now(timezone.utc)

    # Nada de lo que sigue —migraciones, recuperación de huérfanos, purga y los
    # loops periódicos— lo hace un proceso que no sea el servidor desplegado.
    # backend/.env de una PC apunta a la MISMA base de producción, así que sin
    # esto levantar el backend para probar algo marcaba como error (y le
    # VACIABA el Excel y el PPTX subidos) a la corrida que alguien tuviera en
    # curso en la oficina. Ver settings.corre_mantenimiento.
    mantenimiento = settings.corre_mantenimiento
    if not mantenimiento:
        logger.warning(
            "mantenimiento de arranque SALTEADO — este proceso no es el servidor "
            "desplegado (falta RENDER_GIT_COMMIT o CONTAINER_APP_NAME). NO corren: migraciones, "
            "recuperacion de jobs huerfanos, purga de archivos ni los loops "
            "periodicos. Si trabajas con una base LOCAL y las necesitas, corre "
            "alembic a mano o pone MANTENIMIENTO_AL_ARRANCAR=true."
        )

    if settings.APP_ENV == "development":
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    # Migraciones en background — no bloquear el lifespan.
    # Render mata la instancia si /health no responde en 5s, y scripts/migrate.py
    # tarda 3-5s abriendo conexiones síncronas a Supabase antes de que uvicorn arranque.
    # Solución: uvicorn arranca solo, migraciones corren acá en background.
    def _run_alembic():
        """Ejecuta scripts/migrate.py en thread pool (es código síncrono)."""
        import os
        raw_url = os.environ.get("DATABASE_URL", "")
        if not raw_url:
            return
        from alembic import command
        from alembic.config import Config
        cfg = Config("alembic.ini")
        # Que migrations/env.py no reconfigure el logging: este proceso ya
        # tiene el suyo, y pisarlo dejaba mudo el "Alembic migration failed".
        cfg.attributes["configure_logger"] = False
        # Con dos cabezas (dos ramas publicadas el mismo día) sube las dos en vez de dejar el servidor en 503.
        from app.core.migraciones import subir
        subir(cfg, command.upgrade)
        logger.info("Alembic migrations completed")

    async def _run_migrations():
        loop = asyncio.get_event_loop()
        migraciones["estado"] = "corriendo"
        try:
            await loop.run_in_executor(None, _run_alembic)
            migraciones["estado"] = "ok"
        except Exception as e:
            migraciones["estado"] = "error"
            logger.error("Alembic migration failed: %s", e)
        try:
            async with engine.begin() as conn:
                await migrate_roles(conn)
        except Exception as e:
            logger.error("In-app migrations failed: %s", e)
        # Solo en el entorno de pruebas (ENTORNO_DE_PRUEBAS=true): las cuentas
        # del Equipo nocturno. Acá, con la base migrada y los roles creados.
        from app.services.cuentas_de_prueba import al_arrancar as cuentas_de_prueba
        await cuentas_de_prueba()
        # Jobs que quedaron corriendo en el proceso anterior: sin esto, un
        # redeploy a mitad de render dejaba el job en "running" para siempre
        # y el frontend polleando en silencio (caso real: uno desde el 14/08).
        try:
            from app.services.cenefas.jobs import recuperar_jobs_huerfanos
            await recuperar_jobs_huerfanos(arranque)
        except Exception as e:
            logger.error("recuperacion de jobs huerfanos fallo: %s", e)
        # El cronograma de proyectos (0126): cada etapa enganchada se pone al
        # día con sus tarjetas de la pizarra (los estados de la precarga, 0128,
        # y lo que se haya perdido si el enganche falló). Nunca traba el arranque.
        from app.services.escuadron_proyectos import al_arrancar as cronograma_al_dia
        await cronograma_al_dia()

        # La purga arranca RECIEN ACA, con la base ya migrada, y no en el cuerpo
        # del lifespan como el resto de los loops. Es el unico que hace una
        # pasada apenas arranca (los demas esperan minutos u horas antes de
        # tocar la base), asi que en un servidor nuevo corria antes que las
        # migraciones y fallaba con 'relation "cenefa_jobs" does not exist'.
        # Visto el 10/09/2026 al levantar la plataforma desde cero en Docker:
        # inofensivo, pero es lo primero que ve IT en el log del primer deploy.
        if settings.CENEFAS_RETENCION_HORAS > 0:
            from app.services.cenefas.jobs import run_purga_cenefas_loop
            tareas_post_migracion.append(asyncio.create_task(run_purga_cenefas_loop()))
            logger.info("purga_cenefas: loop iniciado (cada hora, retencion %dh)",
                        settings.CENEFAS_RETENCION_HORAS)

        # La de las validaciones de RRSS, por lo mismo y en su propio loop (así
        # apagar una no apaga la otra): cada validación dura
        # RRSS_RETENCION_HORAS horas y después se borra entera. La primera
        # pasada se lleva todo el historial viejo. Ivan (26/11/2026): «no tiene
        # sentido que mantengamos historial de validaciones». Ver
        # services/rrss/retencion.py.
        if settings.RRSS_RETENCION_HORAS > 0:
            from app.services.rrss.retencion import run_purga_rrss_loop
            tareas_post_migracion.append(asyncio.create_task(run_purga_rrss_loop()))
            logger.info("purga_rrss: loop iniciado (cada hora, retencion %dh)",
                        settings.RRSS_RETENCION_HORAS)

        # Los avisos del calendario, por lo mismo: revisan apenas arrancan, y en
        # una base nueva la tabla calendario_avisos todavia no existe. Visto en
        # CI el 23/09/2026 -- el backend levantaba bien igual, pero dejaba un
        # error en el log del primer arranque.
        from app.services.calendario_avisos import run_calendario_avisos_loop
        tareas_post_migracion.append(asyncio.create_task(run_calendario_avisos_loop()))
        logger.info("calendario_avisos: loop iniciado (cada 6 horas, solo avisos configurados)")

        # Los avisos de la campanita, también por mail (0079): al minuto. Acá
        # y no antes porque usa columnas que agrega esa migración.
        from app.services.avisos_por_mail import run_avisos_por_mail_loop
        tareas_post_migracion.append(asyncio.create_task(run_avisos_por_mail_loop()))
        logger.info("avisos_por_mail: loop iniciado (cada minuto)")

        # La purga de las fotos de colocación, por lo mismo que la de cenefas:
        # hace una pasada apenas arranca y en una base nueva su tabla todavía
        # no existe. Borra las fotos de las acciones que terminaron hace más
        # de COLOCACION_RETENCION_DIAS días (ver services/colocacion.py).
        if settings.COLOCACION_RETENCION_DIAS > 0:
            from app.services.colocacion import run_purga_colocacion_loop
            tareas_post_migracion.append(asyncio.create_task(run_purga_colocacion_loop()))
            logger.info("purga_colocacion: loop iniciado (diario, retencion %dd)",
                        settings.COLOCACION_RETENCION_DIAS)
        # La pasada diaria del tablero: archiva las tarjetas finalizadas. Las
        # imágenes de las entregas NO se borran (Ivan, 19/11/2026: son el
        # histórico; ver app/services/entregas.py). Acá y no antes, por lo
        # mismo que la purga de cenefas: hace una pasada apenas arranca.
        from app.services.entregas import run_pasada_diaria_entregas
        tareas_post_migracion.append(asyncio.create_task(run_pasada_diaria_entregas()))
        logger.info("tablero: pasada diaria iniciada (archivar finalizadas; las imágenes no se borran)")
        # Valentina como soporte (0098): vuelve a probar las cadenas que no
        # contestaron y, cuando andan, avisa en la campanita. La primera vuelta
        # a los 2 minutos de arrancar: después de publicar un arreglo, se nota
        # enseguida. Solo prueba las que están caídas (si no hay, no hace nada).
        from app.services.soporte_cadenas import run_revision_de_cadenas_loop
        tareas_post_migracion.append(asyncio.create_task(run_revision_de_cadenas_loop()))
        logger.info("soporte_cadenas: loop iniciado (las cadenas caídas, cada %d min)", 15)
        # Clientes VIP, etapa 2 (0122): los productos y las subcategorías del
        # informe. Acá, con la base migrada (la tabla la crea la 0122). La primera
        # revisión, a los 3 minutos: arma los meses que ya están cargados, sin
        # volver a cargar archivos; después, cada hora. Corre también en el
        # entorno de pruebas, porque ahí se prueba.
        if settings.VIP_RESUMENES_AUTO:
            from app.services.vip_resumenes.servicio import run_resumenes_vip_loop
            tareas_post_migracion.append(asyncio.create_task(run_resumenes_vip_loop()))
            logger.info("vip_resumenes: loop iniciado (a los 3 minutos y cada hora)")
        # La historia al Drive del Escuadrón (etapa 2a, 31/12/2026): cada noche a las 3:30 lleva lo que pasó la
        # ventana de cada tabla (avisos de precio, historial de precios, uso de IA, auditoría, corridas de la salud).
        # Al arrancar no mueve nada (espera a la noche): la primera mudanza grande es scripts/historia_al_drive.py.
        # Sin Drive o con HISTORIA_EN_DRIVE=0, no hace nada. Ver app/services/historia.py.
        from app.services.historia import run_historia_loop
        tareas_post_migracion.append(asyncio.create_task(run_historia_loop()))
        logger.info("historia: loop iniciado (cada noche a las 3:30 de Montevideo)")
        # Lo aprobado al Drive (0143, 01/01/2027): cada archivo aprobado se guarda en «Materiales aprobados/<Acción>
        # <año>» del Drive del Escuadrón apenas se decide (en segundo plano, desde la ruta). Esta vuelta, a los 2
        # minutos y cada 10, reintenta lo que no pasó (el Drive caído, un reinicio en medio). Tabla de la 0143: acá,
        # con la base migrada. Sin Drive no hace nada (lo anotado espera). Ver app/services/aprobados_drive.py.
        from app.services.aprobados_drive import run_aprobados_al_drive_loop
        tareas_post_migracion.append(asyncio.create_task(run_aprobados_al_drive_loop()))
        logger.info("aprobados: vuelta iniciada (reintenta lo aprobado que no pasó al Drive, cada 10 min)")

    # Lo que _run_migrations arranca al terminar, para poder cancelarlo al apagar.
    tareas_post_migracion: list[asyncio.Task] = []
    if mantenimiento:
        asyncio.create_task(_run_migrations())

    # Arrancar auto-sync de métricas si está habilitado
    sync_task = None
    if mantenimiento and settings.SYNC_INTERVAL_HOURS > 0:
        from app.services.auto_sync import run_auto_sync_loop
        sync_task = asyncio.create_task(run_auto_sync_loop())
        logger.info("auto_sync: loop iniciado (cada %dh)", settings.SYNC_INTERVAL_HOURS)

    # Arrancar chequeo diario (de mañana) de listas de monitoreo de precios si está habilitado
    watchlist_task = None
    if mantenimiento and settings.WATCHLIST_CHECK_INTERVAL_HOURS > 0:
        from app.services import avisos_por_mail
        from app.services.watchlist_service import run_watchlist_check_loop
        # Hasta que el loop sepa si quedó un chequeo a medias (el servidor se
        # reinició en el medio), el resumen de precios por mail espera: si no,
        # salía con la mitad y después otro con el resto (14/12/2026).
        avisos_por_mail.chequeo_de_precios(True)
        watchlist_task = asyncio.create_task(run_watchlist_check_loop())
        logger.info("watchlist_check: loop iniciado (todos los días a las %d, hora de Uruguay)", settings.WATCHLIST_CHECK_HORA)

    # Las campañas de la competencia (07/12/2026): el scrapeo de las 22 cadenas,
    # de lunes a viernes a las 7:30 de Uruguay, en un proceso aparte (si se pasa
    # de memoria o de tiempo, se corta ese y no la API). En el entorno de pruebas
    # no: sería pedirle todo dos veces a cada cadena. Ver
    # app/services/campanas_competencia.py.
    campanas_task = None
    if mantenimiento and settings.CAMPANAS_COMPETENCIA_AUTO and not settings.ENTORNO_DE_PRUEBAS:
        from app.services.campanas_competencia import run_campanas_loop
        campanas_task = asyncio.create_task(run_campanas_loop())
        logger.info("campanas_competencia: loop iniciado (lunes a viernes a las 7:30, hora de Uruguay)")

    # Los precios de la competencia de la semana (08/12/2026): el scrapeo total,
    # los lunes a las 0 de Uruguay, en un proceso aparte (si se pasa de memoria o
    # de tiempo, se corta ese y no la API), nunca junto con el de las campañas.
    # En el entorno de pruebas no. Ver app/services/precios_semana.py.
    precios_semana_task = None
    if mantenimiento and settings.PRECIOS_SEMANA_AUTO and not settings.ENTORNO_DE_PRUEBAS:
        from app.services.precios_semana import run_precios_semana_loop
        precios_semana_task = asyncio.create_task(run_precios_semana_loop())
        logger.info("precios_semana: loop iniciado (los lunes a las %d, hora de Uruguay)", settings.PRECIOS_SEMANA_HORA)

    # La base viva de productos de la competencia (31/12/2026): se baja del Drive en un hilo apenas arranca, para
    # que la primera búsqueda de Buscar precios ya la tenga. Nunca hace esperar el arranque. Con BASE_VIVA=0 no hace
    # nada (el interruptor: ver app/services/base_viva.py).
    if mantenimiento:
        from app.services.base_viva_drive import precalentar
        precalentar()

    # Arrancar chequeo de anomalías de campañas de Medios (dashboard/canales/campaigns)
    campaign_alerts_task = None
    if mantenimiento and settings.CAMPAIGN_ALERTS_CHECK_INTERVAL_HOURS > 0:
        from app.services.campaign_alerts_service import run_campaign_alerts_loop
        campaign_alerts_task = asyncio.create_task(run_campaign_alerts_loop())
        logger.info("campaign_alerts_check: loop iniciado (cada %dh)", settings.CAMPAIGN_ALERTS_CHECK_INTERVAL_HOURS)

    # Arrancar actualización diaria (8am Montevideo) de la cotización del dólar BROU
    cotizacion_task = None
    if mantenimiento and settings.COTIZACION_AUTO_UPDATE:
        from app.services.cotizacion_service import run_cotizacion_check_loop
        cotizacion_task = asyncio.create_task(run_cotizacion_check_loop())
        logger.info("cotizacion_service: loop iniciado (diario 8am Montevideo)")

    # Curaduría diaria del conocimiento de cenefas: funde duplicados y propone
    # resumir o archivar. Nunca toca lo que una persona ya decidió.
    curaduria_task = None
    if mantenimiento and settings.CENEFAS_CURADURIA:
        from app.services.cenefas.conocimiento import run_curaduria_loop
        curaduria_task = asyncio.create_task(run_curaduria_loop())
        logger.info("cenefas_curaduria: loop iniciado (diario)")

    # Que Supabase no pause la base y que Render no duerma el servidor de
    # pruebas (21/11/2026; producción, en un plan pago desde el 14/12/2026,
    # no se duerme): cada
    # MANTENER_DESPIERTO_MIN minutos se pide /health a sí mismo por la
    # dirección pública. Ver app/services/despierto.py.
    despierto_task = None
    if mantenimiento and settings.MANTENER_DESPIERTO_MIN > 0:
        from app.services.despierto import direccion_publica, run_despierto_loop
        direccion = direccion_publica(settings.URL_PUBLICA)
        if direccion:
            despierto_task = asyncio.create_task(run_despierto_loop(direccion, settings.MANTENER_DESPIERTO_MIN))
        else:
            logger.warning("despierto: sin RENDER_EXTERNAL_URL ni URL_PUBLICA, el servidor se puede dormir")

    # Las purgas (archivos de cenefas, validaciones de RRSS, fotos de
    # colocación) NO arrancan acá: las lanza _run_migrations cuando la base ya
    # está migrada. Ver el comentario ahí.

    yield

    # Lo de la base viva que no llegó a guardarse en el Drive (se guarda de a tandas cada minuto).
    if mantenimiento:
        from app.services.base_viva_drive import guardar_al_apagar
        await guardar_al_apagar()

    if despierto_task:
        despierto_task.cancel()
        try:
            await despierto_task
        except asyncio.CancelledError:
            pass

    if sync_task:
        sync_task.cancel()
        try:
            await sync_task
        except asyncio.CancelledError:
            pass

    if watchlist_task:
        watchlist_task.cancel()
        try:
            await watchlist_task
        except asyncio.CancelledError:
            pass

    if campanas_task:
        campanas_task.cancel()
        try:
            await campanas_task
        except asyncio.CancelledError:
            pass

    if precios_semana_task:
        precios_semana_task.cancel()
        try:
            await precios_semana_task
        except asyncio.CancelledError:
            pass

    if campaign_alerts_task:
        campaign_alerts_task.cancel()
        try:
            await campaign_alerts_task
        except asyncio.CancelledError:
            pass

    if cotizacion_task:
        cotizacion_task.cancel()
        try:
            await cotizacion_task
        except asyncio.CancelledError:
            pass

    if curaduria_task:
        curaduria_task.cancel()
        try:
            await curaduria_task
        except asyncio.CancelledError:
            pass

    for tarea in tareas_post_migracion:
        tarea.cancel()
        try:
            await tarea
        except asyncio.CancelledError:
            pass


app = FastAPI(
    lifespan=lifespan,
    title="MKTG Platform API",
    version="1.0.0",
    docs_url="/api/docs" if settings.APP_ENV == "development" else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if settings.APP_ENV == "development" else None,
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
# El límite general NO va como middleware: ver limite_general en rate_limit.py.

# Security headers middleware — must be registered BEFORE CORSMiddleware so that
# CORS ends up as the outermost middleware. In Starlette, the last middleware
# registered via add_middleware becomes the outermost one. Using the decorator here
# and then calling add_middleware(CORS) below achieves: CORS → security_headers → app.
# This ensures CORS headers are always injected even for 5xx responses.
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    # API pura (JSON) — no sirve HTML propio, así que no hace falta script-src
    # ni nada por el estilo, pero igual bloqueamos que se embeba en un frame y
    # cualquier fallback a "default-src" laxo en navegadores viejos.
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return response


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    """Liga un request_id a todos los logs que se emitan durante este
    request vía contextvars de structlog — permite filtrar/agrupar por
    request_id en los logs de un incidente en vez de solo tener líneas
    sueltas."""
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    structlog.contextvars.bind_contextvars(request_id=request_id)
    try:
        response = await call_next(request)
    finally:
        structlog.contextvars.clear_contextvars()
    response.headers["X-Request-ID"] = request_id
    return response


@app.middleware("http")
async def error_handling_middleware(request: Request, call_next):
    """Convierte cualquier excepción no manejada en JSONResponse acá adentro
    en vez de vía `@app.exception_handler(Exception)`: Starlette engancha
    ese handler en ServerErrorMiddleware, que queda por FUERA de
    CORSMiddleware — un 500 generado ahí nunca sale con el header
    Access-Control-Allow-Origin (el browser lo reporta como error de CORS en
    vez de 500, ver incidente de /auth/forgot-password). Este middleware
    corre dentro del wrap de CORS (ver comentario en su registro más abajo),
    así que la respuesta de error sigue el camino normal y sale con los
    headers de CORS puestos."""
    try:
        return await call_next(request)
    except Exception as exc:
        logger.error("Unhandled exception on %s %s: %s", request.method, request.url.path, exc, exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )

# Compresión. El calendario de un mundo viaja entero en cada cambio: 458 KB
# medidos el 15/11/2026 que comprimidos son 23 KB. Lo que se manda de a
# partes (text/event-stream: precios, análisis con IA) Starlette lo deja sin
# comprimir solo, así sigue llegando en vivo. Va por dentro de CORS.
app.add_middleware(GZipMiddleware, minimum_size=1024)

# Que la memoria no se acumule hasta tirar el servidor (09/12/2026): si un
# pedido deja al proceso con MEMORIA_UMBRAL_MB de más, se devuelve aparte y
# queda una línea «memoria: ...» en el registro. Por fuera de los demás (mide
# el pedido entero, compresión incluida) y por dentro de CORS. Ver
# app/core/memoria.py.
from app.core import memoria  # noqa: E402

app.add_middleware(memoria.DevolverDespuesDeLosPesados, umbral_mb=settings.MEMORIA_UMBRAL_MB)

# CORS — registered last so it becomes the outermost middleware and injects
# Access-Control-Allow-Origin on ALL responses, including 5xx errors (los
# 5xx no manejados se convierten en JSONResponse en error_handling_middleware
# arriba — a propósito, ver su docstring — para que lleguen acá como una
# respuesta normal en vez de escapar por ServerErrorMiddleware).
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    # La web y la API son orígenes distintos: sin esto el navegador le
    # esconde a la página el nombre del archivo de cada descarga y todas
    # bajaban como «cenefa.pptx» (Ramiro, 29/12/2026, H-201).
    # X-Historia-Aviso: «lo anterior no está disponible ahora» cuando lo viejo
    # está en el Drive y no contestó (la auditoría y el Excel de una lista son
    # listas: el aviso va en el encabezado; ver app/services/historia.py).
    expose_headers=["Content-Disposition", "X-Historia-Aviso"],
)


app.include_router(router, prefix=settings.API_V1_PREFIX, dependencies=[Depends(limite_general)])


@app.get("/health")
async def health():
    from sqlalchemy import text
    from app.core.database import AsyncSessionLocal
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    # El commit desplegado. Render lo expone en RENDER_GIT_COMMIT y en Azure lo
    # pasa el deploy en GIT_COMMIT (ver commit_desplegado en core/config.py);
    # sin ninguna de las dos (local) queda en "dev". Sirve para saber si un
    # arreglo YA esta arriba en vez de deducirlo probando la app: mas de una
    # vez se reporto como bug algo que ya estaba corregido pero todavia no
    # desplegado.
    commit = commit_desplegado()

    if not db_ok:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "db": "error", "migraciones": migraciones["estado"], "commit": commit},
        )
    if migraciones["estado"] == "error":
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "db": "ok", "migraciones": "error", "commit": commit},
        )
    respuesta = {"status": "ok", "db": "ok", "migraciones": migraciones["estado"], "commit": commit}
    # Cuánta memoria usa la API (el servidor de Render tiene 2 GB desde el
    # 14/12/2026; antes, 512 MB) y qué trabajo pesado corre
    # aparte en este momento (app/core/aparte.py): para ver de afuera que,
    # terminado cada trabajo, la API vuelve a lo suyo.
    from app.core import aparte, memoria
    mb = memoria.memoria_mb()
    respuesta["memoria_mb"] = round(mb) if mb is not None else None
    respuesta["trabajo"] = aparte.ocupado()
    if settings.ENTORNO_DE_PRUEBAS:
        # Para no confundir, de un vistazo, el servidor de pruebas con el de verdad.
        respuesta["entorno"] = "pruebas"
    return respuesta
