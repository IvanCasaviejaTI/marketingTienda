from datetime import datetime
from sqlalchemy import DateTime, String, Boolean, JSON, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

# ---------------------------------------------------------------------------
# Catálogo de permisos disponibles en la plataforma
# ---------------------------------------------------------------------------
ALL_PERMISSIONS: dict[str, str] = {
    # Plataforma / Admin
    "platform.super":          "Control total: gestionar roles, editar cualquier usuario y recurso sin restricción",
    "platform.admin":          "Acceso al panel de administración",
    "platform.users.view":     "Ver la lista completa de usuarios registrados",
    "platform.users.manage":   "Crear, editar, activar/desactivar y cambiar el rol de usuarios",
    # Las sugerencias (0137; Ivan, H-082 del cuaderno, OK el 30/12/2026: «así ven que su aporte se tiene en
    # cuenta. Sirve para priorizar con información real de quienes la usan»). Dejar una y ver en qué quedó lo
    # puede cualquiera, sin permiso (también la agencia); esto es para quien las administra. No es confidencial
    # (no va en SOLO_A_MANO): viene con el rol Admin, como escuadron.pedir, así un admin lo puede dar.
    "sugerencias.gestionar":   "Ver todas las sugerencias que dejan las agencias y el equipo, filtrarlas por estado y por agencia, cambiarles el estado (Recibida, En evaluación, Implementada o No por ahora) y responderlas: a quien la dejó le llega el aviso",

    # Cenefas
    "cenefas.view":            "Entrar a Cenefas: ver los templates guardados",
    "cenefas.convertidor.view": "Entrar al Convertidor de Excel",
    "cenefas.diccionario":     "Ver y corregir el Diccionario: el catálogo compartido de descripciones y los grupos unificados",
    "cenefas.generate":        "Generar cenefas desde un archivo Excel y exportar a PPTX",
    "cenefas.edit":            "Crear y editar templates en el editor visual",
    "cenefas.import":          "Importar templates desde archivos PPTX",
    "cenefas.delete":          "Eliminar templates (propios y de otros usuarios)",

    # Analytics
    "analytics.view":          "Entrar al Dashboard de medios",
    "analytics.ga4.view":      "Entrar a Analytics GA4 (el embudo de cada canal)",
    "analytics.campanas.view": "Entrar a Campañas (las métricas de cada campaña)",
    "analytics.export":        "Exportar datos de analytics a CSV/Excel",

    # Conexiones de plataformas
    "connections.view":        "Ver las conexiones de plataformas vinculadas (Meta, Google, etc.)",
    "connections.manage":      "Agregar, configurar y eliminar conexiones de plataformas",

    # Precios
    "precios.search":          "Entrar a Buscar precios: buscar y comparar precios en vivo en las cadenas",
    "precios.listas":          "Entrar a Listas de monitoreo: armar listas de productos y seguir sus precios",
    "precios.productos_ti":    "Entrar a Productos Tienda Inglesa: el catálogo del e-commerce con precio y foto",
    # Mi competencia (0114, Ivan 15/12/2026): la página de los comerciales.
    "mi_competencia.view":     "Entrar a Mi competencia: las campañas de la competencia de lo que sigue cada uno (secciones, cadenas y marcas) y su perfil para el Escuadrón",

    # Redexpres
    "redexpres.view":          "Ver y completar la planilla de pedidos Redexpres",
    "redexpres.manage":        "Administrar Redexpres: crear meses, gestionar asignaciones de sucursales y volver a abrir pedidos confirmados",

    # Facturación
    "facturacion.view":        "Ver el dashboard de Finanzas (presupuesto y canjes)",
    "facturacion.upload":      "Subir facturas (en PDF o en foto), revisar lo que leyó Valentina y confirmar o descartar movimientos y canjes, y cargar un gasto sin factura",
    "facturacion.manage":      "Administrar Finanzas: las cuentas (crear, renombrar, desactivar) y anular un movimiento confirmado con un motivo, o deshacer la anulación",

    # Redes sociales
    "rrss.view":               "Ver la Validación de RRSS y las validaciones de hoy (se borran solas a las 24 horas)",
    "rrss.validate":           "Validar placas de redes sociales contra el mailing con Ramiro (Escuadrón Lechuza) y borrar las validaciones propias",

    # Calendario
    "calendario.view":         "Entrar al Calendario: el comercial, el de Retail Media y los headers de la home",
    "calendario.edit":         "Crear, editar y borrar acciones, campañas y banners del calendario, mover el estado de las piezas y configurar los avisos de cada acción",
    "calendario.pedidos":      "Crear tareas en las acciones del calendario y pedir sus piezas y materiales (Banners, Mailing, Cenefas…): a cada pieza le nace su tarjeta en el tablero y le llega el aviso a quien la hace",
    "calendario.retail_media": "Mover las posiciones del header que Retail Media tiene reservadas (avisa a quien lleva Retail Media)",
    "calendario.tareas":       "Crear, asignar y borrar las tareas de cada acción del calendario (a quien se le asigna una le llega un aviso)",

    # Las otras pantallas de arriba del menú (Ivan, 03/12/2026: «calendario,
    # mis tareas, tablero… todo tendría que tener sus permisos»). Hasta la
    # 0097 colgaban de calendario.view (Mis tareas y Tablero) y de
    # calendario.edit (Colocación); la 0097 se los dio a quien los tenía.
    "tareas.view":             "Entrar a Mis tareas: las tareas y las piezas que tiene asignadas",
    "tablero.view":            "Entrar al Tablero: las tarjetas de las piezas, como en Trello",
    "colocacion.view":         "Entrar a Colocación: cómo van las fotos que mandan los locales",

    # IA — Don Tino, La Triada y lo que hace el Escuadrón Lechuza con la API
    # en cada pantalla (15/12/2026, 0115: heredaron lo de Doña Tina, Tinín y
    # DogTi; ver app/services/agentes.py).
    "ai.don_tino":             "Usar el chat de Don Tino, la guía general de la plataforma",
    "ai.precios":              "Usar a Valentina en Precios — consultas, filtro, gemelos y reportes de precios con IA",
    "ai.cenefas":              "Usar a Lucía en Cenefas, el Convertidor, el Diccionario y el motor v2 — descripciones y columnas con IA",
    "ai.triada":               "Usar La Triada — debate y análisis automático de campañas",
    "ai.finanzas":             "Usar a Valentina en Finanzas — lectura de facturas PDF con IA y chat sobre el presupuesto",
    # La oficina del Escuadrón Lechuza (14/12/2026; antes «ai.clara», la 0112
    # lo cambió): verlos trabajar y hablarles. No es confidencial (no va en
    # SOLO_A_MANO); de entrada la tienen el superadmin y a quien se la tilden
    # en Administración.
    "escuadron.oficina":       "Entrar a la oficina del Escuadrón Lechuza: ver qué hace cada uno y hablarles",
    # Pedirle cambios al Escuadrón (0119; Ivan, 20/12/2026: «Ahora es Emi, o
    # Carolina, o Lucía, o Santiago los que hablan con el team; mañana serán
    # otras personas. Esas personas deberán estar registradas, con algún
    # permiso»). Pueden el superadmin, un admin y quien tiene este permiso
    # (escuadron_pizarra.puede_pedir_cambios). Desde el 21/12/2026 alcanza
    # solo (Ivan: «cualquier usuario que tenga el permiso habilitado para
    # poder pedir cambios dentro de la plataforma»): quien pidió ve y aprueba
    # su plan en «Tus pedidos», sin la oficina. No es confidencial (no va en
    # SOLO_A_MANO): viene con el rol Admin, que igual puede pedir, así un
    # admin lo puede dar; a los demás se lo tilda Ivan o un admin en
    # Administración. La 0119 se lo dio a los admins que ya estaban.
    "escuadron.pedir":         "Pedirle cambios al Escuadrón Lechuza: lo que pida en cualquier chat de un agente (sin la oficina, a Clara en «Tus pedidos») o por mail se anota en la pizarra; el Escuadrón lo evalúa, lo planifica y le presenta el plan, que aprueba sin necesitar la oficina; lo que se publica lo decide Ivan",
    # Lo usan las cuentas de agente (la de Valentina, 0112) para avisar desde
    # la nube qué están haciendo. No viene con ningún rol (SOLO_A_MANO).
    "escuadron.contar":        "Avisar qué está haciendo un integrante del Escuadrón Lechuza (cuentas de agente)",
    # La cuenta de pruebas del Escuadrón (0129, Ivan 22/12/2026: «tienen que probar toda la app… y tener la
    # seguridad de qué anda y qué no anda»): anota lo que probó en producción (POST /escuadron/salud/resultados) y
    # ve el panel «Salud de la plataforma». No viene con ningún rol (SOLO_A_MANO) y no cambia nada más: el informe
    # de cenefas reconoce la cenefa de la prueba por el nombre de su Excel, no por este permiso.
    "escuadron.probar":        "Anotar lo que se probó de la plataforma (cuenta de pruebas del Escuadrón)",

    # Loyalty → Clientes VIP (0091; en el menú y en permisos se agrupa como
    # «Loyalty», Ivan 26/11/2026) — datos confidenciales: no vienen con ningún rol,
    # se tildan a mano a cada persona (Ivan, 25/11/2026: "tengo acceso yo y
    # Emi Perdomo… que tenga permiso para ver la sección así se le da a un usuario").
    "clientes_vip.view":       "Ver el tablero de Clientes VIP: compras, segmentos, riesgo y predicción, y recibir su informe por mail",
    "clientes_vip.cargar":     "Cargar los archivos mensuales de compras de los clientes VIP",

# Packaging: permisos separados por subsección y acción; se habilitan por
# persona desde Administración, como Clientes VIP.
    "packaging.pedido.view":   "Entrar a Pedido de Packaging",
    "packaging.pedido.create": "Crear pedidos de Packaging",
    "packaging.tablero.view": "Entrar al Tablero de Packaging",
    "packaging.tablero.manage": "Mover, asignar, editar y borrar pedidos de Packaging",

    # Campañas de la competencia (0106, 07/12/2026): el scrapeo de cada día
    # corre en el servidor y Valentina (la cuenta de agente del Escuadrón
    # Lechuza) baja de ahí el resultado y guarda lo que lee en los banners. No
    # viene con ningún rol: la 0106 se lo da a su cuenta.
    "campanas_competencia.leer": "Bajar las campañas de la competencia del día (JSON, Excel, resumen y banners) y guardar lo que se lee en los banners, los aprendizajes y los mails contestados",

    # Precios de la semana (0108, 08/12/2026): el scrapeo de los lunes corre en
    # el servidor y Valentina baja de ahí el resumen, el veredicto, los links y
    # el Excel liviano para el mail a pricing. No viene con ningún rol: la 0108
    # se lo da a su cuenta.
    "precios_semana.leer":     "Bajar lo que deja el scrapeo de precios de los lunes (resumen, veredicto por cadena, links de los Excel y el Excel liviano) para el mail a pricing",
}

