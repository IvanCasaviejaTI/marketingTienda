"""Mini Fer: el asistente personal, su memoria y su bandeja

Ivan (30/12/2026): «hagamos un agente que se llame Mini Fer: un agente personal para el usuario de Fernanda… que
sustituirá a Don Tino; además le daremos la opción de contestar, leer y conectarse con el correo de Fernanda de
Outlook». Sin clave API: la plataforma guarda y muestra; contesta una rutina en la nube de Claude con la cuenta de
agente (skill `mini-fer-correo`), que también lee y manda su correo con el conector de Microsoft 365, siempre con el
OK de ella en la pantalla.

- mini_fer_duenas: quién tiene Mini Fer (la marca el superadmin en Administración) y cuándo miró la rutina.
- mini_fer_memoria: lo que Mini Fer aprendió de ella; ella lo ve, lo corrige y lo borra.
- mini_fer_bandeja: la conversación, los resúmenes de sus correos y los borradores para mandar.

Solo suma tablas nuevas. Con seguridad por fila prendida y sin permisos para `anon` ni `authenticated`, como la 0134.
No toca ningún dato que ya esté. Va después de la 0136 (Finanzas, #310) y la 0137 (Sugerencias, #314).

Revision ID: 0138
Revises: 0137
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0138"
down_revision = "0137"
branch_labels = None
depends_on = None

TABLAS = ("mini_fer_duenas", "mini_fer_memoria", "mini_fer_bandeja")


def _cerrar(tabla: str) -> None:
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
    op.create_table(
        "mini_fer_duenas",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("asignada_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("asignada_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("rutina_vista_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "mini_fer_memoria",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("texto", sa.String(length=400), nullable=False),
        sa.Column("origen", sa.String(length=12), nullable=False, server_default="mini_fer"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_mini_fer_memoria_user", "mini_fer_memoria", ["user_id"])
    op.create_table(
        "mini_fer_bandeja",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tipo", sa.String(length=10), nullable=False),
        sa.Column("estado", sa.String(length=16), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False, server_default=""),
        sa.Column("responde_a_id", sa.Integer(), sa.ForeignKey("mini_fer_bandeja.id", ondelete="SET NULL"), nullable=True),
        sa.Column("correo_id", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("de", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("asunto", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("importancia", sa.String(length=8), nullable=False, server_default=""),
        sa.Column("recibido_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("para", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("cc", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("a_todos", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("adjuntos", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("como", sa.String(length=10), nullable=False, server_default=""),
        sa.Column("fuentes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("decidido_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resuelto_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("nota", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_mini_fer_bandeja_user_estado", "mini_fer_bandeja", ["user_id", "estado"])
    for tabla in TABLAS:
        _cerrar(tabla)


def downgrade() -> None:
    op.drop_index("ix_mini_fer_bandeja_user_estado", table_name="mini_fer_bandeja")
    op.drop_table("mini_fer_bandeja")
    op.drop_index("ix_mini_fer_memoria_user", table_name="mini_fer_memoria")
    op.drop_table("mini_fer_memoria")
    op.drop_table("mini_fer_duenas")
