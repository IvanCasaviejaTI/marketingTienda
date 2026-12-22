"""los proyectos de la oficina del Escuadrón: etapas, fechas y su historial

Ivan (22/12/2026): «tendríamos que armar un cronograma para ver cómo van los
proyectos, cuánto se demora, una línea de tiempo de progreso de cada proyecto
que estamos realizando, todo con seguimiento».

- proyectos: cada proyecto (Clientes VIP, el Escuadrón como soporte…), con
  una clave corta y única para cargarlo y actualizarlo sin duplicar. Su
  estado no se guarda: sale de sus etapas.
- proyecto_etapas: las etapas de cada proyecto, con fecha estimada y real de
  inicio y de fin (el día en Montevideo), estado, porcentaje y peso. «en_pausa»
  no cuenta para el total ni para el porcentaje del proyecto.
- proyecto_etapa_tarjetas: con qué tarjetas de la pizarra se engancha cada
  etapa (una etapa puede tener varias). Cuando una tarjeta cambia de estado,
  la etapa se mueve sola (app/services/escuadron_proyectos.py).
- proyecto_historial: cada cambio de fecha, de estado, de porcentaje o de
  tarjetas, con su motivo y de dónde vino (la pizarra, una persona, una rutina
  o la precarga).

Solo estructura: los proyectos de hoy se cargan después, fuera del repo
(nombran personas), con `pedidos.py cargar-proyectos`. Pesa unos pocos KB.

Como desde la 0102, con seguridad por fila prendida y sin permisos para
`anon` ni `authenticated` (la API de datos de Supabase).

Revision ID: 0126
Revises: 0125
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = "0126"
down_revision = "0125"
branch_labels = None
depends_on = None

ESTADOS = ("en_fila", "en_curso", "para_ivan", "publicada", "frenada", "en_pausa")
TABLAS = ("proyectos", "proyecto_etapas", "proyecto_etapa_tarjetas", "proyecto_historial")


def upgrade() -> None:
    op.create_table(
        "proyectos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("clave", sa.String(60), nullable=False),
        sa.Column("titulo", sa.String(200), nullable=False),
        sa.Column("detalle", sa.Text, nullable=False, server_default=""),
        sa.Column("orden", sa.Integer, nullable=False, server_default="0"),
        sa.Column("archivado_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("creado_por_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("creado_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("actualizado_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("clave", name="uq_proyectos_clave"),
    )
    op.create_table(
        "proyecto_etapas",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("proyecto_id", sa.Integer, sa.ForeignKey("proyectos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("clave", sa.String(60), nullable=False),
        sa.Column("orden", sa.Integer, nullable=False, server_default="0"),
        sa.Column("titulo", sa.String(200), nullable=False),
        sa.Column("nombre_corto", sa.String(40), nullable=True),
        sa.Column("detalle", sa.Text, nullable=False, server_default=""),
        sa.Column("estado", sa.String(12), nullable=False, server_default="en_fila"),
        sa.Column("porcentaje", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("peso", sa.SmallInteger, nullable=False, server_default="1"),
        sa.Column("inicio_estimado", sa.Date, nullable=True),
        sa.Column("fin_estimado", sa.Date, nullable=True),
        sa.Column("inicio_real", sa.Date, nullable=True),
        sa.Column("fin_real", sa.Date, nullable=True),
        sa.Column("esperando_a", sa.String(200), nullable=True),
        sa.Column("pr", sa.String(300), nullable=True),
        sa.Column("creado_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("actualizado_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("proyecto_id", "clave", name="uq_proyecto_etapas_clave"),
        sa.CheckConstraint("estado IN (" + ", ".join(f"'{e}'" for e in ESTADOS) + ")", name="ck_proyecto_etapas_estado"),
        sa.CheckConstraint("porcentaje BETWEEN 0 AND 100", name="ck_proyecto_etapas_porcentaje"),
        sa.CheckConstraint("peso BETWEEN 1 AND 10", name="ck_proyecto_etapas_peso"),
        sa.CheckConstraint("fin_estimado IS NULL OR inicio_estimado IS NULL OR fin_estimado >= inicio_estimado",
                           name="ck_proyecto_etapas_estimado"),
        sa.CheckConstraint("fin_real IS NULL OR inicio_real IS NULL OR fin_real >= inicio_real",
                           name="ck_proyecto_etapas_real"),
    )
    op.create_index("ix_proyecto_etapas_proyecto", "proyecto_etapas", ["proyecto_id", "orden"])
    op.create_table(
        "proyecto_etapa_tarjetas",
        sa.Column("etapa_id", sa.Integer, sa.ForeignKey("proyecto_etapas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tarjeta_id", sa.Integer, sa.ForeignKey("pizarra_escuadron.id", ondelete="CASCADE"), nullable=False),
        sa.PrimaryKeyConstraint("etapa_id", "tarjeta_id"),
    )
    op.create_index("ix_proyecto_etapa_tarjetas_tarjeta", "proyecto_etapa_tarjetas", ["tarjeta_id"])
    op.create_table(
        "proyecto_historial",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("proyecto_id", sa.Integer, sa.ForeignKey("proyectos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("etapa_id", sa.Integer, sa.ForeignKey("proyecto_etapas.id", ondelete="CASCADE"), nullable=True),
        sa.Column("cuando", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("campo", sa.String(20), nullable=False),
        sa.Column("antes", sa.String(200), nullable=True),
        sa.Column("despues", sa.String(200), nullable=True),
        sa.Column("motivo", sa.String(300), nullable=False, server_default=""),
        sa.Column("origen", sa.String(10), nullable=False),
        sa.Column("quien_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("tarjeta_id", sa.Integer, sa.ForeignKey("pizarra_escuadron.id", ondelete="SET NULL"), nullable=True),
        sa.CheckConstraint("origen IN ('pizarra', 'persona', 'rutina', 'precarga')", name="ck_proyecto_historial_origen"),
    )
    op.create_index("ix_proyecto_historial_proyecto", "proyecto_historial", ["proyecto_id", sa.text("cuando DESC")])
    op.create_index("ix_proyecto_historial_etapa", "proyecto_historial", ["etapa_id"])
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
    for tabla in reversed(TABLAS):
        op.drop_table(tabla)
