"""Clientes VIP (0091): el resumen por cliente y por mes, y lo que se calcula
con él. Qué es cada tabla, en migrations/versions/0091_clientes_vip.py; cómo
se usa, en app/services/clientes_vip.py.

Los datos son confidenciales: viven solo acá, en la base, y los ve quien tiene
`clientes_vip.view`. Nunca en el repo ni en los mails más que en resumen.
"""
from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, SmallInteger, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class VipCarga(Base):
    __tablename__ = "vip_cargas"

    id: Mapped[int] = mapped_column(primary_key=True)
    archivo: Mapped[str] = mapped_column(String(255), nullable=False)
    meses: Mapped[list] = mapped_column(JSON, nullable=False)
    filas_archivo: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    filas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clientes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    venta: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # cargando → lista. Una que quedó "cargando" se cortó a la mitad.
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="cargando")
    subido_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    terminada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VipClienteMes(Base):
    __tablename__ = "vip_cliente_mes"

    id_cliente: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    mes: Mapped[date] = mapped_column(Date, primary_key=True)  # el día 1 del mes
    venta: Mapped[int] = mapped_column(Integer, nullable=False)
    margen: Mapped[int] = mapped_column(Integer, nullable=False)
    unidades: Mapped[int] = mapped_column(Integer, nullable=False)
    tickets: Mapped[int] = mapped_column(Integer, nullable=False)
    dias: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    venta_ecommerce: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    venta_smart: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    venta_marca_propia: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sucursal: Mapped[str | None] = mapped_column(String(80), nullable=True)  # donde más compró
    # Las 3 categorías donde más compró: "Almacén=4523;Bebidas=1200;Lácteos=800"
    categorias: Mapped[str | None] = mapped_column(String(240), nullable=True)
    carga_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # Ecosistema, etapa 4 (0140): la venta de las líneas con promoción y su descuento. NULL: el archivo de ese mes no
    # los trae («Acá va»). Diferidas: `select(VipClienteMes)` no las pide (así lo de antes anda mientras la 0140 corre al
    # publicar); se leen solo con su consulta, en app/services/clientes_vip_promo.py.
    venta_promo: Mapped[int | None] = mapped_column(Integer, nullable=True, deferred=True)
    descuento: Mapped[int | None] = mapped_column(Integer, nullable=True, deferred=True)


class VipMesDimension(Base):
    __tablename__ = "vip_mes_dimension"

    mes: Mapped[date] = mapped_column(Date, primary_key=True)
    dimension: Mapped[str] = mapped_column(String(20), primary_key=True)  # categoria | sucursal | canal | marca_propia
    valor: Mapped[str] = mapped_column(String(120), primary_key=True)
    venta: Mapped[int] = mapped_column(BigInteger, nullable=False)
    margen: Mapped[int] = mapped_column(BigInteger, nullable=False)
    unidades: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tickets: Mapped[int] = mapped_column(Integer, nullable=False)
    clientes: Mapped[int] = mapped_column(Integer, nullable=False)


class VipCliente(Base):
    __tablename__ = "vip_clientes"

    id_cliente: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    segmento: Mapped[str] = mapped_column(String(20), nullable=False)
    riesgo: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 0 a 100
    venta_esperada: Mapped[int] = mapped_column(Integer, nullable=False)  # el mes que viene
    venta_12m: Mapped[int] = mapped_column(BigInteger, nullable=False)
    venta_3m: Mapped[int] = mapped_column(Integer, nullable=False)
    venta_3m_antes: Mapped[int] = mapped_column(Integer, nullable=False)
    margen_12m: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tickets_12m: Mapped[int] = mapped_column(Integer, nullable=False)
    meses_con_compra: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    ultimo_mes: Mapped[date | None] = mapped_column(Date, nullable=True)
    sucursal: Mapped[str | None] = mapped_column(String(80), nullable=True)
    categoria: Mapped[str | None] = mapped_column(String(120), nullable=True)
    parte_ecommerce: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)  # % de su venta


