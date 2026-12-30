"""las sugerencias: las agencias (y cualquiera) proponen y ven en qué quedó

Ivan (25/11/2026, H-082 del cuaderno; OK el 30/12/2026): «una sección o botón de Sugerencias donde las agencias
puedan dejar comentarios. Cada sugerencia tendría un estado visible (Recibida, En evaluación, Implementada), así
ven que su aporte se tiene en cuenta. Sirve para priorizar con información real de quienes la usan».

- Tabla `sugerencias`: título corto, detalle, de qué pantalla habla (opcional), estado (recibida, en_evaluacion,
  implementada o no_por_ahora, cuidado por la base), la respuesta del equipo (con «No por ahora», el motivo), quién
  la dejó y su agencia al dejarla (la empresa de la cuenta externa), quién la cambió y cuándo cambió el estado.
  Solo texto, con topes (Supabase gratis, 500 MB para todo).
- Permiso `sugerencias.gestionar`: verlas todas, filtrarlas, cambiarles el estado y responderlas. Dejar una no
  pide permiso. Como `escuadron.pedir` (0119), viene con Admin y no es confidencial: se suma a los roles Superadmin
  y Admin (la plantilla de las cuentas nuevas) y a quien ya es admin (`platform.admin`) o superadmin, así un admin
  lo puede dar. Ni a las cuentas externas (la base no las deja tener otro permiso que los suyos) ni a las
  automáticas (clave fija: las de agente).

Iba a ser la 0136, pero tres ramas la tomaron el mismo día: la 0136 es la de Finanzas
(0136_finanzas_anular_y_sin_comprobante, PR #310), esta es la 0137 y va después de ella.

Revision ID: 0137
Revises: 0136
Create Date: 2026-12-30
"""
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0137"
down_revision = "0136"
branch_labels = None
depends_on = None

PERMISO = "sugerencias.gestionar"
_AL_LADO_DE = "platform.users.manage"
_ADMIN = "platform.admin"
ROLES = ("Superadmin", "Admin")
ESTADOS = ("recibida", "en_evaluacion", "implementada", "no_por_ahora")


def con_permiso(permissions) -> list:
    """Los permisos con `sugerencias.gestionar`, al lado de los de usuarios si está (si no, al final), sin repetir.
    Pura."""
    permisos = list(permissions or [])
    if PERMISO in permisos:
        return permisos
    if _AL_LADO_DE in permisos:
        permisos.insert(permisos.index(_AL_LADO_DE) + 1, PERMISO)
    else:
        permisos.append(PERMISO)
    return permisos


def para_la_cuenta(permissions, superusuario: bool, externo: bool = False, clave_fija: bool = False) -> list:
    """Los permisos de una cuenta: con `sugerencias.gestionar` si es admin o superadmin, y no es externa ni
    automática. Pura."""
    permisos = list(permissions or [])
    if externo or clave_fija or not (superusuario or _ADMIN in permisos):
        return permisos
    return con_permiso(permisos)


def sin_permiso(permissions) -> list:
    """Los permisos sin `sugerencias.gestionar` (para volver atrás). Pura."""
    return [p for p in (permissions or []) if p != PERMISO]


def _json(valor):
    return json.loads(valor) if isinstance(valor, str) else valor


def _guardar(conn, tabla: str, fila_id: int, antes, despues: list) -> None:
    if despues != list(antes or []):
        conn.execute(text(f"UPDATE {tabla} SET permissions = CAST(:p AS json) WHERE id = :id"),
                     {"p": json.dumps(despues), "id": fila_id})


def upgrade() -> None:
    op.create_table(
        "sugerencias",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("titulo", sa.String(120), nullable=False),
        sa.Column("detalle", sa.Text(), nullable=False),
        sa.Column("pantalla", sa.String(40), nullable=True),
        sa.Column("estado", sa.String(20), nullable=False, server_default="recibida"),
        sa.Column("respuesta", sa.Text(), nullable=True),
        sa.Column("creada_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("empresa", sa.String(120), nullable=True),
        sa.Column("cambiada_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("estado_cambiado_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("estado IN ('" + "', '".join(ESTADOS) + "')", name="ck_sugerencias_estado"),
    )
    op.create_index("ix_sugerencias_creada_por_id", "sugerencias", ["creada_por_id"])

    conn = op.get_bind()
    for nombre in ROLES:
        for fila_id, permissions in conn.execute(text("SELECT id, permissions FROM roles WHERE name = :n"),
                                                 {"n": nombre}).fetchall():
            permissions = _json(permissions)
            _guardar(conn, "roles", fila_id, permissions, con_permiso(permissions))
    filas = conn.execute(text("SELECT id, permissions, is_superuser, es_externo, clave_fija FROM users")).fetchall()
    for fila_id, permissions, superusuario, externo, clave_fija in filas:
        permissions = _json(permissions)
        _guardar(conn, "users", fila_id, permissions,
                 para_la_cuenta(permissions, bool(superusuario), bool(externo), bool(clave_fija)))


def downgrade() -> None:
    # El permiso se le saca a todos (roles y personas): la versión anterior no lo conoce, y el panel no deja guardar
    # a alguien con un permiso desconocido. Las sugerencias se van con la tabla.
    conn = op.get_bind()
    for tabla in ("roles", "users"):
        for fila_id, permissions in conn.execute(text(f"SELECT id, permissions FROM {tabla}")).fetchall():
            permissions = _json(permissions)
            _guardar(conn, tabla, fila_id, permissions, sin_permiso(permissions))
    op.drop_index("ix_sugerencias_creada_por_id", table_name="sugerencias")
    op.drop_table("sugerencias")
