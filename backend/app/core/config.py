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
    # corrida entera, en minutos: con la 0,1 CPU que tuvo el servidor hasta el
    # 14/12/2026, armar los Excel de ~5 millones de filas llevaba casi tanto como
    # bajarlas (ver el PR de los precios en la plataforma).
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
    # (producción, en un plan pago de Render desde el 14/12/2026, ya no se
    # duerme; el servidor de pruebas sí, a los 15 sin pedidos de afuera;
    # /health además toca la base, y así Supabase no pausa el proyecto).
    # 0 = no. URL_PUBLICA: la dirección, si no es Render (Render la da sola en
    # RENDER_EXTERNAL_URL).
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
    # La cuenta de pruebas del Escuadrón en la copia (0129): la misma que Ivan crea en producción, con los
    # mismos permisos (app/services/salud_plataforma.py), para correr la prueba de la mañana «en seco».
    CLAVE_ESCUADRON_PRUEBAS: str = ""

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
    # Lo que pueden ocupar entre todos los archivos de Packaging (0132, 29/12/2026:
    # el troquel, los legales y las entregas de cada área). No van a la base sino
    # al Storage de Supabase (bucket privado «packaging-archivos»), que en el plan
    # gratis tiene 1 GB para todo lo que guarda la plataforma ahí (los precios de
    # los lunes, las campañas, las capturas de la salud). Un .ai o un .psd de un
    # envase pesan entre 5 y 20 MB (hasta 25 por archivo). Si no entra, no se
    # guarda y se dice qué hacer; no se borra nada. 0 = sin tope propio.
    PACKAGING_ARCHIVOS_TOPE_MB: int = 300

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

    # El modelo de Anthropic que usan TODOS los agentes: Don Tino, Lucía (Cenefas),
    # Valentina (Precios y Finanzas, con la extracción de facturas) y la pata de Claude en la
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

    # La oficina del Escuadrón Lechuza (/escuadron, 14/12/2026; antes Clara en
    # /clara): se toca a un integrante y se le escribe. Usa MODELO_IA, como
    # Don Tino.
    #
    # ESCUADRON_CHAT_ACTIVO=false apaga las conversaciones en Render sin
    # desplegar: la oficina se sigue viendo y no se llama a la IA.
    ESCUADRON_CHAT_ACTIVO: bool = True
    # Quien decide qué se publica (Ivan, 01/12/2026: «solamente lo hace Iván»): el único que ve los
    # botones A PRUEBAS / A PRODUCCIÓN / NO de un pedido de cambio hecho, en la pizarra (0117). Va
    # por id porque hay otros superadmin: las cuentas de los agentes.
    QUIEN_PUBLICA_ID: int = 1
    # Sus palabras clave por mail también deciden (Ivan, 22/12/2026: «NO ENTIENDO POR QUÉ no pueden publicar desde
    # el mail»; app/services/decision_por_correo.py): el servidor mira que el mail sea suyo con las direcciones de
    # acá (separadas por coma), y solo con estas: no con la de su cuenta en la base, que un superadmin puede cambiar
    # (la revisión del 22/12/2026). Vacía, ningún mail decide (503). Las direcciones no van en el repo: se cargan en
    # Render.
    QUIEN_PUBLICA_CORREOS: str = ""
    # La cuenta de pruebas del Escuadrón (existe en producción desde el 22/12/2026, sin Clientes VIP ni
    # Administración; las rutinas entran con ESCUADRON_PRUEBAS_EMAIL y ESCUADRON_PRUEBAS_CLAVE). Lo que hace no es uso
    # de la gente (app/services/escuadron_uso.py): se la reconoce por ser «Cuenta automática» (clave fija, ni admin
    # ni externa) o por este id, si está cargado en Render. 0: solo por la clave fija.
    ESCUADRON_PRUEBAS_ID: int = 0
    # «Salir a preguntar» (POST /escuadron/correo/enviar con `pregunta_de`, 22/12/2026): el dueño de un área le escribe
    # a alguien que la usa, solo a direcciones de estos dominios (separados por coma) y una vez por semana por persona.
    ESCUADRON_PREGUNTA_DOMINIOS: str = "tiendainglesa.com.uy"
    # Cuántos mensajes por día (hora de Uruguay) les puede escribir cada
    # persona, entre los ocho: el freno si algo se dispara. Con
    # claude-sonnet-5, el peor caso son menos de US$1 por persona por día. Las
    # búsquedas en internet se pagan aparte y tienen su propio tope (abajo).
    # 0 = sin tope.
    ESCUADRON_POR_DIA_Y_PERSONA: int = 150
    # Si pueden buscar en internet (la herramienta web_search de la API de
    # Claude): como mucho 2 búsquedas por respuesta, a US$10 cada mil. false
    # la apaga sin desplegar.
    ESCUADRON_BUSQUEDA_WEB: bool = True
    # Cuántas búsquedas por persona y por día (hora de Uruguay); después
    # contestan sin buscar. 20 son US$0,20 más los tokens de los resultados:
    # menos de US$1. 0 = sin tope.
    ESCUADRON_BUSQUEDAS_POR_DIA: int = 20
    # La biblioteca de la oficina (el archivo del Escuadrón, 14/12/2026) lee
    # los PR de la API de GitHub sin clave: el repo es público, y sin clave
    # GitHub deja 60 pedidos por hora por dirección de internet (compartida
    # en Render). Opcional: un token de solo lectura, sin ningún permiso, lo
    # sube a 5.000. Vacío anda igual, más despacio.
    ESCUADRON_GITHUB_TOKEN: str = ""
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
    # app/core/memoria.py (09/12/2026: Render daba 512 MB y se iba acumulando;
    # desde el 14/12/2026, 2 GB).
    MEMORIA_UMBRAL_MB: int = 20
    # Clientes VIP, etapa 2 (21/12/2026): los productos y las subcategorías del
    # informe se arman solos en un proceso aparte después de cada carga y en la
    # revisión de cada hora (app/services/vip_resumenes/servicio.py). Apagado:
    # no se arman solos (queda «Rearmar»). El tope es la memoria del proceso
    # aparte: si la pasa, el vigilante lo corta (la API sigue). Con 250 MB, la
    # API en reposo más el trabajo quedan por debajo de 512 MB.
    VIP_RESUMENES_AUTO: bool = True
    VIP_RESUMENES_TOPE_MB: int = 250
    # Si la API pasa esto, el trabajo espera a que baje (y la pantalla lo
    # dice). Vacío: 600 MB (API_ALTA_MB en servicio.py; se diseña para 1 GB).
    VIP_RESUMENES_API_ALTA_MB: int | None = None
    # Clientes VIP, etapa 4 (22/12/2026): las acciones se miden solas después
    # de cada carga, cuando el trabajo de la etapa 2 arma el perfil y en la
    # revisión de cada hora (app/services/clientes_vip_acciones.py). Apagado:
    # se miden solo al registrarlas o editarlas.
    VIP_ACCIONES_AUTO: bool = True
    # Clientes VIP, etapa 6 (22/12/2026): el tope de memoria del trabajo aparte que calcula quiénes serían VIP hoy y
    # Loyalty (app/jobs/vip_etapa6.py), como el de la etapa 2.
    VIP_ETAPA6_TOPE_MB: int = 250
    # La clave de las cédulas (etapa 6, #16): se guardan SOLO como HMAC-SHA256 con esta clave, que vive en el entorno
    # del servidor (nunca en el repo ni en la base). Vacía: no se guarda ninguna cédula (la API contesta 409). Si
    # cambia, hay que volver a subir las cédulas. Ver app/services/clientes_vip_documento.py.
    VIP_CEDULA_SAL: str = ""
    # La conexión de solo lectura a Marketing Cloud para Clientes VIP (los SFMC_* de abajo): que se sincronice sola una
    # vez por día (apagado: solo con «Sincronizar»), cuántos meses de tickets leer y el tope de páginas por lectura.
    VIP_SFMC_AUTO: bool = False
    VIP_SFMC_MESES_TICKETS: int = 2
    VIP_SFMC_PAGINAS_MAX: int = 400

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

    # Mails (recuperar la contraseña, los avisos y los del Escuadrón, que pasan
    # por POST /escuadron/correo/enviar). Ver app/services/email_service.py
    # y docs/AZURE.md, "Mails". EMAIL_PROVIDER: "resend", "smtp", "sendgrid" o vacío
    # (Resend si hay clave; si no SMTP si hay SMTP_HOST; si no SendGrid).
    EMAIL_PROVIDER: str = ""
    # Cuántos proxies propios agregan su eslabón al final de X-Forwarded-For
    # (ver app/core/rate_limit.py::ip_de_la_cadena). 0 = el primero, como antes.
    PROXY_SALTOS_DE_CONFIANZA: int = 0
    # Resend (API web, la que usa Tuki). Remitente de un dominio verificado en Resend. Desde el 22/12/2026 la
    # plataforma ya no lee nada de Resend: el correo del Escuadrón va todo por Gmail.
    RESEND_API_KEY: str = ""
    # SMTP: Gmail (smtp.gmail.com, 587 con "starttls" y una contraseña de
    # aplicación; desde el 21/12/2026), Zoho Mail (smtppro.zoho.com, 465 con
    # "ssl"), Azure Communication Services Email o Microsoft 365. El plan pago
    # de Render deja salir SMTP.
    # SMTP_SEGURIDAD: "starttls" (puerto 587), "ssl" (465) o "ninguna".
    # SMTP_USER es la casilla de Gmail del Escuadrón y SMTP_PASSWORD su contraseña de aplicación: con las mismas
    # se lee la casilla por IMAP (app/services/correo_gmail.py, 22/12/2026: «¿no podemos hacer todo por Gmail?»).
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_SEGURIDAD: str = "starttls"
    # Dónde se lee la casilla del Escuadrón (IMAP con SSL). Tiene que ser Gmail: el id de cada mail es el suyo
    # (X-GM-MSGID) y la carpeta es la que marca con \All («Todos»). En la casilla: «Todos» con «Mostrar en IMAP»
    # (en Gmail IMAP está siempre prendido: no hay interruptor).
    IMAP_HOST: str = "imap.gmail.com"
    IMAP_PORT: int = 993
    # Los dominios de quienes se confía en el correo del Escuadrón (separados por coma): un mail verificado por el
    # sello de Google de uno de estos (o de QUIEN_PUBLICA_CORREOS) va con su texto a las rutinas; el de cualquier
    # otro, sin texto («retenido»).
    ESCUADRON_CORREO_DOMINIOS: str = "tiendainglesa.com.uy"
    # Opcional: las firmas DKIM del buzón de Ivan («dominio:selector», separadas por coma). Si viene, la palabra
    # clave de Ivan por mail exige además, en el sello de Google, un dkim=pass con ese dominio y uno de esos
    # selectores: así no alcanza con otro servicio que manda con el dominio de Tienda
    # (app/services/decision_por_correo.py). Con un buzón de Microsoft 365 van los dos selectores
    # («dominio:selector1,dominio:selector2»): Microsoft firma con uno o con otro y los rota, y con uno solo, después
    # de la rotación todos los mails de Ivan darían 422.
    QUIEN_PUBLICA_DKIM: str = ""
    # SendGrid — Single Sender Verification en sendgrid.com, sin necesitar
    # dominio propio (ver EMAIL_FROM)
    SENDGRID_API_KEY: str = ""
    EMAIL_FROM: str = "Core Tienda <onboarding@example.com>"
    # Cuántos destinatarios por día (las últimas 24 horas, según el AuditLog)
    # pueden tener entre todos los mails del Escuadrón que pasan por POST
    # /escuadron/correo/enviar. Gmail corta una cuenta personal cerca de los
    # 500 por día y la deja sin mandar hasta 24 horas, también la contraseña
    # olvidada y los avisos: 250 les deja aire. 0 no deja mandar ninguno.
    ESCUADRON_CORREO_TOPE_DIARIO: int = 250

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