class VipInforme(Base):
    __tablename__ = "vip_informes"

    id: Mapped[int] = mapped_column(primary_key=True)
    carga_id: Mapped[int | None] = mapped_column(ForeignKey("vip_cargas.id", ondelete="SET NULL"), nullable=True)
    mes: Mapped[date] = mapped_column(Date, nullable=False)  # el último mes con datos
    analisis: Mapped[str] = mapped_column(Text, nullable=False)  # Markdown
    prediccion: Mapped[dict] = mapped_column(JSON, nullable=False)
    con_ia: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    enviado_a: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    autor: Mapped[str] = mapped_column(String(60), nullable=False, default="la plataforma")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VipDetalle(Base):
    """El detalle que arma el navegador al cargar, comprimido, para Valentina
    (0092): cliente×mes×categoría, cliente×subcategoría (con los meses en que
    la compró), producto×mes y el catálogo de productos. Cada tabla va en
    partes; cada parte es un gzip completo, así que pegadas en orden forman un
    gzip válido. No se consulta desde la plataforma: se baja entero."""
    __tablename__ = "vip_detalle"

    id: Mapped[int] = mapped_column(primary_key=True)
    carga_id: Mapped[int] = mapped_column(ForeignKey("vip_cargas.id", ondelete="CASCADE"), nullable=False, index=True)
    nombre: Mapped[str] = mapped_column(String(40), nullable=False)
    parte: Mapped[int] = mapped_column(Integer, nullable=False)
    filas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    datos: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VipClienteValentina(Base):
    """Lo que Valentina ve y predice de cada cliente (0092), publicado desde la
    nube después de cada análisis. Se muestra en la ficha del cliente."""
    __tablename__ = "vip_cliente_valentina"

    id_cliente: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    mes: Mapped[date] = mapped_column(Date, nullable=False)  # el último mes que analizó
    riesgo_abandono: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0 a 1
    proxima_categoria: Mapped[str | None] = mapped_column(String(120), nullable=True)
    probabilidad_proxima: Mapped[float | None] = mapped_column(Float, nullable=True)
    potencial_mensual: Mapped[int | None] = mapped_column(Integer, nullable=True)  # pesos/mes que podría sumar
    descubrio: Mapped[str | None] = mapped_column(String(400), nullable=True)
    dejo: Mapped[str | None] = mapped_column(String(400), nullable=True)
    frecuencia: Mapped[str | None] = mapped_column(String(240), nullable=True)
    mix: Mapped[str | None] = mapped_column(String(400), nullable=True)
    accion: Mapped[str | None] = mapped_column(String(400), nullable=True)
    actualizado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class VipGestionGuardada(Base):
    """El informe del mes para la gerencia ya armado (0120), en el JSON que
    manda la API, para no volver a armarlo mientras no cambien los datos
    (`version`, ver app/services/clientes_vip_gestion.py). Es un derivado de
    las tablas de arriba: igual de confidencial. El de un grupo del filtro
    general (etapa 3) va aparte: VipGestionFiltrada."""
    __tablename__ = "vip_gestion_guardada"

    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    mes: Mapped[date] = mapped_column(Date, primary_key=True)
    cuerpo: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class VipGestionFiltrada(Base):
    """El informe de un grupo del filtro general ya armado (0123, etapa 3), por
    versión, mes y filtro (su clave canónica). En su propia tabla, así
    vip_gestion_guardada queda como en la etapa 2. Igual de confidencial."""
    __tablename__ = "vip_gestion_filtrada"

    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    mes: Mapped[date] = mapped_column(Date, primary_key=True)
    filtro: Mapped[str] = mapped_column(String(200), primary_key=True)
    cuerpo: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class VipDia(Base):
    """La venta VIP de cada día (0121): los totales del día, sin clientes, para
    medir los eventos del Calendario (ver app/services/clientes_vip_gestion.py,
    `medir_eventos`). La carga los rehace para los meses que trae."""
    __tablename__ = "vip_dia"

    fecha: Mapped[date] = mapped_column(Date, primary_key=True)
    venta: Mapped[int] = mapped_column(BigInteger, nullable=False)
    margen: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tickets: Mapped[int] = mapped_column(Integer, nullable=False)
    # Clientes distintos que compraron ese día.
    clientes: Mapped[int] = mapped_column(Integer, nullable=False)


