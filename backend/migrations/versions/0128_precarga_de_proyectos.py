"""los proyectos de hoy en el cronograma (la precarga)

Ivan (22/12/2026): «tendríamos que armar un cronograma para ver cómo van los
proyectos, cuánto se demora, una línea de tiempo de progreso de cada proyecto
que estamos realizando, todo con seguimiento». La 0126 trajo las tablas; esta
carga los proyectos que estaban andando ese día, para que «Proyectos» no
arranque vacío y la carga no dependa de un archivo que alguien corra a mano.

Qué carga, y de dónde sale cada dato (queda en el historial de cada etapa,
con origen «precarga»):
- Los proyectos y sus etapas, con las tarjetas de la pizarra de cada una
  (pizarra_escuadron, revisada en producción el 22/12/2026). Una tarjeta se
  engancha solo si existe y su título empieza como se espera.
- El inicio real: el día en que se abrió el PR de la etapa (GitHub) o en que
  la tarjeta pasó a «en curso» (o se creó ya en curso). Lo que no se sabe
  queda vacío: no se inventa. Ninguna fecha estimada: las cargan las rutinas
  (pedidos.py etapa … --fin-estimado) y la pantalla avisa cuáles faltan.
- El estado y el fin real de las etapas con tarjeta NO se cargan acá: los
  pone el servidor al arrancar (escuadron_proyectos.al_arrancar), con lo que
  diga cada tarjeta en ese momento. Así no queda en el historial un paso que
  nunca pasó, aunque las tarjetas se hayan movido entre la revisión y el
  despliegue.
- Las dos etapas sin tarjeta (Max y Marketing Cloud) llevan su estado: los
  Excels se entregaron el 22/12 (la fecha de los archivos) y el cruce por
  cédula espera la tabla de equivalencias.

Corre una sola vez y solo en la base de producción: si la tarjeta #13 no es
la etapa 4 de Clientes VIP (el entorno de pruebas, el CI, una base nueva), no
carga nada. Un proyecto que ya existe (por su clave) no se toca. Los nombres
de los títulos ya están en el repo (las migraciones 0122 a 0124).

Revision ID: 0128
Revises: 0127
Create Date: 2026-12-22
"""
from datetime import date, datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0128"
down_revision = "0127"
branch_labels = None
depends_on = None

PR = "https://github.com/IvanCasaviejaTI/marketingTienda/pull/"
# La tarjeta que dice que esta es la base de producción: la etapa 4 de Clientes VIP.
PUERTA = (13, "Clientes VIP, etapa 4")
DIA_21 = date(2026, 12, 21)
DIA_22 = date(2026, 12, 22)


def _pr(n: int, cuando: str) -> tuple[date, str]:
    dia = DIA_21 if cuando.startswith("el 21/12") else DIA_22
    return dia, f"El PR #{n} se abrió {cuando} (GitHub)."


def _tarjeta(n: int, como: str, cuando: str) -> tuple[date, str]:
    dia = DIA_21 if cuando.startswith("el 21/12") else DIA_22
    return dia, f"La tarjeta #{n} {como} {cuando}."