# Los permisos que ningún rol trae de fábrica (ni Admin): se dan uno por uno.
SOLO_A_MANO = frozenset({
    "clientes_vip.view", "clientes_vip.cargar",
    "packaging.pedido.view", "packaging.pedido.create",
    "packaging.tablero.view", "packaging.tablero.manage",
    "campanas_competencia.leer", "precios_semana.leer",
    "escuadron.contar", "escuadron.probar",
})

# Lo de Tienda (Ivan, 14/12/2026: «secreto total… nadie puede entrar a la
# plataforma de golpe y encontrarse con que eso está libre»): los productos de
# Tienda Inglesa (catálogo, ficha de cadenas) y las listas de monitoreo (los
# productos de Tienda con sus pares y precios de cada día). No vienen con
# ningún rol, ni con Admin (el Superadmin tiene todo): se tildan uno por uno
# en Administración. Quien ya
# los tenía, los sigue teniendo (la 0111 solo cambia los roles).
LO_DE_TIENDA = frozenset({"precios.productos_ti", "precios.listas"})

# Las tres pantallas desde las que se abre una tarjeta: el Calendario, Mis
# tareas y el Tablero. Lo de adentro de una tarjeta (sus entregas, sus
# comentarios, sus adjuntos) pide UNO de estos; lo propio de cada pantalla (la
# grilla del calendario, la lista de Mis tareas, las columnas del tablero),
# el suyo.
PERMISOS_DEL_NUCLEO = ("calendario.view", "tareas.view", "tablero.view")

