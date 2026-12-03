"""permisos por pantalla: cada pantalla del menú con su casilla

Ivan (03/12/2026): «finanzas tendría que tener sus permisos, loyalty…,
comercial…, medios…, redes sociales…, materiales…, todo tendría que tener sus
permisos, calendario, mis tareas, tablero».

Siete pantallas compartían el permiso de otra. Desde acá cada una tiene el
suyo:

  - Mis tareas y Tablero          (eran de calendario.view)  tareas.view, tablero.view
  - Colocación                    (era de calendario.edit)   colocacion.view
  - Convertidor                   (era de cenefas.view)      cenefas.convertidor.view
  - Analytics GA4 y Campañas      (eran de analytics.view)   analytics.ga4.view, analytics.campanas.view
  - Listas de monitoreo y
    Productos Tienda Inglesa      (eran de precios.search)   precios.listas, precios.productos_ti

Nadie gana ni pierde nada el día del cambio: quien tenía el permiso de la
izquierda recibe los nuevos (las personas y los roles). La lista está en
`PERMISOS_QUE_SE_SEPARARON` (app/models/role.py) y se copia acá para que esta
migración no cambie si algún día cambia el modelo.

Las cuentas externas (la agencia): reciben tablero.view (su tablero) y
tareas.view (Mis tareas no está en su menú, pero la campanita las lleva ahí
cuando su alcance del calendario está recortado), y la regla de la base que
limita sus permisos (0069) se amplía a esos tres. Nada de Colocación.

Los de solo lectura (rol Viewer, que solo puede tener permisos «.view»):
todo lo que pueden recibir por acá termina en «.view», salvo lo que sale de
precios.search y calendario.edit, que un Viewer no puede tener.

Revision ID: 0097
Revises: 0096
Create Date: 2026-12-03
"""
import json

from alembic import op
from sqlalchemy import text

revision = "0097"
down_revision = "0096"
branch_labels = None
depends_on = None

_SE_SEPARARON = {
    "calendario.view": ("tareas.view", "tablero.view"),
    "calendario.edit": ("colocacion.view",),
    "cenefas.view": ("cenefas.convertidor.view",),
    "analytics.view": ("analytics.ga4.view", "analytics.campanas.view"),
    "precios.search": ("precios.listas", "precios.productos_ti"),
}
_NUEVOS = [p for nuevos in _SE_SEPARARON.values() for p in nuevos]

# Lo único que puede tener una cuenta externa (app/core/externos.py).
_DE_EXTERNOS_ANTES = ["calendario.view"]
_DE_EXTERNOS = ["calendario.view", "tareas.view", "tablero.view"]


def _regla_de_externos(permitidos: list[str]) -> str:
    return (
        "NOT es_externo OR permissions IS NULL OR permissions::jsonb = 'null'::jsonb "
        f"OR permissions::jsonb <@ '{json.dumps(permitidos)}'::jsonb"
    )


def con_los_nuevos(permissions, externo: bool = False) -> list:
    """Los permisos de siempre, más los nuevos de cada uno que ya tenía."""
    permisos = list(permissions or [])
    for viejo, nuevos in _SE_SEPARARON.items():
        if viejo not in permisos:
            continue
        for nuevo in nuevos:
            if externo and nuevo not in _DE_EXTERNOS:
                continue
            if nuevo not in permisos:
                permisos.append(nuevo)
    return permisos


def _actualizar(conn, tabla: str, cambiar) -> None:
    columnas = "id, permissions, es_externo" if tabla == "users" else "id, permissions, false"
    for fila_id, permissions, externo in conn.execute(text(f"SELECT {columnas} FROM {tabla}")).fetchall():
        if isinstance(permissions, str):
            permissions = json.loads(permissions)
        nuevos = cambiar(permissions, bool(externo))
        if nuevos != list(permissions or []):
            conn.execute(
                text(f"UPDATE {tabla} SET permissions = CAST(:perms AS json) WHERE id = :id"),
                {"perms": json.dumps(nuevos), "id": fila_id},
            )


def upgrade() -> None:
    conn = op.get_bind()
    op.drop_constraint("ck_users_externo_solo_calendario", "users", type_="check")
    _actualizar(conn, "roles", con_los_nuevos)
    _actualizar(conn, "users", con_los_nuevos)
    op.create_check_constraint(
        "ck_users_externo_solo_calendario", "users", _regla_de_externos(_DE_EXTERNOS),
    )


def downgrade() -> None:
    # De vuelta, cada pantalla vuelve a colgar del permiso de antes: se sacan
    # los nuevos (los que se tildaron a mano después, también; con el permiso
    # de antes se sigue entrando a todo lo que se entraba).
    conn = op.get_bind()
    op.drop_constraint("ck_users_externo_solo_calendario", "users", type_="check")
    sin_los_nuevos = lambda permissions, _externo: [p for p in (permissions or []) if p not in _NUEVOS]  # noqa: E731
    _actualizar(conn, "roles", sin_los_nuevos)
    _actualizar(conn, "users", sin_los_nuevos)
    op.create_check_constraint(
        "ck_users_externo_solo_calendario", "users", _regla_de_externos(_DE_EXTERNOS_ANTES),
    )