# Cada etapa: clave, título, nombre corto, tarjetas (número, cómo empieza su título) e inicio real (día, de dónde
# sale). Las sin tarjeta, su estado y lo que se sabe.
PROYECTOS = [
    {
        "clave": "clientes-vip",
        "titulo": "Clientes VIP: el pedido de Carolina y Emilia",
        "detalle": ("El rediseño de Clientes VIP en etapas: el informe del mes para la gerencia y lo que pidió "
                    "Fidelidad de Clientes."),
        "etapas": [
            {"clave": "etapa-1", "titulo": "El informe del mes para la gerencia", "nombre_corto": "Etapa 1",
             "tarjetas": [(8, "Rearmar Clientes VIP")], "inicio_real": _pr(227, "el 21/12 a las 02:19")},
            {"clave": "calendario", "titulo": "Los eventos del Calendario contra la venta del día",
             "nombre_corto": "Calendario", "tarjetas": [(18, "Clientes VIP: los eventos")],
             "inicio_real": _pr(239, "el 21/12 a las 17:07")},
            {"clave": "etapa-2", "titulo": "Productos, subcategorías y tipo de cliente", "nombre_corto": "Etapa 2",
             "tarjetas": [(11, "Clientes VIP, etapa 2")], "inicio_real": _pr(242, "el 21/12 a las 19:10")},
            {"clave": "etapa-3", "titulo": "El filtro general, el perfil, comparar segmentos y predicciones",
             "nombre_corto": "Etapa 3", "tarjetas": [(12, "Clientes VIP, etapa 3")],
             "inicio_real": _pr(243, "el 22/12 a las 02:51")},
            {"clave": "etapa-4", "titulo": "Registrar cada acción y medirla contra su grupo de control",
             "nombre_corto": "Etapa 4", "tarjetas": [(13, "Clientes VIP, etapa 4")],
             "inicio_real": _pr(250, "el 22/12 a las 13:03")},
            {"clave": "etapa-5", "titulo": "Margen, escenarios, día de la semana y oportunidades",
             "nombre_corto": "Etapa 5", "tarjetas": [(19, "Clientes VIP, etapa 5")],
             "inicio_real": _tarjeta(19, "pasó a en curso", "el 22/12 a las 13:39")},
            {"clave": "etapa-6", "titulo": "Sexo y edad, peso en la venta, Loyalty y Salesforce (en 3 partes)",
             "nombre_corto": "Etapa 6",
             "tarjetas": [(14, "Clientes VIP, etapa 6 (1"), (15, "Clientes VIP, etapa 6 (2"),
                          (16, "Clientes VIP, etapa 6 (3")],
             "inicio_real": (DIA_22, "Las tarjetas #14, #15 y #16 pasaron a en curso el 22/12 a las 13:39.")},
            {"clave": "en-herramientas", "titulo": "Clientes VIP en herramientas y comparar dos grupos en un modal",
             "nombre_corto": "En herramientas", "tarjetas": [(35, "Clientes VIP en herramientas")],
             "inicio_real": _tarjeta(35, "se creó en curso", "el 22/12 a las 13:31")},
            {"clave": "promociones", "titulo": "Promociones", "nombre_corto": "Promociones",
             "tarjetas": [(17, "Clientes VIP: promociones")], "estado": "en_pausa",
             "motivo_estado": "Quedó en pausa a pedido de Fidelidad de Clientes (tarjeta #17)."},
        ],
    },
    {
        "clave": "escuadron-soporte",
        "titulo": "El Escuadrón como soporte",
        "detalle": ("El Escuadrón Lechuza como el equipo de soporte de la plataforma: los pedidos, la pizarra, "
                    "publicar desde el mail, probar toda la app, el cronograma y los arreglos que se le piden."),
        "etapas": [
            {"clave": "pedidos-con-permiso", "titulo": "Pedirle cambios al Escuadrón con el permiso, en cualquier chat",
             "nombre_corto": "Pedidos con permiso", "tarjetas": [(24, "Pedirle cambios al Escuadrón")],
             "inicio_real": _pr(241, "el 21/12 a las 19:01")},
            {"clave": "pizarra-limpia", "titulo": "La pizarra solo con lo abierto; lo terminado, a la biblioteca",
             "nombre_corto": "Pizarra limpia", "tarjetas": [(23, "La pizarra solo con lo abierto")],
             "inicio_real": _pr(240, "el 21/12 a las 18:24")},
            {"clave": "pizarra-nueva", "titulo": "La pizarra más grande, por estado y sin repetir",
             "nombre_corto": "Pizarra nueva", "tarjetas": [(34, "La pizarra más grande")],
             "inicio_real": _pr(249, "el 22/12 a las 12:18")},
            {"clave": "publicar-desde-el-mail", "titulo": "La palabra clave de Ivan por mail publica",
             "nombre_corto": "Publicar desde el mail", "tarjetas": [(36, "Tu palabra clave por mail")],
             "inicio_real": _pr(251, "el 22/12 a las 13:12")},
            {"clave": "probar-toda-la-app", "titulo": "El Escuadrón prueba toda la app en producción, todos los días",
             "nombre_corto": "Probar toda la app", "tarjetas": [(37, "El Escuadrón prueba toda la app")],
             "inicio_real": _tarjeta(37, "se creó en curso", "el 22/12 a las 13:31"),
             "pr": (PR + "254", "Es el PR de esta tarjeta (la rama feat/el-escuadron-prueba-todo), abierto el 22/12 "
                                "a las 15:37; la tarjeta todavía no lo tenía.")},
            {"clave": "escuadron-proactivo", "titulo": "Un Escuadrón proactivo: cada agente con su parte y su ritmo",
             "nombre_corto": "Escuadrón proactivo", "tarjetas": [(39, "Un Escuadrón proactivo")],
             "inicio_real": _tarjeta(39, "se creó en curso", "el 22/12 a las 13:31")},
            {"clave": "ramiro-aprende-rrss", "titulo": "Ramiro aprende de lo que la gente corrige en RRSS",
             "nombre_corto": "Ramiro aprende de RRSS", "tarjetas": [(20, "Ramiro aprende de lo que")],
             "inicio_real": _tarjeta(20, "pasó a en curso", "el 22/12 a las 13:39")},
            {"clave": "fotos-de-las-cadenas", "titulo": "La prueba de las fotos de las cadenas deja de fallar sola",
             "nombre_corto": "Prueba de las fotos", "tarjetas": [(40, "La prueba de las fotos")],
             "inicio_real": _tarjeta(40, "se creó en curso", "el 22/12 a las 13:39")},
            {"clave": "cronograma", "titulo": "El cronograma de proyectos, con seguimiento",
             "nombre_corto": "Cronograma", "tarjetas": [(38, "Cronograma de proyectos")],
             "inicio_real": _tarjeta(38, "se creó en curso", "el 22/12 a las 13:31")},
        ],
    },
    {
        "clave": "max-marketing-cloud",
        "titulo": "Max y Marketing Cloud",
        "detalle": "Los archivos de Clientes VIP para Marketing Cloud y el cruce de clientes por cédula.",
        "etapas": [
            {"clave": "excels", "titulo": "Los Excels para Marketing Cloud", "nombre_corto": "Excels",
             "estado": "publicada", "motivo_estado": "Se entregaron los archivos.",
             "fin_real": (DIA_22, "Es la fecha de los archivos que se entregaron (22/12, 10:32 y 10:41). Cuándo "
                                  "se empezaron no se sabe.")},
            {"clave": "cruce-por-cedula", "titulo": "El cruce por cédula con Salesforce",
             "nombre_corto": "Cruce por cédula", "estado": "frenada",
             "esperando_a": ("la tabla de equivalencias del id_cliente con Salesforce, de quien exportó los "
                             "archivos"),
             "motivo_estado": "Sin esa tabla, el id_cliente de Clientes VIP no cruza con Marketing Cloud."},
        ],
    },
]

