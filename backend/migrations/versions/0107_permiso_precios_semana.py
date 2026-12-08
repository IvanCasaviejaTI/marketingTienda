"""precios de la semana: el permiso de la cuenta de Valentina

Desde el 08/12/2026 el scrapeo de los precios de la competencia de los lunes
corre en el servidor de la plataforma (a las 4 de la mañana) y Valentina, la
cuenta de agente del Escuadrón Lechuza, baja de ahí el resumen, el veredicto
por cadena, los links de los Excel y el Excel liviano para el mail a pricing
(app/api/routes/precios_semana.py). Los archivos van al Storage, no a la base:
esta migración no crea tablas.

El permiso nuevo, `precios_semana.leer`, no viene con ningún rol
(SOLO_A_MANO). Igual que la 0106, se le da solo a la cuenta que ya es la de
Valentina: una cuenta de agente (clave fija) que carga Clientes VIP
(`clientes_vip.cargar`). Nadie más gana nada; a otra persona se le tilda a
mano en Administración.

Revision ID: 0107
Revises: 0106
Create Date: 2026-12-08
"""
import json

from alembic import op
from sqlalchemy import text

revision = "0107"
down_revision = "0106"
branch_labels = None
depends_on = None

PERMISO = "precios_semana.leer"
_DE_VALENTINA = "clientes_vip.cargar"


def con_el_permiso(permissions, clave_fija: bool, externo: bool = False) -> list:
    """Los permisos de una cuenta, con el nuevo si es la de Valentina. Pura."""
    permisos = list(permissions or [])
    if clave_fija and not externo and _DE_VALENTINA in permisos and PERMISO not in permisos:
        permisos.append(PERMISO)
    return permisos


def _actualizar(conn, cambiar) -> None:
    filas = conn.execute(text("SELECT id, permissions, clave_fija, es_externo FROM users")).fetchall()
    for fila_id, permissions, clave_fija, externo in filas:
        if isinstance(permissions, str):
            permissions = json.loads(permissions)
        nuevos = cambiar(permissions, bool(clave_fija), bool(externo))
        if nuevos != list(permissions or []):
            conn.execute(
                text("UPDATE users SET permissions = CAST(:perms AS json) WHERE id = :id"),
                {"perms": json.dumps(nuevos), "id": fila_id},
            )


def upgrade() -> None:
    _actualizar(op.get_bind(), con_el_permiso)


def downgrade() -> None:
    sin_el_permiso = lambda permissions, _clave_fija, _externo: [p for p in (permissions or []) if p != PERMISO]  # noqa: E731
    _actualizar(op.get_bind(), sin_el_permiso)