class VipDiaCategoria(Base):
    """La venta VIP de cada día y categoría (0121), sin clientes: para los
    eventos de una categoría («FyV 30%»). `tickets`: las compras que la incluyeron."""
    __tablename__ = "vip_dia_categoria"

    fecha: Mapped[date] = mapped_column(Date, primary_key=True)
    categoria: Mapped[str] = mapped_column(String(120), primary_key=True)
    venta: Mapped[int] = mapped_column(BigInteger, nullable=False)
    margen: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tickets: Mapped[int] = mapped_column(Integer, nullable=False)


class VipResumen(Base):
    """Lo que arma el trabajo de la etapa 2 (0122) con el detalle de las cargas, ya en gzip: el informe de cada
    mes (`informe:AAAA-MM`), el corte de cada mes para bajar a artículo (`articulos:AAAA-MM`), el catálogo de
    cada categoría (`catalogo:<clave>`), el diccionario de categorías y subcategorías y la calidad de la corrida.
    Todo agregado: sin ningún id de cliente. Ver app/services/vip_resumenes/."""
    __tablename__ = "vip_resumen"

    clave: Mapped[str] = mapped_column(String(200), primary_key=True)
    mes: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    bloque: Mapped[str] = mapped_column(String(20), nullable=False)
    datos: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)  # siempre gzip
    huella: Mapped[str] = mapped_column(String(16), nullable=False)
    version: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    corrida_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VipResumenCorrida(Base):
    """Cada vez que se arman los resúmenes de la etapa 2 (0122): cuándo, por qué, cómo terminó, cuánto tardó y
    cuánta memoria usó. Sin datos de clientes. Se guardan las últimas 100."""
    __tablename__ = "vip_resumen_corridas"

    id: Mapped[int] = mapped_column(primary_key=True)
    huella: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # pendiente → corriendo → lista | al_dia | cortada | fallo
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    motivo: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    intento: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    cortes: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    meses: Mapped[list | None] = mapped_column(JSON, nullable=True)
    pedido_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    pedida_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    empezo_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    termino_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    segundos: Mapped[float | None] = mapped_column(Float, nullable=True)
    cpu_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    pico_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    codigo: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    error: Mapped[str | None] = mapped_column(String(400), nullable=True)


class VipClientePerfil(Base):
    """Cómo estaba cada cliente VIP en un mes (0123, etapa 3): una fila por mes con un gzip (los ids ordenados y,
    de cada uno, la sucursal principal, el canal principal, el estado, el quintil de gasto, el tipo, la parte
    online y la venta de 12 meses; ver app/services/vip_resumenes/perfil.py). Lo arma el trabajo de la etapa 2 y
    lo usa el filtro general. Tiene ids: por eso no va en vip_resumen, que es todo agregado."""
    __tablename__ = "vip_cliente_perfil"

    mes: Mapped[date] = mapped_column(Date, primary_key=True)
    datos: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)  # siempre gzip
    huella: Mapped[str] = mapped_column(String(16), nullable=False)    # la del informe del mes
    version: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    corrida_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clientes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VipAccion(Base):
    """Una acción de Fidelidad a un grupo, con su grupo de control (0124, etapa 4): qué se hizo, quién la registró y
    la lista congelada al registrar (gzip en el formato de la etapa 3: los ids ordenados y, de cada uno, si es de
    control). Tiene ids: va en su propia tabla, con seguridad por fila. El estado se deduce: anulada si tiene
    anulada_at, medida si tiene resultado y, si no, esperando el mes. Ver app/services/clientes_vip_acciones.py."""
    __tablename__ = "vip_acciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    que: Mapped[str] = mapped_column(String(600), nullable=False)       # qué se mandó o qué se ofreció
    canal: Mapped[str] = mapped_column(String(12), nullable=False)      # mail | sms | llamada | cupon | otro
    desde: Mapped[date] = mapped_column(Date, nullable=False)
    hasta: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    grupo_clave: Mapped[str] = mapped_column(String(140), nullable=False)
    filtro: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    grupo_nombre: Mapped[str] = mapped_column(String(240), nullable=False)
    mes_grupo: Mapped[date | None] = mapped_column(Date, nullable=True)
    usado: Mapped[dict] = mapped_column(JSON, nullable=False)
    control_clave: Mapped[str] = mapped_column(String(260), nullable=False)
    lista: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)  # siempre gzip
    huella_lista: Mapped[str] = mapped_column(String(16), nullable=False)
    recibieron: Mapped[int] = mapped_column(Integer, nullable=False)
    control: Mapped[int] = mapped_column(Integer, nullable=False)
    creada_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    creada_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    editada_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    editada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    anulada_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    anulada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motivo_anulacion: Mapped[str | None] = mapped_column(String(300), nullable=True)


