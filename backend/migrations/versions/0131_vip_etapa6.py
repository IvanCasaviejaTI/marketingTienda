"""Clientes VIP, etapa 6: sexo y edad, el peso en la venta de la tienda, Loyalty, marca propia y Salesforce

Carolina Andreani y Emilia Perdomo (Fidelidad de Clientes, 22/12/2026), tarjetas #14, #15 y #16 de la pizarra. Lo
que espera un dato se construye igual: con su carga y su cálculo, y mientras no esté el dato la API dice qué falta y
quién lo pasa («Acá va»).

Parte 1 (#14), sexo y edad:
- vip_cargas_extra: una fila por cada carga de la etapa 6, de cualquier tipo (persona, documentos, tienda, todos,
  loyalty, marca_propia o salesforce). `meta` guarda solo conteos y opciones (los meses, si viene con IVA, qué
  columnas trajo, la cobertura, la huella de la clave de las cédulas): nunca un valor de un cliente.
- vip_cliente_persona: el sexo (1 Femenino, 2 Masculino, 3 Otro; vacío: sin dato) y SOLO el año de nacimiento de
  cada cliente VIP, con de dónde vino cada uno («a»: el archivo de Fidelidad; «s»: Salesforce). Unas 10.000 filas,
  0,5 MB. La fecha entera nunca sale de la PC de quien carga: el navegador manda el año.

Parte 2 (#15), el peso de los VIP en la venta de la tienda y quiénes serían VIP hoy:
- vip_tienda_mes: la venta de la tienda que pasa inteligencia comercial, por mes, categoría y sucursal (una categoría o
  sucursal en '' es «todas»: se guardan los márgenes mes, mes × categoría y mes × sucursal, no el cruce). Menos de
  3.000 filas. `con_iva`: si vino con IVA (el peso de los VIP va como rango).
- vip_carga_partes: lo grande que se sube por tandas (la venta de todos los clientes, ya resumida por el navegador, y
  Loyalty), cada parte un gzip. Se queda solo la última carga «lista» de cada tipo: entre 3 y 8 MB.
- vip_calculo: lo calculado, siempre agregado y sin ids («tienda:peso», «seleccion», «loyalty», «salesforce:cruce» y
  la regla con que se eligió a los VIP, «regla:seleccion»), con su huella y su estado. En su propia tabla y no en
  vip_resumen: el trabajo de la etapa 2 borra todo bloque de vip_resumen que no sea informe ni cubo.
- vip_por_cliente: los gzip que sí tienen ids, en el formato de la etapa 3 (perfil.py): «seleccion:entran» (no son
  VIP pero hoy entrarían), «seleccion:salen» (son VIP y hoy no calificarían), «loyalty:AAAA-MM» y «loyalty:clientes».
  Unos 2 MB.

Parte 3 (#16), Loyalty, marca propia y Salesforce:
- vip_cliente_documento: la cédula de cada cliente VIP, SOLO como HMAC con una clave que vive en el entorno del servidor
  (VIP_CEDULA_SAL): no hay ninguna columna con la cédula ni con una parte de ella. Hasta 2 filas por cliente (si la
  cédula es ambigua: 7 dígitos que pueden ser con o sin el dígito verificador). Unos 2 MB.
- vip_articulo_marca: el catálogo de marca propia por artículo (comercial). Hasta unos 50.000 artículos, 3 a 4 MB.
- vip_cliente_salesforce: de cada cliente VIP que cruzó con Salesforce, el Id del socio de Loyalty (un seudónimo:
  hace falta para leer sus tickets) y si tiene la marca VIP. No se guarda ni el contacto ni el documento.

Tienen datos de clientes: como de la 0120 a la 0124, con seguridad por fila prendida y sin permisos para `anon` ni
`authenticated` (la API de datos de Supabase). Mientras corre con el servidor ya atendiendo, el código nuevo la
aguanta: hasta ver las tablas, las consultas van en un punto de guardado y la API dice que se está preparando.

Revision ID: 0131
Revises: 0130
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = "0131"
down_revision = "0130"
branch_labels = None
depends_on = None

TIPOS = ("persona", "documentos", "tienda", "todos", "loyalty", "marca_propia", "salesforce")
ESTADOS = ("cargando", "lista", "fallo")
# Las tablas de esta migración, en el orden en que se crean (se borran al revés).
TABLAS = ("vip_cargas_extra", "vip_cliente_persona", "vip_tienda_mes", "vip_carga_partes", "vip_calculo",
          "vip_por_cliente", "vip_cliente_documento", "vip_articulo_marca", "vip_cliente_salesforce")
ESTADOS_CALCULO = ("pendiente", "corriendo", "lista", "fallo")


def _seguridad(tabla: str) -> None:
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


def upgrade() -> None:
    # Parte 1 (#14): las cargas de la etapa 6 y el sexo y el año de nacimiento.
    op.create_table(
        "vip_cargas_extra",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("archivo", sa.String(255), nullable=False, server_default=""),
        sa.Column("filas_archivo", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("filas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estado", sa.String(12), nullable=False, server_default="cargando"),
        sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("subido_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("terminada_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("tipo IN (" + ", ".join(f"'{t}'" for t in TIPOS) + ")", name="ck_vip_cargas_extra_tipo"),
        sa.CheckConstraint("estado IN (" + ", ".join(f"'{e}'" for e in ESTADOS) + ")",
                           name="ck_vip_cargas_extra_estado"),
    )
    op.create_index("ix_vip_cargas_extra_tipo", "vip_cargas_extra", ["tipo", "estado"])
    op.create_table(
        "vip_cliente_persona",
        sa.Column("id_cliente", sa.BigInteger(), primary_key=True),
        sa.Column("sexo", sa.SmallInteger(), nullable=True),
        sa.Column("anio_nacimiento", sa.SmallInteger(), nullable=True),
        sa.Column("fuente_sexo", sa.CHAR(1), nullable=True),
        sa.Column("fuente_anio", sa.CHAR(1), nullable=True),
        sa.Column("carga_id", sa.Integer(), nullable=True),
        sa.Column("actualizado", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("sexo IS NULL OR sexo IN (1, 2, 3)", name="ck_vip_cliente_persona_sexo"),
        sa.CheckConstraint("fuente_sexo IS NULL OR fuente_sexo IN ('a', 's')", name="ck_vip_cliente_persona_fsexo"),
        sa.CheckConstraint("fuente_anio IS NULL OR fuente_anio IN ('a', 's')", name="ck_vip_cliente_persona_fanio"),
    )
    # Parte 2 (#15): la venta de la tienda, las partes de las cargas grandes y lo calculado.
    op.create_table(
        "vip_tienda_mes",
        sa.Column("mes", sa.Date(), nullable=False),
        sa.Column("categoria", sa.String(120), nullable=False, server_default=""),
        sa.Column("sucursal", sa.String(80), nullable=False, server_default=""),
        sa.Column("venta", sa.BigInteger(), nullable=False),
        sa.Column("margen", sa.BigInteger(), nullable=True),
        sa.Column("unidades", sa.BigInteger(), nullable=True),
        sa.Column("tickets", sa.BigInteger(), nullable=True),
        sa.Column("clientes", sa.BigInteger(), nullable=True),
        sa.Column("con_iva", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("carga_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("mes", "categoria", "sucursal"),
    )
    op.create_table(
        "vip_carga_partes",
        sa.Column("carga_id", sa.Integer(), sa.ForeignKey("vip_cargas_extra.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parte", sa.Integer(), nullable=False),
        sa.Column("filas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("datos", sa.LargeBinary(), nullable=False),
        sa.PrimaryKeyConstraint("carga_id", "parte"),
    )
    op.create_table(
        "vip_calculo",
        sa.Column("clave", sa.String(80), primary_key=True),
        sa.Column("datos", sa.LargeBinary(), nullable=True),
        sa.Column("huella", sa.String(32), nullable=True),
        sa.Column("version", sa.SmallInteger(), nullable=False, server_default="1"),
        sa.Column("estado", sa.String(12), nullable=False, server_default="lista"),
        sa.Column("error", sa.String(400), nullable=True),
        sa.Column("segundos", sa.Float(), nullable=True),
        sa.Column("pico_mb", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("terminado_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("estado IN (" + ", ".join(f"'{e}'" for e in ESTADOS_CALCULO) + ")",
                           name="ck_vip_calculo_estado"),
    )
    op.create_table(
        "vip_por_cliente",
        sa.Column("clave", sa.String(80), primary_key=True),
        sa.Column("datos", sa.LargeBinary(), nullable=False),
        sa.Column("huella", sa.String(32), nullable=False),
        sa.Column("clientes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    # Parte 3 (#16): la cédula (solo su HMAC), el catálogo de marca propia y el cruce con Salesforce.
    op.create_table(
        "vip_cliente_documento",
        sa.Column("id_cliente", sa.BigInteger(), nullable=False),
        sa.Column("doc_hash", sa.String(64), nullable=False),
        sa.Column("fuente", sa.CHAR(1), nullable=False, server_default="d"),
        sa.Column("carga_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id_cliente", "doc_hash"),
        sa.CheckConstraint("fuente IN ('d', 'v')", name="ck_vip_cliente_documento_fuente"),
        sa.CheckConstraint("length(doc_hash) = 64", name="ck_vip_cliente_documento_hash"),
    )
    op.create_index("ix_vip_cliente_documento_hash", "vip_cliente_documento", ["doc_hash"])
    op.create_table(
        "vip_articulo_marca",
        sa.Column("sku", sa.String(40), primary_key=True),
        sa.Column("marca_propia", sa.Boolean(), nullable=False),
        sa.Column("marca", sa.String(80), nullable=True),
        sa.Column("carga_id", sa.Integer(), nullable=True),
    )
    op.create_table(
        "vip_cliente_salesforce",
        sa.Column("id_cliente", sa.BigInteger(), primary_key=True),
        sa.Column("socio_id", sa.String(18), nullable=False),
        sa.Column("marca_vip", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("actualizado", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for tabla in TABLAS:
        _seguridad(tabla)


def downgrade() -> None:
    op.drop_table("vip_cliente_salesforce")
    op.drop_table("vip_articulo_marca")
    op.drop_index("ix_vip_cliente_documento_hash", table_name="vip_cliente_documento")
    op.drop_table("vip_cliente_documento")
    for tabla in ("vip_por_cliente", "vip_calculo", "vip_carga_partes", "vip_tienda_mes"):
        op.drop_table(tabla)
    op.drop_table("vip_cliente_persona")
    op.drop_index("ix_vip_cargas_extra_tipo", table_name="vip_cargas_extra")
    op.drop_table("vip_cargas_extra")
