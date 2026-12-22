"""la salud de la plataforma: qué anda y qué no, función por función, y el permiso de la cuenta de pruebas

Ivan (22/12/2026): «el Escuadrón es un equipo dedicado a la plataforma y a Tienda Inglesa; tienen que probar toda la
app, como usuarios, como testers, romperla de todas las maneras, probar cada rincón de la aplicación y tener la
seguridad de qué anda y qué no anda». Nadie sabía si la Validación de RRSS andaba con la IA de verdad: la noche
probaba una copia con la IA simulada.

- salud_plataforma: por cada función del mapa de pruebas (app/data/mapa_de_pruebas.json) y cada entorno
  (producción o la copia), el último resultado (anda, no anda o no se pudo probar), desde cuándo, cuánto tardó, el
  error, la evidencia (la clave de la captura en el Storage, nunca la imagen) y los últimos 20 resultados. Unas
  600 filas como mucho (1 o 2 MB).
- salud_corridas: cada corrida, con la versión que se probó y lo que gastó de IA.

Las dos con seguridad por fila prendida y sin permisos para `anon` ni `authenticated`, como la 0123.

El permiso nuevo, `escuadron.probar` (la cuenta de pruebas del Escuadrón anota lo que probó), no viene con ningún
rol salvo el Superadmin (SOLO_A_MANO): se suma a la fila del rol Superadmin en `roles` (la plantilla de las cuentas
nuevas) y no se le da a nadie. La cuenta de pruebas la crea Ivan en Administración y se lo tilda.

La revisión se llama «0126_salud» y no «0126»: el 22/12/2026 había otras dos ramas abiertas que también colgaban de
la 0125 como «0126» (el cronograma de proyectos y Clientes VIP etapa 6). Con el mismo nombre, alembic se queda con una
sola y la otra no corre nunca (sin error, faltan sus tablas). Si esta entra después que alguna de ellas, se cambia
down_revision por la última de main antes de publicar (backend/tests/test_cabezas_de_migraciones.py lo controla).

Revision ID: 0126_salud
Revises: 0125
Create Date: 2026-12-22
"""
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0126_salud"
down_revision = "0125"
branch_labels = None
depends_on = None

PERMISO = "escuadron.probar"
_AL_LADO_DE = "escuadron.contar"
TABLAS = ("salud_plataforma", "salud_corridas")


def con_el_permiso(permissions) -> list:
    """Los permisos del rol con `escuadron.probar`, al lado de escuadron.contar si está, sin repetir. Pura."""
    permisos = list(permissions or [])
    if PERMISO in permisos:
        return permisos
    if _AL_LADO_DE in permisos:
        permisos.insert(permisos.index(_AL_LADO_DE) + 1, PERMISO)
    else:
        permisos.append(PERMISO)
    return permisos


def sin_el_permiso(permissions) -> list:
    return [p for p in (permissions or []) if p != PERMISO]


def _json(valor):
    return json.loads(valor) if isinstance(valor, str) else valor


def _cambiar(conn, consulta: str, cambiar, tabla: str) -> None:
    for fila_id, permissions in conn.execute(text(consulta)).fetchall():
        antes = _json(permissions)
        despues = cambiar(antes)
        if despues != list(antes or []):
            conn.execute(text(f"UPDATE {tabla} SET permissions = CAST(:p AS json) WHERE id = :id"),
                         {"p": json.dumps(despues), "id": fila_id})


def upgrade() -> None:
    op.create_table(
        "salud_plataforma",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("clave", sa.String(80), nullable=False),
        sa.Column("entorno", sa.String(12), nullable=False),
        sa.Column("estado", sa.String(12), nullable=False),
        sa.Column("desde_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("probado_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ms", sa.Integer(), nullable=True),
        sa.Column("avisos", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("error", sa.String(1000), nullable=True),
        sa.Column("detalle", sa.String(2000), nullable=True),
        sa.Column("evidencia", sa.String(300), nullable=True),
        sa.Column("url", sa.String(500), nullable=True),
        sa.Column("origen", sa.String(16), nullable=False),
        sa.Column("quien", sa.String(30), nullable=True),
        sa.Column("corrida", sa.String(64), nullable=True),
        sa.Column("probado_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("ultima_vez_anduvo_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fallas_seguidas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("historial", sa.JSON(), nullable=False, server_default="[]"),
        sa.UniqueConstraint("clave", "entorno", name="uq_salud_plataforma_clave_entorno"),
    )
    op.create_table(
        "salud_corridas",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("origen", sa.String(16), nullable=False),
        sa.Column("entorno", sa.String(12), nullable=False),
        sa.Column("empezo_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("termino_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("commit", sa.String(64), nullable=True),
        sa.Column("andan", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("no_andan", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("no_se_pudo", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("costo_ia_usd", sa.Numeric(10, 4), nullable=True),
        sa.Column("notas", sa.String(2000), nullable=True),
        sa.Column("quien", sa.String(30), nullable=True),
        sa.Column("probado_por_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_salud_corridas_origen_empezo", "salud_corridas", ["origen", "entorno", "empezo_at"])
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
    _cambiar(op.get_bind(), "SELECT id, permissions FROM roles WHERE name = 'Superadmin'", con_el_permiso, "roles")


def downgrade() -> None:
    conn = op.get_bind()
    _cambiar(conn, "SELECT id, permissions FROM roles", sin_el_permiso, "roles")
    _cambiar(conn, "SELECT id, permissions FROM users", sin_el_permiso, "users")
    op.drop_index("ix_salud_corridas_origen_empezo", table_name="salud_corridas")
    op.drop_table("salud_corridas")
    op.drop_table("salud_plataforma")