class VipAccionResultado(Base):
    """El resultado de una acción medida (0124, etapa 4): solo promedios y totales por grupo, nunca un id. `huella`:
    la versión del método, la carga de cada mes usado y el perfil de los meses del riesgo (si cambia, se mide de
    nuevo)."""
    __tablename__ = "vip_accion_resultados"

    accion_id: Mapped[int] = mapped_column(ForeignKey("vip_acciones.id", ondelete="CASCADE"), primary_key=True)
    mes: Mapped[date] = mapped_column(Date, nullable=False)  # el mes siguiente al fin: cierra la medición
    datos: Mapped[dict] = mapped_column(JSON, nullable=False)
    huella: Mapped[str] = mapped_column(String(32), nullable=False)
    con_riesgo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    medida_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------------------
# La etapa 5 (0130): días y canal, margen por artículo, oportunidades, ofertas, escenarios y estados
# ---------------------------------------------------------------------------

class VipDiaCanal(Base):
    """La venta VIP de cada día y canal (0130), sin clientes: el día de la semana de cada canal. La carga la rehace
    para los meses que trae (como vip_dia)."""
    __tablename__ = "vip_dia_canal"

    fecha: Mapped[date] = mapped_column(Date, primary_key=True)
    canal: Mapped[str] = mapped_column(String(20), primary_key=True)  # Tienda Inglesa | E-commerce | Smart | Sin clasificar
    venta: Mapped[int] = mapped_column(BigInteger, nullable=False)
    margen: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tickets: Mapped[int] = mapped_column(Integer, nullable=False)


class VipClienteOportunidad(Base):
    """Lo que se le puede ofrecer a cada cliente en un mes (0130, etapa 5): un gzip en el formato de la etapa 3 (tipo
    «oportunidad», ver app/services/vip_resumenes/oportunidad.py) con los ids ordenados, las 2 ofertas, la brecha con sus
    parecidos, el techo estimado y lo que compra de menos. Tiene ids: va en su propia tabla, con seguridad por fila."""
    __tablename__ = "vip_cliente_oportunidad"

    mes: Mapped[date] = mapped_column(Date, primary_key=True)
    datos: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)  # siempre gzip
    huella: Mapped[str] = mapped_column(String(16), nullable=False)
    version: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    corrida_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clientes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VipCargaExterna(Base):
    """Una carga de un dato que no viene en el archivo del mes (0130): el costo por artículo y mes («costos») o el
    gasto total del cliente contando lo de afuera («billetera», por cliente o por segmento), con su fuente. Va aparte de
    vip_cargas: el plan, el tablero y la huella leen esa. cargando → lista → (anulada)."""
    __tablename__ = "vip_cargas_externas"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(12), nullable=False)       # costos | billetera
    alcance: Mapped[str] = mapped_column(String(12), nullable=False)    # articulo | cliente | segmento
    archivo: Mapped[str] = mapped_column(String(255), nullable=False)
    fuente: Mapped[str] = mapped_column(String(160), nullable=False)
    meses: Mapped[list] = mapped_column(JSON, nullable=False)           # los meses (costos) o el período (billetera)
    filas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Las tandas subidas y la huella de todas (la de la anterior con la de cada tanda): terminar no relee nada.
    tandas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    huella: Mapped[str | None] = mapped_column(String(64), nullable=True)
    estado: Mapped[str] = mapped_column(String(12), nullable=False, default="cargando")
    subido_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    terminada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    anulada_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    anulada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motivo: Mapped[str | None] = mapped_column(String(300), nullable=True)