# De dónde sale cada permiso de pantalla nuevo de la 0097 (03/12/2026): quien
# tenía el de la izquierda recibió los de la derecha, para que nadie ganara ni
# perdiera nada el día del cambio.
PERMISOS_QUE_SE_SEPARARON: dict[str, tuple[str, ...]] = {
    "calendario.view": ("tareas.view", "tablero.view"),
    "calendario.edit": ("colocacion.view",),
    "cenefas.view":    ("cenefas.convertidor.view",),
    "analytics.view":  ("analytics.ga4.view", "analytics.campanas.view"),
    "precios.search":  ("precios.listas", "precios.productos_ti"),
}

# Sufijo que marca un permiso como "de solo lectura" — usado para restringir
# qué puede tildarse en un usuario con rol view_only (Viewer).
_VIEW_SUFFIX = ".view"


def is_view_permission(permission: str) -> bool:
    return permission.endswith(_VIEW_SUFFIX)


# Roles del sistema (is_system=True, no se pueden eliminar ni renombrar).
# Los permisos acá son solo el punto de partida al ASIGNAR el rol a un
# usuario — de ahí en más los permisos reales viven en User.permissions y se
# afinan uno por uno desde el perfil de cada usuario.
DEFAULT_ROLES: list[dict] = [
    {
        "name":        "Superadmin",
        "description": "Acceso total sin restricciones — reservado para la cuenta principal, no asignable desde el panel",
        "permissions": list(ALL_PERMISSIONS.keys()),
        "is_system":   True,
        "view_only":   False,
    },
    {
        "name":        "Admin",
        "description": "Arranca con todos los permisos; se pueden destildar puntualmente por usuario. No puede modificar a otros Admins",
        "permissions": [p for p in ALL_PERMISSIONS if p not in SOLO_A_MANO | LO_DE_TIENDA],
        "is_system":   True,
        "view_only":   False,
    },
    {
        "name":        "Usuario",
        "description": "Acceso operativo estándar: cenefas, analytics, precios e IA — sin gestión de usuarios ni conexiones",
        "permissions": [
            "platform.users.view",
            "cenefas.view", "cenefas.generate", "cenefas.edit", "cenefas.import", "cenefas.delete",
            "cenefas.diccionario", "cenefas.convertidor.view",
            "analytics.view", "analytics.export", "analytics.ga4.view", "analytics.campanas.view",
            "connections.view",
            "precios.search",
            "calendario.view", "calendario.edit", "calendario.pedidos",
            "tareas.view", "tablero.view", "colocacion.view",
            "ai.don_tino", "ai.precios", "ai.cenefas", "ai.triada",
        ],
        "is_system":   True,
        "view_only":   False,
    },
    {
        "name":        "Viewer",
        "description": "Arranca sin permisos y solo puede tener tildados permisos de solo lectura (\"ver\")",
        "permissions": [],
        "is_system":   True,
        "view_only":   True,
    },
]


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="")
    permissions: Mapped[list] = mapped_column(JSON, default=list)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    view_only: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    users = relationship("User", back_populates="role")
