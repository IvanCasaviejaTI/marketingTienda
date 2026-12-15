"""los agentes heredan: se van Doña Tina, Tinín y DogTi, y lo que la gente corrige

Ivan (15/12/2026): «quiero que los agentes hereden y los viejos se borren».
Doña Tina, Tinín, DogTi y CatTi ya no están (quedan en el cuadro de honor de
la oficina del Escuadrón); sus tareas con la API las hacen Valentina (Precios
y Finanzas), Lucía (Cenefas y el Convertidor) y Ramiro (la validación de
Redes Sociales). Ver app/services/agentes.py.

- Los permisos cambian de nombre, en el mismo lugar de la lista, para los
  roles y las personas que los tenían (como la 0112 con Clara): nadie gana ni
  pierde nada.
    ai.dona_tina -> ai.precios   (Valentina en Precios)
    ai.tinin     -> ai.cenefas   (Lucía en Cenefas y el Convertidor)
    ai.dogti     -> ai.finanzas  (Valentina en Finanzas)
  CatTi no tenía permiso propio (va con rrss.validate).
- agente_senales: lo que la gente corrige o marca de lo que hizo un agente
  con la API, para que lo revise en su rutina (app/models/agente_senal.py).

Revision ID: 0115
Revises: 0114
Create Date: 2026-12-15
"""
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0115"
down_revision = "0114"
branch_labels = None
depends_on = None

RENOMBRES = (("ai.dona_tina", "ai.precios"), ("ai.tinin", "ai.cenefas"), ("ai.dogti", "ai.finanzas"))


def renombrado(permissions, cambios) -> list:
    """Los permisos con cada viejo cambiado por el nuevo, en el mismo lugar y sin repetir. Pura."""
    mapa = dict(cambios)
    permisos: list = []
    for p in permissions or []:
        p = mapa.get(p, p)
        if p not in permisos:
            permisos.append(p)
    return permisos


def _json(valor):
    return json.loads(valor) if isinstance(valor, str) else valor


def _actualizar(conn, cambios) -> None:
    for tabla in ("roles", "users"):
        for fila_id, permissions in conn.execute(text(f"SELECT id, permissions FROM {tabla}")).fetchall():
            permissions = _json(permissions)
            nuevos = renombrado(permissions, cambios)
            if nuevos != list(permissions or []):
                conn.execute(text(f"UPDATE {tabla} SET permissions = CAST(:p AS json) WHERE id = :id"),
                             {"p": json.dumps(nuevos), "id": fila_id})


def upgrade() -> None:
    op.create_table(
        "agente_senales",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("agente", sa.String(40), nullable=False),
        sa.Column("ambito", sa.String(40), nullable=False),
        sa.Column("tipo", sa.String(40), nullable=False),
        sa.Column("detalle", sa.JSON, nullable=False, server_default="{}"),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("revisada", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_agente_senales_ambito", "agente_senales", ["ambito"])
    _actualizar(op.get_bind(), RENOMBRES)


def downgrade() -> None:
    _actualizar(op.get_bind(), tuple((nuevo, viejo) for viejo, nuevo in RENOMBRES))
    op.drop_index("ix_agente_senales_ambito", table_name="agente_senales")
    op.drop_table("agente_senales")