class VipCostoMes(Base):
    """El costo unitario de cada artículo en un mes (0130), de una tanda de una carga de costos: un gzip de
    «sku;costo_unitario» por mes y tanda. Lo lee solo el trabajo aparte (todas las tandas del mes, en orden). Manda la
    carga «lista» más nueva de cada mes; quedan las 2 últimas."""
    __tablename__ = "vip_costo_mes"

    mes: Mapped[date] = mapped_column(Date, primary_key=True)
    carga_id: Mapped[int] = mapped_column(ForeignKey("vip_cargas_externas.id", ondelete="CASCADE"), primary_key=True)
    parte: Mapped[int] = mapped_column(Integer, primary_key=True)
    datos: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    filas: Mapped[int] = mapped_column(Integer, nullable=False)
    bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VipBilleteraCliente(Base):
    """El gasto mensual total de un cliente contando lo que gasta afuera (0130), de una fuente externa, por período y
    carga (cada tanda se escribe con su carga; se lee solo la de una carga «lista»). Tiene ids: seguridad por fila."""
    __tablename__ = "vip_billetera_cliente"

    periodo: Mapped[date] = mapped_column(Date, primary_key=True)
    id_cliente: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    carga_id: Mapped[int] = mapped_column(ForeignKey("vip_cargas_externas.id", ondelete="CASCADE"), primary_key=True)
    gasto_mensual: Mapped[int] = mapped_column(BigInteger, nullable=False)


class VipBilleteraSegmento(Base):
    """El gasto mensual total de un segmento contando lo de afuera (0130), de una fuente externa, por período."""
    __tablename__ = "vip_billetera_segmento"

    periodo: Mapped[date] = mapped_column(Date, primary_key=True)
    dimension: Mapped[str] = mapped_column(String(20), primary_key=True)  # todos | quintil | tipo | canal | sucursal | estado
    valor: Mapped[str] = mapped_column(String(120), primary_key=True)
    carga_id: Mapped[int] = mapped_column(ForeignKey("vip_cargas_externas.id", ondelete="CASCADE"), primary_key=True)
    gasto_mensual: Mapped[int] = mapped_column(BigInteger, nullable=False)
    clientes: Mapped[int | None] = mapped_column(Integer, nullable=True)


class VipEtapa5Guardada(Base):
    """Lo que la API de la etapa 5 arma una sola vez (0130): los eventos del Calendario sobre la venta diaria, los
    escenarios y lo de un grupo del filtro, por versión y clave, hasta que cambian los datos. Igual de confidencial."""
    __tablename__ = "vip_etapa5_guardada"

    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    clave: Mapped[str] = mapped_column(String(200), primary_key=True)
    cuerpo: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# ---------------------------------------------------------------------------
# La etapa 6 (0131): sexo y edad, el peso en la venta de la tienda, Loyalty, marca propia y Salesforce. Con datos de
# clientes: seguridad por fila, como las demás. Ver app/services/clientes_vip_otras_cargas.py.
# ---------------------------------------------------------------------------

