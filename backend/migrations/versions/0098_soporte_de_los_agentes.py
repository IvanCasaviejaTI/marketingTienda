"""los agentes como soporte: las cadenas que no contestan y el chat de Doña Tina

Ivan (03/12/2026): Doña Tina (y todos los agentes de Core Tienda) tienen que
darse cuenta cuando algo falla, decir qué consiguieron y qué no, pasarle el
problema al Escuadrón Lechuza y, cuando se arregla, avisar para que la persona
vuelva a la misma conversación y Doña Tina complete lo que faltaba.

Tres tablas chicas (la base es Supabase gratis, 500 MB para todo):

- `fallas_de_cadenas`: una fila por cadena que no contestó en la búsqueda en
  vivo, abierta hasta que vuelve a andar (una sola abierta por cadena, con un
  índice único parcial). No guarda productos ni precios.
- `fallas_de_cadenas_personas`: a quién avisarle en la campanita cuando ande.
- `dona_tina_conversaciones`: el chat de Doña Tina de cada persona, solo texto
  (con tope de mensajes y de conversaciones por persona: ver
  app/services/soporte_cadenas.py).

Revision ID: 0098
Revises: 0097
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0098"
down_revision = "0097"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fallas_de_cadenas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cadena", sa.String(40), nullable=False),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("detalle", sa.String(300), nullable=False, server_default=""),
        sa.Column("estado", sa.String(20), nullable=False, server_default="abierta"),
        sa.Column("desde", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("ultima", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("veces", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("termino_de_prueba", sa.String(200), nullable=False, server_default=""),
        sa.Column("ultima_prueba", sa.DateTime(timezone=True), nullable=True),
        sa.Column("arreglada_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_fallas_de_cadenas_cadena", "fallas_de_cadenas", ["cadena"])
    # Una sola abierta por cadena: dos búsquedas a la vez no abren dos.
    op.create_index(
        "uq_fallas_de_cadenas_abierta", "fallas_de_cadenas", ["cadena"], unique=True,
        postgresql_where=sa.text("estado = 'abierta'"),
    )

    op.create_table(
        "dona_tina_conversaciones",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("termino", sa.String(200), nullable=False),
        sa.Column("cadenas", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("mensajes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("pendientes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_dona_tina_conversaciones_user_id", "dona_tina_conversaciones", ["user_id"])
    op.create_index("ix_dona_tina_conversaciones_updated_at", "dona_tina_conversaciones", ["updated_at"])

    op.create_table(
        "fallas_de_cadenas_personas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("falla_id", sa.Integer(), sa.ForeignKey("fallas_de_cadenas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("termino", sa.String(200), nullable=False, server_default=""),
        sa.Column("conversacion_id", sa.Integer(),
                  sa.ForeignKey("dona_tina_conversaciones.id", ondelete="SET NULL"), nullable=True),
        sa.Column("avisado", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("falla_id", "user_id", name="uq_falla_persona"),
    )
    op.create_index("ix_fallas_de_cadenas_personas_falla_id", "fallas_de_cadenas_personas", ["falla_id"])


def downgrade() -> None:
    op.drop_table("fallas_de_cadenas_personas")
    op.drop_table("dona_tina_conversaciones")
    op.drop_index("uq_fallas_de_cadenas_abierta", table_name="fallas_de_cadenas")
    op.drop_table("fallas_de_cadenas")
