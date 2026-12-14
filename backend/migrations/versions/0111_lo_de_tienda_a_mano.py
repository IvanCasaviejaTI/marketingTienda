"""lo de Tienda, a mano: los productos de Tienda y las listas no vienen con ningún rol

Ivan, 14/12/2026: lo de Tienda tiene que ser «secreto total… nadie puede
entrar a la plataforma de golpe y encontrarse con que eso está libre para el
uso». Hasta hoy `precios.productos_ti` (el catálogo de Tienda Inglesa y la
ficha de cadenas) y `precios.listas` (las listas de monitoreo: los productos
de Tienda con sus pares y sus precios de cada día) venían de fábrica con los
roles Admin y Usuario, así que toda cuenta nueva con esos roles los tenía.

Desde ahora no vienen con ningún rol (LO_DE_TIENDA en app/models/role.py): se
tildan uno por uno en Administración. Esta migración se los saca a las filas
de esos dos roles en `roles`, que son la plantilla de las cuentas nuevas. No
toca `users`: quien ya los tenía los sigue teniendo y nadie pierde nada hoy.

Revision ID: 0111
Revises: 0110
Create Date: 2026-12-14
"""
import json

from alembic import op
from sqlalchemy import text

revision = "0111"
down_revision = "0110"
branch_labels = None
depends_on = None

PERMISOS = ("precios.productos_ti", "precios.listas")
ROLES = ("Admin", "Usuario")


def sin_lo_de_tienda(permissions) -> list:
    """Los permisos del rol sin los de Tienda. Pura."""
    return [p for p in (permissions or []) if p not in PERMISOS]


def con_lo_de_tienda(permissions) -> list:
    """Los permisos del rol con los de Tienda (para volver atrás). Pura."""
    permisos = list(permissions or [])
    return permisos + [p for p in PERMISOS if p not in permisos]


def _actualizar(conn, cambiar) -> None:
    for nombre in ROLES:
        fila = conn.execute(text("SELECT id, permissions FROM roles WHERE name = :n"), {"n": nombre}).fetchone()
        if fila is None:
            continue
        rol_id, permissions = fila
        if isinstance(permissions, str):
            permissions = json.loads(permissions)
        nuevos = cambiar(permissions)
        if nuevos != list(permissions or []):
            conn.execute(
                text("UPDATE roles SET permissions = CAST(:perms AS json) WHERE id = :id"),
                {"perms": json.dumps(nuevos), "id": rol_id},
            )


def upgrade() -> None:
    _actualizar(op.get_bind(), sin_lo_de_tienda)


def downgrade() -> None:
    _actualizar(op.get_bind(), con_lo_de_tienda)
