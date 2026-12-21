"""escuadron.pedir: pedirle cambios al Escuadrón es un permiso que se da por persona

Ivan (20/12/2026): «Ahora es Emi, o Carolina, o Lucía, o Santiago los que hablan con el team; mañana serán
otras personas. Esas personas deberán estar registradas, con algún permiso… en los permisos de la oficina,
agregar el listado de personas habilitadas».

Hasta hoy pedirle un cambio al Escuadrón (en el chat de un agente o por mail) lo podía solo un admin. Desde
ahora también quien tiene `escuadron.pedir` (app/services/escuadron_pizarra.py, puede_pedir_cambios), que se
tilda por persona en Administración. No es confidencial (no va en SOLO_A_MANO): viene con el rol Admin, que
igual puede pedir, para que un admin lo pueda dar (nadie da un permiso que no tiene).

- Se suma a las filas de los roles Superadmin y Admin en `roles` (la plantilla de las cuentas nuevas), al lado
  de `escuadron.oficina`.
- Se le da a quien ya es admin (`platform.admin`) o superadmin: no gana nada que no pudiera (ya pedía), y así un
  admin lo puede dar desde hoy. Ni a las cuentas externas ni a las automáticas (clave fija: las de agente).
- Nadie más lo recibe: a quien hable con el Escuadrón se lo tilda Ivan (o un admin) en Administración.

Revision ID: 0119
Revises: 0118
Create Date: 2026-12-20
"""
import json

from alembic import op
from sqlalchemy import text

revision = "0119"
down_revision = "0118"
branch_labels = None
depends_on = None

PERMISO = "escuadron.pedir"
_AL_LADO_DE = "escuadron.oficina"
_ADMIN = "platform.admin"
ROLES = ("Superadmin", "Admin")


def con_permiso(permissions) -> list:
    """Los permisos con `escuadron.pedir`, al lado de la oficina si está (si no, al final), sin repetir. Pura."""
    permisos = list(permissions or [])
    if PERMISO in permisos:
        return permisos
    if _AL_LADO_DE in permisos:
        permisos.insert(permisos.index(_AL_LADO_DE) + 1, PERMISO)
    else:
        permisos.append(PERMISO)
    return permisos


def para_la_cuenta(permissions, superusuario: bool, externo: bool = False, clave_fija: bool = False) -> list:
    """Los permisos de una cuenta: con `escuadron.pedir` si es admin o superadmin, y no es externa ni
    automática. Pura."""
    permisos = list(permissions or [])
    if externo or clave_fija or not (superusuario or _ADMIN in permisos):
        return permisos
    return con_permiso(permisos)


def sin_permiso(permissions) -> list:
    """Los permisos sin `escuadron.pedir` (para volver atrás). Pura."""
    return [p for p in (permissions or []) if p != PERMISO]


def _json(valor):
    return json.loads(valor) if isinstance(valor, str) else valor


def _guardar(conn, tabla: str, fila_id: int, antes, despues: list) -> None:
    if despues != list(antes or []):
        conn.execute(text(f"UPDATE {tabla} SET permissions = CAST(:p AS json) WHERE id = :id"),
                     {"p": json.dumps(despues), "id": fila_id})


def upgrade() -> None:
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
    # Se le saca a todos (roles y personas): la versión anterior no lo conoce, y el panel no deja guardar a
    # alguien con un permiso desconocido.
    conn = op.get_bind()
    for tabla in ("roles", "users"):
        for fila_id, permissions in conn.execute(text(f"SELECT id, permissions FROM {tabla}")).fetchall():
            permissions = _json(permissions)
            _guardar(conn, tabla, fila_id, permissions, sin_permiso(permissions))
