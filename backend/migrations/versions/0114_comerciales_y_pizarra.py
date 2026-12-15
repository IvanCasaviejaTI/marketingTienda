"""los comerciales (su tipo de cuenta y su perfil) y la pizarra del Escuadrón

Ivan (15/12/2026): «tenemos que crear como un perfil de comercial», al lado de
las cuentas del equipo y las externas (agencias). Cada comercial ve en «Mi
competencia» las campañas de la competencia que le importan, y le cuenta al
Escuadrón Lechuza quién es, qué hace y qué le interesa. Y «la pizarra es un
pizarrón que yo te pido que armes dentro de la oficina del escuadrón».

- users.es_comercial: la cuenta es de un comercial (una cuenta del equipo, no
  externa: la base no deja las dos cosas a la vez).
- perfiles_comerciales: lo que cada uno cuenta de sí y lo que sigue
  (secciones, cadenas, marcas), su planificación y lo que marcó en las
  campañas («más de esto», «no me interesa»). Ver app/models/perfil_comercial.py.
- pizarra_escuadron: lo que le pidieron al Escuadrón y el plan grande, con
  su estado (ver app/models/pizarra_escuadron.py). Arranca con el plan de hoy
  y el pedido de las campañas por interés, sin nombres (el repo es público:
  quién lo pidió lo anota Valentina en la plataforma).
- El permiso nuevo `mi_competencia.view` (entrar a «Mi competencia») viene con
  el rol Admin; esta migración se lo da a quien ya tiene `platform.admin`,
  para que un admin pueda ver el ejemplo sin tildar nada.

Revision ID: 0114
Revises: 0113
Create Date: 2026-12-15
"""
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0114"
down_revision = "0113"
branch_labels = None
depends_on = None

PERMISO = "mi_competencia.view"
_ADMIN = "platform.admin"

PIZARRA_INICIAL = [
    # (lado, título, detalle, estado, orden)
    ("plan", "Mi competencia: el perfil de cada comercial y su página",
     "Cada comercial cuenta quién es y qué sigue (secciones, cadenas y marcas) y ve las campañas de la "
     "competencia que le importan: con su banner, qué tan fuerte es y hasta cuándo va. Hay un ejemplo "
     "para revisar.", "en_curso", 1),
    ("plan", "La sección de cada campaña, por sus productos",
     "La plataforma propone la sección mirando los productos de cada campaña, no el banner, y Valentina "
     "la corrige. El código de barras es solo un indicio.", "en_curso", 2),
    ("plan", "El catálogo de la competencia",
     "Guardar el link y el código de cada producto del scrapeo de los lunes, para poner al día una sección "
     "a mitad de semana sin recorrer todo de nuevo.", "anotado", 3),
    ("plan", "Los precios de tu sección, por cadena, cada semana",
     "En Mi competencia, cuando esté el catálogo.", "anotado", 4),
    ("plan", "Los pedidos por mail van a esta pizarra",
     "Quien recibe los informes pide lo que quiere y Valentina lo anota acá.", "anotado", 5),
    ("pedido", "Las campañas por cadena y por categoría",
     "Un formato por interés: que cada uno vea las campañas de sus cadenas y sus categorías.", "en_curso", 1),
]


def con_permiso(permissions, externo: bool) -> list:
    """Los permisos de una cuenta, con `mi_competencia.view` si es admin del equipo. Pura."""
    permisos = list(permissions or [])
    if not externo and _ADMIN in permisos and PERMISO not in permisos:
        permisos.append(PERMISO)
    return permisos


def _json(valor):
    return json.loads(valor) if isinstance(valor, str) else valor


def _dar(conn) -> None:
    for fila_id, permissions, externo in conn.execute(text("SELECT id, permissions, es_externo FROM users")).fetchall():
        permissions = _json(permissions)
        nuevos = con_permiso(permissions, bool(externo))
        if nuevos != list(permissions or []):
            conn.execute(text("UPDATE users SET permissions = CAST(:p AS json) WHERE id = :id"),
                         {"p": json.dumps(nuevos), "id": fila_id})


def _sacar(conn) -> None:
    for fila_id, permissions in conn.execute(text("SELECT id, permissions FROM users")).fetchall():
        permissions = _json(permissions)
        nuevos = [p for p in permissions or [] if p != PERMISO]
        if nuevos != list(permissions or []):
            conn.execute(text("UPDATE users SET permissions = CAST(:p AS json) WHERE id = :id"),
                         {"p": json.dumps(nuevos), "id": fila_id})


def upgrade() -> None:
    op.add_column("users", sa.Column("es_comercial", sa.Boolean, nullable=False, server_default=sa.false()))
    op.create_check_constraint("ck_users_comercial_no_externo", "users", "NOT (es_comercial AND es_externo)")
    op.create_table(
        "perfiles_comerciales",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("quien_soy", sa.Text, nullable=False, server_default=""),
        sa.Column("secciones", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("cadenas", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("marcas", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("planificacion", sa.Text, nullable=False, server_default=""),
        sa.Column("foco", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("reacciones", sa.JSON, nullable=False, server_default="{}"),
        sa.Column("actualizado_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    pizarra = op.create_table(
        "pizarra_escuadron",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("lado", sa.String(10), nullable=False),
        sa.Column("titulo", sa.String(200), nullable=False),
        sa.Column("detalle", sa.Text, nullable=False, server_default=""),
        sa.Column("quien", sa.String(120), nullable=True),
        sa.Column("estado", sa.String(12), nullable=False, server_default="anotado"),
        sa.Column("orden", sa.Integer, nullable=False, server_default="0"),
        sa.Column("creado_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("actualizado_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("lado IN ('pedido', 'plan')", name="ck_pizarra_lado"),
        sa.CheckConstraint("estado IN ('anotado', 'en_curso', 'hecho')", name="ck_pizarra_estado"),
    )
    op.bulk_insert(pizarra, [{"lado": lado, "titulo": titulo, "detalle": detalle, "estado": estado, "orden": orden}
                             for lado, titulo, detalle, estado, orden in PIZARRA_INICIAL])
    _dar(op.get_bind())


def downgrade() -> None:
    _sacar(op.get_bind())
    op.drop_table("pizarra_escuadron")
    op.drop_table("perfiles_comerciales")
    op.drop_constraint("ck_users_comercial_no_externo", "users", type_="check")
    op.drop_column("users", "es_comercial")
