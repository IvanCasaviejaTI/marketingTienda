"""Entregas por fases: la agencia (o el diseñador) sube versiones de una pieza
y quien corresponde las aprueba o las devuelve con correcciones (0067).

Pedido de Ivan (15/11/2026): "Una tarea tiene fase 1, fase 2, fase 3…; se
entrega, se aprueba o vuelve con correcciones, la agencia devuelve con las
correcciones aplicadas, puede volver otra vez, hasta que se aprueba". Como
las tarjetas de Trello con la agencia, pero adentro de la tarea de la acción.

Cómo se arma:

- `calendario_entregas`: que una tarea LLEVA entregas. Una fila por tarea, con
  el tipo de pieza, el pedido a la agencia (el brief, según el tipo) y la
  cadena ordenada de aprobadores. Lleva además un resumen (en qué fase va, a
  quién le toca) que se recalcula en cada cambio: es lo que leen el tablero,
  "Mis tareas" y el calendario sin recorrer todas las versiones.
- `calendario_fases`: "Boceto", "Arte final", "Adaptaciones"... en orden. Se
  trabaja una por vez: la siguiente arranca cuando se aprueba la anterior.
- `calendario_versiones`: cada ronda de una fase. Ronda 1, y si vuelve con
  cambios, ronda 2...
- `calendario_version_imagenes`: hasta 4 por versión, en la base (como los
  archivos de cenefas, ver cenefa_job.py), con su miniatura.
- `calendario_version_zips` (0081): el ZIP que vino con la ronda, tal cual lo
  mandó la agencia. Es el original de esa ronda (ver CalendarioVersionZip).
  Desde el 02/12/2026 (0096), con los archivos de adentro renombrados.
- `calendario_version_archivos` (0096): cada imagen, PDF o video de la ronda
  con el nombre que le puso la plataforma («Header (web) 1920x416.png»), el
  nombre con el que llegó, su medida, la pieza del pedido que es y su SKU.
- `calendario_marcas`: un pin numerado sobre un punto de una imagen, con su
  texto. Es un ítem que la agencia tilda cuando lo corrigió.
- `calendario_decisiones`: lo que decidió cada aprobador sobre una versión.

**Cuánto ocupa.** La base es Supabase gratis: 500 MB para TODA la plataforma,
y no se va a pagar más (15/11/2026). Por eso:

- Las imágenes se comprimen en el navegador antes de subir: lado mayor 1600
  px, JPEG 0,75, y una miniatura de 320 px. Medido el 15/11/2026 con
  imágenes de prueba: una gráfica plana (cenefa) pesó 46 KB, una foto de
  1600x1067 247 KB, y sus miniaturas 6 y 17 KB. Hasta 4 por versión y 2 MB
  como mucho cada una (lo controla el servidor).
- Las imágenes NO se borran (Ivan, 19/11/2026): son el histórico de piezas.
  Hasta ese día una purga vaciaba los bytes a los 30 días de terminada la
  acción (120 la versión final); las que alcanzó a vaciar quedaron con
  `purgada_at`. Más adelante las imágenes van a vivir en SharePoint.
- Antes de guardar, el freno general (app/services/espacio.py): si la base
  pasa de BASE_TOPE_MB (400), la subida se rechaza.
- El ZIP original (19/11/2026) pesa mucho más que las imágenes (hasta 40 MB):
  tiene su propio tope, ZIP_TOPE_MB (100), entre todos los guardados, y
  además tiene que entrar en el de la base. Así los ZIP no pasan nunca de
  esos 100 MB y el resto de la base queda para las imágenes y lo demás. Si no
  entra, la entrega se hace igual sin el ZIP y la ficha lo dice. No se borra
  nada para hacer lugar.

Con un uso razonable de Tienda Inglesa —25 tareas con entregas por mes, 2
fases, 1,5 rondas por fase y 1,5 imágenes por versión— son unas 110 imágenes
por mes: entre 6 MB (si fueran todas gráficas planas) y 30 MB (todas fotos),
unos 18 MB con una mezcla normal. Como todo vence, lo guardado NO crece con
el tiempo: en régimen quedan unos 3,5 meses de subidas (las no finales viven
~2,5 meses desde que se suben, la final ~5,5), o sea entre 20 y 100 MB, unos
60 con la mezcla normal. Si el uso se duplica, el doble; el freno de 400 MB
cuida que nunca le quite lugar al resto.
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CalendarioEntrega(Base):
    """Que una tarea lleva entregas, con qué se le pide a la agencia y quiénes
    aprueban. Quien entrega es el responsable de la tarea (`asignado_a_id`)."""

    __tablename__ = "calendario_entregas"

    tarea_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_tareas.id", ondelete="CASCADE"), primary_key=True
    )
    # 'cenefa' | 'mailing' | 'banner' | 'redes' | 'otro'
    tipo_pieza: Mapped[str] = mapped_column(String(20), nullable=False)
    # El pedido a la agencia: los campos del formulario de su tipo de pieza
    # (ver CAMPOS_DEL_BRIEF en app/services/entregas.py).
    brief: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Ids de usuario, en el orden en que aprueban (promo → marca → comercial).
    # Una lista y no una tabla, como los destinatarios de un aviso: se lee
    # siempre entera y nadie consulta "las cadenas de tal persona" (eso sale
    # del resumen de abajo).
    aprobadores: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    # El resumen. Se recalcula en cada cambio (ver `recalcular`), en la misma
    # transacción: 'produccion' (le toca a la agencia, ronda nueva), 'revision'
    # (hay una versión esperando a un aprobador), 'cambios' (volvió con
    # correcciones: le toca a la agencia) o 'aprobada' (todas las fases).
    momento: Mapped[str] = mapped_column(String(20), nullable=False, default="produccion")
    fase_actual_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # La última ronda de la fase actual (0 = todavía no se entregó nada).
    ronda: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # A quién le toca decidir, cuando hay una versión en revisión.
    aprobador_de_turno_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    creado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # El tablero de tarjetas (0070), estilo Trello: Ingresado, En proceso,
    # Esperando feedback, Finalizado y Archivado. La columna sale del momento
    # (ver entregas.columna_de) y de estas fechas, que son lo único que el
    # momento no dice:
    # - cuándo la arrancó quien entrega (Ingresado → En proceso). También se
    #   pone sola con la primera entrega.
    iniciada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # - cuándo quedó aprobada la última fase (Finalizado). Se vacía si vuelve
    #   a haber algo para entregar (le agregaron una fase).
    finalizada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # - cuándo pasó a Archivado: a mano, o sola a los ARCHIVAR_TARJETAS_DIAS
    #   de finalizada (entonces `archivada_por_id` queda en null).
    archivada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archivada_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # - cuándo alguien la sacó del archivo a mano: los días para que se
    #   archive sola vuelven a contar desde ahí (si no, se volvería a
    #   archivar en el acto).
    desarchivada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # - la columna a la que la llevó alguien del equipo a mano (0075, "libre,
    #   como Trello"): Ingresado, En proceso o Esperando feedback. Manda sobre
    #   la que dicen las entregas hasta que pasa algo de verdad (una entrega,
    #   una decisión). Finalizado a mano no va acá: es darla por aprobada.
    columna_manual: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Si cada archivo que se entrega lleva el SKU del producto (0096, Ivan,
    # 02/12/2026: «si son una tarea de destacados, OBLIGADAMENTE DEBEN PONER EL
    # SKU»). Las de Destacados lo piden siempre (lo dice el tipo); esto es para
    # marcar a mano cualquier otra desde «Editar». Ver reglas.requiere_sku.
    pide_sku: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )


class CalendarioFase(Base):
    """Una fase de la tarea. Se trabaja una por vez y en orden."""

    __tablename__ = "calendario_fases"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tarea_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_tareas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    orden: Mapped[int] = mapped_column(Integer, nullable=False)
    nombre: Mapped[str] = mapped_column(String(80), nullable=False)
    # 'pendiente' | 'en-curso' | 'aprobada'
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    aprobada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Si la fase la abrió una devolución (0072): lo que hay que cambiar y
    # quién lo pidió. Pedido de Ivan (17/11/2026): después de aprobada, la
    # pieza se tiene que poder volver para atrás con un texto, y cada vuelta
    # suma una fase más, sin tope. Hasta el 26/11/2026 se llamaban «Entrega 2»,
    # «Entrega 3»...; desde ese día, «Reabierta el 26/11» (sin números: la
    # pantalla muestra el motivo con la fecha y no la fase).
    motivo: Mapped[str | None] = mapped_column(Text, nullable=True)
    abierta_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CalendarioVersion(Base):
    """Una ronda de una fase: lo que subió quien entrega, y cómo terminó."""

    __tablename__ = "calendario_versiones"
    __table_args__ = (UniqueConstraint("fase_id", "ronda", name="uq_calendario_versiones_fase_ronda"),)

    # Lo genera el front (ve-...): si la subida se corta y se reintenta, no
    # quedan dos versiones iguales.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    fase_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_fases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Repetido de la fase, para las consultas por tarea.
    tarea_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_tareas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ronda: Mapped[int] = mapped_column(Integer, nullable=False)
    subida_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    # El original en WeTransfer, Smash... Solo http/https. Desde el 19/11/2026
    # la IA intenta bajarlo en segundo plano (app/services/materiales.py).
    link: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    # Las marcas que quien entrega dice que corrigió en esta ronda (ids).
    corregidas: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # 'revision' | 'aprobada' | 'cambios'
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="revision")
    decidida_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Las piezas del pedido que no venían en la ronda (0087, 21/11/2026): la
    # lista de nombres ("Header (mobile)", "Checkout") que vio la plataforma
    # por las medidas, y lo que escribió quien entrega en «¿Por qué no va
    # todo?» ("Es el KV, para aprobarlo antes"). La lista vacía: se midió y
    # no faltaba nada. NULL: no se pudo medir (un ZIP que el navegador no
    # lee, un PDF), o es de antes del 26/11/2026; no se sabe (H-035: hasta
    # ahí NULL era también "no faltaba nada"). Lo ven quien aprueba y la
    # agencia. `none_as_null`: un None se guarda como NULL de la base y no
    # como el `null` de JSON.
    faltan: Mapped[list | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    por_que_faltan: Mapped[str | None] = mapped_column(Text, nullable=True)


class CalendarioVersionImagen(Base):
    """Una imagen de una versión. Los bytes van `deferred`: listar imágenes no
    los trae, solo pedir una."""

    __tablename__ = "calendario_version_imagenes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_versiones.id", ondelete="CASCADE"), nullable=False, index=True
    )
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 'image/jpeg' | 'image/png' | 'image/webp'
    tipo_mime: Mapped[str] = mapped_column(String(20), nullable=False)
    # La imagen grande y su miniatura. NULL solo en las que la purga de antes
    # del 19/11/2026 alcanzó a vaciar (ver purgada_at); hoy no se borran.
    datos: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    tipo_mime_miniatura: Mapped[str] = mapped_column(String(20), nullable=False, default="image/jpeg")
    miniatura: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    # Lo que pesa la grande, para medir cuánto ocupan las entregas.
    tamano: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    purgada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # El archivo del envío del que es esta imagen (0096): una suelta, una
    # imagen del ZIP o una página de un PDF (varias páginas, el mismo
    # archivo). NULL en las de antes del 02/12/2026.
    archivo_id: Mapped[str | None] = mapped_column(
        ForeignKey("calendario_version_archivos.id", ondelete="SET NULL"), nullable=True, index=True
    )


class CalendarioVersionArchivo(Base):
    """Cada archivo de un envío, con el nombre que le puso la plataforma (0096).

    Pedido de Ivan (02/12/2026): «al momento en el que Publicis sube los
    archivos, los nombres de los archivos deben ser descriptivos realmente de
    lo que son esos banners: automáticamente tenés que crearle las medidas,
    asignarlo al tamaño que dé y ponerle el nombre del tipo de banner»; y en
    las tarjetas de Destacados, el SKU de cada producto, obligatorio.

    Una fila por imagen, PDF o video del envío, suelta o adentro del ZIP (lo
    demás del ZIP, como las fuentes, no se nombra), en el orden del envío:
    primero las sueltas, después las del ZIP por su lugar en el índice. Una
    tabla y no columnas en las imágenes: un archivo del ZIP puede no tener
    imagen en la ronda (pasan hasta 4) o tener varias (las páginas de un PDF),
    y la tarjeta los lista todos. Los envíos de antes no tienen filas: la
    tarjeta los muestra como antes. El nombre lo arma
    app/services/nombres_de_archivos.py con las medidas que tomó el servidor."""

    __tablename__ = "calendario_version_archivos"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_versiones.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Repetido de la versión, como en las marcas: una tarjeta borrada se los lleva.
    tarea_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_tareas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # 'suelta' | 'zip'
    origen: Mapped[str] = mapped_column(String(10), nullable=False)
    # Su lugar en el índice del ZIP (el mismo de `zipYaSubidas`); NULL si es suelta.
    indice_zip: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 'imagen' | 'pdf' | 'video'
    clase: Mapped[str] = mapped_column(String(10), nullable=False)
    # El nombre nuevo («Header (web) 1920x416.png»; en el ZIP, con su carpeta)
    # y el nombre con el que llegó («Artboard 3 copy.png»).
    nombre: Mapped[str] = mapped_column(Text, nullable=False)
    nombre_original: Mapped[str] = mapped_column(Text, nullable=False)
    # El tamaño ORIGINAL, en px; NULL si no se pudo medir (un PDF, un video,
    # una imagen con contraseña).
    ancho: Mapped[int | None] = mapped_column(Integer, nullable=True)
    alto: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # La pieza del pedido que es («Header (web)»); NULL si no es de ninguna.
    pieza: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Si es de alguna medida del pedido: False avisa a quien revisa; NULL si
    # el pedido no tiene piezas con medida (no se puede saber).
    coincide: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # El SKU del producto (Destacados), solo números, con los ceros de adelante.
    sku: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Lo que pesa el ORIGINAL, en bytes, y su tipo («image/png»,
    # «image/svg+xml», «application/pdf») (0141, Ivan, 31/12/2026: «tenemos que
    # ver la información del archivo: si es JPG, PNG, SVG, cuánto mide, cuánto
    # pesa (…) muchas veces eso llega mal»). De una suelta, el peso lo dice el
    # navegador (el servidor recibe la imagen achicada, no el original) y el
    # tipo sale de su cabecera si es JPG, PNG o WebP; si no, el que dice el
    # navegador y, si tampoco, el de la extensión. Del ZIP, el peso que declara
    # su índice y el tipo real (si se pudo leer) o el de la extensión. NULL en
    # los de antes del 31/12/2026: la tarjeta muestra «—».
    peso: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    tipo_mime: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # La historia de cada pieza (0142, Ivan, 31/12/2026: «la agencia puede
    # sustituir los que estaban mal, pero manteniendo siempre el histórico»).
    # `anterior_id`: el archivo del envío anterior que este sigue: el que
    # reemplaza o, si es arrastrado, el mismo de antes. NULL en el primero de
    # cada pieza y en los de antes del 31/12/2026.
    anterior_id: Mapped[str | None] = mapped_column(
        ForeignKey("calendario_version_archivos.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Arrastrado (0142): no se volvió a mandar, viene aprobado de un envío
    # anterior («Lo que estaba bien se sigue arrastrando en los siguientes
    # envíos»). No tiene imágenes propias: son las del original (siguiendo
    # `anterior_id` hasta el que no es arrastrado). Ver app/services/veredictos.py.
    arrastrado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # El ORIGINAL de una suelta (0143, lo aprobado al Drive, 31/12/2026): el navegador lo manda al entregar y va
    # al Drive del almacén; acá queda la referencia (app/services/almacen.py) o, si el Drive no anduvo, los bytes
    # (con el tope de los ZIP). NULL en las del ZIP (su original es el ZIP), en las de antes y si no llegó.
    # `deferred`: listar archivos no lo trae.
    original: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)


class CalendarioVeredicto(Base):
    """Lo que se dijo de UN archivo de un envío al revisarlo (0142).

    Ivan (31/12/2026): «Aprobar por imagen y no tanto por tarea entregada: ir
    dejándolas como aprobadas o en verde, y después hacer clic en avanzar o en
    pedir cambios, y que a la agencia le llegue lo que estaba bien y lo que
    estaba mal». 'aprobada' o 'cambios', con el comentario para ese archivo
    (lo ve la agencia; las marcas van aparte, sobre sus imágenes).

    Una fila por archivo y por decisión: con una cadena de aprobadores cada uno
    deja las suyas, y lo que vale es la última (`id` más alto). La de un
    archivo arrastrado nace con el envío nuevo y sin decisión (`decision_id`
    NULL): «venía aprobada». Un envío revisado de la forma de antes (sin
    veredictos) no tiene filas acá."""

    __tablename__ = "calendario_veredictos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_versiones.id", ondelete="CASCADE"), nullable=False, index=True
    )
    archivo_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_version_archivos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    decision_id: Mapped[int | None] = mapped_column(
        ForeignKey("calendario_decisiones.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # 'aprobada' | 'cambios'
    veredicto: Mapped[str] = mapped_column(String(10), nullable=False)
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    decidido_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CalendarioVersionZip(Base):
    """El ZIP que entregó la agencia con una ronda, tal cual lo mandó (0081).

    Pedido de Ivan (19/11/2026): "no es más fácil guardar el zip en vez de
    guardar las imágenes? (…) cuando lo subís deberías de subir la carpeta
    comprimida, no los archivos sueltos, porque pesan más". Es el original de
    esa ronda: se baja desde la ficha («Bajar el ZIP»), con las mismas reglas
    de quién ve qué que las imágenes de la versión, y es lo que más adelante
    se va a subir a SharePoint (el histórico de piezas, por año). Las
    imágenes de la ronda (1600 px) se siguen guardando aparte: son las que
    se miran y se marcan.

    Una fila por versión (la clave es la versión), con lo que hace falta para
    encontrarlo y subirlo: el nombre del archivo, lo que pesa y la fecha. Los
    bytes van `deferred`: listar no los trae.

    Si al entregar no había lugar (el tope de los ZIP, ZIP_TOPE_MB, o el de
    la base: app/services/espacio.py), la entrega se hace igual y la fila
    queda SIN los bytes (`datos` en NULL):
    así la ficha dice que el ZIP no se guardó y por qué. Nunca se borra nada
    para hacerle lugar. Las claves son ON DELETE CASCADE, pero una tarea (o
    una acción) con algo entregado no se deja borrar: ver
    `_exigir_que_no_haya_entregas` en las rutas del calendario (H-001)."""

    __tablename__ = "calendario_version_zips"

    version_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_versiones.id", ondelete="CASCADE"), primary_key=True
    )
    # El nombre con el que se baja. Desde el 02/12/2026 (0096) lo pone la
    # plataforma: «<Acción> - <Tipo> - dd-mm-aaaa.zip» («Ciberlunes - Banners -
    # 02-12-2026.zip»); antes era el que le puso la agencia («piezas
    # navidad.zip»), sin la carpeta.
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    # Lo que pesa, en bytes (aunque no se haya guardado: es lo que se mandó).
    tamano: Mapped[int] = mapped_column(Integer, nullable=False)
    # El ZIP entero. NULL si no se guardó porque no había lugar. Desde el
    # 02/12/2026, con los archivos de adentro ya renombrados (ver
    # materiales.renombrar_zip y CalendarioVersionArchivo).
    datos: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # El nombre con el que lo subió la agencia (0096); NULL en los de antes.
    nombre_original: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Si los archivos de adentro quedaron con los nombres de la plataforma
    # (0096): True si se cambió alguno; False si hacía falta renombrar y no se
    # pudo (con contraseña, o un formato raro): se guardó como vino y la
    # tarjeta lo dice. NULL si no había nada que cambiar (solo PDF sin SKU,
    # nada que se pudiera medir) y en los de antes.
    renombrado: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class CalendarioMarca(Base):
    """Un pin numerado sobre un punto de una imagen, con lo que hay que
    cambiar. `x` e `y` van de 0 a 1 (relativos al ancho y al alto), así el pin
    cae en el mismo lugar se vea la imagen del tamaño que se vea.

    'cambio' sale de "Pedir cambios": la agencia lo tilda al reentregar.
    'ajuste' salía de "Aprobado con cambios" (la versión quedaba aprobada y
    esto anotado para el archivo final): esa decisión se sacó el 19/11/2026 y
    ya no se crean marcas de este tipo. Las que hay quedan como historia (no
    hace falta migrar nada: la columna es un texto)."""

    __tablename__ = "calendario_marcas"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_versiones.id", ondelete="CASCADE"), nullable=False, index=True
    )
    imagen_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_version_imagenes.id", ondelete="CASCADE"), nullable=False
    )
    # Repetido, para "lo que falta corregir de esta tarea" en una consulta.
    tarea_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_tareas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # El número que se ve en el pin, dentro de su versión (1, 2, 3...).
    numero: Mapped[int] = mapped_column(Integer, nullable=False)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    # 'cambio' (las nuevas, siempre) | 'ajuste' (solo las de antes del 19/11/2026)
    tipo: Mapped[str] = mapped_column(String(10), nullable=False, default="cambio")
    autor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    corregida: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # La versión en la que la agencia dijo que la corrigió (null en las
    # viejas que se tildaron sueltas, cuando existían los ajustes).
    corregida_en_version_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    corregida_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CalendarioDecision(Base):
    """Lo que decidió un aprobador sobre una versión. Una por lugar de la
    cadena: `aprobador_id` es a quién le tocaba, `decidido_por_id` quién la
    tomó (el mismo, o alguien con `calendario.tareas` como respaldo)."""

    __tablename__ = "calendario_decisiones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_versiones.id", ondelete="CASCADE"), nullable=False, index=True
    )
    aprobador_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decidido_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # El lugar en la cadena cuando se decidió (0 = el primero).
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 'aprobada' | 'cambios'. Las de antes del 19/11/2026 pueden ser
    # 'aprobada-con-cambios': se leen como aprobadas (ver reglas.APRUEBAN).
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    # Lo que ve la agencia: el comentario y las marcas son justamente para ella.
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Una nota SOLO para el equipo (0069), como los comentarios internos de
    # Basecamp: "ojo que comercial todavía no confirmó el precio". Una cuenta
    # externa nunca la recibe, ni en la tarea ni en los avisos.
    nota_interna: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CalendarioComentario(Base):
    """Un comentario en una tarjeta del tablero (0073).

    Pedido de Ivan (17/11/2026): "en las tarjetas de los tableros deberíamos
    tener una opción de poner comentario como tiene Trello en un costado, para
    así poder explicar cambios y cosas así". Los ve y los escribe cualquiera
    que ve la tarjeta: el equipo de Tienda y el tablero (la agencia) al que va.
    """

    __tablename__ = "calendario_comentarios"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tarea_id: Mapped[str] = mapped_column(
        ForeignKey("calendario_tareas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    autor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    # Responder y mencionar con @ (0095, Ivan, 01/12/2026: «le falta la opción
    # de poder responder a los comentarios y eso arrobe a la persona
    # respondida, y la opción de poder arrobar también debe de estar»).
    # A qué comentario de la misma tarjeta responde; NULL si no responde a
    # ninguno (y en los de antes).
    respuesta_a_id: Mapped[str | None] = mapped_column(
        ForeignKey("calendario_comentarios.id", ondelete="SET NULL"), nullable=True
    )
    # Los ids de las personas mencionadas que el servidor dio por buenas (las
    # que ven la tarjeta: ver menciones_validas en app/services/entregas.py).
    # Una lista, como los aprobadores: se lee siempre con el comentario.
    menciones: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
