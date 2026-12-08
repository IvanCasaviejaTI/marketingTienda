"""campañas de la competencia: el permiso de la cuenta de Valentina

Desde el 07/12/2026 el scrapeo de las campañas de la competencia corre en el
servidor de la plataforma (de lunes a viernes a las 7:30) y Valentina, la
cuenta de agente del Escuadrón Lechuza, baja de ahí el resultado, lee los
banners y guarda lo que lee (app/api/routes/campanas.py). Los archivos van al
Storage, no a la base: esta migración no crea tablas.

El permiso nuevo, `campanas_competencia.leer`, no viene con ningún rol
(SOLO_A_MANO). Acá se le da solo a la cuenta que ya es la de Valentina: una
cuenta de agente (clave fija) que carga Clientes VIP (`clientes_vip.cargar`).
Nadie más gana nada; a otra persona se le tilda a mano en Administración.

Revision ID: 0106
Revises: 0105
Create Date: 2026-12-07
"""
import json

from alembic import op
from sqlalchemy import text

revision = "0106"
down_revision = "0105"
branch_labels = None
depends_on = None

PERMISO = "campanas_competencia.leer"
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
