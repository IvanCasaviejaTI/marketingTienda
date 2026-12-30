"""Los pasos de la prueba de la mañana, con sus datos: qué claves del mapa cubren, qué permisos piden, si usan la IA,
en qué fase van, de qué dependen, cuánto pueden tardar como mucho y qué días corren. Puro: sin red, sin navegador, sin
la app.

Lo usan humo.py (qué correr y en qué orden), salud.py (la rotación) y backend/tests/test_prueba_de_humo.py y
test_mapa_de_pruebas.py (que el registro y el mapa digan lo mismo, y que cada fase entre en su tiempo).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

# La cuenta de pruebas del Escuadrón: EXACTAMENTE estos permisos (ni uno más: si /auth/me le muestra otro, la prueba no
# corre). Nada de admin, de Clientes VIP, de la oficina, de pedir cambios, de editar o borrar, ni el Diccionario
# compartido de cenefas. La misma lista está en el servidor (app/services/salud_plataforma.py,
# PERMISOS_DE_LA_CUENTA_DE_PRUEBAS): un test controla que sean iguales.
PERMISOS_DE_LA_CUENTA = (
    "rrss.view", "rrss.validate",
    "cenefas.view", "cenefas.convertidor.view", "cenefas.generate", "ai.cenefas",
    "precios.search", "ai.precios", "precios.listas", "precios.productos_ti",
    "mi_competencia.view", "ai.don_tino",
    "calendario.view", "tareas.view", "tablero.view", "colocacion.view",
    "redexpres.view", "packaging.pedido.view", "packaging.tablero.view", "facturacion.view",
    "analytics.view", "analytics.ga4.view", "analytics.campanas.view", "connections.view",
    "escuadron.probar",
)

# Lo que la prueba crea en producción lleva este nombre: así se reconoce y se limpia lo que haya quedado (y el informe
# de cenefas no cuenta las corridas que lo llevan en el Excel).
PREFIJO = "ESCUADRÓN PRUEBA"
PREFIJO_ARCHIVO = PREFIJO.replace(" ", "-")
LISTA_FIJA = f"{PREFIJO} · fija, no borrar"

DIAS = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
TODOS_LOS_DIAS = (0, 1, 2, 3, 4)
# Una fase por comando de la rutina: el Bash de la rutina corta a los 10 minutos, así que cada fase tiene que entrar
# en 8 (la suma de los topes de sus pasos; lo controla test_prueba_de_humo). Lo que necesita una fase de otra (los
# productos de la búsqueda, lo que hay que limpiar) pasa por informe.json.
FASES = ("preparar", "pantallas", "rrss", "precios", "materiales", "cierre")
TOPE_DE_UNA_FASE_S = 480
# «*pantallas»: las entradas del mapa que dicen que las abre el paso «pantallas» (todas las pantallas).
TODAS_LAS_PANTALLAS = "*pantallas"


@dataclass(frozen=True)
class Paso:
    id: str
    titulo: str
    fase: str
    cubre: tuple[str, ...]
    permisos: tuple[str, ...] = ()
    usa_ia: bool = False
    depende: tuple[str, ...] = ()
    umbral_ms: int = 60_000
    dias: tuple[int, ...] = TODOS_LOS_DIAS
    # Abrir una pantalla o leer sin IA se reintenta una vez; lo que paga IA, no (salvo el 502 del proxy de Render).
    reintentos: int = 0
    # Lo que escribe en producción (y limpia). False: solo lee.
    escribe: bool = False
    # Lo más que puede tardar, en segundos: pasado esto, los pedidos a la API cortan solos («no contestó a tiempo») y
    # lo que espera en la pantalla también.
    tope_s: int = 60


PASOS: tuple[Paso, ...] = (
    Paso("servidor", "El servidor y la base", "preparar", ("general.salud",), umbral_ms=5_000, reintentos=1, tope_s=60),
    Paso("entrar", "Entrar (por la API y por la pantalla)", "preparar",
         ("entrada.entrar", "entrada.avisos-por-mail", "entrada.sesion"), depende=("servidor",), umbral_ms=8_000,
         tope_s=150),
    Paso("pantallas", "Abrir cada pantalla (notebook, y las críticas en el celular)", "pantallas",
         (TODAS_LAS_PANTALLAS,), depende=("entrar",), umbral_ms=8_000, reintentos=1, tope_s=380),
    Paso("link-vencido", "Olvidé mi contraseña y el link vencido (sin mandar nada)", "pantallas",
         ("entrada.olvide", "entrada.restablecer"), depende=("servidor",), umbral_ms=8_000, reintentos=1, tope_s=40),
    Paso("rrss-planilla", "Validación de RRSS con planilla, por la pantalla", "rrss",
         ("rrss.pantalla", "rrss.cargar-placas", "rrss.cargar-fuente", "rrss.validar-planilla", "rrss.revisar-placas",
          "rrss.cerrar", "rrss.lista-de-productos", "rrss.panel-de-la-placa", "rrss.avisos-del-lote", "rrss.excel",
          "rrss.las-de-hoy", "rrss.borrar"),
         permisos=("rrss.view", "rrss.validate"), usa_ia=True, depende=("entrar",), umbral_ms=180_000, escribe=True,
         tope_s=260),
    Paso("rrss-mailing", "Validación de RRSS con un mailing, por la API", "rrss",
         ("rrss.validar-mailing", "rrss.revisar-placas", "rrss.cerrar", "rrss.abrir-una", "rrss.borrar"),
         permisos=("rrss.view", "rrss.validate"), usa_ia=True, depende=("entrar",), umbral_ms=150_000, escribe=True,
         tope_s=150),
    Paso("buscar-precios", "Buscar precios en dos cadenas, por la pantalla", "precios",
         ("precios.pantalla", "precios.buscar", "precios.fuentes", "precios.totales-por-marca", "precios.filtros",
          "precios.orden-y-mas-barato", "precios.cotizacion", "precios.excel"),
         permisos=("precios.search",), usa_ia=True, depende=("entrar",), umbral_ms=120_000, tope_s=200),
    # Primero la búsqueda de Productos de TI (sin IA): si el catálogo no baja, Comparar no tiene contra qué comparar.
    Paso("solo-este", "Productos de TI, «Solo este producto» y «Comparar con Tienda Inglesa»", "precios",
         ("productos-ti.buscar", "precios.solo-este", "precios.comparar-con-tienda"),
         permisos=("precios.search", "ai.precios", "precios.productos_ti"), usa_ia=True, depende=("entrar",),
         umbral_ms=90_000, tope_s=150),
    Paso("listas", "Una lista de monitoreo: crear, ver y borrar (y la fija)", "precios",
         ("precios.estrella", "listas.pantalla", "listas.borrar", "listas.chequeo-diario"),
         permisos=("precios.listas",), depende=("entrar",), umbral_ms=60_000, escribe=True, tope_s=70),
    Paso("cenefa-chica", "Una cenefa chica de Redexpres (sin IA)", "materiales",
         ("cenefas.plantilla-excel", "cenefas.cargar-excel-y-plantillas", "cenefas.generar-lote",
          "cenefas.revisar-lote", "cenefas.confirmar", "cenefas.bajar"),
         permisos=("cenefas.view", "cenefas.generate"), depende=("entrar",), umbral_ms=180_000, escribe=True,
         tope_s=200),
    Paso("convertidor", "El Convertidor con un listado de 3 filas", "materiales",
         ("convertidor.pantalla", "convertidor.columnas", "convertidor.preview", "convertidor.descripciones-ia",
          "convertidor.export"),
         permisos=("cenefas.convertidor.view", "ai.cenefas"), usa_ia=True, depende=("entrar",), umbral_ms=90_000,
         tope_s=100),
    Paso("ia-lunes", "La IA del lunes: Mi competencia y Don Tino", "materiales",
         ("competencia.perfil", "chats.don-tino"), permisos=("mi_competencia.view", "ai.don_tino"), usa_ia=True,
         depende=("entrar",), dias=(0,), tope_s=100),
    Paso("ia-martes", "La IA del martes: Ramiro y Valentina en Listas", "materiales",
         ("rrss.ramiro", "listas.valentina"), permisos=("rrss.view", "ai.precios", "precios.listas"), usa_ia=True,
         depende=("entrar",), dias=(1,), tope_s=100),
    Paso("ia-miercoles", "La IA del miércoles: Lucía con las columnas y la mecánica (sin confirmar)", "materiales",
         ("convertidor.columnas-ia", "convertidor.mecanica-ia"), permisos=("ai.cenefas",), usa_ia=True,
         depende=("entrar",), dias=(2,), tope_s=100),
    Paso("ia-jueves", "La IA del jueves: Valentina en Precios", "materiales",
         ("precios.valentina",), permisos=("precios.search", "ai.precios"), usa_ia=True, depende=("entrar",),
         dias=(3,), umbral_ms=120_000, tope_s=100),
    Paso("limpiar", "Limpiar lo que haya quedado de la prueba", "cierre", (), depende=("entrar",), escribe=True,
         tope_s=60),
    Paso("fondo", "Lo que corre de fondo, por la API", "cierre",
         ("general.guia", "general.campanita", "general.soporte-cadenas", "rrss.purga", "cenefas.retencion",
          "precios.cotizacion", "competencia.pantalla", "medios.auto-sync", "redexpres.locales-asignaciones",
          "productos-ti.ficha-excel", "competencia.campanas-estado"),
         depende=("entrar",), umbral_ms=60_000, reintentos=1, tope_s=90),
    # Lo hace humo.py al publicar (no es un paso que se corra): publica, mira que el panel lo muestre y lo anota.
    Paso("publicar", "Publicar los resultados en la oficina", "cierre", ("escuadron.salud",), depende=("entrar",),
         tope_s=120),
)

POR_ID = {p.id: p for p in PASOS}


def paso(id_: str) -> Paso:
    return POR_ID[id_]


def dia_de_la_semana(hoy: dt.date) -> int:
    return hoy.weekday()


def pasos_del_dia(hoy: dt.date, fase: str | None = None, solo: tuple[str, ...] = ()) -> list[Paso]:
    """Los pasos que corren ese día (y esa fase), en orden. Con `solo`, esos y nada más (cualquier día). Pura."""
    if solo:
        desconocidos = [s for s in solo if s not in POR_ID]
        if desconocidos:
            raise ValueError(f"pasos que no existen: {', '.join(desconocidos)}")
        return [p for p in PASOS if p.id in solo]
    dia = dia_de_la_semana(hoy)
    return [p for p in PASOS if dia in p.dias and (fase is None or p.fase == fase)]


def tope_de_la_fase(fase: str, dia: int) -> int:
    """Cuánto puede tardar una fase ese día, en segundos: la suma de los topes de sus pasos. Pura."""
    return sum(p.tope_s for p in PASOS if p.fase == fase and dia in p.dias)


def claves_de_pantallas(mapa: dict) -> list[str]:
    return [f["clave"] for f in mapa["funciones"] if "pantallas" in f.get("humo", [])]


def claves_que_cubre(p: Paso, mapa: dict) -> list[str]:
    """Las claves del mapa que cubre el paso (resolviendo «*pantallas»). Pura."""
    out: list[str] = []
    for c in p.cubre:
        out += claves_de_pantallas(mapa) if c == TODAS_LAS_PANTALLAS else [c]
    return out


def ia_del_dia(clave: str) -> str | None:
    """El día en que se prueba en producción la IA de esa clave (por los pasos ia-*), o None. Pura."""
    for p in PASOS:
        if p.id.startswith("ia-") and clave in p.cubre and len(p.dias) == 1:
            return DIAS[p.dias[0]]
    return None


def falta_para(p: Paso, permisos_de_la_cuenta: set[str], superusuario: bool = False) -> list[str]:
    """Los permisos que le faltan a la cuenta para ese paso. Pura."""
    if superusuario:
        return []
    return [x for x in p.permisos if x not in permisos_de_la_cuenta]


def permisos_de_mas(permisos: list[str] | set[str], superusuario: bool = False) -> list[str]:
    """Lo que la cuenta de pruebas tiene y no puede tener: cualquier permiso que no esté en PERMISOS_DE_LA_CUENTA (y
    ser superusuario). Si devuelve algo, la prueba no corre. Pura."""
    malos = ["superusuario"] if superusuario else []
    return malos + sorted(set(permisos or []) - set(PERMISOS_DE_LA_CUENTA))


def orden_con_dependencias(pasos: list[Paso]) -> list[Paso]:
    """Los pasos en un orden en que cada uno va después de lo que necesita (estable). Pura."""
    hechos: list[Paso] = []
    ids = {p.id for p in pasos}
    pendientes = list(pasos)
    while pendientes:
        avanzo = False
        for p in list(pendientes):
            if all(d not in ids or d in {h.id for h in hechos} for d in p.depende):
                hechos.append(p)
                pendientes.remove(p)
                avanzo = True
        if not avanzo:
            raise ValueError("dependencias en círculo: " + ", ".join(p.id for p in pendientes))
    return hechos