_INSERTAR_PROYECTO = sa.text(
    "INSERT INTO proyectos (clave, titulo, detalle, orden, creado_at, actualizado_at) "
    "VALUES (:clave, :titulo, :detalle, :orden, :ahora, :ahora) ON CONFLICT (clave) DO NOTHING RETURNING id")
_INSERTAR_ETAPA = sa.text(
    "INSERT INTO proyecto_etapas (proyecto_id, clave, orden, titulo, nombre_corto, detalle, estado, porcentaje, peso, "
    "inicio_real, fin_real, esperando_a, pr, creado_at, actualizado_at) "
    "VALUES (:proyecto_id, :clave, :orden, :titulo, :nombre_corto, '', :estado, 0, 1, :inicio_real, :fin_real, "
    ":esperando_a, :pr, :ahora, :ahora) RETURNING id")
_INSERTAR_HISTORIA = sa.text(
    "INSERT INTO proyecto_historial (proyecto_id, etapa_id, cuando, campo, antes, despues, motivo, origen) "
    "VALUES (:proyecto_id, :etapa_id, :ahora, :campo, :antes, :despues, :motivo, 'precarga')")


def precargar(bind, ids: dict | None = None, ahora: datetime | None = None) -> dict:
    """Carga los proyectos de PROYECTOS en la base de `bind` (una conexión síncrona). `ids` cambia los números de las
    tarjetas (las pruebas las crean con otros). Devuelve qué hizo: si cargó, qué proyectos y qué tarjetas no
    engancharon (no existen o su título no es el esperado)."""
    ids = ids or {}
    ahora = ahora or datetime.now(timezone.utc)

    def titulo_de(n: int) -> str | None:
        return bind.execute(sa.text("SELECT titulo FROM pizarra_escuadron WHERE id = :id"),
                            {"id": ids.get(n, n)}).scalar()

    puerta = titulo_de(PUERTA[0])
    if puerta is None or not puerta.startswith(PUERTA[1]):
        return {"cargado": False, "proyectos": [], "sin_enganchar": []}
    hecho: dict = {"cargado": True, "proyectos": [], "sin_enganchar": []}

    for orden, p in enumerate(PROYECTOS, start=1):
        pid = bind.execute(_INSERTAR_PROYECTO, {"clave": p["clave"], "titulo": p["titulo"], "detalle": p["detalle"],
                                                "orden": orden, "ahora": ahora}).scalar()
        if pid is None:
            continue  # Ya estaba: no se toca lo que alguien haya cambiado.
        hecho["proyectos"].append(p["clave"])

        def anotar(etapa_id, campo, antes, despues, motivo="", _pid=pid):
            bind.execute(_INSERTAR_HISTORIA, {"proyecto_id": _pid, "etapa_id": etapa_id, "ahora": ahora,
                                              "campo": campo, "antes": antes, "despues": despues, "motivo": motivo})

        anotar(None, "creado", None, p["titulo"])
        for e_orden, e in enumerate(p["etapas"], start=1):
            estado = e.get("estado", "en_fila")
            inicio, fin, pr = e.get("inicio_real"), e.get("fin_real"), e.get("pr")
            eid = bind.execute(_INSERTAR_ETAPA, {
                "proyecto_id": pid, "clave": e["clave"], "orden": e_orden, "titulo": e["titulo"],
                "nombre_corto": e["nombre_corto"], "estado": estado, "inicio_real": inicio[0] if inicio else None,
                "fin_real": fin[0] if fin else None, "esperando_a": e.get("esperando_a"),
                "pr": pr[0] if pr else None, "ahora": ahora}).scalar()
            anotar(eid, "creada", None, e["titulo"])
            if e.get("esperando_a"):
                anotar(eid, "esperando_a", None, e["esperando_a"])
            if estado != "en_fila":
                anotar(eid, "estado", "en_fila", estado, e.get("motivo_estado", ""))
            if inicio:
                anotar(eid, "inicio_real", None, inicio[0].isoformat(), inicio[1])
            if fin:
                anotar(eid, "fin_real", None, fin[0].isoformat(), fin[1])
            if pr:
                anotar(eid, "pr", None, pr[0], pr[1])
            enganchadas = []
            for n, empieza in e.get("tarjetas", []):
                titulo = titulo_de(n)
                if titulo is None or not titulo.startswith(empieza):
                    hecho["sin_enganchar"].append(n)
                    continue
                bind.execute(sa.text("INSERT INTO proyecto_etapa_tarjetas (etapa_id, tarjeta_id) VALUES (:e, :t) "
                                     "ON CONFLICT DO NOTHING"), {"e": eid, "t": ids.get(n, n)})
                enganchadas.append(ids.get(n, n))
            if enganchadas:
                anotar(eid, "tarjetas", None, ",".join(str(t) for t in sorted(enganchadas)))
    return hecho


def upgrade() -> None:
    precargar(op.get_bind())


def downgrade() -> None:
    # Lo que cargó esta migración (con sus etapas, tarjetas e historial, en cascada).
    op.get_bind().execute(sa.text("DELETE FROM proyectos WHERE clave IN :claves")
                          .bindparams(sa.bindparam("claves", expanding=True)),
                          {"claves": [p["clave"] for p in PROYECTOS]})
