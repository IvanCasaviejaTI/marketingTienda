"""la oficina del Escuadrón Lechuza: qué hace cada uno y sus permisos

Ivan (14/12/2026): en lugar de la Clara en 3D, la oficina del Escuadrón en
pixel art, con los ocho en su lugar; se toca a uno y se le habla.

- escuadron_estados: qué está haciendo cada integrante y hasta cuándo (ver
  app/models/escuadron_estado.py). Lo avisan los agentes desde la nube.
- El permiso `ai.clara` pasa a ser `escuadron.oficina` (entrar a la oficina y
  hablarles), para las personas y los roles que lo tenían, en el mismo lugar
  de la lista. Nadie gana ni pierde nada.
- El permiso nuevo `escuadron.contar` (avisar qué está haciendo) no viene con
  ningún rol (SOLO_A_MANO). Como la 0108, se le da solo a la cuenta que ya es
  la de Valentina: una cuenta de agente (clave fija) que carga Clientes VIP.

Revision ID: 0112
Revises: 0111
Create Date: 2026-12-14
"""
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0112"
down_revision = "0111"
branch_labels = None
depends_on = None

VIEJO = "ai.clara"
NUEVO = "escuadron.oficina"
CONTAR = "escuadron.contar"
_DE_VALENTINA = "clientes_vip.cargar"


def renombrado(permissions, de: str, a: str) -> list:
    """Los permisos con `de` cambiado por `a`, en el mismo lugar y sin repetir. Pura."""
    permisos: list = []
    for p in permissions or []:
        p = a if p == de else p
        if p not in permisos:
            permisos.append(p)
    return permisos


def con_contar(permissions, clave_fija: bool, externo: bool = False) -> list:
    """Los permisos de una cuenta, con `escuadron.contar` si es la de Valentina. Pura."""
    permisos = list(permissions or [])
    if clave_fija and not externo and _DE_VALENTINA in permisos and CONTAR not in permisos:
        permisos.append(CONTAR)
    return permisos


def _json(valor):
    return json.loads(valor) if isinstance(valor, str) else valor


def _actualizar(conn, de: str, a: str, contar: bool) -> None:
    for rol_id, permissions in conn.execute(text("SELECT id, permissions FROM roles")).fetchall():
        permissions = _json(permissions)
        nuevos = renombrado(permissions, de, a)
        if nuevos != list(permissions or []):
            conn.execute(text("UPDATE roles SET permissions = CAST(:p AS json) WHERE id = :id"),
                         {"p": json.dumps(nuevos), "id": rol_id})
    filas = conn.execute(text("SELECT id, permissions, clave_fija, es_externo FROM users")).fetchall()
    for fila_id, permissions, clave_fija, externo in filas:
        permissions = _json(permissions)
        nuevos = renombrado(permissions, de, a)
        nuevos = con_contar(nuevos, bool(clave_fija), bool(externo)) if contar else [p for p in nuevos if p != CONTAR]
        if nuevos != list(permissions or []):
            conn.execute(text("UPDATE users SET permissions = CAST(:p AS json) WHERE id = :id"),
                         {"p": json.dumps(nuevos), "id": fila_id})


def upgrade() -> None:
    op.create_table(
        "escuadron_estados",
        sa.Column("agente", sa.String(20), primary_key=True),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("que_hace", sa.String(200), nullable=False, server_default=""),
        sa.Column("desde", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("hasta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actualizado_por", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    _actualizar(op.get_bind(), VIEJO, NUEVO, contar=True)


def downgrade() -> None:
    _actualizar(op.get_bind(), NUEVO, VIEJO, contar=False)
    op.drop_table("escuadron_estados")