class VipCargaExtra(Base):
    """Una carga de la etapa 6 (0131), de cualquier tipo: persona, documentos, tienda, todos, loyalty, marca_propia o
    salesforce. `meta`: solo conteos y opciones (los meses, si viene con IVA, qué columnas trajo, la cobertura, la
    huella de la clave de las cédulas), nunca un valor de un cliente."""
    __tablename__ = "vip_cargas_extra"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    archivo: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    filas_archivo: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    filas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # cargando → lista | fallo. Una que quedó «cargando» se cortó a la mitad.
    estado: Mapped[str] = mapped_column(String(12), nullable=False, default="cargando")
    meta: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    subido_por_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    terminada_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VipClientePersona(Base):
    """El sexo y SOLO el año de nacimiento de cada cliente VIP (0131, etapa 6, tarjeta #14). sexo: 1 Femenino, 2
    Masculino, 3 Otro (None: sin dato). fuente_*: «a» el archivo de Fidelidad, «s» Salesforce (el archivo manda)."""
    __tablename__ = "vip_cliente_persona"

    id_cliente: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sexo: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    anio_nacimiento: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    fuente_sexo: Mapped[str | None] = mapped_column(String(1), nullable=True)
    fuente_anio: Mapped[str | None] = mapped_column(String(1), nullable=True)
    carga_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actualizado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VipTiendaMes(Base):
    """La venta de la tienda (0131, etapa 6, #15), de inteligencia comercial: por mes, categoría y sucursal. '' es
    «todas» (se guardan mes, mes × categoría y mes × sucursal). Sin clientes."""
    __tablename__ = "vip_tienda_mes"

    mes: Mapped[date] = mapped_column(Date, primary_key=True)
    categoria: Mapped[str] = mapped_column(String(120), primary_key=True, default="")
    sucursal: Mapped[str] = mapped_column(String(80), primary_key=True, default="")
    venta: Mapped[int] = mapped_column(BigInteger, nullable=False)
    margen: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    unidades: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    tickets: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    clientes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    con_iva: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    carga_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class VipCargaParte(Base):
    """Una parte (gzip) de una carga grande de la etapa 6 (la venta de todos los clientes, Loyalty). Se queda solo la
    última carga «lista» de cada tipo."""
    __tablename__ = "vip_carga_partes"

    carga_id: Mapped[int] = mapped_column(ForeignKey("vip_cargas_extra.id", ondelete="CASCADE"), primary_key=True)
    parte: Mapped[int] = mapped_column(Integer, primary_key=True)
    filas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    datos: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


class VipCalculo(Base):
    """Lo calculado de la etapa 6, siempre agregado y sin ids (gzip JSON), con su huella y su estado: «tienda:peso»,
    «seleccion», «loyalty», «salesforce:cruce» y «regla:seleccion» (la regla con que se eligió a los VIP)."""
    __tablename__ = "vip_calculo"

    clave: Mapped[str] = mapped_column(String(80), primary_key=True)
    datos: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    huella: Mapped[str | None] = mapped_column(String(32), nullable=True)
    version: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    # pendiente → corriendo → lista | fallo
    estado: Mapped[str] = mapped_column(String(12), nullable=False, default="lista")
    error: Mapped[str | None] = mapped_column(String(400), nullable=True)
    segundos: Mapped[float | None] = mapped_column(Float, nullable=True)
    pico_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    terminado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VipClienteDocumento(Base):
    """La cédula de un cliente VIP, SOLO como HMAC-SHA256 con la clave del servidor (VIP_CEDULA_SAL): para cruzar con
    Salesforce. Hasta 2 filas por cliente (las dos formas de una cédula ambigua). fuente: «d» la carga de cédulas, «v»
    la carga VIP. Ver app/services/clientes_vip_documento.py."""
    __tablename__ = "vip_cliente_documento"

    id_cliente: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    doc_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    fuente: Mapped[str] = mapped_column(String(1), nullable=False, default="d")
    carga_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class VipArticuloMarca(Base):
    """El catálogo de marca propia por artículo (comercial): completa la marca propia de las cargas que dicen «Sin
    dato»."""
    __tablename__ = "vip_articulo_marca"

    sku: Mapped[str] = mapped_column(String(40), primary_key=True)
    marca_propia: Mapped[bool] = mapped_column(Boolean, nullable=False)
    marca: Mapped[str | None] = mapped_column(String(80), nullable=True)
    carga_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class VipClienteSalesforce(Base):
    """El cruce con Salesforce (solo lectura): el Id del socio de Loyalty (un seudónimo) y la marca VIP. Ni el contacto
    ni el documento."""
    __tablename__ = "vip_cliente_salesforce"

    id_cliente: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    socio_id: Mapped[str] = mapped_column(String(18), nullable=False)
    marca_vip: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    actualizado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VipPorCliente(Base):
    """Los gzip de la etapa 6 que sí tienen ids (formato de la etapa 3, perfil.py): «seleccion:entran»,
    «seleccion:salen», «loyalty:AAAA-MM» y «loyalty:clientes». Con seguridad por fila."""
    __tablename__ = "vip_por_cliente"

    clave: Mapped[str] = mapped_column(String(80), primary_key=True)
    datos: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    huella: Mapped[str] = mapped_column(String(32), nullable=False)
    clientes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
