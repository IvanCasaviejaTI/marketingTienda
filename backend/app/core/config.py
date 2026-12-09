import os

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # App
    # Producción por defecto: si un despliegue nuevo olvida setear esta env var,
    # que falle "cerrado" (docs/openapi deshabilitados) en vez de exponerlos.
    APP_ENV: str = "production"
    APP_SECRET_KEY: str  # Required — used for the scraper sync endpoint (X-Sync-Key header)
    JWT_SECRET_KEY: str = ""  # JWT signing key — defaults to APP_SECRET_KEY if not set
    APP_ALLOWED_ORIGINS: str = "http://localhost:3000"
    FRONTEND_URL: str = "https://marketing-tienda.vercel.app"
    API_V1_PREFIX: str = "/api/v1"

    # Auto-sync de métricas (0 = desactivado)
    SYNC_INTERVAL_HOURS: int = 6

    # Chequeo diario de listas de monitoreo de precios (0 = desactivado).
    # Corre una vez por día a la hora WATCHLIST_CHECK_HORA de Uruguay (Ivan,
    # 07/12/2026: «pensé que se controlaban una vez al día, de mañana»).
    WATCHLIST_CHECK_INTERVAL_HOURS: int = 24
    WATCHLIST_CHECK_HORA: int = 7

    # Las campañas de la competencia (07/12/2026, app/services/campanas_competencia.py):
    # el scrapeo de las 22 cadenas corre acá, de lunes a viernes a las 7:30 de
    # Uruguay, en un proceso aparte. Guarda en el Storage con la clave de los
    # precios (PRECIOS_S3_*, que se leen del entorno); sin ella, en una carpeta
    # temporal y «sin historial». En el entorno de pruebas no corre sola.
    CAMPANAS_COMPETENCIA_AUTO: bool = True

    # Los precios de la competencia de la semana (08/12/2026, app/services/precios_semana.py):
    # el scrapeo total de los lunes a las 0 (medianoche) de Uruguay corre acá, en un proceso
    # aparte, con los mismos scripts que la nube. Sube los Excel por cadena y
    # guarda lo demás en el Storage con la clave de los precios (PRECIOS_S3_*).
    # En el entorno de pruebas no corre sola. La hora (de Uruguay) y el tope de la
    # corrida entera, en minutos: con 0,1 CPU, armar los Excel de ~5 millones de
    # filas lleva casi tanto como bajarlas (ver el PR de los precios en la plataforma).
    PRECIOS_SEMANA_AUTO: bool = True
    # A las 0 y con 6 horas de tope (08/12/2026): con 0,1 CPU, a las 4 y con 3 horas
    # podía no llegar al mail de las 7; así termina, como mucho, a las 6.
    PRECIOS_SEMANA_HORA: int = 0
    PRECIOS_SEMANA_TOPE_MIN: int = 360

    # Chequeo de anomalías de campañas de Medios — dashboard/canales/campaigns (0 = desactivado)
    CAMPAIGN_ALERTS_CHECK_INTERVAL_HOURS: int = 24

    # Actualización diaria (8am hora Montevideo) de la cotización del dólar BROU
    COTIZACION_AUTO_UPDATE: bool = True

    # Curaduría diaria del conocimiento de cenefas: funde duplicados y
    # propone resumir o archivar. Nunca cambia lo que ya se decidió.
    CENEFAS_CURADURIA: bool = True

    # Que el servidor no se duerma (21/11/2026, app/services/despierto.py):
    # cada tantos minutos se pide a sí mismo /health por su dirección pública
    # (Render lo duerme a los 15 sin pedidos de afuera; /health además toca la
    # base, y así Supabase no pausa el proyecto). 0 = no. URL_PUBLICA: la
    # dirección, si no es Render (Render la da sola en RENDER_EXTERNAL_URL).
    MANTENER_DESPIERTO_MIN: int = 10
    URL_PUBLICA: str = ""

    # El entorno de pruebas (24/11/2026; cómo se levanta: "La plataforma
    # andando" en docs/equipo-nocturno/README.md): una copia de la plataforma
    # con su propia base, donde el Equipo nocturno entra con cuentas propias.
    # Con esto en true se crean (o se ponen al día) esas cuentas, con las
    # contraseñas de las tres variables de abajo, que nunca van al repo: al
    # arrancar un servidor desplegado, o con scripts/cuentas_de_prueba.py. En
    # producción va en false (el valor por defecto): ahí no existen.
    ENTORNO_DE_PRUEBAS: bool = False
    CLAVE_EQUIPO_NOCTURNO: str = ""
    CLAVE_AGENCIA_DE_PRUEBA: str = ""
    CLAVE_LOCAL_DE_PRUEBA: str = ""

    # Retención de archivos de cenefas (0 = desactivada). El archivo de TODA
    # corrida, verificada o no, se borra a las N horas; el número de la
    # corrida (y si alguien la verificó) queda para siempre. Ivan
    # (26/11/2026), con la base en 397,9 de 400 MB y 203 MB de corridas: «que
    # quede guardado a lo sumo un día y nada más». Nombre nuevo (antes
    # CENEFAS_RETENCION_DIAS) para que no lo pise una variable vieja de Render.
    CENEFAS_RETENCION_HORAS: int = 24

    # Validaciones de RRSS (0 = no se borran). Cada una (las páginas del
    # mailing ya renderizadas, la vista chica de cada placa y los recortes de
    # cada diferencia) dura N horas, terminada o no: lo justo para terminar de
    # revisarla y volver a abrirla si se cerró la pestaña. Después se borra
    # entera. Ivan (26/11/2026), con 73 MB de validaciones en la base: «no
    # tiene sentido que mantengamos historial de validaciones». Ver
    # services/rrss/retencion.py.
    RRSS_RETENCION_HORAS: int = 24

    # Fotos de colocación (las que suben los locales, ver
    # services/colocacion.py). Se borran a los N días de que termina la acción
    # (0 = no se borran nunca). Y un tope de lo que pueden ocupar entre todas:
    # pasado ese, el local no puede subir más y se le dice que avise. La base
    # gratis es de 500 MB para TODA la plataforma; ahí está la cuenta.
    COLOCACION_RETENCION_DIAS: int = 30
    COLOCACION_TOPE_MB: int = 80
    # El freno de espacio (app/services/espacio.py): si la base pasa de esto,
    # no se guarda ninguna imagen nueva (las de las entregas, las fotos de
    # colocación) y se avisa. Supabase gratis tiene 500 MB para TODA la
    # plataforma y no se va a pagar más: el margen es para que lo demás (el
    # calendario, las cenefas, los logins) nunca se quede sin lugar.
    # 0 = sin freno.
    BASE_TOPE_MB: int = 400
    # Lo que pueden ocupar entre todos los ZIP originales de las rondas (0081).
    # Un ZIP pesa mucho más que las imágenes (hasta 40 MB contra 50-250 KB):
    # sin un tope propio, unos pocos ZIP llenarían la base y las imágenes —las
    # que hacen falta para ver y marcar la pieza— dejarían de guardarse. Hasta
    # la revisión del 19/11/2026 era una reserva (que después del ZIP
    # siguieran libres 50 MB debajo de BASE_TOPE_MB), y no las protegía: los
    # ZIP podían llegar a ocupar 350 de los 400 MB y a las imágenes les
    # quedaban esos 50, que se acaban en unos meses. Con el tope, los ZIP
    # nunca pasan de esto y el resto de la base queda para lo demás. Un ZIP
    # se guarda solo si entra acá y además en la base (BASE_TOPE_MB); si no,
    # la entrega se hace igual sin él y la ficha lo dice. No se borra nada
    # para hacerle lugar. 0 = sin tope propio (queda solo el de la base).
    ZIP_TOPE_MB: int = 100
    # Lo que pueden ocupar entre todos los archivos del pedido de las tareas
    # (0089: el Excel, el PDF de referencias). Por lo mismo que los ZIP: que
    # no le quiten lugar a las imágenes de las entregas. Un Excel de 1.000
    # productos pesa unos 140 KB. Si no entra, no se adjunta y se dice qué
    # hacer; no se borra nada. 0 = sin tope propio (queda el de la base).
    ADJUNTOS_TOPE_MB: int = 50

    # Cuánto del calendario ve cada persona ya no es un número de días fijo
    # para las cuentas externas: desde la 0070 cada usuario tiene su alcance
    # (No lo ve / 1 mes / 2 meses / 12 meses / Todo), que elige un admin en el
    # panel. Ver app/core/alcance.py.

    # El tablero de tarjetas (16/11/2026): una tarjeta finalizada pasa sola a
    # "Archivado" a los tantos días si nadie la archivó antes. Pedido de Ivan:
    # "una vez finalizadas, 10 días después pasan solas a Archivado". Se
    # calcula al leer el tablero y además lo deja guardado el loop diario
    # (app/services/entregas.py: archivar_finalizadas).
    ARCHIVAR_TARJETAS_DIAS: int = 10
    # Y a los tantos días en Archivado, se archiva "de verdad": no se muestra
    # ni se carga en el tablero (queda en la base y la encuentra el buscador).
    # Lo que más molesta del Trello de hoy es que anda lentísimo porque carga
    # miles de tarjetas viejas.
    OCULTAR_ARCHIVADAS_DIAS: int = 30

    # El modelo de Anthropic que usan TODOS los agentes: Don Tino, Tinín,
    # Doña Tina, Dogti, la extracción de facturas y la pata de Claude en la
    # Tríada. Estaba hardcodeado y repetido en seis archivos, cada uno con un
    # comentario que decía "mismo modelo que los otros" — que es justo la forma
    # en que seis copias se separan sin que nadie se entere.
    #
    # Al 2026-08-29: claude-sonnet-5 reemplaza a claude-sonnet-4-6 — más nuevo
    # y más barato (US$2/US$10 por millón contra US$3/US$15).
    #
    # OJO al cambiarlo: la familia 5 NO acepta `temperature` ni `top_p`;
    # mandarlos devuelve 400. Si hay que volver atrás en caliente, se puede
    # setear por env var en Render sin desplegar código.
    MODELO_IA: str = "claude-sonnet-5"

    # La IA que revisa las piezas de las entregas antes que el aprobador
    # (app/services/revision_ia.py): ortografía, logo de otro mundo, falta del
    # legal, precio o vigencia distintos al pedido, QR ilegible.
    #
    # IA_REVISION_ACTIVA=false la apaga sin tocar código: no se llama a la IA
    # y la pantalla no muestra nada (ni lo que ya se había revisado).
    IA_REVISION_ACTIVA: bool = True

    # Clara, la cara del Escuadrón Lechuza (/clara, 02/12/2026): se le habla
    # con la voz y contesta en voz alta. Usa MODELO_IA, como Don Tino.
    #
    # CLARA_ACTIVA=false la apaga en Render sin desplegar: la pantalla dice
    # que está descansando y no se llama a la IA.
    CLARA_ACTIVA: bool = True
    # Cuántas veces por día (hora de Uruguay) le puede hablar cada persona.
    # Es el freno si algo se dispara (una charla de al lado que el micrófono
    # toma como pregunta, por ejemplo): con claude-sonnet-5, el peor caso de
    # las respuestas son menos de US$1 por persona por día. Las búsquedas en
    # internet se pagan aparte y tienen su propio tope (abajo). 0 = sin tope.
    CLARA_POR_DIA_Y_PERSONA: int = 150
    # Si Clara puede buscar en internet (la herramienta web_search de la API
    # de Claude, 03/12/2026): como mucho 2 búsquedas por respuesta, a US$10
    # cada mil. false la apaga sin desplegar.
    CLARA_BUSQUEDA_WEB: bool = True
    # Cuántas búsquedas por persona y por día (hora de Uruguay); después
    # contesta sin buscar. Sin este tope, las 150 respuestas con 2 búsquedas
    # cada una eran US$3 por persona por día solo en búsquedas, más los
    # tokens de los resultados (entran como entrada: si cada búsqueda trae
    # unos 10.000, otros US$0,02 por búsqueda con claude-sonnet-5). 20 son
    # US$0,20 más esos tokens: menos de US$1. 0 = sin tope.
    CLARA_BUSQUEDAS_POR_DIA: int = 20

    # La voz y el oído de Clara en el servidor (Azure Speech, 03/12/2026):
    # la voz neuronal (es-UY-ValentinaNeural por defecto) y, donde el
    # navegador no transcribe (Firefox), el audio pasado a texto. La clave la
    # carga Ivan en Render; sin ella, POST /clara/voz y /clara/escuchar
    # contestan 503 y la página sigue con la voz y el oído del navegador.
    # Ver app/services/clara_voz.py.
    AZURE_SPEECH_KEY: str = ""
    AZURE_SPEECH_REGION: str = "eastus"
    CLARA_VOZ: str = "es-UY-ValentinaNeural"
    # Topes por persona y por día (hora de Uruguay); 0 = sin tope. 20.000
    # caracteres son unas 200 respuestas (US$0,30 con la voz neuronal) y
    # 20 minutos de audio, unas 200 preguntas dichas (US$0,33).
    CLARA_VOZ_CARACTERES_POR_DIA: int = 20_000
    CLARA_OIDO_SEGUNDOS_POR_DIA: int = 1_200
    # Un modelo propio y no MODELO_IA: acá todo depende de LEER la imagen
    # (letra chica de legales, una tilde, un precio), y la guía de Anthropic
    # recomienda Opus 5.5 para visión: lee imágenes con más precisión que
    # Sonnet 5 en cualquier nivel de esfuerzo. Cuesta el doble por token
    # (US$4/US$20 por millón contra US$2/US$10), unos centavos por versión:
    # ver el docstring del servicio. Si hay que bajar el costo, se cambia por
    # env var sin desplegar (claude-sonnet-5 acepta el mismo pedido).
    MODELO_IA_REVISION: str = "claude-opus-5-5"
    # Cuántas versiones se le mandan a la IA por día (hora de Uruguay), entre
    # todos. Pasado el tope, las nuevas no se revisan (y no se muestra nada):
    # es el freno si algo se dispara. Con el uso esperado (unas 4 versiones
    # por día hábil) no se llega nunca.
    IA_REVISION_POR_DIA: int = 200

    # Demo mode — cuando True, sync_metrics retorna inmediatamente sin llamar APIs externas
    DEMO_MODE: bool = False

    # ¿Este proceso corre las tareas de mantenimiento al arrancar (migraciones,
    # recuperación de jobs huérfanos, purga de archivos) y los loops periódicos?
    #
    # None = automático: SOLO si es el servidor desplegado (ver es_servidor_desplegado).
    # True/False = forzar, para el caso raro que lo necesite. En Azure se
    # declara en true a propósito (infra/azure/main.bicep), además de la
    # detección automática.
    #
    # El problema que resuelve: backend/.env de una PC de trabajo apunta a la
    # MISMA base de producción (ONBOARDING/PENDIENTES lo indican así), y varias
    # de esas tareas son destructivas — recuperar_jobs_huerfanos marca error y
    # VACÍA staged_data/staged_source_pptx/staged_excel_bytes de todo job
    # pending/running anterior al arranque, así que levantar el backend en una
    # laptop mataba la corrida que alguien tuviera en curso, sin deshacer. La
    # purga borra archivos apenas arranca, y alembic aplicaría a producción una
    # migración que todavía no está desplegada. Nada de eso es del servidor,
    # así que no lo hace nadie que no sea el servidor.
    MANTENIMIENTO_AL_ARRANCAR: bool | None = None

    # Un pedido que deja al proceso con esta cantidad de MB de más (o más):
    # se devuelve la memoria aparte, sin demorar la respuesta, y queda una
    # línea «memoria: ...» en el registro con la ruta. 0 = apagado. Ver
    # app/core/memoria.py (09/12/2026: Render da 512 MB y se iba acumulando).
    MEMORIA_UMBRAL_MB: int = 20

    # Database
    DATABASE_URL: str

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Encryption
    ENCRYPTION_KEY: str

    # JWT
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Claude
    ANTHROPIC_API_KEY: str = ""

    # OpenAI (debate feature)
    OPENAI_API_KEY: str = ""

    # Groq / Llama (debate feature)
    GROQ_API_KEY: str = ""

    # Meta Ads
    META_APP_ID: str = ""
    META_APP_SECRET: str = ""
    META_REDIRECT_URI: str = ""

    # Google Ads
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""
    GOOGLE_DEVELOPER_TOKEN: str = ""

    # TikTok Ads
    TIKTOK_APP_ID: str = ""
    TIKTOK_APP_SECRET: str = ""
    TIKTOK_REDIRECT_URI: str = ""

    # DV360
    DV360_CLIENT_ID: str = ""
    DV360_CLIENT_SECRET: str = ""
    DV360_REDIRECT_URI: str = ""

    # Salesforce Marketing Cloud
    SFMC_CLIENT_ID: str = ""
    SFMC_CLIENT_SECRET: str = ""
    SFMC_SUBDOMAIN: str = ""
    SFMC_ACCOUNT_ID: str = ""

    # Mails (hoy: recuperar la contraseña). Ver app/services/email_service.py
    # y docs/AZURE.md, "Mails". EMAIL_PROVIDER: "resend", "smtp", "sendgrid" o vacío
    # (Resend si hay clave; si no SMTP si hay SMTP_HOST; si no SendGrid).
    EMAIL_PROVIDER: str = ""
    # Cuántos proxies propios agregan su eslabón al final de X-Forwarded-For
    # (ver app/core/rate_limit.py::ip_de_la_cadena). 0 = el primero, como antes.
    PROXY_SALTOS_DE_CONFIANZA: int = 0
    # Resend (API web, la que usa Tuki): la recomendada en Render gratis, que
    # no deja salir SMTP. Remitente de un dominio verificado en Resend.
    RESEND_API_KEY: str = ""
    # SMTP: Zoho Mail (smtppro.zoho.com, 465 con "ssl"), Azure Communication
    # Services Email o Microsoft 365.
    # SMTP_SEGURIDAD: "starttls" (puerto 587), "ssl" (465) o "ninguna".
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_SEGURIDAD: str = "starttls"
    # SendGrid — Single Sender Verification en sendgrid.com, sin necesitar
    # dominio propio (ver EMAIL_FROM)
    SENDGRID_API_KEY: str = ""
    EMAIL_FROM: str = "Core Tienda <onboarding@example.com>"

    @field_validator("ENCRYPTION_KEY", mode="after")
    @classmethod
    def validate_encryption_key(cls, v: str) -> str:
        try:
            from cryptography.fernet import Fernet
            Fernet(v.encode())
        except Exception:
            raise ValueError(
                "ENCRYPTION_KEY inválida. Generá una con: "
                "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            )
        return v

    @property
    def es_servidor_desplegado(self) -> bool:
        """¿Somos el servidor desplegado, o una copia corriendo en una PC?

        Dos señales, una por plataforma, y las dos las pone la plataforma sola
        (no hay que configurar nada para que esto funcione):

        - RENDER_GIT_COMMIT la inyecta Render en cada deploy. Es la misma que
          /health usa para reportar el commit desplegado, verificada contra
          los dos entornos: producción devuelve el hash, local devuelve "dev".
        - CONTAINER_APP_NAME la inyecta Azure Container Apps en todo contenedor
          que corre ahí (ver docs/AZURE.md).

        En una PC no existe ninguna de las dos. GIT_COMMIT (ver
        commit_desplegado) NO cuenta como señal a propósito: es un nombre
        genérico que cualquier herramienta puede dejar definido en una máquina
        de trabajo, y esta propiedad es el freno que evita que esa máquina
        toque la base de producción.
        """
        return bool(
            os.environ.get("RENDER_GIT_COMMIT")
            or os.environ.get("CONTAINER_APP_NAME")
        )

    @property
    def corre_mantenimiento(self) -> bool:
        """Si este proceso puede tocar/borrar datos de producción al arrancar."""
        if self.MANTENIMIENTO_AL_ARRANCAR is not None:
            return self.MANTENIMIENTO_AL_ARRANCAR
        return self.es_servidor_desplegado

    @property
    def allowed_origins(self) -> List[str]:
        origins = [o.strip() for o in self.APP_ALLOWED_ORIGINS.split(",") if o.strip()]
        if self.FRONTEND_URL and self.FRONTEND_URL not in origins:
            origins.append(self.FRONTEND_URL)
        return origins


def commit_desplegado() -> str:
    """El commit que está corriendo, recortado a 7 caracteres ("dev" en una PC).

    Render lo expone solo en RENDER_GIT_COMMIT. Azure Container Apps no tiene
    un equivalente, así que ahí lo pasa el deploy en GIT_COMMIT
    (.github/workflows/deploy-azure.yml). Gana RENDER_GIT_COMMIT para que en
    Render nada cambie.
    """
    return (
        os.environ.get("RENDER_GIT_COMMIT")
        or os.environ.get("GIT_COMMIT")
        or "dev"
    )[:7]


settings = Settings()
