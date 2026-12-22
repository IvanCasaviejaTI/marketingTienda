"""la etapa 5 de Clientes VIP: días y canal, margen por artículo, oportunidades, ofertas, escenarios y estados

Carolina Andreani y Emilia Perdomo (Fidelidad de Clientes, tarjeta #19 de la pizarra): venta por día de la semana,
por día del mes y por canal; cuánto de la variación del margen es volumen, precio, costo y mezcla; cuánto gastan
afuera, qué compran de menos contra clientes parecidos, la primera compra en una categoría y los productos puente;
qué ofrecerle a cada cliente; el cierre del año con y sin las acciones; y de qué estado a qué estado pasan los
clientes mes a mes. Sin promociones.

- vip_dia_canal: los totales de cada día por canal (Tienda Inglesa, E-commerce, Smart, Sin clasificar), sin clientes.
  La rehace /cargas/{id}/terminar con `dias_canal`, por mes, como vip_dia. Un año son unas 1.500 filas.
- vip_cliente_oportunidad: una fila por mes con un gzip (el formato de la etapa 3, vip_resumenes/perfil.py, con tipo
  «oportunidad»): los ids ordenados y, de cada cliente, sus 2 ofertas, la brecha con sus parecidos, el techo estimado y
  la subcategoría puente; y la lista de lo que compra de menos. Tiene ids: va en su propia tabla, con seguridad por
  fila, y nunca en vip_resumen. Quedan el último mes armado y los 2 anteriores.
- vip_cargas_externas: las cargas de datos que no vienen en el archivo del mes: el costo por artículo y mes
  («costos») y el gasto total del cliente contando lo de afuera («billetera», por cliente o por segmento), con su
  fuente. Va aparte de vip_cargas a propósito: plan.py, el tablero y la huella leen vip_cargas.
- vip_externo_partes: las tandas de una carga externa mientras se sube (gzip); se borran al terminar o anular.
- vip_costo_mes: el costo por artículo de cada mes (un gzip de «sku;costo_unitario» por mes y carga). Lo lee solo el
  trabajo aparte. Un mes son unos 150 KB (como filas serían unos 30 MB con índice). Quedan las 2 últimas cargas de
  cada mes: anular la última vuelve a la anterior.
- vip_billetera_cliente y vip_billetera_segmento: el gasto mensual total (con lo de afuera) de cada cliente o de cada
  segmento, por período, de una fuente externa. La de clientes tiene ids: seguridad por fila.
- vip_etapa5_guardada: lo que la API arma una vez (los eventos del Calendario sobre la venta diaria, los escenarios y
  lo de un grupo del filtro) hasta que cambian los datos, como vip_gestion_guardada. Tope de 24 cuerpos.

Mientras corre con el servidor ya atendiendo, el código nuevo la aguanta: hasta ver las tablas, las consultas van en
un punto de guardado y la sección dice que se está preparando (ver app/services/clientes_vip_etapa5.py).

Es un derivado de los datos VIP: como de la 0120 a la 0124, con seguridad por fila prendida y sin permisos para
`anon` ni `authenticated` (la API de datos de Supabase).

Revision ID: 0125
Revises: 0124
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = "0125"
down_revision = "0124"
branch_labels = None
depends_on = None

CANALES = ("Tienda Inglesa", "E-commerce", "Smart", "Sin clasificar")
TIPOS = ("costos", "billetera")
ALCANCES = ("articulo", "cliente", "segmento")
ESTADOS = ("cargando", "lista", "anulada")
DIMENSIONES = ("todos", "quintil", "tipo", "canal", "sucursal", "estado")
TABLAS = ("vip_dia_canal", "vip_cliente_oportunidad", "vip_cargas_externas", "vip_externo_partes", "vip_costo_mes",
          "vip_billetera_cliente", "vip_billetera_segmento", "vip_etapa5_guardada")


def _lista(valores) -> str:
    return "(" + ", ".join(f"'{v}'" for v in valores) + ")"


def upgrade() -> None:
    op.create_table(
        "vip_dia_canal",
        sa.Column("fecha", sa.Date(), primary_key=True),
        sa.Column("canal", sa.String(20), primary_key=True),
        sa.Column("venta", sa.BigInteger(), nullable=False),
        sa.Column("margen", sa.BigInteger(), nullable=False),
        sa.Column("tickets", sa.Integer(), nullable=False),
        sa.CheckConstraint("canal IN " + _lista(CANALES), name="ck_vip_dia_canal_canal"),
    )
    op.create_table(
        "vip_cliente_oportunidad",
        sa.Column("mes", sa.Date(), primary_key=True),
        sa.Column("datos", sa.LargeBinary(), nullable=False),
        sa.Column("huella", sa.String(16), nullable=False),
        sa.Column("version", sa.SmallInteger(), nullable=False),
        sa.Column("corrida_id", sa.Integer(), nullable=True),
        sa.Column("clientes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "vip_cargas_externas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tipo", sa.String(12), nullable=False),
        sa.Column("alcance", sa.String(12), nullable=False),
        sa.Column("archivo", sa.String(255), nullable=False),
        sa.Column("fuente", sa.String(160), nullable=False),
        sa.Column("meses", sa.JSON(), nullable=False),
        sa.Column("filas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estado", sa.String(12), nullable=False, server_default="cargando"),
        sa.Column("subido_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("terminada_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("anulada_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("anulada_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo", sa.String(300), nullable=True),
        sa.CheckConstraint("tipo IN " + _lista(TIPOS), name="ck_vip_cargas_externas_tipo"),
        sa.CheckConstraint("alcance IN " + _lista(ALCANCES), name="ck_vip_cargas_externas_alcance"),
        sa.CheckConstraint("estado IN " + _lista(ESTADOS), name="ck_vip_cargas_externas_estado"),
        sa.CheckConstraint("(tipo = 'costos' AND alcance = 'articulo') OR (tipo = 'billetera' AND alcance != 'articulo')",
                           name="ck_vip_cargas_externas_tipo_alcance"),
    )
    op.create_table(
        "vip_externo_partes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("carga_id", sa.Integer(), sa.ForeignKey("vip_cargas_externas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parte", sa.Integer(), nullable=False),
        sa.Column("filas", sa.Integer(), nullable=False),
        sa.Column("datos", sa.LargeBinary(), nullable=False),
    )
    op.create_index("ix_vip_externo_partes_carga", "vip_externo_partes", ["carga_id", "parte"])
    op.create_table(
        "vip_costo_mes",
        sa.Column("mes", sa.Date(), primary_key=True),
        sa.Column("carga_id", sa.Integer(), sa.ForeignKey("vip_cargas_externas.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("datos", sa.LargeBinary(), nullable=False),
        sa.Column("filas", sa.Integer(), nullable=False),
        sa.Column("bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "vip_billetera_cliente",
        sa.Column("id_cliente", sa.BigInteger(), primary_key=True),
        sa.Column("periodo", sa.Date(), primary_key=True),
        sa.Column("gasto_mensual", sa.BigInteger(), nullable=False),
        sa.Column("carga_id", sa.Integer(), sa.ForeignKey("vip_cargas_externas.id", ondelete="CASCADE"), nullable=False),
    )
    op.create_index("ix_vip_billetera_cliente_carga", "vip_billetera_cliente", ["carga_id"])
    op.create_table(
        "vip_billetera_segmento",
        sa.Column("dimension", sa.String(20), primary_key=True),
        sa.Column("valor", sa.String(120), primary_key=True),
        sa.Column("periodo", sa.Date(), primary_key=True),
        sa.Column("gasto_mensual", sa.BigInteger(), nullable=False),
        sa.Column("clientes", sa.Integer(), nullable=True),
        sa.Column("carga_id", sa.Integer(), sa.ForeignKey("vip_cargas_externas.id", ondelete="CASCADE"), nullable=False),
        sa.CheckConstraint("dimension IN " + _lista(DIMENSIONES), name="ck_vip_billetera_segmento_dimension"),
    )
    op.create_table(
        "vip_etapa5_guardada",
        sa.Column("version", sa.String(32), primary_key=True),
        sa.Column("clave", sa.String(200), primary_key=True),
        sa.Column("cuerpo", sa.LargeBinary(), nullable=False),
        sa.Column("creado", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for tabla in TABLAS:
        op.execute(f"ALTER TABLE public.{tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon')
                 AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE ALL ON public.{tabla} FROM anon, authenticated;
              END IF;
            END $$;
            """
        )


def downgrade() -> None:
    op.drop_table("vip_etapa5_guardada")
    op.drop_table("vip_billetera_segmento")
    op.drop_index("ix_vip_billetera_cliente_carga", table_name="vip_billetera_cliente")
    op.drop_table("vip_billetera_cliente")
    op.drop_table("vip_costo_mes")
    op.drop_index("ix_vip_externo_partes_carga", table_name="vip_externo_partes")
    op.drop_table("vip_externo_partes")
    op.drop_table("vip_cargas_externas")
    op.drop_table("vip_cliente_oportunidad")
    op.drop_table("vip_dia_canal")
