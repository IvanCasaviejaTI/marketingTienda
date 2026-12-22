"""las acciones de Clientes VIP con su grupo de control (etapa 4)

Carolina Andreani y Emilia Perdomo (Fidelidad de Clientes, 22/12/2026): «Registrar cada acción con su grupo de
control y que la plataforma mida el resultado al mes siguiente».

- vip_acciones: una fila por acción. Qué se hizo (nombre, qué se mandó u ofreció, canal y fechas), quién la
  registró, el grupo con que se armó (la clave, el filtro general, el mes) y la lista congelada al registrar: un
  gzip en el formato de la etapa 3 (app/services/vip_resumenes/perfil.py) con los ids ordenados y, de cada uno, si
  es de control (el mismo sorteo fijo que la lista para Salesforce). Unos 3 bytes por cliente: 10.000 clientes son
  unos 30 KB (como filas serían unos 640 KB con su índice, y la base es la gratis de Supabase). Tiene ids de
  cliente: por eso va en su propia tabla, con seguridad por fila. El estado no se guarda: anulada si tiene
  anulada_at, medida si tiene resultado y, si no, esperando el mes.
- vip_accion_resultados: el resultado de cada acción medida, solo promedios y totales por grupo (nunca un id), con
  la huella de lo que se usó (la versión del método, la carga de cada mes y el perfil de los meses del riesgo): si
  se recarga un mes o llega el perfil, cambia la huella y se vuelve a medir.

Mientras corre con el servidor ya atendiendo, el código nuevo la aguanta: hasta ver las tablas, las consultas van en
un punto de guardado y la sección «Acciones» dice que se está preparando (ver app/services/clientes_vip_acciones.py).

Es un derivado de los datos VIP: como de la 0120 a la 0123, con seguridad por fila prendida y sin permisos para
`anon` ni `authenticated` (la API de datos de Supabase).

Revision ID: 0124
Revises: 0123
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = "0124"
down_revision = "0123"
branch_labels = None
depends_on = None

CANALES = ("mail", "sms", "llamada", "cupon", "otro")


def upgrade() -> None:
    op.create_table(
        "vip_acciones",
        sa.Column("id", sa.Integer(), primary_key=True),
        # Qué se hizo.
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("que", sa.String(600), nullable=False),
        sa.Column("canal", sa.String(12), nullable=False),
        sa.Column("desde", sa.Date(), nullable=False),
        sa.Column("hasta", sa.Date(), nullable=False),
        # El grupo.
        sa.Column("grupo_clave", sa.String(140), nullable=False),
        sa.Column("filtro", sa.String(200), nullable=False, server_default=""),
        sa.Column("grupo_nombre", sa.String(240), nullable=False),
        sa.Column("mes_grupo", sa.Date(), nullable=True),
        sa.Column("usado", sa.JSON(), nullable=False),
        sa.Column("control_clave", sa.String(260), nullable=False),
        # La lista, congelada al registrar.
        sa.Column("lista", sa.LargeBinary(), nullable=False),
        sa.Column("huella_lista", sa.String(16), nullable=False),
        sa.Column("recibieron", sa.Integer(), nullable=False),
        sa.Column("control", sa.Integer(), nullable=False),
        # Quién y cuándo.
        sa.Column("creada_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("creada_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("editada_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("editada_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("anulada_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("anulada_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo_anulacion", sa.String(300), nullable=True),
        sa.CheckConstraint("canal IN (" + ", ".join(f"'{c}'" for c in CANALES) + ")", name="ck_vip_acciones_canal"),
        sa.CheckConstraint("hasta >= desde", name="ck_vip_acciones_fechas"),
    )
    # Para encontrar rápido las que hay que medir (las que terminaron).
    op.create_index("ix_vip_acciones_hasta", "vip_acciones", ["hasta"])
    op.create_table(
        "vip_accion_resultados",
        sa.Column("accion_id", sa.Integer(), sa.ForeignKey("vip_acciones.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("mes", sa.Date(), nullable=False),
        sa.Column("datos", sa.JSON(), nullable=False),
        sa.Column("huella", sa.String(32), nullable=False),
        sa.Column("con_riesgo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("medida_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for tabla in ("vip_acciones", "vip_accion_resultados"):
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
    op.drop_table("vip_accion_resultados")
    op.drop_index("ix_vip_acciones_hasta", table_name="vip_acciones")
    op.drop_table("vip_acciones")
